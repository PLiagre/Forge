"""Le registre d'un pays (`sim/registre.py`, `GET /registre`).

- Une ligne par terre où le pays tient un lieu ; ses comptes sont ceux de ses seuls lieux.
- Les vassaux directs se partagent tous les lieux des vassaux, chacun une fois.
- Un chantier ouvert y est tant qu'il dure, avec la part faite et ce qui l'arrête ; les alertes en disent autant.
- Lire ne change pas le monde.
"""
import copy
from dataclasses import replace
import json
import math
from pathlib import Path
import re

import pytest

import sim.constants as c
from sim import alertes as A, batiments as B, cite as C, registre as R
from sim.model import ecrire_stock_marchandise, lire_stock_marchandise
from sim.jouables import maisons_jouables
from sim.noms import noms_depuis_monde
from sim.pays import pays
from sim.pays_servis import noms_des_pays_tenus
from sim.siege import Degat
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE
SAVOIE, FRANCE, CHAMBERY = "grande-12", "grande-3", 10433
FIGEE = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/registre-savoie.json"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def noms(depart):
    return noms_depuis_monde(depart)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


def _mur_en_chantier(monde, arret=None):
    C.ouvrir(monde, SAVOIE, CHAMBERY, C.FORTERESSE, None, None)
    cite = monde.cites[CHAMBERY]
    chantier = replace(cite.chantiers[-1], fourni=cite.chantiers[-1].journees // 4, arret=arret)
    monde.cites = {**monde.cites, CHAMBERY: replace(cite, chantiers=(*cite.chantiers[:-1], chantier))}
    return chantier


@pytest.mark.parametrize("maison", [SAVOIE, FRANCE])
def test_les_terres_et_les_vassaux_se_partagent_le_pays(monde, noms, maison):
    lu, tout = R.document_du_registre(monde, maison, noms), pays(monde, maison)
    assert lu["terres"] and lu["vassaux"]
    assert sum(t["lieux"] for t in lu["terres"]) == tout["totaux"]["lieux"]
    assert sum(t["habitants"] for t in lu["terres"]) == tout["totaux"]["habitants"]
    assert [v["maison"] for v in lu["vassaux"]] == sorted(tout["vassaux"])
    assert sum(v["lieux"] for v in lu["vassaux"]) == len(tout["lieux_des_vassaux"])
    assert sum(v["habitants"] for v in lu["vassaux"]) == tout["totaux"]["habitants"] - tout["totaux"]["habitants_propres"]


def test_une_terre_dit_sa_reserve_et_sa_faim(monde, noms):
    lieux = [l for l in monde.cells[CHAMBERY].lieux if l.maitre == SAVOIE]
    for lieu in lieux:
        ecrire_stock_marchandise(lieu, NOURRITURE, lieu.population * c.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK * 40)
        lieu.dette_alimentaire_kg = 0.0
    monde.cells[CHAMBERY].lieux[0].duree_faim_ticks = 9

    def chambery():
        return next(t for t in R.document_du_registre(monde, SAVOIE, noms)["terres"] if t["cell_id"] == CHAMBERY)

    lue, siens = chambery(), [l for (cid, _r), l in R.Releve(monde, SAVOIE, noms, {}).lieux.items() if cid == CHAMBERY]
    assert (lue["nom"], lue["tenue"], lue["faim_jours"], lue["seigneur"]) == ("Chambéry", "vous", 9, "Savoie")
    assert lue["reserve_kg"] == pytest.approx(math.fsum(lire_stock_marchandise(l, NOURRITURE) for l in siens))
    besoin = sum(l.population for l in siens) * c.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    assert lue["reserve_jours"] == pytest.approx((lue["reserve_kg"] - sum(l.dette_alimentaire_kg for l in siens)) / besoin)
    for lieu in siens:
        lieu.dette_alimentaire_kg = 1e9
    assert chambery()["reserve_jours"] == 0
    for lieu in siens:
        lieu.population = 0
    assert chambery()["reserve_jours"] is None


def test_un_chantier_se_lit_tant_qu_il_dure_et_l_alerte_dit_la_meme_chose(monde, noms):
    assert R.document_du_registre(monde, SAVOIE, noms)["chantiers"] == []
    mur = _mur_en_chantier(monde)
    (lu,) = R.document_du_registre(monde, SAVOIE, noms)["chantiers"]
    assert (lu["cell_id"], lu["lieu"], lu["lot"], lu["arret"]) == (CHAMBERY, "Chambéry", None, None)
    assert (lu["ouvrage"], lu["nom"]) == (C.FORTERESSE, "Château des comtes : l'enceinte")
    assert lu["part"] == mur.fourni / mur.journees and lu["jours"] == math.ceil((mur.journees - mur.fourni) / C._bras_de(C.FORTERESSE))
    monde.cites = {**monde.cites, CHAMBERY: replace(monde.cites[CHAMBERY], chantiers=())}
    _mur_en_chantier(monde, "sans_bras")
    monde.greniers[SAVOIE][NOURRITURE] = 1e7
    grange = B.poser(monde, SAVOIE, CHAMBERY, "grange")
    mur, lue = R.document_du_registre(monde, SAVOIE, noms)["chantiers"]
    assert mur["arret"] == "sans bras" and (lue["ouvrage"], lue["nom"], lue["arret"], lue["part"]) == ("grange", "Grange", None, 0)
    assert lue["jours"] == math.ceil(grange.travail_requis / B.charger_types()["grange"].bras_par_jour)
    monde.greniers[SAVOIE][NOURRITURE] = 0.0
    arretes = {x["nom"]: x["arret"] for x in R.document_du_registre(monde, SAVOIE, noms)["chantiers"]}
    (alerte,) = [a for a in A.document_des_alertes(monde, SAVOIE, noms)["alertes"] if a["sorte"] == "chantier"]
    assert arretes["Grange"] == "sans grain" and {cas["mesure"] for cas in alerte["cas"]} == set(arretes.values())
    assert R.document_du_registre(monde, FRANCE, noms)["chantiers"] == []


def test_des_murs_qu_on_repare_ne_se_disent_pas_des_murs_neufs(monde, noms):
    monde.degats = {CHAMBERY: (Degat("pan", 48.0, -187.0, 0.0, 0),)}
    chantier = C.ouvrir(monde, SAVOIE, CHAMBERY, C.REPARATION, None, None)
    (lu,) = R.document_du_registre(monde, SAVOIE, noms)["chantiers"]
    assert (lu["ouvrage"], lu["nom"], lu["lot"], lu["part"]) == (C.REPARATION, "Réparation des murs", None, 0)
    assert lu["jours"] == math.ceil(chantier.journees / C._bras_de(C.REPARATION)) > 0


def test_un_pays_garde_le_nom_sous_lequel_on_l_a_choisi(depart, noms):
    """L'accueil propose « Émirat du Zab » et « Bohême » : le registre ne les appelle ni « Banou Mozni », la maison qui y
    règne, ni « Saint-Empire », l'autre pays du roi de Bohême."""
    tenus = noms_des_pays_tenus(depart)
    choix = {f["id"]: f["pays"]["nom"] for f in maisons_jouables(depart, noms=noms) if f["id"] in tenus}
    assert {"Émirat du Zab", "Bohême", "Savoie"} <= set(choix.values()) and len(choix) > 50
    assert {maison: tenus[maison] for maison in choix} == choix
    for maison in (SAVOIE, "grande-9", *(m for m in choix if m.startswith("seigneurie-"))):
        assert R.document_du_registre(depart, maison, noms, tenus)["nom"] == choix[maison]


def test_la_lecture_ne_change_rien_et_le_service_la_sert(monde, noms):
    _mur_en_chantier(monde)
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    lu = R.document_du_registre(monde, SAVOIE, noms)
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant
    textes = [x[cle] for liste in ("terres", "vassaux", "chantiers") for x in lu[liste] for cle in ("nom", "seigneur", "lieu") if x.get(cle)]
    assert textes and not any(re.search(r"\d+-\d+|plausible|grande-", t) for t in textes)
    with _service_local() as (serveur, port):
        statut, lue, _ = requete_service(port, f"/registre?maison={SAVOIE}")
        assert statut == 200 and lue == json.loads(json.dumps(R.document_du_registre(serveur.world, SAVOIE, serveur._noms)))
        for chemin, attendu in (("/registre", 400), ("/registre?maison=", 400), ("/registre?maison=x", 404)):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and "maison" in refus["erreur"]


def reponse_figee():
    """La Savoie au départ, un mur qui monte, une grange arrêtée faute de grain, et une terre qui a faim."""
    monde = World.charger(rng_seed=0)
    noms = noms_depuis_monde(monde)
    _mur_en_chantier(monde)
    monde.greniers[SAVOIE][NOURRITURE] = 1e7
    B.poser(monde, SAVOIE, CHAMBERY, "grange")
    monde.greniers[SAVOIE][NOURRITURE] = 0.0
    affamee = next(cle for cle, lieu in sorted(R.Releve(monde, SAVOIE, noms, {}).lieux.items()) if lieu.maitre != SAVOIE)
    monde.cells[affamee[0]].lieux[affamee[1]].duree_faim_ticks = 23
    return json.loads(json.dumps(R.document_du_registre(monde, SAVOIE, noms)))


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_registre import figer; figer()"`, depuis `jeu/`."""
    reponse = reponse_figee()
    assert {x["arret"] for x in reponse["chantiers"]} == {None, "sans grain"} and any(t["faim_jours"] for t in reponse["terres"])
    assert json.loads(FIGEE.read_text(encoding="utf-8")) == reponse


def figer():
    FIGEE.write_text(json.dumps(reponse_figee(), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
