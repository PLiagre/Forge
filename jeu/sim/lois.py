"""Les lois d'un pays : des choix durables, payés en Plume, en Sceau ou en Épée.

Une loi donnée ne se reprend pas. Elle change des taux dans le pays (`sim.modificateurs`), fait dériver une jauge ou emplit une
réserve chaque mois (`sim.jauges`), change ce que les vassaux doivent (`sim.vassalite`), le métier de ceux qui mènent les
armées (`sim.rencontres`) ou leur solde (`sim.monnaie`). Les ordres du pays la jugent, puis s'y font avec les années
(`sim.ordres`) ; un ordre mécontent qui tient assez du pays empêche celle qui lui déplaît.

Une loi se donne par une intention (`sim/gestes_d_etat.py`) que le joueur et l'IA (`sim/ordres_ia.py`) déposent par le même
chemin. Les chiffres vivent dans `data/lois.toml` (niveau 2).

Les autres modules du moteur lisent celui-ci : ce qu'il leur prend s'importe dans ses fonctions.
"""
from dataclasses import dataclass, field
import functools
import math
from pathlib import Path
from types import SimpleNamespace

from sim import ordres as _ordres
from sim.lecture_toml import lire_toml
from sim.vassalite import DUS, HOMMES, _raison, _ticks

_CHEMIN = Path(__file__).parents[1] / "data" / "lois.toml"
SOURCE = "loi"
METIER, SOLDE = "metier", "solde"
_FACTEURS = (DUS, HOMMES, SOLDE)


@dataclass(frozen=True)
class Loi:
    """`domaine` : la réserve qui la paie ; `apres` : la loi à donner avant elle ; `contre` : celle qu'elle exclut."""

    identifiant: str
    nom: str
    dit: str
    icone: str
    domaine: str
    cout: float
    apres: str | None
    contre: str | None
    loyaute: dict
    effets: _ordres.Effets
    points: dict
    facteurs: dict
    metier: float


def _lire_une_loi(identifiant, brute, domaines) -> Loi:
    ou = f"lois.{identifiant}"
    _ordres.table(brute, ou, ("nom", "dit", "icone", "domaine", "cout"),
                  ("apres", "contre", "loyaute", "modificateurs", "jauges", "points", METIER, *_FACTEURS))
    if brute["domaine"] not in domaines:
        raise _ordres.OrdreInvalide(f"{ou}.domaine : {', '.join(domaines)} attendu, reçu {brute['domaine']!r}")
    points = _ordres.table(brute.get("points", {}), f"{ou}.points", (), tuple(domaines))
    for reserve, gain in points.items():
        _ordres.nombre(gain, f"{ou}.points.{reserve}", 0)
    lue = Loi(identifiant, _ordres.mot(brute["nom"], f"{ou}.nom"), _ordres.mot(brute["dit"], f"{ou}.dit"),
              _ordres.mot(brute["icone"], f"{ou}.icone"), brute["domaine"], _ordres.nombre(brute["cout"], f"{ou}.cout", 1),
              brute.get("apres"), brute.get("contre"),
              _ordres.lire_la_loyaute(brute.get("loyaute", {}), ou), _ordres.lire_les_effets(brute, ou), dict(sorted(points.items())),
              _ordres.lire_les_facteurs(brute, ou, _FACTEURS), _ordres.nombre(brute.get(METIER, 0), f"{ou}.{METIER}", 0))
    if not (lue.effets.modificateurs or lue.effets.jauges or lue.points or lue.facteurs or lue.metier):
        raise _ordres.OrdreInvalide(f"{ou} : une loi change au moins une chose")
    return lue


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : champs exacts, domaines des réserves, lois d'avant et contraires qui existent et se
    répondent."""
    from sim import jauges
    _ordres.table(document, "lois", ("annees_pour_s_y_faire", "domaines", "lois"))
    _ordres.nombre(document["annees_pour_s_y_faire"], "annees_pour_s_y_faire", 1)
    domaines = _ordres.table(document["domaines"], "domaines", tuple(jauges.charger_regles().points))
    lois = {identifiant: _lire_une_loi(identifiant, brute, domaines) for identifiant, brute in document["lois"].items()}
    vues = set()
    for loi in lois.values():
        ou = f"lois.{loi.identifiant}"
        if loi.apres is not None and (loi.apres not in vues or lois[loi.apres].domaine != loi.domaine):
            raise _ordres.OrdreInvalide(f"{ou}.apres : une loi du même domaine, écrite avant elle, attendue ; reçu {loi.apres!r}")
        if loi.contre is not None and (loi.contre not in lois or lois[loi.contre].contre != loi.identifiant):
            raise _ordres.OrdreInvalide(f"{ou}.contre : une loi qui l'exclut aussi attendue, reçu {loi.contre!r}")
        vues.add(loi.identifiant)
    return SimpleNamespace(annees_pour_s_y_faire=document["annees_pour_s_y_faire"], domaines=domaines, lois=lois)


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    return lire_regles(lire_toml(_CHEMIN))


# --- Ce que le monde garde ----------------------------------------------------------

@dataclass
class Lois:
    """`donnees` : maison → {loi: tick où elle l'a donnée}. Le dictionnaire se remplace quand il change, jamais ne se mute :
    `vassalite.facteurs` s'y fie."""

    donnees: dict = field(default_factory=dict)

    def en_document(self) -> dict:
        return {maison: dict(sorted(lues.items())) for maison, lues in sorted(self.donnees.items())}


def installer(monde) -> None:
    monde.lois = Lois()


def lois_de(monde) -> Lois | None:
    """L'état des lois ; None dans un monde construit à la main."""
    return getattr(monde, "lois", None)


def donnees_par(monde, maison) -> dict:
    """loi → le tick où cette maison l'a donnée."""
    etat = lois_de(monde)
    return {} if etat is None else etat.donnees.get(maison, {})


def _celles_de(monde, maison) -> list:
    lois = charger_regles().lois
    return [lois[loi] for loi in donnees_par(monde, maison)]


# --- Ce que les lois changent -----------------------------------------------------------

def facteur(monde, maison, cle) -> float:
    """Ce que ses lois font d'une part due (`DUS`, `HOMMES`) ou de la solde (`SOLDE`)."""
    return math.prod(loi.facteurs.get(cle, 1) for loi in _celles_de(monde, maison))


def metier(monde, maison) -> float:
    """Ce que ses lois ajoutent au métier de ceux qui mènent ses hommes au combat."""
    return sum(loi.metier for loi in _celles_de(monde, maison))


def points_du_mois(monde, maison) -> dict:
    """réserve → ce que ses lois y versent chaque mois."""
    return _ordres.sommer(loi.points for loi in _celles_de(monde, maison))


def derives_du_mois(monde, maison) -> dict:
    """jauge → ce que ses lois y ajoutent chaque mois."""
    return _ordres.sommer(loi.effets.jauges for loi in _celles_de(monde, maison))


def raisons(monde, maison, ordre) -> list:
    """Ce que cet ordre pense des lois du prince : de moins en moins, à mesure qu'il s'y fait."""
    from sim.constants import CALENDAR_DAYS_PER_YEAR
    regles, tick, donnees = charger_regles(), monde.ticks_ecoules, donnees_par(monde, maison)
    duree = _ticks(regles.annees_pour_s_y_faire * CALENDAR_DAYS_PER_YEAR)
    return [_raison(f"{SOURCE}:{loi}", regles.lois[loi].nom, regles.lois[loi].loyaute[ordre] * (1 - (tick - depuis) / duree), depuis + duree)
            for loi, depuis in donnees.items() if ordre in regles.lois[loi].loyaute and tick - depuis < duree]


# --- Les gestes ---------------------------------------------------------------------------

def cout(monde, maison, loi) -> float:
    """Les points qu'elle coûte à ce prince : plus cher quand il a promis d'entendre ses nobles."""
    return charger_regles().lois[loi].cout * _ordres.facteur(monde, maison, _ordres.LOIS)


def verifier(lecture, maison, loi, libres) -> str | None:
    """Pourquoi `maison` ne peut pas donner cette loi, ou None. `libres()` : réserve → ses points qu'aucun geste déjà déposé
    n'engage, lus en dernier."""
    from sim import jauges
    from sim.negoce import refus_de_prince
    regles, refus, donnees = charger_regles(), refus_de_prince(lecture, maison), donnees_par(lecture.monde, maison)
    if refus is not None:
        return refus
    if lois_de(lecture.monde) is None:
        return "ce monde n'a pas de lois"
    if not isinstance(loi, str) or loi not in regles.lois:
        return f"loi inconnue : {', '.join(regles.lois)} attendu, reçu {loi!r}"
    voulue = regles.lois[loi]
    if loi in donnees:
        return "cette loi est déjà donnée"
    if voulue.contre in donnees:
        return f"vous avez choisi l'autre voie : {regles.lois[voulue.contre].nom}"
    if voulue.apres is not None and voulue.apres not in donnees:
        return f"il faut d'abord : {regles.lois[voulue.apres].nom}"
    ordre = _ordres.qui_s_oppose(lecture, maison, voulue.loyaute)
    if ordre is not None:
        return _ordres.charger_regles().ordres[ordre].oppose
    demandes, reste = cout(lecture.monde, maison, loi), libres()[voulue.domaine]
    return jauges.refus_faute_de_points(lecture._regles_des_jauges, voulue.domaine, demandes, reste) if reste < demandes else None


def donner(monde, maison, loi, points) -> None:
    """Paie la loi de ces points et la donne : ses taux se posent pour toujours."""
    from sim import jauges
    from sim.modificateurs import poses_d_un_choix
    etat, voulue = lois_de(monde), charger_regles().lois[loi]
    jauges.depenser(monde, maison, {voulue.domaine: points}, jauges.charger_regles())
    etat.donnees = {**etat.donnees, maison: {**etat.donnees.get(maison, {}), loi: monde.ticks_ecoules}}
    poses_d_un_choix(monde, f"loi-{loi}", voulue.nom, f"{SOURCE}:{loi}:{maison}", maison, voulue.effets.modificateurs)
