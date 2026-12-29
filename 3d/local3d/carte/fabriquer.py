"""Le vrai relief et les vraies eaux de la carte de 1400, tirés une fois des sources publiques et figés.

    py 3d/local3d/carte/fabriquer.py                      écrit le relief (Unity) et les eaux (jeu/data)
    py 3d/local3d/carte/fabriquer.py --planche <image>    dessine en plus la Savoie et ses voisins, ombrés, avec leurs eaux

Deux sorties :

- `3d/unity/Assets/ForgeLocal3D/Pont/Resources/Forge/relief.bytes` : une altitude par kilomètre, en EPSG:3035. C'est une
  image : aucune règle de `jeu/sim/` ne la lit, et la classe de relief de chaque cellule reste celle de la carte figée ;
- `jeu/data/eaux-1400.json` : les cours d'eau, de la source à la mer, et les lacs que la carte figée ne découpe pas.

Le relief vient des tuiles d'altitude ; les fleuves et les rivières connus, de Natural Earth. Leurs tracés, justes à un ou
deux kilomètres près, sont ramenés au fond de leur vallée (`recaler`) et tissés en un réseau où l'eau va toujours à la mer
(`reseau.py`). Les affluents que Natural Earth ne dessine pas se lisent dans le relief : l'eau de pluie y descend, et un cours
assez gros pour compter se dessine là où des versants le tiennent. En plaine, rien ne dit où passe un ruisseau : il n'est pas
dessiné. Chaque lit est creusé pour descendre toujours. Les retenues modernes sont écartées ; le cours d'un fleuve est celui
d'aujourd'hui (niveau 1).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys
import zlib

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree

from grille import (HAUT, LARGE, PAS, RELIEF_MIN_M, X0, Y0, adoucir, denivelee, dire, en_cases, en_metres, lire, lisser, longueurs,
                    onduler, platitude, repartir, simplifier)
from reseau import Eaux, Reseau
import sources

RELIEF = sources.DEPOT / "3d" / "unity" / "Assets" / "ForgeLocal3D" / "Pont" / "Resources" / "Forge" / "relief.bytes"
EAUX = sources.DEPOT / "jeu" / "data" / "eaux-1400.json"

MER_MIN_KM2 = 2000              # une eau plus petite est un lac
PUITS_M, PUITS_MIN_KM2, PUITS_Y_MAX = -5.0, 200, 1_450_000   # au sud de cette ligne, une terre aussi basse et aussi large garde ses eaux
MAREE_M, LAGUNE_MIN_KM2 = 1.0, 12   # une eau aussi basse, ouverte sur la mer et aussi large est une lagune
# Ce que le relevé a de faux : un point qui dépasse ses huit voisins d'autant, et de tout leur écart en plus ; un creux fermé plus profond
# que cela sous tout ce qu'il y a à cinq kilomètres, une mine à ciel ouvert le plus souvent ; et une colline qui n'existe pas.
AIGUILLE_M, CREUX_M = 100.0, 20.0
FAUSSES_COLLINES = ((45.27, 0.19),)     # latitude, longitude

# Le recalage d'un tracé connu : un point par kilomètre, qui peut glisser de côté jusqu'à ECART_KM, par demi-kilomètre.
ECART_KM, PAS_LATERAL_KM = 3.0, 0.5
DEBIT_MIN = 14.0                # m³/s : un affluent plus petit ne se dessine pas
DEBIT_DES_CONNUS = 6.0          # m³/s : la source d'un cours connu se dessine comme s'il en portait au moins autant
AFFLUENT_MIN_KM = 14            # un affluent plus court ne se dessine pas
RECU_M = 2600.0                 # un affluent finit sur le cours connu qui passe aussi près de sa fin
DEBITS_D_AMONT = {"Nil": 2800.0}    # m³/s : ce qu'un fleuve apporte déjà en entrant sur la carte
PLUIE_MAX_MM = 900.0            # la pluie d'un fjord ne vaut pas pour l'autre versant : celle du voisinage ne compte pas plus
TOLERANCE_M = 110.0             # la ligne simplifiée ne s'écarte pas plus de la ligne lissée
LAC_MIN_KM2 = 12.0

# Ce que Natural Earth nomme mal, et les tracés qui changent de nom en chemin : la latitude et la longitude du confluent, le nom d'après.
NOMS = {"Sâne": "Saône", "Rosetta Branch": "Rosette"}
NOMS_D_AVAL = {"Arc": (45.55, 6.24, "Isère"), "Treska": (42.0, 21.35, "Vardar")}
NOMS_DU_SUD = {"Vorma": (4_117_000, "Glomma")}      # un tracé de ce nom qui descend au sud de cette ordonnée est un autre cours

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

# ---------- La grille ----------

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


def combler(z):
    """Le relief sans ses creux fermés : ce qui est bien plus bas que tout ce qui l'entoure à cinq kilomètres monte jusque-là."""
    dj, di = np.mgrid[-6:7, -6:7]
    loin = np.hypot(di, dj)
    seuil = ndimage.minimum_filter(z, footprint=(loin >= 4) & (loin <= 6.5))
    return np.where((z < seuil - CREUX_M) & (seuil > 0), seuil, z)


def altitudes():
    """Les altitudes de la grille, en mètres, et les terres dont on n'a pas le relevé. Sous une tuile qui manque, ce qu'il y a est ce
    que montre le relevé le plus proche : la mer, ou une terre inconnue, qui en garde la hauteur."""
    a, u0, v0 = sources.mosaique()
    a = np.where(np.isnan(a), a, nettoyer(np.nan_to_num(a, nan=-50.0), u0, v0))
    z = np.empty((HAUT, LARGE), np.float32)
    x = X0 + (np.arange(LARGE) + 0.5) * PAS
    for j0 in range(0, HAUT, 512):
        y = Y0 + (np.arange(j0, min(j0 + 512, HAUT)) + 0.5) * PAS
        lat, lon = sources.en_degres(*np.meshgrid(x, y))
        u, v = sources.pixel_de_tuile(lat, lon)
        z[j0:j0 + 512] = ndimage.map_coordinates(a, [v - v0 - 0.5, u - u0 - 0.5], order=1, mode="constant", cval=np.nan)
    absente = np.isnan(z)
    vj, vi = ndimage.distance_transform_edt(absente, return_distances=False, return_indices=True)
    proche = z[vj, vi]
    return combler(np.where(absente & (proche <= 0.5), -50, proche)), absente & (proche > 0.5)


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


# ---------- Les tracés connus ----------

def rivieres_connues():
    """Les lignes de Natural Earth sur la grille, sans les canaux : (nom français, points en mètres)."""
    lignes = []
    for couche in ("ne_10m_rivers_lake_centerlines", "ne_10m_rivers_europe"):
        for champs, parts in sources.couche(couche):
            noms = [champs[k] or "" for k in ("name_fr", "name", "name_en")]
            if champs["featurecla"] == "Canal" or "canal" in " ".join(noms).lower():
                continue
            nom = noms[0] or noms[1]
            nom = NOMS.get(nom, nom)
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
                        lignes += renommer(nom, p[a:b])
    return lignes


def renommer(nom, p):
    """Un tracé que la source garde sous le nom de son affluent se coupe au confluent."""
    if nom in NOMS_DU_SUD and p[:, 1].min() < NOMS_DU_SUD[nom][0]:
        return [(NOMS_DU_SUD[nom][1], p)]
    if nom not in NOMS_D_AVAL:
        return [(nom, p)]
    lat, lon, apres = NOMS_D_AVAL[nom]
    d = np.hypot(*(p - np.stack(sources.en_metres(np.array([lat]), np.array([lon])), 1)).T)
    k = int(np.argmin(d))
    if not 0 < k < len(p) - 1:
        return [(nom, p)]
    return [(nom, p[:k + 1]), (apres, p[k:])]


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
                lacs.append((champs["name_fr"] or champs["name"], p, niveau, -aire))
    return lacs


# ---------- Les pluies ----------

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
    # Il pleut plus sur une montagne que sur la plaine d'à côté ; un haut plateau, lui, n'en reçoit que la moitié.
    haut = np.clip(z, 0, 3000)
    haut = haut - 0.5 * ndimage.uniform_filter(haut, 161)
    p = np.minimum(ndimage.uniform_filter(p[proche[0], proche[1]], 81), PLUIE_MAX_MM) * np.clip(1 + haut / 1800, 0.4, 3)
    lat, _ = sources.en_degres(*np.meshgrid(X0 + (np.arange(0, LARGE, 20) + 0.5) * PAS, Y0 + (np.arange(0, HAUT, 20) + 0.5) * PAS))
    lat = ndimage.zoom(lat, 20, order=1)[:HAUT, :LARGE]
    t = np.maximum(42.5 - 0.6 * lat - 0.0065 * np.maximum(z, 0), -5)
    soif = np.maximum(300 + 25 * t + 0.05 * t ** 3, 120)      # la formule de Turc : l'évaporation d'une année moyenne
    return np.maximum(p - p / np.sqrt(0.9 + (p / soif) ** 2), 0.0).astype(np.float32)


# ---------- La fabrique ----------

def largeur_km(q):
    """La largeur dessinée d'un cours d'eau d'après son débit : lisible de près, jamais à l'échelle."""
    return 0.075 * np.maximum(q, 1.0) ** 0.38


def assez_grandes(masque, km2):
    """Les parties d'un masque qui couvrent au moins tant de km²."""
    morceaux, _ = ndimage.label(masque)
    tailles = np.bincount(morceaux.ravel())
    tailles[0] = 0
    return (tailles >= km2)[morceaux]


def eaux_de_la_carte(z, rangs, inconnue):
    """La mer, les lagunes et les estuaires que la carte figée ne découpe pas, les terres sous la mer qui gardent leurs eaux, les lacs
    qu'elle découpe et ceux de Natural Earth. Pose `z` à plat sur les lacs, et ne laisse aucun fond de fjord sous la mer."""
    mer = assez_grandes((rangs == 0) & (z <= 0.5) & ~inconnue, MER_MIN_KM2)
    # Les lacs découpés par la carte figée : les eaux que les cellules enferment.
    autres, _ = ndimage.label((rangs == 0) & ~mer & ~inconnue)
    decoupes = np.zeros_like(mer)
    for k, tranche in enumerate(ndimage.find_objects(autres), start=1):
        j, i = tranche
        m = autres[tranche] == k
        large = ndimage.binary_dilation(np.pad(m, 1)) & ~np.pad(m, 1)
        j0, i0 = max(j.start - 1, 0), max(i.start - 1, 0)
        autour = mer[j0:j.stop + 1, i0:i.stop + 1]
        if m.sum() > 15 and m.sum() < 30_000 and j.start > 0 and i.start > 0 and j.stop < HAUT and i.stop < LARGE and not (large & autour[:large.shape[0], :large.shape[1]]).any():
            z[tranche][m] = np.percentile(z[tranche][m], 30)
            decoupes[tranche] |= m
    lacs = lacs_connus(z, rangs)
    poses = np.zeros_like(mer)
    for _, p, niveau, _ in lacs:
        i, j = en_cases(p[:, 0], p[:, 1])
        i0, j0, i1, j1 = int(i.min()) - 1, int(j.min()) - 1, int(i.max()) + 2, int(j.max()) + 2
        image = Image.new("L", (i1 - i0 + 1, j1 - j0 + 1), 0)
        ImageDraw.Draw(image).polygon(list(zip((i - i0).tolist(), (j - j0).tolist())), fill=1)
        m = np.asarray(image, bool)
        z[j0:j1 + 1, i0:i1 + 1][m] = niveau
        poses[j0:j1 + 1, i0:i1 + 1] |= m
    # Ce que la marée atteint : une terre plus basse que la mer et coupée d'elle garde ses eaux, dans le pays où l'air les reprend.
    marees, _ = ndimage.label(z <= MAREE_M, np.ones((3, 3)))
    ouvertes = np.zeros(marees.max() + 1, bool)
    ouvertes[np.unique(marees[mer & (z <= MAREE_M)])] = True
    ouvertes[0] = False
    puits = ~mer & (z < PUITS_M) & ~ouvertes[marees]
    puits[int((PUITS_Y_MAX - Y0) / PAS):] = False
    puits = assez_grandes(puits, PUITS_MIN_KM2)
    lagunes = assez_grandes((rangs == 0) & ~mer & (z <= MAREE_M) & ouvertes[marees], LAGUNE_MIN_KM2)
    np.maximum(z, 0, out=z, where=~mer & ~puits)
    return mer, lagunes, puits, lacs, poses, decoupes | poses


def fabriquer():
    cellules = sources.cellules()
    z, inconnue = altitudes()
    dire("altitudes lues, de", round(float(z.min())), "à", round(float(z.max())), "m")
    rangs = rang_des_cellules(cellules)
    mer, lagunes, puits, lacs, poses, sous_un_lac = eaux_de_la_carte(z, rangs, inconnue)
    dire(len(lacs), "lacs que la carte figée ne découpe pas")

    fond = z - ndimage.minimum_filter(np.where(mer, 0, z), 9)
    releve = denivelee(z, mer)
    connues = []
    for nom, p in rivieres_connues():
        avant, apres = recaler(p, fond)
        connues.append((nom, avant, adoucir(apres, platitude(releve, apres))))
    dire(len(connues), "tracés connus ramenés au fond des vallées,", sum(len(a) for _, a, _ in connues), "points")

    eaux = Eaux(z, mer, inconnue, lagunes, puits, sous_un_lac)
    reseau = Reseau(connues, eaux)
    venues = {b.de: DEBITS_D_AMONT[b.nom] for b in reseau.brins if b.nom in DEBITS_D_AMONT and b.points[0][1] < Y0 + 40 * PAS}
    debit = reseau.verser(ruissellement(z, rangs, cellules) * 1000 / 31_557_600, venues)
    dire("débits trouvés, jusqu'à", round(max(float(b.debits[-1]) for b in reseau.brins)), "m³/s")

    # Un cours traverse ses lacs : l'eau du lac le couvre, et il paraît là où la carte n'en montre pas, au bout d'un lac qu'elle découpe
    # plus court, et dans les vallées que des barrages ont noyées depuis.
    cours = [{"nom": nom, "points": p, "debits": np.maximum(q, DEBIT_DES_CONNUS), "connu": True} for nom, p, q, _, _ in reseau.cours() if len(p) >= 3]
    perdus = sorted({nom or "sans nom" for nom, _, _, _, vers in reseau.cours() if reseau.ferme(vers, eaux)})
    if perdus:
        dire("finissent en pleine terre :", ", ".join(perdus))
    cours += affluents(debit, reseau, eaux)
    dire(len(cours), "cours d'eau,", round(sum(longueurs(c["points"])[-1] for c in cours) / 1000), "km")
    return z, mer, poses, lacs, cours


def affluents(debit, reseau, eaux):
    """Les cours que le relief dessine : de leur source à la rivière, au lac ou à la mer qui les reçoit."""
    jj, ii, aval = reseau.jj, reseau.ii, reseau.aval
    q = debit[jj, ii]
    pris = (q >= DEBIT_MIN) & ~ndimage.binary_dilation(reseau.qui >= 0)[jj, ii] & ~eaux.hors[jj, ii]
    # Pour chaque case prise, la plus grosse de ses cases d'amont : le cours principal.
    rangs = np.flatnonzero(pris)
    rangs = rangs[aval[rangs] >= 0]
    ordre = rangs[np.argsort(q[rangs], kind="stable")]
    amont = np.full(len(jj), -1, np.int64)
    amont[aval[ordre]] = ordre                    # la dernière écrite est la plus grosse
    suites = []
    for tete in rangs[(~pris[aval[rangs]]) | (amont[aval[rangs]] != rangs)]:
        chaine, k = [int(aval[tete])], int(tete)
        while k >= 0 and pris[k]:
            chaine.append(k)
            k = int(amont[k])
        suites.append(chaine[::-1])
    traces = np.concatenate([b.points for b in reseau.brins])
    arbre = cKDTree(traces)
    gardees = []
    for chaine in sorted(suites, key=len, reverse=True):
        c = np.array(chaine)
        if len(c) < AFFLUENT_MIN_KM or np.median(eaux.releve[jj[c], ii[c]]) < RELIEF_MIN_M:
            continue
        p = np.stack(en_metres(ii[c], jj[c]), 1).astype(float)
        e, r = arbre.query(p[-1], distance_upper_bound=RECU_M)
        if math.isfinite(e):
            p[-1] = traces[r]
        gardees.append((c, p, math.isfinite(e)))
    # Un affluent que rien ne reçoit, parce que la suite de son cours ne se dessine pas, ne se dessine pas non plus.
    issues = (eaux.finies | ndimage.binary_dilation(eaux.hors))[jj, ii]
    while True:
        prises = np.zeros(len(jj), bool)
        for c, _, _ in gardees:
            prises[c[:-1]] = True
        restent = [g for g in gardees if g[2] or issues[g[0][-1]] or prises[g[0][-1]]]
        if len(restent) == len(gardees):
            break
        gardees = restent
    sortie = []
    for c, p, _ in gardees:
        l = lisser(p, 4)
        l = onduler(adoucir(l, platitude(eaux.releve, l)), platitude(eaux.releve, l))
        sortie.append({"nom": "", "points": l, "debits": np.maximum.accumulate(q[c].astype(float)), "connu": False})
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


def nom_propre(nom):
    """Le nom qui se sert : sans la parenthèse de la source, et aucun là où elle ne fait que supposer."""
    nom = nom.split(" (")[0].strip()
    return "" if "?" in nom or " near " in nom else nom


def ecrire_les_eaux(cours, lacs, chemin):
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
        if nom_propre(c["nom"]):
            un["nom"] = nom_propre(c["nom"])
        doc["cours"].append(un)
    for nom, p, niveau, _ in sorted(lacs, key=lambda l: -l[3]):
        p = p[simplifier(p, 60.0)]
        un = {"niveau": round(niveau), "points": np.round(p[:-1] / 10).astype(int).ravel().tolist()}
        if nom_propre(nom or ""):
            un["nom"] = nom_propre(nom)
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
    z, mer, poses, lacs, cours = fabriquer()
    creusee = creuser(z, cours, poses, mer)
    dire("lits creusés")
    if a.planche:
        planche(creusee, cours, lacs, a.planche)
    poids = ecrire_le_relief(creusee, mer, RELIEF)
    ecrire_les_eaux(cours, lacs, EAUX)
    dire("relief :", round(poids / 1e6, 2), "Mo ; eaux :", round(EAUX.stat().st_size / 1e6, 2), "Mo")


if __name__ == "__main__":
    main()
