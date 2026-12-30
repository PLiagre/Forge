"""Ce qu'un soldat porte de dur : casques, armes d'hast, épées, arbalète, arc, écus. Des maillages dessinés point par point.

Une `Piece` se dessine à quatre niveaux de détail. Chaque face dit sa matière et son îlot : une place dans une feuille à plat, en
mètres, la même à tous les niveaux ; l'atlas ne pose donc que les îlots du premier, et les autres suivent. Chaque sommet dit où il est
dans la matière (le fil du bois suit son troisième axe) et s'il est vif : l'arête d'une lame, le bord usé d'une tôle.

Une arme se dessine dans son repère : z le long d'elle, de son talon vers sa pointe, et −y du côté qui travaille. Un écu : z vers le
chef, −y devant. Ce qui tient au corps se dessine en place, sur l'homme de référence au repos.
"""

from __future__ import annotations

import math

import numpy as np

import gestes
from gestes import REPOS, repere, rx, ry, rz, unite
from tenues import ACIER, BOIS, CORDE, CUIR, ECU, LAITON, LIVREE, MAILLES, SECONDE, TOILE, courbe

V = lambda *c: np.array(c, float)
TAU = 2 * math.pi


class Piece:
    """Un objet dur, porté par un os. `souple` : un second os et sa part, sommet par sommet, pour une corde ou un bras d'arc."""

    def __init__(self, nom, os_, densite=1.0):
        self.nom, self.os, self.densite = nom, os_, densite
        self.points, self.matiere_, self.poids = [], [], []
        self.faces, self.uv, self.ilots, self.matieres, self.lisses = [], [], [], [], []
        self.graver = None  # ce que la peinture y ajoute de fin : des points dans la matière, rend leur relief (m) et leur ombre (0 à 1)

    def nappe(self, p, uv, matiere, ilot, dehors, ferme=False, lisse=42.0, vif=None, dans=None, souple=None):
        """Une nappe de m rangs de n points, et leur place à plat (n + 1 par rang si elle se referme). `dehors` : un point ou une
        droite (deux points) que ses faces fuient, ou une direction (`("vers", d)`) qu'elles regardent."""
        p = np.asarray(p, float)
        m, n = p.shape[:2]
        base = len(self.points)
        self.points += list(p.reshape(-1, 3))
        d = np.asarray(p if dans is None else dans, float).reshape(-1, 3)
        k = np.zeros(m * n) if vif is None else np.broadcast_to(np.asarray(vif, float).reshape(m, -1), (m, n)).ravel()
        self.matiere_ += [(*a, b) for a, b in zip(d, k)]
        self.poids += [None] * (m * n) if souple is None else list(souple)
        uv = np.asarray(uv, float)
        faces, plats = [], []
        for i in range(m - 1):
            for j in range(n if ferme else n - 1):
                a, b = (j + 1) % n, j + 1
                faces.append([base + i * n + j, base + i * n + a, base + (i + 1) * n + a, base + (i + 1) * n + j])
                plats.append([uv[i, j], uv[i, b], uv[i + 1, b], uv[i + 1, j]])
        self._poser(faces, plats, matiere, ilot, dehors, lisse)
        return base

    def _poser(self, faces, plats, matiere, ilot, dehors, lisse):
        q = np.array(self.points)
        somme = 0.0
        for f in faces:
            c = q[f]
            nor = np.cross(c[2] - c[0], c[-1] - c[1]) if len(f) == 4 else np.cross(c[1] - c[0], c[2] - c[0])
            m = c.mean(0)
            if isinstance(dehors, tuple) and isinstance(dehors[0], str):
                fuite = np.asarray(dehors[1], float)
            elif np.ndim(dehors) == 2:
                a, b = np.asarray(dehors[0], float), np.asarray(dehors[1], float)
                fuite = m - a - (b - a) * ((m - a) @ (b - a) / ((b - a) @ (b - a)))
            else:
                fuite = m - np.asarray(dehors, float)
            somme += nor @ fuite
        for f, u in zip(faces, plats):
            # Un quadrilatère pincé en triangle perd son côté nul.
            garde = [k for k in range(len(f)) if np.linalg.norm(q[f[k]] - q[f[k - 1]]) > 1e-7]
            if len(garde) < 3:
                continue
            f, u = [f[k] for k in garde], [u[k] for k in garde]
            if somme < 0:
                f, u = f[::-1], u[::-1]
            self.faces.append(f)
            self.uv.append(np.array(u))
            self.ilots.append(ilot)
            self.matieres.append(matiere)
            self.lisses.append(lisse)

    def gaine(self, anneaux, hauteurs, large, matiere, ilot, dehors, lisse=42.0, vif=None, bouts=(True, True), dans=None, souple=None):
        """Un tube : des anneaux fermés de même nombre de points, étalés en un ruban large de `large`, chacun à sa hauteur."""
        a = np.asarray(anneaux, float)
        m, n = a.shape[:2]
        u = np.linspace(0, large, n + 1)
        uv = np.stack([np.tile(u, (m, 1)), np.repeat(np.asarray(hauteurs, float)[:, None], n + 1, 1)], -1)
        base = self.nappe(a, uv, matiere, ilot, dehors, True, lisse, vif, dans, souple)
        for bout, k in ((bouts[0], 0), (bouts[1], m - 1)):
            if not bout or np.linalg.norm(a[k] - a[k].mean(0), axis=1).max() < 1e-4:
                continue
            c = len(self.points)
            self.points.append(a[k].mean(0))
            d = np.array([self.matiere_[base + k * n + j] for j in range(n)])
            self.matiere_.append(tuple(d.mean(0)))
            self.poids.append(None if souple is None else souple[k * n])
            faces = [[base + k * n + j, base + k * n + (j + 1) % n, c] for j in range(n)]
            plats = [[uv[k, j], uv[k, j + 1], (uv[k, j] + uv[k, j + 1]) / 2] for j in range(n)]
            vers = a[k].mean(0) - a[1 if k == 0 else m - 2].mean(0)
            self._poser(faces, plats, matiere, ilot, ("vers", vers), 10.0)

    def boite(self, centre, axes, demi, matiere, ilot, biseau=0.0, dans=None):
        """Une boîte, ses arêtes abattues de `biseau` : un tube carré à huit pans et deux bouts."""
        c, a, (x, y, z) = np.asarray(centre, float), np.asarray(axes, float), demi
        b = min(biseau, x * 0.8, y * 0.8)
        tour = [(-x + b, -y), (x - b, -y), (x, -y + b), (x, y - b), (x - b, y), (-x + b, y), (-x, y - b), (-x, -y + b)] if b > 0 else [(-x, -y), (x, -y), (x, y), (-x, y)]
        rangs = [-z, z] if b <= 0 else [-z, -z + b, z - b, z]
        anneaux = []
        for k, h in enumerate(rangs):
            f = 1 - (b / max(x, y) if b > 0 and k in (0, len(rangs) - 1) else 0)
            anneaux.append([c + a.T @ V(px * f, py * f, h) for px, py in tour])
        large = 2 * (sum(math.dist(tour[k], tour[k - 1]) for k in range(len(tour)))) / 2
        self.gaine(anneaux, [h - rangs[0] for h in rangs], large, matiere, ilot, (c - a[2], c + a[2]), 30.0, dans=dans)

    def placer(self, tour, ou):
        """Tourne puis pose toute la pièce."""
        self.points = [np.asarray(tour) @ p + np.asarray(ou, float) for p in self.points]
        return self

    def joindre(self, autre):
        base = len(self.points)
        self.points += autre.points
        self.matiere_ += autre.matiere_
        self.poids += autre.poids
        self.faces += [[k + base for k in f] for f in autre.faces]
        self.uv, self.ilots = self.uv + autre.uv, self.ilots + autre.ilots
        self.matieres, self.lisses = self.matieres + autre.matieres, self.lisses + autre.lisses
        return self


def rond(c, u, w, ru, rw, n, tour=0.0):
    """Un anneau de n points dans le plan (u, w)."""
    a = np.arange(n) * TAU / n + tour
    return np.asarray(c, float) + np.outer(np.cos(a) * ru, u) + np.outer(np.sin(a) * rw, w)


def fut(p, z, rayons, n, matiere, ilot, pli=None, plat=1.0, bouts=(True, True), lisse=60.0, gros=1.0, loin=False):
    """Une pièce ronde le long de z ; `pli` : sa feuille se replie tous les tant de mètres, elle ne coûte pas plus à l'atlas ; `loin` :
    elle s'y étire au lieu de s'y replier, pour s'épargner ses anneaux."""
    X, Y = V(1, 0, 0), V(0, 1, 0)
    z, r = np.asarray(z, float), np.asarray(rayons, float) * gros
    if pli and loin:
        hauteurs = (z - z[0]) / (z[-1] - z[0]) * pli
    elif pli:
        coupes = np.arange(z[0] + pli, z[-1] - 1e-6, pli)
        tous = np.unique(np.round(np.concatenate([z, coupes]), 6))
        r = np.interp(tous, z, r)
        z = tous
        h = (z - z[0]) / pli
        hauteurs = np.where(np.floor(h + 1e-6) % 2 == 0, h - np.floor(h + 1e-6), 1 - (h - np.floor(h + 1e-6))) * pli
    else:
        hauteurs = z - z[0]
    anneaux = [rond((0, 0, zz), X, Y, rr, rr * plat, n, math.pi / n) for zz, rr in zip(z, r)]
    p.gaine(anneaux, hauteurs, TAU * float(np.max(rayons)) * (1 + plat) / 2, matiere, ilot, ((0, 0, 0), (0, 0, 1)), lisse, bouts=bouts)


def lame(p, profil, ilot, matiere=ACIER, arete=0.0045, milieu=None, dos=False, axe_x=V(1, 0, 0), axe_y=V(0, 1, 0), pointe=True):
    """Une lame le long de z : pour chaque hauteur, ses deux bords (x) et la demi-épaisseur de son arête. `dos` : un seul tranchant, −x."""
    lignes = np.array(profil, float)
    z, g, d = lignes[:, 0], lignes[:, 1], lignes[:, 2]
    e = lignes[:, 3] if lignes.shape[1] > 3 else np.full(len(z), arete)
    m = (g + d) / 2 if milieu is None else np.interp(z, *np.array(milieu, float).T)
    large = float((d - g).max())
    for s in (-1, 1):
        rangs = [[zz * V(0, 0, 1) + axe_x * gg, zz * V(0, 0, 1) + axe_x * mm + axe_y * s * ee, zz * V(0, 0, 1) + axe_x * dd] for zz, gg, mm, dd, ee in zip(z, g, m, d, e)]
        uv = [[(gg - g.min(), zz - z[0]), (mm - g.min(), zz - z[0]), (dd - g.min(), zz - z[0])] for zz, gg, mm, dd in zip(z, g, m, d)]
        # Les deux faces partagent leur feuille : elles se ressemblent.
        p.nappe(rangs, uv, matiere, ilot, ("vers", axe_y * s), lisse=18.0, vif=[(1.0, 0.0, 0.25 if dos else 1.0)] * len(z))
    return large


# ---------- Les casques ----------

def chapel(n):
    """Un chapel de fer : une calotte à arête, un bord rabattu qui fait le tour, ses rivets et sa jugulaire."""
    p = Piece("chapel", "Head", 1.15)
    pans = (28, 16, 10, 7)[n]
    # Le rayon, en part de la base de la calotte, et la hauteur ; puis le bord, en mètres au-delà d'elle.
    calotte = [(0.0, 0.112), (0.20, 0.1095), (0.42, 0.100), (0.62, 0.084), (0.79, 0.061), (0.91, 0.034), (0.975, 0.012), (1.0, 0.0)]
    bord = [(0.006, -0.0045), (0.020, -0.010), (0.040, -0.0205), (0.058, -0.0315), (0.0655, -0.036)]
    dessous = [(0.0680, -0.0395), (0.0655, -0.0425), (0.040, -0.0275), (0.012, -0.0145), (-0.004, 0.006)]
    if n == 1:
        calotte, bord, dessous = [calotte[k] for k in (0, 2, 4, 6, 7)], [bord[k] for k in (1, 4)], [dessous[k] for k in (0, 1, 4)]
    elif n == 2:
        calotte, bord, dessous = [calotte[k] for k in (0, 3, 5, 7)], [bord[4]], [dessous[4]]
    elif n == 3:
        calotte, bord, dessous = [calotte[k] for k in (0, 3, 7)], [bord[4]], []
    ax, ay = 0.1045, 0.1255
    a = np.arange(pans + 1) * TAU / pans  # 0 : devant

    def rang(rx_, ry_, h, arete=0.0, tombe=0.0):
        r = []
        for t in a[:-1]:
            x, y = math.sin(t) * rx_, -math.cos(t) * ry_
            crete = arete * math.exp(-(math.sin(t) / 0.13) ** 2)
            cote = abs(math.sin(t)) ** 2
            r.append((x, y * (1 + crete * 2.2), h + crete + tombe * (cote - 0.45)))
        return r
    rangs = [rang(ax * r, ay * r, h, 0.0075 * (1 - (1 - h / 0.112) ** 3) if h < 0.112 else 0.0075) for r, h in calotte]
    rangs += [rang(ax + d, ay + d, h, 0, -0.010 * d / 0.06) for d, h in bord]
    longs = np.concatenate([[0], np.cumsum([math.dist((ay * q[0], q[1]), (ay * r[0], r[1])) for q, r in zip(calotte, calotte[1:])])])
    longs = list(longs) + [longs[-1] + math.hypot(d, h) for d, h in bord]
    uv = [[(l * math.sin(t), l * math.cos(t)) for t in a] for l in longs]
    vif = [[0.0]] * (len(rangs) - 1) + [[1.0]]
    p.nappe(rangs, uv, ACIER, "dessus", (0, 0, -0.10), True, 50.0, vif)
    if dessous:
        d2 = [bord[-1], *dessous]
        rangs = [rang(ax + d, ay + d, h, 0, -0.010 * max(d, 0) / 0.06) for d, h in d2]
        l2 = [ay + d for d, _ in d2]
        p.nappe(rangs, [[(l * math.sin(t), l * math.cos(t)) for t in a] for l in l2], ACIER, "dessous", (0, 0, 0.4), True, 50.0, [[1.0], [1.0]] + [[0.0]] * (len(d2) - 2))
    p.graver = graver_le_chapel
    return p.placer(rx(-8.0), V(0, 0.013, 1.6440))


def graver_le_chapel(q):
    """Le bandeau qui tient la calotte au bord, ses rivets, et l'ourlet roulé du bord."""
    x, y, z = q.T
    a, r = np.arctan2(x, -y), np.hypot(x / 0.1045, y / 0.1255)
    calotte = z > 0.0005
    bande = np.where(calotte, np.clip((0.0255 - z) / 0.0015, 0, 1), 0)
    pas = TAU / 18
    d = np.hypot(((a / pas + 0.5) % 1 - 0.5) * pas * 0.112, z - 0.0135)
    rivet = np.where(calotte, np.sqrt(np.clip(1 - (d / 0.0046) ** 2, 0, 1)), 0)
    loin = np.hypot(x, y) - np.hypot(np.sin(a) * 0.1045, np.cos(a) * 0.1255)
    ourlet = np.where(~calotte, np.exp(-((loin - 0.0625) / 0.0030) ** 2), 0)
    joint = np.where(calotte, np.exp(-((z - 0.0265) / 0.0016) ** 2) + np.exp(-((d - 0.0056) / 0.0014) ** 2) * 0.7, np.exp(-(loin / 0.0035) ** 2))
    return 0.0011 * bande + 0.0022 * rivet + 0.0016 * ourlet, 0.65 * joint


def tube(p, points, rayons, n, matiere, ilot, haut=(0, 0, 1), plats=None, lisse=60.0, bouts=(True, True), souple=None, ferme=False, dans=None):
    """Une tige qui suit une ligne de points ; `plats` : le rayon en travers, dans le plan de `haut`. `souple` : par point, ses os et leurs parts."""
    q = np.asarray(points, float)
    m = len(q)
    r = np.broadcast_to(np.asarray(rayons, float), (m,))
    s = r if plats is None else np.broadcast_to(np.asarray(plats, float), (m,))
    avant, apres = (np.roll(q, 1, 0), np.roll(q, -1, 0)) if ferme else (np.vstack([q[:1], q[:-1]]), np.vstack([q[1:], q[-1:]]))
    anneaux = []
    for k in range(m):
        t = unite(apres[k] - avant[k])
        u = np.asarray(haut, float) - t * (np.asarray(haut, float) @ t)
        u = unite(u) if np.linalg.norm(u) > 1e-6 else unite(np.cross(t, [1.0, 0, 0]))
        anneaux.append(rond(q[k], u, np.cross(t, u), s[k], r[k], n, math.pi / n))
    long_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    large = TAU * float(max(r.max(), s.max()))
    base = len(p.points)
    for k in range(m if ferme else m - 1):
        # Chaque tronçon fuit sa propre ligne : une tige courbe garde ses faces dehors.
        a, b = k, (k + 1) % m
        l = long_[k], long_[k] + np.linalg.norm(q[b] - q[a])
        poids_ = None if souple is None else [souple[a]] * n + [souple[b]] * n
        d = None if dans is None else [dans[a]] * n + [dans[b]] * n
        p.gaine([anneaux[a], anneaux[b]], l, large, matiere, ilot, (q[a], q[b]), lisse, bouts=(not ferme and k == 0 and bouts[0], not ferme and k == m - 2 and bouts[1]), souple=poids_, dans=d)
    return base


def bascinet(n):
    """Un bassinet léger, sans visière : une coque pointue, la pointe un peu en arrière, qui descend sur les oreilles et la nuque."""
    p = Piece("bassinet", "Head", 0.90)
    cotes = [(0, 13, 26, 37, 46, 54, 62, 71, 84, 100, 120, 140, 160, 180), (0, 26, 44, 60, 78, 112, 146, 180), (0, 44, 72, 125, 180), (0, 62, 125, 180)][n]
    a = np.radians([-c for c in cotes[:0:-1]][1:] + list(cotes))  # de l'arrière à l'arrière par la droite, le devant, la gauche
    # Du haut jusqu'au front, tous les angles descendent ensemble ; au-dessous, chacun jusqu'à son bord.
    hauts = [(0.0, 0.05, 0.14, 0.28, 0.46, 0.70, 1.0), (0.0, 0.12, 0.34, 0.66, 1.0), (0.0, 0.32, 1.0), (0.0, 0.40, 1.0)][n]
    bas = [(0.35, 0.70, 1.0), (0.50, 1.0), (1.0,), (1.0,)][n]
    FRONT = 1.6385
    rangs, plat = [], []
    for etage, e in [("haut", e) for e in hauts] + [("bas", e) for e in bas]:
        rang, uv = [], []
        for t in a:
            z = POINTE_DU_BASCINET - (POINTE_DU_BASCINET - FRONT) * e if etage == "haut" else FRONT - max(0.0, FRONT - bord_du_bascinet(t)) * e
            rang.append(coque_du_bascinet(t, z))
            l = 0.012 + 0.98 * (POINTE_DU_BASCINET - z) if z < POINTE_DU_BASCINET - 1e-6 else 0.0
            uv.append((l * math.sin(t * 0.93), l * math.cos(t * 0.93)))
        rangs.append(rang)
        x, y = uv[0]
        plat.append(uv + [(-x, y)])  # l'arrière se ferme, sa feuille reste ouverte
    p.nappe(rangs, plat, ACIER, "coque", (0, 0.01, 1.60), True, 55.0, [[0.0]] * (len(rangs) - 1) + [[1.0]])
    if n < 2:
        dedans = [V(*q) * V(0.955, 0.955, 1) + V(0, 0.0006, 0.004) for q in rangs[-1]]
        u = np.linspace(0, 0.55, len(a) + 1)
        p.nappe([rangs[-1], dedans], [[(k, 0) for k in u], [(k, 0.007) for k in u]], ACIER, "ourlet", ("vers", V(0, 0, -1)), True, 50.0, [[1.0], [0.3]])
    p.graver = graver_le_bascinet
    return p


POINTE_DU_BASCINET = 1.788
BORD_DU_BASCINET = (0, 26, 40, 48, 56, 64, 74, 90, 130, 180), (1.6385, 1.6365, 1.6290, 1.6090, 1.5720, 1.5330, 1.5080, 1.5020, 1.5010, 1.4960)


def bord_du_bascinet(t):
    """Jusqu'où descend la coque, selon l'angle autour de la tête, nul devant."""
    return float(np.interp(abs(math.degrees(t)), *BORD_DU_BASCINET))


def coque_du_bascinet(t, z):
    """Un point de la coque : l'angle, la hauteur. Le front tombe plus droit que la nuque."""
    h = (POINTE_DU_BASCINET - z) / (POINTE_DU_BASCINET - 1.610)
    g = h * (1 + 0.30 * max(0.0, math.cos(t)) ** 1.5)
    r = float(np.interp(g, (0, 0.03, 0.10, 0.22, 0.38, 0.58, 0.80, 1.0, 1.30, 1.62), (0.0, 0.085, 0.235, 0.435, 0.640, 0.830, 0.955, 1.0, 0.985, 0.955)))
    recule = 0.034 * max(0.0, 1 - h) ** 1.5 + 0.010
    arete = 0.0040 * math.exp(-(t / 0.16) ** 2) * min(1.0, h * 2.2)
    return V(math.sin(t) * 0.0985 * r, -math.cos(t) * (0.1150 * r + arete) + recule, z)


def graver_le_bascinet(q):
    """La bordure rivée de l'ouverture et de la nuque, et l'arête du front."""
    x, y, z = q.T
    a = np.arctan2(x, -(y - 0.010))
    c = np.abs(np.degrees(a))
    bas = np.interp(c, *BORD_DU_BASCINET)
    pente = np.abs(np.interp(c + 1.0, *BORD_DU_BASCINET) - bas) / 0.0019
    loin = (z - bas) / np.sqrt(1 + pente ** 2)
    bande = np.clip((0.0130 - loin) / 0.0012, 0, 1)
    long_ = np.where(c < 40, a * 0.112, np.where(c > 76, a * 0.112, z))
    d = np.hypot(((long_ / 0.0235 + 0.5) % 1 - 0.5) * 0.0235, loin - 0.0066)
    rivet = np.sqrt(np.clip(1 - (d / 0.0036) ** 2, 0, 1))
    joint = np.exp(-((loin - 0.0140) / 0.0014) ** 2) + 0.7 * np.exp(-((d - 0.0045) / 0.0012) ** 2)
    return 0.0010 * bande + 0.0017 * rivet, 0.60 * joint


def cerveliere(n):
    """Une cervelière : une calotte ronde, d'une seule tôle, posée sur la coiffe de mailles, un ourlet roulé au bord."""
    p = Piece("cervelière", "Head", 1.10)
    pans = (26, 14, 9, 6)[n]
    calotte = [(0.0, 0.1000), (0.24, 0.0972), (0.47, 0.0880), (0.67, 0.0735), (0.83, 0.0540), (0.945, 0.0290), (0.995, 0.0040), (1.004, -0.0100)]
    bord = [(1.030, -0.0125), (1.034, -0.0170), (1.012, -0.0205), (0.960, -0.0100), (0.930, 0.0200)]
    if n:
        calotte, bord = [calotte[k] for k in ((0, 2, 4, 5, 7), (0, 3, 5, 7), (0, 3, 7))[n - 1]], [bord[k] for k in ((1, 4), (1,), ())[n - 1]]
    ax, ay = 0.0950, 0.1170
    a = np.arange(pans + 1) * TAU / pans
    rangs = [[(math.sin(t) * ax * r, -math.cos(t) * ay * r, h) for t in a[:-1]] for r, h in calotte + bord]
    longs = np.concatenate([[0], np.cumsum([math.hypot(ay * (r - q), h - g) for (q, g), (r, h) in zip(calotte + bord, (calotte + bord)[1:])])])
    vif = [[0.0]] * len(calotte) + [[1.0], [0.7], [0.3], [0.0], [0.0]][:len(bord)]
    # Le dessus se déplie en rosace ; ce qui rentre sous l'ourlet repart d'une place à soi.
    k = len(calotte) + (min(2, len(bord)))
    p.nappe(rangs[:k], [[(l * math.sin(t), l * math.cos(t)) for t in a] for l in longs[:k]], ACIER, "dessus", (0, 0, -0.10), True, 50.0, vif[:k])
    if len(rangs) > k:
        p.nappe(rangs[k - 1:], [[(l * math.sin(t), l * math.cos(t)) for t in a] for l in [longs[k - 1] - (l - longs[k - 1]) for l in longs[k - 1:]]], ACIER, "dessous", (0, 0, 0.4), True, 50.0, vif[k - 1:])
    p.graver = graver_une_cerveliere
    return p.placer(rx(-9.0), V(0, 0.010, 1.6300))


def graver_une_cerveliere(q):
    """L'ourlet du bord, les rivets de la coiffe matelassée, les coups de marteau du batteur."""
    x, y, z = q.T
    a = np.arctan2(x, -y)
    pas = TAU / 20
    d = np.hypot(((a / pas + 0.5) % 1 - 0.5) * pas * 0.105, z - 0.0060)
    rivet = np.sqrt(np.clip(1 - (d / 0.0034) ** 2, 0, 1))
    martele = np.sin(x * 260 + 3 * np.sin(y * 190)) * np.sin(y * 240 + 3 * np.sin(z * 210))
    joint = np.exp(-((z + 0.0105) / 0.0014) ** 2) + 0.7 * np.exp(-((d - 0.0044) / 0.0012) ** 2)
    return 0.0016 * rivet + 0.00022 * martele * (z > 0.012), 0.60 * joint


def genouilleres(n):
    """Deux coques d'acier sur les genoux, qui tournent un peu plus loin dehors, une courroie au creux du jarret. Elles se partagent entre la
    cuisse et la jambe."""
    p = Piece("genouillères", "LeftLeg", 0.80)
    if n == 3:
        return [p]
    pans, tours = (14, 8, 5)[n], ((0.0, 0.36, 0.68, 0.90, 1.0), (0.0, 0.62, 1.0), (0.0, 1.0))[n]
    a = np.arange(pans + 1) * TAU / pans
    g, rayon = REPOS["LeftLeg"], 0.0775  # celui des chausses, plis compris
    for s, cote in ((1, "Left"), (-1, "Right")):
        moitie = [(cote + "Leg", 0.5), (cote + "UpLeg", 0.5)]
        rangs, plats = [], []
        for r in tours:
            rang = []
            for t in a[:-1]:
                cap = r * math.sin(t)
                tourne, bombe = math.radians(90 if cap > 0 else 74) * cap, 0.0150 * math.sqrt(1 - r * r) + 0.0040 * math.exp(-(cap / 0.15) ** 2) * (1 - r * r)
                rang.append(V(s * (g[0] + (rayon + bombe) * math.sin(tourne)), g[1] - (rayon + bombe) * math.cos(tourne), g[2] + 0.0670 * r * math.cos(t)))
            rangs.append(rang)
            plats.append([(0.115 * r * math.sin(t), 0.080 * r * math.cos(t)) for t in a])
        vif = [[0.0]] * (len(tours) - 1) + [[1.0]]
        p.nappe(rangs, plats, ACIER, "coque", ("vers", V(0, -1, 0)), True, 50.0, vif, souple=[moitie] * (pans * len(tours)))
        if n < 2:
            arc = np.radians(np.linspace(78, 294, (10, 6)[n]))
            ligne = [V(s * (g[0] + rayon * math.sin(t)), g[1] - rayon * math.cos(t), g[2] - 0.004) for t in arc]
            haut_ = [[q + V(0, 0, h) for h in (-0.0085, 0.0085)] for q in ligne]
            longs = np.concatenate([[0], np.cumsum([math.dist(b, c) for b, c in zip(ligne, ligne[1:])])])
            p.nappe(haut_, [[(0, l), (0.017, l)] for l in longs], CUIR, "courroie", V(s * g[0], g[1], g[2]), lisse=60.0, souple=[moitie] * (2 * len(ligne)))
    return [p]


# ---------- Les armes d'hast ----------

def pique(n):
    """La pique d'une milice : 2,6 m, un fer en feuille à douille, un talon ferré. L'origine est à son talon."""
    p = Piece("pique", "Arme", 0.62)
    pans, gros = (8, 6, 4, 3)[n], (1.0, 1.0, 1.35, 2.1)[n]
    fut(p, [0.045, 1.2, 2.24], [0.0170, 0.0168, 0.0142], pans, BOIS, "hampe", pli=0.55, loin=n > 1, bouts=(n > 1, False), gros=gros)
    if n < 2:
        fut(p, [0.0, 0.012, 0.085], [0.0065, 0.0165, 0.0192], pans, ACIER, "talon", bouts=(True, False))
        fut(p, [2.205, 2.225, 2.31, 2.372], [0.0188, 0.0186, 0.0150, 0.0088], pans, ACIER, "douille", bouts=(True, False))
    feuille = [(2.330, -0.0085, 0.0085, 0.0085), (2.366, -0.0165, 0.0165, 0.0072), (2.400, -0.0245, 0.0245, 0.0062), (2.432, -0.0272, 0.0272, 0.0056), (2.490, -0.0225, 0.0225, 0.0050), (2.555, -0.0118, 0.0118, 0.0038), (2.600, 0.0, 0.0, 0.0)]
    if n:
        feuille = [feuille[k] for k in ((0, 2, 3, 5, 6), (0, 3, 6), (0, 3, 6))[n - 1]]
        feuille = [(z, a * (1, 1.15, 1.7)[n - 1], b * (1, 1.15, 1.7)[n - 1], e * (1, 1.3, 1.6)[n - 1]) for z, a, b, e in feuille]
        if n > 1:
            feuille[0] = (2.24, *feuille[0][1:])
    lame(p, feuille, "fer")
    return p


def fer_plat(p, lignes, ilot, gros=lambda y, z: (y, z)):
    """Un fer large et plat, dans le plan de l'arme. `lignes` : du dos au tranchant, des rangs de points (y, z) et la demi-épaisseur du fer sur
    chacun ; nulle, les deux faces s'y rejoignent. `gros` : où va chaque point d'un fer grossi pour être vu de loin ; sa feuille reste la même."""
    m = len(lignes)
    for s in (-1, 1):
        rangs = [[V(s * e, *gros(y, z)) for y, z in ligne] for ligne, e in lignes]
        plats = [[(y, z) for y, z in ligne] for ligne, _ in lignes]
        p.nappe(rangs, plats, ACIER, ilot, ("vers", V(s, 0, 0)), lisse=24.0, vif=[[1.0 if e == 0 else 0.0] for _, e in lignes])
    # Le dos du fer, là où il a de l'épaisseur.
    ligne, e = lignes[0]
    if e > 0 and m:
        l = np.concatenate([[0], np.cumsum([math.dist(a, b) for a, b in zip(ligne, ligne[1:])])])
        p.nappe([[V(-e, *gros(y, z)) for y, z in ligne], [V(e, *gros(y, z)) for y, z in ligne]], [[(k, 0) for k in l], [(k, 2 * e) for k in l]], ACIER, ilot + ", dos", ("vers", V(0, 1, 0)), lisse=20.0, vif=[[0.5], [0.5]])


def hache_d_armes(n):
    """La hache d'un homme d'armes à pied, 1,86 m : un fer courbe, un marteau à pointes derrière, une dague au bout, une rondelle devant la main,
    des attelles le long du bois. L'origine est à la pointe de son talon."""
    p = Piece("hache", "Arme", 0.72)
    pans, gros = (8, 6, 4, 3)[n], (1.0, 1.0, 1.3, 2.0)[n]
    fut(p, [0.11 if n > 1 else 0.146, 0.60, 1.10, 1.60], [0.0165, 0.0172, 0.0172, 0.0165], pans, BOIS, "hampe", pli=0.55, loin=n > 0, bouts=(n > 1, False), gros=gros)
    if n < 2:
        fut(p, [0.0, 0.085, 0.092, 0.150], [0.0006, 0.0105, 0.0195, 0.0190], 4 if n else 6, ACIER, "talon", bouts=(False, False), lisse=25.0)
        fut(p, [1.245, 1.250, 1.262], [0.0170, 0.0480, 0.0200], (12, 8)[n], ACIER, "rondelle", bouts=(False, False), lisse=35.0)
    if n == 0:
        for s in (-1, 1):
            p.boite((s * 0.0176, 0, 1.410), np.eye(3), (0.0021, 0.0075, 0.145), ACIER, "attelle")
    # La douille, d'un seul bloc ; le fer devant ; le marteau derrière.
    g = (1.0, 1.0, 1.15, 1.5)[n]
    p.boite((0, 0, 1.612), np.eye(3), (0.0200 * g, 0.0225 * g, 0.058), ACIER, "douille", biseau=0.0045 if n == 0 else 0.0)
    a = np.linspace(-1, 1, (7, 5, 3, 3)[n])
    fil = [(-0.128 - 0.020 * math.cos(t * 1.35), 1.618 + 0.105 * t) for t in a]
    col = [(-0.020, 1.618 + 0.026 * t) for t in a]
    entre_ = lambda u: [(c[0] + (f[0] - c[0]) * u, c[1] + (f[1] - c[1]) * (u ** 2.1)) for c, f in zip(col, fil)]
    parts = [((0.0, 0.0080), (0.42, 0.0062), (0.80, 0.0042), (1.0, 0.0)), ((0.0, 0.0085), (0.55, 0.0060), (1.0, 0.0)), ((0.0, 0.0110), (1.0, 0.0)), ((0.0, 0.0140), (1.0, 0.0))][n]
    fer_plat(p, [(entre_(u), e) for u, e in parts], "fer", lambda y, z: (y * g, 1.618 + (z - 1.618) * g))
    if n < 3:
        p.boite((0, 0.0475 * g, 1.618), np.array([[1.0, 0, 0], [0, 0, 1.0], [0, 1.0, 0]]), (0.0165 * g, 0.0175 * g, 0.0275), ACIER, "marteau", biseau=0.0045 if n == 0 else 0.0)
        if n < 2:
            for x, z in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                c = V(x * 0.0085, 0.0745, 1.618 + z * 0.0090)
                base = [c + V(u * 0.0078, 0, w * 0.0082) for u, w in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                p.nappe([base, [c + V(0, 0.0165, 0)] * 4], [[(k * 0.0156, 0) for k in range(5)], [(k * 0.0156, 0.018) for k in range(5)]], ACIER, "pointes", c - V(0, 0.01, 0), True, 10.0, [[0.0], [1.0]])
    pointe = [(1.655, -0.0130, 0.0130, 0.0130), (1.700, -0.0105, 0.0105, 0.0105), (1.862, 0.0, 0.0, 0.0)]
    pointe = pointe if n < 2 else [pointe[0], pointe[2]]
    lame(p, [(z, x * g, y * g, e * g) for z, x, y, e in pointe], "dague")
    p.graver = graver_une_hache
    return p


def graver_une_hache(q):
    """Un poinçon ajouré au milieu du fer, un filet le long de son tranchant, les clous des attelles."""
    x, y, z = q.T
    au_fer = (y < -0.028) & (z > 1.45)
    d = np.hypot(y + 0.072, z - 1.618)
    a = np.arctan2(z - 1.618, y + 0.072)
    trefle = d - 0.0095 * (1 + 0.30 * np.cos(3 * a))
    trou = np.where(au_fer, np.clip(-trefle / 0.0012 + 0.5, 0, 1), 0)
    filet = np.where(au_fer, np.exp(-((np.hypot(y + 0.036, z - 1.618) - 0.098) / 0.0014) ** 2), 0)
    attelle = (np.abs(x) > 0.0150) & (z > 1.26) & (z < 1.56)
    clou = np.where(attelle, np.clip(1 - (np.hypot(y, ((z / 0.070 + 0.5) % 1 - 0.5) * 0.070) / 0.0042) ** 2, 0, 1) ** 0.5, 0)
    return -0.0030 * trou - 0.0008 * filet + 0.0014 * clou, np.clip(1.2 * trou + 0.5 * filet, 0, 1.3)


def vouge(n):
    """La vouge, 2,2 m : un grand couteau au dos droit, au tranchant courbe, qui finit en pointe, pris au bois par deux douilles. L'origine est à
    son talon."""
    p = Piece("vouge", "Arme", 0.66)
    pans, gros = (8, 6, 4, 3)[n], (1.0, 1.0, 1.3, 2.0)[n]
    fut(p, [0.030, 0.90, 1.905], [0.0172, 0.0176, 0.0160], pans, BOIS, "hampe", pli=0.55, loin=n > 0, bouts=(n > 1, True), gros=gros)
    if n < 2:
        fut(p, [0.0, 0.010, 0.070], [0.0080, 0.0170, 0.0192], pans, ACIER, "talon", bouts=(True, False))
        for z in (1.665, 1.838):
            fut(p, [z - 0.024, z - 0.020, z + 0.020, z + 0.024], [0.0190, 0.0212, 0.0208, 0.0186], pans, ACIER, "bague", bouts=(False, False))
    # Le fer : son dos le long du bois, son ventre large au tiers du haut, sa pointe dans l'axe.
    g = (1.0, 1.0, 1.15, 1.5)[n]
    t = np.linspace(0, 1, (9, 6, 4, 3)[n])
    z = 1.600 + 0.600 * t
    dos_ = np.interp(t, (0, 0.05, 0.62, 0.80, 1.0), (-0.030, -0.0195, -0.0195, -0.0150, 0.0))
    fil = courbe((0, 0.12, 0.35, 0.60, 0.82, 1.0), (-0.034, -0.082, -0.116, -0.104, -0.056, 0.0), t)
    ligne = lambda u: [(a + (b - a) * u, c) for a, b, c in zip(dos_, fil, z)]
    parts = [((0.0, 0.0050), (0.45, 0.0040), (0.82, 0.0024), (1.0, 0.0)), ((0.0, 0.0052), (0.60, 0.0040), (1.0, 0.0)), ((0.0, 0.0080), (1.0, 0.0)), ((0.0, 0.0120), (1.0, 0.0))][n]
    fer_plat(p, [(ligne(u), e) for u, e in parts], "fer", lambda y, z: (y * g if y < -0.02 else y, z))
    p.graver = graver_une_vouge
    return p


def graver_une_vouge(q):
    """Le biseau du tranchant, la marque du forgeron, les coups de meule."""
    x, y, z = q.T
    au_fer = (z > 1.58) & (y < -0.0200)
    t = np.clip((z - 1.600) / 0.600, 0, 1)
    fil = courbe((0, 0.12, 0.35, 0.60, 0.82, 1.0), (-0.034, -0.082, -0.116, -0.104, -0.056, 0.0), t)
    biseau = np.where(au_fer, np.exp(-((y - fil - 0.0175) / 0.0014) ** 2), 0)
    d = np.maximum(np.abs(y + 0.046), np.abs(z - 1.740)) - 0.0060
    marque = np.where(au_fer, np.exp(-(d / 0.0014) ** 2), 0)
    return -0.0009 * biseau - 0.0012 * marque, np.clip(0.45 * biseau + 0.6 * marque, 0, 1)


# ---------- Les épées ----------

def epee(n, lame_m=0.76, large=0.046, prise=0.095, garde_m=0.088, nom="épée", os_="Arme", nue=True):
    """Une épée à une main : un pommeau en roue, une poignée gainée, une croix droite, une lame à arête. z va du pommeau à la pointe, le
    tranchant est en −y. La main la tient à `PRISES`. `nue` : hors de son fourreau, on voit sa lame."""
    p = Piece(nom, os_, 0.72)
    Y, X, Z = V(0, 1, 0), V(1, 0, 0), V(0, 0, 1)
    c = 0.0225
    haut = 2 * c + prise
    if n < 2:
        pans = (12, 7)[n]
        for s in (-1, 1):
            rangs = [rond(X * s * e + Z * c, Y, Z, r, r, pans) for e, r in (((0.0045, c), (0.0088, c * 0.90), (0.0095, c * 0.56), (0.0120, c * 0.42)) if n == 0 else ((0.0050, c), (0.0105, c * 0.62)))]
            uv = [[(r * math.cos(k * TAU / pans), r * math.sin(k * TAU / pans)) for k in range(pans + 1)] for r in ((c + 0.004, c * 0.90, c * 0.56, c * 0.42) if n == 0 else (c + 0.004, c * 0.62))]
            p.nappe(rangs, uv, ACIER, "pommeau", (X * s * -0.02 + Z * c), True, 35.0, vif=[[0.7]] + [[0.0]] * (len(rangs) - 1))
            fin, centre = rangs[-1], [X * s * (0.0120 if n == 0 else 0.0105) + Z * c] * pans
            p.nappe([fin, centre], [uv[-1], [(0, 0)] * (pans + 1)], ACIER, "pommeau", (X * s * -0.02 + Z * c), True, 20.0)
        u = np.linspace(0, TAU * c, pans + 1)
        p.nappe([rond(X * -0.0045 + Z * c, Y, Z, c, c, pans), rond(X * 0.0045 + Z * c, Y, Z, c, c, pans)], [[(k, 0) for k in u], [(k, 0.009) for k in u]], ACIER, "tour", (Z * c), True, 60.0, vif=[[0.6], [0.6]])
        fut(p, [2 * c - 0.004, 2 * c + prise * 0.42, haut + 0.002], [0.0145, 0.0165, 0.0135], (8, 5)[n], CUIR, "poignée", plat=0.78, bouts=(False, False))
        croix = [(-garde_m, 0.0052, 0.0060), (-garde_m * 0.86, 0.0062, 0.0072), (-0.013, 0.0072, 0.0086), (0.013, 0.0072, 0.0086), (garde_m * 0.86, 0.0062, 0.0072), (garde_m, 0.0052, 0.0060)]
        if n:
            croix = [croix[0], croix[-1]]
        ligne = [V(0, y, haut + 0.006 + 0.010 * (abs(y) / garde_m) ** 2 * (n == 0)) for y, _, _ in croix]
        tube(p, ligne, [k[2] * 1.2 for k in croix], 4, ACIER, "croix", plats=[k[1] * 1.3 for k in croix], lisse=25.0)
    else:
        boite_simple(p, V(0, 0, haut * 0.5), (0.013 * n / 2, 0.014 * n / 2, haut * 0.5), CUIR, "poignée")
        boite_simple(p, V(0, 0, haut + 0.005), (0.008 * n / 2, garde_m, 0.010), ACIER, "croix")
    if not nue:
        return p
    e, l = haut + 0.008, large / 2 * (1, 1, 1.25, 1.9)[n]
    profil = [(e, -l, l, 0.0042), (e + lame_m * 0.35, -l * 0.88, l * 0.88, 0.0036), (e + lame_m * 0.70, -l * 0.72, l * 0.72, 0.0030), (e + lame_m * 0.90, -l * 0.50, l * 0.50, 0.0024), (e + lame_m * 0.97, -l * 0.24, l * 0.24, 0.0018), (e + lame_m, 0, 0, 0)]
    profil = [profil[k] for k in ((0, 1, 2, 3, 4, 5), (0, 2, 3, 5), (0, 3, 5), (0, 5))[n]]
    lame(p, profil, "lame", axe_x=V(0, 1, 0), axe_y=V(1, 0, 0))
    return p


def boite_simple(p, centre, demi, matiere, ilot):
    """Six faces, sans biseau : ce qu'il reste d'un objet, vu de loin."""
    p.boite(centre, np.eye(3), demi, matiere, ilot)


def fourreau(n, lame_m=0.76, large=0.046, prise=0.095, nom="fourreau"):
    """Le fourreau d'une épée, dans le même repère qu'elle : du cuir sur du bois, sa chape et sa bouterolle, ses deux courroies."""
    p = Piece(nom, "Fourreau", 0.62)
    e = 0.045 + prise + 0.016
    l, m = large / 2 + 0.0040, 0.0098
    pans = (8, 6, 4, 3)[n]
    gros = (1, 1, 1.2, 1.7)[n]
    h = [(0.0, 1.06), (lame_m * 0.35, 0.98), (lame_m * 0.70, 0.86), (lame_m * 0.93, 0.70), (lame_m + 0.012, 0.42)]
    if n:
        h = [h[0], h[2], h[4]] if n == 1 else [h[0], h[4]]
    rangs = [rond((0, 0, e + z), V(0, 1, 0), V(1, 0, 0), l * f * gros, m * (0.6 + 0.4 * f) * gros, pans, math.pi / pans) for z, f in h]
    p.gaine(rangs, [z for z, _ in h], TAU * 0.021, CUIR, "gaine", ((0, 0, 0), (0, 0, 1)), 60.0)
    if n < 2:
        for a, b, f0, f1 in ((-0.004, 0.052, 1.12, 1.10), (lame_m * 0.90, lame_m + 0.018, 0.80, 0.44)):
            rangs = [rond((0, 0, e + z), V(0, 1, 0), V(1, 0, 0), l * f + 0.0014, m * (0.6 + 0.4 * f) + 0.0014, pans, math.pi / pans) for z, f in ((a, f0), (b, f1))]
            p.gaine(rangs, [a, b], TAU * 0.021, ACIER, "chape" if a < 0 else "bouterolle", ((0, 0, 0), (0, 0, 1)), 60.0, vif=[[0.8], [0.8]])
    return p


# ---------- L'arbalète ----------

ARBALETE = {"noix": 0.500, "repos": 0.655, "arc": 0.745, "etrier": 0.900, "bras": 0.050, "plie": 9.0}  # où sont ses pièces le long de l'arbrier ; de combien un bras d'arc plie, tendu


def arbalete(n):
    """Une arbalète à étrier : l'arbrier, un arc de corne gainé de cuir et lié de chanvre, la corde, la noix, la longue clé qu'on serre contre
    le bois. z va du talon à l'étrier, le trait se couche sur −y. La corde et les bras de l'arc ont leurs os."""
    p, A = Piece("arbalète", "Arme", 0.80), ARBALETE
    # L'arbrier : sa demi-largeur, son dessus, son dessous.
    bois = [(0.0, 0.0120, -0.0110, 0.0150), (0.018, 0.0150, -0.0140, 0.0185), (0.17, 0.0155, -0.0155, 0.0180), (0.34, 0.0175, -0.0180, 0.0200), (0.455, 0.0225, -0.0205, 0.0265), (0.545, 0.0225, -0.0205, 0.0265), (0.61, 0.0185, -0.0195, 0.0205), (0.735, 0.0205, -0.0195, 0.0225), (0.785, 0.0180, -0.0175, 0.0200)]
    if n:
        bois = [bois[k] for k in ((1, 3, 4, 5, 8), (0, 4, 8), (0, 8))[n - 1]]
    g = (1, 1, 1.15, 1.6)[n]
    anneaux = []
    for z, hx, haut, bas in bois:
        hx, haut, bas = hx * g, haut * g, bas * g
        b = 0.0045
        if n == 0:
            anneaux.append([V(x, y, z) for x, y in ((-hx + b, haut), (hx - b, haut), (hx, haut + b), (hx, bas - 2 * b), (hx - 2 * b, bas), (-hx + 2 * b, bas), (-hx, bas - 2 * b), (-hx, haut + b))])
        elif n < 3:
            anneaux.append([V(x, y, z) for x, y in ((-hx, haut), (hx, haut), (hx, bas), (-hx, bas))])
        else:
            anneaux.append([V(x, y, z) for x, y in ((-hx, haut), (hx, haut), (0, bas))])
    p.gaine(anneaux, [z for z, *_ in bois], 0.135, BOIS, "arbrier", ((0, 0.002, 0), (0, 0.002, 1)), 28.0)
    # L'arc : deux bras, chacun suit son os d'autant plus qu'on va vers son bout.
    ligne = [(0.0, 0.0), (0.050, 0.001), (0.125, 0.008), (0.205, 0.028), (0.275, 0.058), (0.325, 0.082), (0.352, 0.0875)]
    gros = [(0.0150, 0.0195), (0.0150, 0.0195), (0.0135, 0.0180), (0.0115, 0.0155), (0.0090, 0.0125), (0.0070, 0.0100), (0.0055, 0.0080)]
    garde = (range(7), (0, 2, 4, 6), (0, 3, 6), (0, 6))[n]
    f = (1, 1.05, 1.25, 2.0)[n]
    for s, os_ in ((1, "Bras1"), (-1, "Bras2")):
        parts = [min(1.0, max(0.0, (ligne[k][0] - 0.03) / 0.22)) ** 0.8 for k in garde]
        tube(p, [V(s * ligne[k][0], 0.004, A["arc"] - ligne[k][1]) for k in garde], [gros[k][0] * f for k in garde], (6, 5, 4, 3)[n], CUIR, "arc", haut=(0, 1, 0), plats=[gros[k][1] * f for k in garde], lisse=50.0,
             bouts=(False, True), souple=[[(os_, w), ("Arme", 1 - w)] for w in parts], dans=[V(ligne[k][0] * 0.4, 0.2, ligne[k][0]) for k in garde])
    # La corde, d'un bout de l'arc à l'autre : son milieu tient à la main ou à la noix.
    if n < 3:
        r = (0.0040, 0.0050, 0.0075)[n]
        for s, os_ in ((1, "Bras1"), (-1, "Bras2")):
            tube(p, [V(s * 0.345, -0.006, A["repos"] + 0.002), V(s * 0.013, -0.024, A["repos"]), V(0, -0.024, A["repos"])], [r, r * 1.25, r * 1.25], (5, 3, 3)[n], CORDE, "corde", haut=(0, 1, 0),
                 bouts=(False, False), souple=[[(os_, 1.0)], [("Corde", 1.0)], [("Corde", 1.0)]])
    if n < 2:
        # L'étrier, dans le plan de l'arc : le pied y passe, la pointe en avant.
        tour = [(0.017, 0.770), (0.043, 0.792), (0.057, 0.830), (0.055, 0.868), (0.036, 0.893), (0.0, 0.900)]
        if n:
            tour = [tour[k] for k in (0, 2, 4)]
        tour = tour + [(-x, z) for x, z in tour[::-1] if x > 0]
        tube(p, [V(x, 0, z) for x, z in tour], 0.0052 if n == 0 else 0.0065, (5, 3)[n], ACIER, "étrier", haut=(0, 1, 0), plats=[0.0058 + 0.0045 * (z > 0.885) for x, z in tour])
        # La clé, sous l'arbrier : elle pend de la noix et file vers le talon.
        cle = [(0.0245, 0.492), (0.038, 0.470), (0.050, 0.420), (0.053, 0.330), (0.048, 0.235), (0.052, 0.205)]
        cle = cle if n == 0 else [cle[k] for k in (0, 2, 5)]
        tube(p, [V(0, y, z) for y, z in cle], [0.0042] * len(cle), (4, 3)[n], ACIER, "clé", haut=(1, 0, 0), plats=[0.0062] * len(cle), lisse=30.0)
    if n == 0:
        # La noix de corne, au creux de l'arbrier, et le lien de chanvre qui tient l'arc.
        fut_ = Piece("noix", "Arme", 0.8)
        fut(fut_, [-0.0105, 0.0105], [0.0150, 0.0150], 9, LAITON, "noix")
        fut_.placer(np.array([[0, 0, 1.0], [0, 1, 0], [-1, 0, 0]]), V(0, -0.0145, A["noix"] - 0.004))
        p.joindre(fut_)
        for s in (-1, 1):
            tube(p, [V(s * 0.0225, -0.0150, 0.700), V(s * 0.0255, 0.0040, 0.722), V(-s * 0.0060, 0.0262, 0.772)], 0.0062, 4, CORDE, "lien", haut=(1, 0, 0), bouts=(True, True))
            tube(p, [V(s * 0.0220, -0.0165, 0.775), V(s * 0.0265, 0.0040, 0.748), V(-s * 0.0060, 0.0262, 0.716)], 0.0062, 4, CORDE, "lien", haut=(1, 0, 0), bouts=(True, True))
    p.graver = graver_l_arbalete
    return p


def graver_l_arbalete(q):
    """La gorge où se couche le trait."""
    x, y, z = q.T
    gorge = np.exp(-(x / 0.0042) ** 2) * (y < -0.012) * (z > 0.515) * (z < 0.79)
    return -0.0028 * gorge, 0.9 * gorge


def carreau(n, os_="Trait", long_=0.36):
    """Un carreau d'arbalète, couché sur l'arbrier devant la noix : court, gros, une tête à quatre pans, deux pennes de bois."""
    p = Piece("carreau", os_, 0.6)
    if n == 3:
        return p
    y, z0 = -0.0265, ARBALETE["noix"] + 0.012
    r, gros = 0.0052, (1.0, 1.15, 1.6)[n]
    tige = Piece("carreau", os_, 0.6)
    fut(tige, [0.0, long_ - 0.045], [r, r * 1.15], (6, 3, 3)[n], BOIS, "fût du trait", gros=gros)
    fut(tige, [long_ - 0.052, long_ - 0.040, long_], [r * 1.25, r * 1.75, r * 0.05], (4, 4, 3)[n], ACIER, "fer du trait", gros=gros, lisse=15.0)
    if n < 2:
        for a in (0.0, math.pi):
            u = V(math.cos(a), 0.0, 0)
            pennes = [[u * r * 0.7 + V(0, 0, z), u * (r + h) + V(0, 0, z)] for z, h in ((0.012, 0.010), (0.060, 0.010), (0.105, 0.001))]
            for s in (-1, 1):
                tige.nappe([[q + V(0, s * 0.0006, 0) for q in l] for l in pennes], [[(0, 0), (0.012, 0)], [(0, 0.05), (0.012, 0.05)], [(0, 0.095), (0.003, 0.095)]], TOILE, "penne", ("vers", V(0, s, 0)))
    return p.joindre(tige.placer(np.eye(3), V(0, y, z0)))


def trousse(n):
    """La trousse d'un arbalétrier, à la hanche droite : un étui de bois couvert de peau, plus large du bas, les fers des carreaux en l'air."""
    p = Piece("trousse", "Hips", 0.72)
    if n == 3:
        return [p]
    rangs = [(-0.185, 0.083, 0.036), (-0.178, 0.088, 0.040), (-0.06, 0.071, 0.037), (0.07, 0.056, 0.033), (0.150, 0.055, 0.033)]
    rangs = rangs if n == 0 else [rangs[k] for k in ((1, 3, 4), (1, 4))[n - 1]]
    pans = (10, 6, 4)[n]

    def tour(z, a, b):
        t = np.arange(pans) * TAU / pans + math.pi / pans
        c, s = np.cos(t), np.sin(t)
        carre = (np.abs(c) ** 4 + np.abs(s) ** 4) ** -0.25  # un rectangle aux coins ronds
        return np.stack([c * carre * a, s * carre * b, np.full(pans, z)], 1)
    suit = lambda z: [("Hips", 1 - 0.30 * min(1.0, max(0.0, (0.10 - z) / 0.28))), ("RightUpLeg", 0.30 * min(1.0, max(0.0, (0.10 - z) / 0.28)))]
    os_ = [suit(z) for z, _, _ in rangs for _ in range(pans)]
    p.gaine([tour(*r) for r in rangs], [r[0] for r in rangs], 0.40, CUIR, "étui", ((0, 0, -1), (0, 0, 1)), 40.0, bouts=(True, True), vif=[[0.6]] + [[0.1]] * (len(rangs) - 2) + [[0.8]], souple=os_)
    if n < 2:
        for x, y, h, penche in ((-0.036, 0.008, 0.060, -3), (-0.018, -0.012, 0.072, 2), (-0.004, 0.012, 0.055, 4), (0.012, -0.010, 0.066, -2), (0.026, 0.010, 0.074, 3), (0.040, -0.008, 0.052, 5))[:: n + 1]:
            t = Piece("trousse", "Hips", 0.72)
            fut(t, [0.0, h], [0.0056, 0.0056], (5, 3)[n], BOIS, "fûts", bouts=(False, False))
            fut(t, [h - 0.006, h + 0.004, h + 0.040], [0.0060, 0.0088, 0.0004], (4, 3)[n], ACIER, "fers", lisse=15.0)
            p.joindre(t.placer(ry(penche), V(x, y, 0.148)))
        for s in (-1, 1):
            # Deux courroies montent à la ceinture.
            tube(p, [V(s * 0.040, -0.030, 0.105), V(s * 0.046, -0.026, 0.190), V(s * 0.050, -0.012, 0.250)], 0.0028, 4, CUIR, "courroie", haut=(1, 0, 0), plats=[0.0085] * 3)
    return [p.placer(rz(-82.0) @ rx(4.0) @ ry(5.0), V(-0.232, 0.062, 0.815))]


# ---------- L'arc ----------

ARC = {"long": 1.85, "prise": 0.925, "bande": 0.155, "pivot": 0.04, "encoche": 0.045, "fleche": 0.76}  # sa longueur ; où la main le tient ; à combien la corde en est, au repos ; d'où ses bras plient ; de combien le trait passe au-dessus de la main ; sa longueur


def bois_de_l_arc(z):
    """De combien le bois d'un arc bandé s'écarte de sa poignée, vers sa corde, à la hauteur z."""
    return ARC["bande"] * (np.abs(np.asarray(z, float) - ARC["prise"]) / (ARC["long"] / 2)) ** 1.9


def plis_de_l_arc(tire):
    """Les degrés dont tournent son bras du haut et celui du bas quand la corde est tirée à `tire` mètres de la poignée : elle ne s'allonge pas."""
    r = []
    for s in (1, -1):
        demi, e = ARC["long"] / 2, s * ARC["encoche"]
        brin, bout = demi - e, V(0, ARC["bande"], demi - ARC["pivot"])
        bas, haut = 0.0, 40.0
        for _ in range(30):
            a = math.radians((bas + haut) / 2)
            y, z = bout[1] * math.cos(a) + bout[2] * math.sin(a), ARC["pivot"] + bout[2] * math.cos(a) - bout[1] * math.sin(a)
            bas, haut = ((bas + haut) / 2, haut) if math.hypot(z - e, max(tire, ARC["bande"]) - y) > brin else (bas, (bas + haut) / 2)
        r.append((bas + haut) / 2)
    return r


def bout_de_l_arc(s):
    """Où la corde tient au bois, l'arc bandé au repos ; `s` : 1 en haut, −1 en bas."""
    return V(0, ARC["bande"], ARC["prise"] + s * ARC["long"] / 2 * 0.985)


def pli_de_l_arc_passe(appuis):
    """Les degrés dont plient ses deux bras quand un homme l'a passé : la corde, qui ne s'allonge pas, s'appuie sur ces trois points de lui."""
    a, b, c = (np.asarray(q, float) for q in appuis)
    fixe = np.linalg.norm(b - a) + np.linalg.norm(c - b)
    longue = np.linalg.norm(bout_de_l_arc(1) - bout_de_l_arc(-1))
    bas, haut = -6.0, 40.0
    for _ in range(30):
        pli = (bas + haut) / 2
        total = fixe
        for s, q in ((1, a), (-1, c)):
            pivot = V(0, 0, ARC["prise"] + s * ARC["pivot"])
            total += np.linalg.norm(pivot + rx(-s * pli) @ (bout_de_l_arc(s) - pivot) - q)
        bas, haut = (pli, haut) if total > longue else (bas, pli)
    return (bas + haut) / 2


def arc(n):
    """Un arc d'if long de 1,85 m, bandé : le bois plus gros à la main, une gaine de cuir où elle le serre, une corne à chaque bout, la corde de
    chanvre. −y va vers la cible, la corde est du côté de l'homme. L'origine est au bout du bas."""
    p, A = Piece("arc", "Arme", 0.80), ARC
    demi, gros = A["long"] / 2, (1.0, 1.05, 1.4, 2.3)[n]
    u = ((0.0, 0.06, 0.16, 0.28, 0.42, 0.56, 0.70, 0.84, 0.965), (0.0, 0.16, 0.42, 0.70, 0.985), (0.0, 0.42, 1.0), (0.0, 0.50, 1.0))[n]
    pans = (7, 5, 3, 3)[n]
    for s, os_ in ((1, "Bras1"), (-1, "Bras2")):
        z = [A["prise"] + s * demi * k for k in u]
        suit = lambda k: float(min(1.0, max(0.0, (k * demi - A["pivot"]) / (0.985 * demi - A["pivot"]))))  # un pli réparti le long du bras en fait un arc de cercle
        parts = [suit(k) for k in u]
        r = [float(np.interp(k, (0, 0.06, 0.5, 0.9, 1.0), (0.0160, 0.0168, 0.0138, 0.0085, 0.0062))) * gros for k in u]
        tube(p, [V(0, float(bois_de_l_arc(h)), h) for h in z], r, pans, BOIS, "bois", haut=(1, 0, 0), plats=[q * 1.10 for q in r], lisse=60.0, bouts=(False, n > 0),
             souple=[[(os_, w), ("Arme", 1 - w)] for w in parts], dans=[V(0.31, 0.12, h) for h in z])
        if n == 0:  # la corne, son encoche, sa pointe qui se recourbe
            h = [A["prise"] + s * demi * k for k in (0.955, 0.985, 1.010, 1.022)]
            tube(p, [V(0, float(bois_de_l_arc(q)) - k, q) for q, k in zip(h, (0.0, 0.0, 0.004, 0.012))], (0.0082, 0.0078, 0.0050, 0.0014), 6, CUIR, "corne", haut=(1, 0, 0), lisse=60.0, souple=[[(os_, 1.0)]] * 4)
        if n < 3:  # chaque brin de la corde, du bout de l'arc à l'encoche du trait
            f = (0.0021, 0.0030, 0.0060)[n]
            bout, milieu = bout_de_l_arc(s), V(0, A["bande"], A["prise"] + A["encoche"])
            tube(p, [bout, (bout + milieu) / 2, milieu], [f, f, f * (1.35 if n == 0 else 1.0)], (4, 3, 3)[n], CORDE, "corde", haut=(1, 0, 0),
                 bouts=(False, False), souple=[[(os_, 1.0)], [("Corde1" if s > 0 else "Corde2", 1.0)], [("Corde", 1.0)]])
    if n < 2:
        z = [A["prise"] + h for h in (-0.062, 0.0, 0.062)]
        tube(p, [V(0, float(bois_de_l_arc(h)), h) for h in z], [0.0182, 0.0178, 0.0182], pans, CUIR, "poignée", haut=(1, 0, 0), plats=[0.0200, 0.0196, 0.0200], lisse=60.0, bouts=(True, True))
    return p


def pennes(p, a, z0, long_, haut, rayon, ilot="pennes"):
    """Une plume collée le long d'un fût, à l'angle a, de z0 à z0 + long_ ; `haut` : ce qu'elle dépasse du bois."""
    u, w = V(math.cos(a), math.sin(a), 0), V(-math.sin(a), math.cos(a), 0)
    bords = [(0.0, 0.35), (0.10, 0.95), (0.45, 1.0), (1.0, 0.05)]
    for s in (-1, 1):
        rangs = [[u * rayon * 0.6 + V(0, 0, z0 + k * long_) + w * s * 0.0006, u * (rayon + haut * h) + V(0, 0, z0 + k * long_) + w * s * 0.0004] for k, h in bords]
        p.nappe(rangs, [[(0, k * long_ * 0.5), (haut * h, k * long_ * 0.5)] for k, h in bords], TOILE, ilot, ("vers", w * s))


def fleche(n):
    """Une flèche de guerre : un fût de frêne, trois plumes d'oie, un fer à quatre pans. z va de son encoche à son fer."""
    p, long_ = Piece("flèche", "Trait", 0.6), ARC["fleche"]
    if n == 3:
        return p
    r, gros = 0.0047, (1.0, 1.15, 1.9)[n]
    fut(p, [0.0, long_ - 0.05], [r, r], (5, 3, 3)[n], BOIS, "fût", pli=0.36, loin=n > 0, gros=gros)
    fut(p, [long_ - 0.058, long_ - 0.040, long_], [r * 1.25, r * 1.55, r * 0.05], (4, 4, 3)[n], ACIER, "fer", gros=gros, lisse=15.0)
    for a in ((0.0, TAU / 3, 2 * TAU / 3) if n == 0 else (math.pi / 2, -math.pi / 2)) if n < 2 else ():
        pennes(p, a, 0.028, 0.165, 0.0125, r)
    return p


TROUSSE = rx(-24.0) @ rz(-86.0) @ rx(3.0), V(-0.262, -0.075, 0.500)  # comment elle pend à la hanche droite, et d'où
PLUME, SORT = TROUSSE[0] @ V(0, 0, 0.717) + TROUSSE[1], TROUSSE[0] @ V(0, 0, -1.0)  # le bout d'une flèche qui en sort ; où elle y pointe


def trousse_de_fleches(n):
    """La trousse d'un archer, à la hanche droite : une gaine de cuir, la gueule cerclée, les plumes de ses flèches qui en sortent vers l'arrière."""
    p = Piece("trousse de flèches", "Hips", 0.66)
    if n == 3:
        return [p]
    rangs = [(0.0, 0.034, 0.026), (0.010, 0.040, 0.030), (0.18, 0.045, 0.032), (0.34, 0.049, 0.034), (0.43, 0.052, 0.036)]
    rangs = rangs if n == 0 else [rangs[k] for k in ((1, 3, 4), (1, 4))[n - 1]]
    pans = (10, 6, 4)[n]

    def tour(z, a, b):
        t = np.arange(pans) * TAU / pans + math.pi / pans
        return np.stack([np.cos(t) * a, np.sin(t) * b, np.full(pans, z)], 1)
    suit = lambda z: [("Hips", 1 - 0.34 * min(1.0, max(0.0, (0.36 - z) / 0.30))), ("RightUpLeg", 0.34 * min(1.0, max(0.0, (0.36 - z) / 0.30)))]
    p.gaine([tour(*r) for r in rangs], [r[0] for r in rangs], 0.27, CUIR, "gaine", ((0, 0, -1), (0, 0, 1)), 50.0, bouts=(True, True), vif=[[0.6]] + [[0.1]] * (len(rangs) - 2) + [[0.7]], souple=[suit(z) for z, _, _ in rangs for _ in range(pans)])
    if n < 2:
        for z, h in ((0.418, 0.022), (0.150, 0.018)):  # la gueule et le milieu, cerclés
            a, b = (float(np.interp(z, [q[0] for q in rangs], [q[k] for q in rangs])) + 0.0028 for k in (1, 2))
            p.gaine([tour(z - h / 2, a, b), tour(z + h / 2, a, b)], [0, h], 0.30, CUIR, "cercle", ((0, 0, -1), (0, 0, 1)), 50.0, bouts=(False, False), vif=[[0.8], [0.8]], souple=[suit(z)] * (2 * pans))
        places = ((-0.034, 0.004, 0.262, -5), (-0.021, -0.012, 0.285, -2), (-0.016, 0.014, 0.270, -3), (0.0, -0.002, 0.292, 1), (0.009, 0.017, 0.258, 2), (0.016, -0.015, 0.274, 3), (0.031, 0.006, 0.266, 6))
        for k, (x, y, h, penche) in enumerate(places[:: n + 1]):
            t = Piece("trousse de flèches", "Hips", 0.66)
            fut(t, [0.0, h], [0.0048, 0.0048], (4, 3)[n], BOIS, "fûts", bouts=(False, True))
            for a in ((0.4, 0.4 + TAU / 3, 0.4 + 2 * TAU / 3) if n == 0 else (0.2, 0.2 + math.pi)):
                # La pointe de la plume est vers le fer : ici, vers le bas.
                q = Piece("trousse de flèches", "Hips", 0.66)
                pennes(q, -(a + 0.9 * k), 0.026, 0.160, 0.0120, 0.0047)
                t.joindre(q.placer(np.diag([1.0, -1.0, -1.0]), V(0, 0, h)))
            p.joindre(t.placer(ry(penche), V(x, y, 0.425)))
        for s in (-1, 1):  # deux courroies montent à la ceinture
            tube(p, [V(s * 0.036, 0.034, 0.385), V(s * 0.052, 0.030, 0.480), V(s * 0.064, 0.012, 0.596)], 0.0026, 4, CUIR, "courroie", haut=(1, 0, 0), plats=[0.0080] * 3)
    else:  # de loin, un bouquet de plumes
        p.gaine([tour(0.43, 0.030, 0.022), tour(0.52, 0.044, 0.032), tour(0.70, 0.040, 0.030)], [0.0, 0.05, 0.095], 0.012, TOILE, "pennes", ((0, 0, -1), (0, 0, 1)), 50.0, bouts=(False, True))
    return [p.placer(*TROUSSE)]


def garde_bras(n):
    """Le brassard d'un archer : une plaque de cuir au-dedans de l'avant-bras gauche, que la corde fouette, et ses trois courroies."""
    p = Piece("garde-bras", "LeftForeArm", 0.80)
    if n > 1:
        return [p]
    c, m = REPOS["LeftForeArm"], REPOS["LeftHand"]
    axe = unite(m - c)
    pouce = unite(V(0, -1.0, 0) + axe * axe[1])
    dedans = -np.cross(pouce, axe)
    rayon = lambda t: float(np.interp(t, (0.06, 0.13, 0.20, 0.235), (0.0555, 0.0530, 0.0465, 0.0425)))
    a = np.radians(np.linspace(-88, 88, (8, 5)[n]))
    t = (0.072, 0.090, 0.150, 0.205, 0.222) if n == 0 else (0.075, 0.220)
    serre = (0.80, 1.0, 1.0, 0.96, 0.74) if n == 0 else (0.95, 0.90)  # ses coins sont ronds
    rangs = [[c + axe * h + (dedans * math.cos(q * f) + pouce * math.sin(q * f)) * (rayon(h) + 0.0030) for q in a] for h, f in zip(t, serre)]
    p.nappe(rangs, [[(q * f * 0.052, h) for q in a] for h, f in zip(t, serre)], CUIR, "plaque", (c, m), lisse=60.0, vif=[[0.9] + [0.25] * (len(a) - 2) + [0.9]] * len(t))
    b = np.radians(np.linspace(84, 276, (9, 5)[n]))
    for h in (0.095, 0.148, 0.200)[:: n + 1]:
        ligne = [[c + axe * (h + e) + (dedans * math.cos(q) + pouce * math.sin(q)) * (rayon(h) + 0.0014) for e in (-0.0060, 0.0060)] for q in b]
        p.nappe(ligne, [[(0.052 * q, 0), (0.052 * q, 0.012)] for q in b], CUIR, "courroie", (c, m), lisse=60.0)
    return [p]


# ---------- La dague ----------

def dague(n, lame_m=0.36, large=0.044, prise=0.060):
    """Une basilarde : une poignée de bois entre deux traverses de fer, une lame large qui file droit à sa pointe. Même repère qu'une épée."""
    p, haut = Piece("dague", "Arme2", 0.80), 0.045 + prise
    if n < 2:
        fut(p, [0.012 if n == 0 else 0.005, haut * 0.52, haut - 0.004], [0.0125, 0.0150, 0.0125], (8, 5)[n], BOIS, "poignée", plat=0.72, bouts=(False, False))
        for z, demi, creux in ((0.007, 0.031, 0.006), (haut + 0.001, 0.038, -0.005)):
            y = (-1.0, -0.55, 0.0, 0.55, 1.0) if n == 0 else (-1.0, 1.0)
            tube(p, [V(0, k * demi, z - creux * k * k) for k in y], [0.0066 if abs(k) < 0.9 else 0.0078 for k in y], 4, ACIER, "traverse", plats=[0.0092] * len(y), lisse=25.0)
    else:
        boite_simple(p, V(0, 0, haut * 0.5), (0.011 * n / 2, 0.013 * n / 2, haut * 0.5), BOIS, "poignée")
        boite_simple(p, V(0, 0, haut + 0.002), (0.008 * n / 2, 0.036, 0.009), ACIER, "traverse")
    e, l = haut + 0.006, large / 2 * (1, 1, 1.3, 2.0)[n]
    profil = [(e, -l, l, 0.0044), (e + lame_m * 0.55, -l * 0.62, l * 0.62, 0.0034), (e + lame_m * 0.88, -l * 0.24, l * 0.24, 0.0022), (e + lame_m, 0, 0, 0)]
    lame(p, profil if n == 0 else [profil[k] for k in ((0, 1, 3), (0, 3), (0, 3))[n - 1]], "lame", axe_x=V(0, 1, 0), axe_y=V(1, 0, 0))
    return p


def crochet(n):
    """Le crochet de fer d'un arbalétrier, au bout de sa courroie, devant la ceinture."""
    p = Piece("crochet", "Hips", 0.8)
    if n > 1:
        return [p]
    tube(p, [V(0, 0, 0.065), V(0, -0.002, 0.0)], 0.0030, 4, CUIR, "patte", haut=(1, 0, 0), plats=[0.0150, 0.0150])
    for s in (-1, 1):
        ligne = [V(s * 0.005, -0.004, 0.012), V(s * 0.012, -0.006, -0.030), V(s * 0.016, -0.010, -0.058), V(s * 0.017, -0.026, -0.068), V(s * 0.017, -0.038, -0.056)]
        tube(p, ligne if n == 0 else [ligne[k] for k in (0, 2, 4)], 0.0042 if n == 0 else 0.0050, (5, 3)[n], ACIER, "crocs", haut=(1, 0, 0))
    return [p.placer(rx(6.0), V(0.052, -0.158, 0.975))]


def ceinturon(n, homme):
    """Une ceinture de cuir serrée sur l'habit, ses clous et sa boucle de laiton, son bout qui pend. `homme` : le `tenues.Soldat` qui la porte :
    elle suit son tour et ses os. De loin, il n'en reste que ce que ses images en montrent."""
    p = Piece("ceinture", "Hips", 0.95)
    p.habille = True
    if n > 1:
        return p
    pans, pli, milieu = (40, 20)[n], (10, 5)[n], V(0, 0.006, 0)
    a, hauteur = np.arange(pans) * TAU / pans, lambda t: 1.045 + 0.006 * np.sin(t + 0.6)
    vers = np.stack([np.sin(a), -np.cos(a), np.zeros(pans)], 1)

    def porteurs(q):
        ordre, part, _ = homme.poids(np.asarray(q, np.float32))
        return [[(gestes.OS[o], float(w)) for o, w in zip(*l) if w > 0.002] for l in zip(ordre, part)]
    # Son tour est celui de l'étoffe ; tendue, elle passe droit par-dessus les creux.
    r = np.max([homme.rayon(milieu + np.outer(hauteur(a) + h, (0, 0, 1)), vers) for h in (-0.013, 0.0, 0.013)], 0)
    for _ in range(3):
        for k in range(1, pans // 8 + 1):
            b, c = np.roll(r, k), np.roll(r, -k)
            r = np.maximum(r, 2 * b * c * math.cos(k * TAU / pans) / (b + c))
    bande = [(-0.0045, 0.0186), (0.0060, 0.0178), (0.0060, -0.0178), (-0.0045, -0.0186)]
    rangs = [milieu + vers * (r + d)[:, None] + np.outer(hauteur(a) + h, (0, 0, 1)) for d, h in bande]
    pas = TAU * float(r.mean()) / pans
    plats = [[(abs((k + pli) % (2 * pli) - pli) * pas, l) for k in range(pans + 1)] for l in (0.0, 0.0105, 0.0461, 0.0566)]  # sa feuille se replie en quatre
    os_ = porteurs(milieu + vers * r[:, None] + np.outer(hauteur(a), (0, 0, 1)))
    p.nappe(rangs, plats, CUIR, "tour", (milieu, milieu + V(0, 0, 1)), True, 40.0, [[0.2], [0.6], [0.6], [0.2]], souple=os_ * len(bande))

    def place(t, h, loin):
        """Un point de la ceinture : son angle, sa hauteur sur elle, à combien devant son cuir."""
        R = float(np.interp(t % TAU, np.arange(pans + 1) * TAU / pans, np.append(r, r[0]))) + 0.0060 + loin
        return milieu + V(math.sin(t) * R, -math.cos(t) * R, hauteur(t) + h)
    devant = -0.028 / float(r[0])
    cadre = [(-1, -0.62), (-1, 0.62), (-0.70, 1), (0.70, 1), (1, 0.62), (1, -0.62), (0.70, -1), (-0.70, -1)] if n == 0 else [(-0.9, -0.95), (-0.9, 0.95), (0.9, 0.95), (0.9, -0.95)]
    tient, face = porteurs([place(devant, 0, 0)])[0], V(math.sin(devant), -math.cos(devant), 0)
    tube(p, [place(devant + x * 0.0205 / r[0], h * 0.0245, 0.0012) for x, h in cadre], 0.0033, (5, 3)[n], LAITON, "boucle", haut=face, ferme=True, souple=[tient] * len(cadre))
    tube(p, [place(devant - 0.0215 / r[0], 0, 0.0030), place(devant + 0.0225 / r[0], 0, 0.0042)], [0.0027, 0.0021], (4, 3)[n], LAITON, "ardillon", haut=face, bouts=(True, True), souple=[tient] * 2)
    # Son bout : il pend de la boucle et se couche sur le pan.
    z = np.linspace(1.040, 0.862, (8, 4)[n])
    x = devant * r[0] - 0.026 - 0.10 * (1.040 - z)
    y = np.max([homme.rayon(np.column_stack([x + d, np.zeros(len(z)), z]), np.tile((0.0, -1.0, 0.0), (len(z), 1))) for d in (-0.012, 0.0, 0.012)], 0)
    y[0] = max(y[0], float(np.interp(-x[0] / r[0], (0, 1), (r[0], r[0]))) + 0.004)
    for _ in range(4):
        y[1:-1] = np.maximum(y[1:-1], (y[:-2] + y[2:]) / 2)
    large = np.where(np.arange(len(z)) == len(z) - 1, 0.45, 1.0)
    profil = [(-0.0142, -0.0030), (-0.0128, 0.0046), (0.0128, 0.0046), (0.0142, -0.0030)]
    os_ = [w for w in porteurs(np.column_stack([x, -y, z])) for _ in profil]
    p.nappe([[V(a_ + d * l, -b_ - e, c_) for d, e in profil] for a_, b_, c_, l in zip(x, y, z, large)], [[(0.0008 + k, c_) for k in (0, 0.0077, 0.0333, 0.0410)] for c_ in z], CUIR, "bout", ("vers", V(0, -1, 0)), lisse=40.0, vif=[[0.6, 0.4, 0.4, 0.6]] * len(z), souple=os_)
    if n == 0:
        k = slice(-2, None)
        p.nappe([[V(a_ + d * l * 1.10, -b_ - e * 1.5, c_ - 0.0015) for d, e in profil] for a_, b_, c_, l in zip(x[k], y[k], z[k], large[k])], [[(q, c_) for q in (0, 0.0077, 0.0333, 0.0410)] for c_ in z[k]], LAITON, "mordant", ("vers", V(0, -1, 0)), lisse=40.0, souple=os_[-2 * len(profil):])
    p.graver, p.dorer = graver_une_ceinture, clous_d_une_ceinture
    return p


def _sur_la_ceinture(q):
    """Sa hauteur sur la ceinture, et ce qui la sépare du clou le plus proche."""
    t = np.arctan2(q[:, 0], -(q[:, 1] - 0.006))
    h = q[:, 2] - 1.045 - 0.006 * np.sin(t + 0.6)
    return h, np.hypot((((t * 0.152) / 0.036 + 0.5) % 1 - 0.5) * 0.036, h)


def graver_une_ceinture(q):
    """Un filet le long de chaque bord, un clou rond tous les trois centimètres et demi."""
    h, d = _sur_la_ceinture(q)
    autour = np.abs(h) < 0.0186
    filet = np.where(autour, np.exp(-((np.abs(h) - 0.0132) / 0.0011) ** 2), 0)
    clou = np.where(autour, np.sqrt(np.clip(1 - (d / 0.0048) ** 2, 0, 1)), 0)
    joint = np.where(autour, np.exp(-((d - 0.0056) / 0.0012) ** 2), 0)
    return 0.0015 * clou - 0.0007 * filet, np.clip(0.5 * filet + 0.7 * joint, 0, 1)


def clous_d_une_ceinture(q):
    h, d = _sur_la_ceinture(q)
    return (np.abs(h) < 0.0186) & (d < 0.0047)


# ---------- Les écus ----------

EPAULE_DE_L_ECU = 1.2 - math.sqrt(0.75)  # où les flancs droits cèdent à deux arcs aussi larges que l'écu : la forme des écus du jeu


def demi_largeur(y):
    """La demi-largeur d'un écu large de 1, à la distance y de son chef (de 0 à 1,2)."""
    return 0.5 if y <= EPAULE_DE_L_ECU else max(0.0, math.sqrt(max(0.0, 1 - (y - EPAULE_DE_L_ECU) ** 2)) - 0.5)


def ecu(n, large, haut, rayon, monte, epais=0.013, nom="écu"):
    """Un écu bombé : sa face prend les armes du pays, sa tranche et son dos sont de cuir et de bois."""
    p = Piece(nom, "Ecu", 0.55)
    colonnes = (10, 6, 4, 2)[n]
    hauteurs = [0, 0.10, 0.22, EPAULE_DE_L_ECU, 0.46, 0.58, 0.70, 0.82, 0.93, 1.03, 1.11, 1.165, 1.2]
    if n:
        hauteurs = [hauteurs[k] for k in ((0, 3, 5, 7, 9, 11, 12), (0, 3, 6, 9, 12), (0, 4, 8, 12))[n - 1]]

    def place(x, y, fond):
        # x de −0,5 à 0,5 ; y de 0 au chef à 1,2 à la pointe ; `fond` : combien on recule de la face.
        X, Z = x * large, haut * (0.5 - y / 1.2)
        a = X / rayon
        return V(math.sin(a) * (rayon - fond), rayon - math.cos(a) * (rayon - fond) + 0.030 * (2 * (0.5 - y / 1.2)) ** 2 * haut, Z)
    s = np.linspace(-1, 1, colonnes + 1)
    face = [[place(demi_largeur(y) * q, y, 0) for q in s] for y in hauteurs]
    plat = [[(2.5 + demi_largeur(y) * q, 1 - y / 1.2) for q in s] for y in hauteurs]
    p.nappe(face, plat, ECU, "face", ("vers", V(0, -1, 0)), lisse=60.0)
    dos = [[place(demi_largeur(y) * q * 0.985, y, epais) for q in s] for y in hauteurs]
    uv = [[(demi_largeur(y) * q * large, -y / 1.2 * haut) for q in s] for y in hauteurs]
    p.nappe(dos, uv, BOIS, "dos", ("vers", V(0, 1, 0)), lisse=60.0)
    # La tranche : le long du chef, puis d'un flanc à l'autre par la pointe.
    if n < 3:
        tour = [(q * 0.5, 0.0) for q in s] + [(demi_largeur(y), y) for y in hauteurs[1:]] + [(-demi_largeur(y), y) for y in hauteurs[-2:0:-1]]
        tour.append(tour[0])
        pts = [[place(x, y, 0) for x, y in tour], [place(x * 0.985, y, epais) for x, y in tour]]
        l = np.concatenate([[0], np.cumsum([math.dist((a[0] * large, a[1] * haut / 1.2), (b[0] * large, b[1] * haut / 1.2)) for a, b in zip(tour, tour[1:])])])
        k = 0.62  # la feuille de la tranche se replie : elle est longue et mince
        l = np.abs((l + k) % (2 * k) - k)
        p.nappe(pts, [[(a, 0) for a in l], [(a, epais) for a in l]], CUIR, "tranche", (0, 0.02, 0), lisse=50.0, vif=[[1.0], [0.5]])
    if n < 2:
        # Une courroie pour l'avant-bras, une poignée pour le poing : là où `gestes_de_guerre.porter_l_ecu` les passe.
        for x, dz, l, loin in ((0.045, monte - 0.010, 0.085, 0.176), (-0.200, monte + 0.044, 0.070, 0.148)):
            pas = 7 if n == 0 else 3
            arc = [math.pi * q / pas for q in range(pas + 1)]
            fond = place(x / large, 0.6 - 1.2 * dz / haut, epais)[1]
            rangs = [[V(x - e, fond - 0.002 + math.sin(t) ** 0.75 * (loin - fond), dz + math.cos(t) * l) for e in (-0.016, 0.016)] for t in arc]
            longs = np.concatenate([[0], np.cumsum([math.dist(rangs[k][0], rangs[k + 1][0]) for k in range(pas)])])
            for cote in (1, -1):
                vers = np.array([x, fond + 0.02, dz]) if cote > 0 else ("vers", V(0, -1, 0))
                p.nappe(rangs, [[(0, q), (0.032, q)] for q in longs], CUIR, "courroie", vers, lisse=70.0, vif=[[0.4]] * (pas + 1))
    p.graver = graver_un_ecu
    return p


def graver_un_ecu(q):
    """Au dos, des planches jointives et les clous des courroies."""
    x, _, z = q.T
    joint = np.abs((x / 0.105 + 0.5) % 1 - 0.5) * 0.105
    fente = np.exp(-(joint / 0.0016) ** 2)
    return -0.0012 * fente, 0.75 * fente


# ---------- Équiper ----------

# Où une arme attend, corps au repos. La corde, le trait et les bras de l'arc vivent dans le repère de leur arme.
AU_REPOS = {"Arme": V(-0.44, -0.20, 0.0), "Arme2": V(-0.62, -0.20, 0.40), "Ecu": V(0.66, -0.28, 0.88), "Fourreau": V(-0.80, -0.20, 0.40)}
AU_REPOS.update({o: AU_REPOS["Arme"] for o in ("Corde", "Trait", "Bras1", "Bras2", "Corde1", "Corde2")})

DAGUE = {"lame_m": 0.36, "large": 0.044, "prise": 0.060}  # celle d'un archer
COURTE = {"lame_m": 0.56, "large": 0.048, "prise": 0.088, "garde_m": 0.072}   # l'épée d'un tireur
CASQUES = {"chapel": chapel, "bascinet": bascinet, "cervelière": cerveliere}
LONGUE = {"lame_m": 0.78, "large": 0.050, "prise": 0.105, "garde_m": 0.095}   # l'épée d'un homme d'armes
DE_GUERRE = {"lame_m": 0.76, "large": 0.053, "prise": 0.098, "garde_m": 0.092}   # celle d'un sergent
ARMES = {"épée": lambda n: [epee(n, **DE_GUERRE, os_="Arme"), fourreau(n, DE_GUERRE["lame_m"], DE_GUERRE["large"], DE_GUERRE["prise"])],
         "pique": lambda n: [pique(n)], "arbalète": lambda n: [arbalete(n), carreau(n)], "hache d'armes": lambda n: [hache_d_armes(n)], "vouge": lambda n: [vouge(n)],
         "arc": lambda n: [arc(n), fleche(n)]}
SECONDES = {"épée au fourreau": lambda n: [epee(n, **LONGUE, nom="épée", os_="Fourreau", nue=False), fourreau(n, LONGUE["lame_m"], LONGUE["large"], LONGUE["prise"])],
            "épée courte": lambda n: [epee(n, **COURTE, nom="épée courte", os_="Arme2"), fourreau(n, COURTE["lame_m"], COURTE["large"], COURTE["prise"])],
            "dague": lambda n: [dague(n, **DAGUE), fourreau(n, **DAGUE)]}
PORTES = {"trousse": trousse, "crochet": crochet, "genouillères": genouilleres, "trousse de flèches": trousse_de_fleches, "garde-bras": garde_bras}  # ce qu'il a en plus sur lui
POINTES = {"pique": 2.60, "épée": 0.75, "épée courte": 0.60, "hache d'armes": 1.62, "vouge": 1.85, "dague": 0.40}  # ce qui frappe : à quelle hauteur le long de l'arme
PRISES = {"épée courte": 0.045 + 0.044}         # où la main tient une épée, depuis son pommeau
ECUS = {"grand": lambda n: ecu(n, 0.56, 1.0, 0.72, MONTE["grand"]), "petit": lambda n: ecu(n, 0.50, 0.60, 0.60, MONTE["petit"])}
MONTE = {"grand": 0.13, "petit": 0.04}  # à combien l'avant-bras passe au-dessus du milieu de l'écu : un grand écu pend


def os_de_plus(fiche):
    """Les os de ce qu'il tient : les trois de tous les soldats, puis ceux que son arme demande."""
    return ["Arme", "Arme2", "Ecu", *fiche.get("os_de_plus", [])]


def equiper(fiche, niveau):
    """Ce qu'un soldat porte de dur, à ce niveau de détail, chaque pièce à sa place au repos."""
    pieces = []
    if fiche.get("casque"):
        pieces.append(CASQUES[fiche["casque"]](niveau))
    for nom in fiche.get("porte", []):
        pieces += PORTES[nom](niveau)
    for lot, cle in ((ARMES, "arme"), (SECONDES, "arme2")):
        if fiche.get(cle):
            pieces += [q.placer(np.eye(3), AU_REPOS[q.os]) for q in lot[fiche[cle]](niveau)]
    if fiche.get("ecu"):
        pieces.append(ECUS[fiche["ecu"]](niveau).placer(np.eye(3), AU_REPOS["Ecu"]))
    return [q for q in pieces if q.faces]


# ---------- Du dessin aux tableaux ----------

def coins(p: Piece):
    """La pièce en triangles : pour chaque coin sa place, sa normale, son point dans la matière ; et pour chaque triangle son îlot, sa
    matière. Une arête plus vive que l'angle de sa face garde deux normales."""
    q, d = np.array(p.points, float), np.array(p.matiere_, float)
    t, uv, ilots, mat, lisse = [], [], [], [], []
    for f, u, i, m, l in zip(p.faces, p.uv, p.ilots, p.matieres, p.lisses):
        for k in range(1, len(f) - 1):
            t.append((f[0], f[k], f[k + 1]))
            uv.append((u[0], u[k], u[k + 1]))
            ilots.append(i)
            mat.append(m)
            lisse.append(l)
    t, uv = np.array(t), np.array(uv, float)
    nor = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]])
    aire = np.linalg.norm(nor, axis=1)
    bon = aire > 1e-12
    t, uv, nor, aire = t[bon], uv[bon], nor[bon], aire[bon]
    ilots, mat, lisse = [i for i, b in zip(ilots, bon) if b], np.array(mat)[bon], np.array(lisse)[bon]
    unit = nor / aire[:, None]
    _, meme = np.unique(np.round(q, 5), axis=0, return_inverse=True)
    meme = meme.ravel()
    autour = {}
    for k, f in enumerate(t):
        for s in f:
            autour.setdefault(meme[s], []).append(k)
    N = np.zeros((len(t), 3, 3))
    for k, f in enumerate(t):
        seuil = math.cos(math.radians(lisse[k]))
        for c, s in enumerate(f):
            v = np.array(autour[meme[s]])
            v = v[unit[v] @ unit[k] >= seuil]
            n = nor[v].sum(0)
            N[k, c] = n / max(np.linalg.norm(n), 1e-12)
    return {"p": q[t], "n": N, "uv": uv, "dans": d[t], "ilots": ilots, "matiere": mat, "sommet": t}
