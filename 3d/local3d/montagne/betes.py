"""Les bêtes de la cité : dans les cours, les enclos, les prés et les rues.

Même repère que `details.py` : une bête est posée autour de l'origine, la tête vers -y. Elle tient une pose qui dure, brouter,
se coucher, attendre ; le jeu lui fait lever la tête et battre la queue (`vivre`). Son corps est une `Sculpture` ; les
oreilles, les cornes, les sabots et les crins s'y ajoutent, moins nombreux à mesure qu'on s'éloigne.
"""

from __future__ import annotations

import math
import random

import numpy as np

import geometrie as g
from details import case, panier
from geometrie import v3
from sculpture import Sculpture, corps, fuseau, lame, perle, poser

CORNE = ("drap_brun", 0.0)  # la couleur d'un sabot


# ---------- Ce qui bouge ----------

# L'usure que porte la peau d'une bête : le jeu y lit son rythme, celui de la volaille et du chien, ou celui du bétail. Rien d'autre
# de peint ne porte ces deux nombres.
VIVE, LENTE = 0.75, 0.80


def vivre(F, n, rythme, tetes=(), queues=()):
    """Dit au jeu ce qui bouge d'une bête, par l'« intérieur » de ses sommets : de 0 à une moitié, sa tête, de la nuque au museau ;
    d'une moitié à 1, sa queue, de la racine au bout. Une tête, une queue : `(a, b, rayon)`, l'axe qu'elle suit et jusqu'où elle s'en
    écarte. Un même point reçoit toujours le même nombre : une peau ne se déchire pas. De loin, une bête ne bouge plus."""
    if n == 2:
        return

    def part(p, axes):
        mieux = 0.0
        for a, b, rayon in axes:
            a, d = v3(*a), v3(*b) - v3(*a)
            t = float((p - a) @ d / (d @ d))
            if t > 0:
                t = min(1.0, t)
                loin = float(np.linalg.norm(p - a - d * t)) / rayon
                mieux = max(mieux, t * min(1.0, max(0.0, (1 - loin) / 0.35)))
        return mieux

    poids = []
    for p in F.points:
        tete, queue = part(p, tetes), part(p, queues)
        poids.append(0.02 + 0.47 * tete if tete > 0.01 else 0.51 + 0.47 * queue if queue > 0.01 else 0.0)
    for k, f in enumerate(F.faces):
        i = F.interieurs[k]
        if F.couches[k] == "couleurs" and F.usures[k] == 0 and not (any(i) if isinstance(i, tuple) else i):  # une housse suit déjà le vent
            F.usures[k] = rythme
            F.interieurs[k] = tuple(poids[s] for s in f)


# ---------- Ce que plusieurs bêtes partagent ----------

def _crane(nuque, mufle):
    """Le repère d'une tête : la nuque, vers le mufle, vers la gorge, vers la droite de la bête, la longueur."""
    a, b = v3(*nuque), v3(*mufle)
    d = g.unitaire(b - a)
    cote = g.unitaire(np.cross(d, v3(0, 0, 1)))
    return a, d, np.cross(d, cote), cote, float(np.linalg.norm(b - a))


def _oreille(F, pied, bout, large, creux, robe, n, dedans=None):
    """Une oreille en cornet : deux lames qui se rejoignent sur leur pli. `creux` dit vers où elle s'ouvre."""
    a, b, c = v3(*pied), v3(*bout), g.unitaire(v3(*creux))
    d = b - a
    w = g.unitaire(np.cross(d, c)) * large / 2
    nom, variation = robe
    if n == 0:
        fond = a + d * 0.42 - c * large * 0.3
        for s in (1, -1):
            tour, uv = [a, a + d * 0.32 + w * s, a + d * 0.72 + w * s * 0.7, b, fond], [(0.5, 0.05), (0.8, 0.35), (0.7, 0.7), (0.5, 0.95), (0.5, 0.45)]
            lame(F, tour[::s], nom, uv[::s], variation, 0.006, envers=dedans)
    else:
        lame(F, [a, a + d * 0.4 + w, b, a + d * 0.4 - w], nom, [(0.5, 0.1), (0.8, 0.45), (0.5, 0.9), (0.2, 0.45)], variation, 0.006, envers=dedans)


def _sabot(F, ou, r, h, n, fendu=False, robe=CORNE):
    """Un sabot de corne au bout d'une patte, l'avant vers -y, fendu ou non."""
    if n == 2:
        return
    x, y = ou
    k = (6 if fendu else 8) if n == 0 else 4
    for s in ((-1, 1) if fendu and n == 0 else (0,)):
        l, e = (0.56 * r, 0.56) if s else (0.0, 1.0)
        ronds = [[F.sommet((x + s * l + r * e * f * math.cos(t), y + avance * r + r * 1.15 * f * math.sin(t), z)) for t in (2 * math.pi * (i + 0.5) / k for i in range(k))]
                 for z, f, avance in ((-0.015, 1.16, -0.28), (h, 0.84, 0.0))]
        for i in range(k):
            j = (i + 1) % k
            F.face((ronds[0][i], ronds[0][j], ronds[1][j], ronds[1][i]), "couleurs", (case(robe[0], 0.5, 0.4), case(robe[0], 0.55, 0.4), case(robe[0], 0.55, 0.5), case(robe[0], 0.5, 0.5)), robe[1], 0.0, n == 0)


def _cornes(F, crane, n, axe, rayons, robe=("pain", 0.8)):
    """Deux cornes pareilles, claires au pied. `axe` les donne dans le repère du crâne : vers le côté, vers le haut de la tête,
    vers le mufle, depuis la nuque."""
    a, d, bas, cote, _ = crane
    if n == 2:  # une pointe à trois pans, du front au bout
        axe, rayons = [axe[0], axe[-1]], [rayons[0] * 1.3, 0.0]
    garde = list(range(len(axe))) if n != 1 else [0, *range(1, len(axe) - 1, 2), len(axe) - 1]
    for s in (-1, 1):
        fuseau(F, [a + cote * s * axe[k][0] - bas * axe[k][1] + d * axe[k][2] for k in garde], [rayons[k] for k in garde], 6 if n == 0 else 3, *robe, ((0.35, 0.95), (0.65, 0.30)), bouts=(False, False))


def _meche(F, rangs, ton, droite, coupe=True):
    """Une mèche, de rang en rang jusqu'à sa pointe ; chaque point a sa place à l'endroit, à l'envers, qui se voit entre deux mèches, et
    dans la matière. `coupe` : ses faces sont des triangles, et l'envers, coupé comme l'endroit, ne le perce pas."""
    for face in (0, 1):
        ids = [[(F.sommet(point[face]), point[2]) for point in rang] for rang in rangs]
        for haut, bas in zip(ids, ids[1:]):
            tour = [*haut, *reversed(bas)]
            for coins in [[tour[0], *tour[i:i + 2]] for i in range(1, len(tour) - 1)] if coupe else [tour]:
                if droite == (face == 1):
                    coins.reverse()
                F.face([q for q, _ in coins], "couleurs", [uv for _, uv in coins], ton, 0.0, True)


def _criniere(F, S, encolure, crete, longueurs, robe, n, graine, cote, fine=False):
    """La crinière d'un côté de l'encolure : des mèches qui se chevauchent, couchées sur la peau, de la crête à leur pointe.
    `encolure` : l'axe du cou ; `crete` : où, le long de lui, commence chaque longueur, et où finit la dernière. `fine` : pour une bête
    qu'on approche à l'arrêt, une mèche dessous, une dessus, et la crête sans raie : chacune naît contre la peau, de l'autre côté."""
    tirage, r = random.Random(graine), np.linspace(0, 0.4, 201)

    def peau(y, z, sens):  # de l'axe de l'encolure à la peau, vers le haut ou vers le côté
        dedans = np.where(S.distance(v3(0, y, z) + r[:, None] * v3(*sens)) < 0)[0]
        return float(r[dedans[-1]]) if len(dedans) else 0.0

    def crin(y, bas, leve):
        """Le point de la peau qui est `bas` sous la crête, écarté d'elle de `leve` ; un `bas` négatif est de l'autre côté."""
        vers = -cote if bas < 0 else cote
        z = float(np.interp(-y, [-p[1] for p in encolure], [p[2] for p in encolure]))
        z += peau(y, z, (0, 0, 1)) - abs(bas)
        q = v3(vers * peau(y, z, (vers, 0, 0)) if bas else 0.0, y, z)
        return q + S.pente(q[None])[0] * leve - v3(0 if bas or fine else cote * 0.006, 0, 0)

    # De la crête à la pointe : où l'on en est de sa longueur, et ce qui reste de sa largeur.
    tours = ((0, 1), (0.04, 1), (0.12, 1), (0.35, 0.95), (0.70, 0.6), (1, 0)) if n == 0 else ((0, 1), (0.2, 1), (0.62, 0.8), (1, 0))
    if fine:
        tours = ((-0.1, 1), *tours) if n == 0 else (tours[0], (0.1, 1), *tours[1:])
    meches = 3 if n == 0 else 1
    for k, ((a, b), long) in enumerate(zip(zip(crete, crete[1:]), longueurs)):
        for m in range(meches):
            debut, large = a + (b - a) * m / meches, (b - a) * (1.4 if n == 0 else 1.05) / meches
            tombe, fuit, ton = long * tirage.uniform(0.7, 1.15), tirage.uniform(-0.03, 0.03), robe[1] + tirage.uniform(0, 0.12)
            dessus = 0.006 * ((k * meches + m + 1) % 2) if fine else 0.005 * (m % 2)
            # De près, l'ombre est celle du niveau 1 : s'il se levait plus que la mèche du dessus, celle du dessous serait à l'ombre.
            leve, la = ((0.012 if fine else 0.007) + dessus if n == 0 else 0.018 if fine else 0.016), tirage.uniform(0.1, 0.8)
            rangs = []
            for f, reste in tours:
                rang = []
                for s in (-1, 1) if reste else (0,):
                    y = debut + large * (0.5 + 0.5 * s * reste) + fuit * f
                    p = crin(y, tombe * f, leve if f >= 0 else 0.002)
                    envers = crin(y, tombe * f, leve - 0.004 if f >= 0 else 0.0) if fine else p - v3(cote * 0.004 if f else 0, 0, 0)
                    # La matière s'étire le long de la mèche : ses taches y font des crins.
                    rang.append((p, envers, case(robe[0], 0.5 + 0.22 * s, la + 0.10 * f)))
                rangs.append(rang)
            _meche(F, rangs, ton, cote > 0, fine)


def _toupet(F, S, crane, robe, n, graine):
    """Le toupet d'un cheval : il part de la crinière, passe entre les oreilles et se couche sur le front, par-dessus la bride."""
    a, d, bas, cote, _ = crane
    tirage, r, haut = random.Random(graine), np.linspace(0, 0.3, 151), v3(0, 0, 1)
    # Du haut de la nuque, sous la crinière, au milieu du front : où l'on en est le long de la tête, de combien on vise vers le front, ce
    # que la mèche s'écarte de la peau, ce qui reste de sa largeur.
    tours = ((-0.045, 0.0, 0.0, 0.8), (0.0, 0.5, 0.009, 1), (0.045, 1.0, 0.014, 1), (0.10, 1.0, 0.020, 0.9), (0.15, 1.0, 0.018, 0.6), (0.20, 1.0, 0.010, 0))
    for m, (au_bord, large, long) in enumerate(((0.0, 0.030, 1.0), (-0.022, 0.022, 0.78), (0.022, 0.022, 0.85)) if n == 0 else ((0.0, 0.048, 1.0),)):
        rangs, la = [], tirage.uniform(0.1, 0.8)
        for k, (t, vise, leve, reste) in enumerate(tours if n == 0 else (*tours[:3], *tours[4:])):
            sens, rang = g.unitaire(haut * (1 - vise) - bas * vise), []
            for s in (-1, 1) if reste else (0,):
                p = a + d * (t * long if t > 0 else t) + cote * (au_bord * (1 + 4 * max(0.0, t)) + large * s * reste)
                dedans = np.where(S.distance(p + r[:, None] * sens) < 0)[0]
                # Les bords du toupet se couchent sur le front ; la mèche du milieu passe par-dessus les deux autres.
                ecart = leve * (0.75 if s * au_bord > 0 else 1) + (0.004 if n == 0 else 0.012) * (m == 0 and k > 0)
                p = p + sens * (float(r[dedans[-1]] if len(dedans) else 0) + ecart)
                rang.append((p, p - sens * 0.004, case(robe[0], 0.5 + 0.22 * s, la + 0.02 * k)))
            rangs.append(rang)
        _meche(F, rangs, robe[1] + tirage.uniform(0, 0.12), True)


# ---------- Les vaches et les bœufs ----------

def _tronc_de_bovin(S, z=0.0, gras=1.0):
    S.boule((0, 0.04, 0.85 + z), (0.28 * gras, 0.64, 0.295))
    S.boule((0, 0.12, 0.76 + z), (0.30 * gras, 0.44, 0.27))
    S.boule((0, -0.44, 0.87 + z), (0.215 * gras, 0.29, 0.335), "corps", 0.08)
    S.membre([(0, -0.46, 1.135 + z), (0, -0.1, 1.085 + z), (0, 0.44, 1.105 + z), (0, 0.76, 1.06 + z)], [0.07, 0.055, 0.06, 0.05], "corps", 0.10)
    S.boule((0, 0.56, 0.93 + z), (0.215 * gras, 0.24, 0.22), "corps", 0.09)
    S.os((0.05, 0.42, 1.06 + z), (0.185, 0.40, 1.045 + z), 0.05, 0.045, "corps", 0.11, miroir=True)
    S.os((0.04, 0.70, 1.02 + z), (0.09, 0.76, 0.98 + z), 0.055, 0.05, "corps", 0.10, miroir=True)
    S.boule((0, -0.60, 0.70 + z), (0.115, 0.15, 0.17), "corps", 0.08)


def _pattes_de_bovin(S, avant, arriere, gras=1.0):
    """Quatre pattes ; `avant` et `arriere` donnent, à droite puis à gauche, de combien le pied s'écarte de l'aplomb."""
    pieds = []
    for x, pas in zip((0.165, -0.165), avant):
        S.boule((x, -0.43, 0.85), (0.085 * gras, 0.15, 0.24), "corps", 0.07)
        y = -0.45 + pas
        S.patte([(x, -0.47, 0.72), (x * 0.93, -0.445 + pas * 0.45, 0.45), (x * 0.92, -0.45 + pas * 0.5, 0.39), (x * 0.92, y + 0.005, 0.14), (x * 0.92, y, 0.10), (x * 0.92, y - 0.03, 0.045)],
                [0.105 * gras, 0.060, 0.057, 0.037, 0.047, 0.046])
        pieds.append((x * 0.92, y - 0.045))
    for x, pas in zip((0.165, -0.165), arriere):
        S.boule((x * 0.98, 0.49, 0.80), (0.105 * gras, 0.215, 0.27), "corps", 0.07)
        y = 0.62 + pas
        S.patte([(x * 1.05, 0.46, 0.66), (x * 0.94, 0.66 + pas * 0.4, 0.46), (x * 0.94, 0.675 + pas * 0.5, 0.40), (x * 0.94, y + 0.01, 0.14), (x * 0.94, y, 0.10), (x * 0.94, y - 0.03, 0.045)],
                [0.115 * gras, 0.058, 0.054, 0.038, 0.047, 0.046])
        pieds.append((x * 0.94, y - 0.045))
    return pieds


def _tete_de_bovin(S, nuque, mufle, large=1.0):
    a, d, bas, _cote, l = _crane(nuque, mufle)
    S.membre([a, a + d * l * 0.40], [0.112 * large, 0.098 * large], "tete", 0.05, 0.98)
    S.membre([a + d * l * 0.40, a + d * l * 0.95], [0.094 * large, 0.076 * large], "tete", 0.04, 0.98)
    S.membre([a + d * l * 0.16 + bas * 0.085, a + d * l * 0.74 + bas * 0.050], [0.060 * large, 0.042 * large], "tete", 0.04, 0.9)
    S.boule(tuple(a + d * l * 1.0 + bas * 0.006), (0.084 * large, 0.052, 0.064), "mufle", 0.03)
    S.tete = ([a - d * 0.05 + bas * 0.01, a + d * (l + 0.045) + bas * 0.015], [0.128 * large, 0.088 * large])


LYRE = [(0.07, 0.05, 0.0), (0.155, 0.075, 0.01), (0.225, 0.115, 0.04), (0.265, 0.19, 0.055), (0.255, 0.28, 0.04), (0.225, 0.36, 0.01)]


def _face_de_bovin(F, crane, n, robe, cornes=1.0):
    a, d, bas, cote, l = crane
    _cornes(F, crane, n, [(x * (0.4 + 0.6 * cornes), h * cornes, q) for x, h, q in LYRE], [0.032, 0.029, 0.025, 0.019, 0.011, 0.002])
    if n == 2:
        return
    for s in (-1, 1):
        pied = a + cote * s * 0.09 + d * 0.01 - bas * 0.005
        _oreille(F, pied, pied + cote * s * 0.175 - d * 0.045 + bas * 0.02, 0.105, d * 0.9 - bas * 0.3, robe, n, "soies")
        if n == 0:
            perle(F, a + d * l * 0.33 + cote * s * 0.093 - bas * 0.025, 0.020, cote * s - bas * 0.2 + d * 0.15, 6)
            perle(F, a + d * (l + 0.036) + cote * s * 0.032 - bas * 0.018, 0.013, d + cote * s * 0.5, 4)


def _queue_de_bovin(F, n, points, robe, houppe=("robe_baie", 0.0)):
    if n == 2:
        return
    k, r = (5 if n == 0 else 3), [0.032, 0.024, 0.017, 0.013]
    p = [v3(*q) for q in points]
    fuseau(F, p, r[:len(p)], k, *robe, ((0.3, 0.9), (0.6, 0.2)), bouts=(False, False))
    f = g.unitaire(p[-1] - p[-2])
    fuseau(F, [p[-1] - f * 0.02, p[-1] + f * 0.09, p[-1] + f * 0.27 + (0.012, 0, 0)], [0.012, 0.038, 0.005], k, *houppe, ((0.3, 0.8), (0.6, 0.2)), bouts=(False, False))


def _vache_debout():
    S = Sculpture(0.022, 0.06)
    _tronc_de_bovin(S)
    S.membre([(0, -0.55, 0.98), (0, -0.78, 1.07), (0, -0.98, 1.14)], [0.21, 0.165, 0.122], "corps", 0.07, 0.68)
    S.membre([(0, -0.66, 0.75), (0, -0.84, 0.89), (0, -0.97, 1.0)], [0.080, 0.060, 0.045], "corps", 0.07, 0.5)
    _tete_de_bovin(S, (0.0, -1.05, 1.185), (0.05, -1.37, 0.955))
    S.pieds = _pattes_de_bovin(S, (-0.05, 0.07), (0.09, -0.08))
    S.boule((0, 0.36, 0.52), (0.125, 0.15, 0.10), "pis", 0.04)
    return S


def vache_debout(F, n, graine):
    """Une vache rousse, debout, la tête haute."""
    bete = corps("vache_1", _vache_debout, n, (1560, 560, 72))
    poser(F, bete, n, {None: ("robe_rousse", 0.6), "patte": ("robe_rousse", 0.25), "mufle": ("robe_baie", 0.2), "pis": ("soies", 0.7)}, (2.7, 1.3) if n else (1.2, 1.3), 0.35)
    _face_de_bovin(F, _crane((0.0, -1.05, 1.185), (0.05, -1.37, 0.955)), n, ("robe_rousse", 0.4))
    _queue_de_bovin(F, n, [(0, 0.79, 1.05), (0.015, 0.87, 0.98), (0.035, 0.91, 0.76), (0.05, 0.89, 0.56)], ("robe_rousse", 0.4))
    for p in bete[3].pieds:
        _sabot(F, p, 0.055, 0.062, n, True)


def _vache_au_pre():
    S = Sculpture(0.022, 0.06)
    _tronc_de_bovin(S, 0.0, 1.04)
    S.membre([(0, -0.55, 0.94), (0.01, -0.84, 0.74), (0.03, -1.04, 0.50)], [0.20, 0.145, 0.112], "corps", 0.07, 0.68)
    S.membre([(0, -0.62, 0.68), (0.02, -0.84, 0.54)], [0.07, 0.045], "corps", 0.06, 0.5)
    _tete_de_bovin(S, (0.035, -1.08, 0.41), (0.085, -1.245, 0.080))
    S.pieds = _pattes_de_bovin(S, (-0.16, 0.10), (-0.05, 0.12), 1.03)
    S.boule((0, 0.36, 0.51), (0.135, 0.16, 0.11), "pis", 0.04)
    return S


def vache_au_pre(F, n, graine):
    """Une vache pie qui broute."""
    bete = corps("vache_0", _vache_au_pre, n, (1800, 560, 72))
    poser(F, bete, n, {None: ("robe_pie", 0.6), "mufle": ("robe_baie", 0.4), "pis": ("soies", 0.75), "patte": ("robe_pie", 0.45), **({"tete": ("robe_rousse", 0.3)} if n == 2 else {})}, (2.5, 1.35), 0.55, 0.05, loin=("plume_blanche", 0.6))
    _face_de_bovin(F, _crane((0.035, -1.08, 0.41), (0.085, -1.245, 0.080)), n, ("robe_rousse", 0.35), 0.85)
    _queue_de_bovin(F, n, [(0, 0.79, 1.05), (-0.02, 0.87, 0.97), (-0.07, 0.90, 0.74), (-0.10, 0.86, 0.54)], ("robe_rousse", 0.3))
    for p in bete[3].pieds:
        _sabot(F, p, 0.056, 0.062, n, True)


def _vache_couchee():
    S = Sculpture(0.022, 0.06)
    S.sol = -0.02
    S.boule((0.0, 0.05, 0.38), (0.31, 0.64, 0.31))
    S.boule((-0.03, 0.12, 0.27), (0.36, 0.48, 0.27), "corps", 0.08)
    S.boule((0, -0.42, 0.42), (0.22, 0.29, 0.33), "corps", 0.08)
    S.membre([(0, -0.46, 0.69), (0, -0.1, 0.645), (0, 0.42, 0.66), (0, 0.74, 0.56)], [0.07, 0.055, 0.06, 0.05], "corps", 0.10)
    S.boule((0.02, 0.54, 0.43), (0.24, 0.26, 0.24), "corps", 0.08)
    S.os((0.05, 0.42, 0.61), (0.185, 0.41, 0.59), 0.05, 0.045, "corps", 0.11, miroir=True)
    S.boule((0, -0.62, 0.25), (0.13, 0.16, 0.18), "corps", 0.08)
    S.membre([(0, -0.52, 0.52), (-0.02, -0.76, 0.68), (-0.05, -0.95, 0.80)], [0.20, 0.155, 0.118], "corps", 0.07, 0.68)
    S.membre([(0, -0.66, 0.32), (-0.03, -0.84, 0.52), (-0.05, -0.95, 0.66)], [0.075, 0.055, 0.04], "corps", 0.07, 0.5)
    _tete_de_bovin(S, (-0.055, -1.00, 0.84), (-0.16, -1.31, 0.635))
    # Les jambes de devant se replient sous le poitrail ; la cuisse droite s'étale, son pied revient vers l'avant.
    S.membre([(0.18, -0.46, 0.34), (0.20, -0.74, 0.15), (0.195, -0.80, 0.085)], [0.10, 0.062, 0.056], "patte", 0.05)
    S.membre([(0.195, -0.80, 0.075), (0.17, -0.56, 0.055), (0.16, -0.47, 0.045)], [0.046, 0.040, 0.045], "patte", 0.02)
    S.membre([(-0.18, -0.46, 0.34), (-0.21, -0.70, 0.14), (-0.21, -0.76, 0.08)], [0.10, 0.062, 0.056], "patte", 0.05)
    S.boule((0.23, 0.44, 0.32), (0.13, 0.24, 0.22), "corps", 0.07)
    S.membre([(0.32, 0.26, 0.22), (0.37, 0.56, 0.13), (0.385, 0.66, 0.085)], [0.10, 0.062, 0.055], "patte", 0.05)
    S.membre([(0.385, 0.66, 0.075), (0.40, 0.40, 0.055), (0.40, 0.31, 0.048)], [0.047, 0.040, 0.046], "patte", 0.02)
    S.boule((-0.24, 0.42, 0.27), (0.12, 0.25, 0.20), "corps", 0.07)
    S.membre([(-0.30, 0.30, 0.12), (-0.33, 0.10, 0.055)], [0.06, 0.045], "patte", 0.03)
    return S


def vache_couchee(F, n, graine):
    """Une vache rousse couchée, qui rumine."""
    bete = corps("vache_2", _vache_couchee, n, (1440, 580, 118))
    poser(F, bete, n, {None: ("robe_rousse", 0.55), "patte": ("robe_rousse", 0.25), "mufle": ("robe_baie", 0.2)}, (2.6, 1.0) if n else (1.2, 1.0), 0.35, 0.05)
    _face_de_bovin(F, _crane((-0.055, -1.00, 0.84), (-0.16, -1.31, 0.635)), n, ("robe_rousse", 0.35), 0.9)
    _queue_de_bovin(F, n, [(0.02, 0.78, 0.50), (0.06, 0.87, 0.30), (0.17, 0.88, 0.08), (0.34, 0.80, 0.035)], ("robe_rousse", 0.35))
    if n < 2:
        for x, y in ((0.40, 0.27), (0.158, -0.43)):
            _sabot(F, (x, y), 0.05, 0.08, n, True)


def _boeuf():
    S = Sculpture(0.024, 0.06)
    _tronc_de_bovin(S, 0.02, 1.14)
    S.boule((0, -0.50, 1.08), (0.15, 0.22, 0.17), "corps", 0.09)  # la bosse du cou, là où tire le joug
    S.membre([(0, -0.55, 0.99), (0, -0.82, 1.04), (0, -1.04, 1.06)], [0.225, 0.178, 0.130], "corps", 0.07, 0.72)
    S.membre([(0, -0.66, 0.74), (0, -0.88, 0.84), (0, -1.02, 0.92)], [0.085, 0.06, 0.04], "corps", 0.07, 0.5)
    _tete_de_bovin(S, (0.0, -1.12, 1.095), (0.0, -1.43, 0.79), 1.08)
    S.pieds = _pattes_de_bovin(S, (-0.08, 0.06), (0.08, -0.10), 1.12)
    return S


def boeufs(F, n, graine):
    """Une paire de bœufs de front, liés au même joug par les cornes."""
    bete = corps("boeufs", _boeuf, n, (1330, 430, 66))
    crane = _crane((0.0, -1.12, 1.095), (0.0, -1.43, 0.79))
    for s in (-1, 1):
        B = g.Forme()
        poser(B, bete, n, {None: ("robe_rousse", 0.35 if s < 0 else 0.75), "patte": ("robe_rousse", 0.15 if s < 0 else 0.5), "mufle": ("robe_baie", 0.2)}, (2.7, 1.3), 0.35)
        _face_de_bovin(B, crane, n, ("robe_rousse", 0.3), 1.1)
        _queue_de_bovin(B, n, [(0, 0.80, 1.07), (0.015, 0.88, 0.99), (0.035, 0.92, 0.76), (0.05, 0.90, 0.54)], ("robe_rousse", 0.35))
        for p in bete[3].pieds:
            _sabot(B, p, 0.060, 0.064, n, True)
        F.ajouter(B, (s * 0.46, 0, 0), miroir=s < 0)
    # Le joug : une pièce de bois creusée au-dessus de chaque nuque, et ses courroies.
    y, z = -1.045, 1.215
    axe = [(-0.82, -0.045, 0.042), (-0.72, 0.0, 0.058), (-0.60, 0.035, 0.062), (-0.46, 0.055, 0.050), (-0.32, 0.030, 0.062), (-0.15, -0.015, 0.066), (0.0, -0.030, 0.074)]
    axe += [(-x, h, q) for x, h, q in axe[-2::-1]]
    if n:
        axe = axe[::2] if n == 1 else [axe[0], axe[3], axe[6], axe[9], axe[-1]]
    g.tube(F, [(x, y, z + h) for x, h, _ in axe], [q for *_, q in axe], (8, 5, 3)[n], "poutre", n, graine, bouts=(True, True), couche_bout="poutre", variation=0.75, usure=0.2, tour_uv=0.4)
    if n == 0:
        a, d, bas, cote, l = crane
        for s in (-1, 1):
            o = v3(s * 0.46, 0, 0)
            for t in (0.10, 0.17):
                p = [a + d * l * t + cote * c * 0.115 - bas * h for c, h in ((-1, 0.02), (-0.6, 0.095), (0, 0.118), (0.6, 0.095), (1, 0.02))]
                fuseau(F, [q + o for q in p], [0.013] * 5, 4, "cuir", 0.3, bouts=(False, False))
            for x in (-0.13, 0.13):  # la courroie qui serre la corne au bois
                p = [v3(x + s * 0.46, y, z + 0.045) + v3(0, 0.072 * math.sin(q), 0.072 * math.cos(q)) for q in (2 * math.pi * i / 7 for i in range(8))]
                fuseau(F, p, [0.011] * 8, 3, "cuir", 0.2, bouts=(False, False))


# ---------- Les chevaux et la mule ----------

def _tronc_de_cheval(S, e=1.0):
    """Le tronc et les quatre membres hauts d'un cheval, au garrot de 1,45 m quand e vaut 1."""
    S.boule((0, -0.05 * e, 1.085 * e), (0.245 * e, 0.53 * e, 0.290 * e))
    S.boule((0, 0.06 * e, 1.02 * e), (0.250 * e, 0.39 * e, 0.265 * e))
    S.boule((0, -0.46 * e, 1.09 * e), (0.200 * e, 0.27 * e, 0.34 * e), "corps", 0.08)
    S.boule((0, 0.45 * e, 1.165 * e), (0.230 * e, 0.275 * e, 0.255 * e), "corps", 0.08)
    S.boule((0, 0.565 * e, 1.07 * e), (0.195 * e, 0.185 * e, 0.24 * e), "corps", 0.08)
    S.membre([(0, -0.44 * e, 1.375 * e), (0, -0.20 * e, 1.325 * e), (0, 0.08 * e, 1.315 * e), (0, 0.38 * e, 1.365 * e)], [0.075 * e, 0.06 * e, 0.06 * e, 0.075 * e], "corps", 0.10)
    S.boule((0, -0.66 * e, 1.05 * e), (0.165 * e, 0.12 * e, 0.20 * e), "corps", 0.08)


def _pattes_de_cheval(S, avant, arriere, e=1.0, repos=False):
    pieds = []
    for x, pas in zip((0.145 * e, -0.145 * e), avant):
        S.boule((x, -0.45 * e, 1.06 * e), (0.078 * e, 0.15 * e, 0.27 * e), "corps", 0.07)
        y = -0.47 * e + pas
        S.patte([(x, -0.49 * e, 0.91 * e), (x * 0.93, -0.465 * e + pas * 0.45, 0.57 * e), (x * 0.92, -0.47 * e + pas * 0.5, 0.50 * e), (x * 0.92, y + 0.01, 0.20 * e), (x * 0.92, y, 0.155 * e), (x * 0.92, y - 0.05 * e, 0.07 * e)],
                [0.110 * e, 0.064 * e, 0.058 * e, 0.038 * e, 0.049 * e, 0.047 * e])
        pieds.append((x * 0.92, y - 0.055 * e))
    for k, (x, pas) in enumerate(zip((0.150 * e, -0.150 * e), arriere)):
        S.boule((x, 0.42 * e, 0.99 * e), (0.108 * e, 0.225 * e, 0.33 * e), "corps", 0.07)
        y = 0.575 * e + pas
        leve = 0.03 * e if repos and k == 1 else 0.0  # une hanche au repos : le pied ne pose que la pince
        S.patte([(x, 0.40 * e, 0.86 * e), (x * 0.92, 0.61 * e + pas * 0.4, 0.60 * e), (x * 0.92, 0.635 * e + pas * 0.5, 0.53 * e), (x * 0.92, y + 0.015, 0.21 * e + leve), (x * 0.92, y, 0.16 * e + leve), (x * 0.92, y - 0.05 * e, 0.07 * e + leve * 0.4)],
                [0.135 * e, 0.068 * e, 0.058 * e, 0.040 * e, 0.050 * e, 0.047 * e])
        pieds.append((x * 0.92, y - 0.055 * e))
    return pieds


def _tete_de_cheval(S, nuque, nez, e=1.0):
    a, d, bas, _cote, l = _crane(nuque, nez)
    S.membre([a, a + d * l * 0.30], [0.088 * e, 0.092 * e], "tete", 0.05, 0.84)
    S.membre([a + d * l * 0.30, a + d * l * 0.92], [0.086 * e, 0.054 * e], "tete", 0.04, 0.82)
    S.boule(tuple(a + d * l * 0.22 + bas * 0.085 * e), (0.058 * e, 0.095 * e, 0.095 * e), "tete", 0.05)
    S.membre([a + d * l * 0.40 + bas * 0.075 * e, a + d * l * 0.86 + bas * 0.045 * e], [0.045 * e, 0.032 * e], "tete", 0.04, 0.85)
    S.boule(tuple(a + d * l * 0.98 + bas * 0.012 * e), (0.056 * e, 0.052 * e, 0.056 * e), "nez", 0.03)
    S.tete = ([a - d * 0.06 * e + bas * 0.02, a + d * (l + 0.04 * e) + bas * 0.015], [0.118 * e, 0.066 * e])


def _face_de_cheval(F, crane, n, robe, e=1.0, oreille=0.15):
    a, d, bas, cote, l = crane
    if n == 2:
        for s in (-1, 1):
            pied = a + cote * s * 0.050 * e - bas * 0.065 * e
            lame(F, [pied + d * 0.03 * e, pied - d * 0.03 * e, pied - bas * oreille * e * 0.85 - d * oreille * e * 0.5 + cote * s * oreille * 0.18], robe[0], [(0.3, 0.3), (0.6, 0.3), (0.5, 0.6)], robe[1])
        return
    for s in (-1, 1):
        pied = a + cote * s * 0.050 * e - bas * 0.065 * e - d * 0.01
        _oreille(F, pied, pied - bas * oreille * e * 0.80 - d * oreille * e * 0.55 + cote * s * oreille * 0.18, 0.062 * e, d * 0.8 + cote * s * 0.5, robe, n, "robe_baie")
        if n == 0:
            perle(F, a + d * l * 0.28 + cote * s * 0.074 * e - bas * 0.030 * e, 0.020 * e, cote * s - bas * 0.25, 6)
            perle(F, a + d * (l * 0.98 + 0.030 * e) + cote * s * 0.032 * e - bas * 0.018 * e, 0.014 * e, d * 0.6 + cote * s, 5)


def _queue_de_cheval(F, n, ou, robe, e=1.0, vers=0.05):
    a, k = v3(*ou), (7 if n == 0 else 4 if n == 1 else 3)
    p = [a, a + (0, 0.085 * e, 0.0), a + (vers * 0.4, 0.145 * e, -0.16 * e), a + (vers * 0.8, 0.150 * e, -0.45 * e), a + (vers, 0.125 * e, -0.78 * e)]
    r = [0.030 * e, 0.042 * e, 0.056 * e, 0.062 * e, 0.012 * e]
    if n == 2:
        p, r = [p[0], p[2], p[4]], [r[0], r[2], r[4]]
    fuseau(F, p, r, k, *robe, ((0.2, 0.95), (0.8, 0.05)), bouts=(False, False))


COU_BAS = [(0, -0.56, 1.20), (0, -0.86, 1.40), (0, -1.08, 1.53)]


def _cheval_au_repos():
    S = Sculpture(0.022, 0.06)
    _tronc_de_cheval(S)
    S.membre(COU_BAS, [0.245, 0.172, 0.118], "corps", 0.07, 0.56)
    _tete_de_cheval(S, (0.0, -1.13, 1.555), (0.05, -1.47, 1.135))
    S.pieds = _pattes_de_cheval(S, (0.02, -0.05), (0.02, -0.14), 1.0, True)
    return S


def cheval_au_repos(F, n, graine):
    """Un cheval bai qui attend, une hanche basse, son licol de corde aux joues."""
    bete = corps("cheval_0", _cheval_au_repos, n, (1430, 500, 64))
    noir = ("charbon", 0.35)
    poser(F, bete, n, {None: ("robe_baie", 0.75), "patte": ("robe_baie", 0.55), "nez": ("robe_baie", 0.05)}, (2.9, 1.7) if n else (1.6, 1.7), 0.3, 0.02, bas=(0.58, "charbon", 0.35))
    crane = _crane((0.0, -1.13, 1.555), (0.05, -1.47, 1.135))
    a, d, bas, cote, l = crane
    _face_de_cheval(F, crane, n, ("robe_baie", 0.6))
    _queue_de_cheval(F, n, (0, 0.69, 1.285), noir)
    if n < 2:
        crete = (-0.48, -0.64, -0.80, -0.96, -1.12)
        _criniere(F, bete[3], COU_BAS, crete, (0.21, 0.26, 0.26, 0.22), noir, n, graine, 1, True)
        _criniere(F, bete[3], COU_BAS, crete, (0.13, 0.16, 0.16, 0.14), noir, n, graine + 1, -1, True)
        _toupet(F, bete[3], crane, noir, n, graine + 2)
        for p in bete[3].pieds:
            _sabot(F, p, 0.062, 0.075, n)
    if n == 0:
        corde = ("osier", 0.55)
        for t, r, h in ((0.60, 0.075, 0.085), (0.13, 0.090, 0.105)):  # la muserolle, la têtière
            o = a + d * l * t + bas * (0.022 if t > 0.5 else 0.03)
            fuseau(F, [o + cote * r * 1.02 * math.cos(q) + bas * h * 1.12 * math.sin(q) for q in (2 * math.pi * i / 10 for i in range(11))], [0.0085] * 11, 4, *corde, bouts=(False, False))
        for s in (-1, 1):
            fuseau(F, [a + d * l * 0.60 + cote * s * 0.076 + bas * 0.022, a + d * l * 0.14 + cote * s * 0.090 + bas * 0.045], [0.0085] * 2, 4, *corde, bouts=(False, False))
        b = a + d * l * 0.60 + bas * 0.118
        fuseau(F, [b, b + (0.01, 0.05, -0.16), b + (0.03, 0.02, -0.42), b + (0.05, -0.03, -0.70)], [0.009] * 4, 4, *corde, bouts=(False, True))


COU_HAUT = [(0, -0.55, 1.22), (0, -0.83, 1.50), (0, -1.00, 1.68)]


def _cheval_selle():
    S = Sculpture(0.022, 0.06)
    _tronc_de_cheval(S)
    S.membre(COU_HAUT, [0.245, 0.172, 0.118], "corps", 0.07, 0.56)
    _tete_de_cheval(S, (0.0, -1.055, 1.725), (-0.05, -1.43, 1.36))
    S.pieds = _pattes_de_cheval(S, (-0.04, 0.05), (0.08, -0.05))
    return S


def cheval_selle(F, n, graine):
    """Un cheval gris de seigneur, sa housse armoriée, sa selle à hauts arçons."""
    bete = corps("cheval_1", _cheval_selle, n, (930, 380, 50))
    crin = ("plume_blanche", 0.35)
    poser(F, bete, n, {None: ("robe_grise", 0.85), "patte": ("robe_grise", 0.6), "nez": ("robe_grise", 0.0)}, (2.9, 1.8) if n else (1.6, 1.8), 0.3, 0.02, bas=(0.52, "robe_grise", 0.1))
    crane = _crane((0.0, -1.055, 1.725), (-0.05, -1.43, 1.36))
    a, d, bas, cote, l = crane
    _face_de_cheval(F, crane, n, ("robe_grise", 0.6))
    _queue_de_cheval(F, n, (0, 0.69, 1.285), crin, 1.0, -0.05)
    if n < 2:
        crete = (-0.44, -0.59, -0.74, -0.89, -1.04)
        _criniere(F, bete[3], COU_HAUT, crete, (0.21, 0.26, 0.26, 0.22), crin, n, graine, 1, True)
        _criniere(F, bete[3], COU_HAUT, crete, (0.12, 0.15, 0.15, 0.13), crin, n, graine + 1, -1, True)
        _toupet(F, bete[3], crane, crin, n, graine + 2)
        for p in bete[3].pieds:
            _sabot(F, p, 0.062, 0.075, n)
    _housse(F, n, bete[3], graine)
    # La selle : un siège entre deux arçons relevés, un étrier de chaque côté ; de loin, une bosse de cuir.
    if n == 2:
        a, b = ([v3(x, y, z) for x, z in ((-0.26, 1.27), (0.0, haut), (0.26, 1.27))] for y, haut in ((-0.29, 1.53), (0.17, 1.56)))
        for i in range(2):
            F.plaque([a[i], a[i + 1], b[i + 1], b[i]], "couleurs", [case("cuir", u, w) for u, w in ((0.1, 0.2), (0.9, 0.2), (0.9, 0.8), (0.1, 0.8))], 0.4, 0.0, True)
    else:
        k, e = (6, 0.0) if n == 0 else (3, 0.016)  # e : ce dont la housse s'écarte de la peau
        for y, h, r in ((-0.25, 0.17, 0.040), (0.13, 0.20, 0.045)):
            arc = [v3(math.sin(t) * 0.215, y + (0.03 if y > 0 else -0.03) * math.cos(t), 1.25 + math.cos(t) * (0.13 + h * 0.75)) for t in (math.pi * (-0.42 + 0.84 * i / k) for i in range(k + 1))]
            fuseau(F, arc, [r * 0.55] + [r] * (k - 1) + [r * 0.55], 5 if n == 0 else 3, "cuir", 0.35, bouts=(True, True))
        siege = [[v3(math.sin(t) * 0.20, y, z + e + math.cos(t) * 0.125) for t in (math.pi * (-0.46 + 0.92 * i / 4) for i in range(5))] for y, z in ((-0.24, 1.318), (-0.12, 1.292), (0.02, 1.290), (0.13, 1.318))]
        for r0, r1 in zip(siege, siege[1:]):
            for i in range(4):
                F.plaque([r0[i], r1[i], r1[i + 1], r0[i + 1]][::-1], "couleurs", [case("cuir", u, w) for u, w in ((i / 4, 0.2), (i / 4, 0.8), ((i + 1) / 4, 0.8), ((i + 1) / 4, 0.2))][::-1], 0.55, 0.0, True)
        for s in (-1, 1):
            lame(F, [(s * (x + e), y, z) for x, y, z in ((0.262, -0.06, 1.24), (0.262, 0.0, 1.24), (0.285, 0.0, 0.80), (0.285, -0.05, 0.80))][::s], "cuir", [(0.4, 0.9), (0.6, 0.9), (0.6, 0.1), (0.4, 0.1)][::s], 0.3, 0.008)
            if n == 0:
                fuseau(F, [v3(s * 0.287, -0.025 + 0.055 * math.sin(t), 0.735 - 0.06 * math.cos(t) * 1.1) for t in (math.pi * (0.15 + 1.7 * i / 7 + 1) for i in range(8))], [0.009] * 8, 4, "charbon", 0.9, bouts=(True, True))
    if n == 0:
        # La bride, ses rênes posées sur l'encolure.
        rouge = ("garance", 0.25)
        for t, r, h in ((0.58, 0.075, 0.085), (0.13, 0.090, 0.105)):
            o = a + d * l * t + bas * (0.022 if t > 0.5 else 0.03)
            fuseau(F, [o + cote * r * 1.02 * math.cos(q) + bas * h * 1.12 * math.sin(q) for q in (2 * math.pi * i / 10 for i in range(11))], [0.0085] * 11, 4, *rouge, bouts=(False, False))
        for s in (-1, 1):
            fuseau(F, [a + d * l * 0.84 + cote * s * 0.064 + bas * 0.03, a + d * l * 0.14 + cote * s * 0.090 + bas * 0.045], [0.0085] * 2, 4, *rouge, bouts=(False, False))
            fuseau(F, [a + d * l * 0.84 + cote * s * 0.066 + bas * 0.03, v3(s * 0.140, -0.98, 1.47), v3(s * 0.160, -0.68, 1.42), v3(s * 0.085, -0.42, 1.475), v3(s * 0.03, -0.28, 1.49)], [0.0075] * 5, 4, *rouge, bouts=(False, False))


def _housse(F, n, S, graine, nom="livree_gueules"):
    """Une housse armoriée qui pend sur les flancs, de la croupe au garrot ; son bord bat un peu au vent."""
    ny, nt = ((9, 12), (5, 6), (2, 4))[n]
    y0, y1, chute = -0.36, 0.56, 0.66
    nu, ecart = S.sans("patte"), (0.0, 0.014, 0.052)[n]

    def contour(y):
        """Le tour du dos en ce point, de gauche à droite : ce que la peau donne, puis l'aplomb sous le ventre."""
        pts, z = [], np.arange(1.46, 0.62, -0.01)
        jeu = ecart + (0.014 if n < 2 else 0.045) * min(1.0, max(0.0, (y - 0.12) / 0.12))  # la peau, réduite, fait des angles sur la croupe
        rayon = np.linspace(0, 0.34, 60)
        for zz in z:
            d = nu.distance(np.stack([rayon, np.full(60, y), np.full(60, zz)], 1))
            dedans = np.where(d < 0)[0]
            if len(dedans):
                pts.append((float(rayon[dedans[-1]]), float(zz)))
        large = 0.0
        demi = [(0.0, pts[0][1] + 0.014 + jeu)]
        for x, zz in pts:
            large = max(large, x)
            demi.append((large + 0.016 + jeu, zz + 0.006 + jeu))
        s = np.concatenate([[0], np.cumsum([math.dist(p, q) for p, q in zip(demi, demi[1:])])])
        return demi, s
    grille = []
    for j in range(ny + 1):
        v = j / ny
        y = y0 + (y1 - y0) * v
        demi, s = contour(y)
        ligne = []
        for i in range(nt + 1):
            u = 2 * i / nt - 1
            q = abs(u) * chute
            x = float(np.interp(q, s, [p[0] for p in demi]))
            z = float(np.interp(q, s, [p[1] for p in demi]))
            pli = 0.012 * math.sin(v * 17 + u * 2) * max(0.0, abs(u) - 0.45) / 0.55 if n < 2 else 0.0
            ligne.append((v3(math.copysign(x + pli, u) if u else 0.0, y, z), (u + 1) / 2, v, max(0.0, abs(u) - 0.6) * 0.30))
        grille.append(ligne)
    for sens in (1, -1) if n < 2 else (1,):
        ids = [[F.sommet(p[0] - v3(math.copysign(0.004, p[0][0]) if sens < 0 else 0, 0, 0.004 if sens < 0 else 0)) for p in ligne] for ligne in grille]
        for j in range(ny):
            for i in range(nt):
                quatre = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))
                quatre = quatre if sens > 0 else (quatre[0], *quatre[:0:-1])  # la doublure se coupe par la même diagonale
                F.interieur = tuple(grille[a][b][3] for a, b in quatre)
                # Un meuble du blason sur chaque flanc : la case fait le tour une fois par côté.
                F.face([ids[a][b] for a, b in quatre], "couleurs", [case(nom, grille[a][b][2], 1 - abs(2 * grille[a][b][1] - 1)) for a, b in quatre], 0.55, 0.0, True)
    F.interieur = 0.0


def _mule():
    e = 0.93
    S = Sculpture(0.021, 0.06)
    _tronc_de_cheval(S, e)
    S.membre([(0, -0.52, 1.10), (0, -0.78, 1.28), (0, -0.98, 1.40)], [0.205, 0.145, 0.102], "corps", 0.07, 0.58)
    _tete_de_cheval(S, (0.0, -1.03, 1.43), (0.03, -1.37, 1.05), e)
    S.pieds = _pattes_de_cheval(S, (0.03, -0.06), (-0.04, 0.08), e)
    return S


def mulet_bate(F, n, graine):
    """Une mule grise sous son bât : un panier de chaque côté, des sacs par-dessus."""
    bete = corps("mulet_bate", _mule, n, (1250, 390, 36))
    poser(F, bete, n, {None: ("robe_grise", 0.45), "patte": ("robe_grise", 0.2), "nez": ("laine", 0.5)}, (2.7, 1.6), 0.3, 0.02, bas=(0.46, "robe_grise", 0.0))
    crane = _crane((0.0, -1.03, 1.43), (0.03, -1.37, 1.05))
    _face_de_cheval(F, crane, n, ("robe_grise", 0.2), 0.93, 0.27)
    if n < 2:
        _queue_de_bovin(F, n, [(0, 0.64, 1.20), (0.01, 0.72, 1.10), (0.03, 0.74, 0.86), (0.04, 0.72, 0.66)], ("robe_grise", 0.2), ("charbon", 0.4))
        for p in bete[3].pieds:
            _sabot(F, p, 0.052, 0.07, n)
    # Le bât : une couverture, deux croix de bois, les paniers pendus aux croix.
    k = (6, 4, 0)[n]
    tour = [] if n == 2 else [(math.sin(t) * 0.275, 0.985 + math.cos(t) * 0.290) for t in (math.pi * (-0.56 + 1.12 * i / k) for i in range(k + 1))]
    for (x0, z0), (x1, z1), i in zip(tour, tour[1:], range(k)):
        F.plaque([(x0, -0.37, z0), (x1, -0.37, z1), (x1, 0.34, z1), (x0, 0.34, z0)], "couleurs", [case("haillon", i / k, 0), case("haillon", (i + 1) / k, 0), case("haillon", (i + 1) / k, 1), case("haillon", i / k, 1)], 0.6, 0.0, True)
    if n == 0:
        for y in (-0.24, 0.20):
            for s in (-1, 1):
                g.poutre(F, (s * 0.26, y + 0.02 * s, 1.10), (-s * 0.10, y + 0.02 * s, 1.43), 0.05, 0.035, 1, graine + s, dehors=(0, -1, 0), dos=True, variation=0.6)
    if n < 2:
        for s in (-1, 1):
            g.poutre(F, (s * 0.235, -0.32, 1.13), (s * 0.235, 0.28, 1.13), 0.045, 0.035, 1, graine + 4 + s, dehors=(s, 0, 0), dos=True, variation=0.5)
    for s in (-1, 1):
        if n == 0:
            P = g.Forme()
            panier(P, 1, graine + s, r=0.225, h=0.46, denree="pomme" if s > 0 else "navet", anse=False)
            P.points = [p * (0.74, 1.18, 1.0) for p in P.points]
            F.ajouter(P, (s * 0.425, 0.0, 0.74))
        else:
            c, m = v3(s * 0.425, 0.0, 0.74), 7 if n == 1 else 4
            bord = [[F.sommet(c + (0.166 * f * math.cos(q), 0.265 * f * math.sin(q), z)) for q in (2 * math.pi * (i + 0.5) / m for i in range(m))] for z, f in ((0, 0.78), (0.46, 1.0))]
            for i in range(m):
                q = (i + 1) % m
                F.face((bord[0][i], bord[0][q], bord[1][q], bord[1][i]), "couleurs", (case("osier", i / m, 0.1), case("osier", (i + 1) / m, 0.1), case("osier", (i + 1) / m, 0.6), case("osier", i / m, 0.6)), 0.85, 0.0, True)
            F.face(bord[1], "couleurs", [case("pomme" if s > 0 else "navet", 0.5 + 0.35 * math.cos(q), 0.5 + 0.35 * math.sin(q)) for q in (2 * math.pi * (i + 0.5) / m for i in range(m))], 0.4)
    # Deux sacs pleins en travers, affaissés au milieu, liés au bout.
    for k, (y, a) in enumerate(((-0.15, 0.10), (0.13, -0.13))[:2 if n < 2 else 1]):
        y = y if n < 2 else 0.0
        co, si = math.cos(a), math.sin(a)
        profil = [(-0.37, -0.075, 0.035), (-0.33, -0.055, 0.085), (-0.20, 0.0, 0.140), (0.0, 0.03, 0.135), (0.20, 0.0, 0.142), (0.33, -0.055, 0.090), (0.37, -0.075, 0.030)]
        profil = profil if n == 0 else [profil[i] for i in (0, 2, 4, 6)]
        fuseau(F, [(x * co, y + x * si, 1.455 + h) for x, h, _ in profil], [q * (1.0 if n < 2 else 1.5) for *_, q in profil], (8, 5, 4)[n], "ecru", 0.75 if k else 0.1, ((0.1, 0.1), (0.9, 0.9)), bouts=(True, True))


# ---------- Les moutons et la chèvre ----------

def _pattes_fines(S, avant, arriere, x, ya, yr, h, r=1.0):
    """Les pattes d'un mouton ou d'une chèvre : sèches, à peine coudées. `h` : la hauteur du coude."""
    pieds = []
    for s, pas in zip((1, -1), avant):
        y = ya + pas
        S.patte([(s * x, ya, h), (s * x * 0.95, ya - 0.005 + pas * 0.5, h * 0.55), (s * x * 0.93, y, h * 0.22), (s * x * 0.93, y - 0.012, 0.03)], [0.045 * r, 0.026 * r, 0.018 * r, 0.022 * r], 0.03, 0.012, 1)
        pieds.append((s * x * 0.93, y - 0.018))
    for s, pas in zip((1, -1), arriere):
        y = yr + 0.045 + pas
        S.patte([(s * x, yr, h), (s * x * 0.96, yr + 0.065 + pas * 0.4, h * 0.60), (s * x * 0.94, y + 0.012, h * 0.24), (s * x * 0.94, y, 0.03)], [0.058 * r, 0.028 * r, 0.018 * r, 0.022 * r], 0.03, 0.012, 1)
        pieds.append((s * x * 0.94, y - 0.006))
    return pieds


def _toison(S, z=0.47):
    S.boule((0, 0.02, z), (0.180, 0.33, 0.185))
    S.boule((0, -0.21, z + 0.005), (0.155, 0.17, 0.180), "corps", 0.06)
    S.boule((0, 0.23, z - 0.005), (0.168, 0.16, 0.176), "corps", 0.06)
    S.boucles = (0.030, 0.085)


def _tete_de_mouton(S, nuque, nez):
    a, d, bas, _cote, l = _crane(nuque, nez)
    S.membre([a, a + d * l * 0.45, a + d * l], [0.058, 0.053, 0.037], "tete", 0.03, 0.86)
    S.os(a + d * l * 0.25 + bas * 0.030, a + d * l * 0.92 + bas * 0.016, 0.037, 0.028, "tete", 0.03, 0.85)
    S.boule(tuple(a - bas * 0.035 - d * 0.025), (0.052, 0.055, 0.045), "corps", 0.03)


def _face_de_mouton(F, crane, n, robe):
    a, d, bas, cote, l = crane
    if n == 2:
        return
    for s in (-1, 1):
        pied = a + cote * s * 0.045 + d * 0.012
        _oreille(F, pied, pied + cote * s * 0.105 + bas * 0.035 - d * 0.02, 0.05, d, robe, n)
        if n == 0:
            perle(F, a + d * l * 0.33 + cote * s * 0.044 - bas * 0.012, 0.0115, cote * s - bas * 0.2, 5, "charbon", 0.6)


MOUTONS = {"mouton_0": ((0.01, -0.485, 0.265), (0.03, -0.565, 0.085)), "mouton_1": ((0.0, -0.405, 0.715), (0.035, -0.555, 0.620)), "mouton_2": ((-0.02, -0.365, 0.435), (-0.08, -0.495, 0.350))}


def _mouton(nom):
    def sculpter():
        S = Sculpture(0.0145, 0.045)
        nuque, nez = MOUTONS[nom]
        if nom == "mouton_2":
            S.sol = -0.01
            _toison(S, 0.17)
            S.boule((0, 0.05, 0.10), (0.215, 0.33, 0.12), "corps", 0.05)
            S.membre([(0, -0.25, 0.24), (-0.01, -0.33, 0.36)], [0.118, 0.080], "corps", 0.05)
            for s in (-1, 1):  # les genoux dépassent, la canne repliée dessous
                S.membre([(s * 0.09, -0.27, 0.10), (s * 0.10, -0.41, 0.045)], [0.05, 0.028], "patte", 0.03)
                S.membre([(s * 0.10, -0.41, 0.03), (s * 0.09, -0.28, 0.02)], [0.024, 0.02], "patte", 0.012)
            S.membre([(0.18, 0.20, 0.06), (0.215, 0.02, 0.028)], [0.05, 0.023], "patte", 0.02)
        else:
            _toison(S)
            cou = [(0, -0.28, 0.50), (0.005, -0.42, 0.355)] if nom == "mouton_0" else [(0, -0.27, 0.54), (0, -0.365, 0.655)]
            S.membre(cou, [0.120, 0.080], "corps", 0.05)
            S.pieds = _pattes_fines(S, (-0.05, 0.05) if nom == "mouton_0" else (0.01, -0.03), (0.03, -0.04), 0.085, -0.21, 0.21, 0.34)
        S.os((0, 0.375, S.masses[0][1][2] + 0.03), (0, 0.415, S.masses[0][1][2] - 0.10), 0.042, 0.030, "corps", 0.04)
        _tete_de_mouton(S, nuque, nez)
        return S
    return sculpter


def mouton(F, n, graine, nom="mouton_0"):
    """Un mouton sous sa toison : il broute, il regarde, ou il rumine couché."""
    bete = corps(nom, _mouton(nom), n, (960, 330, 64 if nom != "mouton_2" else 84))
    peau = {"mouton_0": ("robe_baie", 0.25), "mouton_1": ("ecru", 0.45), "mouton_2": ("ecru", 0.45)}[nom]
    laine = {"mouton_0": 0.55, "mouton_1": 0.85, "mouton_2": 0.7}[nom]
    poser(F, bete, n, {None: ("laine", laine), "patte": peau, "tete": peau}, (0.70, 0.72) if n == 0 else (1.2, 0.9), 0.15, 0.1, 1)
    _face_de_mouton(F, _crane(*MOUTONS[nom]), n, peau)
    for p in getattr(bete[3], "pieds", ()):
        _sabot(F, p, 0.023, 0.032, n)


CHEVRE = ((0, -0.425, 0.795), (-0.03, -0.585, 0.680))


def _chevre():
    S = Sculpture(0.0145, 0.045)
    S.boule((0, 0.02, 0.49), (0.138, 0.31, 0.165))
    S.boule((0, 0.07, 0.43), (0.155, 0.24, 0.155), "corps", 0.05)
    S.boule((0, -0.22, 0.49), (0.115, 0.15, 0.175), "corps", 0.05)
    S.boule((0, 0.25, 0.50), (0.118, 0.14, 0.145), "corps", 0.05)
    S.membre([(0, -0.23, 0.655), (0, 0.05, 0.635), (0, 0.27, 0.645)], [0.034, 0.028, 0.034], "corps", 0.05)
    S.membre([(0, -0.27, 0.55), (0, -0.36, 0.67), (0, -0.405, 0.755)], [0.112, 0.080, 0.060], "corps", 0.05, 0.75)
    a, d, bas, _cote, l = _crane(*CHEVRE)
    S.membre([a, a + d * l * 0.45, a + d * l], [0.057, 0.050, 0.035], "tete", 0.03, 0.84)
    S.os(a + d * l * 0.25 + bas * 0.030, a + d * l * 0.92 + bas * 0.016, 0.032, 0.025, "tete", 0.03, 0.85)
    S.pieds = _pattes_fines(S, (0.03, -0.04), (-0.03, 0.05), 0.080, -0.22, 0.23, 0.36, 1.05)
    S.boule((0, 0.18, 0.300), (0.055, 0.065, 0.065), "pis", 0.03)
    S.boucles = (0.014, 0.05)
    return S


def chevre(F, n, graine):
    """Une chèvre debout : cornes en sabre, barbiche, queue levée."""
    bete = corps("chevre_0", _chevre, n, (1080, 310, 62))
    poser(F, bete, n, {None: ("robe_pie", 0.7), "patte": ("robe_baie", 0.45), "tete": ("robe_rousse", 0.5), "pis": ("soies", 0.6)}, (1.35, 1.1), 0.62, 0.08, 1)
    crane = _crane(*CHEVRE)
    a, d, bas, cote, l = crane
    if n == 2:
        for s in (-1, 1):
            pied, bout = a + cote * s * 0.026 - bas * 0.02, a + cote * s * 0.095 - bas * 0.150 - d * 0.215
            lame(F, [pied - d * 0.024, pied + d * 0.024, bout], "robe_grise", [(0.4, 0.2), (0.6, 0.2), (0.5, 0.8)], 0.4, 0.004)
    else:
        _cornes(F, crane, n, [(0.022, 0.030, 0.0), (0.032, 0.105, -0.025), (0.047, 0.155, -0.085), (0.070, 0.165, -0.160), (0.098, 0.135, -0.225)], [0.019, 0.017, 0.014, 0.010, 0.002], ("robe_grise", 0.4))
        for s in (-1, 1):
            pied = a + cote * s * 0.042 + d * 0.005
            _oreille(F, pied, pied + cote * s * 0.105 + bas * 0.055 + d * 0.02, 0.046, d, ("robe_baie", 0.5), n)
            if n == 0:
                perle(F, a + d * l * 0.33 + cote * s * 0.040 - bas * 0.012, 0.0115, cote * s - bas * 0.2, 5, "gaude", 0.4)
        fuseau(F, [a + d * l * 0.80 + bas * 0.030, a + d * l * 0.78 + bas * 0.085, a + d * l * 0.66 + bas * 0.175], [0.019, 0.018, 0.002], 4 if n == 0 else 3, "robe_baie", 0.4, bouts=(False, False))
        fuseau(F, [(0, 0.355, 0.610), (0, 0.415, 0.665), (0, 0.445, 0.735)], [0.026, 0.030, 0.006], 5 if n == 0 else 3, "robe_baie", 0.5, bouts=(False, False))
        for p in bete[3].pieds:
            _sabot(F, p, 0.022, 0.032, n)


# ---------- Les porcs ----------

def _porc_debout():
    S = Sculpture(0.0155, 0.05)
    S.boule((0, 0.04, 0.40), (0.150, 0.40, 0.175))
    S.boule((0, 0.05, 0.35), (0.155, 0.30, 0.155), "corps", 0.05)
    S.boule((0, -0.24, 0.42), (0.130, 0.18, 0.175), "corps", 0.06)
    S.boule((0, 0.31, 0.41), (0.140, 0.16, 0.155), "corps", 0.06)
    S.membre([(0, -0.30, 0.555), (0, -0.02, 0.565), (0, 0.30, 0.525)], [0.035, 0.030, 0.035], "corps", 0.06)
    S.membre([(0, -0.34, 0.42), (0.01, -0.50, 0.31)], [0.135, 0.105], "corps", 0.05, 0.85)
    a, d, bas, _cote, l = _crane((0.012, -0.495, 0.300), (0.035, -0.680, 0.085))
    S.membre([a, a + d * l * 0.45, a + d * l], [0.097, 0.068, 0.043], "corps", 0.04, 0.95)
    S.os(a + bas * 0.050, a + d * l * 0.66 + bas * 0.026, 0.066, 0.040, "corps", 0.04)
    S.boule(tuple(a + d * l * 1.02), (0.046, 0.030, 0.040), "groin", 0.012, tourne=0.8)
    S.pieds = _pattes_fines(S, (-0.05, 0.05), (0.05, -0.03), 0.090, -0.26, 0.28, 0.27, 1.35)
    return S


def porc_debout(F, n, graine):
    """Un porc maigre et haut sur pattes, le groin au sol, une crête de soies sur l'échine."""
    bete = corps("porc_0", _porc_debout, n, (860, 330, 64))
    poser(F, bete, n, {None: ("soies", 0.55), "patte": ("soies", 0.3), "groin": ("soies", 0.95)}, (1.4, 0.8), 0.4, 0.05, 1)
    a, d, bas, cote, l = _crane((0.012, -0.495, 0.300), (0.035, -0.680, 0.085))
    if n == 2:
        return
    for s in (-1, 1):
        pied = a + cote * s * 0.058 - bas * 0.055 + d * 0.01
        _oreille(F, pied, pied + cote * s * 0.045 + d * 0.13 - bas * 0.045, 0.095, bas * 0.9 + cote * s * 0.2, ("soies", 0.35), n)
        if n == 0:
            perle(F, a + d * l * 0.36 + cote * s * 0.056 - bas * 0.028, 0.0105, cote * s - bas * 0.4, 5)
            perle(F, a + d * (l * 1.02 + 0.019) + cote * s * 0.014, 0.008, d, 4)
    # La crête de soies : une bande basse et ébouriffée le long de l'échine.
    tirage, m = random.Random(graine), 26 if n == 0 else 6
    fil = []
    for k in range(m + 1):
        y = -0.44 + 0.72 * k / m
        z = float(np.interp(y, (-0.44, -0.30, -0.02, 0.28), (0.512, 0.588, 0.596, 0.566)))
        h = (tirage.uniform(0.020, 0.036) if n == 0 else 0.028) * math.sin(math.pi * min(1.0, (k + 0.6) / m * 1.02)) ** 0.5
        fil.append((v3(0, y, z - 0.015), v3(tirage.uniform(-0.007, 0.007) if n == 0 else 0, y + 0.014, z + h)))
    for (a0, b0), (a1, b1) in zip(fil, fil[1:]):
        lame(F, [a0, a1, b1, b0], "robe_baie", [(0.4, 0.2), (0.5, 0.2), (0.5, 0.8), (0.4, 0.8)], 0.8, 0.006)
    q = [(0, 0.455, 0.47), (0.012, 0.495, 0.485), (0.032, 0.515, 0.465), (0.022, 0.525, 0.435), (0.0, 0.525, 0.445), (0.004, 0.545, 0.47)]
    fuseau(F, q if n == 0 else q[::2], [0.012, 0.011, 0.010, 0.009, 0.007, 0.004] if n == 0 else [0.012, 0.010, 0.006], 4 if n == 0 else 3, "soies", 0.4, bouts=(False, False))
    for p in bete[3].pieds:
        _sabot(F, p, 0.030, 0.034, n, True)


def _porc_couche():
    S = Sculpture(0.0155, 0.05)
    S.sol = -0.01
    # Couché sur le flanc droit, le dos vers +x, le ventre et les pattes vers -x.
    S.boule((0.02, 0.05, 0.135), (0.180, 0.40, 0.155))
    S.boule((-0.03, 0.06, 0.12), (0.170, 0.30, 0.140), "corps", 0.05)
    S.boule((0.02, -0.24, 0.14), (0.175, 0.18, 0.145), "corps", 0.06)
    S.boule((0.02, 0.31, 0.14), (0.160, 0.16, 0.145), "corps", 0.06)
    S.membre([(0.01, -0.36, 0.13), (-0.02, -0.50, 0.105)], [0.130, 0.095], "corps", 0.05)
    a, d, bas, _cote, l = _crane((-0.02, -0.51, 0.100), (-0.08, -0.735, 0.058))
    S.membre([a, a + d * l * 0.45, a + d * l], [0.094, 0.066, 0.043], "corps", 0.04)
    S.boule(tuple(a + v3(-0.05, -0.03, -0.01)), (0.075, 0.09, 0.07), "corps", 0.04)
    S.boule(tuple(a + d * l * 1.02), (0.044, 0.026, 0.040), "groin", 0.012)
    for y, z, dy in ((-0.27, 0.05, -0.05), (-0.22, 0.17, 0.03), (0.27, 0.05, -0.03), (0.33, 0.17, 0.06)):
        S.membre([(-0.10, y, z), (-0.21, y + dy * 0.6, z * 0.75), (-0.33, y + dy, z * 0.45 + 0.012)], [0.066, 0.040, 0.028], "patte", 0.035)
    return S


def porc_couche(F, n, graine):
    """Un porc couché sur le flanc, qui dort."""
    bete = corps("porc_1", _porc_couche, n, (1040, 360, 86))
    poser(F, bete, n, {None: ("soies", 0.65), "patte": ("soies", 0.4), "groin": ("soies", 0.95)}, (1.4, 0.8), 0.4, 0.45, 1)
    a, d, bas, cote, l = _crane((-0.02, -0.51, 0.100), (-0.08, -0.735, 0.058))
    if n == 2:
        return
    haut = v3(0, 0, 1)
    pied = a + haut * 0.070 + v3(0.02, 0, 0)
    _oreille(F, pied, pied + d * 0.12 + haut * 0.012 + v3(-0.03, 0, 0), 0.095, (0, 0, -1), ("soies", 0.4), n)
    _oreille(F, a + v3(0.065, 0.01, 0.0), a + v3(0.09, -0.12, -0.05), 0.09, (-1, 0, 0), ("soies", 0.4), n)
    if n == 0:
        perle(F, a + d * l * 0.36 + haut * 0.060, 0.010, haut, 5)
        for s in (-1, 1):
            perle(F, a + d * (l * 1.02 + 0.020) + haut * s * 0.013, 0.008, d, 4)
        for k in range(5):  # les tétines
            perle(F, (-0.198 + 0.004 * k, -0.10 + 0.075 * k, 0.115), 0.010, (-1, 0, 0.1), 4, "soies", 0.95)
    fuseau(F, [(0.03, 0.455, 0.15), (0.05, 0.50, 0.13), (0.02, 0.525, 0.09), (0.05, 0.54, 0.05)][::1 if n == 0 else 3], [0.012, 0.011, 0.009, 0.004][::1 if n == 0 else 3], 4 if n == 0 else 3, "soies", 0.4, bouts=(False, False))
    for y, z in ((-0.32, 0.034), (-0.19, 0.088), (0.24, 0.034), (0.39, 0.088)):
        fuseau(F, [(-0.322, y, z), (-0.368, y, z - 0.004)], [0.030, 0.023], 5 if n == 0 else 3, *CORNE)


def _porcelet():
    S = Sculpture(0.009, 0.025)
    S.boule((0, 0.02, 0.175), (0.066, 0.145, 0.072))
    S.boule((0, -0.09, 0.180), (0.060, 0.075, 0.070), "corps", 0.02)
    S.boule((0, 0.11, 0.180), (0.063, 0.070, 0.068), "corps", 0.02)
    S.membre([(0, -0.13, 0.185), (0.005, -0.19, 0.190)], [0.055, 0.050], "corps", 0.02)
    S.membre([(0.005, -0.20, 0.190), (0.015, -0.25, 0.170), (0.02, -0.285, 0.155)], [0.046, 0.030, 0.020], "corps", 0.02)
    S.boule((0.021, -0.292, 0.152), (0.022, 0.010, 0.019), "groin", 0.008)
    S.pieds = _pattes_fines(S, (-0.03, 0.02), (0.025, -0.02), 0.040, -0.095, 0.10, 0.125, 0.62)
    return S


def porcelet(F, n, graine):
    """Un porcelet qui trotte."""
    bete = corps("porcelet", _porcelet, n, (640, 190, 44))
    poser(F, bete, n, {None: ("soies", 0.95), "patte": ("soies", 0.8), "groin": ("soies", 1.0)}, (0.9, 0.5), 0.4, 0.1, 1)
    if n == 2:
        return
    for s in (-1, 1):
        _oreille(F, (0.005 + s * 0.030, -0.195, 0.225), (0.005 + s * 0.058, -0.245, 0.245), 0.042, (0, -0.6, -0.6), ("soies", 0.75), n)
        if n == 0:
            perle(F, (0.010 + s * 0.030, -0.232, 0.193), 0.006, (s, -0.3, 0.3), 4)
    fuseau(F, [(0, 0.17, 0.215), (0.012, 0.187, 0.225), (0.016, 0.193, 0.205), (0.0, 0.198, 0.202)][::1 if n == 0 else 3], [0.006, 0.0055, 0.005, 0.003][::1 if n == 0 else 3], 3, "soies", 0.8, bouts=(False, False))


# ---------- Les chiens et le chat ----------

def _chien_debout():
    S = Sculpture(0.0125, 0.04)
    S.boule((0, -0.02, 0.405), (0.092, 0.235, 0.110))
    S.boule((0, -0.15, 0.395), (0.098, 0.135, 0.140), "corps", 0.04)
    S.boule((0, 0.18, 0.425), (0.082, 0.125, 0.098), "corps", 0.04)
    S.membre([(0, -0.22, 0.45), (0, -0.31, 0.57)], [0.078, 0.057], "corps", 0.035)
    a, d, bas, _cote, l = _crane((0, -0.345, 0.635), (0.03, -0.53, 0.575))
    S.boule(tuple(a + d * 0.015), (0.060, 0.070, 0.056), "tete", 0.03)
    S.membre([a + d * l * 0.35 + bas * 0.010, a + d * l * 0.95 + bas * 0.012], [0.038, 0.025], "tete", 0.025)
    S.boule(tuple(a + d * (l + 0.012) - bas * 0.002), (0.015, 0.012, 0.012), "truffe", 0.006)
    for s, pas in ((1, -0.03), (-1, 0.025)):
        S.boule((s * 0.072, -0.16, 0.38), (0.036, 0.062, 0.105), "corps", 0.03)
        S.patte([(s * 0.070, -0.165, 0.31), (s * 0.066, -0.150 + pas * 0.5, 0.185), (s * 0.064, -0.165 + pas, 0.05), (s * 0.064, -0.185 + pas, 0.018)], [0.036, 0.024, 0.019, 0.024], 0.025, 0.010, 1)
    for s, pas in ((1, 0.045), (-1, -0.03)):
        S.boule((s * 0.066, 0.205, 0.365), (0.044, 0.078, 0.100), "corps", 0.03)
        S.patte([(s * 0.066, 0.195, 0.300), (s * 0.064, 0.275 + pas * 0.5, 0.175), (s * 0.062, 0.255 + pas, 0.05), (s * 0.062, 0.232 + pas, 0.018)], [0.044, 0.023, 0.018, 0.024], 0.025, 0.010, 1)
    S.membre([(0, 0.29, 0.475), (0, 0.38, 0.515), (0.01, 0.45, 0.60), (0.015, 0.455, 0.68)], [0.024, 0.021, 0.017, 0.008], "corps", 0.02)
    return S


def chien_debout(F, n, graine):
    """Un chien courant, debout, le fouet levé."""
    bete = corps("chien_1", _chien_debout, n, (980, 360, 64))
    poser(F, bete, n, {None: ("robe_pie", 0.75), "tete": ("robe_rousse", 0.45), "patte": ("robe_pie", 0.7), "truffe": ("charbon", 0.3)}, (1.1, 0.8), 0.72, 0.03, 1)
    _face_de_chien(F, _crane((0, -0.345, 0.635), (0.03, -0.53, 0.575)), n, ("robe_baie", 0.5))


def _face_de_chien(F, crane, n, robe):
    a, d, bas, cote, l = crane
    if n == 2:
        return
    for s in (-1, 1):  # les oreilles pendent le long des joues
        p = a + cote * s * 0.048 - bas * 0.026 - d * 0.002
        q = p + cote * s * 0.026 + bas * 0.012
        r = q + bas * 0.095 - d * 0.012
        w = g.unitaire(np.cross(bas, cote)) * 0.026
        tour = [p + w * 0.8, p - w * 0.8, q - w * 1.1, r - w * 0.7, r + bas * 0.012, r + w * 0.7, q + w * 1.1]
        uv = [(0.7, 0.95), (0.3, 0.95), (0.2, 0.75), (0.3, 0.25), (0.5, 0.1), (0.7, 0.25), (0.8, 0.75)]
        if n:
            tour, uv = [tour[k] for k in (0, 1, 3, 5)], [uv[k] for k in (0, 1, 3, 5)]
        lame(F, tour, robe[0], uv, robe[1], 0.008)
        if n == 0:
            perle(F, a + d * l * 0.40 + cote * s * 0.030 - bas * 0.022, 0.0085, d * 0.7 + cote * s * 0.6 - bas * 0.4, 5)


def _chien_couche():
    S = Sculpture(0.0125, 0.04)
    S.sol = -0.01
    S.boule((0, 0.02, 0.135), (0.105, 0.225, 0.110))
    S.boule((0, -0.14, 0.150), (0.100, 0.130, 0.125), "corps", 0.04)
    S.boule((0.01, 0.19, 0.120), (0.110, 0.120, 0.108), "corps", 0.04)
    S.membre([(0, -0.21, 0.19), (0.02, -0.31, 0.215)], [0.076, 0.058], "corps", 0.035)
    a, d, bas, _cote, l = _crane((0.03, -0.36, 0.215), (0.075, -0.535, 0.125))
    S.boule(tuple(a + d * 0.015), (0.060, 0.070, 0.056), "tete", 0.03)
    S.membre([a + d * l * 0.35 + bas * 0.010, a + d * l * 0.95 + bas * 0.012], [0.038, 0.025], "tete", 0.025)
    S.boule(tuple(a + d * (l + 0.012) - bas * 0.002), (0.015, 0.012, 0.012), "truffe", 0.006)
    for s, e in ((1, 0.02), (-1, -0.03)):
        S.membre([(s * 0.082, -0.10, 0.08), (s * 0.085, -0.24, 0.032), (s * 0.070, -0.44 + e, 0.022), (s * 0.068, -0.475 + e, 0.022)], [0.044, 0.030, 0.021, 0.027], "patte", 0.03)
    S.boule((0.105, 0.17, 0.095), (0.052, 0.100, 0.085), "corps", 0.03)
    S.membre([(0.135, 0.10, 0.055), (0.150, 0.23, 0.030), (0.160, 0.07, 0.022), (0.160, 0.035, 0.022)], [0.042, 0.024, 0.020, 0.025], "patte", 0.02)
    S.boule((-0.095, 0.17, 0.085), (0.050, 0.100, 0.080), "corps", 0.03)
    S.membre([(0.0, 0.295, 0.10), (-0.07, 0.37, 0.045), (-0.17, 0.355, 0.022), (-0.235, 0.27, 0.016)], [0.026, 0.021, 0.018, 0.009], "corps", 0.02)
    return S


def chien_couche(F, n, graine):
    """Un chien roux couché, la tête près des pattes."""
    bete = corps("chien_0", _chien_couche, n, (960, 370, 88))
    poser(F, bete, n, {None: ("robe_rousse", 0.7), "patte": ("robe_rousse", 0.95), "truffe": ("charbon", 0.3)}, (1.1, 0.55), 0.55, 0.05, 1)
    _face_de_chien(F, _crane((0.03, -0.36, 0.215), (0.075, -0.535, 0.125)), n, ("robe_baie", 0.55))


def _chat():
    S = Sculpture(0.0082, 0.022)
    S.sol = -0.008
    S.boule((0, 0.035, 0.085), (0.066, 0.085, 0.085))
    S.membre([(0, 0.02, 0.12), (0, -0.030, 0.205)], [0.060, 0.043], "corps", 0.025)
    S.boule((0, -0.050, 0.268), (0.048, 0.044, 0.041), "corps", 0.018)
    S.boule((0, -0.088, 0.256), (0.023, 0.018, 0.016), "corps", 0.014)
    for s in (-1, 1):
        S.membre([(s * 0.026, -0.035, 0.150), (s * 0.024, -0.058, 0.060), (s * 0.024, -0.072, 0.010)], [0.024, 0.014, 0.015], "corps", 0.014)
        S.boule((s * 0.052, 0.035, 0.050), (0.030, 0.056, 0.050), "corps", 0.016)
        S.boule((s * 0.056, -0.022, 0.012), (0.014, 0.030, 0.013), "corps", 0.012)
    S.membre([(0.02, 0.112, 0.030), (0.080, 0.095, 0.014), (0.108, 0.030, 0.012), (0.095, -0.045, 0.012), (0.055, -0.085, 0.011)], [0.018, 0.016, 0.015, 0.014, 0.008], "corps", 0.012)
    return S


def chat(F, n, graine):
    """Un chat assis, la queue ramenée devant les pattes."""
    bete = corps("chat", _chat, n, (760, 270, 60))
    poser(F, bete, n, {None: ("robe_grise", 0.6)}, (0.34, 0.45), 0.4, 0.2, 1)
    if n == 2:
        for s in (-1, 1):
            lame(F, [(s * 0.046, -0.045, 0.262), (s * 0.006, -0.045, 0.268), (s * 0.042, -0.042, 0.350)][::-s], "robe_grise", [(0.3, 0.3), (0.7, 0.3), (0.5, 0.7)][::-s], 0.4, 0.004)
        return
    for s in (-1, 1):
        _oreille(F, (s * 0.027, -0.042, 0.296), (s * 0.040, -0.040, 0.352), 0.040, (0, -1, 0), ("robe_grise", 0.4), n, "soies")
        if n == 0:
            perle(F, (s * 0.020, -0.0885, 0.276), 0.0075, (s * 0.35, -1, 0.1), 5, "gaude", 0.8)


# ---------- La volaille ----------

def _patte_d_oiseau(F, n, hanche, pied, r, doigt, robe):
    """Une patte sèche et ses trois doigts."""
    if n == 2:
        return
    a, b = v3(*hanche), v3(*pied)
    fuseau(F, [a, b], [r, r * 0.8], 4 if n == 0 else 3, *robe, bouts=(False, False))
    if n == 0:
        for q in (-0.55, 0.0, 0.55, math.pi):
            e = doigt * (0.55 if q == math.pi else 1.0)
            fuseau(F, [b + (0, 0, 0.004), b + (math.sin(q) * e, -math.cos(q) * e, 0.0)], [r * 0.75, r * 0.3], 3, *robe, bouts=(False, False))


def _bec(F, a, b, r, n, robe=("gaude", 0.4)):
    fuseau(F, [a, b], [r, 0.0], 5 if n == 0 else 3, *robe, bouts=(False, False))


def _plumes(F, pied, bouts, large, robe, n, courbe=0.0):
    """Des plumes de queue : une lame par bout, courbée vers le bas."""
    a = v3(*pied)
    for k, b in enumerate(bouts if n == 0 else bouts[::2] if n == 1 else bouts[:1]):
        b = v3(*b)
        d = b - a
        w = g.unitaire(np.cross(d, v3(0.35 * (-1) ** k, 0.2, 1))) * large / 2
        m = a + d * 0.6 + v3(0, 0, courbe)
        lame(F, [a - w * 0.4, m - w, b + v3(0, 0, -courbe * 0.4), m + w, a + w * 0.4], robe[0], [(0.4, 0.95), (0.2, 0.4), (0.5, 0.05), (0.8, 0.4), (0.6, 0.95)], robe[1] - 0.07 * (k % 3), 0.004)


def _crete(F, n, ou, h, long_, robe=("garance", 0.7), pointes=4):
    """Une crête dentelée sur la tête, et ses barbillons dessous. `ou` : le dessus du crâne, au-dessus de l'œil."""
    x, y, z = ou
    if n == 2:
        return
    haut = [(0, y - long_ * 0.5 + long_ * k / (2 * pointes - 1), z + (h * (0.65 + 0.35 * math.sin(math.pi * (k + 1) / (2 * pointes))) if k % 2 == 0 else h * 0.45)) for k in range(2 * pointes)]
    if n == 1:
        haut = [haut[0], haut[len(haut) // 2], haut[-1]]
    tour = [(x, y + long_ * 0.5, z - h * 0.25), *[(x, b, c) for _, b, c in haut[::-1]], (x, y - long_ * 0.55, z - h * 0.2)]
    lame(F, tour, robe[0], [(0.5 + (p[1] - y) / long_ * 0.6, 0.3 + (p[2] - z) / h * 0.4) for p in tour], robe[1], 0.006)


def _poule(debout):
    def sculpter():
        S = Sculpture(0.0105, 0.03)
        if debout:
            S.boule((0, 0.015, 0.205), (0.074, 0.118, 0.078), tourne=-0.22)
            S.boule((0, -0.045, 0.200), (0.066, 0.070, 0.074), "corps", 0.03)
            S.membre([(0, -0.065, 0.245), (0, -0.092, 0.305), (0, -0.102, 0.350)], [0.050, 0.030, 0.023], "corps", 0.03)
            S.boule((0, -0.110, 0.362), (0.021, 0.027, 0.021), "corps", 0.012)
            S.boule((0.064, 0.025, 0.212), (0.020, 0.088, 0.050), "aile", 0.010, tourne=-0.30, miroir=True)
            S.os((0, 0.09, 0.235), (0, 0.155, 0.285), 0.042, 0.022, "corps", 0.03, 0.6)
        else:
            S.boule((0, 0.02, 0.205), (0.074, 0.118, 0.078), tourne=0.30)
            S.boule((0, -0.045, 0.180), (0.066, 0.070, 0.074), "corps", 0.03)
            S.membre([(0, -0.085, 0.175), (0.005, -0.140, 0.115), (0.01, -0.165, 0.066)], [0.048, 0.029, 0.022], "corps", 0.03)
            S.boule((0.011, -0.174, 0.052), (0.021, 0.024, 0.024), "corps", 0.012)
            S.boule((0.064, 0.030, 0.215), (0.020, 0.088, 0.050), "aile", 0.010, tourne=0.25, miroir=True)
            S.os((0, 0.10, 0.265), (0, 0.155, 0.335), 0.042, 0.022, "corps", 0.03, 0.6)
        return S
    return sculpter


def poule(F, n, graine, debout=True, robe="plume_blanche"):
    """Une poule : debout, la tête haute, ou qui picore, la queue en l'air."""
    nom = "poule_0" if debout else "poule_1"
    bete = corps(nom, _poule(debout), n, (330, 100, 25))
    poser(F, bete, n, {None: (robe, 0.6), "aile": (robe, 0.25)}, (0.42, 0.42), 0.42, 0.0)
    if debout:
        _plumes(F, (0, 0.115, 0.255), [(0, 0.225, 0.395), (0.018, 0.245, 0.365), (-0.018, 0.245, 0.365), (0.012, 0.250, 0.325), (-0.012, 0.250, 0.325)], 0.050, (robe, 0.45), n, 0.012)
        _bec(F, (0, -0.132, 0.360), (0, -0.162, 0.352), 0.0095, n)
        _crete(F, n, (0, -0.108, 0.384), 0.026, 0.044)
        if n == 0:
            lame(F, [(0, -0.128, 0.348), (0, -0.118, 0.345), (0, -0.118, 0.318), (0, -0.128, 0.316)], "garance", [(0.4, 0.8), (0.6, 0.8), (0.6, 0.2), (0.4, 0.2)], 0.7, 0.012)
            for s in (-1, 1):
                perle(F, (s * 0.0185, -0.118, 0.367), 0.0042, (s, -0.2, 0), 4)
        for s in (-1, 1):
            _patte_d_oiseau(F, n, (s * 0.034, 0.005 + s * 0.012, 0.150), (s * 0.036, 0.0 + s * 0.030, 0.006), 0.0072, 0.042, ("gaude", 0.35))
    else:
        _plumes(F, (0, 0.120, 0.290), [(0, 0.200, 0.440), (0.018, 0.225, 0.415), (-0.018, 0.225, 0.415), (0.012, 0.240, 0.380), (-0.012, 0.240, 0.380)], 0.050, (robe, 0.35), n, 0.012)
        _bec(F, (0.012, -0.186, 0.040), (0.014, -0.200, 0.010), 0.0095, n)
        if n < 2:
            lame(F, [(0.010, -0.180, 0.078), (0.010, -0.196, 0.082), (0.011, -0.212, 0.070), (0.012, -0.206, 0.052), (0.012, -0.192, 0.048)], "garance", [(0.3, 0.3), (0.4, 0.7), (0.6, 0.7), (0.7, 0.3), (0.5, 0.2)], 0.7, 0.006)
        for s in (-1, 1):
            _patte_d_oiseau(F, n, (s * 0.034, 0.010 + s * 0.010, 0.145), (s * 0.038, 0.010 - s * 0.025, 0.006), 0.0072, 0.042, ("gaude", 0.35))


def _coq():
    S = Sculpture(0.0115, 0.03)
    S.boule((0, 0.02, 0.275), (0.080, 0.125, 0.085), tourne=-0.45)
    S.boule((0, -0.045, 0.285), (0.073, 0.075, 0.085), "corps", 0.03)
    S.membre([(0, -0.060, 0.325), (0, -0.085, 0.405), (0, -0.088, 0.465)], [0.058, 0.040, 0.025], "camail", 0.03)
    S.boule((0, -0.100, 0.482), (0.023, 0.030, 0.023), "camail", 0.012)
    S.boule((0.071, 0.030, 0.285), (0.021, 0.095, 0.052), "aile", 0.010, tourne=-0.45, miroir=True)
    S.os((0, 0.10, 0.330), (0, 0.150, 0.390), 0.046, 0.026, "corps", 0.03, 0.6)
    S.boule((0.040, 0.010, 0.195), (0.026, 0.034, 0.048), "corps", 0.02, miroir=True)
    return S


def coq(F, n, graine):
    """Un coq dressé : grande crête, camail doré, longues faucilles sombres."""
    bete = corps("coq", _coq, n, (280, 100, 26))
    poser(F, bete, n, {None: ("plume_rousse", 0.35), "aile": ("plume_rousse", 0.85), "camail": ("gaude", 0.55)}, (0.45, 0.55), 0.42, 0.0)
    a = v3(0, 0.135, 0.375)
    for k, (x, y1, z1, y2, z2) in enumerate([(0.0, 0.115, 0.20, 0.245, 0.085), (0.022, 0.095, 0.185, 0.215, 0.035), (-0.022, 0.095, 0.185, 0.215, 0.035), (0.034, 0.090, 0.130, 0.180, -0.02), (-0.034, 0.090, 0.130, 0.180, -0.02)][:5 if n == 0 else 3 if n == 1 else 1]):
        m, b = a + (x * 0.6, y1, z1), a + (x, y2, z2)
        w = v3(0.012, 0.018, -0.012) if n else v3(0.010, 0.016, -0.012)
        lame(F, [a - (0, 0.0, 0.018), m + (0, 0.035, -0.055), b, m + (0, 0.022, 0.012), a + (0, 0.0, 0.020)], "drap_vert", [(0.4, 0.9), (0.2, 0.5), (0.5, 0.1), (0.8, 0.5), (0.6, 0.9)], 0.0 + 0.1 * (k % 2), 0.005)
    _bec(F, (0, -0.124, 0.480), (0, -0.160, 0.470), 0.0105, n)
    _crete(F, n, (0, -0.098, 0.505), 0.048, 0.066, pointes=4)
    if n == 0:
        for s in (-1, 1):
            lame(F, [(s * 0.008, -0.122, 0.466), (s * 0.008, -0.106, 0.462), (s * 0.010, -0.106, 0.418), (s * 0.010, -0.122, 0.414)], "garance", [(0.4, 0.8), (0.6, 0.8), (0.6, 0.2), (0.4, 0.2)], 0.7, 0.006)
            perle(F, (s * 0.020, -0.110, 0.488), 0.0045, (s, -0.2, 0), 4)
    for s in (-1, 1):
        _patte_d_oiseau(F, n, (s * 0.040, 0.005 + s * 0.010, 0.165), (s * 0.042, -0.005 + s * 0.030, 0.006), 0.0085, 0.050, ("gaude", 0.35))


def _oie(dressee):
    def sculpter():
        S = Sculpture(0.0145, 0.04)
        S.boule((0, 0.04, 0.265), (0.118, 0.205, 0.115), tourne=-0.10)
        S.boule((0, -0.07, 0.260), (0.108, 0.115, 0.115), "corps", 0.04)
        S.boule((0, 0.08, 0.185), (0.085, 0.13, 0.075), "corps", 0.04)
        S.os((0, 0.18, 0.285), (0, 0.295, 0.320), 0.058, 0.022, "corps", 0.04, 1.2)
        S.boule((0.104, 0.075, 0.285), (0.026, 0.165, 0.070), "aile", 0.012, tourne=-0.06, miroir=True)
        if dressee:
            S.membre([(0, -0.125, 0.315), (0, -0.175, 0.420), (0, -0.165, 0.535), (0, -0.175, 0.620)], [0.066, 0.040, 0.031, 0.029], "corps", 0.035)
            S.membre([(0, -0.185, 0.645), (0, -0.215, 0.645)], [0.033, 0.027], "corps", 0.015)
        else:
            S.membre([(0, -0.130, 0.275), (0.01, -0.235, 0.245), (0.02, -0.315, 0.160), (0.025, -0.350, 0.085)], [0.064, 0.040, 0.031, 0.028], "corps", 0.035)
            S.membre([(0.026, -0.358, 0.070), (0.028, -0.378, 0.050)], [0.032, 0.026], "corps", 0.015)
        return S
    return sculpter


def oie(F, n, graine, dressee=True):
    """Une oie blanche au manteau gris : le cou dressé, ou qui broute."""
    bete = corps("oie_0" if dressee else "oie_1", _oie(dressee), n, (380, 128, 32))
    poser(F, bete, n, {None: ("plume_blanche", 0.95), "aile": ("robe_grise", 0.75) if dressee else ("plume_blanche", 0.55)}, (0.62, 0.72), 0.42, 0.0)
    orange = ("terre_cuite", 1.0)
    a, b = (v3(0, -0.232, 0.642), v3(0, -0.300, 0.622)) if dressee else (v3(0.029, -0.392, 0.038), v3(0.034, -0.425, -0.005))
    fuseau(F, [a, a + (b - a) * 0.55, b] if n == 0 else [a, b], [0.020, 0.014, 0.004] if n == 0 else [0.021, 0.0], 5 if n == 0 else 3, "terre_cuite", 1.0, ((0.4, 0.2), (0.6, 0.5)), bouts=(False, n == 0))
    if n == 0:
        for s in (-1, 1):
            c = v3(s * 0.0285, -0.198, 0.655) if dressee else v3(0.027 + s * 0.0275, -0.366, 0.074)
            perle(F, c, 0.0055, (s, 0, 0), 4)
    for s in (-1, 1):
        if n == 2:
            continue
        h, p = v3(s * 0.055, 0.04 + s * 0.015, 0.140), v3(s * 0.058, 0.02 + s * 0.045, 0.008)
        fuseau(F, [h, p], [0.013, 0.010], 4 if n == 0 else 3, *orange, bouts=(False, False))
        # La palme.
        F.plaque([p + (0, 0.012, 0.004), p + (-0.036, -0.062, 0.0), p + (0, -0.078, 0.003), p + (0.036, -0.062, 0.0)], "couleurs", [case("terre_cuite", 0.5, 0.1), case("terre_cuite", 0.3, 0.5), case("terre_cuite", 0.5, 0.6), case("terre_cuite", 0.7, 0.5)], 1.0, 0.0)


# ---------- Les oiseaux au sol ----------

def _petit_oiseau(nom, e, dresse):
    """Un pigeon ou un corbeau, à l'échelle e ; `dresse` relève la tête, sinon il picore."""
    def sculpter():
        S = Sculpture(0.0075 * e, 0.018 * e)
        S.boule((0, 0.01 * e, 0.095 * e), (0.042 * e, 0.085 * e, 0.042 * e), tourne=-0.25 if dresse else 0.12)
        S.os((0, 0.07 * e, 0.085 * e), (0, 0.155 * e, 0.075 * e if dresse else 0.115 * e), 0.026 * e, 0.012 * e, "aile", 0.02 * e, 1.3)
        if dresse:
            S.membre([(0, -0.055 * e, 0.115 * e), (0, -0.075 * e, 0.160 * e)], [0.030 * e, 0.021 * e], "cou", 0.018 * e)
            S.boule((0, -0.083 * e, 0.172 * e), (0.019 * e, 0.023 * e, 0.019 * e), "cou", 0.01 * e)
        else:
            S.membre([(0, -0.060 * e, 0.090 * e), (0, -0.105 * e, 0.058 * e)], [0.030 * e, 0.020 * e], "cou", 0.018 * e)
            S.boule((0, -0.115 * e, 0.048 * e), (0.018 * e, 0.022 * e, 0.019 * e), "cou", 0.01 * e)
        return S
    return sculpter


def _volee(F, n, graine, nom, e, places, cibles, robes, bec):
    """Des oiseaux au sol, chacun son cap et sa robe ; un sur deux picore."""
    for k, (x, y, cap, dresse) in enumerate(places):
        P = g.Forme()
        bete = corps(f"{nom}_{int(dresse)}", _petit_oiseau(nom, e, dresse), 1 if n == 2 else n, (cibles[0], cibles[2] if n == 2 else cibles[1]))
        robe, cou = robes[k % len(robes)]
        poser(P, bete, max(n, 1), {None: robe, "cou": cou, "aile": (robe[0], max(0.0, robe[1] - 0.25))}, (0.5, 0.5) if e < 1.3 else (3.0, 3.0), 0.1, 0.1)
        if n < 2:
            a, b = ((0, -0.102 * e, 0.171 * e), (0, -0.128 * e, 0.163 * e)) if dresse else ((0, -0.130 * e, 0.040 * e), (0, -0.148 * e, 0.014 * e))
            fuseau(P, [a, b], [0.0075 * e, 0.0], 3, *bec, bouts=(False, False))
            if n == 0:
                for s in (-1, 1):
                    fuseau(P, [(s * 0.016 * e, 0.0, 0.062 * e), (s * 0.018 * e, -0.008 * e, 0.0)], [0.0045 * e, 0.0035 * e], 3, *(("garance", 0.5) if e < 1.3 else ("charbon", 0.4)), bouts=(False, False))
        vivre(P, n, VIVE, [((0, -0.055 * e, 0.115 * e), (0, -0.105 * e, 0.172 * e), 0.07 * e) if dresse else ((0, -0.060 * e, 0.090 * e), (0, -0.135 * e, 0.035 * e), 0.07 * e)])
        F.ajouter(P.tourner(math.radians(cap), "z"), (x, y, 0))


def pigeons(F, n, graine):
    """Cinq pigeons qui cherchent leur grain."""
    gris, blanc, roux = (("robe_grise", 0.95), ("robe_grise", 0.0)), (("plume_blanche", 0.8), ("plume_blanche", 0.6)), (("plume_rousse", 0.7), ("robe_baie", 0.3))
    _volee(F, n, graine, "pigeon", 1.0, [(-0.34, -0.20, 20, False), (0.05, -0.38, -35, True), (0.38, -0.05, 100, False), (0.02, 0.18, 160, False), (-0.36, 0.36, -80, True)], (76, 26, 7), (gris, gris, blanc, gris, roux), ("robe_baie", 0.3))


def corbeaux(F, n, graine):
    """Trois corbeaux sur le sol, l'un aux aguets."""
    noir = (("charbon", 0.55), ("charbon", 0.35))
    _volee(F, n, graine, "corbeau", 1.75, [(-0.45, 0.12, 25, False), (0.18, -0.32, -50, True), (0.42, 0.38, 140, False)], (138, 44, 12), (noir,), ("charbon", 0.9))


# De chaque bête, son rythme, les axes de sa tête et ceux de sa queue.
_PAIRE = (-0.46, 0.46)
VIES = {
    "coq": (VIVE, [((0, -0.060, 0.325), (0, -0.130, 0.480), 0.11)]),
    "poule_0": (VIVE, [((0, -0.065, 0.245), (0, -0.140, 0.360), 0.10)]),
    "poule_1": (VIVE, [((0, -0.085, 0.175), (0.012, -0.190, 0.035), 0.10)]),
    "oie_0": (VIVE, [((0, -0.125, 0.315), (0, -0.240, 0.640), 0.15)]),
    "oie_1": (VIVE, [((0, -0.130, 0.275), (0.030, -0.400, 0.030), 0.14)]),
    "porc_0": (LENTE, [((0.010, -0.420, 0.360), (0.035, -0.690, 0.080), 0.24)], [((0, 0.455, 0.470), (0.004, 0.545, 0.470), 0.09)]),
    "porcelet": (VIVE, [((0.005, -0.170, 0.190), (0.020, -0.290, 0.155), 0.11)], [((0, 0.165, 0.215), (0, 0.200, 0.205), 0.04)]),
    "mouton_0": (LENTE, [((0.005, -0.400, 0.380), (0.030, -0.570, 0.080), 0.17)]),
    "mouton_1": (LENTE, [((0, -0.385, 0.710), (0.035, -0.560, 0.615), 0.17)]),
    "mouton_2": (LENTE, [((-0.015, -0.345, 0.430), (-0.080, -0.500, 0.345), 0.17)]),
    "chevre_0": (LENTE, [((0, -0.400, 0.780), (-0.030, -0.590, 0.670), 0.24)], [((0, 0.360, 0.615), (0, 0.445, 0.735), 0.07)]),
    "vache_0": (LENTE, [((0.020, -0.860, 0.700), (0.085, -1.250, 0.070), 0.36)], [((0, 0.800, 1.020), (-0.100, 0.880, 0.330), 0.13)]),
    "vache_1": (LENTE, [((0, -1.020, 1.180), (0.050, -1.380, 0.950), 0.36)], [((0, 0.800, 1.020), (0.060, 0.890, 0.330), 0.13)]),
    "vache_2": (LENTE, [((-0.055, -0.970, 0.850), (-0.160, -1.320, 0.630), 0.36)]),
    "boeufs": (LENTE, [((x, -1.100, 1.110), (x, -1.440, 0.780), 0.34) for x in _PAIRE], [((x, 0.810, 1.040), (x + 0.05 * (1 if x > 0 else -1), 0.910, 0.320), 0.13) for x in _PAIRE]),
    "cheval_0": (LENTE, [((0, -1.100, 1.570), (0.050, -1.480, 1.120), 0.32)], [((0, 0.720, 1.230), (0.050, 0.820, 0.450), 0.15)]),
    "cheval_1": (LENTE, [((0, -1.030, 1.740), (-0.050, -1.440, 1.350), 0.32)], [((0, 0.720, 1.230), (-0.050, 0.820, 0.450), 0.15)]),
    "mulet_bate": (LENTE, [((0, -1.000, 1.440), (0.030, -1.380, 1.040), 0.36)], [((0, 0.660, 1.170), (0.050, 0.730, 0.420), 0.12)]),
    "chien_0": (VIVE, [((0.030, -0.340, 0.215), (0.075, -0.540, 0.120), 0.13)], [((-0.010, 0.300, 0.098), (-0.235, 0.270, 0.016), 0.06)]),
    "chien_1": (VIVE, [((0, -0.330, 0.630), (0.030, -0.535, 0.570), 0.16)], [((0, 0.300, 0.478), (0.015, 0.460, 0.680), 0.09)]),
    "chat": (VIVE, [((0, -0.030, 0.225), (0, -0.085, 0.285), 0.09)]),
}


def inscrire(inscrire_une):
    def vivante(piece, f, **options):
        def dessiner(F, n, graine, **o):
            f(F, n, graine, **o)
            vivre(F, n, *VIES[piece])
        inscrire_une(piece, "betes", 0, dessiner if piece in VIES else f, **options)

    for nom, f in (("coq", coq), ("porc_0", porc_debout), ("porc_1", porc_couche), ("porcelet", porcelet), ("chevre_0", chevre), ("vache_0", vache_au_pre), ("vache_1", vache_debout),
                   ("vache_2", vache_couchee), ("boeufs", boeufs), ("cheval_0", cheval_au_repos), ("cheval_1", cheval_selle), ("mulet_bate", mulet_bate), ("chien_0", chien_couche),
                   ("chien_1", chien_debout), ("chat", chat), ("pigeons", pigeons), ("corbeaux", corbeaux)):
        vivante(nom, f)
    vivante("poule_0", poule)
    vivante("poule_1", poule, debout=False, robe="plume_rousse")
    vivante("oie_0", oie)
    vivante("oie_1", oie, dressee=False)
    for k in range(3):
        vivante(f"mouton_{k}", mouton, nom=f"mouton_{k}")
