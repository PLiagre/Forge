"""Les vassaux : ce qu'ils doivent à leur suzerain, ce qu'ils pensent de lui, et comment il les garde ou les perd.

Un vassal est une maison que le registre attache à un suzerain et qui tient encore un lieu. Une seigneurie de départ est
son propre pays et n'en est pas un ; l'hommage d'un pays à un autre (`World.liens_des_maisons`) relève de la diplomatie.
Un vassal rend une part de ses pièces (`sim.monnaie`) et de son grain (`sim.prelevement`), et ses gens comptent dans les
hommes que le prince tient sous les armes (`sim.guerre`). `facteurs` dit ce que ces devoirs deviennent d'après ce que le
prince exige, ce qu'il a accordé et ce que le vassal refuse.

Son humeur est une somme de raisons nommées, relue sur le monde. Le monde (`World.vassalite`) ne garde que ce qu'un geste
a réglé et ce qui a commencé : des terres qu'on reprend, un refus, une révolte. Au milieu de chaque mois, un vassal
mécontent refuse ses devoirs, puis se révolte ; révolté, il offre son hommage à ses voisins l'un après l'autre
(`sim.diplomatie.Demande`, sorte `HOMMAGE`). La maison du joueur, vassale, ne décide rien d'elle-même.

Chaque geste est une intention (`sim/gestes_d_etat.py`) que le joueur et l'IA (`sim/vassalite_ia.py`) déposent par le
même chemin ; ce module dit pourquoi il se refuse et ce qu'il écrit au monde. Les chiffres vivent dans
`data/vassalite.toml`, les souvenirs dans `data/diplomatie.toml` (niveau 2).

Les autres modules du moteur lisent celui-ci : ce qu'il leur prend s'importe dans ses fonctions.
"""
from dataclasses import dataclass, field, replace
import functools
import math
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField

_CHEMIN = Path(__file__).parents[1] / "data" / "vassalite.toml"
_SEIGNEURIE = "seigneurie"
_MOITIE = 2
_MILLIER = 1000
# La sorte d'une demande : un vassal révolté offre son hommage à un voisin de son suzerain.
HOMMAGE = "hommage"
# Un vassal suit de nouveau ce que le prince demande à tous.
COMME_LES_AUTRES = "comme_les_autres"
# Ce qui a fini : ses terres sont au prince, il a changé de suzerain, il s'est soumis, ou il est rentré chez lui.
ABSORBE, PARTI, SOUMIS, RENTRE = "absorbe", "parti", "soumis", "rentre"
# D'où vient le droit de réclamer l'hommage d'un vassal perdu.
SOURCE = "vassalite"
DUS, HOMMES = "dus", "hommes"

SERMENT, JUSTICE, CONCORDE, RENOM, REGENCE, FORCE = "serment", "justice", "concorde", "renom", "regence", "force"
ELOIGNEMENT, LASSITUDE, GUERRE, ABSORPTION = "eloignement", "lassitude", "guerre", "absorption"
TITRE, EXCOMMUNIE = "titre", "excommunie"
_CHAMPS_DES_RAISONS = {
    SERMENT: ("points",), JUSTICE: ("points",), CONCORDE: ("points",), RENOM: ("points",), TITRE: ("points",), REGENCE: ("points",),
    EXCOMMUNIE: ("points",),
    FORCE: ("points",), ELOIGNEMENT: ("points", "au_plus", "jours_libres"), LASSITUDE: ("points", "au_plus"),
    GUERRE: ("points", "au_plus"), ABSORPTION: ("points",)}
RAISONS = tuple(_CHAMPS_DES_RAISONS)
_POIDS_D_UN_HOMMAGE = ("terre", "opinion", "forces", "ennemi", "guerres")
_SECTIONS = {
    "devoirs": ("par_defaut", "jours_entre_reglages"),
    "seuils": ("fidele", "refuse", "calme", "revolte", "annees_avant_la_revolte"),
    "absorption": ("sceau_par_millier", "sceau_par_mois"),
    "revolte": ("jours_avant_l_offre", "jours_entre_offres", "jours_pour_repondre", "jours", "renom_pour_l_apaiser",
                "jours_pour_le_soumettre", "annees_soumis", "faits_gardes_jours"),
    "hommage": (*_POIDS_D_UN_HOMMAGE, "annees_du_droit"),
    "noms": _POIDS_D_UN_HOMMAGE,
    "ia": ("dur", "fois_ses_hommes", "part_des_gens_a_garder", "humeur_a_menager", "humeur_pour_la_coutume", "humeur_a_presser",
           "annees_entre_pressions", "sceau_pour_absorber", "annees_entre_absorptions"),
}
# Les champs de ces sections qui sont des mots ; les autres sont des nombres.
_MOTS = ("par_defaut", "dur")
_CHAMPS_D_UN_NIVEAU = ("nom", "dus", "hommes", "humeur")
_CHAMPS_D_UN_PRIVILEGE = (*_CHAMPS_D_UN_NIVEAU, "dit", "absorbable")


class VassaliteInvalide(ValueError):
    """Une donnée des vassaux que le monde refuse, avec le champ qu'elle nomme."""


# --- Les données ------------------------------------------------------------------

def _nombre(valeur, ou, minimum=-math.inf):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur) or valeur < minimum:
        raise VassaliteInvalide(f"{ou} : nombre fini attendu{'' if minimum == -math.inf else f', au moins {minimum}'}, reçu {valeur!r}")
    return valeur


def _mot(valeur, ou):
    if not isinstance(valeur, str) or not valeur.strip():
        raise VassaliteInvalide(f"{ou} : un mot attendu, reçu {valeur!r}")
    return valeur


def _section(document, nom, champs) -> dict:
    brute = document[nom]
    if not isinstance(brute, dict) or set(brute) != set(champs):
        raise VassaliteInvalide(f"{nom} : champs {', '.join(champs)} attendus")
    return brute


def _lire_les_devoirs(document, section, champs) -> dict:
    """identifiant → ce qu'il fait aux devoirs et à l'humeur ; aucun ne va jusqu'à créer un kilo : une part d'une part."""
    brutes = document[section]
    if not isinstance(brutes, dict) or not brutes:
        raise VassaliteInvalide(f"{section} : au moins une table attendue")
    for identifiant in brutes:
        brute, ou = _section(brutes, identifiant, champs), f"{section}.{identifiant}"
        for champ in champs:
            if champ in ("nom", "dit"):
                _mot(brute[champ], f"{ou}.{champ}")
            elif champ == "absorbable":
                if not isinstance(brute[champ], bool):
                    raise VassaliteInvalide(f"{ou}.{champ} : vrai ou faux attendu, reçu {brute[champ]!r}")
            else:
                _nombre(brute[champ], f"{ou}.{champ}", *([] if champ == "humeur" else [0]))
    return {i: SimpleNamespace(id=i, **brute) for i, brute in brutes.items()}


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : sections et champs exacts, nombres finis, seuils rangés, mots non vides."""
    from sim.famille import regles_de_la_famille
    attendues = {"raisons", "prince", "caracteres", "niveaux", "privileges", *_SECTIONS}
    if not isinstance(document, dict) or set(document) != attendues:
        raise VassaliteInvalide(f"sections {', '.join(sorted(attendues))} attendues")
    raisons = _section(document, "raisons", RAISONS)
    for regle, champs in _CHAMPS_DES_RAISONS.items():
        brute = _section(raisons, regle, ("nom", *champs))
        _mot(brute["nom"], f"raisons.{regle}.nom")
        for champ in champs:
            _nombre(brute[champ], f"raisons.{regle}.{champ}")
    traits = regles_de_la_famille()["traits"]
    for table in ("prince", "caracteres"):
        for trait, points in document[table].items():
            if trait not in traits:
                raise VassaliteInvalide(f"{table}.{trait} : un trait de data/famille.toml attendu")
            _nombre(points, f"{table}.{trait}")
    for section, champs in _SECTIONS.items():
        for champ, valeur in _section(document, section, champs).items():
            (_mot if section == "noms" or champ in _MOTS else _nombre)(valeur, f"{section}.{champ}")
    if document["ia"]["dur"] not in traits:
        raise VassaliteInvalide(f"ia.dur : un trait de data/famille.toml attendu, reçu {document['ia']['dur']!r}")
    niveaux = _lire_les_devoirs(document, "niveaux", _CHAMPS_D_UN_NIVEAU)
    privileges = _lire_les_devoirs(document, "privileges", _CHAMPS_D_UN_PRIVILEGE)
    if document["devoirs"]["par_defaut"] not in niveaux:
        raise VassaliteInvalide(f"devoirs.par_defaut : {', '.join(niveaux)} attendu")
    seuils = document["seuils"]
    if not seuils["revolte"] < seuils["refuse"] < seuils["calme"] < seuils["fidele"]:
        raise VassaliteInvalide("seuils : revolte, refuse, calme, fidele attendus dans cet ordre")
    return SimpleNamespace(raisons={r: SimpleNamespace(**raisons[r]) for r in RAISONS}, prince=document["prince"],
                           caracteres=document["caracteres"], niveaux=niveaux, privileges=privileges,
                           **{section: document[section] for section in _SECTIONS})


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    return lire_regles(lire_toml(_CHEMIN))


def _ticks(jours) -> int:
    return math.ceil(jours / _constantes.TICK_DURATION_DAYS)


def _annees(ticks) -> int:
    """Les années entières de cette durée."""
    return ticks * _constantes.TICK_DURATION_DAYS // _constantes.CALENDAR_DAYS_PER_YEAR


# --- Ce que le monde garde ----------------------------------------------------------

@dataclass(frozen=True)
class Vassal(_NoBadSpatialField):
    """Ce que le monde garde d'un vassal. Celui dont rien n'est réglé, accordé ni commencé n'y est pas.

    `devoirs` : son niveau à lui, réglé au tick `regle` ; None, celui de tous. `absorbe` : depuis quand son suzerain reprend
    ses terres, et `reste`, les points de Sceau qu'il lui faut encore. `refuse` et `revolte` : depuis quand. `cerne` : depuis
    quand une armée plus forte que la sienne tient son siège. `soumis` : jusqu'à quand il se tient tranquille."""

    devoirs: str | None = None
    regle: int | None = None
    privileges: tuple = ()
    absorbe: int | None = None
    reste: float = 0.0
    refuse: int | None = None
    revolte: int | None = None
    cerne: int | None = None
    soumis: int | None = None

    def en_document(self) -> dict:
        return {"devoirs": self.devoirs, "regle": self.regle, "privileges": list(self.privileges), "absorbe": self.absorbe,
                "reste": self.reste, "refuse": self.refuse, "revolte": self.revolte, "cerne": self.cerne, "soumis": self.soumis}


_RIEN = Vassal()


@dataclass
class Vassalite:
    """`niveaux` : suzerain → ce qu'il demande à tous, quand ce n'est pas la coutume ; `regles` : quand il l'a réglé ;
    `vassaux` : maison → `Vassal` ; `finis` : ce qui a fini, `{tick, vassal, suzerain, issue, nouveau}`. Chaque dictionnaire se
    remplace quand il change, jamais ne se mute : `facteurs` s'y fie."""

    niveaux: dict = field(default_factory=dict)
    regles: dict = field(default_factory=dict)
    vassaux: dict = field(default_factory=dict)
    finis: list = field(default_factory=list)

    def en_document(self) -> dict:
        """Ce qui s'est passé ; {} tant que chaque vassal rend la coutume."""
        document = {"niveaux": dict(sorted(self.niveaux.items())), "regles": dict(sorted(self.regles.items())),
                    "vassaux": {m: self.vassaux[m].en_document() for m in sorted(self.vassaux)}, "finis": [dict(f) for f in self.finis]}
        return {cle: valeur for cle, valeur in document.items() if valeur}


def installer(monde) -> None:
    monde.vassalite = Vassalite()


def vassalite_de(monde) -> Vassalite | None:
    """L'état des vassaux ; None dans un monde construit à la main, où un vassal rend la coutume et ne dit rien."""
    return getattr(monde, "vassalite", None)


def est_vassal(fiche) -> bool:
    """Vrai pour une maison que le registre attache à un suzerain sans qu'elle soit la tête de son pays."""
    return fiche is not None and fiche.suzerain is not None and fiche.sorte != _SEIGNEURIE


def vassal_de(monde, maison) -> Vassal:
    etat = vassalite_de(monde)
    return _RIEN if etat is None else etat.vassaux.get(maison, _RIEN)


def _ecrire(monde, maison, **champs) -> None:
    etat = vassalite_de(monde)
    neuf = replace(etat.vassaux.get(maison, _RIEN), **champs)
    autres = {m: v for m, v in etat.vassaux.items() if m != maison}
    etat.vassaux = autres if neuf == _RIEN else {**autres, maison: neuf}


def _finir(monde, maison, suzerain, issue, nouveau=None) -> None:
    etat = vassalite_de(monde)
    etat.finis = [*etat.finis, {"tick": monde.ticks_ecoules, "vassal": maison, "suzerain": suzerain, "issue": issue, "nouveau": nouveau}]


# --- Ce qu'un vassal doit ---------------------------------------------------------------

def niveau_de_tous(monde, suzerain, regles=None) -> tuple:
    """`(niveau, depuis)` : ce que ce prince demande à ses vassaux ; `depuis` : None quand il n'y a jamais touché."""
    regles, etat = charger_regles() if regles is None else regles, vassalite_de(monde)
    if etat is None:
        return regles.niveaux[regles.devoirs["par_defaut"]], None
    return regles.niveaux[etat.niveaux.get(suzerain, regles.devoirs["par_defaut"])], etat.regles.get(suzerain)


def niveau_d_un_vassal(monde, maison, suzerain, regles=None) -> tuple:
    """`(niveau, depuis)` : ce que doit ce vassal, par son réglage à lui, sinon par celui de tous."""
    regles, lien = charger_regles() if regles is None else regles, vassal_de(monde, maison)
    return niveau_de_tous(monde, suzerain, regles) if lien.devoirs is None else (regles.niveaux[lien.devoirs], lien.regle)


def facteur(regles, lien, niveau, sorte) -> float:
    """Ce que devient la coutume d'un vassal qui doit ce niveau, d'après ses privilèges ; rien quand il refuse."""
    if lien.refuse is not None or lien.revolte is not None:
        return 0.0
    return math.prod((getattr(niveau, sorte), *(getattr(regles.privileges[p], sorte) for p in lien.privileges)))


def facteurs(monde, sorte) -> dict:
    """maison → ce que devient sa part due (`DUS`), ou celle de ses gens qui servent (`HOMMES`), d'après son lien et d'après les
    privilèges et les lois de son prince ; un vassal absent rend la coutume. Gardés au monde avec ce dont ils sortent, et refaits
    quand cela change."""
    from sim import lois as _lois, ordres as _ordres
    etat, ordres, des_lois = vassalite_de(monde), _ordres.ordres_de(monde), _lois.lois_de(monde)
    if etat is None:
        return {}
    privileges, donnees = {} if ordres is None else ordres.privileges, {} if des_lois is None else des_lois.donnees
    if not (etat.vassaux or etat.niveaux or privileges or donnees):
        return {}
    sources = (monde.maisons, etat.vassaux, etat.niveaux, privileges, donnees)
    vues, lus = vars(monde).get("_devoirs_lus") or ((), None)
    if lus is None or any(vue is not source for vue, source in zip(vues, sources)):
        regles, lus, princes = charger_regles(), {DUS: {}, HOMMES: {}}, {*etat.niveaux, *privileges, *donnees}
        communs = {prince: {cle: _ordres.facteur(monde, prince, cle) * _lois.facteur(monde, prince, cle) for cle in lus}
                   for prince in princes}
        for fiche in monde.maisons:
            if not est_vassal(fiche) or (fiche.id not in etat.vassaux and fiche.suzerain not in princes):
                continue
            lien, (niveau, _depuis) = vassal_de(monde, fiche.id), niveau_d_un_vassal(monde, fiche.id, fiche.suzerain, regles)
            for cle, par_maison in lus.items():
                if (reste := facteur(regles, lien, niveau, cle) * communs.get(fiche.suzerain, {}).get(cle, 1)) != 1:
                    par_maison[fiche.id] = reste
        vars(monde)["_devoirs_lus"] = (sources, lus)
    return lus[sorte]


def _ecarts_de_la_levee(monde) -> dict:
    """maître → les gens que les modificateurs de la levée ajoutent à ceux de ses lieux, ou leur ôtent, soldats compris."""
    from sim.guerre import GRANDEUR_LEVEE
    from sim.modificateurs import facteurs_du_monde
    facteurs_des_lieux, parts = facteurs_du_monde(monde, (GRANDEUR_LEVEE,)).get(GRANDEUR_LEVEE), {}
    if not facteurs_des_lieux:
        return {}
    chez_eux = [(cid, rang, monde.cells[cid].lieux[rang].population) for cid, rang in facteurs_des_lieux]
    for cid, rang, gens in (*chez_eux, *(effectif for armee in monde.armees for effectif in armee.effectifs)):
        maitre, facteur = monde.cells[cid].lieux[rang].maitre, facteurs_des_lieux.get((cid, rang), 1)
        if maitre is not None and facteur != 1:
            parts.setdefault(maitre, []).append(gens * (facteur - 1))
    return {maitre: math.fsum(gens) for maitre, gens in parts.items()}


def gens_qui_servent(monde, lignees, par_maitre) -> dict:
    """maison → ceux de ses gens, et des gens de ses vassaux, qui comptent dans les hommes qu'elle tient. `par_maitre` :
    maison → les gens de ses propres lieux, chacun comptant d'après les modificateurs de la levée chez lui ; `lignees` :
    maison → elle, puis ses suzerains. La somme ne dépend pas de l'ordre."""
    servent, ecarts, parts = facteurs(monde, HOMMES), _ecarts_de_la_levee(monde), {}
    for maitre, gens in par_maitre.items():
        gens = max(0, gens + ecarts.get(maitre, 0))
        for maison in lignees.get(maitre, (maitre,)):
            parts.setdefault(maison, []).append(gens)
            gens *= servent.get(maison, 1)
    return {maison: math.fsum(gens) for maison, gens in parts.items()}


# --- L'humeur ----------------------------------------------------------------------------

def _raison(regle, nom, points, fin=None) -> dict:
    return {"regle": regle, "nom": nom, "points": points, "fin": fin}


def _borne(regle, mesure) -> float:
    """Les points d'une raison qui grandit avec sa mesure, jusqu'à sa borne."""
    return max(-regle.au_plus, min(regle.au_plus, regle.points * mesure))


def ce_que_vaut_le_prince(lecture, suzerain) -> tuple:
    """Les raisons que tous ses vassaux partagent : le serment, sa justice, la Concorde, son Renom, son titre, son trop jeune âge,
    son excommunication, sa plus vieille guerre, son caractère, et ce que la noblesse entière pense de ses privilèges, de ses lois
    et de ses gestes."""
    from sim import empire as _empire, famille as _famille, jauges as _jauges, ordres as _ordres, papes as _papes
    toutes, des_jauges, monde = charger_regles(), lecture._regles_des_jauges, lecture.monde
    regles = toutes.raisons
    valeurs, chef = _jauges.etat(monde, suzerain, des_jauges), _famille.chef_de(monde, suzerain)
    ecart = {cle: valeurs[cle] - des_jauges.jauges[cle]["neutre"] for cle in ("droit", "concorde", "renom")}
    annees = max((_annees(lecture.tick - max(0, g.debut)) for g in lecture.guerres(suzerain)), default=0)
    pesees = ((SERMENT, regles[SERMENT].points), (JUSTICE, regles[JUSTICE].points * ecart["droit"]),
              (CONCORDE, regles[CONCORDE].points * ecart["concorde"]), (RENOM, regles[RENOM].points * ecart["renom"]),
              (TITRE, regles[TITRE].points * max(0, _empire.degre(monde, suzerain) - 1)),
              (EXCOMMUNIE, regles[EXCOMMUNIE].points * _papes.est_excommunie(monde, suzerain)),
              (REGENCE, regles[REGENCE].points * (chef is not None and _famille.age(chef, lecture.tick) < _famille.regles_de_la_famille()["ages"]["majorite"])),
              (GUERRE, _borne(regles[GUERRE], annees)))
    return (*(_raison(regle, regles[regle].nom, points) for regle, points in pesees if points),
            *_caractere(monde, suzerain, "prince", "Votre caractère", toutes.prince),
            *_ordres.raisons_communes(lecture, suzerain, _ordres.NOBLESSE))


def _caractere(monde, maison, cle, nom, points_des_traits) -> list:
    """Ce que le caractère du chef de cette maison ajoute à une humeur, trait par trait."""
    from sim import famille as _famille
    chef = _famille.chef_de(monde, maison)
    if chef is None:
        return []
    traits = _famille.regles_de_la_famille()["traits"]
    return [_raison(f"{cle}:{trait}", f"{nom} : {traits[trait]['noms'][chef.sexe].lower()}", points)
            for trait, points in points_des_traits.items() if trait in chef.traits]


def _jours_de_route(monde, maison) -> int:
    """Les jours que met ce qu'un vassal doit pour atteindre son suzerain."""
    from sim.monnaie import _route_du_du
    route = _route_du_du(monde, maison)
    return 0 if route is None else route[1]


def raisons(lecture, maison) -> tuple:
    """Ce qu'un vassal pense de son suzerain, raison par raison : `{regle, nom, points, fin}`, comme `Lecture.raisons`."""
    from sim import gages
    from sim.diplomatie import SOUVENIRS
    regles, monde, suzerain = charger_regles(), lecture.monde, lecture.par_id[maison].suzerain
    au_conseil = gages.charger_regles().vassal
    lien, (niveau, depuis) = vassal_de(monde, maison), niveau_d_un_vassal(monde, maison, suzerain, charger_regles())
    siens, du_prince = lecture.habitants(maison), lecture.propres(suzerain)
    force, loin, lassitude, absorption = (regles.raisons[r] for r in (FORCE, ELOIGNEMENT, LASSITUDE, ABSORPTION))
    presse = _annees(lecture.tick - depuis) if depuis is not None and niveau.humeur < 0 else 0
    lues = [*lecture.prince(suzerain), *_caractere(monde, maison, "caractere", "Son caractère", regles.caracteres),
            _raison(FORCE, force.nom, force.points * siens / (siens + du_prince) if siens else 0),
            _raison(ELOIGNEMENT, loin.nom, _borne(loin, max(0, _jours_de_route(monde, maison) - loin.jours_libres))),
            _raison(f"devoirs:{niveau.id}", f"Devoirs : {niveau.nom.lower()}", niveau.humeur),
            *(_raison(f"privilege:{p}", regles.privileges[p].nom, regles.privileges[p].humeur) for p in lien.privileges),
            _raison(LASSITUDE, lassitude.nom, _borne(lassitude, presse)),
            _raison(ABSORPTION, absorption.nom, absorption.points * (lien.absorbe is not None)),
            _raison(gages.SOURCE, au_conseil.nom, au_conseil.humeur * gages.siege(monde, maison, suzerain))]
    lues += [_raison(s.regle, lecture.regles.souvenirs[s.regle].nom, s.reste(lecture.tick), s.fin)
             for s in sorted(lecture._souvenirs.get((maison, suzerain), ()), key=lambda s: SOUVENIRS.index(s.regle))]
    return tuple(r for r in lues if r["points"])


def part_des_fideles(lecture, suzerain) -> float:
    """La part, de 0 à 1, des gens de ses vassaux dont le seigneur lui est fidèle ; 1 pour un prince sans vassal."""
    seuil, gens = charger_regles().seuils["fidele"], {v: lecture.habitants(v) for v in lecture.vassaux(suzerain)}
    tous = sum(gens.values())
    return sum(n for vassal, n in gens.items() if lecture.humeur(vassal) >= seuil) / tous if tous else 1.0


# --- Les refus -----------------------------------------------------------------------------
#
# Ils se lisent tels quels par le joueur : aucun identifiant, une unité après chaque nombre ; « vous » désigne la maison
# qui fait le geste. Un refus de forme garde ce qu'il a reçu.

def refus_de_suzerain(lecture, maison, vassal) -> str | None:
    """Ce qui empêche `maison` de régler quoi que ce soit avec `vassal`, ou None."""
    from sim.negoce import refus_de_prince
    refus = refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if vassalite_de(lecture.monde) is None:
        return "ce monde n'a pas de vassaux"
    if not isinstance(vassal, str) or vassal not in lecture.par_id:
        return f"vassal inconnu : {vassal!r}"
    if vassal not in lecture.vassaux(maison):
        return "cette maison n'est pas votre vassale"
    return None


def _refus_trop_tot(lecture, depuis, regles) -> str | None:
    from sim.diplomatie import _dans
    if depuis is None:
        return None
    reste = (depuis + _ticks(regles.devoirs["jours_entre_reglages"]) - lecture.tick) * _constantes.TICK_DURATION_DAYS
    return f"trop tôt : ces devoirs se règlent une fois l'an, encore {_dans(reste)}" if reste > 0 else None


def verifier_les_devoirs(lecture, maison, niveau) -> str | None:
    """Pourquoi `maison` ne peut pas demander cela à tous ses vassaux, ou None."""
    from sim.negoce import refus_de_prince
    regles, refus = charger_regles(), refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if vassalite_de(lecture.monde) is None or not lecture.vassaux(maison):
        return "vous n'avez pas de vassal"
    if not isinstance(niveau, str) or niveau not in regles.niveaux:
        return f"niveau invalide : {', '.join(regles.niveaux)} attendu, reçu {niveau!r}"
    avant, depuis = niveau_de_tous(lecture.monde, maison, regles)
    return "c'est déjà ce que vous leur demandez" if avant.id == niveau else _refus_trop_tot(lecture, depuis, regles)


def verifier_un_vassal(lecture, maison, vassal, niveau) -> str | None:
    """Pourquoi `maison` ne peut pas régler ainsi les devoirs de ce seul vassal, ou None."""
    regles, refus = charger_regles(), refus_de_suzerain(lecture, maison, vassal)
    if refus is not None:
        return refus
    if not isinstance(niveau, str) or niveau not in (COMME_LES_AUTRES, *regles.niveaux):
        return f"niveau invalide : {', '.join((COMME_LES_AUTRES, *regles.niveaux))} attendu, reçu {niveau!r}"
    lien = vassal_de(lecture.monde, vassal)
    if (lien.devoirs or COMME_LES_AUTRES) == niveau:
        return "c'est déjà ce que vous lui demandez"
    return _refus_trop_tot(lecture, lien.regle, regles)


def verifier_un_privilege(lecture, maison, vassal, privilege, accorde) -> str | None:
    regles, refus = charger_regles(), refus_de_suzerain(lecture, maison, vassal)
    if refus is not None:
        return refus
    if not isinstance(privilege, str) or privilege not in regles.privileges:
        return f"privilège invalide : {', '.join(regles.privileges)} attendu, reçu {privilege!r}"
    tenu = privilege in vassal_de(lecture.monde, vassal).privileges
    if tenu == accorde:
        return "il a déjà ce privilège" if tenu else "il n'a pas ce privilège"
    return None


def cout_de_l_absorption(lecture, vassal) -> float:
    """Le Sceau que coûtent les terres de ce vassal, d'après leurs habitants."""
    return charger_regles().absorption["sceau_par_millier"] * lecture.habitants(vassal) / _MILLIER


def verifier_une_absorption(lecture, maison, vassal, commence, commencees=()) -> str | None:
    """Pourquoi `maison` ne peut pas commencer à reprendre les terres de ce vassal, ou y renoncer, ou None. `commencees` :
    les vassaux pour qui elle l'a déjà déposé."""
    monde, regles, refus = lecture.monde, charger_regles(), refus_de_suzerain(lecture, maison, vassal)
    if refus is not None:
        return refus
    lien = vassal_de(monde, vassal)
    if not commence:
        return None if lien.absorbe is not None else "vous ne reprenez pas ses terres"
    if lien.absorbe is not None or vassal in commencees:
        return "vous reprenez déjà ses terres"
    if commencees or any(vassal_de(monde, autre).absorbe is not None for autre in lecture.vassaux(maison)):
        return "vous reprenez déjà les terres d'un autre vassal"
    if lecture.par_id[maison].cell_id is None:
        return "votre siège est hors de la carte : nul n'y porterait ce que ces terres vous doivent"
    tenus = [regles.privileges[p].nom.lower() for p in lien.privileges if not regles.privileges[p].absorbable]
    if tenus:
        return f"son privilège l'en garde : {', '.join(tenus)}"
    if lien.refuse is not None or lien.revolte is not None:
        return "il refuse ses devoirs"
    if lecture.humeur(vassal) < regles.seuils["fidele"]:
        return f"il n'est pas assez fidèle : une humeur de {regles.seuils['fidele']} points est nécessaire"
    return None


def verifier_un_apaisement(lecture, maison, vassal) -> str | None:
    refus = refus_de_suzerain(lecture, maison, vassal)
    if refus is not None:
        return refus
    lien = vassal_de(lecture.monde, vassal)
    return None if lien.refuse is not None or lien.revolte is not None else "il vous rend ses devoirs"


# --- Les gestes appliqués ------------------------------------------------------------------
#
# Le dépôt a tout vérifié, mais un geste s'applique au tick suivant, après ceux déposés avant lui : celui qui ne tient plus
# ne s'écrit pas.

def regler_les_devoirs(monde, maison, niveau) -> None:
    from sim.diplomatie import Lecture
    if verifier_les_devoirs(Lecture(monde), maison, niveau) is not None:
        return
    etat, regles = vassalite_de(monde), charger_regles()
    autres = {m: n for m, n in etat.niveaux.items() if m != maison}
    etat.niveaux = autres if niveau == regles.devoirs["par_defaut"] else {**autres, maison: niveau}
    etat.regles = {**etat.regles, maison: monde.ticks_ecoules}


def regler_un_vassal(monde, maison, vassal, niveau) -> None:
    from sim.diplomatie import Lecture
    if verifier_un_vassal(Lecture(monde), maison, vassal, niveau) is None:
        _ecrire(monde, vassal, devoirs=None if niveau == COMME_LES_AUTRES else niveau, regle=monde.ticks_ecoules)


def accorder_un_privilege(monde, maison, vassal, privilege, accorde) -> None:
    """Accordé, un privilège vaut aussitôt ; repris, il laisse un souvenir amer."""
    from sim import diplomatie
    if verifier_un_privilege(diplomatie.Lecture(monde), maison, vassal, privilege, accorde) is not None:
        return
    tenus = {*vassal_de(monde, vassal).privileges, privilege} if accorde else {*vassal_de(monde, vassal).privileges} - {privilege}
    _ecrire(monde, vassal, privileges=tuple(p for p in charger_regles().privileges if p in tenus))
    if not accorde:
        diplomatie._retenir(monde, [(vassal, maison, diplomatie.PRIVILEGE_REPRIS)])


def absorber_un_vassal(monde, maison, vassal, commence) -> None:
    """Le Sceau se dépense ensuite mois après mois ; y renoncer ne rend rien de ce qui l'a été."""
    from sim.diplomatie import Lecture
    lecture = Lecture(monde)
    if verifier_une_absorption(lecture, maison, vassal, commence) is None:
        _ecrire(monde, vassal, absorbe=monde.ticks_ecoules if commence else None,
                reste=cout_de_l_absorption(lecture, vassal) if commence else 0.0)


def apaiser_un_vassal(monde, maison, vassal) -> None:
    """Le prince cède : du Renom perdu, des devoirs ménagés, et un vassal qui s'en souvient."""
    from sim import diplomatie
    if verifier_un_apaisement(diplomatie.Lecture(monde), maison, vassal) is not None:
        return
    regles = charger_regles()
    diplomatie._perdre_du_renom(monde, maison, regles.revolte["renom_pour_l_apaiser"])
    doux = min(regles.niveaux.values(), key=lambda n: (n.dus, n.id))
    _ecrire(monde, vassal, devoirs=doux.id, regle=monde.ticks_ecoules, refuse=None, revolte=None, cerne=None)
    _retirer_ses_offres(monde, vassal)
    diplomatie._retenir(monde, [(vassal, maison, diplomatie.ACCORD)])


# --- Reprendre les terres d'un vassal ---------------------------------------------------------

def _absorber_un_mois(monde, vassal) -> None:
    """Un mois de Sceau de plus. Une fois tout payé, ses terres passent au prince, dès qu'aucune armée ne les dispute."""
    from sim import jauges as _jauges
    from sim.diplomatie import SCEAU
    lien, regles_des_jauges = vassal_de(monde, vassal), _jauges.charger_regles()
    suzerain = next(m.suzerain for m in monde.maisons if m.id == vassal)
    paye = min(lien.reste, _jauges.etat(monde, suzerain, regles_des_jauges)[SCEAU], charger_regles().absorption["sceau_par_mois"])
    if paye > 0:
        _jauges.depenser(monde, suzerain, {SCEAU: paye}, regles_des_jauges)
        _ecrire(monde, vassal, reste=lien.reste - paye)
    siennes = _lieux_de(monde, vassal)
    if paye >= lien.reste and not any(armee.maison == vassal or armee.siege in siennes for armee in monde.armees):
        reprendre_ses_terres(monde, vassal, suzerain)


def _lieux_de(monde, maison) -> dict:
    """cell_id → les rangs des lieux que tient la maison."""
    routes, lus = monde.routes_des_lieux, {}
    if maison in routes.noms:
        for cid, rang, _jours in routes.lieux_du_maitre(routes.noms.index(maison)):
            lus.setdefault(cid, []).append(rang)
    return lus


def reprendre_ses_terres(monde, vassal, suzerain) -> None:
    """Les lieux du vassal, son trésor, son grenier et tout ce qui était en route vers lui passent à son suzerain, et ses
    propres vassaux avec eux ; les autres vassaux du prince s'en souviennent."""
    from sim import diplomatie, guerre
    for cid in sorted(_lieux_de(monde, vassal)):
        guerre.transmettre(monde, cid, vassal, suzerain)
    _remettre_ses_coffres(monde, vassal, suzerain)
    _remettre_son_grain(monde, vassal, suzerain)
    for fiche in [m for m in monde.maisons if m.suzerain == vassal]:
        _rattacher(monde, fiche.id, suzerain)
    _ecrire(monde, vassal, **vars(_RIEN))
    _finir(monde, vassal, suzerain, ABSORBE)
    restants = diplomatie.Lecture(monde).vassaux(suzerain)
    diplomatie._retenir(monde, [(m, suzerain, diplomatie.VASSAL_ABSORBE) for m in restants])


def _remettre_ses_coffres(monde, vassal, suzerain) -> None:
    from sim import monnaie
    etat = monnaie.monnaie_de(monde)
    if etat is None:
        return
    if (pieces := etat.tresors.get(vassal, 0.0)) > 0:
        monnaie.offrir(monde, vassal, suzerain, pieces, monnaie.VASSAUX)
    for coffres in etat.en_route.values():
        for cle in sorted(c for c in coffres if c[0] == vassal):
            _maison, ligne = cle
            coffres[suzerain, ligne] = coffres.get((suzerain, ligne), 0.0) + coffres.pop(cle)


def _remettre_son_grain(monde, vassal, suzerain) -> None:
    from sim.paix import envoyer_le_grain
    noms = monde.routes_des_lieux.noms
    if (kg := monde.greniers.get(vassal, {}).get(_constantes.MARCHANDISE_NOURRITURE, 0.0)) > 0:
        envoyer_le_grain(monde, vassal, suzerain, kg)
    if vassal not in noms:
        return
    ici, la = noms.index(vassal), noms.index(suzerain)
    for groupe in monde.convois.values():
        groupe.charges[la] += groupe.charges[ici]
        groupe.charges[ici] = 0.0
    charges = monde.flux.en_route
    if len(charges):
        charges[la] += charges[ici]
        charges[ici] = 0.0


# --- Changer de suzerain ------------------------------------------------------------------------

def _rattacher(monde, maison, suzerain) -> None:
    """La maison relève désormais de ce suzerain, et le registre et la route de ce qu'elle doit le disent."""
    from sim.convois import changer_d_hommage
    monde.maisons = tuple(replace(m, suzerain=suzerain) if m.id == maison else m for m in monde.maisons)
    changer_d_hommage(monde, maison)


def changer_de_suzerain(monde, vassal, nouveau) -> None:
    """Le vassal révolté passe à qui a reçu son hommage, avec ses terres et ses privilèges. L'ancien suzerain garde le droit
    de le réclamer et s'en souvient."""
    from sim import diplomatie
    from sim.noms import noms_depuis_monde
    from sim.pays_servis import noms_des_pays_tenus
    from sim.phrases import de, sujet
    from sim.raisons import REGLE_REVENDICATION, Raison, Revendication, index_des_maisons
    from sim.registre import nom_ecrit
    par_id = index_des_maisons(monde)
    fiche, annee = par_id[vassal], _constantes.date_de_tick(monde.ticks_ecoules)["annee"]
    ancien, privileges = fiche.suzerain, vassal_de(monde, vassal).privileges
    nom = nom_ecrit(par_id, noms_depuis_monde(monde), noms_des_pays_tenus(monde), vassal)
    _rattacher(monde, vassal, nouveau)
    _ecrire(monde, vassal, **vars(_RIEN) | {"privileges": privileges})
    _finir(monde, vassal, ancien, PARTI, nouveau)
    # Qui le reprend n'a plus à le réclamer ; qui le perd le réclame à celui qui l'a.
    raison = Raison(REGLE_REVENDICATION, f"{sujet(nom)} a changé de suzerain.", f"L'hommage {de(nom)}", annee, SOURCE, fiche.cell_id)
    gardes = [r for r in monde.revendications if r.raison.source != SOURCE or r.raison.cell_id != fiche.cell_id]
    monde.revendications = (*gardes, Revendication(ancien, nouveau, raison))
    diplomatie._la_terre_a_change(monde, fiche.cell_id, ancien, nouveau, diplomatie.HOMMAGE_DETOURNE)


# --- L'hommage offert ------------------------------------------------------------------------------

def _retirer_ses_offres(monde, vassal) -> None:
    from sim.diplomatie import EN_ATTENTE
    if any(d.sorte == HOMMAGE and d.de == vassal and d.etat == EN_ATTENTE for d in monde.demandes):
        monde.demandes = [d for d in monde.demandes if not (d.sorte == HOMMAGE and d.de == vassal and d.etat == EN_ATTENTE)]


def refus_de_l_hommage(lecture, vassal, prince) -> str | None:
    """Ce qui empêche ce prince de recevoir l'hommage d'un vassal révolté, ou None."""
    fiche = lecture.par_id.get(vassal)
    if not est_vassal(fiche) or vassal_de(lecture.monde, vassal).revolte is None:
        return "ce seigneur ne cherche plus de suzerain"
    from sim.raisons import treve_entre
    ancien = lecture.tete(fiche.suzerain)
    if prince not in lecture.pays or prince == ancien:
        return "ce pays ne peut pas recevoir son hommage"
    if ancien in lecture.promis(prince):
        return "vous avez promis de défendre son suzerain"
    if lecture.lies(prince, ancien):
        return "l'hommage vous lie à son suzerain"
    if treve_entre(lecture.monde, prince, ancien, lecture.par_id) is not None:
        return "une trêve vous lie à son suzerain"
    return None


def candidats(lecture, vassal) -> list:
    """Les princes à qui ce vassal offrirait son hommage : les voisins de ses terres plus forts que lui ; ceux qui font déjà
    la guerre à son suzerain d'abord, puis ceux dont il garde le meilleur souvenir, puis par Renom et par hommes."""
    ancien = lecture.tete(lecture.par_id[vassal].suzerain)
    autour = {m for cid in _lieux_de(lecture.monde, vassal) for m in lecture.voisins(cid)}
    ouverts = [m for m in autour if refus_de_l_hommage(lecture, vassal, m) is None and lecture.hommes(m) > ses_hommes(lecture, vassal)]
    return sorted(ouverts, key=lambda m: (m not in lecture.ennemis(ancien), -lecture.souvenir(vassal, m), -lecture.renom(m),
                                          -lecture.hommes(m), m))


def peser_un_hommage(lecture, demande) -> dict:
    """`{accepte, total, raisons}` : ce que pèse pour le prince `demande.a` l'hommage du vassal `demande.de`."""
    regles, prince, ancien = charger_regles(), demande.a, lecture.tete(lecture.par_id[demande.de].suzerain)
    poids, en_guerre = regles.hommage, ancien in lecture.ennemis(prince)
    ailleurs = len(lecture.guerres(prince)) - en_guerre
    pesees = (("terre", poids["terre"]), ("opinion", poids["opinion"] * lecture.opinion(prince, ancien)),
              ("forces", poids["forces"] * lecture.ecart(prince, ancien)), ("ennemi", poids["ennemi"] * en_guerre),
              ("guerres", poids["guerres"] * max(0, ailleurs)))
    lues = [{"regle": regle, "nom": regles.noms[regle], "points": points} for regle, points in pesees if points]
    total = math.fsum(r["points"] for r in lues)
    return {"accepte": total >= 0, "total": total, "raisons": lues}


# --- La révolte ---------------------------------------------------------------------------------------

def ses_hommes(lecture, maison) -> int:
    """Les hommes qu'un vassal lèverait contre son suzerain, d'après ses gens."""
    regles = lecture.regles_de_guerre
    return min(regles.hommes_maximum, math.floor(regles.part_du_pays * lecture.habitants(maison)))


def _est_cerne(lecture, vassal, fiche) -> bool:
    """Vrai quand les armées de son pays, à son siège, ont plus d'hommes que lui."""
    presents = sum(a.hommes for a in lecture.monde.armees if a.cell_id == fiche.cell_id and a.maison != vassal
                   and lecture.tete(a.maison) == lecture.tete(vassal))
    return presents > 0 and presents > ses_hommes(lecture, vassal)


def _soumettre(monde, vassal, suzerain) -> None:
    from sim import diplomatie
    regles = charger_regles().revolte
    fin = monde.ticks_ecoules + _ticks(regles["annees_soumis"] * _constantes.CALENDAR_DAYS_PER_YEAR)
    _ecrire(monde, vassal, refuse=None, revolte=None, cerne=None, soumis=fin)
    _retirer_ses_offres(monde, vassal)
    _finir(monde, vassal, suzerain, SOUMIS)
    diplomatie._retenir(monde, [(vassal, suzerain, diplomatie.REVOLTE_MATEE)])


def _un_jour_de_revolte(lecture, vassal, regles) -> None:
    """Un révolté cerné se soumet ; sinon il offre son hommage à un voisin après l'autre, et rentre chez lui quand nul n'en
    a voulu."""
    from sim import diplomatie
    monde, tick = lecture.monde, lecture.tick
    fiche, lien = lecture.par_id[vassal], vassal_de(monde, vassal)
    if _est_cerne(lecture, vassal, fiche):
        depuis = tick if lien.cerne is None else lien.cerne
        if tick - depuis >= _ticks(regles["jours_pour_le_soumettre"]):
            _soumettre(monde, vassal, fiche.suzerain)
        elif lien.cerne is None:
            _ecrire(monde, vassal, cerne=tick)
        return
    if lien.cerne is not None:
        _ecrire(monde, vassal, cerne=None)
    dure = tick - lien.revolte
    if dure >= _ticks(regles["jours"]):
        _retirer_ses_offres(monde, vassal)
        _ecrire(monde, vassal, revolte=None, refuse=tick)
        _finir(monde, vassal, fiche.suzerain, RENTRE)
        return
    attente, pas = _ticks(regles["jours_avant_l_offre"]), _ticks(regles["jours_entre_offres"])
    if dure < attente or (dure - attente) % pas:
        return
    sollicites = {d.a for d in monde.demandes if d.sorte == HOMMAGE and d.de == vassal and d.tick >= lien.revolte}
    prince = next((m for m in candidats(lecture, vassal) if m not in sollicites), None)
    if prince is not None:
        diplomatie._demander(monde, HOMMAGE, vassal, prince)


# --- Le maillon des vassaux ---------------------------------------------------------------------------

def _oublier_les_vieux_droits(monde) -> None:
    """Un hommage perdu depuis trop longtemps ne se réclame plus."""
    annee, garde = _constantes.date_de_tick(monde.ticks_ecoules)["annee"], charger_regles().hommage["annees_du_droit"]
    if any(r.raison.source == SOURCE and annee - r.raison.depuis >= garde for r in monde.revendications):
        monde.revendications = tuple(r for r in monde.revendications if r.raison.source != SOURCE or annee - r.raison.depuis < garde)


def _oublier_les_vieux_faits(monde, etat, vassaux) -> None:
    """Une maison qui n'est plus vassale, ou ne tient plus rien, n'a plus rien de réglé ; ce qui a fini depuis longtemps
    s'oublie."""
    garde = _ticks(charger_regles().revolte["faits_gardes_jours"])
    if any(monde.ticks_ecoules - fait["tick"] >= garde for fait in etat.finis):
        etat.finis = [fait for fait in etat.finis if monde.ticks_ecoules - fait["tick"] < garde]
    if not etat.vassaux.keys() <= vassaux:
        etat.vassaux = {m: lien for m, lien in etat.vassaux.items() if m in vassaux}


def _ce_qui_change(lien, humeur, tick, seuils) -> dict | None:
    """Ce qu'un mois d'humeur change à un vassal : il refuse, se révolte ou se calme. None quand rien ne change."""
    if lien.revolte is not None:
        return None
    if lien.refuse is None:
        tranquille = lien.soumis is not None and lien.soumis > tick
        return {"refuse": tick, "absorbe": None, "reste": 0.0, "soumis": None} if humeur < seuils["refuse"] and not tranquille else None
    if humeur > seuils["calme"]:
        return {"refuse": None}
    patience = _ticks(seuils["annees_avant_la_revolte"] * _constantes.CALENDAR_DAYS_PER_YEAR)
    return {"revolte": tick} if humeur <= seuils["revolte"] or tick - lien.refuse >= patience else None


def _le_mois(monde, etat) -> None:
    """Chaque vassal mécontent refuse, se révolte ou se calme, et chaque prince qui reprend des terres paie son mois. Les trois
    ordres de chaque pays se jugent sur la même lecture, et ses gens viennent à la requête."""
    from sim import ordres as _ordres
    from sim import requetes as _requetes
    from sim.diplomatie import Lecture
    lecture, seuils = Lecture(monde), charger_regles().seuils
    _ordres.juger(lecture)
    _requetes.ouvrir(lecture)
    vassaux = [vassal for suzerain in lecture.suzerains for vassal in lecture.vassaux(suzerain)]
    _oublier_les_vieux_faits(monde, etat, set(vassaux))
    changes = {vassal: _ce_qui_change(vassal_de(monde, vassal), lecture.humeur(vassal), lecture.tick, seuils)
               for vassal in vassaux if vassal != monde.maison_du_joueur}
    for vassal, champs in changes.items():
        if champs is not None:
            _ecrire(monde, vassal, **champs)
    for vassal in sorted(m for m, lien in etat.vassaux.items() if lien.absorbe is not None):
        _absorber_un_mois(monde, vassal)
    _oublier_les_vieux_droits(monde)


def avancer(monde) -> None:
    """Un jour de vassalité : les révoltes chaque jour ; les humeurs, et les terres qu'on reprend, au milieu du mois."""
    etat = vassalite_de(monde)
    if etat is None:
        return
    revoltes = sorted(m for m, lien in etat.vassaux.items() if lien.revolte is not None)
    if revoltes:
        from sim.diplomatie import Lecture
        lecture = Lecture(monde)
        for vassal in revoltes:
            _un_jour_de_revolte(lecture, vassal, charger_regles().revolte)
    mois = _constantes.FENETRE_FLUX_TICKS
    if monde.ticks_ecoules % mois == mois // _MOITIE:
        _le_mois(monde, etat)
