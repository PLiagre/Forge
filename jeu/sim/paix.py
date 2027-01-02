"""La paix : proposer, accepter, refuser, signer, s'épuiser.

Seules les deux maisons qu'une guerre oppose directement traitent, chacune pour ceux qui l'aident : la
trêve lie tout un camp à l'autre, et chacun garde ce qu'il a pris. Les gestes sont des intentions
(`sim/intentions.py`) que le joueur et l'IA déposent par le même chemin ; ce module dit pourquoi
elles se refusent, ce qu'un traité écrit au monde, quand une guerre finit d'elle-même et ce que pèse
une paix. Les chiffres vivent dans `data/paix.toml` (niveau 2).

Des termes sont toujours vus d'une maison : ce qu'elle donne et ce qu'elle reçoit. Ceux d'une
proposition sont vus de son auteur ; `Termes.inverses` les rend vus de l'autre. Une terre est faite
des lieux d'une cellule que tient le pays qui la cède ; `cell_id` reste la seule clé spatiale.
"""
import copy
from dataclasses import dataclass, replace
import math
from pathlib import Path
import sys

import sim.constants as _constantes
from sim import diplomatie as _diplomatie
from sim import flux as _flux
from sim import guerre as _guerre
from sim.lecture_toml import lire_toml
from sim.lieux import par_rang
from sim.model import _NoBadSpatialField
from sim.raisons import (REGLE_OFFENSE, GuerreInvalide, Lien, Raison, Treve, camps, chaine, couples, index_des_maisons,
                         pays_du_registre, tete_du_pays)
from sim.rencontres import FINIE

_CHEMIN = Path(__file__).parents[1] / "data" / "paix.toml"
_SECTIONS = {
    "traite": ("treve_annees_minimum", "treve_annees_maximum", "proposition_jours"),
    "epuisement": ("jours_sans_avancer", "treve_annees"),
    "poids": ("guerre_en_cours", "sans_avancer_par_an", "place_perdue", "place_prise", "places_maximum",
              "bataille_perdue", "bataille_gagnee", "batailles_maximum", "hommes", "grenier", "terre",
              "part_du_pays", "grain", "grain_maximum", "hommage", "cause", "capitale"),
    "ia": ("treve_annees", "jours_entre_propositions", "parts_du_grenier", "hommage_rapport_des_hommes"),
    "noms": ("guerre_en_cours", "sans_avancer", "hommes", "grenier", "places_perdues", "places_prises", "batailles_perdues",
             "batailles_gagnees", "terres_recues", "terres_cedees", "places_rendues", "grain_recu", "grain_verse",
             "hommage_recu", "hommage_rendu", "cause_obtenue", "capitale_perdue"),
}
# La section des noms des raisons, la seule dont les données sont des mots.
_NOMS = "noms"
_ENTIERS = (("traite", "treve_annees_minimum"), ("traite", "treve_annees_maximum"), ("traite", "proposition_jours"),
            ("epuisement", "jours_sans_avancer"), ("epuisement", "treve_annees"), ("poids", "places_maximum"),
            ("poids", "batailles_maximum"), ("ia", "treve_annees"), ("ia", "jours_entre_propositions"))
# Le seul poids qui coûte : il est négatif ou nul, les autres positifs ou nuls.
_POIDS_QUI_COUTE = "guerre_en_cours"
# La seule donnée qui est une liste.
_PARTS = "parts_du_grenier"
_CHAMPS_DES_TERMES = ("donne", "recoit", "treve_annees")
_CHAMPS_D_UNE_PART = ("terres", "grain_kg", "hommage")

EN_ATTENTE, ACCEPTEE, REFUSEE, CADUQUE = "en_attente", "acceptee", "refusee", "caduque"
TRAITE, CONQUETE, EPUISEMENT = "traite", "conquete", "epuisement"
REGLE_TRAITE, REGLE_EPUISEMENT = "traite_de_paix", "guerre_epuisee"
_TEXTES_DES_TREVES = {
    REGLE_TRAITE: "Une trêve jurée par le traité de paix.",
    REGLE_EPUISEMENT: "La guerre s'est éteinte, personne n'y avançant plus : une trêve la suit.",
}


@dataclass(frozen=True)
class Regles:
    treve_annees_minimum: int
    treve_annees_maximum: int
    proposition_jours: int
    epuisement_jours_sans_avancer: int
    epuisement_treve_annees: int
    guerre_en_cours: float
    sans_avancer_par_an: float
    place_perdue: float
    place_prise: float
    places_maximum: int
    bataille_perdue: float
    bataille_gagnee: float
    batailles_maximum: int
    hommes: float
    grenier: float
    terre: float
    part_du_pays: float
    grain: float
    grain_maximum: float
    hommage: float
    cause: float
    capitale: float
    ia_treve_annees: int
    ia_jours_entre_propositions: int
    ia_parts_du_grenier: tuple
    ia_hommage_rapport_des_hommes: float
    # Chaque raison qui pèse une paix, en deux ou trois mots.
    noms: dict


@dataclass(frozen=True)
class Part(_NoBadSpatialField):
    """Ce qu'un côté cède : des terres (`cell_id`, triées), du grain et, s'il le prête, son hommage."""

    terres: tuple = ()
    grain_kg: float = 0
    hommage: bool = False

    def en_document(self) -> dict:
        return {"terres": list(self.terres), "grain_kg": self.grain_kg, "hommage": self.hommage}


@dataclass(frozen=True)
class Termes(_NoBadSpatialField):
    """Les termes d'une paix, vus d'une maison : ce qu'elle donne, ce qu'elle reçoit, la trêve."""

    donne: Part
    recoit: Part
    treve_annees: int

    def inverses(self):
        return Termes(self.recoit, self.donne, self.treve_annees)

    def en_document(self) -> dict:
        return {"donne": self.donne.en_document(), "recoit": self.recoit.en_document(),
                "treve_annees": self.treve_annees}


@dataclass(frozen=True)
class Proposition(_NoBadSpatialField):
    """Une paix proposée par `de` à `a` pour la guerre `guerre` ; `reponse` : `{tick, total, raisons}` ou None."""

    identifiant: int
    guerre: int
    de: str
    a: str
    termes: Termes
    tick: int
    etat: str = EN_ATTENTE
    reponse: dict | None = None

    def en_document(self) -> dict:
        return {"identifiant": self.identifiant, "guerre": self.guerre, "de": self.de, "a": self.a,
                "termes": self.termes.en_document(), "tick": self.tick, "etat": self.etat,
                "reponse": copy.deepcopy(self.reponse)}


@dataclass(frozen=True)
class Balance(_NoBadSpatialField):
    """Ce que pèse une paix pour `maison` avant ses termes, lu une fois sur le monde.

    `raisons` : celles que les termes ne changent pas. `terres` : maison → {cell_id → habitants des
    lieux de son pays}, pour les deux côtés. `places_prises` : les cellules qu'elle a prises à l'autre
    dans cette guerre et qu'elle tient encore. `cause` : la raison pour laquelle elle a déclaré cette
    guerre ; None pour le défenseur ou une guerre sans raison.
    """

    maison: str
    autre: str
    regles: Regles
    raisons: tuple
    habitants_du_pays: int
    reserve_kg: float
    terres: dict
    places_prises: frozenset = frozenset()
    cause: Raison | None = None


# --- Les données ------------------------------------------------------------------

def _lire_les_parts(valeur, ou) -> tuple:
    """Des parts dans ]0, 1], de la plus grande à la plus petite."""
    if not isinstance(valeur, list) or not valeur:
        raise GuerreInvalide(f"{ou} : liste de parts attendue")
    parts = tuple(_guerre._nombre(part, ou, 0, 1) for part in valeur)
    if any(avant <= apres for avant, apres in zip(parts, parts[1:])):
        raise GuerreInvalide(f"{ou} : parts décroissantes attendues")
    return parts


def lire_regles(document) -> Regles:
    """Valide un document déjà lu : sections et champs exacts, années et jours entiers, poids bornés."""
    if not isinstance(document, dict):
        raise GuerreInvalide("document de la paix : table attendue")
    for section in sorted(set(document) - set(_SECTIONS)):
        raise GuerreInvalide(f"section inconnue : {section}")
    for section, champs in _SECTIONS.items():
        brute = document.get(section)
        if not isinstance(brute, dict):
            raise GuerreInvalide(f"{section} : table attendue")
        if set(brute) != set(champs):
            raise GuerreInvalide(f"{section} : champs {sorted(champs)} attendus, reçu {sorted(brute)}")
    valeurs = []
    for section, champs in _SECTIONS.items():
        for champ in champs:
            valeur, ou = document[section][champ], f"{section}.{champ}"
            if section == _NOMS:
                if not isinstance(valeur, str) or not valeur.strip():
                    raise GuerreInvalide(f"{ou} : un nom attendu")
                continue
            if (section, champ) in _ENTIERS:
                if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 1:
                    raise GuerreInvalide(f"{ou} : entier au moins égal à 1 attendu")
            elif champ == _PARTS:
                valeur = _lire_les_parts(valeur, ou)
            elif section == "ia":
                # Le seul nombre de l'IA qui ne soit ni entier ni liste : un rapport de forces.
                valeur = _guerre._nombre(valeur, ou, 1, strict=False)
            elif champ == _POIDS_QUI_COUTE:
                valeur = _guerre._nombre(valeur, ou, -math.inf, 0, strict=False)
            else:
                valeur = _guerre._nombre(valeur, ou, 0, strict=False)
            valeurs.append(valeur)
    regles = Regles(*valeurs, noms=dict(document[_NOMS]))
    if regles.treve_annees_minimum > regles.treve_annees_maximum:
        raise GuerreInvalide("traite.treve_annees_minimum : au plus traite.treve_annees_maximum")
    if not regles.treve_annees_minimum <= regles.ia_treve_annees <= regles.treve_annees_maximum:
        raise GuerreInvalide("ia.treve_annees : entre traite.treve_annees_minimum et traite.treve_annees_maximum")
    return regles


def charger_regles(chemin=None) -> Regles:
    return lire_regles(lire_toml(chemin if chemin is not None else _CHEMIN))


def _ticks(jours) -> int:
    return math.ceil(jours / _constantes.TICK_DURATION_DAYS)


# --- Lire le monde ----------------------------------------------------------------

def guerre_directe(monde, maison, cible):
    """La première guerre ouverte dont `maison` et `cible` sont l'agresseur et le défenseur, ou None."""
    return next((g for g in monde.guerres if {g.agresseur, g.defenseur} == {maison, cible}), None)


def _grenier(monde, maison) -> float:
    return monde.greniers.get(maison, {}).get(_constantes.MARCHANDISE_NOURRITURE, 0.0)


def _a_un_siege(monde, maison) -> bool:
    """Vrai si la maison a un siège sur la carte et sa place dans la table des routes : elle peut recevoir
    des lieux et du grain."""
    fiche = _guerre._maison(monde, maison)
    return fiche.cell_id in monde.cells and maison in getattr(monde.routes_des_lieux, "noms", ())


def _lieux_du_pays(monde, par_id, cell_id, pays) -> list:
    """Les lieux de la cellule que tient ce pays, par rang ; aucun pour une cellule inconnue."""
    cellule = monde.cells.get(cell_id)
    if cellule is None:
        return []
    return [lieu for lieu in sorted(cellule.lieux, key=lambda l: l.rang)
            if lieu.maitre is not None and tete_du_pays(par_id, lieu.maitre) == pays]


def terres_des_pays(monde, par_id, pays) -> dict:
    """Pour chaque pays donné, {cell_id → (rangs, habitants)} de ses lieux, en une passe des cellules."""
    terres = {p: {} for p in pays}
    # Le pays d'un maître est l'un des siens au registre : seuls les vassaux des pays donnés se lisent.
    tetes = {maitre: p for p in terres for maitre in pays_du_registre(par_id, p) if tete_du_pays(par_id, maitre) == p}
    for cid, cellule in sorted(monde.cells.items()):
        for lieu in sorted([lieu for lieu in cellule.lieux if lieu.maitre in tetes], key=par_rang):
            tete = tetes[lieu.maitre]
            rangs, habitants = terres[tete].get(cid, ((), 0))
            terres[tete][cid] = ((*rangs, lieu.rang), habitants + lieu.population)
    return terres


def _camps(monde, par_id, guerre):
    """La lecture maison → la tête du camp de `guerre` qu'elle sert, par elle-même, par le plus proche de ses suzerains
    qui y combat ou par le pays qu'il aide ; None pour qui n'y combat pas."""
    lus, tetes = {}, {maison: cote[0] for cote in camps(guerre) for maison in cote}

    def camp(maison):
        if maison not in lus:
            lus[maison] = next((tetes[m] for m in chaine(monde, par_id, maison) if m in tetes), None)
        return lus[maison]
    return camp


def _prises_de_la_guerre(monde, guerre, camp):
    """`(prise, camp qui perd, camp qui prend)` des places passées d'un camp à l'autre depuis le début."""
    for prise in monde.prises:
        if prise["tick"] >= guerre.debut:
            de, a = camp(prise["de"]), camp(prise["a"])
            if de is not None and a is not None and de != a:
                yield prise, de, a


def _derniere_prise(monde, guerre, camp) -> int:
    """La dernière fois qu'une place a changé de camp pour la première fois dans cette guerre, ou son début :
    une place reprise encore et encore n'avance personne."""
    premieres = {}
    for prise, _de, _a in _prises_de_la_guerre(monde, guerre, camp):
        premieres.setdefault(prise["cell_id"], prise["tick"])
    return max([guerre.debut, *premieres.values()])


def _batailles_de_la_guerre(monde, guerre, camp):
    """`(bataille, camp qui gagne, camp qui perd)` des batailles livrées entre les deux camps depuis le début ;
    une dérobade n'en est pas une."""
    for bataille in monde.batailles:
        if bataille.etat != FINIE or bataille.tick < guerre.debut:
            continue
        lus = [camp(engage.maison) for engage in bataille.camps]
        if None not in lus and lus[0] != lus[1]:
            vainqueur = bataille.issue["vainqueur"]
            yield bataille, lus[vainqueur], lus[1 - vainqueur]


def derniere_avancee(monde, par_id, guerre) -> int:
    """Le plus tardif du début de la guerre, de la dernière place neuve prise entre les deux camps, du début
    d'un siège en cours entre eux et de leur dernière bataille livrée."""
    if not monde.prises and not monde.sieges and not monde.batailles:
        return guerre.debut
    camp = _camps(monde, par_id, guerre)
    sieges = (s.debut for _cid, s in sorted(monde.sieges.items())
              if {camp(s.assiegeant), camp(s.defenseur)} == {guerre.agresseur, guerre.defenseur})
    batailles = (b.tick for b, _gagne, _perd in _batailles_de_la_guerre(monde, guerre, camp))
    return max([_derniere_prise(monde, guerre, camp), *sieges, *batailles])


def avancees_des_guerres(monde) -> dict:
    """identifiant de guerre → `{derniere_avancee, s_epuise_le}`, ce que le service ajoute à chaque guerre."""
    if not monde.guerres:
        return {}
    jours = _ticks(charger_regles().epuisement_jours_sans_avancer)
    par_id = index_des_maisons(monde) if monde.prises or monde.sieges or monde.batailles else None
    avancees = {}
    for guerre in monde.guerres:
        tick = derniere_avancee(monde, par_id, guerre)
        avancees[guerre.identifiant] = {"derniere_avancee": tick,
                                        "s_epuise_le": _constantes.date_de_tick(tick + jours)}
    return avancees


# --- Les refus --------------------------------------------------------------------
#
# Comme ceux de la guerre, les refus se lisent tels quels par le joueur : aucun identifiant, chaque
# nombre avec son unité ; « vous » désigne la maison qui fait le geste. Un refus de forme garde ce
# qu'il a reçu.

def au_depot(monde, deposant):
    """Le grain que chaque côté peut verser au moment du dépôt : le grain libre du déposant, le grenier
    de l'autre."""
    from sim import intentions
    return lambda maison: (intentions.grain_libre_de(monde, maison) if maison == deposant
                           else _grenier(monde, maison))


def lire_termes(brute):
    """`(refus, Termes)` : la forme des termes d'une intention."""
    if not isinstance(brute, dict) or set(brute) != set(_CHAMPS_DES_TERMES):
        return f"termes invalides : donne, recoit et treve_annees attendus, reçu {brute!r}", None
    parts = []
    for cote in ("donne", "recoit"):
        part = brute[cote]
        if not isinstance(part, dict) or set(part) != set(_CHAMPS_D_UNE_PART):
            return f"termes invalides : {cote} : terres, grain_kg et hommage attendus, reçu {part!r}", None
        terres, kg, hommage = (part[champ] for champ in _CHAMPS_D_UNE_PART)
        if not isinstance(terres, list) or any(isinstance(t, bool) or not isinstance(t, int) for t in terres):
            return f"termes invalides : {cote}.terres : liste d'entiers attendue, reçu {terres!r}", None
        if (isinstance(kg, bool) or not isinstance(kg, (int, float))
                or (isinstance(kg, float) and not math.isfinite(kg)) or not 0 <= kg <= sys.float_info.max):
            return f"termes invalides : {cote}.grain_kg : nombre fini positif ou nul attendu, reçu {kg!r}", None
        if not isinstance(hommage, bool):
            return f"termes invalides : {cote}.hommage : vrai ou faux attendu, reçu {hommage!r}", None
        parts.append(Part(tuple(sorted(terres)), kg, hommage))
    annees = brute["treve_annees"]
    if isinstance(annees, bool) or not isinstance(annees, int):
        return f"termes invalides : treve_annees : entier attendu, reçu {annees!r}", None
    return None, Termes(*parts, annees)


def _refus_des_terres(monde, par_id, cessions, lecteur):
    """`cessions` : `((cédant, part, preneur), …)`."""
    for cedant, part, _preneur in cessions:
        if any(not _lieux_du_pays(monde, par_id, cid, cedant) for cid in part.terres):
            return ("vous ne tenez rien sur une des terres à céder" if cedant == lecteur
                    else "cette maison ne tient rien sur une des terres demandées")
    for cedant, part, _preneur in cessions:
        if par_id[cedant].cell_id in part.terres:
            return ("la terre de votre capitale ne se cède pas" if cedant == lecteur
                    else "la terre de la capitale de cette maison ne se cède pas")
    nommees = [cid for _cedant, part, _preneur in cessions for cid in part.terres]
    if len(nommees) != len(set(nommees)):
        return "une terre est nommée deux fois"
    if any(part.terres and not _a_un_siege(monde, preneur) for _cedant, part, preneur in cessions):
        return "aucune terre ne passe à une maison sans siège sur la carte"
    return None


def _rancon(de, a, termes):
    """`(payeur, bénéficiaire, kg)` du grain d'une paix proposée par `de` à `a`, ou None."""
    if termes.donne.grain_kg > 0:
        return de, a, termes.donne.grain_kg
    if termes.recoit.grain_kg > 0:
        return a, de, termes.recoit.grain_kg
    return None


def _refus_du_grain(monde, de, a, termes, disponible, lecteur):
    if termes.donne.grain_kg > 0 and termes.recoit.grain_kg > 0:
        return "le grain ne va que dans un sens"
    rancon = _rancon(de, a, termes)
    if rancon is None:
        return None
    payeur, beneficiaire, kg = rancon
    reste = disponible(payeur)
    if kg > reste:
        demande, offert = _guerre.ecrire_nombre(kg), _guerre.ecrire_nombre(reste)
        return (f"grenier insuffisant : {demande} kg de grain à verser, {offert} kg disponibles" if payeur == lecteur
                else f"cette maison n'a pas tant de grain : {demande} kg à verser, {offert} kg à son grenier")
    if not (_a_un_siege(monde, payeur) and _a_un_siege(monde, beneficiaire)):
        return "une rançon ne va que d'un siège sur la carte à un autre"
    return None


def _peut_quitter(monde, par_id, vassal, preneur) -> bool:
    """Un suzerain venu de `World.liens_des_maisons` se quitte par traité pour le pays qui a contre le
    vassal une revendication ouverte ; un suzerain du registre ne se quitte pas. Une offense ne réclame rien."""
    return (par_id[vassal].suzerain is None and preneur not in chaine(monde, par_id, vassal)
            and any(r.maison == preneur and r.cible == vassal and r.raison.regle != REGLE_OFFENSE for r in monde.revendications))


def _refus_de_l_hommage(monde, par_id, de, a, termes, lecteur):
    if termes.donne.hommage and termes.recoit.hommage:
        return "l'hommage ne se prête que dans un sens"
    for vassal, suzerain, part in ((de, a, termes.donne), (a, de, termes.recoit)):
        if not part.hommage:
            continue
        if len(chaine(monde, par_id, vassal)) > 1 and not _peut_quitter(monde, par_id, vassal, suzerain):
            return ("vous avez déjà un suzerain : vous ne prêtez pas un second hommage" if vassal == lecteur
                    else "cette maison a déjà un suzerain : elle ne prête pas un second hommage")
        if vassal in chaine(monde, par_id, suzerain):
            return ("cette maison dépend déjà de vous : vous ne lui prêtez pas hommage" if vassal == lecteur
                    else "vous dépendez déjà de cette maison : elle ne vous prête pas hommage")
    return None


def _refus_des_termes(monde, par_id, de, a, termes, disponible, lecteur):
    """La raison pour laquelle ces termes, vus de `de`, ne tiennent pas, ou None. `disponible(maison)` :
    le grain qu'elle peut verser ; `lecteur` : la maison qui lit le refus."""
    refus = (_refus_des_terres(monde, par_id, ((de, termes.donne, a), (a, termes.recoit, de)), lecteur)
             or _refus_du_grain(monde, de, a, termes, disponible, lecteur)
             or _refus_de_l_hommage(monde, par_id, de, a, termes, lecteur))
    if refus is not None:
        return refus
    regles = charger_regles()
    minimum, maximum = regles.treve_annees_minimum, regles.treve_annees_maximum
    if not minimum <= termes.treve_annees <= maximum:
        return (f"une trêve de traité dure au moins {_guerre.ecrire_nombre(minimum)} {'ans' if minimum > 1 else 'an'} "
                f"et au plus {_guerre.ecrire_nombre(maximum)} {'ans' if maximum > 1 else 'an'}")
    return None


def verifier_proposition(monde, maison, cible, brute, disponible, deposees=()):
    """`(refus, guerre, termes)` d'une paix que `maison` propose à `cible`. `deposees` : les couples
    (maison, cible) des propositions déjà déposées pour le tick."""
    if _guerre._maison(monde, maison) is None:
        return f"maison inconnue ou mal formée : {maison!r}", None, None
    if _guerre._maison(monde, cible) is None:
        return f"cible inconnue : {cible!r}", None, None
    par_id = index_des_maisons(monde)
    if tete_du_pays(par_id, maison) != maison:
        return "un seigneur ne traite pas sans son suzerain", None, None
    guerre = guerre_directe(monde, maison, cible)
    if guerre is None:
        return "aucune guerre ne vous oppose directement à cette maison", None, None
    if any({auteur, autre} == {maison, cible} for auteur, autre in deposees):
        return "une proposition de paix est déjà envoyée aujourd'hui pour cette guerre", guerre, None
    refus, termes = lire_termes(brute)
    if refus is None:
        refus = _refus_des_termes(monde, par_id, maison, cible, termes, disponible, maison)
    return refus, guerre, termes


def verifier_reponse(monde, maison, identifiant, repondues=()):
    """`(refus, proposition)` d'une réponse de `maison`. `repondues` : les propositions auxquelles une
    réponse est déjà déposée pour le tick."""
    if isinstance(identifiant, bool) or not isinstance(identifiant, int):
        return f"proposition invalide : entier attendu, reçu {identifiant!r}", None
    proposition = next((p for p in monde.propositions if p.identifiant == identifiant), None)
    if proposition is None:
        return "cette proposition n'existe plus", None
    if proposition.a != maison:
        return "cette proposition ne vous est pas adressée", None
    if proposition.etat != EN_ATTENTE:
        return "cette proposition n'attend plus de réponse", None
    if identifiant in repondues:
        return "une réponse à cette proposition est déjà envoyée aujourd'hui", None
    return None, proposition


def verifier_acceptation(monde, proposition, disponible):
    """La raison pour laquelle les termes de la proposition ne tiennent plus, ou None."""
    return _refus_des_termes(monde, index_des_maisons(monde), proposition.de, proposition.a, proposition.termes,
                             disponible, proposition.a)


def paiement(proposition):
    """`(payeur, kg)` du grain que son acceptation ferait partir ; `(None, 0)` sans rançon."""
    rancon = _rancon(proposition.de, proposition.a, proposition.termes)
    return (None, 0) if rancon is None else (rancon[0], rancon[-1])


# --- Les gestes appliqués ---------------------------------------------------------

def deposer(monde, maison, cible, termes) -> Proposition | None:
    """La proposition entre au monde si elle tient encore ; elle remplace la précédente du même auteur
    pour la même guerre."""
    refus, guerre, lus = verifier_proposition(monde, maison, cible, termes.en_document(),
                                              lambda m: _grenier(monde, m))
    if refus is not None:
        return None
    proposition = Proposition(monde.propositions_deposees, guerre.identifiant, maison, cible, lus, monde.ticks_ecoules)
    monde.propositions_deposees += 1
    monde.propositions = [*(p for p in monde.propositions
                            if (p.guerre, p.de) != (guerre.identifiant, maison)), proposition]
    return proposition


def _reponse(monde, guerre, proposition) -> dict:
    """La réponse telle qu'elle se garde : l'avis de la maison qui répond, lu avant tout changement, sauf
    celui du joueur, dont les raisons sont les siennes."""
    reponse = {"tick": monde.ticks_ecoules, "total": None, "raisons": None}
    if proposition.a != monde.maison_du_joueur:
        avis = peser(monde, guerre, proposition.a, proposition.termes.inverses())
        reponse |= {"total": avis["total"], "raisons": avis["raisons"]}
    return reponse


def _a_repondre(monde, maison, identifiant):
    """`(proposition, guerre)` d'une réponse qui s'applique, ou `(None, None)`."""
    refus, proposition = verifier_reponse(monde, maison, identifiant)
    if refus is not None:
        return None, None
    guerre = next((g for g in monde.guerres if g.identifiant == proposition.guerre), None)
    return (None, None) if guerre is None else (proposition, guerre)


def accepter(monde, maison, identifiant) -> None:
    """Signe la paix si les termes tiennent encore ; sinon rien ne s'écrit et la proposition attend."""
    proposition, guerre = _a_repondre(monde, maison, identifiant)
    if proposition is None or verifier_acceptation(monde, proposition, lambda m: _grenier(monde, m)) is not None:
        return
    signer(monde, guerre, replace(proposition, etat=ACCEPTEE, reponse=_reponse(monde, guerre, proposition)))


def refuser(monde, maison, identifiant) -> None:
    proposition, guerre = _a_repondre(monde, maison, identifiant)
    if proposition is None:
        return
    refusee = replace(proposition, etat=REFUSEE, reponse=_reponse(monde, guerre, proposition))
    monde.propositions = [refusee if p.identifiant == identifiant else p for p in monde.propositions]


def envoyer_le_grain(monde, payeur, beneficiaire, kg) -> None:
    """Le grain d'une rançon ou d'une dot quitte le grenier du payeur en convoi vers le siège du bénéficiaire.

    Le prélèvement du même tick lui fait perdre son premier jour, comme à un secours ; il entre au
    grenier à l'arrivée. Les flux le comptent au rendu du payeur et à la charge en route vers le
    bénéficiaire.
    """
    from sim.convois import jours_entre_sieges
    from sim.prelevement import GroupeArrivee
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    par_id = index_des_maisons(monde)
    jours = jours_entre_sieges(monde, par_id[payeur], par_id[beneficiaire])
    panier = monde.greniers[payeur]
    panier[nourriture] = panier.get(nourriture, 0.0) - kg
    noms = monde.routes_des_lieux.noms
    tick = monde.ticks_ecoules + jours - 1
    groupe = monde.convois.get(tick)
    if groupe is None:
        groupe = monde.convois[tick] = GroupeArrivee(len(noms))
    indice = noms.index(beneficiaire)
    groupe.charges[indice] += kg / groupe.facteur
    groupe.total += kg
    jour = _flux.jour_courant(monde)
    if jour is not None:
        jour.rendu[noms.index(payeur)] += kg
        monde.flux.en_route[indice] += kg


def _preter_hommage(monde, vassal, suzerain) -> None:
    """Le vassal garde son pays ; il suit son suzerain et ne lui fait plus la guerre."""
    lien = monde.liens_des_maisons.get(vassal, Lien())
    monde.liens_des_maisons = {**monde.liens_des_maisons, vassal: Lien(suzerain, lien.ensembles)}
    monde.hommages = [*monde.hommages, {"vassal": vassal, "suzerain": suzerain, "tick": monde.ticks_ecoules}]


def poser_une_treve(monde, une, autre, annees, regle, texte) -> Treve:
    """Une trêve de tant d'années entre deux maisons, à compter d'aujourd'hui."""
    fin = monde.ticks_ecoules + annees * _constantes.CALENDAR_DAYS_PER_YEAR // _constantes.TICK_DURATION_DAYS
    raison = Raison(regle, texte, depuis=_constantes.date_de_tick(monde.ticks_ecoules)["annee"])
    treve = Treve(max((t.identifiant for t in monde.treves), default=-1) + 1, une, autre, fin, raison)
    monde.treves = [*monde.treves, treve]
    return treve


def _poser_la_treve(monde, guerre, annees, regle) -> Treve:
    """La trêve qui suit une guerre lie chaque maison d'un camp à chacune de l'autre ; rend celle des deux têtes."""
    treves = [poser_une_treve(monde, une, autre, annees, regle, _TEXTES_DES_TREVES[regle])
              for une, autre in couples((guerre,))]
    return next(iter(treves))


def _finir(monde, guerre, issue, proposition=None, terres=(), treve=None) -> None:
    """La guerre et ses propositions sortent du monde ; `World.paix` garde comment elle a fini."""
    monde.guerres = [g for g in monde.guerres if g.identifiant != guerre.identifiant]
    monde.propositions = [p for p in monde.propositions if p.guerre != guerre.identifiant]
    monde.paix = [*monde.paix, {
        "tick": monde.ticks_ecoules, "issue": issue, "guerre": guerre.en_document(),
        "proposition": None if proposition is None else proposition.en_document(), "terres": list(terres),
        "treve": None if treve is None else treve.en_document()}]


def signer(monde, guerre, proposition) -> None:
    """Les terres changent de main, la rançon part, l'hommage se prête, la trêve se pose et la guerre finit."""
    par_id = index_des_maisons(monde)
    de, a, termes = proposition.de, proposition.a, proposition.termes
    terres = []
    for cedant, part, preneur in ((de, termes.donne, a), (a, termes.recoit, de)):
        for cid in part.terres:
            maitres = sorted({lieu.maitre for lieu in _lieux_du_pays(monde, par_id, cid, cedant)})
            rangs = sorted(rang for maitre in maitres for rang in _guerre.transmettre(monde, cid, maitre, preneur))
            terres.append({"cell_id": cid, "rangs": rangs, "de": cedant, "a": preneur})
            _diplomatie.la_terre_est_cedee(monde, cid, cedant, preneur)
    rancon = _rancon(de, a, termes)
    if rancon is not None:
        envoyer_le_grain(monde, *rancon)
    for vassal, suzerain, part in ((de, a, termes.donne), (a, de, termes.recoit)):
        if part.hommage:
            _preter_hommage(monde, vassal, suzerain)
    treve = _poser_la_treve(monde, guerre, termes.treve_annees, REGLE_TRAITE)
    _finir(monde, guerre, TRAITE, proposition, terres, treve)


# --- Le maillon de la paix --------------------------------------------------------

def _finir_les_conquetes(monde) -> None:
    """Les jours où une place est tombée, une guerre dont une des deux têtes, vassaux compris, ne tient
    plus aucun lieu finit ; un allié qui n'en tient plus la quitte."""
    if not monde.prises or monde.prises[-1]["tick"] != monde.ticks_ecoules:
        return
    par_id, sans_terre = index_des_maisons(monde), {m for g in monde.guerres for cote in camps(g) for m in cote}
    for maitre in dict.fromkeys(lieu.maitre for cellule in monde.cells.values() for lieu in cellule.lieux):
        if not sans_terre:
            return
        if maitre is not None:
            sans_terre.difference_update(chaine(monde, par_id, maitre))
    monde.guerres = [replace(g, allies=tuple(a for a in g.allies if a[0] not in sans_terre)) for g in monde.guerres]
    for guerre in monde.guerres:
        if guerre.agresseur in sans_terre or guerre.defenseur in sans_terre:
            _finir(monde, guerre, CONQUETE)


def _eteindre_les_guerres(monde, regles) -> None:
    """Une guerre où personne n'avance depuis `epuisement_jours_sans_avancer` jours finit, avec une trêve."""
    jours, par_id = _ticks(regles.epuisement_jours_sans_avancer), None
    for guerre in monde.guerres:
        if monde.ticks_ecoules - guerre.debut < jours:
            continue
        par_id = index_des_maisons(monde) if par_id is None else par_id
        if monde.ticks_ecoules - derniere_avancee(monde, par_id, guerre) >= jours:
            treve = _poser_la_treve(monde, guerre, regles.epuisement_treve_annees, REGLE_EPUISEMENT)
            _finir(monde, guerre, EPUISEMENT, treve=treve)


def avancer(monde, regles=None) -> None:
    """Un jour de paix : les propositions sans réponse deviennent caduques, les conquêtes et les guerres
    épuisées finissent. Sans guerre ni proposition, rien n'est lu ni écrit."""
    if not getattr(monde, "guerres", None) and not getattr(monde, "propositions", None):
        return
    regles = charger_regles() if regles is None else regles
    attente = _ticks(regles.proposition_jours)
    if any(p.etat == EN_ATTENTE and monde.ticks_ecoules - p.tick >= attente for p in monde.propositions):
        monde.propositions = [
            replace(p, etat=CADUQUE) if p.etat == EN_ATTENTE and monde.ticks_ecoules - p.tick >= attente else p
            for p in monde.propositions]
    _finir_les_conquetes(monde)
    _eteindre_les_guerres(monde, regles)


# --- Ce que pèse une paix ---------------------------------------------------------

def _raison(regle, texte, valeur, points) -> dict:
    return {"regle": regle, "texte": texte, "valeur": valeur, "points": points}


def _capitale_en_peril(monde, par_id, camp, maison, autre) -> bool:
    """La capitale de la maison est assiégée par l'autre camp, ou son bourg lui obéit quand la maison y siège."""
    fiche = par_id[maison]
    cellule = monde.cells.get(fiche.cell_id)
    if cellule is None:
        return False
    siege = monde.sieges.get(fiche.cell_id)
    if siege is not None and camp(siege.assiegeant) == autre:
        return True
    if fiche.rang != 0:
        return False
    maitre = _guerre._bourg(cellule).maitre
    return maitre is not None and camp(maitre) == autre


def _raisons_de_la_guerre(monde, par_id, guerre, maison, autre, regles, reserve_kg) -> tuple:
    """`(raisons, places prises)` : ce qui pèse quels que soient les termes (la guerre, son immobilité, les
    forces, le grenier, les places passées d'un camp à l'autre, la capitale en péril et les batailles livrées en
    rase campagne), et les cellules que `maison` a prises."""
    from sim.province_servie import ecrire_masse
    ecrire = _guerre.ecrire_nombre
    camp = _camps(monde, par_id, guerre)
    ouverte = (monde.ticks_ecoules - guerre.debut) * _constantes.TICK_DURATION_DAYS
    immobile = (monde.ticks_ecoules - _derniere_prise(monde, guerre, camp)) * _constantes.TICK_DURATION_DAYS
    regles_de_guerre = _guerre.charger_regles()
    miens, siens = (sum(_guerre.hommes_du_pays_maximum(monde, m, regles_de_guerre, par_id) for m in cote)
                    for cote in sorted(camps(guerre), key=lambda cote: maison not in cote))
    ecart = (siens - miens) / (siens + miens) if siens + miens else 0.0
    grenier = _grenier(monde, maison)
    manque = max(0.0, 1.0 - grenier / reserve_kg) if reserve_kg > 0 else 0.0
    raisons = [
        _raison("guerre_en_cours", "La guerre est ouverte : y renoncer coûte.", ouverte, regles.guerre_en_cours),
        _raison("sans_avancer", f"Aucune place neuve prise depuis {ecrire(immobile)} jour{'s' if immobile > 1 else ''}.", immobile,
                regles.sans_avancer_par_an * immobile / _constantes.CALENDAR_DAYS_PER_YEAR),
        _raison("hommes", f"Sous les armes, ce camp peut tenir {ecrire(miens)} hommes, l'adversaire "
                          f"{ecrire(siens)} hommes.", {"miens": miens, "siens": siens}, regles.hommes * ecart),
        _raison("grenier", f"Au grenier {ecrire_masse(grenier)}, pour une réserve voulue de {ecrire_masse(reserve_kg)}.",
                {"grenier_kg": grenier, "reserve_voulue_kg": reserve_kg}, regles.grenier * manque),
    ]
    passees = list(_prises_de_la_guerre(monde, guerre, camp))
    for regle, texte, perdant, preneur, poids in (
            ("places_perdues", "Des places perdues dans cette guerre pressent de traiter.", maison, autre,
             regles.place_perdue),
            ("places_prises", "Des places prises dans cette guerre contentent.", autre, maison, regles.place_prise)):
        cellules = {prise["cell_id"] for prise, de, a in passees
                    if (de, a) == (perdant, preneur)
                    and camp(_guerre._bourg(monde.cells[prise["cell_id"]]).maitre) == preneur}
        if cellules:
            raisons.append(_raison(regle, texte, len(cellules), poids * min(len(cellules), regles.places_maximum)))
    if _capitale_en_peril(monde, par_id, camp, maison, autre):
        raisons.append(_raison("capitale_perdue", "La capitale, assiégée ou aux mains de l'ennemi, presse de traiter.",
                               1, regles.capitale))
    # Un assaut qui prend une place y pèse déjà par la place prise : seule la rase campagne compte ici.
    livrees = [livree for livree in _batailles_de_la_guerre(monde, guerre, camp) if livree[0].assaut is None]
    for regle, texte, compte, poids in (
            ("batailles_perdues", "Des batailles perdues dans cette guerre pressent de traiter.",
             sum(perd == maison for _b, _gagne, perd in livrees), regles.bataille_perdue),
            ("batailles_gagnees", "Des batailles gagnées dans cette guerre contentent.",
             sum(gagne == maison for _b, gagne, _perd in livrees), regles.bataille_gagnee)):
        if compte:
            raisons.append(_raison(regle, texte, compte, poids * min(compte, regles.batailles_maximum)))
    return tuple(raisons), frozenset(cellules)


def lire_la_balance(monde, guerre, maison, regles=None) -> Balance:
    """Tout ce que la pesée de `maison`, agresseur ou défenseur de `guerre`, lit sur le monde : on y pèse
    ensuite autant de termes qu'on veut sans le relire."""
    from sim.ia import _reserve_voulue
    from sim.intentions import _lieux_de_la_maison
    regles = charger_regles() if regles is None else regles
    par_id = index_des_maisons(monde)
    autre = guerre.defenseur if maison == guerre.agresseur else guerre.agresseur
    lieux = (_lieux_de_la_maison(monde, maison) if maison in getattr(monde.routes_des_lieux, "noms", ())
             else [])
    reserve_kg = _reserve_voulue(monde, lieux)["reserve_voulue_kg"]
    terres = {pays: {cid: habitants for cid, (_rangs, habitants) in siennes.items()}
              for pays, siennes in terres_des_pays(monde, par_id, (maison, autre)).items()}
    raisons, prises = _raisons_de_la_guerre(monde, par_id, guerre, maison, autre, regles, reserve_kg)
    cause = guerre.raison if maison == guerre.agresseur else None
    return Balance(maison, autre, regles, raisons, sum(terres[maison].values()), reserve_kg, terres, prises, cause)


def _raisons_des_termes(balance, termes) -> list:
    """Ce que les termes, vus de la maison de la balance, ajoutent ou retirent."""
    from sim.province_servie import ecrire_masse
    regles, ecrire = balance.regles, _guerre.ecrire_nombre
    raisons = []
    for regle, verbe, cedant, part, signe in (
            ("terres_recues", "reçues", balance.autre, termes.recoit, 1),
            ("terres_cedees", "cédées", balance.maison, termes.donne, -1)):
        habitants = sum(balance.terres[cedant].get(cid, 0) for cid in part.terres)
        poids = regles.terre * len(part.terres)
        if balance.habitants_du_pays:
            poids += regles.part_du_pays * habitants / balance.habitants_du_pays
        raisons.append(_raison(regle, f"Des terres {verbe}, où vivent {ecrire(habitants)} habitants.",
                               {"terres": len(part.terres), "habitants": habitants}, signe * poids))
    # Une place rendue ne contente plus : le poids qu'elle avait parmi les places prises s'en va.
    tenues = len(balance.places_prises)
    gardees = tenues - len(balance.places_prises.intersection(termes.donne.terres))
    raisons.append(_raison("places_rendues", "Des places prises dans cette guerre seraient rendues.", tenues - gardees,
                           regles.place_prise * (min(gardees, regles.places_maximum) - min(tenues, regles.places_maximum))))
    for regle, verbe, part, signe in (("grain_recu", "reçus", termes.recoit, 1),
                                      ("grain_verse", "versés", termes.donne, -1)):
        kg, poids = part.grain_kg, 0.0
        if kg > 0:
            # Sans réserve voulue, tout grain la dépasse : il pèse son maximum.
            poids = (min(regles.grain * kg / balance.reserve_kg, regles.grain_maximum)
                     if balance.reserve_kg > 0 else regles.grain_maximum)
        raisons.append(_raison(regle, f"{ecrire_masse(kg)} de grain {verbe}.", kg, signe * poids))
    for regle, texte, part, signe in (("hommage_recu", "Un hommage reçu.", termes.recoit, 1),
                                      ("hommage_rendu", "Un hommage à prêter.", termes.donne, -1)):
        raisons.append(_raison(regle, texte, part.hommage, signe * regles.hommage if part.hommage else 0.0))
    cause = balance.cause
    if cause is not None and (cause.cell_id in termes.recoit.terres or termes.recoit.hommage):
        raisons.append(_raison("cause_obtenue", "Ce pour quoi la guerre fut déclarée serait obtenu.", 1, regles.cause))
    return [r for r in raisons if r["points"]]


def peser_les_termes(balance, termes) -> dict:
    raisons = [*(dict(r) for r in balance.raisons), *_raisons_des_termes(balance, termes)]
    total = math.fsum(r["points"] for r in raisons)
    return {"accepte": total >= 0, "total": total, "raisons": raisons}


def peser(monde, guerre, maison, termes, regles=None) -> dict:
    """`{accepte, total, raisons}` : ce que pèsent ces termes, vus de `maison`, pour elle."""
    return peser_les_termes(lire_la_balance(monde, guerre, maison, regles), termes)


# --- Ce que le service donne ------------------------------------------------------

def devis_de_la_paix(monde, maison, cible, brute=None) -> dict:
    """La paix que `maison` proposerait à `cible` aujourd'hui : son refus au dépôt, ce qu'elle pèse pour
    chacun, les terres que chacun peut céder et son grain. Rien n'est écrit au monde.

    Sans termes, une paix blanche avec la trêve la plus courte.
    """
    from sim import intentions
    for identifiant in (maison, cible):
        if _guerre._maison(monde, identifiant) is None:
            raise GuerreInvalide(f"maison inconnue : {identifiant!r}")
    regles = charger_regles()
    if brute is None:
        brute = Termes(Part(), Part(), regles.treve_annees_minimum).en_document()
    refus, guerre, _lus = verifier_proposition(monde, maison, cible, brute, au_depot(monde, maison),
                                               intentions.propositions_en_attente(monde))
    termes = lire_termes(brute)[1]
    par_id = index_des_maisons(monde)
    terres = terres_des_pays(monde, par_id, (maison, cible))
    cedables = {role: [{"cell_id": cid, "rangs": list(rangs), "habitants": habitants}
                       for cid, (rangs, habitants) in terres[pays].items() if cid != par_id[pays].cell_id]
                for role, pays in (("maison", maison), ("cible", cible))}
    avis = le_mien = None
    if refus is None:
        avis, le_mien = (
            pesee | {"raisons": [r | {"nom": regles.noms[r["regle"]]} for r in pesee["raisons"]]}
            for pesee in (peser(monde, guerre, cible, termes.inverses()), peser(monde, guerre, maison, termes)))
    return {"tick": monde.ticks_ecoules, "date": _constantes.date_de_tick(monde.ticks_ecoules), "maison": maison,
            "cible": cible, "guerre": None if guerre is None else guerre.en_document(),
            "termes": None if termes is None else termes.en_document(), "refus": refus, "avis": avis,
            "le_mien": le_mien, "terres_cedables": cedables,
            "treve_permise": {"minimum": regles.treve_annees_minimum, "maximum": regles.treve_annees_maximum},
            "grain_libre_kg": {"maison": intentions.grain_libre_de(monde, maison),
                               "cible": intentions.grain_libre_de(monde, cible)}}
