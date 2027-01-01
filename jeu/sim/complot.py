"""Les complots d'une cour : qui en mène, ce qui les trahit, comment ils finissent et ce que le chef peut y faire
(MODELE.md, « Les complots »).

Un complot demande une ambition, une rancune (`sim.cour`), des complices et une occasion. Il vit au mois de sa maison, après
les liens de la cour (`cour.un_mois`) : il laisse des signes, puis agit par ce que le monde porte ce jour-là. Son état est dans
`World.cour`, avec les affaires finies, les gens écartés, les enquêtes et les événements de cour en attente.

Tout son hasard vient de `famille.tirage` et de `World.graine_de_la_famille`, jamais du générateur du monde. Qui est mort ou
sorti du monde ne fait rien lever : les affaires gardent les noms.

Les chiffres et les noms vivent dans `data/complot.toml` (niveau 2). Ce que ce module prend au reste du moteur et qui le lit à
son tour s'importe dans ses fonctions.
"""
from dataclasses import dataclass, replace
import functools
import math
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim import conseil as _conseil
from sim import cour as _cour
from sim import famille as _famille
from sim import jauges as _jauges
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField
from sim.ordres import OrdreInvalide, mot, nombre, table
from sim.raisons import camps, chaine

_CHEMIN = Path(__file__).parents[1] / "data" / "complot.toml"
SOURCE = "complot"
VOLER, RECLAMER, TUER = "voler", "reclamer", "tuer"
SORTES = (VOLER, RECLAMER, TUER)
MINEUR, MALADE, A_L_ARMEE, GUERRE = "mineur", "malade", "a_l_armee", "guerre"
DROIT_MINCE, REGNE_JEUNE, COMPTES = "droit_mince", "regne_jeune", "comptes_mal_tenus"
SANS_FILS, CHEF_VIEUX = "sans_fils", "chef_vieux"
OCCASIONS = (MINEUR, MALADE, A_L_ARMEE, GUERRE, DROIT_MINCE, REGNE_JEUNE, SANS_FILS, CHEF_VIEUX, COMPTES)
AMBITIEUX, HERITIER, CHARGE, HAINE = "ambitieux", "heritier", "charge", "haine"
AMBITIONS = (AMBITIEUX, HERITIER, CHARGE, HAINE)
REUSSI, ECHOUE, DECOUVERT, APAISE, SANS_OCCASION, DISSOUS = (
    "reussi", "echoue", "decouvert", "apaise", "sans_occasion", "dissous")
ISSUES = (REUSSI, ECHOUE, DECOUVERT, APAISE, SANS_OCCASION, DISSOUS)
PRIS = (DECOUVERT, ECHOUE)  # les issues qui laissent une preuve contre le meneur
ELOIGNER, ARRETER = "eloigner", _famille.ARRETER
COMMENT = (ELOIGNER, ARRETER)
# Ce qu'un choix d'un événement de cour fait des gens en cause (`data/evenements.toml`, `cour`).
GAGNER, RENDRE, RENVOYER, PARDONNER = "gagner", "rendre", "renvoyer", "pardonner"
RAISON, RAISON_A_L_AUTRE, LAISSER = "raison", "raison_a_l_autre", "laisser"
EVENEMENT_COMPLOT, EVENEMENT_VOL, EVENEMENT_QUERELLE = "complot", "vol", "querelle"
# Les faits de la chronique ; chacun garde les noms de ceux qu'il nomme.
COMPLOT, ELOIGNEMENT, ARRESTATION, RAPPEL = "complot", "eloignement", "arrestation", "rappel"
FAITS = (COMPLOT, ELOIGNEMENT, ARRESTATION, RAPPEL)
_LOYAL, _GESTION, _DROIT = "loyal", "gestion", "droit"
_TITRES_DIRECTS = ("fils", "petit_enfant")
_RANG_D_UN_COMPLOT = 4  # ce qui range les complots possibles : rancune, meneur, sorte, cible
_LA_CHANCE, _LES_COMPLICES, _LE_TALENT = ("La chance d'une telle affaire", "Ses complices",
                                          "Son talent contre qui garde la cour")

_REGLES = ("naissance_par_mois", "jours_entre_deux", "rancune", "apaise", "retenue", "complice_ecart", "complice_de_la_cible",
           "complices_au_plus", "rang_d_un_ambitieux", "droit_mince", "regne_jeune_annees", "comptes_mal_tenus",
           "chef_age", "mois_d_attente", "chance_au_moins", "chance_au_plus", "par_talent", "signe_par_complice",
           "signe_par_talent", "signe_au_moins", "signe_au_plus", "signes_du_soupcon", "signes_de_la_preuve", "preuve_jours",
           "gardes_jours")
_ENTIERS = ("jours_entre_deux", "complices_au_plus", "rang_d_un_ambitieux", "regne_jeune_annees", "chef_age", "mois_d_attente",
            "signes_du_soupcon", "signes_de_la_preuve", "preuve_jours", "gardes_jours")
_PARTS = ("naissance_par_mois", "chance_au_moins", "chance_au_plus")
_SORTE = ("nom", "dit", "icone", "mois", "signe", "chance", "par_complice", "complices_au_moins", "talent", "occasions",
          "signes")
_ECARTER = ("eloigner", "arreter", "eloigne_jours", "droit_sans_preuve", "droit_avec_preuve")
_ENQUETE = ("sceau", "jours", "facteur")
_REPONSES = ("gagner_mois_de_recettes", "gagner_florins_au_moins", "part_rendue")
_EVENEMENTS = ("jours_entre", "querelle_jours_entre")
_IA = ("gagne", "arrete", "ferme_les_yeux", "renvoie", "sceau_garde", "rappel_jours")
_TRAITS_DE_L_IA = ("gagne", "arrete", "ferme_les_yeux", "renvoie")


class ComplotInvalide(ValueError):
    """Une donnée des complots que le monde refuse, avec le champ qu'elle nomme."""


# --- Les données ---------------------------------------------------------------------

def _entier(valeur, ou, minimum=0):
    if not isinstance(valeur, int) or isinstance(valeur, bool) or valeur < minimum:
        raise ComplotInvalide(f"{ou} : entier attendu, au moins {minimum}, reçu {valeur!r}")
    return valeur


def _part(valeur, ou):
    if nombre(valeur, ou, 0) > 1:
        raise ComplotInvalide(f"{ou} : une part, au plus 1")
    return valeur


def _noms_de(brute, ou, cles) -> dict:
    table(brute, ou, cles)
    return {cle: mot(brute[cle], f"{ou}.{cle}") for cle in cles}


def _lire_les_regles(brute) -> dict:
    table(brute, "regles", _REGLES)
    for champ in _REGLES:
        nombre(brute[champ], f"regles.{champ}")
    for champ in _ENTIERS:
        _entier(brute[champ], f"regles.{champ}")
    for champ in _PARTS:
        _part(brute[champ], f"regles.{champ}")
    for champ in ("par_talent", "signe_par_complice", "signe_par_talent", "signe_au_moins"):
        nombre(brute[champ], f"regles.{champ}", 0)
    if brute["apaise"] < brute["rancune"]:
        raise ComplotInvalide("regles.apaise : au moins regles.rancune, sans quoi un complot s'apaise en naissant")
    for bas, haut in (("chance_au_moins", "chance_au_plus"), ("signe_au_moins", "signe_au_plus")):
        if brute[bas] > brute[haut]:
            raise ComplotInvalide(f"regles.{bas} : au plus regles.{haut}")
    if not 1 <= brute["signes_du_soupcon"] <= brute["signes_de_la_preuve"]:
        raise ComplotInvalide("regles.signes_du_soupcon : de 1 à regles.signes_de_la_preuve")
    return brute


def _lire_une_sorte(sorte, brute, preuve) -> SimpleNamespace:
    ou = f"sortes.{sorte}"
    table(brute, ou, (*_SORTE, *(("des_recettes",) if sorte == VOLER else ())))
    for champ in ("nom", "dit", "icone"):
        mot(brute[champ], f"{ou}.{champ}")
    _entier(brute["mois"], f"{ou}.mois", 1)
    _entier(brute["complices_au_moins"], f"{ou}.complices_au_moins")
    for champ in ("signe", "chance", "par_complice"):
        _part(brute[champ], f"{ou}.{champ}")
    if brute["talent"] not in _famille.regles_de_la_famille()["competences"]["noms"]:
        raise ComplotInvalide(f"{ou}.talent : compétence inconnue : {brute['talent']!r}")
    occasions = brute["occasions"]
    if not isinstance(occasions, dict) or not occasions or not set(occasions) <= set(OCCASIONS):
        raise ComplotInvalide(f"{ou}.occasions : parmi {', '.join(OCCASIONS)}")
    for occasion, ajoute in occasions.items():
        nombre(ajoute, f"{ou}.occasions.{occasion}")
    signes = brute["signes"]
    if not isinstance(signes, list) or len({mot(signe, f"{ou}.signes") for signe in signes}) < preuve:
        raise ComplotInvalide(f"{ou}.signes : au moins autant de signes différents qu'il en faut pour la preuve")
    if sorte == VOLER:
        _part(brute["des_recettes"], f"{ou}.des_recettes")
    return SimpleNamespace(**brute)


def _lire_ecarter(brute) -> dict:
    table(brute, "ecarter", _ECARTER)
    for comment in COMMENT:
        mot(brute[comment], f"ecarter.{comment}")
    _entier(brute["eloigne_jours"], "ecarter.eloigne_jours", 1)
    for champ in ("droit_sans_preuve", "droit_avec_preuve"):
        table(brute[champ], f"ecarter.{champ}", COMMENT)
        for comment in COMMENT:
            if nombre(brute[champ][comment], f"ecarter.{champ}.{comment}") > 0:
                raise ComplotInvalide(f"ecarter.{champ}.{comment} : écarter quelqu'un ne relève pas le Droit")
    return brute


def _lire(document) -> SimpleNamespace:
    table(document, "complot", ("regles", "sortes", "occasions", "ambitions", "issues", "ecarter", "enquete", "reponses",
                                "evenements", "ia"))
    regles = _lire_les_regles(document["regles"])
    table(document["sortes"], "sortes", SORTES)
    sortes = {s: _lire_une_sorte(s, document["sortes"][s], regles["signes_de_la_preuve"]) for s in SORTES}
    enquete = table(document["enquete"], "enquete", _ENQUETE)
    nombre(enquete["sceau"], "enquete.sceau", 0)
    _entier(enquete["jours"], "enquete.jours", 1)
    nombre(enquete["facteur"], "enquete.facteur", 1)
    reponses = table(document["reponses"], "reponses", _REPONSES)
    nombre(reponses["gagner_mois_de_recettes"], "reponses.gagner_mois_de_recettes", 0)
    _entier(reponses["gagner_florins_au_moins"], "reponses.gagner_florins_au_moins")
    _part(reponses["part_rendue"], "reponses.part_rendue")
    attentes = table(document["evenements"], "evenements", _EVENEMENTS)
    for champ in _EVENEMENTS:
        _entier(attentes[champ], f"evenements.{champ}")
    ia = table(document["ia"], "ia", _IA)
    traits = _famille.regles_de_la_famille()["traits"]
    for champ in _TRAITS_DE_L_IA:
        if not isinstance(ia[champ], list) or not set(ia[champ]) <= set(traits):
            raise ComplotInvalide(f"ia.{champ} : une liste de traits de data/famille.toml attendue")
    nombre(ia["sceau_garde"], "ia.sceau_garde", 0)
    _entier(ia["rappel_jours"], "ia.rappel_jours")
    return SimpleNamespace(
        regles=regles, sortes=sortes, occasions=_noms_de(document["occasions"], "occasions", OCCASIONS),
        ambitions=_noms_de(document["ambitions"], "ambitions", AMBITIONS),
        issues=_noms_de(document["issues"], "issues", ISSUES), ecarter=_lire_ecarter(document["ecarter"]),
        enquete=enquete, reponses=reponses, evenements=attentes, ia=ia)


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : champs exacts, nombres finis, sortes, occasions et issues que le code connaît."""
    try:
        return _lire(document)
    except OrdreInvalide as erreur:
        raise ComplotInvalide(str(erreur)) from erreur


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    """`data/complot.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


# --- Ce que le monde garde -------------------------------------------------------------

@dataclass(frozen=True)
class Complot(_NoBadSpatialField):
    """Un complot en cours. `signes` : `(tick, texte)` ; `motifs` : ce qu'on en savait à sa naissance, qui ne change plus ;
    `florins` : ce qu'un voleur a déjà pris."""

    identifiant: int
    sorte: str
    maison: str
    meneur: str
    cible: str
    complices: tuple
    debut: int
    motifs: dict
    mois: int = 0
    signes: tuple = ()
    florins: float = 0.0

    def __deepcopy__(self, memo):
        return self  # ne se mute jamais : une copie du monde le partage

    def en_document(self) -> dict:
        return {"identifiant": self.identifiant, "sorte": self.sorte, "maison": self.maison, "meneur": self.meneur,
                "cible": self.cible, "complices": list(self.complices), "debut": self.debut, "motifs": self.motifs,
                "mois": self.mois, "signes": [list(signe) for signe in self.signes], "florins": self.florins}


@dataclass(frozen=True)
class Affaire(_NoBadSpatialField):
    """Un complot fini. `noms` : ceux des gens en cause, qui peuvent sortir du monde ; `chance` et `raisons` : ceux du jour de
    l'action ; `reponse` : ce que la maison en a fait, None tant qu'elle n'a rien tranché ; `gracie` : le meneur a eu sa grâce
    depuis, et la preuve ne vaut plus."""

    complot: Complot
    tick: int
    issue: str
    noms: dict
    chance: float | None = None
    raisons: tuple | None = None
    reponse: str | None = None
    gracie: bool = False

    def __deepcopy__(self, memo):
        return self

    def en_document(self) -> dict:
        document = {"complot": self.complot.en_document(), "tick": self.tick, "issue": self.issue, "noms": self.noms,
                    "reponse": self.reponse}
        if self.chance is not None:
            document |= {"chance": self.chance, "raisons": [list(raison) for raison in self.raisons]}
        if self.gracie:
            document["gracie"] = True
        return document


# --- Le temps et les outils -------------------------------------------------------------

def _ticks_des_jours(jours) -> int:
    return math.ceil(jours / _constantes.TICK_DURATION_DAYS)


def _ticks_des_annees(annees) -> int:
    return annees * _constantes.CALENDAR_DAYS_PER_YEAR // _constantes.TICK_DURATION_DAYS


def _borne(valeur, bas, haut):
    return min(haut, max(bas, valeur))


def _tirer(monde, *cles) -> float:
    return _famille.tirage(monde.graine_de_la_famille, SOURCE, *cles, monde.ticks_ecoules)


def _noter(monde, sorte, maison, personne, autre=None, **plus) -> None:
    from sim.famille_vie import _noter as noter

    noter(_famille.famille_de(monde), monde.ticks_ecoules, sorte, maison, personne, autre, **plus)


def _majeur(monde, individu) -> bool:
    return _famille.age(individu, monde.ticks_ecoules) >= _famille.regles_de_la_famille()["ages"]["majorite"]


def _talent(monde, individu, domaine) -> int:
    from sim.famille_vie import regles_des_jauges

    return _famille.competences(individu, monde.ticks_ecoules, regles_des_jauges())[domaine]


# --- Qui peut comploter -----------------------------------------------------------------

def _presents(lecture) -> dict:
    """id → ceux qui vivent à cette cour, enfants compris : les cibles possibles."""
    ecartes = _famille.ecartes(lecture.monde)
    siens = (p for p in _famille.vivants(lecture.monde, lecture.maison) if p.id not in ecartes)
    return {p.id: p for p in (*siens, *lecture.gens)}


def _peut_reclamer(lecture, meneur) -> bool:
    """Un homme majeur de la succession qui n'est ni fils ni petit-fils du chef, et nul ne conteste encore."""
    return (meneur.sexe == _famille.HOMME and meneur.maison == lecture.maison and _majeur(lecture.monde, meneur)
            and lecture.maison not in lecture.famille.contestations
            and any(i == meneur.id and titre not in _TITRES_DIRECTS for i, titre in lecture.heritiers))


def _devant(lecture, meneur) -> list:
    """Ceux qui passent avant lui dans la succession ; vide pour qui n'y est pas."""
    ordre = lecture.ordre
    return ordre[:ordre.index(meneur)] if meneur in ordre else []


def _ambitions_du_sang(lecture, meneur) -> list:
    """Ce qui fait désirer la place à un héritier : son caractère, ou son rang parmi les premiers."""
    lues = [AMBITIEUX] if AMBITIEUX in meneur.traits else []
    if meneur.id in lecture.ordre[:charger_regles().regles["rang_d_un_ambitieux"]]:
        lues.append(HERITIER)
    return lues


def _haines(lecture, meneur) -> set:
    """Son rival, et l'époux qu'il évite."""
    cour = _cour.cour_de(lecture.monde)
    haines = {next(i for i in paire if i != meneur.id) for paire, lien in cour.liens.items()
              if lien["sorte"] == _cour.RIVALITE and meneur.id in paire}
    seuil = lecture.regles.epoux["evite"]
    return haines | {i for i in meneur.conjoints if lecture.opinion(meneur.id, i) <= seuil}


def _cibles(lecture, sorte, meneur, presents) -> list:
    """`[(cible, ambitions)]` de ce que cet homme pourrait vouloir ; vide quand la sorte n'est pas pour lui."""
    chef, gouvernant = lecture.chef, lecture.gouvernant
    if sorte == VOLER:
        if meneur.id not in lecture.siegent or siege_de_la_maison(lecture.monde, lecture.maison) is None:
            return []
        return [(gouvernant, [CHARGE, *([AMBITIEUX] if AMBITIEUX in meneur.traits else [])])]
    if sorte == RECLAMER:
        ambitions = _ambitions_du_sang(lecture, meneur) if _peut_reclamer(lecture, meneur) else []
        return [(chef, ambitions)] if ambitions else []
    devant = _devant(lecture, meneur.id)
    haines = _haines(lecture, meneur)
    # La mort du chef, ou de qui passe devant, rapproche de la place un héritier.
    rapproche = {*devant, *([chef.id] if meneur.id in lecture.ordre else [])}
    sang = _ambitions_du_sang(lecture, meneur)
    lues = []
    for identifiant in sorted(({chef.id, *devant, *haines} & set(presents)) - {meneur.id}):
        ambitions = [*(sang if identifiant in rapproche else []), *([HAINE] if identifiant in haines else [])]
        if ambitions:
            lues.append((presents[identifiant], ambitions))
    return lues


def _rancune(lecture, meneur, cible) -> tuple:
    """`(envers qui, raisons)` de la rancune qu'il faut : celle envers la cible, sauf pour un enfant, ou pour qui passe devant
    lui sans qu'il ait de grief contre sa personne : c'est alors au chef qu'il en veut."""
    envers = cible
    if cible.id != lecture.chef.id:
        if not _majeur(lecture.monde, cible) or (cible.id in _devant(lecture, meneur.id) and
                                                 lecture.opinion(meneur.id, cible.id) > charger_regles().regles["rancune"]):
            envers = lecture.chef
    return envers.id, lecture.raisons(meneur.id, envers.id)


def _se_retient(lecture, individu) -> bool:
    """Vrai pour qui estime trop qui gouverne pour troubler sa cour, quelle que soit la cible."""
    return lecture.opinion(individu, lecture.gouvernant.id) >= charger_regles().regles["retenue"]


def _complices(lecture, meneur, cible) -> list:
    """Ceux de la cour qui le suivraient contre cette cible, les plus acquis d'abord ; aucun qui estime qui gouverne."""
    regles, lus = charger_regles().regles, []
    for individu in lecture.gens:
        if individu.id in (meneur, cible, lecture.gouvernant.id) or _LOYAL in individu.traits:
            continue
        contre = lecture.opinion(individu.id, cible)
        ecart = lecture.opinion(individu.id, meneur) - contre
        if (ecart >= regles["complice_ecart"] and contre <= regles["complice_de_la_cible"]
                and not _se_retient(lecture, individu.id)):
            lus.append((-ecart, individu.id))
    return [identifiant for _ecart, identifiant in sorted(lus)[:regles["complices_au_plus"]]]


def _en_guerre(monde, maison) -> bool:
    from sim.famille_vie import index_du_registre

    if not monde.guerres:
        return False
    lignee = set(chaine(monde, index_du_registre(monde), maison))
    return any(not lignee.isdisjoint(cote) for guerre in monde.guerres for cote in camps(guerre))


def _occasions(lecture, sorte, cible) -> list:
    """Les occasions de cette sorte que le monde offre aujourd'hui, dans l'ordre des données."""
    monde, regles, chef = lecture.monde, charger_regles(), lecture.chef
    famille, seuils = lecture.famille, regles.regles

    def regne_jeune() -> bool:
        depuis = famille.regnes.get(lecture.maison, {}).get("depuis")
        return depuis is not None and monde.ticks_ecoules - depuis < _ticks_des_annees(seuils["regne_jeune_annees"])

    presentes = {
        MINEUR: lambda: not _majeur(monde, chef),
        MALADE: lambda: cible.mal is not None,
        A_L_ARMEE: lambda: chef.id in famille.meneurs.values(),
        GUERRE: lambda: _en_guerre(monde, lecture.maison),
        DROIT_MINCE: lambda: lecture.droit_qui_manque >= seuils["droit_mince"],
        REGNE_JEUNE: regne_jeune,
        SANS_FILS: lambda: all(titre not in _TITRES_DIRECTS for _i, titre in lecture.heritiers),
        CHEF_VIEUX: lambda: _famille.age(chef, monde.ticks_ecoules) >= seuils["chef_age"],
        COMPTES: lambda: _talent(monde, lecture.gouvernant, _GESTION) <= seuils["comptes_mal_tenus"],
    }
    return [o for o in regles.sortes[sorte].occasions if presentes[o]()]


def _possibles(lecture):
    """Chaque complot qui pourrait naître aujourd'hui dans cette cour : `(rancune, meneur, sorte, cible, suite)`."""
    regles, presents = charger_regles(), _presents(lecture)
    exclus = (lecture.gouvernant.id, lecture.chef.id)
    for meneur in lecture.gens:
        if meneur.id in exclus or _LOYAL in meneur.traits or _se_retient(lecture, meneur.id):
            continue
        for sorte in SORTES:
            for cible, ambitions in _cibles(lecture, sorte, meneur, presents):
                envers, raisons = _rancune(lecture, meneur, cible)
                rancune = lecture.total(raisons)
                if rancune > regles.regles["rancune"]:
                    continue
                complices = _complices(lecture, meneur.id, cible.id)
                if len(complices) < regles.sortes[sorte].complices_au_moins:
                    continue
                occasions = _occasions(lecture, sorte, cible)
                if occasions:
                    yield rancune, meneur.id, sorte, cible.id, (ambitions, envers, raisons, complices, occasions)


def _naitre(lecture) -> None:
    """Une chance par mois et par maison qu'un complot commence : celui de la rancune la plus forte."""
    monde, maison, regles = lecture.monde, lecture.maison, charger_regles()
    cour, tick = _cour.cour_de(monde), monde.ticks_ecoules
    finis = [affaire.tick for affaire in cour.affaires if affaire.complot.maison == maison]
    if finis and tick - max(finis) < _ticks_des_jours(regles.regles["jours_entre_deux"]):
        return
    # Tiré d'abord : les complots possibles ne se cherchent que si l'un peut naître.
    if _tirer(monde, "naissance", maison) >= regles.regles["naissance_par_mois"]:
        return
    trouve = min(_possibles(lecture), key=lambda lu: lu[:_RANG_D_UN_COMPLOT], default=None)
    if trouve is None:
        return
    rancune, meneur, sorte, cible, (ambitions, envers, raisons, complices, occasions) = trouve
    noms = {i: lecture.famille.personnes[i].nom for i in (meneur, cible, envers, *complices)}
    motifs = {
        "ambitions": [{"cle": a, "nom": regles.ambitions[a]} for a in ambitions],
        "rancune": {"envers": envers, "total": rancune,
                    "raisons": [{cle: r[cle] for cle in ("cause", "nom", "points")} for r in raisons]},
        "complices": [{"cle": i, "nom": noms[i]} for i in complices],
        "occasions": [{"cle": o, "nom": regles.occasions[o]} for o in occasions],
        "vise_le_chef": cible == lecture.chef.id, "noms": noms,
    }
    cour.complots_nes += 1
    cour.complots[maison] = Complot(cour.complots_nes, sorte, maison, meneur, cible, tuple(complices), tick, motifs)


# --- Le mois d'un complot ---------------------------------------------------------------

def siege_de_la_maison(monde, maison) -> tuple | None:
    """`(cellule, rang)` où la maison dépense ; None quand elle n'y a aucune bourse."""
    from sim import monnaie
    from sim.famille_vie import index_du_registre

    if monnaie.monnaie_de(monde) is None:
        return None
    lieu = monnaie._lieu_de_depense(monde, index_du_registre(monde)[maison])
    return lieu if lieu is not None and lieu[0] in monde.cells else None


def _finir(monde, complot, issue, chance=None, raisons=None) -> None:
    """Le complot devient une affaire. Découvert ou manqué, qui il visait s'en souvient, la chronique le dit, et la maison a
    de quoi trancher."""
    cour, personnes = _cour.cour_de(monde), _famille.famille_de(monde).personnes
    cour.complots = {m: c for m, c in cour.complots.items() if m != complot.maison}
    noms = complot.motifs["noms"] | {i: personnes[i].nom for i in (complot.meneur, complot.cible, *complot.complices)
                                     if i in personnes}
    cour.affaires = [*cour.affaires, Affaire(complot, monde.ticks_ecoules, issue, noms, chance, raisons)]
    if issue not in PRIS:
        return
    trahis = {complot.cible}
    if complot.sorte == VOLER:
        gouvernant = _famille.gouvernant(monde, complot.maison)
        trahis |= set() if gouvernant is None else {gouvernant.id}
    for trahi in sorted(trahis):
        _cour.retenir(monde, trahi, complot.meneur, _cour.TRAHISON)
    _noter(monde, COMPLOT, complot.maison, complot.meneur, complot.cible, complot=complot.sorte, issue=issue,
           noms=[noms[complot.meneur], noms[complot.cible]])


def _defait(lecture, complot, meneur, cible) -> bool:
    """Vrai quand le complot n'a plus ni meneur, ni cible, ni la condition de sa sorte."""
    if meneur is None or cible is None or meneur.id in (lecture.gouvernant.id, lecture.chef.id):
        return True
    if complot.sorte == VOLER:
        return meneur.id not in lecture.siegent or cible.id != lecture.gouvernant.id
    if complot.sorte == RECLAMER:
        return cible.id != lecture.chef.id or not _peut_reclamer(lecture, meneur)
    return complot.motifs["vise_le_chef"] and cible.id != lecture.chef.id


def _voler(lecture, complot) -> Complot:
    """Le mois d'un voleur : une part d'un mois de recettes passe à la bourse du siège, sur ce que les gestes déposés
    laissent libre."""
    from sim import gages, intentions, monnaie

    monde, lieu = lecture.monde, siege_de_la_maison(lecture.monde, lecture.maison)
    if lieu is None:
        return complot
    du = charger_regles().sortes[VOLER].des_recettes * gages.recettes_du_mois(monde, lecture.maison)
    libre = max(0.0, intentions.pieces_libres(monde, lecture.maison))
    pris = monnaie.payer(monde, lecture.maison, min(du, libre), monnaie.VOLS, *lieu)
    return replace(complot, florins=complot.florins + pris)


def _garde(lecture, complot) -> int:
    """Le talent de qui garde la cour, sans ceux qui complotent."""
    from sim.intrigue import qui_mene

    return qui_mene(lecture.monde, lecture.maison, sans=(complot.meneur, *complot.complices))[1]


def chance_d_un_signe(complices, talent, garde, sorte, enquete) -> float:
    """La chance qu'un mois trahisse un complot : chaque complice et le talent de qui garde la cour la font monter."""
    regles = charger_regles()
    lus = regles.regles
    facteur = (1 + lus["signe_par_complice"] * complices) * (1 + lus["signe_par_talent"] * (garde - talent))
    chance = regles.sortes[sorte].signe * _borne(facteur, lus["signe_au_moins"], lus["signe_au_plus"])
    return min(1, chance * (regles.enquete["facteur"] if enquete else 1))


def _trahir(lecture, complot, talent, garde) -> Complot:
    """Un signe de plus, tiré parmi ceux qu'on n'a pas vus, ou le même complot."""
    monde, maison = lecture.monde, lecture.maison
    enquete = _cour.cour_de(monde).enquetes.get(maison, 0) > monde.ticks_ecoules
    chance = chance_d_un_signe(len(complot.complices), talent, garde, complot.sorte, enquete)
    if _tirer(monde, "signe", maison, complot.identifiant) >= chance:
        return complot
    vus = {texte for _tick, texte in complot.signes}
    restent = [texte for texte in charger_regles().sortes[complot.sorte].signes if texte not in vus]
    texte = restent[int(_tirer(monde, "texte", maison, complot.identifiant) * len(restent))]
    return replace(complot, signes=(*complot.signes, (monde.ticks_ecoules, texte)))


def _chance(complot, occasions, talent, garde) -> tuple:
    """`(chance, raisons)` de réussir aujourd'hui, ligne par ligne."""
    regles = charger_regles()
    sorte, lus = regles.sortes[complot.sorte], regles.regles
    raisons = [(_LA_CHANCE, sorte.chance), (_LES_COMPLICES, sorte.par_complice * len(complot.complices)),
               *((regles.occasions[o], sorte.occasions[o]) for o in occasions),
               (_LE_TALENT, lus["par_talent"] * (talent - garde))]
    raisons = tuple((nom, points) for nom, points in raisons if points)
    chance = _borne(math.fsum(points for _nom, points in raisons), lus["chance_au_moins"], lus["chance_au_plus"])
    return chance, raisons


def _agir(lecture, complot, occasions, talent, garde) -> bool:
    """Le jour venu. Vrai quand les personnes du monde ont changé : plus rien de la cour ne se lit alors d'avant."""
    from sim import famille_vie, heritage

    monde, maison = lecture.monde, lecture.maison
    chance, raisons = _chance(complot, occasions, talent, garde)
    reussi = _tirer(monde, "action", maison, complot.identifiant) < chance
    _finir(monde, complot, REUSSI if reussi else ECHOUE, chance, raisons)
    if not reussi:
        return False
    if complot.sorte == RECLAMER:
        famille = lecture.famille
        famille.contestations[maison] = {"pretendant": complot.meneur, "depuis": monde.ticks_ecoules}
        _noter(monde, heritage.CONTESTATION, maison, complot.meneur)
    elif complot.sorte == TUER:
        famille_vie.mourir(monde, complot.cible, _famille.CAUSE_POISON)
        return True
    return False


def _avancer(lecture, complot) -> bool:
    """Le complot se défait, s'apaise, vole, laisse un signe, attend son jour ou agit."""
    monde, maison, regles = lecture.monde, lecture.maison, charger_regles()
    cour, presents = _cour.cour_de(monde), _presents(lecture)
    meneur = next((p for p in lecture.gens if p.id == complot.meneur), None)
    cible = presents.get(complot.cible)
    if _defait(lecture, complot, meneur, cible):
        _finir(monde, complot, DISSOUS)
        return False
    if (lecture.total(_rancune(lecture, meneur, cible)[1]) > regles.regles["apaise"]
            or _se_retient(lecture, meneur.id)):
        _finir(monde, complot, APAISE)
        return False
    complot = replace(complot, complices=tuple(_complices(lecture, meneur.id, cible.id)))
    if complot.sorte == VOLER:
        complot = _voler(lecture, complot)
    sorte = regles.sortes[complot.sorte]
    talent, garde = _talent(monde, meneur, sorte.talent), _garde(lecture, complot)
    complot = _trahir(lecture, complot, talent, garde)
    if len(complot.signes) >= regles.regles["signes_de_la_preuve"]:
        _finir(monde, complot, DECOUVERT)
        return False
    complot = replace(complot, mois=complot.mois + 1)
    if complot.mois >= sorte.mois:
        occasions = _occasions(lecture, complot.sorte, cible)
        if occasions:
            return _agir(lecture, complot, occasions, talent, garde)
        if complot.mois >= sorte.mois + regles.regles["mois_d_attente"]:
            _finir(monde, complot, SANS_OCCASION)
            return False
    cour.complots = {**cour.complots, maison: complot}
    return False


def un_mois(lecture) -> bool:
    """Le mois des complots d'une maison : il en naît un, ou celui qui court avance. Vrai quand les personnes du monde ont
    changé."""
    cour = _cour.cour_de(lecture.monde)
    if cour is None or lecture.chef is None:
        return False
    complot = cour.complots.get(lecture.maison)
    if complot is None:
        _naitre(lecture)
        return False
    return _avancer(lecture, complot)


# --- La preuve et les gens écartés ------------------------------------------------------

def preuve(monde, maison, personne) -> Affaire | None:
    """L'affaire qui permet encore de frapper cette personne : découverte ou manquée, récente, et sans grâce depuis."""
    cour = _cour.cour_de(monde)
    limite = _ticks_des_jours(charger_regles().regles["preuve_jours"])
    return next((a for a in (() if cour is None else cour.affaires)
                 if a.complot.maison == maison and a.complot.meneur == personne and a.issue in PRIS and not a.gracie
                 and monde.ticks_ecoules - a.tick < limite), None)


def _trancher_les_affaires(monde, maison, personne, mot_de_la_reponse) -> None:
    """Les affaires de cette personne qui attendaient ont leur réponse, et leur événement se ferme."""
    cour = _cour.cour_de(monde)
    closes = {a.complot.identifiant for a in cour.affaires if a.complot.maison == maison and a.complot.meneur == personne
              and a.issue in PRIS and a.reponse is None}
    cour.affaires = [replace(a, reponse=mot_de_la_reponse) if a.complot.identifiant in closes else a
                     for a in cour.affaires]
    attente = cour.evenements.get(maison)
    if attente is not None and attente["affaire"] in closes:
        del cour.evenements[maison]


def _gracier(monde, maison, personne) -> None:
    """Les preuves d'avant une grâce ne valent plus rien."""
    cour = _cour.cour_de(monde)
    cour.affaires = [replace(a, gracie=True) if (a.complot.maison, a.complot.meneur) == (maison, personne) else a
                     for a in cour.affaires]


def _proches(lecture, individu) -> set:
    """Son époux, ses parents, ses enfants, et ceux qu'une amitié ou un amour unit à lui."""
    liees = {i for paire, lien in _cour.cour_de(lecture.monde).liens.items()
             if lien["sorte"] != _cour.RIVALITE and individu.id in paire for i in paire}
    enfants = _famille.enfants(lecture.famille, individu.id)
    return liees | {*individu.conjoints, individu.pere, individu.mere, *enfants}


def souvenirs_d_un_ecart(lecture, individu, comment, avec_preuve) -> list:
    """`[(de, cause)]` de ce que la cour retiendrait contre qui gouverne si cette personne était écartée."""
    gouvernant, proches = lecture.gouvernant.id, _proches(lecture, individu)
    lus = [(individu.id, _cour.ARRESTATION if comment == ARRETER else _cour.ELOIGNEMENT)]
    for identifiant in (p.id for p in lecture.gens if p.id not in (individu.id, gouvernant)):
        if identifiant in proches:
            lus.append((identifiant, _cour.PROCHE_FRAPPE))
        if not avec_preuve:
            lus.append((identifiant, _cour.INJUSTICE))
    return lus


def souvenirs_d_un_choix(monde, maison, attente, action) -> list:
    """`[(de, cause)]` de ce qu'un choix d'une affaire de cour laisse envers qui gouverne."""
    gouvernant = _famille.gouvernant(monde, maison).id
    personne, autre = attente["personne"], attente["autre"]
    if action in COMMENT:
        individu = _famille.famille_de(monde).personnes[personne]
        return souvenirs_d_un_ecart(_cour.Lecture(monde, maison), individu, action, True)
    lus = {GAGNER: [(personne, _cour.GRACE)], PARDONNER: [(personne, _cour.GRACE)],
           RENDRE: [(personne, _cour.RAISON_REFUSEE)], RENVOYER: [(personne, _cour.CHARGE_REPRISE)],
           RAISON: [(personne, _cour.RAISON_DONNEE), (autre, _cour.RAISON_REFUSEE)],
           RAISON_A_L_AUTRE: [(autre, _cour.RAISON_DONNEE), (personne, _cour.RAISON_REFUSEE)], LAISSER: []}[action]
    # Qui il visait voit qu'on lui a fait grâce.
    if action in (GAGNER, PARDONNER) and autre != gouvernant:
        lus.append((autre, _cour.RAISON_REFUSEE))
    return lus


def ecarter(monde, maison, personne, comment, avec_preuve) -> None:
    """La personne quitte la cour : sa charge, son armée et son complot tombent ; les siens s'en souviennent, et toute la cour
    quand rien ne le justifie, au prix du Droit."""
    from sim.famille_vie import regles_des_jauges

    cour, famille = _cour.cour_de(monde), _famille.famille_de(monde)
    gouvernant = _famille.gouvernant(monde, maison)
    individu = famille.personnes.get(personne)
    if gouvernant is None or individu is None or individu.mort is not None:
        return
    # Lu avant que la charge tombe : un chef de vassal est encore de la cour.
    souvenirs = souvenirs_d_un_ecart(_cour.Lecture(monde, maison), individu, comment, avec_preuve)
    _conseil.quitter(famille, personne)
    _famille.quitter_l_armee(famille, personne=personne)
    # Le chef d'un vassal n'est chez lui qu'à lui : il quitte le conseil, et c'est tout.
    if individu.maison == maison:
        cour.ecartes = {**cour.ecartes, personne: {"comment": comment, "maison": maison,
                                                   "depuis": monde.ticks_ecoules, "par": gouvernant.id}}
    for complot in [c for _maison, c in sorted(cour.complots.items()) if c.meneur == personne]:
        _finir(monde, complot, DISSOUS)
    for de, cause in souvenirs:
        _cour.retenir(monde, de, gouvernant.id, cause)
    droit = charger_regles().ecarter["droit_avec_preuve" if avec_preuve else "droit_sans_preuve"][comment]
    if droit:
        _jauges.deplacer_les_jauges(monde, maison, {_DROIT: droit}, regles_des_jauges())
    _trancher_les_affaires(monde, maison, personne, comment)
    _noter(monde, ARRESTATION if comment == ARRETER else ELOIGNEMENT, maison, personne, noms=[individu.nom])


def rappeler(monde, maison, personne) -> None:
    """Il revient à la cour, gracié."""
    cour = _cour.cour_de(monde)
    entree = cour.ecartes.get(personne)
    if entree is None or entree["maison"] != maison:
        return
    cour.ecartes = {i: e for i, e in cour.ecartes.items() if i != personne}
    gouvernant = _famille.gouvernant(monde, maison)
    if gouvernant is not None:
        _cour.retenir(monde, personne, gouvernant.id, _cour.GRACE)
    _gracier(monde, maison, personne)
    individu = _famille.famille_de(monde).personnes.get(personne)
    if individu is not None:
        _noter(monde, RAPPEL, maison, personne, noms=[individu.nom])


def liberer(monde) -> None:
    """Rend libres ceux que plus rien ne retient : morts, partis de la maison ou devenus son chef, sans un mot ; l'éloigné
    dont le temps est passé et le prisonnier dont le geôlier ne gouverne plus reviennent à la cour."""
    cour = _cour.cour_de(monde)
    if cour is None or not cour.ecartes:
        return
    personnes, tick = _famille.famille_de(monde).personnes, monde.ticks_ecoules
    exil = _ticks_des_jours(charger_regles().ecarter["eloigne_jours"])
    for personne, entree in sorted(cour.ecartes.items()):
        individu = personnes.get(personne)
        chef = None if individu is None else _famille.chef_de(monde, individu.maison)
        parti = (individu is None or individu.mort is not None or individu.maison != entree["maison"]
                 or (chef is not None and chef.id == personne))
        if not parti:
            if entree["comment"] == ELOIGNER:
                if tick - entree["depuis"] < exil:
                    continue
            else:
                gouvernant = _famille.gouvernant(monde, entree["maison"])
                if gouvernant is not None and gouvernant.id == entree["par"]:
                    continue
        cour.ecartes = {i: e for i, e in cour.ecartes.items() if i != personne}
        if not parti:
            _noter(monde, RAPPEL, entree["maison"], personne, noms=[individu.nom])


def enqueter(monde, maison) -> None:
    """Des points de Sceau : pendant un temps, les signes viennent plus souvent. Sans effet si une enquête court ou si les
    points manquent."""
    from sim.famille_vie import regles_des_jauges

    cour, regles = _cour.cour_de(monde), charger_regles().enquete
    regles_jauges = regles_des_jauges()
    if (cour.enquetes.get(maison, 0) > monde.ticks_ecoules
            or _jauges.etat(monde, maison, regles_jauges)["sceau"] < regles["sceau"]):
        return
    _jauges.depenser(monde, maison, {"sceau": regles["sceau"]}, regles_jauges)
    cour.enquetes = {**cour.enquetes, maison: monde.ticks_ecoules + _ticks_des_jours(regles["jours"])}


def oublier(monde, cour) -> None:
    """Les complots d'une maison que rien ne suit plus, les affaires trop vieilles et les enquêtes finies sortent du
    monde."""
    suivies, tick = _famille.famille_de(monde).suivies, monde.ticks_ecoules
    regles = charger_regles()
    garde = _ticks_des_jours(regles.regles["gardes_jours"])
    recents = _ticks_des_jours(max(regles.evenements.values()))
    cour.complots = {m: c for m, c in cour.complots.items() if m in suivies}
    cour.affaires = [a for a in cour.affaires if tick - a.tick < garde]
    cour.enquetes = {m: fin for m, fin in cour.enquetes.items() if fin > tick}
    derniers = {m: {i: t for i, t in lus.items() if tick - t < recents} for m, lus in cour.derniers_evenements.items()}
    cour.derniers_evenements = {m: lus for m, lus in derniers.items() if lus}


# --- Les affaires que la maison doit trancher --------------------------------------------

def _rivalites_recentes(monde) -> list:
    """Les paires devenues rivales dans le mois."""
    debut = monde.ticks_ecoules - _constantes.FENETRE_FLUX_TICKS
    return [paire for paire, lien in sorted(_cour.cour_de(monde).liens.items())
            if lien["sorte"] == _cour.RIVALITE and lien["depuis"] > debut]


def maisons_a_juger(monde) -> set:
    """Les maisons dont un événement de cour peut s'ouvrir ou se fermer aujourd'hui ; vide sans cour."""
    cour = _cour.cour_de(monde)
    if cour is None:
        return set()
    maisons = set(cour.evenements)
    maisons |= {a.complot.maison for a in cour.affaires if a.issue in PRIS and a.reponse is None and not a.gracie}
    personnes = _famille.famille_de(monde).personnes
    for un, autre in _rivalites_recentes(monde):
        if un in personnes and autre in personnes:
            maisons |= _cour.cours_de(monde, personnes[un]) & _cour.cours_de(monde, personnes[autre])
    return maisons


def affaire_a_trancher(monde, maison) -> tuple | None:
    """`(cause, attente)` de l'événement de cour à ouvrir : la plus vieille affaire prise et sans réponse, à défaut une
    rivalité née dans le mois ; ou None."""
    cour, tick = _cour.cour_de(monde), monde.ticks_ecoules
    lecture = _cour.Lecture(monde, maison)
    if lecture.gouvernant is None:
        return None
    gens = {p.id: p for p in lecture.gens}
    regles, derniers = charger_regles().evenements, cour.derniers_evenements.get(maison, {})

    def trop_tot(jours, *causes) -> bool:
        return any(c in derniers and tick - derniers[c] < _ticks_des_jours(jours) for c in causes)

    if not trop_tot(regles["jours_entre"], EVENEMENT_COMPLOT, EVENEMENT_VOL):
        for affaire in sorted(cour.affaires, key=lambda a: (a.tick, a.complot.identifiant)):
            complot = affaire.complot
            if (complot.maison == maison and affaire.reponse is None and complot.meneur in gens
                    and preuve(monde, maison, complot.meneur) is not None and affaire.issue in PRIS):
                cause = EVENEMENT_VOL if complot.sorte == VOLER else EVENEMENT_COMPLOT
                return cause, {"personne": complot.meneur, "autre": complot.cible, "affaire": complot.identifiant,
                               "noms": {i: affaire.noms[i] for i in (complot.meneur, complot.cible)}}
    if not trop_tot(regles["querelle_jours_entre"], EVENEMENT_QUERELLE):
        for un, autre in _rivalites_recentes(monde):
            if un in gens and autre in gens and lecture.gouvernant.id not in (un, autre):
                return EVENEMENT_QUERELLE, {"personne": un, "autre": autre, "affaire": None,
                                            "noms": {un: gens[un].nom, autre: gens[autre].nom}}
    return None


def tient(monde, maison, cause, attente) -> bool:
    """Vrai tant que qui est en cause, et pour une querelle les deux rivaux, est encore de la cour."""
    gens = {p.id for p in _cour.Lecture(monde, maison).gens}
    voulus = ("personne", "autre") if cause == EVENEMENT_QUERELLE else ("personne",)
    return all(attente[qui] in gens for qui in voulus)


def prix_pour_gagner(monde, maison, recettes=None) -> int:
    """Les florins qui gagnent celui qu'on a pris. `recettes` : `gages.recettes_du_mois`, à qui les lit déjà."""
    from sim import gages

    regles = charger_regles().reponses
    recettes = gages.recettes_du_mois(monde, maison) if recettes is None else recettes
    return max(regles["gagner_florins_au_moins"],
               math.ceil(regles["gagner_mois_de_recettes"] * recettes))


def refus_du_choix(monde, maison, attente, action, libres) -> str | None:
    """Pourquoi la maison ne peut pas faire cela de l'affaire qui attend ; `libres` : ses pièces que rien n'engage."""
    from sim import monnaie

    cause = EVENEMENT_QUERELLE if attente["affaire"] is None else EVENEMENT_COMPLOT
    if not tient(monde, maison, cause, attente):
        return "qui est en cause n'est plus à votre cour : l'affaire se clôt d'elle-même"
    if action == GAGNER:
        if siege_de_la_maison(monde, maison) is None:
            return "votre siège est hors de la carte : aucune pièce ne peut lui être comptée"
        prix = prix_pour_gagner(monde, maison)
        if libres < prix:
            return monnaie.refus_faute_de_pieces(prix, max(0.0, libres))
    return None


def rendu_par_le_voleur(monde, maison, affaire) -> float:
    """La part de ce qu'il a pris que le voleur rendrait, au plus ce que la bourse du siège porte encore."""
    from sim import monnaie

    lieu = siege_de_la_maison(monde, maison)
    if lieu is None or affaire is None:
        return 0.0
    cell_id, rang = lieu
    part = charger_regles().reponses["part_rendue"] * affaire.complot.florins
    return min(part, monnaie.monnaie_de(monde).bourses[cell_id][rang])


def _rendre(monde, maison, affaire) -> None:
    """Le voleur rend ce qu'il peut : de la bourse du siège au trésor."""
    from sim import monnaie

    rendu = rendu_par_le_voleur(monde, maison, affaire)
    if rendu > 0:
        etat = monnaie.monnaie_de(monde)
        cell_id, rang = siege_de_la_maison(monde, maison)
        etat.bourses[cell_id][rang] -= rendu
        monnaie.encaisser(etat, maison, monnaie.VOLS, rendu)


def trancher(monde, maison, attente, action, florins=0) -> None:
    """Fait des gens en cause ce que dit le choix ; `florins` : ce que coûte de les gagner, compté au dépôt (0 : ici)."""
    from sim import monnaie

    cour = _cour.cour_de(monde)
    gouvernant = _famille.gouvernant(monde, maison).id
    personne = attente["personne"]
    affaire = next((a for a in cour.affaires if a.complot.identifiant == attente["affaire"]), None)
    if action == GAGNER:
        monnaie.payer(monde, maison, florins or prix_pour_gagner(monde, maison), monnaie.DONS, *siege_de_la_maison(monde, maison))
    elif action in COMMENT:
        ecarter(monde, maison, personne, action, True)
    elif action == RENDRE:
        _rendre(monde, maison, affaire)
    elif action == RENVOYER:
        _conseil.quitter(_famille.famille_de(monde), personne)
    # Écarter pose ses souvenirs lui-même.
    if action not in COMMENT:
        for de, cause in souvenirs_d_un_choix(monde, maison, attente, action):
            _cour.retenir(monde, de, gouvernant, cause)
    if action in (GAGNER, PARDONNER):
        _gracier(monde, maison, personne)
    if attente["affaire"] is not None:
        _trancher_les_affaires(monde, maison, personne, action)
