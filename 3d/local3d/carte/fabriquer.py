"""Le vrai relief et les vraies eaux de la carte de 1400, tirés une fois des sources publiques et figés.

    py 3d/local3d/carte/fabriquer.py                      écrit le relief (Unity) et les eaux (jeu/data)
    py 3d/local3d/carte/fabriquer.py --planche <image>    dessine en plus la Savoie et ses voisins, ombrés, avec leurs eaux

Deux sorties :

- `3d/unity/Assets/ForgeLocal3D/Pont/Resources/Forge/relief.bytes` : une altitude par kilomètre, en EPSG:3035. C'est une
  image : aucune règle de `jeu/sim/` ne la lit, et la classe de relief de chaque cellule reste celle de la carte figée ;
- `jeu/data/eaux-1400.json` : les cours d'eau, de la source à la mer, et les lacs que la carte figée ne découpe pas.

Le relief vient des tuiles d'altitude ; les fleuves et les rivières connus, de Natural Earth. Leurs tracés, justes à un ou
deux kilomètres près, sont ramenés au fond de leur vallée (`recaler`). Les affluents que Natural Earth ne dessine pas se
lisent dans le relief : l'eau de pluie y descend (`drainer`), et un cours assez gros pour compter se dessine là où des
versants le tiennent. En plaine, rien ne dit où passe un ruisseau : il n'est pas dessiné. Chaque lit est creusé pour
descendre toujours. Les retenues modernes sont écartées ; le cours d'un fleuve est celui d'aujourd'hui (niveau 1).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys
import time
import zlib

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

import sources

RELIEF = sources.DEPOT / "3d" / "unity" / "Assets" / "ForgeLocal3D" / "Pont" / "Resources" / "Forge" / "relief.bytes"
EAUX = sources.DEPOT / "jeu" / "data" / "eaux-1400.json"
ATLAS = sources.DEPOT / "jeu" / "data" / "atlas-1400.json"
NIL = sources.DEPOT / "jeu" / "data" / "nil-cours-1400.json"

# La grille : un point au centre de chaque kilomètre carré, de l'ouest vers l'est puis du sud vers le nord.
PAS, X0, Y0, LARGE, HAUT = 1000, 2_340_000, 960_000, 4420, 3580
MER_MIN_KM2 = 2000              # une eau plus petite est un lac
PUITS_M = -5.0                  # une terre plus basse, loin de la mer, garde ses eaux (la mer Morte, les chotts)
# Ce que le relevé a de faux : un point qui dépasse ses huit voisins d'autant, et de tout leur écart en plus ; et une colline qui n'existe
# pas.
AIGUILLE_M = 100.0
FAUSSES_COLLINES = ((45.27, 0.19),)     # latitude, longitude

# Le recalage d'un tracé connu : un point par kilomètre, qui peut glisser de côté jusqu'à ECART_KM, par demi-kilomètre.
ECART_KM, PAS_LATERAL_KM = 3.0, 0.5
# En plaine, où aucun versant ne tient le lit, un tracé connu s'adoucit davantage, et un affluent que le relief seul dessine, tout
# droit, prend une ondulation : sa plus grande longueur d'onde et son écart, en km.
PASSES_EN_PLAINE, ONDE_KM, ONDULATION_KM = 14, 11.0, 0.9
# Le drainage : un mètre à remonter coûte plus que tous les détours ; un lit connu ne coûte presque rien.
PRIX_DU_METRE, PRIX_DU_LIT = 50.0, 0.01
DEBIT_MIN = 14.0                # m³/s : un affluent plus petit ne se dessine pas
RELIEF_MIN_M = 90.0             # la dénivelée, à 5 km à la ronde, sous laquelle aucun versant ne tient un ruisseau
AFFLUENT_MIN_KM = 14            # un affluent plus court ne se dessine pas
DEBITS_D_AMONT = {"Nile": 2800.0}   # m³/s : ce qu'un fleuve apporte déjà en entrant sur la carte
TOLERANCE_M = 110.0             # la ligne simplifiée ne s'écarte pas plus de la ligne lissée
LAC_MIN_KM2 = 12.0

# Les lacs de barrage que Natural Earth ne dit pas (latitude, longitude) : aucun n'existait en 1400.
RETENUES = (
    (53.15, -6.52), (41.26, -6.26), (40.26, -6.13), (38.76, -6.26), (43.01, -3.98), (42.98, -5.03), (41.64, -5.93), (40.61, -5.58),
    (39.83, -5.57), (39.65, -2.2), (39.04, -5.4), (38.91, -5.22), (36.66, -5.73), (48.58, 4.78), (48.28, 4.33), (44.5, 6.35), (43.76, 6.18),
    (53.37, 6.2), (51.63, 14.39), (49.52, 14.18), (48.89, 16.61), (48.71, 14.09), (43.67, 17.03), (52.6, 19.47), (51.8, 18.67), (51.43, 19.92),
    (49.93, 18.86), (49.41, 19.55), (49.37, 22.47), (49.11, 19.52), (48.8, 22.01), (47.6, 20.64), (42.8, 18.46), (42.47, 23.59), (42.12, 20.31),
    (42.05, 19.64), (41.21, 23.18), (40.23, 21.96), (39.32, 21.75), (38.94, 21.5), (38.8, 21.37), (38.53, 22.2), (37.9, 21.48), (54.5, 27.13),
    (53.98, 27.39), (53.49, 29.84), (52.84, 26.99), (52.79, 27.56), (52.62, 24.9), (52.3, 26.29), (50.3, 26.59), (49.44, 27.63), (48.74, 29.12),
    (48.6, 27.21), (47.92, 27.2), (47.36, 29.12), (47.0, 26.07), (46.26, 27.13), (44.27, 26.89), (43.06, 26.74), (42.62, 25.88), (41.98, 24.18),
    (41.69, 24.11), (41.63, 25.47), (41.03, 29.38), (38.7, 28.4), (55.98, 34.56), (55.89, 35.05), (54.26, 33.17), (51.69, 35.67), (51.36, 30.15),
    (49.9, 31.5), (48.53, 35.18), (47.97, 33.23), (47.54, 33.63), (41.33, 35.57), (41.27, 35.29), (40.05, 31.63), (39.63, 30.2), (39.17, 33.69),
    (37.42, 30.85), (37.25, 35.33), (37.09, 35.31), (52.59, 39.75), (51.65, 39.21), (51.41, 37.78), (50.0, 36.88), (49.37, 37.58), (49.13, 36.46),
    (45.05, 41.75), (44.99, 38.82), (45.02, 38.12), (44.98, 38.52), (45.14, 39.53), (40.39, 36.95), (38.38, 39.96), (37.73, 36.9), (36.61, 38.18),
    (45.54, 44.47), (44.23, 42.26), (41.62, 44.03), (36.75, 42.75), (36.1, 44.94), (34.31, 42.27), (34.18, 45.0), (32.76, 43.6), (59.4, 6.9))
# Les lacs naturels que Natural Earth range avec les barrages, parce qu'un seuil moderne les règle.
NATURELS = {"Oulujärvi", "Lake Il'Men'", "Ozero Kubenskoye", "Mjøsa", "Rikkavesi", "Koitere", "Ondozero", "Lough Mask"}

_depart = time.perf_counter()


def dire(*mots):
    print(f"[{time.perf_counter() - _depart:6.1f} s]", *mots, flush=True)


# ---------- La grille ----------

def en_cases(x, y):
    """Des mètres EPSG:3035 aux cases de la grille : une case entière par point, le centre de la première à 0."""
    return (np.asarray(x) - X0) / PAS - 0.5, (np.asarray(y) - Y0) / PAS - 0.5


def en_metres(i, j):
    return X0 + (np.asarray(i) + 0.5) * PAS, Y0 + (np.asarray(j) + 0.5) * PAS


def nettoyer(a, u0, v0):
    """La mosaïque des tuiles sans ses points faux : chacun prend la hauteur du milieu de ses voisins."""
    voisins = np.ones((3, 3), bool)
    voisins[1, 1] = False
    for _ in range(2):
        haut, bas = ndimage.maximum_filter(a, footprint=voisins), ndimage.minimum_filter(a, footprint=voisins)
        faux = np.maximum(a - haut, bas - a) > AIGUILLE_M + (haut - bas)
        a = np.where(faux, ndimage.median_filter(a, footprint=voisins), a)
    for lat, lon in FAUSSES_COLLINES:
        u, v = sources.pixel_de_tuile(lat, lon)
        i, j = int(u - u0), int(v - v0)
        autour = a[j - 6:j + 7, i - 6:i + 7]
        np.minimum(autour, np.median(autour), out=autour)
    return a


def altitudes():
    """Les altitudes de la grille, en mètres ; sous les tuiles qui manquent, la mer."""
    a, u0, v0 = sources.mosaique()
    a[np.isnan(a)] = -50.0
    a = nettoyer(a, u0, v0)
    z = np.empty((HAUT, LARGE), np.float32)
    x = X0 + (np.arange(LARGE) + 0.5) * PAS
    for j0 in range(0, HAUT, 512):
        y = Y0 + (np.arange(j0, min(j0 + 512, HAUT)) + 0.5) * PAS
        lat, lon = sources.en_degres(*np.meshgrid(x, y))
        u, v = sources.pixel_de_tuile(lat, lon)
        z[j0:j0 + 512] = ndimage.map_coordinates(a, [v - v0 - 0.5, u - u0 - 0.5], order=1, mode="constant", cval=-50.0)
    return z


def tracer(polygones, valeur, image):
    """Remplit dans une image PIL de la grille des polygones en mètres : le contour, puis ses trous."""
    d = ImageDraw.Draw(image)
    for polygone in polygones:
        for k, anneau in enumerate(polygone):
            p = np.asarray(anneau)
            i, j = en_cases(p[:, 0], p[:, 1])
            if len(p) > 2:
                d.polygon(list(zip(i.tolist(), j.tolist())), fill=valeur if k == 0 else 0)


def rang_des_cellules(cellules):
    """Le rang + 1 de la cellule de chaque case ; 0 hors de toute cellule."""
    image = Image.new("I", (LARGE, HAUT), 0)
    for rang, c in enumerate(cellules):
        tracer(sources.polygones(c["geometry"]), rang + 1, image)
    return np.asarray(image, np.int32)


# ---------- Les lignes ----------

def longueurs(p):
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])


def repartir(p, pas):
    """La même ligne en points également espacés, d'environ `pas` mètres ; ses deux bouts ne bougent pas."""
    s = longueurs(p)
    n = max(1, int(round(s[-1] / pas)))
    t = np.linspace(0, s[-1], n + 1)
    return np.stack([np.interp(t, s, p[:, k]) for k in range(p.shape[1])], 1)


def lisser(p, passes):
    p = p.copy()
    for _ in range(passes):
        if len(p) > 2:
            p[1:-1] = 0.25 * p[:-2] + 0.5 * p[1:-1] + 0.25 * p[2:]
    return p


def denivelee(z, mer):
    """L'écart entre le plus haut et le plus bas à cinq kilomètres à la ronde, en mètres."""
    return ndimage.maximum_filter(z, 11) - ndimage.minimum_filter(np.where(mer, 0, z), 11)


def platitude(releve, p):
    """1 sur une plaine, 0 dans une vallée : la part du dessin que le relief ne tient pas, sous chaque point."""
    return np.clip(1.4 - lire(releve, p) / RELIEF_MIN_M, 0, 1)


def adoucir(p, plat):
    """Arrondit un tracé là où la terre est plate ; dans une vallée il ne bouge pas, et ses deux bouts non plus."""
    return p + (lisser(p, PASSES_EN_PLAINE) - p) * plat[:, None]


def onduler(p, plat):
    """Écarte de côté une ligne droite en plaine, d'une suite d'ondes que sa source décide ; ses deux bouts ne bougent pas."""
    s = longueurs(p) / 1000
    phase = (p[0] / 1000) % ONDE_KM
    onde = 0.6 * np.sin(2 * np.pi * (s + phase[0]) / ONDE_KM) + 0.4 * np.sin(2 * np.pi * (s + phase[1]) / (0.57 * ONDE_KM))
    tangente = np.gradient(p, axis=0)
    tangente /= np.maximum(np.hypot(*tangente.T), 1e-6)[:, None]
    bouts = np.clip(np.minimum(s, s[-1] - s) / 5, 0, 1)
    return p + np.stack([-tangente[:, 1], tangente[:, 0]], 1) * (onde * lisser(plat, 6) * bouts * ONDULATION_KM * 1000)[:, None]


def simplifier(p, tolerance):
    """Les rangs des points à garder : aucun point ôté n'est à plus de `tolerance` de la ligne qui reste."""
    garde = np.zeros(len(p), bool)
    garde[[0, -1]] = True
    pile = [(0, len(p) - 1)]
    while pile:
        a, b = pile.pop()
        if b - a < 2:
            continue
        d = p[b, :2] - p[a, :2]
        t = np.clip((p[a + 1:b, :2] - p[a, :2]) @ d / max(1e-9, d @ d), 0, 1)
        e = np.hypot(*(p[a + 1:b, :2] - p[a, :2] - t[:, None] * d).T)
        k = int(np.argmax(e))
        if e[k] > tolerance:
            garde[a + 1 + k] = True
            pile += [(a, a + 1 + k), (a + 1 + k, b)]
    return np.flatnonzero(garde)


def lire(a, p):
    """La grille lue entre ses quatre cases, sous des points en mètres."""
    i, j = en_cases(p[:, 0], p[:, 1])
    return ndimage.map_coordinates(a, [j, i], order=1, mode="nearest")


# ---------- Les tracés connus ----------

def rivieres_connues():
    """Les lignes de Natural Earth sur la grille, en mètres : (nom, sorte, points)."""
    lignes = []
    for nom in ("ne_10m_rivers_lake_centerlines", "ne_10m_rivers_europe"):
        for champs, parts in sources.couche(nom):
            sorte = champs["featurecla"]
            if sorte == "Canal":
                continue
            for part in parts:
                if len(part) < 2 or part[:, 0].max() < -15 or part[:, 0].min() > 55 or part[:, 1].max() < 27 or part[:, 1].min() > 66:
                    continue
                p = np.stack(sources.en_metres(part[:, 1], part[:, 0]), 1)
                i, j = en_cases(p[:, 0], p[:, 1])
                dedans = (i > 3) & (j > 3) & (i < LARGE - 4) & (j < HAUT - 4)
                # Un tracé qui sort de la grille est coupé en ses morceaux du dedans.
                bords = np.flatnonzero(np.diff(np.concatenate([[False], dedans, [False]]).astype(int)))
                for a, b in zip(bords[::2], bords[1::2]):
                    if b - a >= 2 and longueurs(p[a:b])[-1] > 1500:
                        lignes.append((champs["name"], sorte, p[a:b]))
    return lignes


def recaler(p, fond):
    """Ramène un tracé au fond de sa vallée : chaque point peut glisser en travers, et le tracé reste lisse.

    `fond` est la hauteur de chaque case au-dessus de la plus basse des environs. Le chemin retenu est celui qui, du
    premier point au dernier, coûte le moins : la hauteur au-dessus du fond, l'écart au tracé, et ses à-coups.
    """
    q = repartir(p, PAS)
    if len(q) < 4:
        return q, q
    tangente = np.gradient(lisser(q, 6), axis=0)
    tangente /= np.maximum(np.hypot(*tangente.T), 1e-6)[:, None]
    travers = np.stack([-tangente[:, 1], tangente[:, 0]], 1)
    ecarts = np.arange(-ECART_KM, ECART_KM + 1e-6, PAS_LATERAL_KM)
    places = q[:, None, :] + travers[:, None, :] * (ecarts * PAS)[None, :, None]
    hauteurs = lire(fond, places.reshape(-1, 2)).reshape(len(q), len(ecarts))
    prix = np.minimum(hauteurs, 400) / 22 + 0.35 * np.abs(ecarts)[None, :]
    saut = 1.6 * (ecarts[:, None] - ecarts[None, :]) ** 2
    total, venus = prix[0].copy(), np.zeros((len(q), len(ecarts)), np.int32)
    for k in range(1, len(q)):
        c = total[:, None] + saut
        venus[k] = np.argmin(c, 0)
        total = c[venus[k], np.arange(len(ecarts))] + prix[k]
    e = int(np.argmin(total))
    choix = np.empty(len(q), int)
    for k in range(len(q) - 1, -1, -1):
        choix[k] = e
        e = venus[k, e]
    return q, lisser(places[np.arange(len(q)), choix], 2)


def rejoindre(avant, apres):
    """Les bouts qui touchaient une autre ligne la touchent encore une fois les deux recalées."""
    points = np.concatenate(avant)
    a_qui = np.concatenate([np.full(len(q), k) for k, q in enumerate(avant)])
    places = np.concatenate(apres)
    from scipy.spatial import cKDTree
    arbre = cKDTree(points)
    for k, q in enumerate(avant):
        for bout in (0, -1):
            d, r = arbre.query(q[bout], k=12, distance_upper_bound=1100)
            autres = [v for e, v in zip(d, r) if math.isfinite(e) and a_qui[v] != k]
            if autres:
                apres[k][bout] = places[autres[0]]


# ---------- Les lacs ----------

def lacs_connus(z, rangs):
    """Les lacs naturels de Natural Earth que la carte figée ne découpe pas : (nom, anneau en mètres, altitude, surface)."""
    lacs, vus = [], set()
    for nom in ("ne_10m_lakes", "ne_10m_lakes_europe"):
        for champs, parts in sources.couche(nom):
            if champs["featurecla"] == "Reservoir" and champs["name"] not in NATURELS:
                continue
            for part in parts:
                lat, lon = float(part[:, 1].mean()), float(part[:, 0].mean())
                if not (-15 < lon < 55 and 27 < lat < 66) or any(abs(lat - a) < 0.08 and abs(lon - b) < 0.1 for a, b in RETENUES):
                    continue
                p = np.stack(sources.en_metres(part[:, 1], part[:, 0]), 1)
                aire = 0.5 * np.sum(p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1]) / 1e6
                if aire >= 0 or -aire < LAC_MIN_KM2:   # chez Natural Earth, un contour tourne à droite et une île à gauche
                    continue
                i, j = en_cases(p[:, 0], p[:, 1])
                if i.min() < 2 or j.min() < 2 or i.max() > LARGE - 3 or j.max() > HAUT - 3:
                    continue
                i0, j0, i1, j1 = int(i.min()) - 1, int(j.min()) - 1, int(i.max()) + 2, int(j.max()) + 2
                image = Image.new("L", (i1 - i0 + 1, j1 - j0 + 1), 0)
                ImageDraw.Draw(image).polygon(list(zip((i - i0).tolist(), (j - j0).tolist())), fill=1)
                m = np.asarray(image, bool)
                dedans = rangs[j0:j1 + 1, i0:i1 + 1][m]
                # Déjà découpé par la carte figée, ou hors d'elle.
                if len(dedans) == 0 or np.mean(dedans > 0) < 0.7:
                    continue
                cle = (round(p[:, 0].mean() / 3000), round(p[:, 1].mean() / 3000))
                if cle in vus:
                    continue
                vus.add(cle)
                niveau = float(np.percentile(z[j0:j1 + 1, i0:i1 + 1][m], 30))
                lacs.append((champs["name"], p, niveau, -aire))
    return lacs


# ---------- Le drainage ----------

def ruissellement(z, rangs, cellules):
    """Ce que chaque km² donne aux rivières, en mm par an : la pluie du jeu, plus forte en montagne, moins ce que le soleil reprend."""
    sys.path.insert(0, str(sources.DEPOT / "jeu"))
    from sim.pluie import charger_latitude_moyenne_pluie, charger_releves, pluie_par_cellule
    from sim.aggregation import charger_positions
    ids, positions = [c["cell_id"] for c in cellules], charger_positions()
    pluies = {p.cell_id: p.mm_par_an for p in pluie_par_cellule({i: positions[i] for i in ids}, charger_releves(), charger_latitude_moyenne_pluie())}
    table = np.array([0.0] + [pluies.get(i, 0.0) for i in ids], np.float32)
    p = table[rangs]
    proche = ndimage.distance_transform_edt(rangs == 0, return_distances=False, return_indices=True)
    p = p[proche[0], proche[1]]
    p = ndimage.uniform_filter(p, 81) * (1 + np.clip(z, 0, 3000) / 1800)
    lat, _ = sources.en_degres(*np.meshgrid(X0 + (np.arange(0, LARGE, 20) + 0.5) * PAS, Y0 + (np.arange(0, HAUT, 20) + 0.5) * PAS))
    lat = ndimage.zoom(lat, 20, order=1)[:HAUT, :LARGE]
    t = np.maximum(40 - 0.6 * lat - 0.0065 * np.maximum(z, 0), -5)
    soif = np.maximum(300 + 25 * t + 0.05 * t ** 3, 120)      # la formule de Turc : l'évaporation d'une année moyenne
    return np.maximum(p - p / np.sqrt(0.9 + (p / soif) ** 2), 0.0).astype(np.float32)


VOISINS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def drainer(z, terre, exutoire, lit):
    """Pour chaque case de terre, la case où va son eau, et l'ordre où les lire, de l'aval vers l'amont.

    L'eau va à la mer (ou à un puits) par le chemin qui remonte le moins, puis par le plus court, au fond des vallées. Un
    lit connu ne coûte presque rien : un fleuve garde le sien à travers les gorges que la grille ne voit pas.
    """
    n = int(terre.sum())
    numero = np.full(terre.shape, -1, np.int32)
    numero[terre] = np.arange(n, dtype=np.int32)
    creux = z - ndimage.minimum_filter(z, 7)
    poids = 1 + np.minimum(creux, 600) / 40
    jj, ii = np.nonzero(terre)
    colonnes, couts = np.empty((n, 8), np.int32), np.empty((n, 8), np.float32)
    za, la = z[jj, ii], lit[jj, ii]
    for k, (dj, di) in enumerate(VOISINS):
        b, a = np.clip(jj + dj, 0, HAUT - 1), np.clip(ii + di, 0, LARGE - 1)
        colonnes[:, k] = numero[b, a]
        connu = la & lit[b, a]
        c = np.where(connu, PRIX_DU_LIT, poids[b, a]) * math.hypot(dj, di) + np.where(connu, 0.0, PRIX_DU_METRE) * np.maximum(za - z[b, a], 0)
        couts[:, k] = c
    valable = colonnes >= 0
    graphe = csr_matrix((couts[valable].astype(np.float64), colonnes[valable], np.concatenate([[0], np.cumsum(valable.sum(1))])), shape=(n, n))
    dire("graphe de", n, "cases")
    distance, aval, _ = dijkstra(graphe, directed=True, indices=numero[exutoire & terre], return_predecessors=True, min_only=True)
    dire("drainage trouvé")
    return numero, jj, ii, distance, aval


def accumuler(distance, aval, apport):
    """Le débit de chaque case : ce qu'elle reçoit de tout son bassin."""
    ordre = np.argsort(distance, kind="stable")[::-1]
    fini = np.isfinite(distance[ordre])
    ordre, q, vers = ordre[fini].tolist(), apport.tolist(), aval.tolist()
    for k in ordre:
        v = vers[k]
        if v >= 0:
            q[v] += q[k]
    return np.array(q)


# ---------- La fabrique ----------

def largeur_km(q):
    """La largeur dessinée d'un cours d'eau d'après son débit : lisible de près, jamais à l'échelle."""
    return 0.075 * np.maximum(q, 1.0) ** 0.38


def fabriquer():
    cellules = sources.cellules()
    z = altitudes()
    dire("altitudes lues, de", round(float(z.min())), "à", round(float(z.max())), "m")
    rangs = rang_des_cellules(cellules)
    # La mer : les grandes eaux basses hors des cellules. Le reste est de la terre, ou un lac.
    basses, _ = ndimage.label((rangs == 0) & (z <= 0.5))
    tailles = np.bincount(basses.ravel())
    tailles[0] = 0
    mer = (tailles >= MER_MIN_KM2)[basses]
    # Les lacs découpés par la carte figée : les eaux que les cellules enferment.
    autres, combien = ndimage.label((rangs == 0) & ~mer)
    for k, tranche in enumerate(ndimage.find_objects(autres), start=1):
        j, i = tranche
        m = autres[tranche] == k
        large = ndimage.binary_dilation(np.pad(m, 1)) & ~np.pad(m, 1)
        j0, i0 = max(j.start - 1, 0), max(i.start - 1, 0)
        autour = mer[j0:j.stop + 1, i0:i.stop + 1]
        if m.sum() > 15 and m.sum() < 30_000 and j.start > 0 and i.start > 0 and j.stop < HAUT and i.stop < LARGE and not (large & autour[:large.shape[0], :large.shape[1]]).any():
            z[tranche][m] = np.percentile(z[tranche][m], 30)
    lacs = lacs_connus(z, rangs)
    dire(len(lacs), "lacs que la carte figée ne découpe pas")
    eau = Image.new("L", (LARGE, HAUT), 0)
    for _, p, niveau, _ in lacs:
        i, j = en_cases(p[:, 0], p[:, 1])
        ImageDraw.Draw(eau).polygon(list(zip(i.tolist(), j.tolist())), fill=1)
        i0, j0, i1, j1 = int(i.min()) - 1, int(j.min()) - 1, int(i.max()) + 2, int(j.max()) + 2
        image = Image.new("L", (i1 - i0 + 1, j1 - j0 + 1), 0)
        ImageDraw.Draw(image).polygon(list(zip((i - i0).tolist(), (j - j0).tolist())), fill=1)
        m = np.asarray(image, bool)
        z[j0:j1 + 1, i0:i1 + 1][m] = niveau
    eau = np.asarray(eau, bool)

    terre = ~mer
    fond = z - ndimage.minimum_filter(np.where(mer, 0, z), 9)
    releve = denivelee(z, mer)
    connues = rivieres_connues()
    dire(len(connues), "tracés connus,", sum(len(p) for _, _, p in connues), "points")
    avant, apres = [], []
    for _, _, p in connues:
        a, b = recaler(p, fond)
        avant.append(a)
        apres.append(adoucir(b, platitude(releve, b)))
    rejoindre(avant, apres)
    dire("tracés ramenés au fond des vallées")

    # Les lits connus, d'une case à la suivante : l'eau y descend sans les quitter.
    image = Image.new("L", (LARGE, HAUT), 0)
    d = ImageDraw.Draw(image)
    for p in apres:
        i, j = en_cases(p[:, 0], p[:, 1])
        d.line(list(zip(np.round(i).tolist(), np.round(j).tolist())), fill=1)
    lit = np.asarray(image, bool)
    bord = np.zeros_like(terre)
    bord[[0, -1]] = bord[:, [0, -1]] = True
    puits = terre & (z < PUITS_M) & ~ndimage.binary_dilation(mer, iterations=12)
    exutoire = ndimage.binary_dilation(mer) | bord | puits
    numero, jj, ii, distance, aval = drainer(z, terre, exutoire, lit)
    apport = ruissellement(z, rangs, cellules)[jj, ii] * 1000 / 31_557_600
    # Le chemin que l'eau de chaque case a jusqu'à la mer, où il est nul.
    loin = np.where(mer, 0.0, np.inf)
    loin[jj, ii] = distance

    def orienter(p):
        i, j = (np.clip(np.round(c).astype(int), 0, m - 1) for c, m in zip(en_cases(p[:, 0], p[:, 1]), (LARGE, HAUT)))
        d = loin[j, i]
        return (p, i, j) if d[0] >= d[-1] else (p[::-1], i[::-1], j[::-1])

    for (nom, sorte, _), p in zip(connues, apres):
        if nom in DEBITS_D_AMONT and sorte == "River":
            _, i, j = orienter(p)
            if j[0] < 40 and numero[j[0], i[0]] >= 0:
                apport[numero[j[0], i[0]]] += DEBITS_D_AMONT[nom]
    q = accumuler(distance, aval, apport)
    debit = np.zeros(terre.shape, np.float32)
    debit[jj, ii] = q
    dire("débits trouvés, jusqu'à", round(float(q.max())), "m³/s")

    # Les cours d'eau dessinés : les tracés connus, puis les affluents que le relief tient.
    cours = []
    # Un cours traverse ses lacs : l'eau du lac le couvre, et il paraît là où la carte n'en montre pas, au bout d'un lac qu'elle découpe
    # plus court, et dans les vallées que des barrages ont noyées depuis.
    for (nom, _, _), p in zip(connues, apres):
        if len(p) < 3:
            continue
        p, i, j = orienter(p)
        qs = np.array([debit[max(b - 1, 0):b + 2, max(a - 1, 0):a + 2].max() for a, b in zip(i, j)])
        cours.append({"nom": nom, "points": p, "debits": np.maximum.accumulate(np.maximum(qs, 6.0)), "connu": True})
    gros = (debit >= DEBIT_MIN) & terre & ~ndimage.binary_dilation(lit) & ~bord
    cours += affluents(gros, debit, aval, numero, jj, ii, releve, apres, lit, mer)
    dire(len(cours), "cours d'eau,", round(sum(longueurs(c["points"])[-1] for c in cours) / 1000), "km")
    return cellules, z, rangs, mer, eau, lacs, cours


def affluents(gros, debit, aval, numero, jj, ii, releve, apres, lit, mer):
    """Les cours que le relief dessine : de leur source à la rivière, au lac ou à la mer qui les reçoit."""
    from scipy.spatial import cKDTree
    n = len(jj)
    pris = gros[jj, ii]
    vers = aval
    # Pour chaque case prise, la plus grosse de ses cases d'amont : le cours principal.
    rangs = np.flatnonzero(pris)
    rangs = rangs[vers[rangs] >= 0]
    q = debit[jj, ii]
    ordre = rangs[np.argsort(q[rangs], kind="stable")]
    amont = np.full(n, -1, np.int64)
    amont[vers[ordre]] = ordre                    # la dernière écrite est la plus grosse
    suites = []
    for tete in rangs[(~pris[vers[rangs]]) | (amont[vers[rangs]] != rangs)]:
        chaine, k = [int(vers[tete])], int(tete)
        while k >= 0 and pris[k]:
            chaine.append(k)
            k = int(amont[k])
        suites.append(chaine[::-1])
    arbre = cKDTree(np.concatenate(apres))
    traces = np.concatenate(apres)
    sortie = []
    for chaine in sorted(suites, key=len, reverse=True):
        c = np.array(chaine)
        p = np.stack(en_metres(ii[c], jj[c]), 1).astype(float)
        if len(c) < AFFLUENT_MIN_KM or np.median(releve[jj[c], ii[c]]) < RELIEF_MIN_M:
            continue
        # Il finit sur le tracé qui le reçoit, s'il y en a un tout près.
        e, r = arbre.query(p[-1], distance_upper_bound=2600)
        if math.isfinite(e):
            p[-1] = traces[r]
        l = lisser(p, 4)
        l = onduler(adoucir(l, platitude(releve, l)), platitude(releve, l))
        sortie.append({"nom": "", "points": l, "debits": np.maximum.accumulate(q[c].astype(float)), "connu": False, "chaine": c})
    return sortie


def descendre(h, part=0.3):
    """Le lit d'un cours au fil du terrain `h` : la suite qui ne remonte jamais et qui le suit de plus près. Là où le terrain
    remonte, le lit prend, sur tout le passage, la hauteur que cette part de ses points n'atteint pas : un seul creux du
    relevé n'enterre pas tout ce qui le suit, une seule bosse ne barre pas la vallée."""
    paliers = []
    for v in h.tolist():
        paliers.append((v, [v]))
        while len(paliers) > 1 and paliers[-2][0] < paliers[-1][0]:
            _, b = paliers.pop()
            _, a = paliers.pop()
            a = sorted(a + b)
            paliers.append((a[int(part * (len(a) - 1))], a))
    return np.concatenate([np.full(len(l), v) for v, l in paliers])


def creuser(z, cours, lacs_poses, mer):
    """Creuse le lit de chaque cours : il descend toujours, de sa source à sa fin, et ses rives remontent vers le terrain,
    raides dans une vallée, en pente douce sur trois kilomètres en plaine."""
    a = z.copy()
    releve = denivelee(z, mer)
    for c in sorted(cours, key=lambda c: -c["debits"][-1]):
        p = repartir(c["points"], PAS / 2)
        lit = descendre(lire(z, p))
        c["lit"] = lit
        i, j = en_cases(p[:, 0], p[:, 1])
        i0, j0 = np.floor(i).astype(int), np.floor(j).astype(int)
        plat = platitude(releve, p)
        pente, portee = 26 * (1 + np.maximum(lit, 0) / 250) * (1 - plat) + 4 * plat, 1.8 + 1.7 * plat
        for dj in range(-3, 5):
            for di in range(-3, 5):
                b, k = np.clip(j0 + dj, 0, HAUT - 1), np.clip(i0 + di, 0, LARGE - 1)
                e = np.hypot(k - i, b - j)
                np.minimum.at(a, (b, k), np.where(e < portee, lit + 6 * (1 - 0.6 * plat) + pente * np.maximum(e - 0.35, 0) ** 2, 9e9).astype(np.float32))
    return np.where(lacs_poses, z, a)


# ---------- Les sorties ----------

ENTETE = b"FRG1"
RACINE = 16.0       # une altitude h est écrite round(RACINE · √h) : un quart de mètre au ras de l'eau, 8 m au mont Blanc


def ecrire_le_relief(z, mer, chemin):
    """Le relief, une altitude par km : chaque ligne en écarts à ce que ses voisines annoncent, puis compressée."""
    h = np.where(mer, 0, np.maximum(z, 1.0))
    q = np.round(RACINE * np.sqrt(np.maximum(h, 0))).astype(np.int32)
    prevu = np.zeros_like(q)
    prevu[1:, 1:] = q[1:, :-1] + q[:-1, 1:] - q[:-1, :-1]
    prevu[0, 1:], prevu[1:, 0] = q[0, :-1], q[:-1, 0]
    e = q - prevu
    e = np.where(e >= 0, 2 * e, -2 * e - 1).astype(np.uint16)
    corps = (e & 255).astype(np.uint8).tobytes() + (e >> 8).astype(np.uint8).tobytes()
    z_ = zlib.compressobj(9, zlib.DEFLATED, -15)
    paquet = z_.compress(corps) + z_.flush()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(ENTETE + struct.pack("<iiiiif", LARGE, HAUT, X0, Y0, PAS, RACINE) + paquet)
    return len(paquet)


def ecrire_les_eaux(cours, lacs, rangs, chemin):
    """Les cours d'eau et les lacs, en décamètres entiers : `points` suit la ligne, x puis y ; `largeurs` dit celle de chaque point."""
    doc = {
        "date": "1400-01-01", "projection": "EPSG:3035", "metres_par_unite": 10, "unite": "points en décamètres, largeurs en décamètres dessinés, niveaux en mètres",
        "fidelite": "Niveau 1 : les fleuves, les rivières et les lacs d'aujourd'hui, justes à un ou deux kilomètres près ; les retenues modernes n'y sont pas. Les affluents sans nom "
                    "sont ceux que le relief dessine. Niveau 2 : la largeur dessinée suit un débit plausible, jamais mesuré ; les bras et les méandres de 1400 ne sont pas connus.",
        "sources": [
            "Natural Earth 1:10 000 000, domaine public : ne_10m_rivers_europe, ne_10m_rivers_lake_centerlines, ne_10m_lakes, ne_10m_lakes_europe (https://www.naturalearthdata.com/downloads/10m-physical-vectors/)",
            "Terrain Tiles, zoom 7 : SRTM et ETOPO1, domaine public (https://registry.opendata.aws/terrain-tiles/)"],
        "produite_par": "3d/local3d/carte/fabriquer.py", "cours": [], "lacs": []}
    for c in cours:
        largeurs = np.interp(np.linspace(0, 1, len(c["points"])), np.linspace(0, 1, len(c["debits"])), largeur_km(c["debits"]))
        p = np.concatenate([c["points"], largeurs[:, None] * 1000], 1)
        g = simplifier(p, TOLERANCE_M)
        un = {"points": np.round(p[g, :2] / 10).astype(int).ravel().tolist(), "largeurs": np.round(p[g, 2] / 10).astype(int).tolist()}
        if c["nom"]:
            un["nom"] = c["nom"]
        doc["cours"].append(un)
    for nom, p, niveau, _ in sorted(lacs, key=lambda l: -l[3]):
        p = p[simplifier(p, 60.0)]
        un = {"niveau": round(niveau), "points": np.round(p[:-1] / 10).astype(int).ravel().tolist()}
        if nom:
            un["nom"] = nom
        doc["lacs"].append(un)
    chemin.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


def planche(z, cours, lacs, chemin, x0=3_830_000, y0=2_300_000, x1=4_380_000, y1=2_700_000, k=3):
    """Une région ombrée, avec ses eaux, nord en haut : pour juger à l'œil que chaque rivière est dans sa vallée."""
    (i0, j0), (i1, j1) = (tuple(int(v) for v in en_cases(x, y)) for x, y in ((x0, y0), (x1, y1)))
    a = ndimage.zoom(z[j0:j1, i0:i1], k, order=3)
    gy, gx = np.gradient(a, 1000 / k)
    n = np.stack([-gx * 2.7, -gy * 2.7, np.ones_like(a)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    o = np.clip(n @ np.array([-0.5145, 0.5145, 0.686]), 0, 1)
    c = np.stack([o * (150 + np.clip(a, 0, 2000) / 25), o * (165 + np.clip(a, 0, 2000) / 40), o * (120 + np.clip(a, 0, 3000) / 25)], -1)
    im = Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)[::-1])
    d = ImageDraw.Draw(im)

    def ecran(p):
        return [((x - x0) / 1000 * k, (y1 - y) / 1000 * k) for x, y in p[:, :2]]
    for _, p, _, _ in lacs:
        d.polygon(ecran(p), fill=(60, 105, 150))
    for c in cours:
        w = largeur_km(c["debits"])
        for q, (a, b) in enumerate(zip(ecran(c["points"]), ecran(c["points"])[1:])):
            d.line([a, b], fill=(40, 90, 150) if c["connu"] else (70, 130, 170), width=max(1, round(float(w[min(q, len(w) - 1)]) * k)))
    im.save(chemin)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--planche")
    a = a.parse_args()
    cellules, z, rangs, mer, eau, lacs, cours = fabriquer()
    creusee = creuser(z, cours, eau, mer)
    dire("lits creusés")
    if a.planche:
        planche(creusee, cours, lacs, a.planche)
    poids = ecrire_le_relief(creusee, mer, RELIEF)
    ecrire_les_eaux(cours, lacs, rangs, EAUX)
    dire("relief :", round(poids / 1e6, 2), "Mo ; eaux :", round(EAUX.stat().st_size / 1e6, 2), "Mo")


if __name__ == "__main__":
    main()
