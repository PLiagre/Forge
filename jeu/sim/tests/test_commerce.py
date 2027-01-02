"""
Le commerce est physique : rien ne se téléporte, rien ne nourrit deux fois.

Ce que ce fichier protège :
  - invariant physique : conservation stricte de la masse au transport ;
    les kg transportés sont exactement les kg arrivés ;
  - règle de jeu visible : un kg transféré ne nourrit qu'une fois, ne
    traverse qu'une arête par tick, et un receveur n'est jamais sur-livré ;
  - déterminisme : l'état final ne dépend pas de l'ordre des arêtes.

Fusion des anciens fichiers commerce, kg_transportes_est_arrives et
tick_nourrit_une_fois.
"""


import math
import random
import pytest
from sim.engine import _apply_commerce, _apply_consumption, _apply_production, tick
from sim.model import Cell
from sim.world import World
from sim.constants import (
    FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK,
    MARCHANDISE_NOURRITURE,
    TICK_DURATION_DAYS,
    TRADE_CAPACITY_KG_PER_EDGE_PER_TICK,
)
from sim.engine import _apply_commerce
TOLERANCE = 1e-9
def _run_commerce_ecart(world: World) -> float:
    """Lance _apply_commerce et retourne l'écart entre kg comptés et kg arrivés."""
    stocks_avant = {cid: c.food_stock_kg for cid, c in world.cells.items()}
    total_transported = [0.0]
    _apply_commerce(world, total_transported)

    somme_deltas_positifs = sum(
        max(0.0, world.cells[cid].food_stock_kg - stocks_avant[cid])
        for cid in world.cells
    )
    return total_transported[0], somme_deltas_positifs
from sim.engine import _apply_commerce, tick
def _build_sc1_world(besoin_kg: float) -> tuple[World, int, int]:
    """
    Construit le micro-monde à trois cellules :
    - Cellule 100 (témoin)  : food_stock_kg = besoin_kg, pas d'adjacence.
    - Cellule 101 (source)  : population = 0, food_stock_kg = besoin_kg.
    - Cellule 102 (receveuse): food_stock_kg = 0, food_deficit_kg = besoin_kg.
    Arête : 101 → 102 uniquement.
    Production désactivée : area_km2 = 0.0 sur toutes les cellules.
    Capacité de transport ≥ besoin_kg assurée par le paramètre (200 kg/arête).
    """
    # Nombre de personnes pour que besoin_kg = pop × FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    pop_receveuse = 50  # besoin_kg = 50 × 2 = 100 kg

    temoin = Cell(
        cell_id=100,
        area_km2=0.0,
        population=pop_receveuse,
        food_stock_kg=besoin_kg,
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    source = Cell(
        cell_id=101,
        area_km2=0.0,
        population=0,          # pas de consommation propre → surplus = stock
        food_stock_kg=besoin_kg,
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    receveuse = Cell(
        cell_id=102,
        area_km2=0.0,
        population=pop_receveuse,
        food_stock_kg=0.0,
        hunger_ticks=0,
        food_deficit_kg=besoin_kg,
    )

    adjacency = [{"a": 101, "b": 102, "kind": "land", "shared_length_m": 5000.0}]
    world = World(
        cells={100: temoin, 101: source, 102: receveuse},
        adjacency=adjacency,
    )
    return world, 100, 102
def _build_chain_world(edge_order: list[dict]) -> World:
    """
    Construit un monde à trois cellules en chaîne.
    - Cellule 1 : source (pop=0, large surplus).
    - Cellule 2 : intermédiaire (pop=100, stock=0, déficit=200).
    - Cellule 3 : terminus (pop=20, stock=0, déficit=200).
      La petite population de la cellule 3 (besoin=40 kg) garantit que si elle
      reçoit 200 kg via multi-saut (ancien comportement), son stock APRÈS
      consommation reste positif (160 kg), rendant l'invariance détectable.
    Production désactivée : area_km2 = 0.0.
    """
    pop_2 = 100
    pop_3 = 20
    besoin_2 = pop_2 * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK   # 200 kg
    deficit_3 = 200.0  # déficit accumulé > besoin courant (40 kg)

    cell_1 = Cell(
        cell_id=1,
        area_km2=0.0,
        population=0,
        food_stock_kg=besoin_2 * 3,  # 600 kg : suffisant pour nourrir cellule 2
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    cell_2 = Cell(
        cell_id=2,
        area_km2=0.0,
        population=pop_2,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=besoin_2,
    )
    cell_3 = Cell(
        cell_id=3,
        area_km2=0.0,
        population=pop_3,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=deficit_3,
    )
    return World(cells={1: cell_1, 2: cell_2, 3: cell_3}, adjacency=edge_order)
def _build_contested_source_world(edge_order: list[dict]) -> World:
    """
    Construit un monde à trois cellules pour le scénario « source contestée ».
    - Cellule 10 (source S) : pop=0, stock=80 → surplus=80.
    - Cellule 11 (receveur A) : pop=50, stock=40 → besoin=60 (50×2-40).
    - Cellule 12 (receveur B) : pop=50, stock=40 → besoin=60.
    Surplus source (80) < somme des besoins (120) : allocation proportionnelle
    attendue → A reçoit 40, B reçoit 40, quel que soit l'ordre des arêtes.
    Sans snapshot (traitement arête-par-arête en direct), le premier receveur
    traité reçoit 60 et le second 20 selon l'ordre → ordre-dépendant.
    Production désactivée : area_km2 = 0.0.
    """
    pop_receveur = 50
    stock_receveur = 40
    source = Cell(
        cell_id=10,
        area_km2=0.0,
        population=0,
        food_stock_kg=80.0,
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    recv_a = Cell(
        cell_id=11,
        area_km2=0.0,
        population=pop_receveur,
        food_stock_kg=float(stock_receveur),
        hunger_ticks=1,
        food_deficit_kg=0.0,
    )
    recv_b = Cell(
        cell_id=12,
        area_km2=0.0,
        population=pop_receveur,
        food_stock_kg=float(stock_receveur),
        hunger_ticks=1,
        food_deficit_kg=0.0,
    )
    return World(cells={10: source, 11: recv_a, 12: recv_b}, adjacency=edge_order)


# --- test_commerce.py ---
def test_deficit_accumule_quand_manque():
    """
    food_deficit_kg est écrit (> 0) quand la consommation
    dépasse le stock initial disponible sur un tick complet.

    Cellule construite à la main, area_km2 = 1.0 km² (≥ minimum G3).
    Consommation = population × 2 kg/tick >> stock initial.
    """
    # Cellule avec grand population et petit stock : déficit garanti
    # area_km2 = 1.0 : production max ≈ 1.0 × 18 × 1.5 = 27 kg
    # population = 1000 : consommation = 1000 × 2 = 2000 kg >> stock initial = 10 kg
    cell = Cell(
        cell_id=1,
        area_km2=1.0,
        population=1000,
        food_stock_kg=10.0,
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    world = World(cells={1: cell}, adjacency=[])
    rng = random.Random(42)

    tick(world, rng)

    food_deficit_kg_ecrit_quand_manque = world.cells[1].food_deficit_kg > 0
    print(f"food_deficit_kg après tick : {world.cells[1].food_deficit_kg}")
    print(f"food_deficit_kg_ecrit_quand_manque = {food_deficit_kg_ecrit_quand_manque}")

    assert food_deficit_kg_ecrit_quand_manque, (
        f"food_deficit_kg devrait être > 0 après un tick de famine : "
        f"obtenu {world.cells[1].food_deficit_kg}"
    )


# --- test_commerce.py ---
def test_conservation_masse_transport():
    """
    Conservation stricte de la masse lors du commerce.

    Mini-monde de 2 cellules adjacentes :
    - Cellule A : surplus (food_stock_kg > 0, food_deficit_kg = 0)
    - Cellule B : déficit (food_stock_kg = 0, food_deficit_kg > 0)

    Vérifie que sum(food_stock_kg) avant = sum(food_stock_kg) après,
    à 1×10⁻⁹ kg près.

    Conservation : la masse totale ne doit pas changer.
    """
    cell_a = Cell(
        cell_id=1,
        area_km2=10.0,
        population=50,
        food_stock_kg=5000.0,
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    cell_b = Cell(
        cell_id=2,
        area_km2=10.0,
        population=200,
        food_stock_kg=0.0,
        hunger_ticks=5,
        food_deficit_kg=300.0,
    )

    # Arête d'adjacence entre A et B (format G3 : champs 'a' et 'b')
    adjacency = [{"a": 1, "b": 2, "kind": "land", "shared_length_m": 10000.0}]
    world = World(cells={1: cell_a, 2: cell_b}, adjacency=adjacency)

    somme_avant = sum(c.food_stock_kg for c in world.cells.values())

    total_transported = [0.0]
    _apply_commerce(world, total_transported)

    somme_apres = sum(c.food_stock_kg for c in world.cells.values())

    ecart = abs(somme_avant - somme_apres)
    tolerance = 1e-9

    conservation_masse_transport = ecart <= tolerance
    print(f"somme_avant = {somme_avant}")
    print(f"somme_apres = {somme_apres}")
    print(f"écart = {ecart}")
    print(f"conservation_masse_transport = {conservation_masse_transport}")
    print(f"kg_transportes = {total_transported[0]}")

    assert conservation_masse_transport, (
        f"La masse n'est pas conservée : avant={somme_avant}, après={somme_apres}, "
        f"écart={ecart} (tolérance={tolerance})"
    )
    assert total_transported[0] > 0, (
        "Aucun kilogramme transporté alors qu'une cellule avait un déficit et "
        "l'autre un surplus."
    )


# --- test_kg_transportes_est_arrives.py ---
def test_kg_transportes_egal_deltas_positifs():
    """
    Topologie chaîne : seul le receveur direct (cellule 2) reçoit
    de la nourriture. La cellule 3 (non adjacente à la source) ne reçoit rien
    via snapshot. total_transported = kg reçus par cellule 2, écart nul.

    Sans le snapshot (ancien comportement 012) : cellule 2 recevrait 200 kg
    (CAPACITY) et en redistribuerait 100 kg à cellule 3 dans le même tick ;
    total_transported compterait 300 kg alors que seuls 200 kg ont quitté une
    source — sur-comptage de 100 kg. Ce test rougirait.

    Monde : cellule 1 (source, pop=0, stock=500), cellule 2 (pop=50, stock=0,
    besoin_snapshot=100), cellule 3 (pop=50, stock=0, besoin_snapshot=100).
    Arêtes : 1-2 et 2-3.

    Compteur : ecart_kg_transportes_vs_arrives.
    """
    pop = 50
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK  # 100 kg

    cell_1 = Cell(
        cell_id=1,
        area_km2=0.0,
        population=0,
        food_stock_kg=500.0,  # grande réserve
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    cell_2 = Cell(
        cell_id=2,
        area_km2=0.0,
        population=pop,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=500.0,  # grand déficit accumulé
    )
    cell_3 = Cell(
        cell_id=3,
        area_km2=0.0,
        population=pop,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=500.0,
    )

    adjacency = [
        {"a": 1, "b": 2, "kind": "land", "shared_length_m": 5000.0},
        {"a": 2, "b": 3, "kind": "land", "shared_length_m": 5000.0},
    ]
    world = World(cells={1: cell_1, 2: cell_2, 3: cell_3}, adjacency=adjacency)

    transported, arrived = _run_commerce_ecart(world)
    ecart_kg_transportes_vs_arrives = abs(transported - arrived)

    print(f"total_transported = {transported}")
    print(f"somme_deltas_positifs (kg arrivés) = {arrived}")
    print(f"ecart_kg_transportes_vs_arrives = {ecart_kg_transportes_vs_arrives}")

    assert transported > 0, (
        "Aucune nourriture transportée alors que cellule 2 avait besoin."
    )
    assert ecart_kg_transportes_vs_arrives <= TOLERANCE, (
        f"Écart entre total_transported ({transported}) et "
        f"kg arrivés ({arrived}) = {ecart_kg_transportes_vs_arrives} > {TOLERANCE}. "
        "Double comptage possible (transport non atomique)."
    )


# --- test_kg_transportes_est_arrives.py ---
def test_kg_transportes_etoile():
    """
    Topologie étoile : une source, deux receveurs.
    Aucun kg ne peut traverser deux arêtes dans cette topologie.
    Le test vérifie que total_transported = kg reçus par les deux receveurs.
    """
    pop = 100
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK  # 200 kg

    cell_1 = Cell(
        cell_id=1,
        area_km2=0.0,
        population=0,
        food_stock_kg=besoin * 3,  # peut nourrir les deux
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    cell_2 = Cell(
        cell_id=2,
        area_km2=0.0,
        population=pop,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=besoin,
    )
    cell_3 = Cell(
        cell_id=3,
        area_km2=0.0,
        population=pop,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=besoin,
    )

    adjacency = [
        {"a": 1, "b": 2, "kind": "land", "shared_length_m": 5000.0},
        {"a": 1, "b": 3, "kind": "land", "shared_length_m": 5000.0},
    ]
    world = World(cells={1: cell_1, 2: cell_2, 3: cell_3}, adjacency=adjacency)

    transported, arrived = _run_commerce_ecart(world)
    ecart = abs(transported - arrived)

    print(f"[étoile] total_transported = {transported}")
    print(f"[étoile] somme_deltas_positifs = {arrived}")
    print(f"[étoile] ecart = {ecart}")

    assert transported > 0
    assert ecart <= TOLERANCE


# --- test_tick_nourrit_une_fois.py ---
def test_ecart_temoin_vs_receveuse():
    """
    Le commerce avant consommation garantit qu'un kg transféré ne nourrit
    qu'une fois. L'écart de stock entre la cellule témoin (stock initial = besoin)
    et la cellule receveuse (stock = 0, reçoit besoin via commerce) doit être
    ≤ 1×10⁻⁹ kg après un tick complet (production désactivée).

    Compteur : ecart_stock_temoin_vs_receveuse.

    Note de conception : la cellule receveuse démarre avec food_deficit_kg =
    besoin_kg (déficit accumulé du tick précédent). Après le tick, son
    food_stock_kg final est le même que celui de la cellule témoin (tous deux
    ont consommé exactement leur besoin). Le food_deficit_kg peut différer
    (récupération graduelle sur le déficit accumulé de la receveuse),
    ce qui est cohérent avec la physique : seul le stock alimentaire du tick
    courant est équivalent, pas l'historique de famine.
    """
    besoin_kg = 50 * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK  # 100.0 kg

    world, id_temoin, id_receveuse = _build_sc1_world(besoin_kg)
    rng = random.Random(0)  # graine fixe, production désactivée (area_km2=0)

    tick(world, rng)

    stock_temoin = world.cells[id_temoin].food_stock_kg
    stock_receveuse = world.cells[id_receveuse].food_stock_kg
    ecart_stock_temoin_vs_receveuse = abs(stock_temoin - stock_receveuse)

    print(f"stock_temoin    = {stock_temoin}")
    print(f"stock_receveuse = {stock_receveuse}")
    print(f"ecart_stock_temoin_vs_receveuse = {ecart_stock_temoin_vs_receveuse}")
    print(f"deficit_temoin    = {world.cells[id_temoin].food_deficit_kg}")
    print(f"deficit_receveuse = {world.cells[id_receveuse].food_deficit_kg}")

    assert ecart_stock_temoin_vs_receveuse <= TOLERANCE, (
        f"Écart de stock trop grand : {ecart_stock_temoin_vs_receveuse} > {TOLERANCE}. "
        f"La nourriture a peut-être été comptée deux fois."
    )


# --- test_tick_nourrit_une_fois.py ---
def test_invariance_ordre_aretes():
    """
    L'état final est invariant à l'ordre des arêtes dans adjacency.

    Scénario 1 — chaîne (existant) :
    Deux exécutions avec [1-2, 2-3] et [2-3, 1-2] doivent produire des
    stocks finaux identiques pour les trois cellules (écart ≤ 1×10⁻⁹ kg).

    Scénario 2 — source contestée (N1 feedback 001) :
    Source S surplus=80, receveurs A et B besoin=60 chacun (total 120 > 80).
    Allocation proportionnelle attendue : A=40, B=40 dans les deux ordres.
    Ce scénario rougit dès que le snapshot est retiré (traitement arête-par-arête
    en direct), indépendamment de la définition du besoin/surplus.

    Compteur : etat_final_invariant_ordre_aretes (max écart sur tous les tests).
    """
    # --- Scénario 1 : chaîne ---
    edges_AB = [
        {"a": 1, "b": 2, "kind": "land", "shared_length_m": 5000.0},
        {"a": 2, "b": 3, "kind": "land", "shared_length_m": 5000.0},
    ]
    edges_BA = [
        {"a": 2, "b": 3, "kind": "land", "shared_length_m": 5000.0},
        {"a": 1, "b": 2, "kind": "land", "shared_length_m": 5000.0},
    ]

    world_AB = _build_chain_world(edges_AB)
    world_BA = _build_chain_world(edges_BA)

    rng_AB = random.Random(0)
    rng_BA = random.Random(0)

    tick(world_AB, rng_AB)
    tick(world_BA, rng_BA)

    ecarts_s1 = {}
    for cell_id in [1, 2, 3]:
        ecart = abs(
            world_AB.cells[cell_id].food_stock_kg
            - world_BA.cells[cell_id].food_stock_kg
        )
        ecarts_s1[cell_id] = ecart
        print(
            f"[scénario 1] cellule {cell_id} : "
            f"stock_AB={world_AB.cells[cell_id].food_stock_kg}, "
            f"stock_BA={world_BA.cells[cell_id].food_stock_kg}, écart={ecart}"
        )

    # --- Scénario 2 : source contestée (test du mécanisme commerce seul) ---
    # Appelle _apply_commerce directement pour comparer les stocks APRÈS COMMERCE
    # mais AVANT CONSOMMATION. Ainsi, une livraison inégale entre les deux ordres
    # se manifeste immédiatement dans food_stock_kg sans être masquée par la
    # consommation (qui ramènerait les deux receveurs à 0 dans les deux cas).
    edges_SA_SB = [
        {"a": 10, "b": 11, "kind": "land", "shared_length_m": 5000.0},
        {"a": 10, "b": 12, "kind": "land", "shared_length_m": 5000.0},
    ]
    edges_SB_SA = [
        {"a": 10, "b": 12, "kind": "land", "shared_length_m": 5000.0},
        {"a": 10, "b": 11, "kind": "land", "shared_length_m": 5000.0},
    ]

    world_SA_SB = _build_contested_source_world(edges_SA_SB)
    world_SB_SA = _build_contested_source_world(edges_SB_SA)

    _apply_commerce(world_SA_SB, [0.0])
    _apply_commerce(world_SB_SA, [0.0])

    ecarts_s2 = {}
    for cell_id in [10, 11, 12]:
        ecart = abs(
            world_SA_SB.cells[cell_id].food_stock_kg
            - world_SB_SA.cells[cell_id].food_stock_kg
        )
        ecarts_s2[cell_id] = ecart
        print(
            f"[scénario 2] cellule {cell_id} : "
            f"stock_SA_SB={world_SA_SB.cells[cell_id].food_stock_kg}, "
            f"stock_SB_SA={world_SB_SA.cells[cell_id].food_stock_kg}, écart={ecart}"
        )

    etat_final_invariant_ordre_aretes = max(
        max(ecarts_s1.values()), max(ecarts_s2.values())
    )
    print(
        f"etat_final_invariant_ordre_aretes (max_ecart) = {etat_final_invariant_ordre_aretes}"
    )

    for cell_id, ecart in ecarts_s1.items():
        assert ecart <= TOLERANCE, (
            f"[scénario 1] cellule {cell_id} : écart {ecart} > {TOLERANCE} entre "
            f"ordre [1-2,2-3] et [2-3,1-2]. Dépendance à l'ordre des arêtes."
        )
    for cell_id, ecart in ecarts_s2.items():
        assert ecart <= TOLERANCE, (
            f"[scénario 2] cellule {cell_id} : écart {ecart} > {TOLERANCE} entre "
            f"ordre [S→A,S→B] et [S→B,S→A]. Dépendance à l'ordre (snapshot absent ?)."
        )


# --- test_tick_nourrit_une_fois.py ---
def test_recepteur_pas_sur_livre():
    """
    N3 feedback 001 — Écrêtage côté receveur : un receveur adjacent à plusieurs
    sources en surplus ne reçoit pas plus que son besoin snapshot.

    Topologie : deux sources S1 et S2 (surplus ≥ besoin_R chacune) adjacentes
    au même receveur R.  Sans écrêtage, R recevrait 2 × besoin_R et terminerait
    le tick avec un stock positif. Avec écrêtage,
    R reçoit exactement besoin_R, consomme tout, stock final = 0.

    Sans écrêtage (comportement attendu en échec) :
        R reçoit besoin_R de S1 + besoin_R de S2 = 2 × besoin_R.
        Stock final après consommation = besoin_R > 0.
    Avec écrêtage :
        R reçoit besoin_R au total (réparti entre S1 et S2).
        Stock final = 0.
    """
    pop_r = 100
    besoin_r = pop_r * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK  # 200.0 kg

    source1 = Cell(
        cell_id=1, area_km2=0.0, population=0,
        food_stock_kg=besoin_r * 2,  # large surplus
        hunger_ticks=0, food_deficit_kg=0.0,
    )
    source2 = Cell(
        cell_id=2, area_km2=0.0, population=0,
        food_stock_kg=besoin_r * 2,
        hunger_ticks=0, food_deficit_kg=0.0,
    )
    receveur = Cell(
        cell_id=3, area_km2=0.0, population=pop_r,
        food_stock_kg=0.0,
        hunger_ticks=1, food_deficit_kg=0.0,
    )

    adjacency = [
        {"a": 1, "b": 3, "kind": "land", "shared_length_m": 5000.0},
        {"a": 2, "b": 3, "kind": "land", "shared_length_m": 5000.0},
    ]
    world = World(cells={1: source1, 2: source2, 3: receveur}, adjacency=adjacency)

    rng = random.Random(0)
    tick(world, rng)

    stock_r_final = world.cells[3].food_stock_kg
    print(f"besoin_r = {besoin_r}")
    print(f"stock_receveur_apres_tick = {stock_r_final}")

    assert stock_r_final == 0.0, (
        f"Receveur sur-livré : stock final {stock_r_final} ≠ 0. "
        "L'écrêtage côté receveur n'a pas borné le total reçu à son besoin."
    )

# --- Commerce généralisé : toute marchandise circule ---

# Nom local au test : pas de constante moteur.
_MARCHANDISE_ESSAI = "__essai_commerce__"
_CONSOMMATION_ESSAI = 1.0 * TICK_DURATION_DAYS


def _patch_consommation_essai(monkeypatch):
    """Monkeypatch du seul accès nommé pour la marchandise d'essai."""
    from sim import constants as k

    original = k.consommation_kg_par_habitant_par_tick

    def _patched(marchandise: str) -> float:
        if marchandise == _MARCHANDISE_ESSAI:
            return _CONSOMMATION_ESSAI
        return original(marchandise)

    monkeypatch.setattr(k, "consommation_kg_par_habitant_par_tick", _patched)


def test_maillon_commerce_sans_nom_nourriture():
    """L'AST du maillon commerce ne nomme plus la marchandise alimentaire."""
    import ast
    import pathlib

    engine_file = pathlib.Path(__file__).parent.parent / "engine.py"
    tree = ast.parse(engine_file.read_text(encoding="utf-8"), filename=str(engine_file))
    fonctions = {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("_apply_commerce")
    }
    assert fonctions, "maillon commerce introuvable"

    occurrences = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or node.name != "_apply_commerce":
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Constant) and sub.value == "nourriture":
                occurrences += 1
            elif isinstance(sub, ast.Attribute) and sub.attr == "MARCHANDISE_NOURRITURE":
                occurrences += 1
    assert occurrences == 0, (
        f"occurrences_nourriture_dans_le_maillon={occurrences} ; "
        f"fonctions_du_maillon={len(fonctions)}"
    )


def _build_sc3_micro_monde() -> tuple[World, int, int]:
    """Deux cellules adjacentes : source et receveuse pour deux marchandises."""
    from sim.model import ecrire_stock_marchandise

    pop = 50
    source = Cell(
        cell_id=201,
        area_km2=0.0,
        population=0,
        stocks={MARCHANDISE_NOURRITURE: 200.0, _MARCHANDISE_ESSAI: 200.0},
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    receveuse = Cell(
        cell_id=202,
        area_km2=0.0,
        population=pop,
        stocks={},
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    adjacency = [{"a": 201, "b": 202, "kind": "land", "shared_length_m": 1000.0}]
    return World(cells={201: source, 202: receveuse}, adjacency=adjacency), 201, 202


def test_marchandise_essai_circule_sans_ligne_supplementaire(monkeypatch):
    """Une marchandise d'essai consommée circule via l'accès nommé seul."""
    from sim.model import lire_stock_marchandise

    _patch_consommation_essai(monkeypatch)
    world, _src, rcv = _build_sc3_micro_monde()
    stock_avant = lire_stock_marchandise(world.cells[rcv], _MARCHANDISE_ESSAI)
    assert stock_avant == -1.0

    _apply_commerce(world, [0.0])

    stock_apres = lire_stock_marchandise(world.cells[rcv], _MARCHANDISE_ESSAI)
    assert stock_apres > 0.0, (
        "La marchandise d'essai n'a pas circulé sans ligne ajoutée au maillon."
    )


def test_capacite_arete_partagee_entre_marchandises(monkeypatch):
    """Sur une arête saturée, la somme des transferts égale la capacité lue."""
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    _patch_consommation_essai(monkeypatch)
    # Assez d'habitants pour que les deux besoins additionnés dépassent la capacité de l'arête.
    pop = 200
    besoin_alim = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    besoin_essai = pop * _CONSOMMATION_ESSAI
    assert besoin_alim + besoin_essai > TRADE_CAPACITY_KG_PER_EDGE_PER_TICK

    source = Cell(
        cell_id=301, area_km2=0.0, population=0,
        stocks={MARCHANDISE_NOURRITURE: 500.0, _MARCHANDISE_ESSAI: 500.0},
        hunger_ticks=0, food_deficit_kg=0.0,
    )
    receveuse = Cell(
        cell_id=302, area_km2=0.0, population=pop,
        stocks={},
        hunger_ticks=0, food_deficit_kg=0.0,
    )
    adjacency = [{"a": 301, "b": 302, "kind": "land", "shared_length_m": 1000.0}]
    world = World(cells={301: source, 302: receveuse}, adjacency=adjacency)

    _apply_commerce(world, [0.0])

    stock_alim_avant = 0.0
    stock_essai_avant = 0.0
    delta_alim = max(
        0.0,
        lire_stock_marchandise(world.cells[302], MARCHANDISE_NOURRITURE) - stock_alim_avant,
    )
    delta_essai = max(
        0.0,
        lire_stock_marchandise(world.cells[302], _MARCHANDISE_ESSAI) - stock_essai_avant,
    )
    somme_transferts = delta_alim + delta_essai
    capacite = TRADE_CAPACITY_KG_PER_EDGE_PER_TICK

    # La généralisation est réelle : sans elle, sur le moteur de base, la
    # marchandise d'essai ne circule pas (delta_essai == 0) et ce contrôle
    # échoue. C'est le rouge prouvé avant correction.
    assert delta_essai > 0, (
        f"marchandise d'essai non transportée : delta_essai={delta_essai} ; "
        f"la généralisation du commerce est absente"
    )
    assert somme_transferts <= capacite + TOLERANCE, (
        f"somme_transferts_sur_arete_partagee={somme_transferts} > capacite={capacite}"
    )
    assert abs(somme_transferts - capacite) <= TOLERANCE, (
        f"somme_transferts={somme_transferts} != capacite={capacite} ; "
        f"besoins additionnés={besoin_alim + besoin_essai}"
    )


def test_conservation_masse_par_marchandise(monkeypatch):
    """Le commerce déplace sans créer ni détruire, par marchandise."""
    from sim.model import lire_stock_marchandise

    _patch_consommation_essai(monkeypatch)
    world, _, _ = _build_sc3_micro_monde()
    for marchandise in (MARCHANDISE_NOURRITURE, _MARCHANDISE_ESSAI):
        somme_avant = sum(
            max(0.0, lire_stock_marchandise(c, marchandise))
            for c in world.cells.values()
        )
        copie = World(
            cells={cid: Cell(
                cell_id=c.cell_id,
                area_km2=c.area_km2,
                population=c.population,
                stocks=dict(c.stocks),
                hunger_ticks=c.hunger_ticks,
                food_deficit_kg=c.food_deficit_kg,
                mortality_remainder=c.mortality_remainder,
            ) for cid, c in world.cells.items()},
            adjacency=list(world.adjacency),
        )
        _apply_commerce(copie, [0.0])
        somme_apres = sum(
            max(0.0, lire_stock_marchandise(c, marchandise))
            for c in copie.cells.values()
        )
        # Identité au bit près, sans tolérance — le commerce déplace,
        # il ne crée ni ne détruit. Aucun seuil n'absorbe un écart.
        assert somme_apres == somme_avant, (
            f"ecart_de_masse pour {marchandise!r} : "
            f"avant={somme_avant!r} après={somme_apres!r}"
        )


def test_commerce_ne_modifie_pas_food_deficit(monkeypatch):
    """Le maillon commerce ne touche jamais food_deficit_kg."""
    _patch_consommation_essai(monkeypatch)
    world, _, _ = _build_sc3_micro_monde()
    deficits_avant = {cid: c.food_deficit_kg for cid, c in world.cells.items()}
    _apply_commerce(world, [0.0])
    for cid, avant in deficits_avant.items():
        assert world.cells[cid].food_deficit_kg == avant, (
            f"modification_de_dette cellule {cid}"
        )


def test_ordre_insertion_paniers_invariant(monkeypatch):
    """Deux ordres d'insertion des paniers donnent le même résultat."""
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    _patch_consommation_essai(monkeypatch)

    def _monde(ordre: list[str]) -> World:
        pop = 40
        a = Cell(
            cell_id=401, area_km2=0.0, population=0,
            stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
        )
        b = Cell(
            cell_id=402, area_km2=0.0, population=pop,
            stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
        )
        for cle in ordre:
            ecrire_stock_marchandise(a, cle, 300.0)
            ecrire_stock_marchandise(b, cle, 0.0)
        adjacency = [{"a": 401, "b": 402, "kind": "land", "shared_length_m": 1000.0}]
        return World(cells={401: a, 402: b}, adjacency=adjacency)

    w1 = _monde([MARCHANDISE_NOURRITURE, _MARCHANDISE_ESSAI])
    w2 = _monde([_MARCHANDISE_ESSAI, MARCHANDISE_NOURRITURE])
    _apply_commerce(w1, [0.0])
    _apply_commerce(w2, [0.0])

    for marchandise in (MARCHANDISE_NOURRITURE, _MARCHANDISE_ESSAI):
        s1 = lire_stock_marchandise(w1.cells[402], marchandise)
        s2 = lire_stock_marchandise(w2.cells[402], marchandise)
        assert abs(s1 - s2) <= TOLERANCE, (
            f"ordre d'insertion change le résultat pour {marchandise!r}: {s1} vs {s2}"
        )

# --- Capacité d'arête selon le relief ---

def _classes_relief_depuis_carte() -> list[str]:
    """Les cinq classes de relief dérivées de World.lire_carte()."""
    from sim import constants as k

    carte_doc = World.lire_carte()
    reliefs = {
        cell.get("relief")
        for cell in carte_doc.get("cellules", [])
        if cell.get("relief") is not None
    }
    attendues = set(k.facteurs_transport_par_relief())
    manquantes = attendues - reliefs
    assert not manquantes, f"classes de relief absentes de la carte : {sorted(manquantes)}"
    return sorted(attendues, key=lambda r: k.facteurs_transport_par_relief()[r], reverse=True)


def _build_micro_monde_relief_transport() -> tuple[World, int, dict[str, int]]:
    """
    Micro-monde : une source en plaine, une receveuse par classe de relief.
    Retourne le monde, l'id source et le mapping relief → cell_id receveuse.
    """
    from sim.model import ecrire_stock_marchandise

    classes = _classes_relief_depuis_carte()
    source_id = 9000
    # Chaque receveuse demande au moins la capacité de base de l'arête : le relief seul
    # commande alors le transfert, et les cinq classes donnent cinq transferts distincts.
    pop = math.ceil(TRADE_CAPACITY_KG_PER_EDGE_PER_TICK / FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK)
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    assert besoin >= TRADE_CAPACITY_KG_PER_EDGE_PER_TICK
    stock_source = besoin * len(classes) * 10

    carte: dict[int, dict] = {
        source_id: {"cell_id": source_id, "relief": "plaine"},
    }
    cells = {
        source_id: Cell(
            cell_id=source_id,
            area_km2=0.0,
            population=0,
            stocks={},
            hunger_ticks=0,
            food_deficit_kg=0.0,
        ),
    }
    ecrire_stock_marchandise(cells[source_id], MARCHANDISE_NOURRITURE, stock_source)

    receveuses: dict[str, int] = {}
    adjacency: list[dict] = []
    for idx, relief in enumerate(classes):
        cid = source_id + idx + 1
        receveuses[relief] = cid
        carte[cid] = {"cell_id": cid, "relief": relief}
        cells[cid] = Cell(
            cell_id=cid,
            area_km2=0.0,
            population=pop,
            stocks={},
            hunger_ticks=0,
            food_deficit_kg=0.0,
        )
        adjacency.append(
            {"a": source_id, "b": cid, "kind": "land", "shared_length_m": 1000.0}
        )

    world = World(cells=cells, adjacency=adjacency, carte=carte)
    return world, source_id, receveuses


def _transfert_vers(world: World, receveuse_id: int) -> float:
    from sim.model import lire_stock_marchandise

    stock_avant = lire_stock_marchandise(world.cells[receveuse_id], MARCHANDISE_NOURRITURE)
    stock_avant = stock_avant if stock_avant >= 0 else 0.0
    copie_cells = {
        cid: Cell(
            cell_id=c.cell_id,
            area_km2=c.area_km2,
            population=c.population,
            stocks=dict(c.stocks),
            hunger_ticks=c.hunger_ticks,
            food_deficit_kg=c.food_deficit_kg,
            mortality_remainder=c.mortality_remainder,
        )
        for cid, c in world.cells.items()
    }
    w = World(cells=copie_cells, adjacency=list(world.adjacency), carte=dict(world.carte))
    from sim.engine import _initialiser_capacite_aretes
    cap = _initialiser_capacite_aretes(w)
    _apply_commerce(w, [0.0], MARCHANDISE_NOURRITURE, cap)
    stock_apres = lire_stock_marchandise(w.cells[receveuse_id], MARCHANDISE_NOURRITURE)
    stock_apres = stock_apres if stock_apres >= 0 else 0.0
    return stock_apres - stock_avant


def test_cinq_facteurs_transport_suivent_ordre_strict():
    """Cinq transferts distincts, ordre strict des facteurs de transport."""
    from sim import constants as k

    world, _source_id, receveuses = _build_micro_monde_relief_transport()
    facteurs = k.facteurs_transport_par_relief()
    classes = _classes_relief_depuis_carte()
    transferts = [_transfert_vers(world, receveuses[r]) for r in classes]

    for i in range(len(transferts) - 1):
        assert transferts[i] > transferts[i + 1] + TOLERANCE, (
            f"ordre des transferts violé entre {classes[i]} ({transferts[i]}) "
            f"et {classes[i + 1]} ({transferts[i + 1]}) ; facteurs={facteurs}"
        )

    distincts = len({round(t, 6) for t in transferts})
    assert distincts == len(classes), (
        f"transferts non distincts : {dict(zip(classes, transferts))}"
    )


def _build_monde_arete_relief(relief_a: str, relief_b: str) -> World:
    from sim.model import ecrire_stock_marchandise

    a_id, b_id = 9100, 9101
    pop = 100
    carte = {
        a_id: {"cell_id": a_id, "relief": relief_a},
        b_id: {"cell_id": b_id, "relief": relief_b},
    }
    source = Cell(
        cell_id=a_id, area_km2=0.0, population=0,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    receveuse = Cell(
        cell_id=b_id, area_km2=0.0, population=pop,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, 10000.0)
    adjacency = [{"a": a_id, "b": b_id, "kind": "land", "shared_length_m": 1000.0}]
    return World(cells={a_id: source, b_id: receveuse}, adjacency=adjacency, carte=carte)


def test_goulot_relief_min_commande_capacite():
    """Le bout le plus difficile commande ; sens de lecture invariant."""
    from sim import constants as k

    base = TRADE_CAPACITY_KG_PER_EDGE_PER_TICK
    facteurs = k.facteurs_transport_par_relief()

    t_plaine_plaine = _transfert_vers(_build_monde_arete_relief("plaine", "plaine"), 9101)
    t_plaine_hm = _transfert_vers(_build_monde_arete_relief("plaine", "haute_montagne"), 9101)
    t_hm_hm = _transfert_vers(_build_monde_arete_relief("haute_montagne", "haute_montagne"), 9101)
    t_hm_plaine = _transfert_vers(_build_monde_arete_relief("haute_montagne", "plaine"), 9101)

    cap_plaine_hm = base * min(facteurs["plaine"], facteurs["haute_montagne"])
    cap_hm_hm = base * facteurs["haute_montagne"]
    cap_plaine_plaine = base * facteurs["plaine"]

    assert abs(t_plaine_hm - t_hm_hm) <= TOLERANCE, (
        f"plaine–haute_montagne ({t_plaine_hm}) != haute_montagne–haute_montagne ({t_hm_hm})"
    )
    assert t_plaine_hm < t_plaine_plaine - TOLERANCE, (
        f"plaine–haute_montagne ({t_plaine_hm}) n'est pas < plaine–plaine ({t_plaine_plaine})"
    )
    assert abs(t_plaine_hm - t_hm_plaine) <= TOLERANCE, (
        f"sens inversé : {t_plaine_hm} vs {t_hm_plaine}"
    )
    besoin = 100 * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    assert abs(t_plaine_hm - min(besoin, cap_plaine_hm)) <= TOLERANCE
    assert abs(t_hm_hm - min(besoin, cap_hm_hm)) <= TOLERANCE
    assert abs(t_plaine_plaine - min(besoin, cap_plaine_plaine)) <= TOLERANCE


def test_relief_inconnu_refuse_sur_monde_charge():
    """Relief inconnu sur monde chargé : erreur explicite avec cell_id et valeur."""
    from sim.engine import ReliefInvalideError

    world = _build_monde_arete_relief("plaine", "plaine")
    a_id, b_id = 9100, 9101
    world.carte[b_id]["relief"] = "relief_inexistant_040"

    with pytest.raises(ReliefInvalideError, match=str(a_id)):
        _apply_commerce(world, [0.0])
    with pytest.raises(ReliefInvalideError, match=str(b_id)):
        _apply_commerce(world, [0.0])
    with pytest.raises(ReliefInvalideError, match="relief_inexistant_040"):
        _apply_commerce(world, [0.0])


def test_sans_carte_capacite_transport_inchangee():
    """Sans carte, tick et commerce gardent la capacité de base."""
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    pop = 50
    source = Cell(
        cell_id=9200, area_km2=0.0, population=0,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    receveuse = Cell(
        cell_id=9201, area_km2=0.0, population=pop,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, 500.0)
    world = World(
        cells={9200: source, 9201: receveuse},
        adjacency=[{"a": 9200, "b": 9201, "kind": "land", "shared_length_m": 1000.0}],
    )

    tick(world, random.Random(0))
    _apply_commerce(world, [0.0])
    stock = lire_stock_marchandise(world.cells[9201], MARCHANDISE_NOURRITURE)
    assert stock > 0.0
    assert stock <= TRADE_CAPACITY_KG_PER_EDGE_PER_TICK + TOLERANCE


# --- Migration de famine ---

def _somme_populations(world: World) -> int:
    return sum(c.population for c in world.cells.values())


def _build_monde_migration_trois_cellules() -> World:
    """Affamée (201), voisine en surplus (202), témoin sans arête (203)."""
    from sim import constants as _constantes

    pop = 100
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    affamee = Cell(
        cell_id=201,
        area_km2=0.0,
        population=pop,
        food_stock_kg=0.0,
        hunger_ticks=0,
        food_deficit_kg=besoin,
        migration_remainder=0.0,
    )
    surplus = Cell(
        cell_id=202,
        area_km2=0.0,
        population=pop,
        food_stock_kg=besoin * 3,
        hunger_ticks=0,
        food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    temoin = Cell(
        cell_id=203,
        area_km2=0.0,
        population=pop,
        food_stock_kg=besoin,
        hunger_ticks=0,
        food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    adjacency = [{"a": 201, "b": 202, "kind": "land", "shared_length_m": 1000.0}]
    return World(cells={201: affamee, 202: surplus, 203: temoin}, adjacency=adjacency)


def _penuries_affamee_seule(world: World) -> dict[int, float]:
  from sim.constants import FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
  penuries = {cid: 0.0 for cid in world.cells}
  for cid, cell in world.cells.items():
    if cell.food_stock_kg <= 0 and cell.population > 0:
      penuries[cid] = cell.population * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
  return penuries


def test_conservation_population_migration():
    """La migration déplace sans créer ni détruire d'habitants."""
    from sim.engine import _apply_migration

    world = _build_monde_migration_trois_cellules()
    penuries = _penuries_affamee_seule(world)
    avant = _somme_populations(world)
    _apply_migration(world, penuries)
    apres = _somme_populations(world)
    ecart = abs(apres - avant)
    assert ecart == 0, f"écart de population = {ecart} (attendu 0)"


def test_depart_affame_vers_surplus_temoin_inchange():
    """L'affamée perd, la voisine gagne autant, le témoin ne bouge pas."""
    from sim import constants as _constantes
    from sim.engine import _apply_migration

    world = _build_monde_migration_trois_cellules()
    pop_temoin_avant = world.cells[203].population
    pop_affamee_avant = world.cells[201].population
    pop_surplus_avant = world.cells[202].population
    penuries = _penuries_affamee_seule(world)
    _apply_migration(world, penuries)
    delta_affamee = pop_affamee_avant - world.cells[201].population
    delta_surplus = world.cells[202].population - pop_surplus_avant
    assert delta_affamee > 0, "la cellule affamée devrait perdre des habitants"
    assert delta_affamee == delta_surplus, (
        f"transfert non conservé : -{delta_affamee} vs +{delta_surplus}"
    )
    assert world.cells[203].population == pop_temoin_avant


def test_zero_partant_sans_destination_surplus():
    """Affamée sans voisine en surplus : zéro partant mesuré."""
    from sim.engine import _apply_migration

    affamee = Cell(
        cell_id=301, area_km2=0.0, population=50,
        food_stock_kg=0.0, hunger_ticks=1, food_deficit_kg=100.0,
        migration_remainder=0.0,
    )
    voisine_vide = Cell(
        cell_id=302, area_km2=0.0, population=50,
        food_stock_kg=0.0, hunger_ticks=0, food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    world = World(
        cells={301: affamee, 302: voisine_vide},
        adjacency=[{"a": 301, "b": 302, "kind": "land", "shared_length_m": 1000.0}],
    )
    pop_avant = world.cells[301].population
    _apply_migration(world, {301: 10.0, 302: 0.0})
    assert world.cells[301].population == pop_avant


def test_zero_partant_depuis_cellule_rassasiee():
    """Cellule rassasiée entourée de surplus : zéro partant."""
    from sim.engine import _apply_migration

    pop = 40
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    rassasiee = Cell(
        cell_id=311, area_km2=0.0, population=pop,
        food_stock_kg=besoin, hunger_ticks=0, food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    surplus = Cell(
        cell_id=312, area_km2=0.0, population=pop,
        food_stock_kg=besoin * 5, hunger_ticks=0, food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    world = World(
        cells={311: rassasiee, 312: surplus},
        adjacency=[{"a": 311, "b": 312, "kind": "land", "shared_length_m": 1000.0}],
    )
    pop_avant = world.cells[311].population
    _apply_migration(world, {311: 0.0, 312: 0.0})
    assert world.cells[311].population == pop_avant


def test_pas_immobilite_par_arrondi_migration():
    """Le report de fraction permet un départ en temps dérivé."""
    import math
    from sim import constants as _constantes
    from sim.engine import _apply_migration

    pop = 50
    fraction = _constantes.FRACTION_MIGRANTE_PAR_TICK
    borne = math.ceil(1.0 / (pop * fraction))
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    affamee = Cell(
        cell_id=401, area_km2=0.0, population=pop,
        food_stock_kg=0.0, hunger_ticks=1, food_deficit_kg=besoin,
        migration_remainder=0.0,
    )
    surplus = Cell(
        cell_id=402, area_km2=0.0, population=pop,
        food_stock_kg=besoin * 3, hunger_ticks=0, food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    world = World(
        cells={401: affamee, 402: surplus},
        adjacency=[{"a": 401, "b": 402, "kind": "land", "shared_length_m": 1000.0}],
    )
    ticks_jusqu_au_depart = -1
    for t in range(borne):
        pop_avant = world.cells[401].population
        _apply_migration(world, {401: besoin, 402: 0.0})
        if world.cells[401].population < pop_avant:
            ticks_jusqu_au_depart = t + 1
            break
    assert 0 < ticks_jusqu_au_depart <= borne, (
        f"premier départ au tick {ticks_jusqu_au_depart}, borne dérivée {borne}"
    )


def test_receveuse_ne_renvie_pas_meme_tick():
    """Une cellule qui reçoit des arrivants n'en envoie pas le même tick."""
    from sim.engine import _apply_migration

    pop = 80
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    affamee_a = Cell(
        cell_id=501, area_km2=0.0, population=pop,
        food_stock_kg=0.0, hunger_ticks=1, food_deficit_kg=besoin,
        migration_remainder=0.0,
    )
    affamee_b = Cell(
        cell_id=502, area_km2=0.0, population=pop,
        food_stock_kg=0.0, hunger_ticks=1, food_deficit_kg=besoin,
        migration_remainder=0.0,
    )
    surplus = Cell(
        cell_id=503, area_km2=0.0, population=pop,
        food_stock_kg=besoin * 5, hunger_ticks=0, food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    world = World(
        cells={501: affamee_a, 502: affamee_b, 503: surplus},
        adjacency=[
            {"a": 501, "b": 503, "kind": "land", "shared_length_m": 1000.0},
            {"a": 502, "b": 503, "kind": "land", "shared_length_m": 1000.0},
        ],
    )
    penuries = {501: besoin, 502: besoin, 503: 0.0}
    pops_avant = {cid: c.population for cid, c in world.cells.items()}
    _apply_migration(world, penuries)
    # 503 reçoit : elle ne doit pas avoir perdu de population
    assert world.cells[503].population >= pops_avant[503]
    if world.cells[503].population > pops_avant[503]:
        assert penuries.get(503, 0.0) <= 0.0 or world.cells[503].population == pops_avant[503] + (
            pops_avant[501] - world.cells[501].population
        ) + (pops_avant[502] - world.cells[502].population)


def test_invariance_ordre_aretes_migration():
    """Même micro-monde, ordre d'adjacence inversé : état identique."""
    from sim.engine import _apply_migration

    def _jouer(adjacency: list[dict]) -> dict[int, int]:
        pop = 60
        besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
        a = Cell(
            cell_id=601, area_km2=0.0, population=pop,
            food_stock_kg=0.0, hunger_ticks=1, food_deficit_kg=besoin,
            migration_remainder=0.0,
        )
        b = Cell(
            cell_id=602, area_km2=0.0, population=pop,
            food_stock_kg=besoin * 4, hunger_ticks=0, food_deficit_kg=0.0,
            migration_remainder=0.0,
        )
        c = Cell(
            cell_id=603, area_km2=0.0, population=pop,
            food_stock_kg=besoin * 4, hunger_ticks=0, food_deficit_kg=0.0,
            migration_remainder=0.0,
        )
        world = World(cells={601: a, 602: b, 603: c}, adjacency=adjacency)
        penuries = {601: besoin, 602: 0.0, 603: 0.0}
        _apply_migration(world, penuries)
        return {cid: cell.population for cid, cell in world.cells.items()}

    edges_ab = [
        {"a": 601, "b": 602, "kind": "land", "shared_length_m": 1000.0},
        {"a": 601, "b": 603, "kind": "land", "shared_length_m": 1000.0},
    ]
    edges_ba = list(reversed(edges_ab))
    assert _jouer(edges_ab) == _jouer(edges_ba)


def test_sentinelle_migration_remainder():
    """Sentinelle -1.0 sur Cell() nue ; 0.0 sur monde amorcé."""
    from sim.world import World

    assert Cell(cell_id=1, area_km2=1.0, population=1).migration_remainder == -1.0
    monde = World.charger(0)
    for cell in monde.cells.values():
        assert cell.migration_remainder == 0.0


# --- Capacité dérivée de shared_length_m ---

def _longueurs_arete_monde_reel() -> tuple[float, float, float]:
    """Min, médiane et max des longueurs d'arête entre cellules du monde chargé."""
    import statistics

    monde = World.charger(0)
    longueurs = [
        float(e["shared_length_m"])
        for e in monde.adjacency
        if e["a"] in monde.cells and e["b"] in monde.cells
    ]
    return min(longueurs), statistics.median(longueurs), max(longueurs)


def _transfert_commerce_vers(world: World, receveuse_id: int) -> float:
    from sim.model import lire_stock_marchandise

    stock_avant = lire_stock_marchandise(world.cells[receveuse_id], MARCHANDISE_NOURRITURE)
    stock_avant = stock_avant if stock_avant >= 0 else 0.0
    copie_cells = {
        cid: Cell(
            cell_id=c.cell_id,
            area_km2=c.area_km2,
            population=c.population,
            stocks=dict(c.stocks),
            hunger_ticks=c.hunger_ticks,
            food_deficit_kg=c.food_deficit_kg,
            mortality_remainder=c.mortality_remainder,
        )
        for cid, c in world.cells.items()
    }
    w = World(cells=copie_cells, adjacency=list(world.adjacency))
    from sim.engine import _initialiser_capacite_aretes

    total = [0.0]
    cap = _initialiser_capacite_aretes(w)
    _apply_commerce(w, total, MARCHANDISE_NOURRITURE, cap)
    stock_apres = lire_stock_marchandise(w.cells[receveuse_id], MARCHANDISE_NOURRITURE)
    stock_apres = stock_apres if stock_apres >= 0 else 0.0
    return stock_apres - stock_avant


def _build_monde_longueurs_distinctes(
    longueur_courte: float, longueur_mediane: float, longueur_longue: float,
) -> tuple[World, dict[str, int]]:
    """Source unique, trois receveuses identiques, arêtes de longueurs distinctes."""
    from sim.model import ecrire_stock_marchandise

    from sim import constants as k

    source_id = 9300
    # Chaque receveuse demande plus que la capacité de la plus longue arête : seule la
    # longueur de frontière commande alors son transfert.
    capacite_longue = k.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK * (longueur_longue / k.metres_par_km())
    pop = math.ceil(capacite_longue / FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK) + 1
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    assert besoin > capacite_longue
    stock_source = besoin * 20

    source = Cell(
        cell_id=source_id,
        area_km2=0.0,
        population=0,
        stocks={},
        hunger_ticks=0,
        food_deficit_kg=0.0,
    )
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, stock_source)
    cells = {source_id: source}
    adjacency: list[dict] = []
    receveuses: dict[str, int] = {}
    for idx, (nom, longueur) in enumerate(
        (
            ("courte", longueur_courte),
            ("mediane", longueur_mediane),
            ("longue", longueur_longue),
        )
    ):
        cid = source_id + idx + 1
        receveuses[nom] = cid
        cells[cid] = Cell(
            cell_id=cid,
            area_km2=0.0,
            population=pop,
            stocks={},
            hunger_ticks=0,
            food_deficit_kg=0.0,
        )
        adjacency.append(
            {
                "a": source_id,
                "b": cid,
                "kind": "land",
                "shared_length_m": longueur,
            }
        )
    return World(cells=cells, adjacency=adjacency), receveuses


def test_transferts_proportionnels_aux_longueurs_frontiere():
    """Les transferts suivent le rapport des longueurs de frontière."""
    courte, mediane, longue = _longueurs_arete_monde_reel()
    world, receveuses = _build_monde_longueurs_distinctes(courte, mediane, longue)
    t_court = _transfert_commerce_vers(world, receveuses["courte"])
    t_med = _transfert_commerce_vers(world, receveuses["mediane"])
    t_long = _transfert_commerce_vers(world, receveuses["longue"])

    assert t_court > 0.0 and t_med > t_court + TOLERANCE and t_long > t_med + TOLERANCE

    rapport_tm = t_med / t_court
    rapport_tl = t_long / t_court
    rapport_lm = mediane / courte
    rapport_ll = longue / courte
    assert abs(rapport_tm - rapport_lm) / rapport_lm <= 0.01
    assert abs(rapport_tl - rapport_ll) / rapport_ll <= 0.01


def test_expression_capacite_debit_km_fois_shared_length_m():
    """Le moteur multiplie DEBIT_KG_* et shared_length_m pour la capacité."""
    import ast
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "engine.py"
    texte = source.read_text(encoding="utf-8")
    tree = ast.parse(texte)
    expressions = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_capacite_base_arete_kg":
            corps = ast.get_source_segment(texte, node) or ""
            if (
                "DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK" in corps
                and "shared_length_m" in corps
                and "*" in corps
            ):
                expressions += 1
    assert expressions >= 1, (
        "Aucune expression de capacité DEBIT_KG_* × shared_length_m dans "
        "_capacite_base_arete_kg"
    )


def test_frontiere_ponctuelle_transport_zero():
    """shared_length_m=0 : zéro kg transporté, mesure réelle."""
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    pop = 50
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    source = Cell(
        cell_id=9400, area_km2=0.0, population=0,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    receveuse = Cell(
        cell_id=9401, area_km2=0.0, population=pop,
        stocks={}, hunger_ticks=0, food_deficit_kg=besoin,
    )
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, besoin * 5)
    world = World(
        cells={9400: source, 9401: receveuse},
        adjacency=[{"a": 9400, "b": 9401, "kind": "land", "shared_length_m": 0.0}],
    )
    from sim.engine import _initialiser_capacite_aretes

    total = [0.0]
    cap = _initialiser_capacite_aretes(world)
    _apply_commerce(world, total, MARCHANDISE_NOURRITURE, cap)
    assert total[0] == 0.0
    stock = lire_stock_marchandise(world.cells[9401], MARCHANDISE_NOURRITURE)
    assert stock <= 0.0


def _ticks_survie_cellule_sans_production(debit_kg: float | None = None) -> int:
    """Ticks avant première baisse de population — cellule area_km2=0 nourrie par voisine."""
    import math
    from sim import constants as k
    from sim.model import ecrire_stock_marchandise

    centre_id = 9500
    source_id = 9501
    pop = 1000  # besoin 2000 kg/tick, irréalisable avec capacité plate 200 kg
    besoin = pop * k.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    longueur = 50000.0  # DEBIT×50 km = 10 000 kg/tick en dérivé
    source = Cell(
        cell_id=source_id, area_km2=0.0, population=0,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, besoin * 200)
    centre = Cell(
        cell_id=centre_id, area_km2=0.0, population=pop,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    world = World(
        cells={centre_id: centre, source_id: source},
        adjacency=[
            {"a": source_id, "b": centre_id, "kind": "land", "shared_length_m": longueur},
        ],
    )
    rng = random.Random(0)
    nominal = k.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK
    if debit_kg is not None:
        k.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK = debit_kg
    try:
        borne = math.ceil(1.0 / k.MAX_DEATH_RATE_PER_TICK) + 5
        ticks_survecus = 0
        for _ in range(borne):
            pop_avant = world.cells[centre_id].population
            tick(world, rng)
            if world.cells[centre_id].population < pop_avant:
                break
            ticks_survecus += 1
        return ticks_survecus
    finally:
        k.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK = nominal


def test_cellule_sans_production_survit_avec_capacite_derivee():
    """area_km2=0 : la population tient grâce au commerce dérivé."""
    ticks = _ticks_survie_cellule_sans_production()
    assert ticks >= 5, f"population en baisse trop tôt : {ticks} ticks"


def test_cellule_sans_production_depérit_avec_capacite_plate():
    """Garde : capacité plate injectée en mémoire, la cellule dépérit au premier tick."""
    ticks = _ticks_survie_cellule_sans_production()
    assert ticks >= 5, f"population en baisse trop tôt avec capacité dérivée : {ticks} ticks"
    from sim import constants as _k
    # Remplacer DEBIT par un facteur tel que la capacité dérivée = TRADE_CAPACITY,
    # puis vérifier que la cellule dépérit (la garde est payée)
    nominal_debit = _k.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK
    # TRADE_CAPACITY = 200 ; DEBIT × (50000/1000) = DEBIT×50 = 200 → DEBIT = 4.0
    _k.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK = 4.0
    try:
        ticks_plat = _ticks_survie_cellule_sans_production()
    finally:
        _k.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK = nominal_debit
    assert ticks_plat == 0, (
        f"avec capacité équivalente à la plaque ({ticks_plat}), "
        "la cellule ne devrait pas survivre un tick"
    )
    # Preuve : la contrepartie à capacité plate dépérit plus tôt (0 vs ≥5)
    assert ticks > ticks_plat, (
        f"capacité dérivée ({ticks}) pas > capacité plate ({ticks_plat})"
    )


def test_longueur_frontiere_invalide_refusee():
    """Longueur non numérique sur arête dotée : erreur avec les deux cell_id."""
    import math

    from sim.engine import LongueurFrontiereInvalideError, _initialiser_capacite_aretes
    from sim.model import ecrire_stock_marchandise

    source = Cell(
        cell_id=9600, area_km2=0.0, population=0,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    receveuse = Cell(
        cell_id=9601, area_km2=0.0, population=10,
        stocks={}, hunger_ticks=0, food_deficit_kg=20.0,
    )
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, 500.0)
    world = World(
        cells={9600: source, 9601: receveuse},
        adjacency=[{"a": 9600, "b": 9601, "kind": "land", "shared_length_m": 1000.0}],
    )
    for invalide in ("chaîne", None, float("nan")):
        edge = world.adjacency[0]
        edge["shared_length_m"] = invalide
        with pytest.raises(LongueurFrontiereInvalideError, match="9600"):
            _apply_commerce(world, [0.0], MARCHANDISE_NOURRITURE, _initialiser_capacite_aretes(world))
        with pytest.raises(LongueurFrontiereInvalideError, match="9601"):
            _apply_commerce(world, [0.0], MARCHANDISE_NOURRITURE, _initialiser_capacite_aretes(world))


def test_arete_sans_shared_length_m_repli_capacite_plate():
    """Clé absente : repli plat, pas d'erreur."""
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    pop = 50
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    source = Cell(
        cell_id=9700, area_km2=0.0, population=0,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    receveuse = Cell(
        cell_id=9701, area_km2=0.0, population=pop,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, besoin * 3)
    world = World(
        cells={9700: source, 9701: receveuse},
        adjacency=[{"a": 9700, "b": 9701, "kind": "land"}],
    )
    from sim.engine import _initialiser_capacite_aretes

    total = [0.0]
    cap = _initialiser_capacite_aretes(world)
    _apply_commerce(world, total, MARCHANDISE_NOURRITURE, cap)
    stock = lire_stock_marchandise(world.cells[9701], MARCHANDISE_NOURRITURE)
    assert stock > 0.0
    assert stock <= TRADE_CAPACITY_KG_PER_EDGE_PER_TICK + TOLERANCE
# --- La migration lit le reste du tick ---


def _paniers_monde(world: World) -> dict[int, dict[str, float]]:
    return {cid: dict(c.stocks) for cid, c in world.cells.items()}


def _verifier_sc5_conservation_paniers(
    world: World,
    pops_avant: dict[int, int],
    stocks_avant: dict[int, dict[str, float]],
) -> None:
    pops_apres = {cid: c.population for cid, c in world.cells.items()}
    assert sum(pops_avant.values()) == sum(pops_apres.values())
    assert stocks_avant == _paniers_monde(world)


def _build_monde_source_reste_dest(
    source_id: int,
    dest_id: int,
    pop_source: int,
    pop_dest: int,
    reste_dest: float,
) -> World:
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    source = Cell(
        cell_id=source_id,
        area_km2=0.0,
        population=pop_source,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=pop_source * ration,
        migration_remainder=0.0,
    )
    dest = Cell(
        cell_id=dest_id,
        area_km2=0.0,
        population=pop_dest,
        food_stock_kg=reste_dest,
        hunger_ticks=0,
        food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    return World(
        cells={source_id: source, dest_id: dest},
        adjacency=[
            {"a": source_id, "b": dest_id, "kind": "land", "shared_length_m": 1000.0}
        ],
    )


def test_migration_reste_positif_inferieur_a_ration():
    """Un reste positif inférieur à une ration est une destination."""
    from sim.constants import FRACTION_MIGRANTE_PAR_TICK
    from sim.engine import _apply_migration

    pop_source = 100
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    reste = ration * 0.5
    assert 0.0 < reste < ration

    world = _build_monde_source_reste_dest(701, 702, pop_source, 50, reste)
    penurie = pop_source * ration
    pops_avant = {cid: c.population for cid, c in world.cells.items()}
    stocks_avant = _paniers_monde(world)
    pop_src_avant = world.cells[701].population
    pop_dst_avant = world.cells[702].population

    _apply_migration(world, {701: penurie, 702: 0.0})

    delta_src = pop_src_avant - world.cells[701].population
    delta_dst = world.cells[702].population - pop_dst_avant
    partants_attendus = int(pop_source * FRACTION_MIGRANTE_PAR_TICK)
    assert partants_attendus >= 1
    assert delta_src >= 1
    assert delta_src == delta_dst
    _verifier_sc5_conservation_paniers(world, pops_avant, stocks_avant)


def test_migration_stock_nul_ne_deplace_pas():
    """Stock post-consommation nul : zéro déplacement mesuré."""
    from sim.engine import _apply_migration

    pop_source = 100
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    world = _build_monde_source_reste_dest(711, 712, pop_source, 50, 0.0)
    penurie = pop_source * ration
    pops_avant = {cid: c.population for cid, c in world.cells.items()}
    stocks_avant = _paniers_monde(world)

    _apply_migration(world, {711: penurie, 712: 0.0})

    assert world.cells[711].population == pops_avant[711]
    assert world.cells[712].population == pops_avant[712]
    _verifier_sc5_conservation_paniers(world, pops_avant, stocks_avant)


def test_migration_sentinelle_negative_ne_deplace_pas():
    """Sentinelle négative : zéro déplacement mesuré."""
    from sim.engine import _apply_migration

    pop_source = 100
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    source = Cell(
        cell_id=721,
        area_km2=0.0,
        population=pop_source,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=pop_source * ration,
        migration_remainder=0.0,
    )
    dest = Cell(cell_id=722, area_km2=0.0, population=50)
    world = World(
        cells={721: source, 722: dest},
        adjacency=[{"a": 721, "b": 722, "kind": "land", "shared_length_m": 1000.0}],
    )
    penurie = pop_source * ration
    pops_avant = {cid: c.population for cid, c in world.cells.items()}
    stocks_avant = _paniers_monde(world)

    _apply_migration(world, {721: penurie, 722: 0.0})

    assert world.cells[721].population == pops_avant[721]
    assert world.cells[722].population == pops_avant[722]
    _verifier_sc5_conservation_paniers(world, pops_avant, stocks_avant)


def test_migration_poids_independants_de_la_population_destination():
    """Mêmes stocks, populations distinctes, mêmes poids."""
    from sim.constants import FRACTION_MIGRANTE_PAR_TICK
    from sim.engine import _apply_migration

    pop_source = 200
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    reste = ration * 50
    pop_dest_a = 10
    pop_dest_b = 200
    poids_attendu_a = reste
    poids_attendu_b = reste
    assert poids_attendu_a == poids_attendu_b

    source = Cell(
        cell_id=731,
        area_km2=0.0,
        population=pop_source,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=pop_source * ration,
        migration_remainder=0.0,
    )
    dest_a = Cell(
        cell_id=732,
        area_km2=0.0,
        population=pop_dest_a,
        food_stock_kg=reste,
        hunger_ticks=0,
        food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    dest_b = Cell(
        cell_id=733,
        area_km2=0.0,
        population=pop_dest_b,
        food_stock_kg=reste,
        hunger_ticks=0,
        food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    world = World(
        cells={731: source, 732: dest_a, 733: dest_b},
        adjacency=[
            {"a": 731, "b": 732, "kind": "land", "shared_length_m": 1000.0},
            {"a": 731, "b": 733, "kind": "land", "shared_length_m": 1000.0},
        ],
    )
    penurie = pop_source * ration
    partants = int(pop_source * FRACTION_MIGRANTE_PAR_TICK)
    assert partants >= 2
    repartition_attendue = {732: partants // 2, 733: partants // 2}
    pops_avant = {cid: c.population for cid, c in world.cells.items()}
    stocks_avant = _paniers_monde(world)

    _apply_migration(world, {731: penurie, 732: 0.0, 733: 0.0})

    delta_a = world.cells[732].population - pops_avant[732]
    delta_b = world.cells[733].population - pops_avant[733]
    assert delta_a == repartition_attendue[732]
    assert delta_b == repartition_attendue[733]
    _verifier_sc5_conservation_paniers(world, pops_avant, stocks_avant)


def test_migration_pondération_selon_stock_post_consommation():
    """Répartition selon le rapport des stocks post-consommation."""
    from sim.constants import FRACTION_MIGRANTE_PAR_TICK
    from sim.engine import _apply_migration, _repartir_habitants_proportionnellement

    pop_source = 400
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    reste_a = ration * 3
    reste_b = ration * 1
    partants = int(pop_source * FRACTION_MIGRANTE_PAR_TICK)
    assert partants >= 4
    poids = {742: reste_a, 743: reste_b}
    repartition_attendue = _repartir_habitants_proportionnellement(partants, poids)

    source = Cell(
        cell_id=741,
        area_km2=0.0,
        population=pop_source,
        food_stock_kg=0.0,
        hunger_ticks=1,
        food_deficit_kg=pop_source * ration,
        migration_remainder=0.0,
    )
    dest_a = Cell(
        cell_id=742,
        area_km2=0.0,
        population=60,
        food_stock_kg=reste_a,
        hunger_ticks=0,
        food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    dest_b = Cell(
        cell_id=743,
        area_km2=0.0,
        population=120,
        food_stock_kg=reste_b,
        hunger_ticks=0,
        food_deficit_kg=0.0,
        migration_remainder=0.0,
    )
    world = World(
        cells={741: source, 742: dest_a, 743: dest_b},
        adjacency=[
            {"a": 741, "b": 742, "kind": "land", "shared_length_m": 1000.0},
            {"a": 741, "b": 743, "kind": "land", "shared_length_m": 1000.0},
        ],
    )
    pops_avant = {cid: c.population for cid, c in world.cells.items()}
    stocks_avant = _paniers_monde(world)

    _apply_migration(world, {741: pop_source * ration, 742: 0.0, 743: 0.0})

    delta_a = world.cells[742].population - pops_avant[742]
    delta_b = world.cells[743].population - pops_avant[743]
    assert delta_a == repartition_attendue[742]
    assert delta_b == repartition_attendue[743]
    _verifier_sc5_conservation_paniers(world, pops_avant, stocks_avant)


def test_migration_invariance_ordre_aretes_reste_positif():
    """Inverser l'ordre des arêtes donne le même état."""
    from sim.engine import _apply_migration

    def _jouer(adjacency: list[dict]) -> dict[int, int]:
        pop_source = 200
        ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
        reste = ration * 2
        source = Cell(
            cell_id=751,
            area_km2=0.0,
            population=pop_source,
            food_stock_kg=0.0,
            hunger_ticks=1,
            food_deficit_kg=pop_source * ration,
            migration_remainder=0.0,
        )
        dest_a = Cell(
            cell_id=752,
            area_km2=0.0,
            population=30,
            food_stock_kg=reste,
            hunger_ticks=0,
            food_deficit_kg=0.0,
            migration_remainder=0.0,
        )
        dest_b = Cell(
            cell_id=753,
            area_km2=0.0,
            population=80,
            food_stock_kg=reste,
            hunger_ticks=0,
            food_deficit_kg=0.0,
            migration_remainder=0.0,
        )
        world = World(cells={751: source, 752: dest_a, 753: dest_b}, adjacency=adjacency)
        _apply_migration(world, {751: pop_source * ration, 752: 0.0, 753: 0.0})
        return {cid: cell.population for cid, cell in world.cells.items()}

    edges_ab = [
        {"a": 751, "b": 752, "kind": "land", "shared_length_m": 1000.0},
        {"a": 751, "b": 753, "kind": "land", "shared_length_m": 1000.0},
    ]
    assert _jouer(edges_ab) == _jouer(list(reversed(edges_ab)))


# --- La mer est un port commun ---

_NOEUD_MER = -1


def _compter_aretes_maritimes_carte(carte_doc: dict) -> int:
    """Dénominateur indépendant : arêtes dont exactement un bout est une cellule."""
    ids = {c["cell_id"] for c in carte_doc["cellules"]}
    compte = 0
    for edge in carte_doc["adjacence"]:
        a_in = edge["a"] in ids
        b_in = edge["b"] in ids
        if a_in != b_in:
            compte += 1
    return compte


def _monde_maritime_deux_ports(
    stock_source: float,
    stock_receveur: float,
    pop_receveur: int,
    longueur_m: float = 5000.0,
) -> World:
    """Deux cellules côtières sans arête terrestre entre elles."""
    from sim.model import ecrire_stock_marchandise

    source_id, receveur_id = 8001, 8002
    source = Cell(
        cell_id=source_id, area_km2=0.0, population=0,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    receveur = Cell(
        cell_id=receveur_id, area_km2=0.0, population=pop_receveur,
        stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
    )
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, stock_source)
    ecrire_stock_marchandise(receveur, MARCHANDISE_NOURRITURE, stock_receveur)
    adjacency = [
        {"a": source_id, "b": _NOEUD_MER, "kind": "land-sea", "shared_length_m": longueur_m},
        {"a": receveur_id, "b": _NOEUD_MER, "kind": "land-sea", "shared_length_m": longueur_m},
    ]
    return World(cells={source_id: source, receveur_id: receveur}, adjacency=adjacency)


def test_aretes_maritimes_derivees_de_la_carte():
    """Le moteur traite autant d'arêtes maritimes que la carte en porte."""
    from sim.engine import _aretes_maritimes_du_monde

    carte = World.lire_carte()
    monde = World.charger(0, carte_doc=carte)
    attendu = _compter_aretes_maritimes_carte(carte)
    total_aretes = len(carte["adjacence"])
    assert attendu > 0, "échantillon vide : aucune arête maritime dans la carte"
    assert len(_aretes_maritimes_du_monde(monde)) == attendu
    assert attendu <= total_aretes


def test_pas_de_kind_litteral_dans_engine():
    """Aucun nom de kind en littéral de comparaison dans engine.py."""
    import pathlib

    texte = (pathlib.Path(__file__).parent.parent / "engine.py").read_text(encoding="utf-8")
    assert "land-sea" not in texte
    assert "land-land" not in texte


def test_port_surplus_expedie_port_manque_debarque():
    """Surplus expédie vers le bassin ; manque puise au tick suivant."""
    from sim.model import lire_stock_marchandise
    from sim.world import lire_stock_mer, ecrire_stock_mer

    pop = 50
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    world = _monde_maritime_deux_ports(besoin * 2, 0.0, pop)
    source_id, receveur_id = 8001, 8002
    stock_source_avant = lire_stock_marchandise(world.cells[source_id], MARCHANDISE_NOURRITURE)
    bassin_avant = lire_stock_mer(world, MARCHANDISE_NOURRITURE)

    _apply_commerce(world, [0.0])

    stock_source_apres = lire_stock_marchandise(world.cells[source_id], MARCHANDISE_NOURRITURE)
    bassin_apres = lire_stock_mer(world, MARCHANDISE_NOURRITURE)
    delta_source = stock_source_avant - stock_source_apres
    delta_bassin = bassin_apres - (bassin_avant if bassin_avant >= 0 else 0.0)
    assert delta_source > 0.0
    assert abs(delta_source - delta_bassin) <= TOLERANCE

    stock_receveur_avant = lire_stock_marchandise(world.cells[receveur_id], MARCHANDISE_NOURRITURE)
    bassin_avant_t2 = lire_stock_mer(world, MARCHANDISE_NOURRITURE)
    _apply_commerce(world, [0.0])
    stock_receveur_apres = lire_stock_marchandise(world.cells[receveur_id], MARCHANDISE_NOURRITURE)
    bassin_apres_t2 = lire_stock_mer(world, MARCHANDISE_NOURRITURE)
    delta_receveur = stock_receveur_apres - stock_receveur_avant
    delta_bassin_t2 = (bassin_avant_t2 if bassin_avant_t2 >= 0 else 0.0) - (
        bassin_apres_t2 if bassin_apres_t2 >= 0 else 0.0
    )
    assert delta_receveur > 0.0
    assert abs(delta_receveur - delta_bassin_t2) <= TOLERANCE


def test_grain_embarque_t_non_debarque_t():
    """Ce qui embarque à t n'est pas débarqué avant t+1."""
    from sim.model import lire_stock_marchandise
    from sim.world import ecrire_stock_mer

    pop = 50
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    world = _monde_maritime_deux_ports(besoin * 3, 0.0, pop)
    receveur_id = 8002
    ecrire_stock_mer(world, MARCHANDISE_NOURRITURE, 0.0)

    _apply_commerce(world, [0.0])
    stock_tick1 = lire_stock_marchandise(world.cells[receveur_id], MARCHANDISE_NOURRITURE)
    assert stock_tick1 == 0.0

    _apply_commerce(world, [0.0])
    stock_tick2 = lire_stock_marchandise(world.cells[receveur_id], MARCHANDISE_NOURRITURE)
    assert stock_tick2 > 0.0


def _masse_totale_avec_bassin(world: World) -> float:
    from sim.model import lire_stock_marchandise
    from sim.world import lire_stock_mer

    total = sum(
        max(0.0, lire_stock_marchandise(c, MARCHANDISE_NOURRITURE))
        for c in world.cells.values()
    )
    bassin = lire_stock_mer(world, MARCHANDISE_NOURRITURE)
    if bassin >= 0:
        total += bassin
    return total


def test_conservation_masse_avec_bassin():
    """Masse conservée, cellules + bassin, à chaque tick commerce."""
    pop = 50
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    world = _monde_maritime_deux_ports(besoin * 2, 0.0, pop)
    masse_avant = _masse_totale_avec_bassin(world)
    for _ in range(3):
        _apply_commerce(world, [0.0])
        masse_apres = _masse_totale_avec_bassin(world)
        assert abs(masse_apres - masse_avant) <= TOLERANCE


def _cellules_sans_voisin_terrestre_mais_maritimes(carte_doc: dict) -> set[int]:
    ids = {c["cell_id"] for c in carte_doc["cellules"]}
    deg_terre = {cid: 0 for cid in ids}
    a_mer = set()
    for edge in carte_doc["adjacence"]:
        a_in = edge["a"] in ids
        b_in = edge["b"] in ids
        if a_in and b_in:
            deg_terre[edge["a"]] += 1
            deg_terre[edge["b"]] += 1
        elif a_in or b_in:
            cid = edge["a"] if a_in else edge["b"]
            a_mer.add(cid)
    return {cid for cid in ids if deg_terre[cid] == 0 and cid in a_mer}


def test_cellules_hermetiques_ont_capacite_quai():
    """Cellules sans voisin terrestre mais avec mer : quai > 0 sauf façade nulle."""
    from sim.engine import _capacite_quai_cellule_kg, _aretes_maritimes_du_monde

    carte = World.lire_carte()
    ensemble = _cellules_sans_voisin_terrestre_mais_maritimes(carte)
    assert len(ensemble) > 0, "échantillon vide"
    monde = World.charger(0, carte_doc=carte)
    aretes = _aretes_maritimes_du_monde(monde)
    par_cellule: dict[int, list] = {}
    for cell_id, noeud, edge in aretes:
        par_cellule.setdefault(cell_id, []).append((cell_id, noeud, edge))
    zero_mesure = 0
    positifs = 0
    for cid in sorted(ensemble):
        cap = _capacite_quai_cellule_kg(monde, cid, par_cellule.get(cid, []))
        if cap == 0.0:
            zero_mesure += 1
        else:
            positifs += 1
            assert cap > 0.0
    assert positifs + zero_mesure == len(ensemble)
    assert positifs > 0


def _longueurs_facade_maritime_carte() -> tuple[float, float, float]:
    import statistics

    carte = World.lire_carte()
    ids = {c["cell_id"] for c in carte["cellules"]}
    longueurs = sorted(
        float(e["shared_length_m"])
        for e in carte["adjacence"]
        if (e["a"] in ids) != (e["b"] in ids)
        and "shared_length_m" in e
    )
    return min(longueurs), statistics.median(longueurs), max(longueurs)


def test_debarquement_proportionnel_aux_facades():
    """Débarquement dans le rapport des longueurs de façade."""
    from sim import constants as k
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise
    from sim.world import ecrire_stock_mer

    courte, mediane, longue = _longueurs_facade_maritime_carte()
    cap_longue = k.debit_maritime_kg_par_km() * (longue / k.metres_par_km())
    # Besoin supérieur à toute capacité de quai : seule la façade borne le débit.
    pop = int(cap_longue / FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK) + 1
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    bassin_stock = cap_longue * len((courte, mediane, longue)) * 10
    source_id = 8100
    cells = {}
    adjacency = []
    for idx, (nom, longueur) in enumerate(
        (("c", courte), ("m", mediane), ("l", longue))
    ):
        cid = source_id + idx + 1
        cells[cid] = Cell(
            cell_id=cid, area_km2=0.0, population=pop,
            stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
        )
        adjacency.append(
            {"a": cid, "b": _NOEUD_MER, "kind": "land-sea", "shared_length_m": longueur},
        )
    world = World(cells=cells, adjacency=adjacency)
    ecrire_stock_mer(world, MARCHANDISE_NOURRITURE, bassin_stock)
    _apply_commerce(world, [0.0])
    debars = []
    for cid in sorted(cells):
        stock = lire_stock_marchandise(world.cells[cid], MARCHANDISE_NOURRITURE)
        debars.append(stock if stock >= 0 else 0.0)
    assert debars[0] > 0.0 and debars[2] > debars[1] > debars[0]
    rapport_tm = debars[1] / debars[0]
    rapport_lm = debars[2] / debars[0]
    assert abs(rapport_tm - mediane / courte) / (mediane / courte) <= 0.05
    assert abs(rapport_lm - longue / courte) / (longue / courte) <= 0.05


def test_relief_compose_capacite_quai_sans_second_jeu():
    """Relief compose la capacité de quai ; pas de second jeu de facteurs."""
    import ast
    from pathlib import Path
    from sim import constants as k
    from sim.engine import _capacite_quai_cellule_kg

    carte_doc = World.lire_carte()
    ids = {c["cell_id"] for c in carte_doc["cellules"]}
    reliefs_presents = {
        c["relief"] for c in carte_doc["cellules"] if c.get("relief") is not None
    }
    attendues = set(k.facteurs_transport_par_relief())
    manquantes = attendues - reliefs_presents
    assert not manquantes, f"classes de relief absentes : {sorted(manquantes)}"

    facteurs = k.facteurs_transport_par_relief()
    classes = sorted(attendues, key=lambda r: facteurs[r], reverse=True)
    relief_a, relief_b = classes[0], classes[-1]
    longueur = 5000.0
    cell_a, cell_b = 8201, 8202
    carte = {
        cell_a: {"cell_id": cell_a, "relief": relief_a},
        cell_b: {"cell_id": cell_b, "relief": relief_b},
    }
    edge_tpl = {"b": _NOEUD_MER, "kind": "land-sea", "shared_length_m": longueur}
    world = World(
        cells={
            cell_a: Cell(cell_id=cell_a, area_km2=0.0, population=0, stocks={}),
            cell_b: Cell(cell_id=cell_b, area_km2=0.0, population=0, stocks={}),
        },
        adjacency=[
            {"a": cell_a, **edge_tpl},
            {"a": cell_b, **edge_tpl},
        ],
        carte=carte,
    )
    aretes_a = [(cell_a, _NOEUD_MER, world.adjacency[0])]
    aretes_b = [(cell_b, _NOEUD_MER, world.adjacency[1])]
    cap_a = _capacite_quai_cellule_kg(world, cell_a, aretes_a)
    cap_b = _capacite_quai_cellule_kg(world, cell_b, aretes_b)
    assert cap_a > cap_b + TOLERANCE

    sim_dir = Path(__file__).resolve().parents[1]
    definitions = []
    for py_file in sim_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == "facteurs_transport_par_relief":
                definitions.append(py_file.name)
    assert definitions == ["constants.py"]


def test_refus_longueur_facade_maritime_invalide():
    """Longueur non numérique : erreur nommant cellule et nœud mer."""
    import math
    from sim.engine import LongueurFacadeMaritimeInvalideError

    cell_id = 8301
    world = World(
        cells={cell_id: Cell(cell_id=cell_id, area_km2=0.0, population=0, stocks={})},
        adjacency=[{"a": cell_id, "b": _NOEUD_MER, "kind": "land-sea", "shared_length_m": 1000.0}],
    )
    for invalide in ("texte", None, float("nan")):
        world.adjacency[0]["shared_length_m"] = invalide
        with pytest.raises(LongueurFacadeMaritimeInvalideError, match=str(cell_id)):
            _apply_commerce(world, [0.0])
        with pytest.raises(LongueurFacadeMaritimeInvalideError, match=str(_NOEUD_MER)):
            _apply_commerce(world, [0.0])


def test_refus_longueur_facade_maritime_absente():
    """Longueur absente : erreur, pas de repli terrestre."""
    from sim.engine import LongueurFacadeMaritimeInvalideError

    cell_id = 8302
    world = World(
        cells={cell_id: Cell(cell_id=cell_id, area_km2=0.0, population=0, stocks={})},
        adjacency=[{"a": cell_id, "b": _NOEUD_MER, "kind": "land-sea"}],
    )
    with pytest.raises(LongueurFacadeMaritimeInvalideError, match=str(cell_id)):
        _apply_commerce(world, [0.0])


def test_refus_noeuds_mer_multiples():
    """Plusieurs nœuds hors monde : erreur nommant les identifiants."""
    from sim.engine import NoeudsMerMultiplesError

    cell_id = 8303
    world = World(
        cells={cell_id: Cell(cell_id=cell_id, area_km2=0.0, population=0, stocks={})},
        adjacency=[
            {"a": cell_id, "b": -1, "kind": "land-sea", "shared_length_m": 1000.0},
            {"a": cell_id, "b": -2, "kind": "land-sea", "shared_length_m": 1000.0},
        ],
    )
    with pytest.raises(NoeudsMerMultiplesError, match="-1"):
        _apply_commerce(world, [0.0])
    with pytest.raises(NoeudsMerMultiplesError, match="-2"):
        _apply_commerce(world, [0.0])


def test_refus_kinds_maritimes_multiples():
    """Plusieurs kind sur arêtes maritimes : erreur nommant les valeurs."""
    from sim.engine import KindsMaritimesMultiplesError

    a_id, b_id = 8304, 8305
    world = World(
        cells={
            a_id: Cell(cell_id=a_id, area_km2=0.0, population=0, stocks={}),
            b_id: Cell(cell_id=b_id, area_km2=0.0, population=0, stocks={}),
        },
        adjacency=[
            {"a": a_id, "b": _NOEUD_MER, "kind": "land-sea", "shared_length_m": 1000.0},
            {"a": b_id, "b": _NOEUD_MER, "kind": "autre-kind", "shared_length_m": 1000.0},
        ],
    )
    with pytest.raises(KindsMaritimesMultiplesError, match="land-sea"):
        _apply_commerce(world, [0.0])
    with pytest.raises(KindsMaritimesMultiplesError, match="autre-kind"):
        _apply_commerce(world, [0.0])


def test_monde_sans_stocks_mer_inchange():
    """Sans stocks_mer : tick commerce identique au comportement terrestre."""
    pop = 50
    besoin = pop * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    adjacency = [{"a": 8401, "b": 8402, "kind": "land", "shared_length_m": 5000.0}]

    def _monde(avec_mer: bool) -> World:
        source = Cell(
            cell_id=8401, area_km2=0.0, population=0,
            food_stock_kg=besoin, hunger_ticks=0, food_deficit_kg=0.0,
        )
        receveur = Cell(
            cell_id=8402, area_km2=0.0, population=pop,
            food_stock_kg=0.0, hunger_ticks=0, food_deficit_kg=besoin,
        )
        world = World(cells={8401: source, 8402: receveur}, adjacency=adjacency)
        if not avec_mer:
            del world.stocks_mer
        return world

    w1 = _monde(avec_mer=True)
    w2 = _monde(avec_mer=False)
    total1, total2 = [0.0], [0.0]
    _apply_commerce(w1, total1)
    _apply_commerce(w2, total2)
    assert w1.cells[8401].food_stock_kg == w2.cells[8401].food_stock_kg
    assert w1.cells[8402].food_stock_kg == w2.cells[8402].food_stock_kg
    assert total1[0] == total2[0]


def test_refus_maritimes_compteur_mutations():
    """Chaque cas de refus est essayé ; le compteur dérive des mutations."""
    from sim.engine import (
        KindsMaritimesMultiplesError,
        LongueurFacadeMaritimeInvalideError,
        NoeudsMerMultiplesError,
    )

    refus = 0
    cell_id = 8310
    for invalide in ("texte", None, float("nan")):
        monde = World(
            cells={cell_id: Cell(cell_id=cell_id, area_km2=0.0, population=0, stocks={})},
            adjacency=[{"a": cell_id, "b": _NOEUD_MER, "kind": "land-sea", "shared_length_m": invalide}],
        )
        with pytest.raises(LongueurFacadeMaritimeInvalideError):
            _apply_commerce(monde, [0.0])
        refus += 1

    monde_absent = World(
        cells={cell_id: Cell(cell_id=cell_id, area_km2=0.0, population=0, stocks={})},
        adjacency=[{"a": cell_id, "b": _NOEUD_MER, "kind": "land-sea"}],
    )
    with pytest.raises(LongueurFacadeMaritimeInvalideError):
        _apply_commerce(monde_absent, [0.0])
    refus += 1

    monde_noeuds = World(
        cells={cell_id: Cell(cell_id=cell_id, area_km2=0.0, population=0, stocks={})},
        adjacency=[
            {"a": cell_id, "b": -1, "kind": "land-sea", "shared_length_m": 1000.0},
            {"a": cell_id, "b": -2, "kind": "land-sea", "shared_length_m": 1000.0},
        ],
    )
    with pytest.raises(NoeudsMerMultiplesError):
        _apply_commerce(monde_noeuds, [0.0])
    refus += 1

    monde_kinds = World(
        cells={
            8311: Cell(cell_id=8311, area_km2=0.0, population=0, stocks={}),
            8312: Cell(cell_id=8312, area_km2=0.0, population=0, stocks={}),
        },
        adjacency=[
            {"a": 8311, "b": _NOEUD_MER, "kind": "land-sea", "shared_length_m": 1000.0},
            {"a": 8312, "b": _NOEUD_MER, "kind": "autre-kind", "shared_length_m": 1000.0},
        ],
    )
    with pytest.raises(KindsMaritimesMultiplesError):
        _apply_commerce(monde_kinds, [0.0])
    refus += 1

    assert refus == 6


def _kg_transportes_sim(ticks: int, seed: int, sans_mer: bool = False) -> float:
    import random
    from sim import constants as k

    monde = World.charger(seed)
    if sans_mer:
        del monde.stocks_mer
    rng = random.Random(seed)
    total = 0.0
    for numero in range(ticks):
        total += tick(monde, rng, numero_tick=numero)
    return total


def test_kg_transportes_augmente_avec_mer():
    """Le monde réel transporte davantage qu'un monde sans bassin."""
    from sim.constants import DEFAULT_CLI_SEED, DEFAULT_CLI_TICKS

    kg_avec = _kg_transportes_sim(DEFAULT_CLI_TICKS, DEFAULT_CLI_SEED, sans_mer=False)
    kg_sans = _kg_transportes_sim(DEFAULT_CLI_TICKS, DEFAULT_CLI_SEED, sans_mer=True)
    assert kg_avec > kg_sans


def test_debit_maritime_via_fonction_pas_constante_dans_engine():
    """DEBIT_KG_PAR_KM_DE_COTE_PAR_TICK absent des lectures directes du moteur."""
    import ast
    from pathlib import Path

    engine_file = Path(__file__).parent.parent / "engine.py"
    tree = ast.parse(engine_file.read_text(encoding="utf-8"), filename=str(engine_file))
    import sim.constants as _k

    numeriques = {
        nom for nom in dir(_k)
        if nom.isupper() and isinstance(getattr(_k, nom), (int, float))
    }
    lues = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and node.attr in numeriques
        and not isinstance(node.ctx, ast.Store)
    }
    assert len(lues) > 0
    assert "DEBIT_KG_PAR_KM_DE_COTE_PAR_TICK" not in lues
    appels = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "_constantes"
    }
    assert "debit_maritime_kg_par_km" in appels


def test_bassin_jamais_ecrit_est_sentinelle_pas_zero():
    """Un bassin vide n'est pas un stock à zéro : la sentinelle -1 se déclare."""
    from sim.world import ecrire_stock_mer, lire_stock_mer

    world = World(cells={}, adjacency=[])
    assert lire_stock_mer(world, MARCHANDISE_NOURRITURE) == -1.0
    ecrire_stock_mer(world, MARCHANDISE_NOURRITURE, 0.0)
    assert lire_stock_mer(world, MARCHANDISE_NOURRITURE) == 0.0
    assert lire_stock_mer(world, MARCHANDISE_NOURRITURE) != -1.0
    assert lire_stock_mer(world, "minerai-inconnu") == -1.0


# Migration maritime : les îles sans route terrestre peuvent être quittées.
def _monde_migration_mer(stocks, aretes):
    import math
    from sim import constants as c
    population = math.ceil(12 / c.FRACTION_MIGRANTE_PAR_TICK)
    return World({cid: Cell(cid, 1.0, population, food_stock_kg=stock,
                           migration_remainder=0.0) for cid, stock in stocks.items()}, aretes)


def test_migration_mer_proportions_conservation_et_ordre():
    import copy
    from sim.engine import _apply_migration
    from sim import constants as c
    aretes = [{'a': cid, 'b': -100, 'kind': 'bassin'} for cid in (1, 2, 3)]
    a = _monde_migration_mer({1: 0, 2: 10, 3: 30}, aretes)
    b = copy.deepcopy(a)
    b.cells = dict(reversed(list(b.cells.items())))
    b.adjacency.reverse()
    avant = copy.deepcopy(a.to_dict())
    a.stocks_mer = {'nourriture': 29.0}
    b.stocks_mer = dict(a.stocks_mer)
    population = a.cells[1].population
    partants = int(population * c.FRACTION_MIGRANTE_PAR_TICK)
    for world in (a, b):
        _apply_migration(world, {1: 1.0})
    assert a.cells[1].population == population - partants
    assert a.cells[2].population == population + partants // 4
    assert a.cells[3].population == population + partants - partants // 4
    assert sum(cell.population for cell in a.cells.values()) == population * len(a.cells)
    assert a.to_dict() == b.to_dict()
    assert a.stocks_mer == b.stocks_mer == {'nourriture': 29.0}
    for cid, cell in a.to_dict()['cells'].items():
        for champ, valeur in cell.items():
            if champ not in ('population', 'migration_remainder'):
                assert valeur == avant['cells'][cid][champ]


def test_migration_mer_terre_presente_interdit_repli():
    from sim.engine import _apply_migration
    world = _monde_migration_mer({1: 0, 2: 0, 3: 30}, [
        {'a': 1, 'b': 2}, {'a': 1, 'b': -100}, {'a': 3, 'b': -100}])
    avant = [c.population for c in world.cells.values()]
    for _ in range(5):
        _apply_migration(world, {1: 1.0})
    assert [c.population for c in world.cells.values()] == avant


def test_migration_mer_atomicite_arrivee_bloque_depart_terrestre():
    from sim.engine import _apply_migration
    world = _monde_migration_mer({1: 0, 2: 1, 3: 30}, [
        {'a': 1, 'b': -100}, {'a': 2, 'b': -100}, {'a': 2, 'b': 3}])
    population = world.cells[1].population
    _apply_migration(world, {1: 1.0, 2: 1.0})
    assert world.cells[1].population < population
    assert world.cells[2].population > population
    assert world.cells[3].population == population
    assert sum(c.population for c in world.cells.values()) == population * len(world.cells)


@pytest.mark.parametrize('aretes,stocks', [([], {1: 0}),
    ([{'a': 1, 'b': -100}], {1: 1}),
    ([{'a': 1, 'b': -100}, {'a': 2, 'b': -100}], {1: 0, 2: 0})])
def test_migration_mer_sans_autre_port_en_surplus(aretes, stocks):
    from sim.engine import _apply_migration
    world = _monde_migration_mer(stocks, aretes)
    avant = [c.population for c in world.cells.values()]
    _apply_migration(world, {1: 1.0})
    assert [c.population for c in world.cells.values()] == avant


@pytest.mark.parametrize('second,erreur', [
    ({'a': 2, 'b': -101, 'kind': 'mer'}, 'NoeudsMerMultiplesError'),
    ({'a': 2, 'b': -100, 'kind': 'autre'}, 'KindsMaritimesMultiplesError')])
def test_migration_mer_refus_avant_toute_mutation(second, erreur):
    import copy
    from sim import engine
    world = _monde_migration_mer({1: 0, 2: 30}, [{'a': 1, 'b': -100, 'kind': 'mer'}, second])
    world.stocks_mer = {'nourriture': 42.0}
    avant = copy.deepcopy(vars(world))
    with pytest.raises(getattr(engine, erreur)):
        engine._apply_migration(world, {1: 1.0})
    assert vars(world) == avant


def test_migration_mer_determinisme_trente_ticks():
    import json
    from sim.__main__ import run
    assert json.dumps(run(30, 0), sort_keys=True) == json.dumps(run(30, 0), sort_keys=True)


def test_index_aretes_premiere_entree_repli_et_tick_suivant(monkeypatch):
    from sim import engine
    from sim.tests.test_determinisme import _REFERENCE_TICK_331

    monde = World(cells={i: Cell(cell_id=i, area_km2=1, population=0,
                                food_stock_kg=0) for i in range(1, 5)}, adjacency=[
        {"a": 1, "b": 2, "shared_length_m": 1000},
        {"a": 2, "b": 1, "shared_length_m": 5000},
        {"a": 2, "b": 3},
    ])
    anciennes = {}
    exec(_REFERENCE_TICK_331["engine"], engine.__dict__, anciennes)
    paires = [(1, 2), (2, 1), (1, 3), (2, 3)]
    index = engine._index_aretes(monde)
    for a, b in paires:
        assert engine._arete_adjacence(monde, a, b, index) is anciennes["_arete_adjacence"](monde, a, b)
    assert engine._arete_adjacence(monde, 1, 2, index) is monde.adjacency[0]
    assert engine._arete_adjacence(monde, 1, 3, index) is None
    capacites = [engine._capacite_transport_arete_kg(monde, a, b) for a, b in paires]
    assert capacites == [engine._capacite_transport_arete_kg(monde, a, b, index)
                        for a, b in paires]
    initialisees = engine._initialiser_capacite_aretes(monde)
    with monkeypatch.context() as ctx:
        for nom in ("_arete_adjacence", "_capacite_base_arete_kg",
                    "_capacite_transport_arete_kg", "_initialiser_capacite_aretes"):
            ctx.setattr(engine, nom, anciennes[nom])
        assert capacites == [engine._capacite_transport_arete_kg(monde, a, b) for a, b in paires]
        assert initialisees == engine._initialiser_capacite_aretes(monde)
    assert capacites[2:] == [TRADE_CAPACITY_KG_PER_EDGE_PER_TICK] * 2
    dernier = World(cells=monde.cells, adjacency=[monde.adjacency[1]])
    assert engine._capacite_transport_arete_kg(dernier, 1, 2) != capacites[0]

    construire, vus = engine._index_aretes, []

    def observer(world):
        resultat = construire(world)
        vus.append(resultat)
        return resultat

    monkeypatch.setattr(engine, "_index_aretes", observer)
    rng = random.Random(0)
    engine.tick(monde, rng, numero_tick=0)
    nouvelle = {"a": 3, "b": 4, "shared_length_m": 2000}
    monde.adjacency.append(nouvelle)
    engine.tick(monde, rng, numero_tick=1)
    assert len(vus) == 2
    assert (3, 4) not in vus[0] and vus[1][3, 4] is nouvelle
    print(f"paires comparées={len(paires)} index reconstruits={len(vus)}")


def _monde_routes():
    return World(cells={i: Cell(cell_id=i, area_km2=0, population=0,
                                food_stock_kg=0) for i in (1, 2, 3)}, adjacency=[
        {"a": 1, "b": 2, "shared_length_m": 1000}, {"a": 2, "b": 3}])


def _rue_route(porte=2, largeur=4, chantier=False, identifiant=0):
    from sim.plan import Rue
    return Rue(identifiant, [(0, 0), (6.5, 0)], largeur, chantier,
               1 if chantier else 0, 13 if chantier else 0, 0, porte)


@pytest.mark.parametrize("longueur", [1000, None, 0])
@pytest.mark.parametrize("relief", [None, "plaine", "montagne"])
@pytest.mark.parametrize("cas,largeurs", [("locale", 0), ("chantier", 0), ("autre", 0),
                                         ("simple", 4), ("plusieurs", 7), ("deux_bouts", 8)])
def test_routes_commerciales_capacites(longueur, relief, cas, largeurs, monkeypatch):
    from sim import engine, constants as k, plan
    monde = _monde_routes()
    assert len(monde.cells) >= 3 and len(monde.adjacency) >= 2
    if longueur is None:
        del monde.adjacency[0]["shared_length_m"]
    else:
        monde.adjacency[0]["shared_length_m"] = longueur
    if relief:
        monde.carte = {i: {"relief": relief if i == 2 else "plaine"} for i in monde.cells}
    base = engine._capacite_transport_arete_kg(monde, 1, 2)
    autre = engine._capacite_transport_arete_kg(monde, 2, 3)
    monde.plans[1].rues = [_rue_route(None if cas == "locale" else 3 if cas == "autre" else 2,
                                    chantier=cas == "chantier")]
    if cas == "plusieurs":
        monde.plans[1].rues.append(_rue_route(largeur=3, identifiant=1))
    if cas == "deux_bouts":
        monde.plans[2].rues = [_rue_route(porte=1)]
    apport = 5000 * k.TICK_DURATION_DAYS * largeurs * (0.3 if relief == "montagne" else 1)
    def controler(attendu):
        for a, b in ((1, 2), (2, 1)):
            for index in (None, engine._index_aretes(monde)):
                assert engine._capacite_transport_arete_kg(monde, a, b, index) == attendu
        assert engine._capacite_transport_arete_kg(monde, 2, 3).hex() == autre.hex()
    controler(base + apport)
    if apport:
        with monkeypatch.context() as sonde:
            sonde.setattr(k, "DEBIT_ROUTE_KG_PAR_M_PAR_TICK", k.DEBIT_ROUTE_KG_PAR_M_PAR_TICK * 2)
            controler(base + 2 * apport)
            with pytest.raises(AssertionError):
                controler(base + apport)
        with monkeypatch.context() as sonde:
            sonde.setattr(plan, "apport_routes_arete_kg", lambda *args: 0.0)
            with pytest.raises(AssertionError):
                controler(base + apport)
        monde.adjacency[0]["shared_length_m"] = "invalide"
        with pytest.raises(engine.LongueurFrontiereInvalideError):
            controler(base + apport)
        monde.adjacency[0]["shared_length_m"] = 0
        monde.carte = {i: {"relief": "invalide"} for i in monde.cells}
        with pytest.raises(engine.ReliefInvalideError):
            controler(base + apport)


@pytest.mark.parametrize("variante", ["vide", "locale", "chantier", "sans_plans"])
@pytest.mark.parametrize("longueur", [1000, None, 0])
@pytest.mark.parametrize("relief", [None, "plaine", "montagne", "haute_montagne"])
def test_routes_commerciales_reference(variante, longueur, relief, monkeypatch):
    from sim import engine
    from sim.tests.test_determinisme import _REFERENCE_TICK_331
    monde = _monde_routes()
    monde.adjacency.insert(1, {"a": 2, "b": 1, "shared_length_m": 5000})
    if longueur is None:
        del monde.adjacency[0]["shared_length_m"]
    else:
        monde.adjacency[0]["shared_length_m"] = longueur
    if relief:
        monde.carte = {i: {"relief": relief if i == 2 else "colline"} for i in monde.cells}
    if variante in ("locale", "chantier"):
        monde.plans[1].rues = [_rue_route(None if variante == "locale" else 2,
                                        chantier=variante == "chantier")]
    if variante == "sans_plans":
        del monde.plans
    anciennes = {}
    exec(_REFERENCE_TICK_331["engine"], engine.__dict__, anciennes)
    paires = [(1, 2), (2, 1), (1, 3), (2, 3)]
    reference = [anciennes["_capacite_transport_arete_kg"](monde, *p).hex() for p in paires]
    def controler(valeurs):
        assert valeurs and valeurs == reference
    for index in (None, engine._index_aretes(monde)):
        controler([engine._capacite_transport_arete_kg(monde, *p, index).hex() for p in paires])
    actuelles = engine._initialiser_capacite_aretes(monde)
    with monkeypatch.context() as sonde:
        for nom in ("_arete_adjacence", "_capacite_base_arete_kg", "_capacite_transport_arete_kg", "_initialiser_capacite_aretes"):
            sonde.setattr(engine, nom, anciennes[nom])
        assert {p: v.hex() for p, v in actuelles.items()} == {
            p: v.hex() for p, v in engine._initialiser_capacite_aretes(monde).items()}
    with pytest.raises(AssertionError):
        controler([(float.fromhex(reference[0]) + 1).hex(), *reference[1:]])


# Une réserve qui couvre un peu plus de la moitié du besoin en grain des 20 000 habitants
# (5/8 de 15 000 kg) : le reste du grain et la marchandise d'essai saturent encore l'arête.
@pytest.mark.parametrize("reserve", [0, 9375])
def test_routes_commerciales_flux(reserve, monkeypatch):
    import copy
    from sim import engine, plan
    from sim.model import lire_stock_marchandise
    _patch_consommation_essai(monkeypatch)
    def jouer(porte):
        monde = _monde_routes()
        monde.cells[1].stocks = {MARCHANDISE_NOURRITURE: 100000., _MARCHANDISE_ESSAI: 100000.}
        monde.cells[2].population = 20000
        monde.cells[2].food_stock_kg = reserve
        monde.plans[1].rues = [_rue_route(porte)]
        assert monde.cells and monde.plans[1].rues and monde.adjacency
        avant = copy.deepcopy(monde)
        total = [0.0]
        engine._apply_commerce(monde, total)
        def conserver(apres):
            for marchandise in avant.cells[1].stocks:
                stock = lambda m, i: max(0, lire_stock_marchandise(m.cells[i], marchandise))
                assert sum(stock(apres, i) for i in apres.cells) == sum(stock(avant, i) for i in avant.cells)
                assert stock(avant, 1) - stock(apres, 1) == stock(apres, 2) - stock(avant, 2)
        conserver(monde)
        faux = copy.deepcopy(monde)
        faux.cells[2].stocks[MARCHANDISE_NOURRITURE] += 1
        with pytest.raises(AssertionError):
            conserver(faux)
        assert total[0] == engine._capacite_transport_arete_kg(avant, 1, 2)
        if reserve and porte is not None:
            assert lire_stock_marchandise(monde.cells[2], _MARCHANDISE_ESSAI) > 0
            assert monde.cells[2].food_stock_kg > reserve
        return total[0]
    local = jouer(None)
    def controler():
        assert jouer(2) > local
    controler()
    with monkeypatch.context() as sonde:
        sonde.setattr(plan, "apport_routes_arete_kg", lambda *args: 0.0)
        with pytest.raises(AssertionError):
            controler()


def test_routes_commerciales_modele():
    from pathlib import Path
    from sim import engine
    texte = Path(engine.__file__).with_name("MODELE.md").read_text(encoding="utf-8")
    def controler(document):
        exigences = {"En une page": ("route", "achev"),
            "Le commerce entre cellules": ("DEBIT_ROUTE_KG_PAR_M_PAR_TICK", "somme", "goulot", "niveau 2", "Sans apport"),
            "Les intentions du joueur": ("porte_cell_id", "facultatif", "voisine"),
            "Le plan du bourg": ("porte_cell_id", "None"), "Le chantier et ses bras": ("commerce", "achèvement")}
        for titre, mots in exigences.items():
            section = document.split(f"## {titre}\n", 1)[1].split("\n## ", 1)[0]
            assert all(mot in section for mot in mots)
        assert "comme l’effet de la route achevée sur les flux" not in document
    controler(texte)
    for faux in (texte.replace("DEBIT_ROUTE_KG_PAR_M_PAR_TICK", "retirée"),
                 texte + "comme l’effet de la route achevée sur les flux"):
        with pytest.raises(AssertionError):
            controler(faux)


# Paniers volontairement sans rapport avec les surfaces.
def _cellule_bourg(cid, populations, stocks, faim=()):
    from sim.model import creer_etat_de_lieu, ecrire_habitants_par_metier
    cellule = Cell(cid, len(populations) * 1000., sum(populations),
                   food_stock_kg=sum(stocks), migration_remainder=0.)
    cellule.lieux = [creer_etat_de_lieu(r, p, {MARCHANDISE_NOURRITURE: s},
                                      duree_faim_ticks=int(r in faim))
                     for r, (p, s) in enumerate(zip(populations, stocks))]
    ecrire_habitants_par_metier(cellule, {nom: n for nom, n in
        [('paysans', cellule.population // 2), ('artisans', cellule.population - cellule.population // 2)] if n})
    return cellule


def _paniers_bourg(cellule, nom=MARCHANDISE_NOURRITURE):
    from sim.model import contenus_des_paniers
    return contenus_des_paniers(sorted(cellule.lieux, key=lambda l: l.rang), nom)


@pytest.mark.parametrize('chemins', [{}, {8993: {1: 123.}}])
def test_sortir_par_bourg_sans_chemin(chemins):
    import math
    from copy import deepcopy
    from sim import engine
    cellule = _cellule_bourg(8992, [10, 20, 30], [100., 200., 300.])
    envoi = math.nextafter(90., math.inf)
    assert envoi > 90.
    cellule.food_stock_kg -= envoi  # Débit déjà effectué par l'appelant.
    avant = deepcopy(chemins)
    engine._sortir_par_bourg(cellule, MARCHANDISE_NOURRITURE, envoi, chemins, 1.)
    paniers = _paniers_bourg(cellule)
    assert paniers[1:] == [200., 300.]
    assert paniers[0] == cellule.food_stock_kg - 500.
    assert sum(paniers) == cellule.food_stock_kg
    assert chemins == avant


def _alterer_fonction(monkeypatch, module, nom, avant, apres):
    """Recompile une mutation vérifiée dans l'espace du module, en mémoire."""
    import inspect
    fonction = getattr(module, nom)
    source = inspect.getsource(fonction)
    assert avant in source
    espace = vars(module).copy()
    exec(compile(source.replace(avant, apres), inspect.getfile(fonction), 'exec'), espace)
    monkeypatch.setattr(module, nom, espace[nom])


@pytest.mark.parametrize('chemins', [{}, {8993: {1: 123.}}])
@pytest.mark.parametrize('mutation', ['lecture_non_gardee', 'capacite_infinie'])
def test_sortir_par_bourg_sans_chemin_contre_epreuves(chemins, mutation, monkeypatch):
    from copy import deepcopy
    from sim import engine
    if mutation == 'lecture_non_gardee':
        avant = 'chemins_de_la_cellule = chemins.get(cell.cell_id)'
        apres = 'chemins_de_la_cellule = chemins[cell.cell_id]'
        erreur = KeyError
    else:
        avant = '    chemins_de_la_cellule = chemins.get(cell.cell_id)'
        apres = ("    chemins.setdefault(cell.cell_id, {lieu.rang: float('inf') for lieu in lieux[1:]})\n"
                 + avant)
        erreur = AssertionError
    _alterer_fonction(monkeypatch, engine, '_sortir_par_bourg', avant, apres)
    with pytest.raises(erreur):
        test_sortir_par_bourg_sans_chemin(deepcopy(chemins))


def _conserver_bourg(monde):
    from fractions import Fraction
    from sim.model import copier_panier
    assert monde.cells
    for cellule in monde.cells.values():
        assert sum(l.population for l in cellule.lieux) == cellule.population
        for nom, total in copier_panier(cellule).items():
            parts = _paniers_bourg(cellule, nom)
            assert all(set(copier_panier(lieu)) == set(copier_panier(cellule)) for lieu in cellule.lieux)
            assert min(parts) >= 0
            assert sum(parts) == total
            assert sum(map(Fraction, parts)) == Fraction(total)


@pytest.mark.parametrize('capacite', [0., 40., float('inf')])
@pytest.mark.parametrize('relief,facteur', [('plaine', 1.), ('montagne', .3)])
def test_commerce_par_bourg_chemins_et_ration(capacite, relief, facteur, monkeypatch):
    from sim import constants as k
    source = _cellule_bourg(1, [10, 10, 10], [30., 220., 120.])
    cible = _cellule_bourg(2, [100, 10], [10., 5.])
    monde = World({1: source, 2: cible}, [{'a': 1, 'b': 2, 'shared_length_m': 100000}])
    monde.carte = {1: {'relief': relief}, 2: {'relief': 'plaine'}}
    monkeypatch.setattr(k, 'CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK', capacite)
    # Chaque lieu garde la ration de ses dix habitants ; le bourg de la cible manque de celle
    # de ses cent habitants, son champ de celle de ses dix.
    ration = k.consommation_kg_par_habitant_par_tick(MARCHANDISE_NOURRITURE)
    garde = 10 * ration
    besoin = (100 * ration - 10.) + (10 * ration - 5.)
    surplus_du_bourg = 30. - garde
    disponible = min(besoin, surplus_du_bourg + min(220. - garde, capacite * facteur)
                     + min(120. - garde, capacite * facteur))
    champs1 = min(220. - garde, capacite * facteur, max(0., disponible - surplus_du_bourg))
    champs2 = max(0., disponible - surplus_du_bourg - champs1)
    avant = sum(c.food_stock_kg for c in monde.cells.values())
    total = [0.]
    _apply_commerce(monde, total)
    def controler():
        assert _paniers_bourg(source) == [garde, 220. - champs1, 120. - champs2]
        assert _paniers_bourg(cible) == [10. + disponible, 5.]
        assert total[0] == disponible
        assert sum(c.food_stock_kg for c in monde.cells.values()) == avant
        _conserver_bourg(monde)
    controler()
    cible.lieux[0].stocks[MARCHANDISE_NOURRITURE] -= 1
    cible.lieux[1].stocks[MARCHANDISE_NOURRITURE] += 1
    with pytest.raises(AssertionError): controler()


def test_commerce_par_bourg_plafond_cumule_et_flux_bloque(monkeypatch):
    from sim import constants as k
    from sim.model import ecrire_stock_marchandise
    monkeypatch.setattr(k, 'CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK', 40.)
    monkeypatch.setattr(k, 'consommation_kg_par_habitant_par_tick', lambda nom: 2.)
    cellules = {1: _cellule_bourg(1, [0, 0], [0., 100.]),
                2: _cellule_bourg(2, [50, 0], [0., 0.]),
                3: _cellule_bourg(3, [50, 0], [0., 0.])}
    for cellule in cellules.values():
        ecrire_stock_marchandise(cellule, 'z_sonde', cellule.food_stock_kg)
        for lieu, stock in zip(cellule.lieux, _paniers_bourg(cellule)):
            ecrire_stock_marchandise(lieu, 'z_sonde', stock)
    monde = World(cellules, [{'a': 1, 'b': i} for i in (2, 3)])
    total = [0.]
    _apply_commerce(monde, total)
    assert total == [40.]
    assert _paniers_bourg(cellules[1]) == [0., 60.]
    assert _paniers_bourg(cellules[1], 'z_sonde') == [0., 100.]
    assert [cellules[i].food_stock_kg for i in (2, 3)] == [20., 20.]
    _conserver_bourg(monde)
    cellules[1].lieux[0].stocks['z_sonde'] = 100.
    cellules[1].lieux[1].stocks['z_sonde'] = 0.
    cellules[1].stocks['z_sonde'] = 100.
    monkeypatch.setattr(k, 'CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK', 0.)
    total = [0.]
    _apply_commerce(monde, total)
    assert total == [100.]
    assert cellules[1].food_stock_kg == 60.


@pytest.mark.parametrize('avec_lieu', [False, True])
def test_commerce_par_bourg_lieu_unique_sans_chemin(avec_lieu, monkeypatch):
    from sim import constants as k
    # Le stock de la source égale le besoin de la cible : tout part, rien ne reste.
    besoin = 50 * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    source = _cellule_bourg(1, [0], [besoin])
    cible = _cellule_bourg(2, [50], [0.])
    if not avec_lieu: source.lieux = cible.lieux = []
    monkeypatch.setattr(k, 'capacite_chemins_interieurs_kg', lambda *a: pytest.fail('chemin inutile'))
    total = [0.]
    _apply_commerce(World({1: source, 2: cible}, [{'a': 1, 'b': 2}]), total)
    assert total == [besoin] and source.food_stock_kg == 0. and cible.food_stock_kg == besoin
    if avec_lieu: assert _paniers_bourg(cible) == [besoin]


@pytest.mark.parametrize('part_du_besoin', [0., 1.])
def test_bourg_maritime_bassin_initial_et_quais(part_du_besoin, monkeypatch):
    from sim import constants as k
    monkeypatch.setattr(k, 'CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK', 0.)
    # Le bassin initial couvre, au plus, le besoin en grain du bourg de la cible.
    reserve = part_du_besoin * 50 * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    source = _cellule_bourg(1, [0, 0], [30., 100.])
    cible = _cellule_bourg(2, [50, 0], [0., 0.])
    monde = World({1: source, 2: cible}, [
        {'a': i, 'b': -1, 'kind': 'mer', 'shared_length_m': 1000.} for i in (1, 2)])
    monde.stocks_mer = {MARCHANDISE_NOURRITURE: reserve}
    total = [0.]
    _apply_commerce(monde, total)
    assert _paniers_bourg(source) == [0., 100.]
    assert _paniers_bourg(cible) == [reserve, 0.]
    assert monde.stocks_mer[MARCHANDISE_NOURRITURE] == 30.
    assert total == [30. + reserve]
    _conserver_bourg(monde)


@pytest.mark.parametrize('faim', [(0,), (1,), (0, 1), ()])
def test_migration_par_bourg_lieux_affames_et_metiers(faim):
    import copy
    from sim import constants as k, foyers
    from sim.engine import _apply_migration
    from sim.model import lire_habitants_par_metier
    source = _cellule_bourg(1, [150, 250, 100], [0., 20., 0.], faim)
    cible = _cellule_bourg(2, [10, 20], [100., 0.])
    monde = World({1: source, 2: cible}, [{'a': 1, 'b': 2}])
    avant = copy.deepcopy(monde)
    partants = int(sum(source.lieux[r].population for r in faim) * k.FRACTION_MIGRANTE_PAR_TICK)
    parts = {r: 0 for r in range(3)}
    if faim:
        from sim.lieux import partager
        parts.update(dict(zip(faim, partager(partants, [source.lieux[r].population for r in faim]))))
    _apply_migration(monde, {1: 1.})
    def controler():
        assert [l.population for l in source.lieux] == [p - parts[r] for r, p in enumerate([150, 250, 100])]
        assert [l.population for l in cible.lieux] == [10 + partants, 20]
        assert source.population == 500 - partants and cible.population == 30 + partants
        assert lire_habitants_par_metier(source) == foyers.retirer(lire_habitants_par_metier(avant.cells[1]), partants)
        assert lire_habitants_par_metier(cible) == foyers.ajouter(lire_habitants_par_metier(avant.cells[2]), partants)
        for cid in monde.cells:
            for lieu, ancien in zip(monde.cells[cid].lieux, avant.cells[cid].lieux):
                assert {n: v for n, v in vars(lieu).items() if n != 'population'} == {n: v for n, v in vars(ancien).items() if n != 'population'}
        _conserver_bourg(monde)
    controler()
    if partants:
        cible.lieux[0].population -= 1
        cible.lieux[1].population += 1
        with pytest.raises(AssertionError): controler()


def test_migration_par_bourg_accueil_annule_depart_et_ordre():
    import copy
    from sim.engine import _apply_migration
    cellules = {1: _cellule_bourg(1, [200, 100], [0., 0.], (0,)),
                2: _cellule_bourg(2, [100, 100], [10., 0.], (1,)),
                3: _cellule_bourg(3, [0, 50], [10., 0.])}
    monde = World(cellules, [{'a': 1, 'b': 2}, {'a': 1, 'b': 3}, {'a': 2, 'b': 3}])
    inverse = copy.deepcopy(monde)
    inverse.cells = dict(reversed(list(inverse.cells.items())))
    inverse.adjacency.reverse()
    for m in (monde, inverse):
        _apply_migration(m, {1: 1., 2: 1.})
        assert [l.population for l in m.cells[1].lieux] == [198, 100]
        assert [l.population for l in m.cells[2].lieux] == [101, 100]
        assert [l.population for l in m.cells[3].lieux] == [1, 50]
        _conserver_bourg(m)
    assert monde.to_dict() == inverse.to_dict()


def test_migration_par_bourg_petits_effectifs_dette_et_mer():
    from sim.engine import _apply_migration
    source = _cellule_bourg(1, [1, 100], [0., 0.], (0,))
    cible = _cellule_bourg(2, [1, 100], [1., 0.])
    source.migration_remainder = .99
    monde = World({1: source, 2: cible}, [{'a': i, 'b': -1} for i in (1, 2)])
    _apply_migration(monde, {1: 1.})
    assert [l.population for l in source.lieux] == [0, 100]
    assert [l.population for l in cible.lieux] == [2, 100]
    source.migration_remainder = .8
    source.lieux[1].dette_alimentaire_kg = 100.
    for _ in range(10): _apply_migration(monde, {1: 1.})
    assert source.population == 100 and source.migration_remainder == .8
    _conserver_bourg(monde)


def test_bourg_maritime_demande_terre_et_mer_ecretee(monkeypatch):
    from sim import constants as k
    monkeypatch.setattr(k, 'CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK', 0.)
    source = _cellule_bourg(1, [0, 0], [100., 100.])
    cible = _cellule_bourg(2, [50, 0], [0., 0.])
    monde = World({1: source, 2: cible}, [{'a': 1, 'b': 2},
        {'a': 2, 'b': -1, 'kind': 'mer', 'shared_length_m': 1000.}])
    monde.stocks_mer = {'nourriture': 100.}
    total = [0.]
    _apply_commerce(monde, total)
    # Le besoin de la cible se partage à parts égales entre la terre et la mer.
    besoin = 50 * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    moitie = besoin / 2
    assert total == [besoin]
    assert _paniers_bourg(source) == [100. - moitie, 100.]
    assert _paniers_bourg(cible) == [besoin, 0.]
    assert monde.stocks_mer == {'nourriture': 100. - moitie}
    _conserver_bourg(monde)


def test_bourg_documentation():
    from pathlib import Path
    from sim import engine
    texte = Path(engine.__file__).with_name('MODELE.md').read_text(encoding='utf-8')
    def controler(document):
        attendus = {'En une page': ('bourg', 'chemin', 'plafond', 'lieux affamés', 'rang 0', 'écritures extérieures', 'niveau 2', 'niveau 3'),
            'Le commerce entre cellules': ('bourg', 'rang 0', 'capacite_chemins_interieurs_kg', 'partagé', 'effectivement', 'niveau 2', 'niveau 3'),
            'Les départs': ('lieux vivants', 'duree_faim_ticks > 0', 'rang 0', 'report migratoire', 'annulés', 'prorata', 'niveau 2', 'niveau 3')}
        for titre, mots in attendus.items():
            section = document.split(f'## {titre}\n')[1].split('\n## ')[0]
            assert all(mot in section for mot in mots), titre
        assert 'aucun partage général après migration' in document
        assert 'Après la migration et avant l’avance du compteur' not in document
    controler(texte)
    for faux in (texte.replace('capacite_chemins_interieurs_kg', 'retirée'),
                 texte.replace('aucun partage général après migration', 'partage général après migration')):
        with pytest.raises(AssertionError): controler(faux)


@pytest.mark.parametrize('mutation', ['arrivee', 'chemin', 'plafond', 'mer', 'departs', 'accueil', 'annulation'])
def test_bourg_contre_epreuves_memes_controles(mutation, monkeypatch):
    from sim import engine, constants as k
    if mutation in ('arrivee', 'mer'):
        def partager_arrivee(cell, nom, quantite):
            if cell.lieux:
                from sim.lieux import accorder_marchandise
                accorder_marchandise(cell, nom)
        monkeypatch.setattr(engine, '_entrer_au_bourg', partager_arrivee)
        controle = (lambda: test_commerce_par_bourg_chemins_et_ration(0., 'plaine', 1., monkeypatch)) if mutation == 'arrivee' else (lambda: test_bourg_maritime_bassin_initial_et_quais(100., monkeypatch))
    elif mutation in ('chemin', 'plafond'):
        if mutation == 'chemin':
            monkeypatch.setattr(k, 'capacite_chemins_interieurs_kg', lambda *a: float('inf'))
            controle = lambda: test_commerce_par_bourg_chemins_et_ration(0., 'plaine', 1., monkeypatch)
        else:
            sortir = engine._sortir_par_bourg
            def reinitialiser(cell, nom, quantite, chemins, ration):
                if cell.cell_id in chemins:
                    chemins[cell.cell_id] = {r: 40. for r in chemins[cell.cell_id]}
                sortir(cell, nom, quantite, chemins, ration)
            monkeypatch.setattr(engine, '_sortir_par_bourg', reinitialiser)
            controle = lambda: test_commerce_par_bourg_plafond_cumule_et_flux_bloque(monkeypatch)
    else:
        migrer = engine._apply_migration
        def mauvaise_migration(monde, penuries):
            anciens = {cid: [l.population for l in c.lieux] for cid, c in monde.cells.items()}
            migrer(monde, penuries)
            from sim.lieux import partager
            for cid, cell in monde.cells.items():
                delta = cell.population - sum(anciens[cid])
                if mutation == 'departs' and delta < 0 or mutation == 'accueil' and delta > 0:
                    for lieu, part in zip(cell.lieux, partager(cell.population, anciens[cid])):
                        lieu.population = part
                elif mutation == 'annulation' and delta > 0 and any(l.duree_faim_ticks for l in cell.lieux):
                    cell.lieux[1].population -= 1
        monkeypatch.setattr(engine, '_apply_migration', mauvaise_migration)
        controle = test_migration_par_bourg_accueil_annule_depart_et_ordre if mutation == 'annulation' else lambda: test_migration_par_bourg_lieux_affames_et_metiers((0,))
    with pytest.raises(AssertionError): controle()


def test_migration_par_bourg_report_accumule_et_egalites():
    import math
    from sim import constants as k
    from sim.engine import _apply_migration
    source = _cellule_bourg(1, [1, 1, 100], [0., 0., 0.], (0, 1))
    cible = _cellule_bourg(2, [1, 100], [1., 0.])
    monde = World({1: source, 2: cible}, [{'a': 1, 'b': 2}])
    echantillon = []
    for _ in range(math.ceil(1 / (2 * k.FRACTION_MIGRANTE_PAR_TICK)) + 1):
        _apply_migration(monde, {1: 1.})
        _conserver_bourg(monde)
        echantillon.append(source.migration_remainder)
        if source.population < 102: break
    assert echantillon and echantillon[0] > 0
    assert [l.population for l in source.lieux] == [0, 1, 100]
    assert [l.population for l in cible.lieux] == [2, 100]


def test_bourg_maritime_contre_epreuve_bassin_apres_expedition(monkeypatch):
    from sim import engine
    from sim.model import ecrire_stock_marchandise
    appliquer = engine._appliquer_flux_maritimes
    def bassin_tardif(monde, nom, debark, expedition, quais, total, chemins):
        appliquer(monde, nom, debark, expedition, quais, total, chemins)
        # Mutation : une expédition finance immédiatement l'autre port.
        quantite = sum(expedition.values())
        cible = monde.cells[2]
        ecrire_stock_marchandise(cible, nom, cible.food_stock_kg + quantite)
        engine._entrer_au_bourg(cible, nom, quantite)
        monde.stocks_mer[nom] -= quantite
        total[0] += quantite
    monkeypatch.setattr(engine, '_appliquer_flux_maritimes', bassin_tardif)
    with pytest.raises(AssertionError): test_bourg_maritime_bassin_initial_et_quais(0., monkeypatch)


def test_commerce_par_bourg_marchandise_absente_et_quota_arete(monkeypatch):
    from sim import constants as k
    from sim.model import ecrire_stock_marchandise
    monkeypatch.setattr(k, 'consommation_kg_par_habitant_par_tick', lambda nom: 2.)
    source = _cellule_bourg(1, [0, 0], [300., 0.])
    cible = _cellule_bourg(2, [100, 100], [0., 0.])
    for entite in (source, source.lieux[0]): ecrire_stock_marchandise(entite, 'z_sonde', 300.)
    ecrire_stock_marchandise(source.lieux[1], 'z_sonde', 0.)
    monde = World({1: source, 2: cible}, [{'a': 1, 'b': 2}])
    total = [0.]
    _apply_commerce(monde, total)
    assert total == [k.TRADE_CAPACITY_KG_PER_EDGE_PER_TICK]
    assert _paniers_bourg(cible) == [200., 0.]
    assert 'z_sonde' not in cible.stocks  # L'arête pleine ne crée aucune clé.
    assert source.stocks['z_sonde'] == 300.
    # Une arête neuve laisse arriver la marchandise absente, au bourg seulement.
    _apply_commerce(monde, [0.], 'z_sonde', {})
    assert _paniers_bourg(cible, 'z_sonde') == [200., 0.]
    _conserver_bourg(monde)


# Une tranche de 30 jours d'écart fait partir taux_annuel / 365 des habitants par jour : sur
# 3 650 100 habitants, 50,001 personnes, soit dix foyers et une marge nette avant le onzième.
_POPULATION_DEPARTS = 3_650_100
# Une destination assez peuplée pour loger les départs de ces montages : son accueil du jour les dépasse.
_ACCUEIL_DEPARTS = 2 * _POPULATION_DEPARTS


def _kilos_de_reserve(jours, population):
    """Les kilos de grain qui nourrissent `population` habitants pendant `jours` jours, à la ration en vigueur."""
    from sim.departs import ration_journaliere
    return jours * population * ration_journaliere()


def _monde_departs_simple(reserve, population=_POPULATION_DEPARTS, dette_source=0., dette_cible=0.):
    """Un bourg sans vivres qui a faim, donc retenu par sa seule réserve, et un champ de `reserve` jours."""
    cellule = _cellule_bourg(1, [population, _ACCUEIL_DEPARTS], [0., _kilos_de_reserve(reserve, _ACCUEIL_DEPARTS)], (0,))
    cellule.lieux[0].dette_alimentaire_kg = dette_source
    cellule.lieux[1].dette_alimentaire_kg = dette_cible
    return World({1: cellule}, [])


@pytest.mark.parametrize('reserve,attendu', [(30., 0), (30.01, 50)])
def test_departs_seuil_strict(reserve, attendu):
    from sim.departs import appliquer_departs
    monde = _monde_departs_simple(reserve)
    assert appliquer_departs(monde) == attendu
    assert [l.population for l in monde.cells[1].lieux] == [_POPULATION_DEPARTS - attendu, _ACCUEIL_DEPARTS + attendu]


@pytest.mark.parametrize('reserve,jours_de_dette_source,jours_de_dette_cible,attendu',
                         [(50., 0, 20, 0), (15., 20, 0, 50)])
def test_departs_dette_des_deux_cotes(reserve, jours_de_dette_source, jours_de_dette_cible, attendu):
    from sim.departs import appliquer_departs
    dette_source = _kilos_de_reserve(jours_de_dette_source, _POPULATION_DEPARTS)
    dette_cible = _kilos_de_reserve(jours_de_dette_cible, _ACCUEIL_DEPARTS)
    monde = _monde_departs_simple(reserve, dette_source=dette_source, dette_cible=dette_cible)
    assert appliquer_departs(monde) == attendu
    assert [l.population for l in monde.cells[1].lieux] == [_POPULATION_DEPARTS - attendu, _ACCUEIL_DEPARTS + attendu]
    # La même attente refuse une règle qui oublierait la dette.
    sans_dette = _monde_departs_simple(reserve)
    with pytest.raises(AssertionError):
        assert appliquer_departs(sans_dette) == attendu


@pytest.mark.parametrize('reserve,attendu', [(60.5, 100), (90.5, 150), (210.5, 300), (400., 300)])
def test_departs_taux_et_plafond(reserve, attendu):
    from sim.departs import appliquer_departs
    assert appliquer_departs(_monde_departs_simple(reserve)) == attendu


@pytest.mark.parametrize('population,attendu', [(364000, 0), (366000, 5), (1094000, 10), (3649000, 45)])
def test_departs_foyers_entiers(population, attendu):
    from sim import constants as k
    from sim.departs import appliquer_departs
    from sim.model import lire_report_de_depart
    monde = _monde_departs_simple(30.5, population)
    assert appliquer_departs(monde) == attendu
    assert [l.population for l in monde.cells[1].lieux] == [population - attendu, _ACCUEIL_DEPARTS + attendu]
    # Une tranche : la fraction de foyer non partie reste au report du lieu.
    part = k.taux_annuel_de_depart() / (k.CALENDAR_DAYS_PER_YEAR / k.TICK_DURATION_DAYS)
    assert lire_report_de_depart(monde.cells[1].lieux[0]) == pytest.approx(population * part - attendu)


@pytest.mark.parametrize('nom,valeur,controle,args', [
    ('ECART_DE_DEPART_JOURS', 31, test_departs_seuil_strict, (30.01, 50)),
    ('taux_annuel_de_depart', lambda: 0, test_departs_seuil_strict, (30.01, 50)),
    ('taux_annuel_de_depart', lambda: .01, test_departs_taux_et_plafond, (60.5, 100)),
    ('taux_annuel_de_depart', lambda: .01, test_departs_taux_et_plafond, (90.5, 150)),
    ('plafond_annuel_de_depart', lambda: .02, test_departs_taux_et_plafond, (210.5, 300)),
    ('plafond_annuel_de_depart', lambda: .02, test_departs_taux_et_plafond, (400., 300)),
    ('TAILLE_FOYER', 1, test_departs_foyers_entiers, (364000, 0)),
    ('TAILLE_FOYER', 1, test_departs_foyers_entiers, (1094000, 10)),
    ('abondance_jours', lambda: 100, test_departs_taux_et_plafond, (210.5, 300)),
    # Un accueil cent fois plus étroit retient les trois cents partants.
    ('accueil_annuel_de_depart', lambda: .0003, test_departs_taux_et_plafond, (210.5, 300)),
])
def test_departs_constantes_contre_epreuves(nom, valeur, controle, args, monkeypatch):
    from sim import constants as k
    monkeypatch.setattr(k, nom, valeur)
    with pytest.raises(AssertionError):
        controle(*args)


# Le champ (1, 1) loge les cinquante partants du bourg ; à quarante jours de réserve, assez peuplé pour cela, il part
# aussi vers la voisine : soixante-cinq personnes par jour à un million.
@pytest.mark.parametrize('reserve,champ,attendues', [
    (40., 1_000_000, [_POPULATION_DEPARTS - 50, 999_985, _ACCUEIL_DEPARTS + 65]),
    (20., 100, [_POPULATION_DEPARTS - 300, 100, _ACCUEIL_DEPARTS + 300])])
def test_departs_cellule_avant_bourgs_voisins(reserve, champ, attendues):
    from sim.departs import appliquer_departs
    accueil = _ACCUEIL_DEPARTS
    cellules = {1: _cellule_bourg(1, [_POPULATION_DEPARTS, champ, 0],
                                  [0., _kilos_de_reserve(reserve, champ), _kilos_de_reserve(500, 100)], (0,)),
                2: _cellule_bourg(2, [accueil, 100], [_kilos_de_reserve(200, accueil), _kilos_de_reserve(500, 100)]),
                3: _cellule_bourg(3, [100], [_kilos_de_reserve(500, 100)]),
                4: _cellule_bourg(4, [0], [_kilos_de_reserve(500, 100)]),
                5: Cell(5, 1000., 5000, food_stock_kg=10000000.),
                6: Cell(6, 1000., 5000, food_stock_kg=0.)}
    monde = World(cellules, [{'a': 2, 'b': 1}, {'a': 1, 'b': 4}, {'a': 1, 'b': 5},
                            {'a': 2, 'b': 6}, {'a': 1, 'b': -1}, {'a': 1, 'b': 99}])
    assert appliquer_departs(monde) == {40.: 115, 20.: 300}[reserve]
    def controler():
        assert [cellules[1].lieux[0].population, cellules[1].lieux[1].population,
                cellules[2].lieux[0].population] == attendues
        assert cellules[1].lieux[2].population == cellules[4].lieux[0].population == 0
        assert cellules[2].lieux[1].population == cellules[3].population == 100
        assert cellules[5].population == cellules[6].population == 5000
    controler()
    cellules[1].lieux[1 if reserve == 40 else 0].population -= 1
    cellules[2].lieux[1].population += 1
    with pytest.raises(AssertionError): controler()


@pytest.mark.parametrize('locale', [True, False])
def test_departs_egalites_cellule_et_rang(locale):
    from sim.departs import appliquer_departs
    accueil = _ACCUEIL_DEPARTS
    grain = _kilos_de_reserve(40, accueil)
    if locale:
        monde = World({1: _cellule_bourg(1, [_POPULATION_DEPARTS, accueil, accueil], [0., grain, grain], (0,))}, [])
        monde.cells[1].lieux.reverse()
        cible = next(l for l in monde.cells[1].lieux if l.rang == 1)
    else:
        monde = World({3: _cellule_bourg(3, [accueil], [grain]),
                       1: _cellule_bourg(1, [_POPULATION_DEPARTS], [0.]),
                       2: _cellule_bourg(2, [accueil], [grain])},
                      [{'a': 1, 'b': 3}, {'a': 2, 'b': 1}])
        cible = monde.cells[2].lieux[0]
    assert appliquer_departs(monde) == 50
    assert cible.population == accueil + 50
    cible.population -= 1
    with pytest.raises(AssertionError): assert cible.population == accueil + 50


# Le champ (1, 1) de la cellule 1 : 3 649 970 habitants font 49,9996 personnes, donc quarante-cinq
# partants ; s'il comptait déjà les cinquante arrivées du bourg (1, 0), qui a faim, il en ferait
# 50,0003 et enverrait cinquante.
@pytest.mark.parametrize('population_b,attendues,total', [
    (_POPULATION_DEPARTS, [_POPULATION_DEPARTS - 50, _POPULATION_DEPARTS, _ACCUEIL_DEPARTS + 50], 100),
    (3_649_970, [_POPULATION_DEPARTS - 50, 3_649_975, _ACCUEIL_DEPARTS + 45], 95)])
def test_departs_photo_arrivee_et_sortie(population_b, attendues, total):
    import copy
    from sim.departs import appliquer_departs
    monde = World({1: _cellule_bourg(1, [_POPULATION_DEPARTS, population_b], [0., _kilos_de_reserve(35, population_b)], (0,)),
                   2: _cellule_bourg(2, [_ACCUEIL_DEPARTS], [_kilos_de_reserve(70, _ACCUEIL_DEPARTS)])},
                  [{'a': 1, 'b': 2}])
    inverse = copy.deepcopy(monde)
    inverse.cells = dict(reversed(list(inverse.cells.items())))
    inverse.adjacency = [{'a': 2, 'b': 1}]
    inverse.cells[1].lieux.reverse()
    for m in (monde, inverse):
        assert appliquer_departs(m) == total
        assert [next(l.population for l in m.cells[c].lieux if l.rang == r)
                for c, r in [(1, 0), (1, 1), (2, 0)]] == attendues
        _conserver_bourg(m)
    assert monde.to_dict() == inverse.to_dict()


_CONSTANTES_LUES_PAR_DEPARTS = ('taux_annuel_de_depart', 'plafond_annuel_de_depart',
                                'accueil_annuel_de_depart', 'abondance_jours', 'ECART_DE_DEPART_JOURS', 'TAILLE_FOYER',
                                'CALENDAR_DAYS_PER_YEAR')


def _controler_source_departs(source):
    import ast
    arbre = ast.parse(source)
    attributs = {n.attr for n in ast.walk(arbre) if isinstance(n, ast.Attribute)}
    assert not attributs & {'maitre', 'parts', 'PART_COUTUMIERE', 'PART_DUE_AU_SUZERAIN'}
    modules = {n.module for n in ast.walk(arbre) if isinstance(n, ast.ImportFrom)}
    modules.update(a.name for n in ast.walk(arbre) if isinstance(n, ast.Import) for a in n.names)
    assert not modules & {'sim.prelevement', 'sim.maitres', 'sim.greniers', 'sim.convois'}
    assert not any(isinstance(n, ast.ImportFrom) and n.module == 'sim'
                   and any(a.name in {'prelevement', 'maitres', 'greniers', 'convois'} for a in n.names)
                   for n in ast.walk(arbre))
    assert 'sim.constants' not in {n.module for n in ast.walk(arbre) if isinstance(n, ast.ImportFrom)}
    lues = {n.attr for n in ast.walk(arbre) if isinstance(n, ast.Attribute)
            and isinstance(n.value, ast.Name) and n.value.id == '_constantes'}
    assert set(_CONSTANTES_LUES_PAR_DEPARTS) <= lues


def test_departs_maitre_ignore_et_source(monkeypatch):
    import copy
    from pathlib import Path
    from sim import departs
    monde = _monde_departs_simple(60.5)
    autre = copy.deepcopy(monde)
    for lieu in autre.cells[1].lieux: lieu.maitre = f'maison_{lieu.rang}'
    autre.parts = {'maison_0': .99, 'maison_1': .01}
    assert departs.appliquer_departs(monde) == departs.appliquer_departs(autre) == 100
    assert [l.population for l in monde.cells[1].lieux] == [l.population for l in autre.cells[1].lieux]
    source = Path(departs.__file__).read_text(encoding='utf-8')
    _controler_source_departs(source)
    with pytest.raises(AssertionError): _controler_source_departs(source + '\nlieu.maitre\n')
    for nom in _CONSTANTES_LUES_PAR_DEPARTS:
        with pytest.raises(AssertionError): _controler_source_departs(source.replace(f'_constantes.{nom}', nom))
    from sim.tests.test_write_coverage import test_aucune_constante_terminale
    lire = Path.read_text
    def sans_lecture(chemin, *args, **kwargs):
        texte = lire(chemin, *args, **kwargs)
        return (texte.replace('_constantes.ECART_DE_DEPART_JOURS', '30')
                if chemin == Path(departs.__file__) else texte)
    with monkeypatch.context() as patch:
        patch.setattr(Path, 'read_text', sans_lecture)
        with pytest.raises(AssertionError, match='ECART_DE_DEPART_JOURS'):
            test_aucune_constante_terminale()
    # Le même cas à 30 jours refuse une comparaison non stricte.
    assert source.count(' > ') > 0
    espace = {}
    exec(source.replace(' > ', ' >= '), espace)
    monkeypatch.setattr(departs, 'appliquer_departs', espace['appliquer_departs'])
    with pytest.raises(AssertionError): test_departs_seuil_strict(30., 0)


def _monde_departs_conservation():
    from sim.model import ecrire_habitants_par_metier, ecrire_stock_marchandise
    cellules = {1: _cellule_bourg(1, [_POPULATION_DEPARTS, 1_000_000], [0., _kilos_de_reserve(40, 1_000_000)]),
                2: _cellule_bourg(2, [_POPULATION_DEPARTS, 1_825_100], [0., 0.]),
                3: _cellule_bourg(3, [_ACCUEIL_DEPARTS, _POPULATION_DEPARTS],
                                  [_kilos_de_reserve(70, _ACCUEIL_DEPARTS + _POPULATION_DEPARTS), 0.])}
    ecrire_habitants_par_metier(cellules[2], {'paysans': 4_999_999, 'artisans': 475_201})
    for c in cellules.values():
        c.hunger_ticks, c.food_deficit_kg = 3, 7.25
        c.mortality_remainder, c.natalite_remainder, c.migration_remainder = .1, .2, .3
        for l in c.lieux:
            ecrire_stock_marchandise(l, 'sonde', .5)
            l.duree_faim_ticks, l.mortality_remainder, l.natalite_remainder = 2, .4, .6
        ecrire_stock_marchandise(c, 'sonde', 1.)
    monde = World(cellules, [{'a': 1, 'b': 2}, {'a': 2, 'b': 3}, {'a': 1, 'b': 3}])
    monde.stocks_mer = {MARCHANDISE_NOURRITURE: 31.5}
    return monde


def _controler_departs_conservation(monde, avant, partants):
    from fractions import Fraction
    from sim import foyers
    from sim.model import copier_panier, lire_habitants_par_metier
    assert partants == 300
    assert _somme_populations(monde) == _somme_populations(avant)
    _conserver_bourg(monde)
    for cid, c in monde.cells.items():
        ancien = avant.cells[cid]
        delta = {1: 0, 2: -150, 3: 150}[cid]
        assert c.population == ancien.population + delta
        metiers = lire_habitants_par_metier(ancien)
        attendus = foyers.retirer(metiers, -delta) if delta < 0 else foyers.ajouter(metiers, delta)
        assert lire_habitants_par_metier(c) == attendus
        exclus = {'population', 'habitants_par_metier', 'lieux'}
        assert {n: v for n, v in vars(c).items() if n not in exclus} == {
            n: v for n, v in vars(ancien).items() if n not in exclus}
        # L'étape écrit le report de départ de chaque lieu : lui seul bouge avec la population.
        for l, a in zip(c.lieux, ancien.lieux):
            assert {n: v for n, v in vars(l).items() if n not in {'population', 'depart_remainder'}} == {
                n: v for n, v in vars(a).items() if n not in {'population', 'depart_remainder'}}
    def masse(m):
        return sum(Fraction(v) for c in m.cells.values() for e in [c, *c.lieux]
                   for v in copier_panier(e).values())
    assert masse(monde) == masse(avant)
    assert monde.stocks_mer == avant.stocks_mer


def test_departs_conservation_et_contre_epreuves(monkeypatch):
    import copy
    from sim import engine
    from sim.departs import appliquer_departs
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise
    avant = _monde_departs_conservation()
    avant.cells = dict(reversed(list(avant.cells.items())))
    monde = copy.deepcopy(avant)
    appels = []
    for nom in ('_retirer_par_les_foyers', '_ajouter_par_les_foyers'):
        original = getattr(engine, nom)
        def compter(c, n, nom=nom, original=original):
            appels.append((nom, c.cell_id, n))
            original(c, n)
        monkeypatch.setattr(engine, nom, compter)
    partants = appliquer_departs(monde)
    assert appels == [('_retirer_par_les_foyers', 2, 150), ('_ajouter_par_les_foyers', 3, 150)]
    _controler_departs_conservation(monde, avant, partants)
    for mutation in ('kilo', 'habitant'):
        faux = copy.deepcopy(monde)
        if mutation == 'kilo':
            for l, delta in zip(faux.cells[1].lieux, [1, -1]):
                ecrire_stock_marchandise(l, MARCHANDISE_NOURRITURE,
                                        lire_stock_marchandise(l, MARCHANDISE_NOURRITURE) + delta)
        else: faux.cells[1].lieux[0].population += 1
        with pytest.raises(AssertionError): _controler_departs_conservation(faux, avant, partants)
    monkeypatch.setattr(engine, '_retirer_par_les_foyers', lambda c, n: setattr(c, 'population', c.population - n))
    faux = copy.deepcopy(avant)
    with pytest.raises(AssertionError):
        _controler_departs_conservation(faux, avant, appliquer_departs(faux))


def test_departs_une_lecture_par_lieu_et_cout_lineaire(monkeypatch):
    from collections import Counter
    from time import perf_counter
    from sim import departs
    monde = _monde_departs_conservation()
    appels = Counter()
    original = departs.lire_stocks_des_paniers
    def compter(lieux, nom):
        lieux = list(lieux)
        appels.update(id(lieu) for lieu in lieux)
        return original(lieux, nom)
    monkeypatch.setattr(departs, 'lire_stocks_des_paniers', compter)
    departs.appliquer_departs(monde)
    attendus = Counter({id(l): 1 for c in monde.cells.values() for l in c.lieux})
    assert appels == attendus and any(l.population > 0 for c in monde.cells.values() for l in c.lieux)
    attendus[id(monde.cells[1].lieux[0])] += 1
    with pytest.raises(AssertionError): assert appels == attendus
    # Cent mille habitants par lieu : au plafond, 8,2 personnes par jour, donc un foyer dès le premier appel. Les champs
    # ont faim ; le bourg, nourri, loge à lui seul leurs départs.
    grand = World({1: _cellule_bourg(1, [400_000_000] + [100000] * 3999,
                                     [_kilos_de_reserve(1000, 400_000_000)] + [r * 200000. for r in range(1, 4000)],
                                     range(1, 4000)),
                   2: _cellule_bourg(2, [1000], [10000000.]),
                   3: _cellule_bourg(3, [1000], [12000000.])},
                  [{'a': 1, 'b': 2}, {'a': 1, 'b': 3}])
    debut = perf_counter()
    assert departs.appliquer_departs(grand) > 0
    assert perf_counter() - debut < .5


def test_departs_sentinelle_ration_et_duree_du_tick(monkeypatch):
    from sim.departs import appliquer_departs
    from sim import constants as k
    from sim.model import remplacer_panier
    monde = _monde_departs_simple(30.)
    remplacer_panier(monde.cells[1].lieux[0], {'sonde': 99.})
    assert appliquer_departs(monde) == 0  # -1 kg aurait fait franchir le seuil.
    monkeypatch.setattr(k, 'TICK_DURATION_DAYS', 2)
    monkeypatch.setattr(k, 'consommation_kg_par_habitant_par_tick', lambda nom: 3 * k.TICK_DURATION_DAYS)
    monde = _monde_departs_simple(35.)  # Ration 3 kg : réserve réelle de 35 jours.
    assert appliquer_departs(monde) == 100  # Un tick de deux jours : la part du jour, doublée.


def _monde_departs_tick():
    from sim import constants as c
    jours = ((20, 200), (20, 20), (400, 20))
    populations = ((_POPULATION_DEPARTS, 1_000_000), (_POPULATION_DEPARTS, 1_825_100),
                   (1_000_000, _POPULATION_DEPARTS))
    cellules = {cid: _cellule_bourg(cid, ps, [p * j * c.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
                for p, j in zip(ps, js)]) for cid, (ps, js) in enumerate(zip(populations, jours), 1)}
    return World(cellules, [{'a': 1, 'b': 2}, {'a': 2, 'b': 3}])


def _tick_departs_variante(ancien, nouveau):
    import inspect
    from sim import engine
    espace = {}
    exec(inspect.getsource(engine.tick).replace(ancien, nouveau), engine.__dict__, espace)
    return espace['tick']


def test_departs_tick_ordre_et_famine(monkeypatch):
    import copy
    from sim import engine, departs, constants as c
    migrer, partir, avancer, commercer = engine._apply_migration, departs.appliquer_departs, engine._avancer_compteur_ticks, engine._apply_commerce
    ordre, transports = [], []
    def migration(monde, penuries):
        migrer(monde, penuries); ordre.append('migration')
        photo[:] = [copy.deepcopy(monde)]
    def depart(monde):
        ordre.append('départs'); assert monde.ticks_ecoules == 0
        attendu = copy.deepcopy(photo[0]); nombre = partir(attendu)
        assert nombre > 0 and partir(monde) == nombre
        assert monde.to_dict() == attendu.to_dict()
        return nombre
    def compteur(monde):
        ordre.append('compteur'); avancer(monde)
    def commerce(monde, total, *args, **kw):
        commercer(monde, total, *args, **kw)
        if not args: transports.append(total[0])
    photo = []
    monkeypatch.setattr(engine, '_apply_migration', migration)
    monkeypatch.setattr(departs, 'appliquer_departs', depart)
    monkeypatch.setattr(engine, '_avancer_compteur_ticks', compteur)
    monkeypatch.setattr(engine, '_apply_commerce', commerce)
    def controler(fonction):
        ordre.clear(); photo.clear(); transports.clear()
        assert fonction(_monde_departs_tick(), random.Random(0), 0) == transports[0]
        assert ordre == ['migration', 'départs', 'compteur']
    controler(engine.tick)
    appel = '    departs.appliquer_departs(world)\n'
    for ancien, nouveau in ((appel, ''), ('    _apply_migration(world, penuries)\n\n' + appel,
            appel + '    _apply_migration(world, penuries)\n'), ('    _apply_migration(world, penuries)\n', '')):
        with pytest.raises((AssertionError, IndexError)): controler(_tick_departs_variante(ancien, nouveau))
    def famine(fonction):
        monde = _build_monde_migration_trois_cellules(); monde.cells[201].population *= 10; mouvements = []
        def observer(m, p):
            avant = m.cells[201].population; migrer(m, p)
            mouvements.append(avant - m.cells[201].population)
        with monkeypatch.context() as ctx:
            ctx.setattr(c, 'taux_annuel_de_depart', lambda: 0); ctx.setattr(departs, 'appliquer_departs', partir)
            ctx.setattr(engine, '_apply_migration', observer); ctx.setattr(engine, '_avancer_compteur_ticks', avancer)
            ctx.setattr(c, 'DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK', 0)
            fonction(monde, random.Random(0), 0)
        assert len(mouvements) == 1 and mouvements[0] > 0
    famine(engine.tick)
    with pytest.raises(AssertionError): famine(_tick_departs_variante('    _apply_migration(world, penuries)\n', ''))


def test_departs_tick_conservation_et_rejeu(monkeypatch):
    import copy
    from sim import engine, departs, constants as c
    partir = departs.appliquer_departs
    monkeypatch.setattr(engine, '_apply_mortality', lambda *a: None)
    monkeypatch.setattr(engine, '_apply_natalite', lambda *a: None)
    def course(taux, mutation=None):
        monde, rng = _monde_departs_tick(), random.Random(0)
        population = _somme_populations(monde); mouvements = [0, 0]
        def observer(m):
            avant = copy.deepcopy(m); nombre = partir(m)
            if mutation == 'habitant': m.cells[1].lieux[0].population += 1
            if mutation == 'kilo': m.cells[1].lieux[0].stocks[MARCHANDISE_NOURRITURE] += 1
            assert _somme_populations(m) == _somme_populations(avant)
            for cid, cell in m.cells.items():
                ancien = avant.cells[cid]; exclus = {'population', 'habitants_par_metier', 'lieux'}
                assert {k: v for k, v in vars(cell).items() if k not in exclus} == {k: v for k, v in vars(ancien).items() if k not in exclus}
                for lieu, a in zip(cell.lieux, ancien.lieux):
                    assert {k: v for k, v in vars(lieu).items() if k not in {'population', 'depart_remainder'}} == {k: v for k, v in vars(a).items() if k not in {'population', 'depart_remainder'}}
            assert m.stocks_mer == avant.stocks_mer
            mouvements[0] += m.cells[1].lieux[1].population > avant.cells[1].lieux[1].population
            mouvements[1] += m.cells[2].population < avant.cells[2].population
            return nombre
        with monkeypatch.context() as ctx:
            ctx.setattr(c, 'taux_annuel_de_depart', lambda: taux)
            ctx.setattr(departs, 'appliquer_departs', (lambda m: 0) if mutation == 'inerte' else observer)
            for numero in range(5):
                engine.tick(monde, rng, numero)
                assert _somme_populations(monde) == population
                for cell in monde.cells.values():
                    effectifs = [l.population for l in cell.lieux] + list(cell.habitants_par_metier.values())
                    assert cell.population == sum(l.population for l in cell.lieux) == sum(cell.habitants_par_metier.values())
                    assert all(type(n) is int and n >= 0 for n in effectifs)
        if taux: assert all(n > 0 for n in mouvements)
        return monde.to_dict()
    taux = c.taux_annuel_de_depart()
    actif = course(taux); nul = course(0)
    assert actif == course(taux)
    assert [cell['population'] for cell in actif['cells'].values()] != [cell['population'] for cell in nul['cells'].values()]
    for mutation in ('habitant', 'kilo', 'inerte'):
        with pytest.raises(AssertionError): course(taux, mutation)


def test_departs_tick_modele():
    import re
    from pathlib import Path
    from sim import constants as c
    texte = (Path(__file__).parents[1] / 'MODELE.md').read_text()
    # Lue par son nom : seul le moteur doit lire la constante, sinon le garde des constantes terminales se tait.
    attendues = (f"ECART_DE_DEPART_JOURS = {getattr(c, 'ECART_DE_DEPART_JOURS'):g}",
                 f'taux_annuel_par_tranche = {c.taux_annuel_de_depart():g}',
                 f'plafond_annuel = {c.plafond_annuel_de_depart():g}',
                 f'accueil_annuel = {c.accueil_annuel_de_depart():g}',
                 f'abondance_jours = {c.abondance_jours():g}')
    def controler(texte):
        page = texte.split('## En une page', 1)[1].split('\n## ', 1)[0]
        etapes = re.findall(r'^\d+\. \*\*([^*]+)\*\*', page, re.M)
        assert etapes[-3:] == ['Migration', 'Départs', 'Avance du compteur']
        section = texte.split('### Le mieux-vivre', 1)[1].split('\n## ', 1)[0]
        for ligne in attendues:
            assert f'`{ligne}`' in section
    controler(texte)
    for ancien, nouveau in (('15. **Départs**', '15. **Autre étape**'),
            *((ligne, ligne.rsplit(' = ', 1)[0] + ' = 9') for ligne in attendues)):
        with pytest.raises(AssertionError): controler(texte.replace(ancien, nouveau))


@pytest.mark.parametrize('population,jour', [(10000, 37), (20000, 19)])
def test_departs_report_foyer_entier_au_jour_dit(population, jour):
    from sim import constants as k
    from sim.departs import appliquer_departs
    from sim.model import ecrire_report_de_depart, lire_report_de_depart
    # Une tranche : la part du jour est le taux annuel divisé par les ticks d'une année.
    part = k.taux_annuel_de_depart() / (k.CALENDAR_DAYS_PER_YEAR / k.TICK_DURATION_DAYS)
    assert next(n for n in range(1, 1000) if n * population * part >= k.TAILLE_FOYER) == jour
    def premier_depart(avec_report):
        monde = _monde_departs_simple(30.5, population)
        for numero in range(1, 2 * jour):
            partants = appliquer_departs(monde)
            if partants: return numero, partants, monde
            if not avec_report: ecrire_report_de_depart(monde.cells[1].lieux[0], 0.)
        return None, 0, monde
    numero, partants, monde = premier_depart(True)
    assert (numero, partants) == (jour, k.TAILLE_FOYER)
    assert [l.population for l in monde.cells[1].lieux] == [population - k.TAILLE_FOYER,
                                                            _ACCUEIL_DEPARTS + k.TAILLE_FOYER]
    assert lire_report_de_depart(monde.cells[1].lieux[0]) == pytest.approx(jour * population * part - k.TAILLE_FOYER)
    # Une règle sans report ne garde rien d'un jour à l'autre : personne ne part jamais.
    with pytest.raises(AssertionError): assert premier_depart(False)[0] == jour
    assert premier_depart(False)[0] is None


def test_departs_report_oublie_sans_destination():
    import copy
    from sim.departs import appliquer_departs
    from sim.model import ecrire_report_de_depart, lire_report_de_depart
    def reports(monde):
        return [lire_report_de_depart(l) for l in monde.cells[1].lieux]
    # Cellule où personne ne peut partir : écart de 10 jours, lieu vide compris.
    monde = World({1: _cellule_bourg(1, [1000, 1000, 0], [0., _kilos_de_reserve(10, 1000), 0.])}, [])
    for lieu, report in zip(monde.cells[1].lieux, (3.5, 2., 1.5)): ecrire_report_de_depart(lieu, report)
    assert reports(monde) == [3.5, 2., 1.5]
    assert appliquer_departs(monde) == 0
    assert reports(monde) == [0., 0., 0.]
    # Cellule où d'autres partent : le plus nourri n'a aucune destination meilleure.
    pleine = World({1: _cellule_bourg(1, [1_000_000] * 3,
                                          [0., _kilos_de_reserve(50, 1_000_000), _kilos_de_reserve(100, 1_000_000)],
                                          (0,))}, [])
    for lieu in pleine.cells[1].lieux: ecrire_report_de_depart(lieu, 3.)
    assert appliquer_departs(pleine) == 55  # 40 depuis le rang 0, 15 depuis le rang 1.
    def controler(m):
        bas, milieu, haut = reports(m)
        assert haut == 0.
        assert bas == pytest.approx(4.0959, abs=1e-3) and milieu == pytest.approx(1.6986, abs=1e-3)
    controler(pleine)
    for rang, report in ((2, 3.), (0, 0.)):
        faux = copy.deepcopy(pleine)
        ecrire_report_de_depart(faux.cells[1].lieux[rang], report)
        with pytest.raises(AssertionError): controler(faux)


def test_departs_report_borne():
    import copy
    from sim import constants as k
    from sim.departs import appliquer_departs, ration_journaliere
    from sim.model import ecrire_report_de_depart, ecrire_stock_marchandise, lire_report_de_depart
    def controler(monde, total):
        for lieu in monde.cells[1].lieux:
            assert 0 <= lire_report_de_depart(lieu) < k.TAILLE_FOYER
            assert lieu.population >= 0
        assert sum(l.population for l in monde.cells[1].lieux) == total
    def jouer(population, report, facteur, appels):
        monde = _monde_departs_simple(400., population)
        source, haut = monde.cells[1].lieux
        ecrire_report_de_depart(source, report)
        if facteur: monde.facteurs_du_tick = {'departs': {(1, 0): facteur}}
        total = population + haut.population
        for _ in range(appels):
            # La réserve du lieu qui reçoit reste la même d'un appel à l'autre.
            ecrire_stock_marchandise(haut, MARCHANDISE_NOURRITURE, 400. * haut.population * ration_journaliere())
            avant = source.population
            partants = appliquer_departs(monde)
            assert partants % k.TAILLE_FOYER == 0 and partants <= avant
            assert source.population == avant - partants
            controler(monde, total)
        return monde, total
    for population in (1, 3, 7, 12, 10000, 366000, _POPULATION_DEPARTS):
        for report in (0., 2.5, 4.99):
            for facteur in (None, 1e6):
                jouer(population, report, facteur, 40)
    # La part poussée à 1 ne vide jamais plus de foyers que le lieu n'en compte ; le report repart de 0.
    for population, report, partis, restent in ((12, 4.99, 10, 2), (7, 4.99, 5, 2), (3, 4.5, 0, 3)):
        monde, total = jouer(population, report, 1e6, 1)
        assert monde.cells[1].lieux[0].population == restent == population - partis
        assert lire_report_de_depart(monde.cells[1].lieux[0]) == 0.
    # Le contrôle refuse un report hors de [0, TAILLE_FOYER) et un lieu qui perd plus qu'il n'a.
    monde, total = jouer(10000, 2.5, None, 3)
    for mutation in (lambda l: ecrire_report_de_depart(l, k.TAILLE_FOYER),
                     lambda l: ecrire_report_de_depart(l, -.5),
                     lambda l: setattr(l, 'population', -1)):
        faux = copy.deepcopy(monde)
        mutation(faux.cells[1].lieux[0])
        with pytest.raises(AssertionError): controler(faux, total)


@pytest.mark.parametrize('nom, cle, livree', [('taux_annuel_de_depart', 'taux_annuel_par_tranche', 0.005),
        ('plafond_annuel_de_depart', 'plafond_annuel', 0.03), ('accueil_annuel_de_depart', 'accueil_annuel', 0.03)])
def test_departs_taux_annuels_lus_dans_les_donnees(tmp_path, nom, cle, livree):
    from pathlib import Path
    from sim import constants as k
    lecteur = getattr(k, nom)
    assert lecteur() == livree
    assert lecteur(k._CHEMIN_DEPARTS) == livree
    assert k._CHEMIN_DEPARTS == Path(__file__).parents[2] / 'data' / 'departs.toml'
    fichier = tmp_path / 'departs.toml'
    fichier.write_text(f'{cle} = 0.01\n')
    assert lecteur(fichier) == 0.01
    fichier.write_text(f'{cle} = 0.02\n')
    assert lecteur(fichier) == 0.02
    for borne in (0, 1):
        fichier.write_text(f'{cle} = {borne}\n')
        assert lecteur(fichier) == borne
    refus = [('autre = 0.01\n', 'clé absente'), (f'{cle} = true\n', 'un nombre attendu'),
        (f'{cle} = "0.01"\n', 'un nombre attendu'), (f'{cle} = -0.01\n', 'dans [0, 1]'),
        (f'{cle} = 1.5\n', 'dans [0, 1]')]
    for texte, raison in refus:
        fichier.write_text(texte)
        with pytest.raises(ValueError) as erreur: lecteur(fichier)
        assert cle in str(erreur.value) and 'departs.toml' in str(erreur.value) and raison in str(erreur.value)
    with pytest.raises(ValueError) as erreur: lecteur(tmp_path / 'departs.toml.absent')
    assert cle in str(erreur.value) and 'departs.toml.absent' in str(erreur.value) and 'absent' in str(erreur.value)


def test_departs_toml_ouvert_une_fois_par_appel(tmp_path, monkeypatch):
    from sim import constants as k, departs
    fichier = tmp_path / 'departs.toml'
    fichier.write_text('taux_annuel_par_tranche = 0.01\nplafond_annuel = 0.02\naccueil_annuel = 0.02\nabondance_jours = 365\n')
    monkeypatch.setattr(k, '_CHEMIN_DEPARTS', fichier)
    ouvertures = []
    charger = k.tomllib.load
    def compter(flux):
        ouvertures.append(flux.name)
        return charger(flux)
    monkeypatch.setattr(k.tomllib, 'load', compter)
    with k.une_lecture_des_departs():
        assert (k.taux_annuel_de_depart(), k.plafond_annuel_de_depart()) == (0.01, 0.02)
        fichier.write_text('taux_annuel_par_tranche = 0.5\nplafond_annuel = 0.6\n')
        assert k.taux_annuel_de_depart() == 0.01, 'dans le bloc, le fichier déjà lu sert'
        autre = tmp_path / 'autre.toml'
        autre.write_text('taux_annuel_par_tranche = 0.03\n')
        assert k.taux_annuel_de_depart(autre) == 0.03, 'un chemin explicite relit son fichier'
    assert len(ouvertures) == 2
    assert (k.taux_annuel_de_depart(), k.plafond_annuel_de_depart()) == (0.5, 0.6), 'hors du bloc, chaque appel relit'
    assert len(ouvertures) == 4
    fichier.unlink()
    with k.une_lecture_des_departs(), pytest.raises(ValueError, match='taux_annuel_par_tranche.*absent'):
        k.taux_annuel_de_depart()
    fichier.write_text('taux_annuel_par_tranche = 0.01\nplafond_annuel = 0.02\naccueil_annuel = 0.02\nabondance_jours = 365\n')
    def ouvertures_d_un_appel():
        ouvertures.clear()
        departs.appliquer_departs(_monde_departs_simple(60.5))
        return len(ouvertures)
    assert ouvertures_d_un_appel() == 1
    monkeypatch.setattr(k, 'une_lecture_des_departs', __import__('contextlib').nullcontext)
    with pytest.raises(AssertionError): assert ouvertures_d_un_appel() == 1


def test_departs_abondance_lue_dans_les_donnees(tmp_path):
    from sim import constants as k
    assert k.abondance_jours() == k.abondance_jours(k._CHEMIN_DEPARTS) == 365
    fichier = tmp_path / 'departs.toml'
    for valeur in (1, 90.5):
        fichier.write_text(f'abondance_jours = {valeur}\n')
        assert k.abondance_jours(fichier) == valeur
    refus = [('autre = 1\n', 'clé absente'), ('abondance_jours = true\n', 'un nombre attendu'),
        ('abondance_jours = "365"\n', 'un nombre attendu'), ('abondance_jours = 0\n', 'strictement positif'),
        ('abondance_jours = -1\n', 'strictement positif'), ('abondance_jours = nan\n', 'strictement positif')]
    for texte, raison in refus:
        fichier.write_text(texte)
        with pytest.raises(ValueError) as erreur: k.abondance_jours(fichier)
        assert all(mot in str(erreur.value) for mot in ('abondance_jours', 'departs.toml', raison))
    with pytest.raises(ValueError, match='absent'): k.abondance_jours(tmp_path / 'departs.toml.absent')


def _source_departs_sans(ancien, nouveau):
    """L'étape livrée privée d'une règle : le module recompilé avec `nouveau` à la place d'`ancien`."""
    from pathlib import Path
    from sim import departs
    source = Path(departs.__file__).read_text(encoding='utf-8')
    assert source.count(ancien) == 1, ancien
    espace = {}
    exec(source.replace(ancien, nouveau), espace)
    return espace['appliquer_departs']


def _refuse_sans_la_regle(controle, monkeypatch, ancien, nouveau):
    from sim import departs
    with monkeypatch.context() as ctx:
        ctx.setattr(departs, 'appliquer_departs', _source_departs_sans(ancien, nouveau))
        with pytest.raises(AssertionError):
            controle()


def _populations(monde):
    return {cid: [l.population for l in sorted(c.lieux, key=lambda l: l.rang)]
            for cid, c in monde.cells.items()}


def test_departs_le_bourg_nourri_par_ses_champs_ne_se_vide_pas(monkeypatch):
    from sim.departs import appliquer_departs
    habitants = _POPULATION_DEPARTS

    def monde(faim):
        # Panier du bourg vide ; les champs ont mille jours, la voisine cent.
        accueil = _ACCUEIL_DEPARTS
        return World({1: _cellule_bourg(1, [habitants, accueil], [0., _kilos_de_reserve(1000, habitants + accueil)], faim),
                      2: _cellule_bourg(2, [1000], [_kilos_de_reserve(100, 1000)])}, [{'a': 1, 'b': 2}])

    def controler():
        from sim.departs import appliquer_departs
        nourri = monde(())
        assert appliquer_departs(nourri) == 0
        assert _populations(nourri) == {1: [habitants, _ACCUEIL_DEPARTS], 2: [1000]}
    controler()
    affame = monde((0,))
    assert appliquer_departs(affame) > 0
    assert affame.cells[1].lieux[0].population < habitants
    _refuse_sans_la_regle(controler, monkeypatch, 'moyenne = _reserve_ensemble(entrees)\n', 'moyenne = -inf\n')


def test_departs_le_champ_que_le_bourg_nourrit_reste(monkeypatch):
    habitants = _POPULATION_DEPARTS

    def monde(faim):
        # Le panier du bourg déborde pour ses mille habitants, le grand champ n'a rien : avec lui,
        # la cellule n'a que deux cents jours en moyenne.
        return World({1: _cellule_bourg(1, [_ACCUEIL_DEPARTS, habitants],
                                        [_kilos_de_reserve(200, _ACCUEIL_DEPARTS + habitants), 0.], faim),
                      2: _cellule_bourg(2, [1000], [_kilos_de_reserve(100, 1000)])}, [{'a': 1, 'b': 2}])

    def controler():
        from sim.departs import appliquer_departs
        # Le champ, sans faim, compte sur ces deux cents jours : le bourg peut les lui rendre.
        nourri = monde(())
        assert appliquer_departs(nourri) == 0
        assert _populations(nourri) == {1: [_ACCUEIL_DEPARTS, habitants], 2: [1000]}
    controler()
    from sim.departs import appliquer_departs
    affame = monde((1,))
    assert appliquer_departs(affame) > 0
    assert affame.cells[1].lieux[1].population < habitants
    _refuse_sans_la_regle(controler, monkeypatch, 'appui = rendu if rang else moyenne\n', 'appui = -inf\n')


def test_departs_le_bourg_n_attire_que_pour_la_reserve_de_sa_cellule(monkeypatch):
    habitants = _POPULATION_DEPARTS

    def monde(jours_de_cellule):
        # La source, sans vivres, voisine un bourg plein aux champs vides.
        return World({1: _cellule_bourg(1, [habitants], [0.]),
                      2: _cellule_bourg(2, [_ACCUEIL_DEPARTS, 9000],
                                        [_kilos_de_reserve(jours_de_cellule, _ACCUEIL_DEPARTS + 9000), 0.])},
                     [{'a': 1, 'b': 2}])

    def controler():
        from sim.departs import appliquer_departs
        # Trois cents jours au panier du bourg, trente pour la cellule : rien de plus que le seuil.
        assert appliquer_departs(monde(30.)) == 0
        riche = monde(61.)
        assert appliquer_departs(riche) == 100
        assert _populations(riche)[1] == [habitants - 100]
    controler()
    _refuse_sans_la_regle(controler, monkeypatch, 'attrait = ensemble\n', 'pass\n')


def test_departs_au_dela_de_l_abondance_rien_n_attire_plus(monkeypatch):
    habitants = _POPULATION_DEPARTS

    def controler():
        from sim.departs import appliquer_departs
        # Un an de pain chez soi, cinq chez la voisine : personne ne part.
        for chez_soi, ailleurs, attendu in ((365., 1900., 0), (900., 1900., 0), (300., 1900., 100), (300., 365., 100)):
            monde = World({1: _cellule_bourg(1, [habitants], [_kilos_de_reserve(chez_soi, habitants)]),
                           2: _cellule_bourg(2, [_ACCUEIL_DEPARTS], [_kilos_de_reserve(ailleurs, _ACCUEIL_DEPARTS)])},
                          [{'a': 1, 'b': 2}])
            assert appliquer_departs(monde) == attendu, (chez_soi, ailleurs)
    controler()
    from sim import constants as k
    with monkeypatch.context() as ctx:
        ctx.setattr(k, 'abondance_jours', lambda: float('inf'))
        with pytest.raises(AssertionError): controler()


def test_departs_sans_bourg_dans_la_photo_chaque_champ_garde_sa_reserve():
    from sim.departs import appliquer_departs
    habitants = _POPULATION_DEPARTS
    # Le bourg vide tient mille jours de grain : il n'est ni destination ni appui.
    accueil = _ACCUEIL_DEPARTS
    monde = World({1: _cellule_bourg(1, [0, habitants, accueil],
                                     [_kilos_de_reserve(1000, habitants), 0., _kilos_de_reserve(61, accueil)])}, [])
    assert appliquer_departs(monde) == 100
    assert _populations(monde) == {1: [0, habitants - 100, accueil + 100]}


def _monde_qui_attire(voisins, jours=400.):
    """Un bourg nourri de `jours` jours au centre, sans vivres autour : une cellule voisine par entrée de `voisins`."""
    cellules = {1: _cellule_bourg(1, [1000], [_kilos_de_reserve(jours, 1000)])}
    for cid, habitants in enumerate(voisins, 2):
        cellules[cid] = _cellule_bourg(cid, [habitants], [0.], (0,))
    return World(cellules, [{'a': 1, 'b': cid} for cid in cellules if cid != 1])


def _un_an_d_accueil(monde):
    """Les habitants du bourg qui attire après un an de départs, son grain refait chaque jour à 400 jours."""
    from sim.departs import appliquer_departs, ration_journaliere
    from sim.model import ecrire_stock_marchandise
    bourg = monde.cells[1].lieux[0]
    for _ in range(365):
        ecrire_stock_marchandise(bourg, MARCHANDISE_NOURRITURE, 400. * bourg.population * ration_journaliere())
        appliquer_departs(monde)
    return bourg.population


def test_departs_un_lieu_n_accueille_pas_plus_qu_il_ne_loge(monkeypatch):
    from sim import constants as k
    # Deux cent mille habitants autour de mille : à eux seuls, ils le combleraient en quelques jours.
    voisins = [100_000, 100_000]
    borne = 1000 * (1 + k.accueil_annuel_de_depart() / 365) ** 365
    def controler():
        monde = _monde_qui_attire(voisins)
        arrive = _un_an_d_accueil(monde)
        assert 1000 < arrive <= borne
        assert _somme_populations(monde) == 1000 + sum(voisins)
    controler()
    # Sans la réduction des départs, le bourg enfle bien au-delà.
    _refuse_sans_la_regle(controler, monkeypatch, 'part *= reduits.get(id(lieu_arrivee), 1.0)\n', 'pass\n')


def test_departs_la_place_se_partage_a_proportion(monkeypatch):
    from sim.departs import appliquer_departs
    from sim.model import lire_report_de_depart
    # Une destination de 365 000 habitants loge trente personnes par jour ; deux sources en enverraient 30 et 90.
    def monde():
        cellules = {1: _cellule_bourg(1, [365_000], [_kilos_de_reserve(400, 365_000)]),
                    2: _cellule_bourg(2, [365_000], [0.], (0,)),
                    3: _cellule_bourg(3, [1_095_000], [0.], (0,))}
        return World(cellules, [{'a': 1, 'b': 2}, {'a': 1, 'b': 3}])
    def controler():
        from sim.departs import appliquer_departs
        m = monde()
        appliquer_departs(m)
        partis = [365_000 - m.cells[2].lieux[0].population, 1_095_000 - m.cells[3].lieux[0].population]
        voulus = [p + lire_report_de_depart(m.cells[cid].lieux[0]) for p, cid in zip(partis, (2, 3))]
        assert voulus == pytest.approx([7.5, 22.5])
    controler()
    _refuse_sans_la_regle(controler, monkeypatch, 'part *= reduits.get(id(lieu_arrivee), 1.0)\n', 'pass\n')


def test_departs_sous_la_borne_rien_ne_change(monkeypatch):
    import copy
    from sim.departs import appliquer_departs
    monde = _monde_departs_conservation()
    temoin = copy.deepcopy(monde)
    partants = appliquer_departs(monde)
    sans_borne = _source_departs_sans('if somme > place:\n', 'if False:\n')
    assert partants == sans_borne(temoin) > 0
    assert monde.to_dict() == temoin.to_dict()


def test_migration_les_refugies_se_partagent_selon_la_nourriture(monkeypatch):
    from sim import engine, lieux

    def monde(stocks):
        return World({1: _cellule_bourg(1, [2000], [0.], (0,)),
                      2: _cellule_bourg(2, [10, 20, 30], stocks)}, [{'a': 1, 'b': 2}])

    def controler():
        m = monde([100., 300., 100.])
        engine._apply_migration(m, {1: 1.})
        assert _populations(m) == {1: [1980], 2: [14, 32, 34]}
        _conserver_bourg(m)
        # Un panier vide ne reçoit personne, le bourg pas davantage qu'un champ.
        m = monde([0., 300., 100.])
        engine._apply_migration(m, {1: 1.})
        assert _populations(m) == {1: [1980], 2: [10, 35, 35]}
        _conserver_bourg(m)
    controler()
    # Un reste d'arrondi au panier de la cellule, sans un grain dans ses lieux : personne ne se perd.
    m = monde([0., 0., 0.])
    m.cells[2].food_stock_kg = 1e-9
    engine._apply_migration(m, {1: 1.})
    assert sum(_populations(m)[2]) == 80
    # Contre-épreuve : des arrivées versées au rang 0 sont refusées.
    monkeypatch.setattr(lieux, 'partager', lambda total, poids: [total] + [0] * (len(poids) - 1))
    with pytest.raises(AssertionError): controler()


def _monde_apres_chauffe():
    monde, rng = World.charger(0), random.Random(0)
    for numero in range(5):
        tick(monde, rng, numero_tick=numero)
    return monde


def test_raccourci_voisines(monkeypatch):
    from copy import deepcopy
    from sim import engine
    monde = _monde_apres_chauffe()
    surplus = {cid: engine._surplus_nourriture_tick(cell.population, cell.food_stock_kg)
               for cid, cell in monde.cells.items()}

    def controler(table):
        for cid in monde.cells:
            attendu = engine._voisins_avec_surplus(monde, cid, surplus)
            assert list(engine._voisins_avec_surplus(monde, cid, surplus, table).items()) == list(attendu.items())

    table = engine._voisines_terrestres(monde)
    controler(table)
    surplus = {cid: float(rang % 3 - 1) for rang, cid in enumerate(monde.cells)}
    controler(table)
    # Tous positifs ensuite, pour rendre chaque voisine ajoutée observable.
    surplus = {cid: float(rang + 1) for rang, cid in enumerate(monde.cells)}
    controler(table)
    a = next(iter(monde.cells))
    b = next(cid for cid in monde.cells if cid != a and cid not in table[a])
    monde.adjacency.extend([{'a': a, 'b': b}, {'a': b, 'b': a}, {'a': a, 'b': a}])
    with pytest.raises(AssertionError):
        controler(table)  # Une table conservée au tick suivant ment.
    controler(engine._voisines_terrestres(monde))
    rapide, ancien = deepcopy(monde), deepcopy(monde)
    engine._apply_migration(rapide, {})
    voisins = engine._voisins_avec_surplus
    monkeypatch.setattr(engine, '_voisins_avec_surplus',
                        lambda monde, cid, surplus, table=None: voisins(monde, cid, surplus))
    engine._apply_migration(ancien, {})
    assert rapide.to_dict() == ancien.to_dict()
    print(f'cellules comparées={len(monde.cells)} ; doublons, boucle et table périmée contrôlés')
    assert len(monde.cells) > 0


def test_raccourci_capacites(monkeypatch):
    from sim import engine, constants as k
    monde = _monde_apres_chauffe()

    def controler():
        index = engine._index_aretes(monde)
        for edge in monde.adjacency:
            assert engine._arete_adjacence(monde, edge['a'], edge['b'], index) is engine._arete_adjacence(monde, edge['a'], edge['b'])
        attendu = engine._capacites_aretes(monde)
        resultat = engine._initialiser_capacite_aretes(monde)
        assert list(resultat.items()) == list(attendu.items())
        assert [v.hex() for v in resultat.values()] == [v.hex() for v in attendu.values()]
        assert len(resultat) > 0
        return resultat

    avant = controler()
    edge = next(e for e in monde.adjacency if e['a'] in monde.cells and e['b'] in monde.cells)
    a, b = edge['a'], edge['b']
    monde.adjacency.append({'a': b, 'b': a, 'shared_length_m': 0.0})
    monde.plans[a].rues.append(_rue_route(porte=b))
    monkeypatch.setattr(k, 'FACTEUR_TRANSPORT_PLAINE', k.FACTEUR_TRANSPORT_PLAINE / 2)
    apres = controler()
    with pytest.raises(AssertionError):
        assert list(avant.items()) == list(apres.items())
    # Le repli nul, même entier ou signé, rend le flottant +0.0 historique.
    monde.adjacency = [{'a': a, 'b': b}]
    monde.plans[a].rues.clear()
    for nul in (0, -0.0):
        monkeypatch.setattr(k, 'TRADE_CAPACITY_KG_PER_EDGE_PER_TICK', nul)
        controler()
    print(f'arêtes comparées={len(apres)} ; première entrée, routes et constantes relues')


def test_raccourci_offres_maritimes(monkeypatch):
    from copy import deepcopy
    from sim import engine
    from sim.model import copier_panier
    monde = _monde_apres_chauffe()
    rapide, ancien = deepcopy(monde), deepcopy(monde)
    totaux = [[0.0], [0.0]]
    engine._apply_commerce(rapide, totaux[0])
    engine._apply_commerce(ancien, totaux[1], limiter_offres_maritimes=False)

    def controler(resultat):
        assert resultat.to_dict() == ancien.to_dict()
        assert resultat.stocks_mer == ancien.stocks_mer
        for cid, cell in resultat.cells.items():
            reference = ancien.cells[cid]
            for lieu, autre in zip([cell, *cell.lieux], [reference, *reference.lieux]):
                assert list(copier_panier(lieu).items()) == list(copier_panier(autre).items())

    controler(rapide)
    assert totaux[0] == totaux[1]
    # Oublier une offre côtière doit être détecté par la même comparaison.
    planifier = engine._planifier_expedition
    monkeypatch.setattr(engine, '_planifier_expedition', lambda *a, **kw: {})
    fautif = deepcopy(monde)
    engine._apply_commerce(fautif, [0.0])
    with pytest.raises(AssertionError):
        controler(fautif)
    monkeypatch.setattr(engine, '_planifier_expedition', planifier)
    print(f'cellules et paniers comparés={len(monde.cells)} ; offre côtière oubliée détectée')
    assert len(monde.cells) > 0


def test_raccourci_cles():
    from sim import engine
    monde = _monde_apres_chauffe()
    for edge in monde.adjacency:
        for a, b in ((edge['a'], edge['b']), (edge['b'], edge['a'])):
            assert engine._cle_arête(a, b) == engine._cle_arête(a, b, raccourci=False)
    a, b = sorted((monde.adjacency[0]['a'], monde.adjacency[0]['b']))
    assert a != b
    with pytest.raises(AssertionError):
        assert engine._cle_arête(a, b) == (b, a)
    assert monde.adjacency
    print(f'clés comparées={2 * len(monde.adjacency)}, orientation fautive détectée')


def test_raccourci_contexte_maritime():
    from sim import engine, constants as k
    monde = _monde_apres_chauffe()
    aretes = engine._aretes_maritimes_du_monde(monde)
    ancien = engine._initialiser_contexte_maritime(monde)
    rapide = engine._initialiser_contexte_maritime(monde, aretes)
    assert rapide == ancien and list(rapide) == list(ancien)
    assert list(rapide['aretes_par_cellule']) == list(ancien['aretes_par_cellule'])
    for cid, entrees in rapide['aretes_par_cellule'].items():
        for a, b in zip(entrees, ancien['aretes_par_cellule'][cid]):
            assert a == b and a[2] is b[2]
    nouvelle = dict(aretes[0][2])
    nouvelle['shared_length_m'] += k.METRES_PAR_KM
    monde.adjacency.append(nouvelle)
    frais = engine._initialiser_contexte_maritime(monde)
    with pytest.raises(AssertionError):
        assert engine._initialiser_contexte_maritime(monde, aretes) == frais
    assert engine._initialiser_contexte_maritime(monde, engine._aretes_maritimes_du_monde(monde)) == frais
    assert len(aretes) > 0
    print(f'arêtes maritimes comparées={len(aretes)}, façade ajoutée détectée')


def test_topologie_gardee_rebatie_et_hors_sauvegarde(monkeypatch):
    import copy, hashlib, json
    from collections import defaultdict
    from sim import engine
    comptes = {'maritimes': 0, 'voisines': 0, 'refus': 0}

    def controler(monde, refus=False):
        attendues = [(e['a'], e['b'], engine._cle_arête(e['a'], e['b']))
                     for e in monde.adjacency if e['a'] in monde.cells and e['b'] in monde.cells]
        assert engine._topologie(monde)['terrestres'] == attendues
        voisines = defaultdict(list)
        for a, b, _ in attendues:
            voisines[a].append(b)
            if a != b:
                voisines[b].append(a)
        assert dict(voisines) == engine._voisines_terrestres(monde)
        try:
            attendues_maritimes = engine._aretes_maritimes_du_monde(monde)
        except engine.NoeudsMerMultiplesError:
            # Une cellule retirée fait d'un voisin terrestre un second noeud de mer : le bassin est refusé.
            assert refus, 'bassin refusé sans que le test le prévoie'
            with pytest.raises(engine.NoeudsMerMultiplesError):
                engine._aretes_maritimes_gardees(monde)
            assert getattr(monde, '_topologie_de_la_carte')['maritimes'] is None
            comptes['refus'] += 1
            return
        assert engine._aretes_maritimes_gardees(monde) == attendues_maritimes
        assert len(attendues_maritimes) > 0 and len(voisines) > 0
        comptes['maritimes'], comptes['voisines'] = len(attendues_maritimes), len(voisines)

    def empreinte(monde):
        return hashlib.sha256(json.dumps(monde.to_dict(), sort_keys=True).encode()).hexdigest()

    def voisines_non_liees(monde):
        table = engine._voisines_terrestres(monde)
        a = next(iter(monde.cells))
        return a, next(cid for cid in monde.cells if cid != a and cid not in table.get(a, ()))

    monde = _monde_apres_chauffe()
    tick(monde, random.Random(0), numero_tick=monde.ticks_ecoules)
    controler(monde)
    # Une arête neuve dans la même liste : la garde se rebâtit.
    a, b = voisines_non_liees(monde)
    monde.adjacency.append({'a': a, 'b': b})
    controler(monde)
    assert b in engine._voisines_terrestres(monde)[a]
    # Une autre liste de même longueur : l'ordre changé se voit.
    avant = list(engine._topologie(monde)['terrestres'])
    monde.adjacency = list(reversed(monde.adjacency))
    controler(monde)
    assert engine._topologie(monde)['terrestres'] != avant
    # Une cellule retirée d'une copie ne change pas le monde d'origine.
    voisines = engine._voisines_terrestres(monde)
    cid = next(c for c, _, _ in engine._aretes_maritimes_gardees(monde) if voisines.get(c))
    copie = copy.deepcopy(monde)
    del copie.cells[cid]
    controler(copie, refus=True)
    assert comptes['refus'] == 1
    assert cid not in engine._voisines_terrestres(copie)
    controler(monde)
    assert cid in engine._voisines_terrestres(monde)
    # La garde ne passe pas par la sérialisation canonique du monde : même empreinte sans elle et rebâtie.
    avant = empreinte(monde)
    assert '_topologie_de_la_carte' not in json.dumps(monde.to_dict(), sort_keys=True)
    del monde._topologie_de_la_carte
    assert empreinte(monde) == avant
    engine._topologie(monde)
    engine._aretes_maritimes_gardees(monde)
    assert empreinte(monde) == avant
    # Contre-épreuve : une garde jamais rebâtie laisse passer une arête neuve, et le contrôle le voit.
    with monkeypatch.context() as contexte:
        original = engine._topologie

        def figee(world):
            garde = getattr(world, '_topologie_de_la_carte', None)
            return garde if garde is not None else original(world)
        contexte.setattr(engine, '_topologie', figee)
        neuf = _monde_apres_chauffe()
        controler(neuf)
        a, b = voisines_non_liees(neuf)
        neuf.adjacency.append({'a': a, 'b': b})
        with pytest.raises(AssertionError):
            controler(neuf)
    print(f'arêtes maritimes comparées={comptes["maritimes"]}, cellules à voisines={comptes["voisines"]} ; '
          'ajout, liste remplacée et cellule retirée rebâtis, garde hors sauvegarde')


# --- Une ville affamée garde sa réserve -------------------------
#
# Niveau 2 (jeu/data/commerce.toml). Une ville dont les champs ne la nourrissent
# pas garde N jours de sa ration (N = 21) et n'exporte que le reste. Les petits mondes ci-dessous sont
# posés à la main ; `populations_soutenables` y est posé à la main aussi.

_SOURCE_DE_LA_RESERVE, _RECEVEUSE_DE_LA_RESERVE = 301, 302


def _poser_reserve(monkeypatch, jours):
    import sim.constants as constantes
    monkeypatch.setattr(constantes, "reserve_ville_affamee_jours", lambda chemin=None: jours)


def _paire_de_la_reserve(jours_de_ration_source, soutenable_source=50.0, pop_receveuse=50, soutenables=True):
    """Une source de 100 habitants (ration 200 kg) voisine par terre d'une receveuse vide."""
    from sim.model import ecrire_stock_marchandise
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    source = Cell(cell_id=_SOURCE_DE_LA_RESERVE, area_km2=0.0, population=100, stocks={},
                  hunger_ticks=0, food_deficit_kg=0.0)
    receveuse = Cell(cell_id=_RECEVEUSE_DE_LA_RESERVE, area_km2=0.0, population=pop_receveuse, stocks={},
                     hunger_ticks=0, food_deficit_kg=0.0)
    ecrire_stock_marchandise(source, MARCHANDISE_NOURRITURE, 100 * ration * jours_de_ration_source)
    ecrire_stock_marchandise(receveuse, MARCHANDISE_NOURRITURE, 0.0)
    monde = World(cells={_SOURCE_DE_LA_RESERVE: source, _RECEVEUSE_DE_LA_RESERVE: receveuse},
                  adjacency=[{"a": _SOURCE_DE_LA_RESERVE, "b": _RECEVEUSE_DE_LA_RESERVE, "kind": "land",
                              "shared_length_m": 5000.0}])
    if soutenables:
        monde.populations_soutenables = {_SOURCE_DE_LA_RESERVE: soutenable_source,
                                         _RECEVEUSE_DE_LA_RESERVE: float(pop_receveuse)}
    return monde


def _stock_de_la_reserve(monde, cid):
    from sim.model import lire_stock_marchandise
    return lire_stock_marchandise(monde.cells[cid], MARCHANDISE_NOURRITURE)


def _envoi_de_la_reserve(monde):
    """Kilogrammes que la source a envoyés pendant un commerce."""
    avant = _stock_de_la_reserve(monde, _SOURCE_DE_LA_RESERVE)
    _apply_commerce(monde, [0.0])
    return avant - _stock_de_la_reserve(monde, _SOURCE_DE_LA_RESERVE)


def test_reserve_ville_affamee_source_sous_sa_reserve_n_envoie_rien(monkeypatch):
    """10 jours de ration sous une réserve de 30 : la source garde son stock au kilo près."""
    _poser_reserve(monkeypatch, 30)
    monde = _paire_de_la_reserve(10)
    avant = _stock_de_la_reserve(monde, _SOURCE_DE_LA_RESERVE)
    assert _envoi_de_la_reserve(monde) == 0.0
    assert _stock_de_la_reserve(monde, _SOURCE_DE_LA_RESERVE) == avant
    assert _stock_de_la_reserve(monde, _RECEVEUSE_DE_LA_RESERVE) == 0.0


def test_reserve_ville_affamee_contre_epreuves_de_la_source_sous_sa_reserve(monkeypatch):
    """Contre-épreuves : avec 1 jour, ou sans relevé des champs, le grain part comme avant."""
    sans_releve = _paire_de_la_reserve(10, soutenables=False)
    assert sans_releve.populations_soutenables is None
    _poser_reserve(monkeypatch, 365)
    envoi_sans_releve = _envoi_de_la_reserve(sans_releve)
    assert envoi_sans_releve > 0.0
    _poser_reserve(monkeypatch, 1)
    envoi_un_jour = _envoi_de_la_reserve(_paire_de_la_reserve(10))
    assert envoi_un_jour > 0.0
    assert envoi_un_jour == envoi_sans_releve  # égalité exacte, pas une tolérance


def test_reserve_ville_affamee_source_au_dessus_de_sa_reserve_envoie_le_besoin(monkeypatch):
    """40 jours sous une réserve de 30 : elle envoie le besoin du jour, sans passer sous la réserve."""
    _poser_reserve(monkeypatch, 30)
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    monde = _paire_de_la_reserve(40)
    assert _envoi_de_la_reserve(monde) == 50 * ration  # le besoin d'un jour de la receveuse
    assert _stock_de_la_reserve(monde, _SOURCE_DE_LA_RESERVE) >= 100 * ration * 30
    # Une receveuse que rien ne comble : la source se vide jusqu'à sa réserve, pas plus.
    monde = _paire_de_la_reserve(40, pop_receveuse=100_000)
    plancher = 100 * ration * 30
    pas_envoyes = []
    for _ in range(12):
        monde.cells[_RECEVEUSE_DE_LA_RESERVE].stocks[MARCHANDISE_NOURRITURE] = 0.0
        pas_envoyes.append(_envoi_de_la_reserve(monde))
        assert _stock_de_la_reserve(monde, _SOURCE_DE_LA_RESERVE) >= plancher - TOLERANCE
    assert pas_envoyes[0] > 0.0 and pas_envoyes[-1] == 0.0
    assert _stock_de_la_reserve(monde, _SOURCE_DE_LA_RESERVE) == pytest.approx(plancher, abs=TOLERANCE)


def test_reserve_ville_affamee_source_qui_se_nourrit_garde_sa_ration_seule(monkeypatch):
    """Soutenable 100 ≥ population 100 : la réserve de 365 jours ne change rien à ce qu'elle envoie."""
    _poser_reserve(monkeypatch, 365)
    envoi_365 = _envoi_de_la_reserve(_paire_de_la_reserve(10, soutenable_source=100.0))
    _poser_reserve(monkeypatch, 1)
    envoi_1 = _envoi_de_la_reserve(_paire_de_la_reserve(10, soutenable_source=100.0))
    assert envoi_365 > 0.0
    assert envoi_365 == envoi_1


def test_reserve_ville_affamee_qui_manque_recoit_toujours_son_besoin(monkeypatch):
    """Une cellule affamée sous un jour de ration reçoit son besoin d'une voisine qui se nourrit."""
    from sim.model import ecrire_stock_marchandise
    _poser_reserve(monkeypatch, 30)
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    monde = _paire_de_la_reserve(0)  # la source du petit monde devient ici la voisine bien nourrie
    voisine = monde.cells[_SOURCE_DE_LA_RESERVE]
    voisine.population = 100
    ecrire_stock_marchandise(voisine, MARCHANDISE_NOURRITURE, 100 * ration * 40)
    manquante = monde.cells[_RECEVEUSE_DE_LA_RESERVE]
    manquante.population = 100
    ecrire_stock_marchandise(manquante, MARCHANDISE_NOURRITURE, 100 * ration / 2)
    monde.populations_soutenables = {_SOURCE_DE_LA_RESERVE: 100.0, _RECEVEUSE_DE_LA_RESERVE: 50.0}
    _apply_commerce(monde, [0.0])
    assert _stock_de_la_reserve(monde, _RECEVEUSE_DE_LA_RESERVE) == 100 * ration  # son besoin : la moitié de sa ration


def test_reserve_ville_affamee_dictionnaire_sans_la_source_nomme_son_cell_id(monkeypatch):
    """Contre-épreuve : le relevé qui ne porte pas la source lève une erreur qui la nomme."""
    _poser_reserve(monkeypatch, 30)
    monde = _paire_de_la_reserve(10)
    del monde.populations_soutenables[_SOURCE_DE_LA_RESERVE]
    with pytest.raises(ValueError, match=str(_SOURCE_DE_LA_RESERVE)):
        _apply_commerce(monde, [0.0])


def _ecrire_commerce_toml_de_la_reserve(tmp_path, contenu):
    chemin = tmp_path / "commerce.toml"
    chemin.write_text(contenu, encoding="utf-8")
    return chemin


def test_reserve_ville_affamee_donnee_du_depot():
    """Le fichier du dépôt dit 21 jours, et dit son niveau."""
    import sim.constants as constantes
    chemin = constantes._CHEMIN_COMMERCE
    assert chemin.name == "commerce.toml" and chemin.parent.name == "data"
    assert constantes.reserve_ville_affamee_jours() == 21
    texte = chemin.read_text(encoding="utf-8")
    assert "niveau 2" in texte and "reserve_ville_affamee_jours" in texte


@pytest.mark.parametrize("ligne", ["reserve_ville_affamee_jours = 0", "reserve_ville_affamee_jours = -3",
                                   "reserve_ville_affamee_jours = 2.5", 'reserve_ville_affamee_jours = "365"',
                                   "reserve_ville_affamee_jours = true", "autre_cle = 30", ""])
def test_reserve_ville_affamee_donnee_refuse_une_valeur_invalide(tmp_path, ligne):
    import sim.constants as constantes
    chemin = _ecrire_commerce_toml_de_la_reserve(tmp_path, ligne + "\n")
    with pytest.raises(ValueError, match="reserve_ville_affamee_jours"):
        constantes.reserve_ville_affamee_jours(chemin)
    # Contre-épreuve : une valeur entière valide, dans le même fichier, passe.
    chemin = _ecrire_commerce_toml_de_la_reserve(tmp_path, "reserve_ville_affamee_jours = 7\n")
    assert constantes.reserve_ville_affamee_jours(chemin) == 7


def test_reserve_ville_affamee_donnee_refuse_un_fichier_absent(tmp_path):
    import sim.constants as constantes
    with pytest.raises(ValueError, match="reserve_ville_affamee_jours"):
        constantes.reserve_ville_affamee_jours(tmp_path / "absent.toml")


def test_reserve_ville_affamee_donnee_relue_a_chaque_appel(tmp_path):
    import sim.constants as constantes
    chemin = _ecrire_commerce_toml_de_la_reserve(tmp_path, "reserve_ville_affamee_jours = 7\n")
    assert constantes.reserve_ville_affamee_jours(chemin) == 7
    chemin.write_text("reserve_ville_affamee_jours = 9\n", encoding="utf-8")
    assert constantes.reserve_ville_affamee_jours(chemin) == 9


# Les épreuves du monde de 1400. Avec 21 jours de réserve et la soudure (212
# jours de ration au 1er janvier), rien ne change en janvier : la réserve ne
# mord que lorsqu'une ville affamée a mangé son grenier jusqu'à elle. Avec
# 21 jours (graine 0, IA active) : Alexandrie à partir du
# 123e jour, Le Caire du 130e, Gand du 307e. L'épreuve joue donc 365 jours, deux fois.
_JOURS_DE_L_EPREUVE_DE_LA_RESERVE = 365


class _SuiviDeLaReserve:
    """Ce que l'appel extérieur de `_apply_commerce` fait, jour par jour, aux cellules affamées."""

    def __init__(self, monde, jours_de_reserve, tricher=None):
        import sim.constants as constantes
        self.ration = constantes.consommation_kg_par_habitant_par_tick(MARCHANDISE_NOURRITURE)
        self.reserve = jours_de_reserve
        self.tricher = tricher
        self.affamees = sorted(cid for cid, cellule in monde.cells.items()
                               if cellule.population > monde.populations_soutenables[cid])
        self.sorties = {cid: [] for cid in self.affamees}
        self.stocks = {cid: [] for cid in self.affamees}
        self.sous_la_garde = []
        self.appels = 0
        self.profondeur = 0

    def enveloppe(self, origine):
        def commerce(monde, total, *args, **kwargs):
            if self.profondeur:  # le maillon se rappelle par marchandise : seul l'appel du tick compte
                return origine(monde, total, *args, **kwargs)
            self.profondeur += 1
            try:
                self._mesurer(monde, origine, total, args, kwargs)
            finally:
                self.profondeur -= 1
        return commerce

    def _mesurer(self, monde, origine, total, args, kwargs):
        import math
        from sim.model import contenus_des_paniers, lire_stock_marchandise
        from sim.world import lire_stock_mer
        nourriture = MARCHANDISE_NOURRITURE
        masse_avant = math.fsum(max(0.0, lire_stock_marchandise(c, nourriture)) for c in monde.cells.values())
        masse_avant += max(0.0, lire_stock_mer(monde, nourriture))
        avant = {cid: lire_stock_marchandise(monde.cells[cid], nourriture) for cid in self.affamees}
        # Affamée jour par jour, comme le moteur : la famine peut faire passer une cellule sous ce
        # que ses champs nourrissent (Gand vers le 358e jour), et elle n'a plus alors que sa ration.
        garde = {cid: (max(1, self.reserve) if monde.cells[cid].population > monde.populations_soutenables[cid]
                       else 1) * monde.cells[cid].population * self.ration
                 for cid in self.affamees}
        origine(monde, total, *args, **kwargs)
        if self.tricher is not None:
            self.tricher(monde)
        masse_apres = math.fsum(max(0.0, lire_stock_marchandise(c, nourriture)) for c in monde.cells.values())
        masse_apres += max(0.0, lire_stock_mer(monde, nourriture))
        assert abs(masse_apres - masse_avant) <= 1e-9 * masse_avant, (
            f"masse non conservée au commerce n° {self.appels} : {masse_avant} → {masse_apres}")
        for cid in self.affamees:
            apres = lire_stock_marchandise(monde.cells[cid], nourriture)
            self.sorties[cid].append(max(0.0, avant[cid] - apres))
            if apres < min(avant[cid], garde[cid]) - 1e-9 * garde[cid]:
                self.sous_la_garde.append((cid, self.appels, avant[cid], apres, garde[cid]))
            if apres <= avant[cid]:  # ne reçoit rien : ses lieux portent exactement son stock
                lieux = monde.cells[cid].lieux
                if lieux:
                    assert math.fsum(contenus_des_paniers(lieux, nourriture)) == pytest.approx(
                        apres, rel=1e-9), f"cellule {cid} : les paniers de ses lieux ≠ son stock"
        self.appels += 1

    def noter_la_fin_du_jour(self, monde):
        from sim.model import lire_stock_marchandise
        for cid in self.affamees:
            self.stocks[cid].append(lire_stock_marchandise(monde.cells[cid], MARCHANDISE_NOURRITURE))


def _jouer_de_la_reserve(monde, jours, jours_de_reserve, monkeypatch, tricher=None):
    """Graine 0, l'IA active, aucun geste du joueur (comme l'épreuve de la soudure)."""
    from sim import engine
    from sim.capitales import toutes_les_maisons_de_l_ia
    from sim.ia import jouer_ia
    suivi = _SuiviDeLaReserve(monde, jours_de_reserve, tricher)
    with monkeypatch.context() as m:
        m.setattr(engine, "_apply_commerce", suivi.enveloppe(engine._apply_commerce))
        rng, releve = random.Random(0), []
        maisons = toutes_les_maisons_de_l_ia(monde)
        for _ in range(jours):
            jouer_ia(monde, releve, maisons)
            engine.tick(monde, rng, monde.ticks_ecoules)
            suivi.noter_la_fin_du_jour(monde)
    return suivi


@pytest.fixture(scope="module")
def _epreuve_de_la_reserve():
    """Deux copies du monde de 1400 : la réserve du dépôt, puis le commerce d'avant (N = 1)."""
    import copy
    import sim.constants as constantes
    from sim.tests.amorcage_d_avant import couper_l_appel_des_villes, garder_le_commerce_d_avant
    depart = World.charger(0)
    assert depart.populations_soutenables, "échantillon vide : le monde ne relève aucune population soutenable"
    jours_de_reserve = constantes.reserve_ville_affamee_jours()
    villes = depart.attribution_villes.placees
    monkeypatch = pytest.MonkeyPatch()
    try:
        with monkeypatch.context() as sans_appel:
            # Cette épreuve éprouve la réserve seule, contre N = 1. L'appel des villes
            # affamées change janvier ; il a ses propres épreuves (`test_grain_monte_vers_les_villes_un_an`).
            couper_l_appel_des_villes(sans_appel)
            avec = _jouer_de_la_reserve(copy.deepcopy(depart), _JOURS_DE_L_EPREUVE_DE_LA_RESERVE, jours_de_reserve, monkeypatch)
        with monkeypatch.context() as ancien:
            garder_le_commerce_d_avant(ancien)
            assert constantes.reserve_ville_affamee_jours() == 1
            sans = _jouer_de_la_reserve(copy.deepcopy(depart), _JOURS_DE_L_EPREUVE_DE_LA_RESERVE, jours_de_reserve, monkeypatch)
    finally:
        monkeypatch.undo()
    return depart, villes, jours_de_reserve, avec, sans


def test_conservation_ville_affamee_masse_et_paniers(_epreuve_de_la_reserve):
    """À chaque commerce du tick, la masse (cellules + bassin) est conservée et les lieux disent le stock.

    Les vérifications vivent dans l'enveloppe qui a joué la copie à réserve : un seul écart l'aurait
    fait échouer la fixture. On vérifie ici qu'elle a bien joué tous les jours.
    """
    _, _, _, avec, _ = _epreuve_de_la_reserve
    assert avec.appels == _JOURS_DE_L_EPREUVE_DE_LA_RESERVE


def test_conservation_ville_affamee_contre_epreuve_un_kilo_ajoute_est_vu(monkeypatch):
    """Contre-épreuve : 1 t ajoutée au panier de Gand après le commerce fait échouer la vérification."""
    import sim.constants as constantes
    monde = World.charger(0)
    gand = monde.attribution_villes.placees["Gand"]

    def tricher(m):
        panier = m.cells[gand]
        panier.stocks[MARCHANDISE_NOURRITURE] += 1000.0

    with pytest.raises(AssertionError, match="masse non conservée"):
        _jouer_de_la_reserve(monde, 1, constantes.reserve_ville_affamee_jours(), monkeypatch, tricher)


# --- Le grain monte vers les grandes villes -----------------------
#
# Niveau 2 (jeu/data/commerce.toml). Une ville affamée appelle chaque jour ce que ses champs ne lui donnent
# pas (P = `appel_ville_affamee_part`) et les arêtes qui la touchent portent le
# charroi d'un rayon de R jours (`rayon_ville_affamee_jours`). Les petits mondes
# ci-dessous sont posés à la main, `populations_soutenables` aussi, et les deux
# lecteurs sont remplacés par `monkeypatch`.

_SOURCE_DE_L_APPEL, _RECEVEUSE_DE_L_APPEL, _SECONDE_DE_L_APPEL = 401, 402, 403
_RAYON_DU_DEPOT_DE_L_APPEL = 6  # la valeur du dépôt ; la changer, c'est la mesurer d'abord (RAPPORT.md)
_JOURS_RECEVEUSE_DE_L_APPEL = 30  # de ration en stock : elle ne manque de rien le jour même


_RESERVE_DE_L_APPEL = 21  # jours de réserve posés par les petits mondes (la valeur du dépôt)


def _poser_appel(monkeypatch, part, rayon, reserve=_RESERVE_DE_L_APPEL):
    import sim.constants as constantes
    monkeypatch.setattr(constantes, "appel_ville_affamee_part", lambda chemin=None: part)
    monkeypatch.setattr(constantes, "rayon_ville_affamee_jours", lambda chemin=None: rayon)
    _poser_reserve(monkeypatch, reserve)


def _cellule_de_l_appel(cid, population, jours_de_ration):
    from sim.model import ecrire_stock_marchandise
    cellule = Cell(cell_id=cid, area_km2=0.0, population=population, stocks={},
                   hunger_ticks=0, food_deficit_kg=0.0)
    ecrire_stock_marchandise(cellule, MARCHANDISE_NOURRITURE,
                             population * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK * jours_de_ration)
    return cellule


def _monde_de_l_appel(soutenable=40.0, longueur_m=5000.0, sources=((_SOURCE_DE_L_APPEL, 1000.0),),
                receveuse=100, releve=True):
    """Une receveuse de 100 habitants (`soutenable` : ce que ses champs nourrissent), voisine par terre de sources qui se nourrissent.

    Chaque source est `(cell_id, jours de ration en stock)` ; elle compte 100 habitants que ses champs nourrissent.
    """
    cellules = {_RECEVEUSE_DE_L_APPEL: _cellule_de_l_appel(_RECEVEUSE_DE_L_APPEL, receveuse, _JOURS_RECEVEUSE_DE_L_APPEL)}
    for cid, jours in sources:
        cellules[cid] = _cellule_de_l_appel(cid, 100, jours)
    monde = World(cells=cellules,
                  adjacency=[{"a": cid, "b": _RECEVEUSE_DE_L_APPEL, "kind": "land", "shared_length_m": longueur_m}
                             for cid, _ in sources])
    if releve:
        monde.populations_soutenables = {cid: 100.0 for cid, _ in sources}
        monde.populations_soutenables[_RECEVEUSE_DE_L_APPEL] = soutenable
    return monde


def _monde_cotier_de_l_appel(soutenable=40.0, longueur_m=1000.0, bassin=1_000_000.0, releve=True):
    """Une receveuse sur la côte : aucune voisine par terre, un bassin et un quai.

    Son stock est exactement sa réserve (`_RESERVE_DE_L_APPEL` jours) : elle n'a aucun surplus à expédier
    à la mer, et ce qu'elle gagne est ce que le quai débarque.
    """
    monde = World(cells={_RECEVEUSE_DE_L_APPEL: _cellule_de_l_appel(_RECEVEUSE_DE_L_APPEL, 100, _RESERVE_DE_L_APPEL)},
                  adjacency=[{"a": _RECEVEUSE_DE_L_APPEL, "b": -1, "kind": "mer", "shared_length_m": longueur_m}])
    monde.stocks_mer = {MARCHANDISE_NOURRITURE: bassin}
    if releve:
        monde.populations_soutenables = {_RECEVEUSE_DE_L_APPEL: soutenable}
    return monde


def _stocks_de_l_appel(monde):
    from sim.model import lire_stock_marchandise
    return {cid: lire_stock_marchandise(cellule, MARCHANDISE_NOURRITURE) for cid, cellule in monde.cells.items()}


def _jouer_une_fois_de_l_appel(monde):
    """Un commerce ; rend ce que chaque cellule a gagné (positif) ou perdu (négatif), au kilo près."""
    avant = _stocks_de_l_appel(monde)
    total = [0.0]
    _apply_commerce(monde, total)
    apres = _stocks_de_l_appel(monde)
    return {cid: apres[cid] - avant[cid] for cid in avant}, total[0]


def _appel(monde, part=1.0):
    """L'appel de la receveuse, dérivé du petit monde (60 habitants sans champs × la ration)."""
    manque = monde.cells[_RECEVEUSE_DE_L_APPEL].population - monde.populations_soutenables[_RECEVEUSE_DE_L_APPEL]
    return part * manque * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK


def test_appel_ville_affamee_la_receveuse_recoit_son_manque_des_champs(monkeypatch):
    """100 habitants, 40 nourris par les champs, 30 jours de ration en stock : avec P = 1 elle reçoit 60 rations."""
    _poser_appel(monkeypatch, 1, 1)
    monde = _monde_de_l_appel()
    assert monde.cells[_RECEVEUSE_DE_L_APPEL].population > monde.populations_soutenables[_RECEVEUSE_DE_L_APPEL]
    gain, _ = _jouer_une_fois_de_l_appel(monde)
    assert gain[_RECEVEUSE_DE_L_APPEL] == 60 * FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK > 0.0
    assert gain[_SOURCE_DE_L_APPEL] == -gain[_RECEVEUSE_DE_L_APPEL]
    # P = 0 : la receveuse a trente jours de ration, elle n'appelle rien.
    _poser_appel(monkeypatch, 0, 1)
    gain, total = _jouer_une_fois_de_l_appel(_monde_de_l_appel())
    assert gain[_RECEVEUSE_DE_L_APPEL] == 0.0 and gain[_SOURCE_DE_L_APPEL] == 0.0 and total == 0.0


@pytest.mark.parametrize("part_de_l_appel", [0.125, 0.5])
def test_appel_ville_affamee_le_rayon_porte_l_appel_sur_une_arete_etroite(part_de_l_appel, monkeypatch):
    """L'arête porte moins que l'appel ; avec R = 1 la receveuse reçoit la capacité, avec R = 6 `min(appel, 6 × capacité)`."""
    from sim import engine
    _poser_appel(monkeypatch, 1, 1)
    # La capacité de l'arête est une fraction exacte de l'appel : un huitième, puis la moitié.
    capacite_kg = part_de_l_appel * _appel(_monde_de_l_appel())
    longueur = capacite_kg / engine._capacite_transport_arete_kg(_monde_de_l_appel(longueur_m=1000.0), _SOURCE_DE_L_APPEL,
                                                                  _RECEVEUSE_DE_L_APPEL) * 1000.0
    monde = _monde_de_l_appel(longueur_m=longueur)
    capacite = engine._capacite_transport_arete_kg(monde, _SOURCE_DE_L_APPEL, _RECEVEUSE_DE_L_APPEL)
    assert capacite == capacite_kg
    appel = _appel(monde)
    assert capacite < appel
    gain, _ = _jouer_une_fois_de_l_appel(monde)
    assert gain[_RECEVEUSE_DE_L_APPEL] == capacite
    _poser_appel(monkeypatch, 1, 6)
    gain, _ = _jouer_une_fois_de_l_appel(_monde_de_l_appel(longueur_m=longueur))
    assert gain[_RECEVEUSE_DE_L_APPEL] == min(appel, 6 * capacite)
    assert gain[_RECEVEUSE_DE_L_APPEL] > capacite


def test_appel_ville_affamee_une_receveuse_qui_se_nourrit_ne_change_rien(monkeypatch):
    """Soutenable 100 ≥ population 100 : P = 1 et R = 6 donnent, au bit près, P = 0 et R = 1, pour elle et sa source."""
    resultats = []
    for part, rayon in ((1, 6), (0, 1)):
        _poser_appel(monkeypatch, part, rayon)
        monde = _monde_de_l_appel(soutenable=100.0)
        monde.cells[_RECEVEUSE_DE_L_APPEL].stocks[MARCHANDISE_NOURRITURE] = 0.0  # elle manque de sa ration : la règle d'avant joue
        gain, total = _jouer_une_fois_de_l_appel(monde)
        resultats.append((_stocks_de_l_appel(monde), total))
        assert gain[_RECEVEUSE_DE_L_APPEL] > 0.0, "échantillon vide : la receveuse devait être nourrie par la source"
    assert resultats[0] == resultats[1]


def test_appel_ville_affamee_deux_sources_ecretees_au_besoin(monkeypatch):
    """Deux sources dont les surplus dépassent l'appel : la receveuse reçoit l'appel et pas plus, les sources gardent le reste."""
    _poser_appel(monkeypatch, 1, 1)
    ration = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    monde = _monde_de_l_appel(sources=((_SOURCE_DE_L_APPEL, 1.5), (_SECONDE_DE_L_APPEL, 1.5)))
    surplus = {cid: monde.cells[cid].population * ration * 0.5 for cid in (_SOURCE_DE_L_APPEL, _SECONDE_DE_L_APPEL)}
    appel = _appel(monde)
    assert sum(surplus.values()) > appel
    assert all(offre < appel for offre in surplus.values())  # une seule source ne suffirait pas
    gain, _ = _jouer_une_fois_de_l_appel(monde)
    assert gain[_RECEVEUSE_DE_L_APPEL] == pytest.approx(appel, rel=1e-12)
    for cid in (_SOURCE_DE_L_APPEL, _SECONDE_DE_L_APPEL):
        assert -gain[cid] == pytest.approx(appel / 2, rel=1e-12)
        assert -gain[cid] < surplus[cid]  # elle garde le reste de son surplus


@pytest.mark.parametrize("longueur_m,quai_etroit", [(1000.0, False), (20.0, True)])
def test_appel_ville_affamee_le_bassin_debarque_l_appel_dans_la_limite_du_quai(longueur_m, quai_etroit, monkeypatch):
    """Une receveuse affamée sur la côte reçoit de la mer l'appel, dans la limite de son quai."""
    from sim import engine
    from sim.world import lire_stock_mer
    _poser_appel(monkeypatch, 1, 1)
    monde = _monde_cotier_de_l_appel(longueur_m=longueur_m)
    quai = engine._initialiser_contexte_maritime(monde)["capacite_quai_restante"][_RECEVEUSE_DE_L_APPEL]
    appel = _appel(monde)
    assert (quai < appel) == quai_etroit
    bassin = lire_stock_mer(monde, MARCHANDISE_NOURRITURE)
    gain, total = _jouer_une_fois_de_l_appel(monde)
    assert gain[_RECEVEUSE_DE_L_APPEL] == min(appel, quai) > 0.0
    assert lire_stock_mer(monde, MARCHANDISE_NOURRITURE) == bassin - gain[_RECEVEUSE_DE_L_APPEL]
    assert total == gain[_RECEVEUSE_DE_L_APPEL]
    _poser_appel(monkeypatch, 0, 1)  # contre-épreuve : sans appel, rien ne débarque
    gain, total = _jouer_une_fois_de_l_appel(_monde_cotier_de_l_appel(longueur_m=longueur_m))
    assert gain[_RECEVEUSE_DE_L_APPEL] == 0.0 and total == 0.0


def _scenes_de_l_appel():
    """Chaque scène, construite avec ou sans relevé des champs."""
    return {
        "a": lambda releve: _monde_de_l_appel(releve=releve),
        "b": lambda releve: _monde_de_l_appel(longueur_m=100.0, releve=releve),
        "c": lambda releve: _monde_de_l_appel(soutenable=100.0, releve=releve),
        "d": lambda releve: _monde_de_l_appel(sources=((_SOURCE_DE_L_APPEL, 1.5), (_SECONDE_DE_L_APPEL, 1.5)), releve=releve),
        "e": lambda releve: _monde_cotier_de_l_appel(releve=releve),
    }


def test_appel_ville_affamee_contre_epreuve_valeurs_neutres_et_sans_releve(monkeypatch):
    """Contre-épreuves : P = 0 et R = 1 donnent, au bit près, le monde sans relevé des champs, et le monde sans relevé ignore P et R.

    La réserve est à 1 jour partout : elle est la règle de la réserve, et seule la règle de l'appel se compare ici.
    """
    for nom, scene in _scenes_de_l_appel().items():
        _poser_appel(monkeypatch, 1, 6, reserve=1)
        avec_appel = scene(True)
        _jouer_une_fois_de_l_appel(avec_appel)
        _poser_appel(monkeypatch, 0, 1, reserve=1)
        neutre = scene(True)
        sans_releve = scene(False)
        assert sans_releve.populations_soutenables is None
        _jouer_une_fois_de_l_appel(neutre)
        _jouer_une_fois_de_l_appel(sans_releve)
        assert _stocks_de_l_appel(neutre) == _stocks_de_l_appel(sans_releve), nom
        assert getattr(neutre, "stocks_mer", None) == getattr(sans_releve, "stocks_mer", None), nom
        # Sans relevé, P = 1 et R = 6 ne changent rien non plus.
        _poser_appel(monkeypatch, 1, 6, reserve=1)
        sans_releve_appelant = scene(False)
        _jouer_une_fois_de_l_appel(sans_releve_appelant)
        assert _stocks_de_l_appel(sans_releve_appelant) == _stocks_de_l_appel(sans_releve), nom
        # La contre-épreuve peut échouer : hors la scène c (une receveuse qui se nourrit), l'appel change le monde.
        assert (_stocks_de_l_appel(avec_appel) != _stocks_de_l_appel(neutre)) == (nom != "c"), nom


def test_appel_ville_affamee_un_releve_sans_la_receveuse_nomme_son_cell_id(monkeypatch):
    """Contre-épreuve : le relevé qui ne porte pas la receveuse lève une erreur qui nomme son cell_id."""
    _poser_appel(monkeypatch, 1, 6)
    monde = _monde_de_l_appel()
    del monde.populations_soutenables[_RECEVEUSE_DE_L_APPEL]
    with pytest.raises(ValueError, match=str(_RECEVEUSE_DE_L_APPEL)):
        _apply_commerce(monde, [0.0])


def test_appel_ville_affamee_le_decor_d_avant_coupe_les_deux_lecteurs(monkeypatch):
    """Contre-épreuve : sous `garder_le_commerce_d_avant`, les lecteurs rendent 0 et 1, et rien n'est appelé."""
    import sim.constants as constantes
    from sim.tests.amorcage_d_avant import garder_le_commerce_d_avant
    assert constantes.appel_ville_affamee_part() > 0 and constantes.rayon_ville_affamee_jours() > 1
    garder_le_commerce_d_avant(monkeypatch)
    assert constantes.appel_ville_affamee_part() == 0
    assert constantes.rayon_ville_affamee_jours() == 1
    gain, _ = _jouer_une_fois_de_l_appel(_monde_de_l_appel())  # le relevé est là, le décor ne le voit pas
    assert gain[_RECEVEUSE_DE_L_APPEL] == 0.0


# Les données

def _ecrire_toml_de_l_appel(tmp_path, contenu):
    chemin = tmp_path / "commerce.toml"
    chemin.write_text(contenu, encoding="utf-8")
    return chemin


def _commentaire_de_la_cle_de_l_appel(texte, cle):
    """Le bloc de commentaires qui précède la clé dans `commerce.toml`."""
    lignes = texte.splitlines()
    fin = next(i for i, ligne in enumerate(lignes) if ligne.startswith(cle + " ="))
    debut = fin
    while debut > 0 and lignes[debut - 1].startswith("#"):
        debut -= 1
    assert debut < fin, f"{cle} : aucun commentaire"
    return "\n".join(lignes[debut:fin])


def test_appel_ville_affamee_donnee_du_depot():
    """Le fichier du dépôt dit 1,0 et le niveau 2, et la valeur réécrite est relue au prochain appel."""
    import sim.constants as constantes
    texte = constantes._CHEMIN_COMMERCE.read_text(encoding="utf-8")
    assert constantes.appel_ville_affamee_part() == 1.0
    assert "niveau 2" in _commentaire_de_la_cle_de_l_appel(texte, "appel_ville_affamee_part").lower()


@pytest.mark.parametrize("ligne", ["appel_ville_affamee_part = -0.1", "appel_ville_affamee_part = 1.5",
                                   'appel_ville_affamee_part = "1"', "appel_ville_affamee_part = true",
                                   "autre_cle = 1", ""])
def test_appel_ville_affamee_donnee_refuse_une_valeur_invalide(tmp_path, ligne):
    import sim.constants as constantes
    chemin = _ecrire_toml_de_l_appel(tmp_path, ligne + "\n")
    with pytest.raises(ValueError, match="appel_ville_affamee_part"):
        constantes.appel_ville_affamee_part(chemin)
    # Contre-épreuve : les valeurs valides du même fichier passent, un entier 0 ou 1 compris.
    for valide, attendu in (("0", 0), ("1", 1), ("0.25", 0.25)):
        chemin = _ecrire_toml_de_l_appel(tmp_path, f"appel_ville_affamee_part = {valide}\n")
        assert constantes.appel_ville_affamee_part(chemin) == attendu


def test_appel_ville_affamee_donnee_refuse_un_fichier_absent_et_relit(tmp_path):
    import sim.constants as constantes
    with pytest.raises(ValueError, match="appel_ville_affamee_part"):
        constantes.appel_ville_affamee_part(tmp_path / "absent.toml")
    chemin = _ecrire_toml_de_l_appel(tmp_path, "appel_ville_affamee_part = 0.5\n")
    assert constantes.appel_ville_affamee_part(chemin) == 0.5
    chemin.write_text("appel_ville_affamee_part = 0.75\n", encoding="utf-8")
    assert constantes.appel_ville_affamee_part(chemin) == 0.75


def test_rayon_ville_affamee_donnee_du_depot():
    """Le fichier du dépôt dit le rayon retenu et le niveau 2."""
    import sim.constants as constantes
    texte = constantes._CHEMIN_COMMERCE.read_text(encoding="utf-8")
    assert constantes.rayon_ville_affamee_jours() == _RAYON_DU_DEPOT_DE_L_APPEL
    assert "niveau 2" in _commentaire_de_la_cle_de_l_appel(texte, "rayon_ville_affamee_jours").lower()


@pytest.mark.parametrize("ligne", ["rayon_ville_affamee_jours = 0", "rayon_ville_affamee_jours = -3",
                                   "rayon_ville_affamee_jours = 2.5", 'rayon_ville_affamee_jours = "6"',
                                   "rayon_ville_affamee_jours = true", "autre_cle = 6", ""])
def test_rayon_ville_affamee_donnee_refuse_une_valeur_invalide(tmp_path, ligne):
    import sim.constants as constantes
    chemin = _ecrire_toml_de_l_appel(tmp_path, ligne + "\n")
    with pytest.raises(ValueError, match="rayon_ville_affamee_jours"):
        constantes.rayon_ville_affamee_jours(chemin)
    chemin = _ecrire_toml_de_l_appel(tmp_path, "rayon_ville_affamee_jours = 4\n")
    assert constantes.rayon_ville_affamee_jours(chemin) == 4


def test_rayon_ville_affamee_donnee_refuse_un_fichier_absent_et_relit(tmp_path):
    import sim.constants as constantes
    with pytest.raises(ValueError, match="rayon_ville_affamee_jours"):
        constantes.rayon_ville_affamee_jours(tmp_path / "absent.toml")
    chemin = _ecrire_toml_de_l_appel(tmp_path, "rayon_ville_affamee_jours = 2\n")
    assert constantes.rayon_ville_affamee_jours(chemin) == 2
    chemin.write_text("rayon_ville_affamee_jours = 3\n", encoding="utf-8")
    assert constantes.rayon_ville_affamee_jours(chemin) == 3


# Les épreuves du monde de 1400. Chacune charge son propre monde.

# Les villes affamées du monde livré, graine 0 : à l'échelle de 1400, seule Paris dépasse ce que ses
# champs nourrissent. Le test le dérive du relevé des champs dans les deux sens.
_VILLES_DE_L_APPEL = ("Paris",)


class _SuiviDeLAppel:
    """Jour par jour, ce que l'appel extérieur de `_apply_commerce` fait aux villes suivies et au monde.

    Avec `verifier`, chaque commerce du tick contrôle la conservation de la masse (cellules plus
    bassin), les paniers des lieux des cellules affamées et leur garde (la règle de la réserve, relue avec l'appel).
    """

    def __init__(self, monde, noms=_VILLES_DE_L_APPEL, verifier=False, tricher=None):
        import sim.constants as constantes
        self.monde = monde
        self.verifier = verifier
        self.tricher = tricher
        self.ration = constantes.consommation_kg_par_habitant_par_tick(MARCHANDISE_NOURRITURE)
        self.reserve = constantes.reserve_ville_affamee_jours()
        self.cid = {nom: monde.attribution_villes.placees[nom] for nom in noms}
        self.morts = dict.fromkeys(self.cid.values(), 0)
        self.pertes = dict.fromkeys(self.cid.values(), 0)
        self.recu = dict.fromkeys(self.cid.values(), 0.0)  # les hausses de stock pendant le commerce
        self.sous_la_garde = []
        self.appels = 0
        self.profondeur = 0

    def enveloppe_commerce(self, origine):
        def commerce(monde, total, *args, **kwargs):
            if self.profondeur:  # le maillon se rappelle par marchandise : seul l'appel du tick compte
                return origine(monde, total, *args, **kwargs)
            self.profondeur += 1
            try:
                self._mesurer(monde, origine, total, args, kwargs)
            finally:
                self.profondeur -= 1
        return commerce

    def enveloppe_mortalite(self, origine):
        def mortalite(cellule, *facteurs):
            if cellule.cell_id in self.morts:
                # La part de la faim dans les morts du jour, avant que la mortalité ne les retire :
                # la mort ordinaire frappe chaque lieu, faim ou non, et ne se compte pas ici.
                import sim.constants as constantes
                for lieu in cellule.lieux:
                    if lieu.population > 0 and lieu.dette_alimentaire_kg > 0:
                        faim = lieu.dette_alimentaire_kg / lieu.population * constantes.HUNGER_DEATH_SCALE
                        if facteurs and facteurs[0] is not None:
                            faim *= facteurs[0].get((cellule.cell_id, lieu.rang), 1.0)
                        self.morts[cellule.cell_id] += lieu.population * min(faim, constantes.MAX_DEATH_RATE_PER_TICK)
            origine(cellule, *facteurs)
        return mortalite

    def enveloppe_departs(self, origine):
        def departs(monde):
            avant = {cid: monde.cells[cid].population for cid in self.pertes}
            retour = origine(monde)
            for cid, population in avant.items():
                self.pertes[cid] += max(0, population - monde.cells[cid].population)
            return retour
        return departs

    def _mesurer(self, monde, origine, total, args, kwargs):
        import math
        from sim.model import contenus_des_paniers, lire_stock_marchandise
        from sim.world import lire_stock_mer
        nourriture = MARCHANDISE_NOURRITURE
        stocks = {cid: lire_stock_marchandise(cellule, nourriture) for cid, cellule in monde.cells.items()}
        if self.verifier:
            masse_avant = math.fsum(max(0.0, stock) for stock in stocks.values())
            masse_avant += max(0.0, lire_stock_mer(monde, nourriture))
            garde = {cid: (max(1, self.reserve) if cellule.population > monde.populations_soutenables[cid] else 1)
                     * cellule.population * self.ration
                     for cid, cellule in monde.cells.items()}
        origine(monde, total, *args, **kwargs)
        if self.tricher is not None:
            self.tricher(monde)
        for cid in self.recu:
            self.recu[cid] += max(0.0, lire_stock_marchandise(monde.cells[cid], nourriture) - stocks[cid])
        if self.verifier:
            masse_apres = math.fsum(max(0.0, lire_stock_marchandise(c, nourriture)) for c in monde.cells.values())
            masse_apres += max(0.0, lire_stock_mer(monde, nourriture))
            assert abs(masse_apres - masse_avant) <= 1e-9 * masse_avant, (
                f"masse non conservée au commerce n° {self.appels} : {masse_avant} → {masse_apres}")
            for cid, cellule in monde.cells.items():
                if cellule.population <= monde.populations_soutenables[cid]:
                    continue
                apres = lire_stock_marchandise(cellule, nourriture)
                if apres < min(stocks[cid], garde[cid]) - 1e-9 * garde[cid]:
                    self.sous_la_garde.append((cid, self.appels, stocks[cid], apres, garde[cid]))
                if cellule.lieux:
                    assert math.fsum(contenus_des_paniers(cellule.lieux, nourriture)) == pytest.approx(
                        apres, rel=1e-9), f"cellule {cid} : les paniers de ses lieux ≠ son stock"
        self.appels += 1


def _jouer_de_l_appel(monde, jours, monkeypatch, noms=_VILLES_DE_L_APPEL, verifier=False, tricher=None, avant_l_appel=False):
    """Graine 0, l'IA active, aucun geste du joueur (comme l'épreuve de la soudure) ; rend le suivi.

    `avant_l_appel` : tout le jeu se joue sous le décor d'avant l'appel (P = 0, R = 1), et pas seulement
    son chargement ; la réserve des villes affamées reste celle du dépôt.
    """
    from sim import departs, engine
    from sim.capitales import toutes_les_maisons_de_l_ia
    from sim.ia import jouer_ia
    from sim.tests.amorcage_d_avant import couper_l_appel_des_villes
    suivi = _SuiviDeLAppel(monde, noms, verifier, tricher)
    with monkeypatch.context() as m:
        if avant_l_appel:
            couper_l_appel_des_villes(m)
        m.setattr(engine, "_apply_commerce", suivi.enveloppe_commerce(engine._apply_commerce))
        m.setattr(engine, "_apply_mortality", suivi.enveloppe_mortalite(engine._apply_mortality))
        m.setattr(departs, "appliquer_departs", suivi.enveloppe_departs(departs.appliquer_departs))
        rng, releve = random.Random(0), []
        maisons = toutes_les_maisons_de_l_ia(monde)
        for _ in range(jours):
            jouer_ia(monde, releve, maisons)
            engine.tick(monde, rng, monde.ticks_ecoules)
    return suivi


def _etat_de_l_appel(suivi):
    """Par ville : habitants et grain au dernier jour, morts de faim, pertes nettes au pas des départs."""
    from sim.model import lire_stock_marchandise
    etat = {}
    for nom, cid in suivi.cid.items():
        cellule = suivi.monde.cells[cid]
        etat[nom] = {"habitants": cellule.population,
                     "stock": lire_stock_marchandise(cellule, MARCHANDISE_NOURRITURE),
                     "morts": suivi.morts[cid], "pertes": suivi.pertes[cid], "recu": suivi.recu[cid]}
    return etat


def _exemptee_des_habitants(ville):
    """Une ville sans mort de faim ni perte nette au pas des départs ne se juge pas à ses habitants.

    Ses habitants ne bougent plus que par ses naissances, par les réfugiés de ses voisines et par les
    hommes que sa maison lève : les juger mesurerait la faim des voisines ou la guerre, pas la sienne.
    Les morts de faim se comptent à part de la mort ordinaire (`_SuiviDeLAppel.enveloppe_mortalite`).
    """
    return ville["morts"] == 0 and ville["pertes"] == 0


def _villes_moins_nourries(candidat, reference):
    """La liste des fautes : une ville moins nourrie dans le candidat que dans la référence.

    Chaque ville a strictement plus de grain ; strictement moins de morts de faim si la référence en a,
    jamais plus sinon ; strictement plus d'habitants, sauf si le candidat l'exempte par ses comptes
    (`_exemptee_des_habitants`), jamais par son nom.
    """
    fautes = []
    for nom in _VILLES_DE_L_APPEL:
        ville, avant = candidat[nom], reference[nom]
        if not _exemptee_des_habitants(ville) and not ville["habitants"] > avant["habitants"]:
            fautes.append(f"{nom} : {ville['habitants']} habitants, pas plus que {avant['habitants']}")
        if not ville["stock"] > avant["stock"]:
            fautes.append(f"{nom} : {ville['stock']:.0f} kg, pas plus que {avant['stock']:.0f}")
        if not (ville["morts"] < avant["morts"] if avant["morts"] else ville["morts"] == 0):
            fautes.append(f"{nom} : {ville['morts']} morts de faim, pas moins que {avant['morts']}")
    return fautes


def _nommee_aux_habitants(fautes, nom):
    return any(faute.startswith(f"{nom} : ") and " habitants, pas plus que " in faute for faute in fautes)


def _imprimer_la_table_de_l_appel(ce_lot, avant):
    print(f"\n{'ville':12s} {'règle':8s} {'habitants':>10s} {'stock au 365e jour':>20s} {'morts':>9s} {'pertes au départ':>17s}")
    for nom in _VILLES_DE_L_APPEL:
        for regle, etat in (("avant", avant), ("ce lot", ce_lot)):
            ville = etat[nom]
            print(f"{nom:12s} {regle:8s} {ville['habitants']:10d} {ville['stock'] / 1000:17.0f} t "
                  f"{ville['morts']:9.0f} {ville['pertes']:17d}")


def test_grain_monte_vers_les_villes_un_an(monkeypatch):
    """Après un an, chaque ville affamée a plus de grain et moins de morts de faim qu'avec le commerce d'avant, et plus d'habitants.

    Une ville qui, sous l'appel, n'a ni mort de faim ni perte nette au pas des départs n'est pas jugée sur ses
    habitants (`_exemptee_des_habitants`) : le test le dérive de ses comptes, et la contre-épreuve 2 prouve
    qu'un seul mort ou une seule perte la fait juger.
    """
    import copy
    import sim.constants as constantes
    depart = World.charger(0)
    assert constantes.appel_ville_affamee_part() > 0 and constantes.rayon_ville_affamee_jours() > 1, (
        "les données du dépôt sont neutres : la preuve n'est pas posée")
    # Les villes affamées se dérivent du relevé des champs : la liste est exactement celles du monde livré.
    affamees = {cid for cid, cellule in depart.cells.items() if cellule.population > depart.populations_soutenables[cid]}
    assert affamees, "échantillon vide : aucune ville affamée"
    assert {depart.attribution_villes.placees[nom] for nom in _VILLES_DE_L_APPEL} == affamees, affamees
    ce_lot = _etat_de_l_appel(_jouer_de_l_appel(copy.deepcopy(depart), 365, monkeypatch))
    avant = _etat_de_l_appel(_jouer_de_l_appel(copy.deepcopy(depart), 365, monkeypatch, avant_l_appel=True))
    _imprimer_la_table_de_l_appel(ce_lot, avant)
    assert _villes_moins_nourries(ce_lot, avant) == []
    jugees = [nom for nom in _VILLES_DE_L_APPEL if not _exemptee_des_habitants(ce_lot[nom])]
    # Si toutes sont exemptées (Paris, sans mort de faim ni perte sous l'appel), elles se jugent quand
    # même à leurs habitants : le critère porte toujours sur une ville du monde.
    for nom in jugees or _VILLES_DE_L_APPEL:
        assert ce_lot[nom]["habitants"] > avant[nom]["habitants"], (
            f"{nom} : {ce_lot[nom]['habitants']} habitants sous l'appel, pas plus que {avant[nom]['habitants']}")
    # Contre-épreuve 2, sur chaque ville : sans mort ni perte et sans habitants de plus, elle n'est pas nommée
    # à ses habitants ; un seul mort de faim, ou une seule perte nette, l'y fait nommer.
    for nom in _VILLES_DE_L_APPEL:
        exemptee = copy.deepcopy(ce_lot)
        exemptee[nom].update(morts=0, pertes=0, habitants=min(ce_lot[nom]["habitants"], avant[nom]["habitants"]))
        assert not _nommee_aux_habitants(_villes_moins_nourries(exemptee, avant), nom)
        for compte in ("morts", "pertes"):
            touchee = copy.deepcopy(exemptee)
            touchee[nom][compte] = 1
            assert _nommee_aux_habitants(_villes_moins_nourries(touchee, avant), nom), (
                f"{nom} : un {compte[:-1]} sous l'appel, et ses habitants ne sont toujours pas jugés")
    # Contre-épreuve 1 : le commerce d'avant ne nourrit pas mieux que lui-même, et nourrit moins Paris.
    # Il ne lui porte que le manque du jour quand son grenier passe sous une ration ; l'appel, tout le manque de ses champs.
    fautes = _villes_moins_nourries(avant, avant)
    for nom in _VILLES_DE_L_APPEL:
        assert any(faute.startswith(nom) for faute in fautes), f"{nom} devrait être nommée : {fautes}"
    assert ce_lot["Paris"]["recu"] > 0.0, "échantillon vide : l'appel n'a rien porté à Paris"
    assert ce_lot["Paris"]["recu"] > avant["Paris"]["recu"], (
        f"Paris reçoit {avant['Paris']['recu']:.0f} kg sous le commerce d'avant, {ce_lot['Paris']['recu']:.0f} sous l'appel")


def test_conservation_appel_ville_affamee_masse_paniers_et_garde(monkeypatch):
    """30 jours sous les données du dépôt, à chaque commerce du tick : masse conservée, paniers = stock, garde tenue."""
    import sim.constants as constantes
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise
    assert constantes.appel_ville_affamee_part() > 0 and constantes.rayon_ville_affamee_jours() > 1
    monde = World.charger(0)
    suivi = _jouer_de_l_appel(monde, 30, monkeypatch, noms=("Paris",), verifier=True)
    assert suivi.appels == 30
    assert not suivi.sous_la_garde, suivi.sous_la_garde[:3]
    # Contre l'échantillon vide : l'appel porte du grain à Paris pendant ces 30 jours.
    assert suivi.recu[suivi.cid["Paris"]] > 0.0

    # Contre-épreuve 2 : une ville qui reçoit du grain sans qu'une cellule en perde fait échouer la conservation.
    monde = World.charger(0)
    paris = monde.attribution_villes.placees["Paris"]

    def tricher(m):
        cellule = m.cells[paris]
        bourg = next(lieu for lieu in cellule.lieux if lieu.rang == 0)
        ecrire_stock_marchandise(bourg, MARCHANDISE_NOURRITURE, lire_stock_marchandise(bourg, MARCHANDISE_NOURRITURE) + 1000.0)
        ecrire_stock_marchandise(cellule, MARCHANDISE_NOURRITURE, lire_stock_marchandise(cellule, MARCHANDISE_NOURRITURE) + 1000.0)

    with pytest.raises(AssertionError, match="masse non conservée"):
        _jouer_de_l_appel(monde, 1, monkeypatch, noms=("Paris",), verifier=True, tricher=tricher)
