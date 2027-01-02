"""Ce que donne la terre et ce que font les métiers : les façons de produire, et ce qu'une province peut en tirer.

Une façon fait un bien avec d'autres. Celles de la terre viennent de ce qui couvre chaque lieu (`sim.paysage`), de la
côte, et des lieux que l'histoire distingue ; celles des métiers, des gens qui les font chez eux et des villes qui en
vivent. Une province en tire plus ou moins selon ce que le bien laisse, une fois payé ce qu'il emploie : c'est
`sim.biens` qui le décide, chaque mois, au prix du jour.

Les façons vivent dans `data/productions.toml`, les lieux dans `data/terroirs.toml`.
"""
from dataclasses import dataclass
import functools
import math
from pathlib import Path
from typing import NamedTuple

import sim.constants as _constantes
from sim.lecture_toml import lire_toml

_DONNEES = Path(__file__).parents[1] / "data"
_CHEMIN, _CHEMIN_DES_LIEUX = _DONNEES / "productions.toml", _DONNEES / "terroirs.toml"
TERRE, METIER = "terre", "metier"
# Ce qui couvre la terre et qu'une façon exploite, dans l'ordre où une province en compte les kilomètres carrés.
COUVERTS = ("champs", "pres", "bois", "landes")
_CLIMATS = ("ete_c", "hiver_c", "moyenne_c", "pluie_mm", "eau_mm")
_KG_PAR_TONNE, MILLIER, _METRES_PAR_KM = 1000.0, 1000.0, 1000.0
_DATE = "1400-01-01"
_DEUX_BOUTS = 2
_KIND_DE_COTE = "land-sea"

_CHAMPS_D_UNE_FACON = {"id", "nom", "bien", "sorte"}
_CHAMPS_LIBRES = {"emploie", "rend", "climat", "relief", "cultes", "par_habitant", "relief_par_habitant", "au_plus_par_habitant",
                  "cote", "surface"}
_OFFRES = {TERRE: ("rien_sous", "pente_au_dessus", "au_plus"), METIER: ("rien_sous", "au_plus")}
_CHAMPS_D_UN_GOUT = {"facon", "sans", "avec", "cote", "cultes"}


class ProductionInvalide(ValueError):
    """Une façon ou un lieu que le monde refuse, avec ce qu'il a de faux."""


@dataclass(frozen=True)
class Facon:
    """Une façon de produire. `gain` : les florins qu'un kilo laisse d'ordinaire, une fois payé ce qu'il emploie. `emploie` :
    (bien, kilos pour un kilo). `rend` : couvert → kilos d'un km² en un an ; `cote` : d'un kilomètre de côte ; `surface` :
    d'un km² de la province ; `par_habitant` : de chacun."""

    id: str
    nom: str
    bien: int
    sorte: str
    gain: float
    emploie: tuple = ()
    rend: tuple = (0.0,) * len(COUVERTS)
    climat: tuple = ()
    relief: tuple = ()
    cultes: tuple = ()
    par_habitant: float = 0.0
    relief_par_habitant: tuple = ()
    au_plus_par_habitant: float | None = None
    cote: float = 0.0
    surface: float = 0.0


@dataclass(frozen=True)
class Regles:
    """`facons` dans l'ordre où un mois les fait ; `rang` : identifiant → sa place parmi elles."""

    offre: dict
    gouts: dict
    facons: tuple
    rang: dict


class Lieu(NamedTuple):
    """Un lieu que l'histoire distingue : où il est, ce qu'il ajoute ou multiplie, et la clé de sa source."""

    nom: str
    latitude: float
    longitude: float
    nombre: float
    source: str


@dataclass(frozen=True)
class Terroir:
    """Ce que la carte dit une fois pour toutes d'une province, par façon puis par bien.

    `par_km2` : les kilos d'un mois sur un km² de chaque couvert, le climat et le terroir comptés. `fixes` : les kilos d'un
    mois que ni les gens ni les champs ne changent. `par_habitant`, `au_plus` : ceux de chacun. `gouts` : la part du besoin
    d'ordinaire que les gens d'ici en ont. `orient` : (bien, kilos d'un mois) de ce que cette porte peut recevoir."""

    terre: object
    par_km2: tuple
    fixes: tuple
    par_habitant: tuple
    au_plus: tuple
    gouts: tuple
    orient: tuple


# --- Les données ------------------------------------------------------------------

def _refuser(ou, attendu, recu):
    raise ProductionInvalide(f"{ou} : {attendu} attendu, reçu {recu!r}")


def _nombre(valeur, ou, minimum=0, maximum=math.inf) -> float:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not minimum <= valeur <= maximum:
        _refuser(ou, f"nombre de {minimum} à {maximum}", valeur)
    return valeur


def _table(valeur, ou, cles=None) -> dict:
    """Une table dont chaque clé est de `cles`, et chaque valeur un nombre positif."""
    if not isinstance(valeur, dict) or (cles is not None and set(valeur) - set(cles)):
        _refuser(ou, "une table" if cles is None else f"des clés parmi {', '.join(cles)}", valeur)
    return {cle: _nombre(nombre, f"{ou}.{cle}") for cle, nombre in valeur.items()}


def _seuils(valeur, ou) -> tuple:
    if (not isinstance(valeur, list) or len(valeur) != _DEUX_BOUTS or valeur[0] == valeur[1]
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in valeur)):
        _refuser(ou, "deux seuils différents", valeur)
    return tuple(valeur)


def _lire_une_facon(brut, biens, reliefs) -> Facon:
    rang_des_biens = biens.rang
    ou = f"facons.{brut.get('id')}" if isinstance(brut, dict) else "facons"
    if not isinstance(brut, dict) or not _CHAMPS_D_UNE_FACON <= set(brut) <= _CHAMPS_D_UNE_FACON | _CHAMPS_LIBRES:
        _refuser(ou, f"{', '.join(sorted(_CHAMPS_D_UNE_FACON))}, et parmi {', '.join(sorted(_CHAMPS_LIBRES))}", brut)
    for champ in ("id", "nom"):
        if not isinstance(brut[champ], str) or not brut[champ].strip():
            _refuser(f"{ou}.{champ}", "un texte", brut[champ])
    if brut["bien"] not in rang_des_biens:
        _refuser(f"{ou}.bien", f"un de {', '.join(rang_des_biens)}", brut["bien"])
    if brut["sorte"] not in _OFFRES:
        _refuser(f"{ou}.sorte", f"une de {', '.join(_OFFRES)}", brut["sorte"])
    emploie = _table(brut.get("emploie", {}), f"{ou}.emploie", rang_des_biens)
    if brut["bien"] in emploie:
        _refuser(f"{ou}.emploie", "d'autres biens que le sien", brut["emploie"])
    rend = _table(brut.get("rend", {}), f"{ou}.rend", COUVERTS)
    climat = brut.get("climat", {})
    if not isinstance(climat, dict) or set(climat) - set(_CLIMATS):
        _refuser(f"{ou}.climat", f"des clés parmi {', '.join(_CLIMATS)}", climat)
    au_plus = brut.get("au_plus_par_habitant")
    gain = biens.biens[rang_des_biens[brut["bien"]]].prix - sum(biens.biens[rang_des_biens[bien]].prix * kilos for bien, kilos in emploie.items())
    if gain <= 0:
        _refuser(f"{ou}.emploie", "moins que ce que le bien vaut d'ordinaire", brut["emploie"])
    return Facon(
        brut["id"], brut["nom"], rang_des_biens[brut["bien"]], brut["sorte"], gain,
        tuple((rang_des_biens[bien], kilos) for bien, kilos in emploie.items()),
        tuple(float(rend.get(couvert, 0.0)) for couvert in COUVERTS),
        tuple((mesure, *_seuils(bornes, f"{ou}.climat.{mesure}")) for mesure, bornes in climat.items()),
        tuple(_table(brut.get("relief", {}), f"{ou}.relief", reliefs).items()),
        tuple(_table(brut.get("cultes", {}), f"{ou}.cultes").items()),
        _nombre(brut.get("par_habitant", 0.0), f"{ou}.par_habitant"),
        tuple(_table(brut.get("relief_par_habitant", {}), f"{ou}.relief_par_habitant", reliefs).items()),
        None if au_plus is None else _nombre(au_plus, f"{ou}.au_plus_par_habitant"),
        _nombre(brut.get("cote", 0.0), f"{ou}.cote"), _nombre(brut.get("surface", 0.0), f"{ou}.surface"))


def lire_regles(document, biens) -> Regles:
    """Valide un document déjà lu : des façons uniques qui font et emploient des biens connus (`biens` : les règles de
    `sim.biens`) et y gagnent d'ordinaire."""
    rang_des_biens = biens.rang
    reliefs = tuple(_constantes.facteurs_transport_par_relief())
    if not isinstance(document, dict) or set(document) != {"offre", "gouts", "facons"}:
        _refuser("productions", "offre, gouts et facons", sorted(document))
    offre = {}
    for sorte, champs in _OFFRES.items():
        brute = document["offre"].get(sorte)
        if not isinstance(brute, dict) or set(brute) != set(champs):
            _refuser(f"offre.{sorte}", ", ".join(champs), brute)
        offre[sorte] = {champ: _nombre(valeur, f"offre.{sorte}.{champ}") for champ, valeur in brute.items()}
        if offre[sorte]["rien_sous"] >= 1:
            _refuser(f"offre.{sorte}.rien_sous", "une part sous le gain d'ordinaire", offre[sorte]["rien_sous"])
    facons = tuple(_lire_une_facon(brut, biens, reliefs) for brut in document["facons"])
    rang = {facon.id: k for k, facon in enumerate(facons)}
    if len(rang) != len(facons):
        _refuser("facons", "un identifiant par façon", [facon.id for facon in facons])
    gouts = {}
    for bien, brut in document["gouts"].items():
        ou = f"gouts.{bien}"
        if bien not in rang_des_biens or not isinstance(brut, dict) or set(brut) - _CHAMPS_D_UN_GOUT:
            _refuser(ou, f"un bien, et {', '.join(sorted(_CHAMPS_D_UN_GOUT))}", brut)
        if ("facon" in brut) != ("sans" in brut and "avec" in brut) or brut.get("facon", next(iter(rang))) not in rang:
            _refuser(f"{ou}.facon", "une façon, sans et avec, ensemble", brut)
        cote = brut.get("cote", [1, 1])
        if not isinstance(cote, list) or len(cote) != _DEUX_BOUTS:
            _refuser(f"{ou}.cote", "deux nombres : au bord de la mer, puis loin d'elle", cote)
        gouts[rang_des_biens[bien]] = {
            "facon": rang[brut["facon"]] if "facon" in brut else None,
            "sans": _nombre(brut.get("sans", 1), f"{ou}.sans"), "avec": _nombre(brut.get("avec", 1), f"{ou}.avec"),
            "cote": tuple(_nombre(v, f"{ou}.cote") for v in cote), "cultes": _table(brut.get("cultes", {}), f"{ou}.cultes")}
    return Regles(offre, gouts, facons, rang)


@functools.lru_cache(maxsize=None)
def charger_regles() -> Regles:
    """`data/productions.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    from sim import biens
    return lire_regles(lire_toml(_CHEMIN), biens.charger_regles())


def lire_lieux(document, regles, rang_des_biens) -> dict:
    """Valide les lieux : « tonnes » et « facteurs » par façon, « orient » par bien, chacun avec une source du fichier."""
    if document.get("date") != _DATE or set(document) != {"date", "sources", "tonnes", "facteurs", "orient"}:
        _refuser("terroirs", f"date {_DATE}, sources, tonnes, facteurs et orient", sorted(document))
    sources, lus = document["sources"], {}
    for section, connus in (("tonnes", regles.rang), ("facteurs", regles.rang), ("orient", rang_des_biens)):
        lus[section] = {}
        for cle, lignes in document[section].items():
            if cle not in connus:
                _refuser(f"{section}.{cle}", f"une de {', '.join(connus)}", cle)
            for ligne in lignes:
                if not isinstance(ligne, list) or len(ligne) != len(Lieu._fields) or ligne[-1] not in sources:
                    _refuser(f"{section}.{cle}", "un nom, une latitude, une longitude, un nombre et une source du fichier", ligne)
                nombres = [_nombre(valeur, f"{section}.{cle}.{ligne[0]}", -math.inf) for valeur in ligne[1:-1]]
                if nombres[-1] <= 0:
                    _refuser(f"{section}.{cle}.{ligne[0]}", "un nombre strictement positif", ligne)
                lus[section].setdefault(connus[cle], []).append(Lieu(ligne[0], *nombres, ligne[-1]))
    return lus


@functools.lru_cache(maxsize=None)
def charger_lieux() -> dict:
    """`data/terroirs.toml`, lu une fois par processus."""
    from sim import biens
    return lire_lieux(lire_toml(_CHEMIN_DES_LIEUX), charger_regles(), biens.charger_regles().rang)


# --- Ce que la carte donne à une province -----------------------------------------------

def part_du_mois() -> float:
    """La part d'une année que dure un mois du marché."""
    return _constantes.FENETRE_FLUX_TICKS * _constantes.TICK_DURATION_DAYS / _constantes.CALENDAR_DAYS_PER_YEAR


def _entre(valeur, aucun, plein) -> float:
    """De 0 au seuil `aucun` à 1 au seuil `plein`, en ligne droite, dans un sens ou dans l'autre."""
    return min(1.0, max(0.0, (valeur - aucun) / (plein - aucun)))


def _provinces_des_lieux(monde, lieux) -> dict:
    """lieu → la province qui le contient ; une côte que la carte découpe de trop près va à la province la plus proche."""
    from sim.projection import projeter_epsg3035
    from sim.villes import point_dans_geometrie
    boites = []
    for cid in sorted(monde.cells):
        fiche = monde.carte[cid]
        geometrie = fiche["geometry"]
        polygones = geometrie["coordinates"] if geometrie["type"] == "MultiPolygon" else [geometrie["coordinates"]]
        sommets = [point for polygone in polygones for point in polygone[0]]
        xs, ys = [x for x, _y in sommets], [y for _x, y in sommets]
        boites.append((min(xs), max(xs), min(ys), max(ys), cid, fiche))
    trouvees = {}
    for lieu in lieux:
        x, y = (round(v, _constantes.DECIMALES_POINT_METRES) for v in projeter_epsg3035(lieu.latitude, lieu.longitude))
        cid = next((cid for a, b, c, d, cid, fiche in boites
                    if a <= x <= b and c <= y <= d and point_dans_geometrie(x, y, fiche["geometry"])), None)
        if cid is None:
            cid = min((math.dist((x, y), (fiche["centroid"]["x_m"], fiche["centroid"]["y_m"])), cid) for *_b, cid, fiche in boites)[1]
        trouvees[lieu] = cid
    return trouvees


def _par_province(provinces, lieux_par_cle) -> dict:
    """cell_id → {clé → les nombres de ses lieux}."""
    ranges = {}
    for cle, lieux in lieux_par_cle.items():
        for lieu in lieux:
            ranges.setdefault(provinces[lieu], {}).setdefault(cle, []).append(lieu.nombre)
    return ranges


def _cotes_en_km(monde) -> dict:
    cotes = {}
    for arete in monde.adjacency:
        if arete.get("kind") == _KIND_DE_COTE:
            cid = arete["a"] if arete["a"] in monde.cells else arete["b"]
            cotes[cid] = cotes.get(cid, 0.0) + arete["shared_length_m"] / _METRES_PAR_KM
    return cotes


def _aptitude(facon, mesures, relief, culte) -> float:
    """Ce que le climat, le relief et le culte laissent à une façon, dont 1 est la bonne terre."""
    part = math.prod(_entre(mesures[mesure], *seuils) for mesure, *seuils in facon.climat)
    return part * dict(facon.relief).get(relief, 1.0) * dict(facon.cultes).get(culte, 1.0)


def terroirs_du_monde(monde, regles=None, lieux=None) -> dict:
    """cell_id → son `Terroir` : il ne dépend que de la carte figée et de la table des puissances de 1400."""
    from sim import biens as _biens, paysage
    from sim.puissances import charger_table, puissances_depuis_monde
    regles, lieux = charger_regles() if regles is None else regles, charger_lieux() if lieux is None else lieux
    nombre, mois = len(_biens.charger_regles().biens), part_du_mois()
    provinces = _provinces_des_lieux(monde, [lieu for section in lieux.values() for liste in section.values() for lieu in liste])
    tonnes, facteurs, portes = (_par_province(provinces, lieux[section]) for section in ("tonnes", "facteurs", "orient"))
    terres, cotes = paysage.terres_du_monde(monde, charger_table(), puissances_depuis_monde(monde)), _cotes_en_km(monde)
    terroirs = {}
    for cid, terre in terres.items():
        fiche, cote = monde.carte[cid], cotes.get(cid, 0.0)
        mesures = {"ete_c": max(terre.temperatures_c), "hiver_c": min(terre.temperatures_c), "moyenne_c": terre.temperature_moyenne_c,
                   "pluie_mm": terre.pluie_mm_par_an, "eau_mm": terre.pluie_mm_par_an + fiche.get("crue_mm_par_an", 0.0)}
        aptitudes = [_aptitude(facon, mesures, fiche["relief"], terre.culte) for facon in regles.facons]
        par_km2, fixes, par_habitant, au_plus = [], [], [], []
        for rang, facon in enumerate(regles.facons):
            apte = aptitudes[rang] * max(facteurs.get(cid, {}).get(rang, (1.0,)))
            par_km2.append(tuple(kilos * apte * mois for kilos in facon.rend) if apte and any(facon.rend) else None)
            fixes.append(mois * (_KG_PAR_TONNE * math.fsum(tonnes.get(cid, {}).get(rang, ()))
                                 + aptitudes[rang] * facon.cote * cote + facon.surface * monde.cells[cid].area_km2))
            par_habitant.append(mois * dict(facon.relief_par_habitant).get(fiche["relief"], facon.par_habitant))
            au_plus.append(None if facon.au_plus_par_habitant is None else facon.au_plus_par_habitant * mois)
        gouts = [1.0] * nombre
        for bien, gout in regles.gouts.items():
            apte = 0.0 if gout["facon"] is None else _aptitude(
                regles.facons[gout["facon"]], mesures, fiche["relief"], None)
            gouts[bien] = ((gout["sans"] + (gout["avec"] - gout["sans"]) * apte)
                           * gout["cote"][0 if cote > 0 else 1] * gout["cultes"].get(terre.culte, 1.0))
        terroirs[cid] = Terroir(
            terre, tuple(par_km2), tuple(fixes), tuple(par_habitant), tuple(au_plus), tuple(gouts),
            tuple((bien, math.fsum(kilos) * _KG_PAR_TONNE * mois) for bien, kilos in portes.get(cid, {}).items()))
    return terroirs


# --- Ce qu'un mois peut donner ------------------------------------------------------------

def km2_par_couvert(cellule, terre, regles_du_paysage) -> list:
    """Les kilomètres carrés de champs, de prés, de bois et de landes de la province, à la mesure de ses gens."""
    from sim.lieux import surfaces_des_lieux
    from sim.paysage import couvert_du_lieu
    surfaces, totaux = surfaces_des_lieux(cellule.cell_id, cellule.area_km2), [0.0] * len(COUVERTS)
    for lieu in cellule.lieux:
        surface = surfaces[lieu.rang]
        parts = couvert_du_lieu(terre, lieu.population, surface, regles_du_paysage)
        for k, couvert in enumerate(COUVERTS):
            totaux[k] += parts[couvert] * surface
    return totaux


def capacites(cellule, terroir, regles_du_paysage, apports=()) -> list:
    """Les kilos qu'un mois donne par chaque façon quand le bien laisse son gain d'ordinaire ; `apports` : (façon, kilos par
    millier d'habitants et par an) de ce que la province a bâti."""
    gens, couverts = cellule.population, km2_par_couvert(cellule, terroir.terre, regles_du_paysage)
    kilos = []
    for par_km2, fixes, par_habitant, au_plus in zip(terroir.par_km2, terroir.fixes, terroir.par_habitant, terroir.au_plus):
        de_la_terre = 0.0 if par_km2 is None else sum([rend * km2 for rend, km2 in zip(par_km2, couverts)])
        if au_plus is not None and de_la_terre > gens * au_plus:
            de_la_terre = gens * au_plus
        kilos.append(de_la_terre + fixes + gens * par_habitant)
    for facon, par_millier in apports:
        kilos[facon] += par_millier * gens / MILLIER * part_du_mois()
    return kilos


def apports_des_batiments(monde, regles) -> dict:
    """cell_id → `(rang de la façon, kilos par millier d'habitants et par an)` de ce que ses spécialités achevées donnent."""
    from sim import batiments
    return {cid: [(regles.rang[produit.facon], produit.kg_par_millier) for produit in produits]
            for cid, produits in batiments.produits_par_province(monde).items()}


def part_faite(offre, sorte, gain) -> float:
    """Ce qu'on fait de ce qu'on pourrait, selon ce que le bien laisse : `gain` en fois ce qu'il laisse d'ordinaire."""
    regle = offre[sorte]
    if gain <= regle["rien_sous"]:
        return 0.0
    if sorte == METIER:
        return min(regle["au_plus"], math.sqrt(gain))
    if gain < 1:
        return (gain - regle["rien_sous"]) / (1 - regle["rien_sous"])
    return min(regle["au_plus"], 1 + regle["pente_au_dessus"] * (gain - 1))
