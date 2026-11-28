"""Preuves de la nourriture que le bourg peut atteindre dans sa cellule."""

import copy
import json
import math
import random

import pytest

from sim import constants as constantes, engine
from sim.lieux import lieux_de_cellule
from sim.model import Cell, ecrire_stock_marchandise, lire_stock_marchandise
from sim.places import CENTROIDE, TIRAGE, Place, places_de_cellule, places_du_monde
from sim.plan import Plan, Rue
from sim.routes_interieures import facteurs_des_routes, lieu_de_la_route, routes_vers_les_lieux
from sim.world import World
from sim.tests.amorcage_d_avant import amorcer_comme_avant_la_soudure

# La ration livrée du grain : les besoins attendus s'en dérivent, jamais d'un littéral.
RATION = constantes.consommation_kg_par_habitant_par_tick(constantes.MARCHANDISE_NOURRITURE)


def _stock(cellule):
    return lire_stock_marchandise(cellule, constantes.MARCHANDISE_NOURRITURE)


def _part(cellule, carte):
    return constantes.part_miniere_de(
        carte[cellule.cell_id].get("gisements"), constantes.facteurs_richesse_extraction()
    )


def _epreuve(relief="plaine", surface=None):
    cellule = Cell(0, surface if surface is not None else
                   20 * constantes.SURFACE_KM2_PAR_LIEU, 10_000)
    carte = {cellule.cell_id: {"relief": relief, "gisements": [
        {"ressource": "fer", "richesse": "majeure"}]}}
    besoin = cellule.population * constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    ecrire_stock_marchandise(cellule, constantes.MARCHANDISE_NOURRITURE, 1.5 * besoin)
    cellule.food_deficit_kg = 0.0
    lieux = lieux_de_cellule(cellule.cell_id, cellule.area_km2)
    besoin_bourg = cellule.population * _part(cellule, carte) * (
        constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK)
    local = _stock(cellule) * lieux[0].surface_km2 / cellule.area_km2
    return cellule, carte, besoin, besoin_bourg, local, len(lieux) - 1


def _egal_kg(observe, attendu):
    assert math.isclose(observe, attendu, rel_tol=1e-12)


def test_sans_chemin(monkeypatch):
    cellule, carte, besoin, besoin_bourg, local, chemins = _epreuve()
    gratuite, desservie = copy.deepcopy(cellule), copy.deepcopy(cellule)
    assert engine._apply_consumption(gratuite) == 0.0
    assert engine._apply_consumption(desservie, carte) == 0.0
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 0.0)
    avant = _stock(cellule)
    penurie = engine._apply_consumption(cellule, carte)
    _egal_kg(penurie, besoin_bourg - local)
    _egal_kg(_stock(cellule), avant - local - (besoin - besoin_bourg))
    _egal_kg(cellule.food_deficit_kg, penurie)
    engine._update_hunger(cellule, penurie)
    assert penurie > 0 and _stock(cellule) > 0 and cellule.hunger_ticks == 1
    print(f"chemins={chemins}, penurie={penurie}, reste_champs={_stock(cellule)}, "
          f"hunger_ticks={cellule.hunger_ticks}, contre_epreuves=2")
    assert chemins > 0


def test_capacite_et_relief(monkeypatch):
    cellule, carte, _, besoin_bourg, local, chemins = _epreuve()
    manque = besoin_bourg - local
    capacite = 2 * manque / chemins
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", capacite)
    plaine = engine._apply_consumption(cellule, carte)
    montagne, carte_montagne, *_ = _epreuve("montagne")
    penurie_montagne = engine._apply_consumption(montagne, carte_montagne)
    _egal_kg(penurie_montagne, manque - chemins * capacite *
             constantes.FACTEUR_TRANSPORT_MONTAGNE)
    assert plaine == 0.0 and penurie_montagne > plaine
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", capacite / 4)
    reduite, carte, *_ = _epreuve()
    penurie_reduite = engine._apply_consumption(reduite, carte)
    _egal_kg(penurie_reduite, manque - chemins * capacite / 4 *
             constantes.FACTEUR_TRANSPORT_PLAINE)
    assert 0 < penurie_reduite < manque
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 0.0)
    seule, carte, *_, chemins_seuls = _epreuve(surface=constantes.SURFACE_KM2_PAR_LIEU / 2)
    assert chemins_seuls == 0 and engine._apply_consumption(seule, carte) == 0.0
    refus = 0
    for invalide in (float("nan"), -1.0):
        monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", invalide)
        with pytest.raises(ValueError, match="CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK"):
            constantes.capacite_chemins_interieurs_kg(chemins, 1.0)
        refus += 1
    print(f"chemins={chemins}, plaine={plaine}, montagne={penurie_montagne}, "
          f"capacite_reduite={penurie_reduite}, cellules_seules=1, refus={refus}")
    assert chemins > 0 and refus > 0


def test_conservation(monkeypatch):
    cellule, carte, besoin, besoin_bourg, local, _ = _epreuve()
    cellule.food_deficit_kg = 1_000.0
    avant, dette_avant = _stock(cellule), cellule.food_deficit_kg
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 0.0)
    penurie = engine._apply_consumption(cellule, carte)

    def controle(apres, dette_apres):
        _egal_kg(avant - apres, local + besoin - besoin_bourg)
        assert 0 <= avant - apres <= besoin and apres >= 0
        _egal_kg(dette_apres - dette_avant, penurie)

    controle(_stock(cellule), cellule.food_deficit_kg)
    with pytest.raises(AssertionError):
        controle(avant, cellule.food_deficit_kg)
    assert penurie > 0 and _stock(cellule) > 0
    print(f"cellules_controlees=1, mange={avant - _stock(cellule)}, "
          f"dette_ajoutee={cellule.food_deficit_kg - dette_avant}, contre_epreuves=1")


def test_identique_quand_chemins_suffisent(monkeypatch):
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", float("inf"))
    monde, rng = World.charger(0), random.Random(0)
    cellules_comparees = avec_bourg = 0
    for etape in range(2):
        if etape:
            for numero in range(30):
                engine.tick(monde, rng, numero)
        for cellule in monde.cells.values():
            copie, gratuite = copy.deepcopy(cellule), copy.deepcopy(cellule)
            assert engine._apply_consumption(copie, monde.carte) == (
                engine._apply_consumption(gratuite))
            assert _stock(copie) == _stock(gratuite)
            assert copie.food_deficit_kg == gratuite.food_deficit_kg
            cellules_comparees += 1
            avec_bourg += _part(cellule, monde.carte) > 0
    assert cellules_comparees == 2 * len(monde.cells) > 0 and avec_bourg > 0
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 0.0)
    cellule, carte, *_ = _epreuve()
    gratuite = copy.deepcopy(cellule)
    assert engine._apply_consumption(cellule, carte) > engine._apply_consumption(gratuite)
    print(f"cellules_comparees={cellules_comparees}, avec_bourg={avec_bourg}, "
          "contre_epreuves=1")


def test_monde_ressent_la_distribution(monkeypatch):
    monkeypatch.setattr(constantes, "taux_annuel_de_depart", lambda: 0)
    # Un bourg qui manque dans les quatre premiers mois : le décor d'avant la soudure.
    amorcer_comme_avant_la_soudure(monkeypatch)
    capacite = constantes.CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK
    source = World.charger(0)
    cellules_bourg = [cellule.cell_id for cellule in source.cells.values()
                      if _part(cellule, source.carte) > 0]
    assert cellules_bourg

    consommation_locale = engine._apply_consumption
    def parties():
        populations = []
        for reglage in (0.0, capacite):
            monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", reglage)
            monde, rng = World.charger(0), random.Random(0)
            sorts_opposes = 0
            for numero in range(120):
                avant = {cid: [l.population for l in monde.cells[cid].lieux] for cid in cellules_bourg}
                engine.tick(monde, rng, numero)
                if reglage == 0:
                    sorts_opposes += sum(
                        monde.cells[cid].lieux[0].population < avant[cid][0]
                        and any(l.population > ancien for l, ancien in
                                zip(monde.cells[cid].lieux[1:], avant[cid][1:]))
                        for cid in cellules_bourg)
            if reglage == 0:
                print(f"couples_cellule_tick_bourg_perd_champ_gagne={sorts_opposes}")
                if engine._apply_consumption is consommation_locale:
                    assert sorts_opposes > 0
            populations.append(sum(monde.cells[cell_id].lieux[0].population for cell_id in cellules_bourg))
        return populations

    def controle(populations):
        assert populations[0] < populations[1]

    populations = parties()
    controle(populations)
    original = engine._apply_consumption
    monkeypatch.setattr(engine, "_apply_consumption", lambda cellule, carte=None: original(cellule))
    gratuites = parties()
    assert gratuites[0] == gratuites[1]
    with pytest.raises(AssertionError):
        controle(gratuites)
    print(f"cellules_avec_bourg={len(cellules_bourg)}, sans_chemin={populations[0]}, "
          f"avec_chemins={populations[1]}, gratuites={gratuites}, contre_epreuves=1")


def test_identique_hors_manque_bourg_avec_surplus(monkeypatch):
    """Sans surplus aux champs ou avec un bourg servi, garder le calcul ancien."""
    cellule, carte, besoin, besoin_bourg, local, _ = _epreuve()
    stock_servant_bourg = besoin_bourg * _stock(cellule) / local
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 0.0)
    cellules_comparees = sentinelles = 0
    for stock in (None, 0.0, (besoin - besoin_bourg) / 2, stock_servant_bourg * 1.5):
        copie = copy.deepcopy(cellule)
        if stock is None:
            copie.stocks.clear()
            assert _stock(copie) == -1
            sentinelles += 1
        else:
            ecrire_stock_marchandise(copie, constantes.MARCHANDISE_NOURRITURE, stock)
        copie.food_deficit_kg = 1_000.0
        gratuite = copy.deepcopy(copie)
        assert engine._apply_consumption(copie, carte) == engine._apply_consumption(gratuite)
        assert _stock(copie) == _stock(gratuite)
        assert copie.food_deficit_kg == gratuite.food_deficit_kg
        cellules_comparees += 1
    assert cellules_comparees > 0
    print(f"cellules_comparees={cellules_comparees}, sentinelles={sentinelles}, "
          f"dettes_anciennes={cellules_comparees}")


def test_capacite_calculs_inutiles_evites(monkeypatch):
    """Sans mine, pas de lieux ; avec un seul lieu, pas de transport."""
    def interdit(*args, **kwargs):
        pytest.fail("calcul intérieur inutile")

    cellules_controlees = 0
    cellule, carte, *_ = _epreuve()
    gratuite = copy.deepcopy(cellule)
    with monkeypatch.context() as garde:
        garde.setattr(engine, "lieux_de_cellule", interdit)
        garde.setattr(engine, "_facteur_transport_pour_cellule", interdit)
        garde.setattr(constantes, "capacite_chemins_interieurs_kg", interdit)
        assert engine._apply_consumption(cellule) == engine._apply_consumption(gratuite)
        cellules_controlees += 1
        cellule, carte, *_ = _epreuve()
        carte[cellule.cell_id]["gisements"] = []
        assert _part(cellule, carte) == 0
        gratuite = copy.deepcopy(cellule)
        assert engine._apply_consumption(cellule, carte) == engine._apply_consumption(gratuite)
        assert _stock(cellule) == _stock(gratuite)
        assert cellule.food_deficit_kg == gratuite.food_deficit_kg
        cellules_controlees += 1
    monkeypatch.setattr(engine, "_facteur_transport_pour_cellule", interdit)
    monkeypatch.setattr(constantes, "capacite_chemins_interieurs_kg", interdit)
    seule, carte, *_, chemins = _epreuve(surface=constantes.SURFACE_KM2_PAR_LIEU / 2)
    assert chemins == 0 and _part(seule, carte) > 0
    assert engine._apply_consumption(seule, carte) == 0.0
    cellules_controlees += 1
    assert cellules_controlees > 0
    print(f"cellules_controlees={cellules_controlees}, chemins_cellule_seule={chemins}")


def test_identique_quand_reste_champs_est_nul(monkeypatch):
    """Le manque du bourg ne suffit pas : les champs doivent avoir un surplus."""
    cellule, carte, besoin, besoin_bourg, _, chemins = _epreuve()
    mange_bourg = besoin_bourg / 2
    stock = besoin - besoin_bourg + mange_bourg
    ecrire_stock_marchandise(cellule, constantes.MARCHANDISE_NOURRITURE, stock)
    lieux = lieux_de_cellule(cellule.cell_id, cellule.area_km2)
    local = stock * lieux[0].surface_km2 / cellule.area_km2
    capacite = (mange_bourg - local) / chemins / constantes.FACTEUR_TRANSPORT_PLAINE
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", capacite)
    accessible = engine._nourriture_accessible_au_rang0_kg(cellule, carte, stock)
    assert besoin_bourg - accessible > 0
    assert stock - accessible - (besoin - besoin_bourg) == 0
    cellule.food_deficit_kg = 1_000.0
    gratuite = copy.deepcopy(cellule)
    assert engine._apply_consumption(cellule, carte) == engine._apply_consumption(gratuite)
    assert _stock(cellule) == _stock(gratuite) == 0
    assert cellule.food_deficit_kg == gratuite.food_deficit_kg
    assert chemins > 0
    print(f"cellules_comparees=1, chemins={chemins}, reste_champs=0")


def test_sans_chemin_part_locale_par_surface(monkeypatch):
    """Le rang 0 reçoit sa surface réelle, y compris le reste du découpage."""
    cellule, carte, besoin, besoin_bourg, local, chemins = _epreuve(
        surface=20 * constantes.SURFACE_KM2_PAR_LIEU + 0.5)
    lieux = lieux_de_cellule(cellule.cell_id, cellule.area_km2)
    assert chemins > 0 and lieux[0].surface_km2 > lieux[1].surface_km2
    avant = _stock(cellule)
    dette_avant = cellule.food_deficit_kg
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 0.0)

    def controle(copie):
        penurie = engine._apply_consumption(copie, carte)
        _egal_kg(penurie, besoin_bourg - local)
        _egal_kg(_stock(copie), avant - local - (besoin - besoin_bourg))
        _egal_kg(copie.food_deficit_kg - dette_avant, penurie)
        assert penurie > 0 and _stock(copie) > 0

    controle(copy.deepcopy(cellule))
    monkeypatch.setattr(engine, "_nourriture_accessible_au_rang0_kg",
                        lambda cellule, carte, stock: stock / len(lieux))
    with pytest.raises(AssertionError):
        controle(copy.deepcopy(cellule))
    print(f"cellules_controlees=1, lieux={len(lieux)}, local={local}, "
          "contre_epreuves=1")


def _cellule_par_lieu(populations, paniers):
    from sim.model import creer_etat_de_lieu
    cellule = Cell(0, 3 * constantes.SURFACE_KM2_PAR_LIEU + 0.5, sum(populations))
    cellule.lieux = [creer_etat_de_lieu(rang, population, {"nourriture": stock})
                     for rang, (population, stock) in enumerate(zip(populations, paniers))]
    ecrire_stock_marchandise(cellule, "nourriture", sum(paniers))
    cellule.food_deficit_kg = 9.0
    return cellule, {0: {"relief": "plaine", "gisements": []}}


def _controle_par_lieu(cellule, attendus, avant):
    from fractions import Fraction
    observes = [_stock(lieu) for lieu in cellule.lieux]
    for observe, attendu in zip(observes, attendus):
        _egal_kg(observe, attendu)
    assert sum(observes) == _stock(cellule)
    assert sum(map(Fraction, observes)) == Fraction(_stock(cellule))
    assert min(observes) >= 0
    besoin = cellule.population * constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    assert 0 <= avant - _stock(cellule) <= besoin


# Les populations sont des multiples de quatre : à 0,75 kg par habitant, un lieu mange alors un
# nombre entier de kilos et les paniers restent des entiers. Le bourg de 52 habitants mange 39 kg ;
# chaque champ de 4 habitants en mange 3.
@pytest.mark.parametrize("capacite,relief,populations,paniers,restes,manque", [
    (0, "plaine", [52, 4, 4], [0, 7, 200],
     [0, 7 - 4 * RATION, 200 - 4 * RATION], 52 * RATION),
    (10, "plaine", [52, 4, 4], [0, 7, 200],
     [0, 0, 200 - 4 * RATION - 10], 52 * RATION - (7 - 4 * RATION) - 10),
    (10, "montagne", [52, 4, 4], [0, 7, 200],
     [0, 7 - 4 * RATION - 3, 200 - 4 * RATION - 3], 52 * RATION - 6),
    (10, "plaine", [4, 52, 4], [200, 0, 100],
     [200 - 4 * RATION - 10, 0, 100 - 4 * RATION], 52 * RATION - 10),
])
def test_consommation_par_lieu(monkeypatch, capacite, relief, populations, paniers, restes, manque):
    cellule, carte = _cellule_par_lieu(populations, paniers)
    carte[0]["relief"] = relief
    gratuite = copy.deepcopy(cellule)
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", capacite)
    _egal_kg(engine._apply_consumption(cellule, carte), manque)
    _egal_kg(cellule.food_deficit_kg, 9 + manque)
    engine._update_hunger(cellule, manque)
    assert cellule.hunger_ticks == 1
    _controle_par_lieu(cellule, restes, sum(paniers))
    engine._apply_consumption(gratuite)
    with pytest.raises(AssertionError):
        _controle_par_lieu(gratuite, restes, sum(paniers))


@pytest.mark.parametrize("facteur", [2, 0.5])
def test_commerce_a_proportion(monkeypatch, facteur):
    import sim.lieux as lieux
    # Des multiples de quatre habitants : chaque lieu mange un nombre entier de kilos.
    paniers, populations = [100, 500, 1000], [4, 8, 12]
    cellule, carte = _cellule_par_lieu(populations, paniers)
    cellule.food_deficit_kg = 0
    ecrire_stock_marchandise(cellule, "nourriture", facteur * sum(paniers))
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 0)
    attendus = [facteur * stock - population * RATION
                for population, stock in zip(populations, paniers)]
    def verifier(copie):
        assert engine._apply_consumption(copie, carte) == 0
        _controle_par_lieu(copie, attendus, facteur * sum(paniers))
    verifier(copy.deepcopy(cellule))
    partager = lieux.partager
    surfaces = [lieu.surface_km2 for lieu in lieux_de_cellule(0, cellule.area_km2)]
    monkeypatch.setattr(lieux, "partager", lambda total, poids: partager(total, surfaces))
    with pytest.raises(AssertionError):
        verifier(copy.deepcopy(cellule))


def test_donneurs_par_lieu_par_rang_croissant(monkeypatch):
    """La demande s'arrête avant d'épuiser les deux champs donneurs."""
    paniers = [0, 102, 202, 0]
    populations = [4, 4, 4, 52]
    cellule, carte = _cellule_par_lieu(populations, paniers)
    cellule.area_km2 = len(cellule.lieux) * constantes.SURFACE_KM2_PAR_LIEU + 0.5
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 10)
    besoin_bourg, besoin_champ_affame = 4 * RATION, 52 * RATION
    reste_1, reste_2 = paniers[1] - 4 * RATION, paniers[2] - 4 * RATION

    def verifier(copie):
        # Demande : le besoin du bourg + 10 au champ affamé. Envois : 10 puis le besoin du bourg.
        penurie = besoin_champ_affame - 10
        _egal_kg(engine._apply_consumption(copie, carte), penurie)
        _egal_kg(copie.food_deficit_kg, 9 + penurie)
        _controle_par_lieu(copie, [0, reste_1 - 10, reste_2 - besoin_bourg, 0], sum(paniers))

    inversee = copy.deepcopy(cellule)
    inversee.lieux[1].rang, inversee.lieux[2].rang = 2, 1
    with pytest.raises(AssertionError):
        verifier(inversee)
    verifier(cellule)


def test_consommation_par_lieu_sans_repartage_inutile(monkeypatch):
    """Des paniers déjà exacts et suffisants ne repassent pas par les grands entiers."""
    import sim.lieux as lieux
    # Des multiples de quatre habitants : chaque lieu mange un nombre entier de kilos.
    populations, paniers = [4, 8, 12], [100.25, 500, 1000]
    cellule, carte = _cellule_par_lieu(populations, paniers)
    cellule.food_deficit_kg = 0
    def interdit(*args):
        pytest.fail("repartage inutile de paniers déjà exacts")
    monkeypatch.setattr(lieux, "partager", interdit)
    assert engine._apply_consumption(cellule, carte) == 0
    _controle_par_lieu(cellule, [panier - population * RATION
                                 for population, panier in zip(populations, paniers)], sum(paniers))
    assert all(isinstance(_stock(lieu), int) for lieu in cellule.lieux[1:])


def test_bourg_miniers_ont_faim(monkeypatch):
    # Une famine dans les soixante premiers jours : le décor d'avant la soudure.
    amorcer_comme_avant_la_soudure(monkeypatch)
    original = engine._apply_consumption
    def mesurer(capacite):
        monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", capacite)
        monde, rng, affamees = World.charger(0), random.Random(0), set()
        consommation = engine._apply_consumption
        def observer(cellule, carte=None):
            penurie = consommation(cellule, carte)
            if (penurie > 0 and _stock(cellule) > 0
                    and (math.isinf(capacite) or _part(cellule, carte) > 0)):
                affamees.add(cellule.cell_id)
            return penurie
        with monkeypatch.context() as ctx:
            ctx.setattr(engine, "_apply_consumption", observer)
            for numero in range(60):
                engine.tick(monde, rng, numero_tick=numero)
        return len(affamees)
    sans, illimites = mesurer(0), mesurer(float("inf"))
    assert sans > 0 and illimites == 0
    monkeypatch.setattr(engine, "_apply_consumption", lambda cellule, carte=None: original(cellule))
    gratuite = mesurer(0)
    with pytest.raises(AssertionError):
        assert gratuite > 0
    print(f"bourgs_miniers_affames={sans}, illimites={illimites}, gratuits={gratuite}")


def test_distribution_par_lieu_documentee():
    from pathlib import Path
    def verifier(texte):
        section = texte.split("## La distribution à l'intérieur de la cellule\n")[1].split("\n## ")[0]
        for mot in ("partager", "surface", "chemin", "capacite_chemins_interieurs_kg", "par rang",
                    "dette", "somme", "commerce", "à proportion", "sans lieux", "écart", "niveau 3"):
            assert mot in section
        for obsolete in ("réputé réparti au prorata des surfaces", "consommation du stock persisté de chaque lieu"):
            assert obsolete not in section
        assert "sans lire les habitants et paniers persistés" not in texte
        assert "un seul panier reste partagé dans la cellule" not in texte
    texte = (Path(__file__).parents[1] / "MODELE.md").read_text(encoding="utf-8")
    verifier(texte)
    with pytest.raises(AssertionError):
        verifier(texte.replace("à proportion", "au hasard"))


@pytest.mark.parametrize("moyenne", [False, True])
def test_recolte_par_lieu_selon_surface(moyenne):
    monde = World.charger(0)
    cellule = next(c for c in monde.cells.values() if len(c.lieux) > 1)
    surfaces = [lieu.surface_km2 for lieu in lieux_de_cellule(cellule.cell_id, cellule.area_km2)]
    for entite in [cellule, *cellule.lieux]:
        ecrire_stock_marchandise(entite, "nourriture", 0)
    production = engine._apply_production_saison_moyenne if moyenne else engine._apply_production
    production(cellule, random.Random(0), monde.carte)
    assert _stock(cellule) > 0
    for lieu, surface in zip(cellule.lieux, surfaces):
        _egal_kg(_stock(lieu), _stock(cellule) * surface / cellule.area_km2)


def _controle_dette_par_lieu(cellule, dettes=None, faims=None):
    from fractions import Fraction
    observes = [lieu.dette_alimentaire_kg for lieu in cellule.lieux]
    assert sum(observes) == cellule.food_deficit_kg
    assert sum(map(Fraction, observes)) == Fraction(cellule.food_deficit_kg)
    assert min(observes) >= 0
    if dettes is not None:
        assert observes == dettes
    if faims is not None:
        assert [lieu.duree_faim_ticks for lieu in cellule.lieux] == faims


# La dette de départ de la cellule, 9 kg, se partage d'abord en trois dettes de 3 kg ; le manque du
# lieu affamé s'y ajoute. Le lieu affamé compte 52 habitants (39 kg) : un nombre entier de kilos.
@pytest.mark.parametrize("capacite,populations,paniers,dette,dettes,faims", [
    (0, [52, 4, 4], [0, 6, 200], 9 + 52 * RATION, [3 + 52 * RATION, 3, 3], [1, 0, 0]),
    (10, [4, 52, 4], [200, 0, 100], 9 + 52 * RATION - 10, [3, 3 + 52 * RATION - 10, 3], [0, 1, 0]),
])
def test_dette_par_lieu_manque(monkeypatch, capacite, populations, paniers, dette, dettes, faims):
    cellule, carte = _cellule_par_lieu(populations, paniers)
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", capacite)
    assert engine._apply_consumption(cellule, carte) == dette - 9
    assert cellule.food_deficit_kg == dette
    _controle_dette_par_lieu(cellule, dettes, faims)
    copie = copy.deepcopy(cellule)
    copie.lieux[0].dette_alimentaire_kg, copie.lieux[1].dette_alimentaire_kg = (
        copie.lieux[1].dette_alimentaire_kg, copie.lieux[0].dette_alimentaire_kg)
    with pytest.raises(AssertionError):
        _controle_dette_par_lieu(copie, dettes, faims)


def test_dette_par_lieu_remboursement():
    # Des multiples de quatre habitants ; chaque lieu garde de quoi manger plus 8, 6 et 6 kg, soit
    # 20 kg de surplus pour la cellule.
    populations, surplus = [4, 8, 12], [8, 6, 6]
    cellule, carte = _cellule_par_lieu(
        populations, [population * RATION + reste for population, reste in zip(populations, surplus)])
    cellule.food_deficit_kg = 40
    for lieu, dette, faim in zip(cellule.lieux, [30, 10, 0], [2, 0, 0]):
        lieu.dette_alimentaire_kg = dette
        lieu.duree_faim_ticks = faim
    assert engine._apply_consumption(cellule, carte) == 0
    assert cellule.food_deficit_kg == 40 - sum(surplus)
    _controle_dette_par_lieu(cellule, [15, 5, 0], [0, 0, 0])


def test_dette_par_lieu_nulle_sans_partager(monkeypatch):
    from sim import lieux
    # Des multiples de quatre habitants : chaque lieu mange un nombre entier de kilos.
    cellule, carte = _cellule_par_lieu([4, 8, 12], [100.25, 500, 1000])
    cellule.food_deficit_kg = 0
    cellule.lieux[0].duree_faim_ticks = 2
    monkeypatch.setattr(lieux, "partager", lambda *args: pytest.fail("partage inutile"))
    assert engine._apply_consumption(cellule, carte) == 0
    _controle_dette_par_lieu(cellule, [0, 0, 0], [0, 0, 0])


def test_dette_par_lieu_unique():
    from sim.model import creer_etat_de_lieu
    cellule = Cell(0, 100, 2)
    cellule.lieux = [creer_etat_de_lieu(0, 2, {"nourriture": 0},
                                      dette_alimentaire_kg=0.0, duree_faim_ticks=0)]
    cellule.food_deficit_kg = -1
    for stock, faim in [(0, 1), (0, 2), (100, 0)]:
        ecrire_stock_marchandise(cellule, "nourriture", stock)
        penurie = engine._apply_consumption(cellule, {0: {}})
        engine._update_hunger(cellule, penurie)
        _controle_dette_par_lieu(cellule, [cellule.food_deficit_kg], [faim])
        assert cellule.lieux[0].duree_faim_ticks == cellule.hunger_ticks


def test_dette_par_lieu_documentee():
    from pathlib import Path
    def verifier(texte):
        contenu = texte.split("### Ce que porte un lieu\n")[1].split("\n### ")[0]
        for champ in ("rang", "population", "stocks", "dette_alimentaire_kg", "duree_faim_ticks"):
            assert champ in contenu
        distribution = texte.split("## La distribution à l'intérieur de la cellule\n")[1].split("\n## ")[0]
        for mot in ("partager", "à proportion des dettes", "faim", "au bit près"):
            assert mot in distribution
        assert "Dette et faim restent portées par la cellule" not in distribution
    texte = (Path(__file__).parents[1] / "MODELE.md").read_text(encoding="utf-8")
    verifier(texte)
    with pytest.raises(AssertionError):
        verifier(texte.replace("à proportion des dettes", "au hasard"))


def test_dette_par_lieu_arrondi_cellulaire(monkeypatch):
    ration = 0.3
    populations = [1, 3, 3]
    paniers = [population * ration for population in populations]
    cellule, carte = _cellule_par_lieu(populations, paniers)
    cellule.food_deficit_kg = 0
    monkeypatch.setattr(constantes, "FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK", ration)
    manque = cellule.population * ration - sum(paniers)
    assert manque > 0  # Les lieux ont pourtant exactement leur ration locale.
    assert engine._apply_consumption(cellule, carte) == manque
    _controle_dette_par_lieu(cellule, [manque, 0, 0], [1, 0, 0])


# Premier cas : chaque panier couvre pile la ration de son lieu, sans surplus, la dette reste.
@pytest.mark.parametrize("paniers,dette_finale", [
    ([4 * RATION, 8 * RATION, 12 * RATION], 40), ([100, 100, 100], 0)])
def test_dette_par_lieu_inchangee_ou_effacee(monkeypatch, paniers, dette_finale):
    from sim import lieux
    cellule, carte = _cellule_par_lieu([4, 8, 12], paniers)
    cellule.food_deficit_kg = 40
    for lieu, dette in zip(cellule.lieux, [30, 10, 0]):
        lieu.dette_alimentaire_kg = dette
        lieu.duree_faim_ticks = 2
    porter = engine._porter_dette_et_faim_sur_les_lieux
    def sans_partage_de_dette(*args):
        with monkeypatch.context() as garde:
            garde.setattr(lieux, "partager", lambda *args: pytest.fail("partage inutile de dette"))
            return porter(*args)
    monkeypatch.setattr(engine, "_porter_dette_et_faim_sur_les_lieux", sans_partage_de_dette)
    assert engine._apply_consumption(cellule, carte) == 0
    assert cellule.food_deficit_kg == dette_finale
    _controle_dette_par_lieu(cellule, [30, 10, 0] if dette_finale else [0, 0, 0], [0, 0, 0])


def test_dette_par_lieu_creation_et_sans_carte():
    from sim.model import creer_etat_de_lieu
    lieu = creer_etat_de_lieu(0, 2, {"nourriture": 0},
                             dette_alimentaire_kg=7.5, duree_faim_ticks=3)
    cellule = Cell(0, 100, 2)
    cellule.lieux = [lieu]
    avant = copy.deepcopy(lieu)
    assert engine._apply_consumption(cellule) > 0
    assert lieu == avant
    assert lieu.dette_alimentaire_kg == 7.5 and lieu.duree_faim_ticks == 3


def test_dette_par_lieu_lecture_faim_couverte(monkeypatch, tmp_path):
    from sim.tests import test_write_coverage as couverture
    import ast
    class SansLecture(ast.NodeTransformer):
        def visit_Attribute(self, noeud):
            if noeud.attr == "duree_faim_ticks" and isinstance(noeud.ctx, ast.Load):
                return ast.copy_location(ast.Constant(0), noeud)
            return self.generic_visit(noeud)
    fichiers = []
    for fichier in couverture._SIM_SOURCE_FILES:
        cible = tmp_path / fichier.name
        cible.write_text(ast.unparse(SansLecture().visit(ast.parse(fichier.read_text()))), encoding="utf-8")
        fichiers.append(cible)
    couverture.test_all_dataclass_fields_have_write_and_read_sites()
    monkeypatch.setattr(couverture, "_SIM_SOURCE_FILES", fichiers)
    with pytest.raises(AssertionError, match="duree_faim_ticks : aucun site de lecture"):
        couverture.test_all_dataclass_fields_have_write_and_read_sites()


def _rue(theta, identifiant=0, **extras):
    return Rue(identifiant, [(0.0, 0.0), (math.cos(theta), math.sin(theta))], 4.0, **extras)


def _place(x, y, origine=TIRAGE):
    return Place(x, y, 0.0, 0.0, origine)


def _direction(monde, cid, rang):
    cellule = monde.cells[cid]
    surfaces = [lieu.surface_km2 for lieu in lieux_de_cellule(cid, cellule.area_km2)]
    lieu_places = places_de_cellule(
        cid, monde.carte[cid], surfaces, *monde.ancres_des_bourgs[cid])
    bourg, lieu = lieu_places[0], lieu_places[rang]
    return math.atan2(lieu.y_m - bourg.y_m, lieu.x_m - bourg.x_m), lieu_places


def _poser(monde, cid, theta, rues=None):
    monde.plans[cid] = Plan(rues=rues if rues is not None else [_rue(theta)])


_DECOUVERTE = None


def _jouer(poser=None, relever=False):
    """Trente ticks, graine 0. `relever` compte la faim du bourg."""
    monde = World.charger(0)
    if poser:
        poser(monde)
    original = engine._apply_consumption
    penuries = {}

    def suivre(cell, carte=None, facteurs=None):
        penurie = original(cell, carte) if facteurs is None else original(cell, carte, facteurs)
        penuries[cell.cell_id] = penurie
        return penurie

    engine._apply_consumption = suivre
    faims, sommes, premier = {}, {}, {}
    try:
        rng = random.Random(0)
        for numero in range(30):
            penuries.clear()
            engine.tick(monde, rng, numero)
            if not relever:
                continue
            for cid, cell in monde.cells.items():
                if not cell.lieux:
                    continue
                bourg = next(lieu for lieu in cell.lieux if lieu.rang == 0)
                if bourg.duree_faim_ticks <= 0:
                    continue
                faims[cid] = faims.get(cid, 0) + 1
                sommes[cid] = sommes.get(cid, 0.0) + penuries.get(cid, 0.0)
                if cid in premier:
                    continue
                champs = [lieu for lieu in cell.lieux if lieu.rang >= 1 and _stock(lieu) > 0]
                if champs:
                    vise = max(champs, key=lambda lieu: (_stock(lieu), -lieu.rang))
                    premier[cid] = vise.rang
    finally:
        engine._apply_consumption = original
    return monde, faims, sommes, premier


def _cible():
    """Première cellule, par cell_id, où le bourg a faim et un champ garde du grain."""
    global _DECOUVERTE
    if _DECOUVERTE is None:
        _, faims, sommes, premier = _jouer(relever=True)
        cid = min(premier)
        _DECOUVERTE = (cid, premier[cid], faims[cid], sommes[cid])
    return _DECOUVERTE


def test_route_vers_lieu():
    bourg = _place(0, 0, CENTROIDE)
    alpha = math.radians(20)
    symetriques = (bourg, _place(math.cos(alpha), math.sin(alpha)),
                   _place(math.cos(-alpha), math.sin(-alpha)))
    assert lieu_de_la_route(_rue(0), symetriques)[0] == 1
    with pytest.raises(AssertionError):
        assert lieu_de_la_route(_rue(0), symetriques)[0] == 2
    est, nord = _place(1, 0), _place(0, 1)
    axe = (bourg, est)
    assert lieu_de_la_route(_rue(0), axe)[0] == lieu_de_la_route(
        Rue(0, [(1.0, 0.0), (0.0, 0.0)], 4.0), axe)[0] == 1

    def par_le_plus_proche(rue, lieu_places):
        premier, dernier = rue.points[0], rue.points[-1]
        bout = premier if _eloignement_test(premier) <= _eloignement_test(dernier) else dernier
        if bout[0] == 0 and bout[1] == 0:
            return None
        return lieu_de_la_route(Rue(0, [(0.0, 0.0), bout], 4.0), lieu_places)[0]

    with pytest.raises(AssertionError):
        assert par_le_plus_proche(Rue(0, [(1.0, 0.0), (0.0, 0.0)], 4.0), axe) == 1
    presque = math.radians(179)
    opposees = (bourg, _place(math.cos(-presque), math.sin(-presque)))
    assert lieu_de_la_route(_rue(presque), opposees)[0] == 1
    with pytest.raises(AssertionError):
        assert abs(presque - (-presque)) <= math.radians(constantes.ANGLE_ROUTE_INTERIEURE_DEGRES)
    egalite = (bourg, est, nord)
    assert lieu_de_la_route(Rue(0, [(1.0, 0.0), (0.0, 1.0)], 4.0), egalite)[0] == 2
    rang, raison = lieu_de_la_route(Rue(0, [(0.0, 0.0), (0.0, 0.0)], 4.0), axe)
    assert rang is None and "sans direction" in raison

    monde = World.charger(0)
    cid = next(c for c in sorted(monde.cells) if len(monde.cells[c].lieux) == 2)
    phi, lieu_places = _direction(monde, cid, 1)
    assert lieu_de_la_route(_rue(phi), lieu_places)[0] == 1
    assert lieu_de_la_route(_rue(phi + math.radians(29)), lieu_places)[0] == 1
    manquee, raison = lieu_de_la_route(_rue(phi + math.radians(31)), lieu_places)
    assert manquee is None and "30" in raison
    chantier = _rue(phi, en_chantier=True, foyers=1, travail_requis=1000, travail_fourni=0)
    porte = Rue(0, [(0.0, 0.0), (math.cos(phi), math.sin(phi))], 4.0,
                porte_cell_id=1 if cid != 1 else 2)
    _poser(monde, cid, phi, [chantier])
    assert routes_vers_les_lieux(monde, cid)[0] is None
    _poser(monde, cid, phi, [porte])
    assert routes_vers_les_lieux(monde, cid)[0] is None
    _poser(monde, cid, phi, [chantier, Rue(1, [(0.0, 0.0), (math.cos(phi), math.sin(phi))], 4.0)])
    atteints, _ = routes_vers_les_lieux(monde, cid)
    assert 1 in atteints
    assert facteurs_des_routes(monde)[cid] == {1: constantes.FACTEUR_ROUTE_INTERIEURE}
    _poser(monde, cid, phi, [Rue(0, [(0.0, 0.0), (math.cos(phi), math.sin(phi))], 4.0),
                             Rue(1, [(0.0, 0.0), (math.cos(phi), math.sin(phi))], 4.0)])
    assert facteurs_des_routes(monde)[cid][1] == constantes.FACTEUR_ROUTE_INTERIEURE


def _eloignement_test(point):
    return point[0] * point[0] + point[1] * point[1]


def test_route_capacite(monkeypatch):
    monkeypatch.setattr(constantes, "CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK", 5)
    facteur = constantes.FACTEUR_ROUTE_INTERIEURE
    # Le bourg de 52 habitants mange 39 kg ; chaque champ de 4 habitants en mange 3.
    besoin_bourg, reste_1, reste_2, capacite = 52 * RATION, 7 - 4 * RATION, 200 - 4 * RATION, 5
    assert reste_1 < capacite < reste_2

    def mesurer(facteurs):
        cellule, carte = _cellule_par_lieu([52, 4, 4], [0, 7, 200])
        penurie = engine._apply_consumption(cellule, carte, facteurs)
        return penurie, [_stock(lieu) for lieu in cellule.lieux], cellule

    def verifier(facteurs, penurie, paniers):
        obtenu, observes, cellule = mesurer(facteurs)
        _egal_kg(obtenu, penurie)
        for observe, attendu in zip(observes, paniers):
            _egal_kg(observe, attendu)
        _controle_par_lieu(cellule, paniers, 207)
        _egal_kg(cellule.food_deficit_kg, 9 + penurie)

    sans_facteur = besoin_bourg - reste_1 - capacite
    avec_facteur = besoin_bourg - reste_1 - capacite * facteur
    verifier(None, sans_facteur, [0, 0, reste_2 - capacite])
    verifier({2: facteur}, avec_facteur, [0, 0, reste_2 - capacite * facteur])
    verifier({1: facteur}, sans_facteur, [0, 0, reste_2 - capacite])
    # Le rang 1 n'a que 4 kg au-dessus de sa ration, déjà sous la capacité 5.
    verifier({1: facteur, 2: facteur}, avec_facteur, [0, 0, reste_2 - capacite * facteur])
    with pytest.raises(AssertionError):
        verifier({1: facteur}, avec_facteur, [0, 0, reste_2 - capacite * facteur])


def test_route_commerce(monkeypatch):
    cid, rang, _, _ = _cible()
    monde = World.charger(0)
    theta, _ = _direction(monde, cid, rang)
    _poser(monde, cid, theta)
    transport = engine._facteur_transport_pour_cellule(cid, monde.carte)
    capacite = constantes.capacite_chemins_interieurs_kg(1, transport)
    vus = {}
    original = engine._apply_commerce

    def espion(world, total, marchandise=None, capacite_restante=None, ctx_maritime=None,
               chemins=None, facteurs=None):
        if chemins and "chemins" not in vus:
            vus["chemins"] = {i: dict(table) for i, table in chemins.items()}
        return original(world, total, marchandise, capacite_restante, ctx_maritime, chemins, facteurs)

    monkeypatch.setattr(engine, "_apply_commerce", espion)
    engine.tick(monde, random.Random(0), 0)
    table = vus["chemins"][cid]
    _egal_kg(table[rang], constantes.FACTEUR_ROUTE_INTERIEURE * capacite)
    for autre, valeur in table.items():
        if autre != rang:
            _egal_kg(valeur, capacite)
    sans = World.charger(0)

    class _Memoire(dict):
        def __init__(self):
            super().__init__()
            self.initial = {}

        def __setitem__(self, cle, valeur):
            if cle not in self.initial and isinstance(valeur, dict):
                self.initial[cle] = dict(valeur)
            super().__setitem__(cle, valeur)

    chemins = _Memoire()
    original(sans, [0.0], chemins=chemins)
    assert chemins.initial
    for i, valeurs in chemins.initial.items():
        transport_i = engine._facteur_transport_pour_cellule(i, sans.carte)
        attendu = constantes.capacite_chemins_interieurs_kg(1, transport_i)
        for valeur in valeurs.values():
            _egal_kg(valeur, attendu)
    rangs = [lieu.rang for lieu in sans.cells[cid].lieux if lieu.rang >= 1]
    nu = engine._capacites_interieures(capacite, rangs, None)
    assert all(valeur == capacite for valeur in nu.values())
    with pytest.raises(AssertionError):
        assert nu[rang] == constantes.FACTEUR_ROUTE_INTERIEURE * capacite


def test_route_nourrit_le_bourg(monkeypatch):
    cid, rang, faim_sans, somme_sans = _cible()
    monde = World.charger(0)
    theta, _ = _direction(monde, cid, rang)

    def poser(cible):
        _poser(cible, cid, theta)

    _, faims, sommes, _ = _jouer(poser, relever=True)
    faim_avec, somme_avec = faims.get(cid, 0), sommes.get(cid, 0.0)
    print(f"cellule={cid}, rang={rang}, angle={math.degrees(theta):.0f}°, "
          f"faim_sans={faim_sans}, penurie_sans={somme_sans}, "
          f"faim_avec={faim_avec}, penurie_avec={somme_avec}")
    assert faim_avec < faim_sans and somme_avec < somme_sans
    monkeypatch.setattr(constantes, "FACTEUR_ROUTE_INTERIEURE", 1)
    _, neutres_faim, neutres_somme, _ = _jouer(poser, relever=True)
    with pytest.raises(AssertionError):
        assert (neutres_faim.get(cid, 0) < faim_sans
                and neutres_somme.get(cid, 0.0) < somme_sans)


def _sans_plans(monde):
    document = monde.to_dict()
    del document["plans"]
    return document


def test_route_vers_le_desert():
    cid, rang, _, _ = _cible()
    reference, *_ = _jouer()
    monde = World.charger(0)
    theta, _ = _direction(monde, cid, rang)
    _poser(monde, cid, theta + math.pi)
    deserts, *_ = _jouer(lambda cible: _poser(cible, cid, theta + math.pi))
    assert _sans_plans(deserts) == _sans_plans(reference)
    atteint, raison = routes_vers_les_lieux(monde, cid)
    assert atteint is None and "30" in raison and "aucun lieu" in raison
    nourri, *_ = _jouer(lambda cible: _poser(cible, cid, theta))
    with pytest.raises(AssertionError):
        assert _sans_plans(nourri) == _sans_plans(reference)


def test_sans_route(monkeypatch):
    import sim.places as places_module
    monde = World.charger(0)
    cid = next(c for c in sorted(monde.cells) if len(monde.cells[c].lieux) >= 2)
    theta, _ = _direction(monde, cid, 1)
    chantier = World.charger(0)
    _poser(chantier, cid, theta, [_rue(
        theta, en_chantier=True, foyers=1, travail_requis=1000, travail_fourni=0)])
    porte = World.charger(0)
    _poser(porte, cid, theta, [Rue(
        0, [(0.0, 0.0), (math.cos(theta), math.sin(theta))], 4.0,
        porte_cell_id=1 if cid != 1 else 2)])
    vise = World.charger(0)
    _poser(vise, cid, theta)

    def echoue(*args, **kwargs):
        raise RuntimeError("places calculées")

    monkeypatch.setattr(places_module, "places_de_cellule", echoue)
    rng = random.Random(0)
    for numero in range(30):
        engine.tick(monde, rng, numero)
    engine.tick(chantier, random.Random(0), 0)
    engine.tick(porte, random.Random(0), 0)
    with pytest.raises(RuntimeError, match="places calculées"):
        engine.tick(vise, random.Random(0), 0)


def test_route_sans_maitre(monkeypatch):
    from sim import maitres
    from sim.model import EtatDeLieu
    from sim.tests.test_maisons import _tick_sans_lecture_registre
    cid, rang, _, _ = _cible()
    monde = World.charger(0)
    theta, _ = _direction(monde, cid, rang)
    _poser(monde, cid, theta)
    vu = {}
    original = engine._apply_consumption

    def suivre(cell, carte=None, facteurs=None):
        if cell.cell_id == cid and facteurs:
            vu["facteurs"] = dict(facteurs)
        if facteurs is None:
            return original(cell, carte)
        return original(cell, carte, facteurs)

    monkeypatch.setattr(engine, "_apply_consumption", suivre)

    def lire(self):
        raise RuntimeError("maître lu au tick")

    def attribuer(*args):
        raise RuntimeError("attribution au tick")

    def controler(tick, cible):
        with monkeypatch.context() as garde:
            garde.setattr(EtatDeLieu, "maitre", property(lire))
            garde.setattr(maitres, "attribuer_maitres", attribuer)
            _tick_sans_lecture_registre(garde, cible, tick, cible.ticks_ecoules)

    controler(engine.tick, monde)
    assert vu["facteurs"][rang] == constantes.FACTEUR_ROUTE_INTERIEURE
    charge = World.charger(0)
    attendues = places_du_monde(charge)
    for cell_id, cellule in charge.cells.items():
        surfaces = [lieu.surface_km2 for lieu in lieux_de_cellule(cell_id, cellule.area_km2)]
        obtenu = places_de_cellule(
            cell_id, charge.carte[cell_id], surfaces, *charge.ancres_des_bourgs[cell_id])
        assert obtenu == attendues[cell_id]
    assert "ancres_des_bourgs" not in charge.to_dict()
    assert World({1: Cell(1, 1.0, 0)}, []).ancres_des_bourgs is None

    def impur(cible, rng, numero):
        # Les places du monde chargé suivent ses ancres gardées ; les ancres, elles, se lisent sur les maîtres.
        from sim.places import ancres_des_bourgs
        ancres_des_bourgs(cible)
        return engine.tick(cible, rng, numero)

    with pytest.raises(RuntimeError, match="maître lu"):
        controler(impur, monde)


def test_route_documentee():
    from pathlib import Path
    texte = (Path(__file__).parents[1] / "MODELE.md").read_text(encoding="utf-8")
    section = texte.split("## La distribution à l'intérieur de la cellule\n")[1].split("\n## ")[0]
    for mot in ("FACTEUR_ROUTE_INTERIEURE", "ANGLE_ROUTE_INTERIEURE_DEGRES",
                "porte_cell_id", "ancres_des_bourgs", "niveau 2"):
        assert mot in section
    plan = texte.split("## Le plan du bourg\n")[1].split("\n## ")[0]
    assert "vers un lieu" in plan and "porte_cell_id" in plan
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    assert "sim/routes_interieures.py" in readme
    with pytest.raises(AssertionError):
        assert "FACTEUR_ROUTE_INTERIEURE" in section.replace("FACTEUR_ROUTE_INTERIEURE", "retirée")


def test_sans_route_ne_parcourt_pas_les_rues_vides():
    """Un plan vide est écarté avant tout parcours ou calcul de places."""
    from types import SimpleNamespace

    class RuesVides(list):
        def __iter__(self):
            raise AssertionError("parcours de rues vides")

    monde = World({0: Cell(0, 1.0, 0)}, [])
    monde.ancres_des_bourgs = {}
    monde.plans[0] = SimpleNamespace(rues=RuesVides())
    assert facteurs_des_routes(monde) == {}


def test_sans_route_ne_cherche_pas_de_facteur_par_cellule(monkeypatch):
    """Le tick sans route garde le chemin cellulaire sans accès aux facteurs."""
    consultations = []

    class FacteursVides(dict):
        def __bool__(self):
            consultations.append(1)
            return False

        def get(self, *args):
            raise AssertionError("recherche de facteur sans route")

    monkeypatch.setattr(engine.routes, "facteurs_des_routes", lambda monde: FacteursVides())
    totaux = []
    for taille in (1, 4):
        monde = World({cid: Cell(cid, 1.0, 0) for cid in range(taille)}, [])
        engine.tick(monde, random.Random(0), 0)
        assert monde.ticks_ecoules == 1
        totaux.append(len(consultations))
        consultations.clear()
    assert totaux[0] > 0 and totaux[0] == totaux[1]


# Le mieux-vivre au rythme de l'année : hors faim, un lieu ne perd au plus que le
# plafond annuel lu dans `jeu/data/departs.toml`, au prorata des jours joués.
_JOURS_DU_MIEUX_VIVRE = 120


def _releve_hors_faim(monde, ticks):
    """(cell_id, rang) → (habitants avant, après) des lieux habités au départ qui n'ont jamais eu faim.

    La faim d'un lieu se lit à sa durée de faim ou à sa dette : la migration de famine et
    la mort par la dette ne prennent que ces lieux-là, qui sortent donc du relevé.
    """
    def affames():
        return {(cid, lieu.rang) for cid, cellule in monde.cells.items() for lieu in cellule.lieux
                if lieu.duree_faim_ticks > 0 or lieu.dette_alimentaire_kg > 0}
    avant = {(cid, lieu.rang): lieu.population for cid, cellule in monde.cells.items()
             for lieu in cellule.lieux if lieu.population > 0}
    exclus = affames()
    rng = random.Random(0)
    for numero in range(ticks):
        engine.tick(monde, rng, numero)
        exclus |= affames()
    apres = {(cid, lieu.rang): lieu.population for cid, cellule in monde.cells.items() for lieu in cellule.lieux}
    return {cle: (n, apres[cle]) for cle, n in avant.items() if cle not in exclus}


def _controler_mieux_vivre(releve, ticks):
    assert releve, "échantillon vide : aucun lieu habité et nourri"
    part = (constantes.plafond_annuel_de_depart() * ticks * constantes.TICK_DURATION_DAYS
            / constantes.CALENDAR_DAYS_PER_YEAR)
    def borne(avant):
        return part * avant + constantes.TAILLE_FOYER
    (cid, rang), (avant, apres) = max(releve.items(), key=lambda e: ((e[1][0] - e[1][1]) / e[1][0], e[0]))
    trop = sorted(cle for cle, (n, m) in releve.items() if n - m > borne(n))
    print(f"lieux nourris={len(releve)}, au-delà du plafond={len(trop)}, pire lieu : cellule {cid}, "
          f"rang {rang}, {avant} → {apres} habitants ({(avant - apres) / avant:.2%}, borne {borne(avant):.0f})")
    assert not trop, f"{len(trop)} lieux nourris perdent plus que le plafond annuel : {trop[:10]}"


def test_mieux_vivre_ne_vide_pas_un_lieu_nourri():
    monde = World.charger(0)
    vide = copy.deepcopy(monde)
    for cellule in vide.cells.values():
        for lieu in cellule.lieux:
            lieu.population = 0
    with pytest.raises(AssertionError, match="échantillon vide"):
        _controler_mieux_vivre(_releve_hors_faim(vide, 0), _JOURS_DU_MIEUX_VIVRE)
    releve = _releve_hors_faim(monde, _JOURS_DU_MIEUX_VIVRE)
    cle = max(releve, key=lambda c: (releve[c][0], c))
    moitie = dict(releve)
    moitie[cle] = (releve[cle][0], releve[cle][0] // 2)
    with pytest.raises(AssertionError, match="perdent plus que le plafond"):
        _controler_mieux_vivre(moitie, _JOURS_DU_MIEUX_VIVRE)
    _controler_mieux_vivre(releve, _JOURS_DU_MIEUX_VIVRE)


# --- Le bourg d'une ville affamée tire le grain de ses champs -------------------

@pytest.fixture(scope="module")
def monde_de_1400():
    return World.charger(0)


def _vider_le_bourg(monde, cid):
    """Le panier du bourg à zéro, la cellule portant la somme de ses lieux : le bourg doit tout tirer."""
    cellule = monde.cells[cid]
    bourg = next(lieu for lieu in cellule.lieux if lieu.rang == 0)
    ecrire_stock_marchandise(cellule, constantes.MARCHANDISE_NOURRITURE, _stock(cellule) - _stock(bourg))
    ecrire_stock_marchandise(bourg, constantes.MARCHANDISE_NOURRITURE, 0.0)


def _paris_affame(monde):
    paris = monde.attribution_villes.placees["Paris"]
    assert monde.cells[paris].population > monde.populations_soutenables[paris], "Paris devrait être affamé"
    assert len(monde.cells[paris].lieux) > 1, "Paris sans champ : rien à tirer"
    return paris


def _envois_des_champs(monde, cid, facteurs):
    """Consomme la cellule ; rend la pénurie, les kilos envoyés par chaque champ au-delà de sa ration et la masse avant/après."""
    cellule = monde.cells[cid]
    ration = constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    champs = sorted((lieu for lieu in cellule.lieux if lieu.rang >= 1), key=lambda lieu: lieu.rang)
    avant = {lieu.rang: _stock(lieu) for lieu in champs}
    masse = _stock(cellule)
    if facteurs is None:
        penurie = engine._apply_consumption(cellule, monde.carte)
    else:
        penurie = engine._apply_consumption(cellule, monde.carte, facteurs)
    envois = {lieu.rang: avant[lieu.rang] - _stock(lieu) - lieu.population * ration for lieu in champs}
    affames = [lieu.rang for lieu in champs if lieu.duree_faim_ticks > 0]
    return penurie, envois, affames, (masse, _stock(cellule), cellule.population * ration)


def test_ville_affamee_le_bourg_tire_le_grain_de_ses_champs_au_rayon(monde_de_1400):
    rayon = constantes.rayon_ville_affamee_jours()
    assert rayon > 1, "les données du dépôt sont neutres : la règle n'est pas posée"
    monde = copy.deepcopy(monde_de_1400)
    paris = _paris_affame(monde)
    chemins = engine._chemins_des_villes_affamees(monde)
    assert chemins[paris] == dict.fromkeys(range(1, len(monde.cells[paris].lieux)), rayon)
    # Une cellule qui se nourrit n'a pas de chemin élargi.
    assert all(monde.cells[cid].population > monde.populations_soutenables[cid] for cid in chemins)
    _vider_le_bourg(monde, paris)
    c = constantes.capacite_chemins_interieurs_kg(1, engine._facteur_transport_pour_cellule(paris, monde.carte))
    # Un champ porte des kilos entiers (`lieux.partager`) : la ration de ses habitants laisse une
    # fraction de kilo que le plus fort reste arrondit. Un envoi se lit donc à moins d'un kilo près.
    arrondi = 1.0
    mesures = {}
    for nom, facteurs in (("rayon", chemins[paris]), ("avant", None)):
        penurie, envois, affames, (masse_avant, masse_apres, besoin) = _envois_des_champs(
            copy.deepcopy(monde), paris, facteurs)
        # Aucun kilo créé : la masse perd ce qui a été mangé, ni plus ni moins.
        assert math.isclose(masse_avant - masse_apres, besoin - penurie, rel_tol=1e-9), nom
        # Chaque champ mange sa ration avant d'envoyer : aucun n'a faim, aucun n'envoie à perte.
        assert not affames, f"{nom} : champs affamés {affames}"
        assert min(envois.values()) > -arrondi, nom
        mesures[nom] = (penurie, envois)
    penurie, envois = mesures["rayon"]
    print(f"Paris, bourg vidé : pénurie {mesures['avant'][0] / 1000:.1f} t avant, {penurie / 1000:.1f} t au rayon {rayon} ; "
          f"plus gros envoi d'un champ {max(envois.values()) / 1000:.2f} t (c = {c / 1000:.2f} t)")
    assert max(mesures["avant"][1].values()) < c + arrondi
    assert max(envois.values()) < rayon * c + arrondi
    assert max(envois.values()) > c, "le rayon n'élargit aucun chemin"
    assert penurie < mesures["avant"][0]


def _jouer_un_tick(monde, monkeypatch, cid, neutraliser=False):
    """Un tick de la graine 0, le bourg de `cid` vidé après le commerce (l'appel le remplirait) ;
    rend la consommation de chaque cellule (pénurie, paniers) et le monde."""
    releve = {}
    faim, commerce = engine._update_hunger, engine._apply_commerce

    def relever(cellule, penurie):
        releve[cellule.cell_id] = (penurie, _stock(cellule), tuple(_stock(lieu) for lieu in cellule.lieux))
        faim(cellule, penurie)

    def commercer_puis_vider(world, *args, **kwargs):
        commerce(world, *args, **kwargs)
        _vider_le_bourg(world, cid)

    with monkeypatch.context() as patch:
        patch.setattr(engine, "_update_hunger", relever)
        patch.setattr(engine, "_apply_commerce", commercer_puis_vider)
        if neutraliser:
            patch.setattr(engine, "_chemins_des_villes_affamees", lambda monde: {})
        engine.tick(monde, random.Random(0), 0)
    return releve, json.dumps(monde.to_dict(), sort_keys=True)


def test_ville_affamee_seule_change_au_tick(monde_de_1400, monkeypatch):
    monde = copy.deepcopy(monde_de_1400)
    paris = _paris_affame(monde)
    chemins = engine._chemins_des_villes_affamees(monde)
    regle, _ = _jouer_un_tick(copy.deepcopy(monde), monkeypatch, paris)
    avant, _ = _jouer_un_tick(copy.deepcopy(monde), monkeypatch, paris, neutraliser=True)
    hors = [cid for cid in regle if cid not in chemins]
    assert hors, "échantillon vide : aucune cellule hors des villes affamées"
    # La consommation de toute cellule hors des villes affamées est celle d'avant, au bit près.
    assert [cid for cid in hors if regle[cid] != avant[cid]] == []
    print(f"Paris, bourg vidé après le commerce : pénurie {avant[paris][0] / 1000:.1f} t avant, "
          f"{regle[paris][0] / 1000:.1f} t avec la règle")
    assert regle[paris][0] < avant[paris][0], "le bourg de Paris n'a pas moins faim"


def test_avec_un_rayon_de_un_le_tick_est_celui_d_avant(monde_de_1400, monkeypatch):
    monde = copy.deepcopy(monde_de_1400)
    paris = _paris_affame(monde)
    with monkeypatch.context() as patch:
        patch.setattr(constantes, "rayon_ville_affamee_jours", lambda chemin=None: 1)
        assert engine._chemins_des_villes_affamees(monde) == {}
        _, regle = _jouer_un_tick(copy.deepcopy(monde), monkeypatch, paris)
        _, avant = _jouer_un_tick(copy.deepcopy(monde), monkeypatch, paris, neutraliser=True)
    assert regle == avant
    # Contre-épreuve : au rayon du dépôt, le même tick n'est plus celui d'avant.
    _, regle = _jouer_un_tick(copy.deepcopy(monde), monkeypatch, paris)
    _, avant = _jouer_un_tick(copy.deepcopy(monde), monkeypatch, paris, neutraliser=True)
    assert regle != avant
