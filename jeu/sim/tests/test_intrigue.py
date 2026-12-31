"""Les intrigues (`sim/intrigue.py`, `sim/gestes_d_intrigue.py`).

- Les données : une règle mal écrite est refusée, et la faute nommée.
- Le devis : le talent de qui mène, celui de qui garde la cour, l'homme en place ; ce qu'il annonce ne change plus.
- Mener : chaque refus dit sa raison ; un mois impayé retarde ; une intrigue sans objet s'arrête sans rien changer.
- Réussir : chaque sorte change ce qu'elle dit et rien d'autre ; ni pièce ne naît ni ne se perd.
- Être découvert : ce qu'on y perd, ce que la victime y gagne, et ses trois réponses.
- Les droits et les offenses suivent leur terre et leur temps.
"""
import copy
from dataclasses import replace
import json
import math
import pickle
import random
import re

import pytest

import sim.constants as c
from sim import (conseil as CS, diplomatie as D, engine, famille as F, foncier as FO, gages as GA, gestes_d_etat as GE, gestes_d_intrigue as GI, heritage as H,
                 intentions as I, intrigue as N, jauges as J, lois as L, monnaie as MO, paix as P, raisons as R, sauvegarde, succession as SU, vassalite as V)
from sim.lecture_toml import lire_toml
from sim.model import ecrire_maitre
from sim.tests.test_famille_vie import _ne
from sim.tests.test_guerre import _illisible
from sim.tests.test_vassalite import BOURGOGNE, FRANCE, GENEVE, JOUR, MILAN, NICE, SALUCES, SAVOIE, _deposer, _ecart, _jauge, _refus
from sim.world import World

ECOSSE, SION, MONTFERRAT = "grande-2", "institution-101", "grande-73"
CHAMBERY, TERRE_DE_GENEVE, PARIS, COME = 10433, 10434, 10322, 10454
MOIS, SORTES = c.FENETRE_FLUX_TICKS, N.charger_regles().sortes
FORTUNE, PLUS_TARD = 50_000, 10 ** 6


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    """La Savoie en paix, riche en pièces et en points."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    for reserve in J.charger_regles().points:
        _jauge(monde, reserve, 200.0)
    _doter(monde, SAVOIE, FORTUNE)
    return monde


@pytest.fixture
def surpris(monkeypatch):
    """`surpris(True)` : tout est découvert dès le premier mois ; `surpris(False)` : rien ne l'est jamais."""
    def regler(toujours):
        monkeypatch.setattr(N, "_surpris", lambda monde, risque, *cles: toujours)
    regler(False)
    return regler


def _doter(monde, maison, florins) -> None:
    """Des pièces du trésor de France au sien, sans voyage."""
    MO.payer(monde, FRANCE, florins, MO.CADEAUX, CHAMBERY)
    monde.monnaie.bourses[CHAMBERY][0] -= florins
    MO.encaisser(monde.monnaie, maison, MO.CADEAUX, florins)


def _vider(monde, maison) -> None:
    MO.payer(monde, maison, MO.tresor_de(monde, maison), MO.CADEAUX, CHAMBERY)


def _mener(monde, sorte, cible, objet=None, maison=SAVOIE) -> dict:
    return {"type": GI.MENER_UNE_INTRIGUE, "maison": maison, "sorte": sorte, "cible": cible, "sujet": objet}


def _repondre(monde, coupable, reponse, maison=SAVOIE) -> dict:
    return {"type": GI.REPONDRE_A_UNE_INTRIGUE, "maison": maison, "coupable": coupable, "reponse": reponse}


def _placer(monde, cible, maison=SAVOIE, **champs) -> N.Homme:
    homme = N.Homme(**{"depuis": monde.ticks_ecoules, "florins": 20, "risque": 0.004, **champs})
    monde.intrigues.hommes = {**monde.intrigues.hommes, maison: {**N.hommes_de(monde, maison), cible: homme}}
    return homme


def _des_mois(monde, combien=1) -> None:
    """Tant de mois des intrigues seules."""
    for _ in range(combien):
        monde.ticks_ecoules += MOIS
        N.avancer(monde)


def _diplomate(monde, maison, talent) -> None:
    """Qui gouverne la maison vaut tant en diplomatie, et nul chancelier ne vaut mieux."""
    adulte = monde.ticks_ecoules - 40 * c.CALENDAR_DAYS_PER_YEAR
    F.ecrire(monde.famille, replace(F.chef_de(monde, maison), naissance=adulte, traits=(), mal=None, mal_depuis=None, talents=(5, talent, 5)))
    monde.famille.conseils = {m: places for m, places in monde.famille.conseils.items() if m != maison}
    assert N.qui_mene(monde, maison)[1] == talent


def _pretendant(monde, maison=GENEVE) -> str:
    return N.pretendants_a_soutenir(D.Lecture(monde), SAVOIE, maison)[0]


def _vassal(monde, cible=MILAN) -> str:
    return N.vassaux_a_soutenir(D.Lecture(monde), SAVOIE, cible)[0]


# sorte → sa cible et ce qui en donne l'objet, dans le monde de ces essais
CIBLES = {N.HOMME: (MILAN, lambda monde: None), N.DROIT: (GENEVE, lambda monde: TERRE_DE_GENEVE), N.BROUILLE: (FRANCE, lambda monde: ECOSSE),
          N.MECONTENT: (MILAN, _vassal), N.PRETENDANT: (GENEVE, _pretendant)}


def _commencer(monde, sorte) -> N.Affaire:
    """Cette intrigue commence, par le geste du joueur ; l'homme qu'elle demande est un agent retourné, qui ne coûte ni ne
    risque rien."""
    cible, objet = CIBLES[sorte]
    if SORTES[sorte].un_homme:
        _placer(monde, cible, florins=0, risque=0, fin=PLUS_TARD)
    _deposer(monde, _mener(monde, sorte, cible, objet(monde)))
    affaire = N.affaire_de(monde, SAVOIE)
    assert (affaire.sorte, affaire.cible, affaire.debut) == (sorte, cible, monde.ticks_ecoules)
    return affaire


def _souvenirs(monde, de, vers) -> dict:
    return {s.regle: s.points for s in monde.souvenirs if (s.de, s.vers) == (de, vers)}


def _des_intrigues(monde) -> list:
    return [r for r in monde.revendications if r.raison.source == N.SOURCE]


# --- Les données ----------------------------------------------------------------------------------

FAUTES = [
    (lambda d: d["regles"].pop("homme_risque"), "regles"),
    (lambda d: d["regles"].update(risque_au_moins=1.5), "risque_au_moins"),
    (lambda d: d["homme"].update(florins="x"), "homme.florins"),
    (lambda d: d["decouverte"].update(renom=math.nan), "decouverte.renom"),
    (lambda d: d["sortes"].pop("droit"), "sortes"),
    (lambda d: d["sortes"].update(poison=d["sortes"]["homme"]), "sortes"),
    (lambda d: d["sortes"]["droit"].pop("annees"), "sortes.droit"),
    (lambda d: d["sortes"]["homme"].update(annees=3), "sortes.homme"),
    (lambda d: d["sortes"]["homme"].update(jours=200), "sortes.homme.jours"),
    (lambda d: d["sortes"]["homme"].update(sceau=0), "sortes.homme.sceau"),
    (lambda d: d["sortes"]["homme"].update(risque=1), "sortes.homme"),
    (lambda d: d["sortes"]["homme"].update(un_homme=1), "un_homme"),
    (lambda d: d["sortes"]["homme"].update(nom=" "), "sortes.homme.nom"),
    (lambda d: d["ia"].update(annees_entre=None), "ia.annees_entre"),
    (lambda d: d["ia"].update(jamais=["beau"]), "ia.jamais"),
    (lambda d: d["ia"]["caracteres"].update(beau=1), "ia.caracteres"),
    (lambda d: d.update(poisons={}), "intrigue"),
]


@pytest.mark.parametrize("fausser, motif", FAUTES, ids=[str(i) for i in range(len(FAUTES))])
def test_une_donnee_qui_ne_tient_pas_est_refusee(fausser, motif):
    document = copy.deepcopy(lire_toml(N._CHEMIN))
    N.lire_regles(document)
    fausser(document)
    with pytest.raises(ValueError, match=re.escape(motif)):
        N.lire_regles(document)


def test_chaque_sorte_a_son_effet_et_son_objet():
    assert set(N._EFFETS) == set(SORTES) == set(CIBLES) and set(N.OBJETS) == set(N._REFUS_DE_L_OBJET) == set(SORTES) - {N.HOMME}


# --- Le devis -----------------------------------------------------------------------------------------

def test_le_meilleur_diplomate_du_prince_et_du_chancelier_mene_l_intrigue(monde):
    _diplomate(monde, SAVOIE, 3)
    chancelier = F.chef_de(monde, NICE)
    F.ecrire(monde.famille, replace(chancelier, naissance=0 - 40 * c.CALENDAR_DAYS_PER_YEAR, traits=(), talents=(1, 8, 1)))
    assert N.qui_mene(monde, SAVOIE) == (F.gouvernant(monde, SAVOIE), 3)
    CS.nommer(monde, SAVOIE, "chancelier", chancelier.id)
    assert (N.qui_mene(monde, SAVOIE)[0].id, N.qui_mene(monde, SAVOIE)[1]) == (chancelier.id, 8)
    # Un chancelier moins bon que son prince ne la mène pas.
    _diplomate(monde, MILAN, 9)
    assert N.qui_mene(monde, MILAN) == (F.gouvernant(monde, MILAN), 9)


def test_le_devis_d_un_prince_ordinaire_est_celui_des_donnees(monde):
    for maison in (SAVOIE, MILAN):
        _diplomate(monde, maison, N.charger_regles().regles["talent_ordinaire"])
    for identifiant, sorte in SORTES.items():
        lu = N.devis(D.Lecture(monde), SAVOIE, identifiant, MILAN)
        assert (lu.jours, lu.sceau, lu.par_mois) == (sorte.jours, sorte.sceau, sorte.risque)
        assert lu.florins == math.ceil(sorte.florins * GA.recettes_du_mois(monde, SAVOIE)) > 0
        assert lu.risque == pytest.approx(1 - (1 - sorte.risque) ** (sorte.jours / 30)) and sorte.risque < lu.risque < 1


def test_un_bon_meneur_va_plus_vite_un_bon_garde_decouvre_plus_et_un_homme_en_place_aide(monde):
    def lire(meneur, garde):
        _diplomate(monde, SAVOIE, meneur)
        _diplomate(monde, MILAN, garde)
        return N.devis(D.Lecture(monde), SAVOIE, N.DROIT, MILAN)

    ordinaire, habile, gardee = lire(5, 5), lire(9, 5), lire(5, 9)
    assert habile.jours < ordinaire.jours == gardee.jours and habile.par_mois < ordinaire.par_mois < gardee.par_mois
    assert habile.risque < ordinaire.risque < gardee.risque and habile.florins == ordinaire.florins == gardee.florins
    # Un talent sans égal en face ne met pas le risque hors de ses bornes.
    regles, base = N.charger_regles().regles, SORTES[N.DROIT].risque
    assert N.risque_du_mois(base, 10, 0, False) == base * regles["risque_au_moins"] and N.risque_du_mois(base, 0, 10, False) == base * regles["risque_au_plus"]
    lire(5, 5)
    _placer(monde, MILAN)
    aide = N.devis(D.Lecture(monde), SAVOIE, N.DROIT, MILAN)
    assert aide.jours == ordinaire.jours * regles["homme_duree"] and aide.par_mois == ordinaire.par_mois * regles["homme_risque"]


# --- Les refus ------------------------------------------------------------------------------------------

def _trois_hommes(monde) -> None:
    for cible in (FRANCE, GENEVE, SALUCES):
        _placer(monde, cible)


REFUS = [
    (lambda monde: None, lambda m: _mener(m, N.HOMME, SAVOIE), "soi-même"),
    (lambda monde: None, lambda m: _mener(m, N.HOMME, NICE), "son suzerain parle pour elle"),
    (lambda monde: None, lambda m: _mener(m, N.HOMME, "personne"), "cible inconnue"),
    (lambda monde: None, lambda m: _mener(m, N.HOMME, 12), "cible inconnue"),
    (lambda monde: None, lambda m: _mener(m, N.HOMME, MILAN, maison=NICE), "prince du pays"),
    (lambda monde: None, lambda m: _mener(m, N.HOMME, BOURGOGNE, maison=FRANCE), "l'hommage vous lie"),
    (lambda monde: None, lambda m: _mener(m, "poison", MILAN), "intrigue inconnue"),
    (lambda monde: None, lambda m: _mener(m, ["homme"], MILAN), "intrigue inconnue"),
    (lambda monde: None, lambda m: _mener(m, N.HOMME, MILAN, COME), "pas d'autre objet"),
    (lambda monde: None, lambda m: _mener(m, N.DROIT, FRANCE, PARIS), "ne touche pas la vôtre"),
    (lambda monde: None, lambda m: _mener(m, N.DROIT, FRANCE, [PARIS]), "ne touche pas la vôtre"),
    (lambda monde: None, lambda m: _mener(m, N.DROIT, FRANCE), "ne touche pas la vôtre"),
    (lambda monde: None, lambda m: _mener(m, N.BROUILLE, FRANCE, ECOSSE), "d'abord un homme"),
    (lambda monde: None, lambda m: _mener(m, N.BROUILLE, FRANCE, MILAN), "ne sont pas alliés"),
    (lambda monde: None, lambda m: _mener(m, N.MECONTENT, MILAN, NICE), "pas de ses vassaux"),
    (lambda monde: None, lambda m: _mener(m, N.PRETENDANT, GENEVE, "personne-grande-12"), "ne peut pas réclamer"),
    (lambda monde: _jauge(monde, "sceau", 9.0), lambda m: _mener(m, N.HOMME, MILAN), "Sceau"),
    (lambda monde: _vider(monde, SAVOIE), lambda m: _mener(m, N.HOMME, MILAN), "florins"),
    (lambda monde: _commencer(monde, N.DROIT), lambda m: _mener(m, N.HOMME, MILAN), "déjà une intrigue"),
    (lambda monde: _placer(monde, MILAN), lambda m: _mener(m, N.HOMME, MILAN), "déjà un homme"),
    (_trois_hommes, lambda m: _mener(m, N.HOMME, MILAN), "partout"),
    (lambda monde: I.recevoir_intention(monde, _mener(monde, N.HOMME, MILAN)), lambda m: _mener(m, N.HOMME, FRANCE), "déjà parti"),
    (lambda monde: None, lambda m: {"type": GI.CESSER_UNE_INTRIGUE, "maison": SAVOIE}, "aucune intrigue"),
    (lambda monde: None, lambda m: {"type": GI.RAPPELER_UN_HOMME, "maison": SAVOIE, "cible": MILAN}, "pas d'homme à cette cour"),
    (lambda monde: None, lambda m: _repondre(m, MILAN, N.DENONCER), "n'attend votre réponse"),
]


@pytest.mark.parametrize("preparer, intention, motif", REFUS, ids=[f"{i}-{motif[:20]}" for i, (_p, _i, motif) in enumerate(REFUS)])
def test_un_geste_impossible_est_refuse_avec_sa_raison(monde, surpris, preparer, intention, motif):
    preparer(monde)
    avant = monde.intrigues.en_document()
    refus = _refus(monde, intention(monde))
    assert motif in refus and monde.intrigues.en_document() == avant
    # Ce que l'écran peut montrer d'un geste bien formé se lit ; seule une intention mal écrite cite ce qu'elle a reçu.
    assert not _illisible(refus) or "inconnue" in refus


def test_une_loi_du_jour_prend_ses_points_avant_l_intrigue(monde):
    """Une loi donnée le même jour, puisée à la même réserve, laisse à l'intrigue ce qui reste."""
    loi = next(i for i, l in L.charger_regles().lois.items() if l.domaine == "sceau")
    _jauge(monde, "sceau", L.cout(monde, SAVOIE, loi) + SORTES[N.HOMME].sceau - 1)
    I.recevoir_intention(monde, {"type": GE.DONNER_UNE_LOI, "maison": SAVOIE, "loi": loi})
    assert "Sceau" in _refus(monde, _mener(monde, N.HOMME, MILAN))


# --- Mener ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("sorte", SORTES)
def test_une_intrigue_coute_ce_que_son_devis_annonce_et_aboutit_a_sa_date(monde, surpris, sorte):
    cible, objet = CIBLES[sorte]
    if SORTES[sorte].un_homme:
        _placer(monde, cible, florins=0, risque=0)
    lu, sceau, tresor = N.devis(D.Lecture(monde), SAVOIE, sorte, cible), J.etat(monde, SAVOIE, J.charger_regles())["sceau"], MO.tresor_de(monde, SAVOIE)
    _deposer(monde, _mener(monde, sorte, cible, objet(monde)))
    affaire = N.affaire_de(monde, SAVOIE)
    assert J.etat(monde, SAVOIE, J.charger_regles())["sceau"] == sceau - lu.sceau and (affaire.fin - affaire.debut, affaire.florins, affaire.risque) == (lu.jours, lu.florins, lu.par_mois)
    mois = lu.jours // MOIS
    for _ in range(mois):
        assert N.affaire_de(monde, SAVOIE) == affaire
        _des_mois(monde)
    assert N.affaire_de(monde, SAVOIE) is None and MO.tresor_de(monde, SAVOIE) == pytest.approx(tresor - mois * lu.florins)
    assert [(f["sorte"], f["issue"]) for f in monde.intrigues.faits] == [(sorte, N.REUSSIE)] and _ecart(monde) == pytest.approx(0, abs=1e-6)


def test_un_mois_impaye_retarde_l_intrigue_d_un_mois_et_ne_la_decouvre_pas(monde, surpris):
    affaire = _commencer(monde, N.DROIT)
    _vider(monde, SAVOIE)
    surpris(True)
    _des_mois(monde, 2)
    assert N.affaire_de(monde, SAVOIE) == replace(affaire, fin=affaire.fin + 2 * MOIS) and MO.tresor_de(monde, SAVOIE) == 0
    _doter(monde, SAVOIE, affaire.florins)
    _des_mois(monde)
    assert N.affaire_de(monde, SAVOIE) is None and monde.intrigues.faits[-1]["issue"] == N.DECOUVERTE


@pytest.mark.parametrize("sorte, lever", [
    (N.DROIT, lambda monde: [ecrire_maitre(lieu, SAVOIE) for lieu in monde.cells[TERRE_DE_GENEVE].lieux if lieu.maitre == GENEVE]),
    (N.BROUILLE, lambda monde: setattr(monde, "alliances", [a for a in monde.alliances if {a.a, a.b} != {FRANCE, ECOSSE}])),
    (N.MECONTENT, lambda monde: V._ecrire(monde, N.affaire_de(monde, SAVOIE).sujet, revolte=monde.ticks_ecoules)),
    (N.PRETENDANT, lambda monde: F.ecrire(monde.famille, replace(monde.famille.personnes[N.affaire_de(monde, SAVOIE).sujet], traits=("loyal",)))),
], ids=[N.DROIT, N.BROUILLE, N.MECONTENT, N.PRETENDANT])
def test_une_intrigue_qui_n_a_plus_d_objet_s_arrete_sans_rien_payer_ni_changer(monde, surpris, sorte, lever):
    _commencer(monde, sorte)
    lever(monde)
    surpris(True)
    tresor, souvenirs = MO.tresor_de(monde, SAVOIE), list(monde.souvenirs)
    _des_mois(monde)
    assert N.affaire_de(monde, SAVOIE) is None and monde.intrigues.faits[-1]["issue"] == N.SANS_OBJET
    assert MO.tresor_de(monde, SAVOIE) == tresor and monde.souvenirs == souvenirs and not _des_intrigues(monde) and not monde.intrigues.decouvertes


def test_on_renonce_a_une_intrigue_et_l_on_rappelle_un_homme(monde, surpris):
    _placer(monde, FRANCE)
    _commencer(monde, N.DROIT)
    _deposer(monde, {"type": GI.CESSER_UNE_INTRIGUE, "maison": SAVOIE}, {"type": GI.RAPPELER_UN_HOMME, "maison": SAVOIE, "cible": FRANCE})
    assert N.affaire_de(monde, SAVOIE) is None and N.hommes_de(monde, SAVOIE) == {} and SAVOIE not in monde.intrigues.hommes
    assert [f["issue"] for f in monde.intrigues.faits] == [N.ABANDONNEE, N.RAPPELE] and not _des_intrigues(monde)


# --- Réussir ----------------------------------------------------------------------------------------------

def _mener_au_bout(monde, sorte) -> N.Affaire:
    affaire = _commencer(monde, sorte)
    _des_mois(monde, (affaire.fin - affaire.debut) // MOIS)
    assert monde.intrigues.faits[-1]["issue"] == N.REUSSIE and not monde.intrigues.decouvertes
    return affaire


def test_un_homme_en_place_coute_chaque_mois_et_s_en_va_quand_on_ne_le_paie_plus(monde, surpris):
    _mener_au_bout(monde, N.HOMME)
    homme, tresor = N.hommes_de(monde, SAVOIE)[MILAN], MO.tresor_de(monde, SAVOIE)
    assert homme.florins == math.ceil(N.charger_regles().homme["florins"] * GA.recettes_du_mois(monde, SAVOIE)) > 0 and homme.fin is None
    _des_mois(monde, 3)
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(tresor - 3 * homme.florins) and N.florins_du_mois(monde, SAVOIE) == homme.florins
    assert MO.prevoir(monde, SAVOIE)[MO.INTRIGUES] == -homme.florins
    _vider(monde, SAVOIE)
    _des_mois(monde)
    assert N.hommes_de(monde, SAVOIE) == {} and monde.intrigues.faits[-1]["issue"] == N.IMPAYE and _ecart(monde) == pytest.approx(0, abs=1e-6)


def test_un_droit_donne_une_raison_de_guerre_sur_sa_terre(monde, surpris):
    assert R.raison_de_guerre(monde, SAVOIE, GENEVE).source != N.SOURCE
    autres = tuple(monde.revendications)
    _mener_au_bout(monde, N.DROIT)
    (droit,) = _des_intrigues(monde)
    assert monde.revendications == (*autres, droit) and N.droits_de(monde, SAVOIE) == [droit]
    assert (droit.maison, droit.cible, droit.raison.cell_id, droit.raison.regle) == (SAVOIE, GENEVE, TERRE_DE_GENEVE, R.REGLE_REVENDICATION)
    assert R.raison_de_guerre(monde, SAVOIE, GENEVE) == droit.raison
    lecture = D.Lecture(monde)
    assert lecture.reclame(SAVOIE, GENEVE, TERRE_DE_GENEVE) and not lecture.reclame(SAVOIE, GENEVE, CHAMBERY) and FO._convoite(lecture, SAVOIE, GENEVE, TERRE_DE_GENEVE)
    # On ne se forge pas deux fois le même droit.
    assert TERRE_DE_GENEVE not in N.terres_a_reclamer(lecture, SAVOIE, GENEVE)


def test_une_terre_reprise_de_droit_inquiete_moins_ses_voisins(monde, surpris):
    sans = copy.deepcopy(monde)
    _mener_au_bout(monde, N.DROIT)
    regles = D.charger_regles().souvenirs
    for lu, regle, autre in ((sans, D.CONQUETE_VOISINE, D.CONQUETE_DE_DROIT), (monde, D.CONQUETE_DE_DROIT, D.CONQUETE_VOISINE)):
        D._la_terre_a_change(lu, TERRE_DE_GENEVE, GENEVE, SAVOIE, D.PLACE_PRISE)
        inquiets = {s.de: s.points for s in lu.souvenirs if s.vers == SAVOIE and s.regle in (regle, autre)}
        assert inquiets and set(inquiets.values()) == {regles[regle].points} and not any(s.regle == autre for s in lu.souvenirs)
    assert abs(regles[D.CONQUETE_DE_DROIT].points) < abs(regles[D.CONQUETE_VOISINE].points)


def test_une_brouille_baisse_l_opinion_des_deux_allies_l_un_de_l_autre(monde, surpris):
    avant = D.Lecture(monde).opinion(FRANCE, ECOSSE), D.Lecture(monde).opinion(ECOSSE, FRANCE), D.Lecture(monde).opinion(ECOSSE, SAVOIE)
    _mener_au_bout(monde, N.BROUILLE)
    points, lecture = D.charger_regles().souvenirs[D.BROUILLE].points, D.Lecture(monde)
    assert _souvenirs(monde, FRANCE, ECOSSE)[D.BROUILLE] == _souvenirs(monde, ECOSSE, FRANCE)[D.BROUILLE] == points
    assert (lecture.opinion(FRANCE, ECOSSE), lecture.opinion(ECOSSE, FRANCE), lecture.opinion(ECOSSE, SAVOIE)) == pytest.approx((avant[0] + points, avant[1] + points, avant[2]))


def test_un_vassal_soutenu_touche_les_florins_et_se_tourne_vers_qui_les_donne(monde, surpris):
    affaire = _commencer(monde, N.MECONTENT)
    vassal, humeur = affaire.sujet, D.Lecture(monde).humeur(affaire.sujet)
    _des_mois(monde)
    recus = sum(p for coffres in monde.monnaie.en_route.values() for (qui, *_), p in coffres.items() if qui == vassal) + MO.tresor_de(monde, vassal)
    assert recus >= affaire.florins > 0
    _des_mois(monde, (affaire.fin - affaire.debut) // MOIS - 1)
    regles, lecture = D.charger_regles().souvenirs, D.Lecture(monde)
    assert _souvenirs(monde, vassal, MILAN)[D.APPUI_ETRANGER] == regles[D.APPUI_ETRANGER].points and _souvenirs(monde, vassal, SAVOIE)[D.FAVEUR] == regles[D.FAVEUR].points
    assert lecture.humeur(vassal) == pytest.approx(humeur + regles[D.APPUI_ETRANGER].points, abs=2)
    # S'il quitte son suzerain, il va d'abord à qui l'a aidé, dès lors que ce prince touche ses terres.
    if SAVOIE in V.candidats(lecture, vassal):
        assert V.candidats(lecture, vassal)[0] == SAVOIE


def test_un_vassal_qui_part_va_d_abord_a_qui_il_garde_le_meilleur_souvenir(monde):
    lecture = D.Lecture(monde)
    assert V.candidats(lecture, NICE) == [], "un vassal soumis ne cherche personne"
    for vassal in lecture.vassaux(SAVOIE):
        V._ecrire(monde, vassal, refuse=JOUR - 100, revolte=JOUR)
    essayes = {v: V.candidats(D.Lecture(monde), v) for v in lecture.vassaux(SAVOIE)}
    libres = {v: lus for v, lus in essayes.items() if len(lus) > 1 and not set(lus) & lecture.ennemis(SAVOIE)}
    assert libres
    for vassal, lus in sorted(libres.items()):
        D._retenir(monde, [(vassal, lus[-1], D.FAVEUR)])
        assert V.candidats(D.Lecture(monde), vassal) == [lus[-1], *lus[:-1]]


def test_un_pretendant_pousse_a_reclamer_ira_chez_qui_l_a_pousse(monde, surpris):
    affaire = _mener_au_bout(monde, N.PRETENDANT)
    pose, lecture = {"pretendant": affaire.sujet, "depuis": monde.ticks_ecoules}, D.Lecture(monde)
    assert monde.famille.contestations[GENEVE] == pose | {"appui": SAVOIE} and H.contestation_de(monde, GENEVE).id == affaire.sujet

    def hote(**champs):
        monde.famille.contestations[GENEVE] = pose | champs
        return H.hote_du_pretendant(lecture, GENEVE)

    # Chez qui l'a poussé, s'il peut le recevoir ; sinon chez celui où il serait allé sans personne.
    d_office = hote()
    recoivent = [pays for pays in lecture.pays if pays != d_office and hote(appui=pays) == pays]
    assert d_office is not None and recoivent and hote(appui=GENEVE) == hote(appui="grande-16") == d_office
    # Une succession déjà contestée ne se conteste pas deux fois.
    assert N.pretendants_a_soutenir(D.Lecture(monde), SAVOIE, GENEVE) == []


def test_un_fils_un_loyal_un_enfant_ou_une_femme_ne_reclament_pas(monde):
    """Seul un homme fait du sang, qui n'est pas de la descendance du chef, a une place à y prendre."""
    chef, qui = F.chef_de(monde, GENEVE), _pretendant(monde)
    individu = monde.famille.personnes[qui]
    for champs in ({"traits": ("loyal",)}, {"naissance": monde.ticks_ecoules - 10 * c.CALENDAR_DAYS_PER_YEAR}, {"sexe": F.FEMME}):
        F.ecrire(monde.famille, replace(individu, **champs))
        assert qui not in N.pretendants_a_soutenir(D.Lecture(monde), SAVOIE, GENEVE), champs
    F.ecrire(monde.famille, individu)
    _ne(monde, "personne-fils", 20, maison=GENEVE, pere=chef.id)
    assert SU.ordre(monde, GENEVE)[0] == ("personne-fils", "fils") and _pretendant(monde) == qui != chef.id


# --- Être découvert ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("sorte", [sorte for sorte in SORTES if sorte != N.HOMME])
def test_une_intrigue_decouverte_ne_change_rien_de_ce_qu_elle_voulait_et_offense_sa_victime(monde, surpris, sorte):
    affaire = _commencer(monde, sorte)
    _placer(monde, affaire.cible)
    renom, contestations = J.etat(monde, SAVOIE, J.charger_regles())["renom"], dict(monde.famille.contestations)
    surpris(True)
    _des_mois(monde)
    regles, souvenirs = N.charger_regles().decouverte, D.charger_regles().souvenirs
    assert N.affaire_de(monde, SAVOIE) is None and N.hommes_de(monde, SAVOIE) == {} and monde.intrigues.faits[-1]["issue"] == N.DECOUVERTE
    assert J.etat(monde, SAVOIE, J.charger_regles())["renom"] == renom + regles["renom"] < renom
    assert _souvenirs(monde, affaire.cible, SAVOIE)[D.INTRIGUE_DECOUVERTE] == souvenirs[D.INTRIGUE_DECOUVERTE].points < 0
    # Rien de ce qu'elle voulait n'est arrivé : la seule raison de guerre nouvelle est contre celui qui l'a menée.
    (offense,) = _des_intrigues(monde)
    assert N.est_une_offense(offense) and (offense.maison, offense.cible, offense.raison.cell_id) == (affaire.cible, SAVOIE, None)
    assert monde.famille.contestations == contestations and not any(s.regle in (D.BROUILLE, D.APPUI_ETRANGER, D.FAVEUR) for s in monde.souvenirs)
    trouvee = N.decouverte_a_trancher(monde, affaire.cible)
    assert (trouvee.coupable, trouvee.sorte, trouvee.sujet, trouvee.cell_id, trouvee.reponse) == (SAVOIE, sorte, affaire.sujet, affaire.cell_id, None)


def test_un_homme_surpris_ne_laisse_qu_un_mauvais_souvenir(monde, surpris):
    """En chemin ou en place, celui qui n'écoutait qu'aux portes n'offense personne."""
    for placer in (lambda: _commencer(monde, N.HOMME), lambda: _placer(monde, MILAN)):
        placer()
        renom, tresor = J.etat(monde, SAVOIE, J.charger_regles())["renom"], MO.tresor_de(monde, SAVOIE)
        surpris(True)
        _des_mois(monde)
        surpris(False)
        assert N.affaire_de(monde, SAVOIE) is None and N.hommes_de(monde, SAVOIE) == {} and MO.tresor_de(monde, SAVOIE) < tresor
        assert J.etat(monde, SAVOIE, J.charger_regles())["renom"] == renom and not _des_intrigues(monde) and N.decouverte_a_trancher(monde, MILAN) is None
        assert _souvenirs(monde, MILAN, SAVOIE)[D.AGENT_SURPRIS] < 0 and monde.intrigues.faits[-1]["issue"] == N.DECOUVERTE


def test_une_seconde_intrigue_decouverte_refait_l_offense_sans_la_doubler(monde, surpris):
    surpris(True)
    for _ in range(2):
        _commencer(monde, N.DROIT)
        _des_mois(monde, 12)
        N.repondre(monde, GENEVE, SAVOIE, N.DENONCER)
        _jauge(monde, "sceau", 100.0)
    (offense,) = _des_intrigues(monde)
    assert offense.raison.depuis == c.date_de_tick(monde.ticks_ecoules - 11 * MOIS)["annee"] and len(monde.intrigues.decouvertes) == 2


def _surprise(monde, coupable, sorte=N.DROIT, victime=SAVOIE) -> N.Decouverte:
    """L'intrigue de ce pays contre la Savoie vient d'être découverte."""
    N._decouvrir(monde, coupable, N.Affaire(sorte, victime, 0, monde.ticks_ecoules, 50, 0.01, CHAMBERY if sorte == N.DROIT else None))
    return monde.intrigues.decouvertes[-1]


def test_denoncer_coute_du_renom_au_coupable_et_l_estime_de_ses_voisins(monde):
    _surprise(monde, GENEVE)
    renom, lecture = J.etat(monde, GENEVE, J.charger_regles())["renom"], D.Lecture(monde)
    voisins = {m for cid in lecture.cellules(GENEVE) for m in lecture.voisins(cid)} - {GENEVE, SAVOIE}
    _deposer(monde, _repondre(monde, GENEVE, N.DENONCER))
    regles = N.charger_regles().decouverte
    assert J.etat(monde, GENEVE, J.charger_regles())["renom"] == renom + regles["denoncee_renom"] < renom
    marques = {s.de for s in monde.souvenirs if (s.vers, s.regle) == (GENEVE, D.INTRIGUE_DENONCEE)}
    assert marques and marques == {m for m in voisins if not lecture.lies(m, GENEVE)}
    # La raison de guerre reste, et la question ne se pose plus.
    assert [N.est_une_offense(r) for r in _des_intrigues(monde)] == [True] and N.decouverte_a_trancher(monde, SAVOIE) is None
    assert "n'attend votre réponse" in _refus(monde, _repondre(monde, GENEVE, N.DENONCER))


def test_une_reparation_paie_la_victime_et_eteint_sa_raison_de_guerre(monde):
    _doter(monde, GENEVE, 10_000)
    _surprise(monde, GENEVE)
    du, tresor = N.florins_d_une_reparation(monde, GENEVE), MO.tresor_de(monde, GENEVE)
    regles = N.charger_regles().decouverte
    assert du == math.floor(min(regles["reparation_mois"] * GA.recettes_du_mois(monde, GENEVE), regles["reparation_part_du_tresor"] * tresor)) > 0
    _deposer(monde, _repondre(monde, GENEVE, N.REPARATION))
    assert MO.tresor_de(monde, GENEVE) == pytest.approx(tresor - du) and _ecart(monde) == pytest.approx(0, abs=1e-6)
    assert not _des_intrigues(monde) and monde.intrigues.decouvertes[-1].reponse == N.REPARATION


def test_seul_un_pays_qui_craint_vos_armes_et_qui_a_de_quoi_paie_reparation(monde):
    _surprise(monde, FRANCE)
    assert "ne craint pas" in _refus(monde, _repondre(monde, FRANCE, N.REPARATION))
    _surprise(monde, GENEVE)
    _vider(monde, GENEVE)
    assert "trésor est vide" in _refus(monde, _repondre(monde, GENEVE, N.REPARATION))
    lecture = D.Lecture(monde)
    assert lecture.hommes(SAVOIE) + sum(map(lecture.hommes, lecture.allies(SAVOIE))) < N.charger_regles().decouverte["reparation_forces"] * lecture.hommes(FRANCE)


def test_un_agent_retourne_sert_cinq_ans_sans_rien_couter_ni_risquer(monde, surpris):
    _surprise(monde, GENEVE)
    sceau, tresor, regles = J.etat(monde, SAVOIE, J.charger_regles())["sceau"], MO.tresor_de(monde, SAVOIE), N.charger_regles().decouverte
    _deposer(monde, _repondre(monde, GENEVE, N.RETOURNER))
    assert J.etat(monde, SAVOIE, J.charger_regles())["sceau"] == sceau - regles["retourne_sceau"] and not _des_intrigues(monde)
    surpris(True)
    _des_mois(monde, 60)
    assert GENEVE in N.hommes_de(monde, SAVOIE) and MO.tresor_de(monde, SAVOIE) == tresor
    _des_mois(monde, 1)
    assert N.hommes_de(monde, SAVOIE) == {} and monde.intrigues.faits[-1]["issue"] == N.RAPPELE
    # Sans Sceau, ou quand on a déjà quelqu'un là-bas, on ne retourne personne.
    _surprise(monde, GENEVE)
    _jauge(monde, "sceau", regles["retourne_sceau"] - 1)
    assert "Sceau" in _refus(monde, _repondre(monde, GENEVE, N.RETOURNER))
    _placer(monde, GENEVE)
    assert "déjà un homme" in _refus(monde, _repondre(monde, GENEVE, N.RETOURNER))


def test_sans_reponse_l_intrigue_est_denoncee_au_dernier_jour_et_pas_avant(monde):
    trouvee = _surprise(monde, GENEVE)
    jours = N.charger_regles().decouverte["jours_pour_repondre"]
    for passes in range(1, jours):
        monde.ticks_ecoules += 1
        N.avancer(monde)
        assert N.decouverte_a_trancher(monde, SAVOIE) == trouvee and N.jours_pour_repondre(monde, trouvee) == jours - passes
    monde.ticks_ecoules += 1
    N.avancer(monde)
    assert N.decouverte_a_trancher(monde, SAVOIE) is None and (monde.intrigues.decouvertes[-1].reponse, monde.intrigues.decouvertes[-1].repondue) == (N.DENONCER, monde.ticks_ecoules)


def test_ce_qui_a_fini_depuis_longtemps_sort_du_monde_sauf_ce_qui_attend_une_reponse(monde, surpris):
    _mener_au_bout(monde, N.HOMME)
    N.rappeler(monde, SAVOIE, MILAN)
    _surprise(monde, GENEVE)
    monde.intrigues.decouvertes = [*monde.intrigues.decouvertes, replace(monde.intrigues.decouvertes[0], reponse=N.DENONCER, repondue=monde.ticks_ecoules)]
    N._oublier(monde.intrigues, monde.ticks_ecoules + N.charger_regles().regles["faits_gardes_jours"] - 1)
    assert len(monde.intrigues.faits) == len(monde.intrigues.decouvertes) == 2
    N._oublier(monde.intrigues, monde.ticks_ecoules + N.charger_regles().regles["faits_gardes_jours"])
    assert monde.intrigues.faits == [] and [d.reponse for d in monde.intrigues.decouvertes] == [None]


# --- Les droits et les offenses, avec le temps -----------------------------------------------------------------

def _au_premier_jour_de(monde, annee) -> None:
    """Le premier jour d'un mois des intrigues, dans cette année."""
    monde.ticks_ecoules = next(t for t in range((annee - 1400) * 365 // MOIS * MOIS, 10 ** 6, MOIS) if c.date_de_tick(t)["annee"] == annee)
    N._suivre_les_droits(N._Jour(monde))


def test_une_offense_est_une_raison_de_guerre_cinq_ans_et_ne_reclame_aucune_terre(monde):
    monde.revendications = ()
    _surprise(monde, GENEVE)
    lecture, (offense,) = D.Lecture(monde), _des_intrigues(monde)
    assert R.raison_de_guerre(monde, SAVOIE, GENEVE) == offense.raison and offense.raison.regle == R.REGLE_OFFENSE
    assert lecture.revendications == {} and not lecture.reclame(SAVOIE, GENEVE, TERRE_DE_GENEVE) and N.droits_de(monde, SAVOIE) == []
    annees = N.charger_regles().decouverte["offense_annees"]
    _au_premier_jour_de(monde, 1400 + annees)
    assert _des_intrigues(monde) == [offense]
    _au_premier_jour_de(monde, 1401 + annees)
    assert _des_intrigues(monde) == []


def test_une_offense_ne_permet_pas_de_prendre_un_vassal_par_traite(monde):
    """Une vraie revendication détache un vassal de son lointain suzerain ; une offense, non."""
    par_id = R.index_des_maisons(monde)
    vassal = next(m for m, liens in sorted(monde.liens_des_maisons.items()) if par_id[m].suzerain is None and SAVOIE not in R.chaine(monde, par_id, m))
    for regle, permis in ((R.REGLE_REVENDICATION, True), (R.REGLE_OFFENSE, False)):
        monde.revendications = (R.Revendication(SAVOIE, vassal, R.Raison(regle, "Essai", "Essai", 1400, N.SOURCE)),)
        assert P._peut_quitter(monde, par_id, vassal, SAVOIE) is permis


def test_un_droit_suit_sa_terre_et_s_eteint_quand_on_la_tient_ou_qu_il_a_trop_tarde(monde, surpris):
    _mener_au_bout(monde, N.DROIT)
    (droit,), autres = _des_intrigues(monde), [r for r in monde.revendications if r.raison.source != N.SOURCE]
    ceux_de_geneve = [lieu for lieu in monde.cells[TERRE_DE_GENEVE].lieux if lieu.maitre == GENEVE]
    assert ceux_de_geneve and SION not in {D.Lecture(monde).tete(l.maitre) for l in monde.cells[TERRE_DE_GENEVE].lieux if l.maitre is not None}
    for lieu in ceux_de_geneve:
        ecrire_maitre(lieu, SION)
    _des_mois(monde)
    assert _des_intrigues(monde) == [replace(droit, cible=SION)]
    # Un quart de siècle après, il vaut encore ; l'année suivante, plus.
    tard, annees = copy.deepcopy(monde), SORTES[N.DROIT].annees
    _au_premier_jour_de(tard, droit.raison.depuis + annees)
    assert len(_des_intrigues(tard)) == 1
    _au_premier_jour_de(tard, droit.raison.depuis + annees + 1)
    assert _des_intrigues(tard) == [] and list(tard.revendications) == autres
    # La terre au pays qui le porte, il n'a plus rien à réclamer.
    for lieu in monde.cells[TERRE_DE_GENEVE].lieux:
        ecrire_maitre(lieu, SAVOIE)
    _des_mois(monde)
    assert _des_intrigues(monde) == [] and list(monde.revendications) == autres


# --- Le hasard, la partie sauvée et le jour du monde -------------------------------------------------------------

def test_un_risque_est_une_frequence_et_deux_mondes_pareils_tirent_pareil(monde):
    tirages = []
    for tick in range(4000):
        monde.ticks_ecoules = tick
        tirages.append(N._surpris(monde, 0.1, SAVOIE, 0))
    assert 0.08 < sum(tirages) / len(tirages) < 0.12
    jumeau = copy.deepcopy(monde)
    jumeau.ticks_ecoules = 17
    assert N._surpris(jumeau, 0.1, SAVOIE, 0) == tirages[17] and not N._surpris(jumeau, 0, SAVOIE, 0) and N._surpris(jumeau, 1, SAVOIE, 0)


def test_le_monde_ecrit_et_relit_ses_intrigues(monde, surpris):
    assert "intrigues" not in World.charger(rng_seed=0).to_dict(), "un monde neuf n'en a pas"
    _mener_au_bout(monde, N.DROIT)
    _commencer(monde, N.BROUILLE)
    _surprise(monde, GENEVE)
    relu = pickle.loads(pickle.dumps(monde))
    assert relu.intrigues == monde.intrigues and relu.to_dict() == monde.to_dict() and "intrigues" not in sauvegarde.DERIVES
    ecrit = json.loads(json.dumps(monde.to_dict()))
    assert set(ecrit["intrigues"]) == {"affaires", "hommes", "decouvertes", "dernieres", "faits"} and ecrit["intrigues"]["affaires"][SAVOIE]["sujet"] == ECOSSE
    assert sum(r["raison"]["source"] == N.SOURCE for r in ecrit["droits_gagnes"]) == 2


def test_dans_le_jour_du_monde_l_intrigue_avance_et_la_piece_se_garde(monde, surpris):
    """Par le vrai tick : un mois d'intrigue payé au siège de sa cible, et l'IA absente."""
    I.recevoir_intention(monde, _mener(monde, N.HOMME, MILAN))
    alea, depenses = random.Random(0), 0
    for _ in range(MOIS + 1):
        J.avant_le_tick(monde)
        engine.tick(monde, alea, monde.ticks_ecoules)
    affaire = N.affaire_de(monde, SAVOIE)
    assert affaire.debut == JOUR and affaire.fin > monde.ticks_ecoules and _ecart(monde) == pytest.approx(0, abs=1e-6)
    lignes = [mois[MO.INTRIGUES] for mois in monde.monnaie.comptes[SAVOIE].values() if MO.INTRIGUES in mois]
    assert lignes == [-affaire.florins]


def test_un_monde_sans_famille_ni_monnaie_n_intrigue_pas():
    """Un monde construit à la main n'a pas ces états : tout s'y lit, et rien ne s'y mène."""
    monde = type("Monde", (), {"revendications": (), "ticks_ecoules": 0})()
    assert N.intrigues_de(monde) is None and N.affaire_de(monde, SAVOIE) is None and N.hommes_de(monde, SAVOIE) == {} and N.decouverte_a_trancher(monde, SAVOIE) is None
    assert N.florins_du_mois(monde, SAVOIE) == 0 and N.avancer(monde) is None
    assert GI.verifier(monde, {"type": GI.CESSER_UNE_INTRIGUE, "maison": SAVOIE}) == ("ce monde n'a pas d'intrigues", None)
