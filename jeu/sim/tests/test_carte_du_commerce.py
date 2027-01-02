"""La carte du commerce (`sim/carte_du_commerce.py`, `GET /commerce`) : ce qui passe sur chaque terre et chaque route.

- Les sommes : une terre porte ce qu'elle a échangé avec chacune de ses voisines, et une route ce que ses deux bouts ont échangé.
- Le tracé : une route touche les lieux de ses places, et une ligne de mer reste sur l'eau.
- Les siennes : les routes qui touchent une terre de la maison, toutes, même quand il y passe peu.
"""
import copy
import json
import math
from pathlib import Path
import threading
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from sim import carte_du_commerce as CC, negoce as N, service
from sim.carte_du_commerce import document_du_commerce
from sim.places import places_du_monde
from sim.projection import projeter_epsg3035
from sim.villes import point_dans_geometrie
from sim.voies import charger_voies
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


def _echanges(monde):
    """(province, province) → les florins de marchandises que leurs marchands ont portés à leur dernier marché, dans les deux sens."""
    sommes = {cle: math.fsum(trafic.florins) for cle, trafic in monde.negoce.trafics.items()}
    return {cle: florins for cle, florins in sommes.items() if florins > 0}


def test_chaque_terre_porte_ce_qu_elle_echange_avec_ses_voisines(monde, carte):
    echanges = _echanges(monde)
    assert len(echanges) > 500, "échantillon vide"
    # Une somme se sert au florin près : le total s'écarte au plus d'un demi-florin par terre. Chaque route compte à ses deux bouts.
    par_terre = math.fsum(echanges.values()) * 2
    assert abs(sum(t["florins"] for t in carte["terres"]) - par_terre) <= len(carte["terres"]) / 2 < par_terre / 1000
    geneve = next(t for t in carte["terres"] if t["cell_id"] == TERRE_DE_GENEVE)
    dedans = [cle for cle in echanges if TERRE_DE_GENEVE in cle]
    biens = {k for cle in dedans for k, kilos in monde.negoce.trafics[cle].kilos.items() if kilos}
    assert len(dedans) > 3 and geneve["florins"] == round(math.fsum(echanges[cle] for cle in dedans)) and geneve["routes"] == len(biens) > 10
    assert geneve["peage"] == {"nom": "Coutumier", "part": 0.02}


def test_les_routes_servies_sont_les_plus_chargees_et_toutes_celles_du_pays(monde, places, carte):
    echanges, princes = _echanges(monde), N.Jour(monde, N.charger_regles()).tenants
    servies = {(t["de"], t["a"]): t for t in carte["troncons"]}
    for cle, t in servies.items():
        assert t["florins"] == round(echanges[cle]) and t["routes"] == sum(1 for kilos in monde.negoce.trafics[cle].kilos.values() if kilos)
    siennes = {cle for cle in echanges if SAVOIE in (princes[cle[0]], princes[cle[1]])}
    assert {cle for cle, t in servies.items() if t["chez_vous"]} == siennes and len(siennes) > 5
    # Ce qui n'est pas servi pèse moins que tout ce qui l'est, les siennes mises à part.
    autres = [echanges[cle] for cle in servies if cle not in siennes]
    assert 0 < len(autres) <= CC.ROUTES_SERVIES < len(echanges)
    assert max(florins for cle, florins in echanges.items() if cle not in servies) <= min(autres)
    assert any(t["florins"] < min(autres) for t in servies.values() if t["chez_vous"]), "aucune petite route du pays : le contrôle ne juge rien"
    personne = document_du_commerce(monde, places, monde.date_simulation)
    assert personne["maison"] is None and len(personne["troncons"]) == CC.ROUTES_SERVIES and not any(t["chez_vous"] for t in personne["troncons"])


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
    """Une ligne des données passe par ses points au large, à l'endroit ou à l'envers ; les autres, par ceux de la carte."""
    lignes = {(min(l.de, l.a), max(l.de, l.a)): l for l in N.charger_regles().lignes_de_mer}
    cotes = {(l.de, l.a): l.points for l in charger_voies().mer}
    en_mer = [t for t in carte["troncons"] if t["mer"]]
    assert len(en_mer) > 50 and all(len(t["points"]) == 2 for t in carte["troncons"] if not t["mer"])
    sens = set()
    for t in en_mer:
        ligne = lignes.get((t["de"], t["a"]))
        if ligne is None:
            assert [(p["x_m"], p["y_m"]) for p in t["points"][1:-1]] == [pytest.approx(p, abs=1) for p in cotes[t["de"], t["a"]]]
            continue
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
    # Les lignes de la carte touchent leurs deux ports ; entre eux, elles restent en mer.
    au_milieu = [(ligne.de, ligne.a, p) for ligne in charger_voies().mer for p in ligne.points[1:-1]]
    assert len(au_milieu) > 50 and [point for point in au_milieu if terre(*point[-1])] == []
    paris = projeter_epsg3035(48.85, 2.35)
    assert terre(*paris) is not None, "le contrôle ne voit aucune terre"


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
