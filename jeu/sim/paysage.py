"""Le paysage : ce qui couvre la terre de chaque lieu et ce qui y est bâti, une vue dérivée, qui n'agit sur rien.

La terre d'un lieu se partage en six parts qui font son tout : champs, prés, bois, landes, marais et roche. La roche et le
marais sont à la classe de relief servie. Les champs sont au plus ceux que la récolte compte (`engine`) : la part cultivée
de la cellule, son relief et son eau. Ses gens en labourent d'autant plus qu'ils sont nombreux au regard de ceux que ces
champs nourrissent, chacun un peu moins que le précédent : une terre que ses gens quittent perd donc toujours des champs. Les prés suivent les bêtes de ses habitants, tant que l'eau tient l'herbe ; le bois prend ce que la pluie et le
froid lui laissent, moins ce que les gens en ont abattu ; la lande est le reste.

Ce qui est bâti : la sorte du lieu (village, bourg, ville close), les maisons que l'on en dessine, selon ses habitants, le
château où une maison a son siège, et le culte de la terre, celui de la puissance qui la tient en 1400 : une conquête n'abat ni
ses églises ni ses mosquées. Un siège, un chantier ou un incendie s'y lisent le jour où ils ont lieu, et ce que la province a
bâti (`sim.batiments`), dès que c'est achevé.

Les chiffres sont ceux de `data/paysage.toml` (niveau 2). Rien ici ne s'écrit sur le monde, et le tick ne le lit pas.
"""

from dataclasses import dataclass
from functools import lru_cache
import math
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim import batiments as _batiments, chantiers as _chantiers, engine
from sim.champ import RELIEFS
from sim.lecture_toml import lire_toml
from sim.lieux import surfaces_des_lieux
from sim.model import _NoBadSpatialField
from sim.noms import est_une_designation
from sim.puissances import puissance_de_cellule
from sim.temps import normale_c

_CHEMIN = Path(__file__).parents[1] / "data" / "paysage.toml"
# Les six parts de la terre d'un lieu, dans l'ordre où elles sont servies.
CHAMPS, PRES, BOIS, LANDES, MARAIS, ROCHE = "champs", "pres", "bois", "landes", "marais", "roche"
COUVERTS = (CHAMPS, PRES, BOIS, LANDES, MARAIS, ROCHE)
VILLAGE, BOURG, VILLE = "village", "bourg", "ville"
SORTES = (VILLAGE, BOURG, VILLE)
SIEGE, CHANTIER, INCENDIE = "siege", "chantier", "incendie"
# Une part se sert en millièmes de la terre du lieu, et les six font mille.
MILLIEMES = 1000
_HECTARES_PAR_KM2 = 100.0
_MOIS = 12
_DEUX = 2
_DECIMALES_DU_DEGRE = 1
_PLAUSIBLE = "plausible"


class PaysageInvalide(ValueError):
    """Une donnée du paysage que le monde refuse, avec le champ qu'elle nomme."""


# ---------- Les données ----------

def _nombre(table, cle, ou, bas=0.0, haut=math.inf):
    valeur = table.get(cle) if isinstance(table, dict) else None
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur) or not bas <= valeur <= haut:
        raise PaysageInvalide(f"{ou}.{cle} : un nombre de {bas} à {haut} attendu ; reçu {valeur!r}")
    return valeur


def _seuils(table, bas, haut, ou):
    """Deux seuils, le premier sous le second."""
    if not _nombre(table, bas, ou, bas=-math.inf) < _nombre(table, haut, ou, bas=-math.inf):
        raise PaysageInvalide(f"{ou} : {bas} sous {haut}, attendu")


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : une part par classe de relief, des seuils dans l'ordre, des maisons qui ne baissent
    jamais quand les habitants augmentent."""
    for table in (ROCHE, MARAIS):
        for relief in RELIEFS:
            _nombre(document.get(table), relief, table, haut=1.0)
    for relief in RELIEFS:
        if document[ROCHE][relief] + document[MARAIS][relief] >= 1:
            raise PaysageInvalide(f"roche.{relief} et marais.{relief} : moins d'un lieu entier à elles deux, attendu")
    if not 0 < _nombre(document.get(CHAMPS), "part_labouree", CHAMPS, haut=1.0) < 1:
        raise PaysageInvalide("champs.part_labouree : au-dessus de 0 et sous 1, attendu")
    _nombre(document.get("pres"), "hectares_par_habitant", "pres")
    _nombre(document["pres"], "part_au_plus", "pres", haut=1.0)
    _seuils(document["pres"], "eau_sans_herbe_mm", "eau_de_pleine_herbe_mm", "pres")
    _seuils(document.get("bois"), "pluie_sans_bois_mm", "pluie_de_plein_bois_mm", "bois")
    _seuils(document["bois"], "froid_sans_bois_c", "froid_de_plein_bois_c", "bois")
    if _nombre(document["bois"], "habitants_par_km2_au_plus", "bois") == 0:
        raise PaysageInvalide("bois.habitants_par_km2_au_plus : au-dessus de 0, attendu")
    _nombre(document["bois"], "part_gardee", "bois", haut=1.0)
    maisons = document.get("maisons")
    points = maisons.get("points") if isinstance(maisons, dict) else None
    if not isinstance(points, list) or len(points) < _DEUX or not all(
            isinstance(p, list) and len(p) == _DEUX and all(type(v) is int and v >= 0 for v in p) for p in points):
        raise PaysageInvalide(f"maisons.points : des couples [habitants, maisons] entiers attendus ; reçu {points!r}")
    if any(b[0] <= a[0] or b[1] < a[1] for a, b in zip(points, points[1:])):
        raise PaysageInvalide("maisons.points : des habitants croissants et des maisons qui ne baissent jamais, attendus")
    if type((document.get("etats") or {}).get("jours_d_un_incendie")) is not int:
        raise PaysageInvalide("etats.jours_d_un_incendie : des jours entiers attendus")
    return SimpleNamespace(**document)


def charger_regles() -> SimpleNamespace:
    return lire_regles(lire_toml(_CHEMIN))


# ---------- La terre d'un lieu ----------

@dataclass(frozen=True)
class Terre(_NoBadSpatialField):
    """Ce que le paysage lit de la carte pour les lieux d'une cellule : rien n'y dépend du jour ni des habitants.

    `champs` est la part que la récolte y compte quand tous ses gens y sont, `nourris` les habitants que cette part
    nourrit sur un km² ; `herbe` et `bois` disent de 0 à 1 ce que l'eau et le froid y laissent pousser ; `temperatures_c`
    est la température ordinaire de chacun des `jours_des_temperatures` ; `culte` est la religion de sa puissance de 1400,
    absente là où aucune ne la tient."""

    champs: float
    nourris: float
    roche: float
    marais: float
    herbe: float
    bois: float
    pluie_mm_par_an: float
    temperatures_c: tuple
    temperature_moyenne_c: float
    culte: str | None


def _entre(valeur, bas, haut) -> float:
    """De 0 sous `bas` à 1 au-dessus de `haut`, en ligne droite."""
    return min(1.0, max(0.0, (valeur - bas) / (haut - bas)))


def jours_des_temperatures() -> tuple:
    """Les jours de l'année où la température ordinaire se sert : le milieu de douze parts égales."""
    an = _constantes.CALENDAR_DAYS_PER_YEAR
    return tuple((_DEUX * mois + 1) * an // (_DEUX * _MOIS) for mois in range(_MOIS))


def terre_de(monde, cell_id, regles, puissance=None) -> Terre:
    """La terre des lieux d'une cellule, lue sur sa fiche de carte, sur ce que ses champs nourrissent et sur sa puissance de
    1400."""
    fiche, cellule = monde.carte[cell_id], monde.cells[cell_id]
    relief, agricole, eau = engine._facteurs_de_la_carte(cellule, monde.carte)
    normales = [normale_c(fiche, jour) for jour in jours_des_temperatures()]
    pluie, moyenne = fiche["pluie_mm_par_an"], round(math.fsum(normales) / len(normales), _DECIMALES_DU_DEGRE)
    pres, bois = regles.pres, regles.bois
    return Terre(
        champs=relief * agricole * eau,
        nourris=engine.population_soutenable_de(cellule, monde.carte) / cellule.area_km2,
        roche=regles.roche[fiche["relief"]], marais=regles.marais[fiche["relief"]],
        herbe=_entre(pluie + fiche.get("crue_mm_par_an", 0.0), pres["eau_sans_herbe_mm"], pres["eau_de_pleine_herbe_mm"]),
        bois=min(_entre(pluie, bois["pluie_sans_bois_mm"], bois["pluie_de_plein_bois_mm"]),
                 _entre(moyenne, bois["froid_sans_bois_c"], bois["froid_de_plein_bois_c"])),
        pluie_mm_par_an=pluie, temperatures_c=tuple(round(t, _DECIMALES_DU_DEGRE) for t in normales), temperature_moyenne_c=moyenne,
        culte=None if puissance is None else puissance.religion)


def terres_du_monde(monde, table, vue, regles=None) -> dict[int, Terre]:
    """La terre de chaque cellule : elle ne dépend que de la carte figée et de la table des puissances de 1400 (`table`, et
    `vue`, la puissance de chaque cellule), et se lit une fois par monde."""
    regles = charger_regles() if regles is None else regles
    return {cell_id: terre_de(monde, cell_id, regles, puissance_de_cellule(cell_id, vue, table)) for cell_id in sorted(monde.cells)}


def couvert_du_lieu(terre: Terre, population, surface_km2, regles) -> dict[str, float]:
    """Les six parts de la terre d'un lieu, dont la somme est 1.

    La roche et le marais d'abord ; puis les champs, à la mesure de ses gens parmi ceux que ces champs nourrissent ; puis
    les prés de leurs bêtes ; puis le bois ; la lande prend ce qui reste."""
    densite = population / surface_km2
    # Chaque fois que le lieu gagne autant de gens que ses champs en nourrissent, la même part de ce qui restait se laboure.
    en_friche = (1.0 - regles.champs["part_labouree"]) ** (densite / terre.nourris) if terre.nourris > 0 else 1.0
    reste = 1.0 - terre.roche - terre.marais
    champs = min(terre.champs * (1.0 - en_friche), reste)
    reste -= champs
    pres = min(reste, regles.pres["part_au_plus"], densite * regles.pres["hectares_par_habitant"] / _HECTARES_PAR_KM2) * terre.herbe
    reste -= pres
    abattu = (1.0 - regles.bois["part_gardee"]) * min(1.0, densite / regles.bois["habitants_par_km2_au_plus"])
    bois = reste * terre.bois * (1.0 - abattu)
    return {CHAMPS: champs, PRES: pres, BOIS: bois, LANDES: reste - bois, MARAIS: terre.marais, ROCHE: terre.roche}


def en_milliemes(parts) -> list[int]:
    """Les parts en millièmes entiers, dans l'ordre de `COUVERTS`, qui font mille : ce que l'arrondi laisse va aux plus
    forts restes, à égalité au premier."""
    bruts = [parts[nom] * MILLIEMES for nom in COUVERTS]
    entiers = [math.floor(brut) for brut in bruts]
    ordre = sorted(range(len(bruts)), key=lambda k: (entiers[k] - bruts[k], k))
    for k in ordre[:MILLIEMES - sum(entiers)]:
        entiers[k] += 1
    return entiers


def maisons_du_lieu(population, regles) -> int:
    """Les maisons que l'on dessine d'un lieu : droites d'un point de la table au suivant, constantes au-delà du dernier."""
    points = regles.maisons["points"]
    for (gens, maisons), (gens_suivants, maisons_suivantes) in zip(points, points[1:]):
        if population <= gens_suivants:
            # Au-dessus d'un point, la maison entamée compte : un lieu qui a quelqu'un a un toit.
            return maisons + -(-(maisons_suivantes - maisons) * (population - gens) // (gens_suivants - gens))
    return points[-1][1]


# ---------- Ce que le service donne ----------

@dataclass(frozen=True)
class Bati(_NoBadSpatialField):
    """Ce qui se lit des noms et des sièges pour chaque lieu, jamais du jour : son vrai nom ou rien, sa sorte, et si une
    maison y a son siège."""

    nom: str | None
    sorte: str
    chateau: bool


@lru_cache(maxsize=None)
def _bati_de(nom, close, bourg, chateau) -> Bati:
    """Le bâti d'un lieu, le même objet pour tous les lieux pareils : la plupart n'ont ni nom ni siège."""
    return Bati(nom, VILLE if close else BOURG if bourg or nom is not None else VILLAGE, chateau)


def bati_des_lieux(monde, noms) -> dict[int, tuple]:
    """cell_id → le bâti de chaque lieu, par rang.

    Une ville close porte une ville de la table de 1400, ou le siège d'une maison que l'histoire nomme ; un bourg est un
    autre lieu qui a un vrai nom, ou le bourg de sa terre ; le reste, que rien ne nomme, est un village."""
    attribution = getattr(monde, "attribution_villes", None)
    villes = {nom.casefold() for nom in attribution.placees} if attribution is not None else frozenset()
    sieges, nommes = set(), set()
    for maison in monde.maisons:
        if maison.cell_id is None:
            continue
        sieges.add((maison.cell_id, maison.rang))
        if maison.sorte != _PLAUSIBLE:
            nommes.add((maison.cell_id, maison.rang))
    resultat = {}
    for cell_id, bloc in noms.items():
        lieux = []
        for lieu in bloc["lieux"]:
            rang, nom = lieu["rang"], None if est_une_designation(lieu["nom"]) else lieu["nom"]
            close = (cell_id, rang) in nommes or (nom is not None and nom.casefold() in villes)
            lieux.append(_bati_de(nom, close, rang == 0, (cell_id, rang) in sieges))
        resultat[cell_id] = tuple(lieux)
    return resultat


def etats_du_monde(monde) -> dict[int, tuple]:
    """cell_id → ce qui arrive ce jour à son bourg : un siège, un chantier, un incendie récent. Un chantier est celui d'un
    bâtiment de province, d'une ville dessinée ou d'un plan. Une copie : le monde peut changer avant qu'on la lise."""
    etats = {}
    for cell_id in getattr(monde, "sieges", {}):
        etats.setdefault(cell_id, set()).add(SIEGE)
    for batiment in getattr(monde, "batiments_de_province", ()):
        if batiment.en_chantier:
            etats.setdefault(batiment.cell_id, set()).add(CHANTIER)
    ouverts = [cell_id for cell_id, cite in getattr(monde, "cites", {}).items() if cite.chantiers]
    ouverts += [cell_id for cell_id, plan in getattr(monde, "plans", {}).items() if _chantiers._plan_actif(plan)]
    for cell_id in ouverts:
        etats.setdefault(cell_id, set()).add(CHANTIER)
    depuis = monde.ticks_ecoules - charger_regles().etats["jours_d_un_incendie"] // _constantes.TICK_DURATION_DAYS
    for cell_id, quartiers in getattr(monde, "quartiers", {}).items():
        if any(feu.tick >= depuis for feu in quartiers.incendies):
            etats.setdefault(cell_id, set()).add(INCENDIE)
    return {cell_id: tuple(sorted(faits)) for cell_id, faits in etats.items()}


def batis_du_monde(monde) -> dict[int, tuple]:
    """cell_id → les bâtiments achevés de la province, dans l'ordre de leurs données : ce que la carte dessine près de son bourg."""
    achevees = {}
    for batiment in getattr(monde, "batiments_de_province", ()):
        if not batiment.en_chantier:
            achevees.setdefault(batiment.cell_id, set()).add(batiment.nature)
    if not achevees:
        return {}
    ordre = sorted(_batiments.charger_types().items(), key=lambda paire: paire[1].rang)
    return {cell_id: tuple(nature for nature, _type in ordre if nature in natures) for cell_id, natures in achevees.items()}


@dataclass(frozen=True)
class Publie(_NoBadSpatialField):
    """Ce que le paysage lit du monde au tick publié : des copies, ou ce qui ne change plus."""

    terres: dict        # cell_id → `Terre`
    lieux: dict         # cell_id → (surface de la cellule, [(rang, population), …])
    places: dict        # cell_id → la place de chaque lieu, par rang
    bati: dict          # cell_id → `Bati` de chaque lieu, par rang
    etats: dict         # cell_id → ce qui arrive à son bourg
    tick: int
    date: dict
    batis: dict         # cell_id → les bâtiments achevés de sa province


def document_du_paysage(publie: Publie, regles=None) -> dict:
    """`GET /paysage` : par cellule, sa pluie, sa température ordinaire au fil de l'année, son culte et ce que sa province a bâti ;
    par lieu, sa place, son vrai nom ou rien, sa sorte, son château, ses maisons, les six parts de sa terre en millièmes, et ce
    qui y arrive ce jour."""
    regles = charger_regles() if regles is None else regles
    cellules = []
    for cell_id in sorted(publie.lieux):
        surface, lieux = publie.lieux[cell_id]
        terre, places, bati = publie.terres[cell_id], publie.places[cell_id], publie.bati[cell_id]
        surfaces = surfaces_des_lieux(cell_id, surface)
        cellules.append({
            "cell_id": cell_id, "pluie_mm_par_an": terre.pluie_mm_par_an,
            "temperatures_c": list(terre.temperatures_c), "temperature_moyenne_c": terre.temperature_moyenne_c, "culte": terre.culte,
            "batis": list(publie.batis.get(cell_id, ())),
            "lieux": [{
                "rang": rang, "x_m": places[rang].x_m, "y_m": places[rang].y_m,
                "nom": bati[rang].nom, "sorte": bati[rang].sorte, "chateau": bati[rang].chateau,
                "maisons": maisons_du_lieu(population, regles),
                "couvert": en_milliemes(couvert_du_lieu(terre, population, surfaces[rang], regles)),
                "etats": list(publie.etats.get(cell_id, ())) if rang == 0 else [],
            } for rang, population in sorted(lieux)]})
    return {"tick": publie.tick, "date": publie.date, "couverts": list(COUVERTS), "jours_des_temperatures": list(jours_des_temperatures()),
            "cell_count": len(cellules), "cells": cellules}
