"""Les marchandises : ce qu'une province a de chaque bien, ce qu'elle en fait, ce que ses gens en usent, et son prix.

Une fois par mois, à son jour, une province produit (`sim.productions`), mange et use, perd ce qui se gâte, puis refait
ses prix ; les marchands portent ensuite ce qui vaut plus cher chez la voisine (`sim.negoce`). Un prix naît du stock : le
bien vaut son prix d'ordinaire quand la province en a sa réserve, le double quand il ne lui en reste que le quart.

Aucun kilo ne naît ni ne se perd hors du compte : ce que le monde porte vaut ce qu'il portait le premier jour, plus ce
qui a été produit et ce que l'Orient a apporté, moins ce qui a été mangé, employé, gâté et emporté par l'Orient
(`ecarts_du_compte`). Le grain n'est pas ici : il se compte au jour, dans les paniers du moteur, et `sim.marche` en fait
le prix.

Les biens vivent dans `data/biens.toml`, ce que le monde en porte le premier jour dans `data/marches-1400.json`.
"""
from dataclasses import dataclass, field
import functools
import json
import math
from pathlib import Path
from typing import NamedTuple

import sim.constants as _constantes
from sim import monnaie as _monnaie
from sim import productions as _productions
from sim.lecture_toml import lire_toml

_DONNEES = Path(__file__).parents[1] / "data"
_CHEMIN, CHEMIN_DU_PREMIER_JOUR = _DONNEES / "biens.toml", _DONNEES / "marches-1400.json"
GRAIN = "grain"
FAMILLES = ("table", "matiere", "ouvrage", "luxe")
KG_PAR_TONNE = 1000.0
# Une élasticité, une richesse se donnent en quarts : la puissance se calcule alors en racines et en produits, les mêmes
# sur toutes les machines.
_QUARTS, _QUARTS_AU_PLUS = 4, 8
# Ce que l'Orient remporte suit ce qu'il apporte de ce bien.
_BIEN_QUI_PAIE_LE_RETOUR = "epices"
# Ce qu'une province sans usage d'un bien en garde quand même comme réserve : un prix se lit partout.
_RESERVE_AU_MOINS_KG = 1.0
# Avec combien de décimales le premier jour garde l'abondance des pièces.
_DECIMALES_DE_L_ABONDANCE = 4

_SECTIONS = {
    "prix": ("au_moins", "au_plus", "pieces_par_habitant", "abondance_au_moins", "abondance_au_plus", "abondance_par_mois",
             "habitude_par_mois"),
    "reserve": ("par_mois", "envois_par_mois"),
    "mois": ("part_mangee", "part_employee", "part_de_la_bourse"),
    "achats": ("besoins_au_plus",),
    "orient": ("prix", "pente", "au_plus", "prix_au_plus", "achats_au_plus", "part_du_stock", "achats"),
    GRAIN: ("nom", "du", "le", "famille"),
}
_PARTS = {"abondance_par_mois", "habitude_par_mois", "par_mois", "envois_par_mois", "part_mangee", "part_employee",
          "part_de_la_bourse", "part_du_stock"}
_CHAMPS_D_UN_BIEN = ("id", "nom", "du", "le", "famille", "prix", "besoin", "elasticite", "richesse", "perte", "reserve",
                     "encombrement")


class BiensInvalides(ValueError):
    """Une donnée des marchandises que le monde refuse, avec le champ qu'elle nomme."""


@dataclass(frozen=True)
class Bien:
    """Un bien. `prix` : florins du kilo, d'ordinaire. `besoin` : kilos par habitant et par mois. `elasticite`, `richesse` :
    en quarts. `perte` : la part qui se gâte en un mois. `reserve` : en mois d'usage."""

    id: str
    nom: str
    du: str
    le: str
    famille: str
    prix: float
    besoin: float
    elasticite: int
    richesse: int
    perte: float
    reserve: float
    encombrement: float


@dataclass(frozen=True)
class Regles:
    """`biens` : les dix-neuf biens du mois, dans l'ordre du fichier ; `rang` : identifiant → sa place parmi eux."""

    prix: dict
    reserve: dict
    mois: dict
    achats: dict
    orient: dict
    grain: dict
    biens: tuple
    rang: dict


class Mois(NamedTuple):
    """Ce que le dernier mois a fait des biens d'une province, en kilos : par bien, et `faits` par façon de produire."""

    produits: list
    manges: list
    employes: list
    perdus: list
    recus: list
    partis: list
    faits: list


@dataclass(slots=True)
class Etal:
    """Le marché d'une province. `magasins`, `reserves`, `prix`, `habituels` : par bien, en kilos et en florins du kilo.
    `envois` : ce qu'elle envoie par mois, en moyenne. `abondance` : ce que ses pièces font à tous ses prix. `partis`,
    `recus` : les kilos passés ses portes depuis son dernier jour de marché ; `achats` : les florins qu'elle peut encore
    mettre ce mois-ci dans ce qui vient de dehors."""

    magasins: list
    reserves: list
    envois: list
    prix: list
    habituels: list
    abondance: float
    partis: list
    recus: list
    achats: float = 0.0
    mois: Mois | None = None


@dataclass
class Biens:
    """`etals` : cell_id → le marché de la province, dans l'ordre des cellules. Les autres champs comptent les kilos de
    chaque bien depuis le premier jour."""

    etals: dict
    depart: list
    produits: list
    venus: list
    manges: list
    employes: list
    perdus: list
    emportes: list

    def en_document(self) -> dict:
        return {"etals": {str(cid): {"magasins": etal.magasins, "reserves": etal.reserves, "abondance": etal.abondance}
                          for cid, etal in sorted(self.etals.items())},
                "comptes": {nom: getattr(self, nom) for nom in COMPTES}}


COMPTES = ("depart", "produits", "venus", "manges", "employes", "perdus", "emportes")


# --- Les données ------------------------------------------------------------------

def _refuser(ou, attendu, recu):
    raise BiensInvalides(f"{ou} : {attendu} attendu, reçu {recu!r}")


def _nombre(valeur, ou, maximum=math.inf, minimum=0) -> float:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not minimum <= valeur <= maximum:
        _refuser(ou, f"nombre de {minimum} à {maximum}", valeur)
    return valeur


def _quarts(valeur, ou) -> int:
    quarts = _nombre(valeur, ou, _QUARTS_AU_PLUS / _QUARTS) * _QUARTS
    if quarts != int(quarts):
        _refuser(ou, "un multiple de un quart", valeur)
    return int(quarts)


def _lire_un_bien(brut) -> Bien:
    ou = f"biens.{brut.get('id')}" if isinstance(brut, dict) else "biens"
    if not isinstance(brut, dict) or set(brut) != set(_CHAMPS_D_UN_BIEN):
        _refuser(ou, ", ".join(_CHAMPS_D_UN_BIEN), brut)
    for champ in ("id", "nom", "du", "le"):
        if not isinstance(brut[champ], str) or not brut[champ].strip():
            _refuser(f"{ou}.{champ}", "un texte", brut[champ])
    if brut["famille"] not in FAMILLES:
        _refuser(f"{ou}.famille", f"une de {', '.join(FAMILLES)}", brut["famille"])
    for champ in ("prix", "reserve", "encombrement"):
        if _nombre(brut[champ], f"{ou}.{champ}") <= 0:
            _refuser(f"{ou}.{champ}", "un nombre strictement positif", brut[champ])
    return Bien(brut["id"], brut["nom"], brut["du"], brut["le"], brut["famille"], brut["prix"] / KG_PAR_TONNE,
                _nombre(brut["besoin"], f"{ou}.besoin") * _productions.part_du_mois(),
                _quarts(brut["elasticite"], f"{ou}.elasticite"), _quarts(brut["richesse"], f"{ou}.richesse"),
                _nombre(brut["perte"], f"{ou}.perte", 1), brut["reserve"], brut["encombrement"])


def lire_regles(document) -> Regles:
    """Valide un document déjà lu : sections et champs exacts, biens uniques, parts entre 0 et 1."""
    if not isinstance(document, dict) or set(document) != {*_SECTIONS, "biens"}:
        _refuser("biens.toml", ", ".join((*_SECTIONS, "biens")), sorted(document))
    for section, champs in _SECTIONS.items():
        if not isinstance(document[section], dict) or set(document[section]) != set(champs):
            _refuser(section, ", ".join(champs), document[section])
        for champ, valeur in document[section].items():
            if section != GRAIN and champ != "achats":
                _nombre(valeur, f"{section}.{champ}", 1 if champ in _PARTS else math.inf)
    prix = document["prix"]
    if not 0 < prix["au_moins"] < 1 < prix["au_plus"] or not 0 < prix["abondance_au_moins"] <= 1 <= prix["abondance_au_plus"]:
        _refuser("prix", "des bornes de part et d'autre du prix d'ordinaire", prix)
    if prix["pieces_par_habitant"] <= 0:
        _refuser("prix.pieces_par_habitant", "un nombre strictement positif", prix["pieces_par_habitant"])
    biens = tuple(_lire_un_bien(brut) for brut in document["biens"])
    rang = {bien.id: k for k, bien in enumerate(biens)}
    if len(rang) != len(biens) or GRAIN in rang:
        _refuser("biens", "un identifiant par bien, et jamais le grain", [bien.id for bien in biens])
    achats = document["orient"]["achats"]
    if not isinstance(achats, dict) or set(achats) - set(rang):
        _refuser("orient.achats", "des biens de ce fichier", achats)
    orient = {**document["orient"], "achats": tuple((rang[bien], _nombre(part, f"orient.achats.{bien}")) for bien, part in achats.items())}
    return Regles(prix, document["reserve"], document["mois"], document["achats"], orient, document[GRAIN], biens, rang)


@functools.lru_cache(maxsize=None)
def charger_regles() -> Regles:
    """`data/biens.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


# --- Lire -------------------------------------------------------------------------

def biens_de(monde) -> Biens | None:
    """Les marchandises du monde ; None pour un monde construit à la main, qui n'en a pas."""
    return getattr(monde, "biens", None)


def puissance(nombre, quarts) -> float:
    """`nombre` à la puissance `quarts` / 4, en racines et en produits : le même résultat sur toutes les machines."""
    if quarts == 0:
        return 1.0
    if quarts % _QUARTS == 0:
        racine, reste = nombre, quarts // _QUARTS
    elif quarts % (_QUARTS // (1 + 1)) == 0:
        racine, reste = math.sqrt(nombre), quarts // (_QUARTS // (1 + 1))
    else:
        racine, reste = math.sqrt(math.sqrt(nombre)), quarts
    produit = racine
    for _fois in range(reste - 1):
        produit *= racine
    return produit


def rarete(reserve, stock, au_moins, au_plus) -> float:
    """Ce que la rareté fait au prix : 1 quand la province a sa réserve, 2 quand il ne lui en reste que le quart."""
    if stock <= 0:
        return au_plus
    cherte = math.sqrt(reserve / stock)
    return au_moins if cherte < au_moins else au_plus if cherte > au_plus else cherte


def abondance_voulue(fortune, gens, prix) -> float:
    """Ce que les pièces d'une province font à tous ses prix : 1 quand chacun porte ce qu'il porte d'ordinaire."""
    if gens <= 0 or fortune <= 0:
        return prix["abondance_au_moins"]
    return min(prix["abondance_au_plus"],
               max(prix["abondance_au_moins"], math.sqrt(fortune / gens / prix["pieces_par_habitant"])))


def ecarts_du_compte(etat) -> list:
    """Par bien, les kilos que le monde porte et que le compte n'explique pas : zéro, aux arrondis près."""
    return [math.fsum(etal.magasins[b] for etal in etat.etals.values())
            - math.fsum((etat.depart[b], etat.produits[b], etat.venus[b], -etat.manges[b], -etat.employes[b], -etat.perdus[b],
                         -etat.emportes[b]))
            for b in range(len(etat.depart))]


# --- Le mois d'une province ------------------------------------------------------------

class _MoisDuMonde:
    """Ce que toutes les provinces d'un jour lisent des règles, une fois."""

    def __init__(self, monde, etat):
        from sim import paysage
        self.monde, self.etat, self.regles = monde, etat, charger_regles()
        self.productions, self.paysage = _productions.charger_regles(), paysage.charger_regles()
        self.apports = _productions.apports_des_batiments(monde, self.productions)
        self.bourses = _monnaie.monnaie_de(monde).bourses
        self.communs = [bien.prix for bien in self.regles.biens]

    def jouer(self, cid) -> None:
        """La province produit, use, perd ce qui se gâte, puis refait sa réserve et ses prix."""
        etal, terroir, cellule = self.etat.etals[cid], self.monde.terroirs[cid], self.monde.cells[cid]
        regles, fortune, gens = self.regles, math.fsum(self.bourses[cid]), cellule.population
        prix, au_moins, au_plus = etal.prix, regles.prix["au_moins"], regles.prix["au_plus"]
        etal.achats = regles.mois["part_de_la_bourse"] * fortune
        etal.abondance += regles.prix["abondance_par_mois"] * (abondance_voulue(fortune, gens, regles.prix) - etal.abondance)
        ordinaires = [commun * etal.abondance for commun in self.communs]
        for b, stock in enumerate(etal.magasins):
            prix[b] = ordinaires[b] * rarete(etal.reserves[b], stock, au_moins, au_plus)
        mois = Mois(*([0.0] * len(prix) for _ in range(len(Mois._fields) - 1)), [0.0] * len(self.productions.facons))
        mois.recus[:], mois.partis[:] = etal.recus, etal.partis
        usages = self._produire(cid, etal, terroir, ordinaires, mois)
        if terroir.orient:
            self._recevoir_l_orient(cid, etal, terroir, usages, mois)
        self._user(etal, terroir, ordinaires, gens, usages, mois)
        lent, envois_lents, habitude = regles.reserve["par_mois"], regles.reserve["envois_par_mois"], regles.prix["habitude_par_mois"]
        for b, bien in enumerate(regles.biens):
            etal.envois[b] += envois_lents * (etal.partis[b] - etal.envois[b])
            voulue = max(_RESERVE_AU_MOINS_KG, bien.reserve * (usages[b] + etal.envois[b]))
            etal.reserves[b] += lent * (voulue - etal.reserves[b])
            prix[b] = ordinaires[b] * rarete(etal.reserves[b], etal.magasins[b], au_moins, au_plus)
            etal.habituels[b] += habitude * (prix[b] - etal.habituels[b])
            etal.partis[b] = etal.recus[b] = 0.0
        etal.mois = mois

    def _produire(self, cid, etal, terroir, ordinaires, mois) -> list:
        """Chaque façon donne selon ce que son bien laisse, et s'arrête quand ce qu'elle emploie manque. Rend, par bien, ce
        que les façons en auraient employé si rien ne manquait."""
        regles, stocks, prix, etat = self.productions, etal.magasins, etal.prix, self.etat
        usages, au_plus = [0.0] * len(prix), self.regles.mois["part_employee"]
        possibles = _productions.capacites(self.monde.cells[cid], terroir, self.paysage, self.apports.get(cid, ()))
        for rang, (facon, possible) in enumerate(zip(regles.facons, possibles)):
            if possible <= 0:
                continue
            bien, reste = facon.bien, prix[facon.bien]
            for matiere, kilos in facon.emploie:
                reste -= prix[matiere] * kilos
            fait = possible * _productions.part_faite(regles.offre, facon.sorte, reste / (facon.gain * etal.abondance))
            for matiere, kilos in facon.emploie:
                usages[matiere] += fait * kilos
            for matiere, kilos in facon.emploie:
                if fait * kilos > stocks[matiere] * au_plus:
                    fait = stocks[matiere] * au_plus / kilos
            if fait <= 0:
                continue
            for matiere, kilos in facon.emploie:
                employe = fait * kilos
                stocks[matiere] -= employe
                mois.employes[matiere] += employe
                etat.employes[matiere] += employe
            stocks[bien] += fait
            mois.produits[bien] += fait
            mois.faits[rang] = fait
            etat.produits[bien] += fait
        return usages

    def _recevoir_l_orient(self, cid, etal, terroir, usages, mois) -> None:
        """Les marchands d'Orient livrent d'autant plus que le bien se vend cher, et remportent des biens du pays : les pièces
        qu'ils gagnent de plus quittent le monde."""
        regles, prix, stocks, etat, florins = self.regles.orient, etal.prix, etal.magasins, self.etat, 0.0
        epices = math.fsum(kilos for bien, kilos in terroir.orient if bien == self.regles.rang[_BIEN_QUI_PAIE_LE_RETOUR])
        for bien, part in regles["achats"]:
            voulus = part * epices * min(regles["achats_au_plus"], max(0.0, regles["prix_au_plus"] - prix[bien] / self.communs[bien]))
            emportes = min(voulus, stocks[bien] * regles["part_du_stock"])
            usages[bien] += voulus
            stocks[bien] -= emportes
            mois.partis[bien] += emportes
            etat.emportes[bien] += emportes
            florins += emportes * prix[bien]
        for bien, possible in terroir.orient:
            au_kilo = self.communs[bien] * regles["prix"]
            venus = min(possible * min(regles["au_plus"], max(0.0, regles["pente"] * (prix[bien] / self.communs[bien] - regles["prix"]))),
                        max(0.0, etal.achats + florins) / au_kilo)
            stocks[bien] += venus
            mois.recus[bien] += venus
            etat.venus[bien] += venus
            florins -= venus * au_kilo
        etal.achats += florins
        _monnaie.solder_avec_l_orient(self.monde, cid, florins)

    def _user(self, etal, terroir, ordinaires, gens, usages, mois) -> None:
        """Les gens usent selon leur besoin, leurs goûts, l'abondance de leurs pièces et le prix ; le reste se gâte."""
        regles, stocks, prix, etat = self.regles, etal.magasins, etal.prix, self.etat
        au_plus, part_mangee = regles.achats["besoins_au_plus"], regles.mois["part_mangee"]
        for b, bien in enumerate(regles.biens):
            if bien.besoin and gens > 0:
                besoin = bien.besoin * gens * terroir.gouts[b] * puissance(etal.abondance, bien.richesse)
                usages[b] += besoin
                manges = min(besoin * min(au_plus, puissance(ordinaires[b] / prix[b], bien.elasticite)), stocks[b] * part_mangee)
                stocks[b] -= manges
                mois.manges[b] = manges
                etat.manges[b] += manges
            if bien.perte:
                perdus = stocks[b] * bien.perte
                stocks[b] -= perdus
                mois.perdus[b] = perdus
                etat.perdus[b] += perdus


def avancer(monde) -> None:
    """Les provinces dont c'est le jour de marché font leur mois."""
    etat = biens_de(monde)
    if etat is None:
        return
    jour = None
    for cid in provinces_du_jour(monde, etat):
        jour = _MoisDuMonde(monde, etat) if jour is None else jour
        jour.jouer(cid)


def provinces_du_jour(monde, etat) -> list:
    """Les provinces qui tiennent marché aujourd'hui : chacune une fois par mois, à son rang."""
    mois = _constantes.FENETRE_FLUX_TICKS
    return list(etat.etals)[monde.ticks_ecoules % mois::mois]


# --- Le premier jour ----------------------------------------------------------------

def _compter(etals, nombre) -> list:
    return [math.fsum(etal.magasins[b] for etal in etals.values()) for b in range(nombre)]


def _mois_d_avant(manges, faits) -> Mois:
    """Le mois d'avant le premier jour, d'après ce que les gens ont usé et ce que chaque façon a fait."""
    produits, employes, rien = [0.0] * len(manges), [0.0] * len(manges), [0.0] * len(manges)
    for facon, fait in zip(_productions.charger_regles().facons, faits):
        produits[facon.bien] += fait
        for matiere, kilos in facon.emploie:
            employes[matiere] += fait * kilos
    return Mois(produits, manges, employes, rien, list(rien), list(rien), faits)


class _Tenu(NamedTuple):
    """Ce qu'une province tient le premier jour. `partis`, `abondance`, `achats` : le mois en cours, commencé à son dernier jour de
    marché ; nuls quand elle n'en a encore tenu aucun."""

    stocks: list
    reserves: list
    envois: list
    partis: list
    mois: Mois | None = None
    abondance: float | None = None
    achats: float | None = None


def _poser(monde, tenus) -> None:
    """`tenus` : cell_id → le `_Tenu` de la province."""
    regles, monnaie = charger_regles(), _monnaie.monnaie_de(monde)
    nombre, etals = len(regles.biens), {}
    for cid, cellule in sorted(monde.cells.items()):
        tenu, fortune = tenus[cid], math.fsum(monnaie.bourses[cid])
        reserves = [max(_RESERVE_AU_MOINS_KG, reserve) for reserve in tenu.reserves]
        abondance = abondance_voulue(fortune, cellule.population, regles.prix) if tenu.abondance is None else tenu.abondance
        prix = [bien.prix * abondance * rarete(reserve, stock, regles.prix["au_moins"], regles.prix["au_plus"])
                for bien, reserve, stock in zip(regles.biens, reserves, tenu.stocks)]
        etals[cid] = Etal(tenu.stocks, reserves, tenu.envois, prix, list(prix), abondance, tenu.partis, [0.0] * nombre,
                          regles.mois["part_de_la_bourse"] * fortune if tenu.achats is None else tenu.achats, tenu.mois)
    monde.biens = Biens(etals, _compter(etals, nombre), *([0.0] * nombre for _ in range(len(COMPTES) - 1)))


def installer_a_neuf(monde) -> None:
    """Pose un marché que rien n'a encore usé : chaque province a la réserve de ses seuls gens. C'est d'où part le calcul du
    premier jour (`premier_marche.py`)."""
    regles = charger_regles()
    tenus = {}
    for cid, cellule in monde.cells.items():
        gouts = monde.terroirs[cid].gouts
        reserves = [bien.reserve * bien.besoin * cellule.population * gout for bien, gout in zip(regles.biens, gouts)]
        tenus[cid] = _Tenu(list(reserves), reserves, [0.0] * len(reserves), [0.0] * len(reserves))
    _poser(monde, tenus)


def document_du_premier_jour(monde) -> dict:
    """Ce qu'écrit `data/marches-1400.json` d'un marché qui a trouvé son assiette : par province, des kilos entiers de chaque bien
    (stock, réserve, envois, ce que ses gens ont usé au dernier mois, ce qui en est parti depuis), puis de ce que chaque façon y a
    fait, et pour finir l'abondance de ses pièces et les florins qu'elle peut encore mettre ce mois-ci au loin."""
    return {"biens": [bien.id for bien in charger_regles().biens],
            "facons": [facon.id for facon in _productions.charger_regles().facons],
            "provinces": {str(cid): [*([round(kilos) for kilos in liste]
                                       for liste in (etal.magasins, etal.reserves, etal.envois, etal.mois.manges, etal.partis, etal.mois.faits)),
                                     [round(etal.abondance, _DECIMALES_DE_L_ABONDANCE), round(etal.achats)]]
                          for cid, etal in sorted(biens_de(monde).etals.items())}}


@functools.lru_cache(maxsize=None)
def premier_jour() -> dict:
    """`data/marches-1400.json`, lu une fois par processus : nul ne change ce qu'il rend."""
    return json.loads(CHEMIN_DU_PREMIER_JOUR.read_text(encoding="utf-8"))


def installer(monde) -> None:
    """Les marchés du 1er janvier 1400, tels que `data/marches-1400.json` les donne."""
    document, regles = premier_jour(), charger_regles()
    if (document["biens"] != [bien.id for bien in regles.biens] or set(document["provinces"]) != {str(cid) for cid in monde.cells}
            or document["facons"] != [facon.id for facon in _productions.charger_regles().facons]):
        _refuser(CHEMIN_DU_PREMIER_JOUR.name, "les biens, les façons et les provinces du jeu", document["biens"])
    tenus = {}
    for cid in monde.cells:
        stocks, reserves, envois, manges, partis, faits, (abondance, achats) = (
            [float(nombre) for nombre in liste] for liste in document["provinces"][str(cid)])
        tenus[cid] = _Tenu(stocks, reserves, envois, partis, _mois_d_avant(manges, faits), abondance, achats)
    _poser(monde, tenus)
