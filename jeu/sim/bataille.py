"""La bataille : deux camps sur un champ, pas à pas, jusqu'au vainqueur.

Le module est pur : il reçoit les camps, le champ (`sim/champ.py`), la graine et
les règles (`data/bataille.toml`, niveau 2) et ne touche à rien d'autre. Les
ordres du joueur et ceux des capitaines (`sim/capitaine.py`) passent par la même
vérification et le même journal : l'entrée et le journal rejouent la bataille.

Un champ qui porte une place (`champ.place`) fait de la bataille un assaut : `sim/assaut.py` y dit
où chacun se tient et par où il passe, et tout le reste se calcule ici, de la même façon.

Chaque pas se calcule sur l'état de son début puis s'applique d'un coup : aucun
camp n'agit le premier. Le hasard est celui d'un `random.Random` propre à la
bataille, et aucune fonction transcendante n'entre dans le calcul (`math.sqrt`
seulement) : le PC et le VPS rendent les mêmes bits.

Les tables « par arme » suivent l'ordre de `ARMES`.
"""
from dataclasses import dataclass, field
import math
import random

from sim import champ as _champ
from sim.champ import BOIS, EAU, BatailleInvalide, Champ, entier, liste, nombre, table
from sim.lecture_toml import lire_toml
from sim.lieux import partager

ARMES = ("pietons", "tireurs", "cavaliers")
PIETONS, TIREURS, CAVALIERS = range(len(ARMES))
ROLES = ("assaillant", "defenseur")
COMMANDES = ("joueur", "capitaine")
JOUEUR, CAPITAINE = COMMANDES
ORDRES = ("tenir", "avancer", "charger", "tirer", "se_replier", "garnir", "escalader", "enfoncer")
ATTITUDES = ("immobile", "marche", "charge", "tir", "melee", "deroute", "partie", "retiree")
TENIR, AVANCER, CHARGER, TIRER, SE_REPLIER, GARNIR, ESCALADER, ENFONCER = ORDRES
# Ceux qui visent un pan de mur ou une porte, et ne se donnent que devant une place.
_ORDRES_D_ASSAUT = (GARNIR, ESCALADER, ENFONCER)
IMMOBILE, MARCHE, CHARGE, TIR, MELEE, DEROUTE, PARTIE, RETIREE = ATTITUDES
# De quel côté une troupe est prise.
FRONT, FLANC, DOS = range(len(("front", "flanc", "dos")))
_CHAMPS_D_UN_ORDRE = ("troupe", "ordre", "x_m", "y_m", "face", "front_m", "cible")
_CHAMPS_PERMIS = {"tenir": ("face", "front_m"), "avancer": ("x_m", "y_m", "face", "front_m"),
                  "charger": ("cible",), "tirer": ("cible",), "se_replier": (),
                  "garnir": ("cible",), "escalader": ("cible",), "enfoncer": ("cible",)}
_COMPTES = ("morts", "blesses", "fuyards", "restent")
_COMPETENCE_MAXIMALE = 10
_MOITIE = 0.5
# Les arrondis du document servi ; l'état, lui, ne s'arrondit jamais.
_METRES = 1
_PARTS = 2
_FACE = 3
# Le voisinage se recalcule tous les tant de pas, avec la marge de ce que deux troupes parcourent entre-temps.
_PAS_DU_VOISINAGE = 3
_MARGE_DU_VOISINAGE_M = 180.0
# Des amis plus écartés que cela ne se recouvriront pas avant le prochain calcul.
_MARGE_DES_AMIS_M = 100.0
# Au-delà de cet écart, un ennemi ne borne pas la marche.
_GARDE_M = 25.0
# Le cosinus du demi-angle dans lequel un tireur fait face à sa cible.
_COSINUS_DE_TIR = 0.7
# Sous ce cosinus, la nouvelle face est à l'opposé : la troupe pivote par le flanc.
_COSINUS_OPPOSE = -0.9
_ARRIVE_M = 1.0
# Deux troupes amies qui se recouvrent s'écartent au plus de tant de mètres par pas.
_ECART_PAR_PAS_M = 8.0
# Un tireur s'approche jusqu'à cette part de sa portée.
_APPROCHE_DE_TIR = 0.75
# La part de la largeur du champ que le déploiement occupe au plus.
_PART_DEPLOYEE = 0.95
# Au pas de charge, une troupe à pied a son élan sur cette part de sa course.
_PART_DE_L_ELAN_A_PIED = 0.5
# Des piétons, une troupe sur tant se tient en seconde ligne.
_UNE_EN_SECONDE_LIGNE = 4
_BORNES = 2
# Un ami ne gêne un tir que s'il est au-delà de cette part du chemin vers la cible.
_PART_DU_TIR_SANS_GENE = 0.15
_HORS_ATTEINTE = math.inf


# --- Les règles ---------------------------------------------------------------

# Par section, chaque champ et sa forme : p positif, z positif ou nul, u dans [0, 1], i entier positif,
# 3p, 3z, 3i, 3u une valeur par arme, m une ligne par arme, f une fourchette.
_FORMES = {
    "temps": {"pas_s": "i", "duree_maximale_s": "i"},
    "troupes": {"hommes_par_troupe": "3i", "troupes_maximum": "i", "espacement_m": "3p", "ecart_des_rangs_m": "3p",
                "rangs": "3i", "rangs_qui_frappent": "3i", "lignes_a_m": "p", "intervalle_m": "z",
                "seconde_ligne_m": "p", "tireurs_devant_m": "p", "ailes_m": "z", "courage": "3p",
                "courage_alea": "u", "courage_du_camp_alea": "u", "courage_par_competence": "z", "competence_moyenne": "z",
                "courage_perdu_par_faim": "u"},
    "melee": {"contact_m": "p", "coups": "m", "facteur_flanc": "p", "facteur_dos": "p", "riposte_de_cote": "u",
              "pente_par_m": "z", "pente_maximale": "u", "perte_de_vigueur_par_fatigue": "u",
              "bonus_de_charge_a_pied": "z", "duree_de_l_elan_s": "z"},
    "poussee": {"rangs_maximum": "i", "masse": "3p", "recul_m_par_s": "z", "ecart_minimal": "u",
                "peur_par_m_de_recul": "z"},
    "charge": {"elan_minimal_m": "p", "galop_sur_les_derniers_m": "p", "course_sur_les_derniers_m": "p",
               "vitesse_de_galop_m_par_s": "p", "vitesse_de_course_m_par_s": "p", "pertes_au_choc": "z",
               "facteur_flanc": "p", "facteur_dos": "p", "peur_de_choc": "z", "peur_de_flanc": "z",
               "pertes_sur_les_piques": "z", "peur_sur_les_piques": "z", "peur_de_charge_a_pied": "z"},
    "tir": {"portee_m": "p", "traits": "i", "cadence_par_s": "p", "precision_a_bout_portant": "u",
            "precision_a_portee": "u", "couverture_des_pavois": "u", "couverture_du_bois": "u",
            "bonus_par_m_de_hauteur": "z", "hauteur_maximale": "u", "gene_des_amis": "u", "reception": "3p"},
    "pertes": {"part_des_morts": "u", "part_des_morts_des_fuyards": "u", "part_prise_a_la_deroute": "u", "alea": "f"},
    "peur": {"par_part_perdue": "z", "poids_des_pertes_au_tir": "u", "de_flanc_par_s": "z", "de_dos_par_s": "z", "melee_par_s": "z",
             "par_ami_en_deroute": "z", "poids_de_la_deroute": "3z", "rayon_des_amis_m": "p", "amplification_de_fatigue": "z",
             "repos_par_s": "z", "loin_m": "p", "ralliement_peur": "u", "ralliements_maximum": "i",
             "peur_apres_ralliement": "u", "fuyards_par_s": "u", "poursuite_par_s": "u"},
    "fatigue": {"marche_par_s": "z", "course_par_s": "z", "montee_par_m": "z", "melee_par_s": "z",
                "repos_par_s": "z"},
    "marche": {"vitesse_m_par_s": "3p", "vitesse_de_fuite_m_par_s": "3p", "perte_par_fatigue": "u",
               "pente_par_m": "z", "vitesse_minimale_en_montee": "u", "dans_les_bois": "3u", "dans_l_eau": "3u",
               "dans_la_boue": "3u", "dans_la_neige": "3u", "rotation_par_s": "p"},
    "capitaine": {"toutes_les_s": "i", "avantage_pour_attaquer": "p", "ligne_de_charge_m": "p",
                  "tireurs_reculent_a_m": "z", "tireurs_attaquent_a": "u", "tireurs_derriere_m": "p", "charge_des_cavaliers_m": "p",
                  "cavaliers_attendent_a_m": "p", "abri_des_tireurs_m": "z", "rattrapage_de_la_ligne_m": "p", "repli_sous_la_part": "u", "repli_si_pertes_depuis": "u",
                  "reserve_a_m": "p"},
    "rencontre": {"jours_de_faim_pleine": "i", "fatigue_de_la_marche": "u", "force_perdue_par_faim": "u",
                  "force_perdue_par_fatigue": "u", "force_par_competence": "z", "rapport_pour_livrer": "z",
                  "vivres_laisses": "u", "vivres_perdus": "u"},
    "assaut": {"troupes_maximum": "i", "hommes_par_troupe_dehors": "3i", "hommes_par_troupe_dedans": "3i", "marge_du_champ_m": "p",
               "deploiement_m": "p", "metres_par_guetteur": "p", "guet_au_plus": "u", "guet_au_dela_m": "p", "tir_a_la_part_de_portee": "u", "acharnement": "p", "allure_pressee": "p", "attente_s": "p", "detour_au_plus": "p", "colonne_au_plus_m": "p", "breche_m": "p", "porte_m": "p", "hauteur_du_mur_m": "p",
               "front_au_mur_m": "p", "metres_par_echelle": "p", "hommes_par_echelle_et_s": "p",
               "defenseurs_par_echelle": "i", "avantage_du_parapet": "z", "avantage_d_une_tour": "z", "coup_a_l_echelle": "u",
               "couverture_des_creneaux": "u", "traits_d_une_tour": "z", "porte_resiste": "p", "porte_sans_tour": "u",
               "porte_du_chateau": "p",
               "hommes_au_belier": "i", "aux_haches": "u", "defenseurs_a_la_porte": "i", "front_aux_escaliers": "p",
               "ouvrir_une_porte_s": "p", "pres_d_une_porte_m": "p", "machine_tire_tous_les_pas": "i", "machine_use": "u",
               "machine_tue": "z", "machine_effraie": "z", "maisons_brulees_par_s": "z", "torche_m": "p",
               "coeur_a_tenir_s": "p", "coeur_tenu_a": "p", "submerges_a": "p", "garnison_brisee_a": "u", "peur_du_coeur_par_s": "z"},
    "capitaine_d_assaut": {"renonce_si_pertes": "u", "renonce_au_plus_tard": "u", "part_a_l_echelle": "u", "ecart_des_attaques_m": "p", "peur_qui_appelle": "u",
                           "secteur_m": "p", "reserve_au_mur_m": "p", "ligne_de_reserve_m": "p", "ecart_des_tireurs_m": "p", "hommes_qui_doublent_une_porte": "p",
                           "detour_qui_double_m": "p", "hommes_par_metre_ouvert": "p", "charge_en_vue_m": "p", "contre_une_troupe": "i", "troupes_au_chateau": "i",
                           "repli_au_chateau": "p", "porte_a_garder": "u", "entree_menacee_m": "p", "par_passage": "i",
                           "pres_du_passage_m": "p", "menace_a_m": "p", "menace_entiere_m": "p",
                           "assaillants_par_garde": "p", "contre_attaque_a": "p"},
}


@dataclass(frozen=True)
class Regles:
    temps: dict
    champ: dict
    armes: dict
    troupes: dict
    melee: dict
    poussee: dict
    charge: dict
    tir: dict
    pertes: dict
    peur: dict
    fatigue: dict
    marche: dict
    capitaine: dict
    rencontre: dict
    assaut: dict
    capitaine_d_assaut: dict


def _valeur(forme, brute, ou):
    taille = len(ARMES)
    if forme == "i":
        return entier(brute, ou)
    if forme == "p":
        return nombre(brute, ou)
    if forme == "z":
        return nombre(brute, ou, strict=False)
    if forme == "u":
        return nombre(brute, ou, 0, 1, strict=False)
    if forme == "f":
        bas, haut = (nombre(v, ou, strict=False) for v in liste(brute, ou, _BORNES))
        if haut < bas:
            raise BatailleInvalide(f"{ou} : la borne haute est sous la borne basse")
        return bas, haut
    if forme == "m":
        return tuple(tuple(nombre(v, ou, strict=False) for v in liste(ligne, ou, taille))
                     for ligne in liste(brute, ou, taille))
    return tuple(_valeur(forme[-1], v, ou) for v in liste(brute, ou, taille))


def lire_regles(document) -> Regles:
    """Valide un document déjà lu."""
    table(document, "document de la bataille", (*_FORMES, "champ", "armes"))
    lues = {}
    for section, formes in _FORMES.items():
        brute = table(document[section], section, formes)
        lues[section] = {nom: _valeur(forme, brute[nom], f"{section}.{nom}") for nom, forme in formes.items()}
    lues["champ"] = _champ.lire_regles_du_champ(document["champ"])
    armes = table(document["armes"], "armes", ("tireurs", "cavaliers"))
    lues["armes"] = {}
    for arme in ("tireurs", "cavaliers"):
        brute = table(armes[arme], f"armes.{arme}", _champ.RELIEFS)
        lues["armes"][arme] = {r: nombre(brute[r], f"armes.{arme}.{r}", 0, 1, strict=False) for r in _champ.RELIEFS}
    for relief in _champ.RELIEFS:
        if lues["armes"]["tireurs"][relief] + lues["armes"]["cavaliers"][relief] > 1:
            raise BatailleInvalide(f"armes : plus de tireurs et de cavaliers que d'hommes en {relief}")
    if lues["temps"]["duree_maximale_s"] % lues["temps"]["pas_s"]:
        raise BatailleInvalide("temps.duree_maximale_s : un multiple du pas est attendu")
    if lues["capitaine"]["toutes_les_s"] % lues["temps"]["pas_s"]:
        raise BatailleInvalide("capitaine.toutes_les_s : un multiple du pas est attendu")
    return Regles(**lues)


def charger_regles(chemin=None) -> Regles:
    return lire_regles(lire_toml(chemin if chemin is not None else _champ.CHEMIN))


# --- L'entrée ------------------------------------------------------------------

@dataclass(frozen=True)
class ArmeeEngagee:
    """Une armée qui entre en bataille : ses hommes par arme, sa faim, sa fatigue et ce que vaut son courage auprès
    de celui d'une levée (la milice d'une ville en a moins)."""

    identifiant: int
    effectifs_par_arme: dict
    faim: float = 0.0
    fatigue: float = 0.0
    courage: float = 1.0


@dataclass(frozen=True)
class Camp:
    """Un camp : sa maison, son rôle, la valeur de son chef à la guerre et ses armées.

    `commande` dit qui le mène : le joueur, ou le capitaine. Dans les deux cas le
    capitaine mène les troupes auxquelles le joueur n'a rien ordonné.
    """

    maison: str
    role: str
    competence: float
    armees: tuple
    commande: str = "capitaine"
    # Ce que l'assiégeant a bâti pour l'assaut (`assaut.Moyens`).
    moyens: tuple | None = None


@dataclass(frozen=True)
class Ordre:
    troupe: int
    ordre: str
    x_m: float | None = None
    y_m: float | None = None
    face: tuple | None = None
    front_m: float | None = None
    cible: int | None = None


def repartir_les_armes(effectifs, relief_de, regles=None) -> tuple:
    """Les hommes d'une armée entre les armes, d'après le relief du lieu d'origine de chacun.

    `effectifs` : `((cell_id, rang, hommes), …)` ; `relief_de(cell_id)` : le relief. Rend
    `(effectifs_par_arme, lieux_par_arme)`, ce dernier donnant par arme les
    `(cell_id, rang, hommes)` qui la composent. Les comptes sont entiers et leur somme exacte.
    """
    regles = charger_regles() if regles is None else regles
    totaux = dict.fromkeys(ARMES, 0)
    lieux = {arme: [] for arme in ARMES}
    for cell_id, rang, hommes in effectifs:
        relief = relief_de(cell_id)
        tireurs, cavaliers = regles.armes["tireurs"][relief], regles.armes["cavaliers"][relief]
        parts = partager(entier(hommes, "hommes", 0), (max(0.0, 1.0 - tireurs - cavaliers), tireurs, cavaliers))
        for arme, part in zip(ARMES, parts):
            if part:
                totaux[arme] += part
                lieux[arme].append((cell_id, rang, part))
    return totaux, {arme: tuple(valeurs) for arme, valeurs in lieux.items()}


def _verifier_les_camps(camps) -> tuple:
    camps = tuple(camps)
    if len(camps) != len(ROLES) or sorted(c.role for c in camps) != list(ROLES) or camps[0].role != ROLES[0]:
        raise BatailleInvalide("camps : l'assaillant puis le défenseur sont attendus")
    for camp in camps:
        if camp.commande not in COMMANDES:
            raise BatailleInvalide(f"commande inconnue : {camp.commande!r}")
        nombre(camp.competence, "competence", 0, _COMPETENCE_MAXIMALE, strict=False)
        hommes = 0
        for armee in camp.armees:
            par_arme = table(armee.effectifs_par_arme, "effectifs_par_arme", ARMES)
            hommes += sum(entier(par_arme[arme], f"effectifs_par_arme.{arme}", 0) for arme in ARMES)
            nombre(armee.faim, "faim", 0, 1, strict=False)
            nombre(armee.fatigue, "fatigue", 0, 1, strict=False)
            nombre(armee.courage, "courage")
        if not hommes:
            raise BatailleInvalide("camps : chaque camp a au moins un homme")
    return camps


# --- Une troupe ------------------------------------------------------------------

class Troupe:
    """L'état d'une troupe. `x`, `y` : son centre ; `fx`, `fy` : sa face, de longueur 1.

    `hommes + morts + blesses + fuyards == hommes_au_depart` à tout pas.
    """

    __slots__ = (
        "identifiant", "camp", "armee", "arme", "hommes_au_depart", "files_au_depart", "files", "espacement",
        "ecart_rangs", "x", "y", "fx", "fy", "hommes", "morts", "blesses", "fuyards", "peur", "fatigue",
        "traits", "courage", "elan", "ardeur", "ordre", "ox", "oy", "oface", "ofront", "ocible", "du_joueur",
        "attitude", "cible", "en_champ", "en_deroute", "en_marche", "ralliements", "reserve", "reste_pertes",
        "reste_morts", "reste_fuite", "front", "profondeur", "demi_front", "demi_profondeur", "rayon",
        # Ce que le pas en cours calcule.
        "amis", "ennemi", "distance", "bornes", "perte", "perte_au_tir", "dpeur", "effroi", "melee", "de_front", "adversaire",
        "h", "terrain", "nx", "ny", "nfx", "nfy", "px", "py", "pas_m", "allure",
        # L'arme dont elle vient, qui combat à pied devant une place, et ce que vaut son coup là où elle est.
        "origine", "avantage", "ancree",
        # Dans un assaut (`sim/assaut.py`) : où elle est, par où elle va, et son ouvrage.
        "lieu", "voie", "route", "pan", "etendue", "colonne", "echelles", "franchis", "entree", "u_du_pan", "torche", "attente", "but",
    )

    def __init__(self):
        self.ox = self.oy = self.oface = self.ofront = self.ocible = self.cible = None
        self.elan = self.ardeur = 0.0
        self.peur = 0.0
        self.morts = self.blesses = self.fuyards = self.ralliements = 0
        self.reste_pertes = self.reste_morts = self.reste_fuite = 0.0
        self.ordre = TENIR
        self.attitude = IMMOBILE
        self.en_champ = True
        self.en_deroute = self.en_marche = self.du_joueur = self.reserve = False
        self.amis, self.bornes = [], []
        self.ennemi, self.adversaire, self.distance = None, None, _HORS_ATTEINTE
        self.perte = self.perte_au_tir = self.dpeur = self.effroi = self.px = self.py = self.pas_m = self.h = 0.0
        self.melee = self.de_front = False
        self.terrain = 0
        self.allure = IMMOBILE
        self.avantage, self.ancree = 1.0, False
        self.lieu = self.voie = self.route = self.pan = self.entree = self.u_du_pan = self.but = None
        self.etendue = self.colonne = self.franchis = self.torche = self.attente = 0.0
        self.echelles = 0

    @property
    def en_ordre(self) -> bool:
        return self.en_champ and not self.en_deroute and self.hommes > 0

    def former(self):
        """Le front et la profondeur d'après les hommes : les rangs se resserrent quand les hommes tombent. Sur un
        pan de mur (`etendue`), ils se répandent sur deux rangs au plus ; dans une rue, la file s'arrête à `colonne`
        mètres, et le reste prend les rues voisines."""
        hommes = self.hommes
        files = self.files if self.files < hommes else (hommes or 1)
        self.front = files * self.espacement
        self.profondeur = -(-hommes // files) * self.ecart_rangs
        if self.etendue:
            self.front = min(self.etendue, (hommes or 1) * self.espacement)
            self.profondeur = self.ecart_rangs + self.ecart_rangs
        elif self.colonne and self.profondeur > self.colonne:
            self.profondeur = self.colonne
        self.demi_front = self.front * _MOITIE
        self.demi_profondeur = self.profondeur * _MOITIE
        self.rayon = self.demi_front + self.demi_profondeur


# --- La bataille -------------------------------------------------------------------

@dataclass
class Bataille:
    contexte: dict
    camps: tuple
    champ: Champ
    graine: int | str
    regles: Regles
    suivie: bool
    rng: random.Random
    troupes: list
    pas: int = 0
    ordres: list = field(default_factory=list)
    lus: int = 0
    faits: list = field(default_factory=list)
    deroulement: list = field(default_factory=list)
    issue: dict | None = None
    rejeu: bool = False
    # Par camp, la façon dont sa dernière troupe en ordre a quitté le combat : « deroute » ou « repli ».
    dernier_depart: list = field(default_factory=lambda: ["deroute"] * len(ROLES))
    # Les couples ennemis assez proches pour compter, et ceux qui se touchaient au pas précédent.
    paires: list = field(default_factory=list)
    paires_amies: list = field(default_factory=list)
    au_contact: dict = field(default_factory=dict)
    # Les tables de la marche, dans l'ordre où `allonge` les lit, et la place qu'on assaille.
    allures: tuple = ()
    assaut: object = None
    tireurs: tuple = ()

    def camp_de(self, identifiant) -> list:
        return [t for t in self.troupes if t.camp == identifiant]


def _nombre_de_troupes(hommes_par_arme, par_troupe, maximum) -> list:
    """Par `(armée, arme)`, le nombre de troupes : la taille voulue, grossie au-delà du maximum du camp."""
    comptes = [max(1, min(hommes, int(hommes / par_troupe[arme] + _MOITIE)))
               for _armee, arme, hommes in hommes_par_arme]
    while sum(comptes) > maximum:
        choix = [(hommes / compte / par_troupe[arme], i)
                 for i, ((_armee, arme, hommes), compte) in enumerate(zip(hommes_par_arme, comptes)) if compte > 1]
        if not choix:
            break
        comptes[min(choix)[1]] -= 1
    return comptes


def _lever_les_troupes(camps, regles, rng, a_l_assaut) -> list:
    """Les troupes des deux camps. À l'assaut, elles sont plus petites derrière les murs, et les cavaliers ont mis pied
    à terre : ils gardent leur courage et combattent en piétons."""
    r, a = regles.troupes, regles.assaut
    tailles, maximum = (r["hommes_par_troupe"], r["hommes_par_troupe"]), r["troupes_maximum"]
    if a_l_assaut:
        tailles, maximum = (a["hommes_par_troupe_dehors"], a["hommes_par_troupe_dedans"]), a["troupes_maximum"]
    troupes = []
    for numero, camp in enumerate(camps):
        hommes_par_arme = [(armee, arme, armee.effectifs_par_arme[nom]) for armee in camp.armees
                           for arme, nom in enumerate(ARMES) if armee.effectifs_par_arme[nom]]
        competence = 1.0 + r["courage_par_competence"] * (camp.competence - r["competence_moyenne"])
        # L'humeur du camp ce jour-là, la même pour toutes ses troupes.
        du_jour = rng.uniform(-r["courage_du_camp_alea"], r["courage_du_camp_alea"])
        for (armee, origine, hommes), compte in zip(hommes_par_arme, _nombre_de_troupes(hommes_par_arme, tailles[numero], maximum)):
            base, reste = divmod(hommes, compte)
            arme = PIETONS if a_l_assaut and origine == CAVALIERS else origine
            for i in range(compte):
                t = Troupe()
                t.identifiant, t.camp, t.armee, t.arme, t.origine = len(troupes), numero, armee.identifiant, arme, origine
                t.hommes = t.hommes_au_depart = base + (1 if i < reste else 0)
                rangs = r["rangs"][arme]
                t.files = t.files_au_depart = -(-t.hommes // rangs)
                t.espacement, t.ecart_rangs = r["espacement_m"][arme], r["ecart_des_rangs_m"][arme]
                t.courage = (r["courage"][origine] * competence
                             * (1.0 + rng.uniform(-r["courage_alea"], r["courage_alea"]) + du_jour)
                             * (1.0 - r["courage_perdu_par_faim"] * armee.faim) * armee.courage)
                t.fatigue = float(armee.fatigue)
                t.traits = float(regles.tir["traits"]) if arme == TIREURS else 0.0
                troupes.append(t)
    return troupes


def _ranger(troupes, intervalle) -> list:
    """Les positions latérales d'une ligne de troupes côte à côte, centrée."""
    total = sum(t.front for t in troupes) + intervalle * max(0, len(troupes) - 1)
    u, places = -total * _MOITIE, []
    for t in troupes:
        places.append((t, u + t.demi_front))
        u += t.front + intervalle
    return places


def placements(troupes, r) -> list:
    """Le déploiement d'un camp dans son propre repère : `(troupe, latéral, recul derrière la ligne)`."""
    pietons = [t for t in troupes if t.arme == PIETONS]
    tireurs = [t for t in troupes if t.arme == TIREURS]
    cavaliers = [t for t in troupes if t.arme == CAVALIERS]
    seconde = len(pietons) // _UNE_EN_SECONDE_LIGNE
    premiere = pietons[:len(pietons) - seconde]
    places = [(t, u, 0.0) for t, u in _ranger(premiere, r["intervalle_m"])]
    places += [(t, u, r["seconde_ligne_m"]) for t, u in _ranger(pietons[len(premiere):], r["intervalle_m"])]
    places += [(t, u, -r["tireurs_devant_m"]) for t, u in _ranger(tireurs, r["intervalle_m"])]
    for t in pietons[len(premiere):]:
        t.reserve = True
    bord = max((abs(u) + t.demi_front for t, u, _d in places), default=0.0) + r["ailes_m"]
    bords = [bord, bord]
    for i, t in enumerate(cavaliers):
        aile = i % len(bords)
        u = bords[aile] + t.demi_front
        bords[aile] += t.front + r["intervalle_m"]
        places.append((t, u if aile else -u, 0.0))
    return places


def _deployer(troupes, regles, champ):
    r = regles.troupes
    for t in troupes:
        t.former()
    demi = champ.largeur_m * _MOITIE * _PART_DEPLOYEE
    for numero, sens in enumerate((1.0, -1.0)):
        camp = [t for t in troupes if t.camp == numero]
        places = placements(camp, r)
        large = max(abs(u) + t.demi_front for t, u, _d in places)
        while large > demi and any(t.files > 1 for t in camp):
            # Trop large pour le champ : les troupes rétrécissent leur front et s'approfondissent.
            for t in camp:
                t.files = t.files_au_depart = max(1, int(t.files * demi / large))
                t.former()
            places = placements(camp, r)
            large = max(abs(u) + t.demi_front for t, u, _d in places)
        for t, u, recul in places:
            t.x = sens * u
            t.y = -sens * (r["lignes_a_m"] * _MOITIE + recul)
            t.fx, t.fy = 0.0, sens


def preparer(contexte, camps, champ, graine, regles, suivie=False) -> Bataille:
    """La bataille au pas 0, déployée. `contexte` : `identifiant, tick, date, cell_id, rang, guerre`,
    et au besoin `etat` et `chef` (le personnage à la tête de chaque camp, ou None)."""
    camps = _verifier_les_camps(camps)
    rng = random.Random(graine)
    troupes = _lever_les_troupes(camps, regles, rng, champ.place is not None)
    bataille = Bataille(dict(contexte), camps, champ, graine, regles, bool(suivie), rng, troupes)
    bataille.allures = _tables_de_la_marche(regles, champ)
    bataille.tireurs = tuple(t for t in troupes if t.arme == TIREURS)
    if champ.place is None:
        _deployer(troupes, regles, champ)
    else:
        from sim.assaut import Assaut
        bataille.assaut = Assaut(bataille)
        bataille.assaut.deployer(bataille)
    for t in troupes:
        a_sa_hauteur(bataille, t)
    bataille.deroulement.append(_photo(bataille))
    return bataille


def a_sa_hauteur(bataille, t):
    """Le sol sous une troupe qu'on vient de poser, et sa hauteur : celle du mur en plus pour qui se tient dessus."""
    champ = bataille.champ
    noeud = champ.noeud(t.x, t.y)
    t.terrain, t.h = champ.terrain[noeud], champ.hauteurs[noeud]
    if t.etendue:
        t.h += bataille.assaut.hauteur_du_mur_m


# --- Les ordres ---------------------------------------------------------------------
#
# Un refus de forme (champ, type) garde ce qu'il a reçu : seul un client mal écrit le voit.
# Un refus de jeu se lit tel quel par le joueur et ne nomme aucun identifiant.

def _est_un_entier(valeur) -> bool:
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def _est_un_nombre(valeur) -> bool:
    return isinstance(valeur, (int, float)) and not isinstance(valeur, bool) and math.isfinite(valeur)


def _refus_de_cible(bataille, camp, cible):
    if not _est_un_entier(cible) or not 0 <= cible < len(bataille.troupes):
        return f"cible : troupe inconnue, reçu {cible!r}"
    visee = bataille.troupes[cible]
    if visee.camp == camp:
        return "on n'attaque qu'une troupe ennemie"
    if not visee.en_champ:
        return "cette troupe ennemie n'est plus sur le champ"
    return None


def verifier_ordre(bataille, camp, brut) -> tuple:
    """`(refus, None)` ou `(None, Ordre)` pour l'ordre `brut` (un dictionnaire) donné par le camp `camp` (0 ou 1)."""
    if not isinstance(brut, dict) or not set(brut) <= set(_CHAMPS_D_UN_ORDRE):
        return f"ordre : champs {list(_CHAMPS_D_UN_ORDRE)} attendus, reçu {brut!r}", None
    identifiant, ordre = brut.get("troupe"), brut.get("ordre")
    if ordre not in ORDRES:
        return f"ordre inconnu : reçu {ordre!r}", None
    donnes = {c: brut[c] for c in _CHAMPS_D_UN_ORDRE[_BORNES:] if brut.get(c) is not None}
    en_trop = sorted(set(donnes) - set(_CHAMPS_PERMIS[ordre]))
    if en_trop:
        return f"{ordre} : champs {en_trop} inattendus", None
    if not _est_un_entier(identifiant):
        return f"troupe : entier attendu, reçu {identifiant!r}", None
    if bataille.issue is not None:
        return "la bataille est finie", None
    if not 0 <= identifiant < len(bataille.troupes):
        return "cette troupe n'existe pas", None
    troupe = bataille.troupes[identifiant]
    if troupe.camp != camp:
        return "cette troupe n'est pas à vous", None
    if not troupe.en_champ or troupe.hommes <= 0:
        return "cette troupe a quitté le champ", None
    if troupe.en_deroute:
        return "cette troupe est en déroute : elle n'écoute plus", None
    if ordre == AVANCER and ("x_m" not in donnes or "y_m" not in donnes):
        return "avancer : x_m et y_m sont attendus", None
    for champ in ("x_m", "y_m", "front_m"):
        if champ in donnes and not _est_un_nombre(donnes[champ]):
            return f"{champ} : nombre fini attendu, reçu {donnes[champ]!r}", None
    if "x_m" in donnes and (abs(donnes["x_m"]) > bataille.champ.largeur_m * _MOITIE
                            or abs(donnes["y_m"]) > bataille.champ.profondeur_m * _MOITIE):
        return "ce point est hors du champ", None
    if "front_m" in donnes and donnes["front_m"] <= 0:
        return "le front d'une troupe est plus large que rien", None
    face = donnes.get("face")
    if face is not None:
        if (not isinstance(face, (list, tuple)) or len(face) != _BORNES or not all(map(_est_un_nombre, face))
                or not any(face)):
            return f"face : un vecteur [x, y] non nul attendu, reçu {face!r}", None
        donnes["face"] = tuple(float(v) for v in face)
    if (ordre == CHARGER or ordre in _ORDRES_D_ASSAUT) and "cible" not in donnes:
        return f"{ordre} : cible attendue", None
    if ordre == TIRER:
        if troupe.arme != TIREURS:
            return "seuls des tireurs tirent", None
        if troupe.traits <= 0:
            return "cette troupe n'a plus de traits", None
    if ordre in _ORDRES_D_ASSAUT:
        if bataille.assaut is None:
            return "il n'y a ici ni mur ni porte", None
        if not _est_un_entier(donnes["cible"]):
            return f"cible : entier attendu, reçu {donnes['cible']!r}", None
    elif "cible" in donnes:
        refus = _refus_de_cible(bataille, camp, donnes["cible"])
        if refus is not None:
            return refus, None
    if bataille.assaut is not None:
        refus = bataille.assaut.refuser(bataille, troupe, ordre, donnes)
        if refus is not None:
            return refus, None
    return None, Ordre(identifiant, ordre, **donnes)


def ordonner(bataille, camp, ordres, de) -> list:
    """Met au prochain pas les ordres du camp `camp` (`de` : « joueur » ou « capitaine »), des `Ordre` ou des
    dictionnaires, les inscrit au journal et rend les refus. Un ordre refusé n'est pas inscrit."""
    if de not in COMMANDES:
        raise BatailleInvalide(f"ordre de qui : {de!r}")
    refus = []
    for donne in ordres:
        if isinstance(donne, Ordre):
            donne = {c: getattr(donne, c) for c in _CHAMPS_D_UN_ORDRE}
        motif, ordre = verifier_ordre(bataille, camp, donne)
        if motif is not None:
            refus.append(motif)
            continue
        ligne = {"pas": bataille.pas, "camp": camp, "de": de}
        ligne.update({c: getattr(ordre, c) for c in _CHAMPS_D_UN_ORDRE})
        if ligne["face"] is not None:
            ligne["face"] = list(ligne["face"])
        bataille.ordres.append(ligne)
    return refus


def _appliquer_les_ordres(bataille):
    ordres = bataille.ordres
    while bataille.lus < len(ordres) and ordres[bataille.lus]["pas"] <= bataille.pas:
        ligne = ordres[bataille.lus]
        bataille.lus += 1
        t = bataille.troupes[ligne["troupe"]]
        if ligne["de"] == JOUEUR:
            t.du_joueur = True
        if t.en_deroute or not t.en_champ:
            continue
        t.ordre = ligne["ordre"]
        t.ox, t.oy, t.ocible, t.ofront = ligne["x_m"], ligne["y_m"], ligne["cible"], ligne["front_m"]
        face = ligne["face"]
        if face is None:
            t.oface = None
        else:
            norme = math.sqrt(face[0] * face[0] + face[1] * face[1])
            t.oface = (face[0] / norme, face[1] / norme)
        if bataille.assaut is not None:
            bataille.assaut.recevoir(t)
        elif t.ordre != AVANCER:
            former_au_front(t)


def former_au_front(t):
    """Prend le front demandé par l'ordre, s'il y en a un."""
    if t.ofront is not None:
        t.files = max(1, min(t.hommes, int(t.ofront / t.espacement + _MOITIE)))
        t.former()


# --- Le pas ---------------------------------------------------------------------------

def _voisinage(bataille):
    """Les couples assez proches pour compter d'ici au prochain calcul, ennemis et amis."""
    seuil = max(bataille.regles.tir["portee_m"], bataille.regles.peur["loin_m"],
                bataille.regles.peur["rayon_des_amis_m"]) + _MARGE_DU_VOISINAGE_M
    presentes = [t for t in bataille.troupes if t.en_champ]
    paires = []
    for t in presentes:
        t.amis = []
    for i, a in enumerate(presentes):
        for b in presentes[i + 1:]:
            dx, dy = b.x - a.x, b.y - a.y
            limite = a.rayon + b.rayon + seuil
            if dx * dx + dy * dy < limite * limite:
                if a.camp != b.camp:
                    paires.append((a, b))
                else:
                    a.amis.append(b)
                    b.amis.append(a)
    bataille.paires = paires
    voisines = []
    for a in presentes:
        for b in a.amis:
            dx, dy = b.x - a.x, b.y - a.y
            limite = a.rayon + b.rayon + _MARGE_DES_AMIS_M
            if a.identifiant < b.identifiant and dx * dx + dy * dy < limite * limite:
                voisines.append((a, b))
    bataille.paires_amies = voisines


def contacts_des_rectangles(bataille, contact) -> list:
    """Les couples de rectangles qui se touchent : `(a, b, côté de a, longueur de a, côté de b, longueur de b)`.

    Le côté dit où est l'autre : 0 de front, 1 de flanc, 2 de dos. Note au passage l'ennemi en ordre le plus
    proche de chacun et ceux qui bornent sa marche.
    """
    contacts = []
    for a, b in bataille.paires:
        if not (a.en_champ and b.en_champ):
            continue
        dx, dy = b.x - a.x, b.y - a.y
        d2 = dx * dx + dy * dy
        if d2 < a.distance and not b.en_deroute:
            a.distance, a.ennemi = d2, b
        if d2 < b.distance and not a.en_deroute:
            b.distance, b.ennemi = d2, a
        limite = a.rayon + b.rayon + _GARDE_M
        if d2 > limite * limite:
            continue
        afx, afy, bfx, bfy = a.fx, a.fy, b.fx, b.fy
        ahf, ahd, bhf, bhd = a.demi_front, a.demi_profondeur, b.demi_front, b.demi_profondeur
        cosinus = abs(afx * bfx + afy * bfy)
        sinus = abs(afx * bfy - afy * bfx)
        # Dans le repère de a : la profondeur le long de sa face, le front en travers.
        av, au = dx * afx + dy * afy, dx * afy - dy * afx
        bv, bu = -(dx * bfx + dy * bfy), dy * bfx - dx * bfy
        a_voit_v, a_voit_u = cosinus * bhd + sinus * bhf, cosinus * bhf + sinus * bhd
        b_voit_v, b_voit_u = cosinus * ahd + sinus * ahf, cosinus * ahf + sinus * ahd
        ecart_av, ecart_au = abs(av) - ahd - a_voit_v, abs(au) - ahf - a_voit_u
        ecart_bv, ecart_bu = abs(bv) - bhd - b_voit_v, abs(bu) - bhf - b_voit_u
        ecart = max(ecart_av, ecart_au, ecart_bv, ecart_bu)
        if ecart > _GARDE_M:
            continue
        distance = math.sqrt(d2) or 1.0
        a.bornes.append((ecart, dx / distance, dy / distance, b))
        b.bornes.append((ecart, -dx / distance, -dy / distance, a))
        if ecart > contact:
            continue
        if ecart_av >= ecart_au:
            cote_a = FRONT if av >= 0 else DOS
            long_a = min(ahf, au + a_voit_u) - max(-ahf, au - a_voit_u)
        else:
            cote_a = FLANC
            long_a = min(ahd, av + a_voit_v) - max(-ahd, av - a_voit_v)
        if ecart_bv >= ecart_bu:
            cote_b = FRONT if bv >= 0 else DOS
            long_b = min(bhf, bu + b_voit_u) - max(-bhf, bu - b_voit_u)
        else:
            cote_b = FLANC
            long_b = min(bhd, bv + b_voit_v) - max(-bhd, bv - b_voit_v)
        contacts.append((a, b, cote_a, max(long_a, a.espacement), cote_b, max(long_b, b.espacement)))
    return contacts


def _melee(bataille, contacts, faits):
    """Les coups, la poussée et le choc de ceux qui viennent de se toucher."""
    r = bataille.regles
    melee, charge, poussee, peur = r.melee, r.charge, r.poussee, r.peur
    dt = r.temps["pas_s"]
    coups, frappent = melee["coups"], r.troupes["rangs_qui_frappent"]
    facteurs = (1.0, melee["facteur_flanc"], melee["facteur_dos"])
    riposte, vigueur = melee["riposte_de_cote"], melee["perte_de_vigueur_par_fatigue"]
    pente, pente_max, bonus = melee["pente_par_m"], melee["pente_maximale"], melee["bonus_de_charge_a_pied"]
    rangs_max, masse, recul = poussee["rangs_maximum"], poussee["masse"], poussee["recul_m_par_s"]
    seuil_de_poussee = poussee["ecart_minimal"]
    cote_de_peur = (0.0, peur["de_flanc_par_s"] * dt, peur["de_dos_par_s"] * dt)
    avant, au_contact = bataille.au_contact, {}
    for a, b, cote_a, long_a, cote_b, long_b in contacts:
        cle = (a.identifiant, b.identifiant)
        au_contact[cle] = True
        for t, autre, cote, longueur, cote_autre in ((a, b, cote_a, long_a, cote_b), (b, a, cote_b, long_b, cote_a)):
            t.melee = True
            if t.adversaire is None:
                t.adversaire = autre.identifiant
            if not cote:
                t.de_front = True
            t.dpeur += cote_de_peur[cote]
            if t.en_deroute:
                continue
            hommes = longueur / t.espacement * frappent[t.arme]
            if hommes > t.hommes:
                hommes = t.hommes
            hauteur = pente * (t.h - autre.h)
            hauteur = pente_max if hauteur > pente_max else -pente_max if hauteur < -pente_max else hauteur
            coup = (hommes * coups[t.arme][autre.arme] * (1.0 - vigueur * t.fatigue) * facteurs[cote_autre]
                    * (1.0 + hauteur) * dt * t.avantage)
            if cote:
                coup *= riposte
            if t.ardeur > 0:
                coup *= 1.0 + bonus
            autre.perte += coup
        if cle not in avant:
            _choc(a, b, long_a, cote_b, charge, melee, faits)
            _choc(b, a, long_b, cote_a, charge, melee, faits)
        if cote_a or cote_b or a.en_deroute or b.en_deroute or a.ancree or b.ancree:
            continue
        force_a = min(a.hommes / min(a.files, a.hommes or 1), rangs_max) * masse[a.arme] * (1.0 - vigueur * a.fatigue)
        force_b = min(b.hommes / min(b.files, b.hommes or 1), rangs_max) * masse[b.arme] * (1.0 - vigueur * b.fatigue)
        fort, faible = (a, b) if force_a >= force_b else (b, a)
        avantage = abs(force_a - force_b) / (max(force_a, force_b) or 1.0)
        if avantage > seuil_de_poussee:
            metres = recul * dt * avantage
            for t in (fort, faible):
                t.px += fort.fx * metres
                t.py += fort.fy * metres
            faible.dpeur += poussee["peur_par_m_de_recul"] * metres
    bataille.au_contact = au_contact


def _choc(t, autre, longueur, cote_autre, charge, melee, faits):
    """Ce que vaut l'élan de `t` au moment où il touche `autre`."""
    if t.en_deroute or not t.elan:
        return
    if t.arme != CAVALIERS:
        if t.elan >= charge["course_sur_les_derniers_m"] * _PART_DE_L_ELAN_A_PIED:
            t.ardeur = melee["duree_de_l_elan_s"]
            autre.dpeur += charge["peur_de_charge_a_pied"]
        return
    if t.elan < charge["elan_minimal_m"]:
        return
    # De front, les cavaliers qui touchent ; de flanc ou de dos, tout le premier rang enveloppe.
    cavaliers = min(t.files if cote_autre else longueur / t.espacement, t.hommes)
    if autre.arme == PIETONS and not cote_autre and not autre.en_marche and not autre.en_deroute:
        perte = cavaliers * charge["pertes_sur_les_piques"]
        t.perte += perte
        t.effroi += charge["peur_sur_les_piques"]
        faits.append(("piques", t.identifiant, autre.identifiant, int(perte)))
        return
    facteur = charge["facteur_dos"] if cote_autre == DOS else charge["facteur_flanc"] if cote_autre else 1.0
    perte = cavaliers * charge["pertes_au_choc"] * facteur
    autre.perte += perte
    autre.dpeur += charge["peur_de_flanc"] if cote_autre else charge["peur_de_choc"]
    faits.append(("choc", t.identifiant, autre.identifiant, int(perte)))


def _tir(bataille) -> dict:
    """Les volées des tireurs arrêtés, hors du contact, face à leur cible ; rend qui a tiré sur qui."""
    tir, assaut = bataille.regles.tir, bataille.assaut
    dt = bataille.regles.temps["pas_s"]
    portee, cadence = tir["portee_m"], tir["cadence_par_s"]
    bout, loin = tir["precision_a_bout_portant"], tir["precision_a_portee"]
    hauteur_par_m, hauteur_max = tir["bonus_par_m_de_hauteur"], tir["hauteur_maximale"]
    tirs = {}
    for t in bataille.tireurs:
        if t.melee or t.en_marche or t.en_deroute or not t.en_champ or t.traits <= 0 or t.ordre == SE_REPLIER:
            continue
        if assaut is not None:
            cible = assaut.cible_du_tir(bataille, t)
        else:
            cible = None if t.ocible is None else bataille.troupes[t.ocible]
            if cible is None or not cible.en_champ or (cible.x - t.x) * (cible.x - t.x) + (cible.y - t.y) * (cible.y - t.y) > portee * portee:
                cible = t.ennemi
        if cible is None:
            continue
        dx, dy = cible.x - t.x, cible.y - t.y
        d2 = dx * dx + dy * dy
        if d2 > portee * portee:
            continue
        distance = math.sqrt(d2)
        if dx * t.fx + dy * t.fy < _COSINUS_DE_TIR * distance:
            continue
        traits = cadence * dt
        if traits > t.traits:
            traits = t.traits
        t.traits -= traits
        precision = bout + (loin - bout) * distance / portee
        if (cible.arme == TIREURS and not cible.en_marche and not cible.en_deroute
                and -(dx * cible.fx + dy * cible.fy) >= _COSINUS_DE_TIR * distance):
            precision *= 1.0 - tir["couverture_des_pavois"]
        if cible.terrain & BOIS:
            precision *= 1.0 - tir["couverture_du_bois"]
        if assaut is not None:
            precision *= assaut.abri(t, cible)
        hauteur = hauteur_par_m * (t.h - cible.h)
        hauteur = hauteur_max if hauteur > hauteur_max else -hauteur_max if hauteur < -hauteur_max else hauteur
        for ami in t.amis:
            ax, ay = ami.x - t.x, ami.y - t.y
            part = (ax * dx + ay * dy) / (d2 or 1.0)
            if (_PART_DU_TIR_SANS_GENE < part < 1 and ami.en_champ
                    and ax * ax + ay * ay - part * part * d2 < ami.demi_front * ami.demi_front):
                precision *= tir["gene_des_amis"]
                break
        cible.perte_au_tir += t.hommes * traits * precision * (1.0 + hauteur) * tir["reception"][cible.arme]
        tirs[t.identifiant] = cible.identifiant
    return tirs


def _intention(bataille, t, sens):
    """Ce que la troupe veut ce pas : `(x, y, allure)` du point visé ou None, et la face voulue ou None."""
    r = bataille.regles
    ordre = t.ordre
    ennemi = t.ennemi
    vers_l_ennemi = None if ennemi is None else (ennemi.x - t.x, ennemi.y - t.y)
    face = t.oface if t.oface is not None else vers_l_ennemi
    if ordre == TENIR:
        return None, face
    if ordre == AVANCER:
        dx, dy = t.ox - t.x, t.oy - t.y
        if dx * dx + dy * dy > _ARRIVE_M:
            return (t.ox, t.oy, MARCHE), (dx, dy)
        former_au_front(t)
        t.ofront = None
        return None, face
    if ordre == SE_REPLIER:
        bord = -sens * bataille.champ.profondeur_m * _MOITIE
        return (t.x, bord, MARCHE), vers_l_ennemi if t.melee else (0.0, -sens)
    if ordre == TIRER:
        cible = ennemi if t.ocible is None else bataille.troupes[t.ocible]
        if cible is None or not cible.en_champ:
            t.ocible = None
            cible = ennemi
        if cible is None:
            return None, face
        dx, dy = cible.x - t.x, cible.y - t.y
        # Sans cible ordonnée on s'avance bien à portée ; avec une cible, dès qu'elle y est on s'arrête.
        approche = r.tir["portee_m"] * (_APPROCHE_DE_TIR if t.ocible is None else 1.0)
        return ((cible.x, cible.y, MARCHE) if dx * dx + dy * dy > approche * approche else None), (dx, dy)
    cible = bataille.troupes[t.ocible]
    if not cible.en_champ:
        t.ordre, t.ocible = TENIR, None
        return None, face
    dx, dy = cible.x - t.x, cible.y - t.y
    reste = math.sqrt(dx * dx + dy * dy) - t.demi_profondeur - cible.demi_profondeur
    elan = r.charge["galop_sur_les_derniers_m" if t.arme == CAVALIERS else "course_sur_les_derniers_m"]
    return (cible.x, cible.y, CHARGE if reste < elan else MARCHE), (dx, dy)


def _tables_de_la_marche(regles, champ) -> tuple:
    """Ce que `allonge` lit, dans son ordre."""
    marche, charge = regles.marche, regles.charge
    sol = marche["dans_la_boue"] if champ.sol == "boue" else marche["dans_la_neige"] if champ.sol == "neige" else None
    return (regles.temps["pas_s"], marche["vitesse_m_par_s"], marche["vitesse_de_fuite_m_par_s"],
            (charge["vitesse_de_course_m_par_s"], charge["vitesse_de_course_m_par_s"], charge["vitesse_de_galop_m_par_s"]),
            marche["perte_par_fatigue"], marche["pente_par_m"], marche["vitesse_minimale_en_montee"], marche["dans_les_bois"],
            marche["dans_l_eau"], sol, champ.largeur_m * _MOITIE, champ.profondeur_m * _MOITIE, champ.pas_fin_m, 1.0 / champ.pas_fin_m,
            champ.colonnes_fines, champ.hauteurs)


def allonge(bataille, t, allure, dx, dy) -> float:
    """Ce qu'une troupe parcourt en un pas, à cette allure, vers (dx, dy), de longueur 1 : la fatigue, les bois, l'eau,
    le sol et la montée la ralentissent."""
    (dt, vitesses, fuite, course, perte, pente, minimum, bois, eau, sol, demi_l, demi_p, sonde, inverse, colonnes,
     hauteurs) = bataille.allures
    arme = t.arme
    vitesse = fuite[arme] if allure == DEROUTE else course[arme] if allure == CHARGE else vitesses[arme]
    vitesse *= 1.0 - perte * t.fatigue
    if t.terrain & BOIS:
        vitesse *= bois[arme]
    if t.terrain & EAU:
        vitesse *= eau[arme]
    if sol is not None:
        vitesse *= sol[arme]
    px, py = t.x + dx * sonde, t.y + dy * sonde
    px = -demi_l if px < -demi_l else demi_l if px > demi_l else px
    py = -demi_p if py < -demi_p else demi_p if py > demi_p else py
    devant = hauteurs[int((py + demi_p) * inverse + _MOITIE) * colonnes + int((px + demi_l) * inverse + _MOITIE)]
    if devant > t.h:
        frein = 1.0 - pente * (devant - t.h) / sonde
        vitesse *= frein if frein > minimum else minimum
    return vitesse * dt


def pivoter(t, wx, wy, rotation):
    """La face du prochain pas : une part du chemin vers (wx, wy), par le flanc quand c'est à l'opposé."""
    fx, fy = t.fx, t.fy
    norme = math.sqrt(wx * wx + wy * wy)
    if norme > 0:
        wx, wy = wx / norme, wy / norme
        if wx * fx + wy * fy < _COSINUS_OPPOSE:
            wx, wy = fy, -fx
        wx, wy = fx + (wx - fx) * rotation, fy + (wy - fy) * rotation
        norme = math.sqrt(wx * wx + wy * wy)
        fx, fy = wx / norme, wy / norme
    t.nfx, t.nfy = fx, fy


def tenir_dans(valeur, borne) -> float:
    return -borne if valeur < -borne else borne if valeur > borne else valeur


def _marches(bataille):
    """La marche et le pivot de chaque troupe, d'après l'état du début du pas."""
    r = bataille.regles
    rotation = min(1.0, r.marche["rotation_par_s"] * r.temps["pas_s"])
    contact = r.melee["contact_m"] * _MOITIE
    demi_p = bataille.champ.profondeur_m * _MOITIE
    for t in bataille.troupes:
        if not t.en_champ:
            continue
        sens = -1.0 if t.camp else 1.0
        x, y = t.x, t.y
        if t.en_deroute:
            but, face, limite = (x, -sens * demi_p, DEROUTE), (0.0, -sens), False
        else:
            but, face = _intention(bataille, t, sens)
            limite = True
            if t.melee:
                if t.ordre != SE_REPLIER:
                    but = None
                if not t.de_front:
                    autre = bataille.troupes[t.adversaire]
                    face = (autre.x - x, autre.y - y)
        longueur = 0.0
        nx, ny = x, y
        allure = IMMOBILE
        if but is not None:
            bx, by, allure = but
            dx, dy = bx - x, by - y
            reste = math.sqrt(dx * dx + dy * dy)
            if reste > 0:
                dx, dy = dx / reste, dy / reste
                longueur = allonge(bataille, t, allure, dx, dy)
                if longueur > reste:
                    longueur = reste
                if limite:
                    for ecart, ux, uy, autre in t.bornes:
                        if dx * ux + dy * uy > 0:
                            libre = (ecart - contact) * (_MOITIE if autre.en_marche else 1.0)
                            if libre < longueur:
                                longueur = max(0.0, libre)
                nx, ny = x + dx * longueur, y + dy * longueur
        t.nx, t.ny, t.pas_m, t.allure = nx, ny, longueur, allure
        if face is not None and not (t.de_front and not t.en_deroute):
            pivoter(t, *face, rotation)
        else:
            t.nfx, t.nfy = t.fx, t.fy


def _ecarter_les_amis(bataille):
    """Deux troupes amies en ordre qui se recouvrent s'écartent ; une troupe au contact ne cède pas sa place."""
    for a, b in bataille.paires_amies:
        dx, dy = b.x - a.x, b.y - a.y
        limite = a.rayon + b.rayon
        if dx > limite or -dx > limite or dy > limite or -dy > limite:
            continue
        # Des tireurs et une troupe en marche se traversent : c'est un passage, pas un recouvrement.
        if not a.en_champ or not b.en_champ or a.en_deroute or b.en_deroute or (a.melee and b.melee):
            continue
        if (a.arme == TIREURS) != (b.arme == TIREURS) and (a.pas_m or b.pas_m):
            continue
        travers, long = dx * a.fy - dy * a.fx, dx * a.fx + dy * a.fy
        en_travers = a.demi_front + b.demi_front - (travers if travers > 0 else -travers)
        en_long = a.demi_profondeur + b.demi_profondeur - (long if long > 0 else -long)
        if en_travers > 0 and en_long > 0:
            if en_travers < en_long:
                metres = (en_travers if en_travers < _ECART_PAR_PAS_M else _ECART_PAR_PAS_M) * (-1.0 if travers < 0 else 1.0)
                ex, ey = a.fy * metres, -a.fx * metres
            else:
                metres = (en_long if en_long < _ECART_PAR_PAS_M else _ECART_PAR_PAS_M) * (-1.0 if long < 0 else 1.0)
                ex, ey = a.fx * metres, a.fy * metres
            part = 0.0 if a.melee else 1.0 if b.melee else _MOITIE
            a.px -= ex * part
            a.py -= ey * part
            b.px += ex * (1.0 - part)
            b.py += ey * (1.0 - part)


def _appliquer(bataille, faits):
    """Les hommes touchés, la peur, la fatigue et les places : tout s'applique d'un coup."""
    r = bataille.regles
    pertes, peur, fatigue, champ = r.pertes, r.peur, r.fatigue, bataille.champ
    dt = r.temps["pas_s"]
    uniforme, (bas, haut) = bataille.rng.uniform, pertes["alea"]
    part_des_morts, des_fuyards = pertes["part_des_morts"], pertes["part_des_morts_des_fuyards"]
    par_part, amplification = peur["par_part_perdue"], peur["amplification_de_fatigue"]
    poids_du_tir, a_la_deroute = peur["poids_des_pertes_au_tir"], pertes["part_prise_a_la_deroute"]
    repos, loin2 = peur["repos_par_s"] * dt, peur["loin_m"] * peur["loin_m"]
    melee_peur = peur["melee_par_s"] * dt
    au_combat, au_repos = fatigue["melee_par_s"] * dt, fatigue["repos_par_s"] * dt
    en_marchant, en_courant = fatigue["marche_par_s"] * dt, fatigue["course_par_s"] * dt
    demi_l, demi_p = champ.largeur_m * _MOITIE, champ.profondeur_m * _MOITIE
    inverse, colonnes = 1.0 / champ.pas_fin_m, champ.colonnes_fines
    terrain, hauteurs = champ.terrain, champ.hauteurs
    boue, assaut = champ.sol == "boue", bataille.assaut
    mur, montee = 0.0 if assaut is None else assaut.hauteur_du_mur_m, fatigue["montee_par_m"]
    rompues = []
    for t in bataille.troupes:
        if not t.en_champ:
            continue
        longueur, melee, deroute = t.pas_m, t.melee, t.en_deroute
        if (assaut is not None and not (longueur or melee or deroute or t.perte_au_tir or t.dpeur or t.elan or t.ardeur)
                and t.peur < 1 and (t.camp or t.ordre != SE_REPLIER)):
            # Devant une place, qui attend sans rien recevoir se repose et tourne la tête : rien d'autre ne change.
            t.fx, t.fy, t.en_marche = t.nfx, t.nfy, False
            if t.fatigue:
                t.fatigue = t.fatigue - au_repos if t.fatigue > au_repos else 0.0
            if t.peur and t.distance > loin2:
                t.peur = t.peur - repos if t.peur > repos else 0.0
            continue
        avant = t.hommes
        if t.perte or t.perte_au_tir:
            attendu = t.perte + t.perte_au_tir
            total = attendu * uniforme(bas, haut) + t.reste_pertes
            touches = int(total)
            t.reste_pertes = total - touches
            if touches > t.hommes:
                touches = t.hommes
            if touches:
                t.dpeur += par_part * touches / t.hommes * (t.perte + t.perte_au_tir * poids_du_tir) / attendu
                _toucher(t, touches, des_fuyards if deroute else part_des_morts)
        calme = not melee and t.distance > loin2
        if deroute:
            total = peur["fuyards_par_s" if calme else "poursuite_par_s"] * t.hommes * dt + t.reste_fuite
            fuyards = int(total)
            if fuyards > t.hommes:
                fuyards = t.hommes
            t.reste_fuite = total - fuyards
            t.fuyards += fuyards
            t.hommes -= fuyards
            if calme:
                t.peur = max(0.0, t.peur - repos)
                if t.peur < peur["ralliement_peur"] and t.ralliements < peur["ralliements_maximum"] and t.hommes:
                    t.ralliements += 1
                    t.en_deroute, t.peur = False, peur["peur_apres_ralliement"]
                    t.ordre, t.ocible, t.oface, t.route = TENIR, None, None, None
                    faits.append(("ralliement", t.identifiant, None, t.hommes))
        else:
            if melee:
                t.dpeur += melee_peur
            monte = t.dpeur * (1.0 + amplification * t.fatigue) / t.courage + t.effroi
            if calme:
                monte -= repos
            monte += t.peur
            t.peur = 0.0 if monte < 0 else 1.0 if monte > 1 else monte

        las = t.fatigue
        if melee:
            las += au_combat
        elif longueur > _ARRIVE_M:
            las += en_marchant if t.allure == MARCHE else en_courant
        else:
            las -= au_repos
        x = t.nx + t.px
        y = t.ny + t.py
        x = -demi_l if x < -demi_l else demi_l if x > demi_l else x
        y = -demi_p if y < -demi_p else demi_p if y > demi_p else y
        noeud = int((y + demi_p) * inverse + _MOITIE) * colonnes + int((x + demi_l) * inverse + _MOITIE)
        hauteur = hauteurs[noeud] + mur if t.etendue else hauteurs[noeud]
        if hauteur > t.h and longueur:
            las += montee * (hauteur - t.h)
        t.fatigue = 0.0 if las < 0 else 1.0 if las > 1 else las
        t.x, t.y, t.fx, t.fy, t.h, t.terrain = x, y, t.nfx, t.nfy, hauteur, terrain[noeud]
        t.en_marche = longueur > _ARRIVE_M
        # L'élan : la course vers l'ennemi, que les bois, l'eau et la boue cassent aux chevaux.
        if t.ardeur:
            t.ardeur = t.ardeur - dt if t.ardeur > dt else 0.0
        if t.allure == CHARGE and not melee and not (t.arme == CAVALIERS and (boue or t.terrain)):
            t.elan += longueur
        else:
            t.elan = 0.0

        if not t.en_deroute and t.peur >= 1 and t.hommes:
            t.en_deroute, t.ordre, t.ocible, t.oface, t.route = True, TENIR, None, None, None
            t.elan = t.ardeur = 0.0
            bataille.dernier_depart[t.camp] = "deroute"
            rompues.append(t)
            faits.append(("deroute", t.identifiant, None, t.hommes))
            if melee:
                _toucher(t, int(t.hommes * a_la_deroute), des_fuyards)
        if t.en_deroute or t.ordre == SE_REPLIER or not t.hommes:
            _sortir(bataille, t, demi_l, demi_p, faits)
        if t.hommes != avant:
            t.former()
    rayon2 = peur["rayon_des_amis_m"] * peur["rayon_des_amis_m"]
    for t in rompues:
        for ami in t.amis:
            if ami.en_ordre and (ami.x - t.x) * (ami.x - t.x) + (ami.y - t.y) * (ami.y - t.y) < rayon2:
                ami.peur = min(1.0, ami.peur + peur["par_ami_en_deroute"] * peur["poids_de_la_deroute"][t.arme]
                               * (1.0 + amplification * ami.fatigue) / ami.courage)


def _toucher(t, hommes, part_des_morts):
    """`hommes` de la troupe tombent : la part des morts, le reste blessés, les fractions gardées."""
    part = hommes * part_des_morts + t.reste_morts
    morts = min(int(part), hommes)
    t.reste_morts = part - morts
    t.morts += morts
    t.blesses += hommes - morts
    t.hommes -= hommes


def _sortir(bataille, t, demi_l, demi_p, faits):
    """La sortie du champ : en fuite au bord, ou en ordre à son propre bord. D'une place, seul l'assaillant sort."""
    if bataille.assaut is None:
        sens = -1.0 if t.camp else 1.0
        au_bord = -sens * t.y >= demi_p - _ARRIVE_M
        dehors = au_bord or abs(t.x) >= demi_l - _ARRIVE_M
    else:
        au_bord = dehors = bataille.assaut.sortir(bataille, t)
    if not t.hommes:
        t.en_champ, t.attitude = False, PARTIE
    elif t.en_deroute and dehors:
        faits.append(("sortie", t.identifiant, None, t.hommes))
        _fuir(t)
    elif not t.en_deroute and t.ordre == SE_REPLIER and au_bord:
        _retirer(bataille, t)


def _fuir(t):
    t.fuyards += t.hommes
    t.hommes = 0
    t.en_champ, t.attitude = False, PARTIE


def _en_ordre_par_camp(bataille) -> tuple:
    """`(hommes en ordre, camp debout, quelqu'un se replie)` : les deux premiers par camp."""
    ordonnes, debout, repli = [0, 0], [False, False], False
    for t in bataille.troupes:
        if t.en_champ and not t.en_deroute and t.hommes:
            debout[t.camp] = True
            ordonnes[t.camp] += t.hommes
            repli = repli or t.ordre == SE_REPLIER
    return ordonnes, debout, repli


def _retirer_qui_n_est_plus_suivi(bataille) -> bool:
    """Un camp dont toutes les troupes en ordre se replient hors de portée de l'ennemi a quitté le combat : on
    n'attend pas qu'il atteigne son bord. Vrai si l'un vient de partir."""
    portee, parti = bataille.regles.tir["portee_m"], False
    for camp in range(len(ROLES) if bataille.assaut is None else 1):
        en_ordre = [t for t in bataille.troupes if t.camp == camp and t.en_ordre]
        if en_ordre and all(t.ordre == SE_REPLIER and not t.melee and t.distance > portee * portee for t in en_ordre):
            parti = True
            for t in en_ordre:
                _retirer(bataille, t)
    return parti


def _retirer(bataille, t):
    bataille.faits.append(("retrait", t.identifiant, None, t.hommes))
    t.en_champ, t.attitude = False, RETIREE
    bataille.dernier_depart[t.camp] = "repli"


def _juger(bataille):
    """La fin : un camp sans troupe en ordre, ou la nuit, qui sauve la place assaillie. Il y a toujours un vainqueur."""
    ordonnes, debout, repli = _en_ordre_par_camp(bataille)
    if repli and _retirer_qui_n_est_plus_suivi(bataille):
        ordonnes, debout, _repli = _en_ordre_par_camp(bataille)
    temps = bataille.regles.temps
    nuit = bataille.pas * temps["pas_s"] >= temps["duree_maximale_s"]
    if all(debout) and not nuit:
        return
    if debout[0] != debout[1]:
        vainqueur = 0 if debout[0] else 1
        regle = bataille.dernier_depart[1 - vainqueur]
    else:
        departs = [sum(t.hommes_au_depart for t in bataille.troupes if t.camp == camp) for camp in (0, 1)]
        if not any(debout):
            # Les deux rompent au même pas : les hommes qui restent départagent.
            ordonnes = [sum(t.hommes for t in bataille.troupes if t.camp == camp) for camp in (0, 1)]
        vainqueur = 0 if ordonnes[0] * departs[1] > ordonnes[1] * departs[0] and bataille.assaut is None else 1
        regle = "nuit" if nuit else bataille.dernier_depart[1 - vainqueur]
    bataille.issue = {"vainqueur": vainqueur, "regle": regle, "pas": bataille.pas}
    for t in bataille.troupes:
        if t.camp != vainqueur and t.en_champ and t.en_deroute:
            _fuir(t)


def _un_pas(bataille):
    r = bataille.regles
    if not bataille.rejeu and not bataille.pas % (r.capitaine["toutes_les_s"] // r.temps["pas_s"]):
        from sim.capitaine import ordres_du_capitaine
        decides = [ordres_du_capitaine(bataille, camp) for camp in (0, 1)]
        for camp, ordres in enumerate(decides):
            ordonner(bataille, camp, ordres, CAPITAINE)
    _appliquer_les_ordres(bataille)
    assaut = bataille.assaut
    if not bataille.pas % _PAS_DU_VOISINAGE:
        if assaut is None:
            _voisinage(bataille)
        else:
            assaut.voisinage(bataille)
    bataille.pas += 1
    faits = bataille.faits = []
    # Dans un assaut, qui a quitté le champ ne compte plus pour personne.
    troupes = bataille.troupes if assaut is None else [t for t in bataille.troupes if t.en_champ]
    for t in troupes:
        t.adversaire = None
        if assaut is None:
            t.ennemi, t.distance = None, _HORS_ATTEINTE
        else:
            t.avantage, t.ancree = assaut.acharnement, False
        t.perte = t.perte_au_tir = t.dpeur = t.effroi = t.px = t.py = 0.0
        t.melee = t.de_front = False
        t.allure = IMMOBILE
        if t.bornes:
            t.bornes = []
    contacts = (contacts_des_rectangles if assaut is None else assaut.contacts)(bataille, r.melee["contact_m"])
    if contacts:
        _melee(bataille, contacts, faits)
    elif bataille.au_contact:
        bataille.au_contact = {}
    if assaut is None:
        _marches(bataille)
        _ecarter_les_amis(bataille)
    else:
        assaut.marcher(bataille)
    tirs = _tir(bataille)
    _appliquer(bataille, faits)
    if assaut is not None:
        assaut.apres(bataille, faits)
    for t in troupes:
        if not t.en_champ:
            t.cible = None
            continue
        if t.en_deroute:
            t.attitude, t.cible = DEROUTE, None
        elif t.melee:
            t.attitude, t.cible = MELEE, t.adversaire
        elif t.identifiant in tirs:
            t.attitude, t.cible = TIR, tirs[t.identifiant]
        elif t.en_marche:
            t.attitude, t.cible = (CHARGE, t.ocible) if t.ordre == CHARGER else (MARCHE, None)
        else:
            t.attitude, t.cible = IMMOBILE, None
    _juger(bataille)
    if bataille.suivie:
        bataille.deroulement.append(_photo(bataille))


def jouer(bataille, pas=None) -> Bataille:
    """Joue `pas` pas, ou jusqu'à la fin."""
    reste = _HORS_ATTEINTE if pas is None else pas
    while reste > 0 and bataille.issue is None:
        _un_pas(bataille)
        reste -= 1
    return bataille


def rejouer(bataille) -> Bataille:
    """La même bataille refaite de son entrée et de son journal, sans capitaine, jusqu'au même pas."""
    neuve = preparer(bataille.contexte, bataille.camps, bataille.champ, bataille.graine, bataille.regles,
                     bataille.suivie)
    neuve.rejeu = True
    neuve.ordres = [dict(ligne) for ligne in bataille.ordres]
    jouer(neuve, bataille.pas)
    neuve.rejeu = False
    return neuve


# --- Le bilan et le document servi ---------------------------------------------------------

def _photo(bataille) -> tuple:
    """L'état d'un pas, sans arrondi : `(pas, faits, troupes)`, et dans un assaut celui de la place."""
    photo = (bataille.pas, tuple(bataille.faits),
             tuple((t.identifiant, t.x, t.y, t.fx, t.fy, t.front, t.profondeur, t.hommes, t.morts, t.blesses,
                    t.fuyards, t.peur, t.fatigue, t.attitude, t.cible, t.traits) for t in bataille.troupes))
    return photo if bataille.assaut is None else (*photo, bataille.assaut.photo(bataille))


def _comptes(troupes) -> dict:
    return {nom: sum(getattr(t, "hommes" if nom == _COMPTES[-1] else nom) for t in troupes) for nom in _COMPTES}


def bilan(bataille) -> dict:
    """Par camp, par armée et par arme, les morts, les blessés, les fuyards et ceux qui restent."""
    camps = []
    for numero, camp in enumerate(bataille.camps):
        siennes = bataille.camp_de(numero)
        armees = []
        for armee in camp.armees:
            d_elle = [t for t in siennes if t.armee == armee.identifiant]
            armees.append({"armee": armee.identifiant, **_comptes(d_elle),
                           "armes": {nom: _comptes([t for t in d_elle if t.origine == arme])
                                     for arme, nom in enumerate(ARMES)}})
        camps.append({"camp": numero, **_comptes(siennes), "armees": armees})
    return {"camps": camps}


def _net(valeur, decimales):
    """La valeur arrondie pour le document, entière quand elle tombe juste."""
    arrondie = round(valeur, decimales)
    entiere = int(arrondie)
    return entiere if entiere == arrondie else arrondie


def _pas_en_document(photo) -> dict:
    pas, faits, troupes, *place = photo
    document = {
        "pas": pas,
        "troupes": [{
            "troupe": i, "x_m": _net(x, _METRES), "y_m": _net(y, _METRES), "face": [_net(fx, _FACE), _net(fy, _FACE)],
            "front_m": _net(front, _METRES), "profondeur_m": _net(profondeur, _METRES), "hommes": hommes,
            "morts": morts, "blesses": blesses, "fuyards": fuyards, "peur": _net(peur, _PARTS),
            "fatigue": _net(fatigue, _PARTS), "attitude": attitude, "cible": cible, "traits": _net(traits, _METRES),
        } for (i, x, y, fx, fy, front, profondeur, hommes, morts, blesses, fuyards, peur, fatigue, attitude, cible, traits)
            in troupes],
        "faits": [{"genre": genre, "troupe": troupe, "cible": cible, "hommes": hommes}
                  for genre, troupe, cible, hommes in faits],
    }
    for etat, ou_elles_sont in place:
        document["place"] = etat
        for troupe, ou in zip(document["troupes"], ou_elles_sont):
            troupe.update(ou)
    return document


def _camp_en_document(bataille, numero) -> dict:
    camp = bataille.camps[numero]
    siennes = bataille.camp_de(numero)
    chefs = bataille.contexte.get("chef") or (None, None)
    return {
        "camp": numero, "role": camp.role, "maison": camp.maison, "commande": camp.commande,
        "chef": {"personnage": chefs[numero], "guerre": camp.competence},
        "armees": [armee.identifiant for armee in camp.armees],
        "hommes": sum(t.hommes_au_depart for t in siennes),
        **{nom: sum(t.hommes_au_depart for t in siennes if t.origine == arme) for arme, nom in enumerate(ARMES)},
        "bilan": _comptes(siennes),
    }


def document_de_la_bataille(bataille, depuis=0) -> dict:
    """La bataille telle qu'elle se sert. `depuis` : seuls les pas qui le suivent (0 : tout)."""
    photos = bataille.deroulement
    if not bataille.suivie and bataille.pas:
        photos = [photos[0], _photo(bataille)]
    contexte = bataille.contexte
    etat = ("finie" if bataille.issue is not None
            else contexte.get("etat") or ("en_cours" if bataille.pas else "rencontre"))
    return {
        **{nom: contexte[nom] for nom in ("identifiant", "tick", "date", "cell_id", "rang", "guerre")},
        "etat": etat,
        "pas_s": bataille.regles.temps["pas_s"], "pas": bataille.pas,
        "duree_maximale_s": bataille.regles.temps["duree_maximale_s"],
        "champ": bataille.champ.en_document(),
        **({} if bataille.assaut is None else {"assaut": bataille.assaut.en_document(bataille.champ)}),
        "camps": [_camp_en_document(bataille, numero) for numero in range(len(bataille.camps))],
        "troupes": [{"identifiant": t.identifiant, "camp": t.camp, "armee": t.armee, "arme": ARMES[t.arme],
                     "hommes_au_depart": t.hommes_au_depart, "files": t.files_au_depart,
                     "espacement_m": t.espacement, "ecart_des_rangs_m": t.ecart_rangs,
                     "portee_m": bataille.regles.tir["portee_m"] if t.arme == TIREURS else 0,
                     **({} if bataille.assaut is None else {"origine": ARMES[t.origine]})} for t in bataille.troupes],
        "deroulement": [_pas_en_document(p) for p in photos if not depuis or p[0] > depuis],
        "ordres": [dict(ligne) for ligne in bataille.ordres],
        "issue": None if bataille.issue is None else dict(bataille.issue),
    }
