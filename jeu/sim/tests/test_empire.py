"""Les titres et l'Empire (`sim/empire.py`, `sim/gestes_d_empire.py`).

- Les données : une règle ou une maison mal écrite est refusée, et la faute nommée.
- Le premier jour : chacun porte le titre de 1400 ; un degré vaut du Renom et l'estime des vassaux.
- Demander un titre : qui l'accorde, chaque refus et sa raison, ce que pèse la demande, ce qu'il coûte et ce qu'il change.
- L'élection : les électeurs déposent Venceslas en 1400 ; ils votent pour qui pèse le plus ; sans majorité le trône reste vide, et
  le dernier des candidats se retire.
- L'empereur meurt ou perd tout : le trône se vide.
"""
import copy
from dataclasses import replace
import json
import pickle
import re

import pytest

import sim.constants as c
from sim import (diplomatie as D, empire as E, famille as F, gages as GA, gestes_d_empire as GE, intentions as I, jauges as J, monnaie as MO, papes as P, sauvegarde,
                 vassalite as V)
from sim.lecture_toml import lire_toml
from sim.model import ecrire_maitre
from sim.tests.test_guerre import _illisible
from sim.tests.test_intrigue import _doter, _souvenirs, _vider
from sim.tests.test_vassalite import BOURGOGNE, FRANCE, GENEVE, JOUR, MILAN, SAVOIE, _deposer, _ecart, _jauge, _refus
from sim.world import World

BOHEME, PALATINAT, SAXE, BRANDEBOURG, MAYENCE, COLOGNE, TREVES = "grande-9", "grande-29", "grande-39", "grande-42", "institution-71", "institution-70", "institution-11"
AUTRICHE, FOIX, PADOUE, SUISSES, MOLDAVIE, BAVIERE, NUREMBERG, ZAB = ("grande-30", "grande-36", "grande-57", "institution-12", "grande-20", "grande-38", "grande-53",
                                                                       "seigneurie-6")
ROME, AN = 10276, c.CALENDAR_DAYS_PER_YEAR
REGLES, EN_1400 = E.charger_regles(), E.charger_la_chretiente()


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
    _doter(monde, SAVOIE, 80_000)
    return monde


def _prete(monde, maison=SAVOIE, titre=E.DUC) -> None:
    """Tout ce que ce titre demande, sauf les habitants et les provinces, que les données baissent pour ces essais."""
    voulus = REGLES.demandes[titre]
    for jauge in (E.RENOM, E.DROIT):
        _jauge(monde, jauge, float(voulus[jauge]), maison)


@pytest.fixture
def sans_seuil(monkeypatch):
    """Un titre ne demande ni habitants ni provinces : on juge le reste."""
    for titre in E.DEMANDES:
        monkeypatch.setitem(REGLES.demandes, titre, {**REGLES.demandes[titre], E.HABITANTS: 0, E.PROVINCES: 0})


def _demande(titre=E.DUC, maison=SAVOIE) -> dict:
    return {"type": GE.DEMANDER_UN_TITRE, "maison": maison, "titre": titre}


def _aller(monde, tick) -> None:
    """Un jour de l'Empire, à cette date."""
    monde.ticks_ecoules = tick
    E.suivre_les_princes(monde)
    E.avancer(monde)


def _aimer(monde, de, vers, points) -> None:
    """L'opinion de l'un pour l'autre, à ce compte."""
    monde.souvenirs = [s for s in monde.souvenirs if (s.de, s.vers, s.regle) != (de, vers, D.CADEAU)]
    manque = points - D.Lecture(monde).opinion(de, vers)
    monde.souvenirs = [*monde.souvenirs, D.Souvenir(de, vers, D.CADEAU, manque, monde.ticks_ecoules, monde.ticks_ecoules + 10 ** 6)]


def _un_homme_fait(monde, maison, **champs) -> F.Personne:
    adulte = replace(F.chef_de(monde, maison), sexe=F.HOMME, naissance=monde.ticks_ecoules - 40 * AN, traits=(), mal=None, mal_depuis=None, talents=(5, 5, 5))
    F.ecrire(monde.famille, replace(adulte, **champs))
    return F.chef_de(monde, maison)


def _elever(monde, maison, titre=E.DUC) -> None:
    monde.empire.titres = {**monde.empire.titres, maison: titre}


def _vacance(monde, *candidats, vote=None) -> None:
    """Le trône est vide et ces princes se sont présentés."""
    tick = monde.ticks_ecoules
    monde.empire.empereur = monde.empire.personne = None
    monde.empire.election = E.Election(tick, tick + 90 if vote is None else vote, E.MORT, {m: tick for m in candidats})


# --- Les données --------------------------------------------------------------------------------------

FAUTES = [
    (lambda d: d["titres"].pop("duc"), "titres"),
    (lambda d: d["titres"]["roi"].update(nom=" "), "titres.roi.nom"),
    (lambda d: d["titres"]["roi"].update(degre=4), "degres.renom_par_mois"),
    (lambda d: d["degres"].update(renom_par_mois=[0, 0, "x", 1]), "degres.renom_par_mois"),
    (lambda d: d["demandes"]["duc"].pop("sceau"), "demandes.duc"),
    (lambda d: d["voix"].update(talent="x"), "voix.talent"),
    (lambda d: d["poids_du_concile"]["traits"].update(beau=3), "beau"),
    (lambda d: d["ia"].update(jamais_de_penitence=["beau"]), "beau"),
    (lambda d: d["noms"].update(voisin=""), "noms.voisin"),
    (lambda d: d.update(poisons={}), "empire"),
]


@pytest.mark.parametrize("fausser, motif", FAUTES, ids=[str(i) for i in range(len(FAUTES))])
def test_une_regle_qui_ne_tient_pas_est_refusee(fausser, motif):
    document = copy.deepcopy(lire_toml(E._CHEMIN))
    E.lire_regles(document)
    fausser(document)
    with pytest.raises(ValueError, match=re.escape(motif)):
        E.lire_regles(document)


@pytest.mark.parametrize("fausser, motif", [
    (lambda d: d["titres"].update(pharaon=[SAVOIE]), "titres.pharaon"),
    (lambda d: d["titres"]["duc"].append(SAVOIE), SAVOIE),
    (lambda d: d["obediences"][0]["maisons"].append(d["obediences"][1]["maisons"][0]), "nommée deux fois"),
    (lambda d: d["deposition"].update(vote="1400-13-40"), "deposition.vote")])
def test_une_maison_de_1400_mal_rangee_est_refusee(fausser, motif):
    document = json.loads(E._CHEMIN_DE_1400.read_text(encoding="utf-8"))
    E.lire_la_chretiente(document)
    fausser(document)
    with pytest.raises(ValueError, match=re.escape(motif)):
        E.lire_la_chretiente(document)


def test_chaque_maison_des_donnees_existe_et_chaque_pays_catholique_a_son_pape(depart):
    pays, connues, fois = set(D.Lecture(depart).pays), {m.id for m in depart.maisons}, D._religions()
    assert set(EN_1400.titres) <= connues and set(EN_1400.electeurs) <= pays and len(EN_1400.electeurs) == 7
    assert set(EN_1400.obediences) == {m for m in pays if fois.get(m) == "catholique"} and len(EN_1400.obediences) > 80
    assert set(EN_1400.obediences.values()) == {"rome", "avignon", P.NEUTRE}


# --- Le premier jour ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("maison, titre, degre", [(SAVOIE, "Comte", 1), (MILAN, "Duc", 2), (FRANCE, "Roi", 3), (BOHEME, "Roi", 3), (PALATINAT, "Comte palatin", 2),
                                                  (PADOUE, "Seigneur", 0), (SUISSES, None, 0), (MAYENCE, None, 0), ("grande-43", "Duchesse", 2), ("grande-22", "Sultan", 3)])
def test_chacun_porte_le_titre_de_1400(depart, maison, titre, degre):
    assert (E.dire_le_titre(depart, maison), E.degre(depart, maison)) == (titre, degre)


def test_l_empereur_du_premier_jour_est_le_roi_de_boheme(depart):
    assert E.empereur_de(depart) == BOHEME and depart.empire.personne == F.chef_de(depart, BOHEME).id and depart.empire.election is None
    assert E.est_de_l_empire(D.Lecture(depart), SAVOIE) and not E.est_de_l_empire(D.Lecture(depart), FRANCE)


def test_un_monde_a_la_main_n_a_ni_titres_ni_empereur():
    monde = World(cells={}, adjacency=[])
    assert E.empire_de(monde) is None and P.eglise_de(monde) is None and E.degre(monde, SAVOIE) == 0 and E.derives_du_mois(monde, SAVOIE) == {}
    assert E.points_du_mois(monde, SAVOIE) == {} and P.pape_de(monde, SAVOIE) is None and not P.est_excommunie(monde, SAVOIE)
    for un_jour in (E.suivre_les_princes, E.avancer, P.suivre_les_princes, P.avancer):
        un_jour(monde)


def test_un_titre_vaut_du_renom_chaque_mois_et_la_couronne_de_l_empire_du_sceau(depart):
    """Le mois d'un même pays, sans son titre puis avec : seuls le Renom et le Sceau en changent, de ce que disent les données."""
    def un_mois(titre, empereur=None):
        monde = copy.deepcopy(depart)
        monde.empire.titres, monde.empire.empereur = {SAVOIE: titre}, empereur
        monde.empire.personne = None if empereur is None else F.chef_de(monde, empereur).id
        monde.ticks_ecoules = JOUR
        J.avant_le_tick(monde)
        return J.etat(monde, SAVOIE, J.charger_regles())

    comte, duc, roi, empereur = un_mois("comte"), un_mois(E.DUC), un_mois(E.ROI), un_mois(E.ROI, SAVOIE)
    rendus = REGLES.renom_par_mois
    assert [duc[E.RENOM] - comte[E.RENOM], roi[E.RENOM] - comte[E.RENOM]] == pytest.approx([rendus[2], rendus[3]]) and 0 < rendus[2] < rendus[3]
    assert empereur[E.RENOM] - roi[E.RENOM] == pytest.approx(REGLES.empereur["renom_par_mois"]) and empereur[E.SCEAU] - roi[E.SCEAU] == REGLES.empereur["sceau_par_mois"]
    assert {nom for nom in comte if comte[nom] != roi[nom]} == {E.RENOM}


def test_les_vassaux_d_un_duc_l_estiment_davantage(monde):
    def raison():
        return next((r["points"] for r in V.ce_que_vaut_le_prince(D.Lecture(monde), SAVOIE) if r["regle"] == V.TITRE), 0)

    assert raison() == 0
    _elever(monde, SAVOIE)
    duc = raison()
    _elever(monde, SAVOIE, E.ROI)
    assert 0 < duc == V.charger_regles().raisons[V.TITRE].points and raison() == 2 * duc


# --- Qui accorde un titre ------------------------------------------------------------------------------------

@pytest.mark.parametrize("maison, titre, qui", [(SAVOIE, E.DUC, BOHEME), (MILAN, E.ROI, BOHEME), (FOIX, E.DUC, FRANCE), (PADOUE, E.DUC, "rome")])
def test_l_empereur_le_suzerain_ou_le_pape_accorde_un_titre(depart, maison, titre, qui):
    refus, lu = E.qui_l_accorde(D.Lecture(depart), maison, titre)
    assert refus is None and (lu if isinstance(lu, str) else lu.id) == qui and E.titre_suivant(depart, maison) == titre


@pytest.mark.parametrize("maison, titre, motif", [(BOURGOGNE, E.ROI, "votre suzerain"), (MOLDAVIE, E.DUC, "votre foi")])
def test_un_vassal_ne_passe_pas_son_suzerain_et_une_autre_foi_n_a_personne(depart, maison, titre, motif):
    refus, qui = E.qui_l_accorde(D.Lecture(depart), maison, titre)
    assert motif in refus and qui is None


def test_un_roi_un_prelat_et_une_ville_n_en_demandent_plus(depart):
    assert [E.titre_suivant(depart, m) for m in (FRANCE, BOHEME, MAYENCE, SUISSES)] == [None] * 4


def test_un_trone_vide_n_accorde_rien_et_l_empereur_s_adresse_ailleurs(monde):
    monde.empire.empereur = MILAN
    refus, qui = E.qui_l_accorde(D.Lecture(monde), MILAN, E.ROI)
    assert refus is None and qui.id == "rome"
    _vacance(monde)
    assert "vide" in E.qui_l_accorde(D.Lecture(monde), SAVOIE, E.DUC)[0]


# --- Demander un titre --------------------------------------------------------------------------------------------

def test_la_savoie_ne_devient_un_duche_qu_apres_avoir_grandi(monde):
    """Ce qui manque se dit un par un ; Genève acquise, le pays est assez peuplé."""
    assert "Renom" in _refus(monde, _demande())
    _jauge(monde, E.RENOM, 25.0)
    _jauge(monde, E.DROIT, 54.0)
    assert "Droit" in _refus(monde, _demande())
    _prete(monde)
    assert "peuplé" in _refus(monde, _demande())
    for lieu in monde.cells[10434].lieux:
        if lieu.maitre == GENEVE:
            ecrire_maitre(lieu, SAVOIE)
    assert all(tenu >= voulu for _cle, tenu, voulu in E.conditions(D.Lecture(monde), SAVOIE, E.DUC))
    I.recevoir_intention(monde, _demande())


REFUS = [
    (lambda m: None, lambda: _demande("pape"), "titre inconnu"),
    (lambda m: None, lambda: _demande(E.ROI), "n'est pas celui"),
    (lambda m: None, lambda: _demande(maison=FRANCE), "Sceau|n'est pas celui"),
    (lambda m: None, lambda: _demande(maison="vassal-1"), "prince du pays"),
    (lambda m: _vacance(m), _demande, "vide"),
    (lambda m: None, lambda: _demande(maison=ZAB), "votre foi ne connaît personne"),
    (lambda m: _jauge(m, "sceau", 39.0), _demande, "Sceau"),
    (lambda m: _vider(m, SAVOIE), _demande, "florins"),
    (lambda m: _deposer(m, _demande()), _demande, "attend sa réponse"),
    (lambda m: I.recevoir_intention(m, _demande()), _demande, "déjà parti"),
    (lambda m: m.empire.demandes.update({SAVOIE: JOUR - 100}), _demande, "265 jours à attendre"),
    (lambda m: P._excommunier(m, SAVOIE, P.COLERE), _demande, "excommunié"),
    (lambda m: _elever(m, SAVOIE, E.ROI), _demande, "n'est pas celui"),
]


@pytest.mark.parametrize("preparer, intention, motif", REFUS, ids=[f"{i}-{motif[:14]}" for i, (_p, _i, motif) in enumerate(REFUS)])
def test_un_titre_impossible_est_refuse_avec_sa_raison(monde, sans_seuil, preparer, intention, motif):
    _prete(monde)
    preparer(monde)
    refus = _refus(monde, intention())
    assert re.search(motif, refus), refus
    assert not _illisible(refus) or "inconnu" in refus


def test_l_empereur_qui_accepte_recoit_les_florins_et_le_comte_devient_duc(monde, sans_seuil):
    _prete(monde)
    voisin = next(m for m in D.Lecture(monde).voisins(10433) if m not in (SAVOIE, None))
    avant, tresor, sceau = J.etat(monde, SAVOIE, J.charger_regles()), MO.tresor_de(monde, SAVOIE), REGLES.demandes[E.DUC]["sceau"]
    florins = E.florins_d_un_titre(monde, SAVOIE, E.DUC)
    assert florins == pytest.approx(12 * GA.recettes_du_mois(monde, SAVOIE), abs=1)
    _deposer(monde, _demande())
    demande = monde.demandes[-1]
    assert (demande.sorte, demande.de, demande.a, demande.titre) == (E.TITRE, SAVOIE, BOHEME, {"titre": E.DUC, "florins": florins})
    assert J.etat(monde, SAVOIE, J.charger_regles())["sceau"] == avant["sceau"] - sceau and MO.tresor_de(monde, SAVOIE) == tresor and E.degre(monde, SAVOIE) == 1
    json.dumps(demande.en_document())
    _deposer(monde, {"type": I.TYPE_REPONDRE_A_UNE_DEMANDE, "maison": BOHEME, "demande": demande.identifiant, "accepte": True})
    apres = J.etat(monde, SAVOIE, J.charger_regles())
    assert E.dire_le_titre(monde, SAVOIE) == "Duc" and MO.tresor_de(monde, SAVOIE) == tresor - florins and _ecart(monde) == pytest.approx(0, abs=1e-6)
    assert monde.monnaie.en_route and apres[E.RENOM] == avant[E.RENOM] + 15 and apres[E.DROIT] == avant[E.DROIT] + 5
    assert _souvenirs(monde, SAVOIE, BOHEME)[D.TITRE_ACCORDE] > 0 > _souvenirs(monde, GENEVE, SAVOIE)[D.TITRE_ENVIE]
    assert voisin and [(f["sorte"], f["maison"], f["titre"]) for f in monde.empire.faits] == [(E.ELEVE, SAVOIE, E.DUC)]
    assert E.titre_suivant(monde, SAVOIE) == E.ROI


def test_un_voisin_de_meme_rang_ne_jalouse_pas(monde, sans_seuil):
    """Milan est déjà duché : un comte de plus à son rang ne lui prend rien."""
    assert D.Lecture(monde).se_touchent(SAVOIE, GENEVE) and MILAN in {m for cid in D.Lecture(monde).cellules(SAVOIE) for m in D.Lecture(monde).voisins(cid)}
    E.elever(monde, SAVOIE, E.DUC, BOHEME)
    assert D.TITRE_ENVIE not in _souvenirs(monde, MILAN, SAVOIE) and D.TITRE_ENVIE in _souvenirs(monde, GENEVE, SAVOIE)


def test_un_refus_se_retient_et_l_on_attend_un_an(monde, sans_seuil):
    _prete(monde)
    _deposer(monde, _demande())
    tresor = MO.tresor_de(monde, SAVOIE)
    _deposer(monde, {"type": I.TYPE_REPONDRE_A_UNE_DEMANDE, "maison": BOHEME, "demande": monde.demandes[-1].identifiant, "accepte": False})
    assert E.degre(monde, SAVOIE) == 1 and MO.tresor_de(monde, SAVOIE) == tresor and D.TITRE_REFUSE in _souvenirs(monde, SAVOIE, BOHEME)
    assert "à attendre" in _refus(monde, _demande())
    monde.ticks_ecoules += AN
    _jauge(monde, "sceau", 300.0)
    I.recevoir_intention(monde, _demande())


def test_une_demande_sans_reponse_s_eteint(monde, sans_seuil):
    _prete(monde)
    _deposer(monde, _demande())
    jours = D.jours_pour_repondre(E.TITRE)
    assert jours == REGLES.reponse["jours_pour_repondre"]
    monde.ticks_ecoules += jours + 1
    D.avancer(monde)
    assert monde.demandes[-1].etat not in (D.EN_ATTENTE, D.ACCEPTEE) and E.degre(monde, SAVOIE) == 1


@pytest.mark.parametrize("changer", [
    lambda m: _vider(m, SAVOIE), lambda m: _vacance(m), lambda m: _elever(m, SAVOIE, E.ROI), lambda m: setattr(m.empire, "empereur", AUTRICHE)],
    ids=["tresor", "trone_vide", "deja_plus_haut", "un_autre_empereur"])
def test_un_oui_qui_ne_tient_plus_ne_change_rien(monde, sans_seuil, changer):
    _prete(monde)
    _deposer(monde, _demande())
    changer(monde)
    titres, tresor = dict(monde.empire.titres), MO.tresor_de(monde, SAVOIE)
    demande = monde.demandes[-1]
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, {"type": I.TYPE_REPONDRE_A_UNE_DEMANDE, "maison": BOHEME, "demande": demande.identifiant, "accepte": True})
    assert not _illisible(str(refus.value))
    D._clore(monde, demande, D.ACCEPTEE)
    assert monde.empire.titres == titres and MO.tresor_de(monde, SAVOIE) == tresor


def test_un_pape_eleve_le_jour_meme_et_les_florins_vont_a_rome(monde, sans_seuil):
    _prete(monde, PADOUE)
    _jauge(monde, "sceau", 300.0, PADOUE)
    _doter(monde, PADOUE, 60_000)
    avant, florins = monde.monnaie.bourses[ROME][0], E.florins_d_un_titre(monde, PADOUE, E.DUC)
    lecture = D.Lecture(monde)
    assert florins > 0 and lecture.loyaute(PADOUE, P.CLERGE) < REGLES.reponse["loyaute_du_clerge"]
    assert "clergé" in _refus(monde, _demande(maison=PADOUE))
    from sim import ordres
    ordres.retenir(monde, PADOUE, P.CLERGE, "essai", "Essai", 60, 5)
    _deposer(monde, _demande(maison=PADOUE))
    assert E.dire_le_titre(monde, PADOUE) == "Duc" and monde.monnaie.bourses[ROME][0] == avant + florins and _ecart(monde) == pytest.approx(0, abs=1e-6)
    assert not [d for d in monde.demandes if d.sorte == E.TITRE] and monde.empire.faits[-1]["par"] == "rome"


def test_ce_que_pese_un_titre_se_lit_raison_par_raison(monde, sans_seuil):
    """L'opinion et le Renom pèsent ; un prince qui touche le pays s'en méfie ; l'ennemi d'un allié ne reçoit rien."""
    _prete(monde)

    def peser():
        demande = D.Demande(0, E.TITRE, SAVOIE, E.empereur_de(monde), monde.ticks_ecoules, titre={"titre": E.DUC, "florins": 1})
        return D.peser_une_demande(D.Lecture(monde), demande)

    lu = peser()
    assert lu["total"] == pytest.approx(sum(r["points"] for r in lu["raisons"])) and not lu["accepte"]
    assert {r["regle"] for r in lu["raisons"]} == {"engagement", "opinion", "renom", "florins"} and all(r["nom"] for r in lu["raisons"])
    _aimer(monde, BOHEME, SAVOIE, 40)
    assert peser()["accepte"]
    monde.empire.empereur = MILAN
    _aimer(monde, MILAN, SAVOIE, 40)
    pres = {r["regle"]: r["points"] for r in peser()["raisons"]}
    assert pres["voisin"] == REGLES.reponse["voisin"] and "ennemi_d_un_allie" not in pres


# --- L'élection de 1400 ------------------------------------------------------------------------------------------------

def test_les_electeurs_convoquent_deposent_et_votent_aux_dates_de_l_histoire(monde):
    dates, venceslas = EN_1400.deposition, monde.empire.personne
    assert (dates.convocation, dates.depose, dates.vote) == (150, 231, 232)
    _aller(monde, dates.convocation - 1)
    assert monde.empire.election is None
    _aller(monde, dates.convocation)
    ouverte = monde.empire.election
    assert (ouverte.cause, ouverte.vote) == (E.DEPOSITION, dates.vote) and E.empereur_de(monde) == BOHEME
    _un_homme_fait(monde, PALATINAT, talents=(9, 10, 7))
    _jauge(monde, "sceau", 100.0, PALATINAT)
    _deposer(monde, {"type": GE.SE_PRESENTER, "maison": PALATINAT})
    _aller(monde, dates.depose)
    assert E.empereur_de(monde) is None and monde.empire.depose == venceslas and monde.empire.election is not None
    _aller(monde, dates.vote)
    assert E.empereur_de(monde) == PALATINAT and monde.empire.election is None and monde.empire.personne == F.chef_de(monde, PALATINAT).id
    assert [f["sorte"] for f in monde.empire.faits] == [E.VACANCE, E.CANDIDAT, E.DEPOSE, E.ELU] and monde.empire.faits[-1]["voix"] >= 2
    assert D.VOIX_DONNEE in _souvenirs(monde, PALATINAT, MAYENCE)


def test_un_autre_empereur_que_venceslas_n_est_pas_depose(monde):
    """Le rail pose un fait de 1400 : si le monde a déjà changé d'empereur, il ne joue pas."""
    monde.empire.empereur, monde.empire.personne, monde.empire.depuis = AUTRICHE, F.chef_de(monde, AUTRICHE).id, 100
    for tick in range(149, 240):
        _aller(monde, tick)
    assert monde.empire.election is None and E.empereur_de(monde) == AUTRICHE and not monde.empire.faits


def test_sans_candidat_le_trone_reste_vide_et_les_electeurs_se_retrouvent(monde):
    for tick in (150, 231, 232):
        _aller(monde, tick)
    assert E.empereur_de(monde) is None and monde.empire.election.vote == 232 + REGLES.election["jours_de_vacance"]
    assert monde.empire.faits[-1]["sorte"] == E.SANS_ELU


# --- Qui se présente, qui vote -------------------------------------------------------------------------------------------

def _present(maison=SAVOIE) -> dict:
    return {"type": GE.SE_PRESENTER, "maison": maison}


def _soutien(candidat, maison=SAVOIE) -> dict:
    return {"type": GE.SOUTENIR_UN_CANDIDAT, "maison": maison, "candidat": candidat}


SE_PRESENTER = [
    (lambda m: setattr(m.empire, "election", None), "n'est pas à prendre"),
    (lambda m: _elever(m, SAVOIE, "comte"), "un duc ou un roi"),
    (lambda m: m.eglise.obediences.pop(SAVOIE), "catholique"),
    (lambda m: P._excommunier(m, SAVOIE, P.COLERE), "excommunié"),
    (lambda m: _un_homme_fait(m, SAVOIE, naissance=m.ticks_ecoules - 9 * AN), "homme fait"),
    (lambda m: _un_homme_fait(m, SAVOIE, sexe=F.FEMME), "homme fait"),
    (lambda m: setattr(m.empire, "depose", F.chef_de(m, SAVOIE).id), "un autre que vous"),
    (lambda m: _deposer(m, _present()), "déjà candidat"),
    (lambda m: _jauge(m, "sceau", 14.0), "Sceau"),
]


@pytest.mark.parametrize("preparer, motif", SE_PRESENTER, ids=[motif[:14] for _p, motif in SE_PRESENTER])
def test_qui_ne_peut_pas_se_presenter_lit_pourquoi(monde, preparer, motif):
    _elever(monde, SAVOIE)
    _un_homme_fait(monde, SAVOIE)
    _vacance(monde)
    preparer(monde)
    refus = _refus(monde, _present())
    assert motif in refus and not _illisible(refus)


SOUTENIR = [
    (lambda m: setattr(m.empire, "election", None), SAVOIE, AUTRICHE, "n'est pas à prendre"),
    (lambda m: None, FRANCE, AUTRICHE, "n'est pas de l'Empire"),
    (lambda m: None, SAVOIE, SAXE, "pas candidat"),
    (lambda m: None, SAVOIE, 12, "candidat inconnu"),
    (lambda m: None, AUTRICHE, AUTRICHE, "vous-même"),
    (lambda m: _deposer(m, _soutien(AUTRICHE)), SAVOIE, AUTRICHE, "déjà un candidat"),
    (lambda m: _jauge(m, "sceau", 9.0), SAVOIE, AUTRICHE, "Sceau"),
]


@pytest.mark.parametrize("preparer, maison, candidat, motif", SOUTENIR, ids=[motif[:14] for *_r, motif in SOUTENIR])
def test_qui_ne_peut_pas_soutenir_un_candidat_lit_pourquoi(monde, preparer, maison, candidat, motif):
    _vacance(monde, AUTRICHE)
    preparer(monde)
    refus = _refus(monde, _soutien(candidat, maison))
    assert motif in refus and (not _illisible(refus) or "inconnu" in refus)


def test_chaque_electeur_vote_pour_celui_qui_pese_le_plus(monde):
    _vacance(monde, AUTRICHE, PALATINAT)
    for maison in (AUTRICHE, PALATINAT):
        _un_homme_fait(monde, maison)
    for electeur in EN_1400.electeurs:
        _aimer(monde, electeur, AUTRICHE, 60 if electeur in (SAXE, BRANDEBOURG) else 0)
        if electeur != PALATINAT:
            _aimer(monde, electeur, PALATINAT, 0 if electeur in (SAXE, BRANDEBOURG) else 50)
    lecture = D.Lecture(monde)
    votes = {e: E.vote_de(lecture, e) for e in EN_1400.electeurs}
    assert votes == {SAXE: AUTRICHE, BRANDEBOURG: AUTRICHE, **{e: PALATINAT for e in (MAYENCE, COLOGNE, TREVES, PALATINAT, BOHEME)}}
    for electeur, voulu in votes.items():
        pese = {m: E.peser_un_candidat(lecture, electeur, m) for m in (AUTRICHE, PALATINAT)}
        assert max(pese, key=lambda m: pese[m]["total"]) == voulu and all(r["nom"] and r["points"] for lu in pese.values() for r in lu["raisons"])
    assert [(m, len(voix)) for m, voix in E.depouiller(lecture)] == [(PALATINAT, 5), (AUTRICHE, 2)]


def test_un_candidat_que_nul_ne_veut_n_a_pas_de_voix(monde):
    _vacance(monde, AUTRICHE)
    for electeur in EN_1400.electeurs:
        _aimer(monde, electeur, AUTRICHE, -90)
    assert E.depouiller(D.Lecture(monde)) == [(AUTRICHE, [])]
    _aller(monde, monde.empire.election.vote)
    assert E.empereur_de(monde) is None and monde.empire.election is not None


def test_un_appui_de_l_empire_compte_et_celui_d_un_electeur_est_sa_voix(monde):
    _vacance(monde, AUTRICHE, PALATINAT)
    avant = E.peser_un_candidat(D.Lecture(monde), MAYENCE, AUTRICHE)["total"]
    _deposer(monde, _soutien(AUTRICHE))
    lecture = D.Lecture(monde)
    assert E.peser_un_candidat(lecture, MAYENCE, AUTRICHE)["total"] == avant + REGLES.voix["appui"] and monde.empire.election.appuis == {SAVOIE: AUTRICHE}
    assert E.vote_de(lecture, PALATINAT) == PALATINAT
    _jauge(monde, "sceau", 50.0, SAXE)
    voulu = AUTRICHE if E.vote_de(lecture, SAXE) == PALATINAT else PALATINAT
    _deposer(monde, _soutien(voulu, SAXE))
    assert E.vote_de(D.Lecture(monde), SAXE) == voulu
    # Son appui est une voix : il ne pèse pas une seconde fois pour les autres.
    assert E.peser_un_candidat(D.Lecture(monde), MAYENCE, AUTRICHE)["total"] == avant + REGLES.voix["appui"]


def test_le_joueur_electeur_ne_vote_que_pour_qui_il_a_choisi(monde):
    _vacance(monde, AUTRICHE)
    _aimer(monde, SAXE, AUTRICHE, 80)
    assert E.vote_de(D.Lecture(monde), SAXE) == AUTRICHE
    monde.maison_du_joueur = SAXE
    assert E.vote_de(D.Lecture(monde), SAXE) is None
    _jauge(monde, "sceau", 50.0, SAXE)
    _deposer(monde, _soutien(AUTRICHE, SAXE))
    assert E.vote_de(D.Lecture(monde), SAXE) == AUTRICHE


def test_un_candidat_qui_ne_convient_plus_sort_du_vote(monde):
    _vacance(monde, AUTRICHE, PALATINAT)
    P._excommunier(monde, PALATINAT, P.COLERE)
    assert E.candidats(D.Lecture(monde)) == [AUTRICHE]


def test_il_faut_la_majorite_des_electeurs_et_le_dernier_des_candidats_se_retire(monde):
    """Trois princes se partagent sept voix. Nul n'en a quatre : celui qui en a le moins se retire, et ceux qui le voulaient votent
    pour un autre la fois suivante."""
    veulent = {AUTRICHE: (MAYENCE, COLOGNE, SAXE), PALATINAT: (TREVES, BRANDEBOURG), BAVIERE: (BOHEME,)}
    for candidat, siens in veulent.items():
        _un_homme_fait(monde, candidat)
        for electeur in EN_1400.electeurs:
            if electeur != candidat:
                _aimer(monde, electeur, candidat, 80 if electeur in siens else 40 if (electeur, candidat) == (BOHEME, AUTRICHE) else 0)
    _vacance(monde, *veulent)
    _deposer(monde, _soutien(BAVIERE))
    lecture = D.Lecture(monde)
    assert E.voix_pour_elire(lecture) == 4 and {m: len(voix) for m, voix in E.depouiller(lecture)} == {AUTRICHE: 3, PALATINAT: 3, BAVIERE: 1}
    premier = monde.empire.election.vote
    _aller(monde, premier)
    ouverte = monde.empire.election
    assert E.empereur_de(monde) is None and ouverte.vote == premier + REGLES.election["jours_de_vacance"]
    assert (set(ouverte.candidats), ouverte.ecartes, ouverte.appuis) == ({AUTRICHE, PALATINAT}, (BAVIERE,), {})
    assert (monde.empire.faits[-1]["sorte"], monde.empire.faits[-1]["maison"]) == (E.SANS_ELU, BAVIERE)
    _jauge(monde, "sceau", 100.0, BAVIERE)
    refus = _refus(monde, {"type": GE.SE_PRESENTER, "maison": BAVIERE})
    assert "écarté" in refus and not _illisible(refus)
    _aller(monde, ouverte.vote)
    assert E.empereur_de(monde) == AUTRICHE and monde.empire.faits[-1]["voix"] == 4


def test_un_candidat_seul_garde_sa_place_apres_un_vote_sans_majorite(monde):
    _un_homme_fait(monde, AUTRICHE)
    for electeur in EN_1400.electeurs:
        _aimer(monde, electeur, AUTRICHE, 80 if electeur in (MAYENCE, COLOGNE, SAXE) else -80)
    _vacance(monde, AUTRICHE)
    _aller(monde, monde.empire.election.vote)
    assert E.empereur_de(monde) is None and set(monde.empire.election.candidats) == {AUTRICHE} and monde.empire.election.ecartes == ()


def test_la_majorite_suit_le_nombre_des_electeurs_qui_restent(monde, monkeypatch):
    lecture, tous = D.Lecture(monde), EN_1400.electeurs
    for restent, voulues in ((7, 4), (6, 4), (5, 3), (1, 1)):
        monkeypatch.setattr(EN_1400, "electeurs", tous[:restent])
        assert E.voix_pour_elire(lecture) == voulues


def test_l_empereur_se_souvient_de_qui_l_a_voulu(monde):
    for maison in (AUTRICHE, BAVIERE):
        _un_homme_fait(monde, maison)
    _vacance(monde, AUTRICHE, BAVIERE)
    for electeur in EN_1400.electeurs:
        _aimer(monde, electeur, AUTRICHE, 60)
        _aimer(monde, electeur, BAVIERE, -90)
    _deposer(monde, _soutien(BAVIERE))
    _aller(monde, monde.empire.election.vote)
    assert E.empereur_de(monde) == AUTRICHE and monde.empire.faits[-1]["voix"] == 7
    assert D.VOIX_REFUSEE in _souvenirs(monde, AUTRICHE, SAVOIE) and all(D.VOIX_DONNEE in _souvenirs(monde, AUTRICHE, e) for e in EN_1400.electeurs)


# --- La fin d'un empereur ---------------------------------------------------------------------------------------------------

def test_le_trone_se_vide_quand_l_empereur_meurt(monde):
    F.ecrire(monde.famille, replace(F.chef_de(monde, BOHEME), id="personne-essai"))
    monde.chefs = {**monde.chefs, BOHEME: {**monde.chefs[BOHEME], "personnage": "personne-essai"}}
    assert F.chef_de(monde, BOHEME).id == "personne-essai"
    monde.ticks_ecoules = JOUR + 1
    E.avancer(monde)
    assert E.empereur_de(monde) == BOHEME, "le tick ne lit pas les personnes"
    J.avant_le_tick(monde)
    assert E.empereur_de(monde) is None and monde.empire.election.cause == E.MORT and monde.empire.election.vote == JOUR + 1 + REGLES.election["jours_de_vacance"]
    assert monde.empire.depose is None
    # Les électeurs n'ont plus à déposer personne.
    for tick in (150, 151):
        _aller(monde, tick)
    assert monde.empire.election is not None and [f["sorte"] for f in monde.empire.faits] == [E.VACANCE, E.SANS_ELU]


def test_un_empereur_sans_terre_perd_l_empire(monde):
    for cellule in monde.cells.values():
        for lieu in cellule.lieux:
            if lieu.maitre is not None and D.Lecture(monde).tete(lieu.maitre) == BOHEME:
                ecrire_maitre(lieu, SAVOIE)
    _aller(monde, 91)
    assert E.empereur_de(monde) == BOHEME
    _aller(monde, 120)
    assert E.empereur_de(monde) is None and monde.empire.election.cause == E.SANS_TERRE


# --- Ce que le monde garde ------------------------------------------------------------------------------------------------------

def test_l_empire_et_l_eglise_se_sauvent_et_se_relisent(monde):
    _elever(monde, SAVOIE)
    _un_homme_fait(monde, SAVOIE)
    _vacance(monde, AUTRICHE)
    _deposer(monde, _present())
    P._excommunier(monde, MILAN, P.GUERRE)
    relu = pickle.loads(pickle.dumps(monde))
    assert relu.to_dict() == monde.to_dict() and json.dumps(monde.to_dict()["empire"]) and json.dumps(monde.to_dict()["eglise"])
    assert monde.to_dict()["empire"]["election"]["candidats"].keys() == {AUTRICHE, SAVOIE} and MILAN in monde.to_dict()["eglise"]["excommunies"]
    assert sauvegarde


def test_les_vieux_faits_s_oublient(monde):
    E.noter(monde.empire, 0, E.ELU, SAVOIE)
    E.noter(monde.empire, 6 * AN, E.ELU, MILAN)
    assert [f["maison"] for f in monde.empire.faits] == [MILAN]
