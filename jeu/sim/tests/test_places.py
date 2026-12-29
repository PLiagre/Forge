"""Chaque lieu a sa place dans sa cellule.

La preuve : chaque point est dans le polygone de sa cellule ; le bourg de chaque seigneurie
de départ est à moins d'un kilomètre de son siège ; deux lieux d'une cellule respectent la
distance minimale ; mêmes carte et cellule, mêmes points. Contre-épreuve : une géométrie
absente est refusée en nommant la cellule, jamais remplacée par un centroïde. Le centroïde
d'une cellule en croissant tombe dehors : le bourg prend alors un point intérieur.

Un siège hors du bourg est posé au point de sa ville, au rang 1 ou plus : hors de la cellule ou
trop près d'un autre, il est refusé ; sans siège posé, les places ne changent pas d'un bit.

Un lieu qui porte le nom d'une ville sourcée est à son point. Une ville qui ne tient pas (hors de
la cellule, trop près d'un lieu posé avant elle, ou sans lieu libre) ne nomme aucun lieu.
"""

import hashlib
import itertools
import json
import math
import random
from collections import Counter

import pytest

import sim.constants as _constantes
from sim.engine import tick
from sim.lieux import LieuxInvalides, lieux_de_cellule
from sim.model import ecrire_maitre
from sim.noms import attribution_livree, bourgs_historiques, charger_chefs_lieux, noms_depuis_monde, villes_a_nommer
from sim.places import (CENTROIDE, INTERIEUR, SIEGE, TIRAGE, VILLE, ancres_des_bourgs, distance_km,
                        places_de_cellule, places_du_monde, sieges_des_maisons)
from sim.projection import deprojeter_epsg3035, projeter_epsg3035
from sim.seigneuries import cellule_du_siege, charger_seigneuries, identifiant_de_seigneurie
from sim.villes import point_dans_geometrie
from sim.world import World

UN_KM_M = 1000.0
TOLERANCE_M = 0.01
TICKS = 5
# Les sièges hors du bourg du monde livré : maison → cellule, rang, point sourcé de sa ville.
HORS_DU_BOURG = {"grande-71": (10434, 1, (45.9, 6.13)), "institution-101": (10444, 1, (46.23, 7.36)),
                 "vassal-1": (10446, 1, (44.88, 7.33)), "vassal-2": (10444, 2, (45.67, 7.69)),
                 "vassal-3": (10445, 1, (46.58, 7.08))}
# Les lieux qui portent le nom d'une ville sourcée à plus d'un kilomètre d'un de ses points : nom → raison.
VILLES_LOIN_DE_LEUR_POINT = {
    "Angers": "bourg au siège de la maison ; le point de villes-1400.json est à 1,4 km",
    "Belgrade": "bourg au point de villes-1400.json ; celui de la ville de partage est à 3,8 km",
    "Fès": "bourg au siège de la maison ; les points de villes-1400.json et du témoin sont à plus de 4 km",
    "Gênes": "bourg au siège de la maison ; le point de villes-1400.json est à 1,4 km"}
# Les bourgs nommés par `chefs-lieux-1400.json` à plus d'un kilomètre du point de leur chef-lieu : nom → raison.
CHEFS_LIEUX_LOIN_DE_LEUR_POINT = {}
# Les villes sourcées sans lieu à leur nom : nom → le lieu de la même cellule, posé avant elles, dont elles sont
# à moins de l'écart minimal.
VILLES_SANS_LIEU = {
    "Altdorf": "Schwyz", "Arnhem": "Nimègue", "Bonneville": "La Roche", "Deutz": "Cologne",
    "Düsseldorf": "Neuss", "Eltville": "Mayence", "Fribourg": "Laupen", "Gex": "Genève",
    "Hallein": "Salzbourg", "Kilkenny": "Gowran", "Leyde": "La Haye", "Lierre": "Malines",
    "Nauplie": "Argos", "Nuremberg": "Cadolzbourg", "Pise": "Lucques", "Raconis": "Carmagnole",
    "Rumilly": "Annecy", "Saint-Maurice": "Martigny", "Savillan": "Saluces", "Viège": "Brigue",
    "Wolfenbüttel": "Brunswick", "Zutphen": "Deventer"}
# L'empreinte (x, y, origine) des trois carrés de `_places_sans_siege_pose`, relevée avec `places_de_cellule`
# avant qu'elle sache poser un siège : le tirage est reproductible d'une machine à l'autre.
PLACES_SANS_SIEGE_POSE = "e17719d23caaadbf0eb95b0212317a7152e82f8753c0822fd6d43a548b9d8cf4"


@pytest.fixture(scope="module")
def monde():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def places(monde):
    return places_du_monde(monde)


def test_chaque_lieu_a_sa_place_dans_sa_cellule(monde, places):
    lieux = points = 0
    for cid, cellule in monde.cells.items():
        attendus = lieux_de_cellule(cid, cellule.area_km2)
        assert len(places[cid]) == len(attendus) > 0, f"cell_id {cid} : {len(places[cid])} places pour {len(attendus)} lieux"
        geometrie = monde.carte[cid]["geometry"]
        for rang, place in enumerate(places[cid]):
            assert point_dans_geometrie(place.x_m, place.y_m, geometrie), f"lieu ({cid}, {rang}) hors de sa cellule"
            points += 1
        lieux += len(attendus)
    assert points == lieux == sum(len(v) for v in places.values()) > 0
    origines = Counter(place.origine for v in places.values() for place in v)
    # Chaque règle sert au moins une fois : sinon sa preuve serait vide.
    assert all(origines[o] > 0 for o in (SIEGE, VILLE, CENTROIDE, INTERIEUR, TIRAGE)), origines
    villes = sum(place.origine == VILLE for v in places.values() for place in v[1:])
    assert villes > 0 and origines[TIRAGE] == lieux - len(places) - len(HORS_DU_BOURG) - villes, (
        "seuls le bourg, les sièges hors du bourg et les villes sourcées ne viennent pas du tirage")


def test_le_bourg_d_une_seigneurie_de_depart_est_a_son_siege(monde, places):
    seigneuries = charger_seigneuries()
    assert seigneuries
    for s in seigneuries:
        cid = cellule_du_siege(s, monde.carte)
        assert monde.cells[cid].lieux[0].maitre == identifiant_de_seigneurie(s.id), f"{s.nom} ne tient pas le bourg de sa cellule"
        bourg = places[cid][0]
        ecart = math.hypot(bourg.x_m - s.siege.x_m, bourg.y_m - s.siege.y_m)
        assert ecart < UN_KM_M and bourg.origine == SIEGE, f"{s.nom} : bourg à {ecart:.0f} m de {s.siege.nom}"


def test_deux_lieux_d_une_cellule_sont_assez_ecartes(monde, places):
    paires = 0
    for cid, cellule in monde.cells.items():
        surfaces = [lieu.surface_km2 for lieu in lieux_de_cellule(cid, cellule.area_km2)]
        ecart_km = _constantes.ECART_MIN_ENTRE_LIEUX * math.sqrt(surfaces[-1])
        for a, b in itertools.combinations(places[cid], 2):
            assert distance_km(a, b) >= ecart_km, f"cell_id {cid} : deux lieux à {distance_km(a, b):.2f} km, il en faut {ecart_km:.2f}"
            paires += 1
    assert paires > 0


def test_memes_carte_et_cellule_memes_points(monde, places):
    assert places_du_monde(World.charger(rng_seed=0)) == places
    assert places_du_monde(World.charger(rng_seed=42)) == places, "la graine du monde déplace les lieux"
    rng = random.Random(0)
    autre = World.charger(rng_seed=0)
    for numero in range(TICKS):
        tick(autre, rng, numero)
    assert places_du_monde(autre) == places, "le tick déplace les lieux"
    # Une cellule ne dépend que d'elle-même : la recalculer seule rend les mêmes points.
    cid = next(c for c, v in places.items() if len(v) > 1)
    seule = places_de_cellule(cid, monde.carte[cid], [l.surface_km2 for l in lieux_de_cellule(cid, monde.cells[cid].area_km2)],
                              siege=(places[cid][0].x_m, places[cid][0].y_m))
    assert seule[1:] == places[cid][1:]


# --- Les villes sourcées ----------------------------------------------------------

def _ecarts_des_villes(monde, places):
    """(nom, écart en mètres, cellule, rang) de chaque ville sourcée dont un lieu de sa cellule porte le nom, et les
    villes, nom → (cellule, x, y), dont aucun lieu du monde ne porte le nom."""
    servis = {cid: {l["nom"].casefold(): l["rang"] for l in bloc["lieux"]}
              for cid, bloc in noms_depuis_monde(monde, places=places).items()}
    partout = {nom for lieux in servis.values() for nom in lieux}
    ecarts, sans_lieu = [], {}
    for nom, x, y, cid in villes_a_nommer(monde, attribution_livree(monde)):
        rang = servis[cid].get(nom.casefold())
        if rang is not None:
            place = places[cid][rang]
            ecarts.append((nom, math.hypot(place.x_m - x, place.y_m - y), cid, rang))
        elif nom.casefold() not in partout:
            sans_lieu.setdefault(nom, (cid, x, y))
    return ecarts, sans_lieu


def test_un_lieu_qui_porte_le_nom_d_une_ville_sourcee_est_a_son_point(monde, places):
    ecarts, _sans_lieu = _ecarts_des_villes(monde, places)
    lieux = {(cid, rang) for _nom, _ecart, cid, rang in ecarts}
    bourgs = {couple for couple in lieux if couple[1] == 0}
    assert bourgs and lieux - bourgs, "échantillon vide"
    loin = {nom: f"{ecart / UN_KM_M:.1f} km, lieu ({cid}, {rang})" for nom, ecart, cid, rang in ecarts if ecart > UN_KM_M}
    assert set(loin) == set(VILLES_LOIN_DE_LEUR_POINT), f"{len(loin)} villes loin de leur point sur {len(lieux)} : {loin}"
    # Une exception a plusieurs points sourcés, et son lieu est sur l'un d'eux.
    for nom, raison in VILLES_LOIN_DE_LEUR_POINT.items():
        assert raison and min(ecart for autre, ecart, *_ in ecarts if autre == nom) < UN_KM_M, nom
    a_leur_place = {nom for nom, *_ in ecarts}
    assert {"Genève", "Grenoble", "Turin", "Suse", "Aoste", "Brescia"} <= a_leur_place


def test_un_bourg_nomme_par_un_chef_lieu_est_a_son_point(monde, places):
    bourgs = bourgs_historiques(monde, attribution_livree(monde))
    ecarts = {}
    for cid, chef in charger_chefs_lieux().lignes.items():
        if bourgs.get(cid) == chef.nom:
            x, y = projeter_epsg3035(chef.lat, chef.lon)
            ecarts[chef.nom] = math.hypot(places[cid][0].x_m - x, places[cid][0].y_m - y)
    assert ecarts, "échantillon vide"
    loin = {nom: f"{ecart / UN_KM_M:.1f} km" for nom, ecart in ecarts.items() if ecart > UN_KM_M}
    assert set(loin) == set(CHEFS_LIEUX_LOIN_DE_LEUR_POINT), f"{len(loin)} bourgs loin de leur point sur {len(ecarts)} : {loin}"
    assert all(CHEFS_LIEUX_LOIN_DE_LEUR_POINT.values()), "une exception dit sa raison"


def test_une_ville_sourcee_sans_lieu_est_trop_pres_d_un_lieu_pose_avant_elle(monde, places):
    _ecarts, sans_lieu = _ecarts_des_villes(monde, places)
    assert set(sans_lieu) == set(VILLES_SANS_LIEU)
    noms = noms_depuis_monde(monde, places=places)
    for ville, (cid, x, y) in sans_lieu.items():
        rang = next(l["rang"] for l in noms[cid]["lieux"] if l["nom"] == VILLES_SANS_LIEU[ville])
        voisin = places[cid][rang]
        surfaces = [l.surface_km2 for l in lieux_de_cellule(cid, monde.cells[cid].area_km2)]
        ecart_m = _constantes.ECART_MIN_ENTRE_LIEUX * math.sqrt(surfaces[-1]) * UN_KM_M
        assert voisin.origine != TIRAGE and math.hypot(voisin.x_m - x, voisin.y_m - y) < ecart_m, ville


# --- Les sièges hors du bourg -----------------------------------------------------

def test_les_maisons_hors_du_bourg_siegent_au_point_de_leur_ville(monde, places):
    registre = {m.id: m for m in monde.maisons}
    assert {m.id for m in monde.maisons if m.sorte != "plausible" and m.rang} == set(HORS_DU_BOURG)
    for maison, (cid, rang, ville) in HORS_DU_BOURG.items():
        assert (registre[maison].cell_id, registre[maison].rang) == (cid, rang)
        place = places[cid][rang]
        ecart = math.hypot(*(a - b for a, b in zip(projeter_epsg3035(*ville), (place.x_m, place.y_m))))
        assert place.origine == SIEGE and ecart < UN_KM_M, f"{maison} : à {ecart:.0f} m de sa ville"
        # Le bourg n'est au siège que de la maison qui l'a pour siège : le Montferrat à Chivasso, devant Pignerol.
        assert (places[cid][0].origine == SIEGE) == (cid == 10446)
        assert monde.cells[cid].lieux[rang].maitre == maison != monde.cells[cid].lieux[0].maitre
    # Contre-épreuve : sans son siège posé, le rang 1 est tiré ailleurs.
    cid, rang, _ville = HORS_DU_BOURG["grande-71"]
    surfaces = [l.surface_km2 for l in lieux_de_cellule(cid, monde.cells[cid].area_km2)]
    siege, ville, poses, _villes = monde.ancres_des_bourgs[cid]
    tiree = places_de_cellule(cid, monde.carte[cid], surfaces, siege, ville)[rang]
    assert poses and tiree.origine == TIRAGE and tiree != places[cid][rang]


def test_le_point_d_une_maison_hors_du_bourg_ne_place_jamais_le_bourg(monde):
    cid, rang, _ville = HORS_DU_BOURG["grande-71"]
    pris = World.charger(rng_seed=0)
    ecrire_maitre(pris.cells[cid].lieux[0], "grande-71")
    sieges = sieges_des_maisons()
    siege, _ville_placee, poses, _villes = ancres_des_bourgs(pris, sieges)[cid]
    assert siege is None and poses == (sieges["grande-71"],)
    pris.ancres_des_bourgs = None
    assert places_du_monde(pris)[cid] == places_du_monde(monde)[cid]


def _carre(cote):
    return {"geometry": {"type": "Polygon", "coordinates": [[[0, 0], [cote, 0], [cote, cote], [0, cote], [0, 0]]]},
            "centroid": {"x_m": cote / 2, "y_m": cote / 2}}


def test_un_siege_pose_prend_le_rang_un_et_les_autres_se_tirent():
    carre, poses = _carre(120_000.0), ((20_000.0, 20_000.0), (100_000.0, 30_000.0))
    places = places_de_cellule(1, carre, [1000.0] * 6, poses=poses)
    assert [(p.x_m, p.y_m, p.origine) for p in places[1:3]] == [(*point, SIEGE) for point in poses]
    assert places[0].origine == CENTROIDE and [p.origine for p in places[3:]] == [TIRAGE] * 3
    ecart_km = _constantes.ECART_MIN_ENTRE_LIEUX * math.sqrt(1000.0)
    assert all(distance_km(a, b) >= ecart_km for a, b in itertools.combinations(places, 2))


@pytest.mark.parametrize("poses,surfaces,motif", [
    (((130_000.0, 20_000.0),), 4, "cell_id 9 : siège posé au rang 1 hors de sa géométrie"),
    (((61_000.0, 60_000.0),), 4, "cell_id 9 : siège posé au rang 1 à moins de"),
    (((20_000.0, 20_000.0), (21_000.0, 20_000.0)), 4, "cell_id 9 : siège posé au rang 2 à moins de"),
    (((20_000.0, 20_000.0),), 1, "cell_id 9 : 1 sièges hors du bourg pour 1 lieux"),
    (((20_000.0, 20_000.0),), 0, "cell_id 9 : 1 sièges hors du bourg pour 0 lieux"),
])
def test_un_siege_pose_qui_ne_tient_pas_est_refuse(poses, surfaces, motif):
    with pytest.raises(LieuxInvalides, match=motif):
        places_de_cellule(9, _carre(120_000.0), [1000.0] * surfaces, poses=poses)


def test_une_ville_sourcee_se_pose_si_elle_tient():
    carre, siege = _carre(120_000.0), (20_000.0, 20_000.0)
    pres_du_bourg, pres_du_siege, dehors = (61_000.0, 60_000.0), (21_000.0, 20_000.0), (130_000.0, 20_000.0)
    premiere, serree, seconde = (100_000.0, 30_000.0), (101_000.0, 30_000.0), (20_000.0, 100_000.0)
    villes = (pres_du_bourg, dehors, premiere, pres_du_siege, serree, seconde)
    places = places_de_cellule(1, carre, [1000.0] * 6, poses=(siege,), villes=villes)
    assert [(p.x_m, p.y_m, p.origine) for p in places[1:4]] == [(*siege, SIEGE), (*premiere, VILLE), (*seconde, VILLE)]
    assert [p.origine for p in places[4:]] == [TIRAGE] * 2
    ecart_km = _constantes.ECART_MIN_ENTRE_LIEUX * math.sqrt(1000.0)
    assert all(distance_km(a, b) >= ecart_km for a, b in itertools.combinations(places, 2))
    # Moins de lieux que de villes : les premières se posent, les autres non.
    juste = places_de_cellule(1, carre, [1000.0] * 3, poses=(siege,), villes=villes)
    assert [(p.x_m, p.y_m) for p in juste[1:]] == [siege, premiere]
    assert len(places_de_cellule(1, carre, [1000.0], villes=villes)) == 1


def _places_sans_siege_pose(**options):
    cas = ((1, None, None), (2, (10_000.0, 12_000.0), None), (10434, None, (40_000.0, 45_000.0)))
    lus = [[cid, [[p.x_m, p.y_m, p.origine] for p in places_de_cellule(
        cid, _carre(120_000.0), [1000.0] * 8, siege, ville, **options)]] for cid, siege, ville in cas]
    return hashlib.sha256(json.dumps(lus).encode()).hexdigest()


def test_sans_siege_pose_les_places_ne_changent_pas_d_un_bit():
    assert _places_sans_siege_pose() == _places_sans_siege_pose(poses=()) == PLACES_SANS_SIEGE_POSE
    # Contre-épreuve : un seul siège posé change l'empreinte.
    assert _places_sans_siege_pose(poses=((100_000.0, 100_000.0),)) != PLACES_SANS_SIEGE_POSE


@pytest.mark.parametrize("enregistrement", [None, {}, {"geometry": None, "centroid": {"x_m": 0.0, "y_m": 0.0}},
                                            {"geometry": {"type": "Polygon", "coordinates": []}, "centroid": {"x_m": 0.0, "y_m": 0.0}}])
def test_une_geometrie_absente_est_refusee_en_nommant_la_cellule(enregistrement):
    with pytest.raises(LieuxInvalides, match="cell_id 4242 : géométrie absente"):
        places_de_cellule(4242, enregistrement, [1000.0, 1000.0])


def _croissant():
    """Un C ouvert à l'est, de 100 km de côté : son centroïde tombe dans l'ouverture."""
    exterieur = [(0, 0), (100_000, 0), (100_000, 20_000), (20_000, 20_000), (20_000, 80_000),
                 (100_000, 80_000), (100_000, 100_000), (0, 100_000), (0, 0)]
    return {"geometry": {"type": "Polygon", "coordinates": [[list(p) for p in exterieur]]},
            "centroid": {"x_m": 50_000.0, "y_m": 50_000.0}}


def test_un_centroide_hors_du_polygone_donne_un_point_interieur():
    croissant = _croissant()
    assert not point_dans_geometrie(50_000.0, 50_000.0, croissant["geometry"]), "le témoin a son centroïde dedans"
    places = places_de_cellule(7, croissant, [1000.0] * 5)
    assert places[0].origine == INTERIEUR
    assert all(point_dans_geometrie(p.x_m, p.y_m, croissant["geometry"]) for p in places)
    # Le point intérieur est sur la ligne du centroïde quand elle traverse la cellule.
    assert places[0].y_m == 50_000.0 and 0 < places[0].x_m < 20_000


def test_le_siege_puis_la_ville_puis_le_centroide():
    carre = {"geometry": {"type": "Polygon", "coordinates": [[[0, 0], [60_000, 0], [60_000, 60_000], [0, 60_000], [0, 0]]]},
             "centroid": {"x_m": 30_000.0, "y_m": 30_000.0}}
    siege, ville, dehors = (10_000.0, 12_000.0), (40_000.0, 45_000.0), (90_000.0, 90_000.0)
    bourg = places_de_cellule(1, carre, [1000.0], siege=siege, ville=ville)[0]
    assert (bourg.x_m, bourg.y_m, bourg.origine) == (*siege, SIEGE)
    assert places_de_cellule(1, carre, [1000.0], siege=dehors, ville=ville)[0].origine == VILLE
    assert places_de_cellule(1, carre, [1000.0], siege=None, ville=dehors)[0].origine == CENTROIDE
    sans_centre = {"geometry": carre["geometry"]}
    with pytest.raises(LieuxInvalides, match="cell_id 1 : centroïde absent"):
        places_de_cellule(1, sans_centre, [1000.0])


def test_une_cellule_trop_petite_pour_ses_lieux_est_refusee():
    minuscule = {"geometry": {"type": "Polygon", "coordinates": [[[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]]]},
                 "centroid": {"x_m": 50.0, "y_m": 50.0}}
    with pytest.raises(LieuxInvalides, match="cell_id 9 : pas de place pour le lieu 1"):
        places_de_cellule(9, minuscule, [1000.0, 1000.0])


def test_la_latitude_et_la_longitude_sont_celles_du_point(places):
    for v in places.values():
        for place in v:
            x, y = projeter_epsg3035(place.latitude, place.longitude)
            assert math.hypot(x - place.x_m, y - place.y_m) < TOLERANCE_M


def test_la_projection_inverse_rend_le_point():
    rng = random.Random(0)
    for _ in range(500):
        latitude, longitude = rng.uniform(25, 72), rng.uniform(-15, 45)
        x, y = projeter_epsg3035(latitude, longitude)
        retour = deprojeter_epsg3035(x, y)
        assert math.hypot(*(a - b for a, b in zip(projeter_epsg3035(*retour), (x, y)))) < TOLERANCE_M
        assert abs(retour[0] - latitude) < 1e-7 and abs(retour[1] - longitude) < 1e-7
    assert deprojeter_epsg3035(4_321_000.0, 3_210_000.0) == (52.0, 10.0)


def test_la_distance_entre_deux_lieux_se_derive_de_leurs_points(places):
    a, b = next(v for v in places.values() if len(v) > 1)[:2]
    assert distance_km(a, b) == distance_km(b, a) == math.hypot(a.x_m - b.x_m, a.y_m - b.y_m) / 1000.0 > 0
    assert distance_km(a, a) == 0
