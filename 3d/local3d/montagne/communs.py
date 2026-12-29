"""Ce qui complète une maison ou un quartier : escalier, galerie, appentis, clôtures, grenier, halle, moulin, four, fontaine.

Même repère que `kit.py` : x le long du mur, vers la droite pour qui le regarde du dehors ; y vers l'intérieur ; z vers
le haut. Une pièce qui s'adosse a son mur en y = 0 et avance vers -y.
"""

from __future__ import annotations

import math
import random

import geometrie as g
from geometrie import Forme, v3

TRAVEE, ETAGE_HAUT = 1.5, 3.17  # du seuil au plancher du premier étage


# ---------- Contre une maison ----------

def escalier_bois(F, n, graine):
    """Un escalier de bois qui longe un mur et mène au premier étage. Il part en x = 0 et finit sur un palier, de 3,6 à
    4,9 m."""
    marches, course, large = 15, 3.6, 0.95
    m = marches if n < 2 else 5
    for k in range(m):
        z, x = ETAGE_HAUT * (k + 1) / m, course * (k + 0.5) / m
        g.planche(F, (x, -large - 0.05, z), (x, -0.05, z), course / m + 0.05, 0.05, n, graine + k, dehors=(0, 0, 1), couche="poutre", dos=True)
    pente = v3(course, 0, ETAGE_HAUT)
    for y in (-0.09, -large - 0.02):
        g.poutre(F, v3(-0.12, y, -0.12), pente + (0.1, y, -0.1), 0.24, 0.07, n, graine + 20 + int(-y * 10), dehors=(0, -1, 0), dos=True, biseau=0.016)
    for k in range(4 if n < 2 else 1):
        y = -0.05 - large * (k + 0.5) / (4 if n < 2 else 1)
        g.planche(F, (course - 0.03, y, ETAGE_HAUT), (course + 1.3, y, ETAGE_HAUT), large / (4 if n < 2 else 1) - 0.008, 0.05, n, graine + 30 + k, dehors=(0, 0, 1), couche="poutre", dos=True)
    for x in (course + 0.08, course + 1.22):
        g.poutre(F, (x, -large, -0.5), (x, -large, ETAGE_HAUT + 1.02), 0.14, 0.14, n, graine + 40 + int(x), dos=True, biseau=0.02)
        if n < 2:
            g.poutre(F, (x, -large, ETAGE_HAUT - 0.95), (x, -0.05, ETAGE_HAUT - 0.12), 0.1, 0.1, n, graine + 43 + int(x), dehors=(0, -1, -1), dos=True)
    g.poutre(F, (0.05, -large, -0.3), (0.05, -large, 1.0), 0.12, 0.12, n, graine + 45, dos=True)
    g.poutre(F, (0.05, -large, 0.97), (course + 0.08, -large, ETAGE_HAUT + 0.98), 0.08, 0.07, n, graine + 46, dos=True)
    g.poutre(F, (course + 0.08, -large, ETAGE_HAUT + 0.98), (course + 1.22, -large, ETAGE_HAUT + 0.98), 0.08, 0.07, n, graine + 47, dos=True)
    if n < 2:
        g.poutre(F, (0.05, -large, 0.5), (course + 0.08, -large, ETAGE_HAUT + 0.5), 0.06, 0.05, n, graine + 48, dos=True)
        g.poutre(F, (course + 1.22, -large, ETAGE_HAUT + 0.98), (course + 1.22, 0.0, ETAGE_HAUT + 0.98), 0.08, 0.07, n, graine + 49, dos=True)
        for x in (course + 0.45, course + 0.83):
            g.poutre(F, (x, -large, ETAGE_HAUT), (x, -large, ETAGE_HAUT + 0.96), 0.05, 0.05, n, graine + 50 + int(x * 9), dos=True)


def porte_d_etage(F, n, graine):
    """Une porte de planches dans son bâti, posée contre un mur plein au droit d'un palier. Origine au milieu du seuil."""
    from kit import vantail
    l, h = 0.92, 1.92
    vantail(F, -l / 2, l / 2, 0.03, h, -0.05, n, graine, planches=5)
    for i, x in enumerate((-l / 2 - 0.07, l / 2 + 0.07)):
        g.poutre(F, (x, -0.02, 0), (x, -0.02, h + 0.08), 0.15, 0.18, n, graine + 5 + i, biseau=0.016)
    g.poutre(F, (-l / 2 - 0.22, -0.03, h + 0.08), (l / 2 + 0.22, -0.03, h + 0.08), 0.16, 0.2, n, graine + 8, biseau=0.016)


def galerie(F, n, graine):
    """Une travée de galerie : ses consoles, son plancher, ses balustres, le poteau qui monte à l'égout. z = 0 est le
    plancher de l'étage ; le toit déborde au-dessus."""
    p = 0.92
    for k, x in enumerate((0.0, 0.75)):
        g.poutre(F, (x, 0.15, -0.1), (x, -p - 0.06, -0.1), 0.13, 0.15, n, graine + k, dehors=(0, 0, 1), dos=True, biseau=0.02)
        if n < 2 and k == 0:
            g.poutre(F, (x, -0.02, -0.85), (x, -p + 0.18, -0.16), 0.1, 0.1, n, graine + 4, dehors=(0, -1, -1), dos=True, arc=0.0)
    lames = 5 if n == 0 else 1
    for k in range(lames):
        y = -p * (k + 0.5) / lames
        g.planche(F, (0, y, 0.0), (TRAVEE, y, 0.0), p / lames - 0.008, 0.04, n, graine + 10 + k, dehors=(0, 0, 1), couche="poutre", dos=True, bouts=(False, False))
    g.poutre(F, (0, -p, -0.02), (TRAVEE, -p, -0.02), 0.16, 0.09, n, graine + 20, dos=True, bouts=(False, False))
    g.poutre(F, (0, -p, 0.92), (TRAVEE, -p, 0.92), 0.09, 0.09, n, graine + 21, dos=True, bouts=(False, False))
    g.poutre(F, (0, -p, 0.0), (0, -p, 2.55), 0.12, 0.12, n, graine + 22, dos=True)
    if n < 2:
        g.poutre(F, (0, -p, 2.05), (0.42, -p, 2.5), 0.08, 0.08, n, graine + 23, dos=True, arc=0.04)
        g.poutre(F, (0, -p, 2.05), (-0.42, -p, 2.5), 0.08, 0.08, n, graine + 24, dos=True, arc=-0.04)
        for k in range(7):
            x = 0.12 + k * (TRAVEE - 0.12) / 7
            g.planche(F, (x + 0.06, -p, 0.05), (x + 0.06, -p, 0.88), 0.1, 0.025, n, graine + 30 + k, couche="poutre", dos=True)
    else:
        F.plaque([(0, -p, 0.05), (TRAVEE, -p, 0.05), (TRAVEE, -p, 0.88), (0, -p, 0.88)], "planches", [(0, 0), (1.5, 0), (1.5, 0.8), (0, 0.8)], 0.4)
    g.poutre(F, (0, -p, 2.55), (TRAVEE, -p, 2.55), 0.13, 0.13, n, graine + 25, dos=True, bouts=(False, False))


def galerie_bout(F, n, graine):
    """Le garde-corps qui ferme un bout de galerie, dans le plan x = 0, et son poteau."""
    p = 0.92
    g.poutre(F, (0, -p, 0.0), (0, -p, 2.55), 0.12, 0.12, n, graine, dos=True)
    g.poutre(F, (0, -p, 0.92), (0, 0, 0.92), 0.09, 0.09, n, graine + 1, dehors=(1, 0, 0), dos=True)
    if n < 2:
        for k in range(4):
            g.planche(F, (0, -p + 0.14 + 0.21 * k, 0.05), (0, -p + 0.14 + 0.21 * k, 0.88), 0.1, 0.025, n, graine + 3 + k, dehors=(1, 0, 0), couche="poutre", dos=True)


def appentis(F, n, graine, couche="bardeaux", ferme=True):
    """Un bas-côté de trois mètres adossé à un mur : trois poteaux, un toit en pente, des planches sur deux côtés."""
    from kit import rangs
    l, p, zh, zb = 3.0, 2.2, 2.75, 1.95
    for k, x in enumerate((0.09, l / 2, l - 0.09)):
        g.poutre(F, (x, -p, -0.6), (x, -p, zb), 0.15, 0.15, n, graine + k, dos=True, biseau=0.02)
        g.poutre(F, (x, 0.0, zh - 0.06), (x, -p - 0.36, zb - 0.2), 0.1, 0.12, n, graine + 5 + k, dehors=(0, 0, -1), dos=True)
    g.poutre(F, (-0.1, -p, zb), (l + 0.1, -p, zb), 0.15, 0.14, n, graine + 8, dos=True)
    a, b = v3(-0.2, -p - 0.42, zb - 0.1), v3(-0.2, 0.02, zh + 0.1)
    long = float((((b - a)[1]) ** 2 + ((b - a)[2]) ** 2) ** 0.5)
    t = v3(0, (b - a)[1] / long, (b - a)[2] / long)
    nn, large = v3(0, -t[2], t[1]), l + 0.4
    ep = 0.2 if couche == "chaume" else 0.026
    if couche == "chaume" or n == 2:
        T = [a + nn * ep, a + nn * ep + (large, 0, 0), b + nn * ep + (large, 0, 0), b + nn * ep]
        F.plaque(T, couche, [(0, 0), (large, 0), (large, long), (0, long)], 0.5)
        F.plaque([a, a + (large, 0, 0), T[1], T[0]], couche, [(0, 0), (large, 0), (large, ep), (0, ep)], 0.15)
        for x, s in ((0.0, 1), (large, -1)):
            C = [a + (x, 0, 0), T[0] + (x, 0, 0), T[3] + (x, 0, 0), b + (x, 0, 0)]
            F.plaque(C[:: s], couche, [(0, 0), (0, ep), (long, ep), (long, 0)][:: s], 0.15)
    else:
        suite, dv = rangs(couche, long)
        tirage = random.Random(graine)
        for i in range(len(suite) - 1):
            x = 0.0
            while x < large - 1e-6:
                pas = large if n else tirage.uniform(0.12, 0.25)
                fin = large if large - x - pas < 0.08 else x + pas
                leve = ep * (1 if n else tirage.uniform(0.7, 1.6))
                p0, q0, v = a + t * suite[i] + nn * leve, a + t * min(long, suite[i + 1] + 0.01), tirage.random()
                F.plaque([p0 + (x, 0, 0), p0 + (fin, 0, 0), q0 + (fin, 0, 0), q0 + (x, 0, 0)], couche, [(x, suite[i] + dv), (fin, suite[i] + dv), (fin, suite[i + 1] + dv), (x, suite[i + 1] + dv)], v)
                F.plaque([p0 - nn * 0.03 + (x, 0, 0), p0 - nn * 0.03 + (fin, 0, 0), p0 + (fin, 0, 0), p0 + (x, 0, 0)], couche, [(x, 0), (fin, 0), (fin, 0.02), (x, 0.02)], v * 0.4)
                x = fin
    F.plaque([a + (large, 0, 0) - nn * 0.02, a - nn * 0.02, b - nn * 0.02, b + (large, 0, 0) - nn * 0.02], "planches", [(large, 0), (0, 0), (0, long), (large, long)], 0.25)
    if not ferme:
        return
    haut = lambda y: zh - 0.1 + (zh - zb) * y / p
    k = 9 if n < 2 else 1
    for x, s in ((0.02, -1), (l - 0.02, 1)):
        for i in range(k):
            y0, y1 = -p * i / k, -p * (i + 1) / k
            coins = [(x, y0, -0.6), (x, y1, -0.6), (x, y1, haut(y1)), (x, y0, haut(y0))]
            v = random.Random(graine + i * 7 + s).random()
            uv = [(c[1] + i * 0.7, c[2]) for c in coins]
            F.plaque(coins if s < 0 else coins[::-1], "poutre" if n < 2 else "planches", uv if s < 0 else uv[::-1], v, 0.1)
            F.plaque(coins[::-1] if s < 0 else coins, "poutre" if n < 2 else "planches", uv[::-1] if s < 0 else uv, v * 0.5, 0.0)


# ---------- Les clôtures ----------

def cloture_pieux(F, n, graine):
    """Une travée de palis : des pieux refendus et pointus, serrés sur deux lisses."""
    tirage = random.Random(graine)
    if n == 2:
        F.plaque([(0, 0, -0.5), (TRAVEE, 0, -0.5), (TRAVEE, 0, 1.2), (0, 0, 1.2)], "planches", [(0, 0), (1.5, 0), (1.5, 1.7), (0, 1.7)], 0.3)
        F.plaque([(TRAVEE, 0.03, -0.5), (0, 0.03, -0.5), (0, 0.03, 1.2), (TRAVEE, 0.03, 1.2)], "planches", [(0, 0), (1.5, 0), (1.5, 1.7), (0, 1.7)], 0.3)
        return
    k = 9
    for i in range(k):
        x, l, h, penche = TRAVEE * (i + 0.5) / k, TRAVEE / k * tirage.uniform(0.74, 0.9), tirage.uniform(1.12, 1.38), tirage.uniform(-0.03, 0.03)
        v, y = tirage.random(), -0.03
        pts = [(x - l / 2, -0.5), (x + l / 2, -0.5), (x + l / 2 + penche, h - 0.17), (x + penche, h), (x - l / 2 + penche, h - 0.17)]
        for yy, s in ((y - 0.022, 1), (y + 0.022, -1)):
            F.plaque([(a, yy, b) for a, b in pts[::s]], "poutre", [(a + i * 0.9, b) for a, b in pts[::s]], v, 0.2)
        for a, b in zip(pts[1:], pts[2:] + pts[:1]):
            F.plaque([(a[0], y - 0.022, a[1]), (a[0], y + 0.022, a[1]), (b[0], y + 0.022, b[1]), (b[0], y - 0.022, b[1])], "poutre", [(0, a[1]), (0.04, a[1]), (0.04, b[1]), (0, b[1])], v * 0.7, 0.6)
    for z in (0.32, 0.86):
        g.poutre(F, (0, 0.035, z), (TRAVEE, 0.035, z), 0.075, 0.06, n, graine + int(z * 9), dehors=(0, 1, 0), dos=True, bouts=(False, False))
    g.poutre(F, (0, 0.05, -0.6), (0, 0.05, 1.12), 0.12, 0.12, n, graine + 30, dos=True, biseau=0.02)


def cloture_osier(F, n, graine):
    """Une travée de clayonnage : des brins tressés entre des piquets."""
    tirage = random.Random(graine)
    pieux = [0.0, 0.375, 0.75, 1.125]
    for i, x in enumerate(pieux):
        g.tube(F, [(x, 0, -0.5), (x + tirage.uniform(-0.02, 0.02), 0, tirage.uniform(0.98, 1.16))], [0.03, 0.022], 6 if n == 0 else 4, "rondins", graine=graine + i, bouts=(False, True))
    rangs = {0: 19, 1: 7, 2: 1}[n]
    if n == 2:
        for s in (1, -1):
            coins = [(0, -0.02 * s, 0.02), (TRAVEE, -0.02 * s, 0.02), (TRAVEE, -0.02 * s, 0.92), (0, -0.02 * s, 0.92)]
            F.plaque(coins[::s], "chaume", [(c[2], c[0]) for c in coins[::s]], 0.2)
        return
    for k in range(rangs):
        z, s = 0.05 + 0.88 * k / rangs, 1 if k % 2 else -1
        pts = []
        for j in range(9 if n == 0 else 5):
            x = TRAVEE * j / (8 if n == 0 else 4)
            pts.append((x, s * 0.034 * math.cos(math.pi * x / 0.375), z + tirage.uniform(-0.006, 0.006)))
        g.tube(F, pts, [(0.021 if n == 0 else 0.055)] * len(pts), 5 if n == 0 else 4, "rondins", graine=graine + 10 + k, bouts=(False, False))


def cloture_perches(F, n, graine):
    """Une travée de barrière de pré : deux perches rondes sur un pieu."""
    tirage = random.Random(graine)
    g.tube(F, [(0, 0, -0.6), (tirage.uniform(-0.02, 0.02), 0, 1.18)], [0.062, 0.055], {0: 8, 1: 5, 2: 4}[n], "rondins", graine=graine, bouts=(False, True))
    for z in (0.45, 0.92):
        g.tube(F, [(-0.12, -0.07, z + tirage.uniform(-0.04, 0.04)), (TRAVEE + 0.12, -0.07, z + tirage.uniform(-0.04, 0.04))], [0.045, 0.036], {0: 7, 1: 5, 2: 3}[n], "rondins", graine=graine + int(z * 10))


def portillon(F, n, graine):
    """Un portillon d'une travée, entrouvert, sous son petit linteau."""
    for i, x in enumerate((0.12, TRAVEE - 0.12)):
        g.poutre(F, (x, 0, -0.6), (x, 0, 1.75), 0.15, 0.15, n, graine + i, dos=True, biseau=0.02)
    g.poutre(F, (-0.05, 0, 1.78), (TRAVEE + 0.05, 0, 1.78), 0.14, 0.14, n, graine + 3, dos=True, biseau=0.02)
    V, l = Forme(), TRAVEE - 0.42
    for k in range(6 if n < 2 else 1):
        m = 6 if n < 2 else 1
        g.planche(V, (l * (k + 0.5) / m, 0, 0.08), (l * (k + 0.5) / m, 0, 1.15), l / m - 0.02, 0.026, n, graine + 10 + k, couche="poutre", dos=True)
    for z in (0.3, 0.95):
        g.planche(V, (0, 0.03, z), (l, 0.03, z), 0.09, 0.03, n, graine + 20 + int(z * 9), dehors=(0, 1, 0), couche="poutre", dos=True)
    F.ajouter(V.tourner(math.radians(-38), "z"), (0.21, 0, 0))


# ---------- Les bâtiments communs ----------

def grenier(F, n, graine):
    """Un grenier alpin : une caisse de madriers empilés sur quatre pierres plates, hors d'eau et de rongeurs, sa porte
    basse, son balcon. Origine au milieu de sa façade ; elle regarde vers -y."""
    l, p, z0, h = 4.2, 4.0, 0.75, 2.5
    for i, x in enumerate((-l / 2 + 0.25, l / 2 - 0.25)):
        for j, y in enumerate((0.25, p - 0.25)):
            g.tube(F, [(x, y, -1.6), (x, y, z0 - 0.16)], [0.3, 0.17], {0: 9, 1: 6, 2: 4}[n], "pierre_taille", graine=graine + i + 2 * j, bouts=(False, False))
            g.bloc(F, x - 0.42, x + 0.42, y - 0.42, y + 0.42, z0 - 0.17, z0 - 0.02, n, graine + 5 + i + 2 * j, faces="agdhbf", biseau=0.03, jeu=0.02)
    for i, x in enumerate((-l / 2, l / 2)):
        g.poutre(F, (x, -0.95, z0 + 0.08), (x, p + 0.2, z0 + 0.08), 0.24, 0.24, n, graine + 10 + i, dehors=(0, 0, 1), dos=True, biseau=0.03)
    rangs = {0: 11, 1: 11, 2: 1}[n]
    porte = (-0.5, 0.5, z0 + 0.35, z0 + 1.85)
    r = h / 11 / 2
    if n == 2:
        for a, b in (((-l / 2, 0), (l / 2, 0)), ((l / 2, 0), (l / 2, p)), ((l / 2, p), (-l / 2, p)), ((-l / 2, p), (-l / 2, 0))):
            coins = [(*a, z0 + 0.2), (*b, z0 + 0.2), (*b, z0 + 0.2 + h), (*a, z0 + 0.2 + h)]
            long = math.dist(a, b)
            F.plaque(coins, "rondins", [(0, 0), (0, long), (h, long), (h, 0)], 0.5)
    else:
        for k in range(rangs):
            z = z0 + 0.2 + r * (2 * k + 1)
            for q, y in enumerate((0.0, p)):
                morceaux = [(-l / 2 - 0.28, l / 2 + 0.28)]
                if q == 0 and porte[2] - r < z < porte[3] + r:
                    morceaux = [(-l / 2 - 0.28, porte[0]), (porte[1], l / 2 + 0.28)]
                for a, b in morceaux:
                    g.poutre(F, (a, y, z), (b, y, z), 2 * r - 0.006, 0.17, n, graine + 40 + k + 20 * q, dehors=(0, -1 if q == 0 else 1, 0), dos=True, biseau=0.035, couche="poutre")
            for q, x in enumerate((-l / 2, l / 2)):
                g.poutre(F, (x, -0.28, z + r * 0.98), (x, p + 0.28, z + r * 0.98), 2 * r - 0.006, 0.17, n, graine + 90 + k + 20 * q, dehors=(-1 if q == 0 else 1, 0, 0), dos=True, biseau=0.035, couche="poutre")
    from kit import vantail
    vantail(F, porte[0], porte[1], porte[2] - 0.05, porte[3] + 0.05, 0.05 if n < 2 else -0.1, n, graine + 200, planches=5)
    if n < 2:
        for i, x in enumerate((porte[0], porte[1])):
            g.poutre(F, (x, -0.06, porte[2] - 0.25), (x, -0.06, porte[3] + 0.25), 0.2, 0.2, n, graine + 205 + i, dos=True, biseau=0.02)
        for i, z in enumerate((porte[2] - 0.14, porte[3] + 0.14)):
            g.poutre(F, (porte[0] - 0.2, -0.05, z), (porte[1] + 0.2, -0.05, z), 0.3, 0.2, n, graine + 207 + i, dos=True, biseau=0.02)
    # Le balcon, et trois marches qui n'y touchent pas : les souris non plus.
    for k in range(4 if n < 2 else 1):
        m = 4 if n < 2 else 1
        y = -0.12 - 0.8 * (k + 0.5) / m
        g.planche(F, (-l / 2 - 0.1, y, z0 + 0.23), (l / 2 + 0.1, y, z0 + 0.23), 0.8 / m - 0.01, 0.05, n, graine + 210 + k, dehors=(0, 0, 1), couche="poutre", dos=True)
    if n < 2:
        for k in range(3):
            g.bloc(F, -0.5 - 0.06 * k, 0.5 + 0.06 * k, -1.45 - 0.3 * k, -1.12 - 0.3 * k, -0.6, 0.66 - 0.24 * k, n, graine + 220 + k, faces="agdhf", biseau=0.03)
    _toit_de_bardeaux(F, -l / 2 - 0.55, l / 2 + 0.55, -1.15, p + 0.6, z0 + 0.2 + h, 38, n, graine + 230)
    for y, s in ((0.0, 1), (p, -1)):
        T = [(-l / 2, y, z0 + 0.2 + h), (l / 2, y, z0 + 0.2 + h), (0, y, z0 + 0.2 + h + l / 2 * math.tan(math.radians(38)))]
        F.plaque(T[::s], "planches", [(c[0], c[2]) for c in T[::s]], 0.35)


def _toit_de_bardeaux(F, x0, x1, y0, y1, z, pente, n, graine):
    """Un toit à deux pentes, faîte le long de y, sur un rectangle déjà débordant. z : la tête des murs au droit du bord."""
    from kit import rangs
    pente, xc = math.radians(pente), (x0 + x1) / 2
    demi = (x1 - x0) / 2
    long, tirage = demi / math.cos(pente), random.Random(graine)
    for cote in (0, 1):
        T = Forme()
        t, nn = v3(math.cos(pente), 0, math.sin(pente)), v3(-math.sin(pente), 0, math.cos(pente))
        a = v3(-demi, 0, z - 0.42 * math.tan(pente))
        suite, dv = rangs("bardeaux", long) if n < 2 else ([0, long], 0)
        for i in range(len(suite) - 1):
            y = y0
            while y < y1 - 1e-6:
                pas = (y1 - y0) if n else tirage.uniform(0.12, 0.25)
                fin = y1 if y1 - y - pas < 0.08 else y + pas
                leve = 0.026 * (1 if n else tirage.uniform(0.7, 1.7))
                p, q, v = a + t * suite[i] + nn * leve, a + t * min(long, suite[i + 1] + 0.01), tirage.random()
                T.plaque([p + (0, y, 0), q + (0, y, 0), q + (0, fin, 0), p + (0, fin, 0)], "bardeaux", [(y, suite[i] + dv), (y, suite[i + 1] + dv), (fin, suite[i + 1] + dv), (fin, suite[i] + dv)], v)
                T.plaque([p - nn * 0.03 + (0, y, 0), p + (0, y, 0), p + (0, fin, 0), p - nn * 0.03 + (0, fin, 0)], "bardeaux", [(y, 0), (y, 0.02), (fin, 0.02), (fin, 0)], v * 0.4)
                y = fin
        b = a + t * long
        T.plaque([a + (0, y1, 0) - nn * 0.02, b + (0, y1, 0) - nn * 0.02, b + (0, y0, 0) - nn * 0.02, a + (0, y0, 0) - nn * 0.02], "planches", [(0, y1), (long, y1), (long, y0), (0, y0)], 0.25)
        if n < 2:
            for y in (y0 + 0.02, y1 - 0.02):
                g.planche(T, a + (0, y, 0) - nn * 0.07, b + (0, y, 0) - nn * 0.07, 0.17, 0.035, n, graine + int(y * 10), couche="poutre", dos=True)
            # Des pierres posées sur le toit : le vent n'emporte pas les bardeaux.
            if n == 0:
                for i in range(5):
                    c = a + t * tirage.uniform(0.3, long - 0.4) + nn * 0.1 + (0, y0 + (y1 - y0) * (i + tirage.uniform(0.2, 0.8)) / 5, 0)
                    g.bloc(T, c[0] - 0.13, c[0] + 0.13, c[1] - 0.16, c[1] + 0.16, c[2] - 0.09, c[2] + 0.07, 0, graine + 60 + i, faces="agdhf", biseau=0.05, jeu=0.03)
        F.ajouter(T, (xc, 0, 0), miroir=bool(cote))
    zf = z - 0.42 * math.tan(pente) + long * math.sin(pente)
    g.poutre(F, (xc, y0 - 0.02, zf + 0.03), (xc, y1 + 0.02, zf + 0.03), 0.24, 0.1, n, graine + 80, dehors=(0, 0, 1), dos=True)


def halle_poteau(F, n, graine):
    """Un poteau de halle sur son dé de pierre, ses deux liens dans le sens de x. 3,6 m sous la sablière."""
    g.bloc(F, -0.26, 0.26, -0.26, 0.26, -1.2, 0.32, n, graine, faces="agdhf", biseau=0.035)
    g.poutre(F, (0, 0, 0.3), (0, 0, 3.6), 0.27, 0.27, n, graine + 1, dos=True, biseau=0.03)
    if n < 2:
        for s in (-1, 1):
            g.poutre(F, (0, 0, 2.45), (s * 0.95, 0, 3.48), 0.15, 0.15, n, graine + 3 + s, dos=True, arc=0.07 * s)
            g.poutre(F, (0, 0, 2.45), (0, s * 0.95, 3.48), 0.15, 0.15, n, graine + 6 + s, dehors=(1, 0, 0), dos=True)


def halle_ferme(F, n, graine, travees=6):
    """Une ferme de halle : l'entrait et le poinçon sous le toit de `travees`. Dans le plan y = 0."""
    l = travees * TRAVEE
    g.poutre(F, (-0.25, 0, 3.72), (l + 0.25, 0, 3.72), 0.26, 0.24, n, graine, dos=True, biseau=0.03)
    if n < 2:
        h = 0.35 + (l / 2 - 0.45) * math.tan(math.radians(54))
        g.poutre(F, (l / 2, 0, 3.8), (l / 2, 0, 3.6 + h), 0.2, 0.2, n, graine + 1, dos=True)
        for s in (0, 1):
            x = l * s
            g.poutre(F, (x + (1 - 2 * s) * 0.3, 0, 3.78), (l / 2, 0, 3.5 + h), 0.18, 0.18, n, graine + 2 + s, dos=True)
            g.poutre(F, (l / 2, 0, 4.4), (x + (1 - 2 * s) * l * 0.24, 0, 3.6 + h * 0.45), 0.14, 0.14, n, graine + 4 + s, dos=True)


def halle_sabliere(F, n, graine):
    """Trois mètres de sablière, le long de y, sur les poteaux d'un côté de la halle."""
    g.poutre(F, (0, 0, 3.6), (0, 3.0, 3.6), 0.26, 0.24, n, graine, dehors=(0, 0, 1), dos=True, biseau=0.03, bouts=(False, False))


def halle_voliges(F, n, graine, travees=6):
    """Le dessous du toit d'une halle, une travée de 1,5 m : les voliges qui portent les bardeaux, et leurs chevrons. On ne le voit que
    d'en bas ; la maison, elle, cache le sien."""
    from kit import Versant
    V = Versant(travees * TRAVEE)
    for cote in (0, 1):
        T = Forme()
        larges = 9 if n == 0 else 3 if n == 1 else 1
        for k in range(larges):
            a, b = (V.l1 + (V.longueur - V.l1) * q / larges for q in (k, k + 1))
            e = 0.012 * (k % 2) * (n == 0)
            T.plaque([V.point(a, TRAVEE, -0.035 - e), V.point(b, TRAVEE, -0.035 - e), V.point(b, 0, -0.035 - e), V.point(a, 0, -0.035 - e)], "planches",
                     [(a, TRAVEE), (b, TRAVEE), (b, 0), (a, 0)], 0.2 + 0.09 * ((k * 5 + 2 * cote) % 7))
        if n < 2:
            for k in range(2):
                y = TRAVEE * (0.25 + 0.5 * k)
                g.poutre(T, V.point(V.l1 - 0.12, y, -0.10), V.point(V.longueur - 0.06, y, -0.10), 0.09, 0.11, n, graine + 7 * k + cote, dehors=(0.8, 0, -0.6), bouts=(False, False), dos=True)
        F.ajouter(T, (travees * TRAVEE, 0, 0) if cote else (0, 0, 0), miroir=bool(cote))


def roue_de_moulin(F, n, graine):
    """La roue d'un moulin, son arbre dans l'axe y, deux jantes, seize aubes. Origine en son centre."""
    r, l, k = 2.1, 0.9, {0: 24, 1: 16, 2: 10}[n]
    for y in (-l / 2, l / 2):
        for i in range(k):
            a, b = 2 * math.pi * i / k, 2 * math.pi * (i + 1) / k
            p, q = v3(math.cos(a) * r, y, math.sin(a) * r), v3(math.cos(b) * r, y, math.sin(b) * r)
            g.poutre(F, p, q, 0.24, 0.08, max(n, 1), graine + i, dehors=(0, 1, 0), dos=True, bouts=(False, False), variation=0.3)
        for i in range(8 if n < 2 else 4):
            a = 2 * math.pi * i / (8 if n < 2 else 4)
            g.poutre(F, (0, y, 0), (math.cos(a) * r, y, math.sin(a) * r), 0.12, 0.09, max(n, 1), graine + 40 + i, dehors=(0, 1, 0), dos=True, bouts=(False, False), variation=0.35)
    aubes = 16 if n < 2 else 8
    for i in range(aubes):
        a = 2 * math.pi * i / aubes
        d = v3(math.cos(a), 0, math.sin(a))
        g.planche(F, d * (r + 0.02) + (0, -l / 2, 0), d * (r + 0.02) + (0, l / 2, 0), 0.5, 0.035, max(n, 1), graine + 60 + i, dehors=(-math.sin(a), 0, math.cos(a)), couche="poutre", dos=True, variation=0.2)
    g.tube(F, [(0, -1.1, 0), (0, 1.9, 0)], [0.2, 0.2], {0: 10, 1: 7, 2: 5}[n], "poutre", graine=graine)


def four(F, n, graine):
    """Un four à pain : sa voûte de pierre et d'argile, sa bouche noircie, un petit toit. Il regarde vers -y."""
    k = {0: 14, 1: 9, 2: 6}[n]
    g.bloc(F, -1.35, 1.35, -0.15, 2.5, -1.2, 0.85, n, graine, couche="moellons", faces="agdhf", biseau=0.03)
    pas = 6 if n == 0 else 3
    anneaux = [(math.cos(i / pas * math.pi / 2) * 1.15, 0.85 + math.sin(i / pas * math.pi / 2) * 1.05) for i in range(pas + 1)]
    g.tube(F, [(0, 1.25, z) for _, z in anneaux], [max(r, 0.02) for r, _ in anneaux], k, "torchis", graine=graine + 1, bouts=(False, False))
    g.bloc(F, -0.55, 0.55, -0.2, 0.6, 0.85, 1.75, n, graine + 2, couche="moellons", faces="agdh", biseau=0.03)
    F.interieur = 0.6
    F.plaque([(-0.3, -0.212, 0.92), (0.3, -0.212, 0.92), (0.3, -0.212, 1.38), (-0.3, -0.212, 1.38)], "fer", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)], 0.0)
    F.interieur = 0.0
    if n < 2:
        g.bloc(F, -0.5, 0.5, -0.55, -0.12, 0.78, 0.9, n, graine + 3, faces="agdhb", biseau=0.025)
        g.bloc(F, -0.42, 0.42, -0.25, -0.18, 1.38, 1.56, n, graine + 4, faces="agdhb", biseau=0.02)
    for i, x in enumerate((-1.5, 1.5)):
        for j, y in enumerate((-0.7, 2.55)):
            g.poutre(F, (x, y, -1.0), (x, y, 2.35), 0.17, 0.17, n, graine + 10 + i + 2 * j, dos=True, biseau=0.02)
    for x in (-1.5, 1.5):
        g.poutre(F, (x, -0.95, 2.38), (x, 2.8, 2.38), 0.17, 0.17, n, graine + 15 + int(x), dehors=(0, 0, 1), dos=True)
    _toit_de_bardeaux(F, -1.95, 1.95, -1.15, 3.0, 2.5, 36, n, graine + 20)


def fontaine(F, n, graine):
    """Un bachal : un long bassin de pierre, une borne et son bec. L'eau est à 62 cm."""
    l, p, h = 2.6, 1.05, 0.72
    for x0, x1, y0, y1, faces in ((-l / 2, l / 2, -p / 2, -p / 2 + 0.17, "agdhf"), (-l / 2, l / 2, p / 2 - 0.17, p / 2, "agdhf"),
                                  (-l / 2, -l / 2 + 0.17, -p / 2 + 0.17, p / 2 - 0.17, "gdh"), (l / 2 - 0.17, l / 2, -p / 2 + 0.17, p / 2 - 0.17, "gdh")):
        g.bloc(F, x0, x1, y0, y1, -0.5, h, n, graine + int(x0 * 7 + y0 * 11), faces=faces, biseau=0.03)
    F.plaque([(-l / 2 + 0.15, -p / 2 + 0.15, 0.62), (l / 2 - 0.15, -p / 2 + 0.15, 0.62), (l / 2 - 0.15, p / 2 - 0.15, 0.62), (-l / 2 + 0.15, p / 2 - 0.15, 0.62)], "verre", [(0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02)], 0.1)
    g.bloc(F, -0.2, 0.2, p / 2, p / 2 + 0.4, -0.5, 1.62, n, graine + 9, faces="agdhf", biseau=0.04)
    g.bloc(F, -0.26, 0.26, p / 2 - 0.06, p / 2 + 0.46, 1.62, 1.8, n, graine + 10, faces="agdhbf", biseau=0.05)
    if n < 2:
        g.tube(F, [(0, p / 2 + 0.02, 1.22), (0, p / 2 - 0.3, 1.2), (0, p / 2 - 0.36, 1.12)], [0.028, 0.024, 0.024], 6, "fer")


def croix(F, n, graine):
    """Une croix de pierre à un carrefour, sur trois marches."""
    for k in range(3):
        r = 1.05 - 0.27 * k
        g.bloc(F, -r, r, -r, r, -0.7 if k == 0 else 0.2 * k - 0.02, 0.2 * (k + 1), n, graine + k, faces="agdhf", biseau=0.03)
    g.bloc(F, -0.14, 0.14, -0.14, 0.14, 0.58, 3.1, n, graine + 5, faces="agdhf", biseau=0.05)
    g.bloc(F, -0.55, 0.55, -0.12, 0.12, 2.3, 2.55, n, graine + 6, faces="agdhbf", biseau=0.05)


def inscrire(inscrire_):
    """Range les pièces de ce fichier dans le catalogue du kit."""
    inscrire_("escalier_bois", "dehors", 0, escalier_bois)
    inscrire_("porte_d_etage", "dehors", 0, porte_d_etage)
    inscrire_("galerie", "dehors", 1, galerie)
    inscrire_("galerie_bout", "dehors", 0, galerie_bout)
    for c in ("bardeaux", "chaume"):
        inscrire_(f"appentis_{c}", "dehors", 2, appentis, couche=c)
    for nom, f in (("cloture_pieux", cloture_pieux), ("cloture_osier", cloture_osier), ("cloture_perches", cloture_perches)):
        for k in range(2):
            inscrire_(f"{nom}_{k}", "clotures", 1, f)
    inscrire_("portillon", "clotures", 1, portillon)
    inscrire_("grenier", "communs", 0, grenier)
    inscrire_("halle_poteau", "communs", 0, halle_poteau)
    inscrire_("halle_ferme", "communs", 6, halle_ferme)
    inscrire_("halle_sabliere", "communs", 0, halle_sabliere)
    inscrire_("halle_voliges", "communs", 6, halle_voliges)
    inscrire_("roue_de_moulin", "communs", 0, roue_de_moulin)
    inscrire_("four", "communs", 0, four)
    inscrire_("fontaine", "communs", 0, fontaine)
    inscrire_("croix", "communs", 0, croix)
