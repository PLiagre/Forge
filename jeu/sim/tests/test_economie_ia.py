"""L'économie de l'IA (`sim/economie_ia.py`) : les mêmes gestes que le joueur, chacun avec sa raison.

- Son grenier, son péage, ses foires, ses dettes et ses terres : ce qui la fait agir, et ce qui l'en retient.
- La vente d'un prince sans héritier, du premier mot aux pièces.
- Un an du monde livré : chaque geste se dépose, et le joueur reste seul maître chez lui.
"""
from collections import Counter
import copy
import random
from unittest import mock

import pytest

from sim import dette as DE, diplomatie as D, economie_ia as E, engine, foncier as F, gestes_d_economie as GE, guerre as G
from sim import ia as IA, intentions as I, jauges as J, marche as MA, monnaie as MO, negoce as N
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.tests.test_foncier import EN_1401, TERRE_DE_GENEVE, _aimer, _donner, _ecart
from sim.world import World

SAVOIE, FRANCE, BOURGOGNE, GENEVE, MILAN = "grande-12", "grande-3", "grande-27", "grande-71", "grande-10"
CHAMBERY = 10433


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 60
    J.avant_le_tick(monde)
    # Un mois ordinaire est clos : ce que sa cour a dépensé dit ce que lui coûte un mois.
    monde.monnaie.comptes[SAVOIE] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: 2000.0, MO.COUR: -1000.0}}
    return monde


def _bureau(monde, maison=SAVOIE, joueur=None):
    return E._Bureau(D.Lecture(monde), maison, joueur, MO.charger_regles())


def _mois(monde, maison, sujet):
    """Avance au mois où ce pays pense à ce sujet."""
    while not _bureau(monde, maison).mois_de(sujet):
        monde.ticks_ecoules += 30
    return _bureau(monde, maison)


def _depenses(monde, maison):
    return MO.depenses_courantes(monde, maison, MO.charger_regles())


def _tresor(monde, maison, mois):
    _donner(monde, maison, mois * _depenses(monde, maison))


def _depose(monde, geste):
    """Le geste de l'IA, déposé par le chemin du joueur."""
    assert geste is not None
    intention, raison = geste
    I.recevoir_intention(monde, intention).appliquer(monde)
    monde.intentions_en_attente = []
    return raison["regle"]


# --- Son grenier ---------------------------------------------------------------------------

def _grenier(monde, mois):
    monde.greniers[SAVOIE][MA._constantes.MARCHANDISE_NOURRITURE] = mois * MA.pain_du_mois_kg(monde, SAVOIE)


@pytest.mark.parametrize("cas, attendu", [
    ({"pain": 5, "tresor": 1}, ("vendre", "elle_vend_son_grain_faute_de_pieces")),
    ({"pain": 5, "tresor": 10, "prix": 30.0}, ("vendre_le_surplus", "elle_vend_son_grain_cher")),
    ({"pain": 0.2, "tresor": 30}, ("acheter", "elle_remplit_son_grenier")),
    ({"pain": 0.2, "tresor": 4}, None), ({"pain": 5, "tresor": 10}, None),
    ({"pain": 5, "tresor": 10, "avant": "vendre"}, ("garder", "elle_garde_son_grain"))])
def test_elle_regle_son_grenier_sur_son_tresor_son_pain_et_le_prix(monde, cas, attendu):
    _grenier(monde, cas["pain"])
    _tresor(monde, SAVOIE, cas["tresor"])
    monde.marche.prix[CHAMBERY] = cas.get("prix", 10.0)
    if "avant" in cas:
        monde.marche.ordres = {SAVOIE: cas["avant"]}
    geste = E._regler_le_grain(_bureau(monde))
    assert (geste and (geste[0]["ordre"], geste[1]["regle"])) == attendu
    if geste:
        _depose(monde, geste)
        assert E._regler_le_grain(_bureau(monde)) is None


# --- Ses dettes --------------------------------------------------------------------------------

def _en_guerre(monde):
    monde.guerres = [G.Guerre(1, MILAN, SAVOIE, 10)]


def test_une_guerre_qui_vide_son_tresor_la_fait_emprunter_puis_refondre_sa_monnaie(monde, monkeypatch):
    _tresor(monde, SAVOIE, 1)
    assert E._trouver_des_pieces(_bureau(monde)) is None, "en paix, elle n'emprunte pas"
    _en_guerre(monde)
    geste = E._trouver_des_pieces(_bureau(monde))
    assert _depose(monde, geste) == "elle_emprunte_pour_sa_guerre" and DE.prets_de(monde, SAVOIE)
    assert geste[0]["florins"] <= DE.charger_regles()["ia"]["mois_a_tenir"] * _depenses(monde, SAVOIE)
    monkeypatch.setattr(DE, "offres", lambda *a: [])
    assert _depose(monde, E._trouver_des_pieces(_bureau(monde))) == "elle_affaiblit_sa_monnaie"
    assert E._trouver_des_pieces(_bureau(monde)) is None, "sa monnaie ne se refond pas deux fois"


def test_elle_rend_son_pret_le_plus_cher_quand_il_lui_reste_de_quoi_tenir(monde):
    monde.dettes.prets = [DE.Pret(0, SAVOIE, 10424, 3000.0, 0.08, 0, 4000), DE.Pret(1, SAVOIE, 10424, 2000.0, 0.12, 0, 4000)]
    garde = DE.charger_regles()["ia"]["mois_apres_avoir_rendu"] * _depenses(monde, SAVOIE)
    _donner(monde, SAVOIE, garde + 1000)
    assert E._rendre(_bureau(monde)) is None
    _donner(monde, SAVOIE, garde + 2500)
    geste = E._rendre(_bureau(monde))
    assert geste[0]["pret"] == 1 and _depose(monde, geste) == "elle_rend_un_pret"
    assert [p.identifiant for p in DE.prets_de(monde, SAVOIE)] == [0]


# --- Son négoce -----------------------------------------------------------------------------------

def test_elle_choisit_le_peage_qui_rapporte_sans_facher_ses_gens(monde):
    _tresor(monde, SAVOIE, 10)
    monde.negoce.peages = {SAVOIE: "franchise"}
    geste = E._regler_le_peage(_mois(monde, SAVOIE, "peage"))
    niveaux, prevision = N.charger_regles().niveaux, N.Prevision(monde, SAVOIE).niveaux
    choisi = geste[0]["niveau"]
    permis = {id_: florins for id_, (florins, _entrent) in prevision.items() if niveaux[id_].concorde >= 0}
    assert permis[choisi] == max(permis.values()) and _depose(monde, geste) == "elle_regle_son_peage"
    assert E._regler_le_peage(_bureau(monde)) is None
    # À court, elle prend ce qui rapporte le plus, quoi qu'en pensent ses gens ; pas si le pays se défait déjà.
    _tresor(monde, SAVOIE, 0.5)
    monkey = {id_: (1000.0 * (rang + 1) ** 2, 5) for rang, id_ in enumerate(sorted(niveaux, key=lambda n: niveaux[n].part))}
    plus_lourd = max(niveaux.values(), key=lambda n: n.part).id
    with mock.patch.object(N.Prevision, "niveaux", monkey):
        assert E._regler_le_peage(_bureau(monde))[0]["niveau"] == plus_lourd
        monde.jauges = {**monde.jauges, SAVOIE: J.etat(monde, SAVOIE, J.charger_regles()) | {"concorde": -2}}
        geste = E._regler_le_peage(_bureau(monde))
        assert geste is None or niveaux[geste[0]["niveau"]].concorde >= 0


def test_elle_ouvre_une_foire_quand_ses_peages_la_remboursent(monde, monkeypatch):
    regles = N.charger_regles()
    _donner(monde, SAVOIE, 100_000)
    bureau = _mois(monde, SAVOIE, "foire")
    assez = regles.foires["ouverture_florins"] / regles.ia["annees_pour_une_foire"] / 12 + regles.foires["par_mois_florins"]
    monkeypatch.setattr(N.Prevision, "foire", lambda self, cid: (assez - 1, 100.0, 2))
    assert E._ouvrir_une_foire(bureau) is None
    monkeypatch.setattr(N.Prevision, "foire", lambda self, cid: (assez + 1, 100.0, 2))
    geste = E._ouvrir_une_foire(bureau)
    assert _depose(monde, geste) == "elle_ouvre_une_foire" and geste[0]["cell"] in monde.negoce.foires
    _tresor(monde, SAVOIE, 2)
    assert E._ouvrir_une_foire(_bureau(monde)) is None


# --- Ses terres ---------------------------------------------------------------------------------------

def test_elle_achete_la_terre_d_un_voisin_melee_aux_siennes(monde):
    _donner(monde, SAVOIE, 400_000)
    _aimer(monde, GENEVE, SAVOIE, 60)
    monde.dettes.prets = [DE.Pret(0, GENEVE, 10424, 1000.0, 0.08, 0, 4000)]  # Genève a besoin de pièces
    geste = E._acheter_une_terre(_mois(monde, SAVOIE, "terre"))
    assert geste[0]["cible"] == GENEVE and geste[0]["cell"] == TERRE_DE_GENEVE
    assert _depose(monde, geste) == "elle_achete_une_terre"
    assert E._acheter_une_terre(_bureau(monde)) is None, "un marché attend déjà"
    _donner(monde, SAVOIE, 100)
    monde.demandes = []
    assert E._acheter_une_terre(_bureau(monde)) is None


def test_un_pays_en_guerre_et_a_court_engage_la_moindre_de_ses_terres(monde):
    _tresor(monde, SAVOIE, 0.5)
    assert E._chercher_un_acheteur(_bureau(monde)) is None
    _en_guerre(monde)
    _donner(monde, BOURGOGNE, 800_000)
    _donner(monde, FRANCE, 2_000_000)
    geste = E._chercher_un_acheteur(_bureau(monde))
    assert geste is not None and geste[0]["rachat"] and geste[1]["regle"] == "elle_engage_une_terre"
    _depose(monde, geste)
    assert monde.demandes[-1].terre["rachat"]


def test_elle_reprend_sa_terre_engagee_quand_son_tresor_le_permet(monde):
    lecture = D.Lecture(monde)
    cid = 10444
    rangs = tuple(lieu.rang for lieu in monde.cells[cid].lieux if lieu.maitre == "plausible-10444-0")[-1:]
    G.transmettre(monde, cid, "plausible-10444-0", MILAN, rangs)
    monde.foncier.gages = [F.Gage(0, cid, rangs, SAVOIE, MILAN, 5000, 0, 9000)]
    _tresor(monde, SAVOIE, 2)
    assert E._reprendre_une_terre(_bureau(monde)) is None and lecture is not None
    _donner(monde, SAVOIE, 5000 + 7 * _depenses(monde, SAVOIE))
    assert _depose(monde, E._reprendre_une_terre(_bureau(monde))) == "elle_reprend_une_terre"
    assert {monde.cells[cid].lieux[rang].maitre for rang in rangs} == {SAVOIE} and not monde.foncier.gages


def _vendre_geneve(monde, jours, joueur=None):
    """Tant de jours où l'IA décide et répond, sans le reste du monde ; rend les gestes, dans l'ordre."""
    maisons, gestes = toutes_les_maisons_de_l_ia(monde), []
    monde.maison_du_joueur = joueur
    for _ in range(jours):
        for geste in E.decider(D.Lecture(monde), maisons, joueur, True):
            I.recevoir_intention(monde, geste["intention"]).appliquer(monde)
            monde.intentions_en_attente = []
            gestes.append((geste["intention"]["maison"], geste["intention"]["type"], geste["raison"]["regle"]))
        monde.ticks_ecoules += 1
        MO.avancer(monde)
        D.avancer(monde)
    return gestes


def test_geneve_sans_heritier_se_vend_a_la_savoie_qui_emprunte_pour_la_payer(monde):
    """Le fait de 1401 : le comte cherche un acheteur. Que ce soit la Savoie tient à ce qu'elle en donne, pas à un nom."""
    monde.ticks_ecoules = EN_1401
    _donner(monde, SAVOIE, 21_000)
    gestes = _vendre_geneve(monde, 80)
    a_qui = [q for q, type_, _regle in gestes if type_ == "vendre_une_terre"]
    assert a_qui == [GENEVE] and "elle_vend_faute_d_heritier" in {regle for _q, _t, regle in gestes}
    assert monde.demandes[0].a == SAVOIE and (SAVOIE, "repondre_a_une_demande", "le_prix_lui_va") in gestes
    vente, = monde.foncier.ventes
    assert (vente["de"], vente["a"], vente["gage"]) == (GENEVE, SAVOIE, None)
    if vente["florins"] > 21_000:
        assert (SAVOIE, "emprunter", "elle_emprunte_pour_une_terre") in gestes and DE.prets_de(monde, SAVOIE)
    assert abs(_ecart(monde)) < 1e-3


def test_la_savoie_ruinee_geneve_va_a_un_autre(monde):
    monde.ticks_ecoules = EN_1401
    _donner(monde, SAVOIE, 0)
    monde.dettes.banqueroutes = {SAVOIE: 300}
    _donner(monde, BOURGOGNE, 300_000)
    _vendre_geneve(monde, 80)
    vente, = monde.foncier.ventes
    assert vente["de"] == GENEVE and vente["a"] != SAVOIE


def test_le_joueur_decide_seul_de_ses_marches(monde):
    monde.ticks_ecoules = EN_1401
    _donner(monde, SAVOIE, 21_000)
    gestes = _vendre_geneve(monde, 80, joueur=SAVOIE)
    assert SAVOIE not in {maison for maison, _type, _regle in gestes}
    assert not monde.foncier.ventes and [d.a for d in monde.demandes if d.etat == D.EN_ATTENTE] == [SAVOIE]


# --- Un trésor ne paie pas deux fois -------------------------------------------------------------------------

CHANTIER = {"type": I.TYPE_BATIR_DANS_UNE_PROVINCE, "maison": SAVOIE, "cell": CHAMBERY, "nature": "marche"}


def test_ce_que_ses_gestes_prendront_est_ce_que_leur_depot_engage(monde):
    _donner(monde, SAVOIE, 100_000)
    _grenier(monde, 12)
    gestes = [CHANTIER, {"type": I.TYPE_ENVOYER_UN_CADEAU, "maison": SAVOIE, "cible": GENEVE},
              {"type": GE.TENIR_UNE_FOIRE, "maison": SAVOIE, "cell": CHAMBERY, "ouvre": True},
              {"type": I.TYPE_FIXER_IMPOT, "maison": SAVOIE, "niveau": "leger"}]
    prises = [I.pieces_prises(monde, [{"intention": geste}]) for geste in gestes]
    assert [bool(p.get(SAVOIE)) for p in prises] == [True, True, True, False]
    ensemble = I.pieces_prises(monde, [{"intention": geste} for geste in gestes])
    for geste in gestes:
        I.recevoir_intention(monde, geste)
    assert ensemble == I.pieces_engagees(monde) == {SAVOIE: sum(p.get(SAVOIE, 0) for p in prises)}


def test_un_chantier_du_jour_prend_ses_pieces_avant_la_foire(monde, monkeypatch):
    while not IA._jour_de_la_part(SAVOIE, monde.ticks_ecoules):
        monde.ticks_ecoules += 1
    _mois(monde, SAVOIE, "foire")
    monkeypatch.setattr(N.Prevision, "foire", lambda self, cid: (1e6, 100.0, 2))
    _donner(monde, SAVOIE, N.charger_regles().foires["ouverture_florins"]
            + MO.charger_regles().ia["mois_de_reserve"] * _depenses(monde, SAVOIE))

    def foires(propositions):
        gestes = E.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), None, True, propositions)
        return [g for g in gestes if g["intention"]["maison"] == SAVOIE and g["intention"]["type"] == GE.TENIR_UNE_FOIRE]

    assert foires([]) and not foires([{"intention": CHANTIER}])


# --- Un an du monde livré ----------------------------------------------------------------------------------

@pytest.mark.longue
def test_en_un_an_chaque_geste_d_argent_se_depose_et_aucune_piece_ne_nait(depart):
    monde, releve, rng = copy.deepcopy(depart), [], random.Random(0)
    monde.maison_du_joueur = SAVOIE
    maisons = toutes_les_maisons_de_l_ia(monde)
    for _ in range(365):
        J.avant_le_tick(monde)
        IA.jouer_ia(monde, releve, maisons)
        engine.tick(monde, rng, monde.ticks_ecoules)
    argent = [e for e in releve if e["intention"]["type"] in GE.CHAMPS]
    sortes = Counter(e["intention"]["type"] for e in argent)
    # Son péage de coutume est celui qui rapporte le plus sans fâcher ses gens : elle n'en change qu'à court.
    assert sortes[GE.TENIR_UNE_FOIRE] and sortes[GE.REGLER_LE_GRAIN], sortes
    assert not [e for e in argent if "refus" in e] and not [e for e in argent if e["intention"]["maison"] == SAVOIE]
    assert abs(_ecart(monde)) < 1 and monde.negoce.foires
