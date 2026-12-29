"""La charrette qui roule, en pièces que le jeu assemble : sa caisse, sa roue, son cheval de trait, sa longe, et ce qu'elle porte.

Même repère que `betes.py` : l'avant vers -y. L'origine de la caisse est au sol, sous l'essieu ; celle de la roue est son
moyeu ; celle du cheval est au sol, sous le milieu du tronc, à `TIMON` devant l'essieu. Le jeu fait tourner la roue de ce que
la charrette avance, et plie le cheval aux genoux, aux jarrets et aux boulets : il se tient donc d'aplomb, les quatre pieds
sous lui, et rien de lui ne porte le rythme des bêtes qui restent sur place. Un essai compare les jointures du jeu à sa peau.
"""

from __future__ import annotations

import math
import random

import numpy as np

import geometrie as g
from betes import _crane, _face_de_cheval, _pattes_de_cheval, _queue_de_cheval, _sabot, _tete_de_cheval, _tronc_de_cheval
from details import case
from geometrie import v3
from sculpture import Sculpture, corps, fuseau, lame, poser

ESSIEU, TIMON = 0.62, 2.30  # la hauteur de l'essieu, qui est le rayon d'une roue ; de l'essieu au milieu du cheval
LIMON = 0.41                # de l'axe à un brancard, le long du cheval


# ---------- La caisse et la roue ----------

def caisse(F, n, graine):
    """La caisse et ses brancards, relevés vers les épaules du cheval."""
    from kit import caisse_de_charrette, seau
    caisse_de_charrette(F, n, graine, roulante=True)
    F.deplacer(0, -0.1, 0)
    axe = [(0.54, 1.12, 0.75), (0.53, 0.0, 0.745), (0.505, -1.15, 0.755), (0.46, -1.60, 0.82), (0.42, -2.05, 0.895), (LIMON, -2.45, 0.935), (LIMON, -2.86, 0.95), (LIMON + 0.012, -3.00, 0.95)]
    gros = [0.046, 0.050, 0.050, 0.046, 0.041, 0.037, 0.035, 0.024]
    garde = range(len(axe)) if n == 0 else (0, 2, 4, 5, 7) if n == 1 else (0, 2, 4, 7)
    for s in (-1, 1):
        g.tube(F, [(s * axe[k][0], *axe[k][1:]) for k in garde], [gros[k] for k in garde], (8, 6, 4)[n], "poutre", graine=graine + 40 + s, variation=0.55, usure=0.2)
        if n < 2:  # les trous des chevilles, où s'accrochent les traits
            g.tube(F, [(s * (LIMON - 0.075), -2.78, 0.95), (s * (LIMON + 0.075), -2.78, 0.95)], [0.014, 0.014], 5 if n == 0 else 4, "bois_clair", graine=graine)
    if n < 2:  # la ridelle de devant ; derrière, la caisse reste ouverte
        for z in (0.17, 0.42) if n == 0 else (0.30,):
            g.planche(F, (-0.66, -1.235, 0.82 + z), (0.66, -1.235, 0.82 + z), 0.13 if n == 0 else 0.34, 0.026, n, graine + 50 + int(z * 9), dehors=(0, -1, 0), couche="poutre", dos=True)
    if n == 0:
        for y in (-0.62, 0.55):  # les traverses, sous le plancher
            g.poutre(F, (-0.60, y, 0.775), (0.60, y, 0.775), 0.08, 0.06, 0, graine + 55 + int(y * 3), dehors=(0, 0, 1), dos=True)
        seau(F, (0.18, 0.86, 0.29), 0, graine + 60)
        g.tube(F, [(0.18, 0.86, 0.745), (0.18, 0.86, 0.79)], [0.008, 0.008], 4, "fer", bouts=(False, False))
        # La chambrière, relevée sous le brancard de gauche : une fois dételée, elle tient la caisse d'aplomb.
        g.poutre(F, (-0.40, -1.02, 0.715), (-0.36, -0.36, 0.66), 0.045, 0.045, 0, graine + 61, dehors=(0, 0, 1), dos=True)
        fuseau(F, [(-0.365 + 0.045 * math.cos(t), -0.44, 0.715 + 0.075 * math.sin(t)) for t in (2 * math.pi * i / 8 for i in range(9))], [0.008] * 9, 4, "osier", 0.4, bouts=(False, False))


def _cercle(F, k, r0, r1, large, couche, teintes, usure, chant=True):
    """Un cercle de section carrée autour de l'axe x, d'un seul tenant : une roue qui tourne ne montre pas de jour entre ses
    jantes. `teintes` donne la variation de chaque pan ; sans `chant`, on n'en voit pas le dedans."""
    rond = [[F.sommet((x, r * math.cos(t), r * math.sin(t))) for x, r in ((-large / 2, r0), (-large / 2, r1), (large / 2, r1), (large / 2, r0))] for t in (2 * math.pi * i / k for i in range(k))]
    pas, e = 2 * math.pi * r1 / k, r1 - r0
    for i in range(k):
        a, b = rond[i], rond[(i + 1) % k]
        for m, large_, vu in ((0, e, chant), (1, large, True), (2, e, chant), (3, large, chant)):
            if vu:
                q = (m + 1) % 4
                F.face((a[m], a[q], b[q], b[m]), couche, ((m * 0.3, pas * i), (m * 0.3 + large_, pas * i), (m * 0.3 + large_, pas * (i + 1)), (m * 0.3, pas * (i + 1))), teintes[i * len(teintes) // k], usure)


def roue_d_attelage(F, n, graine):
    """Une roue, son moyeu à l'origine, son essieu suivant x : six jantes cerclées d'un bandage de fer, deux rais dans chacune."""
    r, k, tirage = ESSIEU, (30, 18, 10)[n], random.Random(graine)
    _cercle(F, k, r - 0.088, r - 0.010, 0.082, "poutre", [tirage.uniform(0.25, 0.75) for _ in range(6)], 0.15)
    _cercle(F, k, r - 0.012, r, 0.070, "fer", [0.4], 0.35)
    for i in range(12 if n < 2 else 6):
        t = 2 * math.pi * (i + 0.5) / (12 if n < 2 else 6)
        d = v3(0, math.cos(t), math.sin(t))
        g.poutre(F, d * 0.06, d * (r - 0.075), (0.050, 0.055, 0.09)[n], 0.036, max(n, 1), graine + 50 + i, dehors=(1, 0, 0), dos=True, bouts=(False, False), variation=0.3 + 0.35 * (i % 2))
    moyeu = [(-0.15, 0.066), (-0.12, 0.080), (-0.05, 0.096), (0.05, 0.096), (0.12, 0.080), (0.15, 0.066)] if n == 0 else [(-0.15, 0.080), (0.15, 0.080)]
    g.tube(F, [(x, 0, 0) for x, _ in moyeu], [q for _, q in moyeu], (12, 8, 5)[n], "poutre", graine=graine, variation=0.6)
    if n == 0:
        for x in (-0.125, -0.052, 0.040, 0.113):  # les frettes, et le bout de l'essieu
            g.tube(F, [(x, 0, 0), (x + 0.012, 0, 0)], [0.099 if abs(x) < 0.1 else 0.084] * 2, 12, "fer", bouts=(True, True))
        for s in (-1, 1):
            g.tube(F, [(s * 0.14, 0, 0), (s * 0.185, 0, 0)], [0.040, 0.034], 8, "poutre", graine=graine + 3)


# ---------- Le cheval de trait ----------

ENCOLURE = [(0, -0.56, 1.21), (0, -0.85, 1.42), (0, -1.07, 1.565)]
NUQUE, NEZ = (0.0, -1.12, 1.595), (0.0, -1.485, 1.195)
CRETE = (-0.58, -0.71, -0.85, -0.98, -1.12)  # du collier à la nuque, ce que la crinière couvre


def _cheval_de_trait():
    S = Sculpture(0.022, 0.06)
    _tronc_de_cheval(S)
    S.boule((0, -0.02, 1.07), (0.275, 0.50, 0.292))  # plus large qu'un cheval de selle
    S.boule((0, 0.47, 1.15), (0.262, 0.27, 0.25), "corps", 0.08)
    S.membre(ENCOLURE, [0.268, 0.198, 0.130], "corps", 0.07, 0.60)
    _tete_de_cheval(S, NUQUE, NEZ, 1.03)
    S.pieds = _pattes_de_cheval(S, (0.0, 0.0), (0.0, 0.0))
    return S


def _tour(S, centre, u, v, angles, ecart):
    """Où la peau coupe un plan, à `ecart` au-dessus d'elle : un point par angle, de u vers v."""
    c, u, v, r = v3(*centre), g.unitaire(v3(*u)), g.unitaire(v3(*v)), np.linspace(0, 0.62, 125)
    points = []
    for t in angles:
        d = u * math.cos(t) + v * math.sin(t)
        dedans = np.where(S.distance(c + r[:, None] * d) < 0)[0]
        points.append(c + d * (float(r[dedans[-1]] if len(dedans) else 0) + ecart))
    return points


def _sangle(F, points, travers, large, nom, variation, centre, n, epais=0.010):
    """Une courroie plate le long de points ; `travers` est le sens de sa largeur. Ses bords descendent jusqu'à la peau."""
    c, w = v3(*centre), g.unitaire(v3(*travers)) * large / 2
    tours = []
    for p in points:
        d = p - c
        d = g.unitaire(d - w * float(d @ w) / float(w @ w))
        tours.append([p - w - d * epais, p - w, p + w, p + w - d * epais] if n == 0 else [p - w, p + w])
    for k, (a, b) in enumerate(zip(tours, tours[1:])):
        for i in range(len(a) - 1):
            quatre = [a[i], a[i + 1], b[i + 1], b[i]]
            nn = np.cross(quatre[1] - quatre[0], quatre[3] - quatre[0])
            dehors = (a[i] + b[i + 1]) / 2 - c if n or i == 1 else w * (1 if i == 2 else -1)
            uv = [case(nom, x, y) for x, y in ((0.35, k % 2), (0.65, k % 2), (0.65, (k + 1) % 2), (0.35, (k + 1) % 2))]
            sens = 1 if float(nn @ dehors) > 0 else -1
            F.plaque(quatre[::sens], "couleurs", uv[::sens], variation, 0.0, True)


def _harnais(F, S, n):
    """Le collier et ses attelles, la sellette qui porte les brancards, la sangle, l'avaloire qui retient dans les descentes."""
    cuir, nu = ("cuir", 0.25), S.sans("patte")
    # Le collier : un boudin de cuir bourré de paille, couché contre les épaules.
    bas, haut = v3(0, -0.815, 0.985), v3(0, -0.470, 1.500)
    centre, pente = (bas + haut) / 2, g.unitaire(haut - bas)
    m = (18, 10, 6)[n]
    tour = _tour(nu, centre, (1, 0, 0), pente, [2 * math.pi * i / m for i in range(m)], 0.018)
    travers = np.cross(v3(1, 0, 0), pente)
    fuseau(F, [*tour, tour[0]], [(0.058, 0.060, 0.070)[n]] * (m + 1), (8, 5, 3)[n], *cuir, ((0.2, 0.1), (0.8, 0.9)), bouts=(False, False))
    if n < 2:
        for s in (-1, 1):  # les attelles de bois, dont les pointes dépassent le garrot
            q = [math.pi / 2 - s * a for a in ((2.45, 2.0, 1.5, 1.05, 0.62, 0.30) if n == 0 else (2.4, 1.5, 0.35))]
            arc = _tour(nu, centre, (1, 0, 0), pente, q, 0.082)
            arc.append(arc[-1] + pente * 0.085 + v3(s * 0.012, 0, 0))
            arc = [p + travers * 0.030 for p in arc]
            g.tube(F, arc, [0.018, *[0.024] * (len(arc) - 2), 0.014], 6 if n == 0 else 4, "poutre", graine=7 + s, variation=0.7)
            # Les traits, de l'attelle à la cheville du brancard.
            trait = arc[2 if n == 0 else 1]
            fuseau(F, [trait, v3(s * LIMON, -0.50, 0.985)], [0.013, 0.013], 5 if n == 0 else 3, *cuir, bouts=(False, False))
    # La sellette et sa dossière, d'un brancard à l'autre.
    y, axe = -0.14, (0, 1, 0)
    dos = _tour(nu, (0, y, 1.10), (1, 0, 0), (0, 0, 1), [math.pi / 2 + a for a in ((-0.95, -0.7, -0.45, -0.2, 0, 0.2, 0.45, 0.7, 0.95) if n == 0 else (-0.9, -0.45, 0, 0.45, 0.9) if n == 1 else (-0.8, 0, 0.8))], (0.030, 0.034, 0.05)[n])
    _sangle(F, dos, axe, (0.30, 0.30, 0.34)[n], "haillon", 0.35, (0, y, 1.10), n, 0.026)
    if n < 2:
        selle = [p + g.unitaire(p - v3(0, y, 1.10)) * 0.016 for p in dos[1:-1]]
        _sangle(F, selle, axe, 0.17, "cuir", 0.35, (0, y, 1.10), n, 0.016)
        for s in (-1, 1):
            haut_ = max(dos, key=lambda p: s * p[0])
            _sangle(F, [haut_ + (s * 0.012, 0, 0.02), v3(s * (LIMON - 0.02), y, 1.00), v3(s * (LIMON + 0.045), y, 0.945), v3(s * LIMON, y, 0.888)], axe, 0.075, "cuir", 0.15, (0, y, 0.98), n)
        ventre = _tour(nu, (0, y, 1.05), (1, 0, 0), (0, 0, 1), [math.pi * (1.04 + 0.92 * i / (12 if n == 0 else 6)) for i in range(13 if n == 0 else 7)], 0.012)
        _sangle(F, ventre, axe, 0.075, "cuir", 0.2, (0, y, 1.05), n)
        # L'avaloire : une courroie derrière les cuisses, tenue par une autre qui passe sur la croupe.
        fesse = _tour(nu, (0, 0.36, 1.02), (1, 0, 0), (0, 1, 0.02), [math.pi * (0.02 + 0.96 * i / (12 if n == 0 else 6)) for i in range(13 if n == 0 else 7)], 0.014)
        _sangle(F, [v3(LIMON - 0.03, 0.02, 0.955), *fesse, v3(-LIMON + 0.03, 0.02, 0.955)], (0, 0, 1), 0.062, "cuir", 0.2, (0, 0.30, 1.02), n)
        croupe = _tour(nu, (0, 0.44, 1.05), (1, 0, 0), (0, 0, 1), [math.pi * (0.03 + 0.94 * i / (10 if n == 0 else 5)) for i in range(11 if n == 0 else 6)], 0.012)
        _sangle(F, croupe, axe, 0.045, "cuir", 0.2, (0, 0.44, 1.05), n)
        echine = [p + (0, 0, 0.008) for p in _tour(nu, (0, 0.15, 1.05), (0, 1, 0), (0, 0, 1), [math.pi / 2 + a for a in (0.72, 0.4, 0.0, -0.4, -0.66)], 0.010)]
        _sangle(F, echine, (1, 0, 0), 0.045, "cuir", 0.2, (0, 0.15, 1.05), n)


def _criniere(F, S, longueurs, robe, n, graine, cote):
    """La crinière d'un côté de l'encolure : des mèches qui se chevauchent, couchées sur la peau, de la crête à leur pointe."""
    tirage, r = random.Random(graine), np.linspace(0, 0.4, 201)

    def peau(y, z, sens):  # de l'axe de l'encolure à la peau, vers le haut ou vers le côté
        dedans = np.where(S.distance(v3(0, y, z) + r[:, None] * v3(*sens)) < 0)[0]
        return float(r[dedans[-1]]) if len(dedans) else 0.0

    def crin(y, bas, leve):
        """Le point de la peau qui est `bas` sous la crête, écarté d'elle de `leve` ; à la crête, les deux côtés se croisent."""
        z = float(np.interp(-y, [-p[1] for p in ENCOLURE], [p[2] for p in ENCOLURE]))
        z += peau(y, z, (0, 0, 1)) - bas
        q = v3(cote * peau(y, z, (cote, 0, 0)) if bas else 0.0, y, z)
        return q + S.pente(q[None])[0] * leve - v3(0 if bas else cote * 0.006, 0, 0)

    # De la crête à la pointe : où l'on en est de sa longueur, et ce qui reste de sa largeur.
    tours = ((0, 1), (0.04, 1), (0.12, 1), (0.35, 0.95), (0.70, 0.6), (1, 0)) if n == 0 else ((0, 1), (0.2, 1), (0.62, 0.8), (1, 0))
    meches = 3 if n == 0 else 1
    for (a, b), long in zip(zip(CRETE, CRETE[1:]), longueurs):
        for m in range(meches):
            debut, large = a + (b - a) * m / meches, (b - a) * (1.4 if n == 0 else 1.05) / meches
            tombe, fuit, ton = long * tirage.uniform(0.7, 1.15), tirage.uniform(-0.03, 0.03), robe[1] + tirage.uniform(0, 0.12)
            leve, la = (0.007 + 0.005 * (m % 2) if n == 0 else 0.016), tirage.uniform(0.1, 0.8)
            rangs = []
            for f, reste in tours:
                rang = []
                for s in (-1, 1) if reste else (0,):
                    y = debut + large * (0.5 + 0.5 * s * reste) + fuit * f
                    # La matière s'étire le long de la mèche : ses taches y font des crins.
                    rang.append((crin(y, tombe * f, leve), case(robe[0], 0.5 + 0.22 * s, la + 0.10 * f)))
                rangs.append(rang)
            for dessus in (True, False):  # l'envers se voit entre deux mèches
                ids = [[F.sommet(p - (0 if dessus or k == 0 else cote * 0.004, 0, 0)) for p, _ in rang] for k, rang in enumerate(rangs)]
                for haut, bas, uvh, uvb in zip(ids, ids[1:], rangs, rangs[1:]):
                    tour = [*zip(haut, uvh), *reversed(list(zip(bas, uvb)))]
                    if (cote > 0) != dessus:
                        tour.reverse()
                    F.face([q for q, _ in tour], "couleurs", [uv for _, (_, uv) in tour], ton, 0.0, True)


def cheval_de_trait(F, n, graine, robe="robe_baie", ton=0.75, bas=("charbon", 0.35), crin=("charbon", 0.35)):
    """Un cheval de trait dans son harnais, d'aplomb. Le jeu le fait marcher."""
    bete = corps("cheval_de_trait", _cheval_de_trait, n, (2100, 760, 64))
    poser(F, bete, n, {None: (robe, ton), "patte": (robe, ton - 0.2), "nez": (robe, 0.05)}, (2.9, 1.7) if n else (1.6, 1.7), 0.3, 0.02, bas=(0.50, *bas))
    crane = _crane(NUQUE, NEZ)
    a, d, sous, cote, l = crane
    _face_de_cheval(F, crane, n, (robe, ton - 0.15), 1.03)
    _queue_de_cheval(F, n, (0, 0.70, 1.285), crin, 1.0, 0.0)
    if n < 2:
        _criniere(F, bete[3], (0.25, 0.29, 0.27, 0.24), crin, n, graine, 1)
        _criniere(F, bete[3], (0.14, 0.17, 0.17, 0.15), crin, n, graine + 1, -1)
        lame(F, [a - sous * 0.09 - d * 0.03 + cote * 0.035, a - sous * 0.09 - d * 0.03 - cote * 0.035, a - sous * 0.10 + d * 0.14 - cote * 0.02, a - sous * 0.10 + d * 0.21, a - sous * 0.10 + d * 0.13 + cote * 0.025], crin[0], [(0.28, 0.55), (0.72, 0.55), (0.68, 0.50), (0.5, 0.45), (0.32, 0.50)], crin[1], 0.012)
        for x, y in bete[3].pieds:
            _sabot(F, (x, y), 0.066, 0.075, n)
            if n == 0:  # les fanons, sur la couronne
                fuseau(F, [(x, y + 0.055, 0.205), (x, y + 0.045, 0.135), (x, y + 0.018, 0.052)], [0.046, 0.064, 0.074], 9, *bas, ((0.42, 0.46), (0.46, 0.40)), bouts=(False, False))
    _harnais(F, bete[3], n)
    if n == 0:  # la bride, et ses rênes rejetées sur le collier
        for t, r, h in ((0.60, 0.078, 0.088), (0.13, 0.093, 0.108)):
            o = a + d * l * t + sous * (0.022 if t > 0.5 else 0.03)
            fuseau(F, [o + cote * r * 1.03 * math.cos(q) + sous * h * 1.12 * math.sin(q) for q in (2 * math.pi * i / 10 for i in range(11))], [0.0095] * 11, 4, "cuir", 0.2, bouts=(False, False))
        for s in (-1, 1):
            mors = a + d * l * 0.82 + cote * s * 0.070 + sous * 0.03
            fuseau(F, [mors, a + d * l * 0.14 + cote * s * 0.094 + sous * 0.045], [0.0095] * 2, 4, "cuir", 0.2, bouts=(False, False))
            fuseau(F, [mors, v3(s * 0.150, -1.05, 1.36), v3(s * 0.205, -0.86, 1.33), v3(s * 0.225, -0.66, 1.42)], [0.008] * 4, 4, "cuir", 0.35, bouts=(False, False))


def longe(F, n, graine):
    """Un mètre de longe, qui pend un peu : de l'anneau du mors, à l'origine, vers l'arrière, à la main de qui mène la bête ; le bout qui
    en reste tombe de son poing. Le jeu l'étire de l'un à l'autre."""
    k, gros = (10, 4, 1)[n], (0.0095, 0.011, 0.014)[n]
    corde = [(0.0, i / k, -0.26 * (i / k) * (1 - i / k)) for i in range(k + 1)]
    if n < 2:
        corde += [(0.004, 1.02, -0.05), (0.012, 1.01, -0.16), (0.002, 1.03, -0.27)] if n == 0 else [(0.004, 1.02, -0.26)]
    fuseau(F, corde, [gros] * len(corde), (6, 4, 3)[n], "cuir", 0.30, bouts=(False, n < 2))
    if n == 0:  # le nœud, et l'anneau où il se prend
        fuseau(F, [(0, 0.012, -0.004), (0, 0.030, -0.009), (0, 0.055, -0.014)], [0.012, 0.017, 0.012], 6, "cuir", 0.15, bouts=(True, True))
        g.tube(F, [(0, 0.022 * math.cos(q), 0.022 * math.sin(q)) for q in (2 * math.pi * i / 8 for i in range(9))], [0.004] * 9, 4, "fer", bouts=(False, False))


# ---------- Ce qu'elle porte ----------

def sac_de_charrette(F, n, graine, toile="toile"):
    """Un sac plein, couché en travers de la caisse."""
    from rues import _ballot, _empile, _ligature
    l, p, h = 0.72, 0.42, 0.27
    _ballot(F, n, graine, l, p, h, toile, 0, None, 0.72, 3.2)
    if n < 2:
        C = g.Forme()
        _empile(C, n, "toile", [(0, 0, 0, 0.055, 0.05), (0, 0, 0.05, 0.03, 0.03), (0, 0, 0.12, 0.075, 0.05)], (9, 5, 4), graine + 1, bosse=0.1)
        F.ajouter(C.tourner(math.radians(84), "y"), (l / 2 - 0.035, 0, h * 0.46))
        if n == 0:
            _ligature(F, (l / 2 + 0.012, 0, h * 0.46), 0.036, graine + 2, "x", 2)


def bille(F, n, graine):
    """Une bille de bois en long dans la caisse, son écorce encore dessus. L'origine est dessous, au milieu."""
    r = 0.10
    g.tube(F, [(0, -1.22, r), (0.012, 0.0, r + 0.012), (0, 1.30, r)] if n == 0 else [(0, -1.22, r), (0, 1.30, r)], [r, r * 0.96, r * 0.90] if n == 0 else [r, r * 0.90], (13, 8, 5)[n], "rondins", graine=graine, couche_bout="bois_clair")


def fagot_de_charrette(F, n, graine):
    """Le fagot qu'un homme porte, couché en long. L'origine est dessous, au milieu."""
    from ateliers import fagot
    C = g.Forme()
    fagot(C, n, graine)
    F.ajouter(C.tourner(math.radians(90), "x"), (0, 0, 0.158))


def planches_de_charrette(F, n, graine):
    """Trois planches en long, l'une sur l'autre, le fil du bois avec elles. L'origine est dessous, au milieu."""
    tirage = random.Random(graine)
    for k in range(3):
        x, z, bout, du, variation = tirage.uniform(-0.012, 0.012), 0.030 * k, tirage.uniform(-0.05, 0.05), tirage.uniform(0, 3), tirage.random()
        if n == 2:
            if k:
                break
            haut = 0.087
        else:
            haut = z + 0.027
        x0, x1, y0, y1 = x - 0.105, x + 0.105, -1.30 + bout, 1.30 + bout
        for coins, large in ((((x0, y0, haut), (x1, y0, haut), (x1, y1, haut), (x0, y1, haut)), 0.21), (((x0, y1, z), (x1, y1, z), (x1, y0, z), (x0, y0, z)), 0.21),
                             (((x1, y0, z), (x1, y1, z), (x1, y1, haut), (x1, y0, haut)), haut - z), (((x0, y1, z), (x0, y0, z), (x0, y0, haut), (x0, y1, haut)), haut - z),
                             (((x0, y0, z), (x1, y0, z), (x1, y0, haut), (x0, y0, haut)), 0), (((x1, y1, z), (x0, y1, z), (x0, y1, haut), (x1, y1, haut)), 0)):
            F.plaque(coins, "bois_clair", [(du + (y if large else px), du + (px + pz)) for px, y, pz in coins], variation, 0.12)


def inscrire(inscrire_une):
    inscrire_une("attelage_caisse", "attelages", 0, caisse)
    inscrire_une("attelage_roue", "attelages", 0, roue_d_attelage)
    for k, options in enumerate((dict(), dict(robe="robe_grise", ton=0.35, bas=("robe_grise", 0.0), crin=("charbon", 0.8)), dict(robe="robe_rousse", ton=0.45, bas=("robe_rousse", 0.1), crin=("robe_rousse", 0.95)))):
        inscrire_une(f"attelage_cheval_{k}", "attelages", 0, cheval_de_trait, **options)
    inscrire_une("attelage_longe", "attelages", 0, longe)
    inscrire_une("attelage_sac", "attelages", 0, sac_de_charrette)
    inscrire_une("attelage_sac_noir", "attelages", 0, sac_de_charrette, toile="drap_brun")
    inscrire_une("attelage_bille", "attelages", 0, bille)
    inscrire_une("attelage_fagot", "attelages", 0, fagot_de_charrette)
    inscrire_une("attelage_planches", "attelages", 0, planches_de_charrette)
