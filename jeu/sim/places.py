"""La place de chaque lieu dans sa cellule, vue dérivée et pure.

On ne dessine ni un lieu, ni un flux vers un siège, sans savoir où il est. Chaque lieu
reçoit un point du polygone de sa cellule, en mètres EPSG:3035 et en degrés :

- le bourg (rang 0) au siège sourcé de la maison qui le tient (Bar-le-Duc sur
  l'Ornain), sinon à la ville sourcée ou au chef-lieu dont il porte le nom (Aoste, York),
  sinon à la plus grande ville de la cellule, sinon au centroïde, et si le centroïde tombe
  hors du polygone, à un point intérieur déterministe ;
- le siège d'une maison hors du bourg (rang 1 et plus, `MaisonDuMonde.rang`) au point
  sourcé de sa ville, posé avant tout tirage ;
- puis chaque ville sourcée qui nomme un lieu (`villes_posees`), à son point, dans l'ordre
  de `noms.villes_a_nommer`, tant qu'elle tient : une ville hors du polygone, à moins de
  l'écart minimal d'un lieu déjà posé, ou venue quand tous les lieux sont pris ne se pose
  pas, et ne nomme aucun lieu ;
- les autres rangs par un tirage déterministe dérivé de `cell_id` (jamais l'aléa du
  monde), qui garde entre deux lieux au moins `ECART_MIN_ENTRE_LIEUX` × √(surface d'un
  lieu).

Aucune position n'est stockée : la vue se recalcule depuis la carte figée, les maîtres
des bourgs et les tables sourcées. Une géométrie absente est refusée en nommant la
cellule, jamais remplacée par un centroïde.
"""

from __future__ import annotations

import dataclasses
import math
import random

import sim.constants as _constantes
from sim.capitales import charger_capitales
from sim.lieux import LieuxInvalides, lieux_de_cellule
from sim.maisons import charger_maisons
from sim.model import _NoBadSpatialField
from sim.projection import deprojeter_epsg3035, projeter_epsg3035
from sim.puissances import charger_table
from sim.seigneuries import charger_seigneuries, identifiant_de_seigneurie
from sim.vassaux import charger_vassaux, identifiant_de_vassal
from sim.villes import point_dans_geometrie

# D'où vient la place d'un lieu : ce qu'on en sait, du plus sûr au plus plausible.
SIEGE, VILLE, CENTROIDE, INTERIEUR, TIRAGE = "siege", "ville", "centroide", "interieur", "tirage"
# Le milieu d'un segment ; géométrie, pas une règle du monde.
MILIEU = 0.5


@dataclasses.dataclass(frozen=True)
class Place(_NoBadSpatialField):
    x_m: float
    y_m: float
    latitude: float
    longitude: float
    origine: str

    def est_au_point(self, x, y) -> bool:
        """Ce lieu est-il posé au point (x, y), à l'arrondi des places près ?"""
        return (self.x_m, self.y_m) == (round(x, _constantes.DECIMALES_POINT_METRES),
                                        round(y, _constantes.DECIMALES_POINT_METRES))

    def en_document(self) -> dict:
        """Ce que `/lieu` et la photographie publient du point d'un lieu."""
        return {"x_m": self.x_m, "y_m": self.y_m, "latitude": self.latitude, "longitude": self.longitude}


def _place(x, y, origine) -> Place:
    x, y = round(x, _constantes.DECIMALES_POINT_METRES), round(y, _constantes.DECIMALES_POINT_METRES)
    latitude, longitude = deprojeter_epsg3035(x, y)
    return Place(x, y, round(latitude, _constantes.DECIMALES_POINT_DEGRES),
                 round(longitude, _constantes.DECIMALES_POINT_DEGRES), origine)


def distance_km(a: Place, b: Place) -> float:
    """La distance entre deux lieux, en kilomètres, à vol d'oiseau dans le plan EPSG:3035."""
    return math.hypot(a.x_m - b.x_m, a.y_m - b.y_m) / _constantes.metres_par_km()


def sieges_des_maisons(table=None, maisons=None) -> dict[str, tuple[float, float]]:
    """Le siège sourcé de chaque maison du registre qui en a un, en mètres EPSG:3035.

    Mêmes tables et mêmes identifiants que `charger_registre_maisons` : la capitale d'une
    grande maison, l'ancre de plus petit identifiant d'une institution, le siège d'une
    seigneurie de départ ou d'un vassal nommé. Une maison plausible n'a pas de siège sourcé.
    """
    table = charger_table() if table is None else table
    maisons = charger_maisons() if maisons is None else maisons
    sieges = {f"grande-{c.maison}": projeter_epsg3035(c.lat, c.lon) for c in charger_capitales(maisons=maisons)}
    for p in table.puissances:
        if maisons.par_puissance[p.id] is None:
            ancre = min((a for a in table.ancres if a.puissance == p.id), key=lambda a: a.id)
            sieges[f"institution-{p.id}"] = projeter_epsg3035(ancre.lat, ancre.lon)
    for s in charger_seigneuries(table=table):
        sieges[identifiant_de_seigneurie(s.id)] = (s.siege.x_m, s.siege.y_m)
    for v in charger_vassaux(table=table, maisons=maisons):
        sieges[identifiant_de_vassal(v.id)] = projeter_epsg3035(v.lat, v.lon)
    return sieges


def _hors_du_bourg(monde) -> tuple:
    """Les maisons du registre qui siègent hors du bourg de leur cellule, par cellule puis par rang. Un seigneur
    plausible n'a pas de siège sourcé : son rang est celui du premier de ses lieux."""
    return tuple(sorted((m for m in getattr(monde, "maisons", ()) if m.sorte != "plausible" and m.rang),
                        key=lambda m: (m.cell_id, m.rang)))


def sieges_poses(monde, sieges) -> dict[int, tuple]:
    """cell_id → les points des sièges hors du bourg, dans l'ordre des rangs 1, 2…, lus dans `sieges`
    (`sieges_des_maisons`). Une cellule sans siège hors du bourg n'y est pas."""
    poses = {}
    for maison in _hors_du_bourg(monde):
        if maison.id not in sieges:
            raise LieuxInvalides(f"cell_id {maison.cell_id} : siège hors du bourg de {maison.id} sans point sourcé")
        poses[maison.cell_id] = poses.get(maison.cell_id, ()) + (sieges[maison.id],)
    return poses


def villes_posees(monde) -> tuple[dict, dict]:
    """Les points des villes sourcées de chaque cellule : cell_id → point de la ville dont le bourg porte le nom,
    sinon du chef-lieu qui le nomme (`data/chefs-lieux-1400.json`), et cell_id → points des autres, dans l'ordre de
    `noms.villes_a_nommer`. Un nom ne sert qu'une fois dans le monde, à la casse près : une ville dont un bourg ou
    une ville d'avant porte déjà le nom n'y est pas."""
    from sim.noms import attribution_livree, bourgs_historiques, charger_chefs_lieux, villes_a_nommer

    attribution = attribution_livree(monde)
    noms_des_bourgs = {cid: nom.casefold() for cid, nom in bourgs_historiques(monde, attribution).items()}
    pris, bourgs, autres = set(noms_des_bourgs.values()), {}, {}
    for nom, x, y, cid in villes_a_nommer(monde, attribution):
        nom = nom.casefold()
        if nom == noms_des_bourgs.get(cid):
            bourgs.setdefault(cid, (x, y))
        elif nom not in pris:
            pris.add(nom)
            autres[cid] = autres.get(cid, ()) + ((x, y),)
    for cid, chef in charger_chefs_lieux().lignes.items():
        if cid not in bourgs and chef.nom.casefold() == noms_des_bourgs.get(cid):
            bourgs[cid] = projeter_epsg3035(chef.lat, chef.lon)
    return bourgs, autres


def _intervalles(geometrie, y) -> list[tuple[float, float]]:
    """Les segments de la ligne horizontale d'ordonnée y qui sont dans la géométrie (pair-impair, trous compris)."""
    polygones = [geometrie["coordinates"]] if geometrie["type"] == "Polygon" else geometrie["coordinates"]
    coupures = []
    for anneaux in polygones:
        for anneau in anneaux:
            for (xa, ya), (xb, yb) in zip(anneau, anneau[1:] + anneau[:1]):
                if (ya > y) != (yb > y):
                    coupures.append(xa + (y - ya) * (xb - xa) / (yb - ya))
    coupures.sort()
    paires = iter(coupures)  # entrée, sortie, entrée, sortie…
    return list(zip(paires, paires))


def _boite(geometrie):
    polygones = [geometrie["coordinates"]] if geometrie["type"] == "Polygon" else geometrie["coordinates"]
    points = [p for anneaux in polygones for p in anneaux[0]]
    return (min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points))


def point_interieur(cell_id, geometrie, y_prefere) -> tuple[float, float]:
    """Un point intérieur déterministe : le milieu du plus long segment intérieur de la ligne horizontale qui passe par
    `y_prefere`, sinon par des lignes également réparties dans la hauteur de la cellule."""
    x_min, y_min, x_max, y_max = _boite(geometrie)
    lignes = _constantes.BALAYAGES_INTERIEURS
    ordonnees = [y_prefere] + [y_min + (y_max - y_min) * (k + 1) / (lignes + 1) for k in range(lignes)]
    for y in ordonnees:
        segments = sorted(_intervalles(geometrie, y), key=lambda s: (s[1] - s[0], -s[0]), reverse=True)
        for debut, fin in segments:
            x = debut + (fin - debut) * MILIEU
            if fin > debut and point_dans_geometrie(x, y, geometrie):
                return x, y
    raise LieuxInvalides(f"cell_id {cell_id} : aucun point intérieur trouvé dans sa géométrie")


def places_de_cellule(cell_id, enregistrement, surfaces, siege=None, ville=None, poses=(), villes=()) -> tuple[Place, ...]:
    """Les places des lieux d'une cellule, dans l'ordre des rangs.

    `enregistrement` est celui de la carte figée (géométrie et centroïde) ; `surfaces` les
    surfaces des lieux (`lieux_de_cellule`) ; `siege` et `ville`, des points (x, y) en
    mètres, ou None. Un point du bourg qui n'est pas dans la géométrie n'est pas retenu.
    `poses` : les points des sièges hors du bourg (`sieges_poses`), aux rangs 1, 2… ; un
    point posé hors de la géométrie, ou à moins de l'écart minimal du bourg ou d'un autre
    siège, est refusé. `villes` : les points des villes sourcées (`villes_posees`), aux rangs
    suivants ; celle qui ne tient pas ne se pose pas.
    """
    geometrie = (enregistrement or {}).get("geometry")
    if not geometrie or not geometrie.get("coordinates"):
        raise LieuxInvalides(f"cell_id {cell_id} : géométrie absente, aucune place n'est devinée")
    centre = (enregistrement.get("centroid") or {})
    if poses and len(poses) >= len(surfaces):
        raise LieuxInvalides(f"cell_id {cell_id} : {len(poses)} sièges hors du bourg pour {len(surfaces)} lieux")
    if not surfaces:
        return ()
    if siege is not None and point_dans_geometrie(*siege, geometrie):
        bourg = _place(*siege, SIEGE)
    elif ville is not None and point_dans_geometrie(*ville, geometrie):
        bourg = _place(*ville, VILLE)
    elif "x_m" not in centre or "y_m" not in centre:
        raise LieuxInvalides(f"cell_id {cell_id} : centroïde absent, aucune place n'est devinée")
    elif point_dans_geometrie(centre["x_m"], centre["y_m"], geometrie):
        bourg = _place(centre["x_m"], centre["y_m"], CENTROIDE)
    else:
        bourg = _place(*point_interieur(cell_id, geometrie, centre["y_m"]), INTERIEUR)
    places = [bourg]
    if len(surfaces) > 1:
        ecart = _constantes.ECART_MIN_ENTRE_LIEUX * math.sqrt(surfaces[-1]) * _constantes.metres_par_km()
        x_min, y_min, x_max, y_max = _boite(geometrie)
        for rang, point in enumerate(poses, 1):
            if not point_dans_geometrie(*point, geometrie):
                raise LieuxInvalides(f"cell_id {cell_id} : siège posé au rang {rang} hors de sa géométrie")
            place = _place(*point, SIEGE)
            if any(math.hypot(place.x_m - p.x_m, place.y_m - p.y_m) < ecart for p in places):
                raise LieuxInvalides(f"cell_id {cell_id} : siège posé au rang {rang} à moins de {ecart:.0f} m "
                                     f"du bourg ou d'un autre siège")
            places.append(place)
        for point in villes:
            if len(places) == len(surfaces):
                break
            place = _place(*point, VILLE)
            if point_dans_geometrie(*point, geometrie) and all(
                    math.hypot(place.x_m - p.x_m, place.y_m - p.y_m) >= ecart for p in places):
                places.append(place)
        tirage = random.Random(f"places-des-lieux-{cell_id}")
        for rang in range(len(places), len(surfaces)):
            for _ in range(_constantes.TIRAGES_MAX_PAR_LIEU):
                x, y = tirage.uniform(x_min, x_max), tirage.uniform(y_min, y_max)
                if (point_dans_geometrie(x, y, geometrie)
                        and all(math.hypot(x - p.x_m, y - p.y_m) >= ecart for p in places)):
                    places.append(_place(x, y, TIRAGE))
                    break
            else:
                raise LieuxInvalides(f"cell_id {cell_id} : pas de place pour le lieu {rang} à {ecart:.0f} m "
                                     f"des autres en {_constantes.TIRAGES_MAX_PAR_LIEU} tirages")
    return tuple(places)


def bourgs_et_maitres(monde) -> tuple:
    """Ce qui change la place d'un bourg dans un monde : le maître de chaque bourg."""
    return tuple((cid, cellule.lieux[0].maitre if cellule.lieux else None) for cid, cellule in sorted(monde.cells.items()))


def origine_des_places(monde) -> tuple:
    """Ce qui pose les places d'un monde, à comparer d'un jour à l'autre : les ancres de ses bourgs
    s'il les garde depuis son chargement (`World.ancres_des_bourgs`), sinon le maître de chaque bourg."""
    ancres = getattr(monde, "ancres_des_bourgs", None)
    if ancres is None:
        return ("maitres", bourgs_et_maitres(monde))
    return ("ancres", tuple(sorted(ancres.items())))


def _villes_placees(monde) -> dict:
    """La plus grande ville placée de chaque cellule, en mètres, ou rien."""
    villes = {}
    attribution = getattr(monde, "attribution_villes", None)
    if attribution is None:
        return villes
    for ville in sorted(attribution.entrees, key=lambda ville: (-ville.population, ville.nom)):
        cid = attribution.placees.get(ville.nom)
        if cid is not None and cid not in villes:
            villes[cid] = (ville.x_m, ville.y_m)
    return villes


def ancres_des_bourgs(monde, sieges=None) -> dict[int, tuple]:
    """Siège du maître du bourg, ville du bourg, sièges hors du bourg et autres villes sourcées, par cellule.

    La ville du bourg est celle dont il porte le nom (`villes_posees`), sinon la plus grande ville placée : Tolède,
    dont la ville tombe dans la terre de Salamanque, ne place pas le bourg de Salamanque.
    Ce sont les quatre arguments que `places_de_cellule` reçoit après la carte.
    `World.charger` les garde ; le tick les relit et ne relit pas le maître. Le point d'une
    maison hors du bourg ne place jamais un bourg, même pris par elle.
    """
    sieges = sieges_des_maisons() if sieges is None else sieges
    maitres = bourgs_et_maitres(monde)
    villes, (villes_des_bourgs, autres) = _villes_placees(monde), villes_posees(monde)
    poses = sieges_poses(monde, sieges)
    hors = {m.id for m in _hors_du_bourg(monde)}
    return {cid: (None if maitre in hors else sieges.get(maitre), villes_des_bourgs.get(cid, villes.get(cid)),
                  poses.get(cid, ()), autres.get(cid, ()))
            for cid, maitre in maitres}


def places_du_monde(monde, sieges=None) -> dict[int, tuple[Place, ...]]:
    """Les places des lieux de chaque cellule du monde, par `cell_id`.

    Un monde chargé garde les ancres de ses bourgs (`World.ancres_des_bourgs`) : les places restent
    celles du chargement, même quand une conquête change le maître d'un bourg. Sans elles, les ancres
    se lisent sur les maîtres d'aujourd'hui.
    """
    ancres = getattr(monde, "ancres_des_bourgs", None)
    if ancres is None:
        ancres = ancres_des_bourgs(monde, sieges_des_maisons() if sieges is None else sieges)
    places = {}
    for cid, cellule in sorted(monde.cells.items()):
        surfaces = [lieu.surface_km2 for lieu in lieux_de_cellule(cid, cellule.area_km2)]
        places[cid] = places_de_cellule(cid, monde.carte.get(cid), surfaces, *ancres[cid])
    return places
