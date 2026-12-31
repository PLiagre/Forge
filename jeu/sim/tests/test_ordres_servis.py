"""Les pages des ordres et des lois (`sim/ordres_servis.py`), l'alerte d'un ordre mécontent et la mission des lois.

- Un ordre : ce qu'il pense raison par raison, l'état jugé au milieu du mois et ce qu'il change.
- Un privilège, une loi : tout ce qu'ils changent se lit, un clic les donne, et leur refus est celui du dépôt.
- Une loi fermée, donnée, trop chère ou refusée par un ordre se distingue de celle qu'on peut donner.
"""
import copy
import json

import pytest

from sim import (alertes as A, diplomatie as D, gestes_d_etat as GE, jauges as J, lois as L, missions as MI, modificateurs as M, ordres as O,
                 ordres_servis as OS, pages as PG, sauvegarde, vassalite as V)
from sim.guerre import ecrire_nombre
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_guerre import _illisible
from sim.tests.test_lois import _avant, _donnees
from sim.tests.test_ordres import _amener, _privilege, _tenu
from sim.tests.test_pages import _controler, _gestes, _section
from sim.tests.test_vassalite import AN, FRANCE, GENEVE, JOUR, SAVOIE, _deposer, _jauge, _refus
from sim.world import World

REGLES, LOIS = O.charger_regles(), L.charger_regles().lois
FLORENCE = "institution-15"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


@pytest.fixture
def monde(depart):
    """La Savoie dont chaque réserve paie toutes les lois."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    for reserve in J.charger_regles().points:
        _jauge(monde, reserve, 900.0)
    return monde


def _page(monde, nom, lus, maison=SAVOIE) -> dict:
    return json.loads(json.dumps(PG.document_de_la_page(monde, maison, nom, **lus)))


def _rangee(page, cle) -> dict:
    return next(r for s in page["sections"] for r in s["rangees"] if r["cle"] == cle)


def _lignes(rangee) -> dict:
    return {l["libelle"]: l["valeur"] for l in rangee["bulle"]["lignes"]}


def _juger(monde) -> None:
    O.juger(D.Lecture(monde))


# --- Les ordres -----------------------------------------------------------------------------------

def test_chaque_ordre_du_pays_a_sa_section_et_ce_qu_il_pese(monde, lus):
    for maison in (SAVOIE, FRANCE, FLORENCE, GENEVE):
        poids, page = D.Lecture(monde).poids_des_ordres(maison), _page(monde, OS.ORDRES, lus, maison)
        assert [s["titre"] for s in page["sections"]] == [REGLES.ordres[o].nom for o in poids]
        assert [s["droite"] for s in page["sections"]] == [f"{ecrire_nombre(p * 100, 0)} % {REGLES.ordres[o].pese}" for o, p in poids.items()]
        for section, ordre in zip(page["sections"], poids):
            siens = [p for p in REGLES.privileges.values() if p.ordre == ordre]
            assert [r["cle"] for r in section["rangees"]] == [f"loyaute:{ordre}", *(f"privilege:{p.identifiant}" for p in siens)] and siens
    assert len(_page(monde, OS.ORDRES, lus, GENEVE)["sections"]) < 3 == len(_page(monde, OS.ORDRES, lus)["sections"]), "un pays sans vassal n'a pas de noblesse"


@pytest.mark.parametrize("ordre", O.ORDRES)
def test_ce_qu_un_ordre_pense_se_lit_raison_par_raison(monde, lus, ordre):
    _amener(monde, ordre, -30.0)
    lecture, rangee = D.Lecture(monde), _rangee(_page(monde, OS.ORDRES, lus), f"loyaute:{ordre}")
    lignes = _lignes(rangee)
    raisons = [r for r in lecture.raisons_de_l_ordre(SAVOIE, ordre) if round(r["points"])]
    assert raisons and all(lignes[r["nom"]] == PG.dire_signe(r["points"]) for r in raisons)
    assert lignes["En tout"] == "−30" == rangee["cases"][-1]["texte"] and rangee["ton"] == "mauvais"
    assert rangee["bulle"]["phrase"] == REGLES.ordres[ordre].dit
    # Les trois états, ce que chacun change, et ce que peut empêcher celui qui pèse assez.
    assert [l for l in lignes if ", dès " in l] == [
        f"{'Fidèle' if ordre != O.VILLES else 'Fidèles'}, dès +25", f"{ {O.NOBLESSE: 'Mécontente', O.VILLES: 'Mécontentes', O.CLERGE: 'Mécontent'}[ordre]}, dès −25",
        "En colère, dès −50"]
    assert ("Refuse les lois qui lui déplaisent" in lignes) is (lecture.poids_des_ordres(SAVOIE)[ordre] >= REGLES.seuils["poids_pour_s_opposer"])
    assert rangee["vers"] == ({"ou": "page", "quoi": "vassaux", "sujet": None} if ordre == O.NOBLESSE else None)


def test_le_mot_suit_la_loyaute_du_jour_et_ses_effets_le_jugement_du_mois(monde, lus):
    _amener(monde, O.VILLES, -30.0)
    rangee = _rangee(_page(monde, OS.ORDRES, lus), "loyaute:villes")
    assert (rangee["nom"], len(rangee["cases"])) == ("Mécontentes", 1), "pas encore jugées : elles ne changent rien"
    _juger(monde)
    rangee = _rangee(_page(monde, OS.ORDRES, lus), "loyaute:villes")
    assert [c["texte"] for c in rangee["cases"]] == ["−15 %", "−10 %", "−30"], "l'impôt, les ventes, la loyauté"
    _amener(monde, O.VILLES, 30.0)
    rangee = _rangee(_page(monde, OS.ORDRES, lus), "loyaute:villes")
    assert (rangee["nom"], rangee["ton"], [c["texte"] for c in rangee["cases"]]) == ("Fidèles", "bon", ["−15 %", "−10 %", "+30"])
    _amener(monde, O.VILLES, 0.0)
    assert _rangee(_page(monde, OS.ORDRES, lus), "loyaute:villes")["nom"] == "Tranquilles"


def _valeurs_dites(effets, facteurs) -> list:
    """Les nombres que doivent dire les cases d'un choix : ses taux, ses jauges par mois, ses parts et ses prix."""
    lus = [f"{PG.dire_signe(v * 100)} %" for taux in effets.modificateurs.values() for v in taux.values()]
    return lus + [PG.dire_signe(v, OS.decimales(v)) for v in effets.jauges.values()] + [f"{PG.dire_signe((v - 1) * 100)} %" for v in facteurs.values()]


@pytest.mark.parametrize("privilege", sorted(REGLES.privileges))
def test_un_privilege_dit_tout_ce_qu_il_change_puis_s_accorde_et_se_reprend_d_un_clic(monde, lus, privilege):
    lu, cle = REGLES.privileges[privilege], f"privilege:{privilege}"
    rangee = _rangee(_page(monde, OS.ORDRES, lus), cle)
    assert sorted(c["texte"] for c in rangee["cases"][:-1]) == sorted(_valeurs_dites(lu.effets, lu.facteurs))
    assert rangee["cases"][-1]["texte"] == PG.dire_signe(lu.loyaute[lu.ordre]) and all(c["icone"] for c in rangee["cases"])
    lignes = _lignes(rangee)
    assert {REGLES.ordres[o].nom: PG.dire_signe(p) for o, p in lu.loyaute.items()}.items() <= lignes.items()
    assert len(lignes) == len(rangee["cases"]) - 1 + len(lu.loyaute) + 1 and lignes["Ne se reprend pas avant"] == "5 ans"
    assert not rangee["choisie"] and rangee["agir"]["engage"] and rangee["agir"]["refus"] is None
    _deposer(monde, json.loads(rangee["agir"]["intention"]))
    assert set(O.privileges_de(monde, SAVOIE)) == {privilege}
    tenue = _rangee(_page(monde, OS.ORDRES, lus), cle)
    assert tenue["choisie"] and tenue["agir"]["refus"] == _refus(monde, _privilege(privilege, False)) is not None
    assert _lignes(tenue)["Accordé le"] == "2 mars 1400" and _lignes(tenue)["Le reprendre"] == "−25 pendant 10 ans"
    monde.ticks_ecoules += 6 * AN
    tenue = _rangee(_page(monde, OS.ORDRES, lus), cle)
    assert tenue["agir"]["refus"] is None and tenue["agir"]["nom"].startswith("Reprendre")
    _deposer(monde, json.loads(tenue["agir"]["intention"]))
    assert O.privileges_de(monde, SAVOIE) == {} and not _rangee(_page(monde, OS.ORDRES, lus), cle)["choisie"]


# --- Les lois --------------------------------------------------------------------------------------

@pytest.mark.parametrize("loi", sorted(LOIS))
def test_une_loi_dit_tout_ce_qu_elle_change_et_ce_qu_elle_coute_puis_se_donne_d_un_clic(monde, lus, loi):
    lue = LOIS[loi]
    _donnees(monde, *_avant(loi, L.charger_regles()))
    rangee = _rangee(_page(monde, OS.LOIS, lus), loi)
    dites = _valeurs_dites(lue.effets, lue.facteurs) + [PG.dire_signe(v, OS.decimales(v)) for v in lue.points.values()]
    dites += [PG.dire_signe(lue.metier)] if lue.metier else []
    assert sorted(c["texte"] for c in rangee["cases"][:-1]) == sorted(dites) and dites and all(c["icone"] for c in rangee["cases"][:-1])
    assert (rangee["cases"][-1]["texte"], rangee["cases"][-1]["icone"]) == (ecrire_nombre(lue.cout, 0), None)
    lignes = _lignes(rangee)
    assert {REGLES.ordres[o].nom: PG.dire_signe(p) for o, p in lue.loyaute.items()}.items() <= lignes.items()
    assert lignes.get("Exclut") == (None if lue.contre is None else LOIS[lue.contre].nom) and ("On s'y fait en" in lignes) is bool(lue.loyaute)
    assert (rangee["ton"], rangee["choisie"], rangee["agir"]["refus"], rangee["agir"]["engage"]) == ("normal", False, None, True)
    _deposer(monde, json.loads(rangee["agir"]["intention"]))
    donnee = _rangee(_page(monde, OS.LOIS, lus), loi)
    assert donnee["choisie"] and donnee["agir"] is None and donnee["cases"][-1] == {"icone": OS.I_DONNEE, "texte": None, "ton": "bon"}
    assert _lignes(donnee)["Donnée le"] == "2 mars 1400" and "Coûte" not in _lignes(donnee)
    if lue.contre is not None:
        fermee = _rangee(_page(monde, OS.LOIS, lus), lue.contre)
        assert fermee["ton"] == "sourd" and fermee["agir"]["refus"].startswith("vous avez choisi l'autre voie")


def test_chaque_domaine_dit_les_points_qui_le_paient(monde, lus):
    page = _page(monde, OS.LOIS, lus)
    assert [(s["titre"], s["droite"]) for s in page["sections"]] == [
        ("Administration", "900 points de Plume · prix"), ("Cour et justice", "900 points de Sceau · prix"), ("Armes", "900 points d'Épée · prix")]
    assert sorted(r["cle"] for s in page["sections"] for r in s["rangees"]) == sorted(LOIS)
    for reserve, points in (("plume", 79.9), ("sceau", 1.5), ("epee", 0.4)):
        _jauge(monde, reserve, points)
    page = _page(monde, OS.LOIS, lus)
    assert [s["droite"] for s in page["sections"]] == ["79 points de Plume · prix", "1 point de Sceau · prix", "0 point d'Épée · prix"]
    comptes = _rangee(page, "comptes")
    assert comptes["cases"][-1]["ton"] == "sourd" and comptes["agir"]["refus"].startswith("pas assez de points de Plume")
    assert _rangee(page, "montres")["agir"]["refus"].startswith("pas assez de points d'Épée")


def test_une_loi_fermee_ou_refusee_par_un_ordre_dit_pourquoi(monde, lus):
    page = _page(monde, OS.LOIS, lus)
    feux = _rangee(page, "feux")
    assert feux["ton"] == "sourd" and feux["agir"]["refus"] == "il faut d'abord : Poids et mesures"
    _amener(monde, O.NOBLESSE, -30.0)
    comptes = _rangee(_page(monde, OS.LOIS, lus), "comptes")
    assert (comptes["ton"], comptes["agir"]["refus"]) == ("normal", REGLES.ordres[O.NOBLESSE].oppose)


def test_l_assemblee_rend_les_lois_plus_cheres_et_une_seule_part_par_jour(monde, lus):
    _tenu(monde, "assemblee")
    rangee = _rangee(_page(monde, OS.LOIS, lus), "comptes")
    assert rangee["cases"][-1]["texte"] == ecrire_nombre(LOIS["comptes"].cout * 1.25, 0)
    GE.deposer(monde, json.loads(rangee["agir"]["intention"]))
    refus = {r["cle"]: r["agir"]["refus"] for s in _page(monde, OS.LOIS, lus)["sections"] for r in s["rangees"]}
    assert set(refus.values()) == {"votre parole est déjà partie"} and len(refus) == len(LOIS)


# --- L'alerte et la mission ---------------------------------------------------------------------------

def _alertes(monde, lus) -> dict:
    return {a["sorte"]: a for a in A.document_des_alertes(monde, SAVOIE, lus["noms"], lus["pays"])["alertes"]}


def test_un_ordre_mecontent_s_annonce_et_mene_a_sa_page(monde, lus):
    _juger(monde)
    assert A.ORDRE not in _alertes(monde, lus)
    _amener(monde, O.VILLES, -30.0)
    _amener(monde, O.CLERGE, -60.0)
    assert A.ORDRE not in _alertes(monde, lus), "rien ne change avant le jugement du mois"
    _juger(monde)
    monde.ticks_ecoules += 12
    alerte = _alertes(monde, lus)[A.ORDRE]
    assert [c["dit"] for c in alerte["cas"]] == ["Clergé en colère, depuis 12 jours", "Villes mécontentes, depuis 12 jours"] and alerte["nombre"] == 2
    assert {json.dumps(c["vers"]) for c in alerte["cas"]} == {json.dumps({"ou": "page", "quoi": OS.ORDRES, "sujet": None})}
    monde.ticks_ecoules += 18
    for ordre in (O.VILLES, O.CLERGE):
        _amener(monde, ordre, 0.0)
    _juger(monde)
    assert A.ORDRE not in _alertes(monde, lus)


def test_une_mission_compte_les_lois_donnees(monde):
    but = MI.But("lois", au_moins=2)
    assert MI.mesurer(D.Lecture(monde), SAVOIE, but) == (0, 2)
    _donnees(monde, "comptes", "juges")
    _donnees(monde, "montres", maison=FRANCE)
    assert MI.mesurer(D.Lecture(monde), SAVOIE, but) == (2, 2)


# --- Ce que toute page tient -------------------------------------------------------------------------------

@pytest.mark.parametrize("maison", [SAVOIE, FRANCE, FLORENCE, GENEVE])
def test_les_deux_pages_se_dessinent_et_se_lisent(monde, lus, maison):
    """Au calme, puis quand chaque ordre est en colère, un privilège tenu et des lois données."""
    for changer in (lambda: None, lambda: [_amener(monde, o, -60.0, maison) for o in D.Lecture(monde).poids_des_ordres(maison)],
                    lambda: (_juger(monde), _tenu(monde, "juge_des_clercs", maison=maison), _donnees(monde, "comptes", "juges", "statuts", maison=maison))):
        changer()
        for nom in (OS.ORDRES, OS.LOIS):
            page = _page(monde, nom, lus, maison)
            for s in page["sections"]:
                mots = _controler(monde, s["rangees"], _gestes(s["rangees"]), ())
                assert not [m for m in mots if not m.strip() or "_" in m or m != m.strip()]
            refus = {r["agir"]["refus"] for s in page["sections"] for r in s["rangees"] if r["agir"] and r["agir"]["refus"]}
            assert not [r for r in refus if _illisible(r)]


def test_lire_les_pages_ne_change_pas_le_monde(monde, lus):
    avant = json.dumps(monde.to_dict(), sort_keys=True, default=str)
    for nom in (OS.ORDRES, OS.LOIS):
        assert _page(monde, nom, lus) == _page(monde, nom, lus)
    assert json.dumps(monde.to_dict(), sort_keys=True, default=str) == avant


def test_un_monde_bati_a_la_main_dit_qu_il_n_a_ni_ordres_ni_lois(monde, lus):
    del monde.ordres, monde.lois
    assert [_page(monde, nom, lus)["sections"][0]["vide"] for nom in (OS.ORDRES, OS.LOIS)] == ["Ce monde n'a pas d'ordres.", "Ce monde n'a pas de lois."]
