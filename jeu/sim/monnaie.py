"""La monnaie et le trésor : les pièces du monde, de la mine aux bourses, et les comptes de chaque maison.

Une pièce est à un seul endroit : la bourse des gens d'un lieu, le trésor d'une maison, ou un coffre en
route vers un trésor. Elle naît du minerai d'argent ou d'or que les mines ont sorti (`_frapper`) et ne se
perd que par l'usure et chez les marchands d'Orient : à tout instant, ce que le monde porte vaut ce qu'il
portait le premier jour, plus ce qui a été frappé, moins ce qui s'est perdu et ce que l'Orient a emporté. Les pièces ne sont pas une marchandise : elles n'entrent dans
aucun panier (`Cell.stocks`), et aucun convoi de grain ne les porte.

Une fois par mois, hors du tick (`jauges.avant_le_tick`), `au_mois` fait les comptes : la frappe, l'usure et
la circulation, l'impôt, l'hôtel du prince, la solde. Chaque jour, `avancer` verse au trésor les coffres
arrivés et fait repartir la part du suzerain. Les chiffres vivent dans `data/monnaie.toml` (niveau 2).
"""
from dataclasses import dataclass, field, replace
import functools
import math
from pathlib import Path

import sim.constants as _constantes
from sim import modificateurs as _modificateurs
from sim import vassalite as _vassalite
from sim.lecture_toml import lire_toml
from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

_CHEMIN = Path(__file__).parents[1] / "data" / "monnaie.toml"
GRAMMES_PAR_KG = 1000

# Les lignes des comptes. Une recette est positive, une dépense négative.
IMPOT, VASSAUX, MINES, BUTIN = "impot", "vassaux", "mines", "butin"
SUZERAIN, COUR, SOLDE, CHANTIERS = "suzerain", "cour", "solde", "chantiers"
# Reçu ou envoyé (`sim.diplomatie`).
CADEAUX = "cadeaux"
# Les dots des mariages, reçues ou données (`sim.mariage`).
DOTS = "dots"
# Ce que coûte le silence d'un prétendant (`sim.heritage`).
SUCCESSION = "succession"
# Ce que demandent ceux qui siègent au conseil (`sim.gages`).
GAGES = "gages"
# Les dons du prince aux gens de sa cour (`sim.gestes_de_la_cour`).
DONS = "dons"
# Ce qu'un voleur prend au trésor, et ce qu'il rend (`sim.complot`).
VOLS = "vols"
# Ce que le prince paie ou reçoit en répondant à ses gens (`sim.requetes`).
REQUETES = "requetes"
# Ce que coûtent les gens d'une intrigue, et la réparation d'une intrigue découverte (`sim.intrigue`).
INTRIGUES = "intrigues"
# Le prix d'un titre et d'une pénitence (`sim.empire`, `sim.papes`).
HONNEURS = "honneurs"
# Ce que les marchands laissent en entrant dans le pays, et ce que ses foires lui coûtent (`sim.negoce`).
PEAGES, FOIRES = "peages", "foires"
# Le grain vendu ou acheté (`sim.marche`), les prêts reçus ou rendus, leur intérêt et la monnaie refondue
# (`sim.dette`), les terres vendues ou achetées (`sim.foncier`).
GRAIN, EMPRUNTS, INTERETS, REFONTE, TERRES = "grain", "emprunts", "interets", "refonte", "terres"
LIGNES = (IMPOT, PEAGES, VASSAUX, MINES, GRAIN, BUTIN, SUZERAIN, INTERETS, COUR, GAGES, DONS, VOLS, SOLDE,
          CHANTIERS, FOIRES, CADEAUX, DOTS, SUCCESSION, REQUETES, INTRIGUES, HONNEURS, TERRES, EMPRUNTS, REFONTE)
# Les recettes qui reviennent chaque mois : le suzerain en a sa part, la cour vit dessus.
ORDINAIRES = (IMPOT, PEAGES, VASSAUX, MINES)
# Les comptes d'une maison : le mois en cours et le dernier mois fini.
EN_COURS, CLOS = "mois", "clos"

SOURCE_IMPOT = "impot"  # « impot:<maison> » : la pose du niveau d'impôt sur les départs du pays
GRANDEUR_IMPOT = "impot"
GRANDEUR_DEPARTS = "departs"

_SECTIONS = {
    "pieces": ("par_habitant", "poids_du_bourg", "perte_par_an", "au_maitre_le_premier_jour",
               "au_suzerain_le_premier_jour"),
    "circulation": ("dans_la_province", "entre_voisines"),
    "frappe": ("part_du_maitre", "metaux"),
    "impot": ("par_defaut", "part_due_au_suzerain", "niveaux"),
    "cour": ("par_defaut", "trains"),
    "solde": ("par_homme_et_par_mois", "part_des_deserteurs"),
    "butin": ("de_la_bourse", "du_tresor"),
    "ia": ("mois_de_reserve", "mois_a_court", "mois_d_abondance", "mois_de_solde", "concorde_basse"),
    "lignes": LIGNES,
}
# Les nombres qui sont des parts : jamais plus que tout.
_PARTS = {("pieces", "perte_par_an"), ("pieces", "au_maitre_le_premier_jour"), ("pieces", "au_suzerain_le_premier_jour"),
          ("circulation", "dans_la_province"), ("circulation", "entre_voisines"), ("frappe", "part_du_maitre"),
          ("impot", "part_due_au_suzerain"), ("solde", "part_des_deserteurs"), ("butin", "de_la_bourse"),
          ("butin", "du_tresor")}
_CHAMPS_D_UN_METAL = ("teneur", "grammes_par_florin")


class MonnaieInvalide(ValueError):
    """Une donnée de la monnaie que le monde refuse, avec le champ qu'elle nomme."""


@dataclass(frozen=True)
class Niveau:
    """Un niveau d'impôt : la part de chaque bourse prise au mois, et ce qu'il fait aux départs et à la Concorde."""

    id: str
    nom: str
    par_mois: float
    departs: float
    concorde: float


@dataclass(frozen=True)
class Train:
    """Un train de la cour : ce qu'elle dépense au mois des recettes et du trésor, et ce qu'elle vaut de Renom."""

    id: str
    nom: str
    des_recettes: float
    du_tresor: float
    renom: float


@dataclass(frozen=True)
class Regles:
    pieces: dict
    circulation: dict
    frappe: dict
    impot: dict
    cour: dict
    solde: dict
    butin: dict
    ia: dict
    lignes: dict
    niveaux: dict
    trains: dict


@dataclass
class Monnaie:
    """Toutes les pièces du monde, en florins.

    `bourses` : cell_id → les pièces des gens de chaque lieu, par rang. `tresors` : maison → les siennes.
    `en_route` : tick d'arrivée → {(maison, ligne) → pièces}. `depart`, `frappe`, `perdu` : ce que le monde
    portait le premier jour, ce que les mines y ont ajouté, ce que l'usure en a ôté ; `en_orient` : ce que les
    marchands d'Orient en ont emporté de plus qu'ils n'y ont laissé ; `fondu_kg` : le minerai passé à la frappe. `impots`, `cours` : maison → le niveau, le train choisi, seulement s'il diffère du défaut.
    `comptes` : maison → {"mois", "clos"} → ligne → pièces. `compte_le` : le tick des derniers comptes.
    """

    bourses: dict = field(default_factory=dict)
    tresors: dict = field(default_factory=dict)
    en_route: dict = field(default_factory=dict)
    depart: float = 0.0
    frappe: float = 0.0
    perdu: float = 0.0
    en_orient: float = 0.0
    fondu_kg: float = 0.0
    impots: dict = field(default_factory=dict)
    cours: dict = field(default_factory=dict)
    comptes: dict = field(default_factory=dict)
    compte_le: int = -1

    def en_document(self) -> dict:
        return {
            "bourses": {str(cid): list(bourses) for cid, bourses in sorted(self.bourses.items())},
            "tresors": {maison: pieces for maison, pieces in sorted(self.tresors.items()) if pieces},
            "en_route": [[arrivee, maison, ligne, pieces] for arrivee, coffres in sorted(self.en_route.items())
                         for (maison, ligne), pieces in sorted(coffres.items())],
            "depart": self.depart, "frappe": self.frappe, "perdu": self.perdu, "en_orient": self.en_orient, "fondu_kg": self.fondu_kg,
            "impots": dict(sorted(self.impots.items())), "cours": dict(sorted(self.cours.items())),
            "comptes": {maison: {quand: dict(sorted(lignes.items())) for quand, lignes in sorted(compte.items())}
                        for maison, compte in sorted(self.comptes.items())},
            "compte_le": self.compte_le,
        }


# --- Les données ------------------------------------------------------------------

def _nombre(valeur, ou, maximum=math.inf, minimum=0) -> float:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not minimum <= valeur <= maximum:
        raise MonnaieInvalide(f"{ou} : nombre de {minimum} à {maximum} attendu, reçu {valeur!r}")
    return valeur


def _lire_les_choix(classe, liste, ou, bornes) -> dict:
    """id → choix, dans l'ordre du fichier. `bornes` : champ → (minimum, maximum) de ses nombres."""
    if not isinstance(liste, list) or not liste:
        raise MonnaieInvalide(f"{ou} : liste non vide attendue")
    lus = {}
    for brut in liste:
        if not isinstance(brut, dict) or set(brut) != {"id", "nom", *bornes}:
            raise MonnaieInvalide(f"{ou} : id, nom, {', '.join(bornes)} attendus, reçu {brut!r}")
        if any(not isinstance(brut[champ], str) or not brut[champ].strip() for champ in ("id", "nom")):
            raise MonnaieInvalide(f"{ou} : un id et un nom non vides attendus")
        if brut["id"] in lus:
            raise MonnaieInvalide(f"{ou} : {brut['id']} deux fois")
        for champ, (minimum, maximum) in bornes.items():
            _nombre(brut[champ], f"{ou}.{brut['id']}.{champ}", maximum, minimum)
        lus[brut["id"]] = classe(**brut)
    return lus


def lire_regles(document) -> Regles:
    """Valide un document déjà lu : sections et champs exacts, parts entre 0 et 1, défauts présents."""
    if not isinstance(document, dict) or set(document) != set(_SECTIONS):
        raise MonnaieInvalide(f"sections {sorted(_SECTIONS)} attendues")
    for section, champs in _SECTIONS.items():
        brute = document[section]
        if not isinstance(brute, dict) or set(brute) != set(champs):
            raise MonnaieInvalide(f"{section} : champs {sorted(champs)} attendus")
        for champ, valeur in brute.items():
            ou = f"{section}.{champ}"
            if section == "lignes":
                if not isinstance(valeur, str) or not valeur.strip():
                    raise MonnaieInvalide(f"{ou} : un nom attendu")
            elif champ not in ("metaux", "par_defaut", "niveaux", "trains"):
                # La Concorde seule descend sous zéro.
                _nombre(valeur, ou, 1 if (section, champ) in _PARTS else math.inf,
                        -math.inf if champ == "concorde_basse" else 0)
    metaux = document["frappe"]["metaux"]
    if not isinstance(metaux, dict) or set(metaux) != set(_constantes.MARCHANDISES_MONNAYEES):
        raise MonnaieInvalide(f"frappe.metaux : {sorted(_constantes.MARCHANDISES_MONNAYEES)} attendus")
    for metal, brut in metaux.items():
        if not isinstance(brut, dict) or set(brut) != set(_CHAMPS_D_UN_METAL):
            raise MonnaieInvalide(f"frappe.metaux.{metal} : {', '.join(_CHAMPS_D_UN_METAL)} attendus")
        _nombre(brut["teneur"], f"frappe.metaux.{metal}.teneur", 1)
        if _nombre(brut["grammes_par_florin"], f"frappe.metaux.{metal}.grammes_par_florin") <= 0:
            raise MonnaieInvalide(f"frappe.metaux.{metal}.grammes_par_florin : strictement positif attendu")
    niveaux = _lire_les_choix(Niveau, document["impot"]["niveaux"], "impot.niveaux",
                              {"par_mois": (0, 1), "departs": (-1, math.inf), "concorde": (-math.inf, math.inf)})
    trains = _lire_les_choix(Train, document["cour"]["trains"], "cour.trains",
                             {"des_recettes": (0, 1), "du_tresor": (0, 1), "renom": (-math.inf, math.inf)})
    for section, lus in (("impot", niveaux), ("cour", trains)):
        if document[section]["par_defaut"] not in lus:
            raise MonnaieInvalide(f"{section}.par_defaut : un de {', '.join(lus)} attendu")
    return Regles(**{section: document[section] for section in _SECTIONS}, niveaux=niveaux, trains=trains)


@functools.lru_cache(maxsize=None)
def charger_regles() -> Regles:
    """`data/monnaie.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


# --- Lire et déplacer des pièces -----------------------------------------------------

def monnaie_de(monde) -> Monnaie | None:
    """La monnaie du monde ; None pour un monde construit à la main, qui n'en a pas."""
    return getattr(monde, "monnaie", None)


def total(etat) -> float:
    """Toutes les pièces : bourses, trésors et coffres en route."""
    return math.fsum([*(p for bourses in etat.bourses.values() for p in bourses), *etat.tresors.values(),
                      *(p for coffres in etat.en_route.values() for p in coffres.values())])


def en_route_vers(monde, maison, ligne) -> float:
    """Les pièces de cette ligne qui voyagent encore vers le trésor de la maison."""
    etat = monnaie_de(monde)
    return 0.0 if etat is None else math.fsum(coffres.get((maison, ligne), 0) for coffres in etat.en_route.values())


def tresor_de(monde, maison) -> float:
    """Les pièces au trésor de la maison, sans celles qui sont en route."""
    etat = monnaie_de(monde)
    return 0.0 if etat is None else etat.tresors.get(maison, 0.0)


def niveau_d_impot(monde, maison, regles) -> Niveau:
    etat = monnaie_de(monde)
    choisi = None if etat is None else etat.impots.get(maison)
    return regles.niveaux[regles.impot["par_defaut"] if choisi is None else choisi]


def train_de_la_cour(monde, maison, regles) -> Train:
    etat = monnaie_de(monde)
    choisi = None if etat is None else etat.cours.get(maison)
    return regles.trains[regles.cour["par_defaut"] if choisi is None else choisi]


def _noter(etat, maison, ligne, pieces) -> None:
    mois = etat.comptes.setdefault(maison, {EN_COURS: {}, CLOS: {}})[EN_COURS]
    mois[ligne] = mois.get(ligne, 0.0) + pieces


def envoyer(etat, arrivee, maison, ligne, pieces) -> None:
    """Un coffre part vers le trésor de la maison ; il y entre au tick `arrivee`."""
    coffres = etat.en_route.setdefault(arrivee, {})
    coffres[maison, ligne] = coffres.get((maison, ligne), 0.0) + pieces


def dire_florins(pieces) -> str:
    """Des florins entiers, comme le joueur les lit : « 1 240 florins », « 1 florin »."""
    from sim.guerre import ecrire_nombre
    entiers = int(pieces)
    return f"{ecrire_nombre(entiers, 0)} florin{'s' if abs(entiers) > 1 else ''}"


def refus_faute_de_pieces(voulues, libres) -> str:
    """Pourquoi un geste que le trésor ne paie pas est refusé, tel que le joueur le lit."""
    return f"le trésor ne suffit pas : {dire_florins(math.ceil(voulues))} à payer, {dire_florins(max(0.0, libres))} dans vos coffres"


def payer(monde, maison, pieces, ligne, cell_id, rang=0) -> float:
    """Le trésor paie les gens d'un lieu, jamais plus qu'il ne porte ; rend ce qu'il a payé."""
    etat = monnaie_de(monde)
    if etat is None:
        return 0.0
    verse = min(pieces, max(0.0, etat.tresors.get(maison, 0.0)))
    if verse > 0:
        etat.tresors[maison] -= verse
        etat.bourses[cell_id][rang] += verse
        _noter(etat, maison, ligne, -verse)
    return verse


def encaisser(etat, maison, ligne, pieces) -> None:
    """Des pièces déjà prises à une bourse entrent sur-le-champ au trésor de la maison."""
    etat.tresors[maison] = etat.tresors.get(maison, 0.0) + pieces
    _noter(etat, maison, ligne, pieces)


def solder_avec_l_orient(monde, cell_id, pieces) -> None:
    """Ce que les marchands d'Orient laissent aux gens d'une province, ou, sous zéro, ce qu'ils en emportent : des pièces
    qui entrent dans le monde ou qui en sortent, dont le compte se garde (`Monnaie.en_orient`)."""
    etat = monnaie_de(monde)
    bourses = etat.bourses[cell_id]
    fortune = math.fsum(bourses)
    if fortune <= 0:
        return
    pieces = max(-fortune, pieces)
    part = (fortune + pieces) / fortune
    etat.bourses[cell_id] = [pieces_du_lieu * part for pieces_du_lieu in bourses]
    etat.en_orient -= pieces


def offrir(monde, maison, beneficiaire, pieces, ligne=CADEAUX) -> None:
    """D'une maison à une autre, un cadeau ou le prix d'une terre : les pièces quittent son trésor et voyagent jusqu'au
    siège qui les reçoit."""
    from sim.convois import jours_entre_sieges
    from sim.raisons import index_des_maisons
    etat, par_id = monnaie_de(monde), index_des_maisons(monde)
    etat.tresors[maison] -= pieces
    _noter(etat, maison, ligne, -pieces)
    jours = jours_entre_sieges(monde, par_id[maison], par_id[beneficiaire])
    envoyer(etat, monde.ticks_ecoules + jours, beneficiaire, ligne, pieces)


def prendre_le_butin(monde, cell_id, vaincu, vainqueur, sa_capitale, regles=None) -> None:
    """La place prise : une part de la bourse du bourg et, si le vaincu y siège, de son trésor part chez le vainqueur."""
    etat = monnaie_de(monde)
    if etat is None:
        return
    regles = charger_regles() if regles is None else regles
    butin = etat.bourses[cell_id][0] * regles.butin["de_la_bourse"]
    etat.bourses[cell_id][0] -= butin
    pris = etat.tresors.get(vaincu, 0.0) * regles.butin["du_tresor"] if sa_capitale else 0.0
    if pris > 0:
        etat.tresors[vaincu] -= pris
        _noter(etat, vaincu, BUTIN, -pris)
    if butin + pris > 0:
        _indices, jours = monde.routes_des_lieux.par_cellule[cell_id]
        envoyer(etat, monde.ticks_ecoules + jours[0], vainqueur, BUTIN, butin + pris)


# --- Le premier jour ----------------------------------------------------------------

def _poids(lieu, regles) -> float:
    """Ce qu'un lieu demande de pièces : ses habitants, ceux d'un bourg comptant plusieurs fois."""
    return lieu.population * (regles.pieces["poids_du_bourg"] if lieu.rang == 0 else 1)


def installer(monde, regles=None) -> None:
    """Pose les pièces du premier jour, sans aléa : chaque bourse selon ses gens, dont une part est déjà au trésor
    du maître du lieu et une autre à celui de chacun de ses suzerains."""
    regles = charger_regles() if regles is None else regles
    suzerains = {m.id: m.suzerain for m in monde.maisons}
    etat = Monnaie(tresors={m.id: 0.0 for m in monde.maisons})
    for cid, cellule in sorted(monde.cells.items()):
        bourses = []
        for lieu in sorted(cellule.lieux, key=lambda l: l.rang):
            pieces = regles.pieces["par_habitant"] * _poids(lieu, regles)
            reste, maison, part = pieces, lieu.maitre, regles.pieces["au_maitre_le_premier_jour"]
            while maison is not None:
                etat.tresors[maison] += part * pieces
                reste -= part * pieces
                maison, part = suzerains[maison], regles.pieces["au_suzerain_le_premier_jour"]
            bourses.append(reste)
        etat.bourses[cid] = bourses
    etat.depart = total(etat)
    monde.monnaie = etat


# --- Le mois ------------------------------------------------------------------------

def au_mois(monde, regles=None) -> None:
    """Les comptes du mois, une seule fois par tick : un jour rejoué après une erreur ne les refait pas."""
    etat = monnaie_de(monde)
    if etat is None or etat.compte_le == monde.ticks_ecoules:
        return
    regles = charger_regles() if regles is None else regles
    etat.compte_le = monde.ticks_ecoules
    for compte in etat.comptes.values():
        compte[CLOS], compte[EN_COURS] = compte[EN_COURS], {}
    _frapper(monde, etat, regles)
    _faire_circuler(monde, etat, regles)
    _lever_l_impot(monde, etat, regles)
    # Ce que des gestes déjà déposés prendront au trésor leur est gardé. Les banquiers passent avant le conseil, et le
    # conseil avant la cour.
    from sim import dette, gages, negoce
    from sim.intentions import pieces_engagees
    engagees = pieces_engagees(monde)
    dette.au_mois(monde, engagees)
    gages.payer_les_conseils(monde, etat, engagees)
    _tenir_les_cours(monde, etat, regles, engagees)
    _payer_les_soldes(monde, etat, regles, engagees)
    negoce.tenir_les_foires(monde, engagees)


def _pieces_du_minerai(metal, kg, regles) -> float:
    regle = regles.frappe["metaux"][metal]
    return kg * regle["teneur"] * GRAMMES_PAR_KG / regle["grammes_par_florin"]


def _frapper(monde, etat, regles) -> None:
    """Le minerai d'argent et d'or des paniers devient des pièces : la part du maître du bourg part vers son
    trésor, le reste paie les gens du bourg."""
    par_cellule, noms = _routes(monde)
    for cid, cellule in sorted(monde.cells.items()):
        for metal in _constantes.MARCHANDISES_MONNAYEES:
            kg = lire_stock_marchandise(cellule, metal)
            if kg <= 0:
                continue
            for entite in (cellule, *cellule.lieux):
                ecrire_stock_marchandise(entite, metal, 0.0)
            pieces = _pieces_du_minerai(metal, kg, regles)
            etat.fondu_kg += kg
            etat.frappe += pieces
            indices, durees = par_cellule.get(cid, ((-1,), (0,)))
            au_maitre = pieces * regles.frappe["part_du_maitre"] if indices[0] >= 0 else 0.0
            if au_maitre:
                envoyer(etat, monde.ticks_ecoules + durees[0] - 1, noms[indices[0]], MINES, au_maitre)
            etat.bourses[cid][0] += pieces - au_maitre


def _routes(monde) -> tuple:
    """`(cell_id → (indice du maître de chaque rang, jours), noms des maîtres)` ; vides sans registre."""
    routes = monde.routes_des_lieux
    return (routes.par_cellule, routes.noms) if routes else ({}, ())


def _voisines(monde) -> list:
    """Les paires de cellules qui se touchent par la terre, chacune une fois."""
    cellules = monde.cells
    return sorted({(min(a["a"], a["b"]), max(a["a"], a["b"])) for a in monde.adjacency
                   if a["a"] in cellules and a["b"] in cellules and a["a"] != a["b"]})


def part_du_mois() -> float:
    """La part d'une année que dure un mois de comptes."""
    return _constantes.FENETRE_FLUX_TICKS * _constantes.TICK_DURATION_DAYS / _constantes.CALENDAR_DAYS_PER_YEAR


def _faire_circuler(monde, etat, regles) -> None:
    """L'usure du mois, puis les pièces qui vont où elles manquent : entre provinces voisines, de celle où chacun en
    porte le plus à celle où chacun en porte le moins, puis entre les lieux de chaque province."""
    garde = 1 - regles.pieces["perte_par_an"] * part_du_mois()
    entre, dedans = regles.circulation["entre_voisines"], regles.circulation["dans_la_province"]
    poids = {cid: [_poids(lieu, regles) for lieu in monde.cells[cid].lieux] for cid in etat.bourses}
    sommes = {cid: sum(p) for cid, p in poids.items()}
    avant = {cid: math.fsum(bourses) for cid, bourses in etat.bourses.items()}
    gardees = {cid: pieces * garde for cid, pieces in avant.items()}
    etat.perdu += math.fsum(avant.values()) - math.fsum(gardees.values())
    apres = dict(gardees)
    for a, b in _voisines(monde):
        if sommes[a] and sommes[b]:
            passe = entre * min(sommes[a], sommes[b]) * (gardees[a] / sommes[a] - gardees[b] / sommes[b])
            apres[a] -= passe
            apres[b] += passe
    for cid, bourses in list(etat.bourses.items()):
        if not sommes[cid] or avant[cid] <= 0:
            # Sans habitants, rien ne circule ; sans pièces, ce qui arrive se partage d'emblée.
            etat.bourses[cid] = ([p * garde for p in bourses] if not sommes[cid]
                                 else [apres[cid] * p / sommes[cid] for p in poids[cid]])
            continue
        part, par_tete = apres[cid] / avant[cid], apres[cid] / sommes[cid]
        etat.bourses[cid] = [(1 - dedans) * pieces * part + dedans * par_tete * p
                             for pieces, p in zip(bourses, poids[cid])]


def _facteurs_de_l_impot(monde) -> dict:
    """`(cell_id, rang)` → ce que les modificateurs font à l'impôt du lieu ; vide quand aucun ne le touche."""
    return _modificateurs.facteurs_du_monde(monde, grandeurs=(GRANDEUR_IMPOT,)).get(GRANDEUR_IMPOT, {})


def _lever_l_impot(monde, etat, regles) -> None:
    """Chaque lieu tenu donne à son maître la part de sa bourse que dit son niveau d'impôt ; elle part en coffre.
    Un bourg assiégé, portes closes, ne donne rien."""
    from sim.guerre import places_assiegees
    par_cellule, noms = _routes(monde)
    taux = [niveau_d_impot(monde, nom, regles).par_mois for nom in noms]
    facteurs, assiegees = _facteurs_de_l_impot(monde), places_assiegees(monde)
    for cid, (indices, durees) in par_cellule.items():
        bourses = etat.bourses[cid]
        for rang, (indice, jours) in enumerate(zip(indices, durees)):
            if indice < 0 or (rang == 0 and cid in assiegees):
                continue
            pieces = min(bourses[rang], bourses[rang] * taux[indice] * facteurs.get((cid, rang), 1))
            if pieces > 0:
                bourses[rang] -= pieces
                envoyer(etat, monde.ticks_ecoules + jours - 1, noms[indice], IMPOT, pieces)


def impot_d_une_rente(monde, maison, cell_id, rang, pieces_par_an, regles=None) -> float:
    """Ce que la maison tirerait, la première année, de pièces qui entrent mois après mois dans la bourse d'un lieu : l'impôt
    de son maître au niveau du jour, dont chaque vassal laisse sa part au-dessus de lui. Rien si le lieu n'est pas de son pays."""
    from sim.raisons import chaine, index_des_maisons
    regles = charger_regles() if regles is None else regles
    lignee = chaine(monde, index_des_maisons(monde), monde.cells[cell_id].lieux[rang].maitre)
    if maison not in lignee:
        return 0.0
    taux = min(1, niveau_d_impot(monde, lignee[0], regles).par_mois * _facteurs_de_l_impot(monde).get((cell_id, rang), 1))
    bourse = leve = 0.0
    for _mois in range(round(1 / part_du_mois())):
        bourse += pieces_par_an * part_du_mois()
        leve += bourse * taux
        bourse -= bourse * taux
    return leve * math.prod(part_due(monde, vassal, regles) for vassal in lignee[:lignee.index(maison)])


def recettes_ordinaires(etat, maison) -> float:
    """Ce que le dernier mois fini a rapporté à la maison de recettes qui reviennent, la part du suzerain ôtée."""
    clos = etat.comptes.get(maison, {}).get(CLOS, {})
    return max(0.0, math.fsum(clos.get(ligne, 0.0) for ligne in (*ORDINAIRES, SUZERAIN)))


def depense_de_la_cour(train, recettes, tresor) -> float:
    return train.des_recettes * recettes + train.du_tresor * max(0.0, tresor)


def _lieu_de_depense(monde, maison) -> tuple | None:
    """`(cell_id, rang)` où une maison dépense : son siège ; hors carte, le plus peuplé de ceux de ses vassaux."""
    if maison.cell_id is not None:
        return maison.cell_id, maison.rang
    sieges = [(monde.cells[m.cell_id].lieux[m.rang].population, -m.cell_id, -m.rang) for m in monde.maisons
              if m.suzerain == maison.id and m.cell_id is not None]
    if not sieges:
        return None
    _habitants, cell_id, rang = max(sieges)
    return -cell_id, -rang


def _tenir_les_cours(monde, etat, regles, engagees) -> None:
    """Chaque maison dépense son hôtel à son siège, ou chez ses vassaux quand elle siège hors de la carte."""
    for maison in monde.maisons:
        libres = etat.tresors.get(maison.id, 0.0) - engagees.get(maison.id, 0)
        lieu = _lieu_de_depense(monde, maison) if libres > 0 else None
        if lieu is None:
            continue
        train = train_de_la_cour(monde, maison.id, regles)
        depense = depense_de_la_cour(train, recettes_ordinaires(etat, maison.id), etat.tresors[maison.id])
        payer(monde, maison.id, min(depense, libres), COUR, *lieu)


def solde_d_un_homme(monde, maison, regles) -> float:
    """Les pièces qu'un homme de cette maison reçoit par mois : la solde du monde, et ce que ses lois en font."""
    from sim import lois
    return regles.solde["par_homme_et_par_mois"] * lois.facteur(monde, maison, lois.SOLDE)


def _payer_les_soldes(monde, etat, regles, engagees) -> None:
    """Chaque armée reçoit sa solde, dépensée au lieu où elle se tient ; devant une place, aux champs qui la nourrissent.
    Une part des hommes que le trésor ne paie pas rentre chez elle, sauf d'une bataille encore ouverte."""
    from sim.guerre import deserter
    from sim.rencontres import en_bataille
    for armee in sorted(getattr(monde, "armees", ()), key=lambda a: a.identifiant):
        du = armee.hommes * solde_d_un_homme(monde, armee.maison, regles)
        if du <= 0:
            continue
        rang = armee.rang
        if armee.siege is not None and rang == 0 and len(etat.bourses[armee.cell_id]) > 1:
            rang = 1
        libres = max(0.0, etat.tresors.get(armee.maison, 0.0) - engagees.get(armee.maison, 0))
        verse = payer(monde, armee.maison, min(du, libres), SOLDE, armee.cell_id, rang)
        partent = math.floor(armee.hommes * (1 - verse / du) * regles.solde["part_des_deserteurs"])
        if partent > 0 and not en_bataille(monde, armee.identifiant):
            deserter(monde, armee, partent)


# --- Le jour ------------------------------------------------------------------------

def part_due(monde, maison, regles) -> float:
    """La part de ses recettes ordinaires qu'un vassal rend à son suzerain : la coutume, et ce qu'il en reste d'après ce que
    le prince exige et ce que le vassal lui refuse (`sim.vassalite`)."""
    return regles.impot["part_due_au_suzerain"] * _vassalite.facteurs(monde, _vassalite.DUS).get(maison, 1.0)


def _route_du_du(monde, maison) -> tuple | None:
    """`(suzerain, jours)` : où va la part due par la maison ; par la mer si le suzerain siège hors carte. None sans suzerain."""
    dus = monde.dus_des_vassaux
    if maison in dus.par_mer:
        return dus.par_mer[maison], max(1, _constantes.JOURS_DE_MER)
    return dus.routes.get(maison)


def avancer(monde) -> None:
    """Les coffres arrivés du jour entrent au trésor ; de leurs recettes ordinaires, la part du suzerain repart aussitôt."""
    etat = monnaie_de(monde)
    coffres = None if etat is None else etat.en_route.pop(monde.ticks_ecoules, None)
    if not coffres:
        return
    regles = charger_regles()
    for (maison, ligne), pieces in sorted(coffres.items()):
        etat.tresors[maison] = etat.tresors.get(maison, 0.0) + pieces
        _noter(etat, maison, ligne, pieces)
        part = part_due(monde, maison, regles) if ligne in ORDINAIRES else 0
        route = _route_du_du(monde, maison) if part > 0 else None
        if route is not None:
            suzerain, jours = route
            du = pieces * part
            etat.tresors[maison] -= du
            _noter(etat, maison, SUZERAIN, -du)
            envoyer(etat, monde.ticks_ecoules + jours, suzerain, VASSAUX, du)


# --- Les choix d'une maison ------------------------------------------------------------

def fixer_impot(monde, maison, niveau, regles=None) -> None:
    """Le niveau vaut dès les prochains comptes ; ce qu'il fait aux départs se pose au pays le jour même."""
    regles = charger_regles() if regles is None else regles
    etat = monde.monnaie
    if niveau == regles.impot["par_defaut"]:
        etat.impots.pop(maison, None)
    else:
        etat.impots[maison] = niveau
    choisi, source = regles.niveaux[niveau], f"{SOURCE_IMPOT}:{maison}"
    restantes = [p for p in monde.modificateurs if p.source != source]
    if choisi.departs:
        restantes.append(_modificateurs.Pose(
            f"impot-{niveau}", f"Impôt {choisi.nom.lower()}", GRANDEUR_DEPARTS, choisi.departs, source,
            ("pays", maison), monde.ticks_ecoules, None))
    monde.modificateurs = sorted(restantes, key=_modificateurs._ordre)


def tenir_la_cour(monde, maison, train, regles=None) -> None:
    regles = charger_regles() if regles is None else regles
    if train == regles.cour["par_defaut"]:
        monde.monnaie.cours.pop(maison, None)
    else:
        monde.monnaie.cours[maison] = train


def depenses_courantes(monde, maison, regles) -> float:
    """Ce que la maison a dépensé pour sa cour et son conseil le mois fini, et ce que ses armées, ses intrigues et ses dettes
    lui coûtent par mois aujourd'hui."""
    from sim import dette, intrigue
    clos = monde.monnaie.comptes.get(maison, {}).get(CLOS, {})
    hommes = sum(a.hommes for a in monde.armees if a.maison == maison)
    return (hommes * solde_d_un_homme(monde, maison, regles) - clos.get(COUR, 0.0) - clos.get(GAGES, 0.0)
            + intrigue.florins_du_mois(monde, maison) + dette.interets_du_mois(monde, maison))


def derives_du_mois(monde, maison, regles) -> dict:
    """jauge → ce que l'impôt, le péage, la monnaie affaiblie et la cour de la maison y ajoutent chaque mois."""
    from sim import dette, negoce
    return {"concorde": math.fsum((niveau_d_impot(monde, maison, regles).concorde, negoce.derive_de_la_concorde(monde, maison),
                                   dette.derive_de_la_concorde(monde, maison))),
            "renom": train_de_la_cour(monde, maison, regles).renom}


# --- Ce que le trésor sert -------------------------------------------------------------

def _assiettes(monde, etat) -> dict:
    """maison → les pièces que son impôt entame : les bourses de ses lieux, leurs facteurs compris."""
    par_cellule, noms = _routes(monde)
    facteurs = _facteurs_de_l_impot(monde)
    assiettes = {}
    for cid, (indices, _durees) in par_cellule.items():
        for rang, indice in enumerate(indices):
            if indice >= 0:
                pieces = etat.bourses[cid][rang] * facteurs.get((cid, rang), 1)
                assiettes[noms[indice]] = assiettes.get(noms[indice], 0.0) + pieces
    return assiettes


def _mines_du_mois(monde, regles) -> dict:
    """maison → ce que ses mines d'argent et d'or lui rapportent en un mois, au débit d'aujourd'hui."""
    from sim.engine import _extraction_du_tick_kg
    par_cellule, noms = _routes(monde)
    mines = {}
    for cid, enregistrement in monde.carte.items():
        if not enregistrement.get("gisements") or cid not in par_cellule or par_cellule[cid][0][0] < 0:
            continue
        extrait = _extraction_du_tick_kg(monde.cells[cid], monde.carte)
        for metal in _constantes.MARCHANDISES_MONNAYEES:
            if extrait.get(metal):
                maitre = noms[par_cellule[cid][0][0]]
                mines[maitre] = mines.get(maitre, 0.0) + _constantes.FENETRE_FLUX_TICKS * regles.frappe[
                    "part_du_maitre"] * _pieces_du_minerai(metal, extrait[metal], regles)
    return mines


def _lire_les_recettes(monde, regles) -> tuple:
    """`(recettes, vassaux)` : ce que l'impôt, les péages, les vassaux et les mines rapportent par mois à une maison, et ceux
    qui lui rendent leur part."""
    from sim import negoce
    assiettes, mines = _assiettes(monde, monde.monnaie), _mines_du_mois(monde, regles)
    vassaux, dus = {}, monde.dus_des_vassaux
    for vassal, suzerain in sorted([*dus.par_mer.items(), *((v, s) for v, (s, _jours) in dus.routes.items())]):
        vassaux.setdefault(suzerain, []).append(vassal)

    def recettes(qui) -> tuple:
        return (assiettes.get(qui, 0.0) * niveau_d_impot(monde, qui, regles).par_mois, negoce.recettes_du_mois(monde, qui),
                math.fsum(part_due(monde, v, regles) * sum(recettes(v)) for v in vassaux.get(qui, ())), mines.get(qui, 0.0))
    return recettes, vassaux


def coutume_des_vassaux(monde, maison) -> dict:
    """vassal → les pièces qu'il rendrait par mois à la maison par la coutume, avant ce que `sim.vassalite` y change."""
    regles = charger_regles()
    recettes, vassaux = _lire_les_recettes(monde, regles)
    return {v: regles.impot["part_due_au_suzerain"] * sum(recettes(v)) for v in vassaux.get(maison, ())}


def prevoir(monde, maison, regles=None) -> dict:
    """ligne → pièces d'un mois ordinaire si rien ne change : ce que l'impôt, les péages, les vassaux et les mines
    rapporteront, ce que le suzerain, les banquiers, le conseil, la cour, la solde, les foires et les intrigues prendront,
    et le grain du marché."""
    from sim import dette, gages, intrigue, marche, negoce
    regles = charger_regles() if regles is None else regles
    etat, (recettes, _vassaux) = monde.monnaie, _lire_les_recettes(monde, regles)
    impot, peages, des_vassaux, des_mines = recettes(maison)
    brut = impot + peages + des_vassaux + des_mines
    du = 0.0 if _route_du_du(monde, maison) is None else brut * part_due(monde, maison, regles)
    train = train_de_la_cour(monde, maison, regles)
    solde = solde_d_un_homme(monde, maison, regles) * sum(a.hommes for a in monde.armees if a.maison == maison)
    lignes = {IMPOT: impot, PEAGES: peages, VASSAUX: des_vassaux, MINES: des_mines, SUZERAIN: -du,
              COUR: -depense_de_la_cour(train, brut - du, etat.tresors.get(maison, 0.0)), SOLDE: -solde,
              GAGES: -gages.du_mois(monde, maison, brut - du),
              FOIRES: -negoce.depenses_du_mois(monde, maison), INTRIGUES: -intrigue.florins_du_mois(monde, maison),
              INTERETS: -dette.interets_du_mois(monde, maison), GRAIN: marche.florins_du_mois(monde, maison)}
    return {ligne: pieces for ligne, pieces in lignes.items() if pieces}


def lire_les_recettes_prevues(monde):
    """maison → ce qu'un mois ordinaire lui rapporterait de recettes qui reviennent, la part du suzerain ôtée ; le monde est lu
    une fois pour toutes les maisons qu'on demande."""
    regles = charger_regles()
    recettes, _vassaux = _lire_les_recettes(monde, regles)

    def prevues(maison) -> float:
        brut = math.fsum(recettes(maison))
        return max(0.0, brut if _route_du_du(monde, maison) is None else brut * (1 - part_due(monde, maison, regles)))
    return prevues


def recettes_prevues(monde, maison) -> float:
    """Ce qu'un mois ordinaire rapporterait à la maison de recettes qui reviennent, la part du suzerain ôtée."""
    return lire_les_recettes_prevues(monde)(maison)


def _lignes_servies(lignes, regles) -> list:
    """Les recettes puis les dépenses, dans l'ordre des lignes, avec leur nom."""
    return [{"ligne": ligne, "nom": regles.lignes[ligne], "florins": lignes[ligne]}
            for signe in (1, -1) for ligne in LIGNES if signe * lignes.get(ligne, 0.0) > 0]


def document_du_tresor(monde, maison, regles=None) -> dict:
    """`GET /tresor` : le trésor de la maison, ses comptes, son mois à venir et ce que chaque choix y changerait."""
    from sim import intentions
    regles = charger_regles() if regles is None else regles
    etat = monde.monnaie
    prevues = prevoir(monde, maison, regles)
    comptes = etat.comptes.get(maison, {EN_COURS: {}, CLOS: {}})
    assiette = _assiettes(monde, etat).get(maison, 0.0)
    recettes = max(0.0, math.fsum(prevues.get(ligne, 0.0) for ligne in (*ORDINAIRES, SUZERAIN)))
    tresor = etat.tresors.get(maison, 0.0)
    return {
        "maison": maison, "tick": monde.ticks_ecoules, "date": monde.date_simulation,
        "florins": tresor, "libres": intentions.pieces_libres(monde, maison),
        "en_route": math.fsum(pieces for coffres in etat.en_route.values()
                              for (qui, _ligne), pieces in coffres.items() if qui == maison),
        "prochains_comptes": _constantes.date_de_tick(prochains_comptes(monde)),
        "prevu": _lignes_servies(prevues, regles), "solde_prevu": math.fsum(prevues.values()),
        "mois": _lignes_servies(comptes[EN_COURS], regles), "clos": _lignes_servies(comptes[CLOS], regles),
        "impot": {"choisi": niveau_d_impot(monde, maison, regles).id,
                  "choix": [{"id": n.id, "nom": n.nom, "par_mois": n.par_mois, "florins": assiette * n.par_mois,
                             "departs": n.departs, "concorde": n.concorde} for n in regles.niveaux.values()]},
        "cour": {"choisi": train_de_la_cour(monde, maison, regles).id,
                 "choix": [{"id": c.id, "nom": c.nom, "florins": -depense_de_la_cour(c, recettes, tresor),
                            "renom": c.renom} for c in regles.trains.values()]},
        "solde_par_homme": solde_d_un_homme(monde, maison, regles),
    }


def prochains_comptes(monde) -> int:
    """Le tick des prochains comptes du mois."""
    mois = _constantes.FENETRE_FLUX_TICKS
    return (monde.ticks_ecoules // mois + 1) * mois
