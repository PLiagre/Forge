"""Les murs bas : pierre sèche au bord d'un chemin ou d'une vigne, mur de clos coiffé de pierres, bornes et chasse-roues.

Un module couvre x de 0 à TRAVEE, comme les clôtures ; il se répète sans trou, à l'endroit ou retourné. Son pied descend sous
le sol pour suivre une pente.
"""

from __future__ import annotations

import math
import random

from geometrie import bloc, pierre, surface, v3

TRAVEE = 1.5
PIED = -0.7


def _coins(x0, x1, y0, y1, z0, z1, penche=0.0):
    """Huit coins d'une pierre ; `penche` lève son bout droit."""
    return {(i, j, k): ((x0, x1)[i], (y0, y1)[j], (z0, z1)[k] + penche * i) for i in (0, 1) for j in (0, 1) for k in (0, 1)}


def _coeur(F, x0, x1, ex, y0, y1, z0, z1, couche):
    """Le noyau d'un mur, en retrait de ses pierres : au fond d'un joint on voit du mortier dans l'ombre, jamais le jour."""
    p = _coins(x0 + ex, x1 - ex, y0, y1, z0, z1)
    for q in (((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), ((1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)),
              ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))):
        F.plaque([v3(*p[c]) for c in q], couche, [(p[c][0] + p[c][1], p[c][2]) for c in q], 0.3, 0.0)


def muret(F, n, graine, haut=0.72, pair=0):
    """Pierre sèche : des assises de pierres plates, de longueurs inégales, un fruit léger, des pierres de chant sur le dessus."""
    t = random.Random(graine + 401 + pair)
    demi = 0.25
    if n == 2:
        for y, s in ((-demi, 1), (demi, -1)):
            coins = [(0, y, PIED), (TRAVEE, y, PIED), (TRAVEE, y * 0.85, haut + 0.12), (0, y * 0.85, haut + 0.12)]
            F.plaque([v3(*p) for p in (coins if s > 0 else coins[::-1])], "moellons",
                     [(p[0] + pair * TRAVEE, p[2]) for p in (coins if s > 0 else coins[::-1])], 0.5, 0.2)
        dessus = [(0, -demi * 0.85, haut + 0.12), (TRAVEE, -demi * 0.85, haut + 0.12), (TRAVEE, demi * 0.85, haut + 0.12), (0, demi * 0.85, haut + 0.12)]
        F.plaque([v3(*p) for p in dessus], "moellons", [(p[0], p[1]) for p in dessus], 0.5, 0.4)
        return
    # Le bas, d'une pièce : on n'en voit que ce que la terre laisse.
    for y, s in ((-demi, 1), (demi, -1)):
        coins = [(0, y, PIED), (TRAVEE, y, PIED), (TRAVEE, y, 0.05), (0, y, 0.05)]
        F.plaque([v3(*p) for p in (coins if s > 0 else coins[::-1])], "moellons",
                 [(p[0], p[2]) for p in (coins if s > 0 else coins[::-1])], 0.5, 0.1)
    _coeur(F, 0, TRAVEE, 0, -demi * 0.8, demi * 0.8, 0, haut + 0.05, "moellons")
    z, k = 0.0, 0
    assises = [t.uniform(0.11, 0.19) for _ in range(5)] if n == 0 else [0.27, 0.27, 0.27]
    total = sum(assises)
    for e in assises:
        e *= haut / total
        large = demi * (1 - 0.13 * z / haut)
        for cote in (-1, 1):
            x = 0.0
            while x < TRAVEE - 1e-6:
                l = t.uniform(0.2, 0.46) if n == 0 else 0.75
                fin = TRAVEE if TRAVEE - x - l < 0.17 else x + l
                avance = t.uniform(-0.03, 0.025) if n == 0 else 0
                y0, y1 = sorted((cote * (large + avance), cote * 0.02))
                pierre(F, _coins(x + 0.006, fin - 0.006, y0, y1, z + 0.004, z + e - 0.004), n, graine + 13 * k, couche="moellons",
                       biseau=0.022, jeu=0.013, faces=("a" if cote < 0 else "f") + "hgd")
                x, k = fin, k + 1
        z += e
    # Les pierres de chant : debout, serrées, jamais de la même hauteur.
    x = 0.0
    while x < TRAVEE - 1e-6:
        l = t.uniform(0.09, 0.17) if n == 0 else 0.5
        fin = TRAVEE if TRAVEE - x - l < 0.07 else x + l
        h = t.uniform(0.1, 0.21) if n == 0 else 0.15
        pierre(F, _coins(x + 0.004, fin - 0.004, -demi * 0.92 + t.uniform(-0.02, 0.03) * (n == 0), demi * 0.92 + t.uniform(-0.03, 0.02) * (n == 0), haut - 0.02, haut + h, t.uniform(-0.03, 0.03) * (n == 0)),
               n, graine + 13 * k, couche="moellons", biseau=0.02, jeu=0.012, faces="afgdh")
        x, k = fin, k + 1


def tete_de_muret(F, n, graine, haut=0.72):
    """Le bout d'un mur de pierre sèche : de grosses pierres en travers, posées l'une sur l'autre, qui tiennent les petites."""
    t = random.Random(graine + 53)
    _coeur(F, -0.13, 0.13, 0.03, -0.25, 0.25, PIED, haut + 0.08, "moellons")
    assises = [0.3, 0.2, 0.17, 0.2, 0.15] if n == 0 else [0.52, 0.5]
    total, z = sum(assises), PIED * 0.4
    for k, e in enumerate(assises):
        e *= (haut + 0.13 - PIED * 0.4) / total
        demi, large = t.uniform(0.15, 0.2), t.uniform(0.27, 0.31)
        glisse = t.uniform(-0.03, 0.03) * (n == 0)
        pierre(F, _coins(-demi + glisse, demi + glisse, -large, large, z + 0.004, z + e - 0.004), n, graine + 17 * k, couche="moellons",
               biseau=0.03, jeu=0.018, faces="agdf" + ("h" if k + 1 == len(assises) or n == 0 else ""))
        z += e


def mur_de_clos(F, n, graine, haut=2.0, couche="moellons", pair=0):
    """Le mur d'un jardin clos : maçonné, coiffé de dalles à deux pentes qui débordent."""
    demi = 0.2
    for cote in (-1, 1):
        if cote < 0:
            surface(F, 0, TRAVEE, PIED, haut, n, couche, y=-demi, pas=0.13, relief_m=0.03, graine=graine, bombe=0.02, decalage=pair * TRAVEE)
        else:
            M = type(F)()
            surface(M, 0, TRAVEE, PIED, haut, n, couche, y=-demi, pas=0.13, relief_m=0.03, graine=graine + 5, bombe=0.02, decalage=pair * TRAVEE)
            M.tourner(math.pi).deplacer(TRAVEE, 0, 0)
            F.ajouter(M)
    t = random.Random(graine + 77)
    morceaux = 3 if n == 0 else 1
    for k in range(morceaux):
        x0, x1 = TRAVEE * k / morceaux, TRAVEE * (k + 1) / morceaux
        for cote in (-1, 1):
            bas, faite, dehors = haut - 0.02, haut + 0.2, cote * (demi + 0.09)
            y0, y1 = sorted((dehors, 0.0))
            leve = t.uniform(-0.012, 0.012) * (n == 0)
            hauts = (bas + 0.06 + leve, faite + leve) if cote < 0 else (faite + leve, bas + 0.06 + leve)
            coins = {(i, j, h): ((x0, x1)[i], (y0, y1)[j], hauts[j] if h else bas) for i in (0, 1) for j in (0, 1) for h in (0, 1)}
            pierre(F, coins, n, graine + 31 * k + (cote > 0) * 7, couche="pierre_taille", biseau=0.02, jeu=0.008,
                   faces=("a" if cote < 0 else "f") + "hb" + ("gd" if n < 2 else ""))


def pilier_de_clos(F, n, graine, haut=2.3):
    """Le pilier d'une entrée, et le bout d'un mur de clos : pierre de taille, chapeau en pointe."""
    e = 0.27
    _coeur(F, -e, e, 0.018, -e + 0.018, e - 0.018, PIED, haut + 0.01, "pierre_taille")
    z, k = PIED, 0
    while z < haut - 1e-6:
        h = haut - z if n else 0.36
        fin = min(haut, z + h)
        bloc(F, -e, e, -e, e, z + 0.004 * (n == 0), fin - 0.004 * (n == 0), n, graine + k, faces="agdf")
        z, k = fin, k + 1
    large = e + 0.07
    bloc(F, -large, large, -large, large, haut, haut + 0.12, n, graine + 91, faces="agdfhb")
    pointe = v3(0, 0, haut + 0.46)
    b = [v3(-e, -e, haut + 0.12), v3(e, -e, haut + 0.12), v3(e, e, haut + 0.12), v3(-e, e, haut + 0.12)]
    for i in range(4):
        F.plaque([b[i], b[(i + 1) % 4], pointe], "pierre_taille", [(0, 0), (2 * e, 0), (e, 0.45)], 0.5, 0.25)


def borne(F, n, graine):
    """Un chasse-roue : une pierre mal équarrie qui garde un angle ou le bord d'une montée."""
    t = random.Random(graine + 9)
    r, h, cotes = 0.17, 0.62, (9, 6, 4)[n]
    niveaux = [(PIED * 0.5, 1.12), (0.0, 1.1), (h * 0.55, 0.98), (h * 0.86, 0.8), (h, 0.42)] if n == 0 else [(PIED * 0.5, 1.1), (h * 0.7, 0.95), (h, 0.45)]
    v, anneaux = t.random(), []
    ecarts = [t.uniform(0.9, 1.1) for _ in range(9)]
    for z, l in niveaux:
        anneaux.append([F.sommet((r * l * ecarts[i] * math.cos(2 * math.pi * i / cotes), r * l * ecarts[i] * math.sin(2 * math.pi * i / cotes), z)) for i in range(cotes)])
    for k in range(len(anneaux) - 1):
        for i in range(cotes):
            j = (i + 1) % cotes
            a, b = 2 * math.pi * r * i / cotes, 2 * math.pi * r * (i + 1) / cotes
            F.face((anneaux[k][i], anneaux[k][j], anneaux[k + 1][j], anneaux[k + 1][i]), "pierre_taille",
                   ((a, niveaux[k][0]), (b, niveaux[k][0]), (b, niveaux[k + 1][0]), (a, niveaux[k + 1][0])), v, 0.35, True)
    haut = anneaux[-1]
    F.face(tuple(haut), "pierre_taille", [(F.points[i][0], F.points[i][1]) for i in haut], v, 0.7, True)


def inscrire(inscrire_):
    """Ajoute les pièces de ce fichier au catalogue du kit."""
    for k in range(2):
        inscrire_(f"muret_{k}", "murets", 1, muret, pair=k)
        inscrire_(f"mur_de_clos_{k}", "murets", 1, mur_de_clos, pair=k)
        inscrire_(f"mur_enduit_{k}", "murets", 1, mur_de_clos, couche="pierre_enduite", pair=k)
    inscrire_("tete_de_muret", "murets", 0, tete_de_muret)
    inscrire_("pilier_de_clos", "murets", 0, pilier_de_clos)
    inscrire_("borne", "murets", 0, borne)
