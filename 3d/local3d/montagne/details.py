"""Ce qui fait vivre la cité : le marché et ses denrées, les outils, le linge, le foin, les torches, les étendards.

Même repère que `kit.py` : x le long du mur, vers la droite pour qui le regarde du dehors ; y vers l'intérieur ; z vers le
haut. Ce qui s'adosse a son mur en y = 0 et avance vers -y ; le reste est posé autour de l'origine.

Une étoffe porte la matière `couleurs`, une planche d'étoffes et de denrées dont chaque case fait un mètre. Son canal
« intérieur » ne dit pas une lumière, mais de combien le vent l'écarte : 0 là où elle tient, 1 à son bout libre.
"""

from __future__ import annotations

import math
import random

import numpy as np

import geometrie as g
from geometrie import v3

# Les cases de la planche, de gauche à droite et de bas en haut, huit par rangée : les mêmes que `matieres.py`.
CASES = ("etendard", "drapeau", "raye_rouge", "raye_ocre", "raye_bleu", "ecru", "drap_brun", "drap_vert",
         "garance", "guede", "gaude", "cuir", "pain", "fromage", "pomme", "chou",
         "navet", "oignon", "poisson", "osier", "terre_cuite", "braise", "botte", "tonneau",
         "poisson_peint", "miche", "cle", "mouton", "ciseaux", "chandelle", "marteau", "pot", "glace",
         "robe_rousse", "robe_pie", "robe_baie", "robe_grise", "laine", "soies", "plume_blanche",
         "plume_rousse", "feuille", "feuille_sombre", "feuille_vigne", "fleurs", "fumier", "viande", "charbon",
         "haillon", "raye_vert", "livree_azur", "livree_or", "livree_gueules", "peau")
BORD = 0.03  # une case ne se lit pas jusqu'à son bord : de loin, sa voisine y déteindrait
CADUQUE = 0.9  # l'usure d'une feuille de `couleurs` qui tombe : le jeu l'ôte l'hiver, chacune à son jour, d'après sa variation


def case(nom: str, u: float, v: float) -> tuple[float, float]:
    """Le point (u, v), de 0 à 1, d'une case de la planche, en mètres de texture."""
    k = CASES.index(nom)
    return k % 8 + BORD + (1 - 2 * BORD) * min(1.0, max(0.0, u)), k // 8 + BORD + (1 - 2 * BORD) * min(1.0, max(0.0, v))


# ---------- Les formes communes ----------

def etoffe(F, n, nom, coins, plis=(4, 6), souple=None, creux=0.0, onde=0.0, graine=0, dessous=True):
    """Une étoffe entre quatre coins (bas gauche, bas droite, haut droite, haut gauche). `creux` la fait pendre en son
    milieu, `onde` la plisse. `souple(u, v)` dit de combien le vent l'écarte."""
    a, b, c, d = (np.asarray(p, float) for p in coins)
    ondes = max(1, round(float(np.linalg.norm(b - a)) / 0.36))  # un pli tous les trente-six centimètres
    if onde and n < 2:
        plis = (ondes * (4 if n == 0 else 4), plis[1])
    nx, nz = (max(1, k >> n) for k in plis)
    droite = g.unitaire(np.cross(b - a, d - a))
    tirage = random.Random(graine)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    F.interieur = 0.0
    grille = []
    for j in range(nz + 1):
        v, ligne = j / nz, []
        for i in range(nx + 1):
            u = i / nx
            p = (a * (1 - u) + b * u) * (1 - v) + (d * (1 - u) + c * u) * v
            p = p + v3(0, 0, -creux * 4 * u * (1 - u) * (1 if souple is None else 1 - v))
            pli = math.sin(2 * math.pi * ondes * u + p1) * 0.75 + math.sin(4.6 * math.pi * ondes * u + p2 + v) * 0.25 if onde and n < 2 else 0.0
            p = p + droite * onde * pli * (1 - v * 0.65)
            ligne.append((p, u, v, 0.0 if souple is None else souple(u, v), pli))
        grille.append(ligne)
    teinte = tirage.uniform(0.45, 0.9)
    for sens in (1, -1) if dessous else (1,):
        ids = [[F.sommet(p + droite * 0.002 * sens) for p, *_ in ligne] for ligne in grille]
        for ligne, rang in zip(grille, ids):  # un pli sombre d'un côté est une crête de l'autre
            F.creux.update({i: 0.74 + 0.26 * q[4] * sens if onde else 1.0 for q, i in zip(ligne, rang)})
        for j in range(nz):
            for i in range(nx):
                # Les deux côtés se coupent sur la même diagonale : une maille gauche ne fait pas passer l'envers devant l'endroit.
                quatre = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)) if sens > 0 else ((j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1))
                F.interieur = tuple(grille[q][k][3] for q, k in quatre)
                F.face([ids[q][k] for q, k in quatre], "couleurs", [case(nom, grille[q][k][1], grille[q][k][2]) for q, k in quatre], teinte, 0.0, True)
    F.interieur = 0.0


def boule(F, centre, rayons, n, nom, graine=0):
    """Un fruit, une miche, une meule de fromage : une boule écrasée dont la couleur fait le tour."""
    k, m = ((9, 5), (6, 3), (4, 2))[n]
    c, r = np.asarray(centre, float), np.asarray(rayons if isinstance(rayons, tuple) else (rayons,) * 3, float)
    tirage = random.Random(graine)
    dep, teinte = tirage.uniform(0, 6.3), tirage.uniform(0.35, 1)
    anneaux = [[F.sommet(c + r * (math.cos(dep + 2 * math.pi * i / k) * math.cos(t), math.sin(dep + 2 * math.pi * i / k) * math.cos(t), math.sin(t))) for i in range(k)]
               for t in (-math.pi / 2 + math.pi * (j + 0.35) / (m - 0.3 + 0.35 * 2) for j in range(m))]
    for j in range(m - 1):
        for i in range(k):
            q = (i + 1) % k
            F.face((anneaux[j][i], anneaux[j][q], anneaux[j + 1][q], anneaux[j + 1][i]), "couleurs",
                   (case(nom, i / k, j / m), case(nom, (i + 1) / k, j / m), case(nom, (i + 1) / k, (j + 1) / m), case(nom, i / k, (j + 1) / m)), teinte, 0.05, True)
    F.face(anneaux[-1], "couleurs", [case(nom, 0.5 + 0.12 * math.cos(2 * math.pi * i / k), 0.93 + 0.05 * math.sin(2 * math.pi * i / k)) for i in range(k)], teinte, 0.05, True)


def tas(F, n, nom, x0, x1, y0, y1, z, r, graine, hauteur=2):
    """Des fruits rangés dans un carré, un second rang par-dessus. De loin, une bosse."""
    tirage = random.Random(graine)
    if n == 2:
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        boule(F, (x, y, z + r * 0.5), ((x1 - x0) * 0.52, (y1 - y0) * 0.52, r * 2.0), 1, nom, graine)
        return
    for rang in range(hauteur):
        a, b = x0 + r * (1 + rang), x1 - r * (1 + rang)
        c, d = y0 + r * (1 + rang), y1 - r * (1 + rang)
        kx, ky = max(1, round((b - a) / (2 * r)) + 1), max(1, round((d - c) / (2 * r)) + 1)
        for i in range(kx):
            for j in range(ky):
                x = (a + b) / 2 if kx == 1 else a + (b - a) * i / (kx - 1)
                y = (c + d) / 2 if ky == 1 else c + (d - c) * j / (ky - 1)
                boule(F, (x + tirage.uniform(-0.12, 0.12) * r, y + tirage.uniform(-0.12, 0.12) * r, z + r * (0.95 + 1.5 * rang)), r * tirage.uniform(0.86, 1.08), n, nom, graine + i * 7 + j * 31 + rang * 101)


def panier(F, n, graine, ou=(0, 0, 0), r=0.24, h=0.26, denree=None, anse=True):
    """Un panier d'osier tressé, plein ou vide."""
    o = np.asarray(ou, float)
    k = (14, 8, 6)[n]
    F.interieur = 0.0

    def anneau(rayon, z, ecart=0.0):
        return [F.sommet(o + (rayon * math.cos(2 * math.pi * i / k), rayon * math.sin(2 * math.pi * i / k), z + ecart)) for i in range(k)]
    dehors, dedans = [anneau(r * 0.76, 0), anneau(r * 0.95, h * 0.55), anneau(r, h)], [anneau(r * 0.94, h), anneau(r * 0.74, 0.03)]
    for suite, sens in ((dehors, 1), ([dehors[-1], dedans[0]], 1), (dedans, 1)):
        for q in range(len(suite) - 1):
            for i in range(k):
                j = (i + 1) % k
                F.face((suite[q][i], suite[q][j], suite[q + 1][j], suite[q + 1][i]), "couleurs",
                       (case("osier", i / k, q * 0.45), case("osier", (i + 1) / k, q * 0.45), case("osier", (i + 1) / k, q * 0.45 + 0.45), case("osier", i / k, q * 0.45 + 0.45)), 0.5, 0.2, True)
    F.plaque([F.points[i] for i in dedans[-1]], "couleurs", [case("osier", 0.5 + 0.4 * math.cos(2 * math.pi * i / k), 0.5 + 0.4 * math.sin(2 * math.pi * i / k)) for i in range(k)], 0.2)
    if anse and n < 2:
        g.tube(F, [o + (0, math.cos(t) * r, h + math.sin(t) * r * 0.95) for t in (math.pi * q / 8 for q in range(9))], [0.013] * 9, 5, "poutre", graine=graine, bouts=(False, False))
    if denree:
        tas(F, n, denree, o[0] - r * 0.7, o[0] + r * 0.7, o[1] - r * 0.7, o[1] + r * 0.7, o[2] + h * 0.62, r * 0.3, graine, 2)


# ---------- Le marché ----------

def etal(F, n, graine, toile="raye_rouge", vente="pain"):
    """Un étal, les acheteurs du côté -y : une table sur tréteaux, une toile tendue sur quatre perches, la marchandise
    dessus, les réserves dessous."""
    l, tirage = 2.5, random.Random(graine)
    haut = lambda y: 0.82 + 0.1 * (y + 0.55)  # la table penche vers l'acheteur
    lames = 5 if n < 2 else 1
    for k in range(lames):
        y = -0.55 + 1.05 * (k + 0.5) / lames
        g.planche(F, (-l / 2 + tirage.uniform(-0.04, 0.03), y, haut(y)), (l / 2 + tirage.uniform(-0.03, 0.04), y, haut(y)), 1.05 / lames - 0.008, 0.035, n, graine + k, dehors=(0, -0.1, 1), couche="poutre", dos=True)
    for x in (-l / 2 + 0.32, l / 2 - 0.32):
        for y, s in ((-0.36, -1), (0.32, 1)):
            for k in ((-1, 1) if n < 2 else (0,)):
                g.poutre(F, (x + k * 0.2, y + s * 0.06, -0.12), (x + k * 0.05, y, haut(y) - 0.02), 0.06, 0.06, n, graine + 10 + k + int(x * 3) + s, dos=True)
        if n < 2:
            g.poutre(F, (x, -0.42, haut(-0.4) - 0.06), (x, 0.38, haut(0.4) - 0.06), 0.08, 0.07, n, graine + 15 + int(x * 3), dehors=(0, 0, 1), dos=True)
    zf, zd, yf, yd = 2.05, 2.62, -0.95, 0.72
    for x in (-l / 2 - 0.05, l / 2 + 0.05):
        for y, z in ((yf, zf), (yd, zd)):
            g.tube(F, [(x, y, -0.35), (x + tirage.uniform(-0.02, 0.02), y, z + 0.1)], [0.034, 0.026], (7, 5, 3)[n], "rondins", graine=graine + int(x * 7 + y * 5), bouts=(False, True))
    # La toile creuse un peu entre ses perches ; son bord pend du côté de l'acheteur et bat au vent.
    etoffe(F, n, toile, ((-l / 2 - 0.1, yf - 0.05, zf), (l / 2 + 0.1, yf - 0.05, zf), (l / 2 + 0.1, yd + 0.05, zd), (-l / 2 - 0.1, yd + 0.05, zd)), (8, 5), None, 0.09, 0.0, graine)
    etoffe(F, n, toile, ((-l / 2 - 0.1, yf - 0.07, zf - 0.3), (l / 2 + 0.1, yf - 0.07, zf - 0.3), (l / 2 + 0.1, yf - 0.05, zf), (-l / 2 - 0.1, yf - 0.05, zf)), (10, 2), lambda u, v: 0.4 * (1 - v), 0, 0.03, graine + 1)
    # La marchandise, puis un drap sur le devant de la table.
    etoffe(F, n, "ecru", ((-l / 2 + 0.05, -0.6, 0.3), (l / 2 - 0.05, -0.6, 0.3), (l / 2 - 0.05, -0.585, haut(-0.56)), (-l / 2 + 0.05, -0.585, haut(-0.56))), (10, 3), lambda u, v: 0.12 * (1 - v), 0, 0.035, graine + 2)
    z = haut(-0.1) + 0.03
    if vente == "pain":
        for k in range(9 if n < 2 else 3):
            x = -1.05 + 2.1 * (k + 0.5) / (9 if n < 2 else 3)
            boule(F, (x, -0.33 + tirage.uniform(-0.03, 0.03), z + 0.05), (0.105 if n < 2 else 0.33, 0.15, 0.075), n, "pain", graine + k)
            if n < 2 and k % 2 == 0:
                boule(F, (x + 0.05, 0.02, z + 0.08), (0.17, 0.12, 0.08), n, "pain", graine + 40 + k)
        for k in range(4 if n < 2 else 2):
            g.tube(F, [(-0.85 + 0.42 * k, 0.33, z + 0.06), (-0.85 + 0.42 * k, 0.33, z + 0.19)], [0.17, 0.17], (12, 8, 5)[n], "bois_clair", graine=graine + 60 + k, bouts=(False, False))
            boule(F, (-0.85 + 0.42 * k, 0.33, z + 0.13), (0.165, 0.165, 0.075), n, "fromage", graine + 70 + k)
    elif vente == "legumes":
        for k, denree in enumerate(("chou", "pomme", "oignon", "navet")):
            x = -0.93 + 0.62 * k
            cageot(F, n, graine + 80 + k, denree, (x, -0.2, z), penche=0.1)
        if n < 2:
            panier(F, n, graine + 90, (-0.55, 0.3, z), 0.2, 0.2, "pomme")
            panier(F, n, graine + 91, (0.6, 0.3, z), 0.2, 0.2, "oignon")
    else:
        couleurs = ("garance", "guede", "gaude", "drap_vert", "drap_brun", "ecru")
        for k in range(6):
            x = -1.0 + 0.4 * k
            rouleau(F, n, couleurs[(k + graine) % 6], (x, -0.42, z + 0.09), (x, 0.4, z + 0.13), 0.09, graine + k)
            if k < 5 and n < 2:
                rouleau(F, n, couleurs[(k * 2 + 1 + graine) % 6], (x + 0.2, -0.4, z + 0.25), (x + 0.2, 0.38, z + 0.29), 0.085, graine + 20 + k)
        etoffe(F, n, couleurs[graine % 6], ((-0.75, -0.67, 0.38), (-0.1, -0.67, 0.38), (-0.1, -0.63, z + 0.02), (-0.75, -0.63, z + 0.02)), (4, 4), lambda u, v: 0.2 * (1 - v), 0, 0.012, graine + 33)
    if n < 2:
        cageot(F, n, graine + 95, {"pain": "pomme", "legumes": "chou"}.get(vente, "navet"), (-0.72, 0.1, 0.0))
        panier(F, n, graine + 96, (0.75, 0.05, 0), 0.25, 0.3, "oignon" if vente == "legumes" else None)


def rouleau(F, n, couleur, a, b, r, graine):
    """Un drap roulé."""
    k = (12, 7, 5)[n]
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = g.unitaire(b - a)
    e1 = g.unitaire(np.cross(v3(0, 0, 1), d))
    e2 = np.cross(d, e1)
    teinte = random.Random(graine).uniform(0.6, 1)
    ronds = [[F.sommet(p + (e1 * math.cos(2 * math.pi * i / k) + e2 * math.sin(2 * math.pi * i / k)) * r) for i in range(k)] for p in (a, b)]
    for i in range(k):
        j = (i + 1) % k
        F.face((ronds[0][i], ronds[0][j], ronds[1][j], ronds[1][i]), "couleurs", (case(couleur, i / k, 0), case(couleur, (i + 1) / k, 0), case(couleur, (i + 1) / k, 1), case(couleur, i / k, 1)), teinte, 0.0, True)
    for rond in (ronds[0][::-1], ronds[1]):
        F.plaque([F.points[i] for i in rond], "couleurs", [case(couleur, 0.5 + 0.3 * math.cos(2 * math.pi * i / k), 0.5 + 0.3 * math.sin(2 * math.pi * i / k)) for i in range(k)], teinte * 0.5, 0.0)


def cageot(F, n, graine, denree="pomme", ou=(0, 0, 0), penche=0.0, l=0.54, p=0.4, h=0.22):
    """Un casier à claire-voie, ouvert, plein à ras bord."""
    x, y, z = ou
    pente = lambda b: z + penche * b
    if n == 2:
        for a, b, c, d, s in ((-l / 2, -p / 2, l / 2, -p / 2, 1), (l / 2, -p / 2, l / 2, p / 2, 1), (l / 2, p / 2, -l / 2, p / 2, 1), (-l / 2, p / 2, -l / 2, -p / 2, 1)):
            F.plaque([(x + a, y + b, pente(b)), (x + c, y + d, pente(d)), (x + c, y + d, pente(d) + h), (x + a, y + b, pente(b) + h)], "planches", [(0, 0), (0.5, 0), (0.5, h), (0, h)], 0.5, 0.1)
    else:
        for k in range(3):
            q = h * (k + 0.5) / 3
            for b, s in ((-p / 2, -1), (p / 2, 1)):
                g.planche(F, (x - l / 2, y + b, pente(b) + q), (x + l / 2, y + b, pente(b) + q), h / 3 - 0.02, 0.014, 1, graine + k + s, dehors=(0, s, 0), couche="bois_clair", dos=True)
            for a, s in ((-l / 2, -1), (l / 2, 1)):
                g.planche(F, (x + a, y - p / 2, pente(-p / 2) + q), (x + a, y + p / 2, pente(p / 2) + q), h / 3 - 0.02, 0.014, 1, graine + 9 + k + s, dehors=(s, 0, 0), couche="bois_clair", dos=True)
        for a in (-l / 2 + 0.025, l / 2 - 0.025):
            for b in (-p / 2 + 0.025, p / 2 - 0.025):
                g.poutre(F, (x + a, y + b, pente(b)), (x + a, y + b, pente(b) + h + 0.02), 0.035, 0.035, 1, graine + 20, couche="bois_clair", dos=True)
        F.plaque([(x - l / 2, y - p / 2, pente(-p / 2) + 0.02), (x + l / 2, y - p / 2, pente(-p / 2) + 0.02), (x + l / 2, y + p / 2, pente(p / 2) + 0.02), (x - l / 2, y + p / 2, pente(p / 2) + 0.02)], "planches", [(0, 0), (0.5, 0), (0.5, 0.4), (0, 0.4)], 0.2)
    r = {"chou": 0.088, "pomme": 0.045, "oignon": 0.042, "navet": 0.052}[denree]
    if n == 1:
        r *= 1.6
    tas(F, n, denree, x - l / 2 + 0.02, x + l / 2 - 0.02, y - p / 2 + 0.02, y + p / 2 - 0.02, z + h - 1.35 * r, r, graine, 2)


def casier(F, n, graine, denrees=("pomme", "chou", "navet")):
    """Des casiers empilés en gradins, les pleins devant."""
    for k, denree in enumerate(denrees):
        cageot(F, n, graine + k * 13, denree, (0.0 if k < 2 else 0.58, -0.24 if k != 1 else 0.2, 0.0 if k != 1 else 0.235))
    cageot(F, 2 if n == 2 else n, graine + 50, denrees[0], (0, 0.2, 0.0))


def pots(F, n, graine):
    """Trois jarres de terre cuite et une cruche."""
    tirage = random.Random(graine)
    for k, (x, y, r, h) in enumerate(((-0.3, 0, 0.2, 0.52), (0.12, 0.08, 0.16, 0.4), (0.4, -0.06, 0.12, 0.28), (0.02, -0.25, 0.1, 0.22))):
        q = (14, 8, 6)[n]
        profil = [(0.62, 0), (0.95, 0.28), (1.0, 0.5), (0.72, 0.8), (0.42, 0.92), (0.5, 1.0)] if n < 2 else [(0.62, 0), (1.0, 0.5), (0.45, 1.0)]
        teinte = tirage.random()
        ronds = [[F.sommet((x + r * f * math.cos(2 * math.pi * i / q), y + r * f * math.sin(2 * math.pi * i / q), h * z)) for i in range(q)] for f, z in profil]
        for a in range(len(ronds) - 1):
            for i in range(q):
                j = (i + 1) % q
                F.face((ronds[a][i], ronds[a][j], ronds[a + 1][j], ronds[a + 1][i]), "couleurs", tuple(case("terre_cuite", u, profil[b][1]) for u, b in ((i / q, a), ((i + 1) / q, a), ((i + 1) / q, a + 1), (i / q, a + 1))), teinte, 0.1, True)
        F.plaque([F.points[i] - (0, 0, 0.03) for i in ronds[-1]], "fer", [(0.1 * math.cos(i), 0.1 * math.sin(i)) for i in range(q)], 0.1)


# ---------- Le travail ----------

def echelle(F, n, graine, h=3.5):
    """Une échelle appuyée contre un mur, le pied à un mètre de lui."""
    pied, demi = 0.95, 0.22
    haut = lambda t: v3(0, -pied * (1 - t) - 0.04, h * t)
    for s in (-1, 1):
        g.poutre(F, haut(0) + (s * demi * 1.15, 0, -0.06), haut(1) + (s * demi * 0.9, 0, 0), 0.065, 0.06, n, graine + s, dos=True, couche="rondins" if n == 2 else "poutre", biseau=0.018)
    barreaux = 11 if n < 2 else 5
    for k in range(barreaux):
        t = (k + 0.8) / (barreaux + 0.6)
        l = demi * (1.15 - 0.25 * t)
        g.tube(F, [haut(t) + (-l, 0, 0), haut(t) + (l, 0, 0)], [0.019, 0.019], (6, 4, 3)[n], "poutre", graine=graine + 10 + k, bouts=(False, False))


def _manche(F, n, x, h, y, graine):
    a, b = v3(x, -y, 0), v3(x + random.Random(graine).uniform(-0.07, 0.07), -0.04, h)
    g.tube(F, [a, b], [0.017, 0.015], (6, 4, 3)[n], "poutre", graine=graine)
    return a, g.unitaire(b - a)


def outils(F, n, graine):
    """Des outils debout contre un mur : une fourche, une pelle au tranchant ferré, un râteau, une faux décrochée."""
    # La fourche, dents en l'air.
    a, d = _manche(F, n, -0.45, 1.5, 0.42, graine)
    h = a + d * 1.5
    if n < 2:
        g.tube(F, [h + (-0.13, 0, 0.02), h + (0.13, 0, 0.02)], [0.012] * 2, 5, "fer")
        for x in (-0.13, 0.0, 0.13):
            g.tube(F, [h + (x, 0, 0.02), h + (x * 1.08, -0.02, 0.18), h + (x, 0.02, 0.34)], [0.01, 0.009, 0.004], 5, "fer")
    # La pelle, lame en l'air : du bois, un fer au bord.
    a, d = _manche(F, n, -0.08, 1.35, 0.36, graine + 1)
    h = a + d * 1.35
    g.planche(F, h, h + d * 0.34, 0.24, 0.022, n, graine + 2, dehors=(0, -1, 0), couche="poutre", dos=True)
    if n < 2:
        g.planche(F, h + d * 0.31, h + d * 0.38, 0.25, 0.026, n, graine + 3, dehors=(0, -1, 0), couche="fer", dos=True)
    # Le râteau.
    a, d = _manche(F, n, 0.3, 1.6, 0.45, graine + 4)
    h = a + d * 1.6
    g.poutre(F, h + (-0.3, 0, 0), h + (0.3, 0, 0), 0.045, 0.04, n, graine + 5, dos=True)
    if n == 0:
        for k in range(9):
            g.poutre(F, h + (-0.28 + 0.07 * k, 0, 0), h + (-0.28 + 0.07 * k, -0.1, 0.02), 0.013, 0.013, 1, graine + 6 + k, dehors=(1, 0, 0), dos=True)


def billot(F, n, graine):
    """Un billot, sa hache plantée, et le bois qu'on vient d'y fendre."""
    tirage = random.Random(graine)
    g.tube(F, [(0, 0, -0.05), (0, 0, 0.5)], [0.3, 0.27], (16, 9, 6)[n], "rondins", graine=graine, couche_bout="bois_clair", bouts=(False, True))
    a, b = v3(-0.03, 0.0, 0.52), v3(-0.62, -0.12, 0.86)
    g.tube(F, [a, b], [0.018, 0.02], (6, 4, 3)[n], "poutre", graine=graine + 1)
    if n < 2:
        F.interieur = 0.0
        fer = [(-0.1, -0.02, 0.6), (0.03, -0.02, 0.63), (0.1, 0.0, 0.47), (-0.06, 0.0, 0.46)]
        for y, s in ((-0.018, 1), (0.018, -1)):
            F.plaque([(x, y if z > 0.5 else 0.0, z) for x, _, z in fer][::s], "fer", [(x, z) for x, _, z in fer][::s], 0.5, 0.6)
        from kit import _buche
        for k in range(11 if n == 0 else 6):
            t, r = tirage.uniform(0, 6.28), tirage.uniform(0.42, 0.85)
            S = g.Forme()
            _buche(S, 0, 0, tirage.uniform(0.06, 0.085), -0.2, 0.2, n, graine + 10 + k)
            S.tourner(tirage.uniform(0, 3.1), "z").deplacer(r * math.cos(t), r * math.sin(t), 0.055)
            F.ajouter(S)


def brouette(F, n, graine):
    """Une civière à roue : deux longs bras, un fond de planches, une roue devant."""
    from kit import roue
    for s in (-1, 1):
        g.poutre(F, (s * 0.3, 1.0, 0.36), (s * 0.24, -0.95, 0.4), 0.07, 0.06, n, graine + s, dehors=(0, 0, 1), dos=True, biseau=0.016)
        g.poutre(F, (s * 0.29, 0.35, -0.02), (s * 0.28, 0.32, 0.38), 0.055, 0.055, n, graine + 3 + s, dos=True)
    lames = 4 if n < 2 else 1
    for k in range(lames):
        y = -0.5 + 0.95 * (k + 0.5) / lames
        g.planche(F, (-0.3, y, 0.42), (0.3, y, 0.42), 0.95 / lames - 0.01, 0.026, n, graine + 8 + k, dehors=(0, 0, 1), couche="poutre", dos=True)
    for s in (-1, 1):
        g.planche(F, (s * 0.31, -0.5, 0.55), (s * 0.31, 0.45, 0.55), 0.2, 0.024, n, graine + 14 + s, dehors=(s, 0, 0), couche="poutre", dos=True)
    R = g.Forme()
    roue(R, (0, 0, 0), 0.25, n, graine + 20, 6)
    F.ajouter(R.deplacer(0, -0.82, 0.23))


def roue_appuyee(F, n, graine):
    """Une roue de rechange appuyée contre un mur."""
    from kit import roue
    R = g.Forme()
    roue(R, (0, 0, 0), 0.6, n, graine, 10)
    F.ajouter(R.tourner(math.pi / 2, "z").tourner(math.radians(-14), "x").deplacer(0, -0.24, 0.56))


# ---------- La cour et les champs ----------

def linge(F, n, graine):
    """Une corde entre deux piquets, et la lessive qui y sèche."""
    l, tirage = 4.2, random.Random(graine)
    for s in (-1, 1):
        g.tube(F, [(s * l / 2, 0, -0.5), (s * (l / 2 + 0.06), 0, 1.95)], [0.045, 0.035], (7, 5, 3)[n], "rondins", graine=graine + s, bouts=(False, True))
    corde = lambda x: 1.86 - 0.16 * (1 - (2 * x / l) ** 2)
    k = (12, 6, 2)[n]
    g.tube(F, [(-l / 2 + l * i / k, 0, corde(-l / 2 + l * i / k)) for i in range(k + 1)], [0.008] * (k + 1), (5, 3, 3)[n], "toile", graine=graine, bouts=(False, False))
    x = -l / 2 + 0.35
    for i, (nom, large, long_) in enumerate((("ecru", 0.95, 1.15), ("drap_brun", 0.55, 0.8), ("ecru", 0.6, 0.95), ("guede", 0.75, 1.05))):
        large *= tirage.uniform(0.9, 1.05)
        z0, z1 = corde(x), corde(x + large)
        etoffe(F, n, nom, ((x, 0.0, z0 - long_), (x + large, 0.0, z1 - long_), (x + large, 0.0, z1), (x, 0.0, z0)), (8, 5), lambda u, v: 1.0 * (1 - v) ** 1.3, 0, 0.055, graine + 5 + i)
        x += large + tirage.uniform(0.05, 0.14)


def _butte(F, n, profil, couche, graine, tours=(30, 14, 7), bosse=0.05):
    """Un tas rond : un profil (rayon, hauteur) tourné, un peu irrégulier."""
    k, tirage = tours[n], random.Random(graine)
    phases = [tirage.uniform(0, 6.3) for _ in range(4)]
    teinte = tirage.random()
    pas = profil if n < 2 else profil[::2] + ([profil[-1]] if len(profil) % 2 == 0 else [])
    if n == 0:  # de près, une courbe entre les points du profil
        fin = []
        for q in range(len(profil) - 1):
            a, b, c, d = (np.array(profil[min(len(profil) - 1, max(0, q + e))]) for e in (-1, 0, 1, 2))
            fin += [tuple(b), tuple((9 * (b + c) - a - d) / 16)]
        pas = fin + [profil[-1]]
    ronds, s = [], 0.0
    for q, (r, z) in enumerate(pas):
        if q:
            s += math.dist(pas[q - 1], (r, z))
        ronds.append(([F.sommet((r * f * math.cos(t), r * f * math.sin(t), z)) for i in range(k) for t in (2 * math.pi * i / k,)
                       for f in (1 + bosse * (math.sin(2 * t + phases[0] + z) + 0.6 * math.sin(5 * t + phases[1] - z * 2) + 0.35 * math.sin(9 * t + phases[2])),)], s))
    tour = 2 * math.pi * max(r for r, _ in pas)
    for (a, sa), (b, sb) in zip(ronds, ronds[1:]):
        for i in range(k):
            j = (i + 1) % k
            F.face((a[i], a[j], b[j], b[i]), couche, ((tour * i / k, sa), (tour * (i + 1) / k, sa), (tour * (i + 1) / k, sb), (tour * i / k, sb)), teinte, 0.1, True)
    F.face(ronds[-1][0], couche, [(0.3 + 0.1 * math.cos(2 * math.pi * i / k), s + 0.1 * math.sin(2 * math.pi * i / k)) for i in range(k)], teinte, 0.1, True)


def meule(F, n, graine, h=3.1, r=1.55):
    """Une meule de foin montée autour de sa perche, coiffée en pointe pour que la pluie glisse."""
    _butte(F, n, [(r * 0.94, -0.3), (r * 0.98, 0.15), (r * 1.06, 0.7), (r * 1.02, 1.25), (r * 0.82, h * 0.58), (r * 0.52, h * 0.76), (r * 0.25, h * 0.9), (0.05, h * 0.99)], "chaume", graine)
    g.tube(F, [(0, 0, h * 0.8), (0.03, 0.02, h + 0.5)], [0.05, 0.035], (7, 5, 3)[n], "rondins", graine=graine)


def foin(F, n, graine):
    """Un tas de foin qu'on vient de décharger, une fourche dedans."""
    _butte(F, n, [(0.95, -0.12), (0.88, 0.12), (0.68, 0.38), (0.4, 0.58), (0.08, 0.68)], "chaume", graine, (22, 11, 6), 0.09)
    if n < 2:
        g.tube(F, [(0.18, -0.1, 0.4), (0.55, -0.35, 1.55)], [0.017, 0.015], 5, "poutre", graine=graine + 1)


def charrette_de_foin(F, n, graine):
    """La charrette du kit, chargée de foin plus haut que ses ridelles."""
    from kit import caisse_de_charrette, deteler
    caisse_de_charrette(F, n, graine)
    T = g.Forme()
    _butte(T, n, [(0.9, 0.0), (1.02, 0.3), (0.98, 0.62), (0.74, 0.95), (0.36, 1.16), (0.05, 1.22)], "chaume", graine + 5, (24, 12, 6), 0.06)
    T.points = [p * (0.8, 1.25, 1.0) for p in T.points]
    F.ajouter(T.deplacer(0, 0, 0.86))
    deteler(F)


def ruches(F, n, graine):
    """Trois ruches de paille sur leur banc, l'entrée au midi."""
    g.planche(F, (-0.95, 0, 0.38), (0.95, 0, 0.38), 0.44, 0.05, n, graine, dehors=(0, 0, 1), couche="poutre", dos=True)
    for x in (-0.75, 0.75):
        g.poutre(F, (x, -0.02, -0.2), (x, 0, 0.37), 0.1, 0.24, n, graine + int(x * 4), dos=True)
    for k in range(3):
        T = g.Forme()
        profil = [(0.2, 0.0), (0.215, 0.05), (0.205, 0.1), (0.21, 0.15), (0.19, 0.2), (0.185, 0.25), (0.15, 0.3), (0.12, 0.35), (0.05, 0.39), (0.015, 0.4)]
        _butte(T, n, profil, "chaume", graine + k, (14, 9, 6), 0.012)
        F.ajouter(T.deplacer(-0.62 + 0.62 * k, 0, 0.405))
        if n < 2:
            F.plaque([(-0.65 + 0.62 * k, -0.216, 0.42), (-0.59 + 0.62 * k, -0.216, 0.42), (-0.59 + 0.62 * k, -0.216, 0.46), (-0.65 + 0.62 * k, -0.216, 0.46)], "fer", [(0, 0), (0.06, 0), (0.06, 0.04), (0, 0.04)], 0.0)


# ---------- Les torches et les étendards ----------

FLAMME = (0.0, -0.40, 0.62)  # où brûle une torche, depuis son attache


def torche(F, n, graine):
    """Une torche dans sa griffe de fer. (0, 0, 0) est l'attache au mur ; la flamme brûle en `FLAMME`."""
    a, b = v3(0, -0.16, -0.12), v3(0, -0.38, 0.44)
    g.tube(F, [(0, 0.02, 0), (0, -0.2, 0.02)], [0.014, 0.012], (6, 4, 3)[n], "fer")
    if n < 2:
        g.tube(F, [(0, 0.02, -0.22), (0, -0.12, -0.12), (0, -0.19, 0.0)], [0.011] * 3, 5, "fer")
        g.tube(F, [(0.045 * math.cos(t), -0.215 + 0.045 * math.sin(t), 0.02) for t in (2 * math.pi * q / 10 for q in range(11))], [0.009] * 11, 4, "fer", bouts=(False, False))
    g.tube(F, [a, a * 0.3 + b * 0.7, b], [0.022, 0.028, 0.036], (8, 5, 3)[n], "rondins", graine=graine)
    g.tube(F, [b - (0, -0.012, 0.03), b + (0, -0.03, 0.09), b + (0, -0.045, 0.15)], [0.046, 0.056, 0.04], (9, 6, 4)[n], "toile", graine=graine + 1, variation=0.1)


def etendard(F, n, graine, large=0.95, long_=2.5):
    """L'étendard de Savoie, pendu à sa traverse contre un mur. (0, 0, 0) est le milieu de la traverse, au ras du mur."""
    y = -0.2
    g.tube(F, [(-large / 2 - 0.12, y, 0), (large / 2 + 0.12, y, 0)], [0.022, 0.022], (7, 5, 3)[n], "poutre", graine=graine)
    if n < 2:
        for x in (-large / 2 + 0.08, large / 2 - 0.08):
            g.tube(F, [(x, 0.02, 0.08), (x, y, 0.03)], [0.012, 0.011], 5, "fer")
        for s in (-1, 1):
            boule(F, (s * (large / 2 + 0.14), y, 0), 0.035, n, "gaude", graine + s)
    # Le bas se partage en deux pointes.
    pointe = 0.42
    etoffe(F, n, "etendard", ((-large / 2, y - 0.01, -long_ + pointe), (large / 2, y - 0.01, -long_ + pointe), (large / 2, y - 0.01, -0.02), (-large / 2, y - 0.01, -0.02)), (8, 8), lambda u, v: 0.62 * (1 - v) ** 1.2, 0, 0.0, graine)
    for s in (-1, 1):
        for sens in (1, -1):
            tri = [(s * large / 2, y - 0.01, -long_), (0, y - 0.01, -long_ + pointe), (s * large / 2, y - 0.01, -long_ + pointe)]
            uv = [case("etendard", 0.5 + s * 0.5, 0.03), case("etendard", 0.5, 0.0), case("etendard", 0.5 + s * 0.5, 0.0)]
            ordre = 1 if s * sens < 0 else -1
            F.interieur = (0.85, 0.62, 0.62)[::ordre]
            F.plaque([v3(*p) + (0, 0.002 * -sens, 0) for p in tri][::ordre], "couleurs", uv[::ordre], 0.5, 0.0)
    F.interieur = 0.0


def drapeau(F, n, graine, h=3.2, large=1.75, haut=1.15):
    """Le drapeau de Savoie au bout de sa hampe. (0, 0, 0) est le pied de la hampe ; l'étoffe flotte vers x."""
    g.tube(F, [(0, 0, -0.6), (0, 0, h)], [0.045, 0.028], (8, 5, 3)[n], "poutre", graine=graine)
    if n < 2:
        boule(F, (0, 0, h + 0.05), 0.06, n, "gaude", graine)
    etoffe(F, n, "drapeau", ((0.03, 0, h - 0.12 - haut), (large, 0, h - 0.25 - haut), (large, 0, h - 0.2), (0.03, 0, h - 0.1)), (8, 5), lambda u, v: u ** 0.9, 0, 0.0, graine)


def enseigne_peinte(F, n, graine, image="botte"):
    """Une enseigne de métier : une planche découpée, peinte des deux côtés, pendue à sa potence de fer."""
    k = (6, 4, 3)[n]
    g.tube(F, [(0, 0.02, 0), (0, -0.98, 0.02)], [0.016, 0.012], k, "fer")
    if n < 2:
        g.tube(F, [(0, 0.02, -0.4), (0, -0.14, -0.26), (0, -0.36, -0.12), (0, -0.56, 0.0)], [0.012] * 4, k, "fer", bouts=(False, False))
        g.tube(F, [(0, -0.98 + 0.05 * math.cos(t) - 0.05, 0.02 + 0.05 * math.sin(t)) for t in (2 * math.pi * q / 8 * 0.8 for q in range(9))], [0.008] * 9, 4, "fer")
        for y in (-0.42, -0.8):
            g.tube(F, [(0, y, 0.0), (0, y, -0.12)], [0.006, 0.006], 4, "fer", bouts=(False, False))
    y0, y1, z0, z1 = -0.92, -0.3, -0.72, -0.12
    for s in (1, -1):
        coins = [(0.016 * s, y1, z0), (0.016 * s, y0, z0), (0.016 * s, y0, z1), (0.016 * s, y1, z1)]
        uv = [case(image, 0, 0), case(image, 1, 0), case(image, 1, 1), case(image, 0, 1)]
        F.plaque(coins[::-s], "couleurs", uv[::-s], 0.5, 0.0)
    if n < 2:
        for a, b in (((y0, z0), (y1, z0)), ((y0, z1), (y1, z1)), ((y0, z0), (y0, z1)), ((y1, z0), (y1, z1))):
            g.poutre(F, (0, *a), (0, *b), 0.045, 0.05, n, graine + 5, dehors=(1, 0, 0), dos=True)


def glacons(F, n, graine, l=1.5):
    """Des glaçons sous un égout, sur une travée ; ils pendent de z = 0. Leur usure est entière, et leur canal « intérieur » dit
    à combien de mètres de l'égout est chaque point : le jeu les rentre quand la neige fond."""
    tirage = random.Random(graine)
    nombre = (14, 7, 0)[n]
    for k in range(nombre):
        x, long_ = l * (k + 0.5 + tirage.uniform(-0.35, 0.35)) / nombre, 0.05 + 0.46 * tirage.random() ** 2.4
        r, cotes = 0.008 + 0.034 * long_, 5 if n == 0 else 3
        penche, teinte = tirage.uniform(-0.02, 0.02), tirage.uniform(0.4, 1)
        anneaux = [[F.sommet((x + penche * q + r * f * math.cos(2 * math.pi * i / cotes), r * f * math.sin(2 * math.pi * i / cotes), -long_ * q)) for i in range(cotes)]
                   for q, f in ((0.0, 1.0), (0.35, 0.72), (0.75, 0.34))]
        bout = F.sommet((x + penche, 0, -long_))
        for a in range(len(anneaux) - 1):
            for i in range(cotes):
                j = (i + 1) % cotes
                coins = (anneaux[a + 1][i], anneaux[a + 1][j], anneaux[a][j], anneaux[a][i])
                F.interieur = tuple(-F.points[s][2] for s in coins)
                F.face(coins, "couleurs", [case("glace", u, v) for u, v in ((i / cotes, a * 0.4 + 0.4), ((i + 1) / cotes, a * 0.4 + 0.4), ((i + 1) / cotes, a * 0.4), (i / cotes, a * 0.4))],
                       teinte, 1.0, True)
        for i in range(cotes):
            j = (i + 1) % cotes
            coins = (bout, anneaux[-1][j], anneaux[-1][i])
            F.interieur = tuple(-F.points[s][2] for s in coins)
            F.face(coins, "couleurs", [case("glace", 0.5, 1), case("glace", (i + 1) / cotes, 0.8), case("glace", i / cotes, 0.8)], teinte, 1.0, True)
    F.interieur = 0.0


def inscrire(inscrire_une):
    for k, (toile, vente) in enumerate((("raye_rouge", "pain"), ("raye_ocre", "legumes"), ("raye_bleu", "draps"), ("ecru", "legumes"))):
        inscrire_une(f"etal_{k}", "details", 0, etal, toile=toile, vente=vente)
    for k, d in enumerate((("pomme", "chou", "navet"), ("oignon", "pomme", "chou"))):
        inscrire_une(f"casier_{k}", "details", 0, casier, denrees=d)
    inscrire_une("panier_0", "details", 0, lambda F, n, graine: panier(F, n, graine, denree="pomme"))
    inscrire_une("panier_1", "details", 0, lambda F, n, graine: panier(F, n, graine, r=0.27, h=0.32))
    for nom, f in (("pots", pots), ("echelle", echelle), ("outils", outils), ("billot", billot), ("brouette", brouette), ("roue_appuyee", roue_appuyee), ("linge", linge),
                   ("meule", meule), ("foin", foin), ("charrette_de_foin", charrette_de_foin), ("ruches", ruches), ("torche", torche), ("etendard", etendard), ("drapeau", drapeau)):
        inscrire_une(nom, "details", 0, f)
    for k in range(3):
        inscrire_une(f"glacons_{k}", "details", 1, glacons)
    for k, image in enumerate(("botte", "tonneau", "poisson_peint", "miche", "cle", "mouton", "ciseaux", "chandelle", "marteau", "pot")):
        inscrire_une(f"enseigne_{k}", "details", 0, enseigne_peinte, image=image)
