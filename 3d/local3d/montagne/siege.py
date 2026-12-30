"""Ce qu'un siège dresse au pied des murs, et ce qu'il en laisse : les échelles, le bélier sous son toit, la courtine percée, son
éboulis et ses gravats.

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
from forteresse import CHEMIN, COURTINE, EPAISSEUR, PIED, _merlons, _talus, paroi
from geometrie import Forme, v3
from rues import _tube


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


def _tour_de_corde(F, n, centre, axe, r, tours, graine, gros=0.012):
    """Une corde enroulée serré autour de deux bois : ses tours se lisent à leur renflement."""
    if n == 2:
        return
    c, d, k = v3(*centre), g.unitaire(v3(*axe)), (2 * tours if n == 0 else 1)
    long = 2 * gros * tours
    _tube(F, [c + d * long * (i / k - 0.5) for i in range(k + 1)], [r + (gros * 1.7 if i % 2 else gros * 0.5) if n == 0 else r + gros for i in range(k + 1)], 5 if n == 0 else 4, "toile",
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


def _roue_pleine(F, n, centre, cote, graine):
    """Une roue de trois madriers joints par deux tasseaux, son moyeu, l'esse qui la retient ; `cote` dit où est le dehors."""
    tirage = random.Random(graine)
    c, r, e, k, a0 = v3(*centre), RAYON_DE_ROUE, 0.12, (16, 10, 6)[n], tirage.uniform(0, 3.1)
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
    joints = (-0.15 + tirage.uniform(-0.02, 0.02), 0.14 + tirage.uniform(-0.02, 0.02))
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
            long = math.sqrt((r - 0.05) ** 2 - s ** 2)
            g.poutre(F, dans((-long, s), 1) + x * 0.018, dans((long, s + tirage.uniform(-0.02, 0.02)), 1) + x * 0.018, 0.085, 0.036, 1, graine + 5 + int(s * 10), dehors=x, usure=0.3)
    moyeu = [(0.5, 0.118), (0.80, 0.112), (1.12, 0.088)] if n == 0 else [(0.5, 0.11), (1.1, 0.09)]
    _tube(F, [c + x * (e * q) for q, _ in moyeu], [q for _, q in moyeu], (9, 5)[n], "poutre", graine=graine + 7, bouts=(False, True), variation=0.3)
    if n == 0:
        _tube(F, [c + x * (e * 1.1), c + x * (e * 1.75)], [0.050, 0.044], 6, "poutre", graine=graine + 8, bouts=(False, True), variation=0.55)
        g.bloc(F, *sorted((c[0] + cote * e * 1.40, c[0] + cote * e * 1.55)), c[1] - 0.011, c[1] + 0.011, c[2] - 0.085, c[2] + 0.095, 1, graine + 9, couche="fer", faces="agdhfb")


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

    def bloc(u0, u1, y0, y1, z0, z1, k, couche="rempart", faces="ahb", biseau=0.022, jeu=0.012, tourne=None, variation=None, du_mur=False, m=n):
        """Une pierre du mur, de la longueur u0 à u1. `y0` peut suivre l'empattement ; `du_mur` : sa face avant porte l'image du mur
        autour d'elle, sinon une seule pierre."""
        P, avance = Forme(), y0 if callable(y0) else lambda z: y0
        (xa, xb), zm = sorted((X(u0), X(u1))), (z0 + z1) / 2
        c = v3((xa + xb) / 2, (avance(zm) + y1) / 2, zm)
        coins = {(i, j, q): v3((xa, xb)[i], y1 if j else avance((z0, z1)[q]), (z0, z1)[q]) - c for i in (0, 1) for j in (0, 1) for q in (0, 1)}
        g.pierre(P, coins, m, graine + k, couche=couche, biseau=biseau, jeu=jeu, faces=faces.replace("d", bout), variation=variation)
        demi = np.maximum((np.array([coins[1, 1, 1], -coins[0, 0, 0]]).max(0)), 0.02)
        if couche in PIERRES:
            _une_pierre(P, couche, demi, random.Random(graine * 7 + k))
        if du_mur:
            normales, _ = P.normales_des_faces()
            for f, ids in enumerate(P.faces):
                if normales[f][1] < -0.8:
                    P.uvs[f] = [(P.points[i][0] + c[0], P.points[i][2] + c[2]) for i in ids]
        _poser(F, P, c, tourne)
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
            v, pts, coupes = tirage.uniform(0.35, 0.6), [v3(*c) for c in coins], []
            # Un carreau gauche se coupe par celle de ses diagonales qui le plie le moins, et chaque moitié a sa normale : d'un seul
            # tenant, l'une des deux serait éclairée à l'envers.
            for s in (0, 1):
                moities = ((s, s + 1, s + 2), (s, s + 2, (s + 3) % 4))
                a, b = (np.cross(pts[q] - pts[o], pts[r] - pts[o]) for o, q, r in moities)
                coupes.append((float(a @ b) / max(float(np.linalg.norm(a) * np.linalg.norm(b)), 1e-12), moities, (a, b)))
            for moitie, normale in zip(*max(coupes, key=lambda c: c[0])[1:]):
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
                                 du_mur=not franche, m=1 if enfonce or not franche and k % 5 < 3 else 0)
                        else:
                            bloc(u - long, min(u + sort, COURTINE), EPAISSEUR - fond, EPAISSEUR + (0.030 if franche else 0.010), bas + 0.003, bas + h - 0.003, 200 + k, couche="moellons", faces="fdhb", jeu=0.022,
                                 tourne=penche, m=0 if k % 4 == 0 and not enfonce else 1)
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
    # Le parapet : un demi-merlon debout, l'allège du créneau rompue en gradins.
    fin = 0.78
    _merlons(F, *((0, fin) if cote > 0 else (COURTINE - fin, COURTINE)), CHEMIN, n, graine + 100, depart=0.475 if cote > 0 else 1.5 - fin + 0.475 - 0.55)
    face([(fin, 0.0, CHEMIN - 0.1), (fin, 0.46, CHEMIN - 0.1), (fin, 0.46, CHEMIN + 0.98), (fin, 0.0, CHEMIN + 0.98)], "pierre_enduite", [(0.0, 0.0), (0.46, 0.0), (0.46, 1.08), (0.0, 1.08)])
    for k, (z0, z1, u) in enumerate(((0.0, 0.24, 0.98), (0.24, 0.44, 0.84), (0.44, 0.70, 0.93), (0.70, 0.97, 0.82))):
        coupe = tirage.uniform(0.18, 0.28)
        if n == 0:
            bloc(fin - 0.16, u, -0.016, coupe, CHEMIN + z0 + 0.003, CHEMIN + z1 - 0.003, 500 + 2 * k, faces="adhb", du_mur=k % 2 == 0)
            bloc(fin - 0.16, u - tirage.uniform(-0.07, 0.07), coupe + 0.01, 0.476, CHEMIN + z0 + 0.003, CHEMIN + z1 - 0.003, 501 + 2 * k, faces="fdhb", m=1)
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


# ---------- L'inscription au catalogue ----------

def inscrire(inscrire_une):
    for k in range(2):
        inscrire_une(f"echelle_d_assaut_{k}", "siege", 0, echelle, rapiecee=bool(k))
    inscrire_une("belier_toit", "siege", 0, belier_toit)
    inscrire_une("belier_poutre", "siege", 0, belier_poutre)
    for nom, cote in (("g", 1), ("d", -1)):
        inscrire_une(f"courtine_brisee_{nom}", "siege", 2, courtine_brisee, cote=cote)
    for k in range(2):
        inscrire_une(f"eboulis_{k}", "siege", 0, eboulis, sorte=k)
    for k in range(3):
        inscrire_une(f"gravats_{k}", "siege", 0, gravats, sorte=k)
