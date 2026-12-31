"""Ce qu'un pays de l'IA mène en secret (`sim/intrigue_ia.py`).

- Son heure : un mois par an, des années entre deux, selon le caractère de qui gouverne ; jamais un prince loyal ou craintif.
- Son choix : ce qui lui servirait, dans l'ordre ; rien si ses points, ses pièces ou le risque ne le permettent pas.
- Le joueur : un seul prince à la fois lui veut du mal en secret, et nul ne lui demande de pièces.
- Une intrigue découverte chez lui : il répond le lendemain, selon la peur qu'il inspire et son caractère.
- Tout passe par le dépôt du joueur, sans refus.
"""
import copy
from dataclasses import replace
import random

import pytest

import sim.constants as c
from sim import (diplomatie as D, engine, famille as F, gestes_d_intrigue as GI, ia as IA, intentions as I, intrigue as N, intrigue_ia as NI, jauges as J, monnaie as MO,
                 raisons as R, vassalite as V)
from sim.capitales import cle_du_registre, toutes_les_maisons_de_l_ia
from sim.diplomatie_ia import retenues
from sim.ia import _jour_de_la_part
from sim.tests.test_intrigue import PARIS, _diplomate, _doter, _placer, _surprise
from sim.tests.test_vassalite import FRANCE, GENEVE, JOUR, MILAN, SAVOIE, _deposer, _jauge
from sim.world import World

SUISSES, HONGRIE, ORLEANS, VENISE = "institution-12", "grande-56", "grande-32", "institution-13"
TERRE_DES_SUISSES, AN = 10445, c.CALENDAR_DAYS_PER_YEAR
REGLES = N.charger_regles()


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    """L'Europe du soixantième jour ; chaque prince a des points, la Savoie, Milan et la France ont des pièces."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    for maison in (SAVOIE, MILAN, FRANCE, ORLEANS):
        _jauge(monde, "sceau", 200.0, maison)
    for maison in (SAVOIE, MILAN, ORLEANS):
        _doter(monde, maison, 60_000)
    _caractere(monde)
    return monde


def _caractere(monde, *traits, maison=SAVOIE) -> None:
    adulte = monde.ticks_ecoules - 40 * AN
    F.ecrire(monde.famille, replace(F.chef_de(monde, maison), naissance=adulte, traits=traits, mal=None, mal_depuis=None))


def _son_jour(monde, maison=SAVOIE, annees=15) -> int | None:
    """Le premier jour, à partir de celui-ci, où cette maison pense à intriguer ; le monde y est porté."""
    depart = monde.ticks_ecoules
    for tick in range(depart, depart + annees * AN):
        monde.ticks_ecoules = tick
        if _jour_de_la_part(maison, tick) and NI._y_pense(monde, maison, REGLES.ia):
            return tick
    monde.ticks_ecoules = depart
    return None


def _decider(monde, maison=SAVOIE, joueur=None, pleine=True, propositions=()):
    """`(intention, raison)` de cette maison, son jour venu ; None si elle ne fait rien."""
    monde.intrigues.dernieres = {**monde.intrigues.dernieres, maison: -20 * AN}
    assert _son_jour(monde, maison) is not None
    lues = NI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), joueur, pleine, propositions)
    return next(((d["intention"], d["raison"]) for d in lues if d["intention"]["maison"] == maison), None)


def _fixer(monde, florins) -> None:
    """Le trésor de Savoie à ce compte ; la différence vient de Paris ou y va, loin des bourses que l'impôt de Savoie entame."""
    ecart = florins - MO.tresor_de(monde, SAVOIE)
    if ecart < 0:
        MO.payer(monde, SAVOIE, -ecart, MO.CADEAUX, PARIS)
    else:
        monde.monnaie.bourses[PARIS][0] -= ecart
        MO.encaisser(monde.monnaie, SAVOIE, MO.CADEAUX, ecart)


def _sans_proie(monde) -> None:
    """La Savoie a déjà un droit contre chacun de ses voisins : elle ne s'en forge pas un second."""
    lecture = D.Lecture(monde)
    voisins = [m for m in lecture.pays if m != SAVOIE and lecture.se_touchent(SAVOIE, m)]
    assert len(voisins) > 3
    monde.revendications = (*monde.revendications, *(R.Revendication(SAVOIE, m, R.Raison(R.REGLE_REVENDICATION, "Essai", "Essai", 1400)) for m in voisins))


# --- Son heure ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("traits, annees", [((), REGLES.ia["annees_entre"]), (("eloquent",), REGLES.ia["annees_entre"]), (("cassant",), REGLES.ia["caracteres"]["cassant"]),
                                            (("ambitieux", "cassant"), REGLES.ia["caracteres"]["ambitieux"])])
def test_des_annees_passent_entre_deux_intrigues_selon_le_caractere(monde, traits, annees):
    _caractere(monde, *traits)
    monde.intrigues.dernieres = {SAVOIE: JOUR}
    assert annees * AN <= _son_jour(monde) - JOUR < (annees + 1) * AN + c.FENETRE_FLUX_TICKS
    assert REGLES.ia["caracteres"]["ambitieux"] < REGLES.ia["caracteres"]["cassant"] < REGLES.ia["annees_entre"]


@pytest.mark.parametrize("traits", [("loyal",), ("craintif",), ("ambitieux", "loyal")])
def test_un_prince_loyal_ou_craintif_n_intrigue_jamais(monde, traits):
    _caractere(monde, *traits)
    monde.intrigues.dernieres = {SAVOIE: -20 * AN}
    assert _son_jour(monde) is None


def test_les_pays_ne_commencent_pas_tous_la_meme_annee(monde):
    """Nul n'a encore intrigué en 1400 : chacun fait comme si la sienne datait d'un autre jour."""
    annees = []
    for maison in D.Lecture(monde).pays:
        monde.ticks_ecoules = JOUR
        if F.gouvernant(monde, maison) is not None and not set(F.gouvernant(monde, maison).traits) & set(REGLES.ia["jamais"]):
            annees.append(_son_jour(monde, maison) // AN)
    assert len(annees) > 50 and max(annees.count(an) for an in set(annees)) < len(annees) / 2 and max(annees) <= REGLES.ia["annees_entre"] + 1


def test_elle_ne_mene_qu_une_intrigue_a_la_fois_et_jamais_pour_le_joueur(monde):
    assert _decider(copy.deepcopy(monde)) is not None
    assert _decider(copy.deepcopy(monde), joueur=SAVOIE) is None and _decider(copy.deepcopy(monde), pleine=False) is None
    N.commencer(monde, SAVOIE, N.DROIT, GENEVE, 10434)
    assert _decider(monde) is None


# --- Son choix -----------------------------------------------------------------------------------------------------

def test_elle_se_forge_un_droit_sur_la_proie_que_seul_ce_droit_retient(monde):
    intention, raison = _decider(monde)
    assert (intention["sorte"], intention["cible"], intention["sujet"]) == (N.DROIT, SUISSES, TERRE_DES_SUISSES) and raison["regle"] == "elle_intrigue:droit"
    # La raison qu'elle a la retient ; avec ce droit, plus rien ne le ferait. Elle ne s'en forge pas un second.
    lecture = D.Lecture(monde)
    reelle = lecture.raison_de_guerre(SAVOIE, SUISSES)
    assert lecture.se_touchent(SAVOIE, SUISSES) and (reelle is None or retenues(lecture, SAVOIE, SUISSES, reelle))
    assert not retenues(lecture, SAVOIE, SUISSES, R.Raison(R.REGLE_REVENDICATION, ""))
    monde.revendications = (*monde.revendications, R.Revendication(SAVOIE, SUISSES, R.Raison(R.REGLE_REVENDICATION, "Essai", "Essai", 1400)))
    assert _decider(monde)[0]["cible"] != SUISSES


def test_sans_proie_ni_homme_elle_en_place_un_chez_celui_qu_elle_aime_le_moins(monde):
    _sans_proie(monde)
    intention, _raison = _decider(monde)
    lecture = D.Lecture(monde)
    menaces = set(lecture.menaces(SAVOIE))
    voulus = {m: lecture.opinion(SAVOIE, m) for m in lecture.pays if m != SAVOIE and m not in lecture.allies(SAVOIE)
              and N.refus_d_une_cible(lecture, SAVOIE, m) is None and lecture.opinion(SAVOIE, m) <= REGLES.ia["opinion_au_plus"]
              and (m in menaces or lecture.se_touchent(SAVOIE, m) and lecture.opinion(SAVOIE, m) <= REGLES.ia["opinion_pour_un_homme"])}
    assert intention["sorte"] == N.HOMME and len(voulus) > 1 and voulus[intention["cible"]] == min(voulus.values())
    # Un seul lui suffit.
    assert NI._un_homme(NI._Prince(lecture, SAVOIE, None, 200, 10 ** 6))[0] == intention
    _placer(monde, VENISE)
    assert NI._un_homme(NI._Prince(lecture, SAVOIE, None, 200, 10 ** 6)) is None


def test_avec_un_homme_en_place_elle_brouille_deux_allies_que_cela_separerait(monde):
    _caractere(monde, maison=MILAN)
    _placer(monde, HONGRIE, MILAN)
    intention, _raison = _decider(monde, MILAN)
    assert (intention["sorte"], intention["cible"]) == (N.BROUILLE, HONGRIE)
    lecture = D.Lecture(monde)
    moindre = min(lecture.opinion(HONGRIE, intention["sujet"]), lecture.opinion(intention["sujet"], HONGRIE))
    points, seuil = lecture.regles.souvenirs[D.BROUILLE].points, lecture.regles.ia["opinion_pour_rompre"]
    assert intention["sujet"] in lecture.allies(HONGRIE) and moindre >= seuil > moindre + points


def test_avec_un_homme_en_place_elle_appuie_un_vassal_que_cela_ferait_se_derober(monde):
    _sans_proie(monde)
    _placer(monde, MILAN)
    intention, _raison = _decider(monde)
    assert (intention["sorte"], intention["cible"]) == (N.MECONTENT, MILAN)
    lecture = D.Lecture(monde)
    refuse, points = V.charger_regles().seuils["refuse"], lecture.regles.souvenirs[D.APPUI_ETRANGER].points
    prets = [v for v in N.vassaux_a_soutenir(lecture, SAVOIE, MILAN) if refuse < lecture.humeur(v) <= refuse - points]
    assert intention["sujet"] in prets and lecture.habitants(intention["sujet"]) == max(map(lecture.habitants, prets))


def test_elle_pousse_un_homme_du_sang_quand_rien_d_autre_ne_sert(monde):
    """À la cour de Genève, ni allié à détacher ni vassal à soulever : reste celui qui réclamerait la place."""
    _placer(monde, GENEVE)
    prince = NI._Prince(D.Lecture(monde), SAVOIE, None, 200, 10 ** 6)
    assert NI._une_brouille(prince) is None and NI._un_mecontent(prince) is None
    intention, _raison = NI._un_pretendant(prince)
    assert (intention["sorte"], intention["cible"]) == (N.PRETENDANT, GENEVE) and intention["sujet"] == N.pretendants_a_soutenir(prince.lecture, SAVOIE, GENEVE)[0]
    assert NI._INTRIGUES.index(NI._un_pretendant) < NI._INTRIGUES.index(NI._un_homme)


def test_elle_epargne_ses_allies_et_ceux_qu_elle_aime(monde):
    lecture = D.Lecture(monde)
    prince = NI._Prince(lecture, SAVOIE, None, 200, 10 ** 6)
    for cible in lecture.pays:
        if prince.vise(cible):
            assert cible not in lecture.allies(SAVOIE) and lecture.opinion(SAVOIE, cible) <= 0
    assert prince.vise(MILAN) and lecture.allies(SAVOIE) and not any(map(prince.vise, lecture.allies(SAVOIE)))
    D._retenir(monde, [(SAVOIE, MILAN, D.CADEAU)] * 3 + [(SAVOIE, MILAN, D.FAVEUR)] * 3)
    assert not NI._Prince(D.Lecture(monde), SAVOIE, None, 200, 10 ** 6).vise(MILAN)


def test_ses_points_gardes_sa_reserve_de_pieces_et_le_risque_la_retiennent(monde):
    droit, homme, garde = REGLES.sortes[N.DROIT].sceau, REGLES.sortes[N.HOMME].sceau, REGLES.ia["sceau_garde"]
    _son_jour(monde)

    def choisie(sceau, propositions=()):
        _jauge(monde, "sceau", sceau)
        lue = _decider(monde, propositions=propositions)
        return lue and lue[0]["sorte"]

    assert [choisie(garde + x) for x in (homme - 1, homme, droit - 1, droit)] == [None, N.HOMME, N.HOMME, N.DROIT]
    # Ce qu'elle a déjà décidé de dépenser ce jour ne se dépense pas deux fois.
    prise = {"intention": {"type": "depenser_jauge", "maison": SAVOIE, "geste": "asseoir_le_droit"}}
    pris = I.points_pris(monde, [prise])[SAVOIE]["sceau"]
    assert pris > 0 and choisie(garde + droit, [prise]) is None and choisie(garde + droit + pris, [prise]) == N.DROIT
    # Ses pièces au-delà de six mois de dépenses paient l'intrigue jusqu'au bout ; sa cour lui coûte 300 florins par mois.
    _jauge(monde, "sceau", 200.0)
    monde.monnaie.comptes[SAVOIE][MO.CLOS] = {MO.COUR: -300.0}
    comptes = MO.charger_regles()
    reserve = comptes.ia["mois_de_reserve"] * MO.depenses_courantes(monde, SAVOIE, comptes)
    lu = N.devis(D.Lecture(monde), SAVOIE, N.DROIT, SUISSES)
    total = lu.florins * lu.jours / c.FENETRE_FLUX_TICKS
    assert reserve == comptes.ia["mois_de_reserve"] * 300 and total > 0
    for florins, voulue in ((reserve + total + 1, N.DROIT), (reserve + total - 1, N.HOMME), (reserve, None)):
        _fixer(monde, florins)
        assert (_decider(monde) or [{"sorte": None}])[0]["sorte"] == voulue, florins
    # Un maladroit face à une cour bien gardée ne s'y risque pas.
    _fixer(monde, 50_000)
    _diplomate(monde, SAVOIE, 0)
    assert N.devis(D.Lecture(monde), SAVOIE, N.DROIT, SUISSES).risque > REGLES.ia["risque_au_plus"] and _decider(monde)[0]["cible"] != SUISSES


# --- Le joueur ---------------------------------------------------------------------------------------------------

def test_un_seul_prince_a_la_fois_intrigue_contre_le_joueur(monde):
    _caractere(monde, maison=ORLEANS)
    intention, _raison = _decider(monde, ORLEANS, joueur=SAVOIE)
    assert (intention["sorte"], intention["cible"]) == (N.DROIT, SAVOIE)

    def contre_le_joueur(preparer, joueur=SAVOIE) -> bool:
        ici = copy.deepcopy(monde)
        preparer(ici)
        lue = _decider(ici, ORLEANS, joueur=joueur)
        return lue is not None and lue[0]["cible"] == SAVOIE

    un_homme, une_affaire = lambda m: _placer(m, SAVOIE, MILAN), lambda m: N.commencer(m, MILAN, N.HOMME, SAVOIE, None)
    recente, ancienne = (lambda m, i=i: _surprise(m, MILAN) and setattr(m.intrigues, "decouvertes", [replace(m.intrigues.decouvertes[-1], tick=m.ticks_ecoules - i)])
                         for i in (AN, 3 * AN))
    assert [contre_le_joueur(p) for p in (lambda m: None, un_homme, une_affaire, recente, ancienne)] == [True, False, False, False, True]
    # Contre un pays de l'IA, un second prince ne se retient pas.
    assert contre_le_joueur(un_homme, joueur=FRANCE)


# --- Une intrigue découverte chez elle -------------------------------------------------------------------------------

def _reponse(monde, victime, coupable, joueur=None, lendemain=1):
    """Ce que la victime de l'IA répond au coupable, tant de jours après la découverte."""
    monde.intrigues.decouvertes = []
    _surprise(monde, coupable, N.MECONTENT, victime)
    monde.ticks_ecoules += lendemain
    lues = NI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), joueur, True)
    lue = next((d["intention"] for d in lues if d["intention"]["type"] == GI.REPONDRE_A_UNE_INTRIGUE and d["intention"]["maison"] == victime), None)
    if lue is not None:
        assert I.recevoir_intention(copy.deepcopy(monde), lue) is not None and lue["coupable"] == coupable
    return lue and lue["reponse"]


def test_elle_repond_le_lendemain_selon_la_peur_qu_elle_inspire_et_son_caractere(monde):
    _doter(monde, GENEVE, 5_000)
    _caractere(monde, maison=MILAN)
    assert _reponse(monde, MILAN, GENEVE, lendemain=0) is None
    # Qui la craint paie ; le joueur, jamais.
    assert _reponse(monde, MILAN, GENEVE) == N.REPARATION and _reponse(monde, MILAN, GENEVE, joueur=GENEVE) == N.DENONCER
    # Qui ne la craint pas est dénoncé, ou voit son agent retourné par un ambitieux qui en a les moyens.
    assert _reponse(monde, GENEVE, MILAN) == N.DENONCER
    _caractere(monde, "ambitieux", maison=GENEVE)
    voulu = N.charger_regles().decouverte["retourne_sceau"] + REGLES.ia["sceau_garde"]
    _jauge(monde, "sceau", voulu - 1, GENEVE)
    assert _reponse(monde, GENEVE, MILAN) == N.DENONCER
    _jauge(monde, "sceau", voulu, GENEVE)
    assert _reponse(monde, GENEVE, MILAN) == N.RETOURNER
    # Celle qu'on a surprise chez le joueur attend le joueur.
    assert _reponse(monde, SAVOIE, MILAN, joueur=SAVOIE) is None


# --- Le dépôt --------------------------------------------------------------------------------------------------------

def test_tout_ce_qu_elle_decide_est_recu_par_le_depot_du_joueur(monde, monkeypatch):
    """Tous les pays y pensent le même jour, riches et sans crainte : chaque geste est reçu, et commence l'intrigue annoncée."""
    monkeypatch.setattr(NI, "_y_pense", lambda *_: True)
    monkeypatch.setattr(NI, "_jour_de_la_part", lambda *_: True)
    lecture = D.Lecture(monde)
    for maison in lecture.pays:
        _jauge(monde, "sceau", 100.0, maison)
        monde.monnaie.bourses[10433][0] -= 5_000
        MO.encaisser(monde.monnaie, maison, MO.CADEAUX, 5_000)
    decisions = NI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), None, True)
    assert len(decisions) > 60 and {d["intention"]["sorte"] for d in decisions} == {N.DROIT, N.HOMME}
    _deposer(monde, *(d["intention"] for d in decisions))
    assert {m: (a.sorte, a.cible) for m, a in monde.intrigues.affaires.items()} == {
        d["intention"]["maison"]: (d["intention"]["sorte"], d["intention"]["cible"]) for d in decisions}


def test_le_jour_de_l_ia_porte_ses_intrigues(depart, monkeypatch):
    """Par le vrai jour de l'IA, un mois après le départ : la Savoie dépose la sienne parmi ses autres gestes."""
    monde, alea = copy.deepcopy(depart), random.Random(0)
    while monde.ticks_ecoules <= c.FENETRE_FLUX_TICKS or not _jour_de_la_part(SAVOIE, monde.ticks_ecoules):
        J.avant_le_tick(monde)
        engine.tick(monde, alea, monde.ticks_ecoules)
    _jauge(monde, "sceau", 200.0)
    _doter(monde, SAVOIE, 60_000)
    _caractere(monde)
    monkeypatch.setattr(NI, "_y_pense", lambda *_: True)
    releve = []
    IA.jouer_ia(monde, releve, [m for m in toutes_les_maisons_de_l_ia(monde) if cle_du_registre(m) == SAVOIE])
    siennes = [e for e in releve if e["raison"]["regle"].startswith("elle_intrigue:")]
    assert [(e["intention"]["maison"], "refus" in e) for e in siennes] == [(SAVOIE, False)] and len(releve) > 1
