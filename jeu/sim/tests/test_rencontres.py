"""La rencontre des armées du monde (`sim/rencontres.py`) : qui se bat, ce qui revient au monde, la bataille
du joueur et ce que le service en sert.

Les armées se lèvent de leurs lieux comme à la levée, puis le test les pose où il les veut. Milan et Florence
sont en guerre dès 1400 ; le Portugal ne l'est avec aucune des deux.
"""
import copy
import hashlib
import itertools
import json
import math
import random
import statistics
import time
from dataclasses import replace

import pytest

import sim.constants as c
from sim import bataille as B, batiments, engine, guerre as G, ia, jauges, rencontres as R
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.model import ecrire_maitre, lire_habitants_par_metier
from sim.tests.test_guerre import _guerre_proposee, _maison_ia, _prete, _types
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE
MILAN, FLORENCE, PORTUGAL = "grande-10", "institution-15", "grande-4"
# Deux seigneurs sans suzerain, que l'IA ne mène pas et qu'aucune guerre de 1400 n'oppose.
BELLIGERANTS = ("plausible-10267-1", "plausible-10267-4")
# Une maison sans suzerain dont le pays ne tient qu'un bourg : sur lui, elle n'a pas de refuge.
ENCLAVEE, SON_BOURG = "grande-65", (9835, 0)
CAPITALE_DE_MILAN, ENTRE_LES_DEUX, CAPITALE_DE_FLORENCE = 10466, 10256, 10260
CHEZ_FLORENCE = (CAPITALE_DE_FLORENCE, 0)
# Assez de vivres pour que la faim ne tue personne pendant le test.
VIVRES = 100000.0


@pytest.fixture(scope="module")
def depart():
    monde = World.charger(rng_seed=0)
    assert G.en_guerre(monde, MILAN, FLORENCE) and not G.en_guerre(monde, MILAN, PORTUGAL)
    assert G.chemin(monde, CAPITALE_DE_MILAN, CAPITALE_DE_FLORENCE) == (ENTRE_LES_DEUX, CAPITALE_DE_FLORENCE)
    return monde


def _lever(monde, maison, hommes, lieu, vivres=VIVRES, **champs):
    """Une armée de `hommes` levés des lieux les plus peuplés de la maison, posée en `lieu` ; son numéro. Elle
    n'est pas « levée ce jour » (`debut`), sauf si le test le dit."""
    lieux = sorted(((cid, l.rang, l.population) for cid, cel in monde.cells.items() for l in cel.lieux
                    if l.maitre == maison), key=lambda x: (-x[2], x[0], x[1]))
    pris, reste = [], hommes
    for cid, rang, habitants in lieux:
        pris_ici = min(reste, habitants // 20)
        if pris_ici:
            pris.append((cid, rang, pris_ici))
            reste -= pris_ici
    assert not reste, f"{maison} ne peut pas lever {hommes} hommes : échantillon impossible"
    monde.greniers[maison][NOURRITURE] = monde.greniers[maison].get(NOURRITURE, 0.0) + vivres
    armee = G.lever(monde, maison, pris, vivres)
    assert armee.hommes == hommes
    G._remplacer(monde, replace(armee, cell_id=lieu[0], rang=lieu[1], **{"debut": -1} | champs))
    return armee.identifiant


def _face_a_face(depart, hommes=(1000, 1000), lieu=CHEZ_FLORENCE, joueur=None):
    """Milan (armée 0) et Florence (armée 1) au même lieu ; `joueur` commande alors ses batailles."""
    monde = copy.deepcopy(depart)
    _lever(monde, MILAN, hommes[0], lieu)
    _lever(monde, FLORENCE, hommes[1], lieu)
    if joueur is not None:
        monde.maison_du_joueur, monde.commande_ses_batailles = joueur, True
    return monde


def _armee(monde, identifiant):
    return R._armee(monde, identifiant)


def _geste(monde, type_intention, maison=MILAN, **champs):
    return recevoir_intention(monde, {"type": type_intention, "maison": maison, **champs})


def _refus(monde, type_intention, maison=MILAN, **champs):
    with pytest.raises(IntentionRefusee) as refus:
        _geste(monde, type_intention, maison, **champs)
    return str(refus.value)


def _par_lieu(monde):
    """Les habitants et les hommes sous les armes de chaque lieu."""
    habitants = {(cid, l.rang): l.population for cid, cel in monde.cells.items() for l in cel.lieux}
    armes = dict.fromkeys(habitants, 0)
    for armee in monde.armees:
        for cid, rang, hommes in armee.effectifs:
            armes[cid, rang] += hommes
    return habitants, armes


def _comptes(monde):
    paysans = sum(lire_habitants_par_metier(cel).get(c.METIER_PAYSANS, 0) for cel in monde.cells.values())
    soldats = sum(a.hommes for a in monde.armees)
    kilos = math.fsum([p.get(NOURRITURE, 0.0) for p in monde.greniers.values()]
                      + [a.vivres_kg for a in monde.armees] + [monde.mange_par_les_armees_kg])
    return paysans + soldats + monde.morts_des_armees, kilos


def _verifier_conservation(monde, avant_lieux, avant_comptes):
    """Chaque lieu ne perd que des hommes qu'il avait levés, et la baisse du monde est exactement ses morts."""
    habitants_avant, armes_avant = avant_lieux
    habitants, armes = _par_lieu(monde)
    manques = {lieu: habitants_avant[lieu] + armes_avant[lieu] - habitants[lieu] - armes[lieu] for lieu in habitants}
    assert all(0 <= manque <= armes_avant[lieu] for lieu, manque in manques.items())
    morts = sum(camp["bilan"]["morts"] for e in monde.batailles for camp in R.resume(e)["camps"])
    assert morts > 0 and sum(manques.values()) == morts == monde.morts_des_armees
    for cid in {cid for cid, _rang in manques}:
        assert monde.cells[cid].population == sum(l.population for l in monde.cells[cid].lieux), cid
    paysans, kilos = _comptes(monde)
    assert paysans == avant_comptes[0] and kilos == pytest.approx(avant_comptes[1], abs=1e-3)


def _empreinte(monde):
    return hashlib.sha256(json.dumps(monde.to_dict(), sort_keys=True).encode()).hexdigest()


# --- Qui se rencontre ----------------------------------------------------------------

def test_deux_armees_ennemies_au_meme_lieu_se_battent_et_deux_neutres_non(depart):
    monde = _face_a_face(depart)
    G.avancer(monde)
    (engagement,) = monde.batailles
    assert (engagement.etat, engagement.cell_id, engagement.rang) == ("finie", CAPITALE_DE_FLORENCE, 0)
    assert engagement.bataille is None and engagement.journal is None
    assert not R.batailles_qui_retiennent(monde)
    # L'assaillant est celui dont le pays ne tient pas le bourg.
    assert [camp.maison for camp in engagement.camps] == [MILAN, FLORENCE]
    assert engagement.guerre == next(g.identifiant for g in depart.guerres if {g.agresseur, g.defenseur}
                                     == {MILAN, FLORENCE})
    neutres = copy.deepcopy(depart)
    _lever(neutres, MILAN, 1000, CHEZ_FLORENCE)
    _lever(neutres, PORTUGAL, 1000, CHEZ_FLORENCE)
    G.avancer(neutres)
    assert neutres.batailles == [] and [a.hommes for a in neutres.armees] == [1000, 1000]


def _sur_l_arete(depart, adversaire):
    """Milan marche de sa capitale vers la terre voisine, `adversaire` en sens contraire ; il leur reste 10 km."""
    monde = copy.deepcopy(depart)
    longueur = G.longueur_de_marche(monde, CAPITALE_DE_MILAN, ENTRE_LES_DEUX)
    for maison, depuis, vers, avance in ((MILAN, CAPITALE_DE_MILAN, ENTRE_LES_DEUX, 70.0),
                                         (adversaire, ENTRE_LES_DEUX, CAPITALE_DE_MILAN, longueur - 80.0)):
        numero = _lever(monde, maison, 1000, (depuis, 0))
        G.marcher(monde, numero, vers, 0)
        G._remplacer(monde, replace(_armee(monde, numero), avance_km=avance))
    return monde, longueur


def test_deux_armees_qui_se_croisent_sur_une_arete_se_battent(depart):
    monde, longueur = _sur_l_arete(depart, FLORENCE)
    G.avancer(monde)
    (engagement,) = monde.batailles
    # Le champ est au bourg le plus proche du point de rencontre, à moins de la moitié de l'arête.
    assert (engagement.cell_id, engagement.rang) == (ENTRE_LES_DEUX, 0) and longueur - 80.0 < longueur / 2
    vainqueur = engagement.camps[engagement.issue["vainqueur"]]
    reste = _armee(monde, vainqueur.armees[0])
    # Le vainqueur garde sa place sur l'arête : Milan s'est arrêté au point de croisement.
    attendu = 80.0 if vainqueur.maison == MILAN else longueur - 80.0
    assert reste.avance_km == pytest.approx(attendu) and reste.destination is not None
    neutres, _ = _sur_l_arete(depart, PORTUGAL)
    G.avancer(neutres)
    assert neutres.batailles == [] and neutres.armees[0].avance_km == pytest.approx(90.0)


def test_une_armee_qui_arrive_sur_une_ennemie_s_arrete(depart):
    resultats = {}
    for maison in (FLORENCE, PORTUGAL):
        monde = copy.deepcopy(depart)
        longueur = G.longueur_de_marche(monde, CAPITALE_DE_MILAN, ENTRE_LES_DEUX)
        milan = _lever(monde, MILAN, 1000, (CAPITALE_DE_MILAN, 0))
        G.marcher(monde, milan, CAPITALE_DE_FLORENCE, 0)
        G._remplacer(monde, replace(_armee(monde, milan), avance_km=longueur - 5.0))
        _lever(monde, maison, 1000, (ENTRE_LES_DEUX, 0))
        G.avancer(monde)
        resultats[maison] = (monde.batailles, _armee(monde, milan))
    batailles, armee = resultats[PORTUGAL]
    assert batailles == [] and (armee.cell_id, armee.avance_km) == (ENTRE_LES_DEUX, pytest.approx(15.0))
    (engagement,), armee = resultats[FLORENCE]
    # L'armée qui vient d'arriver attaque.
    assert engagement.cell_id == ENTRE_LES_DEUX and engagement.camps[0].maison == MILAN
    assert engagement.camps[0].engagees[0].fatigue > 0 == engagement.camps[1].engagees[0].fatigue
    if engagement.issue["vainqueur"] == 0:
        assert (armee.cell_id, armee.avance_km, armee.destination) == (ENTRE_LES_DEUX, 0.0, (CAPITALE_DE_FLORENCE, 0))


@pytest.mark.parametrize("vers, batailles", [(CAPITALE_DE_MILAN, 1), (CAPITALE_DE_FLORENCE, 0)])
def test_une_ennemie_arrivee_ce_jour_par_l_arete_retient_qui_vient_en_face(depart, vers, batailles):
    monde = copy.deepcopy(depart)
    longueur = G.longueur_de_marche(monde, CAPITALE_DE_MILAN, ENTRE_LES_DEUX)
    milan = _lever(monde, MILAN, 1000, (CAPITALE_DE_MILAN, 0))
    G.marcher(monde, milan, ENTRE_LES_DEUX, 0)
    G._remplacer(monde, replace(_armee(monde, milan), avance_km=longueur - 5.0))
    florence = _lever(monde, FLORENCE, 1000, (ENTRE_LES_DEUX, 0))
    G.marcher(monde, florence, vers, 0)
    G.avancer(monde)
    # Vers Milan, Florence croiserait l'armée qui vient d'arriver ; ailleurs, elle ne fait que quitter le lieu.
    assert len(monde.batailles) == batailles
    if not batailles:
        assert _armee(monde, florence).avance_km > 0


def test_plusieurs_armees_par_camp(depart):
    monde = copy.deepcopy(depart)
    monde.guerres = [*monde.guerres, G.Guerre(99, PORTUGAL, FLORENCE, 0)]
    for maison, hommes in ((MILAN, 400), (MILAN, 700), (FLORENCE, 900), (PORTUGAL, 200), (ENCLAVEE, 100)):
        _lever(monde, maison, hommes, CHEZ_FLORENCE)
    avant_lieux, avant = _par_lieu(monde), _comptes(monde)
    G.avancer(monde)
    (engagement,) = monde.batailles
    camps = {camp.maison: camp for camp in engagement.camps}
    # Le Portugal, en guerre avec Florence seule, rejoint Milan ; qui n'est en guerre avec personne regarde.
    assert set(camps) == {MILAN, FLORENCE} and camps[MILAN].armees == (0, 1, 3) and camps[FLORENCE].armees == (2,)
    assert engagement.guerre < 99
    assert _armee(monde, 4).hommes == 100
    _verifier_conservation(monde, avant_lieux, avant)


# --- Ce qui revient au monde -----------------------------------------------------------

def test_les_hommes_et_les_kilos_se_conservent_lieu_par_lieu(depart, monkeypatch):
    monde = _face_a_face(depart, hommes=(1500, 1300))
    avant_lieux, avant = _par_lieu(monde), _comptes(monde)
    G.avancer(monde)
    (engagement,) = monde.batailles
    _verifier_conservation(monde, avant_lieux, avant)
    for camp, bilan in zip(engagement.camps, engagement.bilan):
        assert bilan["morts"] and bilan["blesses"] and bilan["fuyards"]
        restent = sum(_armee(monde, a).hommes for a in camp.armees if _armee(monde, a) is not None)
        assert restent in (bilan["restent"], 0)

    # Contre-épreuve : un blessé qui ne rentre pas casse le compte.
    vrai = R._rendre_les_hommes

    def perdre_un_blesse(monde, identifiant, composition, comptes):
        cid, rang, _hommes = _armee(monde, identifiant).effectifs[0]
        vrai(monde, identifiant, composition, comptes)
        monde.cells[cid].lieux[rang].population -= 1

    monkeypatch.setattr(R, "_rendre_les_hommes", perdre_un_blesse)
    fautif = _face_a_face(depart, hommes=(1500, 1300))
    G.avancer(fautif)
    with pytest.raises(AssertionError):
        _verifier_conservation(fautif, avant_lieux, avant)


def test_la_meme_graine_rend_le_meme_monde_et_l_alea_des_recoltes_ne_bouge_pas(depart):
    mondes = [_face_a_face(depart) for _ in range(2)]
    for monde in mondes:
        G.avancer(monde)
    assert _empreinte(mondes[0]) == _empreinte(mondes[1])
    autre = _face_a_face(depart)
    autre.graine = 7
    G.avancer(autre)
    assert autre.batailles[0].bilan != mondes[0].batailles[0].bilan
    assert autre.to_dict()["graine"] == 7 and "graine" not in mondes[0].to_dict()

    # Le tick d'un monde où l'on se bat tire au générateur du monde ce que tire le même monde sans combat.
    tirages = []
    for adversaire in (FLORENCE, PORTUGAL):
        monde = copy.deepcopy(depart)
        _lever(monde, MILAN, 1000, CHEZ_FLORENCE)
        _lever(monde, adversaire, 1000, CHEZ_FLORENCE)
        rng = random.Random(0)
        engine.tick(monde, rng)
        tirages.append((len(monde.batailles), rng.getstate()))
    assert [n for n, _etat in tirages] == [1, 0] and tirages[0][1] == tirages[1][1]


def test_une_armee_levee_ce_jour_attaque_meme_chez_elle(depart):
    monde = copy.deepcopy(depart)
    _lever(monde, MILAN, 1000, CHEZ_FLORENCE)
    _lever(monde, FLORENCE, 1000, CHEZ_FLORENCE, debut=monde.ticks_ecoules)
    G.avancer(monde)
    assert [camp.maison for camp in monde.batailles[0].camps] == [FLORENCE, MILAN]


# Milan, seule des deux à avoir un refuge, est vaincue : chez Florence elle assiégeait ; chez elle, elle secourt.
@pytest.mark.parametrize("assiegeante, lieu, hommes, siege_reste", [
    (MILAN, CHEZ_FLORENCE, {MILAN: 1400, FLORENCE: 1700}, False),
    (FLORENCE, (CAPITALE_DE_MILAN, 0), {MILAN: 1800, FLORENCE: 2000}, True),
])
def test_le_vaincu_perd_ses_vivres_et_part_et_le_vainqueur_garde_son_siege(depart, assiegeante, lieu, hommes,
                                                                          siege_reste):
    monde = copy.deepcopy(depart)
    premiere = _lever(monde, assiegeante, hommes[assiegeante], lieu)
    G.assieger(monde, premiere)
    autre = FLORENCE if assiegeante == MILAN else MILAN
    seconde = _lever(monde, autre, hommes[autre], lieu)
    armees = {assiegeante: premiere, autre: seconde}
    G.avancer(monde)
    (engagement,) = monde.batailles
    assert engagement.camps[engagement.issue["vainqueur"]].maison == FLORENCE
    milan, florence = _armee(monde, armees[MILAN]), _armee(monde, armees[FLORENCE])
    ration = G.charger_regles().ration_kg_par_homme_par_jour
    assert engagement.vivres_kg == pytest.approx((VIVRES - hommes[MILAN] * ration) / 2)
    assert florence.vivres_kg == pytest.approx(VIVRES - hommes[FLORENCE] * ration + engagement.vivres_kg)
    assert milan.vivres_kg == pytest.approx(engagement.vivres_kg)
    assert milan.siege is None and milan.destination is not None and milan.destination != lieu
    assert florence.siege == (lieu[0] if siege_reste else None)
    assert (lieu[0] in monde.sieges) is siege_reste


def test_le_faible_se_derobe_vers_son_refuge(depart):
    monde = _face_a_face(depart, hommes=(100, 1000))
    G.avancer(monde)
    (engagement,) = monde.batailles
    faible = next(n for n, camp in enumerate(engagement.camps) if camp.maison == MILAN)
    assert (engagement.etat, engagement.derobade, engagement.issue, engagement.bilan) == ("derobee", faible, None, None)
    milan, florence = _armee(monde, 0), _armee(monde, 1)
    assert monde.morts_des_armees == 0 and (milan.hommes, florence.hommes) == (100, 1000)
    mange = 100 * G.charger_regles().ration_kg_par_homme_par_jour
    assert engagement.vivres_kg == pytest.approx((VIVRES - mange) / 4)
    assert milan.vivres_kg + florence.vivres_kg == pytest.approx(2 * VIVRES - 11 * mange)
    refuge = milan.destination
    assert refuge is not None and refuge != CHEZ_FLORENCE
    assert monde.cells[refuge[0]].lieux[0].maitre is not None and not G.en_guerre(
        monde, MILAN, monde.cells[refuge[0]].lieux[0].maitre)
    assert R.document_de(monde, 0) is None
    # Le lendemain elle s'en va, sans que l'ennemie du lieu l'arrête.
    G.avancer(monde)
    milan = _armee(monde, 0)
    assert len(monde.batailles) == 1 and (milan.cell_id != CAPITALE_DE_FLORENCE or milan.avance_km > 0)


def test_sans_refuge_on_livre_bataille_et_le_vaincu_se_disperse(depart):
    monde = copy.deepcopy(depart)
    monde.guerres = [*monde.guerres, G.Guerre(99, MILAN, ENCLAVEE, 0)]
    enclavee = _lever(monde, ENCLAVEE, 100, SON_BOURG)
    _lever(monde, MILAN, 2000, SON_BOURG)
    avant_lieux, avant = _par_lieu(monde), _comptes(monde)
    G.avancer(monde)
    (engagement,) = monde.batailles
    assert engagement.etat == "finie" and engagement.camps[engagement.issue["vainqueur"]].maison == MILAN
    assert _armee(monde, enclavee) is None
    _verifier_conservation(monde, avant_lieux, avant)


# --- La bataille du joueur ----------------------------------------------------------------

def test_confiee_d_emblee_la_bataille_du_joueur_est_celle_des_capitaines(depart):
    capitaines = _face_a_face(depart)
    G.avancer(capitaines)
    joueur = _face_a_face(depart, joueur=MILAN)
    G.avancer(joueur)
    (ouvert,) = joueur.batailles
    assert ouvert.etat == "rencontre" and R.batailles_qui_retiennent(joueur) == [ouvert]
    assert R.resume(ouvert)["se_derober"] == {"refus": None} and R.resume(ouvert)["retient"] is True
    pas_0 = R.document_de(joueur, 0)
    assert (pas_0["etat"], pas_0["pas"], len(pas_0["deroulement"])) == ("rencontre", 0, 1)
    _geste(joueur, "confier_bataille", bataille=0, confiee=True)
    _geste(joueur, "livrer_bataille", bataille=0)
    assert R.document_de(joueur, 0)["etat"] == "en_cours"
    # Une copie prise au milieu de la bataille la finit pareil.
    R.avancer(joueur, 0, 50)
    copie = copy.deepcopy(joueur)
    R.avancer(joueur, 0, 100000)
    R.avancer(copie, 0, 100000)
    assert _empreinte(copie) == _empreinte(joueur)
    fini, temoin = joueur.batailles[0], capitaines.batailles[0]
    assert (fini.issue, fini.bilan, fini.vivres_kg) == (temoin.issue, temoin.bilan, temoin.vivres_kg)
    assert [a.en_document() for a in joueur.armees] == [a.en_document() for a in capitaines.armees]
    assert _par_lieu(joueur) == _par_lieu(capitaines)
    assert not R.batailles_qui_retiennent(joueur) and fini.journal


def test_les_ordres_du_joueur_passent_et_la_bataille_rejouee_les_garde(depart):
    monde = _face_a_face(depart, joueur=MILAN)
    G.avancer(monde)
    _geste(monde, "livrer_bataille", bataille=0)
    bataille = monde.batailles[0].bataille
    camp = next(n for n, c_ in enumerate(monde.batailles[0].camps) if c_.maison == MILAN)
    siennes = [t.identifiant for t in bataille.camp_de(camp)]
    _geste(monde, "ordonner_aux_troupes", bataille=0, ordres=[{"troupe": t, "ordre": "tenir"} for t in siennes])
    R.avancer(monde, 0, 30)
    assert all(t.du_joueur and t.ordre == "tenir" for t in bataille.camp_de(camp) if t.en_ordre)
    # Confiées, toutes l'écoutent de nouveau, et l'ordre qu'aucun pas n'a joué s'oublie ; reprises, il commande.
    _geste(monde, "ordonner_aux_troupes", bataille=0, ordres=[{"troupe": siennes[0], "ordre": "se_replier"}])
    _geste(monde, "confier_bataille", bataille=0, confiee=True)
    assert not any(t.du_joueur for t in bataille.camp_de(camp))
    assert not any(ligne["ordre"] == "se_replier" for ligne in bataille.ordres)
    assert monde.batailles[0].camps[camp].commande == "capitaine"
    assert "capitaine" in _refus(monde, "ordonner_aux_troupes", bataille=0,
                                 ordres=[{"troupe": siennes[0], "ordre": "tenir"}])
    _geste(monde, "confier_bataille", bataille=0, confiee=False)
    assert monde.batailles[0].camps[camp].commande == "joueur"
    R.avancer(monde, 0, 100000)
    fini = monde.batailles[0]
    assert any(ligne["de"] == "joueur" for ligne in fini.journal)
    cache = {}
    rejouee = R.document_de(monde, 0, cache=cache)
    assert rejouee["issue"] == fini.issue and rejouee["ordres"] == list(fini.journal)
    assert [c_["bilan"] for c_ in rejouee["camps"]] == list(fini.bilan)
    assert R.document_de(monde, 0, depuis=rejouee["pas"] - 2, cache=cache)["deroulement"] == rejouee["deroulement"][-2:]


def test_la_bataille_finie_des_capitaines_se_rejoue_pareille(depart):
    monde = _face_a_face(depart)
    G.avancer(monde)
    fini = monde.batailles[0]
    document = R.document_de(monde, 0)
    assert document["etat"] == "finie" and document["issue"] == fini.issue
    assert [c_["bilan"] for c_ in document["camps"]] == list(fini.bilan)
    assert len(document["deroulement"]) == document["pas"] + 1
    assert R.document_de(monde, 1) is None


def test_le_moteur_nu_conclut_une_bataille_ouverte(depart):
    monde = _face_a_face(depart, joueur=MILAN)
    G.avancer(monde)
    assert R.batailles_qui_retiennent(monde)
    engine.tick(monde, random.Random(0))
    (engagement,) = monde.batailles
    assert engagement.etat == "finie" and engagement.bataille is None and monde.ticks_ecoules == 1
    assert [c_["bilan"] for c_ in R.document_de(monde, 0)["camps"]] == list(engagement.bilan)


def test_le_joueur_se_derobe(depart):
    monde = _face_a_face(depart, joueur=MILAN)
    G.avancer(monde)
    _geste(monde, "se_derober", bataille=0)
    (engagement,) = monde.batailles
    assert engagement.etat == "derobee" and engagement.camps[engagement.derobade].maison == MILAN
    assert not R.batailles_qui_retiennent(monde) and _armee(monde, 0).destination is not None
    assert _refus(monde, "livrer_bataille", bataille=0) == "la bataille est finie"


def test_chaque_refus_d_un_geste_de_bataille(depart):
    monde = _face_a_face(depart, joueur=MILAN)
    G.avancer(monde)
    assert _refus(monde, "livrer_bataille", bataille=4) == "cette bataille n'existe pas"
    assert _refus(monde, "livrer_bataille", FLORENCE, bataille=0) == "cette bataille n'est pas la vôtre"
    assert _refus(monde, "livrer_bataille", PORTUGAL, bataille=0) == "cette bataille n'est pas la vôtre"
    assert "seule la maison du joueur" in _refus(monde, "commander_ses_batailles", FLORENCE, valeur=False)
    assert "vrai ou faux" in _refus(monde, "commander_ses_batailles", valeur=1)
    assert "vrai ou faux" in _refus(monde, "confier_bataille", bataille=0, confiee="oui")
    assert _refus(monde, "ordonner_aux_troupes", bataille=0, ordres=[]) == "livrez d'abord la bataille"
    prise = "cette armée est aux prises avec l'ennemi : réglez d'abord la bataille"
    assert _refus(monde, "renvoyer_armee", armee=0) == prise
    assert _refus(monde, "assieger", armee=0) == prise
    assert _refus(monde, "marcher", armee=0, cell=CAPITALE_DE_MILAN, rang=0) == prise
    (devis,) = G.devis_des_ordres(monde, MILAN, CAPITALE_DE_MILAN)["armees"]
    assert devis["marche"]["refus"] == devis["assieger"]["refus"] == devis["renvoyer"]["refus"] == prise
    _geste(monde, "livrer_bataille", bataille=0)
    assert _refus(monde, "livrer_bataille", bataille=0) == "la bataille est déjà engagée"
    assert _refus(monde, "se_derober", bataille=0) == "la bataille est engagée : on ne se dérobe plus"
    assert _refus(monde, "ordonner_aux_troupes", bataille=0, ordres=[]) == "ordres : liste non vide attendue"
    bataille = monde.batailles[0].bataille
    camp = next(n for n, c_ in enumerate(monde.batailles[0].camps) if c_.maison == MILAN)
    mienne, sienne = bataille.camp_de(camp)[0].identifiant, bataille.camp_de(1 - camp)[0].identifiant
    refus = _refus(monde, "ordonner_aux_troupes", bataille=0,
                   ordres=[{"troupe": mienne, "ordre": "tenir"}, {"troupe": sienne, "ordre": "tenir"}])
    assert refus == "ordre 2 : cette troupe n'est pas à vous" and bataille.ordres == []
    R.avancer(monde, 0, 100000)
    assert _refus(monde, "confier_bataille", bataille=0, confiee=True) == "la bataille est finie"


def test_serre_on_ne_se_derobe_pas(depart):
    monde = copy.deepcopy(depart)
    monde.guerres = [*monde.guerres, G.Guerre(99, MILAN, ENCLAVEE, 0)]
    _lever(monde, ENCLAVEE, 100, SON_BOURG)
    _lever(monde, MILAN, 2000, SON_BOURG)
    monde.maison_du_joueur, monde.commande_ses_batailles = ENCLAVEE, True
    G.avancer(monde)
    assert R.resume(monde.batailles[0])["se_derober"] == {"refus": R.AUCUN_REFUGE}
    assert _refus(monde, "se_derober", ENCLAVEE, bataille=0) == R.AUCUN_REFUGE
    assert monde.batailles[0].etat == "rencontre"


def test_le_monde_sans_bataille_n_en_porte_rien(depart):
    assert not {"batailles", "commande_ses_batailles", "graine"} & set(depart.to_dict())
    assert G.document_de_la_guerre(depart)["batailles"] == []
    monde = _face_a_face(depart, joueur=MILAN)
    G.avancer(monde)
    document = monde.to_dict()
    assert document["commande_ses_batailles"] is True and document["batailles"][0]["pas"] == 0
    json.dumps(document)


@pytest.mark.longue
def test_la_photographie_porte_les_batailles(depart):
    from sim.snapshot_export import build_snapshot_document
    monde = _face_a_face(depart, joueur=MILAN)
    G.avancer(monde)
    photographie = build_snapshot_document(monde, 0, 0)
    assert photographie["commande_ses_batailles"] is True and photographie["batailles"][0]["etat"] == "rencontre"


# --- Le service --------------------------------------------------------------------------

def _attendre(condition, delai=10.0):
    fin = time.monotonic() + delai
    while not condition():
        assert time.monotonic() < fin, "condition jamais remplie"
        time.sleep(0.02)


def test_le_service_retient_le_jour_et_sert_la_bataille(monkeypatch):
    from sim.tests.test_monde import _service_epreuve, requete_service

    with _service_epreuve() as (serveur, port):
        def lire(chemin):
            statut, document, _ = requete_service(port, chemin)
            return statut, document

        def poster(chemin, corps=None):
            statut, document, _ = requete_service(
                port, chemin, "POST", None if corps is None else json.dumps(corps).encode())
            return statut, document

        def geste(type_intention, maison=MILAN, **champs):
            return poster("/intention", {"type": type_intention, "maison": maison, **champs})

        assert geste("commander_ses_batailles", valeur=True)[0] == 400
        assert poster("/intention", {"type": "choisir_depart", "maison": MILAN})[0] == 200
        assert poster("/tick?n=1")[1] == {"tick": 1, "date": c.date_de_tick(1), "bataille": None}
        assert geste("commander_ses_batailles", valeur=True)[0] == 200
        with serveur.verrou_tick:
            _lever(serveur.world, MILAN, 1000, CHEZ_FLORENCE)
            _lever(serveur.world, FLORENCE, 1000, CHEZ_FLORENCE)

        # La rencontre arrête la suite des jours à celui où elle naît.
        assert poster("/tick?n=5") == (200, {"tick": 2, "date": c.date_de_tick(2), "bataille": 0})
        assert poster("/tick?n=3") == (200, {"tick": 2, "date": c.date_de_tick(2), "bataille": 0})
        jours = []
        jouer = serveur.jouer_un_tick
        monkeypatch.setattr(serveur, "jouer_un_tick", lambda **o: (jours.append(1), jouer(**o))[1])
        statut, horloge = poster("/vitesse?jours_par_seconde=100")
        assert statut == 200 and horloge["bataille"] == 0
        time.sleep(0.3)
        # L'horloge attend la bataille sans rien rejouer.
        assert jours == [] and lire("/horloge")[1]["tick"] == 2

        (servie,) = lire("/guerres")[1]["batailles"]
        assert (servie["etat"], servie["retient"], servie["se_derober"]) == ("rencontre", True, {"refus": None})
        assert set(servie["point"]) and servie["cell_id"] == CAPITALE_DE_FLORENCE
        statut, document = lire("/bataille?id=0")
        assert statut == 200 and (document["etat"], document["pas"]) == ("rencontre", 0)
        assert lire("/bataille?id=7")[0] == 404 and lire("/bataille?id=x")[0] == 400
        assert poster("/bataille/avancer?id=0&pas=1")[0] == 409
        assert poster("/bataille/avancer?id=7&pas=1")[0] == 404
        assert poster("/bataille/avancer?id=0&pas=0")[0] == 400
        statut, refus = geste("livrer_bataille", FLORENCE, bataille=0)
        assert statut == 400 and refus["erreur"] == "maison interdite : seule la maison du joueur commande ses batailles"

        monde_avant = serveur.etat_publie.monde
        assert geste("livrer_bataille", bataille=0)[0] == 200
        assert lire("/guerres")[1]["batailles"][0]["etat"] == "en_cours"
        # Un geste qui ne ferme rien ne republie que les guerres.
        assert serveur.etat_publie.monde is monde_avant
        statut, document = poster("/bataille/avancer?id=0&pas=3")
        assert statut == 200 and [p["pas"] for p in document["deroulement"]] == [0, 1, 2, 3]
        assert [p["pas"] for p in poster("/bataille/avancer?id=0&pas=2")[1]["deroulement"]] == [4, 5]
        camp = next(c_["camp"] for c_ in document["camps"] if c_["maison"] == MILAN)
        troupe = next(t["identifiant"] for t in document["troupes"] if t["camp"] == camp)
        assert geste("ordonner_aux_troupes", bataille=0, ordres=[{"troupe": troupe, "ordre": "tenir"}])[0] == 200
        assert any(l["de"] == "joueur" for l in lire("/bataille?id=0")[1]["ordres"])
        assert geste("confier_bataille", bataille=0, confiee=True)[0] == 200
        assert lire("/guerres")[1]["batailles"][0]["camps"][camp]["commande"] == "capitaine"

        publications = []
        publier = serveur.publier_la_bataille

        def noter(avant):
            ancien = serveur.etat_publie
            publier(avant)
            nouveau = serveur.etat_publie
            publications.append((ancien.tick, nouveau.tick, nouveau.jours_par_seconde, nouveau.bataille,
                                 nouveau.monde != ancien.monde))

        monkeypatch.setattr(serveur, "publier_la_bataille", noter)
        statut, document = poster("/bataille/avancer?id=0&pas=100000")
        assert statut == 200 and document["etat"] == "finie" and document["issue"] is not None
        # À la fin, l'état entier se reconstruit au même tick, à la même vitesse, et l'horloge repart.
        assert publications == [(2, 2, 100.0, None, True)]
        _attendre(lambda: lire("/horloge")[1]["tick"] > 2)
        assert poster("/vitesse?jours_par_seconde=0")[1]["bataille"] is None
        (servie,) = lire("/guerres")[1]["batailles"]
        assert servie["etat"] == "finie" and [c_["bilan"] for c_ in servie["camps"]] == [
            c_["bilan"] for c_ in document["camps"]]
        assert lire("/bataille?id=0")[1]["issue"] == document["issue"]
        assert poster("/bataille/avancer?id=0&pas=1")[0] == 409


# --- L'IA lit les armées ennemies ---------------------------------------------------------

# Lancastre-Aquitaine (`ASSAILLANT`) et le pays de Valois-Orléans (`SECOURANT`) : ses vassaux tiennent `PLACE_SECOURUE` et
# `AUTRE_PLACE`, et la route de sa capitale à celle de l'assaillant passe par `PLACE_SECOURUE` puis `SUR_LA_ROUTE`.
ASSAILLANT, SECOURANT = "grande-31", "grande-32"
SA_CAPITALE, CAPITALE_ENNEMIE, PLACE_SECOURUE, SUR_LA_ROUTE, AUTRE_PLACE = 10316, 10176, 10250, 10248, 10247
# À portée de marche de la capitale ennemie, pas de la sienne.
LOIN_DE_CHEZ_ELLE = 10251


def _poser(monde, maison, hommes, cell_id, **champs):
    """Une armée de ces hommes posée là, sans levée : l'IA la lit, rien ne se conserve."""
    fiche = next(m for m in monde.maisons if m.id == maison)
    champs = {"debut": -1, "vivres_kg": VIVRES, "rang": 0} | champs
    armee = G.Armee(monde.armees_levees, maison, cell_id, champs.pop("rang"), ((fiche.cell_id, 0, hommes),),
                    champs.pop("vivres_kg"), champs.pop("debut"), **champs)
    monde.armees_levees += 1
    monde.armees = [*monde.armees, armee]
    return armee.identifiant


@pytest.fixture(scope="module")
def pret(depart):
    """`SECOURANT`, sa caserne achevée et son grenier plein, en guerre avec `ASSAILLANT` seul."""
    monde = _prete(depart, SECOURANT)
    monde.guerres = [G.Guerre(90, ASSAILLANT, SECOURANT, 0)]
    assert G.chemin(monde, SA_CAPITALE, CAPITALE_ENNEMIE) == (PLACE_SECOURUE, SUR_LA_ROUTE, 10242, CAPITALE_ENNEMIE)
    return monde


def _levee(monde):
    """La règle, la place et les hommes de la levée que l'IA propose, ou None."""
    propositions = _guerre_proposee(monde, SECOURANT, G.charger_regles())
    if not propositions:
        return None
    (levee,) = propositions
    raison = levee["raison"]
    return raison["regle"], raison["place"], raison["hommes"]


def _avec(pret, *armees):
    """Le monde prêt avec ces `(maison, hommes, cellule, assiège)`."""
    monde = copy.deepcopy(pret)
    for maison, hommes, cell_id, assiege in armees:
        _poser(monde, maison, hommes, cell_id, siege=cell_id if assiege else None)
    return monde


def _ennemis_au_rapport(pret, rapport):
    """Les hommes d'une armée ennemie contre qui la levée de `SECOURANT`, sans marche, vaut `rapport` fois."""
    regles, rg = B.charger_regles(), G.charger_regles()
    hommes = _levee(pret)[2]
    nous = R.force_d_une_levee(pret, SECOURANT, hommes, regles)
    eux = R.force_des_armees(_avec(pret, (ASSAILLANT, 1000, SA_CAPITALE, False)),
                             [G.Armee(0, ASSAILLANT, SA_CAPITALE, 0, ((0, 0, 1000),), 0.0, 0)], regles, rg) / 1000
    return round(nous / eux / rapport)


def test_l_ia_leve_pour_secourir_avant_de_prendre(pret):
    campagne = _levee(pret)
    assert campagne[:2] == ("campagne_contre_l_ennemi", CAPITALE_ENNEMIE)
    assiegee = _avec(pret, (ASSAILLANT, 500, PLACE_SECOURUE, True))
    regle, place, hommes = _levee(assiegee)
    assert (regle, place) == ("secours_d_une_place", PLACE_SECOURUE) and hommes >= campagne[2]
    assert _types(_guerre_proposee(assiegee, SECOURANT, G.charger_regles())) == ["lever_armee"]
    assert assiegee.cells[PLACE_SECOURUE].lieux[0].maitre != SECOURANT
    # Contre-épreuves : trop d'assiégeants, elle ne secourt pas ; une armée qui n'assiège pas ne se secourt pas.
    assert _levee(_avec(pret, (ASSAILLANT, 20000, PLACE_SECOURUE, True))) is None
    assert _levee(_avec(pret, (ASSAILLANT, 500, PLACE_SECOURUE, False))) == campagne


def test_la_capitale_assiegee_sort_une_levee_assez_forte_ou_aucune(pret):
    hommes = _ennemis_au_rapport(pret, 1.0)
    forte = _avec(pret, (ASSAILLANT, hommes, SA_CAPITALE, True))
    assert _levee(forte)[:2] == ("secours_d_une_place", SA_CAPITALE)
    for geste in _guerre_proposee(forte, SECOURANT, G.charger_regles()):
        recevoir_intention(forte, geste["intention"])
    engine.tick(forte, random.Random(0), forte.ticks_ecoules)
    (engagement,) = forte.batailles
    assert engagement.etat == "finie" and engagement.cell_id == SA_CAPITALE
    assert {camp.maison for camp in engagement.camps} == {ASSAILLANT, SECOURANT}
    # Entre `rapport_pour_livrer` et `rapport_pour_secourir`, elle se battrait mais les murs valent mieux.
    juste = _ennemis_au_rapport(pret, 0.75)
    assert _levee(_avec(pret, (ASSAILLANT, juste, SA_CAPITALE, True))) is None
    # Contre-épreuve : la même armée qui n'assiège pas n'arrête pas la levée.
    assert _levee(_avec(pret, (ASSAILLANT, juste, SA_CAPITALE, False)))[1] == CAPITALE_ENNEMIE


def test_une_place_au_bout_d_une_route_barree_n_est_pas_a_prendre(pret):
    campagne = _levee(pret)
    assert _levee(_avec(pret, (ASSAILLANT, 20000, SUR_LA_ROUTE, False))) is None
    assert _levee(_avec(pret, (ASSAILLANT, 500, SUR_LA_ROUTE, False))) == campagne
    # Une armée qui s'en va ne barre rien.
    partante = _avec(pret, (ASSAILLANT, 20000, SUR_LA_ROUTE, False))
    partante.armees = [replace(partante.armees[0], destination=(CAPITALE_ENNEMIE, 0), route=(10242, CAPITALE_ENNEMIE))]
    assert _levee(partante) == campagne
    # La suivante : une place ennemie plus proche, gardée par une armée trop forte, puis sans elle.
    deux = copy.deepcopy(pret)
    ecrire_maitre(deux.cells[AUTRE_PLACE].lieux[0], ASSAILLANT)
    assert _levee(deux)[1] == AUTRE_PLACE
    _poser(deux, ASSAILLANT, 20000, AUTRE_PLACE)
    assert _levee(deux)[1] == CAPITALE_ENNEMIE


def _gestes_des_armees(monde, maison=SECOURANT):
    return [(p["raison"]["regle"], p["intention"]["type"], p["intention"].get("cell"))
            for p in ia._propositions_des_armees(monde, _maison_ia(monde, maison), maison, G.charger_regles())]


def test_une_armee_en_campagne_se_detourne_pour_secourir(pret):
    monde = copy.deepcopy(pret)
    numero = _poser(monde, SECOURANT, 2000, SA_CAPITALE)
    G.marcher(monde, numero, CAPITALE_ENNEMIE, 0)
    assert _gestes_des_armees(monde) == []
    secours = [("secours_d_une_place", "marcher", PLACE_SECOURUE)]
    assiegee = copy.deepcopy(monde)
    _poser(assiegee, ASSAILLANT, 500, PLACE_SECOURUE, siege=PLACE_SECOURUE)
    assert _gestes_des_armees(assiegee) == secours
    # En route vers elle, ou assiégeant ailleurs, elle continue.
    G.marcher(assiegee, numero, PLACE_SECOURUE, 0)
    assert _gestes_des_armees(assiegee) == []
    G._remplacer(assiegee, replace(_armee(assiegee, numero), cell_id=CAPITALE_ENNEMIE, destination=None, route=(),
                                   siege=CAPITALE_ENNEMIE))
    assert _gestes_des_armees(assiegee) == []
    # Pour sa capitale seule elle lâche son siège.
    _poser(assiegee, ASSAILLANT, 500, SA_CAPITALE, siege=SA_CAPITALE)
    assert _gestes_des_armees(assiegee) == [("secours_d_une_place", "marcher", SA_CAPITALE)]
    # Contre-épreuve : trop faible pour les assiégeants, elle ne se détourne pas vers eux.
    faible = copy.deepcopy(monde)
    _poser(faible, ASSAILLANT, 20000, AUTRE_PLACE, siege=AUTRE_PLACE)
    assert _gestes_des_armees(faible) == []


def test_une_armee_en_campagne_ne_court_pas_secourir_hors_de_portee_de_sa_capitale(pret):
    regles = G.charger_regles()
    monde = copy.deepcopy(pret)
    _poser(monde, SECOURANT, 2000, CAPITALE_ENNEMIE)
    ecrire_maitre(monde.cells[LOIN_DE_CHEZ_ELLE].lieux[0], SECOURANT)
    _poser(monde, ASSAILLANT, 500, LOIN_DE_CHEZ_ELLE, siege=LOIN_DE_CHEZ_ELLE)
    assert LOIN_DE_CHEZ_ELLE in G.jours_de_marche(monde, CAPITALE_ENNEMIE, regles)
    assert LOIN_DE_CHEZ_ELLE not in G.jours_de_marche(monde, SA_CAPITALE, regles)
    assert _gestes_des_armees(monde) == [("place_ennemie", "assieger", None)]
    # Contre-épreuve : la même place à portée de sa capitale la détourne.
    proche = copy.deepcopy(pret)
    _poser(proche, SECOURANT, 2000, CAPITALE_ENNEMIE)
    _poser(proche, ASSAILLANT, 500, PLACE_SECOURUE, siege=PLACE_SECOURUE)
    assert _gestes_des_armees(proche) == [("secours_d_une_place", "marcher", PLACE_SECOURUE)]


def test_une_armee_en_marche_dont_la_route_se_barre_rebrousse(pret):
    monde = copy.deepcopy(pret)
    numero = _poser(monde, SECOURANT, 2000, SA_CAPITALE)
    G.marcher(monde, numero, CAPITALE_ENNEMIE, 0)
    barree, libre = (copy.deepcopy(monde) for _ in range(2))
    _poser(barree, ASSAILLANT, 20000, SUR_LA_ROUTE)
    _poser(libre, ASSAILLANT, 500, SUR_LA_ROUTE)
    assert _gestes_des_armees(barree) == [("sans_place_a_prendre", "renvoyer_armee", None)]
    assert _gestes_des_armees(libre) == []


@pytest.mark.parametrize("hommes, etat", [((1000, 700), "finie"), ((100, 1000), "derobee")])
def test_l_armee_vaincue_ou_derobee_rentre_des_le_lendemain(pret, hommes, etat):
    monde = _avec(pret, (SECOURANT, hommes[0], PLACE_SECOURUE, False), (ASSAILLANT, hommes[1], PLACE_SECOURUE, False))
    G.avancer(monde)
    (engagement,) = monde.batailles
    assert engagement.etat == etat
    perd = engagement.derobade if etat == "derobee" else 1 - engagement.issue["vainqueur"]
    perdant, gagnant = engagement.camps[perd].maison, engagement.camps[1 - perd].maison
    monde.ticks_ecoules += 1
    assert _gestes_des_armees(monde, perdant) == [("armee_battue", "renvoyer_armee", None)]
    assert "armee_battue" not in [regle for regle, _type, _cell in _gestes_des_armees(monde, gagnant)]
    # Contre-épreuve : sans l'engagement, elle ne rentre pas pour cela.
    monde.batailles = []
    assert "armee_battue" not in [regle for regle, _type, _cell in _gestes_des_armees(monde, perdant)]


# --- La preuve : les guerres de l'IA se tranchent par des batailles ---------------------------

GRENIERS_DE_LA_PREUVE = 1e7
JOURS_DES_GUERRES = 300
# Les guerres jouées à la fois, numérotées à la suite : une seule tiendrait à ses deux chefs et au sort d'une bataille.
GUERRES, LA_GUERRE = 12, 90


def _gens(monde):
    return (sum(l.population for cel in monde.cells.values() for l in cel.lieux)
            + sum(a.hommes for a in monde.armees) + monde.morts_des_armees)


def _armer(monde, maisons):
    """À chacune sa caserne achevée et du grain : ce que l'IA attend pour lever."""
    journees, sieges = batiments.charger_types()["caserne"].journees, {m.id: m.cell_id for m in monde.maisons}
    numero = max((b.identifiant for b in monde.batiments_de_province), default=-1) + 1
    monde.batiments_de_province = [*monde.batiments_de_province, *(
        batiments.BatimentDeProvince(numero + rang, "caserne", sieges[maison], maison, journees, journees, False, 0, 0)
        for rang, maison in enumerate(maisons))]
    monde.greniers = {**monde.greniers, **{
        maison: {**monde.greniers.get(maison, {}), NOURRITURE: GRENIERS_DE_LA_PREUVE} for maison in maisons}}


def _ennemies_de_force_egale(monde):
    """Les paires de pays dont chacun lèverait aujourd'hui contre l'autre, la force des deux levées telle que le capitaine
    la compte : `(rapport de la plus forte à l'autre, une, autre)`, les plus égales d'abord, chaque pays dans une seule."""
    essai, regles, rg = copy.copy(monde), B.charger_regles(), G.charger_regles()
    par_id = {m.id: m for m in monde.maisons}
    maisons = {ia._cle_du_grenier(m): m for m in toutes_les_maisons_de_l_ia(monde)}
    pays = [cle for cle in maisons if cle in par_id and par_id[cle].suzerain is None]
    _armer(essai, pays)

    def force(maison):
        gestes = ia._propositions_de_guerre(essai, maisons[maison], maison, rg, par_id)
        return R.force_d_une_levee(essai, maison, gestes[-1]["raison"]["hommes"], regles) if gestes else 0.0

    paires, retenues, prises = [], [], set()
    for une, autre in itertools.combinations(pays, 2):
        essai.guerres = [G.Guerre(LA_GUERRE, une, autre, monde.ticks_ecoules)]
        forces = force(une), force(autre)
        if all(forces):
            paires.append((max(forces) / min(forces), une, autre))
    for rapport, une, autre in sorted(paires):
        if not {une, autre} & prises:
            retenues.append((rapport, une, autre))
            prises |= {une, autre}
    return retenues


def _monter_les_guerres(depart):
    """Un mois du monde, puis `GUERRES` guerres ouvertes le même jour entre pays de force égale, à chacun sa caserne et du
    grain. Aucun geste n'est écrit. Rend le monde, son aléa, et numéro de guerre → les deux ennemies."""
    monde, rng = copy.deepcopy(depart), random.Random(0)
    for _ in range(c.FENETRE_FLUX_TICKS):
        engine.tick(monde, rng, monde.ticks_ecoules)
    paires = _ennemies_de_force_egale(monde)[:GUERRES]
    # Des forces qu'un secours et une bataille ne refusent pas, ou l'échantillon ne prouverait rien.
    assert len(paires) == GUERRES and paires[-1][0] <= 1 / G.charger_regles().ia_rapport_pour_secourir, paires
    guerres = {LA_GUERRE + rang: {une, autre} for rang, (_rapport, une, autre) in enumerate(paires)}
    _armer(monde, [maison for _rapport, *ennemies in paires for maison in ennemies])
    monde.guerres = [*monde.guerres, *(G.Guerre(LA_GUERRE + rang, une, autre, monde.ticks_ecoules)
                                       for rang, (_rapport, une, autre) in enumerate(paires))]
    return monde, rng, guerres


def _jouer_les_guerres(monde, rng):
    """L'IA et le tick, `JOURS_DES_GUERRES` jours ; les gestes reçus, et par matin : armée → la place qu'elle assiège."""
    maisons, releve, matins = toutes_les_maisons_de_l_ia(monde), [], {}
    for _ in range(JOURS_DES_GUERRES):
        matins[monde.ticks_ecoules] = {a.identifiant: a.siege for a in monde.armees}
        jauges.avant_le_tick(monde)
        ia.jouer_ia(monde, releve, maisons)
        engine.tick(monde, rng, monde.ticks_ecoules)
    return [e for e in releve if "refus" not in e], matins


def _rencontres(monde, guerres):
    """`(guerre, engagement, camp qui l'emporte, camp vaincu ou dérobé)` de chaque rencontre de ces guerres en rase campagne."""
    for numero, ennemies in guerres.items():
        for e in monde.batailles:
            if e.assaut is None and {camp.maison for camp in e.camps} == ennemies:
                perd = e.derobade if e.etat == "derobee" else 1 - e.issue["vainqueur"]
                yield numero, e, e.camps[1 - perd], e.camps[perd]


def _jours_de_guerre(monde, guerres):
    """Les jours que ces guerres ont duré en tout, jusqu'à aujourd'hui pour celles qui courent."""
    fins = {p["guerre"]["identifiant"]: p["tick"] for p in monde.paix}
    return sum(fins.get(numero, monde.ticks_ecoules) - (monde.ticks_ecoules - JOURS_DES_GUERRES) for numero in guerres)


@pytest.mark.longue
def test_une_guerre_de_l_ia_se_tranche_par_une_bataille(depart, monkeypatch):
    """Graine 0, IA seule : douze guerres à la fois, entre pays dont les levées se valent. Une sur trois au moins a sa bataille
    en rase campagne ; des places assiégées sont délivrées par qui vient à leur secours ; le vaincu lève son siège et rentre
    le lendemain, et sa défaite pèse au traité. Sans les rencontres, les mêmes guerres durent plus longtemps, et des places
    délivrées tombent."""
    monde, rng, guerres = _monter_les_guerres(depart)
    temoin, alea, controles = copy.deepcopy(monde), copy.deepcopy(rng), []

    def conserver(nom):
        vrai = getattr(G, nom)

        def controle(monde, *args, **kw):
            avant = _gens(monde)
            resultat = vrai(monde, *args, **kw)
            assert _gens(monde) == avant, (nom, monde.ticks_ecoules)
            controles.append(nom)
            return resultat
        monkeypatch.setattr(G, nom, controle)

    for nom in ("lever", "renvoyer", "avancer"):
        conserver(nom)
    releve, matins = _jouer_les_guerres(monde, rng)
    monkeypatch.undo()
    assert {"lever", "renvoyer", "avancer"} <= set(controles)
    rencontres = list(_rencontres(monde, guerres))
    livrees = [r for r in rencontres if r[1].etat == "finie"]
    # Deux capitaines commandent. Le vaincu lève son siège le jour même ; ce qui reste de lui rentre le lendemain.
    rentrees = {(e["tick"], e["intention"]["armee"]) for e in releve if e["intention"]["type"] == "renvoyer_armee"}
    for _numero, e, _vainqueur, vaincu in rencontres:
        assert [camp.commande for camp in e.camps] == ["capitaine", "capitaine"]
        restent = {a: siege for a, siege in matins.get(e.tick + 1, {}).items() if a in vaincu.armees}
        assert all(siege is None and (e.tick + 1, a) in rentrees for a, siege in restent.items()), (e.tick, restent)
    # Une place assiégée le matin est délivrée quand celle qui avait levé ou marché pour la secourir l'emporte.
    secours = {}
    for geste in releve:
        if geste["raison"]["regle"] == "secours_d_une_place":
            secours.setdefault((geste["intention"]["maison"], geste["raison"]["place"]), geste["tick"])
    delivrees = {(numero, e.cell_id) for numero, e, vainqueur, vaincu in livrees
                 if any(matins[e.tick].get(a) == e.cell_id for a in vaincu.armees)
                 and secours.get((vainqueur.maison, e.cell_id), math.inf) <= e.tick}
    # Dans tout geste de paix qui suit, le vaincu compte sa défaite.
    traites, par_traite = set(), {p["guerre"]["identifiant"] for p in monde.paix if p["issue"] == "traite"}
    for numero, e, vainqueur, vaincu in livrees:
        pesees = [g["raison"]["raisons"] for g in releve if g["intention"]["type"] in ("proposer_paix", "accepter_paix")
                  and g["tick"] > e.tick
                  and (g["intention"]["maison"], g["raison"]["cible"]) == (vaincu.maison, vainqueur.maison)]
        assert all(any(r["regle"] == "batailles_perdues" and r["points"] > 0 for r in raisons) for raisons in pesees)
        if pesees and numero in par_traite:
            traites.add(numero)
    tranchees, jours = {numero for numero, *_reste in livrees}, _jours_de_guerre(monde, guerres)
    print(f"{GUERRES} guerres, {jours} jours en tout : {len(tranchees)} ont leur bataille, {len(traites)} un traité où une "
          f"défaite pèse ; {len(rencontres)} rencontres, places délivrées : {sorted(delivrees)}", flush=True)
    assert len(tranchees) >= GUERRES / 3 and len(traites) >= GUERRES / 4 and len(delivrees) >= GUERRES / 6
    # Contre-épreuve : les mêmes guerres où nulle armée n'en rencontre une autre.
    monkeypatch.setattr(R, "chercher", lambda *args: None)
    _jouer_les_guerres(temoin, alea)
    assert all(e.assaut is not None for e in temoin.batailles)
    assert _jours_de_guerre(temoin, guerres) > jours
    assert {place for _numero, place in delivrees} & {prise["cell_id"] for prise in temoin.prises}


# --- La preuve chronométrée -------------------------------------------------------------------

def _jours_de_bataille(rencontres_chaque_jour=True):
    """Les durées des jours entiers du service avec l'IA, après le rodage ; `rencontres_chaque_jour` : deux armées
    de mille hommes, de deux seigneurs sans suzerain que l'IA ne mène pas, posées face à face avant chaque jour, dans
    une guerre ouverte le matin même : une guerre où des batailles se sont perdues, l'IA la solde par une paix,
    entre ces maisons aussi."""
    import gc
    from sim import service
    from sim.tests.mesure_du_tick import MESURES, RODAGE
    durees = []
    serveur = service.ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True)
    service.regler_le_ramasse_miettes()
    try:
        monde = serveur.world
        posees, guerre = [], None
        for numero in range(RODAGE + MESURES):
            jour = monde.ticks_ecoules
            if rencontres_chaque_jour:
                for identifiant in posees:
                    if _armee(monde, identifiant) is not None:
                        G._dissoudre(monde, _armee(monde, identifiant))
                monde.propositions = [p for p in monde.propositions if p.guerre != guerre]
                monde.guerres = [g for g in monde.guerres if g.identifiant != guerre]
                # Des numéros espacés : une déclaration, qui prend le dernier plus un, n'en reprend aucun.
                guerre = LA_GUERRE * (numero + 1)
                monde.guerres = [*monde.guerres, G.Guerre(guerre, *BELLIGERANTS, jour)]
                posees = [_lever(monde, maison, 1000, CHEZ_FLORENCE) for maison in BELLIGERANTS]
            serveur.jouer_un_tick()
            if rencontres_chaque_jour:
                assert any(e.tick == jour and e.etat == "finie" and e.cell_id == CHEZ_FLORENCE[0]
                           for e in monde.batailles), f"aucune bataille au jour {jour}"
            if numero >= RODAGE:
                durees.append(serveur.etat_publie.duree_dernier_jour_ms)
    finally:
        serveur.server_close()
        gc.unfreeze()
    return durees


@pytest.mark.chronometre
def test_un_jour_de_bataille_tient_le_budget(monkeypatch):
    """Le jour entier du service, IA et publication comprises, avec une bataille de mille contre mille, rapporté à
    la vitesse du PC : le jour nu se mesure avant et après, sur la même machine."""
    from sim.service import BUDGET_TICK_MS
    from sim.tests.mesure_du_tick import rapport_au_pc

    avant = rapport_au_pc()
    durees, sans = _jours_de_bataille(), _jours_de_bataille(False)
    lenteur = (avant + rapport_au_pc()) / 2

    def controler(durees):
        assert statistics.median(durees) / lenteur < BUDGET_TICK_MS

    for nom, valeurs in (("avec bataille", durees), ("sans bataille", sans)):
        mediane = statistics.median(valeurs)
        print(f"jour {nom} : médiane={mediane:.2f} ms, {mediane / lenteur:.2f} ms sur le PC "
              f"(machine {lenteur:.2f} fois plus lente), budget={BUDGET_TICK_MS} ms", flush=True)
    controler(durees)
    # Contre-épreuve : un budget entier de retard dans les rencontres, à la vitesse de la machine, ne passe pas.
    vrai = R.chercher

    def lente(*args):
        time.sleep(BUDGET_TICK_MS * lenteur / 1000)
        return vrai(*args)

    monkeypatch.setattr(R, "chercher", lente)
    with pytest.raises(AssertionError):
        controler(_jours_de_bataille())
