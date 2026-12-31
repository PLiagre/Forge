"""Qui tient quoi, lu une fois pour tous (`sim/tenures.py`).

Ce que ces épreuves prouvent, et ce qui les fait échouer :

- une lecture gardée vaut toujours celle qu'on referait : elle se refait dès qu'un lieu change de maître ou une maison de
  suzerain, et la même sert tant que rien ne change ;
- ce que la diplomatie lit d'un pays suit le même jour.
"""
import copy
import dataclasses
import pickle

import pytest

from sim import diplomatie as D, tenures as T
from sim.model import ecrire_maitre
from sim.raisons import index_des_maisons, lignee_du_registre, tete_du_pays
from sim.vassalite import est_vassal
from sim.world import World

SAVOIE, FRANCE = "grande-12", "grande-3"
CHAMBERY = 10433


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


def _a_la_main(monde) -> dict:
    """Les mêmes réponses, lieu par lieu et maison par maison, sans rien garder."""
    par_id = index_des_maisons(monde)
    lieux = [(cid, lieu.rang, lieu.maitre) for cid, cellule in monde.cells.items() for lieu in cellule.lieux if lieu.maitre is not None]
    tete = {maitre: tete_du_pays(par_id, maitre) for _cid, _rang, maitre in lieux}
    pays = set(tete.values())
    tenants = {maitre for _cid, _rang, maitre in lieux}
    return {
        "tenus": {m: [(cid, rang) for cid, rang, maitre in lieux if maitre == m] for m in tenants},
        "cellules": {p: list(dict.fromkeys(cid for cid, _rang, m in lieux if tete[m] == p)) for p in pays},
        "bourgs": {p: siens for p in pays if (siens := [cid for cid, rang, m in lieux if tete[m] == p and rang == 0])},
        "presents": {cid: tuple(dict.fromkeys(tete[l.maitre] for l in cellule.lieux if l.maitre is not None))
                     for cid, cellule in monde.cells.items()},
        "maitres": {cid: tete[m] for cid, rang, m in lieux if rang == 0},
        "fiefs": {p: tuple(sorted((cid, rang) for cid, rang, m in lieux if tete[m] == p != m and (rang == 0) == bourg) for bourg in (True, False))
                  for p in {tete[m] for m in tenants if tete[m] != m}},
        "pays": tuple(m.id for m in monde.maisons if m.id in pays and m.sorte != T.PLAUSIBLE and tete_du_pays(par_id, m.id) == m.id),
        "vassaux": {s: tuple(m.id for m in monde.maisons if est_vassal(m) and m.suzerain == s and m.id in tenants)
                    for s in {m.suzerain for m in monde.maisons if est_vassal(m) and m.id in tenants}}}


def _gardees(monde) -> dict:
    lues = T.terres(monde)
    assert lues.tenus is T.lieux_tenus(monde) and lues.registre is T.registre(monde)
    return {"fiefs": {p: tuple(sorted(lieux) for lieux in siens) for p, siens in lues.fiefs.items()},
            **{nom: {p: list(siens) for p, siens in getattr(lues, nom).items()} for nom in ("cellules", "bourgs")},
            **{nom: getattr(lues, nom) for nom in ("tenus", "presents", "maitres", "pays", "vassaux")}}


def _comparer(monde):
    attendu, lues = _a_la_main(monde), _gardees(monde)
    for nom, valeur in attendu.items():
        assert valeur and lues[nom] == valeur, nom


def test_le_registre_se_relit_quand_une_maison_change_de_suzerain(monde):
    avant = T.registre(monde)
    assert T.registre(monde) is avant
    vassal = next(iter(T.terres(monde).vassaux[SAVOIE]))
    assert avant.tetes[vassal] == SAVOIE and avant.lignees[vassal] == (vassal, SAVOIE)
    monde.maisons = [dataclasses.replace(m, suzerain=FRANCE) if m.id == vassal else m for m in monde.maisons]
    apres = T.registre(monde)
    assert apres is not avant and (apres.tetes[vassal], apres.lignees[vassal]) == (FRANCE, (vassal, FRANCE))
    par_id = index_des_maisons(monde)
    assert apres.par_id == par_id and apres.lignees == {m: tuple(lignee_du_registre(par_id, m)) for m in par_id}
    assert apres.tetes == {m: tete_du_pays(par_id, m) for m in par_id}


def test_ce_que_tient_chacun_suit_les_maitres_et_le_registre(monde):
    _comparer(monde)
    gardees = T.terres(monde)
    assert T.terres(monde) is gardees, "rien n'a changé : la même lecture sert"
    # Un lieu change de main : la lecture se refait, et le registre, qui n'a pas changé, non.
    registre, bourg = T.registre(monde), monde.cells[CHAMBERY].lieux[0]
    assert bourg.maitre == SAVOIE and CHAMBERY in gardees.bourgs[SAVOIE]
    ecrire_maitre(bourg, FRANCE)
    _comparer(monde)
    assert T.terres(monde) is not gardees and T.registre(monde) is registre
    assert CHAMBERY not in T.terres(monde).bourgs[SAVOIE] and T.terres(monde).maitres[CHAMBERY] == FRANCE
    # Un lieu perd son maître, puis un vassal passe avec ses terres chez un autre.
    ecrire_maitre(bourg, None)
    _comparer(monde)
    vassal = next(iter(T.terres(monde).vassaux[SAVOIE]))
    monde.maisons = [dataclasses.replace(m, suzerain=FRANCE) if m.id == vassal else m for m in monde.maisons]
    _comparer(monde)
    assert vassal in T.terres(monde).vassaux[FRANCE] and vassal not in T.terres(monde).vassaux[SAVOIE]


def test_une_copie_du_monde_ne_partage_pas_ses_lectures(monde):
    T.terres(monde)
    copie = copy.deepcopy(monde)
    ecrire_maitre(copie.cells[CHAMBERY].lieux[0], FRANCE)
    _comparer(copie)
    _comparer(monde)
    assert T.terres(monde).maitres[CHAMBERY] == SAVOIE and T.terres(copie).maitres[CHAMBERY] == FRANCE


def test_une_copie_du_monde_a_les_memes_octets(monde):
    """Des lectures sans ensemble : l'ordre où elles se parcourent est celui de la carte, dans le monde comme dans sa copie."""
    lues = T.terres(monde)
    assert len(lues.presents) > 1 and any(len(ici) > 1 for ici in lues.presents.values())
    copie = copy.deepcopy(monde)
    assert T.terres(copie) is not lues
    assert pickle.dumps(copie) == pickle.dumps(monde)


def test_la_diplomatie_lit_les_terres_du_jour(monde):
    """Une `Lecture` neuve après chaque changement : ses pays, ses vassaux, ses gens et l'argent de ses terres."""
    def lu():
        lecture = D.Lecture(monde)
        return {"vassaux": lecture.vassaux(SAVOIE), "bourgs": lecture.bourgs(SAVOIE), "gens": lecture.habitants(SAVOIE),
                "propres": lecture.propres(SAVOIE), "argent": lecture.argent(SAVOIE), "hommes": lecture.hommes(SAVOIE)}

    avant, bourg = lu(), monde.cells[CHAMBERY].lieux[0]
    florins = monde.monnaie.bourses[CHAMBERY][0]
    ecrire_maitre(bourg, FRANCE)
    apres = lu()
    assert bourg.population > 0 and florins > 0
    assert avant["gens"] - apres["gens"] == avant["propres"] - apres["propres"] == bourg.population
    assert set(avant["bourgs"]) - set(apres["bourgs"]) == {CHAMBERY} and apres["hommes"] < avant["hommes"]
    for des_bourgs_et_de_tous in zip(avant["argent"], apres["argent"]):
        riche, pauvre = des_bourgs_et_de_tous
        assert riche - pauvre == pytest.approx(florins)
    # Le dernier lieu perdu, le pays ne traite plus.
    for cid, rang in [lieu for m in (SAVOIE, *avant["vassaux"]) for lieu in T.lieux_tenus(monde).get(m, ())]:
        ecrire_maitre(monde.cells[cid].lieux[rang], FRANCE)
    vide = D.Lecture(monde)
    assert SAVOIE not in vide.pays and vide.vassaux(SAVOIE) == () and vide.argent(SAVOIE) == (0.0, 0.0)
    assert vide.habitants(SAVOIE) == vide.hommes(SAVOIE) == 0 and FRANCE in vide.pays
