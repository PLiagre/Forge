"""Le négoce : les courants de marchands entre les grandes places, la route qu'ils choisissent, les péages et les foires.

Un courant porte des marchandises d'une place à une autre. Une fois par mois, à son jour, il prend la route qui coûte le
moins au marchand : les journées de mule et de mer, un péage à l'entrée de chaque pays, ce qu'il craint d'une armée ou de
la peste, moins ce qu'il gagne à passer par une foire. Plus la route coûte, moins il part.

Ses pièces changent de mains, aucune ne naît : les gens de la province d'arrivée paient les vendeurs du départ, le péage
de chaque pays traversé et les gens des terres où passe la route. Le moteur compte ces pièces, pas les ballots.

Les chiffres et les courants vivent dans `data/negoce.toml` (niveau 2).
"""
import copy
from dataclasses import dataclass, field, replace
import functools
import heapq
import math
from pathlib import Path

import sim.constants as _constantes
from sim import modificateurs as _modificateurs
from sim import monnaie as _monnaie
from sim.lecture_toml import lire_toml

_CHEMIN = Path(__file__).parents[1] / "data" / "negoce.toml"
# La grandeur que lisent les journées de route d'une terre (`data/modificateurs.toml`).
GRANDEUR_VOYAGE, GRANDEUR_VENTES = "voyage", "ventes"
_DEUX_BOUTS = 2
MILLIER = 1000
# La plus grande latitude et la plus grande longitude d'un point.
_BORNES_D_UN_POINT = (90, 180)

_SECTIONS = {
    "voyage": ("km_par_jour", "relief", "par_jour", "par_jour_de_mer", "armee", "peste"),
    "commerce": ("marge", "part_des_acheteurs", "retour", "vendeurs_au_plus"),
    "peage": ("par_defaut", "niveaux"),
    "foires": ("attrait", "ventes", "ouverture_florins", "par_mois_florins", "surcout_par_foire", "tenues"),
    "ia": ("gain_pour_changer", "annees_pour_une_foire"),
}
_LISTES = ("places", "tenues_par", "lignes_de_mer", "courants")
_PARTS = {("voyage", "par_jour"), ("voyage", "par_jour_de_mer"), ("voyage", "armee"), ("voyage", "peste"),
          ("commerce", "marge"), ("commerce", "part_des_acheteurs"), ("commerce", "retour"), ("foires", "attrait"),
          ("foires", "ventes")}
SORTES = ("draps", "epices", "laine", "metaux", "sel", "cuirs", "vin", "poisson", "bois", "betail", "fromages")


# Le mot d'un bien quand une province l'envoie : « Vin de Chambéry ».
NOMS_DES_BIENS = {"draps": "Draps", "epices": "Épices", "laine": "Laine", "metaux": "Métaux", "sel": "Sel", "cuirs": "Cuirs", "vin": "Vin",
                  "poisson": "Poisson", "bois": "Bois", "betail": "Bétail", "fromages": "Fromages"}


class NegoceInvalide(ValueError):
    """Une donnée du négoce que le monde refuse, avec le champ qu'elle nomme."""


@dataclass(frozen=True)
class Place:
    """Une grande place : son nom, sa province, et son rang parmi ses lieux, 0 pour le bourg."""

    id: str
    nom: str
    cell_id: int
    rang: int = 0


@dataclass(frozen=True)
class Courant:
    """Ce que des marchands portent d'une place à une autre ; `florins_par_an` : ce qui s'en vendrait si la route ne
    coûtait rien. `rang` : le lieu des vendeurs, 0 pour le bourg."""

    id: str
    nom: str
    sorte: str
    de: int
    a: int
    florins_par_an: float
    rang: int = 0


@dataclass(frozen=True)
class LigneDeMer:
    """Une ligne entre deux ports, dans les deux sens. `au_large` : où passe la nef, en latitude et longitude, du premier port
    au second ; la carte l'y dessine, et le marchand ne compte que les jours."""

    de: int
    a: int
    jours: float
    au_large: tuple


@dataclass(frozen=True)
class Peage:
    """Un niveau de péage : la part de ce qu'il porte que le marchand laisse en entrant dans le pays, et ce que les gens
    du pays en pensent, qui s'ajoute à la Concorde chaque mois."""

    id: str
    nom: str
    part: float
    concorde: float


@dataclass(frozen=True)
class Regles:
    voyage: dict
    commerce: dict
    peage: dict
    foires: dict
    ia: dict
    niveaux: dict
    places: dict      # identifiant → `Place`
    par_terre: dict   # cell_id → `Place` ; une province n'en a qu'une
    tenues_par: dict  # cell_id → la maison qui y lève le péage
    lignes_de_mer: tuple
    courants: tuple
    foires_du_premier_jour: tuple


@dataclass
class Passage:
    """La route qu'un courant a prise à son dernier départ.

    `chemin` : les terres, du départ à l'arrivée ; vide quand aucune route n'est ouverte. `jours` : ce qu'elle dure.
    `cout` : ce qu'elle coûte au marchand, en part de ce qu'il porte. `florins` : ce qu'il porte en un mois. `peages` :
    pays → pièces du mois. `pays` : les pays traversés, et `avant` ceux de la route d'avant ; `le`, `change_le` : les ticks
    du dernier départ et du dernier changement de pays."""

    chemin: tuple = ()
    jours: float = 0.0
    cout: float = 0.0
    florins: float = 0.0
    peages: dict = field(default_factory=dict)
    pays: tuple = ()
    avant: tuple = ()
    le: int = 0
    change_le: int = -1

    def en_document(self) -> dict:
        return {"chemin": list(self.chemin), "jours": self.jours, "cout": self.cout, "florins": self.florins,
                "peages": dict(sorted(self.peages.items())), "pays": list(self.pays), "avant": list(self.avant),
                "le": self.le, "change_le": self.change_le}


@dataclass
class Negoce:
    """`passages` : courant → la route qu'il suit. `peages` : pays → son niveau, seulement s'il diffère du défaut.
    `foires` : cell_id du bourg → le tick où la foire a ouvert. `ouverts` : les courants que les provinces ont ouverts en se
    donnant une spécialité, dans l'ordre où ils sont nés."""

    passages: dict = field(default_factory=dict)
    peages: dict = field(default_factory=dict)
    foires: dict = field(default_factory=dict)
    ouverts: tuple = ()

    def en_document(self) -> dict:
        return {"passages": {courant: p.en_document() for courant, p in sorted(self.passages.items())},
                "peages": dict(sorted(self.peages.items())),
                "foires": {str(cid): depuis for cid, depuis in sorted(self.foires.items())},
                "ouverts": [{"id": c.id, "nom": c.nom, "sorte": c.sorte, "de": c.de, "a": c.a,
                             "florins_par_an": c.florins_par_an} for c in self.ouverts]}


# --- Les données ------------------------------------------------------------------

def _refuser(ou, attendu, recu):
    raise NegoceInvalide(f"{ou} : {attendu} attendu, reçu {recu!r}")


def _nombre(valeur, ou, maximum=math.inf, minimum=0) -> float:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not minimum <= valeur <= maximum:
        _refuser(ou, f"nombre de {minimum} à {maximum}", valeur)
    return valeur


def _champs(brut, voulus, ou) -> dict:
    if not isinstance(brut, dict) or set(brut) != set(voulus):
        _refuser(ou, f"champs {', '.join(sorted(voulus))}", brut)
    return brut


def _texte(valeur, ou) -> str:
    if not isinstance(valeur, str) or not valeur.strip():
        _refuser(ou, "texte non vide", valeur)
    return valeur


def _place(places, nom, ou) -> int:
    if nom not in places:
        _refuser(ou, "une place du fichier", nom)
    return places[nom].cell_id


def _au_large(brut) -> tuple:
    ou = "lignes_de_mer.au_large"
    if not isinstance(brut, list) or not brut or any(not isinstance(p, list) or len(p) != len(_BORNES_D_UN_POINT) for p in brut):
        _refuser(ou, "au moins un point, chacun une latitude et une longitude", brut)
    return tuple(tuple(_nombre(valeur, ou, borne, -borne) for valeur, borne in zip(point, _BORNES_D_UN_POINT)) for point in brut)


def _lire_une_place(id_, brut) -> Place:
    ou = f"places.{id_}"
    if not isinstance(brut, dict):
        _refuser(ou, "un nom et un cell_id", brut)
    brut = {"rang": 0, **brut}
    _champs(brut, ("nom", "cell_id", "rang"), ou)
    for champ in ("cell_id", "rang"):
        if isinstance(brut[champ], bool) or not isinstance(brut[champ], int) or brut[champ] < 0:
            _refuser(f"{ou}.{champ}", "un entier positif ou nul", brut[champ])
    return Place(id_, _texte(brut["nom"], f"{ou}.nom"), brut["cell_id"], brut["rang"])


def lire_regles(document) -> Regles:
    """Valide un document déjà lu : sections et champs exacts, places connues, aucun courant en double."""
    _champs(document, (*_SECTIONS, *_LISTES), "negoce")
    for section, champs in _SECTIONS.items():
        for champ, valeur in _champs(document[section], champs, section).items():
            if champ not in ("relief", "par_defaut", "niveaux", "tenues"):
                _nombre(valeur, f"{section}.{champ}", 1 if (section, champ) in _PARTS else math.inf)
    relief = _champs(document["voyage"]["relief"], _constantes.facteurs_transport_par_relief(), "voyage.relief")
    for nom, part in relief.items():
        if _nombre(part, f"voyage.relief.{nom}", 1) <= 0:
            _refuser(f"voyage.relief.{nom}", "part strictement positive", part)
    niveaux = {}
    for brut in document["peage"]["niveaux"]:
        _champs(brut, ("id", "nom", "part", "concorde"), "peage.niveaux")
        _nombre(brut["part"], f"peage.niveaux.{brut['id']}", 1)
        _nombre(brut["concorde"], f"peage.niveaux.{brut['id']}.concorde", math.inf, -math.inf)
        niveaux[_texte(brut["id"], "peage.niveaux")] = Peage(**brut)
    if document["peage"]["par_defaut"] not in niveaux:
        _refuser("peage.par_defaut", f"un de {', '.join(niveaux)}", document["peage"]["par_defaut"])
    places = {nom: _lire_une_place(nom, brut) for nom, brut in document["places"].items()}
    par_terre = {place.cell_id: place for place in places.values()}
    if len(par_terre) != len(places):
        _refuser("places", "une seule place par province", sorted(places))
    tenues_par = {_place(places, nom, "tenues_par"): _texte(maison, f"tenues_par.{nom}")
                  for nom, maison in document["tenues_par"].items()}
    lignes = []
    for ligne in document["lignes_de_mer"]:
        _champs(ligne, ("entre", "jours", "au_large"), "lignes_de_mer")
        if not isinstance(ligne["entre"], list) or len(ligne["entre"]) != _DEUX_BOUTS:
            _refuser("lignes_de_mer.entre", "deux places", ligne["entre"])
        une, autre = (_place(places, nom, "lignes_de_mer.entre") for nom in ligne["entre"])
        lignes.append(LigneDeMer(une, autre, _nombre(ligne["jours"], "lignes_de_mer.jours"), _au_large(ligne["au_large"])))
    courants = []
    for brut in document["courants"]:
        _champs(brut, ("id", "nom", "sorte", "de", "a", "florins_par_an"), "courants")
        ou = f"courants.{_texte(brut['id'], 'courants.id')}"
        if brut["sorte"] not in SORTES:
            _refuser(f"{ou}.sorte", f"une de {', '.join(SORTES)}", brut["sorte"])
        de, a = _place(places, brut["de"], f"{ou}.de"), _place(places, brut["a"], f"{ou}.a")
        if de == a or any(c.id == brut["id"] for c in courants):
            _refuser(ou, "un courant neuf entre deux places", brut)
        courants.append(Courant(brut["id"], _texte(brut["nom"], f"{ou}.nom"), brut["sorte"], de, a,
                                _nombre(brut["florins_par_an"], f"{ou}.florins_par_an"), places[brut["de"]].rang))
    tenues = tuple(_place(places, _champs(f, ("place",), "foires.tenues")["place"], "foires.tenues")
                   for f in document["foires"]["tenues"])
    return Regles(**{section: document[section] for section in _SECTIONS}, niveaux=niveaux, places=places,
                  par_terre=par_terre, tenues_par=tenues_par, lignes_de_mer=tuple(lignes), courants=tuple(courants), foires_du_premier_jour=tenues)


@functools.lru_cache(maxsize=None)
def charger_regles() -> Regles:
    """`data/negoce.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


def rang_de_la_place(regles, cell_id) -> int:
    """Le lieu d'une province où vont les pièces de ses marchands : celui de sa grande place, sinon son bourg."""
    place = regles.par_terre.get(cell_id)
    return 0 if place is None else place.rang


def courants_du_monde(monde, regles) -> tuple:
    """Les courants des données, puis ceux que les provinces ont ouverts : leur rang dit leur jour du mois."""
    etat = negoce_de(monde)
    return regles.courants if etat is None else (*regles.courants, *etat.ouverts)


def negoce_de(monde) -> Negoce | None:
    """Le négoce du monde ; None pour un monde construit à la main, qui n'en a pas."""
    return getattr(monde, "negoce", None)


def tenants(lecture, regles) -> dict:
    """cell_id → le pays qui y lève le péage : celui du bourg, sauf la place d'un autre pays."""
    lecteur = lecture.par_id
    return {**lecture.tenants, **{cid: maison for cid, maison in regles.tenues_par.items()
                                  if maison in lecteur and cid in lecture.tenants}}


def tenants_des_foires(lecture, regles) -> dict:
    """cell_id → le pays qui y tient la foire : celui qui lève le péage, sauf quand la place est un autre lieu que le
    bourg, qui a son maître."""
    cellules, princes = lecture.monde.cells, tenants(lecture, regles)
    for cid, place in regles.par_terre.items():
        lieux = cellules[cid].lieux if place.rang and cid in cellules else ()
        if place.rang < len(lieux) and lieux[place.rang].maitre is not None:
            princes[cid] = lecture.tete(lieux[place.rang].maitre)
    return princes


def niveau_du_peage(monde, pays, regles) -> Peage:
    etat = negoce_de(monde)
    choisi = None if etat is None else etat.peages.get(pays)
    return regles.niveaux[regles.peage["par_defaut"] if choisi is None else choisi]


# --- Le réseau des routes ------------------------------------------------------------

def reseau_des_routes(monde, regles) -> dict:
    """cell_id → `(voisine, ce que la journée y coûte, jours, par la mer)` : les arêtes de terre et les lignes de mer.
    Bâti une fois par liste d'adjacence, gardé sur le monde hors sauvegarde : ni les terres ni leur relief ne bougent."""
    garde = vars(monde).get("_reseau_des_marchands")
    if garde is not None and garde[0] is monde.adjacency:
        return garde[1]
    from sim.convois import _Lectures, _centroide, _longueur, _voisins_terrestres
    relief, voyage = regles.voyage["relief"], regles.voyage
    centres = _Lectures(_centroide, monde.carte)
    allures = _Lectures(lambda carte, cid: relief[(carte.get(cid) or {}).get("relief")], monde.carte)
    aretes = {}
    for cid, voisines in sorted(_voisins_terrestres(monde).items()):
        for voisine in voisines:
            jours = _longueur(cid, voisine, centres, allures) / voyage["km_par_jour"]
            aretes.setdefault(cid, []).append((voisine, jours * voyage["par_jour"], jours, False))
    for ligne in regles.lignes_de_mer:
        for depart, arrivee in ((ligne.de, ligne.a), (ligne.a, ligne.de)):
            aretes.setdefault(depart, []).append((arrivee, ligne.jours * voyage["par_jour_de_mer"], ligne.jours, True))
    reseau = {cid: tuple(liste) for cid, liste in aretes.items()}
    vars(monde)["_reseau_des_marchands"] = (monde.adjacency, reseau, {})
    return reseau


def jours_de_route(monde, depart, regles=None) -> dict:
    """cell_id → les jours du plus court voyage d'un marchand jusqu'à `depart`, par la terre et par la mer. Gardés avec le
    réseau dont ils sortent."""
    reseau = reseau_des_routes(monde, charger_regles() if regles is None else regles)
    _adjacence, _reseau, gardes = vars(monde)["_reseau_des_marchands"]
    if depart not in gardes:
        jours, file = {depart: 0.0}, [(0.0, depart)]
        while file:
            ici_en, ici = heapq.heappop(file)
            if ici_en > jours[ici]:
                continue
            for voisine, _cout, duree, _par_mer in reseau.get(ici, ()):
                if ici_en + duree < jours.get(voisine, math.inf):
                    jours[voisine] = ici_en + duree
                    heapq.heappush(file, (jours[voisine], voisine))
        gardes[depart] = {cid: math.ceil(duree) for cid, duree in jours.items()}
    return gardes[depart]


class Jour:
    """Ce qu'un marchand sait de la route aujourd'hui : qui tient chaque terre, son péage, ce qu'il y craint, ce que la
    foire y vaut et ce qui est fermé."""

    def __init__(self, monde, regles, lecture=None):
        from sim.diplomatie import Lecture
        etat = negoce_de(monde)
        self.monde, self.regles = monde, regles
        self.lecture = Lecture(monde) if lecture is None else lecture
        self.reseau, self.tenants = reseau_des_routes(monde, regles), tenants(self.lecture, regles)
        self.foires = frozenset(etat.foires)
        self._oublier_les_pas()
        self._lever(etat.peages)

    def _oublier_les_pas(self) -> None:
        """Ce qui dépend des péages et des foires, lu à la demande : les coûts depuis une terre, et ceux de chaque arête, à
        l'endroit puis à rebours."""
        self._couts_de, self._aretes = {}, ({}, {})

    def _lever(self, niveaux) -> None:
        """`niveaux` : pays → son péage, seulement s'il diffère du défaut ; `peages` : ce qu'on prend en entrant dans chaque
        terre."""
        lus = self.regles.niveaux
        parts, coutume = {pays: lus[niveau].part for pays, niveau in niveaux.items()}, lus[self.regles.peage["par_defaut"]].part
        self.niveaux, self.peages = niveaux, {cid: parts.get(pays, coutume) for cid, pays in self.tenants.items()}

    def autrement(self, peages=None, foires=None):
        """Le même jour sous d'autres péages ou d'autres foires ; ce qu'on y a lu des routes reste."""
        autre = copy.copy(self)
        autre._oublier_les_pas()
        if peages is not None:
            autre._lever(peages)
        if foires is not None:
            autre.foires = frozenset(foires)
        return autre

    @functools.cached_property
    def craintes(self) -> dict:
        """cell_id → ce que le marchand y craint, en part de ce qu'il porte : une armée d'un autre pays, la peste, la monnaie
        affaiblie du pays."""
        from sim import dette, peste
        voyage, craintes = self.regles.voyage, {}
        affaiblies = dette.pays_a_la_monnaie_affaiblie(self.monde)
        if affaiblies:
            crainte = dette.charger_regles()["monnaie"]["crainte"]
            craintes = {cid: crainte for cid, pays in self.tenants.items() if pays in affaiblies}
        for armee in self.monde.armees:
            if self.lecture.tete(armee.maison) != self.tenants.get(armee.cell_id):
                craintes[armee.cell_id] = max(craintes.get(armee.cell_id, 0.0), voyage["armee"])
        if peste.en_cours(self.monde):
            for cid in self.tenants:
                if peste.foyer_actif(self.monde, cid) is not None:
                    craintes[cid] = craintes.get(cid, 0.0) + voyage["peste"]
        return craintes

    @functools.cached_property
    def fermees(self) -> frozenset:
        """Les terres où aucun marchand ne passe : un bourg assiégé, une province fermée contre la peste."""
        from sim.guerre import places_assiegees
        from sim.peste import provinces_fermees
        return frozenset(places_assiegees(self.monde)) | provinces_fermees(self.monde)

    def _lus_au_bourg(self, grandeur) -> dict:
        lus = _modificateurs.facteurs_du_monde(self.monde, grandeurs=(grandeur,)).get(grandeur, {})
        return {cid: max(0.0, facteur) for (cid, rang), facteur in lus.items() if rang == 0}

    @functools.cached_property
    def facteurs(self) -> dict:
        """cell_id → ce que les modificateurs font aux journées de route de cette terre."""
        return self._lus_au_bourg(GRANDEUR_VOYAGE)

    @functools.cached_property
    def ventes(self) -> dict:
        """cell_id → ce que les modificateurs font à ce que son bourg vend au loin."""
        return self._lus_au_bourg(GRANDEUR_VENTES)

    def interdites(self, courant) -> frozenset:
        """Les terres que ce courant évite : les fermées, et celles des ennemis des pays où il part et arrive."""
        ennemis = {ennemi for bout in (courant.de, courant.a) if bout in self.tenants
                   for ennemi in self.lecture.ennemis(self.tenants[bout])}
        if not ennemis:
            return self.fermees
        return self.fermees | {cid for cid, pays in self.tenants.items() if pays in ennemis}

    def pas(self, de, a, base) -> float:
        """Ce qu'il en coûte au marchand d'entrer dans la terre `a` en venant de `de`, jamais moins que rien : ce qu'il gagne
        à la foire lui rend sa journée et, s'il en reste, le péage."""
        cout = base * self.facteurs.get(a, 1.0) + self.craintes.get(a, 0.0) - (self.regles.foires["attrait"] if a in self.foires else 0.0)
        if self.tenants.get(a) != self.tenants.get(de):
            cout += self.peages.get(a, 0.0)
        return max(0.0, cout)

    def _aretes_de(self, ici, a_rebours) -> tuple:
        """`(voisine, ce qu'il en coûte d'y entrer)` de chaque arête de cette terre ; `a_rebours` : d'en venir."""
        return tuple((voisine, self.pas(voisine, ici, base) if a_rebours else self.pas(ici, voisine, base))
                     for voisine, base, _jours, _par_mer in self.reseau.get(ici, ()))

    def arbre(self, origine, interdites=frozenset(), a_rebours=False, vers=None) -> tuple:
        """`(cell_id → coût, cell_id → celle d'où on y arrive)` depuis l'origine ; `a_rebours` : de chaque terre à
        l'origine. S'arrête quand `vers` est atteinte."""
        if origine in interdites:
            return {}, {}
        couts, precedentes, file, lues = {origine: 0.0}, {}, [(0.0, origine)], self._aretes[a_rebours]
        while file:
            cout, ici = heapq.heappop(file)
            if cout > couts[ici]:
                continue
            if ici == vers:
                break
            aretes = lues.get(ici)
            if aretes is None:
                aretes = lues[ici] = self._aretes_de(ici, a_rebours)
            for voisine, pas in aretes:
                if voisine in interdites:
                    continue
                neuf = cout + pas
                if neuf < couts.get(voisine, math.inf):
                    couts[voisine], precedentes[voisine] = neuf, ici
                    heapq.heappush(file, (neuf, voisine))
        return couts, precedentes

    def couts_de(self, cell_id) -> dict:
        """cell_id → ce qu'il en coûte d'y porter un bien depuis cette terre, même fermée ; lu une fois par jour et par terre."""
        if cell_id not in self._couts_de:
            self._couts_de[cell_id] = self.arbre(cell_id, self.fermees - {cell_id})[0]
        return self._couts_de[cell_id]

    def etapes(self, chemin) -> list:
        """`(d'où, où, coût de la journée, jours, par la mer)` de chaque arête du chemin : la moins chère des deux terres."""
        return [(de, a, *min((arete[1:] for arete in self.reseau[de] if arete[0] == a)))
                for de, a in zip(chemin, chemin[1:])]

    def pays_traverses(self, chemin) -> tuple:
        """Les pays où le chemin entre, dans l'ordre, celui du départ excepté tant qu'on n'y revient pas."""
        return tuple(self.tenants[a] for de, a in zip(chemin, chemin[1:])
                     if a in self.tenants and self.tenants[a] != self.tenants.get(de))


def _chemin(precedentes, origine, arrivee) -> tuple:
    chemin = [arrivee]
    while chemin[-1] != origine:
        chemin.append(precedentes[chemin[-1]])
    return tuple(reversed(chemin))


def _vendeurs(monde, regles, courant) -> float:
    """Ce que la place vend de plus ou de moins qu'au premier jour : elle suit les habitants de son bourg."""
    au_depart = monde.populations_bourg_amorcage.get(courant.de, 0)
    if au_depart <= 0:
        return 1.0
    return min(regles.commerce["vendeurs_au_plus"], monde.cells[courant.de].lieux[0].population / au_depart)


def valeur_du_mois(monde, regles, courant, cout, ventes=1.0) -> float:
    """Les florins de marchandise qui partent en un mois quand la route coûte tant ; `ventes` : ce que les modificateurs du
    bourg du départ font à ses ventes."""
    ouvert = max(0.0, 1 - cout / regles.commerce["marge"])
    return courant.florins_par_an * _monnaie.part_du_mois() * ouvert * _vendeurs(monde, regles, courant) * ventes


def choisir_la_route(jour, courant) -> tuple:
    """`(chemin, coût)` : la route la moins chère de ce jour ; `((), 0)` quand aucune n'est ouverte."""
    couts, precedentes = jour.arbre(courant.de, jour.interdites(courant), vers=courant.a)
    if courant.a not in couts:
        return (), 0.0
    return _chemin(precedentes, courant.de, courant.a), couts[courant.a]


def _passer(jour, courant, avant) -> Passage:
    """Le passage du jour, sans rien payer encore."""
    monde, regles = jour.monde, jour.regles
    chemin, cout = choisir_la_route(jour, courant)
    florins = valeur_du_mois(monde, regles, courant, cout, jour.ventes.get(courant.de, 1.0)) if chemin else 0.0
    pays = jour.pays_traverses(chemin)
    peages = {}
    for traverse, entree in ((jour.tenants[a], a) for de, a in zip(chemin, chemin[1:])
                             if a in jour.tenants and jour.tenants[a] != jour.tenants.get(de)):
        if jour.peages[entree] > 0:
            peages[traverse] = peages.get(traverse, 0.0) + florins * jour.peages[entree]
    passage = Passage(chemin, math.fsum(jours for _de, _a, _base, jours, _par_mer in jour.etapes(chemin)), cout, florins,
                      peages, pays, le=monde.ticks_ecoules)
    if avant is not None:
        change = set(avant.pays) != set(pays)
        passage.avant = avant.pays if change else avant.avant
        passage.change_le = monde.ticks_ecoules if change else avant.change_le
    return passage


# --- Le jour et le mois ----------------------------------------------------------------

def _part_en_route(jour, passage) -> list:
    """`(cell_id, rang, part)` de ce que la route laisse aux gens : le bourg de chaque terre reçoit ses journées, le port
    d'où l'on embarque celles de la mer, le lieu d'une foire ce qui s'y vend."""
    parts, ventes = [], jour.regles.foires["ventes"]
    for de, a, base, _jours, par_mer in jour.etapes(passage.chemin):
        parts.append((de, 0, base) if par_mer else (a, 0, base * jour.facteurs.get(a, 1.0)))
        if a in jour.foires:
            parts.append((a, rang_de_la_place(jour.regles, a), ventes))
    return parts


def _livrer(jour, courant, passage) -> None:
    """Les acheteurs paient la marchandise, les péages et la route ; ce que les marchands rachètent sur place avant de
    rentrer y reste, et un coffre part vers chaque prince."""
    monde, etat = jour.monde, _monnaie.monnaie_de(jour.monde)
    acheteurs = etat.bourses[courant.a]
    fortune, en_route = math.fsum(acheteurs), _part_en_route(jour, passage)
    aux_vendeurs = 1 - jour.regles.commerce["retour"]
    if passage.florins <= 0 or fortune <= 0:
        return
    par_florin = aux_vendeurs + math.fsum(part for _cid, _rang, part in en_route) + math.fsum(passage.peages.values()) / passage.florins
    permis = min(1.0, fortune * jour.regles.commerce["part_des_acheteurs"] / (passage.florins * par_florin))
    passage.florins *= permis
    passage.peages = {pays: pieces * permis for pays, pieces in passage.peages.items()}
    garde = 1 - passage.florins * par_florin / fortune
    etat.bourses[courant.a] = [pieces * garde for pieces in acheteurs]
    etat.bourses[courant.de][courant.rang] += passage.florins * aux_vendeurs
    for cid, rang, part in en_route:
        if etat.bourses.get(cid):
            etat.bourses[cid][rang] += passage.florins * part
        else:
            etat.bourses[courant.de][courant.rang] += passage.florins * part
    par_cellule = monde.routes_des_lieux.par_cellule
    for de, a in zip(passage.chemin, passage.chemin[1:]):
        pays = jour.tenants.get(a)
        if pays is None or pays == jour.tenants.get(de) or jour.peages[a] <= 0:
            continue
        _indices, jours = par_cellule[a]
        _monnaie.envoyer(etat, monde.ticks_ecoules + jours[0], pays, _monnaie.PEAGES, passage.florins * jour.peages[a])


def installer(monde, regles=None) -> None:
    """Les foires du premier jour et la route que prend chaque courant, sans rien payer : les pièces partent à son jour."""
    regles = charger_regles() if regles is None else regles
    for cid, place in regles.par_terre.items():
        if cid in monde.cells and place.rang >= len(monde.cells[cid].lieux):
            _refuser(f"places.{place.id}.rang", f"un des {len(monde.cells[cid].lieux)} lieux de la province", place.rang)
    monde.negoce = Negoce(foires={cid: 0 for cid in regles.foires_du_premier_jour})
    jour = Jour(monde, regles)
    monde.negoce.passages = {courant.id: _passer(jour, courant, None) for courant in regles.courants}


def marche_du_bien(jour, de, sorte, marches=()) -> int | None:
    """La terre où il en coûte le moins d'apporter ce bien depuis cette province, parmi `marches`, sinon parmi celles qui le
    reçoivent déjà ; la première quand aucune route n'est ouverte, None quand il n'y en a pas d'autre qu'elle."""
    regles = jour.regles
    voulues = [regles.places[nom].cell_id for nom in marches] or [c.a for c in regles.courants if c.sorte == sorte]
    candidates = [cid for cid in dict.fromkeys(voulues) if cid != de and cid in jour.monde.cells]
    if not candidates:
        return None
    couts = jour.couts_de(de)
    ouvertes = [cid for cid in candidates if cid in couts]
    return min(ouvertes, key=lambda cid: (couts[cid], candidates.index(cid)), default=next(iter(candidates)))


def debouche(jour, cell_id, bien) -> tuple | None:
    """`(le marché, florins par an)` : ce que cette province vendrait de ce bien (`batiments.CourantOuvert`) aux prix et sur
    les routes du jour ; None quand il n'a aucun marché."""
    marche = marche_du_bien(jour, cell_id, bien.sorte, bien.marches)
    if marche is None:
        return None
    ouvert = max(0.0, 1 - jour.couts_de(cell_id).get(marche, math.inf) / jour.regles.commerce["marge"])
    return marche, bien.florins_par_millier * jour.monde.cells[cell_id].population / MILLIER * ouvert * jour.ventes.get(cell_id, 1.0)


def ouvrir_un_courant(monde, identifiant, bien, cell_id) -> None:
    """Le bourg vend désormais au loin le bien de sa province : un courant de plus, qui partira chaque mois à son jour. Ses
    florins suivent ses habitants, comme ceux des autres."""
    etat = negoce_de(monde)
    if etat is None:
        return
    regles = charger_regles()
    jour = Jour(monde, regles)
    marche = marche_du_bien(jour, cell_id, bien.sorte, bien.marches)
    if marche is None:
        return
    par_an = bien.florins_par_millier * monde.cells[cell_id].population / MILLIER
    courant = Courant(identifiant, NOMS_DES_BIENS[bien.sorte], bien.sorte, cell_id, marche, par_an)
    # `_vendeurs` compte la croissance depuis le premier jour : celle d'avant aujourd'hui est déjà dans `par_an`.
    courant = replace(courant, florins_par_an=par_an / (_vendeurs(monde, regles, courant) or 1.0))
    etat.ouverts = (*etat.ouverts, courant)
    etat.passages[identifiant] = _passer(jour, courant, None)


def avancer(monde) -> None:
    """Les courants dont c'est le jour du mois choisissent leur route et livrent."""
    etat = negoce_de(monde)
    if etat is None or _monnaie.monnaie_de(monde) is None:
        return
    regles, mois = charger_regles(), _constantes.FENETRE_FLUX_TICKS
    partent = [c for rang, c in enumerate(courants_du_monde(monde, regles)) if rang % mois == monde.ticks_ecoules % mois]
    if not partent:
        return
    jour = Jour(monde, regles)
    for courant in partent:
        passage = etat.passages[courant.id] = _passer(jour, courant, etat.passages.get(courant.id))
        _livrer(jour, courant, passage)


def tenir_les_foires(monde, engagees) -> None:
    """Le prince paie au mois les halles et les gardes de ses foires ; celle qu'il ne paie pas ferme."""
    etat = negoce_de(monde)
    if etat is None or not etat.foires:
        return
    from sim.diplomatie import Lecture
    regles = charger_regles()
    prix, princes = regles.foires["par_mois_florins"], tenants_des_foires(Lecture(monde), regles)
    for cid in sorted(etat.foires):
        pays = princes.get(cid)
        libres = 0.0 if pays is None else _monnaie.tresor_de(monde, pays) - engagees.get(pays, 0)
        if libres < prix:
            etat.foires = {autre: depuis for autre, depuis in etat.foires.items() if autre != cid}
        else:
            _monnaie.payer(monde, pays, prix, _monnaie.FOIRES, cid, rang_de_la_place(regles, cid))


# --- Les choix d'un prince -----------------------------------------------------------------

def refus_de_prince(lecture, maison) -> str | None:
    """Pourquoi cette maison ne règle ni péage ni foire : seule la tête d'un pays le fait."""
    if not isinstance(maison, str) or maison not in lecture.par_id:
        return f"maison inconnue ou mal formée : {maison!r}"
    tete = lecture.tete(maison)
    return None if tete == maison else f"c'est le droit du prince du pays : {lecture.par_id[tete].nom}"


def fixer_peage(monde, maison, niveau, regles=None) -> None:
    """Le niveau vaut pour les départs qui suivent."""
    regles = charger_regles() if regles is None else regles
    peages = {pays: choisi for pays, choisi in monde.negoce.peages.items() if pays != maison}
    if niveau != regles.peage["par_defaut"]:
        peages[maison] = niveau
    monde.negoce.peages = peages


def foires_du_pays(lecture, maison, regles) -> list:
    """Les terres dont le pays tient la foire."""
    etat, princes = negoce_de(lecture.monde), tenants_des_foires(lecture, regles)
    return [] if etat is None else sorted(cid for cid in etat.foires if princes.get(cid) == maison)


def prix_d_une_foire(lecture, maison, regles, deposees=0) -> int:
    """Ce que coûte la prochaine foire du pays : une de plus coûte plus cher que la précédente."""
    tenues = len(foires_du_pays(lecture, maison, regles)) + deposees
    return math.ceil(regles.foires["ouverture_florins"] * (1 + regles.foires["surcout_par_foire"] * tenues))


def verifier_foire(lecture, maison, cell_id, ouvre, libres, deposees=(), regles=None) -> tuple:
    """`(refus, florins)` d'une foire à ouvrir ou à fermer ; `deposees` : les terres dont un geste attend déjà."""
    from sim.guerre import places_assiegees
    refus = refus_de_prince(lecture, maison)
    if refus is not None:
        return refus, 0
    etat = negoce_de(lecture.monde)
    if etat is None:
        return "ce monde n'a pas de négoce", 0
    regles = charger_regles() if regles is None else regles
    if isinstance(cell_id, bool) or not isinstance(cell_id, int) or tenants_des_foires(lecture, regles).get(cell_id) != maison:
        return "votre pays ne tient pas cette place", 0
    if cell_id in deposees:
        return "un ordre attend déjà pour cette foire", 0
    tenue = cell_id in etat.foires
    if not ouvre:
        return (None if tenue else "aucune foire ne s'y tient"), 0
    prix = prix_d_une_foire(lecture, maison, regles, sum(cid not in etat.foires for cid in deposees))
    if tenue:
        return "une foire s'y tient déjà", prix
    if cell_id in places_assiegees(lecture.monde):
        return "le bourg est assiégé", prix
    return (None if libres >= prix else _monnaie.refus_faute_de_pieces(prix, libres)), prix


def ouvrir_une_foire(monde, maison, cell_id, florins) -> None:
    """Le prince paie les halles aux gens du lieu ; la foire se tient dès le lendemain. La place perdue entre l'ordre et
    le jour, rien ne s'ouvre et rien n'est payé."""
    from sim.diplomatie import Lecture
    regles = charger_regles()
    if tenants_des_foires(Lecture(monde), regles).get(cell_id) != maison:
        return
    _monnaie.payer(monde, maison, florins, _monnaie.FOIRES, cell_id, rang_de_la_place(regles, cell_id))
    monde.negoce.foires = dict(sorted({**monde.negoce.foires, cell_id: monde.ticks_ecoules}.items()))


def fermer_une_foire(monde, maison, cell_id) -> None:
    from sim.diplomatie import Lecture
    if tenants_des_foires(Lecture(monde), charger_regles()).get(cell_id) == maison:
        monde.negoce.foires = {cid: depuis for cid, depuis in monde.negoce.foires.items() if cid != cell_id}


def recettes_du_mois(monde, maison) -> float:
    """Les péages d'un mois ordinaire, d'après les routes que suivent les courants."""
    etat = negoce_de(monde)
    return 0.0 if etat is None else math.fsum(p.peages.get(maison, 0.0) for p in etat.passages.values())


def depenses_du_mois(monde, maison) -> float:
    """Ce que coûtent au mois les foires du pays."""
    etat = negoce_de(monde)
    if etat is None or not etat.foires:
        return 0.0
    from sim.diplomatie import Lecture
    regles = charger_regles()
    return regles.foires["par_mois_florins"] * len(foires_du_pays(Lecture(monde), maison, regles))


def derive_de_la_concorde(monde, maison) -> float:
    """Ce que le péage du pays ajoute chaque mois à sa Concorde ; rien pour une maison qui n'en règle pas."""
    etat = negoce_de(monde)
    choisi = None if etat is None else etat.peages.get(maison)
    return 0.0 if choisi is None else charger_regles().niveaux[choisi].concorde


# --- Peser un choix ------------------------------------------------------------------------

class Prevision:
    """Ce que rapporterait à un pays chaque niveau de péage, et ce qu'une foire lui amènerait : les marchands y choisissent
    leur route comme au départ, sur le monde du jour."""

    def __init__(self, monde, maison, regles=None, lecture=None):
        self.regles = charger_regles() if regles is None else regles
        self.monde, self.maison = monde, maison
        self.jour = Jour(monde, self.regles, lecture)
        self.terres = frozenset(cid for cid, pays in self.jour.tenants.items() if pays == maison)
        self.places = frozenset(cid for cid, pays in tenants_des_foires(self.jour.lecture, self.regles).items() if pays == maison)
        self._arbres = {}

    def _sous(self, niveau) -> Jour:
        return self.jour.autrement(peages={**self.jour.niveaux, self.maison: niveau.id})

    @functools.cached_property
    def niveaux(self) -> dict:
        """niveau → `(florins du mois, routes qui entrent au pays)`. Un péage ne peut qu'écarter des marchands : seuls ceux
        qui viendraient au plus léger se demandent s'ils viendraient encore."""
        rapports, courants = {}, courants_du_monde(self.monde, self.regles)
        for niveau in sorted(self.regles.niveaux.values(), key=lambda n: n.part):
            jour = self._sous(niveau)
            passages = [(courant, _passer(jour, courant, None)) for courant in courants]
            entrent = [(courant, passage) for courant, passage in passages if self.maison in passage.pays]
            rapports[niveau.id] = math.fsum(passage.peages.get(self.maison, 0.0) for _courant, passage in entrent), len(entrent)
            courants = tuple(courant for courant, _passage in entrent)
        return {id_: rapports[id_] for id_ in self.regles.niveaux}

    def _a_portee(self, courant, cell_id) -> bool:
        """Vrai si le détour par ce bourg coûte au courant moins que l'attrait d'une foire : au-delà, il ne viendrait pas."""
        interdites = self.jour.interdites(courant)
        if (cell_id, interdites) not in self._arbres:
            self._arbres[cell_id, interdites] = tuple(
                couts for couts, _precedentes in (self.jour.arbre(cell_id, interdites, a_rebours=True), self.jour.arbre(cell_id, interdites)))
        jusque_la, depuis = self._arbres[cell_id, interdites]
        _chemin_du_jour, cout = choisir_la_route(self.jour, courant)
        return jusque_la.get(courant.de, math.inf) + depuis.get(courant.a, math.inf) <= cout + self.regles.foires["attrait"]

    def foire(self, cell_id) -> tuple:
        """`(florins de péage de plus au mois, florins de plus aux gens du lieu, routes gagnées)` d'une foire dans cette
        terre."""
        ventes, avec = self.regles.foires["ventes"], self.jour.autrement(foires=self.jour.foires | {cell_id})
        peages, au_lieu, gagnees = [], [], 0
        for courant in courants_du_monde(self.monde, self.regles):
            if not self._a_portee(courant, cell_id):
                continue
            avant, apres = _passer(self.jour, courant, None), _passer(avec, courant, None)
            if cell_id in apres.chemin:
                au_lieu.append(apres.florins * ventes)
            peages.append(apres.peages.get(self.maison, 0.0) - avant.peages.get(self.maison, 0.0))
            gagnees += self.maison in apres.pays and self.maison not in avant.pays
        return math.fsum(peages), math.fsum(au_lieu), gagnees
