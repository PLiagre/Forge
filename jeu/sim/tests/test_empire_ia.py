"""Ce qu'un pays de l'IA fait de l'Empire et de l'Église (`sim/empire_ia.py`).

- L'Empire : un prince se présente quand assez d'électeurs voteraient pour lui ; hors de l'Empire, seul un ambitieux y pense.
- Un titre : il le demande quand tout y est et que celui qui l'accorde dirait oui ; à qui le lui demande, il répond le lendemain.
- Il garde son Sceau pour l'un et l'autre : ce qu'il dépense ailleurs attend.
- L'Église : il fait pénitence ou change de pape selon son caractère, revient à un pape quand son clergé lui en veut, et dit au
  concile s'il le suit.
- Tout passe par le dépôt du joueur, sans refus, et ses points ne paient jamais deux gestes.
"""
import copy
import random

import pytest

import sim.constants as c
from sim import (diplomatie as D, diplomatie_ia as DI, empire as E, empire_ia as EI, engine, gestes_d_empire as GE, ia as IA, intentions as I, intrigue as N,
                 intrigue_ia as NI, jauges as J, ordres as O, papes as P)
from sim.capitales import cle_du_registre, toutes_les_maisons_de_l_ia
from sim.ia import _jour_de_la_part
from sim.tests.test_empire import (AUTRICHE, BOHEME, COLOGNE, EN_1400, MAYENCE, PALATINAT, SAXE, TREVES, _aimer, _elever, _prete, _un_homme_fait, _vacance,
                                   sans_seuil)  # noqa: F401 — sans_seuil est une fixture
from sim.tests.test_intrigue import _doter, _vider
from sim.tests.test_vassalite import FRANCE, JOUR, SAVOIE, _deposer, _jauge
from sim.world import World

REGLES = E.charger_regles()
PISE = EN_1400.conciles[0]


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    """L'Europe du soixantième jour ; la Savoie, l'Autriche et la France ont des points, la Savoie des pièces."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    for maison in (SAVOIE, AUTRICHE, FRANCE):
        _jauge(monde, "sceau", 200.0, maison)
    _doter(monde, SAVOIE, 90_000)
    _un_homme_fait(monde, SAVOIE)
    return monde


def _son_jour(monde, maison=SAVOIE) -> None:
    while not _jour_de_la_part(maison, monde.ticks_ecoules):
        monde.ticks_ecoules += 1


def _decider(monde, maison=SAVOIE, joueur=None, pleine=True, propositions=()):
    """`(intention, raison)` de cette maison, son jour du mois venu ; None si elle ne fait rien."""
    _son_jour(monde, maison)
    lues = EI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), joueur, pleine, propositions)
    return next(((d["intention"], d["raison"]) for d in lues if d["intention"]["maison"] == maison), None)


def _regle(monde, *args, **plus) -> str | None:
    lue = _decider(monde, *args, **plus)
    return lue and lue[1]["regle"]


def _voulu(monde, candidat, *electeurs, **champs) -> None:
    """Ce prince est un homme fait, et ces électeurs seuls voteraient pour lui."""
    _un_homme_fait(monde, candidat, **champs)
    for electeur in EN_1400.electeurs:
        if electeur != candidat:
            _aimer(monde, electeur, candidat, 90 if electeur in electeurs else -90)


# --- L'Empire ------------------------------------------------------------------------------------------

def test_un_prince_se_presente_quand_assez_d_electeurs_le_voudraient(monde):
    assert REGLES.ia["voix_au_moins"] == 2
    _voulu(monde, AUTRICHE, MAYENCE, COLOGNE)
    assert EI.ses_voix(D.Lecture(monde), AUTRICHE) == 0 and _regle(monde, AUTRICHE) != "elle_se_presente_a_l_empire", "le trône n'est pas à prendre"
    _vacance(monde)
    intention, raison = _decider(monde, AUTRICHE)
    assert intention == {"type": GE.SE_PRESENTER, "maison": AUTRICHE} and (raison["regle"], raison["voix"]) == ("elle_se_presente_a_l_empire", 2)
    # Le joueur se présente lui-même, et rien ne se décide avant un mois de mesures.
    assert _decider(monde, AUTRICHE, joueur=AUTRICHE) is _decider(monde, AUTRICHE, pleine=False) is None
    _voulu(monde, AUTRICHE, MAYENCE)
    assert EI.ses_voix(D.Lecture(monde), AUTRICHE) == 1 and _regle(monde, AUTRICHE) != "elle_se_presente_a_l_empire"


def test_il_ne_se_presente_pas_contre_plus_aime_que_lui(monde):
    _voulu(monde, AUTRICHE, MAYENCE, COLOGNE, TREVES)
    _un_homme_fait(monde, PALATINAT)
    _vacance(monde, PALATINAT)
    for electeur, points in ((MAYENCE, 100), (COLOGNE, 100), (TREVES, -90), (SAXE, 100), (BOHEME, 100)):
        _aimer(monde, electeur, PALATINAT, points)
    assert EI.ses_voix(D.Lecture(monde), AUTRICHE) == 1
    monde.empire.election.candidats.clear()
    assert EI.ses_voix(D.Lecture(monde), AUTRICHE) == 3


def test_hors_de_l_empire_seul_un_ambitieux_y_pense(monde):
    _vacance(monde)
    _voulu(monde, FRANCE, MAYENCE, COLOGNE)
    assert not E.est_de_l_empire(D.Lecture(monde), FRANCE) and EI.ses_voix(D.Lecture(monde), FRANCE) == 0
    _voulu(monde, FRANCE, MAYENCE, COLOGNE, traits=("ambitieux",))
    assert EI.ses_voix(D.Lecture(monde), FRANCE) == 2 and _regle(monde, FRANCE) == "elle_se_presente_a_l_empire"


def test_a_la_veille_du_vote_elle_soutient_le_candidat_qu_elle_prefere(monde):
    _un_homme_fait(monde, AUTRICHE)
    _un_homme_fait(monde, PALATINAT)
    _aimer(monde, SAVOIE, AUTRICHE, 5)
    _aimer(monde, SAVOIE, PALATINAT, 40)
    _vacance(monde, AUTRICHE, PALATINAT, vote=monde.ticks_ecoules + 10 ** 4)
    assert _regle(monde) != "elle_soutient_un_candidat", "le vote est loin"
    _vacance(monde, AUTRICHE, PALATINAT, vote=monde.ticks_ecoules + REGLES.election["jours_de_la_question"])
    intention, _raison = _decider(monde)
    assert intention == {"type": GE.SOUTENIR_UN_CANDIDAT, "maison": SAVOIE, "candidat": PALATINAT}
    # Le Sceau qu'elle garde toujours ne sert pas à cela, et elle n'appuie pas qui lui est indifférent.
    _jauge(monde, "sceau", REGLES.ia["sceau_garde"] + REGLES.election["appui_sceau"] - 1.0)
    assert _regle(monde) != "elle_soutient_un_candidat"
    _jauge(monde, "sceau", 200.0)
    _aimer(monde, SAVOIE, PALATINAT, REGLES.ia["opinion_pour_soutenir"] - 1)
    assert _regle(monde) != "elle_soutient_un_candidat"


# --- Un titre --------------------------------------------------------------------------------------------

def test_elle_demande_le_titre_qu_on_lui_accorderait(monde, sans_seuil, monkeypatch):
    _prete(monde)
    _aimer(monde, BOHEME, SAVOIE, 90)
    intention, raison = _decider(monde)
    assert intention == {"type": GE.DEMANDER_UN_TITRE, "maison": SAVOIE, "titre": E.DUC} and raison["regle"] == "elle_demande_un_titre"

    def demande(preparer) -> bool:
        ici = copy.deepcopy(monde)
        preparer(ici)
        return _regle(ici) == "elle_demande_un_titre"

    assert demande(lambda m: None)
    for preparer in (lambda m: _aimer(m, BOHEME, SAVOIE, -90), lambda m: _vider(m, SAVOIE), lambda m: _jauge(m, "sceau", 39.0), lambda m: _jauge(m, "renom", 0.0),
                     lambda m: _elever(m, SAVOIE, E.ROI)):
        assert not demande(preparer)
    # Au joueur, elle ne demande rien tant qu'une autre demande l'attend ; et sa réponse, elle ne la devine pas.
    assert _regle(monde, joueur=BOHEME) == "elle_demande_un_titre"
    monkeypatch.setattr(DI, "_joueur_a_deranger", lambda lecture, joueur: False)
    assert _regle(monde, joueur=BOHEME) != "elle_demande_un_titre"


@pytest.mark.parametrize("opinion, regle, titre", [(90, "elle_accorde_un_titre", E.DUC), (-90, "elle_refuse_un_titre", "comte")])
def test_a_qui_lui_demande_un_titre_elle_repond_le_lendemain(monde, sans_seuil, opinion, regle, titre):
    _prete(monde)
    _deposer(monde, {"type": GE.DEMANDER_UN_TITRE, "maison": SAVOIE, "titre": E.DUC})
    _aimer(monde, BOHEME, SAVOIE, opinion)

    def reponses(monde) -> list:
        return [d for d in DI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), None, False) if d["intention"]["maison"] == BOHEME]

    (attend,) = [d for d in monde.demandes if d.sorte == E.TITRE]
    monde.ticks_ecoules = attend.tick
    assert reponses(monde) == []
    monde.ticks_ecoules += 1
    (reponse,) = reponses(monde)
    assert reponse["raison"]["regle"] == regle and reponse["raison"]["cible"] == SAVOIE and reponse["raison"]["raisons"]
    _deposer(monde, reponse["intention"])
    assert E.titre_de(monde, SAVOIE).identifiant == titre


# --- Ce qu'elle garde ---------------------------------------------------------------------------------------

def _justice(monde, maison) -> bool:
    """Vrai si elle asseoit le droit ce mois-ci."""
    fiche = next(m for m in toutes_les_maisons_de_l_ia(monde) if cle_du_registre(m) == maison)
    lue = IA._proposition_de_jauge(monde, fiche, maison, J.charger_regles(), D.Lecture(monde))
    return lue is not None and lue["intention"]["geste"] == "asseoir_le_droit"


def test_elle_garde_de_quoi_se_presenter_a_l_empire(monde):
    cout, voulu = J.charger_regles().gestes["asseoir_le_droit"]["cout"]["sceau"], REGLES.election["sceau"]
    _jauge(monde, "concorde", 0.0, AUTRICHE)
    _jauge(monde, "droit", 50.0, AUTRICHE)
    _jauge(monde, "sceau", cout + voulu - 1.0, AUTRICHE)
    _voulu(monde, AUTRICHE, MAYENCE, COLOGNE)
    assert EI.a_garder(D.Lecture(monde), AUTRICHE) == 0 and _justice(monde, AUTRICHE)
    _vacance(monde)
    assert EI.a_garder(D.Lecture(monde), AUTRICHE) == voulu and not _justice(monde, AUTRICHE)
    _jauge(monde, "sceau", float(cout + voulu), AUTRICHE)
    assert _justice(monde, AUTRICHE)
    # Une fois candidate, ou quand nul ne la veut, elle n'attend plus rien.
    _voulu(monde, AUTRICHE)
    assert EI.a_garder(D.Lecture(monde), AUTRICHE) == 0


def test_elle_garde_le_prix_du_titre_qu_on_lui_accorderait(monde, sans_seuil):
    cout, voulu = J.charger_regles().gestes["asseoir_le_droit"]["cout"]["sceau"], REGLES.demandes[E.DUC]["sceau"]
    _prete(monde)
    _jauge(monde, "concorde", 0.0)
    _jauge(monde, "sceau", cout + voulu - 1.0)
    _aimer(monde, BOHEME, SAVOIE, 90)
    assert EI.a_garder(D.Lecture(monde), SAVOIE) == voulu and not _justice(monde, SAVOIE)
    # Ses pièces ne comptent pas : elle épargne pour ce titre.
    _vider(monde, SAVOIE)
    assert EI.a_garder(D.Lecture(monde), SAVOIE) == voulu
    _aimer(monde, BOHEME, SAVOIE, -90)
    assert EI.a_garder(D.Lecture(monde), SAVOIE) == 0 and _justice(monde, SAVOIE)
    # Tant que son Droit n'y suffit pas, elle l'asseoit d'abord.
    _aimer(monde, BOHEME, SAVOIE, 90)
    _jauge(monde, "droit", REGLES.demandes[E.DUC]["droit"] - 1.0)
    assert EI.a_garder(D.Lecture(monde), SAVOIE) == 0 and _justice(monde, SAVOIE)


def test_ce_qu_elle_garde_ne_paie_ni_une_intrigue_ni_deux_gestes(monde, monkeypatch):
    monkeypatch.setattr(NI, "_y_pense", lambda *_: True)
    _son_jour(monde)

    def intrigue() -> bool:
        lues = NI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), None, True)
        return any(d["intention"]["maison"] == SAVOIE for d in lues)

    un_homme = min(sorte.sceau for sorte in N.charger_regles().sortes.values())
    for garde, voulue in ((0.0, True), (200.0 - un_homme, True), (201.0 - un_homme, False)):
        monkeypatch.setattr(EI, "a_garder", lambda lecture, maison, garde=garde: garde)
        assert intrigue() == voulue, garde


def test_la_diplomatie_ne_depense_pas_les_points_deja_pris_ce_jour(monde, monkeypatch):
    """Une garantie se décide après la justice du même jour : ses points n'en paient pas deux."""
    _son_jour(monde)
    garantie = {"type": I.TYPE_GARANTIR, "maison": SAVOIE, "cible": FRANCE}, {"regle": "elle_protege_un_voisin"}
    monkeypatch.setattr(DI, "_GESTES_DU_MOIS", (lambda lecture, maison, joueur: garantie if maison == SAVOIE else None,))
    justice = {"intention": {"type": I.TYPE_DEPENSER_JAUGE, "maison": SAVOIE, "geste": "asseoir_le_droit"}}
    pris, cout = (I.points_d_une_intention(monde, i)["sceau"] for i in (justice["intention"], garantie[0]))

    def garantit(sceau, propositions=()) -> bool:
        _jauge(monde, "sceau", sceau)
        lues = DI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), None, True, propositions)
        return any(d["intention"] == garantie[0] for d in lues)

    assert pris > cout > 0 and garantit(float(cout)) and not garantit(cout - 1.0)
    assert not garantit(pris + cout - 1.0, [justice]) and garantit(float(pris + cout), [justice])


# --- L'Église --------------------------------------------------------------------------------------------------

def test_une_excommuniee_paie_sa_penitence_ou_change_de_pape_selon_son_prince(monde):
    P._excommunier(monde, SAVOIE, P.COLERE)
    assert _decider(monde) == ({"type": GE.FAIRE_PENITENCE, "maison": SAVOIE}, {"regle": "elle_fait_penitence", "cible": None})
    _un_homme_fait(monde, SAVOIE, traits=("cassant",))
    intention, raison = _decider(monde)
    assert intention == {"type": GE.RECONNAITRE_UN_PAPE, "maison": SAVOIE, "pape": "rome"} and raison["regle"] == "elle_change_de_pape"
    # Sans les pièces, un prince qui plierait attend de les avoir.
    _un_homme_fait(monde, SAVOIE)
    _vider(monde, SAVOIE)
    assert _regle(monde) != "elle_fait_penitence"


def test_elle_change_de_pape_quand_ceux_qui_comptent_en_suivent_un_autre(monde):
    lecture = D.Lecture(monde)
    comptent = {*lecture.allies(SAVOIE), *lecture.menaces(SAVOIE), *(m for m in lecture.pays if lecture.se_touchent(SAVOIE, m))} - {SAVOIE}
    catholiques = sorted(m for m in comptent if P.est_catholique(monde, m))
    voulus = REGLES.ia["opinion_gagnee"] // -D.charger_regles().raisons["autre_obedience"].points
    assert len(catholiques) > voulus > 1

    def change(romains) -> bool:
        monde.eglise.obediences = {**monde.eglise.obediences, **dict.fromkeys(catholiques, "avignon"), **dict.fromkeys(catholiques[:romains], "rome")}
        lue = _decider(monde)
        return lue is not None and lue[0] == {"type": GE.RECONNAITRE_UN_PAPE, "maison": SAVOIE, "pape": "rome"} and lue[1]["opinion"] >= REGLES.ia["opinion_gagnee"]

    # Y passer rend l'opinion de ceux de Rome et ôte celle des autres : il faut que les premiers l'emportent d'assez.
    seuil = next(n for n in range(len(catholiques) + 1) if n - (len(catholiques) - n) >= voulus)
    assert [change(n) for n in (0, seuil - 1, seuil, len(catholiques))] == [False, False, True, True]


def test_sans_pape_elle_revient_au_sien_quand_son_clerge_lui_en_veut(monde):
    seuil = REGLES.ia["clerge_sans_pape"]

    def aimee(points) -> None:
        """Ce que son clergé pense d'elle le jour où elle décide, à ce compte."""
        _son_jour(monde, FRANCE)
        monde.ordres.memoires = {**monde.ordres.memoires, FRANCE: ()}
        O.retenir(monde, FRANCE, P.CLERGE, P.ABSOUS, "Essai", points - D.Lecture(monde).loyaute(FRANCE, P.CLERGE), 10)
        assert D.Lecture(monde).loyaute(FRANCE, P.CLERGE) == pytest.approx(points)

    aimee(seuil - 1)
    assert _regle(monde, FRANCE) != "elle_revient_a_son_pape", "elle l'a quitté il y a moins de trois ans"
    monde.ticks_ecoules = monde.eglise.changements[FRANCE] + REGLES.obedience["jours_entre"]
    aimee(seuil)
    assert _regle(monde, FRANCE) != "elle_revient_a_son_pape"
    aimee(seuil - 1)
    intention, raison = _decider(monde, FRANCE)
    assert intention == {"type": GE.RECONNAITRE_UN_PAPE, "maison": FRANCE, "pape": "avignon"} and raison["regle"] == "elle_revient_a_son_pape"
    # Quand plus personne ne suit celui qu'elle a quitté, elle en prend un autre.
    monde.eglise.obediences = {m: "rome" if pape == "avignon" else pape for m, pape in monde.eglise.obediences.items()}
    assert _decider(monde, FRANCE)[0]["pape"] == "rome"


def test_elle_laisse_passer_un_mois_puis_dit_au_concile_ce_qui_pese_pour_elle(monde):
    """Tous les pays, chacun à son jour : les uns le suivent, les autres non, et chacun selon ce que le monde en lit."""
    ouvert = monde.ticks_ecoules
    monde.eglise.concile, regle = P.Concile(PISE.id, ouvert, ouvert + 93), {True: "elle_suit_le_concile", False: "elle_garde_son_pape"}

    def reponses() -> dict:
        lues = EI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), None, True)
        return {d["intention"]["maison"]: d for d in lues if d["intention"]["type"] == GE.REPONDRE_AU_CONCILE}

    for tick in range(ouvert, ouvert + REGLES.concile["jours_de_reflexion"]):
        monde.ticks_ecoules = tick
        assert reponses() == {}
    lues = {}
    for tick in range(ouvert + REGLES.concile["jours_de_reflexion"], ouvert + REGLES.concile["jours_de_reflexion"] + c.FENETRE_FLUX_TICKS):
        monde.ticks_ecoules = tick
        lecture = D.Lecture(monde)
        for maison, d in reponses().items():
            avis = P.peser_le_concile(lecture, maison)
            assert d["intention"]["suit"] == avis["accepte"] and d["raison"]["regle"] == regle[avis["accepte"]] and d["raison"]["total"] == avis["total"]
            lues[maison] = avis["accepte"]
    catholiques = {m for m in D.Lecture(monde).pays if P.est_catholique(monde, m)}
    assert lues.keys() == catholiques and set(lues.values()) == {True, False}


# --- Le dépôt -----------------------------------------------------------------------------------------------------

def test_tout_ce_qu_elle_decide_est_recu_par_le_depot_du_joueur(monde, monkeypatch, sans_seuil):
    """Un trône vide, des excommuniés, un pape que la moitié des voisins ne suit pas : tous les pays décident le même jour, et chaque
    geste est reçu."""
    monkeypatch.setattr(EI, "_jour_de_la_part", lambda *_: True)
    _voulu(monde, AUTRICHE, MAYENCE, COLOGNE)
    _prete(monde)
    _aimer(monde, BOHEME, SAVOIE, 90)
    for maison in D.Lecture(monde).pays:
        _jauge(monde, "sceau", 100.0, maison)
    P._excommunier(monde, MAYENCE, P.COLERE)
    monde.empire.election = E.Election(monde.ticks_ecoules, monde.ticks_ecoules + 20, E.DEPOSITION, {})
    decisions = EI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), None, True)
    regles = {d["raison"]["regle"] for d in decisions}
    assert {"elle_demande_un_titre", "elle_se_presente_a_l_empire", "elle_change_de_pape"} <= regles
    _deposer(monde, *(d["intention"] for d in decisions))
    assert AUTRICHE in monde.empire.election.candidats and SAVOIE in monde.empire.demandes


def test_le_jour_de_l_ia_porte_ses_gestes(depart, sans_seuil):
    """Par le vrai jour de l'IA, un mois après le départ : la Savoie demande son titre parmi ses autres gestes, et rien n'est refusé."""
    monde, alea = copy.deepcopy(depart), random.Random(0)
    while monde.ticks_ecoules <= c.FENETRE_FLUX_TICKS or not _jour_de_la_part(SAVOIE, monde.ticks_ecoules):
        J.avant_le_tick(monde)
        engine.tick(monde, alea, monde.ticks_ecoules)
    _un_homme_fait(monde, SAVOIE)
    _prete(monde)
    _jauge(monde, "sceau", 200.0)
    _doter(monde, SAVOIE, 90_000)
    _aimer(monde, BOHEME, SAVOIE, 90)
    releve = []
    IA.jouer_ia(monde, releve, [m for m in toutes_les_maisons_de_l_ia(monde) if cle_du_registre(m) == SAVOIE])
    siennes = [e for e in releve if e["intention"]["type"] == GE.DEMANDER_UN_TITRE]
    assert [(e["intention"]["maison"], "refus" in e) for e in siennes] == [(SAVOIE, False)] and len(releve) > 1
