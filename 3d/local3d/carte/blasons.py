"""Trace les meubles des écus : lions, aigles, châteaux, clefs… que `Blasons` pose ensuite sur le champ, aux émaux servis par le monde.

    py 3d/local3d/carte/blasons.py                       les meubles, dans Unity
    py 3d/local3d/carte/blasons.py --apercu <dossier>    et une planche à regarder
    py 3d/local3d/carte/blasons.py --seulement lion      ce seul meuble, en aperçu, sans rien écrire dans Unity

Tout se trace ici, membre par membre, dans une boîte de 100 de large et 120 de haut, x vers la droite, y vers le bas : aucune image n'est lue.
Le fichier (`meubles-de-blason.bytes`) : « FMB1 », le nombre de meubles et le côté d'une case, puis pour chaque meuble son nom et sa boîte, enfin les
cases compressées, trois plans d'octets par meuble : la distance au bord (128 au bord, plus dedans), l'encre de ses traits, et sa part d'un second émail.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import struct
import zlib

import numpy as np
from PIL import Image, ImageChops, ImageDraw
from scipy.ndimage import distance_transform_edt

ICI = Path(__file__).resolve().parent
SORTIE = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D" / "Pont" / "Resources" / "Forge" / "meubles-de-blason.bytes"

COTE = 192                      # le côté d'une case, en pixels
FIN = 4                         # combien de pixels de travail par pixel de la case
GAUCHE, HAUT, LARGE = -15.0, -5.0, 130.0   # ce que la case couvre de la boîte
PORTEE = 12.0                   # la distance au bord écrite au plus, en unités de la boîte
K = COTE * FIN / LARGE


def la(p):
    return ((p[0] - GAUCHE) * K, (p[1] - HAUT) * K)


def courbe(points, pas=0.5):
    """La courbe souple qui passe par ces points, chacun avec son rayon s'il en a un (Catmull-Rom)."""
    p = [np.array(q, float) for q in points]
    p = [2 * p[0] - p[1], *p, 2 * p[-1] - p[-2]]
    sortie = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        n = max(2, int(math.hypot(*(c - b)[:2]) / pas))
        for t in np.linspace(0, 1, n, endpoint=False):
            sortie.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    sortie.append(p[-2])
    return np.array(sortie)


class Meuble:
    """Un meuble qui se trace pièce à pièce : chaque pièce posée se détache par un trait de celles qu'elle couvre."""

    def __init__(self):
        self.forme, self.trait, self.second = (self.feuille() for _ in range(3))

    @staticmethod
    def feuille():
        return Image.new("L", (COTE * FIN, COTE * FIN), 0)

    # --- Des formes ---
    def membre(self, *points):
        """Un membre souple : des points et leur rayon."""
        m = self.feuille()
        d = ImageDraw.Draw(m)
        for x, y, r in courbe(points):
            (u, v), r = la((x, y)), max(0.15, r) * K
            d.ellipse((u - r, v - r, u + r, v + r), fill=255)
        return m

    def plein(self, points, souple=False):
        m = self.feuille()
        q = [la(p) for p in (courbe([*points, points[0]]) if souple else points)]
        ImageDraw.Draw(m).polygon(q, fill=255)
        return m

    def rond(self, x, y, rx, ry=None):
        m = self.feuille()
        ry = rx if ry is None else ry
        (a, b), (c, d) = la((x - rx, y - ry)), la((x + rx, y + ry))
        ImageDraw.Draw(m).ellipse((a, b, c, d), fill=255)
        return m

    @staticmethod
    def union(*formes):
        m = formes[0]
        for f in formes[1:]:
            m = ImageChops.lighter(m, f)
        return m

    @staticmethod
    def moins(a, b):
        return ImageChops.multiply(a, ImageChops.invert(b))

    @staticmethod
    def grossir(m, de):
        """La forme gonflée de `de` unités (dégonflée, sous 0)."""
        a = np.array(m) > 127
        if de >= 0:
            return Image.fromarray(((distance_transform_edt(~a) <= de * K) * 255).astype(np.uint8))
        return Image.fromarray(((distance_transform_edt(a) > -de * K) * 255).astype(np.uint8))

    def miroir(self, m, axe=50.0):
        decale = int(round(2 * (axe - GAUCHE - LARGE / 2) * K))
        r = m.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        sortie = self.feuille()
        sortie.paste(r, (decale, 0))
        return sortie

    # --- Ce qui se pose ---
    def poser(self, m, joint=1.1, second=False):
        """Une pièce devant ce qui est déjà posé, cernée d'un trait de `joint` là où elle le couvre."""
        if joint:
            autour = self.moins(self.grossir(m, joint), m)
            self.trait.paste(ImageChops.lighter(self.moins(self.trait, m), ImageChops.multiply(autour, self.forme)))
        else:
            self.trait.paste(self.moins(self.trait, m))
        self.forme.paste(ImageChops.lighter(self.forme, m))
        self.second.paste(ImageChops.lighter(self.second, m) if second else self.moins(self.second, m))

    def creuser(self, m):
        for f in (self.forme, self.second, self.trait):
            f.paste(self.moins(f, m))

    def encrer(self, m):
        self.trait.paste(ImageChops.lighter(self.trait, ImageChops.multiply(m, self.forme)))

    def ligne(self, *points, r=0.7, r1=None):
        """Un trait intérieur, de `r` à `r1`."""
        n = len(points)
        self.encrer(self.membre(*[(x, y, r + ((r if r1 is None else r1) - r) * i / max(1, n - 1)) for i, (x, y) in enumerate(points)]))

    def pointe(self, x0, y0, x1, y1, r, courbure=0.0):
        """Une mèche, une griffe : large de `r` au départ, en pointe au bout, courbée de `courbure` fois sa longueur."""
        mx, my, dx, dy = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        return self.membre((x0, y0, r), (mx - dy * courbure, my + dx * courbure, r * 0.72), (x1, y1, 0.15))

    # --- La case finie ---
    def finir(self):
        a = np.array(self.forme) > 127
        d = np.where(a, distance_transform_edt(a), -distance_transform_edt(~a)) / K
        def reduire(m):
            return np.array(m, float).reshape(COTE, FIN, COTE, FIN).mean((1, 3))
        distance = np.clip(128 + reduire(d) / PORTEE * 127, 0, 255)
        ys, xs = np.nonzero(a)
        boite = (xs.min() / K + GAUCHE, ys.min() / K + HAUT, xs.max() / K + GAUCHE, ys.max() / K + HAUT)
        return np.stack([distance, reduire(self.trait), reduire(self.second)]).round().astype(np.uint8), boite


# ---------- Le lion ----------

def patte(m, x, y, vers, taille=1.0, griffes=True):
    """Le bout d'un membre : trois doigts et leurs griffes, tournés vers l'angle `vers` (degrés, 0 à droite, 90 vers le bas)."""
    formes, serres = [], []
    for k, ecart in enumerate((-46, -14, 18, 48)):
        a = math.radians(vers + ecart)
        r = (2.0 if k < 3 else 1.6) * taille
        px, py = x + math.cos(a) * 5.0 * taille, y + math.sin(a) * 5.0 * taille
        formes.append(m.membre((x, y, 3.0 * taille), (px, py, r)))
        if griffes:
            b = a + 0.25
            serres.append(m.pointe(px + math.cos(a) * r * 0.5, py + math.sin(a) * r * 0.5, px + math.cos(b) * 6.4 * taille, py + math.sin(b) * 6.4 * taille, 1.25 * taille, 0.18))
    return m.union(*formes), m.union(*serres) if serres else None


def tete_de_lion(m, x, y, k=1.0, armee=True):
    """Une tête de lion de profil, tournée à gauche, la gueule ouverte ; (x, y) est le milieu du crâne."""
    def q(u, v):
        return x + u * k, y + v * k
    def p(*points):
        return [(*q(u, v), r * k) for u, v, r in points]
    langue = m.membre(*p((-4, 6.5, 1.7), (-11, 7.5, 1.6), (-16, 5.5, 1.3), (-20, 8, 0.4)))
    m.poser(langue, 0, second=armee)
    m.poser(m.membre(*p((1, 7, 4.6), (-5, 10.5, 2.9), (-11, 11.5, 1.7), (-13, 9.2, 0.9))), 0.8)                    # la mâchoire
    m.poser(m.union(m.membre(*p((3, 0, 8.6), (-4, 0, 7.0), (-10, 0.6, 4.6), (-14.4, 0.6, 3.1))), m.membre(*p((-13.5, 2.6, 2.2), (-16.4, 3.4, 1.0)))), 0.8)   # le crâne et le mufle
    for u in (-13.0, -9.5):
        m.poser(m.pointe(*q(u, 3.6), *q(u + 0.6, 7.4), 1.1 * k), 0, second=False)                                       # les crocs
    m.poser(m.union(m.pointe(*q(2, -6), *q(5.5, -14.5), 3.2 * k, 0.15), m.pointe(*q(-3, -6), *q(-6.5, -12.0), 1.9 * k, -0.25)), 0.8)   # l'oreille, le sourcil
    m.ligne(q(-7.4, -2.2), q(-4.6, -3.0), q(-1.8, -1.6), r=0.9 * k)
    m.encrer(m.rond(*q(-4.4, -1.2), 1.25 * k))
    m.ligne(q(-15.6, -1.4), q(-13.4, -0.4), r=0.9 * k)
    m.ligne(q(-12.5, 3.4), q(-7, 4.4), q(-2.5, 4.4), q(0.5, 6.4), r=0.7 * k)


def criniere(m, axe, longueur, r, sens):
    """Des mèches le long d'une ligne ; `sens` : l'angle où elles tombent, du début à la fin."""
    c = courbe(axe)
    n = max(2, int(len(c) / 11))
    for i in range(n):
        x, y = c[int(i * (len(c) - 1) / (n - 1))][:2]
        a = math.radians(sens[0] + (sens[1] - sens[0]) * i / (n - 1))
        m.poser(m.pointe(x, y, x + math.cos(a) * longueur, y + math.sin(a) * longueur, r, 0.22 if i % 2 else 0.12), 0.7)


def queue(m, points, fourchue=False):
    m.poser(m.membre(*points), 1.0)
    x, y = points[-1][:2]
    for a, l in ((-150, 10), (-118, 13), (-88, 15), (-58, 12), (-25, 8)):
        b = math.radians(a)
        m.poser(m.pointe(x - math.cos(b) * 2, y - math.sin(b) * 2, x + math.cos(b) * l, y + math.sin(b) * l, 2.6, 0.16), 0.6)


def lion(couronne=False, fourchue=False, burele=False, hache=False, de_face=False):
    """Un lion rampant, tourné à gauche ; burelé, son second émail le raie ; de face, c'est un léopard lionné."""
    m = Meuble()
    if hache:
        m.poser(m.membre((35, 90, 1.9), (23, 54, 1.9), (14, 16, 1.9), (10, -2, 1.7)), 0)
        fer = m.plein([(13, 6), (4, 4), (-5, -5), (-11, 6), (-11.5, 17), (-8, 28), (3, 19), (15, 17)])
        m.poser(m.moins(fer, m.union(m.rond(5, -4, 7.6), m.rond(7, 27, 8.4))), 0.8, second=True)
        m.ligne((-7.4, 0), (-8.4, 11), (-6.4, 23), r=0.5)
    if fourchue:
        queue(m, [(68, 78, 3.4), (80, 82, 2.8), (91, 72, 2.4), (88, 58, 2.3), (76, 52, 2.3), (72, 40, 2.4), (77, 28, 2.6)])
        queue(m, [(68, 78, 3.4), (82, 84, 2.8), (94, 74, 2.4), (92, 58, 2.3), (89, 46, 2.4), (93, 34, 2.7)])
    else:
        queue(m, [(68, 78, 3.6), (82, 84, 3.0), (93, 73, 2.6), (87, 58, 2.5), (80, 46, 2.5), (86, 32, 2.8)])
        m.poser(m.union(m.pointe(92, 72, 101, 66, 2.4, -0.2), m.pointe(81, 50, 73, 44, 2.2, 0.2)), 0)
    # La jambe de derrière, qui porte ; puis le corps ; puis la jambe levée et les bras.
    p, g = patte(m, 72, 113, 178)
    m.poser(g, 0, second=True)
    m.poser(m.union(m.membre((64, 80, 11.5), (70, 92, 8.4), (80, 101, 5.2), (77, 108, 3.9), (72, 113, 3.4)), p, m.pointe(82, 100, 90, 105, 3.0, -0.2)), 1.0)
    p, g = patte(m, 10, 62, 170)
    m.poser(g, 0, second=True)
    m.poser(m.union(m.membre((44, 50, 8.5), (31, 58, 5.8), (20, 64, 4.2), (10, 62, 3.4)), p, m.pointe(32, 60, 35, 69, 2.6, 0.2)), 1.0)
    m.poser(m.membre((44, 34, 12), (46, 46, 14.0), (53, 60, 10.5), (61, 74, 11.0), (65, 82, 10.0)), 1.0)
    p, g = patte(m, 27, 108, 165)
    m.poser(g, 0, second=True)
    m.poser(m.union(m.membre((63, 80, 11.8), (50, 84, 9.2), (40, 88, 6.2), (43, 98, 4.6), (36, 106, 4.0), (27, 108, 3.4)), p, m.pointe(45, 98, 54, 102, 2.8, -0.2)), 1.0)
    p, g = patte(m, 11, 23, 235)
    m.poser(g, 0, second=True)
    m.poser(m.union(m.membre((45, 44, 9.0), (32, 45, 6.4), (21, 38, 4.8), (14, 29, 3.8), (11, 23, 3.4)), p, m.pointe(24, 42, 21, 51, 2.6, 0.2)), 1.0)
    # La crinière tombe du crâne au dos et sur la poitrine, puis la tête.
    criniere(m, [(58, 44), (57, 36), (54, 28), (50, 18)], 12, 4.0, (62, -28))
    criniere(m, [(50, 54), (49, 44), (47, 34), (44, 26)], 13, 4.4, (75, 25))
    criniere(m, [(38, 48), (36, 40), (35, 33)], 10, 3.6, (118, 150))
    if de_face:
        tete_de_face(m, 38, 21, 1.12)
    else:
        tete_de_lion(m, 38, 19, 1.06)
    m.ligne((57, 58), (60, 63), (60, 68), r=0.5)
    if burele:
        m.second = m.feuille()
        for i in range(6):
            m.second.paste(m.union(m.second, m.plein([(-15, 10 + 20 * i), (115, 10 + 20 * i), (115, 20 + 20 * i), (-15, 20 + 20 * i)])))
        m.second.paste(ImageChops.multiply(m.second, m.forme))
    if couronne:
        m.poser(diademe(m, 40, 7.5, 9.5, 8.5, -8), 0.8, second=True)
    return m


def diademe(m, x, y, demi, haut, penche=0.0):
    """Une couronne ouverte : un cercle et trois fleurons ; (x, y) est le milieu de son cercle."""
    a = math.radians(penche)
    def q(u, v):
        return x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)
    formes = [m.plein([q(-demi, 1.6), q(demi, 1.6), q(demi * 1.12, -haut * 0.3), q(-demi * 1.12, -haut * 0.3)])]
    for u, h in ((-demi, haut * 0.8), (0, haut), (demi, haut * 0.8)):
        formes += [m.plein([q(u - demi * 0.24, 0), q(u + demi * 0.24, 0), q(u, -h)]), m.rond(*q(u, -h), demi * 0.2), m.rond(*q(u - demi * 0.2, -h * 0.72), demi * 0.15), m.rond(*q(u + demi * 0.2, -h * 0.72), demi * 0.15)]
    return m.union(*formes)


# ---------- L'aigle et le griffon ----------

def tete_d_aigle(m, x, y, k=1.0, sens=-1, bec=True):
    """Une tête d'aigle de profil, le bec ouvert ; `sens` : -1 la tourne à gauche, 1 à droite. (x, y) est le milieu du crâne."""
    def q(u, v):
        return x + sens * u * k, y + v * k
    def p(*points):
        return [(*q(u, v), r * k) for u, v, r in points]
    if bec:
        m.poser(m.membre(*p((4, 4.0, 1.5), (9, 4.8, 1.3), (14, 4.0, 1.0), (18, 6.4, 0.3))), 0, second=True)           # la langue
        m.poser(m.membre(*p((2, 5.4, 2.8), (6.5, 8.0, 2.0), (10.5, 10.4, 0.6))), 0.7, second=True)                    # le bas du bec
        m.poser(m.membre(*p((2, -0.8, 4.4), (8.5, -1.6, 3.8), (13.4, 0.2, 2.6), (15.8, 5.2, 0.6))), 0.7, second=True)  # le haut, crochu
    m.poser(m.membre(*p((-3, 1, 6.6), (1.6, -0.6, 6.4), (4.0, 0.4, 4.6))), 0.8)
    m.encrer(m.rond(*q(2.2, -1.2), 1.6 * k))
    m.ligne(q(-1.8, -4.4), q(2.5, -4.9), q(6.6, -3.2), r=0.9 * k)


def serre(m, x, y, vers, k=1.0):
    """Une serre d'aigle : trois doigts devant, un derrière, tous crochus ; `vers` : l'angle du doigt du milieu."""
    doigts = []
    for ecart, l in ((-42, 11), (0, 12.5), (42, 11), (168, 8)):
        a = math.radians(vers + ecart)
        b = a + (0.5 if ecart < 100 else -0.5)
        c, d = x + math.cos(a) * l * 0.62 * k, y + math.sin(a) * l * 0.62 * k
        doigts.append(m.membre((x, y, 2.4 * k), (c, d, 2.0 * k), (c + math.cos(b) * l * 0.5 * k, d + math.sin(b) * l * 0.5 * k, 0.25)))
    return m.union(*doigts)


def aile(m, s, cote=1.0, dx=0.0, dy=0.0, plumes=7, pointe_y=0.0):
    """Une aile étendue, ses longues pennes tombantes ; `s` : -1 à gauche, 1 à droite."""
    def q(x, y):
        x, y = 50 + (x - 50) * cote + dx, y * cote + dy
        return (x if s < 0 else 100 - x), y
    bases = [(15, 15), (17.5, 20), (21, 25.5), (25, 31), (30, 36.5), (35.5, 42), (40, 47)]
    bouts = [(2, 41), (1.5, 56), (5, 70), (12, 81), (20.5, 88), (29, 89), (36.5, 85)]
    for (a, b), (c, d) in list(zip(bases, bouts))[:plumes]:
        d += pointe_y
        lx, ly = c - a, d - b
        n = math.hypot(lx, ly)
        nx, ny = -ly / n, lx / n              # la penne se cambre vers le dehors
        m.poser(m.membre((*q(a, b), 2.6 * cote), (*q(a + lx * 0.45 + nx * 3.4, b + ly * 0.45 + ny * 3.4), 4.0 * cote), (*q(a + lx * 0.84 + nx * 1.6, b + ly * 0.84 + ny * 1.6), 3.5 * cote), (*q(c, d), 0.4)), 0.9)
        m.ligne(q(a + lx * 0.3 + nx * 2.8, b + ly * 0.3 + ny * 2.8), q(a + lx * 0.6 + nx * 3.0, b + ly * 0.6 + ny * 3.0), q(a + lx * 0.88 + nx * 1.2, b + ly * 0.88 + ny * 1.2), r=0.42 * cote)
    for a, b in ((14, 17), (18, 22.5), (22.5, 28), (27, 33.5), (32, 39), (37, 44.5)):
        m.poser(m.membre((*q(a, b), 3.4 * cote), (*q(a - 1.6, b + 6), 3.3 * cote), (*q(a - 2.4, b + 11), 0.6)), 0.8)
    m.poser(m.membre((*q(46, 47), 7.0 * cote), (*q(38, 36), 6.8 * cote), (*q(28.5, 23.5), 6.0 * cote), (*q(19.5, 13.5), 5.0 * cote), (*q(11.5, 9.5), 3.8 * cote), (*q(6.4, 13), 2.4 * cote), (*q(8.6, 17.6), 1.5 * cote)), 0.9)
    m.ligne(q(41, 43), q(33, 32.5), q(24, 21), q(16, 14), r=0.5 * cote)


def aigle(tetes=1, couronne=False, armee=True):
    """Une aigle éployée ; sans bec ni pattes, c'est un alérion."""
    m = Meuble()
    for dx, l, r in ((-18, 27, 4.0), (18, 27, 4.0), (-10, 33, 4.4), (10, 33, 4.4), (0, 37, 4.8)):
        m.poser(m.membre((50 + dx * 0.10, 78, 2.6), (50 + dx * 0.55, 78 + l * 0.5, r * 0.85), (50 + dx, 78 + l * 0.85, r), (50 + dx * 1.22, 78 + l, 0.6)), 0.9)
        m.ligne((50 + dx * 0.3, 78 + l * 0.35), (50 + dx * 0.8, 78 + l * 0.72), (50 + dx * 1.08, 78 + l * 0.94), r=0.42)
    if armee:
        for s in (-1, 1):
            X = (lambda x: x) if s < 0 else (lambda x: 100 - x)
            m.poser(m.union(m.membre((X(31), 86, 2.4), (X(27), 95, 2.3)), serre(m, X(26), 96, 132 if s < 0 else 48, 1.0)), 0.8, second=True)
            m.poser(m.membre((X(44), 70, 7.2), (X(36), 80, 6.2), (X(31), 88, 3.4)), 0.9)
            for a, b in ((38, 82), (34.5, 86)):
                m.ligne((X(a - 4), b - 2), (X(a), b + 1.5), (X(a + 4), b - 0.5), r=0.45)
    for s in (-1, 1):
        aile(m, s)
    m.poser(m.membre((50, 38, 8.8), (50, 50, 11.8), (50, 62, 11.4), (50, 73, 8.2), (50, 81, 4.6)), 1.0)
    for rang, (y, demi) in enumerate(((46, 8), (53.5, 9.5), (61, 9), (68.5, 7))):
        n = 3 if rang % 2 else 2
        for i in range(n):
            x = 50 + (i - (n - 1) / 2) * demi * 0.95
            m.ligne((x - demi * 0.42, y - 1.6), (x, y + 2.6), (x + demi * 0.42, y - 1.6), r=0.55)
    m.poser(m.rond(50, 80, 5.6, 2.6), 0.8)
    k = 1.12 if tetes == 1 else 0.98
    for s in ((-1,) if tetes == 1 else (-1, 1)):
        X = (lambda x: x) if s < 0 else (lambda x: 100 - x)
        cou = [(50, 42, 9.4), (49, 32, 8.0), (47.5, 22, 7.0), (46, 14, 6.6)] if tetes == 1 else [(X(49), 42, 8.6), (X(45), 32, 7.0), (X(38.5), 23, 6.0), (X(35), 14, 5.8)]
        dos = [(56.5, 40), (55.6, 32), (54.0, 24), (51.6, 17)] if tetes == 1 else [(X(51), 34), (X(46), 27), (X(41.6), 20)]
        for i, (x, y) in enumerate(dos):
            m.poser(m.pointe(x - s * -2, y - 2, x - s * 7.5, y + 6.5, 3.0, -0.18 * s), 0.7)
        gorge = [(43, 38), (42, 30), (41.4, 22)] if tetes == 1 else [(X(40), 34), (X(34), 27)]
        for x, y in gorge:
            m.poser(m.pointe(x - s * 3, y - 2, x + s * 4.6, y + 6.0, 2.6, 0.16 * s), 0.7)
        m.poser(m.membre(*cou), 0.9)
        for i in (0.3, 0.55, 0.8):
            a = courbe(cou)
            x, y = a[int(i * (len(a) - 1))][:2]
            m.ligne((x - 3.4, y - 1), (x, y + 2.2), (x + 3.4, y - 1), r=0.5)
        tx, ty = (45, 11.5) if tetes == 1 else (X(34), 11)
        tete_d_aigle(m, tx, ty, k, s, armee)
        if couronne:
            m.poser(diademe(m, tx - s * 0.6, ty - 6.6 * k, 6.4 * k, 6.6 * k, 5 * s), 0.8, second=True)
    return m


def griffon():
    """La tête, l'aile et les serres d'une aigle ; le corps, les jambes et la queue d'un lion."""
    m = Meuble()
    queue(m, [(68, 82, 3.4), (82, 90, 2.9), (94, 82, 2.5), (92, 69, 2.3), (85, 62, 2.4), (90, 50, 2.6)])
    # L'aile monte derrière l'épaule.
    for (a, b), (c, d) in zip([(52, 46), (54, 40), (56, 33), (58, 26), (61, 19)], [(76, 57), (86, 48), (92, 36), (94, 23), (90, 9)]):
        lx, ly = c - a, d - b
        n = math.hypot(lx, ly)
        nx, ny = -ly / n, lx / n
        m.poser(m.membre((a, b, 3.0), (a + lx * 0.45 + nx * 2.6, b + ly * 0.45 + ny * 2.6, 4.4), (a + lx * 0.84 + nx * 1.4, b + ly * 0.84 + ny * 1.4, 3.6), (c, d, 0.5)), 0.9)
        m.ligne((a + lx * 0.4 + nx * 2.4, b + ly * 0.4 + ny * 2.4), (a + lx * 0.86 + nx * 1.0, b + ly * 0.86 + ny * 1.0), r=0.45)
    for a, b in ((55, 45), (57, 38), (60, 30), (63, 22)):
        m.poser(m.membre((a, b, 3.4), (a + 7, b + 1.6, 3.2), (a + 12, b + 1.0, 0.5)), 0.8)
    m.poser(m.membre((50, 52, 6.4), (53, 40, 6.0), (57, 27, 5.4), (64, 14, 4.6), (72, 6, 3.6), (79, 5, 2.2), (81, 9, 1.3)), 0.9)
    p, g = patte(m, 72, 113, 178)
    m.poser(g, 0, second=True)
    m.poser(m.union(m.membre((63, 80, 11.0), (70, 92, 8.2), (80, 101, 5.2), (77, 108, 3.9), (72, 113, 3.4)), p, m.pointe(82, 100, 90, 105, 3.0, -0.2)), 1.0)
    # Les bras : une cuisse emplumée, puis la serre.
    m.poser(m.union(m.membre((26, 64, 2.6), (14, 64, 2.3)), serre(m, 13, 64, 190)), 0.8, second=True)
    m.poser(m.membre((44, 54, 8.0), (34, 62, 6.4), (26, 64, 3.8)), 1.0)
    m.poser(m.membre((44, 38, 11.5), (46, 50, 13.4), (53, 62, 10.6), (61, 75, 11.0), (64, 83, 10.0)), 1.0)
    p, g = patte(m, 27, 108, 165)
    m.poser(g, 0, second=True)
    m.poser(m.union(m.membre((62, 81, 11.6), (50, 85, 9.0), (40, 88, 6.2), (43, 98, 4.6), (36, 106, 4.0), (27, 108, 3.4)), p, m.pointe(45, 98, 54, 102, 2.8, -0.2)), 1.0)
    m.poser(m.union(m.membre((21, 40, 2.6), (12, 31, 2.3)), serre(m, 11, 30, 222)), 0.8, second=True)
    m.poser(m.membre((44, 48, 8.4), (33, 47, 6.6), (22, 41, 3.8)), 1.0)
    # Le cou emplumé et la tête, son oreille dressée.
    for i, (x, y) in enumerate(((56, 46), (55, 38), (53, 30), (50, 23))):
        m.poser(m.pointe(x - 3, y - 2, x + 7.5, y + 6.5, 3.2, 0.18), 0.7)
    for x, y in ((38, 50), (36, 42), (34.5, 34), (33.5, 27)):
        m.poser(m.pointe(x + 3, y - 3, x - 5.0, y + 5.5, 2.9, -0.16), 0.7)
    m.poser(m.membre((46, 48, 10.6), (45, 38, 9.4), (43, 28, 8.4), (40, 19, 7.6)), 0.9)
    for x, y in ((45, 45), (41, 38), (47, 36), (43, 30), (40, 24), (46, 25)):
        m.ligne((x - 3.6, y - 1.4), (x, y + 2.4), (x + 3.6, y - 1.4), r=0.5)
    m.poser(m.pointe(44, 12, 52, 1.5, 3.4, 0.2), 0.8)
    tete_d_aigle(m, 37, 16, 1.32)
    return m


# ---------- Le léopard : un lion passant, la tête de face ----------

def tete_de_face(m, x, y, k=1.0):
    """Une tête de lion de face, dans sa crinière ; (x, y) en est le milieu."""
    for rayon, n, l, decale in ((9.0, 14, 11.5, 0.0), (6.5, 12, 9.5, 0.26)):
        for i in range(n):
            a = 2 * math.pi * i / n + decale
            m.poser(m.pointe(x + math.cos(a) * rayon * 0.6 * k, y + math.sin(a) * rayon * 0.6 * k, x + math.cos(a) * (rayon * 0.6 + l) * k, y + math.sin(a) * (rayon * 0.6 + l) * k, 3.2 * k, 0.14), 0.7)
    def q(u, v):
        return x + u * k, y + v * k
    for s in (-1, 1):
        m.poser(m.pointe(*q(s * 5.5, -6), *q(s * 9.5, -14), 3.4 * k, 0.12 * s), 0.8)
    m.poser(m.membre((*q(0, 8), 1.8 * k), (*q(0, 13), 1.7 * k), (*q(0.5, 16.5), 0.5 * k)), 0, second=True)
    m.poser(m.plein([q(-8.4, -7), q(0, -9.6), q(8.4, -7), q(9.4, 0), q(6.0, 6.4), q(3.6, 10.6), q(-3.6, 10.6), q(-6.0, 6.4), q(-9.4, 0)], True), 0.8)
    for s in (-1, 1):
        m.encrer(m.rond(*q(s * 4.0, -1.4), 1.5 * k, 1.2 * k))
        m.ligne(q(s * 1.6, -4.6), q(s * 4.4, -5.0), q(s * 7.0, -3.0), r=0.8 * k)
        m.ligne(q(0, 6.6), q(s * 2.6, 8.4), q(s * 5.0, 6.8), r=0.6 * k)
    m.ligne(q(-1.2, -2), q(-1.6, 3.4), r=0.4 * k)
    m.ligne(q(1.2, -2), q(1.6, 3.4), r=0.4 * k)
    m.encrer(m.plein([q(-2.4, 3.4), q(2.4, 3.4), q(0, 6.6)]))


def passant(m, dy=0.0, jambes=1.0):
    """Le corps d'un lion qui marche vers la gauche, sans sa tête ; `jambes` : leur longueur."""
    def h(y):
        return dy + (y if y <= 44 else 44 + (y - 44) * jambes)
    def d(*points):
        return [(x, h(y), r) for x, y, r in points]
    queue(m, d((80, 34, 3.2), (91, 32, 2.8), (96, 21, 2.4), (87, 13, 2.2), (77, 16, 2.2), (68, 11, 2.4)))
    for hanche, pied, genou in (((72, 40), (59, 72), (64, 58)), ((80, 38), (77, 72), (85, 58))):
        p, g = patte(m, pied[0] - 3, h(pied[1] + 2), 178, 0.86)
        m.poser(g, 0, second=True)
        m.poser(m.union(m.membre(*d((*hanche, 9.6), ((hanche[0] + genou[0]) / 2 + 1, 50, 6.8), (*genou, 4.4), (pied[0], pied[1], 3.2))), p, m.pointe(genou[0] + 2, h(genou[1]), genou[0] + 9, h(genou[1]) + 4, 2.4, -0.2)), 1.0)
    p, g = patte(m, 34, h(74), 178, 0.86)
    m.poser(g, 0, second=True)
    m.poser(m.union(m.membre(*d((40, 42, 8.6), (42, 55, 5.4), (39, 66, 3.8), (37, 73, 3.2))), p, m.pointe(43, h(58), 50, h(58) + 4, 2.4, -0.2)), 1.0)
    m.poser(m.membre(*d((34, 34, 12.0), (48, 37, 10.6), (62, 36, 9.4), (74, 36, 10.6), (80, 37, 9.8))), 1.0)
    m.ligne((70, 30 + dy), (68, 38 + dy), (71, 45 + dy), r=0.6)
    p, g = patte(m, 5, h(45), 200, 0.86)
    m.poser(g, 0, second=True)
    m.poser(m.union(m.membre(*d((32, 42, 8.4), (22, 51, 5.4), (13, 52, 4.0), (6, 46, 3.2))), p, m.pointe(20, h(53), 23, h(53) + 8, 2.3, 0.2)), 1.0)


def leopard():
    m = Meuble()
    passant(m, 8, 0.66)
    tete_de_face(m, 24, 25, 1.12)
    return m


def lion_de_saint_marc():
    """Le lion ailé de l'évangéliste, nimbé, la patte sur son livre ouvert."""
    m = Meuble()
    # Les ailes montent derrière l'épaule.
    for (a, b), (c, d) in zip([(46, 54), (47, 49), (49, 44), (52, 39), (55, 34)], [(76, 48), (86, 39), (90, 28), (88, 16), (80, 6)]):
        lx, ly = c - a, d - b
        n = math.hypot(lx, ly)
        nx, ny = -ly / n, lx / n
        m.poser(m.membre((a, b, 3.0), (a + lx * 0.45 + nx * 2.6, b + ly * 0.45 + ny * 2.6, 4.4), (a + lx * 0.84 + nx * 1.4, b + ly * 0.84 + ny * 1.4, 3.6), (c, d, 0.5)), 0.9)
    for a, b in ((50, 53), (52, 47), (55, 40), (58, 33)):
        m.poser(m.membre((a, b, 3.2), (a + 7, b - 0.6, 3.0), (a + 12, b - 2.0, 0.5)), 0.8)
    m.poser(m.membre((46, 60, 6.0), (49, 48, 5.6), (54, 36, 5.0), (60, 24, 4.2), (67, 17, 3.2), (72, 18, 1.8)), 0.9)
    passant(m, 34)
    # Le livre, ouvert sous la patte levée.
    m.poser(m.plein([(-6, 62), (8, 65), (22, 62), (22, 84), (8, 87), (-6, 84)]), 1.0, second=True)
    m.ligne((8, 65), (8, 87), r=0.7)
    for y in (69, 73, 77, 81):
        m.ligne((-3, y - 0.6), (5, y + 1), r=0.42)
        m.ligne((11, y + 1), (19, y - 0.6), r=0.42)
    p, g = patte(m, 11, 62, 150, 0.8)
    m.poser(m.union(m.membre((31, 72, 7.0), (22, 70, 5.0), (14, 63, 3.6)), p), 0.9)
    nimbe = m.moins(m.rond(26, 45, 21), m.rond(26, 45, 18.6))
    m.poser(nimbe, 0.7)
    tete_de_face(m, 26, 46, 1.08)
    return m


# ---------- Les bêtes ----------

def guivre():
    """La guivre des Visconti : un serpent lové qui engoule un enfant."""
    m = Meuble()
    corps = [(27, 114, 1.0), (40, 113, 3.4), (56, 111, 4.6), (69, 102, 5.4), (64, 91, 5.8), (47, 86, 6.0), (32, 78, 6.4), (32, 66, 6.8), (47, 60, 7.2), (64, 55, 7.6), (71, 43, 8.0), (64, 32, 8.0), (59, 22, 7.8), (54, 13, 7.6)]
    # Chaque lacet passe devant le précédent : le corps se pose par tronçons, de la queue à la tête.
    c = courbe(corps)
    coupes = np.linspace(0, len(c) - 1, 8).astype(int)
    for a, b in zip(coupes, coupes[1:]):
        t = c[max(0, a - 6):b + 1:4]
        if a:
            m.poser(m.membre(*t), 0)
        else:
            m.poser(m.membre(*t), 0.9)
    for i in range(24, len(c) - 24, 9):
        x, y, r = c[i]
        dx, dy = c[i + 2][:2] - c[i - 2][:2]
        n = math.hypot(dx, dy) or 1
        u, v = dx / n, dy / n
        m.ligne((x - v * r * 0.92, y + u * r * 0.92), (x + u * r * 0.55, y + v * r * 0.55), (x + v * r * 0.92, y - u * r * 0.92), r=0.55)
    # L'enfant, les bras ouverts, sort de la gueule à mi-corps.
    m.poser(m.union(m.membre((40, 25, 5.4), (30, 27, 5.0), (22, 27.5, 4.4)), m.membre((26, 25, 2.8), (22, 15, 2.3), (15, 8, 1.9)), m.membre((26, 30, 2.8), (22, 40, 2.3), (14, 46, 1.9)), m.membre((22, 27.4, 2.6), (17, 27.2, 2.4))), 0.9, second=True)
    m.poser(m.rond(11.5, 26.6, 6.0, 5.6), 0.8, second=True)
    m.encrer(m.rond(8.6, 25.2, 0.9))
    m.ligne((7.6, 29.2), (10.2, 30.0), r=0.5)
    # La tête : le crâne, les deux mâchoires, la crête.
    for x0, y0, x1, y1 in ((58, 5, 69, -1), (62, 11, 74, 8), (64, 19, 75, 19)):
        m.poser(m.pointe(x0, y0, x1, y1, 3.0, -0.2), 0.7)
    m.poser(m.membre((56, 20, 6.0), (48, 31, 4.2), (39, 36, 2.8), (32, 36.5, 1.0)), 0.8)
    m.poser(m.membre((57, 13, 8.6), (48, 12, 6.6), (38, 15, 4.6), (29, 16.6, 2.6), (25.5, 19.5, 0.8)), 0.9)
    for x, y, bas in ((41, 19.5, 1), (35, 19.8, 1), (43, 31.6, -1), (37, 33.4, -1)):
        m.poser(m.pointe(x, y, x - 0.6, y + 4.6 * bas, 1.4), 0)
    m.encrer(m.rond(51, 9.6, 1.9))
    m.ligne((46, 6.4), (51, 5.0), (56, 6.8), r=0.9)
    m.encrer(m.rond(30, 15.4, 0.9))
    return m


def rencontre_de_buffle():
    """Une tête de buffle de face, couronnée et lampassée."""
    m = Meuble()
    m.poser(m.membre((50, 98, 5.0), (50, 108, 4.6), (49, 116, 2.4)), 0, second=True)
    for s in (-1, 1):
        X = (lambda x: x) if s < 0 else (lambda x: 100 - x)
        m.poser(m.membre((X(36), 46, 7.0), (X(20), 44, 6.6), (X(8), 32, 5.4), (X(7), 17, 3.8), (X(15), 6, 0.8)), 1.0)
        for t in ((25, 49.5, 27, 39.5), (17, 47, 21.5, 38)):
            m.ligne((X(t[0]), t[1]), (X(t[2]), t[3]), r=0.6)
        m.poser(m.membre((X(35), 55, 4.0), (X(24), 60, 5.0), (X(14), 60, 0.8)), 0.9)
    m.poser(m.plein([(33, 44), (50, 38), (67, 44), (69, 60), (64, 76), (62, 90), (58, 101), (42, 101), (38, 90), (36, 76), (31, 60)], True), 1.0)
    for s in (-1, 1):
        X = (lambda x: x) if s < 0 else (lambda x: 100 - x)
        m.encrer(m.rond(X(40), 63, 3.0, 2.4))
        m.ligne((X(35), 58), (X(40), 57), (X(45), 60), r=0.9)
        m.encrer(m.rond(X(45), 93, 1.7, 2.3))
        m.ligne((X(46), 66), (X(45), 78), (X(44), 86), r=0.5)
    for i in range(5):
        m.poser(m.pointe(43 + 3.5 * i, 42, 42 + 4 * i, 54 + (i % 2) * 3, 2.4, 0.1), 0.6)
    m.poser(m.moins(m.rond(50, 99, 7.0, 6.4), m.rond(50, 99, 4.6, 4.0)), 0.7, second=True)
    m.poser(diademe(m, 50, 40, 15, 19), 0.9, second=True)
    return m


def bars_adosses():
    """Deux bars dressés, dos à dos."""
    m = Meuble()
    for s in (-1, 1):
        X = (lambda x: x) if s < 0 else (lambda x: 100 - x)
        for t in ((33, 92, 20, 113, 5.0, 0.1), (35, 92, 47, 111, 5.0, -0.1)):
            m.poser(m.pointe(X(t[0]), t[1], X(t[2]), t[3], t[4], t[5] * -s), 0.7)
        for t in ((37, 34, 47, 28), (39, 45, 48, 41), (39, 56, 47, 54), (16, 58, 6, 66), (18, 72, 9, 80)):
            m.poser(m.pointe(X(t[0]), t[1], X(t[2]), t[3], 3.4, 0.14), 0.7)
        c = [(22, 10, 3.6), (25, 20, 8.0), (28, 36, 11.6), (29, 54, 12.0), (31, 72, 9.0), (33, 88, 5.0), (34, 96, 3.6)]
        m.poser(m.membre(*[(X(x), y, r) for x, y, r in c]), 0.9)
        m.ligne((X(17), 27), (X(27), 33), (X(38), 27), r=0.9)
        m.encrer(m.rond(X(20.5), 17.5, 1.8))
        m.ligne((X(17), 9), (X(22), 12), r=0.8)
        for y in range(38, 90, 6):
            r = 9.5 if y < 66 else 9.5 - (y - 66) * 0.26
            for j in (-1, 0, 1):
                x = 29 + (y - 54) * 0.07 + j * r * 0.62 + (r * 0.31 if (y // 6) % 2 else 0)
                m.ligne((X(x - 2.6), y - 1.4), (X(x), y + 1.8), (X(x + 2.6), y - 1.4), r=0.45)
    return m


def demi_ramure():
    """Une demi-ramure de cerf, couchée, ses andouillers dressés."""
    m = Meuble()
    m.poser(m.membre((10, 44, 4.6), (28, 48, 4.4), (48, 48, 4.0), (68, 42, 3.4), (84, 31, 2.6), (95, 17, 0.8)), 0)
    for x0, y0, xm, ym, x1, y1, r in ((17, 45, 18, 30, 26, 16, 3.4), (36, 48, 38, 32, 47, 17, 3.4), (56, 45, 58, 31, 68, 15, 3.2), (76, 36, 77, 26, 80, 12, 2.6)):
        m.poser(m.membre((x0, y0, r), (xm, ym, r * 0.8), (x1, y1, 0.4)), 0)
    m.poser(m.membre((7, 36, 3.4), (5.5, 44, 4.0), (7, 52, 3.4)), 0.9)
    m.ligne((14, 46), (32, 50), (52, 49), (70, 42), r=0.5)
    return m


# ---------- Les fleurs et les feuilles ----------

def lis(epanoui=False):
    """Une fleur de lis ; épanouie, elle a ses boutons entre les pétales, comme celle de Florence."""
    m = Meuble()
    if epanoui:
        for s in (-1, 1):
            X = (lambda x: x) if s < 0 else (lambda x: 100 - x)
            m.poser(m.union(m.membre((X(47), 64, 1.8), (X(39), 44, 1.6), (X(33), 26, 1.5), (X(31), 15, 1.4)), m.rond(X(30.6), 11, 4.0, 4.8)), 0.8)
            m.poser(m.union(m.membre((X(45), 66, 1.6), (X(33), 52, 1.4), (X(22), 38, 1.2), (X(18), 32, 1.2)), m.rond(X(16), 28.5, 3.2, 3.8)), 0.8)
    for s in (-1, 1):
        X = (lambda x: x) if s < 0 else (lambda x: 100 - x)
        m.poser(m.membre((X(46), 78, 2.6), (X(38), 90, 4.2), (X(28), 96, 3.6), (X(21), 91, 2.4), (X(24), 86, 1.6)), 0.9)
        m.poser(m.membre((X(45), 72, 3.4), (X(37), 56, 7.6), (X(25), 42, 8.6), (X(12), 42, 6.6), (X(5.4), 53, 4.6), (X(10), 63, 3.4), (X(18), 63, 2.4), (X(19), 57, 1.4)), 0.9)
        m.ligne((X(43), 68), (X(35), 54), (X(24), 44), (X(14), 45), r=0.5)
    m.poser(m.plein([(50, 0), (57, 12), (62.5, 26), (61, 42), (55, 58), (52.5, 74), (47.5, 74), (45, 58), (39, 42), (37.5, 26), (43, 12)], True), 0.9)
    m.ligne((50, 10), (50, 40), (50, 64), r=0.55)
    m.poser(m.plein([(50, 76), (55, 88), (55, 100), (50, 114), (45, 100), (45, 88)], True), 0.9)
    m.poser(m.membre((31, 74, 3.6), (50, 73, 4.2), (69, 74, 3.6)), 0.9)
    return m


def feuille_d_ortie():
    """La feuille d'ortie de Holstein : un écusson aux bords profondément dentés, chargé d'un écusson du champ, et ses trois clous."""
    m = Meuble()
    contour = []
    # Les dents se suivent sur le tour d'un écusson.
    tour = courbe([(14, 14, 0), (50, 12, 0), (86, 14, 0), (84, 48, 0), (70, 80, 0), (50, 104, 0), (30, 80, 0), (16, 48, 0), (14, 14, 0)], 0.5)
    n = 18
    pas = np.linspace(0, len(tour) - 1, 2 * n + 1).astype(int)
    for i in pas[:-1]:
        x, y = tour[i][:2]
        dent = 13.0 if len(contour) % 2 == 0 else -4.0
        a = math.atan2(y - 48, x - 50)
        contour.append((x + math.cos(a) * dent, y + math.sin(a) * dent))
    m.poser(m.plein(contour), 0)
    m.creuser(m.plein([(33, 30), (67, 30), (66, 48), (59, 64), (50, 74), (41, 64), (34, 48)]))
    for a, x, y in ((-140, 26, 24), (-40, 74, 24), (90, 50, 90)):
        b = math.radians(a)
        m.ligne((x - math.cos(b) * 5, y - math.sin(b) * 5), (x + math.cos(b) * 9, y + math.sin(b) * 9), r=1.1, r1=0.5)
        m.encrer(m.rond(x - math.cos(b) * 5, y - math.sin(b) * 5, 2.0))
    return m


def arbre_arrache():
    m = Meuble()
    for x1, y1, r, c in ((24, 112, 3.4, 0.2), (36, 119, 3.4, 0.12), (50, 121, 3.4, 0.0), (64, 119, 3.4, -0.12), (76, 112, 3.4, -0.2)):
        m.poser(m.pointe(50 + (x1 - 50) * 0.12, 92, x1, y1, r, c), 0)
    m.poser(m.membre((50, 58, 5.0), (50, 76, 5.2), (50, 90, 6.4), (50, 96, 7.0)), 0)
    for x, y in ((28, 52), (72, 52), (34, 34), (66, 34)):
        m.poser(m.membre((50, 72, 3.2), ((50 + x) / 2, y + 12, 2.6), (x, y, 1.8)), 0)
    m.ligne((47.5, 74), (47, 92), r=0.5)
    m.ligne((52, 80), (53, 96), r=0.5)
    feuilles = [(50, 6, -90), (34, 10, -125), (66, 10, -55), (20, 20, -150), (80, 20, -30), (10, 34, 180), (90, 34, 0), (9, 50, 170), (91, 50, 10), (18, 64, 140), (82, 64, 40), (33, 68, 110), (67, 68, 70),
                (50, 22, -90), (36, 26, -130), (64, 26, -50), (24, 38, 175), (76, 38, 5), (26, 53, 150), (74, 53, 30), (41, 58, 115), (59, 58, 65), (50, 38, -90), (39, 43, 180), (61, 43, 0), (50, 50, 90)]
    for x, y, a in feuilles:
        b = math.radians(a)
        u, v = math.cos(b), math.sin(b)
        m.poser(m.membre((x - u * 7, y - v * 7, 1.6), (x - u * 1, y - v * 1, 5.8), (x + u * 5, y + v * 5, 3.8), (x + u * 9.6, y + v * 9.6, 0.4)), 0.8)
        m.ligne((x - u * 6, y - v * 6), (x + u * 5, y + v * 5), r=0.5)
    return m


def coeur():
    m = Meuble()
    m.poser(m.plein([(50, 100), (22, 64), (12, 38), (24, 18), (42, 20), (50, 34), (58, 20), (76, 18), (88, 38), (78, 64)], True), 0)
    return m


# ---------- Ce que font les hommes ----------

def chateau():
    """Un château de trois tours, celle du milieu plus haute ; sa porte et ses fenêtres sont du second émail."""
    m = Meuble()
    def bloc(x0, y0, x1, y1):
        return m.plein([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    def tour(x0, x1, haut, bas, merlons):
        larg = (x1 - x0 + 8) / (2 * merlons - 1)
        dents = [bloc(x0 - 4 + 2 * i * larg, haut, x0 - 4 + (2 * i + 1) * larg, haut + 9) for i in range(merlons)]
        m.poser(bloc(x0, haut + 14, x1, bas), 1.0)
        m.poser(m.union(bloc(x0 - 4, haut + 8, x1 + 4, haut + 16), *dents), 1.0)
    def rangs(x0, x1, y0, y1, pas=7.0):
        y, k = y0, 0
        while y < y1 - 1:
            m.ligne((x0 + 1.4, y), (x1 - 1.4, y), r=0.42)
            for i in range(int((x1 - x0) / 9) + 1):
                x = x0 + 4 + 9 * i + (4.5 if k % 2 else 0)
                if x < x1 - 2:
                    m.ligne((x, y), (x, min(y + pas, y1)), r=0.36)
            y, k = y + pas, k + 1
    tour(37, 63, 2, 84, 4)
    rangs(37, 63, 24, 84)
    for a, b in ((8, 32), (68, 92)):
        tour(a, b, 32, 90, 3)
        rangs(a, b, 54, 90)
    merlons = [bloc(4 + 2 * i * 92 / 17, 74, 4 + (2 * i + 1) * 92 / 17, 84) for i in range(9)]
    m.poser(m.union(bloc(4, 82, 96, 118), *merlons), 1.0)
    rangs(4, 96, 90, 118)
    def baie(x, y, demi, haut):
        return m.union(bloc(x - demi, y - haut + demi, x + demi, y), m.rond(x, y - haut + demi, demi))
    m.poser(baie(50, 118.5, 10, 28), 1.2, second=True)
    for x, y in ((20, 72), (80, 72), (50, 48)):
        m.poser(baie(x, y, 4.4, 15), 1.0, second=True)
    m.poser(baie(50, 69, 3.6, 12), 1.0, second=True)
    return m


def clef(m, angle, milieu=(50, 58)):
    """Une clef : son anneau en bas, son panneton en haut et au-dehors ; `angle` : son penchant, positif vers la droite."""
    a = math.radians(angle)
    s = 1 if angle >= 0 else -1
    def q(u, v):
        return milieu[0] + s * u * math.cos(a) - v * math.sin(a) * 1.0, milieu[1] + s * u * math.sin(a) + v * math.cos(a)
    tige = m.membre((*q(0, -54), 3.1), (*q(0, 0), 3.1), (*q(0, 34), 3.1))
    panneton = m.plein([q(1, -56), q(23, -56), q(23, -30), q(1, -30)])
    for t in (m.plein([q(7, -60), q(11, -60), q(11, -47), q(7, -47)]), m.plein([q(15, -50), q(27, -50), q(27, -45.4), q(15, -45.4)]), m.plein([q(7, -26), q(11, -26), q(11, -39), q(7, -39)]), m.plein([q(15, -40.6), q(27, -40.6), q(27, -36), q(15, -36)])):
        panneton = m.moins(panneton, t)
    anneau = m.union(*[m.moins(m.rond(*q(u, v), 9.6), m.rond(*q(u, v), 4.7)) for u, v in ((-9, 42), (9, 42), (0, 54))])
    return m.union(m.moins(tige, m.union(*[m.rond(*q(u, v), 4.7) for u, v in ((-9, 42), (9, 42), (0, 54))])), panneton, anneau, m.membre((*q(-5, 30), 2.8), (*q(5, 30), 2.8)), m.membre((*q(-4.4, -22), 2.0), (*q(4.4, -22), 2.0)))


def clefs_en_sautoir():
    """Deux clefs croisées, la seconde sous la première et du second émail, liées d'un cordon."""
    m = Meuble()
    m.poser(clef(m, 38), 0, second=True)
    m.poser(clef(m, -38), 1.3)
    m.poser(m.membre((44, 74, 1.6), (40, 88, 1.4), (47, 96, 1.4), (53, 96, 1.4), (60, 88, 1.4), (56, 74, 1.6)), 0.8)
    return m


def couronne():
    """Une couronne ouverte : son cercle gemmé, trois fleurons, deux perles."""
    m = Meuble()
    def q(x, y):                               # le cercle se cambre
        return x, y - 7 * (1 - ((x - 50) / 46) ** 2) * -1
    for x, h, k in ((50, 50, 1.15), (11, 42, 0.95), (89, 42, 0.95)):
        b = q(x, 62)[1]
        for dx, dy, r in ((0, -h, 6.4), (-7.0, -h * 0.72, 5.0), (7.0, -h * 0.72, 5.0)):
            m.poser(m.rond(x + dx * k, b + dy + 4, r * k), 0)
        m.poser(m.plein([(x - 6 * k, b), (x - 2.6 * k, b - h * 0.8), (x + 2.6 * k, b - h * 0.8), (x + 6 * k, b)]), 0)
    for x in (30.5, 69.5):
        b = q(x, 62)[1]
        m.poser(m.union(m.plein([(x - 6, b), (x, b - 24), (x + 6, b)]), m.rond(x, b - 26, 4.8)), 0)
    m.poser(m.union(m.membre(*[(x, q(x, 66)[1], 5.6) for x in (6, 28, 50, 72, 94)])), 1.0)
    m.ligne(*[q(x, 62.4) for x in (4, 28, 50, 72, 96)], r=0.5)
    m.ligne(*[q(x, 69.6) for x in (4, 28, 50, 72, 96)], r=0.5)
    for x in (18, 34, 50, 66, 82):
        m.encrer(m.rond(*q(x, 66), 2.4 if x % 32 else 2.0, 1.7))
    return m


def roue(rais=6):
    m = Meuble()
    for i in range(rais):
        a = math.pi / 2 + 2 * math.pi * i / rais
        u, v = math.cos(a), math.sin(a)
        m.poser(m.membre((50 + u * 8, 60 + v * 8, 4.0), (50 + u * 20, 60 + v * 20, 3.0), (50 + u * 27, 60 + v * 27, 4.4), (50 + u * 33, 60 + v * 33, 3.2), (50 + u * 41, 60 + v * 41, 4.6)), 0)
        m.ligne((50 + u * 24 - v * 4, 60 + v * 24 + u * 4), (50 + u * 24 + v * 4, 60 + v * 24 - u * 4), r=0.5)
    m.poser(m.moins(m.rond(50, 60, 49), m.rond(50, 60, 37.5)), 0.9)
    for r in (45.4, 41.0):
        m.encrer(m.moins(m.rond(50, 60, r), m.rond(50, 60, r - 0.8)))
    for i in range(2 * rais):
        a = math.pi / 2 + math.pi * (i + 0.5) / rais
        m.encrer(m.rond(50 + math.cos(a) * 43, 60 + math.sin(a) * 43, 1.2))
    m.poser(m.moins(m.rond(50, 60, 12.5), m.rond(50, 60, 4.6)), 0.9)
    m.encrer(m.moins(m.rond(50, 60, 9.4), m.rond(50, 60, 8.6)))
    return m


def perron():
    """Le perron de Liège : une colonne sur ses degrés, sa pomme de pin et sa croix."""
    m = Meuble()
    def bloc(x0, y0, x1, y1):
        return m.plein([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    m.poser(bloc(12, 108, 88, 118), 0)
    m.poser(bloc(22, 99, 78, 108), 0.9)
    m.poser(bloc(32, 90, 68, 99), 0.9)
    m.poser(m.membre((50, 88, 6.4), (50, 66, 5.4), (50, 44, 5.0)), 0.9)
    for y in (84, 48):
        m.poser(m.membre((41, y, 2.8), (59, y, 2.8)), 0.9)
    m.poser(m.membre((40, 40, 3.2), (50, 41, 3.6), (60, 40, 3.2)), 0.9)
    m.poser(m.plein([(50, 14), (59, 23), (60, 33), (50, 39), (40, 33), (41, 23)], True), 0.9)
    for t in ((43, 20, 56, 36), (41, 27, 50, 38), (57, 20, 44, 36), (59, 27, 50, 38)):
        m.ligne(t[:2], t[2:], r=0.45)
    m.poser(m.union(bloc(48, -3, 52, 16), bloc(41.5, 2, 58.5, 6)), 0.9)
    m.ligne((47, 80), (47, 52), r=0.5)
    return m


def char():
    """Le char des Carrare, vu de dessus : son timon, son bâti et ses quatre roues."""
    m = Meuble()
    m.poser(m.membre((50, 4, 3.2), (50, 60, 3.6), (50, 116, 3.2)), 0)
    m.poser(m.union(m.membre((30, 13, 2.4), (50, 9, 3.2), (70, 13, 2.4)), m.membre((30, 13, 2.0), (27, 19, 1.4)), m.membre((70, 13, 2.0), (73, 19, 1.4))), 0.9)
    for y in (46, 92):
        m.poser(m.membre((16, y, 3.2), (50, y, 3.6), (84, y, 3.2)), 0.9)
    for x in (33, 67):
        m.poser(m.membre((x, 36, 2.8), (x, 69, 2.8), (x, 102, 2.8)), 0.9)
    for y in (58, 69, 80):
        m.poser(m.membre((33, y, 2.0), (67, y, 2.0)), 0.8)
    for x in (14, 86):
        for y in (46, 92):
            for a in range(0, 180, 45):
                b = math.radians(a)
                m.poser(m.membre((x - math.cos(b) * 10, y - math.sin(b) * 14, 1.4), (x + math.cos(b) * 10, y + math.sin(b) * 14, 1.4)), 0)
            m.poser(m.moins(m.rond(x, y, 13.4, 19), m.rond(x, y, 8.8, 14.0)), 0.9)
            m.poser(m.rond(x, y, 4.0, 5.0), 0.8)
    return m


# ---------- Les figures ----------

def croix_de_jerusalem():
    """Une croix potencée, cantonnée de quatre croisettes."""
    m = Meuble()
    def croix(x, y, l, e, p):
        formes = [m.plein([(x - e, y - l), (x + e, y - l), (x + e, y + l), (x - e, y + l)]), m.plein([(x - l, y - e), (x + l, y - e), (x + l, y + e), (x - l, y + e)])]
        if p:
            for a, b in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                cx, cy, dx, dy = x + a * (l - e), y + b * (l - e), (p if b else e), (p if a else e)
                formes.append(m.plein([(cx - dx, cy - dy), (cx + dx, cy - dy), (cx + dx, cy + dy), (cx - dx, cy + dy)]))
        return m.union(*formes)
    m.poser(croix(50, 60, 49, 5.4, 18), 0)
    for x in (24, 76):
        for y in (34, 86):
            m.poser(croix(x, y, 11.5, 3.4, 0), 0)
    return m


def rais_d_escarboucle():
    """Huit rais fleuronnés, d'un bord à l'autre du champ, sur un écusson du second émail."""
    m = Meuble()
    cx, cy = 50, 52
    for a, l in ((-90, 42), (-45, 47), (0, 40), (45, 46), (90, 54), (135, 46), (180, 40), (225, 47)):
        b = math.radians(a)
        u, v = math.cos(b), math.sin(b)
        def q(d, e):
            return cx + u * d - v * e, cy + v * d + u * e
        m.poser(m.union(m.membre((*q(6, 0), 2.6), (*q(l * 0.6, 0), 2.2), (*q(l - 9, 0), 2.4)), m.membre((*q(l * 0.52, -4.6), 1.8), (*q(l * 0.52, 4.6), 1.8)),
                        m.plein([q(l - 12, 0), q(l - 5, -3.6), q(l, 0), q(l - 5, 3.6)], True), m.membre((*q(l - 11, 0), 1.8), (*q(l - 7, -6), 2.4), (*q(l - 11.6, -8.6), 1.2)), m.membre((*q(l - 11, 0), 1.8), (*q(l - 7, 6), 2.4), (*q(l - 11.6, 8.6), 1.2))), 0)
    m.poser(m.plein([(38, 38), (62, 38), (62, 52), (58, 62), (50, 69), (42, 62), (38, 52)]), 1.0, second=True)
    m.poser(m.rond(50, 51, 4.6), 0.8)
    return m


def chaines_de_navarre():
    """Des chaînes en orle, en croix et en sautoir, jointes par une émeraude."""
    m = Meuble()
    cx, cy = 50, 56
    x0, x1, y0, y1 = 13, 87, 14, 98
    def chaine(a, b):
        l = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(2, int(round(l / 10.5)))
        u, v = (b[0] - a[0]) / l, (b[1] - a[1]) / l
        for i in range(n):
            t0, t1 = l * i / n - 1.6, l * (i + 1) / n + 1.6
            c, d = (a[0] + u * t0, a[1] + v * t0), (a[0] + u * t1, a[1] + v * t1)
            m.poser(m.moins(m.membre((*c, 3.7), (*d, 3.7)), m.membre((c[0] + u * 0.8, c[1] + v * 0.8, 1.45), (d[0] - u * 0.8, d[1] - v * 0.8, 1.45))), 0.7)
    coins = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for a in (*coins, (cx, y0), (cx, y1), (x0, cy), (x1, cy)):
        chaine((cx, cy), a)
    for a, b in zip(coins, coins[1:] + coins[:1]):
        milieu = ((a[0] + b[0]) / 2 if a[1] == b[1] else a[0], cy if a[0] == b[0] else a[1])
        chaine(a, milieu)
        chaine(milieu, b)
    m.poser(m.rond(cx, cy, 8.4), 1.0)
    m.poser(m.rond(cx, cy, 5.4), 0.7, second=True)
    return m


def croix_aux_betas():
    """La croix des Paléologues, cantonnée de quatre B adossés."""
    m = Meuble()
    m.poser(m.union(m.plein([(42.5, -4), (57.5, -4), (57.5, 124), (42.5, 124)]), m.plein([(-14, 45), (114, 45), (114, 60), (-14, 60)])), 0)
    for s in (-1, 1):
        X = (lambda x: x) if s < 0 else (lambda x: 100 - x)
        for y in (11, 68):
            k = 0.9 if y == 11 else 0.86
            b = m.membre((X(33), y, 2.4), (X(33), y + 28 * k, 2.4))
            for v in (7, 21):
                b = m.union(b, m.membre((X(33), y + (v - 7) * k, 2.4), (X(22), y + (v - 7) * k, 2.6), (X(15.6), y + v * k, 3.0), (X(22), y + (v + 7) * k, 2.6), (X(33), y + (v + 7) * k, 2.4)))
            m.poser(b, 0)
    return m


def crancelin():
    """Le crancelin de Saxe : une couronne de rue, en bande, d'un bord à l'autre du champ."""
    m = Meuble()
    axe = courbe([(-14, 6, 0), (20, 16, 0), (54, 42, 0), (82, 78, 0), (100, 124, 0)], 0.5)
    n = 11
    for i in range(n):
        j = int((i + 0.5) / n * (len(axe) - 1))
        x, y = axe[j][:2]
        dx, dy = axe[min(j + 4, len(axe) - 1)][:2] - axe[max(j - 4, 0)][:2]
        l = math.hypot(dx, dy)
        u, v = dx / l, dy / l
        nx, ny = v, -u                          # vers le chef senestre
        def q(d, e):
            return x + nx * d + u * e, y + ny * d + v * e
        if i % 2 == 0:
            m.poser(m.union(m.plein([q(0, -3.4), q(12, -2.0), q(12, 2.0), q(0, 3.4)]), m.rond(*q(17, 0), 4.6), m.rond(*q(12, -5.4), 4.0), m.rond(*q(12, 5.4), 4.0)), 0)
            m.ligne(q(2, 0), q(16, 0), r=0.5)
        else:
            m.poser(m.union(m.plein([q(0, -2.4), q(8, -1.2), q(8, 1.2), q(0, 2.4)]), m.rond(*q(9.4, 0), 2.8)), 0)
    m.poser(m.membre(*[(x, y, 5.2) for x, y, _ in axe[::12]]), 1.0)
    m.ligne(*[(p[0], p[1]) for p in axe[::20]], r=0.5)
    return m


def trescheur():
    """Le double trescheur d'Écosse, fleuronné et contre-fleuronné, le long de l'écu."""
    m = Meuble()
    epaule = 120 - 100 * math.sqrt(0.75)
    def tour(d, n=200):
        """Le bord de l'écu, `d` plus en dedans, compté de coin en coin."""
        r = 100 - d
        fin = math.acos(50 / r) if r > 50 else 0
        droite = [(r * math.cos(t), epaule + r * math.sin(t)) for t in np.linspace(0, fin, n)]
        return [(d, d), (100 - d, d), (100 - d, epaule), *droite, *[(100 - x, y) for x, y in reversed(droite)], (d, epaule)]
    fleurs = []
    ligne = np.array(tour(12.5) + [tour(12.5)[0]])
    pas = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(ligne, axis=0).T))])
    n = 16
    for i in range(n):
        s = (i + 0.5) / n * pas[-1]
        j = min(int(np.searchsorted(pas, s)), len(ligne) - 1)
        a, b = ligne[j - 1], ligne[j]
        t = (s - pas[j - 1]) / max(1e-6, pas[j] - pas[j - 1])
        x, y = a + (b - a) * t
        u, v = (b - a) / max(1e-6, math.hypot(*(b - a)))
        for sens in ((-1, 1)):
            nx, ny = -v * sens, u * sens
            def q(d, e):
                return x + nx * d + u * e, y + ny * d + v * e
            fleurs.append(m.union(m.plein([q(2, -1.4), q(5, -2.0), q(9.6, 0), q(5, 2.0), q(2, 1.4)]), m.membre((*q(3, 0), 1.2), (*q(6, -3.4), 1.2), (*q(4.0, -5.0), 0.6)), m.membre((*q(3, 0), 1.2), (*q(6, 3.4), 1.2), (*q(4.0, 5.0), 0.6))))
    m.poser(m.union(*fleurs), 0)
    for d in (9.6, 14.2):
        m.poser(m.moins(m.plein(tour(d)), m.plein(tour(d + 1.9))), 0.6)
    return m


def quinas():
    """Les cinq écussons du Portugal, en croix, chargés chacun de cinq besants ; ceux des flancs tournent leur pointe vers le milieu."""
    m = Meuble()
    for x, y, a in ((50, 14, 0), (50, 60, 0), (50, 106, 0), (12, 60, -90), (88, 60, 90)):
        b = math.radians(a)
        def q(u, v):
            return x + u * math.cos(b) - v * math.sin(b), y + u * math.sin(b) + v * math.cos(b)
        contour = [(-13, -15), (13, -15), (13, 0), (10, 8), (0, 17), (-10, 8), (-13, 0)]
        m.poser(m.plein([q(u, v) for u, v in contour]), 0)
        for u, v in ((-6.6, -8.6), (6.6, -8.6), (0, -1.6), (-5.4, 4.6), (5.4, 4.6)):
            m.poser(m.rond(*q(u, v), 3.0), 0.5, second=True)
    return m


def colonnes_de_gediminas():
    """Les colonnes de Gediminas."""
    m = Meuble()
    def bloc(x0, y0, x1, y1):
        return m.plein([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    e = 11
    m.poser(m.union(bloc(4, 2, 4 + e, 118), bloc(96 - e, 2, 96, 118), bloc(50 - e / 2, 2, 50 + e / 2, 66), bloc(24, 58, 76, 58 + e), bloc(24, 58, 24 + e, 118), bloc(76 - e, 58, 76, 118), bloc(4, 118 - e, 24 + e, 118), bloc(76 - e, 118 - e, 96, 118)), 0)
    return m


def moucheture():
    """Une queue d'hermine et ses trois points."""
    m = Meuble()
    m.poser(m.union(m.rond(50, 22, 7.4), m.rond(33, 36, 7.4), m.rond(67, 36, 7.4)), 0)
    m.poser(m.membre((50, 44, 3.0), (50, 66, 6.4), (50, 88, 8.0), (50, 108, 0.8)), 0)
    for s in (-1, 1):
        m.poser(m.membre((50, 72, 4.0), (50 + s * 9, 90, 5.4), (50 + s * 20, 108, 0.6)), 0)
    return m


def croisette():
    """Une croisette recroisetée, au pied fiché."""
    m = Meuble()
    def bloc(x, y, dx, dy):
        return m.plein([(x - dx, y - dy), (x + dx, y - dy), (x + dx, y + dy), (x - dx, y + dy)])
    m.poser(m.union(bloc(50, 50, 5, 44), bloc(50, 40, 40, 5), bloc(50, 16, 15, 5), bloc(20, 40, 5, 15), bloc(80, 40, 5, 15), m.plein([(45, 90), (55, 90), (50, 116)])), 0)
    return m


# ---------- Tous les meubles ----------

MEUBLES = {
    "lion": lion, "lion_couronne": lambda: lion(couronne=True), "lion_a_queue_fourchue": lambda: lion(couronne=True, fourchue=True),
    "lion_burele": lambda: lion(burele=True), "lion_a_la_hache": lambda: lion(couronne=True, hache=True), "leopard_lionne": lambda: lion(de_face=True),
    "leopard": leopard, "lion_de_saint_marc": lion_de_saint_marc,
    "aigle": aigle, "aigle_couronnee": lambda: aigle(couronne=True), "aigle_bicephale": lambda: aigle(tetes=2), "alerion": lambda: aigle(armee=False), "griffon": griffon,
    "guivre": guivre, "rencontre_de_buffle": rencontre_de_buffle, "bars_adosses": bars_adosses, "demi_ramure": demi_ramure,
    "fleur_de_lis": lis, "lis_epanoui": lambda: lis(True), "feuille_d_ortie": feuille_d_ortie, "arbre_arrache": arbre_arrache, "coeur": coeur,
    "chateau": chateau, "clefs_en_sautoir": clefs_en_sautoir, "couronne": couronne, "roue": roue, "perron": perron, "char": char,
    "croix_de_jerusalem": croix_de_jerusalem, "quinas": quinas, "colonnes_de_gediminas": colonnes_de_gediminas, "moucheture": moucheture, "croisette": croisette,
    "rais_d_escarboucle": rais_d_escarboucle, "chaines_de_navarre": chaines_de_navarre, "croix_aux_betas": croix_aux_betas, "crancelin": crancelin, "trescheur": trescheur,
}
# Ceux-là se tracent dans l'écu entier : leur boîte est la sienne, et ils se posent d'un bord à l'autre.
DE_PLEIN_CHAMP = ("rais_d_escarboucle", "chaines_de_navarre", "croix_aux_betas", "crancelin", "trescheur")

EMAUX = {"or": (217, 174, 74), "argent": (230, 223, 208), "gueules": (150, 40, 31), "azur": (47, 84, 134), "sable": (38, 34, 31), "sinople": (61, 107, 64)}
ESSAIS = (("gueules", "argent", "or"), ("or", "sable", "gueules"), ("azur", "or", "gueules"), ("argent", "gueules", "azur"))


def peindre(case, champ, email, second, cote=300, marge=0.0):
    """Un aperçu : le meuble sur son champ, comme `Blasons` le peint."""
    grand = [np.array(Image.fromarray(p).resize((cote * 2, cote * 2), Image.Resampling.BICUBIC), float) for p in case]
    d = (grand[0] - 128) / 127 * PORTEE
    pas = LARGE / (cote * 2)
    couvre = np.clip(d / pas + 0.5, 0, 1)[..., None]
    cerne = np.clip((d + 1.3) / pas + 0.5, 0, 1)[..., None]
    fond = np.full((*d.shape, 3), EMAUX[champ], float)
    encre = np.array(EMAUX[email], float)
    encre2 = np.array(EMAUX[second], float)
    s = (grand[2] / 255)[..., None]
    couleur = encre * (1 - s) + encre2 * s
    jour = np.clip(d / 4, 0, 1)[..., None]
    couleur = couleur * (0.86 + 0.18 * jour)
    trait = (grand[1] / 255)[..., None]
    sombre = (couleur.mean(-1, keepdims=True) < 60)
    couleur = np.where(sombre, couleur + trait * 62, couleur * (1 - 0.62 * trait))
    image = fond * (1 - cerne) + fond * 0.45 * cerne
    image = image * (1 - couvre) + couleur * couvre
    return Image.fromarray(np.clip(image, 0, 255).astype(np.uint8)).resize((cote, cote), Image.Resampling.LANCZOS)


def apercu(cases, sortie, colonnes=4):
    cote = 300
    lignes = math.ceil(len(cases) / colonnes)
    planche = Image.new("RGB", (colonnes * (cote + 10), lignes * (cote + 56)), (92, 84, 72))
    for i, (nom, case) in enumerate(cases.items()):
        x, y = (i % colonnes) * (cote + 10) + 5, (i // colonnes) * (cote + 56) + 5
        e = ESSAIS[i % len(ESSAIS)]
        grand = peindre(case, *e, cote)
        planche.paste(grand, (x, y))
        for j, petit in enumerate((44, 30, 22)):
            planche.paste(grand.resize((petit, petit), Image.Resampling.LANCZOS), (x + j * 56, y + cote + 3))
        ImageDraw.Draw(planche).text((x + 170, y + cote + 12), nom, fill=(240, 232, 214))
    planche.save(sortie)


def principal():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--apercu", type=Path)
    a.add_argument("--seulement", nargs="*")
    o = a.parse_args()
    noms = o.seulement or list(MEUBLES)
    finis = {nom: MEUBLES[nom]().finir() for nom in noms}
    if o.apercu:
        o.apercu.mkdir(parents=True, exist_ok=True)
        apercu({n: c for n, (c, _) in finis.items()}, o.apercu / ("meubles.png" if not o.seulement else "-".join(noms)[:60] + ".png"), min(4, len(noms)))
    if o.seulement:
        return
    entete = b"FMB1" + struct.pack("<ii", len(finis), COTE)
    for nom, (_, boite) in finis.items():
        mot = nom.encode("ascii")
        if nom in DE_PLEIN_CHAMP:
            boite = (0.0, 0.0, 100.0, 120.0)
        entete += struct.pack("<B", len(mot)) + mot + struct.pack("<4f", *boite)
    corps = np.stack([c for c, _ in finis.values()])
    # Chaque octet s'écrit comme son écart à celui de gauche : les cases sont lisses, et se compressent d'autant mieux.
    ecarts = np.diff(corps.astype(np.int16), axis=-1, prepend=0).astype(np.uint8)
    boule = zlib.compressobj(9, zlib.DEFLATED, -15)
    donnees = entete + boule.compress(ecarts.tobytes()) + boule.flush()
    SORTIE.write_bytes(donnees)
    print(len(finis), "meubles,", len(donnees) // 1024, "Ko")


if __name__ == "__main__":
    principal()
