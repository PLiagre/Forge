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


def lion(couronne=False, fourchue=False):
    m = Meuble()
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
    tete_de_lion(m, 38, 19, 1.06)
    m.ligne((57, 58), (60, 63), (60, 68), r=0.5)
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


MEUBLES = {"lion": lion, "lion_couronne": lambda: lion(couronne=True), "lion_a_queue_fourchue": lambda: lion(couronne=True, fourchue=True)}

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
    couleur = couleur * (1 - 0.62 * (grand[1] / 255)[..., None])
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
