"""Les papes, l'excommunication et les conciles (`sim/papes.py`, `sim/gestes_d_empire.py`).

- Le Schisme : deux pays qui ne suivent pas le même pape s'en estiment moins ; un pays sans pape garde ses taxes.
- Changer de pape : ce qu'il en coûte, chaque refus et sa raison ; qui tient le siège du sien ne peut pas.
- L'excommunication : attaquer l'Église, ou laisser son clergé en colère ; ce qu'elle change ; comment on en sort.
- Un concile : il s'ouvre au jour de l'histoire, et n'élit que si assez de monde le suit.
"""
import copy
from dataclasses import replace
import math

import pytest

import sim.constants as c
from sim import (diplomatie as D, empire as E, famille as F, gages as GA, gestes_d_empire as GE, guerre as G, intentions as I, jauges as J, modificateurs as M,
                 monnaie as MO, ordres as O, papes as P, raisons as R, vassalite as V)
from sim.model import ecrire_maitre
from sim.tests.test_guerre import _illisible
from sim.tests.test_intrigue import _doter, _vider
from sim.tests.test_vassalite import BOURGOGNE, FRANCE, JOUR, MILAN, NICE, SAVOIE, _deposer, _ecart, _jauge, _refus
from sim.world import World

EGLISE, SION, ECOSSE, ANGLETERRE, MOLDAVIE, SUISSES, VENISE = "institution-17", "institution-101", "grande-2", "grande-1", "grande-20", "institution-12", "institution-13"
ROME, AVIGNON, AN = 10276, 10426, c.CALENDAR_DAYS_PER_YEAR
REGLES, EN_1400 = E.charger_regles(), E.charger_la_chretiente()
PISE, CONSTANCE = EN_1400.conciles


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    """La Savoie en paix, riche en pièces et en points, au soixantième jour."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    _jauge(monde, "sceau", 300.0)
    _doter(monde, SAVOIE, 60_000)
    return monde


def _suivre(pape, maison=SAVOIE) -> dict:
    return {"type": GE.RECONNAITRE_UN_PAPE, "maison": maison, "pape": pape}


def _penitence(maison=SAVOIE) -> dict:
    return {"type": GE.FAIRE_PENITENCE, "maison": maison}


def _au_concile(suit, maison=SAVOIE) -> dict:
    return {"type": GE.REPONDRE_AU_CONCILE, "maison": maison, "suit": suit}


def _aller(monde, tick) -> None:
    """Un jour de l'Église, à cette date."""
    monde.ticks_ecoules = tick
    P.suivre_les_princes(monde)
    P.avancer(monde)


def _raisons(monde, de, vers) -> dict:
    return {r["regle"]: r["points"] for r in D.Lecture(monde).raisons(de, vers)}


def _du_clerge(monde, maison=SAVOIE) -> dict:
    return {regle: points for regle, points in O._raisons_du_clerge(D.Lecture(monde), maison) if points}


def _loyaute(monde, maison, ordre) -> float:
    return D.Lecture(monde).loyaute(maison, ordre)


def _taxes(monde, maison) -> list:
    return [(p.grandeur, p.valeur, p.cible) for p in monde.modificateurs if p.source == f"{P.SOURCE}:{maison}"]


def _colere(monde, depuis, maison=SAVOIE) -> None:
    monde.ordres.etats = {**monde.ordres.etats, maison: {**monde.ordres.etats.get(maison, {}), P.CLERGE: (O.COLERE, depuis)}}


# --- Le Schisme du premier jour -----------------------------------------------------------------------

def test_deux_papes_se_partagent_les_pays_de_1400(depart):
    suivis = P.suivis(D.Lecture(depart))
    assert list(suivis) == ["rome", "avignon"] and len(suivis["rome"]) > len(suivis["avignon"]) > 5
    assert (P.pape_de(depart, SAVOIE), P.pape_de(depart, MILAN), P.obedience_de(depart, FRANCE), P.pape_de(depart, FRANCE)) == ("avignon", "rome", P.NEUTRE, None)
    assert P.obedience_de(depart, MOLDAVIE) is None and not P.est_catholique(depart, MOLDAVIE)
    assert (P.dire(depart, "rome"), P.dire(depart, "avignon")) == ("le pape de Rome", "le pape d'Avignon")
    # Chaque siège est une ville que l'Église tient, et l'Église suit celui de Rome.
    assert {D.Lecture(depart).tenants[p.siege] for p in EN_1400.papes} == {EGLISE} and P.tient_le_siege(D.Lecture(depart), EGLISE)


def test_un_pays_sans_pape_garde_les_taxes_que_le_sien_levait(depart):
    neutres = [m for m, pape in depart.eglise.obediences.items() if pape == P.NEUTRE]
    assert len(neutres) > 3 and all(_taxes(depart, m) == [(P.IMPOT, REGLES.obedience["sans_pape_impot"], (P.ROYAUME, m))] for m in neutres)
    assert _taxes(depart, SAVOIE) == []
    assert M.charger_mots_des_sources()[P.SOURCE] == "Église"


def test_deux_princes_qui_ne_suivent_pas_le_meme_pape_s_en_estiment_moins(depart):
    assert _raisons(depart, SAVOIE, MILAN)["autre_obedience"] == _raisons(depart, MILAN, SAVOIE)["autre_obedience"] == -10
    # Qui n'en reconnaît aucun ne fâche personne, et le même pape ne pèse rien.
    assert "autre_obedience" not in _raisons(depart, SAVOIE, FRANCE) and "autre_obedience" not in _raisons(depart, MILAN, VENISE)
    assert not P.autre_obedience(depart, SAVOIE, MOLDAVIE)


# --- Changer de pape ---------------------------------------------------------------------------------------

def test_changer_de_pape_coute_du_sceau_et_fache_le_clerge(monde):
    avant, sceau = _loyaute(monde, SAVOIE, P.CLERGE), J.etat(monde, SAVOIE, J.charger_regles())["sceau"]
    _deposer(monde, _suivre("rome"))
    assert P.pape_de(monde, SAVOIE) == "rome" and J.etat(monde, SAVOIE, J.charger_regles())["sceau"] == sceau - REGLES.obedience["sceau"]
    assert _loyaute(monde, SAVOIE, P.CLERGE) == avant + REGLES.obedience["clerge"] < avant
    assert "autre_obedience" not in _raisons(monde, MILAN, SAVOIE) and _raisons(monde, SION, SAVOIE).get("autre_obedience", 0) in (0, -10)
    assert [(f["sorte"], f["maison"], f["pape"]) for f in monde.eglise.faits] == [(P.OBEDIENCE, SAVOIE, "rome")]


def test_on_quitte_les_papes_puis_on_y_revient(monde):
    _deposer(monde, _suivre(P.NEUTRE))
    assert P.obedience_de(monde, SAVOIE) == P.NEUTRE and _taxes(monde, SAVOIE) == [(P.IMPOT, 0.05, (P.ROYAUME, SAVOIE))]
    assert _du_clerge(monde)[O.SANS_PAPE] == O.charger_regles().raisons[P.CLERGE][O.SANS_PAPE].points < 0
    assert "à attendre" in _refus(monde, _suivre("rome"))
    monde.ticks_ecoules += REGLES.obedience["jours_entre"]
    _deposer(monde, _suivre("rome"))
    assert P.pape_de(monde, SAVOIE) == "rome" and _taxes(monde, SAVOIE) == [] and O.SANS_PAPE not in _du_clerge(monde)


def test_un_pays_sans_pape_se_souvient_de_celui_qu_il_a_quitte_et_quand(monde):
    """La France et la Castille ont quitté Avignon le 28 juillet 1398 : elles aussi attendent avant de se raviser."""
    neutres = {m for m, pape in monde.eglise.obediences.items() if pape == P.NEUTRE}
    assert monde.eglise.quittes == dict.fromkeys(neutres, "avignon") and FRANCE in neutres
    quitte = monde.eglise.changements[FRANCE]
    assert quitte == -(157 + AN) and monde.eglise.changements.keys() == neutres
    _jauge(monde, "sceau", 100.0, FRANCE)
    assert "à attendre" in _refus(monde, _suivre("avignon", FRANCE))
    monde.ticks_ecoules = quitte + REGLES.obedience["jours_entre"]
    _deposer(monde, _suivre("avignon", FRANCE), _suivre(P.NEUTRE))
    assert FRANCE not in monde.eglise.quittes and monde.eglise.quittes[SAVOIE] == "avignon" and "quittes" in monde.eglise.en_document()


REFUS = [
    (lambda m: None, lambda: _suivre("lune"), "pape inconnu"),
    (lambda m: None, lambda: _suivre(PISE.id), "pape inconnu"),
    (lambda m: None, lambda: _suivre("avignon"), "déjà"),
    (lambda m: None, lambda: _suivre(P.NEUTRE, FRANCE), "déjà aucun"),
    (lambda m: None, lambda: _suivre("rome", MOLDAVIE), "n'a pas de pape"),
    (lambda m: None, lambda: _suivre("avignon", EGLISE), "sur vos terres"),
    (lambda m: None, lambda: _suivre("rome", NICE), "prince du pays"),
    (lambda m: _jauge(m, "sceau", 19.0), lambda: _suivre("rome"), "Sceau"),
    (lambda m: m.eglise.obediences.update({p: "rome" for p, v in m.eglise.obediences.items() if v == "avignon"}), lambda: _suivre("avignon"), "nul ne reconnaît"),
    (lambda m: I.recevoir_intention(m, _suivre("rome")), lambda: _suivre(P.NEUTRE), "déjà parti"),
    (lambda m: None, _penitence, "pas excommunié"),
    (lambda m: None, lambda: _au_concile(True), "aucun concile"),
    (lambda m: None, lambda: _au_concile("oui"), "vrai ou faux"),
]


@pytest.mark.parametrize("preparer, intention, motif", REFUS, ids=[f"{i}-{motif[:14]}" for i, (_p, _i, motif) in enumerate(REFUS)])
def test_un_geste_impossible_est_refuse_avec_sa_raison(monde, preparer, intention, motif):
    preparer(monde)
    refus = _refus(monde, intention())
    assert motif in refus and (not _illisible(refus) or "inconnu" in refus or "vrai ou faux" in refus)


# --- L'excommunication -----------------------------------------------------------------------------------------

def _declarer(monde, cible, maison=SAVOIE) -> None:
    """Une guerre commence, avec tout ce qu'une déclaration laisse au monde."""
    guerre = G.Guerre(f"essai-{maison}-{cible}", maison, cible, monde.ticks_ecoules)
    monde.guerres = [*monde.guerres, guerre]
    D.la_guerre_est_declaree(monde, guerre)


def test_qui_attaque_l_eglise_de_son_pape_est_excommunie(monde):
    assert P.pape_de(monde, SION) in ("rome", "avignon")
    monde.eglise.obediences = {**monde.eglise.obediences, SAVOIE: P.pape_de(monde, SION)}
    assert P.qui_frapperait(monde, SAVOIE, SION) == P.pape_de(monde, SION)
    _declarer(monde, SION)
    frappe = P.excommunication_de(monde, SAVOIE)
    assert (frappe.cause, frappe.pape, frappe.personne, frappe.depuis) == (P.GUERRE, P.pape_de(monde, SION), F.chef_de(monde, SAVOIE).id, JOUR)
    assert monde.eglise.faits[-1]["sorte"] == P.FRAPPE and P.qui_frapperait(monde, SAVOIE, SION) is None


@pytest.mark.parametrize("maison, cible, pape", [(SAVOIE, MILAN, "rome"), (SAVOIE, EGLISE, "avignon"), (FRANCE, EGLISE, P.NEUTRE), (MOLDAVIE, EGLISE, None)])
def test_nul_n_est_frappe_pour_une_autre_guerre(monde, maison, cible, pape):
    """Un pays laïque, un évêque de l'autre obédience, un prince sans pape ou d'une autre foi : nul ne les frappe."""
    if pape is not None:
        monde.eglise.obediences = {**monde.eglise.obediences, maison: pape}
    assert P.qui_frapperait(monde, maison, cible) is None
    _declarer(monde, cible, maison)
    assert not monde.eglise.excommunies


def test_une_excommunication_pese_au_clerge_aux_vassaux_et_aux_princes(monde):
    vassal = NICE
    humeur, loyaute, opinion = D.Lecture(monde).humeur(vassal), _loyaute(monde, SAVOIE, P.CLERGE), D.Lecture(monde).opinion(MILAN, SAVOIE)
    autre_foi = D.Lecture(monde).opinion(MOLDAVIE, SAVOIE)
    P._excommunier(monde, SAVOIE, P.COLERE)
    lecture = D.Lecture(monde)
    assert lecture.humeur(vassal) == humeur + V.charger_regles().raisons[V.EXCOMMUNIE].points
    assert _loyaute(monde, SAVOIE, P.CLERGE) == loyaute + O.charger_regles().raisons[P.CLERGE][O.EXCOMMUNIE].points
    assert lecture.opinion(MILAN, SAVOIE) == opinion - 20 and lecture.opinion(MOLDAVIE, SAVOIE) == autre_foi


def test_ceux_qui_suivent_le_pape_qui_a_frappe_ont_une_raison_de_guerre(monde):
    monde.eglise.obediences = {**monde.eglise.obediences, VENISE: "avignon"}
    assert D.Lecture(monde).raison_de_guerre(VENISE, SAVOIE) is None and D.Lecture(monde).raison_de_guerre(SUISSES, VENISE) is None
    P._excommunier(monde, SAVOIE, P.COLERE)
    raison = D.Lecture(monde).raison_de_guerre(VENISE, SAVOIE)
    assert raison.regle == R.REGLE_EXCOMMUNIE and raison == R.raison_de_guerre(monde, VENISE, SAVOIE)
    assert R.rivaux(monde, VENISE)[SAVOIE] == raison, "l'IA ne voit pas la guerre que la page annonce"
    # Milan suit Rome : le pape d'Avignon ne lui donne rien.
    assert (D.Lecture(monde).raison_de_guerre(MILAN, SAVOIE) or R.Raison("", "")).regle != R.REGLE_EXCOMMUNIE
    # La guerre qu'elle permet ne réclame aucune terre.
    assert not [r for r in monde.revendications if r.maison == VENISE and r.cible == SAVOIE]


def test_un_clerge_trop_longtemps_en_colere_fait_excommunier_son_prince(monde):
    delai = REGLES.excommunication["jours_de_colere"]
    _colere(monde, 100)
    for tick in range(100, 100 + 2 * delai):
        _aller(monde, tick)
        if P.est_excommunie(monde, SAVOIE):
            break
    assert 100 + delai <= monde.ticks_ecoules < 100 + delai + c.FENETRE_FLUX_TICKS and P.excommunication_de(monde, SAVOIE).cause == P.COLERE


def test_un_clerge_qui_s_apaise_ou_un_prince_sans_pape_n_est_pas_frappe(monde):
    _colere(monde, 0, FRANCE)
    monde.ordres.etats = {**monde.ordres.etats, SAVOIE: {P.CLERGE: (O.MECONTENT, 0)}}
    for tick in range(400, 440):
        _aller(monde, tick)
    assert not monde.eglise.excommunies


def test_la_penitence_se_paie_au_siege_du_pape_et_leve_la_peine(monde):
    P._excommunier(monde, SAVOIE, P.COLERE)
    avant, bourse, renom, loyaute = MO.tresor_de(monde, SAVOIE), monde.monnaie.bourses[AVIGNON][0], J.etat(monde, SAVOIE, J.charger_regles())["renom"], _loyaute(monde, SAVOIE, P.CLERGE)
    florins = P.florins_de_la_penitence(monde, SAVOIE)
    assert florins == math.ceil(3 * GA.recettes_du_mois(monde, SAVOIE)) > 0
    _deposer(monde, _penitence())
    assert not P.est_excommunie(monde, SAVOIE) and MO.tresor_de(monde, SAVOIE) == avant - florins and monde.monnaie.bourses[AVIGNON][0] == bourse + florins
    assert _ecart(monde) == pytest.approx(0, abs=1e-6) and J.etat(monde, SAVOIE, J.charger_regles())["renom"] == renom - 10
    regles, raisons = REGLES.excommunication, O.charger_regles().raisons[P.CLERGE]
    assert _loyaute(monde, SAVOIE, P.CLERGE) == loyaute - raisons[O.EXCOMMUNIE].points + regles["penitence_clerge"]


def test_la_penitence_rend_au_prince_le_temps_d_apaiser_son_clerge(monde):
    _colere(monde, 0)
    _aller(monde, 196)
    assert P.est_excommunie(monde, SAVOIE)
    _deposer(monde, _penitence())
    for tick in range(197, 196 + REGLES.excommunication["jours_de_colere"]):
        _aller(monde, tick)
    assert not P.est_excommunie(monde, SAVOIE)
    for tick in range(monde.ticks_ecoules, monde.ticks_ecoules + 40):
        _aller(monde, tick)
    assert P.est_excommunie(monde, SAVOIE)


def test_on_ne_fait_pas_penitence_en_pleine_guerre_ni_sans_florins(monde):
    monde.eglise.obediences = {**monde.eglise.obediences, SAVOIE: P.pape_de(monde, SION)}
    _declarer(monde, SION)
    refus = _refus(monde, _penitence())
    assert "encore la guerre" in refus and not _illisible(refus)
    monde.guerres = []
    _vider(monde, SAVOIE)
    refus = _refus(monde, _penitence())
    assert "florins" in refus and not _illisible(refus)


def test_l_excommunication_s_eteint_avec_le_prince_ou_avec_un_autre_pape(monde):
    P._excommunier(monde, SAVOIE, P.COLERE)
    P._excommunier(monde, MILAN, P.COLERE)
    _aller(monde, JOUR + 1)
    assert set(monde.eglise.excommunies) == {SAVOIE, MILAN}
    F.ecrire(monde.famille, replace(F.chef_de(monde, MILAN), id="personne-essai"))
    monde.chefs = {**monde.chefs, MILAN: {**monde.chefs[MILAN], "personnage": "personne-essai"}}
    monde.ticks_ecoules = JOUR + 2
    P.avancer(monde)
    assert set(monde.eglise.excommunies) == {SAVOIE, MILAN}, "le tick ne lit pas les personnes"
    J.avant_le_tick(monde)
    assert set(monde.eglise.excommunies) == {SAVOIE}
    _deposer(monde, _suivre("rome"))
    assert not monde.eglise.excommunies


def test_changer_pour_aucun_pape_leve_aussi_la_peine(monde):
    P._excommunier(monde, SAVOIE, P.COLERE)
    _deposer(monde, _suivre(P.NEUTRE))
    assert not P.est_excommunie(monde, SAVOIE)


# --- Les conciles -----------------------------------------------------------------------------------------------------

def _repondre_tous(monde, suit) -> None:
    """Chaque pays catholique répond au concile, `suit(maison)`."""
    for maison in D.Lecture(monde).pays:
        if P.est_catholique(monde, maison):
            P.repondre_au_concile(monde, maison, suit(maison))


def test_un_concile_s_ouvre_a_pise_tant_que_le_schisme_dure(monde):
    _aller(monde, PISE.ouvre - 1)
    assert P.concile_de(monde) is None
    _aller(monde, PISE.ouvre)
    assert (P.concile_de(monde).identifiant, P.concile_de(monde).clot) == ("pise", PISE.elit) and P.jours_pour_repondre(monde) == REGLES.concile["jours_pour_repondre"]
    assert monde.eglise.faits[-1]["sorte"] == P.OUVERTURE


def test_un_schisme_deja_fini_ne_reunit_personne(monde):
    monde.eglise.obediences = {m: "rome" for m in monde.eglise.obediences}
    _aller(monde, PISE.ouvre)
    assert P.concile_de(monde) is None and not monde.eglise.faits


def test_un_concile_peu_suivi_se_separe_sans_effet(monde):
    _aller(monde, PISE.ouvre)
    _repondre_tous(monde, lambda maison: maison == SAVOIE)
    avant = dict(monde.eglise.obediences)
    assert 0 < P.part_du_concile(D.Lecture(monde)) < REGLES.concile["part_pour_elire"]
    _aller(monde, PISE.elit)
    assert P.concile_de(monde) is None and monde.eglise.obediences == avant and not monde.eglise.elus and monde.eglise.faits[-1]["sorte"] == P.SANS_EFFET


def test_un_concile_suivi_elit_un_pape_que_ses_fideles_seuls_reconnaissent(monde):
    """Les autres gardent le leur : l'Europe a trois papes. Un pays sans pape qui le suit perd la taxe qu'il gardait."""
    _aller(monde, PISE.ouvre)
    _repondre_tous(monde, lambda maison: maison not in (SAVOIE, MILAN, EGLISE))
    loyaute = _loyaute(monde, FRANCE, P.CLERGE)
    _aller(monde, PISE.elit)
    assert monde.eglise.elus == ["pise"] and P.pape_de(monde, FRANCE) == P.pape_de(monde, ANGLETERRE) == "pise"
    assert (P.pape_de(monde, SAVOIE), P.pape_de(monde, MILAN)) == ("avignon", "rome") and len(P.suivis(D.Lecture(monde))) == 3
    assert _taxes(monde, FRANCE) == [] and _loyaute(monde, FRANCE, P.CLERGE) > loyaute and P.dire(monde, "pise") == "le pape de Pise"
    _jauge(monde, "sceau", 300.0)
    _deposer(monde, _suivre("pise"))
    assert P.pape_de(monde, SAVOIE) == "pise"
    # Constance réunit ceux que Pise n'a pas réconciliés.
    _aller(monde, CONSTANCE.ouvre)
    _repondre_tous(monde, lambda maison: True)
    _aller(monde, CONSTANCE.elit)
    assert list(P.suivis(D.Lecture(monde))) == ["constance"]


def test_on_repond_une_fois_et_avant_la_fin_du_delai(monde):
    _aller(monde, PISE.ouvre)
    assert "n'a pas de concile" in _refus(monde, _au_concile(True, MOLDAVIE))
    _deposer(monde, _au_concile(True))
    assert P.concile_de(monde).reponses == {SAVOIE: True} and "déjà répondu" in _refus(monde, _au_concile(False))
    monde.ticks_ecoules += REGLES.concile["jours_pour_repondre"]
    assert "aucun concile" in _refus(monde, _au_concile(True, MILAN))


def test_ce_que_pese_un_concile_se_lit_raison_par_raison(monde):
    _aller(monde, PISE.ouvre)
    lecture = D.Lecture(monde)
    savoie, france, eglise = (P.peser_le_concile(lecture, m) for m in (SAVOIE, FRANCE, EGLISE))
    for lu in (savoie, france, eglise):
        assert lu["total"] == pytest.approx(sum(r["points"] for r in lu["raisons"])) and all(r["nom"] for r in lu["raisons"])
    points = {m: {r["regle"]: r["points"] for r in lu["raisons"]} for m, lu in ((SAVOIE, savoie), (FRANCE, france), (EGLISE, eglise))}
    assert points[FRANCE]["sans_pape"] == 25 and "sans_pape" not in points[SAVOIE] and points[EGLISE]["son_siege"] == -100 and not eglise["accepte"]
    allie = next(iter(lecture.allies(SAVOIE)))
    P.repondre_au_concile(monde, allie, True)
    apres = {r["regle"]: r["points"] for r in P.peser_le_concile(D.Lecture(monde), SAVOIE)["raisons"]}
    assert apres["allies"] == REGLES.poids_du_concile["allies"] and "allies" not in points[SAVOIE]
    assert P.peser_le_concile(D.Lecture(monde), SAVOIE) == P.peser_le_concile(D.Lecture(monde), SAVOIE)


def test_le_siege_du_pape_se_perd_avec_sa_ville(monde):
    lecture = D.Lecture(monde)
    assert P.tient_le_siege(lecture, EGLISE) and not P.tient_le_siege(lecture, SAVOIE) and BOURGOGNE in lecture.pays and ECOSSE in lecture.pays
    ecrire_maitre(monde.cells[ROME].lieux[0], MILAN)
    assert not P.tient_le_siege(D.Lecture(monde), EGLISE) and P.tient_le_siege(D.Lecture(monde), MILAN)
