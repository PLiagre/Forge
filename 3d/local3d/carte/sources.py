"""Les sources publiques de la carte : les tuiles d'altitude et les couches d'eau, prises une fois et gardées hors de git.

    py 3d/local3d/carte/sources.py      télécharge ce qui manque au cache

Deux sources, du domaine public, nommées dans `docs/NOTICE.md` :

- « Terrain Tiles » au zoom 7 : un point tous les 860 m à 45° de latitude, l'altitude codée dans la couleur ;
- Natural Earth au 1:10 000 000 : les cours d'eau et les lacs.

Le cache est `sorties/cache/`, que git ignore. `fabriquer.py`, qui en tire le relief et les eaux, ne lit que lui et la
carte figée du jeu.
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import math
from pathlib import Path
import struct
import sys
import urllib.request
import zipfile

import numpy as np
from PIL import Image

ICI = Path(__file__).resolve().parent
DEPOT = ICI.parents[2]
CACHE = ICI / "sorties" / "cache"
TUILES = CACHE / "tuiles"
COUCHES = CACHE / "natural-earth"
CARTE = DEPOT / "jeu" / "data" / "world-1400.json"

ZOOM = 7
COTE_DE_TUILE = 256
MARGE_M = 60_000                    # les tuiles prises autour des terres de la carte
URL_DES_TUILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
URL_DES_COUCHES = "https://naturalearth.s3.amazonaws.com/10m_physical/{nom}.zip"
NOMS_DES_COUCHES = ("ne_10m_rivers_europe", "ne_10m_rivers_lake_centerlines", "ne_10m_lakes", "ne_10m_lakes_europe")
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; python-urllib)"}

sys.path.insert(0, str(DEPOT / "jeu"))
from sim.projection import (  # noqa: E402
    APLATISSEMENT_GRS80, DEMI_GRAND_AXE_GRS80_M, FAUSSE_ABSCISSE_M, FAUSSE_ORDONNEE_M,
    LATITUDE_ORIGINE_DEGRES, LONGITUDE_ORIGINE_DEGRES, deprojeter_epsg3035, projeter_epsg3035)


# ---------- La projection de la carte, par tableaux ----------

_E2 = APLATISSEMENT_GRS80 * (2 - APLATISSEMENT_GRS80)
_E = math.sqrt(_E2)


def _q(phi):
    s = np.sin(phi)
    return (1 - _E2) * (s / (1 - _E2 * s * s) - np.log((1 - _E * s) / (1 + _E * s)) / (2 * _E))


_PHI0 = math.radians(LATITUDE_ORIGINE_DEGRES)
_QP = float(_q(np.array(math.pi / 2)))
_BETA0 = math.asin(float(_q(np.array(_PHI0))) / _QP)
_RAYON = DEMI_GRAND_AXE_GRS80_M * math.sqrt(_QP / 2)
_D = DEMI_GRAND_AXE_GRS80_M * math.cos(_PHI0) / math.sqrt(1 - _E2 * math.sin(_PHI0) ** 2) / (_RAYON * math.cos(_BETA0))
_SERIE = (_E2 / 3 + 31 * _E2 ** 2 / 180 + 517 * _E2 ** 3 / 5040, 23 * _E2 ** 2 / 360 + 251 * _E2 ** 3 / 3780, 761 * _E2 ** 3 / 45360)


def en_metres(lat, lon):
    """(latitude, longitude) en degrés → (x, y) EPSG:3035, en mètres : la règle de `sim.projection`, par tableaux."""
    beta, d = np.arcsin(_q(np.radians(lat)) / _QP), np.radians(np.asarray(lon) - LONGITUDE_ORIGINE_DEGRES)
    b = _RAYON * np.sqrt(2 / (1 + math.sin(_BETA0) * np.sin(beta) + math.cos(_BETA0) * np.cos(beta) * np.cos(d)))
    return (FAUSSE_ABSCISSE_M + b * _D * np.cos(beta) * np.sin(d),
            FAUSSE_ORDONNEE_M + b / _D * (math.cos(_BETA0) * np.sin(beta) - math.sin(_BETA0) * np.cos(beta) * np.cos(d)))


def en_degres(x, y):
    """(x, y) EPSG:3035 en mètres → (latitude, longitude) en degrés."""
    dx, dy = (np.asarray(x) - FAUSSE_ABSCISSE_M) / _D, (np.asarray(y) - FAUSSE_ORDONNEE_M) * _D
    rho = np.maximum(np.hypot(dx, dy), 1e-9)
    c = 2 * np.arcsin(np.clip(rho / (2 * _RAYON), -1, 1))
    beta = np.arcsin(np.cos(c) * math.sin(_BETA0) + dy * np.sin(c) * math.cos(_BETA0) / rho)
    lon = np.arctan2(dx * np.sin(c), rho * math.cos(_BETA0) * np.cos(c) - dy * math.sin(_BETA0) * np.sin(c))
    phi = beta + _SERIE[0] * np.sin(2 * beta) + _SERIE[1] * np.sin(4 * beta) + _SERIE[2] * np.sin(6 * beta)
    return np.degrees(phi), LONGITUDE_ORIGINE_DEGRES + np.degrees(lon)


def pixel_de_tuile(lat, lon):
    """(latitude, longitude) → le point, en pixels, de la mosaïque du monde entier au zoom des tuiles."""
    n = COTE_DE_TUILE * 2 ** ZOOM
    return ((np.asarray(lon) + 180) / 360 * n, (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * n)


# ---------- La carte figée ----------

def cellules():
    return json.loads(CARTE.read_text(encoding="utf-8"))["cellules"]


def polygones(geometrie):
    """Les polygones d'une cellule : chacun une liste d'anneaux, le contour puis ses trous."""
    return geometrie["coordinates"] if geometrie["type"] == "MultiPolygon" else [geometrie["coordinates"]]


def tuiles_de_la_carte():
    """Les tuiles qui couvrent chaque morceau de terre de la carte, avec sa marge."""
    prises = set()
    for cellule in cellules():
        for polygone in polygones(cellule["geometry"]):
            xs, ys = [p[0] for p in polygone[0]], [p[1] for p in polygone[0]]
            x0, x1, y0, y1 = min(xs) - MARGE_M, max(xs) + MARGE_M, min(ys) - MARGE_M, max(ys) + MARGE_M
            for i in range(nx := int((x1 - x0) / 30_000) + 2):
                for j in range(ny := int((y1 - y0) / 30_000) + 2):
                    lat, lon = deprojeter_epsg3035(x0 + (x1 - x0) * i / (nx - 1), y0 + (y1 - y0) * j / (ny - 1))
                    u, v = pixel_de_tuile(lat, lon)
                    prises.add((int(u // COTE_DE_TUILE), int(v // COTE_DE_TUILE)))
    return sorted(prises)


# ---------- Les téléchargements ----------

def _prendre(url, chemin):
    if not chemin.exists():
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=90) as r:
            corps = r.read()
        chemin.parent.mkdir(parents=True, exist_ok=True)
        provisoire = chemin.with_suffix(chemin.suffix + ".part")
        provisoire.write_bytes(corps)
        provisoire.replace(chemin)
    return chemin


def tuile(x, y):
    """Les altitudes d'une tuile, en mètres."""
    chemin = _prendre(URL_DES_TUILES.format(z=ZOOM, x=x, y=y), TUILES / f"{ZOOM}_{x}_{y}.png")
    a = np.asarray(Image.open(chemin).convert("RGB"), np.float32)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


def mosaique():
    """Toutes les tuiles de la carte, posées côte à côte : (altitudes en mètres, abscisse et ordonnée du coin, en pixels). NaN sans tuile."""
    prises = tuiles_de_la_carte()
    x0, x1, y0, y1 = min(x for x, _ in prises), max(x for x, _ in prises), min(y for _, y in prises), max(y for _, y in prises)
    c = COTE_DE_TUILE
    a = np.full(((y1 - y0 + 1) * c, (x1 - x0 + 1) * c), np.nan, np.float32)
    with cf.ThreadPoolExecutor(8) as executeur:
        for (x, y), t in zip(prises, executeur.map(lambda q: tuile(*q), prises)):
            a[(y - y0) * c:(y - y0 + 1) * c, (x - x0) * c:(x - x0 + 1) * c] = t
    return a, x0 * c, y0 * c


# ---------- Les couches de Natural Earth ----------

def couche(nom):
    """Les objets d'une couche : [(champs, [lignes ou anneaux de (longitude, latitude)])]."""
    chemin = _prendre(URL_DES_COUCHES.format(nom=nom), COUCHES / f"{nom}.zip")
    with zipfile.ZipFile(chemin) as z:
        shp, dbf = z.read(f"{nom}.shp"), z.read(f"{nom}.dbf")
    formes, i = [], 100
    while i < len(shp):
        longueur = struct.unpack(">i", shp[i + 4:i + 8])[0] * 2
        c = shp[i + 8:i + 8 + longueur]
        i += 8 + longueur
        genre = struct.unpack("<i", c[:4])[0]
        if genre == 0:
            formes.append([])
            continue
        parts, points = struct.unpack("<ii", c[36:44])
        debuts = list(struct.unpack(f"<{parts}i", c[44:44 + 4 * parts])) + [points]
        p = np.frombuffer(c, "<f8", 2 * points, 44 + 4 * parts).reshape(-1, 2)
        formes.append([p[a:b].copy() for a, b in zip(debuts, debuts[1:])])
    nombre, entete, largeur = struct.unpack("<IHH", dbf[4:12])
    champs, k = [], 32
    while dbf[k] != 0x0D:
        champs.append((dbf[k:k + 11].split(b"\0")[0].decode("ascii"), dbf[k + 16]))
        k += 32
    lignes = []
    for r in range(nombre):
        d = entete + r * largeur + 1
        ligne = {}
        for champ, taille in champs:
            ligne[champ.lower()] = dbf[d:d + taille].decode("utf-8", "replace").strip("\0 ")
            d += taille
        lignes.append(ligne)
    assert len(lignes) == len(formes), f"{nom} : {len(formes)} formes pour {len(lignes)} lignes"
    return list(zip(lignes, formes))


def main():
    prises = tuiles_de_la_carte()
    print(len(prises), "tuiles au zoom", ZOOM)
    with cf.ThreadPoolExecutor(8) as executeur:
        list(executeur.map(lambda q: _prendre(URL_DES_TUILES.format(z=ZOOM, x=q[0], y=q[1]), TUILES / f"{ZOOM}_{q[0]}_{q[1]}.png"), prises))
    print(sum(f.stat().st_size for f in TUILES.glob("*.png")) / 1e6, "Mo de tuiles")
    for nom in NOMS_DES_COUCHES:
        objets = couche(nom)
        print(nom, ":", len(objets), "objets ;", (COUCHES / f"{nom}.zip").stat().st_size / 1e6, "Mo ; champs", list(objets[0][0])[:12])
    # La projection par tableaux est celle du jeu.
    lat, lon = np.array([45.27, 60.5, 30.1, 64.0]), np.array([5.88, 18.0, 31.2, -21.0])
    for k, (la, lo) in enumerate(zip(lat, lon)):
        x, y = projeter_epsg3035(float(la), float(lo))
        X, Y = en_metres(lat, lon)
        la2, lo2 = en_degres(X, Y)
        assert abs(X[k] - x) < 0.01 and abs(Y[k] - y) < 0.01 and abs(la2[k] - la) < 1e-7 and abs(lo2[k] - lo) < 1e-7


if __name__ == "__main__":
    main()
