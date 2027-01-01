"""La cour d'une maison : ce que chacun y pense de chacun, et les amitiés, les amours et les rivalités qui en naissent
(MODELE.md, « La cour »).

Une cour est faite des majeurs vivants de la maison et de ceux qui tiennent une charge à son conseil. Ce que l'un pense de
l'autre est une somme de causes nommées : les unes se lisent sur le monde et durent autant que leur état, les autres sont des
souvenirs datés qui s'usent jour après jour. `Lecture` les lit sans rien écrire ; `retenir` pose un souvenir ; `un_mois` vit
le mois d'une maison suivie (`famille_vie.avancer`).

Tout son hasard vient de `famille.tirage` et de `World.graine_de_la_famille`, jamais du générateur du monde. Un petit seigneur
mort sort du monde : un identifiant que `famille.personnes` ne connaît plus ne compte pas.

Les chiffres et les noms vivent dans `data/cour.toml` (niveau 2). `sim.famille_vie` et `sim.mariage` s'importent dans les
fonctions : ils posent des souvenirs et lisent ce module.
"""
from dataclasses import dataclass, field
import functools
import itertools
import math
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim import conseil as _conseil
from sim import famille as _famille
from sim import jauges as _jauges
from sim import succession as _succession
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField
from sim.ordres import OrdreInvalide, mot, nombre, table

_CHEMIN = Path(__file__).parents[1] / "data" / "cour.toml"
SOURCE = "cour"
# Les causes lues sur le monde.
ENFANT, PARENT, FRATRIE, CONJOINT, ECART = "enfant", "parent", "fratrie", "conjoint", "ecart_d_age"
SEMBLABLE, CONTRAIRE, CHARGE, SANS_CHARGE, PLACE, DROIT = "semblable", "contraire", "charge", "sans_charge", "place", "droit"
ETATS = (ENFANT, PARENT, FRATRIE, CONJOINT, ECART, SEMBLABLE, CONTRAIRE, CHARGE, SANS_CHARGE, PLACE, DROIT)
# Les souvenirs que le moteur pose.
TITRE_DONNE, CHARGE_REPRISE, TERRE_DONNEE = "titre_donne", "charge_reprise", "terre_donnee"
MARIAGE_ARRANGE, MESALLIANCE, NOCES, NAISSANCE = "mariage_arrange", "mesalliance", "noces", "naissance"
SILENCE_PAYE, DON, PROMESSE = "silence_paye", "don", "promesse"
GRACE, TRAHISON, ELOIGNEMENT, ARRESTATION = "grace", "trahison", "eloignement", "arrestation"
PROCHE_FRAPPE, INJUSTICE, RAISON_DONNEE, RAISON_REFUSEE = "proche_frappe", "injustice", "raison_donnee", "raison_refusee"
PROMESSE_TENUE, PROMESSE_ROMPUE = "promesse_tenue", "promesse_rompue"
ENTENTE, QUERELLE, INFIDELITE = "entente", "querelle", "infidelite"
SOUVENIRS = (TITRE_DONNE, CHARGE_REPRISE, TERRE_DONNEE, MARIAGE_ARRANGE, MESALLIANCE, NOCES, NAISSANCE, SILENCE_PAYE, DON,
             PROMESSE, PROMESSE_TENUE, PROMESSE_ROMPUE, ENTENTE, QUERELLE, INFIDELITE, GRACE, TRAHISON, ELOIGNEMENT,
             ARRESTATION, PROCHE_FRAPPE, INJUSTICE, RAISON_DONNEE, RAISON_REFUSEE)
AMITIE, AMOUR, RIVALITE = "amitie", "amour", "rivalite"
LIENS = (AMITIE, AMOUR, RIVALITE)
# Ce qu'un prince peut promettre.
UNE_CHARGE, UN_MARIAGE = "charge", "mariage"
PROMESSES = (UNE_CHARGE, UN_MARIAGE)
AMBITIEUX = "ambitieux"

_REGLES = ("borne", "ecart_libre", "ecart_au_plus", "rangs_qui_attendent")
_SOUVENIR = ("nom", "points", "annees", "borne")
_RENCONTRES = ("par_mois", "entente", "par_point", "au_moins", "au_plus", "traits", "scenes")
_PARTS_DES_RENCONTRES = ("par_mois", "entente", "au_moins", "au_plus")
_LIEN = ("noms", "seuil", "fin")
_EPOUX = ("evite", "fecondite_aime", "fecondite_evite")
_DON = ("mois_de_recettes", "florins_au_moins", "jours_entre")
_IA = ("neglige", "amer", "dons_au_tresor")


class CourInvalide(ValueError):
    """Une donnée de la cour que le monde refuse, avec le champ qu'elle nomme."""


# --- Les données ---------------------------------------------------------------------

def _entier(valeur, ou, minimum=0):
    if not isinstance(valeur, int) or isinstance(valeur, bool) or valeur < minimum:
        raise CourInvalide(f"{ou} : entier attendu, au moins {minimum}, reçu {valeur!r}")
    return valeur


def _noms(brute, ou) -> dict:
    table(brute, ou, _famille.SEXES)
    return {sexe: mot(brute[sexe], f"{ou}.{sexe}") for sexe in _famille.SEXES}


def _traits_connus(noms, ou):
    inconnus = set(noms) - set(_famille.regles_de_la_famille()["traits"])
    if inconnus:
        raise CourInvalide(f"{ou} : traits inconnus de data/famille.toml : {', '.join(sorted(map(str, inconnus)))}")


def _par_trait(brute, ou) -> dict:
    if not isinstance(brute, dict):
        raise CourInvalide(f"{ou} : une table de traits attendue")
    _traits_connus(brute, ou)
    return {trait: nombre(valeur, f"{ou}.{trait}") for trait, valeur in brute.items()}


def _lire_les_etats(brute) -> dict:
    table(brute, "etats", ETATS)
    etats = {}
    for cause in ETATS:
        ou = f"etats.{cause}"
        table(brute[cause], ou, ("noms", "points"))
        etats[cause] = {"noms": _noms(brute[cause]["noms"], f"{ou}.noms"),
                        "points": nombre(brute[cause]["points"], f"{ou}.points")}
    return etats


def _lire_les_souvenirs(brute) -> dict:
    table(brute, "souvenirs", SOUVENIRS)
    for cause in SOUVENIRS:
        ou = f"souvenirs.{cause}"
        table(brute[cause], ou, _SOUVENIR)
        mot(brute[cause]["nom"], f"{ou}.nom")
        nombre(brute[cause]["points"], f"{ou}.points")
        _entier(brute[cause]["annees"], f"{ou}.annees", 1)
        nombre(brute[cause]["borne"], f"{ou}.borne", 0)
    return brute


def _lire_les_rencontres(brute) -> dict:
    table(brute, "rencontres", _RENCONTRES)
    for champ in _PARTS_DES_RENCONTRES:
        if nombre(brute[champ], f"rencontres.{champ}", 0) > 1:
            raise CourInvalide(f"rencontres.{champ} : une part, au plus 1")
    if brute["au_moins"] > brute["au_plus"]:
        raise CourInvalide("rencontres.au_moins : au plus rencontres.au_plus")
    nombre(brute["par_point"], "rencontres.par_point", 0)
    table(brute["scenes"], "rencontres.scenes", (ENTENTE, QUERELLE))
    for cause, scenes in brute["scenes"].items():
        if not isinstance(scenes, list) or not scenes:
            raise CourInvalide(f"rencontres.scenes.{cause} : au moins une scène attendue")
        for scene in scenes:
            mot(scene, f"rencontres.scenes.{cause}")
    return {**brute, "traits": _par_trait(brute["traits"], "rencontres.traits")}


def _lire_les_liens(brute) -> dict:
    table(brute, "liens", LIENS)
    for sorte in LIENS:
        ou = f"liens.{sorte}"
        table(brute[sorte], ou, _LIEN)
        _noms(brute[sorte]["noms"], f"{ou}.noms")
        seuil, fin = (nombre(brute[sorte][champ], f"{ou}.{champ}") for champ in ("seuil", "fin"))
        # Un lien ne finit pas le jour où il naît.
        if (fin < seuil) if sorte == RIVALITE else (fin > seuil):
            raise CourInvalide(f"{ou}.fin : en deçà de {ou}.seuil")
    return brute


def _lire(document) -> SimpleNamespace:
    table(document, "cour", ("regles", "etats", "caracteres", "souvenirs", "rencontres", "liens", "epoux", "don", "promesse",
                             "ia"))
    regles = table(document["regles"], "regles", _REGLES)
    nombre(regles["borne"], "regles.borne", 0)
    for champ in ("ecart_libre", "ecart_au_plus", "rangs_qui_attendent"):
        _entier(regles[champ], f"regles.{champ}")
    epoux = table(document["epoux"], "epoux", _EPOUX)
    nombre(epoux["evite"], "epoux.evite")
    for champ in ("fecondite_aime", "fecondite_evite"):
        nombre(epoux[champ], f"epoux.{champ}", 0)
    don = table(document["don"], "don", _DON)
    nombre(don["mois_de_recettes"], "don.mois_de_recettes", 0)
    _entier(don["florins_au_moins"], "don.florins_au_moins")
    _entier(don["jours_entre"], "don.jours_entre", 1)
    promesse = table(document["promesse"], "promesse", ("jours", "quoi"))
    _entier(promesse["jours"], "promesse.jours", 1)
    table(promesse["quoi"], "promesse.quoi", PROMESSES)
    for quoi in PROMESSES:
        mot(promesse["quoi"][quoi], f"promesse.quoi.{quoi}")
    ia = table(document["ia"], "ia", _IA)
    if not isinstance(ia["neglige"], list):
        raise CourInvalide("ia.neglige : une liste de traits attendue")
    _traits_connus(ia["neglige"], "ia.neglige")
    nombre(ia["amer"], "ia.amer")
    nombre(ia["dons_au_tresor"], "ia.dons_au_tresor", 0)
    return SimpleNamespace(regles=regles, etats=_lire_les_etats(document["etats"]),
                           caracteres=_par_trait(document["caracteres"], "caracteres"),
                           souvenirs=_lire_les_souvenirs(document["souvenirs"]),
                           rencontres=_lire_les_rencontres(document["rencontres"]),
                           liens=_lire_les_liens(document["liens"]), epoux=epoux, don=don, promesse=promesse, ia=ia)


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : champs exacts, nombres finis, traits et promesses que le code connaît."""
    try:
        return _lire(document)
    except OrdreInvalide as erreur:
        raise CourInvalide(str(erreur)) from erreur


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    """`data/cour.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


# --- Ce que le monde garde -------------------------------------------------------------

@dataclass(frozen=True)
class Souvenir(_NoBadSpatialField):
    """Ce que l'un retient de l'autre : `points` le jour `debut`, rien le jour `fin` ; `scene` : ce qu'on en raconte."""

    cause: str
    points: float
    debut: int
    fin: int
    scene: str | None = None

    def __deepcopy__(self, memo):
        return self  # immuable : une copie du monde le partage

    def en_document(self) -> dict:
        return {cle: valeur for cle, valeur in vars(self).items() if valeur is not None}


@dataclass
class Cour:
    """`souvenirs` : de → vers → ses `Souvenir`, par cause ; `liens` : (a, b) triés → {sorte, depuis} ; `promesses` :
    personne → {de, maison, quoi, depuis} ; `dons` : personne → le tick du dernier.

    Ce que `sim.complot` y garde : `complots` : maison → son `Complot` ; `affaires` : les `Affaire` des complots finis ;
    `ecartes` : personne → {comment, maison, depuis, par} ; `enquetes` : maison → le tick où elle finit ; `evenements` :
    maison → l'affaire de cour qui attend sa réponse ; `derniers_evenements` : maison → {identifiant: tick} ;
    `complots_nes` : leur nombre, pour leur identifiant."""

    souvenirs: dict = field(default_factory=dict)
    liens: dict = field(default_factory=dict)
    promesses: dict = field(default_factory=dict)
    dons: dict = field(default_factory=dict)
    complots: dict = field(default_factory=dict)
    affaires: list = field(default_factory=list)
    ecartes: dict = field(default_factory=dict)
    enquetes: dict = field(default_factory=dict)
    evenements: dict = field(default_factory=dict)
    derniers_evenements: dict = field(default_factory=dict)
    complots_nes: int = 0

    def en_document(self) -> dict:
        document = {
            "souvenirs": {de: {vers: [s.en_document() for s in lus] for vers, lus in sorted(siens.items())}
                          for de, siens in sorted(self.souvenirs.items())},
            "liens": [{"un": un, "autre": autre, **lien} for (un, autre), lien in sorted(self.liens.items())],
            "promesses": {personne: dict(promesse) for personne, promesse in sorted(self.promesses.items())},
            "dons": dict(sorted(self.dons.items())),
            "complots": {maison: complot.en_document() for maison, complot in sorted(self.complots.items())},
            "affaires": [affaire.en_document() for affaire in self.affaires],
            "ecartes": {personne: dict(entree) for personne, entree in sorted(self.ecartes.items())},
            "enquetes": dict(sorted(self.enquetes.items())),
            "evenements": {maison: dict(attente) for maison, attente in sorted(self.evenements.items())},
            "derniers_evenements": {m: dict(sorted(lus.items())) for m, lus in sorted(self.derniers_evenements.items())},
            "complots_nes": self.complots_nes}
        return {cle: valeur for cle, valeur in document.items() if valeur}


def installer(monde) -> None:
    monde.cour = Cour()


def cour_de(monde) -> Cour | None:
    """None dans un monde construit à la main, où nul ne pense rien de personne."""
    return getattr(monde, "cour", None)


# --- Le temps ---------------------------------------------------------------------------

def _ticks_des_annees(annees) -> int:
    return annees * _constantes.CALENDAR_DAYS_PER_YEAR // _constantes.TICK_DURATION_DAYS


def _ticks_des_jours(jours) -> int:
    return math.ceil(jours / _constantes.TICK_DURATION_DAYS)


def _ce_qui_reste(souvenir, tick) -> float:
    """Les points d'un souvenir ce jour-là : ils s'usent à parts égales jusqu'à rien."""
    return souvenir.points * max(0, souvenir.fin - tick) / (souvenir.fin - souvenir.debut)


# --- La lecture -------------------------------------------------------------------------

def _s_opposent(un, autre, traits) -> bool:
    """Deux traits contraires, ou la qualité et le défaut d'un même domaine (`data/famille.toml`)."""
    ici, la = traits[un], traits[autre]
    return (ici.get("contraire") == autre or la.get("contraire") == un
            or ("domaine" in ici and ici.get("domaine") == la.get("domaine") and ici["sens"] != la["sens"]))


class Lecture:
    """La cour d'une maison à un instant, chaque chose lue une fois, sans rien écrire. `index` :
    `famille.index_des_enfants`, à qui le lit déjà. Elle ne survit pas à un changement des personnes ou du conseil."""

    def __init__(self, monde, maison, index=None):
        self.monde, self.maison, self.index = monde, maison, index
        self.famille, self.regles = _famille.famille_de(monde), charger_regles()

    @functools.cached_property
    def chef(self):
        return _famille.chef_de(self.monde, self.maison)

    @functools.cached_property
    def gouvernant(self):
        return None if self.chef is None else _famille.qui_gouverne(self.monde, self.maison, self.chef)

    @functools.cached_property
    def conseil(self) -> dict:
        """place → la personne qui la tient."""
        return _conseil.titulaires(self.monde, self.maison)

    @functools.cached_property
    def siegent(self) -> set:
        return {p.id for p in self.conseil.values()}

    def _majeur(self, individu) -> bool:
        return _famille.age(individu, self.monde.ticks_ecoules) >= _famille.regles_de_la_famille()["ages"]["majorite"]

    @functools.cached_property
    def gens(self) -> list:
        """Ceux de la cour, par identifiant."""
        ecartes = _famille.ecartes(self.monde)
        siens = (p for p in _famille.vivants(self.monde, self.maison) if self._majeur(p) and p.id not in ecartes)
        lus = {p.id: p for p in (*siens, *self.conseil.values())}
        return [lus[i] for i in sorted(lus)]

    @functools.cached_property
    def heritiers(self) -> list:
        """`(identifiant, titre)` des héritiers, du premier au dernier (`succession.ordre`)."""
        if self.chef is None:
            return []
        from sim.famille_vie import regles_des_jauges
        return _succession.ordre(self.monde, self.maison, regles_des_jauges(), self.index)

    @functools.cached_property
    def ordre(self) -> list:
        return [identifiant for identifiant, _titre in self.heritiers]

    @functools.cached_property
    def droit_qui_manque(self) -> float:
        """Les points du Droit de la maison sous son neutre."""
        from sim.famille_vie import regles_des_jauges
        regles_jauges = regles_des_jauges()
        droit = _jauges.etat(self.monde, self.maison, regles_jauges)[DROIT]
        return max(0, regles_jauges.jauges[DROIT]["neutre"] - droit)

    def _de_la_parente(self, qui, envers):
        """`(cause, combien)` de ce que le sang et le mariage font entre eux."""
        if qui.id in (envers.pere, envers.mere):
            yield ENFANT, 1
        if envers.id in (qui.pere, qui.mere):
            yield PARENT, 1
        if ((qui.pere is not None and qui.pere == envers.pere) or (qui.mere is not None and qui.mere == envers.mere)):
            yield FRATRIE, 1
        if envers.id in qui.conjoints:
            yield CONJOINT, 1
            tot, tard = sorted((qui.naissance, envers.naissance))
            ecart = _famille.annees_entre(tot, tard) - self.regles.regles["ecart_libre"]
            yield ECART, min(self.regles.regles["ecart_au_plus"], max(0, ecart))

    def _du_caractere(self, qui, envers):
        traits, comptes = _famille.regles_de_la_famille()["traits"], self.regles.caracteres
        siens, autres = ([t for t in p.traits if t in comptes] for p in (qui, envers))
        yield SEMBLABLE, len(set(siens) & set(autres))
        yield CONTRAIRE, len({frozenset((a, b)) for a in siens for b in autres if _s_opposent(a, b, traits)})

    def _du_rang(self, qui, envers):
        """Ce que les charges, les héritiers et le Droit font envers qui gouverne, le chef et ceux qui passent devant."""
        if self.gouvernant is not None and envers.id == self.gouvernant.id:
            if qui.id in self.siegent:
                yield CHARGE, 1
            elif (qui.sexe == _famille.HOMME and self._majeur(qui)
                    and qui.id in self.ordre[:self.regles.regles["rangs_qui_attendent"]]):
                yield SANS_CHARGE, 1
        if self.chef is None:
            return
        if AMBITIEUX in qui.traits and qui.id in self.ordre:
            if envers.id == self.chef.id or envers.id in self.ordre[:self.ordre.index(qui.id)]:
                yield PLACE, 1
        if (envers.id == self.chef.id and self.droit_qui_manque
                and _famille.du_sang(self.famille, self.maison, self.chef, qui)):
            yield DROIT, self.droit_qui_manque

    def raisons(self, de, vers, rang=True) -> list:
        """`[{cause, nom, points, depuis, fin}]` de ce que `de` pense de `vers`, sans ce qui ne pèse rien. `depuis` et `fin` :
        les ticks d'un souvenir, None pour ce qui se lit sur le monde. `rang` : faux pour taire ce qui tient aux charges, aux
        héritiers et au Droit, quand on juge quelqu'un qui n'est pas encore le chef."""
        qui, envers = self.famille.personnes.get(de), self.famille.personnes.get(vers)
        if qui is None or envers is None or de == vers or qui.mort is not None or envers.mort is not None:
            return []
        lues = []

        def lue(cause, nom, points, depuis=None, fin=None):
            if points:
                lues.append({"cause": cause, "nom": nom, "points": points, "depuis": depuis, "fin": fin})

        for cause, combien in (*self._de_la_parente(qui, envers), *self._du_caractere(qui, envers),
                               *(self._du_rang(qui, envers) if rang else ())):
            etat = self.regles.etats[cause]
            lue(cause, etat["noms"][envers.sexe], etat["points"] * combien)
        traits = _famille.regles_de_la_famille()["traits"]
        for trait in envers.traits:
            if trait in self.regles.caracteres:
                lue(trait, traits[trait]["noms"][envers.sexe], self.regles.caracteres[trait])
        cour, tick = cour_de(self.monde), self.monde.ticks_ecoules
        for souvenir in (() if cour is None else cour.souvenirs.get(de, {}).get(vers, ())):
            nom = souvenir.scene or self.regles.souvenirs[souvenir.cause]["nom"]
            lue(souvenir.cause, nom, _ce_qui_reste(souvenir, tick), souvenir.debut, souvenir.fin)
        return lues

    def total(self, raisons) -> float:
        """La somme de ces causes, dans la borne."""
        borne = self.regles.regles["borne"]
        return min(borne, max(-borne, math.fsum(r["points"] for r in raisons)))

    def opinion(self, de, vers, rang=True) -> float:
        return self.total(self.raisons(de, vers, rang))


# --- Les souvenirs ----------------------------------------------------------------------

def _vivant(famille, identifiant) -> bool:
    individu = famille.personnes.get(identifiant)
    return individu is not None and individu.mort is None


def _une_fois_repose(cour, de, vers, cause, tick) -> tuple:
    """`(ce qui reste de ce souvenir, ce qu'il vaudrait reposé ce jour-là)`, dans sa borne."""
    regle = charger_regles().souvenirs[cause]
    reste = sum(_ce_qui_reste(s, tick) for s in cour.souvenirs.get(de, {}).get(vers, ()) if s.cause == cause)
    return reste, min(regle["borne"], max(-regle["borne"], reste + regle["points"]))


def apport(monde, de, vers, cause) -> float:
    """Ce que `retenir` ajouterait aujourd'hui à ce que `de` pense de `vers`, sans rien écrire."""
    cour, famille = cour_de(monde), _famille.famille_de(monde)
    if cour is None or de == vers or not (_vivant(famille, de) and _vivant(famille, vers)):
        return 0
    reste, points = _une_fois_repose(cour, de, vers, cause, monde.ticks_ecoules)
    return points - reste


def retenir(monde, de, vers, cause, scene=None) -> None:
    """`de` garde de `vers` ce souvenir : ses points s'ajoutent à ce qui reste du même, sans dépasser la borne, et il repart
    pour toute sa durée."""
    cour = cour_de(monde)
    if cour is None or de == vers:
        return
    famille = _famille.famille_de(monde)
    if not (_vivant(famille, de) and _vivant(famille, vers)):
        return
    regle, tick = charger_regles().souvenirs[cause], monde.ticks_ecoules
    lus = cour.souvenirs.get(de, {}).get(vers, ())
    _reste, points = _une_fois_repose(cour, de, vers, cause, tick)
    neuf = Souvenir(cause, points, tick, tick + _ticks_des_annees(regle["annees"]), scene)
    cour.souvenirs.setdefault(de, {})[vers] = tuple(
        sorted((*(s for s in lus if s.cause != cause), neuf), key=lambda s: s.cause))


def _effacer(cour, de, vers, cause) -> None:
    siens = cour.souvenirs.get(de, {})
    gardes = tuple(s for s in siens.get(vers, ()) if s.cause != cause)
    if gardes:
        siens[vers] = gardes
    else:
        siens.pop(vers, None)
    if not siens:
        cour.souvenirs.pop(de, None)


def _oublier(monde, cour) -> None:
    """Ce qui est à un mort ou à un absent sort du monde ; les promesses d'une maison que rien ne suit plus aussi. Les
    souvenirs d'un vivant s'oublient au mois de sa maison (`_oublier_les_souvenirs`)."""
    famille = _famille.famille_de(monde)
    for de in [de for de in cour.souvenirs if not _vivant(famille, de)]:
        del cour.souvenirs[de]
    cour.liens = {paire: lien for paire, lien in cour.liens.items()
                  if all(_vivant(famille, i) for i in paire) and _une_cour_les_reunit(monde, famille, paire)}
    cour.promesses = {i: p for i, p in cour.promesses.items() if _vivant(famille, i) and p["maison"] in famille.suivies}
    cour.dons = {i: tick_du_don for i, tick_du_don in cour.dons.items() if _vivant(famille, i)}
    from sim import complot
    complot.oublier(monde, cour)


def _une_cour_les_reunit(monde, famille, paire) -> bool:
    """Faux pour deux personnes sans cour commune dont aucune ne vit dans une maison suivie : nul mois ne le verrait."""
    un, autre = (famille.personnes[i] for i in paire)
    return un.maison in famille.suivies or autre.maison in famille.suivies or not cours_de(monde, un).isdisjoint(cours_de(monde, autre))


def _oublier_les_souvenirs(lecture, cour) -> None:
    """Les souvenirs finis des gens de la maison et de sa cour, et ceux qu'ils ont d'un mort, sortent du monde."""
    famille, tick = lecture.famille, lecture.monde.ticks_ecoules
    for de in sorted({*famille.membres.get(lecture.maison, ()), *(p.id for p in lecture.gens)}):
        siens = cour.souvenirs.pop(de, None)
        if siens is None:
            continue
        gardes = {vers: tuple(s for s in lus if s.fin > tick) for vers, lus in siens.items() if _vivant(famille, vers)}
        gardes = {vers: lus for vers, lus in gardes.items() if lus}
        if gardes:
            cour.souvenirs[de] = gardes


# --- Le mois ----------------------------------------------------------------------------

def _juger_les_promesses(monde, cour, maison) -> None:
    """Tenue dès que la personne a ce qu'on lui a promis, oubliée au bout du délai ; elle tombe quand qui l'a faite ne
    gouverne plus."""
    siennes = sorted(i for i, p in cour.promesses.items() if p["maison"] == maison)
    if not siennes:
        return
    famille, tick = _famille.famille_de(monde), monde.ticks_ecoules
    gouvernant = _famille.gouvernant(monde, maison)
    siegent = {p.id for p in _conseil.titulaires(monde, maison).values()}
    delai = _ticks_des_jours(charger_regles().promesse["jours"])
    for personne in siennes:
        promesse = cour.promesses[personne]
        de = promesse["de"]
        tombee = gouvernant is None or gouvernant.id != de
        individu = famille.personnes.get(personne)
        if individu is None:
            del cour.promesses[personne]
            continue
        tenue = personne in siegent if promesse["quoi"] == UNE_CHARGE else bool(individu.conjoints)
        if not (tombee or tenue or tick - promesse["depuis"] >= delai):
            continue
        del cour.promesses[personne]
        _effacer(cour, personne, de, PROMESSE)
        if not tombee:
            retenir(monde, personne, de, PROMESSE_TENUE if tenue else PROMESSE_ROMPUE)


def _une_rencontre(lecture) -> None:
    """Deux personnes de la cour passent un moment : ce qu'elles pensent déjà l'une de l'autre et leurs caractères disent
    s'il est bon."""
    monde, regles, gens = lecture.monde, lecture.regles.rencontres, lecture.gens
    if len(gens) <= 1:
        return

    def tirer(mot_du_tirage, *cles) -> float:
        return _famille.tirage(monde.graine_de_la_famille, SOURCE, mot_du_tirage, lecture.maison, *cles, monde.ticks_ecoules)

    if tirer("rencontre") >= regles["par_mois"]:
        return
    premier, second = int(tirer("premier") * len(gens)), int(tirer("second") * (len(gens) - 1))
    un, autre = gens[premier], gens[second + (second >= premier)]
    avis = (lecture.opinion(un.id, autre.id), lecture.opinion(autre.id, un.id))
    chance = (regles["entente"] + regles["par_point"] * sum(avis) / len(avis)
              + sum(regles["traits"].get(t, 0) for p in (un, autre) for t in p.traits))
    chance = min(regles["au_plus"], max(regles["au_moins"], chance))
    cause = ENTENTE if tirer("entente", un.id, autre.id) < chance else QUERELLE
    scenes = regles["scenes"][cause]
    scene = scenes[int(tirer("scene", un.id, autre.id) * len(scenes))]
    retenir(monde, un.id, autre.id, cause, scene)
    retenir(monde, autre.id, un.id, cause, scene)


def cours_de(monde, individu) -> set:
    """Les maisons à la cour desquelles il vit : la sienne, et celle de son suzerain s'il y tient une charge."""
    from sim.famille_vie import index_du_registre

    fiche = index_du_registre(monde).get(individu.maison)
    cours = {individu.maison}
    if fiche is not None and fiche.suzerain is not None:
        if any(p.id == individu.id for p in _conseil.titulaires(monde, fiche.suzerain).values()):
            cours.add(fiche.suzerain)
    return cours


def _defaire_les_liens(lecture, cour) -> set:
    """Finit les liens que leurs opinions ne portent plus, entre gens de cette cour, et ceux des siens avec quelqu'un
    qu'aucune cour ne réunit plus à eux ; rend leurs paires."""
    monde, liens = lecture.monde, lecture.regles.liens
    ici = {p.id for p in lecture.gens}
    siens = ici.union(lecture.famille.membres.get(lecture.maison, ()))
    finis = set()
    for paire, lien in sorted(lu for lu in cour.liens.items() if not siens.isdisjoint(lu[0])):
        un, autre = paire
        if un in ici and autre in ici:
            avis = (lecture.opinion(un, autre), lecture.opinion(autre, un))
            fin = liens[lien["sorte"]]["fin"]
            fini = max(avis) > fin if lien["sorte"] == RIVALITE else min(avis) < fin
        else:
            # Un petit seigneur peut sortir du monde entre l'oubli du jour et le mois de cette maison.
            deux = [lecture.famille.personnes.get(i) for i in paire]
            fini = None in deux or cours_de(monde, deux[0]).isdisjoint(cours_de(monde, deux[1]))
        if fini:
            finis.add(paire)
    cour.liens = {paire: lien for paire, lien in cour.liens.items() if paire not in finis}
    return finis


def _peuvent_s_aimer(famille, un, autre) -> bool:
    """Un homme et une femme, époux ou sans proche parenté."""
    from sim.mariage import trop_proches

    return un.sexe != autre.sexe and (autre.id in un.conjoints or not trop_proches(famille, un, autre))


def _sorte_du_lien(lecture, un, autre) -> str | None:
    """Le lien que leurs opinions font naître entre eux, ou None."""
    liens = lecture.regles.liens
    avis = (lecture.opinion(un.id, autre.id), lecture.opinion(autre.id, un.id))
    if max(avis) <= liens[RIVALITE]["seuil"]:
        return RIVALITE
    if min(avis) < min(liens[AMITIE]["seuil"], liens[AMOUR]["seuil"]):
        return None
    sorte = AMOUR if _peuvent_s_aimer(lecture.famille, un, autre) else AMITIE
    return sorte if min(avis) >= liens[sorte]["seuil"] else None


def _nouer_les_liens(lecture, cour, finis) -> None:
    """Les liens qui naissent dans la cour ; une paire qui vient d'en perdre un attend le mois suivant. Un amour hors
    mariage blesse l'époux de chacun."""
    from sim.famille_vie import _noter

    monde, tick = lecture.monde, lecture.monde.ticks_ecoules
    for un, autre in itertools.combinations(lecture.gens, len(_famille.SEXES)):
        paire = (un.id, autre.id)
        if paire in cour.liens or paire in finis:
            continue
        sorte = _sorte_du_lien(lecture, un, autre)
        if sorte is None:
            continue
        cour.liens[paire] = {"sorte": sorte, "depuis": tick}
        _noter(lecture.famille, tick, sorte, lecture.maison, un.id, autre.id, noms=[un.nom, autre.nom])
        if sorte == AMOUR and autre.id not in un.conjoints:
            for epoux in (*un.conjoints, *autre.conjoints):
                retenir(monde, epoux, un.id, INFIDELITE)
                retenir(monde, epoux, autre.id, INFIDELITE)


def un_mois(monde, maison, index=None, oublier=True) -> bool:
    """Le mois de la cour d'une maison suivie : l'oubli, les promesses, une rencontre, les liens, les complots. `oublier` :
    faux pour les maisons suivantes du même jour, l'oubli valant pour le monde entier. Vrai quand les personnes du monde ont
    changé."""
    from sim import complot

    cour = cour_de(monde)
    if cour is None:
        return False
    if oublier:
        _oublier(monde, cour)
    _juger_les_promesses(monde, cour, maison)
    lecture = Lecture(monde, maison, index)
    _oublier_les_souvenirs(lecture, cour)
    _une_rencontre(lecture)
    _nouer_les_liens(lecture, cour, _defaire_les_liens(lecture, cour))
    return complot.un_mois(lecture)


# --- Les époux --------------------------------------------------------------------------

def facteur_des_epoux_au_plus() -> float:
    """Le plus grand facteur que `facteur_des_epoux` puisse rendre : qui tire au-dessus n'a pas à lire d'opinion."""
    epoux = charger_regles().epoux
    return max(1, epoux["fecondite_aime"], epoux["fecondite_evite"])


def facteur_des_epoux(monde, femme, mari) -> float:
    """Par combien ce que deux époux pensent l'un de l'autre multiplie leur chance d'avoir un enfant."""
    cour = cour_de(monde)
    if cour is None:
        return 1
    regles = charger_regles().epoux
    lien = cour.liens.get(tuple(sorted((femme.id, mari.id))))
    if lien is not None and lien["sorte"] == AMOUR:
        return regles["fecondite_aime"]
    lecture = Lecture(monde, femme.maison)
    if any(lecture.opinion(de, vers) <= regles["evite"] for de, vers in ((femme.id, mari.id), (mari.id, femme.id))):
        return regles["fecondite_evite"]
    return 1
