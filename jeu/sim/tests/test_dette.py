"""Les dettes des princes et la monnaie affaiblie (`sim/dette.py`, `data/dette.toml`).

- Le crédit : ce que les recettes, le Renom, les dettes et la monnaie permettent d'emprunter, et à quel intérêt.
- Le prêt : ses pièces quittent une bourse, voyagent, coûtent un intérêt chaque mois et se rendent ; aucune ne naît.
- L'échéance et la banqueroute : ce que coûte de ne pas payer.
- La monnaie affaiblie : une part de chaque bourse au trésor, contre du Renom, de la Concorde et des marchands.
"""
import copy
from dataclasses import replace
import math
import tomllib

import pytest

import sim.constants as c
from sim import dette as DE, diplomatie as D, guerre as G, intentions as I, jauges as J, monnaie as MO, negoce as N
from sim.world import World

SAVOIE, FRANCE, MILAN = "grande-12", "grande-3", "grande-10"
CHAMBERY = 10433


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return DE.charger_regles()


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 60
    J.avant_le_tick(monde)
    return monde


def _document():
    with open(DE._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _ecart(monde):
    etat = monde.monnaie
    return MO.total(etat) - (etat.depart + etat.frappe - etat.perdu - etat.en_orient)


def _jauge(monde, maison, reserve):
    return J.etat(monde, maison, J.charger_regles())[reserve]


def _poser_la_jauge(monde, maison, reserve, valeur):
    monde.jauges = {**monde.jauges, maison: {**J.etat(monde, maison, J.charger_regles()), reserve: valeur}}


def _deposer(monde, **intention):
    I.recevoir_intention(monde, intention).appliquer(monde)
    monde.intentions_en_attente = []


def _refus(monde, **intention) -> str:
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, intention)
    return str(refus.value)


def _offre(monde, maison=SAVOIE):
    offres = DE.offres(monde, D.Lecture(monde), maison)
    assert offres, "aucun banquier ne prête : échantillon vide"
    return offres[0]


def _emprunter(monde, maison=SAVOIE, florins=None):
    cid, offerts = _offre(monde, maison)
    _deposer(monde, type="emprunter", maison=maison, cell=cid, florins=offerts if florins is None else florins)
    return DE.prets_de(monde, maison)[-1]


def _vider(monde, maison):
    """Son trésor fond : ses pièces s'usent, le compte du monde le dit."""
    monde.monnaie.perdu += MO.tresor_de(monde, maison)
    monde.monnaie.tresors[maison] = 0.0


# --- Les données ------------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("credit", "interet"), 1.5, "credit.interet"), (("credit", "mois_de_recettes"), True, "mois_de_recettes"),
    (("pret", "banqueroute_renom"), 5, "banqueroute_renom"), (("monnaie", "part_des_bourses"), -0.1, "part_des_bourses"),
    (("banquiers", "places"), ["atlantide"], "atlantide"), (("usure",), {}, "sections")])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    DE.lire_regles(document)
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(DE.DetteInvalide, match=motif):
        DE.lire_regles(document)


def test_les_banquiers_sont_dans_de_grandes_places_au_lieu_qui_les_porte(depart, regles):
    places = N.charger_regles().places
    assert regles["sieges"] == {places[nom].cell_id: places[nom].rang for nom in regles["banquiers"]["places"]}
    assert len(regles["sieges"]) == len(regles["banquiers"]["places"]) > 10


def test_un_monde_construit_a_la_main_n_a_ni_dette_ni_banquier():
    monde = World(cells={}, adjacency=[])
    assert monde.dettes is None and "dettes" not in monde.to_dict()
    DE.au_mois(monde, {})
    assert DE.prets_de(monde, SAVOIE) == [] and DE.interets_du_mois(monde, SAVOIE) == 0.0
    assert not DE.monnaie_affaiblie(monde, SAVOIE) and DE.pays_a_la_monnaie_affaiblie(monde) == frozenset()


# --- Le crédit ----------------------------------------------------------------------------

def test_le_credit_suit_les_recettes_le_renom_les_dettes_et_la_monnaie(monde, regles):
    donnees = regles["credit"]
    neuf = D.Lecture(monde).credit(SAVOIE)
    recettes = MO.recettes_ordinaires(monde.monnaie, SAVOIE) or MO.recettes_prevues(monde, SAVOIE)
    assert neuf.refus is None and neuf.du == 0 and neuf.reste == neuf.plafond
    assert neuf.plafond == pytest.approx(donnees["mois_de_recettes"] * recettes) and neuf.taux == pytest.approx(donnees["interet"])
    _emprunter(monde, florins=_offre(monde)[1] // 2)
    endette = D.Lecture(monde).credit(SAVOIE)
    assert endette.refus is None and endette.taux == pytest.approx(donnees["interet"] + donnees["interet_du_plafond"] * endette.du / endette.plafond)
    assert endette.taux > neuf.taux
    assert endette.reste == pytest.approx(endette.plafond - endette.du)
    _poser_la_jauge(monde, SAVOIE, "renom", -50)
    meprise = D.Lecture(monde).credit(SAVOIE)
    assert meprise.taux == pytest.approx(endette.taux + donnees["interet_du_renom"] / 2)
    monde.dettes.affaiblies = {SAVOIE: monde.ticks_ecoules}
    assert D.Lecture(monde).credit(SAVOIE).taux == pytest.approx(meprise.taux + donnees["interet_de_la_monnaie"])


def test_une_place_ne_prete_que_sa_part_et_pas_a_l_ennemi_ni_assiegee(monde, regles, monkeypatch):
    lecture, donnees = D.Lecture(monde), regles["credit"]
    offres = DE.offres(monde, lecture, FRANCE)
    assert len(offres) > 5 and [f for _c, f in offres] == sorted((f for _c, f in offres), reverse=True)
    for cid, florins in offres:
        assert florins <= donnees["part_du_bourg"] * monde.monnaie.bourses[cid][regles["sieges"][cid]] and florins >= donnees["au_moins_florins"]
    premiere = offres[0][0]
    tenant = lecture.tenants[premiere]
    guerre = next(pays for pays in (MILAN, "institution-15", "grande-27") if pays != tenant)
    monde.guerres = [G.Guerre(1, guerre if tenant == FRANCE else tenant, FRANCE if tenant != FRANCE else SAVOIE, 10)]
    if tenant != FRANCE:
        assert premiere not in dict(DE.offres(monde, D.Lecture(monde), FRANCE))
    monde.guerres = []
    monkeypatch.setattr(G, "places_assiegees", lambda _monde: {premiere})
    assert premiere not in dict(DE.offres(monde, D.Lecture(monde), FRANCE))


@pytest.mark.parametrize("champs, motif", [
    ({"cell": 10322, "florins": 0}, "entier positif"), ({"cell": 10322, "florins": 10.5}, "entier positif"),
    ({"cell": 10322, "florins": True}, "entier positif"), ({"cell": CHAMBERY, "florins": 100}, "aucun banquier"),
    ({"cell": "offre", "florins": 10**9}, "ne prête que")])
def test_un_emprunt_mal_demande_est_refuse(monde, champs, motif):
    if champs["cell"] == "offre":
        champs = {**champs, "cell": _offre(monde)[0]}
    assert motif in _refus(monde, type="emprunter", maison=SAVOIE, **champs)


def test_un_vassal_n_emprunte_pas_pour_le_prince(monde):
    vassal = next(m.id for m in monde.maisons if m.suzerain == SAVOIE)
    assert "le droit du prince" in _refus(monde, type="emprunter", maison=vassal, cell=10322, florins=100)


# --- Le prêt --------------------------------------------------------------------------------

def test_un_pret_quitte_la_bourse_voyage_et_arrive_au_tresor(monde, regles):
    sans, (cid, florins) = copy.deepcopy(monde), _offre(monde)
    rang, bourse, tresor = regles["sieges"][cid], monde.monnaie.bourses[cid][regles["sieges"][cid]], MO.tresor_de(monde, SAVOIE)
    pret = _emprunter(monde)
    assert (pret.cell_id, pret.principal, pret.debut) == (cid, florins, 60) and pret.echeance > 60 + 9 * 365
    assert monde.monnaie.bourses[cid][rang] == pytest.approx(bourse - florins) and MO.tresor_de(monde, SAVOIE) == tresor
    assert MO.en_route_vers(monde, SAVOIE, MO.EMPRUNTS) == florins and abs(_ecart(monde)) < 1e-3
    jours = DE.jours_jusqu_au_siege(monde, cid, D.Lecture(monde).par_id[SAVOIE])
    for jour in range(1, jours + 1):
        for un_monde in (monde, sans):
            un_monde.ticks_ecoules += 1
            MO.avancer(un_monde)
        assert MO.tresor_de(monde, SAVOIE) - MO.tresor_de(sans, SAVOIE) == pytest.approx(florins if jour == jours else 0)
    assert abs(_ecart(monde)) < 1e-3


def test_l_argent_d_une_place_vient_par_les_routes_des_marchands(monde, regles):
    """Nulle place n'est plus proche que sa voisine ne le permet, et la mer se compte : Londres est plus loin que Paris, qui
    l'est plus que Genève."""
    fiche, noms = D.Lecture(monde).par_id[SAVOIE], {place.nom: cid for cid, place in N.charger_regles().par_terre.items()}
    en = {nom: DE.jours_jusqu_au_siege(monde, noms[nom], fiche) for nom in ("Genève", "Paris", "Londres")}
    assert 0 < en["Genève"] < en["Paris"] < en["Londres"]
    jours, reseau, par_mer = N.jours_de_route(monde, fiche.cell_id), N.reseau_des_routes(monde, N.charger_regles()), 0
    assert set(regles["sieges"]) <= set(jours) and jours[fiche.cell_id] == 0
    for ici, voies in reseau.items():
        for voie in voies:
            if voie.vers in jours:
                assert jours[ici] <= jours[voie.vers] + math.ceil(voie.jours)
                par_mer += voie.sorte == N.MER
    assert par_mer


def test_l_interet_se_paie_chaque_mois_et_le_principal_se_rend(monde, regles):
    pret = _emprunter(monde)
    rang, etat = regles["sieges"][pret.cell_id], monde.monnaie
    du, tresor, bourse = DE.interet_du_mois(pret), MO.tresor_de(monde, SAVOIE), etat.bourses[pret.cell_id][regles["sieges"][pret.cell_id]]
    assert du == pytest.approx(pret.principal * pret.taux / 12, rel=0.02) and DE.interets_du_mois(monde, SAVOIE) == du
    DE.au_mois(monde, {})
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(tresor - du) and etat.bourses[pret.cell_id][rang] == pytest.approx(bourse + du)
    assert DE.prets_de(monde, SAVOIE)[0].retard == 0 and abs(_ecart(monde)) < 1e-3
    assert "le trésor ne suffit pas" in _refus(monde, type="rembourser", maison=SAVOIE, pret=pret.identifiant) or tresor > pret.principal
    etat.tresors[SAVOIE] += pret.principal
    etat.depart += pret.principal
    _deposer(monde, type="rembourser", maison=SAVOIE, pret=pret.identifiant)
    assert DE.prets_de(monde, SAVOIE) == [] and etat.bourses[pret.cell_id][rang] == pytest.approx(bourse + du + pret.principal)
    assert abs(_ecart(monde)) < 1e-3
    assert "pas à vous" in _refus(monde, type="rembourser", maison=SAVOIE, pret=pret.identifiant)


def test_un_seul_emprunt_par_jour(monde):
    cid, florins = _offre(monde)
    I.recevoir_intention(monde, {"type": "emprunter", "maison": SAVOIE, "cell": cid, "florins": florins // 3})
    assert "déjà demandé aujourd'hui" in _refus(monde, type="emprunter", maison=SAVOIE, cell=cid, florins=florins // 3)


def test_une_echeance_qu_on_ne_peut_payer_se_prolonge_et_coute(monde, regles):
    pret = _emprunter(monde)
    monde.dettes.prets = [replace(pret, echeance=monde.ticks_ecoules)]
    renom, interet = _jauge(monde, SAVOIE, "renom"), DE.interet_du_mois(pret)
    _vider(monde, SAVOIE)
    monde.monnaie.tresors[SAVOIE], monde.monnaie.perdu = interet, monde.monnaie.perdu - interet
    DE.au_mois(monde, {})
    prolonge, = DE.prets_de(monde, SAVOIE)
    assert prolonge.taux == pytest.approx(pret.taux + regles["pret"]["prolongation_interet"])
    assert prolonge.echeance == monde.ticks_ecoules + math.ceil(regles["pret"]["prolongation_annees"] * c.CALENDAR_DAYS_PER_YEAR)
    assert _jauge(monde, SAVOIE, "renom") == pytest.approx(renom + regles["pret"]["prolongation_renom"]) and abs(_ecart(monde)) < 1e-3


def test_a_l_echeance_le_tresor_plein_rend_le_principal(monde):
    pret = _emprunter(monde)
    monde.dettes.prets = [replace(pret, echeance=monde.ticks_ecoules)]
    monde.monnaie.tresors[SAVOIE] += 2 * pret.principal
    monde.monnaie.depart += 2 * pret.principal
    DE.au_mois(monde, {})
    assert DE.prets_de(monde, SAVOIE) == [] and abs(_ecart(monde)) < 1e-3


def test_trop_de_mois_impayes_font_la_banqueroute(monde, regles):
    pret, donnees = _emprunter(monde), regles["pret"]
    tenant = D.Lecture(monde).tenants[pret.cell_id]
    renom, estime = _jauge(monde, SAVOIE, "renom"), D.Lecture(monde).opinion(tenant, SAVOIE)
    _vider(monde, SAVOIE)
    for mois in range(1, donnees["mois_avant_la_banqueroute"]):
        DE.au_mois(monde, {})
        assert DE.prets_de(monde, SAVOIE)[0].retard == mois
    assert "en retard" in D.Lecture(monde).credit(SAVOIE).refus and DE.offres(monde, D.Lecture(monde), SAVOIE) == []
    DE.au_mois(monde, {})
    assert DE.prets_de(monde, SAVOIE) == [] and monde.dettes.banqueroutes == {SAVOIE: monde.ticks_ecoules}
    assert _jauge(monde, SAVOIE, "renom") == pytest.approx(renom + donnees["banqueroute_renom"])
    assert "banqueroute" in D.Lecture(monde).credit(SAVOIE).refus and "banqueroute" in _refus(
        monde, type="emprunter", maison=SAVOIE, cell=pret.cell_id, florins=100)
    if tenant != SAVOIE:
        assert D.Lecture(monde).opinion(tenant, SAVOIE) < estime
    monde.ticks_ecoules += math.ceil(donnees["banqueroute_annees"] * c.CALENDAR_DAYS_PER_YEAR)
    assert D.Lecture(monde).credit(SAVOIE).refus is None and abs(_ecart(monde)) < 1e-3


def test_un_mois_paye_efface_le_retard(monde):
    pret = _emprunter(monde)
    monde.dettes.prets = [replace(pret, retard=4)]
    DE.au_mois(monde, {})
    assert DE.prets_de(monde, SAVOIE)[0].retard == 0


# --- La monnaie affaiblie --------------------------------------------------------------------------

def test_affaiblir_sa_monnaie_prend_une_part_de_chaque_bourse_du_pays(monde, regles):
    lecture, donnees = D.Lecture(monde), regles["monnaie"]
    lieux = DE._lieux_du_pays(monde, lecture, SAVOIE)
    assert {lecture.tete(monde.cells[cid].lieux[rang].maitre) for cid, rang, _jours in lieux} == {SAVOIE}
    avant, renom, prevu = copy.deepcopy(monde.monnaie.bourses), _jauge(monde, SAVOIE, "renom"), DE.gain_de_l_affaiblissement(monde, lecture, SAVOIE)
    _deposer(monde, type="affaiblir_la_monnaie", maison=SAVOIE)
    touches = {(cid, rang) for cid, rang, _jours in lieux}
    for cid, bourses in avant.items():
        for rang, pieces in enumerate(bourses):
            reste = 1 - donnees["part_des_bourses"] * ((cid, rang) in touches)
            assert monde.monnaie.bourses[cid][rang] == pytest.approx(pieces * reste)
    assert MO.en_route_vers(monde, SAVOIE, MO.REFONTE) == pytest.approx(prevu) and prevu > 0 and abs(_ecart(monde)) < 1e-3
    assert _jauge(monde, SAVOIE, "renom") == pytest.approx(renom + donnees["renom"])
    assert DE.derive_de_la_concorde(monde, SAVOIE) == donnees["concorde"] < 0 == DE.derive_de_la_concorde(monde, FRANCE)
    assert DE.pays_a_la_monnaie_affaiblie(monde) == {SAVOIE}
    assert N.Jour(monde, N.charger_regles()).craintes[CHAMBERY] >= donnees["crainte"]


def test_une_monnaie_ne_se_refond_pas_deux_fois_de_suite_et_s_oublie(monde, regles):
    donnees = regles["monnaie"]
    I.recevoir_intention(monde, {"type": "affaiblir_la_monnaie", "maison": SAVOIE})
    assert "déjà ordonnée" in _refus(monde, type="affaiblir_la_monnaie", maison=SAVOIE)
    monde.intentions_en_attente.pop().appliquer(monde)
    assert "trop tôt" in _refus(monde, type="affaiblir_la_monnaie", maison=SAVOIE)
    monde.ticks_ecoules += math.ceil(donnees["annees"] * c.CALENDAR_DAYS_PER_YEAR)
    assert not DE.monnaie_affaiblie(monde, SAVOIE) and DE.derive_de_la_concorde(monde, SAVOIE) == 0
    assert "trop tôt" in _refus(monde, type="affaiblir_la_monnaie", maison=SAVOIE)
    monde.ticks_ecoules += math.ceil((donnees["repos_annees"] - donnees["annees"]) * c.CALENDAR_DAYS_PER_YEAR)
    assert DE.verifier_affaiblissement(monde, D.Lecture(monde), SAVOIE) is None
