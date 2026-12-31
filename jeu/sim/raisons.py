"""Les raisons de guerre, les camps d'une guerre, la paix entre maisons liées, et la table de 1400
(`data/guerres-1400.json`).

Une guerre se déclare entre pays, pour une raison que le monde sert : une revendication (de la table,
d'une mission, d'un prétendant ou d'un héritage), une place perdue encore aux mains de l'adversaire, ou une terre dont les lieux obéissent aux deux pays
(les deux dernières de niveau 2). Elle se refuse contre son suzerain, son vassal, une maison du même
suzerain, ou sous une trêve ; entre deux membres du même ensemble, elle se paie (`sim/diplomatie.py`).
La table de 1400 pose les guerres, les trêves et les alliances en cours à l'ouverture du monde, et les
revendications ouvertes ce jour-là : des faits, jamais leur issue.

Les suzerains d'une maison sont ceux du registre, puis, à sa racine, ceux des puissances sur
lesquelles elle règne (`World.liens_des_maisons`). Le pays d'une maison est la première seigneurie de
sa chaîne du registre, sinon la racine de cette chaîne. Les fonctions qui reçoivent `par_id` (id →
fiche du registre) le refont quand on ne le donne pas : qui les appelle en boucle le donne.
"""
from dataclasses import asdict, dataclass
from datetime import date
import json
from pathlib import Path

import sim.constants as constantes
from sim.maisons import charger_maisons
from sim.model import _NoBadSpatialField
from sim.puissances import charger_table

_CHEMIN_TABLE_DE_1400 = Path(__file__).parents[1] / "data" / "guerres-1400.json"
_DATE_DE_LA_TABLE = "1400-01-01"
_SORTE_DEPART = "seigneurie"
_CHAMPS_DU_DOCUMENT = frozenset({"description", "date", "fidelite", "guerres", "treves", "alliances",
                                 "revendications"})
_CHAMPS_DES_LIGNES = {
    "guerres": frozenset({"id", "nom", "agresseur", "defenseur", "depuis", "raison", "source"}),
    "treves": frozenset({"id", "nom", "parties", "depuis", "jusqu_au", "raison", "source"}),
    "alliances": frozenset({"id", "nom", "parties", "depuis", "raison", "source"}),
    "revendications": frozenset({"id", "nom", "puissance", "cible", "depuis", "raison", "source"}),
}
REGLE_GUERRE_DE_1400 = "guerre_de_1400"
REGLE_TREVE_DE_1400 = "treve_de_1400"
REGLE_ALLIANCE_DE_1400 = "alliance_de_1400"
REGLE_REVENDICATION = "revendication"
REGLE_PLACE_PERDUE = "place_perdue"
REGLE_TERRE_DISPUTEE = "terre_disputee"
# Les revendications nées des siens (`sim.heritage`).
REGLE_PRETENDANT = "pretendant"
REGLE_HERITAGE = "heritage"
# Celle que donne une intrigue découverte (`sim.intrigue`) : elle ne réclame aucune terre.
REGLE_OFFENSE = "offense"
# Celle qu'on a contre un prince que son pape a excommunié (`sim.papes`) : elle ne réclame aucune terre.
REGLE_EXCOMMUNIE = "excommunie"
_TEXTE_PLACE_PERDUE = "Une place perdue est encore aux mains de l'adversaire."
_TEXTE_TERRE_DISPUTEE = "Des lieux de la même terre obéissent aux deux pays."
_TEXTE_EXCOMMUNIE = "Le pape de l'un a excommunié le prince de l'autre."
# Pourquoi un geste se refuse sur la terre d'un autre, tel que le joueur le lit.
PAS_SUR_VOS_TERRES = "pas sur vos terres : ce bourg a un autre maître"
SON_SEIGNEUR_SE_REVOLTE = "son seigneur s'est révolté : il ne vous obéit plus"


class GuerreInvalide(ValueError):
    """Une donnée de la guerre que le monde refuse, avec sa raison."""


@dataclass(frozen=True)
class Raison(_NoBadSpatialField):
    """Pourquoi une guerre, une trêve ou une revendication : la règle qui la porte et son texte, lisible
    par le joueur. `depuis` est une année ; `cell_id`, la terre en cause quand la règle en a une."""

    regle: str
    texte: str
    nom: str | None = None
    depuis: int | None = None
    source: str | None = None
    cell_id: int | None = None

    def en_document(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Treve(_NoBadSpatialField):
    """Une trêve entre deux maisons : elle tient tant que le tick n'a pas atteint `fin`."""

    identifiant: int
    a: str
    b: str
    fin: int
    raison: Raison

    def en_document(self) -> dict:
        return {"identifiant": self.identifiant, "maisons": [self.a, self.b], "fin": self.fin,
                "date_de_fin": constantes.date_de_tick(self.fin), "raison": self.raison.en_document()}


@dataclass(frozen=True)
class Revendication(_NoBadSpatialField):
    """Ce qu'une maison réclame à une autre."""

    maison: str
    cible: str
    raison: Raison


@dataclass(frozen=True)
class Lien(_NoBadSpatialField):
    """Ce que les puissances d'une maison disent d'elle : son suzerain et ses ensembles."""

    suzerain: str | None = None
    ensembles: tuple = ()


@dataclass(frozen=True)
class LigneDe1400(_NoBadSpatialField):
    """Une ligne de la table, entre deux puissances : agresseur et défenseur, les deux parties d'une
    trêve ou d'une alliance, ou la puissance qui réclame et sa cible. `fin` : le tick où finit une trêve."""

    identifiant: int
    a: int
    b: int
    raison: Raison
    fin: int | None = None


@dataclass(frozen=True)
class TableDe1400(_NoBadSpatialField):
    guerres: tuple
    treves: tuple
    revendications: tuple
    alliances: tuple = ()


# --- La table de 1400 -----------------------------------------------------------

def _texte(valeur, ou):
    if not isinstance(valeur, str) or not valeur.strip():
        raise GuerreInvalide(f"{ou} : texte absent ou vide")
    return valeur


def _entier(valeur, ou):
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise GuerreInvalide(f"{ou} : entier attendu, reçu {valeur!r}")
    return valeur


def _tick_de_date(valeur, ou, avant=False) -> int:
    """Le tick d'une date ISO dans le calendrier de 365 jours : l'inverse de `date_de_tick`. `avant` : un fait d'avant 1400 se lit
    aussi, son tick est négatif."""
    try:
        jour = date.fromisoformat(valeur)
        # L'an 1 n'est pas bissextile : son ordinal est le rang du jour, et le 29 février s'y refuse.
        rang = date(1, jour.month, jour.day).toordinal() - 1
    except (TypeError, ValueError) as exc:
        raise GuerreInvalide(f"{ou} : date AAAA-MM-JJ du calendrier de 365 jours attendue, reçu {valeur!r}") from exc
    jours = (jour.year - constantes.ANNEE_INITIALE) * constantes.CALENDAR_DAYS_PER_YEAR + rang
    if jours <= 0 and not avant:
        raise GuerreInvalide(f"{ou} : date après le {_DATE_DE_LA_TABLE} attendue, reçu {valeur!r}")
    return jours // constantes.TICK_DURATION_DAYS


def _lire_ligne(section, brute, vus, connues) -> LigneDe1400:
    if not isinstance(brute, dict):
        raise GuerreInvalide(f"{section} : ligne attendue, reçu {brute!r}")
    identifiant = _entier(brute.get("id"), f"{section}, champ id")
    ou = f"{section}, ligne {identifiant}"
    if identifiant in vus:
        raise GuerreInvalide(f"{ou} : identifiant dupliqué")
    vus.add(identifiant)
    champs = _CHAMPS_DES_LIGNES[section]
    if set(brute) != champs:
        raise GuerreInvalide(f"{ou} : champs {sorted(champs)} attendus, reçu {sorted(brute)}")
    nom, texte, source = (_texte(brute[champ], f"{ou}, champ {champ}") for champ in ("nom", "raison", "source"))
    depuis = _entier(brute["depuis"], f"{ou}, champ depuis")
    if depuis > constantes.ANNEE_INITIALE:
        raise GuerreInvalide(f"{ou}, champ depuis : année {constantes.ANNEE_INITIALE} au plus attendue")
    fin = None
    if section == "guerres":
        belligerants, regle = [brute["agresseur"], brute["defenseur"]], REGLE_GUERRE_DE_1400
    elif section in ("treves", "alliances"):
        belligerants, regle = brute["parties"], REGLE_TREVE_DE_1400 if section == "treves" else REGLE_ALLIANCE_DE_1400
        if not isinstance(belligerants, list) or len(belligerants) != len(("a", "b")):
            raise GuerreInvalide(f"{ou}, champ parties : deux puissances attendues")
        if section == "treves":
            fin = _tick_de_date(brute["jusqu_au"], f"{ou}, champ jusqu_au")
    else:
        belligerants, regle = [brute["puissance"], brute["cible"]], REGLE_REVENDICATION
    for puissance in belligerants:
        if _entier(puissance, f"{ou}, puissance") not in connues:
            raise GuerreInvalide(f"{ou} : puissance inconnue {puissance}")
    a, b = belligerants
    if a == b:
        raise GuerreInvalide(f"{ou} : deux puissances différentes attendues, reçu {a} deux fois")
    return LigneDe1400(identifiant, a, b, Raison(regle, texte, nom, depuis, source), fin)


def charger_table_de_1400(chemin=None, puissances=None) -> TableDe1400:
    """Lit la table des guerres, des trêves, des alliances et des revendications de 1400, la valide
    entièrement et rend ses lignes triées par identifiant. `puissances` : la table des puissances déjà lue."""
    chemin = _CHEMIN_TABLE_DE_1400 if chemin is None else Path(chemin)
    document = json.loads(chemin.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise GuerreInvalide("table de 1400 : objet attendu")
    for champ in sorted(set(document) - _CHAMPS_DU_DOCUMENT):
        raise GuerreInvalide(f"champ inconnu : {champ}")
    if document.get("date") != _DATE_DE_LA_TABLE:
        raise GuerreInvalide(f"champ date : {_DATE_DE_LA_TABLE!r} attendu")
    connues = {p.id for p in (charger_table() if puissances is None else puissances).puissances}
    lues = {}
    for section in _CHAMPS_DES_LIGNES:
        brutes = document.get(section)
        if not isinstance(brutes, list):
            raise GuerreInvalide(f"champ {section} : liste attendue")
        vus = set()
        lignes = [_lire_ligne(section, brute, vus, connues) for brute in brutes]
        lues[section] = tuple(sorted(lignes, key=lambda ligne: ligne.identifiant))
    if not lues["guerres"]:
        raise GuerreInvalide("champ guerres : liste vide")
    return TableDe1400(lues["guerres"], lues["treves"], lues["revendications"], lues["alliances"])


def liens_des_maisons(table_puissances, maisons) -> dict:
    """id de maison → `Lien`, pour chaque maison qui règne sur une puissance. Son suzerain est la tête
    de la puissance suzeraine déclarée, quand ce n'est pas elle-même (la première par puissance) ; ses
    ensembles, l'union de ceux de ses puissances."""
    # Importé ici : `sim.pays_servis` passe par le moteur, qui importe la guerre et ce module.
    from sim.pays_servis import tete_de_puissance
    suzerains, ensembles = {}, {}
    for puissance in table_puissances.puissances:
        tete = tete_de_puissance(puissance.id, maisons)
        miens = ensembles.setdefault(tete, set())
        if puissance.ensemble is not None:
            miens.add(puissance.ensemble)
        if puissance.suzerain is not None:
            suzerain = tete_de_puissance(puissance.suzerain, maisons)
            if suzerain != tete:
                suzerains.setdefault(tete, suzerain)
    return {tete: Lien(suzerains.get(tete), tuple(sorted(miens))) for tete, miens in sorted(ensembles.items())}


def poser_la_table_de_1400(monde, table=None) -> None:
    """Pose sur un monde au registre chargé les liens des puissances, les guerres, les trêves, les alliances et
    les revendications de 1400. Une puissance dont la tête manque au registre est refusée en la nommant."""
    from sim.diplomatie import ALLIANCE, Alliance, noter_les_promesses_jugees
    from sim.guerre import Guerre
    from sim.pays_servis import tete_de_puissance
    puissances, maisons = charger_table(), charger_maisons()
    table = charger_table_de_1400(puissances=puissances) if table is None else table
    connues = {m.id for m in monde.maisons}

    def tetes(section, ligne):
        couple = []
        for puissance in (ligne.a, ligne.b):
            tete = tete_de_puissance(puissance, maisons)
            if tete not in connues:
                raise GuerreInvalide(f"{section}, ligne {ligne.identifiant} : puissance {puissance} "
                                     f"sans maison au registre ({tete})")
            couple.append(tete)
        if couple[0] == couple[1]:
            raise GuerreInvalide(f"{section}, ligne {ligne.identifiant} : une même maison des deux côtés ({couple[0]})")
        return couple

    monde.liens_des_maisons = liens_des_maisons(puissances, maisons)
    monde.guerres = [Guerre(n, *tetes("guerres", ligne), 0, ligne.raison) for n, ligne in enumerate(table.guerres)]
    monde.treves = [Treve(n, *tetes("treves", ligne), ligne.fin, ligne.raison) for n, ligne in enumerate(table.treves)]
    monde.alliances = [Alliance(*sorted(tetes("alliances", ligne)), ALLIANCE, 0, ligne.raison)
                       for ligne in table.alliances]
    noter_les_promesses_jugees(monde)
    monde.revendications = tuple(Revendication(*tetes("revendications", ligne), ligne.raison)
                                 for ligne in table.revendications)


# --- Les liens entre maisons ------------------------------------------------------

def index_des_maisons(monde) -> dict:
    """id → fiche du registre."""
    return {m.id: m for m in monde.maisons}


def lignee_du_registre(par_id, maison) -> list:
    """La maison puis ses suzerains du registre, sans repasser par une maison vue."""
    lignee = [maison]
    while maison in par_id and par_id[maison].suzerain is not None and par_id[maison].suzerain not in lignee:
        maison = par_id[maison].suzerain
        lignee.append(maison)
    return lignee


def pays_du_registre(par_id, maison) -> set:
    """La maison et ses vassaux du registre, à tous les degrés : celles dont `lignee_du_registre` la contient.

    On descend du suzerain vers ses vassaux, sans remonter la lignée de chaque maison du monde.
    """
    vassaux = {}
    for identifiant, fiche in par_id.items():
        if fiche.suzerain is not None:
            vassaux.setdefault(fiche.suzerain, []).append(identifiant)
    pays, a_voir = {maison}, [maison]
    while a_voir:
        for vassal in vassaux.get(a_voir.pop(), ()):
            if vassal not in pays:
                pays.add(vassal)
                a_voir.append(vassal)
    return pays


def chaine(monde, par_id, maison) -> list:
    """La maison puis tous ses suzerains : ceux du registre, puis, à sa racine, ceux des puissances."""
    lignee = [maison]
    while True:
        fiche = par_id.get(maison)
        suzerain = None if fiche is None else fiche.suzerain
        if suzerain is None:
            lien = monde.liens_des_maisons.get(maison)
            suzerain = None if lien is None else lien.suzerain
        if suzerain is None or suzerain in lignee:
            return lignee
        maison = suzerain
        lignee.append(maison)


def _tete(par_id, lignee) -> str:
    return next((m for m in lignee if m in par_id and par_id[m].sorte == _SORTE_DEPART), lignee[-1])


def tete_du_pays(par_id, maison) -> str:
    """La première seigneurie de la chaîne du registre, sinon sa racine : une terre de départ est son
    propre pays, comme dans `sim.pays_servis`."""
    return _tete(par_id, lignee_du_registre(par_id, maison))


def refus_de_gouverner(monde, maison, cell_id, par_id=None) -> str | None:
    """Pourquoi cette maison ne commande pas la province, ou None. Elle en tient le bourg, ou son vassal, elle étant à la
    tête du pays et nul, de lui à elle, ne s'étant révolté."""
    from sim.vassalite import vassal_de
    maitre = next((lieu.maitre for lieu in monde.cells[cell_id].lieux if lieu.rang == 0), None)
    if maitre is None or maison is None:
        return PAS_SUR_VOS_TERRES
    if maitre == maison:
        return None
    par_id = index_des_maisons(monde) if par_id is None else par_id
    lignee = lignee_du_registre(par_id, maitre)
    if _tete(par_id, lignee) != maison:
        return PAS_SUR_VOS_TERRES
    return SON_SEIGNEUR_SE_REVOLTE if any(vassal_de(monde, m).revolte is not None for m in lignee[:lignee.index(maison)]) else None


def gouverne(monde, maison, cell_id, par_id=None) -> bool:
    """Vrai si cette maison commande la province (`refus_de_gouverner`)."""
    return refus_de_gouverner(monde, maison, cell_id, par_id) is None


def camps(guerre) -> tuple:
    """`(les maisons du côté de l'agresseur, celles du côté du défenseur)`, la tête de chaque camp la première,
    puis ses alliés dans l'ordre de leur entrée."""
    cotes = ([guerre.agresseur], [guerre.defenseur])
    for maison, tete, _depuis in guerre.allies:
        cotes[int(tete == guerre.defenseur)].append(maison)
    return cotes


def couples(guerres) -> list:
    """Les couples qui se font la guerre : chaque maison d'un camp contre chacune de l'autre."""
    return [(une, autre) for guerre in guerres for cotes in (camps(guerre),) for une in cotes[0] for autre in cotes[1]]


def en_conflit(paires, chaine_a, chaine_b) -> bool:
    """Vrai si un des couples oppose une maison de `chaine_a` à une maison de `chaine_b`."""
    return any((x in chaine_a and y in chaine_b) or (y in chaine_a and x in chaine_b) for x, y in paires)


def ensembles(monde, lignee) -> set:
    """Les ensembles (le Saint-Empire) dont une maison de cette chaîne est membre."""
    liens = (monde.liens_des_maisons.get(maison) for maison in lignee)
    return {ensemble for lien in liens if lien is not None for ensemble in lien.ensembles}


def verifier_paix_interieure(monde, maison, cible, par_id=None) -> str | None:
    """Pourquoi les liens de ces deux maisons interdisent la guerre entre elles, ou None."""
    if maison == cible:
        return None
    par_id = index_des_maisons(monde) if par_id is None else par_id
    mienne, sienne = chaine(monde, par_id, maison), chaine(monde, par_id, cible)
    if cible in mienne:
        return "cette maison est votre suzerain : on ne lui déclare pas la guerre"
    if maison in sienne:
        return "cette maison est votre vassale : on ne lui déclare pas la guerre"
    if mienne[-1] == sienne[-1]:
        return "cette maison sert le même suzerain que vous : on ne lui déclare pas la guerre"
    return None


def treve_entre(monde, a, b, par_id=None):
    """La trêve qui court entre `a` et `b`, ou None : les vassaux suivent leur suzerain."""
    actives = [t for t in monde.treves if t.fin > monde.ticks_ecoules]
    if not actives:
        return None
    par_id = index_des_maisons(monde) if par_id is None else par_id
    chaine_a, chaine_b = set(chaine(monde, par_id, a)), set(chaine(monde, par_id, b))
    return next((t for t in actives if en_conflit([(t.a, t.b)], chaine_a, chaine_b)), None)


# --- Les raisons ------------------------------------------------------------------

def _lire_les_terres(monde, par_id, pays):
    """En une passe des cellules : pays adverse → la plus petite cellule où ses lieux côtoient ceux de
    `pays`, et les maisons qui tiennent un lieu, par elles-mêmes ou par un vassal du registre."""
    tetes, tenants, disputees = {}, set(), {}
    for cid in sorted(monde.cells):
        presents = set()
        for lieu in monde.cells[cid].lieux:
            maitre = lieu.maitre
            if maitre is None:
                continue
            tete = tetes.get(maitre)
            if tete is None:
                lignee = lignee_du_registre(par_id, maitre)
                tete = tetes[maitre] = _tete(par_id, lignee)
                tenants.update(lignee)
            presents.add(tete)
        if pays in presents:
            for autre in presents:
                if autre != pays:
                    disputees.setdefault(autre, cid)
    return disputees, tenants


def _places_perdues(monde, par_id, maison) -> dict:
    """pays → la plus petite cellule d'une place prise au pays de `maison` (à elle ou à un seigneur
    de son pays) dont il tient encore le bourg."""
    perdues = {}
    for cid in sorted({p["cell_id"] for p in monde.prises if tete_du_pays(par_id, p["de"]) == maison}):
        maitre = next((l.maitre for l in monde.cells[cid].lieux if l.rang == 0), None)
        if maitre is not None:
            perdues.setdefault(tete_du_pays(par_id, maitre), cid)
    return perdues


def _la_premiere_raison(monde, maison, pays, perdues, disputees) -> Raison | None:
    """La première raison qui tient contre `pays` : revendication, place perdue, terre disputée, prince excommunié."""
    from sim import papes
    for revendication in monde.revendications:
        if revendication.maison == maison and revendication.cible == pays:
            return revendication.raison
    if pays in perdues:
        return Raison(REGLE_PLACE_PERDUE, _TEXTE_PLACE_PERDUE, cell_id=perdues[pays])
    if pays in disputees:
        return Raison(REGLE_TERRE_DISPUTEE, _TEXTE_TERRE_DISPUTEE, cell_id=disputees[pays])
    return Raison(REGLE_EXCOMMUNIE, _TEXTE_EXCOMMUNIE) if papes.doit_le_combattre(monde, maison, pays) else None


def lire_le_dossier(monde, maison, adversaire, par_id):
    """`(l'adversaire tient un lieu, la raison de guerre de `maison` contre lui ou None)`, en une passe
    des cellules. `maison` et `adversaire` sont deux têtes de pays différentes."""
    disputees, tenants = _lire_les_terres(monde, par_id, maison)
    raison = _la_premiere_raison(monde, maison, adversaire, _places_perdues(monde, par_id, maison), disputees)
    return adversaire in tenants, raison


def raison_de_guerre(monde, maison, cible, par_id=None) -> Raison | None:
    """La raison qu'a `maison` de faire la guerre au pays de `cible`, ou None. Elle ne dit rien de la
    paix intérieure, des trêves ni des guerres en cours."""
    par_id = index_des_maisons(monde) if par_id is None else par_id
    pays, adversaire = tete_du_pays(par_id, maison), tete_du_pays(par_id, cible)
    if pays == adversaire:
        return None
    disputees, _tenants = _lire_les_terres(monde, par_id, pays)
    return _la_premiere_raison(monde, maison, adversaire, _places_perdues(monde, par_id, maison), disputees)


def rivaux(monde, maison, par_id=None) -> dict:
    """Tête de pays → `Raison`, triés par identifiant : ceux à qui `maison` peut déclarer la guerre
    aujourd'hui. Vide pour une maison qui n'est pas la tête de son pays. Les cellules ne se lisent
    qu'une fois, quel que soit le nombre de rivaux."""
    from sim import papes
    par_id = index_des_maisons(monde) if par_id is None else par_id
    if tete_du_pays(par_id, maison) != maison:
        return {}
    disputees, tenants = _lire_les_terres(monde, par_id, maison)
    perdues = _places_perdues(monde, par_id, maison)
    reclames = {r.cible for r in monde.revendications if r.maison == maison}
    paires = couples(monde.guerres)
    mienne = set(chaine(monde, par_id, maison))
    trouves = {}
    for pays in sorted(set(disputees) | set(perdues) | reclames | papes.a_combattre(monde, maison)):
        if (pays == maison or pays not in tenants
                or verifier_paix_interieure(monde, maison, pays, par_id) is not None
                or treve_entre(monde, maison, pays, par_id) is not None
                or en_conflit(paires, mienne, set(chaine(monde, par_id, pays)))):
            continue
        trouves[pays] = _la_premiere_raison(monde, maison, pays, perdues, disputees)
    return trouves
