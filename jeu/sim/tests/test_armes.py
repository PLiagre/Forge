"""Les armes des pays (MODELE.md, « Les armes des pays, vue dérivée »).

La table nomme chaque pays comme `/terres` le sert ; un pays sans ligne n'a pas d'armes. Un mot que la vue ne saurait pas
dessiner, un pays inconnu, un nom qui n'est pas celui de sa table sont refusés en les nommant.
"""

import copy
import json
import struct
from http import HTTPStatus
from pathlib import Path

import pytest

from sim import service
from sim.armes import A_QUARTIERS, EMAUX, MEUBLES, PARTITIONS, PIECES, PLACES, ArmesInvalides, charger_armes, document_des_armes
from sim.tests.test_noms_de_l_atlas import _service_local
from sim.tests.test_monde import requete_service

_FICHIER = Path(__file__).parents[2] / "data" / "armes-1400.json"
_UNITY = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont"


@pytest.fixture(scope="module")
def table():
    return json.loads(_FICHIER.read_text(encoding="utf-8"))


def test_la_savoie_porte_de_gueules_a_la_croix_d_argent():
    armes = {fiche["pays"]: fiche for fiche in charger_armes()}
    ecu = armes["puissance-20"]["ecu"]
    assert (ecu["partition"], ecu["emaux"]) == ("plein", ["gueules"])
    assert [(p["piece"], p["emaux"], p["nombre"]) for p in ecu["pieces"]] == [("croix", ["argent"], 1)]
    assert armes["puissance-20"]["blason"].lower().startswith("de gueules à la croix d'argent")


def test_chaque_pays_arme_est_un_pays_servi():
    with _service_local() as (_, port):
        servis = {p["id"] for p in requete_service(port, "/terres")[1]["pays"]}
        statut, document, octets = requete_service(port, "/armes")
        assert statut == HTTPStatus.OK and octets == requete_service(port, "/armes")[2]
    armes = {fiche["pays"] for fiche in document["armes"]}
    assert armes and armes <= servis, f"armes de pays que la carte ne sert pas : {armes - servis}"
    assert armes != servis, "tous les pays ont des armes : aucun écu uni ne serait plus éprouvé"
    assert document == document_des_armes()


def test_les_armes_figees_des_tests_unity_sont_celles_du_service():
    figees = _UNITY / "Tests/armes.json"
    with _service_local() as (_, port):
        assert requete_service(port, "/armes")[2] == figees.read_bytes(), "les écrans figés d'Unity lisent d'autres armes que celles du monde"


def test_une_table_refusee_rend_500_sans_arreter_le_service(monkeypatch):
    def refuser():
        raise ArmesInvalides("puissance-20, champ emaux")

    with _service_local() as (_, port):
        with monkeypatch.context() as patch:
            patch.setattr(service, "document_des_armes", refuser)
            statut, document, _ = requete_service(port, "/armes")
            assert statut == HTTPStatus.INTERNAL_SERVER_ERROR and document == {"erreur": "puissance-20, champ emaux"}
        assert requete_service(port, "/armes")[0] == HTTPStatus.OK


def _ecus(ecu):
    yield ecu
    for quartier in (*ecu["quartiers"], *([ecu["sur_le_tout"]] if ecu["sur_le_tout"] else [])):
        yield from _ecus(quartier)


def test_chaque_mot_du_blason_sert_et_la_vue_sait_le_dessiner():
    """Un mot que personne ne porte n'a pas à être là ; un meuble sans dessin laisserait un écu vide."""
    ecus = [ecu for fiche in charger_armes() for ecu in _ecus(fiche["ecu"])]
    pieces = [piece for ecu in ecus for piece in ecu["pieces"]]
    portes = {piece["piece"] for piece in pieces}
    assert {ecu["partition"] for ecu in ecus} == {*PARTITIONS, *A_QUARTIERS}
    assert portes == {*PIECES, *MEUBLES} and {piece["place"] for piece in pieces} == set(PLACES)
    assert {email for porteur in (*ecus, *pieces) for email in porteur["emaux"]} == set(EMAUX)
    octets = (_UNITY / "Resources/Forge/meubles-de-blason.bytes").read_bytes()
    nombre, noms, ou = struct.unpack_from("<i", octets, 4)[0], [], 12
    for _ in range(nombre):
        fin = ou + 1 + octets[ou]
        noms.append(octets[ou + 1:fin].decode("ascii"))
        ou = fin + 16
    assert octets[:4] == b"FMB1" and sorted(noms) == sorted(MEUBLES)


def test_un_ecartele_garde_ses_quartiers_dans_l_ordre_du_blason():
    armes = {fiche["pays"]: fiche["ecu"] for fiche in charger_armes()}
    assert [q["pieces"][0]["piece"] for q in armes["puissance-1"]["quartiers"]] == ["fleur_de_lis", "leopard"]
    assert [q["pieces"][-1]["piece"] for q in armes["puissance-21"]["quartiers"]] == ["leopard", "couronne", "lion_couronne", "griffon"]
    assert [p["contourne"] for q in armes["puissance-62"]["quartiers"] for p in q["pieces"]] == [True, False]


def test_un_petit_ecu_se_pose_sur_le_tout():
    armes = {fiche["pays"]: fiche["ecu"] for fiche in charger_armes()}
    norvege = armes["puissance-21"]["sur_le_tout"]
    assert (norvege["emaux"], [p["piece"] for p in norvege["pieces"]], norvege["sur_le_tout"]) == (["gueules"], ["lion_a_la_hache"], None)
    assert armes["puissance-20"]["sur_le_tout"] is None


def _premier_ecartele(table):
    return next(a for a in table["armes"] if a["ecu"]["partition"] == "ecartele")


@pytest.mark.parametrize("modifier, nomme", [
    (lambda t: t.update(date="1401-01-01"), "date"),
    (lambda t: t.update(fidelite=" "), "fidelite"),
    (lambda t: t.update(armes=[]), "armes"),
    (lambda t: t["armes"][0].update(pays="puissance-9999"), "puissance-9999"),
    (lambda t: t["armes"].append(copy.deepcopy(t["armes"][0])), "en double"),
    (lambda t: t["armes"][0].update(nom="Atlantide"), "champ nom"),
    (lambda t: t["armes"][0].update(reperes=""), "champ reperes"),
    (lambda t: t["armes"][0].update(blason=None), "champ blason"),
    (lambda t: t["armes"][0]["ecu"].update(partition="gironne"), "champ partition"),
    (lambda t: t["armes"][0]["ecu"].update(partition="plein", emaux=["or"], pieces=[{"piece": "lion", "emaux": ["or"], "place": "en_fuite"}]), "champ place"),
    (lambda t: t["armes"][0]["ecu"].update(partition="plein", emaux=["or"], pieces=[{"piece": "lion", "emaux": ["or"], "contourne": 1}]), "champ contourne"),
    (lambda t: _premier_ecartele(t)["ecu"]["quartiers"].append({"partition": "plein", "emaux": ["or"]}), "champ quartiers"),
    (lambda t: t["armes"][0]["ecu"].update(partition="plein", emaux=["orange"]), "champ emaux"),
    (lambda t: t["armes"][0]["ecu"].update(partition="plein", emaux=[]), "champ emaux"),
    (lambda t: t["armes"][0]["ecu"].update(partition="plein", emaux=["or"], nombre=0), "champ nombre"),
    (lambda t: t["armes"][0]["ecu"].update(partition="plein", emaux=["or"], pieces=[{"piece": "licorne", "emaux": ["or"]}]), "champ piece"),
    (lambda t: _premier_ecartele(t)["ecu"].update(quartiers=[]), "champ quartiers"),
    (lambda t: t["armes"][0]["ecu"].update(sur_le_tout={"partition": "plein", "emaux": ["orange"]}), "sur le tout, champ emaux"),
])
def test_une_ligne_fausse_est_refusee_en_la_nommant(table, tmp_path, modifier, nomme):
    altere = copy.deepcopy(table)
    modifier(altere)
    fichier = tmp_path / "armes.json"
    fichier.write_text(json.dumps(altere, ensure_ascii=False), encoding="utf-8")
    assert charger_armes()
    with pytest.raises(ArmesInvalides, match=nomme):
        charger_armes(fichier)
