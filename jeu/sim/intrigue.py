"""Les intrigues : ce qu'un pays mène en secret à la cour d'un autre, ce qu'il y gagne, et ce qu'il paie quand on le découvre.

Un pays n'en mène qu'une à la fois. Elle a une sorte, une cible et un objet : une terre, un allié, un vassal, un homme du sang.
Le meilleur diplomate de son prince et de son chancelier la conduit ; le même, en face, garde sa cour. Le jour où elle
commence, `devis` fixe ses jours, ses florins et son risque : le joueur les lit avant de cliquer, et rien ne les change ensuite.
Chaque mois elle paie ses gens, puis un tirage dit si on la découvre ; un mois impayé la retarde d'autant.

Ce qu'elle fait passe par ce que le monde sait déjà : une revendication (`sim/raisons.py`), un souvenir (`sim/diplomatie.py`), une
succession contestée (`sim/heritage.py`). Découverte, elle finit sans effet, et sa victime en garde une raison de guerre ; elle
dit ce qu'elle en fait par une intention, que le joueur et l'IA (`sim/intrigue_ia.py`) déposent par le même chemin.

Les chiffres et les noms vivent dans `data/intrigue.toml` (niveau 2). Ce que ce module prend au reste du moteur s'importe dans
ses fonctions.
"""
from dataclasses import dataclass, field, replace
import functools
import math
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim import famille as _famille
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField
from sim.ordres import mot, nombre, table
from sim.vassalite import _ticks

_CHEMIN = Path(__file__).parents[1] / "data" / "intrigue.toml"
SOURCE = "intrigue"  # la source des revendications qu'une intrigue donne
HOMME, DROIT, BROUILLE, MECONTENT, PRETENDANT = "homme", "droit", "brouille", "mecontent", "pretendant"
SORTES = (HOMME, DROIT, BROUILLE, MECONTENT, PRETENDANT)
# Ce que la victime fait d'une intrigue découverte.
DENONCER, REPARATION, RETOURNER = "denoncer", "reparation", "retourner"
REPONSES = (DENONCER, REPARATION, RETOURNER)
# Comment une intrigue a fini, et comment un homme à demeure est parti.
REUSSIE, DECOUVERTE, SANS_OBJET, ABANDONNEE, IMPAYE, RAPPELE = "reussie", "decouverte", "sans_objet", "abandonnee", "impaye", "rappele"
_CHANCELIER, _DOMAINE = "chancelier", "diplomatie"

_REGLES = ("talent_ordinaire", "duree_par_talent", "risque_par_talent", "risque_au_moins", "risque_au_plus", "homme_duree",
           "homme_risque", "mois_d_avance", "faits_gardes_jours")
_HOMME = ("florins", "risque", "au_plus")
_DECOUVERTE = ("renom", "offense_annees", "jours_pour_repondre", "denoncee_renom", "reparation_mois", "reparation_part_du_tresor",
               "reparation_forces", "retourne_sceau", "retourne_annees")
_CHAMPS = ("nom", "dit", "icone", "jours", "sceau", "florins", "risque", "un_homme")
_IA = ("annees_entre", "sceau_garde", "risque_au_plus", "opinion_au_plus", "opinion_pour_un_homme", "annees_apres_une_decouverte")


class IntrigueInvalide(ValueError):
    """Une donnée des intrigues que le monde refuse, avec le champ qu'elle nomme."""


# --- Les données ---------------------------------------------------------------------

@dataclass(frozen=True)
class Sorte:
    """Une sorte d'intrigue des données. `annees` : combien de temps vaut le droit qu'elle donne, pour celle qui en donne un."""

    identifiant: str
    nom: str
    dit: str
    icone: str
    jours: int
    sceau: float
    florins: float
    risque: float
    un_homme: bool
    annees: float | None = None


def _nombres(brute, ou, champs, extra=()) -> dict:
    lus = table(brute, ou, champs, extra)
    for champ in champs:
        nombre(lus[champ], f"{ou}.{champ}")
    return lus


def _lire_une_sorte(identifiant, brute) -> Sorte:
    ou = f"sortes.{identifiant}"
    table(brute, ou, (*_CHAMPS, *(("annees",) if identifiant == DROIT else ())))
    for champ in ("jours", "sceau", "florins", "risque"):
        if nombre(brute[champ], f"{ou}.{champ}") <= 0:
            raise IntrigueInvalide(f"{ou}.{champ} : plus que zéro attendu")
    if brute["risque"] >= 1 or not isinstance(brute["un_homme"], bool):
        raise IntrigueInvalide(f"{ou} : un risque de moins de 1 et `un_homme`, vrai ou faux, attendus")
    if _ticks(brute["jours"]) % _constantes.FENETRE_FLUX_TICKS:
        raise IntrigueInvalide(f"{ou}.jours : des mois entiers attendus")
    return Sorte(identifiant, *(mot(brute[champ], f"{ou}.{champ}") for champ in ("nom", "dit", "icone")),
                 *(brute[champ] for champ in _CHAMPS[len(("nom", "dit", "icone")):]), brute.get("annees"))


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : champs exacts, nombres finis, chaque sorte que le code connaît, dans son ordre."""
    table(document, "intrigue", ("regles", "homme", "decouverte", "sortes", "ia"))
    regles, homme = _nombres(document["regles"], "regles", _REGLES), _nombres(document["homme"], "homme", _HOMME)
    decouverte = _nombres(document["decouverte"], "decouverte", _DECOUVERTE)
    if not 0 < regles["risque_au_moins"] <= 1 <= regles["risque_au_plus"]:
        raise IntrigueInvalide("regles : risque_au_moins ≤ 1 ≤ risque_au_plus attendus")
    if tuple(document["sortes"]) != SORTES:
        raise IntrigueInvalide(f"sortes : {', '.join(SORTES)} attendues, dans cet ordre")
    traits = _famille.regles_de_la_famille()["traits"]
    ia = _nombres(document["ia"], "ia", _IA, ("caracteres", "jamais", "retourne"))
    for champ in ("caracteres", "jamais", "retourne"):
        inconnus = set(ia[champ]) - set(traits)
        if inconnus:
            raise IntrigueInvalide(f"ia.{champ} : traits inconnus de data/famille.toml : {', '.join(sorted(inconnus))}")
    return SimpleNamespace(regles=regles, homme=homme, decouverte=decouverte, ia=ia,
                           sortes={i: _lire_une_sorte(i, brute) for i, brute in document["sortes"].items()})


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    return lire_regles(lire_toml(_CHEMIN))


# --- Ce que le monde garde -------------------------------------------------------------

def _document(objet) -> dict:
    return {cle: valeur for cle, valeur in vars(objet).items() if valeur is not None}


@dataclass(frozen=True)
class Affaire(_NoBadSpatialField):
    """Une intrigue en cours. `fin` : le tick où elle aboutit ; `florins` : ce qu'elle paie par mois ; `risque` : la chance,
    chaque mois, qu'on la découvre ; son objet : `cell_id`, la terre voulue, ou `sujet`, une maison ou une personne."""

    sorte: str
    cible: str
    debut: int
    fin: int
    florins: float
    risque: float
    cell_id: int | None = None
    sujet: str | None = None


@dataclass(frozen=True)
class Homme(_NoBadSpatialField):
    """Un homme à demeure dans une cour. `fin` : le tick où il cesse d'écrire, pour un agent retourné, que nul ne paie et
    que nul ne cherche ; None pour un homme à soi."""

    depuis: int
    florins: float
    risque: float
    fin: int | None = None


@dataclass(frozen=True)
class Decouverte(_NoBadSpatialField):
    """Une intrigue surprise à la cour de `victime`. `reponse` : ce que celle-ci en a fait, et `repondue` quand ; None tant
    qu'elle ne l'a pas dit."""

    tick: int
    victime: str
    coupable: str
    sorte: str
    cell_id: int | None = None
    sujet: str | None = None
    reponse: str | None = None
    repondue: int | None = None


@dataclass
class Intrigues:
    """`affaires` : maison → son `Affaire` ; `hommes` : maison → {pays: son `Homme`} ; `decouvertes` : les `Decouverte` ;
    `dernieres` : maison → le tick où elle a commencé la dernière, hors les hommes qu'elle place ; `faits` : comment elles ont
    fini, pour les nouvelles."""

    affaires: dict = field(default_factory=dict)
    hommes: dict = field(default_factory=dict)
    decouvertes: list = field(default_factory=list)
    dernieres: dict = field(default_factory=dict)
    faits: list = field(default_factory=list)

    def en_document(self) -> dict:
        document = {"affaires": {m: _document(a) for m, a in sorted(self.affaires.items())},
                    "hommes": {m: {pays: _document(h) for pays, h in sorted(siens.items())} for m, siens in sorted(self.hommes.items())},
                    "decouvertes": [_document(d) for d in self.decouvertes], "dernieres": dict(sorted(self.dernieres.items())),
                    "faits": [dict(fait) for fait in self.faits]}
        return {cle: valeur for cle, valeur in document.items() if valeur}


def installer(monde) -> None:
    monde.intrigues = Intrigues()


def intrigues_de(monde) -> Intrigues | None:
    """None dans un monde construit à la main, où nul n'intrigue."""
    return getattr(monde, "intrigues", None)


def affaire_de(monde, maison) -> Affaire | None:
    etat = intrigues_de(monde)
    return None if etat is None else etat.affaires.get(maison)


def hommes_de(monde, maison) -> dict:
    """pays → l'homme que la maison a dans sa cour."""
    etat = intrigues_de(monde)
    return {} if etat is None else etat.hommes.get(maison, {})


def decouverte_a_trancher(monde, maison, coupable=None) -> Decouverte | None:
    """La plus ancienne intrigue découverte dont la maison n'a encore rien dit ; `coupable` : de ce pays-là."""
    etat = intrigues_de(monde)
    return next((d for d in (() if etat is None else etat.decouvertes)
                 if d.victime == maison and d.reponse is None and coupable in (None, d.coupable)), None)


def florins_du_mois(monde, maison) -> float:
    """Ce que son intrigue et ses hommes à demeure lui coûtent par mois."""
    affaire = affaire_de(monde, maison)
    return (0 if affaire is None else affaire.florins) + sum(homme.florins for homme in hommes_de(monde, maison).values())


def droits_de(monde, maison) -> list:
    """Les revendications de la maison qui nomment une terre et qu'une intrigue lui a données."""
    return [r for r in monde.revendications if r.maison == maison and _est_un_droit(r)]


def _est_un_droit(revendication) -> bool:
    return revendication.raison.source == SOURCE and revendication.raison.cell_id is not None


def est_une_offense(revendication) -> bool:
    """Vrai pour la raison de guerre que donne une intrigue découverte : elle ne réclame aucune terre."""
    from sim.raisons import REGLE_OFFENSE
    return revendication.raison.regle == REGLE_OFFENSE


# --- Le devis : ce que coûte et risque une intrigue avant de la commencer ------------------------------

@dataclass(frozen=True)
class Devis:
    """`jours` et `risque` : combien elle dure, et la chance d'être découvert avant la fin ; `florins` et `par_mois` : ce que
    chaque mois coûte et risque ; `meneur` et `garde` : le talent de qui la mène et de qui garde la cour."""

    jours: int
    sceau: float
    florins: float
    par_mois: float
    risque: float
    meneur: int
    garde: int


def qui_mene(monde, maison, sans=()) -> tuple:
    """`(la personne, son talent)` : le meilleur diplomate de qui gouverne et de son chancelier ; `(None, l'ordinaire)` pour
    un pays dont le monde ne connaît personne. `sans` : ceux dont on ne veut pas."""
    from sim import conseil
    from sim.famille_vie import regles_des_jauges
    regles_jauges, tick = regles_des_jauges(), monde.ticks_ecoules
    lus = [p for p in (_famille.gouvernant(monde, maison), conseil.titulaires(monde, maison).get(_CHANCELIER))
           if p is not None and p.id not in sans]
    if not lus:
        return None, charger_regles().regles["talent_ordinaire"]
    talents = [(_famille.competences(p, tick, regles_jauges)[_DOMAINE], p) for p in lus]
    talent, personne = max(talents, key=lambda t: t[0])
    return personne, talent


def risque_du_mois(base, meneur, garde, un_homme) -> float:
    """La chance qu'une intrigue soit découverte dans le mois : celle des données, selon les deux talents et l'homme en place."""
    regles = charger_regles().regles
    facteur = 1 + regles["risque_par_talent"] * (garde - meneur)
    return base * min(regles["risque_au_plus"], max(regles["risque_au_moins"], facteur)) * (regles["homme_risque"] if un_homme else 1)


def risque_en(par_mois, mois) -> float:
    """La chance d'être découvert au moins une fois en tant de mois."""
    return 1 - (1 - par_mois) ** mois


def devis(lecture, maison, sorte, cible) -> Devis:
    """Ce que cette intrigue coûterait et risquerait si elle commençait aujourd'hui."""
    from sim import gages
    monde, regles, voulue = lecture.monde, charger_regles().regles, charger_regles().sortes[sorte]
    meneur, garde = (qui_mene(monde, m)[1] for m in (maison, cible))
    en_place = cible in hommes_de(monde, maison)
    fenetre = _constantes.FENETRE_FLUX_TICKS
    duree = (1 - regles["duree_par_talent"] * (meneur - regles["talent_ordinaire"])) * (regles["homme_duree"] if en_place else 1)
    mois = max(1, round(_ticks(voulue.jours) * duree / fenetre))
    par_mois = risque_du_mois(voulue.risque, meneur, garde, en_place)
    return Devis(mois * fenetre * _constantes.TICK_DURATION_DAYS, voulue.sceau, math.ceil(voulue.florins * gages.recettes_du_mois(monde, maison)),
                 par_mois, risque_en(par_mois, mois), meneur, garde)


# --- Les objets d'une intrigue ------------------------------------------------------------------------

def terres_a_reclamer(lecture, maison, cible) -> list:
    """Les cellules où `cible` tient un lieu, que le pays touche ou partage, et où il n'a pas encore de droit ; les plus
    peuplées d'abord."""
    monde = lecture.monde
    deja = {r.raison.cell_id for r in monde.revendications if r.maison == maison}
    return sorted((cid for cid in lecture.cellules(cible) if cid not in deja and maison in lecture.voisins(cid)),
                  key=lambda cid: (-monde.cells[cid].population, cid))


def allies_a_brouiller(lecture, maison, cible) -> list:
    """Les alliés de `cible`, sauf celui qui intrigue ; le plus fort d'abord."""
    return sorted(lecture.allies(cible) - {maison}, key=lambda m: (-lecture.hommes(m), m))


def vassaux_a_soutenir(lecture, _maison, cible) -> list:
    """Les vassaux de `cible` qui ne se sont pas encore révoltés, du plus mécontent au plus content."""
    from sim.vassalite import vassal_de
    return sorted((v for v in lecture.vassaux(cible) if vassal_de(lecture.monde, v).revolte is None), key=lambda v: (lecture.humeur(v), v))


def pretendants_a_soutenir(lecture, _maison, cible) -> list:
    """Les hommes du sang, majeurs et dans l'ordre où ils succéderaient, qui pourraient réclamer la place du chef : ni lui, ni
    ses fils, ni un homme loyal. Vide quand la succession est déjà contestée."""
    from sim import famille_vie, heritage, succession
    monde, famille = lecture.monde, _famille.famille_de(lecture.monde)
    if famille is None or _famille.chef_de(monde, cible) is None or cible in famille.contestations:
        return []
    majorite, regles = _famille.regles_de_la_famille()["ages"]["majorite"], heritage.regles()
    ordre = succession.ordre(monde, cible, famille_vie.regles_des_jauges()) if regles else []
    lus = ((famille.personnes[i], titre) for i, titre in ordre)
    return [p.id for p, titre in lus if titre not in _DIRECTS and p.sexe == _famille.HOMME and _LOYAL not in p.traits
            and _famille.age(p, monde.ticks_ecoules) >= majorite and not _famille.prisonnier(monde, p.id)]


_DIRECTS, _LOYAL = ("fils", "petit_enfant"), "loyal"
# sorte → ce qui liste les objets qu'elle peut avoir
OBJETS = {DROIT: terres_a_reclamer, BROUILLE: allies_a_brouiller, MECONTENT: vassaux_a_soutenir, PRETENDANT: pretendants_a_soutenir}
_REFUS_DE_L_OBJET = {
    DROIT: "cette terre ne touche pas la vôtre, ou vous y avez déjà un droit", BROUILLE: "ces deux pays ne sont pas alliés",
    MECONTENT: "ce seigneur n'est pas de ses vassaux, ou s'est déjà révolté",
    PRETENDANT: "cette personne ne peut pas réclamer la place du chef"}


def objet_de(affaire):
    """Ce que vise cette intrigue : une cellule, une maison ou une personne ; None pour un homme à placer."""
    return affaire.cell_id if affaire.sorte == DROIT else affaire.sujet


# --- Ce qui l'empêche -----------------------------------------------------------------------------------

def _siege(lecture, cible) -> tuple | None:
    """Là où une intrigue dépense ses florins : au siège de sa cible."""
    from sim.monnaie import _lieu_de_depense
    return _lieu_de_depense(lecture.monde, lecture.par_id[cible])


def refus_d_une_cible(lecture, maison, cible) -> str | None:
    """Pourquoi la maison n'intrigue pas contre ce pays, quelle que soit la sorte, ou None."""
    from sim import diplomatie, monnaie, negoce
    if intrigues_de(lecture.monde) is None or monnaie.monnaie_de(lecture.monde) is None:
        return "ce monde n'a pas d'intrigues"
    refus = negoce.refus_de_prince(lecture, maison) or diplomatie.refus_de_traiter(lecture, maison, cible)
    if refus is not None:
        return refus
    if lecture.lies(maison, cible):
        return "l'hommage vous lie à ce pays"
    return "ce pays n'a pas de cour sur la carte" if _siege(lecture, cible) is None else None


def refus_d_un_objet(lecture, maison, sorte, cible, objet) -> str | None:
    """Pourquoi la maison ne mène pas cette intrigue-là, quoi qu'elle ait de Sceau et de florins, ou None."""
    monde, regles = lecture.monde, charger_regles()
    empeche = refus_d_une_cible(lecture, maison, cible)
    if empeche is not None:
        return empeche
    if affaire_de(monde, maison) is not None:
        return "vous menez déjà une intrigue"
    siens = hommes_de(monde, maison)
    if sorte == HOMME:
        if cible in siens:
            return "vous avez déjà un homme à cette cour"
        if len(siens) >= regles.homme["au_plus"]:
            return "vos hommes sont déjà partout où vous pouvez les payer"
    elif objet not in OBJETS[sorte](lecture, maison, cible):
        return _REFUS_DE_L_OBJET[sorte]
    return "il vous faut d'abord un homme à cette cour" if regles.sortes[sorte].un_homme and cible not in siens else None


def refus(lecture, maison, sorte, cible, objet, sceau, pieces) -> str | None:
    """Pourquoi cette intrigue ne peut pas commencer, ou None. `sceau` et `pieces` : ce que la maison a de libre."""
    from sim import jauges, monnaie
    empeche = refus_d_un_objet(lecture, maison, sorte, cible, objet)
    if empeche is not None:
        return empeche
    lu = devis(lecture, maison, sorte, cible)
    if sceau < lu.sceau:
        return jauges.refus_faute_de_points(lecture._regles_des_jauges, "sceau", lu.sceau, sceau)
    avance = lu.florins * charger_regles().regles["mois_d_avance"]
    return monnaie.refus_faute_de_pieces(avance, pieces) if pieces < avance else None


# --- Mener une intrigue ----------------------------------------------------------------------------------

def commencer(monde, maison, sorte, cible, objet) -> None:
    """Elle commence ce jour, au devis du jour ; celle qui n'a plus d'objet ne commence pas."""
    from sim import diplomatie, jauges
    lecture, etat = diplomatie.Lecture(monde), intrigues_de(monde)
    if refus_d_un_objet(lecture, maison, sorte, cible, objet) is not None:
        return
    lu, tick = devis(lecture, maison, sorte, cible), monde.ticks_ecoules
    jauges.depenser(monde, maison, {"sceau": lu.sceau}, jauges.charger_regles())
    vise = {} if objet is None else {"cell_id": objet} if sorte == DROIT else {"sujet": objet}
    etat.affaires = {**etat.affaires, maison: Affaire(sorte, cible, tick, tick + _ticks(lu.jours), lu.florins, lu.par_mois, **vise)}
    if sorte != HOMME:
        etat.dernieres = {**etat.dernieres, maison: tick}


def _noter(monde, maison, affaire, issue) -> None:
    etat = intrigues_de(monde)
    fait = {"tick": monde.ticks_ecoules, "maison": maison, "cible": affaire.cible, "sorte": affaire.sorte, "issue": issue,
            "cell_id": affaire.cell_id, "sujet": affaire.sujet}
    etat.faits = [*etat.faits, {cle: valeur for cle, valeur in fait.items() if valeur is not None}]


def _clore(monde, maison, issue) -> None:
    """L'intrigue de la maison finit ainsi."""
    etat = intrigues_de(monde)
    affaire = etat.affaires[maison]
    etat.affaires = {m: a for m, a in etat.affaires.items() if m != maison}
    _noter(monde, maison, affaire, issue)


def abandonner(monde, maison) -> None:
    if affaire_de(monde, maison) is not None:
        _clore(monde, maison, ABANDONNEE)


def _changer_les_hommes(monde, maison, siens) -> None:
    etat = intrigues_de(monde)
    etat.hommes = {m: h for m, h in {**etat.hommes, maison: siens}.items() if h}


def _retirer_un_homme(monde, maison, cible, issue=None) -> None:
    """Il quitte cette cour ; `issue` : ce qu'on en dira, None quand l'intrigue où il est pris le dit déjà."""
    siens = hommes_de(monde, maison)
    if cible in siens:
        _changer_les_hommes(monde, maison, {pays: h for pays, h in siens.items() if pays != cible})
        if issue is not None:
            _noter(monde, maison, Affaire(HOMME, cible, siens[cible].depuis, monde.ticks_ecoules, 0, 0), issue)


def rappeler(monde, maison, cible) -> None:
    _retirer_un_homme(monde, maison, cible, RAPPELE)


# --- Ce qu'une intrigue réussie change ------------------------------------------------------------------

def _annee(monde) -> int:
    return _constantes.date_de_tick(monde.ticks_ecoules)["annee"]


def _placer_un_homme(monde, maison, affaire) -> None:
    from sim import gages
    regles = charger_regles().homme
    risque = risque_du_mois(regles["risque"], *(qui_mene(monde, m)[1] for m in (maison, affaire.cible)), False)
    homme = Homme(monde.ticks_ecoules, math.ceil(regles["florins"] * gages.recettes_du_mois(monde, maison)), risque)
    _changer_les_hommes(monde, maison, {**hommes_de(monde, maison), affaire.cible: homme})


def _ajouter_une_revendication(monde, maison, cible, regle, texte, nom, cell_id=None) -> None:
    from sim.raisons import Raison, Revendication
    monde.revendications = (*monde.revendications, Revendication(maison, cible, Raison(regle, texte, nom, _annee(monde), SOURCE, cell_id)))


def _forger_un_droit(monde, maison, affaire) -> None:
    from sim.raisons import REGLE_REVENDICATION
    _ajouter_une_revendication(monde, maison, affaire.cible, REGLE_REVENDICATION, "Une charte retrouvée donne cette terre à l'un des deux pays.",
                               "Droit retrouvé", affaire.cell_id)


def _brouiller(monde, _maison, affaire) -> None:
    from sim import diplomatie
    diplomatie._retenir(monde, [(affaire.cible, affaire.sujet, diplomatie.BROUILLE), (affaire.sujet, affaire.cible, diplomatie.BROUILLE)])


def _soulever(monde, maison, affaire) -> None:
    from sim import diplomatie
    diplomatie._retenir(monde, [(affaire.sujet, affaire.cible, diplomatie.APPUI_ETRANGER), (affaire.sujet, maison, diplomatie.FAVEUR)])


def _pousser(monde, maison, affaire) -> None:
    """Le prétendant réclame la place : la succession de sa maison est contestée, et `appui` dit chez qui il irait."""
    famille = _famille.famille_de(monde)
    famille.contestations[affaire.cible] = {"pretendant": affaire.sujet, "depuis": monde.ticks_ecoules, "appui": maison}


_EFFETS = {HOMME: _placer_un_homme, DROIT: _forger_un_droit, BROUILLE: _brouiller, MECONTENT: _soulever, PRETENDANT: _pousser}


# --- La découverte ---------------------------------------------------------------------------------------

def _decouvrir(monde, maison, affaire) -> None:
    """L'intrigue finit sans effet. Un homme pris n'est qu'un espion : on s'en souvient. Le reste offense un pays : son auteur
    y perd du Renom, l'homme qu'il avait là, et donne à sa victime une raison de guerre."""
    from sim import diplomatie
    from sim.raisons import REGLE_OFFENSE
    if affaire.sorte == HOMME:
        diplomatie._retenir(monde, [(affaire.cible, maison, diplomatie.AGENT_SURPRIS)])
        return
    etat, regles = intrigues_de(monde), charger_regles().decouverte
    _retirer_un_homme(monde, maison, affaire.cible)
    diplomatie._retenir(monde, [(affaire.cible, maison, diplomatie.INTRIGUE_DECOUVERTE)])
    diplomatie._perdre_du_renom(monde, maison, regles["renom"])
    _effacer_l_offense(monde, affaire.cible, maison)
    _ajouter_une_revendication(monde, affaire.cible, maison, REGLE_OFFENSE, "Un agent de l'un des deux pays a été surpris à la cour de l'autre.",
                               "Intrigue découverte")
    etat.decouvertes = [*etat.decouvertes, Decouverte(monde.ticks_ecoules, affaire.cible, maison, affaire.sorte, affaire.cell_id, affaire.sujet)]


def _offenses_entre(monde, victime, coupable) -> list:
    return [r for r in monde.revendications if est_une_offense(r) and (r.maison, r.cible) == (victime, coupable)]


def _effacer_l_offense(monde, victime, coupable) -> None:
    anciennes = _offenses_entre(monde, victime, coupable)
    if anciennes:
        monde.revendications = tuple(r for r in monde.revendications if r not in anciennes)


def florins_d_une_reparation(monde, coupable) -> int:
    """Ce que l'auteur d'une intrigue paierait pour qu'on l'oublie."""
    from sim import gages, monnaie
    regles = charger_regles().decouverte
    return math.floor(min(regles["reparation_mois"] * gages.recettes_du_mois(monde, coupable),
                          regles["reparation_part_du_tresor"] * max(0.0, monnaie.tresor_de(monde, coupable))))


def refus_d_une_reponse(lecture, decouverte, reponse, sceau) -> str | None:
    """Pourquoi la victime ne peut pas répondre ainsi, ou None. `sceau` : ses points libres."""
    from sim import jauges
    regles, victime, coupable = charger_regles().decouverte, decouverte.victime, decouverte.coupable
    if reponse == DENONCER:
        return None
    if coupable not in lecture.pays:
        return "ce pays ne tient plus aucun lieu"
    if reponse == RETOURNER:
        if coupable in hommes_de(lecture.monde, victime):
            return "vous avez déjà un homme à cette cour"
        voulus = regles["retourne_sceau"]
        return jauges.refus_faute_de_points(lecture._regles_des_jauges, "sceau", voulus, sceau) if sceau < voulus else None
    if coupable in lecture.ennemis(victime):
        return "vos pays sont en guerre"
    miens = lecture.hommes(victime) + sum(map(lecture.hommes, lecture.allies(victime)))
    if miens < regles["reparation_forces"] * lecture.hommes(coupable):
        return "ce pays ne craint pas vos armes"
    return "son trésor est vide" if florins_d_une_reparation(lecture.monde, coupable) <= 0 else None


def repondre(monde, victime, coupable, reponse) -> None:
    """La victime dit ce qu'elle fait de l'intrigue : la dénoncer, se faire payer, ou renvoyer l'agent chez son maître."""
    from sim import diplomatie, jauges, monnaie
    etat, trouvee = intrigues_de(monde), decouverte_a_trancher(monde, victime, coupable)
    if trouvee is None:
        return
    lecture, regles, tick = diplomatie.Lecture(monde), charger_regles().decouverte, monde.ticks_ecoules
    sceau = jauges.etat(monde, victime, jauges.charger_regles())["sceau"]
    if refus_d_une_reponse(lecture, trouvee, reponse, sceau) is not None:
        reponse = DENONCER
    etat.decouvertes = [replace(d, reponse=reponse, repondue=tick) if d is trouvee else d for d in etat.decouvertes]
    if reponse == REPARATION:
        monnaie.offrir(monde, coupable, victime, florins_d_une_reparation(monde, coupable), monnaie.INTRIGUES)
        _effacer_l_offense(monde, victime, coupable)
    elif reponse == RETOURNER:
        jauges.depenser(monde, victime, {"sceau": regles["retourne_sceau"]}, jauges.charger_regles())
        fin = tick + _ticks(regles["retourne_annees"] * _constantes.CALENDAR_DAYS_PER_YEAR)
        _changer_les_hommes(monde, victime, {**hommes_de(monde, victime), coupable: Homme(tick, 0, 0, fin)})
        _effacer_l_offense(monde, victime, coupable)
    else:
        diplomatie._perdre_du_renom(monde, coupable, regles["denoncee_renom"])
        voisins = {m for cid in lecture.cellules(coupable) for m in lecture.voisins(cid)} - {coupable, victime}
        diplomatie._retenir(monde, [(m, coupable, diplomatie.INTRIGUE_DENONCEE) for m in sorted(voisins) if not lecture.lies(m, coupable)])


def jours_pour_repondre(monde, decouverte) -> int:
    """Les jours qui restent à la victime avant que l'intrigue ne soit dénoncée."""
    return charger_regles().decouverte["jours_pour_repondre"] - (monde.ticks_ecoules - decouverte.tick) * _constantes.TICK_DURATION_DAYS


# --- Le maillon des intrigues ------------------------------------------------------------------------------

class _Jour:
    """La lecture du jour, faite quand il y a de quoi lire, et refaite quand une intrigue a changé le monde."""

    def __init__(self, monde):
        self.monde, self._lue = monde, None

    @property
    def lecture(self):
        from sim.diplomatie import Lecture
        if self._lue is None:
            self._lue = Lecture(self.monde)
        return self._lue

    def oublier(self) -> None:
        self._lue = None


def tient(lecture, maison, affaire) -> bool:
    """Vrai tant que son objet est là : la terre est encore à la cible, l'alliance tient, le vassal est à elle, l'homme vit."""
    if maison not in lecture.pays or refus_d_une_cible(lecture, maison, affaire.cible) is not None:
        return False
    return affaire.sorte == HOMME or objet_de(affaire) in OBJETS[affaire.sorte](lecture, maison, affaire.cible)


def _payer(lecture, maison, affaire) -> bool:
    """Le mois de ses gens : au siège de la cible, ou au vassal qu'elle soutient. Faux quand le trésor ne le porte pas."""
    from sim import monnaie
    monde = lecture.monde
    if monnaie.tresor_de(monde, maison) < affaire.florins:
        return False
    if affaire.sorte == MECONTENT:
        monnaie.offrir(monde, maison, affaire.sujet, affaire.florins, monnaie.INTRIGUES)
    else:
        monnaie.payer(monde, maison, affaire.florins, monnaie.INTRIGUES, *_siege(lecture, affaire.cible))
    return True


def _surpris(monde, risque, *cles) -> bool:
    return _famille.tirage(monde.graine_de_la_famille, SOURCE, *cles, monde.ticks_ecoules) < risque


def _un_mois_d_intrigue(jour, maison) -> None:
    """Elle paie son mois, sinon il sera à refaire ; puis on la découvre, ou elle avance, et aboutit au dernier."""
    monde = jour.monde
    etat, affaire = intrigues_de(monde), affaire_de(monde, maison)
    if not tient(jour.lecture, maison, affaire):
        _clore(monde, maison, SANS_OBJET)
    elif not _payer(jour.lecture, maison, affaire):
        etat.affaires = {**etat.affaires, maison: replace(affaire, fin=affaire.fin + _constantes.FENETRE_FLUX_TICKS)}
    elif _surpris(monde, affaire.risque, maison, affaire.debut):
        _clore(monde, maison, DECOUVERTE)
        _decouvrir(monde, maison, affaire)
        jour.oublier()
    elif monde.ticks_ecoules >= affaire.fin:
        _clore(monde, maison, REUSSIE)
        _EFFETS[affaire.sorte](monde, maison, affaire)
        jour.oublier()


def _un_mois_a_demeure(jour, maison, cible, homme) -> None:
    """Il touche son mois, sinon il s'en va ; puis on le surprend, ou non."""
    from sim import diplomatie
    monde, lecture = jour.monde, jour.lecture
    if maison not in lecture.pays or refus_d_une_cible(lecture, maison, cible) is not None:
        _retirer_un_homme(monde, maison, cible, SANS_OBJET)
    elif not _payer(lecture, maison, Affaire(HOMME, cible, homme.depuis, homme.depuis, homme.florins, homme.risque)):
        _retirer_un_homme(monde, maison, cible, IMPAYE)
    elif _surpris(monde, homme.risque, maison, cible, homme.depuis):
        _retirer_un_homme(monde, maison, cible, DECOUVERTE)
        diplomatie._retenir(monde, [(cible, maison, diplomatie.AGENT_SURPRIS)])
        jour.oublier()


def _ce_que_devient(jour, revendication, annee):
    """La revendication née d'une intrigue, telle qu'elle vaut ce mois-ci, ou None quand elle ne vaut plus : une offense
    s'oublie ; un droit se réclame à qui tient la terre, et s'éteint quand elle est au pays qui le porte ou qu'il a trop tardé."""
    regles, lecture, raison = charger_regles(), jour.lecture, revendication.raison
    offense = est_une_offense(revendication)
    duree = regles.decouverte["offense_annees"] if offense else regles.sortes[DROIT].annees
    if annee - raison.depuis > duree or revendication.maison not in lecture.pays:
        return None
    if offense:
        return revendication if revendication.cible in lecture.pays else None
    tenants = [lecture.tete(lieu.maitre) for lieu in jour.monde.cells[raison.cell_id].lieux if lieu.maitre is not None]
    autres = [m for m in tenants if m != revendication.maison and lecture.traite(m)]
    if not autres or revendication.cible in autres:
        return revendication if autres else None
    return replace(revendication, cible=next(iter(autres)))


def _suivre_les_droits(jour) -> None:
    """Les revendications nées d'une intrigue suivent leur terre et leur temps ; les autres ne changent pas."""
    monde = jour.monde
    if any(r.raison.source == SOURCE for r in monde.revendications):
        annee = _annee(monde)
        suivies = [r if r.raison.source != SOURCE else _ce_que_devient(jour, r, annee) for r in monde.revendications]
        gardees = tuple(r for r in suivies if r is not None)
        if gardees != tuple(monde.revendications):
            monde.revendications = gardees


def _oublier(etat, tick) -> None:
    """Ce qui a fini depuis longtemps sort du monde ; une découverte sans réponse n'en sort jamais."""
    garde = _ticks(charger_regles().regles["faits_gardes_jours"])
    if any(tick - fait["tick"] >= garde for fait in etat.faits):
        etat.faits = [fait for fait in etat.faits if tick - fait["tick"] < garde]
    if any(d.reponse is not None and tick - d.tick >= garde for d in etat.decouvertes):
        etat.decouvertes = [d for d in etat.decouvertes if d.reponse is None or tick - d.tick < garde]


def avancer(monde) -> None:
    """Un jour d'intrigues : chacune vit son mois à la date où elle a commencé, un agent retourné finit par se taire, une
    découverte restée sans réponse est dénoncée ; au premier jour du mois, les droits suivent leur terre."""
    etat = intrigues_de(monde)
    if etat is None:
        return
    jour, tick, fenetre = _Jour(monde), monde.ticks_ecoules, _constantes.FENETRE_FLUX_TICKS
    for maison in sorted(m for m, a in etat.affaires.items() if a.debut < tick and (tick - a.debut) % fenetre == 0):
        _un_mois_d_intrigue(jour, maison)
    for maison, cible, homme in [(m, pays, h) for m, siens in sorted(etat.hommes.items()) for pays, h in sorted(siens.items())]:
        if homme.fin is not None:
            if tick >= homme.fin:
                _retirer_un_homme(monde, maison, cible, RAPPELE)
        elif homme.depuis < tick and (tick - homme.depuis) % fenetre == 0:
            _un_mois_a_demeure(jour, maison, cible, homme)
    for d in [d for d in etat.decouvertes if d.reponse is None and jours_pour_repondre(monde, d) <= 0]:
        repondre(monde, d.victime, d.coupable, DENONCER)
        jour.oublier()
    if tick % fenetre == 0:
        _suivre_les_droits(jour)
        _oublier(etat, tick)
