"""Prépare les cavaliers de 1400 pour les batailles d'Unity : un cheval de guerre, son harnais et l'homme qui le monte, en un seul corps.

    blender -b --factory-startup -P 3d/local3d/gens/cavalier.py                                 les deux
    blender -b --factory-startup -P 3d/local3d/gens/cavalier.py -- --corps cavalier_leger       un seul
    blender -b --factory-startup -P 3d/local3d/gens/cavalier.py -- --corps cavalier --gestes    ses gestes seuls, dans le fichier déjà écrit
    ... --vers <dossier>                                                                         ailleurs que dans le jeu
    ... --image 512                                                                              des images plus petites, pour un essai

`soldats.json` donne la fiche de chacun ; `gestes_de_cheval.py` l'anime. Un cavalier devient `Bataille/Corps/<id>.corps` et quatre images dans
`Bataille/Corps~/`, au format des soldats à pied (`soldats.py`), avec quatre niveaux de détail.

Ses os, dans l'ordre : ceux de l'homme (`gestes.OS`), `Arme` (la lance), `Arme2` (l'épée), `Ecu`, ceux du cheval (`OS_DU_CHEVAL`), les
rênes, les étriers, le fourreau et, sous une housse, ceux de l'étoffe (`Pan`). Au repos l'homme est debout au milieu de son cheval : ses
poses l'asseyent.

Ce qui est souple est la surface d'une distance, comme dans `mannequin.py` : le cheval (`Cheval.nu`), sa housse (`Housse`), l'homme en plates
(`Gendarme`) ou en mailles (`Sergent`). Ce qui est dur est fait d'`armes.Piece`. On ne façonne que la moitié gauche ; la droite est son
reflet et lit la même place de l'atlas. `harnois.py` reprend à un homme à pied les plates et le `Gendarme` d'ici.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import bpy
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
import numpy as np

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
sys.dont_write_bytecode = True
import armes  # noqa: E402
import corps  # noqa: E402
import gestes_de_cheval as allures  # noqa: E402
import gestes_de_guerre  # noqa: E402
import soldats  # noqa: E402
import tenues  # noqa: E402
from armes import Piece, TAU, fut, lame, rond  # noqa: E402
from corps import VERS_UNITY  # noqa: E402
from gestes import rx, ry, rz, unite  # noqa: E402
from gestes_de_guerre import couche  # noqa: E402
from mannequin import boudin, boule, bruit, fondre, marche, ouvrir, v  # noqa: E402
from tenues import ACIER, AVANT_BRAS, BRAS, CHEVILLE, COUDE, DOIGTS, DOS, EPAULE, GENOU, HANCHE, POIGNET, POUCE, BOIS, CHAUSSES, CHEVEUX, CUIR, LAITON, LIVREE, MAILLES, PEAU, SECONDE, TOILE  # noqa: E402

V = lambda *c: np.array(c, float)
X, Y, Z = np.eye(3)

PRES = 0.13  # au-delà, une forme ne se fond plus dans une autre : on n'en garde qu'une distance grossière


# ---------- Les courbes ----------

def fil(u, s, y):
    """Une courbe douce qui passe par les points (s, y), lue en u, sans jamais dépasser deux points voisins."""
    s, y = np.asarray(s, float), np.asarray(y, float)
    y = y.reshape(len(s), -1)
    h, d = np.diff(s)[:, None], np.diff(y, axis=0) / np.diff(s)[:, None]
    m = np.zeros_like(y)
    if len(s) > 2:
        w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
        memes = d[:-1] * d[1:] > 0
        m[1:-1] = np.where(memes, (w1 + w2) / np.where(memes, w1 / np.where(memes, d[:-1], 1) + w2 / np.where(memes, d[1:], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]
    k = np.clip(np.searchsorted(s, u, "right") - 1, 0, len(s) - 2)
    t = ((u - s[k]) / (s[k + 1] - s[k]))[:, None]
    return (2 * t ** 3 - 3 * t ** 2 + 1) * y[k] + (t ** 3 - 2 * t ** 2 + t) * h[k] * m[k] + (3 * t ** 2 - 2 * t ** 3) * y[k + 1] + (t ** 3 - t ** 2) * h[k] * m[k + 1]


def tendu(u, s, y):
    """La courbe qui plie le moins en passant par les points (s, y), lue en u."""
    s, y = np.asarray(s, float), np.asarray(y, float)
    n = len(s)
    if n < 3:
        return y[0] + (u - s[0])[:, None] / (s[1] - s[0]) * (y[1] - y[0])
    h = np.diff(s)
    A, b = np.eye(n), np.zeros((n, y.shape[1]))
    for k in range(1, n - 1):
        A[k, k - 1:k + 2] = h[k - 1], 2 * (h[k - 1] + h[k]), h[k]
        b[k] = 6 * ((y[k + 1] - y[k]) / h[k] - (y[k] - y[k - 1]) / h[k - 1])
    c = np.linalg.solve(A, b)
    k = np.clip(np.searchsorted(s, u, "right") - 1, 0, n - 2)
    a, e, l = (s[k + 1] - u)[:, None], (u - s[k])[:, None], h[k][:, None]
    return (c[k] * a ** 3 + c[k + 1] * e ** 3) / (6 * l) + (y[k] / l - c[k] * l / 6) * a + (y[k + 1] / l - c[k + 1] * l / 6) * e


# ---------- Les formes ----------

class Forme:
    """Ce qui a une distance et une boîte : loin de la boîte, on ne calcule que la distance qui en sépare."""

    def __call__(self, p):
        ecart = np.maximum(np.maximum(self.bas - p, p - self.haut), 0)
        d = np.sqrt((ecart * ecart).sum(1)) + PRES * 0.5
        ici = np.flatnonzero(d < PRES * 1.5)
        if len(ici):
            d[ici] = self.distance(p[ici])
        return d


class Boule(Forme):
    """Un ellipsoïde : son centre, ses trois rayons, et où pointent le premier et le deuxième."""

    def __init__(self, centre, rayons, long_=(1, 0, 0), puis=(0, 1, 0)):
        self.c, self.r = v(*centre), v(*(rayons if np.ndim(rayons) else (rayons,) * 3))
        a = unite(long_)
        c = unite(np.cross(a, puis))
        self.axes = np.stack([a, np.cross(c, a), c]).astype(np.float32)
        demi = np.sqrt(((self.axes * self.r[:, None]) ** 2).sum(0))
        self.bas, self.haut = self.c - demi, self.c + demi

    def distance(self, p):
        q = (p - self.c) @ self.axes.T
        a, b = np.sqrt(((q / self.r) ** 2).sum(1)), np.sqrt(((q / (self.r * self.r)) ** 2).sum(1))
        return a * (a - 1) / np.maximum(b, 1e-6)


class Fut(Forme):
    """Une forme allongée : un axe qui court de point en point, et autour de lui une section ovale qui change. Chaque point donne sa
    place, puis ses rayons : en largeur, du côté de `vers`, du côté opposé. `carre` : 2, un ovale ; plus, une section plus carrée ;
    moins, plus pointue (un nombre par point, ou deux, du côté de `vers` et de l'autre). `poire` : de combien la section s'élargit du
    côté de `vers`."""

    def __init__(self, points, vers, n=18, carre=2.0, poire=0.0, bouts=1.0):
        q = np.array(points, float)
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q[:, :3], axis=0), axis=1))])
        u = np.linspace(0, s[-1], n)
        A = tendu(u, s, q[:, :3])
        carre = np.broadcast_to(np.asarray(carre, float).reshape(-1, 1) if np.ndim(carre) == 1 else np.asarray(carre, float), (len(q), 2 if np.ndim(carre) == 2 else 1))
        carre = carre if carre.shape[1] == 2 else np.repeat(carre, 2, 1)
        R = fil(u, s, np.column_stack([q[:, 3:6], carre, np.broadcast_to(np.asarray(poire, float), len(q))]))
        d = np.diff(A, axis=0)
        L = np.linalg.norm(d, axis=1)
        d /= L[:, None]
        noeuds = np.vstack([d[:1], d[:-1] + d[1:], d[-1:]])
        noeuds /= np.linalg.norm(noeuds, axis=1, keepdims=True)
        N = np.asarray(vers, float) - noeuds * (noeuds @ np.asarray(vers, float))[:, None]
        N /= np.linalg.norm(N, axis=1, keepdims=True)
        self.A, self.d, self.L, self.N, self.R, self.bouts = (np.asarray(x, np.float32) for x in (A, d, L, N, R, bouts))
        gros = R[:, :3].max(1)[:, None]
        self.bas, self.haut = (A - gros).min(0).astype(np.float32), (A + gros).max(0).astype(np.float32)
        self.ovale = bool(np.all(carre == 2.0))

    def _place(self, p):
        """Le plus proche point de l'axe : son segment, et où il est dessus."""
        x, y, z = p.T
        mieux, ou, part = np.full(len(p), np.inf, np.float32), np.zeros(len(p), np.int32), np.zeros(len(p), np.float32)
        for k in range(len(self.d)):
            (ax, ay, az), (dx, dy, dz), l = self.A[k], self.d[k], self.L[k]
            qx, qy, qz = x - ax, y - ay, z - az
            t = np.clip(qx * dx + qy * dy + qz * dz, 0, l)
            qx, qy, qz = qx - t * dx, qy - t * dy, qz - t * dz
            carre = qx * qx + qy * qy + qz * qz
            la = carre < mieux
            np.copyto(mieux, carre, where=la)
            np.copyto(part, t / l, where=la)
            ou[la] = k
        return ou, part

    def section(self, p):
        """Où est un point dans sa section : en largeur, vers `vers`, au-delà des bouts ; et les rayons là."""
        k, t = self._place(p)
        t = t[:, None]
        d, n = self.d[k], self.N[k] * (1 - t) + self.N[k + 1] * t
        n = n - d * (n * d).sum(1)[:, None]
        n /= np.sqrt((n * n).sum(1))[:, None]
        q = p - self.A[k] - d * (t * self.L[k][:, None])
        l = np.cross(d, n)
        return (q * l).sum(1), (q * n).sum(1), (q * d).sum(1), self.R[k] * (1 - t) + self.R[k + 1] * t

    def distance(self, p):
        ql, qn, qa, r = self.section(p)
        devant = qn > 0
        rn = np.where(devant, r[:, 1], r[:, 2])
        rl = r[:, 0] * (1 + r[:, 5] * np.clip(qn / rn, -1, 1))
        ra = np.minimum(rl, rn) * self.bouts
        a, b, c = np.abs(ql) / rl, np.abs(qn) / rn, np.abs(qa) / ra
        if self.ovale:
            f = np.sqrt(a * a + b * b + c * c)
            pente = np.sqrt((a / rl) ** 2 + (b / rn) ** 2 + (c / ra) ** 2) / np.maximum(f, 1e-6)
        else:
            n = np.where(devant, r[:, 3], r[:, 4])
            a, b, c = np.maximum(a, 1e-5), np.maximum(b, 1e-5), np.maximum(c, 1e-5)
            f = (a ** n + b ** n + c ** n) ** (1 / n)
            pente = f ** (1 - n) * np.sqrt((a ** (n - 1) / rl) ** 2 + (b ** (n - 1) / rn) ** 2 + (c ** (n - 1) / ra) ** 2)
        return (f - 1) / np.maximum(pente, 1e-3)


# ---------- Le cheval ----------

# Le profil du dessus de l'encolure, de la nuque au garrot : la distance vers l'avant, puis la hauteur.
CRETE = np.array([(0.32, 1.536), (0.40, 1.558), (0.48, 1.588), (0.56, 1.664), (0.64, 1.754), (0.72, 1.834), (0.80, 1.896), (0.88, 1.928), (0.96, 1.948), (1.04, 1.920)]).T


NUQUE = allures.REPOS["Tete"]
TETE_VERS = np.array([0.0, -math.sin(math.radians(36)), -math.cos(math.radians(36))])  # de la nuque au nez
TETE_BAS = np.array([0.0, TETE_VERS[2] * -1.0, TETE_VERS[1]])  # du front à la ganache


def dans_la_tete(x, s, b):
    """Un point de la tête : `x` de côté, `s` de la nuque vers le nez, `b` du front vers la ganache."""
    return NUQUE + np.array([x, 0, 0]) + TETE_VERS * s + TETE_BAS * b


class Cheval:
    """Un cheval de guerre adulte, 1,55 m au garrot, d'aplomb. Ses deux côtés se répondent : on ne le façonne qu'à gauche."""

    def __init__(self):
        bas, avant = (0, 0, -1), (0, -1, 0)
        t = dans_la_tete
        # Le tronc : de la poitrine à la fesse ; largeur, ventre, dos.
        self.tronc = Fut([
            (0, -0.62, 1.110, 0.155, 0.225, 0.290), (0, -0.54, 1.105, 0.200, 0.275, 0.378), (0, -0.42, 1.095, 0.232, 0.310, 0.442), (0, -0.30, 1.085, 0.256, 0.325, 0.434),
            (0, -0.15, 1.080, 0.278, 0.322, 0.398), (0, 0.00, 1.080, 0.291, 0.310, 0.380), (0, 0.14, 1.085, 0.287, 0.288, 0.389), (0, 0.26, 1.110, 0.258, 0.250, 0.392),
            (0, 0.38, 1.140, 0.226, 0.202, 0.378), (0, 0.50, 1.165, 0.200, 0.180, 0.346), (0, 0.61, 1.190, 0.166, 0.165, 0.274), (0, 0.69, 1.215, 0.105, 0.130, 0.188)],
            bas, 44, [(2.0, 1.7), (2.0, 1.55), (2.1, 1.45), (2.2, 1.6), (2.2, 1.9), (2.2, 2.0), (2.1, 1.95), (2.0, 1.85), (2.0, 1.8), (2.0, 1.8), (2.0, 1.9), (2.0, 2.0)])
        # L'encolure, rouée : de la base à la nuque ; largeur, gorge, crête.
        self.encolure = Fut([
            (0, -0.440, 1.250, 0.172, 0.265, 0.250), (0, -0.580, 1.385, 0.156, 0.262, 0.220), (0, -0.700, 1.530, 0.128, 0.232, 0.196), (0, -0.800, 1.670, 0.101, 0.190, 0.176),
            (0, -0.895, 1.785, 0.082, 0.146, 0.147), (0, -0.995, 1.855, 0.074, 0.110, 0.102)], (0, -0.80, -0.60), 40, 2.0, [0.18, 0.24, 0.26, 0.18, 0.02, 0.0])
        # La tête : du front au nez ; largeur, ganache, front.
        self.crane = Fut([(*t(0, s, 0), l, g, f) for s, l, g, f in (
            (-0.015, 0.064, 0.088, 0.058), (0.050, 0.083, 0.115, 0.073), (0.120, 0.095, 0.125, 0.079), (0.190, 0.095, 0.120, 0.077), (0.260, 0.080, 0.108, 0.071),
            (0.330, 0.066, 0.093, 0.065), (0.405, 0.057, 0.080, 0.060), (0.470, 0.055, 0.072, 0.056), (0.530, 0.055, 0.064, 0.050), (0.575, 0.043, 0.048, 0.038))], TETE_BAS, 34, 2.35, bouts=0.8)
        self.ganache = Boule(t(0.044, 0.135, 0.092), (0.122, 0.101, 0.046), TETE_VERS * 0.95 - TETE_BAS * 0.25, TETE_BAS)
        self.machoire = Fut([(*t(0.030, 0.10, 0.128), 0.027, 0.042, 0.05), (*t(0.030, 0.22, 0.114), 0.025, 0.038, 0.05), (*t(0.022, 0.35, 0.082), 0.024, 0.028, 0.04), (*t(0.013, 0.48, 0.058), 0.024, 0.024, 0.03)], TETE_BAS, 16)
        self.menton = Boule(t(0, 0.482, 0.066), (0.040, 0.036, 0.030), TETE_VERS, (1, 0, 0))
        self.levre = Boule(t(0, 0.560, 0.012), (0.042, 0.047, 0.040), TETE_VERS, (1, 0, 0))
        self.pommette = Fut([(*t(0.080, 0.200, 0.030), 0.012, 0.013, 0.013), (*t(0.070, 0.275, 0.032), 0.012, 0.012, 0.012), (*t(0.055, 0.355, 0.030), 0.009, 0.010, 0.010)], TETE_BAS, 10)
        # L'œil : une arcade qui avance, une fente en amande, le globe dessous.
        amande = unite(TETE_VERS + TETE_BAS * 0.30)
        self.orbite = Boule(t(0.073, 0.186, -0.014), (0.056, 0.043, 0.0305), amande, TETE_BAS)
        self.arcade = Fut([(*t(0.086, 0.152, -0.018), 0.009, 0.009, 0.009), (*t(0.0935, 0.172, -0.030), 0.0125, 0.0115, 0.0115), (*t(0.0915, 0.200, -0.029), 0.0115, 0.011, 0.011), (*t(0.082, 0.226, -0.014), 0.008, 0.008, 0.008)], (1, 0, 0), 10)
        self.creux_de_l_oeil = Boule(t(0.1075, 0.190, -0.007), (0.0275, 0.0175, 0.0200), amande, TETE_BAS)
        self.oeil = Boule(t(0.0760, 0.189, -0.007), 0.0262)
        self.saliere = Boule(t(0.074, 0.112, -0.044), (0.034, 0.020, 0.014), TETE_VERS, TETE_BAS)
        self.naseau = Boule(t(0.040, 0.526, -0.012), (0.037, 0.031, 0.027), TETE_VERS, TETE_BAS)
        self.trou = Boule(t(0.064, 0.536, -0.010), (0.027, 0.0125, 0.022), TETE_VERS * 0.9 + TETE_BAS * 0.55, TETE_BAS)
        pied, bout = t(0.050, -0.010, -0.050), t(0.066, -0.150, -0.104)
        axe, creux = bout - pied, np.array([0.45, -0.85, 0.1])
        self.oreille = Fut([(*(pied - axe * 0.10), 0.026, 0.021, 0.021), (*(pied + axe * 0.25), 0.0345, 0.024, 0.024), (*(pied + axe * 0.55), 0.0320, 0.0205, 0.0205), (*(pied + axe * 0.82), 0.0200, 0.0135, 0.0135), (*bout, 0.0060, 0.0060, 0.0060)], creux, 16)
        self.cornet = Fut([(*(pied + axe * 0.20 + unite(creux) * 0.021), 0.013, 0.015, 0.015), (*(pied + axe * 0.45 + unite(creux) * 0.021), 0.0205, 0.017, 0.017), (*(pied + axe * 0.72 + unite(creux) * 0.0165), 0.0130, 0.012, 0.012), (*(pied + axe * 0.90 + unite(creux) * 0.0120), 0.004, 0.005, 0.005)], creux, 14)

        # Les crins : le fouet de la queue, la mèche du front.
        self.fouet = Fut([(0, 0.590, 1.372, 0.034, 0.032, 0.032), (0, 0.685, 1.396, 0.045, 0.036, 0.036), (0, 0.768, 1.340, 0.056, 0.041, 0.038), (0, 0.818, 1.210, 0.070, 0.047, 0.043), (0, 0.842, 1.050, 0.084, 0.055, 0.047), (0, 0.850, 0.880, 0.092, 0.060, 0.049),
                          (0, 0.845, 0.710, 0.086, 0.057, 0.046), (0, 0.828, 0.550, 0.064, 0.045, 0.037), (0, 0.808, 0.400, 0.022, 0.018, 0.016)], (0, 1, 0), 36)
        self.meche_du_front = Fut([(*t(0.004, -0.050, -0.066), 0.030, 0.014, 0.016), (*t(0.006, 0.020, -0.088), 0.034, 0.014, 0.014), (*t(0.012, 0.090, -0.092), 0.026, 0.012, 0.012), (*t(0.018, 0.165, -0.088), 0.006, 0.006, 0.006)], TETE_BAS, 14)

        # Les muscles de l'avant : la pointe de l'épaule, l'épaule en deux ventres, le triceps, le poitrail.
        ep = (0.09, -0.24, -0.40)
        self.epaule = [Boule((0.142, -0.590, 1.245), (0.235, 0.090, 0.068), ep, avant), Boule((0.160, -0.475, 1.225), (0.225, 0.100, 0.068), ep, avant)]
        self.triceps = [Boule((0.184, -0.440, 1.065), (0.190, 0.118, 0.072), (0.02, 0.30, -0.42), avant), Boule((0.182, -0.530, 1.010), (0.150, 0.085, 0.064), (0.0, 0.42, -0.30), avant)]
        self.pointe = Boule((0.156, -0.650, 1.085), (0.105, 0.078, 0.072), (0.1, 0.1, -1), avant)
        self.poitrail = [Boule((0.080, -0.688, 1.060), (0.135, 0.082, 0.080), (0.05, 0.20, -1), (1, 0, 0)), Boule((0.072, -0.520, 0.890), (0.190, 0.084, 0.080), (0, 1, -0.45), (1, 0, 0)), Boule((0.130, -0.590, 0.960), (0.110, 0.070, 0.062), (0, 0.35, -1), (1, 0, 0))]
        self.bras_de_l_encolure = Fut([(0.056, -0.905, 1.690, 0.016, 0.026, 0.026), (0.083, -0.850, 1.555, 0.033, 0.054, 0.054), (0.126, -0.765, 1.370, 0.045, 0.072, 0.072), (0.150, -0.680, 1.165, 0.048, 0.070, 0.070)], avant, 12)
        # L'arrière : la hanche, la fesse, la cuisse, le grasset.
        self.hanche = Boule((0.168, 0.262, 1.312), (0.060, 0.100, 0.075))
        self.croupe = [Boule((0.098, 0.385, 1.345), (0.300, 0.128, 0.130), (0, 1, -0.16), (1, 0, 0)), Boule((0.112, 0.555, 1.260), (0.190, 0.122, 0.150), (0, 1, -0.60), (1, 0, 0))]
        self.fascia = Fut([(0.178, 0.300, 1.270, 0.050, 0.075, 0.090), (0.190, 0.325, 1.150, 0.058, 0.080, 0.110), (0.188, 0.350, 0.985, 0.054, 0.062, 0.085)], avant, 14)
        self.cuisse = [Boule((0.180, 0.425, 1.080), (0.240, 0.155, 0.098), (0.05, -0.28, -1), avant), Boule((0.170, 0.560, 1.090), (0.270, 0.125, 0.104), (0.06, -0.20, -1), avant)]
        self.fesse = Fut([(0.060, 0.640, 1.345, 0.055, 0.070, 0.045), (0.100, 0.712, 1.225, 0.080, 0.085, 0.060), (0.126, 0.695, 1.080, 0.082, 0.085, 0.055), (0.144, 0.645, 0.940, 0.062, 0.080, 0.050), (0.152, 0.625, 0.820, 0.040, 0.060, 0.034), (0.155, 0.625, 0.740, 0.022, 0.040, 0.024)], avant, 20)
        self.entrecuisse = Boule((0.078, 0.555, 1.030), (0.200, 0.125, 0.074), (0, -0.15, -1), avant)
        self.grasset = Boule((0.182, 0.350, 0.940), (0.062, 0.055, 0.078), avant, (1, 0, 0))
        # La jambe de devant.
        self.avant_bras = Fut([(0.168, -0.420, 1.020, 0.078, 0.102, 0.095), (0.168, -0.411, 0.915, 0.079, 0.099, 0.086), (0.163, -0.418, 0.800, 0.064, 0.090, 0.068), (0.157, -0.427, 0.660, 0.047, 0.061, 0.047), (0.153, -0.434, 0.560, 0.0405, 0.044, 0.038)], avant, 14)
        self.coude = Boule((0.176, -0.325, 0.965), (0.038, 0.046, 0.058))
        self.genou = Fut([(0.153, -0.436, 0.565, 0.042, 0.044, 0.039), (0.152, -0.438, 0.520, 0.0500, 0.048, 0.047), (0.151, -0.439, 0.475, 0.0490, 0.045, 0.045), (0.150, -0.440, 0.425, 0.034, 0.034, 0.036)], avant, 10, 2.4)
        self.canon_av = [Fut([(0.150, -0.444, 0.450, 0.0265, 0.028, 0.026), (0.149, -0.449, 0.330, 0.0245, 0.026, 0.024), (0.148, -0.451, 0.215, 0.0275, 0.028, 0.026)], avant, 8),
                         Fut([(0.150, -0.402, 0.450, 0.0165, 0.016, 0.017), (0.149, -0.408, 0.330, 0.0155, 0.015, 0.0165), (0.148, -0.410, 0.215, 0.0180, 0.017, 0.0185)], avant, 8)]
        self.boulet_av = [Boule((0.148, -0.446, 0.186), (0.0390, 0.043, 0.044)), Boule((0.148, -0.410, 0.172), (0.027, 0.026, 0.032))]
        self.paturon_av = Fut([(0.148, -0.448, 0.172, 0.034, 0.034, 0.033), (0.148, -0.480, 0.128, 0.0325, 0.032, 0.032), (0.148, -0.505, 0.092, 0.040, 0.037, 0.036)], avant, 8)
        self.sabot_av = self._corne(0.148, -0.505)
        # La jambe de derrière.
        self.jambe = Fut([(0.176, 0.410, 0.985, 0.072, 0.085, 0.115), (0.175, 0.450, 0.880, 0.069, 0.078, 0.112), (0.167, 0.530, 0.775, 0.057, 0.062, 0.084), (0.159, 0.612, 0.680, 0.044, 0.047, 0.052), (0.154, 0.658, 0.615, 0.041, 0.045, 0.041)], avant, 14)
        self.corde = [Fut([(0.158, 0.620, 0.825, 0.030, 0.045, 0.030), (0.153, 0.688, 0.740, 0.0180, 0.022, 0.0175), (0.151, 0.740, 0.668, 0.0190, 0.019, 0.0185)], avant, 10), Boule((0.154, 0.660, 0.735), (0.125, 0.050, 0.017), (0, 0.55, -1), avant)]
        self.jarret = [Fut([(0.154, 0.655, 0.640, 0.043, 0.048, 0.045), (0.153, 0.672, 0.590, 0.047, 0.051, 0.050), (0.151, 0.680, 0.535, 0.040, 0.041, 0.044), (0.150, 0.683, 0.480, 0.031, 0.033, 0.034)], avant, 10, 2.4),
                       Fut([(0.151, 0.742, 0.664, 0.022, 0.021, 0.021), (0.151, 0.730, 0.610, 0.0230, 0.034, 0.020), (0.150, 0.722, 0.540, 0.019, 0.030, 0.017)], avant, 8)]
        self.canon_ar = [Fut([(0.150, 0.680, 0.510, 0.0275, 0.030, 0.028), (0.150, 0.684, 0.360, 0.0250, 0.027, 0.026), (0.150, 0.685, 0.235, 0.0280, 0.029, 0.028)], avant, 8),
                         Fut([(0.150, 0.720, 0.520, 0.0170, 0.018, 0.0170), (0.150, 0.725, 0.360, 0.0160, 0.016, 0.0165), (0.150, 0.724, 0.235, 0.0185, 0.018, 0.0185)], avant, 8)]
        self.boulet_ar = [Boule((0.150, 0.690, 0.205), (0.0390, 0.044, 0.045)), Boule((0.150, 0.726, 0.190), (0.027, 0.026, 0.033))]
        self.paturon_ar = Fut([(0.150, 0.688, 0.190, 0.034, 0.034, 0.033), (0.150, 0.654, 0.140, 0.0325, 0.032, 0.032), (0.150, 0.627, 0.095, 0.039, 0.037, 0.036)], avant, 8)
        self.sabot_ar = self._corne(0.150, 0.627)

    # ---------- Les crins ----------

    def _crete(self, y):
        """La hauteur de la crête de l'encolure au-dessus de chaque point, du garrot à la nuque."""
        return np.interp(-y, *CRETE).astype(np.float32)

    def criniere(self, p, fin=True):
        """La crinière : une nappe qui sort de la crête et tombe à droite, d'aplomb, en mèches inégales. `fin` : avec ses crins."""
        p = np.asarray(p, np.float32)
        x, y, z = p.T
        s = np.column_stack([np.abs(x), y, z])
        chute = self._crete(y) + 0.012 - z
        ecart = fondre(self.encolure(s), self.tronc(s), 0.12)
        meche = y / 0.062 + 0.35 * bruit(np.column_stack([y, y * 0, z * 0.25]), 9, 1)
        rang = np.floor(meche)
        dans = np.abs(meche - rang - 0.5) * 2  # 0 au milieu d'une mèche, 1 entre deux
        hasard = np.sin(rang * 12.9898 + 4.1) * 43758.5453
        hasard = (hasard - np.floor(hasard)).astype(np.float32)
        longue = (0.205 + 0.075 * hasard) * marche(-0.40, -0.56, y) * (0.72 + 0.28 * marche(-1.0, -0.86, y)) - 0.060 * dans ** 1.5
        bas = np.clip(chute / np.maximum(longue, 0.03), 0, 1)
        epais = 0.0150 * (1 - 0.62 * bas) * (1 - 0.45 * dans ** 2) + 0.004 * (1 - bas)
        if fin:
            epais = epais + 0.0016 * np.sin(y * 620 + 10 * bruit(np.column_stack([y, y * 0, z * 0.2]), 14, 2)) + 0.0010 * bruit(p, (0, 260, 14), 1)
        nappe = np.abs(ecart - 0.008 - 0.010 * bas) - epais
        droite = x - 0.016 + 0.030 * marche(0.0, 0.05, chute)
        rebelle = (hasard > 0.62) & (chute < 0.35)
        longue = np.where((x > 0) & rebelle, longue * (0.35 + 0.5 * hasard), longue)
        droite = np.where(rebelle, -0.05, droite)
        d = np.maximum(np.maximum(nappe, (chute - longue) * 0.75), droite)
        return np.maximum(d, np.maximum(-1.010 - y, y + 0.420))

    def toupet(self, p, fin=True):
        """Le toupet : quelques mèches qui tombent de la nuque sur le front."""
        p = np.asarray(p, np.float32)
        d = self.meche_du_front(p)
        if fin:
            d = d + 0.0016 * np.sin(p[:, 0] * 700 + 8 * bruit(p, 12, 2))
        return d

    def queue(self, p, fin=True):
        """La queue : le tronçon couvert de crins, qui s'élargissent puis s'effilent en mèches."""
        p = np.asarray(p, np.float32)
        ql, qn, _, r = self.fouet.section(p)
        tourne = np.arctan2(ql / r[:, 0], qn / r[:, 1])
        bas = marche(1.30, 0.75, p[:, 2])
        tordu = tourne * 11 / (2 * np.pi) + 0.55 * bruit(p * v(1, 1, 0.30), 5, 1) * bas
        rang, dans = np.floor(tordu), 1 - np.abs((tordu - np.floor(tordu)) * 2 - 1)  # 1 au milieu d'une mèche
        hasard = np.sin(np.mod(rang, 11) * 78.233 + 1.7) * 43758.5453
        hasard = (hasard - np.floor(hasard)).astype(np.float32)
        d = self.fouet(p) + bas * 0.0150 * ((1 - dans) ** 1.6 - 0.25) + 0.010 * bas * bruit(p * v(1, 1, 0.4), 3.2, 2)
        d = d + (0.012 + 0.046 * hasard + 0.018 * (1 - dans)) * marche(0.80, 0.42, p[:, 2])
        if fin:
            d = d + 0.0016 * np.sin(tourne * 40 + 9 * bruit(p * v(1, 1, 0.2), 9, 3))
        return d

    @staticmethod
    def _bouche(p):
        """La fente des lèvres, gravée dans la peau : du bout du nez à la commissure."""
        q = p - NUQUE.astype(np.float32)
        s, b = q @ TETE_VERS.astype(np.float32), q @ TETE_BAS.astype(np.float32)
        ligne = 0.040 + 0.05 * (s - 0.52) + 0.10 * np.maximum(0.47 - s, 0)
        return 0.0062 * np.exp(-((b - ligne) / 0.0050) ** 2) * marche(0.438, 0.490, s) * marche(-0.066, -0.040, -np.abs(p[:, 0]))

    @staticmethod
    def _corne(x, y):
        """Un sabot : la muraille descend en avant et s'évase ; le sol le coupe à plat."""
        return Fut([(x, y + 0.004, 0.096, 0.0430, 0.0430, 0.0390), (x, y - 0.008, 0.070, 0.0510, 0.0490, 0.0450), (x, y - 0.030, 0.015, 0.0600, 0.0570, 0.0530), (x, y - 0.045, -0.022, 0.0640, 0.0605, 0.0570)], (0, -1, 0), 8, 2.2, bouts=0.25)

    def nu(self, p):
        """La distance à la peau, et à la corne des sabots."""
        p = np.asarray(p, np.float32)
        s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]])
        x, y, z = s.T
        d = self.tronc(s)
        d = fondre(d, self.encolure(s), 0.12)
        for f in self.croupe:
            d = fondre(d, f(s), 0.09)
        for f in self.poitrail:
            d = fondre(d, f(s), 0.055)
        for f in self.epaule:
            d = fondre(d, f(s), 0.055)
        d = fondre(d, self.bras_de_l_encolure(s), 0.045)
        d = fondre(d, self.pointe(s), 0.045)
        for f in self.triceps:
            d = fondre(d, f(s), 0.040)
        d = fondre(d, self.hanche(s), 0.075)
        for f in self.cuisse:
            d = fondre(d, f(s), 0.050)
        d = fondre(d, self.fascia(s), 0.080)
        d = fondre(d, self.fesse(s), 0.050)
        d = fondre(d, self.entrecuisse(s), 0.05)
        d = fondre(d, self.grasset(s), 0.045)
        # Les jambes de devant.
        a = fondre(self.avant_bras(s), self.coude(s), 0.035)
        a = fondre(a, self.genou(s), 0.022)
        a = fondre(a, fondre(self.canon_av[0](s), self.canon_av[1](s), 0.026), 0.015)
        a = fondre(a, fondre(self.boulet_av[0](s), self.boulet_av[1](s), 0.018), 0.016)
        a = fondre(a, self.paturon_av(s), 0.014)
        # Celles de derrière.
        b = fondre(fondre(self.jambe(s), self.corde[0](s), 0.022), self.corde[1](s), 0.020)
        b = fondre(b, fondre(self.jarret[0](s), self.jarret[1](s), 0.018), 0.020)
        b = fondre(b, fondre(self.canon_ar[0](s), self.canon_ar[1](s), 0.026), 0.015)
        b = fondre(b, fondre(self.boulet_ar[0](s), self.boulet_ar[1](s), 0.018), 0.016)
        b = fondre(b, self.paturon_ar(s), 0.014)
        d = fondre(d, a, 0.045)
        d = fondre(d, b, 0.045)
        # La tête.
        h = fondre(self.crane(s), self.ganache(s), 0.026)
        h = fondre(h, self.machoire(s), 0.030)
        h = fondre(h, self.menton(s), 0.020)
        h = fondre(h, self.levre(s), 0.024)
        h = fondre(h, self.pommette(s), 0.036)
        h = fondre(h, self.orbite(s), 0.034)
        h = ouvrir(h, self.saliere(s), 0.030)
        h = fondre(h, self.arcade(s), 0.016)
        h = ouvrir(h, self.creux_de_l_oeil(s), 0.006)
        h = np.minimum(h, self.oeil(s))
        h = fondre(h, self.naseau(s), 0.020)
        h = ouvrir(h, self.trou(s), 0.010)
        h = h + self._bouche(s)
        h = fondre(h, ouvrir(self.oreille(s), self.cornet(s), 0.004), 0.014)
        d = fondre(d, h, 0.032)
        corne = np.maximum(np.minimum(self.sabot_av(s), self.sabot_ar(s)), -z)
        return d, corne


RANG = {nom: k for k, nom in enumerate(allures.OS_DU_CHEVAL)}


def part_le_long(p, noms, demi, cote=""):
    """La part de chaque os d'une chaîne en chaque point, d'après sa place le long d'elle : on passe de l'un au suivant de part et d'autre de
    leur jointure, sur `demi` mètres (un nombre, ou une fonction des points)."""
    t = [allures.REPOS[n + cote] for n in noms]
    r = [np.ones(len(p), np.float32)]
    for k in range(1, len(noms)):
        avant = unite(t[k] - t[k - 1])
        apres = unite(t[k + 1] - t[k]) if k + 1 < len(noms) else avant
        large = demi[k - 1](p) if callable(demi[k - 1]) else demi[k - 1]
        passe = marche(-1.0, 1.0, (p - t[k].astype(np.float32)) @ unite(avant + apres).astype(np.float32) / large)
        r.append(r[-1] * passe)
        r[-2] = r[-2] * (1 - passe)
    return r


def dans_l_epaule(s):
    """À quelle part de son rayon un point est du cœur de l'épaule : 0 au milieu, 1 au bord de la masse qu'elle emmène."""
    m = _EPAULE
    c = (s - m.c) @ m.axes.T / m.r
    return np.sqrt((c * c).sum(1))


_EPAULE = Boule((0.200, -0.510, 1.060), (0.460, 0.270, 0.230), (0.05, -0.22, -0.42), (0, -1, 0))


def poids_du_cheval(ch: Cheval, p):
    """La part de chaque os du cheval en des points de sa peau, avant qu'on l'adoucisse."""
    p = np.asarray(p, np.float32)
    s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]])
    x, y, z = s.T
    w = np.zeros((len(p), len(RANG)), np.float32)
    gauche = p[:, 0] >= 0

    def verser(nom, part):
        w[:, RANG[nom + "G"]] += np.where(gauche, part, 0)
        w[:, RANG[nom + "D"]] += np.where(gauche, 0, part)
    # L'encolure et la tête : la place du point le long d'elle ; la gorge et la nuque se plient, la ganache suit la tête.
    axe = part_le_long(s, ("Dos", "Cou", "Cou1", "Cou2", "Tete"), (0.17, 0.14, 0.12, 0.055))
    au_cou = marche(-0.26, -0.52, y) * marche(-0.12, 0.22, (z - 1.12) + 0.55 * (-y - 0.72))
    q = s - NUQUE.astype(np.float32)
    a_la_tete = marche(-0.030, 0.045, q @ TETE_VERS.astype(np.float32) + 0.10 * np.clip(q @ TETE_BAS.astype(np.float32), -0.2, 0.3) - 0.01)
    encolure = (axe[0] + axe[1], axe[2], axe[3] + axe[4])
    # Le tronc : le dos devant les reins, la croupe derrière.
    croupe = marche(0.06, 0.44, y)
    w[:, RANG["Croupe"]] = croupe
    w[:, RANG["Dos"]] = (1 - croupe) * (1 - au_cou)
    for k, nom in enumerate(("Cou", "Cou1", "Cou2")):
        w[:, RANG[nom]] = au_cou * encolure[k] * (1 - a_la_tete)
    w[:, RANG["Tete"]] = au_cou * a_la_tete
    # Une jambe : l'épaule ou la cuisse emmène la chair qui l'entoure ; plus bas, tout est à la jambe.
    epaule = marche(1.05, 0.30, dans_l_epaule(s)) * marche(0.010, 0.075, x)
    epaule = np.maximum(epaule, marche(-0.045, 0.045, ch.tronc(s) - ch.avant_bras(s)) * marche(1.04, 0.84, z))
    # La cuisse : tout ce qui est sous la ligne qui va du flanc à la pointe de la fesse, derrière le pli du flanc.
    sous = (y - 0.20) * 0.366 - (z - 1.03) * 0.930
    dedans = np.where(y > 0.50, x + 0.25 * np.clip(1.02 - z, 0, 0.3), x - 0.06 * marche(0.50, 0.34, y))  # sous le ventre, la peau reste au tronc
    cuisse = marche(-0.150, 0.120, sous) * marche(0.12, 0.36, y + 0.12 * np.clip(1.0 - z, 0, 0.2)) * marche(0.0, 0.080, dedans)
    for noms, demi, part, milieu in ((("Epaule", "AvantBras", "CanonAv", "PaturonAv", "SabotAv"), (0.085, 0.045, 0.028, 0.012), epaule, -0.45), (("Cuisse", "Jambe", "CanonAr", "PaturonAr", "SabotAr"), (lambda q: 0.085 + 0.36 * np.clip(q[:, 1] - 0.42, 0, 0.30), 0.045, 0.028, 0.012), cuisse, 0.62)):
        part = np.where(z < 0.72, (np.abs(y - milieu) < 0.40).astype(np.float32), part)
        w *= (1 - part)[:, None]
        for nom, c in zip(noms, part_le_long(s, noms, demi, "G")):
            verser(nom, part * c)
    return w


def adoucir(w, faces, combien, fois=40):
    """Des poids qui coulent d'un sommet à ses voisins : une peau qu'un os tire se tend de loin, au lieu de faire un pli. `combien` : de 0 à
    1, en chaque sommet."""
    f = np.asarray(faces)
    a = np.concatenate([f[:, k] for k in range(f.shape[1])])
    b = np.concatenate([f[:, (k + 1) % f.shape[1]] for k in range(f.shape[1])])
    a, b = np.concatenate([a, b]), np.concatenate([b, a])
    ordre = np.argsort(a, kind="stable")
    a, b = a[ordre], b[ordre]
    n = np.bincount(a, minlength=len(w)).astype(np.float32)[:, None]
    debut = np.concatenate([[0], np.cumsum(np.bincount(a, minlength=len(w)))[:-1]])
    seuls = n[:, 0] == 0
    part = (np.asarray(combien, np.float32) * ~seuls)[:, None] * 0.7
    for _ in range(fois):
        voisins = np.add.reduceat(w[b], np.minimum(debut, len(b) - 1), axis=0) / np.maximum(n, 1)
        w = w * (1 - part) + voisins * part
    return w


def quatre(w):
    """Les quatre os qui comptent le plus en chaque sommet, et leur part."""
    ordre = np.argsort(-w, 1)[:, :4]
    part = np.take_along_axis(w, ordre, 1)
    return ordre, part / np.maximum(part.sum(1, keepdims=True), 1e-9)


# ---------- Tendre une peau sur une distance ----------

def tendre(distance, bas, haut, pas, gros=5):
    """La surface d'une distance entre deux coins : un sommet par case qu'elle traverse, un carré par arête qu'elle coupe."""
    bas, haut = np.asarray(bas, float), np.asarray(haut, float)
    n = np.ceil((haut - bas) / pas).astype(int)
    N = np.ceil(n / gros).astype(int) + 1
    axes = [bas[k] + np.arange(N[k]) * pas * gros for k in range(3)]
    G = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3).astype(np.float32)
    large = distance(G).reshape(N)
    f = np.repeat(np.repeat(np.repeat(np.where(large > 0, 1.0, -1.0).astype(np.float32), gros, 0), gros, 1), gros, 2)
    la = np.repeat(np.repeat(np.repeat(np.abs(large) < pas * gros * 1.9 + 0.01, gros, 0), gros, 1), gros, 2)
    for axe in range(3):  # un bloc couvre les points qui suivent son coin : on regarde aussi ceux de ses voisins
        la |= np.roll(la, gros, axe) | np.roll(la, -gros, axe)
    i = np.argwhere(la)
    for k in range(0, len(i), 300_000):
        j = i[k:k + 300_000]
        f[j[:, 0], j[:, 1], j[:, 2]] = distance((bas + j * pas).astype(np.float32))
    dedans = f < 0
    coins = np.array([[a, b, c] for a in (0, 1) for b in (0, 1) for c in (0, 1)])
    s = [slice(None, -1), slice(1, None)]
    compte = sum(dedans[s[a], s[b], s[c]].astype(np.int8) for a, b, c in coins)
    cases = np.argwhere((compte > 0) & (compte < 8))
    rang = np.full(np.array(f.shape) - 1, -1, np.int64)
    rang[tuple(cases.T)] = np.arange(len(cases))
    val = np.stack([f[tuple((cases + c).T)] for c in coins], 1)
    somme, nombre = np.zeros((len(cases), 3)), np.zeros(len(cases))
    for a in range(8):
        for b in range(a + 1, 8):
            if np.abs(coins[a] - coins[b]).sum() != 1:
                continue
            coupe = (val[:, a] < 0) != (val[:, b] < 0)
            t = np.where(coupe, val[:, a] / np.where(coupe, val[:, a] - val[:, b], 1), 0)[:, None]
            somme += np.where(coupe[:, None], coins[a] + (coins[b] - coins[a]) * t, 0)
            nombre += coupe
    points = bas + (cases + somme / nombre[:, None]) * pas
    faces = []
    for axe in range(3):
        u, w = (axe + 1) % 3, (axe + 2) % 3
        voisin = np.roll(dedans, -1, axe)
        e = np.argwhere(dedans != voisin)
        e = e[(e[:, axe] < f.shape[axe] - 1) & (e[:, u] > 0) & (e[:, w] > 0) & (e[:, u] < f.shape[u] - 1) & (e[:, w] < f.shape[w] - 1)]
        sens = dedans[tuple(e.T)]
        q = []
        for du, dw in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
            c = e.copy()
            c[:, u] += du
            c[:, w] += dw
            q.append(rang[tuple(c.T)])
        q = np.stack(q, 1)
        faces.append(np.where(sens[:, None], q, q[:, ::-1]))
    return points, np.concatenate(faces)


# ---------- La housse ----------

class Housse:
    """Une étoffe jetée sur le cheval, de la nuque à la queue. Elle épouse le corps tant qu'il la porte ; au-dessous de son plus large elle
    tombe d'aplomb en s'évasant, à plis, jusqu'au genou. Elle est fendue au milieu du poitrail et derrière, où passe la queue."""

    PORTE, OURLET, EPAIS = 1.07, 0.575, 0.0160  # où le corps cesse de la porter ; son ourlet ; son épaisseur
    AVANT, ARRIERE, ROND = -0.50, 0.52, 0.29    # le tour de la jupe : deux demi-ronds et deux longs côtés
    LONG = 0.29 * math.pi + 1.02                # d'une fente à l'autre, d'un seul côté
    COU = np.array([0.0, -0.915, 1.965]), np.array([0.0, -0.9969, 0.079])  # où elle s'arrête, derrière les oreilles

    def __init__(self, ch: Cheval):
        self.ch = ch

    @classmethod
    def tour(cls, p):
        """Où est un point le long de la jupe : la distance depuis la fente de devant, d'un seul côté."""
        x, y = np.abs(p[:, 0]), p[:, 1]
        devant, derriere = np.arctan2(x, cls.AVANT - y), np.arctan2(y - cls.ARRIERE, x)
        quart, cote = cls.ROND * math.pi / 2, cls.ARRIERE - cls.AVANT
        return np.where(y < cls.AVANT, cls.ROND * devant, np.where(y > cls.ARRIERE, quart + cote + cls.ROND * derriere, quart + y - cls.AVANT))

    def _dessous(self, s):
        """Ce qui la porte : le tronc et l'encolure, les épaules et la croupe, sans les creux qu'une étoffe enjambe."""
        c = self.ch
        d = fondre(c.tronc(s), c.encolure(s), 0.15)
        for f in c.croupe:
            d = fondre(d, f(s), 0.10)
        for f in (c.bras_de_l_encolure, *c.epaule, c.pointe, *c.poitrail, c.triceps[0], c.hanche, *c.cuisse, c.fesse):
            d = fondre(d, f(s), 0.085)
        return d

    def _bord(self, p, u):
        """La hauteur de l'ourlet : il ondule un peu."""
        return self.OURLET + 0.014 * np.sin(u * 7.3 + 0.8) + 0.010 * bruit(np.column_stack([u, u * 0, u * 0]).astype(np.float32), 5, 2)

    def plis(self, p, u):
        """Les godets, et leur pente le long du tour : ils naissent où l'étoffe quitte le corps et s'ouvrent vers l'ourlet, ronds dehors,
        serrés dedans."""
        z = p[:, 2]
        bas = np.clip((self.PORTE + 0.14 - z) / (self.PORTE + 0.14 - self.OURLET), 0, 1)
        tordu = u + 0.045 * bruit(np.column_stack([u, z * 0.55, z * 0]).astype(np.float32), 4.0, 1)
        t = np.pi * tordu / 0.182 + 0.6
        a, b = np.sqrt(np.sin(t) ** 2 + 0.030), 2 * np.pi * tordu / 0.113 + 1.9
        bas = bas ** 1.15
        pente = 0.72 * 2 * np.sin(t) * np.cos(t) / a * np.pi / 0.182 + 0.28 * np.cos(b) * 2 * np.pi / 0.113
        return (0.72 * (a * 2 - 1.25) + 0.28 * np.sin(b)) * bas, pente * bas

    def fente(self, p):
        """La distance aux deux fentes, négative dedans : au poitrail, et derrière pour la queue."""
        x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
        devant = np.where(y < -0.3, x - 0.075 * np.clip((0.99 - z) / 0.42, 0, 1) ** 1.3 + 0.012 * marche(0.94, 1.01, z), 9)
        derriere = np.where(y > 0.45, x - (0.052 + 0.060 * np.clip((1.38 - z) / 0.8, 0, 1)) * marche(1.445, 1.385, z) + 0.012 * marche(1.39, 1.45, z), 9)
        return np.minimum(devant, derriere)

    def etoffe(self, p, fin=True, plissee=True):
        """La distance à son dehors, sans sa coupe. `plissee` : avec ses godets."""
        p = np.asarray(p, np.float32)
        s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]])
        x, y, z = s.T
        u = self.tour(p)
        porte = self.PORTE + 0.09 * marche(0.45, 0.68, y) + 0.05 * marche(-0.55, -0.72, y)
        d = self._dessous(np.column_stack([x, y, np.maximum(z, porte)]))
        chute = np.clip((porte - z) / (porte - self.OURLET), 0, 1.1)
        # Sous la jambe du cavalier elle reste serrée au flanc jusqu'à l'étrier.
        jambe = marche(-0.68, -0.38, y) * marche(0.26, -0.04, y)
        libre = 1 - jambe * marche(0.72, 0.90, z)
        ouvre = 0.082 * chute ** 1.35 * (0.35 + 0.65 * libre)
        ampleur = 0.030 * (0.40 + 0.60 * libre) * plissee
        plis, pente = self.plis(p, u)
        large = 0.017 + ouvre + ampleur * plis
        # Sur l'encolure : la crinière dessous fait une arête, la gorge pend en plis ronds.
        cou = marche(-0.42, -0.62, y)
        crete = self.ch._crete(y)
        gorge = cou * marche(0.10, 0.34, crete - z) * marche(0.98, 1.36, z)
        large = large + 0.017 * cou * np.exp(-(x / 0.035) ** 2) * marche(0.10, 0.0, crete - z)
        large = large + gorge * (0.018 + 0.013 * np.sin((y * 0.80 + z * 0.60) * 66 + 3.0 * bruit(p, 3.0, 1)) * marche(0.16, 0.03, x))
        # Ailleurs, de longs plis de biais tirent vers le garrot et la croupe.
        haut = marche(self.PORTE - 0.02, self.PORTE + 0.16, z)
        large = large + haut * (0.0070 * np.sin((y * 0.75 + z * 0.66) * 34 + 2.6 * bruit(p, 2.2, 0)) * marche(0.05, 0.16, x) + 0.006 * bruit(p, 6.5, 3))
        if fin:
            large = large + 0.0022 * bruit(p, 19, 1) + 0.0010 * bruit(p, 44, 2)
        return (d - large) / np.sqrt(1 + (ampleur * pente) ** 2)

    def coupe(self, p):
        """La distance à sa coupe, négative dedans : l'encolure derrière les oreilles, l'ourlet, les deux fentes."""
        ou, vers = self.COU
        return np.maximum(np.maximum((p - v(*ou)) @ v(*vers), self._bord(p, self.tour(p)) - p[:, 2]), -self.fente(p))

    def __call__(self, p, fin=True):
        p = np.asarray(p, np.float32)
        d = self.etoffe(p, fin)
        dehors = np.maximum(d, self.coupe(p))
        # Dessous, elle est creuse : une paroi mince, sous le corps qui la porte.
        return ouvrir(dehors, np.maximum(d + self.EPAIS, p[:, 2] - self.PORTE + 0.03), 0.003)

    def bords(self, p):
        """À quelle distance sont l'encolure et les fentes, puis l'ourlet du bas."""
        p = np.asarray(p, np.float32)
        ouvert = np.where(p[:, 1] < 0, p[:, 2] < 0.985, p[:, 2] < 1.43)
        ou, vers = self.COU
        return np.minimum(np.where(ouvert, self.fente(p), 9), np.where(p[:, 2] > 1.38, -((p - v(*ou)) @ v(*vers)), 9)), p[:, 2] - self._bord(p, self.tour(p))

    def matiere(self, p):
        """1 sur la bordure de seconde étoffe, 0 sur la livrée."""
        ailleurs, ourlet = self.bords(p)
        return (ourlet < 0.075) | (ailleurs < 0.032)


# ---------- Dessiner ce qui est dur ----------

class Tapis:
    """Le tapis de selle d'un cheval sans housse : un drap à la livrée, bordé, entre la selle et le poil."""

    AVANT, ARRIERE, BAS, EPAIS = -0.385, 0.395, 99.0, 0.0095  # ses deux bords le long du cheval, l'angle où il s'arrête sur le flanc (en degrés), son épaisseur

    @classmethod
    def couvre(cls, p):
        """De 0 à 1 : où il est, sur le dos."""
        t = np.degrees(np.arctan2(np.abs(p[:, 0]), p[:, 2] - 1.10))
        return marche(cls.AVANT - 0.02, cls.AVANT, p[:, 1]) * marche(cls.ARRIERE + 0.02, cls.ARRIERE, p[:, 1]) * marche(cls.BAS + 3, cls.BAS, t)


def autre_cote(nom):
    """L'os qui lui répond de l'autre côté."""
    if nom.startswith(("Left", "Right")):
        return "Right" + nom[4:] if nom.startswith("Left") else "Left" + nom[5:]
    return nom[:-1] + {"G": "D", "D": "G"}.get(nom[-1], nom[-1])


def miroir(p: Piece):
    """La même pièce de l'autre côté du corps. Elle garde sa feuille : l'atlas ne porte qu'une fois ce qui va par paire."""
    q = Piece(p.nom, autre_cote(p.os), p.densite)
    q.points = [np.asarray(a, float) * V(-1, 1, 1) for a in p.points]
    q.poids = [None if w is None else [(autre_cote(o), c) for o, c in w] for w in p.poids]
    q.faces, q.uv = [f[::-1] for f in p.faces], [u[::-1] for u in p.uv]
    q.matiere_, q.ilots, q.matieres, q.lisses, q.graver = list(p.matiere_), list(p.ilots), list(p.matieres), list(p.lisses), p.graver
    q.dorer, q.reflet = getattr(p, "dorer", None), True
    return q


def coque(p, a, b, face, coupes, ilot, pans, ouvre=180.0, matiere=ACIER, arete=0.0, lisse=42.0, vif=(True, True)):
    """Une tôle roulée autour de la ligne de a à b. `face` : où regarde son milieu. `coupes` : pour chaque rang, sa place depuis a, en mètres,
    son rayon devant, de côté et derrière, et de combien son axe se décale vers `face`. `ouvre` : l'angle qu'elle couvre de chaque
    côté de `face` ; 180, elle se referme. `arete` : de combien sa ligne de milieu fait saillie."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    axe = unite(b - a)
    devant = unite(np.asarray(face, float) - axe * (np.asarray(face, float) @ axe))
    cote = np.cross(axe, devant)
    ferme = ouvre >= 179
    c = np.array([(*q, 0.0)[:5] for q in coupes], float)
    n = pans if ferme else pans + 1
    t = (np.arange(n) * TAU / pans - math.pi) if ferme else np.radians(np.linspace(-ouvre, ouvre, n))
    large = float(c[:, 1:4].mean(1).max())
    rangs, plats = [], []
    longs = np.concatenate([[0], np.cumsum(np.hypot(np.diff(c[:, 0]), np.diff(c[:, 1:4].mean(1))))])
    for (h, rf, rs, rb, pousse), l in zip(c, longs):
        co, si = np.cos(t), np.sin(t)
        r = 1 / np.sqrt((co / np.where(co > 0, rf, rb)) ** 2 + (si / rs) ** 2)
        r = r + arete * np.exp(-(t / 0.22) ** 2)
        rangs.append(a + axe * h + devant * pousse + np.outer(r * co, devant) + np.outer(r * si, cote))
        u = np.append(t, math.pi) if ferme else t
        plats.append(np.column_stack([u * large, np.full(len(u), l)]))
    k = np.zeros((len(c), n))
    k[0], k[-1] = float(vif[0]), float(vif[1])
    if arete:
        k[:, np.argmin(np.abs(t))] = np.maximum(k[:, np.argmin(np.abs(t))], 0.7)
    dans = [np.column_stack([np.append(t, 0)[:n] * large, np.full(n, l), np.zeros(n)]) for l in longs]
    return p.nappe(rangs, plats, matiere, ilot, (a, b) if not np.allclose(a, b) else a, ferme, lisse, k, dans=dans)


def tube(p, points, rayons, pans, matiere, ilot, plat=1.0, vers=(0, 0, 1), lisse=60.0, bouts=(True, True), souple=None):
    """Une tige qui passe par des points, son rayon à chacun ; `plat` : son épaisseur le long de `vers`, en part de sa largeur."""
    q, r = np.asarray(points, float), np.broadcast_to(np.asarray(rayons, float), len(points))
    d = np.vstack([q[1] - q[0], q[2:] - q[:-2], q[-1] - q[-2]]) if len(q) > 2 else np.vstack([q[1] - q[0]] * 2)
    anneaux, avant = [], None
    for c, axe, rr in zip(q, d, r):
        axe = unite(axe)
        w = np.asarray(vers, float) if avant is None else avant
        w = unite(w - axe * (w @ axe))
        avant = w
        anneaux.append(rond(c, np.cross(w, axe), w, rr, rr * plat, pans, math.pi / pans))
    longs = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    dans = [np.column_stack([np.cos(np.arange(pans) * TAU / pans) * rr, np.sin(np.arange(pans) * TAU / pans) * rr, np.full(pans, l)]) for l, rr in zip(longs, r)]
    base = len(p.points)
    # Une ligne pliée n'a pas de droite à fuir : chaque tronçon se pose pour lui.
    for k in range(len(q) - 1):
        u = np.linspace(0, TAU * float(r.max()) * (1 + plat) / 2, pans + 1)
        uv = np.stack([np.tile(u, (2, 1)), np.repeat(longs[k:k + 2, None], pans + 1, 1)], -1)
        p.nappe(anneaux[k:k + 2], uv, matiere, ilot, (q[k], q[k + 1]), True, lisse, dans=dans[k:k + 2], souple=None if souple is None else [souple[k]] * pans + [souple[k + 1]] * pans)
    for bout, k, autre in ((bouts[0], 0, 1), (bouts[1], len(q) - 1, len(q) - 2)):
        if bout and r[k] > 1e-4:
            ici = p.nappe([anneaux[k], [q[k]] * pans], np.stack([np.column_stack([np.linspace(0, r[k], pans + 1), np.zeros(pans + 1)]), np.column_stack([np.linspace(0, r[k], pans + 1), np.full(pans + 1, r[k])])]), matiere, ilot, ("vers", q[k] - q[autre]), True, 10.0, dans=[dans[k], dans[k] * 0], souple=None if souple is None else [souple[k]] * (2 * pans))
    return base


def rayon_du_champ(champ, depuis, vers, loin=0.75, pres=0.05, pas=0.006):
    """À quelle distance de `depuis`, le long de `vers`, un point sort pour de bon d'un champ. Autant de lignes que l'on veut."""
    o, d = np.atleast_2d(np.asarray(depuis, float)), np.atleast_2d(np.asarray(vers, float))
    o, d = np.broadcast_arrays(o, d)
    r = np.arange(pres, loin, pas)
    p = (o[:, None] + d[:, None] * r[None, :, None]).reshape(-1, 3)
    f = champ(p.astype(np.float32)).reshape(len(o), len(r))
    dedans = f < 0
    k = np.where(dedans.any(1), len(r) - 1 - dedans[:, ::-1].argmax(1), 0)
    k = np.minimum(k, len(r) - 2)
    a, b = f[np.arange(len(o)), k], f[np.arange(len(o)), k + 1]
    return r[k] + np.where(dedans.any(1), pas * a / np.where(a - b == 0, 1, a - b), 0)


def ruban(p, chemin, large, matiere, ilot, champ=None, haut=0.0025, pas=0.05, centre=None, colonnes=1, souple=None, lisse=60.0, vif=0.35):
    """Une courroie posée sur un champ : elle passe par `chemin`, ses points ramenés à `haut` au-dessus de la surface. `centre` : un point ou une
    ligne que son envers regarde ; sans champ, elle reste où on l'a mise. `souple` : une fonction des points, rend leurs os."""
    q = np.asarray(chemin, float)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    n = max(2, int(round(s[-1] / pas)) + 1)
    u = np.linspace(0, s[-1], n)
    q = tendu(u, s, q)
    if champ is not None:
        for tour in range(3):
            for _ in range(3):
                q -= pente(champ, q) * (champ(q.astype(np.float32)) - haut)[:, None]
            if tour < 2:  # une fois posés, ses points se remettent à égale distance
                s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
                q = tendu(np.linspace(0, s[-1], n), s, q)
        nor = pente(champ, q, 0.012)
    else:
        nor = np.array([unite(c - np.asarray(centre(c) if callable(centre) else centre, float)) for c in q])
    d = np.gradient(q, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    w = np.cross(nor, d)
    w /= np.linalg.norm(w, axis=1, keepdims=True)
    longs = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    e = np.linspace(-0.5, 0.5, colonnes + 1)
    rangs = np.array([[c + ww * large * x for x in e] for c, ww in zip(q, w)])
    if champ is not None:
        for _ in range(3):
            a = rangs.reshape(-1, 3)
            a = a - pente(champ, a) * np.clip(champ(a.astype(np.float32)) - haut, -0.03, 0.03)[:, None]
            rangs = a.reshape(rangs.shape)
        for _ in range(4):  # entre deux points la courroie est droite : là où un ventre la percerait, ses deux bouts s'écartent
            milieu = (rangs[1:] + rangs[:-1]) / 2
            trop = np.clip(haut * 0.6 - champ(milieu.reshape(-1, 3).astype(np.float32)).reshape(milieu.shape[:2]), 0, 0.02)
            pousse = np.zeros(rangs.shape[:2])
            pousse[1:], pousse[:-1] = np.maximum(pousse[1:], trop), np.maximum(pousse[:-1], trop)
            rangs = rangs + nor[:, None] * pousse[..., None]
    plats = [[(large * (x + 0.5), l) for x in e] for l in longs]
    dans = [[(large * x, 0.0, l) for x in e] for l in longs]
    k = [[vif if abs(x) == 0.5 else 0.0 for x in e]] * n
    for i in range(n - 1):
        p.nappe(rangs[i:i + 2], plats[i:i + 2], matiere, ilot, ("vers", nor[i] + nor[i + 1]), lisse=lisse, vif=k[i:i + 2], dans=dans[i:i + 2], souple=None if souple is None else souple(np.array(rangs[i:i + 2]).reshape(-1, 3)))
    return q, nor


def pente(champ, p, e=0.002):
    """Par où un champ croît, en chaque point."""
    p = np.asarray(p, np.float32)
    g = np.stack([champ(p + v(*(e if i == k else 0 for i in range(3)))) - champ(p - v(*(e if i == k else 0 for i in range(3)))) for k in range(3)], 1).astype(float)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


# ---------- Le harnais ----------

class Harnais:
    """Ce que porte le cheval de dur : la selle à hauts arçons, les étriers, la bride et ses rênes, le poitrail, le chanfrein. `dessus` : le
    champ sur lequel la selle est posée, housse comprise s'il y en a une ; `nu` : la peau du cheval."""

    def __init__(self, ch: Cheval, dessus, barde):
        self.ch, self.dessus, self.barde = ch, dessus, barde
        self.nu = lambda p: np.minimum(*ch.nu(p))

    def flanc(self, y, t):
        """Le dehors de ce que la selle recouvre, autour du dos : `y`, où l'on est le long du cheval, `t`, l'angle depuis le haut, vers sa gauche, en
        degrés. Rend le rayon depuis (0, y, 1,10)."""
        y, t = np.broadcast_arrays(np.asarray(y, float), np.asarray(t, float))
        a = np.radians(np.abs(t).ravel())
        vers = np.column_stack([np.sin(a), a * 0, np.cos(a)])
        return rayon_du_champ(self.dessus, np.column_stack([a * 0, y.ravel(), a * 0 + 1.10]), vers).reshape(y.shape)

    # ---------- La selle ----------

    SIEGE = np.array([(-0.31, 1.655), (-0.25, 1.625), (-0.17, 1.590), (-0.06, 1.572), (0.04, 1.574), (0.12, 1.592), (0.18, 1.625), (0.23, 1.660)]).T

    def selle(self, n):
        """Le siège et ses quartiers de cuir ; l'arçon de devant, haut et large, qui couvre le ventre ; celui de derrière, qui enveloppe les reins."""
        p = Piece("selle", "Dos", 0.62)
        rangs, cols = ((10, 16), (6, 10), (3, 6), (0, 0))[n]
        if rangs:
            t = np.linspace(-104, 104, cols + 1)
            part = np.linspace(0, 1, rangs + 1)
            y0, y1 = np.interp(np.abs(t), (0, 50, 80, 104), (-0.30, -0.29, -0.285, -0.225)), np.interp(np.abs(t), (0, 22, 33, 45, 62, 104), (0.215, 0.197, 0.128, 0.108, 0.092, 0.045))
            Y = y0[None] + (y1 - y0)[None] * part[:, None]
            T = np.broadcast_to(t, Y.shape)
            r = self.flanc(Y, T)
            a = np.radians(T)
            siege = np.interp(Y, *self.SIEGE) - 1.10
            epais = np.interp(np.abs(T), (0, 30, 55, 80, 104), (0.06, 0.050, 0.030, 0.018, 0.012))
            au_siege = siege / np.maximum(np.cos(a), 0.3)  # le siège, plat en travers, puis il tombe avec le flanc
            k = marche(48, 14, np.abs(T))
            R = np.maximum(r + epais, au_siege * k + (r + epais) * (1 - k))
            pts = np.stack([np.sin(a) * R, Y, 1.10 + np.cos(a) * R], -1)
            tour = np.concatenate([np.zeros((rangs + 1, 1)), np.cumsum(np.linalg.norm(np.diff(pts, axis=1), axis=2), axis=1)], 1)
            tour -= tour[:, cols // 2:cols // 2 + 1]
            uv = np.stack([np.abs(tour), Y + 0.35], -1)  # les deux côtés partagent leur feuille
            vif = np.zeros(Y.shape)
            vif[:, [0, -1]] = 1.0
            p.nappe(pts, uv, CUIR, "siège", ((0, -1, 1.10), (0, 1, 1.10)), lisse=60.0, vif=vif, dans=np.stack([np.abs(tour), Y, Y * 0], -1))
        self._arcon_avant(p, n)
        self._arcon_arriere(p, n)
        p.graver = graver_la_selle
        return p

    def _bouclier(self, p, contour, creux, epais, ilot, n, colonnes, dehors_):
        """Une planche courbe : son pied et son bord, colonne par colonne, sa face de dehors, celle de dedans et son chant de laiton."""
        bas, haut = contour
        e = np.linspace(0, 1, (4, 3, 2, 2)[n])
        face = np.array([[b + (h - b) * x + creux(b + (h - b) * x) for b, h in zip(bas, haut)] for x in e])
        m = len(bas) // 2
        ligne = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(haut, axis=0), axis=1))])
        ligne = np.abs(ligne - ligne[m])
        long_ = np.linalg.norm(haut - bas, axis=1).mean()
        uv = np.stack([np.tile(ligne, (len(e), 1)), np.repeat(e[:, None] * long_, len(bas), 1)], -1)
        dans = np.concatenate([uv, uv[..., :1] * 0], -1)
        dos = face - dehors_ * epais
        p.nappe(face, uv, SECONDE, ilot, ("vers", dehors_), lisse=60.0, dans=dans)
        if n < 3:
            p.nappe(dos, uv + [0, long_ + 0.01], CUIR, ilot + " dedans", ("vers", -dehors_), lisse=60.0, dans=dans + [0, 0, 0.3])
        if n < 2:
            # Le chant : du laiton, qui déborde un peu des deux faces.
            sort = np.array([unite(h - b) for b, h in zip(bas, haut)])
            a, b, c = face[-1] + dehors_ * 0.004, (face[-1] + dos[-1]) / 2 + sort * 0.010, dos[-1] - dehors_ * 0.004
            if n == 0:
                pts, l = [a - sort * 0.016, a, b, c, c - sort * 0.016], (0, 0.016, 0.034, 0.052, 0.068)
            else:
                pts, l = [a, b, c], (0, 0.018, 0.036)
            for k in range(len(pts) - 1):
                vers = np.mean([(dehors_, sort[m]), (sort[m], sort[m]), (sort[m], sort[m]), (-dehors_, sort[m])][k] if n == 0 else [(dehors_, sort[m]), (-dehors_, sort[m])][k], 0)
                for i in range(len(bas) - 1):
                    v_ = vers - sort[m] * (vers @ sort[m]) + (sort[i] + sort[i + 1]) / 2 * (0.0 if n == 0 and k in (0, 3) else 1.0)
                    p.nappe([pts[k][i:i + 2], pts[k + 1][i:i + 2]], [[(ligne[i], l[k]), (ligne[i + 1], l[k])], [(ligne[i], l[k + 1]), (ligne[i + 1], l[k + 1])]], LAITON, ilot + " chant", ("vers", v_), lisse=70.0, vif=[[0.6, 0.6], [0.6, 0.6]], dans=[[(ligne[i], l[k], 0.5), (ligne[i + 1], l[k], 0.5)], [(ligne[i], l[k + 1], 0.5), (ligne[i + 1], l[k + 1], 0.5)]])

    def _arcon_avant(self, p, n):
        cols = (14, 8, 6, 2)[n]
        t = np.linspace(-62, 62, cols + 1)
        a = np.radians(t)
        # Vu de face : un écusson, un peu creusé en haut, dont les ailes s'abaissent devant les cuisses et finissent sur les quartiers.
        loin = tenues.courbe((0, 9, 18, 26, 36, 49, 62), (0.655, 0.665, 0.660, 0.605, 0.500, 0.415, 0.366), np.abs(t))
        y = -0.292 + 0.050 * (np.abs(t) / 62) ** 1.8
        pied = self.flanc(y, t) - 0.004
        bas = np.stack([np.sin(a) * pied, y, 1.10 + np.cos(a) * pied], 1)
        haut = np.stack([np.sin(a) * np.maximum(loin, pied + 0.012), y - 0.050 * np.cos(a * 1.2), 1.10 + np.cos(a) * np.maximum(loin, pied + 0.012)], 1)
        self._bouclier(p, (bas, haut), lambda q: V(0, 0, 0), 0.034, "arçon", n, cols, V(0, -1, 0))

    def _arcon_arriere(self, p, n):
        cols = (14, 8, 6, 2)[n]
        t = np.radians(np.linspace(-67, 67, cols + 1))
        # Vu de dessus : un demi-cercle autour des hanches ; il monte derrière et s'abaisse vers les cuisses.
        r = 0.232
        x, y = np.sin(t) * (r + 0.035), 0.000 + np.cos(t) * r
        # Son pied est là où le siège et les quartiers ont sa largeur.
        angles, sol = np.linspace(0, 90, 61), []
        for xx, yy in zip(np.abs(x), y):
            r_ = self.flanc(yy, angles) + np.interp(angles, (0, 30, 55, 80, 104), (0.06, 0.050, 0.030, 0.018, 0.012)) * float(marche(0.05, 0.20, xx)) + 0.010
            k = int(np.argmax(np.sin(np.radians(angles)) * r_ >= xx))
            sol.append(1.10 + math.cos(math.radians(angles[k])) * r_[k])
        sol = np.array(sol)
        haut_ = tenues.courbe((0, 22, 40, 55, 67), (1.800, 1.792, 1.742, 1.640, float(sol[0]) + 0.014), np.abs(np.degrees(t)))
        bas = np.stack([x, y, np.minimum(sol - 0.034, haut_ - 0.010)], 1)
        haut = np.stack([x * 1.05, y + 0.022 + 0.018 * np.cos(t), haut_], 1)
        # Sa face du dehors regarde en arrière et de côté : chaque colonne a la sienne.
        e = np.linspace(0, 1, (4, 3, 2, 2)[n])
        vers = np.stack([np.sin(t), np.cos(t), t * 0], 1)
        dehors = np.array([bas + (haut - bas) * k + vers * 0.018 for k in e])
        dedans = np.array([bas + (haut - bas) * k - vers * 0.014 for k in e])
        ligne = np.abs(t) * 0.27
        uv = np.stack([np.tile(ligne, (len(e), 1)), np.repeat(e[:, None] * 0.28, len(t), 1)], -1)
        dans = np.concatenate([uv, uv[..., :1] * 0], -1)
        axe = (V(0, 0.0, 0), V(0, 0.0, 1))
        p.nappe(dehors, uv, SECONDE, "troussequin", axe, lisse=60.0, dans=dans)
        if n < 3:
            base = len(p.faces)
            p.nappe(dedans, uv + [0, 0.30], CUIR, "troussequin dedans", axe, lisse=60.0, dans=dans + [0, 0, 0.3])
            for k in range(base, len(p.faces)):  # celle du dedans regarde l'homme
                p.faces[k], p.uv[k] = p.faces[k][::-1], p.uv[k][::-1]
            for bout, k in ((-1, 0), (1, -1)):
                p.nappe(np.stack([dehors[:, k], dedans[:, k]], 1), np.stack([np.column_stack([e * 0 + x, e * 0.28]) for x in (0.0, 0.032)], 1) + [0.40, 0], CUIR, "troussequin bout", ("vers", V(bout * 0.3, -1, 0)), lisse=30.0)
        if n < 2:
            fil_ = (dehors[-1] + dedans[-1]) / 2 + V(0, 0, 0.004)
            tube(p, fil_, 0.0195 if n == 0 else 0.022, 6 if n == 0 else 4, LAITON, "troussequin chant", lisse=70.0)

    # ---------- Les étriers ----------

    def etrier(self, n):
        """L'étrier gauche, sa semelle sous la plante du pied, et le cuir qui le pend à la selle."""
        p = Piece("étrier", "EtrierG", 0.8)
        o = allures.ETRIER + V(0.006, -0.092, 0)
        if n < 2:
            large, m = 0.066, (12, 7)[n]
            t = np.linspace(-0.92, math.pi + 0.92, m + 1)
            arche = [o + V(math.cos(a) * large, 0, -0.030 + math.sin(a) * 0.088) for a in t]
            arche = [o + V(-0.052, 0, -0.101), *arche[::-1], o + V(0.052, 0, -0.101)]
            tube(p, arche, 0.0068, 4, ACIER, "branche", plat=1.6, vers=(0, 1, 0), bouts=(False, False))
            p.boite(o + V(0, 0, -0.1015), np.eye(3), (0.062, 0.024, 0.0045), ACIER, "semelle", 0.003)
        # Le cuir : un bout tient à la selle, l'autre à l'étrier.
        haut, bas = V(0.300, -0.125, 1.335), o + V(0, 0, 0.060)
        for vers in ((1, -1) if n < 2 else (1,)):
            q = [haut, haut + (bas - haut) * 0.5 + V(0.012, 0, 0), bas]
            large = 0.036 if n < 2 else 0.05
            rangs = [[a + V(0, -large / 2, 0), a + V(0, large / 2, 0)] for a in q]
            poids = [[("Dos", 1.0 - x), ("EtrierG", x)] for x in (0.0, 0.0, 0.5, 0.5, 1.0, 1.0)]
            p.nappe(np.array(rangs) + X * 0.0015 * vers, [[(0, l), (large, l)] for l in (0, 0.2, 0.4)], CUIR, "étrivière", ("vers", V(vers, 0, 0.1)), lisse=60.0, vif=[[0.6, 0.6]] * 3, souple=[[(a, c) for a, c in w if c > 0] for w in poids])
        return p

    # ---------- La tête ----------

    def bride(self, n):
        """La têtière et ses montants, la muserolle, la sous-gorge, le frontal ; le mors et ses longues branches."""
        p, t = Piece("bride", "Tete", 0.9), dans_la_tete
        gros = (0.045, 0.085)[n] if n < 2 else 0.16
        large = 0.023 if n < 2 else 0.032
        cotes = (1, -1)
        for s in cotes:
            ruban(p, [t(0, -0.085, -0.040), t(s * 0.055, -0.060, -0.010), t(s * 0.090, 0.015, 0.025), t(s * 0.098, 0.130, 0.062), t(s * 0.075, 0.300, 0.056), t(s * 0.058, 0.468, 0.045)], large, CUIR, "montant", self.nu, 0.0035, gros)
            if n < 2:
                ruban(p, [t(0, 0.355, -0.070), t(s * 0.045, 0.350, -0.030), t(s * 0.062, 0.350, 0.020), t(s * 0.034, 0.350, 0.090), t(0, 0.350, 0.100)], large * 0.95, CUIR, "muserolle", self.nu, 0.0040, gros)
                ruban(p, [t(s * 0.090, 0.022, 0.012), t(s * 0.090, 0.055, 0.110), t(s * 0.055, 0.100, 0.200), t(0, 0.115, 0.225)], large * 0.8, CUIR, "sous-gorge", self.nu, 0.0040, gros)
                if not self.barde:
                    ruban(p, [t(0, 0.050, -0.085), t(s * 0.050, 0.045, -0.060), t(s * 0.088, 0.030, 0.000)], large * 0.95, CUIR, "frontal", self.nu, 0.0040, gros)
        if n < 2:
            for s in cotes:
                o = V(s * 0.060, 0, 0) + dans_la_tete(0, 0.475, 0.047)
                branche = [o + TETE_VERS * -0.050 + TETE_BAS * -0.010, o, o + TETE_VERS * 0.030 + TETE_BAS * 0.045, o + TETE_VERS * 0.020 + TETE_BAS * 0.105 + V(s * 0.008, 0, 0), o + TETE_VERS * 0.045 + TETE_BAS * 0.155 + V(s * 0.010, 0, 0)]
                tube(p, branche if n == 0 else branche[::2], 0.0052, 4 if n == 0 else 3, ACIER, "branche du mors", vers=(1, 0, 0))
                if n == 0:
                    p.nappe([rond(o + V(s * 0.004, 0, 0), TETE_VERS, TETE_BAS, 0.022, 0.022, 8), rond(o + V(s * 0.012, 0, 0), TETE_VERS, TETE_BAS, 0.012, 0.012, 8), [o + V(s * 0.016, 0, 0)] * 8], np.stack([np.column_stack([np.cos(np.arange(9) * TAU / 8) * r, np.sin(np.arange(9) * TAU / 8) * r]) for r in (0.024, 0.012, 0.0)]), LAITON, "bossette", ("vers", V(s, 0, 0)), True, 50.0)
        p.graver = graver_un_cuir
        return p

    MORS = TETE_VERS * 0.520 + TETE_BAS * 0.200  # où les rênes s'attachent aux branches

    def renes(self, n, souple):
        """Les deux rênes : du mors à la main qui les tient, le long de l'encolure, dont la peau les emmène là où elles la longent."""
        p = Piece("rênes", "Renes", 0.7)
        main = allures.RENES
        m = (9, 5, 3)[min(n, 2)]
        for s in (1, -1):
            mors = NUQUE + self.MORS + V(s * 0.070, 0, 0)
            cou = V(s * (float(rayon_du_champ(self.dessus, V(0, -0.790, 1.560), V(1, 0, 0), 0.4)[0]) + 0.014), -0.790, 1.560)
            u = np.linspace(0, 1, m)
            q = tendu(u, np.array([0, 0.42, 1.0]), np.stack([mors, cou, main + V(s * 0.012, 0.0, -0.030)]))
            la = (u > 0.12) & (u < 0.75)
            q[la, 0] = s * np.maximum(np.abs(q[la, 0]), rayon_du_champ(self.dessus, q[la] * (0, 1, 1), np.tile(X, (int(la.sum()), 1)), 0.4) + 0.030)
            # Chaque bout est à ce qui le tient ; le milieu suit l'encolure jusqu'où il la quitte.
            tete, a_la_main = np.clip(1 - u / 0.42, 0, 1), np.clip((u - 0.60) / 0.40, 0, 1)
            au_cou = 1 - tete - a_la_main
            poids = []
            for a, b, d, peau in zip(tete, au_cou, a_la_main, souple(np.where(la[:, None], q - V(s * 0.030, 0, 0), cou))):
                w = {"Tete": a, "Renes": d}
                for o, x in peau:
                    w[o] = w.get(o, 0) + b * x
                poids.append([(o, float(x)) for o, x in sorted(w.items(), key=lambda e: -e[1])[:4] if x > 1e-6])
            large = 0.026 if n < 2 else 0.036
            rangs = [[a + V(0, 0, -large / 2), a + V(0, 0, large / 2)] for a in q]
            l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
            for vers in (1, -1):
                p.nappe(np.array(rangs) + X * 0.0012 * vers, [[(0, x), (large, x)] for x in l], CUIR, "rêne", ("vers", V(vers, 0, 0.05)), lisse=70.0, vif=[[0.6, 0.6]] * m, souple=[w for w in poids for _ in range(2)])
        return p

    def chanfrein(self, n):
        """Une tôle qui couvre le devant de la tête, de la nuque au-dessus des naseaux, relevée autour des yeux, une arête au milieu et sa rose
        de laiton au front."""
        p = Piece("chanfrein", "Tete", 1.05)
        rangs, cols = ((13, 12), (7, 8), (4, 4), (2, 2))[n]
        s = np.linspace(-0.045, 0.462, rangs + 1)
        if n == 0:
            s = np.array([-0.045, -0.005, 0.035, 0.075, 0.105, 0.135, 0.160, 0.190, 0.220, 0.250, 0.285, 0.340, 0.410, 0.462])
        elif n == 1:
            s = np.array([-0.045, 0.030, 0.105, 0.165, 0.235, 0.300, 0.385, 0.462])
        borne = bord_du_chanfrein(s)
        e = np.linspace(-1, 1, cols + 1)
        S = np.repeat(s[:, None], cols + 1, 1)
        T = np.radians(borne)[:, None] * e[None]
        o = np.stack([dans_la_tete(0, a, 0.010) for a in S.ravel()])
        vers = np.outer(np.sin(np.abs(T).ravel()), V(1, 0, 0)) - np.outer(np.cos(T.ravel()), TETE_BAS)
        r = rayon_du_champ(lambda q: self.ch.crane(np.abs(q) * v(1, 0, 0) + q * v(0, 1, 1)), o, vers, 0.20, 0.01, 0.004)
        nu = rayon_du_champ(self.nu, o, vers, 0.20, 0.01, 0.004)
        r = np.where(np.abs(np.degrees(T.ravel())) < 100, np.maximum(r + 0.012, np.minimum(nu + 0.006, r + 0.030)), r)
        r = r.reshape(S.shape)
        # Le bord se relève autour de l'œil ; la nuque se rabat derrière les oreilles.
        r = r + 0.016 * np.exp(-((S - 0.190) / 0.062) ** 2) * np.abs(e)[None] ** 6 + 0.0085 * np.exp(-(T / 0.16) ** 2)
        d = vers.reshape(*S.shape, 3) * [[[1, 1, 1]]]
        d[..., 0] *= np.sign(T)
        pts = o.reshape(*S.shape, 3) + d * r[..., None]
        uv = np.stack([np.abs(T) * 0.105, S], -1)
        vif = np.zeros(S.shape)
        vif[0], vif[-1], vif[:, 0], vif[:, -1], vif[:, cols // 2] = 1, 1, 1, 1, 0.8
        p.nappe(pts, uv, ACIER, "tôle", (dans_la_tete(0, 0, 0.01), dans_la_tete(0, 0.46, 0.01)), lisse=48.0, vif=vif, dans=np.stack([T * 0.105, S, T * 0], -1))
        if n == 0:
            c = dans_la_tete(0, 0.092, 0.010) - TETE_BAS * float(r[4, cols // 2] - 0.002)
            u, w = V(1, 0, 0), TETE_VERS
            petales = [0.036 if k % 2 == 0 else 0.031 for k in range(12)]
            ronds_ = [[c + (u * math.cos(k * TAU / 12) + w * math.sin(k * TAU / 12)) * (petales[k] * f) - TETE_BAS * h for k in range(12)] for f, h in ((1.0, 0.002), (0.62, 0.012), (0.30, 0.013), (0.16, 0.034), (0.0, 0.052))]
            plats = [[(math.cos(k * TAU / 12) * 0.036 * f, math.sin(k * TAU / 12) * 0.036 * f) for k in range(13)] for f in (1.0, 0.72, 0.5, 0.25, 0.0)]
            p.nappe(ronds_, plats, LAITON, "rose", ("vers", -TETE_BAS), True, 40.0)
        p.graver = graver_le_chanfrein
        return p

    # ---------- Le poitrail ----------

    def poitrail(self, n, souple):
        """La courroie qui retient la selle : d'un arçon à l'autre en passant sous l'encolure, semée de clous de laiton."""
        p = Piece("poitrail", "Dos", 0.75)
        demi = [(0.285, -0.290, 1.330), (0.285, -0.420, 1.270), (0.262, -0.560, 1.205), (0.200, -0.690, 1.150), (0.100, -0.765, 1.120), (0.0, -0.785, 1.110)]
        chemin = demi + [(-x, y, z) for x, y, z in demi[-2::-1]]
        ruban(p, chemin, 0.046 if n < 2 else 0.060, CUIR, "poitrail", self.dessus, 0.006, (0.070, 0.13, 0.26, 0.5)[n], souple=souple, colonnes=2 if n == 0 else 1)
        p.graver, p.dorer = graver_le_poitrail, dorer_le_poitrail
        return p

    def croupiere(self, n, souple):
        """Les courroies de la croupe : elles tiennent la selle en arrière, jusque sous la queue."""
        p = Piece("croupière", "Croupe", 0.75)
        for s in (1, -1):
            ruban(p, [(s * 0.215, 0.080, 1.425), (s * 0.235, 0.330, 1.350), (s * 0.225, 0.500, 1.240), (s * 0.150, 0.690, 1.170), (0.0, 0.790, 1.160)], 0.034 if n < 2 else 0.05, CUIR, "avaloire", self.dessus, 0.004, (0.075, 0.14, 0.28, 0.5)[n], souple=souple)
        if n < 2:
            ruban(p, [(0, 0.200, 1.530), (0, 0.400, 1.500), (0, 0.560, 1.450), (0, 0.625, 1.405)], 0.030, CUIR, "échine", self.dessus, 0.004, 0.10, souple=souple)
        p.graver, p.dorer = graver_le_poitrail, dorer_le_poitrail
        return p


# ---------- Ce que la peinture grave dans le dur ----------

def rivets(u, w, pas, rayon):
    """Des têtes de clous rondes sur une ligne : `u` le long d'elle, `w` en travers. Leur relief, de 0 à 1, et leur pourtour."""
    d = np.hypot((u / pas - np.round(u / pas)) * pas, w)
    return np.sqrt(np.clip(1 - (d / rayon) ** 2, 0, 1)), np.exp(-((d - rayon * 1.2) / (rayon * 0.3)) ** 2)


def graver_un_cuir(q):
    """Une couture près de chaque bord."""
    bord = np.abs(np.abs(q[:, 0]) - 0.0085)
    point = np.exp(-(bord / 0.0011) ** 2) * (0.5 + 0.5 * np.sign(np.sin(q[:, 2] * TAU / 0.0075)))
    return -0.0005 * np.exp(-(bord / 0.0018) ** 2) + 0.0006 * point, 0.45 * np.exp(-(bord / 0.0018) ** 2)


def graver_le_poitrail(q):
    tete, tour = rivets(q[:, 2], q[:, 0], 0.052, 0.0105)
    bord = np.abs(np.abs(q[:, 0]) - 0.0185)
    return 0.0042 * tete - 0.0006 * np.exp(-(bord / 0.0016) ** 2), np.clip(0.6 * tour + 0.45 * np.exp(-(bord / 0.0018) ** 2), 0, 1)


def dorer_le_poitrail(q):
    """Où ces clous sont de laiton."""
    return rivets(q[:, 2], q[:, 0], 0.052, 0.0105)[0] > 0


def graver_la_selle(q):
    """Des coutures, un gros clou tous les six centimètres le long des arçons."""
    x, y, z = q.T
    planche = (z > -0.01) & (z < 0.1)
    tete, tour = rivets(x, y - 0.022, 0.060, 0.0075)
    couture = np.exp(-((y - 0.050) / 0.0016) ** 2) + np.exp(-((y - 0.056) / 0.0016) ** 2)
    return np.where(planche, 0.0022 * tete - 0.0006 * couture, 0), np.where(planche, np.clip(0.5 * tour + 0.4 * couture, 0, 1), 0)


def bord_du_chanfrein(s):
    """L'angle que la tôle couvre de chaque côté de son arête, de la nuque au nez : elle passe entre les oreilles et laisse l'œil libre."""
    return tenues.courbe((-0.045, -0.005, 0.035, 0.075, 0.105, 0.135, 0.160, 0.190, 0.220, 0.250, 0.285, 0.340, 0.410, 0.462), (22, 29, 48, 74, 80, 72, 60, 55, 60, 73, 86, 91, 88, 64), s)


def graver_le_chanfrein(q):
    """Une ligne de rivets et un filet le long du bord ; des cannelures en éventail au front."""
    x, s, _ = q.T
    borne = np.radians(bord_du_chanfrein(s)) * 0.105
    au_bord = np.minimum(borne - np.abs(x), 0.462 - s)
    tete, tour = rivets(s, au_bord - 0.0075, 0.032, 0.0036)
    filet = np.exp(-((au_bord - 0.0150) / 0.0016) ** 2)
    return 0.0016 * tete - 0.0006 * filet, np.clip(0.55 * tour + 0.5 * filet, 0, 1)


# ---------- L'armure de plates ----------

# Où sort chaque membre : au bras, le dehors et l'avant ; à la jambe aussi.
DEHORS_DU_BRAS = unite(X - BRAS.astype(float) * float(X @ BRAS))
AVANT_DU_BRAS = unite(-Y + BRAS.astype(float) * float(Y @ BRAS))


def ailette(p, centre, dehors, haut, large, n):
    """L'aile d'une cubitière ou d'une genouillère : un éventail à côtes, posé sur le dehors du pli, le bord un peu relevé."""
    k = (12, 8, 6)[n]
    t = np.arange(k) * TAU / k
    for s in (1, -1) if n < 2 else (1,):
        rangs, plats = [], []
        for part, sort in (((0.0, 0.006), (0.45, 0.0), (1.0, 0.012)) if n == 0 else ((0.0, 0.004), (1.0, 0.010))):
            cote = [part * (1.0 if j % 2 == 0 or n else 0.92) for j in range(k)]
            rangs.append([centre + dehors * (sort + 0.0014 * s) + (haut * math.cos(a) + large * math.sin(a)) * c for a, c in zip(t, cote)])
            plats.append([(math.cos(a) * part * 0.062, math.sin(a) * part * 0.050) for a in np.append(t, TAU)])
        p.nappe(rangs, plats, ACIER, "aile", ("vers", dehors * s), True, 40.0, [[0.3]] + [[0.0]] * (len(rangs) - 2) + [[1.0]])


def spalliere(n):
    """L'épaule : une calotte et deux lames qui descendent sur le bras."""
    p = Piece("spallière", "LeftArm", 1.0)
    pans = (10, 7, 5, 4)[n]
    coupes = [(-0.074, 0.006, 0.006, 0.006, 0.0), (-0.066, 0.034, 0.034, 0.034, 0.0), (-0.046, 0.060, 0.058, 0.058, 0.0), (-0.012, 0.0755, 0.074, 0.074, 0.0), (0.030, 0.0745, 0.0735, 0.0735, 0.0), (0.034, 0.0705, 0.070, 0.070, 0.0), (0.066, 0.0690, 0.069, 0.069, 0.0), (0.070, 0.0650, 0.0655, 0.0655, 0.0), (0.104, 0.0635, 0.0640, 0.0640, 0.0)]
    coupes = coupes if n == 0 else [coupes[k] for k in ((0, 2, 3, 5, 8), (0, 2, 8), (0, 2, 8))[n - 1]]
    coque(p, EPAULE, EPAULE + BRAS, DEHORS_DU_BRAS + 0.10 * AVANT_DU_BRAS, coupes, "épaule", pans, 122, arete=0.0025, lisse=50, vif=(False, True))
    p.graver = graver_des_lames((0.128, 0.162), 0.062)
    return p


def brassard(n):
    """Le haut du bras et l'avant-bras, deux canons fermés, et la cubitière entre eux, avec son aile."""
    p = Piece("brassard", "LeftArm", 1.0)
    pans = (10, 7, 5, 4)[n]
    c = [(0.082, 0.0540, 0.0540, 0.0540), (0.150, 0.0560, 0.0545, 0.0565), (0.222, 0.0500, 0.0500, 0.0500)]
    coque(p, EPAULE, EPAULE + BRAS, DEHORS_DU_BRAS, c if n < 2 else c[::2], "bras", pans, lisse=60)
    q = Piece("brassard", "LeftForeArm", 1.0)
    c = [(0.034, 0.0475, 0.0480, 0.0480), (0.085, 0.0510, 0.0500, 0.0510), (0.150, 0.0445, 0.0435, 0.0440), (0.212, 0.0350, 0.0345, 0.0350)]
    coque(q, COUDE, COUDE + AVANT_BRAS, unite(X - AVANT_BRAS * float(X @ AVANT_BRAS)), c if n < 2 else [c[0], c[1], c[3]] if n == 2 else [c[0], c[3]], "avant-bras", pans, lisse=60, arete=0.0015)
    # La cubitière est une boule autour du pli : elle garde sa forme quand le bras se ferme. Elle est à l'avant-bras, son milieu à mi-chemin d'un
    # coude plié d'équerre.
    if n < 3:
        axe = unite(np.cross(AVANT_BRAS, Y))  # l'axe du pli
        axe = axe if axe[0] > 0 else -axe
        vers = unite(Y * 0.85 - AVANT_BRAS * 0.55 + axe * 0.25)
        haut = unite(np.cross(axe, vers))
        r, m, k = 0.0640, (5, 3, 2)[n], (10, 7, 5)[n]
        rangs, plats = [], []
        for i in range(m + 1):
            a = math.radians(100) * i / m
            pointe = 0.007 * math.exp(-(a / 0.35) ** 2)
            rangs.append([COUDE + vers * (math.cos(a) * r + pointe) + (haut * math.cos(j * TAU / k) * 0.98 + axe * math.sin(j * TAU / k) * 0.92) * math.sin(a) * r for j in range(k)])
            plats.append([(math.cos(j * TAU / k) * a * r, math.sin(j * TAU / k) * a * r) for j in range(k + 1)])
        q.nappe(rangs, plats, ACIER, "coude", COUDE - vers * 0.02, True, 55.0, [[0.6 if i == 0 else 0.0] for i in range(m)] + [[1.0]])
        ailette(q, COUDE + axe * 0.060 - vers * 0.022, axe, haut * 0.056, vers * 0.044, n)
    q.graver = p.graver = graver_des_lames((0.012,), 0.05, 0.0)
    return [p, q]


def gantelet(n):
    """Le gantelet en sablier : une manchette évasée sur le poignet, une tôle sur le dos de la main, à nervures."""
    p = Piece("gantelet", "LeftHand", 1.05)
    pans = (12, 7, 5, 3)[n]
    c = [(-0.122, 0.0600, 0.0600, 0.0600), (-0.118, 0.0625, 0.0625, 0.0625), (-0.070, 0.0480, 0.0475, 0.0475), (-0.025, 0.0385, 0.0375, 0.0380), (0.000, 0.0375, 0.0370, 0.0360), (0.022, 0.0405, 0.0420, 0.0360)]
    c = c if n == 0 else [c[k] for k in ((1, 2, 4, 5), (1, 3), (1, 4))[n - 1]]
    coque(p, POIGNET, POIGNET + DOIGTS, DOS, c, "manchette", pans, lisse=50, vif=(True, False))
    if n < 2:
        m, k = (4, 2)[n], (6, 4)[n]
        rangs, plats = [], []
        for i in range(m + 1):
            l = 0.018 + 0.090 * i / m
            creux = 0.0225 + 0.004 * math.sin(math.pi * i / m) + (0.004 if i == m else 0.0)
            large = 0.0445 + 0.003 * i / m
            rangs.append([POIGNET + DOIGTS * (l - 0.010 * (j / k * 2 - 1) ** 2) + POUCE * large * math.sin(math.radians(80) * (j / k * 2 - 1)) + DOS * (creux * math.cos(math.radians(80) * (j / k * 2 - 1)) - 0.004) for j in range(k + 1)])
            plats.append([(0.055 * (j / k * 2 - 1), 0.30 + l) for j in range(k + 1)])
        p.nappe(rangs, plats, ACIER, "main", ("vers", DOS), lisse=50.0, vif=[[0.0]] * m + [[1.0]], dans=[[(a, b, 1.0) for a, b in r] for r in plats])
    p.graver = graver_le_gantelet
    return p


def cuissard(n):
    """Le cuissot, la genouillère et ses deux lames, son aile du dehors."""
    p = Piece("cuissard", "LeftUpLeg", 0.95)
    pans = (11, 7, 5, 4)[n]
    bas = GENOU - HANCHE
    l = float(np.linalg.norm(bas))
    c = [(0.105, 0.0960, 0.0930, 0.0900), (0.112, 0.0935, 0.0910, 0.0880), (0.200, 0.0895, 0.0870, 0.0840), (0.300, 0.0785, 0.0765, 0.0760), (l - 0.045, 0.0700, 0.0690, 0.0700)]
    c = c if n == 0 else [c[k] for k in ((0, 2, 4), (0, 4), (0, 4))[n - 1]]
    coque(p, HANCHE, GENOU, unite(-Y + 0.55 * X), c, "cuisse", pans, 135 if n < 2 else 180, arete=0.0035, lisse=48)
    p.graver = graver_des_lames((0.012,), 0.09, 0.0)
    if n == 3:
        return [p]
    # La genouillère : une boule autour du pli, à la jambe ; son milieu regarde à mi-chemin d'un genou plié en selle.
    q = Piece("genouillère", "LeftLeg", 1.0)
    tibia = unite(CHEVILLE - GENOU)
    vers = unite(-Y - tibia * 0.48)
    haut = unite(np.cross(X, vers)) * -1.0
    r, m, k = 0.0755, (5, 3, 2)[n], (12, 8, 5)[n]
    rangs, plats = [], []
    for i in range(m + 1):
        a = math.radians(98) * i / m
        pointe = 0.007 * math.exp(-(a / 0.35) ** 2)
        rangs.append([GENOU + Y * 0.004 + vers * (math.cos(a) * r + pointe) + (haut * math.cos(j * TAU / k) * 1.10 + X * math.sin(j * TAU / k) * 0.96) * math.sin(a) * r for j in range(k)])
        plats.append([(math.cos(j * TAU / k) * a * r, math.sin(j * TAU / k) * a * r) for j in range(k + 1)])
    q.nappe(rangs, plats, ACIER, "genou", GENOU - vers * 0.02, True, 55.0, [[0.6 if i == 0 else 0.0] for i in range(m)] + [[1.0]])
    ailette(q, GENOU + X * 0.071 - vers * 0.026, X, haut * 0.066, vers * 0.050, n)
    return [p, q]


def jambiere(n):
    """La grève, d'une seule pièce autour du mollet, et le soleret, pointu, à lames ; un éperon à molette."""
    p = Piece("grève", "LeftLeg", 0.95)
    pans = (10, 7, 5, 4)[n]
    c = [(0.040, 0.0600, 0.0590, 0.0560), (0.090, 0.0555, 0.0580, 0.0680), (0.150, 0.0515, 0.0560, 0.0700), (0.220, 0.0475, 0.0500, 0.0590), (0.300, 0.0445, 0.0430, 0.0465), (0.365, 0.0470, 0.0430, 0.0480), (0.392, 0.0530, 0.0470, 0.0540)]
    c = c if n == 0 else [c[k] for k in ((0, 2, 4, 6), (0, 1, 4), (0, 2, 5))[n - 1]]
    coque(p, GENOU, CHEVILLE, -Y, c, "mollet", pans, arete=0.0040, lisse=55)
    q = Piece("soleret", "LeftFoot", 1.0)
    pans = (8, 6, 4, 3)[n]
    # Le long du pied, du talon à la pointe : la place, la demi-largeur, le dessus, le dessous.
    rangs = [(0.078, 0.004, 0.050, 0.030, 0.108), (0.070, 0.030, 0.075, 0.004, 0.108), (0.030, 0.0420, 0.108, 0.000, 0.108), (-0.020, 0.0440, 0.112, 0.000, 0.110), (-0.060, 0.0475, 0.084, 0.000, 0.113), (-0.105, 0.0490, 0.064, 0.000, 0.116), (-0.150, 0.0400, 0.048, 0.000, 0.117), (-0.190, 0.0200, 0.032, 0.002, 0.115), (-0.232, 0.0015, 0.014, 0.010, 0.112)]
    rangs = rangs if n == 0 else [rangs[k] for k in ((0, 1, 3, 5, 6, 8), (1, 3, 5, 8), (1, 3, 8))[n - 1]]
    anneaux, plats = [], []
    for y, l, h, b, x in rangs:
        m, demi = (h + b) / 2, (h - b) / 2
        t = np.arange(pans) * TAU / pans + math.pi / pans * (1 if pans % 2 == 0 else 0)
        co, si = np.cos(t), np.sin(t)
        gros = (np.abs(co) ** 2.6 + np.abs(si) ** 2.6) ** (-1 / 2.6)
        anneaux.append(np.column_stack([x + si * gros * l, np.full(pans, y), m + co * gros * demi]))
        plats.append(np.column_stack([np.append(t, t[0] + TAU) * 0.045, np.full(pans + 1, 0.10 - y)]))
    q.nappe(anneaux, plats, ACIER, "pied", ((0.112, 0.1, 0.045), (0.112, -0.24, 0.02)), True, 55.0, [[0.0]] * len(rangs), dans=[np.column_stack([a[:pans, 0], np.full(pans, y), np.ones(pans)]) for a, (y, *_) in zip(plats, rangs)])
    q.graver = graver_le_soleret
    return [p, q, *eperon(n)]


def eperon(n):
    """Un éperon à molette, au talon."""
    if n > 1:
        return []
    e = Piece("éperon", "LeftFoot", 0.8)
    o = V(0.108, 0.070, 0.062)
    tube(e, [o, o + V(0, 0.028, 0.006), o + V(0, 0.060, -0.006)], [0.0052, 0.0045, 0.0045], 4, LAITON, "branche", bouts=(False, True))
    m = (12, 6)[n]
    c = o + V(0, 0.072, -0.011)
    for s in (1, -1):
        etoile = [c + X * 0.0012 * s + (Y * math.cos(j * TAU / m) + Z * math.sin(j * TAU / m)) * (0.024 if j % 2 == 0 else 0.011) for j in range(m)]
        e.nappe([etoile, [c + X * 0.003 * s] * m], [[(math.cos(j * TAU / m) * 0.024, math.sin(j * TAU / m) * 0.024) for j in range(m + 1)], [(0, 0)] * (m + 1)], LAITON, "molette", ("vers", X * s), True, 20.0)
    return [e]


def bassinet(n):
    """Un bassinet à bec : une timbale qui finit en pointe vers l'arrière, une visière en museau, relevée d'une arête, avec ses vues et ses
    trous ; au bas, les vervelles qui tiennent le camail."""
    p = Piece("bassinet", "Head", 1.15)
    pans, m = ((22, 7), (14, 4), (9, 3), (6, 2))[n]
    a = np.arange(pans) * TAU / pans  # 0 : devant
    haut = (1.4860, 1.5400, 1.6000, 1.6500, 1.7000, 1.7400, 1.7700, 1.7920, 1.8080)
    gros = (1.0150, 1.0350, 1.0250, 0.9850, 0.8900, 0.7350, 0.5300, 0.2950, 0.0)
    bord = 1.4905
    rangs, plats = [], []
    for i in range(m + 1):
        f = i / m
        z = np.full(pans, 1.8080 + (bord - 1.8080) * (0.35 * f + 0.65 * f ** 1.9) if n < 2 else 1.8080 + (bord - 1.8080) * f)
        k = tenues.courbe(haut, gros, z)
        y0 = 0.012 + 0.036 * np.clip((z - 1.62) / 0.19, 0, 1) ** 1.6
        rangs.append(np.column_stack([np.sin(a) * 0.1000 * k, y0 - np.cos(a) * 0.1210 * k, z]))
        l = 0.36 * f
        plats.append([(np.sin(x) * l * 0.6, np.cos(x) * l * 0.6) for x in np.append(a, TAU)])
    p.nappe(rangs, plats, ACIER, "timbale", (0, 0.01, 1.62), True, 55.0, [[0.8]] + [[0.0]] * (m - 1) + [[0.6]], dans=[np.column_stack([r[:, 0], r[:, 1], r[:, 2]]) for r in rangs])
    q = np.array(p.points)
    cachees = [k for k, g in enumerate(p.faces) if q[g][:, 2].max() < 1.668 and (np.abs(np.arctan2(q[g][:, 0], 0.012 - q[g][:, 1])) < 1.45).all()]
    for liste in (p.faces, p.uv, p.ilots, p.matieres, p.lisses):
        liste[:] = [x for k, x in enumerate(liste) if k not in cachees]
    # La visière : elle s'accroche aux tempes, son bec pousse devant le nez.
    cols, m = ((16, 8), (10, 4), (6, 3), (4, 2))[n]
    t = np.radians(np.linspace(-102, 102, cols + 1))
    f = np.linspace(0, 1, m + 1) if n else np.array([0, 0.10, 0.22, 0.34, 0.47, 0.60, 0.74, 0.88, 1.0])
    rangs, plats = [], []
    for x in f:
        ligne, plat = [], []
        for q in t:
            c = abs(q) / math.radians(102)
            z1, z0 = 1.6780 - 0.030 * c ** 2, 1.4980 + 0.036 * c ** 2
            z = z1 + (z0 - z1) * x
            avance = max(0.0, math.cos(q)) ** 2.6
            # Le museau, de profil : le front, la vue, la pointe un peu au-dessous du nez, puis le menton rentré.
            bec = np.interp(x, (0, 0.10, 0.22, 0.34, 0.47, 0.60, 0.74, 0.88, 1.0), (0.004, 0.013, 0.026, 0.055, 0.094, 0.121, 0.098, 0.052, 0.018))
            k = float(tenues.courbe(haut, gros, z))
            rx_, ry_ = 0.1000 * k + 0.0065, 0.1210 * k + 0.0065
            ligne.append(V(math.sin(q) * rx_ * (1 - 0.10 * avance * bec / 0.12), 0.012 - math.cos(q) * ry_ - bec * avance, z - 0.012 * avance * bec / 0.12))
            plat.append((abs(q) * 0.125, x * 0.215))
        rangs.append(ligne)
        plats.append(plat)
    vif = np.zeros((m + 1, cols + 1))
    vif[0], vif[-1], vif[:, 0], vif[:, -1], vif[:, cols // 2] = 1, 1, 1, 1, 0.8
    p.nappe(rangs, plats, ACIER, "visière", ((0, 0.02, 1.4), (0, 0.02, 1.8)), lisse=46.0, vif=vif, dans=[[(u, w, 5.0) for u, w in r] for r in plats])
    if n == 0:
        for s in (1, -1):  # les pivots
            o = V(s * 0.1085, 0.030, 1.632)
            k = 8
            p.nappe([[o + V(s * h, math.cos(j * TAU / k) * r, math.sin(j * TAU / k) * r) for j in range(k)] for r, h in ((0.0140, 0.0), (0.0125, 0.005), (0.0, 0.0075))], [[(math.cos(j * TAU / k) * r, math.sin(j * TAU / k) * r) for j in range(k + 1)] for r in (0.016, 0.0125, 0.0)], LAITON, "pivot", ("vers", X * s), True, 40.0)
    p.graver, p.dorer = graver_le_bassinet, dorer_le_bassinet
    return p


def ceinture_de_plaques(n):
    """La ceinture de chevalier : des plaques carrées de laiton, bas sur les hanches."""
    p = Piece("ceinture", "Hips", 0.95)
    if n == 3:
        return p
    pans = (20, 12, 8)[n]
    profil = tenues.Profil(JUPON)
    a = np.arange(pans) * TAU / pans
    rangs = []
    for dz, sort in ((0.023, 0.001), (0.021, 0.0085), (-0.021, 0.0085), (-0.023, 0.001)) if n == 0 else ((0.022, 0.0085), (-0.022, 0.0085)):
        z = np.full(pans, 0.958 + dz, np.float32)
        l, f, b, y0 = profil.tour(z)
        rangs.append(np.column_stack([np.sin(a) * (l + sort + 0.004), y0 - np.cos(a) * (np.where(np.cos(a) > 0, f, b) + sort + 0.004), z]))
    ligne = np.append(a, TAU) * 0.165
    h = (0, 0.008, 0.050, 0.058) if n == 0 else (0.008, 0.050)
    ligne_pliee = np.abs((ligne + 0.26) % 0.52 - 0.26)  # la feuille se replie : elle est longue et mince
    p.nappe(rangs, [[(l, k) for l in ligne_pliee] for k in h], LAITON, "plaques", ((0, 0, 0.5), (0, 0, 1.5)), True, 50.0, dans=[[(l, k, 0) for l in ligne[:-1]] for k in h])
    p.graver = graver_les_plaques
    return p


def fourreau(n):
    """Le fourreau, au côté gauche, pendu à la ceinture ; l'épée y dort quand la lance travaille."""
    p = Piece("fourreau", "Fourreau", 0.75)
    pans = (6, 4, 4, 3)[n]
    z = [0.0, 0.03, 0.40, 0.72, 0.795]
    r = [0.0290, 0.0290, 0.0260, 0.0215, 0.0070]
    if n:
        z, r = [z[0], z[2], z[4]], [r[0] * (1, 1.2, 1.6)[n - 1], r[2] * (1, 1.2, 1.6)[n - 1], r[4]]
    anneaux = [rond((0, 0, h), Y, X, g, g * 0.40, pans, math.pi / pans) for h, g in zip(z, r)]
    p.gaine(anneaux, z, TAU * 0.022, CUIR, "gaine", ((0, 0, 0), (0, 0, 1)), 60.0)
    if n < 2:
        for bas, haut_, gros in ((0.0, 0.045, 0.0305), (0.715, 0.803, 0.0225)):
            fin = 0.35 if bas > 0.5 else 1.0
            p.gaine([rond((0, 0, h), Y, X, g, g * 0.44, pans, math.pi / pans) for h, g in ((bas, gros), (haut_, gros * fin))], [0, haut_ - bas], TAU * 0.022, LAITON, "garniture", ((0, 0, 0), (0, 0, 1)), 60.0, vif=[[1.0], [1.0]])
    tour, ou = FOURREAU
    return p.placer(tour, ou)


# Au repos, debout : l'entrée du fourreau à la hanche gauche, sa pointe en arrière et au-dehors. Le même repère que l'épée : z le long de la lame.
FOURREAU = couche(allures.PEND, V(0, -0.7, -0.7)), allures.CEINT


def epee(n):
    """Une épée d'armes de 95 cm : pommeau rond, fusée de cuir, quillons droits, lame à gouttière. L'origine est au bout du pommeau."""
    p = Piece("épée", "Arme2", 0.95)
    pans = (6, 4, 4, 3)[n]
    if n < 3:
        k, r = (10, 6, 4)[n], 0.0265
        c = V(0, 0, 0.026)
        for s in (1, -1):
            p.nappe([[c + X * s * h + (Y * math.cos(j * TAU / k) + Z * math.sin(j * TAU / k)) * rr for j in range(k)] for rr, h in ((r, 0.0), (r * 0.94, 0.0075), (0.0, 0.0115))], [[(math.cos(j * TAU / k) * rr, math.sin(j * TAU / k) * rr) for j in range(k + 1)] for rr in (r * 1.2, r * 0.9, 0.0)], LAITON, "pommeau", ("vers", X * s), True, 40.0, vif=[[1.0], [0.6], [0.0]])
        fut(p, [0.046, 0.095, 0.158], [0.0115, 0.0140, 0.0125], pans, CUIR, "fusée", plat=0.85, bouts=(False, False))
        quillon = [(-0.100, 0.0062), (-0.088, 0.0050), (0.0, 0.0085), (0.088, 0.0050), (0.100, 0.0062)] if n == 0 else [(-0.100, 0.0070), (0.100, 0.0070)]
        tube(p, [V(0, y, 0.165 + 0.10 * y * y / 0.1) for y, _ in quillon], [g for _, g in quillon], 4, LAITON, "quillons", vers=(1, 0, 0), lisse=30.0)
    lignes = [(0.170, -0.0245, 0.0245, 0.0042), (0.500, -0.0205, 0.0205, 0.0036), (0.800, -0.0145, 0.0145, 0.0028), (0.905, -0.0090, 0.0090, 0.0020), (0.950, 0.0, 0.0, 0.0)]
    lignes = lignes if n == 0 else [lignes[k] for k in ((0, 2, 3, 4), (0, 2, 4), (0, 4))[n - 1]]
    gros = (1, 1.15, 1.6, 2.2)[n]
    lame(p, [(z if z > 0.2 else (0.170 if n < 3 else 0.02), g * gros, d * gros, e * gros) for z, g, d, e in lignes], "lame", axe_x=Y, axe_y=X)
    p.graver = graver_l_epee
    return p


def lance(n, longue=3.6, rondelle=True):
    """La lance de guerre : un bois qui s'épaissit devant la main, sa rondelle d'acier, un fer long. L'origine est à son talon."""
    p = Piece("lance", "Arme", 0.62)
    pans, gros = (8, 6, 4, 3)[n], (1.0, 1.05, 1.5, 2.3)[n]
    z = [0.0, 0.70, 0.80, 0.98, 1.06, 1.30, longue - 0.30] if n == 0 else [0.0, 0.98, longue - 0.30] if n < 3 else [0.0, longue - 0.30]
    r = np.interp(z, [0.0, 0.70, 0.80, 0.98, 1.06, 1.30, longue - 0.30], [0.0185, 0.0200, 0.0165, 0.0165, 0.0235, 0.0225, 0.0140])
    fut(p, z, r, pans, BOIS, "hampe", pli=0.55, loin=n > 1, bouts=(True, False), gros=gros)
    if n < 3 and rondelle:
        k = (12, 8, 5)[n]
        base = allures.FAUCRE + 0.095
        rangs = [(0.022, base + 0.045), (0.058, base + 0.012), (0.088, base)]
        p.nappe([[V(math.cos(j * TAU / k) * a, math.sin(j * TAU / k) * a, h) for j in range(k)] for a, h in rangs], [[(math.cos(j * TAU / k) * a, math.sin(j * TAU / k) * a) for j in range(k + 1)] for a in (0.022, 0.066, 0.100)], ACIER, "rondelle", (0, 0, base - 0.05), True, 50.0, [[0.0], [0.0], [1.0]])
        p.nappe([[V(math.cos(j * TAU / k) * a, math.sin(j * TAU / k) * a, h) for j in range(k)] for a, h in ((0.022, base + 0.040), (0.088, base - 0.003))], [[(math.cos(j * TAU / k) * a, math.sin(j * TAU / k) * a) for j in range(k + 1)] for a in (0.022, 0.100)], ACIER, "rondelle", (0, 0, base + 0.30), True, 50.0, [[0.0], [1.0]])
    if n < 2:
        fut(p, [longue - 0.330, longue - 0.300, longue - 0.170], [0.0170, 0.0165, 0.0090], pans, ACIER, "douille", bouts=(True, False))
    feuille = [(longue - 0.215, -0.0070, 0.0070, 0.0070), (longue - 0.165, -0.0200, 0.0200, 0.0075), (longue - 0.130, -0.0225, 0.0225, 0.0068), (longue - 0.060, -0.0130, 0.0130, 0.0050), (longue, 0.0, 0.0, 0.0)]
    if n:
        feuille = [feuille[k] for k in ((0, 2, 3, 4), (0, 2, 4), (0, 2, 4))[n - 1]]
        g = (1.1, 1.7, 2.6)[n - 1]
        feuille = [(longue - 0.32 if n > 1 and k == 0 else a, b * g, c * g, d * g) for k, (a, b, c, d) in enumerate(feuille)]
    lame(p, feuille, "fer")
    return p


# ---------- Ce que la peinture grave dans les plates ----------

def graver_des_lames(bords, clou, retrait=0.010):
    """Le bord de chaque lame, à ces longueurs : un filet et une ligne de rivets de part et d'autre."""
    def graver(q):
        u, l = q[:, 0], q[:, 1]
        relief, ombre = np.zeros(len(q), np.float32), np.zeros(len(q), np.float32)
        for b in bords:
            joint = np.exp(-((l - b) / 0.0012) ** 2)
            tete, tour = rivets(u, l - b + retrait, clou, 0.0036)
            relief += 0.0014 * tete - 0.0008 * joint + 0.0006 * marche(b - 0.004, b, l) * marche(b + 0.02, b, l)
            ombre += 0.7 * joint + 0.5 * tour
        return relief, np.clip(ombre, 0, 1)
    return graver


def graver_le_gantelet(q):
    """La manchette a deux filets et une ligne de rivets ; le dos de la main, des nervures qui vont aux jointures."""
    u, l, main = q.T
    tete, tour = rivets(u, l - 0.017, 0.030, 0.0034)
    filet = np.exp(-((l - 0.0085) / 0.0014) ** 2) + np.exp(-((l - 0.026) / 0.0014) ** 2)
    nervure = np.abs(np.sin(math.pi * (u / 0.0275 + 0.5))) ** 0.6
    joint = np.exp(-((l - 0.392) / 0.0014) ** 2)
    manche = 0.0014 * tete - 0.0006 * filet
    return np.where(main > 0.5, 0.0022 * nervure - 0.0010 * joint, manche), np.where(main > 0.5, np.clip(0.65 * (1 - nervure) + 0.6 * joint, 0, 1), np.clip(0.5 * tour + 0.45 * filet, 0, 1))


def graver_le_soleret(q):
    """Les lames du pied se recouvrent, du cou-de-pied à la pointe."""
    y = q[:, 1]
    rang = (0.022 - y) / 0.0245
    dans = rang - np.floor(rang)
    ici = marche(0.030, 0.022, y) * marche(-0.215, -0.195, y)
    joint = np.exp(-((1 - dans) * 0.0245 / 0.0016) ** 2) * ici
    return 0.0016 * dans * ici, 0.8 * joint


def graver_le_bassinet(q):
    """La visière : deux fentes bordées pour les yeux, des trous de souffle, un ourlet ; la timbale : ses vervelles au-dessus du camail."""
    u, w, quoi = q.T
    a_la_visiere = quoi > 4
    # La vue : une fente de part et d'autre du nez.
    fente = np.maximum(np.abs(u - 0.0560) - 0.0360, np.abs(w - 0.0490 + 0.05 * (u - 0.056)) - 0.0034)
    levre = np.exp(-((fente - 0.0035) / 0.0030) ** 2)
    trou = np.full(len(q), 9.0, np.float32)
    for k, (a, b) in enumerate([(0.030 + 0.0135 * i + 0.0067 * (j % 2), 0.108 + 0.0135 * j) for j in range(4) for i in range(4)]):
        trou = np.minimum(trou, np.hypot(u - a, w - b) - 0.0026)
    bouche = np.maximum(np.abs(u - 0.040) - 0.026, np.abs(w - 0.0905) - 0.0020)
    ouvert = np.clip(marche(0.0004, -0.0004, fente) + marche(0.0004, -0.0004, trou) + marche(0.0004, -0.0004, bouche), 0, 1)
    ourlet = np.exp(-((w - 0.0050) / 0.0030) ** 2) + np.exp(-((w - 0.2100) / 0.0030) ** 2) + np.exp(-((np.abs(u) - 0.2180) / 0.0030) ** 2)
    relief = 0.0024 * levre + 0.0014 * ourlet - 0.0016 * ouvert
    # La timbale, en place : une lanière et ses vervelles au bas.
    z = quoi
    a = np.arctan2(u, -(w - 0.012))
    derriere = np.abs(a) > 1.45
    tete, tour = rivets(a * 0.108, z - 1.5010, 0.0235, 0.0040)
    laniere = np.exp(-((z - 1.5010) / 0.0060) ** 4)
    crete = np.exp(-(u / 0.0045) ** 2) * (z > 1.55)
    return np.where(a_la_visiere, relief, derriere * (0.0024 * tete + 0.0008 * laniere) + 0.0014 * crete), np.where(a_la_visiere, np.clip(1.5 * ouvert + 0.25 * np.exp(-((fente - 0.001) / 0.002) ** 2), 0, 1.4), derriere * 0.5 * tour)


def dorer_le_bassinet(q):
    """Où ces vervelles sont de laiton."""
    u, w, z = q.T
    a = np.arctan2(u, -(w - 0.012))
    return (z < 4) & (np.abs(a) > 1.45) & (rivets(a * 0.108, z - 1.5010, 0.0235, 0.0040)[0] > 0)


def graver_les_plaques(q):
    """Des plaques carrées, une rose repoussée au milieu de chacune, un vide sombre entre deux."""
    u, h, _ = q.T
    pas = 0.0518
    d = (u / pas - np.floor(u / pas) - 0.5) * pas
    y = h - 0.029
    bord = np.maximum(np.abs(d), np.abs(y)) - 0.0205
    r, t = np.hypot(d, y), np.arctan2(y, d)
    rose = np.clip(1 - (r / (0.0125 + 0.0025 * np.cos(4 * t))) ** 2, 0, 1) ** 0.5
    cadre = np.exp(-((bord + 0.0030) / 0.0016) ** 2)
    vide = marche(-0.0005, 0.0008, bord)
    return 0.0022 * rose + 0.0012 * cadre - 0.0030 * vide, np.clip(0.95 * vide + 0.35 * np.exp(-((r - 0.0150) / 0.0020) ** 2), 0, 1)


def graver_l_epee(q):
    """La gouttière de la lame, le fil de laiton de la fusée."""
    x, y, z = q.T
    goutte = np.exp(-(y / 0.0045) ** 2) * marche(0.62, 0.55, z) * (z > 0.18)
    tors = np.where((z > 0.045) & (z < 0.158), np.sin((z * 520 + np.arctan2(y, x) * 1.0)), 0)
    return -0.0009 * goutte + 0.0005 * tors, 0.30 * goutte + 0.35 * np.clip(-tors, 0, 1)


# ---------- L'étoffe, les mailles et les gants d'un homme d'armes ----------

# Le tour du jupon : la poitrine bombée du plastron qu'il recouvre, la taille prise, les pans courts. Hauteur, demi-largeur, devant, derrière, milieu.
JUPON = [(0.60, .222, .186, .190, .006), (0.72, .214, .176, .182, .006), (0.80, .204, .164, .172, .006), (0.90, .186, .144, .154, .006), (0.96, .174, .131, .141, .006), (1.03, .155, .119, .126, .006), (1.08, .154, .122, .125, .006), (1.14, .169, .148, .131, .007),
         (1.20, .187, .170, .140, .008), (1.27, .197, .176, .147, .010), (1.33, .193, .159, .148, .012), (1.38, .168, .122, .132, .014), (1.43, .112, .088, .104, .016), (1.47, .084, .078, .088, .015), (1.56, .075, .072, .080, .012)]
CAMAIL = [(1.28, .195, .165, .140, .014), (1.34, .188, .160, .145, .014), (1.38, .170, .146, .146, .014), (1.42, .144, .131, .138, .014), (1.46, .122, .124, .129, .013), (1.50, .106, .121, .121, .012), (1.56, .097, .116, .113, .012)]


class Gendarme(tenues.Soldat):
    """Ce qu'un homme d'armes a de souple : son jupon à la livrée, son camail, les mailles entre ses plates, ses gants."""

    MANCHES, JAMBES = (0.060, 0.050, 0.0455, 0.0430, 0.0310), (0.080, 0.058, 0.050, 0.036)  # le rayon des mailles sous les plates

    def __init__(self, fiche):
        super().__init__({"chaperon": None, "barbe": False, "jugulaire": False, "ceinture": False, "bourse": False, "ourlet_m": 0.80, **fiche})
        self.tronc, self.cou = tenues.Profil(JUPON), tenues.Profil(CAMAIL)
        self.pour_les_os = False
        self.sans_manches, self.libre = (LIVREE, SECONDE, LAITON), (0.13, 0.21)  # le jupon, que les bras ne tirent pas

    def couches(self, c, fin):
        habit, bord, boutons = self.jupon(c, fin)
        mailles = np.minimum(self.camail(c, habit, fin), self.manches_de_mailles(c, fin))
        gants, dos = self.gants(c, fin)
        jambes = self.jambes_de_mailles(c, fin)
        if self.pour_les_os:  # la mère range les os d'après ses matières à elle : une main est de peau, une jambe de chausses
            return {LIVREE: habit, MAILLES: mailles, PEAU: gants, CHAUSSES: jambes}
        return {LIVREE: np.maximum(habit, bord), SECONDE: np.maximum(habit, -bord), MAILLES: np.minimum(mailles, jambes), ACIER: np.maximum(gants, -dos), CUIR: np.maximum(gants, dos), LAITON: boutons}

    def poids(self, points):
        self.pour_les_os = True
        try:
            os_, part, _ = super().poids(points)
        finally:
            self.pour_les_os = False
        return os_, part, self.champ(points, False)[1]

    # ---------- Le jupon ----------

    def jupon(self, c, fin):
        """Un jupon ajusté sur le plastron, sans manches, piqué de haut en bas, fendu devant et derrière pour monter ; son ourlet est
        découpé et bordé. Rend sa distance, celle de sa bordure et celle de ses boutons."""
        x, y, z, s = c.x, c.y, c.z, c.s
        tronc, angle = self.tronc(x, y, z)
        tombe = marche(1.00, 0.76, z)
        tordu = angle + 0.10 * bruit(np.column_stack([np.sin(angle), np.cos(angle), z * 0.7]), 1.4, 1)
        tronc = tronc + tombe * 0.011 * np.sin(tordu * 8 + 0.6)
        # La taille est lacée serré : l'étoffe y fait de courts plis de biais.
        serre = np.exp(-((z - 1.055) / 0.050) ** 2)
        tronc = tronc + 0.0045 * serre * np.sin(z * 150 + 5 * angle + 3 * bruit(c.p, 7, 0)) + 0.0035 * bruit(c.p, (7, 7, 9), 3)
        epaules = boudin(s, (0.035, 0.020, 1.424), (0.138, 0.014, 1.372), 0.050, 0.060)
        haut = fondre(tronc, epaules, 0.045)
        haut = np.maximum(haut, (s - EPAULE) @ DEHORS_DU_BRAS.astype(np.float32) * 0.9 - 0.012)  # l'emmanchure
        dents = np.abs(((angle * 13 / math.pi) % 1) - 0.5) * 2
        bas = self.ourlet + 0.020 * (dents - 0.5)
        haut = np.maximum(haut, np.maximum((bas - z) * 0.95, z - 1.462))
        t = np.clip((0.925 - z) / (0.925 - self.ourlet), 0, 1.3)
        fente = np.where(z < 0.94, np.abs(x) - (0.004 + 0.050 * t ** 1.3), 9)
        creux = np.maximum(tronc + 0.018, z - 0.915)
        haut = haut if self.plein else ouvrir(ouvrir(haut, creux, 0.005), np.maximum(fente, z - 0.925), 0.006)
        bord = np.maximum(bas + 0.030 - z, np.where(fente < 8, 0.022 - fente, -9))
        k = np.round((z - 1.075) / 0.036)
        bouton = np.where((k >= 0) & (k <= 9) & (y < 0), boule(np.column_stack([x, np.zeros(len(x)), z - 1.075 - 0.036 * k]).astype(np.float32), (0, 0, 0), 0.0072), 9)
        boutons = np.maximum(haut - 0.0060, bouton)
        if fin:
            dehors = marche(-0.012, -0.004, tronc)
            bandes = 1 - tenues.vagues(angle * 34 / (2 * math.pi))
            d = haut + (0.0042 * bandes * marche(1.44, 1.40, z) * marche(0.0, 0.03, z - bas) + 0.0014 * bruit(c.p, 38, 0)) * dehors + 0.0008 * bruit(c.p, 80, 1)
            d = d + 0.0022 * np.exp(-((z - bas - 0.030) / 0.0020) ** 2) + 0.003 * np.exp(-((x + 0.013) / 0.003) ** 2) * (y < 0) * (z > 0.95) * (z < 1.44)
            return d, bord, boutons
        return haut, bord, boutons

    def camail(self, c, habit, fin):
        """Un rideau de mailles, pendu au bas du bassinet, qui s'étale sur les épaules."""
        x, y, z = c.x, c.y, c.z
        cone, angle = self.cou(x, y, z)
        d = fondre(cone, habit - 0.0105, 0.040)
        loin = np.linalg.norm((c.p - v(0, 0.012, 1.470)) / v(0.262, 0.225, 0.200), axis=1)
        d = d + 0.0040 * marche(0.55, 0.95, loin) * np.sin(angle * 9 + 0.4 + 1.5 * bruit(c.p, 5, 1)) + 0.0025 * bruit(c.p, (9, 9, 14), 2)
        return np.maximum(np.maximum(d, (loin - 1.0 - 0.010 * np.sin(angle * 9)) * 0.22), z - 1.552)

    def manches_de_mailles(self, c, fin):
        return self.manche(c, self.MANCHES, fin, 0.0)

    def jambes_de_mailles(self, c, fin):
        a, b, e, f = self.JAMBES
        s = c.s
        d = fondre(boudin(s, HANCHE, GENOU, a, b), boudin(s, GENOU, CHEVILLE, e, f), 0.03)
        d = fondre(d, boule(s, (0, 0.004, 0.885), (0.140, 0.108, 0.085)), 0.04)
        return d + 0.0030 * bruit(c.p, (10, 10, 16), 2)

    def gants(self, c, fin):
        """Les poings fermés, tôle dessus, cuir dessous."""
        s = c.s
        d = self.mains(c) - 0.0022
        dos = -((s - tenues.MANCHE) @ DOS.astype(np.float32) + 0.0075)
        if fin:
            le_long_ = (s - POIGNET) @ DOIGTS
            d = d + 0.0010 * (1 - tenues.vagues(le_long_ / 0.0125)) * (dos < 0) * marche(0.075, 0.085, le_long_)
        return d, dos

    def a_garder(self, q, matiere):
        """Où sa peau garde ses triangles quand on l'allège : les mains, et les bords découpés de l'étoffe."""
        return np.where(np.isin(matiere, (ACIER, CUIR)), 0.8, np.where(matiere == SECONDE, 0.55, np.where(matiere == LAITON, 0.4, 0.0)))

    def invisible(self, q):
        """Le haut du camail, qui est dans le bassinet, et le poignet, dans sa manchette."""
        au_poignet = q - POIGNET
        return (q[:, 2] > 1.530) | (np.abs(au_poignet @ DOIGTS + 0.045) < 0.066) & (np.linalg.norm(np.cross(au_poignet, DOIGTS), axis=1) < 0.07)

    # ---------- Ce que la peinture demande ----------

    def creux(self, c, qui):
        """Le fond des piqûres du jupon."""
        r = np.zeros(len(qui), np.float32)
        la = np.isin(qui, (LIVREE, SECONDE))
        if la.any():
            q = tenues.Points(c.p[la])
            _, angle = self.tronc(q.x, q.y, q.z)
            r[la] = (1 - tenues.vagues(angle * 34 / (2 * math.pi))) ** 2 * marche(1.44, 1.40, q.z) * marche(self.ourlet, self.ourlet + 0.05, q.z)
        return r

    def plan_des_mailles(self, c):
        t, _, tourne = self.repere_du_bras(c)
        cone, angle = self.cou(c.x, c.y, c.z)
        s = c.s
        au_bras = np.minimum(tenues.le_long(s, EPAULE, COUDE)[1], tenues.le_long(s, COUDE, POIGNET)[1]) - 0.055 < np.minimum(cone, self.tronc(c.x, c.y, c.z)[0])
        jambe = c.z < 0.86
        # Sur le rond de l'épaule, au-dessus du haut du bras, un rang suit l'autre le long du méridien.
        haut = (s - EPAULE) @ BRAS
        t = t - 0.068 * np.arctan2(np.maximum(-haut, 0), np.linalg.norm(s - EPAULE - haut[:, None] * BRAS, axis=1) + 1e-6) * (t < 0.01)
        # Sur le camail un rang d'anneaux fait le tour du cou, et chacun compte plus de mailles à mesure qu'il descend.
        loin = np.hypot(c.x, c.y - 0.012)
        chute = -np.hypot(np.maximum(loin - 0.10, 0), np.maximum(1.50 - c.z, 0)) + np.maximum(c.z - 1.50, 0)
        r = np.column_stack([angle * np.clip(loin, 0.08, 0.30), chute])
        r = np.where(au_bras[:, None], np.column_stack([tourne * 0.050, -t]), r)
        return np.where(jambe[:, None], np.column_stack([np.arctan2(s[:, 0] - 0.10, -s[:, 1]) * 0.075, c.z]), r).astype(np.float32)


# Le surcot d'un sergent : ample sur ses mailles, pris dans la ceinture, ses pans longs. Hauteur, demi-largeur, devant, derrière, milieu.
SURCOT = [(0.50, .246, .208, .204, .008), (0.62, .241, .202, .199, .008), (0.74, .230, .190, .192, .007), (0.84, .217, .175, .184, .006), (0.92, .203, .162, .172, .006), (0.99, .187, .149, .153, .006), (1.030, .171, .136, .134, .006), (1.060, .171, .136, .133, .006),
          (1.10, .189, .153, .140, .006), (1.17, .200, .159, .145, .008), (1.25, .206, .157, .152, .010), (1.32, .201, .145, .152, .012), (1.38, .172, .117, .134, .014), (1.43, .112, .088, .104, .016), (1.47, .084, .078, .088, .015), (1.56, .075, .072, .080, .012)]
COIFFE = [(1.28, .195, .163, .140, .014), (1.34, .187, .154, .145, .014), (1.38, .166, .134, .144, .014), (1.42, .133, .113, .131, .014), (1.46, .104, .099, .113, .013), (1.50, .087, .094, .101, .012), (1.56, .083, .094, .100, .012)]


class Sergent(Gendarme):
    """Ce qu'un cavalier léger a de souple : un haubergeon, dessus un surcot ceint à la livrée, une coiffe de mailles autour du visage, des gants à
    manchette, des chausses et de hautes bottes."""

    MANCHES = (0.070, 0.062, 0.056, 0.048, 0.0375)
    CEINT = 1.045  # à quelle hauteur il est ceint

    def __init__(self, fiche):
        super().__init__({"ourlet_m": 0.735, "bottes_m": 0.42, **fiche})
        self.tronc, self.cou = tenues.Profil(SURCOT), tenues.Profil(COIFFE)
        self.bas_des_mailles = self.ourlet - 0.070
        self.sans_manches, self.libre = (LIVREE, SECONDE, LAITON, CUIR), (0.080, 0.135)

    def couches(self, c, fin):
        habit, bord, ourlet, tronc = self.surcot(c, fin)
        coiffe, visage = self.coiffe(c, habit)
        manches = self.manches_de_mailles(c, fin)
        au_flanc, au_bras = self.jour(c, habit, manches)
        habit, manches = np.maximum(habit, au_flanc), np.maximum(manches, au_bras)
        if self.flanc is not None:  # l'ourlet des mailles pend des hanches, si près qu'en soit une main
            self.flanc = self.flanc | (ourlet < manches)
        mailles = np.minimum(np.minimum(coiffe, ourlet), manches)
        gants, cuir, boucle = self.gants(c, fin), *self.ceinturon(c, tronc, fin)
        jambes, bottes = np.maximum(self.chausses(c, fin), float(self.fiche["bottes_m"]) - 0.030 - c.z), self.bottines(c, fin)
        if self.pour_les_os:
            return {LIVREE: habit, MAILLES: mailles, PEAU: np.minimum(gants, visage), CHAUSSES: np.minimum(jambes, bottes), CUIR: cuir, LAITON: boucle}
        cuirs = np.minimum(np.minimum(gants, bottes), np.minimum(cuir, self.jugulaire(c, coiffe)))
        return {LIVREE: np.maximum(habit, bord), SECONDE: np.maximum(habit, -bord), MAILLES: mailles, PEAU: visage, CUIR: cuirs, CHAUSSES: jambes, LAITON: boucle}

    def manches_de_mailles(self, c, fin):
        """Elles finissent dans la manchette des gants."""
        return self.manche(c, self.MANCHES, fin, 0.045)

    def jour(self, c, tronc, manche):
        """Le vide entre son flanc et sa manche, deux centimètres au lieu d'un : la peinture ne prend jamais l'un pour l'autre."""
        return tuple(d + 0.006 for d in super().jour(c, tronc, manche))

    def surcot(self, c, fin):
        """Un surcot de drap sans manches, froncé par sa ceinture, bordé, fendu devant et derrière pour monter ; l'ourlet des mailles en dépasse.
        Rend sa distance, celle de sa bordure, celle de cet ourlet et le tour du corps."""
        x, y, z, s = c.x, c.y, c.z, c.s
        tronc, angle = self.tronc(x, y, z)
        tordu = angle + 0.16 * bruit(np.column_stack([np.sin(angle), np.cos(angle), z * 0.7]), 1.4, 1)
        tronc = tronc + marche(1.02, 0.74, z) * (0.0115 * np.sin(tordu * 7 + 0.9) + 0.0070 * np.sin(tordu * 12 + 2.2 + z * 2))
        ecart = np.abs(z - self.CEINT)
        serre = np.exp(-(np.maximum(ecart - 0.016, 0) / 0.080) ** 1.3) * marche(0.010, 0.020, ecart)
        tronc = tronc + 0.0100 * serre * (np.abs(np.sin(tordu * 8 + 1.6 * bruit(c.p, 6, 0))) - 0.45) + 0.0075 * bruit(c.p, (7, 7, 12), 3) * marche(1.02, 1.14, z)
        emmanchure = (s - EPAULE) @ DEHORS_DU_BRAS.astype(np.float32) * 0.9 - 0.004
        haut = np.maximum(np.maximum(fondre(tronc, boudin(s, (0.035, 0.020, 1.424), (0.146, 0.014, 1.372), 0.052, 0.064), 0.045), emmanchure), z - 1.462)
        bas = self.ourlet + 0.007 * np.sin(tordu * 3 + 1.1) + 0.004 * np.sin(tordu * 7)
        t = np.clip((0.925 - z) / (0.925 - self.ourlet), 0, 1.4)
        fente = np.where(z < 0.94, np.abs(x) - (0.004 + 0.045 * t ** 1.3), 9)
        creux = np.maximum(tronc + 0.020, z - 0.905)

        def fendre(d):
            return d if self.plein else ouvrir(ouvrir(d, creux, 0.005), np.maximum(fente, z - 0.925), 0.006)
        habit = fendre(np.maximum(haut, (bas - z) * 0.95))
        ourlet = fendre(np.maximum(np.maximum(tronc + 0.0080, (self.bas_des_mailles + 0.006 * np.sin(tordu * 4) - z) * 0.95), z - 0.86))
        bord = np.maximum(np.maximum(bas + 0.026 - z, np.where(fente < 8, 0.018 - fente, -9)), np.where(z > 1.15, emmanchure + 0.018, -9))
        if fin:
            dehors = marche(-0.012, -0.004, tronc)
            habit = habit + (0.0016 * bruit(c.p, 34, 0) + 0.0009 * bruit(c.p, 78, 1) + 0.0016 * np.exp(-(bord / 0.0020) ** 2)) * dehors
        return habit, bord, ourlet, tronc

    def coiffe(self, c, habit):
        """La coiffe serre le crâne et le menton, laisse le visage, et s'étale sur les épaules. Rend sa distance et celle du visage dedans."""
        x, y, z, s = c.x, c.y, c.z, c.s
        cone, angle = self.cou(x, y, z)
        loin = np.linalg.norm((c.p - v(0, 0.012, 1.470)) / v(0.250, 0.215, 0.195), axis=1)
        d = np.maximum(fondre(cone, habit - 0.0105, 0.040), z - 1.54)
        d = d + 0.0045 * marche(0.50, 0.95, loin) * np.sin(angle * 8 + 0.4 + 1.5 * bruit(c.p, 5, 1)) + 0.0030 * bruit(c.p, (9, 9, 14), 2)
        tete = fondre(boule(s, (0, 0.014, 1.614), (0.0855, 0.1040, 0.1010)), boudin(s, (0, -0.036, 1.535), (0, -0.050, 1.512), 0.052, 0.046), 0.035)
        d = np.maximum(fondre(d, tete, 0.035), (loin - 1.0 - 0.010 * np.sin(angle * 8)) * 0.22)
        ouvert = boule(s, (0, -0.128, 1.586), (0.0600, 0.095, 0.0730))
        return ouvrir(d, ouvert, 0.005), np.maximum(self.visage(c), np.minimum(d + 0.004, ouvert))

    def gants(self, c, fin):
        """Des gants de cuir, leur manchette évasée par-dessus les mailles."""
        s = c.s
        t = (s - POIGNET) @ AVANT_BRAS
        axe = np.linalg.norm(s - POIGNET - t[:, None] * AVANT_BRAS, axis=1)
        manchette = np.maximum(axe - np.interp(t, (-0.105, -0.085, -0.020, 0.010), (0.0640, 0.0600, 0.0465, 0.0370)).astype(np.float32), np.abs(t + 0.046) - 0.057)
        d = fondre(self.mains(c) - 0.0022, manchette, 0.012)
        return d + 0.0012 * bruit(c.p, 46, 0) if fin else d

    def ceinturon(self, c, tronc, fin):
        """Sa ceinture de cuir, et sa boucle."""
        x, y, z = c.x, c.y, c.z
        cuir = np.maximum(np.maximum(tronc - 0.0085, -(tronc + 0.004)), np.abs(z - self.CEINT) - 0.0185)
        if fin:
            cuir = cuir + 0.0012 * np.exp(-((np.abs(z - self.CEINT) - 0.0145) / 0.0016) ** 2)
        cadre = np.maximum(np.abs(x), np.abs(z - self.CEINT)) - 0.0225
        return cuir, np.where(y < 0, np.maximum(np.abs(cadre) - 0.0040, np.abs(tronc - 0.0090) - 0.0050), 9)

    # ---------- Ce que la peinture demande ----------

    def creux(self, c, qui):
        return np.zeros(len(qui), np.float32)

    def plan_des_mailles(self, c):
        bas = np.column_stack([np.arctan2(c.x, -c.y) * 0.21, c.z])
        return np.where((c.z < 0.90)[:, None], bas, super().plan_des_mailles(c)).astype(np.float32)

    def a_garder(self, q, matiere):
        main = np.linalg.norm(np.abs(q) * (1, 0, 0) + q * (0, 1, 1) - POIGNET - DOIGTS * 0.05, axis=1) < 0.095
        return np.select([main, (matiere == PEAU) & (q[:, 2] > 1.45), (matiere == CUIR) & (q[:, 2] > 1.45), np.isin(matiere, (SECONDE, LAITON))], [0.75, 0.85, 0.45, 0.35], 0.0)

    def invisible(self, q):
        """Ce que nul ne voit : le haut de la coiffe, dans le chapel ; le dedans des pans, plus haut que leur ourlet."""
        c = tenues.Points(q.astype(np.float32))
        return (q[:, 2] > 1.665) | (self.tronc(c.x, c.y, c.z)[0] < -0.013) & (q[:, 2] > self.bas_des_mailles + 0.060) & (q[:, 2] < 0.93)


# ---------- Un cavalier entier ----------

OFF = V(0.0, 0.0, 0.62)  # au repos, l'homme est debout au milieu de son cheval, ses pieds à cette hauteur
TENUS = ("Arme", "Arme2", "Ecu")

def fiches():
    """Celles des cavaliers dans `soldats.json`, chacune sur le fond commun à tous les soldats. `barde` : une housse au cheval et des plates à
    l'homme ; `robe` : la couleur propre du cheval, sans laquelle c'est le jeu qui la teint."""
    r = soldats.recette()
    return {f["id"]: {**r["commun"], **f} for f in r["cavaliers"]}


FICHES = fiches()


class Pan:
    """La jupe de la housse, et les os qui la mènent : de chaque côté, sept colonnes d'une fente à l'autre, sur deux rangs."""

    HAUT, BAS = 0.85, 0.585  # à quelle hauteur est chaque rang
    COLONNES = 7

    def __init__(self, housse):
        self.housse = housse
        self.u = np.linspace(0.02, Housse.LONG - 0.02, self.COLONNES)
        self.noms = [f"Drap{k}{r}{c}" for c in "GD" for k in range(self.COLONNES) for r in "ab"]
        ou = self.place(np.repeat(self.u, 2), np.tile([self.HAUT, self.BAS], self.COLONNES))
        self.repos = {nom: q * (V(1, 1, 1) if nom[-1] == "G" else V(-1, 1, 1)) for nom, q in zip(self.noms, np.concatenate([ou, ou]))}

    def place(self, u, z):
        """Un point de la jupe sans ses plis, du côté gauche : `u`, le long du tour, `z`, sa hauteur."""
        h, u = Housse, np.asarray(u, float)
        quart, cote = h.ROND * math.pi / 2, h.ARRIERE - h.AVANT
        a, b = u / h.ROND, (u - quart - cote) / h.ROND
        devant, derriere = u < quart, u > quart + cote
        vers = np.stack([np.where(devant, np.sin(a), np.where(derriere, np.cos(b), 1.0)), np.where(devant, -np.cos(a), np.where(derriere, np.sin(b), 0.0)), u * 0], 1)
        centre = np.stack([u * 0, np.where(devant, h.AVANT, np.where(derriere, h.ARRIERE, h.AVANT + u - quart)), np.asarray(z, float) + u * 0], 1)
        return centre + vers * rayon_du_champ(lambda p: self.housse.etoffe(p, False, False), centre, vers, 0.75)[:, None]

    def parts(self, p):
        """Les quatre os d'étoffe de chaque point, dans l'ordre de `noms`, et leur part : deux colonnes, deux rangs."""
        p = np.asarray(p, float)
        k = np.interp(Housse.tour(p), self.u, np.arange(self.COLONNES))
        i = np.minimum(k.astype(int), self.COLONNES - 2)
        c, r = k - i, np.clip((self.HAUT - p[:, 2]) / (self.HAUT - self.BAS), 0, 1)
        debut = np.where(p[:, 0] >= 0, 0, 2 * self.COLONNES)
        rangs = np.stack([debut + 2 * i, debut + 2 * i + 2, debut + 2 * i + 1, debut + 2 * i + 3], 1)
        return rangs, np.stack([(1 - c) * (1 - r), c * (1 - r), (1 - c) * r, c * r], 1)


class Cavalier:
    """Un homme et son cheval d'après leur fiche : leurs champs, leurs os, ce qu'ils portent de dur."""

    def __init__(self, fiche):
        self.fiche = fiche
        self.ch = Cheval()
        self.housse = Housse(self.ch) if fiche["barde"] else None
        self.plates = fiche["barde"]  # un cheval bardé porte un homme en plates
        self.homme = Gendarme(fiche) if self.plates else Sergent(fiche)
        self.nu = lambda p: np.minimum(*self.ch.nu(p))
        self.dessus = (lambda p: np.minimum(self.nu(p), self.housse.etoffe(p, False))) if self.housse else (lambda p: self.nu(p) - Tapis.EPAIS * Tapis.couvre(p))
        self.harnais = Harnais(self.ch, self.dessus, fiche["barde"])
        self.noms = list(tenues.OS) + list(TENUS) + allures.OS_DU_CHEVAL + list(allures.OBJETS)
        self.tetes = self.homme.tetes()
        self.repos = {o: t + OFF for o, t in zip(tenues.OS, self.tetes)} | {o: armes.AU_REPOS[o] + OFF for o in TENUS} | allures.REPOS | allures.OBJETS_AU_REPOS
        self.echelle = self.tetes[0][2] / tenues.R["Hips"][2]
        self.repos["Fourreau"] = FOURREAU[1] * self.echelle + OFF
        self.pan = None
        if self.housse:
            self.pan = Pan(self.housse)
            self.noms += self.pan.noms
            self.repos |= self.pan.repos
        self.rang = {o: k for k, o in enumerate(self.noms)}
        self.reflets = np.array([self.rang[autre_cote(o)] for o in self.noms])
        self._chair = None
        # L'épée dans son fourreau : sa garde bute sur l'entrée.
        tour, ou = FOURREAU
        self.au_fourreau = tour, (ou - tour @ V(0, 0, 0.172)) * self.echelle + OFF

    # ---------- Les os de chaque point ----------

    def chair(self, p):
        """La part de chaque os en des points de la peau du cheval : lue sur une peau dense, dont les parts ont coulé d'un sommet à l'autre."""
        if self._chair is None:
            P, F = tendre(self.nu, (-0.42, -1.50, -0.03), (0.42, 0.95, 2.10), 0.012)
            W = adoucir(poids_du_cheval(self.ch, P), F, marche(0.66, 0.98, P[:, 2]), 90)
            arbre = KDTree(len(P))
            for k, q in enumerate(P):
                arbre.insert(q, k)
            arbre.balance()
            self._chair = arbre, W
        arbre, W = self._chair
        r = np.zeros((len(p), len(self.noms)), np.float32)
        debut = self.rang["Croupe"]
        for i, q in enumerate(np.asarray(p, float)):
            pres = arbre.find_n(q, 4)
            c = np.array([1 / (d + 0.002) ** 2 for _, _, d in pres])
            r[i, debut:debut + W.shape[1]] = (W[[k for _, k, _ in pres]] * (c / c.sum())[:, None]).sum(0)
        return r

    def etoffe(self, p):
        """La part de chaque os en des points de la housse : en haut la peau l'emmène ; elle la lâche peu à peu, et ses propres os la mènent."""
        p = np.asarray(p, float)
        z = p[:, 2]
        libre = marche(Housse.PORTE, self.pan.HAUT, z)
        w = self.chair(np.where(z[:, None] < Housse.PORTE, np.column_stack([p[:, :2], np.full(len(p), Housse.PORTE)]), p))
        # L'étoffe glisse sur la peau : une jambe ne l'emmène qu'à demi, et le reste du corps y tient en un seul os, pour que d'un pli à
        # l'autre nul ne la tire d'un coup.
        bas, tronc = marche(1.36, Housse.PORTE, z), [self.rang[o] for o in ("Cou", "Dos", "Croupe")]
        for nom, sien in (("Epaule", "Dos"), ("Cuisse", "Croupe")):
            jambe = np.zeros(len(p), np.float32)
            for k in (self.rang[nom + "G"], self.rang[nom + "D"]):
                w[:, self.rang[sien]] += 0.5 * bas * w[:, k]
                w[:, k] *= 1 - 0.5 * bas
                jambe += w[:, k]
            seul = bas * marche(0.0, 0.10, jambe)
            for k in tronc:
                if k != self.rang[sien]:
                    w[:, self.rang[sien]] += seul * w[:, k]
                    w[:, k] *= 1 - seul
        # Deux os de peau seulement là où deux os d'étoffe viennent s'y joindre.
        troisieme = np.sort(w, 1)[:, -3][:, None]
        w = np.maximum(w - troisieme * marche(1.20, Housse.PORTE, z)[:, None], 0)
        w /= np.maximum(w.sum(1, keepdims=True), 1e-9)
        w *= (1 - libre)[:, None]
        rangs, parts = self.pan.parts(p)
        for k in range(4):
            np.add.at(w, (np.arange(len(p)), rangs[:, k] + self.rang[self.pan.noms[0]]), parts[:, k] * libre)
        return w

    def dessus_(self, p):
        """Les os d'un point du cheval ou de la housse, selon lequel des deux est là."""
        if self.housse is None:
            return self.chair(p)
        q = np.asarray(p, np.float32)
        sur = (self.housse.coupe(q) < 0.05) & (self.housse.etoffe(q, False) < self.nu(q) + 0.02)
        return np.where(sur[:, None], self.etoffe(p), self.chair(p))

    def queue(self, p):
        """La queue : son tronçon tient à la croupe, ses crins suivent ses trois os."""
        w = np.zeros((len(p), len(self.noms)), np.float32)
        q = np.asarray(p, np.float32)
        parts = part_le_long(q, ("Croupe", "Queue", "Queue1", "Queue2"), (0.06, 0.10, 0.16))
        for o, c in zip(("Croupe", "Queue", "Queue1", "Queue2"), parts):
            w[:, self.rang[o]] = c
        return w

    def homme_(self, p):
        """Les os de l'homme, en des points de son corps au repos."""
        rangs, parts, _ = self.homme.poids(np.asarray(p) - OFF)
        w = np.zeros((len(p), len(self.noms)), np.float32)
        for k in range(4):
            np.add.at(w, (np.arange(len(p)), rangs[:, k]), parts[:, k])
        return w

    def quatre(self, w, milieu=None):
        """Les quatre os qui comptent le plus et leur part. Aux points du `milieu`, où deux moitiés se touchent, chaque os vient avec celui qui lui
        répond : les deux moitiés y bougent ensemble."""
        w = np.array(w, np.float32)
        if milieu is None or not milieu.any():
            return quatre(w)
        w[milieu] = (w[milieu] + w[milieu][:, self.reflets]) / 2
        rangs, parts = quatre(w)
        for i in np.flatnonzero(milieu):
            pris = []
            for k in np.argsort(-w[i], kind="stable"):
                if w[i, k] <= 1e-6 or len(pris) == 4:
                    break
                a_deux = {int(k), int(self.reflets[k])}
                if k not in pris and len(pris) + len(a_deux) <= 4:
                    pris += sorted(a_deux)
            c = w[i, pris]
            rangs[i], parts[i] = (pris + [pris[0]] * 4)[:4], 0
            parts[i, :len(pris)] = c / c.sum()
        return rangs, parts

    def souple(self, p):
        """Les os de points posés sur le cheval ou sur sa housse, et leur part."""
        rangs, parts = quatre(self.etoffe(p) if self.housse else self.chair(p))
        return [[(self.noms[k], float(c)) for k, c in zip(a, b) if c > 0.004] for a, b in zip(rangs, parts)]

    def pieces(self, n):
        """Tout ce qui est dur, à ce niveau de détail, chaque pièce à sa place au repos."""
        def liste(q):
            return [x for x in (q if isinstance(q, list) else [q]) if x.faces]
        seules, par_deux = ((bassinet, ceinture_de_plaques, fourreau), (spalliere, brassard, gantelet, cuissard, jambiere)) if self.plates else ((armes.chapel, fourreau), (eperon,))
        homme = [q for f in seules for q in liste(f(n))]
        for f in par_deux:
            for q in liste(f(n)):
                homme += [q, miroir(q)]
        k = self.echelle
        homme = [q.placer(np.eye(3) * k, OFF) for q in homme]
        tenus = [lance(n, self.fiche["lance_m"], self.plates).placer(np.eye(3), self.repos["Arme"]), epee(n).placer(np.eye(3), self.repos["Arme2"]), armes.ecu(n, 0.48, 0.58, 0.60, allures.HAUT_DE_L_ECU).placer(np.eye(3), self.repos["Ecu"])]
        h = self.harnais
        etrier = h.etrier(n)
        cheval = liste(h.selle(n)) + liste(etrier) + liste(miroir(etrier)) + liste(h.bride(n)) + liste(h.renes(n, self.souple)) + liste(h.poitrail(n, self.souple))
        cheval += liste(h.chanfrein(n)) if self.fiche["barde"] else liste(h.croupiere(n, self.souple))
        return homme + tenus + cheval

    # ---------- Une pose, en matrices ----------

    def matrices(self, p):
        """Pour chaque os, dans l'ordre de `noms` : son tour et où va l'origine du repos. Un objet absent n'a que des zéros."""
        lignes = []
        monde, places = allures.gestes.poser(self.tetes, np.array(p.tours), p.bassin / p.hanche)
        # Son bassin est sur la selle, à la hauteur que dit la pose, quelle que soit sa taille.
        ecart = p.bassin + allures.gestes.REPOS["Hips"] - places[0]
        for m, q, o in zip(monde, places, tenues.OS):
            lignes.append(np.column_stack([m, q + ecart - m @ self.repos[o]]))
        # La ceinture tient l'entrée du fourreau ; il tourne autour d'elle.
        h, attache = lignes[0], self.repos["Fourreau"]
        tour = h[:, :3] if p.fourreau is None else p.fourreau
        pend = np.column_stack([tour, h[:, :3] @ attache + h[:, 3] - tour @ attache])
        for o in TENUS:
            tenu = p.objets.get(o)
            if o == "Arme2" and tenu is None and "Arme" in p.objets:  # la lance au poing, l'épée y dort
                m, t = pend[:, :3], pend[:, 3]
                tenu = m @ self.au_fourreau[0], m @ self.au_fourreau[1] + t
            lignes.append(np.zeros((3, 4)) if tenu is None else np.column_stack([tenu[0], np.asarray(tenu[1]) - tenu[0] @ self.repos[o]]))
        r, t = p.cheval.matrices()
        for m, q, o in zip(r, t, allures.OS_DU_CHEVAL):
            lignes.append(np.column_stack([m, q - m @ self.repos[o]]))
        for o in allures.OBJETS:
            lignes.append(pend if o == "Fourreau" else np.zeros((3, 4)) if o not in p.autres else np.column_stack([p.autres[o][0], np.asarray(p.autres[o][1]) - p.autres[o][0] @ self.repos[o]]))
        return np.array(lignes)


# ---------- Les peaux ----------

HOMME, BETE, HOUSSE, DOUBLURE, CRINS, TAPIS = range(6)  # ce qu'est une peau : chacune a sa peinture


def compacter(p, f):
    qui, rang = np.unique(f, return_inverse=True)
    return p[qui], rang.reshape(f.shape)


def a_gauche(distance, bas, haut, pas):
    """La moitié gauche de la surface d'une distance dont les deux côtés se répondent : le milieu du corps est son bord."""
    p, f = tendre(distance, (-1.5 * pas, bas[1], bas[2]), haut, pas)
    milieu = np.abs(p[:, 0]) < 0.5 * pas + 1e-9
    p[milieu, 0] = 0
    return compacter(p, f[(p[f, 0] >= 0).all(1) & ~milieu[f].all(1)])


def bords(t):
    """Les sommets des arêtes que ne borde qu'un triangle."""
    a = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1)
    u, n = np.unique(a, axis=0, return_counts=True)
    return np.unique(u[n == 1])


def poser_sur(champ, p, fixe=None, fois=2, loin=0.012):
    """Ramène des points proches sur la surface d'un champ ; ceux du milieu, `fixe`, n'en sortent pas."""
    p = np.array(p, float)
    for _ in range(fois):
        g = pente(champ, p)
        if fixe is not None:
            g[fixe, 0] = 0
        p -= g * np.clip(champ(p.astype(np.float32)), -loin, loin)[:, None]
    return p


class Peau:
    """Une peau d'un seul tenant : son maillage, déplié ou non, ce qu'elle est, et d'où viennent ses os. `moitie` : il n'en existe que la
    gauche, et la droite s'y reflète. `dans` : pour ce qu'on peint d'après sa trame, où est chaque coin de chaque triangle dans elle."""

    def __init__(self, nom, groupe, objet, os_, densite=None, moitie=True, dans=None):
        self.nom, self.groupe, self.o, self.os, self.densite, self.moitie, self.dans = nom, groupe, objet, os_, densite, moitie, dans

    def alleger(self, triangles):
        """La même, plus légère, dans le même atlas."""
        q = Peau(self.nom, self.groupe, soldats.alleger(self.o, triangles), self.os, self.densite, self.moitie)
        q.au_milieu()
        return q

    def au_milieu(self):
        """Les sommets du bord qui étaient au milieu du corps y retournent."""
        p, (t, _) = corps.sommets(self.o), soldats.triangles_de(self.o)
        k = np.zeros(len(p), bool)
        if self.moitie:
            b = bords(t)
            k[b] = p[b, 0] < 0.006
            p[k, 0] = 0
            self.o.data.vertices.foreach_set("co", p.astype(np.float64).ravel())
            self.o.data.update()
        return k

    def lot(self, cavalier):
        p, (t, b) = corps.sommets(self.o), soldats.triangles_de(self.o)
        uv = soldats.lire_uv(self.o)[b]
        rangs, parts = cavalier.quatre(self.os(p), np.abs(p[:, 0]) < 1e-6 if self.moitie else None)
        dans = self.dans
        if self.moitie:  # un triangle couché dans le plan du milieu se confondrait avec son reflet, et leurs normales s'annuleraient
            debout = (np.abs(p[t][:, :, 0]) > 1e-6).any(1)
            t, uv, dans = t[debout], uv[debout], None if dans is None else dans[debout]
        reflet = np.zeros(len(t), bool)
        if self.moitie:
            n, m = len(p), len(t)
            p, rangs, parts = np.concatenate([p, p * (-1, 1, 1)]), np.concatenate([rangs, cavalier.reflets[rangs]]), np.concatenate([parts, parts])
            t, uv = np.concatenate([t, t[:, ::-1] + n]), np.concatenate([uv, uv[:, ::-1]])
            reflet = np.arange(2 * m) >= m
            dans = None if dans is None else np.concatenate([dans, dans[:, ::-1]])
        return de_peau(p, t, corps.normales(p, t), uv, rangs, parts, self.groupe, reflet, dans)


def de_peau(p, t, n, uv, rangs, parts, groupe, reflet=None, dans=None):
    """Un lot de triangles de peau, coin par coin."""
    m = len(t)
    return {"p": p[t], "n": n[t], "uv": uv, "os": rangs[t], "poids": parts[t], "dans": np.zeros((m, 3, 4)) if dans is None else dans, "matiere": np.full(m, -1), "piece": np.full(m, -1), "groupe": np.full(m, groupe), "reflet": np.zeros(m, bool) if reflet is None else reflet}


def reduire(nom, p, f, triangles, champ=None, retenir=None, force=2.5e-4, au_bord=None):
    """Un maillage dense ramené à ce nombre de triangles, ses sommets reposés sur son champ. `au_bord` : ce qui remet ceux du bord en place."""
    dense = corps.objet(nom + " dense", p, f)
    o = soldats.alleger(dense, triangles, retenir, force)
    bpy.data.objects.remove(dense)
    o.name = nom
    return o


# ---------- L'atlas ----------

def deplier_d_un_tenant(o):
    """Étale une étoffe d'une seule pièce, en l'étirant le moins possible."""
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    if not o.data.uv_layers:
        o.data.uv_layers.new(name="atlas")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.mark_seam(clear=True)
    bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", fill_holes=False, margin=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")


def etaler(peaux, dures, lointain):
    """Un seul atlas : chaque peau dépliée à la densité qu'elle mérite, un contour par îlot de pièce dure, et les feuilles des derniers
    niveaux. Rend la place de chaque îlot dur et de chaque feuille, une matrice de deux lignes ; les peaux reçoivent la leur."""
    plats, faces, a_qui, suites, n = [], [], [], [], 0
    for q in peaux:
        t, b = soldats.triangles_de(q.o)
        uv, p = soldats.lire_uv(q.o), corps.sommets(q.o)
        e = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        aire = np.linalg.norm(e, axis=1) / 2
        d1, d2 = uv[b[:, 1]] - uv[b[:, 0]], uv[b[:, 2]] - uv[b[:, 0]]
        uv *= math.sqrt(aire.sum() / (np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum() / 2))
        qui = soldats.ilots_de(t, b, uv)
        voulu = q.densite(p[t].mean(1), e / np.maximum(aire * 2, 1e-12)[:, None])
        m = qui.max() + 1
        densite = np.bincount(qui, aire * voulu, m) / np.maximum(np.bincount(qui, aire, m), 1e-12)
        par_coin = np.empty(len(uv), np.int64)
        par_coin[b.ravel()] = np.repeat(qui, 3)
        uv = uv * densite[par_coin][:, None]
        for k in range(m):
            la = np.nonzero(qui == k)[0]
            ronds, rang = np.unique(np.round(uv[b[la]].reshape(-1, 2) * 1e6).astype(np.int64), axis=0, return_inverse=True)
            t_ = rang.ravel().reshape(-1, 3)
            t_ = t_[(t_[:, 0] != t_[:, 1]) & (t_[:, 1] != t_[:, 2]) & (t_[:, 0] != t_[:, 2])]
            base = sum(len(x) for x in plats)
            plats.append(ronds / 1e6)
            faces += [tuple(int(x) + base for x in f) for f in t_]
            a_qui += [n + k] * len(t_)
        suites.append((q, uv, par_coin + n))
        n += m
    cles = [*dures, *lointain]
    for q, contour in enumerate([*dures.values(), *lointain.values()]):
        base = sum(len(x) for x in plats)
        plats.append(contour)
        faces.append(tuple(range(base, base + len(contour))))
        a_qui.append(n + q)
    # Chaque îlot est loin des autres : deux îlots posés l'un sur l'autre passeraient pour un seul.
    ecarts = np.concatenate([np.full(len(x), 6.0 * k) for k, x in enumerate(plats)])
    plats = np.concatenate(plats)
    feuille = corps.objet("feuille", np.column_stack([plats[:, 0] + ecarts, plats[:, 1], np.zeros(len(plats))]), faces)
    couche_ = feuille.data.uv_layers.new(name="atlas")
    ordre = np.empty(len(feuille.data.loops), np.int64)
    feuille.data.loops.foreach_get("vertex_index", ordre)
    couche_.data.foreach_set("uv", np.column_stack([plats[ordre, 0] + ecarts[ordre], plats[ordre, 1]]).astype(np.float32).ravel())
    bpy.ops.object.select_all(action="DESELECT")
    feuille.select_set(True)
    bpy.context.view_layer.objects.active = feuille
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", scale=True, shape_method="CONCAVE", margin_method="FRACTION", margin=0.0030)
    bpy.ops.object.mode_set(mode="OBJECT")
    fini = soldats.lire_uv(feuille)
    if len(feuille.data.polygons) != len(faces):
        raise SystemExit("l'atlas a perdu des faces")
    par_boucle = np.repeat(a_qui, [len(x) for x in faces])
    chemins = {}
    for k in range(n + len(cles)):  # chaque îlot n'a fait que tourner, glisser et changer de taille : on retrouve son chemin
        la = np.nonzero(par_boucle == k)[0]
        if len(la):
            chemins[k] = np.linalg.lstsq(np.column_stack([plats[ordre[la]], np.ones(len(la))]), fini[la], rcond=None)[0].T
    secours = next(iter(chemins.values()))
    for q, uv, par_coin in suites:
        neuf = np.empty_like(uv)
        for k in np.unique(par_coin):
            la, M = par_coin == k, chemins.get(k, secours)
            neuf[la] = uv[la] @ M[:, :2].T + M[:, 2]
        q.o.data.uv_layers[0].data.foreach_set("uv", neuf.astype(np.float32).ravel())
    bpy.data.objects.remove(feuille)
    return {cle: chemins[n + q] for q, cle in enumerate(cles)}


# ---------- Les deux derniers niveaux ----------

# Ce que montre chaque feuille lointaine, en mètres, et sa densité : l'homme de face et de dos, moitié gauche ; le cheval de son côté gauche.
# Ses jambes et sa queue ont la leur : sur la sienne, la housse les cacherait et leur donnerait sa couleur.
LOIN = {"devant": ((0.0, 0.54), (0.60, 2.46), 0.24), "dos": ((0.0, 0.54), (0.60, 2.46), 0.24), "bete": ((-1.46, 0.44), (1.08, 2.12), 0.21), "jambes": ((-0.66, -0.03), (0.88, 0.94), 0.21), "queue": ((0.62, 0.42), (0.96, 1.48), 0.21)}
PROFILS = ("bete", "jambes", "queue")


def feuilles_lointaines():
    return {("loin", nom): np.array([(a, b), (c, b), (c, d), (a, d)]) * k for nom, ((a, b), (c, d), k) in LOIN.items()}


def vue_de_loin(nom, p):
    """Où un point tombe sur une feuille lointaine, en mètres."""
    return np.stack([p[..., 1] if nom in PROFILS else np.abs(p[..., 0]), p[..., 2]], -1)


def projeter(p, places, profil=None):
    """La place d'un corps lointain dans ses feuilles : l'homme prend la vue que chaque triangle regarde, le cheval son profil."""
    uv = np.empty((len(p), 3, 2))
    devant = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, 1] <= 0
    for nom, la in ((profil, np.ones(len(p), bool)),) if profil else (("devant", devant), ("dos", ~devant)):
        M = places[("loin", nom)]
        uv[la] = (vue_de_loin(nom, p[la]) * LOIN[nom][2]) @ M[:, :2].T + M[:, 2]
    return uv


def arbre_de(p):
    """De quoi lancer des rayons sur des triangles, donnés coin par coin."""
    return BVHTree.FromPolygons(p.reshape(-1, 3).tolist(), np.arange(len(p) * 3).reshape(-1, 3).tolist(), epsilon=0.0)


def tuyau(arbre, centres, sens, n, loin, bouts, tour=0.0):
    """Un membre vu de loin : des anneaux de n points, posés sur ce que des rayons venus du dehors touchent d'abord. Rend ses sommets, ses
    triangles."""
    anneaux = []
    for c, s, l in zip(centres, sens, np.broadcast_to(loin, len(centres))):
        c, s = np.asarray(c, float), unite(s)
        u = unite(np.cross(Y, s)) if abs(s[1]) < 0.9 else X
        w = np.cross(s, u)
        a = TAU * (np.arange(n) + 0.5) / n + tour
        d = np.outer(np.cos(a), u) + np.outer(np.sin(a), w)
        r = []
        for v_ in d:
            touche = arbre.ray_cast((c + v_ * l).tolist(), (-v_).tolist(), l)
            r.append(np.nan if touche[3] is None else l - touche[3])
        r = np.array(r)
        r = np.where(np.isnan(r), np.nanmean(r) if np.isfinite(r).any() else 0.02, r)
        gonfle = (TAU / (n * math.sin(TAU / n))) ** 0.42  # un polygone dans un rond est plus maigre que lui
        anneaux.append(c + d * r[:, None] * gonfle)
    p, t = np.concatenate(anneaux), []
    for i in range(len(anneaux) - 1):
        for j in range(n):
            k = (j + 1) % n
            t += [(i * n + j, i * n + k, (i + 1) * n + k), (i * n + j, (i + 1) * n + k, (i + 1) * n + j)]
    for bout, i in ((bouts[0], 0), (bouts[1], len(anneaux) - 1)):
        if bout:
            t += [(i * n, i * n + j, i * n + j + 1) if i else (i * n, i * n + j + 1, i * n + j) for j in range(1, n - 1)]
    return p, np.array(t)


def reunir(tubes):
    """Plusieurs maillages en un seul."""
    p, t, n = [], [], 0
    for a, b in tubes:
        p.append(a)
        t.append(np.asarray(b) + n)
        n += len(a)
    return np.concatenate(p), np.concatenate(t)


def refleter(p, t):
    return p * (-1, 1, 1), np.asarray(t)[:, ::-1]


def homme_au_loin(cavalier, tab, niveau):
    """L'homme en quelques tubes : le buste, les bras, les jambes, ses plates comprises."""
    k, de_loin = cavalier.echelle, niveau == 3
    noms = np.array(cavalier.noms)[tab["os"][:, 0, 0]]
    sien = np.isin(noms, tenues.OS) & (tab["groupe"] <= HOMME)
    bras, jambe = np.isin(noms, ["LeftArm", "LeftForeArm", "LeftHand"]), np.isin(noms, ["LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase"])
    droite = np.isin(noms, ["RightArm", "RightForeArm", "RightHand", "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase"])
    lance_ = np.isin(np.where(tab["piece"] >= 0, tab["nom"], ""), ["fourreau", "éperon", "bassinet", "chapel", "ceinture"])
    monde = lambda q: np.asarray(q, float) * k + OFF
    a, b, c = (arbre_de(tab["p"][sien & la & ~lance_]) for la in (~bras & ~jambe & ~droite, bras, jambe))
    A, F, D = BRAS.astype(float), AVANT_BRAS.astype(float), DOIGTS.astype(float)
    tubes = []
    z = (0.79, 0.95, 1.06, 1.25, 1.38, 1.50) if not de_loin else (0.79, 1.04, 1.28, 1.42)
    if not cavalier.plates:  # sous le chapel, son visage dans sa coiffe
        z = (0.74, 0.92, 1.045, 1.25, 1.38, 1.455, 1.52, 1.60, 1.665) if not de_loin else (0.74, 1.04, 1.28, 1.42, 1.52, 1.655)
    tubes.append(tuyau(a, [monde((0, 0.006, x)) for x in z], [Z] * len(z), 5 if de_loin else 9, 0.36, (True, True)))
    points = [EPAULE + A * -0.02, EPAULE + A * 0.10, COUDE, COUDE + F * 0.12, POIGNET - F * 0.02, POIGNET + D * 0.03, POIGNET + D * 0.095]
    sens = [A, A, unite(A + F), F, F, D, D]
    ici = (0, 2, 4, 6) if de_loin else (0, 1, 2, 3, 5, 6)
    g = tuyau(b, [monde(points[i]) for i in ici], [sens[i] for i in ici], 3 if de_loin else 6, 0.13, (True, True))
    tubes += [g, refleter(*g)]
    points = [HANCHE + (GENOU - HANCHE) * 0.12, HANCHE + (GENOU - HANCHE) * 0.60, GENOU, GENOU + (CHEVILLE - GENOU) * 0.35, CHEVILLE + V(0, 0, 0.03)]
    ici = (0, 2, 4) if de_loin else (0, 1, 2, 3, 4)
    g = tuyau(c, [monde(points[i]) for i in ici], [-Z] * len(ici), 4 if de_loin else 6, 0.13, (False, False))
    y = (0.070, -0.05, -0.20) if not de_loin else (0.070, -0.20)
    pied = tuyau(c, [monde((0.112, x, 0.040)) for x in y], [-Y] * len(y), 4, 0.085, (True, True))
    tubes += [g, refleter(*g), pied, refleter(*pied)]
    p, t = reunir(tubes)
    return p, t


# L'axe d'une jambe, de haut en bas : le haut est dans le corps ou sous la housse.
JAMBES_AU_LOIN = {("EpauleG", "AvantBrasG", "CanonAvG", "PaturonAvG", "SabotAvG"): [(0.166, -0.420, 0.82), (0.157, -0.428, 0.64), (0.151, -0.439, 0.47), (0.149, -0.430, 0.30), (0.148, -0.444, 0.185), (0.148, -0.500, 0.095), (0.148, -0.532, 0.006)],
                  ("CuisseG", "JambeG", "CanonArG", "PaturonArG", "SabotArG"): [(0.168, 0.505, 0.82), (0.157, 0.630, 0.66), (0.152, 0.690, 0.56), (0.150, 0.700, 0.36), (0.150, 0.700, 0.205), (0.150, 0.638, 0.095), (0.150, 0.600, 0.006)]}


def bete_au_loin(cavalier, tab, triangles, niveau):
    """Le cheval : son corps et sa housse d'un seul bloc, allégé ; chaque jambe et la queue, un tube. Rend le bloc, les jambes, la queue."""
    ch, de_loin, housse = cavalier.ch, niveau == 3, cavalier.housse
    ou, vers = v(*Housse.COU[0]), v(*Housse.COU[1])

    def bloc(p):
        nu = cavalier.nu(p)
        if housse is None:
            return np.maximum(nu, 0.74 - p[:, 2])
        coupe = np.maximum((p - ou) @ vers, housse._bord(p, housse.tour(p)) - p[:, 2]) if de_loin else housse.coupe(p)
        return np.minimum(np.maximum(housse.etoffe(p, False, not de_loin), coupe), np.maximum(nu, -0.05 - (p - ou) @ vers))
    p, f = a_gauche(bloc, (0, -1.50, 0.50), (0.57, 1.05, 2.12), 0.018)
    q = Peau("loin", BETE, reduire("loin", p, f, triangles // 2), None)
    q.au_milieu()
    p, (t, _) = corps.sommets(q.o), soldats.triangles_de(q.o)
    bpy.data.objects.remove(q.o)
    entier = reunir([(p, t), refleter(p, t)])
    noms = np.array(cavalier.noms)[tab["os"][:, 0, 0]]
    tubes = []
    for noms_, points in JAMBES_AU_LOIN.items():
        arbre = arbre_de(tab["p"][np.isin(noms, noms_) & (tab["groupe"] == BETE)])
        points = np.array([points[i] for i in ((0, 2, 4, 6) if de_loin else range(7))])
        g = tuyau(arbre, points, np.gradient(points, axis=0), 3 if de_loin else 5, 0.16, (False, True))
        tubes += [g, refleter(*g)]
    arbre = arbre_de(tab["p"][(tab["groupe"] == CRINS) & np.isin(noms, ("Croupe", "Queue", "Queue1", "Queue2"))])
    points = np.array([(0, 0.740, 1.36), (0, 0.838, 1.02), (0, 0.815, 0.52)] if de_loin else [(0, 0.700, 1.385), (0, 0.812, 1.20), (0, 0.842, 0.88), (0, 0.815, 0.52)])
    return entier, reunir(tubes), tuyau(arbre, points, np.gradient(points, axis=0), 3 if de_loin else 5, 0.14, (False, True))


# ---------- Façonner les peaux ----------

def voisins_de(f, n):
    """Pour chaque sommet, de quoi faire passer une valeur à ses voisins : les deux bouts de chaque arête, dans les deux sens."""
    a = np.concatenate([f[:, k] for k in range(f.shape[1])])
    b = np.concatenate([f[:, (k + 1) % f.shape[1]] for k in range(f.shape[1])])
    return np.concatenate([a, b]), np.concatenate([b, a])


def retrecir(la, f, fois):
    """Un ensemble de sommets, sans ceux qui sont à moins de `fois` arêtes de son bord."""
    a, b = voisins_de(f, len(la))
    la = la.copy()
    for _ in range(fois):
        dehors = np.zeros(len(la), bool)
        dehors[a[~la[b]]] = True
        la &= ~dehors
    return la


def sous_le_dur(p, nor, os_, durs, loin):
    """Quels points d'une peau une pièce du même os couvre. `os_` : l'os de chaque point ; `durs` : os → l'arbre des pièces qu'il porte."""
    r = np.zeros(len(p), bool)
    for nom, arbre in durs.items():
        for i in np.flatnonzero(os_ == nom):
            r[i] = arbre.ray_cast((p[i] - nor[i] * 0.004).tolist(), nor[i].tolist(), loin)[0] is not None
    return r


def arbres_du_dur(pieces):
    """Os → l'arbre des pièces qu'il porte."""
    par_os = {}
    for q in pieces:
        par_os.setdefault(q.os, []).append(armes.coins(q)["p"])
    return {o: arbre_de(np.concatenate(l)) for o, l in par_os.items()}


def peau_de_l_homme(c, pieces, triangles):
    """Ce que l'homme a de souple et qu'on voit : ce qu'une tôle couvre n'existe pas."""
    k, pas = c.echelle, 0.0062
    c.homme.sculpte = False
    champ = lambda p: c.homme.champ(p - OFF.astype(np.float32), False)[0]
    p, f = a_gauche(champ, (0, -0.42 * k, OFF[2] - 0.03), (0.62 * k, 0.42 * k, OFF[2] + 1.62 * k), pas)
    nor = corps.normales(p, np.concatenate([f[:, :3], f[:, [0, 2, 3]]]))
    os_ = np.array(c.noms)[c.homme_(p).argmax(1)]
    couvert = c.homme.invisible((p - OFF) / k)
    if c.plates:
        couvert |= sous_le_dur(p, nor, os_, arbres_du_dur(q for q in pieces if q.os in tenues.OS), 0.055)
    couvert = retrecir(couvert, f, 3)
    p, f = compacter(p, f[~couvert[f].all(1)])
    q = p - OFF
    o = reduire("homme", p, f, triangles, None, c.homme.a_garder(q / k, c.homme.champ(q.astype(np.float32), False)[1]))
    s_ = Peau("homme", HOMME, o, c.homme_, lambda p, n: densite_de_l_homme(c, p, n))
    milieu = s_.au_milieu()
    poser(o, poser_sur(champ, corps.sommets(o), milieu))
    c.homme.sculpte = True
    uv = soldats.deplier(SimpleNamespace(poids=lambda q: c.homme.poids(q - OFF)), o)  # chaque membre pour lui : un bras ne tombe pas sur le flanc
    o.data.uv_layers[0].data.foreach_set("uv", uv.astype(np.float32).ravel())
    return s_


def densite_de_l_homme(c, p, n):
    q = p - OFF
    matiere = c.homme.champ(q.astype(np.float32), False)[1]
    d = np.full(len(p), 1.25)
    d = np.where((matiere == MAILLES) & (q[:, 2] < 0.95), 0.75, np.where((matiere == PEAU) & (q[:, 2] > 1.40), 1.7, d))
    return np.where((q[:, 2] < 0.98) & (np.isin(matiere, (LIVREE, SECONDE))), 0.95, d)


def poser(o, p):
    """Déplace les sommets d'un maillage."""
    o.data.vertices.foreach_set("co", np.asarray(p, np.float64).ravel())
    o.data.update()


def peau_du_cheval(c, triangles):
    """La peau du cheval ; sous une housse, il n'en reste que la tête, les jambes, le ventre et ce qu'on voit par les fentes."""
    pas = 0.0075
    p, f = a_gauche(c.nu, (0, -1.50, -0.03), (0.42, 0.95, 2.10), pas)
    if c.housse:
        couvert = (p[:, 2] > 1.08) & (c.housse.coupe(p.astype(np.float32)) < -0.045)
        p, f = compacter(p, f[~couvert[f].all(1)])
    ch, t = c.ch, dans_la_tete
    pres = lambda ou, rayon: np.exp(-(np.linalg.norm(p - ou, axis=1) / rayon) ** 2)
    garde = np.maximum.reduce([pres(t(0.095, 0.190, -0.007), 0.045), pres(t(0.055, 0.535, -0.005), 0.045) * 0.9, pres(t(0.058, -0.080, -0.078), 0.075) * 0.7, marche(-0.98, -1.05, p[:, 1]) * 0.40, marche(0.30, 0.10, p[:, 2]) * 0.35, marche(0.80, 0.60, p[:, 2]) * 0.15])
    o = reduire("cheval", p, f, triangles, None, garde)
    s_ = Peau("cheval", BETE, o, c.chair, lambda p, n: densite_du_cheval(c, p))
    poser(o, poser_sur(c.nu, corps.sommets(o), s_.au_milieu()))
    corps.deplier(o)
    return s_


def densite_du_cheval(c, p):
    tete = marche(-0.93, -1.02, p[:, 1])
    d = 0.62 + 0.55 * tete + 0.35 * np.exp(-(np.linalg.norm(p - dans_la_tete(0.095, 0.190, -0.007), axis=1) / 0.06) ** 2)
    return d if c.housse is None else np.where((p[:, 2] > 0.80) & (tete < 0.1), 0.35, d)


def peau_de_la_housse(c, triangles):
    """La housse en une feuille : son dehors, puis son envers, qu'on voit sous l'ourlet. `triangles` : pour les deux."""
    h, pas = c.housse, 0.0100
    etoffe, coupe = lambda p: h.etoffe(p, False), h.coupe
    p, f = a_gauche(lambda p: np.maximum(etoffe(p), coupe(p)), (0, -1.12, 0.50), (0.555, 1.05, 2.10), pas)
    q = p.astype(np.float32)
    tranche = coupe(q) > etoffe(q)  # ces sommets sont sur la coupe du solide, pas sur l'étoffe
    f = f[~tranche[f].all(1)]
    p, f = compacter(p, f)
    milieu = np.abs(p[:, 0]) < 1e-9
    q = p.astype(np.float32)
    bord = coupe(q) > etoffe(q)
    b = p[bord]
    fixe = milieu[bord]
    for _ in range(6):  # le bord de la feuille est où l'étoffe rencontre sa coupe
        b = poser_sur(coupe, poser_sur(etoffe, b, fixe, 1, 0.02), fixe, 1, 0.02)
    p[bord] = b
    selle = c.harnais.selle(0)
    arbre = arbre_de(armes.coins(selle)["p"])
    nor = corps.normales(p, np.concatenate([f[:, :3], f[:, [0, 2, 3]]]))
    # Ce que la selle couvre n'existe pas : ce que nul regard n'atteint, même de biais, même quand la croupe s'en écarte.
    cache = np.zeros(len(p), bool)
    for i in np.flatnonzero((p[:, 2] > 1.10) & (p[:, 1] > -0.30) & (p[:, 1] < 0.22)):
        u = unite(np.cross(nor[i], Y))
        w = np.cross(nor[i], u)
        cache[i] = all(arbre.ray_cast(p[i].tolist(), (nor[i] * a + (u * math.cos(k * TAU / 8) + w * math.sin(k * TAU / 8)) * b).tolist(), 0.5)[0] is not None for k in range(8) for a, b in ((0.42, 0.91), (0.87, 0.50)))
    cache = retrecir(cache, f, 5)
    p, f = compacter(p, f[~cache[f].all(1)])
    garde = np.clip(0.55 - h.fente(p.astype(np.float32)) * 8, 0, 0.5) + 0.35 * marche(1.12, 0.95, p[:, 2])
    part = 0.70
    for essai in range(8):
        dehors = Peau("housse", HOUSSE, reduire("housse", p, f, int(triangles * part), None, np.clip(garde, 0, 1)), c.etoffe, lambda p, n: np.full(len(p), 0.80))
        dehors.au_milieu()
        dedans = envers(dehors)
        trop = sum(len(soldats.triangles_de(q.o)[0]) for q in (dehors, dedans)) / triangles
        if 0.985 < trop <= 1.0 or essai == 7:
            break
        part *= 0.995 / trop
        for q in (dehors, dedans):
            bpy.data.objects.remove(q.o)
    deplier_d_un_tenant(dehors.o)
    deplier_d_un_tenant(dedans.o)
    return [dehors, dedans]


def envers(dehors, modele=None):
    """La doublure : l'envers même de la jupe, triangle pour triangle, un millimètre derrière elle, si bien que nul pli ne la fait passer
    devant. `modele` : une doublure déjà dépliée, dont celle-ci reprend la place dans l'atlas."""
    p, t = corps.sommets(dehors.o), soldats.triangles_de(dehors.o)[0]
    p, t = compacter(p, t[(p[t, 2] < Housse.PORTE + 0.008).all(1)][:, ::-1])
    o = corps.objet("doublure", p + corps.normales(p, t) * 0.001, t)
    dedans = Peau("doublure", DOUBLURE, o, dehors.os, lambda p, n: np.full(len(p), 0.26))
    dedans.au_milieu()
    if modele is not None:
        q, (u, b) = corps.sommets(modele.o), soldats.triangles_de(modele.o)
        arbre, places = BVHTree.FromPolygons(q.tolist(), u.tolist()), soldats.lire_uv(modele.o)[b]
        uv = np.empty((len(p), 2))
        for k, x in enumerate(corps.sommets(o)):
            ou, _, i, _ = arbre.find_nearest(x.tolist())
            coins = np.vstack([q[u[i]].T, np.ones(3)])
            uv[k] = np.linalg.lstsq(coins, np.append(np.array(ou), 1.0), rcond=None)[0] @ places[i]
        sommet = np.empty(len(o.data.loops), np.int64)
        o.data.loops.foreach_get("vertex_index", sommet)
        o.data.uv_layers.new(name="atlas").data.foreach_set("uv", uv[sommet].astype(np.float32).ravel())
    return dedans


class Trame:
    """Une peau tissée à la main, en nappes : chacune une grille de points, que la peinture suit fil par fil."""

    def __init__(self):
        self.p, self.t, self.uv, self.dans, self.n, self.large = [], [], [], [], 0, 0.0

    def nappe(self, grille, travers, long_, tour, dehors, pointe=False):
        """`grille` : des rangs de points, de la racine au bout ; `travers`, `long_` : où est chacun sur la feuille, en mètres ; `tour` : ce que la
        peinture lit d'un bord à l'autre, en crins ou en mètres ; `dehors` : le sens où elle regarde, pour chaque point ; `pointe` : le dernier rang
        se ferme en un point."""
        g, u, w, k = (np.asarray(x, float) for x in (grille, travers, long_, tour))
        rangs, cols = g.shape[:2]
        rang = self.n + np.arange(rangs * cols).reshape(rangs, cols)
        coin = np.arange(rangs * cols).reshape(rangs, cols)
        t = []
        for i in range(rangs - 1):
            for j in range(cols - 1):
                a, b, c, d = coin[i, j], coin[i, j + 1], coin[i + 1, j + 1], coin[i + 1, j]
                t += [(a, b, c)] if pointe and i == rangs - 2 else [(a, b, c), (a, c, d)] if (i + j) % 2 else [(a, b, d), (b, c, d)]
        t = np.array(t)
        q, plat = g.reshape(-1, 3), np.stack([u + self.large - u.min(), w], -1).reshape(-1, 2)
        n = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]])
        tourne = (n * np.asarray(dehors, float).reshape(-1, 3)[t].mean(1)).sum(1) < 0
        t[tourne] = t[tourne][:, ::-1]
        self.p.append(q)
        self.t.append(rang.ravel()[t])
        self.uv.append(plat[t])
        ferme = np.allclose(g[:, 0], g[:, -1])
        self.dans.append(np.stack([k, w, k * 0 + len(self.p), k * 0 + (np.ptp(k) if ferme else 0)], -1).reshape(-1, 4)[t])
        self.n += len(q)
        self.large += float(np.ptp(u)) + 0.05

    def peau(self, nom, os_, densite, moitie=False, groupe=CRINS):
        # Les points d'une couture se rejoignent : l'ombre y passe sans marche.
        p, t = np.concatenate(self.p), np.concatenate(self.t)
        _, premier, rang = np.unique(np.round(p * 1e5).astype(np.int64), axis=0, return_index=True, return_inverse=True)
        t = rang.ravel()[t]
        vif = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
        o = corps.objet(nom, p[premier], t[vif])
        if len(o.data.polygons) != int(vif.sum()):
            raise SystemExit(f"{nom} : des faces en double")
        o.data.uv_layers.new(name="atlas").data.foreach_set("uv", np.concatenate(self.uv)[vif].astype(np.float32).ravel())
        return Peau(nom, groupe, o, os_, lambda p, n: np.full(len(p), densite), moitie, np.concatenate(self.dans)[vif])


def le_long_du_fouet(axe, l):
    """Où est une gaine à cette distance de son départ : son milieu, son travers, son dehors, ses rayons."""
    longs = np.concatenate([[0], np.cumsum(axe.L)])
    i = min(max(int(np.searchsorted(longs, l, "right")) - 1, 0), len(axe.L) - 1)
    t = (l - longs[i]) / axe.L[i]
    d, haut = axe.d[i].astype(float), V(0, 0.37, 0.93)  # son dos : en haut à la racine, en arrière plus bas
    n = unite(haut - d * float(haut @ d))
    return (axe.A[i] * (1 - t) + axe.A[i + 1] * t).astype(float), np.cross(d, n), n, (axe.R[i] * (1 - t) + axe.R[i + 1] * t)[:3].astype(float)


def peau_de_la_queue(c):
    """La queue : une gaine de crins autour de son fouet, bosselée par ses mèches ; cinq d'entre elles en sortent et la finissent, inégales."""
    axe, r = c.ch.fouet, Trame()
    fin = float(axe.L.sum())
    l = np.array([0.0, 0.06, 0.12, 0.19, 0.27, 0.36, 0.46, 0.57, 0.68, 0.79, 0.89, 0.965]) * fin
    a = np.linspace(-math.pi, math.pi, 10)  # la couture est du côté du corps
    grille, dehors = [], []
    for x in l:
        ou, travers, n, (large, dos, ventre) = le_long_du_fouet(axe, x)
        bosse = 1 + float(marche(0.12, 0.45, x)) * (0.13 * np.sin(4 * a + 0.8 + 2.4 * x) + 0.09 * np.sin(6 * a - 1.7 * x + 2.0))
        bosse[-1] = bosse[0] = (bosse[0] + bosse[-1]) / 2
        sens = np.outer(np.sin(a) * large, travers) + np.outer(np.cos(a) * np.where(np.cos(a) > 0, dos, ventre), n)
        grille.append(ou + sens * bosse[:, None] if x > 0 else ou + sens * 0.6 - (0, 0, 0.045))  # sa racine est sous la peau
        dehors.append(sens)
    ou = le_long_du_fouet(axe, fin)[0]
    grille.append(np.repeat(ou[None], len(a), 0))
    dehors.append(dehors[-1])
    r.nappe(grille, np.tile(a * 0.062, (len(l) + 1, 1)), np.repeat(np.append(l, fin)[:, None], len(a), 1), np.tile(a / TAU * 34, (len(l) + 1, 1)), dehors, True)
    # Chaque mèche : où elle sort autour de la gaine, d'où elle part, où elle finit, son écart, sa grosseur.
    for tour, depart, bout, ecart, gros in ((0.15, 0.60, 1.05, 0.032, 0.030), (1.35, 0.56, 0.95, 0.036, 0.026), (-1.20, 0.62, 1.00, 0.040, 0.027), (2.50, 0.58, 0.90, 0.030, 0.024), (-2.40, 0.64, 1.08, 0.026, 0.024)):
        grille, dehors, a = [], [], np.linspace(-math.pi, math.pi, 5)
        longs = np.linspace(depart, bout, 4) * fin
        for x, part in zip(longs, (0.55, 0.92, 0.72, 0.0)):
            ou, travers, n, (large, dos, ventre) = le_long_du_fouet(axe, min(x, fin))
            ou = ou + axe.d[-1].astype(float) * max(x - fin, 0)
            vers = travers * math.sin(tour) * large + n * math.cos(tour) * dos
            t = (x - longs[0]) / (longs[-1] - longs[0])
            ou = ou + vers * (0.55 + 0.35 * t) + unite(vers) * ecart * t ** 1.5
            sens = np.outer(np.sin(a), travers) + np.outer(np.cos(a), n)
            grille.append(ou + sens * gros * part)
            dehors.append(sens)
        r.nappe(grille, np.tile(a * 0.024, (4, 1)), np.repeat(longs[:, None], 5, 1), np.tile(a / TAU * 13, (4, 1)), dehors, True)
    return r.peau("queue", c.queue, 0.90)


CRINS_PAR_METRE = 105.0


def peau_de_la_criniere(c):
    """La crinière : une nappe à cheval sur la crête, qui tombe à gauche et finit en mèches inégales ; d'autres mèches par-dessus. Puis le toupet,
    entre les oreilles."""
    r, t = Trame(), dans_la_tete
    hasard = np.random.default_rng(11)
    sommet = lambda y: c.ch._crete(y) - 0.10 + rayon_du_champ(c.nu, np.column_stack([y * 0, y, c.ch._crete(y) - 0.10]), Z, 0.25, 0.01)

    def tomber(y, chute, ecart):
        """Des points pendus sous la crête, à tant d'elle, écartés de la peau."""
        z = sommet(y) - chute
        x = rayon_du_champ(c.nu, np.column_stack([y * 0, y, np.minimum(z, sommet(y) - 0.004)]), X, 0.30, 0.0, 0.004)
        return np.column_stack([np.where(chute < 0, 0, x + ecart), y, z])
    cols = 27
    y = np.linspace(-0.462, -0.962, cols)
    dresse = marche(-0.455, -0.56, y)
    longue = 0.235 * marche(-0.40, -0.60, y) * (1 - 0.30 * marche(-0.86, -0.97, y))
    pointe = np.arange(cols) % 2 == 1
    longue = longue * np.where(pointe, 0.92 + 0.32 * hasard.random(cols), 0.62 + 0.14 * hasard.random(cols))
    droite = tomber(y, 0.006 + 0.026 * dresse, 0.003) * (-1, 1, 1)
    rangs, plats, dehors = [droite, tomber(y, np.full(cols, 0.006), 0.003 + 0.008 * dresse) * (-1, 1, 1), tomber(y, -0.003 - 0.014 * dresse, 0)], [np.zeros(cols), np.full(cols, 0.026), np.full(cols, 0.052)], [np.tile(d, (cols, 1)) for d in ((-1.0, 0, 0.6), (-1.0, 0, 1.0), (0.2, 0, 1.0))]
    for part, ecart in ((0.02, 0.017), (0.12, 0.017), (0.32, 0.021), (0.58, 0.021), (0.80, 0.016), (1.0, 0.008)):
        q = tomber(y + 0.010 * part * np.sin(np.arange(cols) * 1.7) + 0.022 * part ** 2, longue * part, 0.004 + (ecart - 0.004) * dresse)
        rangs.append(q)
        plats.append(plats[-1] + np.linalg.norm(q - rangs[-2], axis=1))
        dehors.append(np.tile((1.0, 0, 0.3), (cols, 1)))
    le_long_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rangs[1], axis=0), axis=1))])
    r.nappe(rangs, np.tile(le_long_, (len(rangs), 1)), plats, np.tile(le_long_ * CRINS_PAR_METRE, (len(rangs), 1)), dehors)
    for k, ou in enumerate(np.linspace(-0.520, -0.920, 9)):
        large, long_, penche = 0.050 + 0.014 * hasard.random(), (0.235 + 0.060 * hasard.random()) * (1 - 0.25 * float(marche(-0.84, -0.95, ou))), 0.050 * (hasard.random() - 0.35)
        grille, sens, l = [], [], np.array([0.0, 0.20, 0.45, 0.72, 1.0])
        for x, g in zip(l, (0.75, 1.0, 0.95, 0.65, 0.0)):
            cote = ou + penche * x ** 1.5 + large * g * np.array([0.5, 0.0, -0.5])
            grille.append(tomber(cote, np.full(3, 0.006 + long_ * x), 0.024 + 0.006 * math.sin(math.pi * x) + np.array([-0.008, 0.004, -0.008]) * g))
            sens.append(np.tile((1.0, 0, 0.3), (3, 1)))
        r.nappe(grille, np.outer(np.ones(5), (0, large / 2, large)), np.outer(l * long_, np.ones(3)), np.outer(np.ones(5), (0, large / 2, large)) * CRINS_PAR_METRE + 9 * k, sens, True)
    # Le toupet tombe sur le front, par-dessus le frontal de la bride.
    for x0, x1, large, bout in ((0.000, 0.006, 0.046, 0.215), (0.022, 0.044, 0.036, 0.165), (-0.022, -0.040, 0.038, 0.180)):
        grille, l = [], np.linspace(-0.062, bout, 6)
        for k, (a, g) in enumerate(zip(l, (0.8, 1.0, 1.0, 0.9, 0.6, 0.0))):
            u = k / 5
            depart = np.array([t(x0 + (x1 - x0) * u + large * g * e, a, 0.0) for e in (0.5, 0.0, -0.5)])
            loin = rayon_du_champ(c.nu, depart, -TETE_BAS, 0.25, 0.0, 0.004)
            grille.append(depart - TETE_BAS * (loin + np.array([0.007, 0.015, 0.007]) - 0.004 * u)[:, None])
        r.nappe(grille, np.outer(np.ones(6), (0, large / 2, large)), np.outer(l - l[0], np.ones(3)), np.outer(np.ones(6), (0, large / 2, large)) * CRINS_PAR_METRE, np.tile(-TETE_BAS, (6, 3, 1)), True)
    return r.peau("crinière", c.chair, 0.80)


def peau_du_tapis(c):
    """Le tapis de selle, moitié gauche ; son bord se rabat sur le poil. Ce que la selle couvre n'existe pas."""
    u, y = np.linspace(0, 1, 10), np.linspace(Tapis.AVANT, Tapis.ARRIERE, 15)
    U, Y_ = np.meshgrid(np.append(u, 1.0), np.concatenate([y[:1], y, y[-1:]]), indexing="ij")
    rebord = np.zeros(U.shape, bool)
    rebord[-1], rebord[:, 0], rebord[:, -1] = True, True, True
    coin = np.abs((Y_ - Tapis.AVANT) / (Tapis.ARRIERE - Tapis.AVANT) * 2 - 1)
    angle = np.radians(U * Tapis.BAS * (1 - 0.13 * coin ** 7))
    vers = np.stack([np.sin(angle), angle * 0, np.cos(angle)], -1)
    ou = np.stack([U * 0, Y_, U * 0 + 1.10], -1)
    loin = rayon_du_champ(c.nu, ou.reshape(-1, 3), vers.reshape(-1, 3)).reshape(U.shape)
    plis = 0.0035 * np.sin(Y_ * 46 + 3 * U) * marche(0.45, 1.0, U)
    p = ou + vers * (loin + np.where(rebord, -0.003, 0.0080 + plis))[..., None]
    chute = np.concatenate([np.zeros((1, U.shape[1])), np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=2), axis=0)])
    long_ = Y_ + np.where(np.arange(U.shape[1]) == 0, -0.012, np.where(np.arange(U.shape[1]) == U.shape[1] - 1, 0.012, 0))[None]
    arbre = arbre_de(armes.coins(c.harnais.selle(0))["p"])
    n = np.stack([vers[..., 0], vers[..., 1], vers[..., 2]], -1)
    cache = np.zeros(U.shape, bool)
    for i, j in np.ndindex(*U.shape):
        a, b = np.cross(n[i, j], Y), Y
        cache[i, j] = all(arbre.ray_cast(p[i, j].tolist(), (n[i, j] * h + (a * math.cos(k * TAU / 8) + b * math.sin(k * TAU / 8)) * w).tolist(), 0.5)[0] is not None for k in range(8) for h, w in ((0.42, 0.91), (0.87, 0.50)))
    r = Trame()
    r.nappe(p, chute, long_, chute[-2:-1] - chute, n)
    # Une maille disparaît quand ses quatre coins sont cachés.
    perdu = cache.ravel()
    garde = ~perdu[r.t[0]].all(1)
    r.t, r.uv, r.dans = [r.t[0][garde]], [r.uv[0][garde]], [r.dans[0][garde]]
    return r.peau("tapis", c.chair, 0.75, True, TAPIS)


# ---------- Les pièces dures, en triangles ----------

def lots_durs(c, pieces, places):
    """Les coins des pièces dures, à leur place dans l'atlas. Celles qui se reflètent partagent la feuille de l'autre côté."""
    lots = soldats.niveau_dur(None, pieces, places, c.noms)
    for q, lot in zip(pieces, lots):
        n = len(lot["p"])
        lot["groupe"], lot["reflet"], lot["nom"] = np.full(n, -1), np.full(n, bool(getattr(q, "reflet", False))), np.full(n, q.nom, dtype="<U16")
    return lots


def joindre(lots):
    for x in lots:
        x.setdefault("nom", np.full(len(x["p"]), "", dtype="<U16"))
    return soldats.joindre(lots)


def ranger(tab):
    """Un niveau tel que le jeu le lit. Là où deux moitiés se touchent, l'une lit l'atlas à l'endroit, l'autre à l'envers : chacune garde ses
    sommets, sinon leurs tangentes se détruiraient."""
    uv = tab["uv"]
    d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    envers = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1] < 0
    r, rang, base = [], np.empty((len(uv), 3), np.int64), 0
    for la in (np.flatnonzero(~envers), np.flatnonzero(envers)):
        if len(la):
            x = soldats.ranger({k: a[la] for k, a in tab.items()})
            rang[la] = x["rang"] + base
            base += len(x["v"])
            r.append(x)
    fini = {k: np.concatenate([x[k] for x in r]) for k in ("v", "n", "t", "uv", "os", "poids", "tangente", "main")}
    fini["rang"], fini["triangles"] = rang, rang[:, ::-1]
    return fini


# ---------- Un corps et ses quatre niveaux ----------

def faconner(c, voulus):
    """Les quatre niveaux d'un cavalier dans un seul atlas : des coins, comme `ranger` les attend ; ses pièces ; la place de ses feuilles
    lointaines."""
    t0 = time.time()
    dire = lambda quoi: print(f"   {quoi} : {time.time() - t0:.0f} s", flush=True)
    pieces = [c.pieces(k) for k in range(4)]
    compte = lambda lot: sum(sum(len(f) - 2 for f in q.faces) for q in lot)
    dire(f"pièces dures, {[compte(q) for q in pieces]} triangles")
    reste = voulus[0] - compte(pieces[0])
    barde = c.housse is not None
    trames = [peau_de_la_queue(c)] + ([] if barde else [peau_de_la_criniere(c), peau_du_tapis(c)])
    parts = {"housse": 0.460, "cheval": 0.265, "homme": 0.275} if barde else {"cheval": 0.62, "homme": 0.38}
    compter = lambda lot: sum(len(soldats.triangles_de(q.o)[0]) * (2 if q.moitie else 1) for q in lot)
    demi = {k: int((reste - compter(trames)) * x / 2) for k, x in parts.items()}
    peaux = [peau_de_l_homme(c, pieces[0], demi["homme"])]
    dire("homme")
    peaux.append(peau_du_cheval(c, demi["cheval"]))
    dire("cheval")
    if barde:
        peaux += peau_de_la_housse(c, demi["housse"])
        dire("housse")
    peaux += trames
    contours = {}
    for q in pieces[0]:
        if getattr(q, "reflet", False):
            continue
        for cle in dict.fromkeys(q.ilots):
            la = [u for u, i, m in zip(q.uv, q.ilots, q.matieres) if i == cle and m != tenues.ECU]
            if la:
                contours.setdefault((q.nom, cle), []).extend(la)
    densites = {q.nom: q.densite for q in pieces[0]}
    contours = {cle: soldats.enveloppe(np.concatenate(la)) * densites[cle[0]] for cle, la in contours.items()}
    for lot in pieces:
        for q in lot:
            q.uv = [u if m == tenues.ECU else u * densites.get(q.nom, q.densite) for u, m in zip(q.uv, q.matieres)]
    places = etaler(peaux, contours, feuilles_lointaines())
    dire("atlas")
    niveaux = [joindre([q.lot(c) for q in peaux] + lots_durs(c, pieces[0], places))]
    # Le deuxième niveau : les mêmes peaux, allégées.
    reste = voulus[1] - compte(pieces[1])
    k = reste / compter(peaux)
    for _ in range(5):  # une peau garde les bords de ses îlots : la réduire de moitié ne lui ôte pas la moitié de ses triangles
        legers = [q.alleger(max(60, int(len(soldats.triangles_de(q.o)[0]) * k))) for q in peaux if q.groupe != DOUBLURE]
        for modele in [q for q in peaux if q.groupe == DOUBLURE]:
            legers.append(envers(next(q for q in legers if q.groupe == HOUSSE), modele))
        if compter(legers) <= reste * 1.01:
            break
        k *= reste / compter(legers) * 0.98
    niveaux.append(joindre([q.lot(c) for q in legers] + lots_durs(c, pieces[1], places)))
    dire("niveau 1")
    for n in (2, 3):
        gardees = [q for q in pieces[n] if q.nom in GARDEES[n]]
        p, t = homme_au_loin(c, niveaux[0], n)
        lots = [lot_au_loin(c, p, t, HOMME, places, c.homme_, None)]
        fixe = compte(gardees) + len(t)
        jambes = 280 if n == 2 else 90
        bloc, pattes, crins = bete_au_loin(c, niveaux[0], max(120, voulus[n] - fixe - jambes), n)
        for (p, t), groupe, os_, profil in ((bloc, BETE, c.dessus_, "bete"), (pattes, BETE, c.chair, "jambes"), (crins, CRINS, c.queue, "queue")):
            lots.append(lot_au_loin(c, p, t, groupe, places, os_, profil))
        niveaux.append(joindre(lots + lots_durs(c, gardees, places)))
    dire("niveaux 2 et 3")
    return niveaux, pieces, places


# Ce qui reste une pièce de loin : ce que la silhouette ou l'œil y perdrait.
GARDEES = {2: ("bassinet", "chapel", "écu", "lance", "épée", "selle"), 3: ("bassinet", "chapel", "écu", "lance", "épée")}


def lot_au_loin(c, p, t, groupe, places, os_, profil):
    rangs, parts = c.quatre(os_(p))
    return de_peau(p, t, corps.normales(p, t), projeter(p[t], places, profil), rangs, parts, groupe)


# ---------- Les images ----------

def ce_que_voit(tab, c):
    """La part du ciel que chaque coin voit, à moins d'une portée : l'homme pour lui-même, puis le cheval et tout ce qu'il porte ; au repos l'un
    est debout dans l'autre."""
    noms = np.array(c.noms)[tab["os"][:, 0, 0]]
    libre = np.isin(tab["nom"], ("lance", "épée", "écu", "fourreau"))
    a_l_homme = ((tab["groupe"] == HOMME) | (tab["groupe"] < 0) & np.isin(noms, tenues.OS)) & ~libre
    au_cheval = ~a_l_homme & ~libre
    vu = np.ones((len(noms), 3))
    tirage = np.random.default_rng(5)
    rayons = tirage.normal(size=(36, 3))
    rayons /= np.linalg.norm(rayons, axis=1, keepdims=True)
    for la, portee in ((a_l_homme, 0.22), (au_cheval, 0.40)):
        arbre = arbre_de(tab["p"][la])
        voulus = la & ~tab["reflet"]
        p, n = tab["p"][voulus].reshape(-1, 3), tab["n"][voulus].reshape(-1, 3)
        _, premier, rang = np.unique(np.column_stack([np.round(p * 1e4), np.round(n * 16)]).astype(np.int64), axis=0, return_index=True, return_inverse=True)
        valeurs = np.ones(len(premier))
        for k, i in enumerate(premier):
            depart, somme = (p[i] + n[i] * 0.005).tolist(), 0.0
            for r in rayons:
                d = n[i] + r * 0.98
                touche = arbre.ray_cast(depart, (d / math.sqrt(float(d @ d))).tolist(), portee)
                somme += 1 if touche[3] is None else (touche[3] / portee) ** 0.8
            valeurs[k] = somme / len(rayons)
        vu[voulus] = valeurs[rang.ravel()].reshape(-1, 3)
    return vu


def creuser(champ, p, nor, pas=((0.005, 0.30), (0.015, 0.28), (0.040, 0.22))):
    """L'ombre d'un creux, lue dans un champ."""
    r = np.ones(len(p), np.float32)
    for e, w in pas:
        r -= w * np.clip(1 - champ((p + nor * e).astype(np.float32)) / e, 0, 1)
    return np.clip(r, 0.06, 1)


def peindre(c, pieces, tab, rng, n):
    """Les quatre images du premier niveau : chaque point de l'atlas demande à ce qu'il est, à sa place au repos, sa couleur et son relief."""
    hors = (tab["uv"][:, :, 0].max(1) < 1.5) & ~tab["reflet"]
    du_bras = np.isin(c.noms, [a + b for a in ("Left", "Right") for b in ("Arm", "ForeArm", "Hand")])
    au_bras = (du_bras[tab["os"]] * tab["poids"]).sum(2, keepdims=True) / np.maximum(tab["poids"].sum(2, keepdims=True), 1e-9)
    qui, (ou, normale, tangente, dans, ciel, au_bras) = corps.lever(n, np.where(hors[:, None, None], tab["uv"], -9.0), tab["p"], tab["n"] @ VERS_UNITY.T, rng["t"][rng["rang"]], tab["dans"], ce_que_voit(tab, c)[..., None], au_bras)
    la = qui >= 0
    N = normale[la] / np.maximum(np.linalg.norm(normale[la], axis=1, keepdims=True), 1e-9)
    total, groupe, p, ciel, dans, au_bras = int(la.sum()), tab["groupe"][qui[la]], ou[la], ciel[la][:, 0], dans[la], au_bras[la][:, 0]
    de_plus = {HOMME: au_bras, CRINS: dans, TAPIS: dans}
    couleur, rugosite, metal, masque = np.zeros((total, 3), np.float32), np.zeros(total, np.float32), np.zeros(total, np.float32), np.zeros((total, 3), np.float32)
    hauteur, dehors, ombre = np.zeros(total, np.float32), N.copy(), 0.25 + 0.75 * ciel
    porteur = SimpleNamespace(m=c.homme, fiche=c.fiche)
    for g, peintre in ((HOMME, peindre_l_homme), (BETE, peindre_la_bete), (HOUSSE, peindre_la_housse), (DOUBLURE, peindre_la_doublure), (CRINS, peindre_les_crins), (TAPIS, peindre_le_tapis)):
        ici = groupe == g
        if ici.any():
            nor, o, valeurs = peintre(c, p[ici], N[ici] @ VERS_UNITY, ombre[ici], *([de_plus[g][ici]] if g in de_plus else []))
            dehors[ici], ombre[ici] = nor @ VERS_UNITY.T, o
            couleur[ici], rugosite[ici], metal[ici], masque[ici], hauteur[ici] = valeurs
    dur = groupe < 0
    matiere, laquelle = tab["matiere"][qui[la][dur]], tab["piece"][qui[la][dur]]
    grave, creuse = np.zeros(int(dur.sum()), np.float32), np.zeros(int(dur.sum()), np.float32)
    q = dans[dur]
    for i, piece in enumerate(pieces):
        ici = laquelle == i
        if piece.graver and ici.any():
            grave[ici], creuse[ici] = piece.graver(q[ici, :3].astype(np.float32))
            if getattr(piece, "dorer", None):
                dore = np.flatnonzero(ici)[piece.dorer(q[ici, :3].astype(np.float32))]
                matiere[dore] = LAITON
    ombre[dur] *= np.clip(1 - 0.7 * creuse, 0, 1)
    valeurs = soldats.peindre_le_dur(porteur, q, matiere, ombre[dur])
    noms = np.array([x.nom for x in pieces])[laquelle]
    for ici, peintre in ((matiere == CUIR, cuir_de_harnais), ((matiere == SECONDE) & (noms == "selle"), bois_peint)):
        for tout, x in zip(valeurs, peintre(q[ici], ombre[dur][ici], noms[ici])):
            tout[ici] = x
    couleur[dur], rugosite[dur], metal[dur], masque[dur], h_ = valeurs
    hauteur[dur] = h_ + grave

    def etendre(valeurs):
        image = np.zeros((n, n, valeurs.shape[1] if valeurs.ndim > 1 else 1), np.float32)
        image[la] = valeurs if valeurs.ndim > 1 else valeurs[:, None]
        return corps.combler(image, la)
    # La normale, dans le repère que le jeu refait à chaque point.
    T = tangente[la][:, :3]
    T = T - N * (T * N).sum(1, keepdims=True)
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    B = np.cross(N, T) * np.sign(tangente[la][:, 3:])
    relief = np.stack([(dehors * T).sum(1), (dehors * B).sum(1), np.maximum((dehors * N).sum(1), 0.10)], 1)
    par_point = soldats.echelle(tab, n)[qui[la]]
    gy, gx = np.gradient(etendre(hauteur)[..., 0])
    relief[:, 0] -= np.clip(gx[la] / par_point, -1.6, 1.6) * relief[:, 2]
    relief[:, 1] -= np.clip(gy[la] / par_point, -1.6, 1.6) * relief[:, 2]
    relief /= np.linalg.norm(relief, axis=1, keepdims=True)
    noms = {HOMME: "homme", BETE: "cheval", HOUSSE: "housse", DOUBLURE: "doublure", CRINS: "crins", TAPIS: "tapis", -1: "dur"}
    print(f"{c.fiche['id']} : atlas couvert à {la.mean():.0%} ; " + ", ".join(f"{nom} {(groupe == g).mean():.0%} à {np.median(par_point[groupe == g]) * 1000:.1f} mm le point" for g, nom in noms.items() if (groupe == g).any()))
    return {"c": etendre(couleur), "n": etendre(relief) * 0.5 + 0.5, "s": etendre(np.stack([np.clip(rugosite, 0.05, 1), ombre, np.zeros_like(ombre)], 1)), "r": etendre(np.column_stack([masque, metal]))}


CUIR_NOIR, CUIR_FAUVE = v(0.022, 0.0135, 0.0095), v(0.070, 0.034, 0.016)


def cuir_de_harnais(q, ombre, noms):
    """Un cuir gras et lisse, foncé dans ses plis, éclairci à ses bords. Celui de la bride est noir : il tranche sur le poil."""
    n = len(q)
    p, vif = q[:, :3].astype(np.float32), marche(0.45, 1.0, q[:, 3]).astype(np.float32)
    grain = bruit(p, 130, 1) * 0.5 + bruit(p, 260, 2) * 0.5
    fond = np.where(np.isin(noms, ("selle", "étrier", "fourreau"))[:, None], CUIR_FAUVE, CUIR_NOIR)
    c = fond * (1 + 0.13 * bruit(p, 4, 3) + 0.10 * bruit(p, 13, 0) + 0.10 * grain)[:, None]
    use = np.clip(0.75 * vif + 0.55 * marche(0.55, 0.95, bruit(p, 34, 1) * 0.7 + 0.5 * (ombre - 0.6)), 0, 1)
    c = soldats.melanger(c, fond * 2.3 + 0.010, 0.55 * use) * (0.38 + 0.62 * ombre)[:, None]
    return c, np.clip(0.50 + 0.10 * use + 0.06 * grain + 0.05 * bruit(p, 9, 2), 0.3, 0.8), np.zeros(n), np.zeros((n, 3)), 0.00010 * grain


def bois_peint(q, ombre, noms):
    """Un arçon peint aux couleurs du maître : la peinture s'écaille aux bords, son cuir paraît dessous."""
    n = len(q)
    p, vif = q[:, :3].astype(np.float32), marche(0.45, 1.0, q[:, 3]).astype(np.float32)
    ecaille = np.clip(marche(0.62, 0.72, 0.55 * bruit(p, 30, 1) + 0.45 * bruit(p, 85, 2) + 0.35 * vif + 0.10), 0, 1)
    c = np.full((n, 3), 0.214) * (1 + 0.10 * bruit(p, 5, 1) + 0.07 * bruit(p, 19, 2))[:, None] * (0.45 + 0.55 * ombre)[:, None]
    masque = np.zeros((n, 3))
    masque[:, 1] = 1 - ecaille
    return soldats.melanger(c, CUIR_FAUVE * 1.3, ecaille), 0.46 + 0.10 * bruit(p, 12, 3) + 0.22 * ecaille, np.zeros(n), masque, -0.00035 * ecaille + 0.00008 * bruit(p, 60, 0)


def peindre_l_homme(c, p, nor, ombre, au_bras):
    """Son étoffe, ses mailles et sa peau. `au_bras` : la part du bras dans ce qui mène chaque point ; son habit n'a pas de manches."""
    h, q = SimpleNamespace(m=c.homme, fiche=c.fiche), (p - OFF).astype(np.float32)
    q = soldats.coller(h.m, q)
    nor = soldats.gradient(h.m, q)
    fil_, gris = corps.tisser(q, nor, c.fiche["toile_m"])
    ombre = ombre * creuser(lambda x: h.m.champ(x)[0], q, nor, ((0.004, 0.34), (0.012, 0.30), (0.030, 0.20)))
    matiere = h.m.champ(q)[1]
    matiere = np.where((matiere == LIVREE) & (au_bras > 0.12), MAILLES, matiere)
    couleur, r, m, k, e = soldats.peindre_le_mou(h, q, nor, matiere, ombre, gris)
    if c.housse is None:  # le bleu du masque y dit la robe du cheval : ses chausses gardent leur couleur, une laine gris-bleu
        la = matiere == CHAUSSES
        couleur[la], k[la, 2] = couleur[la] * v(0.40, 0.45, 0.55), 0
    return nor, ombre, (couleur, r, m, k, e + np.where(np.isin(matiere, (LIVREE, SECONDE, CHAUSSES, TOILE)), fil_ * c.fiche["relief_du_fil_m"], 0))


NOIR_DES_CRINS = v(0.030, 0.022, 0.017)


def robe(c, p, ombre, fonce=0.0):
    """Le poil : sa couleur, et ce qu'elle prend de la robe que le jeu lui donne. `fonce` : de 0 à 1, vers le noir des extrémités."""
    q = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]]).astype(np.float32)
    poil = 1 + 0.16 * bruit(q, 3.2, 1) + 0.09 * bruit(q, 11, 2) + 0.10 * bruit(q, (150, 150, 34), 0) + 0.06 * bruit(q, (320, 320, 70), 3)
    propre = c.fiche.get("robe")
    base = np.broadcast_to(v(*propre) if propre else v(0.222, 0.222, 0.222), (len(p), 3)) * poil[:, None]
    fin = NOIR_DES_CRINS * 1.1 if propre else v(0.052, 0.050, 0.048)
    base = base * (1 - fonce[:, None]) + fin * (0.85 + 0.3 * poil[:, None]) * fonce[:, None]
    return base * (0.35 + 0.65 * ombre)[:, None], np.full(len(p), 0.0 if propre else 1.0, np.float32)


def peindre_la_bete(c, p, nor, ombre):
    ch, champ = c.ch, c.nu
    p = poser_sur(champ, p, None, 2, 0.012).astype(np.float32)
    nor = pente(champ, p, 0.0016)
    ombre = ombre * creuser(champ, p, nor, ((0.006, 0.30), (0.020, 0.28), (0.050, 0.20)))
    s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]]).astype(np.float32)
    x, y, z = s.T
    chair_, corne = ch.nu(p)
    grain = bruit(s, 14, 1) * 0.6 + bruit(s, 37, 2) * 0.4
    # Les jambes noircissent sous le genou et le jarret, le bout du nez aussi.
    bas = marche(0.62, 0.38, z + 0.05 * grain)
    ou = s - NUQUE.astype(np.float32)
    a, b = ou @ TETE_VERS.astype(np.float32), ou @ TETE_BAS.astype(np.float32)
    a_la_tete = y < -1.0
    nez = np.where(a_la_tete, marche(0.40, 0.56, a + 0.03 * grain), 0)
    a_la_queue = marche(0.075, 0.012, ch.fouet(s) + 0.012 * grain) * (y > 0.5)
    couleur, masque_ = robe(c, p, ombre, np.clip(np.maximum.reduce([bas, 0.92 * nez, a_la_queue]), 0, 1))
    # Sous le ventre et entre les cuisses le poil s'éclaircit et se couvre de poussière.
    rug = 0.56 + 0.07 * bruit(s, 24, 3) + 0.10 * bas
    haut = 0.00022 * bruit(s, (230, 230, 46), 1) + 0.00016 * bruit(s, (420, 420, 90), 2)
    # Des veines courent sur la joue et le chanfrein, sous la peau fine.
    veine = np.exp(-(np.abs(bruit(s, 13, 0)) / 0.055) ** 2) * np.where(a_la_tete, marche(0.16, 0.24, a), 0) * marche(0.55, 0.45, a)
    haut += 0.0011 * veine

    def ajouter(autre, part, rugueux=None):
        nonlocal couleur, masque_, rug
        part, avant = np.clip(part, 0, 1).astype(np.float32), couleur.mean(1)
        couleur = soldats.melanger(couleur, np.asarray(autre, np.float32) * (0.45 + 0.55 * ombre[:, None]), part)
        masque_ = np.clip(masque_ * (1 - part) * avant / np.maximum(couleur.mean(1), 1e-5), 0, 1)  # la teinte ne touche que ce qui reste de poil
        if rugueux is not None:
            rug = rug * (1 - part) + rugueux * part
    # La peau nue : le naseau, les lèvres, le tour de l'œil, le dedans de l'oreille.
    trou = marche(0.012, -0.004, ch.trou(s))
    levres = np.exp(-((ch._bouche(s) - 0.0062) / 0.0030) ** 2) * (ch._bouche(s) > 0.0008)
    ajouter((0.040, 0.034, 0.032), np.where(a_la_tete, 0.80 * marche(0.50, 0.565, a + 0.02 * grain), 0), 0.50)
    ajouter((0.010, 0.007, 0.006), np.maximum(trou, 0.7 * levres), 0.45)
    ajouter((0.030, 0.022, 0.018), 0.85 * marche(0.010, 0.002, ch.cornet(s)) * (z > 1.80), 0.80)
    au_globe = np.where(a_la_tete, marche(0.0016, 0.0004, ch.oeil(s) - chair_), 0)
    loin = np.linalg.norm(s - ch.oeil.c, axis=1)
    ajouter((0.022, 0.017, 0.014), np.where(a_la_tete, np.exp(-((ch.creux_de_l_oeil(s) - 0.001) / 0.0045) ** 2), 0) * 0.9, 0.55)
    iris = np.linalg.norm((s - dans_la_tete(0.102, 0.189, -0.007).astype(np.float32)) @ np.stack([TETE_VERS, TETE_BAS], 1).astype(np.float32) / v(1.0, 0.72), axis=1)
    ajouter((0.030, 0.016, 0.009), au_globe, 0.24)
    ajouter((0.006, 0.005, 0.005), au_globe * marche(0.0088, 0.0066, iris), 0.20)
    ombre = np.maximum(ombre, 0.75 * au_globe)
    # Les sabots : une corne à cernes, plus claire vers le sol, sale au bord.
    a_la_corne = marche(0.0010, -0.0010, corne - chair_)
    cerne = 0.5 + 0.5 * np.sin((z + 0.10 * (y - np.where(y < 0, -0.505, 0.627))) * 620)
    stries = bruit(s, (190, 190, 18), 3)
    ajouter(v(0.120, 0.088, 0.058) * (0.62 + 0.26 * cerne + 0.20 * stries)[:, None], a_la_corne, 0.55)
    haut = haut * (1 - a_la_corne) + a_la_corne * (0.0005 * cerne + 0.0002 * stries)
    # La terre des chemins.
    boue = np.clip(marche(0.34, 0.02, z + 0.12 * grain) * 0.75 + 0.35 * marche(0.55, 0.75, bruit(s, 42, 1)) * marche(1.0, 0.35, z), 0, 0.85) * 0.75
    ajouter(soldats.BOUE * (0.80 + 0.35 * bruit(s, 26, 0))[:, None], boue, 0.92)
    masque = np.zeros((len(p), 3), np.float32)
    masque[:, 2] = masque_
    return nor, ombre, (couleur, rug, np.zeros(len(p)), masque, haut)


def peindre_un_drap(c, q, ombre, gris, creux, boue, graine=0.0):
    """Une étoffe qui prendra une teinte : un gris moyen, sa trame, son usure ; ni la crasse ni la boue ne se teignent. Rend sa couleur et
    ce qu'elle garde de teinte."""
    q = q + graine
    use = 1 + 0.12 * bruit(q, 3.1, 1) + 0.08 * bruit(q, 11, 2) + 0.05 * bruit(q, 46, 3)
    rape = marche(0.35, 0.85, 0.6 * bruit(q, 9, 3) + 0.5 * bruit(q, 31, 0) + 0.8 * (ombre - 0.75))
    fond = 0.218 * use * gris ** 1.4 * (0.46 + 0.54 * ombre) * (1 - 0.42 * creux) * (1 + 0.26 * rape)
    crasse = np.clip(0.55 * marche(0.25, 0.9, bruit(q, 5, 0) * 0.7 + bruit(q, 17, 1) * 0.5) + 0.35 * creux + 0.25 * (1 - ombre), 0, 1) * c.fiche.get("crasse", 0.45)
    terre = np.broadcast_to(soldats.BOUE, (len(q), 3)) * (0.75 + 0.25 * bruit(q, 22, 0) + 0.35 * ombre)[:, None]
    couleur = np.repeat((fond * (1 - 0.22 * crasse))[:, None], 3, 1)
    return couleur * (1 - boue[:, None]) + terre * boue[:, None], (1 - boue) * (1 - 0.18 * crasse)


def peindre_la_housse(c, p, nor, ombre):
    h = c.housse
    p = poser_sur(h.etoffe, p, None, 2, 0.012).astype(np.float32)
    nor = pente(h.etoffe, p, 0.0022)
    ombre = ombre * creuser(h.etoffe, p, nor, ((0.008, 0.22), (0.025, 0.26), (0.060, 0.22)))
    s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]]).astype(np.float32)
    fil_, gris = corps.tisser(s, nor, c.fiche["toile_m"])
    au_bord, a_l_ourlet = h.bords(p)
    doux = 0.0020
    borde = np.maximum(marche(0.075 + doux, 0.075 - doux, a_l_ourlet), marche(0.032 + doux, 0.032 - doux, au_bord))
    filet = marche(0.092 - doux, 0.092 + doux, a_l_ourlet) * marche(0.106 + doux, 0.106 - doux, a_l_ourlet)
    seconde = np.maximum(borde, filet)
    plis, _ = h.plis(p, h.tour(p))
    creux = np.clip(-plis * 0.55, 0, 1)
    eclats = bruit(s, 13, 1) * 0.6 + bruit(s, 41, 2) * 0.4
    boue = np.clip(marche(0.72, 0.555, p[:, 2] + 0.07 * eclats) * 0.42 + 0.40 * marche(0.62, 0.76, bruit(s, 36, 3)) * marche(1.05, 0.60, p[:, 2]), 0, 0.8)
    couleur, teint = peindre_un_drap(c, s, ombre, gris, creux, boue)
    # La bordure est cousue dessus : un pli le long de sa couture, des points.
    couture = np.exp(-(np.where(au_bord > 0.032, np.where(a_l_ourlet > 0.032, np.minimum(np.abs(a_l_ourlet - 0.075), np.abs(au_bord - 0.032)), 9), np.where(a_l_ourlet > 0.075, 0.032 - au_bord, 9)) / 0.0022) ** 2)
    ourlet = np.exp(-((np.minimum(au_bord, a_l_ourlet) - 0.008) / 0.0024) ** 2)
    couleur = couleur * (1 - 0.40 * couture - 0.22 * ourlet)[:, None]
    haut = fil_ * c.fiche["relief_du_fil_m"] + 0.0012 * seconde - 0.0012 * couture - 0.0006 * ourlet
    masque = np.zeros((len(p), 3), np.float32)
    masque[:, 0], masque[:, 1] = teint * (1 - seconde), teint * seconde
    return nor, ombre, (couleur, np.clip(0.88 + 0.05 * bruit(s, 20, 2), 0, 1), np.zeros(len(p)), masque, haut)


def peindre_la_doublure(c, p, nor, ombre):
    """L'envers de la housse : la même étoffe et sa bordure rabattue, dans l'ombre ; ce qu'un pli très serré en laisserait voir du dehors s'y
    confond."""
    s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]]).astype(np.float32)
    fil_, gris = corps.tisser(s, nor, c.fiche["toile_m"])
    ombre = ombre * (0.45 + 0.55 * marche(1.05, 0.58, p[:, 2]))
    boue = np.clip(marche(0.80, 0.56, p[:, 2] + 0.10 * bruit(s, 13, 1)) * 0.6, 0, 0.8)
    couleur, teint = peindre_un_drap(c, s, ombre, gris, np.zeros(len(p)), boue, 3.7)
    au_bord, a_l_ourlet = c.housse.bords(s)
    seconde = np.maximum(marche(0.078, 0.072, a_l_ourlet), marche(0.035, 0.029, au_bord))
    masque = np.zeros((len(p), 3), np.float32)
    masque[:, 0], masque[:, 1] = teint * (1 - seconde), teint * seconde
    return nor, ombre, (couleur, np.full(len(p), 0.92), np.zeros(len(p)), masque, fil_ * c.fiche["relief_du_fil_m"])


def peindre_les_crins(c, p, nor, ombre, dans):
    """Des mèches, leurs crins, et entre elles le noir. `dans` : où est chaque point, compté en crins de travers, en mètres le long, puis sa nappe et
    combien de crins en font le tour, si elle se referme."""
    tour, l, qui = dans[:, 0], dans[:, 1], np.round(dans[:, 2])
    combien = np.where(dans[:, 3] > 0.5, dans[:, 3], 4000) / TAU  # d'une gaine, les crins se suivent d'un bord à l'autre
    a = tour / combien
    q = np.column_stack([np.cos(a) * combien, np.sin(a) * combien, l * 2.2 + qui * 5.3]).astype(np.float32)
    fin = 0.75 * bruit(q, 1.0, 1) + 0.75 * bruit(q, (0.42, 0.42, 0.7), 2)
    clair = np.clip(1.10 + 1.9 * fin, 0.22, 3.2)
    ombre = ombre * np.clip(1 + 1.4 * np.minimum(fin, 0), 0.3, 1)
    propre = c.fiche.get("robe")
    couleur = np.broadcast_to(NOIR_DES_CRINS if propre else v(0.060, 0.057, 0.054), (len(p), 3)) * v(1.12, 1.0, 0.90) * (clair * (0.42 + 0.58 * ombre))[:, None]
    boue = np.clip(marche(0.75, 0.42, p[:, 2]) * 0.35, 0, 0.5)
    couleur = soldats.melanger(couleur.astype(np.float32), soldats.BOUE, boue.astype(np.float32))
    masque = np.zeros((len(p), 3), np.float32)
    masque[:, 2] = 0 if propre else 1 - boue
    return nor, ombre, (couleur, 0.47 + 0.14 * boue - 0.05 * fin, np.zeros(len(p)), masque, 0.0046 * fin)


def peindre_le_tapis(c, p, nor, ombre, dans):
    """Le tapis de selle : un drap piqué en losanges, une large bordure de l'autre étoffe, un filet."""
    au_bord = np.minimum(dans[:, 0], np.minimum(dans[:, 1] - Tapis.AVANT, Tapis.ARRIERE - dans[:, 1]))
    s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]]).astype(np.float32)
    fil_, gris = corps.tisser(s, nor, c.fiche["toile_m"])
    doux = 0.0014
    seconde = np.maximum(marche(0.034 + doux, 0.034 - doux, au_bord), marche(0.044 - doux, 0.044 + doux, au_bord) * marche(0.052 + doux, 0.052 - doux, au_bord)).astype(np.float32)
    a, b = (dans[:, 0] + dans[:, 1]) / 0.062, (dans[:, 0] - dans[:, 1]) / 0.062
    pique = np.minimum(np.abs(a - np.round(a)), np.abs(b - np.round(b))) * 0.062
    creux = np.exp(-(pique / 0.0030) ** 2) * marche(0.052, 0.058, au_bord)
    couture = np.exp(-((au_bord - 0.034) / 0.0018) ** 2)
    boue = np.clip(marche(1.02, 0.80, p[:, 2] + 0.05 * bruit(s, 15, 1)) * 0.35, 0, 0.6)
    couleur, teint = peindre_un_drap(c, s, ombre, gris, np.maximum(creux, 0.7 * couture), boue, 1.9)
    masque = np.zeros((len(p), 3), np.float32)
    masque[:, 0], masque[:, 1] = teint * (1 - seconde), teint * seconde
    haut = fil_ * c.fiche["relief_du_fil_m"] + 0.0030 * np.sqrt(np.clip(pique / 0.022, 0, 1)) * marche(0.052, 0.058, au_bord) - 0.0008 * couture + 0.0010 * seconde
    return nor, ombre, (couleur, np.clip(0.88 + 0.05 * bruit(s, 20, 2), 0, 1), np.zeros(len(p)), masque, haut)


def peindre_au_loin(images, tab, places, n):
    """Remplit les feuilles lointaines de ce que le premier niveau montre, de face, de dos ou de profil ; hors du corps, de ce qui en est le
    plus près : une réduction n'y mêle jamais l'îlot voisin."""
    floues = {k: soldats.flou(i, 5) for k, i in images.items()}
    images = {k: i.copy() for k, i in images.items()}
    A, B = np.mgrid[0:n, 0:n]
    libre = np.isin(tab["nom"], ("lance", "épée", "écu", "fourreau", "rênes", "étrier", "éperon"))
    a_l_homme = tab["a_l_homme"] & ~libre & (tab["nom"] != "bassinet") & (tab["nom"] != "chapel")
    # Sous l'ourlet, la feuille du cheval ne montre ni ses jambes ni l'envers de la housse : elle prolonge l'ourlet.
    bas = (tab["groupe"] == BETE) & (tab["p"][:, :, 2].min(1) < 0.66) | (tab["groupe"] == DOUBLURE)
    montrent = {"devant": a_l_homme, "dos": a_l_homme, "bete": ~tab["a_l_homme"] & ~libre & ~bas, "jambes": tab["groupe"] == BETE, "queue": (tab["groupe"] == CRINS) & (tab["p"][:, :, 1].min(1) > 0.3)}
    for nom, ((a, b), (c, d), k) in LOIN.items():
        M = places[("loin", nom)]
        ou = np.linalg.solve(M[:, :2], np.stack([(B.ravel() + 0.5) / n, (A.ravel() + 0.5) / n]) - M[:, 2:]).T / k
        la = np.flatnonzero((ou[:, 0] > a) & (ou[:, 0] < c) & (ou[:, 1] > b) & (ou[:, 1] < d))
        if not len(la):
            raise SystemExit(f"la feuille lointaine {nom} est vide")
        p, uv = tab["p"][montrent[nom]], tab["uv"][montrent[nom]]
        arbre = arbre_de(p)
        depart, sens = {"devant": (lambda h, z: (h, -2.0, z), (0.0, 1.0, 0.0)), "dos": (lambda h, z: (h, 2.0, z), (0.0, -1.0, 0.0))}.get(nom, (lambda h, z: (2.0, h, z), (-1.0, 0.0, 0.0)))
        places_ = []
        for h, z in ou[la].tolist():
            touche = arbre.ray_cast(depart(h, z), sens, 2.0)
            if touche[2] is None:
                touche = arbre.find_nearest(depart(h, z) if nom in PROFILS else (h, 0.0, z))
            places_.append(soldats.barycentre(np.array(touche[0]), p[touche[2]]) @ uv[touche[2]])
        q = np.clip(np.array(places_) * n, 0, n - 1).astype(int)
        for c_ in images:
            images[c_][A.ravel()[la], B.ravel()[la]] = floues[c_][q[:, 1], q[:, 0]] if c_ != "n" else (0.5, 0.5, 1.0)
    return images


# ---------- La housse en mouvement ----------

class Drape:
    """La jupe de la housse, menée par un calcul d'étoffe : une grille de points de chaque côté, les deux premiers rangs cousus à ce qui couvre
    le corps : elle en part dans son prolongement, sans se casser à la couture.
    Les jambes, le ventre et la jambe du cavalier la poussent, l'air la rabat, son poids la ramène. On en tire, image par image, les
    matrices des os d'étoffe (`Pan`)."""

    COLONNES, RANGS, PAS, TOURS = 22, 9, 1 / 240, 8
    RAPPEL, AIR, PRISE = 21.0, 2.6, 0.34  # ce qui la ramène à son aplomb (1/s²), ce que l'air freine (1/s), la part du vent qui la prend
    # Les mêmes pour les gestes où les jambes la jetteraient en l'air : une housse doublée pèse, et retombe d'une foulée à l'autre.
    PESE = {"pare": (50.0, 3.0, 0.0), "course": (90.0, 6.0, 0.16), "charge": (90.0, 6.0, 0.16), "fuite": (90.0, 6.0, 0.16)}
    # Ce qui la pousse : un os, deux points du repos et le rayon à chacun. Le cavalier a sa jambe par-dessus.
    CORPS = [("Dos", (0, -0.52, 1.12), (0, 0.12, 1.08), 0.215, 0.285), ("Croupe", (0, 0.12, 1.08), (0, 0.55, 1.17), 0.285, 0.190),
             ("Dos", (0, -0.42, 1.017), (0, -0.15, 1.036), 0.232, 0.280), ("Dos", (0, -0.15, 1.036), (0, 0.14, 1.084), 0.280, 0.290)]  # le ventre, sur lequel elle se couche quand il tombe
    JAMBES = [("Epaule", (0.150, -0.560, 1.14), (0.164, -0.420, 0.95), 0.125, 0.105), ("AvantBras", (0.166, -0.420, 0.95), (0.152, -0.446, 0.50), 0.105, 0.088), ("CanonAv", (0.152, -0.448, 0.50), (0.148, -0.446, 0.185), 0.088, 0.060), ("SabotAv", (0.148, -0.460, 0.17), (0.148, -0.540, 0.05), 0.050, 0.064),
              ("Cuisse", (0.150, 0.560, 1.10), (0.170, 0.440, 0.93), 0.150, 0.115), ("Jambe", (0.172, 0.440, 0.93), (0.154, 0.672, 0.59), 0.110, 0.070), ("Jambe", (0.168, 0.600, 0.80), (0.162, 0.740, 0.665), 0.070, 0.070), ("CanonAr", (0.153, 0.700, 0.62), (0.150, 0.700, 0.20), 0.075, 0.060), ("SabotAr", (0.150, 0.690, 0.18), (0.150, 0.600, 0.05), 0.050, 0.064)]
    MARGE = 0.030  # ses plis passent au-dedans de cette grille
    RAIDE = 0.955  # ce qui reste de la distance entre deux points quand l'étoffe plie entre eux : elle s'arrondit et ne se casse pas

    def __init__(self, c):
        self.c, self.pan = c, c.pan
        u, z = np.linspace(0.02, Housse.LONG - 0.02, self.COLONNES), np.linspace(Housse.PORTE, 0.580, self.RANGS - 1)
        z = np.append(2 * z[0] - z[1], z)
        U, Z = np.meshgrid(u, z, indexing="ij")
        g = self.pan.place(U.ravel(), Z.ravel())
        self.repos = np.concatenate([g, g * (-1, 1, 1)])
        self.cote = np.repeat([1.0, -1.0], len(g))
        n, m = self.COLONNES, self.RANGS
        self.n = n * m
        rang = np.arange(2 * self.n).reshape(2, n, m)
        self.grille = rang
        self.cousu = np.zeros(2 * self.n, bool)
        self.cousu[rang[:, :, :2].ravel()] = True
        # Les liens, par lots où nul point ne revient deux fois ; leur longueur au repos, et entre quelles parts d'elle ils jouent.
        self.liens = []

        def lier(a, b, court, long_):
            a, b = a.ravel(), b.ravel()
            self.liens.append((a, b, np.linalg.norm(self.repos[a] - self.repos[b], axis=1), court, long_))
        for k in (0, 1):
            lier(rang[:, :, k:-1:2], rang[:, :, k + 1::2], 0.93, 1.0)
            lier(rang[:, k:-1:2, 2:], rang[:, k + 1::2, 2:], 0.72, 1.22)
            lier(rang[:, k:-1:2, 1:-1], rang[:, k + 1::2, 2:], 0.84, 1.14)
            lier(rang[:, k:-1:2, 2:], rang[:, k + 1::2, 1:-1], 0.84, 1.14)
        for k in range(4):
            a = np.arange(k, m - 2, 4)
            lier(rang[:, :, a], rang[:, :, a + 2], self.RAIDE, 1.0)
            a = np.arange(k, n - 2, 4)
            lier(rang[:, a][:, :, 2:], rang[:, a + 2][:, :, 2:], 0.78, 1.25)
        # Les os de la peau : ceux du rang cousu, puis le tronc seul pour l'aplomb.
        self.rangs, self.parts = c.quatre(c.etoffe(np.where(self.repos[:, 2:] < Housse.PORTE, self.repos * (1, 1, 0) + (0, 0, Housse.PORTE), self.repos)))
        self.croupe = marche(0.06, 0.44, self.repos[:, 1])[:, None]
        # Les matrices des os d'étoffe : un ajustement, le même à chaque image, sur les points et sur leurs voisins un peu en avant de l'étoffe.
        self.nor = self.normales(self.repos)
        self.EPAIS = 0.06
        q = np.concatenate([self.repos, self.repos + self.nor * self.EPAIS])
        self.peau = c.etoffe(self.repos)[:, :c.rang[self.pan.noms[0]]]
        libre = 1 - self.peau.sum(1)
        ou, w = self.pan.parts(self.repos)
        k = len(self.pan.noms)
        W = np.zeros((2 * self.n, k))
        for j in range(4):
            np.add.at(W, (np.arange(2 * self.n), ou[:, j]), w[:, j] * libre)
        self.W = np.concatenate([W, W])
        self.un = np.column_stack([q, np.ones(len(q))])
        # Chaque os se compte depuis sa place : son tour, puis où elle va.
        self.places = np.array([self.pan.repos[o] for o in self.pan.noms])
        depuis = np.concatenate([q[:, None] - self.places[None], np.ones((len(q), k, 1))], 2)
        self.A = (self.W[:, :, None] * depuis).reshape(len(q), -1)
        self.doux = np.tile([0.06, 0.06, 0.06, 0.20], k)
        self.inverse = np.linalg.inv(self.A.T @ self.A + np.diag(self.doux))

    def normales(self, p):
        """Par où regarde l'étoffe en chaque point de la grille, vers le dehors."""
        g = p[self.grille]
        n = np.cross(np.gradient(g, axis=2), np.gradient(g, axis=1))
        n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
        n[1] *= -1
        return n.reshape(-1, 3)

    def suivre(self, M):
        """Pour chaque image d'un geste : où le corps mène chaque point, où est son aplomb, le poids qui n'y est pas compensé, ce qui pousse."""
        c = self.c
        q = np.column_stack([self.repos, np.ones(len(self.repos))])
        peau = np.einsum("nk,fnkij,nj->fni", self.parts, M[:, self.rangs], q)
        dos, croupe = M[:, c.rang["Dos"]], M[:, c.rang["Croupe"]]
        aplomb = np.einsum("fij,nj->fni", dos, q) * (1 - self.croupe) + np.einsum("fij,nj->fni", croupe, q) * self.croupe
        bas = np.array([0, 0, -9.81])
        poids = bas - np.einsum("fij,j->fi", dos[:, :, :3], bas)
        chaines = []
        for nom, a, b, ra, rb in self.CORPS:
            chaines.append((nom, a, b, ra, rb, 0))
        for cote, s_ in (("G", 1), ("D", -1)):
            for nom, a, b, ra, rb in self.JAMBES:
                chaines.append((nom + cote, np.array(a) * (s_, 1, 1), np.array(b) * (s_, 1, 1), ra, rb, 0))
        k = c.echelle
        for cote, s_ in (("Left", 1), ("Right", -1)):
            m = np.array([s_, 1.0, 1.0])
            for nom, a, b, ra, rb in (("UpLeg", HANCHE, GENOU, 0.085, 0.075), ("Leg", GENOU, CHEVILLE, 0.075, 0.055), ("Foot", CHEVILLE, CHEVILLE + V(0, -0.16, -0.05), 0.055, 0.050)):
                chaines.append((cote + nom, np.asarray(a, float) * m * k + OFF, np.asarray(b, float) * m * k + OFF, ra, rb, s_))
        rangs = [c.rang[x[0]] for x in chaines]
        a = np.einsum("fkij,kj->fki", M[:, rangs], np.array([[*x[1], 1.0] for x in chaines]))
        b = np.einsum("fkij,kj->fki", M[:, rangs], np.array([[*x[2], 1.0] for x in chaines]))
        self.rayons = np.array([[x[3], x[4]] for x in chaines])
        self.dessus = np.array([x[5] for x in chaines])
        gauche = np.einsum("fij,j->fi", dos[:, :, :3], X)
        milieu = np.einsum("fij,j->fi", dos, np.array([0, 0, 1.1, 1.0]))
        return {"peau": peau, "aplomb": aplomb, "poids": poids, "a": a, "b": b, "gauche": gauche, "milieu": milieu}

    def pousser(self, x, a, b):
        """Sort chaque point des membres du cheval ; ce qui est sous la jambe du cavalier reste sous elle."""
        d = b - a
        l = (d * d).sum(1)
        t = np.clip(((x[:, None] - a[None]) * d[None]).sum(2) / l[None], 0, 1)
        e = x[:, None] - a[None] - t[..., None] * d[None]
        loin = np.linalg.norm(e, axis=2)
        r = self.rayons[None, :, 0] * (1 - t) + self.rayons[None, :, 1] * t + np.where(self.dessus == 0, self.MARGE, 0.022)[None]
        trop = np.where(self.cousu[:, None], 0, np.clip(r - loin, 0, None))
        k = trop.argmax(1)
        i = np.arange(len(x))
        fort = trop[i, k]
        ou = np.flatnonzero(fort > 0)
        x[ou] += e[ou, k[ou]] / np.maximum(loin[ou, k[ou]], 1e-6)[:, None] * fort[ou, None]
        return x

    def jouer(self, M, cadence, vitesse, boucle):
        """La jupe au long d'un geste : à chaque image, la place de ses points."""
        s_ = self.suivre(M)
        n = len(M)
        duree = n / cadence if boucle else (n - 1) / cadence
        tours = max(1, math.ceil((3.0 if vitesse else 1.6) / duree) + 1) if boucle else 1
        attente = 1.2
        total = int(round((attente + duree * tours) / self.PAS))
        lire = {k: np.concatenate([a, a[:1]]) if boucle else np.concatenate([a, a[-1:]]) for k, a in s_.items()}

        def a_l_instant(t):
            f = (t * cadence) % n if boucle else min(t * cadence, n - 1)
            i = int(f)
            return {k: a[i] * (1 - f + i) + a[i + 1] * (f - i) for k, a in lire.items()}
        ici = a_l_instant(0.0)
        x = ici["aplomb"].copy()
        avant = x.copy()
        souvenirs, voulus = [], []
        u = np.repeat(np.tile(np.arange(self.COLONNES) / self.COLONNES, 2), self.RANGS)
        bas = np.tile(np.maximum(np.arange(self.RANGS) - 1, 0) / (self.RANGS - 2), 2 * self.COLONNES)
        vent = V(0, vitesse * self.PRISE, 0)
        battements = max(1, round(duree * 4.2)) / duree if vitesse else 0
        pas = 0
        while pas <= total:
            t = pas * self.PAS - attente
            ici = a_l_instant(max(t, 0.0)) if t > 0 or boucle is False else a_l_instant(t % duree)
            # Les images à garder sont celles des deux derniers tours.
            v_ = (x - avant) / self.PAS
            nor = self.normales(x) if vitesse and pas % 4 == 0 or pas == 0 else nor
            force = self.RAPPEL * (ici["aplomb"] - x) + ici["poids"] * (self.RAPPEL / Drape.RAPPEL) + self.AIR * (vent - v_)
            if vitesse:
                force += nor * (1.6 * vitesse * bas * np.sin(TAU * (t * battements - 1.6 * u) + 0.9 * self.cote))[:, None]
            avant, x = x, x + (x - avant) * 0.997 + force * self.PAS ** 2
            for _ in range(self.TOURS):
                for a, b, l, court, long_ in self.liens:
                    d = x[b] - x[a]
                    r = np.linalg.norm(d, axis=1)
                    juste = np.clip(r, l * court, l * long_)
                    d *= (0.5 * (r - juste) / np.maximum(r, 1e-9))[:, None]
                    x[a] += d
                    x[b] -= d
                x[self.cousu] = ici["peau"][self.cousu]
                x = self.pousser(x, ici["a"], ici["b"])
                # Un côté ne passe pas de l'autre ; rien n'entre en terre.
                h = np.where(self.cousu, 1.0, ((x - ici["milieu"]) @ ici["gauche"]) * self.cote)
                x += np.clip(0.004 - h, 0, None)[:, None] * ici["gauche"] * self.cote[:, None]
                x[:, 2] = np.maximum(x[:, 2], 0.014)
            pas += 1
            souvenirs.append(x.astype(np.float32).copy())
        souvenirs = np.array(souvenirs)

        def a_la(t):
            f = (t + attente) / self.PAS
            i = min(int(f), len(souvenirs) - 2)
            return souvenirs[i] * (1 - f + i) + souvenirs[i + 1] * (f - i)
        if not boucle:
            return np.array([a_la(k / cadence) for k in range(n)]), s_
        fini = []
        for k in range(n):  # la fin d'un tour rejoint le début : elle glisse vers celle du tour d'avant
            t, part = k / cadence, float(marche(0.65, 1.0, k / n))
            fini.append(a_la(t + (tours - 1) * duree) * (1 - part) + a_la(t + (tours - 2) * duree) * part)
        return np.array(fini), s_

    def matrices(self, M, x):
        """Les matrices des os d'étoffe qui, avec celles du corps, mènent la grille où le calcul l'a mise."""
        n = len(M)
        q = self.un
        peau = np.einsum("nk,fkij,nj->fni", np.concatenate([self.peau, self.peau]), M[:, :self.peau.shape[1]], q)
        nor = np.array([self.normales(a) for a in x])
        but = np.concatenate([x, x + nor * self.EPAIS], 1) - peau
        # Chaque os, d'abord : le tour et le déplacement raides qui suivent le mieux les points qu'il mène.
        k = self.W.shape[1]
        raides = np.zeros((n, k, 3, 4))
        for o in range(k):
            w = self.W[:self.n * 2, o]
            la = np.flatnonzero(w > 0.05)
            w = w[la] / w[la].sum()
            a, b = self.repos[la], x[:, la]
            ca, cb = (a * w[:, None]).sum(0), (b * w[None, :, None]).sum(1)
            na, nb = self.nor[la], nor[:, la]
            H = np.einsum("n,ni,fnj->fij", w, a - ca, b - cb[:, None]) + 0.05 ** 2 * np.einsum("n,ni,fnj->fij", w, na, nb)
            U, _, Vt = np.linalg.svd(H)
            D = np.zeros((n, 3, 3))
            D[:, 0, 0] = D[:, 1, 1] = 1
            D[:, 2, 2] = np.sign(np.linalg.det(np.einsum("fij,fjk->fik", U, Vt)))
            R = np.einsum("fji,fjk,flk->fil", Vt, D, U)
            raides[:, o, :, :3], raides[:, o, :, 3] = R, cb + np.einsum("fij,j->fi", R, self.places[o] - ca)
        plat = raides.transpose(0, 1, 3, 2).reshape(n, 4 * k, 3)
        droite = np.einsum("na,fni->fai", self.A, but) + self.doux[None, :, None] * plat
        r = np.einsum("ab,fbi->fai", self.inverse, droite).reshape(n, k, 4, 3).transpose(0, 1, 3, 2)
        r[..., 3] -= np.einsum("fkij,kj->fki", r[..., :3], self.places)
        return r


# ---------- Cuire les gestes ----------

def cuire(c, niveau=None, seulement=None):
    """Chaque geste, image par image, en matrices dans le repère d'Unity. `niveau` : un niveau de peau (ses sommets au repos, leurs os), qui
    dit où un corps abattu touche terre."""
    famille, drape, cuits = allures.Gestes(c.fiche["lance_m"]), Drape(c) if c.housse else None, []
    for nom, (duree, _, _, boucle) in famille.MESURES.items():
        if seulement and nom not in seulement:
            continue
        poses, cadence, vitesse, instant = allures.poses(famille, nom)
        M = np.array([c.matrices(p) for p in poses])
        if drape:
            drape.RAPPEL, drape.AIR, drape.PRISE = Drape.PESE.get(nom, (Drape.RAPPEL, Drape.AIR, Drape.PRISE))
            x, _ = drape.jouer(M, cadence, vitesse, boucle)
            M = np.concatenate([M, drape.matrices(M, x)], 1)
        if niveau is not None and nom in ("mort1", "mort2"):
            relever(c, M, niveau)
        mains = np.array([main_droite(c, m) for m in M])
        fers = np.array([fer(c, m) for m in M])
        k = round(instant * (len(M) - 1))
        ou = fers[k] if nom in ("frappe", "frappe2") else mains.mean(0)
        lignes = np.concatenate([VERS_UNITY @ M[..., :3] @ VERS_UNITY.T, (M[..., 3] @ VERS_UNITY.T)[..., None]], -1)
        cuits.append({"nom": nom, "matrices": lignes, "cadence": cadence, "vitesse": vitesse, "main": VERS_UNITY @ ou, "instant": instant})
    return cuits


def main_droite(c, m):
    ou = (np.asarray(POIGNET + DOIGTS * 0.07, float) * (-1, 1, 1)) * c.echelle + OFF
    r = m[c.rang["RightHand"]]
    return r[:, :3] @ ou + r[:, 3]


def fer(c, m):
    """La pointe de l'épée, si elle est là."""
    r = m[c.rang["Arme2"]]
    return r[:, :3] @ (c.repos["Arme2"] + V(0, 0, 0.90)) + r[:, 3] if np.abs(r).sum() > 0 else main_droite(c, m)


def relever(c, M, niveau):
    """Dans une chute, ce qui passerait sous terre remonte : le cheval, puis son homme, chacun d'un bloc."""
    p, os_, w = niveau["v"] @ VERS_UNITY, niveau["os"].astype(int), niveau["poids"] / 255.0
    un = np.column_stack([p, np.ones(len(p))])
    noms = np.array(c.noms)
    premier = noms[os_[:, 0]]
    siens = [*tenues.OS, "Fourreau"]
    d_homme, tenus = np.isin(premier, siens), np.isin(premier, TENUS)
    les = {True: [c.rang[o] for o in siens], False: [k for k, o in enumerate(c.noms) if o not in siens and o not in TENUS]}
    for f in range(len(M)):
        q = np.einsum("nk,nkij,nj->ni", w, M[f][os_], un)
        for homme in (False, True):
            la = d_homme if homme else ~d_homme & ~tenus
            bas = float(np.percentile(q[la, 2], 0.6))
            if bas < 0:
                M[f][les[homme], 2, 3] -= bas


# ---------- Tout ensemble ----------

def hauteur(c, niveau, cuits):
    """La hauteur d'un cavalier au repos, du sol au sommet du casque : le jeu choisit d'après elle le niveau de détail et la boîte d'ombre."""
    m = next(g for g in cuits if g["nom"] == "garde")["matrices"][0]
    tete = niveau["os"][:, 0] == c.rang["Head"]
    r = m[c.rang["Head"]]
    return float((niveau["v"][tete] @ r[:, :3].T + r[:, 3])[:, 1].max())


def fabriquer(ident, dossier, n):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    t0 = time.time()
    c = Cavalier(FICHES[ident])
    niveaux, pieces, places = faconner(c, c.fiche["niveaux"])
    ranges = [ranger(q) for q in niveaux]
    print(f"{ident} : façonné à {time.time() - t0:.0f} s", flush=True)
    noms = np.array(c.noms)[niveaux[0]["os"][:, 0, 0]]
    niveaux[0]["a_l_homme"] = (niveaux[0]["groupe"] == HOMME) | (niveaux[0]["groupe"] < 0) & np.isin(noms, tenues.OS)
    images = peindre_au_loin(peindre(c, pieces[0], niveaux[0], ranges[0], n), niveaux[0], places, n)
    sorties = dossier / "Corps~"
    corps.ecrire_image(corps.ecran(images["c"]), sorties / f"{ident}_c.jpg")
    corps.ecrire_image(images["n"], sorties / f"{ident}_n.jpg", 95)
    corps.ecrire_image(images["s"], sorties / f"{ident}_s.jpg")
    corps.ecrire_image(images["r"], sorties / f"{ident}_r.png")
    print(f"{ident} : peint à {time.time() - t0:.0f} s", flush=True)
    ecrire(c, dossier, ranges)
    print(f"{ident} : fini en {time.time() - t0:.0f} s", flush=True)


def ecrire(c, dossier, ranges):
    ident = c.fiche["id"]
    cuits = cuire(c, ranges[1])
    gestes_de_guerre.ecrire(dossier / "Corps" / f"{ident}.corps", {"id": ident, "taille_m": round(hauteur(c, ranges[0], cuits), 3)}, c.tetes, ranges, cuits, soldats.empreintes(dossier, ident), c.noms)


def recuire(ident, dossier):
    """Ses gestes seuls : le corps et les images restent ce qu'ils étaient."""
    import planches
    ecrire(Cavalier(FICHES[ident]), dossier, planches.relire_niveaux(dossier / "Corps" / f"{ident}.corps"))


def principal():
    lecteur = argparse.ArgumentParser(description="Prépare les cavaliers pour les batailles.")
    lecteur.add_argument("--corps", help="un seul, ou plusieurs séparés par des virgules")
    lecteur.add_argument("--gestes", action="store_true", help="recuit les gestes dans le fichier déjà écrit, sans refaire le corps")
    lecteur.add_argument("--vers", type=Path, default=soldats.BATAILLE, help="le dossier qui reçoit Corps/ et Corps~/")
    lecteur.add_argument("--image", type=int, default=1024, help="le côté des images, pour un essai rapide")
    a = lecteur.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    for ident in a.corps.split(",") if a.corps else FICHES:
        if ident not in FICHES:
            raise SystemExit(f"cavalier inconnu : {ident}")
        if a.gestes:
            recuire(ident, a.vers.resolve())
        else:
            fabriquer(ident, a.vers.resolve(), a.image)


if __name__ == "__main__":
    principal()
