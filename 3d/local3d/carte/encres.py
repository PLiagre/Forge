"""Dessine à la plume ce que la carte montre de loin : ses montagnes, ses bois, ses champs, ses villages, ses villes en miniature, ce que ses provinces ont bâti, ses
nefs et sa rose des vents.

    py 3d/local3d/carte/encres.py                         les quatre planches, dans Unity
    py 3d/local3d/carte/encres.py --apercu <dossier>      et tout, posé sur un papier teinté
    py 3d/local3d/carte/encres.py --seulement encres      une seule planche : encres, villes, terroirs, ornements

Tout se trace ici, trait par trait, d'un hasard fixé : aucune image n'est lue. Quatre planches sortent :

    encres-de-carte.png     rouge, l'encre ; vert, le lavis d'ombre ; bleu, le clair ; alpha, ce que le dessin cache de ce qui est derrière lui
    villes-de-carte.png     les villes en couleurs, une rangée par façon de bâtir
    terroirs-de-carte.png   ce qu'une province a bâti et qui se voit près de son bourg, en couleurs, une case par bâtiment
    ornements-de-carte.png  la rose des vents, les nefs et les bêtes de la mer, en couleurs

`Montagne/Modeles/encres-de-carte.json` dit la case, le nom et la place de chaque dessin.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ICI = Path(__file__).resolve().parent
ACTIFS = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D"
SORTIE = ACTIFS / "Pont" / "Resources" / "Forge"
FICHE = ACTIFS / "Montagne" / "Modeles" / "encres-de-carte.json"

CASE = 256        # le côté d'une case, en pixels
FIN = 4           # combien de pixels de travail par pixel de la planche
PIED = 26         # la hauteur du pied d'un dessin au-dessus du bas de sa case


# ---------- La plume ----------

def lisse(points, pas=1.5):
    """Une courbe souple qui passe par ces points (Catmull-Rom), semée tous les `pas` pixels."""
    p = [np.array(q, float) for q in points]
    if len(p) < 2:
        return np.array(p)
    p = [2 * p[0] - p[1], *p, 2 * p[-1] - p[-2]]
    sortie = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        n = max(2, int(np.hypot(*(c - b)) / pas))
        for t in np.linspace(0, 1, n, endpoint=False):
            sortie.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    sortie.append(p[-2])
    return np.array(sortie)


def droit(points, pas=1.5):
    """La ligne brisée de ces points, semée tous les `pas` pixels."""
    sortie = []
    for a, b in zip(points, points[1:]):
        a, b = np.array(a, float), np.array(b, float)
        n = max(2, int(np.hypot(*(b - a)) / pas))
        sortie += [a + (b - a) * t for t in np.linspace(0, 1, n, endpoint=False)]
    sortie.append(np.array(points[-1], float))
    return np.array(sortie)


def onde(t, n, pas, force):
    """Un tremblement de main : une suite douce de n valeurs autour de 0."""
    clefs = [t.gauss(0, 1) for _ in range(int(n / pas) + 3)]
    x = np.arange(n) / pas
    i = x.astype(int)
    f = x - i
    f = f * f * (3 - 2 * f)
    k = np.array(clefs)
    return force * (k[i] * (1 - f) + k[i + 1] * f)


class Dessin:
    """Une case qui se dessine : l'encre, le lavis, le clair, et ce qu'il cache. x vers la droite, y vers le haut, en pixels de la planche ; (0, 0) est son pied."""

    def __init__(self, graine, largeur=CASE, hauteur=CASE, pied=PIED):
        self.t, self.largeur, self.hauteur, self.pied = random.Random(graine), largeur, hauteur, pied
        self.encre, self.lavis, self.clair, self.cache = (Image.new("L", (largeur * FIN, hauteur * FIN), 0) for _ in range(4))
        self.arbres = []    # ceux d'un bois, dans l'ordre : `en_hiver` les redessine à leur place

    def _la(self, p):
        return ((p[0] + self.largeur / 2) * FIN, (self.hauteur - self.pied - p[1]) * FIN)

    def trait(self, points, large, fin=None, force=255, tremble=0.7, effile=(0.35, 0.15), courbe=True, sur=None):
        """Un trait de plume, de `large` à `fin` pixels ; `effile` : ce qu'il garde de sa largeur à chaque bout."""
        q = lisse(points) if courbe else droit(points)
        n = len(q)
        if n < 2:
            return
        q = q + np.stack([onde(self.t, n, 14, tremble), onde(self.t, n, 14, tremble)], 1)
        u = np.linspace(0, 1, n)
        fin = large if fin is None else fin
        w = (large + (fin - large) * u) * np.minimum(1, effile[0] + (1 - effile[0]) * u / 0.12) * np.minimum(1, effile[1] + (1 - effile[1]) * (1 - u) / 0.18)
        w = w * (1 + onde(self.t, n, 9, 0.09))
        d = ImageDraw.Draw(sur or self.encre)
        for (x, y), r in zip((self._la(p) for p in q), np.maximum(0.3, w * FIN / 2)):
            d.ellipse((x - r, y - r, x + r, y + r), fill=force)

    def plein(self, points, sur, force=255, flou=0.0, dans=None):
        """Un aplat sur l'une des quatre feuilles ; `flou` en fond le bord ; `dans` le tient dans une autre forme."""
        m = Image.new("L", sur.size, 0)
        ImageDraw.Draw(m).polygon([self._la(p) for p in points], fill=force)
        if flou:
            m = m.filter(ImageFilter.GaussianBlur(flou * FIN))
        if dans is not None:
            m = ImageChops.multiply(m, dans)
        sur.paste(ImageChops.lighter(sur, m))

    def forme(self, points):
        m = Image.new("L", self.encre.size, 0)
        ImageDraw.Draw(m).polygon([self._la(p) for p in points], fill=255)
        return m

    def poser(self, points, fondu=0.0, part=1.0):
        """Ce qui suit passe devant : la forme efface ce qui est derrière elle. `fondu` : la hauteur sur laquelle son pied s'efface dans la terre ; `part` : ce qu'elle en efface."""
        m = self.forme(points)
        if part < 1:
            m = m.point(lambda v: round(v * part))
        if fondu:
            h = m.size[1]
            y = np.arange(h)[:, None]
            bas = (self.hauteur - self.pied) * FIN
            m = Image.fromarray((np.array(m, float) * np.clip((bas - y) / (fondu * FIN), 0, 1)).astype(np.uint8))
        inverse = ImageChops.invert(m)
        for feuille in (self.encre, self.lavis, self.clair):
            feuille.paste(ImageChops.multiply(feuille, inverse))
        self.cache.paste(ImageChops.lighter(self.cache, m))
        return m

    def rendre(self):
        taille = (self.largeur, self.hauteur)
        return Image.merge("RGBA", [f.resize(taille, Image.LANCZOS) for f in (self.encre, self.lavis, self.clair, self.cache)])


# ---------- Les montagnes ----------

def profil(t, a, b, creux, rude, n=5):
    """La pente d'un versant, d'un pied `a` à une cime `b` : creusée, puis cassée de moitié en moitié sans jamais surplomber."""
    x = [0.0, 1.0]
    y = [0.0, 0.0]
    ampleur = rude
    for _ in range(n):
        u, v = [x[0]], [y[0]]
        for i in range(len(x) - 1):
            m = x[i] + (x[i + 1] - x[i]) * t.uniform(0.36, 0.64)
            u += [m, x[i + 1]]
            v += [(y[i] + y[i + 1]) / 2 + t.gauss(0, ampleur), y[i + 1]]
        x, y = u, v
        ampleur *= 0.56
    return [np.array([a[0] + (b[0] - a[0]) * p, a[1] + (b[1] - a[1]) * float(np.clip(p ** creux + q * min(1.0, 6 * p, 5 * (1 - p)), 0, 0.985 if p < 1 else 1))]) for p, q in zip(x, y)]


def au_bord(bord, y):
    """L'abscisse d'un versant à cette hauteur : la plus proche du pied."""
    for p, q in zip(bord, bord[1:]):
        if (p[1] <= y) != (q[1] <= y):
            return p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1])
    return bord[-1][0]


def cime(d, x, large, haut, rude=0.10, creux=1.2, biais=0.0, traits=10, neige=False, base=0.0):
    """Une montagne : son ciel découpé, l'arête qui descend vers nous, le versant de droite à l'ombre et ses hachures."""
    t = d.t
    s = np.array([x + biais * large, base + haut])
    g = profil(t, (x - large, base), s, creux, rude)
    dr = profil(t, (x + large * t.uniform(0.94, 1.08), base), s, creux * t.uniform(0.9, 1.08), rude)
    contour = g + dr[::-1][1:]
    forme = d.poser([*contour, (dr[0][0], base - 14), (g[0][0], base - 14)], fondu=18)
    # L'arête descend de la cime vers nous, de coude en coude.
    pied = np.array([x + large * t.uniform(-0.12, 0.16), base + haut * t.uniform(0.0, 0.06)])
    arete = [s]
    for k in range(1, 8):
        u = k / 7
        arete.append(s + (pied - s) * np.array([u ** 0.85, u]) + np.array([(1 if k % 2 else -1) * haut * t.uniform(0.018, 0.062) * (1.1 - 0.5 * u), 0]))
    # L'ombre : tout ce qui est à droite de l'arête, plus forte contre elle.
    d.plein([*arete, *dr], d.lavis, 128, 1.6, forme)
    milieu = [a + np.array([(au_bord(dr, a[1]) - a[0]) * 0.42, 0]) for a in arete]
    d.plein([*arete, *milieu[::-1]], d.lavis, 225, 5.0, forme)
    d.plein([*[p for p in g if p[1] > base + 0.18 * haut], *arete[:6]], d.clair, 210, 7.0, forme)
    # Au jour, des côtes plus courtes, chacune avec son ombre.
    for k in range(2 if haut > 100 else 1 if haut > 70 else 0):
        h = t.uniform(0.60, 0.74) - 0.24 * k
        dep = np.array([au_bord(g, base + haut * h), base + haut * h])
        arr = np.array([dep[0] + large * t.uniform(0.08, 0.20), base + haut * max(0.03, h - t.uniform(0.40, 0.52))])
        cote = [dep] + [dep + (arr - dep) * u + np.array([(1 if j % 2 else -1) * haut * 0.026, 0]) for j, u in enumerate(np.linspace(0.2, 1, 5))]
        d.plein([*cote, cote[-1] + np.array([large * 0.15, 0]), cote[2] + np.array([large * 0.13, -haut * 0.03])], d.lavis, 120, 3.0, forme)
        d.trait(cote, 3.7, 1.6, 225, tremble=0.4)
        for j in range(1, 5):
            a = np.array(cote[j])
            d.trait([a, a + np.array([large * 0.06, -haut * 0.055]), a + np.array([large * t.uniform(0.09, 0.16), -haut * t.uniform(0.10, 0.17)])], 2.5, 1.0, 180, effile=(0.8, 0.1))
    # Les hachures descendent de l'arête vers la droite, le long de la pente.
    q = lisse(arete)
    for k in range(traits):
        u = (k + 0.5 + t.uniform(-0.2, 0.2)) / (traits + 0.4)
        a = q[int(u * (len(q) - 1))]
        lng = (au_bord(dr, a[1]) - a[0]) * t.uniform(0.55, 0.92)
        if lng < 5:
            continue
        lng = min(lng, large * 0.62)
        chute = min(a[1] - base, lng * haut / large * t.uniform(0.62, 0.80))
        b = np.array([a[0] + lng, a[1] - chute])
        d.trait([a, (a + b) / 2 + np.array([-lng * 0.05, -chute * 0.08]), b], 3.2, 1.1, 205, effile=(0.85, 0.1))
    d.trait(arete, 4.2, 2.2, 240, courbe=False, tremble=0.4)
    d.trait(g, 3.6, 4.6, 255, courbe=False, tremble=0.35, effile=(0.15, 1))
    d.trait(dr[::-1], 5.4, 4.4, 255, courbe=False, tremble=0.35, effile=(1, 0.12))
    if neige:
        # La neige tient sous la cime, jusqu'à une ligne brisée.
        y = base + haut * t.uniform(0.60, 0.70)
        xg, xd = au_bord(g, y), au_bord(dr, y)
        bords = [np.array([xg + (xd - xg) * u, y + (haut * 0.075 if j % 2 else -haut * 0.05) * t.uniform(0.6, 1.25)]) for j, u in enumerate(np.linspace(0, 1, 9))]
        blanc = ImageChops.multiply(d.forme([*bords, *[p for p in dr if p[1] > y], *[p for p in g if p[1] > y][::-1]]), forme)
        d.clair.paste(ImageChops.lighter(d.clair, blanc))
        d.trait(bords, 1.7, 1.7, 120, courbe=False, tremble=0.3)


def alpe(graine):
    d = Dessin(graine)
    t = d.t
    cote = t.choice((-1, 1))
    derriere = t.choice((1, 2, 2))
    if derriere == 2:
        cime(d, -cote * t.uniform(54, 62), t.uniform(46, 54), t.uniform(88, 112), 0.10, traits=6, neige=True, base=7)
    cime(d, cote * t.uniform(46, 58), t.uniform(54, 62), t.uniform(108, 136), 0.10, biais=t.uniform(-0.1, 0.1), traits=8, neige=True, base=5)
    cime(d, -cote * t.uniform(2, 14), t.uniform(74, 86), t.uniform(150, 184), 0.105, biais=t.uniform(-0.14, 0.14), traits=13, neige=True)
    return d


def mont(graine):
    d = Dessin(graine)
    t = d.t
    n = t.choice((2, 2, 3))
    ordre = t.sample(range(n), n)
    for rang, k in enumerate(ordre):
        devant = rang == n - 1
        cime(d, (k - (n - 1) / 2) * t.uniform(56, 66), t.uniform(54, 66), t.uniform(92, 118) * (1.0 if devant else 0.84), 0.075, creux=1.08, biais=t.uniform(-0.14, 0.14), traits=9 if devant else 6, base=0.0 if devant else 6.0)
    return d


def bosse(d, x, large, haut, base=0.0, traits=6):
    """Une colline ronde, hachurée à droite."""
    t = d.t
    dessus = [(x + large * u, base + haut * max(0.0, 1 - abs(u) ** 2.1) * (1 + 0.05 * math.sin(3 * u + large))) for u in np.linspace(-1, 1, 25)]
    forme = d.poser([*dessus, (x + large, base - 10), (x - large, base - 10)], fondu=12)
    d.plein([p for p in dessus if p[0] > x + 0.12 * large] + [(x + 0.40 * large, base)], d.lavis, 200, 5.0, forme)
    d.plein([p for p in dessus if p[0] < x + 0.05 * large] + [(x - 0.2 * large, base + 0.25 * haut)], d.clair, 170, 6.0, forme)
    for k in range(traits):
        u = 0.10 + 0.78 * (k + t.uniform(0.2, 0.7)) / traits
        a = np.array([x + large * u, base + haut * (1 - u ** 2.1) * 0.97])
        lng = haut * t.uniform(0.34, 0.52)
        d.trait([a, a + np.array([lng * 0.30, -lng * 0.55]), a + np.array([lng * 0.45, -min(lng, a[1] - base)])], 3.0, 1.2, 205, effile=(0.8, 0.1))
    d.trait(dessus, 3.8, 4.8, 250, tremble=0.6, effile=(0.12, 0.12))


def colline(graine):
    d = Dessin(graine)
    t = d.t
    n = t.choice((2, 2, 3))
    places = sorted((t.uniform(-0.2, 1.0), k) for k in range(n))
    for rang, (_, k) in enumerate(places):
        bosse(d, (k - (n - 1) / 2) * t.uniform(56, 68) + t.uniform(-6, 6), t.uniform(48, 62), t.uniform(38, 56), base=(n - 1 - rang) * 9.0)
    return d


# ---------- Les bois ----------

def boule(d, x, y, r, trait=3.2, ombre=210):
    """Une couronne ronde, bosselée comme un nuage."""
    t = d.t
    n = t.randint(7, 9)
    tour, phase = [], t.uniform(0, 6.28)
    for k in range(n * 6):
        a = phase + 2 * math.pi * k / (n * 6)
        b = abs(math.sin(n * a / 2 + phase))
        rr = r * (0.86 + 0.20 * b)
        tour.append((x + rr * math.cos(a) * 1.04, y + rr * math.sin(a) * 0.94))
    forme = d.poser(tour)
    d.plein([(x + r * 1.3 * math.cos(a), y + r * 1.3 * math.sin(a)) for a in np.linspace(-2.5, 0.9, 20)], d.lavis, ombre, r * 0.20, forme)
    d.plein([(x - r * 0.28 + r * 0.55 * math.cos(a), y + r * 0.30 + r * 0.45 * math.sin(a)) for a in np.linspace(0, 6.28, 20)], d.clair, 190, r * 0.18, forme)
    for k in range(3):
        a = -0.9 + 0.55 * k + t.uniform(-0.12, 0.12)
        rr = r * t.uniform(0.44, 0.62)
        d.trait([(x + rr * math.cos(a + e), y + rr * math.sin(a + e)) for e in np.linspace(-0.38, 0.38, 6)], trait * 0.72, trait * 0.45, 185)
    d.trait([*tour, tour[0]], trait, trait, 250, tremble=0.4, effile=(1, 1))


def tronc(d, x, y0, y1, large=4.6):
    d.trait([(x, y0), (x + 0.6, (y0 + y1) / 2), (x, y1)], large, large * 0.8, 240, effile=(0.8, 1))


def houppier(d, x, y, large, haut, bosses=8, creux=0.13, trait=3.0, ombre=220, clair=185, touffes=4):
    """Une couronne de feuillage, plus large ou plus haute : son bord moutonne, son pied est à l'ombre, son épaule gauche au jour."""
    t = d.t
    tour, phase = [], t.uniform(0, 6.28)
    ecarts = [t.uniform(0.88, 1.10) for _ in range(bosses)]
    for k in range(bosses * 7):
        u = k / 7
        a = phase + 2 * math.pi * u / bosses
        i = int(u) % bosses
        f = u - int(u)
        e = ecarts[i] * (1 - f) + ecarts[(i + 1) % bosses] * f
        rr = e * (1 - creux + creux * 1.7 * math.sin(math.pi * f) ** 0.7)
        tour.append((x + large * rr * math.cos(a), y + haut * rr * math.sin(a) * (1.0 if math.sin(a) > 0 else 0.84)))
    forme = d.poser(tour)
    d.plein([(x + 1.25 * large * math.cos(a), y + 1.25 * haut * math.sin(a)) for a in np.linspace(-2.75, 0.75, 22)] + [(x + 0.18 * large, y - 0.05 * haut)], d.lavis, ombre, large * 0.17, forme)
    d.plein([(x - 0.34 * large + 0.46 * large * math.cos(a), y + 0.42 * haut + 0.36 * haut * math.sin(a)) for a in np.linspace(0, 6.28, 18)], d.clair, clair, large * 0.16, forme)
    # Le feuillage : de petits arcs, plus serrés du côté de l'ombre.
    for k in range(touffes):
        a, q = t.uniform(-1.5, 0.9), t.uniform(0.18, 0.70)
        c, l = np.array([x + q * large * math.cos(a), y + q * haut * math.sin(a)]), large * t.uniform(0.15, 0.24)
        d.trait([c + (-l, -0.15 * l), c + (-0.45 * l, 0.55 * l), c + (0.15 * l, 0.05 * l), c + (0.6 * l, 0.50 * l), c + (l, -0.25 * l)], trait * 0.62, trait * 0.40, 190)
    d.trait([*tour, tour[0]], trait, trait, 250, tremble=0.35, effile=(1, 1))


# Le port de chaque essence, en parts de sa taille : la demi-largeur et la demi-hauteur de sa couronne, son tronc nu ; puis les bosses de son feuillage.
PORTS = {"chene": (1.18, 0.86, 0.62, 10), "hetre": (0.94, 1.00, 0.66, 8), "orme": (1.04, 0.92, 0.95, 9), "charme": (0.74, 1.12, 0.50, 8), "peuplier": (0.42, 1.75, 0.42, 9), "buisson": (0.62, 0.46, 0.0, 6),
         "bouleau": (0.86, 1.08, 0.62, 8), "pommier": (1.08, 0.84, 0.62, 7)}
# Ses branches maîtresses en hiver : combien, entre quels angles (90 vers le haut), et de combien chacune ploie vers le ciel, ou vers la terre.
RAMURES = {"chene": (7, 12, 168, 0.20), "hetre": (7, 34, 146, 0.12), "orme": (7, 40, 140, -0.16), "charme": (7, 40, 140, 0.08), "peuplier": (6, 70, 110, 0.05), "buisson": (5, 30, 150, 0.05), "bouleau": (7, 40, 140, -0.12), "pommier": (6, 14, 166, 0.24)}


def ramure(d, x, y, taille, essence):
    """L'arbre de `feuillu` sans ses feuilles, à la même place : ses branches maîtresses, leurs rameaux, et la brume de brindilles qui fait sa couronne."""
    t = d.t
    large, haut, nu, _ = PORTS[essence]
    large, haut, nu = taille * large * t.uniform(0.95, 1.06), taille * haut * t.uniform(0.95, 1.06), taille * nu
    combien, de, a, ploie = RAMURES[essence]
    milieu = np.array([x, y + nu + haut * 0.82])

    def bord(angle, part=1.0):
        s = math.sin(angle)
        return milieu + np.array([large * part * math.cos(angle), haut * part * s * (1.0 if s > 0 else 0.80)])

    tour = [bord(u, t.uniform(0.93, 1.05)) for u in np.linspace(0, 2 * math.pi, 26)[:-1]]
    d.poser(tour, part=0.70)
    d.plein([bord(u, 0.60) + (-0.22 * large, 0.28 * haut) for u in np.linspace(0, 6.28, 18)], d.clair, 170, large * 0.22)
    gros, fin = 2.4 + taille * 0.09, min(1.0, 0.45 + taille / 45)     # un petit arbre a des rameaux plus fins, et moins nombreux
    fourche = np.array([x + t.uniform(-0.05, 0.05) * taille, y + nu + 0.30 * haut])
    if nu > 0:
        d.trait([(x, y), (x + t.uniform(-0.8, 0.8), y + 0.5 * nu), fourche], gros, gros * 0.62, 238, effile=(1, 1))
        for s in (-1, 1):
            d.trait([(x + s * gros * 0.85, y - 1), (x + s * gros * 0.3, y + 0.10 * taille)], gros * 0.5, gros * 0.4, 230, effile=(0.5, 1))
    # Du plus bas au plus haut de chaque côté : les branches basses partent plus bas sur le tronc.
    for k in range(combien):
        angle = math.radians(de + (a - de) * (k + 0.5) / combien + t.uniform(-6, 6))
        leve = max(0.0, math.sin(angle))
        source = np.array([x, y + nu * (0.62 + 0.38 * leve) + 0.30 * haut * leve]) if nu > 0 else np.array([x + 0.30 * large * math.cos(angle), y])
        but = bord(angle, t.uniform(0.84, 0.99))
        sens = but - source
        cote = np.array([-sens[1], sens[0]]) * (1 if math.cos(angle) > 0 else -1)
        q = lisse([source, source + 0.30 * sens - 0.55 * ploie * cote + t.uniform(-0.04, 0.04) * cote, source + 0.66 * sens - 0.45 * ploie * cote + t.uniform(-0.05, 0.05) * cote, but])
        d.trait(q[::6], gros * 0.50, 1.1, 225, effile=(1, 0.6))
        for i, u in enumerate((0.40, 0.58, 0.74, 0.88) if taille > 19 else (0.55, 0.80)):
            p = q[int(u * (len(q) - 1))]
            le_long = q[min(len(q) - 1, int(u * (len(q) - 1)) + 4)] - p
            vers = math.atan2(le_long[1], le_long[0]) + (1 if (i + k) % 2 else -1) * math.radians(t.uniform(28, 52))
            long = taille * t.uniform(0.34, 0.52) * (1.18 - 0.72 * u)
            for _ in range(5):
                bout = p + long * np.array([math.cos(vers), math.sin(vers)])
                e = (bout - milieu) / np.array([large, haut])
                if e @ e <= 1.08:
                    break
                long *= 0.72
            coude = p + 0.55 * (bout - p) + np.array([0, 0.10 * long])
            d.trait([p, coude, bout], 1.9 * fin, 0.9, 200, effile=(1, 0.5))
            if u < 0.7 and taille > 19:
                d.trait([coude, coude + 0.42 * long * np.array([math.cos(vers + 0.7), math.sin(vers + 0.7)])], 1.4, 0.8, 170, effile=(1, 0.4))
    # Les brindilles : un liseré de petits traits qui sort de la couronne.
    for u in np.linspace(math.radians(-14), math.radians(194), 5 + int(taille / 3)):
        u += t.uniform(-0.08, 0.08)
        p, bout = bord(u, t.uniform(0.80, 0.90)), bord(u + t.uniform(-0.07, 0.07), t.uniform(1.0, 1.10))
        d.trait([p, bout], 1.3, 0.7, 150, effile=(0.7, 0.3))


def feuillu(d, x, y, taille, essence, fut=True):
    """Un arbre à feuilles, le pied en (x, y) : chêne large, hêtre rond, orme en éventail, charme haut, peuplier en fuseau, buisson."""
    t = d.t
    d.arbres.append((ramure, x, y, taille, essence))
    large, haut, nu, bosses = PORTS[essence]
    large, haut, nu = taille * large * t.uniform(0.93, 1.08), taille * haut * t.uniform(0.93, 1.08), taille * nu
    if fut and nu > 0:
        tronc(d, x, y, y + nu + 0.35 * haut, 3.4 + taille * 0.09)
        if essence in ("chene", "orme"):
            for s in (-1, 1):
                d.trait([(x, y + nu * 0.62), (x + s * large * 0.42, y + nu + 0.32 * haut)], 3.0, 2.0, 235, effile=(1, 0.8))
    houppier(d, x, y + nu + haut * 0.82, large, haut, bosses, touffes=5 if essence == "chene" else 3)


def pied_d_un_bois(d, x0, x1, y):
    """L'ombre au sol, quelques herbes : ce qui assoit un bois sur la terre."""
    t = d.t
    for _ in range(3):
        a = t.uniform(x0, x1 - 16)
        d.trait([(a, y + t.uniform(-4, 1)), (a + t.uniform(12, 22), y + t.uniform(-5, 0))], 2.0, 1.2, 175, effile=(0.1, 0.1))


def futaie(graine):
    """Un grand bois : trois rangs de couronnes serrées ; les troncs ne se voient qu'au premier."""
    d = Dessin(graine)
    t = d.t
    essences = t.choice((("chene", "hetre", "chene"), ("hetre", "hetre", "charme"), ("chene", "charme", "hetre"), ("orme", "chene", "hetre")))
    n = t.choice((3, 4, 4))
    for rang, (y, combien, taille) in enumerate(((36, n - 1, 23), (18, n, 25), (0, n - 1 if n > 3 else n, 26))):
        places = [(k - (combien - 1) / 2) * 38 + t.uniform(-7, 7) for k in range(combien)]
        t.shuffle(places)
        for x in places:
            feuillu(d, x, y + t.uniform(-5, 5), taille * t.uniform(0.84, 1.14), t.choice(essences), fut=rang == 2)
    if graine % 3 == 0:
        pointe(d, t.choice((-44, 46)), 20, 15, 66, 5, 2.8)
    pied_d_un_bois(d, -58, 58, -3)
    return d


def bosquet(graine):
    """Quelques arbres dans la campagne : un chêne seul, une paire, un rideau de peupliers, une haie."""
    d = Dessin(graine)
    t = d.t
    sorte = graine % 5
    if sorte == 0:
        feuillu(d, t.uniform(-6, 6), 2, 33, "chene")
        feuillu(d, 40, 0, 17, "buisson")
    elif sorte == 1:
        for x, y, r, e in ((-26, 10, 25, "hetre"), (22, 2, 28, "orme")):
            feuillu(d, x + t.uniform(-4, 4), y, r, e)
    elif sorte == 2:
        for k in range(5):
            feuillu(d, (k - 2) * 22 + t.uniform(-3, 3), 14 - 3.4 * k, 23 * t.uniform(0.86, 1.10), "peuplier")
    elif sorte == 3:
        for k in range(6):
            feuillu(d, (k - 2.5) * 21 + t.uniform(-3, 3), 9 - 2.2 * k, t.uniform(17, 24), "buisson")
        feuillu(d, t.uniform(-22, 18), 6, 25, t.choice(("chene", "charme")))
    else:
        for x, y, r, e in ((-30, 12, 22, "charme"), (4, 16, 25, "hetre"), (32, 3, 23, "chene")):
            feuillu(d, x + t.uniform(-4, 4), y, r, e)
    pied_d_un_bois(d, -46, 46, -3)
    return d


def pointe(d, x, y, large, haut, etages=5, trait=3.2):
    """Un sapin : ses étages en dents de scie, plus sombres à droite."""
    t = d.t
    d.arbres.append((sapin_d_hiver, x, y, large, haut, etages, trait))
    tronc(d, x, y - 6, y + 8, 4.0)
    g, dr = [], []
    for k in range(etages):
        u, v = k / etages, (k + 1) / etages
        la, lb = large * (1 - u) * t.uniform(0.94, 1.06), large * (1 - v) * 0.62 + 1.5
        g += [(x - la, y + haut * u), (x - lb, y + haut * (v - 0.02))]
        dr += [(x + la, y + haut * u - 1), (x + lb, y + haut * (v - 0.02))]
    haute = (x, y + haut * 1.04)
    forme = d.poser([*g, haute, *dr[::-1]])
    d.plein([(x + 1, y - 2), haute, *dr[::-1]], d.lavis, 235, 2.0, forme)
    d.plein([(x - large * 0.7, y + 4), (x - 2, y + haut * 0.9), (x - 3, y + 4)], d.clair, 150, 3.0, forme)
    for k in range(etages - 1):
        u = (k + 0.35) / etages
        a = large * (1 - u) * 0.66
        d.trait([(x + 1, y + haut * (u + 0.10)), (x + a * 0.6, y + haut * (u + 0.02)), (x + a, y + haut * (u - 0.02))], trait * 0.7, 1.0, 200)
    d.trait([*g, haute], trait * 0.9, trait * 0.8, 245, courbe=False, tremble=0.3, effile=(1, 1))
    d.trait([*dr, haute], trait * 1.15, trait * 0.9, 255, courbe=False, tremble=0.3, effile=(1, 1))
    d.trait([g[0], (x, y - 3), dr[0]], trait * 0.8, trait * 0.8, 235, tremble=0.3, effile=(1, 1))


def sapin_d_hiver(d, x, y, large, haut, etages, trait):
    """Un sapin parmi des arbres nus : tout son feuillage est au lavis d'ombre, qui garde là le vert ; la neige tient à ses branches de gauche."""
    pointe(d, x, y, large, haut, etages, trait)
    forme = d.forme([(x - large, y - 2), (x, y + haut), (x + large, y - 2)])
    fond = Image.new("L", d.lavis.size, 0)
    ImageDraw.Draw(fond).polygon([d._la(p) for p in ((x - large, y - 2), (x, y + haut), (x + large, y - 2))], fill=205)
    d.lavis.paste(ImageChops.lighter(d.lavis, ImageChops.multiply(fond, ImageChops.multiply(forme, d.cache))))


def en_hiver(faire):
    """Le même bois sans ses feuilles : chaque arbre de `faire`, à sa place et à sa taille."""
    def dessiner(graine):
        ete = faire(graine)
        d = Dessin(graine + 7)
        for quoi, *reste in ete.arbres:
            quoi(d, *reste)
        pied_d_un_bois(d, -54, 54, -3)
        return d
    return dessiner


def sapins(graine):
    d = Dessin(graine)
    t = d.t
    n = t.choice((3, 4, 4, 5))
    ys = sorted((t.uniform(0, 32) for _ in range(n)), reverse=True)
    for k, y in zip(t.sample(range(n), n), ys):
        pointe(d, (k - (n - 1) / 2) * 31 + t.uniform(-6, 6), y + 6, t.uniform(18, 23), t.uniform(74, 98))
    return d


def meles(graine):
    d = Dessin(graine)
    t = d.t
    n = t.choice((4, 4, 5))
    ys = sorted((t.uniform(0, 32) for _ in range(n)), reverse=True)
    for i, (k, y) in enumerate(zip(t.sample(range(n), n), ys)):
        x = (k - (n - 1) / 2) * 30 + t.uniform(-5, 5)
        if (i + graine) % 2:
            pointe(d, x, y + 6, t.uniform(17, 21), t.uniform(70, 88))
        else:
            r = t.uniform(20, 26)
            tronc(d, x, y, y + r)
            boule(d, x, y + r * 1.7, r)
            d.arbres.append((ramure, x, y, r, "bouleau"))
    return d


def midi(graine):
    """Le Midi : pins parasols, cyprès et oliviers."""
    d = Dessin(graine)
    t = d.t
    sortes = [["parasol", "cypres", "olivier"], ["olivier", "parasol", "olivier"], ["cypres", "olivier", "parasol"], ["olivier", "cypres", "cypres"], ["parasol", "olivier"], ["olivier", "olivier", "cypres"]][graine % 6]
    ys = sorted((t.uniform(0, 26) for _ in sortes), reverse=True)
    for k, (sorte, y) in enumerate(zip(sortes, ys)):
        x = (k - (len(sortes) - 1) / 2) * 48 + t.uniform(-6, 6)
        if sorte == "cypres":
            h, l = t.uniform(84, 104), t.uniform(13, 16)
            tour = [(x + l * math.sin(math.pi * u ** 0.75) * s, y + 6 + h * u) for s, us in ((-1, np.linspace(0, 1, 14)), (1, np.linspace(1, 0, 14))) for u in us]
            forme = d.poser(tour)
            d.plein([(x + 1, y + 4), (x + 1, y + 6 + h), (x + 30, y + h), (x + 30, y)], d.lavis, 235, 1.6, forme)
            d.trait([*tour, tour[0]], 3.2, 3.2, 250, tremble=0.4, effile=(1, 1))
            for e in (0.3, 0.5, 0.7):
                d.trait([(x + 1, y + h * e + 9), (x + l * 0.6, y + h * e - 3)], 2.2, 1.0, 190)
        elif sorte == "parasol":
            h, l = t.uniform(46, 58), t.uniform(36, 43)
            tronc(d, x, y, y + h, 6.0)
            for s in (-1, 1):
                d.trait([(x, y + h * 0.66), (x + s * l * 0.5, y + h)], 3.0, 2.2, 235)
            tour = [(x + l * math.cos(a) * (1 + 0.05 * math.sin(7 * a)), y + h + 5 + (27 if math.sin(a) > 0 else 9) * math.sin(a) * (1 + 0.10 * math.sin(9 * a))) for a in np.linspace(0, 2 * math.pi, 44)]
            forme = d.poser(tour)
            d.plein([(x - l, y + h - 8), (x + l * 1.1, y + h - 8), (x + l * 1.1, y + h + 26), (x + l * 0.5, y + h + 14), (x - l * 0.2, y + h + 4)], d.lavis, 225, 3.0, forme)
            d.plein([(x - l * 0.8, y + h + 10), (x - l * 0.3, y + h + 28), (x + l * 0.2, y + h + 26), (x - l * 0.2, y + h + 12)], d.clair, 180, 4.0, forme)
            d.trait([*tour, tour[0]], 3.3, 3.3, 250, tremble=0.4, effile=(1, 1))
            d.trait([(x - l * 0.6, y + h + 5), (x, y + h + 2), (x + l * 0.7, y + h + 5)], 2.2, 1.2, 190)
        else:
            r = t.uniform(18, 23)
            d.trait([(x - 3, y), (x + 3, y + r * 0.5), (x - 1, y + r)], 5.0, 3.8, 240)
            boule(d, x, y + r * 1.55, r, 3.0, 170)
    return d


def palmes(graine):
    d = Dessin(graine)
    t = d.t
    n = t.choice((2, 3, 3))
    for k in range(n):
        x, y, h = (k - (n - 1) / 2) * 46 + t.uniform(-6, 6), t.uniform(0, 16) * (n - 1 - k) / max(1, n - 1), t.uniform(66, 96)
        courbe = t.uniform(-9, 9)
        haut = np.array([x + courbe, y + h])
        d.trait([(x, y), (x + courbe * 0.25, y + h * 0.5), haut], 5.4, 3.8, 245, effile=(1, 1))
        for e in np.linspace(0.12, 0.9, 7):
            q = np.array([x + courbe * e * e, y + h * e])
            d.trait([q + (-3.2, 0.6), q + (3.2, -0.6)], 1.8, 1.4, 200)
        for a in np.linspace(-0.35, math.pi + 0.35, 9):
            l = t.uniform(27, 35)
            b, m = haut + np.array([l * math.cos(a), l * 0.62 * math.sin(a) - 13]), haut + np.array([l * 0.55 * math.cos(a), l * 0.62 * math.sin(a) + 5])
            d.trait([haut, m, b], 4.6, 1.8, 250, effile=(0.7, 0.2))
            q = lisse([haut, m, b])
            for u in (0.4, 0.6, 0.8):
                p = q[int(u * (len(q) - 1))]
                d.trait([p, p + np.array([3.5 * math.cos(a), -8.5])], 2.3, 1.0, 215)
        d.plein([haut + np.array([26 * math.cos(a), 15 * math.sin(a) - 4]) for a in np.linspace(0, 6.28, 20)], d.lavis, 90, 5.0)
    d.cache.paste(ImageChops.lighter(d.cache, d.encre))
    return d


# ---------- Le reste de la terre ----------

def dunes(graine):
    d = Dessin(graine)
    t = d.t
    for k, y in enumerate((44, 22, 0)):
        x, l, h = t.uniform(-26, 26), t.uniform(62, 80), t.uniform(20, 28)
        crete = [(x - l + 2 * l * u, y + h * (math.sin(math.pi * u ** 1.35) ** 1.15)) for u in np.linspace(0, 1, 22)]
        forme = d.poser([*crete, (x + l, y - 6), (x - l, y - 6)], fondu=0)
        top = max(crete, key=lambda p: p[1])
        pied = [top, (top[0] - 5, y + h * 0.55), (top[0] + 9, y + h * 0.26), (top[0] + 4, y)]
        d.plein([*pied, (x + l, y), *[p for p in crete[::-1] if p[0] > top[0]]], d.lavis, 190, 2.4, forme)
        d.plein([(top[0], y + h * 0.9), (x - l * 0.6, y + 2), (top[0], y + 2)], d.clair, 170, 5.0, forme)
        for e in range(4):
            a = np.array(crete[13 + 2 * e])
            d.trait([a + (0, -2), a + (6, -h * 0.30), a + (9, -h * 0.52)], 2.0, 0.9, 170)
        d.trait(crete, 3.0, 3.8, 240, effile=(0.1, 0.1))
        d.trait(pied, 2.8, 1.2, 215)
    return d


def marais(graine):
    d = Dessin(graine)
    t = d.t
    for k in range(5):
        x, y = (k - 2) * 40 + t.uniform(-10, 10), (k * 2 % 5) * 13 + t.uniform(-3, 3)
        for e in range(5):
            a = (e - 2) * 0.22 + t.uniform(-0.05, 0.05)
            l = t.uniform(26, 40) * (1 - 0.10 * abs(e - 2))
            b = np.array([x + 3 * (e - 2) + l * math.sin(a), y + l * math.cos(a)])
            d.trait([(x + 2.2 * (e - 2), y), (x + 3 * (e - 2) + 0.4 * l * math.sin(a), y + 0.55 * l), b], 3.0, 1.6, 240)
            if e % 2:
                d.trait([b, b + np.array([1, 7])], 4.6, 4.2, 240, effile=(0.8, 0.8))
        d.trait([(x - 20, y - 3), (x, y - 5), (x + 21, y - 3)], 2.4, 1.6, 200, effile=(0.1, 0.1))
        d.trait([(x - 9, y - 10), (x + 6, y - 11), (x + 17, y - 10)], 2.0, 1.2, 170, effile=(0.1, 0.1))
    d.cache.paste(ImageChops.lighter(d.cache, d.encre))
    return d


def lopin(d, pan, x0, x1, y0, y1, enLong, sillons, clair=0, ombre=0):
    """Un champ couché dans la plaine : ses bords et ses sillons plient comme la terre (`pan`) ; `enLong`, ses sillons vont d'ouest en est."""
    t = d.t
    coins = [(x0 + t.uniform(-3, 3), y0), (x1 + t.uniform(-3, 3), y0 + t.uniform(-2, 3)), (x1 + t.uniform(-4, 3), y1), (x0 + t.uniform(-3, 4), y1 + t.uniform(-3, 2))]
    bord = [pan(x, y) for x, y in droit([*coins, coins[0]], 5)]
    forme = d.poser(bord)
    if ombre:
        d.plein(bord, d.lavis, ombre, 1.0, forme)
    if clair:
        d.plein(bord, d.clair, clair, 1.0, forme)
    a, b, c, e = (np.array(q, float) for q in (coins if enLong else [coins[1], coins[2], coins[3], coins[0]]))
    for k in range(1, sillons):
        u = k / sillons + t.uniform(-0.02, 0.02)
        g, h = a + (e - a) * u, b + (c - b) * u
        de, jusque = t.uniform(0.03, 0.10), t.uniform(0.90, 0.97)
        d.trait([pan(*(g + (h - g) * v)) for v in np.linspace(de, jusque, 5)], 1.8, 1.3, 165, tremble=0.4, effile=(0.4, 0.4))
    d.trait(bord, 2.4, 2.4, 215, courbe=False, tremble=0.5, effile=(1, 1))


def champs(graine):
    """Un finage : cinq ou six labours de tailles et de sens divers, les uns hauts de blé, les autres en jachère, quelques arbres sur leurs bords."""
    d = Dessin(graine)
    t = d.t
    s, creux, phase = t.choice((-1, 1)), t.uniform(3.5, 6.5), t.uniform(0, 6.28)
    pan = lambda x, y: (s * (x + 0.42 * y), 0.60 * y + creux * math.sin(x / 31 + phase) + 2)
    lopins = []
    for bas, haut, bouts in ((38, 38 + t.uniform(24, 32), 3), (0, 34, 3)):
        x = -74 + t.uniform(-4, 14)
        for _ in range(bouts):
            large = t.uniform(36, 58)
            lopins.append((x, min(x + large, 78), bas + t.uniform(-2, 2), haut + t.uniform(-2, 2)))
            x += large + 4.5
            if x > 48:
                break
    del lopins[t.choice((0, len(lopins) - 1, len(lopins) - 1)) if len(lopins) > 4 else 0]
    for k, (x0, x1, y0, y1) in enumerate(lopins):
        genre = (k + graine) % 3
        lopin(d, pan, x0, x1, y0, y1, t.random() < 0.5, t.choice((5, 6, 7)), clair=(0, 0, 150)[genre], ombre=(0, 235, 0)[genre])
    for _ in range(t.choice((1, 2, 3))):
        x0, x1, y0, _ = t.choice(lopins)
        feuillu(d, *pan(x1 + 2, y0 + t.uniform(-3, 22)), t.uniform(9, 13), t.choice(("buisson", "hetre", "charme")))
    return d


def vignes(graine):
    """Une vigne : ses rangs d'échalas montent un coteau."""
    d = Dessin(graine)
    t = d.t
    dessus = [(x, 40 * math.exp(-((x - 8) / 52) ** 2)) for x in np.linspace(-72, 72, 26)]
    d.poser([*dessus, (72, -8), (-72, -8)], fondu=10)
    d.trait(dessus, 2.8, 3.2, 215, effile=(0.1, 0.1))
    for rang in range(5):
        u = rang / 5
        for k in range(11 - rang):
            x = (k - (10 - rang) / 2) * 12.4 + t.uniform(-1.5, 1.5) + 5 * u
            y = -4 + u * 40 * math.exp(-((x - 8) / 52) ** 2) * 1.05
            d.trait([(x, y), (x + 0.4, y + 9)], 1.8, 1.4, 230, effile=(1, 1))
            q = [(x + 4.4 * math.cos(a), y + 9 + 3.6 * math.sin(a)) for a in np.linspace(0, 6.28, 10)]
            d.plein(q, d.lavis, 235, 0.8)
            d.trait([*q[:6]], 1.5, 1.1, 215)
    return d


def verger(graine):
    """Des arbres plantés en rangs : des pommiers, ou des oliviers."""
    d = Dessin(graine)
    t = d.t
    for rang, y in enumerate((38, 19, 0)):
        for k in range(4):
            x = (k - 1.5) * 34 + (rang - 1) * 9 + t.uniform(-2.5, 2.5)
            tronc(d, x, y, y + 12, 3.2)
            houppier(d, x, y + 19, t.uniform(11, 13.5), t.uniform(9.5, 11.5), 6, trait=2.5, touffes=1)
            d.arbres.append((ramure, x, y, 12.5, "pommier"))
    return d


def troupeau(graine):
    """Un pré : ses touffes d'herbe et quelques moutons, ou deux vaches."""
    d = Dessin(graine)
    t = d.t
    vaches = graine % 3 == 0
    places = [(-44, 24), (-8, 34), (34, 22), (-26, 4), (16, 2), (52, 0)][: 3 if vaches else 6]
    for x, y in places:
        x, y, s, k = x + t.uniform(-5, 5), y + t.uniform(-3, 3), t.choice((-1, 1)), 1.45 if vaches else 1.0
        for e in (-6, -3, 4, 7):
            d.trait([(x + s * e * k, y), (x + s * e * k, y + 7 * k)], 2.2, 2.0, 240, effile=(1, 1))
        corps = [(x + 11 * k * math.cos(a), y + (12 * k if not vaches else 10.5 * k) + (6.6 if not vaches else 5.0) * k * math.sin(a) * (1 + (0.12 * math.sin(6 * a) if not vaches else 0))) for a in np.linspace(0, 6.28, 26)]
        forme = d.poser(corps)
        d.plein([(x, y + 3), (x + 14 * k, y + 3), (x + 14 * k, y + 13 * k)], d.lavis, 170, 2.0, forme)
        d.plein(corps, d.clair, 210, 1.0, forme)
        d.trait([*corps, corps[0]], 2.3, 2.3, 245, tremble=0.2, effile=(1, 1))
        tete = np.array([x + s * 13.5 * k, y + (13 if not vaches else 12) * k])
        d.poser([tete + np.array([4.6 * k * math.cos(a), 3.6 * k * math.sin(a)]) for a in np.linspace(0, 6.28, 12)])
        d.trait([tete + (-s * 3 * k, 1), tete + (s * 3.6 * k, -2 * k)], 6.2 * k, 4.6 * k, 245, effile=(1, 0.9))
        if vaches:
            d.trait([tete + (0, 3), tete + (s * 2, 9)], 1.8, 1.0, 235)
    for _ in range(5):
        x, y = t.uniform(-66, 66), t.uniform(-4, 40)
        for e in (-0.5, 0, 0.5):
            d.trait([(x, y), (x + 7 * e, y + 8 - 3 * abs(e))], 1.8, 0.9, 185)
    return d


def lande(graine):
    """Des touffes de genêts et de bruyère entre des pierres."""
    d = Dessin(graine)
    t = d.t
    for k in range(7):
        x, y = (k - 3) * 21 + t.uniform(-6, 6), ((k * 3) % 7) * 6.4 + t.uniform(-3, 3)
        if (k + graine) % 4 == 0:
            r = t.uniform(8, 12)
            forme = d.poser([(x - r, y), (x - 0.7 * r, y + 0.7 * r), (x + 0.1 * r, y + r), (x + 0.8 * r, y + 0.6 * r), (x + r, y)])
            d.plein([(x + 0.1 * r, y), (x + 0.2 * r, y + r), (x + r, y + r), (x + r, y)], d.lavis, 200, 1.2, forme)
            d.trait([(x - r, y), (x - 0.7 * r, y + 0.7 * r), (x + 0.1 * r, y + r), (x + 0.8 * r, y + 0.6 * r), (x + r, y)], 2.6, 2.6, 240, courbe=False, tremble=0.4, effile=(1, 1))
            continue
        for e in np.linspace(-1, 1, 7):
            l = t.uniform(13, 19) * (1 - 0.25 * abs(e))
            b = np.array([x + 11 * e, y + l])
            d.trait([(x + 2 * e, y), (x + 6 * e, y + 0.62 * l), b], 2.2, 1.0, 215)
            d.plein([b + np.array([3.2 * math.cos(a), 3.2 * math.sin(a)]) for a in np.linspace(0, 6.28, 9)], d.lavis, 200, 0.8)
    d.cache.paste(ImageChops.lighter(d.cache, d.encre))
    return d


# ---------- Les villages ----------

def maison(d, x, y, large, haut, toit, pan=0.42, plate=False, porte=False):
    """Une maison de trois quarts : son pignon à gauche, son long pan à droite ; le lavis porte son toit, le clair ses murs."""
    t = d.t
    p, m = large * pan, 0.16 * large
    a, b, c = (x - large / 2, y), (x - large / 2 + p, y - 0.10 * large), (x + large / 2, y + m * 0.4)
    ha, hb, hc = ((q[0], q[1] + haut) for q in (a, b, c))
    fa = (x - large / 2 + p / 2, y + haut + (0 if plate else toit))
    fc = (fa[0] + (c[0] - b[0]), fa[1] + (c[1] - b[1]))
    if plate:
        forme = d.poser([a, b, c, hc, (hc[0] - p, hc[1] + 0.12 * large), (ha[0], ha[1] + 0.0)])
        d.plein([a, b, hb, ha], d.clair, 225, 0.3, forme)
        d.plein([b, c, hc, hb], d.clair, 130, 0.3, forme)
        d.plein([ha, hb, hc, (hc[0] - p, hc[1] + 0.12 * large)], d.clair, 245, 0.3, forme)
        for q in ([a, b, c, hc, hb, ha, a], [hb, b], [ha, (hc[0] - p, hc[1] + 0.12 * large), hc]):
            d.trait(q, 2.5, 2.5, 245, courbe=False, tremble=0.3, effile=(1, 1))
    else:
        forme = d.poser([a, b, c, hc, fc, fa, ha])
        d.plein([a, b, hb, fa, ha], d.clair, 235, 0.3, forme)
        d.plein([b, c, hc, hb], d.clair, 120, 0.3, forme)
        d.plein([hb, (hc[0] + 2, hc[1] - 1), fc, fa], d.lavis, 255, 0.3, forme)
        d.trait([a, b, c, hc], 2.5, 2.5, 245, courbe=False, tremble=0.3, effile=(1, 1))
        d.trait([ha, a], 2.5, 2.5, 245, courbe=False, tremble=0.3, effile=(1, 1))
        d.trait([b, hb], 2.0, 2.0, 230, courbe=False, tremble=0.3, effile=(1, 1))
        d.trait([(ha[0] - 2, ha[1] - 2), fa, fc, (hc[0] + 2, hc[1] - 2), (hb[0], hb[1] - 1), fa], 2.8, 2.8, 250, courbe=False, tremble=0.3, effile=(1, 1))
        for u in (0.33, 0.66):
            g, h = np.array(fa) + (np.array(fc) - np.array(fa)) * u, np.array(hb) + (np.array(hc) - np.array(hb)) * u
            d.trait([g + (h - g) * 0.2, g + (h - g) * 0.85], 1.4, 1.0, 150)
    if porte:
        d.trait([(x - large / 2 + p * 0.5, y - 0.03 * large), (x - large / 2 + p * 0.5, y + 0.55 * haut)], 0.17 * large, 0.15 * large, 235, effile=(1, 1))
    else:
        d.trait([(b[0] + 0.45 * (c[0] - b[0]), y + 0.45 * haut), (b[0] + 0.45 * (c[0] - b[0]), y + 0.72 * haut)], 3.2, 3.2, 225, effile=(1, 1))


def feuillage(d, tour):
    """Un arbre parmi des toits : plein à l'ombre et au jour à la fois, ce que rien d'autre n'est ici ; la carte le peint à la saison."""
    d.poser(tour)
    for feuille in (d.lavis, d.clair):
        d.plein(tour, feuille, 255)
    d.trait([*tour, tour[0]], 2.5, 2.5, 245, tremble=0.3, effile=(1, 1))


def clocher(d, x, y, facon):
    """Ce qui se dresse au milieu d'un village : une flèche, un campanile, une église de bois, un minaret ou un bulbe."""
    t = d.t
    l, h = {"tempere": (13, 46), "midi": (12, 50), "nord": (14, 40), "aride": (9, 58), "coupoles": (14, 38)}[facon]
    corps = [(x - l / 2, y), (x + l / 2, y), (x + l / 2, y + h), (x - l / 2, y + h)]
    forme = d.poser(corps)
    d.plein(corps, d.clair, 235, 0.3, forme)
    d.trait([*corps, corps[0]], 2.5, 2.5, 245, courbe=False, tremble=0.3, effile=(1, 1))
    d.trait([(x, y + h * 0.70), (x, y + h * 0.84)], 3.0, 3.0, 235, effile=(1, 1))
    if facon in ("tempere", "nord"):
        haute = 36 if facon == "tempere" else 26
        toit = [(x - l / 2 - 3, y + h), (x + l / 2 + 3, y + h), (x, y + h + haute)]
    elif facon == "midi":
        haute, toit = 9, [(x - l / 2 - 3, y + h), (x + l / 2 + 3, y + h), (x, y + h + 9)]
    elif facon == "aride":
        haute, toit = 12, [(x + (l / 2 + 1) * math.cos(a), y + h + 9 * math.sin(a)) for a in np.linspace(0, math.pi, 12)]
        d.trait([(x - l / 2 - 3, y + 0.76 * h), (x + l / 2 + 3, y + 0.76 * h)], 2.6, 2.6, 240, effile=(1, 1))
    else:
        haute, toit = 24, [(x + 10 * math.sin(math.pi * u) ** 0.8 * s * (1.0 - 0.35 * u), y + h + 24 * u) for s, us in ((-1, np.linspace(0.06, 1, 12)), (1, np.linspace(1, 0.06, 12))) for u in us]
    forme = d.poser(toit)
    d.plein(toit, d.lavis, 255, 0.3, forme)
    d.trait([*toit, toit[0]], 2.6, 2.6, 250, courbe=False, tremble=0.3, effile=(1, 1))
    d.trait([(x, y + h + haute), (x, y + h + haute + 9)], 1.8, 1.4, 240, effile=(1, 1))
    if facon != "aride":
        d.trait([(x - 3, y + h + haute + 5), (x + 3, y + h + haute + 5)], 1.6, 1.6, 240, effile=(1, 1))


VILLAGES = ("tempere", "midi", "nord", "aride", "coupoles")


def village(facon, rang):
    """Un village : deux ou trois maisons, puis cinq ou six autour de leur clocher."""
    d = Dessin(7000 + 100 * VILLAGES.index(facon) + rang)
    t = d.t
    plate, toit = facon == "aride", {"tempere": 15, "midi": 8, "nord": 17, "aride": 0, "coupoles": 11}[facon]
    petits = [[(-20, 14), (17, 9), (-2, -2)], [(-22, 6), (14, 14), (24, -2)]]
    grands = [[(-38, 16), (32, 17), (-46, 1), (-16, -4), (20, -5), (46, 2)], [(-32, 20), (40, 14), (-44, 4), (-12, -5), (16, -3), (48, -4), (-66, 8)]]
    grand = rang >= 2
    places = sorted((grands if grand else petits)[rang % 2], key=lambda q: -q[1])
    if grand:
        nef = (6, 14)
        clocher(d, nef[0] - 16, nef[1] + 4, facon)
        if facon == "aride":
            dome = [(nef[0] + 6 + 13 * math.cos(a), nef[1] + 21 + 12 * math.sin(a)) for a in np.linspace(0, math.pi, 14)]
            forme = d.poser(dome)
            d.plein(dome, d.lavis, 255, 0.3, forme)
            d.trait([*dome], 2.6, 2.6, 250, effile=(1, 1))
        maison(d, nef[0] + 6, nef[1], 38, 20, toit * 1.25, 0.34, plate)
    for k, (x, y) in enumerate(places):
        maison(d, x + t.uniform(-3, 3), y + t.uniform(-2, 2), t.uniform(25, 31), t.uniform(12, 15), toit * t.uniform(0.92, 1.1), t.uniform(0.38, 0.46), plate, porte=k % 2 == 0)
    if facon in ("tempere", "nord"):
        for x, y, r in ((-63 if grand else -43, 14, 13), (68 if grand else 43, 9, 9)):
            tronc(d, x, y - 13, y, 3.4)
            feuillage(d, [(x + r * (1 + 0.10 * math.sin(6 * a)) * math.cos(a), y + r * (1 + 0.10 * math.sin(6 * a)) * math.sin(a)) for a in np.linspace(0, 6.28, 30)])
    elif facon == "midi":
        x, y, h = 62 if grand else 42, 2, 44
        feuillage(d, [(x + 7 * math.sin(math.pi * u ** 0.75) * s, y + h * u) for s, us in ((-1, np.linspace(0, 1, 12)), (1, np.linspace(1, 0, 12))) for u in us])
    return d


def moulin(graine):
    """Un moulin à vent sur sa motte."""
    d = Dessin(graine)
    t = d.t
    motte = [(x, 13 * math.exp(-(x / 30) ** 2)) for x in np.linspace(-56, 56, 20)]
    d.poser([*motte, (56, -8), (-56, -8)], fondu=10)
    d.trait(motte, 2.6, 2.8, 215, effile=(0.1, 0.1))
    corps = [(-13, 11), (13, 11), (10, 47), (-10, 47)]
    forme = d.poser(corps)
    d.plein(corps, d.clair, 235, 0.3, forme)
    d.trait([*corps, corps[0]], 2.6, 2.6, 245, courbe=False, tremble=0.3, effile=(1, 1))
    toit = [(-13, 47), (13, 47), (0, 65)]
    forme = d.poser(toit)
    d.plein(toit, d.lavis, 255, 0.3, forme)
    d.trait([*toit, toit[0]], 2.7, 2.7, 250, courbe=False, tremble=0.3, effile=(1, 1))
    c, a0 = np.array([0.0, 50.0]), t.uniform(0.25, 1.1)
    for k in range(4):
        a = a0 + k * math.pi / 2
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        aile = [c + 9 * u, c + 43 * u, c + 43 * u + 9 * v, c + 9 * u + 9 * v]
        forme = d.poser(aile)
        d.plein(aile, d.clair, 200, 0.3, forme)
        d.trait([*aile, aile[0]], 1.8, 1.8, 225, courbe=False, tremble=0.3, effile=(1, 1))
        d.trait([c, c + 44 * u], 3.0, 2.2, 250, effile=(1, 1))
        for e in (18, 27, 35):
            d.trait([c + e * u, c + e * u + 9 * v], 1.3, 1.3, 190, effile=(1, 1))
    d.trait([(0, 12), (0, 23)], 5.0, 5.0, 235, effile=(1, 1))
    return d


def un_village(graine):
    return village(VILLAGES[(graine - 5) // 17 % 5], (graine - 5) // 17 // 5)


# Chaque sorte de dessin et combien la planche en porte ; celle des villages va d'abord d'une façon de bâtir à l'autre, puis d'une taille à l'autre.
ENCRES = [(alpe, "alpe", 10), (mont, "mont", 10), (colline, "colline", 8), (futaie, "futaie", 12), (bosquet, "bosquet", 10), (sapins, "sapins", 10), (meles, "meles", 8), (midi, "midi", 6), (palmes, "palmes", 3), (dunes, "dunes", 3), (marais, "marais", 3),
          (champs, "champs", 8), (vignes, "vignes", 3), (verger, "verger", 3), (troupeau, "troupeau", 5), (lande, "lande", 4), (moulin, "moulin", 2), (un_village, "village", 20)]
# Les bois qui perdent leurs feuilles ont chacun leur jumeau d'hiver, du même rang et de la même graine.
HIVER = " en hiver"
ENCRES += [(en_hiver(faire), nom + HIVER, combien) for faire, nom, combien in ENCRES if nom in ("futaie", "bosquet", "meles", "verger")]


def _dessiner(sorte_et_graine):
    sorte, graine = sorte_et_graine
    return ENCRES[sorte][0](graine).rendre()


def planche_des_encres():
    colonnes, rangees = 16, 11
    feuille, fiche, travail = Image.new("RGBA", (colonnes * CASE, rangees * CASE)), [], []
    noms = [nom for _, nom, _ in ENCRES]
    for sorte, (_, nom, combien) in enumerate(ENCRES):
        fiche.append({"nom": nom, "premiere": len(travail), "nombre": combien})
        travail += [(sorte, (0 if nom == "village" else 1000 * (noms.index(nom.removesuffix(HIVER)) + 1)) + 17 * k + 5) for k in range(combien)]
    assert len(travail) <= colonnes * rangees, len(travail)
    with ProcessPoolExecutor(8) as mains:
        for rang, dessin in enumerate(mains.map(_dessiner, travail, chunksize=4)):
            feuille.paste(dessin, (rang % colonnes * CASE, rang // colonnes * CASE))
    return feuille, {"colonnes": colonnes, "rangees": rangees, "case": CASE, "pied": PIED, "dessins": fiche}


def apercu_des_encres(feuille, sortie, combien=3):
    """Les encres sur un papier teinté, à la taille de la planche puis à celle de l'écran."""
    a = np.asarray(feuille, float) / 255
    papier = np.array([226, 212, 182]) / 255 * np.array([0.90, 0.95, 0.80])
    encre, ombre, clair, cache = (a[..., k:k + 1] for k in range(4))
    fond = papier * (1 - ombre * (1 - np.array([0.64, 0.58, 0.54])))
    fond = fond + (np.array([0.98, 0.95, 0.88]) - fond) * clair * 0.42
    c = papier + (fond - papier) * cache
    c = c * (1 - encre) + np.array([54, 38, 26]) / 255 * encre
    grande = Image.fromarray((255 * np.clip(c, 0, 1)).astype(np.uint8))
    petite = grande.resize((grande.width * 60 // CASE, grande.height * 60 // CASE), Image.LANCZOS)
    vue = Image.new("RGB", (grande.width // 2 + petite.width + 30, max(grande.height // 2, petite.height * 2 + 20)), (226, 212, 182))
    vue.paste(grande.resize((grande.width // 2, grande.height // 2), Image.LANCZOS), (0, 0))
    vue.paste(petite, (grande.width // 2 + 20, 0))
    vue.save(sortie)


# ---------- Les miniatures ----------

ENCRE = (52, 37, 27)


class Miniature:
    """Une case en couleurs : chaque forme posée passe devant ce qui est déjà là, avec son ombre à droite et son trait de plume."""

    def __init__(self, graine, largeur=CASE, hauteur=CASE, pied=PIED, trait=4.0):
        self.t, self.largeur, self.hauteur, self.pied, self.large = random.Random(graine), largeur, hauteur, pied, trait
        self.image, self.cache = Image.new("RGB", (largeur * FIN, hauteur * FIN), ENCRE), Image.new("L", (largeur * FIN, hauteur * FIN), 0)

    _la = Dessin._la
    forme = lambda self, points: Dessin.forme.__get__(type("F", (), {"encre": self.cache, "_la": self._la})())(points)

    def teindre(self, couleur, masque, force=1.0):
        if force < 1:
            masque = masque.point(lambda v: int(v * force))
        self.image.paste(couleur, (0, 0), masque)

    def plume(self, points, large=None, couleur=ENCRE, courbe=False, tremble=0.35, effile=(1, 1)):
        large = self.large if large is None else large
        q = lisse(points) if courbe else droit(points)
        n = len(q)
        q = q + np.stack([onde(self.t, n, 16, tremble), onde(self.t, n, 16, tremble)], 1)
        u = np.linspace(0, 1, n)
        w = large * np.minimum(1, effile[0] + (1 - effile[0]) * u / 0.15) * np.minimum(1, effile[1] + (1 - effile[1]) * (1 - u) / 0.15) * (1 + onde(self.t, n, 9, 0.08))
        i, c = ImageDraw.Draw(self.image), ImageDraw.Draw(self.cache)
        for (x, y), r in zip((self._la(p) for p in q), np.maximum(0.3, w * FIN / 2)):
            i.ellipse((x - r, y - r, x + r, y + r), fill=couleur)
            c.ellipse((x - r, y - r, x + r, y + r), fill=255)

    def poser(self, points, couleur, ombre=0.0, de=0.55, cerne=True, large=None):
        """Une forme pleine ; `ombre` assombrit sa part droite, à partir de `de` de sa largeur."""
        m = self.forme(points)
        self.teindre(couleur, m)
        self.cache.paste(ImageChops.lighter(self.cache, m))
        if ombre:
            x0, x1 = min(p[0] for p in points), max(p[0] for p in points)
            y0, y1 = min(p[1] for p in points), max(p[1] for p in points)
            x = x0 + (x1 - x0) * de
            bande = self.forme([(x, y0 - 2), (x, y1 + 2), (x1 + 2, y1 + 2), (x1 + 2, y0 - 2)]).filter(ImageFilter.GaussianBlur(1.2 * FIN))
            self.teindre(sombre(couleur), ImageChops.multiply(m, bande), ombre)
        if cerne:
            self.plume([*points, points[0]], large)
        return m

    def mur(self, x0, x1, y0, y1, couleur, creneaux=True, ombre=0.45, assises=True):
        """Une courtine : ses merlons, et quelques pierres au trait."""
        t, haut = self.t, []
        if creneaux:
            n = max(2, round((x1 - x0) / 13))
            pas = (x1 - x0) / (2 * n - 1)
            for k in range(2 * n - 1):
                y = y1 if k % 2 == 0 else y1 - 7
                haut += [(x0 + k * pas, y), (x0 + (k + 1) * pas, y)]
        else:
            haut = [(x0, y1), (x1, y1)]
        self.poser([(x0, y0), *haut, (x1, y0)], couleur, ombre, 0.62)
        if assises:
            for _ in range(int((x1 - x0) * (y1 - y0) / 330)):
                x, y = t.uniform(x0 + 5, x1 - 10), t.uniform(y0 + 5, y1 - 13)
                self.plume([(x, y), (x + t.uniform(4, 8), y)], self.large * 0.42, melange(ENCRE, couleur, 0.35))

    def baie(self, x, y, l, h, cintre=True, couleur=(58, 42, 34)):
        tour = [(x - l / 2, y), (x - l / 2, y + h * 0.6), *([(x + l / 2 * math.cos(a), y + h * 0.6 + h * 0.4 * math.sin(a)) for a in np.linspace(math.pi, 0, 8)] if cintre else [(x - l / 2, y + h), (x + l / 2, y + h)]), (x + l / 2, y + h * 0.6), (x + l / 2, y)]
        m = self.forme(tour)
        self.teindre(couleur, m)

    def tour(self, x, l, y0, h, pierre, toit, couleur=None, haut=None, baies=1):
        """Une tour ronde ou carrée et ce qui la coiffe : fleche, pavillon, plat, dome, bulbe, creneaux."""
        g, d, y1 = x - l / 2, x + l / 2, y0 + h
        self.poser([(g, y0), (g, y1), (d, y1), (d, y0)], pierre, 0.62, 0.56)
        for k in range(baies):
            self.baie(x - l * 0.06, y0 + h * (0.62 - 0.30 * k), max(3.6, l * 0.17), max(8.0, l * 0.42))
        haut = haut or l * 1.5
        if toit in ("creneaux", "plat"):
            e = l * 0.14
            n = 3 if l < 34 else 4
            pas = (l + 2 * e) / (2 * n - 1)
            c = [(g - e, y1 - 2), (g - e, y1 + 6)]
            for k in range(2 * n - 1):
                y = y1 + (13 if k % 2 == 0 else 6)
                c += [(g - e + k * pas, y), (g - e + (k + 1) * pas, y)]
            c += [(d + e, y1 + 6), (d + e, y1 - 2)]
            self.poser(c, pierre, 0.6, 0.58)
        elif toit == "fleche":
            e = l * 0.13
            self.poser([(g - e, y1 - 1), (x, y1 + haut), (d + e, y1 - 1)], couleur, 0.62, 0.52)
            self.plume([(x, y1 + haut), (x, y1 + haut + 8)], self.large * 0.8)
        elif toit == "pavillon":
            e, r = l * 0.15, l * 0.20
            self.poser([(g - e, y1 - 1), (x - r, y1 + haut), (x + r, y1 + haut), (d + e, y1 - 1)], couleur, 0.6, 0.56)
        elif toit == "dome":
            r = l * 0.60
            tour = [(x + r * math.cos(a), y1 + haut * math.sin(a) ** 0.9) for a in np.linspace(math.pi, 0, 18)]
            self.poser([*tour], couleur, 0.62, 0.56)
            self.plume([(x, y1 + haut), (x, y1 + haut + 11)], self.large * 0.8)
        elif toit == "bulbe":
            r = l * 0.62
            tour = [(x + s * r * b, y1 + haut * u) for s, k in ((-1, 1), (1, -1)) for u, b in [(0, 0.55), (0.10, 0.80), (0.24, 1.0), (0.40, 0.94), (0.56, 0.64), (0.74, 0.28), (0.88, 0.10), (1, 0.0)][::k]]
            self.poser(tour, couleur, 0.62, 0.56)
            self.plume([(x, y1 + haut), (x, y1 + haut + 12)], self.large * 0.8)
            self.plume([(x - 5, y1 + haut + 8), (x + 5, y1 + haut + 8)], self.large * 0.7)

    def maison(self, x, y, l, h, mur, toit, pente=0.9, face=True):
        """Une maison vue de trois quarts : son pignon à gauche, son long pan à droite."""
        p = l * 0.40
        f = y + h + p * pente
        self.poser([(x + p, y), (x + p, y + h), (x + l, y + h), (x + l, y)], mur, 0.5, 0.0)
        self.poser([(x + p, y + h - 1), (x + p / 2, f), (x + l - p * 0.42, f), (x + l + 2, y + h - 1)], toit, 0.35, 0.7)
        self.poser([(x, y), (x, y + h), (x + p / 2, f), (x + p, y + h), (x + p, y)], mur)
        self.plume([(x - 2, y + h - 2), (x + p / 2, f + 1), (x + p + 1, y + h - 2)], self.large * 1.05)
        if face:
            self.baie(x + p / 2, y + 1, 5.0, h * 0.52, False)

    def eglise(self, x, y, l, h, mur, toit, fleche, haut, clocher="fleche"):
        self.maison(x + l * 0.16, y, l * 0.84, h, mur, toit, 1.25, False)
        for k in range(3):
            self.baie(x + l * (0.60 + 0.13 * k), y + h * 0.22, 5.2, h * 0.52)
        self.tour(x + l * 0.16, l * 0.27, y, h * 1.75, mur, clocher, fleche, haut)

    def croix(self, x, y, c=6):
        self.plume([(x, y), (x, y + 2.2 * c)], self.large * 0.8)
        self.plume([(x - c * 0.7, y + 1.4 * c), (x + c * 0.7, y + 1.4 * c)], self.large * 0.8)

    def porte(self, x, y, l, h, pierre, couleur=None):
        """Un châtelet : deux tours et un passage voûté."""
        for s in (-1, 1):
            self.tour(x + s * l * 0.40, l * 0.34, y, h, pierre, "fleche" if couleur else "creneaux", couleur, l * 0.42, 1)
        self.poser([(x - l * 0.24, y), (x - l * 0.24, y + h * 0.80), (x + l * 0.24, y + h * 0.80), (x + l * 0.24, y)], pierre, 0.3, 0.5)
        self.baie(x, y, l * 0.30, h * 0.56, True, (46, 33, 28))

    def rendre(self):
        taille = (self.largeur, self.hauteur)
        # Le vide garde la teinte de l'encre : une miniature réduite n'a pas de halo.
        image, cache = np.asarray(self.image, float), np.asarray(self.cache, float) / 255
        pre = [Image.fromarray((image[..., k] * cache).astype(np.uint8)).resize(taille, Image.LANCZOS) for k in range(3)]
        a = np.asarray(self.cache.resize(taille, Image.LANCZOS), float) / 255
        rvb = np.stack([np.where(a > 0.02, np.asarray(p, float) / np.maximum(a, 0.02), ENCRE[k]) for k, p in enumerate(pre)], -1)
        return Image.fromarray(np.concatenate([np.clip(rvb, 0, 255), 255 * a[..., None]], -1).astype(np.uint8), "RGBA")


def melange(a, b, part):
    return tuple(int(x + (y - x) * part) for x, y in zip(a, b))


def sombre(c):
    """La même couleur à l'ombre : plus sombre, et tirée vers le violet de l'encre."""
    return melange(tuple(int(v * 0.56) for v in c), (74, 56, 66), 0.18)


PIERRE, BRIQUE, ARDOISE = (226, 214, 190), (168, 82, 60), (98, 110, 126)
FACONS = {
    "tempere": dict(pierre=PIERRE, mur=(236, 224, 200), toits=[(168, 82, 60), (156, 74, 56), (180, 96, 68)], fleche=ARDOISE, coiffe="fleche"),
    "midi": dict(pierre=(230, 205, 166), mur=(240, 222, 188), toits=[(204, 122, 74), (192, 108, 66), (212, 136, 84)], fleche=(196, 112, 70), coiffe="creneaux"),
    "nord": dict(pierre=(204, 192, 176), mur=(164, 82, 58), toits=[(96, 90, 80), (84, 84, 80), (110, 98, 82)], fleche=(98, 142, 124), coiffe="pavillon"),
    "aride": dict(pierre=(226, 196, 146), mur=(238, 214, 168), toits=[(238, 222, 190)], fleche=(94, 146, 132), coiffe="creneaux"),
    "coupoles": dict(pierre=(222, 196, 164), mur=(236, 218, 190), toits=[(188, 96, 66), (178, 86, 60)], fleche=(204, 164, 82), coiffe="plat"),
}


def sanctuaire(m, facon, f, x, y, k):
    """L'église, la mosquée ou la cathédrale qui domine une ville, à l'échelle `k`."""
    if facon == "aride":
        m.tour(x + 40 * k, 13 * k, y, 92 * k, f["mur"], "dome", f["fleche"], 11 * k, 2)
        m.poser([(x - 30 * k, y), (x - 30 * k, y + 34 * k), (x + 30 * k, y + 34 * k), (x + 30 * k, y)], f["mur"], 0.55, 0.6)
        m.tour(x, 34 * k, y + 33 * k, 8 * k, f["mur"], "dome", f["fleche"], 26 * k, 0)
        for e in (-18, 0, 18):
            m.baie(x + e * k, y, 9 * k, 20 * k)
    elif facon == "coupoles":
        m.poser([(x - 32 * k, y), (x - 32 * k, y + 38 * k), (x + 32 * k, y + 38 * k), (x + 32 * k, y)], f["mur"], 0.55, 0.6)
        for e in (-22, 22):
            m.tour(x + e * k, 15 * k, y + 37 * k, 10 * k, f["mur"], "bulbe", f["fleche"], 22 * k, 0)
        m.tour(x, 24 * k, y + 37 * k, 18 * k, f["mur"], "bulbe", f["fleche"], 34 * k, 1)
        for e in (-18, 0, 18):
            m.baie(x + e * k, y + 6 * k, 7 * k, 21 * k)
    elif facon == "midi":
        m.poser([(x - 26 * k, y), (x - 26 * k, y + 36 * k), (x + 34 * k, y + 36 * k), (x + 34 * k, y)], f["mur"], 0.5, 0.65)
        m.tour(x + 6 * k, 34 * k, y + 35 * k, 9 * k, f["mur"], "dome", f["fleche"], 26 * k, 0)
        m.croix(x + 6 * k, y + 70 * k, 5 * k)
        m.tour(x - 34 * k, 17 * k, y, 88 * k, f["mur"], "pavillon", f["fleche"], 10 * k, 2)
        m.baie(x + 4 * k, y, 11 * k, 22 * k)
    elif facon == "nord":
        m.maison(x - 20 * k, y, 62 * k, 30 * k, f["mur"], f["toits"][0], 1.7, False)
        m.tour(x - 24 * k, 22 * k, y, 62 * k, f["mur"], "fleche", f["fleche"], 46 * k, 1)
    else:
        m.eglise(x - 40 * k, y, 88 * k, 34 * k, f["mur"], f["fleche"], f["fleche"], 44 * k)


def logis(m, facon, f, x, y, l, h):
    """Une maison du pays."""
    t = m.t
    if facon == "aride":
        m.poser([(x, y), (x, y + h * 1.25), (x + l * 0.8, y + h * 1.25), (x + l * 0.8, y)], melange(f["mur"], f["pierre"], t.random()), 0.6, 0.6)
        m.baie(x + l * 0.3, y + h * 0.35, 4.6, h * 0.45, False)
    else:
        m.maison(x, y, l, h, f["mur"] if facon != "nord" else melange(f["mur"], (150, 118, 88), t.random()), t.choice(f["toits"]), {"midi": 0.62, "nord": 1.25}.get(facon, 1.0))


def cite(facon, taille, graine):
    """Une ville en miniature : 1, une église et ses maisons ; 2, une ville close ; 3, une grande cité ; 4, un château."""
    m, f = Miniature(graine, trait=3.7), FACONS[facon]
    t, cote = m.t, 1 if graine % 2 else -1
    if taille == 1:
        sanctuaire(m, facon, f, 12 * cote, 34, 0.98)
        for x, y in ((-86, 18), (44, 20), (-50, 4), (4, 0)) if cote > 0 else ((-90, 10), (42, 24), (-38, -2), (18, 6), (-78, 26)):
            logis(m, facon, f, x + t.uniform(-3, 3), y, t.uniform(44, 50), t.uniform(20, 24))
    elif taille == 2:
        sanctuaire(m, facon, f, 20 * cote, 62, 0.92)
        for x in (-78, -44, 24, 48) if cote > 0 else (-82, -66, 6, 40):
            logis(m, facon, f, x + t.uniform(-3, 3), 40 + t.uniform(-3, 8), 44, 22)
        for x in (-88, 88):
            m.tour(x, 28, 8, 62, f["pierre"], f["coiffe"], f["fleche"] if facon != "midi" else f["toits"][0], 34)
        m.mur(-76, 76, 4, 44, f["pierre"])
        m.porte(0, 0, 58, 52, f["pierre"], f["toits"][0] if facon in ("tempere", "nord") else None)
    elif taille == 3:
        for x, h in ((-70, 58), (66, 66)) if cote > 0 else ((-76, 72), (74, 50)):
            m.tour(x, 24, 58, h, f["pierre"], f["coiffe"], f["fleche"], 36, 2)
        sanctuaire(m, facon, f, 10 * cote, 78, 1.16)
        for x, y in ((-88, 62), (46, 64), (-62, 48), (-30, 52), (14, 50), (40, 46)):
            logis(m, facon, f, x + t.uniform(-3, 3), y, 44, 22)
        for x, h in ((-108, 60), (-58, 62), (58, 62), (108, 60)):
            m.tour(x, 26, 6, h, f["pierre"], f["coiffe"], f["fleche"] if abs(x) > 90 or facon != "tempere" else f["toits"][0], 34)
        m.mur(-97, -70, 4, 42, f["pierre"])
        m.mur(70, 97, 4, 42, f["pierre"])
        m.mur(-47, 47, 2, 42, f["pierre"])
        m.porte(0, -2, 60, 54, f["pierre"], f["toits"][0] if facon in ("tempere", "nord") else None)
    else:
        # Un donjon sur sa butte, entre deux tours.
        butte = [(-104, -2), (-84, 14), (-58, 24), (0, 30), (58, 24), (86, 13), (104, -2)]
        m.poser(butte, {"aride": (206, 178, 130), "midi": (186, 176, 120)}.get(facon, (150, 158, 104)), 0.4, 0.6, cerne=False)
        m.plume(butte, 3.6, courbe=True, effile=(0.1, 0.1))
        for k in range(6):
            x = -78 + k * 31
            m.plume([(x, 10 - abs(x) * 0.05), (x + 6, 1 - abs(x) * 0.02)], 2.4, melange(ENCRE, (150, 150, 110), 0.25), effile=(1, 0.2))
        m.tour(-8 * cote, 48, 24, 118, f["pierre"], f["coiffe"] if facon != "coupoles" else "creneaux", f["fleche"], 50, 2)
        m.tour(-52, 30, 20, 82 if cote > 0 else 66, f["pierre"], f["coiffe"], f["fleche"], 38, 2)
        m.tour(56, 32, 20, 66 if cote > 0 else 88, f["pierre"], f["coiffe"], f["toits"][0] if facon == "tempere" else f["fleche"], 38, 1)
        m.mur(-34, 44, 14, 56, f["pierre"])
        m.baie(5, 14, 19, 27, True, (46, 33, 28))
    return m


def planche_des_villes(variantes=2):
    colonnes, rangees = 4 * variantes, len(FACONS)
    feuille = Image.new("RGBA", (colonnes * CASE, rangees * CASE), (*ENCRE, 0))
    for j, facon in enumerate(FACONS):
        for taille in range(1, 5):
            for v in range(variantes):
                feuille.paste(cite(facon, taille, 400 + 100 * j + 10 * taille + v).rendre(), (((taille - 1) * variantes + v) * CASE, j * CASE))
    return feuille, {"colonnes": colonnes, "rangees": rangees, "case": CASE, "pied": PIED, "facons": list(FACONS), "variantes": variantes}


AZUR, GUEULES, OR, SINOPLE, VELIN = (74, 98, 130), (158, 70, 54), (190, 150, 78), (98, 124, 92), (236, 226, 202)


# ---------- Ce que les provinces ont bâti ----------

HERBE, BOIS, ROCHE = (150, 160, 104), (150, 108, 72), (158, 150, 138)


def rond(x, y, rx, ry=None, n=40):
    return [(x + rx * math.cos(a), y + (rx if ry is None else ry) * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def terrain(m, large, haut=16, couleur=HERBE, x=0):
    """Le bout de terre où pose un dessin."""
    tour = [(x - large, -4), (x - large * 0.86, haut * 0.55), (x - large * 0.45, haut), (x + large * 0.1, haut * 1.08), (x + large * 0.6, haut * 0.9), (x + large * 0.9, haut * 0.5), (x + large, -4), (x + large * 0.5, -11), (x - large * 0.4, -12)]
    m.poser(lisse([*tour, tour[0]], 4).tolist(), couleur, 0.35, 0.6, cerne=False)
    m.plume([(x - large, -4), (x - large * 0.4, -12), (x + large * 0.5, -11), (x + large, -4)], 3.0, courbe=True, effile=(0.1, 0.1))


def tonneau(m, x, y, l, h):
    """Un fût couché, vu de trois quarts : son fond rond à gauche, ses cercles de fer."""
    ventre = [(x, y + h * 0.04), (x + l * 0.5, y - h * 0.08), (x + l, y + h * 0.06), (x + l + h * 0.10, y + h * 0.5), (x + l, y + h * 0.94), (x + l * 0.5, y + h * 1.08), (x, y + h * 0.96)]
    m.poser(lisse([*ventre, ventre[0]], 3).tolist(), BOIS, 0.45, 0.45)
    for k in (0.24, 0.74):
        m.plume([(x + l * k + h * 0.08, y - h * 0.03), (x + l * k + h * 0.17, y + h * 0.5), (x + l * k + h * 0.08, y + h * 1.03)], 5.0, (74, 62, 58), courbe=True)
    m.poser(rond(x, y + h * 0.5, h * 0.25, h * 0.47), melange(BOIS, VELIN, 0.72))
    m.plume([(x, y + h * 0.08), (x, y + h * 0.92)], 2.4)
    m.poser(rond(x, y + h * 0.40, 4.6), (58, 42, 34), cerne=False)


def vignoble(m):
    terrain(m, 112, 26, (176, 158, 104))
    t = m.t
    for x, y in ((-86, 40), (-46, 46), (-4, 48), (-68, 12), (-28, 16)):
        h = 74 if y > 30 else 84
        m.plume([(x, y), (x + 1, y + h)], 5.0, (112, 82, 56))
        feuilles = []
        for a in np.linspace(0, 2 * math.pi, 11, endpoint=False):
            r = t.uniform(0.82, 1.15)
            feuilles.append((x + 23 * r * math.cos(a), y + h * 0.66 + 27 * r * math.sin(a)))
        m.poser(lisse([*feuilles, feuilles[0]], 4).tolist(), melange(SINOPLE, (130, 148, 76), t.random()), 0.45, 0.5)
        for dx, dy in ((-9, 0.52), (9, 0.60)):
            for e in ((-4, 6), (4, 6), (0, 0), (0, 12)):
                m.poser(rond(x + dx + e[0], y + h * dy + e[1] - 8, 4.6, n=12), (112, 58, 92), large=1.8)
    tonneau(m, 34, 6, 66, 62)


def alpage(m):
    cime_ = [(-112, 26), (-74, 88), (-54, 72), (-18, 138), (10, 98), (30, 112), (84, 30)]
    m.poser([*cime_, (0, 6)], (150, 156, 160), 0.45, 0.42)
    m.poser([(-18, 138), (-36, 106), (-24, 98), (-16, 108), (-6, 94), (4, 107)], VELIN, large=2.6)
    terrain(m, 114, 40)
    m.maison(-98, 22, 78, 24, (164, 118, 80), (126, 92, 72), 0.72)
    # La meule entamée.
    x, y, r, h = 48, 14, 54, 36
    croute, pate = (214, 172, 92), (240, 218, 154)
    m.poser([(x - r, y + 10), (x - r, y + 10 + h), *[(x + r * math.cos(a), y + 10 + h + 20 * math.sin(a)) for a in np.linspace(math.pi, 0, 20)], (x + r, y + 10), *[(x + r * math.cos(a), y + 10 - 20 * math.sin(a)) for a in np.linspace(0, math.pi, 20)]], croute, 0.4, 0.6)
    m.poser(rond(x, y + 10 + h, r, 20), melange(croute, pate, 0.5))
    m.poser([(x - 6, y + h + 12), (x - 34, y + h - 7), (x - 34, y - 7), (x - 6, y + 10)], pate, large=3.2)
    m.poser([(x - 6, y + h + 12), (x + 24, y + h - 8), (x + 24, y - 8), (x - 6, y + 10)], melange(pate, croute, 0.65), large=3.2)
    for dx, dy, q in ((-24, 12, 3.6), (-17, 26, 2.8), (6, 10, 3.0), (14, 22, 3.8)):
        m.poser(rond(x + dx, y + dy - 6, q, n=12), melange(croute, (120, 84, 40), 0.6), cerne=False)


def brebis(m, x, y, k, vers=1):
    laine = (238, 230, 212)
    for dx in (-26, -14, 12, 24):
        m.plume([(x + dx * k, y + 26 * k), (x + dx * k, y)], 5.4 * k ** 0.5, (74, 60, 56))
    corps = []
    for a in np.linspace(0, 2 * math.pi, 13, endpoint=False):
        corps.append((x + 42 * k * math.cos(a), y + 46 * k + 25 * k * math.sin(a)))
    m.poser([p for i, (cx, cy) in enumerate(corps) for p in rond(cx, cy, 11 * k, n=10)][:0] or lisse([*corps, corps[0]], 4).tolist(), laine, 0.35, 0.55, cerne=False)
    for cx, cy in corps:
        m.poser(rond(cx, cy, 11.5 * k, n=14), laine, large=2.6)
    m.poser(rond(x, y + 46 * k, 38 * k, 24 * k), laine, 0.22, 0.6, cerne=False)
    for dx, dy in ((-16, 6), (2, -4), (14, 9), (-4, 14)):
        m.plume([(x + (dx - 5) * k, y + (46 + dy) * k), (x + dx * k, y + (42 + dy) * k), (x + (dx + 5) * k, y + (46 + dy) * k)], 2.2, melange(ENCRE, laine, 0.35), courbe=True)
    tx, ty = x + vers * 52 * k, y + 60 * k
    m.poser(lisse([(tx - vers * 12 * k, ty + 13 * k), (tx + vers * 4 * k, ty + 13 * k), (tx + vers * 17 * k, ty - 8 * k), (tx + vers * 10 * k, ty - 15 * k), (tx - vers * 10 * k, ty - 8 * k), (tx - vers * 12 * k, ty + 13 * k)], 3).tolist(), (92, 74, 68), large=3.0)
    m.poser([(tx - vers * 8 * k, ty + 10 * k), (tx - vers * 24 * k, ty + 8 * k), (tx - vers * 12 * k, ty + 2 * k)], (92, 74, 68), large=2.4)


def bergerie(m):
    terrain(m, 114, 30)
    brebis(m, -38, 40, 0.92, -1)
    brebis(m, 28, 6, 1.18, 1)


def saline(m):
    terrain(m, 114, 20, (186, 178, 148))
    m.maison(-104, 28, 118, 34, (196, 160, 116), (120, 98, 82), 0.95)
    for k, x in enumerate((-32, -14)):
        m.plume([(x, 92), (x + 10, 116), (x - 4, 134), (x + 14, 158 + 8 * k)], 6.0, (178, 172, 168), courbe=True, effile=(0.6, 0.1))
    sel = (246, 242, 232)
    for x, y, l, h in ((54, 20, 44, 84), (10, 6, 40, 60), (80, 4, 32, 50)):
        m.poser(lisse([(x - l, y), (x - l * 0.45, y + h * 0.55), (x, y + h), (x + l * 0.45, y + h * 0.55), (x + l, y), (x, y - 7), (x - l, y)], 4).tolist(), sel, 0.30, 0.52)
        m.plume([(x + l * 0.10, y + h * 0.70), (x + l * 0.34, y + h * 0.30)], 2.4, melange(ENCRE, sel, 0.45))


def mine(m):
    mont_ = [(-114, 0), (-92, 58), (-60, 84), (-36, 134), (4, 160), (40, 126), (62, 92), (98, 52), (114, 0)]
    m.poser([*lisse(mont_, 5).tolist(), (0, -10)], ROCHE, 0.5, 0.58)
    for a, b in (((-66, 74), (-50, 40)), ((-30, 128), (-22, 104)), ((34, 116), (52, 78)), ((70, 74), (82, 40))):
        m.plume([a, b], 3.0, melange(ENCRE, ROCHE, 0.3), effile=(1, 0.2))
    m.poser([(-46, -2), (-46, 74), (18, 74), (18, -2)], (44, 34, 32))
    for x in (-50, 22):
        m.poser([(x - 7, -4), (x - 7, 80), (x + 7, 80), (x + 7, -4)], BOIS, 0.4, 0.5)
    m.poser([(-66, 74), (-66, 92), (38, 92), (38, 74)], BOIS, 0.3, 0.6)
    # Le chariot de minerai.
    for x, y, r, c in ((44, 50, 13, (190, 112, 74)), (66, 56, 15, (206, 176, 110)), (88, 50, 13, (170, 96, 66)), (56, 42, 12, (150, 140, 132)), (78, 42, 12, (190, 112, 74))):
        m.poser(rond(x, y, r, r * 0.85, 9), c, 0.4, 0.5, large=3.0)
    m.poser([(32, 44), (42, 12), (92, 12), (102, 44)], (122, 88, 62), 0.4, 0.55)
    for x in (50, 84):
        m.poser(rond(x, 6, 12), (92, 74, 62), large=3.6)
        m.poser(rond(x, 6, 3.4, n=12), ENCRE, cerne=False)


def draperie(m):
    terrain(m, 112, 18)
    for x in (-96, -2, 92):
        m.poser([(x - 5, 0), (x - 5, 142), (x + 5, 142), (x + 5, 0)], BOIS, 0.4, 0.5)
    m.plume([(-104, 134), (100, 134)], 6.4, (112, 82, 56))
    for x0, x1, c in ((-90, -52, GUEULES), (-50, -8, AZUR), (4, 44, OR), (46, 86, (120, 142, 98))):
        bas = 34
        drap = [(x0, 136), (x1, 136), (x1 + 2, 90), (x1 - 1, bas + 4), ((x0 + x1) / 2 + 5, bas - 5), ((x0 + x1) / 2 - 6, bas + 5), (x0 + 1, bas), (x0 - 2, 88)]
        m.poser(drap, c, 0.4, 0.55)
        for u in (0.36, 0.68):
            m.plume([(x0 + (x1 - x0) * u, 128), (x0 + (x1 - x0) * u + 2, bas + 14)], 2.4, sombre(c), effile=(0.4, 0.3))


def forteresse(m):
    rocher = [(-112, -2), (-96, 34), (-66, 46), (-30, 58), (34, 58), (70, 44), (98, 30), (112, -2)]
    m.poser([*rocher, (40, -12), (-40, -12)], ROCHE, 0.45, 0.55)
    for x in (-84, -52, -14, 26, 62):
        m.plume([(x, 36 - abs(x) * 0.12), (x + 7, 6)], 3.0, melange(ENCRE, ROCHE, 0.3), effile=(1, 0.2))
    m.tour(-4, 46, 52, 104, PIERRE, "creneaux", baies=2)
    m.tour(-66, 34, 38, 66, PIERRE, "fleche", GUEULES, 36, 1)
    m.tour(64, 34, 38, 66, PIERRE, "fleche", GUEULES, 36, 1)
    m.mur(-50, 48, 44, 84, PIERRE)
    m.baie(-2, 44, 20, 28, True, (46, 33, 28))


# Le nom de chaque bâtiment (`jeu/data/batiments.toml`) et son dessin, dans l'ordre des cases.
TERROIRS = {"vignoble": vignoble, "alpage": alpage, "bergerie": bergerie, "saline": saline, "mine": mine, "draperie": draperie, "forteresse": forteresse}


def planche_des_terroirs():
    feuille = Image.new("RGBA", (len(TERROIRS) * CASE, CASE), (*ENCRE, 0))
    for k, dessiner in enumerate(TERROIRS.values()):
        m = Miniature(700 + k, trait=4.4)
        dessiner(m)
        feuille.paste(m.rendre(), (k * CASE, 0))
    return feuille, {"case": CASE, "pied": PIED, "dessins": list(TERROIRS)}


# ---------- Les ornements de la mer ----------


def rose():
    """La rose des vents : trente-deux rhumbs, une étoile à huit branches, la fleur de lis au nord et la croix au levant."""
    m = Miniature(7, 1024, 1024, 512, 4.6)
    cercle = lambda r, n=120: [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n)]
    m.poser(cercle(330), VELIN, cerne=False)
    for r, l in ((330, 6.0), (312, 2.4), (262, 2.4), (250, 4.0)):
        m.plume(cercle(r), l, tremble=0.2)
    # La couronne : un compon sur deux, et un trait par quart de vent.
    for k in range(32):
        a, b = 2 * math.pi * k / 32, 2 * math.pi * (k + 1) / 32
        if k % 2 == 0:
            m.poser([(r * math.cos(u), r * math.sin(u)) for r, us in ((265, np.linspace(a, b, 6)), (309, np.linspace(b, a, 6))) for u in us], (OR, GUEULES, OR, AZUR)[k // 2 % 4], cerne=False)
        m.plume([(265 * math.cos(a), 265 * math.sin(a)), (309 * math.cos(a), 309 * math.sin(a))], 2.4)
    for r in (312, 262):
        m.plume(cercle(r), 2.6, tremble=0.2)

    def branche(angle, lng, large, au_pied, un, deux):
        u, v = np.array([math.cos(angle), math.sin(angle)]), np.array([-math.sin(angle), math.cos(angle)])
        bout, gauche, droite = u * lng, u * au_pied + v * large, u * au_pied - v * large
        m.poser([(0, 0), gauche, bout], un, large=3.0)
        m.poser([(0, 0), droite, bout], deux, large=3.0)

    for k in range(16):
        if k % 2:
            branche(math.pi * k / 8, 246, 15, 74, SINOPLE, VELIN)
    for k in range(4):
        branche(math.pi * k / 2 + math.pi / 4, 330, 34, 76, GUEULES, VELIN)
    for k in range(4):
        branche(math.pi * k / 2, 416, 44, 84, AZUR, (226, 200, 140))
    m.poser(cercle(40, 60), OR, large=4.0)
    m.poser(cercle(21, 40), GUEULES, large=3.4)
    # La fleur de lis du nord, puis la croix du levant.
    y = 420
    centre = [(0, y + 78), (13, y + 52), (15, y + 34), (9, y + 14), (-9, y + 14), (-15, y + 34), (-13, y + 52)]
    m.poser(lisse([*centre, centre[0]], 3).tolist(), AZUR, large=3.6)
    for c in (-1, 1):
        aile = [(c * 10, y + 14), (c * 20, y + 40), (c * 38, y + 50), (c * 49, y + 36), (c * 43, y + 24), (c * 35, y + 30), (c * 27, y + 26), (c * 18, y + 12)]
        m.poser(lisse([*aile, aile[0]], 3).tolist(), AZUR, large=3.6)
    m.poser([(-22, y + 5), (-22, y + 14), (22, y + 14), (22, y + 5)], OR, large=3.2)
    x = 444
    for a in range(4):
        u, v = np.array([math.cos(a * math.pi / 2), math.sin(a * math.pi / 2)]), np.array([-math.sin(a * math.pi / 2), math.cos(a * math.pi / 2)])
        m.poser([tuple(np.array([x, 0]) + p) for p in (v * 4, u * 27 + v * 13, u * 27 - v * 13, v * -4)], GUEULES, large=3.0)
    return m


def vagues(m, x0, x1, y, rangs=3):
    t = m.t
    for r in range(rangs):
        x = x0 + t.uniform(0, 30) + 22 * r
        while x < x1 - 22 * r:
            l = t.uniform(26, 46)
            m.plume([(x, y - 15 * r), (x + l * 0.25, y - 15 * r + 6), (x + l * 0.6, y - 15 * r - 1), (x + l, y - 15 * r + 5)], 3.8 - 0.6 * r, (64, 82, 88), courbe=True, effile=(0.1, 0.1))
            x += l + t.uniform(10, 34)


def nef(graine):
    """Une nef de la mer du Nord : ses deux châteaux, sa voile carrée, sa croix."""
    m = Miniature(graine, 512, 512, 92, 5.4)
    bois, clair = (142, 98, 66), (176, 130, 88)
    m.plume([(4, 60), (0, 330)], 9.0, (96, 66, 46))
    m.plume([(0, 322), (-128, 70)], 2.6)
    m.plume([(0, 322), (146, 92)], 2.6)
    m.plume([(0, 322), (-104, 74)], 2.2)
    coque = lisse([(-158, 96), (-150, 50), (-112, 6), (-40, -10), (50, -8), (118, 12), (158, 62), (170, 112)], 4).tolist()
    m.poser([*coque, (120, 72), (40, 52), (-60, 52), (-110, 70)], bois, 0.45, 0.55)
    for k in (0.24, 0.5, 0.74):
        m.plume([(-150 + 28 * k, 82 - 66 * k), (-60, 40 - 40 * k), (50, 38 - 38 * k), (152 - 20 * k, 86 - 66 * k)], 2.6, melange(ENCRE, bois, 0.2), courbe=True)
    for x0, x1, y0, y1 in ((-176, -104, 84, 118), (106, 178, 92, 122)):
        n = 4
        pas, haut = (x1 - x0) / (2 * n - 1), []
        for k in range(2 * n - 1):
            y = y1 + (12 if k % 2 == 0 else 0)
            haut += [(x0 + k * pas, y), (x0 + (k + 1) * pas, y)]
        m.poser([(x0 + 8, y0 - 6), (x0, y0 + 6), *haut, (x1, y0 + 6), (x1 - 8, y0 - 6)], clair, 0.4, 0.55, large=4.4)
    voile = lisse([(-104, 284), (-60, 292), (0, 294), (62, 292), (108, 284), (124, 214), (112, 138), (60, 122), (0, 118), (-62, 122), (-106, 138), (-92, 214), (-104, 284)], 4).tolist()
    m.poser(voile, VELIN, 0.30, 0.66)
    m.poser(lisse([(-14, 292), (16, 293), (24, 210), (18, 120), (-14, 119), (-6, 210), (-14, 292)], 4).tolist(), GUEULES, cerne=False)
    m.poser(lisse([(-96, 226), (0, 232), (121, 226), (123, 196), (0, 200), (-93, 196), (-96, 226)], 4).tolist(), GUEULES, cerne=False)
    m.plume(voile, 5.0)
    m.plume([(-116, 290), (116, 290)], 7.0, (96, 66, 46))
    m.poser([(-20, 318), (-24, 342), (24, 342), (20, 318)], clair, 0.4, 0.55, large=4.0)
    m.plume([(0, 342), (0, 380)], 4.0)
    m.poser(lisse([(0, 380), (-34, 384), (-66, 374), (-96, 378), (-64, 364), (-34, 366), (0, 362)], 3).tolist(), GUEULES, large=3.2)
    vagues(m, -196, 200, -12)
    return m


def galere(graine):
    """Une galère de la Méditerranée : sa voile latine et ses rames."""
    m = Miniature(graine, 512, 512, 92, 5.4)
    bois = (150, 92, 60)
    m.plume([(-20, 40), (-20, 250)], 8.0, (96, 66, 46))
    coque = lisse([(-206, 88), (-180, 46), (-120, 12), (0, 0), (110, 8), (170, 26), (236, 50)], 4).tolist()
    m.poser([*coque, (168, 54), (60, 40), (-90, 42), (-150, 60)], bois, 0.4, 0.6)
    m.poser(lisse([(-214, 90), (-198, 128), (-160, 134), (-132, 112), (-136, 62), (-170, 66), (-214, 90)], 3).tolist(), GUEULES, 0.4, 0.5, large=4.2)
    m.plume([(-172, 58), (-80, 28), (60, 24), (190, 44)], 3.6, OR, courbe=True)
    for k in range(13):
        x = -116 + 21 * k
        m.plume([(x, 26), (x - 26, -30)], 3.4)
        m.plume([(x - 21, -20), (x - 27, -32)], 6.4, (120, 84, 58))
    voile = lisse([(-150, 122), (-90, 180), (-20, 252), (52, 330), (74, 262), (92, 190), (120, 112), (40, 84), (-60, 92), (-150, 122)], 4).tolist()
    masque = m.poser(voile, VELIN, 0.28, 0.62)
    for k in range(5):
        x = -112 + 52 * k
        m.teindre(GUEULES, ImageChops.multiply(masque, m.forme([(x, 60), (x + 26, 60), (x + 50, 350), (x + 24, 350)])))
    m.plume(voile, 5.0)
    m.plume([(-164, 110), (-20, 258), (66, 346)], 7.4, (96, 66, 46))
    m.poser(lisse([(66, 346), (30, 362), (-8, 352), (-40, 362), (-6, 340), (30, 344), (64, 332)], 3).tolist(), AZUR, large=3.2)
    vagues(m, -210, 220, -36, 2)
    return m


def serpent(graine):
    """Le serpent de la mer : trois anneaux hors de l'eau, et une gueule."""
    m = Miniature(graine, 512, 512, 130, 5.4)
    vert, ventre = (112, 136, 112), (206, 198, 158)
    for x, r, l in ((112, 62, 34), (4, 76, 40)):
        dehors = [(x + (r + l / 2) * math.cos(a), (r + l / 2) * 1.05 * math.sin(a) - 4) for a in np.linspace(math.pi, 0, 26)]
        dedans = [(x + (r - l / 2) * math.cos(a), (r - l / 2) * 1.0 * math.sin(a) - 4) for a in np.linspace(0, math.pi, 26)]
        m.poser([*dehors, *dedans], vert, 0.5, 0.55)
        for a in np.linspace(0.45, 2.7, 9):
            m.plume([(x + (r - l * 0.1) * math.cos(a - 0.05), (r - l * 0.1) * math.sin(a - 0.05)), (x + (r + l * 0.24) * math.cos(a + 0.05), (r + l * 0.24) * math.sin(a + 0.05))], 2.4, melange(ENCRE, vert, 0.25))
            p = np.array([x + (r + l * 0.52) * math.cos(a), (r + l * 0.52) * 1.05 * math.sin(a) - 4])
            m.poser([tuple(p + (-7 * math.sin(a), 7 * math.cos(a))), tuple(p * 1 + (15 * math.cos(a), 15 * math.sin(a))), tuple(p - (-7 * math.sin(a), 7 * math.cos(a)))], GUEULES, large=2.6)
    cou = lisse([(-150, -4), (-160, 60), (-150, 120), (-164, 166), (-214, 172), (-240, 150), (-196, 146), (-186, 138), (-226, 122), (-190, 114), (-172, 122), (-188, 70), (-204, 0)], 4).tolist()
    m.poser([*cou, (-150, -4)], vert, 0.45, 0.62)
    m.poser([(-160, 168), (-140, 196), (-150, 156)], GUEULES, large=3.0)
    m.poser([(-176, 172), (-166, 204), (-160, 168)], GUEULES, large=3.0)
    m.poser([(-196 + 7 * math.cos(a), 160 + 6 * math.sin(a)) for a in np.linspace(0, 6.28, 14)], VELIN, large=2.6)
    m.plume([(-196, 160), (-194, 160)], 5.0)
    m.plume([(-228, 134), (-250, 130), (-262, 138)], 3.2, GUEULES, courbe=True)
    m.poser(lisse([(182, -4), (196, 46), (222, 70), (206, 82), (238, 92), (236, 62), (216, 40), (206, -4)], 4).tolist(), vert, 0.5, 0.5)
    vagues(m, -236, 236, -8)
    return m


def baleine(graine):
    """Le grand poisson des mappemondes, qui souffle deux jets."""
    m = Miniature(graine, 512, 512, 130, 5.4)
    bleu = (104, 124, 136)
    dos = lisse([(-190, -4), (-196, 60), (-150, 112), (-60, 128), (40, 104), (110, 58), (150, 40), (176, 74), (222, 96), (206, 58), (224, 26), (178, 22), (150, -4)], 4).tolist()
    m.poser([*dos, (-190, -4)], bleu, 0.4, 0.5)
    m.poser(lisse([(-196, 26), (-150, 20), (-100, 34), (-92, 0), (-190, -4), (-196, 26)], 4).tolist(), (208, 198, 170), large=3.6)
    for k in range(7):
        m.plume([(-184 + 13 * k, 20 + (k % 2) * 3), (-180 + 13 * k, 4)], 2.6)
    m.poser([(-132 + 12 * math.cos(a), 66 + 10 * math.sin(a)) for a in np.linspace(0, 6.28, 16)], VELIN, large=3.0)
    m.plume([(-132, 66), (-130, 66)], 7.0)
    m.poser(lisse([(-40, 36), (0, 20), (34, -2), (-20, 2), (-40, 36)], 4).tolist(), sombre(bleu), large=3.2)
    for k in range(9):
        x = -40 + 20 * k
        m.plume([(x, 96 - 0.34 * k * k), (x + 9, 86 - 0.36 * k * k), (x + 18, 92 - 0.5 * k * k)], 2.4, melange(ENCRE, bleu, 0.2), courbe=True)
    for c in (-1, 1):
        for e in (0, 12):
            m.plume([(-104 + 3 * c, 124), (-104 + c * (22 + e), 200 - e), (-104 + c * (58 + e), 186 - 2 * e)], 4.2 - 0.1 * e, (64, 82, 88), courbe=True, effile=(0.6, 0.1))
    vagues(m, -236, 236, -8)
    return m


def planche_des_ornements():
    """La rose à gauche ; à droite, deux par deux, les nefs puis les bêtes."""
    feuille = Image.new("RGBA", (2048, 1024), (*ENCRE, 0))
    feuille.paste(rose().rendre(), (0, 0))
    noms = []
    for k, (dessiner, nom) in enumerate(((nef, "nef"), (galere, "galere"), (serpent, "serpent"), (baleine, "baleine"))):
        feuille.paste(dessiner(90 + k).rendre(), (1024 + 512 * (k % 2), 512 * (k // 2)))
        noms.append(nom)
    return feuille, {"rose": 1024, "case": 512, "dessins": noms}


def apercu_en_couleurs(feuille, sortie, a_l_ecran=68, fond=(214, 208, 170)):
    vue = Image.new("RGB", (feuille.width // 2 + feuille.width * a_l_ecran // CASE + 40, max(feuille.height // 2, feuille.height * a_l_ecran // CASE)), fond)
    grande = feuille.resize((feuille.width // 2, feuille.height // 2), Image.LANCZOS)
    petite = feuille.resize((feuille.width * a_l_ecran // CASE, feuille.height * a_l_ecran // CASE), Image.LANCZOS)
    vue.paste(grande, (0, 0), grande)
    vue.paste(petite, (feuille.width // 2 + 30, 0), petite)
    vue.save(sortie)


def principal():
    lecteur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    lecteur.add_argument("--apercu", help="un dossier où poser les aperçus")
    lecteur.add_argument("--seulement", choices=("encres", "villes", "terroirs", "ornements"))
    lecteur.add_argument("--sec", action="store_true", help="ne rien écrire dans Unity")
    voulu = lecteur.parse_args()
    fiche = json.loads(FICHE.read_text(encoding="utf-8")) if FICHE.exists() else {}
    if voulu.seulement in (None, "encres"):
        feuille, fiche["encres"] = planche_des_encres()
        if voulu.apercu:
            apercu_des_encres(feuille, Path(voulu.apercu) / "encres.png")
        if not voulu.sec:
            feuille.save(SORTIE / "encres-de-carte.png")
    if voulu.seulement in (None, "villes"):
        feuille, fiche["villes"] = planche_des_villes()
        if voulu.apercu:
            apercu_en_couleurs(feuille, Path(voulu.apercu) / "villes.png")
        if not voulu.sec:
            feuille.save(SORTIE / "villes-de-carte.png")
    if voulu.seulement in (None, "terroirs"):
        feuille, fiche["terroirs"] = planche_des_terroirs()
        if voulu.apercu:
            apercu_en_couleurs(feuille, Path(voulu.apercu) / "terroirs.png", 44)
        if not voulu.sec:
            feuille.save(SORTIE / "terroirs-de-carte.png")
    if voulu.seulement in (None, "ornements"):
        feuille, fiche["ornements"] = planche_des_ornements()
        if voulu.apercu:
            apercu_en_couleurs(feuille, Path(voulu.apercu) / "ornements.png", 40, (150, 166, 160))
        if not voulu.sec:
            feuille.save(SORTIE / "ornements-de-carte.png")
    if not voulu.sec:
        FICHE.write_text(json.dumps(fiche, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    principal()
