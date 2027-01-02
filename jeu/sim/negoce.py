"""Le négoce : ce que les marchands portent d'une province à sa voisine, les péages, les sorties taxées ou interdites, les foires.

Un marchand achète un bien là où il est bon marché et le vend là où il est cher, tant que l'écart paie la route : les
journées de mule, de barque ou de nef, la garde, le droit de sortie du pays qu'il quitte, le péage de celui où il entre, ce
qu'il craint d'une armée ou de la peste, moins ce qu'il gagne à passer par une foire. Il en porte ce qu'il faut pour que l'écart redevienne le prix de la
route, et pas plus. Deux provinces que joint une route échangent une fois par mois, à leur jour ; nulle part une grande
route n'est écrite : un bien va de proche en proche jusqu'où il paie son chemin.

Le pain passe d'abord : les marchands ont la place que le grain du mois a laissée sur la route.

Les pièces changent de mains, aucune ne naît : les gens de la province qui achète paient ceux de la province qui vend, les
voituriers des deux, les halles de la foire, le droit de sortie et le péage.

Les prix et les stocks vivent dans `sim.biens` ; les chiffres d'ici dans `data/negoce.toml` (niveau 2).
"""
import copy
from dataclasses import dataclass, field
import functools
import heapq
import math
from pathlib import Path
from typing import NamedTuple

import sim.constants as _constantes
from sim import biens as _biens
from sim import modificateurs as _modificateurs
from sim import monnaie as _monnaie
from sim.lecture_toml import lire_toml

_CHEMIN = Path(__file__).parents[1] / "data" / "negoce.toml"
# La grandeur que lisent les journées de route d'une terre, et celle de ce qu'elle vend (`data/modificateurs.toml`).
GRANDEUR_VOYAGE, GRANDEUR_VENTES = "voyage", "ventes"
_DEUX_BOUTS = 2
_POUR_CENT = 100
# La plus grande latitude et la plus grande longitude d'un point.
_BORNES_D_UN_POINT = (90, 180)
# Combien de fois au plus un marchand corrige ce qu'il emporte pour tomber sur le prix de la route, et la part du plus petit
# des deux stocks sous laquelle une correction ne vaut plus la peine.
_APPROCHES, _ASSEZ_PRES = 6, 0.002

TERRE, DESCENTE, REMONTEE, MER = "terre", "descente", "remontee", "mer"
SORTES_DE_VOIE = (TERRE, DESCENTE, REMONTEE, MER)
_CHAMPS_D_UNE_VOIE = ("km_par_jour", "fret", "par_jour", "tonnes_par_jour")
_SECTIONS = {
    "voyage": ("relief", "jours_au_port", "armee", "peste", "part_du_stock"),
    "peage": ("par_defaut", "niveaux"),
    "sorties": ("niveaux", "tenues"),
    "foires": ("attrait", "ventes", "ouverture_florins", "par_mois_florins", "surcout_par_foire", "tenues"),
    "ia": ("gain_pour_changer", "annees_pour_une_foire", "detour_par_centieme", "ventes_pour_une_halle", "passage_pour_un_hospice"),
}
_CHAMPS_LUS_A_PART = ("relief", "par_defaut", "niveaux", "tenues")
_LISTES = ("places", "tenues_par", "lignes_de_mer", "voies")
LIBRE, INTERDITE = "libre", "interdite"
# Une sortie réglée pour tous les pays à la fois.
POUR_TOUS = ""
_PARTS = {("voyage", "armee"), ("voyage", "peste"), ("voyage", "part_du_stock"), ("foires", "attrait"), ("foires", "ventes")}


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
class Sortie:
    """Ce qu'un prince fait d'un bien qui quitte son pays : la part de sa valeur qu'il en prend, None s'il ne sort pas."""

    id: str
    nom: str
    part: float | None


@dataclass(frozen=True)
class Regles:
    voyage: dict
    peage: dict
    sorties: dict     # « niveaux » : identifiant → `Sortie`, de la plus libre à la plus dure ; « tenues » : celles du premier jour
    foires: dict
    ia: dict
    voies: dict       # sorte de voie → ses chiffres
    niveaux: dict
    places: dict      # identifiant → `Place`
    par_terre: dict   # cell_id → `Place` ; une province n'en a qu'une
    tenues_par: dict  # cell_id → la maison qui y lève le péage
    lignes_de_mer: tuple
    foires_du_premier_jour: tuple


class Voie(NamedTuple):
    """Comment un marchand va d'une province à l'autre. `fret` : florins du kilo d'un bien ordinaire ; `part` : ce que la route
    prend de la valeur de la charge ; `kilos` : ce qu'elle porte par jour, en plus de ce que dit le moteur d'une arête de
    terre (`par_terre` : les deux provinces se touchent)."""

    vers: int
    jours: float
    fret: float
    part: float
    sorte: str
    kilos: float
    par_terre: bool


class Lien(NamedTuple):
    """Deux provinces qui échangent, la plus petite clé d'abord, et la voie de chaque sens."""

    de: int
    a: int
    aller: Voie
    retour: Voie


@dataclass(slots=True)
class Trafic:
    """Ce qui est passé entre deux provinces à leur dernier marché. `kilos` : rang du bien → kilos, négatifs quand ils vont de
    la seconde à la première. `florins` : ce que valait ce qui est allé à la seconde, puis à la première ; `peages` : ce que
    chaque entrée a laissé au prince, et `droits` : ce que chaque sortie lui a laissé, dans le même ordre. `le` : le tick de
    ce marché."""

    kilos: dict
    florins: tuple
    peages: tuple
    droits: tuple
    le: int


@dataclass
class Negoce:
    """`trafics` : (province, province) → leur dernier marché. `recettes` : pays → ce que les péages et les droits de sortie lui
    ont rapporté à chaque jour du mois. `peages` : pays → son niveau, seulement s'il diffère du défaut. `sorties` : pays →
    (bien, pays visé, ou « » pour tous) → (niveau, tick où il l'a réglé, nul pour celles d'avant 1400), pour celles qui ne sont
    pas libres. `foires` : cell_id du bourg → le tick où la foire a ouvert. `grain` : (province, province), la plus petite
    d'abord → les kilos de grain passés entre elles depuis leur dernier marché."""

    trafics: dict = field(default_factory=dict)
    recettes: dict = field(default_factory=dict)
    peages: dict = field(default_factory=dict)
    sorties: dict = field(default_factory=dict)
    foires: dict = field(default_factory=dict)
    grain: dict = field(default_factory=dict)

    def en_document(self) -> dict:
        return {"trafics": [[de, a, *t.florins, *t.peages, *t.droits, t.le] for (de, a), t in sorted(self.trafics.items())],
                "peages": dict(sorted(self.peages.items())),
                "sorties": {pays: [[bien, vers, *reglee] for (bien, vers), reglee in sorted(reglees.items())]
                            for pays, reglees in sorted(self.sorties.items())},
                "foires": {str(cid): depuis for cid, depuis in sorted(self.foires.items())}}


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


def _lire_une_voie(sorte, brut) -> dict:
    ou = f"voies.{sorte}"
    _champs(brut, _CHAMPS_D_UNE_VOIE, ou)
    for champ, valeur in brut.items():
        _nombre(valeur, f"{ou}.{champ}", 1 if champ == "par_jour" else math.inf)
    if brut["km_par_jour"] <= 0:
        _refuser(f"{ou}.km_par_jour", "un nombre strictement positif", brut["km_par_jour"])
    return brut


def _lire_les_sorties(brutes) -> dict:
    niveaux = {}
    for brut in brutes["niveaux"]:
        brut = {"part": None, **brut} if isinstance(brut, dict) else brut
        _champs(brut, ("id", "nom", "part"), "sorties.niveaux")
        if (brut["id"] == INTERDITE) != (brut["part"] is None):
            _refuser(f"sorties.niveaux.{brut['id']}", f"une part, sauf pour « {INTERDITE} »", brut["part"])
        if brut["part"] is not None:
            _nombre(brut["part"], f"sorties.niveaux.{brut['id']}")
        niveaux[_texte(brut["id"], "sorties.niveaux")] = Sortie(brut["id"], _texte(brut["nom"], "sorties.niveaux.nom"), brut["part"])
    parts = [math.inf if niveau.part is None else niveau.part for niveau in niveaux.values()]
    if LIBRE not in niveaux or niveaux[LIBRE].part != 0 or INTERDITE not in niveaux or parts != sorted(parts):
        _refuser("sorties.niveaux", f"de « {LIBRE} », à 0, à « {INTERDITE} »", list(niveaux))
    tenues, biens = [], _biens.charger_regles().rang
    for brut in brutes["tenues"]:
        _champs(brut, ("maison", "bien", "niveau"), "sorties.tenues")
        if brut["bien"] not in biens or brut["niveau"] not in niveaux:
            _refuser("sorties.tenues", "un bien et un niveau connus", brut)
        tenues.append((_texte(brut["maison"], "sorties.tenues.maison"), brut["bien"], brut["niveau"]))
    return {"niveaux": niveaux, "tenues": tuple(tenues)}


def lire_regles(document) -> Regles:
    """Valide un document déjà lu : sections et champs exacts, places et biens connus."""
    _champs(document, (*_SECTIONS, *_LISTES), "negoce")
    for section, champs in _SECTIONS.items():
        for champ, valeur in _champs(document[section], champs, section).items():
            if champ not in _CHAMPS_LUS_A_PART:
                _nombre(valeur, f"{section}.{champ}", 1 if (section, champ) in _PARTS else math.inf)
    voies = {sorte: _lire_une_voie(sorte, brut) for sorte, brut in _champs(document["voies"], SORTES_DE_VOIE, "voies").items()}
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
    tenues = tuple(_place(places, _champs(f, ("place",), "foires.tenues")["place"], "foires.tenues")
                   for f in document["foires"]["tenues"])
    sections = {**{section: document[section] for section in _SECTIONS}, "sorties": _lire_les_sorties(document["sorties"])}
    return Regles(**sections, voies=voies, niveaux=niveaux, places=places,
                  par_terre=par_terre, tenues_par=tenues_par, lignes_de_mer=tuple(lignes), foires_du_premier_jour=tenues)


@functools.lru_cache(maxsize=None)
def charger_regles() -> Regles:
    """`data/negoce.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


def rang_de_la_place(regles, cell_id) -> int:
    """Le lieu d'une province où vont les pièces de ses marchands : celui de sa grande place, sinon son bourg."""
    place = regles.par_terre.get(cell_id)
    return 0 if place is None else place.rang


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

class _Reseau(NamedTuple):
    """Ce que les terres, les fleuves et les mers joignent, bâti une fois par carte. `adjacence` : celle dont il sort, et
    `aretes` son index. `voies` : cell_id → les voies qui en partent, une par voisine. `liens` : les paires, dans l'ordre.
    `jours` : les plus courts voyages déjà lus."""

    adjacence: list
    aretes: dict
    voies: dict
    liens: tuple
    jours: dict


def _voie(regles, sorte, vers, jours, par_terre) -> Voie:
    chiffres = regles.voies[sorte]
    return Voie(vers, jours, jours * chiffres["fret"] / _biens.KG_PAR_TONNE, jours * chiffres["par_jour"], sorte,
                chiffres["tonnes_par_jour"] * _biens.KG_PAR_TONNE, par_terre)


def _reseau(monde, regles) -> _Reseau:
    """Entre deux provinces, la moins chère des voies qui les joignent, dans chaque sens. Gardé sur le monde hors sauvegarde :
    ni les terres, ni leur relief, ni les eaux ne bougent."""
    garde = vars(monde).get("_reseau_des_marchands")
    if garde is not None and garde.adjacence is monde.adjacency:
        return garde
    from sim.convois import _Lectures, _centroide, _longueur, _voisins_terrestres
    from sim.engine import _index_aretes
    from sim.voies import charger_voies
    relief, allure, au_port = regles.voyage["relief"], {s: c["km_par_jour"] for s, c in regles.voies.items()}, regles.voyage["jours_au_port"]
    centres, plat = _Lectures(_centroide, monde.carte), _Lectures(lambda carte, cid: 1.0, monde.carte)
    allures = _Lectures(lambda carte, cid: relief[(carte.get(cid) or {}).get("relief")], monde.carte)
    eaux, possibles = charger_voies(), {}
    for cid, voisines in sorted(_voisins_terrestres(monde).items()):
        for voisine in voisines:
            possibles.setdefault((cid, voisine), []).append(
                _voie(regles, TERRE, voisine, _longueur(cid, voisine, centres, allures) / allure[TERRE], True))
            sorte = DESCENTE if (cid, voisine) in eaux.aval else REMONTEE if (voisine, cid) in eaux.aval else None
            if sorte is not None:
                possibles[cid, voisine].append(
                    _voie(regles, sorte, voisine, _longueur(cid, voisine, centres, plat) / allure[sorte], True))
    de_mer = [(ligne.de, ligne.a, ligne.km / allure[MER] + au_port) for ligne in eaux.mer]
    de_mer += [(ligne.de, ligne.a, ligne.jours) for ligne in regles.lignes_de_mer]
    for de, a, jours in de_mer:
        if de in monde.cells and a in monde.cells:
            for un, autre in ((de, a), (a, de)):
                possibles.setdefault((un, autre), []).append(_voie(regles, MER, autre, jours, False))
    choisies = {bouts: min(voies, key=lambda voie: (voie.fret, SORTES_DE_VOIE.index(voie.sorte))) for bouts, voies in possibles.items()}
    voies = {}
    for (de, _a), voie in sorted(choisies.items()):
        voies.setdefault(de, []).append(voie)
    reseau = _Reseau(monde.adjacency, _index_aretes(monde), {cid: tuple(liste) for cid, liste in voies.items()},
                     tuple(Lien(de, a, voie, choisies[a, de]) for (de, a), voie in sorted(choisies.items()) if de < a), {})
    vars(monde)["_reseau_des_marchands"] = reseau
    return reseau


def reseau_des_routes(monde, regles) -> dict:
    """cell_id → les `Voie` qui en partent, une par province voisine."""
    return _reseau(monde, regles).voies


def liens_du_monde(monde, regles) -> tuple:
    """Les paires de provinces qui échangent, toujours dans le même ordre : le rang d'un lien dit son jour du mois."""
    return _reseau(monde, regles).liens


def jours_de_route(monde, arrivee, regles=None) -> dict:
    """cell_id → les jours du plus court voyage d'un marchand de là jusqu'à `arrivee`, par la terre et par l'eau : un fleuve se
    descend plus vite qu'il ne se remonte. Gardés avec le réseau dont ils sortent."""
    reseau = _reseau(monde, charger_regles() if regles is None else regles)
    if arrivee not in reseau.jours:
        venues = {}
        for lien in reseau.liens:
            venues.setdefault(lien.a, []).append((lien.de, lien.aller.jours))
            venues.setdefault(lien.de, []).append((lien.a, lien.retour.jours))
        jours, file = {arrivee: 0.0}, [(0.0, arrivee)]
        while file:
            ici_en, ici = heapq.heappop(file)
            if ici_en > jours[ici]:
                continue
            for venue, duree in venues.get(ici, ()):
                if ici_en + duree < jours.get(venue, math.inf):
                    jours[venue] = ici_en + duree
                    heapq.heappush(file, (jours[venue], venue))
        reseau.jours[arrivee] = {cid: math.ceil(duree) for cid, duree in jours.items()}
    return reseau.jours[arrivee]


_RIEN = {}


class Route(NamedTuple):
    """Ce qu'une route coûte ce jour-là au marchand. `fret` : florins du kilo d'un bien ordinaire ; `part` : ce qu'il compte de
    la valeur de sa charge, craintes et attrait de la foire compris ; `gens` : ce qu'il en paie aux voituriers ; `halles` : aux
    halles de la foire ; `peage` : au prince."""

    fret: float
    part: float
    gens: float
    halles: float
    peage: float


class Jour:
    """Ce qu'un marchand sait de la route aujourd'hui : qui tient chaque terre, son péage, ce qu'il y craint, ce que la
    foire y vaut et ce qui est fermé."""

    def __init__(self, monde, regles, lecture=None):
        from sim.diplomatie import Lecture
        etat = negoce_de(monde)
        self.monde, self.regles = monde, regles
        self.lecture = Lecture(monde) if lecture is None else lecture
        self.tenants = tenants(self.lecture, regles)
        self.foires = frozenset(etat.foires)
        self.niveaux = etat.peages

    @functools.cached_property
    def peages(self) -> dict:
        """cell_id → la part de ce qu'il porte que prend son prince au marchand qui entre dans son pays."""
        lus = self.regles.niveaux
        parts, coutume = {pays: lus[niveau].part for pays, niveau in self.niveaux.items()}, lus[self.regles.peage["par_defaut"]].part
        return {cid: parts.get(pays, coutume) for cid, pays in self.tenants.items()}

    def autrement(self, peages=None, foires=None):
        """Le même jour sous d'autres péages ou d'autres foires."""
        autre = copy.copy(self)
        vars(autre).pop("peages", None)
        autre.niveaux = self.niveaux if peages is None else peages
        autre.foires = self.foires if foires is None else frozenset(foires)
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

    def ouverte(self, de, a) -> bool:
        """Faux quand nul marchand ne va d'une province à l'autre : l'une est fermée, ou leurs pays se font la guerre."""
        if de in self.fermees or a in self.fermees:
            return False
        un, autre = self.tenants.get(de), self.tenants.get(a)
        return un == autre or un is None or not self.monde.guerres or autre not in self.lecture.ennemis(un)

    @functools.cached_property
    def sorties(self) -> dict:
        """pays → pays visé, ou « » pour tous → {rang du bien → la part que prend le prince, sans fin quand il ne sort pas}."""
        rangs, niveaux, reglees = _biens.charger_regles().rang, self.regles.sorties["niveaux"], {}
        for pays, sorties in negoce_de(self.monde).sorties.items():
            for (bien, vers), (niveau, _le) in sorties.items():
                if bien in rangs:
                    part = niveaux[niveau].part
                    reglees.setdefault(pays, {}).setdefault(vers, {})[rangs[bien]] = math.inf if part is None else part
        return reglees

    def droits(self, de, a) -> dict:
        """rang du bien → la part que le pays qu'il quitte prend sur lui entre ces deux provinces ; vide le plus souvent."""
        quitte, entre = self.tenants.get(de), self.tenants.get(a)
        reglees = self.sorties.get(quitte)
        if reglees is None or quitte == entre:
            return _RIEN
        pour_tous, pour_lui = reglees.get(POUR_TOUS, _RIEN), reglees.get(entre, _RIEN)
        return pour_tous if not pour_lui else {k: max(pour_tous.get(k, 0.0), pour_lui.get(k, 0.0)) for k in sorted({*pour_tous, *pour_lui})}

    def route(self, voie, de) -> Route:
        """Ce qu'il en coûte d'aller de `de` au bout de cette voie. Une halle au départ trouve des acheteurs plus loin : elle
        divise ce que la route coûte à ses marchands, pas ce qu'ils y paient."""
        a = voie.vers
        rude, foire = self.facteurs.get(a, 1.0), a in self.foires
        gens, peage = voie.part * rude, self.peages.get(a, 0.0) if self.tenants.get(a) != self.tenants.get(de) else 0.0
        part = max(0.0, gens + peage + self.craintes.get(a, 0.0) - (self.regles.foires["attrait"] if foire else 0.0))
        vend = self.ventes.get(de, 1.0)
        return Route(voie.fret * rude / vend if vend > 0 else math.inf, part / vend if vend > 0 else math.inf, gens,
                     self.regles.foires["ventes"] if foire else 0.0, peage)


# --- Le marché entre deux provinces ------------------------------------------------------

def ce_qui_part(vend, achete, reserve, autre_reserve, ordinaire, autre_ordinaire, cout, bornes, part_du_stock) -> float:
    """Les kilos qui ramènent l'écart des deux prix à `cout`. `vend`, `achete` : les stocks des deux provinces ; `ordinaire` :
    le prix du bien quand la réserve y est. Chaque approche suit la pente des deux prix, et revient en arrière quand elle a
    trop pris ; un prix à sa borne haute ne bouge qu'une fois le manque comblé jusqu'à elle."""
    if vend <= 0:
        return 0.0
    (au_moins, au_plus), part, limite = bornes, 0.0, vend * part_du_stock
    for _approche in range(_APPROCHES):
        reste, rendu = vend - part, achete + part
        bas = ordinaire * _biens.rarete(reserve, reste, au_moins, au_plus)
        haut = autre_ordinaire * _biens.rarete(autre_reserve, rendu, au_moins, au_plus)
        gain = haut - bas - cout
        if gain <= 0 and part <= 0:
            return 0.0
        pas = gain * (1 + 1) / (bas / reste + (haut / rendu if rendu > 0 else 0.0))
        if gain > 0 and haut >= autre_ordinaire * au_plus:
            pas = max(pas, autre_reserve / (au_plus * au_plus) - rendu)
        avant, part = part, min(limite, max(0.0, part + pas))
        if abs(part - avant) <= min(reste, rendu) * _ASSEZ_PRES:
            break
    return part


# La valeur, le péage et le droit de sortie d'un sens où rien n'est passé.
_RIEN_NE_PASSE = (0.0, 0.0, 0.0)
_SOMMES_D_UN_TRAFIC = ("florins", "peages", "droits")


class _Marches:
    """Les marchés d'un jour : chaque lien échange, puis les bourses et les coffres se règlent."""

    def __init__(self, monde, jour):
        biens = _biens.charger_regles()
        self.monde, self.jour, self.etals = monde, jour, _biens.biens_de(monde).etals
        self.communs, self.encombrements = [b.prix for b in biens.biens], [b.encombrement for b in biens.biens]
        self.aretes = _reseau(monde, jour.regles).aretes
        self.bornes = biens.prix["au_moins"], biens.prix["au_plus"]
        # cell_id → ce que ses gens gagnent ou paient ; (cell_id, rang) → ce que les marchands laissent à un lieu.
        self.soldes, self.aux_halles, self.coffres = {}, {}, {}

    def _place(self, lien, voie) -> float:
        """Les kilos que la route peut encore porter ce mois-ci dans ce sens : le grain y passe d'abord."""
        from sim.engine import _capacite_transport_arete_kg
        mois, place = _constantes.FENETRE_FLUX_TICKS, voie.kilos
        if voie.par_terre:
            place += _capacite_transport_arete_kg(self.monde, lien.de, lien.a, self.aretes)
        return max(0.0, place * mois - negoce_de(self.monde).grain.get(_paire(lien.de, lien.a), 0.0))

    def _offres(self, lien, aller, retour, sorties) -> tuple:
        """Ce qui partirait dans chaque sens si rien ne manquait : `(gain du kilo, rang du bien, kilos)`. `sorties` : les droits
        que prennent les deux pays à la sortie, dans chaque sens."""
        un, autre, part_du_stock = self.etals[lien.de], self.etals[lien.a], self.jour.regles.voyage["part_du_stock"]
        taxes_aller, taxes_retour = sorties
        vers, depuis = [], []
        for k, (ici, la_bas) in enumerate(zip(un.prix, autre.prix)):
            if la_bas > ici:
                vend, achete, route, offres = un, autre, aller, vers
                cout = route.fret * self.encombrements[k] + ici * (route.part + taxes_aller.get(k, 0.0))
                gain = la_bas - ici - cout
            else:
                vend, achete, route, offres = autre, un, retour, depuis
                cout = route.fret * self.encombrements[k] + la_bas * (route.part + taxes_retour.get(k, 0.0))
                gain = ici - la_bas - cout
            if gain > 0:
                kilos = ce_qui_part(vend.magasins[k], achete.magasins[k], vend.reserves[k], achete.reserves[k], self.communs[k] * vend.abondance,
                                    self.communs[k] * achete.abondance, cout, self.bornes, part_du_stock)
                if kilos > 0:
                    offres.append((gain, k, kilos))
        return vers, depuis

    def _charger(self, offres, place) -> list:
        """Ce que la route a de place pour : ce qui rapporte le plus au kilo d'abord."""
        if math.fsum(kilos for _gain, _k, kilos in offres) <= place:
            return offres
        charge = []
        for gain, k, kilos in sorted(offres, key=lambda offre: (-offre[0], offre[1])):
            pris = min(kilos, place)
            place -= pris
            if pris > 0:
                charge.append((gain, k, pris))
        return charge

    def _livrer(self, de, a, route, charge, taxes, kilos_du_jour) -> tuple:
        """Les gens de `a` paient la marchandise et la route, sur ce qu'ils peuvent y mettre ce mois-ci ; rend la valeur de ce
        qui est passé, le péage et le droit de sortie."""
        vend, achete = self.etals[de], self.etals[a]
        valeur = math.fsum(kilos * vend.prix[k] for _gain, k, kilos in charge)
        au_poids = math.fsum(kilos * self.encombrements[k] for _gain, k, kilos in charge) * route.fret
        droits = math.fsum(kilos * vend.prix[k] * taxes[k] for _gain, k, kilos in charge if k in taxes) if taxes else 0.0
        facture = valeur * (1 + route.gens + route.halles + route.peage) + au_poids + droits
        if facture <= 0 or achete.achats <= 0:
            return _RIEN_NE_PASSE
        permis = min(1.0, achete.achats / facture)
        valeur, route_payee, facture = valeur * permis, (valeur * route.gens + au_poids) * permis, facture * permis
        for _gain, k, kilos in charge:
            kilos *= permis
            vend.magasins[k] -= kilos
            achete.magasins[k] += kilos
            vend.partis[k] += kilos
            achete.recus[k] += kilos
            kilos_du_jour[k] = kilos_du_jour.get(k, 0.0) + kilos
        achete.achats -= facture
        vend.achats += valeur
        moitie = route_payee / (1 + 1)
        self.soldes[a] = self.soldes.get(a, 0.0) - facture + moitie
        self.soldes[de] = self.soldes.get(de, 0.0) + valeur + moitie
        if route.halles:
            self.aux_halles[a] = self.aux_halles.get(a, 0.0) + valeur * route.halles
        return valeur, valeur * route.peage, droits * permis

    def echanger(self, lien) -> Trafic:
        """Un marché entre les deux provinces du lien."""
        de, a, kilos, tick = lien.de, lien.a, {}, self.monde.ticks_ecoules
        if not self.jour.ouverte(de, a):
            return Trafic({}, (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), tick)
        aller, retour = self.jour.route(lien.aller, de), self.jour.route(lien.retour, a)
        sorties = self.jour.droits(de, a), self.jour.droits(a, de)
        vers, depuis = self._offres(lien, aller, retour, sorties)
        partis, revenus = {}, {}
        valeur_aller, peage_aller, droit_aller = (
            self._livrer(de, a, aller, self._charger(vers, self._place(lien, lien.aller)), sorties[0], partis) if vers else _RIEN_NE_PASSE)
        valeur_retour, peage_retour, droit_retour = (
            self._livrer(a, de, retour, self._charger(depuis, self._place(lien, lien.retour)), sorties[-1], revenus) if depuis else _RIEN_NE_PASSE)
        for k, poids in partis.items():
            kilos[k] = poids
        for k, poids in revenus.items():
            kilos[k] = -poids
        for cid in (de, a) if kilos else ():
            etal = self.etals[cid]
            for k in kilos:
                etal.prix[k] = self.communs[k] * etal.abondance * _biens.rarete(etal.reserves[k], etal.magasins[k], *self.bornes)
        for cid, florins in ((a, peage_aller + droit_retour), (de, peage_retour + droit_aller)):
            if florins > 0:
                pays = self.jour.tenants[cid]
                arrivee = tick + self.monde.routes_des_lieux.par_cellule[cid][1][0]
                self.coffres[arrivee, pays] = self.coffres.get((arrivee, pays), 0.0) + florins
        return Trafic(kilos, (valeur_aller, valeur_retour), (peage_aller, peage_retour), (droit_aller, droit_retour), tick)

    def regler(self) -> None:
        """Ce que le jour a fait aux bourses : chaque lieu y a part selon la sienne, et les halles d'une foire ont leur dû."""
        etat = _monnaie.monnaie_de(self.monde)
        for cid, florins in self.soldes.items():
            bourses = etat.bourses[cid]
            fortune = math.fsum(bourses)
            if fortune > 0:
                part = (fortune + florins) / fortune
                etat.bourses[cid] = [pieces * part for pieces in bourses]
            else:
                bourses[0] += florins
        for cid, florins in self.aux_halles.items():
            etat.bourses[cid][rang_de_la_place(self.jour.regles, cid)] += florins
        for (arrivee, pays), florins in sorted(self.coffres.items()):
            _monnaie.envoyer(etat, arrivee, pays, _monnaie.PEAGES, florins)


def _noter_les_recettes(etat, jour_du_mois, peages) -> None:
    """Ce que les péages du jour ont rapporté à chaque pays, à la place de ce qu'ils avaient rapporté il y a un mois."""
    for lignes in etat.recettes.values():
        lignes.pop(jour_du_mois, None)
    for pays, florins in peages:
        lignes = etat.recettes.setdefault(pays, {})
        lignes[jour_du_mois] = lignes.get(jour_du_mois, 0.0) + florins


def _paire(une, autre) -> tuple:
    return (une, autre) if une < autre else (autre, une)


def noter_le_grain(monde, transferts) -> None:
    """Retient le grain qui vient de passer d'une province à l'autre : leur prochain marché n'a que la place qu'il laisse."""
    etat = negoce_de(monde)
    if etat is None:
        return
    for source, receveur, kilos, _arete in transferts:
        paire = _paire(source, receveur)
        etat.grain[paire] = etat.grain.get(paire, 0.0) + kilos


def avancer(monde) -> None:
    """Les provinces dont c'est le jour de marché échangent avec leur voisine, sur les prix du jour."""
    etat = negoce_de(monde)
    if etat is None or _biens.biens_de(monde) is None or _monnaie.monnaie_de(monde) is None:
        return
    regles, mois = charger_regles(), _constantes.FENETRE_FLUX_TICKS
    jour_du_mois = monde.ticks_ecoules % mois
    marches, peages = _Marches(monde, Jour(monde, regles)), []
    for lien in liens_du_monde(monde, regles)[jour_du_mois::mois]:
        trafic = etat.trafics[lien.de, lien.a] = marches.echanger(lien)
        etat.grain.pop(_paire(lien.de, lien.a), None)
        for cid, florins in zip((lien.a, lien.de, lien.de, lien.a), (*trafic.peages, *trafic.droits)):
            if florins > 0:
                peages.append((marches.jour.tenants[cid], florins))
    marches.regler()
    _noter_les_recettes(etat, jour_du_mois, peages)


def document_des_trafics(monde) -> list:
    """Ce qu'écrit `data/marches-1400.json` du dernier marché de chaque lien où quelque chose est passé : les deux provinces, les
    kilos par rang de bien, puis les florins de la marchandise, des péages et des droits, dans chaque sens."""
    return [[de, a, [nombre for k, kilos in sorted(trafic.kilos.items()) if round(kilos) for nombre in (k, round(kilos))],
             *(round(florins) for paire in (trafic.florins, trafic.peages, trafic.droits) for florins in paire)]
            for (de, a), trafic in sorted(negoce_de(monde).trafics.items()) if math.fsum(trafic.florins) >= 1]


def _trafics_du_premier_jour(monde, regles) -> dict:
    """(province, province) → le marché que chaque lien a tenu le mois d'avant le 1er janvier 1400."""
    mois, trafics = _constantes.FENETRE_FLUX_TICKS, {}
    du_fichier = {(de, a): (poids, florins) for de, a, poids, *florins in _biens.premier_jour()["routes"]}
    for rang, lien in enumerate(liens_du_monde(monde, regles)):
        poids, florins = du_fichier.get((lien.de, lien.a), ((), (0,) * len(_SOMMES_D_UN_TRAFIC) * _DEUX_BOUTS))
        sommes = [float(f) for f in florins]
        trafics[lien.de, lien.a] = Trafic({k: float(kilos) for k, kilos in zip(poids[::_DEUX_BOUTS], poids[1::_DEUX_BOUTS])},
                                          *(tuple(sommes[debut:debut + _DEUX_BOUTS]) for debut in range(0, len(sommes), _DEUX_BOUTS)),
                                          rang % mois - mois)
    return trafics


def installer_a_neuf(monde) -> None:
    """Les foires et les sorties du premier jour, et aucun marché encore tenu."""
    regles = charger_regles()
    for cid, place in regles.par_terre.items():
        if cid in monde.cells and place.rang >= len(monde.cells[cid].lieux):
            _refuser(f"places.{place.id}.rang", f"un des {len(monde.cells[cid].lieux)} lieux de la province", place.rang)
    sorties = {}
    for maison, bien, niveau in regles.sorties["tenues"]:
        sorties.setdefault(maison, {})[bien, POUR_TOUS] = (niveau, None)
    monde.negoce = Negoce(foires={cid: 0 for cid in regles.foires_du_premier_jour}, sorties=sorties)


def installer(monde) -> None:
    """Le négoce du 1er janvier 1400 : ses foires, ses sorties réglées, et ce que les marchands ont porté le mois d'avant, tel que
    `data/marches-1400.json` le donne."""
    installer_a_neuf(monde)
    regles, mois = charger_regles(), _constantes.FENETRE_FLUX_TICKS
    etat, princes = monde.negoce, Jour(monde, regles).tenants
    etat.trafics = _trafics_du_premier_jour(monde, regles)
    for (de, a), trafic in etat.trafics.items():
        for cid, florins in zip((a, de, de, a), (*trafic.peages, *trafic.droits)):
            if florins > 0:
                du_pays = etat.recettes.setdefault(princes[cid], {})
                du_pays[trafic.le % mois] = du_pays.get(trafic.le % mois, 0.0) + florins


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


# --- Ce qui est passé, et ce qui passerait ------------------------------------------------------

def ventes_et_achats(monde) -> tuple:
    """`(vendu, acheté)` : cell_id → ce que valait ce que la province a vendu à ses voisines, et ce qu'elle leur a acheté, au
    dernier marché de chaque lien. Une province où rien ne passe n'y est pas."""
    vendu, achete, etat = {}, {}, negoce_de(monde)
    for (de, a), trafic in () if etat is None else etat.trafics.items():
        for vend, prend, florins in ((de, a, trafic.florins[0]), (a, de, trafic.florins[-1])):
            if florins > 0:
                vendu[vend] = vendu.get(vend, 0.0) + florins
                achete[prend] = achete.get(prend, 0.0) + florins
    return vendu, achete


def places_passantes(monde) -> dict:
    """cell_id → ce que valait ce que les marchands y ont fait entrer et sortir au dernier mois."""
    vendu, achete = ventes_et_achats(monde)
    return {cid: vendu.get(cid, 0.0) + achete.get(cid, 0.0) for cid in sorted({*vendu, *achete})}


class Prevision:
    """Ce que donneraient au pays un autre péage ou une foire de plus, d'après ce que les marchands ont fait entrer chez lui au
    dernier mois : chaque centième de plus que la route leur prend en détourne la même part (`ia.detour_par_centieme`), et
    chaque centième de moins en ramène autant. Le joueur et l'IA lisent la même.

    `places` : les terres où le pays peut tenir une foire. `niveaux` : identifiant d'un péage → `(florins du mois, valeur de
    ce qui entre au pays)`."""

    def __init__(self, monde, maison, regles=None, lecture=None):
        from sim.diplomatie import Lecture
        lecture = Lecture(monde) if lecture is None else lecture
        self.monde, self.maison, self.regles = monde, maison, charger_regles() if regles is None else regles
        self.places = frozenset(cid for cid, pays in tenants_des_foires(lecture, self.regles).items() if pays == maison)
        self._tenants, self._entre, self._achete = tenants(lecture, self.regles), {}, ventes_et_achats(monde)[-1]
        for (de, a), trafic in negoce_de(monde).trafics.items():
            for depuis, vers, florins in ((de, a, trafic.florins[0]), (a, de, trafic.florins[-1])):
                if florins > 0 and self._tenants.get(vers) == maison != self._tenants.get(depuis):
                    self._entre[vers] = self._entre.get(vers, 0.0) + florins

    def _ramene(self, part) -> float:
        """Ce que devient le commerce quand la route prend cette part de moins, en multiple de ce qu'il est."""
        return max(0.0, 1 + self.regles.ia["detour_par_centieme"] * part * _POUR_CENT)

    @functools.cached_property
    def niveaux(self) -> dict:
        actuel, entre = niveau_du_peage(self.monde, self.maison, self.regles).part, math.fsum(self._entre.values())
        prevus = {niveau.id: entre * self._ramene(actuel - niveau.part) for niveau in self.regles.niveaux.values()}
        return {id_: (valeur * self.regles.niveaux[id_].part, valeur) for id_, valeur in prevus.items()}

    def foire(self, cell_id) -> tuple:
        """`(péages gagnés, ce que les marchands laissent aux halles, ce qu'ils feraient entrer de plus)`, par mois, d'une foire
        de plus à cette place."""
        ramene = self._ramene(self.regles.foires["attrait"])
        au_peage = niveau_du_peage(self.monde, self.maison, self.regles).part if self._tenants.get(cell_id) == self.maison else 0.0
        entre, achete = self._entre.get(cell_id, 0.0), self._achete.get(cell_id, 0.0)
        return entre * (ramene - 1) * au_peage, achete * ramene * self.regles.foires["ventes"], achete * (ramene - 1)


# --- Les choix d'un prince -----------------------------------------------------------------

def refus_de_prince(lecture, maison) -> str | None:
    """Pourquoi cette maison ne règle ni péage, ni sortie, ni foire : seule la tête d'un pays le fait."""
    if not isinstance(maison, str) or maison not in lecture.par_id:
        return f"maison inconnue ou mal formée : {maison!r}"
    tete = lecture.tete(maison)
    return None if tete == maison else f"c'est le droit du prince du pays : {lecture.par_id[tete].nom}"


def fixer_peage(monde, maison, niveau, regles=None) -> None:
    """Le niveau vaut pour les marchés qui suivent."""
    regles = charger_regles() if regles is None else regles
    peages = {pays: choisi for pays, choisi in monde.negoce.peages.items() if pays != maison}
    if niveau != regles.peage["par_defaut"]:
        peages[maison] = niveau
    monde.negoce.peages = peages


def sortie_du_pays(monde, maison, bien, vers=POUR_TOUS) -> str:
    """Le niveau que le pays a réglé pour ce bien, vers tous ou vers un seul pays ; libre quand il n'a rien réglé."""
    etat = negoce_de(monde)
    return LIBRE if etat is None else etat.sorties.get(maison, _RIEN).get((bien, vers), (LIBRE,))[0]


def refus_d_une_sortie(lecture, maison, bien, niveau, vers, regles=None) -> str | None:
    """Pourquoi ce pays ne peut pas régler ainsi la sortie de ce bien."""
    refus = refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if negoce_de(lecture.monde) is None:
        return "ce monde n'a pas de négoce"
    regles = charger_regles() if regles is None else regles
    if not isinstance(bien, str) or bien not in _biens.charger_regles().rang:
        return f"bien inconnu : {bien!r}"
    if not isinstance(niveau, str) or niveau not in regles.sorties["niveaux"]:
        return f"niveau invalide : {', '.join(regles.sorties['niveaux'])} attendu, reçu {niveau!r}"
    if vers != POUR_TOUS and (not isinstance(vers, str) or vers == maison or vers not in lecture.par_id or lecture.tete(vers) != vers):
        return "ce n'est pas un autre pays"
    return None


def regler_la_sortie(monde, maison, bien, niveau, vers=POUR_TOUS) -> None:
    """Vaut dès le prochain marché de chaque frontière."""
    sorties = {cle: reglee for cle, reglee in monde.negoce.sorties.get(maison, _RIEN).items() if cle != (bien, vers)}
    if niveau != LIBRE:
        sorties[bien, vers] = (niveau, monde.ticks_ecoules)
    reste = {pays: reglees for pays, reglees in monde.negoce.sorties.items() if pays != maison}
    monde.negoce.sorties = {**reste, maison: dict(sorted(sorties.items()))} if sorties else reste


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
    """Ce que les péages et les droits de sortie ont rapporté au pays au dernier marché de chaque lien."""
    etat = negoce_de(monde)
    return 0.0 if etat is None else math.fsum(etat.recettes.get(maison, {}).values())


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
