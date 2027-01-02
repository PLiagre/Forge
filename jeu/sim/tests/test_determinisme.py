"""
Même graine, même monde.

Ce que ce fichier protège :
  - le rng est réellement consommé à chaque tick ;
  - deux exécutions à graine identique donnent le même condensé, deux
    graines différentes donnent des mondes différents ;
  - la dérivation de province départage les égalités de façon stable et
    ne mute aucune entrée.
"""


import hashlib
import json
import marshal
import pickle
import pytest
import random
import time
from sim import engine
from sim.raisons import charger_table_de_1400
from sim.world import World
N_TICKS_DETERMINISME = 200
def _run_n_ticks_digest(world_seed: int, rng_seed: int) -> str:
    """Lance N_TICKS_DETERMINISME ticks et retourne le condensé SHA256 de l'état final."""
    world = World.charger(rng_seed=world_seed)
    rng = random.Random(rng_seed)
    for _ in range(N_TICKS_DETERMINISME):
        engine.tick(world, rng)
    state = world.to_dict()
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
import copy
import dataclasses
import pathlib
from sim.aggregation import (
    CentreAdministratif,
    charger_centres,
    charger_latitude_moyenne,
    charger_positions,
    derive_appartenance,
    positions_du_monde,
)
RNG_SEED = 42
_RACINE_DEPOT = pathlib.Path(__file__).parent.parent.parent
_CHEMIN_CENTRES = (
    _RACINE_DEPOT / "data" / "province-centres-1400.json"
)
_CHEMIN_CELLULES = _RACINE_DEPOT / "data" / "world-1400.json"
_IDENTIFIANT_PETIT = 3
_IDENTIFIANT_GRAND = 7
_CELLULE_FABRIQUEE = 900001


# --- test_rng.py ---
def test_rng_etat_change_apres_tick():
    """
    Le rng est consommé à chaque tick.
    rng.getstate() avant ≠ rng.getstate() après 10 ticks.
    Compteur : rng_etat_change_apres_tick (True si état différent).
    """
    world = World.charger(rng_seed=42)
    rng = random.Random(42)

    etat_avant = rng.getstate()

    for _ in range(10):
        engine.tick(world, rng)

    etat_apres = rng.getstate()

    rng_etat_change_apres_tick = etat_avant != etat_apres
    print(f"etat_avant == etat_apres : {etat_avant == etat_apres}")
    print(f"rng_etat_change_apres_tick = {rng_etat_change_apres_tick}")

    assert rng_etat_change_apres_tick, (
        "Le rng n'a pas été consommé : son état est identique avant et après 10 ticks."
    )


# --- test_rng.py ---
def test_ticks_deterministes_meme_graine():
    """
    Déterminisme à graine fixe.
    Deux runs de 200 ticks, world_seed=42 et rng_seed=42, donnent
    le même condensé SHA256. Condensés cités par nom (règle 12).
    Compteur : ticks_deterministes_meme_graine (True si condensés égaux).
    """
    hash_run_A = _run_n_ticks_digest(world_seed=42, rng_seed=42)
    hash_run_B = _run_n_ticks_digest(world_seed=42, rng_seed=42)

    print(f"hash_run_A = {hash_run_A}")
    print(f"hash_run_B = {hash_run_B}")
    print(f"égaux : {hash_run_A == hash_run_B}")

    ticks_deterministes_meme_graine = hash_run_A == hash_run_B
    print(f"ticks_deterministes_meme_graine = {ticks_deterministes_meme_graine}")

    assert ticks_deterministes_meme_graine, (
        "Les deux runs avec la même graine ont produit des condensés différents."
    )


# --- test_rng.py ---
def test_ticks_differents_graines_rng_differentes():
    """
    Sensibilité à la graine rng.
    Deux runs de 200 ticks, world_seed=42, mais rng_seed=42 vs rng_seed=999 :
    les condensés doivent être différents (l'écart vient du tick, pas de
    l'amorçage seul).
    Compteur : ticks_differents_graines_rng_differentes (True si condensés différents).
    """
    hash_graine_42 = _run_n_ticks_digest(world_seed=42, rng_seed=42)
    hash_graine_999 = _run_n_ticks_digest(world_seed=42, rng_seed=999)

    print(f"hash_graine_42  = {hash_graine_42}")
    print(f"hash_graine_999 = {hash_graine_999}")
    print(f"différents : {hash_graine_42 != hash_graine_999}")

    ticks_differents_graines_rng_differentes = hash_graine_42 != hash_graine_999
    print(
        f"ticks_differents_graines_rng_differentes = "
        f"{ticks_differents_graines_rng_differentes}"
    )

    assert ticks_differents_graines_rng_differentes, (
        "Les deux runs avec des graines rng différentes ont produit le même condensé. "
        "Le rng n'influence pas le chemin du tick."
    )


# --- test_seeding.py ---
def test_seeding_determinisme():
    """
    Deux runs avec la même graine rng_seed = 42 donnent
    des populations identiques sur toutes les cellules.
    """
    w1 = World.charger(rng_seed=42)
    w2 = World.charger(rng_seed=42)

    assert set(w1.cells.keys()) == set(w2.cells.keys())

    mismatches = [
        cid
        for cid in w1.cells
        if w1.cells[cid].population != w2.cells[cid].population
        or w1.cells[cid].food_stock_kg != w2.cells[cid].food_stock_kg
    ]

    amorçage_deterministe_valide = 0 if mismatches else 1
    print(f"amorçage_deterministe_valide = {amorçage_deterministe_valide}")
    print(f"cellules divergentes = {len(mismatches)}")

    assert amorçage_deterministe_valide == 1, (
        f"Amorçage non déterministe : {len(mismatches)} cellule(s) divergentes."
    )


# --- test_determinisme_departage_purete.py ---
def test_determinisme_agregation_deux_passes():
    """
    Trois appels, une seule appartenance : deux fois les mêmes entrées,
    puis les centres dans l'ordre inverse.

    Compteur : determinisme_agregation_deux_passes.
    """
    monde = World.charger(rng_seed=RNG_SEED)
    positions = positions_du_monde(monde, charger_positions())
    centres = charger_centres()
    latitude_moyenne = charger_latitude_moyenne()

    premiere = derive_appartenance(positions, centres, latitude_moyenne)
    deuxieme = derive_appartenance(positions, centres, latitude_moyenne)
    inverse = derive_appartenance(positions, list(reversed(centres)), latitude_moyenne)

    identiques = sum(
        1
        for cell_id in premiere
        if premiere[cell_id] == deuxieme[cell_id] == inverse[cell_id]
    )
    total = len(positions)
    determinisme_agregation_deux_passes = int(identiques == total and total > 0)

    print(f"cellules comparees = {total}")
    print(f"cellules identiques sur les trois appels = {identiques} / {total}")
    print(f"determinisme_agregation_deux_passes = {determinisme_agregation_deux_passes} / 1")

    assert determinisme_agregation_deux_passes == 1
    assert premiere == deuxieme == inverse


# --- test_determinisme_departage_purete.py ---
def test_departage_egalite_plus_petit_id():
    """
    Deux centres exactement équidistants d'une cellule fabriquée : la
    cellule relève du plus petit `id`, dans les deux ordres de parcours.

    Un simple « premier arrivé, premier servi » passerait dans un ordre et
    échouerait dans l'autre : c'est précisément ce que ce test mesure.

    Compteur : departage_egalite_plus_petit_id.
    """
    latitude_moyenne = charger_latitude_moyenne()

    # La cellule est à l'origine du repère ; les deux centres sont à la même
    # latitude, de part et d'autre en longitude.
    positions = {_CELLULE_FABRIQUEE: (0.0, 0.0)}
    petit = CentreAdministratif(id=_IDENTIFIANT_PETIT, name="Petit", lon=1.0, lat=0.0)
    grand = CentreAdministratif(id=_IDENTIFIANT_GRAND, name="Grand", lon=-1.0, lat=0.0)

    ordres = [[petit, grand], [grand, petit]]
    gagnants = []
    for ordre in ordres:
        appartenance = derive_appartenance(positions, ordre, latitude_moyenne)
        gagnants.append(appartenance[_CELLULE_FABRIQUEE])

    departage_egalite_plus_petit_id = int(
        all(gagnant == _IDENTIFIANT_PETIT for gagnant in gagnants)
    )

    print(f"ordres essayes = {len(ordres)}")
    print(f"gagnants = {gagnants}")
    print(f"departage_egalite_plus_petit_id = {departage_egalite_plus_petit_id} / 1 "
          f"({len(ordres)} ordres x 1 cas synthetique)")

    assert departage_egalite_plus_petit_id == 1, (
        "Le departage depend de l'ordre de parcours : il est accidentel, pas stable."
    )


# --- test_determinisme_departage_purete.py ---
def test_departage_egalite_est_bien_une_egalite_exacte():
    """
    Le cas synthétique est bien une égalité exacte de distance, pas
    une quasi-égalité que le hasard des flottants trancherait. Sans cela, le
    test précédent ne mesurerait pas le départage.
    """
    from sim.aggregation import facteur_de_projection, projeter

    facteur = facteur_de_projection(charger_latitude_moyenne())
    abscisse, ordonnee = projeter(0.0, 0.0, facteur)

    carres = []
    for longitude in (1.0, -1.0):
        centre_x, centre_y = projeter(0.0, longitude, facteur)
        carres.append((abscisse - centre_x) ** 2 + (ordonnee - centre_y) ** 2)

    print(f"carres de distance = {carres}")
    assert carres[0] == carres[1], "le cas synthetique n'est pas une egalite exacte"


# --- test_determinisme_departage_purete.py ---
def test_purete_agregation_ne_mute_pas_les_entrees():
    """
    `derive_appartenance` ne modifie aucun objet reçu et n'écrit
    aucun fichier. Comparaison avant / après sur des copies profondes, et
    comparaison des octets des deux fichiers lus par le module.
    """
    monde = World.charger(rng_seed=RNG_SEED)
    positions = positions_du_monde(monde, charger_positions())
    centres = charger_centres()
    latitude_moyenne = charger_latitude_moyenne()

    positions_temoin = copy.deepcopy(positions)
    centres_temoin = [dataclasses.astuple(centre) for centre in centres]
    serialisation_avant = json.dumps(monde.to_dict(), sort_keys=True)
    octets_centres_avant = _CHEMIN_CENTRES.read_bytes()
    octets_cellules_avant = _CHEMIN_CELLULES.read_bytes()

    derive_appartenance(positions, centres, latitude_moyenne)

    centres_apres = [dataclasses.astuple(centre) for centre in centres]
    serialisation_apres = json.dumps(monde.to_dict(), sort_keys=True)

    positions_mutees = sum(
        1 for cell_id in positions_temoin if positions[cell_id] != positions_temoin[cell_id]
    )
    centres_mutes = sum(
        1 for avant, apres in zip(centres_temoin, centres_apres) if avant != apres
    )
    fichiers_mutes = int(octets_centres_avant != _CHEMIN_CENTRES.read_bytes()) + int(
        octets_cellules_avant != _CHEMIN_CELLULES.read_bytes()
    )

    print(f"positions_mutees = {positions_mutees} / {len(positions_temoin)}")
    print(f"centres_mutes = {centres_mutes} / {len(centres_temoin)}")
    print(f"fichiers_lus_mutes = {fichiers_mutes} / 2")
    print(f"cellules_mutees_par_agregation = {int(serialisation_avant != serialisation_apres)} / 1")

    assert positions_mutees == 0
    assert centres_mutes == 0
    assert fichiers_mutes == 0
    assert len(positions) == len(positions_temoin)
    assert serialisation_avant == serialisation_apres


def test_bassin_maritime_deterministe_a_graine_fixe():
    """
    `World.to_dict` ne porte pas le bassin. Deux runs à graine identique
    doivent quand même rendre le même panier mer, tick après tick — sinon
    un déterminisme qui ne regarderait que les cellules mentirait.
    """
    def serie(seed: int, n: int = 20) -> list:
        world = World.charger(rng_seed=seed)
        rng = random.Random(seed)
        vus = []
        for i in range(n):
            engine.tick(world, rng, i)
            vus.append(dict(world.stocks_mer))
        return vus

    premiere = serie(0)
    seconde = serie(0)
    assert any(panier for panier in premiere), (
        "échantillon vide : le bassin n'a jamais rien porté en 20 ticks"
    )
    assert premiere == seconde


def test_date_determinisme_meme_course_meme_temps():
    """Deux courses identiques : compteur, date, empreinte et bassin égaux."""
    from sim import constants as _k

    def course():
        monde = World.charger(rng_seed=11)
        rng = random.Random(11)
        n = min(25, _k.CALENDAR_DAYS_PER_YEAR)
        assert n > 0
        for i in range(n):
            engine.tick(monde, rng, i)
        return monde, n

    a, n = course()
    b, _ = course()
    assert a.ticks_ecoules == b.ticks_ecoules == n
    assert a.date_simulation == b.date_simulation
    assert a.to_dict() == b.to_dict()
    assert a.stocks_mer == b.stocks_mer
    empreinte_a = hashlib.sha256(
        json.dumps(a.to_dict(), sort_keys=True).encode()
    ).hexdigest()
    empreinte_b = hashlib.sha256(
        json.dumps(b.to_dict(), sort_keys=True).encode()
    ).hexdigest()
    assert empreinte_a == empreinte_b


def test_date_empreinte_distincte_si_compteur_differe():
    """Seul le compteur change : cellules identiques, empreinte différente."""
    from sim import constants as _k

    monde = World.charger(0)
    rng = random.Random(0)
    n = min(12, _k.CALENDAR_DAYS_PER_YEAR)
    for i in range(n):
        engine.tick(monde, rng, i)
    assert monde.ticks_ecoules > 0
    autre = copy.deepcopy(monde)
    autre.ticks_ecoules += 3
    assert autre.ticks_ecoules != monde.ticks_ecoules
    assert monde.to_dict()["cells"] == autre.to_dict()["cells"]
    assert monde.to_dict() != autre.to_dict()
    empreinte_a = hashlib.sha256(
        json.dumps(monde.to_dict(), sort_keys=True).encode()
    ).hexdigest()
    empreinte_b = hashlib.sha256(
        json.dumps(autre.to_dict(), sort_keys=True).encode()
    ).hexdigest()
    assert empreinte_a != empreinte_b


def test_service_deterministe_octet_pour_octet_et_sensible_a_la_graine():
    """La même course HTTP est identique ; une autre graine change le monde."""
    from sim.tests.test_monde import lancer_service, requete_service

    def course(seed: int) -> tuple[bytes, bytes]:
        with lancer_service(seed) as port:
            requete_service(port, "/tick?n=3", "POST")
            monde = requete_service(port, "/monde")[2]
            cellules = json.loads(monde.decode("utf-8"))["cells"]
            assert cellules, "échantillon vide : le service ne rend aucune cellule"
            cell_id = min(cellule["cell_id"] for cellule in cellules)
            lieu = requete_service(port, f"/lieu?cell={cell_id}")[2]
            return monde, lieu

    premiere = course(0)
    seconde = course(0)
    autre_graine = course(1)
    assert premiere == seconde
    assert premiere[0] != autre_graine[0]


def _comparer_etats_service(
    observe: tuple[bytes, bytes],
    rejoue: tuple[bytes, bytes],
) -> None:
    """Compare les deux vues canoniques d'un même tick."""
    assert observe[0] == rejoue[0]
    assert observe[1] == rejoue[1]


DUREE_LECTURES_HORLOGE_S = 1.5
VITESSE_DETERMINISME_HORLOGE = 20
TICKS_DISTINCTS_MINIMUM = 3


@pytest.mark.chronometre
def test_horloge_publie_des_etats_coherents_et_deterministes():
    """Chaque photographie concurrente égale le même tick rejoué."""
    from sim.tests.test_monde import lancer_service, requete_service

    observes: dict[int, tuple[bytes, bytes]] = {}
    with lancer_service(0, VITESSE_DETERMINISME_HORLOGE) as port:
        monde_initial = requete_service(port, "/monde")[1]
        cellules = monde_initial["cells"]
        assert cellules, "échantillon vide : le service ne rend aucune cellule"
        cell_id = min(cellule["cell_id"] for cellule in cellules)
        limite = time.monotonic() + DUREE_LECTURES_HORLOGE_S
        while time.monotonic() < limite:
            _, monde, octets_monde = requete_service(port, "/monde")
            _, lieu, octets_lieu = requete_service(port, f"/lieu?cell={cell_id}")
            if monde["tick"] == lieu["tick"]:
                observes[monde["tick"]] = (octets_monde, octets_lieu)
        requete_service(port, "/vitesse?jours_par_seconde=0", "POST")

    assert len(observes) >= TICKS_DISTINCTS_MINIMUM, (
        f"horloge vide ou figée : seulement {len(observes)} ticks distincts"
    )
    dernier_tick = max(observes)
    rejoues: dict[int, tuple[bytes, bytes]] = {}
    with lancer_service(0) as port:
        rejoues[0] = (
            requete_service(port, "/monde")[2],
            requete_service(port, f"/lieu?cell={cell_id}")[2],
        )
        for numero_tick in range(1, dernier_tick + 2):
            requete_service(port, "/tick?n=1", "POST")
            monde = requete_service(port, "/monde")[2]
            lieu = requete_service(port, f"/lieu?cell={cell_id}")[2]
            rejoues[numero_tick] = (monde, lieu)

    for numero_tick, etat in observes.items():
        _comparer_etats_service(etat, rejoues[numero_tick])

    tick_temoin = min(observes)
    with pytest.raises(AssertionError):
        _comparer_etats_service(observes[tick_temoin], rejoues[tick_temoin + 1])


def test_plan_deterministe_independant_de_la_graine_et_du_tick():
    from sim.tests.test_lieux import _construire_plan, _donnees_plan

    a, b = World.charger(0), World.charger(0)
    assert a.plans and b.plans
    def octets_plans(monde):
        return json.dumps(monde.to_dict()["plans"], sort_keys=True).encode()

    assert octets_plans(a) == octets_plans(b) == octets_plans(World.charger(1))
    b.plans[min(b.cells)] = _construire_plan(_donnees_plan())
    avant = octets_plans(b)
    alea_a, alea_b = random.Random(0), random.Random(0)
    for numero in range(30):
        engine.tick(a, alea_a, numero)
        engine.tick(b, alea_b, numero)
        assert a.to_dict()["cells"] == b.to_dict()["cells"]
        assert a.ticks_ecoules == b.ticks_ecoules == numero + 1
        assert alea_a.getstate() == alea_b.getstate()
        assert octets_plans(b) == avant
    copie = copy.deepcopy(b)
    copie.cells[min(copie.cells)].food_stock_kg += 1
    with pytest.raises(AssertionError):
        assert copie.to_dict()["cells"] == b.to_dict()["cells"]


def test_plan_absent_de_l_arbre_du_moteur():
    import ast

    def lectures(source):
        return [noeud for noeud in ast.walk(ast.parse(source))
                if isinstance(noeud, ast.Attribute) and noeud.attr == "plans"]

    assert not lectures(pathlib.Path(engine.__file__).read_text(encoding="utf-8"))
    assert len(lectures("world.plans")) == 1


def _couches_changees(etat, temoin):
    """Les clés qui ne sont pas les mêmes des deux côtés, une clé absente d'un côté comprise."""
    absente = object()
    return {cle for cle in etat.keys() | temoin.keys() if etat.get(cle, absente) != temoin.get(cle, absente)}


def test_depart_deterministe_sans_effet_sur_les_cellules(monkeypatch):
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    from sim.intentions import deposer_intention
    from sim.seigneuries import charger_seigneuries

    table = charger_seigneuries()
    ids = {s.nom: s.id for s in table}
    mondes = [World.charger(0) for _ in range(4)]
    aleas = [random.Random(0) for _ in mondes]
    for monde, nom in zip(mondes, ("Duché de Bar", "Duché de Bar", "Despotat de Morée")):
        deposer_intention(monde, {"type": "choisir_depart", "seigneurie": ids[nom]})
    for numero in range(10):
        for monde, alea in zip(mondes, aleas):
            engine.tick(monde, alea, numero)
    etats = [monde.to_dict() for monde in mondes]
    empreintes = [hashlib.sha256(json.dumps(etat, sort_keys=True).encode()).hexdigest() for etat in etats]
    # Les comparaisons doivent détecter un autre choix et un habitant de plus.
    with pytest.raises(AssertionError):
        assert empreintes[0] == empreintes[2]
    copie = copy.deepcopy(etats[0])
    assert copie["cells"] and copie["plans"]
    copie["cells"][min(copie["cells"])]["population"] += 1
    with pytest.raises(AssertionError):
        assert copie["cells"] == etats[0]["cells"]
    assert etats[0] == etats[1] and empreintes[0] == empreintes[1]
    assert all(alea.getstate() == aleas[0].getstate() for alea in aleas)
    # Un départ choisi ajoute au document la maison du joueur, et rien d'autre : toutes les couches se comparent.
    temoin = etats[-1]
    assert temoin["maisons"] and temoin["cells"] and temoin["plans"] and "maison_du_joueur" not in temoin
    for etat in etats[:-1]:
        assert _couches_changees(etat, temoin) == {"maison_du_joueur"}
    for couche in temoin:
        assert _couches_changees({**etats[0], couche: None}, temoin) == {"maison_du_joueur", couche}
    print(f"mondes_comparés={len(mondes)}, cellules_vues={len(copie['cells'])}, ticks_joués=10, contre_épreuves_rouges=2")


def test_gestes_routes_deterministes_seule_la_cellule_du_chantier(monkeypatch):
    # Ni part ni droits : le seul grenier rempli est celui que le test remplit, compté au kilo.
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    _sans_droits(monkeypatch)
    from sim import constants as k
    from sim.intentions import recevoir_intention
    from sim.tests.test_intentions import _route_reference, _financer, _temoin_salaire

    mondes = [World.charger(0) for _ in range(4)]
    aleas = [random.Random(0) for _ in mondes]
    route = _route_reference(mondes[0])
    for monde in mondes: _financer(monde, route['cell'])
    _temoin_salaire(monkeypatch, mondes[2], route['cell'], [k.TAILLE_FOYER] * 3 + [2 * k.TAILLE_FOYER] * 7)
    for numero in range(10):
        for rang, (monde, alea) in enumerate(zip(mondes, aleas)):
            if numero in (0, 3) and rang != 2:
                geste = copy.deepcopy(route)
                if rang == 3:
                    geste["points"][0][0] += 1
                recevoir_intention(monde, geste)
            engine.tick(monde, alea, numero)
    etats = [monde.to_dict() for monde in mondes]
    empreintes = [hashlib.sha256(json.dumps(etat, sort_keys=True).encode()).hexdigest()
                  for etat in etats]
    with pytest.raises(AssertionError):
        assert empreintes[0] == empreintes[3]
    copie = copy.deepcopy(etats[0])
    assert copie["cells"] and copie["plans"]
    copie["cells"][min(copie["cells"])]["population"] += 1
    with pytest.raises(AssertionError):
        assert copie["cells"] == etats[0]["cells"]
    assert etats[0] == etats[1] and empreintes[0] == empreintes[1]
    def comparer_cellules(etat):
        cellules, temoin = etat["cells"], etats[2]["cells"]
        cid = str(route["cell"])
        assert cellules and cellules.keys() == temoin.keys()
        assert all(cellules[cle] == temoin[cle] for cle in cellules if cle != cid)
        assert {cle: v for cle, v in cellules[cid].items() if cle != "foyers"} == {
            cle: v for cle, v in temoin[cid].items() if cle != "foyers"}
        metiers, reference = cellules[cid]["foyers"], temoin[cid]["foyers"]
        assert sum(m["personnes"] for m in metiers.values()) == sum(m["personnes"] for m in reference.values())
        assert sum(metiers.get(nom, {}).get("personnes", 0) for nom in (k.METIER_PAYSANS, k.METIER_OUVRIERS)) == reference[k.METIER_PAYSANS]["personnes"]

    for etat in etats:
        comparer_cellules(etat)
    autre = next(cle for cle in copie["cells"]
                 if cle != str(route["cell"]) and copie["cells"][cle]["foyers"])
    copie = copy.deepcopy(etats[0])
    copie["cells"][autre]["foyers"] = {}
    with pytest.raises(AssertionError):
        comparer_cellules(copie)
    for etat in (etats[0], etats[1], etats[3]):
        assert [rue["travail_fourni"] for rue in etat["plans"][str(route["cell"])]["rues"]] == [10 * k.TAILLE_FOYER, 7 * k.TAILLE_FOYER]
    assert all(alea.getstate() == aleas[0].getstate() for alea in aleas)
    # Un chantier de route change sa cellule et son plan : toutes les autres couches, et les autres plans, sont ceux du témoin.
    for etat in (etats[0], etats[1], etats[3]):
        assert _couches_changees(etat, etats[2]) == {"cells", "plans"}
        assert _couches_changees(etat["plans"], etats[2]["plans"]) == {str(route["cell"])}
    for couche in etats[2]:
        assert _couches_changees({**etats[0], couche: None}, etats[2]) == {"cells", "plans", couche}
    stock, pertes = 1_000_000, 0
    for jours in [k.TAILLE_FOYER] * 3 + [2 * k.TAILLE_FOYER] * 7:
        perte = stock * (k.PERTE_GRENIER_PAR_AN * k.TICK_DURATION_DAYS / k.CALENDAR_DAYS_PER_YEAR)
        pertes += perte; stock -= perte; stock -= jours * k.SALAIRE_JOURNEE_KG
    payeur = next(l.maitre for l in mondes[2].cells[route['cell']].lieux if l.rang == 0)
    for etat in etats:
        assert etat['greniers'] == {payeur: {'nourriture': stock}} and etat['pertes_kg'] == pertes
    assert etats[2]["maisons"]
    assert all(plan == {"rues": [], "parcelles": [], "batiments": []}
               for plan in etats[2]["plans"].values())
    assert len(etats[0]["plans"][str(route["cell"])]["rues"]) == 2
    print(f"mondes_comparés={len(mondes)}, cellules_vues={len(copie['cells'])}, ticks_joués=10, contre_épreuves_rouges=2")


# Copies intégrales des anciens chemins : la référence les joue réellement. Ce que les modificateurs du monde font au commerce
# n'est pas un chemin ancien ou neuf : elle le lit comme le moteur (`_capacite_modifiee`), car une requête sans réponse baisse le
# Renom d'un prince, et le Renom porte son commerce.
_REFERENCE_TICK_331 = {
    "engine": '''
def _matieres_premieres_du_panier(cell: Cell) -> list[str]:
    """Noms des matières premières présentes dans le panier, ordre stable ; le minerai à monnayer attend la frappe."""
    panier = cellule_vers_dict(cell).get("stocks") or {}
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    objet = _constantes.MARCHANDISE_OBJET
    return sorted(m for m in panier if m not in (nourriture, objet, *_constantes.MARCHANDISES_MONNAYEES))

def _arete_adjacence(world, a_id: int, b_id: int) -> dict | None:
    """Entrée d'adjacence appariée aux deux cell_id, sans recalcul."""
    for edge in world.adjacency:
        ea = edge["a"]
        eb = edge["b"]
        if (ea == a_id and eb == b_id) or (ea == b_id and eb == a_id):
            return edge
    return None

def _capacite_base_arete_kg(world, a_id: int, b_id: int) -> float:
    """
    Capacité dérivée de shared_length_m sur l'arête, ou repli plat.

    Longueur absente : repli TRADE_CAPACITY_KG_PER_EDGE_PER_TICK.
    Longueur non numérique : erreur nommant les deux cell_id.
    Longueur nulle : zéro réel (frontière ponctuelle).
    """
    edge = _arete_adjacence(world, a_id, b_id)
    if edge is None or "shared_length_m" not in edge:
        return _constantes.TRADE_CAPACITY_KG_PER_EDGE_PER_TICK
    raw = edge["shared_length_m"]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise LongueurFrontiereInvalideError(
            f"cell_id={a_id} cell_id={b_id} shared_length_m={raw!r}"
        )
    longueur_m = float(raw)
    if math.isnan(longueur_m):
        raise LongueurFrontiereInvalideError(
            f"cell_id={a_id} cell_id={b_id} shared_length_m={raw!r}"
        )
    if longueur_m == 0.0:
        return 0.0
    return (
        _constantes.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK
        * (longueur_m / _constantes.metres_par_km())
    )

def _capacite_transport_arete_kg(world, a_id: int, b_id: int) -> float:
    """
    Capacité de transport d'une arête terrestre entre deux cellules du monde.

    Base dérivée de shared_length_m sur l'adjacence, puis goulot de relief
    si une carte est chargée.
    """
    base = _capacite_base_arete_kg(world, a_id, b_id)
    if base == 0.0:
        return 0.0
    carte = getattr(world, "carte", None)
    if not carte:
        return _capacite_modifiee(world, a_id, b_id, base)
    try:
        fa = _facteur_transport_pour_cellule(a_id, carte)
        fb = _facteur_transport_pour_cellule(b_id, carte)
    except ReliefInvalideError as e:
        raise ReliefInvalideError(
            f"arête ({a_id},{b_id}) : {e}"
        ) from e
    facteur = min(fa, fb)
    return _capacite_modifiee(world, a_id, b_id, base * facteur)

def _initialiser_capacite_aretes(world) -> dict[tuple[int, int], float]:
    """Capacité restante par arête au début du maillon commerce."""
    capacite: dict[tuple[int, int], float] = {}
    for edge in world.adjacency:
        a_id = edge["a"]
        b_id = edge["b"]
        if a_id not in world.cells or b_id not in world.cells:
            continue
        cle = _cle_arête(a_id, b_id)
        capacite[cle] = _capacite_transport_arete_kg(world, a_id, b_id)
    return capacite

def _marchandises_du_monde(world) -> list[str]:
    """Marchandises jouées : clés de panier présentes, plus la ration alimentaire."""
    noms: set[str] = set()
    if hasattr(world, "to_dict"):
        cellules = world.to_dict()["cells"].values()
        for entree in cellules:
            panier = entree.get("stocks") or {}
            noms.update(panier)
    else:
        for cell in world.cells.values():
            panier = cellule_vers_dict(cell).get("stocks") or {}
            noms.update(panier)
    noms.add(_constantes.MARCHANDISE_NOURRITURE)
    return sorted(noms)
''',
    "lieux": '''
def repartir_sur_les_lieux(cellule) -> None:
    """Suit l'état de la cellule, sans intervenir dans ses calculs."""
    if not cellule.lieux:
        return
    lieux = sorted(cellule.lieux, key=lambda lieu: lieu.rang)

    def parts_pour(total, contenus):
        if sum(contenus) == total:
            return contenus
        poids = contenus
        if all(contenu == 0 for contenu in contenus):
            poids = [lieu.surface_km2 for lieu in lieux_de_cellule(cellule.cell_id, cellule.area_km2)]
        return partager(total, poids)

    populations = parts_pour(cellule.population, [lieu.population for lieu in lieux])
    contenus = [copier_panier(lieu) for lieu in lieux]
    paniers = {nom: parts_pour(total, [panier.get(nom, 0) for panier in contenus])
               for nom, total in copier_panier(cellule).items()}
    for rang, lieu in enumerate(lieux):
        lieu.population = populations[rang]
        remplacer_panier(lieu, {nom: parts[rang] for nom, parts in paniers.items()})
''',
}


def _empreinte_tick_331(monde, rng, retour):
    octets = json.dumps([monde.to_dict(), monde.stocks_mer, retour], sort_keys=True).encode()
    return hashlib.sha256(octets).hexdigest(), hashlib.sha256(
        repr(rng.getstate()).encode()).hexdigest()


def _comparer_empreintes_tick_331(neuves, references):
    assert len(neuves) == len(references) == 366
    for numero, (neuve, reference) in enumerate(zip(neuves, references)):
        assert neuve == reference, f"empreinte différente au tick {numero - 1}"


def test_tick_bit_pres_sur_une_annee(monkeypatch):
    import math
    import sim.lieux as lieux
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    compteurs = {}
    serialisations = {"monde": 0, "cellule": 0}

    def compter(fonction, compte, nom):
        def enveloppe(*args, **kwargs):
            compte[nom] += 1
            return fonction(*args, **kwargs)
        return enveloppe

    def course(reference):
        with monkeypatch.context() as ctx:
            if reference:
                for nom_module, source in _REFERENCE_TICK_331.items():
                    module = {"engine": engine, "lieux": lieux}[nom_module]
                    anciennes = {}
                    exec(source, module.__dict__, anciennes)
                    for nom, fonction in anciennes.items():
                        compteurs[nom] = 0
                        ctx.setattr(module, nom, compter(fonction, compteurs, nom))
            ctx.setattr(World, "to_dict", compter(World.to_dict, serialisations, "monde"))
            ctx.setattr(engine, "cellule_vers_dict", compter(
                engine.cellule_vers_dict, serialisations, "cellule"))
            debut = time.perf_counter()
            monde, rng = World.charger(0), random.Random(0)
            empreintes = [_empreinte_tick_331(monde, rng, None)]
            appels = {"monde": 0, "cellule": 0}
            retour = None
            for numero in range(365):
                serialisations.update(monde=0, cellule=0)
                retour = engine.tick(monde, rng, numero_tick=numero)
                for nom, nombre in serialisations.items():
                    appels[nom] += nombre
                    if not reference:
                        assert nombre == 0, f"sérialisation {nom} pendant le tick {numero}"
                empreintes.append(_empreinte_tick_331(monde, rng, retour))
            duree = time.perf_counter() - debut
            print(f"reference={reference} premiere={empreintes[0]} "
                  f"derniere={empreintes[-1]} duree={duree:.2f} s appels={appels}")
            return empreintes, monde, rng, retour, appels

    neuves, monde, rng, retour, appels_neufs = course(False)
    references, _, _, _, appels_reference = course(True)
    _comparer_empreintes_tick_331(neuves, references)
    assert compteurs and all(nombre > 0 for nombre in compteurs.values()), compteurs
    assert all(nombre == 0 for nombre in appels_neufs.values())
    assert all(nombre >= 365 for nombre in appels_reference.values())
    cellule = next(c for c in monde.cells.values() if len(c.lieux) > 1)
    lieu = next(lieu for lieu in cellule.lieux if lieu.rang == 1)
    stock = lire_stock_marchandise(lieu, "nourriture")
    assert stock >= 0
    ecrire_stock_marchandise(lieu, "nourriture", math.nextafter(stock, math.inf))
    alterees = [*neuves[:-1], _empreinte_tick_331(monde, rng, retour)]
    assert alterees[-1] != neuves[-1]
    with pytest.raises(AssertionError, match="tick 364"):
        _comparer_empreintes_tick_331(alterees, references)


def _sans_droits(monkeypatch):
    """Les droits de ville à zéro, comme la part : plus rien n'entre au grenier des maîtres."""
    from sim import metiers
    regles = metiers.charger_regles()
    assert regles.droits and all(part > 0 for part in regles.droits.values())
    monkeypatch.setattr(regles, "droits", dict.fromkeys(regles.droits, 0.0))


# Ce que des maisons sont seules à porter, hors du registre, des personnes et des guerres : leurs alliances, leurs trésors,
# leurs ordres, leurs vassaux, ce que leurs gens leur demandent, leurs titres et le pape qu'elles suivent. Toute autre couche
# du document se compare : une couche qui suivrait les maisons sans être nommée ici ferait diverger les deux mondes.
_COUCHES_DES_MAISONS = ("alliances", "eglise", "empire", "monnaie", "ordres", "requetes", "vassalite")


def _point_registre_bit_pres(monde, alea, retour):
    from sim import ordres, papes
    document = _sans_personnes_ni_guerres(monde)
    document.pop("maisons")
    for couche in _COUCHES_DES_MAISONS:
        document.pop(couche, None)
    # Les péages que lèvent les maîtres décident du chemin et du prix de chaque courant.
    document["negoce"] = {champ: v for champ, v in document["negoce"].items() if champ != "passages"}
    # L'humeur d'un ordre pose ses taux sur les fiefs de sa maison ; un pays qui ne suit aucun pape garde ce que Rome prenait.
    document["modificateurs"] = [m for m in document["modificateurs"]
                                 if m["source"].split(":")[0] not in (ordres.SOURCE, papes.SOURCE)]
    for cellule in document["cells"].values():
        for lieu in cellule["lieux"]:
            lieu.pop("maitre")
    cellules = {cid: {**vars(c), "lieux": [{k: v for k, v in vars(l).items() if k != "maitre"}
                for l in c.lieux]} for cid, c in monde.cells.items()}
    # Les cellules complètes couvrent aussi les flottants que to_dict arrondit.
    octets = json.dumps(document, sort_keys=True).encode()
    complet = pickle.dumps((cellules,
                            monde.stocks_mer, retour, alea.getstate()))
    # Chaque point inclut toute la carte, ses flottants et le graphe, sans arrondi.
    terrain = marshal.dumps((monde.carte, monde.carte_meta, monde.adjacency), 2)
    return hashlib.sha256(octets + complet + terrain).digest()


def _comparer_registre_bit_pres(points, reference):
    assert points and len(points) == len(reference)
    for numero, (point, temoin) in enumerate(zip(points, reference)):
        assert point == temoin, f"divergence au point {numero}"


@pytest.mark.parametrize("graine_monde,graine_tick", ((0, 0), (0, 42), (42, 0), (42, 42)))
def test_registre_bit_pres(monkeypatch, graine_monde, graine_tick):
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    _sans_droits(monkeypatch)
    # Les requêtes restent sans réponse : celle d'un prince pose des taux sur ses terres, et sans registre il n'y en a pas.
    monkeypatch.setattr("sim.requetes.avancer", lambda monde: None)
    import math
    from sim import maitres, noms, world as etat_monde
    from sim.model import lire_stock_marchandise, ecrire_stock_marchandise
    from sim.tests.test_maisons import _octets_registre
    from sim.registre_maisons import charger_registre_maisons
    carte = World.lire_carte()
    normal = World.charger(graine_monde, copy.deepcopy(carte))
    bourgs = noms.bourgs_historiques(normal, noms.attribution_livree(normal))
    with monkeypatch.context() as contexte:
        contexte.setattr(etat_monde, "charger_registre_maisons", lambda carte: ())
        contexte.setattr(etat_monde, 'construire_personnages', lambda monde, places, sources: ((), {}))
        contexte.setattr("sim.famille.installer", lambda monde: None)
        contexte.setattr(maitres, "attribuer_maitres", lambda monde: ({}, ()))
        # Une terre dont le bourg est le siège d'une maison n'a pas d'autre nom : le témoin prend ceux du monde livré.
        contexte.setattr(noms, "bourgs_historiques", lambda monde, attribution, chefs=None: bourgs)
        # Sans registre, aucune maison ne mène les guerres de 1400.
        contexte.setattr("sim.raisons.poser_la_table_de_1400", lambda monde: None)
        temoin = World.charger(graine_monde, copy.deepcopy(carte))
    assert normal is not temoin and normal.maisons and temoin.maisons == ()
    assert normal.cells and normal.carte
    assert all(l.maitre is None for c in temoin.cells.values() for l in c.lieux)
    aleas = [random.Random(graine_tick) for _ in range(2)]
    registre = _octets_registre(normal.to_dict()["maisons"])
    historiques = charger_registre_maisons(normal.carte)
    assert tuple(m for m in normal.maisons if m.sorte != "plausible") == historiques
    # L'historique exact et les points projetés prouvent les seuls nouveaux champs et fiches.
    initiaux = {(cid, l.rang): l.maitre for cid, c in normal.cells.items() for l in c.lieux}
    assert initiaux and all(initiaux.values())
    def stabilite_maitres():
        assert {(cid, l.rang): l.maitre for cid, c in normal.cells.items() for l in c.lieux} == initiaux
    def stabilite():
        assert _octets_registre(normal.to_dict()["maisons"]) == registre
    points, references = [], []
    retours = [None, None]
    for numero in range(366):
        if numero:
            retours = [engine.tick(m, rng, numero - 1)
                       for m, rng in zip((normal, temoin), aleas)]
        stabilite()
        stabilite_maitres()
        points.append(_point_registre_bit_pres(normal, aleas[0], retours[0]))
        references.append(_point_registre_bit_pres(temoin, aleas[1], retours[1]))
        _comparer_registre_bit_pres(points[-1:], references[-1:])
    assert len(points) == 366 and normal.ticks_ecoules == temoin.ticks_ecoules == 365
    _comparer_registre_bit_pres(points, references)
    initial = normal.maisons
    for sorte in ("grande maison", "plausible"):
        cible = next(m for m in initial if m.sorte == sorte)
        normal.maisons = tuple(dataclasses.replace(m, nom="Altérée") if m == cible else m for m in initial)
        with pytest.raises(AssertionError): stabilite()
    normal.maisons = initial
    lieu = next(iter(normal.cells.values())).lieux[0]
    lieu.maitre = "inconnu"
    with pytest.raises(AssertionError): stabilite_maitres()
    lieu.maitre = initiaux[next(iter(normal.cells)), lieu.rang]
    stock_lieu = next(l for c in normal.cells.values() for l in c.lieux if l.stocks)
    marchandise, poids = next(iter(stock_lieu.stocks.items()))
    stock_lieu.stocks[marchandise] = math.nextafter(poids, math.inf)
    with pytest.raises(AssertionError, match="point 365"): _comparer_registre_bit_pres(
        points[:-1] + [_point_registre_bit_pres(normal, aleas[0], retours[0])], references)
    stock_lieu.stocks[marchandise] = poids
    cellule = next(c for c in normal.cells.values() if lire_stock_marchandise(c, "nourriture") >= 0)
    stock = lire_stock_marchandise(cellule, "nourriture")
    ecrire_stock_marchandise(cellule, "nourriture", math.nextafter(stock, math.inf))
    alteres = points[:-1] + [_point_registre_bit_pres(normal, aleas[0], retours[0])]
    with pytest.raises(AssertionError, match="point 365"):
        _comparer_registre_bit_pres(alteres, references)
    with pytest.raises(AssertionError):
        _comparer_registre_bit_pres([], [])
    print(f"graines={graine_monde}/{graine_tick}, points_comparés={len(points)}, registre_stable=1")


def _point_grenier_bit_pres(monde, alea, retour):
    """Octets complets, cellules, lieux, bassin, retour et générateur, sans retirer de clé."""
    octets = json.dumps(monde.to_dict(), sort_keys=True).encode()
    cellules = pickle.dumps({cid: vars(cellule) for cid, cellule in monde.cells.items()})
    bassin = pickle.dumps(monde.stocks_mer)
    reste = pickle.dumps((retour, alea.getstate()))
    return hashlib.sha256(octets + cellules + bassin + reste).digest()


def _comparer_grenier_bit_pres(points, reference):
    assert points and len(points) == len(reference)
    for numero, (point, temoin) in enumerate(zip(points, reference)):
        assert point == temoin, f"divergence au point {numero}"


def _garder_siege(plein, vide, maison):
    """La faim et la consommation du siège ne lisent pas le grenier."""
    assert plein.cells and vide.cells and plein.cells.keys() == vide.cells.keys()
    cid = maison.cell_id
    assert cid in plein.cells
    for cle in plein.cells:
        a, b = plein.cells[cle], vide.cells[cle]
        assert (a.population, a.hunger_ticks, a.food_deficit_kg, a.food_stock_kg) == (
            b.population, b.hunger_ticks, b.food_deficit_kg, b.food_stock_kg)
        assert [(lieu.rang, lieu.population, dict(lieu.stocks)) for lieu in a.lieux] == [
            (lieu.rang, lieu.population, dict(lieu.stocks)) for lieu in b.lieux]
    siege, temoin = plein.cells[cid], vide.cells[cid]
    assert siege.hunger_ticks == temoin.hunger_ticks
    assert siege.food_stock_kg == temoin.food_stock_kg
    assert siege.food_deficit_kg == temoin.food_deficit_kg


@pytest.mark.parametrize("graine_monde,graine_tick", ((0, 0), (42, 42)))
def test_grenier_bit_pres(monkeypatch, graine_monde, graine_tick):
    """Greniers vides invisibles ; un grenier plein ne nourrit pas le siège."""
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    _sans_droits(monkeypatch)
    import math
    import sim.constants as constantes
    from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

    def course(neutraliser):
        monde = World.charger(graine_monde)
        assert monde.maisons and set(monde.greniers) == {maison.id for maison in monde.maisons}
        assert all(panier == {} for panier in monde.greniers.values()) and monde.pertes_kg == 0.0
        alea = random.Random(graine_tick)
        points, retour = [], None
        with monkeypatch.context() as contexte:
            if neutraliser:
                contexte.setattr(engine, "_appliquer_pertes_greniers", lambda world: None)
            for numero in range(constantes.CALENDAR_DAYS_PER_YEAR + 1):
                if numero:
                    retour = engine.tick(monde, alea, numero - 1)
                points.append(_point_grenier_bit_pres(monde, alea, retour))
        return monde, alea, points, retour

    normal, alea, points, retour = course(False)
    _, _, references, _ = course(True)
    assert normal is not None and len(points) == constantes.CALENDAR_DAYS_PER_YEAR + 1
    _comparer_grenier_bit_pres(points, references)
    cellule = next(c for c in normal.cells.values() if lire_stock_marchandise(c, "nourriture") >= 0)
    stock = lire_stock_marchandise(cellule, "nourriture")
    ecrire_stock_marchandise(cellule, "nourriture", math.nextafter(stock, math.inf))
    alteres = points[:-1] + [_point_grenier_bit_pres(normal, alea, retour)]
    with pytest.raises(AssertionError, match="point 365"):
        _comparer_grenier_bit_pres(alteres, references)
    with pytest.raises(AssertionError):
        _comparer_grenier_bit_pres([], [])

    plein, vide = World.charger(graine_monde), World.charger(graine_monde)
    maison = next(m for m in plein.maisons if m.cell_id in plein.cells)
    plein.greniers[maison.id][constantes.MARCHANDISE_NOURRITURE] = 1_000_000.0
    assert plein.greniers[maison.id][constantes.MARCHANDISE_NOURRITURE] > 0
    aleas = [random.Random(graine_tick) for _ in range(2)]
    for numero in range(2):
        for monde, generateur in zip((plein, vide), aleas):
            engine.tick(monde, generateur, numero)
    _garder_siege(plein, vide, maison)
    plein.cells[maison.cell_id].food_stock_kg += plein.greniers[maison.id][constantes.MARCHANDISE_NOURRITURE]
    plein.greniers[maison.id][constantes.MARCHANDISE_NOURRITURE] = 0.0
    with pytest.raises(AssertionError):
        _garder_siege(plein, vide, maison)
    print(f"graines={graine_monde}/{graine_tick}, points={len(points)}")

def test_maitre_tick(monkeypatch):
    from sim import maitres
    from sim.model import EtatDeLieu
    from sim.tests.test_maisons import _tick_sans_lecture_registre
    monde = World.charger(0)
    assert monde.cells and all(c.lieux for c in monde.cells.values())
    def lire(self):
        raise RuntimeError("maître lu au tick")
    def attribuer(*args): raise RuntimeError("attribution au tick")
    def controler(tick):
        with monkeypatch.context() as garde:
            garde.setattr(EtatDeLieu, "maitre", property(lire))
            garde.setattr(maitres, "attribuer_maitres", attribuer)
            _tick_sans_lecture_registre(garde, monde, tick, monde.ticks_ecoules)
    controler(engine.tick)
    for lecture, message in ((lambda m: next(iter(m.cells.values())).lieux[0].maitre, "maître lu"),
                             (lambda m: m.maisons, "registre consulté"),
                             (lambda m: maitres.attribuer_maitres(m), "attribution au tick")):
        def impur(m, rng, numero):
            lecture(m)
            return engine.tick(m, rng, numero)
        with pytest.raises(RuntimeError, match=message): controler(impur)

def test_noms_purete_et_tick(monkeypatch):
    import sim.noms as noms
    monde = World.charger(0); rng = random.Random(0); listes = noms.charger_noms()
    def lire(lecteur):
        avant = copy.deepcopy((monde.to_dict(), monde.carte, monde.attribution_villes, monde.maisons, listes, rng.getstate())); resultat = lecteur(monde, noms=listes)
        assert (monde.to_dict(), monde.carte, monde.attribution_villes, monde.maisons, listes, rng.getstate()) == avant; return resultat
    attendu = lire(noms.noms_depuis_monde); assert attendu == lire(noms.noms_depuis_monde); autre = World.charger(19); autre.cells = dict(reversed(list(autre.cells.items()))); autre.maisons = tuple(reversed(autre.maisons)); assert noms.noms_depuis_monde(autre) == attendu
    for impur in (lambda m, **k: setattr(m.cells[next(iter(m.cells))], 'population', m.cells[next(iter(m.cells))].population + 1), lambda *a, **k: rng.random()):
        with pytest.raises(AssertionError): lire(impur)
    temoin = copy.deepcopy(monde); rng_temoin = copy.deepcopy(rng)
    with monkeypatch.context() as garde:
        def interdit(*a, **k): raise RuntimeError('noms consultés au tick')
        for nom in ('charger_noms', 'aire_de_cellule', 'noms_depuis_monde'): garde.setattr(noms, nom, interdit)
        for _ in range(3):
            assert engine.tick(monde, rng) == engine.tick(temoin, rng_temoin); assert (monde.to_dict(), monde.stocks_mer, rng.getstate()) == (temoin.to_dict(), temoin.stocks_mer, rng_temoin.getstate())
        with pytest.raises(RuntimeError, match='noms consultés'): (lambda m, r: (noms.noms_depuis_monde(m), engine.tick(m, r)))(monde, rng)
    assert lire(noms.noms_depuis_monde) == attendu; faux = copy.deepcopy(attendu); faux[next(iter(faux))]['lieux'][0]['nom'] = 'Altéré'
    with pytest.raises(AssertionError): assert faux == attendu


# Empreintes du document complet et de l'état physique, sans arrondi. La soudure de 1400
# fixe l'amorçage (le stock de départ porte la ration jusqu'à la moisson) ; l'appel des villes
# affamées change les points 1 et 3 (elles appellent leur manque dès le premier jour), pas le point 0.
# Les frontières de 1400 changent tous les points : le registre des maisons (les pays neufs de l'Ouest,
# puis les princes d'Empire, la Lituanie, la Mazovie et la Hongrie de Sigismond, et leurs chefs), les
# maîtres des lieux des cellules partagées et des capitales neuves, et leurs greniers.
# Celles des Balkans, de l'Orient et du Maghreb changent encore, à chaque point et pour les deux graines, deux
# couches et elles seules : le registre (32 maisons plausibles neuves, 24 retirées, le suzerain de 242 maisons)
# et le maître de 100 lieux de dix cellules partagées. Aucune cellule ne change hors du maître de ses lieux :
# population, stocks, bassin, tirages et retours sont ceux d'avant.
# Les dix pays attestés qui remplacent des terres sans pays changent encore, à chaque point et pour les deux
# graines, ces deux couches et elles seules : le registre (huit grandes maisons et deux institutions neuves,
# 22 maisons plausibles neuves, 43 retirées, le suzerain de 26) et le maître de 119 lieux de onze cellules
# (Bologne, Padoue, Rimini, l'Arborée, Raguse, la Zeta, l'Épire, Vonitsa des Tocco, Céphalonie, Naxos, Tripoli).
# Le siège des Tocco au château de Saint-Georges, capitale de Céphalonie (Agios Georgios, et non plus
# Argostoli), ne change que le document public, par le siège de leur fiche du registre : l'état physique est le même.
# Le mieux-vivre au rythme de l'année ajoute à chaque lieu son report de départ (seule différence au point 0),
# puis ne déplace plus les foyers que l'ancien taux quotidien faisait partir dès le premier jour : au point 1,
# la population de 218 lieux (214 pour la graine 42) et de deux cellules, leurs métiers et 117 (115) reports non
# nuls ; au point 3, avec 655 (653) lieux, ce qui suit les bouches : stocks, dettes, commerce, bassin et retours.
# Les tirages sont inchangés.
# L'Irlande de 1400 (le Pale, les ports royaux, six pays gaéliques et anglo-irlandais, les Seigneuries d'Irlande)
# change, à chaque point et pour les deux graines, le registre (six grandes maisons neuves, 9 maisons plausibles
# neuves, 19 retirées, le suzerain de 5) et le maître de 53 lieux de six cellules d'Irlande ; sans les maîtres,
# les cellules, le bassin, les tirages et les retours sont ceux d'avant.
# Les habitants de 1400 (la part cultivée de chaque région, le rendement net et la ration recalés, la mort
# ordinaire face aux naissances) changent, à chaque point et pour les deux graines, la population et les stocks
# des 596 cellules et de leurs lieux, et leurs métiers ; aux points 1 et 3, avec eux, les reports de mortalité,
# de natalité et de départ de chaque lieu, le bassin et les retours. Le registre, les maîtres et les tirages
# sont ceux d'avant.
# Les métiers de Chambéry changent, à chaque point et pour les deux graines, sa cellule et elle seule : ses gens
# de métier, avec l'état de sa halle et les biens qu'elle emploie (`metiers`, `modificateurs`) ; aux points 1 et 3,
# avec eux, le grain et les reports de ses lieux, le bois que ses scieurs coupent (`cites`), et les droits au
# grenier de son maître, avec ce qui s'y perd. Les autres cellules, le bassin, les tirages et les retours sont égaux.
# La graine du monde se publie quand elle n'est pas nulle : pour la graine 42, à chaque point, le document public a ce
# champ (`graine`) en plus ; l'état physique est le même.
# Les voisins de la Savoie et ses vassaux nommés changent, à chaque point et pour les deux graines, le registre (23
# maisons neuves, 20 retirées) et le maître de 61 lieux ; sans les maîtres, les cellules, le bassin, les tirages et
# les retours sont égaux au bit près.
# Les quartiers de Chambéry (la classe de chacun décide de ses maisons et de ses échoppes) changent, à chaque point et
# pour les deux graines, sa cellule et elle seule : ses gens de métier et l'état de sa halle (`metiers`,
# `modificateurs`) ; aux points 1 et 3, avec eux, le grain et les reports de mortalité de ses lieux, le bois de ses
# scieurs (`cites`), les droits au grenier de son maître et ce qui s'y perd. Les autres cellules, le registre, le
# bassin, les tirages et les retours sont égaux.
# Les villes posées à leur vrai point changent, à chaque point et pour les deux graines, le registre (273 maisons
# plausibles neuves, 277 retirées, le suzerain de 52) et le maître de 1 053 lieux de 104 cellules ; sans les maîtres,
# les cellules, le bassin, les tirages et les retours sont égaux.
# Les alliances de 1400 et l'argent des pays ajoutent au document, à chaque point, six couches (`alliances`, `monnaie`,
# `negoce`, `marche`, `dettes`, `foncier`). La monnaie change aussi, au point 3, les stocks des sept cellules à mine et
# de leurs 148 lieux : leur minerai attend la frappe au lieu de passer à l'atelier. Tout le reste est égal.
# Le prix du grain, qui vient avec le marché, est arrondi dans le document (`_octets_du_document`) : les mêmes empreintes
# valent sous Windows et sous Linux.
# Les titres et les deux papes ajoutent au document, à chaque point et pour les deux graines, deux couches (`empire`,
# `eglise`) et sept taux d'impôt dans `modificateurs`, ceux des pays qui ne suivent aucun pape. L'état physique est le même.
# Le grain partagé entre le bourg et ses champs au mieux-vivre, et les réfugiés de la famine répartis entre les
# lieux d'accueil selon leur nourriture, changent, aux points 1 et 3 et pour les deux graines, le report de départ des
# lieux ; au point 3 de la graine 0, aussi la population de 129 lieux de 63 cellules. Les cellules gardent leurs
# habitants, le point 0, les tirages et les retours sont égaux.
_PART_BASE = {
    (0, 0): ('fef2142345a4a147a25184b39c9c4a2ee895802b0c979750d19809436d48bb78', '7aa6cacca65d292fafa662d8bb7196e8624ed6e429db885ddaf47458829f9ed5'),
    (0, 1): ('ac6b5d0c8d40cf687807ce505dff64060faaf85b129b5b0dbcb5d695446c0578', 'd1f36fc7a7ca5b14e4f73ca4ce0c7c9780f93e2d1a184b860cd95b1fb3694b21'),
    (0, 3): ('949d790e4c831e088f7dc7c701e2c4c34f9b099b123deb7b0db5c41ac855fc82', '8ba84cc009b9c3ca01a3c2e5919b3eed168cbddcae837b583bdfac71b208d7d5'),
    (42, 0): ('f27a626a859e063d2d2b82ecb68a22a629fb8f7c015c40cc4f48fcdd40083447', '8b5005f91dbdc4753b446f7239bd969bb101a22be69cab3a3554c98ef3299cca'),
    (42, 1): ('21b0283e0b0412415cad5dec80a54d832314ceb5e1f1cada4cf77c5f140065b8', '9cced3288399abeedb3016956d66ccce6d05202e91455604138f61b787c62fcb'),
    (42, 3): ('b1b4ce8113fe10031f3d8b978378775e4bc260514de4a0db1eb1730a133c8815', '54352f13bd607f5d065234cc0d755faa5a5f96a753bf10c61a6ddbd7e76f43c4'),
}

def test_part_bit_pres(monkeypatch):
    monkeypatch.setattr("sim.constants.PART_COUTUMIERE", 0)
    import math
    def empreintes(monde, rng, retours):
        assert monde.cells and all(c.lieux for c in monde.cells.values())
        return tuple(hashlib.sha256(b).hexdigest() for b in (
            _octets_du_document(monde),
            pickle.dumps(([dataclasses.asdict(c) for c in monde.cells.values()], monde.stocks_mer, rng.getstate(), retours))))
    mesures = {}
    for seed in (0, 42):
        monde, rng, retours = World.charger(seed), random.Random(seed), []
        for tick in range(4):
            if tick in (0, 1, 3): mesures[seed, tick] = empreintes(monde, rng, retours)
            if tick < 3: retours.append(engine.tick(monde, rng, tick))
    def verifier(observe):
        assert observe == _PART_BASE and observe
    verifier(mesures)
    with pytest.raises(AssertionError): verifier({})
    with pytest.raises(AssertionError): verifier({k: v for k, v in mesures.items() if k != (42, 3)})
    cellule = next(c for c in monde.cells.values() if c.stocks); nom = next(iter(cellule.stocks))
    cellule.stocks[nom] = math.nextafter(cellule.stocks[nom], math.inf)
    with pytest.raises(AssertionError): verifier(mesures | {(42, 3): empreintes(monde, rng, retours)})


# Monde avec prélèvement : JSON public, le prix du grain seul arrondi, et état physique sans aucun arrondi.
# Avec la soudure de 1400 et l'appel des villes affamées : tous les points. Les frontières de 1400
# changent les maîtres des lieux, donc les greniers où va le prélèvement et les convois qui l'y portent ;
# celles de l'Empire, du Nord et de l'Est en changent d'autres, et les suzerains des seigneurs plausibles.
# Celles des Balkans, de l'Orient et du Maghreb changent, à chaque point, le registre (+32 et −24 maisons, 242
# suzerains) et le maître de 100 lieux ; et, avec les maîtres, les greniers (32 neufs, 24 retirés, et aux points
# 3 et 20 le contenu de 10 puis de 16 greniers) et les convois (le total de 9 groupes sur 12 au point 1, de 9
# sur 14 ensuite). Les cellules, le bassin, les tirages et les retours sont inchangés.
# Les dix pays attestés qui remplacent des terres sans pays changent, à chaque point, le registre (+32 et −43
# maisons, 26 suzerains) et le maître de 119 lieux de onze cellules ; et, avec les maîtres, les greniers (32
# neufs, 43 retirés) et les convois qui les remplissent. Les cellules, le bassin, les tirages et les retours
# sont inchangés.
# Le mieux-vivre au rythme de l'année change les mêmes couches que pour `_PART_BASE` aux points 1 et 3 ; au
# point 20, la population de 3 133 lieux (3 128) et de 225 cellules (232), leurs métiers et ce qui en découle,
# jusqu'à deux greniers, aux convois et aux cumuls mangé et perdu. Les tirages sont inchangés.
# L'Irlande de 1400 change, à chaque point, le registre et le maître de 53 lieux comme pour `_PART_BASE`, et avec
# eux les greniers et les convois ; sans les maîtres, les cellules, le bassin, les tirages et les retours sont égaux.
# Les habitants de 1400 changent, à chaque point et pour les deux graines, les couches de `_PART_BASE` ; avec la part
# coutumière, ce que les bouches et les récoltes changent : au point 20, 2 257 greniers sur 2 259, le total de chaque
# groupe de convois, les cumuls mangé et perdu, la faim de 3 cellules et le report de migration de 12. Le registre, les
# maîtres et les tirages sont ceux d'avant.
# Les métiers de Chambéry changent, à chaque point et pour les deux graines, les couches de `_PART_BASE` ; avec la
# part coutumière, ce que ses outils font récolter en plus : sept charges en route, et aux points 3 et 20 le grenier
# de trois de ses seigneurs et le cumul mangé ; au point 20, ses naissances et ses morts, et le report de départ
# d'un lieu voisin ou deux. Les autres cellules, le bassin, les tirages et les retours sont égaux.
# La graine publiée ajoute au document de la graine 42, à chaque point, le champ dit pour `_PART_BASE`.
# Le plan de Chambéry change, au point 20 de la graine 0, sa cellule : une maison y brûle au jour 18, avec le grain de
# ses greniers. Son lot est en ruine, ses foyers sont relogés, son atelier est fermé, et ce que ses gens récoltent,
# mangent et envoient suit. Aucun feu ne prend dans les vingt jours de la graine 42.
# Les voisins de la Savoie et ses vassaux nommés changent, à chaque point, le registre et les maîtres comme pour
# `_PART_BASE`, et avec eux les convois et, aux points 3 et 20, le grenier de quatre maisons d'avant ; le reste est égal.
# Les quartiers de Chambéry changent, à chaque point et pour les deux graines, les couches de `_PART_BASE` ; avec la
# part coutumière, deux groupes de convois, et aux points 3 et 20 le grenier de trois de ses seigneurs et le cumul
# mangé ; au point 20, le report de départ d'un lieu voisin pour la graine 0, et l'état de ses quartiers.
# Les autres cellules, le registre, le bassin, les tirages et les retours sont égaux.
# Les villes posées à leur vrai point changent, à chaque point, le registre et les maîtres comme pour `_PART_BASE`, et
# avec eux tous les groupes de convois, les greniers (273 neufs, 277 retirés, et le contenu de 206 au point 3, de 310 au
# point 20) et les cumuls mangé et perdu. Le bourg posé au point de son chef-lieu change ensuite les distances, et par
# elles les convois (11 groupes sur 13 au point 1, 11 sur 17 au point 3, 11 sur 34 au point 20), le contenu de 379
# greniers au point 3 et de 543 au point 20, et les cumuls. Hors de leurs maîtres, les cellules sont égales, comme le
# bassin, les tirages et les retours.
# Les alliances et l'argent des pays y changent les couches de `_PART_BASE`, et les mines aux points 3 et 20.
# Au point 20, la noblesse de quatre princes leur est fidèle depuis le jour 15 (`ordres`, avec quatre taux de levée sur leurs
# fiefs dans `modificateurs`) ; tout le reste est égal.
# Les titres et les deux papes y changent, à chaque point, les couches de `_PART_BASE`. Au point 20, le titre d'un roi ou d'un
# sultan compte pour ses vassaux : les deux qui refusaient leurs devoirs aux Mamelouks les rendent (`vassalite`), et la
# noblesse est fidèle à six princes de plus (`ordres`, avec leur taux de levée). L'état physique est le même à tous les points.
# Ce partage du grain change les mêmes couches que pour `_PART_BASE` aux points 1 et 3. Au point 20, la population,
# les vivres et les reports des lieux d'environ 200 cellules, le total et les métiers de quelques dizaines d'entre
# elles, et avec eux les greniers, les convois, le marché, la monnaie, le négoce et les retours. Les tirages sont
# ceux d'avant.
_PRELEVEMENT_BASE = {
    (0, 1): ('f87c061f33fac6f1e881b173c01e52c2b8927556b4c6019a75c3b0fb42b602d7', 'ef381bfb288f1f2734edfd2827276fb119f7e9f9c07f77929842a126b69d8883'),
    (0, 3): ('d36bab768a4bb39fcbb35331732ada2c3c4c9788b6bd6435f1e7c084cb1a0efb', '0bf68e699339cf98c012676efd70b2fe7979163f5adf190153bf7df05e9bec6f'),
    (0, 20): ('15f6a5759f794699e2b52df9ea44f9b657ef95542678757baf616449776c581b', '2d09a9ef656125714a7c414f0f7a8bac8cee4930d41decbbc59bc1a352047518'),
    (42, 1): ('143e03e493d54040c84072d47f0dfe00a885823b5db099252f2837efb20600f3', '7486e2f9308ae838c1d3a40b1fbddc216ba203546be8e0a54e687dc9431e3362'),
    (42, 3): ('2dd74d6e3497ffd1d5826ebfcd5cc0eab63563d5c8cb17d421c68d96034de53d', '3019fc1a044bf5242e0387f624b03c6939b0a44c7ef55b5388a5130e56837d17'),
    (42, 20): ('b3ae3ac06f8f82164a4f92da1cfcaaf02a10ababa9b1afc4a555a42ca18684cb', '1f83b7ba1dc11f02fd27d99560a4c54cdc750287f8bbf94ee95e017c0f53be1a'),
}


def _empreintes_prelevement(monde, rng, retours):
    assert monde.cells and all(cell.lieux for cell in monde.cells.values())
    greniers = [(nom, sorted(panier.items())) for nom, panier in sorted(monde.greniers.items())]
    convois = [(arrivee, groupe.facteur, groupe.total, groupe.charges)
               for arrivee, groupe in sorted(monde.convois.items())]
    physique = ([dataclasses.asdict(cell) for cell in monde.cells.values()],
                monde.stocks_mer, rng.getstate(), retours, greniers, convois,
                monde.mange_convois_kg, monde.pertes_kg)
    return tuple(hashlib.sha256(octets).hexdigest() for octets in (_octets_du_document(monde), pickle.dumps(physique)))


def _verifier_prelevement(observe):
    assert observe and observe == _PRELEVEMENT_BASE


def test_prelevement_bit_pres(monkeypatch):
    monkeypatch.setattr("sim.constants.PART_DUE_AU_SUZERAIN", 0)
    import math
    from sim import constants as c
    mesures = {}
    for seed in (0, 42):
        monde, rng, retours = World.charger(seed), random.Random(seed), []
        for numero in range(20):
            retours.append(engine.tick(monde, rng, numero))
            point = numero + 1
            if point in (1, 3, 20):
                mesures[seed, point] = _empreintes_prelevement(monde, rng, retours)
                print(f'point={(seed, point)}, empreintes={mesures[seed, point]}')
                document = monde.to_dict()
                if point == 1:
                    # Les récoltes sont encore en route ; seuls les droits d'une ville dessinée sont au grenier de son maître.
                    remplis = {nom for nom, panier in monde.greniers.items() if panier}
                    assert document['convois'] and monde.metiers
                    assert remplis == {next(l.maitre for l in monde.cells[cid].lieux if l.rang == 0) for cid in monde.metiers}
                    # Les départs n'ont pas encore mangé : un cumul nul reste omis.
                    assert monde.mange_convois_kg == 0 and 'mange_convois_kg' not in document
                if point == 3:
                    assert document['greniers']
                    assert document['mange_convois_kg'] == monde.mange_convois_kg > 0
    _verifier_prelevement(mesures)
    with pytest.raises(AssertionError):
        _verifier_prelevement({})
    with pytest.raises(AssertionError):
        _verifier_prelevement({k: v for k, v in mesures.items() if k != (42, 20)})
    panier = next(p for p in monde.greniers.values() if p.get(c.MARCHANDISE_NOURRITURE, 0) > 0)
    panier[c.MARCHANDISE_NOURRITURE] = math.nextafter(panier[c.MARCHANDISE_NOURRITURE], math.inf)
    with pytest.raises(AssertionError):
        _verifier_prelevement(mesures | {(42, 20): _empreintes_prelevement(monde, rng, retours)})
    communs = mesures.keys() & _PART_BASE.keys()
    assert communs
    for point in sorted(communs):
        assert all(a != b for a, b in zip(_PRELEVEMENT_BASE[point], _PART_BASE[point]))
    print(f'points figés={len(mesures)}, points comparés sans prélèvement={len(communs)}')


# Monde avec dû : capturé une fois, JSON public, le prix du grain seul arrondi, et état physique sans arrondi.
# Avec la soudure de 1400 et l'appel des villes affamées. Les frontières de 1400 changent les maîtres
# et leurs suzerains, donc les dus des vassaux et les greniers des suzerains, à l'Ouest puis dans
# l'Empire, au Nord et à l'Est. Ceux des Balkans, de l'Orient et du Maghreb changent, aux points 3 et 20,
# le contenu de 187 puis de 201 greniers (32 neufs, 24 retirés) et les convois (76 groupes au lieu de 72 au
# point 3, 99 au lieu de 111 au point 20, tous de total différent), avec le registre et le maître de 100 lieux ;
# les cellules, le bassin, les tirages et les retours sont inchangés. Les dix pays attestés qui remplacent des
# terres sans pays changent de même, aux points 3 et 20, le registre (+32 et −43 maisons, 26 suzerains), le
# maître de 119 lieux de onze cellules, les dus de leurs vassaux, les greniers et les convois ; les cellules,
# le bassin, les tirages et les retours sont inchangés.
# Le mieux-vivre au rythme de l'année y change les mêmes couches qu'au monde avec prélèvement, aux mêmes points.
# L'Irlande de 1400 y change, aux points 3 et 20, le registre, le maître de 53 lieux, les dus des vassaux d'Ormond
# et de Desmond, les greniers et les convois ; sans les maîtres, les cellules sont égales.
# Les habitants de 1400 y changent les mêmes couches qu'au monde avec prélèvement, aux mêmes points : au point 20,
# les convois (111 groupes, tous de total différent), 2 257 greniers sur 2 259 et les cellules.
# Les métiers de Chambéry y changent les mêmes couches qu'au monde avec prélèvement, aux mêmes points : les charges
# en route y comptent aussi le dû de ses seigneurs (neuf au point 3, vingt-six au point 20).
# La graine publiée et le plan de Chambéry y changent les mêmes couches qu'au monde avec prélèvement, aux mêmes points.
# Les voisins de la Savoie et ses vassaux nommés y changent, aux points 3 et 20, le registre, le maître de 61 lieux, les
# dus de leurs vassaux, les greniers (huit d'avant au point 20) et les convois ; sans les maîtres, les cellules sont égales.
# Les quartiers de Chambéry y changent les mêmes couches qu'au monde avec prélèvement, aux mêmes points ; les convois y
# comptent aussi le dû de ses seigneurs (quatre groupes au point 3, vingt et un au point 20).
# Les villes posées à leur vrai point y changent les mêmes couches qu'au monde avec prélèvement, et les dus des vassaux :
# tous les groupes de convois, et le contenu de 214 greniers au point 3, de 348 au point 20. Le bourg posé au point de son
# chef-lieu y change ensuite 46 groupes sur 72 et 379 greniers au point 3, 88 sur 111 et 572 greniers au point 20.
# Les alliances, l'argent des pays et l'humeur des ordres y changent les mêmes couches qu'au monde avec prélèvement.
# Les titres et les deux papes aussi, aux mêmes points. Les deux vassaux des Mamelouks qui ne refusent plus leurs devoirs
# envoient leur dû : au point 20, le grenier de chacun, dix groupes de convois et les cumuls mangé et perdu. Les cellules, le
# bassin, les tirages et les retours sont égaux.
# Ce partage du grain change, aux points 3 et 20, les couches dites pour `_PRELEVEMENT_BASE`.
_DU_BASE = {
    (0, 3): ('39ef4b151b0696e94b278febc329ecff573c10362584c73d1fd15cf0bb0b0cba', 'f2e1fdb4810e6d56db1f6b5ef387df1cf1d70be3a3c23d94c7c2ac3bc1805ea4'),
    (0, 20): ('d925af21578206ce39f4fb723e3b7d94ce72cfc98c347012c64d1b624b88f34a', 'ff1d390ea22919897db51ad1b02d970a954b641a8a0919045e6abaa7adea6f72'),
    (42, 3): ('33725116cd41c62fea2b02a4159f17ae784345f3e68008a712ce90bc3c91fcc4', 'fb09fad4191545b87b94446d3a7b506d876f9ccd55128032a2b062a92e2bb294'),
    (42, 20): ('8fae1d2d99e660817c42e582cba43358a6005ef60a16518ea9e2140e466d14cb', '2ba7186bcc736e0c8c87d569bdcd5d210c6f51c6da6905e2fa556b32e943e467'),
}


def test_du_au_suzerain_bit_pres():
    import math
    from sim import constants as c
    mesures = {}
    for seed in (0, 42):
        monde, rng, retours = World.charger(seed), random.Random(seed), []
        for numero in range(20):
            retours.append(engine.tick(monde, rng, numero))
            point = numero + 1
            if point in (1, 3, 20):
                mesures[seed, point] = _empreintes_prelevement(monde, rng, retours)
                print(f'point={(seed, point)}, empreintes avec dû={mesures[seed, point]}')
    reference = {k: v for k, v in _PRELEVEMENT_BASE.items() if k[1] == 1} | _DU_BASE
    def verifier(observe):
        assert observe and observe == reference
    verifier(mesures)
    for point, empreintes in mesures.items():
        if point[1] == 1:
            assert empreintes == _PRELEVEMENT_BASE[point]
        else:
            assert all(a != b for a, b in zip(empreintes, _PRELEVEMENT_BASE[point]))
    with pytest.raises(AssertionError): verifier({})
    with pytest.raises(AssertionError): verifier({k: v for k, v in mesures.items() if k != (42, 20)})
    valois = next(m.suzerain for m in monde.maisons if m.id == 'seigneurie-1')
    panier = monde.greniers[valois]
    assert panier[c.MARCHANDISE_NOURRITURE] > 0
    panier[c.MARCHANDISE_NOURRITURE] = math.nextafter(panier[c.MARCHANDISE_NOURRITURE], math.inf)
    with pytest.raises(AssertionError):
        verifier(mesures | {(42, 20): _empreintes_prelevement(monde, rng, retours)})
    print(f'points figés avec dû={len(_DU_BASE)}, points inchangés={len(reference) - len(_DU_BASE)}')


def _sans_personnes_ni_guerres(monde):
    """Le document du monde sans ses personnes, ni les guerres et les trêves de 1400 que son registre porte :
    sans joueur ni IA, aucun tick ne les change (jugé ici) ; un monde sans registre n'en a pas. La famille,
    état vivant des mêmes personnes, sort avec elles (jugée par test_famille.py)."""
    document = monde.to_dict()
    for cle in ('personnages', 'chefs'):
        document.pop(cle)
    document.pop('famille', None)
    guerres, treves = document.pop('guerres', []), document.pop('treves', [])
    if monde.maisons:
        table = charger_table_de_1400()
        assert [g['raison'] for g in guerres] == [ligne.raison.en_document() for ligne in table.guerres]
        assert [(t['raison'], t['fin']) for t in treves] == [(ligne.raison.en_document(), ligne.fin)
                                                             for ligne in table.treves]
    else:
        assert guerres == treves == []
    return document


def _octets_du_document(monde):
    """Ce document en octets, pour une empreinte. Le prix du grain y est arrondi : il sort d'une puissance, dont Windows et
    Linux ne donnent pas toujours le même dernier bit."""
    document = _sans_personnes_ni_guerres(monde)
    marche = document['marche']
    assert marche['prix']
    document['marche'] = marche | {'prix': {cid: round(florins, 9) for cid, florins in marche['prix'].items()}}
    return json.dumps(document, sort_keys=True).encode()


@pytest.mark.parametrize('graine', (0, 42))
def test_personnes_neutres(monkeypatch, graine):
    from sim import personnages as p, world as w
    monde = World.charger(graine)
    temoin = copy.deepcopy(monde)
    temoin.personnages, temoin.chefs = (), {}
    initial = copy.deepcopy((monde.personnages, monde.chefs))
    aleas = [random.Random(graine), random.Random(graine)]
    original = World.__getattribute__
    def intercepter(self, nom):
        if nom in ('personnages', 'chefs'):
            raise RuntimeError('personnes consultées au tick')
        return original(self, nom)
    def refuser(*a): raise RuntimeError('personnes consultées au tick')
    for numero in range(3):
        with monkeypatch.context() as garde:
            garde.setattr(World, '__getattribute__', intercepter)
            for module, nom in ((p, 'charger_catalogue'), (p, 'construire_personnages'), (w, 'construire_personnages')):
                garde.setattr(module, nom, refuser)
                with pytest.raises(RuntimeError): getattr(module, nom)(monde)
            for nom in ('personnages', 'chefs'):
                with pytest.raises(RuntimeError): getattr(monde, nom)
            retours = [engine.tick(m, rng, numero) for m, rng in zip((monde, temoin), aleas)]
        assert (monde.personnages, monde.chefs, temoin.personnages, temoin.chefs) == (*initial, (), {})
        assert _empreintes_prelevement(monde, aleas[0], retours[0]) == _empreintes_prelevement(temoin, aleas[1], retours[1])
