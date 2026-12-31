"""Le siège d'une place, du camp de l'assiégeant au mur relevé : ce qui relie `sim/place.py` au monde.

`guerre.py` pose le siège et affame la place ; `rencontres.py` ouvre l'assaut et le rend au monde ; le combat est celui de
`bataille.py`. Ce module tient le reste :

- la place telle que le monde la tient (`entree_de`) : son mur, ses tours, ses portes, son château, et ce qu'un assaut
  passé y a laissé (`degats_de`) ;
- ce que les hommes de l'assiégeant bâtissent devant (`travailler`) : des échelles, un bélier, puis des machines qui
  battent le mur chaque jour. Leur bois est abattu autour de la place, leurs journées sont celles des hommes ;
- la garnison (`lever_la_garnison`) : des habitants du bourg sous les armes le temps d'un assaut, une armée comme une autre ;
- ce que le capitaine pense d'un assaut (`avis`), que l'écran montre au joueur et que l'IA lit avant de le donner ;
- la réparation : un chantier de `cite.py` dans une ville dessinée, et ailleurs des paysans du bourg payés par le maître
  (`relever_les_murs`).

Un mur abîmé se garde par son point dans le repère de la ville, jamais par son rang : il reste où il est quand le tracé
change, et s'oublie avec le mur. Les chiffres sont dans data/siege.toml (niveau 2).
"""
from dataclasses import dataclass, replace
import functools
import itertools
import math
from pathlib import Path

import sim.constants as _constantes
from sim import cite as _cite
from sim import consignes as _consignes
from sim import guerre as _guerre
from sim import modificateurs as _modificateurs
from sim import ville1400 as _ville1400
from sim.assaut import Moyens, ce_qui_tient, cote_a_assaillir, cote_du_camp, user
from sim.bataille import ARMES, PIETONS, TIREURS, ArmeeEngagee
from sim.bataille import charger_regles as _regles_de_la_bataille
from sim.champ import BatailleInvalide, champ_d_une_place, entier, nombre, table
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField
from sim.place import PAN, PORTE, Entree, dresser, tracer_une_ville
from sim.portes import portes_de_l_enceinte

_CHEMIN = Path(__file__).parents[1] / "data" / "siege.toml"
OUVRAGES = ECHELLE, BELIER, MACHINE = ("echelle", "belier", "machine")
# Un pan ou une porte est le même qu'hier à moins de tant de mètres.
_MEME_ENDROIT_M = 2.0
# Une porte prend le nom du côté où elle regarde : du biais, quand l'autre côté compte pour plus de tant.
_DE_BIAIS = 0.42
# Combien de murs tracés gardent leurs portes d'une lecture à l'autre.
_MURS_GARDES = 64


def _texte(valeur, ou):
    if not isinstance(valeur, str) or not valeur:
        raise BatailleInvalide(f"{ou} : un texte attendu, reçu {valeur!r}")
    return valeur


_AVIS = {"ville_ouverte": nombre, "murs_entiers": nombre, "une_breche": nombre, "deux_breches": nombre, "sans_echelles": nombre,
         "sans_belier": nombre, "chateau_sans_belier": nombre, "porte_entamee": "part", "garnison_ordinaire": entier,
         "rapport_de_l_ia": nombre, "hommes_pour_rester": nombre}
_FORMES = {
    "place": {"habitants_d_une_ville_muree": entier, "habitants_d_une_ville_a_tours": entier, "habitants_au_moins": entier,
              "forteresse_close": entier},
    "garnison": {"part_des_habitants": "part", "part_des_tireurs": "part", "courage": nombre},
    "travaux": {"part_des_hommes": "part", "bras_au_plus": entier, "hommes_par_echelle": entier, "hommes_par_belier": entier,
                "hommes_par_machine": entier, "machines_au_plus": entier, "tirs_par_jour": nombre, "breches_au_plus": entier},
    "assaut": {"repos_jours": entier, "part_du_sac": "part"},
    "reparation": {"nom": _texte, "dit": _texte, "bras": entier, "porte_bois_kg": nombre, "porte_journees": nombre},
}


@dataclass(frozen=True)
class Regles:
    place: dict
    garnison: dict
    travaux: dict
    assaut: dict
    reparation: dict
    ouvrages: dict
    avis: dict


def _section(brute, section, formes) -> dict:
    return {nom: nombre(brute[nom], f"{section}.{nom}", 0, 1) if forme == "part" else forme(brute[nom], f"{section}.{nom}")
            for nom, forme in formes.items()}


def _lire_les_mots(mots) -> tuple:
    """`((à partir de, clé, mot), …)`, du pire au meilleur : le premier vaut dès zéro, et chacun commence où l'autre finit."""
    if not isinstance(mots, list) or not mots:
        raise BatailleInvalide("avis.mots : au moins un mot attendu")
    lus = tuple((nombre(table(m, f"avis.mots[{i}]", ("a_partir_de", "cle", "mot"))["a_partir_de"], f"avis.mots[{i}].a_partir_de", strict=False),
                 _texte(m["cle"], f"avis.mots[{i}].cle"), _texte(m["mot"], f"avis.mots[{i}].mot")) for i, m in enumerate(mots))
    seuils = [seuil for seuil, _cle, _mot in lus]
    if seuils[0] or seuils != sorted(set(seuils)):
        raise BatailleInvalide(f"avis.mots : des seuils croissants depuis 0 attendus, reçu {seuils}")
    return lus


def lire_regles(document) -> Regles:
    """Valide un document déjà lu : ses sections et leurs champs, nommés un à un."""
    table(document, "document du siège", (*_FORMES, "ouvrages", "avis"))
    lues = {section: _section(table(document[section], section, formes), section, formes) for section, formes in _FORMES.items()}
    avis = table(document["avis"], "avis", (*_AVIS, "mots"))
    lues["avis"] = _section(avis, "avis", _AVIS) | {"mots": _lire_les_mots(avis["mots"])}
    ouvrages = table(document["ouvrages"], "ouvrages", OUVRAGES)
    lues["ouvrages"] = {o: {c: nombre(table(ouvrages[o], f"ouvrages.{o}", ("bois_kg", "journees"))[c], f"ouvrages.{o}.{c}")
                            for c in ("bois_kg", "journees")} for o in OUVRAGES}
    return Regles(**lues)


@functools.lru_cache(maxsize=None)
def charger_regles() -> Regles:
    """Les chiffres du siège, lus et vérifiés une fois."""
    return lire_regles(lire_toml(_CHEMIN))


# --- La place telle que le monde la tient ---------------------------------------------

def _nom_de_porte(x, y) -> str:
    """Le nom d'une porte sans nom : le côté de la ville où elle est."""
    ew, ns = "de l'Est" if x > 0 else "de l'Ouest", "du Nord" if y > 0 else "du Sud"
    grand, petit = max(abs(x), abs(y)), min(abs(x), abs(y))
    if petit <= _DE_BIAIS * grand:
        return f"Porte {ew if abs(x) > abs(y) else ns}"
    return f"Porte {ns}-{'Est' if x > 0 else 'Ouest'}"


@functools.lru_cache(maxsize=_MURS_GARDES)
def _portes_du_trace(contour, rues, premiere) -> tuple:
    """Les portes d'un mur tracé : un point par rue qui le passe, celles du plan et celles de la ville de 1400, dont
    `premiere` est l'entrée. Bâtir cette ville est long : la même entrée ne se relit pas."""
    de_1400 = () if premiere is None else _ville1400.base_de_l_entree(*premiere)["rues"]
    portes = portes_de_l_enceinte(contour, (), [*({"largeur_m": None, "points": points} for points in rues), *de_1400])
    return tuple((x, y, _nom_de_porte(x, y), False) for x, y in dict.fromkeys(tuple(p["point"]) for p in portes))


def _mur_trace(monde, cell_id) -> tuple | None:
    """Le mur que le maître de la ville a tracé et achevé : nu, percé d'une porte où passe chaque rue."""
    plan = monde.plans.get(cell_id)
    trace = None if plan is None else plan.enceinte
    if trace is None or trace.en_chantier:
        return None
    contour, rues = tuple(map(tuple, trace.contour)), tuple(tuple(map(tuple, rue.points)) for rue in plan.rues)
    premiere = None if monde.populations_bourg_amorcage is None else _ville1400.entree_de_la_base(monde, cell_id)
    return contour, True, False, _portes_du_trace(contour, rues, premiere)


def _mur_du_site(ville, etape) -> tuple:
    """L'enceinte d'une ville dessinée à cette étape : une tour à chaque angle, une autre à chaque porte."""
    enceinte = ville.site.document["enceintes"][etape]
    return (tuple(tuple(p) for p in enceinte["contour"]), False, True,
            tuple((p["x"], p["y"], p["nom"], True) for p in enceinte["portes"]))


def _mur_ancien(cell_id, habitants, regles) -> tuple:
    """Le tour d'une ville sans site, tel que ses habitants du premier jour l'ont fait."""
    tours = habitants >= regles.place["habitants_d_une_ville_a_tours"]
    contour, portes = tracer_une_ville(cell_id, habitants)
    return contour, True, tours, tuple((x, y, _nom_de_porte(x, y), tours) for x, y in portes)


def entree_de(monde, cell_id) -> Entree:
    """La ville de la cellule comme un assaut la trouverait : le seul endroit qui lise ses murs.

    Le mur que son maître a tracé et achevé passe devant ; puis, dans une ville dessinée, l'étape où en est son
    enceinte ; ailleurs, le vieux mur de toute ville assez peuplée à son premier jour. Sans mur, la limite de ses
    maisons, ouverte de partout.
    """
    regles, ville = charger_regles(), _cite.lire_cite(monde, cell_id)
    habitants = max(regles.place["habitants_au_moins"], (monde.populations_bourg_amorcage or {}).get(cell_id, 0))
    mur = _mur_trace(monde, cell_id)
    muree = mur is not None
    if mur is None and ville is not None:
        etape = ville.etapes[_cite.ENCEINTE]
        muree, mur = etape > 0, _mur_du_site(ville, max(0, etape - 1))
    elif mur is None:
        muree, mur = habitants >= regles.place["habitants_d_une_ville_muree"], _mur_ancien(cell_id, habitants, regles)
    contour, ferme, tours, portes = mur
    forteresse = 0 if ville is None else ville.etapes[_cite.FORTERESSE]
    return Entree(cell_id, None if ville is None else ville.site.document["nom"], ville is not None, habitants, muree, contour,
                  ferme, tours, portes, forteresse if forteresse >= regles.place["forteresse_close"] else 0)


@dataclass(frozen=True)
class Degat(_NoBadSpatialField):
    """Ce qu'un pan de mur ou une porte a souffert : son point dans le repère de la ville, ce qu'il en reste, de 1 à 0,
    et le tick où il a souffert pour la dernière fois."""

    genre: str
    x_m: float
    y_m: float
    reste: float
    tick: int

    def en_document(self) -> dict:
        return {"genre": self.genre, "x_m": self.x_m, "y_m": self.y_m, "reste": self.reste, "tick": self.tick}


def _point(place, genre, rang) -> tuple:
    if genre == PAN:
        return place.pans[rang].milieu
    porte = place.portes[rang]
    return porte.x, porte.y


def _attaches(monde, cell_id, place) -> dict:
    """(genre, rang) → le dégât qui s'y attache : le même genre, au même endroit. Celui d'un mur qui n'est plus s'oublie."""
    attaches = {}
    for degat in getattr(monde, "degats", {}).get(cell_id, ()):
        rangs = range(len(place.pans if degat.genre == PAN else place.portes))
        loin, rang = min(((math.dist(_point(place, degat.genre, r), (degat.x_m, degat.y_m)), r) for r in rangs), default=(math.inf, None))
        if loin <= _MEME_ENDROIT_M:
            attaches[degat.genre, rang] = degat
    return attaches


def degats_de(monde, cell_id, place) -> tuple:
    """`((genre, rang, ce qu'il en reste), …)` des pans et des portes que les assauts passés ont laissés abîmés."""
    return tuple((genre, rang, degat.reste) for (genre, rang), degat in sorted(_attaches(monde, cell_id, place).items()))


def noter_les_degats(monde, cell_id, place, degats):
    """Écrit l'état de la place : `degats` est entier, un pan qui n'y est pas est debout."""
    avant, notes = _attaches(monde, cell_id, place), []
    for genre, rang, reste in degats:
        ancien = avant.get((genre, rang))
        x, y = _point(place, genre, rang)
        notes.append(Degat(genre, x, y, reste, ancien.tick if ancien is not None and ancien.reste <= reste else monde.ticks_ecoules))
    _ecrire(monde, cell_id, notes)


def _ecrire(monde, cell_id, notes):
    restent = {cid: degats for cid, degats in monde.degats.items() if cid != cell_id}
    if notes:
        restent[cell_id] = tuple(sorted(notes, key=lambda d: (d.genre, d.x_m, d.y_m)))
    monde.degats = restent


# --- La garnison ------------------------------------------------------------------------

def garnison(monde, cell_id) -> int:
    """Les habitants du bourg qui prendraient aujourd'hui les armes sur leurs murs."""
    cellule, regles = monde.cells[cell_id], charger_regles()
    bourg = _guerre._bourg(cellule)
    part = min(1.0, regles.garnison["part_des_habitants"] * _modificateurs.facteur(monde, _guerre.GRANDEUR_LEVEE, cell_id, 0))
    return min(math.floor(part * bourg.population), _guerre._paysans(cellule))


def _faim_du_bourg(monde, cell_id) -> float:
    """La faim de ses défenseurs : la dette du bourg, 1 quand elle est au plus haut où un siège la laisse monter."""
    bourg = _guerre._bourg(monde.cells[cell_id])
    ration = _constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK / _constantes.TICK_DURATION_DAYS
    pleine = _guerre.charger_regles().dette_maximale_rations * ration * bourg.population
    return min(1.0, bourg.dette_alimentaire_kg / pleine) if pleine > 0 else 0.0


def armer_la_garnison(monde, cell_id, identifiant, hommes) -> tuple:
    """`(ArmeeEngagee, composition)` de la garnison, comme `rencontres._engager` les rend d'une armée : des piétons et
    des tireurs, tous du bourg, avec la faim et le courage de ses habitants."""
    regles = charger_regles().garnison
    tireurs = math.floor(hommes * regles["part_des_tireurs"])
    par_arme = dict.fromkeys(ARMES, 0) | {ARMES[PIETONS]: hommes - tireurs, ARMES[TIREURS]: tireurs}
    engagee = ArmeeEngagee(identifiant, par_arme, _faim_du_bourg(monde, cell_id), 0.0, regles["courage"])
    return engagee, tuple(((cell_id, 0, par_arme[arme]),) if par_arme[arme] else () for arme in ARMES)


def lever_la_garnison(monde, cell_id):
    """Les habitants prennent les armes : ils quittent le bourg et ses paysans pour une armée de son maître, dans la
    place. Rend cette armée, ou None quand il n'y a personne pour les prendre."""
    hommes = garnison(monde, cell_id)
    if hommes <= 0:
        return None
    cellule = monde.cells[cell_id]
    bourg = _guerre._bourg(cellule)
    bourg.population -= hommes
    _guerre._changer_paysans(cellule, -hommes)
    _guerre._compter_les_leves(monde, cell_id, 0, hommes)
    armee = _guerre.Armee(monde.armees_levees, bourg.maitre, cell_id, 0, ((cell_id, 0, hommes),), 0.0, monde.ticks_ecoules)
    monde.armees_levees += 1
    monde.armees = [*monde.armees, armee]
    return armee


# --- Devant les murs ---------------------------------------------------------------------

@dataclass(frozen=True)
class Travaux(_NoBadSpatialField):
    """Ce que l'assiégeant a bâti devant une place. `faites` : les journées déjà données à l'ouvrage suivant.
    `bois_kg` : tout le bois abattu. `x_m`, `y_m` : le milieu du pan que ses machines battent, None sans machine.
    `dernier_assaut` : le tick du dernier assaut repoussé, ou None."""

    echelles: int = 0
    beliers: int = 0
    machines: int = 0
    faites: float = 0.0
    bois_kg: float = 0.0
    x_m: float | None = None
    y_m: float | None = None
    dernier_assaut: int | None = None

    def en_document(self) -> dict:
        return {"echelles": self.echelles, "beliers": self.beliers, "machines": self.machines, "faites": self.faites,
                "bois_kg": self.bois_kg, "x_m": self.x_m, "y_m": self.y_m, "dernier_assaut": self.dernier_assaut}


def assiegeantes(monde, cell_id) -> list:
    """Les armées qui assiègent la place, par identifiant."""
    return sorted((a for a in monde.armees if a.siege == cell_id), key=lambda a: a.identifiant)


def ouvrage_suivant(travaux, hommes, regles) -> str | None:
    """Ce que tant d'hommes bâtiraient maintenant : les échelles, un bélier, puis les machines ; None quand tout y est."""
    r = regles.travaux
    if travaux.echelles < hommes // r["hommes_par_echelle"]:
        return ECHELLE
    if travaux.beliers < max(1, hommes // r["hommes_par_belier"]):
        return BELIER
    if travaux.machines < min(r["machines_au_plus"], max(1, hommes // r["hommes_par_machine"])):
        return MACHINE
    return None


def bras_d_un_siege(hommes, regles) -> int:
    """Les hommes qui travaillent chaque jour devant les murs."""
    return min(regles.travaux["bras_au_plus"], math.ceil(hommes * regles.travaux["part_des_hommes"]))


def _batir(monde, cell_id, travaux, hommes, regles) -> Travaux:
    """Une journée de travail devant les murs. Le bois d'une ville dessinée sort de sa futaie, et s'y arrête."""
    faites, bois, comptes = travaux.faites + bras_d_un_siege(hommes, regles) * _constantes.TICK_DURATION_DAYS, 0.0, travaux
    ville = _cite.lire_cite(monde, cell_id)
    reste_kg = math.inf if ville is None else _cite.bois_sur_pied_kg(_cite.charger_regles(), ville)
    while True:
        ouvrage = ouvrage_suivant(comptes, hommes, regles)
        if ouvrage is None:
            faites = 0.0
            break
        prix = regles.ouvrages[ouvrage]
        if faites < prix["journees"] or bois + prix["bois_kg"] > reste_kg:
            break
        faites, bois = faites - prix["journees"], bois + prix["bois_kg"]
        champ = f"{ouvrage}s"
        comptes = replace(comptes, **{champ: getattr(comptes, champ) + 1})
    if ville is not None and bois:
        cite = ville.cite
        monde.cites = {**monde.cites, cell_id: replace(cite, bois_coupe_kg=cite.bois_coupe_kg + bois)}
    return replace(comptes, faites=faites, bois_kg=travaux.bois_kg + bois)


def _pan_battu(monde, cell_id, place, travaux, restes) -> int:
    """Le pan que battent les machines : celui d'hier tant qu'il tient, sinon le plus près de lui ; le premier est celui
    devant lequel l'assaut se rangerait."""
    if travaux.x_m is None:
        regles = _regles_de_la_bataille()
        champ = champ_d_une_place(place, monde.carte[cell_id], 1, regles.assaut["marge_du_champ_m"], regles=regles.champ)
        return cote_a_assaillir(place, champ, restes, [1.0] * len(place.portes), regles.assaut)
    debout = [p for p in place.pans if restes[p.rang] > 0 and p.abordable] or place.pans
    return min((math.dist(p.milieu, (travaux.x_m, travaux.y_m)), p.rang) for p in debout)[-1]


def _battre(monde, cell_id, travaux, regles) -> Travaux:
    """Les machines tirent la journée entière sur un pan, jusqu'à la brèche, puis sur son voisin."""
    entree = entree_de(monde, cell_id)
    if not entree.muree:
        return travaux
    place = dresser(entree)
    degats = {(genre, rang): reste for genre, rang, reste in degats_de(monde, cell_id, place)}
    restes = [degats.get((PAN, p.rang), 1.0) for p in place.pans]
    if sum(reste <= 0 for reste in restes) >= regles.travaux["breches_au_plus"]:
        return travaux
    rang = _pan_battu(monde, cell_id, place, travaux, restes)
    use = (travaux.machines * regles.travaux["tirs_par_jour"] * _constantes.TICK_DURATION_DAYS
           * _regles_de_la_bataille().assaut["machine_use"])
    degats[PAN, rang] = user(restes[rang], use)
    noter_les_degats(monde, cell_id, place, tuple((*cle, reste) for cle, reste in sorted(degats.items())))
    x, y = place.pans[rang].milieu
    return replace(travaux, x_m=x, y_m=y)


def travailler(monde) -> None:
    """Un jour devant chaque place assiégée depuis hier au moins : on bâtit, puis les machines battent le mur. Devant une
    ville ouverte, il n'y a rien à bâtir. Le jour d'un assaut, tous y sont et les machines y tirent : la place ne change
    que par lui, même quand il attend encore le joueur."""
    if not monde.carte:
        return
    du_jour = itertools.takewhile(lambda e: e.tick == monde.ticks_ecoules, reversed(monde.batailles))
    assaillies = {e.cell_id for e in du_jour if e.assaut is not None}
    for cell_id, siege in sorted(monde.sieges.items()):
        if siege.debut < monde.ticks_ecoules and cell_id not in assaillies:
            travailler_devant(monde, cell_id)


def travailler_devant(monde, cell_id) -> None:
    """Le jour de travail d'une seule place."""
    armees = assiegeantes(monde, cell_id)
    if not armees or not entree_de(monde, cell_id).muree:
        return
    regles, avant = charger_regles(), monde.sieges[cell_id].travaux or Travaux()
    travaux = _batir(monde, cell_id, avant, sum(a.hommes for a in armees), regles)
    if avant.machines:
        travaux = _battre(monde, cell_id, travaux, regles)
    monde.sieges[cell_id] = replace(monde.sieges[cell_id], travaux=travaux)


# --- L'assaut ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Assaillie(_NoBadSpatialField):
    """La place telle que l'assaut l'a trouvée, gardée pour le rejouer : son `Entree`, ce qui y était abîmé, ce que
    l'assaillant avait bâti, et les lots debout d'une ville dessinée."""

    entree: Entree
    degats: tuple
    moyens: Moyens
    maisons: tuple

    def en_document(self) -> dict:
        entree = self.entree
        return {"nom": entree.nom, "dessinee": entree.dessinee, "habitants": entree.habitants, "muree": entree.muree,
                "contour": [list(p) for p in entree.contour], "ferme": entree.ferme, "tours": entree.tours,
                "portes": [list(p) for p in entree.portes], "chateau": entree.chateau,
                "degats": [list(d) for d in self.degats], "maisons": list(self.maisons),
                "moyens": {"echelles": self.moyens.echelles, "beliers": self.moyens.beliers, "machines": list(self.moyens.machines)}}


def photographier(monde, cell_id) -> Assaillie:
    """La place, ses murs abîmés, ses maisons debout, et ce que l'assiégeant a bâti devant."""
    entree, ville = entree_de(monde, cell_id), _cite.lire_cite(monde, cell_id)
    place, siege = dresser(entree), monde.sieges.get(cell_id)
    travaux = (None if siege is None else siege.travaux) or Travaux()
    machines = ()
    if travaux.machines and travaux.x_m is not None and entree.muree:
        machines = (place.pan_proche(travaux.x_m, travaux.y_m)[-1].rang,) * travaux.machines
    return Assaillie(entree, degats_de(monde, cell_id, place), Moyens(travaux.echelles, travaux.beliers, machines),
                     () if ville is None else tuple(sorted(ville.maisons)))


def champ_de_l_assaut(monde, assaillie, jour_de_l_annee, regles):
    """Le champ de `bataille.preparer` pour cette place. `regles` : celles de la bataille."""
    return champ_d_une_place(dresser(assaillie.entree), monde.carte[assaillie.entree.cell_id], jour_de_l_annee,
                             regles.assaut["marge_du_champ_m"], assaillie.degats, assaillie.maisons, regles.champ)


def refus_de_l_assaut(monde, armee) -> str | None:
    """Pourquoi cette armée ne peut pas donner l'assaut, ou None. Se lit tel quel par le joueur."""
    if armee.siege is None or armee.siege not in monde.sieges:
        return "l'armée n'assiège aucune place"
    siege, regles = monde.sieges[armee.siege], charger_regles()
    if not monde.carte or siege.debut >= monde.ticks_ecoules:
        return "le siège se pose à peine : l'assaut se donne à partir de demain"
    travaux = siege.travaux or Travaux()
    if travaux.dernier_assaut is not None:
        jours = regles.assaut["repos_jours"] - (monde.ticks_ecoules - travaux.dernier_assaut) * _constantes.TICK_DURATION_DAYS
        if jours > 0:
            return f"vos hommes se relèvent du dernier assaut : encore {_guerre.ecrire_nombre(jours, 0)} jour{'s' if jours > 1 else ''}"
    entree = entree_de(monde, armee.siege)
    if entree.muree and not travaux.echelles and not travaux.beliers and not any(
            reste <= 0 for _genre, _rang, reste in degats_de(monde, armee.siege, dresser(entree))):
        return "vos hommes n'ont encore ni échelle ni bélier, et le mur est entier"
    return None


def hommes_pour_un_defenseur(entree, degats, travaux, hommes, defenseurs, regles) -> float:
    """Combien d'hommes pour un défenseur donneraient à cet assaut une chance sur deux, aux yeux du capitaine : la règle
    est tirée d'assauts joués par milliers sur les villes du monde. `degats` : ceux de la place (`degats_de`)."""
    r = regles.avis
    if not entree.muree:
        besoin = r["ville_ouverte"]
    else:
        breches = sum(reste <= 0 for _genre, _rang, reste in degats)
        besoin = r["murs_entiers"] if not breches else r["une_breche"] if breches == 1 else r["deux_breches"]
        if not breches:
            voulues = max(1, hommes // regles.travaux["hommes_par_echelle"])
            besoin *= 1.0 + r["sans_echelles"] * (1.0 - min(1.0, travaux.echelles / voulues))
            besoin *= 1.0 - r["porte_entamee"] * max((1.0 - reste for genre, _rang, reste in degats if genre == PORTE), default=0.0)
        if not travaux.beliers:
            besoin *= 1.0 + r["chateau_sans_belier" if entree.chateau else "sans_belier"]
    return besoin * max(1.0, math.sqrt(math.sqrt(defenseurs / r["garnison_ordinaire"])))


def avis(monde, armee) -> dict | None:
    """Ce que le capitaine pense de l'assaut que cette armée donnerait aujourd'hui avec celles qui assiègent près d'elle,
    ou None si elle n'assiège rien. `rapport` : la force qu'il mènerait, pour celle qui lui donnerait une chance sur deux ;
    `pret` : ses hommes ont toutes leurs échelles et leurs béliers, ou n'en ont pas besoin."""
    from sim import rencontres
    if armee.siege is None or armee.siege not in monde.sieges:
        return None
    cell_id, regles, bataille = armee.siege, charger_regles(), _regles_de_la_bataille()
    assaillantes = rencontres.assaillantes(monde, armee)
    defenseurs, hommes = garnison(monde, cell_id), sum(a.hommes for a in assaillantes)
    entree, travaux, rapport = entree_de(monde, cell_id), monde.sieges[cell_id].travaux or Travaux(), math.inf
    if defenseurs:
        besoin = hommes_pour_un_defenseur(entree, degats_de(monde, cell_id, dresser(entree)), travaux, hommes, defenseurs, regles)
        adverse = rencontres.force_d_une_garnison(monde, _guerre._bourg(monde.cells[cell_id]).maitre, defenseurs, _faim_du_bourg(monde, cell_id), bataille)
        rapport = rencontres.force_des_armees(monde, assaillantes, bataille, _guerre.charger_regles()) / (besoin * adverse)
    _seuil, cle, mot = next(ligne for ligne in reversed(regles.avis["mots"]) if rapport >= ligne[0])
    return {"cle": cle, "mot": mot, "rapport": rapport if defenseurs else None, "hommes": hommes, "garnison": defenseurs,
            "pret": not entree.muree or ouvrage_suivant(travaux, hommes, regles) in (None, MACHINE)}


def camp_a_lever(monde, armee) -> bool:
    """Vrai si le capitaine de l'IA lèverait ce siège : l'assaut a été repoussé, et ceux qui restent devant la place, toutes
    armées comptées, ne sont plus tant d'hommes pour un défenseur."""
    if armee.siege is None or armee.siege not in monde.sieges:
        return False
    travaux = monde.sieges[armee.siege].travaux
    if travaux is None or travaux.dernier_assaut is None:
        return False
    devant = sum(a.hommes for a in assiegeantes(monde, armee.siege))
    return devant < charger_regles().avis["hommes_pour_rester"] * garnison(monde, armee.siege)


def _passer_le_sac(monde, cell_id, armee, regles) -> float:
    """La part du grain du bourg que l'armée emporte ; rend les kilos, qui changent de mains sans se perdre."""
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise
    nourriture, cellule = _constantes.MARCHANDISE_NOURRITURE, monde.cells[cell_id]
    bourg = _guerre._bourg(cellule)
    kg = max(0.0, lire_stock_marchandise(bourg, nourriture)) * regles.assaut["part_du_sac"]
    if kg > 0:
        for entite in (bourg, cellule):
            ecrire_stock_marchandise(entite, nourriture, lire_stock_marchandise(entite, nourriture) - kg)
        _guerre._remplacer(monde, replace(armee, vivres_kg=armee.vivres_kg + kg))
    return kg


def rendre_la_place(monde, engagement, assaut, armee) -> dict:
    """Rend au monde ce que l'assaut a fait de la place : ses murs, ses maisons brûlées, et son maître si elle est prise.

    `assaut` : l'état de la place à la fin (`sim.assaut.Assaut`) ; `armee` : la plus grosse armée de l'assaillant, ou None
    quand il a perdu. Rend `{pans, portes, brulees, sac_kg}`, ce que le bilan en dit.
    """
    from sim import quartiers
    cell_id, avant = engagement.cell_id, {(genre, rang): reste for genre, rang, reste in engagement.assaut.degats}
    fini, regles = assaut.degats(), charger_regles()
    if fini != engagement.assaut.degats:
        noter_les_degats(monde, cell_id, assaut.place, fini)
    if assaut.brulees:
        quartiers.incendier(monde, cell_id, tuple(assaut.brulees))
    siege, sac = monde.sieges.get(cell_id), 0.0
    if armee is not None:
        sac = _passer_le_sac(monde, cell_id, armee, regles)
        _guerre.tomber(monde, _guerre_armee(monde, armee.identifiant))
    elif siege is not None:
        # Ce qui a servi est perdu : les échelles dressées, les béliers brûlés au pied des portes.
        travaux = siege.travaux or Travaux()
        monde.sieges[cell_id] = replace(siege, travaux=replace(travaux, echelles=assaut.echelles, beliers=assaut.beliers, faites=0.0,
                                                               dernier_assaut=monde.ticks_ecoules))
    neufs = [genre for genre, rang, reste in fini if reste <= 0 < avant.get((genre, rang), 1.0)]
    return {"pans": neufs.count(PAN), "portes": neufs.count(PORTE), "brulees": len(assaut.brulees), "sac_kg": sac}


def _guerre_armee(monde, identifiant):
    return next(a for a in monde.armees if a.identifiant == identifiant)


# --- Relever les murs -------------------------------------------------------------------------

def _besoin(degat, regles, cite, breche_m) -> dict:
    """Ce qu'il faut pour relever un pan ou une porte de ce qui lui manque : `bois`, `pierre` et `pose`."""
    manque = 1.0 - degat.reste
    if degat.genre == PORTE:
        return {"bois": manque * regles.reparation["porte_bois_kg"], "pierre": 0.0, "pose": manque * regles.reparation["porte_journees"]}
    courtine, metres = cite.ouvrages["courtine"], manque * breche_m
    return {"bois": metres * courtine["bois_kg"], "pierre": metres * courtine["pierre_kg"], "pose": metres * courtine["pose_journees"]}


def besoin_de_la_reparation(monde, cell_id) -> dict | None:
    """Le bois, la pierre et la pose qui remettraient debout tout ce que les assauts ont abîmé, ou None quand tout tient.
    La pierre tombée ressert, comme celle d'un ouvrage démonté."""
    regles, cite, breche_m = charger_regles(), _cite.charger_regles(), _regles_de_la_bataille().assaut["breche_m"]
    besoins = [_besoin(d, regles, cite, breche_m) for d in getattr(monde, "degats", {}).get(cell_id, ())]
    if not besoins:
        return None
    total = {quoi: math.fsum(b[quoi] for b in besoins) for quoi in ("bois", "pierre", "pose")}
    return total | {"pierre": total["pierre"] * (1.0 - cite.pierre["ressert"])}


def lieu_des_degats(monde, cell_id) -> tuple:
    """Le milieu de ce qui est abîmé : là où le chantier charrie."""
    degats = monde.degats[cell_id]
    return tuple(math.fsum(cote) / len(degats) for cote in zip(*((d.x_m, d.y_m) for d in degats)))


def reparer(monde, cell_id, depuis):
    """Le chantier est fini : ce qui était abîmé quand il s'est ouvert, au tick `depuis`, tient de nouveau."""
    _ecrire(monde, cell_id, [d for d in monde.degats.get(cell_id, ()) if d.tick > depuis])


def relever_les_murs(monde) -> None:
    """Un jour de réparation des villes sans site : des paysans du bourg, payés au grenier du maître comme ceux d'un
    chantier, remontent un pan après l'autre avec les pierres tombées. Une place assiégée attend."""
    from sim.batiments import embaucher
    if not getattr(monde, "degats", None):
        return
    assiegees, regles, cite = _guerre.places_assiegees(monde), charger_regles(), _cite.charger_regles()
    breche_m = _regles_de_la_bataille().assaut["breche_m"]
    for cell_id, degats in sorted(monde.degats.items()):
        bourg = _guerre._bourg(monde.cells[cell_id])
        if cell_id in assiegees or bourg.maitre is None or _cite.site_de(cell_id) is not None:
            continue
        reste = math.ceil(math.fsum(_besoin(d, regles, cite, breche_m)["pose"] for d in degats))
        bras, _arret = embaucher(monde, cell_id, bourg.maitre, min(reste, regles.reparation["bras"]),
                                 _consignes.reserve_kg(monde, cell_id))
        notes, journees = [], float(bras)
        for degat in degats:
            pose = _besoin(degat, regles, cite, breche_m)["pose"]
            fait = min(journees, pose)
            journees -= fait
            if fait < pose:
                notes.append(replace(degat, reste=1.0 - (1.0 - degat.reste) * (1.0 - fait / pose)))
        if bras:
            _ecrire(monde, cell_id, notes)


# --- Ce que le service donne --------------------------------------------------------------------

def document_des_degats(monde, cell_id) -> list:
    """Les pans et les portes abîmés de la place, chacun à son endroit : le pan de `a` à `b`, ou la porte en `x_m`, `y_m`."""
    if not getattr(monde, "degats", {}).get(cell_id):
        return []
    place = dresser(entree_de(monde, cell_id))
    servis = []
    for (genre, rang), degat in sorted(_attaches(monde, cell_id, place).items()):
        pan = place.pans[rang] if genre == PAN else None
        servis.append(degat.en_document() | {
            "rang": rang, "a": None if pan is None else list(pan.a), "b": None if pan is None else list(pan.b),
            "nom": None if pan is not None else place.portes[rang].nom,
            "il_y_a_jours": (monde.ticks_ecoules - degat.tick) * _constantes.TICK_DURATION_DAYS})
    return servis


def document_de_l_assiegeant(monde, cell_id) -> dict | None:
    """Qui campe devant la place et de quel côté, tel que `/cite` le sert ; None quand personne ne l'assiège.

    `camp` : le pan devant lequel il campe ; `cote` : celui devant lequel il se rangerait aujourd'hui pour l'assaut ; `battu` : celui que battent ses machines,
    None quand il n'en a pas, ou plus rien devant elles ; `garnison` : ceux qui tiendraient aujourd'hui les murs contre lui.
    """
    siege = monde.sieges.get(cell_id)
    if siege is None:
        return None
    assaillie, regles = photographier(monde, cell_id), _regles_de_la_bataille()
    champ, moyens = champ_de_l_assaut(monde, assaillie, monde.date_simulation["jour_de_l_annee"], regles), assaillie.moyens
    pans, portes = ce_qui_tient(champ.place, assaillie.degats)
    return {
        "maison": siege.assiegeant, "hommes": sum(a.hommes for a in assiegeantes(monde, cell_id)), "garnison": garnison(monde, cell_id),
        "jours": (monde.ticks_ecoules - siege.debut) * _constantes.TICK_DURATION_DAYS,
        "camp": cote_du_camp(champ.place, champ, regles.assaut),
        "cote": cote_a_assaillir(champ.place, champ, pans, portes, regles.assaut),
        "battu": next((rang for rang in moyens.machines if pans[rang] > 0), None),
        "echelles": moyens.echelles, "beliers": moyens.beliers, "machines": len(moyens.machines)}


def document_du_siege(monde, siege) -> dict:
    """Ce que `/guerres` ajoute au compte d'un siège : la garnison qu'on aurait devant soi, le mur, ce qui est bâti et ce
    que l'on bâtit."""
    regles, travaux = charger_regles(), siege.travaux or Travaux()
    entree = entree_de(monde, siege.cell_id)
    hommes = sum(a.hommes for a in assiegeantes(monde, siege.cell_id))
    ouvrage = ouvrage_suivant(travaux, hommes, regles) if entree.muree else None
    bras = bras_d_un_siege(hommes, regles)
    manque = 0.0 if ouvrage is None else regles.ouvrages[ouvrage]["journees"] - travaux.faites
    return {
        "garnison": garnison(monde, siege.cell_id), "muree": entree.muree,
        "murs_m": round(dresser(entree).longueur_des_murs), "breches": sum(d["genre"] == PAN and d["reste"] <= 0 for d in document_des_degats(monde, siege.cell_id)),
        "travaux": travaux.en_document() | {
            "ouvrage": ouvrage, "bras": bras if ouvrage is not None else 0,
            "jours_restants": 0 if ouvrage is None or not bras else max(1, math.ceil(manque / bras / _constantes.TICK_DURATION_DAYS))}}

