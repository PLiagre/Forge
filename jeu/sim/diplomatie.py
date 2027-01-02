"""L'opinion et les alliances : ce qu'un pays pense d'un autre, et ce que les pays se promettent.

L'opinion est une somme de raisons nommées : celles qui valent tant qu'un fait dure (une alliance, une terre
disputée, un voisin plus fort), lues sur le monde, et les souvenirs d'un acte (`Souvenir`), qui s'effacent jour
après jour. Le monde ne garde que les souvenirs : l'opinion elle-même se relit.

Une alliance lie deux pays : l'un attaqué, l'autre est appelé aux armes. Une garantie ne lie que celui qui la
donne. Le pays appelé vient (`sim.guerre.Guerre.allies`) ou manque à sa parole, et le paie. Chaque geste est une
intention (`sim/intentions.py`) que le joueur et l'IA (`sim/diplomatie_ia.py`) déposent par le même chemin ; ce
module dit pourquoi il se refuse et ce qu'il écrit au monde. Les chiffres vivent dans `data/diplomatie.toml`
(niveau 2), les alliances de 1400 dans `data/guerres-1400.json`.

Seuls traitent les pays que le registre nomme (`Lecture.traite`) : un vassal suit son suzerain, et une maison
plausible n'a pas de chancellerie. Ce qu'un vassal pense de son suzerain est l'affaire de `sim.vassalite`.
"""
from collections.abc import KeysView
from dataclasses import dataclass, replace
import functools
import math
import operator
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim import empire as _empire
from sim import famille as _famille
from sim import foncier as _foncier
from sim import guerre as _guerre
from sim import jauges as _jauges
from sim import monnaie as _monnaie
from sim import ordres as _ordres
from sim import papes as _papes
from sim import tenures as _tenures
from sim import vassalite as _vassalite
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField
from sim.raisons import REGLE_OFFENSE, Raison, _la_premiere_raison, camps, chaine, couples, en_conflit, ensembles, treve_entre

_CHEMIN = Path(__file__).parents[1] / "data" / "diplomatie.toml"
_BORNE = 100
SCEAU, RENOM, DROIT = "sceau", "renom", "droit"

ALLIANCE, GARANTIE, APPEL = "alliance", "garantie", "appel"
# Les demandes d'un marché de terre : acheter la sienne à un pays, ou lui vendre une des siennes.
MARCHES = (_foncier.ACHAT, _foncier.VENTE)
EN_ATTENTE, ACCEPTEE, REFUSEE, SANS_REPONSE = "en_attente", "acceptee", "refusee", "sans_reponse"
REGLE_ALLIANCE, REGLE_GARANTIE = "alliance_juree", "garantie_donnee"
REGLE_RUPTURE, REGLE_RETRAIT = "alliance_rompue", "guerre_quittee"
_TEXTES = {
    REGLE_ALLIANCE: "Chacun vient quand l'autre est attaqué.",
    REGLE_GARANTIE: "Ce pays vient quand l'autre est attaqué.",
    REGLE_RUPTURE: "Une alliance rompue : on n'attaque pas un allié de la veille.",
    REGLE_RETRAIT: "Ce pays a quitté la guerre et n'y revient pas.",
}

CADEAU, APPEL_HONORE, APPEL_REFUSE, APPEL_DECLINE = "cadeau", "appel_honore", "appel_refuse", "appel_decline"
ALLIANCE_ROMPUE, GUERRE_ABANDONNEE = "alliance_rompue", "guerre_abandonnee"
GUERRE_DECLAREE, GUERRE_VOISINE, PLACE_PRISE = "guerre_declaree", "guerre_voisine", "place_prise"
TERRE_CEDEE, CONQUETE_VOISINE = "terre_cedee", "conquete_voisine"
PAIX_DE_L_EMPIRE, PAIX_DU_CHEF = "paix_de_l_empire", "paix_du_chef"
TERRE_VENDUE, BANQUEROUTE = "terre_vendue", "banqueroute"
# Ce qu'un vassal retient de son suzerain, puis ce qu'un prince retient de qui lui a pris un vassal.
ACCORD, BATI_CHEZ_LUI, PRIVILEGE_REPRIS = "accord", "bati_chez_lui", "privilege_repris"
VASSAL_ABSORBE, REVOLTE_MATEE, HOMMAGE_DETOURNE = "vassal_absorbe", "revolte_matee", "hommage_detourne"
# Ce qu'un vassal ou un voisin retient d'une réponse à une requête (`sim.requetes`).
FAVEUR, DEMANDE_REFUSEE = "faveur", "demande_refusee"
# Une terre prise à qui la tenait sans droit, puis ce que laissent les intrigues (`sim.intrigue`).
CONQUETE_DE_DROIT = "conquete_de_droit"
INTRIGUE_DECOUVERTE, INTRIGUE_DENONCEE, AGENT_SURPRIS = "intrigue_decouverte", "intrigue_denoncee", "agent_surpris"
BROUILLE, APPUI_ETRANGER = "brouille", "appui_etranger"
# Ce que laissent un titre demandé et l'élection d'un empereur (`sim.empire`).
TITRE_ACCORDE, TITRE_REFUSE, TITRE_ENVIE = "titre_accorde", "titre_refuse", "titre_envie"
VOIX_DONNEE, VOIX_REFUSEE = "voix_donnee", "voix_refusee"

# Ce qui met fin à une promesse : l'un la reprend, manque à l'appel ou quitte la guerre ; ou les faits la défont.
FIN_ROMPUE, FIN_REFUS, FIN_RETRAIT = "rompue", "appel_refuse", "guerre_quittee"
FIN_GUERRE, FIN_DEUX_CAMPS, FIN_HOMMAGE, FIN_SANS_TERRE = "en_guerre", "deux_camps", "hommage", "sans_terre"

RAISONS = ("alliance", "mariage", "protection", "vassalite", "ami_d_un_proche", "meme_ensemble", "ennemi_commun", "renom",
           "autre_foi", "autre_obedience", "excommunie", "voisin_plus_fort", "terre_disputee", "revendication_faite", "revendication_subie",
           "place_perdue", "ami_de_l_ennemi", "guerre")
SOUVENIRS = (CADEAU, APPEL_HONORE, APPEL_REFUSE, APPEL_DECLINE, ALLIANCE_ROMPUE, GUERRE_ABANDONNEE, GUERRE_DECLAREE,
             GUERRE_VOISINE, PLACE_PRISE, TERRE_CEDEE, CONQUETE_VOISINE, PAIX_DE_L_EMPIRE, PAIX_DU_CHEF, TERRE_VENDUE,
             BANQUEROUTE, ACCORD, BATI_CHEZ_LUI, PRIVILEGE_REPRIS, VASSAL_ABSORBE, REVOLTE_MATEE, FAVEUR, DEMANDE_REFUSEE, HOMMAGE_DETOURNE,
             CONQUETE_DE_DROIT, INTRIGUE_DECOUVERTE, INTRIGUE_DENONCEE, AGENT_SURPRIS, BROUILLE, APPUI_ETRANGER, TITRE_ACCORDE, TITRE_REFUSE,
             TITRE_ENVIE, VOIX_DONNEE, VOIX_REFUSEE)
_SECTIONS = {
    "gestes": ("cadeau_florins", "cadeau_minimum", "cadeau_jours", "alliance_sceau", "garantie_sceau",
               "jours_pour_repondre", "demandes_gardees_jours", "rupture_renom", "rupture_treve_annees", "refus_renom",
               "retrait_renom", "retrait_treve_annees", "empire_droit"),
    "alliance": ("engagement", "opinion", "menace_commune", "forces", "eloignement", "jours_libres",
                 "eloignement_maximum", "alliances", "alliances_de_l_autre", "guerres", "ennemi_d_un_proche"),
    "appel": ("parole_en_defense", "parole_en_attaque", "opinion", "opinion_de_l_ennemi", "forces", "eloignement",
              "jours_libres", "eloignement_maximum", "guerres", "ami_de_l_ennemi", "sans_pieces"),
    "ia": ("opinion_qui_retient", "rapport_pour_attaquer", "rapport_d_une_proie", "annees_de_paix_d_une_proie", "mois_entre_presents",
           "droit_pour_rompre_la_paix", "opinion_pour_rompre", "appel_pour_quitter", "opinion_pour_proposer",
           "opinion_pour_garantir", "alliances_au_plus", "garanties_au_plus", "jours_entre_demandes"),
    "noms": ("engagement", "opinion", "opinion_de_l_ennemi", "menace_commune", "forces", "eloignement", "alliances",
             "guerres", "ennemi_d_un_proche", "parole_en_defense", "parole_en_attaque", "ami_de_l_ennemi", "sans_pieces"),
    "retenues": ("alliance", "treve", "suzerain", "guerre", "distance", "opinion", "forces", "defenseurs", "droit", "paix"),
}
_MOTS = ("noms", "retenues")
# Des jours, des années et des comptes : entiers, au moins un.
_ENTIERS = {("gestes", "cadeau_jours"), ("gestes", "jours_pour_repondre"), ("gestes", "demandes_gardees_jours"),
            ("gestes", "rupture_treve_annees"), ("gestes", "retrait_treve_annees"), ("ia", "annees_de_paix_d_une_proie"),
            ("ia", "alliances_au_plus"), ("ia", "garanties_au_plus"), ("ia", "jours_entre_demandes"), ("ia", "mois_entre_presents")}


class DiplomatieInvalide(ValueError):
    """Une donnée de la diplomatie que le monde refuse, avec le champ qu'elle nomme."""


# --- Les données ------------------------------------------------------------------

def _nombre(valeur, ou):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
        raise DiplomatieInvalide(f"{ou} : nombre fini attendu, reçu {valeur!r}")
    return valeur


def _entier(valeur, ou):
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 1:
        raise DiplomatieInvalide(f"{ou} : entier au moins égal à 1 attendu, reçu {valeur!r}")
    return valeur


def _nom(valeur, ou):
    if not isinstance(valeur, str) or not valeur.strip():
        raise DiplomatieInvalide(f"{ou} : un nom attendu, reçu {valeur!r}")
    return valeur


def _lire_les_poids(document, section, regles, champs) -> dict:
    """regle → son nom et ses nombres, dans l'ordre du code : celui où le joueur les lit."""
    brutes = document.get(section)
    if not isinstance(brutes, dict) or set(brutes) != set(regles):
        raise DiplomatieInvalide(f"{section} : {', '.join(regles)} attendus")
    lues = {}
    for regle in regles:
        brute, ou = brutes[regle], f"{section}.{regle}"
        if not isinstance(brute, dict) or set(brute) != {"nom", *champs}:
            raise DiplomatieInvalide(f"{ou} : nom, {', '.join(champs)} attendus")
        _nom(brute["nom"], f"{ou}.nom")
        for champ in champs:
            (_entier if champ == "annees" else _nombre)(brute[champ], f"{ou}.{champ}")
        if "au_plus" in champs and brute["au_plus"] < abs(brute["points"]):
            raise DiplomatieInvalide(f"{ou}.au_plus : au moins {abs(brute['points'])} attendu")
        lues[regle] = SimpleNamespace(**brute)
    return lues


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : sections et champs exacts, nombres finis, durées entières, mots non vides."""
    if not isinstance(document, dict) or set(document) != {"raisons", "souvenirs", *_SECTIONS}:
        raise DiplomatieInvalide(f"sections {sorted(('raisons', 'souvenirs', *_SECTIONS))} attendues")
    for section, champs in _SECTIONS.items():
        brute = document[section]
        if not isinstance(brute, dict) or set(brute) != set(champs):
            raise DiplomatieInvalide(f"{section} : champs {sorted(champs)} attendus")
        for champ, valeur in brute.items():
            lire = _nom if section in _MOTS else _entier if (section, champ) in _ENTIERS else _nombre
            lire(valeur, f"{section}.{champ}")
    return SimpleNamespace(raisons=_lire_les_poids(document, "raisons", RAISONS, ("points",)),
                           souvenirs=_lire_les_poids(document, "souvenirs", SOUVENIRS, ("points", "annees", "au_plus")),
                           **{section: document[section] for section in _SECTIONS})


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    return lire_regles(lire_toml(_CHEMIN))


def _ticks(jours) -> int:
    return math.ceil(jours / _constantes.TICK_DURATION_DAYS)


# --- Ce que le monde garde ----------------------------------------------------------

@dataclass(frozen=True)
class Alliance(_NoBadSpatialField):
    """Ce que deux pays se sont promis : une alliance, `a` et `b` triés, ou la garantie que `a` donne à `b`."""

    a: str
    b: str
    sorte: str
    debut: int
    raison: Raison | None = None

    def en_document(self) -> dict:
        return {"maisons": [self.a, self.b], "sorte": self.sorte, "debut": self.debut,
                "raison": None if self.raison is None else self.raison.en_document()}


@dataclass(frozen=True)
class Souvenir(_NoBadSpatialField):
    """Ce que `de` retient d'un acte de `vers` : `points` au tick `debut`, puis de moins en moins jusqu'à `fin`."""

    de: str
    vers: str
    regle: str
    points: float
    debut: int
    fin: int

    def reste(self, tick) -> float:
        return self.points * (self.fin - tick) / (self.fin - self.debut) if tick < self.fin else 0.0

    def en_document(self) -> dict:
        return {"de": self.de, "vers": self.vers, "regle": self.regle, "points": self.points, "debut": self.debut,
                "fin": self.fin}


@dataclass(frozen=True)
class Demande(_NoBadSpatialField):
    """Ce que `de` demande à `a` : son alliance, de venir à la guerre `guerre`, de recevoir son hommage, de conclure le marché
    d'une `terre`, `{cell_id, florins, rachat}`, ou un `titre`, `{titre, florins}`. `reponse` : `{tick, total, raisons}`, ce qu'elle a
    pesé pour l'IA, None tant qu'elle attend."""

    identifiant: int
    sorte: str
    de: str
    a: str
    tick: int
    guerre: int | None = None
    etat: str = EN_ATTENTE
    reponse: dict | None = None
    terre: dict | None = None
    titre: dict | None = None

    def en_document(self) -> dict:
        document = {"identifiant": self.identifiant, "sorte": self.sorte, "de": self.de, "a": self.a, "tick": self.tick,
                    "guerre": self.guerre, "etat": self.etat, "reponse": None if self.reponse is None else dict(self.reponse),
                    "terre": None if self.terre is None else dict(self.terre)}
        return document if self.titre is None else {**document, "titre": dict(self.titre)}


# --- Lire le monde ------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _religions() -> dict:
    """maison → la foi de la première puissance, ou de la terre de départ, sur laquelle elle règne."""
    from sim.maisons import charger_maisons
    from sim.pays_servis import tete_de_puissance
    from sim.puissances import charger_table
    from sim.seigneuries import charger_seigneuries, identifiant_de_seigneurie
    maisons, lues = charger_maisons(), {}
    for puissance in sorted(charger_table().puissances, key=lambda p: p.id):
        lues.setdefault(tete_de_puissance(puissance.id, maisons), puissance.religion)
    for terre in charger_seigneuries():
        lues[identifiant_de_seigneurie(terre.id)] = terre.religion
    return lues


def _jours_depuis(monde, depart) -> dict:
    """cell_id → les jours de marche d'une armée depuis cette cellule, par la terre. Gardés au monde : ni les routes
    ni le relief ne changent."""
    gardes = vars(monde).setdefault("_jours_de_marche", {})
    if depart not in gardes:
        from sim.convois import _plus_court
        vitesse = _guerre.charger_regles().vitesse_marche_km_par_jour
        gardes[depart] = {cid: math.ceil(km / vitesse)
                          for cid, km in _plus_court(monde, depart, facteur=_guerre._allure).items()}
    return gardes[depart]


def une_fois(lire):
    """Une lecture par arguments, gardée le temps de la `Lecture`."""
    nom = lire.__name__

    @functools.wraps(lire)
    def lue(self, *arguments):
        gardees = self._gardees.setdefault(nom, {})
        if arguments not in gardees:
            gardees[arguments] = lire(self, *arguments)
        return gardees[arguments]
    return lue


class Lecture:
    """Le monde d'un instant lu pour la diplomatie : les liens, les guerres, les voisins et les forces de chaque pays.

    Rien n'y est lu avant d'être demandé, ni relu ensuite : une `Lecture` ne survit pas à un changement du monde.
    """

    def __init__(self, monde, par_id=None, regles=None, regles_de_guerre=None):
        self.monde, self.tick, self._gardees = monde, monde.ticks_ecoules, {}
        self.par_id = _tenures.registre(monde).par_id if par_id is None else par_id
        self.regles = charger_regles() if regles is None else regles
        self.regles_de_guerre = _guerre.charger_regles() if regles_de_guerre is None else regles_de_guerre

    # Qui est qui.

    @une_fois
    def chaine(self, maison) -> tuple:
        """La maison, puis ses suzerains."""
        return tuple(chaine(self.monde, self.par_id, maison))

    @functools.cached_property
    def _registre(self) -> SimpleNamespace:
        return _tenures.registre(self.monde)

    def tete(self, maison) -> str:
        """La tête du pays de la maison ; une maison hors du registre est la sienne."""
        return self._registre.tetes.get(maison, maison)

    def traite(self, maison) -> bool:
        """Vrai pour la tête d'un pays que le registre nomme."""
        return _tenures.traite(self._registre, maison)

    @property
    def pays(self) -> tuple:
        """Les pays qui traitent et tiennent encore un lieu, dans l'ordre du registre."""
        return self._terres.pays

    def lies(self, une, autre) -> bool:
        """Vrai si l'hommage lie l'une à l'autre."""
        return une in self.chaine(autre) or autre in self.chaine(une)

    def du_meme_suzerain(self, une, autre) -> bool:
        return next(reversed(self.chaine(une))) == next(reversed(self.chaine(autre)))

    @une_fois
    def ensembles(self, maison) -> frozenset:
        return frozenset(ensembles(self.monde, self.chaine(maison)))

    @une_fois
    def renom(self, maison) -> float:
        return _jauges.etat(self.monde, maison, self._regles_des_jauges)[RENOM]

    @functools.cached_property
    def _regles_des_jauges(self):
        return _jauges.charger_regles()

    # Les terres et les forces.

    @functools.cached_property
    def _terres(self) -> SimpleNamespace:
        return _tenures.terres(self.monde)

    @property
    def tenants(self) -> dict:
        """cell_id → le pays qui en tient le bourg."""
        return self._terres.maitres

    @functools.cached_property
    def _propres(self) -> dict:
        """maison → les habitants de ses propres lieux, ses soldats comptés chez eux."""
        cellules, propres = self.monde.cells, {}
        for cellule in cellules.values():
            for lieu in cellule.lieux:
                if lieu.maitre is not None:
                    propres[lieu.maitre] = propres.get(lieu.maitre, 0) + lieu.population
        for armee in self.monde.armees:
            for cid, rang, hommes in armee.effectifs:
                maitre = cellules[cid].lieux[rang].maitre
                if maitre is not None:
                    propres[maitre] = propres.get(maitre, 0) + hommes
        return propres

    @functools.cached_property
    def _habitants(self) -> dict:
        """maison → les habitants de ses lieux et de ceux de ses vassaux, à tous les degrés."""
        lignees, habitants = self._registre.lignees, {}
        for maitre, nombre in self._propres.items():
            for maison in lignees.get(maitre, (maitre,)):
                habitants[maison] = habitants.get(maison, 0) + nombre
        return habitants

    @functools.cached_property
    def _servent(self) -> dict:
        """maison → ceux de ces habitants qui comptent dans les hommes qu'elle peut tenir (`sim.vassalite.gens_qui_servent`)."""
        return _vassalite.gens_qui_servent(self.monde, self._registre.lignees, self._propres)

    def habitants(self, maison) -> int:
        return self._habitants.get(maison, 0)

    def propres(self, maison) -> int:
        """Les habitants de ses propres lieux, sans ceux de ses vassaux."""
        return self._propres.get(maison, 0)

    def servent(self, maison) -> float:
        """Ses gens et ceux de ses vassaux, chacun pour ce qu'il compte dans les hommes qu'elle peut tenir."""
        return self._servent.get(maison, 0)

    def cellules(self, maison) -> KeysView:
        """Les cellules où le pays tient un lieu, dans l'ordre de la carte."""
        return self._terres.cellules.get(maison, {}).keys()

    @une_fois
    def credit(self, maison):
        """Ce que valent sa parole et ses recettes devant un banquier (`sim.dette.credit`)."""
        from sim import dette
        return dette.credit(self.monde, self, maison)

    @une_fois
    def hommes(self, maison) -> int:
        """Ce que le pays peut tenir sous les armes : `guerre.hommes_du_pays_maximum`, lu dans la même passe pour tous."""
        regles = self.regles_de_guerre
        return min(regles.hommes_maximum, math.floor(regles.part_du_pays * self.servent(maison)))

    def ecart(self, une, autre) -> float:
        """De -1 à 1 : ce que l'une a d'hommes de plus que l'autre, sur leur somme."""
        miens, siens = self.hommes(une), self.hommes(autre)
        return (miens - siens) / (miens + siens) if miens + siens else 0.0

    @une_fois
    def se_touchent(self, une, autre) -> bool:
        """Vrai si les deux pays tiennent un lieu dans la même cellule ou dans deux cellules voisines."""
        from sim.engine import _topologie
        voisines, presents = _topologie(self.monde)["voisines"], self._terres.presents
        if len(self.cellules(autre)) < len(self.cellules(une)):
            une, autre = autre, une
        return any(autre in presents.get(cid, ()) for ici in self.cellules(une) for cid in (ici, *voisines.get(ici, ())))

    @une_fois
    def voisins(self, cell_id) -> frozenset:
        """Les pays qui traitent et tiennent un lieu dans cette cellule ou dans une voisine."""
        from sim.engine import _topologie
        autour = (cell_id, *_topologie(self.monde)["voisines"].get(cell_id, ()))
        return frozenset(m for cid in autour for m in self._terres.presents.get(cid, ()) if self.traite(m))

    @une_fois
    def jours(self, maison, autre) -> int | None:
        """Les jours de marche du siège de `maison` à la plus proche place d'`autre`, à défaut à un de ses lieux ; du
        siège d'`autre` quand le sien est hors de la carte. None sans route."""
        for depart, vers in ((maison, autre), (autre, maison)):
            siege = self.par_id[depart].cell_id
            if siege is not None and siege in self.monde.cells:
                jours = _jours_depuis(self.monde, siege)
                return min((jours[cid] for cid in self._terres.bourgs.get(vers) or self.cellules(vers) if cid in jours),
                           default=None)
        return None

    def a_portee(self, maison, autre) -> bool:
        """Vrai si une armée de `maison` irait jusqu'à une place d'`autre` (`guerre.jours_de_marche`)."""
        jours = self.jours(maison, autre)
        return jours is not None and jours <= self.regles_de_guerre.ia_jours_de_marche_max

    # Les vassaux.

    @property
    def suzerains(self) -> tuple:
        """Les maisons qui ont au moins un vassal."""
        return tuple(self._terres.vassaux)

    def vassaux(self, maison) -> tuple:
        """Ses vassaux directs qui tiennent encore un lieu, dans l'ordre du registre."""
        return self._terres.vassaux.get(maison, ())

    @une_fois
    def prince(self, suzerain) -> tuple:
        """Ce que tous ses vassaux pensent de lui, avant ce qui est propre à chacun."""
        return _vassalite.ce_que_vaut_le_prince(self, suzerain)

    @une_fois
    def raisons_du_vassal(self, vassal) -> tuple:
        """Ce que ce vassal pense de son suzerain, raison par raison (`sim.vassalite.raisons`)."""
        return _vassalite.raisons(self, vassal)

    @une_fois
    def humeur(self, vassal) -> float:
        """Ce que ce vassal pense de son suzerain, de -100 à 100."""
        return max(-_BORNE, min(_BORNE, math.fsum(r["points"] for r in self.raisons_du_vassal(vassal))))

    # Les trois ordres.

    @une_fois
    def bourgs(self, maison) -> tuple:
        """Les cellules dont le pays tient le bourg, triées."""
        return tuple(sorted(self._terres.bourgs.get(maison, ())))

    @une_fois
    def argent(self, maison) -> tuple:
        """`(les florins des bourgs du pays, ceux de tous ses lieux)`, sans les trésors."""
        tenu, des_bourgs, de_tous = _monnaie.monnaie_de(self.monde), [], []
        for cid in self.cellules(maison) if tenu is not None else ():
            for lieu, florins in zip(self.monde.cells[cid].lieux, tenu.bourses[cid]):
                if lieu.maitre is not None and self.tete(lieu.maitre) == maison:
                    de_tous.append(florins)
                    if lieu.rang == 0:
                        des_bourgs.append(florins)
        return math.fsum(des_bourgs), math.fsum(de_tous)

    @functools.cached_property
    def batis(self):
        """`(pays, nature)` → les provinces du pays où ce bâtiment est achevé."""
        return _ordres.compter_les_batiments(self.monde, self.tenants)

    @functools.cached_property
    def affames(self) -> frozenset:
        """Les lieux qui portent la famine : elle y a tué dans l'année."""
        from sim.evenements import IDENTIFIANT_FAMINE
        return frozenset(p.cible[1:] for p in self.monde.modificateurs if p.identifiant == IDENTIFIANT_FAMINE and p.cible[0] == "lieu")

    @une_fois
    def ecarts_des_jauges(self, maison) -> dict:
        """jauge → ce que la maison en a au-dessus de l'ordinaire, ou en dessous."""
        valeurs = _jauges.etat(self.monde, maison, self._regles_des_jauges)
        return {nom: valeurs[nom] - jauge["neutre"] for nom, jauge in self._regles_des_jauges.jauges.items()}

    @une_fois
    def poids_des_ordres(self, maison) -> dict:
        """ordre → la part du pays qu'il tient ; un ordre absent du pays n'y est pas (`sim.ordres.poids`)."""
        return _ordres.poids(self, maison)

    @une_fois
    def raisons_de_l_ordre(self, maison, ordre) -> tuple:
        """Ce que cet ordre pense de son prince, raison par raison (`sim.ordres.raisons`)."""
        return _ordres.raisons(self, maison, ordre)

    @une_fois
    def loyaute(self, maison, ordre) -> float | None:
        """Ce que cet ordre pense de son prince, de -100 à 100 ; None quand le pays ne l'a pas."""
        if ordre not in self.poids_des_ordres(maison):
            return None
        return max(-_BORNE, min(_BORNE, math.fsum(r["points"] for r in self.raisons_de_l_ordre(maison, ordre))))

    # Les promesses.

    @functools.cached_property
    def _promesses(self) -> dict:
        """`(sorte, maison)` → les pays qui lui ont promis ; `("proteges", maison)` → ceux qu'elle garantit."""
        lues = {}
        for lien in self.monde.alliances:
            if lien.sorte == ALLIANCE:
                lues.setdefault((ALLIANCE, lien.a), set()).add(lien.b)
                lues.setdefault((ALLIANCE, lien.b), set()).add(lien.a)
            else:
                lues.setdefault((GARANTIE, lien.b), set()).add(lien.a)
                lues.setdefault(("proteges", lien.a), set()).add(lien.b)
        return lues

    def allies(self, maison) -> set:
        return self._promesses.get((ALLIANCE, maison), set())

    def garants(self, maison) -> set:
        """Les pays qui garantissent celui-ci."""
        return self._promesses.get((GARANTIE, maison), set())

    def proteges(self, maison) -> set:
        """Les pays que celui-ci garantit."""
        return self._promesses.get(("proteges", maison), set())

    def promis(self, maison) -> set:
        """Les pays que celui-ci a promis de défendre."""
        return self.allies(maison) | self.proteges(maison)

    def protecteurs(self, maison) -> list:
        """Ceux que le pays appelle quand on l'attaque : ses alliés, ses garants et le suzerain de ses puissances."""
        suzerain = next(iter(self.chaine(maison)[1:]), None)
        appeles = self.allies(maison) | self.garants(maison) | ({suzerain} if suzerain is not None else set())
        return sorted(m for m in appeles if self.traite(m))

    # Les guerres et les raisons d'en faire une.

    @une_fois
    def guerres(self, maison) -> tuple:
        """Les guerres où combat le pays, par lui-même ou derrière un suzerain."""
        siens = set(self.chaine(maison))
        return tuple(g for g in self.monde.guerres if any(not siens.isdisjoint(cote) for cote in camps(g)))

    @une_fois
    def ennemis(self, maison) -> frozenset:
        """Les pays en tête ou aux côtés d'un camp qui combat le sien."""
        siens, trouves = set(self.chaine(maison)), set()
        for guerre in self.guerres(maison):
            for ici, en_face in ((0, 1), (1, 0)):
                if not siens.isdisjoint(camps(guerre)[ici]):
                    trouves.update(camps(guerre)[en_face])
        return frozenset(trouves - siens)

    def disputee(self, une, autre) -> int | None:
        """La plus petite cellule où les deux pays tiennent un lieu, ou None."""
        return min(self.cellules(une) & self.cellules(autre), default=None)

    @functools.cached_property
    def revendications(self) -> dict:
        """`(pays, pays qu'il vise)` → les cellules que ses revendications nomment, None pour celle qui n'en nomme pas. Une
        offense n'en est pas une."""
        lues = {}
        for r in self.monde.revendications:
            if r.raison.regle != REGLE_OFFENSE:
                lues.setdefault((r.maison, r.cible), []).append(r.raison.cell_id)
        return lues

    def reclame(self, maison, cible, cell_id) -> bool:
        """Vrai si une revendication du pays contre `cible` vise cette terre, nommée ou non."""
        visees = self.revendications.get((maison, cible), ())
        return None in visees or cell_id in visees

    @functools.cached_property
    def places_perdues(self) -> dict:
        """pays → {pays qui en tient le bourg → la plus petite cellule d'une place que le premier a perdue}."""
        perdues = {}
        for cid, perdant in sorted({(p["cell_id"], self.tete(p["de"])) for p in self.monde.prises}):
            tenant = self._terres.maitres.get(cid)
            if tenant is not None and tenant != perdant:
                perdues.setdefault(perdant, {}).setdefault(tenant, cid)
        return perdues

    @une_fois
    def raison_de_guerre(self, maison, cible) -> Raison | None:
        """`raisons.raison_de_guerre`, sans relire les cellules."""
        cid = self.disputee(maison, cible)
        return _la_premiere_raison(self.monde, maison, cible, self.places_perdues.get(maison, {}),
                                   {} if cid is None else {cible: cid})

    @une_fois
    def menaces(self, maison) -> tuple:
        """Les pays plus forts, à portée de marche, qui lui font la guerre ou auraient une raison de la lui faire, sauf
        ses alliés et ceux que l'hommage lie à lui ; le plus fort d'abord."""
        presents = self._terres.presents
        candidats = (set(self.ennemis(maison)) | {m for cid in self.cellules(maison) for m in presents[cid]}
                     | {r.maison for r in self.monde.revendications if r.cible == maison}
                     | {perdant for perdant, tenants in self.places_perdues.items() if maison in tenants})
        retenus = [m for m in candidats - {maison} - self.allies(maison)
                   if self.traite(m) and self.hommes(m) > self.hommes(maison) and not self.lies(m, maison)
                   and not self.du_meme_suzerain(m, maison) and self.a_portee(m, maison)]
        return tuple(sorted(retenus, key=lambda m: (-self.hommes(m), m)))

    # L'opinion.

    @functools.cached_property
    def parentes(self) -> frozenset:
        """Les couples de pays qu'un mariage lie : un des deux époux vivants vit dans une maison de l'un et est né dans
        une maison de l'autre. Lus en une passe des vivants."""
        famille = _famille.famille_de(self.monde)
        if famille is None:
            return frozenset()
        personnes, liees = famille.personnes, set()
        for membres in famille.membres.values():
            for identifiant in membres:
                epoux = personnes[identifiant]
                if epoux.conjoints and epoux.nee is not None and epoux.nee != epoux.maison:
                    ici, la = self.tete(epoux.maison), self.tete(epoux.nee)
                    liees.update(((ici, la), (la, ici)))
        return frozenset(liees)

    @functools.cached_property
    def _souvenirs(self) -> dict:
        lus = {}
        for souvenir in self.monde.souvenirs:
            if souvenir.fin > self.tick:
                lus.setdefault((souvenir.de, souvenir.vers), []).append(souvenir)
        return lus

    def souvenir(self, de, vers) -> float:
        """Les points que les souvenirs de `de` donnent encore à `vers`, bons et mauvais."""
        return math.fsum(s.reste(self.tick) for s in self._souvenirs.get((de, vers), ()))

    @une_fois
    def raisons(self, de, vers) -> tuple:
        """Ce que `de` pense de `vers`, raison par raison : `{regle, nom, points, fin}`, d'abord celles qui durent, dans
        l'ordre des données, puis les souvenirs, `fin` étant le tick où chacun s'efface."""
        foi, autre_foi, ennemis = _religions().get(de), _religions().get(vers), self.ennemis(de)
        lies = self.lies(de, vers)
        facteurs = {
            "alliance": vers in self.allies(de), "mariage": de != vers and (de, vers) in self.parentes,
            "protection": vers in self.garants(de), "vassalite": lies,
            "ami_d_un_proche": any(allie != de and self.lies(de, allie) for allie in self.allies(vers)),
            "meme_ensemble": not self.ensembles(de).isdisjoint(self.ensembles(vers)),
            "ennemi_commun": not ennemis.isdisjoint(self.ennemis(vers)), "renom": self.renom(vers),
            "autre_foi": foi is not None and autre_foi is not None and foi != autre_foi,
            "autre_obedience": _papes.autre_obedience(self.monde, de, vers),
            "excommunie": _papes.est_excommunie(self.monde, vers) and _papes.est_catholique(self.monde, de),
            "voisin_plus_fort": (0 if lies or self.hommes(vers) <= self.hommes(de) or not self.se_touchent(de, vers)
                                 else self.ecart(vers, de)),
            "terre_disputee": self.disputee(de, vers) is not None,
            "revendication_faite": (de, vers) in self.revendications,
            "revendication_subie": (vers, de) in self.revendications,
            "place_perdue": vers in self.places_perdues.get(de, ()),
            "ami_de_l_ennemi": vers not in ennemis and not self.allies(vers).isdisjoint(ennemis),
            "guerre": vers in ennemis,
        }
        lues = [{"regle": regle, "nom": poids.nom, "points": poids.points * facteurs[regle], "fin": None}
                for regle, poids in self.regles.raisons.items() if facteurs[regle]]
        for souvenir in sorted(self._souvenirs.get((de, vers), ()), key=lambda s: SOUVENIRS.index(s.regle)):
            lues.append({"regle": souvenir.regle, "nom": self.regles.souvenirs[souvenir.regle].nom,
                         "points": souvenir.reste(self.tick), "fin": souvenir.fin})
        return tuple(lues)

    @une_fois
    def opinion(self, de, vers) -> float:
        """Ce que `de` pense de `vers`, de -100 à 100."""
        return max(-_BORNE, min(_BORNE, math.fsum(r["points"] for r in self.raisons(de, vers))))


def compagnons_d_armes(monde, siennes) -> set:
    """Les pays qui font la guerre aux côtés d'une de ces maisons, elles exceptées."""
    siennes = set(siennes)
    return {m for guerre in getattr(monde, "guerres", ()) for cote in camps(guerre) if not siennes.isdisjoint(cote)
            for m in cote} - siennes


# --- Ce que pèsent une alliance et un appel aux armes ----------------------------------

def _peser(lecture, pesees) -> dict:
    """`{accepte, total, raisons: [{regle, nom, points}]}` : ce qui ne pèse rien n'y est pas."""
    raisons = [{"regle": regle, "nom": lecture.regles.noms[regle], "points": points} for regle, points in pesees if points]
    total = math.fsum(r["points"] for r in raisons)
    return {"accepte": total >= 0, "total": total, "raisons": raisons}


def _eloignement(poids, jours) -> float:
    """Ce que coûte la distance : rien jusqu'à `jours_libres`, tout sans route."""
    if jours is None:
        return poids["eloignement_maximum"]
    return max(poids["eloignement_maximum"], poids["eloignement"] * max(0, jours - poids["jours_libres"]))


def peser_une_alliance(lecture, de, a) -> dict:
    """Ce que pèse pour `a` l'alliance de `de`. Une guerre de `de` contre un ennemi de `a` ne lui coûte rien."""
    poids, ennemis = lecture.regles.alliance, lecture.ennemis(de)
    communes = set(lecture.menaces(a)) & (set(lecture.menaces(de)) | ennemis)
    proches = ({*lecture.chaine(a)} | lecture.allies(a)) - {a, de}
    seul = sum(not any(not lecture.ennemis(a).isdisjoint(cote) for cote in camps(g)) for g in lecture.guerres(de))
    return _peser(lecture, (
        ("engagement", poids["engagement"]),
        ("opinion", poids["opinion"] * lecture.opinion(a, de)),
        ("menace_commune", poids["menace_commune"] * bool(communes)),
        ("forces", poids["forces"] * lecture.ecart(de, a)),
        ("eloignement", _eloignement(poids, lecture.jours(a, de))),
        ("alliances", poids["alliances"] * len(lecture.allies(a) - {de})
         + poids["alliances_de_l_autre"] * len(lecture.allies(de) - {a})),
        ("guerres", poids["guerres"] * seul),
        ("ennemi_d_un_proche", poids["ennemi_d_un_proche"] * (not proches.isdisjoint(ennemis))),
    ))


def _jours_jusqu_a_la_guerre(lecture, allie, tete, guerre) -> int | None:
    """Les jours de marche d'un allié jusqu'à cette guerre : pour attaquer, jusqu'à l'ennemi ; pour défendre, jusqu'à
    celui qu'il aide ou jusqu'à l'ennemi, au plus proche. None sans route."""
    ennemi = guerre.defenseur if tete == guerre.agresseur else guerre.agresseur
    buts = (ennemi,) if tete == guerre.agresseur else (tete, ennemi)
    return min((jours for but in buts if (jours := lecture.jours(allie, but)) is not None), default=None)


def peser_un_appel(lecture, allie, tete, guerre) -> dict:
    """Ce que pèse pour `allie` l'appel de `tete`, qui mène un camp de `guerre`."""
    poids = lecture.regles.appel
    attaque = tete == guerre.agresseur
    nous, eux = camps(guerre) if attaque else reversed(camps(guerre))
    ennemi = next(iter(eux))
    forts, faibles = sum(map(lecture.hommes, {*nous, allie})), sum(map(lecture.hommes, eux))
    ailleurs = sum(g.identifiant != guerre.identifiant for g in lecture.guerres(allie))
    parole = "parole_en_attaque" if attaque else "parole_en_defense"
    return _peser(lecture, (
        (parole, poids[parole]),
        ("opinion", poids["opinion"] * lecture.opinion(allie, tete)),
        ("opinion_de_l_ennemi", poids["opinion_de_l_ennemi"] * lecture.opinion(allie, ennemi)),
        ("forces", poids["forces"] * (forts - faibles) / (forts + faibles) if forts + faibles else 0),
        ("eloignement", _eloignement(poids, _jours_jusqu_a_la_guerre(lecture, allie, tete, guerre))),
        ("guerres", poids["guerres"] * ailleurs),
        ("ami_de_l_ennemi", poids["ami_de_l_ennemi"] * (ennemi in lecture.allies(allie))),
        ("sans_pieces", poids["sans_pieces"] * _sans_pieces(lecture, allie)),
    ))


@functools.lru_cache(maxsize=None)
def _regles_de_la_monnaie():
    return _monnaie.charger_regles()


def _sans_pieces(lecture, maison) -> bool:
    """Vrai si le trésor du pays ne paie pas, en plus de ses dépenses du mois, la moindre armée qu'on lève le temps
    qu'on veut la tenir."""
    if _monnaie.monnaie_de(lecture.monde) is None:
        return False
    comptes = _regles_de_la_monnaie()
    armee = (lecture.regles_de_guerre.ia_hommes_minimum * _monnaie.solde_d_un_homme(lecture.monde, maison, comptes)
             * comptes.ia["mois_de_solde"])
    return _monnaie.tresor_de(lecture.monde, maison) < armee + _monnaie.depenses_courantes(lecture.monde, maison, comptes)


def refus_d_aider(lecture, maison, tete, guerre) -> str | None:
    """Ce qui empêche `maison` de venir à cette guerre aux côtés de `tete`, sans qu'elle manque à sa parole, ou None."""
    eux = next(cote for cote in camps(guerre) if tete not in cote)
    if any(maison in cote for cote in camps(guerre)):
        return "ce pays est déjà dans cette guerre"
    if maison not in lecture.pays:
        return "ce pays ne tient plus aucun lieu"
    if tete in lecture.ennemis(maison):
        return "ce pays combat déjà de l'autre côté"
    if any(lecture.lies(maison, ennemi) or lecture.du_meme_suzerain(maison, ennemi) for ennemi in eux):
        return "l'hommage le lie à l'ennemi"
    if any(treve_entre(lecture.monde, maison, ennemi, lecture.par_id) is not None for ennemi in eux):
        return "une trêve le lie à l'ennemi"
    if _jours_jusqu_a_la_guerre(lecture, maison, tete, guerre) is None:
        return "aucune route ne le mène à cette guerre"
    return None


def defenseurs(lecture, agresseur, cible) -> list:
    """`(pays, sa pesée)` de ceux que `cible` appellerait si `agresseur` l'attaquait aujourd'hui et qui pourraient venir."""
    guerre = _guerre.Guerre(-1, agresseur, cible, lecture.tick)
    return [(m, peser_un_appel(lecture, m, cible, guerre)) for m in lecture.protecteurs(cible)
            if m != agresseur and refus_d_aider(lecture, m, cible, guerre) is None]


def compagnons_d_attaque(lecture, agresseur, cible) -> list:
    """`(allié, sa pesée)` de ceux que `agresseur` pourrait appeler s'il attaquait `cible` aujourd'hui."""
    guerre = _guerre.Guerre(-1, agresseur, cible, lecture.tick)
    return [(m, peser_un_appel(lecture, m, agresseur, guerre)) for m in sorted(lecture.allies(agresseur))
            if m != cible and refus_d_aider(lecture, m, agresseur, guerre) is None]


# --- Les refus ------------------------------------------------------------------------
#
# Comme ceux de la guerre, les refus se lisent tels quels par le joueur : aucun identifiant ; « vous » désigne la
# maison qui fait le geste. Un refus de forme garde ce qu'il a reçu.

def _connue(lecture, maison) -> bool:
    return isinstance(maison, str) and maison in lecture.par_id


def refus_de_traiter(lecture, maison, cible) -> str | None:
    """Ce qui empêche `maison` de traiter avec `cible`, quel que soit le geste, ou None."""
    if not _connue(lecture, maison):
        return f"maison inconnue ou mal formée : {maison!r}"
    if not _connue(lecture, cible):
        return f"cible inconnue : {cible!r}"
    if lecture.tete(maison) != maison:
        return "un seigneur ne traite pas sans son suzerain"
    if cible == maison:
        return "on ne traite pas avec soi-même"
    if lecture.tete(cible) != cible:
        return "cette maison ne traite pas : son suzerain parle pour elle"
    if not lecture.traite(cible):
        return "ce seigneur n'a pas de chancellerie"
    if not lecture.cellules(cible):
        return "cette maison ne tient plus aucun lieu"
    return None


def prix_du_cadeau(lecture, cible) -> int:
    """Les florins d'un cadeau digne de ce pays : à la racine carrée de ses habitants."""
    gestes = lecture.regles.gestes
    return max(gestes["cadeau_minimum"], math.ceil(gestes["cadeau_florins"] * math.sqrt(lecture.habitants(cible))))


def _dans(jours) -> str:
    """Un délai dans une phrase : « 12 jours », et « 5 ans » quand il en dure au moins deux."""
    annees = math.ceil(jours / _constantes.CALENDAR_DAYS_PER_YEAR)
    if jours // _constantes.CALENDAR_DAYS_PER_YEAR > 1:
        return f"{annees} ans"
    return f"{jours} jour{'s' if jours > 1 else ''}"


def est_son_vassal(lecture, maison, cible) -> bool:
    """Vrai si `cible` est un vassal direct du prince `maison`."""
    return (_connue(lecture, maison) and _connue(lecture, cible) and lecture.tete(maison) == maison
            and cible in lecture.vassaux(maison))


def verifier_cadeau(lecture, maison, cible, pieces, deposes=()) -> tuple:
    """`(refus, florins)` d'un cadeau, à un pays qui traite ou à un de ses propres vassaux. `pieces` : ce que le trésor a
    de libre ; `deposes` : ceux à qui la maison en a déjà déposé un pour le tick."""
    refus = None if est_son_vassal(lecture, maison, cible) else refus_de_traiter(lecture, maison, cible)
    if refus is not None:
        return refus, 0
    if _monnaie.monnaie_de(lecture.monde) is None:
        return "ce monde n'a pas de monnaie", 0
    florins, garde = prix_du_cadeau(lecture, cible), _ticks(lecture.regles.gestes["cadeau_jours"])
    if cible in lecture.ennemis(maison):
        return "on n'envoie pas de cadeau à l'ennemi", florins
    dernier = max((s.debut for s in lecture.monde.souvenirs if (s.de, s.vers, s.regle) == (cible, maison, CADEAU)),
                  default=None)
    if cible in deposes:
        return "votre ambassade est déjà en chemin", florins
    if dernier is not None and lecture.tick - dernier < garde:
        reste = (dernier + garde - lecture.tick) * _constantes.TICK_DURATION_DAYS
        return f"votre dernier cadeau est encore dans les mémoires : {_dans(reste)} avant le prochain", florins
    if pieces < florins:
        return _monnaie.refus_faute_de_pieces(florins, pieces), florins
    return None, florins


def _refus_du_sceau(lecture, sceau, cout) -> str | None:
    """`sceau` : les points que la maison a de libres."""
    if sceau < cout:
        return _jauges.refus_faute_de_points(lecture._regles_des_jauges, SCEAU, cout, sceau)
    return None


def _refus_d_un_second_camp(lecture, maison, cible) -> str | None:
    """Nul ne promet son aide aux deux camps d'une guerre."""
    if not lecture.promis(maison).isdisjoint(lecture.ennemis(cible)):
        return "cette maison combat un pays que vous avez promis de défendre"
    return None


def _refus_des_deux_camps(lecture, maison, cible) -> str | None:
    """Une alliance promet des deux côtés."""
    if not lecture.promis(cible).isdisjoint(lecture.ennemis(maison)):
        return "cette maison a promis de défendre votre ennemi"
    return _refus_d_un_second_camp(lecture, maison, cible)


def verifier_alliance(lecture, maison, cible, sceau, demandees=()) -> str | None:
    """Pourquoi la proposition d'alliance se refuse, ou None. `demandees` : les pays à qui la maison en a déjà déposé une."""
    refus = refus_de_traiter(lecture, maison, cible)
    if refus is not None:
        return refus
    if cible in lecture.allies(maison):
        return "cette maison est déjà votre alliée"
    if cible in lecture.ennemis(maison):
        return "vous êtes en guerre avec cette maison"
    if lecture.lies(maison, cible):
        return "l'hommage vous lie déjà à cette maison"
    if cible in demandees or any(d.sorte == ALLIANCE and d.etat == EN_ATTENTE and {d.de, d.a} == {maison, cible}
                                 for d in lecture.monde.demandes):
        return "une alliance est déjà proposée : la réponse vient"
    return _refus_des_deux_camps(lecture, maison, cible) or _refus_du_sceau(
        lecture, sceau, lecture.regles.gestes["alliance_sceau"])


def verifier_garantie(lecture, maison, cible, sceau, deposees=()) -> str | None:
    refus = refus_de_traiter(lecture, maison, cible)
    if refus is not None:
        return refus
    if cible in lecture.proteges(maison) or cible in deposees:
        return "vous protégez déjà cette maison"
    if cible in lecture.allies(maison):
        return "cette maison est déjà votre alliée"
    if cible in lecture.ennemis(maison):
        return "vous êtes en guerre avec cette maison"
    if lecture.lies(maison, cible):
        return "l'hommage vous lie déjà à cette maison"
    if lecture.hommes(cible) > lecture.hommes(maison):
        return "cette maison est plus forte que vous : elle ne veut pas de votre protection"
    return _refus_d_un_second_camp(lecture, maison, cible) or _refus_du_sceau(
        lecture, sceau, lecture.regles.gestes["garantie_sceau"])


def verifier_rupture(lecture, maison, cible, rompues=()) -> str | None:
    """Pourquoi `maison` ne peut pas rompre son alliance avec `cible`, ou la garantie qu'elle lui donne, ou None."""
    if not _connue(lecture, maison):
        return f"maison inconnue ou mal formée : {maison!r}"
    if not _connue(lecture, cible):
        return f"cible inconnue : {cible!r}"
    if cible not in lecture.promis(maison) or cible in rompues:
        return "vous n'avez rien promis à cette maison"
    if cible in compagnons_d_armes(lecture.monde, (maison,)):
        return "vous combattez à ses côtés : quittez d'abord la guerre"
    return None


def _guerre_ouverte(monde, identifiant):
    """`(refus, guerre)`."""
    if isinstance(identifiant, bool) or not isinstance(identifiant, int):
        return f"guerre invalide : entier attendu, reçu {identifiant!r}", None
    guerre = next((g for g in monde.guerres if g.identifiant == identifiant), None)
    return ("cette guerre est finie", None) if guerre is None else (None, guerre)


def verifier_appel(lecture, maison, cible, identifiant, appelees=()) -> str | None:
    """Pourquoi `maison`, qui mène un camp de cette guerre, ne peut pas appeler `cible` aux armes, ou None."""
    refus = refus_de_traiter(lecture, maison, cible)
    if refus is not None:
        return refus
    refus, guerre = _guerre_ouverte(lecture.monde, identifiant)
    if refus is not None:
        return refus
    if maison not in (guerre.agresseur, guerre.defenseur):
        return "vous ne menez pas cette guerre"
    promis = lecture.allies(maison) if maison == guerre.agresseur else lecture.protecteurs(maison)
    if cible not in promis:
        return "cette maison ne vous a rien promis"
    if (cible, identifiant) in appelees or any(d.sorte == APPEL and (d.de, d.a, d.guerre) == (maison, cible, identifiant)
                                               for d in lecture.monde.demandes):
        return "vous avez déjà appelé cette maison pour cette guerre"
    return refus_d_aider(lecture, cible, maison, guerre)


def verifier_retrait(lecture, maison, identifiant, quittees=()) -> str | None:
    """Pourquoi `maison` ne peut pas quitter cette guerre, ou None : seul un allié la quitte ; qui la mène traite."""
    if not _connue(lecture, maison):
        return f"maison inconnue ou mal formée : {maison!r}"
    refus, guerre = _guerre_ouverte(lecture.monde, identifiant)
    if refus is not None:
        return refus
    if maison in (guerre.agresseur, guerre.defenseur):
        return "vous menez cette guerre : seule une paix la finit"
    if not any(allie == maison for allie, _tete, _depuis in guerre.allies) or identifiant in quittees:
        return "vous n'êtes pas dans cette guerre"
    return None


def verifier_reponse(monde, maison, identifiant, repondues=()) -> tuple:
    """`(refus, demande)` d'une réponse de `maison`. `repondues` : les demandes auxquelles une réponse est déposée."""
    if isinstance(identifiant, bool) or not isinstance(identifiant, int):
        return f"demande invalide : entier attendu, reçu {identifiant!r}", None
    demande = next((d for d in monde.demandes if d.identifiant == identifiant), None)
    if demande is None:
        return "cette demande n'existe plus", None
    if demande.a != maison:
        return "cette demande ne vous est pas adressée", None
    if demande.etat != EN_ATTENTE:
        return "cette demande n'attend plus de réponse", None
    if identifiant in repondues:
        return "votre réponse est déjà partie", None
    return None, demande


def refus_d_attaquer(monde, maison, adversaire) -> str | None:
    """La promesse qui interdit à `maison` de déclarer la guerre à ce pays, ou None."""
    for lien in getattr(monde, "alliances", ()):
        if lien.sorte == ALLIANCE and {lien.a, lien.b} == {maison, adversaire}:
            return "cette maison est votre alliée : rompez d'abord l'alliance"
        if lien.sorte == GARANTIE and (lien.a, lien.b) == (maison, adversaire):
            return "vous protégez cette maison : retirez d'abord votre garantie"
    return None


# --- Ce qui se retient ------------------------------------------------------------------

def _retenir(monde, actes) -> None:
    """Chaque acte `(de, vers, règle)` entre dans la mémoire de `de`, un pays qui traite : ce qui restait du même acte
    s'y ajoute, jusqu'à la borne de sa règle. Les souvenirs effacés sortent du monde."""
    tick, regles = monde.ticks_ecoules, charger_regles().souvenirs
    gardes = {(s.de, s.vers, s.regle): s for s in monde.souvenirs if s.fin > tick}
    for de, vers, regle in actes:
        poids, ancien = regles[regle], gardes.pop((de, vers, regle), None)
        points = poids.points + (0.0 if ancien is None else ancien.reste(tick))
        gardes[de, vers, regle] = Souvenir(de, vers, regle, max(-poids.au_plus, min(poids.au_plus, points)), tick,
                                           tick + _ticks(poids.annees * _constantes.CALENDAR_DAYS_PER_YEAR))
    monde.souvenirs = list(gardes.values())


def meme_empire(lecture, maison, autre) -> str | None:
    """L'ensemble dont les deux pays sont membres (le Saint-Empire), ou None."""
    return min(lecture.ensembles(maison) & lecture.ensembles(autre), default=None)


def la_guerre_est_declaree(monde, guerre, par_id=None) -> None:
    """Ce qu'une déclaration laisse au monde : la rancune du pays attaqué et l'inquiétude de ses voisins, le prix de la
    paix de l'Empire quand les deux en sont, l'appel aux armes du pays attaqué à tous ceux qui lui ont promis, et la colère du
    pape quand on attaque l'Église."""
    if not getattr(monde, "liens_des_maisons", None):
        return
    lecture, agresseur, defenseur = Lecture(monde, par_id), guerre.agresseur, guerre.defenseur
    actes = [(defenseur, agresseur, GUERRE_DECLAREE)] if lecture.traite(defenseur) else []
    voisins = {m for cid in lecture.cellules(defenseur) for m in lecture.voisins(cid)}
    actes += [(m, agresseur, GUERRE_VOISINE) for m in sorted(voisins) if _s_inquiete(lecture, m, agresseur, defenseur)]
    empire = meme_empire(lecture, agresseur, defenseur)
    if empire is not None:
        regles, chef = _jauges.charger_regles(), _empire.empereur_de(monde)
        _jauges.deplacer_les_jauges(monde, agresseur, {DROIT: lecture.regles.gestes["empire_droit"]}, regles)
        actes += [(m, agresseur, PAIX_DU_CHEF if m == chef else PAIX_DE_L_EMPIRE) for m in lecture.pays
                  if m not in (agresseur, defenseur) and (m == chef or empire in lecture.ensembles(m))]
    _retenir(monde, actes)
    _papes.la_guerre_est_declaree(monde, guerre)
    for protecteur in lecture.protecteurs(defenseur):
        if protecteur != agresseur and refus_d_aider(lecture, protecteur, defenseur, guerre) is None:
            _demander(monde, APPEL, defenseur, protecteur, guerre.identifiant)


def _s_inquiete(lecture, maison, agresseur, victime) -> bool:
    """Vrai si un voisin s'inquiète de ce que `agresseur` fait à `victime` : ni l'un ni l'autre, ni lié à l'agresseur
    par l'hommage ou une alliance, ni en guerre avec la victime."""
    return (maison not in (agresseur, victime) and not lecture.lies(maison, agresseur)
            and agresseur not in lecture.allies(maison) and victime not in lecture.ennemis(maison))


def _la_terre_a_change(monde, cell_id, perdant, preneur, regle) -> None:
    if not getattr(monde, "liens_des_maisons", None):
        return
    lecture = Lecture(monde)
    perdant, preneur = lecture.tete(perdant), lecture.tete(preneur)
    if perdant == preneur:
        return
    actes = [(perdant, preneur, regle)] if lecture.traite(perdant) else []
    de_droit = any(r.maison == preneur and r.raison.cell_id == cell_id for r in monde.revendications)
    _retenir(monde, actes + [(m, preneur, CONQUETE_DE_DROIT if de_droit else CONQUETE_VOISINE) for m in sorted(lecture.voisins(cell_id))
                             if _s_inquiete(lecture, m, preneur, perdant)])


def la_place_est_prise(monde, cell_id, perdant, preneur) -> None:
    """Le pays qui perd la place et ceux qui la bordent s'en souviennent."""
    _la_terre_a_change(monde, cell_id, perdant, preneur, PLACE_PRISE)


def la_terre_est_cedee(monde, cell_id, cedant, preneur) -> None:
    """Une terre cédée par traité pèse moins au pays qui la cède qu'une place prise ; à ses voisins, autant."""
    _la_terre_a_change(monde, cell_id, cedant, preneur, TERRE_CEDEE)


# --- Les gestes appliqués ------------------------------------------------------------------
#
# Le dépôt a tout vérifié, mais un geste s'applique au tick suivant, après ceux déposés avant lui : celui qui ne tient
# plus ne s'écrit pas.

def _demander(monde, sorte, de, a, guerre=None, terre=None, titre=None) -> Demande:
    demande = Demande(monde.demandes_deposees, sorte, de, a, monde.ticks_ecoules, guerre, terre=terre, titre=titre)
    monde.demandes_deposees += 1
    monde.demandes = [*monde.demandes, demande]
    return demande


def _depenser_le_sceau(monde, maison, points) -> None:
    _jauges.depenser(monde, maison, {SCEAU: points}, _jauges.charger_regles())


def _sceau(lecture, maison) -> float:
    return _jauges.etat(lecture.monde, maison, lecture._regles_des_jauges)[SCEAU]


def envoyer_un_cadeau(monde, maison, cible, florins) -> None:
    """Les florins quittent le trésor et voyagent jusqu'à celui qui les reçoit ; il s'en souvient dès leur départ."""
    lecture = Lecture(monde)
    if verifier_cadeau(lecture, maison, cible, _monnaie.tresor_de(monde, maison))[0] is not None:
        return
    _monnaie.offrir(monde, maison, cible, florins)
    _retenir(monde, [(cible, maison, CADEAU)])


def proposer_alliance(monde, maison, cible) -> None:
    """Le Sceau se dépense à la demande, quelle que soit la réponse."""
    lecture = Lecture(monde)
    if verifier_alliance(lecture, maison, cible, _sceau(lecture, maison)) is not None:
        return
    _depenser_le_sceau(monde, maison, lecture.regles.gestes["alliance_sceau"])
    _demander(monde, ALLIANCE, maison, cible)


def garantir(monde, maison, cible) -> None:
    lecture = Lecture(monde)
    if verifier_garantie(lecture, maison, cible, _sceau(lecture, maison)) is not None:
        return
    _depenser_le_sceau(monde, maison, lecture.regles.gestes["garantie_sceau"])
    _promettre(monde, maison, cible, GARANTIE, REGLE_GARANTIE)


def _promettre(monde, a, b, sorte, regle) -> None:
    raison = Raison(regle, _TEXTES[regle], depuis=_constantes.date_de_tick(monde.ticks_ecoules)["annee"])
    monde.alliances = [*monde.alliances, Alliance(a, b, sorte, monde.ticks_ecoules, raison)]


def _finir(monde, fins) -> None:
    """`fins` : `(promesse, cause, par)`. Elles sortent du monde, qui garde quand, pourquoi et par qui (`par` : le pays
    qui y a mis fin, None quand les faits l'ont fait)."""
    finies = {id(lien) for lien, _cause, _par in fins}
    monde.alliances = [lien for lien in monde.alliances if id(lien) not in finies]
    monde.alliances_finies = [*monde.alliances_finies, *(
        {"maisons": [lien.a, lien.b], "sorte": lien.sorte, "debut": lien.debut, "fin": monde.ticks_ecoules,
         "cause": cause, "par": par} for lien, cause, par in fins)]


def _promesses_entre(monde, une, autre) -> list:
    return [lien for lien in monde.alliances if {lien.a, lien.b} == {une, autre}]


def rompre(monde, maison, cible) -> None:
    """La maison reprend sa parole : du Renom perdu, un souvenir amer, et une trêve qui retient les deux."""
    from sim.paix import poser_une_treve
    lecture = Lecture(monde)
    if verifier_rupture(lecture, maison, cible) is not None:
        return
    gestes = lecture.regles.gestes
    _finir(monde, [(lien, FIN_ROMPUE, maison) for lien in _promesses_entre(monde, maison, cible)
                   if maison == lien.a or lien.sorte == ALLIANCE])
    _perdre_du_renom(monde, maison, gestes["rupture_renom"])
    _retenir(monde, [(cible, maison, ALLIANCE_ROMPUE)])
    poser_une_treve(monde, maison, cible, gestes["rupture_treve_annees"], REGLE_RUPTURE, _TEXTES[REGLE_RUPTURE])


def _perdre_du_renom(monde, maison, points) -> None:
    _jauges.deplacer_les_jauges(monde, maison, {RENOM: points}, _jauges.charger_regles())


def appeler(monde, maison, cible, identifiant) -> None:
    lecture = Lecture(monde)
    if verifier_appel(lecture, maison, cible, identifiant) is None:
        _demander(monde, APPEL, maison, cible, identifiant)


def _changer_la_guerre(monde, guerre) -> None:
    monde.guerres = [guerre if g.identifiant == guerre.identifiant else g for g in monde.guerres]


def se_retirer(monde, maison, identifiant) -> None:
    """Un allié quitte la guerre : du Renom perdu, le souvenir de qui il aidait, leur promesse rompue, et une trêve
    avec chacun de ceux qu'il combattait."""
    from sim.paix import poser_une_treve
    lecture = Lecture(monde)
    if verifier_retrait(lecture, maison, identifiant) is not None:
        return
    gestes, (_refus, guerre) = lecture.regles.gestes, _guerre_ouverte(monde, identifiant)
    tete = next(tete for allie, tete, _depuis in guerre.allies if allie == maison)
    _changer_la_guerre(monde, replace(guerre, allies=tuple(a for a in guerre.allies if maison not in a)))
    _finir(monde, [(lien, FIN_RETRAIT, maison) for lien in _promesses_entre(monde, maison, tete)])
    _perdre_du_renom(monde, maison, gestes["retrait_renom"])
    _retenir(monde, [(tete, maison, GUERRE_ABANDONNEE)])
    for ennemi in next(cote for cote in camps(guerre) if maison not in cote):
        poser_une_treve(monde, maison, ennemi, gestes["retrait_treve_annees"], REGLE_RETRAIT, _TEXTES[REGLE_RETRAIT])


def repondre(monde, maison, identifiant, accepte) -> None:
    refus, demande = verifier_reponse(monde, maison, identifiant)
    if refus is None:
        _clore(monde, demande, ACCEPTEE if accepte else REFUSEE)


def jours_pour_repondre(sorte, regles=None) -> int:
    """Les jours qu'une demande de cette sorte attend sa réponse."""
    if sorte in MARCHES:
        return _foncier.charger_regles().marche["jours_pour_repondre"]
    if sorte == _vassalite.HOMMAGE:
        return _vassalite.charger_regles().revolte["jours_pour_repondre"]
    if sorte == _empire.TITRE:
        return _empire.charger_regles().reponse["jours_pour_repondre"]
    return (charger_regles() if regles is None else regles).gestes["jours_pour_repondre"]


def peser_une_demande(lecture, demande, guerre=None) -> dict:
    """`{accepte, total, raisons}` : ce que la demande pèse pour le pays qui la reçoit."""
    if demande.sorte in MARCHES:
        return _foncier.peser_un_marche(lecture, demande)
    if demande.sorte == _vassalite.HOMMAGE:
        return _vassalite.peser_un_hommage(lecture, demande)
    if demande.sorte == _empire.TITRE:
        return _empire.peser_un_titre(lecture, demande)
    if demande.sorte == ALLIANCE:
        return peser_une_alliance(lecture, demande.de, demande.a)
    return peser_un_appel(lecture, demande.a, demande.de, guerre)


def _clore(monde, demande, etat) -> None:
    """La réponse entre au monde, et ce qu'elle change : l'alliance jurée, l'allié en guerre, la terre qui change de
    maître, le vassal qui change de suzerain, le prince qu'on élève, ou la parole manquée.

    Une demande qui ne tient plus (la guerre finie, une trêve jurée entre-temps) se refuse sans rien coûter.
    L'IA garde ce qu'elle a pesé ; le joueur garde ses raisons pour lui.
    """
    lecture = Lecture(monde)
    guerre = next((g for g in monde.guerres if g.identifiant == demande.guerre), None)
    if demande.sorte in MARCHES:
        tient = _foncier.refus_de_conclure(lecture, demande) is None
    elif demande.sorte == _vassalite.HOMMAGE:
        tient = _vassalite.refus_de_l_hommage(lecture, demande.de, demande.a) is None
    elif demande.sorte == _empire.TITRE:
        tient = _empire.refus_de_l_accorder(lecture, demande) is None
    elif demande.sorte == ALLIANCE:
        tient = (refus_de_traiter(lecture, demande.de, demande.a) is None and demande.de not in lecture.ennemis(demande.a)
                 and not lecture.lies(demande.de, demande.a)
                 and _refus_des_deux_camps(lecture, demande.de, demande.a) is None)
    else:
        tient = guerre is not None and refus_d_aider(lecture, demande.a, demande.de, guerre) is None
    reponse = {"tick": monde.ticks_ecoules, "total": None, "raisons": None}
    if tient and demande.a != monde.maison_du_joueur:
        pesee = peser_une_demande(lecture, demande, guerre)
        reponse |= {"total": pesee["total"], "raisons": pesee["raisons"]}
    close = replace(demande, etat=etat if tient or etat != ACCEPTEE else REFUSEE, reponse=reponse)
    monde.demandes = [close if d.identifiant == demande.identifiant else d for d in monde.demandes]
    if not tient:
        return
    if demande.sorte in MARCHES:
        if etat == ACCEPTEE:
            _foncier.conclure(monde, demande)
    elif demande.sorte == _vassalite.HOMMAGE:
        if etat == ACCEPTEE:
            _vassalite.changer_de_suzerain(monde, demande.de, demande.a)
    elif demande.sorte == _empire.TITRE:
        if etat == ACCEPTEE:
            _empire.accorder(monde, demande)
        else:
            _retenir(monde, [(demande.de, demande.a, TITRE_REFUSE)])
    elif demande.sorte == ALLIANCE:
        if etat == ACCEPTEE:
            # L'alliance prend la place d'une garantie ; une alliance jurée entre-temps suffit.
            anciennes = _promesses_entre(monde, demande.de, demande.a)
            if all(lien.sorte == GARANTIE for lien in anciennes):
                monde.alliances = [lien for lien in monde.alliances if lien not in anciennes]
                _promettre(monde, *sorted((demande.de, demande.a)), ALLIANCE, REGLE_ALLIANCE)
    elif etat == ACCEPTEE:
        _changer_la_guerre(monde, replace(guerre, allies=(*guerre.allies, (demande.a, demande.de, monde.ticks_ecoules))))
        _retenir(monde, [(demande.de, demande.a, APPEL_HONORE)])
    elif demande.de == guerre.agresseur:
        # Nul n'a promis d'attaquer : l'allié qui reste chez lui déçoit, sans manquer à sa parole.
        _retenir(monde, [(demande.de, demande.a, APPEL_DECLINE)])
    else:
        _finir(monde, [(lien, FIN_REFUS, demande.a) for lien in _promesses_entre(monde, demande.de, demande.a)])
        _perdre_du_renom(monde, demande.a, lecture.regles.gestes["refus_renom"])
        _retenir(monde, [(demande.de, demande.a, APPEL_REFUSE)])


# --- Le maillon de la diplomatie ------------------------------------------------------------

def _promises_a_l_agresseur(monde) -> set:
    """Les promesses (`id`) d'un pays au camp qui attaque, quand il a promis aux deux camps de la même guerre. Tant
    qu'un camp attend sa réponse, il n'a pas choisi."""
    promis = {}
    for lien in monde.alliances:
        promis.setdefault(lien.a, {})[lien.b] = lien
        if lien.sorte == ALLIANCE:
            promis.setdefault(lien.b, {})[lien.a] = lien
    attendus = {(d.a, d.guerre) for d in monde.demandes if d.sorte == APPEL and d.etat == EN_ATTENTE}
    trouvees = set()
    for guerre in monde.guerres:
        attaquants, attaques = camps(guerre)
        trouvees |= {id(liens[m]) for maison, liens in promis.items()
                     if (maison, guerre.identifiant) not in attendus and not liens.keys().isdisjoint(attaques)
                     for m in attaquants if m in liens}
    return trouvees


def _faits_des_promesses(monde) -> tuple:
    """Ce dont dépend la fin d'une promesse. Chacun se remplace quand il change, jamais en place."""
    foncier = _foncier.foncier_de(monde)
    return (monde.alliances, monde.guerres, monde.demandes, monde.liens_des_maisons, monde.prises, monde.paix,
            None if foncier is None else foncier.ventes)


def noter_les_promesses_jugees(monde) -> None:
    """Les promesses tiennent devant les faits du jour : elles se rejugent au premier d'entre eux qui change."""
    vars(monde)["_promesses_jugees"] = _faits_des_promesses(monde)


def _promesses_a_rejuger(monde) -> bool:
    jugees = vars(monde).get("_promesses_jugees")
    return jugees is None or not all(map(operator.is_, jugees, _faits_des_promesses(monde)))


def _defaire_les_promesses_mortes(monde) -> None:
    """Une promesse tombe d'elle-même quand la guerre oppose les deux pays, quand l'un prête hommage à l'autre, quand il
    a promis aux deux camps d'une guerre (celle faite au camp qui attaque), ou quand l'un des deux ne tient plus de terre."""
    lecture, paires = Lecture(monde), couples(monde.guerres)
    a_l_agresseur = _promises_a_l_agresseur(monde)

    def cause(lien):
        une, autre = set(lecture.chaine(lien.a)), set(lecture.chaine(lien.b))
        if lien.a in autre or lien.b in une:
            return FIN_HOMMAGE
        if en_conflit(paires, une, autre):
            return FIN_GUERRE
        if id(lien) in a_l_agresseur:
            return FIN_DEUX_CAMPS
        return None if lecture.cellules(lien.a) and lecture.cellules(lien.b) else FIN_SANS_TERRE

    fins = [(lien, cause(lien), None) for lien in monde.alliances]
    if any(pourquoi is not None for _lien, pourquoi, _par in fins):
        _finir(monde, [fin for fin in fins if fin[1] is not None])
    noter_les_promesses_jugees(monde)


def avancer(monde) -> None:
    """Un jour de diplomatie : une demande restée trop longtemps sans réponse vaut un refus, l'appel d'une guerre finie
    s'éteint, les vieilles demandes et les promesses finies depuis longtemps s'oublient, et les promesses que les faits
    ont défaites tombent."""
    if not getattr(monde, "liens_des_maisons", None):
        return
    regles, tick = charger_regles(), monde.ticks_ecoules
    garde = _ticks(regles.gestes["demandes_gardees_jours"])
    if monde.alliances_finies and tick - next(iter(monde.alliances_finies))["fin"] >= garde:
        monde.alliances_finies = [finie for finie in monde.alliances_finies if tick - finie["fin"] < garde]
    if monde.demandes:
        ouvertes = {g.identifiant for g in monde.guerres}
        gardees = [d for d in monde.demandes if (
            tick - d.tick < garde if d.etat != EN_ATTENTE else d.sorte != APPEL or d.guerre in ouvertes)]
        if len(gardees) != len(monde.demandes):
            monde.demandes = gardees
        attentes = {sorte: _ticks(jours_pour_repondre(sorte, regles)) for sorte in {d.sorte for d in gardees}}
        for demande in [d for d in gardees if d.etat == EN_ATTENTE and tick - d.tick >= attentes[d.sorte]]:
            _clore(monde, demande, SANS_REPONSE)
    if monde.alliances and _promesses_a_rejuger(monde):
        _defaire_les_promesses_mortes(monde)
