"""Ce qu'un incendie laisse d'une maison : des pans de ses murs, ses poteaux rongés, ses bois tombés les uns sur les autres dans la
cendre, et la souche de sa cheminée.

Même repère que `kit.py` : un mur va le long de x, son dehors en y = 0 ; le reste se pose autour de l'origine. Rien n'y est noir :
la suie et la braise viennent du shader du bâti, qui les efface à mesure que les jours passent.
"""

from __future__ import annotations

import math
import random

import geometrie as g
from geometrie import v3


def _butte(F, n, tirage, rayon, haut):
    """Un tas de cendre et de gravois : haut au milieu, mort au bord, et qui s'enfonce un peu dans le sol. Rend sa hauteur en un point."""
    cotes, anneaux = (18, 11, 7)[n], ((0.3, 1.0), (0.56, 0.72), (0.8, 0.36), (0.98, 0.1), (1.14, -0.16)) if n < 2 else ((0.6, 0.7), (1.1, -0.12))
    phases = [tirage.uniform(0, 2 * math.pi) for _ in range(3)]
    grain = random.Random(tirage.random())  # à part : seul le niveau le plus proche a ce grain, et ce qu'on tire ensuite doit y tomber au même endroit
    bord = lambda t: 1 + 0.13 * math.sin(2 * t + phases[0]) + 0.08 * math.sin(5 * t + phases[1])
    haute = lambda t, part: haut * part * (1 + 0.3 * math.sin(3 * t + phases[2])) + (grain.uniform(-0.035, 0.035) if n == 0 and part > 0 else 0)
    centre, rangs = F.sommet((0, 0, haut * 1.05)), []
    for r, part in anneaux:
        rangs.append([F.sommet((rayon * r * bord(t) * math.cos(t), rayon * r * bord(t) * math.sin(t), haute(t, part))) for t in (2 * math.pi * k / cotes for k in range(cotes))])
    uv, v = (lambda i: (F.points[i][0], F.points[i][1])), tirage.random()
    for k in range(cotes):
        f = (centre, rangs[0][k], rangs[0][(k + 1) % cotes])
        F.face(f, "torchis", [uv(i) for i in f], v, 0.0, True)
        for a, b in zip(rangs, rangs[1:]):
            f = (a[k], b[k], b[(k + 1) % cotes], a[(k + 1) % cotes])
            F.face(f, "torchis", [uv(i) for i in f], v, 0.0, True)

    def hauteur(x, y):
        r = math.hypot(x, y) / (rayon * bord(math.atan2(y, x)))
        points = [(0.0, 1.05), *anneaux]
        for (r0, p0), (r1, p1) in zip(points, points[1:]):
            if r <= r1:
                return haut * (p0 + (p1 - p0) * (r - r0) / (r1 - r0))
        return 0.0
    return hauteur


def decombres(F, n, graine, bois=8, pierres=5):
    """Trois à quatre mètres de charpente à terre : des poutres rompues en travers les unes des autres, quelques planches, des pierres."""
    tirage = random.Random(graine)
    rayon = 1.75
    hauteur = _butte(F, n, tirage, rayon, 0.34)
    for k in range((bois, bois, 4)[n]):
        t, r, sens = tirage.uniform(0, 2 * math.pi), rayon * tirage.uniform(0, 0.72), tirage.uniform(0, math.pi)
        demi, pente = tirage.uniform(0.7, 1.55), math.radians(tirage.choice((-1, 1)) * tirage.uniform(3, 27 if k % 3 == 0 else 12))
        section, creux = tirage.uniform(0.11, 0.2), tirage.uniform(-0.03, 0.12)
        c = v3(r * math.cos(t), r * math.sin(t), 0)
        d = v3(math.cos(sens) * math.cos(pente), math.sin(sens) * math.cos(pente), math.sin(pente))
        # Le bout bas touche la butte : la poutre s'y appuie, l'autre bout est en l'air.
        bas = c - d * demi if d[2] > 0 else c + d * demi
        c[2] = hauteur(bas[0], bas[1]) + section / 2 - creux + demi * abs(d[2])
        if k % 4 == 3:
            g.planche(F, c - d * demi * 0.8, c + d * demi * 0.8, section * 1.5, 0.035, n, graine + 11 + k, dehors=(0, 0, 1), dos=True)
        else:
            g.poutre(F, c - d * demi, c + d * demi, section, section * tirage.uniform(0.8, 1.0), n, graine + 11 + k, dehors=(0, 0, 1), dos=True, couche="poutre", biseau=0.02)
    for k in range((pierres, pierres, 0)[n]):
        t, r = tirage.uniform(0, 2 * math.pi), rayon * tirage.uniform(0.35, 1.02)
        x, y, a, b, h = r * math.cos(t), r * math.sin(t), tirage.uniform(0.13, 0.27), tirage.uniform(0.11, 0.2), tirage.uniform(0.12, 0.24)
        P = g.Forme()
        g.bloc(P, -a, a, -b, b, -0.08, h, n, graine + 31 + k, couche="moellons", faces="agdhf", biseau=0.03)
        F.ajouter(P.tourner(tirage.uniform(0, math.pi)).tourner(tirage.uniform(-0.25, 0.25), "x").deplacer(x, y, hauteur(x, y)))


def souche(F, n, graine):
    """La cheminée d'une maison de bois, restée debout seule : l'âtre ouvert devant, le conduit au-dessus, son haut rompu."""
    tirage = random.Random(graine)
    if n == 2:
        g.bloc(F, -0.72, 0.72, -0.36, 0.44, -0.3, 1.35, n, graine, couche="moellons", faces="agdhf")
        g.bloc(F, -0.42, 0.42, -0.1, 0.44, 1.35, 3.0, n, graine + 1, couche="moellons", faces="agdhf")
        return
    rang, z = 0, -0.3
    while z < 3.05:
        h = tirage.uniform(0.17, 0.24)
        large = 0.72 if z < 1.35 else 0.42 + 0.3 * max(0.0, 1 - (z - 1.35) / 0.55)
        devant = -0.36 if z < 1.35 else -0.1
        jambe = z + h < 1.0  # sous le manteau, l'âtre est ouvert : une jambe de chaque côté, le contrecœur au fond
        rompu = max(0.0, (z - 2.3) / 0.8)
        for x0, x1, y0, y1 in ((-large, -large + 0.3, devant, 0.44), (large - 0.3, large, devant, 0.44), (-large + 0.3, large - 0.3, 0.2, 0.44)) if jambe else ((-large, large, devant, 0.44),):
            x = x0
            while x < x1 - 1e-6:
                fin = x + tirage.uniform(0.24, 0.42)
                fin = x1 if x1 - fin < 0.16 else fin
                if tirage.random() >= rompu * 0.75:
                    j = lambda: tirage.uniform(-0.018, 0.018)
                    g.bloc(F, x + 0.004 + (j() if x == x0 else 0), fin - 0.004 + (j() if fin == x1 else 0), y0 + j(), y1 + j(), z, z + h - 0.006, n, graine + rang * 17 + int(x * 50), couche="moellons", faces="agdhfb" if z > 0.7 else "agdhf", biseau=0.022)
                x = fin
        z, rang = z + h, rang + 1


def mur_rompu(F, n, graine, haut, ecart, baie=False):
    """Une travée d'un mur de pierre que son toit n'abrite plus : épais, il descend par assises. `baie` : une fenêtre y tient encore."""
    tirage, T, E = random.Random(graine), 1.5, 0.46
    paliers = [haut + tirage.uniform(-ecart, ecart) for _ in range(5)]

    def sommet(x):
        k = min(3, int(x / T * 4))
        part = x / T * 4 - k
        return paliers[k] * (1 - part) + paliers[k + 1] * part
    if n == 2:
        for x0, x1 in ((0, 0.5), (0.5, 1.0), (1.0, T)):
            for bas, tete in ((-0.7, 1.0), (2.1, sommet((x0 + x1) / 2))) if baie and x0 == 0.5 else ((-0.7, sommet((x0 + x1) / 2)),):
                if tete - bas > 0.1:
                    g.bloc(F, x0, x1, 0, E, bas, tete, n, graine, couche="moellons", faces="agdhfb" if bas > 0 else "agdhf")
        return
    z, rang = -0.7, 0
    while z < haut + ecart:
        h = tirage.uniform(0.17, 0.25) if n == 0 else 0.42
        x = 0.0
        while x < T - 1e-6:
            fin = x + (tirage.uniform(0.24, 0.46) if n == 0 else 0.5)
            fin = T if T - fin < 0.17 else fin
            if baie and 1.0 < z + h / 2 < 2.03:  # les pierres s'arrêtent au bord de la baie
                fin = 0.42 if x < 0.42 < fin else fin
                if 0.42 <= x < 1.1:
                    x = 1.1
                    continue
            if z + h * 0.6 < sommet((x + fin) / 2):
                j = lambda: tirage.uniform(-0.016, 0.016) if n == 0 else 0
                g.bloc(F, x + 0.004, fin - 0.004, j(), E + j(), z, z + h - 0.006, n, graine + rang * 19 + int(x * 40), couche="moellons", faces="agdhfb" if z > 0.6 else "agdhf", biseau=0.024)
            x = fin
        z, rang = z + h, rang + 1
    if baie and haut - ecart > 2.2:
        g.poutre(F, (0.3, E / 2, 2.08), (1.22, E / 2, 2.08), 0.13, E * 0.9, n, graine + 5, dos=True)


def poteau_brule(F, n, graine, haut, pente):
    """Ce qui reste d'un poteau de bois : rongé en pointe, un peu couché."""
    tirage = random.Random(graine)
    d = v3(pente, tirage.uniform(-0.5, 0.5) * pente, 1)
    pied, coude, bout = v3(0, 0.12, -0.35), v3(0, 0.12, 0) + d * haut * 0.72, v3(0.02, 0.12, 0) + d * haut
    g.poutre(F, pied, coude, 0.17, 0.16, n, graine, dos=True, biseau=0.03, bouts=(False, True))
    if n < 2:
        g.tube(F, [coude - d * 0.02, coude * 0.45 + bout * 0.55 + v3(0.012, 0, 0), bout], [0.085, 0.052, 0.008], (7, 4)[n], "poutre", graine=graine + 1, bouts=(False, False))


def inscrire(inscrire_une):
    for k in range(2):
        inscrire_une(f"muret_rompu_{k}", "feu", 1, mur_rompu, haut=(0.42, 0.7)[k], ecart=0.24)
        inscrire_une(f"mur_rompu_{k}", "feu", 1, mur_rompu, haut=(1.5, 2.1)[k], ecart=0.5)
        inscrire_une(f"pan_rompu_{k}", "feu", 1, mur_rompu, haut=(3.3, 3.0)[k], ecart=0.55, baie=bool(k))
        inscrire_une(f"poteau_brule_{k}", "feu", 0, poteau_brule, haut=(1.3, 2.35)[k], pente=(0.16, 0.05)[k])
    for k in range(3):
        inscrire_une(f"decombres_{k}", "feu", 0, decombres, bois=(8, 10, 6)[k], pierres=(5, 3, 8)[k])
    inscrire_une("souche", "feu", 0, souche)
