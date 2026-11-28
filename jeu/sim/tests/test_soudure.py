"""La soudure de 1400 : le monde tient sa première année sans joueur.

Au 1er janvier 1400, les greniers des foyers portent ce qui reste de la
récolte de 1399, de quoi manger jusqu'à la moisson (`JOUR_DE_LA_MOISSON`,
`jours_de_soudure`, `sim.world._seed_food_stock`). La preuve : graine 0,
sans joueur, l'IA active, au 365e jour, aucune cellule de la table de
référence ne perd plus de la moitié de ses habitants
par la faim. Contre-épreuve, sur le même monde : la réserve de cinq jours
d'avant tue de faim plus que la soudure au 90e jour, dans la table et dans
sa pire cellule.

La pire cellule de la table, Pise, perd 9,0 % de ses habitants par la faim au
365e jour. Au 90e jour, la soudure laisse mourir de faim 0,001 % des
habitants de la table ; la réserve de cinq jours, 0,57 %, et 7,1 % de ceux de
York. À l'échelle de 1400, la récolte du jour nourrit presque tout le monde :
même cinq jours de réserve ne font perdre la moitié d'aucune cellule dans
l'année (la pire, Étampes, en perd 14,7 %).

Les morts de faim se comptent à part de la mort ordinaire, qui frappe chaque lieu
habité, faim ou non : chaque jour, la faim d'un lieu endetté lui retire
`population × min(dette / population × HUNGER_DEATH_SCALE × facteur, plafond)`
habitants, la part de ses morts que la faim ajoute à la mort ordinaire.
"""
import random

import pytest

import sim.constants as constantes
from sim import engine
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.ia import jouer_ia
from sim.tests.test_epreuve_jalon2 import lire_reference, placer
from sim.world import World

PART_MORTE_DE_FAIM_MAXIMALE = 0.5


def _cellules_de_la_table(monde):
    """Chaque cellule que place la table de référence (points, régions), avec ses noms."""
    reference = lire_reference()
    noms = {}
    for bloc in ("points_connus", "points", "declares"):
        for point in reference[bloc]:
            cid = placer(monde, point)
            if cid is not None:
                noms.setdefault(cid, []).append(point["nom"])
    for bloc in ("regions_denses", "regions_vides"):
        for region in reference[bloc]:
            for nom, lat, lon in region["points"]:
                cid = placer(monde, {"nom": nom, "lat": lat, "lon": lon})
                if cid is not None:
                    noms.setdefault(cid, []).append(f"{region['nom']}/{nom}")
    return noms


def _jouer_sans_joueur(monkeypatch, ticks):
    """Graine 0, l'IA active, aucun geste du joueur ; rend le monde, ses morts de faim et la table."""
    monde = World.charger(rng_seed=0)
    table = _cellules_de_la_table(monde)
    depart = {cid: monde.cells[cid].population for cid in table}
    morts = dict.fromkeys(table, 0.0)
    mortalite = engine._apply_mortality

    def compter(cellule, *facteurs):
        if cellule.cell_id in morts:
            # La part de la faim dans les morts du jour, avant que la mortalité ne les retire.
            for lieu in cellule.lieux:
                if lieu.population > 0 and lieu.dette_alimentaire_kg > 0:
                    faim = lieu.dette_alimentaire_kg / lieu.population * constantes.HUNGER_DEATH_SCALE
                    if facteurs and facteurs[0] is not None:
                        faim *= facteurs[0].get((cellule.cell_id, lieu.rang), 1.0)
                    morts[cellule.cell_id] += lieu.population * min(faim, constantes.MAX_DEATH_RATE_PER_TICK)
        mortalite(cellule, *facteurs)

    monkeypatch.setattr(engine, "_apply_mortality", compter)
    rng, releve = random.Random(0), []
    maisons = toutes_les_maisons_de_l_ia(monde)
    for _ in range(ticks):
        jouer_ia(monde, releve, maisons)
        engine.tick(monde, rng, monde.ticks_ecoules)
    return monde, table, depart, morts, releve


def _au_bourg(monde, cid):
    """Les habitants du bourg (rang 0) de la cellule."""
    return next(lieu.population for lieu in monde.cells[cid].lieux if lieu.rang == 0)


def _mortes_de_faim(table, depart, morts):
    """Les cellules de la table qui ont perdu plus de la moitié de leurs habitants par la faim."""
    assert table, "échantillon vide : la table de référence ne place aucune cellule"
    assert all(depart[cid] > 0 for cid in table), "une cellule de la table part sans habitant"
    return sorted((round(morts[cid] / depart[cid], 4), cid, table[cid][0]) for cid in table
                  if morts[cid] / depart[cid] > PART_MORTE_DE_FAIM_MAXIMALE)


def test_la_soudure_porte_la_ration_jusqu_a_la_moisson():
    monde = World.charger(rng_seed=0)
    jours = constantes.jours_de_soudure(0)
    assert jours == constantes.JOUR_DE_LA_MOISSON == 212
    ration = constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK / constantes.TICK_DURATION_DAYS
    habitants = sum(c.population for c in monde.cells.values())
    stock = sum(c.food_stock_kg for c in monde.cells.values())
    # Niveau 1, ordre de grandeur : les sept douzièmes d'une année de ration.
    assert stock == pytest.approx(habitants * ration * jours, rel=1e-9)
    assert 0.5 < stock / (habitants * ration * constantes.CALENDAR_DAYS_PER_YEAR) < 0.65
    # Une ville porte sa ration comme une campagne : Paris, pas seulement sa cellule.
    paris = monde.cells[monde.attribution_villes.placees["Paris"]]
    assert paris.food_stock_kg == pytest.approx(paris.population * ration * jours)
    # La moisson passée, la soudure recommence à l'année : jamais négative, jamais nulle avant.
    assert constantes.jours_de_soudure(constantes.JOUR_DE_LA_MOISSON) == 0
    assert constantes.jours_de_soudure(constantes.JOUR_DE_LA_MOISSON + 1) == constantes.CALENDAR_DAYS_PER_YEAR - 1


def test_la_premiere_annee_tient_sans_joueur(monkeypatch):
    monde, table, depart, morts, releve = _jouer_sans_joueur(monkeypatch, constantes.CALENDAR_DAYS_PER_YEAR)
    assert monde.ticks_ecoules == constantes.CALENDAR_DAYS_PER_YEAR
    assert len(table) >= 50 and releve, "échantillon vide : ni table ni geste de l'IA"
    fautives = _mortes_de_faim(table, depart, morts)
    pires = sorted(table, key=lambda cid: (-morts[cid] / depart[cid], cid))[:3]
    print(f"{len(table)} cellules ; pires : " + " ; ".join(
        f"{table[cid][0]} ({cid}) {morts[cid] / depart[cid]:.1%} morts de faim, "
        f"{monde.cells[cid].population} habitants dont {_au_bourg(monde, cid)} au bourg" for cid in pires)
        + f" ; {len(releve)} gestes de l'IA")
    assert not fautives, f"cellules mortes de faim à plus de moitié au 365e jour : {fautives}"


def _faim_de_la_table(table, depart, morts):
    """La part des habitants de la table morte de faim, et celle de sa pire cellule."""
    assert table and all(depart[cid] > 0 for cid in table), "échantillon vide : la table ne place aucune cellule"
    return sum(morts.values()) / sum(depart.values()), max(morts[cid] / depart[cid] for cid in table)


def _verifier_que_la_reserve_courte_tue_plus(soudure, courte):
    assert all(a > b for a, b in zip(courte, soudure)), f"cinq jours {courte}, soudure {soudure}"


def test_la_reserve_de_cinq_jours_tue_de_faim_plus_que_la_soudure(monkeypatch):
    # Le même monde que la preuve, au 90e jour : la soudure livrée, puis cinq jours de ration
    # comme avant elle. Les morts de faim ne font que s'accumuler.
    with monkeypatch.context() as livre:
        soudure = _faim_de_la_table(*_jouer_sans_joueur(livre, 90)[1:4])
    with monkeypatch.context() as avant:
        avant.setattr(constantes, "JOUR_DE_LA_MOISSON", 5)
        assert constantes.jours_de_soudure(0) == 5
        courte = _faim_de_la_table(*_jouer_sans_joueur(avant, 90)[1:4])
    print(f"au 90e jour, part de la table morte de faim et pire cellule : soudure {soudure}, cinq jours {courte}")
    with pytest.raises(AssertionError):
        _verifier_que_la_reserve_courte_tue_plus(courte, soudure)
    with pytest.raises(AssertionError):
        _verifier_que_la_reserve_courte_tue_plus(soudure, soudure)
    _verifier_que_la_reserve_courte_tue_plus(soudure, courte)
