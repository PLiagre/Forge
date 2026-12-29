"""La grille de la carte et ses lignes : une case par kilomètre carré, un point par kilomètre de cours d'eau.

`fabriquer.py` y lit le relief et y creuse les lits ; `reseau.py` y suit l'eau d'une case à l'autre. Les places sont des mètres
EPSG:3035 ; la case (0, 0) est au sud-ouest.
"""

from __future__ import annotations

import math
import time

import numpy as np
from scipy import ndimage
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

# Un point au centre de chaque kilomètre carré, de l'ouest vers l'est puis du sud vers le nord.
PAS, X0, Y0, LARGE, HAUT = 1000, 2_340_000, 960_000, 4420, 3580
# En plaine, où aucun versant ne tient le lit, un tracé connu s'adoucit davantage, et un affluent que le relief seul dessine, tout
# droit, prend une ondulation : sa plus grande longueur d'onde et son écart, en km.
PASSES_EN_PLAINE, ONDE_KM, ONDULATION_KM = 14, 11.0, 0.9
RELIEF_MIN_M = 90.0             # la dénivelée, à 5 km à la ronde, sous laquelle aucun versant ne tient un ruisseau
PRIX_DU_METRE = 50.0            # pour l'eau qui descend, un mètre à remonter coûte plus que tous les détours
PRIX_DU_BORD_M = 50.0           # sortir de la carte coûte autant de mètres à remonter : l'eau qui a sa mer y va

_depart = time.perf_counter()


def dire(*mots):
    print(f"[{time.perf_counter() - _depart:6.1f} s]", *mots, flush=True)


# ---------- La grille ----------

def en_cases(x, y):
    """Des mètres EPSG:3035 aux cases de la grille : une case entière par point, le centre de la première à 0."""
    return (np.asarray(x) - X0) / PAS - 0.5, (np.asarray(y) - Y0) / PAS - 0.5


def en_metres(i, j):
    return X0 + (np.asarray(i) + 0.5) * PAS, Y0 + (np.asarray(j) + 0.5) * PAS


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


VOISINS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def drainer(z, terre, exutoire, bord):
    """Pour chaque case de terre, la case où va son eau, et ce que ce chemin lui coûte : l'ordre où les lire, de l'aval vers l'amont.

    L'eau va à un exutoire (la mer, un lit, un puits) par le chemin qui remonte le moins, puis par le plus court, au fond des vallées ;
    sortir par le bord coûte davantage. Rend le numéro de chaque case de terre, la case de chaque numéro, le coût du chemin, et le numéro
    d'aval (négatif à la fin).
    """
    n = int(terre.sum())
    numero = np.full(terre.shape, -1, np.int32)
    numero[terre] = np.arange(n, dtype=np.int32)
    creux = z - ndimage.minimum_filter(z, 7)
    poids = 1 + np.minimum(creux, 600) / 40
    jj, ii = np.nonzero(terre)
    colonnes, couts = np.empty((n, 8), np.int32), np.empty((n, 8), np.float32)
    za = z[jj, ii]
    for k, (dj, di) in enumerate(VOISINS):
        b, a = np.clip(jj + dj, 0, HAUT - 1), np.clip(ii + di, 0, LARGE - 1)
        colonnes[:, k] = numero[b, a]
        couts[:, k] = poids[b, a] * math.hypot(dj, di) + PRIX_DU_METRE * np.maximum(za - z[b, a], 0)
    valable = colonnes >= 0
    # Une source de plus, le dehors, d'où l'on entre par chaque exutoire et par chaque case du bord.
    libres, chers = numero[exutoire & terre], numero[bord & terre & ~exutoire]
    entrees = np.concatenate([np.full(len(libres), 1e-3), np.full(len(chers), PRIX_DU_BORD_M * PRIX_DU_METRE)])
    debuts = np.concatenate([[0], np.cumsum(valable.sum(1))])
    graphe = csr_matrix((np.concatenate([couts[valable].astype(np.float64), entrees]), np.concatenate([colonnes[valable], libres, chers]),
                         np.append(debuts, debuts[-1] + len(entrees))), shape=(n + 1, n + 1))
    distance, aval = dijkstra(graphe, directed=True, indices=n, return_predecessors=True)
    distance, aval = distance[:n], np.where(aval[:n] == n, -1, aval[:n])
    dire("l'eau de", n, "cases a trouvé son chemin")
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


