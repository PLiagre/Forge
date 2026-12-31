"""Les dettes des princes : le prêt d'un banquier, l'intérêt du mois, l'échéance, la banqueroute ; et la monnaie affaiblie.

Un prêt prend ses pièces à la bourse d'un bourg de marchands et les porte au trésor ; l'intérêt, chaque mois, puis le
principal, à l'échéance ou plus tôt, refont le chemin inverse. Affaiblir sa monnaie fait passer au trésor une part de
toutes les bourses du pays. Aucune pièce ne naît : la confiance, elle, se perd.

Les chiffres vivent dans `data/dette.toml` (niveau 2).
"""
from dataclasses import dataclass, field, replace
import functools
import math
from pathlib import Path

import sim.constants as _constantes
from sim import monnaie as _monnaie
from sim.lecture_toml import lire_toml

_CHEMIN = Path(__file__).parents[1] / "data" / "dette.toml"
RENOM = "renom"
_BORNE_DU_RENOM = 100

_SECTIONS = {
    "credit": ("mois_de_recettes", "part_du_bourg", "au_moins_florins", "interet", "interet_du_plafond",
               "interet_du_renom", "interet_de_la_monnaie"),
    "pret": ("annees", "prolongation_annees", "prolongation_interet", "prolongation_renom", "mois_avant_la_banqueroute",
             "banqueroute_renom", "banqueroute_annees"),
    "monnaie": ("part_des_bourses", "renom", "concorde", "annees", "repos_annees", "crainte"),
    "banquiers": ("places",),
    "ia": ("mois_a_tenir", "mois_apres_avoir_rendu"),
}
_NEGATIFS = {"prolongation_renom", "banqueroute_renom", "renom", "concorde"}
_PARTS = {"part_du_bourg", "part_des_bourses", "interet", "interet_du_plafond", "interet_du_renom",
          "interet_de_la_monnaie", "prolongation_interet", "crainte"}


class DetteInvalide(ValueError):
    """Une donnée de la dette que le monde refuse, avec le champ qu'elle nomme."""


@dataclass(frozen=True)
class Pret:
    """`cell_id` : le bourg qui prête. `taux` : l'intérêt d'un an, en part du principal. `retard` : les mois de suite dont
    l'intérêt n'a pas été payé en entier."""

    identifiant: int
    maison: str
    cell_id: int
    principal: float
    taux: float
    debut: int
    echeance: int
    retard: int = 0

    def en_document(self) -> dict:
        return {champ: getattr(self, champ) for champ in self.__dataclass_fields__}


@dataclass
class Dettes:
    """`banqueroutes` : pays → le tick de la dernière. `affaiblies` : pays → le tick où il a refondu sa monnaie."""

    prets: list = field(default_factory=list)
    accordes: int = 0
    banqueroutes: dict = field(default_factory=dict)
    affaiblies: dict = field(default_factory=dict)

    def en_document(self) -> dict:
        return {"prets": [pret.en_document() for pret in self.prets], "accordes": self.accordes,
                "banqueroutes": dict(sorted(self.banqueroutes.items())),
                "affaiblies": dict(sorted(self.affaiblies.items()))}


@dataclass(frozen=True)
class Credit:
    """`plafond` : ce que les banquiers lui prêteraient en tout ; `du` : ce qu'il doit ; `taux` : l'intérêt d'un nouveau
    prêt ; `refus` : pourquoi nul ne lui prête, ou None."""

    plafond: float
    du: float
    taux: float
    refus: str | None

    @property
    def reste(self) -> float:
        return 0.0 if self.refus is not None else max(0.0, self.plafond - self.du)


def lire_regles(document) -> dict:
    """Valide un document déjà lu : sections et champs exacts, parts entre 0 et 1."""
    if not isinstance(document, dict) or set(document) != set(_SECTIONS):
        raise DetteInvalide(f"sections {sorted(_SECTIONS)} attendues")
    for section, champs in _SECTIONS.items():
        if not isinstance(document[section], dict) or set(document[section]) != set(champs):
            raise DetteInvalide(f"{section} : champs {', '.join(champs)} attendus")
        for champ, valeur in document[section].items():
            if champ == "places":
                continue
            bornes = (-_BORNE_DU_RENOM, 0) if champ in _NEGATIFS else (0, 1 if champ in _PARTS else math.inf)
            if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not bornes[0] <= valeur <= bornes[1]:
                raise DetteInvalide(f"{section}.{champ} : nombre de {bornes[0]} à {bornes[1]} attendu, reçu {valeur!r}")
    from sim import negoce
    places = negoce.charger_regles().places
    inconnues = [nom for nom in document["banquiers"]["places"] if nom not in places]
    if inconnues:
        raise DetteInvalide(f"banquiers.places : inconnues de data/negoce.toml : {', '.join(inconnues)}")
    sieges = sorted((places[nom].cell_id, places[nom].rang) for nom in set(document["banquiers"]["places"]))
    return {**document, "sieges": dict(sieges)}


@functools.lru_cache(maxsize=None)
def charger_regles() -> dict:
    """`data/dette.toml`, lu une fois par processus : nul ne change ce qu'il rend. `sieges` : cell_id → rang du lieu des
    banquiers."""
    return lire_regles(lire_toml(_CHEMIN))


def dettes_de(monde) -> Dettes | None:
    """Les dettes du monde ; None pour un monde construit à la main, qui n'en a pas."""
    return getattr(monde, "dettes", None)


def installer(monde) -> None:
    monde.dettes = Dettes()


def _ticks(annees) -> int:
    return math.ceil(annees * _constantes.CALENDAR_DAYS_PER_YEAR / _constantes.TICK_DURATION_DAYS)


def prets_de(monde, maison) -> list:
    etat = dettes_de(monde)
    return [] if etat is None else [pret for pret in etat.prets if pret.maison == maison]


def du_par(monde, maison) -> float:
    return math.fsum(pret.principal for pret in prets_de(monde, maison))


def monnaie_affaiblie(monde, maison, regles=None) -> bool:
    """Vrai tant que le pays traîne le souvenir d'une monnaie refondue."""
    etat = dettes_de(monde)
    if etat is None or maison not in etat.affaiblies:
        return False
    regles = charger_regles() if regles is None else regles
    return monde.ticks_ecoules - etat.affaiblies[maison] < _ticks(regles["monnaie"]["annees"])


def pays_a_la_monnaie_affaiblie(monde) -> frozenset:
    etat = dettes_de(monde)
    if etat is None or not etat.affaiblies:
        return frozenset()
    regles = charger_regles()
    return frozenset(maison for maison in etat.affaiblies if monnaie_affaiblie(monde, maison, regles))


# --- Le crédit d'un prince --------------------------------------------------------------------

def fin_de_la_banqueroute(monde, maison, regles) -> int | None:
    """Le tick où l'on oubliera la banqueroute de ce pays ; None quand elle est oubliée, ou qu'il n'en a pas fait."""
    etat = dettes_de(monde)
    if etat is None or maison not in etat.banqueroutes:
        return None
    fin = etat.banqueroutes[maison] + _ticks(regles["pret"]["banqueroute_annees"])
    return fin if monde.ticks_ecoules < fin else None


def credit(monde, lecture, maison) -> Credit:
    """Ce que valent aujourd'hui sa parole et ses recettes devant un banquier ; `Lecture.credit` ne le compte qu'une fois."""
    regles = charger_regles()
    etat, donnees, du = dettes_de(monde), regles["credit"], du_par(monde, maison)
    if etat is None:
        return Credit(0.0, 0.0, 0.0, "ce monde n'a pas de banquiers")
    recettes = _monnaie.recettes_ordinaires(monde.monnaie, maison) or _monnaie.recettes_prevues(monde, maison)
    plafond = donnees["mois_de_recettes"] * recettes
    part = min(1.0, du / plafond) if plafond > 0 else 1.0
    taux = (donnees["interet"] + donnees["interet_du_plafond"] * part
            + donnees["interet_du_renom"] * max(0.0, -lecture.renom(maison)) / _BORNE_DU_RENOM
            + donnees["interet_de_la_monnaie"] * monnaie_affaiblie(monde, maison, regles))
    refus, fin = None, fin_de_la_banqueroute(monde, maison, regles)
    if fin is not None:
        refus = f"banqueroute : nul ne vous prête avant le {_constantes.dire_date(fin)}"
    elif any(pret.retard for pret in prets_de(monde, maison)):
        refus = "vos intérêts sont en retard : payez-les d'abord"
    elif plafond - du < donnees["au_moins_florins"]:
        refus = "vous devez déjà tout ce que vos recettes permettent"
    return Credit(plafond, du, taux, refus)


def offres(monde, lecture, maison) -> list:
    """`(cell_id, florins)` : ce que chaque place de banquiers lui prêterait aujourd'hui, la plus riche d'abord, et parmi
    les égales la plus proche. Une place assiégée, ou d'un pays en guerre avec le sien, ne prête pas."""
    from sim.guerre import places_assiegees
    regles, reste = charger_regles(), lecture.credit(maison).reste
    if not reste:
        return []
    fermees, ennemis, donnees = places_assiegees(monde), lecture.ennemis(maison), regles["credit"]
    trouvees = []
    for cid, rang in regles["sieges"].items():
        if cid in fermees or lecture.tenants.get(cid) in ennemis or cid not in monde.monnaie.bourses:
            continue
        florins = math.floor(min(reste, donnees["part_du_bourg"] * monde.monnaie.bourses[cid][rang]))
        if florins >= donnees["au_moins_florins"]:
            trouvees.append((cid, florins))
    fiche = lecture.par_id[maison]
    return sorted(trouvees, key=lambda offre: (-offre[1], jours_jusqu_au_siege(monde, offre[0], fiche), offre[0]))


def empruntables(monde, lecture, maison) -> float:
    """Tout ce que les banquiers lui prêteraient, place après place."""
    return min(lecture.credit(maison).reste, math.fsum(florins for _cid, florins in offres(monde, lecture, maison)))


def verifier_emprunt(monde, lecture, maison, cell_id, florins, deposes=()) -> str | None:
    """Le refus d'un emprunt de tant de florins à cette place, ou None. `deposes` : les florins déjà demandés ce jour."""
    from sim.negoce import refus_de_prince
    refus = refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if isinstance(florins, bool) or not isinstance(florins, int) or florins <= 0:
        return f"florins : un entier positif attendu, reçu {florins!r}"
    if lecture.credit(maison).refus is not None:
        return lecture.credit(maison).refus
    if deposes:
        return "un emprunt est déjà demandé aujourd'hui"
    offerts = dict(offres(monde, lecture, maison)).get(cell_id)
    if offerts is None:
        return "aucun banquier de cette place ne vous prête"
    return None if florins <= offerts else f"cette place ne prête que {_monnaie.dire_florins(offerts)}"


def emprunter(monde, maison, cell_id, florins) -> None:
    """Les pièces quittent la bourse de la place et voyagent jusqu'au trésor ; la dette court dès ce jour."""
    from sim.diplomatie import Lecture
    lecture, regles = Lecture(monde), charger_regles()
    if verifier_emprunt(monde, lecture, maison, cell_id, florins) is not None:
        return
    etat, dettes = monde.monnaie, monde.dettes
    taux = lecture.credit(maison).taux
    etat.bourses[cell_id][regles["sieges"][cell_id]] -= florins
    fiche = lecture.par_id[maison]
    _monnaie.envoyer(etat, monde.ticks_ecoules + jours_jusqu_au_siege(monde, cell_id, fiche), maison, _monnaie.EMPRUNTS,
                     florins)
    dettes.prets = [*dettes.prets, Pret(dettes.accordes, maison, cell_id, float(florins), taux, monde.ticks_ecoules,
                                        monde.ticks_ecoules + _ticks(regles["pret"]["annees"]))]
    dettes.accordes += 1


def jours_jusqu_au_siege(monde, cell_id, fiche) -> int:
    """Ce que mettent les pièces d'une place à gagner le trésor d'une maison : les banquiers les envoient par les routes et
    les lignes de mer des marchands. Sans siège sur la carte, elles viennent par la mer."""
    from sim.negoce import jours_de_route
    par_mer = max(1, _constantes.JOURS_DE_MER)
    if fiche.cell_id is None or fiche.cell_id not in monde.cells:
        return par_mer
    return max(1, jours_de_route(monde, fiche.cell_id).get(cell_id, par_mer))


def verifier_remboursement(monde, maison, identifiant, libres, rendus=()) -> tuple:
    """`(refus, prêt)` d'un prêt à rendre en entier avant son terme."""
    pret = next((p for p in prets_de(monde, maison) if p.identifiant == identifiant), None)
    if pret is None:
        return "cette dette n'est pas à vous, ou elle est rendue", None
    if identifiant in rendus:
        return "cette dette se rend déjà", pret
    return (None if libres >= pret.principal else _monnaie.refus_faute_de_pieces(pret.principal, libres)), pret


def rembourser(monde, maison, identifiant) -> None:
    refus, pret = verifier_remboursement(monde, maison, identifiant, _monnaie.tresor_de(monde, maison))
    if refus is None:
        _rendre(monde, pret)


def _rendre(monde, pret) -> None:
    _monnaie.payer(monde, pret.maison, pret.principal, _monnaie.EMPRUNTS, pret.cell_id, charger_regles()["sieges"].get(pret.cell_id, 0))
    monde.dettes.prets = [p for p in monde.dettes.prets if p.identifiant != pret.identifiant]


def interet_du_mois(pret) -> float:
    return pret.principal * pret.taux * _monnaie.part_du_mois()


def interets_du_mois(monde, maison) -> float:
    """Ce que coûtent au mois les dettes de la maison."""
    return math.fsum(interet_du_mois(pret) for pret in prets_de(monde, maison))


def au_mois(monde, engagees) -> None:
    """L'intérêt du mois, dette par dette, puis les échéances. Trop de mois impayés de suite font la banqueroute."""
    dettes = dettes_de(monde)
    if dettes is None or not dettes.prets:
        return
    regles, sieges = charger_regles()["pret"], charger_regles()["sieges"]
    for pret in dettes.prets:
        du = interet_du_mois(pret)
        libres = max(0.0, _monnaie.tresor_de(monde, pret.maison) - engagees.get(pret.maison, 0))
        verse = _monnaie.payer(monde, pret.maison, min(du, libres), _monnaie.INTERETS, pret.cell_id, sieges.get(pret.cell_id, 0))
        _remplacer(dettes, replace(pret, retard=0 if verse >= du else pret.retard + 1))
    for maison in sorted({p.maison for p in dettes.prets if p.retard >= regles["mois_avant_la_banqueroute"]}):
        _faire_banqueroute(monde, maison, regles)
    for pret in [p for p in dettes.prets if p.echeance <= monde.ticks_ecoules]:
        if _monnaie.tresor_de(monde, pret.maison) - engagees.get(pret.maison, 0) >= pret.principal:
            _rendre(monde, pret)
        else:
            _remplacer(dettes, replace(pret, taux=pret.taux + regles["prolongation_interet"],
                                       echeance=monde.ticks_ecoules + _ticks(regles["prolongation_annees"])))
            _deplacer_le_renom(monde, pret.maison, regles["prolongation_renom"])


def _remplacer(dettes, pret) -> None:
    dettes.prets = [pret if p.identifiant == pret.identifiant else p for p in dettes.prets]


def _deplacer_le_renom(monde, maison, points) -> None:
    from sim import jauges
    jauges.deplacer_les_jauges(monde, maison, {RENOM: points}, jauges.charger_regles())


def _faire_banqueroute(monde, maison, regles) -> None:
    """Les banquiers perdent leur principal ; le prince perd du Renom, leur confiance pour des années, et l'estime des
    pays dont les bourgs avaient prêté."""
    from sim import diplomatie
    lecture, dettes = diplomatie.Lecture(monde), monde.dettes
    leses = sorted({lecture.tenants.get(p.cell_id) for p in dettes.prets if p.maison == maison} - {None, maison})
    dettes.prets = [p for p in dettes.prets if p.maison != maison]
    dettes.banqueroutes = {**dettes.banqueroutes, maison: monde.ticks_ecoules}
    _deplacer_le_renom(monde, maison, regles["banqueroute_renom"])
    diplomatie._retenir(monde, [(pays, maison, diplomatie.BANQUEROUTE) for pays in leses if lecture.traite(pays)])


# --- La monnaie affaiblie ---------------------------------------------------------------------------

def _lieux_du_pays(monde, lecture, maison) -> list:
    """`(cell_id, rang, jours jusqu'au siège de son maître)` des lieux du pays, vassaux compris."""
    routes = monde.routes_des_lieux
    du_pays = {indice for indice, nom in enumerate(routes.noms) if lecture.tete(nom) == maison}
    return [(cid, rang, jours[rang]) for cid, (indices, jours) in sorted(routes.par_cellule.items())
            for rang, indice in enumerate(indices) if indice in du_pays]


def gain_de_l_affaiblissement(monde, lecture, maison, regles=None) -> float:
    """Ce que la refonte des monnaies du pays porterait à son trésor."""
    regles = charger_regles() if regles is None else regles
    bourses = monde.monnaie.bourses
    return regles["monnaie"]["part_des_bourses"] * math.fsum(
        bourses[cid][rang] for cid, rang, _jours in _lieux_du_pays(monde, lecture, maison))


def verifier_affaiblissement(monde, lecture, maison, deposes=()) -> str | None:
    from sim.negoce import refus_de_prince
    refus = refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if dettes_de(monde) is None:
        return "ce monde n'a pas de monnaie à refondre"
    dernier, repos = monde.dettes.affaiblies.get(maison), _ticks(charger_regles()["monnaie"]["repos_annees"])
    if dernier is not None and monde.ticks_ecoules < dernier + repos:
        return f"trop tôt : votre monnaie ne se refond plus avant le {_constantes.dire_date(dernier + repos)}"
    return "la refonte est déjà ordonnée" if deposes else None


def affaiblir_la_monnaie(monde, maison) -> None:
    """Une part de chaque bourse du pays part au trésor, comme un impôt ; le Renom tombe le jour même."""
    from sim.diplomatie import Lecture
    lecture = Lecture(monde)
    if verifier_affaiblissement(monde, lecture, maison) is not None:
        return
    regles, etat = charger_regles()["monnaie"], monde.monnaie
    for cid, rang, jours in _lieux_du_pays(monde, lecture, maison):
        pieces = etat.bourses[cid][rang] * regles["part_des_bourses"]
        if pieces > 0:
            etat.bourses[cid][rang] -= pieces
            _monnaie.envoyer(etat, monde.ticks_ecoules + max(1, jours), maison, _monnaie.REFONTE, pieces)
    monde.dettes.affaiblies = {**monde.dettes.affaiblies, maison: monde.ticks_ecoules}
    _deplacer_le_renom(monde, maison, regles["renom"])


def derive_de_la_concorde(monde, maison) -> float:
    """Ce qu'une monnaie affaiblie ôte chaque mois à la Concorde du pays."""
    regles = charger_regles()
    return regles["monnaie"]["concorde"] if monnaie_affaiblie(monde, maison, regles) else 0.0
