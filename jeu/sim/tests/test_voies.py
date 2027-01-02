"""Les chemins d'eau (`sim/voies.py`) : toute province habitée se rejoint, les fleuves coulent entre voisines, et une donnée
fausse est refusée."""
import copy
import json

import pytest

from sim import voies as V
from sim.engine import _topologie
from sim.world import World

HABITEE = 1000


@pytest.fixture(scope="module")
def monde():
    return World.charger(0)


@pytest.fixture(scope="module")
def document():
    return json.loads(V._CHEMIN.read_text(encoding="utf-8"))


def _rejointes(monde, lignes) -> set:
    """Les provinces que l'on atteint depuis Chambéry, par la terre et par ces lignes de mer."""
    voisines = {cid: set(v) for cid, v in _topologie(monde)["voisines"].items()}
    for ligne in lignes:
        voisines.setdefault(ligne.de, set()).add(ligne.a)
        voisines.setdefault(ligne.a, set()).add(ligne.de)
    vues, file = {10433}, [10433]
    while file:
        for voisine in voisines.get(file.pop(), ()):
            if voisine not in vues:
                vues.add(voisine)
                file.append(voisine)
    return vues


def test_toute_province_habitee_se_rejoint_et_sans_la_mer_les_iles_sont_coupees(monde):
    lues = V.charger_voies()
    habitees = {cid for cid, cellule in monde.cells.items() if cellule.population >= HABITEE}
    assert len(habitees) > 400
    assert habitees <= _rejointes(monde, lues.mer), "une province habitée n'a aucune route"
    coupees = habitees - _rejointes(monde, ())
    assert sum(monde.cells[cid].population for cid in coupees) > 1_000_000, "sans la mer, rien n'est coupé : ce test ne prouve rien"


def test_les_voies_joignent_des_provinces_du_monde(monde):
    lues, voisines = V.charger_voies(), _topologie(monde)["voisines"]
    assert len(lues.mer) > 500 and len(lues.aval) > 150
    for ligne in lues.mer:
        assert ligne.de in monde.cells and ligne.a in monde.cells, ligne
        # La ligne est mesurée sur son tracé, à une sortie de port près.
        assert V.longueur_m(ligne.points) / 1000 <= ligne.km + 2, ligne
    for amont, aval in lues.aval:
        assert aval in voisines[amont], f"{lues.aval[amont, aval]} : {amont} et {aval} ne se touchent pas"


@pytest.mark.parametrize("amont, aval, fleuve", [
    (10434, 10424, "Rhône"), (10424, 10422, "Rhône"), (10422, 10426, "Rhône"), (10466, 10256, "Pô"), (10322, 10253, "Seine")])
def test_un_fleuve_descend_vers_la_mer(amont, aval, fleuve):
    assert V.charger_voies().aval.get((amont, aval)) == fleuve
    assert (aval, amont) not in V.charger_voies().aval


def test_une_voie_fausse_est_refusee(document):
    def refuse(change, mot):
        faux = copy.deepcopy(document)
        change(faux)
        with pytest.raises(V.VoiesInvalides, match=mot):
            V.lire_voies(faux)

    une, passage = document["mer"][0], document["fleuves"][0]
    refuse(lambda d: d["mer"].append(list(une)), "une seule ligne")
    refuse(lambda d: d["mer"].append([une[1], une[0], *une[2:]]), "dans l'ordre")
    refuse(lambda d: d["mer"][0].__setitem__(2, 0), "kilomètres")
    refuse(lambda d: d["mer"][0].__setitem__(3, [1, 2, 3]), "des points")
    refuse(lambda d: d["fleuves"].append([passage[1], passage[0], passage[2]]), "un seul sens")
    refuse(lambda d: d["fleuves"][0].__setitem__(2, " "), "nom du fleuve")
    refuse(lambda d: d.__setitem__("metres_par_unite", 0), "entier positif")
