"""La route de chaque lieu jusqu'au grenier de son maître.

Calculée une fois au chargement, gardée sur le monde, hors de l'empreinte.
Le prélèvement lit son index sans la recalculer. Aucune variable de module : chaque appel relit les
constantes et ne modifie rien.

La table est rangée en tableaux d'entiers. Des milliers de `Route` vivants
ralentiraient le ramasse-miettes assez pour faire manquer au tick son budget ;
chaque `Route` n'est construite qu'à la lecture.
"""

from __future__ import annotations

import array
import dataclasses
import heapq
import math
from collections.abc import Mapping

import sim.constants as _constantes
from sim.places import distance_km


class RouteInvalide(ValueError):
    """Un lieu dont le maître est inconnu, ou dont le siège est hors carte."""


@dataclasses.dataclass(frozen=True, slots=True)
class Route:
    maitre: str
    siege: tuple
    jours: int


class TableRoutes(Mapping):
    """(cell_id, rang) → Route, sans garder un objet par lieu."""

    __slots__ = (
        "cids", "rangs", "noms", "maitre_idx", "siege_cids", "siege_rangs",
        "jours", "index", "par_cellule", "jours_max", "positions",
    )

    def __init__(self, entrees):
        self.cids = array.array("i")
        self.rangs = array.array("i")
        self.siege_cids = array.array("i")
        self.siege_rangs = array.array("i")
        self.jours = array.array("i")
        self.maitre_idx = array.array("i")
        self.noms: list[str] = []
        self.index = None
        self.positions = None
        self.par_cellule = {}
        self.jours_max = 0
        connu: dict[str, int] = {}
        for cid, rang, maitre, siege_cid, siege_rang, jours in entrees:
            indice = connu.get(maitre)
            if indice is None:
                indice = len(self.noms)
                connu[maitre] = indice
                self.noms.append(maitre)
            self.cids.append(cid)
            self.rangs.append(rang)
            self.maitre_idx.append(indice)
            self.siege_cids.append(siege_cid)
            self.siege_rangs.append(siege_rang)
            self.jours.append(jours)
            self.jours_max = max(self.jours_max, jours)
            indices, durees = self.par_cellule.setdefault(cid, ([], []))
            while len(indices) <= rang:
                indices.append(-1)
                durees.append(0)
            indices[rang], durees[rang] = indice, jours

    def __deepcopy__(self, memo):
        copie = TableRoutes.__new__(TableRoutes)
        memo[id(self)] = copie
        copie.cids = array.array("i", self.cids)
        copie.rangs = array.array("i", self.rangs)
        copie.siege_cids = array.array("i", self.siege_cids)
        copie.siege_rangs = array.array("i", self.siege_rangs)
        copie.jours = array.array("i", self.jours)
        copie.maitre_idx = array.array("i", self.maitre_idx)
        copie.noms = list(self.noms)
        copie.index = None
        copie.positions = None
        copie.jours_max = self.jours_max
        copie.par_cellule = {cid: (list(i), list(j)) for cid, (i, j) in self.par_cellule.items()}
        return copie

    def __len__(self):
        return len(self.jours)

    def lieux_du_maitre(self, indice) -> list:
        """Les lieux d'un maître, par son indice dans `noms` : (cell_id, rang, jours), dans l'ordre de la table.

        Les positions de chaque maître se relisent sur la table entière seulement quand la colonne
        des maîtres a changé depuis leur dernier relevé (une conquête la réécrit en place)."""
        releve = self.positions
        if releve is None or releve[0] != self.maitre_idx:
            positions = {}
            for position, maitre in enumerate(self.maitre_idx):
                positions.setdefault(maitre, []).append(position)
            releve = self.positions = (array.array("i", self.maitre_idx), positions)
        return [(self.cids[position], self.rangs[position], self.jours[position])
                for position in releve[1].get(indice, ())]

    def __iter__(self):
        for i in range(len(self.jours)):
            yield self.cids[i], self.rangs[i]

    def __getitem__(self, cle):
        if self.index is None:
            self.index = {
                (self.cids[i], self.rangs[i]): i for i in range(len(self.jours))
            }
        i = self.index[cle]
        return Route(
            self.noms[self.maitre_idx[i]],
            (self.siege_cids[i], self.siege_rangs[i]),
            self.jours[i],
        )

    def __eq__(self, autre):
        if isinstance(autre, TableRoutes):
            return (
                self.cids == autre.cids and self.rangs == autre.rangs
                and self.jours == autre.jours and self.noms == autre.noms
                and self.maitre_idx == autre.maitre_idx
                and self.siege_cids == autre.siege_cids
                and self.siege_rangs == autre.siege_rangs
            )
        if isinstance(autre, Mapping):
            if len(self) != len(autre):
                return False
            for cle in self:
                try:
                    if self[cle] != autre[cle]:
                        return False
                except KeyError:
                    return False
            return True
        return NotImplemented


def routes_des_lieux(monde, places) -> TableRoutes:
    """(cell_id, rang) → route vers le siège du maître. Pure, sans aléa."""
    maisons = {maison.id: maison for maison in monde.maisons}
    entrees = []
    for cid, cellule in sorted(monde.cells.items()):
        for lieu in sorted(cellule.lieux, key=lambda candidat: candidat.rang):
            if lieu.maitre is None:
                continue
            maison = maisons.get(lieu.maitre)
            if maison is None or maison.cell_id is None:
                raison = "absent du registre" if maison is None else "siège hors carte"
                raise RouteInvalide(
                    f"lieu ({cid}, {lieu.rang}) : maître {lieu.maitre!r} {raison}"
                )
            entrees.append((cid, lieu.rang, lieu.maitre, maison.cell_id, maison.rang))
    return TableRoutes(_avec_jours(monde, places, entrees))


def changer_de_maitre(monde, cell_id, rangs, maitre) -> None:
    """Réécrit les routes de ces lieux vers le siège de leur nouveau maître, sans toucher aux autres lieux.

    Le nouveau maître est déjà dans les noms de la table : seule une maison qui tient sa capitale
    prend une place, et les noms sont ceux des maîtres du chargement. Les places sont celles du
    chargement (`World.ancres_des_bourgs`) : une conquête ne déplace pas un bourg.
    """
    routes = monde.routes_des_lieux
    if not rangs or not routes:
        return
    if maitre not in routes.noms:
        raise RouteInvalide(f"lieu ({cell_id}, {rangs[0]}) : maître {maitre!r} absent des routes")
    maison = next((m for m in monde.maisons if m.id == maitre), None)
    if maison is None or maison.cell_id is None:
        raise RouteInvalide(f"lieu ({cell_id}, {rangs[0]}) : maître {maitre!r} sans siège sur la carte")
    from sim.routes_interieures import _places_de
    places = {cell_id: _places_de(monde, cell_id)} if maison.cell_id == cell_id else {}
    entrees = [(cell_id, rang, maitre, maison.cell_id, maison.rang) for rang in rangs]
    indice = routes.noms.index(maitre)
    if routes.index is None:
        routes.index = {(routes.cids[i], routes.rangs[i]): i for i in range(len(routes.jours))}
    for cid, rang, _nom, siege_cid, siege_rang, jours in _avec_jours(monde, places, entrees):
        i = routes.index.get((cid, rang))
        if i is None:
            raise RouteInvalide(f"lieu ({cid}, {rang}) : absent des routes")
        routes.maitre_idx[i], routes.siege_cids[i], routes.siege_rangs[i], routes.jours[i] = (
            indice, siege_cid, siege_rang, jours)
        indices, durees = routes.par_cellule[cid]
        indices[rang], durees[rang] = indice, jours
        routes.jours_max = max(routes.jours_max, jours)


@dataclasses.dataclass
class TableDus:
    """Routes des vassaux, raisons des retenues et index dense pour le tick.

    `par_mer` : le suzerain hors carte de chaque vassal retenu ; son grain ne l'atteint pas, ses pièces oui."""

    routes: dict = dataclasses.field(default_factory=dict)
    retenus: dict = dataclasses.field(default_factory=dict)
    par_indice: list = dataclasses.field(default_factory=list)
    par_mer: dict = dataclasses.field(default_factory=dict)


def dus_des_vassaux(monde, places) -> TableDus:
    """La même route que les lieux, du siège du vassal à celui du suzerain."""
    table = TableDus(par_indice=[None] * len(monde.routes_des_lieux.noms))
    _ranger_les_dus(monde, table, monde.maisons, places)
    return table


def changer_d_hommage(monde, maison) -> None:
    """Réécrit la route de ce que doit cette maison, d'après son suzerain au registre, sans toucher aux autres : la
    table reste celle que `dus_des_vassaux` ferait."""
    table, noms = monde.dus_des_vassaux, monde.routes_des_lieux.noms
    for par_vassal in (table.routes, table.retenus, table.par_mer):
        par_vassal.pop(maison, None)
    if maison in noms:
        table.par_indice[noms.index(maison)] = None
    maisons = {m.id: m for m in monde.maisons}
    fiche = maisons[maison]
    suzerain = maisons.get(fiche.suzerain)
    places = {}
    if suzerain is not None and suzerain.cell_id is not None and suzerain.cell_id == fiche.cell_id:
        from sim.routes_interieures import _places_de
        places = {fiche.cell_id: _places_de(monde, fiche.cell_id)}
    _ranger_les_dus(monde, table, (fiche,), places)


def _ranger_les_dus(monde, table, vassaux, places) -> None:
    """Range dans la table la route de ce que doit chacune de ces maisons, si elle a un suzerain."""
    maisons = {m.id: m for m in monde.maisons}
    indices = {nom: i for i, nom in enumerate(monde.routes_des_lieux.noms)}
    entrees = []
    for vassal in vassaux:
        if vassal.suzerain is None:
            continue
        suzerain = maisons.get(vassal.suzerain)
        if suzerain is None:
            raise RouteInvalide(f"vassal {vassal.id} : suzerain {vassal.suzerain!r} inconnu")
        if suzerain.cell_id is None:
            if not suzerain.hors_carte:
                raise RouteInvalide(f"vassal {vassal.id} : suzerain hors carte sans raison")
            table.retenus[vassal.id] = suzerain.hors_carte
            table.par_mer[vassal.id] = suzerain.id
            continue
        if suzerain.id not in indices:
            raise RouteInvalide(f"vassal {vassal.id} : suzerain {suzerain.id!r} absent des routes")
        if vassal.cell_id is None:
            raise RouteInvalide(f"vassal {vassal.id} : siège hors carte")
        entrees.append((vassal.cell_id, vassal.rang, vassal.id, suzerain.cell_id, suzerain.rang))
    for _, _, vassal, _, _, jours in _avec_jours(monde, places, entrees):
        suzerain = maisons[vassal].suzerain
        table.routes[vassal] = (suzerain, jours)
        if vassal in indices:
            table.par_indice[indices[vassal]] = (indices[suzerain], jours)


def _avec_jours(monde, places, entrees):
    """Places dans la cellule, sinon chemin terrestre partagé par siège."""
    resultat, hors_cellule = [], []
    for cid, rang, nom, siege_cid, siege_rang in entrees:
        if siege_cid == cid:
            jours = _jours(_distance_dans_la_cellule(places, cid, rang, siege_rang))
            resultat.append((cid, rang, nom, siege_cid, siege_rang, jours))
        else:
            hors_cellule.append((cid, rang, nom, siege_cid, siege_rang))
    atteints = {
        origine: _plus_court(monde, origine)
        for origine in sorted({siege_cid for _, _, _, siege_cid, _ in hors_cellule})
    }
    for cid, rang, nom, siege_cid, siege_rang in hors_cellule:
        distance = atteints[siege_cid].get(cid)
        jours = max(1, _constantes.JOURS_DE_MER) if distance is None else _jours(distance)
        resultat.append((cid, rang, nom, siege_cid, siege_rang, jours))
    return resultat


def jours_entre_sieges(monde, depart, arrivee) -> int:
    """Les jours d'un convoi du siège d'une maison à celui d'une autre (leurs fiches) ; par la mer quand l'un des deux
    est hors de la carte ou sans route de terre."""
    if depart.cell_id is None or arrivee.cell_id is None:
        return max(1, _constantes.JOURS_DE_MER)
    places = {}
    if depart.cell_id == arrivee.cell_id:
        from sim.routes_interieures import _places_de
        places[depart.cell_id] = _places_de(monde, depart.cell_id)
    [(*_route, jours)] = _avec_jours(monde, places, [(depart.cell_id, depart.rang, arrivee.id,
                                                      arrivee.cell_id, arrivee.rang)])
    return jours


def _jours(distance) -> int:
    """Au moins un jour, même quand le lieu est le siège."""
    return max(1, math.ceil(distance / _constantes.VITESSE_CONVOI_KM_PAR_JOUR))


def _distance_dans_la_cellule(places, cid, rang, rang_siege) -> float:
    try:
        lieux = places[cid]
        return distance_km(lieux[rang], lieux[rang_siege])
    except (KeyError, IndexError, TypeError) as erreur:
        raise RouteInvalide(f"lieu ({cid}, {rang}) : place absente") from erreur


def _plus_court(monde, origine, precedents=None, facteur=None) -> dict[int, float]:
    """Kilomètres freinés depuis la cellule du siège, arêtes terrestres seulement. `precedents`, un dictionnaire
    de l'appelant, reçoit pour chaque cellule atteinte celle d'où on y arrive. `facteur(carte, cell_id)` : ce que le
    relief laisse de l'allure de plaine, celui d'un convoi quand il n'est pas donné."""
    voisins = _voisins_terrestres(monde)
    # Le centre et le relief de chaque cellule se lisent une fois par recherche.
    centres, facteurs = _Lectures(_centroide, monde.carte), _Lectures(facteur or _facteur, monde.carte)
    dist = {origine: 0.0}
    file = [(0.0, origine)]
    while file:
        cout, noeud = heapq.heappop(file)
        if cout > dist.get(noeud, math.inf):
            continue
        for voisin in voisins.get(noeud, ()):
            nouveau = cout + _longueur(noeud, voisin, centres, facteurs)
            if nouveau < dist.get(voisin, math.inf):
                dist[voisin] = nouveau
                if precedents is not None:
                    precedents[voisin] = noeud
                heapq.heappush(file, (nouveau, voisin))
    return dist


def _voisins_terrestres(monde) -> dict[int, tuple[int, ...]]:
    """Arêtes dont les deux bouts sont des cellules : le nœud de mer est ignoré."""
    voisins: dict[int, list[int]] = {}
    cellules = monde.cells
    for arete in monde.adjacency:
        a, b = arete["a"], arete["b"]
        if a not in cellules or b not in cellules:
            continue
        voisins.setdefault(a, []).append(b)
        voisins.setdefault(b, []).append(a)
    return {cid: tuple(sorted(set(bouts))) for cid, bouts in voisins.items()}


class _Lectures(dict):
    """cell_id → ce que `lecteur` lit de cette cellule sur la carte, lu à la première demande."""

    def __init__(self, lecteur, carte):
        self.lecteur, self.carte = lecteur, carte

    def __missing__(self, cid):
        lu = self[cid] = self.lecteur(self.carte, cid)
        return lu


def _longueur_arete(monde, a, b, facteur=None) -> float:
    return _longueur(a, b, _Lectures(_centroide, monde.carte), _Lectures(facteur or _facteur, monde.carte))


def _longueur(a, b, centres, facteurs) -> float:
    ax, ay = centres[a]
    bx, by = centres[b]
    geo = math.hypot(ax - bx, ay - by) / _constantes.metres_par_km()
    return geo / min(facteurs[a], facteurs[b])


def _centroide(carte, cid) -> tuple[float, float]:
    centre = (carte.get(cid) or {}).get("centroid") or {}
    if "x_m" not in centre or "y_m" not in centre:
        raise ValueError(f"cellule {cid} : centroïde absent")
    return centre["x_m"], centre["y_m"]


def _facteur(carte, cid) -> float:
    relief = (carte.get(cid) or {}).get("relief")
    facteurs = _constantes.facteurs_transport_par_relief()
    if relief not in facteurs:
        raise ValueError(f"cellule {cid} : relief {relief!r} inconnu")
    return facteurs[relief]
