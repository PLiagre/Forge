"""La guerre : déclarer, lever, marcher, assiéger, renvoyer.

Chaque geste est une intention (`sim/intentions.py`) que le joueur et l'IA
déposent par le même chemin ; ce module dit pourquoi elle se refuse et ce
qu'elle écrit au monde quand elle s'applique. Les chiffres vivent dans
`data/guerre.toml` (niveau 2) ; les raisons de guerre, la paix entre maisons
liées et la table de 1400 sont dans `sim/raisons.py`.

Une guerre oppose deux pays et ceux qui viennent les aider (`sim/diplomatie.py`), et les
vassaux suivent leur suzerain. Ce qu'une maison tient sous les armes se borne à une part
des habitants de son pays.

Les soldats sont des habitants : la levée les retire de leurs lieux et des
paysans de leur cellule, le renvoi les rend à leur lieu d'origine, comme
paysans. Les vivres sortent du grenier de la maison et y reviennent au renvoi :
aucun kilo ni aucune personne ne se crée. Une armée garde ses hommes par lieu
d'origine ; `cell_id` reste la seule clé spatiale.

Le bourg d'une place assiégée se rationne, des habitants le fuient vers les lieux
ouverts, et le monde tient le compte du siège (`Siege`) jusqu'à sa levée ou la
chute, où une part des fuyards rentre.
"""
from dataclasses import dataclass, replace
import functools
import heapq
import math
from pathlib import Path

import sim.constants as _constantes
from sim import famille as _famille
from sim import flux as _flux
from sim import modificateurs as _modificateurs
from sim import monnaie as _monnaie
from sim import vassalite as _vassalite
from sim.lecture_toml import lire_toml
from sim.model import (_NoBadSpatialField, ecrire_habitants_par_metier, ecrire_maitre, ecrire_stock_marchandise,
                       lire_habitants_par_metier, lire_stock_marchandise)
from sim.raisons import (GuerreInvalide, Raison, chaine, couples, en_conflit, index_des_maisons,
                         lignee_du_registre, lire_le_dossier, pays_du_registre, tete_du_pays, treve_entre, verifier_paix_interieure)

_CHEMIN = Path(__file__).parents[1] / "data" / "guerre.toml"
GRANDEUR_LEVEE = "levee"
GRANDEUR_SIEGE = "siege"
_SECTIONS = {
    "levee": {"part_maximale", "batiment", "part_du_pays", "hommes_maximum"},
    "marche": {"km_par_jour", "relief"},
    "vivres": {"ration_kg_par_homme_par_jour", "part_prise_par_jour"},
    "siege": {"jours_de_faim_avant_la_chute", "dette_maximale_rations", "fuite_a_l_arrivee",
              "fuite_par_jour_de_faim", "retour_des_fuyards"},
    "ia": {"jours_de_marche_max", "jours_de_siege_voulus", "hommes_minimum", "annees_de_paix",
           "annees_de_paix_du_caractere", "rapport_pour_secourir"},
}
_CHAMPS_D_UNE_LEVEE = ("cell", "rang", "hommes")
# Le séparateur des milliers des textes du monde, celui de l'écran (`TexteDuMonde` côté Unity).
_ESPACE_DES_MILLIERS = " "
# Le vrai signe moins des textes du monde : un trait d'union se lirait comme un trait.
MOINS = "−"
# Les décimales au plus d'un nombre écrit dans un refus, comme les masses de l'écran.
DECIMALES_DES_TEXTES = 2
_POUR_CENT = 100


def ecrire_nombre(valeur, decimales=DECIMALES_DES_TEXTES) -> str:
    """Un nombre comme l'écran l'écrit : milliers séparés, virgule décimale, au plus `decimales` décimales.

    Sous zéro, le vrai signe moins ; ce qui s'arrondit à zéro s'écrit « 0 ». Les refus des gestes de guerre se lisent
    tels quels par le joueur : aucun identifiant, et chaque nombre suivi de son unité.
    """
    arrondi = round(valeur, decimales)
    entier, _, fraction = f"{abs(arrondi):,.{decimales}f}".partition(".")
    fraction = fraction.rstrip("0")
    entier = entier.replace(",", _ESPACE_DES_MILLIERS)
    return (MOINS if arrondi < 0 else "") + entier + ("," + fraction if fraction else "")


@dataclass(frozen=True)
class Regles:
    part_maximale_levee: float
    batiment_de_levee: str
    vitesse_marche_km_par_jour: float
    # relief → ce qu'une armée y garde de son allure de plaine.
    relief_de_marche: dict
    ration_kg_par_homme_par_jour: float
    part_prise_par_jour: float
    jours_de_faim_avant_la_chute: int
    ia_jours_de_marche_max: int
    ia_jours_de_siege_voulus: int
    ia_hommes_minimum: int
    part_du_pays: float
    hommes_maximum: int
    ia_annees_de_paix: int
    dette_maximale_rations: float
    fuite_a_l_arrivee: float
    fuite_par_jour_de_faim: float
    ia_rapport_pour_secourir: float
    retour_des_fuyards: float
    # trait → ce qu'il multiplie aux années de paix de qui gouverne une maison de l'IA.
    ia_annees_de_paix_du_caractere: dict


@dataclass(frozen=True)
class Guerre(_NoBadSpatialField):
    """Une guerre : la maison qui l'a déclarée, celle qu'elle vise, son tick et sa raison.

    `allies` : `(maison, tête du camp qu'elle aide, tick de son entrée)`, dans l'ordre de leur entrée. Seules les
    deux têtes traitent la paix, pour tout leur camp (`sim/paix.py`).
    """

    identifiant: int
    agresseur: str
    defenseur: str
    debut: int
    raison: Raison | None = None
    allies: tuple = ()

    def en_document(self) -> dict:
        return {"identifiant": self.identifiant, "agresseur": self.agresseur,
                "defenseur": self.defenseur, "debut": self.debut,
                "raison": None if self.raison is None else self.raison.en_document(),
                "allies": [{"maison": maison, "tete": tete, "depuis": depuis} for maison, tete, depuis in self.allies]}


@dataclass(frozen=True)
class Armee(_NoBadSpatialField):
    """Une armée en campagne.

    `cell_id`, `rang` : le lieu où elle se trouve. `effectifs` : ses hommes par
    lieu d'origine, `((cell_id, rang, hommes), …)` triés, chaque compte positif.
    `destination` : le lieu où elle marche, ou None ; `route` : les cellules qui
    restent à traverser, la dernière étant celle de la destination ;
    `avance_km` : le chemin déjà fait vers la prochaine. `siege` : la cellule
    dont elle assiège le bourg, ou None. `dette_kg` et `reste_mortalite` : sa
    faim, comme celle d'un lieu.
    """

    identifiant: int
    maison: str
    cell_id: int
    rang: int
    effectifs: tuple
    vivres_kg: float
    debut: int
    destination: tuple | None = None
    route: tuple = ()
    avance_km: float = 0.0
    siege: int | None = None
    dette_kg: float = 0.0
    reste_mortalite: float = 0.0

    @property
    def hommes(self) -> int:
        return sum(hommes for _cid, _rang, hommes in self.effectifs)

    def en_document(self) -> dict:
        return {"identifiant": self.identifiant, "maison": self.maison, "cell_id": self.cell_id,
                "rang": self.rang, "effectifs": [list(e) for e in self.effectifs], "hommes": self.hommes,
                "vivres_kg": self.vivres_kg, "debut": self.debut,
                "destination": None if self.destination is None else list(self.destination),
                "route": list(self.route), "avance_km": self.avance_km, "siege": self.siege,
                "dette_kg": self.dette_kg, "reste_mortalite": self.reste_mortalite}


@dataclass(frozen=True)
class Siege(_NoBadSpatialField):
    """Le compte d'un siège, du premier assiégeant à la levée ou à la chute.

    `habitants` : ceux du bourg avant la première fuite ; `morts`, `naissances` : ceux du
    bourg depuis ; `leves` : ses hommes partis sous les armes moins ceux rentrés ;
    `refuges` : `((cell_id, rang, personnes), …)` triés, les fuyards cumulés par lieu
    d'accueil ; `reste_fuite` : la fraction d'habitant qui attend de fuir. Chaque jour,
    `habitants + naissances − morts − leves − fuyards` est la population du bourg.
    `travaux` : ce que l'assiégeant a bâti devant les murs (`sim.siege.Travaux`), ou None.
    """

    cell_id: int
    assiegeant: str
    defenseur: str
    debut: int
    habitants: int
    morts: int = 0
    naissances: int = 0
    leves: int = 0
    refuges: tuple = ()
    reste_fuite: float = 0.0
    travaux: object = None

    @property
    def fuyards(self) -> int:
        return sum(personnes for _cid, _rang, personnes in self.refuges)

    def en_document(self) -> dict:
        return {"cell_id": self.cell_id, "assiegeant": self.assiegeant, "defenseur": self.defenseur,
                "debut": self.debut, "habitants": self.habitants, "morts": self.morts,
                "naissances": self.naissances, "leves": self.leves, "fuyards": self.fuyards,
                "refuges": [list(r) for r in self.refuges], "reste_fuite": self.reste_fuite,
                "travaux": None if self.travaux is None else self.travaux.en_document()}


def _nombre(valeur, ou, minimum, maximum=None, strict=True):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
        raise GuerreInvalide(f"{ou} : nombre fini attendu")
    if valeur < minimum or (strict and valeur == minimum) or (maximum is not None and valeur > maximum):
        borne = "]" if strict else "["
        raise GuerreInvalide(f"{ou} : nombre dans {borne}{minimum}, {maximum if maximum is not None else '∞'}] attendu")
    return float(valeur)


def _lire_le_relief(brute) -> dict:
    """relief → part de l'allure de plaine : tous les reliefs de la carte, et eux seuls."""
    connus = _constantes.facteurs_transport_par_relief()
    if not isinstance(brute, dict) or set(brute) != set(connus):
        raise GuerreInvalide(f"marche.relief : {sorted(connus)} attendus, reçu {brute!r}")
    return {relief: _nombre(brute[relief], f"marche.relief.{relief}", 0, 1) for relief in sorted(brute)}


def _lire_le_caractere(brute) -> dict:
    """trait → facteur au-dessus de 0 : des traits de la famille, eux seuls."""
    from sim import famille
    ou = "ia.annees_de_paix_du_caractere"
    if not isinstance(brute, dict):
        raise GuerreInvalide(f"{ou} : table attendue")
    for trait in sorted(set(brute) - set(famille.regles_de_la_famille()["traits"])):
        raise GuerreInvalide(f"{ou} : trait inconnu : {trait}")
    return {trait: _nombre(brute[trait], f"{ou}.{trait}", 0) for trait in sorted(brute)}


def lire_regles(document, types=None) -> Regles:
    """Valide un document déjà lu ; le bâtiment de la levée existe dans les bâtiments de province."""
    if not isinstance(document, dict):
        raise GuerreInvalide("document de la guerre : table attendue")
    for section in sorted(set(document) - set(_SECTIONS)):
        raise GuerreInvalide(f"section inconnue : {section}")
    for section, champs in _SECTIONS.items():
        brute = document.get(section)
        if not isinstance(brute, dict):
            raise GuerreInvalide(f"{section} : table attendue")
        if set(brute) != champs:
            raise GuerreInvalide(f"{section} : champs {sorted(champs)} attendus, reçu {sorted(brute)}")
    if types is None:
        from sim.batiments import charger_types
        types = charger_types()
    batiment = document["levee"]["batiment"]
    if batiment not in types:
        raise GuerreInvalide(f"levee.batiment : {batiment!r} absent des bâtiments de province")
    entiers = {}
    for section, champ in (("siege", "jours_de_faim_avant_la_chute"), ("ia", "jours_de_marche_max"),
                           ("ia", "jours_de_siege_voulus"), ("ia", "hommes_minimum"),
                           ("levee", "hommes_maximum"), ("ia", "annees_de_paix")):
        valeur = document[section][champ]
        if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 1:
            raise GuerreInvalide(f"{section}.{champ} : entier au moins égal à 1 attendu")
        entiers[section, champ] = valeur
    return Regles(
        _nombre(document["levee"]["part_maximale"], "levee.part_maximale", 0, 1),
        batiment,
        _nombre(document["marche"]["km_par_jour"], "marche.km_par_jour", 0),
        _lire_le_relief(document["marche"]["relief"]),
        _nombre(document["vivres"]["ration_kg_par_homme_par_jour"], "vivres.ration_kg_par_homme_par_jour", 0),
        _nombre(document["vivres"]["part_prise_par_jour"], "vivres.part_prise_par_jour", 0, 1, strict=False),
        entiers["siege", "jours_de_faim_avant_la_chute"], entiers["ia", "jours_de_marche_max"],
        entiers["ia", "jours_de_siege_voulus"], entiers["ia", "hommes_minimum"],
        _nombre(document["levee"]["part_du_pays"], "levee.part_du_pays", 0, 1), entiers["levee", "hommes_maximum"],
        entiers["ia", "annees_de_paix"],
        _nombre(document["siege"]["dette_maximale_rations"], "siege.dette_maximale_rations", 0),
        _nombre(document["siege"]["fuite_a_l_arrivee"], "siege.fuite_a_l_arrivee", 0, 1, strict=False),
        _nombre(document["siege"]["fuite_par_jour_de_faim"], "siege.fuite_par_jour_de_faim", 0, 1, strict=False),
        _nombre(document["ia"]["rapport_pour_secourir"], "ia.rapport_pour_secourir", 0),
        _nombre(document["siege"]["retour_des_fuyards"], "siege.retour_des_fuyards", 0, 1, strict=False),
        _lire_le_caractere(document["ia"]["annees_de_paix_du_caractere"]))


def charger_regles(chemin=None) -> Regles:
    return lire_regles(lire_toml(chemin if chemin is not None else _CHEMIN))


# --- L'allure d'une armée ---------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _allures_par_relief() -> dict:
    """`Regles.relief_de_marche`, lue une fois : chaque arête d'une route la demande."""
    return charger_regles().relief_de_marche


def _allure(carte, cell_id) -> float:
    """Ce que le relief de la cellule laisse à une armée de son allure de plaine."""
    relief = (carte.get(cell_id) or {}).get("relief")
    allures = _allures_par_relief()
    if relief not in allures:
        raise GuerreInvalide(f"cellule {cell_id} : relief {relief!r} inconnu")
    return allures[relief]


def longueur_de_marche(monde, a, b) -> float:
    """Les kilomètres freinés d'une arête pour une armée : sa longueur, à l'allure du plus rude des deux reliefs."""
    from sim.convois import _longueur_arete
    return _longueur_arete(monde, a, b, _allure)


# --- Lire le monde --------------------------------------------------------------

def _maison(monde, identifiant):
    if not isinstance(identifiant, str):
        return None
    return next((m for m in monde.maisons if m.id == identifiant), None)


def _bourg(cellule):
    return next((lieu for lieu in cellule.lieux if lieu.rang == 0), None)


def _paysans(cellule) -> int:
    metiers = lire_habitants_par_metier(cellule)
    return cellule.population if metiers == -1 else metiers.get(_constantes.METIER_PAYSANS, 0)


def en_guerre(monde, a, b, declarees=(), par_id=None) -> bool:
    """Vrai si une guerre, déclarée ou déposée (`declarees` : couples en attente), oppose une maison de
    la chaîne de `a` à une maison de la chaîne de `b` : les vassaux suivent leur suzerain, les alliés le camp
    qu'ils aident, et la guerre d'un vassal n'engage pas son suzerain. `par_id` (id → fiche) se donne quand on
    appelle en boucle."""
    paires = couples(monde.guerres)
    if not paires and not declarees:
        return False
    par_id = index_des_maisons(monde) if par_id is None else par_id
    # Une déclaration déposée vise un maître : la guerre s'ouvrira contre son pays.
    paires += [(agresseur, tete_du_pays(par_id, cible)) for agresseur, cible in declarees]
    return en_conflit(paires, set(chaine(monde, par_id, a)), set(chaine(monde, par_id, b)))


def hommes_sous_les_armes(monde, cell_id, rang, en_attente=()) -> int:
    """Les hommes de ce lieu dans une armée, de toute maison, plus ceux des levées déposées."""
    total = sum(h for armee in monde.armees for c, r, h in armee.effectifs if (c, r) == (cell_id, rang))
    return total + sum(h for c, r, h in en_attente if (c, r) == (cell_id, rang))


def levee_maximale(monde, cell_id, rang, regles, en_attente=()) -> int:
    """Les hommes que ce lieu peut encore donner : la part de ses habitants, levés compris, moins les levés.

    Les hommes des levées déposées (`en_attente`) sont encore comptés parmi les habitants du lieu.
    """
    lieu = monde.cells[cell_id].lieux[rang]
    leves = hommes_sous_les_armes(monde, cell_id, rang)
    promis = hommes_sous_les_armes(monde, cell_id, rang, en_attente) - leves
    part = regles.part_maximale_levee * _modificateurs.facteur(monde, GRANDEUR_LEVEE, cell_id, rang)
    return max(0, math.floor(part * (lieu.population + leves)) - leves - promis)


def hommes_du_pays_maximum(monde, maison, regles, par_id=None) -> int:
    """Les hommes que la maison peut tenir sous les armes : la part des habitants de ses lieux et de ceux
    de ses vassaux du registre, à tous les degrés, leurs hommes déjà levés compris, sans dépasser
    `hommes_maximum`. Les gens d'un vassal comptent d'après ce qu'il doit à l'ost (`sim.vassalite`).
    Une passe des cellules."""
    par_id = index_des_maisons(monde) if par_id is None else par_id
    pays, par_maitre = pays_du_registre(par_id, maison), {}
    for cellule in monde.cells.values():
        for lieu in cellule.lieux:
            if lieu.maitre in pays:
                par_maitre[lieu.maitre] = par_maitre.get(lieu.maitre, 0) + lieu.population
    for armee in monde.armees:
        for c, r, h in armee.effectifs:
            maitre = monde.cells[c].lieux[r].maitre
            if maitre in pays:
                par_maitre[maitre] = par_maitre.get(maitre, 0) + h
    lignees = {maitre: lignee_du_registre(par_id, maitre) for maitre in par_maitre}
    servent = _vassalite.gens_qui_servent(monde, lignees, par_maitre).get(maison, 0)
    return min(regles.hommes_maximum, math.floor(regles.part_du_pays * servent))


def hommes_de_la_maison_sous_les_armes(monde, maison, en_attente=()) -> int:
    """Les hommes des armées de la maison et de ses levées déposées : un lieu n'est levé que par son maître."""
    return (sum(armee.hommes for armee in monde.armees if armee.maison == maison)
            + sum(h for c, r, h in en_attente if monde.cells[c].lieux[r].maitre == maison))


def raison_levee_fermee(monde, maison, regles) -> str | None:
    """Pourquoi la levée est fermée à cette maison, ou None : une caserne achevée dans sa capitale tenue."""
    fiche = _maison(monde, maison)
    if fiche is None:
        return f"maison inconnue ou mal formée : {maison!r}"
    if fiche.cell_id is None or fiche.cell_id not in monde.cells:
        return "la levée est fermée : votre capitale est hors de la carte"
    bourg = _bourg(monde.cells[fiche.cell_id])
    if bourg is None or bourg.maitre != maison:
        if fiche.rang:
            return "la levée est fermée : votre siège n'est pas le bourg de sa terre"
        return "la levée est fermée : le bourg de votre capitale n'est plus à vous"
    if not any(b.cell_id == fiche.cell_id and b.nature == regles.batiment_de_levee and not b.en_chantier
               for b in monde.batiments_de_province):
        return f"la levée est fermée : aucune {regles.batiment_de_levee} achevée dans votre capitale"
    return None


def chemin(monde, depart, arrivee) -> tuple | None:
    """Les cellules à traverser de `depart` à `arrivee`, arrivée comprise, par le plus court chemin terrestre.

    () dans la même cellule, None sans chemin. Les égalités se départagent par cell_id : même monde, même route.
    """
    if depart == arrivee:
        return ()
    from sim.convois import _voisins_terrestres
    voisins = _voisins_terrestres(monde)
    dist, precedent = {depart: 0.0}, {}
    file = [(0.0, depart)]
    while file:
        cout, noeud = heapq.heappop(file)
        if noeud == arrivee:
            break
        if cout > dist[noeud]:
            continue
        for voisin in voisins.get(noeud, ()):
            nouveau = cout + longueur_de_marche(monde, noeud, voisin)
            if nouveau < dist.get(voisin, math.inf):
                dist[voisin], precedent[voisin] = nouveau, noeud
                heapq.heappush(file, (nouveau, voisin))
    if arrivee not in precedent:
        return None
    etapes, noeud = [], arrivee
    while noeud != depart:
        etapes.append(noeud)
        noeud = precedent[noeud]
    return tuple(reversed(etapes))


def _armee(monde, maison, identifiant):
    """L'armée de cette maison, ou la raison du refus."""
    if isinstance(identifiant, bool) or not isinstance(identifiant, int):
        return None, f"armée invalide : entier attendu, reçu {identifiant!r}"
    armee = next((a for a in monde.armees if a.identifiant == identifiant), None)
    if armee is None:
        return None, "cette armée n'existe plus"
    if armee.maison != maison:
        return None, "cette armée n'est pas à vous"
    from sim.rencontres import en_bataille
    if en_bataille(monde, identifiant):
        return None, "cette armée est aux prises avec l'ennemi : réglez d'abord la bataille"
    return armee, None


# --- Les refus --------------------------------------------------------------------
#
# Un refus d'un geste valide dans sa forme se lit tel quel par le joueur : il ne nomme ni lieu ni
# maison par son identifiant, et chaque nombre porte son unité. Un refus de forme (champ, type)
# garde ce qu'il a reçu : seul un client mal écrit le voit.

def lire_declaration(monde, maison, cible, declarees=(), par_id=None) -> tuple:
    """`(refus, raison)` d'une déclaration : le texte du refus et None, ou None et la `Raison` de la
    guerre, qui s'ouvrirait contre le pays de `cible`. `declarees` : couples déjà déposés."""
    if _maison(monde, maison) is None:
        return f"maison inconnue ou mal formée : {maison!r}", None
    if _maison(monde, cible) is None:
        return f"cible inconnue : {cible!r}", None
    par_id = index_des_maisons(monde) if par_id is None else par_id
    if tete_du_pays(par_id, maison) != maison:
        return "un seigneur ne déclare pas la guerre sans son suzerain", None
    adversaire = tete_du_pays(par_id, cible)
    if adversaire == maison:
        return "on ne se déclare pas la guerre à soi-même", None
    from sim.diplomatie import refus_d_attaquer
    promesse = refus_d_attaquer(monde, maison, adversaire)
    if promesse is not None:
        return promesse, None
    if en_guerre(monde, maison, adversaire, declarees, par_id):
        return "vous êtes déjà en guerre avec cette maison", None
    paix = verifier_paix_interieure(monde, maison, adversaire, par_id)
    if paix is not None:
        return paix, None
    treve = treve_entre(monde, maison, adversaire, par_id)
    if treve is not None:
        return f"une trêve vous lie à cette maison jusqu'au {_constantes.dire_date(treve.fin)}", None
    tient, raison = lire_le_dossier(monde, maison, adversaire, par_id)
    if not tient:
        return "cette maison ne tient aucun lieu : rien à prendre", None
    if raison is None:
        return ("vous n'avez aucune raison de guerre contre cette maison : ni revendication, ni place perdue, "
                "ni terre disputée"), None
    return None, raison


def verifier_declaration(monde, maison, cible, declarees=()) -> str | None:
    """La raison du refus d'une déclaration, ou None. `declarees` : couples déjà déposés."""
    return lire_declaration(monde, maison, cible, declarees)[0]


def lire_lieux_de_levee(brute):
    """`[[cell, rang, hommes], …]` → tuple trié, ou la raison du refus de sa forme."""
    if not isinstance(brute, list) or not brute:
        return None, "lieux : liste non vide de [cell, rang, hommes] attendue"
    lieux = {}
    for entree in brute:
        if (not isinstance(entree, list) or len(entree) != len(_CHAMPS_D_UNE_LEVEE)
                or any(isinstance(v, bool) or not isinstance(v, int) for v in entree)):
            return None, f"lieux : [cell, rang, hommes] entiers attendus, reçu {entree!r}"
        cid, rang, hommes = entree
        if hommes < 1:
            return None, f"lieux : au moins un homme par lieu, reçu {hommes} pour ({cid}, {rang})"
        if (cid, rang) in lieux:
            return None, f"lieux : ({cid}, {rang}) nommé deux fois"
        lieux[cid, rang] = hommes
    return tuple((cid, rang, hommes) for (cid, rang), hommes in sorted(lieux.items())), None


def verifier_levee(monde, maison, lieux, vivres_kg, regles, grain_libre, en_attente=()) -> str | None:
    """La raison du refus d'une levée, ou None.

    `lieux` : la forme lue par `lire_lieux_de_levee`. `grain_libre` : le grain du grenier que les
    intentions déjà déposées n'ont pas engagé. `en_attente` : les `(cell_id, rang, hommes)` des
    levées déjà déposées pour le tick.
    """
    fermee = raison_levee_fermee(monde, maison, regles)
    if fermee is not None:
        return fermee
    if (isinstance(vivres_kg, bool) or not isinstance(vivres_kg, (int, float))
            or not math.isfinite(vivres_kg) or vivres_kg < 0):
        return f"vivres_kg invalide : nombre fini positif ou nul attendu, reçu {vivres_kg!r}"
    if vivres_kg > grain_libre:
        return (f"grenier insuffisant : {ecrire_nombre(vivres_kg)} kg de vivres demandés, "
                f"{ecrire_nombre(grain_libre)} kg disponibles")
    par_cellule = {}
    for cid, rang, hommes in lieux:
        cellule = monde.cells.get(cid)
        if cellule is None or not 0 <= rang < len(cellule.lieux):
            return "ce lieu n'existe pas sur la carte"
        lieu = cellule.lieux[rang]
        if lieu.maitre != maison:
            return "ce lieu n'est pas à vous"
        maximum = levee_maximale(monde, cid, rang, regles, en_attente)
        if hommes > maximum:
            return (f"trop d'hommes : ce lieu peut en donner {ecrire_nombre(maximum)} hommes, "
                    f"{ecrire_nombre(hommes)} hommes demandés (au plus "
                    f"{ecrire_nombre(regles.part_maximale_levee * _POUR_CENT)} % de ses habitants sous les armes)")
        par_cellule[cid] = par_cellule.get(cid, 0) + hommes
    for cid, hommes in sorted(par_cellule.items()):
        deja = sum(h for c, _r, h in en_attente if c == cid)
        paysans = _paysans(monde.cells[cid]) - deja
        if hommes > paysans:
            return (f"pas assez de paysans : {ecrire_nombre(hommes)} hommes demandés sur cette terre, "
                    f"{ecrire_nombre(paysans)} paysans")
    deja = hommes_de_la_maison_sous_les_armes(monde, maison, en_attente)
    demandes = sum(hommes for _cid, _rang, hommes in lieux)
    maximum = hommes_du_pays_maximum(monde, maison, regles)
    if deja + demandes > maximum:
        ouverture = (f"votre pays peut encore lever {ecrire_nombre(max(0, maximum - deja))} hommes" if deja
                     else f"votre pays peut tenir {ecrire_nombre(maximum)} hommes sous les armes")
        return f"trop d'hommes : {ouverture}, {ecrire_nombre(demandes)} hommes demandés"
    return None


def verifier_marche(monde, maison, identifiant, cell_id, rang) -> str | None:
    armee, refus = _armee(monde, maison, identifiant)
    if refus is not None:
        return refus
    if (isinstance(cell_id, bool) or not isinstance(cell_id, int) or isinstance(rang, bool)
            or not isinstance(rang, int)):
        return f"lieu invalide : entiers attendus, reçu ({cell_id!r}, {rang!r})"
    cellule = monde.cells.get(cell_id)
    if cellule is None or not 0 <= rang < len(cellule.lieux):
        return "ce lieu n'existe pas sur la carte"
    if (armee.cell_id, armee.rang) == (cell_id, rang):
        return "l'armée est déjà à ce lieu"
    try:
        route = chemin(monde, armee.cell_id, cell_id)
    except ValueError as exc:
        return f"aucun chemin terrestre : {exc}"
    if route is None:
        return "aucun chemin terrestre jusqu'à ce lieu"
    return None


def verifier_siege(monde, maison, identifiant, declarees=()) -> str | None:
    armee, refus = _armee(monde, maison, identifiant)
    if refus is not None:
        return refus
    if armee.destination is not None:
        return "l'armée marche encore : elle assiège une fois arrivée"
    if armee.rang != 0:
        return "ce lieu n'est pas une place : l'armée n'est pas dans un bourg"
    if armee.siege == armee.cell_id:
        return "l'armée assiège déjà cette place"
    maitre = getattr(_bourg(monde.cells[armee.cell_id]), "maitre", None)
    if maitre == maison:
        return "cette place est à vous"
    if not en_guerre(monde, maison, maitre, declarees):
        return "vous n'êtes pas en guerre avec le maître de cette place"
    return None


def verifier_assaut(monde, maison, identifiant) -> str | None:
    armee, refus = _armee(monde, maison, identifiant)
    if refus is not None:
        return refus
    from sim.siege import refus_de_l_assaut
    return refus_de_l_assaut(monde, armee)


def verifier_renvoi(monde, maison, identifiant) -> str | None:
    return _armee(monde, maison, identifiant)[1]


# --- Les gestes appliqués -----------------------------------------------------------

def declarer(monde, maison, cible) -> Guerre | None:
    """Ouvre la guerre contre le pays de `cible`, avec la raison lue à l'application.

    Le dépôt a vérifié la déclaration, mais elle s'applique au tick suivant, après les gestes déposés
    avant elle : si elle ne tient plus (la même guerre vient de s'ouvrir), rien ne s'ouvre, et None."""
    par_id = index_des_maisons(monde)
    refus, raison = lire_declaration(monde, maison, cible, par_id=par_id)
    if refus is not None:
        return None
    # Le numéro d'une guerre finie ne se reprend pas.
    numeros = [g.identifiant for g in monde.guerres]
    numeros += [p["guerre"]["identifiant"] for p in getattr(monde, "paix", ())]
    guerre = Guerre(max(numeros, default=-1) + 1, maison, tete_du_pays(par_id, cible), monde.ticks_ecoules, raison)
    monde.guerres = [*monde.guerres, guerre]
    from sim import diplomatie
    diplomatie.la_guerre_est_declaree(monde, guerre, par_id)
    return guerre


def _changer_paysans(cellule, ecart):
    """Ajoute (ou retire) des paysans ; sans métiers calculés, seule la population bouge."""
    metiers = lire_habitants_par_metier(cellule)
    if metiers == -1:
        cellule.population = cellule.population + ecart
        return
    paysans = metiers.get(_constantes.METIER_PAYSANS, 0) + ecart
    if paysans:
        metiers[_constantes.METIER_PAYSANS] = paysans
    else:
        metiers.pop(_constantes.METIER_PAYSANS, None)
    ecrire_habitants_par_metier(cellule, metiers)


def lever(monde, maison, lieux, vivres_kg) -> Armee | None:
    """Retire les hommes de leurs lieux et des paysans, les vivres du grenier ; l'armée naît au bourg de la capitale.

    Le dépôt a vérifié les comptes ; chaque lieu ne donne jamais plus que ses habitants et sa cellule
    que ses paysans, et l'armée ne compte que ce qui a été pris.
    """
    fiche = _maison(monde, maison)
    pris = []
    for cid, rang, hommes in lieux:
        cellule = monde.cells[cid]
        lieu = cellule.lieux[rang]
        n = min(hommes, lieu.population, _paysans(cellule))
        if n <= 0:
            continue
        lieu.population -= n
        _changer_paysans(cellule, -n)
        _compter_les_leves(monde, cid, rang, n)
        pris.append((cid, rang, n))
    if not pris:
        return None
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    panier = monde.greniers[maison]
    vivres = min(vivres_kg, max(0.0, panier.get(nourriture, 0.0)))
    if vivres > 0:
        panier[nourriture] = panier.get(nourriture, 0.0) - vivres
    armee = Armee(monde.armees_levees, maison, fiche.cell_id, 0, tuple(pris), float(vivres), monde.ticks_ecoules)
    monde.armees_levees += 1
    monde.armees = [*monde.armees, armee]
    return armee


def _remplacer(monde, armee):
    monde.armees = [armee if a.identifiant == armee.identifiant else a for a in monde.armees]


def marcher(monde, identifiant, cell_id, rang):
    armee = next(a for a in monde.armees if a.identifiant == identifiant)
    _remplacer(monde, replace(armee, destination=(cell_id, rang), route=chemin(monde, armee.cell_id, cell_id),
                              avance_km=0.0, siege=None))


def assieger(monde, identifiant, regles=None):
    """Pose le siège ; le premier assiégeant d'une place ouvre son compte et une part du bourg fuit."""
    armee = next(a for a in monde.armees if a.identifiant == identifiant)
    cid = armee.cell_id
    _remplacer(monde, replace(armee, siege=cid))
    # Les sièges levés plus tôt dans le jour se ferment, leurs fuyards rentrés, avant que la fuite cherche ses refuges.
    _clore_les_sieges_leves(monde, regles)
    if cid in monde.sieges:
        return
    bourg = _bourg(monde.cells[cid])
    monde.sieges[cid] = Siege(cid, armee.maison, bourg.maitre, monde.ticks_ecoules, bourg.population)
    regles = charger_regles() if regles is None else regles
    _fuir(monde, cid, regles.fuite_a_l_arrivee)


def renvoyer(monde, identifiant):
    """Les vivants rentrent dans leurs lieux d'origine, comme paysans ; les vivres restants au grenier."""
    _dissoudre(monde, next(a for a in monde.armees if a.identifiant == identifiant))


def _rendre_au_lieu(monde, cid, rang, hommes):
    """Des hommes sous les armes redeviennent les habitants du lieu d'où ils venaient."""
    cellule = monde.cells[cid]
    cellule.lieux[rang].population += hommes
    _changer_paysans(cellule, hommes)
    _compter_les_leves(monde, cid, rang, -hommes)


def deserter(monde, armee, hommes) -> None:
    """`hommes` de l'armée rentrent chez eux, chaque lieu à sa part ; une armée que tous quittent se dissout."""
    from sim.lieux import partager
    restent = []
    for (cid, rang, leves), partent in zip(armee.effectifs, partager(hommes, [h for _c, _r, h in armee.effectifs])):
        if partent:
            _rendre_au_lieu(monde, cid, rang, int(partent))
        if leves > partent:
            restent.append((cid, rang, leves - int(partent)))
    armee = replace(armee, effectifs=tuple(restent))
    if restent:
        _remplacer(monde, armee)
    else:
        _dissoudre(monde, armee)


def _dissoudre(monde, armee):
    """Rend les hommes de l'armée à leurs lieux et ses vivres au grenier, puis la retire."""
    identifiant = armee.identifiant
    for cid, rang, hommes in armee.effectifs:
        _rendre_au_lieu(monde, cid, rang, hommes)
    if armee.vivres_kg > 0:
        nourriture = _constantes.MARCHANDISE_NOURRITURE
        panier = monde.greniers[armee.maison]
        panier[nourriture] = panier.get(nourriture, 0.0) + armee.vivres_kg
    monde.armees = [a for a in monde.armees if a.identifiant != identifiant]
    famille = _famille.famille_de(monde)
    if famille is not None:
        _famille.quitter_l_armee(famille, armee=identifiant)


# --- La place assiégée : la dette bornée, la fuite et le compte -----------------------

def places_assiegees(monde) -> set:
    """Les cellules dont une armée assiège le bourg : ni grain ni personne n'y entre."""
    return {a.siege for a in getattr(monde, "armees", ()) if a.siege is not None}


def _rendre_les_fuyards(monde, siege, regles=None):
    """Le siège fini, la part `retour_des_fuyards` de ses fuyards rentre au bourg, refuge par refuge, au plus les
    habitants qui restent dans ce lieu ; un refuge dont la cellule est assiégée garde les siens. Aucun kilo ne bouge."""
    if not siege.refuges:
        return
    from sim import engine
    regles = charger_regles() if regles is None else regles
    tenues = places_assiegees(monde)
    bourg = _bourg(monde.cells[siege.cell_id])
    partis, ailleurs = {}, {}
    for cid, rang, personnes in siege.refuges:
        if cid in tenues:
            continue
        lieu = monde.cells[cid].lieux[rang]
        rentrants = min(math.floor(regles.retour_des_fuyards * personnes), lieu.population)
        if not rentrants:
            continue
        lieu.population -= rentrants
        partis[cid, rang] = rentrants
        if cid != siege.cell_id:
            ailleurs[cid] = rentrants
    if not partis:
        return
    rentres = sum(partis.values())
    bourg.population += rentres
    # Les métiers ne bougent qu'avec ceux qui changent de cellule.
    for voisine, personnes in ailleurs.items():
        engine._retirer_par_les_foyers(monde.cells[voisine], personnes)
    if ailleurs:
        engine._ajouter_par_les_foyers(monde.cells[siege.cell_id], sum(ailleurs.values()))
    _flux.noter_personnes(monde, partis, {(siege.cell_id, bourg.rang): rentres})


def _clore_les_sieges_leves(monde, regles=None):
    """Le compte d'une place qu'aucune armée n'assiège plus s'efface, et ses fuyards rentrent, place par place."""
    if getattr(monde, "sieges", None):
        tenues = places_assiegees(monde)
        leves = [siege for cid, siege in sorted(monde.sieges.items()) if cid not in tenues]
        monde.sieges = {cid: siege for cid, siege in monde.sieges.items() if cid in tenues}
        for siege in leves:
            _rendre_les_fuyards(monde, siege, regles)


def _compter_les_leves(monde, cell_id, rang, hommes):
    """Les hommes qui quittent le bourg d'une place assiégée (négatifs : qui y rentrent) entrent à son compte."""
    siege = getattr(monde, "sieges", {}).get(cell_id)
    if siege is not None and rang == 0:
        monde.sieges[cell_id] = replace(siege, leves=siege.leves + hommes)


def compter_les_vies(monde, cell_id, morts, naissances) -> None:
    """Les morts et les naissances du jour au bourg assiégé, à son compte."""
    siege = monde.sieges.get(cell_id)
    if siege is not None:
        monde.sieges[cell_id] = replace(siege, morts=siege.morts + morts, naissances=siege.naissances + naissances)


def borner_la_dette(cellule, dette_avant, regles) -> None:
    """Après le repas, la dette du bourg assiégé ne monte pas au-delà du plafond ; plus haute avant le repas,
    elle ne s'efface pas."""
    bourg = _bourg(cellule)
    ration = _constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK / _constantes.TICK_DURATION_DAYS
    plafond = regles.dette_maximale_rations * ration * bourg.population
    bourg.dette_alimentaire_kg = min(bourg.dette_alimentaire_kg, max(plafond, dette_avant))
    cellule.food_deficit_kg = sum(lieu.dette_alimentaire_kg for lieu in cellule.lieux)


def _refuges(monde, cell_id) -> list:
    """Où fuir depuis la place : les autres lieux de sa cellule et les bourgs des voisines terrestres que
    personne n'assiège, `((cell_id, rang), lieu)` triés."""
    from sim.engine import _topologie
    fermees = places_assiegees(monde)
    refuges = [((cell_id, lieu.rang), lieu) for lieu in monde.cells[cell_id].lieux if lieu.rang != 0]
    for voisine in set(_topologie(monde)["voisines"].get(cell_id, ())) - fermees:
        bourg = _bourg(monde.cells[voisine])
        if bourg is not None:
            refuges.append(((voisine, bourg.rang), bourg))
    return sorted(refuges, key=lambda refuge: refuge[0])


def _fuir(monde, cell_id, part):
    """Cette part des habitants du bourg assiégé fuit vers les refuges, à proportion de leur nourriture ; la
    fraction d'habitant attend au compte. Sans nourriture nulle part, personne ne fuit. Aucun kilo ne bouge."""
    from sim import engine
    from sim.lieux import partager
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    siege = monde.sieges[cell_id]
    bourg = _bourg(monde.cells[cell_id])
    brut = bourg.population * part + siege.reste_fuite
    reste = brut - int(brut)
    partants = min(int(brut), bourg.population)
    refuges = [(cle, lieu) for cle, lieu in _refuges(monde, cell_id) if lire_stock_marchandise(lieu, nourriture) > 0]
    if not partants or not refuges:
        monde.sieges[cell_id] = replace(siege, reste_fuite=reste)
        return
    cumul = {(cid, rang): personnes for cid, rang, personnes in siege.refuges}
    arrives, ailleurs = {}, {}
    parts = partager(partants, [lire_stock_marchandise(lieu, nourriture) for _cle, lieu in refuges])
    for (cle, lieu), personnes in zip(refuges, parts):
        if not personnes:
            continue
        lieu.population += personnes
        arrives[cle] = personnes
        cumul[cle] = cumul.get(cle, 0) + personnes
        if cle[0] != cell_id:
            ailleurs[cle[0]] = personnes
    bourg.population -= partants
    # Les métiers ne bougent qu'avec ceux qui changent de cellule.
    for voisine, personnes in ailleurs.items():
        engine._ajouter_par_les_foyers(monde.cells[voisine], personnes)
    if ailleurs:
        engine._retirer_par_les_foyers(monde.cells[cell_id], sum(ailleurs.values()))
    _flux.noter_personnes(monde, {(cell_id, bourg.rang): partants}, arrives)
    monde.sieges[cell_id] = replace(siege, reste_fuite=reste,
                                    refuges=tuple((cid, rang, n) for (cid, rang), n in sorted(cumul.items())))


def fuir_la_faim(monde, regles) -> None:
    """Le jour de fuite des bourgs assiégés qui ont faim, place par place."""
    for cell_id in sorted(monde.sieges):
        if _bourg(monde.cells[cell_id]).duree_faim_ticks > 0:
            _fuir(monde, cell_id, regles.fuite_par_jour_de_faim)


def _siege_servi(monde, siege) -> dict:
    """Le document d'un siège et les habitants qui restent au bourg."""
    return siege.en_document() | {"restent": _bourg(monde.cells[siege.cell_id]).population}


# --- Le maillon de la guerre ----------------------------------------------------------


def _places_de_la_cellule(monde, cell_id):
    """Les places des lieux, ancrées au chargement : une conquête ne déplace pas un bourg."""
    from sim.routes_interieures import _places_de
    places = _places_de(monde, cell_id)
    if places is None:
        raise GuerreInvalide(f"cellule {cell_id} : ancres des bourgs absentes, aucune distance n'est devinée")
    return places


def _troncon_km(monde, armee):
    """La longueur du prochain tronçon : vers le bourg, la cellule suivante, ou le lieu visé dans la cellule."""
    from sim.places import distance_km
    if armee.route:
        if armee.rang != 0:
            places = _places_de_la_cellule(monde, armee.cell_id)
            return distance_km(places[armee.rang], places[0]), (armee.cell_id, 0, armee.route)
        suivante = armee.route[0]
        return longueur_de_marche(monde, armee.cell_id, suivante), (suivante, 0, armee.route[1:])
    places = _places_de_la_cellule(monde, armee.cell_id)
    rang = armee.destination[1]
    return distance_km(places[armee.rang], places[rang]), (armee.cell_id, rang, ())


def reste_a_marcher_km(monde, armee) -> float:
    """Les kilomètres freinés d'une armée en marche jusqu'à sa destination : les tronçons que le maillon lui fera
    faire, moins le chemin déjà fait sur le premier."""
    reste, etape = -armee.avance_km, armee
    while etape.route or (etape.cell_id, etape.rang) != tuple(armee.destination):
        longueur, (cid, rang, route) = _troncon_km(monde, etape)
        reste += longueur
        etape = replace(etape, cell_id=cid, rang=rang, route=route)
    return reste


def _jours_de_route(km, regles) -> int:
    """Les jours que prennent ces kilomètres freinés : au moins un."""
    return max(1, math.ceil(km / regles.vitesse_marche_km_par_jour))


def _marcher_un_jour(monde, armee, regles, ennemies=(), arrivees=None):
    """Avance de `vitesse_marche_km_par_jour`, tronçon par tronçon ; arrivée, la destination s'efface.

    Nul ne passe à travers une armée ennemie (`ennemies`) : arrivée à un lieu où l'une se tient, ou là où
    elle en croise une sur une arête (`rencontres.arret_sur_l_arete`), l'armée s'arrête pour ce jour et garde
    sa destination. `arrivees` reçoit, pour une armée arrivée à un lieu, la cellule d'où elle vient.
    """
    if ennemies:
        from sim.rencontres import arret_sur_l_arete
    budget = regles.vitesse_marche_km_par_jour
    while armee.destination is not None and budget > 0:
        if (armee.cell_id, armee.rang) == tuple(armee.destination) and not armee.route:
            break
        longueur, (cid, rang, route) = _troncon_km(monde, armee)
        reste = longueur - armee.avance_km
        arret = arret_sur_l_arete(armee, cid, longueur, ennemies, arrivees) if ennemies else None
        if arret is not None and arret - armee.avance_km <= budget:
            armee = replace(armee, avance_km=arret)
            break
        if budget < reste:
            armee = replace(armee, avance_km=armee.avance_km + budget)
            budget = 0
        else:
            budget -= reste
            if arrivees is not None:
                arrivees[armee.identifiant] = armee.cell_id
            armee = replace(armee, cell_id=cid, rang=rang, route=route, avance_km=0.0)
            if any((e.cell_id, e.rang) == (cid, rang) and not e.avance_km for e in ennemies):
                break
    if armee.destination is not None and (armee.cell_id, armee.rang) == tuple(armee.destination) and not armee.route:
        armee = replace(armee, destination=None, avance_km=0.0)
    return armee


def _lieu_de_fourrage(monde, armee):
    """Le lieu où l'armée prend ce qui manque : le sien, ou, devant une place, le plus garni des autres lieux."""
    cellule = monde.cells[armee.cell_id]
    if armee.siege != armee.cell_id:
        return cellule.lieux[armee.rang]
    autres = [l for l in cellule.lieux if l.rang != 0]
    if not autres:
        return None
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    return max(autres, key=lambda l: (lire_stock_marchandise(l, nourriture), -l.rang))


def _manger(monde, armee, regles):
    """Ses vivres, puis au plus `part_prise_par_jour` du stock de son lieu ; le reste devient une dette qui tue."""
    from sim.lieux import partager
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    besoin = armee.hommes * regles.ration_kg_par_homme_par_jour * _constantes.TICK_DURATION_DAYS
    mange = min(besoin, armee.vivres_kg)
    vivres, manque = armee.vivres_kg - mange, besoin - mange
    if manque > 0:
        lieu = _lieu_de_fourrage(monde, armee)
        if lieu is not None:
            stock = max(0.0, lire_stock_marchandise(lieu, nourriture))
            pris = min(manque, stock * regles.part_prise_par_jour)
            if pris > 0:
                cellule = monde.cells[armee.cell_id]
                ecrire_stock_marchandise(lieu, nourriture, stock - pris)
                ecrire_stock_marchandise(cellule, nourriture, lire_stock_marchandise(cellule, nourriture) - pris)
                mange += pris
                manque -= pris
    dette = armee.dette_kg + manque
    if manque <= 0 and dette > 0:
        # Rassasiée, l'armée rembourse sa dette sur ses vivres, jamais plus qu'ils ne portent.
        rembourse = min(dette, vivres)
        vivres -= rembourse
        mange += rembourse
        dette -= rembourse
    monde.mange_par_les_armees_kg += mange
    armee = replace(armee, vivres_kg=vivres, dette_kg=dette)
    if dette <= 0 or not armee.hommes:
        return armee
    taux = min(dette / armee.hommes * _constantes.HUNGER_DEATH_SCALE, _constantes.MAX_DEATH_RATE_PER_TICK)
    brut = armee.hommes * taux + armee.reste_mortalite
    morts = min(int(brut), armee.hommes)
    armee = replace(armee, reste_mortalite=brut - int(brut))
    if not morts:
        return armee
    parts = partager(morts, [h for _c, _r, h in armee.effectifs])
    effectifs = tuple((c, r, h - int(p)) for (c, r, h), p in zip(armee.effectifs, parts) if h - int(p) > 0)
    monde.morts_des_armees += morts
    return replace(armee, effectifs=effectifs)


def _siege_tient(monde, armee):
    """Le siège tient tant que l'armée est au bourg assiégé, en guerre avec son maître."""
    if armee.siege is None:
        return False
    maitre = getattr(_bourg(monde.cells[armee.siege]), "maitre", None)
    return ((armee.cell_id, armee.rang) == (armee.siege, 0) and maitre != armee.maison
            and en_guerre(monde, armee.maison, maitre))


def jours_de_faim_avant_la_chute(monde, cell_id, regles) -> int:
    """Les jours de faim que la place endure avant de tomber : ceux des données, plus ce que ses murs y ajoutent."""
    return math.ceil(regles.jours_de_faim_avant_la_chute * _modificateurs.facteur(monde, GRANDEUR_SIEGE, cell_id, 0))


def transmettre(monde, cell_id, ancien, maison, rangs=None) -> list:
    """Les lieux de la cellule que tenait `ancien` (tous, ou ceux de ces `rangs`) passent à `maison`, avec leurs routes ;
    ses bâtiments de province et la ville, avec ses consignes, ne suivent que s'il n'y garde rien ou que le bourg change
    de main. Rend leurs rangs."""
    from sim.convois import changer_de_maitre
    cellule = monde.cells[cell_id]
    siens = [lieu.rang for lieu in sorted(cellule.lieux, key=lambda l: l.rang) if lieu.maitre == ancien]
    rangs = siens if rangs is None else [rang for rang in siens if rang in rangs]
    avec_le_bourg = 0 in rangs
    for rang in rangs:
        ecrire_maitre(cellule.lieux[rang], maison)
    changer_de_maitre(monde, cell_id, rangs, maison)
    # Les bâtiments et chantiers de province suivent le bourg, même payés par un autre ; sinon, ceux de l'ancien maître
    # passent au nouveau quand il ne garde rien.
    if avec_le_bourg or rangs == siens:
        monde.batiments_de_province = [replace(b, maison=maison)
                                       if b.cell_id == cell_id and (avec_le_bourg or b.maison == ancien) else b
                                       for b in monde.batiments_de_province]
    if avec_le_bourg:
        from sim.cite import changer_de_maitre as remettre_la_cite
        from sim.consignes import oublier
        remettre_la_cite(monde, cell_id, ancien, maison)
        oublier(monde, cell_id)
    return rangs


def tomber(monde, armee, regles=None):
    """La place tombe : les lieux de la cellule que tenait le maître du bourg passent à l'assiégeant, avec son butin ;
    son compte fermé entre dans la prise, puis ses fuyards rentrent."""
    cid = armee.siege
    defenseur = _bourg(monde.cells[cid]).maitre
    siegeait = any(m.id == defenseur and m.cell_id == cid for m in monde.maisons)
    rangs = transmettre(monde, cid, defenseur, armee.maison)
    _monnaie.prendre_le_butin(monde, cid, defenseur, armee.maison, siegeait)
    siege = getattr(monde, "sieges", {}).pop(cid, None)
    monde.prises = [*monde.prises, {"tick": monde.ticks_ecoules, "cell_id": cid, "de": defenseur,
                                    "a": armee.maison, "armee": armee.identifiant, "rangs": rangs,
                                    "siege": None if siege is None else _siege_servi(monde, siege)}]
    monde.armees = [replace(a, siege=None) if a.siege == cid else a for a in monde.armees]
    if siege is not None:
        _rendre_les_fuyards(monde, siege, regles)
    from sim import diplomatie
    diplomatie.la_place_est_prise(monde, cid, defenseur, armee.maison)


def avancer(monde, regles=None) -> None:
    """Un jour de guerre, armée par armée, par identifiant : la chute, la marche, la ration et les morts ; puis
    les rencontres des armées ennemies (`sim.rencontres.chercher`), les assauts ordonnés et une journée de travail
    devant les places assiégées (`sim.siege.travailler`).

    Une place assiégée qui a faim depuis `jours_de_faim_avant_la_chute` jours (murs compris), ou dont
    le bourg est vide, tombe. Le compte d'un siège levé s'efface ; sans armée, rien d'autre n'est lu ni écrit.
    """
    if not getattr(monde, "armees", None):
        _clore_les_sieges_leves(monde, regles)
        return
    assauts = getattr(monde, "assauts_ordonnes", None)
    if assauts:
        monde.assauts_ordonnes = []
    regles = charger_regles() if regles is None else regles
    # Seule une seconde armée peut en arrêter une ou la combattre.
    par_id = None
    if len(monde.armees) > 1 and monde.carte:
        from sim import rencontres
        par_id = index_des_maisons(monde)
    arrivees, marcheuses = {}, set()
    for identifiant in sorted(a.identifiant for a in monde.armees):
        armee = next((a for a in monde.armees if a.identifiant == identifiant), None)
        if armee is None:
            continue
        if armee.siege is not None and not _siege_tient(monde, armee):
            armee = replace(armee, siege=None)
            _remplacer(monde, armee)
        if armee.siege is not None:
            bourg = _bourg(monde.cells[armee.siege])
            if bourg.population == 0 or bourg.duree_faim_ticks >= jours_de_faim_avant_la_chute(monde, armee.siege, regles):
                tomber(monde, armee, regles)
                armee = next(a for a in monde.armees if a.identifiant == identifiant)
        ennemies = ()
        if par_id is not None and armee.destination is not None:
            ennemies = rencontres.ennemies(monde, armee, par_id)
        avant = (armee.cell_id, armee.rang, armee.avance_km)
        armee = _marcher_un_jour(monde, armee, regles, ennemies, arrivees)
        if (armee.cell_id, armee.rang, armee.avance_km) != avant:
            marcheuses.add(identifiant)
        armee = _manger(monde, armee, regles)
        _remplacer(monde, armee)
        if not armee.hommes:
            _dissoudre(monde, armee)
    if par_id is not None and len(monde.armees) > 1:
        rencontres.chercher(monde, regles, par_id, arrivees, marcheuses)
    _clore_les_sieges_leves(monde, regles)
    if getattr(monde, "sieges", None):
        from sim import siege
        if assauts:
            from sim import rencontres
            rencontres.donner_les_assauts(monde, regles, assauts)
        siege.travailler(monde)


def prendre_la_recolte(monde, recoltes) -> None:
    """Devant une place, la récolte du jour de son bourg va aux vivres de l'assiégeant, avant le prélèvement."""
    if not getattr(monde, "armees", None):
        return
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    servies = set()
    for armee in sorted(monde.armees, key=lambda a: a.identifiant):
        cid = armee.siege
        if cid is None or cid in servies or not recoltes.get(cid):
            continue
        servies.add(cid)
        kg = recoltes[cid][0]
        if kg <= 0:
            continue
        cellule = monde.cells[cid]
        bourg = _bourg(cellule)
        ecrire_stock_marchandise(bourg, nourriture, lire_stock_marchandise(bourg, nourriture) - kg)
        ecrire_stock_marchandise(cellule, nourriture, lire_stock_marchandise(cellule, nourriture) - kg)
        recoltes[cid] = [0.0, *recoltes[cid][1:]]
        _remplacer(monde, replace(armee, vivres_kg=armee.vivres_kg + kg))


def retenir_les_secours(monde, charges) -> dict:
    """Les secours du jour, moins ceux qui arrivent au bourg d'une place assiégée : ils attendent le lendemain."""
    fermees = places_assiegees(monde)
    if not fermees:
        return charges
    livres = {}
    for (cid, rang), kg in charges.items():
        if rang == 0 and cid in fermees:
            demain = monde.secours.setdefault(monde.ticks_ecoules + 1, {})
            demain[cid, rang] = demain.get((cid, rang), 0.0) + kg
        else:
            livres[cid, rang] = kg
    return livres


def document_de_la_guerre(monde) -> dict:
    """Les guerres, les trêves qui courent, les armées, les prises et les sièges du monde, les propositions de
    paix, les guerres finies (`paix`), les hommages et les batailles (`rencontres.resume`), pour le service et la
    photographie, sans arrondi. Chaque siège porte en plus `restent`, les habitants de son bourg.

    Chaque armée porte son lieu (`cell_id`, `rang`), ses effectifs par lieu d'origine
    `[[cell_id, rang, hommes]]`, son effectif total, ses vivres, sa route en cellules, sa
    destination et la cellule dont elle assiège le bourg, ou None.
    """
    from sim.rencontres import resume
    return {
        "tick": monde.ticks_ecoules,
        "date": _constantes.date_de_tick(monde.ticks_ecoules),
        "batailles": [resume(e) for e in getattr(monde, "batailles", ())],
        "guerres": [g.en_document() for g in getattr(monde, "guerres", ())],
        "treves": [t.en_document() for t in getattr(monde, "treves", ()) if t.fin > monde.ticks_ecoules],
        "armees": [a.en_document() for a in sorted(getattr(monde, "armees", ()), key=lambda a: a.identifiant)],
        "prises": [dict(p, rangs=list(p["rangs"])) for p in getattr(monde, "prises", ())],
        "morts_des_armees": getattr(monde, "morts_des_armees", 0),
        "sieges": [_siege_servi(monde, s) for _cid, s in sorted(getattr(monde, "sieges", {}).items())],
        "propositions": [p.en_document() for p in
                         sorted(getattr(monde, "propositions", ()), key=lambda p: p.identifiant)],
        # Une entrée de `World.paix` ou de `World.hommages` ne se réécrit jamais : la liste seule est copiée.
        "paix": list(getattr(monde, "paix", ())),
        "hommages": list(getattr(monde, "hommages", ())),
    }


def _etapes(armee, places) -> list:
    """Les places que l'armée doit encore atteindre, dans l'ordre des tronçons de `_troncon_km` : avec une route,
    son bourg si elle part d'un autre lieu, le bourg de chaque cellule de la route, puis le lieu visé s'il n'est pas
    un bourg ; sans route, le lieu visé dans sa cellule. La première est la fin du tronçon en cours."""
    if armee.destination is None:
        return []
    cid, rang = armee.destination
    if not armee.route:
        return [places[cid][rang]] if (armee.cell_id, armee.rang) != (cid, rang) else []
    etapes = _bourgs_de_la_route(armee, armee.route, places)
    if rang != 0:
        etapes.append(places[cid][rang])
    return etapes


def _bourgs_de_la_route(armee, route, places) -> list:
    """Les places des bourgs que l'armée atteint par `route`, le sien d'abord si elle part d'un autre lieu."""
    return ([places[armee.cell_id][0]] if armee.rang != 0 else []) + [places[c][0] for c in route]


def document_servi_de_la_guerre(monde, places) -> dict:
    """`document_de_la_guerre`, où chaque armée porte en plus sa place (`point`) et celles de sa route (`etapes`),
    chaque bataille la place de son lieu (`point`), chaque guerre sa dernière avancée (`derniere_avancee`) et le jour où elle s'épuiserait (`s_epuise_le`),
    et chaque siège sa garnison, son mur et ses travaux (`sim.siege.document_du_siege`).

    `point` est la place de son lieu, avancée sur le tronçon en cours de la part qu'elle en a faite
    (`avance_km` sur la longueur de `_troncon_km`) : la carte la dessine où elle marche, sans rien recalculer.
    Le service seul les sert ; `places` vient de `places_du_monde`. La photographie garde `document_de_la_guerre`.
    """
    from sim.paix import avancees_des_guerres
    document = document_de_la_guerre(monde)
    avancees = avancees_des_guerres(monde)
    for servie in document["guerres"]:
        servie.update(avancees[servie["identifiant"]])
    for servie in document["batailles"]:
        servie["point"] = places[servie["cell_id"]][servie["rang"]].en_document()
    if document["sieges"]:
        from sim.siege import document_du_siege
        for servie in document["sieges"]:
            servie.update(document_du_siege(monde, monde.sieges[servie["cell_id"]]))
    par_id = {a.identifiant: a for a in getattr(monde, "armees", ())}
    for servie in document["armees"]:
        armee = par_id[servie["identifiant"]]
        etapes = _etapes(armee, places)
        point = places[armee.cell_id][armee.rang].en_document()
        if etapes and armee.avance_km > 0:
            longueur = _troncon_km(monde, armee)[0]
            part = min(1.0, armee.avance_km / longueur) if longueur > 0 else 0.0
            vers = etapes[0].en_document()
            point = {cle: point[cle] + (vers[cle] - point[cle]) * part for cle in point}
        servie["point"] = point
        servie["etapes"] = [p.en_document() for p in etapes]
    return document


def km_de_marche(monde, armee, route) -> float:
    """Les kilomètres freinés de la marche par `route` vers un bourg, comme le maillon les fait : de son lieu
    au bourg de sa cellule, puis d'arête en arête (`longueur_de_marche`)."""
    from sim.places import distance_km
    km = 0.0
    if armee.rang != 0:
        places = _places_de_la_cellule(monde, armee.cell_id)
        km += distance_km(places[armee.rang], places[0])
    depart = armee.cell_id
    for cid in route:
        km += longueur_de_marche(monde, depart, cid)
        depart = cid
    return km


def devis_des_ordres(monde, maison, cell_id=None, regles=None) -> dict:
    """Ce que coûtent les ordres de guerre de `maison` aujourd'hui, et pourquoi chacun serait refusé.

    Chaque refus est celui que le dépôt rendrait au même instant, par les mêmes fonctions et les mêmes
    intentions déjà déposées ; le dépôt garde ses propres vérifications. `cell_id` : la terre visée par la
    déclaration (son bourg) et par la marche de chaque armée, ou None. Rien n'est écrit au monde.
    La déclaration visée porte le pays qu'elle attaquerait (`defenseur`) et, quand elle passe, sa raison.
    `levee.hommes_max_du_pays` est ce que le pays peut encore lever ; les `hommes_max` des lieux s'y
    tiennent ensemble, servis dans l'ordre.
    """
    from sim import batiments as _batiments, intentions as _intentions
    from sim.famille_pages import a_la_tete
    from sim.gestes_de_la_famille import refus_de_mener
    from sim.siege import avis as avis_d_assaut
    regles = charger_regles() if regles is None else regles
    fiche = _maison(monde, maison)
    if fiche is None:
        raise GuerreInvalide(f"maison inconnue : {maison!r}")
    en_attente = _intentions.levees_en_attente(monde)
    declarees = _intentions.declarations_en_attente(monde)
    lieux, paysans = [], 0
    reste = max(0, hommes_du_pays_maximum(monde, maison, regles)
                - hommes_de_la_maison_sous_les_armes(monde, maison, en_attente))
    if fiche.cell_id is not None and fiche.cell_id in monde.cells:
        capitale = monde.cells[fiche.cell_id]
        paysans = max(0, _paysans(capitale) - sum(h for c, _r, h in en_attente if c == fiche.cell_id))
        offerts = reste
        for lieu in sorted(capitale.lieux, key=lambda l: l.rang):
            if lieu.maitre != maison:
                continue
            hommes = min(paysans, offerts, levee_maximale(monde, fiche.cell_id, lieu.rang, regles, en_attente))
            offerts -= hommes
            lieux.append({"cell_id": fiche.cell_id, "rang": lieu.rang, "hommes_max": hommes})
    levee = {"refus": raison_levee_fermee(monde, maison, regles), "lieux": lieux, "paysans": paysans,
             "hommes_max_du_pays": reste,
             "grain_libre_kg": _intentions.grain_libre_de(monde, maison),
             "ration_kg_par_homme_par_jour": regles.ration_kg_par_homme_par_jour,
             # Le bâtiment qui ouvre la levée, dans la capitale : son prix et le refus de son dépôt aujourd'hui.
             "batiment": None if fiche.cell_id is None or fiche.cell_id not in monde.cells
             else _batiments.devis(monde, maison, fiche.cell_id, regles.batiment_de_levee)}
    cible = None
    if cell_id is not None:
        maitre = getattr(_bourg(monde.cells[cell_id]), "maitre", None)
        par_id = index_des_maisons(monde)
        refus, raison = (("personne ne tient le bourg de cette terre", None) if maitre is None
                         else lire_declaration(monde, maison, maitre, declarees, par_id))
        cible = {"cell_id": cell_id, "maitre": maitre, "declaration": {"refus": refus},
                 "defenseur": None if maitre is None else tete_du_pays(par_id, maitre),
                 "raison": None if raison is None else raison.en_document()}
    armees, famille = [], _famille.famille_de(monde)
    siennes = sorted((a for a in monde.armees if a.maison == maison), key=lambda a: a.identifiant)
    # Ce que le chef donne et risque est le même à la tête de chacune.
    dite = {mene: a_la_tete(monde, maison, mene) if siennes and _famille.chef_de(monde, maison) is not None else None for mene in (True, False)}
    for armee in siennes:
        meneur = None if famille is None else famille.personnes.get(famille.meneurs.get(armee.identifiant))
        marche = None
        if cell_id is not None:
            refus = verifier_marche(monde, maison, armee.identifiant, cell_id, 0)
            route = [] if refus is not None else list(chemin(monde, armee.cell_id, cell_id))
            km = 0.0 if refus is not None else km_de_marche(monde, armee, route)
            places = {c: _places_de_la_cellule(monde, c) for c in ((armee.cell_id, *route) if route else ())}
            marche = {"refus": refus, "route": route, "km": km,
                      "etapes": [p.en_document() for p in _bourgs_de_la_route(armee, route, places)] if route else [],
                      "jours": 0 if refus is not None else _jours_de_route(km, regles)}
        # Ce qui reste à une armée en marche : elle arrive ce jour-là si aucune ennemie ne l'arrête.
        reste = None if armee.destination is None else reste_a_marcher_km(monde, armee)
        armees.append({
            "identifiant": armee.identifiant, "cell_id": armee.cell_id, "rang": armee.rang, "hommes": armee.hommes,
            "vivres_kg": armee.vivres_kg, "siege": armee.siege,
            "destination": None if armee.destination is None else list(armee.destination),
            "arrivee": None if reste is None else {"km": reste, "jours": _jours_de_route(reste, regles)},
            "ordre": _intentions.document_de_l_ordre(monde, armee.identifiant),
            "marche": marche,
            "assieger": {"refus": verifier_siege(monde, maison, armee.identifiant, declarees)},
            "assaut": {"refus": verifier_assaut(monde, maison, armee.identifiant), "avis": avis_d_assaut(monde, armee)},
            "renvoyer": {"refus": verifier_renvoi(monde, maison, armee.identifiant),
                         "hommes": armee.hommes, "vivres_kg": armee.vivres_kg},
            "meneur": None if meneur is None else {"personne": meneur.id, "nom": meneur.nom},
            "mener": {"refus": refus_de_mener(monde, maison, armee.identifiant, True), "bulle": dite[True]},
            "rentrer": {"refus": refus_de_mener(monde, maison, armee.identifiant, False), "bulle": dite[False]},
        })
    return {"tick": monde.ticks_ecoules, "date": _constantes.date_de_tick(monde.ticks_ecoules), "maison": maison,
            "levee": levee, "cible": cible, "armees": armees}


# --- Ce que l'IA lit pour faire la guerre ---------------------------------------------

def racine(par_id, maison) -> str | None:
    """La maison au sommet de la suzeraineté de `maison` (elle-même sans suzerain) ; `par_id` : id → fiche."""
    vus = set()
    while maison in par_id and par_id[maison].suzerain is not None and maison not in vus:
        vus.add(maison)
        maison = par_id[maison].suzerain
    return maison


def jours_de_marche(monde, depart, regles, precedents=None) -> dict:
    """cell_id → jours de marche depuis la cellule `depart`, par le plus court chemin terrestre freiné par le relief.

    Au moins un jour hors de sa cellule ; seules les cellules à au plus `ia_jours_de_marche_max` jours.
    `precedents` reçoit les routes (`convois._plus_court`, lues par `route_depuis`).
    """
    from sim.convois import _plus_court
    jours = {}
    for cid, km in _plus_court(monde, depart, precedents, _allure).items():
        n = 0 if cid == depart else max(1, math.ceil(km / regles.vitesse_marche_km_par_jour))
        if n <= regles.ia_jours_de_marche_max:
            jours[cid] = n
    return jours


def route_depuis(precedents, depart, arrivee) -> list:
    """Les cellules de `depart` à `arrivee`, toutes deux comprises : la route que `chemin` ferait prendre."""
    route = [arrivee]
    while route[-1] != depart:
        route.append(precedents[route[-1]])
    return route[::-1]


def place_a_prendre(monde, maison, depart, regles, vise, sauf=None, barree=None) -> tuple | None:
    """`(cell_id, jours, maître)` du bourg le plus proche en jours de marche dont le maître est visé.

    `vise(maître)` dit si ce maître se prend. À égalité de jours, le bourg le moins peuplé, puis la
    plus petite cellule. Les bourgs de la maison et ceux sans maître ne se prennent pas, ni celui de la
    cellule `sauf`, ni celui dont la route est barrée (`barree(route, jours)`).
    """
    retenue, precedents = None, None if barree is None else {}
    for cid, jours in jours_de_marche(monde, depart, regles, precedents).items():
        bourg = _bourg(monde.cells[cid])
        if cid == sauf or bourg is None or bourg.maitre is None or bourg.maitre == maison or not vise(bourg.maitre):
            continue
        cle = (jours, bourg.population, cid)
        # La route ne se lit que pour une place qui passerait devant.
        if (retenue is None or cle < retenue[0]) and not (
                barree is not None and barree(route_depuis(precedents, depart, cid), jours)):
            retenue = (cle, bourg.maitre)
    if retenue is None:
        return None
    (jours, _population, cid), maitre = retenue
    return cid, jours, maitre
