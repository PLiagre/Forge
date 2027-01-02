"""Ce qu'on lit des marchandises (`sim/marchandises.py`) : le prix d'un pays, d'où un bien arrive, ce qui le retient.

Une vue : elle ne change rien au monde, et chacun de ses nombres se retrouve dans le marché et chez les marchands.
"""
import copy
import math

import pytest

from sim import batiments as BA, biens as B, guerre as G, marchandises as MS, negoce as N
from sim.world import World

SAVOIE, BOURGOGNE, FRANCE, GENES = "grande-12", "grande-27", "grande-3", "institution-16"
CHAMBERY, TERRE_DE_GENEVE, AOSTE, SALINS, TURIN = 10433, 10434, 10444, 10432, 10446


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def rang():
    return B.charger_regles().rang


@pytest.fixture(scope="module")
def lu(depart):
    return MS.Marchandises(depart)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


def test_un_monde_construit_a_la_main_n_a_pas_de_marchandises():
    assert MS.marchandises_du_monde(World(cells={}, adjacency=[])) is None


def test_le_prix_d_un_pays_est_celui_que_ses_gens_paient(depart, lu, rang):
    k, provinces = rang["sel"], lu.provinces[SAVOIE]
    assert provinces == [CHAMBERY, TERRE_DE_GENEVE, AOSTE]
    prix, habituel = lu.prix_du_pays(SAVOIE, k)
    payes = [depart.biens.etals[cid].prix[k] for cid in provinces]
    assert min(payes) < prix < max(payes) and habituel == pytest.approx(prix) and lu.cherte(SAVOIE, k) == pytest.approx(1)
    assert lu.prix_du_pays("personne", k) == (0.0, 0.0) and lu.cherte("personne", k) == 1.0


def test_un_bien_qui_rencherit_est_cher_au_regard_de_l_habitude(monde, rang):
    for cid in (CHAMBERY, TERRE_DE_GENEVE, AOSTE):
        monde.biens.etals[cid].prix[rang["sel"]] *= 2
    assert MS.Marchandises(monde).cherte(SAVOIE, rang["sel"]) == pytest.approx(2)


def test_ce_qui_passe_la_frontiere_se_compte_chez_les_deux_voisins(depart, lu, rang):
    """Ce que la Savoie achète à la Bourgogne est ce que la Bourgogne lui vend ; le tout est ce que les marchands ont porté."""
    k = rang["sel"]
    ici, la_bas = lu.echanges(SAVOIE)[k][BOURGOGNE], lu.echanges(BOURGOGNE)[k][SAVOIE]
    assert (ici.kg_entres, ici.florins_entres) == (la_bas.kg_sortis, la_bas.florins_sortis) and ici.kg_entres > 10_000
    assert (ici.kg_sortis, ici.florins_sortis) == (la_bas.kg_entres, la_bas.florins_entres)
    tenants = lu.jour.tenants
    poids = math.fsum(abs(trafic.kilos.get(k, 0.0)) for (de, a), trafic in depart.negoce.trafics.items()
                      if {tenants[de], tenants[a]} == {SAVOIE, BOURGOGNE})
    assert ici.kg_entres + ici.kg_sortis == pytest.approx(poids)
    # Ce que valent toutes les marchandises est ce que les marchands en ont compté.
    valeur = math.fsum(florins for (de, a), trafic in depart.negoce.trafics.items() if {tenants[de], tenants[a]} == {SAVOIE, BOURGOGNE} for florins in trafic.florins)
    assert valeur > 1000 and math.fsum(voisins[BOURGOGNE].florins_entres + voisins[BOURGOGNE].florins_sortis
                                       for voisins in lu.echanges(SAVOIE).values() if BOURGOGNE in voisins) == pytest.approx(valeur)
    assert SAVOIE not in {pays for voisins in lu.echanges(SAVOIE).values() for pays in voisins}


def test_le_sel_de_chambery_vient_de_salins_et_ses_epices_de_genes(lu, rang):
    sel, epices = lu.provenance(CHAMBERY, rang["sel"]), lu.provenance(CHAMBERY, rang["epices"])
    assert sel[0] == SALINS and sel[-1] == CHAMBERY and len(sel) == len(set(sel))
    assert len(epices) > 3 and lu.jour.tenants[epices[0]] not in (SAVOIE, FRANCE) and epices[-1] == CHAMBERY
    # Chaque étape a bien reçu de la précédente.
    for avant, apres in zip(epices, epices[1:]):
        assert lu.recus(apres, rang["epices"])[avant] == max(lu.recus(apres, rang["epices"]).values())
    assert lu.provenance(SALINS, rang["sel"]) == [SALINS]


def test_ce_qu_une_province_fait_et_use_est_son_dernier_mois(depart, lu, rang):
    mois = depart.biens.etals[CHAMBERY].mois
    k = rang["fromages"]
    assert lu.produits(CHAMBERY, k) == mois.produits[k] > lu.uses(CHAMBERY, k) > 0
    depart.biens.etals[AOSTE].mois, garde = None, depart.biens.etals[AOSTE].mois
    try:
        assert lu.produits(AOSTE, k) == lu.uses(AOSTE, k) == 0.0
    finally:
        depart.biens.etals[AOSTE].mois = garde


# --- Ce qui retient un bien -------------------------------------------------------------------------

def _cher_en_savoie(monde, k):
    """Le bien manque en Savoie : la route paierait de partout."""
    for cid in (CHAMBERY, TERRE_DE_GENEVE, AOSTE):
        monde.biens.etals[cid].prix[k] *= 4


def test_une_sortie_interdite_est_le_frein_qu_on_nomme(monde, rang):
    k = rang["sel"]
    _cher_en_savoie(monde, k)
    assert not [f for f in MS.Marchandises(monde).freins(SAVOIE, k) if f.pays == BOURGOGNE]
    N.regler_la_sortie(monde, BOURGOGNE, "sel", N.INTERDITE, SAVOIE)
    (frein,) = [f for f in MS.Marchandises(monde).freins(SAVOIE, k) if f.pays == BOURGOGNE]
    assert frein.sorte == MS.INTERDITE and frein.florins > 0
    # La gabelle du roi de France en est un autre, d'une autre sorte, et de toujours : le neuf se nomme d'abord.
    freins = MS.Marchandises(monde).freins(SAVOIE, k)
    (de_toujours,) = [f for f in freins if f.pays == FRANCE]
    assert de_toujours.sorte == MS.TAXEE and de_toujours.ancien and not frein.ancien and freins[0] == frein
    # Après vingt mois, on s'est fait au prix de la sortie interdite aussi.
    monde.ticks_ecoules += 601
    assert all(f.ancien for f in MS.Marchandises(monde).freins(SAVOIE, k))


def test_une_guerre_et_un_siege_retiennent_aussi(monde, rang, monkeypatch):
    k = rang["sel"]
    _cher_en_savoie(monde, k)
    monde.guerres = [G.Guerre(1, BOURGOGNE, SAVOIE, 0)]
    assert MS.EN_GUERRE in {f.sorte for f in MS.Marchandises(monde).freins(SAVOIE, k) if f.pays == BOURGOGNE}
    monde.guerres = []
    monkeypatch.setattr(G, "places_assiegees", lambda _monde: {SALINS})
    assert MS.FERMEE in {f.sorte for f in MS.Marchandises(monde).freins(SAVOIE, k) if f.pays == BOURGOGNE}


def test_un_bien_bon_marche_chez_soi_n_a_pas_de_frein(monde, rang):
    k = rang["fromages"]
    for cid in (CHAMBERY, TERRE_DE_GENEVE, AOSTE):
        monde.biens.etals[cid].prix[k] /= 4
    N.regler_la_sortie(monde, BOURGOGNE, "fromages", N.INTERDITE)
    assert MS.Marchandises(monde).freins(SAVOIE, k) == []


# --- Ce qu'une spécialité rapporte ------------------------------------------------------------------------

def test_le_rapport_d_une_specialite_suit_le_prix_de_son_bien(monde, rang):
    saline = BA.charger_types()["saline"]
    avant = MS.Marchandises(monde).rapport(CHAMBERY, saline)
    assert avant.k == rang["sel"] and avant.kilos > 100_000 and avant.florins > 0
    monde.biens.etals[CHAMBERY].prix[rang["sel"]] *= 2
    apres = MS.Marchandises(monde).rapport(CHAMBERY, saline)
    assert apres.florins > 2 * avant.florins
    # Un bâtiment qui ne fait aucun bien n'a pas de rapport.
    assert MS.Marchandises(monde).rapport(CHAMBERY, BA.charger_types()["halle"]) is None


def test_un_bien_se_vend_ou_la_route_le_paie_le_mieux(monde, rang):
    k = rang["fromages"]
    monde.biens.etals[TERRE_DE_GENEVE].prix[k] *= 10
    assert MS.Marchandises(monde).debouche(CHAMBERY, k) == TERRE_DE_GENEVE
    for etal in monde.biens.etals.values():
        etal.prix[k] = 0.03
    assert MS.Marchandises(monde).debouche(CHAMBERY, k) == CHAMBERY
