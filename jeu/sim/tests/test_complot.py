"""Les complots d'une cour (`sim/complot.py`), leurs événements (`sim/evenements.py`), leurs gestes et leur IA.

- Un complot demande une ambition, une rancune, des complices et une occasion ; ôter l'une l'empêche de naître.
- Il laisse des signes, réussit ou échoue par ce que le monde porte, s'apaise avec la rancune ou se défait.
- Ce qui est découvert ou manqué se tranche ; écarter quelqu'un se paie, et il revient.
- Le joueur et l'IA passent par les mêmes intentions ; la partie sauvée et la même graine rendent la même suite.
"""
import collections
import copy
import json
import math
import random
import tomllib
import zlib
from dataclasses import replace
from types import SimpleNamespace

import pytest

import sim.constants as c
from sim import complot as K, conseil as CS, cour as C, engine, evenements as E, famille as F, famille_ia as IAF
from sim import famille_servie as S, famille_vie as V, gestes_de_la_cour as G, heritage as H, ia as IA
from sim import intentions as I, jauges as J, mariage as M, monnaie as MO, sauvegarde as SV
from sim.tests.test_famille_vie import _changer, _ne, _personne
from sim.world import World

SAVOIE, FRANCE = "grande-12", "grande-3"
AMEDEE, MARIE, BONNE = "personne-grande-12", "personne-marie-bourgogne", "personne-bonne-savoie"
AN = c.CALENDAR_DAYS_PER_YEAR
MOIS = c.FENETRE_FLUX_TICKS
FRERE, AMI, FILS, TRESORIER = "personne-frere", "personne-ami", "personne-fils", "tresorier"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


def _remplacer(regles):
    """`(chemin, valeur)` sur une copie des règles, dictionnaires et objets confondus."""
    def regler(chemin, valeur):
        objet = regles
        for cle in chemin[:-1]:
            objet = objet[cle] if isinstance(objet, dict) else getattr(objet, cle)
        if isinstance(objet, dict):
            objet[chemin[-1]] = valeur
        else:
            setattr(objet, chemin[-1], valeur)
    return regler


@pytest.fixture
def regler(monkeypatch):
    regles = copy.deepcopy(K.charger_regles())
    monkeypatch.setattr(K, "charger_regles", lambda: regles)
    return _remplacer(regles)


@pytest.fixture
def calme(monkeypatch):
    """Aucune rencontre : seule l'épreuve pose des souvenirs."""
    regles = copy.deepcopy(C.charger_regles())
    regles.rencontres["par_mois"] = 0
    monkeypatch.setattr(C, "charger_regles", lambda: regles)


@pytest.fixture
def monde(depart):
    """La Savoie d'un chef de quarante ans, sans caractère dans la maison, au trésor plein."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = MOIS
    _changer(monde, AMEDEE, naissance=MOIS - 40 * AN, talents=(5.0, 5.0, 5.0))
    _changer(monde, MARIE, naissance=MOIS - 35 * AN)
    for individu in F.vivants(monde, SAVOIE):
        _changer(monde, individu.id, traits=())
    monde.monnaie.tresors[SAVOIE] = 10_000.0
    return monde


def _penser(monde, de, vers, points):
    """Pose une opinion de tant de points en plus de ce que le monde dit déjà, d'un seul souvenir."""
    cause = C.ENTENTE if points > 0 else C.QUERELLE
    monde.cour.souvenirs.setdefault(de, {})[vers] = (C.Souvenir(cause, points, monde.ticks_ecoules, monde.ticks_ecoules + AN),)


def _homme(monde, identifiant, age=30, traits=(), **plus):
    nom = identifiant.removeprefix("personne-").title()
    _ne(monde, identifiant, age, prenom=nom, nom=f"{nom} de Savoie", **plus)
    _changer(monde, identifiant, traits=traits)
    return identifiant


def _femme(monde, identifiant, age=30, **plus):
    return _homme(monde, identifiant, age, sexe=F.FEMME, **plus)


def _droit(monde, ecart):
    """Porte le Droit de la Savoie à `ecart` de son neutre."""
    regles = J.charger_regles()
    neutre = regles.jauges["droit"]["neutre"]
    J.deplacer_les_jauges(monde, SAVOIE, {"droit": neutre + ecart - J.etat(monde, SAVOIE, regles)["droit"]}, regles)


def _complice(monde, meneur, cible, identifiant=AMI, sexe=F.HOMME):
    _homme(monde, identifiant, sexe=sexe)
    _penser(monde, identifiant, meneur, 60)
    _penser(monde, identifiant, cible, -40)
    return identifiant


def _pretendant(monde):
    """Un frère ambitieux qui hait le chef, un ami à lui, et un Droit mince : de quoi réclamer la place. Le fils du chef
    ôte l'occasion d'un chef sans héritier."""
    _homme(monde, FILS, age=4, pere=AMEDEE)
    _homme(monde, FRERE, pere=_personne(monde, AMEDEE).pere, traits=("ambitieux",))
    _penser(monde, FRERE, AMEDEE, -80)
    _complice(monde, FRERE, AMEDEE)
    _droit(monde, -20)
    return FRERE, AMEDEE


def _empoisonneuse(monde):
    """Marie hait Amédée, qui est malade ; une amie la suivrait, qui ne saurait réclamer la place."""
    _penser(monde, MARIE, AMEDEE, -80)
    _complice(monde, MARIE, AMEDEE, sexe=F.FEMME)
    _changer(monde, AMEDEE, mal="goutte", mal_depuis=0)
    return MARIE, AMEDEE


def _voleur(monde):
    """Le trésorier hait le chef, qui ne sait pas compter."""
    _homme(monde, FRERE)
    CS.nommer(monde, SAVOIE, TRESORIER, FRERE)
    _changer(monde, AMEDEE, talents=(1.0, 5.0, 5.0))
    _penser(monde, FRERE, AMEDEE, -80)
    return FRERE, AMEDEE


SCENES = {K.VOLER: _voleur, K.RECLAMER: _pretendant, K.TUER: _empoisonneuse}


def _poser_un_complot(monde, sorte, meneur, cible, signes=0, complices=(), maison=SAVOIE, identifiant=1, florins=0.0):
    """Pose un complot en cours, ses `signes` premiers signes vus à dix jours l'un de l'autre, le dernier ce jour même."""
    regles, lecture = K.charger_regles(), C.Lecture(monde, maison)
    noms = {i: monde.famille.personnes[i].nom for i in (meneur, cible, *complices)}
    raisons = [{cle: r[cle] for cle in ("cause", "nom", "points")} for r in lecture.raisons(meneur, cible)]
    ambition = {K.VOLER: K.CHARGE, K.RECLAMER: K.HERITIER, K.TUER: K.HAINE}[sorte]
    occasion = next(iter(regles.sortes[sorte].occasions))
    motifs = {"ambitions": [{"cle": ambition, "nom": regles.ambitions[ambition]}],
              "rancune": {"envers": cible, "total": lecture.total(raisons), "raisons": raisons},
              "complices": [{"cle": i, "nom": noms[i]} for i in complices],
              "occasions": [{"cle": occasion, "nom": regles.occasions[occasion]}], "vise_le_chef": True, "noms": noms}
    vus = tuple((monde.ticks_ecoules - 10 * (signes - 1 - rang), texte)
                for rang, texte in enumerate(regles.sortes[sorte].signes[:signes]))
    complot = K.Complot(identifiant, sorte, maison, meneur, cible, tuple(complices), monde.ticks_ecoules - 20, motifs,
                        signes=vus, florins=florins)
    monde.cour.complots = {**monde.cour.complots, maison: complot}
    return complot


@pytest.fixture
def scene(monde, regler, calme):
    """`scene(sorte)` : le décor de la sorte, et rien qui la fasse naître sans lui. Un complot naît dès qu'il le peut."""
    regler(("regles", "naissance_par_mois"), 1)
    for sorte in K.SORTES:
        regler(("sortes", sorte, "signe"), 0)

    def poser(sorte):
        return SCENES[sorte](monde)

    return poser


def _mois(monde, maison=SAVOIE, fois=1) -> bool:
    """`fois` mois de complots, trente jours plus loin chacun."""
    change = False
    for _ in range(fois):
        monde.ticks_ecoules += MOIS
        change = K.un_mois(C.Lecture(monde, maison)) or change
    return change


def _naitre(monde, sorte, maison=SAVOIE):
    assert not _mois(monde, maison)
    complot = monde.cour.complots[maison]
    assert complot.sorte == sorte
    return complot


def _issue(monde):
    affaire = monde.cour.affaires[-1]
    assert not monde.cour.complots
    return affaire.issue


def _causes(monde, de, vers) -> set:
    return {s.cause for s in monde.cour.souvenirs.get(de, {}).get(vers, ())}


def _faits(monde, sorte) -> list:
    return [f for f in monde.famille.chronique if f["sorte"] == sorte]


# ---------- La naissance ----------

@pytest.mark.parametrize("sorte, ambitions, occasion", [
    (K.VOLER, [K.CHARGE], K.COMPTES), (K.RECLAMER, [K.AMBITIEUX, K.HERITIER], K.DROIT_MINCE),
    (K.TUER, [K.HAINE], K.MALADE)])
def test_chaque_sorte_nait_et_dit_ses_motifs(monde, scene, sorte, ambitions, occasion):
    meneur, cible = scene(sorte)
    complot = _naitre(monde, sorte)
    regles = K.charger_regles()
    assert (complot.meneur, complot.cible, complot.maison, complot.mois, complot.signes) == (meneur, cible, SAVOIE, 0, ())
    assert complot.debut == monde.ticks_ecoules and complot.identifiant == monde.cour.complots_nes == 1
    assert [a["cle"] for a in complot.motifs["ambitions"]] == ambitions
    assert occasion in [o["cle"] for o in complot.motifs["occasions"]]
    assert all(o["nom"] == regles.occasions[o["cle"]] for o in complot.motifs["occasions"])
    rancune = complot.motifs["rancune"]
    assert rancune["envers"] == AMEDEE and rancune["total"] <= -25
    assert rancune["total"] == pytest.approx(max(-100, sum(r["points"] for r in rancune["raisons"]))) and all(
        r["nom"] for r in rancune["raisons"])
    assert [x["cle"] for x in complot.motifs["complices"]] == list(complot.complices)
    assert (AMI in complot.complices) == (sorte != K.VOLER)


def _apaiser(monde, meneur):
    _penser(monde, meneur, AMEDEE, 90)


def _sans_complice(monde, meneur):
    _penser(monde, AMI, AMEDEE, 60)


def _loyal(monde, meneur):
    _changer(monde, meneur, traits=("loyal",))


def _complice_loyal(monde, meneur):
    _changer(monde, AMI, traits=("loyal",))


def _ecarte(monde, meneur):
    monde.cour.ecartes[meneur] = {"comment": K.ELOIGNER, "maison": SAVOIE, "depuis": 0, "par": AMEDEE}


def _sans_droit_mince(monde, meneur):
    _droit(monde, 0)


def _contestation(monde, meneur):
    monde.famille.contestations[SAVOIE] = {"pretendant": meneur, "depuis": 0}


def _fils_du_chef(monde, meneur):
    _changer(monde, meneur, pere=AMEDEE)


def _gueri(monde, meneur):
    _changer(monde, AMEDEE, mal=None, mal_depuis=None)


def _bon_comptable(monde, meneur):
    _changer(monde, AMEDEE, talents=(5.0, 5.0, 5.0))


def _sans_charge(monde, meneur):
    monde.famille.conseils[SAVOIE] = {}


def _sans_ambition(monde, meneur):
    _changer(monde, meneur, traits=())


@pytest.mark.parametrize("sorte, oter", [
    (K.VOLER, _apaiser), (K.VOLER, _loyal), (K.VOLER, _bon_comptable), (K.VOLER, _sans_charge), (K.VOLER, _ecarte),
    (K.RECLAMER, _apaiser), (K.RECLAMER, _sans_complice), (K.RECLAMER, _complice_loyal), (K.RECLAMER, _loyal),
    (K.RECLAMER, _sans_droit_mince), (K.RECLAMER, _contestation), (K.RECLAMER, _fils_du_chef), (K.RECLAMER, _ecarte),
    (K.TUER, _apaiser), (K.TUER, _sans_complice), (K.TUER, _complice_loyal), (K.TUER, _loyal), (K.TUER, _gueri),
    (K.TUER, _ecarte)])
def test_chaque_condition_retiree_l_empeche_de_naitre(monde, scene, sorte, oter):
    meneur, _cible = scene(sorte)
    oter(monde, meneur)
    _mois(monde)
    assert not [k for k in monde.cour.complots.values() if k.meneur == meneur and k.sorte == sorte]


@pytest.mark.parametrize("occasion, offrir", [
    (K.SANS_FILS, lambda monde: _changer(monde, FILS, mort=0, cause="fievre")),
    (K.CHEF_VIEUX, lambda monde: _changer(monde, AMEDEE, naissance=monde.ticks_ecoules - 50 * AN)),
    (K.MINEUR, lambda monde: _changer(monde, AMEDEE, naissance=monde.ticks_ecoules - 15 * AN)),
    (K.REGNE_JEUNE, lambda monde: monde.famille.regnes.update({SAVOIE: {"depuis": 0, "titre": "fils", "avant": None}}))])
def test_chaque_occasion_du_monde_suffit_a_reclamer(monde, scene, occasion, offrir):
    scene(K.RECLAMER)
    _sans_droit_mince(monde, FRERE)
    lecture = C.Lecture(monde, SAVOIE)
    assert K._occasions(lecture, K.RECLAMER, lecture.chef) == []
    offrir(monde)
    lecture = C.Lecture(monde, SAVOIE)
    assert K._occasions(lecture, K.RECLAMER, lecture.chef) == [occasion]


def test_un_heritier_sans_ambition_ni_rang_ne_reclame_pas(monde, scene, regler):
    meneur, _cible = scene(K.RECLAMER)
    _sans_ambition(monde, meneur)
    regler(("regles", "rang_d_un_ambitieux"), 0)
    _mois(monde)
    assert monde.cour.complots == {}
    # Contre-épreuve : le rang seul lui donne de l'ambition.
    regler(("regles", "rang_d_un_ambitieux"), 2)
    assert [a["cle"] for a in _naitre(monde, K.RECLAMER).motifs["ambitions"]] == [K.HERITIER]


def test_un_seul_par_maison_la_rancune_la_plus_forte_et_l_attente_apres_la_fin(monde, scene, regler):
    scene(K.TUER)
    # Une femme : un homme du sang pourrait aussi réclamer la place.
    _femme(monde, "personne-voleur")
    CS.nommer(monde, SAVOIE, TRESORIER, "personne-voleur")
    _changer(monde, AMEDEE, talents=(1.0, 5.0, 5.0))
    _penser(monde, "personne-voleur", AMEDEE, -100)
    assert _naitre(monde, K.VOLER).meneur == "personne-voleur"
    _mois(monde)
    assert monde.cour.complots[SAVOIE].sorte == K.VOLER and monde.cour.complots_nes == 1
    V.mourir(monde, "personne-voleur", "fievre")
    _mois(monde)
    assert _issue(monde) == K.DISSOUS
    fin = monde.cour.affaires[-1].tick
    _mois(monde, fois=(360 // MOIS) - 1)
    assert monde.cour.complots == {} and monde.ticks_ecoules - fin < 360
    # Les rancunes posées se sont usées pendant l'attente.
    _empoisonneuse(monde)
    _mois(monde)
    assert monde.cour.complots[SAVOIE].sorte == K.TUER


def test_une_chance_par_mois_et_par_maison(monde, scene, regler):
    scene(K.TUER)
    regler(("regles", "naissance_par_mois"), 0)
    _mois(monde, fois=5)
    assert monde.cour.complots == {}


def test_un_enfant_heritier_se_vise_par_la_rancune_envers_le_chef(monde, scene):
    scene(K.TUER)
    # Le fils, enfant, passe avant un frère ambitieux qui en veut au chef et n'a rien contre l'enfant.
    fils = _homme(monde, "personne-fils", 8, pere=AMEDEE)
    _changer(monde, fils, mal="fievre", mal_depuis=0)
    _homme(monde, FRERE, pere=_personne(monde, AMEDEE).pere, traits=("ambitieux",))
    monde.cour.souvenirs.pop(MARIE)
    _penser(monde, FRERE, AMEDEE, -80)
    _penser(monde, AMI, FRERE, 60)
    _penser(monde, AMI, fils, -40)
    lecture = C.Lecture(monde, SAVOIE)
    possibles = {(meneur, cible): suite[1] for _r, meneur, sorte, cible, suite in K._possibles(lecture) if sorte == K.TUER}
    assert possibles[FRERE, fils] == AMEDEE


# ---------- La fin ----------

@pytest.mark.parametrize("sorte", K.SORTES)
def test_chaque_sorte_reussit(monde, scene, regler, sorte):
    meneur, cible = scene(sorte)
    regler(("sortes", sorte, "mois"), 2)
    regler(("regles", "chance_au_moins"), 1)
    regler(("regles", "chance_au_plus"), 1)
    _naitre(monde, sorte)
    _mois(monde)
    assert monde.cour.complots[SAVOIE].mois == 1
    change = _mois(monde)
    affaire = monde.cour.affaires[-1]
    assert (affaire.issue, affaire.chance, affaire.reponse) == (K.REUSSI, 1, None) and affaire.raisons
    assert affaire.noms[meneur] == _personne(monde, meneur).nom and change == (sorte == K.TUER)
    assert _faits(monde, K.COMPLOT) == [] and C.TRAHISON not in _causes(monde, cible, meneur)
    if sorte == K.RECLAMER:
        assert monde.famille.contestations[SAVOIE] == {"pretendant": meneur, "depuis": monde.ticks_ecoules}
        assert [f["personne"] for f in _faits(monde, H.CONTESTATION)] == [meneur]
        E.au_mois(monde)
        assert monde.evenements[SAVOIE]["personne"] == meneur
    elif sorte == K.TUER:
        mort = _personne(monde, cible)
        assert (mort.mort, mort.cause) == (monde.ticks_ecoules, "poison")
        assert F.chef_de(monde, SAVOIE).id != cible
        assert [S.dire_le_fait(monde.famille, f) for f in _faits(monde, V.MORT)] == [f"{mort.nom} meurt : empoisonné."]
    else:
        assert monde.famille.contestations == {} and E.attentes(monde, SAVOIE) == []


@pytest.mark.parametrize("sorte", K.SORTES)
def test_chaque_sorte_echoue_et_se_sait(monde, scene, regler, sorte):
    meneur, cible = scene(sorte)
    regler(("sortes", sorte, "mois"), 1)
    regler(("regles", "chance_au_moins"), 0)
    regler(("regles", "chance_au_plus"), 0)
    _naitre(monde, sorte)
    _mois(monde)
    assert _issue(monde) == K.ECHOUE and _personne(monde, cible).mort is None
    assert monde.famille.contestations == {} and C.TRAHISON in _causes(monde, cible, meneur)
    fait, = _faits(monde, K.COMPLOT)
    assert (fait["complot"], fait["issue"], fait["personne"], fait["autre"]) == (sorte, K.ECHOUE, meneur, cible)
    assert S.dire_le_fait(monde.famille, fait) == (
        f"Le complot de {_personne(monde, meneur).nom} contre {_personne(monde, cible).nom} a échoué le jour venu.")
    assert K.preuve(monde, SAVOIE, meneur) is monde.cour.affaires[-1]


@pytest.mark.parametrize("sorte", K.SORTES)
def test_chaque_sorte_se_decouvre_au_troisieme_signe(monde, scene, regler, sorte):
    meneur, cible = scene(sorte)
    regler(("sortes", sorte, "signe"), 1)
    regler(("regles", "signe_au_moins"), 1)
    regler(("regles", "signe_au_plus"), 1)
    _naitre(monde, sorte)
    _mois(monde, fois=2)
    signes = monde.cour.complots[SAVOIE].signes
    assert len(signes) == 2 and len({texte for _tick, texte in signes}) == 2
    assert all(texte in K.charger_regles().sortes[sorte].signes for _tick, texte in signes)
    assert signes[1][0] - signes[0][0] == MOIS
    _mois(monde)
    assert _issue(monde) == K.DECOUVERT and len(monde.cour.affaires[-1].complot.signes) == 3
    assert C.TRAHISON in _causes(monde, cible, meneur) and _faits(monde, K.COMPLOT)[0]["issue"] == K.DECOUVERT


@pytest.mark.parametrize("sorte", K.SORTES)
def test_chaque_sorte_s_apaise_avec_la_rancune(monde, scene, sorte):
    meneur, _cible = scene(sorte)
    _naitre(monde, sorte)
    _apaiser(monde, meneur)
    _mois(monde)
    assert _issue(monde) == K.APAISE and _faits(monde, K.COMPLOT) == []


def _mort_du_meneur(monde, meneur, cible):
    V.mourir(monde, meneur, "fievre")


def _meneur_parti(monde, meneur, cible):
    _changer(monde, meneur, maison=FRANCE)


def _meneur_ecarte(monde, meneur, cible):
    _ecarte(monde, meneur)


def _plus_de_charge(monde, meneur, cible):
    monde.famille.conseils[SAVOIE] = {}


def _devenu_chef(monde, meneur, cible):
    monde.chefs = {**monde.chefs, SAVOIE: {"personnage": meneur, "lacune": None}}


def _chef_change(monde, meneur, cible):
    nouveau = _homme(monde, "personne-successeur", 45)
    monde.chefs = {**monde.chefs, SAVOIE: {"personnage": nouveau, "lacune": None}}


@pytest.mark.parametrize("sorte, defaire", [
    (K.VOLER, _mort_du_meneur), (K.VOLER, _plus_de_charge), (K.VOLER, _chef_change), (K.VOLER, _meneur_ecarte),
    (K.RECLAMER, _meneur_parti), (K.RECLAMER, _devenu_chef), (K.RECLAMER, _chef_change), (K.TUER, _mort_du_meneur),
    (K.TUER, _chef_change), (K.TUER, _meneur_parti)])
def test_un_complot_sans_sa_condition_se_defait(monde, scene, sorte, defaire):
    meneur, cible = scene(sorte)
    _naitre(monde, sorte)
    defaire(monde, meneur, cible)
    _mois(monde)
    assert _issue(monde) == K.DISSOUS


def test_sans_occasion_il_attend_puis_renonce(monde, scene, regler):
    scene(K.TUER)
    regler(("sortes", K.TUER, "mois"), 2)
    regler(("regles", "mois_d_attente"), 3)
    _naitre(monde, K.TUER)
    _changer(monde, AMEDEE, mal=None, mal_depuis=None)
    _mois(monde, fois=4)
    assert monde.cour.complots[SAVOIE].mois == 4 and monde.cour.affaires == []
    _mois(monde)
    assert _issue(monde) == K.SANS_OCCASION


def test_la_chance_se_lit_ligne_par_ligne(monde, scene, regler):
    scene(K.TUER)
    regler(("sortes", K.TUER, "mois"), 1)
    _changer(monde, MARIE, talents=(5.0, 5.0, 9.0))
    _changer(monde, AMEDEE, talents=(5.0, 2.0, 5.0))
    _naitre(monde, K.TUER)
    # La goutte affaiblit qui garde la cour ; lu avant l'action, qui peut le tuer.
    garde = F.competences(_personne(monde, AMEDEE), monde.ticks_ecoules, J.charger_regles())["diplomatie"]
    _mois(monde)
    affaire = monde.cour.affaires[-1]
    lus = dict(affaire.raisons)
    assert lus["La chance d'une telle affaire"] == 0.15 and lus["Ses complices"] == pytest.approx(0.1)
    assert lus["La maladie de sa cible"] == 0.25
    assert lus["Son talent contre qui garde la cour"] == pytest.approx(0.03 * (9 - garde))
    assert affaire.chance == pytest.approx(min(0.9, math.fsum(lus.values())))


@pytest.mark.parametrize("complices, talent, garde, enquete, attendu", [
    (0, 5, 5, False, 0.2), (2, 5, 5, False, 0.2 * 1.3), (0, 5, 10, False, 0.2 * 1.4), (0, 10, 0, False, 0.2 * 0.4),
    (4, 0, 10, False, 0.2 * 2.5), (0, 5, 5, True, 0.5), (4, 0, 10, True, 1)])
def test_un_signe_vient_avec_les_complices_la_garde_et_l_enquete(complices, talent, garde, enquete, attendu):
    assert K.chance_d_un_signe(complices, talent, garde, K.TUER, enquete) == pytest.approx(attendu)


def test_qui_complote_ne_garde_pas_la_cour(monde, scene):
    meneur, _cible = scene(K.VOLER)
    CS.nommer(monde, SAVOIE, "chancelier", _homme(monde, "personne-chancelier", talents=(5.0, 9.0, 5.0)))
    complot = _naitre(monde, K.VOLER)
    lecture = C.Lecture(monde, SAVOIE)
    assert K._garde(lecture, complot) == 9
    assert K._garde(lecture, replace(complot, meneur="personne-chancelier")) == 5


# ---------- La rancune s'apaise vraiment ----------

def _jouer(monde, *intentions):
    for intention in intentions:
        I.recevoir_intention(monde, intention)
    engine._appliquer_intentions(monde)


@pytest.mark.parametrize("geste", ["don", "promesse"])
def test_un_don_ou_une_promesse_tenue_apaisent_un_complot(monde, scene, geste):
    meneur, _cible = scene(K.TUER)
    avant = C.Lecture(monde, SAVOIE).opinion(meneur, AMEDEE)
    # Assez pour comploter encore le mois venu, le souvenir un peu usé.
    _penser(monde, meneur, AMEDEE, -30 - (avant + 80))
    assert C.Lecture(monde, SAVOIE).opinion(meneur, AMEDEE) == pytest.approx(-30)
    _naitre(monde, K.TUER)
    if geste == "don":
        _jouer(monde, {"type": G.FAIRE_UN_DON, "maison": SAVOIE, "personne": meneur})
    else:
        _jouer(monde, {"type": G.PROMETTRE, "maison": SAVOIE, "personne": meneur, "quoi": C.UNE_CHARGE})
        CS.nommer(monde, SAVOIE, TRESORIER, meneur)
        C._juger_les_promesses(monde, monde.cour, SAVOIE)
        assert C.PROMESSE_TENUE in _causes(monde, meneur, AMEDEE)
    assert C.Lecture(monde, SAVOIE).opinion(meneur, AMEDEE) > -10
    _mois(monde)
    assert _issue(monde) == K.APAISE


# ---------- Le voleur ----------

def test_les_florins_voles_vont_du_tresor_a_la_bourse_du_siege(monde, scene):
    scene(K.VOLER)
    _naitre(monde, K.VOLER)
    lieu = K.siege_de_la_maison(monde, SAVOIE)
    bourse, pieces, tresor = monde.monnaie.bourses[lieu[0]][lieu[1]], MO.total(monde.monnaie), MO.tresor_de(monde, SAVOIE)
    _mois(monde, fois=3)
    pris = monde.cour.complots[SAVOIE].florins
    assert pris > 0 and MO.tresor_de(monde, SAVOIE) == pytest.approx(tresor - pris)
    assert monde.monnaie.bourses[lieu[0]][lieu[1]] == pytest.approx(bourse + pris)
    assert MO.total(monde.monnaie) == pytest.approx(pieces)
    assert monde.monnaie.comptes[SAVOIE][MO.EN_COURS][MO.VOLS] == pytest.approx(-pris)


def test_le_voleur_ne_prend_pas_ce_que_des_gestes_ont_engage(monde, scene):
    scene(K.VOLER)
    ami = _homme(monde, AMI)
    _naitre(monde, K.VOLER)
    I.recevoir_intention(monde, {"type": G.FAIRE_UN_DON, "maison": SAVOIE, "personne": ami})
    engages = I.pieces_engagees(monde)[SAVOIE]
    monde.monnaie.tresors[SAVOIE] = engages + 1
    _mois(monde)
    assert monde.cour.complots[SAVOIE].florins == pytest.approx(1) and MO.tresor_de(monde, SAVOIE) == pytest.approx(engages)
    _mois(monde)
    assert monde.cour.complots[SAVOIE].florins == pytest.approx(1)


# ---------- Les affaires à trancher ----------

def _affaire(monde, scene, regler, sorte):
    """Un complot de cette sorte, manqué, et l'événement qu'il ouvre au mois."""
    meneur, cible = scene(sorte)
    regler(("sortes", sorte, "mois"), 1)
    regler(("regles", "chance_au_moins"), 0)
    regler(("regles", "chance_au_plus"), 0)
    _naitre(monde, sorte)
    _mois(monde)
    assert _issue(monde) == K.ECHOUE
    regler(("regles", "naissance_par_mois"), 0)
    E.au_mois(monde)
    return meneur, cible


def _repondre(monde, choix, maison=SAVOIE):
    _jouer(monde, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": maison, "choix": choix})


def _jauges(monde) -> dict:
    return J.etat(monde, SAVOIE, J.charger_regles())


def test_l_evenement_s_ouvre_avec_ses_gens(monde, scene, regler):
    meneur, cible = _affaire(monde, scene, regler, K.TUER)
    attente = monde.cour.evenements[SAVOIE]
    assert (attente["identifiant"], attente["personne"], attente["autre"]) == ("complot", meneur, cible)
    assert attente["affaire"] == monde.cour.affaires[-1].complot.identifiant and attente["ouvert"] == monde.ticks_ecoules
    assert attente["lieux"] and monde.evenements == {}
    definition = E.charger_evenements()["complot"]
    assert E.dire(definition.dit, attente, monde) == (
        f"{_personne(monde, meneur).nom} complotait contre {_personne(monde, cible).nom}, et vous en avez la preuve")
    assert monde.cour.derniers_evenements == {SAVOIE: {"complot": monde.ticks_ecoules}}


def test_gagner_paie_gracie_et_se_voit(monde, scene, regler):
    meneur, cible = _affaire(monde, scene, regler, K.TUER)
    cible = _homme(monde, "personne-vise", 35)
    monde.cour.evenements[SAVOIE]["autre"] = cible
    prix = K.prix_pour_gagner(monde, SAVOIE)
    lieu = K.siege_de_la_maison(monde, SAVOIE)
    bourse, tresor, droit = monde.monnaie.bourses[lieu[0]][lieu[1]], MO.tresor_de(monde, SAVOIE), _jauges(monde)["droit"]
    I.recevoir_intention(monde, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "le_gagner"})
    assert I.pieces_libres(monde, SAVOIE) == tresor - prix
    engine._appliquer_intentions(monde)
    assert MO.tresor_de(monde, SAVOIE) == tresor - prix
    assert monde.monnaie.bourses[lieu[0]][lieu[1]] == pytest.approx(bourse + prix)
    assert _jauges(monde)["droit"] == droit - 3
    assert C.GRACE in _causes(monde, meneur, AMEDEE) and C.RAISON_REFUSEE in _causes(monde, cible, AMEDEE)
    assert monde.cour.evenements == {} and monde.cour.ecartes == {}
    assert monde.cour.affaires[-1].reponse == K.GAGNER and monde.cour.affaires[-1].gracie
    assert K.preuve(monde, SAVOIE, meneur) is None


@pytest.mark.parametrize("choix, comment, souvenir, concorde", [
    ("l_eloigner", K.ELOIGNER, C.ELOIGNEMENT, 0), ("l_arreter", K.ARRETER, C.ARRESTATION, -1)])
def test_eloigner_ou_arreter_avec_la_preuve(monde, scene, regler, choix, comment, souvenir, concorde):
    meneur, _cible = _affaire(monde, scene, regler, K.TUER)
    avant = _jauges(monde)
    _repondre(monde, choix)
    assert monde.cour.ecartes == {meneur: {"comment": comment, "maison": SAVOIE, "depuis": monde.ticks_ecoules,
                                           "par": AMEDEE}}
    apres = _jauges(monde)
    assert (apres["droit"], apres["concorde"] - avant["concorde"]) == (avant["droit"], concorde)
    assert souvenir in _causes(monde, meneur, AMEDEE) and monde.cour.affaires[-1].reponse == comment
    # Avec une preuve, nul ne crie à l'injustice ; les siens s'en souviennent quand même.
    assert C.INJUSTICE not in _causes(monde, AMI, AMEDEE) and monde.cour.evenements == {}


@pytest.mark.parametrize("choix, attendu", [
    ("lui_faire_rendre", K.RENDRE), ("le_renvoyer", K.RENVOYER), ("fermer_les_yeux", K.PARDONNER)])
def test_chaque_choix_d_un_vol(monde, scene, regler, choix, attendu):
    regler(("sortes", K.VOLER, "des_recettes"), 0.5)
    meneur, _cible = _affaire(monde, scene, regler, K.VOLER)
    assert monde.cour.evenements[SAVOIE]["identifiant"] == "vol"
    pris = monde.cour.affaires[-1].complot.florins
    assert pris > 0
    lieu = K.siege_de_la_maison(monde, SAVOIE)
    monde.monnaie.bourses[lieu[0]][lieu[1]] += pris
    bourse, tresor, droit = monde.monnaie.bourses[lieu[0]][lieu[1]], MO.tresor_de(monde, SAVOIE), _jauges(monde)["droit"]
    _repondre(monde, choix)
    rendu = 0.6 * pris if attendu == K.RENDRE else 0
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(tresor + rendu)
    assert monde.monnaie.bourses[lieu[0]][lieu[1]] == pytest.approx(bourse - rendu)
    tient = [p.id for p in CS.titulaires(monde, SAVOIE).values()]
    assert (meneur in tient) == (attendu != K.RENVOYER)
    voulu = {K.RENDRE: C.RAISON_REFUSEE, K.RENVOYER: C.CHARGE_REPRISE, K.PARDONNER: C.GRACE}[attendu]
    assert voulu in _causes(monde, meneur, AMEDEE) and _jauges(monde)["droit"] == droit - (3 if attendu == K.PARDONNER else 0)
    assert monde.cour.affaires[-1].reponse == attendu and monde.cour.evenements == {}


def test_un_voleur_ne_rend_que_ce_que_la_ville_porte(monde, scene, regler):
    _affaire(monde, scene, regler, K.VOLER)
    lieu = K.siege_de_la_maison(monde, SAVOIE)
    monde.monnaie.bourses[lieu[0]][lieu[1]] = 2.0
    tresor = MO.tresor_de(monde, SAVOIE)
    _repondre(monde, "lui_faire_rendre")
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(tresor + 2) and monde.monnaie.bourses[lieu[0]][lieu[1]] == 0


def _rivaux(monde, regler):
    """Deux des siens deviennent rivaux ce mois-ci."""
    un, autre = _homme(monde, "personne-un"), _homme(monde, "personne-autre")
    regler(("regles", "naissance_par_mois"), 0)
    monde.cour.liens[tuple(sorted((un, autre)))] = {"sorte": C.RIVALITE, "depuis": monde.ticks_ecoules}
    E.au_mois(monde)
    return tuple(sorted((un, autre)))


@pytest.mark.parametrize("choix, ecoute", [("raison_au_premier", 0), ("raison_au_second", 1), ("les_laisser", None)])
def test_chaque_choix_d_une_querelle(monde, regler, calme, choix, ecoute):
    rivaux = _rivaux(monde, regler)
    attente = monde.cour.evenements[SAVOIE]
    assert (attente["identifiant"], attente["personne"], attente["autre"], attente["affaire"]) == ("querelle", *rivaux, None)
    assert E.dire(E.charger_evenements()["querelle"].choix[0].nom, attente, monde) == (
        f"Donner raison à {_personne(monde, rivaux[0]).nom}")
    concorde = _jauges(monde)["concorde"]
    _repondre(monde, choix)
    lus = [_causes(monde, r, AMEDEE) & {C.RAISON_DONNEE, C.RAISON_REFUSEE} for r in rivaux]
    if ecoute is None:
        assert lus == [set(), set()] and _jauges(monde)["concorde"] == concorde - 1
    else:
        assert lus[ecoute] == {C.RAISON_DONNEE} and lus[1 - ecoute] == {C.RAISON_REFUSEE}
        assert _jauges(monde)["concorde"] == concorde
    assert monde.cour.evenements == {}


def test_une_querelle_ne_se_demande_qu_une_fois_en_tant_de_jours(monde, regler, calme):
    rivaux = _rivaux(monde, regler)
    _repondre(monde, "les_laisser")
    monde.ticks_ecoules += MOIS
    monde.cour.liens[rivaux] = {"sorte": C.RIVALITE, "depuis": monde.ticks_ecoules}
    E.au_mois(monde)
    assert monde.cour.evenements == {}
    monde.ticks_ecoules += 1440
    monde.cour.liens[rivaux] = {"sorte": C.RIVALITE, "depuis": monde.ticks_ecoules}
    E.au_mois(monde)
    assert SAVOIE in monde.cour.evenements
    # Une rivalité qui n'est pas née dans le mois n'ouvre rien.
    essai = copy.deepcopy(monde)
    essai.cour.evenements, essai.cour.derniers_evenements = {}, {}
    essai.ticks_ecoules += MOIS
    E.au_mois(essai)
    assert essai.cour.evenements == {}


def test_qui_gouverne_n_est_pas_partie_a_sa_querelle(monde, regler, calme):
    un = _homme(monde, "personne-un")
    regler(("regles", "naissance_par_mois"), 0)
    monde.cour.liens[tuple(sorted((un, AMEDEE)))] = {"sorte": C.RIVALITE, "depuis": monde.ticks_ecoules}
    E.au_mois(monde)
    assert monde.cour.evenements == {}


def test_une_affaire_de_complot_par_an_la_plus_vieille_d_abord(monde, scene, regler):
    meneur, _cible = _affaire(monde, scene, regler, K.TUER)
    premiere = monde.cour.affaires[-1]
    autre = _homme(monde, "personne-second")
    monde.cour.affaires.append(replace(premiere, complot=replace(premiere.complot, identifiant=9, meneur=autre),
                                       tick=monde.ticks_ecoules, noms={**premiere.noms, autre: "Second"}))
    assert monde.cour.evenements[SAVOIE]["personne"] == meneur
    _repondre(monde, "l_eloigner")
    monde.ticks_ecoules += MOIS
    E.au_mois(monde)
    assert monde.cour.evenements == {}
    monde.ticks_ecoules += 360
    E.au_mois(monde)
    assert monde.cour.evenements[SAVOIE]["personne"] == autre


def test_une_preuve_s_oublie(monde, scene, regler):
    meneur, _cible = _affaire(monde, scene, regler, K.TUER)
    monde.ticks_ecoules += 719 - (monde.ticks_ecoules - monde.cour.affaires[-1].tick)
    assert K.preuve(monde, SAVOIE, meneur) is not None
    monde.ticks_ecoules += 1
    assert K.preuve(monde, SAVOIE, meneur) is None


def test_sans_reponse_le_defaut_s_applique_au_bout_du_delai(monde, scene, regler):
    meneur, _cible = _affaire(monde, scene, regler, K.TUER)
    monde.ticks_ecoules += 29
    E.au_mois(monde)
    assert SAVOIE in monde.cour.evenements
    # Une réponse qui attend n'est pas recouverte.
    essai = copy.deepcopy(monde)
    essai.ticks_ecoules += 1
    I.recevoir_intention(essai, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "l_arreter"})
    E.au_mois(essai)
    assert SAVOIE in essai.cour.evenements and essai.cour.ecartes == {}
    monde.ticks_ecoules += 1
    E.au_mois(monde)
    assert monde.cour.ecartes[meneur]["comment"] == K.ELOIGNER and monde.cour.evenements == {}


@pytest.mark.parametrize("disparaitre", [_mort_du_meneur, _meneur_parti, _meneur_ecarte])
def test_une_affaire_sans_son_homme_se_ferme_sans_rien_faire(monde, scene, regler, disparaitre):
    meneur, cible = _affaire(monde, scene, regler, K.TUER)
    I.recevoir_intention(monde, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "l_arreter"})
    disparaitre(monde, meneur, cible)
    concorde = _jauges(monde)["concorde"]
    engine._appliquer_intentions(monde)
    assert monde.cour.evenements == {} and _jauges(monde)["concorde"] == concorde
    assert C.ARRESTATION not in _causes(monde, meneur, AMEDEE)


def test_gagner_sans_florins_se_refuse_et_se_vaut_le_defaut_au_jour_venu(monde, scene, regler):
    meneur, _cible = _affaire(monde, scene, regler, K.TUER)
    prix = K.prix_pour_gagner(monde, SAVOIE)
    monde.monnaie.tresors[SAVOIE] = 1.0
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "le_gagner"})
    assert str(refus.value) == MO.refus_faute_de_pieces(prix, 1.0)
    monde.monnaie.tresors[SAVOIE] = 10_000.0
    I.recevoir_intention(monde, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "le_gagner"})
    monde.monnaie.tresors[SAVOIE] = 1.0
    engine._appliquer_intentions(monde)
    assert monde.cour.ecartes[meneur]["comment"] == K.ELOIGNER and MO.tresor_de(monde, SAVOIE) == 1.0


def _famine(monde):
    lieu = next(m for m in monde.maisons if m.id == SAVOIE)
    monde.evenements[SAVOIE] = {"identifiant": "famine", "ouvert": monde.ticks_ecoules, "lieux": [[lieu.cell_id, lieu.rang]]}
    monde.greniers[SAVOIE] = {c.MARCHANDISE_NOURRITURE: 100_000.0}


def test_une_famine_et_une_affaire_de_cour_attendent_ensemble(monde, scene, regler):
    meneur, _cible = _affaire(monde, scene, regler, K.TUER)
    _famine(monde)
    assert len(E.attentes(monde, SAVOIE)) == 2
    seule = copy.deepcopy(monde)
    seule.cour.evenements, seule.cour.affaires = {}, []
    _repondre(monde, "l_eloigner")
    assert SAVOIE in monde.evenements and monde.cour.evenements == {}
    # La réponse de la cour ne retient pas celle de la famine, ni son défaut.
    I.recevoir_intention(monde, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "ouvrir_les_greniers"})
    I.recevoir_intention(seule, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "ouvrir_les_greniers"})
    for essai in (monde, seule):
        engine._appliquer_intentions(essai)
    ici, la = monde.to_dict(), seule.to_dict()
    for cle in ("cells", "greniers", "jauges", "modificateurs"):
        assert ici.get(cle) == la.get(cle), cle
    assert monde.evenements == {} == seule.evenements and meneur in monde.cour.ecartes


def test_une_reponse_de_cour_en_attente_ne_retient_pas_le_defaut_de_la_famine(monde, scene, regler):
    _affaire(monde, scene, regler, K.TUER)
    _famine(monde)
    monde.ticks_ecoules += 30
    I.recevoir_intention(monde, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "l_arreter"})
    avec_droit = _jauges(monde)["droit"]
    E.au_mois(monde)
    assert SAVOIE not in monde.evenements and SAVOIE in monde.cour.evenements
    assert _jauges(monde)["droit"] == avec_droit - 5


def test_les_refus_d_une_reponse_disent_leur_raison(monde, scene, regler):
    def refus(choix):
        return I.verifier_reponse(monde, SAVOIE, choix)[0]

    assert refus("l_arreter") == f"aucun événement en attente : {SAVOIE}"
    _affaire(monde, scene, regler, K.TUER)
    assert refus("fuir") == "choix inconnu : 'fuir' (l_arreter, l_eloigner, le_gagner)"
    _famine(monde)
    assert refus("fuir") == ("choix inconnu : 'fuir' (l_arreter, l_eloigner, laisser_faire, le_gagner, "
                             "lever_une_taxe_de_disette, ouvrir_les_greniers)")
    I.recevoir_intention(monde, {"type": I.TYPE_REPONDRE_EVENEMENT, "maison": SAVOIE, "choix": "l_arreter"})
    assert refus("l_eloigner") == f"réponse déjà déposée : {SAVOIE}" and refus("laisser_faire") is None


def test_une_maison_hors_de_la_carte_tranche_aussitot_par_le_defaut(monde, scene, regler):
    meneur, _cible = scene(K.TUER)
    regler(("sortes", K.TUER, "mois"), 1)
    regler(("regles", "chance_au_moins"), 0)
    regler(("regles", "chance_au_plus"), 0)
    _naitre(monde, K.TUER)
    _mois(monde)
    monde.maisons = tuple(replace(m, cell_id=None, rang=None) if m.id == SAVOIE else m for m in monde.maisons)
    E.au_mois(monde)
    assert monde.cour.evenements == {} and monde.cour.ecartes[meneur]["comment"] == K.ELOIGNER


# ---------- Les gestes ----------

def _ecarter(personne, comment=K.ELOIGNER, maison=SAVOIE):
    return {"type": G.ECARTER, "maison": maison, "personne": personne, "comment": comment}


def _rappeler(personne, maison=SAVOIE):
    return {"type": G.RAPPELER, "maison": maison, "personne": personne}


def _enqueter(maison=SAVOIE):
    return {"type": G.ENQUETER, "maison": maison}


def _refus(monde, intention) -> str:
    avant = list(monde.intentions_en_attente)
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, intention)
    assert monde.intentions_en_attente == avant
    return str(refus.value)


@pytest.mark.parametrize("comment, droit", [(K.ELOIGNER, -4), (K.ARRETER, -10)])
def test_ecarter_sans_preuve_se_paie(monde, calme, comment, droit):
    un = _homme(monde, "personne-un")
    epouse = _femme(monde, "personne-epouse")
    ami, tiers = _homme(monde, AMI), _homme(monde, "personne-tiers")
    _changer(monde, un, conjoints=(epouse,))
    _changer(monde, epouse, conjoints=(un,))
    monde.cour.liens[tuple(sorted((un, ami)))] = {"sorte": C.AMITIE, "depuis": 0}
    CS.nommer(monde, SAVOIE, TRESORIER, un)
    avant = _jauges(monde)["droit"]
    _jouer(monde, _ecarter(un, comment))
    assert _jauges(monde)["droit"] == avant + droit and un not in [p.id for p in CS.titulaires(monde, SAVOIE).values()]
    assert (C.ARRESTATION if comment == K.ARRETER else C.ELOIGNEMENT) in _causes(monde, un, AMEDEE)
    for proche in (epouse, ami):
        assert {C.PROCHE_FRAPPE, C.INJUSTICE} <= _causes(monde, proche, AMEDEE)
    assert C.INJUSTICE in _causes(monde, tiers, AMEDEE) and C.PROCHE_FRAPPE not in _causes(monde, tiers, AMEDEE)
    fait, = _faits(monde, K.ARRESTATION if comment == K.ARRETER else K.ELOIGNEMENT)
    assert S.dire_le_fait(monde.famille, fait) == (
        "Un de Savoie est arrêté." if comment == K.ARRETER else "Un de Savoie est éloigné de la cour.")
    assert un not in [p.id for p in C.Lecture(monde, SAVOIE).gens]


def test_un_geste_qui_tranche_repond_a_l_affaire(monde, scene, regler):
    meneur, _cible = _affaire(monde, scene, regler, K.TUER)
    droit = _jauges(monde)["droit"]
    _jouer(monde, _ecarter(meneur, K.ARRETER))
    assert monde.cour.evenements == {} and monde.cour.affaires[-1].reponse == K.ARRETER
    assert _jauges(monde)["droit"] == droit and C.INJUSTICE not in _causes(monde, AMI, AMEDEE)


def test_ecarter_defait_son_complot_et_son_armee(monde, scene):
    meneur, _cible = scene(K.RECLAMER)
    _naitre(monde, K.RECLAMER)
    monde.famille.meneurs[7] = meneur
    _jouer(monde, _ecarter(meneur))
    assert _issue(monde) == K.DISSOUS and monde.famille.meneurs == {}


def test_chaque_refus_d_un_geste_dit_sa_raison(monde, calme):
    un = _homme(monde, "personne-un")
    vassal = next(F.chef_de(monde, m.id) for m in V.vassaux_directs(monde, SAVOIE) if F.chef_de(monde, m.id) is not None)
    _changer(monde, vassal.id, naissance=monde.ticks_ecoules - 40 * AN)
    CS.nommer(monde, SAVOIE, TRESORIER, vassal.id)
    assert _refus(monde, _ecarter(un, "pendre")) == "sort inconnu : eloigner, arreter attendu, reçu 'pendre'"
    assert _refus(monde, _ecarter(un, maison="x")) == "maison inconnue ou mal formée : 'x'"
    assert _refus(monde, _ecarter("personne-personne")) == "cette personne n'est pas de votre cour"
    assert _refus(monde, _ecarter(AMEDEE)) == f"{_personne(monde, AMEDEE).nom} gouverne la maison : on ne l'écarte pas"
    assert _refus(monde, _ecarter(vassal.id)) == f"{vassal.nom} est le chef d'un de vos vassaux : on ne l'arrête pas ainsi"
    assert _refus(monde, _rappeler(un)) == "Un de Savoie n'est pas écarté de votre cour"
    essai = copy.deepcopy(monde)
    regles = J.charger_regles()
    J.deplacer_les_jauges(essai, SAVOIE, {"droit": -1000}, regles)
    assert _refus(essai, _ecarter(un)).startswith("Droit déjà à sa borne")
    I.recevoir_intention(monde, _ecarter(un))
    assert _refus(monde, _ecarter(un, K.ARRETER)) == "votre ordre pour Un de Savoie est déjà parti"
    engine._appliquer_intentions(monde)
    assert _refus(monde, _ecarter(un)) == "Un de Savoie est déjà écarté"
    I.recevoir_intention(monde, _rappeler(un))
    assert _refus(monde, _rappeler(un)) == "votre ordre pour Un de Savoie est déjà parti"
    assert _refus(monde, _rappeler(un, FRANCE)) == "Un de Savoie n'est pas écarté de votre cour"


def test_enqueter_coute_du_sceau_et_ne_court_qu_une_fois(monde):
    regles = J.charger_regles()
    sceau = _jauges(monde)["sceau"]
    monde.jauges = {**monde.jauges, SAVOIE: _jauges(monde) | {"sceau": 14.0}}
    assert _refus(monde, _enqueter()) == J.refus_faute_de_points(regles, "sceau", 15, 14.0)
    monde.jauges = {**monde.jauges, SAVOIE: _jauges(monde) | {"sceau": sceau + 30}}
    I.recevoir_intention(monde, _enqueter())
    assert I.points_libres(monde, SAVOIE)["sceau"] == sceau + 15
    assert I.points_d_une_intention(monde, _enqueter()) == {"sceau": 15}
    assert _refus(monde, _enqueter()) == "votre ordre est déjà parti"
    engine._appliquer_intentions(monde)
    assert _jauges(monde)["sceau"] == sceau + 15 and monde.cour.enquetes == {SAVOIE: monde.ticks_ecoules + 180}
    assert _refus(monde, _enqueter()) == "une enquête court déjà"
    monde.ticks_ecoules += 180
    assert G.refus_d_enqueter(monde, SAVOIE) is None


# ---------- Ce que vaut d'être écarté, et en revenir ----------

def _ecarte_de(monde, personne, comment=K.ELOIGNER, par=AMEDEE):
    monde.cour.ecartes = {**monde.cour.ecartes, personne: {"comment": comment, "maison": SAVOIE,
                                                          "depuis": monde.ticks_ecoules, "par": par}}


def test_un_ecarte_n_est_plus_de_la_cour(monde, calme):
    un = _homme(monde, "personne-un", 35)
    femme = _femme(monde, "personne-femme", 25)
    _changer(monde, un, conjoints=(femme,))
    _changer(monde, femme, conjoints=(un,))
    _ecarte_de(monde, un)
    assert un not in [p.id for p in C.Lecture(monde, SAVOIE).gens] and not CS.peut_sieger(monde, SAVOIE, _personne(monde, un))
    assert CS.refus(monde, SAVOIE, TRESORIER, un) == "Un de Savoie vit loin de la cour : qui est écarté ne siège pas"
    # Il ne tient pas la régence d'un chef enfant.
    essai = copy.deepcopy(monde)
    _changer(essai, AMEDEE, naissance=essai.ticks_ecoules - 8 * AN)
    for autre in F.vivants(essai, SAVOIE):
        if autre.id not in (AMEDEE, un):
            _changer(essai, autre.id, maison=FRANCE)
    assert F.gouvernant(essai, SAVOIE).id == AMEDEE
    essai.cour.ecartes = {}
    assert F.gouvernant(essai, SAVOIE).id == un
    # Il ne conçoit pas.
    essai = copy.deepcopy(monde)
    regles = copy.deepcopy(F.regles_de_la_famille())
    regles["naissances"]["par_mois"] = [1] * len(regles["naissances"]["jusqu_a"])
    V._concevoir(essai, _personne(essai, femme), regles)
    assert _personne(essai, femme).terme is None
    essai.cour.ecartes = {}
    V._concevoir(essai, _personne(essai, femme), regles)
    assert _personne(essai, femme).terme is not None


def test_un_prisonnier_ne_se_marie_ni_ne_conteste(monde):
    un = _homme(monde, "personne-un", 25)
    _ecarte_de(monde, un)
    assert M.refus(monde, SAVOIE, _personne(monde, un)) is None
    _ecarte_de(monde, un, K.ARRETER)
    assert M.refus(monde, SAVOIE, _personne(monde, un)) == "Un de Savoie est au cachot : il ne se marie pas"
    assert CS.refus(monde, SAVOIE, TRESORIER, un) == "Un de Savoie est au cachot : qui est écarté ne siège pas"
    monde.famille.contestations[SAVOIE] = {"pretendant": un, "depuis": 0}
    assert H.contestation_de(monde, SAVOIE) is None


def test_l_eloigne_revient_quand_son_temps_est_passe(monde):
    un = _homme(monde, "personne-un")
    _ecarte_de(monde, un)
    monde.ticks_ecoules += 1799
    K.liberer(monde)
    assert un in monde.cour.ecartes
    monde.ticks_ecoules += 1
    K.liberer(monde)
    assert monde.cour.ecartes == {} and [S.dire_le_fait(monde.famille, f) for f in _faits(monde, K.RAPPEL)] == [
        "Un de Savoie revient à la cour."]


def test_le_prisonnier_attend_que_son_geolier_ne_gouverne_plus(monde):
    un = _homme(monde, "personne-un")
    _ecarte_de(monde, un, K.ARRETER)
    monde.ticks_ecoules += 100_000 // 10
    K.liberer(monde)
    assert un in monde.cour.ecartes
    V.mourir(monde, AMEDEE, "fievre")
    assert un not in monde.cour.ecartes


def test_qui_change_de_maison_ou_devient_chef_est_libre(monde):
    un = _homme(monde, "personne-un")
    _ecarte_de(monde, un, K.ARRETER)
    parti = copy.deepcopy(monde)
    _changer(parti, un, maison=FRANCE)
    K.liberer(parti)
    assert parti.cour.ecartes == {} and _faits(parti, K.RAPPEL) == []
    chef = copy.deepcopy(monde)
    chef.chefs = {**chef.chefs, SAVOIE: {"personnage": un, "lacune": None}}
    K.liberer(chef)
    assert chef.cour.ecartes == {}


def test_rappeler_gracie(monde):
    un = _homme(monde, "personne-un")
    _jouer(monde, _ecarter(un))
    _jouer(monde, _rappeler(un))
    assert monde.cour.ecartes == {} and C.GRACE in _causes(monde, un, AMEDEE)
    assert len(_faits(monde, K.RAPPEL)) == 1


def test_le_pretendant_qui_aime_le_nouveau_chef_conteste_moins(monde):
    frere = _homme(monde, FRERE, pere=_personne(monde, AMEDEE).pere)
    fils = _homme(monde, "personne-fils", 20, pere=AMEDEE)
    defunt = _personne(monde, AMEDEE)

    def chance():
        return dict(H._contestants(monde, SAVOIE, defunt, fils, "fils", 55, set()))[frere]

    ordinaire = chance()
    _penser(monde, frere, fils, 50 - C.Lecture(monde, SAVOIE).opinion(frere, fils, rang=False))
    aime = chance()
    _penser(monde, frere, fils, -300)
    hait = chance()
    assert aime < ordinaire < hait <= 0.8
    _penser(monde, frere, fils, 300)
    assert chance() == pytest.approx(aime * 0.3 / 0.5)
    _ecarte_de(monde, frere, K.ARRETER)
    assert frere not in dict(H._contestants(monde, SAVOIE, defunt, fils, "fils", 55, set()))


# ---------- L'IA ----------

def _jour(monde, maison=SAVOIE):
    monde.ticks_ecoules += (zlib.crc32(maison.encode("utf-8")) - monde.ticks_ecoules) % MOIS


def _de_l_ia(monde, joueur=None) -> dict:
    """type → `(intention, raison)` des gestes de cour de l'IA pour la Savoie."""
    voulus = (*G.CHAMPS, I.TYPE_REPONDRE_EVENEMENT)
    return {g["intention"]["type"]: (g["intention"], g["raison"]) for g in IAF.decider(monde, [], joueur, True)
            if g["intention"]["maison"] == SAVOIE and g["intention"]["type"] in voulus}


@pytest.mark.parametrize("traits, choix, regle", [
    (("loyal",), "le_gagner", "un_coeur_a_gagner"), (("cassant",), "l_arreter", "une_main_de_fer"),
    ((), "l_eloigner", "loin_de_la_cour")])
def test_l_ia_tranche_un_complot_selon_son_caractere(monde, scene, regler, traits, choix, regle):
    _affaire(monde, scene, regler, K.TUER)
    _changer(monde, AMEDEE, traits=traits)
    _jour(monde)
    intention, raison = _de_l_ia(monde)[I.TYPE_REPONDRE_EVENEMENT]
    assert (intention["choix"], raison["regle"]) == (choix, regle)
    I.recevoir_intention(monde, intention)
    assert _de_l_ia(monde, SAVOIE) == {}


def test_l_ia_eloigne_quand_elle_ne_peut_pas_gagner(monde, scene, regler):
    _affaire(monde, scene, regler, K.TUER)
    _changer(monde, AMEDEE, traits=("loyal",))
    monde.monnaie.tresors[SAVOIE] = 1.0
    _jour(monde)
    intention, raison = _de_l_ia(monde)[I.TYPE_REPONDRE_EVENEMENT]
    assert (intention["choix"], raison["regle"]) == ("l_eloigner", "loin_de_la_cour")


@pytest.mark.parametrize("traits, choix, regle", [
    (("craintif",), "fermer_les_yeux", "elle_ferme_les_yeux"), (("ambitieux",), "le_renvoyer", "il_part"),
    ((), "lui_faire_rendre", "il_rendra")])
def test_l_ia_tranche_un_vol_selon_son_caractere(monde, scene, regler, traits, choix, regle):
    _affaire(monde, scene, regler, K.VOLER)
    _changer(monde, AMEDEE, traits=traits)
    _jour(monde)
    intention, raison = _de_l_ia(monde)[I.TYPE_REPONDRE_EVENEMENT]
    assert (intention["choix"], raison["regle"]) == (choix, regle)


@pytest.mark.parametrize("premier, second, choix, regle", [
    (40, 0, "raison_au_premier", "le_plus_cher_des_deux"), (0, 40, "raison_au_second", "le_plus_cher_des_deux"),
    (3, 0, "les_laisser", "ni_l_un_ni_l_autre")])
def test_l_ia_donne_raison_au_plus_cher(monde, regler, calme, premier, second, choix, regle):
    un, autre = _rivaux(monde, regler)
    for qui, points in ((un, premier), (autre, second)):
        if points:
            _penser(monde, AMEDEE, qui, points)
    _jour(monde)
    intention, raison = _de_l_ia(monde)[I.TYPE_REPONDRE_EVENEMENT]
    assert (intention["choix"], raison["regle"]) == (choix, regle)


def test_l_ia_enquete_des_qu_un_signe_est_vu(monde, scene, regler):
    scene(K.TUER)
    _naitre(monde, K.TUER)
    _jour(monde)
    monde.jauges = {**monde.jauges, SAVOIE: _jauges(monde) | {"sceau": 100.0}}
    assert G.ENQUETER not in _de_l_ia(monde)
    complot = monde.cour.complots[SAVOIE]
    monde.cour.complots[SAVOIE] = replace(complot, signes=((monde.ticks_ecoules, "Un chien mort sous la table"),))
    intention, raison = _de_l_ia(monde)[G.ENQUETER]
    assert intention == _enqueter() and raison["regle"] == "un_signe_a_eclaircir"
    # Elle garde son Sceau, et un chef qui néglige sa cour ne voit rien.
    monde.jauges = {**monde.jauges, SAVOIE: _jauges(monde) | {"sceau": 34.0}}
    assert G.ENQUETER not in _de_l_ia(monde)
    monde.jauges = {**monde.jauges, SAVOIE: _jauges(monde) | {"sceau": 100.0}}
    _changer(monde, AMEDEE, traits=("cassant",))
    assert _de_l_ia(monde) == {}


def test_l_ia_rappelle_apres_tant_de_jours(monde):
    un = _homme(monde, "personne-un")
    _ecarte_de(monde, un)
    monde.ticks_ecoules += 1080 - MOIS
    _jour(monde)
    while monde.ticks_ecoules - monde.cour.ecartes[un]["depuis"] >= 1080:
        monde.cour.ecartes[un]["depuis"] += MOIS
    assert G.RAPPELER not in _de_l_ia(monde)
    monde.cour.ecartes[un]["depuis"] = monde.ticks_ecoules - 1080
    intention, raison = _de_l_ia(monde)[G.RAPPELER]
    assert intention == _rappeler(un) and raison["regle"] == "il_a_assez_paye"
    # Un prisonnier ne se rappelle pas ainsi.
    monde.cour.ecartes[un]["comment"] = K.ARRETER
    assert G.RAPPELER not in _de_l_ia(monde)


def test_les_gestes_de_cour_de_l_ia_ne_comptent_pas_comme_agir(monde):
    releve = [{"tick": monde.ticks_ecoules, "maison": {"sorte": "x", "id": 1}, "intention": {"type": t}}
              for t in (G.ENQUETER, G.ECARTER, G.RAPPELER)]
    assert IA.maisons_actives_30j(monde.ticks_ecoules + 1, releve) == 0


# ---------- La partie, la graine ----------

def _vivre(monde, de, a):
    for tick in range(de, a):
        monde.ticks_ecoules = tick
        V.avancer(monde)
        if J.mois_ecoule(monde):
            E.au_mois(monde)


@pytest.fixture
def agitee(monkeypatch):
    """Des rencontres chaque mois, une rancune facile et des complots dès qu'ils se peuvent."""
    cour, complots = copy.deepcopy(C.charger_regles()), copy.deepcopy(K.charger_regles())
    cour.rencontres["par_mois"] = 1
    complots.regles.update(naissance_par_mois=1, rancune=0, apaise=0)
    monkeypatch.setattr(C, "charger_regles", lambda: cour)
    monkeypatch.setattr(K, "charger_regles", lambda: complots)


def test_la_meme_graine_les_memes_complots(depart, agitee):
    def vivre(graine):
        monde = copy.deepcopy(depart)
        if graine is not None:
            monde.graine_de_la_famille = graine
        _vivre(monde, 1, AN)
        return monde.cour.en_document()

    premiere = vivre(None)
    assert premiere["complots_nes"] > 0 and premiere == vivre(None) != vivre(1)


def test_une_partie_sauvee_en_plein_complot_reprend_pareil(depart, agitee):
    monde = copy.deepcopy(depart)
    _vivre(monde, 1, AN)
    assert monde.cour.complots
    assert monde.to_dict()["cour"]["complots"]
    json.dumps(monde.to_dict())
    octets = SV.emballer(SV.capturer(monde, {}), {})
    relu, _service = SV.relire(octets, socle=depart)
    assert relu.cour == monde.cour
    for essai in (monde, relu):
        _vivre(essai, AN, 2 * AN)
    assert relu.cour.en_document() == monde.cour.en_document() and relu.famille.en_document() == monde.famille.en_document()


def test_le_monde_au_depart_n_a_ni_complot_ni_affaire(depart):
    document = depart.to_dict()
    assert "cour" not in document and depart.cour.complots == {} == depart.cour.evenements


# ---------- Les données ----------

def _document():
    with open(K._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("regles", "naissance_par_mois"), 2, "regles.naissance_par_mois"),
    (("regles", "jours_entre_deux"), 1.5, "regles.jours_entre_deux"),
    (("regles", "apaise"), -30, "regles.apaise"),
    (("regles", "chance_au_moins"), 0.95, "regles.chance_au_moins"),
    (("regles", "signes_du_soupcon"), 4, "regles.signes_du_soupcon"),
    (("regles", "inconnu"), 1, "regles"),
    (("sortes", "voler", "des_recettes"), "peu", "sortes.voler.des_recettes"),
    (("sortes", "tuer", "des_recettes"), 0.1, "sortes.tuer"),
    (("sortes", "tuer", "mois"), 0, "sortes.tuer.mois"),
    (("sortes", "tuer", "talent"), "ruse", "sortes.tuer.talent"),
    (("sortes", "tuer", "signes"), ["Un signe"], "sortes.tuer.signes"),
    (("sortes", "tuer", "occasions"), {"eclipse": 0.1}, "sortes.tuer.occasions"),
    (("sortes", "trahir"), {}, "sortes"),
    (("occasions", "mineur"), " ", "occasions.mineur"),
    (("issues", "reussi"), 3, "issues.reussi"),
    (("ecarter", "droit_sans_preuve"), {"eloigner": -4}, "ecarter.droit_sans_preuve"),
    (("ecarter", "droit_avec_preuve"), {"eloigner": 2, "arreter": 0}, "ecarter.droit_avec_preuve.eloigner"),
    (("enquete", "facteur"), 0.5, "enquete.facteur"),
    (("reponses", "part_rendue"), 2, "reponses.part_rendue"),
    (("evenements", "jours_entre"), -1, "evenements.jours_entre"),
    (("ia", "gagne"), ["ruse"], "ia.gagne"),
    (("ia", "rappel_jours"), "longtemps", "ia.rappel_jours"),
])
def test_des_regles_mal_formees_sont_refusees(chemin, valeur, motif):
    document = _document()
    K.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(K.ComplotInvalide, match=motif):
        K.lire_regles(document)


def test_les_evenements_de_cour_mal_formes_sont_refuses():
    with open(E._CHEMIN, "rb") as fichier:
        document = tomllib.load(fichier)
    for abimer, motif in (
            (lambda d: d["evenements"]["vol"]["choix"][0].pop("cour"), "cour : rendre, renvoyer, pardonner attendu"),
            (lambda d: d["evenements"]["vol"]["choix"][0].update(cour="arreter"), "cour : rendre"),
            (lambda d: d["evenements"]["vol"]["choix"][0].update(id="le_gagner"), "est déjà un choix de complot"),
            (lambda d: d["evenements"]["vol"].update(dit="{voleur} vous vole"), "seule une affaire de cour nomme")):
        essai = copy.deepcopy(document)
        abimer(essai)
        with pytest.raises(E.EvenementInvalide, match=motif):
            E.lire_evenements(essai)


# ---------- Ménager ou négliger ----------

def _complots_en(monde, annees) -> int:
    """Les complots que toutes les cours voient naître en tant d'années, familles et cours seules, l'IA les menant."""
    monde.ticks_ecoules = 0
    for maison in monde.famille.suivies:
        monde.monnaie.comptes[maison] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: MO.recettes_prevues(monde, maison)}}
    for tick in range(1, annees * AN + 1):
        monde.ticks_ecoules = tick
        V.avancer(monde)
        MO.avancer(monde)
        if J.mois_ecoule(monde):
            J.mettre_a_jour(monde)
            E.au_mois(monde)
        for geste in IAF.decider(monde, [], None, tick >= MOIS):
            I.recevoir_intention(monde, geste["intention"])
        engine._appliquer_intentions(monde)
    return monde.cour.complots_nes


@pytest.mark.longue
def test_les_memes_cours_menagees_voient_nettement_moins_de_complots(depart, monkeypatch):
    """Le même monde et le même hasard : tous les chefs ménagent leur cour, puis aucun."""
    nes = {}
    for neglige in (False, True):
        with monkeypatch.context() as patch:
            patch.setattr(IAF._cour_ia, "_neglige", lambda _gouvernant, toujours=neglige: toujours)
            nes[neglige] = _complots_en(copy.deepcopy(depart), 8)
    print(f"complots nés en huit ans : cours ménagées {nes[False]}, négligées {nes[True]}", flush=True)
    assert nes[True] >= 10 and nes[True] > 1.5 * nes[False], nes
