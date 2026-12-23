"""Ce qu'on voit d'un chantier : l'échafaudage, les fermes d'un toit nu, les matières qui attendent, la grue.

Même repère que `kit.py` : x le long du mur, vers la droite pour qui le regarde du dehors ; y vers l'intérieur ; z vers le
haut. L'échafaudage s'adosse au mur en y = 0 et avance vers -y ; le reste est posé autour de l'origine.

Les murs et la couverture d'un bâtiment qui monte ne sont pas ici : ce sont les siens, que le jeu découvre à mesure.
"""

from __future__ import annotations

import math
import random

import geometrie as g
from geometrie import v3

LEVEE = 1.9       # d'un plancher d'échafaudage au suivant
LARGE = 1.15      # ce qu'il avance devant le mur
TRAVEE = 1.5


def _perche(F, n, points, r, graine, couche="bois_clair"):
    """Un bois rond, à peine tordu."""
    g.tube(F, points, [r * (1 - 0.1 * k / max(1, len(points) - 1)) for k in range(len(points))], (8, 5, 3)[n], couche, graine=graine)


def _lien(F, ou, r, graine):
    """La corde qui tient deux bois : trois tours serrés."""
    for k in range(3):
        z = -0.03 + 0.03 * k
        g.tube(F, [ou + v3(r * math.cos(t), r * math.sin(t), z + 0.012 * math.sin(t + k)) for t in (math.pi * q / 3 for q in range(7))], [0.011] * 7, 4, "toile", graine=graine + k,
               bouts=(False, False))


def echafaudage(F, n, graine, echarpe=False):
    """Une travée d'échafaudage, haute d'une levée : une perche, sa lisse, deux boulins dans le mur, trois planches.
    `echarpe` : la perche en biais qui raidit une travée sur deux."""
    tirage = random.Random(graine)
    _perche(F, n, [v3(0, -LARGE, -0.02), v3(tirage.uniform(-0.02, 0.02), -LARGE + 0.02, LEVEE * 0.5), v3(0, -LARGE, LEVEE + 0.12)], 0.05, graine)
    _perche(F, n, [v3(-0.12, -LARGE + 0.09, LEVEE - 0.13), v3(TRAVEE + 0.12, -LARGE + 0.09, LEVEE - 0.11)], 0.04, graine + 1)
    if n < 2:
        for k, x in enumerate((0.04, 0.8)):
            _perche(F, n, [v3(x, -LARGE - 0.16, LEVEE - 0.06), v3(x, 0.05, LEVEE - 0.05)], 0.036, graine + 2 + k)
    lames = 3 if n < 2 else 1
    for k in range(lames):
        y = -LARGE + 0.16 + (LARGE - 0.3) * (k + 0.5) / lames
        g.planche(F, (-tirage.uniform(0.02, 0.1), y, LEVEE), (TRAVEE + tirage.uniform(0.02, 0.1), y, LEVEE), (LARGE - 0.3) / lames - 0.02, 0.045, n, graine + 6 + k, dehors=(0, 0, 1),
                  couche="bois_clair", dos=True)
    if echarpe and n < 2:
        _perche(F, n, [v3(0.02, -LARGE - 0.09, 0.12), v3(TRAVEE - 0.02, -LARGE - 0.09, LEVEE - 0.12)], 0.036, graine + 11)
    if n == 0:
        _lien(F, v3(0, -LARGE + 0.02, LEVEE - 0.12), 0.066, graine + 20)


def echafaudage_bout(F, n, graine):
    """La dernière perche d'un rang, et le garde-corps de l'étage."""
    _perche(F, n, [v3(0, -LARGE, -0.02), v3(0.01, -LARGE + 0.01, LEVEE * 0.5), v3(0, -LARGE, LEVEE + 0.12)], 0.05, graine)
    if n < 2:
        _perche(F, n, [v3(-0.05, -LARGE - 0.16, LEVEE - 0.06), v3(-0.05, 0.05, LEVEE - 0.05)], 0.036, graine + 1)
    if n == 0:
        _lien(F, v3(0, -LARGE + 0.02, LEVEE - 0.12), 0.066, graine + 20)


def ferme(F, n, graine, travees):
    """Une ferme de comble, posée sur les murs en z = 0 : l'entrait, deux arbalétriers, l'entrait retroussé, le poinçon."""
    from kit import DEBORD, PENTE, RETOUR, hauteur_du_toit
    l = travees * TRAVEE
    ligne = lambda x: hauteur_du_toit(l, x) - 0.2
    xc, H = l / 2, ligne(l / 2)
    g.poutre(F, (-0.16, 0, 0.0), (l + 0.16, 0, 0.0), 0.2, 0.18, n, graine, dos=True)
    for s in (0, 1):
        f = (lambda x: l - x) if s else (lambda x: x)
        g.poutre(F, (f(0.1), 0.02, 0.05), (f(xc), 0.02, H), 0.16, 0.14, n, graine + 1 + s, dos=True)
        if n < 2:
            g.poutre(F, (f(-DEBORD * 0.9), 0.02, ligne(-DEBORD * 0.9) + 0.02), (f(RETOUR + 0.1), 0.02, ligne(RETOUR + 0.1) + 0.02), 0.1, 0.1, n, graine + 3 + s, dos=True)
    if n < 2:
        z = H * 0.52
        demi = (H - z) / math.tan(PENTE)
        g.poutre(F, (xc - demi, -0.03, z), (xc + demi, -0.03, z), 0.14, 0.1, n, graine + 5, dos=True)
        g.poutre(F, (xc, 0.05, z), (xc, 0.05, H - 0.05), 0.13, 0.1, n, graine + 6, dos=True)


def pannes(F, n, graine, travees):
    """Ce qui relie deux fermes à une travée l'une de l'autre, le long de y : la faîtière et une panne par versant."""
    from kit import hauteur_du_toit
    l = travees * TRAVEE
    for k, x in enumerate((l / 2, l * 0.26, l * 0.74)):
        z = hauteur_du_toit(l, x) - 0.12
        g.poutre(F, (x, 0, z), (x, TRAVEE, z), 0.14, 0.14, n, graine + k, dehors=(0, 0, 1), dos=True, bouts=(False, False))
    if n < 2:
        for k in range(3):
            for s in (0, 1):
                f = (lambda x: l - x) if s else (lambda x: x)
                y = 0.25 + 0.5 * k
                g.poutre(F, (f(0.02), y, hauteur_du_toit(l, 0.02) - 0.06), (f(l / 2), y, hauteur_du_toit(l, l / 2) - 0.06), 0.08, 0.08, 1 if n == 0 else n, graine + 10 + 2 * k + s, dehors=(0, 1, 0), dos=True)


RETRAIT = 0.34  # d'un poteau de portique au nu du mur, qui viendra l'envelopper


def portique(F, n, graine, travees, h):
    """Le cadre de bois qui tient un étage dont les murs ne sont pas encore là : deux poteaux, leurs liens, la poutre."""
    l = travees * TRAVEE
    for s in (0, 1):
        f = (lambda x: l - x) if s else (lambda x: x)
        g.poutre(F, (f(RETRAIT), 0, -0.12), (f(RETRAIT), 0, h), 0.2, 0.2, n, graine + s, dos=True)
        if n < 2:
            g.poutre(F, (f(RETRAIT), 0, h - 0.95), (f(RETRAIT + 0.85), 0, h - 0.06), 0.13, 0.1, n, graine + 2 + s, dos=True)
    g.poutre(F, (RETRAIT - 0.14, 0, h + 0.05), (l - RETRAIT + 0.14, 0, h + 0.05), 0.23, 0.19, n, graine + 4, dos=True)


def solivage(F, n, graine, travees):
    """Ce qui relie deux portiques : une lisse contre chaque mur, et deux solives entre elles."""
    l = travees * TRAVEE
    for k, x in enumerate((RETRAIT, l * 0.36, l * 0.64, l - RETRAIT)):
        if n < 2 or k in (0, 3):
            g.poutre(F, (x, 0, 0.09), (x, TRAVEE, 0.09), 0.15, 0.17, n, graine + k, dehors=(0, 0, 1), dos=True, bouts=(False, False))


def grumes(F, n, graine):
    """Un tas de troncs ébranchés, calés sur deux rondins."""
    tirage = random.Random(graine)
    for x in (-0.95, 0.95):
        g.tube(F, [(x, -0.75, 0.06), (x, 0.75, 0.06)], [0.06, 0.055], (8, 5, 3)[n], "rondins", graine=graine + int(x * 10), couche_bout="bois_clair")
    k, r = 0, 0.15
    for rang, combien in enumerate((4, 3, 1)):
        for i in range(combien):
            y = (i - (combien - 1) / 2) * 2.02 * r + tirage.uniform(-0.015, 0.015)
            z = 0.12 + r + rang * 1.74 * r
            a, e = tirage.uniform(0.86, 1.08), tirage.uniform(-0.16, 0.16)
            points = [(-1.6 + e, y, z), (0.0, y + tirage.uniform(-0.02, 0.02), z + 0.01), (1.6 + e, y, z)] if n == 0 else [(-1.6 + e, y, z), (1.6 + e, y, z)]
            g.tube(F, points, [r * a * (1 - 0.13 * q / (len(points) - 1)) for q in range(len(points))], (12, 7, 5)[n], "rondins", graine=graine + 7 + k, couche_bout="bois_clair")
            k += 1


def equarris(F, n, graine):
    """Des poutres fraîchement équarries, empilées sur des cales, et leurs copeaux."""
    tirage = random.Random(graine)
    for x in (-1.0, 1.0):
        g.poutre(F, (x, -0.5, 0.05), (x, 0.5, 0.05), 0.1, 0.1, n, graine + int(x), dehors=(0, 0, 1), couche="poutre", dos=True)
    for rang in range(3):
        for i in range(3 - (rang == 2)):
            y, e = (i - 1) * 0.25 + 0.12 * (rang == 2) + tirage.uniform(-0.012, 0.012), tirage.uniform(-0.18, 0.18)
            g.poutre(F, (-1.65 + e, y, 0.21 + rang * 0.215), (1.65 + e, y, 0.21 + rang * 0.215), 0.2, 0.2, n, graine + 5 + rang * 4 + i, dehors=(0, 0, 1), couche="bois_clair", dos=True)
    if n == 0:
        for k in range(26):
            x, y, t = tirage.uniform(-1.9, 1.9), tirage.uniform(0.55, 1.35) * tirage.choice((-1, 1)), tirage.uniform(0, 3.1)
            c, s, a, b = math.cos(t), math.sin(t), tirage.uniform(0.05, 0.12), tirage.uniform(0.02, 0.045)
            z = tirage.uniform(0.008, 0.03)
            F.plaque([(x - a * c + b * s, y - a * s - b * c, z), (x + a * c + b * s, y + a * s - b * c, z + 0.02), (x + a * c - b * s, y + a * s + b * c, z), (x - a * c - b * s, y - a * s + b * c, z + 0.015)],
                     "bois_clair", [(0, 0), (2 * a, 0), (2 * a, 2 * b), (0, 2 * b)], tirage.random(), 0.3)


def blocs(F, n, graine):
    """Des pierres tirées de la carrière, dégrossies, en tas."""
    tirage = random.Random(graine)
    k = 0
    for rang, (lx, ly) in enumerate(((1.0, 0.72), (0.66, 0.4))):
        z, haut = rang * 0.38, 0.38
        x = -lx
        while x < lx - 0.2:
            long_ = min(tirage.uniform(0.42, 0.72), lx - x)
            y = -ly
            while y < ly - 0.18:
                large = min(tirage.uniform(0.32, 0.5), ly - y)
                h = haut * tirage.uniform(0.86, 1.0)
                if long_ > 0.2 and large > 0.18 and tirage.random() < (0.97 if rang == 0 else 0.86):
                    P = g.Forme()
                    g.bloc(P, 0, long_ - 0.03, 0, large - 0.03, 0, h, n, graine + k, couche="pierre_taille", faces="agdhb", biseau=0.03)
                    P.tourner(tirage.uniform(-0.09, 0.09)).deplacer(x + tirage.uniform(-0.02, 0.02), y + tirage.uniform(-0.03, 0.03), z)
                    F.ajouter(P)
                y += large
                k += 1
            x += long_
    if n == 0:
        for q in range(7):
            t, r, c = tirage.uniform(0, 6.28), tirage.uniform(1.15, 1.5), tirage.uniform(0.1, 0.2)
            P = g.Forme()
            g.bloc(P, 0, c * 1.4, 0, c, 0, c * 0.8, 1, graine + 60 + q, couche="moellons", faces="agdhb")
            P.tourner(tirage.uniform(0, 3.1)).deplacer(r * math.cos(t), r * 0.75 * math.sin(t), -0.02)
            F.ajouter(P)


def piquet(F, n, graine):
    """Un piquet et sa corde tendue vers le suivant, à une travée : le tracé d'une maison à venir."""
    g.poutre(F, (0, 0, -0.1), (0.015, 0, 0.62), 0.06, 0.05, n, graine, couche="bois_clair", dos=True, biseau=0.012)
    if n < 2:
        g.tube(F, [(0, 0, 0.5), (TRAVEE / 2, 0, 0.46), (TRAVEE, 0, 0.5)] if n == 0 else [(0, 0, 0.5), (TRAVEE, 0, 0.5)], [0.012] * (3 if n == 0 else 2), 4 if n == 0 else 3, "toile", graine=graine, bouts=(False, False))


def chevalets(F, n, graine):
    """Une poutre sur deux chevalets, à demi équarrie."""
    for x in (-1.0, 1.0):
        for s in (-1, 1):
            g.poutre(F, (x, s * 0.42, 0), (x, s * -0.1, 0.82), 0.08, 0.07, n, graine + int(2 * x) + s, dehors=(1, 0, 0), dos=True)
        if n < 2:
            g.poutre(F, (x + 0.05, -0.3, 0.3), (x + 0.05, 0.3, 0.3), 0.06, 0.05, n, graine + 9, dehors=(1, 0, 0), dos=True)
    g.poutre(F, (-1.9, 0, 0.86), (0.1, 0, 0.86), 0.24, 0.23, n, graine + 3, dehors=(0, 0, 1), couche="bois_clair", dos=True)
    g.tube(F, [(0.1, 0, 0.86), (1.85, 0, 0.87)], [0.15, 0.14], (12, 7, 5)[n], "rondins", graine=graine + 4, couche_bout="bois_clair")


HAUT_DE_GRUE = 6.4


def grue_pied(F, n, graine):
    """Le pied de la grue des bâtisseurs : deux semelles en croix, un fût, quatre bras de force."""
    for a, b in (((-2.1, 0, 0.13), (2.1, 0, 0.13)), ((0, -2.1, 0.13), (0, 2.1, 0.13))):
        g.poutre(F, a, b, 0.28, 0.26, n, graine, dehors=(0, 0, 1), dos=True, biseau=0.03)
    g.poutre(F, (0, 0, 0.1), (0, 0, HAUT_DE_GRUE), 0.36, 0.36, n, graine + 1, dos=True, biseau=0.03)
    for k, (x, y) in enumerate(((1.6, 0), (-1.6, 0), (0, 1.6), (0, -1.6))):
        g.poutre(F, (x, y, 0.2), (0, 0, 1.75), 0.16, 0.16, n, graine + 2 + k, dehors=(0, 1, 0) if y == 0 else (1, 0, 0), dos=True)


def grue_tete(F, n, graine):
    """Sa tête, qui tourne autour du fût : la flèche, la cage où deux hommes marchent, la corde et sa charge."""
    H, R, B = HAUT_DE_GRUE, 1.55, 1.05
    bout, pied = v3(3.7, 0, H + 1.5), v3(-2.5, 0, H - 0.98)
    g.poutre(F, pied, bout, 0.24, 0.2, n, graine + 8, dehors=(0, 1, 0), dos=True, biseau=0.025)
    g.poutre(F, (0.12, 0, H - 1.7), (1.9, 0, H + 0.72), 0.16, 0.14, n, graine + 9, dehors=(0, 1, 0), dos=True)
    g.poutre(F, (0, 0, H - 0.1), (0, 0, H + 0.35), 0.44, 0.44, n, graine + 10, dos=True, biseau=0.03)
    # Deux bras portent l'axe de la cage, pendus à la queue de la flèche.
    c, cotes = v3(-2.05, 0, 3.0), (20, 12, 8)[n]
    for s in (-1, 1):
        y = s * (B / 2 + 0.17)
        g.poutre(F, (0.3, y, c[2]), (c[0] - 0.35, y, c[2]), 0.2, 0.15, n, graine + 12 + s, dehors=(0, s, 0), dos=True)
        g.poutre(F, (c[0] - 0.2, y, c[2]), (pied[0] + 0.25, s * 0.14, pied[2] + 0.02), 0.14, 0.12, n, graine + 14 + s, dehors=(0, s, 0), dos=True)
        cercle = [c + v3(R * math.cos(t), s * B / 2, R * math.sin(t)) for t in (2 * math.pi * q / cotes for q in range(cotes + 1))]
        for q, (a, b) in enumerate(zip(cercle, cercle[1:])):
            g.poutre(F, a, b, 0.17, 0.08, 1 if n == 0 else n, graine + 20 + q, dehors=(0, s, 0), dos=n < 2, bouts=(False, False))
        if n < 2:
            for q in range(4):
                t = math.pi * q / 4 + 0.2
                g.poutre(F, c + v3(R * math.cos(t), s * B / 2, R * math.sin(t)), c - v3(R * math.cos(t), -s * B / 2, R * math.sin(t)), 0.1, 0.07, 1 if n == 0 else n, graine + 50 + q, dehors=(0, s, 0), dos=True, bouts=(False, False))
    for q in range(cotes):
        t = 2 * math.pi * (q + 0.5) / cotes
        d = v3(math.cos(t), 0, math.sin(t))
        a = c + d * (R - 0.03)
        g.planche(F, a + v3(0, -B / 2, 0), a + v3(0, B / 2, 0), 0.4 if n < 2 else 1.1, 0.035, 1 if n == 0 else n, graine + 80 + q, dehors=tuple(-d), couche="bois_clair", dos=True)
    g.tube(F, [c + v3(0, -B / 2 - 0.3, 0), c + v3(0, B / 2 + 0.3, 0)], [0.12, 0.12], (10, 6, 4)[n], "poutre", graine=graine + 110)
    # La corde : du treuil à la queue, le long de la flèche, puis la charge.
    x = bout[0] + 0.12
    if n < 2:
        g.tube(F, [c + v3(0.05, 0.3, 0.12), pied + v3(0.3, 0.13, 0.3), bout + v3(-0.1, 0.05, 0.16), bout + v3(0.12, 0, -0.1), v3(x, 0, 3.2)], [0.022] * 5, 5 if n == 0 else 3, "toile", graine=graine + 120)
        g.tube(F, [bout + v3(0, -0.1, 0.02), bout + v3(0, 0.1, 0.02)], [0.13, 0.13], 10 if n == 0 else 6, "poutre", graine=graine + 121)
    charge = g.Forme()
    g.bloc(charge, -0.36, 0.36, -0.24, 0.24, 0, 0.42, n, graine + 122, couche="pierre_taille", faces="agdhb", biseau=0.03)
    F.ajouter(charge.deplacer(x, 0, 2.55))
    if n == 0:
        for s in (-1, 1):
            g.tube(F, [(x, 0, 3.22), (x + s * 0.37, 0, 2.98), (x + s * 0.37, 0, 2.55)], [0.016] * 3, 4, "toile", graine=graine + 124 + s)


def inscrire(inscrire_une):
    from kit import ETAGE, LARGEURS, RDC
    for k in range(2):
        inscrire_une(f"echafaudage_{k}", "chantier", 1, echafaudage, echarpe=bool(k))
    inscrire_une("echafaudage_bout", "chantier", 0, echafaudage_bout)
    for t in LARGEURS:
        inscrire_une(f"ferme_{t}", "chantier", t, ferme, travees=t)
        inscrire_une(f"pannes_{t}", "chantier", t, pannes, travees=t)
        inscrire_une(f"portique_rdc_{t}", "chantier", t, portique, travees=t, h=RDC)
        inscrire_une(f"portique_etage_{t}", "chantier", t, portique, travees=t, h=ETAGE)
        inscrire_une(f"solivage_{t}", "chantier", t, solivage, travees=t)
    for nom, f in (("grumes", grumes), ("equarris", equarris), ("blocs", blocs), ("piquet", piquet), ("chevalets", chevalets), ("grue_pied", grue_pied), ("grue_tete", grue_tete)):
        inscrire_une(nom, "chantier", 0, f)
