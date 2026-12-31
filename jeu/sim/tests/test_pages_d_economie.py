"""Le commerce, les dettes et les terres à l'écran (`negoce_servi.py`, `dette_servie.py`, `terres_servies.py`).

Que ces pages se dessinent et que leurs gestes se déposent se prouve avec toutes les autres (`test_pages.py`). Ici, un nombre
annoncé est celui que le monde donne : le péage du mois qui vient, l'emprunt qui arrive, le prix d'une terre et ce qu'il en
coûte de l'accepter.
"""
import copy
from dataclasses import replace
import json
import math

import pytest

import sim.constants as c
from sim import dette as DE, diplomatie as D, engine, foncier as F, guerre as G, marche as MA, monnaie as MO, negoce as N, negoce_servi as NS
from sim import pages as PG
from sim.intentions import recevoir_intention
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_alertes import GENEVE, LYON, SAVOIE, TERRE_DE_GENEVE, _terre_offerte
from sim.tests.test_foncier import _donner, _ecart
from sim.world import World

CHAMBERY = 10433


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


def _page(monde, nom, lus, sujet=None, maison=SAVOIE):
    return json.loads(json.dumps(PG.document_de_la_page(monde, maison, nom, sujet, **lus)))


def _rangees(page, titre) -> dict:
    """Les rangées d'une section ; aucune quand la page ne la montre pas."""
    return {r["cle"]: r for s in page["sections"] if s["titre"] == titre for r in s["rangees"]}


def _nombre(texte) -> float:
    return float(texte.replace("\u202f", "").replace("\xa0", "").replace("−", "-").replace("+", "").replace(",", "."))


def _bulle(rangee) -> dict:
    return {l["libelle"]: l["valeur"] for l in rangee["bulle"]["lignes"]}


def _faire(monde, geste):
    recevoir_intention(monde, json.loads(geste["intention"]))
    engine._appliquer_intentions(monde)


# --- Le commerce ---------------------------------------------------------------------------------------

def test_le_peage_annonce_est_celui_que_le_mois_apporte(monde, lus):
    """Pour chaque niveau : ce que la page en dit avant de le choisir, puis ce que les marchands laissent au prochain départ."""
    prevus = {}
    for cle, r in _rangees(_page(monde, "commerce", lus), "Péage").items():
        prevus[cle] = (_nombre(r["cases"][-1]["texte"]), int(_bulle(r)["Routes chez vous"]), r["agir"])
    assert len(prevus) == len(N.charger_regles().niveaux) and len({florins for florins, _routes, _geste in prevus.values()}) > 3
    for cle, (florins, routes, agir) in prevus.items():
        essai = copy.deepcopy(monde)
        if agir is not None and not agir["refus"]:
            _faire(essai, agir)
        # Rien d'autre ne change que ce péage : on ne joue que les départs des marchands, un mois durant.
        for _ in range(c.FENETRE_FLUX_TICKS):
            N.avancer(essai)
            essai.ticks_ecoules += 1
        ici = NS.routes_du_pays(essai, SAVOIE)
        assert (round(N.recettes_du_mois(essai, SAVOIE)), len(ici)) == (florins, routes), cle


def test_les_routes_du_pays_et_celles_qui_l_evitent(monde, lus):
    page = _page(monde, "commerce", lus)
    chez_moi = _rangees(page, "Les routes chez vous")
    attendues = {f"route:{id_}" for id_, p in monde.negoce.passages.items() if SAVOIE in p.pays}
    assert set(chez_moi) == attendues and len(attendues) > 5
    laisses = [_nombre(r["cases"][-1]["texte"]) for r in chez_moi.values()]
    assert laisses == sorted(laisses, reverse=True) and sum(laisses) == pytest.approx(N.recettes_du_mois(monde, SAVOIE), abs=len(laisses))
    assert not _rangees(page, "Celles qui vous évitent")
    # Une route qui quitte le pays dit son trajet, et son infobulle par où elle passe désormais.
    partie = sorted(attendues)[0].removeprefix("route:")
    passage = monde.negoce.passages[partie]
    passage.pays, passage.avant, passage.change_le = (GENEVE,), (SAVOIE,), 0
    (evitee,) = _rangees(_page(monde, "commerce", lus), "Celles qui vous évitent").values()
    assert evitee["cle"] == f"partie:{partie}" and " – " in evitee["cases"][0]["texte"]
    assert (_bulle(evitee)["Traverse"], _bulle(evitee)["Vous évite depuis"]) == ("Comté de Genève", "1er janvier 1400")


def test_une_place_de_marchands_garde_son_nom(monde, lus):
    """Venise n'est pas un lieu de la carte : ses routes la nomment pourtant, et non le bourg de sa province."""
    noms = {place.nom for place in N.charger_regles().places.values()}
    lignes = [ligne["libelle"] for r in _rangees(_page(monde, "commerce", lus, maison="grande-10"), "Les routes chez vous").values() for ligne in r["bulle"]["lignes"]]
    trajets = [ligne.split(" – ") for ligne in lignes if " – " in ligne]
    assert trajets and {nom for trajet in trajets for nom in trajet} <= noms and "Venise" in {nom for trajet in trajets for nom in trajet}


def test_un_ordre_au_grenier_annonce_ce_qu_il_vend(monde, lus):
    monde.greniers[SAVOIE][c.MARCHANDISE_NOURRITURE] = 6 * MA.pain_du_mois_kg(monde, SAVOIE)
    ordres = _rangees(_page(monde, "commerce", lus), "Grenier au marché")
    vendre = ordres["vendre"]
    florins = _nombre(vendre["cases"][-1]["texte"])
    fiche, regles = next(m for m in monde.maisons if m.id == SAVOIE), MA.charger_regles()
    kg, attendus = MA.vente_du_mois(monde, fiche, regles.ordres["vendre"], regles)
    assert florins == round(attendus) > 0 and kg > 0
    _faire(monde, vendre["agir"])
    apres = _rangees(_page(monde, "commerce", lus), "Grenier au marché")
    assert [cle for cle, r in apres.items() if r["choisie"]] == ["vendre"] and [cle for cle, r in ordres.items() if r["choisie"]] == ["garder"]


# --- Les dettes ------------------------------------------------------------------------------------------

def test_un_emprunt_se_prend_au_prix_affiche_et_se_rend_d_un_clic(monde, lus):
    page = _page(monde, "dettes", lus)
    assert not _rangees(page, "Vos dettes")
    banquiers = _rangees(page, "Qui vous prêterait")
    offres = dict(DE.offres(monde, D.Lecture(monde), SAVOIE))
    assert banquiers and {int(cle.removeprefix("banquier:")) for cle in banquiers} <= set(offres)
    for cle, r in banquiers.items():
        sommes = [_nombre(g["libelle"]) for g in r["gestes"]]
        # De la moitié au tout, en chiffres ronds, jamais plus que ce que la place prête.
        assert sommes == sorted(sommes) and 0 < sommes[-1] <= offres[int(cle.removeprefix("banquier:"))]
    r = banquiers[f"banquier:{LYON}"] if f"banquier:{LYON}" in banquiers else next(iter(banquiers.values()))
    geste = r["gestes"][-1]
    annonce = {l["libelle"]: l["valeur"] for l in geste["bulle"]["lignes"]}
    _faire(monde, geste)
    (pret,) = DE.prets_de(monde, SAVOIE)
    assert pret.principal == _nombre(geste["libelle"]) and round(DE.interet_du_mois(pret)) == -_nombre(annonce["Par mois"])
    (lu,) = _rangees(_page(monde, "dettes", lus), "Vos dettes").values()
    assert _nombre(lu["cases"][-1]["texte"]) == pret.principal
    _donner(monde, SAVOIE, 200_000)
    (lu,) = _rangees(_page(monde, "dettes", lus), "Vos dettes").values()
    assert lu["gestes"][0]["refus"] is None
    _faire(monde, lu["gestes"][0])
    assert not DE.prets_de(monde, SAVOIE) and MO.tresor_de(monde, SAVOIE) == pytest.approx(200_000 - pret.principal)


def test_la_refonte_annonce_ce_qu_elle_rapporte(monde, lus):
    refonte = _rangees(_page(monde, "dettes", lus), "Monnaie")["refonte"]
    gain, avant = _nombre(refonte["cases"][0]["texte"]), dict(monde.monnaie.en_route)
    _faire(monde, refonte["gestes"][0])
    venues = math.fsum(p for tick, coffres in monde.monnaie.en_route.items() for (maison, ligne), p in coffres.items()
                       if maison == SAVOIE and ligne == MO.REFONTE) if monde.monnaie.en_route != avant else MO.tresor_de(monde, SAVOIE)
    assert gain > 0 and venues == pytest.approx(gain, abs=1)
    apres = _rangees(_page(monde, "dettes", lus), "Monnaie")
    assert "affaiblie" in apres and apres["refonte"]["gestes"][0]["refus"]


# --- Les terres --------------------------------------------------------------------------------------------

def test_une_terre_a_acheter_dit_le_prix_que_le_depot_retient(monde, lus):
    _donner(monde, SAVOIE, 500_000)
    terres = _rangees(_page(monde, "pays", lus, GENEVE), "Terres à acheter")
    (r,) = [r for cle, r in terres.items() if cle == f"terre:{TERRE_DE_GENEVE}:{GENEVE}"]
    acheter = r["gestes"][0]
    assert r["cases"][-1]["ton"] == "titre" and acheter["refus"] is None and acheter["engage"]
    _faire(monde, acheter)
    demande = monde.demandes[-1]
    assert demande.terre == {"cell_id": TERRE_DE_GENEVE, "florins": _nombre(r["cases"][-1]["texte"]), "rachat": False}
    # La demande partie se lit chez soi, et ne se redépose pas.
    (envoyee,) = _rangees(_page(monde, "affaires", lus), "Vos demandes").values()
    assert envoyee["nom"] == "Comté de Genève"
    (r,) = [r for cle, r in _rangees(_page(monde, "pays", lus, GENEVE), "Terres à acheter").items() if cle.endswith(GENEVE)]
    assert "attend déjà" in r["gestes"][0]["refus"]


def test_une_terre_vendue_dit_la_dispute_qu_elle_ouvre(monde, lus):
    page = _page(monde, "pays", lus, GENEVE)
    (a_vendre,), (a_acheter,) = (_rangees(page, titre).values() for titre in ("Terres à lui vendre", "Terres à acheter"))
    # Chambéry garde son bourg : le comte de Genève s'installerait à côté. Lui n'a plus rien une fois sa terre vendue.
    assert [ligne["valeur"] for g in a_vendre["gestes"] for ligne in g["bulle"]["lignes"] if ligne["libelle"] == "Terre disputée avec"] == ["Comté de Genève"] * 2
    assert "Terre disputée avec" not in _bulle(a_acheter)


def _offrir(monde, tresor):
    """Au printemps 1401, le comte de Genève offre sa terre depuis deux jours, et le trésor de la Savoie tient tant."""
    monde.ticks_ecoules = 400
    _terre_offerte(monde)
    monde.demandes = [replace(monde.demandes[-1], tick=398)]
    _donner(monde, SAVOIE, tresor)


def _decision(monde, lus):
    (lue,) = [d for d in json.loads(json.dumps(PG.document_des_decisions(monde, SAVOIE, **lus)))["decisions"] if d["cle"].startswith("demande:")]
    return lue


def test_accepter_une_terre_coute_ce_que_la_decision_annonce(monde, lus):
    _offrir(monde, 60_000)
    lue = _decision(monde, lus)
    lignes = {r["cle"]: r for r in lue["rangees"]}
    prix = _nombre(lignes["prix"]["cases"][-1]["texte"])
    assert prix == monde.demandes[-1].terre["florins"] and lue["dit"].startswith(F.charger_regles().sans_heritier[GENEVE].motif)
    assert lue["jours"] == F.charger_regles().marche["jours_pour_repondre"] - 2
    accepter, decliner = lue["choix"]
    assert _nombre(accepter["cases"][0]["texte"]) == -prix and accepter["geste"]["refus"] is None and accepter["geste"]["engage"]
    decline = copy.deepcopy(monde)
    _faire(decline, decliner["geste"])
    assert MO.tresor_de(decline, SAVOIE) == 60_000 and not decline.foncier.ventes
    _faire(monde, accepter["geste"])
    assert MO.tresor_de(monde, SAVOIE) == 60_000 - prix and GENEVE not in {l.maitre for l in monde.cells[TERRE_DE_GENEVE].lieux}
    assert abs(_ecart(monde)) < 1e-3
    assert not [d for d in PG.document_des_decisions(monde, SAVOIE, **lus)["decisions"] if d["cle"].startswith("demande:")]


def test_sans_les_pieces_la_decision_mene_aux_banquiers(monde, lus):
    _offrir(monde, 9_000)
    lue = _decision(monde, lus)
    accepter, emprunter, _decliner = lue["choix"]
    assert "15 000" in "".join(l["valeur"] for l in emprunter["geste"]["bulle"]["lignes"]).replace("\u202f", " ").replace("\xa0", " ")
    assert "le trésor ne suffit pas" in accepter["geste"]["refus"] and emprunter["geste"]["vers"] == {"ou": "page", "quoi": "dettes", "sujet": None}
    assert _nombre({r["cle"]: r for r in lue["rangees"]}["credit"]["cases"][-1]["texte"]) == math.floor(D.Lecture(monde).credit(SAVOIE).reste)


def test_un_seigneur_ne_lit_ni_peage_ni_marche_des_terres(monde, lus):
    """Le péage, les foires et les terres sont au prince : un vassal ne lit que ce qui passe et son grenier."""
    vassal = "plausible-10434-0"
    assert N.refus_de_prince(D.Lecture(monde), vassal)
    titres = [s["titre"] for s in _page(monde, "commerce", lus, maison=vassal)["sections"]]
    assert "Péage" not in titres and "Foires" not in titres and "Grenier au marché" in titres
    autre = next(p for p in D.Lecture(monde).pays if p != D.Lecture(monde).tete(vassal))
    assert not [s for s in _page(monde, "pays", lus, autre, maison=vassal)["sections"] if (s["titre"] or "").startswith("Terres")]
