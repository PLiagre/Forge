"""Ce qu'un siège dresse au pied des murs, et ce qu'il en laisse : les échelles, le bélier sous son toit, le trébuchet, la bombarde et
les mantelets, le camp, ses tentes et sa palissade ; la courtine frappée, puis percée, son éboulis et ses gravats, les vantaux du fort,
clos ou brisés.

Même repère que `kit.py` : x vers la droite, y vers la place, z vers le haut. L'assaillant vient des y négatifs : ce qu'il pousse a
son avant de ce côté. Ce qui touche terre descend un peu sous z = 0, le sol n'est jamais plat.
"""

from __future__ import annotations

from itertools import combinations
import math
import random

import numpy as np

import geometrie as g
from details import case
from forteresse import CHEMIN, COURTINE, EPAISSEUR, PASSAGE, PIED, _merlons, _ogive, _talus, paroi
from geometrie import Forme, v3
from jardins import _terre
from rues import _ballot, _caillou, _cousue, _empile, _facette, _fut, _herbe, _noir, _peau, _pendue, _tube, coffre


# ---------- Les gestes communs ----------

# Où, sur la photographie d'un mur, une pierre remplit seule un cadre : son milieu, puis ses demi-côtés, en mètres de texture.
PIERRES = {
    "moellons": ((0.287, 2.160, 0.150, 0.120), (1.107, 0.213, 0.185, 0.140), (1.162, 1.711, 0.280, 0.080), (1.846, 1.848, 0.140, 0.110),
                 (0.273, 1.096, 0.200, 0.090), (2.275, 1.800, 0.200, 0.075), (0.500, 1.447, 0.140, 0.100), (2.480, 1.408, 0.170, 0.100),
                 (2.406, 1.135, 0.140, 0.100), (2.850, 0.773, 0.120, 0.100), (0.375, 0.188, 0.130, 0.085), (0.918, 0.744, 0.110, 0.095),
                 (2.451, 0.266, 0.130, 0.100), (1.660, 1.438, 0.110, 0.120), (1.719, 1.184, 0.160, 0.085), (2.441, 0.754, 0.190, 0.075),
                 (0.840, 2.717, 0.190, 0.080)),
    "rempart": ((1.895, 1.242, 0.115, 0.075), (2.461, 1.652, 0.160, 0.100), (0.834, 0.750, 0.145, 0.080),
                (1.104, 2.180, 0.180, 0.065), (1.996, 2.609, 0.135, 0.095), (2.783, 2.262, 0.170, 0.085), (1.742, 0.666, 0.100, 0.065),
                (0.195, 1.193, 0.130, 0.060), (2.000, 0.691, 0.140, 0.085)),
    "pierre_enduite": ((1.080, 2.805, 0.180, 0.042), (1.670, 2.820, 0.125, 0.052), (2.845, 2.500, 0.085, 0.055), (2.780, 2.270, 0.068, 0.090), (0.530, 1.305, 0.110, 0.050), (1.670, 1.335, 0.170, 0.050),
                       (0.640, 1.000, 0.068, 0.058), (1.590, 1.060, 0.090, 0.050), (2.100, 1.045, 0.120, 0.055), (2.400, 1.075, 0.080, 0.055), (2.060, 0.800, 0.068, 0.058), (2.310, 0.775, 0.070, 0.045),
                       (2.530, 0.800, 0.080, 0.062), (1.600, 0.800, 0.200, 0.060), (2.120, 0.365, 0.115, 0.062), (1.310, 0.275, 0.080, 0.050), (0.390, 0.105, 0.125, 0.045), (0.435, 0.755, 0.115, 0.042)),
}


# Des planches grisées ou noircies par la pluie, sur la photographie du bois clair : leurs bornes en long, puis en travers, en mètres.
VIEUX_BOIS = ((0.13, 1.40, 1.420, 1.517), (0.02, 1.02, 1.309, 1.402), (0.50, 1.18, 1.854, 1.945), (0.02, 0.81, 0.897, 0.986), (0.99, 1.97, 1.002, 1.086), (0.98, 1.82, 0.797, 0.881))


def _axes(lacet=0.0, tangage=0.0, roulis=0.0) -> np.ndarray:
    """Les axes, en colonnes, d'une chose qu'on tourne autour de son x, puis de son y, puis de la verticale."""
    (cz, sz), (cy, sy), (cx, sx) = ((math.cos(a), math.sin(a)) for a in (lacet, tangage, roulis))
    return np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1.0]]) @ np.array([[cy, 0, sy], [0, 1.0, 0], [-sy, 0, cy]]) @ np.array([[1.0, 0, 0], [0, cx, -sx], [0, sx, cx]])


def _poser(F, P, ou, axes=None):
    """Pose une forme dessinée autour de l'origine."""
    if axes is not None:
        P.points = [axes @ p for p in P.points]
    F.ajouter(P, ou)


def _une_pierre(P, couche, demi, tirage, essais=1):
    """Donne à toutes les faces d'une pierre l'image d'une seule pierre de la photographie : aucun joint ne la traverse. Une roche sans
    joint se pose à sa taille, n'importe où. `essais` : combien de pierres on regarde avant de prendre la plus grande ; 0, une masse où
    plusieurs pierres tiennent encore dans leur mortier."""
    cu, cv, lu, lv = max((tirage.choice(PIERRES[couche]) for _ in range(essais)), key=lambda q: q[2] * q[3]) if essais and couche in PIERRES else (tirage.uniform(0, 2), tirage.uniform(0, 2), 9.0, 9.0)
    normales, _ = P.normales_des_faces()
    for k, f in enumerate(P.faces):
        axe = int(np.argmax(np.abs(normales[k])))
        # L'image tourne d'une face à l'autre : deux faces voisines ne se répondent pas en miroir de part et d'autre de leur arête.
        a, b, s = ((1, 2, -1), (0, 2, 1), (0, 1, 1))[axe]
        e = min(1.0, lu / demi[a], lv / demi[b])
        P.uvs[k] = [(cu + s * float(P.points[i][a]) * e, cv + s * float(P.points[i][b]) * e) for i in f]


def _pierre_seule(n, demi, graine, couche="moellons", faces="agdhfb", jeu=0.2, biseau=None, variation=None) -> Forme:
    """Une pierre de demi-côtés donnés, autour de l'origine : aucun de ses coins n'est d'équerre."""
    tirage, P = random.Random(graine * 131 + 7), Forme()
    coins = {(i, j, k): v3(*((2 * q - 1) * d * (1 - tirage.uniform(0, jeu)) for q, d in zip((i, j, k), demi))) for i in (0, 1) for j in (0, 1) for k in (0, 1)}
    g.pierre(P, coins, n, graine, couche=couche, biseau=min(demi) * 0.24 if biseau is None else biseau, jeu=0.0, faces=faces, variation=variation)
    _une_pierre(P, couche, demi, tirage)
    return P


def _roc(demi, graine, couche, casses=0, jeu=0.3, variation=None, essais=2) -> Forme:
    """Une pierre brisée, autour de l'origine : un pavé de travers, dont `casses` coins ont sauté ; l'enveloppe convexe de ses points.
    `essais` : voir `_une_pierre`."""
    tirage, P = random.Random(graine * 97 + 13), Forme()
    points = [np.array([s * d * (1 - tirage.uniform(0, jeu)) for s, d in zip(signes, demi)]) for signes in ((a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1))]
    for coin in tirage.sample(range(8), casses):
        c = points[coin].copy()
        points[coin] = c - (1.6 * tirage.uniform(0.25, 0.5) * c[0], 0, 0)
        points += [c - (0, 1.6 * tirage.uniform(0.25, 0.5) * c[1], 0), c - (0, 0, 1.6 * tirage.uniform(0.25, 0.5) * c[2])]
    points, v = np.array(points), tirage.uniform(0.3, 1.0) if variation is None else variation
    for i, j, k in combinations(range(len(points)), 3):
        cotes = (points - points[i]) @ np.cross(points[j] - points[i], points[k] - points[i])
        cotes[[i, j, k]] = 0.0
        if np.all(cotes <= 1e-12) or np.all(cotes >= -1e-12):
            P.plaque([points[q] for q in ((i, j, k) if np.all(cotes <= 1e-12) else (i, k, j))], couche, [(0, 0)] * 3, v, 0.15)
    _une_pierre(P, couche, np.array(demi), tirage, essais)
    return P


def _frette(F, centre, axe, r, large, ep, cotes, graine=0, couche="fer", usure=0.35, chants=True, bombe=False):
    """Un cercle serré autour d'un bois rond ; `bombe`, sans arêtes, pour les petits."""
    c, d = v3(*centre), g.unitaire(v3(*axe))
    e1 = g.unitaire(np.cross(v3(0, 0, 1) if abs(d[2]) < 0.9 else v3(1, 0, 0), d))
    e2, v = np.cross(d, e1), random.Random(graine).random()
    profil = ((-large / 2, r), (0.0, r + ep), (large / 2, r)) if bombe else ((-large / 2, r), (-large / 2, r + ep), (large / 2, r + ep), (large / 2, r))
    tours = [[F.sommet(c + d * s + (e1 * math.cos(q) + e2 * math.sin(q)) * rayon) for q in (2 * math.pi * i / cotes for i in range(cotes))] for s, rayon in profil]
    pas = 2 * math.pi * r / cotes
    for m in (0, 1) if bombe else range(3) if chants else (1,):
        e = large / 2 if bombe else ep if m != 1 else large
        for i in range(cotes):
            j = (i + 1) % cotes
            F.face((tours[m][i], tours[m][j], tours[m + 1][j], tours[m + 1][i]), couche, ((pas * i, 0), (pas * (i + 1), 0), (pas * (i + 1), e), (pas * i, e)), v, usure if m == 1 else 0.6, m == 1)


def _perche(F, axe, rayons, cotes, lame, graine, bouts=(True, True), variation=None, usure=0.2):
    """Une perche pelée et grisée. Le fil d'une seule planche de la photographie la suit : il va et revient d'un tronçon à l'autre, et
    d'un flanc à l'autre, si bien qu'aucun joint ne la coupe. Le nombre de ses pans est pair."""
    debut, tirage = len(F.faces), random.Random(graine * 17 + 3)
    g.tube(F, axe, rayons, cotes, "bois_clair", graine=graine, bouts=bouts, variation=variation, usure=usure)
    u0, u1, v0, v1 = VIEUX_BOIS[lame]
    travers = lambda i: v0 + (v1 - v0) * (1 - abs(1 - 2 * i / cotes))
    depart = tirage.random()
    for k in range(len(axe) - 1):
        long = min(u1 - u0, math.dist(axe[k], axe[k + 1]))
        a = u0 + (u1 - u0 - long) * depart
        ici, la = (a, a + long) if k % 2 == 0 else (a + long, a)
        for i in range(cotes):
            F.uvs[debut + k * cotes + i] = [(ici, travers(i)), (ici, travers(i + 1)), (la, travers(i + 1)), (la, travers(i))]
    for f in range(debut + (len(axe) - 1) * cotes, len(F.faces)):
        q = [2 * math.pi * i / len(F.faces[f]) for i in range(len(F.faces[f]))]
        F.uvs[f] = [((u0 + u1) / 2 + 0.04 * math.cos(a), (v0 + v1) / 2 + 0.04 * math.sin(a)) for a in q]


def _tour_de_corde(F, n, centre, axe, r, tours, graine, gros=0.012, cotes=5):
    """Une corde enroulée serré autour d'un bois, ou de deux : ses tours se lisent à leur renflement. Autour d'un gros bois, ses `cotes` sont
    les siens : moins nombreux, elle y entrerait entre deux arêtes."""
    if n == 2:
        return
    c, d, k = v3(*centre), g.unitaire(v3(*axe)), (2 * tours if n == 0 else 1)
    long = 2 * gros * tours
    _tube(F, [c + d * long * (i / k - 0.5) for i in range(k + 1)], [r + (gros * 1.7 if i % 2 else gros * 0.5) if n == 0 else r + gros for i in range(k + 1)], cotes if n == 0 else 4, "toile",
          graine=graine, bouts=(False, False), variation=0.3, usure=0.3)


# ---------- L'échelle d'assaut ----------

ECHELLE = 9.4   # sa hauteur, debout
BARREAU = 0.31  # d'un barreau au suivant


def echelle(F, n, graine, rapiecee=False):
    """Une échelle d'assaut, debout sur ses deux pieds ferrés : deux perches de frêne, leurs barreaux chevillés, et en haut deux crochets
    de fer tournés vers le mur, en +y. `rapiecee` : une de ses perches s'est rompue et tient par ses éclisses, des bois de fortune
    remplacent les barreaux perdus."""
    tirage = random.Random(graine)
    p = [tirage.uniform(0, 2 * math.pi) for _ in range(8)]

    def axe(cote, z):  # une perche de frêne n'est jamais tout à fait droite
        t, k = z / ECHELLE, 0 if cote < 0 else 4
        return v3(cote * (0.243 - 0.016 * t) + 0.011 * math.sin(4.7 * t + p[k]) + 0.005 * math.sin(12 * t + p[k + 1]),
                  0.022 * math.sin(3.1 * t + p[k + 2]) + 0.008 * math.sin(10 * t + p[k + 3]), z)
    gros = lambda z: 0.043 - 0.009 * z / ECHELLE
    rupture = 4.18
    for cote in (-1, 1):
        rompue = rapiecee and cote < 0
        for q, (bas, haut) in enumerate(((-0.05, rupture + 0.22), (rupture - 0.24, ECHELLE)) if rompue else ((-0.05, ECHELLE),)):
            k = max(1, round((haut - bas) / (1.1, 2.4, 99)[n]))
            zs = [bas + (haut - bas) * i / k for i in range(k + 1)]
            # Rompue, elle est faite de deux morceaux qui se doublent sur un demi-mètre.
            ecart = lambda z: v3(0, (-0.036, 0.036)[q] * math.exp(-((z - rupture) / 0.9) ** 2), 0) if rompue else v3(0, 0, 0)
            noeuds = [1.0 if n or i in (0, k) else tirage.uniform(0.94, 1.07) for i in range(k + 1)]
            _perche(F, [axe(cote, z) + ecart(z) for z in zs], [gros(z) * (1.1 if n == 2 else e) for z, e in zip(zs, noeuds)], (6, 4, 4)[n], (3 if q else 1) if rompue else (0, 1)[cote > 0], graine + 3 * cote + q,
                    bouts=(False, n < 2), variation=((0.30, 0.08)[q] if rompue else 0.12 if cote < 0 else 0.26))
    fortune = {6: "branche", 13: "branche", 22: "latte"} if rapiecee else {21: "rondin"}
    for k in range(1, int(ECHELLE / BARREAU)):
        z, sorte = k * BARREAU, fortune.get(k, "")
        a, b = axe(-1, z + tirage.uniform(-0.014, 0.014)), axe(1, z + tirage.uniform(-0.014, 0.014))
        r, v, lame = tirage.uniform(0.019, 0.0235), tirage.uniform(0.0, 0.55), tirage.choice((0, 1, 1, 2, 3, 4))
        if n == 2:
            u0, _, v0, v1 = VIEUX_BOIS[lame]
            for s in (1, -1):
                F.plaque([(a[0], a[1] - s * 0.012, a[2] - 0.02), (b[0], b[1] - s * 0.012, b[2] - 0.02), (b[0], b[1] - s * 0.012, b[2] + 0.02), (a[0], a[1] - s * 0.012, a[2] + 0.02)][::s], "bois_clair",
                         [(u0, v0), (u0 + 0.5, v0), (u0 + 0.5, v0 + 0.04), (u0, v0 + 0.04)][::s], v)
            continue
        if sorte in ("branche", "latte"):
            # Un bois de fortune, posé devant les perches et lié à elles.
            devant, deborde = v3(0, -0.058, 0), tirage.uniform(0.09, 0.15)
            a, b = a + devant + (-deborde, 0, tirage.uniform(-0.03, 0.03)), b + devant + (tirage.uniform(0.06, 0.13), 0, tirage.uniform(-0.03, 0.03))
            if sorte == "latte":
                g.poutre(F, a, b, 0.080, 0.026, 1, graine + 60 + k, dos=True)
            else:
                _tube(F, [a, (a + b) / 2 + (0, tirage.uniform(-0.012, 0.004), tirage.uniform(-0.02, 0.02)), b] if n == 0 else [a, b], [0.024, 0.027, 0.021] if n == 0 else [0.026, 0.024], (5, 4)[n], "rondins",
                      graine=graine + 60 + k, couche_bout="bois_clair")
            for cote in (-1, 1):
                _tour_de_corde(F, n, axe(cote, z) + (0, -0.026, 0), (cote * 0.25, 0, 1), 0.059, 3, graine + 90 + k + cote, 0.011)
            continue
        d = v3(0.052, 0, 0)
        if sorte:
            _tube(F, [a - d, b + d], [r, r], 4, "rondins", graine=graine + 60 + k, bouts=(n == 0,) * 2, couche_bout="bois_clair", variation=v)
        else:
            _perche(F, [a - d, b + d] if n == 0 else [a, b], [r, r * tirage.uniform(0.85, 1.0)], 4, lame, graine + 60 + k, bouts=(n == 0,) * 2, variation=v, usure=0.25)
        if n == 0 and k % 3 == 1 and (k < 14 or not rapiecee):
            for cote, q in ((-1, a), (1, b)):  # la cheville qui tient le barreau, enfoncée par-devant
                _tube(F, [q + (cote * 0.004, 0.004 - gros(z), 0), q + (cote * 0.006, -0.014 - gros(z), 0.002)], [0.009, 0.008], 3, "poutre", graine=graine + k, bouts=(False, True), variation=0.2)
    if n == 2:
        return
    if rapiecee:
        for s, x in ((-1, -0.052), (1, 0.050)):  # les éclisses de la perche rompue, et leurs trois liens
            c = axe(-1, rupture)
            g.poutre(F, c + (x, 0.004 * s, -0.62 + 0.05 * s), c + (x, -0.004, 0.60 + 0.04 * s), 0.062, 0.024, 1, graine + 120 + s, dehors=(s, 0, 0), dos=True)
        for dz in (-0.46, 0.02, 0.45):
            _tour_de_corde(F, n, axe(-1, rupture + dz), (0, 0.05, 1), 0.071, 3, graine + 130 + int(dz * 10), 0.014)
    for cote in (-1, 1):
        haut = 9.02 + 0.05 * (cote > 0)
        c, r_ = axe(cote, haut), gros(haut)
        chemin = [(0, r_ + 0.004, -0.40), (0, r_ + 0.008, -0.02), (0.002 * cote, r_ + 0.055, 0.115), (0.004 * cote, r_ + 0.15, 0.135), (0.004 * cote, r_ + 0.225, 0.075), (0.002 * cote, r_ + 0.245, -0.03), (0, r_ + 0.235, -0.12)]
        rayons = [0.012, 0.017, 0.018, 0.018, 0.017, 0.013, 0.004]
        garde = range(7) if n == 0 else (0, 1, 3, 5, 6)
        _tube(F, [c + chemin[i] for i in garde], [rayons[i] for i in garde], (4, 3)[n], "fer", graine=graine + 150 + cote, bouts=(True, False), usure=0.4)
        for z in (haut - 0.32, haut - 0.10) if n == 0 else ():
            _frette(F, axe(cote, z) + (0, 0.006, 0), (0, 0, 1), gros(z) + 0.006, 0.040, 0.012, 6, graine + 160, bombe=True)
        if n == 0 and not rapiecee:
            _frette(F, axe(cote, 0.16), (0, 0, 1), gros(0) - 0.001, 0.055, 0.010, 6, graine + 161, bombe=True)


# ---------- Le bélier ----------

DEMI = 3.2                     # la demi-longueur de son toit
PAN = math.radians(49.5)       # la pente de ses pans
EGOUT = 2.08                   # du faîte à l'égout, le long d'un pan
FAITE = 2.80                   # l'arête des madriers ; les peaux la montent à 2,9 m
ENTRAIT = 1.96                 # où passent les entraits
LONGERON = (0.30, 2.07, 0.05)  # les deux bois en long qu'ils portent, où glissent les cordes : écart, hauteur, rayon
TRONC = 1.15                   # l'axe du bélier au repos
FERMES = (-2.92, -1.93, -0.90, 0.0, 0.90, 1.93, 2.92)
RAYON_DE_ROUE = 0.43


def _du_toit(y, s, h=0.0):
    """Le point du toit à `s` mètres du faîte le long d'un pan (négatif, le pan de gauche), `h` au-dessus des madriers. Ce qui passe
    l'égout ou la rive retombe d'aplomb."""
    cote, c, t, a = (1 if s >= 0 else -1), math.cos(PAN), math.sin(PAN), abs(s)
    bord = min(a, EGOUT)
    p = v3(cote * bord * c, y, FAITE - bord * t) + g.unitaire(v3(cote * t * min(1.0, a / 0.08), 0, c)) * h
    if a > EGOUT:
        p = p + v3(cote * 0.03 * min(1.0, (a - EGOUT) / 0.05), 0, EGOUT - a)
    if abs(y) > DEMI:
        p = v3(p[0], math.copysign(DEMI + 0.015 + h, y), p[2] - (abs(y) - DEMI))
    return p


class _Couverture:
    """Ce qui couvre déjà les madriers, au-dessus d'eux : chaque peau et chaque corde se pose sur celles d'avant."""
    PAS = 0.06

    def __init__(self):
        self.h = np.zeros((int(7.6 / self.PAS), int(5.4 / self.PAS)))

    def _rang(self, y, s):
        return int(round((y + 3.8) / self.PAS)), int(round((s + 2.7) / self.PAS))

    def haut(self, y, s, autour):
        (i, j), k = self._rang(y, s), int(math.ceil(autour / self.PAS))
        return float(self.h[max(0, i - k):i + k + 1, max(0, j - k):j + k + 1].max(initial=0.0))

    def couvrir(self, y, s, h):
        i, j = self._rang(y, s)
        if 0 <= i < self.h.shape[0] and 0 <= j < self.h.shape[1]:
            self.h[i, j] = max(self.h[i, j], h)

    def etendre(self, places, ss, hauteurs, sous=0.007):
        """Étend un drap donné par sa grille (les y, les s de ses rangs, ses hauteurs) : ses mailles montent jusqu'à ne plus rien
        toucher, puis il compte à son tour dans ce qui couvre le toit."""
        rangs, colonnes = len(ss) - 1, len(places[0]) - 1

        def points():
            for i in range(rangs):
                for j in range(colonnes):
                    for q in range(9):
                        for r in range(9):
                            a, b = q / 8, r / 8
                            poids = ((i, j, (1 - a) * (1 - b)), (i, j + 1, (1 - a) * b), (i + 1, j, a * (1 - b)), (i + 1, j + 1, a * b))
                            yield poids, sum(places[k][m] * w for k, m, w in poids), sum(ss[k] * w for k, _, w in poids), sum(hauteurs[k][m] * w for k, m, w in poids)
        for _ in range(4):
            manques = {}
            for poids, y, s, h in points():
                manque = self.haut(y, s, 0.05) + sous - h
                if manque > 0:
                    for k, m, w in poids:
                        if w > 0.05:
                            manques[k, m] = max(manques.get((k, m), 0.0), manque)
            for (k, m), de in manques.items():
                hauteurs[k][m] += de
            if not manques:
                break
        for _, y, s, h in list(points()):
            self.couvrir(y, s, h)


def _peau_brute(F, n, toit, nom, y0, haut, bas, large, graine, biais=0.0, envers="peau", teinte=None):
    """Une peau de bœuf jetée sur le toit, le cou à `haut` et la croupe à `bas` mètres du faîte : ses pattes la débordent, ses rangs
    suivent la pente et se brisent au faîte et à l'égout, ce qui en dépasse pend. Mouillée, elle est sombre."""
    tirage = random.Random(graine)
    profil = ((-1.0, 0.20), (-0.80, 0.36), (-0.66, 0.90), (-0.52, 1.0), (-0.36, 0.74), (0.05, 0.66), (0.42, 0.76), (0.62, 1.0), (0.79, 0.93), (1.0, 0.34)) if n == 0 else ((-1.0, 0.30), (-0.58, 1.0), (0.05, 0.70), (0.68, 1.0), (1.0, 0.45))
    ss = [(haut + bas) / 2 + a * (bas - haut) / 2 for a, _ in profil]
    for pli in (0.0, EGOUT, -EGOUT):
        if min(haut, bas) < pli < max(haut, bas):
            ss[min(range(1, len(ss) - 1), key=lambda i: abs(ss[i] - pli))] = pli
    colonnes, v = (4, 2)[n], tirage.uniform(0.04, 0.34) if teinte is None else teinte
    su, sv, p1, p2 = tirage.choice((-1, 1)), tirage.choice((-1, 1)), tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    hauteurs, places = [], []
    for i, ((a, w), s) in enumerate(zip(profil, ss)):
        c, d = y0 + biais * (s - (haut + bas) / 2), large / 2 * w
        gauche, droite = c - d * tirage.uniform(0.92, 1.08), c + d * tirage.uniform(0.92, 1.08)
        ys = [gauche + (droite - gauche) * j / colonnes for j in range(colonnes + 1)]
        for sens in (1, -1):  # une rive passée : la peau s'y plie, sa dernière colonne pend devant
            if ys[-1 if sens > 0 else 0] * sens > DEMI + 0.03:
                bout, autre = ys[-1 if sens > 0 else 0], ys[0 if sens > 0 else -1]
                plat = [autre + (sens * DEMI - autre) * j / (colonnes - 1) for j in range(colonnes)] + [bout]
                ys = plat if sens > 0 else plat[::-1]
        hs = []
        for j, y in enumerate(ys):
            au_bord = i in (0, len(ss) - 1) or j in (0, colonnes)
            epais = 0.010 if au_bord else 0.026 + 0.012 * math.sin(7.0 * s + p1) * math.cos(5.0 * y + p2)
            hs.append(toit.haut(y, s, 0.03) + epais)
        hauteurs.append(hs)
        places.append(ys)
    toit.etendre(places, ss, hauteurs)
    grille = [[_du_toit(y, s, h) for y, h in zip(ys, hs)] for ys, s, hs in zip(places, ss, hauteurs)]
    pend = lambda i, j: max(0.0, abs(ss[i]) - EGOUT, abs(places[i][j]) - DEMI)
    souple = lambda i, j: 0.09 * min(1.0, pend(i, j) / 0.25)
    lieu = lambda quoi, i, j: case(quoi, 0.5 + 0.47 * su * (2 * j / colonnes - 1) * profil[i][1], 0.5 + 0.47 * sv * profil[i][0])
    for sens, quoi in ((1, nom), (-1, envers)):
        ids = {}

        def sommet(i, j):
            if (i, j) not in ids:
                p = grille[i][j]
                ids[i, j] = F.sommet(p if sens > 0 else p - g.unitaire(v3(p[0], 0.0 if abs(places[i][j]) < DEMI else p[1], 0.0)) * 0.006)
            return ids[i, j]
        for i in range(len(ss) - 1):
            for j in range(colonnes):
                coins = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
                if sens < 0 and (n or max(pend(*c) for c in coins) < 0.05):
                    continue  # l'envers ne se voit que de ce qui pend
                a, b, c, d = coins
                for trois in ((a, b, c), (a, c, d)):  # ses deux côtés se plient sur la même diagonale, l'un ne perce pas l'autre
                    trois = trois[::sens if bas > haut else -sens]
                    F.interieur = tuple(souple(*q) for q in trois)
                    F.face([sommet(*q) for q in trois], "couleurs", [lieu(quoi, *q) for q in trois], v, 0.0, True)
    F.interieur = 0.0


def _corde_du_toit(F, n, toit, y0, graine):
    """Une corde jetée par-dessus les peaux, d'un égout à l'autre ; ses bouts repassent sous les madriers."""
    tirage = random.Random(graine)
    k = 10 if n == 0 else 4
    p1 = tirage.uniform(0, 6.3)
    points = []
    for i in range(k + 1):
        s = EGOUT * (2 * i / k - 1)
        y = y0 + 0.05 * math.sin(2.1 * s + p1)
        points.append(_du_toit(y, s, toit.haut(y, s, 0.09) + 0.014))
    for cote, bout in ((-1, points[0]), (1, points[-1])):
        dessous = [bout + (cote * 0.012, 0, -0.075), _du_toit(bout[1] + 0.02, cote * (EGOUT - 0.16), -0.07)]
        points = [*dessous[::-1], *points] if cote < 0 else [*points, *dessous]
    _tube(F, points, [0.014] * len(points), (4, 3)[n], "toile", graine=graine, bouts=(False, False), variation=0.42)


def _roue_pleine(F, n, centre, cote, graine, r=RAYON_DE_ROUE, e=0.12):
    """Une roue de trois madriers joints par deux tasseaux, son moyeu, l'esse qui la retient ; `cote` dit où est le dehors. `r` : son rayon ;
    `e` : son épaisseur."""
    tirage = random.Random(graine)
    c, a0, part = v3(*centre), tirage.uniform(0, 3.1), r / RAYON_DE_ROUE
    k = max(6, round((16, 10, 6)[n] * part))
    # Le plan de la roue : `u` en travers des madriers, `w` le long de leur fil.
    u, w, x = v3(0, math.cos(a0), math.sin(a0)), v3(0, -math.sin(a0), math.cos(a0)), v3(cote, 0, 0)
    if float(np.cross(u, w) @ x) < 0:
        u = -u
    creux = 0.022 if n == 0 else 0.0
    rond = lambda rayon: [(rayon * math.cos(q), rayon * math.sin(q)) for q in (2 * math.pi * (i + 0.5) / k for i in range(k))]
    dans = lambda q, face: c + u * q[0] + w * q[1] + x * (face * e / 2)

    def tranche(poly, d, sens):
        """Ce qui d'un polygone est du côté `sens` de la droite u = d."""
        sortie = []
        for (a, b), (a2, b2) in zip(poly, poly[1:] + poly[:1]):
            if (a - d) * sens >= 0:
                sortie.append((a, b))
            if (a - d) * (a2 - d) < 0:
                t = (d - a) / (a2 - a)
                sortie.append((d, b + (b2 - b) * t))
        return sortie
    face = rond(r - creux)
    joints = (part * (-0.15 + tirage.uniform(-0.02, 0.02)), part * (0.14 + tirage.uniform(-0.02, 0.02)))
    morceaux = [face] if n == 2 else [tranche(face, joints[0], -1), tranche(tranche(face, joints[0], 1), joints[1], -1), tranche(face, joints[1], 1)]
    for m, poly in enumerate(morceaux):
        v, dv = tirage.random(), tirage.uniform(0, 3)
        for cote_, ordre in ((1, poly), (-1, poly[::-1])):
            F.plaque([dans(q, cote_) for q in ordre], "poutre", [(q[0] + m, q[1] + dv) for q in ordre], v, 0.15)
    bord = rond(r)
    for i in range(k):
        j = (i + 1) % k
        demi = 1 - 2 * 0.018 / e if n == 0 else 1.0
        coins = [dans(bord[i], -demi), dans(bord[j], -demi), dans(bord[j], demi), dans(bord[i], demi)]
        pas = 2 * math.pi * r / k
        F.plaque(coins, "fer", [(pas * i, 0), (pas * (i + 1), 0), (pas * (i + 1), e), (pas * i, e)], 0.45, 0.45)
        if n == 0:
            F.plaque([dans(bord[i], demi), dans(bord[j], demi), dans(face[j], 1), dans(face[i], 1)], "poutre", [(pas * i, 0), (pas * (i + 1), 0), (pas * (i + 1), 0.03), (pas * i, 0.03)], 0.4, 0.75)
    if n == 2:
        return
    if n == 0:
        for s in (-0.225, 0.215):
            long = math.sqrt((r - 0.05 * part) ** 2 - (s * part) ** 2)
            g.poutre(F, dans((-long, s * part), 1) + x * 0.018, dans((long, (s + tirage.uniform(-0.02, 0.02)) * part), 1) + x * 0.018, 0.085 * part, 0.036, 1, graine + 5 + int(s * 10), dehors=x, usure=0.3)
    moyeu = [(q, part * m) for q, m in ([(0.5, 0.118), (0.80, 0.112), (1.12, 0.088)] if n == 0 else [(0.5, 0.11), (1.1, 0.09)])]
    _tube(F, [c + x * (e * q) for q, _ in moyeu], [q for _, q in moyeu], (9, 5)[n], "poutre", graine=graine + 7, bouts=(False, True), variation=0.3)
    if n == 0:
        _tube(F, [c + x * (e * 1.1), c + x * (e * 1.75)], [0.050 * part, 0.044 * part], 6, "poutre", graine=graine + 8, bouts=(False, True), variation=0.55)
        g.bloc(F, *sorted((c[0] + cote * e * 1.40, c[0] + cote * e * 1.55)), c[1] - 0.011, c[1] + 0.011, c[2] - 0.085 * part, c[2] + 0.095 * part, 1, graine + 9, couche="fer", faces="agdhfb")


def belier_toit(F, n, graine):
    """La « truie » : deux pans de madriers sur une charpente basse, des peaux de bœuf fraîches contre le feu, des cordes par-dessus,
    quatre roues pleines. Ouverte devant et derrière ; ses hommes la poussent du dedans."""
    tirage = random.Random(graine)
    if n == 2:
        return _belier_de_loin(F, tirage)

    def bois(a, b, l, e, k, dehors=(0, 0, 1), pres=False, **options):
        g.poutre(F, a, b, l, e, n if pres else 1, graine + k, dehors=dehors, dos=True, pas=0.9, **options)
    # Le train : deux longrines sur deux essieux, une traverse à chaque bout.
    for cote in (-1, 1):
        x = cote * 0.98
        bois((x, -2.98, 0.60), (x, 2.98, 0.60), 0.17, 0.20, 1 + cote, pres=True)
        bois((x, -3.02, 1.35), (x, 3.02, 1.35), 0.14, 0.16, 5 + cote)
        for k, y in enumerate((-2.72, -0.95, 0.95, 2.72)):
            bout = k in (0, 3)
            if n == 0 or bout:
                bois((x, y, 0.68), (x, y, 1.30), 0.15, 0.13, 10 + k + 5 * cote, dehors=(0, -1, 0), pres=bout, bouts=(False, False))
            if bout and n == 0:
                sens = 1 if k == 0 else -1
                bois((x, y + sens * 0.07, 0.72), (x, y + sens * 0.66, 1.29), 0.09, 0.07, 20 + k + 5 * cote, dehors=(cote, 0, 0), bouts=(False, False))
        for k, y in enumerate((-1.95, 1.95)):
            _roue_pleine(F, n, (cote * 1.17, y, RAYON_DE_ROUE - 0.012), cote, graine + 30 + k + 5 * cote)
    for k, y in enumerate((-1.95, 1.95)):
        bois((-1.12, y, 0.43), (1.12, y, 0.43), 0.14, 0.14, 45 + k, bouts=(False, False))
    for k, y in enumerate((-2.86, 2.86)):
        bois((-0.90, y, 0.585), (0.90, y, 0.585), 0.13, 0.13, 48 + k, dehors=(0, -1, 0), pres=k == 0, bouts=(False, False))
    # Les chevrons, le faîtage, les entraits où pend le tronc, et les longerons où glissent ses cordes.
    for k, y in enumerate(FERMES):
        bout = k in (0, len(FERMES) - 1)
        if n and not bout and k != 3:
            continue
        for cote in (-1, 1):
            bois(_du_toit(y, cote * 0.05, -0.10), _du_toit(y, cote * (EGOUT - 0.05), -0.10), 0.10, 0.11, 60 + 2 * k + cote, dehors=(cote * math.sin(PAN), 0, math.cos(PAN)), pres=bout, bouts=(False, bout))
    bois((0, -3.05, 2.52), (0, 3.05, 2.52), 0.11, 0.15, 80)
    for k, y in enumerate((-3.02, -0.80, 0.80, 3.02)):
        bois((-0.62, y, ENTRAIT), (0.62, y, ENTRAIT + tirage.uniform(-0.01, 0.01)), 0.12, 0.10, 84 + k, dehors=(0, -1, 0), pres=k in (0, 3))
    ex, ez, er = LONGERON
    for cote in (-1, 1):
        points = [(cote * ex, -3.12, ez), (cote * (ex + 0.008), 0.0, ez - 0.012), (cote * ex, 3.12, ez)] if n == 0 else [(cote * ex, -3.12, ez), (cote * ex, 3.12, ez)]
        _tube(F, points, [er, er * 0.96, er * 0.92][:len(points)], (6, 4)[n], "rondins", graine=graine + 90 + cote)
    # Les madriers, à clin : l'eau et le feu glissent de l'un sur l'autre.
    toit, rangs, penche = _Couverture(), 7 if n == 0 else 3, math.radians(3.5) if n == 0 else 0.0
    pas = EGOUT / rangs
    for cote in (-1, 1):
        for r in range(rangs):
            # Le premier rang s'arrête au faîte : rien n'y perce les peaux.
            s, joint, large = pas * (r + 0.5) + (0.0 if r else 0.022), tirage.uniform(0.35, 1.7) * tirage.choice((-1, 1)), pas + (0.032 if r else 0.0)
            a, b = -DEMI + tirage.uniform(0.0, 0.13), DEMI - tirage.uniform(0.0, 0.13)
            for q, (y0, y1) in enumerate(((a, joint - 0.006), (joint + 0.006, b)) if n == 0 else ((a, b),)):
                s0, s1, leve = s + tirage.uniform(-0.01, 0.01), s + tirage.uniform(-0.01, 0.01), tirage.uniform(-0.004, 0.008) * (r > 0 and n == 0)
                g.planche(F, _du_toit(y0, cote * s0, -0.0225), _du_toit(y1, cote * s1, -0.0225 + leve), large, 0.045, 1, graine + 100 + 40 * (cote > 0) + 2 * r + q,
                          dehors=(cote * math.sin(PAN - penche), 0, math.cos(PAN - penche)), couche="poutre", dos=True, usure=0.25)
                for i in range(int((y1 - y0) / 0.05) + 1):
                    for j in range(9):
                        travers = large * (j / 8 - 0.5)
                        toit.couvrir(y0 + 0.05 * i, cote * (s + travers), max(0.0, leve) + math.sin(penche) * travers)
    # Les peaux : le rang de l'égout d'abord, puis celles qui chevauchent le faîte, en quinconce.
    for k, (nom, y, haut, bas, large, biais) in enumerate((
            ("robe_grise", -2.28, 0.58, 2.40, 1.78, 0.10), ("robe_baie", -0.66, 0.74, 2.30, 1.84, -0.12), ("robe_rousse", 0.98, 0.60, 2.42, 1.74, 0.08), ("robe_pie", 2.42, 0.70, 2.36, 1.70, 0.14),
            ("robe_baie", -2.42, -0.70, -2.42, 1.76, -0.08), ("peau", -0.86, -0.56, -2.26, 1.62, 0.10), ("robe_grise", 0.78, -0.74, -2.38, 1.80, -0.10), ("robe_rousse", 2.40, -0.60, -2.30, 1.72, 0.05),
            ("robe_rousse", -2.72, -1.06, 1.10, 1.50, 0.0), ("robe_pie", -1.46, 1.12, -1.10, 1.62, 0.0), ("robe_baie", 0.04, -1.02, 1.16, 1.68, 0.0), ("cuir", 1.52, 1.06, -1.04, 1.50, 0.0), ("robe_grise", 2.74, -1.08, 1.08, 1.46, 0.0))):
        _peau_brute(F, n, toit, nom, y, haut, bas, large, graine + 200 + k, biais, envers="cuir" if nom == "peau" else "peau")
    for k, y in enumerate((-1.90, 0.62, 2.02)):
        _corde_du_toit(F, n, toit, y, graine + 230 + k)


def _belier_de_loin(F, tirage):
    """La truie vue de loin : ses deux pans couverts des mêmes peaux aux mêmes places, son train et ses roues."""
    faite, egouts = ("robe_rousse", "robe_pie", "robe_baie", "cuir", "robe_grise"), {1: ("robe_grise", "robe_baie", "robe_rousse", "robe_pie"), -1: ("robe_baie", "peau", "robe_grise", "robe_rousse")}
    for cote in (-1, 1):
        for noms, s0, s1 in ((faite, 0.0, 1.05), (egouts[cote], 1.05, 2.26)):
            for i, nom in enumerate(noms):
                y0, y1 = (-DEMI + 2 * DEMI * q / len(noms) for q in (i, i + 1))
                coins = [_du_toit(y0, cote * s0, 0.03), _du_toit(y0, cote * s1, 0.03), _du_toit(y1, cote * s1, 0.03), _du_toit(y1, cote * s0, 0.03)]
                F.plaque(coins[::cote], "couleurs", [case(nom, a, b) for a, b in ((0.08, 0.08), (0.08, 0.92), (0.92, 0.92), (0.92, 0.08))][::cote], tirage.uniform(0.05, 0.3))
        dessous = [_du_toit(-DEMI, cote * 0.0, -0.06), _du_toit(DEMI, cote * 0.0, -0.06), _du_toit(DEMI, cote * EGOUT, -0.06), _du_toit(-DEMI, cote * EGOUT, -0.06)]
        F.plaque(dessous[::cote], "poutre", [(0, 0), (0, 6.4), (2.1, 6.4), (2.1, 0)][::cote], 0.2)
        g.poutre(F, (cote * 0.98, -2.98, 0.60), (cote * 0.98, 2.98, 0.60), 0.17, 0.20, 2, 1, dehors=(0, 0, 1), dos=True)
        for y in (-2.72, 2.72):
            g.poutre(F, (cote * 0.98, y, 0.68), (cote * 0.98, y, 1.45), 0.17, 0.14, 2, 2, dos=True)
        for y in (-1.95, 1.95):
            _roue_pleine(F, 2, (cote * 1.17, y, RAYON_DE_ROUE - 0.012), cote, 30)


def belier_poutre(F, n, graine):
    """Le bélier, dans le repère de son toit : un tronc de chêne cerclé, sa tête de fer, les barres où le tiennent ses hommes, et les
    quatre cordes qui le pendent. Elles serrent les longerons du toit : le tronc va et vient le long d'eux sans s'en détacher."""
    tirage = random.Random(graine)
    axe = lambda y: v3(0.012 * math.sin(0.9 * y + 1.0), y, TRONC + 0.010 * math.sin(1.3 * y))
    rayon = lambda y: 0.222 - 0.0085 * (y + 3.0)
    if n == 2:
        _tube(F, [axe(-3.1), axe(3.6)], [rayon(-3.1), rayon(3.6)], 6, "poutre", graine=graine, bouts=(False, True))
        _tube(F, [v3(0, -3.6, TRONC), v3(0, -3.3, TRONC), v3(0, -3.0, TRONC)], [0.08, 0.25, 0.25], 6, "fer", graine=graine, bouts=(True, True))
        for y in (-1.9, 1.9):
            for cote in (-1, 1):
                g.poutre(F, (cote * 0.24, y, TRONC), (cote * LONGERON[0], y, LONGERON[1]), 0.045, 0.045, 1, 1, dos=True, couche="toile", bouts=(False, False))
        return
    cotes = (11, 7)[n]
    ys = [-3.0 + 6.6 * i / (9, 3)[n] for i in range((9, 3)[n] + 1)]
    _tube(F, [axe(y) for y in ys], [rayon(y) * (1 + (tirage.uniform(-0.04, 0.04) if n == 0 else 0)) for y in ys], cotes, "poutre", graine=graine, bouts=(False, True), couche_bout="bois_clair", variation=0.45)
    # La tête : une coiffe de fer au mufle camus, serrée de deux anneaux, ses quatre pattes clouées le long du tronc.
    debut, devant = len(F.faces), lambda y: v3(axe(max(y, -3.0))[0], y, axe(max(y, -3.0))[2])
    coiffe = [(-2.70, 0.235), (-3.12, 0.244), (-3.40, 0.236), (-3.54, 0.192), (-3.60, 0.112)] if n == 0 else [(-2.70, 0.235), (-3.12, 0.255), (-3.44, 0.225), (-3.60, 0.112)]
    _tube(F, [devant(y) for y, _ in coiffe[::-1]], [r for _, r in coiffe[::-1]], (10, 7)[n], "fer", graine=graine + 1, bouts=(True, False), usure=0.4)
    for y, large, ep in ((-2.75, 0.080, 0.016), (-3.17, 0.115, 0.026)) if n == 0 else ():
        _frette(F, devant(y), (0, 1, 0), 0.238, large, ep, 10, graine + 2)
    for f in range(debut, len(F.faces)):  # le grain du fer forgé, plus fin que celui des ferrures rouillées
        F.uvs[f] = [(2 * a, 2 * b) for a, b in F.uvs[f]]
    if n == 0:
        for k in range(4):
            a = math.pi / 4 + k * math.pi / 2
            d = v3(math.cos(a), 0, math.sin(a))
            p, q = axe(-2.78) + d * (rayon(-2.8) + 0.012), axe(-2.02) + d * (rayon(-2.02) + 0.012)
            g.poutre(F, p, q, 0.075, 0.014, 1, graine + 10 + k, dehors=d, couche="fer", usure=0.4)
            for t in (0.32, 0.64, 0.93):
                _clou(F, p * (1 - t) + q * t + d * 0.007, d, 0.022, 0.018)
        for k, y in enumerate((-1.32, 0.24, 1.44, 3.36)):
            _frette(F, axe(y), (0.01, 1, 0), rayon(y) - 0.004, 0.080, 0.020, cotes, graine + 20 + k)
        for k in range(3):  # les moignons des branches abattues
            y, a = -0.75 + 1.6 * k + tirage.uniform(-0.25, 0.25), tirage.uniform(0, 6.3)
            d = v3(math.cos(a), tirage.uniform(-0.2, 0.2), math.sin(a))
            _tube(F, [axe(y) + d * (rayon(y) - 0.05), axe(y) + d * (rayon(y) + tirage.uniform(0.015, 0.035))], [0.062, 0.038], 6, "poutre", graine=graine + 30 + k, bouts=(False, True), couche_bout="bois_clair", variation=0.4)
    for k, y in enumerate((-1.02, 0.62, 1.10, 2.62) if n == 0 else (-1.02, 1.10, 2.62)):
        z = TRONC + tirage.uniform(-0.03, 0.03)
        _tube(F, [(-0.64 + tirage.uniform(-0.04, 0.04), y + tirage.uniform(-0.03, 0.03), z), (0.64 + tirage.uniform(-0.04, 0.04), y + tirage.uniform(-0.03, 0.03), z)], [0.027, 0.024], (5, 3)[n], "rondins",
              graine=graine + 40 + k, couche_bout="bois_clair", bouts=(n == 0,) * 2)
    ex, ez, er = LONGERON
    gros = 0.021
    for k, y in enumerate((-1.9, 1.9)):
        r = rayon(y) + 0.008 + gros * 0.8
        for q, dy in enumerate((-0.036, 0.036) if n == 0 else (0.0,)):
            # Deux brins côte à côte : chacun serre un longeron, descend, passe sous le tronc et remonte à l'autre.
            c, R = axe(y + dy), er + gros * 0.7
            boucle = [math.pi * t for t in ((-0.30, 0.20, 0.62, 1.0) if n == 0 else (0.0, 0.5, 1.0))]
            points = [v3(-ex + R * math.cos(t), y + dy, ez + R * math.sin(t)) for t in boucle]
            points += [c + v3(r * math.cos(t), 0, r * math.sin(t)) for t in ((math.pi * (1 + i / 4) for i in range(5)) if n == 0 else (math.pi, 1.5 * math.pi, 2 * math.pi))]
            points += [v3(ex - R * math.cos(t), y + dy, ez + R * math.sin(t)) for t in boucle[::-1]]
            _tube(F, points, [gros] * len(points), (4, 3)[n], "toile", graine=graine + 50 + 2 * k + q, bouts=(False, False), variation=0.35 + 0.2 * q, usure=0.2)
        for cote in (-1, 1) if n == 0 else ():
            _tour_de_corde(F, n, (cote * (ex - 0.005), y, ez - 0.16), (cote * 0.08, 0, 1), 0.049, 3, graine + 60 + cote, 0.014)
        if n == 0:  # un cuir garde le bois du frottement des cordes
            T = Forme()
            _frette(T, axe(y), (0.01, 1, 0), rayon(y) - 0.002, 0.24, 0.010, cotes, graine + 70 + k, couche="couleurs", usure=0.2, chants=False)
            T.uvs = [[case("cuir", 0.1 + 0.8 * (u % 1.0), 0.2 + 2.0 * v) for u, v in uv] for uv in T.uvs]
            F.ajouter(T)


def _clou(F, ou, dehors, r, h):
    """La tête forgée d'un gros clou : une pointe de diamant."""
    c, d = v3(*ou), g.unitaire(v3(*dehors))
    e1 = g.unitaire(np.cross(v3(0, 0, 1) if abs(d[2]) < 0.9 else v3(1, 0, 0), d))
    e2 = np.cross(d, e1)
    pied, pointe = [c + e1 * (r * a) + e2 * (r * b) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], c + d * h
    for i in range(4):
        F.plaque([pied[i], pied[(i + 1) % 4], pointe], "fer", [(0, 0), (2 * r, 0), (r, r)], 0.4, 0.6)


# ---------- La courtine percée ----------

# Où s'arrête ce qui reste du mur, du sol au chemin de ronde : le haut de chaque ressaut, puis sa longueur depuis le bord entier, pour le
# parement du dehors et pour celui du dedans. Tout tombe sur la trame des sommets de la courtine entière, qui s'y raccorde au ras.
SOUS_SOL = -2.5 + 13 * 2.5 / 17
PROFILS = {
    1: (((0.45, 3.00), (0.75, 2.85), (1.05, 2.55), (1.35, 2.70), (1.80, 2.25), (2.25, 2.10), (2.55, 1.80), (3.00, 1.95), (3.60, 1.65), (4.20, 1.50), (4.50, 1.65), (5.10, 1.35), (5.70, 1.20), (6.00, 1.35), (6.60, 1.05), (7.20, 0.90)),
        ((0.60, 3.00), (0.90, 2.70), (1.20, 2.85), (1.50, 2.55), (1.95, 2.10), (2.40, 2.25), (2.85, 1.95), (3.30, 2.10), (3.75, 1.65), (4.20, 1.80), (4.95, 1.50), (5.40, 1.20), (6.00, 1.35), (6.30, 1.05), (6.75, 1.35), (7.20, 1.20))),
    -1: (((0.30, 3.00), (0.60, 2.70), (0.90, 2.85), (1.20, 2.40), (1.80, 2.25), (2.10, 2.40), (2.70, 2.10), (3.30, 1.80), (3.60, 1.95), (4.05, 1.65), (4.80, 1.35), (5.25, 1.50), (5.85, 1.20), (6.15, 1.05), (6.45, 1.20), (7.20, 0.90)),
         ((0.45, 2.85), (0.75, 3.00), (1.35, 2.70), (1.80, 2.40), (2.40, 2.25), (2.85, 1.95), (3.15, 2.10), (3.45, 1.95), (4.05, 1.65), (4.80, 1.50), (5.25, 1.65), (5.70, 1.35), (6.00, 1.50), (6.45, 1.20), (6.90, 1.05), (7.20, 1.20))),
}
PEAU = 0.27  # l'épaisseur d'un parement ; entre les deux, le blocage


def _talus_de_loin(z):
    """L'empattement tel que la courtine entière le dessine de loin : trois droites."""
    return float(np.interp(z, (0.0, 1.5, 3.0), (_talus(0.0), _talus(1.5), 0.0))) if z > 0 else _talus(z)


def _bloc_du_mur(F, n, xa, xb, y0, y1, z0, z1, graine, k, couche="rempart", faces="ahb", biseau=0.022, jeu=0.012, tourne=None, variation=None, du_mur=False, clos=""):
    """Une pierre du mur, de xa à xb. `y0` peut suivre l'empattement ; `du_mur` : ses faces du dehors et du dedans portent l'image du mur
    autour d'elle, sinon une seule pierre. `clos` : le côté, « a » ou « f », qui ne se voit que de biais ; un carreau le ferme."""
    P, avance, zm = Forme(), y0 if callable(y0) else lambda z: y0, (z0 + z1) / 2
    c = v3((xa + xb) / 2, (avance(zm) + y1) / 2, zm)
    coins = {(i, j, q): v3((xa, xb)[i], y1 if j else avance((z0, z1)[q]), (z0, z1)[q]) - c for i in (0, 1) for j in (0, 1) for q in (0, 1)}
    g.pierre(P, coins, n, graine + k, couche=couche, biseau=biseau, jeu=jeu, faces=faces, variation=variation)
    if clos:
        # Chaque coin a trois sommets, un par axe : là où s'arrêtent les faces d'à côté, le premier donne x et y, le troisième z.
        j = int(clos == "f")
        fond = [v3(*P.points[3 * (4 * i + 2 * j + q)][:2], P.points[3 * (4 * i + 2 * j + q) + 2][2]) for i, q in ((j, 0), (1 - j, 0), (1 - j, 1), (j, 1))]
        P.plaque(fond, couche, [(p[0], p[2]) for p in fond], P.variations[0], 0.08)
    demi = np.maximum((np.array([coins[1, 1, 1], -coins[0, 0, 0]]).max(0)), 0.02)
    if couche in PIERRES:
        _une_pierre(P, couche, demi, random.Random(graine * 7 + k))
    if du_mur:
        normales, _ = P.normales_des_faces()
        for f, ids in enumerate(P.faces):
            if abs(normales[f][1]) > 0.8:
                P.uvs[f] = [(P.points[i][0] + c[0], P.points[i][2] + c[2]) for i in ids]
    _poser(F, P, c, tourne)


def _bout_du_creneau(F, n, x, sens):
    """La cassure de la dalle d'un créneau : `_merlons` la laisse ouverte à ses bouts, que d'ordinaire un merlon cache, et ses faces s'y
    arrêtent à un biseau du bord. `sens` : +1, elle regarde vers x ; -1, à l'opposé."""
    b = 0.0 if n else 0.02
    coins = [(-0.04, CHEMIN + 0.93), (0.50, CHEMIN + 0.93), (0.50, CHEMIN + 1.01 - b), *(((0.50 - b, CHEMIN + 1.01), (-0.04 + b, CHEMIN + 1.01)) if b else ()), (-0.04, CHEMIN + 1.01 - b)][::sens]
    F.plaque([(x - sens * b, y, z) for y, z in coins], "pierre_taille", coins, 0.5)


def _sous_les_dalles(F, x0, x1):
    """Ce qu'on aperçoit par les joints d'un dallage : du mortier, et non le vide du mur."""
    F.plaque([(x0, 0.36, CHEMIN - 0.06), (x1, 0.36, CHEMIN - 0.06), (x1, EPAISSEUR, CHEMIN - 0.06), (x0, EPAISSEUR, CHEMIN - 0.06)], "pierre_enduite", [(x0, 0.36), (x1, 0.36), (x1, EPAISSEUR), (x0, EPAISSEUR)], 0.3)


def _moities(coins):
    """Coupe un carreau gauche par celle de ses diagonales qui le plie le moins : ses deux moitiés, en rangs de ses coins, et leurs
    normales. D'un seul tenant, il n'aurait qu'une normale, et l'une des deux serait éclairée à l'envers."""
    pts, coupes = [v3(*c) for c in coins], []
    for s in (0, 1):
        moities = ((s, s + 1, s + 2), (s, s + 2, (s + 3) % 4))
        a, b = (np.cross(pts[q] - pts[o], pts[r] - pts[o]) for o, q, r in moities)
        coupes.append((float(a @ b) / max(float(np.linalg.norm(a) * np.linalg.norm(b)), 1e-12), moities, (a, b)))
    return zip(*max(coupes, key=lambda c: c[0])[1:])


def courtine_brisee(F, n, graine, cote=1):
    """Trois mètres de courtine qu'une brèche a déchirés : entiers au bord qui touche le mur debout, ils descendent par ressauts jusqu'à
    moins d'un mètre. Dans l'épaisseur, le blocage de moellons et de mortier entre ses deux parements, et des pierres qui ne tiennent
    plus qu'à moitié. `cote` : +1, entier en x = 0 ; -1, entier en x = 3."""
    tirage = random.Random(graine)
    avant, arriere = ([(SOUS_SOL, COURTINE), *p] for p in PROFILS[cote])
    X = (lambda u: u) if cote > 0 else (lambda u: COURTINE - u)
    talus = _talus if n == 0 else _talus_de_loin
    bout = "d" if cote > 0 else "g"

    def face(points, couche, uv, variation=0.5, usure=0.0):
        """Une face donnée par ses points (longueur depuis le bord entier, y, z), dans le sens que veut l'autre bord."""
        F.plaque([(X(u), y, z) for u, y, z in points][::cote], couche, uv[::cote], variation, usure)

    def bloc(u0, u1, y0, y1, z0, z1, k, faces="ahb", m=n, **options):
        """Une pierre du mur, de la longueur u0 à u1."""
        _bloc_du_mur(F, m, *sorted((X(u0), X(u1))), y0, y1, z0, z1, graine, k, faces=faces.replace("d", bout), **options)
    if n == 2:
        return _courtine_brisee_de_loin(F, face, avant, arriere, graine, cote)

    # Les deux parements : ce qui en reste, rang par rang.
    if n == 0:
        paroi(F, 0, COURTINE, PIED, SOUS_SOL, 1, talus=_talus, large=COURTINE)
        trous, bas = [], SOUS_SOL
        for z, u in avant[1:]:
            if u < COURTINE:
                trous.append((u, COURTINE + 0.1, bas, z) if cote > 0 else (-0.1, COURTINE - u, bas, z))
            bas = z
        paroi(F, 0, COURTINE, SOUS_SOL, CHEMIN, 0, trous=trous, talus=_talus, pas=0.15)
    rangs = lambda profil: [(PIED, *profil[0]), *((a[0], *b) for a, b in zip(profil, profil[1:]))]
    if n:
        for z0, z1, u in rangs(avant):
            zs = [z0, *(z for z in (0.0, 1.5, 3.0) if z0 < z < z1), z1]
            for a, b in zip(zs, zs[1:]):
                face([(0, -talus(a), a), (u, -talus(a), a), (u, -talus(b), b), (0, -talus(b), b)], "rempart", [(X(0), a), (X(u), a), (X(u), b), (X(0), b)])
    for z0, z1, u in rangs(arriere):
        face([(u, EPAISSEUR, z0), (0, EPAISSEUR, z0), (0, EPAISSEUR, z1), (u, EPAISSEUR, z1)], "moellons", [(COURTINE - X(u), z0), (COURTINE - X(0), z0), (COURTINE - X(0), z1), (COURTINE - X(u), z1)])

    # Le bout, sous le premier ressaut, puis le blocage : une nappe qui monte de ressaut en ressaut, d'un parement à l'autre.
    face([(COURTINE, -talus(PIED), PIED), (COURTINE, EPAISSEUR, PIED), (COURTINE, EPAISSEUR, SOUS_SOL), (COURTINE, -talus(SOUS_SOL), SOUS_SOL)], "pierre_enduite",
         [(-talus(PIED), PIED), (EPAISSEUR, PIED), (EPAISSEUR, SOUS_SOL), (-talus(SOUS_SOL), SOUS_SOL)])
    colonnes = 4 if n == 0 else 2
    chemin = lambda profil: [q for a, b in zip(profil, profil[1:]) for q in ((b[1], a[0]), (b[1], b[0]))] + [(0.75, CHEMIN - 0.06)]
    lignes = list(zip(chemin(avant), chemin(arriere)))
    nappe, bord, lumiere = [], (PEAU - 0.05, 0.02) if n == 0 else (PEAU, 0.0), {}
    for i, ((ua, za), (ub, zb)) in enumerate(lignes):
        # De près, la nappe va jusqu'au nu des deux parements, derrière les pierres de leur tranche.
        rang = [(ua - 0.025, -talus(za), za)] if n == 0 else []
        # Un point monte ou descend d'un tiers au plus du ressaut qu'il borde : elle ne se replie pas.
        autre = lignes[i ^ 1] if i < len(lignes) - 1 else lignes[i]
        for j in range(colonnes + 1):
            s = j / colonnes
            libre, haut = math.sin(math.pi * s) if 0 < i < len(lignes) - 1 else 0.0, abs((autre[0][1] - za) * (1 - s) + (autre[1][1] - zb) * s)
            fond = libre * tirage.uniform(0.02, 0.32)
            u = ua + (ub - ua) * s - bord[1] - fond
            rang.append((u, bord[0] + (EPAISSEUR - 2 * bord[0]) * s + libre * tirage.uniform(-0.08, 0.08), za + (zb - za) * s + libre * tirage.uniform(-0.33, 0.33) * min(haut, 0.36)))
            # Plus un creux est profond, plus il est sombre ; mais jamais noir, comme le serait un point pris sous les pierres voisines.
            lumiere[rang[-1]] = 0.95 - fond
        nappe.append(rang + ([(ub - 0.025, EPAISSEUR, zb)] if n == 0 else []))
    colonnes = len(nappe[0]) - 1
    du = tirage.uniform(0, 3)
    for i in range(len(nappe) - 1):
        for j in range(colonnes):
            ou = ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))
            coins = [nappe[a][b] for a, b in ou]
            v = tirage.uniform(0.35, 0.6)
            for moitie, normale in _moities(coins):
                # L'image se pose à plat selon l'axe que la moitié regarde : elle ne s'étire ni ne s'écrase.
                axe = int(np.argmax(np.abs(normale)))
                image = [((y, z), (u, z), (y, u + 1.3))[axe] for u, y, z in (coins[q] for q in moitie)]
                face([coins[q] for q in moitie], "pierre_enduite", [(a + du, b) for a, b in image], v)
                F.creux.update({len(F.points) - 3 + k: lumiere.get(coins[q], 0.85) for k, q in enumerate(moitie[::cote])})
    # Derrière elle, un fond en pente : là où un ressaut avance d'un côté et recule de l'autre, elle se croise, et l'on verrait dans le mur.
    pente = [(z, min(q[0] for rang in nappe for q in rang if abs(q[2] - z) < 0.95) - 0.03) for z in (*(-0.4 + 0.9 * i for i in range(8)), CHEMIN - 0.14)]
    for (z0, u0), (z1, u1) in zip(pente, pente[1:]):
        face([(u0, 0.05, z0), (u0, EPAISSEUR - 0.05, z0), (u1, EPAISSEUR - 0.05, z1), (u1, 0.05, z1)], "pierre_enduite", [(0.05, z0), (EPAISSEUR - 0.05, z0), (EPAISSEUR - 0.05, z1), (0.05, z1)], 0.3)
        F.creux.update({len(F.points) - 4 + k: 0.6 for k in range(4)})
    if n:
        # De loin, la tranche des parements : deux rubans qui suivent leurs ressauts.
        for profil, y0, y1, couche in ((avant, None, PEAU, "rempart"), (arriere, EPAISSEUR - PEAU, EPAISSEUR, "moellons")):
            points = chemin(profil)[:-1]
            for (u, z), (u2, z2) in zip(points, points[1:]):
                a, b = (-talus(z), -talus(z2)) if y0 is None else (y0, y0)
                face([(u, a, z), (u, y1, z), (u2, y1, z2), (u2, b, z2)], couche, [(a, z), (y1, z), (y1, z2 + u - u2), (b, z2 + u - u2)], tirage.uniform(0.4, 0.6))
    else:
        # La tranche des parements : chaque assise finit par sa pierre, l'une plus loin que l'autre ; quelques-unes sont parties.
        k = 0
        for profil, dehors in ((avant, True), (arriere, False)):
            for (z0, _), (z1, u) in zip(profil, profil[1:]):
                bas = max(z0, -0.15)
                while bas < z1 - 0.05:
                    reste = z1 - bas
                    h = reste if reste < 0.27 else min(reste - 0.10, tirage.choice((0.12, 0.16, 0.20, 0.25, 0.31)))
                    long, sort, enfonce = tirage.uniform(0.12, 0.34), tirage.choice((0.0, 0.01, 0.03, 0.05, 0.09)), bas + h < 0.35
                    franche, fond = not enfonce and tirage.random() < 0.3, PEAU + tirage.uniform(-0.05, 0.10)
                    penche = _axes(tirage.uniform(-0.09, 0.09), tirage.uniform(-0.06, 0.06), tirage.uniform(-0.04, 0.04)) if franche or not dehors else _axes(0, tirage.uniform(-0.03, 0.03), 0)
                    if enfonce or bas + h > z1 - 0.01 or tirage.random() > 0.14:
                        if dehors:
                            bloc(u - long, min(u + sort, COURTINE), lambda z: -_talus(z) - (0.030 if franche else 0.010), fond, bas + 0.003, bas + h - 0.003, 200 + k, faces="adhb", jeu=0.022, tourne=penche,
                                 du_mur=not franche, m=1 if enfonce or not franche and k % 5 < 3 else 0, clos="" if enfonce else "f")
                        else:
                            bloc(u - long, min(u + sort, COURTINE), EPAISSEUR - fond, EPAISSEUR + (0.030 if franche else 0.010), bas + 0.003, bas + h - 0.003, 200 + k, couche="moellons", faces="fdhb", jeu=0.022,
                                 tourne=penche, m=0 if k % 4 == 0 and not enfonce else 1, clos="" if enfonce else "a")
                    bas, k = bas + h, k + 1
    # Les moellons du blocage qui saillent, et les pierres descellées qui n'attendent qu'un choc.
    for k in range(22 if n == 0 else 7):
        i, s = 3 + int((len(lignes) - 6) * (k + tirage.random()) / (22 if n == 0 else 7)), tirage.uniform(0.22, 0.78)
        j = min(colonnes - 1, int(s * colonnes))
        c = np.mean([nappe[a][b] for a, b in ((i, j), (i, j + 1), (i + 1, j), (i + 1, j + 1))], 0)
        demi = (tirage.uniform(0.08, 0.13), tirage.uniform(0.09, 0.19), tirage.uniform(0.05, 0.10))
        P = _roc(demi, graine + 400 + k, "pierre_enduite")
        _poser(F, P, (X(c[0] - 0.03), c[1], c[2]), _axes(tirage.uniform(-0.6, 0.6), tirage.uniform(-0.45, 0.45), tirage.uniform(-0.5, 0.5)))
    for k, rang in enumerate((3, 6, 9, 12) if cote > 0 else (2, 5, 8, 11)):
        profil, y = (avant, tirage.uniform(0.02, 0.10)) if k % 2 == 0 else (arriere, EPAISSEUR - tirage.uniform(0.05, 0.12))
        z, u = profil[rang]
        if profil[rang + 1][1] >= u:
            z, u = profil[rang + 1]
        demi = (tirage.uniform(0.16, 0.23), tirage.uniform(0.12, 0.17), tirage.uniform(0.08, 0.12))
        P = _pierre_seule(n, demi, graine + 440 + k, "rempart" if k % 2 == 0 else "moellons", jeu=0.12)
        _poser(F, P, (X(min(u, COURTINE - 0.1) - 0.02), y, z + demi[2] * 0.96), _axes(tirage.uniform(-0.5, 0.5), cote * tirage.uniform(0.05, 0.22), tirage.uniform(-0.08, 0.08)))

    # Le chemin de ronde : une dalle entière, le reste d'une autre qui bascule.
    bloc(0.004, 0.996, 0.35, EPAISSEUR + 0.06, CHEMIN - 0.12, CHEMIN - 0.002, 480, couche="pierre_taille", faces="hfdb", biseau=0.015, jeu=0.004)
    bloc(0.99, 1.38, 1.02, EPAISSEUR + 0.05, CHEMIN - 0.17, CHEMIN - 0.05, 481, couche="pierre_taille", faces="ahfdb", biseau=0.015, jeu=0.05, tourne=_axes(0.06 * cote, 0.09 * cote, 0.05))
    bloc(0.0, 0.93, -0.09, 0.0, CHEMIN - 0.24, CHEMIN - 0.1, 482, couche="pierre_taille", faces="ahbd", biseau=0.03, jeu=0.004)
    if n == 0:
        _sous_les_dalles(F, *sorted((X(0.0), X(0.98))))
    # Le parapet : un demi-merlon debout, l'allège du créneau rompue en gradins.
    fin = 0.78
    _merlons(F, *((0, fin) if cote > 0 else (COURTINE - fin, COURTINE)), CHEMIN, n, graine + 100, depart=0.475 if cote > 0 else 1.5 - fin + 0.475 - 0.55)
    face([(fin, 0.0, CHEMIN - 0.1), (fin, 0.46, CHEMIN - 0.1), (fin, 0.46, CHEMIN + 0.94), (fin, 0.0, CHEMIN + 0.94)], "pierre_enduite", [(0.0, 0.0), (0.46, 0.0), (0.46, 1.04), (0.0, 1.04)])
    if cote > 0:
        _bout_du_creneau(F, n, X(fin), cote)
    for k, (z0, z1, u) in enumerate(((0.0, 0.24, 0.98), (0.24, 0.44, 0.84), (0.44, 0.70, 0.93), (0.70, 0.97, 0.82))):
        coupe = tirage.uniform(0.18, 0.28)
        if n == 0:
            bloc(fin - 0.16, u, -0.016, coupe, CHEMIN + z0 + 0.003, CHEMIN + z1 - 0.003, 500 + 2 * k, faces="adhb", du_mur=k % 2 == 0, clos="f")
            bloc(fin - 0.16, u - tirage.uniform(-0.07, 0.07), coupe + 0.01, 0.476, CHEMIN + z0 + 0.003, CHEMIN + z1 - 0.003, 501 + 2 * k, faces="fdhb", m=1, clos="a")
        else:
            bloc(fin - 0.16, u, -0.016, 0.476, CHEMIN + z0, CHEMIN + z1, 500 + 2 * k, faces="adfh")
    # Le garde-corps : son poteau, ses deux lisses arrachées.
    y, poteau = EPAISSEUR - 0.08, X(0.75)
    g.poutre(F, (poteau, y, CHEMIN), (poteau + 0.02 * cote, y + 0.02, CHEMIN + 1.0), 0.09, 0.09, n, graine + 40, dos=True)
    for k, (z, u, chute) in enumerate(((0.52, 1.36, 0.10), (0.96, 1.12, 0.02))):
        g.poutre(F, (X(0), y, CHEMIN + z), (X(0.75), y, CHEMIN + z), 0.075, 0.06, 1, graine + 41 + k, dos=True, bouts=(False, False), variation=0.4 + 0.2 * k)
        g.bois_rompu(F, (X(0.75), y, CHEMIN + z), (X(u), y + 0.05, CHEMIN + z - chute), 0.075, 0.06, n, graine + 45 + k, eclats=0.16, variation=0.4 + 0.2 * k)


def _courtine_brisee_de_loin(F, face, avant, arriere, graine, cote):
    """La courtine percée vue de loin : cinq marches, et le reste de son parapet."""
    niveaux, z0 = ((0.6, 2.95), (1.65, 2.5), (3.15, 1.98), (4.95, 1.58), (CHEMIN, 1.12)), PIED
    X = (lambda u: u) if cote > 0 else (lambda u: COURTINE - u)
    for k, (z1, u) in enumerate(niveaux):
        a, b = -_talus_de_loin(z0) if z0 > PIED else -_talus(PIED), -_talus_de_loin(z1)
        face([(0, a, z0), (u, a, z0), (u, b, z1), (0, b, z1)], "rempart", [(X(0), z0), (X(u), z0), (X(u), z1), (X(0), z1)])
        face([(u, EPAISSEUR, z0), (0, EPAISSEUR, z0), (0, EPAISSEUR, z1), (u, EPAISSEUR, z1)], "moellons", [(COURTINE - X(u), z0), (COURTINE - X(0), z0), (COURTINE - X(0), z1), (COURTINE - X(u), z1)])
        face([(u, a, z0), (u, EPAISSEUR, z0), (u, EPAISSEUR, z1), (u, b, z1)], "pierre_enduite", [(a, z0), (EPAISSEUR, z0), (EPAISSEUR, z1), (b, z1)])
        dedans = niveaux[k + 1][1] if k + 1 < len(niveaux) else 0.0
        face([(u, b, z1), (u, EPAISSEUR, z1), (dedans, EPAISSEUR, z1), (dedans, b, z1)], "pierre_enduite" if dedans else "pierre_taille", [(b, 0), (EPAISSEUR, 0), (EPAISSEUR, u - dedans), (b, u - dedans)])
        z0 = z1
    g.bloc(F, *((0, 0.7) if cote > 0 else (COURTINE - 0.7, COURTINE)), 0, 0.46, CHEMIN, CHEMIN + 1.6, 2, graine, couche="rempart", faces="agdhf")


# ---------- La courtine frappée ----------

# Ce que les pierres d'une machine font d'un module de courtine. Une plaie du parement : ses assises, de bas en haut (z, z, x, x), sur la
# trame du mur, et sa profondeur. Un choc : son lieu et son rayon. Une fissure : ses points, sa largeur. Le parapet : d'où à où il est
# rompu, puis le haut de ce qui en reste, de x en x.
COUPS = (
    dict(plaies=((((3.30, 3.45, 1.35, 1.80), (3.45, 3.75, 1.05, 2.10), (3.75, 4.05, 0.90, 2.25), (4.05, 4.50, 0.75, 2.40), (4.50, 4.80, 0.90, 2.25), (4.80, 5.10, 1.20, 2.10), (5.10, 5.25, 1.35, 1.65)), 0.36),
                 (((1.50, 1.65, 2.10, 2.55), (1.65, 2.10, 1.95, 2.70), (2.10, 2.25, 2.25, 2.55)), 0.24)),
         chocs=((0.62, 2.35, 0.40), (0.55, 5.75, 0.34), (2.42, 6.15, 0.42)),
         fissures=(((1.52, 5.24), (1.36, 5.80), (1.58, 6.40), (1.42, 7.12), 0.034), ((1.50, 3.32), (1.24, 2.70), (1.36, 1.95), (1.04, 1.15), (1.12, 0.35), 0.036), ((2.40, 1.52), (2.64, 0.95), (2.50, 0.20), 0.024), ((0.76, 4.22), (0.42, 4.02), (0.22, 3.45), 0.022)),
         parapet=(1.025, 1.975, ((1.025, 1.58), (1.33, 1.32), (1.56, 1.10), (1.76, 0.97), (1.975, 0.95)))),
    dict(plaies=((((4.80, 4.95, 1.20, 1.80), (4.95, 5.25, 0.90, 2.10), (5.25, 5.70, 0.75, 2.25), (5.70, 6.15, 0.90, 2.40), (6.15, 6.45, 1.05, 2.25), (6.45, 6.60, 1.35, 1.95)), 0.34),
                 (((1.80, 1.95, 0.90, 1.50), (1.95, 2.40, 0.60, 1.65), (2.40, 2.85, 0.75, 1.80), (2.85, 3.00, 1.05, 1.50)), 0.30)),
         chocs=((2.45, 3.70, 0.44), (0.48, 4.10, 0.36), (2.55, 1.20, 0.34)),
         fissures=(((1.62, 6.58), (1.78, 6.90), (1.66, 7.18), 0.036), ((1.36, 4.82), (1.52, 4.20), (1.28, 3.65), (1.36, 3.02), 0.034), ((1.20, 1.82), (1.40, 1.30), (1.20, 0.75), (1.32, 0.10), 0.030), ((2.24, 5.56), (2.56, 5.25), (2.70, 4.60), 0.022)),
         parapet=(0.90, 2.25, ((0.90, 0.64), (1.12, 0.36), (1.32, 0.16), (1.58, 0.10), (1.86, 0.26), (2.06, 0.58), (2.25, 0.80)))),
)
TRAME = 0.15  # le pas de la grille sculptée d'un mur vu de près


def _plaie(F, n, rangs, fond, graine, mur):
    """Un parement arraché : derrière le trou qu'il laisse, le blocage à nu ; autour, les pierres qui bordent la plaie, l'une plus loin que
    l'autre. `rangs` : ses assises ; `mur(x, z)` : le nu du mur au point donné."""
    tirage = random.Random(graine)
    xs = sorted({x for r in rangs for x in r[2:]})
    zs = sorted({z for r in rangs for z in r[:2]})
    if n == 0:
        xs = [TRAME * i for i in range(round(xs[0] / TRAME), round(xs[-1] / TRAME) + 1)]
        zs = [TRAME * i for i in range(round(zs[0] / TRAME), round(zs[-1] / TRAME) + 1)]
    ouvert = lambda i, j: 0 <= i < len(xs) - 1 and 0 <= j < len(zs) - 1 and any(a < (zs[j] + zs[j + 1]) / 2 < b and c < (xs[i] + xs[i + 1]) / 2 < d for a, b, c, d in rangs)
    cases = [(i, j) for i in range(len(xs) - 1) for j in range(len(zs) - 1) if ouvert(i, j)]
    bord = {(i + a, j + b) for i, j in cases for a in (0, 1) for b in (0, 1) if not all(ouvert(i + a - c, j + b - d) for c in (0, 1) for d in (0, 1))}
    creux, du = {}, tirage.uniform(0, 3)
    for i, j in sorted({(i + a, j + b) for i, j in cases for a in (0, 1) for b in (0, 1)}):
        loin = min(math.dist((xs[i], zs[j]), (xs[a], zs[b])) for a, b in bord)
        creux[i, j] = -_talus(zs[j]) + (tirage.uniform(0.15, 0.23) if n == 0 else 0.19) + min(1.0, loin / 0.45) * (fond - 0.19) + (tirage.uniform(-0.07, 0.07) if n == 0 and loin else 0.0)
    noeud = lambda i, j: (xs[i], creux[i, j], zs[j])
    nu = lambda i, j: (xs[i], mur(xs[i], zs[j]), zs[j])

    def facette(coins, couche, v, lumiere):
        for moitie, normale in _moities(coins):
            axe, trois = int(np.argmax(np.abs(normale))), [coins[q] for q in moitie]
            F.plaque(trois, couche, [((y, z), (x, z), (x, y))[axe] for x, y, z in ((p[0] + du, p[1], p[2]) for p in trois)], v)
            F.creux.update({len(F.points) - 3 + k: lumiere for k in range(3)})
    for i, j in cases:
        facette([noeud(i, j), noeud(i + 1, j), noeud(i + 1, j + 1), noeud(i, j + 1)], "pierre_enduite", tirage.uniform(0.35, 0.65), 1.0 - 0.75 * (creux[i, j] + _talus(zs[j])))
        # La tranche du parement, là où la plaie s'arrête : à gauche, à droite, dessous, dessus.
        for (di, dj), a, b in (((-1, 0), (i, j), (i, j + 1)), ((1, 0), (i + 1, j + 1), (i + 1, j)), ((0, -1), (i + 1, j), (i, j)), ((0, 1), (i, j + 1), (i + 1, j + 1))):
            if not ouvert(i + di, j + dj):
                facette([nu(*a), noeud(*a), noeud(*b), nu(*b)], "pierre_enduite", 0.4, 0.85)
    if n:
        return
    k = 0
    for z0, z1, x0, x1 in rangs:
        for cote, x in ((-1, x0), (1, x1)):
            bas = z0
            while bas < z1 - 0.05:
                h = min(z1 - bas, tirage.choice((0.14, 0.17, 0.22, 0.30)))
                sort, franche = tirage.choice((0.0, 0.03, 0.05, 0.08, 0.13)), tirage.random() < 0.35
                _bloc_du_mur(F, 0 if k % 5 == 0 else 1, *((x - tirage.uniform(0.10, 0.22), x + sort) if cote < 0 else (x - sort, x + tirage.uniform(0.10, 0.22))), lambda z: -_talus(z) - (0.028 if franche else 0.012), -_talus(z0) + tirage.uniform(0.20, 0.27),
                             bas + 0.004, bas + h - 0.004, graine, 20 + k, faces="ahb" + ("d" if cote < 0 else "g"), jeu=0.02, du_mur=not franche, tourne=_axes(0, tirage.uniform(-0.05, 0.05), 0))
                bas, k = bas + h, k + 1
    # Ce que la trame laisse de coins carrés, une pierre le comble.
    for i, j in cases:
        cotes, hauts = [d for d in (-1, 1) if not ouvert(i + d, j)], [d for d in (-1, 1) if not ouvert(i, j + d)]
        if not hauts or tirage.random() > (0.85 if cotes else 0.4):
            continue
        l, h, d = tirage.uniform(0.09, 0.17), tirage.uniform(0.07, 0.13), hauts[0]
        x = (xs[i] if cotes[0] < 0 else xs[i + 1] - l) if cotes else xs[i] + tirage.uniform(-0.05, 0.05)
        z = zs[j] if d < 0 else zs[j + 1] - h
        _bloc_du_mur(F, 1, x, x + l, lambda q: -_talus(q) + tirage.uniform(-0.02, 0.05), -_talus(z) + tirage.uniform(0.22, 0.28), z, z + h, graine, 20 + k, faces="a" + "gd"[(cotes or [-1])[0] < 0] + ("gd"[(cotes or [-1])[0] > 0] if not cotes else "") + ("h" if d < 0 else "b"), jeu=0.02, du_mur=tirage.random() < 0.6,
                     tourne=_axes(0, tirage.uniform(-0.14, 0.14), 0))
        k += 1
    # Les moellons qui saillent du blocage.
    dedans = [q for q in creux if q not in bord]
    for k in range(min(len(dedans), 3 + len(cases) // 9)):
        i, j = tirage.choice(dedans)
        demi = (tirage.uniform(0.09, 0.16), tirage.uniform(0.07, 0.11), tirage.uniform(0.05, 0.10))
        _poser(F, _roc(demi, graine + 60 + k, "pierre_enduite"), (xs[i] + tirage.uniform(-0.05, 0.05), creux[i, j] + 0.01, zs[j]), _axes(tirage.uniform(-0.4, 0.4), tirage.uniform(-0.5, 0.5), tirage.uniform(-0.4, 0.4)))


def _fissure(F, points, large, graine, mur, branches=0):
    """Une fissure du parement : elle va de joint en joint, d'un côté puis de l'autre, large en son départ, un fil à sa pointe. C'est un
    ruban d'ombre couché sur le mur ; de courtes `branches` en partent."""
    tirage, chemin = random.Random(graine), [np.array(points[0], float)]
    for a, b in zip(points, points[1:]):
        a, b = np.array(a, float), np.array(b, float)
        k = max(1, round(math.dist(a, b) / 0.115))
        travers = np.array([-(b - a)[1], (b - a)[0]]) / math.dist(a, b)
        for i in range(1, k + 1):
            chemin.append(a + (b - a) * ((i + tirage.uniform(-0.25, 0.25) * (i < k)) / k) + travers * ((1 if i % 2 else -1) * tirage.uniform(0.004, 0.050) * (i < k)))
    rives = []
    for i, p in enumerate(chemin):
        d = chemin[min(i + 1, len(chemin) - 1)] - chemin[max(i - 1, 0)]
        travers = np.array([-d[1], d[0]]) / max(float(np.linalg.norm(d)), 1e-9) * (large / 2 * (1 - i / (len(chemin) - 1)) ** 0.6 * tirage.uniform(0.45, 1.35) + 0.002)
        rives.append([v3(q[0], mur(*q) - 0.010, q[1]) for q in (p - travers, p + travers)])
    for (a, b), (c, d) in zip(rives, rives[1:]):
        for trois in ((a, b, d), (a, d, c)):
            if np.cross(trois[1] - trois[0], trois[2] - trois[0])[1] > 0:
                trois = trois[::-1]
            F.plaque(trois, "fer", [(0.1 * p[0], 0.1 * p[2]) for p in trois], 0.0)
            F.creux.update({len(F.points) - 3 + k: 0.35 for k in range(3)})
    for k in range(branches):
        i = tirage.randrange(1, max(2, len(chemin) - 2))
        d, a, long = chemin[i + 1] - chemin[i - 1], tirage.choice((-1, 1)) * tirage.uniform(0.6, 1.2), tirage.uniform(0.18, 0.42)
        d = d / float(np.linalg.norm(d)) * long
        _fissure(F, (chemin[i], chemin[i] + (d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a))), large * 0.4, graine + 17 * k + 5, mur)


def courtine_abimee(F, n, graine, sorte=0):
    """Trois mètres de courtine que les pierres d'une machine ont frappés : le parement arraché par plaies où paraît le blocage, des chocs,
    des fissures, le parapet échancré. Le mur tient ; ses deux bouts sont ceux de la courtine entière."""
    coups, tirage = COUPS[sorte], random.Random(graine)
    if n == 2:
        paroi(F, 0, COURTINE, PIED, CHEMIN, 2, talus=_talus)
        for rangs, _ in coups["plaies"]:
            gauche, droite = ([(r[c], (r[0] + r[1]) / 2) for r in rangs] for c in (2, 3))
            contour = [(rangs[0][2], rangs[0][0]), (rangs[0][3], rangs[0][0]), *droite[1:-1:2], (rangs[-1][3], rangs[-1][1]), (rangs[-1][2], rangs[-1][1]), *gauche[-2:0:-2]]
            F.plaque([(x, -_talus_de_loin(z) - 0.025, z) for x, z in contour], "pierre_enduite", contour, 0.35)
    else:
        if n == 0:
            paroi(F, 0, COURTINE, PIED, SOUS_SOL, 1, talus=_talus, large=COURTINE)
        debut, points = len(F.faces), len(F.points)
        trous = [(x0, x1, z0, z1) for rangs, _ in coups["plaies"] for z0, z1, x0, x1 in rangs]
        paroi(F, 0, COURTINE, PIED if n else SOUS_SOL, CHEMIN, n, trous=trous, talus=_talus if n == 0 else _talus_de_loin, pas=TRAME)
        noeud = {(round(F.points[i][0] / TRAME), round(F.points[i][2] / TRAME)): float(F.points[i][1]) for i in range(points, len(F.points)) if F.points[i][2] > -0.01}

        def mur(x, z):
            """Le nu du mur sculpté, entre les sommets de sa trame ; de loin, il est lisse."""
            if n:
                return -_talus_de_loin(z)
            i, j = math.floor(x / TRAME + 1e-6), math.floor(z / TRAME + 1e-6)
            a, b = x / TRAME - i, z / TRAME - j
            coins = [(noeud.get((i + p, j + q)), (a if p else 1 - a) * (b if q else 1 - b)) for p in (0, 1) for q in (0, 1)]
            poids = sum(w for y, w in coins if y is not None)
            return sum(y * w for y, w in coins if y is not None) / poids if poids > 1e-6 else -_talus(z)
        if n == 0:
            # Un choc creuse la pierre en cuvette et la blanchit.
            for x, z, r in coups["chocs"]:
                for i in range(points, len(F.points)):
                    d = math.dist((F.points[i][0], F.points[i][2]), (x, z)) / r
                    if d < 1:
                        F.points[i] = F.points[i] + (0, 0.17 * (1 - d * d) ** 2, 0)
                        noeud[round(F.points[i][0] / TRAME), round(F.points[i][2] / TRAME)] = float(F.points[i][1])
                for f in range(debut, len(F.faces)):
                    m = np.mean([F.points[i] for i in F.faces[f]], 0)
                    d = math.dist((m[0], m[2]), (x, z)) / r
                    if d < 0.95:
                        F.variations[f], F.usures[f] = 0.5 + 0.5 * (1 - d), 0.75 * (1 - d)
                for k in range(3):
                    a, depart, long = 2.1 * k + tirage.uniform(-0.8, 0.8), r * tirage.uniform(0.15, 0.35), r * tirage.uniform(0.6, 1.3)
                    _fissure(F, ((x + depart * math.cos(a), z + depart * math.sin(a)), (x + long * math.cos(a), z + long * math.sin(a))), 0.014, graine + 300 + k, mur)
        for k, (rangs, fond) in enumerate(coups["plaies"]):
            _plaie(F, n, rangs, fond, graine + 40 * k, mur)
        for k, (*points_, large) in enumerate(coups["fissures"]):
            if n == 0 or k < 2:
                long = sum(math.dist(a, b) for a, b in zip(points_, points_[1:]))
                _fissure(F, points_, large * (1.0 if n == 0 else 1.4), graine + 200 + k, mur, branches=min(3, round(long / 0.7)) if n == 0 else 0)
    # Le dedans du mur et le chemin de ronde sont ceux de la courtine entière.
    M = Forme()
    paroi(M, 0, COURTINE, PIED, CHEMIN, max(n, 1), couche="moellons", large=COURTINE)
    F.ajouter(M.tourner(math.pi, "z"), (COURTINE, EPAISSEUR, 0))
    if n < 2:
        for k in range(3):
            _bloc_du_mur(F, n, k + 0.004, k + 0.996, 0.35, EPAISSEUR + 0.06, CHEMIN - 0.12, CHEMIN + tirage.uniform(-0.01, 0.004), graine, 80 + k, couche="pierre_taille", faces="hf", biseau=0.015, jeu=0.004)
        if n == 0:
            _sous_les_dalles(F, 0, COURTINE)
        for x in (0.75, 2.25):
            g.poutre(F, (x, EPAISSEUR - 0.08, CHEMIN), (x, EPAISSEUR - 0.08, CHEMIN + 1.0), 0.09, 0.09, n, graine + 40, dos=True)
        for z in (0.52, 0.96):
            g.poutre(F, (0, EPAISSEUR - 0.08, CHEMIN + z), (COURTINE, EPAISSEUR - 0.08, CHEMIN + z), 0.075, 0.06, n, graine + 41 + int(z * 9), dos=True, bouts=(False, False))
    else:
        F.plaque([(0, 0, CHEMIN), (COURTINE, 0, CHEMIN), (COURTINE, EPAISSEUR, CHEMIN), (0, EPAISSEUR, CHEMIN)], "pierre_taille", [(0, 0), (3, 0), (3, 1.8), (0, 1.8)], 0.5)
    # La corniche, dont un morceau est tombé, puis le parapet rompu : ce qui tient de chaque côté, et ses pierres en gradins.
    x0, x1, reste = coups["parapet"]
    for a, b in ((0.0, x0 + 0.12), (x1 - 0.20, COURTINE)):
        g.bloc(F, a, b, -0.09, 0.0, CHEMIN - 0.24, CHEMIN - 0.1, n, graine + 30, faces="ahbgd", biseau=0.03)
    _merlons(F, 0, x0, CHEMIN, n, graine + 100, depart=0.475)
    _merlons(F, x1, COURTINE, CHEMIN, n, graine + 110, depart=x1 - 1.025)
    for x, sens in ((x0, 1), (x1, -1)):
        coins = [(0.0, CHEMIN - 0.06), (0.46, CHEMIN - 0.06), (0.46, CHEMIN + 0.94), (0.0, CHEMIN + 0.94)][::sens]
        F.plaque([(x, y, z) for y, z in coins], "pierre_enduite", coins, 0.45)
        if n < 2:
            _bout_du_creneau(F, n, x, sens)
    # Les gradins : deux rangs de pierres sur un noyau de mortier, sans lequel le jour passerait par leurs joints. Plus bas le mur est resté lié ;
    # la dernière assise est descellée, et rien ne la cache d'aucun côté.
    hauts = [CHEMIN + 0.95, *(CHEMIN + h for _, h in reste[:-1]), CHEMIN + 0.95]
    for k, ((a, _), (b, _)) in enumerate(zip(reste, reste[1:])):
        gauche, haut, droite = hauts[k:k + 3]
        z, cran, r = CHEMIN - 0.02, 0, random.Random(graine * 3 + k)
        if n:
            g.bloc(F, a, b, -0.004, 0.464, z, haut, n, graine + k, couche="rempart", faces="agdfh")
            continue
        g.bloc(F, a, b, 0.03, 0.435, z, haut - 0.07, 1, graine + k, couche="pierre_enduite", faces="afh" + "g" * (haut > gauche) + "d" * (haut > droite))
        while z < haut - 0.03:
            h = min(haut - z, r.uniform(0.19, 0.30))
            if haut - z - h < 0.10:
                h = haut - z
            coupe, nus = r.uniform(0.18, 0.28), "g" * (z + h > gauche + 0.02) + "d" * (z + h > droite + 0.02)
            for rang, (y0, y1) in enumerate(((-0.012, coupe), (coupe - 0.010, 0.472))):
                xa, xb, m = a - ("g" in nus) * r.uniform(0.0, 0.05), b + ("d" in nus) * r.uniform(0.0, 0.05), 500 + 20 * k + 2 * cran + rang
                if z + h < haut - 0.01:
                    _bloc_du_mur(F, 1, xa, xb, y0, y1, z + 0.003, z + h - 0.003, graine, m, faces="af"[rang] + nus, du_mur=True)
                else:
                    _bloc_du_mur(F, rang, xa, xb, y0 - 0.02 * r.random() * (1 - rang), y1, z + 0.003, z + h - 0.003 - r.uniform(0.0, 0.08) * rang, graine, m, faces="agdhb" if rang == 0 else "fgdhb", jeu=0.02, clos="fa"[rang],
                                 tourne=_axes(r.uniform(-0.10, 0.10), r.uniform(-0.04, 0.04), r.uniform(-0.06, 0.06)))
            z, cran = z + h, cran + 1
    # Ce qui en est tombé sur le chemin de ronde.
    for k in range((9, 3, 0)[n]):
        r = tirage.uniform(0.16, 0.22) if k < 3 else tirage.uniform(0.05, 0.12)
        demi = (r, r * tirage.uniform(0.6, 0.9), r * tirage.uniform(0.5, 0.75))
        _poser(F, _roc(demi, graine + 700 + k, tirage.choice(("rempart", "moellons", "pierre_enduite")), 1 if n == 0 and k < 3 else 0), (tirage.uniform(max(0.25, x0 - 0.3), min(2.75, x1 + 0.3)), tirage.uniform(0.66, 1.45), CHEMIN + demi[2] * 0.75), _axes(tirage.uniform(0, 6.3), tirage.uniform(-0.2, 0.2), tirage.uniform(-0.2, 0.2)))


# ---------- L'escalier de la garnison ----------

ESCALIER = (7.6, 7.2)  # sa course au sol, puis ce qu'il monte
LARGE = 0.575          # sa demi-largeur : rien ne la passe, le mur est là


def escalier(F, n, graine):
    """Un escalier de fortune, dressé contre le dedans du mur : deux limons, des planches sur leurs taquets, trois chevalets de bois brut,
    une lisse basse. Il monte vers +x, et le dessus de ses marches suit la droite du pied au sommet. Le mur est tantôt à sa gauche, tantôt à
    sa droite : ses deux flancs se valent."""
    tirage, (long, haut) = random.Random(graine), ESCALIER
    pente, marches = haut / long, 30
    droite = lambda x, y=0.0, dz=0.0: v3(x, y, pente * x + dz)
    appuis = (2.35, 4.75, 7.22)
    if n == 2:
        for (a, b), sens in (((0.0, -0.26), 1), ((0.0, -0.44), -1)):
            coins = [droite(0.1, -LARGE + 0.02, b if sens < 0 else a), droite(long, -LARGE + 0.02, b if sens < 0 else a), droite(long, LARGE - 0.02, b if sens < 0 else a), droite(0.1, LARGE - 0.02, b if sens < 0 else a)][::sens]
            F.plaque(coins, "planches", [(math.hypot(p[0], p[2]), p[1]) for p in coins], 0.45)
        for cote in (-1, 1):
            coins = [droite(0.1, cote * (LARGE - 0.02), -0.44), droite(long, cote * (LARGE - 0.02), -0.44), droite(long, cote * (LARGE - 0.02)), droite(0.1, cote * (LARGE - 0.02))][::-cote]
            F.plaque(coins, "poutre", [(p[2] - pente * p[0], math.hypot(p[0], pente * p[0])) for p in coins], 0.3)
            for x in appuis:
                g.poutre(F, (x, cote * 0.46, -0.1), (x, cote * 0.46, droite(x)[2] - 0.45), 0.14, 0.12, 2, 1, dos=True, couche="rondins")
            _tube(F, [droite(0.2, cote * 0.5, 0.74), droite(long, cote * 0.5, 0.74)], [0.035] * 2, 3, "rondins", graine=graine, bouts=(False, False))
        return
    # Les limons, deux poutres couchées sur la pente ; leur dessus passe 19 cm sous la droite, à l'aplomb.
    for cote in (-1, 1):
        g.poutre(F, droite(-0.05, cote * 0.43, -0.335), droite(long + 0.04, cote * 0.43, -0.335), 0.22, 0.12, n, graine + 1 + cote, dehors=(0, cote, 0), dos=True, pas=1.3, biseau=0.02)
    g.poutre(F, (0.16, -0.55, 0.03), (0.16, 0.55, 0.03), 0.17, 0.15, 1, graine + 4, dehors=(0, 0, 1), dos=True)
    for i in range(1, marches):
        c, e, l = droite(long * i / marches), tirage.uniform(0.042, 0.056), tirage.uniform(0.245, 0.285)
        bois, v, bouts = "rondins" if i % 9 == 5 else "poutre", tirage.uniform(0.15, 0.95), [LARGE - tirage.uniform(0.006, 0.05) for _ in range(2)]
        if n:
            a, b, y0, y1 = c[0] - l / 2, c[0] + l / 2, -bouts[0], bouts[1]
            for coins in ([(a, y0, c[2]), (b, y0, c[2]), (b, y1, c[2]), (a, y1, c[2])], [(a, y1, c[2] - e), (a, y0, c[2] - e), (a, y0, c[2]), (a, y1, c[2])], [(a, y0, c[2] - e), (a, y1, c[2] - e), (b, y1, c[2] - e), (b, y0, c[2] - e)]):
                F.plaque(coins, bois, [(x + z, y + i) for x, y, z in coins], v, 0.2)
            continue
        # Une marche sur sept est faite de deux planches étroites.
        for large, dx in ((l / 2 - 0.008, -l / 4), (l / 2 - 0.008, l / 4)) if i % 7 == 3 else ((l, 0.0),):
            de, dy = tirage.uniform(-0.007, 0.004), tirage.uniform(-0.012, 0.012)
            g.poutre(F, (c[0] + dx + dy, -bouts[0], c[2] - e / 2 + de), (c[0] + dx - dy, bouts[1], c[2] - e / 2 - de), large, e, 0, graine + 10 + 2 * i + (dx > 0), dehors=(0, 0, 1), couche=bois, dos=True, pas=9, biseau=0.010, variation=v)
        for cote in (-1, 1):
            # Le taquet qui la porte : un coin de bois cloué sur le limon.
            a, z, y0, y1 = c[0] - 0.115, c[2] - e, cote * 0.395, cote * 0.468
            p = [(a, z - 0.235), (a, z), (c[0] + 0.128, z)]
            for y, ordre in ((y1, p[::cote]), (y0, p[::-cote])):
                F.plaque([(x, y, q) for x, q in ordre], "poutre", [(q + i, x) for x, q in ordre], 1 - v, 0.25)
            coins = [(a, max(y0, y1), p[0][1]), (a, min(y0, y1), p[0][1]), (a, min(y0, y1), z), (a, max(y0, y1), z)]
            F.plaque(coins, "poutre", [(y, q + i) for _, y, q in coins], 1 - v, 0.25)
    # Le palier : trois planches à la hauteur du chemin de ronde.
    for cote in (-1, 1):
        g.poutre(F, (long - 0.62, cote * 0.34, haut - 0.115), (long + 0.36, cote * 0.34, haut - 0.115), 0.085, 0.11, 1, graine + 5 + cote, dehors=(0, 0, 1), dos=True)
    for k in range(3):
        x = long - 0.10 + 0.178 * k
        g.poutre(F, (x, -LARGE + tirage.uniform(0.01, 0.05), haut - 0.028), (x, LARGE - tirage.uniform(0.01, 0.05), haut - 0.028), 0.168, 0.05, n, graine + 80 + k, dehors=(0, 0, 1), dos=True, pas=9, biseau=0.010)
    # Les chevalets : deux pieds de bois brut sous une traverse, des croix entre eux.
    brut = lambda points, r0, r1, k, cotes=(6, 4): _tube(F, points if n == 0 else [points[0], points[-1]], [r0 + (r1 - r0) * i / (len(points) - 1) for i in range(len(points))] if n == 0 else [r0, r1], cotes[n], "rondins", graine=graine + 100 + k, bouts=(n == 0,) * 2, couche_bout="bois_clair")
    pieds = {}
    for k, x in enumerate(appuis):
        z = droite(x)[2] - 0.535
        g.poutre(F, (x, -0.55, z), (x, 0.55, z + tirage.uniform(-0.01, 0.01)), 0.14, 0.13, 1, graine + 90 + k, dehors=(0, 0, 1), dos=True)
        for cote in (-1, 1):
            pied, tete = v3(x + tirage.uniform(-0.07, 0.07), cote * 0.485, -0.12), v3(x, cote * 0.45, z - 0.02)
            milieu = (pied + tete) / 2 + (tirage.uniform(-0.035, 0.035), 0, 0)
            pieds[k, cote] = lambda h, a=pied, b=milieu, c=tete: a + (b - a) * (h - a[2]) / (b[2] - a[2]) if h < b[2] else b + (c - b) * (h - b[2]) / (c[2] - b[2])
            brut([pied, milieu, tete], 0.076, 0.060, 10 * k + cote)
            _tour_de_corde(F, n, pieds[k, cote](z - 0.10), (0, 0, 1), 0.069, 2, graine + 110 + 10 * k + cote, 0.013)
        etages = max(1, round(z / 1.75))
        for e in range(etages):
            z0, z1, s = 0.12 + (z - 0.2) * e / etages, 0.02 + (z - 0.2) * (e + 1) / etages, 1 if (e + k) % 2 else -1
            a, b = pieds[k, -s](z0), pieds[k, s](z1)
            for cote, (p, q) in ((1, (a, b)), (-1, (pieds[k, s](z0 + 0.05), pieds[k, -s](z1 - 0.05)))):
                if n == 0 or cote > 0:
                    brut([p + (cote * 0.095, 0, 0), q + (cote * 0.085, 0, 0)], 0.036, 0.030, 40 + 6 * k + 2 * e + (cote > 0), (5, 3))
    # Les lisses et les contrefiches qui lient les chevalets entre eux, en dedans de leurs pieds.
    for cote in (-1, 1):
        for k, (a, b, za, zb) in enumerate(((0, 2, 1.45, 1.52), (1, 2, 3.62, 3.70), (1, 2, 0.35, 3.10), (0, 1, 0.25, 1.30))):
            p, q = pieds[a, cote](za), pieds[b, cote](zb)
            d = g.unitaire(q - p) * 0.16
            brut([p - d - (0, cote * 0.105, 0), (p + q) / 2 - (0, cote * 0.105, tirage.uniform(-0.03, 0.03)), q + d - (0, cote * 0.105, 0)], 0.040, 0.032, 70 + 4 * k + cote, (5, 3))
        for k, x in enumerate((0.42, 2.12, 3.92, 5.72, 7.48)):
            pose = v3(0, cote * 0.522, 0)
            brut([droite(x) + pose - (0, 0, 0.42), droite(x) + pose + (tirage.uniform(-0.02, 0.02), 0, 0.80 + tirage.uniform(-0.03, 0.03))], 0.034, 0.029, 90 + 2 * k + (cote > 0), (5, 3))
        brut([droite(x, cote * (0.468 + tirage.uniform(-0.008, 0.008)), 0.73 + tirage.uniform(-0.02, 0.02)) for x in (0.18, 2.0, 3.9, 5.8, long + 0.10)], 0.034, 0.026, 104 + cote, (5, 3))


# ---------- L'éboulis ----------

EBOULIS = (1.9, 8.5, 0.9, 7.5, 5.5)  # sa hauteur, sa demi-largeur, l'y de son faîte, ce qu'il descend dehors puis dedans


def hauteur_de_l_eboulis(x, y):
    """La hauteur du tas au point (x, y). Le jeu tient la même formule (`Remparts.Hauteur`) : c'est là que marchent ceux qui passent la
    brèche, et rien du tas ne s'en écarte de plus de 15 cm."""
    haut, large, milieu, dehors, dedans = EBOULIS
    s = lambda u: (1 - u * u) ** 2 if u < 1 else 0.0
    return haut * s(abs(x) / large) * s(abs(y - milieu) / (dehors if y < milieu else dedans))


def _normale_de_l_eboulis(x, y, e=0.05):
    f = hauteur_de_l_eboulis
    return g.unitaire(v3((f(x - e, y) - f(x + e, y)) / (2 * e), (f(x, y - e) - f(x, y + e)) / (2 * e), 1.0))


def _ou_le_tas_vaut(angle, part):
    """Le point du tas, dans la direction donnée autour de son faîte, où il ne fait plus que `part` de sa hauteur."""
    _, large, milieu, dehors, dedans = EBOULIS
    d = (math.cos(angle) * large, math.sin(angle) * (dehors if math.sin(angle) < 0 else dedans))
    a, b = 0.0, 1.5
    for _ in range(40):
        m = (a + b) / 2
        a, b = (m, b) if hauteur_de_l_eboulis(m * d[0], milieu + m * d[1]) > part * EBOULIS[0] else (a, m)
    return a * d[0], milieu + a * d[1]


def _sur_la_pente(normale, lacet, tangage=0.0, roulis=0.0):
    """Les axes d'une chose couchée sur la pente, tournée de `lacet` autour de sa normale, puis penchée."""
    e1 = g.unitaire(np.cross(v3(0, 1, 0), normale))
    return np.column_stack([e1, np.cross(normale, e1), normale]) @ _axes(lacet, tangage, roulis)


class _Terre:
    """Le sol où l'on plante des pierres : le dos d'un tas déjà maillé, et l'herbe, à zéro, au-delà. `plafond` : ce qu'aucune ne passe."""

    def __init__(self, F=None, plafond=None):
        self.t, self.plafond = np.array([[F.points[i] for i in f] for f in F.faces]) if F is not None else None, plafond

    def hauteur(self, p):
        """La hauteur du sol sous chaque point."""
        if self.t is None:
            return np.zeros(len(p))
        a, u, v = self.t[:, 0], self.t[:, 1] - self.t[:, 0], self.t[:, 2] - self.t[:, 0]
        d = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        x, y = p[:, 0, None] - a[:, 0], p[:, 1, None] - a[:, 1]
        r, s = (x * v[:, 1] - y * v[:, 0]) / d, (y * u[:, 0] - x * u[:, 1]) / d
        return np.where((r >= -1e-6) & (s >= -1e-6) & (r + s <= 1 + 1e-6), a[:, 2] + r * u[:, 2] + s * v[:, 2], 0.0).max(1).clip(0.0)

    def planter(self, F, P, x, y, sort):
        """Plante une chose au point (x, y) : elle sort de terre de `sort` mètres. Ce qui reste tout entier dessous ne se dessine pas."""
        p = np.array(P.points) + (x, y, 0)
        sol = self.hauteur(p)
        z = sort - float((p[:, 2] - sol).max())
        if self.plafond:
            z = min(z, min(self.plafond(a, b) - c for a, b, c in p))
        garde = [k for k, f in enumerate(P.faces) if any(p[i, 2] + z > sol[i] - 0.02 for i in f)]
        Q, rang = Forme(), {}
        for k in garde:
            for i in P.faces[k]:
                if i not in rang:
                    rang[i] = Q.sommet(P.points[i])
            Q.face([rang[i] for i in P.faces[k]], P.couches[k], P.uvs[k], P.variations[k], P.usures[k], P.lisses[k])
        F.ajouter(Q, (x, y, z))


def _pan_de_mur(n, demi, graine, axes, couche="rempart") -> Forme:
    """Un morceau de mur resté lié, couché sur sa face : le parement dessus, rompu de pierre en pierre, et tout autour le blocage."""
    tirage, P = random.Random(graine), Forme()
    cotes, tourne = (11, 7, 5)[n], tirage.uniform(0, 6.3)
    contour = []
    for i in range(cotes):
        a = tourne + 2 * math.pi * (i + tirage.uniform(-0.25, 0.25)) / cotes
        r = tirage.uniform(0.92, 1.12) if i % 2 else tirage.uniform(0.70, 0.95)
        contour.append((math.copysign(abs(math.cos(a)) ** 0.75, math.cos(a)) * demi[0] * r, math.copysign(abs(math.sin(a)) ** 0.75, math.sin(a)) * demi[1] * r))
    du, dv, v = tirage.uniform(0, 3), tirage.uniform(0, 3), tirage.uniform(0.4, 0.9)
    haut = [P.sommet((x, y, demi[2] + (tirage.uniform(-0.03, 0.02) if n == 0 else 0))) for x, y in contour]
    coeur = P.sommet((tirage.uniform(-0.1, 0.1), tirage.uniform(-0.1, 0.1), demi[2] + 0.02))
    uv = lambda i: (P.points[i][0] + du, P.points[i][1] + dv)
    for i in range(cotes):
        j = (i + 1) % cotes
        P.face((coeur, haut[i], haut[j]), couche, (uv(coeur), uv(haut[i]), uv(haut[j])), v, 0.05)
    if n < 2:
        bas = [P.sommet((x * tirage.uniform(0.90, 1.18), y * tirage.uniform(0.90, 1.18), -demi[2])) for x, y in contour]
        tour = np.cumsum([0.0, *(math.dist(contour[i], contour[(i + 1) % cotes]) for i in range(cotes))])
        for i in range(cotes):
            j = (i + 1) % cotes
            a, b = tour[i] + du, tour[i + 1] + du
            P.face((bas[i], bas[j], haut[j], haut[i]), "pierre_enduite", ((a, 0), (b, 0), (b, 2 * demi[2]), (a, 2 * demi[2])), tirage.uniform(0.35, 0.7), 0.1)
    P.points = [axes @ q for q in P.points]
    return P


def _merlon_abattu(n, axes, graine) -> Forme:
    """Un merlon entier, couché sur sa face du dedans, et sa dalle de couverture descellée au bout."""
    P, D = Forme(), Forme()
    g.bloc(P, -0.475, 0.475, -0.23, 0.23, -0.5, 0.5, n, graine, couche="rempart", faces="agdhfb"[: 6 if n == 0 else 4], biseau=0.03, jeu=0.02)
    P.tourner(-math.pi / 2, "x")
    g.bloc(D, -0.525, 0.525, -0.29, 0.29, -0.06, 0.06, n, graine + 1, faces="agdhfb", biseau=0.03, jeu=0.02)
    D.tourner(-math.pi / 2 + 0.24, "x")
    P.ajouter(D, (0.07, 0.66, -0.05))
    P.points = [axes @ q for q in P.points]
    return P


# Ce que chaque tas montre d'abord : ses pans de mur (x, y, demi-longueur, demi-largeur), son merlon (x, y, lacet), ses bois (x, y, lacet, longueur).
TAS = (
    dict(pans=((-2.3, -1.1, 0.85, 0.60), (1.5, 1.9, 0.75, 0.55), (3.4, -0.5, 0.95, 0.62), (-3.9, 1.7, 0.70, 0.52), (0.2, -3.1, 0.62, 0.48), (-0.9, 0.7, 0.66, 0.50), (5.3, 1.3, 0.60, 0.45), (-5.4, -0.6, 0.62, 0.46), (2.4, 3.4, 0.52, 0.40)),
         merlon=(1.55, -1.45, 0.55), bois=((-1.7, -2.7, 0.5, 1.9), (0.9, -4.2, -0.9, 1.4), (3.0, 2.6, 1.2, 1.7), (-2.7, 2.9, -0.3, 1.5), (4.6, -1.9, 0.2, 1.2))),
    dict(pans=((2.6, -1.6, 0.90, 0.58), (-1.3, 1.5, 0.80, 0.56), (-3.3, -0.9, 0.78, 0.60), (4.2, 1.2, 0.72, 0.50), (0.6, 0.4, 0.60, 0.48), (-0.7, -3.4, 0.70, 0.46), (-5.6, 1.0, 0.58, 0.44), (5.6, -0.8, 0.56, 0.46), (-2.9, 3.3, 0.50, 0.42)),
         merlon=(-1.55, -1.3, -0.75), bois=((1.3, -3.0, -0.4, 1.8), (2.0, 2.6, 0.7, 1.9), (-3.4, -2.6, 1.0, 1.3), (-4.7, 2.0, 0.1, 1.6), (0.3, 3.7, -1.1, 1.2))),
)


def _anneaux_du_tas(n, graine):
    """Des anneaux d'égale hauteur, du faîte au pied, chahutés sans se croiser ; un sur deux est décalé d'un demi-pas."""
    tirage = random.Random(graine * 3 + n)
    tours, parts = ((26, (0.97, 0.88, 0.75, 0.60, 0.45, 0.32, 0.21, 0.125)), (16, (0.92, 0.72, 0.50, 0.30, 0.13)), (11, (0.82, 0.45, 0.14)))[n]
    p, anneaux = [random.Random(graine).uniform(0, 6.3) for _ in range(2)], []
    for k, part in enumerate(parts):
        avant, apres, rang = parts[k - 1] if k else 1.0, parts[k + 1] if k + 1 < len(parts) else 0.08, []
        for i in range(tours):
            a = 2 * math.pi * (i + 0.5 * (k % 2) + tirage.uniform(-0.24, 0.24) * (n < 2)) / tours
            glisse = tirage.uniform(-0.38, 0.38) * (n < 2)
            rang.append(_ou_le_tas_vaut(a, part + glisse * (avant - part if glisse > 0 else part - apres)))
        anneaux.append(rang)
    # Le pied, deux fois plus fin, avance et recule en dents : l'herbe le mord là où il ne reste pas quinze centimètres à monter.
    pied = []
    for i in range(tours * 2):
        a = math.pi * (i + (len(parts) % 2) + tirage.uniform(-0.3, 0.3) * (n < 2)) / tours
        q = 0.045 + 0.010 * math.sin(3 * a + p[0]) + (0.018 if i % 2 else -0.012) + tirage.uniform(-0.007, 0.004)
        pied.append(_ou_le_tas_vaut(a, q))
    return anneaux + [pied]


def eboulis(F, n, graine, sorte=0):
    """Ce qu'un pan de mur écroulé laisse au milieu de la brèche : un tas de moellons, des masses de blocage encore prises dans leur
    mortier, des pans restés liés, des pierres de parement, un merlon entier, les bois du garde-corps. On marche dessus : tout y suit `hauteur_de_l_eboulis`. Son pied se perd en
    pierres isolées dans l'herbe."""
    tirage, tas, h = random.Random(graine), TAS[sorte], hauteur_de_l_eboulis
    p = [tirage.uniform(0, 6.3) for _ in range(8)]
    # Le dos du tas : un peu sous la hauteur voulue, que ses pierres rattrapent, avec ses bosses et ses creux.
    anneaux, dos = _anneaux_du_tas(n, graine), []
    relief = random.Random(graine + n)
    sommet_ = F.sommet((0.0, EBOULIS[2], EBOULIS[0] - 0.05))
    F.creux[sommet_] = 0.9
    for k, rang in enumerate(anneaux):
        au_pied, ids = k == len(anneaux) - 1, []
        for x, y in rang:
            bosse = 0.0 if n == 2 or au_pied else 0.030 * math.sin(2.1 * x + 1.3 * y + p[0]) + 0.020 * math.sin(3.3 * y - 1.9 * x + p[1]) + relief.uniform(-0.045, 0.045)
            ids.append(F.sommet((x, y, -0.02 if au_pied else h(x, y) - 0.040 + bosse)))
            # Sa lumière est la sienne : une pierre posée sur un sommet noircirait autour d'elle un mètre de tas.
            F.creux[ids[-1]] = min(1.0, max(0.70, 0.86 + 1.6 * bosse))
        dos.append(ids)
    # Les moellons ne sont plus en rangs : chaque plage du tas a son sens et son échelle.
    plages = [(tirage.uniform(-8.4, 8.4), tirage.uniform(-6.6, 6.4), tirage.uniform(0, 6.3), tirage.uniform(0.85, 1.30), tirage.uniform(0, 3), tirage.uniform(0, 3), tirage.uniform(0.0, 0.45)) for _ in range(80)]

    def facette(q):
        m = np.mean([F.points[i] for i in q], 0)
        _, _, tourne, e, du, dv, v = min(plages, key=lambda s: (s[0] - m[0]) ** 2 + (s[1] - m[1]) ** 2)
        c, s = math.cos(tourne) * e, math.sin(tourne) * e
        F.face(q, "moellons", [(c * F.points[i][0] - s * F.points[i][1] + du, s * F.points[i][0] + c * F.points[i][1] + dv) for i in q], min(1.0, v + relief.uniform(0, 0.15)))
    tours, pied = len(anneaux[0]), dos.pop()
    for i in range(tours):
        facette((sommet_, dos[0][i], dos[0][(i + 1) % tours]))
    for k, (a, b) in enumerate(zip(dos, dos[1:])):
        for i in range(tours):
            j = (i + 1) % tours
            for q in ((a[i], b[i], a[j]), (b[i], b[j], a[j])) if k % 2 == 0 else ((a[i], b[i], b[j]), (a[i], b[j], a[j])):
                facette(q)
    for i in range(tours):
        a, b, (d, e, f) = dos[-1][i], dos[-1][(i + 1) % tours], (pied[(2 * i + s) % (2 * tours)] for s in range(3))
        for q in ((a, d, e), (a, e, b), (e, f, b)):
            facette(q)
    terre = _Terre(F, lambda x, y: h(x, y) + 0.145)
    # Sous l'herbe, une jupe : le sol de la cité monte et descend sous les dix-sept mètres du tas.
    jupe = [F.sommet(F.points[i] * (1, 1, 0) + g.unitaire(F.points[i] * (1, 1, 0) - (0, EBOULIS[2], 0)) * 0.45 - (0, 0, 0.55)) for i in pied[::2]]
    for i in range(tours):
        a, b, (d, e, f) = jupe[i], jupe[(i + 1) % tours], (pied[(2 * i + s) % (2 * tours)] for s in range(3))
        for q in ((d, a, e), (e, a, b), (e, b, f)):
            facette(q)

    # Ce qui en sort. Les places se tirent une fois pour les trois niveaux : de loin, on n'en garde que les plus grosses.
    prises = [(*tas["merlon"][:2], 0.72)] + [(x, y, (a + b) / 2) for x, y, a, b in tas["pans"]]
    pose = lambda x, y, *penche: _sur_la_pente(_normale_de_l_eboulis(x, y), *penche)

    def libre(x, y, r, serre):
        if any(math.dist((x, y), q[:2]) < (r + q[2]) * serre for q in prises):
            return False
        prises.append((x, y, r))
        return True
    x, y, lacet = tas["merlon"]
    if n < 2:
        terre.planter(F, _merlon_abattu(n, pose(x, y, lacet, 0.05, -0.04), graine + 5), x, y, 0.30)
    for k, (x, y, a, b) in enumerate(tas["pans"]):
        penche = tirage.uniform(0, 6.3), tirage.uniform(-0.10, 0.10), tirage.uniform(-0.10, 0.10)
        if n < 2 or k < 6:
            terre.planter(F, _pan_de_mur(n, (a, b, 0.17), graine + 20 + k, pose(x, y, *penche), "moellons" if k % 3 == 2 else "rempart"), x, y, 0.24 - 0.03 * (k % 3))
    for k, (x, y, lacet, long) in enumerate(tas["bois"]):
        P, axes, plie = Forme(), pose(x, y, lacet, tirage.uniform(-0.09, 0.09)), tirage.uniform(-0.1, 0.1)
        if n < 2:
            g.bois_rompu(P, axes @ v3(-long / 2, 0, 0), axes @ v3(long / 2, plie, 0), 0.085, 0.07, n, graine + 40 + k, dehors=axes[:, 2], rompus=(k % 2 == 0, True), eclats=0.2)
            terre.planter(F, P, x, y, 0.20)

    def semer(places, garde, k0, sort, casses=0, plat=(0.45, 0.80), couches=("rempart", "rempart", "moellons", "moellons", "pierre_taille"), taillees=0, essais=2):
        """Plante des pierres brisées ; `garde` : combien il en reste à chaque niveau."""
        for k, (x, y, r) in enumerate(places):
            des = random.Random(graine * 11 + k0 + k)
            if k < garde[n]:
                demi, couche = (r, r * des.uniform(0.60, 0.92), r * des.uniform(*plat)), des.choice(couches)
                # Une sur quelques-unes est une pierre du parement, encore taillée.
                P = _pierre_seule(0, demi, graine + k0 + k, "rempart", faces="agdhf", jeu=0.22, biseau=0.03) if taillees and k % taillees == 2 and n == 0 else _roc(demi, graine + k0 + k, couche, casses if n == 0 else 0, essais=essais)
                axes = pose(x, y, des.uniform(0, 6.3), des.uniform(-0.45, 0.45), des.uniform(-0.45, 0.45))
                P.points = [axes @ q for q in P.points]
                terre.planter(F, P, x, y, r * des.uniform(*sort))

    foyers = [_ou_le_tas_vaut(tirage.uniform(0, 6.3), tirage.uniform(0.12, 0.85)) for _ in range(9)]

    def tirer(combien, tailles, serre, bord):
        """Des places où rien n'est encore posé : par paquets, et plus nombreuses là où le tas est haut."""
        places = []
        for _ in range(combien * 60):
            x, y, r = tirage.uniform(-8.4, 8.4), tirage.uniform(-6.8, 6.5), tirage.uniform(*tailles)
            if tirage.random() < 0.6:
                x, y = (c + tirage.gauss(0, 0.85) for c in tirage.choice(foyers))
            if len(places) < combien and h(x, y) > bord and tirage.random() < 0.45 + h(x, y) and libre(x, y, r, serre):
                places.append((x, y, r))
        return sorted(places, key=lambda q: -q[2])
    semer(tirer(4, (0.42, 0.50), 0.80, 0.5), (4, 4, 0), 60, (0.28, 0.40), 2, (0.14, 0.18), ("pierre_taille",))  # le dallage du chemin de ronde
    semer(tirer(8, (0.34, 0.56), 0.74, 0.35), (8, 8, 4), 100, (0.50, 0.75), 2, (0.60, 0.85), ("pierre_enduite",), essais=0)
    semer(tirer(22, (0.24, 0.38), 0.72, 0.12), (22, 18, 5), 300, (0.45, 0.80), 2, couches=("pierre_taille", "pierre_taille", "moellons", "rempart"), taillees=5)
    # Le pied : une pierre au creux de chacune de ses dents, qui rompt la ligne où l'herbe le rencontre.
    bord = []
    for i, (x, y) in enumerate(_anneaux_du_tas(0, graine)[-1]):
        x, y, r = x + tirage.uniform(-0.16, 0.16), y + tirage.uniform(-0.16, 0.16), tirage.uniform(0.17, 0.30) if i % 2 else tirage.uniform(0.08, 0.17)
        if (i % 2 or i % 3) and libre(x, y, r, 0.6):
            bord.append((x, y, r))
    semer(sorted(bord, key=lambda q: -q[2]), (99, 16, 0), 600, (0.50, 0.90))
    semer(tirer(88, (0.12, 0.23), 0.66, 0.03), (88, 30, 0), 400, (0.45, 0.85))
    semer(tirer(66, (0.05, 0.11), 0.60, -1.0), (66, 0, 0), 700, (0.6, 1.0), 0, (0.55, 0.9), ("rempart", "moellons", "pierre_enduite", "pierre_taille"))


# ---------- Les gravats ----------

def gravats(F, n, graine, sorte=0):
    """Quelques pierres tombées à part, dans un mètre autour de l'origine : trois pierres de parement, un morceau de mur encore lié, ou
    des moellons sous un bout de lisse. Toutes sont à demi enfoncées."""
    tirage, terre = random.Random(graine), _Terre()
    grosses = {0: ((-0.32, 0.12, 0.31, 0.38), (0.38, -0.24, 0.26, 0.29), (0.26, 0.48, 0.22, 0.25), (-0.50, -0.50, 0.15, 0.15)),
               1: ((0.66, 0.36, 0.21, 0.23), (-0.68, -0.36, 0.18, 0.19), (0.30, -0.68, 0.14, 0.14)),
               2: ((-0.46, -0.14, 0.24, 0.27), (0.16, 0.42, 0.20, 0.24), (0.56, -0.30, 0.18, 0.20), (-0.10, -0.60, 0.16, 0.16), (-0.52, 0.48, 0.14, 0.15))}[sorte]
    if sorte == 1:
        terre.planter(F, _pan_de_mur(n, (0.54, 0.40, 0.16), graine + 1, _axes(tirage.uniform(0, 6.3), 0.24, -0.10)), 0.0, -0.02, 0.36)
    for k, (x, y, r, sort) in enumerate(grosses):
        axes = _axes(tirage.uniform(0, 6.3), tirage.uniform(-0.40, 0.40), tirage.uniform(-0.30, 0.30))
        demi, couche = (r, r * tirage.uniform(0.62, 0.85), r * tirage.uniform(0.5, 0.7)), "rempart" if k == 0 else ("rempart", "moellons", "pierre_taille")[(k + sorte) % 3]
        # La première est une pierre taillée, les autres se sont brisées dans leur chute.
        P = _pierre_seule(0, demi, graine + 10 + k, couche, faces="agdhf", jeu=0.22, biseau=0.035) if k == 0 and n == 0 else _roc(demi, graine + 10 + k, couche, 2 if n == 0 else 0)
        P.points = [axes @ q for q in P.points]
        terre.planter(F, P, x, y, sort)
    if sorte == 2 and n < 2:
        P = Forme()
        g.bois_rompu(P, (-0.72, -0.16, 0.0), (0.66, 0.20, 0.22), 0.085, 0.07, n, graine + 30, dehors=(0, 0, 1), rompus=(True, True), eclats=0.2)
        terre.planter(F, P, 0.05, 0.02, 0.33)
    for k in range((24, 5, 0)[n]):
        a, d, r = 2.4 * k + tirage.uniform(-0.4, 0.4), 0.22 + 0.70 * math.sqrt((k + 0.5) / 24), tirage.uniform(0.03, 0.085)
        P, axes = _roc((r, r * tirage.uniform(0.6, 0.9), r * tirage.uniform(0.5, 0.8)), graine + 50 + k, tirage.choice(("rempart", "moellons", "pierre_enduite", "pierre_taille"))), _axes(*(tirage.uniform(-0.6, 0.6) for _ in range(3)))
        P.points = [axes @ q for q in P.points]
        terre.planter(F, P, d * math.cos(a), d * math.sin(a), r * tirage.uniform(0.6, 1.0))


# ---------- Les vantaux d'une porte ----------

VANTAIL = 0.72            # le plan des vantaux clos : dans l'arc de `fort_porte`, juste devant sa herse
LINTEAU = (2.98, 3.24)    # la poutre où ils battent ; au-dessus, des planches fixes ferment l'arc
PENTURES = (0.50, 1.38, 2.55)


def _planche_de_porte(F, n, x0, x1, y, z0, hauts, graine, variation):
    """Une planche debout, ses arêtes abattues ; `hauts` : où elle finit à son bord gauche, puis à son bord droit."""
    tirage = random.Random(graine)
    du, dv = tirage.uniform(0, 3), tirage.uniform(0, 3)
    haut = lambda x: hauts[0] + (hauts[1] - hauts[0]) * (x - x0) / (x1 - x0)
    if n:
        coins = [(x0, z0), (x1, z0), (x1, hauts[1]), (x0, hauts[0])]
        F.plaque([(x, y, z) for x, z in coins], "poutre", [(x + du, z + dv) for x, z in coins], variation, 0.15)
        return
    k = max(1, round((min(hauts) - z0) / 0.95))
    profil = ((x0, 0.016), (x0 + 0.013, 0.0), (x1 - 0.013, 0.0), (x1, 0.016))
    rangs = [[F.sommet((x, y + e + tirage.uniform(-0.003, 0.003) * (0 < i < k), z0 + (haut(x) - z0) * i / k)) for x, e in profil] for i in range(k + 1)]
    for a, b in zip(rangs, rangs[1:]):
        for j in range(3):
            ids = (a[j], a[j + 1], b[j + 1], b[j])
            F.face(ids, "poutre", [(F.points[i][0] + du, F.points[i][2] + dv) for i in ids], variation, 0.15 if j == 1 else 0.6)


def _penture(F, n, x0, x1, y, z, graine, clous=()):
    """Une penture forgée en travers d'un vantail, de son gond en x0 à sa pointe en x1 ; un clou aux abscisses `clous`."""
    sens = 1 if x1 > x0 else -1
    g.poutre(F, (x0, y - 0.007, z), (x1, y - 0.007, z), 0.085, 0.014, 1, graine, couche="fer", usure=0.4, bouts=(False, n > 0))
    if n:
        return
    fer = [(x1 - sens * 0.01, z), (x1 + sens * 0.05, z - 0.068), (x1 + sens * 0.16, z), (x1 + sens * 0.05, z + 0.068)]
    F.plaque([(x, y - 0.013, h) for x, h in fer[::sens]], "fer", fer[::sens], 0.45, 0.45)
    for x in clous:
        _clou(F, (x, y - 0.013, z), (0, -1, 0), 0.027, 0.022)


def _tympan(F, n, graine, rompues=()):
    """Le linteau où battent les vantaux, et les planches clouées qui ferment l'arc au-dessus ; celles qu'on nomme sont rompues."""
    tirage, (xc, w, zs) = random.Random(graine), PASSAGE
    arc = _ogive(xc, w, zs, 0.0, 7 if n == 0 else 3)
    haut = lambda x: float(np.interp(x, *zip(*arc))) + 0.05
    demi = math.sqrt(w ** 2 - (LINTEAU[0] - zs) ** 2) - w / 2 + 0.06
    z = sum(LINTEAU) / 2
    g.poutre(F, (xc - demi, VANTAIL + 0.02, z), (xc + demi, VANTAIL + 0.02, z), LINTEAU[1] - LINTEAU[0], 0.20, n, graine, dos=True, bouts=(False, False), biseau=0.022, usure=0.25)
    bords = [xc + (demi - 0.02) * (2 * q - 1) for q in (0.0, 0.13, 0.25, 0.385, 0.5, 0.62, 0.745, 0.87, 1.0)]
    for i, (a, b) in enumerate(zip(bords, bords[1:])):
        y, v = VANTAIL + 0.03 + tirage.uniform(-0.006, 0.006), tirage.uniform(0.25, 0.75)
        if i in rompues:
            bas = LINTEAU[1] + 0.35 * tirage.uniform(0.6, 1.4)
            if min(haut(a), haut(b)) > bas + 0.4:
                g.bois_rompu(F, ((a + b) / 2, y + 0.025, bas), ((a + b) / 2, y + 0.025, min(haut(a), haut(b))), b - a - 0.01, 0.05, n, graine + 20 + i, rompus=(True, False), eclats=0.3, variation=v)
            continue
        _planche_de_porte(F, n, a, b, y, LINTEAU[1] - 0.02, (haut(a), haut(b)), graine + 20 + i, v)
        if n == 0:
            _clou(F, ((a + b) / 2, y, LINTEAU[1] + 0.10), (0, -1, 0), 0.026, 0.02)
            if haut((a + b) / 2) > 4.0:
                _clou(F, ((a + b) / 2, y, 3.95), (0, -1, 0), 0.026, 0.02)


def vantaux_clos(F, n, graine):
    """Les deux vantaux fermés en travers du passage, sous leur linteau : des planches debout, trois pentures à chacun, des rangs de clous
    contre la hache, un couvre-joint, un judas grillé. Derrière, la barre qui les tient."""
    xc, w, zs = PASSAGE
    if n == 2:
        pts = [(xc - w / 2, 0), (xc + w / 2, 0), *reversed(_ogive(xc, w, zs, 0.0, 3))]
        F.plaque([(x, -0.06, z) for x, z in pts], "planches", pts, 0.35)
        return
    tirage, y = random.Random(graine), VANTAIL
    _tympan(F, n, graine + 200)
    for cote in (-1, 1):
        larges = [tirage.uniform(0.82, 1.18) for _ in range(6)]
        bords = [w / 2 + 0.02 - (w / 2 + 0.014) * sum(larges[:i]) / sum(larges) for i in range(7)]
        clous = [xc + cote * (a + b) / 2 for a, b in zip(bords, bords[1:])]
        fonds, teinte = [], tirage.uniform(0.3, 0.6)
        for i, (a, b) in enumerate(zip(bords, bords[1:])):
            fonds.append(y + tirage.uniform(-0.005, 0.005))
            _planche_de_porte(F, n, *sorted((xc + cote * a, xc + cote * b)), fonds[-1], 0.03 + tirage.uniform(-0.015, 0.02), (LINTEAU[0], LINTEAU[0]), graine + 10 * (cote + 1) + i, min(1.0, max(0.0, teinte + tirage.uniform(-0.28, 0.28))))
        for k, z in enumerate(PENTURES):
            _penture(F, n, xc + cote * (w / 2 + 0.02), xc + cote * 0.30, y - 0.004, z, graine + 40 + k + 5 * cote, clous[:5])
        if n == 0:
            for z in (0.22, 0.94, 1.96, 2.82):
                for x, fond in zip(clous, fonds):
                    if cote < 0 or z != 1.96 or abs(x - xc - 0.72) > 0.16:
                        _clou(F, (x + tirage.uniform(-0.012, 0.012), fond, z + tirage.uniform(-0.012, 0.012)), (0, -1, 0), 0.029, 0.023)
            c = v3(xc + cote * 0.21, y - 0.035, 1.10)
            _clou(F, c + (0, 0.032, 0.062), (0, -1, 0), 0.040, 0.030)
            g.tube(F, [c + v3(math.sin(t) * 0.075, 0, math.cos(t) * 0.075) for t in (i * math.pi / 5 for i in range(11))], [0.010] * 11, 4, "fer", bouts=(False, False))
        # Le dos : ses planches d'un seul tenant, on ne le voit que d'entre les deux portes.
        coins = [(xc + cote * w / 2, 0.03), (xc, 0.03), (xc, LINTEAU[0]), (xc + cote * w / 2, LINTEAU[0])][::-cote]
        F.plaque([(x, y + 0.09, z) for x, z in coins], "planches", coins, 0.3)
    g.poutre(F, (xc, y - 0.026, 0.05), (xc, y - 0.026, LINTEAU[0]), 0.13, 0.055, n, graine + 60, bouts=(False, False), usure=0.3, pas=0.8)
    g.poutre(F, (xc - w / 2, y + 0.135, 1.22), (xc + w / 2, y + 0.135, 1.22), 0.19, 0.09, 1, graine + 61, dehors=(0, 1, 0), bouts=(False, False))
    if n == 0:
        # Le judas : un trou noir derrière sa grille.
        x, z = xc + 0.72, 1.86
        F.plaque([(x + a * 0.10, y - 0.008, z + b * 0.12) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], "fer", [(0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02)], 0.0)
        for a, b in (((-1, -1), (1, -1)), ((-1, 1), (1, 1)), ((-1, -1), (-1, 1)), ((1, -1), (1, 1))):
            g.poutre(F, (x + a[0] * 0.115, y - 0.016, z + a[1] * 0.135), (x + b[0] * 0.115, y - 0.016, z + b[1] * 0.135), 0.036, 0.022, 1, graine + 70, couche="fer", usure=0.45)
        for a in (-0.034, 0.034):
            g.tube(F, [(x + a, y - 0.014, z - 0.12), (x + a, y - 0.014, z + 0.12)], [0.009, 0.009], 3, "fer", bouts=(False, False))


def vantaux_brises(F, n, graine):
    """La porte forcée : le vantail de gauche, éventré, ne tient plus que par son gond du bas et penche vers le passage ; celui de droite
    est à terre, un pan de quatre planches encore pentées et des morceaux épars, assez bas pour qu'on passe dessus. De loin, l'arc est vide."""
    if n == 2:
        return
    tirage, (xc, w, _), y = random.Random(graine), PASSAGE, VANTAIL
    _tympan(F, n, graine + 200, rompues=(3, 4, 6))
    l, e = w / 2 / 6, 0.06

    def planche(P, i, z0, z1, rompus, k, eclats=0.30, dx=0.0):
        x = l * (i + 0.5)
        g.bois_rompu(P, (x, 0.0, z0), (x + dx, tirage.uniform(-0.01, 0.01), z1), l - 0.008, e, n, graine + k, rompus=rompus, eclats=eclats, variation=tirage.uniform(0.2, 0.75))
    # Le vantail qui pend : ses planches du milieu ont cédé là où frappe le bélier.
    V = Forme()
    for k, (i, z0, z1, rompus, dx) in enumerate(((0, 0.03, 2.92, (False, False), 0.0), (1, 0.05, 2.90, (False, True), 0.0), (2, 0.03, 2.64, (False, True), 0.012), (3, 0.08, 0.98, (False, True), -0.01), (3, 1.42, 2.93, (True, False), 0.02),
                                                   (4, 0.12, 0.74, (True, True), 0.02), (4, 1.72, 2.80, (True, True), 0.05), (5, 0.16, 0.52, (True, True), 0.0))):
        planche(V, i, z0, z1, rompus, 10 + k, dx=dx)
    for k, (z, bout, clous) in enumerate(((0.50, 1.18, (0, 1, 2, 3, 4)), (1.62, 1.10, (0, 1, 2, 3)), (2.50, 0.92, (0, 1, 2, 3)))):
        _penture(V, n, -0.03, bout, -e / 2 - 0.002, z, graine + 30 + k, [l * (i + 0.5) for i in clous])
    for z in (0.94, 1.98) if n == 0 else ():
        for i in range(3):
            _clou(V, (l * (i + 0.5), -e / 2, z), (0, -1, 0), 0.029, 0.023)
    V.tourner(math.radians(5.5), "y", (0, 0, 0.50)).tourner(math.radians(-3), "x", (0, 0, 0.50)).tourner(math.radians(52), "z")
    F.ajouter(V, (xc - w / 2 + 0.05, y + 0.05, 0.02))
    # À droite, une planche est restée à son gond du haut.
    V = Forme()
    planche(V, 0, 1.18, 2.72, (True, True), 40, 0.4)
    _penture(V, n, -0.03, 0.30, -e / 2 - 0.002, 2.42, graine + 41, [l * 0.5])
    V.tourner(math.radians(-6), "y", (0, 0, 2.42)).tourner(math.radians(66), "z")
    F.ajouter(V, (xc + w / 2 - 0.05, y + 0.05, 0.0), miroir=True)
    # Le reste du vantail de droite, tombé sur le dos : quatre planches que deux pentures tiennent encore.
    V = Forme()
    for k, (i, z0, z1, rompus) in enumerate(((0, 0.35, 2.30, (True, False)), (1, 0.0, 2.10, (False, True)), (2, 0.10, 2.34, (True, False)), (3, 0.55, 1.86, (True, True)))):
        planche(V, i, z0, z1, rompus, 50 + k)
    for k, (z, bout) in enumerate(((0.80, 0.98), (1.70, 0.86))):
        _penture(V, n, -0.10, bout, -e / 2 - 0.002, z, graine + 56 + k, [l * (i + 0.5) for i in range(4)])
    V.tourner(math.radians(-87), "x").tourner(math.radians(5), "y").tourner(math.radians(-14), "z")
    F.ajouter(V, (xc + 0.05, y + 0.12, 0.075))
    # Les morceaux épars, puis les éclats.
    for k, (x, yy, lacet, long, large) in enumerate(((1.34, 0.62, 0.35, 1.05, 0.20), (3.30, 1.45, 1.25, 1.30, 0.21), (1.62, 2.72, -0.30, 0.86, 0.17), (2.78, -0.42, 2.75, 0.72, 0.19), (3.16, 2.86, 0.55, 0.62, 0.14), (1.95, -0.95, 0.9, 0.44, 0.11))):
        axes, P = _axes(lacet, tirage.uniform(-0.05, 0.05), tirage.uniform(-0.10, 0.10)), Forme()
        g.bois_rompu(P, axes @ v3(-long / 2, 0, 0), axes @ v3(long / 2, 0, 0), large, 0.055, n, graine + 70 + k, dehors=axes[:, 2], rompus=(True, k % 3 != 0), eclats=0.24, variation=tirage.uniform(0.2, 0.8))
        F.ajouter(P, (x, yy, 0.028 + (0.085 if k == 1 else 0.0)))
    for k in range(20 if n == 0 else 0):
        a, d = tirage.uniform(0, 6.3), tirage.uniform(0, 1.0) ** 0.6
        c, long, gros = v3(xc + 1.25 * d * math.cos(a), 1.05 + 1.75 * d * math.sin(a), 0.012), tirage.uniform(0.10, 0.30), tirage.uniform(0.012, 0.028)
        s = tirage.uniform(0, 6.3)
        dans, cote = v3(math.cos(s), math.sin(s), tirage.uniform(-0.05, 0.22)), v3(-math.sin(s), math.cos(s), 0)
        # Un éclat : deux pointes, une arête au-dessus.
        a, b, p, q = c - dans * long / 2, c + dans * long / 2, c + cote * gros, c - cote * gros
        arete, dv = c + (0, 0, gros * 1.1), tirage.uniform(0, 1.5)
        for trois in ((a, q, arete), (q, b, arete), (b, p, arete), (p, a, arete)):
            F.plaque(trois, "bois_clair", [(float((m - c) @ dans) + dv, 0.10 + float((m - c) @ cote) + float(m[2])) for m in trois], tirage.uniform(0.3, 0.8), 0.3)


# ---------- Les boulets de pierre ----------

BOULET = 0.24  # le rayon d'un boulet


def _boule_taillee(n, r, graine, couche="pierre_taille", variation=None) -> Forme:
    """Une pierre arrondie au pic, de rayon r autour de l'origine : jamais une sphère, des méplats y restent, et rien n'en passe le rayon.
    `n` : 0, trois cent vingt faces ; 1, quatre-vingts ; 2, vingt."""
    tirage, P = random.Random(graine * 53 + 11), Forme()
    f = (1 + math.sqrt(5)) / 2
    points = [g.unitaire(v3(*p)) for p in ((-1, f, 0), (1, f, 0), (-1, -f, 0), (1, -f, 0), (0, -1, f), (0, 1, f), (0, -1, -f), (0, 1, -f), (f, 0, -1), (f, 0, 1), (-f, 0, -1), (-f, 0, 1))]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(2 - n):
        milieux, plus = {}, []
        for a, b, c in faces:
            m = []
            for i, j in ((a, b), (b, c), (c, a)):
                cle = (min(i, j), max(i, j))
                if cle not in milieux:
                    milieux[cle] = len(points)
                    points.append(g.unitaire(points[i] + points[j]))
                m.append(milieux[cle])
            plus += [(a, m[0], m[2]), (b, m[1], m[0]), (c, m[2], m[1]), tuple(m)]
        faces = plus
    tourne = _axes(*(tirage.uniform(0, 6.3) for _ in range(3)))
    meplats = [(g.unitaire(v3(*(tirage.gauss(0, 1) for _ in range(3)))), tirage.uniform(0.90, 0.965)) for _ in range(9)]
    grains = random.Random(graine + 7)
    for p in points:
        p = tourne @ p
        for d, plan in meplats if n < 2 else ():
            p = p - d * max(0.0, float(p @ d) - plan)
        P.sommet(p * r * (1 - grains.uniform(0, 0.022) * (n < 2)))
    v = tirage.uniform(0.2, 0.95) if variation is None else variation
    for t in faces:
        P.face(t, couche, [(0, 0)] * 3, v, 0.12, True)
    _une_pierre(P, couche, (r, r, r), tirage, 0)
    return P


def boulet(F, n, graine):
    """Un boulet de pierre pour la fronde, son centre à l'origine."""
    F.ajouter(_boule_taillee(n, BOULET, graine, variation=0.6))


def tas_de_boulets(F, n, graine):
    """Une quinzaine de pierres prêtes pour la machine : des boulets empilés là où ils tiennent, au bord des moellons encore bruts, un boulet qui
    a roulé à part."""
    tirage, terre, poses = random.Random(graine), _Terre(), []
    if n == 2:
        for k, (x, y, z, r) in enumerate(((0.35, 0.06, 0.24, 0.35), (-0.22, 0.32, 0.25, 0.35), (-0.15, -0.34, 0.23, 0.34), (0.01, 0.0, 0.76, 0.29))):
            F.ajouter(_boule_taillee(2, r, graine + k), (x, y, z))
        return
    pied = [(0.02, 0.03)] + [(0.455 * math.cos(q), 0.455 * math.sin(q)) for q in (0.35 + math.pi / 3 * i for i in range(6))]
    creux = [(0.27 * math.cos(q), 0.27 * math.sin(q)) for q in (0.35 + math.pi / 6 + 2 * math.pi / 3 * i for i in range(3))]
    for k, (x, y) in enumerate([*pied, *creux, (0.01, 0.0), (0.80, -0.42)]):
        r = tirage.uniform(0.205, 0.24)
        x, y = x + tirage.uniform(-0.025, 0.025), y + tirage.uniform(-0.025, 0.025)
        portent = [(c, r + q) for c, q in poses if k > 6 and math.dist((x, y), c[:2]) < r + q]
        z = max([r - tirage.uniform(0.02, 0.05)] + [c[2] + math.sqrt(d ** 2 - math.dist((x, y), c[:2]) ** 2) for c, d in portent])
        poses.append(((x, y, z), r))
        P = _boule_taillee(n + 1, r, graine + k)
        if portent:
            F.ajouter(P, (x, y, z))
        else:
            terre.planter(F, P, x, y, z + r)
    for k, (x, y, r) in enumerate(((-0.70, 0.30, 0.17), (-0.62, -0.38, 0.15), (0.16, 0.76, 0.18), (0.70, 0.36, 0.14), (-0.10, -0.76, 0.16), (0.42, -0.70, 0.11))[: (6, 5)[n]]):
        P, axes = _roc((r, r * tirage.uniform(0.65, 0.9), r * tirage.uniform(0.55, 0.8)), graine + 30 + k, ("moellons", "rempart", "pierre_taille")[k % 3], 2 if n == 0 else 0), _axes(tirage.uniform(0, 6.3), tirage.uniform(-0.3, 0.3), tirage.uniform(-0.3, 0.3))
        P.points = [axes @ p for p in P.points]
        terre.planter(F, P, x, y, r * tirage.uniform(0.9, 1.3))


# ---------- Le trébuchet ----------

AXE = 6.2          # la hauteur de l'axe où bascule la verge
BRAS = 8.25        # de l'axe au bout de l'ergot où s'enfile la fronde
FRONDE = 5.2       # de l'ergot au milieu de la poche
AUGE = 0.29        # le dessus du fond de la goulotte


def _cheville(F, ou, dehors, r=0.026, h=0.03, graine=0):
    """Le bout d'une cheville de chêne qui dépasse d'un assemblage."""
    c, d = v3(*ou), g.unitaire(v3(*dehors))
    _tube(F, [c - d * 0.01, c + d * h], [r, r * 0.9], 5, "poutre", graine=graine, bouts=(False, True), couche_bout="bois_clair", variation=0.0)


def _ceinture(F, contour, large, ep, graine=0, couche="fer", usure=0.35, bombe=False):
    """Un lien serré autour de plusieurs bois. `contour(s)` : les points de leur enveloppe, à l'abscisse s du lien, comptée depuis son
    milieu ; ils tournent dans le sens qui met le dehors dehors. `bombe` : une corde, sans arêtes."""
    v = random.Random(graine).random()
    profil = ((-large / 2, 0.0), (0.0, ep), (large / 2, 0.0)) if bombe else ((-large / 2, 0.0), (-large / 2, ep), (large / 2, ep), (large / 2, 0.0))
    tours = []
    for s, sort in profil:
        points = [v3(*p) for p in contour(s)]
        centre = sum(points) / len(points)
        tours.append([F.sommet(p + g.unitaire(p - centre) * sort) for p in points])
    k, parcours = len(tours[0]), [0.0]
    for i in range(k):
        parcours.append(parcours[-1] + math.dist(F.points[tours[0][i]], F.points[tours[0][(i + 1) % k]]))
    haut = 0.0
    for a, b in zip(tours, tours[1:]):
        long = math.dist(F.points[a[0]], F.points[b[0]])
        for i in range(k):
            j = (i + 1) % k
            F.face((a[i], a[j], b[j], b[i]), couche, ((parcours[i], haut), (parcours[i + 1], haut), (parcours[i + 1], haut + long), (parcours[i], haut + long)), v, usure, bombe)
        haut += long


def trebuchet_bati(F, n, graine):
    """La charpente d'un trébuchet : deux semelles, leurs traverses, deux chevalets étayés de trois côtés, et entre eux le vide où passent la
    verge et sa huche. Derrière, le treuil qui la ramène ; au sol, la goulotte où glisse le boulet. Elle tire vers -y."""
    tirage = random.Random(graine)
    bas, haut, ouvre = 0.26, 5.98, 3.30
    jambe = lambda z: ouvre - (ouvre - 0.15) * (z - bas) / (haut - bas)  # de combien une jambe s'écarte de l'aplomb de l'axe

    def bois(a, b, l, e, k, dehors=(0, 0, 1), m=n, pas=9.0, **options):
        g.poutre(F, a, b, l, e, m, graine + k, dehors=dehors, dos=True, pas=pas, **options)
    treuil = v3(0, 3.24, 1.12)
    if n == 2:
        for s in (-1, 1):
            bois((s * 0.95, -4.0, 0.07), (s * 0.95, 4.0, 0.07), 0.34, 0.42, s)
            for sens in (-1, 1):
                bois((s * 0.95, sens * ouvre, bas), (s * 0.95, sens * 0.15, haut), 0.30, 0.27, 5 + s, dehors=(s, 0, 0))
                bois((s * 1.98, sens * 1.55, 0.2), (s * 1.10, sens * 1.55, 3.35), 0.19, 0.19, 9 + s, dehors=(0, sens, 0))
            bois((s * 0.95, 0, bas), (s * 0.95, 0, AXE), 0.26, 0.24, 13 + s, dehors=(s, 0, 0))
            bois((s * 1.14, -2.6, 2.05), (s * 1.14, 2.6, 2.05), 0.22, 0.14, 15 + s, dehors=(s, 0, 0))
            bois((s * 0.95, -0.5, AXE - 0.18), (s * 0.95, 0.5, AXE - 0.18), 0.32, 0.36, 17 + s)
        for y in (-1.55, 1.55):
            bois((-2.1, y, 0.06), (2.1, y, 0.06), 0.27, 0.34, 20)
        bois((-1.6, *treuil[1:]), (1.6, *treuil[1:]), 0.30, 0.30, 22)
        return

    # Au sol : deux semelles, cinq traverses entaillées dedans.
    for s in (-1, 1):
        bois((s * 0.95, -4.0, 0.07), (s * 0.95, 4.0, 0.07 + tirage.uniform(-0.01, 0.01)), 0.34, 0.42, 1 + s, pas=2.0, biseau=0.025)
    for k, (y, demi) in enumerate(((-3.62, 1.36), (-1.55, 2.10), (0.0, 2.04), (1.55, 2.10), (3.62, 1.32))):
        bois((-demi + tirage.uniform(0, 0.06), y, 0.05), (demi - tirage.uniform(0, 0.06), y + tirage.uniform(-0.03, 0.03), 0.05), 0.27, 0.37, 5 + k, dehors=(0, 0, 1), biseau=0.022)

    # Deux chevalets : une jambe devant, une derrière, un poteau, deux moises au-dehors, deux écharpes.
    for s in (-1, 1):
        for sens in (-1, 1):
            ep = 0.27 if sens < 0 else 0.25  # d'épaisseurs inégales : leurs flancs ne sont pas dans le même plan là où ils se joignent
            bois((s * 0.95, sens * ouvre, bas), (s * 0.95, sens * 0.15, haut), 0.29, ep, 10 + s + 3 * sens, dehors=(s, 0, 0), pas=1.7, biseau=0.024)
            bois((s * 0.95, sens * 1.62, bas), (s * 0.95, sens * 0.05, 3.45), 0.19, 0.19, 20 + s + 3 * sens, dehors=(s, 0, 0), bouts=(False, False))
            # L'étai du flanc, du bout de sa traverse à la jambe.
            y = sens * 1.55
            z = bas + (ouvre - 1.55) / (ouvre - 0.15) * (haut - bas)
            bois((s * 2.00, y, 0.20), (s * 1.06, y, z), 0.19, 0.18, 30 + s + 3 * sens, dehors=(0, sens, 0), bouts=(False, True))
        bois((s * 0.95, 0, bas), (s * 0.95, 0, haut - 0.05), 0.25, 0.22, 40 + s, dehors=(s, 0, 0), pas=2.2, biseau=0.022, bouts=(False, False))
        bois((s * 1.96, 0, 0.20), (s * 1.05, 0, 4.72), 0.19, 0.18, 44 + s, dehors=(0, -1, 0), bouts=(False, True))
        for k, (z, passe) in enumerate(((2.05, 0.30), (4.05, 0.28))):
            demi = jambe(z) + passe
            bois((s * 1.145, -demi - tirage.uniform(0, 0.1), z), (s * 1.145, demi + tirage.uniform(0, 0.1), z + tirage.uniform(-0.03, 0.03)), 0.21, 0.13, 50 + 2 * k + s, dehors=(s, 0, 0), pas=2.4)
        # Le palier : un billot en travers des trois bois, creusé pour l'essieu, son étrier de fer par-dessus.
        bois((s * 0.95, -0.52, AXE - 0.19), (s * 0.95, 0.52, AXE - 0.19), 0.33, 0.36, 60 + s, biseau=0.035)
        r = 0.158
        arc = [(-0.34, -0.01), (-r, -0.01)] + [(-r * math.cos(q), r * math.sin(q)) for q in ((math.pi * i / 5 for i in range(1, 5)) if n == 0 else (math.pi / 2,))] + [(r, -0.01), (0.34, -0.01)]
        for (y0, z0), (y1, z1) in zip(arc, arc[1:]):
            d = g.unitaire(v3(0, z0 - z1, y1 - y0))
            c = [v3(s * 0.95 + a * 0.055, y, AXE + z) for y, z, a in ((y0, z0, -1), (y0, z0, 1), (y1, z1, 1), (y1, z1, -1))]
            F.plaque([p + d * 0.02 for p in c], "fer", [(p[0], p[1]) for p in c], 0.5, 0.4)
            for a, ordre in ((1, 1), (-1, -1)):
                p, q = v3(s * 0.95 + a * 0.055, y0, AXE + z0), v3(s * 0.95 + a * 0.055, y1, AXE + z1)
                coins = [p, q, q + d * 0.02, p + d * 0.02][::ordre]
                F.plaque(coins, "fer", [(c_[1], c_[2]) for c_ in coins], 0.45, 0.4)
        if n == 0:
            for y in (-0.27, 0.27):
                _clou(F, (s * 0.95, y, AXE + 0.008), (0, 0, 1), 0.034, 0.028)
            # Les chevilles des assemblages, et les frettes qui serrent le haut des jambes.
            for sens in (-1, 1):
                for z in (2.05, 4.05):
                    for d in (-0.05, 0.05):
                        _cheville(F, (s * 1.21, sens * jambe(z) + d, z + d), (s, 0, 0), graine=graine + 70)
                _cheville(F, (s * 1.085, sens * 1.55 + 0.04, 3.05), (s, 0, 0.1), graine=graine + 71)
                p, travers = v3(s * (1.092 if sens < 0 else 1.082), sens * jambe(5.30), 5.30), g.unitaire(v3(0, haut - bas, sens * (ouvre - 0.15))) * 0.135
                g.poutre(F, p - travers, p + travers, 0.085, 0.014, 1, graine + 72, dehors=(s, 0, 0), couche="fer", usure=0.4)
            _cheville(F, (s * 1.21, 0.0, 2.05), (s, 0, 0), graine=graine + 73)
            _cheville(F, (s * 1.21, 0.02, 4.05), (s, 0, 0), graine=graine + 74)
    # Ce qui lie les deux chevalets : en bas seulement, la huche balaie tout le reste.
    for k, sens in enumerate((-1, 1)):
        y = sens * (jambe(2.45) + 0.235)
        bois((-1.24, y, 2.45), (1.24, y, 2.45 + tirage.uniform(-0.02, 0.02)), 0.20, 0.16, 80 + k, dehors=(0, sens, 0))
        if n == 0:
            for s in (-1, 1):
                _cheville(F, (s * 0.95, y + sens * 0.08, 2.45), (0, sens, 0), graine=graine + 82)
    # Des échelons de frêne au travers de la jambe de gauche : on monte graisser l'axe.
    for k in range((15, 0)[n]):
        z = 0.72 + 0.335 * k
        y = -jambe(z)
        _tube(F, [(-0.95 - 0.36, y, z), (-0.95 + 0.30, y, z + 0.01)], [0.024, 0.021], 4, "poutre", graine=graine + 90 + k, variation=tirage.uniform(0.75, 1.0), usure=0.5)

    # Le treuil : un tambour que des barres font tourner, son câble enroulé, le croc qu'on passera à l'anneau de la verge.
    for s in (-1, 1):
        bois((s * 0.95, treuil[1] - 0.24, treuil[2] - 0.02), (s * 0.95, treuil[1] + 0.20, treuil[2] - 0.02), 0.24, 0.36, 100 + s, dehors=(0, 0, 1), biseau=0.03)
    _tube(F, [treuil + (x, 0, 0) for x in (-1.72, -0.55, 0.55, 1.72)] if n == 0 else [treuil - (1.72, 0, 0), treuil + (1.72, 0, 0)], [0.135, 0.125, 0.125, 0.135] if n == 0 else [0.135, 0.135], (9, 6)[n], "poutre", graine=graine + 103, couche_bout="bois_clair", variation=0.55)
    for s in (-1, 1):
        if n == 0:
            _frette(F, treuil + (s * 1.66, 0, 0), (1, 0, 0), 0.133, 0.05, 0.014, 9, graine + 104)
            _frette(F, treuil + (s * 1.22, 0, 0), (1, 0, 0), 0.128, 0.05, 0.014, 9, graine + 105)
        for k, a in enumerate((0.45, 2.02) if s < 0 else (1.05, 2.58)):
            d = v3(0, math.cos(a), math.sin(a))
            m, long = treuil + (s * (1.38 + 0.11 * k), 0, 0), 0.78 + tirage.uniform(-0.06, 0.05)
            _tube(F, [m - d * long, m + d * long], [0.038, 0.030], 5, "poutre", graine=graine + 110 + k + 3 * s, variation=tirage.uniform(0.75, 1.0), usure=0.6)
    if n == 0:
        _tour_de_corde(F, 0, treuil + (-0.10, 0, 0), (1, 0, 0), 0.125, 8, graine + 116, 0.021, cotes=9)
    else:
        _tube(F, [treuil - (0.30, 0, 0), treuil + (0.10, 0, 0)], [0.155, 0.155], 6, "toile", graine=graine + 116, variation=0.3)
    depart, repos = treuil + (0.10, 0.10, 0.12), v3(0.34, jambe(2.45) + 0.36, 2.58)
    _tube(F, _pendue(depart, repos, 0.10, 4 if n == 0 else 1), [0.020] * (5 if n == 0 else 2), (5, 3)[n], "toile", graine=graine + 117, bouts=(False, False), variation=0.3)
    croc = [(0.0, 0.05), (0.0, -0.10), (0.05, -0.20), (0.12, -0.21), (0.16, -0.14)] if n == 0 else [(0.0, 0.05), (0.02, -0.20), (0.15, -0.16)]
    _tube(F, [repos + (a, 0.0, b - 0.02) for a, b in croc], [0.019, 0.019, 0.020, 0.016, 0.007] if n == 0 else [0.02, 0.02, 0.01], (5, 3)[n], "fer", graine=graine + 118, bouts=(True, False), usure=0.5)

    # La goulotte : trois madriers polis par les pierres, deux joues qui s'évasent.
    y0, y1 = -1.15, 4.10
    for k, x in enumerate((-0.235, 0.0, 0.235)):
        g.planche(F, (x, y0 + tirage.uniform(-0.10, 0.12), AUGE - 0.025 + tirage.uniform(-0.006, 0.004)), (x, y1 + tirage.uniform(-0.14, 0.05), AUGE - 0.025), 0.225, 0.05, n, graine + 120 + k, dehors=(0, 0, 1), couche="poutre", dos=n == 0, usure=0.5, pas=2.6, variation=0.55 + 0.15 * k)
    for s in (-1, 1):
        g.planche(F, (s * 0.395, y0 + tirage.uniform(-0.1, 0.1), AUGE + 0.085), (s * 0.395, y1 + tirage.uniform(-0.2, 0.0), AUGE + 0.085), 0.21, 0.045, n, graine + 125 + s, dehors=(-s, 0, 0.42), couche="poutre", dos=True, usure=0.3, pas=2.6)
        if n == 0:
            for y in (-0.62, 0.9, 2.6, 3.86):  # les taquets qui tiennent les joues
                g.poutre(F, (s * 0.50, y, 0.20), (s * 0.455, y + 0.01, AUGE + 0.17), 0.07, 0.05, 1, graine + 130, dehors=(s, 0, 0), dos=True)
    # Les pierres qui calent les semelles, les pieux qui les empêchent de reculer.
    for k, (x, y, r) in enumerate(((-1.22, -3.72, 0.20), (1.20, 3.40, 0.18), (-1.23, 2.60, 0.16), (1.24, -2.85, 0.21), (1.26, 0.72, 0.15))):
        P = _roc((r, r * 0.8, r * 0.62), graine + 140 + k, "moellons" if k % 2 else "pierre_enduite", 2 if n == 0 else 0, variation=0.3)
        _poser(F, P, (x, y, 0.03), _axes(tirage.uniform(0, 6.3), tirage.uniform(-0.2, 0.2), tirage.uniform(-0.2, 0.2)))
    for k, (x, y) in enumerate(((-0.95, 4.12), (0.95, 4.12), (-1.20, -4.02), (1.19, -4.05))):
        _tube(F, [(x + tirage.uniform(-0.05, 0.05), y + 0.02, -0.25), (x, y + (0.10 if y > 0 else -0.06), 0.62 + tirage.uniform(-0.08, 0.1))], [0.062, 0.055], (6, 4)[n], "rondins", graine=graine + 150 + k, couche_bout="bois_clair", bouts=(False, True))


def _verge(y):
    """L'axe de la verge à l'abscisse y, puis son rayon : un tronc qui s'amincit et ploie à peine vers son bout."""
    return v3(0.018 * math.sin(0.55 * y), y, 0.020 * math.sin(0.8 * y) - 0.0011 * max(0.0, y) ** 2), float(np.interp(y, (-2.8, 0.0, 3.0, 6.0, 8.2), (0.255, 0.265, 0.205, 0.135, 0.085)))


SOUS_L_AXE = -float(_verge(8.2)[0][2])  # de combien l'ergot est plus bas que l'axe, verge couchée
# Ce dont le long bras s'abaisse, armé : le boulet est alors posé au fond de la goulotte et la fronde couchée derrière lui.
ARMEE = math.asin((AXE - AUGE - BOULET) / math.hypot(BRAS, SOUS_L_AXE)) - math.atan2(SOUS_L_AXE, BRAS)


def _jumelle(s):
    """Les deux bouts d'un bois qui double la verge là où elle force, dessus (s = 1) ou dessous (s = -1)."""
    return [_verge(y)[0] + (0, 0, s * (_verge(y)[1] + 0.045)) for y in (-2.62, 4.07 if s > 0 else 3.72)]


def _autour_de_la_verge(y, jeu=0.0):
    """Ce que suit un lien tendu autour de la verge et de ses jumelles, à l'abscisse y : leurs quatre coins, et le rond du tronc entre eux."""
    c, r = _verge(y)
    tour = []
    for s in (1, -1):
        a, b = _jumelle(s)
        large, haut = 0.099, s * float((a + (b - a) * ((y - a[1]) / (b[1] - a[1])) - c)[2]) + 0.069
        q = math.atan2(haut, large) - math.acos(min(1.0, r / math.hypot(large, haut)))
        tour.append([(large, s * haut), (r * math.cos(q), s * r * math.sin(q))])
    droite = [*tour[0], (r, 0.0), *tour[1][::-1]]
    return [c + (x * (1 + jeu / r), 0, z * (1 + jeu / r)) for x, z in [*droite, *((-x, z) for x, z in droite[::-1])]]


def trebuchet_verge(F, n, graine):
    """La verge d'un trébuchet, couchée le long de y, son essieu à l'origine : le long bras et son ergot vers +y, la huche pleine de pierres prise au
    bras court, vers -y. La huche est close et fait corps avec elle : elle se tient quel que soit l'angle. La fronde, qui fouette, est une
    pièce à part."""
    tirage = random.Random(graine)
    ys = (-2.80, -1.4, 0.0, 1.3, 2.6, 3.9, 5.1, 6.2, 7.2, 8.02) if n == 0 else (-2.80, 0.0, 3.0, 6.0, 8.02) if n == 1 else (-2.80, 8.1)
    _tube(F, [_verge(y)[0] for y in ys], [_verge(y)[1] * (1 + (tirage.uniform(-0.03, 0.03) if n == 0 else 0)) for y in ys], (10, 6, 4)[n], "poutre", graine=graine, variation=0.5, bouts=(n < 2, True))
    x0, y0, y1, z0, z1 = 0.64, -2.72, -0.98, -0.86, 0.80  # la huche : sa demi-largeur, ses deux bouts, son bas, son haut
    tete = v3(0, BRAS, -SOUS_L_AXE)
    if n == 2:
        g.bloc(F, -x0 + 0.04, x0 - 0.04, y0, y1, z0, z1, 2, graine + 1, couche="poutre", faces="agdhfb", variation=0.55)
        _tube(F, [(-1.28, 0, 0), (1.28, 0, 0)], [0.14, 0.14], 4, "poutre", graine=graine + 2, bouts=(False, False))
        return

    # L'essieu, serré dans le tronc, et ses fusées ferrées là où elles tournent dans les paliers.
    _tube(F, [(-1.30, 0, 0), (1.30, 0, 0)], [0.132, 0.132], (9, 6)[n], "poutre", graine=graine + 5, couche_bout="fer", variation=0.35)
    if n == 0:
        for s in (-1, 1):
            _frette(F, (s * 0.95, 0, 0), (1, 0, 0), 0.128, 0.36, 0.010, 9, graine + 6)
            _frette(F, (s * 0.40, 0, 0), (1, 0, 0), 0.130, 0.10, 0.030, 9, graine + 7)
    # Les jumelles doublent le tronc là où il force, serrées avec lui par des fers et des cordes.
    for s in (-1, 1):
        g.poutre(F, *_jumelle(s), 0.21, 0.15, n, graine + 8 + s, dehors=(0, 0, s), dos=True, pas=2.2, biseau=0.022, variation=0.25)
    for k, y in enumerate((-0.72, 0.50, 2.05, 3.42) if n == 0 else ()):
        _ceinture(F, lambda s, y=y: _autour_de_la_verge(y + s, 0.002), 0.085, 0.017, graine + 12 + k)
    for k, y in enumerate((1.25, 2.80) if n == 0 else ()):
        for q in range(3):
            _ceinture(F, lambda s, y=y + 0.040 * (q - 1): _autour_de_la_verge(y + s, 0.0), 0.044, 0.026, graine + 20 + k, couche="toile", usure=0.2, bombe=True)
    for k, y in enumerate((4.75, 6.30) if n == 0 else ()):
        c, r = _verge(y)
        _tour_de_corde(F, 0, c, _verge(y + 0.1)[0] - c, r - 0.004, 3, graine + 26 + k, 0.018, cotes=10)
    if n:
        for y in (0.50, 2.05, 3.42):
            _ceinture(F, lambda s, y=y: _autour_de_la_verge(y + s, 0.004), 0.10, 0.02, graine + 12, bombe=True)
        c, r = _verge(5.2)
        _frette(F, c, (0, 1, 0), r, 0.16, 0.02, 6, graine + 13, couche="toile", bombe=True)

    # La huche : un bâti de bois équarri, des madriers à claire-voie qui affleurent presque ses montants, et les pierres qu'on voit entre eux.
    def bois(a, b, l, e, k, dehors, m=n, **options):
        g.poutre(F, a, b, l, e, m, graine + 40 + k, dehors=dehors, dos=True, pas=9, **options)
    cage = len(F.points)
    c, creux_, ep_ = 0.075, 0.055, 0.045  # la demi-épaisseur des montants, ce dont ils dépassent les madriers, l'épaisseur de ceux-ci
    for s in (-1, 1):
        for q, z in enumerate((z0 + c, z1 - c)):
            bois((s * (x0 - c), y0 + 0.02, z), (s * (x0 - c), y1 - 0.02, z), 0.14, 0.14, 2 * q + s, (s, 0, 0), bouts=(False, False))
        for q, y in enumerate((y0 + c, (y0 + y1) / 2 + 0.03, y1 - c)):
            bois((s * (x0 - c + 0.008), y, z0 - 0.03), (s * (x0 - c + 0.008), y, z1 + 0.03), 0.15 if q != 1 else 0.13, 0.15, 6 + 2 * q + s, (s, 0, 0))
    for q, (y, sort) in enumerate(((y0 + c, -1), (y1 - c, 1))):
        for r, z in enumerate((z0 + c + 0.01, z1 - c - 0.01)):
            bois((-x0 + 0.02, y + sort * 0.012, z), (x0 - 0.02, y + sort * 0.012, z), 0.13, 0.15, 14 + 2 * q + r, (0, sort, 0), bouts=(False, False))
    F.creux.update((i, 0.94) for i in range(cage, len(F.points)))  # leurs bouts sont pris les uns dans les autres : l'ombre qu'ils y ont n'est pas la leur
    fx, b0, b1, d0, d1 = x0 - creux_, y0 + creux_, y1 - creux_, z0 + creux_, z1 - creux_  # le nu des madriers, sur les six côtés
    dans = ep_ + 0.004
    g.bloc(F, -fx + dans, fx - dans, b0 + dans, b1 - dans, d0 + dans, d1 - dans, 2, graine + 60, couche="moellons", faces="agdhfb", variation=0.35)
    planches_, jours = len(F.points), []  # où une pierre passe entre deux madriers : le bord du jour, sa longueur, le côté qu'il regarde

    def claire_voie(origine, long, large, normale, combien, k, creuse=None):
        """Des madriers le long de `long`, rangés en travers de `large`, un jour inégal entre deux. `creuse` : ce que la verge y prend."""
        o, l, w, d = v3(*origine), v3(*long), v3(*large), v3(*normale)
        pas, bord = float(np.linalg.norm(w)) / combien, 0.0
        for i in range(combien):
            jour = tirage.choice((0.035, 0.07, 0.11, 0.13)) if i < combien - 1 else 0.0
            fin = float(np.linalg.norm(w)) if i == combien - 1 else pas * (i + 1) + tirage.uniform(-0.03, 0.03)
            ep, m, v = fin - jour - bord, o + g.unitaire(w) * ((bord + fin - jour) / 2), tirage.uniform(0.1, 0.9)
            coupes = [(0.0, 1.0)]
            if creuse and abs(float(m @ g.unitaire(w))) < creuse + ep / 2:
                moitie = 0.5 - creuse * 0.72 / float(np.linalg.norm(l))
                coupes = [(0.0, moitie), (1 - moitie, 1.0)]
            for a, b in coupes:
                g.poutre(F, m + l * a - d * (ep_ / 2 + tirage.uniform(0.0, 0.010)), m + l * b - d * (ep_ / 2 + tirage.uniform(0.0, 0.010)), ep, ep_, n, graine + 70 + 8 * k + i, dehors=d, couche="poutre", dos=n == 0, pas=9, biseau=0.012, variation=v, usure=0.25,
                         bouts=(False, False))
            if jour > 0.06:
                jours.append((o + g.unitaire(w) * (fin - jour / 2), l, d))
            bord = fin
    claire_voie((fx, b0, d0), (0, b1 - b0, 0), (0, 0, d1 - d0), (1, 0, 0), 5, 0)
    claire_voie((-fx, b0, d0), (0, b1 - b0, 0), (0, 0, d1 - d0), (-1, 0, 0), 5, 1)
    claire_voie((-fx, b0, d0), (2 * fx, 0, 0), (0, 0, d1 - d0), (0, -1, 0), 5, 2)
    claire_voie((-fx, b1, d0), (2 * fx, 0, 0), (0, 0, d1 - d0), (0, 1, 0), 4, 3, creuse=0.34)
    claire_voie((-fx, b0, d1), (2 * fx, 0, 0), (0, b1 - b0, 0), (0, 0, 1), 5, 4)
    claire_voie((-fx, b0, d0), (2 * fx, 0, 0), (0, b1 - b0, 0), (0, 0, -1), 5, 5)
    F.creux.update((i, tirage.uniform(0.74, 0.82)) for i in range(planches_, len(F.points)))
    for k, (o, l, d) in enumerate(jours if n == 0 else ()):
        for q in range(2):
            ou = o + l * ((q + tirage.uniform(0.2, 0.8)) / 2)
            if abs(d[1]) > 0.5 and math.hypot(ou[0], ou[2]) < 0.44:
                continue
            r = tirage.uniform(0.09, 0.15)
            _poser(F, _roc((r, r * tirage.uniform(0.7, 0.95), r * tirage.uniform(0.6, 0.85)), graine + 130 + 3 * k + q, tirage.choice(("moellons", "rempart")), 0, 0.35, variation=tirage.uniform(0.0, 0.6)), ou - d * (r * 0.55), _axes(*(tirage.uniform(0, 6.3) for _ in range(3))))
    # Deux étriers de fer ceignent la huche et la pendent à la verge.
    for k, y in enumerate((y0 + 0.44, y1 - 0.42)):
        e = x0 + 0.004
        for a, b, d in (((-e, y, z0 - 0.02), (-e, y, z1 + 0.02), (-1, 0, 0)), ((e, y, z0 - 0.02), (e, y, z1 + 0.02), (1, 0, 0)), ((-e, y, z1 + 0.012), (e, y, z1 + 0.012), (0, 0, 1)), ((-e, y, z0 - 0.012), (e, y, z0 - 0.012), (0, 0, -1))):
            g.poutre(F, a, b, 0.085, 0.016, 1, graine + 180 + k, dehors=d, couche="fer", dos=n == 0, usure=0.4, bouts=(False, False))
            for t_ in (0.10, 0.36, 0.64, 0.90) if n == 0 else ():
                _clou(F, v3(*a) * (1 - t_) + v3(*b) * t_ + v3(*d) * 0.008, d, 0.026, 0.020)

    # Le bout du long bras : sa virole, l'ergot où glisse la boucle, l'anneau où se prend le croc du treuil.
    c8, r8 = _verge(7.86)
    _frette(F, c8, (0, 1, 0.0), r8 - 0.002, 0.30, 0.014, (10, 6)[n], graine + 190, chants=n == 0)
    ergot = [_verge(7.95)[0] + (0, 0, 0.0), (0, 8.12, tete[2] + 0.002), (0, BRAS, tete[2] + 0.018), (0, BRAS + 0.13, tete[2] + 0.062)]
    _tube(F, ergot if n == 0 else [ergot[0], ergot[-1]], [0.034, 0.030, 0.024, 0.012] if n == 0 else [0.034, 0.014], (6, 4)[n], "fer", graine=graine + 191, bouts=(False, True), usure=0.6)
    if n == 0:
        c, r = _verge(7.20)
        _frette(F, c, (0, 1, 0), r - 0.002, 0.09, 0.016, 10, graine + 192)
        _tube(F, [c + (0.0, 0.085 * math.sin(q), -r - 0.075 + 0.085 * math.cos(q)) for q in (2 * math.pi * i / 9 for i in range(10))], [0.013] * 10, 4, "fer", graine=graine + 193, bouts=(False, False), usure=0.5)
    if n == 0:
        _tour_de_corde(F, 0, _verge(7.63)[0], (0, 1, 0), _verge(7.63)[1] - 0.004, 2, graine + 206, 0.019, cotes=10)


def trebuchet_fronde(F, n, graine):
    """La fronde d'un trébuchet, pendue vers -z au bout de la verge, qui est à l'origine : deux cordes, et la poche de cuir où l'on couche le
    boulet, son centre à `FRONDE` mètres. Couchée dans la goulotte, son côté +y est dessous."""
    sens, travers = v3(0, 0, -1), v3(0, 1, 0)
    poche = sens * FRONDE
    if n == 2:
        for s in (-1, 1):
            _tube(F, [(0, 0, 0), poche + (s * 0.2, 0, 0)], [0.028, 0.028], 3, "toile", graine=graine + 3, bouts=(False, False), variation=0.3)
        g.bloc(F, -0.22, 0.22, -0.2, 0.2, poche[2] - 0.2, poche[2] + 0.2, 2, graine + 4, couche="toile", faces="agdhfb", variation=0.1)
        return

    def cuir(u, v):
        """La poche : une bande qui fait le tour du boulet par le côté opposé à la verge, plus haute en son milieu."""
        q, bout = math.pi * (u - 0.5) * 1.12, max(0.0, abs(u - 0.5) - 0.36) / 0.14
        rayon, demi = BOULET + 0.035, (0.105 + 0.085 * math.cos(math.pi * (u - 0.5)) ** 2) * (1 - 0.75 * bout)
        serre = 1 - 0.35 * (2 * v - 1) ** 2 * (1 - bout)
        return poche + sens * (rayon * math.cos(q) * serre - 0.22 * bout) + (rayon * math.sin(q) * serre, 0, 0) + travers * ((2 * v - 1) * demi)
    _peau(F, n, "cuir", cuir, (12, 5)[n], (4, 2)[n], None, graine + 210, 0.45, uv=lambda u, v: (0.05 + 0.9 * u, 0.15 + 0.6 * v))
    for s, depart in ((-1, v3(-0.05, 0, 0.02)), (1, v3(0.012, 0, 0.02))):
        noeud, k = cuir(0.5 + 0.5 * s, 0.5) + sens * 0.03, 7 if n == 0 else 3
        _tube(F, [depart * (1 - q) + noeud * q + travers * (0.36 * q * (1 - q)) + (0.03 * s * math.sin(math.pi * q), 0, 0) for q in (i / k for i in range(k + 1))], [0.018] * (k + 1), (5, 3)[n], "toile", graine=graine + 200 + s, bouts=(False, True), variation=0.35)
        if n == 0:
            _tour_de_corde(F, 0, noeud - sens * 0.07, sens, 0.026, 3, graine + 203 + s, 0.013)
    if n == 0:
        _tube(F, [(0.045 * math.cos(q), 0.03, 0.018 + 0.045 * math.sin(q)) for q in (2 * math.pi * i / 8 for i in range(9))], [0.011] * 9, 4, "fer", graine=graine + 207, bouts=(False, False), usure=0.5)


def corde_tendue(F, n, graine):
    """Un mètre de grosse corde, debout sur l'origine : on l'étire de ce qu'il en faut entre un treuil et ce qu'il tire."""
    _tube(F, [(0, 0, 0), (0, 0, 1)], [0.024, 0.024], (6, 4, 3)[n], "toile", graine=graine, bouts=(False, False), variation=0.3)


# ---------- Ce qu'on fait du terrain ----------

CREUX_DU_SOL = 3.3  # de combien les flancs d'un terre-plein s'enfoncent sous son dessus


def terre_plein(F, n, graine):
    """De quoi asseoir un trébuchet sur une pente : un carré de terre battue que retiennent des troncs couchés, croisés à leurs bouts comme ceux
    d'une cabane, et des pieux qui les serrent. Son dessus est à z = 0 ; ses flancs descendent assez pour que le sol les rejoigne où il est."""
    tirage = random.Random(graine)
    x0, x1, y0, y1, r, rangs = -3.7, 3.7, -5.7, 6.7, 0.165, 10
    pas = CREUX_DU_SOL / rangs
    if n == 2:
        coins = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for (ax, ay), (bx, by) in zip(coins, coins[1:] + coins[:1]):
            long = math.hypot(bx - ax, by - ay)
            F.plaque([(ax, ay, -CREUX_DU_SOL), (bx, by, -CREUX_DU_SOL), (bx, by, 0.05), (ax, ay, 0.05)], "rondins", [(0, 0), (0, long), (CREUX_DU_SOL, long), (CREUX_DU_SOL, 0)], 0.4)
    else:
        for k in range(rangs):
            for s in (-1, 1):
                # Ceux des deux longs côtés passent un demi-tronc sous les autres : à chaque coin, l'un couvre l'autre.
                for sur_y in (True, False):
                    z = 0.07 - r - pas * k - (0 if sur_y else pas / 2)
                    a, b = (y0, y1) if sur_y else (x0, x1)
                    bord, gros = s * x1 if sur_y else (y1 if s > 0 else y0), r * tirage.uniform(0.92, 1.08)
                    a, b = a - tirage.uniform(0.22, 0.50), b + tirage.uniform(0.22, 0.50)
                    ou = (lambda t, e, h: (bord + e, t, z + h)) if sur_y else (lambda t, e, h: (t, bord + e, z + h))
                    axe = [ou(a, 0, 0), ou((a + b) / 2 + tirage.uniform(-0.8, 0.8), tirage.uniform(-0.03, 0.03), tirage.uniform(-0.012, 0.012)), ou(b, 0, 0)] if n == 0 else [ou(a, 0, 0), ou(b, 0, 0)]
                    fin = tirage.uniform(0.84, 0.94)
                    rayons = [gros, gros * (1 + fin) / 2, gros * fin] if n == 0 else [gros, gros * fin]
                    _tube(F, axe[::1 if k % 2 else -1], rayons, (8, 5)[n], "rondins", graine=graine + 8 * k + 2 * s + sur_y, couche_bout="bois_clair", variation=tirage.uniform(0.1, 0.9))
        for x, y in [(s * (x1 + 2 * r + 0.02), y) for s in (-1, 1) for y in (-4.3, -1.4, 1.7, 4.9)] + [(x, y) for x in (-2.0, 1.9) for y in (y0 - 2 * r - 0.02, y1 + 2 * r + 0.02)]:
            haut, dx, dy = tirage.uniform(0.24, 0.46), tirage.uniform(-0.04, 0.04), tirage.uniform(-0.04, 0.04)
            _tube(F, [(x, y, -CREUX_DU_SOL), (x + dx, y + dy, haut)], [0.112, 0.094], (7, 4)[n], "rondins", graine=graine + 200 + int(10 * x + 3 * y), bouts=(False, True), couche_bout="bois_clair")
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    _terre(F, n, lambda x, y: -0.045 + 0.022 * math.sin(1.7 * x + p1) * math.sin(1.1 * y + p2) + 0.012 * math.sin(3.9 * x - 2.3 * y + p2), y0, y1, x0, x1, ((12, 18), (4, 6), (1, 1)), variation=0.25, bouts=False, grain=0.016, mottes=16, graine=graine)
    if n == 0:  # la paille qu'on jette sous les pieds, et des éclats de la charpente
        for k in range(34):
            x, y, t = tirage.uniform(x0 + 0.4, x1 - 0.4), tirage.uniform(y0 + 0.4, y1 - 0.4), tirage.uniform(0, 3.1)
            c, s, a, b, z = math.cos(t), math.sin(t), tirage.uniform(0.05, 0.13), tirage.uniform(0.018, 0.04), tirage.uniform(0.0, 0.02)
            F.plaque([(x - a * c + b * s, y - a * s - b * c, z), (x + a * c + b * s, y + a * s - b * c, z + 0.018), (x + a * c - b * s, y + a * s + b * c, z), (x - a * c - b * s, y - a * s + b * c, z + 0.012)],
                     "bois_clair", [(0, 0), (2 * a, 0), (2 * a, 2 * b), (0, 2 * b)], tirage.random(), 0.3)


def chicot(F, n, graine, gros=False):
    """Ce qu'une cognée laisse d'un arbre : la souche et ses racines qui plongent, l'entaille du premier côté, la coupe de l'autre un peu plus haut,
    des copeaux autour."""
    tirage = random.Random(graine)
    r, h, k = (0.29, 0.40, (14, 8, 5)[n]) if gros else (0.18, 0.52, (12, 7, 4)[n])
    # Les racines : des lobes, larges au sol, qui se perdent en montant.
    racines, p = (5 if gros else 4), tirage.uniform(0, 6.3)
    profil = ((-0.22, 2.3, 0.75), (-0.03, 1.62, 0.52), (0.08, 1.24, 0.28), (0.20, 1.07, 0.12), (None, 1.0, 0.03)) if n == 0 else ((-0.22, 1.95, 0.4), (0.08, 1.20, 0.15), (None, 1.0, 0.0)) if n == 1 else ((-0.22, 1.7, 0.0), (None, 1.0, 0.0))
    entaille = tirage.uniform(0, 6.3)
    tours = []
    for z, large, lobe in profil:
        ligne = []
        for i in range(k):
            q = 2 * math.pi * i / k
            e = r * (large + lobe * (max(0.0, math.cos(racines * q + p)) ** 1.5 - 0.35) + (tirage.uniform(-0.03, 0.03) if n == 0 else 0))
            c = v3(e * math.cos(q), e * math.sin(q), z if z is not None else h)
            if z is None:
                cote = math.cos(q - entaille)  # devant, l'entaille descend en biais ; derrière, le trait de coupe
                c[2] += (-0.10 * cote - 0.02 if cote > 0 else 0.045) + (tirage.uniform(-0.012, 0.012) if n == 0 else 0)
            ligne.append(F.sommet(c))
        tours.append(ligne)
    v, haut = tirage.uniform(0.2, 0.8), 0.0
    for a, b in zip(tours, tours[1:]):
        long = math.dist(F.points[a[0]], F.points[b[0]])
        for i in range(k):
            j, u0, u1 = (i + 1) % k, 2 * math.pi * r * i / k, 2 * math.pi * r * (i + 1) / k
            F.face((a[i], a[j], b[j], b[i]), "rondins", ((u0, haut), (u1, haut), (u1, haut + long), (u0, haut + long)), v, 0.2, True)
        haut += long
    bord = [F.points[i] for i in tours[-1]]
    du, dv = tirage.uniform(0, 2), tirage.uniform(0, 2)
    uv = lambda c: (c[0] + du, c[1] + dv)
    if n == 2:
        F.plaque(bord, "bois_clair", [uv(c) for c in bord], 0.5, 0.4)
    else:  # deux plans, et entre eux la charnière où le fût a rompu
        d = v3(math.cos(entaille), math.sin(entaille), 0)
        devant, derriere = [c for c in bord if c @ d > 0], [c for c in bord if c @ d <= 0]
        for groupe, z in ((devant, h - 0.015), (derriere, h + 0.05)):
            c0 = d * (0.02 if z < h else -0.02) + (0, 0, z)
            tri = sorted(groupe, key=lambda c: (math.atan2(c[1], c[0]) - entaille - (0 if z < h else math.pi) + math.pi) % (2 * math.pi))
            for a, b in zip(tri, tri[1:]):
                F.plaque([c0, a, b], "bois_clair", [uv(c0), uv(a), uv(b)], 0.5, 0.45)
        t = v3(-d[1], d[0], 0) * r * 0.96
        for sens in (1, -1):
            F.plaque([-t + (0, 0, h - 0.05), t + (0, 0, h - 0.05), t + (0, 0, h + 0.05), -t + (0, 0, h + 0.05)][::sens], "bois_clair", [(0, 0), (0, 2 * r), (0.1, 2 * r), (0.1, 0)][::sens], 0.4, 0.4)
    if n == 0:
        for _ in range(18 if gros else 11):
            q, l, t = tirage.uniform(0, 6.3), r * tirage.uniform(1.9, 4.6), tirage.uniform(0, 3.1)
            x, y, c, s, a, b, z = l * math.cos(q), l * math.sin(q), math.cos(t), math.sin(t), tirage.uniform(0.04, 0.10), tirage.uniform(0.02, 0.05), tirage.uniform(0.01, 0.035)
            F.plaque([(x - a * c + b * s, y - a * s - b * c, z), (x + a * c + b * s, y + a * s - b * c, z + 0.02), (x + a * c - b * s, y + a * s + b * c, z), (x - a * c - b * s, y - a * s + b * c, z + 0.015)],
                     "bois_clair", [(0, 0), (2 * a, 0), (2 * a, 2 * b), (0, 2 * b)], tirage.random(), 0.3)


# ---------- Les mantelets ----------

RECUL = 0.20  # ce dont un mantelet penche en arrière, par mètre de hauteur


def _du_mantelet(y0):
    """Le repère d'un panneau qui penche en arrière, son pied à y0 : son point à x, à `h` mètres du pied le long du panneau, `e` devant lui ; puis
    le côté qu'il regarde."""
    haut, dehors = g.unitaire(v3(0, RECUL, 1)), g.unitaire(v3(0, -1, RECUL))
    return (lambda x, h, e=0.0: v3(x, y0, 0) + haut * h + dehors * e), dehors


def _trait(F, ou, dehors, graine, long=0.58):
    """Un trait planté : son fût, son empennage."""
    tirage = random.Random(graine)
    p, d = v3(*ou), g.unitaire(v3(*dehors) + v3(tirage.uniform(-0.25, 0.25), 0, tirage.uniform(0.05, 0.45)))
    _tube(F, [p - d * 0.02, p + d * long], [0.0065, 0.0065], 4, "bois_clair", graine=graine, bouts=(False, True), variation=0.7)
    e1 = g.unitaire(np.cross(d, v3(0.3, 0.1, 1)))
    for e in (e1, np.cross(d, e1)):
        a, b = p + d * (long - 0.17), p + d * (long - 0.02)
        coins, uv = [a - e * 0.008, b - e * 0.030, b + e * 0.030, a + e * 0.008], [case("plume_blanche", 0.4, 0.2), case("plume_blanche", 0.4, 0.8), case("plume_blanche", 0.6, 0.8), case("plume_blanche", 0.6, 0.2)]
        F.plaque(coins, "couleurs", uv, 0.5)
        F.plaque(coins[::-1], "couleurs", uv[::-1], 0.4)


def mantelet(F, n, graine):
    """Le grand volet de planches qu'on pousse devant soi, sur deux roues : ses barres, ses brancards, sa béquille. Au milieu, une meurtrière et
    le clapet qui la couvre. Des traits s'y sont plantés."""
    tirage = random.Random(graine)
    P, dehors = _du_mantelet(-0.20)
    roues = [(s * 0.98, 0.36, 0.30) for s in (-1, 1)]
    if n == 2:
        g.planche(F, P(0, 0.06), P(0, 1.99), 2.28, 0.07, 1, graine, dehors=dehors, couche="poutre", dos=True, variation=0.55, bouts=(False, True))
        for s, c in zip((-1, 1), roues):
            _roue_pleine(F, 2, c, s, graine + s, 0.32, 0.075)
            g.poutre(F, (s * 0.80, 0.0, 0.40), (s * 0.78, 1.20, 0.48), 0.10, 0.10, 2, graine + 3, dehors=(0, 0, 1), dos=True)
        return

    # Les planches, d'inégale largeur ; celle du milieu s'interrompt : c'est la meurtrière.
    bords = [-1.15, -0.87, -0.62, -0.36, -0.12, 0.10, 0.34, 0.63, 0.88, 1.15]
    bords = [b + (tirage.uniform(-0.03, 0.03) if i not in (0, 4, 5, 9) else 0) for i, b in enumerate(bords)]
    for k, (a, b) in enumerate(zip(bords, bords[1:])):
        bas, haut, x = 0.05 + tirage.uniform(0, 0.06), 1.99 + tirage.uniform(-0.07, 0.03), (a + b) / 2
        for q, (h0, h1) in enumerate(((bas, 1.23), (1.55, haut)) if k == 4 else ((bas, haut),)):
            g.planche(F, P(x, h0, tirage.uniform(-0.006, 0.006)), P(x + tirage.uniform(-0.008, 0.008), h1), b - a - tirage.uniform(0.004, 0.014), 0.05, n, graine + 3 * k + q, dehors=dehors, couche="poutre", dos=True, pas=9, biseau=0.009, usure=0.3, variation=tirage.uniform(0.15, 1.0))
        for h in (0.34, 1.76) if n == 0 else ():
            _clou(F, P(x + tirage.uniform(-0.04, 0.04), h + tirage.uniform(-0.015, 0.015), 0.024), dehors, 0.017, 0.013)
    # Au dos : trois barres, deux montants, les brancards qui portent sur l'essieu, leurs écharpes.
    for k, h in enumerate((0.34, 1.04, 1.76)):
        g.poutre(F, P(-1.12 + tirage.uniform(0, 0.05), h, -0.053), P(1.12 - tirage.uniform(0, 0.05), h + tirage.uniform(-0.02, 0.02), -0.053), 0.12, 0.056, n, graine + 40 + k, dehors=-dehors, dos=True, pas=9)
    for s in (-1, 1):
        g.poutre(F, P(s * 0.80, 0.06, -0.125), P(s * 0.80, 1.86, -0.125), 0.10, 0.09, n, graine + 44 + s, dehors=-dehors, dos=True, pas=9)
        g.poutre(F, (s * 0.80, -0.03, 0.40), (s * 0.77, 1.24, 0.47 + tirage.uniform(-0.02, 0.02)), 0.09, 0.10, n, graine + 47 + s, dehors=(0, 0, 1), dos=True, pas=9)
        g.poutre(F, (s * 0.79, 0.80, 0.47), P(s * 0.80, 1.40, -0.15), 0.075, 0.07, n, graine + 50 + s, dehors=(s, 0, 0), dos=True, pas=9, bouts=(False, False))
        _roue_pleine(F, n, roues[(s + 1) // 2], s, graine + 53 + s, 0.32, 0.075)
    _tube(F, [(-1.02, *roues[0][1:]), (1.02, *roues[1][1:])], [0.046, 0.046], (7, 4)[n], "poutre", graine=graine + 56, variation=0.3, bouts=(False, False))
    g.poutre(F, (-0.88, 1.04, 0.455), (0.88, 1.04, 0.455), 0.08, 0.075, n, graine + 57, dehors=(0, 0, 1), dos=True, pas=9)
    # La béquille, attachée à la barre du haut.
    tete, pied = P(0.30, 1.70, -0.125), v3(0.36, 0.93, -0.08)
    _tube(F, [tete + (tete - pied) * 0.07, (tete + pied) / 2 + (0.012, 0, 0.01), pied], [0.030, 0.034, 0.037], (7, 4)[n], "rondins", graine=graine + 58, couche_bout="bois_clair", variation=0.4)
    if n == 0:
        _tour_de_corde(F, 0, tete, tete - pied, 0.034, 3, graine + 59, 0.013, cotes=6)
        _tube(F, [tete + (0.03, 0.02, 0.03), P(0.33, 1.80, -0.09), P(0.32, 1.83, -0.05), P(0.27, 1.80, -0.09), tete + (-0.03, 0.02, 0.02)], [0.010] * 5, 4, "toile", graine=graine + 60, bouts=(False, False), variation=0.3)
    # Le clapet de la meurtrière, levé sur sa cheville.
    h, ouvre = 1.585, math.radians(48)
    a, d = P(-0.01, h, 0.045), P(0, -math.cos(ouvre), math.sin(ouvre)) - P(0, 0, 0)
    g.planche(F, a, a + d * 0.37, 0.27, 0.032, n, graine + 61, dehors=np.cross(d, v3(1, 0, 0)), couche="poutre", dos=True, pas=9, biseau=0.007, variation=0.8, usure=0.4)
    if n == 0:
        for x in (-0.09, 0.07):
            g.poutre(F, P(x, h + 0.10, 0.030), P(x, h - 0.005, 0.034), 0.045, 0.010, 1, graine + 62, dehors=dehors, couche="fer", dos=True, usure=0.5)
            g.poutre(F, a + (x + 0.01, 0, 0) - np.cross(v3(1, 0, 0), d) * 0.020, a + (x + 0.01, 0, 0) + d * 0.20 - np.cross(v3(1, 0, 0), d) * 0.020, 0.045, 0.010, 1, graine + 63, dehors=np.cross(d, v3(1, 0, 0)), couche="fer", dos=True, usure=0.5)
        _tube(F, [P(0.085, 1.24, 0.02), a + (0.095, 0, 0) + d * 0.31], [0.009, 0.008], 4, "bois_clair", graine=graine + 64, variation=0.4)
        for k, (x, h) in enumerate(((-0.55, 1.40), (0.47, 0.88), (-0.86, 0.72))):
            _trait(F, P(x, h, 0.025), dehors, graine + 65 + k)


def _claie(F, n, P, xs, h0, h1, graine):
    """Un panneau de clayonnage entre h0 et h1 : des javelles de brins qui passent devant un piquet, puis derrière le suivant. `xs` : son
    premier bord, ses piquets, son autre bord. Chaque rang est bombé, on le voit des deux côtés."""
    tirage, rangs = random.Random(graine), (12, 6)[n]
    pas = (h1 - h0) / rangs
    for k in range(rangs):
        v, du, dv, tours = tirage.uniform(0.0, 0.7), tirage.uniform(0, 2), tirage.uniform(0, 2), []
        for i, x in enumerate(xs):
            e, r = 0.030 * (1 if (i + k) % 2 else -1) * (0.5 if i in (0, len(xs) - 1) else 1.0), pas * tirage.uniform(0.50, 0.60)
            h = h0 + pas * (k + 0.5) + tirage.uniform(-0.007, 0.007)
            bord = tirage.uniform(-0.05, 0.03) * (-1 if i == 0 else 1) if i in (0, len(xs) - 1) else 0.0
            tours.append([F.sommet(P(x + bord, h - r, e - 0.004)), F.sommet(P(x + bord, h + r, e - 0.004)), F.sommet(P(x + bord, h, e + 0.032))])
        for i in range(len(xs) - 1):
            a, b = tours[i], tours[i + 1]
            for p, q, u0, u1 in ((0, 2, 0.0, pas * 0.6), (2, 1, pas * 0.6, pas * 1.2), (1, 0, pas * 1.2, pas * 2.2)):
                F.face((a[p], b[p], b[q], a[q]), "chaume", ((u0 + du, xs[i] + dv), (u0 + du, xs[i + 1] + dv), (u1 + du, xs[i + 1] + dv), (u1 + du, xs[i] + dv)), v, 0.1, True)
        for tour, s in ((tours[0], -1), (tours[-1], 1)):
            F.face(tour[::s], "chaume", ((du, dv), (du + pas, dv), (du + pas / 2, dv + 0.05))[::s], v, 0.4)
    for k in range(8 if n == 0 else 0):  # les bouts qu'on n'a pas recoupés
        s, h = (-1, 1)[k % 2], h0 + (h1 - h0) * (k + 0.5) / 8
        a = P(xs[0] if s < 0 else xs[-1], h, tirage.uniform(-0.02, 0.02))
        _tube(F, [a - (s * 0.05, 0, 0), a + (s * tirage.uniform(0.04, 0.09), tirage.uniform(-0.02, 0.02), tirage.uniform(-0.02, 0.03))], [0.013, 0.008], 4, "poutre", graine=graine + 2 + k, bouts=(False, True), variation=0.8)


def _cuir_jete(F, n, lieu, nom, x, long, large, graine, teinte, biais=0.0):
    """Une peau fraîche jetée sur un bord, le poil dehors. `lieu(x, s, e)` : le point à `s` mètres du bord, le long du devant, à `e` de lui ; s
    négatif, il est derrière. La peau a un cou, quatre pattes, une croupe ; son bas s'écarte."""
    tirage = random.Random(graine)
    profil = ((-1.0, 0.26), (-0.80, 0.42), (-0.64, 0.92), (-0.50, 1.0), (-0.32, 0.76), (0.08, 0.68), (0.44, 0.78), (0.64, 1.0), (0.82, 0.90), (1.0, 0.36)) if n == 0 else ((-1.0, 0.34), (-0.56, 1.0), (0.08, 0.70), (0.68, 1.0), (1.0, 0.42))
    m, p1 = (4, 2)[n], tirage.uniform(0, 6.3)
    places = [long * ((a + 1) / 2 - 0.30) for a, _ in profil]
    places[min(range(1, len(places) - 1), key=lambda i: abs(places[i]))] = 0.0  # un rang tombe sur le bord : la peau s'y plie
    profil = list(profil)
    for s in (-0.09, 0.09):  # et un de chaque côté : elle y tourne, elle ne coupe pas à travers ce qui la porte
        i = next(i for i, q in enumerate(places) if q > s)
        part = (s - places[i - 1]) / (places[i] - places[i - 1])
        profil.insert(i, tuple(a * (1 - part) + b * part for a, b in zip(profil[i - 1], profil[i])))
        places.insert(i, s)
    rangs = []
    for i, ((a, w), s) in enumerate(zip(profil, places)):
        g_, d_ = (large / 2 * w * tirage.uniform(0.93, 1.07) for _ in range(2))
        rang = []
        for j in range(m + 1):
            q = x + biais * s - g_ + (g_ + d_) * j / m
            au_bord = i in (0, len(profil) - 1) or j in (0, m)
            rang.append((F.sommet(lieu(q, s, (0.012 if au_bord else 0.030 + 0.012 * math.sin(6 * s + p1) * math.cos(5 * q)) + 0.05 * max(0.0, (a - 0.7) / 0.3) ** 2)), 0.5 + 0.47 * (2 * j / m - 1) * w, 0.5 + 0.47 * a))
        rangs.append(rang)
    for bas, haut in zip(rangs, rangs[1:]):
        for j in range(m):
            coins = (haut[j], haut[j + 1], bas[j + 1], bas[j])
            for trois in ((coins[0], coins[1], coins[2]), (coins[0], coins[2], coins[3])):
                F.face([q[0] for q in trois], "couleurs", [case(nom, q[1], q[2]) for q in trois], teinte, 0.0, True)


def mantelet_de_claies(F, n, graine):
    """Un panneau de claies planté sur ses piquets et deux étais, deux peaux fraîches jetées dessus contre le feu."""
    tirage = random.Random(graine)
    P, dehors = _du_mantelet(-0.18)
    haut = 1.90
    if n == 2:
        for sens in (1, -1):
            c = [P(-1.13, 0.0, 0.03 * sens), P(1.13, 0.0, 0.03 * sens), P(1.13, haut + 0.03, 0.03 * sens), P(-1.13, haut + 0.03, 0.03 * sens)]
            F.plaque(c[::sens], "chaume", ((0, 0), (0, 2.26), (haut, 2.26), (haut, 0))[::sens], 0.25)
        F.plaque([P(-0.95, 0.75, 0.045), P(-0.12, 0.75, 0.045), P(-0.10, haut + 0.05, 0.045), P(-1.0, haut + 0.05, 0.045)], "couleurs", [case("robe_pie", *q) for q in ((0, 1), (1, 1), (1, 0), (0, 0))], 0.3)
        for s in (-1, 1):
            _tube(F, [P(s * 0.74, 1.55, -0.06), (s * 0.80, 0.98, -0.05)], [0.04, 0.04], 3, "rondins", graine=graine, bouts=(False, False))
        return
    piquets = [-1.0 + 0.3333 * k + tirage.uniform(-0.03, 0.03) for k in range(7)]
    _claie(F, n, P, [-1.13, *piquets[::(1, 2)[n]], 1.13], 0.04, haut, graine)
    for k, x in enumerate(piquets):
        if n == 0 or k % 2 == 0:
            depasse = 0.0 if abs(x + 0.52) < 0.56 or abs(x - 0.55) < 0.49 else tirage.uniform(0.05, 0.13)  # rien ne perce les peaux
            _tube(F, [P(x, -0.22, 0.004), P(x + tirage.uniform(-0.02, 0.02), haut + depasse, 0.004)], [0.024, 0.019], (6, 4)[n], "poutre", graine=graine + 20 + k, bouts=(False, True), couche_bout="bois_clair", variation=tirage.uniform(0.5, 0.9))
    # Au dos : une perche en travers, deux étais liés à elle.
    _tube(F, [P(-1.05, 1.47, -0.085), P(0.02, 1.49, -0.095), P(1.07, 1.46, -0.085)], [0.034, 0.033, 0.029], (7, 4)[n], "rondins", graine=graine + 30, couche_bout="bois_clair", variation=0.4)
    for s in (-1, 1):
        a, b = P(s * 0.72, 1.52, -0.15), v3(s * 0.80 + tirage.uniform(-0.04, 0.04), 0.98, -0.10)
        _tube(F, [a + (a - b) * 0.09, (a + b) / 2 + (0.015 * s, 0.01, 0), b], [0.027, 0.033, 0.036], (7, 4)[n], "rondins", graine=graine + 32 + s, couche_bout="bois_clair", variation=0.5)
        if n == 0:
            _tour_de_corde(F, 0, P(s * 0.72, 1.47, -0.115), (1, 0, 0.15), 0.066, 3, graine + 34 + s, 0.013, cotes=6)

    def pli(x, s, e):
        """Le point à s mètres du haut du panneau, devant s'il est positif : la peau passe le bord en rond."""
        if abs(s) < 0.07:
            q = (s / 0.07 + 1) / 2 * math.pi
            return P(x, haut + 0.035 + (0.045 + e) * math.sin(q), -math.cos(q) * (0.060 + e))
        return P(x, haut + 0.05 - abs(s), math.copysign(0.060 + e, s))
    _cuir_jete(F, n, pli, "robe_pie", -0.52, 1.55, 1.08, graine + 40, 0.25, 0.05)
    _cuir_jete(F, n, pli, "robe_baie", 0.55, 1.30, 0.92, graine + 41, 0.45, -0.08)
    if n == 0:
        for k, (x, h) in enumerate(((0.10, 0.62), (0.88, 1.32), (-0.20, 1.18))):
            _trait(F, P(x, h, 0.05), dehors, graine + 50 + k)


# ---------- Les tentes ----------

# La toile est neutre ; ce qui est peint dans la case écrue de la planche des couleurs, lambrequins, bandes, flammes, couverture et tapis, prend la
# teinte du camp.

DORURE = (0.12, 1.25)  # la place la plus blonde et la plus unie de la photographie du bois clair, en mètres
SOUS_TOILE = 0.12      # de combien une toile descend sous z = 0 : sur un pré en pente, elle touche encore l'herbe


def _piquet(F, n, ou, vers, graine):
    """Un piquet battu dans le sol en `ou`, penché du côté où il résiste."""
    p, d = v3(*ou), g.unitaire(v3(*vers))
    _tube(F, [p - d * 0.06 - (0, 0, 0.16), p + d * 0.05 + (0, 0, 0.13)], [0.016, 0.021], (4, 3)[min(n, 1)], "poutre", graine=graine, bouts=(False, True), variation=0.8)


def _hauban(F, n, a, b, graine, r=0.011):
    """Une corde tendue de a à son piquet, planté en b."""
    a, b = v3(*a), v3(*b)
    if n == 2:
        return
    _tube(F, _pendue(a, b + (0, 0, 0.08), 0.03, 2) if n == 0 else [a, b], [r] * (3 - n), 3, "toile", graine=graine, bouts=(False, False), variation=0.45)
    _piquet(F, n, b, b - a * (1, 1, 0) - (0, 0, b[2]), graine + 1)


def _laizes(F, debut, nu, large, graine):
    """Donne à chaque laize d'une toile, large de `large` mailles, son blanc à elle. La toile a `nu` mailles de tour et commence à la face `debut`."""
    tirage = random.Random(graine)
    tons = [tirage.uniform(-0.16, 0.16) for _ in range(nu // max(1, large) + 1)]
    for k in range(debut, len(F.faces)):
        F.variations[k] = min(1.0, max(0.0, F.variations[k] + tons[(k - debut) % nu // max(1, large)]))


def _flamme(F, n, ou, long, haut, graine, axe=(1, 0, 0)):
    """Une flamme à deux pointes au bout d'une hampe ; le vent la porte."""
    p, d = v3(*ou), g.unitaire(v3(*axe))
    travers = g.unitaire(np.cross(v3(0, 0, 1), d))
    p1 = random.Random(graine).uniform(0, 6.3)

    def f(u, v):
        fend = -0.32 * long * (1 - abs(2 * v - 1)) * max(0.0, (u - 0.45) / 0.55)
        return p + d * (long * u + fend) + travers * (0.07 * long * math.sin(5.0 * u + p1) * u) + v3(0, 0, haut * (v - 0.5) * (1 - 0.35 * u) - 0.10 * long * u * u)
    _peau(F, n, "ecru", f, (6, 3, 1)[n], (2, 2, 1)[n], lambda u, v: 0.85 * u, graine, 0.6, plis=lambda u, v: math.sin(5.0 * u + p1))


def _pomme(F, n, ou, r, graine):
    """Une pomme de bois doré au bout d'un mât, et sa pointe."""
    x, y, z = ou
    debut = len(F.faces)
    anneaux = [(0.35, -1.15), (0.30, -0.85), (0.86, -0.45), (1.0, 0.05), (0.80, 0.55), (0.30, 0.90), (0.10, 1.5)] if n == 0 else [(0.35, -1.1), (1.0, 0.0), (0.25, 0.95), (0.08, 1.5)] if n == 1 else [(0.3, -1.0), (1.0, 0.0), (0.05, 1.3)]
    g.tube(F, [(x, y, z + r * h) for _, h in anneaux], [r * a for a, _ in anneaux], (10, 6, 4)[n], "bois_clair", graine=graine, bouts=(False, True), variation=1.0, usure=0.0)
    for k in range(debut, len(F.faces)):
        F.uvs[k] = [(DORURE[0] + 0.012 * math.cos(q), DORURE[1] + 0.012 * math.sin(q)) for q in (2 * math.pi * i / len(F.uvs[k]) for i in range(len(F.uvs[k])))]


def tente_longue(F, n, graine, ouverte=False):
    """La tente du soldat : une toile à deux pans sur sa faîtière, piquée au sol, sa longueur selon x, son entrée vers -y. Fermée, un coin de l'entrée
    est retourné ; `ouverte`, ses deux moitiés sont tirées de côté et l'on voit la paille et la couverture."""
    l, p, h, noeud = 2.1, 1.4, 2.03, 0.42
    tirage = random.Random(graine)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    fin = (1.0, 0.45, 0.0)[n]
    # Tous les pans ont les mêmes rangs, du sol au faîte : ils se cousent sans jour. L'un d'eux est à la hauteur où l'entrée se noue.
    rangs = ((0.0, 0.2, noeud, 0.58, 0.74, 0.88, 1.0), (0.0, noeud, 0.74, 1.0), (0.0, 1.0))[n]
    nv = len(rangs) - 1
    rang = lambda v: rangs[round(v * nv)]

    def pan(x, v, s, pli=0.0):
        """Le point de la toile à x, à la part v de sa pente, du côté s ; `pli` l'écarte."""
        creux = 1 - (x / l) ** 2
        ride = fin * (0.026 * math.sin(8.5 * x + p1 + 2.2 * v) + 0.014 * math.sin(19 * x + p2 - 3 * v)) * (1 - v) ** 0.7
        z = -SOUS_TOILE + (h + SOUS_TOILE - 0.06 * creux * (n < 2)) * v - 0.13 * abs(math.sin(math.pi * v)) ** 1.2 * (0.55 + 0.45 * creux)
        return v3(x, s * p * (1 + SOUS_TOILE / h) * (1 - v), z) + v3(0, s * 0.83, 0.56) * (ride + pli)
    eclat = lambda x, v: 0.35 * math.sin(8.5 * x + p1 + 2.2 * v) + 0.55 - 1.5 * (1 - v) ** 6  # le pied de la toile est crotté
    nu = (10 if ouverte else 14, 5, 1)[n]
    teinte = 0.62 + tirage.uniform(-0.1, 0.1)
    # Le pan de derrière, puis les deux pignons.
    debut = len(F.faces)
    toile = _peau(F, n, "toile", lambda u, v: pan(l - 2 * l * u, rang(v), 1), nu, nv, None, graine, teinte, dessous=n < 2 or ouverte, plis=lambda u, v: eclat(l - 2 * l * u, rang(v)))
    _laizes(F, debut, nu, 2, graine + 1)
    if n == 0:
        _cousue(F, 0, "toile", toile, *((0.72, 0.30, 0.07, 0.13) if ouverte else (0.31, 0.45, 0.10, 0.16)), graine + 60, 0.08, teinte - 0.22)
    for s in (-1, 1):
        def pignon(u, v, s=s):
            a, b = pan(s * l, rang(v), -s), pan(s * l, rang(v), s)
            return a * (1 - u) + b * u + v3(s * 0.07 * math.sin(math.pi * u) * math.sin(math.pi * v) * (n < 2), 0, 0)
        _peau(F, n, "toile", pignon, (4, 2, 1)[n], nv, None, graine + 3 + s, teinte - 0.12, dessous=n < 2, plis=lambda u, v: 0.4 - 1.3 * (1 - rang(v)) ** 6)

    # Le pan de l'entrée : deux moitiés, qui se recouvrent ou s'écartent.
    m = ((8, 4, 1) if ouverte else (7, 3, 1))[n]

    def moitie(s, q, v):
        """Le point de la moitié du côté s : q, de l'entrée au pignon."""
        if ouverte:
            t = (1 - v) / (1 - noeud)
            bord = (1.28 if s > 0 else 1.14) * min(1.0, t) ** 1.7 - 0.12 * max(0.0, t - 1)
            onde = (1 if round(q * m) % 2 else -1) * (1 - q) ** 0.8 * min(1.0, 1.4 * t) * (0.0 if v == noeud else 0.6 if v < noeud else 1.0)
            return pan(s * (bord + (l - bord) * q), v, -1, (n < 2) * ((-0.02 if v == noeud else 0.03) * (1 - q) * min(1.0, t) + 0.040 * onde))
        leve = max(0.0, 1 - q / 0.36) * max(0.0, 1 - v / noeud) if s < 0 else 0.0  # le coin retourné
        return pan(s * l * q - s * (0.07 if s > 0 else 0.10) * (1 - q), v, -1, 0.018 * (1 - q) * (1 - v) * (s < 0)) + v3(-0.45 * leve, -0.35 * leve * (1 - leve), 0.40 * leve)
    if n == 2 and not ouverte:
        _peau(F, 2, "toile", lambda u, v: pan(-l + 2 * l * u, v, -1), 1, 1, None, graine, teinte, dessous=False)
    for s in (-1, 1) if n < 2 or ouverte else ():
        vers = lambda u, s=s: u if s > 0 else 1 - u
        plis = lambda u, v, s=s: ((0.75 * (1 if round(vers(u) * m) % 2 else -1) * (1 - vers(u)) + 0.3) if ouverte else eclat(s * l * vers(u), rang(v))) - 1.2 * (1 - rang(v)) ** 6
        debut = len(F.faces)
        toile = _peau(F, n, "toile", lambda u, v, s=s: moitie(s, vers(u), rang(v)), m, nv, None, graine + 6 + s, teinte + 0.04 * s, dessous=n < 2, plis=plis)
        _laizes(F, debut, m, 2 if n == 0 else 1, graine + 8 + s)
        if n:
            continue
        if ouverte:  # l'embrasse : une bande d'étoffe serrée autour du bord, nouée, dont les bouts pendent
            sur = lambda q, e, z=0.0: moitie(s, q, noeud) + v3(0, -0.83, 0.56) * e + v3(0, 0, z)
            tour = [(0.10, -0.045), (0.0, -0.02), (0.0, 0.012), (0.16, 0.018), (0.33, 0.012)]
            _peau(F, 0, "toile", lambda u, v: sur(*tour[round(u * 4)], 0.065 * (v - 0.5) * (1 - 0.3 * u)) - (s * 0.012 * (0 < u < 0.6), 0, 0), 4, 1, None, graine + 10, 0.0)
            bas = g.unitaire(moitie(s, 0.33, rangs[1]) - moitie(s, 0.33, noeud))
            for q, long in ((0.29, 0.24), (0.37, 0.17)):
                _peau(F, 0, "toile", lambda u, v: sur(q + 0.06 * (u - 0.5) + (q - 0.33) * 0.9 * (1 - v), 0.018 + 0.05 * math.sin(math.pi * min(1.0, 0.9 * (1 - v)))) + bas * long * (1 - v), 1, 3, None, graine + 11, 0.05)
        elif s > 0:
            _cousue(F, 0, "toile", toile, 0.58, 0.42, 0.17, 0.17, graine + 61, -0.1)
    if not ouverte and n == 0:  # les bûchettes qui ferment l'entrée
        for v in (0.52, 0.66, 0.80):
            c, d = moitie(-1, 0.0, v), g.unitaire(pan(0, v + 0.05, -1) - pan(0, v, -1))
            c = c + v3(-0.02, -0.83 * 0.014, 0.56 * 0.014)
            _tube(F, [c - d * 0.045, c + d * 0.045], [0.010, 0.010], 4, "poutre", graine=graine + 45, variation=0.1)
            _tube(F, [c + (-0.09, 0, 0.004), c + (0.07, 0, 0.004)], [0.007, 0.007], 3, "toile", graine=graine + 46, bouts=(False, False), variation=0.1)
    # La bande dentelée qui coiffe le faîte.
    dents = 14
    for s in (-1, 1):
        def bande(u, v, s=s):
            x = -s * (l + 0.03) * (2 * u - 1)
            bas = 0.17 + 0.13 * (abs((u * dents) % 1 - 0.5) < 0.26 or n == 2) if v == 0 else 0.0
            return pan(max(-l, min(l, x)), 1 - bas / 2.45, s) * (0, 1, 1) + v3(x, s * 0.012, 0.014)
        _peau(F, n, "ecru", bande, (dents * 2, dents, 2)[n], 1, None, graine + 12 + s, 0.55, dessous=False, uv=lambda u, v, s=s: (0.03 + 0.94 * u, 0.42 + 0.18 * s + 0.07 * v))
    if n == 2:
        return
    # La faîtière et ses deux montants, les haubans, les piquets du pied.
    _tube(F, [(-l - 0.15, 0, h - 0.045), (0, 0, h - 0.105), (l + 0.14, 0, h - 0.05)], [0.033, 0.036, 0.031], (6, 4)[n], "poutre", graine=graine + 20, couche_bout="bois_clair", variation=0.7)
    for s in (-1, 1):
        if ouverte:
            _tube(F, [(s * (l - 0.22), 0.02, -0.15), (s * (l - 0.20), 0, h - 0.06)], [0.042, 0.036], (6, 4)[n], "poutre", graine=graine + 21 + s, bouts=(False, False), variation=0.6)
        _hauban(F, n, (s * (l + 0.10), 0, h - 0.03), (s * (l + 0.92), tirage.uniform(-0.2, 0.2), 0), graine + 23 + s)
        for k in range(5 if n == 0 else 0):
            x = 1.05 * (k - 2)
            if s < 0 and (k == 2 or ouverte and k in (1, 3)):
                continue
            _piquet(F, 0, (x * 0.995, s * (p + 0.045), 0), (0, s, 0), graine + 25 + k)
    if ouverte:  # une litière de paille, une couverture, un sac qui sert d'oreiller
        _empile(F, n, "chaume", [(0.15, 0.32, -0.10, 1.62, 0.92), (0.15, 0.34, 0.04, 1.42, 0.72), (0.2, 0.36, 0.10, 0.7, 0.3)], (13, 8, 5), graine + 40, 0.30, bosse=0.09, rugueux=0.05)
        _peau(F, n, "ecru", lambda u, v: v3(-1.15 + 1.45 * u + 0.09 * math.sin(6 * v), -0.24 + 0.92 * v + 0.06 * math.sin(7 * u), 0.135 + 0.055 * math.sin(math.pi * u) * math.sin(math.pi * v) + 0.022 * math.sin(11 * v + 6 * u) * fin - 0.10 * (v == 0)), (6, 3, 1)[n], (5, 2, 1)[n], None, graine + 41, 0.15, dessous=False, plis=lambda u, v: math.sin(11 * v + 6 * u))
        if n == 0:
            _ballot(T := Forme(), 1, graine + 42, 0.68, 0.36, 0.15, "toile", 0, 0.75, 0.72, 3.2)
            F.ajouter(T.tourner(0.95), (0.76, 0.26, 0.08))


class _Chapiteau:
    """Une tente à mâts : son contour au sol, fait de deux demi-cercles autour des mâts et de ce qui les joint, et le faîte. `ecart` : la moitié de ce
    qui sépare les mâts, nulle s'il n'y en a qu'un ; `r` : le rayon des demi-cercles. On en fait le tour par t, de 0 à 1, depuis le milieu de l'entrée,
    en -y ; vu du dehors, t va vers la droite."""

    def __init__(self, r, ecart, bord, faite):
        self.r, self.ecart, self.bord, self.faite = r, ecart, bord, faite
        self.droit, self.rond = 2 * ecart, math.pi * r
        self.tour = 2 * (self.droit + self.rond)

    def ou(self, t, sort=0.0):
        """Le point du contour écarté de `sort`, ce qu'il regarde, et le mât ou le point du faîte qui lui fait face."""
        s = ((t % 1.0) * self.tour + self.ecart) % self.tour
        cote = 1 if s < self.tour / 2 else -1
        s %= self.tour / 2
        if s <= self.droit:
            x = cote * (s - self.ecart)
            return v3(x, -cote * (self.r + sort), 0), v3(0, -cote, 0), v3(x, 0, 0)
        q = (s - self.droit) / self.r
        d, m = v3(cote * math.sin(q), -cote * math.cos(q), 0), v3(cote * self.ecart, 0, 0)
        return m + d * (self.r + sort), d, m

    def toit(self, t, v, avance=0.0, creux=0.0):
        """Le point du toit, du bord (v = 0) au faîte (v = 1) : la toile creuse entre les deux, et entre deux mâts."""
        c, _, m = self.ou(t, avance)
        haut = self.faite - (0.16 * (1 - (m[0] / self.ecart) ** 2) if self.ecart else 0.0)
        return c * (1 - v) + m * v + v3(0, 0, self.bord + (haut - self.bord) * (0.66 * v + 0.34 * v * v) - creux * (1 - v) * (0.3 + v))

    def envers(self, t, v):
        """Le dessous du toit : un cône droit, assez bas pour ne jamais percer la toile qui creuse."""
        c, _, m = self.ou(t)
        return c * (1 - v) + m * v + v3(0, 0, self.bord - 0.10 + 0.72 * (self.faite - self.bord) * v)


def _tenture(F, n, T, porte, haut, plis, graine, teinte, evase=0.14):
    """Le mur de toile d'un chapiteau, froncé sur sa corde, et le dessous du toit, qu'on voit par l'entrée. `porte` : la demi-largeur de l'entrée, en
    part du tour."""
    p1, bas = random.Random(graine).uniform(0, 6.3), -SOUS_TOILE
    nu, nv, libre = (plis * 2, plis // 2, plis // 4)[n], (2, 1, 1)[n], 1 - 2 * porte
    creuse = lambda u: round(u * nu) % 2 == 0

    rentre = -0.14 * (n == 2)  # de loin, le mur n'a que peu de pans : ses arêtes perceraient le lambrequin

    def f(u, v):
        c, d, _ = T.ou(porte + libre * u, rentre)
        fronce = ((-0.02 if creuse(u) else 0.045) * (0.7 + 0.3 * math.sin(9 * u + p1)) + 0.03 * math.sin(23 * u + p1)) * (n == 0)
        return c + d * (evase * (1 - v) ** 1.6 + fronce) + v3(0, 0, bas + (haut - bas) * v)
    debut = len(F.faces)
    _peau(F, n, "toile", f, nu, nv, None, graine, teinte, dessous=False, plis=lambda u, v: ((-0.35 if creuse(u) else 0.75) - 1.1 * (1 - v) ** 3) if n == 0 else 0.3)
    _laizes(F, debut, nu, 4 if n == 0 else 1, graine + 1)
    if n == 2:  # de loin, l'entrée n'est qu'un pan d'ombre
        a, b = T.ou(-porte, rentre)[0], T.ou(porte, rentre)[0]
        F.plaque([a, b, b + (0, 0, haut), a + (0, 0, haut)], "couleurs", _noir(4), 0.0)
        return
    _peau(F, n, "toile", lambda u, v: T.ou(porte + libre * (1 - u), (-0.07, -0.12)[n])[0] + v3(0, 0, bas + (haut + 0.05 - bas) * v), (nu // 3, nu // 2)[n], 1, None, graine + 2, teinte - 0.2, dessous=False)
    _peau(F, n, "toile", lambda u, v: T.envers(-u, v), (nu // 4, nu // 2)[n], 1, None, graine + 3, 0.2, dessous=False)


def _dentelure(F, n, bord, chute, dents, pans, graine, dessous=False, souple=0.30, teinte=0.55):
    """Un lambrequin en langues : `bord(u)` rend le point du toit où il pend et le côté qu'il regarde. Entre deux arêtes, le toit est droit : le
    lambrequin suit ses `pans`, sans jour entre eux."""
    p1 = random.Random(graine).uniform(0, 6.3)
    nu = (dents * 4, dents * 2, pans)[n]

    def ou(u):
        k = math.floor(u * pans + 1e-9)
        (a, da), (b, db), w = bord(k / pans), bord((k + 1) / pans), u * pans - k
        d = g.unitaire(da * (1 - w) + db * w)
        return a * (1 - w) + b * w + d * 0.012 + v3(0, 0, 0.004), d

    def f(u, v):
        k = round(u * nu)
        resserre = {1: 0.32, 2: -0.32}.get(k % 4, 0.0) / nu if n == 0 and v == 0 else 0.0  # chaque langue s'amincit vers son bout
        (c, _), (_, d) = ou(u + resserre), ou(u)
        langue = {0: (0.42, 1.0, 1.0, 0.42)[k % 4], 1: (0.55, 1.0)[k % 2], 2: 0.85}[n]
        return c - v3(0, 0, chute * langue * (1 - v)) + d * ((0.03 + 0.022 * math.sin(37 * u + p1)) * (1 - v) * (n < 2))
    _peau(F, n, "ecru", f, nu, 1, lambda u, v: souple * (1 - v), graine, teinte, dessous=dessous, uv=lambda u, v: (abs((u * dents / 3) % 2 - 1), 0.2 + 0.35 * v), plis=lambda u, v: 0.45 * math.sin(37 * u + p1) + 0.4)


def _rideau(F, n, ou, h, l, graine, teinte):
    """Le pan d'une entrée, tiré de côté et noué : il pend du haut h jusqu'à terre au point `ou`, étranglé par son lien."""
    x, y, _ = ou
    _empile(F, n, "toile", [(x, y, -SOUS_TOILE, l, 0.11), (x, y - 0.01, h * 0.30, l * 0.72, 0.095), (x, y - 0.01, h * 0.55, l * 0.40, 0.07), (x, y, h * 0.78, l * 0.75, 0.08), (x, y + 0.02, h, l * 1.05, 0.05)], (9, 5, 4), graine, teinte, bosse=0.10, cote=0.9)
    if n == 0:
        _tour_de_corde(F, 0, (x, y - 0.01, h * 0.55), (0, 0, 1), l * 0.38, 2, graine + 1, 0.013, cotes=7)


def tente_ronde(F, n, graine):
    """Une tente ronde à mât central : son mur froncé, son toit en cône creux, son lambrequin ; l'entrée, vers -y, a son pan noué de côté."""
    T = _Chapiteau(2.16, 0.0, 1.78, 3.36)
    porte, fuseaux, teinte = 0.052, 16, 0.66
    _tenture(F, n, T, porte, 1.80, 28, graine, teinte)
    nu, nv = (32, 12, 7)[n], (4, 2, 1)[n]
    creux = lambda u: math.sin(math.pi * fuseaux * u) ** 2 * (n == 0)
    debut = len(F.faces)
    toile = _peau(F, n, "toile", lambda u, v: T.toit(u, v, 0.10, 0.05 * creux(u)), nu, nv, None, graine + 5, teinte + 0.08, dessous=False, plis=lambda u, v: 0.7 - 1.1 * creux(u) * (1 - v))
    _laizes(F, debut, nu, 2 if n == 0 else 1, graine + 6)
    _dentelure(F, n, lambda u: (T.toit(u, 0.0, 0.10, 0.05 * creux(u)), T.ou(u)[1]), 0.34, 26, nu, graine + 7)
    _pomme(F, n, (0, 0, 3.47), 0.08, graine + 12)
    _flamme(F, n, (0.0, 0, 3.62), 0.62, 0.17, graine + 13, (0.92, 0.38, 0))
    if n == 2:
        return
    _rideau(F, n, T.ou(-porte)[0] + v3(0.03, -0.04, 0), 1.80, 0.17, graine + 9, teinte)
    _tube(F, [(0, 0, -0.1), (0, 0, 3.44)], [0.062, 0.045], (7, 4)[n], "poutre", graine=graine + 11, bouts=(False, False), variation=0.6)
    haubans = (8, 4)[n]
    for k in range(haubans):
        t = (k + 0.5) / haubans
        _hauban(F, n, T.toit(t, 0.0, 0.10), T.ou(t, 1.02)[0], graine + 20 + 2 * k)
    natte = [2 * math.pi * i / 9 for i in range(9)]
    F.plaque([(1.5 * math.cos(q), 1.5 * math.sin(q), 0.03) for q in natte], "chaume", [(1.5 * math.cos(q), 1.5 * math.sin(q)) for q in natte], 0.3)


def pavillon_du_chef(F, n, graine):
    """Le grand pavillon à deux mâts : son toit à fuseaux alternés, sa bande de faîte, son lambrequin en langues, ses deux pommes dorées et leurs
    flammes. Sa portière, levée vers -y sur deux perches, fait un auvent."""
    e, fuseaux, teinte = 1.5, 20, 0.70
    T = _Chapiteau(2.42, e, 2.05, 4.22)
    porte = 0.92 / T.tour
    _tenture(F, n, T, porte, 2.08, 48, graine, teinte)
    m, nv = (3, 1, 1)[n], (4, 2, 1)[n]
    for k in range(fuseaux):
        peint, a = k % 2 == 1, k / fuseaux
        creux = lambda u: math.sin(math.pi * u) * (n == 0)
        lieu = lambda u, v, k=k: (0.1 + 0.8 * (u if k % 4 == 1 else 1 - u), 0.05 + 0.9 * (v if k % 3 else 1 - v))  # l'image se retourne d'un fuseau à l'autre
        _peau(F, n, "ecru" if peint else "toile", lambda u, v, a=a: T.toit(a + u / fuseaux, v, 0.12, 0.055 * creux(u)), m, nv, None, graine + 5 + k, 0.55 + 0.05 * math.sin(k) if peint else teinte + 0.06 * math.sin(k * 2.1), dessous=False,
              uv=lieu if peint else None, plis=lambda u, v: 0.75 - 0.8 * creux(u) * (1 - v))
    _dentelure(F, n, lambda u: (T.toit(u, 0.0, 0.12, 0.055 * creux(u * fuseaux % 1)), T.ou(u)[1]), 0.38, 36, fuseaux * m, graine + 30)
    # La bande dentelée du faîte, d'un mât à l'autre.
    for s in (-1, 1):
        def bande(u, v, s=s):
            x = -s * (e + 0.05) * (2 * u - 1)
            la = max(-e, min(e, x)) / T.tour
            w = nv * (0.0 if v else 0.15 if n == 0 and round(u * 20) % 2 == 0 else 0.24)  # sur le dernier rang du toit, qui est droit
            t = la if s < 0 else 0.5 - la
            return (T.toit(t, 1.0, 0.12) * (1 - w) + T.toit(t, 1 - 1 / nv, 0.12) * w) * (0, 1, 1) + v3(x, s * 0.012, (0.024, 0.036, 0.036)[n])
        _peau(F, n, "ecru", bande, (20, 6, 1)[n], 1, None, graine + 32 + s, 0.35, dessous=False, uv=lambda u, v, s=s: (0.03 + 0.94 * u, 0.4 + 0.2 * s + 0.18 * v))
    for k, s in enumerate((-1, 1)):
        _pomme(F, n, (s * e, 0, 4.40), 0.135, graine + 34 + k)
        _flamme(F, n, (s * e, 0, 4.68), 1.05, 0.24, graine + 36 + k, (0.93, 0.36, 0))
        if n < 2:
            _tube(F, [(s * e, 0, 4.50), (s * e, 0, 4.82)], [0.014, 0.010], 4, "fer", graine=graine, bouts=(False, True))
            _tube(F, [(s * e, 0, -0.1), (s * e, 0, 4.30)], [0.075, 0.055], (8, 5)[n], "poutre", graine=graine + 38 + k, bouts=(False, False), variation=0.6)
    # L'auvent : la portière levée, ses perches, ses cordes.
    y0, y1, x0, x1 = -2.52, -4.25, 0.98, 1.12
    auvent = lambda u, v: v3((2 * u - 1) * (x1 + (x0 - x1) * v), y1 + (y0 - y1) * v, 2.12 - 0.03 * v - (n < 2) * (0.13 * math.sin(math.pi * v) * (1 - 0.35 * (2 * u - 1) ** 2) + 0.07 * math.sin(math.pi * u) * (1 - v)))
    _peau(F, n, "toile", auvent, (6, 3, 1)[n], (5, 2, 1)[n], None, graine + 40, teinte, plis=lambda u, v: 0.4 + 0.4 * math.cos(4 * math.pi * u))
    _dentelure(F, n, lambda u: (auvent(u, 0.0), v3(0, -1, 0)), 0.26, 6, (6, 3, 1)[n], graine + 41, dessous=True)
    if n == 2:
        return
    for s in (-1, 1):
        tete = auvent((s + 1) / 2, 0.0)
        _tube(F, [(s * (x1 + 0.03), y1 - 0.02, -0.15), tete + (s * 0.01, -0.01, 0.13)], [0.036, 0.029], (6, 4)[n], "poutre", graine=graine + 42 + s, bouts=(False, False), variation=0.7)
        _pomme(F, n, tete + (s * 0.01, -0.01, 0.17), 0.055, graine + 44 + s)
        _hauban(F, n, tete + (0, 0, 0.06), (s * 1.55, -5.35, 0), graine + 46 + s)
        _rideau(F, n, T.ou(s * porte)[0] + v3(s * 0.06, -0.05, 0), 2.07, 0.21, graine + 48 + s, teinte)
    # Dedans, un tapis et un coffre ; dehors, les haubans.
    F.plaque([(-1.6, -2.3, 0.035), (1.6, -2.3, 0.035), (1.6, 1.2, 0.035), (-1.6, 1.2, 0.035)], "couleurs", [case("ecru", u, v) for u, v in ((0.05, 0.05), (0.95, 0.05), (0.95, 0.95), (0.05, 0.95))], 0.0)
    coffre(C := Forme(), 1, graine + 53)
    F.ajouter(C.tourner(0.15), (0.35, 0.75, 0.04))
    haubans = (14, 6)[n]
    for k in range(haubans):
        t = 0.06 + 0.88 * (k + 0.5) / haubans
        _hauban(F, n, T.toit(t, 0.0, 0.12), T.ou(t, 1.25)[0], graine + 60 + 2 * k)


# ---------- Ce qui garde le camp ----------

def _pointe(F, a, b, r, cotes, graine):
    """La pointe taillée à la hache au bout d'un pieu, de a, où elle commence, à b : un bois moins gris que lui. Ses pans prolongent les siens."""
    a, b, tirage = v3(*a), v3(*b), random.Random(graine)
    d = g.unitaire(b - a)
    e1 = g.unitaire(np.cross(v3(0.013, 1, 0.017) if abs(d[1]) < 0.9 else v3(1, 0.013, 0.017), d))
    e2 = np.cross(d, e1)
    rond = [a + (e1 * math.cos(q) + e2 * math.sin(q)) * r for q in (2 * math.pi * i / cotes for i in range(cotes))]
    u0, u1, v0, v1 = VIEUX_BOIS[tirage.randrange(len(VIEUX_BOIS))]
    long = min(math.dist(a, b), u1 - u0)
    u = tirage.uniform(u0, u1 - long)
    for i in range(cotes):
        F.plaque([rond[i], rond[(i + 1) % cotes], b], "bois_clair", [(u, v0 + 0.01), (u, v1 - 0.01), (u + long, (v0 + v1) / 2)], tirage.uniform(0.15, 0.55), 0.3)


def _pieu(F, n, pied, tete, r, graine, cotes=(6, 3, 3), pointe=0.30, variation=None, deux=False, ombre=0.74):
    """Un pieu écorcé et sa pointe ; `deux` : il en a une à chaque bout. `ombre` : la part de jour qui reste à son pied, pris dans la terre ou dans un
    autre bois ; sans elle, tout le fût en serait noir."""
    a, b, k = v3(*pied), v3(*tete), cotes[n]
    d = g.unitaire(b - a)
    haut, bas, debut = b - d * pointe, a + d * pointe if deux else a, len(F.points)
    _tube(F, [bas, haut], [r, r * 0.92], k, "poutre", graine=graine, bouts=(False, False), variation=variation)
    F.creux.update({i: ombre for i in range(debut, debut + k)})
    _pointe(F, haut, b, r * 0.92, k, graine + 1)
    if deux:
        _pointe(F, bas, a, r, k, graine + 2)


def _brelage(F, x, y, r, lisse, rl, z, graine):
    """La corde qui lie un pieu à une lisse couchée derrière lui : elle passe devant lui, par-dessus la lisse d'un côté et par-dessous de l'autre.
    `y` et `lisse` : où sont leurs axes ; `r` et `rl` : leurs rayons."""
    e = 0.012
    boucle = [(x, y - r - e, z), (x + 0.75 * r, y - 0.70 * r - e, z - 0.006), (x + r + e, y + 0.45 * r, z - 0.6 * rl), (x + 0.6 * r, lisse, z - rl - e), (x, lisse + rl + e, z),
              (x - 0.6 * r, lisse, z + rl + e), (x - r - e, y + 0.45 * r, z + 0.6 * rl), (x - 0.75 * r, y - 0.70 * r - e, z + 0.006), (x, y - r - e, z)]
    _tube(F, boucle, [0.021] * 9, 3, "toile", graine=graine, bouts=(False, False), variation=0.25)


def palissade(F, n, graine, abimee=False):
    """Trois mètres de pieux pointus dans une levée de terre, liés à une lisse ; le dehors est vers -y. La levée et la lisse finissent de même à leurs
    deux bouts, d'une variante à l'autre : elles se mettent bout à bout. `abimee` : un pieu rompu, un qui penche, une planche clouée en travers, des
    traits plantés."""
    tirage = random.Random(graine)
    demi, combien, p1 = 1.5, 12, tirage.uniform(0, 6.3)

    def levee(x, y):
        t = min(1.0, abs(y - 0.05) / (1.30 if y < 0.05 else 0.95))
        libre = (1 - (x / demi) ** 2) * (1 - t)
        return 0.64 * (1 - t ** 1.7) - 0.14 + libre * (0.06 * math.sin(3.3 * x + p1) + 0.04 * math.sin(7.0 * x + 3.0 * y + 2 * p1))
    _terre(F, n, levee, -1.25, 1.0, -demi, demi, ((10, 7), (5, 4), (2, 2)), variation=0.25, grain=0.0, mottes=5, graine=graine)
    fil = lambda z: 0.08 - 0.10 * (z - 0.30)  # l'axe d'un pieu à la hauteur z : tous penchent un peu vers l'ennemi
    lies = (0, 2, 5, 8, 11)
    for k in range(combien):
        x = -demi + 2 * demi * (k + 0.5) / combien + tirage.uniform(-0.02, 0.02)
        r, haut, pousse = tirage.uniform(0.092, 0.117), tirage.uniform(2.02, 2.25), tirage.uniform(-0.03, 0.03)
        if n == 2:  # de loin, une lame à pointe
            coins = [(x - 0.11, fil(0.3), 0.3), (x + 0.11, fil(0.3), 0.3), (x + 0.11, fil(1.85), 1.85), (x, fil(haut), haut), (x - 0.11, fil(1.85), 1.85)]
            for s in (1, -1):
                F.plaque([(a, b - 0.06 * s, c) for a, b, c in coins][::s], "poutre", [(p[0], p[2]) for p in coins[::s]], 0.3 + 0.4 * (k % 2))
            continue
        if abimee and k == 3:
            g.bois_rompu(F, (x, fil(0.30), 0.30), (x + 0.03, fil(1.30) - 0.03, 1.32), 2 * r, 1.7 * r, n, graine + 10 * k, eclats=0.34, variation=0.4)
            continue
        if abimee and k == 7:
            pousse = 0.20
        _pieu(F, n, (x, fil(0.30), 0.30), (x + pousse, fil(haut), haut), r, graine + 10 * k, (6, 4, 3), tirage.uniform(0.24, 0.36), tirage.uniform(0.15, 0.85))
        if n == 0 and k in lies:
            _brelage(F, x + pousse * 0.58, fil(1.42), r * 0.95, 0.145, 0.052, 1.42, graine + 10 * k + 5)
    if n == 2:
        return
    lisse = [(-demi, 0.145, 1.42), (-0.4, 0.150, 1.435), (0.5, 0.140, 1.405), (demi, 0.145, 1.42)] if n == 0 else [(-demi, 0.145, 1.42), (demi, 0.145, 1.42)]
    debut = len(F.points)
    _tube(F, lisse, [0.052] * len(lisse), (6, 4)[n], "poutre", graine=graine + 3, variation=0.5)
    F.creux.update({i: 0.85 for i in range(debut, len(F.points))})
    if abimee:
        g.planche(F, (-0.86, fil(1.02) - 0.128, 1.00), (-0.02, fil(1.18) - 0.125, 1.17), 0.17, 0.030, n, graine + 4, dehors=(0, -1, 0), dos=True, pas=9, variation=0.7)
        for x, z in ((0.62, 1.12), (0.95, 0.86)) if n == 0 else ():
            _trait(F, (x, fil(z) - 0.10, z), (0, -1, 0.1), graine + 5 + int(10 * x))
    if n == 0:
        for x, y in ((-0.9, -1.0), (0.75, 0.80)):
            _herbe(F, 0, (x, y, max(0.0, levee(x, y))), 0.17, 0.24, graine + 6 + int(3 * x), brins=5)
        for x, y, r in ((0.35, -0.92, 0.085), (0.52, -1.02, 0.055), (-1.15, 0.72, 0.07)):
            _caillou(F, (x, y, max(0.02, levee(x, y))), r, "rempart", graine + 8 + int(9 * x))


def chevaux_de_frise(F, n, graine):
    """Une poutre hérissée de pieux croisés, qu'on porte à quatre en travers d'un chemin : trois mètres selon x, ses pointes vers -y et vers +y."""
    tirage, h, paires = random.Random(graine), 0.70, (8, 8, 5)[n]
    g.poutre(F, (-1.5, 0, h - 0.01), (1.5, 0, h + 0.02), 0.17, 0.17, n, graine, dehors=(0, -1, 0), dos=True, pas=1.0, biseau=0.03, variation=0.3)
    for k in range(paires):
        for s in (-1, 1):
            a = math.radians(45 + tirage.uniform(-4, 4))
            d = g.unitaire(v3(tirage.uniform(-0.05, 0.05), s * math.sin(a), math.cos(a)))
            c = v3(-1.5 + 3.0 * (k + 0.5) / paires + s * 0.05 + tirage.uniform(-0.03, 0.03), 0, h)
            bas, long, r = -(h + 0.07) / d[2], 1.93 + tirage.uniform(-0.10, 0.09), tirage.uniform(0.036, 0.043)
            if n == 2:
                debut = len(F.points)
                _tube(F, [c + d * bas, c + d * (bas + long)], [0.046, 0.014], 3, "poutre", graine=graine + 20 * k + 7 * s, bouts=(False, False), variation=0.6)
                F.creux.update({i: 0.95 for i in range(debut, len(F.points))})
            else:
                _pieu(F, n, c + d * bas, c + d * (bas + long), r, graine + 20 * k + 7 * s, pointe=0.21, variation=tirage.uniform(0.2, 0.9), deux=n == 0)
    if n == 0:  # deux liens de fer tiennent la poutre qui se fend
        coin = 0.092
        for x in (-1.40, 1.38):
            _ceinture(F, lambda s: [(x + s, y, h + 0.02 * x / 3 + z) for y, z in ((coin, coin), (-coin, coin), (-coin, -coin), (coin, -coin))], 0.05, 0.006, graine + 3)


# ---------- Ce qui traîne dans le camp ----------

def _fer_de_lance(F, ou, dehors, long, large):
    """Un fer de lance à quatre pans : sa douille, sa lame en feuille, sa pointe."""
    c, d = v3(*ou), g.unitaire(v3(*dehors))
    e1 = g.unitaire(np.cross(v3(0.3, 1, 0.2), d))
    e2 = np.cross(d, e1)
    tours = [[c + d * s + e1 * a * x + e2 * b * y for x, y in ((1, 0), (0, 1), (-1, 0), (0, -1))] for s, a, b in ((-0.07, 0.018, 0.018), (long * 0.30, large / 2, 0.012))]
    for i in range(4):
        j, u = (i + 1) % 4, 0.06 * i
        F.plaque([tours[0][i], tours[0][j], tours[1][j], tours[1][i]], "fer", [(u, 0), (u + 0.05, 0), (u + 0.05, 0.12), (u, 0.12)], 0.8, 0.5)
        F.plaque([tours[1][i], tours[1][j], c + d * long], "fer", [(u, 0.12), (u + 0.05, 0.12), (u + 0.025, 0.12 + long * 0.7)], 1.0, 0.7)


def _ecu(n, graine, meuble) -> Forme:
    """Un écu dressé sur sa pointe, à l'origine, sa face vers -y : son champ dans la case écrue, qui prend la teinte du camp, son meuble en noir, son
    envers de bois. `meuble` : pal, fasce ou chevron."""
    T, l, h = Forme(), 0.27, 0.70
    demi = lambda v: l * (1 - max(0.0, (0.52 - v) / 0.52) ** 1.8)
    P = lambda x, v, e=0.0: v3(x, -0.055 * (1 - (x / l) ** 2) - e, h * v + 0.03 * (x / l) ** 2 * (v > 0.99))
    rangs = ((0.0, 0.07, 0.22, 0.45, 0.72, 1.0), (0.0, 0.14, 0.50, 1.0), (0.0, 0.42, 1.0))[n]
    rang = lambda v: rangs[round(v * (len(rangs) - 1))]
    _peau(T, n, "ecru", lambda u, v: P((2 * u - 1) * demi(rang(v)), rang(v)), (6, 2, 1)[n], len(rangs) - 1, None, graine, 0.75, dessous=False, plis=lambda u, v: 0.5)
    _peau(T, n, "poutre", lambda u, v: P((1 - 2 * u) * demi(rang(v)), rang(v), -0.007), (2, 2, 1)[n], len(rangs) - 1, None, graine + 1, 0.4, dessous=False)
    if n == 2:
        return T
    borne = lambda x, v: max(-demi(v), min(demi(v), x))
    noir = lambda u, v: (0.52 + 0.012 * u, 0.30 + 0.012 * v)
    if meuble == "pal":
        bande = lambda u, v: ((2 * u - 1) * 0.055, 0.10 + 0.905 * v)
    elif meuble == "fasce":
        bande = lambda u, v: ((2 * u - 1) * l, 0.55 + 0.20 * v)
    else:
        bande = lambda u, v: (l * (2 * u - 1), 0.40 + 0.34 * (1 - abs(2 * u - 1)) + 0.17 * v)

    def point(u, v):
        x, haut = bande(u, v)
        return P(borne(x, haut), min(haut, 1.0), 0.004)
    _peau(T, n, "charbon", point, 2 if meuble == "pal" or n else 6, 4 if meuble == "pal" and n == 0 else 1, None, graine + 2, 0.6, dessous=False, uv=noir)
    return T


def faisceau_d_armes(F, n, graine):
    """Des lances et une vouge dressées en faisceau et nouées aux deux tiers de leur hauteur, un pennon à la plus haute ; trois écus y sont appuyés,
    un chapel de fer est posé à côté."""
    tirage, armes = random.Random(graine), (7, 7, 4)[n]
    for k in range(armes):
        t = 2 * math.pi * k / armes + 0.25 + tirage.uniform(-0.12, 0.12)
        pied = v3(0.60 * math.cos(t), 0.60 * math.sin(t), -0.06)
        d = g.unitaire(v3(-0.05 * math.sin(t), 0.05 * math.cos(t), 1.92) - pied)
        tete = pied + d * (2.72 if k == 0 else tirage.uniform(2.40, 2.66))
        _perche(F, [pied, tete], [0.019, 0.016] if n == 0 else [0.022, 0.019], (6, 4, 4)[n], k % len(VIEUX_BOIS), graine + k, bouts=(False, False), variation=tirage.uniform(0.1, 0.8))
        if k == 3 and n < 2:  # la vouge : une large lame droite, son dos, sa pointe en biais
            e1 = g.unitaire(np.cross(d, v3(0, 0, 1)))
            e2 = np.cross(d, e1)
            lame = [(-0.10, -0.022), (-0.10, 0.022), (0.05, 0.030), (0.12, 0.062), (0.34, 0.056), (0.47, -0.024)]
            for s in (1, -1):
                coins = [tete + d * a + e1 * b + e2 * 0.005 * s for a, b in lame]
                F.plaque(coins[::-s], "fer", [(b, a) for a, b in lame][::-s], 1.0, 0.6)
        elif n < 2:
            _fer_de_lance(F, tete, d, 0.24 if k % 2 else 0.17, 0.062 if k % 2 else 0.048)
        if k == 0 and n < 2:
            _flamme(F, n, tete - d * 0.10, 0.46, 0.17, graine + 15, (0.9, -0.42, 0))
    _tour_de_corde(F, n, (0, 0, 1.92), (0, 0, 1), 0.066, 2, graine + 20, 0.018, cotes=8)
    for k, meuble in enumerate(("chevron", "pal", "fasce")):
        T = _ecu(n, graine + 30 + 5 * k, meuble).tourner(-0.43, "x").tourner(0.10 - 0.12 * k, "y").deplacer(0, -0.77, -0.01)
        F.ajouter(T.tourner(2 * math.pi * k / 3 + (0.12, -0.2, 0.1)[k]))
    if n < 2:
        x, y = 0.55, -0.62
        _empile(F, n, "fer", [(x, y, 0.005, 0.185, 0.165), (x, y, 0.035, 0.120, 0.110), (x + 0.01, y, 0.115, 0.108, 0.098), (x + 0.015, y, 0.165, 0.062, 0.058), (x + 0.02, y, 0.180, 0.012, 0.012)], (12, 7, 5), graine + 50, 0.9, usure=0.3)


def fanion_du_camp(F, n, graine):
    """Le fanion d'une compagnie, au bout d'une hampe fichée en terre : un champ uni à la couleur du camp, bordé de toile écrue, qui finit en deux
    queues. (0, 0, 0) est le pied de la hampe ; l'étoffe flotte vers x."""
    h, long, haut, bord = 4.2, 1.70, 0.86, 0.085
    p1 = random.Random(graine).uniform(0, 6.3)
    _tube(F, [(0, 0, -0.6), (0.015, 0, h * 0.5), (0, 0, h)], [0.036, 0.031, 0.022], (7, 5, 3)[n], "poutre", graine=graine, bouts=(False, False), variation=0.6)
    _pomme(F, n, (0, 0, h + 0.05), 0.047, graine + 1)

    def f(u, v):
        fend = -0.44 * long * (1 - abs(2 * v - 1)) * max(0.0, (u - 0.42) / 0.58)
        x = long * u + fend
        return v3(0.028 + x, 0.085 * x * math.sin(4.6 * x + p1) + 0.02 * math.sin(9 * v + 3 * u + p1) * u, h - 0.10 - haut * (1 - v) * (1 - 0.30 * u) - 0.10 * u - 0.13 * u * u)
    plis = lambda u, v: math.sin(4.6 * long * u + p1)
    # Le champ et son ourlet ont les mêmes rangs : la bande cousue, des deux côtés, est partout à fleur d'étoffe.
    rangs = ((0.0, bord / haut, 0.3, 0.5, 0.7, 1 - bord / haut, 1.0), (0.0, bord / haut, 0.5, 1 - bord / haut, 1.0), (0.0, 0.5, 1.0))[n]
    nu, nv = (12, 6, 2)[n], len(rangs) - 1
    _peau(F, n, "ecru", lambda u, v: f(u, rangs[round(v * nv)]), nu, nv, lambda u, v: 0.9 * u, graine + 2, 0.6, plis=plis)
    if n == 2:
        return
    for sens in (1, -1):
        le = lambda u, sens=sens: u if sens > 0 else 1 - u
        for bas, dessus in ((0, 1), (nv - 1, nv)):
            _peau(F, n, "toile", lambda u, v, bas=bas, dessus=dessus, le=le, sens=sens: f(le(u), rangs[dessus if v > 0.5 else bas]) + v3(0, -0.009 * sens, 0), nu, 1,
                  lambda u, v, le=le: 0.9 * le(u), graine + 3, 0.5, dessous=False, plis=lambda u, v, le=le: plis(le(u), v))


def chaudron_du_camp(F, n, graine):
    """Le foyer du camp : un cercle de pierres noircies, ses braises, un chaudron pendu par sa chaîne à un trépied, une brassée de bûches à côté. Le
    jeu pose la flamme au centre, à ras du bois."""
    tirage = random.Random(graine)
    pierres = (9, 8, 5)[n]
    for k in range(pierres):
        t, r = 2 * math.pi * k / pierres + tirage.uniform(-0.12, 0.12), tirage.uniform(0.095, 0.135) * (1.0, 1.0, 1.4)[n]
        debut = len(F.points)
        _caillou(F, (0.43 * math.cos(t), 0.43 * math.sin(t), 0.02), r, "moellons", graine + 3 * k, 0.8, 1.1)
        for i in range(debut, len(F.points)):  # la suie, du côté du feu
            F.creux[i] = min(1.0, max(0.30, 0.30 + 3.6 * (math.hypot(*F.points[i][:2]) - 0.36)))
    _empile(F, n, "charbon", [(0, 0, -0.12, 0.38, 0.38), (0, 0, 0.02, 0.33, 0.33), (0.02, 0, 0.06, 0.12, 0.11)], (12, 7, 5), graine + 40, 0.9, bosse=0.06)
    for k in range((5, 4, 0)[n]):
        t = 2 * math.pi * k / 5 + 0.3
        a, b = v3(0.37 * math.cos(t), 0.37 * math.sin(t), 0.05), v3(0.04 * math.cos(t), 0.04 * math.sin(t), 0.15)
        debut = len(F.points)
        _tube(F, [a, a * 0.6 + b * 0.4], [0.040, 0.037], (6, 4)[n], "poutre", graine=graine + 45 + k, bouts=(True, False), couche_bout="bois_clair", variation=0.5)
        premier = len(F.faces)
        g.tube(F, [a * 0.6 + b * 0.4, b], [0.0375, 0.027], (6, 4)[n], "couleurs", graine=graine + 50 + k, variation=0.3, bouts=(False, True))
        for i in range(premier, len(F.faces)):
            F.uvs[i] = [case("charbon", 0.25 + 0.09 * c, 0.25 + 0.11 * k + 0.05 * (c % 2)) for c in range(len(F.faces[i]))]
    for k in range(4 if n == 0 else 0):
        t = 1.7 * k + 0.8
        _caillou(F, (0.13 * math.cos(t), 0.13 * math.sin(t), 0.075), 0.038, "braise", graine + 60 + k)
    # Le trépied, sa chaîne, le chaudron et son anse.
    tete = v3(0, 0, 1.66)
    for k in range(3):
        d = v3(math.cos(2 * math.pi * k / 3 + 0.85), math.sin(2 * math.pi * k / 3 + 0.85), 0)
        axe = [d * 0.74 + (0, 0, -0.10), d * 0.36 + (0.01, 0, 0.80), tete - d * 0.075 + (0, 0, 0.10 + 0.03 * k)]
        _tube(F, axe if n == 0 else axe[::2], [0.031, 0.029, 0.025] if n == 0 else [0.031, 0.026], (6, 4, 3)[n], "poutre", graine=graine + 70 + k, bouts=(False, True), couche_bout="bois_clair", variation=(0.2, 0.7, 0.45)[k])
    if n < 2:
        _tour_de_corde(F, n, tete + (0, 0, 0.02), (0, 0, 1), 0.052, 2, graine + 75, 0.014, cotes=7)
        maillons = 10 if n == 0 else 1
        _tube(F, [tete + (0, 0, -0.02 - 0.555 * i / maillons) for i in range(maillons + 1)], [0.013 if i % 2 else 0.006 for i in range(maillons + 1)] if n == 0 else [0.009, 0.009], 4 if n == 0 else 3, "fer", graine=graine, bouts=(False, False), variation=0.5)
        arc = (7, 4)[n]
        _tube(F, [(0.245 * math.cos(q), 0.03 * math.sin(q), 0.815 + 0.28 * math.sin(q)) for q in (math.pi * i / arc for i in range(arc + 1))], [0.010] * (arc + 1), (4, 3)[n], "fer", graine=graine + 1, bouts=(False, False), variation=0.4)
    pot = [(0.09, 0.40), (0.20, 0.455), (0.262, 0.58), (0.250, 0.71), (0.228, 0.775), (0.262, 0.815), (0.238, 0.815), (0.215, 0.755)] if n < 2 else [(0.10, 0.40), (0.26, 0.58), (0.245, 0.80)]
    _empile(F, n, "fer", [(0, 0, z, r, r) for r, z in pot], (14, 8, 6), graine + 80, 0.35, fermes=(True, True), dessus="drap_brun")
    if n < 2:
        _tube(F, [(0.05, 0.04, 0.70), (0.235, 0.12, 1.03)], [0.010, 0.013], (5, 3)[n], "bois_clair", graine=graine + 81, variation=0.2)
    # La brassée de bûches.
    for k, (y, z) in enumerate(((0.60, 0.045), (0.70, 0.050), (0.80, 0.045), (0.65, 0.130), (0.75, 0.132)) if n < 2 else ((0.70, 0.07),)):
        x, r = tirage.uniform(-0.05, 0.05), tirage.uniform(0.045, 0.053) if n < 2 else 0.09
        _tube(F, [(x - 0.29, y + 0.01, z), (x + 0.28, y - 0.01, z + 0.004)], [r, r * 0.95], (6, 4, 4)[n], "poutre", graine=graine + 90 + k, couche_bout="bois_clair", variation=tirage.uniform(0.2, 0.9))


def _bache(F, n, ou, a, b, h, cap, graine):
    """Une bâche jetée sur un tas : son dessus se bosselle sur ce qu'elle couvre, ses bords tombent en plis et traînent à terre ; une corde la barre.
    `a` et `b` : les demi-côtés du tas ; `h` : sa hauteur."""
    tirage = random.Random(graine)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    nu, nv = ((12, 10), (6, 5), (3, 3))[n]
    T = Forme()

    def cours(s, cote):
        t = max(0.0, (abs(s) - 0.55) / 0.45)
        return math.copysign(min(abs(s) / 0.55, 1.0) * cote + 0.15 * t ** 1.4, s), t

    def f(u, v):
        (x, tx), (y, ty) = cours(2 * u - 1, a), cours(2 * v - 1, b)
        t, q = max(tx, ty), math.atan2(y, x)
        dessus = h * (1 - 0.10 * (x / a) ** 2 + (n < 2) * (0.10 * math.sin(2.6 * x / a + p1) + 0.07 * math.sin(2.9 * y / b + p2)))
        plis = 0.042 * math.sin(6 * q + p1) * min(1.0, 1.5 * t) * (n < 2)
        return v3(x + plis * math.cos(q), y + plis * math.sin(q), dessus * (1 - t ** 1.15) - 0.05 * t)
    _peau(T, n, "toile", f, nu, nv, None, graine, 0.55, dessous=False, plis=lambda u, v: 0.45 * math.sin(6 * math.atan2((2 * v - 1) * b, (2 * u - 1) * a) + p1) * (max(abs(2 * u - 1), abs(2 * v - 1)) > 0.6) + 0.3)
    if n == 0:
        for u in (0.34, 0.63):
            _tube(T, [f(u + 0.02 * math.sin(7 * v), v) + v3(0, 0, 0.012) + v3(0, 0.012 * (2 * v - 1), 0) for v in (i / 10 for i in range(11))], [0.013] * 11, 3, "toile", graine=graine + 2, bouts=(False, False), variation=0.1)
    F.ajouter(T.tourner(cap), ou)


def _sac_debout(F, n, ou, r, h, penche, cap, graine):
    """Un sac plein posé sur son fond, son col lié, affaissé d'un côté."""
    T = Forme()
    _empile(T, n, "toile", [(0, 0, 0, r * 0.82, r * 0.74), (0.01, 0, h * 0.20, r * 1.02, r * 0.95), (0.02, 0, h * 0.50, r * 0.95, r * 0.90), (0.03, 0, h * 0.74, r * 0.62, r * 0.58), (0.035, 0, h * 0.84, r * 0.22, r * 0.21), (0.04, 0, h, r * 0.42, r * 0.30)], (10, 6, 4), graine, bosse=0.05, cote=0.35)
    if n == 0:
        _tour_de_corde(T, 0, (0.035, 0, h * 0.84), (0, 0, 1), r * 0.22, 2, graine + 1, 0.009, cotes=6)
    F.ajouter(T.tourner(penche, "y").tourner(cap), ou)


def _selle(n, graine) -> Forme:
    """Une selle d'armes sur son tapis de laine, le garrot vers +x : un siège de cuir entre deux arçons de bois relevés, deux quartiers qui pendent,
    les étriers. L'origine est au creux du siège, sur le bois qui la porte."""
    T = Forme()

    def a_cheval(demis, forme, nu, nom, teinte, uv, plis):
        """Une peau posée en travers du bois. `demis` : son profil d'un côté, du bas vers le faîte ; `forme(s, bas)` : la place, le long du bois, et la
        levée d'un point, s allant de -1, vers la croupe, à 1, vers le garrot."""
        travers = [(-y, z) for y, z in demis] + [(y, z) for y, z in demis[-2::-1]]
        creux, nv = min(z for _, z in demis), len(travers) - 1

        def f(u, v):
            y, z = travers[round(v * nv)]
            x, leve = forme(2 * u - 1, max(0.0, z / creux))
            return v3(x, y, z + leve)
        _peau(T, n, nom, f, nu, nv, None, graine, teinte, dessous=n < 2, uv=uv, plis=plis)
    if n < 2:
        a_cheval(((0.262, -0.33), (0.245, -0.14), (0.185, 0.00), (0.0, 0.050)) if n == 0 else ((0.262, -0.33), (0.185, 0.00), (0.0, 0.050)),
                 lambda s, bas: (0.315 * s - 0.02 + 0.03 * bas, 0.012 * math.sin(5.0 * s) * bas), (4, 2)[n], "laine", 0.35, None, lambda u, v: 0.5 * math.sin(9 * u + 5 * v))
    a_cheval(((0.285, -0.47), (0.288, -0.40), (0.275, -0.20), (0.205, -0.01), (0.105, 0.060), (0.0, 0.078)) if n == 0 else ((0.285, -0.45), (0.21, -0.01), (0.0, 0.078)),
             lambda s, bas: ((0.225 - 0.085 * bas - 0.05 * (bas > 0.98)) * s + 0.075 * bas, 0.075 * abs(s) ** 2.4 * (1 - min(1.0, 2 * bas))), (6, 4, 2)[n], "cuir", 0.45,
             lambda u, v: (0.05 + 0.9 * u, 0.05 + 0.9 * v), lambda u, v: 0.35)
    if n < 2:  # les arçons : une planche cintrée, plus haute au milieu, habillée de cuir et penchée vers le dehors
        k = (8, 4)[n]
        for x, penche, haut in ((-0.215, -0.085, 0.265), (0.215, 0.055, 0.215)):
            dedans = lambda q, e: v3(x + e, 0.212 * math.cos(q), -0.035 + 0.12 * math.sin(q))
            dehors = lambda q, e: v3(x + e + penche * math.sin(q), 0.246 * math.cos(q), -0.055 + haut * math.sin(q) ** 0.8)
            angles = [math.pi * i / k for i in range(k + 1)]
            for a, b, sens, gris in ((lambda q: dedans(q, 0.016), lambda q: dehors(q, 0.016), -1, 0.25), (lambda q: dedans(q, -0.016), lambda q: dehors(q, -0.016), 1, 0.25),
                                     (lambda q: dehors(q, -0.016), lambda q: dehors(q, 0.016), 1, 0.8)):
                bas_, haut_ = [[T.sommet(cote(q)) for q in angles] for cote in (a, b)]
                for i in range(k):
                    quatre = [bas_[i], bas_[i + 1], haut_[i + 1], haut_[i]][::sens]
                    lieux = [case("cuir", 0.2 + 0.6 * (i + di) / k, 0.35 + 0.25 * h) for di, h in ((0, 0), (1, 0), (1, 1), (0, 1))][::sens]
                    T.face(quatre, "couleurs", lieux, gris, 0.0, True)
    if n == 0:
        for s in (-1, 1):  # l'étrivière et l'étrier
            x, y = 0.055, s * 0.300
            coins = [(x - 0.017, y - s * 0.012, -0.10), (x + 0.017, y - s * 0.012, -0.10), (x + 0.017, y, -0.56), (x - 0.017, y, -0.56)]
            for sens in (1, -1):
                T.plaque([v3(*p) + v3(0, 0.002 * sens * -1, 0) for p in coins][::sens], "couleurs", [case("cuir", *q) for q in ((0.4, 0.8), (0.5, 0.8), (0.5, 0.2), (0.4, 0.2))][::sens], 0.0)
            _tube(T, [(x + 0.062 * math.sin(q), y + s * 0.002, -0.625 - 0.068 * math.cos(q)) for q in (2 * math.pi * i / 7 for i in range(8))], [0.009] * 8, 3, "fer", graine=graine + 3, bouts=(False, False), variation=0.7)
    return T


def _treteau(F, n, a, b, h, graine):
    """Un tréteau de perches : une barre de a à b, à la hauteur h, deux pieds en croix."""
    a, b = v3(*a, h), v3(*b, h)
    d = g.unitaire(b - a)
    travers = v3(-d[1], d[0], 0)
    _tube(F, [a, b], [0.050, 0.046], (6, 4, 3)[n], "poutre", graine=graine, couche_bout="bois_clair", variation=0.4)
    for k, p in enumerate((a + d * 0.12, b - d * 0.12)):
        for s in (-1, 1):
            _tube(F, [p + travers * s * 0.30 + d * 0.02 * s - (0, 0, h + 0.05), p - travers * s * 0.055 + d * 0.02 * s + (0, 0, 0.10)], [0.030, 0.027], (5, 3, 3)[n], "poutre", graine=graine + 1 + 2 * k + s, bouts=(False, n == 0), couche_bout="bois_clair", variation=0.3 + 0.2 * k)
        if n == 0:
            _tour_de_corde(F, 0, p + (0, 0, 0.01), d, 0.058, 2, graine + 7 + k, 0.012, cotes=6)


def bagages(F, n, graine, sorte=0):
    """Le train d'un homme d'armes, posé à terre. 0 : un tas sous sa bâche, un coffre ferré, deux sacs. 1 : une selle sur son tréteau, un tonneau, un
    ballot cordé, un sac, un rouleau de toile."""
    if sorte == 0:
        _bache(F, n, (-0.44, 0.16, 0), 0.40, 0.29, 0.66, 0.10, graine)
        coffre(C := Forme(), min(2, n + 1), graine + 10)
        F.ajouter(C.tourner(-0.16), (0.50, 0.10, 0.03))
        _sac_debout(F, n, (0.02, -0.40, 0), 0.20, 0.62, -0.14, 0.5, graine + 20)
        _sac_debout(F, n, (0.42, -0.46, 0), 0.17, 0.50, 0.16, 0.3, graine + 25)
        return
    _treteau(F, n, (-0.92, 0.12), (0.06, 0.22), 0.86, graine)
    F.ajouter(_selle(n, graine + 10).tourner(0.10), (-0.42, 0.17, 0.90))
    F.ajouter(_fut(max(1, n), graine + 20, 0.27, 0.70, (16, 10, 6)), (0.58, 0.30, 0))
    _ballot(B := Forme(), max(1, n), graine + 30, 0.72, 0.44, 0.34, "toile", 2)
    F.ajouter(B.tourner(0.35), (0.42, -0.36, 0))
    _sac_debout(F, n, (-0.30, -0.42, 0), 0.18, 0.54, 0.12, 2.6, graine + 40)


# ---------- La bombarde ----------

def bombarde(F, n, graine):
    """Une courte bombarde de fer forgé, la bouche vers -y : sa volée, des douves serrées par des cercles, et sa chambre plus étroite. Elle est liée sur
    un affût de madriers ; un coin la hausse, une butée encaisse le recul ; trois boulets attendent à côté."""
    bouche, culasse = v3(0, -1.24, 0.80), v3(0, 0.74, 0.55)
    long = math.dist(bouche, culasse)
    d = (culasse - bouche) / long
    axe = lambda s: bouche + d * s
    # Le tube, tourné debout puis couché sur son affût : du fond de l'âme à la bouche, puis d'un cercle à l'autre jusqu'au bouton de culasse.
    if n < 2:
        profil = [(0.60, 0.135), (0.012, 0.145), (0.0, 0.158), (0.0, 0.246), (0.035, 0.262), (0.115, 0.258), (0.125, 0.212)]
        for s in (0.26, 0.45, 0.64, 0.83, 1.02):
            profil += [(s, 0.210), (s + 0.045, 0.242), (s + 0.09, 0.209)]
        profil += [(1.18, 0.210), (1.20, 0.252), (1.30, 0.250), (1.33, 0.150)]
        for s in (1.50, 1.68):
            profil += [(s, 0.142), (s + 0.035, 0.168), (s + 0.07, 0.142)]
        profil += [(1.86, 0.142), (1.88, 0.180), (1.95, 0.178), (1.985, 0.060), (2.03, 0.068), (2.05, 0.030)]
        if n == 1:
            profil = [(0.30, 0.140), (0.0, 0.150), (0.0, 0.258), (0.12, 0.258), (0.14, 0.222), (1.18, 0.222), (1.20, 0.252), (1.32, 0.250), (1.34, 0.150), (1.86, 0.148), (1.88, 0.180), (1.98, 0.170), (2.04, 0.050)]
    else:
        profil = [(0.0, 0.255), (1.30, 0.240), (1.34, 0.155), (2.0, 0.165)]
    T = Forme()
    e1 = v3(1, 0, 0)
    e2 = np.cross(d, e1)
    k = (14, 8, 5)[n]
    ronds, parcours = [], [0.0]
    for q, (s, r) in enumerate(profil):
        ronds.append([T.sommet(axe(s) + (e1 * math.cos(t) + e2 * math.sin(t)) * r) for t in (2 * math.pi * i / k for i in range(k))])
        if q:
            parcours.append(parcours[-1] + math.dist(profil[q - 1], profil[q]))
    for q in range(len(ronds) - 1):
        for i in range(k):
            j = (i + 1) % k
            u0, u1 = 1.4 * i / k, 1.4 * (i + 1) / k
            T.face((ronds[q][i], ronds[q][j], ronds[q + 1][j], ronds[q + 1][i]), "fer", ((u0, parcours[q]), (u1, parcours[q]), (u1, parcours[q + 1]), (u0, parcours[q + 1])), 0.35, 0.45, True)
    for rond, sens in ((ronds[0], -1), (ronds[-1], 1)):
        T.plaque([T.points[i] for i in rond[::sens]], "fer", [(0.1 * math.cos(2 * math.pi * i / k), 0.1 * math.sin(2 * math.pi * i / k)) for i in range(k)][::sens], 0.0 if sens < 0 else 0.3)
    F.ajouter(T)
    # L'affût : deux longs madriers sur trois traverses, deux joues où le tube repose, la butée derrière la culasse.
    bois = dict(dos=True, pas=1.2)
    for s in (-1, 1):
        g.poutre(F, (s * 0.20, -1.12, 0.30), (s * 0.20, 1.30, 0.30), 0.24, 0.22, n, graine + 10 + s, dehors=(s, 0, 0), biseau=0.02, variation=0.35 + 0.2 * s, **bois)
        g.poutre(F, (s * 0.265, -0.86, 0.555), (s * 0.265, 0.66, 0.475), 0.24, 0.13, n, graine + 13 + s, dehors=(s, 0, 0), biseau=0.02, variation=0.6 - 0.2 * s, **bois)
    for y in (-0.86, 0.12, 1.08) if n < 2 else (-0.86, 1.08):
        g.poutre(F, (-0.58, y, 0.09), (0.58, y + 0.02, 0.09), 0.20, 0.20, n, graine + 20 + int(9 * y), dehors=(0, 0, 1), biseau=0.02, **bois)
    g.poutre(F, (-0.44, 0.985, 0.60), (0.44, 0.985, 0.60), 0.40, 0.24, n, graine + 30, dehors=(0, -1, 0), biseau=0.03, variation=0.5, **bois)
    if n < 2:
        for s in (-1, 1):  # les étais de la butée
            g.poutre(F, (s * 0.20, 1.10, 0.74), (s * 0.20, 1.29, 0.38), 0.12, 0.13, n, graine + 33 + s, dehors=(s, 0, 0), **bois)
        # Le coin qui hausse la culasse, et sa queue.
        coin = {(i, j, h): v3(0.11 * (2 * i - 1), 0.44 + 0.46 * j, 0.40 + (0.055 + 0.065 * j) * h) for i in (0, 1) for j in (0, 1) for h in (0, 1)}
        g.pierre(F, coin, n, graine + 36, couche="poutre", biseau=0.008, faces="agdhfb", variation=0.9)
        # Les brides de fer qui tiennent le tube à ses joues.
        for s, r in ((0.59, (0.215, 0.232)[n]), (1.14, (0.215, 0.232)[n]), (1.625, (0.147, 0.157)[n])):
            c, m = axe(s), (10, 6)[n]
            arc = [c + (e1 * math.cos(t) + e2 * math.sin(t) * (1 if e2[2] > 0 else -1)) * r for t in (math.pi * i / m for i in range(m + 1))]
            joue = 0.681 - 0.0526 * (c[1] + 0.86)  # le dessus des joues, à l'aplomb de la bride
            for bout, cote in ((0, 1), (-1, -1)):
                y = arc[bout][1]
                pli = [v3(cote * 0.344, y, joue - 0.13), v3(cote * 0.344, y, joue), v3(cote * (r + 0.02), y, joue)]
                arc = pli + arc if cote > 0 else arc + pli[::-1]
                if n == 0:
                    _clou(F, (cote * 0.344, y, joue - 0.10), (cote, 0, 0), 0.016, 0.012)
            for a, b in zip(arc, arc[1:]):
                dehors = np.cross(d, b - a) * (1 if np.cross(d, b - a) @ ((a + b) / 2 - c) > 0 else -1)
                _facette(F, [a - d * 0.030, b - d * 0.030, b + d * 0.030, a + d * 0.030], dehors, "fer", None, 0.9, 0.75)
    for k, (x, y, z) in enumerate(((0.66, -0.52, 0.13), (0.90, -0.34, 0.125), (0.72, -0.20, 0.13)) if n < 2 else ((0.76, -0.36, 0.13),)):
        F.ajouter(_boule_taillee(min(2, n + 1), 0.138, graine + 40 + k), (x, y, z))


# ---------- L'inscription au catalogue ----------

def inscrire(inscrire_une):
    for k in range(2):
        inscrire_une(f"echelle_d_assaut_{k}", "siege", 0, echelle, rapiecee=bool(k))
    inscrire_une("belier_toit", "siege", 0, belier_toit)
    inscrire_une("belier_poutre", "siege", 0, belier_poutre)
    for nom, cote in (("g", 1), ("d", -1)):
        inscrire_une(f"courtine_brisee_{nom}", "siege", 2, courtine_brisee, cote=cote)
    for k in range(2):
        inscrire_une(f"courtine_abimee_{k}", "siege", 2, courtine_abimee, sorte=k)
    inscrire_une("escalier_de_siege", "siege", 0, escalier)
    for k in range(2):
        inscrire_une(f"eboulis_{k}", "siege", 0, eboulis, sorte=k)
    for k in range(3):
        inscrire_une(f"gravats_{k}", "siege", 0, gravats, sorte=k)
    inscrire_une("trebuchet_bati", "siege", 0, trebuchet_bati)
    inscrire_une("trebuchet_verge", "siege", 0, trebuchet_verge)
    inscrire_une("trebuchet_fronde", "siege", 0, trebuchet_fronde)
    inscrire_une("corde_tendue", "siege", 0, corde_tendue)
    inscrire_une("terre_plein", "siege", 0, terre_plein)
    for k in range(2):
        inscrire_une(f"chicot_{k}", "siege", 0, chicot, gros=bool(k))
    inscrire_une("boulet", "siege", 0, boulet)
    inscrire_une("tas_de_boulets", "siege", 0, tas_de_boulets)
    inscrire_une("mantelet_0", "siege", 0, mantelet)
    inscrire_une("mantelet_1", "siege", 0, mantelet_de_claies)
    inscrire_une("tente_longue_0", "siege", 0, tente_longue)
    inscrire_une("tente_longue_1", "siege", 0, tente_longue, ouverte=True)
    inscrire_une("tente_ronde", "siege", 0, tente_ronde)
    inscrire_une("pavillon_du_chef", "siege", 0, pavillon_du_chef)
    for k in range(2):
        inscrire_une(f"palissade_{k}", "siege", 0, palissade, abimee=bool(k))
    inscrire_une("chevaux_de_frise", "siege", 0, chevaux_de_frise)
    inscrire_une("faisceau_d_armes", "siege", 0, faisceau_d_armes)
    inscrire_une("chaudron_du_camp", "siege", 0, chaudron_du_camp)
    inscrire_une("fanion_du_camp", "siege", 0, fanion_du_camp)
    for k in range(2):
        inscrire_une(f"bagages_{k}", "siege", 0, bagages, sorte=k)
    inscrire_une("bombarde", "siege", 0, bombarde)
    # Les vantaux vont avec la porte qu'ils ferment, dans son fichier.
    inscrire_une("fort_vantaux_clos", "chateau", 3, vantaux_clos)
    inscrire_une("fort_vantaux_brises", "chateau", 3, vantaux_brises)
