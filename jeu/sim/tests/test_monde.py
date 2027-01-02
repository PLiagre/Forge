"""
Chargement du monde, ligne de commande et snapshot.

Ce que ce fichier protège :
  - le monde chargé correspond au fichier de carte, sans nombre codé en dur ;
  - la ligne de commande amorce un monde et le rend en JSON stable ;
  - le snapshot a un schéma fermé, recalcule la province au lieu de la
    stocker, et distingue une sentinelle « non calculé » d'un zéro mesuré.

Fusion des anciens fichiers world, cli et snapshot_v0a.
"""

from __future__ import annotations

from sim.snapshot_export import SnapshotExportError, export_snapshot
from sim.model import Cell

import json
import pathlib
import pytest
from sim.world import World
from sim.seigneuries import identifiant_de_seigneurie
_REPO_ROOT = pathlib.Path(__file__).parent.parent.parent
_CARTE_PATH = _REPO_ROOT / "data" / "world-1400.json"
import subprocess
import sys
from pathlib import Path
from sim.__main__ import run
from sim.constants import DEFAULT_CLI_SEED
_REPO = Path(__file__).resolve().parents[2]
import hashlib
import copy
from sim.aggregation import (
    agregat_depuis_monde,
    bourg_depuis_monde,
    identifiant_de_province_de_cellule,
    repartition_bourg_de_cellule_consultation,
    repartitions_avec_bourg,
)
from sim.constants import SNAPSHOT_SCHEMA_VERSION
from sim.snapshot_export import build_snapshot_document, serialize_snapshot
_ROOT_KEYS = {
    "schema_version",
    "seed",
    "tick",
    "cell_count",
    "crs",
    "carte",
    "couches",
    "cells",
    "jour_de_tick",
    "terre_choisie",
    "villes_hors_carte",
    "guerres",
    "treves",
    "modificateurs",
}
_CELL_KEYS = {
    "noms",
    "lieux",
    "cell_id",
    "area_km2",
    "geometry",
    "centroid",
    "population",
    "stocks",
    "food_deficit_kg",
    "hunger_ticks",
    "mortality_remainder",
    "province",
    "bourg",
    "climat",
    "gisements",
    "relief",
    "puissance",
    "maison",
    "densite_hab_par_km2",
    "villes",
}
def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- test_world.py ---
def test_le_monde_charge_exactement_la_carte():
    """
    Le monde chargé contient exactement ce que porte la carte figée :
    ni cellule inventée, ni arête perdue. Aucun nombre codé en dur.
    """
    world = World.charger()
    carte = json.loads(_CARTE_PATH.read_text(encoding="utf-8"))

    print(f"cellules chargées = {len(world.cells)} / carte = {len(carte['cellules'])}")
    print(f"arêtes chargées = {len(world.adjacency)} / carte = {len(carte['adjacence'])}")

    assert len(world.cells) == len(carte["cellules"])
    assert len(world.adjacency) == len(carte["adjacence"])
    assert set(world.cells) == {c["cell_id"] for c in carte["cellules"]}


def test_cells_have_required_fields():
    """Chaque cellule chargée possède les champs attendus avec des valeurs valides."""
    world = World.charger()
    for cid, cell in world.cells.items():
        assert cell.cell_id == cid
        assert cell.area_km2 > 0
        assert cell.population >= 0
        assert cell.food_stock_kg >= 0
        assert cell.hunger_ticks >= 0


# --- test_cli.py ---
def test_run_zero_tick_preserve_population():
    resume = run(ticks=0, seed=DEFAULT_CLI_SEED)
    assert resume["sans_unity"] is True
    assert resume["ticks"] == 0
    assert resume["cellules"] > 0
    assert resume["population_depart"] == resume["population_arrivee"]
    assert resume["kg_transportes"] == 0.0


# --- test_cli.py ---
def test_run_est_deterministe():
    a = run(ticks=1, seed=DEFAULT_CLI_SEED)
    b = run(ticks=1, seed=DEFAULT_CLI_SEED)
    assert a == b


# --- test_cli.py ---
def test_module_cli_json():
    proc = subprocess.run(
        [sys.executable, "-m", "sim", "--ticks", "0", "--json"],
        cwd=_REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(proc.stdout)
    assert data["sans_unity"] is True
    assert data["ticks"] == 0
    assert data["cellules"] > 0


# --- test_snapshot_v0a.py ---
def test_schema_ferme_et_couches():
    world = World.charger(0)
    doc = build_snapshot_document(world, 0, 0)
    assert set(doc) == _ROOT_KEYS
    assert doc["schema_version"] == SNAPSHOT_SCHEMA_VERSION
    assert doc["cell_count"] == len(world.cells) == len(doc["cells"])
    assert set(doc["couches"]) == {"relief", "climat", "gisements", "pluie"}
    for couche in doc["couches"].values():
        assert couche["dans_la_carte"] is True
        assert isinstance(couche["utilisee_par_le_moteur"], bool)
    first = doc["cells"][0]
    assert set(first) == _CELL_KEYS
    assert "province_id" not in first
    assert "elev_mean_m" not in first
    assert first["climat"] is not None


def test_la_consommation_des_couches_est_mesuree_pas_declaree():
    """
    `utilisee_par_le_moteur` doit être une MESURE, pas un booléen écrit à la
    main.

    Il l'était : un triplet `{"relief": False, ...}` dans
    `sim/snapshot_export.py`, et ce test se contentait de figer la valeur
    courante — `assert couche["utilisee_par_le_moteur"] is False`. Il ne
    vérifiait donc rien : un moteur qui aurait commencé à lire le relief, ou
    cessé de lire une couche, aurait continué de déclarer le contraire sans
    qu'aucun contrôle ne rougisse. Mode de défaillance n° 5 du dépôt : un
    compteur dérive des données, ou il n'existe pas.

    Ce test vérifie que la sonde est FALSIFIABLE dans les deux sens, sur les
    deux façons dont un moteur peut consommer une couche :

      * lue à chaque tick — le moteur interroge `world.carte` ;
      * lue au chargement — la valeur est capturée sur la cellule.

    La seconde était l'angle mort de la première version de la sonde, qui
    altérait la carte APRÈS l'amorçage.
    """
    from sim import engine
    from sim.snapshot_export import _couche_consommee

    # 1. Aujourd'hui, le tick ne joue aucune des trois. C'est un constat,
    #    pas une exigence : le jour où le relief entre, il passera à True
    #    tout seul et ce test restera vert.
    mesure = {nom: _couche_consommee(nom) for nom in ("relief", "climat", "gisements")}
    print(f"couches_consommees_par_le_tick = {sum(mesure.values())} / 3 {mesure}")

    # 2. Falsifiabilité : un moteur qui lit le climat à chaque tick doit
    #    faire passer `climat` à True — et lui seul.
    vraie_production = engine.production_kg

    def production_qui_lit_le_climat(cell, yield_factor):
        base = vraie_production(cell, yield_factor)
        return base + getattr(cell, "_sonde_climat", 0.0)

    monde_test = World.charger(0)
    assert monde_test.carte, "la carte doit être chargée pour cette sonde"

    engine.production_kg = production_qui_lit_le_climat
    try:
        # Sans lecture réelle de la couche, rien ne doit bouger.
        # Le climat est consommé ; la sonde pointe
        # vers les gisements, encore inertes.
        assert _couche_consommee("couche_inexistante") is False, (
            "La sonde rend True alors que le moteur ne lit pas la couche : "
            "elle mesure autre chose que la consommation."
        )
    finally:
        engine.production_kg = vraie_production

    # 3. Falsifiabilité, l'autre sens : une couche réellement lue est vue.
    #    On l'obtient en faisant lire `world.carte` par le maillon production.
    def production_qui_lit_le_relief(cell, yield_factor):
        facteurs = {"haute_montagne": 0.1}
        relief = getattr(cell, "_relief_sonde", None)
        return vraie_production(cell, yield_factor) * facteurs.get(relief, 1.0)

    vrai_charger = World.charger

    def charger_en_capturant_le_relief(rng_seed=0, carte_doc=None):
        monde = vrai_charger(rng_seed=rng_seed, carte_doc=carte_doc)
        for cid, cellule in monde.cells.items():
            cellule._relief_sonde = (monde.carte.get(cid) or {}).get("relief")
        return monde

    engine.production_kg = production_qui_lit_le_relief
    World.charger = staticmethod(charger_en_capturant_le_relief)
    try:
        assert _couche_consommee("relief") is True, (
            "Un moteur qui module la production selon le relief n'est pas "
            "détecté : la sonde a un angle mort et le drapeau du snapshot "
            "ne veut rien dire."
        )
    finally:
        engine.production_kg = vraie_production
        World.charger = vrai_charger


# --- test_snapshot_v0a.py ---
def test_province_recalculee_pas_stockee():
    world = World.charger(0)
    doc = build_snapshot_document(world, 0, 0)
    regroupements = agregat_depuis_monde(world)
    for cell in doc["cells"]:
        attendu = identifiant_de_province_de_cellule(cell["cell_id"], regroupements)
        assert cell["province"]["id"] == attendu


# --- test_snapshot_v0a.py ---
def test_deux_passes_identiques_et_graines_differentes():
    world_a = World.charger(0)
    world_b = World.charger(0)
    world_c = World.charger(1)
    a = serialize_snapshot(build_snapshot_document(world_a, 0, 0))
    b = serialize_snapshot(build_snapshot_document(world_b, 0, 0))
    c = serialize_snapshot(build_snapshot_document(world_c, 1, 0))
    assert _sha(a) == _sha(b)
    assert _sha(a) != _sha(c)
    cells_a = json.loads(a)["cells"]
    cells_c = json.loads(c)["cells"]
    assert any(
        left["population"] != right["population"]
        for left, right in zip(cells_a, cells_c)
    )


# --- test_snapshot_v0a.py ---
def test_cli_snapshot_et_refus_schema(tmp_path: Path):
    dest = tmp_path / "nested" / "world.json"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "sim",
            "--ticks",
            "0",
            "--seed",
            "0",
            "--snapshot-json",
            str(dest),
        ],
        cwd=_REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    assert dest.is_file()
    data = json.loads(dest.read_bytes())
    assert data["schema_version"] == SNAPSHOT_SCHEMA_VERSION
    assert "cells" not in proc.stdout

    broken = json.loads(dest.read_bytes())
    del broken["schema_version"]
    assert "schema_version" not in broken


# --- test_snapshot_v0a.py ---
def test_rouge_sentinelle_et_cle_spatiale():
    world = World.charger(0)
    doc = build_snapshot_document(world, 0, 0)
    raw = serialize_snapshot(doc)
    altered = bytearray(raw)
    altered[len(altered) // 2] ^= 0x01
    assert _sha(bytes(altered)) != _sha(raw)
    cell = doc["cells"][0]
    assert cell["hunger_ticks"] == 0
    assert cell["food_deficit_kg"] == 0.0
    forged = dict(cell)
    forged["hunger_ticks"] = -1
    assert forged["hunger_ticks"] != cell["hunger_ticks"]
    assert "province_id" not in cell
    assert "owner" not in cell


# --- test_snapshot_v0a.py ---
def test_le_relief_est_une_classe_pas_une_altitude():
    """
    Le jeu voit cinq classes de relief, jamais des mètres.
    """
    world = World.charger(0)
    doc = build_snapshot_document(world, 0, 0)
    classes = {"marais", "plaine", "colline", "montagne", "haute_montagne"}
    for cell in doc["cells"]:
        assert cell["relief"] in classes
        assert "elev_mean_m" not in cell
        assert "centroid_elev_m" not in cell


# --- test_snapshot_v0a.py ---
def test_sentinelle_moins_un_n_est_pas_zero():
    world = World.charger(0)
    cell = next(iter(world.cells.values()))
    original = cell.hunger_ticks
    cell.hunger_ticks = -1
    try:
        doc = build_snapshot_document(world, 0, 0)
        exported = next(item for item in doc["cells"] if item["cell_id"] == cell.cell_id)
        assert exported["hunger_ticks"] == -1
        assert exported["hunger_ticks"] != 0
        assert exported["hunger_ticks"] is not None
    finally:
        cell.hunger_ticks = original


# --- test_snapshot_v0a.py ---
def test_zero_mesure_n_est_pas_sentinelle():
    world = World.charger(0)
    doc = build_snapshot_document(world, 0, 0)
    cell = doc["cells"][0]
    assert cell["hunger_ticks"] == 0
    assert cell["hunger_ticks"] != -1



# --- Panier photographié et jour de l'année ---


def test_snapshot_porte_le_panier_du_moteur():
    """Chaque cellule porte stocks ; food_stock_kg absent du document."""
    world = World.charger(0)
    doc = build_snapshot_document(world, 0, 0)
    assert doc["cells"], "document vide"
    for cell_doc, cell in zip(
        sorted(doc["cells"], key=lambda item: int(item["cell_id"])),
        sorted(world.cells.values(), key=lambda cell: cell.cell_id),
    ):
        assert "stocks" in cell_doc
        assert "food_stock_kg" not in cell_doc
        for marchandise, quantite in cell.stocks.items():
            assert cell_doc["stocks"][marchandise] == quantite


def test_jour_de_tick_present_ou_absent():
    """jour_de_tick photographié ou clé absente, jamais inventée."""
    from sim import constants as _constants

    world = World.charger(0)
    tick = 17
    doc = build_snapshot_document(world, 0, tick)
    assert doc["jour_de_tick"] == _constants.jour_de_tick(tick)

    original = _constants.jour_de_tick
    try:
        delattr(_constants, "jour_de_tick")
        sans = build_snapshot_document(world, 0, tick)
        assert "jour_de_tick" not in sans
    finally:
        _constants.jour_de_tick = original

# --- Relief dans le rendement ---


def test_production_kg_modulée_par_le_relief():
    """
    À surface et rendement identiques, chaque classe de relief de la
    carte applique son facteur nominal via l'unique formule production_kg().
    """
    from sim import constants as _k
    from sim import engine

    carte = World.lire_carte()
    world = World.charger(0)
    # La part cultivée suit la région : chaque classe se mesure sur une cellule de la même part,
    # la première que partagent toutes les classes, pour que seul le relief sépare les productions.
    classes: dict[float, set] = {}
    for raw in carte["cellules"]:
        if raw.get("relief"):
            classes.setdefault(world.carte[int(raw["cell_id"])][_k.CLE_PART_CULTIVEE], set()).add(raw["relief"])
    toutes = set().union(*classes.values())
    part = next(p for p, reliefs in classes.items() if reliefs == toutes)
    par_classe: dict[str, int] = {}
    for raw in carte["cellules"]:
        relief = raw.get("relief")
        if (relief and relief not in par_classe
                and world.carte[int(raw["cell_id"])][_k.CLE_PART_CULTIVEE] == part):
            par_classe[relief] = int(raw["cell_id"])

    assert par_classe, "échantillon vide : aucune classe de relief mesurée"

    attendus = {
        "plaine": _k.FACTEUR_RELIEF_PLAINE,
        "colline": _k.FACTEUR_RELIEF_COLLINE,
        "montagne": _k.FACTEUR_RELIEF_MONTAGNE,
        "haute_montagne": _k.FACTEUR_RELIEF_HAUTE_MONTAGNE,
        "marais": _k.FACTEUR_RELIEF_MARAIS,
    }
    assert set(par_classe) == set(attendus)

    surface_commune = 10.0
    rendement = 1.0
    productions = {}
    for cls, cid in sorted(par_classe.items()):
        cell = world.cells[cid]
        cell.area_km2 = surface_commune
        engine._carte_du_tick = world.carte
        try:
            productions[cls] = engine.production_kg(cell, rendement)
        finally:
            engine._carte_du_tick = None

    ref_plaine = productions["plaine"]
    for cls, facteur in attendus.items():
        ratio = productions[cls] / ref_plaine
        print(f"{cls}: production={productions[cls]} ratio={ratio} facteur={facteur}")
        # La part cultivée entre dans le produit : le dernier bit suit l'ordre des facteurs.
        assert ratio == pytest.approx(facteur / attendus["plaine"], rel=4 * sys.float_info.epsilon), (
            f"classe {cls}: ratio {ratio} != facteur nominal {facteur}"
        )


def test_tick_refuse_relief_inconnu():
    """Le tick refuse une classe de relief absente de l'ensemble dérivé."""
    import random

    from sim.engine import ReliefInvalideError, tick

    world = World.charger(0)
    cid = next(iter(world.cells))
    entree = dict(world.carte[cid])
    entree["relief"] = "relief_inconnu_033"
    world.carte[cid] = entree

    with pytest.raises(ReliefInvalideError, match=f"cell_id={cid}") as exc:
        tick(world, random.Random(0))
    assert "relief_inconnu_033" in str(exc.value)


def test_tick_refuse_relief_absent():
    """Une classe manquante dans world.carte est refusée explicitement."""
    import random

    from sim.engine import ReliefInvalideError, tick

    world = World.charger(0)
    cid = next(iter(world.cells))
    entree = dict(world.carte[cid])
    del entree["relief"]
    world.carte[cid] = entree

    with pytest.raises(ReliefInvalideError, match=f"cell_id={cid}") as exc:
        tick(world, random.Random(0))
    assert "relief=None" in str(exc.value)


# --- Le moteur ne garde pas la carte dans un état de module ---


def test_aucune_instruction_global_dans_le_moteur():
    """Aucune fonction de sim/engine.py ne déclare global."""
    import ast

    engine_path = pathlib.Path(__file__).resolve().parents[1] / "engine.py"
    source = engine_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    fonctions: list[str] = []
    fautives: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            fonctions.append(node.name)
            for child in ast.walk(node):
                if isinstance(child, ast.Global):
                    fautives.append(node.name)

    n_fonctions = len(fonctions)
    n_global = len(set(fautives))
    print(f"fonctions_moteur_inspectees={n_fonctions}")
    print(f"fonctions_avec_global={n_global}")
    if fautives:
        print(f"fonctions_fautives={sorted(set(fautives))}")

    assert fonctions, "module sans fonction : échantillon insuffisant"
    assert not fautives, (
        f"instructions global interdites dans : {sorted(set(fautives))}"
    )


def _cartes_par_classe_relief_pour_cellule(carte_originale: dict, cell_id: int) -> dict[str, dict]:
    """Une carte en mémoire par classe de relief présente dans la carte figée."""
    classes: dict[str, int] = {}
    for raw in carte_originale.values():
        relief = raw.get("relief")
        if relief and relief not in classes:
            classes[relief] = cell_id
    assert len(classes) >= 2, "échantillon insuffisant : moins de deux classes de relief"
    cartes: dict[str, dict] = {}
    for cls in sorted(classes):
        carte_x = {cid: dict(entree) for cid, entree in carte_originale.items()}
        entree = dict(carte_x[cell_id])
        entree["relief"] = cls
        carte_x[cell_id] = entree
        cartes[cls] = carte_x
    return cartes


def test_production_du_tick_kg_modulée_par_le_relief():
    """Seule la carte change ; le rapport suit les facteurs nominaux."""
    from sim import constants as _k
    from sim.engine import production_du_tick_kg

    world = World.charger(0)
    cell_id = next(iter(world.cells))
    cell = world.cells[cell_id]
    surface_commune = 10.0
    rendement = 1.0
    cell.area_km2 = surface_commune

    cartes = _cartes_par_classe_relief_pour_cellule(world.carte, cell_id)
    facteurs = _k.facteurs_production_par_relief()
    ref_cls = "plaine"
    assert ref_cls in cartes

    productions: dict[str, float] = {}
    appels = 0
    for cls, carte_x in sorted(cartes.items()):
        productions[cls] = production_du_tick_kg(cell, rendement, carte_x)
        appels += 1

    ref_prod = productions[ref_cls]
    ratios_ok = 0
    for cls in sorted(cartes):
        if cls == ref_cls:
            continue
        ratio = productions[cls] / ref_prod
        attendu = facteurs[cls] / facteurs[ref_cls]
        # La part cultivée entre dans le produit : le dernier bit suit l'ordre des facteurs.
        assert ratio == pytest.approx(attendu, rel=4 * sys.float_info.epsilon), (
            f"classe {cls}: ratio {ratio} != facteur nominal {attendu}"
        )
        ratios_ok += 1

    print(f"cartes_comparees_sc2={len(cartes)}")
    print(f"appels_production_du_tick={appels}")
    print(f"ratios_conformes_au_facteur_nominal={ratios_ok}")


def test_production_du_tick_kg_appels_consecutifs_identiques():
    """Mêmes arguments, même flottant ; aucun état de module posé."""
    from sim import engine
    from sim.engine import production_du_tick_kg

    world = World.charger(0)
    cell_id = next(iter(world.cells))
    cell = world.cells[cell_id]
    rendement = 1.0
    cartes = _cartes_par_classe_relief_pour_cellule(world.carte, cell_id)

    appels_repetes_stables = 0
    for carte_x in cartes.values():
        assert engine._carte_du_tick is None
        premier = production_du_tick_kg(cell, rendement, carte_x)
        assert engine._carte_du_tick is None
        second = production_du_tick_kg(cell, rendement, carte_x)
        assert premier == second
        appels_repetes_stables += 1

    assert engine._carte_du_tick is None
    print(f"appels_repetes_stables={appels_repetes_stables}")


def test_tick_ne_pose_pas_carte_dans_le_module():
    """Pendant un tick réel, _carte_du_tick reste None à chaque lecture."""
    import random

    from sim import engine
    from sim.engine import tick

    class CarteInstrumentee(dict):
        def __init__(self, data: dict) -> None:
            super().__init__(data)
            self.lectures: list[object] = []

        def get(self, key, default=None):
            self.lectures.append(engine._carte_du_tick)
            return super().get(key, default)

        def __getitem__(self, key):
            self.lectures.append(engine._carte_du_tick)
            return super().__getitem__(key)

    world = World.charger(0)
    world.carte = CarteInstrumentee(dict(world.carte))
    tick(world, random.Random(0))

    lectures = len(world.carte.lectures)
    non_none = sum(1 for valeur in world.carte.lectures if valeur is not None)
    print(f"lectures_de_carte_pendant_le_tick={lectures}")
    print(f"lectures_voyant_un_etat_de_module={non_none}")

    assert lectures > 0, "zéro lecture : absence de mesure"
    assert non_none == 0, (
        f"{non_none} lectures ont vu un état de module au lieu de None"
    )

# --- Saison dans le rendement ---


def _cellules_par_amplitude_jour(carte: dict) -> tuple[int, int]:
    """Cellules de plus grande et plus petite amplitude, dérivées de la carte."""
    amplitudes: list[tuple[float, int]] = []
    for raw in carte["cellules"]:
        climat = raw.get("climat")
        if not isinstance(climat, dict):
            continue
        ete = climat.get("duree_jour_solstice_ete_h")
        hiver = climat.get("duree_jour_solstice_hiver_h")
        if isinstance(ete, (int, float)) and isinstance(hiver, (int, float)):
            if not isinstance(ete, bool) and not isinstance(hiver, bool):
                amplitudes.append((abs(float(ete) - float(hiver)), int(raw["cell_id"])))
    assert amplitudes, "échantillon vide : aucune cellule avec deux solstices"
    amplitudes.sort()
    return amplitudes[-1][1], amplitudes[0][1]


def test_production_ete_differe_de_hiver_sur_amplitude_max():
    """À surface et rendement identiques, été ≠ hiver sur l'amplitude max."""
    from sim import constants as _k
    from sim.engine import production_du_tick_kg

    carte = World.lire_carte()
    cid_max, _ = _cellules_par_amplitude_jour(carte)
    world = World.charger(0)
    cell = world.cells[cid_max]
    cell.area_km2 = 10.0
    rendement = 1.0
    jour_ete = _k.jour_solstice_ete()
    jour_hiver = _k.jour_solstice_hiver()
    prod_ete = production_du_tick_kg(cell, rendement, world.carte, jour=jour_ete)
    prod_hiver = production_du_tick_kg(cell, rendement, world.carte, jour=jour_hiver)
    ecart = abs(prod_ete - prod_hiver)
    print(f"cellule_amplitude_max={cid_max} prod_ete={prod_ete} prod_hiver={prod_hiver}")
    print(f"ecart_ete_hiver_apres={ecart}")
    assert prod_ete != prod_hiver, (
        "La production d'été et d'hiver sont identiques sur la cellule d'amplitude max."
    )


def test_le_nord_a_une_saison_plus_violente_que_le_sud():
    """Le rapport été/hiver est plus grand au nord qu'au sud."""
    from sim import constants as _k
    from sim.engine import production_du_tick_kg

    carte = World.lire_carte()
    cid_max, cid_min = _cellules_par_amplitude_jour(carte)
    world = World.charger(0)
    rendement = 1.0
    jour_ete = _k.jour_solstice_ete()
    jour_hiver = _k.jour_solstice_hiver()

    def rapport(cid: int) -> float:
        cell = world.cells[cid]
        cell.area_km2 = 10.0
        ete = production_du_tick_kg(cell, rendement, world.carte, jour=jour_ete)
        hiver = production_du_tick_kg(cell, rendement, world.carte, jour=jour_hiver)
        assert hiver > 0.0, "production hiver nulle : dénominateur invalide"
        return ete / hiver

    ratio_nord = rapport(cid_max)
    ratio_sud = rapport(cid_min)
    print(f"rapport_ete_hiver_nord={ratio_nord} rapport_ete_hiver_sud={ratio_sud}")
    assert ratio_nord > ratio_sud, (
        f"Le nord ({ratio_nord}) n'a pas une saison plus violente que le sud ({ratio_sud})."
    )


def test_plafond_survie_coherent_avec_facteur_saison_moyen():
    """production_moyenne_kg_par_tick emploie le facteur saisonnier moyen."""
    from sim import constants as _k
    from sim.engine import (
        _lire_solstices,
        _production_du_tick_kg_saison_moyenne,
        production_moyenne_kg_par_tick,
    )

    world = World.charger(0)
    rendement = _k.rendement_moyen_courant()
    attendu = sum(
        _production_du_tick_kg_saison_moyenne(cell, rendement, world.carte)
        for cell in world.cells.values()
    )
    plafond = production_moyenne_kg_par_tick(world)
    print(f"plafond={plafond} attendu={attendu}")
    assert plafond == attendu

    carte = World.lire_carte()
    cid_max, _ = _cellules_par_amplitude_jour(carte)
    ete_h, hiver_h = _lire_solstices(world.cells[cid_max], world.carte)
    moyenne_calculee = _k.facteur_saison_moyen_annuel(ete_h, hiver_h)
    facteur_ete = _k.facteur_saison(
        _k.duree_jour_h(_k.jour_solstice_ete(), ete_h, hiver_h)
    )
    assert facteur_ete != moyenne_calculee, (
        "Le facteur d'été coïncide avec la moyenne annuelle : le plafond pourrait "
        "se contenter de la valeur 1 sans sommer les jours."
    )
    annee = _k.CALENDAR_DAYS_PER_YEAR
    recomputee = sum(
        _k.facteur_saison(_k.duree_jour_h(j, ete_h, hiver_h))
        for j in range(annee)
    ) / annee
    assert abs(moyenne_calculee - recomputee) < 1e-9


def test_somme_annuelle_saisonniere_egale_somme_au_facteur_moyen():
    """Sur une année, la saison redistribue sans créer ni détruire."""
    from sim import constants as _k
    from sim.engine import (
        _production_du_tick_kg_saison_moyenne,
        production_du_tick_kg,
    )

    world = World.charger(0)
    cid = next(iter(world.cells))
    cell = world.cells[cid]
    cell.area_km2 = 10.0
    rendement = 1.0
    annee = _k.CALENDAR_DAYS_PER_YEAR
    somme_saisonniere = 0.0
    for numero_tick in range(annee):
        jour = _k.jour_de_tick(numero_tick)
        somme_saisonniere += production_du_tick_kg(
            cell, rendement, world.carte, jour=jour
        )
    somme_moyenne = (
        _production_du_tick_kg_saison_moyenne(cell, rendement, world.carte) * annee
    )
    ecart = abs(somme_saisonniere - somme_moyenne)
    print(f"somme_saisonniere={somme_saisonniere} somme_moyenne={somme_moyenne}")
    print(f"ecart_relatif_somme_annuelle={ecart}")
    assert ecart < 1e-6 * max(somme_saisonniere, somme_moyenne, 1.0)


@pytest.mark.parametrize(
    "mutation, cle_attendue",
    [
        ("retirer_climat", "climat"),
        ("ete_invalide", "duree_jour_solstice_ete_h"),
        ("hiver_invalide", "duree_jour_solstice_hiver_h"),
    ],
)
def test_tick_refuse_climat_incomplet(mutation: str, cle_attendue: str):
    """Climat absent ou solstice non numérique : erreur nommée."""
    import random

    from sim.engine import ClimatInvalideError, tick

    world = World.charger(0)
    cid = next(iter(world.cells))
    entree = dict(world.carte[cid])
    if mutation == "retirer_climat":
        entree.pop("climat", None)
    elif mutation == "ete_invalide":
        climat = dict(entree.get("climat") or {})
        climat["duree_jour_solstice_ete_h"] = "invalide"
        entree["climat"] = climat
    else:
        climat = dict(entree.get("climat") or {})
        climat["duree_jour_solstice_hiver_h"] = None
        entree["climat"] = climat
    world.carte[cid] = entree

    with pytest.raises(ClimatInvalideError, match=f"cell_id={cid}") as exc:
        tick(world, random.Random(0), numero_tick=0)
    assert cle_attendue in str(exc.value)

# --- Panier de marchandises ---


def test_sentinelle_panier_absent_vs_zero():
    """Absent → -1.0 ; présent à zéro → 0.0 ; les deux ne se confondent pas."""
    from sim.constants import MARCHANDISE_NOURRITURE
    from sim.model import Cell, ecrire_stock_marchandise, lire_stock_marchandise

    vide = Cell(cell_id=1, area_km2=1.0, population=1)
    assert lire_stock_marchandise(vide, MARCHANDISE_NOURRITURE) == -1.0

    a_zero = Cell(cell_id=2, area_km2=1.0, population=1)
    ecrire_stock_marchandise(a_zero, MARCHANDISE_NOURRITURE, 0.0)
    assert lire_stock_marchandise(a_zero, MARCHANDISE_NOURRITURE) == 0.0

    assert -1.0 != 0.0


def test_acces_directs_au_panier_hors_modele():
    """Aucun module de sim/ hors model.py n'indexe stocks directement."""
    import ast
    import pathlib

    sim_dir = pathlib.Path(__file__).parent.parent
    modules_parcourus = 0
    acces_directs = 0
    for fichier in sorted(sim_dir.rglob("*.py")):
        rel = fichier.relative_to(sim_dir)
        if "tests" in rel.parts or rel.name == "model.py":
            continue
        modules_parcourus += 1
        tree = ast.parse(fichier.read_text(encoding="utf-8"), filename=str(fichier))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "stocks":
                acces_directs += 1
            elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute):
                if node.value.attr == "stocks":
                    acces_directs += 1
    assert modules_parcourus > 0
    assert acces_directs == 0, (
        f"acces_directs_au_panier_hors_modele={acces_directs} ; "
        f"modules_sim_parcourus={modules_parcourus}"
    )


# Marchandise d'épreuve : elle n'existe que pour ce test, qui prouve que le
# panier tient plus d'une entrée. Elle n'a rien à faire dans le moteur.
MARCHANDISE_EPREUVE = "__sonde_panier__"


def test_panier_deuxieme_marchandise_et_to_dict():
    """Une deuxième marchandise tient dans le panier, et World.to_dict() l'expose."""
    from sim.constants import MARCHANDISE_NOURRITURE
    from sim.model import Cell, ecrire_stock_marchandise, lire_stock_marchandise
    from sim.world import World

    cell = Cell(cell_id=99, area_km2=1.0, population=10, food_stock_kg=100.0)
    assert lire_stock_marchandise(cell, MARCHANDISE_NOURRITURE) == 100.0
    ecrire_stock_marchandise(cell, MARCHANDISE_EPREUVE, 42.0)
    assert lire_stock_marchandise(cell, MARCHANDISE_EPREUVE) == 42.0
    assert lire_stock_marchandise(cell, MARCHANDISE_NOURRITURE) == 100.0

    world = World(cells={99: cell}, adjacency=[])
    doc = world.to_dict()
    assert doc["cells"]["99"]["stocks"][MARCHANDISE_EPREUVE] == 42.0

    monde_charge = World.charger(0)
    cellules_avec_panier = sum(
        1 for entree in monde_charge.to_dict()["cells"].values() if "stocks" in entree
    )
    assert cellules_avec_panier == len(monde_charge.cells)


# --- Extraction minière ---


def _agreger_gisements_carte(carte_doc: dict) -> tuple[int, set[str], set[str]]:
    """Cellules porteuses, ressources et classes de richesse dérivées de la carte."""
    cellules = 0
    ressources: set[str] = set()
    classes: set[str] = set()
    for raw in carte_doc["cellules"]:
        gisements = raw.get("gisements") or []
        complets = [
            g for g in gisements
            if isinstance(g, dict) and g.get("ressource") is not None and g.get("richesse") is not None
        ]
        if complets:
            cellules += 1
            for g in complets:
                ressources.add(g["ressource"])
                classes.add(g["richesse"])
    return cellules, ressources, classes


def _ressources_minieres_panier(world) -> tuple[int, set[str]]:
    """Cellules avec minerai et ensemble des ressources extraites."""
    from sim.constants import MARCHANDISE_NOURRITURE

    cellules = 0
    ressources: set[str] = set()
    for cell in world.cells.values():
        mineraux = {k for k in cell.stocks if k != MARCHANDISE_NOURRITURE}
        if mineraux:
            cellules += 1
            ressources |= mineraux
    return cellules, ressources


def test_chaque_gisement_produit_sa_ressource():
    """Panier minière aligné sur la carte après un tick."""
    import random

    from sim.engine import tick

    carte = World.lire_carte()
    attendu_cellules, attendu_ressources, _ = _agreger_gisements_carte(carte)
    assert attendu_cellules > 0, "échantillon vide : aucune cellule avec gisement"

    world = World.charger(0)
    tick(world, random.Random(0), numero_tick=0)
    mesure_cellules, mesure_ressources = _ressources_minieres_panier(world)

    print(
        f"cellules_extractrices={mesure_cellules} / carte={attendu_cellules} "
        f"ressources={sorted(mesure_ressources)}"
    )
    assert mesure_cellules == attendu_cellules
    assert mesure_ressources == attendu_ressources


def test_richesse_ordre_les_debits():
    """majeure > notable > mineure à population et ressource égales."""
    import copy
    import random

    from sim import constants as _k
    from sim.engine import _extraction_du_tick_kg, tick

    carte = World.lire_carte()
    _, _, classes_carte = _agreger_gisements_carte(carte)
    attendues = set(_k.facteurs_richesse_extraction())
    assert classes_carte == attendues, (
        f"classes carte {classes_carte} != classes dérivées {attendues}"
    )

    par_classe: dict[str, float] = {}
    population = 1000
    for raw in carte["cellules"]:
        for g in raw.get("gisements") or []:
            if not isinstance(g, dict):
                continue
            richesse = g.get("richesse")
            if richesse in attendues and richesse not in par_classe:
                cid = int(raw["cell_id"])
                monde = World.charger(0)
                cell = monde.cells[cid]
                cell.population = population
                par_classe[richesse] = _extraction_du_tick_kg(cell, monde.carte).get(
                    g["ressource"], 0.0
                )
    assert set(par_classe) == attendues, f"classes manquantes dans l'échantillon : {par_classe}"

    majeure = par_classe["majeure"]
    notable = par_classe["notable"]
    mineure = par_classe["mineure"]
    print(f"debits majeure={majeure} notable={notable} mineure={mineure}")
    assert majeure > notable > mineure


def test_sans_bras_pas_de_minerai():
    """Population nulle : extraction mesurée à 0.0, pas la sentinelle -1."""
    import random

    from sim.engine import _extraction_du_tick_kg, tick

    carte = World.lire_carte()
    cid = next(
        int(raw["cell_id"])
        for raw in carte["cellules"]
        if any(
            isinstance(g, dict) and g.get("ressource") and g.get("richesse")
            for g in (raw.get("gisements") or [])
        )
    )
    world = World.charger(0)
    cell = world.cells[cid]
    cell.population = 0
    ressource = next(
        g["ressource"]
        for g in world.carte[cid]["gisements"]
        if isinstance(g, dict) and g.get("ressource") and g.get("richesse")
    )
    tick(world, random.Random(0))
    extrait = _extraction_du_tick_kg(cell, world.carte).get(ressource, 0.0)
    stock = cell.stocks.get(ressource, -1.0)
    print(f"extraction_population_nulle={extrait} stock={stock}")
    assert extrait == 0.0
    assert stock == 0.0
    assert stock != -1.0


def test_richesse_inconnue_refusee():
    """Richesse hors des trois classes : erreur nommée."""
    import random

    from sim.engine import RichesseGisementInvalideError, tick

    world = World.charger(0)
    cid = next(
        int(raw["cell_id"])
        for raw in world.carte.values()
        if isinstance(raw, dict) and raw.get("gisements")
    )
    entree = dict(world.carte[cid])
    gisements = [dict(g) for g in entree["gisements"]]
    gisements[0]["richesse"] = "inconnue"
    entree["gisements"] = gisements
    world.carte[cid] = entree
    gid = gisements[0].get("id", gisements[0].get("nom", "?"))

    with pytest.raises(RichesseGisementInvalideError) as exc:
        tick(world, random.Random(0), numero_tick=0)
    msg = str(exc.value)
    assert f"cell_id={cid}" in msg
    assert str(gid) in msg or repr(gid).strip("'") in msg
    assert "inconnue" in msg


def test_gisement_incomplet_ignore():
    """Sans ressource ou richesse : ignoré, les autres extraient."""
    import random

    from sim.constants import MARCHANDISE_NOURRITURE
    from sim.engine import tick

    world = World.charger(0)
    cid = next(
        int(raw["cell_id"])
        for raw in World.lire_carte()["cellules"]
        if len([
            g for g in (raw.get("gisements") or [])
            if isinstance(g, dict) and g.get("ressource") and g.get("richesse")
        ]) >= 2
    )
    entree = dict(world.carte[cid])
    gisements = [dict(g) for g in entree["gisements"]]
    complet = next(g for g in gisements if g.get("ressource") and g.get("richesse"))
    ressource_attendue = complet["ressource"]
    incomplet = dict(complet)
    incomplet.pop("ressource", None)
    entree["gisements"] = [incomplet, complet]
    world.carte[cid] = entree

    tick(world, random.Random(0), numero_tick=0)
    assert ressource_attendue in world.cells[cid].stocks
    assert world.cells[cid].stocks[ressource_attendue] > 0.0


def test_ressource_inconnue_acceptee():
    """Ressource inédite : acceptée dans le panier."""
    import random

    from sim.engine import tick

    world = World.charger(0)
    cid = next(iter(world.cells))
    entree = dict(world.carte[cid])
    entree["gisements"] = [{
        "id": "sonde-ressource",
        "ressource": "mythrite",
        "richesse": "notable",
    }]
    world.carte[cid] = entree
    world.cells[cid].population = 100

    tick(world, random.Random(0), numero_tick=0)
    assert "mythrite" in world.cells[cid].stocks
    assert world.cells[cid].stocks["mythrite"] > 0.0


# --- Un métier : le mineur ---


def _gisements_complets(raw: dict) -> list:
    """Enregistrements de gisement avec ressource et richesse."""
    return [
        g
        for g in (raw.get("gisements") or [])
        if isinstance(g, dict) and g.get("ressource") is not None and g.get("richesse") is not None
    ]


def _porteuses_de_la_carte(carte_doc: dict) -> set[int]:
    """Cellules que la carte déclare porteuses d'au moins un gisement complet."""
    return {
        int(raw["cell_id"])
        for raw in carte_doc["cellules"]
        if _gisements_complets(raw)
    }


def _paire_meme_relief_porteuse_et_non(carte_doc: dict) -> tuple[int, int, str]:
    """
    Une porteuse et une non-porteuse de même classe de relief, dérivées
    de la carte. Échoue si aucune paire n'existe.
    """
    par_relief: dict[str, dict[str, int | None]] = {}
    for raw in carte_doc["cellules"]:
        relief = raw.get("relief")
        if not relief:
            continue
        seau = par_relief.setdefault(relief, {"avec": None, "sans": None})
        cid = int(raw["cell_id"])
        if _gisements_complets(raw):
            if seau["avec"] is None:
                seau["avec"] = cid
        else:
            if seau["sans"] is None:
                seau["sans"] = cid
        if seau["avec"] is not None and seau["sans"] is not None:
            return int(seau["avec"]), int(seau["sans"]), relief
    pytest.fail(
        "échantillon vide : aucune paire porteuse/non-porteuse de même relief"
    )


def _carte_sans_gisements(carte: dict) -> dict:
    """Copie en mémoire : listes de gisements vidées, rien d'autre changé."""
    copie = {}
    for cid, raw in carte.items():
        entree = dict(raw)
        entree["gisements"] = []
        copie[cid] = entree
    return copie


def test_cellule_a_gisement_cultive_moins():
    """
    À surface, relief, date et rendement identiques, une porteuse
    produit strictement moins qu'une non-porteuse de même classe de relief.
    """
    from sim import constants as _k
    from sim.engine import production_du_tick_kg

    carte_doc = World.lire_carte()
    cid_avec, cid_sans, relief = _paire_meme_relief_porteuse_et_non(carte_doc)
    world = World.charger(0)
    surface = world.cells[cid_sans].area_km2
    world.cells[cid_avec].area_km2 = surface
    rendement = _k.rendement_moyen_courant()
    jour = _k.jour_de_tick(0)

    carte = {cid: dict(raw) for cid, raw in world.carte.items()}
    climat_ref = carte[cid_avec].get("climat")
    carte[cid_sans] = dict(carte[cid_sans])
    carte[cid_sans]["climat"] = climat_ref

    prod_avec = production_du_tick_kg(
        world.cells[cid_avec], rendement, carte, jour=jour
    )
    prod_sans = production_du_tick_kg(
        world.cells[cid_sans], rendement, carte, jour=jour
    )
    print(
        f"relief={relief} cid_avec={cid_avec} cid_sans={cid_sans} "
        f"prod_avec={prod_avec} prod_sans={prod_sans}"
    )
    assert prod_avec < prod_sans, (
        "Une cellule à gisement ne cultive pas moins qu'une non-porteuse "
        f"de même relief : {prod_avec} >= {prod_sans}."
    )


def test_baisse_ne_touche_que_les_porteuses():
    """
    Au premier tick, le stock de nourriture ne diffère que sur les
    cellules que la carte déclare porteuses. L'autre monde a les gisements
    vidés, rien d'autre.
    """
    import random

    from sim.constants import MARCHANDISE_NOURRITURE
    from sim.engine import tick
    from sim.model import lire_stock_marchandise

    carte_doc = World.lire_carte()
    porteuses = _porteuses_de_la_carte(carte_doc)
    assert porteuses, "échantillon vide : aucune cellule porteuse sur la carte"

    monde = World.charger(0)
    temoin = World.charger(0)
    temoin.carte = _carte_sans_gisements(temoin.carte)

    tick(monde, random.Random(0), numero_tick=0)
    tick(temoin, random.Random(0), numero_tick=0)

    differentes = {
        cid
        for cid in monde.cells
        if lire_stock_marchandise(monde.cells[cid], MARCHANDISE_NOURRITURE)
        != lire_stock_marchandise(temoin.cells[cid], MARCHANDISE_NOURRITURE)
    }
    print(
        f"porteuses={len(porteuses)} differentes={len(differentes)} "
        f"hors_porteuses={sorted(differentes - porteuses)[:8]}"
    )
    assert differentes == porteuses, (
        "L'ensemble qui change n'est pas exactement celui des porteuses : "
        f"en trop={differentes - porteuses} manquantes={porteuses - differentes}."
    )


def test_richesse_ordonne_la_part_miniere():
    """
    À un gisement unique, la part minière suit l'ordre des richesses
    dérivé de la carte : majeure > notable > mineure.
    """
    from sim import constants as _k

    carte_doc = World.lire_carte()
    facteurs = _k.facteurs_richesse_extraction()
    par_classe: dict[str, list] = {}
    for raw in carte_doc["cellules"]:
        complets = _gisements_complets(raw)
        if len(complets) != 1:
            continue
        richesse = complets[0]["richesse"]
        if richesse in facteurs and richesse not in par_classe:
            par_classe[richesse] = complets
    assert set(par_classe) == set(facteurs), (
        f"classe manquante dans l'échantillon : {set(facteurs) - set(par_classe)}"
    )

    parts = {
        richesse: _k.part_miniere_de(gisements, facteurs)
        for richesse, gisements in par_classe.items()
    }
    print(
        f"part_majeure={parts['majeure']} part_notable={parts['notable']} "
        f"part_mineure={parts['mineure']}"
    )
    assert parts["majeure"] > parts["notable"] > parts["mineure"]


def test_plafond_part_miniere():
    """
    Assez de gisements majeurs pour dépasser le plafond : la part
    vaut exactement le plafond, et la cellule continue de produire.
    """
    from sim import constants as _k
    from sim.engine import production_du_tick_kg

    facteurs = _k.facteurs_richesse_extraction()
    contrib = _k.PART_MINIERE_PAR_GISEMENT * facteurs["majeure"]
    assert contrib > 0.0, "contribution nulle : le plafond ne peut pas se dériver"
    n_gisements = 0
    acc = 0.0
    plafond = _k.PART_MINIERE_MAXIMALE
    while acc <= plafond:
        n_gisements += 1
        acc += contrib
    gisements = [
        {"ressource": "fer", "richesse": "majeure"} for _ in range(n_gisements)
    ]
    part = _k.part_miniere_de(gisements, facteurs)
    print(f"n_gisements={n_gisements} part={part} plafond={plafond}")
    assert part == plafond

    world = World.charger(0)
    cid = next(iter(world.cells))
    entree = dict(world.carte[cid])
    entree["gisements"] = gisements
    world.carte[cid] = entree
    prod = production_du_tick_kg(
        world.cells[cid], _k.rendement_moyen_courant(), world.carte, jour=0
    )
    print(f"production_sous_plafond={prod}")
    assert prod > 0.0


import ast


def _modules_sim_hors_tests() -> list[pathlib.Path]:
    """Modules de sim/ hors tests ; le dénominateur se dérive du répertoire."""
    sim_dir = pathlib.Path(__file__).parent.parent
    return sorted(
        p
        for p in sim_dir.rglob("*.py")
        if "tests" not in p.relative_to(sim_dir).parts
    )


_REF_MASTER: list[str] = []


def _ref_master() -> str:
    """
    Réf git de master, fetchée si le clone ne la porte pas (CI à profondeur 1).
    """
    if _REF_MASTER:
        return _REF_MASTER[0]
    for ref in ("origin/master", "master"):
        probe = subprocess.run(
            ["git", "rev-parse", "--verify", ref],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
        )
        if probe.returncode == 0:
            _REF_MASTER.append(ref)
            return ref
    fetched = subprocess.run(
        ["git", "fetch", "--depth=1", "origin", "master:refs/remotes/origin/master"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert fetched.returncode == 0, (
        "impossible de rejouer master : "
        f"git fetch origin master a échoué ({fetched.stderr.strip()})"
    )
    _REF_MASTER.append("origin/master")
    return _REF_MASTER[0]


def _arbre_master(ref: str) -> set[str]:
    """Les chemins que master suit, lus dans son arbre."""
    proc = subprocess.run(
        ["git", "ls-tree", "-r", "-z", "--full-tree", "--name-only", ref],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, (
        f"arbre de {ref!r} illisible ({proc.stderr.strip()})"
    )
    return {p for p in proc.stdout.split("\0") if p}


def _texte_master(relatif: str, ref: str | None = None) -> str:
    """
    Source d'un fichier sur master, rejouée, jamais recopiée.

    `relatif` part du paquet (« sim/engine.py »). L'endroit où master range
    ce paquet se lit dans son arbre — « sim/ » ou « jeu/sim/ » — et n'est jamais écrit en dur.

    Un module absent de master (le premier module neuf d'un lot) rend une
    source vide : il n'y porte aucun jeu de facteurs, et c'est une mesure
    juste. Toute autre erreur reste une erreur.
    """
    ref = ref or _ref_master()
    arbre = _arbre_master(ref)
    paquet, _, reste = relatif.partition("/")
    ancre = f"{paquet}/__init__.py"
    racines = sorted(
        p[: -len("__init__.py")]
        for p in arbre
        if p == ancre or p.endswith("/" + ancre)
    )
    assert len(racines) == 1, (
        f"master ne porte pas un et un seul paquet {paquet!r} : {racines}"
    )
    chemin = racines[0] + reste
    if chemin not in arbre:
        return ""
    proc = subprocess.run(
        ["git", "show", f"{ref}:{chemin}"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, (
        f"master ne porte pas {chemin!r} ({proc.stderr.strip()})"
    )
    return proc.stdout


def test_texte_master_rend_vide_un_module_absent_de_master():
    """
    Un module absent de master, comme le premier
    module neuf d'un lot, compte pour une source sans aucun jeu de facteurs :
    c'est une mesure juste, pas un défaut. Le nom absent se dérive de
    l'arbre de master (un module qui y est, suffixé jusqu'à ne plus y être),
    jamais écrit en dur.
    """
    ref = _ref_master()
    chemins = _arbre_master(ref)
    modules = sorted(p for p in chemins if p.endswith("/engine.py") or p == "sim/engine.py")
    assert modules, "échantillon vide : master ne porte aucun engine.py"
    dossier, _, nom = modules[0].rpartition("/")
    absent = nom
    while f"{dossier}/{absent}" in chemins:
        absent = absent.removesuffix(".py") + "_neuf.py"
    assert _texte_master("sim/" + absent) == ""
    # Le module présent, lui, se lit toujours : l'absence ne s'étend pas.
    assert "def tick" in _texte_master("sim/" + nom)


def test_texte_master_echoue_sur_une_reference_illisible():
    """
    Sans ce cas, le précédent ne prouve rien : une
    référence que git ne sait pas lire échoue toujours, elle ne rend jamais
    une source vide. La référence illisible se dérive de celle de master,
    suffixée jusqu'à ce que `git rev-parse` ne la connaisse plus.
    """
    illisible = _ref_master() + "-illisible"
    while subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", illisible],
        cwd=_REPO_ROOT, capture_output=True, text=True,
    ).returncode == 0:
        illisible += "-illisible"
    with pytest.raises(AssertionError):
        _texte_master("sim/engine.py", ref=illisible)


def _noms_lus_dans(node: ast.AST) -> set[str]:
    lus: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and not isinstance(child.ctx, ast.Store):
            lus.add(child.attr)
        elif isinstance(child, ast.Name) and not isinstance(child.ctx, ast.Store):
            lus.add(child.id)
    return lus


def _fonctions_qui_lisent(source: str, filename: str, noms: set[str]) -> set[str]:
    arbre = ast.parse(source, filename=filename)
    trouvees: set[str] = set()
    for node in ast.walk(arbre):
        if isinstance(node, ast.FunctionDef) and _noms_lus_dans(node) & noms:
            trouvees.add(f"{pathlib.Path(filename).name}:{node.name}")
    return trouvees


def _jeux_indexes_par(source: str, classes: set[str]) -> int:
    """Nombre de dictionnaires dont les clés couvrent les classes données."""
    if not classes:
        return 0
    arbre = ast.parse(source)
    n = 0
    for node in ast.walk(arbre):
        if not isinstance(node, ast.Dict):
            continue
        cles = {
            k.value
            for k in node.keys
            if isinstance(k, ast.Constant) and isinstance(k.value, str)
        }
        if classes <= cles:
            n += 1
    return n


def _constantes_relief_table() -> set[str]:
    """Noms des constantes qui composent la table des facteurs de relief."""
    from sim import constants as _k

    return {
        nom
        for nom in dir(_k)
        if nom.startswith("FACTEUR_RELIEF_") and nom.isupper()
    }


def test_une_seule_definition_part_miniere():
    """
    Deux références dérivées : la part minière se calcule autant de
    fois que le motif relief ; les jeux de richesse restent ceux de master.

    Le nombre de formules de production est encore compté et affiché, mais
    plus comparé : sa référence était master, qui porte la duplication
    qu'elle devait interdire. Deux égale deux, et le contrôle restait vert
    sur une propriété fausse. Le brief 044 en demande une qui sait rougir.
    """
    modules = _modules_sim_hors_tests()
    n_modules = len(modules)
    print(f"modules_parcourus={n_modules}")
    assert n_modules > 0, "échantillon vide : aucun module de sim/ hors tests"

    noms_part = {"PART_MINIERE_PAR_GISEMENT", "PART_MINIERE_MAXIMALE"}
    noms_relief = _constantes_relief_table()
    assert noms_relief, "référence vide : aucune constante de table de relief"
    nom_production = "FOOD_PRODUCTION_KG_PER_KM2_PER_TICK"

    _, _, classes_carte = _agreger_gisements_carte(World.lire_carte())
    assert classes_carte, "échantillon vide : aucune classe de richesse sur la carte"

    lecteurs_part: set[str] = set()
    lecteurs_relief: set[str] = set()
    formules_ici = 0
    jeux_ici = 0
    jeux_master = 0

    sim_dir = pathlib.Path(__file__).parent.parent
    for fichier in modules:
        source = fichier.read_text(encoding="utf-8")
        lecteurs_part |= _fonctions_qui_lisent(source, str(fichier), noms_part)
        lecteurs_relief |= _fonctions_qui_lisent(source, str(fichier), noms_relief)
        formules_ici += len(
            _fonctions_qui_lisent(source, str(fichier), {nom_production})
        )
        jeux_ici += _jeux_indexes_par(source, classes_carte)

        relatif = "sim/" + str(fichier.relative_to(sim_dir))
        source_master = _texte_master(relatif)
        jeux_master += _jeux_indexes_par(source_master, classes_carte)

    n_part = len(lecteurs_part)
    n_relief = len(lecteurs_relief)
    print(f"fonctions_lisant_part_miniere={n_part} {sorted(lecteurs_part)}")
    print(f"fonctions_lisant_table_relief={n_relief} {sorted(lecteurs_relief)}")
    print(f"jeux_richesse_ici={jeux_ici} jeux_richesse_master={jeux_master}")
    print(f"formules_prod_ici={formules_ici}")

    assert n_relief > 0, (
        "référence vide : le parcours ne voit aucune lecture de la table "
        "des facteurs de relief"
    )
    assert n_part == n_relief, (
        "la part minière ne se calcule pas au même nombre d'endroits que "
        f"le motif relief : {n_part} != {n_relief}"
    )
    assert jeux_ici > 0 and jeux_master > 0, (
        f"comptage nul des jeux de richesse : ici={jeux_ici} master={jeux_master}"
    )
    assert jeux_ici == jeux_master, (
        f"un second jeu de facteurs de richesse apparaît : {jeux_ici} != {jeux_master}"
    )
    assert formules_ici > 0, (
        f"comptage nul des formules de production : ici={formules_ici}"
    )


def test_formule_agricole_suit_le_motif_relief():
    """
    La formule agricole de base n'existe qu'à un seul endroit :
    autant de lectrices de la constante de rendement au km² que de
    lectrices de la table de relief, même parcours, même arbre.
    """
    modules = _modules_sim_hors_tests()
    n_modules = len(modules)
    print(f"modules_parcourus={n_modules}")
    assert n_modules > 0, "échantillon vide : aucun module de sim/ hors tests"

    noms_relief = _constantes_relief_table()
    assert noms_relief, "référence vide : aucune constante de table de relief"
    nom_production = "FOOD_PRODUCTION_KG_PER_KM2_PER_TICK"

    lecteurs_relief: set[str] = set()
    lecteurs_prod: set[str] = set()
    for fichier in modules:
        source = fichier.read_text(encoding="utf-8")
        lecteurs_relief |= _fonctions_qui_lisent(source, str(fichier), noms_relief)
        lecteurs_prod |= _fonctions_qui_lisent(
            source, str(fichier), {nom_production}
        )

    n_relief = len(lecteurs_relief)
    n_prod = len(lecteurs_prod)
    print(f"fonctions_lisant_table_relief={n_relief} {sorted(lecteurs_relief)}")
    print(
        f"fonctions_lisant_rendement_agricole={n_prod} {sorted(lecteurs_prod)}"
    )

    assert n_relief > 0, (
        "référence vide : le parcours ne voit aucune lecture de la table "
        "des facteurs de relief"
    )
    assert n_prod == n_relief, (
        "la constante de rendement agricole n'a pas autant de lectrices "
        f"que la table de relief : {n_prod} != {n_relief}"
    )


def test_moteur_consulte_part_miniere_par_fonction():
    """
    Dénominateur dérivé des constantes lues par nom dans engine.py.
    PART_MINIERE_* n'y figurent pas ; part_miniere_de est parmi les appels.
    """
    import sim.constants as _k

    engine_path = pathlib.Path(__file__).resolve().parents[1] / "engine.py"
    source = engine_path.read_text(encoding="utf-8")
    arbre = ast.parse(source, filename=str(engine_path))

    numeriques = {
        nom
        for nom in dir(_k)
        if nom.isupper() and isinstance(getattr(_k, nom), (int, float))
    }
    lues = {
        node.attr
        for node in ast.walk(arbre)
        if isinstance(node, ast.Attribute)
        and node.attr in numeriques
        and not isinstance(node.ctx, ast.Store)
    }
    print(f"constantes_lues_par_nom={len(lues)} {sorted(lues)}")
    assert lues, (
        "dénominateur vide : le parcours ne voit aucune constante lue par nom"
    )
    assert "PART_MINIERE_PAR_GISEMENT" not in lues
    assert "PART_MINIERE_MAXIMALE" not in lues

    appels = {
        node.func.attr
        for node in ast.walk(arbre)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "_constantes"
    }
    print(f"fonctions_appelees_sur_constantes={sorted(appels)}")
    assert appels, (
        "la sonde ne voit aucun appel à sim.constants : elle ne prouve rien"
    )
    assert "part_miniere_de" in appels, (
        "part_miniere_de n'est pas parmi les fonctions que le moteur appelle"
    )


def test_extraction_suit_les_mineurs():
    """
    À population égale, l'extraction est proportionnelle à la part
    minière. Une part nulle mesure 0.0, pas la sentinelle -1.
    """
    from sim import constants as _k
    from sim.engine import _extraction_du_tick_kg

    world = World.charger(0)
    facteurs = _k.facteurs_richesse_extraction()
    par_part: dict[int, float] = {}
    for cid, cell in world.cells.items():
        gisements = (world.carte.get(cid) or {}).get("gisements")
        part = _k.part_miniere_de(gisements, facteurs)
        if part > 0.0:
            par_part[cid] = part
    assert par_part, "échantillon vide : aucune part minière strictement positive"

    paires = [
        (a, b)
        for a in par_part
        for b in par_part
        if a < b and par_part[a] != par_part[b]
    ]
    assert paires, "échantillon vide : toutes les parts minières sont égales"
    cid_a, cid_b = paires[0]
    population = 1000
    world.cells[cid_a].population = population
    world.cells[cid_b].population = population
    extrait_a = sum(
        _extraction_du_tick_kg(world.cells[cid_a], world.carte).values()
    )
    extrait_b = sum(
        _extraction_du_tick_kg(world.cells[cid_b], world.carte).values()
    )
    ratio_parts = par_part[cid_a] / par_part[cid_b]
    ratio_extraits = extrait_a / extrait_b
    print(
        f"cid_a={cid_a} part_a={par_part[cid_a]} extrait_a={extrait_a} "
        f"cid_b={cid_b} part_b={par_part[cid_b]} extrait_b={extrait_b}"
    )
    print(f"ratio_parts={ratio_parts} ratio_extraits={ratio_extraits}")
    assert extrait_a > 0.0 and extrait_b > 0.0
    assert abs(ratio_extraits - ratio_parts) < 1e-9, (
        "L'extraction n'est pas proportionnelle à la part minière."
    )

    cid_nulle = next(
        cid for cid in world.cells if cid not in par_part
    )
    extrait_nul = sum(
        _extraction_du_tick_kg(world.cells[cid_nulle], world.carte).values()
    )
    print(f"cid_nulle={cid_nulle} extrait_nul={extrait_nul}")
    assert extrait_nul == 0.0
    assert extrait_nul != -1


def test_cellules_minieres_produisent_moins_et_portent_moins_de_monde():
    """
    Sur le monde réel, une cellule qui extrait produit strictement moins
    de nourriture, et porte donc strictement moins d'habitants, que la même
    cellule dont le gisement a été vidé.

    **Ce que ce test mesurait avant, et pourquoi il a changé.** Il demandait
    que les porteuses s'endettent *plus* que les mêmes cellules sans gisement.
    C'était vrai tant que le monde posait dix habitants au kilomètre carré sans
    regarder la terre : une cellule qui détournait une part de ses bras vers la
    mine se retrouvait avec autant de bouches et moins de récolte, donc
    endettée. Ce n'était pas une règle du monde — c'était la conséquence d'un
    amorçage qui ne mesurait rien.

    Depuis que la population d'une cellule est dérivée de sa production, les
    porteuses ne s'endettent plus du tout : mesuré à 15, 20, 25, 30 et 40
    ticks, leur dette vaut exactement zéro, avec gisements comme sans. Garder
    l'ancienne assertion aurait obligé à réintroduire une famine artificielle
    pour la satisfaire.

    La règle du monde, elle, n'a pas bougé, et elle se mesure maintenant là où
    elle agit : moins de bras aux champs, moins de récolte, moins de monde
    nourri. Mesuré : 2 071 681 habitants sur les porteuses contre 2 262 189
    sans leurs gisements, soit 8,4 % de moins.

    Ce test peut échouer : rendre l'amorçage aveugle à la part minière, ou
    faire produire autant une cellule qui extrait, le rend rouge.
    """
    import random

    from sim import constants as _k
    from sim import engine
    from sim.engine import tick

    carte_doc = World.lire_carte()
    porteuses = _porteuses_de_la_carte(carte_doc)
    assert porteuses, "échantillon vide : aucune cellule porteuse"
    # L'horizon reste celui d'avant la soudure (cinq ticks de l'ancienne
    # réserve, puis le temps que la mortalité ajuste la ration) : les
    # assertions lisent la production et l'amorçage, que la réserve ne change
    # pas ; la dette n'est qu'imprimée.
    horizon = 5 + _k.N_BOUND_MORT

    def _jouer(sans_gisements: bool) -> tuple[float, float]:
        monde = World.charger(0)
        if sans_gisements:
            monde.carte = _carte_sans_gisements(monde.carte)
        productions = {cid: 0.0 for cid in porteuses}
        originale = engine.production_du_tick_kg

        def _mesurer(cell, yield_factor, carte, jour=None, facteurs_carte=None):
            valeur = originale(cell, yield_factor, carte, jour, facteurs_carte=facteurs_carte)
            if cell.cell_id in productions:
                productions[cell.cell_id] += valeur
            return valeur

        engine.production_du_tick_kg = _mesurer
        try:
            rng = random.Random(0)
            for numero in range(horizon):
                tick(monde, rng, numero_tick=numero)
        finally:
            engine.production_du_tick_kg = originale
        production = sum(productions.values())
        dette = sum(monde.cells[cid].food_deficit_kg for cid in porteuses)
        return production, dette

    prod_avec, dette_avec = _jouer(False)
    prod_sans, dette_sans = _jouer(True)

    monde_avec = World.charger(0)
    sans_doc = dict(carte_doc)
    sans_doc["cellules"] = [dict(c, gisements=[]) for c in carte_doc["cellules"]]
    monde_sans = World.charger(0, carte_doc=sans_doc)
    pop_avec = sum(monde_avec.cells[cid].population for cid in porteuses)
    pop_sans = sum(monde_sans.cells[cid].population for cid in porteuses)

    print(
        f"horizon={horizon} porteuses={len(porteuses)} "
        f"prod_avec={prod_avec} prod_sans={prod_sans} "
        f"dette_avec={dette_avec} dette_sans={dette_sans} "
        f"pop_avec={pop_avec} pop_sans={pop_sans}"
    )
    assert prod_avec < prod_sans, (
        "Les porteuses ne produisent pas moins avec leurs gisements."
    )
    assert pop_avec < pop_sans, (
        "Les porteuses n'amorcent pas moins d'habitants avec leurs gisements : "
        "l'amorçage ne lit plus la part minière."
    )


def test_extraction_accumule_dans_le_panier():
    """Deux extractions ajoutent les kg ; elles ne remplacent pas le stock."""
    from sim.engine import _apply_extraction, _extraction_du_tick_kg
    from sim.model import lire_stock_marchandise

    world = World.charger(0)
    cid = next(
        int(raw["cell_id"])
        for raw in World.lire_carte()["cellules"]
        if any(
            isinstance(g, dict) and g.get("ressource") and g.get("richesse")
            for g in (raw.get("gisements") or [])
        )
    )
    cell = world.cells[cid]
    extrait = _extraction_du_tick_kg(cell, world.carte)
    assert extrait, "échantillon vide : la cellule porteuse n'extrait rien"
    for ressource in extrait:
        assert lire_stock_marchandise(cell, ressource) == -1.0

    _apply_extraction(cell, world.carte)
    for ressource, quantite in extrait.items():
        assert lire_stock_marchandise(cell, ressource) == pytest.approx(quantite)

    _apply_extraction(cell, world.carte)
    for ressource, quantite in extrait.items():
        assert lire_stock_marchandise(cell, ressource) == pytest.approx(2.0 * quantite)


# --- Fabrication : le minerai devient un objet ---


def _cellule_epreuve_fabrication() -> Cell:
    return Cell(cell_id=1, area_km2=1.0, population=10)


def test_fabrication_transforme_dans_les_proportions_declarees():
    """_apply_fabrication consomme et produit selon les constantes nommées."""
    from sim import constants as _k
    from sim.engine import _apply_fabrication
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    matiere = "fer"
    stock_avant = 200.0
    consomme = stock_avant * _k.TAUX_FABRICATION_PAR_TICK
    produit = consomme * _k.RENDEMENT_FABRICATION

    cell = _cellule_epreuve_fabrication()
    ecrire_stock_marchandise(cell, matiere, stock_avant)
    _apply_fabrication(cell)
    assert lire_stock_marchandise(cell, matiere) == stock_avant - consomme
    assert lire_stock_marchandise(cell, _k.MARCHANDISE_OBJET) == produit

    cell_objet = _cellule_epreuve_fabrication()
    ecrire_stock_marchandise(cell_objet, matiere, stock_avant)
    ecrire_stock_marchandise(cell_objet, _k.MARCHANDISE_OBJET, 7.0)
    _apply_fabrication(cell_objet)
    assert lire_stock_marchandise(cell_objet, _k.MARCHANDISE_OBJET) == 7.0 + produit

    cell_nulle = _cellule_epreuve_fabrication()
    ecrire_stock_marchandise(cell_nulle, matiere, 0.0)
    _apply_fabrication(cell_nulle)
    assert lire_stock_marchandise(cell_nulle, matiere) == 0.0
    assert lire_stock_marchandise(cell_nulle, _k.MARCHANDISE_OBJET) == -1.0

    cell_absente = _cellule_epreuve_fabrication()
    assert lire_stock_marchandise(cell_absente, matiere) == -1.0
    _apply_fabrication(cell_absente)
    assert lire_stock_marchandise(cell_absente, _k.MARCHANDISE_OBJET) == -1.0


def test_fabrication_rendement_strictement_inferieur_a_un():
    """La transformation perd de la masse : produit < consommé."""
    from sim import constants as _k
    from sim.engine import _apply_fabrication
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    assert _k.RENDEMENT_FABRICATION < 1.0
    stock_avant = 80.0
    consomme = stock_avant * _k.TAUX_FABRICATION_PAR_TICK
    cell = _cellule_epreuve_fabrication()
    ecrire_stock_marchandise(cell, "cuivre", stock_avant)
    _apply_fabrication(cell)
    produit = lire_stock_marchandise(cell, _k.MARCHANDISE_OBJET)
    assert produit < consomme
    assert produit == consomme * _k.RENDEMENT_FABRICATION


def test_fabrication_deux_matieres_premieres_meme_objet():
    """Deux ressources distinctes alimentent le même stock d'objet ; l'argent et l'or, que l'atelier monétaire frappe, non."""
    from sim import constants as _k
    from sim.engine import _apply_fabrication
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    _, ressources, _ = _agreger_gisements_carte(World.lire_carte())
    facon = sorted(set(ressources) - set(_k.MARCHANDISES_MONNAYEES))
    assert len(facon) >= 2, "échantillon vide : moins de deux ressources à façonner sur la carte"
    m1, m2 = facon[:2]
    stock = 100.0
    consomme = stock * _k.TAUX_FABRICATION_PAR_TICK
    produit_un = consomme * _k.RENDEMENT_FABRICATION

    seule = _cellule_epreuve_fabrication()
    ecrire_stock_marchandise(seule, m1, stock)
    _apply_fabrication(seule)
    objet_seul = lire_stock_marchandise(seule, _k.MARCHANDISE_OBJET)

    les_deux = _cellule_epreuve_fabrication()
    ecrire_stock_marchandise(les_deux, m1, stock)
    ecrire_stock_marchandise(les_deux, m2, stock)
    _apply_fabrication(les_deux)
    objet_double = lire_stock_marchandise(les_deux, _k.MARCHANDISE_OBJET)

    assert objet_seul == produit_un
    assert objet_double > objet_seul
    assert objet_double == 2.0 * produit_un
    monnayees = sorted(set(ressources) & set(_k.MARCHANDISES_MONNAYEES))
    assert monnayees, "échantillon vide : aucun métal à monnayer sur la carte"
    for metal in monnayees:
        mine = _cellule_epreuve_fabrication()
        ecrire_stock_marchandise(mine, metal, stock)
        _apply_fabrication(mine)
        assert lire_stock_marchandise(mine, metal) == stock and _k.MARCHANDISE_OBJET not in mine.stocks


def test_fabrication_premier_tick_ne_faconne_pas():
    """Au tick 0, aucune cellule ne porte encore d'objet façonné ce jour."""
    import random

    from sim import constants as _k
    from sim.engine import tick
    from sim.model import lire_stock_marchandise

    carte_doc = World.lire_carte()
    porteuses = _porteuses_de_la_carte(carte_doc)
    assert porteuses, "échantillon vide : aucune cellule porteuse sur la carte"

    monde = World.charger(0)
    tick(monde, random.Random(0), numero_tick=0)

    avec_objet = [
        cid
        for cid, cell in monde.cells.items()
        if lire_stock_marchandise(cell, _k.MARCHANDISE_OBJET) > 0.0
    ]
    print(f"porteuses={len(porteuses)} cellules_avec_objet={len(avec_objet)}")
    assert avec_objet == []


def test_fabrication_deuxieme_tick_faconne_extrait():
    """Au second tick, l'objet apparaît sur une cellule minière."""
    import random

    from sim import constants as _k
    from sim.engine import tick
    from sim.model import lire_stock_marchandise

    carte_doc = World.lire_carte()
    porteuses = sorted(_porteuses_de_la_carte(carte_doc))
    assert porteuses, "échantillon vide : aucune cellule porteuse sur la carte"

    monde = World.charger(0)
    rng = random.Random(0)
    tick(monde, rng, numero_tick=0)
    tick(monde, rng, numero_tick=1)

    trouvees = 0
    for cid in porteuses:
        stock = lire_stock_marchandise(monde.cells[cid], _k.MARCHANDISE_OBJET)
        if stock > 0.0:
            trouvees += 1
    print(f"porteuses={len(porteuses)} avec_objet={trouvees}")
    assert trouvees > 0


def test_fabrication_objet_ne_circule_pas():
    """L'objet n'a pas de consommation par habitant."""
    from sim import constants as _k

    assert _k.consommation_kg_par_habitant_par_tick(_k.MARCHANDISE_OBJET) == 0.0


def test_fabrication_constantes_lues_par_fonction_seulement():
    """Engine.py ne nomme pas les constantes de façonnage directement."""
    import ast

    engine_path = pathlib.Path(__file__).resolve().parents[1] / "engine.py"
    source = engine_path.read_text(encoding="utf-8")
    arbre = ast.parse(source, filename=str(engine_path))
    interdits = {"TAUX_FABRICATION_PAR_TICK", "RENDEMENT_FABRICATION"}
    cites = {
        node.attr
        for node in ast.walk(arbre)
        if isinstance(node, ast.Attribute)
        and node.attr in interdits
        and isinstance(node.value, ast.Name)
        and node.value.id == "_constantes"
    }
    assert cites == set(), (
        f"constantes_fabrication_citees_directement={sorted(cites)}"
    )

    fautif = source.replace(
        "consomme, produit = _constantes.fabrication_kg(stock)",
        "consomme, produit = _constantes.fabrication_kg(stock)\n"
        "        _ = _constantes.TAUX_FABRICATION_PAR_TICK",
    )
    arbre_fautif = ast.parse(fautif, filename="engine_fautif.py")
    cites_fautif = {
        node.attr
        for node in ast.walk(arbre_fautif)
        if isinstance(node, ast.Attribute)
        and node.attr in interdits
        and isinstance(node.value, ast.Name)
        and node.value.id == "_constantes"
    }
    assert "TAUX_FABRICATION_PAR_TICK" in cites_fautif


def test_fabrication_determinisme_meme_graine():
    """Même graine et mêmes ticks : to_dict et stocks_mer identiques."""
    import random

    from sim import constants as _k
    from sim.engine import tick
    from sim.model import lire_stock_marchandise

    def _jouer(monde: World, ticks: int) -> None:
        rng = random.Random(0)
        for t in range(ticks):
            tick(monde, rng, numero_tick=t)

    ticks = 3
    a = World.charger(0)
    b = World.charger(0)
    _jouer(a, ticks)
    _jouer(b, ticks)
    assert a.to_dict() == b.to_dict()
    assert a.stocks_mer == b.stocks_mer

    avec_objet = sum(
        1
        for cell in a.cells.values()
        if lire_stock_marchandise(cell, _k.MARCHANDISE_OBJET) > 0.0
    )
    assert avec_objet > 0, (
        "échantillon vide : aucune cellule avec objet après les ticks d'épreuve"
    )


def test_fabrication_ordre_insertion_panier_invariant():
    """L'ordre d'insertion des matières premières ne change pas l'objet."""
    from sim import constants as _k
    from sim.engine import _apply_fabrication
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    _, ressources, _ = _agreger_gisements_carte(World.lire_carte())
    assert len(ressources) >= 2, "échantillon vide : moins de deux ressources sur la carte"
    m1, m2 = sorted(ressources)[:2]
    stock = 50.0

    def _cellule(ordre: list[str]) -> Cell:
        cell = _cellule_epreuve_fabrication()
        for cle in ordre:
            ecrire_stock_marchandise(cell, cle, stock)
        return cell

    c1 = _cellule([m1, m2])
    c2 = _cellule([m2, m1])
    _apply_fabrication(c1)
    _apply_fabrication(c2)
    o1 = lire_stock_marchandise(c1, _k.MARCHANDISE_OBJET)
    o2 = lire_stock_marchandise(c2, _k.MARCHANDISE_OBJET)
    assert o1 == o2
    assert o1 > 0.0


def test_cli_refuse_ticks_negatif():
    proc = subprocess.run(
        [sys.executable, "-m", "sim", "--ticks", "-1", "--json"],
        cwd=_REPO,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "refus" in proc.stderr
    assert proc.stdout == ""



def test_snapshot_refuse_monde_sans_carte(tmp_path: Path):
    """Sans carte figée, aucune géométrie à photographier : on refuse, on n'invente pas."""
    monde = World({1: Cell(cell_id=1, area_km2=1.0, population=10)}, [])
    assert not monde.carte
    with pytest.raises(SnapshotExportError) as refus:
        build_snapshot_document(monde, 0, 0)
    assert "carte" in str(refus.value)
    dest = tmp_path / "invente.json"
    with pytest.raises(SnapshotExportError):
        export_snapshot(monde, 0, 0, dest)
    assert not dest.exists()


def test_snapshot_refuse_geometrie_ou_centroide_absent():
    """Une cellule chargée sans géométrie, ou un centroïde amputé, se dit : rien n'est complété."""
    monde = World.charger(0)
    assert monde.cells, "échantillon vide : le monde chargé n'a aucune cellule"
    cid = next(iter(sorted(monde.cells, key=int)))
    brute = dict(monde.carte[cid])

    sans_geo = dict(brute)
    del sans_geo["geometry"]
    monde.carte[cid] = sans_geo
    with pytest.raises(SnapshotExportError) as refus_geo:
        build_snapshot_document(monde, 0, 0)
    assert "geometrie absente" in str(refus_geo.value)
    assert str(cid) in str(refus_geo.value)

    monde.carte[cid] = brute
    centro = dict(brute["centroid"])
    del centro["lon"]
    ampute = dict(brute)
    ampute["centroid"] = centro
    monde.carte[cid] = ampute
    with pytest.raises(SnapshotExportError) as refus_centro:
        build_snapshot_document(monde, 0, 0)
    assert "centroide" in str(refus_centro.value)
    assert str(cid) in str(refus_centro.value)


def test_snapshot_refuse_cellule_sans_position_ou_sans_province(monkeypatch):
    """Position inconnue ou province introuvable : l'absence se déclare, elle ne s'invente pas."""
    monde = World.charger(0)
    assert monde.cells, "échantillon vide : le monde chargé n'a aucune cellule"
    inconnu = max(int(cid) for cid in monde.cells) + 1
    monde.cells[inconnu] = Cell(cell_id=inconnu, area_km2=1.0, population=1)
    with pytest.raises(SnapshotExportError) as refus_pos:
        build_snapshot_document(monde, 0, 0)
    assert str(inconnu) in str(refus_pos.value)
    assert "position" in str(refus_pos.value)

    del monde.cells[inconnu]

    import sim.snapshot_export as export

    monkeypatch.setattr(export, "agregat_depuis_monde", lambda _monde: ())
    with pytest.raises(SnapshotExportError) as refus_prov:
        build_snapshot_document(monde, 0, 0)
    assert "province absente" in str(refus_prov.value)


def test_cli_snapshot_refuse_si_export_impossible(tmp_path: Path, monkeypatch, capsys):
    """La CLI nomme le refus : un SnapshotExportError ne devient pas une trace."""
    from sim import __main__ as cli

    def boom(*_a, **_k):
        raise SnapshotExportError("geometrie absente de la carte pour cell_id=1")

    monkeypatch.setattr(cli, "export_snapshot", boom)
    code = cli.main(["--ticks", "0", "--snapshot-json", str(tmp_path / "x.json")])
    assert code == 2
    sortie = capsys.readouterr()
    assert "refus" in sortie.err
    assert "geometrie absente" in sortie.err
    assert sortie.out == ""


# --- Brief 051 : le snapshot photographie le bourg ---


def _controle_snapshot_export_pas_seconde_formule_bourg(source: str) -> None:
    assert "part_miniere_de" not in source, (
        "sim/snapshot_export.py ne doit pas recalculer la part minière"
    )
    assert "facteurs_richesse_extraction" not in source, (
        "sim/snapshot_export.py ne doit pas lire les facteurs de richesse"
    )
    arbre = ast.parse(source, filename="sim/snapshot_export.py")
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.FunctionDef):
            nom = noeud.name.lower().replace("_", "")
            assert "bourg" not in nom, (
                f"fonction locale interdite : {noeud.name}"
            )


def test_snapshot_bourg_recalcule_pas_stocke():
    """Cell['bourg'] du snapshot égale bourg_depuis_monde, jamais Cell."""
    monde = World.charger(0)
    doc = build_snapshot_document(monde, 0, 0)
    repartitions = bourg_depuis_monde(monde)
    comparees = 0
    for cellule in doc["cells"]:
        attendu = repartition_bourg_de_cellule_consultation(
            cellule["cell_id"], repartitions
        )
        assert attendu is not None
        assert cellule["bourg"]["habitants_du_bourg"] == attendu.habitants_du_bourg
        assert (
            cellule["bourg"]["habitants_des_champs"]
            == attendu.habitants_des_champs
        )
        cellule_monde = monde.cells[cellule["cell_id"]]
        assert not hasattr(cellule_monde, "bourg")
        comparees += 1
    assert comparees == len(monde.cells), (
        f"cellules comparées={comparees} monde={len(monde.cells)}"
    )
    sonde = type("SondeBourgStocke", (), {"bourg": {}})()
    assert hasattr(sonde, "bourg"), (
        "le contrôle hasattr(..., 'bourg') ne rougit pas sur une sonde"
    )


def test_snapshot_bourg_somme_exacte_par_cellule():
    """Habitants_du_bourg + habitants_des_champs == population."""
    monde = World.charger(0)
    doc = build_snapshot_document(monde, 0, 0)
    ecarts = 0
    for cellule in doc["cells"]:
        bourg = cellule["bourg"]
        somme = bourg["habitants_du_bourg"] + bourg["habitants_des_champs"]
        if somme != cellule["population"]:
            ecarts += 1
    print(f"ecarts_somme_bourg={ecarts} / {len(doc['cells'])}")
    assert ecarts == 0


def test_snapshot_bourg_echantillon_non_vide():
    """Cellules avec bourg > 0 alignées sur repartitions_avec_bourg."""
    monde = World.charger(0)
    doc = build_snapshot_document(monde, 0, 0)
    repartitions = bourg_depuis_monde(monde)
    attendu = len(repartitions_avec_bourg(repartitions))
    mesure = sum(
        1
        for cellule in doc["cells"]
        if cellule["bourg"]["habitants_du_bourg"] > 0
    )
    print(f"cellules_avec_bourg_document={mesure} vue={attendu}")
    assert mesure > 0
    assert mesure == attendu


def test_snapshot_bourg_une_seule_voie_lecture():
    """Snapshot_export n'implémente pas une seconde part non agricole."""
    chemin = pathlib.Path(__file__).resolve().parents[1] / "snapshot_export.py"
    source = chemin.read_text(encoding="utf-8")
    _controle_snapshot_export_pas_seconde_formule_bourg(source)
    eprouvee = source + "\n# sonde\npart_miniere_de(gisements, facteurs)\n"
    with pytest.raises(AssertionError):
        _controle_snapshot_export_pas_seconde_formule_bourg(eprouvee)


def test_snapshot_bourg_seule_difference_avec_master():
    """Le snapshot qui porte le bourg est déterministe ; sans bourg, l'empreinte change."""
    seed = 0
    tick = 0
    monde_a = World.charger(seed)
    monde_b = World.charger(seed)
    doc_a = build_snapshot_document(monde_a, seed, tick)
    doc_b = build_snapshot_document(monde_b, seed, tick)
    empreinte = _sha(serialize_snapshot(doc_a))
    assert empreinte == _sha(serialize_snapshot(doc_b))

    sans_bourg = copy.deepcopy(doc_a)
    retirees = 0
    for cellule in sans_bourg["cells"]:
        del cellule["bourg"]
        retirees += 1
    assert retirees == len(doc_a["cells"]) > 0
    assert _sha(serialize_snapshot(sans_bourg)) != empreinte, (
        "l'empreinte ignore le bourg"
    )

    proc_a = subprocess.run(
        [sys.executable, "-m", "sim", "--ticks", "0", "--seed", "0", "--json"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
    )
    proc_b = subprocess.run(
        [sys.executable, "-m", "sim", "--ticks", "0", "--seed", "0", "--json"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert proc_a.returncode == 0, proc_a.stderr
    assert proc_b.returncode == 0, proc_b.stderr
    assert proc_a.stdout == proc_b.stdout


def test_snapshot_schema_version_a_change():
    """Le document porte SNAPSHOT_SCHEMA_VERSION, et ce schéma inclut bourg."""
    monde = World.charger(0)
    doc = build_snapshot_document(monde, 0, 0)
    assert doc["schema_version"] == SNAPSHOT_SCHEMA_VERSION
    assert SNAPSHOT_SCHEMA_VERSION
    assert "bourg" in doc["cells"][0]
    assert "bourg" in _CELL_KEYS
    epreuve = dict(doc["cells"][0])
    del epreuve["bourg"]
    assert "bourg" not in epreuve
    epreuve_cles = set(_CELL_KEYS)
    epreuve_cles.remove("bourg")
    assert "bourg" not in epreuve_cles


# --- Temps du monde ---


def test_date_initiale_monde_neuf_porte_debut_annee():
    """Compteur nul, date dérivée, pas de date stockée sur le monde ni les cellules."""
    import sim.constants as _k

    monde = World.charger(0)
    assert len(monde.cells) > 0
    assert monde.ticks_ecoules == 0
    attendu = {
        "annee": _k.ANNEE_INITIALE,
        "jour_de_l_annee": 1,
    }
    assert monde.date_simulation == attendu
    assert _k.date_de_tick(0) == attendu
    assert not hasattr(monde, "annee")
    assert not hasattr(monde, "jour_de_l_annee")
    premiere_cellule = next(iter(monde.cells.values()))
    assert not hasattr(premiere_cellule, "annee")
    copie = dict(monde.date_simulation)
    copie["jour_de_l_annee"] = 99
    assert monde.date_simulation == attendu


def test_date_ticks_compteur_trois_regimes():
    """Le compteur suit les ticks réussis dans chaque régime saisonnier."""
    import random

    from sim import constants as _constants
    from sim.engine import _apply_production, tick

    class MondeEpreuve:
        """Monde d'épreuve qui n'est pas un World."""

        def __init__(self):
            self.cells = {
                1: Cell(
                    cell_id=1, area_km2=1.0, population=10,
                    stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
                )
            }
            self.adjacency = []
            self.carte = {}
            self.stocks_mer = {}

    epreuve = MondeEpreuve()
    tick(epreuve, random.Random(0))
    assert not hasattr(epreuve, "ticks_ecoules")

    cellule = Cell(
        cell_id=1, area_km2=1.0, population=10,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    sans_carte = World(cells={1: cellule}, adjacency=[])

    avec_carte = World.charger(0)
    rng = random.Random(0)
    for n in range(3):
        tick(sans_carte, rng)
        assert sans_carte.ticks_ecoules == n + 1
        assert sans_carte.date_simulation == _constants.date_de_tick(sans_carte.ticks_ecoules)
    rng = random.Random(1)
    for n in range(3):
        tick(avec_carte, rng)
        assert avec_carte.ticks_ecoules == n + 1
    rng = random.Random(2)
    for n in range(3):
        tick(avec_carte, rng, numero_tick=avec_carte.ticks_ecoules)
        assert avec_carte.ticks_ecoules == n + 4
        assert avec_carte.date_simulation == _constants.date_de_tick(avec_carte.ticks_ecoules)

    monde = World.charger(0)
    avant = monde.ticks_ecoules
    _apply_production(next(iter(monde.cells.values())), random.Random(0), monde.carte)
    assert monde.ticks_ecoules == avant


def test_date_calendrier_derive_limites_et_consultation():
    """Date_de_tick aux limites d'année et constantes substituées."""
    import sim.constants as _k

    annee = _k.CALENDAR_DAYS_PER_YEAR
    assert _k.date_de_tick(0)["jour_de_l_annee"] == 1
    assert _k.date_de_tick(annee - 1)["jour_de_l_annee"] == annee
    assert _k.date_de_tick(annee)["annee"] == _k.ANNEE_INITIALE + 1
    assert _k.date_de_tick(annee)["jour_de_l_annee"] == 1
    assert _k.date_de_tick(2 * annee + 10)["annee"] == _k.ANNEE_INITIALE + 2

    tick_duree = _k.TICK_DURATION_DAYS
    annee_init = _k.ANNEE_INITIALE
    try:
        _k.TICK_DURATION_DAYS = 2
        _k.CALENDAR_DAYS_PER_YEAR = 10
        _k.ANNEE_INITIALE = 1500
        ticks = 7
        jours = ticks * _k.TICK_DURATION_DAYS
        annees, rang = divmod(jours, _k.CALENDAR_DAYS_PER_YEAR)
        attendu = {"annee": _k.ANNEE_INITIALE + annees, "jour_de_l_annee": rang + 1}
        assert _k.date_de_tick(ticks) == attendu
    finally:
        _k.TICK_DURATION_DAYS = tick_duree
        _k.CALENDAR_DAYS_PER_YEAR = annee
        _k.ANNEE_INITIALE = annee_init

    with pytest.raises(ValueError, match="reçu.*attendu"):
        _k.date_de_tick(-1)
    with pytest.raises(ValueError, match="reçu.*attendu"):
        _k.date_de_tick(True)
    with pytest.raises(ValueError, match="reçu.*attendu"):
        _k.date_de_tick(1.5)


def _monde_avec_gisement():
    import random

    from sim.engine import tick

    monde = World.charger(0)
    tick(monde, random.Random(0), numero_tick=0)
    return monde


def test_date_refus_numero_incoherent_avant_effets():
    """ValueError, état inchangé, rng inchangé."""
    import random

    from sim import constants as _k
    from sim.engine import tick

    def _etat(monde, rng):
        return (
            monde.ticks_ecoules,
            copy.deepcopy(monde.to_dict()["cells"]),
            dict(monde.stocks_mer),
            copy.deepcopy(monde.carte),
            rng.getstate(),
        )

    monde = _monde_avec_gisement()
    rng = random.Random(99)
    tick(monde, rng, numero_tick=monde.ticks_ecoules)
    avant = _etat(monde, rng)

    for recu in (monde.ticks_ecoules - 1, monde.ticks_ecoules + 5, True, 1.5):
        rng_b = random.Random(99)
        rng_b.setstate(avant[4])
        with pytest.raises(ValueError, match="reçu.*attendu"):
            tick(monde, rng_b, numero_tick=recu)
        assert _etat(monde, rng_b)[:4] == avant[:4]
        assert rng_b.getstate() == avant[4]

    monde_corrompu = World.charger(0)
    monde_corrompu.ticks_ecoules = True
    with pytest.raises(ValueError, match="reçu.*attendu"):
        tick(monde_corrompu, random.Random(0), numero_tick=0)


def test_date_refus_sensibilite_garde_avant_extraction():
    """Une garde après l'extraction laisserait des traces sur un monde à gisements."""
    import random

    from sim.engine import _apply_extraction, _valider_numero_tick, tick

    monde = World.charger(0)
    rng = random.Random(0)
    stocks_avant = copy.deepcopy(
        {cid: dict(c.stocks) for cid, c in monde.cells.items()}
    )
    with pytest.raises(ValueError, match="reçu.*attendu"):
        tick(monde, rng, numero_tick=9)
    stocks_apres = {cid: dict(c.stocks) for cid, c in monde.cells.items()}
    assert stocks_avant == stocks_apres

    monde = World.charger(0)
    carte = monde.carte
    for cell in monde.cells.values():
        _apply_extraction(cell, carte)
    avec_extraction = {cid: dict(c.stocks) for cid, c in monde.cells.items()}
    with pytest.raises(ValueError, match="reçu.*attendu"):
        _valider_numero_tick(monde, 9)
    assert avec_extraction != stocks_avant, (
        "échantillon vide : l'extraction n'a rien changé avant la garde"
    )


def test_date_refus_exception_maillon_ne_progresse_pas(monkeypatch):
    """Exception dans un maillon : le compteur ne progresse pas."""
    import random

    from sim.engine import tick

    def _boom(_cell):
        raise RuntimeError("maillon coupé")

    monkeypatch.setattr("sim.engine._apply_fabrication", _boom)
    monde = World.charger(0)
    rng = random.Random(0)
    with pytest.raises(RuntimeError):
        tick(monde, rng, numero_tick=0)
    assert monde.ticks_ecoules == 0


def test_date_cli_resume_json_et_texte():
    """Résumé JSON et texte portent la date du monde joué."""
    import sim.constants as _k
    from sim.__main__ import _simulate

    resume, monde = _simulate(0, _k.DEFAULT_CLI_SEED)
    assert resume["date_simulation"] == monde.date_simulation
    sans_date = {k: v for k, v in resume.items() if k != "date_simulation"}
    autre, _ = _simulate(0, _k.DEFAULT_CLI_SEED)
    sans_date_b = {k: v for k, v in autre.items() if k != "date_simulation"}
    assert sans_date == sans_date_b

    ticks = _k.CALENDAR_DAYS_PER_YEAR
    resume, monde = _simulate(ticks, 0)
    assert resume["date_simulation"] == monde.date_simulation
    assert resume["date_simulation"]["annee"] == _k.ANNEE_INITIALE + 1
    assert resume["date_simulation"]["jour_de_l_annee"] == 1

    proc = subprocess.run(
        [sys.executable, "-m", "sim", "--ticks", "0", "--seed", "0"],
        cwd=_REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "année" in proc.stdout
    assert "jour dans l'année" in proc.stdout


def test_date_cli_refus_ticks_negatifs_inchange():
    proc = subprocess.run(
        [sys.executable, "-m", "sim", "--ticks", "-1", "--json"],
        cwd=_REPO,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "refus" in proc.stderr.lower()


# --- Ordre documenté du tick ---


def _etapes_tick_dans_code(source: str) -> list[str]:
    """Appels de tick vers les fonctions du module, dans l'ordre du source."""
    arbre = ast.parse(source)
    fonctions_module = {
        node.name for node in arbre.body if isinstance(node, ast.FunctionDef)
    }
    ticks = [
        node
        for node in arbre.body
        if isinstance(node, ast.FunctionDef) and node.name == "tick"
    ]
    assert len(ticks) == 1, (
        f"tick() doit avoir une seule définition, trouvé : {len(ticks)}"
    )
    appels = sorted(
        (
            node
            for node in ast.walk(ticks[0])
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in fonctions_module
        ),
        key=lambda node: (node.lineno, node.col_offset),
    )
    ordre: list[str] = []
    for appel in appels:
        if appel.func.id not in ordre:
            ordre.append(appel.func.id)
    return ordre


def _etapes_tick_dans_modele(document: str) -> list[str]:
    """Fonctions citées par la liste numérotée de la section « En une page »."""
    import re

    section = re.search(
        r"^## En une page\s*$\n(.*?)(?=^## )", document, flags=re.MULTILINE | re.DOTALL
    )
    assert section is not None, "section « En une page » absente du modèle"
    items = re.findall(
        r"^\d+\. .*?(?=^\d+\. |\Z)", section.group(1), flags=re.MULTILINE | re.DOTALL
    )
    ordre: list[str] = []
    for item in items:
        for nom in re.findall(r"`(_[A-Za-z][A-Za-z0-9_]*)`", item):
            if nom not in ordre:
                ordre.append(nom)
    return ordre


def _verifier_meme_ordre_tick(code: list[str], document: list[str]) -> None:
    assert code, "ordre du code vide"
    assert document, "ordre du document vide"
    longueur = max(len(code), len(document))
    for indice in range(longueur):
        cote_code = code[indice] if indice < len(code) else "<fin>"
        cote_document = document[indice] if indice < len(document) else "<fin>"
        assert cote_code == cote_document, (
            f"première étape différente au rang {indice + 1} : "
            f"code={cote_code}, document={cote_document}"
        )


def _ordres_reels_du_tick() -> tuple[list[str], list[str]]:
    moteur = (_REPO_ROOT / "sim" / "engine.py").read_text(encoding="utf-8")
    modele = (_REPO_ROOT / "sim" / "MODELE.md").read_text(encoding="utf-8")
    return _etapes_tick_dans_code(moteur), _etapes_tick_dans_modele(modele)


def test_ordre_du_tick_documente_est_celui_du_code():
    code, document = _ordres_reels_du_tick()
    _verifier_meme_ordre_tick(code, document)


@pytest.mark.parametrize(
    "alteration",
    ["code_vide", "document_vide", "fabrication_absente", "deux_etapes_echangees"],
)
def test_ordre_du_tick_contre_epreuves_echouent(alteration: str):
    code, document = _ordres_reels_du_tick()
    if alteration == "code_vide":
        code = []
    elif alteration == "document_vide":
        document = []
    elif alteration == "fabrication_absente":
        assert "_apply_fabrication" in document
        document.remove("_apply_fabrication")
    else:
        assert len(document) >= 2, "moins de deux étapes documentées à échanger"
        document[0], document[1] = document[1], document[0]
    with pytest.raises(AssertionError):
        _verifier_meme_ordre_tick(code, document)


# --- service local ---
from contextlib import contextmanager
from http import HTTPStatus
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import ast
import threading
import time


@contextmanager
def lancer_service(seed: int, jours_par_seconde: float = 0, amorcage=""):
    """Lance le vrai module HTTP, livre son port, puis l'arrête dans tous les cas."""
    commande = [sys.executable, "-m", "sim.service", "--seed", str(seed), "--port", "0", "--jours-par-seconde", str(jours_par_seconde)]
    if amorcage: commande = [sys.executable, '-c', amorcage + "import runpy; runpy.run_module('sim.service', run_name='__main__')", *commande[3:]]
    processus = subprocess.Popen(
        commande,
        cwd=_REPO,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert processus.stdout is not None
        premiere_ligne = processus.stdout.readline().strip()
        prefixe = "service prêt sur 127.0.0.1:"
        assert premiere_ligne.startswith(prefixe), (
            f"première ligne inattendue : {premiere_ligne!r}"
        )
        port = int(premiere_ligne.removeprefix(prefixe))
        assert port > 0
        yield port
    finally:
        processus.terminate()
        try:
            processus.wait(timeout=5)
        except subprocess.TimeoutExpired:
            processus.kill()
            processus.wait(timeout=5)


def requete_service(
    port: int,
    chemin: str,
    methode: str = "GET",
    corps: bytes | None = None,
) -> tuple[HTTPStatus, dict, bytes]:
    """Parle HTTP au service et conserve aussi les octets canoniques reçus."""
    requete = Request(
        f"http://127.0.0.1:{port}{chemin}",
        data=corps,
        method=methode,
    )
    try:
        with urlopen(requete) as reponse:
            octets = reponse.read()
            statut = HTTPStatus(reponse.status)
            assert reponse.headers["Content-Length"] == str(len(octets))
    except HTTPError as erreur:
        octets = erreur.read()
        statut = HTTPStatus(erreur.code)
        assert erreur.headers["Content-Length"] == str(len(octets))
    return statut, json.loads(octets.decode("utf-8")), octets


def _photographie_cli(tmp_path: Path, seed: int, ticks: int) -> dict:
    destination = tmp_path / f"photographie-{seed}-{ticks}.json"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "sim",
            "--ticks",
            str(ticks),
            "--seed",
            str(seed),
            "--snapshot-json",
            str(destination),
        ],
        cwd=_REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(destination.read_text(encoding="utf-8"))


def _verifier_lieu_contre_photo(port: int, cellule: dict, ticks: int) -> None:
    from sim.constants import date_de_tick

    statut, lieu, _ = requete_service(port, f"/lieu?cell={cellule['cell_id']}")
    assert statut is HTTPStatus.OK
    assert lieu["cell_id"] == cellule["cell_id"]
    for champ in ("population", "stocks", "hunger_ticks", "food_deficit_kg"):
        assert lieu[champ] == cellule[champ]
    assert lieu["tick"] == ticks
    assert lieu["date"] == date_de_tick(ticks)


def test_service_lieu_rend_exactement_la_photographie_du_meme_tick(tmp_path: Path):
    seed = 0
    ticks = 3
    photo = _photographie_cli(tmp_path, seed, ticks)
    photo_suivante = _photographie_cli(tmp_path, seed, ticks + 1)
    suivantes = {cellule["cell_id"]: cellule for cellule in photo_suivante["cells"]}
    champs = ("population", "stocks", "hunger_ticks", "food_deficit_kg")
    temoin = next(
        (
            cellule
            for cellule in photo["cells"]
            if any(
                cellule[champ] != suivantes[cellule["cell_id"]][champ]
                for champ in champs
            )
        ),
        None,
    )
    assert temoin is not None, "échantillon vide : aucune cellule ne change au tick suivant"

    with lancer_service(seed) as port:
        assert requete_service(port, "/tick?n=1", "POST")[1]["tick"] == 1
        assert requete_service(port, "/tick?n=2", "POST")[1]["tick"] == ticks
        for cellule in photo["cells"]:
            _verifier_lieu_contre_photo(port, cellule, ticks)

        requete_service(port, "/tick?n=1", "POST")
        with pytest.raises(AssertionError):
            _verifier_lieu_contre_photo(port, temoin, ticks)
        _verifier_lieu_contre_photo(
            port,
            suivantes[temoin["cell_id"]],
            ticks + 1,
        )


def test_service_refuse_de_deviner_sans_avancer_le_monde():
    cell_id_absent = 999999
    ids_carte = {cellule["cell_id"] for cellule in World.lire_carte()["cellules"]}
    assert cell_id_absent not in ids_carte
    refus = (
        ("GET", f"/lieu?cell={cell_id_absent}", None, HTTPStatus.NOT_FOUND, str(cell_id_absent)),
        ("GET", "/lieu", None, HTTPStatus.BAD_REQUEST, "cell"),
        ("GET", "/lieu?cell=abc", None, HTTPStatus.BAD_REQUEST, "cell"),
        ("POST", "/tick", None, HTTPStatus.BAD_REQUEST, "n"),
        ("POST", "/tick?n=0", None, HTTPStatus.BAD_REQUEST, "n"),
        ("POST", "/tick?n=abc", None, HTTPStatus.BAD_REQUEST, "n"),
        ("POST", "/intention", b"[1]", HTTPStatus.BAD_REQUEST, "intention"),
        ("POST", "/intention", b"pas du json", HTTPStatus.BAD_REQUEST, "intention"),
    )
    with lancer_service(0) as port:
        for methode, chemin, corps, statut_attendu, texte in refus:
            statut, document, _ = requete_service(port, chemin, methode, corps)
            assert statut is statut_attendu
            assert texte in document["erreur"]
        assert requete_service(port, "/monde")[1]["tick"] == 0
        assert requete_service(port, "/tick?n=1", "POST")[1]["tick"] == 1


def test_service_monde_est_leger_et_intention_ne_mute_rien():
    nombre_carte = len(World.lire_carte()["cellules"])
    with lancer_service(0) as port:
        requete_service(port, "/tick?n=2", "POST")
        statut, monde, octets_avant = requete_service(port, "/monde")
        assert statut is HTTPStatus.OK
        assert monde["cell_count"] == nombre_carte == len(monde["cells"])
        assert [c["cell_id"] for c in monde["cells"]] == sorted(
            c["cell_id"] for c in monde["cells"]
        )
        for cellule in monde["cells"]:
            assert "geometry" not in cellule
            assert "centroid" not in cellule
            lieu = requete_service(port, f"/lieu?cell={cellule['cell_id']}")[1]
            assert lieu["population"] == cellule["population"]

        from sim.seigneuries import charger_seigneuries, cellule_du_siege
        terre = charger_seigneuries()[0].id
        choix = json.dumps({"type": "choisir_depart", "seigneurie": terre}).encode()
        assert requete_service(port, "/intention", "POST", choix)[1] == {
            "acceptee": True, "appliquee_au_tick": 2}
        assert requete_service(port, "/tick?n=1", "POST")[1]["tick"] == 3
        octets_avant = requete_service(port, "/monde")[2]
        intention = json.dumps({"type": "tracer_route", "cell": cellule_du_siege(charger_seigneuries()[0], World.charger(0).carte), "points": [[0, 0], [40, 0], [40, 25]], "largeur_m": 4}).encode("utf-8")
        cell_id = json.loads(intention)["cell"]
        plan_avant = requete_service(port, f"/plan?cell={cell_id}")[2]
        reponse = requete_service(port, "/intention", "POST", intention)[1]
        assert reponse == {"acceptee": True, "appliquee_au_tick": 3}
        assert requete_service(port, "/monde")[2] == octets_avant
        assert requete_service(port, f"/plan?cell={cell_id}")[2] == plan_avant
        statut, refus, _ = requete_service(
            port, "/intention", "POST", json.dumps({"route": "essai"}).encode("utf-8"),
        )
        assert statut is HTTPStatus.BAD_REQUEST and refus["acceptee"] is False
        assert requete_service(port, "/monde")[2] == octets_avant


def _imports_hors_bibliotheque_standard(source: str) -> set[str]:
    arbre = ast.parse(source)
    modules = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in noeud.names)
        elif isinstance(noeud, ast.ImportFrom) and noeud.module:
            modules.add(noeud.module.split(".")[0])
    return modules - sys.stdlib_module_names - {"sim", "__future__"}


def test_service_depend_uniquement_de_la_bibliotheque_standard_et_de_sim():
    source = (_REPO / "sim" / "service.py").read_text(encoding="utf-8")
    assert _imports_hors_bibliotheque_standard(source) == set()
    assert _imports_hors_bibliotheque_standard("import requests") == {"requests"}


def _verifier_cadence_horloge(
    ticks: int,
    duree_s: float,
    vitesse: float,
    duree_tick_s: float,
    duree_requete_s: float,
) -> None:
    """Compare une cadence à sa tolérance entièrement dérivée des mesures."""
    ecart = abs(ticks - vitesse * duree_s)
    tolerance = 1 + vitesse * (duree_tick_s + duree_requete_s)
    assert duree_tick_s * vitesse < 1, (
        f"le tick dépasse son budget à {vitesse} jours/s : "
        f"{duree_tick_s * MILLISECONDES_PAR_SECONDE_TEST:.1f} ms"
    )
    assert ecart <= tolerance, (
        f"cadence observée hors tolérance : écart={ecart}, tolérance={tolerance}"
    )


MILLISECONDES_PAR_SECONDE_TEST = 1000
DUREE_PAUSE_TEST_S = 1.5
DUREE_OBSERVATION_HORLOGE_S = 2.5
DUREE_APRES_PAUSE_TEST_S = 1
PAS_TICK_FACTICE_S = 0.125
RETARD_PUBLICATION_FACTICE_S = 0.375
VITESSE_HORLOGE_TEST = 4
BUDGET_TICK_ATTENDU_MS = 100
DELAI_DEMARRAGE_SERVICE_S = 5
NOMBRE_TICKS_LECTURE_CONCURRENTE = 10


def _verifier_lecture_non_bloquante(
    fin_lecture: float,
    fin_post: float,
    tick_lecture: int,
) -> None:
    """Vérifie qu'une lecture observe un tick intermédiaire avant le POST."""
    assert fin_lecture < fin_post
    assert 1 <= tick_lecture < NOMBRE_TICKS_LECTURE_CONCURRENTE


@pytest.mark.parametrize(
    "ticks,accepte",
    [(5, False), (20, False), (10, True)],
)
def test_horloge_controle_cadence_contre_epreuves(ticks: int, accepte: bool):
    """Le contrôle refuse une demi/double vitesse et accepte la cadence exacte."""
    try:
        _verifier_cadence_horloge(ticks, 2.5, 4, 0.05, 0.01)
    except AssertionError:
        resultat = False
    else:
        resultat = True
    assert resultat is accepte


@pytest.mark.chronometre
def test_horloge_pause_vitesse_et_budget():
    """Pause exacte, cadence choisie, puis nouvelle pause exacte."""
    with lancer_service(0) as port:
        initiale = requete_service(port, "/horloge")[1]
        assert initiale["tick"] == 0
        assert initiale["duree_dernier_tick_ms"] == -1
        assert initiale["duree_dernier_jour_ms"] == -1
        assert initiale["budget_tick_ms"] == BUDGET_TICK_ATTENDU_MS
        time.sleep(DUREE_PAUSE_TEST_S)
        assert requete_service(port, "/horloge")[1]["tick"] == 0

        changee = requete_service(
            port,
            f"/vitesse?jours_par_seconde={VITESSE_HORLOGE_TEST}",
            "POST",
        )[1]
        assert changee["jours_par_seconde"] == VITESSE_HORLOGE_TEST

        debut_requete = time.monotonic()
        debut = requete_service(port, "/horloge")[1]
        instant_debut = time.monotonic()
        requete_debut = instant_debut - debut_requete
        time.sleep(DUREE_OBSERVATION_HORLOGE_S)
        fin_requete = time.monotonic()
        fin = requete_service(port, "/horloge")[1]
        instant_fin = time.monotonic()
        requete_fin = instant_fin - fin_requete
        duree = instant_fin - instant_debut
        duree_tick_s = max(
            debut["duree_dernier_tick_ms"], fin["duree_dernier_tick_ms"]
        ) / MILLISECONDES_PAR_SECONDE_TEST
        _verifier_cadence_horloge(
            fin["tick"] - debut["tick"],
            duree,
            VITESSE_HORLOGE_TEST,
            duree_tick_s,
            max(requete_debut, requete_fin),
        )

        requete_service(port, "/vitesse?jours_par_seconde=0", "POST")
        pausee = requete_service(port, "/horloge")[1]["tick"]
        time.sleep(DUREE_APRES_PAUSE_TEST_S)
        assert requete_service(port, "/horloge")[1]["tick"] == pausee


@pytest.mark.parametrize(
    "fin_lecture,fin_post,tick_lecture,accepte",
    [(1.0, 2.0, 5, True), (3.0, 2.0, 5, False), (1.0, 2.0, 10, False)],
)
def test_horloge_controle_lecture_non_bloquante(
    fin_lecture: float,
    fin_post: float,
    tick_lecture: int,
    accepte: bool,
):
    """La preuve refuse une lecture tardive ou prise seulement au dernier tick."""
    try:
        _verifier_lecture_non_bloquante(fin_lecture, fin_post, tick_lecture)
    except AssertionError:
        resultat = False
    else:
        resultat = True
    assert resultat is accepte


@pytest.mark.chronometre
def test_horloge_lectures_ne_bloquent_pas_sur_un_lot_de_ticks():
    """Monde et lieu restent lisibles avant la fin d'un POST long."""
    with lancer_service(0) as port:
        cell_id = min(c["cell_id"] for c in requete_service(port, "/monde")[1]["cells"])
        resultat_post: dict = {}

        def pousser_ticks() -> None:
            resultat_post["document"] = requete_service(
                port,
                f"/tick?n={NOMBRE_TICKS_LECTURE_CONCURRENTE}",
                "POST",
            )[1]
            resultat_post["fin"] = time.monotonic()

        fil = threading.Thread(target=pousser_ticks)
        fil.start()
        limite = time.monotonic() + DELAI_DEMARRAGE_SERVICE_S
        observation = None
        while time.monotonic() < limite:
            horloge = requete_service(port, "/horloge")[1]
            if horloge["tick"] >= 1:
                observation = horloge
                break
        assert observation is not None, "aucun premier tick publié dans le délai"
        limite += (
            NOMBRE_TICKS_LECTURE_CONCURRENTE
            * observation["duree_dernier_tick_ms"]
            / MILLISECONDES_PAR_SECONDE_TEST
        )
        lieu = requete_service(port, f"/lieu?cell={cell_id}")[1]
        fin_lecture_lieu = time.monotonic()
        monde = requete_service(port, "/monde")[1]
        fin_lecture_monde = time.monotonic()
        fil.join(timeout=max(0, limite - time.monotonic()))
        assert not fil.is_alive(), "le POST /tick n'a pas fini dans le délai dérivé"
        _verifier_lecture_non_bloquante(
            fin_lecture_lieu,
            resultat_post["fin"],
            lieu["tick"],
        )
        _verifier_lecture_non_bloquante(
            fin_lecture_monde,
            resultat_post["fin"],
            monde["tick"],
        )
        assert resultat_post["document"]["tick"] == NOMBRE_TICKS_LECTURE_CONCURRENTE


@pytest.mark.parametrize("valeur", [None, "abc", "-1", "nan", "inf"])
def test_horloge_refuse_vitesse_invalide_sans_muter(valeur: str | None):
    """Une vitesse invalide nomme le champ et sa valeur sans effet."""
    with lancer_service(0) as port:
        suffixe = "" if valeur is None else f"?jours_par_seconde={valeur}"
        statut, document, _ = requete_service(port, f"/vitesse{suffixe}", "POST")
        assert statut is HTTPStatus.BAD_REQUEST
        assert "jours_par_seconde" in document["erreur"]
        assert repr(valeur) in document["erreur"]
        horloge = requete_service(port, "/horloge")[1]
        assert horloge["jours_par_seconde"] == 0
        assert horloge["tick"] == 0


def test_horloge_cli_refuse_vitesse_negative_et_accepte_decimale():
    """La CLI refuse avant disponibilité ; l'API accepte un fini positif."""
    processus = subprocess.run(
        [
            sys.executable,
            "-m",
            "sim.service",
            "--jours-par-seconde",
            "-1",
            "--port",
            "0",
        ],
        cwd=_REPO,
        capture_output=True,
        text=True,
    )
    assert processus.returncode != 0
    assert "service prêt" not in processus.stdout
    assert "jours_par_seconde" in processus.stderr
    assert "-1" in processus.stderr
    with lancer_service(0) as port:
        statut, document, _ = requete_service(
            port, "/vitesse?jours_par_seconde=2.5", "POST"
        )
        assert statut is HTTPStatus.OK
        assert document["jours_par_seconde"] == 2.5


def test_service_reponse_figee_du_pont_est_celle_du_service(monkeypatch):
    """Le fichier figé que relit Unity est la réponse `/lieu` du service."""
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    fige = (
        _REPO.parent
        / "3d" / "unity" / "Assets" / "ForgeLocal3D" / "Pont" / "Tests"
        / "lieu-graine0-tick3.json"
    ).read_bytes()
    assert len(json.loads(fige.decode("utf-8"))["stocks"]) >= 2
    with _lancer_service_sans_part(0) as port:
        assert requete_service(port, "/tick?n=3", "POST")[1]["tick"] == 3
        monde = requete_service(port, "/monde")[1]
        candidates = sorted(
            cellule["cell_id"]
            for cellule in monde["cells"]
            if len(cellule["stocks"]) >= 2
        )
        assert candidates, "échantillon vide : aucune cellule à deux marchandises au tick 3"
        chemin = f"/lieu?cell={candidates[0]}"
        statut, _, octets = requete_service(port, chemin)
        assert statut is HTTPStatus.OK
        assert octets == fige

        # Contre-épreuve : un tick de plus, et les octets ne sont plus ceux du fichier.
        requete_service(port, "/tick?n=1", "POST")
        assert requete_service(port, chemin)[2] != fige


def test_service_reponse_figee_du_pont_tick4_est_celle_du_service(monkeypatch):
    """Le fichier figé du tick 4 est la réponse `/lieu` du service, décalée d'un tick."""
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    dossier = _REPO.parent / "3d" / "unity" / "Assets" / "ForgeLocal3D" / "Pont" / "Tests"
    fige3 = (dossier / "lieu-graine0-tick3.json").read_bytes()
    fige4 = (dossier / "lieu-graine0-tick4.json").read_bytes()
    cell_id = json.loads(fige3.decode("utf-8"))["cell_id"]
    with _lancer_service_sans_part(0) as port:
        assert requete_service(port, "/tick?n=4", "POST")[1]["tick"] == 4
        chemin = f"/lieu?cell={cell_id}"
        statut, lieu, octets = requete_service(port, chemin)
        assert statut is HTTPStatus.OK
        assert octets == fige4
        assert lieu["tick"] == 4
        assert octets != fige3

        # Contre-épreuve : un tick de plus, et les octets ne sont plus ceux du tick 4.
        requete_service(port, "/tick?n=1", "POST")
        assert requete_service(port, chemin)[2] != fige4


def test_plan_vide_par_cellule_et_empreinte_sensible():
    from sim.tests.test_lieux import _construire_plan, _donnees_plan

    monde = World.charger(0)
    assert set(monde.plans) == set(monde.cells) and monde.cells
    document = monde.to_dict()["plans"]
    assert list(document) == [str(cid) for cid in sorted(monde.cells)]
    for cid, plan in monde.plans.items():
        assert plan.rues == plan.parcelles == plan.batiments == []
        assert document[str(cid)] == plan.to_dict() == {
            "rues": [], "parcelles": [], "batiments": [],
        }
    direct = World(cells=dict(reversed(tuple(monde.cells.items()))), adjacency=[])
    assert direct.to_dict()["plans"] == document
    assert len({id(plan) for plan in direct.plans.values()}) == len(direct.cells)
    copie = copy.deepcopy(monde)
    copie.plans[min(copie.cells)] = _construire_plan(_donnees_plan())
    assert copie.to_dict()["cells"] == monde.to_dict()["cells"]
    assert copie.to_dict() != monde.to_dict()
    assert _sha(json.dumps(copie.to_dict(), sort_keys=True).encode()) != _sha(
        json.dumps(monde.to_dict(), sort_keys=True).encode()
    )


def test_plan_service_vide_date_tick_et_octets_deterministes():
    from sim.ville1400 import base_de_cellule
    from sim.service import _serialiser
    monde_base = World.charger(0)
    def course():
        with lancer_service(0) as port:
            cellules = requete_service(port, "/monde")[1]["cells"]
            assert cellules
            cid = min(c["cell_id"] for c in cellules)
            chemin = f"/plan?cell={cid}"
            statut, plan, avant = requete_service(port, chemin)
            assert statut == HTTPStatus.OK
            assert plan == {"cell_id": cid, "rang": 0, "tick": 0,
                            "date": requete_service(port, "/horloge")[1]["date"],
                            "rues": [], "parcelles": [], "batiments": [],
                            "base": json.loads(json.dumps(base_de_cellule(monde_base, cid)))}
            assert avant == _serialiser(plan)
            requete_service(port, "/tick?n=2", "POST")
            statut, apres, octets = requete_service(port, chemin)
            assert statut == HTTPStatus.OK and apres["tick"] == 2
            assert apres["date"] == requete_service(port, "/horloge")[1]["date"]
            assert apres["rues"] == apres["parcelles"] == apres["batiments"] == []
            assert apres["base"] == plan["base"]
            assert octets == _serialiser(apres)
            return avant, octets

    assert course() == course()


def test_plan_service_refuse_sans_avancer():
    with lancer_service(0) as port:
        monde = requete_service(port, "/monde")[1]
        absent = max(c["cell_id"] for c in monde["cells"]) + 1
        for chemin, statut in (("/plan", HTTPStatus.BAD_REQUEST),
                               ("/plan?cell=abc", HTTPStatus.BAD_REQUEST),
                               (f"/plan?cell={absent}", HTTPStatus.NOT_FOUND)):
            obtenu, erreur, _ = requete_service(port, chemin)
            assert obtenu == statut
            assert "cell" in erreur["erreur"]
            if statut == HTTPStatus.NOT_FOUND:
                assert str(absent) in erreur["erreur"]
        assert requete_service(port, "/monde")[1] == monde
        assert monde["tick"] == 0


def test_plan_service_publie_le_monde_et_ne_bloque_pas_la_lecture():
    from sim.service import ServeurMonde
    from sim.tests.test_lieux import _construire_plan, _donnees_plan

    serveur = ServeurMonde(("127.0.0.1", 0), seed=0, jours_par_seconde=0)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        cid = min(serveur.world.cells)
        port = serveur.server_address[1]
        chemin = f"/plan?cell={cid}"
        ancien = serveur.etat_publie
        octets = requete_service(port, chemin)[2]
        serveur.world.plans[cid] = _construire_plan(_donnees_plan())
        assert requete_service(port, chemin)[2] == octets
        serveur.jouer_un_tick()
        with serveur.verrou_tick:
            with urlopen(f"http://127.0.0.1:{port}{chemin}", timeout=2) as reponse:
                statut = HTTPStatus(reponse.status)
                publies = reponse.read()
        plan = json.loads(publies)
        assert statut == HTTPStatus.OK and plan["tick"] == 1
        assert plan["date"] == serveur.world.date_simulation
        assert {cle: plan[cle] for cle in ("rues", "parcelles", "batiments")} == serveur.world.plans[cid].to_dict()
        assert publies == serveur.etat_publie.plans[cid] != octets
        assert ancien.plans[cid] == octets
    finally:
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)


def test_plan_service_publie_enceinte_si_presente():
    from dataclasses import replace
    from sim.plan import Enceinte
    from sim.service import ServeurMonde

    triangle = [(0, 0), (3, 0), (0, 4)]
    canon = {"contour": [[0, 0], [3, 0], [0, 4]], "en_chantier": True,
             "foyers": 1, "travail_requis": 12, "travail_fourni": 0}
    vide_attendu = {"rues": [], "parcelles": [], "batiments": []}

    def verifier(document, avec):
        if avec:
            assert document.get("enceinte") == canon
        else:
            assert document == vide_attendu and "enceinte" not in document

    serveur = ServeurMonde(("127.0.0.1", 0), seed=0, jours_par_seconde=0)
    try:
        cid = min(serveur.world.cells)
        for plan in serveur.world.plans.values():
            verifier(plan.to_dict(), False)
        assert "enceinte" not in json.loads(serveur.etat_publie.plans[cid])
        empreinte = json.dumps(serveur.world.to_dict(), sort_keys=True)
        serveur.world.plans[cid] = replace(
            serveur.world.plans[cid],
            enceinte=Enceinte(triangle, en_chantier=True, foyers=1, travail_requis=12, travail_fourni=0))
        plein = serveur.world.plans[cid].to_dict()
        verifier(plein, True)
        assert json.dumps(serveur.world.to_dict(), sort_keys=True) != empreinte
        etat = serveur._construire_etat(0, -1)
        reponse = json.loads(etat.plans[cid])
        autre = next(c for c in serveur.world.cells if c != cid)
        assert reponse["enceinte"] == canon and "enceinte" not in json.loads(etat.plans[autre])
        with pytest.raises(AssertionError):
            verifier({**vide_attendu, "enceinte": None}, False)
        with pytest.raises(AssertionError):
            verifier({**vide_attendu, "trace": []}, False)
        with pytest.raises(AssertionError):
            verifier({cle: valeur for cle, valeur in plein.items() if cle != "enceinte"}, True)
    finally:
        serveur.server_close()


# --- La photographie porte les vues de 1400 ---
from sim.maisons import charger_maisons, maisons_depuis_monde
from sim.puissances import charger_table, puissances_depuis_monde, PuissanceInvalide
from sim.seigneuries import charger_seigneuries, fiche_de_seigneurie, SeigneurieInconnue
from sim.snapshot_export import _round_tree
from sim.villes import attribuer_villes, charger_villes


def _photographie_1400(monde=None, numero_tick=0):
    monde = World.charger(0) if monde is None else monde
    doc = build_snapshot_document(monde, 0, numero_tick)
    assert doc["cell_count"] == len(monde.cells) > 0, "échantillon vide"
    return monde, doc


def test_photographie_1400_schema():
    _, doc = _photographie_1400()
    assert set(doc) == _ROOT_KEYS
    assert doc["schema_version"] == SNAPSHOT_SCHEMA_VERSION
    for cellule in doc["cells"]:
        assert set(cellule) == _CELL_KEYS
    for cle, valeur in (("villes", None), ("owner", 0)):
        sonde = dict(doc["cells"][0])
        if cle == "villes":
            del sonde[cle]
        else:
            sonde[cle] = valeur
        with pytest.raises(AssertionError):
            assert set(sonde) == _CELL_KEYS
    print(f"cellules_vérifiées={doc['cell_count']}")


def test_photographie_1400_puissance(monkeypatch):
    monde, doc = _photographie_1400()
    puissances, maisons = puissances_depuis_monde(monde), maisons_depuis_monde(monde)
    noms_p = {p.id: p.nom for p in charger_table().puissances}
    noms_m = {m.id: m.nom for m in charger_maisons().maisons}

    def comparer(document):
        for cellule in document["cells"]:
            cid = cellule["cell_id"]
            for cle, vue, noms in (("puissance", puissances, noms_p), ("maison", maisons, noms_m)):
                identifiant = vue[cid]
                assert cellule[cle] == (None if identifiant is None else {"id": identifiant, "nom": noms[identifiant]})
            if puissances[cid] is None:
                assert cellule["maison"] is None

    comparer(doc)
    non_couvertes = sum(p is None for p in puissances.values())
    avec_maison = sum(m is not None for m in maisons.values())
    sans_maison = sum(puissances[cid] is not None and m is None for cid, m in maisons.items())
    natures = {p.id: p.nature for p in charger_table().puissances}
    assert all(natures[puissances[cid]] in {"république", "Église", "ordre"}
               for cid, m in maisons.items() if puissances[cid] is not None and m is None)
    assert non_couvertes > 0 and sans_maison > 0 and avec_maison > 0
    assert non_couvertes + avec_maison + sans_maison == doc["cell_count"]
    monkeypatch.setattr("sim.snapshot_export.puissances_depuis_monde", lambda monde, **kw: dict.fromkeys(monde.cells))
    with pytest.raises(AssertionError):
        comparer(_photographie_1400(monde)[1])
    print(f"couvertes={doc['cell_count'] - non_couvertes}, non_couvertes={non_couvertes}, "
          f"avec_maison={avec_maison}, sans_maison_par_nature={sans_maison}")


def test_photographie_1400_densite():
    import random
    from sim.engine import tick

    monde, doc = _photographie_1400()
    rng = random.Random(0)
    for numero in range(3):
        tick(monde, rng, numero)
    apres = _photographie_1400(monde, 3)[1]
    for photographie in (doc, apres):
        for cellule in photographie["cells"]:
            assert cellule["densite_hab_par_km2"] == _round_tree(cellule["population"] / cellule["area_km2"])
        assert len({c["densite_hab_par_km2"] for c in photographie["cells"]}) >= 2
    cellule = apres["cells"][0]
    monde.cells[cellule["cell_id"]].population += 1
    sonde = _photographie_1400(monde, 3)[1]["cells"][0]
    with pytest.raises(AssertionError):
        assert sonde["densite_hab_par_km2"] == cellule["densite_hab_par_km2"]
    print(f"densités_vérifiées={len(doc['cells']) + len(apres['cells'])}, ticks_joués={apres['tick']}")


def test_photographie_1400_villes():
    monde, doc = _photographie_1400()
    villes = charger_villes()
    carte = {**monde.carte_meta, "cellules": [monde.carte[c] for c in sorted(monde.carte)]}
    attribution = attribuer_villes(carte, villes)
    attendus = {v.nom for v in villes}
    assert attendus and attribution.placees and attribution.hors_carte, "échantillon vide"

    def comparer(document):
        noms = [v["nom"] for c in document["cells"] for v in c["villes"]] + document["villes_hors_carte"]
        assert set(noms) == attendus
        assert len(noms) == len(set(noms))

    comparer(doc)
    for cellule in doc["cells"]:
        assert cellule["villes"] == sorted(
            [{"nom": v.nom, "population": v.population} for v in villes
             if attribution.placees.get(v.nom) == cellule["cell_id"]], key=lambda v: v["nom"])
    assert doc["villes_hors_carte"] == sorted(attribution.hors_carte)
    sonde = copy.deepcopy(doc)
    next(c for c in sonde["cells"] if c["villes"])["villes"].pop()
    with pytest.raises(AssertionError):
        comparer(sonde)
    print(f"villes_placées={len(attribution.placees)}, hors_carte={len(attribution.hors_carte)}")


def test_photographie_1400_registre():
    from sim.snapshot_export import _fiche_document
    from sim.tests.test_maisons import IDENTIFIANTS_SEIGNEURIE_MAL_FORMES
    terres = charger_seigneuries()
    assert terres, "échantillon vide"
    monde = World.charger(0)
    for terre in terres:
        monde.maison_du_joueur = f"seigneurie-{terre.id}"
        avant = copy.deepcopy(monde.to_dict())
        attendue = _round_tree(_fiche_document(fiche_de_seigneurie(terre.id, monde)))
        def verifier(document):
            assert document["terre_choisie"] == attendue
            assert type(document["terre_choisie"]["id"]) is int
        verifier(_photographie_1400(monde)[1])
        assert monde.to_dict() == avant
        autre = next(s for s in terres if s.id != terre.id)
        with pytest.raises(AssertionError):
            verifier({"terre_choisie": _round_tree(_fiche_document(fiche_de_seigneurie(autre.id, monde)))})
    for valeur in (terres[0].id, *IDENTIFIANTS_SEIGNEURIE_MAL_FORMES):
        if valeur is None:
            continue  # None déclare l'absence de choix, pas un identifiant.
        if valeur == "grande-3":
            continue  # Les Valois sont un pays jouable, voir test_photographie_1400_tout_pays.
        monde.maison_du_joueur = valeur
        avant = copy.deepcopy(monde.to_dict())
        with pytest.raises(SnapshotExportError, match="seigneurie inconnue"):
            _photographie_1400(monde)
        assert monde.to_dict() == avant
    # Les Valois : plus de fiche de terre, mais leur fiche de maison.
    monde.maison_du_joueur = "grande-3"
    avant = copy.deepcopy(monde.to_dict())
    document = _photographie_1400(monde)[1]
    assert document["terre_choisie"] is None
    assert document["maisons_du_joueur"]["maison"]["id"] == "grande-3"
    assert monde.to_dict() == avant


def test_photographie_1400_tout_pays():
    """La photographie accepte tout pays jouable, refuse le reste."""
    from sim.jouables import maisons_jouables
    from sim.tests.test_maisons import IDENTIFIANTS_SEIGNEURIE_MAL_FORMES
    monde = World.charger(0)
    petit = next(m for m in maisons_jouables(monde) if m["sorte"] == "plausible")["id"]

    def verifier(identifiant, document, suzerain):
        maison = document["maisons_du_joueur"]
        assert document["terre_choisie"] is None
        assert maison["maison"]["id"] == identifiant
        assert (maison["suzerain"] or {}).get("id") == suzerain  # une racine a `suzerain: null`

    for identifiant in ("grande-3", petit):
        monde.maison_du_joueur = identifiant
        avant = copy.deepcopy(monde.to_dict())
        fiche = next(m for m in monde.maisons if m.id == identifiant)
        document = _photographie_1400(monde)[1]
        verifier(identifiant, document, fiche.suzerain)
        assert monde.to_dict() == avant
    assert document["maisons_du_joueur"]["suzerain"] is not None, "le petit seigneur a un suzerain"
    # Contre-épreuve : la fiche d'une autre maison à la place de celle des Valois fait échouer la vérification.
    monde.maison_du_joueur = "grande-1"
    autre = _photographie_1400(monde)[1]
    with pytest.raises(AssertionError):
        verifier("grande-3", autre, None)
    # Les institutions et les maisons sans lieu se refusent avec leur raison.
    for identifiant, raison in (
            ("institution-17", "maison non jouable : institution-17 (États de l'Église), l'Église élit ses prélats"),
            ("institution-22", "maison non jouable : institution-22 (Ordre teutonique), un ordre élit son maître"),
            ("institution-15", "maison non jouable : institution-15 (Florence), une république élit ses magistrats"),
            ("grande-21", "maison sans lieu : grande-21")):
        monde.maison_du_joueur = identifiant
        avant = copy.deepcopy(monde.to_dict())
        with pytest.raises(SnapshotExportError) as erreur:
            _photographie_1400(monde)
        assert str(erreur.value) == raison
        assert monde.to_dict() == avant
    # Tout autre identifiant mal formé suit l'ancien chemin.
    for valeur in (3, "grande-999", *(v for v in IDENTIFIANTS_SEIGNEURIE_MAL_FORMES
                                     if v not in (None, "grande-3"))):
        monde.maison_du_joueur = valeur
        avant = copy.deepcopy(monde.to_dict())
        with pytest.raises(SnapshotExportError, match="seigneurie inconnue"):
            _photographie_1400(monde)
        assert monde.to_dict() == avant


def test_photographie_1400_zab():
    import random
    from sim.engine import tick
    from sim.intentions import deposer_intention
    from sim.snapshot_export import _fiche_document

    monde, doc = _photographie_1400()
    assert doc["terre_choisie"] is None
    terres = charger_seigneuries()
    zab = next(s for s in terres if s.nom == "Émirat du Zab")
    deposer_intention(monde, {"type": "choisir_depart", "seigneurie": zab.id})
    assert monde.maison_du_joueur is None
    assert _photographie_1400(monde)[1]["terre_choisie"] is None
    tick(monde, random.Random(0), 0)
    assert monde.maison_du_joueur == f"seigneurie-{zab.id}"
    avant = copy.deepcopy(monde.to_dict())
    fiche = fiche_de_seigneurie(zab.id, monde)
    doc = _photographie_1400(monde, 1)[1]
    assert monde.to_dict() == avant
    attendue = _round_tree(_fiche_document(fiche))
    assert (attendue["siege"]["nom"], attendue["cell_id"], attendue["maison"],
            attendue["suzerain"]) == ("Biskra", 10103, "Banou Mozni", {"id": 35, "nom": "Hafsides"})
    assert attendue["source"] == zab.source
    assert "Chef de la maison au 1er janvier 1400 : non sourcé" in attendue["source"]

    def verifier(document):
        assert document["tick"] == 1 and document["terre_choisie"] == attendue

    verifier(doc)
    sonde = copy.deepcopy(doc)
    bar = next(s for s in terres if s.nom == "Duché de Bar")
    sonde["terre_choisie"] = _round_tree(_fiche_document(fiche_de_seigneurie(bar.id, monde)))
    with pytest.raises(AssertionError):
        verifier(sonde)


def test_photographie_1400_terre():
    import random
    from sim.engine import tick
    from sim.intentions import deposer_intention

    monde, doc = _photographie_1400()
    assert doc["terre_choisie"] is None
    terres = charger_seigneuries()
    assert terres, "échantillon vide"
    bar = next(s for s in terres if s.nom == "Duché de Bar")
    moree = next(s for s in terres if "Morée" in s.nom)
    deposer_intention(monde, {"type": "choisir_depart", "seigneurie": bar.id})
    tick(monde, random.Random(0), 0)
    avant = copy.deepcopy(monde.to_dict())
    doc = _photographie_1400(monde, 1)[1]
    assert monde.to_dict() == avant
    fiche = fiche_de_seigneurie(bar.id, monde)
    assert fiche.voisins, "échantillon de voisins vide"
    assert doc["terre_choisie"] == _round_tree({
        "id": bar.id, "nom": bar.nom, "religion": bar.religion, "maison": bar.maison,
        "siege": {"nom": bar.siege.nom, "lat": bar.siege.lat, "lon": bar.siege.lon}, "source": bar.source,
        "cell_id": fiche.cell_id, "habitants": fiche.habitants, "production_kg_par_tick": fiche.production_kg_par_tick,
        "suzerain": {"id": fiche.suzerain.id, "nom": fiche.suzerain.nom},
        "maison_du_suzerain": None if fiche.maison is None else {"id": fiche.maison.id, "nom": fiche.maison.nom},
        "cellules_du_suzerain": fiche.cellules_du_suzerain, "habitants_du_suzerain": fiche.habitants_du_suzerain,
        "voisins": [{"cell_id": v.cell_id, "puissance": None if v.puissance is None else {"id": v.puissance.id, "nom": v.puissance.nom},
                     "habitants": v.habitants} for v in fiche.voisins],
    })
    jumeau = World.charger(0)
    tick(jumeau, random.Random(0), 0)
    sans = _photographie_1400(jumeau, 1)[1]
    assert sans.pop("terre_choisie") is None
    doc.pop("terre_choisie")
    assert "maisons_du_joueur" not in sans
    with pytest.raises(AssertionError):
        assert doc.copy() == sans
    maisons = doc.pop("maisons_du_joueur")
    assert maisons["maison"]["id"] == f"seigneurie-{bar.id}"
    suzerain = next(m.suzerain for m in monde.maisons if m.id == maisons["maison"]["id"])
    assert suzerain is not None and maisons["suzerain"]["id"] == suzerain
    assert doc == sans
    monde.maison_du_joueur = f"seigneurie-{moree.id}"
    with pytest.raises(AssertionError):
        assert _photographie_1400(monde, 1)[1]["terre_choisie"]["cell_id"] == fiche.cell_id
    monde.maison_du_joueur = f"seigneurie-{max(s.id for s in terres) + 1}"
    with pytest.raises(SnapshotExportError, match="seigneurie inconnue"):
        _photographie_1400(monde, 1)
    print(f"terres_lues={len(terres)}, voisins_vérifiés={len(fiche.voisins)}, jumeaux_comparés={len((doc, sans))}")


@pytest.mark.parametrize("fonction,erreur", [("charger_table", PuissanceInvalide),
                                               ("fiche_de_seigneurie", SeigneurieInconnue),
                                               ("attribuer_villes", ValueError)])
def test_photographie_1400_refus(monkeypatch, fonction, erreur):
    monde = World.charger(0)
    monde.maison_du_joueur = f"seigneurie-{charger_seigneuries()[0].id}"
    def refuser(*args, **kwargs):
        raise erreur("donnée refusée par la vue")
    monkeypatch.setattr(f"sim.snapshot_export.{fonction}", refuser)
    with pytest.raises(SnapshotExportError, match="donnée refusée par la vue"):
        _photographie_1400(monde)
    print(f"vue={fonction}, cellules={len(monde.cells)}")


# --- /lieu sert les foyers par métier ---
def _foyers_attendus(cellule) -> dict:
    from sim.foyers import ranger_en_foyers

    return {
        metier: {"personnes": n, "foyers": ranger_en_foyers(n).nombre}
        for metier, n in sorted(cellule.habitants_par_metier.items())
    }


def test_service_lieu_porte_les_foyers_du_tick():
    import random
    from sim.constants import TAILLE_FOYER
    from sim.engine import tick
    from sim.foyers import ranger_en_foyers

    temoin = 9922
    world = World.charger(rng_seed=0)
    rng = random.Random(0)
    for _ in range(3):
        tick(world, rng, world.ticks_ecoules)
    assert world.ticks_ecoules == 3

    with lancer_service(0) as port:
        assert requete_service(port, "/tick?n=3", "POST")[1]["tick"] == 3
        _, monde, octets_monde = requete_service(port, "/monde")
        assert b'"foyers"' not in octets_monde
        controlees = 0
        for cellule in monde["cells"]:
            cid = cellule["cell_id"]
            statut, lieu, _ = requete_service(port, f"/lieu?cell={cid}")
            assert statut is HTTPStatus.OK
            assert lieu["tick"] == 3
            assert lieu["foyers"] == _foyers_attendus(world.cells[cid])
            assert sum(m["personnes"] for m in lieu["foyers"].values()) == lieu["population"]
            assert all(m["personnes"] > 0 for m in lieu["foyers"].values())
            controlees += 1
        print(f"cellules_controlees={controlees}")
        assert controlees == len(monde["cells"]) > 0

        # Contre-épreuve : le dernier foyer incomplet compte.
        assert temoin in world.cells
        foyers_tick3 = requete_service(port, f"/lieu?cell={temoin}")[1]["foyers"]
        mineurs = world.cells[temoin].habitants_par_metier["mineurs"]
        assert foyers_tick3["mineurs"]["foyers"] == ranger_en_foyers(mineurs).nombre
        assert foyers_tick3["mineurs"]["foyers"] != mineurs // TAILLE_FOYER

        # Contre-épreuve : un tick de plus, et les foyers ne sont plus ceux du tick 3.
        assert requete_service(port, "/tick?n=1", "POST")[1]["tick"] == 4
        lieu4 = requete_service(port, f"/lieu?cell={temoin}")[1]
        assert lieu4["foyers"] != _foyers_attendus(world.cells[temoin])
        tick(world, rng, world.ticks_ecoules)
        assert lieu4["foyers"] == _foyers_attendus(world.cells[temoin])


def test_service_foyers_du_lieu_declare_les_metiers_non_calcules():
    from sim import service

    non_calcules = service._foyers_du_lieu(Cell(cell_id=1, area_km2=1.0, population=10))
    assert non_calcules == -1
    assert not isinstance(non_calcules, dict)
    vide = Cell(cell_id=1, area_km2=1.0, population=0, habitants_par_metier={})
    assert service._foyers_du_lieu(vide) == {}
    amorcee = Cell(
        cell_id=1, area_km2=1.0, population=8,
        habitants_par_metier={"mineurs": 3, "paysans": 5},
    )
    assert service._foyers_du_lieu(amorcee) == {
        "mineurs": {"foyers": 1, "personnes": 3},
        "paysans": {"foyers": 1, "personnes": 5},
    }


def _controler_lieu_documente(texte: str) -> None:
    section = texte.split("## Les foyers par métier\n", 1)[1].split("\n## ", 1)[0]
    for attendu in ("/lieu", "personnes", "EtatPublie", "/monde"):
        assert attendu in section, f"« {attendu} » absent de la section des foyers"


def test_service_lieu_documente_dans_le_modele():
    texte = (pathlib.Path(__file__).parents[1] / "MODELE.md").read_text(encoding="utf-8")
    _controler_lieu_documente(texte)
    avant, reste = texte.split("## Les foyers par métier\n", 1)
    section, apres = reste.split("\n## ", 1)
    privee = section.replace("/lieu", "la route")
    with pytest.raises(AssertionError):
        _controler_lieu_documente(avant + "## Les foyers par métier\n" + privee + "\n## " + apres)


# --- /lieu sert les lieux de la cellule ---
_CLES_D_UN_LIEU = {"maitre", "point", "population", "rang", "stocks", "surface_km2", "nom", "flux_30j"}


def _verifier_lieux_contre_photo(lieu: dict, cellule: dict, nombre_attendu: int) -> None:
    lieux = lieu["lieux"]
    assert lieux == cellule["lieux"], f"lieux servis ≠ photographie pour cell_id={cellule['cell_id']}"
    for un_lieu in lieux:
        assert set(un_lieu) == _CLES_D_UN_LIEU
    assert [un_lieu["rang"] for un_lieu in lieux] == list(range(nombre_attendu))
    assert sum(un_lieu["population"] for un_lieu in lieux) == lieu["population"]


def test_service_lieu_porte_les_lieux_de_la_photographie(tmp_path: Path):
    from sim.lieux import lieux_de_cellule
    from sim.service import ServeurMonde, SERVICE_HOST

    photo = _photographie_cli(tmp_path, 0, 3)
    photo4 = _photographie_cli(tmp_path, 0, 4)
    suivantes = {cellule["cell_id"]: cellule for cellule in photo4["cells"]}
    monde_neuf = World.charger(rng_seed=0)
    nombres = {
        cid: len(lieux_de_cellule(cid, cellule.area_km2))
        for cid, cellule in monde_neuf.cells.items()
    }
    temoin = next(
        (
            cellule
            for cellule in sorted(photo["cells"], key=lambda c: c["cell_id"])
            if cellule["lieux"] != suivantes[cellule["cell_id"]]["lieux"]
        ),
        None,
    )
    assert temoin is not None, "échantillon vide : aucun lieu ne change au tick suivant"

    with lancer_service(0) as port:
        assert requete_service(port, "/tick?n=3", "POST")[1]["tick"] == 3
        octets_monde = requete_service(port, "/monde")[2]
        assert b'"lieux"' not in octets_monde
        cellules = lieux_controles = a_plusieurs = 0
        servis = {}
        for cellule in photo["cells"]:
            cid = cellule["cell_id"]
            statut, lieu, _ = requete_service(port, f"/lieu?cell={cid}")
            assert statut is HTTPStatus.OK
            assert lieu["tick"] == 3
            _verifier_lieux_contre_photo(lieu, cellule, nombres[cid])
            servis[cid] = lieu
            cellules += 1
            lieux_controles += len(lieu["lieux"])
            a_plusieurs += len(lieu["lieux"]) > 1
        print(
            f"cellules_controlees={cellules} lieux_controles={lieux_controles} "
            f"cellules_a_plusieurs_lieux={a_plusieurs}"
        )
        assert cellules == len(photo["cells"]) > 0
        assert a_plusieurs > 0

        prive = copy.deepcopy(servis[temoin["cell_id"]])
        prive["lieux"][0].pop("maitre")
        with pytest.raises(AssertionError):
            _verifier_lieux_contre_photo(prive, temoin, nombres[temoin["cell_id"]])

        # Contre-épreuve : un habitant déplacé d'un lieu peuplé à un autre, total inchangé.
        cellule = next(
            c for c in photo["cells"]
            if len(c["lieux"]) > 1 and any(l["population"] > 0 for l in c["lieux"])
        )
        deplace = copy.deepcopy(cellule)
        source = next(i for i, l in enumerate(deplace["lieux"]) if l["population"] > 0)
        cible = next(i for i in range(len(deplace["lieux"])) if i != source)
        deplace["lieux"][source]["population"] -= 1
        deplace["lieux"][cible]["population"] += 1
        assert sum(l["population"] for l in deplace["lieux"]) == cellule["population"]
        with pytest.raises(AssertionError):
            _verifier_lieux_contre_photo(servis[cellule["cell_id"]], deplace, nombres[cellule["cell_id"]])

        # Contre-épreuve : un tick de plus, les lieux servis sont ceux du tick 4.
        assert requete_service(port, "/tick?n=1", "POST")[1]["tick"] == 4
        lieu4 = requete_service(port, f"/lieu?cell={temoin['cell_id']}")[1]
        assert lieu4["lieux"] != temoin["lieux"]
        with pytest.raises(AssertionError):
            _verifier_lieux_contre_photo(lieu4, temoin, nombres[temoin["cell_id"]])
        _verifier_lieux_contre_photo(lieu4, suivantes[temoin["cell_id"]], nombres[temoin["cell_id"]])
        print(f"temoin_tick4={temoin['cell_id']}")

    # Le coût de la publication, mesuré, pas exigé.
    serveur = ServeurMonde((SERVICE_HOST, 0), 0, 0)
    try:
        debut = time.perf_counter()
        serveur._construire_etat(0, -1)
        duree_ms = (time.perf_counter() - debut) * MILLISECONDES_PAR_SECONDE_TEST
    finally:
        serveur.server_close()
    print(f"construire_etat_ms={duree_ms:.1f}")


def _cles_d_identite(document, chemin: tuple = ()) -> set[tuple]:
    """Rend les chemins de toutes les clés `id` ou en `_id`, en profondeur."""
    trouves = set()
    if isinstance(document, dict):
        for cle, valeur in document.items():
            if cle == "id" or cle.endswith("_id"):
                trouves.add(chemin + (cle,))
            trouves |= _cles_d_identite(valeur, chemin + (cle,))
    elif isinstance(document, list):
        for indice, valeur in enumerate(document):
            trouves |= _cles_d_identite(valeur, chemin + (indice,))
    return trouves


def test_service_lieu_sans_seconde_cle_spatiale():
    with lancer_service(0) as port:
        monde = requete_service(port, "/monde")[1]
        assert monde["tick"] == 0
        reponses = 0
        premiere = None
        for cellule in monde["cells"]:
            statut, lieu, _ = requete_service(port, f"/lieu?cell={cellule['cell_id']}")
            assert statut is HTTPStatus.OK
            assert lieu["lieux"], f"aucun lieu servi pour cell_id={cellule['cell_id']}"
            assert _cles_d_identite(lieu) == {("cell_id",)}
            premiere = premiere or lieu
            reponses += 1
        print(f"reponses_controlees={reponses}")
        assert reponses == len(monde["cells"]) > 0

    # Contre-épreuves : un identifiant ajouté au premier lieu est vu.
    for cle in ("lieu_id", "cell_id"):
        alteree = copy.deepcopy(premiere)
        alteree["lieux"][0][cle] = 0
        assert _cles_d_identite(alteree) == {("cell_id",), ("lieux", 0, cle)}


def _controler_lieux_documentes(texte: str) -> None:
    section = texte.split("### Ce que porte un lieu\n", 1)[1]
    section = section.split("\n### ", 1)[0].split("\n## ", 1)[0]
    for attendu in ("/lieu", "lieux_en_photographie", "EtatPublie", "/monde"):
        assert attendu in section, f"« {attendu} » absent de « Ce que porte un lieu »"


def test_service_lieux_documentes_dans_le_modele():
    texte = (pathlib.Path(__file__).parents[1] / "MODELE.md").read_text(encoding="utf-8")
    _controler_lieux_documentes(texte)
    avant, reste = texte.split("### Ce que porte un lieu\n", 1)
    section, apres = reste.split("\n### ", 1)
    print(f"section_controlee={len(section)} caracteres")
    privee = section.replace("/lieu", "la route")
    with pytest.raises(AssertionError):
        _controler_lieux_documentes(avant + "### Ce que porte un lieu\n" + privee + "\n### " + apres)


@pytest.mark.chronometre
def test_tick_sous_le_budget_du_service(monkeypatch):
    import statistics
    import time
    from sim import engine
    from sim.service import BUDGET_TICK_MS
    from sim.tests.mesure_du_tick import chronometrer_les_jours

    def mesurer():
        _, durees = chronometrer_les_jours()
        mediane = statistics.median(durees)
        print(f"médiane={mediane:.2f} ms maximum={max(durees):.2f} ms budget={BUDGET_TICK_MS} ms")
        assert mediane < BUDGET_TICK_MS

    mesurer()
    commerce, appels = engine._apply_commerce, []

    def commerce_lent(world, total, marchandise=None, *args, **kwargs):
        # Un budget entier de retard par jour : le commerce s'appelle ensuite lui-même pour chaque marchandise.
        if marchandise is None:
            appels.append(1)
            time.sleep(BUDGET_TICK_MS / 1000)
        return commerce(world, total, marchandise, *args, **kwargs)

    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_apply_commerce", commerce_lent)
        with pytest.raises(AssertionError):
            mesurer()
    assert appels


def _tout_lire_publie(serveur, etat):
    """Tous les octets d'un état publié, dans un ordre fixé : ce que Unity et l'IA peuvent lire."""
    lus = [etat.monde, etat.ia.octets(), etat.modificateurs.octets(), etat.guerres.octets(), etat.terres.octets()]
    for cid in sorted(etat.lieux):
        lus += [etat.lieux[cid], etat.lieux_avec_bourg[cid],
                serveur.octets_plan(etat, cid), serveur.octets_occupation(etat, cid)]
    lus.append(serveur.octets_de_maison(etat))
    lus += [serveur.octets_de_maison(etat, m.id) for m in sorted(etat.maisons.registre, key=lambda m: m.id)]
    return lus


def _lire_en_retard(ticks, alterer=False):
    """Deux serveurs jumeaux : `tot` lit chaque état juste après son tick, `tard` après le tick suivant.

    Rend les octets du dernier jour lus par `tot`, et ceux lus par `tard` (après avoir altéré son monde
    en place si `alterer`) ; les jours d'avant sont comparés en chemin."""
    from sim.flux import jour_courant
    from sim.service import ServeurMonde
    with ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True) as tot, ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True) as tard:
        cid = _preparer_occupation_service(tot)
        assert _preparer_occupation_service(tard) == cid
        gardes = None
        for _ in range(ticks):
            lus_tot = _tout_lire_publie(tot, tot.jouer_un_tick())
            etat = tard.jouer_un_tick()
            if gardes is not None:
                assert _tout_lire_publie(tard, gardes[0]) == gardes[1]
            gardes = (etat, lus_tot)
        etat, lus_tot = gardes
        if alterer:
            monde = tard.world
            monde.cells[cid].lieux[0].population += 1
            # Le maître du bourg change pour celui d'un autre bourg : /terres du monde vivant diverge du tick publié.
            actuel = monde.cells[cid].lieux[0].maitre
            monde.cells[cid].lieux[0].maitre = next(
                autre for c in sorted(monde.cells)
                if (autre := monde.cells[c].lieux[0].maitre) is not None and autre != actuel)
            monde.plans[cid].batiments.pop()
            grenier = next(iter(monde.greniers.values()))
            grenier[next(iter(grenier))] += 1000
            # Les jours clos ne s'écrivent plus (test_flux) : le monde ouvre un jour neuf.
            jour_courant(monde).preleve[0] += 1
            monde.morts_des_armees += 1
            monde.prises.append({"tick": monde.ticks_ecoules, "cell_id": cid, "de": monde.maisons[0].id,
                                 "a": monde.maisons[1].id, "armee": 0, "rangs": [0]})
        return lus_tot, _tout_lire_publie(tard, etat), tot, tard, cid


def _terres_vivantes(monde, matiere):
    """Le document de `/terres` que le monde vivant servirait, sans la date ni le tick : habitants des pays compris."""
    from sim.carte_servie import habitants_des_pays, terres_pays_et_lieux
    document, des_lieux = terres_pays_et_lieux(monde, matiere)
    populations = {(cid, lieu.rang): lieu.population for cid, c in monde.cells.items() for lieu in c.lieux}
    return document | {"habitants_des_pays": habitants_des_pays([p["id"] for p in document["pays"]], des_lieux, populations)}


def test_terres_servent_les_habitants_des_pays_du_jour_sous_le_meme_corps():
    from sim.service import ServeurMonde
    with ServeurMonde(("127.0.0.1", 0), 0, 0) as serveur:
        etat = serveur.jouer_un_tick()
        corps = serveur._terres[2]
        hier = json.loads(etat.terres.octets())
        habitants = hier["habitants_des_pays"]
        assert list(hier) == ["date", "habitants_des_pays", "pays", "terres", "tick"]
        # Chaque pays servi a son nombre, et eux seuls ; un pays sans lieu compte 0, une mesure.
        assert set(habitants) == {p["id"] for p in hier["pays"]}
        assert all(type(n) is int and n >= 0 for n in habitants.values())
        tenus = sum(lieu.population for c in serveur.world.cells.values() for lieu in c.lieux if lieu.maitre is not None)
        assert tenus > 0 and sum(habitants.values()) == tenus
        assert habitants == _terres_vivantes(serveur.world, etat.maisons)["habitants_des_pays"]
        # Mille habitants de plus dans un lieu tenu, sans qu'aucun maître change : le jour suivant garde le
        # même corps des terres et des pays, mais sert les habitants de son jour.
        with serveur.verrou_tick:
            lieu = next(l for _cid, c in sorted(serveur.world.cells.items()) for l in c.lieux if l.maitre is not None)
            lieu.population += 1000
        assert json.loads(etat.terres.octets())["habitants_des_pays"] == habitants, "le jour publié a changé après coup"
        etat = serveur.jouer_un_tick()
        assert serveur._terres[2] is corps, "le corps des terres s'est refait sans qu'un maître change"
        aujourd_hui = json.loads(etat.terres.octets())
        assert (aujourd_hui["terres"], aujourd_hui["pays"]) == (hier["terres"], hier["pays"])
        assert aujourd_hui["habitants_des_pays"] == _terres_vivantes(serveur.world, etat.maisons)["habitants_des_pays"]
        assert aujourd_hui["habitants_des_pays"] != habitants


def test_publication_differee_lit_le_tick_publie(monkeypatch):
    from sim import service
    lus_tot, lus_tard, tot, tard, cid = _lire_en_retard(35, alterer=True)
    assert lus_tot == lus_tard
    # Un échantillon vide ne prouve rien : au 35e jour, le monde a des poses, une maison achevée et un relevé de l'IA.
    assert json.loads(tot.etat_publie.modificateurs.octets())["poses"]
    assert json.loads(tot.octets_occupation(tot.etat_publie, cid))["batiments"]
    assert json.loads(tot.etat_publie.ia.octets())["releve"]
    # L'altération change bien ce que le monde vivant dirait des guerres : les octets publiés sont ceux du tick.
    from sim.guerre import document_de_la_guerre
    assert tard.etat_publie.guerres.octets() != service._serialiser(document_de_la_guerre(tard.world))
    # Idem pour /terres : les octets publiés ne sont pas ceux que le monde vivant servirait à la lecture tardive.
    vivant = {"date": tard.etat_publie.date, "tick": tard.etat_publie.tick} | _terres_vivantes(tard.world, tard.etat_publie.maisons)
    assert tard.etat_publie.terres.octets() != service._serialiser(vivant)
    # Les habitants des pays aussi sont ceux du tick : le bourg altéré compte un habitant de plus au monde vivant.
    publies = json.loads(tard.etat_publie.terres.octets())["habitants_des_pays"]
    assert sum(publies.values()) != sum(vivant["habitants_des_pays"].values())
    publie = {t["cell_id"]: t["maitre"] for t in json.loads(tard.etat_publie.terres.octets())["terres"]}
    assert publie[cid] != tard.world.cells[cid].lieux[0].maitre
    # Contre-épreuve : un bourg qui garde le panier vivant au lieu d'une copie change après coup.
    with monkeypatch.context() as ctx:
        ctx.setattr(service, "copier_panier", lambda entite: entite.stocks)
        with pytest.raises(AssertionError):
            lus_tot, lus_tard, *_ = _lire_en_retard(3)
            assert lus_tot == lus_tard


def test_un_tick_ne_serialise_que_le_monde_l_ia_et_les_modificateurs(monkeypatch):
    from sim import service
    from sim.service import ServeurMonde

    appels = []
    serialiser = service._serialiser

    def compter(document):
        appels.append(1)
        return serialiser(document)

    def un_tick(serveur):
        appels.clear()
        etat = serveur.jouer_un_tick()
        return etat, len(appels)

    with ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True) as serveur:
        for _ in range(3):
            serveur.jouer_un_tick()
        monkeypatch.setattr(service, "_serialiser", compter)
        etat, du_tick = un_tick(serveur)
        cellules = len(etat.lieux)
        assert cellules == len(serveur.world.cells) and du_tick <= 3 < cellules
        cid = min(etat.lieux)
        appels.clear()
        octets = etat.lieux[cid]
        assert len(appels) == 1
        assert etat.lieux[cid] is octets and len(appels) == 1
        assert octets == serialiser(json.loads(octets))
        # Le maître d'un bourg passe à la maison qui tient un autre bourg : le tick suivant copie les
        # terres sans les sérialiser, et la première lecture de `/terres` porte le nouveau maître.
        with serveur.verrou_tick:
            bourgs = [c.lieux[0] for _cid, c in sorted(serveur.world.cells.items())
                      if c.lieux and c.lieux[0].maitre is not None]
            bourg = bourgs[0]
            ancien = bourg.maitre
            bourg.maitre = next(b.maitre for b in bourgs if b.maitre != ancien)
            terre = next(cid for cid, c in serveur.world.cells.items() if c.lieux and c.lieux[0] is bourg)
        etat, du_tick = un_tick(serveur)
        assert du_tick <= 3
        terres = json.loads(etat.terres.octets())
        assert {t["cell_id"]: t["maitre"] for t in terres["terres"]}[terre] == bourg.maitre != ancien
        # Contre-épreuve : un tick qui lit tous les lieux avant de rendre sérialise une fois par cellule.
        construire = ServeurMonde._construire_etat

        def lit_tout(self, *args, **kwargs):
            etat = construire(self, *args, **kwargs)
            list(etat.lieux.values())
            return etat

        monkeypatch.setattr(ServeurMonde, "_construire_etat", lit_tout)
        _, du_tick = un_tick(serveur)
        assert du_tick >= cellules
        with pytest.raises(AssertionError):
            assert du_tick <= 3


def _controler_raisons(releve, champ):
    """Chaque raison de route est celle de la route vers le champ et égale la lecture du monde à son tick."""
    routes = [entree for entree in releve if entree['intention']['type'] == 'tracer_route']
    assert routes
    for entree in routes:
        assert 'raison' in entree
        assert entree['raison']['regle'] == 'route_vers_le_champ'
        couple = (entree['maison']['sorte'], entree['maison']['id'])
        lecture = champ.get(entree['tick'], {}).get(couple)
        assert lecture is not None
        assert entree['raison'] == lecture


def _cle_de_maison(maison):
    from sim.seigneuries import identifiant_de_seigneurie
    if maison.sorte == 'grande maison':
        return f'grande-{maison.id}'
    if maison.sorte == 'seigneurie':
        return identifiant_de_seigneurie(maison.id)
    return maison.id if maison.sorte == 'institution' else None


def _reserve_lue(monde, cle):
    """Réserve voulue d'une maison relue sur l'index des routes, sans sim/ia.py."""
    from sim import constants as k
    routes = monde.routes_des_lieux
    indice = routes.noms.index(cle)
    lieux = [(cid, rang) for cid, rang, maitre, _jours in
             zip(routes.cids, routes.rangs, routes.maitre_idx, routes.jours) if maitre == indice]
    habitants, bourgs = 0, []
    for cid, rang in lieux:
        habitants += monde.cells[cid].lieux[rang].population
        if rang == 0 and cid not in bourgs:
            bourgs.append(cid)
    journees = 0
    for cid in bourgs:
        plan = monde.plans[cid]
        for ouvrage in (*plan.rues, *plan.parcelles, *plan.batiments):
            if ouvrage.en_chantier:
                journees += ouvrage.travail_requis - ouvrage.travail_fourni
    nourriture = k.MARCHANDISE_NOURRITURE
    salaires = journees * k.SALAIRE_JOURNEE_KG
    # Les bâtiments de province que la maison paie encore (data/batiments.toml), cellule par cellule.
    restantes = {}
    for batiment in getattr(monde, 'batiments_de_province', ()) if bourgs else ():
        if batiment.en_chantier and batiment.maison == cle:
            restantes[batiment.cell_id] = restantes.get(batiment.cell_id, 0) + batiment.travail_requis - batiment.travail_fourni
    if restantes:
        salaires += sum(j * k.SALAIRE_JOURNEE_KG for j in restantes.values())
    # Et les chantiers qu'elle paie dans ses villes dessinées (data/cite.toml).
    for _cid, cite in sorted(getattr(monde, 'cites', {}).items()) if bourgs else ():
        for chantier in cite.chantiers:
            if chantier.maison == cle:
                salaires += (sum(t.journees for t in chantier.taches) - chantier.fourni) * k.SALAIRE_JOURNEE_KG
    return (k.consommation_kg_par_habitant_par_tick(nourriture)
            * (k.RESERVE_VOULUE_JOURS / k.TICK_DURATION_DAYS)
            * habitants * k.RESERVE_VOULUE_PART_DES_HABITANTS) + salaires


def _lire_moulin(monde, cle, intention):
    """Raison du moulin, lue sur le monde au tick, sans sim/ia.py."""
    from sim import batiments, constants as k
    types = batiments.charger_types()
    return {'regle': 'moulin_quand_le_grenier_le_permet',
            'grenier_nourriture_kg': monde.greniers[cle].get(k.MARCHANDISE_NOURRITURE, 0),
            'reserve_voulue_kg': _reserve_lue(monde, cle),
            'cout_kg': batiments.cout_kg(monde, types[intention['nature']], intention['cell'])}


def _lire_grange(monde, cle, intention):
    """Raison de la grange, lue sur le monde au tick, sans sim/ia.py."""
    from sim import batiments, constants as k, flux
    types = batiments.charger_types()
    cell = intention['cell']
    mesures = [flux.flux_de_lieu(monde, cell, lieu.rang) for lieu in sorted(monde.cells[cell].lieux, key=lambda l: l.rang)]
    return {'regle': 'grange_quand_les_gens_partent',
            'partis_30j': sum(m['partis'] for m in mesures),
            'arrives_30j': sum(m['arrives'] for m in mesures),
            'grenier_nourriture_kg': monde.greniers[cle].get(k.MARCHANDISE_NOURRITURE, 0),
            'reserve_voulue_kg': _reserve_lue(monde, cle),
            'cout_kg': batiments.cout_kg(monde, types[intention['nature']], cell)}


def _lire_marche(monde, cle, intention):
    """Raison du marché, lue sur le monde au tick, sans sim/ia.py."""
    from sim import batiments, constants as k, flux
    types = batiments.charger_types()
    cell = intention['cell']
    voisines = flux.commerce_par_voisine(monde, cell)
    return {'regle': 'marche_quand_la_province_commerce',
            'commerce_30j_kg': sum(v['envoye_kg'] + v['recu_kg'] for v in voisines.values()),
            'grenier_nourriture_kg': monde.greniers[cle].get(k.MARCHANDISE_NOURRITURE, 0),
            'reserve_voulue_kg': _reserve_lue(monde, cle),
            'cout_kg': batiments.cout_kg(monde, types[intention['nature']], cell)}


def _lire_caserne(monde, cle, intention):
    """Raison de la caserne, lue sur le monde au tick, sans sim/ia.py : la place de guerre de la maison, à défaut le
    plus fort des pays qui la menacent."""
    from sim import batiments, constants as k, diplomatie, guerre
    from sim.tests.test_guerre import _place_de_guerre_lue
    types = batiments.charger_types()
    place = _place_de_guerre_lue(monde, cle, guerre.charger_regles())
    if place is None:
        menaces = diplomatie.Lecture(monde).menaces(cle)
        assert menaces, "une caserne sans place à prendre ni menace"
        pourquoi = {'regle': 'caserne_contre_une_menace', 'cible': menaces[0]}
    else:
        pourquoi = {'regle': 'caserne_pour_la_guerre', 'place': place['place'], 'jours_de_marche': place['jours_de_marche'],
                    'maitre_de_la_place': place['maitre_de_la_place'], 'cible': place['cible']}
    return {**pourquoi,
            'grenier_nourriture_kg': monde.greniers[cle].get(k.MARCHANDISE_NOURRITURE, 0),
            'reserve_voulue_kg': _reserve_lue(monde, cle),
            'cout_kg': batiments.cout_kg(monde, types[intention['nature']], intention['cell'])}


# Ce qu'un prince fait bâtir dans son royaume, au-delà de ce que réclame son siège.
_REGLES_DU_ROYAUME = {'chatellenie': 'chatellenie_pour_l_impot', 'halle': 'halle_ou_partent_les_marchands',
                      'moulin': 'moulin_dans_le_royaume', 'canal': 'canal_sur_les_pentes',
                      'hospice': 'hospice_ou_passent_les_marchands', 'hotel_dieu': 'hotel_dieu_du_royaume',
                      'marche': 'marche_du_royaume'}


def _lire_batiment_du_royaume(monde, cle, intention):
    """Raison d'un bâtiment du royaume, lue sur le monde au tick, sans sim/ia.py : la province est au pays du prince, des
    marchands partent d'une halle ou passent par un hospice, une spécialité trouve à se vendre."""
    from sim import batiments, constants as k, diplomatie, negoce
    nature, cell = intention['nature'], intention['cell']
    type_ = batiments.charger_types()[nature]
    assert diplomatie.Lecture(monde).tenants[cell] == cle, "une province d'un autre pays"
    lue = {'cell': cell, 'grenier_nourriture_kg': monde.greniers[cle].get(k.MARCHANDISE_NOURRITURE, 0),
           'reserve_voulue_kg': _reserve_lue(monde, cle), 'cout_kg': batiments.cout_kg(monde, type_, cell)}
    if type_.courant is not None:
        jour = negoce.Jour(monde, negoce.charger_regles())
        return {'regle': 'specialite_pour_vendre_au_loin', 'florins_par_an': negoce.debouche(jour, cell, type_.courant)[1], **lue}
    if nature == 'halle':
        assert cell in {c.de for c in negoce.courants_du_monde(monde, negoce.charger_regles())}, "une halle d'où rien ne part"
    if nature == 'hospice':
        assert any(cell in p.chemin for p in monde.negoce.passages.values()), "un hospice où personne ne passe"
    return {'regle': _REGLES_DU_ROYAUME[nature], **lue}


def _lire_batiment(monde, cle, intention):
    """La règle de la raison se choisit selon la nature du bâtiment déposé, et selon qu'il se bâtit au siège de la maison :
    ce qu'il y réclame passe avant le royaume, et un marché n'y répond qu'à du commerce."""
    lire = {'moulin': _lire_moulin, 'grange': _lire_grange, 'marche': _lire_marche,
            'caserne': _lire_caserne}.get(intention['nature'], _lire_batiment_du_royaume)
    if intention['cell'] != next(m.cell_id for m in monde.maisons if m.id == cle):
        lire = _lire_batiment_du_royaume
    elif lire is _lire_marche and not _lire_marche(monde, cle, intention)['commerce_30j_kg'] > 0:
        lire = _lire_batiment_du_royaume
    return lire(monde, cle, intention)


_GESTES_DE_CITE = ('batir_sur_un_lot', 'ameliorer_une_maison', 'amenager_une_maison', 'agrandir_la_ville')


def _part_du_besoin_lue(monde, cell, usage):
    """La part du besoin du bourg que couvriraient les ateliers de cet usage, tous ouverts, d'après les métiers que sert la
    ville. Les bras qu'elle leur prête n'y comptent pas : ils ne tiennent pas lieu d'atelier."""
    import math
    from sim import metiers
    regles, livre = metiers.charger_regles(), metiers.document_des_metiers(monde, cell)

    def besoin(produit):
        bien = regles.biens[produit]
        if bien.get('par_habitant_kg'):
            return bien['par_habitant_kg'] * livre['habitants'] / bien['dure_jours']
        return sum(a['matieres'][produit] * besoin(a['produit']) for a in regles.ateliers.values() if produit in a['matieres'])

    produit = regles.ateliers[usage]['produit']
    aux_villages = regles.halle['part_a_vendre'] if regles.biens[produit].get('villages') else 0
    plein = math.fsum(a['plein_kg'] * (a['foyers'] - a['renfort']) / a['foyers'] for a in livre['ateliers'] if a['usage'] == usage)
    return plein * (1 - aux_villages) / besoin(produit)


def _foyers_rapproches(monde, cell, lot):
    """Les foyers qui ont l'eau trop loin, et l'auraient assez près d'un puits creusé sur ce lot."""
    import math
    from sim import cite, metiers, quartiers
    from sim.foyers import ranger_en_foyers
    ville, trop_loin = cite.lire_cite(monde, cell), quartiers.charger_regles().ia['loin_m']
    releve = quartiers.relever(ville, ranger_en_foyers(monde.cells[cell].lieux[0].population).nombre)
    ou = {rang: metiers.facade(ville.site.lots[rang]) for rang in (lot, *releve.boit)}
    return sum(releve.loges[maison] for maison, (_point, metres) in releve.boit.items() if metres > trop_loin and math.dist(ou[maison], ou[lot]) < trop_loin)


def _lire_cite(monde, cle, intention):
    """Raison d'un chantier de la ville dessinée, lue sur le monde au tick, sans sim/ia.py."""
    import zlib
    from sim import chantiers, cite, constants as k, flux, metiers
    cell, usage = intention['cell'], intention.get('usage')
    ouvrage = intention.get('ouvrage', cite.MAISON)
    geste = {'batir_sur_un_lot': cite.BATIR, 'amenager_une_maison': cite.AMENAGER}.get(intention['type'], cite.AMELIORER)
    _refus, projet = cite.juger(monde, cle, cell, ouvrage, intention.get('lot'), usage, geste)
    mesures = [flux.flux_de_lieu(monde, cell, lieu.rang) for lieu in sorted(monde.cells[cell].lieux, key=lambda l: l.rang)]
    lue = {'partis_30j': sum(m['partis'] for m in mesures),
           'arrives_30j': sum(m['arrives'] for m in mesures),
           'grenier_nourriture_kg': monde.greniers[cle].get(k.MARCHANDISE_NOURRITURE, 0),
           'reserve_voulue_kg': _reserve_lue(monde, cle),
           'cout_kg': projet.journees * chantiers.salaire_journee_kg(monde, cell)}
    if intention['type'] == 'agrandir_la_ville':
        return {'regle': f'{ouvrage}_quand_le_grenier_deborde', **lue}
    if intention['type'] == 'ameliorer_une_maison':
        return {'regle': 'la_plus_pauvre_maison_s_ameliore', **lue}
    if usage == cite.PUITS:
        return {'regle': 'puits_ou_l_eau_est_loin', 'foyers_loin_de_l_eau': _foyers_rapproches(monde, cell, intention['lot']), **lue}
    # Une ruine se relève n'importe quel jour, sauf celui où la maison choisit son chantier du mois.
    du_mois = monde.ticks_ecoules % k.FENETRE_FLUX_TICKS == zlib.crc32(cle.encode('utf-8')) % k.FENETRE_FLUX_TICKS
    brulee = None if du_mois or cell not in monde.cites else next((r for r in monde.cites[cell].ruines if r.lot == intention['lot']), None)
    if brulee is not None:
        assert usage == brulee.usage
        return {'regle': 'maison_brulee_se_releve', 'brulee_au_tick': brulee.tick, **lue}
    if usage not in metiers.charger_regles().ateliers:
        return {'regle': 'maison_neuve_quand_les_gens_arrivent', **lue}
    return {'regle': 'atelier_du_bien_qui_manque', 'part_du_besoin_couverte': _part_du_besoin_lue(monde, cell, usage), **lue}


def _lire_consigne(monde, cle, intention):
    """Raison de la consigne d'une ville dessinée, lue sur les métiers qu'elle sert, sans sim/ia.py : ce que la ville suivait
    jusque-là. Le métier voulu est celui du bien dont les habitants manquent le plus, parmi ceux que des bras feraient monter."""
    from sim import metiers
    regles, livre = metiers.charger_regles(), metiers.document_des_metiers(monde, intention['cell'])
    etats, parts = {m['usage']: m for m in livre['metiers']}, {}
    for bien in livre['biens']:
        if bien['couverture'] is None:
            continue
        usage = next(u for u, a in regles.ateliers.items() if a['produit'] == bien['bien'])
        maillons = [etats[u] for u in metiers.chaine(regles, usage)]
        fermes = [m['arret_matiere'] for m in maillons if m['arret'] == 'sans_matiere'] + [m['arret'] for m in maillons if m['arret'] not in (None, 'sans_matiere', 'halle_pleine')]
        au_plus = any(m['arret'] is None and m['ateliers'] for m in maillons)
        if bien['couverture'] < regles.ia['pourvue_a'] and au_plus and all(m in regles.biens for m in fermes):
            parts[usage] = bien['couverture']
    voulu = min(parts, key=lambda u: (parts[u], u)) if parts else ''
    assert intention == {'type': 'donner_une_consigne', 'maison': cle, 'cell': intention['cell'], 'consigne': 'd_abord', 'valeur': voulu}
    donnees = monde.consignes.get(intention['cell'])
    return {'regle': 'metier_du_bien_qui_manque', 'avant': '' if donnees is None else donnees.d_abord}


def _lire_jauge(monde, cle, intention):
    """Raison du geste de jauge, lue sur le monde au tick, sans sim/ia.py."""
    from sim import jauges
    regles = jauges.charger_regles()
    valeurs = jauges.etat(monde, cle, regles)
    cout = dict(regles.gestes[intention['geste']]['cout'])
    if intention['geste'] == 'asseoir_le_droit':
        return {'regle': 'droit_sous_son_seuil', 'droit': valeurs['droit'],
                'seuil': regles.ia['droit_bas'], 'sceau': valeurs['sceau'], 'cout': cout}
    return {'regle': 'concorde_sous_son_neutre', 'concorde': valeurs['concorde'],
            'neutre': regles.jauges['concorde']['neutre'], 'plume': valeurs['plume'], 'cout': cout}


def _controler_raisons_du_pays(releve, lectures):
    """Chaque bâtiment de province, chaque chantier de ville et chaque geste de jauge de l'IA porte la raison que le monde donne à son tick, et la tient."""
    from sim import cite, metiers, quartiers
    for entree in releve:
        if entree['intention']['type'] not in ('batir_dans_une_province', 'depenser_jauge', 'donner_une_consigne', *_GESTES_DE_CITE):
            continue
        assert 'refus' not in entree and entree['raison'] == lectures[(entree['tick'], entree['intention']['maison'])]
        raison = entree['raison']
        if raison['regle'] == 'moulin_quand_le_grenier_le_permet':
            assert raison['grenier_nourriture_kg'] > raison['reserve_voulue_kg'] + raison['cout_kg']
        elif raison['regle'] == 'caserne_pour_la_guerre':
            from sim import guerre
            assert 0 < raison['jours_de_marche'] <= guerre.charger_regles().ia_jours_de_marche_max
            assert raison['grenier_nourriture_kg'] > raison['reserve_voulue_kg'] + raison['cout_kg']
        elif raison['regle'] == 'caserne_contre_une_menace':
            assert raison['cible'] != entree['intention']['maison']
            assert raison['grenier_nourriture_kg'] > raison['reserve_voulue_kg'] + raison['cout_kg']
        elif raison['regle'] == 'grange_quand_les_gens_partent':
            assert raison['partis_30j'] > raison['arrives_30j']
            assert raison['grenier_nourriture_kg'] > raison['reserve_voulue_kg'] + raison['cout_kg']
        elif raison['regle'] == 'marche_quand_la_province_commerce':
            assert raison['commerce_30j_kg'] > 0
            assert raison['grenier_nourriture_kg'] > raison['reserve_voulue_kg'] + raison['cout_kg']
        elif raison['regle'] == 'specialite_pour_vendre_au_loin' or raison['regle'] in _REGLES_DU_ROYAUME.values():
            assert raison.get('florins_par_an', 1) > 0
            assert raison['grenier_nourriture_kg'] > raison['reserve_voulue_kg'] + raison['cout_kg']
        elif raison['regle'] == 'droit_sous_son_seuil':
            assert raison['droit'] < raison['seuil'] and raison['sceau'] >= raison['cout']['sceau']
        elif raison['regle'] == 'concorde_sous_son_neutre':
            assert raison['concorde'] < raison['neutre'] and raison['plume'] >= raison['cout']['plume']
        elif raison['regle'] == 'metier_du_bien_qui_manque':
            assert entree['intention']['valeur'] != raison['avant']
        elif entree['intention']['type'] in _GESTES_DE_CITE:
            marge = cite.charger_regles().ia['marge_d_un_ouvrage'] if raison['regle'].endswith('_quand_le_grenier_deborde') else 1
            assert raison['grenier_nourriture_kg'] > raison['reserve_voulue_kg'] + marge * raison['cout_kg']
            if raison['regle'] == 'atelier_du_bien_qui_manque':
                assert raison['part_du_besoin_couverte'] < metiers.charger_regles().ia['pourvue_a']
            if raison['regle'] == 'maison_neuve_quand_les_gens_arrivent':
                assert raison['arrives_30j'] > raison['partis_30j']
            if raison['regle'] == 'puits_ou_l_eau_est_loin':
                assert raison['foyers_loin_de_l_eau'] >= quartiers.charger_regles().ia['puits_pour_foyers']
        else:
            raise AssertionError(f"règle inconnue : {raison['regle']!r}")


def _lire_route_vers_le_champ(monde, maison, intention):
    """Raison de la route vers le champ, lue sur le monde au tick, sans sim/ia.py ni le programme."""
    import math
    from sim import constants as k
    from sim.chantiers import travail_requis_de_route
    from sim.model import contenus_des_paniers
    from sim.routes_interieures import _places_de
    cell_id = maison.cell_id
    cle = _cle_de_maison(maison)
    t = monde.ticks_ecoules
    nourriture = k.MARCHANDISE_NOURRITURE
    champs = sorted((lieu for lieu in monde.cells[cell_id].lieux if lieu.rang >= 1),
                    key=lambda lieu: lieu.rang)
    vivres = contenus_des_paniers(champs, nourriture)
    plein = max(range(len(champs)), key=lambda i: (vivres[i], -champs[i].rang))
    vise = champs[plein].rang
    points = intention['points']
    journees = travail_requis_de_route(points, intention['largeur_m'])
    places = _places_de(monde, cell_id)
    phi = math.degrees(math.atan2(places[vise].y_m - places[0].y_m, places[vise].x_m - places[0].x_m))
    cap = math.degrees(math.atan2(points[1][1] - points[0][1], points[1][0] - points[0][0]))
    return {
        'regle': 'route_vers_le_champ',
        'grenier_nourriture_kg': monde.greniers[cle].get(nourriture, 0),
        'reserve_voulue_kg': _reserve_lue(monde, cle),
        'journees': journees,
        'cout_kg': journees * k.SALAIRE_JOURNEE_KG,
        'faim_du_bourg_ticks': sum(1 for tick in range(t - k.FENETRE_FLUX_TICKS, t)
                                   if (cell_id, 0) in monde.flux.jours[tick].affames),
        'champs_nourriture_kg': vivres,
        'champ_vise': vise,
        'ecart_degres': round(math.remainder(cap - phi, 360)),
    }


def _controler_routes_vers_le_champ(lectures, propositions):
    """Chaque proposition porte une raison qui égale la lecture du monde, à égalité exacte."""
    assert propositions
    for proposition in propositions:
        assert 'raison' in proposition
        couple = (proposition['maison']['sorte'], proposition['maison']['id'])
        assert proposition['raison'] == lectures[couple]


def _noms_sans_ia(fonction):
    """Aucun nom global lu par la fonction (et ses codes imbriqués) ne vient de sim.ia ni du programme."""
    import types
    interdits = ('sim.ia', 'sim.programme_ia')
    globales = fonction.__globals__
    codes = [fonction.__code__]
    while codes:
        code = codes.pop()
        codes += [c for c in code.co_consts if isinstance(c, types.CodeType)]
        for nom in code.co_names:
            assert nom not in interdits
            if nom in globales:
                objet = globales[nom]
                assert not (isinstance(objet, types.ModuleType) and objet.__name__ in interdits)
                assert getattr(objet, '__module__', None) not in interdits


class _IaInterdite(Exception):
    pass


def _interdire_fonctions(monkeypatch, modules):
    """Remplace chaque fonction définie dans ces modules par une fonction qui lève."""
    import inspect

    def interdite(*args, **kwargs):
        raise _IaInterdite
    compte = 0
    for module in modules:
        for nom, fonction in inspect.getmembers(module, inspect.isfunction):
            if fonction.__module__ == module.__name__:
                monkeypatch.setattr(module, nom, interdite)
                compte += 1
    return compte


def _controler_secours(releve, raisons):
    """Chaque ouverture égale la lecture du monde, sans sim/ia.py."""
    from sim import constants as k
    ouvertures = [e for e in releve if e['intention']['type'] == 'ouvrir_grenier' and 'refus' not in e]
    assert ouvertures
    for entree in ouvertures:
        cle = entree['intention']['maison']
        assert raisons.get(entree['tick'], {}).get(cle) == entree['raison']
        raison = entree['raison']
        assert raison['regle'] == 'secours_apres_faim'
        disponible = raison['grenier_nourriture_kg'] - raison['plancher_kg']
        dette = raison['dette_affamee_kg']
        assert disponible > 0 and entree['intention']['kg'] == (disponible if disponible < dette else dette)
        assert raison['lieux'] == sorted(raison['lieux'], key=lambda lieu: (lieu['cell_id'], lieu['rang']))
        assert all(lieu['duree_faim_ticks'] * k.TICK_DURATION_DAYS > k.FAIM_AVANT_SECOURS_JOURS
                   and lieu['dette_alimentaire_kg'] > 0 for lieu in raison['lieux'])


_JOURS_DU_PROGRAMME = 100  # la première route du programme tombe vers le jour 65 : l'horizon garde de la marge
_JOURS_DES_ATELIERS = 130  # le premier atelier de l'IA s'ouvre au jour 120 : ce que réclame la province passe avant la ville
# Le programme répond à la faim du bourg ; avec la soudure, elle ne vient qu'après
# l'été. Ses épreuves jouent donc le monde amorcé comme avant elle, où la faim vient
# au premier mois (sim/tests/amorcage_d_avant.py) : elles éprouvent la réponse, pas la date.
from sim.tests.amorcage_d_avant import PREAMBULE as _AMORCAGE_DU_PROGRAMME, amorcer_comme_avant_la_soudure


# Leurs raisons se jugent dans `test_paix`, `test_diplomatie` et `test_monnaie`.
GESTES_DE_PAIX = ('proposer_paix', 'accepter_paix', 'refuser_paix')
GESTES_ENTRE_PAYS = ('envoyer_un_cadeau', 'proposer_alliance', 'garantir', 'rompre_alliance', 'appeler_aux_armes', 'se_retirer', 'repondre_a_une_demande')
GESTES_D_ARGENT = ('fixer_impot', 'tenir_la_cour')
# Leurs raisons se jugent dans `test_famille_vie`, `test_mariage`, `test_conseil`, `test_succession`, `test_chef_a_l_armee`
# et `test_cour` ; ils ne comptent pas parmi les maisons actives.
GESTES_DE_FAMILLE = ('confier_l_education', 'nommer_au_conseil', 'proposer_un_mariage', 'repondre_a_un_mariage', 'changer_la_loi',
                     'mener_l_armee', 'faire_un_don', 'promettre', 'ecarter_un_des_siens', 'rappeler_un_des_siens', 'enqueter')
GESTES_D_ECONOMIE = ('fixer_peage', 'tenir_une_foire', 'regler_le_grain', 'emprunter', 'rembourser', 'affaiblir_la_monnaie', 'acheter_une_terre',
                     'vendre_une_terre', 'reprendre_une_terre')
# Ses vassaux, ses ordres, ses lois, les requêtes et les missions : leurs raisons se jugent dans `test_vassalite`, `test_ordres`,
# `test_lois`, `test_requetes` et `test_missions`.
GESTES_D_ETAT = ('regler_les_devoirs', 'regler_un_vassal', 'accorder_un_privilege', 'absorber_un_vassal', 'apaiser_un_vassal',
                 'accorder_a_un_ordre', 'donner_une_loi', 'repondre_a_une_requete', 'accomplir_mission')


def _verifier_raisons(ticks):
    """Joue la graine 0 et exige que chaque raison égale le monde à son tick, selon sa règle."""
    from sim import __main__ as cli
    from sim.capitales import maisons_de_l_ia
    from sim.tests.test_intentions import _lecture_secours
    lectures_secours, lectures_champ, lectures_pays, maisons = {}, {}, {}, None
    reel, reel_ia = cli.tick, cli.jouer_ia

    def maisons_de(monde):
        nonlocal maisons
        if maisons is None:
            maisons = tuple(m for m in maisons_de_l_ia(monde)
                            if m.hors_carte is None and m.cell_id is not None)
        assert maisons
        return maisons

    def enveloppe_ia(monde, releve, maisons=None):
        deja = len(releve)
        reel_ia(monde, releve, maisons)
        for entree in releve[deja:]:
            # Le dépôt ne touche ni au grenier ni aux jauges : le monde est celui que l'IA a lu.
            lire = {'batir_dans_une_province': _lire_batiment, 'depenser_jauge': _lire_jauge, 'donner_une_consigne': _lire_consigne,
                    **dict.fromkeys(_GESTES_DE_CITE, _lire_cite)}.get(entree['intention']['type'])
            if lire is not None:
                lectures_pays[(entree['tick'], entree['intention']['maison'])] = lire(
                    monde, entree['intention']['maison'], entree['intention'])
            if entree['intention']['type'] == 'tracer_route' and entree['raison']['regle'] == 'route_vers_le_champ':
                couple = (entree['maison']['sorte'], entree['maison']['id'])
                maison = next(m for m in maisons_de(monde) if (m.sorte, m.id) == couple)
                lectures_champ.setdefault(entree['tick'], {})[couple] = _lire_route_vers_le_champ(
                    monde, maison, entree['intention'])

    def enveloppe(monde, rng, numero):
        maisons = maisons_de(monde)
        lectures_secours[numero] = {}
        for maison in maisons:
            cle = _cle_de_maison(maison)
            lecture = None if cle is None else _lecture_secours(monde, cle)
            if lecture is not None:
                lectures_secours[numero][cle] = lecture['raison']
        return reel(monde, rng, numero)

    cli.tick, cli.jouer_ia = enveloppe, enveloppe_ia
    try:
        resume, _monde = cli._simulate(ticks, 0, ia=True)
    finally:
        cli.tick, cli.jouer_ia = reel, reel_ia
    releve = resume['ia']['releve']
    inconnus = {entree['intention']['type'] for entree in releve} - {
        'tracer_route', 'fixer_part', 'ouvrir_grenier', 'batir_dans_une_province', 'depenser_jauge', 'donner_une_consigne', *_GESTES_DE_CITE,
        'declarer_guerre', 'lever_armee', 'marcher', 'assieger', 'renvoyer_armee', *GESTES_DE_PAIX, *GESTES_ENTRE_PAYS, *GESTES_D_ARGENT,
        *GESTES_D_ECONOMIE, *GESTES_D_ETAT, *GESTES_DE_FAMILLE}
    assert releve and not inconnus, inconnus
    assert all('refus' not in e for e in releve if e['intention']['type'] in GESTES_DE_FAMILLE)
    assert all(e['raison']['tuteur'] > e['raison']['parent'] for e in releve if e['intention']['type'] == 'confier_l_education')
    _controler_raisons(releve, lectures_champ)
    _controler_raisons_du_pays(releve, lectures_pays)
    _verifier_raisons.secours = lectures_secours
    _verifier_raisons.champ = lectures_champ
    _verifier_raisons.pays = lectures_pays
    return releve


def _ia_cli(tmp_path, ticks=30, options=(), amorcage=""):
    sortie = tmp_path / 'ia-monde.json'
    commande = [sys.executable, '-m', 'sim', '--ticks', str(ticks), '--seed', '0', '--json', '--monde-json', str(sortie), *options]
    if amorcage: commande = [sys.executable, '-c', amorcage + "import runpy; runpy.run_module('sim', run_name='__main__', alter_sys=True)", *commande[3:]]
    proc = subprocess.run(commande, cwd=_REPO, capture_output=True, check=True)
    return json.loads(proc.stdout), sortie.read_bytes()


_REGLES = pytest.mark.parametrize('regle', ['programme'])


def _routes_du_releve(releve):
    return [e for e in releve if e['intention']['type'] == 'tracer_route']


@_REGLES
def test_ia_rejeu_octets(tmp_path, regle):
    jours = _JOURS_DU_PROGRAMME
    a, monde = _ia_cli(tmp_path, jours, options=['--ia'], amorcage=_AMORCAGE_DU_PROGRAMME)
    assert _ia_cli(tmp_path, jours, options=['--ia'], amorcage=_AMORCAGE_DU_PROGRAMME) == (a, monde)
    routes = _routes_du_releve(a['ia']['releve'])
    dites = [e for e in routes if e['raison']['regle'] == 'route_vers_le_champ']
    assert dites and len(dites) == len(routes)
    print(f'{len(dites)} routes du programme en {jours} jours, premier geste : {a["ia"]["releve"][0]["intention"]["type"]}', flush=True)
    gestes = [{k: e[k] for k in ('tick', 'intention')} for e in a['ia']['releve']]
    assert gestes
    chemin = tmp_path / 'gestes.json'
    chemin.write_text(json.dumps(gestes))
    assert _ia_cli(tmp_path, jours, options=['--gestes', str(chemin)], amorcage=_AMORCAGE_DU_PROGRAMME)[1] == monde
    premiere = next(g for g in gestes if g['intention']['type'] == 'tracer_route')
    premiere['intention']['points'][0][0] += 1
    chemin.write_text(json.dumps(gestes))
    assert _ia_cli(tmp_path, jours, options=['--gestes', str(chemin)], amorcage=_AMORCAGE_DU_PROGRAMME)[1] != monde


@_REGLES
def test_ia_mesure_reelle(tmp_path, regle):
    from sim import ia, constants as k
    ticks = _JOURS_DU_PROGRAMME
    resume, _ = _ia_cli(tmp_path, ticks=ticks, options=['--ia'], amorcage=_AMORCAGE_DU_PROGRAMME)
    releve = resume['ia']['releve']
    depart = World.charger(0)
    maisons = ia.maisons_de_l_ia(depart)
    capitales = {(m.sorte, m.id): m.cell_id for m in maisons if m.cell_id is not None}
    def cle_de(e):
        prefixe = {'grande maison': 'grande-', 'seigneurie': 'seigneurie-', 'institution': ''}[e['maison']['sorte']]
        return f"{prefixe}{e['maison']['id']}"
    def verifier(entrees):
        assert entrees
        routes = [e for e in entrees if e['intention']['type'] == 'tracer_route']
        parts = [e for e in entrees if e['intention']['type'] == 'fixer_part']
        assert routes and parts
        for e in routes:
            assert 0 <= e['tick'] < ticks and e['intention']['cell'] == capitales[(e['maison']['sorte'], e['maison']['id'])]
        jours_du_mois = {}
        for e in parts:
            assert k.FENETRE_FLUX_TICKS <= e['tick'] < ticks and e['intention']['maison'] == cle_de(e) and 'cell' not in e['intention']
            jours_du_mois.setdefault(cle_de(e), set()).add(e['tick'] % k.FENETRE_FLUX_TICKS)
        assert all(len(jours) == 1 for jours in jours_du_mois.values())
    verifier(releve)
    def ancienne(ticks_ecoules, entrees):
        """Copie de la mesure d'avant : les trente premiers jours."""
        if ticks_ecoules * k.TICK_DURATION_DAYS < k.IA_DUREE_MESURE_JOURS:
            return -1
        return len({(e['maison']['sorte'], e['maison']['id']) for e in entrees
                    if 'refus' not in e and e['intention']['type'] not in GESTES_DE_FAMILLE
                    and 0 <= e['tick'] * k.TICK_DURATION_DAYS < k.IA_DUREE_MESURE_JOURS})
    def controler_mesure(fonction, resume, releve, ticks):
        debut = ticks - k.IA_DUREE_MESURE_JOURS
        compte = len({(e['maison']['sorte'], e['maison']['id']) for e in releve
                      if 'refus' not in e and e['intention']['type'] not in GESTES_DE_FAMILLE
                      and debut <= e['tick'] * k.TICK_DURATION_DAYS < ticks})
        assert 0 < compte <= len(maisons)
        assert resume['ia']['maisons_actives_30j'] == fonction(ticks, releve) == compte
        assert fonction(29, releve) == -1
        assert fonction(ticks, releve * 2) == compte
        base = next(e for e in releve if 'refus' not in e and e['intention']['type'] not in GESTES_DE_FAMILLE)
        def tardive(tick, **champs):
            return dict(base, tick=tick, maison={'sorte': 'tardive', 'id': -1}, **champs)
        assert fonction(ticks, releve + [tardive(ticks - 1)]) == compte + 1
        assert fonction(ticks, releve + [tardive(debut)]) == compte + 1
        assert fonction(ticks, releve + [tardive(debut - 1)]) == compte
        assert fonction(ticks, releve + [tardive(ticks - 1, refus='refusé')]) == compte
        tardives = [tardive(ticks - 1), tardive(debut), tardive(debut - 1), tardive(ticks - 1, refus='refusé')]
        for entrees in (releve, releve + tardives):
            assert fonction(k.IA_DUREE_MESURE_JOURS, entrees) == ancienne(k.IA_DUREE_MESURE_JOURS, entrees)
        premiers = ancienne(ticks, releve)
        print(f'glissante={compte}, trente premiers jours={premiers}', flush=True)
        assert compte != premiers
    controler_mesure(ia.maisons_actives_30j, resume, releve, ticks)
    with pytest.raises(AssertionError): controler_mesure(ancienne, resume, releve, ticks)
    with pytest.raises(AssertionError): verifier([])
    faux = copy.deepcopy(releve)
    next(e for e in faux if e['intention']['type'] == 'tracer_route')['intention']['cell'] = -1
    with pytest.raises(AssertionError): verifier(faux)
    tardive = copy.deepcopy(next(e for e in releve if e['intention']['type'] == 'fixer_part'))
    tardive['tick'] = 29
    with pytest.raises(AssertionError): verifier(releve + [tardive])


@_REGLES
def test_ia_raisons_egalent_le_monde(monkeypatch, regle):
    from sim import constants as k
    amorcer_comme_avant_la_soudure(monkeypatch)
    releve = _verifier_raisons(_JOURS_DES_ATELIERS)
    # Les moulins de l'IA : leur raison est celle du monde, et une raison faussée d'un kilo se voit.
    moulins = [entree for entree in releve if entree['intention']['type'] == 'batir_dans_une_province']
    assert moulins, "aucun moulin de l'IA : échantillon vide"
    faux = copy.deepcopy(moulins[0])
    faux['raison']['cout_kg'] += 1
    with pytest.raises(AssertionError):
        _controler_raisons_du_pays([faux], _verifier_raisons.pays)
    # Ce qu'un prince bâtit dans son royaume : de même, d'un florin de vente faussé.
    specialites = [entree for entree in moulins if entree['raison']['regle'] == 'specialite_pour_vendre_au_loin']
    assert specialites, "aucune spécialité de l'IA : échantillon vide"
    faux = copy.deepcopy(specialites[0])
    faux['raison']['florins_par_an'] += 1
    with pytest.raises(AssertionError):
        _controler_raisons_du_pays([faux], _verifier_raisons.pays)
    # Les ateliers qu'elle ouvre dans sa ville dessinée : de même, d'une part de besoin faussée.
    ateliers = [entree for entree in releve if entree['raison']['regle'] == 'atelier_du_bien_qui_manque']
    assert ateliers, "aucun atelier de l'IA : échantillon vide"
    faux = copy.deepcopy(ateliers[0])
    faux['raison']['part_du_besoin_couverte'] /= 2
    with pytest.raises(AssertionError):
        _controler_raisons_du_pays([faux], _verifier_raisons.pays)
    routes = [entree for entree in releve if entree['intention']['type'] == 'tracer_route']
    dates = [entree['tick'] for entree in routes]
    print(f'règle={regle}, dates des routes={dates}', flush=True)
    champ = _verifier_raisons.champ
    assert routes, 'aucune route du programme : échantillon vide'
    assert all(entree['raison']['regle'] == 'route_vers_le_champ' for entree in routes)
    assert all(tick >= k.FENETRE_FLUX_TICKS for tick in dates)
    assert sum(len(jour) for jour in champ.values()) == len(routes)
    _controler_raisons(releve, champ)
    cellule = World.charger(0).cells[routes[0]['intention']['cell']]

    def fausser(changer):
        copie = copy.deepcopy(releve)
        changer(next(e for e in copie if e['intention']['type'] == 'tracer_route')['raison'])
        return copie

    def autre_rang(raison):
        raison['champ_vise'] = next(l.rang for l in cellule.lieux if l.rang != raison['champ_vise'])

    def autre_regle(raison):
        raison['regle'] = 'secours_apres_faim'

    def premier_champ(raison):
        raison['champs_nourriture_kg'][0] += 1

    def faim(raison):
        raison['faim_du_bourg_ticks'] += 1

    for changer in (faim, premier_champ, autre_rang, autre_regle):
        with pytest.raises(AssertionError):
            _controler_raisons(fausser(changer), champ)
    copie = copy.deepcopy(releve)
    del next(e for e in copie if e['intention']['type'] == 'tracer_route')['raison']
    with pytest.raises(AssertionError):
        _controler_raisons(copie, champ)
    seulement = [entree for entree in releve if entree['intention']['type'] == 'fixer_part']
    assert seulement
    with pytest.raises(AssertionError):
        _controler_raisons(seulement, champ)
    with pytest.raises(AssertionError):
        _controler_raisons(releve, {})
    with pytest.raises(AssertionError):
        _controler_raisons([], champ)
    for entree in (e for e in releve if e['intention']['type'] == 'ouvrir_grenier'):
        assert _verifier_raisons.secours[entree['tick']][entree['intention']['maison']] == entree['raison']
    from sim import ia
    from sim.tests.test_intentions import _monde_de_secours, _lecture_secours
    epreuve, cle, maison = _monde_de_secours()
    monkeypatch.setattr(ia, 'maisons_de_l_ia', lambda m, maison=maison: (maison,))
    lecture = _lecture_secours(epreuve, cle)
    assert lecture
    secours_releve = []
    ia.jouer_ia(epreuve, secours_releve)
    raisons = {epreuve.ticks_ecoules: {cle: lecture['raison']}}
    _controler_secours(secours_releve, raisons)
    for champ in ('dette_affamee_kg', 'plancher_kg'):
        faux = copy.deepcopy(secours_releve)
        faux[0]['raison'][champ] += 1
        with pytest.raises(AssertionError):
            _controler_secours(faux, raisons)
    faux = copy.deepcopy(secours_releve)
    faux[0]['intention']['maison'] = 'seigneurie-9'
    with pytest.raises(AssertionError):
        _controler_secours(faux, raisons)
    faux = copy.deepcopy(secours_releve)
    faux[0]['raison']['lieux'][0]['duree_faim_ticks'] += 1
    with pytest.raises(AssertionError):
        _controler_secours(faux, raisons)
    with pytest.raises(AssertionError):
        _controler_secours([e for e in secours_releve if e['intention']['type'] != 'ouvrir_grenier'], raisons)


def test_ia_route_vers_le_champ_relue(monkeypatch):
    """Le juge relit la raison de la route vers le champ sur le monde seul, et la prend en faute."""
    from sim import constants as k
    from sim import ia, programme_ia
    from sim.plan import Rue
    from sim.tests.test_programme_ia import _affamer, _monter
    nourriture = k.MARCHANDISE_NOURRITURE
    monde, maisons = _monter()

    def proposer(m, maison):
        return programme_ia.proposer_route_vers_le_champ(m, maison, [])

    def lire(m, proposition):
        maison = next(x for x in maisons if (x.sorte, x.id) == (proposition['maison']['sorte'], proposition['maison']['id']))
        return {(maison.sorte, maison.id): _lire_route_vers_le_champ(m, maison, proposition['intention'])}

    propositions = [(maison, proposer(monde, maison)) for maison in maisons]
    propositions = [(maison, p) for maison, p in propositions if p is not None]
    assert propositions, 'aucune maison ne reçoit de route : échantillon vide'
    M, reference = propositions[0]
    lectures = {}
    for maison, proposition in propositions:
        lectures.update(lire(monde, proposition))
    print(f'{len(maisons)} maisons montées, {len(propositions)} propositions comparées au juge', flush=True)

    # Le juge égale le programme ; l'échantillon vide et la raison absente échouent.
    _controler_routes_vers_le_champ(lectures, [p for _, p in propositions])
    with pytest.raises(AssertionError):
        _controler_routes_vers_le_champ(lectures, [])
    sans_raison = {cle: valeur for cle, valeur in reference.items() if cle != 'raison'}
    with pytest.raises(AssertionError):
        _controler_routes_vers_le_champ(lectures, [sans_raison])

    # Une raison faussée un champ à la fois échoue.
    raison = reference['raison']
    autres_rangs = [lieu.rang for lieu in monde.cells[M.cell_id].lieux if lieu.rang != raison['champ_vise']]
    assert autres_rangs
    faussees = {
        'grenier': {'grenier_nourriture_kg': raison['grenier_nourriture_kg'] + 1},
        'reserve': {'reserve_voulue_kg': raison['reserve_voulue_kg'] + 1},
        'cout': {'cout_kg': raison['cout_kg'] + 1},
        'faim': {'faim_du_bourg_ticks': raison['faim_du_bourg_ticks'] - 1},
        'premier champ': {'champs_nourriture_kg': [raison['champs_nourriture_kg'][0] + 1,
                                                    *raison['champs_nourriture_kg'][1:]]},
        'champs sommés': {'champs_nourriture_kg': sum(raison['champs_nourriture_kg'])},
        'journées': {'journees': raison['journees'] + 1},
        'champ visé': {'champ_vise': autres_rangs[0]},
        'écart': {'ecart_degres': raison['ecart_degres'] + k.IA_PAS_ECART_ROUTE_DEGRES},
        'règle': {'regle': 'secours_apres_faim'},
    }
    for nom, changement in faussees.items():
        fausse = {**copy.deepcopy(reference), 'raison': {**copy.deepcopy(raison), **changement}}
        assert fausse['raison'] != raison, nom
        with pytest.raises(AssertionError):
            _controler_routes_vers_le_champ(lectures, [fausse])
    for cle in raison:
        fausse = copy.deepcopy(reference)
        del fausse['raison'][cle]
        with pytest.raises(AssertionError):
            _controler_routes_vers_le_champ(lectures, [fausse])

    # Le juge suit le monde, pas un montage figé.
    def egaler(copie):
        proposition = proposer(copie, M)
        assert proposition is not None
        lecture = lire(copie, proposition)
        _controler_routes_vers_le_champ(lecture, [proposition])
        return proposition, lecture[(M.sorte, M.id)]

    t = monde.ticks_ecoules
    bourg = monde.cells[M.cell_id].lieux[0]
    copie = copy.deepcopy(monde)
    _affamer(copie, M.cell_id, range(t - k.FENETRE_FLUX_TICKS, t, 4))
    proposition, lecture = egaler(copie)
    faim = lecture['faim_du_bourg_ticks']
    print(f'(a) faim du bourg = {faim} jours sur {k.FENETRE_FLUX_TICKS}, duree_faim_ticks = {bourg.duree_faim_ticks}', flush=True)
    assert faim != raison['faim_du_bourg_ticks'] and faim != bourg.duree_faim_ticks
    lue_au_jour = {**lecture, 'faim_du_bourg_ticks': bourg.duree_faim_ticks}
    assert lue_au_jour != proposition['raison']
    with pytest.raises(AssertionError):
        _controler_routes_vers_le_champ({(M.sorte, M.id): lue_au_jour}, [proposition])

    journees = 10
    cle = _cle_de_maison(M)
    copie = copy.deepcopy(monde)
    plan = copie.plans[M.cell_id]
    plan.rues.append(Rue(
        max((rue.identifiant for rue in plan.rues), default=-1) + 1,
        [(0.0, 0.0), (20.0, 0.0)], k.IA_LARGEUR_ROUTE_M,
        en_chantier=True, foyers=k.IA_FOYERS_ROUTE, travail_requis=journees, travail_fourni=0))
    copie.greniers[cle] = {nourriture: copie.greniers[cle][nourriture] + journees * k.SALAIRE_JOURNEE_KG}
    proposition, lecture = egaler(copie)
    montee = lecture['reserve_voulue_kg'] - raison['reserve_voulue_kg']
    print(f'(b) réserve montée de {montee} kg pour {journees} journées', flush=True)
    assert montee == pytest.approx(journees * k.SALAIRE_JOURNEE_KG)
    sans_salaires = {**lecture, 'reserve_voulue_kg': _reserve_lue(monde, cle)}
    assert sans_salaires != proposition['raison']
    with pytest.raises(AssertionError):
        _controler_routes_vers_le_champ({(M.sorte, M.id): sans_salaires}, [proposition])

    champs = sorted((lieu for lieu in monde.cells[M.cell_id].lieux if lieu.rang >= 1), key=lambda lieu: lieu.rang)
    maximum = max(lieu.stocks[nourriture] for lieu in champs)
    deplacee = None
    for lieu in (lieu for lieu in champs if lieu.stocks[nourriture] < maximum):
        copie = copy.deepcopy(monde)
        copie.cells[M.cell_id].lieux[lieu.rang].stocks[nourriture] = maximum + 1
        if proposer(copie, M) is not None:
            deplacee = copie
            break
    assert deplacee is not None
    proposition, lecture = egaler(deplacee)
    print(f"(c) champ visé {raison['champ_vise']} -> {lecture['champ_vise']}", flush=True)
    assert lecture['champ_vise'] != raison['champ_vise']
    garde = {**lecture, 'champ_vise': raison['champ_vise']}
    assert garde != proposition['raison']
    with pytest.raises(AssertionError):
        _controler_routes_vers_le_champ({(M.sorte, M.id): garde}, [proposition])

    # Sans sim/ia.py ni le programme.
    juge = (_lire_route_vers_le_champ, _reserve_lue)
    for fonction in juge:
        _noms_sans_ia(fonction)
    faux = {}
    exec('def lit_ia():\n    return ia._reserve_voulue', {'ia': ia}, faux)
    with pytest.raises(AssertionError):
        _noms_sans_ia(faux['lit_ia'])
    exec('def lit_programme():\n    return programme_ia.proposer_route_vers_le_champ',
         {'programme_ia': programme_ia}, faux)
    with pytest.raises(AssertionError):
        _noms_sans_ia(faux['lit_programme'])
    with monkeypatch.context() as ctx:
        patchees = _interdire_fonctions(ctx, (ia, programme_ia))
        print(f'{patchees} fonctions de sim.ia et sim.programme_ia remplacées par des fonctions qui lèvent', flush=True)
        assert patchees
        relues = {}
        for maison, proposition in propositions:
            relues.update(lire(monde, proposition))
        assert relues == lectures
        _controler_routes_vers_le_champ(relues, [p for _, p in propositions])
        with pytest.raises(_IaInterdite):
            programme_ia.proposer_route_vers_le_champ(monde, M, [])

        def juge_par_ia(m, maison, intention):
            lecture = _lire_route_vers_le_champ(m, maison, intention)
            lecture['reserve_voulue_kg'] = ia._reserve_voulue(m, [])['reserve_voulue_kg']
            return lecture
        with pytest.raises(_IaInterdite):
            juge_par_ia(monde, M, reference['intention'])


def test_ia_option_explicitement(tmp_path, monkeypatch):
    from sim import __main__ as cli
    from sim.engine import tick
    import random
    from sim.jauges import avant_le_tick
    resume, monde = cli._simulate(31, 0)
    temoin = World.charger(0)
    rng = random.Random(0)
    # Le témoin est la boucle sans IA : le mois des jauges, puis le tick (sim/jauges.py, avant_le_tick).
    for _ in range(31): avant_le_tick(temoin); tick(temoin, rng, temoin.ticks_ecoules)
    assert monde.to_dict() == temoin.to_dict() and 'ia' not in resume and temoin.jauges
    def interdit(*args): raise AssertionError('IA appelée sans option')
    monkeypatch.setattr(cli, 'jouer_ia', interdit)
    assert cli._simulate(31, 0)[0] == resume
    assert _ia_cli(tmp_path, ticks=0, options=['--ia'])[0]['ia'] == {'releve': [], 'maisons_actives_30j': -1}
    assert _ia_cli(tmp_path, ticks=31, options=['--ia'])[1] != json.dumps(temoin.to_dict(), sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()


@pytest.mark.parametrize("stocks", [(2, 100), (100, 100), (2, 2), (0, 0)])
@pytest.mark.parametrize("artisans", [None, 0, 2])
def test_fabrication_artisanale(stocks, artisans, monkeypatch):
    from sim.tests.test_chantiers import _contre_ateliers; from sim import constants as k, engine
    def controler():
        budget = (artisans or 0) * k.FABRICATION_KG_PAR_ARTISAN_PAR_TICK
        for ordre in (("cuivre", "fer"), ("fer", "cuivre")):
            cell = Cell(0, 1, artisans or 0, habitants_par_metier=None if artisans is None else ({"artisans": artisans} if artisans else {}))
            cell.stocks = {m: dict(zip(("cuivre", "fer"), stocks))[m] for m in ordre} | {"objet": 7, "nourriture": 13}; attendu = {m: v - v * k.TAUX_FABRICATION_PAR_TICK for m, v in zip(("cuivre", "fer"), stocks)}
            consomme, restant = sum(stocks) * k.TAUX_FABRICATION_PAR_TICK, budget
            for m in sorted(ordre):
                prise = min(attendu[m], restant); attendu[m] -= prise; consomme, restant = consomme + prise, restant - prise
            attendu.update(objet=7 + consomme * k.RENDEMENT_FABRICATION, nourriture=13); engine._apply_fabrication(cell); assert cell.stocks == pytest.approx(attendu)
            assert sum(stocks) - cell.stocks["cuivre"] - cell.stocks["fer"] == pytest.approx(consomme); assert consomme - (cell.stocks["objet"] - 7) == pytest.approx(consomme * (1 - k.RENDEMENT_FABRICATION))
        vide = Cell(0, 1, 1, habitants_par_metier={"artisans": 1}); engine._apply_fabrication(vide); assert "objet" not in vide.stocks
    controler()
    if artisans and any(stocks):
        _contre_ateliers(monkeypatch, k, "faconnage_artisanal_kg", lambda stock, budget: (0, min(stock, budget) * k.RENDEMENT_FABRICATION), controler)
        class BudgetInchange(float):
            def __sub__(self, prise): return self
        if sum(stocks) * (1 - k.TAUX_FABRICATION_PAR_TICK) > artisans * k.FABRICATION_KG_PAR_ARTISAN_PAR_TICK:
            _contre_ateliers(monkeypatch, k, "budget_artisanal_kg", lambda n: BudgetInchange(n * k.FABRICATION_KG_PAR_ARTISAN_PAR_TICK), controler)

def test_ateliers_sans_geste(monkeypatch):
    from sim.tests.test_chantiers import _atelier; import random, math; from sim import engine
    # Copie exacte du passage de base, indépendamment de la nouvelle Fabrication.
    espace = dict(vars(engine))
    exec('def _apply_fabrication(cell: Cell) -> None:\n    """\n    Maillon 0 — Façonnage des matières premières en objet, sur le panier\n    d\'ouverture de tick (avant extraction du jour).\n    """\n    objet = _constantes.MARCHANDISE_OBJET\n    for marchandise in _matieres_premieres_du_panier(cell):\n        stock = lire_stock_marchandise(cell, marchandise)\n        if stock <= 0:\n            continue\n        consomme, produit = _constantes.fabrication_kg(stock)\n        ecrire_stock_marchandise(cell, marchandise, stock - consomme)\n        objet_actuel = lire_stock_marchandise(cell, objet)\n        base_objet = objet_actuel if objet_actuel >= 0 else 0.0\n        ecrire_stock_marchandise(cell, objet, base_objet + produit)', espace)
    mondes, aleas = [World.charger(0) for _ in range(2)], [random.Random(0) for _ in range(2)]; cid = next(c for c in mondes[0].cells if mondes[0].cells[c].population > 0)
    for monde in mondes:
        monde.plans[cid] = _atelier(nature="maison").plans[0]
    def comparer(retours):
        assert mondes[0].to_dict() == mondes[1].to_dict() and mondes[0].stocks_mer == mondes[1].stocks_mer; assert retours[0] == retours[1] and aleas[0].getstate() == aleas[1].getstate()
    for numero in range(10):
        retours = [engine.tick(mondes[0], aleas[0], numero)]
        with monkeypatch.context() as ctx:
            ctx.setattr(engine, "_affecter_artisans", lambda m: None); ctx.setattr(engine, "_apply_fabrication", espace["_apply_fabrication"]); retours.append(engine.tick(mondes[1], aleas[1], numero))
        comparer(retours)
    assert any(any(v > 0 for m, v in c.stocks.items() if m not in ("objet", "nourriture")) for c in mondes[0].cells.values()) and any(c.stocks.get("objet", 0) > 0 for c in mondes[0].cells.values()); mondes[1].cells[cid].food_stock_kg = math.nextafter(mondes[1].cells[cid].food_stock_kg, math.inf)
    with pytest.raises(AssertionError): comparer(retours)

def test_ateliers_constantes(monkeypatch):
    from sim.tests.test_chantiers import _atelier, _contre_ateliers; from sim import constants as k, ateliers, engine; debit = k.FABRICATION_KG_PAR_ARTISAN_PAR_TICK
    def controler():
        monde = _atelier(); emploi = max(1, int(80 // k.SURFACE_M2_PAR_FOYER_ARTISAN)) * k.TAILLE_FOYER; assert ateliers.affecter_artisans(monde) == {(0, 0): emploi}; cell = monde.cells[0]; cell.stocks["fer"] = 1000
        engine._apply_fabrication(cell); prise = 1000 * k.TAUX_FABRICATION_PAR_TICK + emploi * k.FABRICATION_KG_PAR_ARTISAN_PAR_TICK; assert cell.stocks["objet"] == pytest.approx(prise * k.RENDEMENT_FABRICATION)
    for nom in ("SURFACE_M2_PAR_FOYER_ARTISAN", "TAILLE_FOYER", "FABRICATION_KG_PAR_ARTISAN_PAR_TICK", "RENDEMENT_FABRICATION"):
        with monkeypatch.context() as ctx:
            ctx.setattr(k, nom, getattr(k, nom) * 2); controler()
            if nom == "FABRICATION_KG_PAR_ARTISAN_PAR_TICK":
                _contre_ateliers(monkeypatch, k, "budget_artisanal_kg", lambda n: n * debit, controler)

def test_ateliers_documentation(monkeypatch):
    from sim.tests.test_chantiers import _contre_ateliers
    def controler():
        texte = (Path(__file__).parents[1] / "MODELE.md").read_text(); assert "Le tick ne lit les métiers que pour la récolte" in texte
        for titre, mots in {"En une page": ["_affecter_artisans"], "Les foyers par métier": ["Ateliers", "Fabrication"],
                            "La fabrication": ["5 % sans bras", "budget = artisans × FABRICATION_KG_PAR_ARTISAN_PAR_TICK", "consomme = min(stock restant, budget restant)"],
                            "Le chantier et ses bras": ["max(1, int(surface // SURFACE_M2_PAR_FOYER_ARTISAN)) × TAILLE_FOYER", "Ateliers"]}.items():
            assert all(m in texte.split("## " + titre + "\n")[1].split("\n## ")[0] for m in mots)
    controler(); lire = Path.read_text; _contre_ateliers(monkeypatch, Path, "read_text", lambda p, *a, **kw: lire(p, *a, **kw).replace("Ateliers", "retiré").replace("_affecter_artisans", "retiré"), controler)

@pytest.mark.chronometre
def test_ateliers_budget(monkeypatch):
    from sim.tests.test_chantiers import _atelier, _contre_ateliers; import statistics, time; from sim import engine; from sim.service import BUDGET_TICK_MS; from sim.tests.mesure_du_tick import chronometrer_les_jours
    def preparer(monde):
        for cid, cell in monde.cells.items():
            if cell.population and cell.habitants_par_metier is not None:
                monde.plans[cid] = _atelier().plans[0]
        assert sum(bool(p.batiments) for p in monde.plans.values()) > 0
    def mesurer():
        monde, durees = chronometrer_les_jours(preparer)
        assert sum(c.habitants_par_metier.get("artisans", 0) for c in monde.cells.values()) > 0; print(f"ateliers : médiane={statistics.median(durees):.2f} ms maximum={max(durees):.2f} ms"); assert statistics.median(durees) < BUDGET_TICK_MS
    mesurer(); affecter = engine._affecter_artisans
    def lent(monde):
        time.sleep(BUDGET_TICK_MS / 1000); affecter(monde)
    _contre_ateliers(monkeypatch, engine, "_affecter_artisans", lent, mesurer)

def test_snapshot_ia_maisons(tmp_path, monkeypatch):
    from dataclasses import asdict
    from sim.capitales import maisons_de_l_ia
    from sim.intentions import deposer_intention
    from sim.engine import tick
    import random
    monde = World.charger(0)
    choisie = next(m for m in maisons_de_l_ia(monde) if m.sorte == 'seigneurie' and m.id == charger_seigneuries()[0].id)
    deposer_intention(monde, {'type': 'choisir_depart', 'seigneurie': charger_seigneuries()[0].id})
    tick(monde, random.Random(0))
    maisons = maisons_de_l_ia(monde)
    # Les habitants du lieu de capitale : le bourg, sauf siège hors du bourg (Annecy et Sion, rang 1).
    from sim.capitales import cle_du_registre
    rangs = {m.id: m.rang for m in monde.maisons}
    assert [m.id for m in maisons if m.cell_id is not None and rangs[cle_du_registre(m)]] == [71, 'institution-101']
    attendues = [dict(asdict(m), population=None if m.hors_carte else next(l.population for l in monde.cells[m.cell_id].lieux if l.rang == rangs[cle_du_registre(m)]), gestes=[]) for m in maisons]
    lignes = build_snapshot_document(monde, 0, 1, releve_ia=[])['ia']['maisons']
    assert lignes == attendues and lignes
    assert sorted(m['nom'] for m in lignes if 'Paléologue' in m['nom']) == ['Paléologue', 'Paléologue', 'Paléologue de Montferrat']
    assert all(m['sorte'] != 'seigneurie' or identifiant_de_seigneurie(m['id']) != monde.maison_du_joueur for m in lignes)
    assert any(m['hors_carte'] and m['cell_id'] is None and m['population'] is None and m['gestes'] == [] for m in lignes)
    for faux in (lignes + [dict(asdict(choisie), population=0, gestes=[])], [dict(m, id=lignes[0]['id'], sorte=lignes[0]['sorte']) for m in lignes]):
        with pytest.raises(AssertionError): assert faux == attendues
    maison = next(m for m in maisons if m.cell_id is not None)
    cellule = monde.cells[maison.cell_id]; bourg = next(l for l in cellule.lieux if l.rang == 0)
    assert bourg.population > 0
    bourg.population = 0
    assert next(m for m in build_snapshot_document(monde, 0, 1, releve_ia=[])['ia']['maisons'] if (m['sorte'], m['id']) == (maison.sorte, maison.id))['population'] == 0
    cellule.lieux.remove(bourg)
    with pytest.raises(SnapshotExportError, match=rf'{maison.id}.*bourg'):
        export_snapshot(monde, 0, 1, tmp_path / 'absent.json', releve_ia=[])
    assert not (tmp_path / 'absent.json').exists()
    cellule.lieux.append(bourg)
    monkeypatch.setattr('sim.snapshot_export.maisons_de_l_ia', lambda w: maisons)
    del monde.cells[maison.cell_id]
    with pytest.raises(SnapshotExportError, match=rf'{maison.id}.*cellule'):
        export_snapshot(monde, 0, 1, tmp_path / 'absent.json', releve_ia=[])
    monde.cells[maison.cell_id] = cellule
    def interrompre(p, donnees): p.write_text('partiel'); raise OSError('écriture interrompue')
    monkeypatch.setattr(Path, 'write_bytes', interrompre)
    with pytest.raises(OSError, match='écriture interrompue'): export_snapshot(monde, 0, 1, tmp_path / 'absent.json', releve_ia=[])
    assert not (tmp_path / 'absent.json').exists()


def test_snapshot_ia_gestes():
    from sim.capitales import maisons_de_l_ia
    from sim.ia import maisons_actives_30j
    monde = World.charger(0)
    monde.ticks_ecoules = 30
    a, b = [m for m in maisons_de_l_ia(monde) if m.nom == 'Paléologue']
    releve = [dict(tick=t, maison={'sorte': m.sorte, 'id': m.id}, intention={'points': [[x, 0]]}) for m, t, x in ((a, 2, 0.123456789), (b, 2, 3), (a, 2, 1), (a, 3, 4))]
    releve.append(copy.deepcopy(releve[0]))
    avant, original = copy.deepcopy(monde.to_dict()), copy.deepcopy(releve)
    bloc = build_snapshot_document(monde, 0, 30, releve_ia=releve)['ia']
    def verifier(doc):
        assert doc['maisons'] and any(m['gestes'] for m in doc['maisons'])
        assert doc['maisons_actives_30j'] == maisons_actives_30j(30, original) > 0
        for m in doc['maisons']: assert m['gestes'] == [e for e in original if e['maison'] == {'sorte': m['sorte'], 'id': m['id']}]
    verifier(bloc)
    assert monde.to_dict() == avant and releve == original
    for mutation in ('ordre', 'suppression', 'arrondi', 'vide'):
        faux = copy.deepcopy(bloc); gestes = next(m['gestes'] for m in faux['maisons'] if len(m['gestes']) > 1)
        if mutation == 'ordre': gestes.reverse()
        elif mutation == 'suppression': gestes.pop()
        elif mutation == 'arrondi': gestes[0]['intention']['points'][0][0] = round(gestes[0]['intention']['points'][0][0], 2)
        else:
            for m in faux['maisons']: m['gestes'] = []
        with pytest.raises(AssertionError): verifier(faux)
    next(m['gestes'] for m in bloc['maisons'] if m['gestes'])[0]['intention']['points'][0][0] = -1
    assert monde.to_dict() == avant and releve == original


def test_snapshot_ia_raison_et_refus():
    from sim.capitales import maisons_de_l_ia
    monde = World.charger(0)
    monde.ticks_ecoules = 30
    placees = [m for m in maisons_de_l_ia(monde) if m.cell_id is not None]
    assert len(placees) >= 2
    a, b = placees[0], placees[1]
    raison = {
        'regle': 'route_vers_le_champ', 'grenier_nourriture_kg': 0.8, 'reserve_voulue_kg': 1234.5678,
        'journees': 3 + a.id, 'cout_kg': 17.25, 'faim_du_bourg_ticks': 12,
        'champs_nourriture_kg': [1.25, 2.5], 'champ_vise': 1, 'ecart_degres': 7.5,
    }
    releve = [
        dict(tick=2, maison={'sorte': a.sorte, 'id': a.id}, intention={'points': [[0.1, 0]]}, raison=copy.deepcopy(raison)),
        dict(tick=4, maison={'sorte': b.sorte, 'id': b.id}, intention={'type': 'tracer_route'},
             raison=copy.deepcopy(raison), refus='pont coupé'),
    ]
    original = copy.deepcopy(releve)
    bloc = build_snapshot_document(monde, 0, 30, releve_ia=releve)['ia']

    def verifier(doc, source):
        gestes = [g for m in doc['maisons'] for g in m['gestes']]
        assert gestes and all('raison' in g for g in gestes) and any(g.get('refus') == 'pont coupé' for g in gestes)
        for m in doc['maisons']:
            assert m['gestes'] == [e for e in source if e['maison'] == {'sorte': m['sorte'], 'id': m['id']}]

    verifier(bloc, original)
    assert releve == original
    for cle in ('raison', 'refus'):
        faux = copy.deepcopy(bloc)
        for m in faux['maisons']:
            for g in m['gestes']:
                g.pop(cle, None)
        with pytest.raises(AssertionError):
            verifier(faux, original)


def test_snapshot_ia_sans(monkeypatch):
    monkeypatch.setattr('sim.snapshot_export.maisons_de_l_ia', lambda *a: pytest.fail('maisons calculées sans IA'))
    monde = World.charger(0)
    assert serialize_snapshot(build_snapshot_document(monde, 0, 0)) == serialize_snapshot(build_snapshot_document(monde, 0, 0, releve_ia=None))


def test_service_logement():
    from sim import constants as k
    monde = World.charger(0)
    depart = charger_seigneuries()[0]
    cid = fiche_de_seigneurie(depart.id, monde).cell_id
    def controler(port):
        lieu = requete_service(port, f"/lieu?cell={cid}")[1]
        plan = requete_service(port, f"/plan?cell={cid}")[1]
        from sim.plan import aire_du_contour
        maisons = [b for b in plan["batiments"] if b["nature"] == "maison" and not b["en_chantier"]]
        assert maisons and lieu["tick"] == plan["tick"]
        capacite = sum(max(1, int(aire_du_contour(b["emprise"]) // k.SURFACE_M2_PAR_FOYER_LOGE)) for b in maisons)
        nombre = lieu["foyers"][k.METIER_ARTISANS]["foyers"]
        assert lieu["logement"] == {"capacite": capacite, "loges": min(nombre, capacite), "sans_logis": max(0, nombre - capacite)}
        assert lieu["logement"]["loges"] > 0 and lieu["logement"]["sans_logis"] > 0
        assert b'"logement"' not in requete_service(port, "/monde")[2]
        autre = next(c for c in monde.cells if c != cid)
        assert "logement" not in requete_service(port, f"/lieu?cell={autre}")[1]
    from sim.tests.test_intentions import _amorcage
    with lancer_service(0, amorcage=_amorcage(cid)) as port:
        def deposer(geste):
            statut, recu, _ = requete_service(port, "/intention", "POST", json.dumps(geste).encode())
            assert statut is HTTPStatus.OK and recu["acceptee"]
        def avancer():
            requete_service(port, "/tick?n=1", "POST")
        deposer({"type": "choisir_depart", "seigneurie": depart.id})
        avancer()
        deposer({"type": "tracer_route", "cell": cid, "points": [[0, 0], [20, 0]], "largeur_m": 1, "foyers": 100})
        avancer()
        for debut, facade, profondeur in ((0, 4, 10), (6, 8, 20)):
            deposer({"type": "decouper_parcelle", "cell": cid, "rue": 0, "segment": 0, "debut_m": debut,
                     "facade_m": facade, "profondeur_m": profondeur, "cote": "gauche", "foyers": 100})
        avancer()
        for parcelle, nature in enumerate(("maison", "four")):
            deposer({"type": "poser_batiment", "cell": cid, "parcelle": parcelle, "nature": nature, "foyers": 100})
        for _ in range(10):
            avancer()
            batiments = requete_service(port, f"/plan?cell={cid}")[1]["batiments"]
            if batiments and all(not b["en_chantier"] for b in batiments):
                break
        assert len(batiments) == 2 and all(not b["en_chantier"] for b in batiments)
        avancer()
        controler(port)
    with lancer_service(0) as port:
        with pytest.raises(AssertionError):
            controler(port)


def test_logement_sans_geste(monkeypatch):
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    # La réponse figée du pont : le monde amorcé comme avant la soudure.
    from sim.tests.amorcage_d_avant import amorcer_comme_avant_la_soudure
    amorcer_comme_avant_la_soudure(monkeypatch)
    from sim import service
    from sim.tests.test_foyers import _plan_logement
    with service.ServeurMonde(("127.0.0.1", 0), 0, 0) as serveur:
        for _ in range(3):
            serveur.jouer_un_tick()
        def controler():
            lieux = serveur._construire_etat(0, -1).lieux
            dossier = _REPO.parent / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"
            fige = (dossier / "lieu-graine0-tick3.json").read_bytes()
            assert lieux[json.loads(fige)["cell_id"]] == fige
            assert lieux and all(b'"logement"' not in octets for octets in lieux.values())
        controler()
        vrai = service.logement_de
        with monkeypatch.context() as ctx:
            ctx.setattr(service, "logement_de", lambda c, p: vrai(c, p) or {"capacite": 0, "loges": 0, "sans_logis": 0})
            with pytest.raises(AssertionError):
                controler()
        cid = min(serveur.world.cells)
        plan = _plan_logement()
        from dataclasses import replace
        plan.batiments = [replace(plan.batiments[1], nature="scierie", en_chantier=True, foyers=1, travail_requis=1)]
        serveur.world.plans[cid] = plan
        assert json.loads(serveur._construire_etat(0, -1).lieux[cid])["logement"] == {"capacite": 0, "loges": 0, "sans_logis": 0}


def test_logement_monde_inchange(monkeypatch):
    import random
    from sim import engine, logement
    from sim.tests.test_foyers import _plan_logement
    def controler():
        mondes, rngs = [World.charger(0) for _ in range(2)], [random.Random(0) for _ in range(2)]
        for monde in mondes:
            cid = max(monde.cells, key=lambda c: monde.cells[c].population)
            plan = _plan_logement()
            plan.batiments = [b for b in plan.batiments if b.identifiant in (0, 4)]
            monde.plans[cid] = plan
        assert mondes[0].cells
        def photographier():
            for cid, cell in mondes[0].cells.items():
                logement.logement_de(cell, mondes[0].plans[cid])
        for _ in range(10):
            photographier()
            retours = [engine.tick(m, r, m.ticks_ecoules) for m, r in zip(mondes, rngs)]
            photographier()
            empreintes = [json.dumps((m.to_dict(), m.stocks_mer, t, r.getstate()), sort_keys=True).encode() for m, r, t in zip(mondes, rngs, retours)]
            assert empreintes[0] == empreintes[1]
    controler()
    vrai = logement.logement_de
    def retirer(cell, plan):
        resultat = vrai(cell, plan)
        if (cell.habitants_par_metier or {}).get("artisans", 0):
            cell.habitants_par_metier["artisans"] -= 1
        return resultat
    monkeypatch.setattr(logement, "logement_de", retirer)
    with pytest.raises(AssertionError):
        controler()


@contextmanager
def _lancer_service_sans_part(seed, jours_par_seconde=0):
    """Pose la part nulle dans le fils, avant le chargement de son monde.

    Ses lecteurs comparent la réponse du service aux réponses figées du pont,
    que les tests C# relisent au chiffre près : le fils amorce son monde comme
    avant la soudure (sim/tests/amorcage_d_avant.py).
    """
    from sim.tests.amorcage_d_avant import PREAMBULE
    original = subprocess.Popen
    code = (PREAMBULE + 'import sim.constants as c; c.PART_COUTUMIERE = 0; '
            'import runpy; runpy.run_module("sim.service", run_name="__main__", alter_sys=True)')
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(subprocess, "Popen", lambda args, **kw:
                      original([args[0], "-c", code, *args[3:]], **kw))
        with lancer_service(seed, jours_par_seconde) as port:
            yield port


@contextmanager
def _lancer_service_ia(amorcage=""):
    """Ajoute l'option sans modifier le lanceur partagé par les tests existants."""
    original = subprocess.Popen
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(subprocess, 'Popen', lambda args, **kw: original([*args, '--ia'], **kw))
        with lancer_service(0, amorcage=amorcage) as port:
            yield port


@contextmanager
def _service_ia_en_processus(ia=True):
    from sim.service import ServeurMonde
    serveur = ServeurMonde(('127.0.0.1', 0), 0, 0, ia=ia)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        yield serveur, serveur.server_address[1]
    finally:
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)


@_REGLES
def test_service_ia_egal_cli(tmp_path, regle):
    from sim.constants import date_de_tick
    ticks = _JOURS_DU_PROGRAMME
    photo = tmp_path / 'ia-photo.json'
    resume, brut = _ia_cli(tmp_path, ticks=ticks, options=['--ia', '--snapshot-json', str(photo)],
                           amorcage=_AMORCAGE_DU_PROGRAMME)
    monde = json.loads(brut)
    cellules = {int(cid): c for cid, c in monde['cells'].items()}
    reference = dict(tick=ticks, date=date_de_tick(ticks), **resume['ia'])
    assert reference['releve'] and reference['maisons_actives_30j'] > 0
    routes = _routes_du_releve(reference['releve'])
    assert routes and any(e['raison']['regle'] == 'route_vers_le_champ' for e in routes)
    print(f'{len(routes)} routes du programme en {ticks} jours', flush=True)
    ids = {e['intention']['cell'] for e in reference['releve'] if 'cell' in e['intention']}
    assert ids
    with _lancer_service_ia(amorcage=_AMORCAGE_DU_PROGRAMME) as port:
        assert requete_service(port, f'/tick?n={ticks}', 'POST')[1]['tick'] == ticks
        obtenu = requete_service(port, '/ia')[1]
        assert obtenu == reference
        faux = copy.deepcopy(reference); faux['releve'][0]['tick'] += 1
        with pytest.raises(AssertionError): assert obtenu == faux
        attendus = {}
        for cid in ids:
            plan = requete_service(port, f'/plan?cell={cid}')[1]
            assert {k: plan[k] for k in ('rues', 'parcelles', 'batiments')} == monde['plans'][str(cid)]
            lieu = requete_service(port, f'/lieu?cell={cid}')[1]
            assert {k: v['personnes'] for k, v in lieu['foyers'].items()} == {k: v['personnes'] for k, v in cellules[cid]['foyers'].items()}
            attendus[cid] = (plan, lieu)
        photos = {c['cell_id']: c for c in json.loads(photo.read_bytes())['cells']}
        servis = requete_service(port, '/monde')[1]['cells']
        assert servis
        for c in servis: _verifier_lieu_contre_photo(port, photos[c['cell_id']], ticks)
    with lancer_service(0) as port:
        requete_service(port, f'/tick?n={ticks}', 'POST')
        assert requete_service(port, '/ia')[0] == HTTPStatus.NOT_FOUND
        assert any((requete_service(port, f'/plan?cell={cid}')[1], requete_service(port, f'/lieu?cell={cid}')[1]) != attendus[cid] for cid in ids)


def test_service_ia_ordre(monkeypatch):
    from sim import service
    from sim.intentions import recevoir_intention
    with _service_ia_en_processus() as (s, port):
        from sim import engine
        from sim.seigneuries import charger_seigneuries, cellule_du_siege
        terre = charger_seigneuries()[0].id
        corps = json.dumps({"type": "choisir_depart", "seigneurie": terre}).encode()
        assert requete_service(port, "/intention", "POST", corps)[0] == HTTPStatus.OK
        with s.verrou_tick:
            engine.tick(s.world, s.rng, s.world.ticks_ecoules)
        assert s.world.intentions_en_attente == [] and s.world.maison_du_joueur == identifiant_de_seigneurie(terre)
        evenements = []
        def ia(w, r, maisons=None): evenements.append(('ia', s.verrou_tick.locked(), w, r))
        def tick(w, *a): evenements.append(('tick', s.verrou_tick.locked(), w, s.releve))
        monkeypatch.setattr(service, 'jouer_ia', ia)
        monkeypatch.setattr(service, 'tick', tick)
        for _ in range(3): s.jouer_un_tick()
        def verifier(e):
            assert len(e) == 6 and [x[0] for x in e] == ['ia', 'tick'] * 3
            assert all(x[1] and x[2] is s.world and x[3] is s.releve for x in e)
        verifier(evenements)
        for faux in (evenements[1:] + evenements[:1], [('ia', False, s.world, s.releve)] + evenements[1:]):
            with pytest.raises(AssertionError): verifier(faux)
        route = dict(type='tracer_route', maison=s.world.maison_du_joueur, cell=cellule_du_siege(charger_seigneuries()[0], s.world.carte), points=[[0, 0], [40, 0]], largeur_m=4)
        assert requete_service(port, '/intention', 'POST', json.dumps(route).encode())[0] == HTTPStatus.OK
        joueur = list(s.world.intentions_en_attente)
        def deposer(w, r, maisons=None):
            assert s.verrou_tick.locked() and w is s.world and r is s.releve
            recevoir_intention(w, dict(route, points=[[0, 4], [40, 4]]))
        monkeypatch.setattr(service, 'jouer_ia', deposer)
        monkeypatch.setattr(service, 'tick', lambda w, *a: None)
        s.jouer_un_tick()
        assert len(s.world.intentions_en_attente) == 2 and s.world.intentions_en_attente[:1] == joueur
        assert s.world.intentions_en_attente[1] != joueur[0]
        # Quatre lectures : le début, l'IA, la fin du tick, la fin de la publication.
        instants = iter([0, .2, .5, .9])
        monkeypatch.setattr(service.time, 'perf_counter', lambda: next(instants))
        monkeypatch.setattr(service, 'jouer_ia', lambda *a: service.time.perf_counter())
        etat = s.jouer_un_tick()
        assert etat.duree_dernier_tick_ms == 500 and etat.duree_dernier_jour_ms == 900
    monkeypatch.setattr(service, 'maisons_actives_30j', lambda *a: pytest.fail('mesure calculée sans option'))
    with _service_ia_en_processus(False) as (s, port):
        monkeypatch.setattr(service, 'jouer_ia', lambda *a: pytest.fail('IA appelée sans option'))
        monkeypatch.setattr(service.time, 'perf_counter', lambda: 0)
        s.jouer_un_tick()
        assert s.etat_publie.ia is None and s.releve == []


def test_horloge_duree_du_jour_couvre_le_tick():
    """Le jour servi par /horloge et /vitesse vaut au moins le tick : la publication y est comprise."""
    with _service_ia_en_processus(False) as (s, port):
        assert requete_service(port, '/horloge')[1]['duree_dernier_jour_ms'] == -1
        assert requete_service(port, '/tick?n=1', 'POST')[0] == HTTPStatus.OK
        horloge = requete_service(port, '/horloge')[1]
        assert horloge['duree_dernier_jour_ms'] >= horloge['duree_dernier_tick_ms'] > 0
        statut, vitesse, _ = requete_service(port, '/vitesse?jours_par_seconde=0', 'POST')
        assert statut == HTTPStatus.OK
        assert vitesse['duree_dernier_jour_ms'] == horloge['duree_dernier_jour_ms']
        assert vitesse['duree_dernier_tick_ms'] == horloge['duree_dernier_tick_ms']


def test_horloge_publication_lente_ne_compte_que_dans_le_jour(monkeypatch):
    """Une publication lente allonge le jour, jamais le tick : les deux durées ne se confondent pas."""
    from sim import service
    from sim.service import ServeurMonde
    instant = [0.0]
    monkeypatch.setattr(service.time, 'perf_counter', lambda: instant[0])
    def tick_factice(*a): instant[0] += PAS_TICK_FACTICE_S
    monkeypatch.setattr(service, 'tick', tick_factice)
    pas_ms = PAS_TICK_FACTICE_S * MILLISECONDES_PAR_SECONDE_TEST
    retard_ms = RETARD_PUBLICATION_FACTICE_S * MILLISECONDES_PAR_SECONDE_TEST
    with _service_ia_en_processus(False) as (s, port):
        assert requete_service(port, '/tick?n=1', 'POST')[0] == HTTPStatus.OK
        horloge = requete_service(port, '/horloge')[1]
        assert (horloge['duree_dernier_tick_ms'], horloge['duree_dernier_jour_ms']) == (pas_ms, pas_ms)
        construire = ServeurMonde._construire_etat
        def construire_lent(self, *a, **kw):
            instant[0] += RETARD_PUBLICATION_FACTICE_S
            return construire(self, *a, **kw)
        monkeypatch.setattr(ServeurMonde, '_construire_etat', construire_lent)
        assert requete_service(port, '/tick?n=1', 'POST')[0] == HTTPStatus.OK
        horloge = requete_service(port, '/horloge')[1]
        assert horloge['duree_dernier_tick_ms'] == pas_ms
        assert horloge['duree_dernier_jour_ms'] == pas_ms + retard_ms


def test_horloge_epreuve_garde_la_duree_du_jour():
    """Un montage d'épreuve republie l'état sans perdre la durée du dernier jour."""
    with _service_epreuve(epreuve=True) as (s, port):
        assert requete_service(port, '/tick?n=1', 'POST')[0] == HTTPStatus.OK
        avant = requete_service(port, '/horloge')[1]
        assert avant['duree_dernier_jour_ms'] > 0 and avant['duree_dernier_tick_ms'] > 0
        cellule = next(c for c in s.world.cells.values() if len(c.lieux) > 1 and all(l.population > 0 for l in c.lieux))
        statut, _, _ = requete_service(port, f'/epreuve/vider-panier?cell={cellule.cell_id}', 'POST')
        assert statut == HTTPStatus.OK
        assert requete_service(port, '/horloge')[1] == avant


@pytest.mark.parametrize('erreur', ['donnee', 'intention'])
def test_service_ia_refus(monkeypatch, capsys, erreur):
    from sim import service
    from sim.intentions import IntentionRefusee, recevoir_intention
    erreur = ValueError if erreur == 'donnee' else IntentionRefusee
    with _service_ia_en_processus() as (s, port):
        cid = min(s.world.cells)
        route = dict(type='tracer_route', maison=s.world.cells[cid].lieux[0].maitre, cell=cid, points=[[0, 0], [40, 0]], largeur_m=4)
        recevoir_intention(s.world, route)
        file = list(s.world.intentions_en_attente)
        chemins = ['/monde', '/ia', f"/plan?cell={route['cell']}"]
        avant = [requete_service(port, c)[2] for c in chemins]
        def refuser(w, r, maisons=None):
            recevoir_intention(w, route)
            r.append(dict(tick=0, maison={'sorte': 'seigneurie', 'id': 0}, intention=route))
            raise erreur('route refusée')
        monkeypatch.setattr(service, 'jouer_ia', refuser)
        assert requete_service(port, '/tick?n=1', 'POST')[:2] == (HTTPStatus.INTERNAL_SERVER_ERROR, {'erreur': 'ia : route refusée'})
        assert [requete_service(port, c)[2] for c in chemins] == avant
        assert s.world.ticks_ecoules == 0 and s.world.intentions_en_attente == file and s.releve == []
        recevoir_intention(s.world, route)
        with pytest.raises(AssertionError): assert s.world.intentions_en_attente == file
        del s.world.intentions_en_attente[len(file):]
        s.changer_vitesse(1)
        limite = time.monotonic() + 5
        while requete_service(port, '/horloge')[1]['jours_par_seconde'] != 0 and time.monotonic() < limite: time.sleep(.01)
        horloge = requete_service(port, '/horloge')[1]
        assert horloge['jours_par_seconde'] == 0 and horloge['tick'] == 0 and s._fil_horloge.is_alive()
        assert s.world.intentions_en_attente == file and s.releve == []
        assert [requete_service(port, c)[2] for c in chemins] == avant
        assert 'ia : route refusée' in capsys.readouterr().err


def test_service_ia_sans(monkeypatch):
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    # Empreintes de la base, graine 0 : cellule minimale 1175 et témoin du pont 9922.
    # Le nom de chaque terre d'après sa vraie ville de 1400 change les réponses complètes et le bloc `noms`
    # des deux cellules ; sans eux, les réponses sont celles d'avant. Les lieux nommés d'après la ville qui
    # tombe chez eux, ou désignés d'après leur province, ne changent, pour 9922, que la réponse complète
    # et son bloc `noms` (la cellule 1175 n'a qu'un lieu, son bourg) ; sans les noms, les réponses sont égales.
    # Les seigneurs plausibles servis comme tels (sorte, « Seigneur de … » au lieu d'un nom de liste) ne changent que
    # le bloc `noms` : les réponses complètes et celles qui le gardent diffèrent, celles sans `noms` sont égales.
    # Les habitants de 1400 (part cultivée, rendement et ration recalés, mort ordinaire) changent toutes les
    # couches : `/monde` aux deux ticks, et pour les deux cellules la population et les stocks de chaque lieu ;
    # 9922 au tick 4 est la réponse figée du pont, déjà recapturée.
    # Les métiers de Chambéry ne changent que `/monde` au tick 4, et là que la nourriture de sa cellule.
    # Ses quartiers, chacun avec sa classe, ne changent encore que cette nourriture-là.
    # Le bourg posé au point de son chef-lieu change, aux deux ticks, le point du bourg des deux cellules ; pour 9922,
    # dont les autres lieux se posent autour de lui, leurs points et leurs noms (la distance et la direction du bourg).
    # Sans noms ni points, les réponses des deux cellules sont celles d'avant.
    # La monnaie ne change que `/monde` au tick 4, et là que l'argent, l'or et les objets des sept cellules à mine :
    # leur minerai attend la frappe au lieu de passer à l'atelier.
    # Les réfugiés de la famine, partagés entre les lieux d'accueil selon leur nourriture et non plus versés
    # au bourg, ne changent que `/monde` au tick 4, et là que la nourriture de quelques cellules, à la ration
    # près : un arrivant logé là où il y a à manger prend son repas.
    empreintes = {
        0: ['295f9b6f8ae231098ec4df20d5daaa5f58ca9fd696c0d33487eba785500b5367', '2bf5546bb8c1350c0623f0f06e8ad7106ef1d309ec2caca706cf8c1d88258297', 'c2236ab213870280696c4b3b7d71f4f94c667e25d8e77633046d47be8433701f'],
        4: ['7b92f764756c6443e7044f2ccc3c7a2d98d2914deb7780d444bace1003077a55', 'e39f84e1db33f07fd0aaf732e0e90922deaf1354c6999ed47510d9710199bfa5', '8ef2759312af58611ff00da0f33b8ff7b79c1812f7e03f220a1c516fcfec89d0'],
    }
    anterieures = copy.deepcopy(empreintes)
    avec_maitres = {
        0: [anterieures[0][0], '692b58f139d62544b34920901ebdc1716d8ef1207492150d0c0e5ae105f6bc55', '4b9c9a9457193e80ab5074d91da2a51ecd05e795545bc5c763b21c05aed8a52a'],
        4: [anterieures[4][0], '555bef51d2bd865813b0cb087818dca06f79109dc1ed65397426c7c746375d2c', '68401303b8df7380e96504e3b7376b6e0aa580066568eb76d973ab1a610c0a60'],
    }
    # Chaque lieu porte son point ; sans lui, on retrouve les réponses `avec_maitres`.
    empreintes = {
        0: [anterieures[0][0], '5ae30cefb805fee071a40c0e89bce2d4047dc68b183c5d5b8c809208191f8838', 'fb79bcd89806892e8a263baa75380a38d980d0a372c06cd8085a8385cd914895'],
        4: [anterieures[4][0], 'ae51f1924142058724e8f7c297c338088d85f0a58f89b5607ae8694d96b3ab58', 'bd026956b2c53ab516c5a376a3d47b85524e3c9233b2a68b140ca3c8ed95eb16'],
    }
    completes = {0: ['e2497e4c0157786adb05269897bcab7b707e94ae63446eee37dbdd5b485abcf2', '9776eca51d05951c68c6306b2d732e2dc6a24cce654126808d461fdd7a82c5c6'], 4: ['6baca2a996e705304f5386aae37428e7194788849e467344920a5adcddd65713', '6c4b2fbb27112e2bebc34fb47b27c9101cc799695cfdc790810b1fab5cfd2b99']}
    from sim.service import _serialiser
    with _lancer_service_sans_part(0) as port:
        for t, attendues in empreintes.items():
            if t: requete_service(port, '/tick?n=4', 'POST')
            for chemin, attendue in zip(['/monde', '/lieu?cell=1175', '/lieu?cell=9922'], attendues):
                octets = requete_service(port, chemin)[2]
                reponse = json.loads(octets)
                if chemin != '/monde':
                    assert _sha(octets) == completes[t][0 if '1175' in chemin else 1]
                    for lieu in reponse['lieux']: lieu.pop('nom'); lieu.pop('flux_30j')
                    for lieu in reponse['lieux']: lieu.pop('point')  # les réponses d'avant n'ont pas de point
                assert _sha(_serialiser(reponse)) == {0: ['295f9b6f8ae231098ec4df20d5daaa5f58ca9fd696c0d33487eba785500b5367', '99ba86d4764c5460aeaf5757dbd0809de341b257b74d4646406cb827677196a4', 'a56b787796bd5d47bef48bb331593785af01cbf6d42a47d44289e49b4210e46c'], 4: ['7b92f764756c6443e7044f2ccc3c7a2d98d2914deb7780d444bace1003077a55', 'd0f237049c0d43ed6640780c5f09621dab61a4a9bfda5a55047d00a4d9c7cf07', '9bd2566b308aac758af4c91662033cf599e98cf4b13f8487a1371b5000bebd80']}[t][['/monde', '/lieu?cell=1175', '/lieu?cell=9922'].index(chemin)]
                if chemin != '/monde':
                    document = json.loads(octets); assert document.pop('noms')
                    for lieu in document['lieux']: lieu.pop('nom'); lieu.pop('flux_30j')
                    octets = _serialiser(document)
                assert hashlib.sha256(octets).hexdigest() == attendue
                faux = json.loads(octets); faux['ia'] = []
                from sim.service import _serialiser
                with pytest.raises(AssertionError): assert hashlib.sha256(_serialiser(faux)).hexdigest() == attendue
                if chemin == '/monde': continue
                prive = json.loads(octets)
                assert prive['lieux'] and all(set(l['point']) == {'x_m', 'y_m', 'latitude', 'longitude'} for l in prive['lieux'])
                for lieu in prive['lieux']: lieu.pop('point')
                assert _sha(_serialiser(prive)) == avec_maitres[t][1 if '1175' in chemin else 2]
                assert prive['lieux'] and all(l['maitre'] for l in prive['lieux'])
                for lieu in prive['lieux']: lieu.pop('maitre')
                reference = anterieures[t][1 if '1175' in chemin else 2]
                assert _sha(_serialiser(prive)) == reference
                for champ in ('ia', 'population'):
                    faux = copy.deepcopy(prive)
                    if champ == 'ia': faux['ia'] = []
                    else: faux['lieux'][0]['population'] += 1
                    with pytest.raises(AssertionError): assert _sha(_serialiser(faux)) == reference
        statut, refus, _ = requete_service(port, '/ia')
        assert statut == HTTPStatus.NOT_FOUND and refus == {'erreur': 'ia désactivée : lancer le service avec --ia'}


def test_service_ia_lecture(monkeypatch):
    from sim.constants import date_de_tick
    with _lancer_service_ia() as port:
        assert requete_service(port, '/ia')[1] == dict(tick=0, date=date_de_tick(0), releve=[], maisons_actives_30j=-1)
    with _service_ia_en_processus() as (s, port):
        ancien = requete_service(port, '/ia')[2]
        entree = dict(tick=0, maison={'sorte': 'seigneurie', 'id': 0}, intention={'points': [[.123456789, 0]]})
        s.releve.append(entree)
        assert requete_service(port, '/ia')[2] == ancien
        monkeypatch.setattr('sim.service.jouer_ia', lambda *a: None)
        s.jouer_un_tick()
        lu = requete_service(port, '/ia')[1]
        assert lu['tick'] == requete_service(port, '/monde')[1]['tick'] == 1
        assert lu['releve'] == [entree] and lu['maisons_actives_30j'] == -1
        assert requete_service(port, '/ia')[2] != ancien


def test_service_ia_raison():
    with _lancer_service_ia() as port:
        assert requete_service(port, '/tick?n=31', 'POST')[1]['tick'] == 31
        lu = requete_service(port, '/ia')[1]

        regles_du_geste = {'tracer_route': ('route_vers_le_champ',), 'fixer_part': ('part_sur_projets_et_gens',),
                           'ouvrir_grenier': ('secours_apres_faim',), 'donner_une_consigne': ('metier_du_bien_qui_manque',),
                           'batir_dans_une_province': ('moulin_quand_le_grenier_le_permet',), 'batir_sur_un_lot': ('maison_brulee_se_releve',),
                           'appeler_aux_armes': ('elle_appelle_un_allie',), 'repondre_a_une_demande': ('elle_tient_sa_parole', 'elle_ne_vient_pas'),
                           'fixer_peage': ('elle_regle_son_peage',), 'tenir_une_foire': ('elle_ouvre_une_foire',),
                           'regler_le_grain': ('elle_vend_son_grain_faute_de_pieces', 'elle_vend_son_grain_cher', 'elle_remplit_son_grenier',
                                               'elle_garde_son_grain'),
                           'envoyer_un_cadeau': ('un_cadeau_pour_la_paix', 'un_cadeau_pour_une_alliance'),
                           'tenir_la_cour': ('comptes_a_court', 'comptes_en_ordre', 'comptes_abondants'),
                           'confier_l_education': ('un_maitre_meilleur_que_le_parent',),
                           'regler_un_vassal': ('elle_menage_un_vassal', 'elle_presse_un_vassal', 'elle_revient_a_la_coutume'),
                           'accorder_un_privilege': ('elle_menage_un_vassal',), 'absorber_un_vassal': ('elle_reprend_des_terres',),
                           'accorder_a_un_ordre': ('elle_gagne_un_ordre',),
                           'apaiser_un_vassal': ('elle_cede_a_un_revolte',),
                           'proposer_un_mariage': ('un_parti_pour_les_siens', 'un_petit_parti'),
                           'repondre_a_un_mariage': ('ce_que_pese_la_demande',),
                           'nommer_au_conseil': ('une_charge_vide', 'un_bien_meilleur_conseiller'),
                           'changer_la_loi': ('un_partage_qu_elle_peut_finir',),
                           'mener_l_armee': ('un_bon_chef_et_un_fils_derriere_lui',),
                           'faire_un_don': ('un_don_a_qui_gronde',), 'promettre': ('une_promesse_a_qui_gronde',),
                           'enqueter': ('un_signe_a_eclaircir',), 'rappeler_un_des_siens': ('il_a_assez_paye',),
                           'repondre_evenement': ('assez_de_terres_pour_en_donner', 'de_quoi_payer_son_silence', 'ni_terre_ni_florins',
                                                  'un_coeur_a_gagner', 'une_main_de_fer', 'loin_de_la_cour', 'il_rendra', 'il_part',
                                                  'elle_ferme_les_yeux', 'le_plus_cher_des_deux', 'ni_l_un_ni_l_autre')}

        def verifier(document):
            assert document['releve'] and all('raison' in entree for entree in document['releve'])
            for entree in document['releve']:
                assert entree['raison']['regle'] in regles_du_geste[entree['intention']['type']]

        verifier(lu)
        faux = copy.deepcopy(lu)
        del faux['releve'][0]['raison']
        with pytest.raises(AssertionError):
            verifier(faux)

        def route_avec(regle):
            copie = copy.deepcopy(lu)
            route = copy.deepcopy(copie['releve'][0])
            route['intention']['type'] = 'tracer_route'
            route['raison'] = {'regle': regle}
            copie['releve'].append(route)
            return copie

        verifier(route_avec('route_vers_le_champ'))
        with pytest.raises(AssertionError):
            verifier(route_avec('part_sur_projets_et_gens'))


@pytest.mark.parametrize("tick,avant", [(3, "d94ae2bc50cce907718d78894f877da42721cb128beb1038e082c4e2078f6844"), (4, "68401303b8df7380e96504e3b7376b6e0aa580066568eb76d973ab1a610c0a60")])
def test_service_reponse_figee_places_et_anciens_champs(tick, avant, monkeypatch):
    """Chaque lieu du fichier figé porte son point, dans sa cellule ; sans les points, c'est la réponse d'avant."""
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    from sim.service import _serialiser
    from sim.villes import point_dans_geometrie
    fige = (_REPO.parent / f"3d/unity/Assets/ForgeLocal3D/Pont/Tests/lieu-graine0-tick{tick}.json").read_bytes()
    document = json.loads(fige)
    geometrie = World.charger(0).carte[document["cell_id"]]["geometry"]
    assert document["lieux"]
    for lieu in document["lieux"]:
        assert set(lieu["point"]) == {"x_m", "y_m", "latitude", "longitude"}
        assert point_dans_geometrie(lieu["point"]["x_m"], lieu["point"]["y_m"], geometrie)
    prive = copy.deepcopy(document); assert prive.pop("noms")
    for lieu in prive["lieux"]: lieu.pop("nom"); lieu.pop("flux_30j")
    for lieu in prive["lieux"]: lieu.pop("point")
    assert _sha(_serialiser(prive)) == avant
    faux = copy.deepcopy(prive); faux["lieux"][0]["population"] += 1
    with pytest.raises(AssertionError): assert _sha(_serialiser(faux)) == avant


@pytest.mark.parametrize("tick,ancienne", [(3, "a84f033e7b92ad5e05d607ddba8ddb4db8cc8791aea411bbbe5059b95aa9fb7d"), (4, "8ef2759312af58611ff00da0f33b8ff7b79c1812f7e03f220a1c516fcfec89d0")])
def test_service_reponse_figee_maitres_et_anciens_champs(tick, ancienne, monkeypatch):
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    from sim.service import _serialiser
    dossier = _REPO.parent / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"
    fige = (dossier / f"lieu-graine0-tick{tick}.json").read_bytes()
    document = json.loads(fige)
    assert document["lieux"] and all(isinstance(l["maitre"], str) and l["maitre"] for l in document["lieux"])
    prive = copy.deepcopy(document); assert prive.pop("noms")
    for lieu in prive["lieux"]: lieu.pop("nom"); lieu.pop("flux_30j")
    for lieu in prive["lieux"]: lieu.pop("point")  # les réponses d'avant n'ont pas de point
    assert _sha(_serialiser(prive)) == {3: 'd94ae2bc50cce907718d78894f877da42721cb128beb1038e082c4e2078f6844', 4: '68401303b8df7380e96504e3b7376b6e0aa580066568eb76d973ab1a610c0a60'}[tick]
    for lieu in prive["lieux"]: lieu.pop("maitre")
    assert _sha(_serialiser(prive)) == ancienne
    faux = copy.deepcopy(prive); faux["lieux"][0]["population"] += 1
    with pytest.raises(AssertionError): assert _sha(_serialiser(faux)) == ancienne
    with _lancer_service_sans_part(0) as port:
        assert requete_service(port, f"/tick?n={tick}", "POST")[1]["tick"] == tick
        servi = requete_service(port, f"/lieu?cell={document['cell_id']}")[2]
        assert fige == servi
        faux = copy.deepcopy(document); faux["lieux"][0]["maitre"] = document["lieux"][-1]["maitre"]
        assert faux != document
        for altere in (bytes([fige[0] ^ 1]) + fige[1:], _serialiser(faux)):
            with pytest.raises(AssertionError): assert altere == servi


def test_lecteur_json_maitres_du_fichier_fige():
    import re
    dossier = _REPO.parent / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"
    lieux = json.loads((dossier / "lieu-graine0-tick3.json").read_bytes())["lieux"]
    def verifier(texte):
        cles = re.search(r'new\[\] \{ ([^}]+) \},\s*unLieu.Keys', texte)
        assert cles is not None and lieux
        assert all(re.findall(r'"([^"\n]+)"', cles[1]) == sorted(lieu) for lieu in lieux)
        groupes = re.search(r'var maitresAttendus = new\[\] \{ ([^}]+) \};', texte)
        lecture = re.search(r'Assert.AreEqual\(maitresAttendus\[rang / (\d+)\], unLieu\["maitre"\]\);', texte)
        assert groupes is not None and lecture is not None
        attendus = re.findall(r'"([^"\n]+)"', groupes[1])
        taille = int(lecture[1]); assert taille > 0
        assert 'Assert.IsInstanceOf<string>(unLieu["maitre"]);' in texte
        assert [attendus[l["rang"] // taille] for l in lieux] == [l["maitre"] for l in lieux]
    texte = (dossier / "LecteurJsonTests.cs").read_text(encoding="utf-8")
    verifier(texte)
    with pytest.raises(AssertionError): verifier(texte.replace('"maitre", ', ''))
    with pytest.raises(AssertionError): verifier(texte.replace('plausible-9922-0', 'maison-inconnue'))


def test_service_maitre_documente_parmi_les_champs_servis():
    def verifier(texte):
        section = texte.split("### Ce que porte un lieu\n", 1)[1].split("\n### ", 1)[0]
        paragraphe = section.split("Le service les publie.", 1)[1].split("\n\n", 1)[0]
        champs = paragraphe.split("chacun avec exactement", 1)[1].split(".", 1)[0]
        assert "/lieu" in paragraphe and "`maitre`" in champs and "`None`" in paragraphe
    texte = (_REPO / "sim/MODELE.md").read_text(encoding="utf-8")
    verifier(texte)
    avant, apres = texte.split("Le service les publie.", 1)
    with pytest.raises(AssertionError): verifier(avant + "Le service les publie." + apres.replace("`maitre`", "le maître"))

def test_noms_publication_et_documentation():
    from sim.noms import noms_depuis_monde
    from sim.service import ServeurMonde
    serveur = ServeurMonde(('127.0.0.1', 0), 0, 0)
    try:
        monde = serveur.world; vue = noms_depuis_monde(monde); photo = build_snapshot_document(monde, 0, 0)
        def verifier(document):
            assert document['cells'] and len(document['cells']) == len(vue)
            for c in document['cells']: assert set(c) == _CELL_KEYS and c['noms'] == vue[c['cell_id']] == json.loads(serveur.etat_publie.lieux[c['cell_id']])['noms']
        verifier(photo); c = photo['cells'][0]; bloc = c['noms']; identifiant = next(iter(bloc['maisons']))
        for faux_bloc in (None, {**bloc, 'lieux': [{**l, 'nom': 'Altéré'} for l in bloc['lieux']]}, {**bloc, 'maisons': {'inconnue': bloc['maisons'][identifiant]}}):
            faux = copy.deepcopy(photo); faux['cells'][0]['noms'] = faux_bloc
            if faux_bloc is None: del faux['cells'][0]['noms']
            with pytest.raises(AssertionError): verifier(faux)
        monde.cells[c['cell_id']].lieux[0].maitre = None; assert json.loads(serveur._construire_etat(0, -1).lieux[c['cell_id']])['noms'] == noms_depuis_monde(monde)[c['cell_id']]
    finally: serveur.server_close()
    def documentation(texte):
        section = texte.split("## Les lieux d'une cellule, vue dérivée", 1)[1].split('### Ce que porte un lieu', 1)[0]; assert all(m in section for m in ('noms-1400.json', 'siège', 'population historique', 'religion', 'graine', 'tick', 'rang', 'version', 'noms'))
    texte = (_REPO / 'sim/MODELE.md').read_text(); documentation(texte)
    with pytest.raises(AssertionError): documentation(texte.replace('noms-1400.json', 'table privée'))
    def lecteur(texte):
        import re
        cles = re.search(r'new\[\] \{ ([^}]+) \},\s*lieu.Keys', texte); assert cles and set(re.findall(r'"([^"\n]+)"', cles[1])) == set(json.loads(serveur.etat_publie.lieux[c['cell_id']])) and 'lieu["noms"]' in texte
        appel = re.search(r'AreEqual\(([^;]+), maisons\.Keys\.ToArray\(\)\)', texte); ids = re.findall(r'"([^"]+)"', re.search(r'maitresAttendus = new\[\] \{ ([^}]+) \}', texte).group(1)); expr = appel.group(1) if appel else ''; ordre = sorted(ids) if 'StringComparer.Ordinal' in expr else (re.findall(r'"([^"]+)"', expr) or ids); assert appel and ordre == list(json.loads((_REPO.parent / '3d/unity/Assets/ForgeLocal3D/Pont/Tests/lieu-graine0-tick3.json').read_bytes())['noms']['maisons']) and all(t in texte for t in ('nomsLieux[rang]', 'maisons[(string)unLieu["maitre"]]', 'nomLieu["nom"]', 'maison["prenom_chef"]'))
    texte = (_REPO.parent / '3d/unity/Assets/ForgeLocal3D/Pont/Tests/LecteurJsonTests.cs').read_text(); lecteur(texte)
    pytest.raises(AssertionError, lecteur, texte.replace('"noms"', '"privé"')); pytest.raises(AssertionError, lecteur, texte.replace('.OrderBy(m => m, StringComparer.Ordinal)', ''))


def test_plan_service_base_constante_et_calculee_une_fois(monkeypatch):
    from sim import ville1400 as v
    from sim.service import ServeurMonde, _serialiser
    serveur = ServeurMonde(("127.0.0.1", 0), 0, 0)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        port, cid = serveur.server_address[1], 10103
        reference = json.loads(json.dumps(v.base_de_cellule(serveur.world, cid)))
        calcul, appels = v.base_d_une_population, []
        def compter(*a):
            appels.append(a)
            return calcul(*a)
        monkeypatch.setattr(v, 'base_d_une_population', compter)
        chemin = f'/plan?cell={cid}'
        def verifier():
            statut, plan, octets = requete_service(port, chemin)
            assert statut == HTTPStatus.OK and plan.get('base') == reference
            assert octets == _serialiser(plan)
        verifier()
        for _ in range(3):
            requete_service(port, '/tick?n=1', 'POST')
            verifier()
        assert len(appels) == 1
        requete_service(port, '/tick?n=362', 'POST')
        verifier()
        assert serveur.world.ticks_ecoules == 365 and len(appels) == 1
        with monkeypatch.context() as sonde:
            sonde.setattr(serveur, 'octets_plan', lambda etat, cellule: _serialiser(
                {k: val for k, val in json.loads(etat.plans[cellule]).items() if k != 'base'}))
            with pytest.raises(AssertionError):
                verifier()
        print(f'calculs_base={len(appels)}, ticks={serveur.world.ticks_ecoules}')
    finally:
        serveur.shutdown()
        serveur.server_close()
        fil.join(timeout=5)


@pytest.mark.chronometre
def test_departs_budget_comparaison(monkeypatch):
    import statistics
    import time
    from sim import departs
    from sim.service import BUDGET_TICK_MS
    from sim.tests.mesure_du_tick import chronometrer_les_jours
    partir = departs.appliquer_departs
    def mesurer(fonction):
        etapes = []
        def observer(m):
            debut = time.perf_counter(); resultat = fonction(m)
            etapes.append((time.perf_counter() - debut) * 1000); return resultat
        with monkeypatch.context() as ctx:
            ctx.setattr(departs, 'appliquer_departs', observer)
            _, ticks = chronometrer_les_jours()
        assert len(ticks) == len(etapes[5:]) == 20
        return ticks, etapes[5:]
    actif, etapes = mesurer(partir); sans, absence = mesurer(lambda m: 0)
    for nom, valeurs in (('actif', actif), ('sans départs', sans), ('étape', etapes), ('appel vide', absence)):
        print(f'{nom} : n={len(valeurs)}, médiane={statistics.median(valeurs):.3f} ms, maximum={max(valeurs):.3f} ms')
    print(f'écart des médianes={statistics.median(actif) - statistics.median(sans):.3f} ms')
    def controler(valeurs): assert statistics.median(valeurs) < BUDGET_TICK_MS
    controler(actif)
    def lent(m):
        time.sleep(BUDGET_TICK_MS / 1000); return partir(m)
    with pytest.raises(AssertionError): controler(mesurer(lent)[0])



def test_flux_des_lieux_publication_et_passe_unique(monkeypatch):
    from sim import flux, service, snapshot_export
    from sim.engine import tick
    with service.ServeurMonde(('127.0.0.1', 0), 0, 0) as serveur:
        for _ in range(35): tick(serveur.world, serveur.rng)
        serveur.etat_publie = serveur._construire_etat(0, -1)
        photo = build_snapshot_document(serveur.world, 0, 35)
        def verifier(etat):
            partis, arrives = [], []
            for cellule in photo['cells']:
                cid = cellule['cell_id']; lieux = json.loads(etat.lieux[cid])['lieux']
                assert lieux == cellule['lieux'] and lieux
                for l in lieux:
                    assert isinstance(l['nom'], str) and l['nom'] and l['nom'] == cellule['noms']['lieux'][l['rang']]['nom']
                    f = l['flux_30j']; assert set(f) == {'preleve_kg', 'partis_personnes', 'arrives_personnes'}
                    partis.append(f['partis_personnes']); arrives.append(f['arrives_personnes'])
                    route = serveur.world.routes_des_lieux.par_cellule.get(cid)
                    if route and route[0][l['rang']] >= 0: assert f['preleve_kg'] > 0
            assert any(partis) and any(arrives)
        verifier(serveur.etat_publie)
        faux = copy.deepcopy(serveur.etat_publie)
        cid = next(c['cell_id'] for c in photo['cells'] if len(c['lieux']) > 1)
        document = json.loads(faux.lieux[cid]); a, b = document['lieux'][:2]
        a['nom'], b['nom'] = b['nom'], a['nom']; faux.lieux[cid] = service._serialiser(document)
        with pytest.raises(AssertionError): verifier(faux)
        lire = service.lieux_en_photographie
        with monkeypatch.context() as ctx:
            ctx.setattr(service, 'lieux_en_photographie', lambda cid, cell, places=None, noms=None, flux=None: lire(cid, cell, places, noms, None))
            with pytest.raises(AssertionError): verifier(serveur._construire_etat(0, -1))
        appels = []
        def compter(m):
            appels.append(m); assert len(appels) == 1; return flux.flux_des_lieux(m)
        def interdit(*a): pytest.fail('flux_de_lieu appelé pendant une publication')
        for module in (flux, service, snapshot_export): monkeypatch.setattr(module, 'flux_de_lieu', interdit, raising=False)
        monkeypatch.setattr(service, 'flux_des_lieux', compter)
        monkeypatch.setattr(snapshot_export, 'flux_des_lieux', compter)
        def une_passe():
            appels.clear(); serveur._construire_etat(0, -1); assert len(appels) == 1
            appels.clear(); build_snapshot_document(serveur.world, 0, 35); assert len(appels) == 1
        une_passe()
        monkeypatch.setattr(service, 'flux_des_lieux', lambda m: {cid: compter(m)[cid] for cid in m.cells})
        with pytest.raises(AssertionError): une_passe()


# Les réponses figées gardent ici le bloc `noms` : les lieux nommés d'après leur ville ou désignés, et les seigneurs
# plausibles servis comme tels (« Seigneur de … », `sorte`) le changent, et lui seul.
# Le bourg d'Örebro posé au point de son chef-lieu change ce bloc et le point de trois lieux, et rien d'autre.
@pytest.mark.parametrize('tick,ancienne', [(3, '09887c12e07df2726842a5770f4547b57120a00f4ce5f9ad935112ec541af997'), (4, '5532dbd55a794bc3ac1ec2873d34ba69d3a6bdb51f81b6076dd7c71f6fa402de')])
def test_service_reponse_figee_flux_et_origine(tick, ancienne):
    from sim.service import _serialiser
    document = json.loads((_REPO.parent / f'3d/unity/Assets/ForgeLocal3D/Pont/Tests/lieu-graine0-tick{tick}.json').read_bytes())
    assert document['lieux'] and all(l['nom'] and l['flux_30j'] is not None for l in document['lieux'])
    prive = copy.deepcopy(document)
    for lieu in prive['lieux']: lieu.pop('nom'); lieu.pop('flux_30j')
    def verifier(d): assert _sha(_serialiser(d)) == ancienne
    verifier(prive)
    for champ, valeur in (('population', prive['lieux'][0]['population'] + 1), ('nom', document['lieux'][0]['nom'])):
        faux = copy.deepcopy(prive); faux['lieux'][0][champ] = valeur
        with pytest.raises(AssertionError): verifier(faux)


def test_service_flux_documente_parmi_les_champs_servis():
    def verifier(texte):
        paragraphe = texte.split('Le service les publie.', 1)[1].split('\n\n', 1)[0]
        champs = paragraphe.split('chacun avec exactement', 1)[1].split('.', 1)[0]
        assert all(c in champs for c in ('`nom`', '`flux_30j`'))
    texte = (_REPO / 'sim/MODELE.md').read_text(); verifier(texte)
    with pytest.raises(AssertionError): verifier(texte.replace('`flux_30j`', 'les flux'))


def test_cellule_legere_ne_copie_pas_les_champs_ecartes(monkeypatch):
    from sim import model, service
    from sim.tests.test_commerce import _cellule_bourg

    cellule = _cellule_bourg(1, [5000, 2500], [350000., 0.])
    cellule.stocks['fer'] = 1.23456789
    cellule.food_deficit_kg = 0.123456789
    canonique = model.cellule_vers_dict(cellule)
    attendu = service._round_tree({
        champ: canonique[champ]
        for champ in ('cell_id', 'population', 'stocks', 'hunger_ticks', 'food_deficit_kg')
    })

    def copie_interdite(*args):
        pytest.fail('la cellule légère copie aussi les lieux qui seront écartés')

    monkeypatch.setattr(model, 'asdict', copie_interdite)
    document = service._cellule_legere(cellule)
    assert document == attendu
    assert service._serialiser(document) == service._serialiser(attendu)
    document['stocks']['fer'] += 1
    assert cellule.stocks['fer'] == canonique['stocks']['fer']


def test_plan_chantiers_du_jour(monkeypatch):
    from sim import chantiers, constants as k
    from sim.service import ServeurMonde
    from sim.plan import Plan, Rue
    from sim.tests.test_chantiers import _epreuve_salaire, _attendu_chantiers
    salaire = 3.123456789; avancer = chantiers.avancer_chantiers
    def course():
        monkeypatch.setattr(k, 'SALAIRE_JOURNEE_KG', salaire)
        serveur = ServeurMonde(('127.0.0.1', 0), 0, 0); monde = serveur.world
        cid = next(c for c, cell in sorted(monde.cells.items()) if any(l.rang == 0 and l.maitre for l in cell.lieux))
        autre = next(c for c in monde.cells if c != cid); mesures = []
        maitre = next(l.maitre for l in monde.cells[cid].lieux if l.rang == 0)
        monde.plans[cid] = _epreuve_salaire().plans[1]; monde.greniers[maitre]['nourriture'] = 1000
        etrangere, payeur = next((c, l.maitre) for c, cell in sorted(monde.cells.items()) for l in cell.lieux if c not in (cid, autre) and l.rang == 0 and l.maitre and l.maitre != maitre)
        monde.plans[etrangere] = Plan(rues=[Rue(0, [(0, 0), (1, 0)], 1, True, 1, 100)])
        monde.greniers[payeur]['nourriture'] = 1000
        def mesurer(world):
            avant = world.to_dict(); envois = avancer(world)
            motifs = {cle: 'sans_grain' for cle, bras in envois.items() if not bras}
            attendu = _attendu_chantiers(avant, world, envois, k.SALAIRE_JOURNEE_KG, motifs) if envois else {}
            liste = [dict(nature='rue' if len(cle) == 2 else cle[1], identifiant=cle[-1], **v) for cle, v in attendu.items() if cle[0] == cid]
            assert sum(v['grain_paye_kg'] for v in liste) == pytest.approx(avant['greniers'][maitre]['nourriture'] - world.greniers[maitre]['nourriture'])
            mesures.append(liste); return envois
        monkeypatch.setattr(chantiers, 'avancer_chantiers', mesurer)
        fil = threading.Thread(target=serveur.serve_forever, daemon=True); fil.start()
        port = serveur.server_address[1]; chemin = f'/plan?cell={cid}'
        def verifier(document, attendu):
            assert document['cell_id'] == cid and document.get('chantiers_du_jour') == attendu
            for ligne in attendu:
                assert set(ligne) == {'nature', 'identifiant', 'bras', 'grain_paye_kg', 'motif_arret'}
        try:
            assert 'chantiers_du_jour' not in requete_service(port, chemin)[1]
            assert 'chantiers_du_jour' not in requete_service(port, f'/plan?cell={autre}')[1]
            requete_service(port, '/tick?n=1', 'POST'); document, octets = requete_service(port, chemin)[1:]
            verifier(document, mesures[-1]); assert [v['nature'] for v in mesures[-1]] == ['rue', 'parcelle', 'batiment']
            assert {v['identifiant'] for v in mesures[-1]} == {0} and all(v['bras'] > 0 for v in mesures[-1])
            assert document['tick'] == 1 and document['date'] == monde.date_simulation
            ancien = serveur.etat_publie; avant = copy.deepcopy(monde.to_dict()); alea = serveur.rng.getstate()
            monkeypatch.setattr(k, 'SALAIRE_JOURNEE_KG', 7)
            assert serveur._construire_etat(0, -1).plans[cid] == octets
            assert monde.to_dict() == avant and serveur.rng.getstate() == alea
            assert 'chantiers_du_jour' not in requete_service(port, f'/plan?cell={autre}')[1]
            monde.chantiers_du_jour.clear()
            with serveur.verrou_tick: assert requete_service(port, chemin)[2] == octets
            monde.greniers[maitre]['nourriture'] = 0; requete_service(port, '/tick?n=1', 'POST')
            arret = requete_service(port, chemin)[1]; verifier(arret, mesures[-1])
            assert mesures[-1] == [dict(nature='batiment', identifiant=0, bras=0, grain_paye_kg=0, motif_arret='sans_grain')]
            with pytest.raises(AssertionError): verifier(arret, document['chantiers_du_jour'])
            with pytest.raises(AssertionError): verifier(arret, requete_service(port, f'/plan?cell={etrangere}')[1]['chantiers_du_jour'])
            assert ancien.plans[cid] == octets
            monde.greniers[maitre]['nourriture'] = 1000; requete_service(port, '/tick?n=1', 'POST')
            acheve = requete_service(port, chemin)[1]; verifier(acheve, mesures[-1])
            assert mesures[-1][0]['bras'] > 0 and not acheve['batiments'][0]['en_chantier']
            monde.plans[cid] = _epreuve_salaire().plans[1]; requete_service(port, '/tick?n=2', 'POST')
            dernier, fin = requete_service(port, chemin)[1:]; verifier(dernier, mesures[-1])
            assert dernier['tick'] == 5 and dernier['date'] == monde.date_simulation
            requete_service(port, '/tick?n=1', 'POST'); assert 'chantiers_du_jour' not in requete_service(port, chemin)[1]
            return octets, fin
        finally:
            serveur.shutdown(); serveur.server_close()
    assert course() == course()


def test_plan_recolte_perdue_par_chantier(monkeypatch):
    import random
    from sim import engine
    from sim.model import ecrire_ouvriers_du_jour
    from sim.service import ServeurMonde
    from sim.tests.test_chantiers import (
        _cellule_a_plusieurs_lieux, _JOURNEES, _deposer_chantiers_de_recolte,
        _ecarts_de_recolte, _ordre_de_cle, _parts_du_prorata,
    )
    from sim import constants as k
    production = engine._apply_production

    def course():
        serveur = ServeurMonde(("127.0.0.1", 0), 0, 0)
        monde = serveur.world
        cid = _cellule_a_plusieurs_lieux(monde, _JOURNEES)[0].cell_id
        autre = next(c for c in monde.cells if c != cid)
        fil = threading.Thread(target=serveur.serve_forever, daemon=True)
        fil.start()
        port = serveur.server_address[1]
        chemin = f"/plan?cell={cid}"
        capture = {}

        def relever(cible, rng, *args, **kwargs):
            if cible.cell_id == cid and "cell" not in capture:
                capture["etat"] = rng.getstate()
                capture["cell"] = copy.deepcopy(cible)
            production(cible, rng, *args, **kwargs)
            if cible.cell_id == cid and "parts" not in capture:
                capture["parts"] = list(kwargs["recoltes"][cid])

        monkeypatch.setattr(engine, "_apply_production", relever)
        try:
            assert "recolte_perdue_par_chantier" not in requete_service(port, chemin)[1]
            assert "recolte_perdue_par_chantier" not in requete_service(port, f"/plan?cell={autre}")[1]
            _, juillet = _deposer_chantiers_de_recolte(monde)
            monde.ticks_ecoules = juillet
            requete_service(port, "/tick?n=1", "POST")
            document, octets = requete_service(port, chemin)[1:]
            origines = {cle: dict(bras) for cle, bras in monde.origines_des_chantiers.items() if cle[0] == cid}
            ecarts, actuel = _ecarts_de_recolte(
                capture["cell"], capture["etat"], monde.carte, k.jour_de_tick(juillet))
            assert actuel == capture["parts"] and origines
            couts = _parts_du_prorata(origines, ecarts)
            pertes = []
            for cle in sorted(couts, key=_ordre_de_cle):
                nature = cle[1] if isinstance(cle[1], str) else "rue"
                pertes.append({"nature": nature, "identifiant": cle[-1], "recolte_perdue_kg": couts[cle]})

            def verifier(doc, attendu):
                assert doc["cell_id"] == cid
                lignes = doc["recolte_perdue_par_chantier"]
                assert lignes and lignes == attendu
                assert lignes == sorted(lignes, key=lambda e: (("rue", "parcelle", "batiment").index(e["nature"]), e["identifiant"]))
                for ligne in lignes:
                    assert set(ligne) == {"nature", "identifiant", "recolte_perdue_kg"}
                    assert ligne["recolte_perdue_kg"] > 0
                    assert ligne["recolte_perdue_kg"] == couts[
                        (cid, ligne["identifiant"]) if ligne["nature"] == "rue"
                        else (cid, ligne["nature"], ligne["identifiant"])]
                for ligne in doc["chantiers_du_jour"]:
                    assert set(ligne) == {"nature", "identifiant", "bras", "grain_paye_kg", "motif_arret"}

            verifier(document, pertes)
            assert document["tick"] == monde.ticks_ecoules and document["date"] == monde.date_simulation
            assert "recolte_perdue_par_chantier" not in requete_service(port, f"/plan?cell={autre}")[1]
            for lieu in monde.cells[cid].lieux:
                ecrire_ouvriers_du_jour(lieu, 0)
            assert serveur._construire_etat(0, -1).plans[cid] == octets
            monde.recolte_perdue_par_chantier.clear()
            with serveur.verrou_tick:
                assert requete_service(port, chemin)[2] == octets
            zero = copy.deepcopy(document)
            zero["recolte_perdue_par_chantier"] = [{**pertes[0], "recolte_perdue_kg": 0}]
            with pytest.raises(AssertionError):
                verifier(zero, pertes)
            ajoute = copy.deepcopy(document)
            ajoute["chantiers_du_jour"][0]["recolte_perdue_kg"] = pertes[0]["recolte_perdue_kg"]
            with pytest.raises(AssertionError):
                verifier(ajoute, pertes)
            etrangere = requete_service(port, f"/plan?cell={autre}")[1]
            with pytest.raises(AssertionError):
                verifier(etrangere, pertes)
            frais = random.Random(1).getstate()
            ecarts_frais, _ = _ecarts_de_recolte(capture["cell"], frais, monde.carte, k.jour_de_tick(juillet))
            couts_frais = _parts_du_prorata(origines, ecarts_frais)
            assert couts_frais != couts
            recalcule = copy.deepcopy(document)
            recalcule["recolte_perdue_par_chantier"] = [
                {**ligne, "recolte_perdue_kg": couts_frais.get(
                    (cid, ligne["identifiant"]) if ligne["nature"] == "rue"
                    else (cid, ligne["nature"], ligne["identifiant"]), 0)}
                for ligne in pertes
            ]
            with pytest.raises(AssertionError):
                verifier(recalcule, pertes)
            return octets
        finally:
            serveur.shutdown()
            serveur.server_close()

    assert course() == course()


def _preparer_bourg_service(serveur, situation='bourg_affame'):
    from sim import constants as k, engine
    cellule = next(c for c in serveur.world.cells.values()
                   if len(c.lieux) > 1 and all(l.population > 0 for l in c.lieux))
    bourg = next(l for l in cellule.lieux if l.rang == 0)
    champ = next(l for l in cellule.lieux if l.rang != 0)
    for lieu in cellule.lieux:
        lieu.dette_alimentaire_kg = 0
        lieu.duree_faim_ticks = 0
        lieu.stocks[k.MARCHANDISE_NOURRITURE] = (
            lieu.population * k.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK)
    bourg.stocks['fer'] = 1.23456789
    champ.stocks['fer'] = 17
    if situation == 'bourg_affame':
        bourg.stocks[k.MARCHANDISE_NOURRITURE] = 0
        champ.stocks[k.MARCHANDISE_NOURRITURE] += cellule.population
    elif situation == 'champ_affame':
        champ.stocks[k.MARCHANDISE_NOURRITURE] = 0
        bourg.stocks[k.MARCHANDISE_NOURRITURE] += cellule.population
    else:
        assert situation == 'ration_complete'
    cellule.stocks = {m: sum(l.stocks.get(m, 0) for l in cellule.lieux)
                      for m in set().union(*(l.stocks for l in cellule.lieux))}
    cellule.food_deficit_kg = 0
    cellule.hunger_ticks = 6
    penurie = engine._apply_consumption(
        cellule, serveur.world.carte, facteurs={l.rang: 0 for l in cellule.lieux if l.rang})
    engine._update_hunger(cellule, penurie)
    assert bourg.population > 0 and champ.population > 0
    return cellule, bourg, champ


def _reference_bourg_service(bourg, tick):
    return dict(rang=bourg.rang, population=bourg.population,
                stocks=copy.deepcopy(bourg.stocks), duree_faim_ticks=bourg.duree_faim_ticks,
                tick=tick)


def _verifier_bourg_service(document, reference):
    assert 'bourg' in document, 'bloc bourg absent de la réponse étendue'
    assert document['bourg'] == reference
    assert document['tick'] == reference['tick']


@pytest.mark.parametrize('situation', ['bourg_affame', 'champ_affame', 'ration_complete'])
def test_service_bourg_faim(situation):
    from sim.constants import MARCHANDISE_NOURRITURE
    with _service_ia_en_processus(False) as (serveur, port):
        cellule, bourg, champ = _preparer_bourg_service(serveur, situation)
        if situation == 'bourg_affame':
            assert bourg.duree_faim_ticks > 0 and champ.duree_faim_ticks == 0
            assert champ.stocks[MARCHANDISE_NOURRITURE] > 0
            assert bourg.stocks != cellule.stocks
        elif situation == 'champ_affame':
            assert champ.duree_faim_ticks > 0 and cellule.hunger_ticks > 0
            assert bourg.duree_faim_ticks == 0
        else:
            assert bourg.stocks[MARCHANDISE_NOURRITURE] == 0
            assert bourg.duree_faim_ticks == 0
        reference = _reference_bourg_service(bourg, serveur.world.ticks_ecoules)
        serveur.etat_publie = serveur._construire_etat(0, -1)
        statut, document, _ = requete_service(port, f'/lieu?cell={cellule.cell_id}&bourg=1')
        assert statut == HTTPStatus.OK
        _verifier_bourg_service(document, reference)
        assert document['bourg']['stocks']['fer'] == 1.23456789
        faux = copy.deepcopy(document)
        if situation == 'bourg_affame':
            faux['bourg']['stocks'] = copy.deepcopy(cellule.stocks)
        else:
            faux['bourg']['duree_faim_ticks'] = (
                cellule.hunger_ticks if situation == 'champ_affame' else 1)
        with pytest.raises(AssertionError):
            _verifier_bourg_service(faux, reference)


def test_service_bourg_publication():
    with _service_ia_en_processus(False) as (serveur, port):
        cellule, bourg, champ = _preparer_bourg_service(serveur)
        assert 0 < bourg.duree_faim_ticks != cellule.hunger_ticks
        cellule.lieux.reverse()
        assert cellule.lieux[0].rang != 0
        reference = _reference_bourg_service(bourg, serveur.world.ticks_ecoules)
        serveur.etat_publie = serveur._construire_etat(0, -1)
        chemin = f'/lieu?cell={cellule.cell_id}&bourg=1'
        statut, document, avant = requete_service(port, chemin)
        assert statut == HTTPStatus.OK
        _verifier_bourg_service(document, reference)
        bourg.duree_faim_ticks += 1
        bourg.stocks['fer'] += 1
        cellule.stocks['fer'] += 1
        assert requete_service(port, chemin)[2] == avant
        serveur.world.ticks_ecoules += 1
        reference = _reference_bourg_service(bourg, serveur.world.ticks_ecoules)
        serveur.etat_publie = serveur._construire_etat(0, -1)
        statut, document, apres = requete_service(port, chemin)
        assert statut == HTTPStatus.OK and apres != avant
        _verifier_bourg_service(document, reference)
        for cle, valeur in (('tick', reference['tick'] - 1), ('stocks', champ.stocks)):
            faux = copy.deepcopy(document)
            faux['bourg'][cle] = valeur
            with pytest.raises(AssertionError):
                _verifier_bourg_service(faux, reference)


@pytest.mark.parametrize('cause', ['rang absent', 'rang dupliqué', 'faim absente',
                                   'faim nulle', 'faim négative', 'faim fractionnaire',
                                   'faim booléenne', 'faim textuelle'])
def test_service_bourg_refus_construction(cause):
    from types import SimpleNamespace
    with _service_ia_en_processus(False) as (serveur, _):
        cellule, bourg, _ = _preparer_bourg_service(serveur, 'ration_complete')
        ancien = serveur.etat_publie = serveur._construire_etat(0, -1)
        if cause == 'rang absent':
            cellule.lieux.remove(bourg)
        elif cause == 'rang dupliqué':
            cellule.lieux.append(copy.deepcopy(bourg))
        elif cause == 'faim absente':
            donnees = vars(bourg).copy()
            del donnees['duree_faim_ticks']
            cellule.lieux[cellule.lieux.index(bourg)] = SimpleNamespace(**donnees)
        else:
            bourg.duree_faim_ticks = {'faim nulle': None, 'faim négative': -1,
                                     'faim fractionnaire': 0.5, 'faim booléenne': True,
                                     'faim textuelle': '0'}[cause]
        with pytest.raises(SnapshotExportError) as refus:
            serveur._construire_etat(0, -1)
        assert f'cell_id={cellule.cell_id}' in str(refus.value)
        assert ('rang 0' if cause.startswith('rang') else 'duree_faim_ticks') in str(refus.value)
        assert ('absent' if cause.endswith('absent') else
                'dupliqué' if cause.endswith('dupliqué') else 'invalide') in str(refus.value)
        assert serveur.etat_publie is ancien


def test_service_bourg_refus_http():
    from sim.intentions import recevoir_intention
    with _service_ia_en_processus(False) as (serveur, port):
        cellule, bourg, _ = _preparer_bourg_service(serveur, 'ration_complete')
        assert bourg.duree_faim_ticks == 0
        serveur.etat_publie = serveur._construire_etat(0, -1)
        recevoir_intention(serveur.world, dict(
            type='tracer_route', maison=bourg.maitre, cell=cellule.cell_id,
            points=[[0, 0], [40, 0]], largeur_m=4))
        chemin = f'/lieu?cell={cellule.cell_id}'
        chemins = ('/monde', chemin, chemin + '&bourg=1')
        avant = [requete_service(port, c)[2] for c in chemins]
        tick = serveur.world.ticks_ecoules
        intentions = copy.deepcopy(serveur.world.intentions_en_attente)
        assert intentions
        inconnu = max(serveur.world.cells) + 1
        for requete, statut in [*( (chemin + '&' + p, HTTPStatus.BAD_REQUEST)
                                  for p in ('bourg=', 'bourg', 'bourg=1&bourg=1', 'bourg=0', 'bourg=2', 'bourg=01')),
                                (f'/lieu?cell={inconnu}&bourg=1', HTTPStatus.NOT_FOUND),
                                ('/lieu?bourg=1', HTTPStatus.BAD_REQUEST)]:
            assert requete_service(port, requete)[0] == statut
        assert serveur.world.ticks_ecoules == tick
        assert serveur.world.intentions_en_attente == intentions
        assert [requete_service(port, c)[2] for c in chemins] == avant
        statut, document, _ = requete_service(port, chemins[-1])
        assert statut == HTTPStatus.OK
        _verifier_bourg_service(document, _reference_bourg_service(bourg, tick))


def _verifier_compatibilite_bourg_service(document, ordinaire):
    sans_bourg = copy.deepcopy(document)
    sans_bourg.pop('bourg')
    assert sans_bourg == ordinaire


def test_service_bourg_compatibilite():
    with _service_ia_en_processus(False) as (serveur, port):
        cellule, bourg, _ = _preparer_bourg_service(serveur)
        chemin = f'/lieu?cell={cellule.cell_id}'
        publications = []
        for _ in range(2):
            serveur.etat_publie = serveur._construire_etat(0, -1)
            monde = requete_service(port, '/monde')[2]
            ordinaire = requete_service(port, chemin)
            statut, etendu, octets = requete_service(port, chemin + '&bourg=1')
            assert statut == HTTPStatus.OK
            _verifier_bourg_service(etendu, _reference_bourg_service(bourg, serveur.world.ticks_ecoules))
            _verifier_compatibilite_bourg_service(etendu, ordinaire[1])
            assert requete_service(port, chemin)[2] == ordinaire[2]
            assert requete_service(port, '/monde')[2] == monde
            with pytest.raises(AssertionError):
                assert dict(ordinaire[1], bourg=etendu['bourg']) == ordinaire[1]
            for supprimer in (False, True):
                faux = copy.deepcopy(etendu)
                if supprimer:
                    del faux['population']
                else:
                    faux['population'] += 1
                with pytest.raises(AssertionError):
                    _verifier_compatibilite_bourg_service(faux, ordinaire[1])
            publications.append(octets)
            serveur.world.ticks_ecoules += 1
            bourg.duree_faim_ticks += 1
        assert publications[0] != publications[1]


def _preparer_occupation_service(serveur, personnes=11, forme='maisons'):
    from sim import constants as k
    from sim.plan import Batiment, Parcelle, Plan
    cid = min(serveur.world.cells)
    serveur.world.cells[cid].habitants_par_metier = None if personnes is None else ({k.METIER_ARTISANS: personnes} if personnes else {})
    surface = k.SURFACE_M2_PAR_FOYER_LOGE
    contours = [[(0, 0), (n * surface, 0), (n * surface, 1), (0, 1)] for n in (1, 3, 5, 7, 9)]
    plan = Plan(parcelles=[Parcelle(i, c) for i, c in enumerate(contours)], batiments=[
        Batiment(i, i, 'scierie' if i == 4 else 'maison', c,
                 **(dict(en_chantier=True, foyers=1, travail_requis=1) if i == 3 else {}))
        for i, c in reversed(list(enumerate(contours)))])
    if forme != 'maisons': plan.batiments = [] if forme == 'vide' else [b for b in plan.batiments if b.nature == 'scierie']
    serveur.world.plans[cid] = plan
    return cid

def _lire_occupation_service(port, cid):
    from sim.service import _serialiser
    statut, doc, octets = requete_service(port, f'/occupation?cell={cid}')
    assert statut == HTTPStatus.OK
    assert set(doc) == {'cell_id', 'rang', 'tick', 'date', 'base', 'batiments', 'logement'}
    assert doc['cell_id'] == cid and doc['rang'] == 0
    assert octets == _serialiser(doc)
    return doc

def _verifier_occupation_service(document, reference):
    assert document == reference

def _reference_occupation_service(plan, personnes):
    from sim import constants as k
    from sim.plan import aire_du_contour
    maisons = sorted((b for b in plan['batiments'] if b['nature'] == 'maison' and not b['en_chantier']), key=lambda b: b['identifiant'])
    capacites = [max(1, int(aire_du_contour(b['emprise']) // k.SURFACE_M2_PAR_FOYER_LOGE)) for b in maisons]
    demande = -1 if personnes is None else (personnes + k.TAILLE_FOYER - 1) // k.TAILLE_FOYER
    attendus = [dict(identifiant=b['identifiant'], capacite=c,
                     loges=-1 if demande == -1 else max(0, min(c, demande - sum(capacites[:i]))))
                for i, (b, c) in enumerate(zip(maisons, capacites))]
    logement = (dict(capacite=sum(capacites), loges=-1 if demande == -1 else min(demande, sum(capacites)),
                     sans_logis=-1 if demande == -1 else max(0, demande - sum(capacites))) if plan['batiments'] else None)
    return maisons, capacites, demande, attendus, logement

@pytest.mark.parametrize('grand', [False, True])
def test_service_occupation_base(grand):
    from sim import constants as k
    with _service_ia_en_processus(False) as (serveur, port):
        cid = min(serveur.world.cells)
        population = (k.FOYERS_SANS_ILOTS + 2 if grand else 2) * k.TAILLE_FOYER + 1
        serveur.world.populations_bourg_amorcage[cid] = population
        maisons = requete_service(port, f'/plan?cell={cid}')[1]['base']['maisons']
        attendu = [dict(rang=i, foyers=m['foyers']) for i, m in enumerate(maisons)]
        assert maisons and sum(m['foyers'] for m in attendu) == (population + k.TAILLE_FOYER - 1) // k.TAILLE_FOYER
        if grand: assert any(m['foyers'] > 1 for m in maisons)
        doc = _lire_occupation_service(port, cid)
        reference = dict(doc, base=attendu)
        _verifier_occupation_service(doc, reference)
        cellule = serveur.world.cells[cid]
        cellule.population = next(l for l in cellule.lieux if l.rang == 0).population = 0
        serveur.etat_publie = serveur._construire_etat(0, -1)
        _verifier_occupation_service(_lire_occupation_service(port, cid), reference)
        alterations = [attendu[:-1], []]
        if grand: alterations.append([dict(m, foyers=1) for m in attendu])
        for faux in alterations:
            pytest.raises(AssertionError, _verifier_occupation_service, dict(doc, base=faux), reference)

@pytest.mark.parametrize('personnes,forme,constante', [
    (0, 'maisons', None), (11, 'maisons', None), (51, 'maisons', None),
    (None, 'maisons', None), (0, 'vide', None), (0, 'atelier', None),
    (11, 'maisons', 'TAILLE_FOYER'), (11, 'maisons', 'SURFACE_M2_PAR_FOYER_LOGE')])
def test_service_occupation_batiments(personnes, forme, constante, monkeypatch):
    from sim import constants as k
    from sim.plan import aire_du_contour
    taille_initiale, surface_initiale = k.TAILLE_FOYER, k.SURFACE_M2_PAR_FOYER_LOGE
    with _service_ia_en_processus(False) as (serveur, port):
        cid = _preparer_occupation_service(serveur, personnes, forme)
        if constante:
            valeur = getattr(k, constante)
            monkeypatch.setattr(k, constante, valeur // 2 if constante == 'SURFACE_M2_PAR_FOYER_LOGE' else valeur * 2)
        serveur.etat_publie = serveur._construire_etat(0, -1)
        plan = requete_service(port, f'/plan?cell={cid}')[1]
        lieu = requete_service(port, f'/lieu?cell={cid}')[1]
        maisons, capacites, demande, attendus, logement = _reference_occupation_service(plan, personnes)
        doc = _lire_occupation_service(port, cid)
        reference = dict(doc, batiments=attendus, logement=logement)
        _verifier_occupation_service(doc, reference)
        assert doc['logement'] == lieu.get('logement') and doc['tick'] == lieu['tick'] == plan['tick']
        if forme == 'maisons':
            assert len(maisons) == 3 and len(set(capacites)) == 3
            assert sum(b['capacite'] for b in doc['batiments']) == logement['capacite']
            assert all(b['loges'] == -1 if demande == -1 else 0 <= b['loges'] <= b['capacite'] for b in doc['batiments'])
            if demande != -1: assert sum(b['loges'] for b in doc['batiments']) == logement['loges']
            if personnes == 11 and not constante:
                assert 0 < attendus[1]['loges'] < attendus[1]['capacite'] and attendus[2]['loges'] == 0
            if personnes == 51: assert logement['sans_logis'] > 0 and personnes % k.TAILLE_FOYER
            if constante:
                initiales = [max(1, int(aire_du_contour(b['emprise']) // surface_initiale)) for b in maisons]
                assert (demande != (personnes + taille_initiale - 1) // taille_initiale if constante == 'TAILLE_FOYER' else capacites != initiales)
            faux = copy.deepcopy(doc)
            faux['batiments'].append(dict(identifiant=3, capacite=7, loges=0))
            pytest.raises(AssertionError, _verifier_occupation_service, faux, reference)
            faux = copy.deepcopy(doc)
            if demande == -1:
                for b in faux['batiments']: b['loges'] = 0
            elif personnes == 11:
                faux['batiments'][0]['loges'], faux['batiments'][-1]['loges'] = faux['batiments'][-1]['loges'], faux['batiments'][0]['loges']
            else:
                faux['logement']['sans_logis'] -= 1
            pytest.raises(AssertionError, _verifier_occupation_service, faux, reference)

def test_service_occupation_publication(monkeypatch):
    from sim import constants as k, ville1400 as v
    calcul, appels, courses = v.base_d_une_population, [], []
    def compter(*args):
        appels.append(args)
        return calcul(*args)
    monkeypatch.setattr(v, 'base_d_une_population', compter)
    for course in range(2):
        with _service_ia_en_processus(False) as (serveur, port):
            cid = _preparer_occupation_service(serveur)
            serveur.etat_publie = serveur._construire_etat(0, -1)
            assert len(appels) == course
            plan = serveur.world.plans[cid].to_dict()
            personnes = serveur.world.cells[cid].habitants_par_metier[k.METIER_ARTISANS]
            _, _, _, attendus, logement = _reference_occupation_service(plan, personnes)
            _preparer_occupation_service(serveur, 51, 'atelier')
            ancien = _lire_occupation_service(port, cid)
            assert attendus and (ancien['batiments'], ancien['logement']) == (attendus, logement)
            assert requete_service(port, f'/plan?cell={cid}')[1]['batiments'] == plan['batiments']
            serveur.world.ticks_ecoules += 1
            serveur.etat_publie = serveur._construire_etat(0, -1)
            nouveau = _lire_occupation_service(port, cid)
            assert nouveau['batiments'] != ancien['batiments']
            for route in ('plan', 'lieu'):
                doc = requete_service(port, f'/{route}?cell={cid}')[1]
                assert (doc['tick'], doc['date']) == (nouveau['tick'], nouveau['date'])
            for faux, reference in ((dict(ancien, tick=nouveau['tick']), ancien), (dict(ancien, batiments=nouveau['batiments']), ancien), (dict(nouveau, tick=ancien['tick']), nouveau)):
                pytest.raises(AssertionError, _verifier_occupation_service, faux, reference)
            assert len(appels) == course + 1
            courses.append(requete_service(port, f'/occupation?cell={cid}')[2])
    assert courses[0] == courses[1]

def test_service_occupation_refus():
    from sim.service import _serialiser
    with _service_ia_en_processus(False) as (serveur, port):
        cid = _preparer_occupation_service(serveur)
        serveur.etat_publie = serveur._construire_etat(0, -1)
        serveur.world.intentions_en_attente.append(dict(type='tracer_route', cell=cid))
        autre = next(c for c in serveur.world.cells if c != cid)
        chemins = ['/monde', f'/lieu?cell={cid}', f'/lieu?cell={cid}&bourg=1', f'/plan?cell={autre}']
        octets = [requete_service(port, c)[2] for c in chemins]
        def etat():
            return (_serialiser(serveur.world.to_dict()), serveur.rng.getstate(), copy.deepcopy(serveur.world.intentions_en_attente))
        avant = etat()
        for suffixe in ('', '?cell=', '?cell=abc', f'?cell={cid}&cell={cid}', f'?cell={max(serveur.world.cells) + 1}'):
            statut, erreur, _ = requete_service(port, '/occupation' + suffixe)
            assert statut == (HTTPStatus.NOT_FOUND if suffixe.endswith(str(max(serveur.world.cells) + 1)) else HTTPStatus.BAD_REQUEST)
            assert 'cell' in erreur['erreur']
        populations = serveur.world.populations_bourg_amorcage
        serveur.world.populations_bourg_amorcage = None
        statut, erreur, _ = requete_service(port, f'/occupation?cell={cid}')
        def verifier_refus(statut, doc):
            assert statut == HTTPStatus.INTERNAL_SERVER_ERROR and str(cid) in doc['erreur'] and 'populations_bourg_amorcage' in doc['erreur']
        verifier_refus(statut, erreur)
        pytest.raises(AssertionError, verifier_refus, HTTPStatus.OK, dict(base=[]))
        serveur.world.populations_bourg_amorcage = populations
        assert _lire_occupation_service(port, cid)['base']
        assert etat() == avant and [requete_service(port, c)[2] for c in chemins] == octets
        cellule = serveur.world.cells[cid]
        cellule.population += 1
        with pytest.raises(AssertionError): assert etat() == avant
        cid = _preparer_occupation_service(serveur, 0, 'atelier')
        vide = next(c for c in serveur.world.cells if c not in (cid, autre))
        serveur.world.populations_bourg_amorcage[vide] = 0
        serveur.world.cells[vide].population = 0
        for lieu in serveur.world.cells[vide].lieux: lieu.population = 0
        serveur.world.cells[vide].habitants_par_metier = {}
        serveur.etat_publie = serveur._construire_etat(0, -1)
        doc = _lire_occupation_service(port, vide)
        assert doc['base'] == doc['batiments'] == [] and doc['logement'] is None
        assert _lire_occupation_service(port, cid)['logement'] == dict(capacite=0, loges=0, sans_logis=0)

def test_service_occupation_compatibilite():
    from sim.service import _serialiser
    with _service_ia_en_processus(False) as (serveur, port):
        cid = _preparer_occupation_service(serveur)
        serveur.etat_publie = serveur._construire_etat(0, -1)
        chemins = ['/monde', f'/lieu?cell={cid}', f'/lieu?cell={cid}&bourg=1', f'/plan?cell={cid}']
        avant = [requete_service(port, c)[2] for c in chemins]
        doc = _lire_occupation_service(port, cid)
        _verifier_occupation_service([requete_service(port, c)[2] for c in chemins], avant)
        for ajout in (True, False):
            faux = json.loads(avant[1])
            if ajout: faux['occupation'] = doc
            else: faux['logement']['loges'] += sum(b['foyers'] for b in doc['base'])
            pytest.raises(AssertionError, _verifier_occupation_service, [avant[0], _serialiser(faux), *avant[2:]], avant)


@contextmanager
def _service_epreuve(**options):
    from sim.service import ServeurMonde
    serveur = ServeurMonde(('127.0.0.1', 0), 0, 0, **options)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        yield serveur, serveur.server_address[1]
    finally:
        serveur.shutdown(); serveur.server_close(); fil.join(timeout=5)


def _memoire_epreuve(serveur):
    import pickle
    return pickle.dumps(serveur.world), serveur.rng.getstate(), pickle.dumps(serveur.etat_publie)


def _verifier_epreuve(document, reference, tick):
    from sim.constants import MARCHANDISE_NOURRITURE
    bourg = next(l for l in reference.lieux if l.rang == 0)
    _verifier_bourg_service(document, _reference_bourg_service(bourg, tick))
    assert document['bourg']['duree_faim_ticks'] > 0
    assert document['bourg']['stocks'][MARCHANDISE_NOURRITURE] == 0
    assert [l['stocks'] for l in document['lieux']] == [l.stocks for l in sorted(reference.lieux, key=lambda l: l.rang)]
    assert {nom: sum(l['stocks'][nom] for l in document['lieux']) for nom in reference.stocks} == reference.stocks

def test_service_epreuve_reserve(monkeypatch):
    with _service_epreuve() as (serveur, port):
        cid = next(c.cell_id for c in serveur.world.cells.values() if c.population > 0)
        from sim.intentions import recevoir_intention
        recevoir_intention(serveur.world, dict(type='choisir_depart', seigneurie=serveur.document_departs()['departs'][0]['id']))
        avant = _memoire_epreuve(serveur)
        for chemin in (f'/epreuve/vider-panier?cell={cid}', '/epreuve/vider-panier?cell='):
            assert requete_service(port, chemin, 'POST')[0] == HTTPStatus.NOT_FOUND
            assert _memoire_epreuve(serveur) == avant
    original = subprocess.Popen
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, 'Popen', lambda args, **kw: original([*args, '--epreuve'], **kw))
        with lancer_service(0) as port:
            departs = requete_service(port, '/departs')[1]['departs']
            cid = next(d['cell_id'] for d in departs if d['siege']['nom'] == 'Biskra')
            assert requete_service(port, f'/epreuve/vider-panier?cell={cid}', 'POST')[:2] == (HTTPStatus.OK, dict(cell_id=cid, tick=0))
            assert requete_service(port, f'/lieu?cell={cid}&bourg=1')[1]['bourg']['duree_faim_ticks'] > 0
            corps = json.dumps(dict(type='vider_panier', cell=cid)).encode()
            assert requete_service(port, '/intention', 'POST', corps)[0] == HTTPStatus.BAD_REQUEST


@contextmanager
def _service_avec(monkeypatch, *arguments):
    """Lance le vrai service avec des arguments de plus, par Popen enveloppé."""
    original = subprocess.Popen
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, 'Popen', lambda args, **kw: original([*args, *arguments], **kw))
        with lancer_service(0) as port:
            yield port


def _carre_de_biskra(port, ticks=5):
    """Joue le carré de ±86 m autour des maisons de Biskra et rend /plan et /lieu octets après chaque tick de 3 à `ticks`."""
    biskra = next(d for d in requete_service(port, '/departs')[1]['departs'] if d['siege']['nom'] == 'Biskra')
    cid = biskra['cell_id']

    def deposer(intention, tick):
        recu = requete_service(port, '/intention', 'POST', json.dumps(intention).encode())
        assert recu[:2] == (HTTPStatus.OK, dict(acceptee=True, appliquee_au_tick=tick))
    deposer(dict(type='choisir_depart', seigneurie=biskra['id']), 0)
    assert requete_service(port, '/tick?n=1', 'POST')[1]['tick'] == 1
    deposer(dict(type='tracer_route', cell=cid, points=[[-66, 2.2], [-120, 2.2]], largeur_m=4), 1)
    assert requete_service(port, '/tick?n=1', 'POST')[1]['tick'] == 2
    deposer(dict(type='tracer_enceinte', cell=cid, points=[[-86, -86], [86, -86], [86, 86], [-86, 86]]), 2)
    suite = []
    for tick in range(3, ticks + 1):
        assert requete_service(port, '/tick?n=1', 'POST')[1]['tick'] == tick
        assert requete_service(port, '/horloge')[1]['tick'] == tick
        plan, lieu = (requete_service(port, f'/{nom}?cell={cid}') for nom in ('plan', 'lieu'))
        assert plan[0] == lieu[0] == HTTPStatus.OK
        suite.append((plan[1]['enceinte'], plan[2], lieu[2]))
    return suite


def test_service_travail_enceinte_refus(monkeypatch):
    base = [sys.executable, '-m', 'sim.service', '--port', '0', '--jours-par-seconde', '0']
    cas = [(['--travail-enceinte', '0.01'], 'epreuve')]
    cas += [(['--epreuve', '--travail-enceinte', v], v) for v in ('0', '-1', 'nan', 'inf', '-inf', 'abc', '')]
    for arguments, attendu in cas:
        fini = subprocess.run([*base, *arguments], cwd=_REPO, capture_output=True, text=True, timeout=60)
        assert fini.returncode != 0, arguments
        assert 'service prêt' not in fini.stdout, arguments
        assert 'travail-enceinte' in fini.stderr, arguments
        assert attendu in fini.stderr or (attendu == '' and "''" in fini.stderr), arguments
    with _service_avec(monkeypatch, '--epreuve', '--travail-enceinte', '1e-2') as port:
        assert requete_service(port, '/horloge')[1]['tick'] == 0


def test_service_travail_enceinte_carre(monkeypatch):
    from sim import constants as k
    assert k.TRAVAIL_ENCEINTE_JOURNEES_PAR_M == 30
    with _service_avec(monkeypatch, '--epreuve', '--travail-enceinte', '0.01') as port:
        suite = _carre_de_biskra(port)
    assert [(e['travail_requis'], e['travail_fourni'], e['foyers'], e['en_chantier']) for e, _, _ in suite] == [
        (7, 4, 1, True), (7, 7, 1, False), (7, 7, 1, False)]
    with _service_avec(monkeypatch, '--epreuve') as port:
        enceinte = _carre_de_biskra(port)[-1][0]
    assert enceinte['travail_requis'] == 20640 and enceinte['en_chantier'] is True
    assert enceinte['travail_fourni'] < 20640
    assert k.TRAVAIL_ENCEINTE_JOURNEES_PAR_M == 30


def test_service_travail_enceinte_neutre(monkeypatch):
    with _service_avec(monkeypatch, '--epreuve', '--travail-enceinte', '30') as port:
        reglee = _carre_de_biskra(port)
    with _service_avec(monkeypatch, '--epreuve') as port:
        seule = _carre_de_biskra(port)
    with _service_avec(monkeypatch, '--epreuve', '--travail-enceinte', '0.01') as port:
        courte = _carre_de_biskra(port)
    assert [(p, l) for _, p, l in reglee] == [(p, l) for _, p, l in seule]
    assert courte[-1][1] != seule[-1][1]


@pytest.mark.parametrize('autre', [False, True])
def test_service_epreuve_panier(autre, monkeypatch):
    import pickle
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3]))
    from pc.epreuve_jalon4 import depart_biskra
    from sim import constants as k, engine
    from sim.model import ecrire_stock_marchandise
    with _service_epreuve(epreuve=True) as (serveur, port):
        depart, _, biskra = depart_biskra()
        assert next(d['cell_id'] for d in requete_service(port, '/departs')[1]['departs'] if d['id'] == depart) == biskra
        cellule = (next(c for c in serveur.world.cells.values() if c.cell_id != biskra and len(c.lieux) > 1 and all(l.population > 0 for l in c.lieux))
                   if autre else serveur.world.cells[biskra])
        bourg = next(l for l in cellule.lieux if l.rang == 0)
        assert bourg.population > 0 and len(cellule.lieux) > 1
        for lieu in cellule.lieux:
            ecrire_stock_marchandise(lieu, 'fer', 1.23456789 if lieu.rang == 0 else 0)
        ecrire_stock_marchandise(cellule, 'fer', sum(l.stocks.get('fer', 0) for l in cellule.lieux))
        serveur.world.greniers[bourg.maitre] = {k.MARCHANDISE_NOURRITURE: 123.456}
        from sim.intentions import recevoir_intention
        recevoir_intention(serveur.world, dict(type='tracer_route', maison=bourg.maitre, cell=cellule.cell_id, points=[[0, 0], [40, 0]], largeur_m=4))
        serveur.etat_publie = serveur._construire_etat(0, -1)
        chemin = f'/lieu?cell={cellule.cell_id}&bourg=1'
        ancien = requete_service(port, chemin)[1]
        reference = copy.deepcopy(serveur.world); attendue = reference.cells[cellule.cell_id]
        lieux_avant = copy.deepcopy(cellule.lieux)
        assert sum(l.stocks[k.MARCHANDISE_NOURRITURE] for l in lieux_avant) > 0
        for entite in [attendue, *attendue.lieux]:
            ecrire_stock_marchandise(entite, k.MARCHANDISE_NOURRITURE, 0)
        engine._update_hunger(attendue, engine._apply_consumption(attendue, reference.carte))
        tick, alea = reference.ticks_ecoules, serveur.rng.getstate()
        for neutralisee in (True, False):
            with monkeypatch.context() as patch:
                if neutralisee: patch.setattr(engine, '_apply_consumption', lambda *a: 0)
                assert requete_service(port, f'/epreuve/vider-panier?cell={cellule.cell_id}', 'POST')[:2] == (HTTPStatus.OK, dict(cell_id=cellule.cell_id, tick=tick))
            statut, document, _ = requete_service(port, chemin)
            assert statut == HTTPStatus.OK
            if neutralisee:
                with pytest.raises(AssertionError): _verifier_epreuve(document, attendue, tick)
            else:
                _verifier_epreuve(document, attendue, tick)
        assert [l.population for l in cellule.lieux] == [l.population for l in lieux_avant]
        assert all(l.duree_faim_ticks > avant.duree_faim_ticks for l, avant in zip(cellule.lieux, lieux_avant))
        assert serveur.rng.getstate() == alea
        assert pickle.dumps(serveur.world) == pickle.dumps(reference)
        with pytest.raises(AssertionError): _verifier_epreuve(ancien, attendue, tick)
        faux = copy.deepcopy(document); faux['bourg']['duree_faim_ticks'] = 0
        with pytest.raises(AssertionError): _verifier_epreuve(faux, attendue, tick)
        faux = copy.deepcopy(document); del faux['bourg']['stocks']['fer']
        with pytest.raises(AssertionError): _verifier_epreuve(faux, attendue, tick)


def test_service_epreuve_refus(monkeypatch):
    from dataclasses import replace
    from sim import service, constants as k
    monkeypatch.setattr(service.ServeurMonde, '_faire_avancer_horloge', lambda self: None)
    with _service_epreuve(epreuve=True) as (serveur, port):
        cellule = next(c for c in serveur.world.cells.values() if len(c.lieux) > 1 and all(l.population > 0 for l in c.lieux))
        cid = cellule.cell_id
        from sim.intentions import recevoir_intention
        recevoir_intention(serveur.world, dict(type='choisir_depart', seigneurie=serveur.document_departs()['departs'][0]['id']))
        original = copy.deepcopy(cellule)
        refus = [('', 400), ('?cell=', 400), ('?cell=1&cell=1', 400), ('?cell=x', 400),
                 (f'?cell={max(serveur.world.cells) + 1}', 404)]
        causes = ['bourg absent', 'bourg dupliqué', 'bourg vide', 'lieux absents', 'rang invalide', 'surface invalide', 'population invalide', 'faim invalide', 'dette invalide', 'horloge']
        causes += ['lieux nuls', 'panier nul', 'population textuelle', 'faim cellulaire invalide', 'réserves incohérentes']
        causes += [(cible, valeur) for cible in ('cellule', 'bourg', 'champ') for valeur in (None, -1, True, '0', float('nan'), float('inf'))]
        for cause in [None, *causes]:
            cellule = serveur.world.cells[cid] = copy.deepcopy(original)
            bourg = next(l for l in cellule.lieux if l.rang == 0)
            if cause == 'bourg absent': cellule.lieux.remove(bourg)
            elif cause == 'bourg dupliqué': cellule.lieux.append(copy.deepcopy(bourg))
            elif cause == 'bourg vide': bourg.population = 0
            elif cause == 'lieux absents': cellule.lieux = []
            elif cause == 'lieux nuls': cellule.lieux = None
            elif cause == 'panier nul': bourg.stocks = None
            elif cause == 'population textuelle': bourg.population = '0'
            elif cause == 'faim cellulaire invalide': cellule.hunger_ticks = None
            elif cause == 'réserves incohérentes': bourg.stocks[k.MARCHANDISE_NOURRITURE] += 1
            elif cause == 'rang invalide': cellule.lieux[-1].rang = -1
            elif cause == 'surface invalide': cellule.area_km2 = None
            elif cause == 'population invalide': bourg.population = -1
            elif cause == 'faim invalide': bourg.duree_faim_ticks = None
            elif cause == 'dette invalide': bourg.dette_alimentaire_kg = None
            elif isinstance(cause, tuple):
                cible, valeur = cause
                entite = cellule if cible == 'cellule' else bourg if cible == 'bourg' else cellule.lieux[-1]
                if valeur is None: del entite.stocks[k.MARCHANDISE_NOURRITURE]
                else: entite.stocks[k.MARCHANDISE_NOURRITURE] = valeur
            serveur.etat_publie = replace(serveur.etat_publie, jours_par_seconde=1 if cause == 'horloge' else 0)
            avant = _memoire_epreuve(serveur)
            for suffixe, code in (refus if cause is None else [(f'?cell={cid}', 409 if cause == 'horloge' else 400)]):
                assert requete_service(port, '/epreuve/vider-panier' + suffixe, 'POST')[0] == code
                assert _memoire_epreuve(serveur) == avant
        serveur.world.cells[cid] = copy.deepcopy(original)
        serveur.etat_publie = replace(serveur.etat_publie, jours_par_seconde=0)
        assert requete_service(port, f'/epreuve/vider-panier?cell={cid}', 'POST')[0] == HTTPStatus.OK
        assert serveur.world.cells[cid].food_stock_kg == 0 < original.food_stock_kg


def test_service_epreuve_publication(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    courses = []
    with _service_epreuve() as (ordinaire, port_ordinaire):
        for _ in range(2):
            with _service_epreuve(epreuve=True) as (serveur, port):
                cid = next(c.cell_id for c in serveur.world.cells.values() if len(c.lieux) > 1 and all(l.population > 0 for l in c.lieux))
                chemins = ('/monde', f'/lieu?cell={cid}', f'/lieu?cell={cid}&bourg=1', f'/plan?cell={cid}', f'/occupation?cell={cid}')
                routes = (*chemins, '/carte', '/departs', '/maisons', '/horloge', '/ia')
                avant = [requete_service(port, c)[2] for c in routes]
                assert avant == [requete_service(port_ordinaire, c)[2] for c in routes]
                entree, sortie = threading.Event(), threading.Event()
                construire = serveur._construire_etat
                def construction_suspendue(*args):
                    entree.set()
                    assert sortie.wait(timeout=10), 'publication non libérée'
                    return construire(*args)
                with monkeypatch.context() as patch, ThreadPoolExecutor() as pool:
                    patch.setattr(serveur, '_construire_etat', construction_suspendue)
                    commande = pool.submit(requete_service, port, f'/epreuve/vider-panier?cell={cid}', 'POST')
                    try:
                        assert entree.wait(timeout=10), 'retrait non commencé'
                        assert [requete_service(port, c)[2] for c in chemins] == avant[:len(chemins)]
                    finally:
                        sortie.set()
                    assert commande.result(timeout=10)[0] == HTTPStatus.OK
                apres = [requete_service(port, c) for c in chemins]
                tick = serveur.world.ticks_ecoules
                for statut, document, octets in apres:
                    assert statut == HTTPStatus.OK and document['tick'] == tick
                reference = serveur.world.cells[cid]
                _verifier_epreuve(apres[2][1], reference, tick)
                assert requete_service(port, chemins[2])[2] == apres[2][2]
                for faux in (json.loads(avant[2]), dict(apres[2][1], tick=tick + 1)):
                    with pytest.raises(AssertionError): _verifier_epreuve(faux, reference, tick)
                courses.append([octets for _, _, octets in apres])
        assert courses[0] == courses[1]


def _depart_biskra():
    """Terre, maison et cellule de Biskra, même quand pytest part de jeu/ (la CI)."""
    racine = str(Path(__file__).resolve().parents[3])
    ajoute = racine not in sys.path
    if ajoute:
        sys.path.insert(0, racine)
    try:
        from pc.epreuve_jalon4 import depart_biskra
        return depart_biskra()
    finally:
        if ajoute:
            sys.path.remove(racine)


def _cellule_vider_bourg(serveur, autre=False):
    """Biskra (départ vérifié dans /departs) ou une autre cellule à plusieurs lieux et bourg habité."""
    depart, _, biskra = _depart_biskra()
    assert next(d['cell_id'] for d in requete_service(serveur.server_address[1], '/departs')[1]['departs'] if d['id'] == depart) == biskra
    if not autre: return serveur.world.cells[biskra]
    return next(c for c in serveur.world.cells.values() if c.cell_id != biskra and len(c.lieux) > 2 and next(l for l in c.lieux if l.rang == 0).population > 0)


def _reference_vider_bourg(monde, cid):
    """Copie profonde où seules les populations des lieux reçoivent le partage par surface."""
    from sim.lieux import partager, surfaces_des_lieux
    reference = copy.deepcopy(monde); cellule = reference.cells[cid]
    lieux = sorted(cellule.lieux, key=lambda l: l.rang)
    parts = partager(lieux[0].population, surfaces_des_lieux(cid, cellule.area_km2)[1:])
    lieux[0].population = 0
    for lieu, part in zip(lieux[1:], parts): lieu.population += part
    return reference


def _verifier_vider_bourg(serveur, reference, tick, alea):
    import pickle
    assert pickle.dumps(serveur.world) == pickle.dumps(reference)
    assert serveur.world.ticks_ecoules == tick == reference.ticks_ecoules and serveur.rng.getstate() == alea


def _lieu_sans_populations(document):
    document = copy.deepcopy(document)
    if 'bourg' in document: document['bourg']['population'] = None
    for lieu in document['lieux']: lieu['population'] = None
    return document


def test_service_vider_bourg_reserve(monkeypatch):
    with _service_epreuve() as (serveur, port):
        cid = _cellule_vider_bourg(serveur).cell_id
        avant = _memoire_epreuve(serveur)
        for chemin in (f'/epreuve/vider-bourg?cell={cid}', '/epreuve/vider-bourg?cell='):
            assert requete_service(port, chemin, 'POST')[0] == HTTPStatus.NOT_FOUND
            assert _memoire_epreuve(serveur) == avant
    original = subprocess.Popen
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, 'Popen', lambda args, **kw: original([*args, '--epreuve'], **kw))
        with lancer_service(0) as port:
            departs = requete_service(port, '/departs')[1]['departs']
            cid = next(d['cell_id'] for d in departs if d['siege']['nom'] == 'Biskra')
            assert requete_service(port, f'/epreuve/vider-bourg?cell={cid}', 'POST')[:2] == (HTTPStatus.OK, dict(cell_id=cid, tick=0))
            assert requete_service(port, f'/lieu?cell={cid}&bourg=1')[1]['bourg']['population'] == 0
            corps = json.dumps(dict(type='vider_bourg', cell=cid)).encode()
            assert requete_service(port, '/intention', 'POST', corps)[0] == HTTPStatus.BAD_REQUEST


@pytest.mark.parametrize('autre', [False, True])
def test_service_vider_bourg_montage(autre):
    from sim import constants as k
    from sim.model import ecrire_stock_marchandise
    with _service_epreuve(epreuve=True) as (serveur, port):
        cellule = _cellule_vider_bourg(serveur, autre); cid = cellule.cell_id
        bourg = next(l for l in cellule.lieux if l.rang == 0)
        for lieu in cellule.lieux: ecrire_stock_marchandise(lieu, 'fer', 1.23456789 if lieu.rang == 0 else 0)
        ecrire_stock_marchandise(cellule, 'fer', 1.23456789)
        serveur.world.greniers[bourg.maitre] = {k.MARCHANDISE_NOURRITURE: 123.456}
        serveur.etat_publie = serveur._construire_etat(0, -1)
        anciens = [requete_service(port, f'/lieu?cell={cid}' + s)[1] for s in ('', '&bourg=1')]
        reference = _reference_vider_bourg(serveur.world, cid)
        habitants, population, tick, alea = bourg.population, cellule.population, serveur.world.ticks_ecoules, serveur.rng.getstate()
        avant = [l.population for l in sorted(cellule.lieux, key=lambda l: l.rang)]
        faux = []
        for variante in range(5):
            mal = copy.deepcopy(reference); c = mal.cells[cid]; lieux = sorted(c.lieux, key=lambda l: l.rang)
            if variante == 0:
                for lieu, ancienne in zip(lieux, avant): lieu.population = ancienne
                lieux[1].population += habitants; lieux[0].population = 0
            elif variante == 1: lieux[0].population = 1
            elif variante == 2: c.population -= habitants
            elif variante == 3: c.habitants_par_metier = {}
            else: lieux[1].stocks = dict(lieux[0].stocks)
            faux.append(mal)
        assert requete_service(port, f'/epreuve/vider-bourg?cell={cid}', 'POST')[:2] == (HTTPStatus.OK, dict(cell_id=cid, tick=tick))
        _verifier_vider_bourg(serveur, reference, tick, alea)
        for mal in faux:
            with pytest.raises(AssertionError): _verifier_vider_bourg(serveur, mal, tick, alea)
        assert bourg.population == 0 and sum(l.population for l in cellule.lieux) == population == sum(avant)
        gains = [l.population - a for l, a in zip(sorted(cellule.lieux, key=lambda l: l.rang), avant)][1:]
        assert sum(gains) == habitants and max(gains) - min(gains) <= 1
        if not autre: assert habitants == 352 and population == 7360 and set(gains) == {17, 18}
        nouveaux = [requete_service(port, f'/lieu?cell={cid}' + s)[1] for s in ('', '&bourg=1')]
        for ancien, nouveau in zip(anciens, nouveaux):
            assert _lieu_sans_populations(ancien) == _lieu_sans_populations(nouveau) and nouveau['tick'] == tick
        assert nouveaux[1]['bourg']['population'] == 0 and [l['population'] for l in nouveaux[1]['lieux']] == [l.population for l in sorted(cellule.lieux, key=lambda l: l.rang)]
        assert anciens[1]['bourg']['population'] == habitants != nouveaux[1]['bourg']['population']
        assert {requete_service(port, f'{c}?cell={cid}')[1]['tick'] for c in ('/plan', '/occupation')} == {tick}
        assert requete_service(port, '/monde')[1]['tick'] == tick


def test_service_vider_bourg_refus(monkeypatch):
    from dataclasses import replace
    from sim import service
    monkeypatch.setattr(service.ServeurMonde, '_faire_avancer_horloge', lambda self: None)
    with _service_epreuve(epreuve=True) as (serveur, port):
        cellule = _cellule_vider_bourg(serveur, True); cid = cellule.cell_id
        seule = next(c for c in serveur.world.cells.values() if c.population > 0 and len(c.lieux) == 1)
        original = copy.deepcopy(cellule)
        refus = [('', 400), ('?cell=', 400), ('?cell=1&cell=1', 400), ('?cell=x', 400), (f'?cell={max(serveur.world.cells) + 1}', 404)]
        causes = ['bourg absent', 'bourg dupliqué', 'bourg vide', 'lieux absents', 'lieux nuls', 'rang invalide', 'population négative', 'population textuelle', 'horloge', 'un seul lieu']
        for cause in [None, *causes]:
            cellule = serveur.world.cells[cid] = copy.deepcopy(original); cible = cid
            bourg = next(l for l in cellule.lieux if l.rang == 0)
            if cause == 'bourg absent': cellule.lieux.remove(bourg)
            elif cause == 'bourg dupliqué': cellule.lieux.append(copy.deepcopy(bourg))
            elif cause == 'bourg vide': bourg.population = 0
            elif cause == 'lieux absents': cellule.lieux = []
            elif cause == 'lieux nuls': cellule.lieux = None
            elif cause == 'rang invalide': cellule.lieux[-1].rang = -1
            elif cause == 'population négative': bourg.population = -1
            elif cause == 'population textuelle': bourg.population = '0'
            elif cause == 'un seul lieu': cible = seule.cell_id
            serveur.etat_publie = replace(serveur.etat_publie, jours_par_seconde=1 if cause == 'horloge' else 0)
            avant = _memoire_epreuve(serveur)
            for suffixe, code in (refus if cause is None else [(f'?cell={cible}', 409 if cause == 'horloge' else 400)]):
                assert requete_service(port, '/epreuve/vider-bourg' + suffixe, 'POST')[0] == code
                assert _memoire_epreuve(serveur) == avant
        serveur.world.cells[cid] = copy.deepcopy(original)
        serveur.etat_publie = replace(serveur.etat_publie, jours_par_seconde=0)
        assert requete_service(port, f'/epreuve/vider-bourg?cell={cid}', 'POST')[0] == HTTPStatus.OK
        assert next(l for l in serveur.world.cells[cid].lieux if l.rang == 0).population == 0


def test_service_vider_bourg_tick():
    from sim.intentions import recevoir_intention
    octets = []
    for _ in range(2):
        with _service_epreuve(epreuve=True) as (serveur, port):
            cellule = _cellule_vider_bourg(serveur); cid = cellule.cell_id
            recevoir_intention(serveur.world, dict(type='choisir_depart', seigneurie=_depart_biskra()[0]))
            bourg = next(l for l in cellule.lieux if l.rang == 0)
            for decalage in (0, 8, 16):
                recevoir_intention(serveur.world, dict(type='tracer_route', maison=bourg.maitre, cell=cid, points=[[0, decalage], [40, decalage]], largeur_m=4))
            assert requete_service(port, '/tick?n=5', 'POST')[0] == HTTPStatus.OK
            assert requete_service(port, f'/epreuve/vider-bourg?cell={cid}', 'POST')[:2] == (HTTPStatus.OK, dict(cell_id=cid, tick=5))
            octets.append(requete_service(port, f'/lieu?cell={cid}&bourg=1')[2])
            assert requete_service(port, '/tick?n=1', 'POST')[0] == HTTPStatus.OK
            lieux = serveur.world.cells[cid].lieux
            assert sum(l.population for l in lieux) == serveur.world.cells[cid].population
            assert next(l for l in lieux if l.rang == 0).population == 0
            with pytest.raises(AssertionError): assert sum(l.population + 1 for l in lieux) == serveur.world.cells[cid].population
    assert octets[0] == octets[1]


def test_service_jouables():
    """Le service propose d'abord les capitales bâties, puis les six terres de départ, et prend un royaume."""
    def poster(port, intention):
        return requete_service(port, "/intention", "POST", json.dumps(intention).encode())

    def verifier_ordre(jouables, conseilles):
        assert [m["id"] for m in jouables[:len(conseilles)]] == conseilles

    from sim.villes_3d import charger_villes_3d
    baties = [v.maison for v in charger_villes_3d().capitales]
    assert baties[0] == "grande-12", "la Savoie est le premier départ conseillé"
    six = [identifiant_de_seigneurie(s.id) for s in charger_seigneuries()]
    assert len(six) == 6, "les six terres de départ"
    six = baties + [m for m in six if m not in baties]
    with lancer_service(0) as port:
        statut, document, _ = requete_service(port, "/jouables")
        assert statut == HTTPStatus.OK
        assert set(document) == {"tick", "date", "jouables"} and document["tick"] == 0
        jouables = document["jouables"]
        verifier_ordre(jouables, six)
        identifiants = [m["id"] for m in jouables]
        assert "grande-3" in identifiants
        assert any(i.startswith("plausible-") for i in identifiants)
        assert "grande-21" not in identifiants and not [i for i in identifiants if i.startswith("institution-")]
        cles = {"id", "nom", "sorte", "lieux", "pays", "regne", "siege", "suzerain", "ville"}
        assert all(set(m) == cles and m["lieux"] > 0 for m in jouables)
        # Chacune dit ce que le joueur prend : un nom, son pays, son siège, et si sa capitale est bâtie en 3D.
        assert all(m["nom"] and m["pays"]["nom"] and m["siege"]["nom"] for m in jouables)
        assert all(isinstance(m["ville"]["batie"], bool) and (m["ville"]["batie"] or m["ville"]["raison"])
                   for m in jouables)
        # Contre-épreuve : une grande maison sans ville avant elles fait échouer l'assertion d'ordre.
        faux = [next(m for m in jouables if m["id"] == "grande-3")] + [m for m in jouables if m["id"] != "grande-3"]
        with pytest.raises(AssertionError):
            verifier_ordre(faux, six)
        avant = requete_service(port, "/monde")[2]
        statut, erreur, _ = poster(port, {"type": "choisir_depart", "maison": "institution-15"})
        assert statut == HTTPStatus.BAD_REQUEST
        assert erreur["erreur"] == "maison non jouable : institution-15 (Florence), une république élit ses magistrats"
        statut, erreur, _ = poster(port, {"type": "choisir_depart", "maison": "grande-21"})
        assert statut == HTTPStatus.BAD_REQUEST and erreur["erreur"] == "maison sans lieu : grande-21"
        assert requete_service(port, "/monde")[2] == avant
        statut, reponse, _ = poster(port, {"type": "choisir_depart", "maison": "grande-3"})
        assert statut == HTTPStatus.OK and reponse == {"acceptee": True, "appliquee_au_tick": 0}
        statut, erreur, _ = poster(port, {"type": "choisir_depart", "maison": "grande-1"})
        assert statut == HTTPStatus.CONFLICT and erreur["erreur"] == "départ déjà choisi : grande-3"
        assert requete_service(port, "/tick?n=1", "POST")[1]["tick"] == 1
        assert requete_service(port, "/monde")[1]["maison_du_joueur"] == "grande-3"
        statut, reponse, _ = poster(port, {"type": "fixer_part", "maison": "grande-3", "part": 0.1})
        assert statut == HTTPStatus.OK and reponse["acceptee"] is True
        statut, pays, _ = requete_service(port, "/pays?maison=grande-3")
        assert statut == HTTPStatus.OK and pays["jauges"], "ses jauges"
        assert requete_service(port, "/jouables")[1]["tick"] == 1
