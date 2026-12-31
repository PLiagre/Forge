"""La carte du commerce (`sim/carte_du_commerce.py`, `GET /commerce`) : ce qui passe sur chaque terre et chaque route.

- Les sommes : chaque marchandise se compte une fois sur chacune des terres et des arêtes de sa route.
- Le tracé : une route touche les lieux de ses places, et une ligne de mer reste sur l'eau.
- Les siennes : les routes qui paient un péage à la maison, et elles seules.
"""
import copy
import json
import math
from pathlib import Path
import threading
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from sim import negoce as N, service
from sim.carte_du_commerce import document_du_commerce
from sim.places import places_du_monde
from sim.projection import projeter_epsg3035
from sim.villes import point_dans_geometrie
from sim.world import World

FIGEE = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/commerce-savoie.json"
SAVOIE, TERRE_DE_GENEVE, VENISE, CAFFA = "grande-12", 10434, 10263, 10415


@pytest.fixture(scope="module")
def monde():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def places(monde):
    return places_du_monde(monde)


@pytest.fixture(scope="module")
def carte(monde, places):
    return document_du_commerce(monde, places, monde.date_simulation, SAVOIE)


def _passages(monde):
    return [monde.negoce.passages[courant.id] for courant in N.charger_regles().courants]


def test_chaque_marchandise_se_compte_une_fois_sur_chaque_terre_et_chaque_arete(monde, carte):
    passages = _passages(monde)
    assert len(passages) > 50 and all(len(p.chemin) > 1 for p in passages), "échantillon vide"
    # Une somme se sert au florin près : le total s'écarte au plus d'un demi-florin par terre ou par arête.
    par_terre, par_arete = math.fsum(p.florins * len(p.chemin) for p in passages), math.fsum(p.florins * (len(p.chemin) - 1) for p in passages)
    assert abs(sum(t["florins"] for t in carte["terres"]) - par_terre) <= len(carte["terres"]) / 2 < par_terre / 1000
    assert abs(sum(t["florins"] for t in carte["troncons"]) - par_arete) <= len(carte["troncons"]) / 2
    assert sum(t["routes"] for t in carte["troncons"]) == sum(len(p.chemin) - 1 for p in passages)
    geneve = next(t for t in carte["terres"] if t["cell_id"] == TERRE_DE_GENEVE)
    dedans = [p for p in passages if TERRE_DE_GENEVE in p.chemin]
    assert geneve["routes"] == len(dedans) > 5 and geneve["florins"] == round(math.fsum(p.florins for p in dedans))
    assert geneve["peage"] == {"nom": "Coutumier", "part": 0.02}


def test_une_arete_ne_se_sert_qu_une_fois_et_la_plus_chargee_d_abord(carte):
    cles = [(t["de"], t["a"], t["mer"]) for t in carte["troncons"]]
    assert len(cles) == len(set(cles)) > 40 and all(de < a for de, a, _mer in cles)
    florins = [t["florins"] for t in carte["troncons"]]
    assert florins == sorted(florins, reverse=True) and florins[-1] > 0


def test_les_bouts_d_un_troncon_sont_les_lieux_de_ses_places(monde, places, carte):
    regles = N.charger_regles()
    vus = {}
    for t in carte["troncons"]:
        for cid, point in ((t["de"], t["points"][0]), (t["a"], t["points"][-1])):
            assert vus.setdefault(cid, point) == point, "deux places pour la même terre"
    geneve = places[TERRE_DE_GENEVE][regles.par_terre[TERRE_DE_GENEVE].rang]
    assert vus[TERRE_DE_GENEVE] == {"x_m": geneve.x_m, "y_m": geneve.y_m} != {
        "x_m": places[TERRE_DE_GENEVE][0].x_m, "y_m": places[TERRE_DE_GENEVE][0].y_m}
    sans_place = [cid for cid in vus if cid not in regles.par_terre]
    assert sans_place and all(vus[cid] == {"x_m": places[cid][0].x_m, "y_m": places[cid][0].y_m} for cid in sans_place)


def test_une_foire_se_montre_la_ou_ses_marchands_s_arretent(monde, places, carte):
    regles, foires = N.charger_regles(), {t["cell_id"]: t["foire"] for t in carte["terres"] if t["foire"] is not None}
    assert set(foires) == set(monde.negoce.foires) and len(foires) > 5
    ici = places[TERRE_DE_GENEVE][regles.par_terre[TERRE_DE_GENEVE].rang]
    assert foires[TERRE_DE_GENEVE] == {"x_m": ici.x_m, "y_m": ici.y_m}
    fermee = copy.deepcopy(monde)
    fermee.negoce.foires = {cid: depuis for cid, depuis in monde.negoce.foires.items() if cid != TERRE_DE_GENEVE}
    servie = document_du_commerce(fermee, places, fermee.date_simulation)
    assert next(t for t in servie["terres"] if t["cell_id"] == TERRE_DE_GENEVE)["foire"] is None


def test_une_ligne_de_mer_passe_au_large_dans_l_ordre_de_ses_deux_bouts(monde, places, carte):
    lignes = {(min(l.de, l.a), max(l.de, l.a)): l for l in N.charger_regles().lignes_de_mer}
    en_mer = [t for t in carte["troncons"] if t["mer"]]
    assert len(en_mer) > 5 and all(len(t["points"]) == 2 for t in carte["troncons"] if not t["mer"])
    sens = set()
    for t in en_mer:
        ligne = lignes[t["de"], t["a"]]
        au_large = [projeter_epsg3035(*p) for p in ligne.au_large]
        sens.add(ligne.de == t["de"])
        attendus = au_large if ligne.de == t["de"] else au_large[::-1]
        assert [(p["x_m"], p["y_m"]) for p in t["points"][1:-1]] == [pytest.approx(p, abs=1) for p in attendus]
    assert sens == {True, False}, "un seul sens essayé"


def test_les_points_au_large_sont_dans_l_eau(monde):
    contours = {cid: cellule["geometry"] for cid, cellule in monde.carte.items()}
    boites = {}
    for cid, contour in contours.items():
        polygones = [contour["coordinates"]] if contour["type"] == "Polygon" else contour["coordinates"]
        xs, ys = zip(*(p[:2] for anneaux in polygones for p in anneaux[0]))
        boites[cid] = min(xs), min(ys), max(xs), max(ys)

    def terre(x, y):
        return next((cid for cid, (x0, y0, x1, y1) in boites.items()
                     if x0 <= x <= x1 and y0 <= y <= y1 and point_dans_geometrie(x, y, contours[cid])), None)

    lignes = N.charger_regles().lignes_de_mer
    assert len(lignes) > 20
    a_terre = {(ligne.de, ligne.a): p for ligne in lignes for p in ligne.au_large if terre(*projeter_epsg3035(*p))}
    assert a_terre == {}
    paris = projeter_epsg3035(48.85, 2.35)
    assert terre(*paris) is not None, "le contrôle ne voit aucune terre"


def test_les_routes_d_une_maison_sont_celles_qui_lui_paient_un_peage(monde, places, carte):
    regles, jour = N.charger_regles(), N.Jour(monde, N.charger_regles())
    siennes = {(min(de, a), max(de, a), mer) for courant in regles.courants
               if SAVOIE in monde.negoce.passages[courant.id].pays
               for de, a, _base, _jours, mer in jour.etapes(monde.negoce.passages[courant.id].chemin)}
    assert {(t["de"], t["a"], t["mer"]) for t in carte["troncons"] if t["chez_vous"]} == siennes != set()
    assert len(siennes) < len(carte["troncons"])
    personne = document_du_commerce(monde, places, monde.date_simulation)
    assert personne["maison"] is None and not any(t["chez_vous"] for t in personne["troncons"])
    assert [t["florins"] for t in personne["troncons"]] == [t["florins"] for t in carte["troncons"]]


def test_la_carte_suit_le_peage_et_le_prix_du_grain(monde, places):
    autre = copy.deepcopy(monde)
    autre.negoce.peages = {SAVOIE: "ecrasant"}
    autre.marche.prix[TERRE_DE_GENEVE] = 31.46
    servie = next(t for t in document_du_commerce(autre, places, autre.date_simulation)["terres"] if t["cell_id"] == TERRE_DE_GENEVE)
    assert servie["peage"]["nom"] == "Écrasant" and servie["prix_du_grain"] == 31.5


def test_venise_et_caffa_paient_ceux_qui_les_tiennent(monde, places):
    autre = copy.deepcopy(monde)
    autre.negoce.peages = {"institution-13": "ecrasant", "institution-16": "leger"}
    par_terre = {t["cell_id"]: t["peage"]["nom"] for t in document_du_commerce(autre, places, autre.date_simulation)["terres"]}
    assert (par_terre[VENISE], par_terre[CAFFA]) == ("Écrasant", "Léger")


def test_le_service_la_sert_avec_ou_sans_maison(monde):
    serveur = service.ServeurMonde(("127.0.0.1", 0), 0, 0)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    base = f"http://127.0.0.1:{serveur.server_address[1]}/commerce"
    try:
        with urlopen(base) as r:
            sans = json.loads(r.read())
        with urlopen(f"{base}?maison={SAVOIE}") as r:
            avec = json.loads(r.read())
        assert (sans["maison"], avec["maison"]) == (None, SAVOIE) and sans["tick"] == avec["tick"] == 0
        assert any(t["chez_vous"] for t in avec["troncons"]) and not any(t["chez_vous"] for t in sans["troncons"])
        for mauvaise, code in (("?maison=", 400), ("?maison=a&maison=b", 400), ("?maison=personne", 404)):
            with pytest.raises(HTTPError) as erreur:
                urlopen(base + mauvaise)
            assert erreur.value.code == code
    finally:
        serveur.shutdown()
        serveur.server_close()


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_monde(carte):
    """Elle se refait par `py -c "from sim.tests.test_carte_du_commerce import figer; figer()"`, depuis `jeu/`."""
    assert json.loads(FIGEE.read_text(encoding="utf-8")) == json.loads(json.dumps(carte))


def figer():
    monde = World.charger(rng_seed=0)
    carte = document_du_commerce(monde, places_du_monde(monde), monde.date_simulation, SAVOIE)
    FIGEE.write_text(json.dumps(carte, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8", newline="\n")
