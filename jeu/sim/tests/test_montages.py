"""Les montages d'épreuve de la guerre (`sim/montages.py`, `POST /epreuve/bataille` et `/epreuve/siege`) : ils mettent
des hommes du monde face à face, sans rien créer ni rien perdre, et la suite se joue par ses règles."""
import copy
from dataclasses import replace
import json

import pytest

from sim import engine, guerre as G, ia, montages as M, rencontres as R, siege as S
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.model import MARCHANDISE_NOURRITURE as NOURRITURE, lire_stock_marchandise
from sim.tests.test_monde import _service_epreuve, requete_service
from sim.tests.test_rencontres import _comptes
from sim.world import World

SAVOIE, CHAMBERY = "grande-12", 10433


@pytest.fixture(scope="module")
def depart():
    monde = World.charger(0)
    monde.ticks_ecoules = 1
    monde.maison_du_joueur, monde.commande_ses_batailles = SAVOIE, True
    return monde


def _personnes(monde):
    return _comptes(monde)[0]


def _grain(monde):
    return (sum(lire_stock_marchandise(cel, NOURRITURE) for cel in monde.cells.values())
            + sum(g.get(NOURRITURE, 0.0) for g in monde.greniers.values()) + sum(a.vivres_kg for a in monde.armees))


def _verifier(avant, apres):
    assert _personnes(apres) == _personnes(avant) and _grain(apres) == pytest.approx(_grain(avant), abs=1e-3)
    for cellule in apres.cells.values():
        assert cellule.population == sum(l.population for l in cellule.lieux)


@pytest.mark.parametrize("role", (M.ASSAILLANT, M.DEFENSEUR))
def test_deux_armees_face_a_face_se_rencontrent_au_jour_suivant(depart, role):
    monde = copy.deepcopy(depart)
    fait = M.monter_une_bataille(monde, 1200, 1100, role)
    _verifier(depart, monde)
    mien, leur = (R._armee(monde, fait[qui]) for qui in ("armee", "adverse"))
    assert (mien.maison, mien.hommes, leur.maison, leur.hommes) == (SAVOIE, 1200, fait["ennemie"], 1100) and fait["cell_id"] == CHAMBERY
    assert G.en_guerre(monde, SAVOIE, fait["ennemie"])
    G.avancer(monde)
    (engagement,) = monde.batailles
    camps = {camp.role: camp for camp in engagement.camps}
    assert engagement.etat == R.RENCONTRE
    assert camps[role].maison == SAVOIE and camps[role].commande == "joueur"
    assert {r: sum(c.engagees[0].effectifs_par_arme.values()) for r, c in camps.items()}[role] == 1200


def test_un_siege_monte_est_celui_que_des_jours_de_siege_auraient_fait(depart):
    monde = copy.deepcopy(depart)
    fait = M.monter_un_siege(monde, 2500, 12)
    _verifier(depart, monde)
    # Le même siège, jour après jour : mêmes échelles, mêmes béliers, mêmes machines, même mur battu.
    vrai = copy.deepcopy(depart)
    lieux, _donnes = M._hommes_a_lever(vrai, fait["ennemie"], 2500)
    M._ouvrir_la_guerre(vrai, fait["ennemie"], SAVOIE)
    armee = M._mettre_en_campagne(vrai, fait["ennemie"], lieux, CHAMBERY, siege=CHAMBERY)
    vrai.sieges[CHAMBERY] = G.Siege(CHAMBERY, fait["ennemie"], SAVOIE, vrai.ticks_ecoules, G._bourg(vrai.cells[CHAMBERY]).population)
    for _jour in range(12):
        vrai.ticks_ecoules += 1
        S.travailler(vrai)
    travaux = monde.sieges[CHAMBERY].travaux
    assert travaux == vrai.sieges[CHAMBERY].travaux and travaux.echelles == 2500 // 20 and travaux.beliers == 1 and travaux.machines
    assert [replace(d, tick=0) for d in monde.degats[CHAMBERY]] == [replace(d, tick=0) for d in vrai.degats[CHAMBERY]] and armee.hommes == 2500


def test_le_joueur_defend_sa_ville_des_le_lendemain(depart):
    monde = copy.deepcopy(depart)
    fait = M.monter_un_siege(monde, 2500, 6, defenseurs=2500)
    _verifier(depart, monde)
    assert 2500 <= fait["garnison"] <= 2520
    G.avancer(monde)
    (engagement,) = monde.batailles
    assert engagement.etat == R.RENCONTRE and engagement.assaut is not None and engagement.cell_id == CHAMBERY
    assert [(camp.maison, camp.commande) for camp in engagement.camps] == [(fait["ennemie"], "capitaine"), (SAVOIE, "joueur")]
    assert engagement.camps[0].armees == (fait["armee"],)


@pytest.mark.parametrize("monter", (
    lambda m: M.monter_une_bataille(m, 1200, 1100),
    lambda m: M.monter_une_bataille(m, 1200, 1100, M.DEFENSEUR),
    lambda m: M.monter_un_siege(m, 2500, 6),
))
def test_l_armee_d_en_face_a_quelqu_un_pour_la_mener(depart, monter):
    """L'IA joue les grandes maisons et les seigneuries, pas les seigneurs supposés : l'armée de l'un d'eux resterait, la
    bataille finie, là où le montage l'a posée."""
    menees = {ia._cle_du_grenier(maison) for maison in toutes_les_maisons_de_l_ia(depart) if maison.hors_carte is None}
    assert menees and monter(copy.deepcopy(depart))["ennemie"] in menees


def test_le_joueur_assiege_la_place_ennemie_et_donne_l_assaut_quand_il_veut(depart):
    monde = copy.deepcopy(depart)
    fait = M.monter_un_siege(monde, 2000, 8, M.ASSAILLANT)
    _verifier(depart, monde)
    assert G._bourg(monde.cells[fait["cell_id"]]).maitre == fait["ennemie"] != SAVOIE and not monde.assauts_ordonnes
    G.avancer(monde)
    assert not monde.batailles and G.verifier_assaut(monde, SAVOIE, fait["armee"]) is None


@pytest.mark.parametrize("montage, dit", (
    (lambda m: M.monter_une_bataille(m, 0, 900), "au moins un homme"),
    (lambda m: M.monter_une_bataille(m, 10**7, 900), "ne peut donner que"),
    (lambda m: M.monter_une_bataille(m, 500, 10**7), "aucune maison"),
    (lambda m: M.monter_une_bataille(m, 500, 500, ennemie=SAVOIE), "un autre pays"),
    (lambda m: M.monter_une_bataille(m, 500, 500, cell_id=-1), "sans bourg"),
    (lambda m: M.monter_une_bataille(m, 1000, 500), "se déroberait"),
    (lambda m: M.monter_un_siege(m, 500, 0), "au moins un jour"),
    (lambda m: M.monter_un_siege(m, 500, 3, defenseurs=10**6), "n'a pas les habitants"),
    (lambda m: M.monter_un_siege(m, 500, 3, cell_id=10260), "n'est pas à"),
))
def test_un_montage_impossible_dit_pourquoi_et_n_ecrit_rien(depart, montage, dit):
    monde = copy.deepcopy(depart)
    with pytest.raises(M.MontageImpossible, match=dit):
        montage(monde)
    assert monde.to_dict() == depart.to_dict() and not monde.guerres[len(depart.guerres):]


def test_sans_maison_choisie_il_n_y_a_pas_de_montage(depart):
    monde = copy.deepcopy(depart)
    monde.maison_du_joueur = None
    with pytest.raises(M.MontageImpossible, match="choisissez d'abord"):
        M.monter_une_bataille(monde, 500, 500)


# --- Par le service ---------------------------------------------------------------------

def _post(port, chemin, corps=None):
    statut, document, _octets = requete_service(port, chemin, "POST", corps)
    return statut, document


def _depose(port, **champs):
    statut, document = _post(port, "/intention", json.dumps(champs).encode("utf-8"))
    assert statut == 200, document


def _savoie_commande(port):
    _depose(port, type="choisir_depart", maison=SAVOIE)
    assert _post(port, "/tick?n=1")[0] == 200
    _depose(port, type="commander_ses_batailles", maison=SAVOIE, valeur=True)


def test_le_service_monte_une_bataille_que_le_jour_suivant_ouvre():
    with _service_epreuve(epreuve=True) as (_serveur, port):
        assert _post(port, "/epreuve/bataille?hommes=1000&adversaires=1000") == (400, {"erreur": "choisissez d'abord une maison"})
        _savoie_commande(port)
        statut, fait = _post(port, "/epreuve/bataille?hommes=1000&adversaires=1000&role=defenseur")
        assert statut == 200 and fait["cell_id"] == CHAMBERY and fait["tick"] == 1, fait
        guerres = requete_service(port, "/guerres")[1]
        assert {fait["armee"], fait["adverse"]} <= {a["identifiant"] for a in guerres["armees"]}
        statut, jour = _post(port, "/tick?n=1")
        assert statut == 200 and jour["bataille"] is not None, jour
        statut, bataille, _octets = requete_service(port, f"/bataille?id={jour['bataille']}")
        assert statut == 200 and bataille["etat"] == "rencontre" and [c["commande"] for c in bataille["camps"]] == ["capitaine", "joueur"]


def test_le_service_monte_un_siege_dont_l_assaut_s_ouvre_au_jour_suivant():
    with _service_epreuve(epreuve=True) as (_serveur, port):
        _savoie_commande(port)
        statut, fait = _post(port, "/epreuve/siege?assaillants=2500&jours=10&defenseurs=2500")
        assert statut == 200 and fait["garnison"] >= 2500, fait
        (siege,) = requete_service(port, "/guerres")[1]["sieges"]
        assert siege["cell_id"] == CHAMBERY and siege["travaux"]["beliers"] == 1 and siege["garnison"] == fait["garnison"]
        jour = _post(port, "/tick?n=1")[1]
        bataille = requete_service(port, f"/bataille?id={jour['bataille']}")[1]
        assert bataille["champ"]["place"]["dessinee"] and bataille["camps"][1]["commande"] == "joueur"


def test_un_montage_se_refuse_en_clair_et_n_existe_pas_hors_de_l_epreuve():
    with _service_epreuve(epreuve=True) as (_serveur, port):
        _savoie_commande(port)
        avant = requete_service(port, "/guerres")[2]
        for chemin, dit in (("/epreuve/bataille?hommes=1000", "adversaires"), ("/epreuve/bataille?hommes=0&adversaires=9", "hommes"),
                            ("/epreuve/bataille?hommes=9&adversaires=9&role=roi", "role invalide"),
                            ("/epreuve/bataille?hommes=9&adversaires=9&cell=-5", "sans bourg"), ("/epreuve/siege?assaillants=90", "jours")):
            statut, document = _post(port, chemin)
            assert statut == 400 and dit in document["erreur"], (chemin, document)
        assert requete_service(port, "/guerres")[2] == avant
    # Sans `--epreuve`, le jeu ne connaît pas ces routes.
    with _service_epreuve() as (_serveur, port):
        for chemin in ("/epreuve/bataille?hommes=9&adversaires=9", "/epreuve/siege?assaillants=90&jours=2"):
            assert _post(port, chemin)[0] == 404
