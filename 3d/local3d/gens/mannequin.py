"""Des corps faits au calcul : un homme, un ouvrier, une femme, un enfant, en attendant ceux d'un sculpteur.

Un corps est un champ de distance : des formes simples fondues les unes dans les autres, une par étoffe, que l'on plisse. On en
tire sa peau, qu'on allège, et le champ, bien plus fin qu'elle, lui rend ses plis dans l'image de ses normales. Rien n'est lu :
tout est écrit ici, à la taille de l'homme de référence de `gestes.py`, puis ramené à celle de chacun.
"""

from __future__ import annotations

import numpy as np

import gestes
from gestes import OS, RANG, REPOS

PEAU, CHEVEUX, CHAPERON, ROBE, CHAUSSES, CUIR, LAITON = range(7)
MATIERES = ("peau", "cheveux", "chaperon", "robe", "chausses", "cuir", "laiton")
TAILLE = 1.70  # celle de l'homme de référence, sans son chaperon


# ---------- Le bruit ----------

_TREILLIS = np.random.default_rng(1400).random((4, 32, 32, 32), np.float32) * 2 - 1


def bruit(p, frequence, canal=0):
    """Un bruit lisse, de −1 à 1 ; `frequence` : ses mailles par mètre, une ou trois."""
    q = p * np.asarray(frequence, np.float32) + 100.0
    i = np.floor(q).astype(np.int32)
    f = q - i
    f = f * f * (3 - 2 * f)
    i &= 31
    j = (i + 1) & 31
    t = _TREILLIS[canal]
    x0, y0, z0, x1, y1, z1 = i[:, 0], i[:, 1], i[:, 2], j[:, 0], j[:, 1], j[:, 2]
    fx, fy, fz = f.T
    a = t[x0, y0, z0] * (1 - fx) + t[x1, y0, z0] * fx
    b = t[x0, y1, z0] * (1 - fx) + t[x1, y1, z0] * fx
    c = t[x0, y0, z1] * (1 - fx) + t[x1, y0, z1] * fx
    d = t[x0, y1, z1] * (1 - fx) + t[x1, y1, z1] * fx
    return (a * (1 - fy) + b * fy) * (1 - fz) + (c * (1 - fy) + d * fy) * fz


# ---------- Les formes ----------

def v(*c):
    return np.array(c, np.float32)


def boule(p, c, r):
    """Un ellipsoïde, à la distance près."""
    q = p - v(*c)
    r = v(*r) if np.ndim(r) else v(r, r, r)
    a, b = np.linalg.norm(q / r, axis=1), np.linalg.norm(q / (r * r), axis=1)
    return a * (a - 1) / np.maximum(b, 1e-6)


def boudin(p, a, b, ra, rb):
    """Un os et sa chair : un segment, gros de `ra` à `rb`."""
    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    ab = b - a
    t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(p - a - t[:, None] * ab, axis=1) - (ra + (rb - ra) * t)


def bloc(p, c, axes, demi, rayon):
    q = np.abs((p - np.asarray(c, np.float32)) @ np.asarray(axes, np.float32).T) - (v(*demi) - rayon)
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - rayon


def fondre(a, b, k):
    """L'union de deux formes, dont l'angle se comble sur `k` mètres."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def ouvrir(a, b, k):
    """La forme `a` moins la forme `b`, le bord adouci sur `k` mètres."""
    return -fondre(-a, b, k)


def marche(bas, haut, x):
    t = np.clip((x - bas) / (haut - bas), 0, 1)
    return t * t * (3 - 2 * t)


# ---------- La barbe ----------

# Ses bords, en degrés autour de la tête, du milieu du visage (0) à l'oreille : en haut, sous le nez, au coin de la bouche, sur la joue
# puis à la patte ; en bas, sur le cou, sous la mâchoire.
TOUR = (0, 6, 11, 17, 24, 32, 45, 60, 75, 90, 110)
HAUT = (1.5605, 1.5620, 1.5610, 1.5580, 1.5550, 1.5555, 1.5625, 1.5755, 1.5950, 1.6200, 1.6300)
BAS = (1.4720, 1.4720, 1.4725, 1.4740, 1.4775, 1.4830, 1.4950, 1.5110, 1.5280, 1.5450, 1.5650)


def meches(p, *finesses):
    """Le relief de mèches, de −1 à 1 : elles tombent sur les joues et le menton, et partent du nez dans la moustache. `finesses` :
    pour chacune, sa part, ses mailles par mètre en travers et le long d'une mèche."""
    x, z, angle = np.abs(p[:, 0]), p[:, 2], np.arctan2(p[:, 0], -p[:, 1])
    tour, zero, ondule = np.abs(angle), np.zeros(len(p), np.float32), 0.0034 * bruit(p, (34, 34, 52), 0)
    tombent = np.column_stack([angle * 0.075 - np.sign(p[:, 0]) * 0.45 * (z - 1.54) * marche(0.35, 1.0, tour) + ondule, zero, z])
    partent = np.column_stack([z + 0.42 * x + 0.5 * ondule, zero, p[:, 0]])
    ici = marche(1.546, 1.552, z) * marche(0.46, 0.30, tour)
    return sum(k * ((1 - ici) * bruit(tombent, (large, 1, long_), n % 4) + ici * bruit(partent, (large, 1, long_), n % 4)) for n, (k, large, long_) in enumerate(finesses, 1))


def barbe(p, s, peau):
    """La distance d'une barbe courte : des poils de plus en plus épais de ses bords au menton, d'où ils pendent, et une moustache qui
    couvre la lèvre d'en haut. La lèvre d'en bas reste nue."""
    x, y, z = s.T
    tour = np.abs(np.arctan2(p[:, 0], -y))
    degres, m = np.degrees(tour), meches(p, (0.55, 130, 15), (0.33, 290, 32), (0.22, 560, 50))
    touffes = bruit(p, (38, 38, 24), 3)
    levre = np.where(y < -0.055, (np.hypot(x / 0.0165, (z - 1.5412) / 0.0044) - 1) * 0.0044, 1)
    bord = np.minimum(np.minimum(np.interp(degres, TOUR, HAUT) - z, z - np.interp(degres, TOUR, BAS)), (1.72 - tour) * 0.07) + 0.0035 * m + 0.0020 * touffes
    bord = np.minimum(bord, levre + 0.0006 * m).astype(np.float32)
    epais = 0.0060 + 0.0050 * marche(1.565, 1.520, z) + 0.0012 * touffes
    poils = peau - fondre(epais * (1 + 0.20 * m), 0.55 * bord, 0.012)
    pend = boule(s, (0, -0.0580, 1.503), (0.0390, 0.0415, 0.0380)) - 0.0020 * m - 0.0024 * touffes + 0.007 * np.maximum(m, 0) * marche(1.488, 1.468, z)
    poils = fondre(poils, pend, 0.020)
    moustache = np.minimum(boudin(s, (0.0035, -0.0945, 1.5575), (0.0205, -0.0885, 1.5515), 0.0042, 0.0060), boudin(s, (0.0205, -0.0885, 1.5515), (0.0335, -0.0765, 1.5375), 0.0060, 0.0042))
    return fondre(poils, moustache - 0.0012 * m, 0.005)


# ---------- Le corps ----------

class Mannequin:
    """Un corps d'après sa fiche : sa taille, la part de sa tête et de ses jambes, sa carrure, et ce qu'il porte."""

    def __init__(self, fiche):
        f = self.fiche = {"tete": 1.0, "jambes": 1.0, "carrure": 1.0, "ourlet_m": 0.52, "barbe": True, "coiffe": "chaperon", "manches": "longues", "tablier": None, "femme": False, **fiche}
        k = f["taille_m"] / TAILLE
        # D'une hauteur de la référence à la sienne : les jambes, le tronc et la tête ont chacun leur part.
        tete = 0.20 * k * f["tete"]
        jambes = 0.93 * k * f["jambes"]
        tronc = f["taille_m"] - tete - jambes
        self.z_ref = np.array([-1.0, 0.0, 0.088, 0.485, 0.93, 1.50, 1.70, 2.70], np.float32)
        j = jambes / 0.93
        self.z_sien = np.array([-1.0 * j, 0.0, 0.088 * j, 0.485 * j, jambes, jambes + tronc, f["taille_m"], f["taille_m"] + tete * 5], np.float32)
        self.zs = np.array([0.0, 0.9 * jambes, jambes + tronc * 0.55, jambes + tronc * 0.97, f["taille_m"]], np.float32)
        self.larges = np.array([j ** 0.6 * k ** 0.4, k * 1.0, k * f["carrure"], k * f["tete"], k * f["tete"]], np.float32)
        self.k = k

    def au_repere(self, p):
        """Un point de ce corps, ramené sur l'homme de référence, et ce que vaut un mètre de là-bas ici."""
        p = np.asarray(p, np.float32)
        large = np.interp(p[:, 2], self.zs, self.larges).astype(np.float32)
        q = np.column_stack([p[:, 0] / large, p[:, 1] / large, np.interp(p[:, 2], self.z_sien, self.z_ref).astype(np.float32)])
        return q, large

    def tetes(self):
        """Ses os : ceux de la référence, à sa taille."""
        r = []
        for o in OS:
            x, y, z = REPOS[o]
            z = float(np.interp(z, self.z_ref, self.z_sien))
            large = float(np.interp(z, self.zs, self.larges))
            r.append([x * large, y * large, z])
        return np.array(r)

    def part_du_visage(self, p):
        """Ce que chaque point a de part au visage, de 0 à 1 : le devant de la tête, sa barbe et le bord de sa coiffe."""
        q, _ = self.au_repere(p)
        return marche(-0.015, -0.045, q[:, 1]) * marche(1.445, 1.470, q[:, 2]) * marche(1.69, 1.66, q[:, 2])

    def champ(self, p, fin=True):
        """La distance de chaque point à la surface, et la matière qu'on y trouve. `fin` : avec les petits plis."""
        q, large = self.au_repere(p)
        parts = self.parts(q, fin)
        d = np.stack(parts, 1)
        qui = d.argmin(1)
        fondu = d[:, 0]
        for k in range(1, d.shape[1]):
            fondu = fondre(fondu, d[:, k], 0.004)
        return fondu * large, qui

    def parts(self, p, fin):
        f, loin = self.fiche, np.full(len(p), 9.0, np.float32)
        s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]])  # les deux côtés se ressemblent
        x, y, z = p.T
        bras = [np.asarray(REPOS[o], np.float32) for o in ("LeftArm", "LeftForeArm", "LeftHand")]
        main = gestes.unite(bras[2] - bras[1]).astype(np.float32)
        femme = f["femme"]

        # ---------- La peau ----------
        visage = fondre(boule(s, (0, 0.006, 1.612), (0.073, 0.092, 0.094)), boule(s, (0, -0.036, 1.572), (0.057, 0.055, 0.072)), 0.03)
        visage = fondre(visage, boule(s, (0, -0.048, 1.530), (0.040, 0.040, 0.034)), 0.025)
        visage = fondre(visage, boule(s, (0.040, -0.062, 1.577), (0.020, 0.020, 0.018)), 0.02)
        visage = fondre(visage, boudin(s, (0, -0.0825, 1.621), (0.036, -0.0745, 1.621), 0.0105, 0.009), 0.014)
        visage = ouvrir(visage, boule(s, (0.031, -0.1010, 1.602), (0.0175, 0.0165, 0.0125)), 0.010)
        visage = fondre(visage, boudin(s, (0, -0.090, 1.606), (0, -0.1075, 1.578), 0.0065, 0.0108), 0.010)
        visage = fondre(visage, boule(s, (0.0095, -0.0975, 1.5745), (0.0075, 0.009, 0.0070)), 0.006)
        visage = np.minimum(visage, boule(s, (0.0305, -0.0775, 1.6015), 0.0122))
        visage = fondre(visage, boule(s, (0, -0.0850, 1.5455), (0.020, 0.0085, 0.0085)), 0.010)
        visage = ouvrir(visage, boule(s, (0, -0.0945, 1.5455), (0.021, 0.0075, 0.0016)), 0.003)
        visage = fondre(visage, boule(s, (0, -0.074, 1.515), (0.018, 0.014, 0.013)), 0.015)
        if f["coiffe"] == "cheveux":
            visage = fondre(visage, boule(s, (0.0755, 0.012, 1.590), (0.0085, 0.017, 0.028)), 0.008)
        cou = boudin(s, (0, 0.020, 1.38), (0, 0.004, 1.54), 0.056 if not femme else 0.049, 0.050 if not femme else 0.044)
        peau = tete_nue = fondre(visage, cou, 0.022)
        devant = gestes.unite(np.array([0, -1.0, 0]) + main * main[1]).astype(np.float32)
        dehors = np.cross(devant, main).astype(np.float32)  # le dos de la main
        paume = bloc(s, bras[2] + main * 0.050, (main, devant, dehors), (0.047, 0.040, 0.0135), 0.012)
        mains = fondre(paume, boudin(s, bras[2] - main * 0.03, bras[2] + main * 0.015, 0.027, 0.025), 0.02)
        for k in range(4):
            a = bras[2] + main * (0.092 - 0.004 * abs(k - 1.3)) + devant * (0.0300 - 0.0195 * k)
            m = a + main * 0.040 - dehors * 0.004
            b = m + main * 0.026 - dehors * 0.013
            mains = fondre(mains, np.minimum(boudin(s, a, m, 0.0095, 0.0088), boudin(s, m, b, 0.0088, 0.0072)), 0.004)
        a = bras[2] + main * 0.022 + devant * 0.030
        m = a + main * 0.034 + devant * 0.022 - dehors * 0.006
        mains = fondre(mains, np.minimum(boudin(s, a, m, 0.0140, 0.0108), boudin(s, m, m + main * 0.028 + devant * 0.004 - dehors * 0.006, 0.0105, 0.0082)), 0.010)
        peau = np.minimum(peau, mains)
        if f["manches"] == "retroussees":
            avant = fondre(boudin(s, bras[1], bras[2], 0.040, 0.0285), boule(s, bras[1] + main * 0.075, (0.041, 0.043, 0.065)), 0.02)
            peau = fondre(peau, avant, 0.012)

        # ---------- La robe ----------
        carre = 1.0 if not femme else 0.91
        if femme:
            robe = boule(s, (0, 0.010, 1.275), (0.152, 0.110, 0.155))
            robe = fondre(robe, boule(s, (0.050, -0.066, 1.250), (0.070, 0.050, 0.070)), 0.07)
            robe = fondre(robe, boule(s, (0, 0.004, 1.115), (0.136, 0.106, 0.130)), 0.06)
        else:
            robe = boule(s, (0, 0.010, 1.265), (0.168, 0.120, 0.165))
            robe = fondre(robe, boule(s, (0, 0.000, 1.095), (0.150, 0.118, 0.120)), 0.05)
        robe = fondre(robe, boudin(s, (0, 0.014, 1.378), (0.150 * carre, 0.014, 1.346), 0.058, 0.050 * carre), 0.05)
        robe = fondre(robe, boudin(s, (0.02, 0.022, 1.440), (0.135 * carre, 0.014, 1.366), 0.040, 0.036), 0.045)  # la pente du cou à l'épaule
        haut = 1.075 if not femme else 1.10
        ourlet = np.float32(f["ourlet_m"])
        t = np.clip((haut - z) / (haut - ourlet), -0.2, 1.2)
        plein = np.maximum(t, 0)
        large = np.stack([0.146 + 0.012 * marche(0, 0.12, plein) + (0.205 if femme else 0.085) * plein ** 0.9, 0.112 + 0.016 * marche(0, 0.12, plein) + (0.205 if femme else 0.098) * plein ** 0.9], 1).astype(np.float32)
        angle = np.arctan2(x / large[:, 0], -(y - 0.004) / large[:, 1])
        tordu = angle + 0.10 * bruit(np.column_stack([np.sin(angle), np.cos(angle), z * 0.8]), 1.6, 1)
        creuse = (0.004 + (0.036 if femme else 0.026) * plein ** 0.9)
        plis = np.abs(np.sin(tordu * 4.5 + 0.7)) ** 0.8 * 0.75 + np.abs(np.sin(tordu * 7.5 + 2.1 + z * 1.4)) ** 0.8 * 0.45 + 0.20 * np.sin(tordu * 23 + 1) * marche(0.5, 0.05, plein)
        rayon = np.hypot(x / large[:, 0], (y - 0.004) / large[:, 1])
        court = large.min(1)
        jupe = (rayon - 1) * court + (plis - 0.55) * creuse
        bas = ourlet + 0.010 * np.sin(tordu * 3 + 1.1) + 0.006 * np.sin(tordu * 8)
        dedans = np.maximum((rayon - 1) * court + (plis - 0.55) * creuse + 0.014, z - (ourlet + 0.13))
        jupe = np.maximum(jupe, z - haut)
        au_dehors = fondre(robe, jupe, 0.022)
        robe = fondre(robe, np.maximum(np.maximum(jupe, bas - z), -dedans), 0.022)
        if not femme:  # le drap bouffe au-dessus de la ceinture
            robe = fondre(robe, boule(s, (0, 0.002, 1.088), (0.160, 0.126, 0.034)), 0.02)
        coude = bras[1] if f["manches"] == "longues" else bras[1] - gestes.unite(bras[1] - bras[0]).astype(np.float32) * 0.015
        epaule = bras[0] + v(-0.010, 0, -0.022)
        manche = boudin(s, epaule, coude, 0.051 * carre, 0.050 if not femme else 0.043)
        if f["manches"] == "longues":
            manche = fondre(manche, boudin(s, bras[1], bras[2] - main * 0.012, 0.050 if not femme else 0.043, 0.036), 0.03)
            manche = np.maximum(manche, (s - (bras[2] - main * 0.012)) @ main)
        else:
            manche = np.maximum(manche, (s - (bras[1] + main * 0.012)) @ main)
            manche = fondre(manche, boudin(s, bras[1] - main * 0.012, bras[1] + main * 0.008, 0.054, 0.053), 0.012)  # le tour de drap roulé
        # Un bras plie : le drap s'y chiffonne en travers.
        axe = gestes.unite(bras[2] - bras[0]).astype(np.float32)
        long_ = (s - bras[0]) @ axe
        au_coude = np.exp(-((long_ - np.linalg.norm(bras[1] - bras[0])) / 0.085) ** 2) + 0.7 * np.exp(-((long_ - 0.48) / 0.05) ** 2) + 0.5 * np.exp(-((long_ - 0.02) / 0.07) ** 2)
        manche = manche + 0.0050 * au_coude * np.sin(long_ * 150 + 5 * bruit(p, (14, 14, 9), 2)) * (long_ > -0.1)
        robe = fondre(robe, manche, 0.040)
        # Le corsage tire et se creuse : de grands plis obliques, plus forts à la taille et sous les bras.
        serre = marche(0.30, 0.02, np.abs(z - 1.12)) * marche(0.95, 1.04, z)
        robe = robe + 0.0055 * serre * bruit(p, (10, 10, 26), 0) + 0.0040 * bruit(p, (7, 7, 11), 3) * marche(0.9, 1.05, z)
        if fin:
            robe = robe + 0.0012 * bruit(p, 55, 1)

        # ---------- Les chausses et les souliers ----------
        hanche, genou, cheville, boule_du_pied = (np.asarray(REPOS[o], np.float32) for o in ("LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase"))
        jambe = fondre(boudin(s, hanche, genou, 0.080, 0.054), boudin(s, genou, cheville, 0.051, 0.036), 0.03)
        jambe = fondre(jambe, boule(s, (0.108, 0.026, 0.355), (0.050, 0.053, 0.115)), 0.03)
        jambe = jambe + 0.0030 * bruit(p, (20, 20, 42), 2) * marche(0.62, 0.45, np.abs(z - 0.45) + 0.2)
        chausses = jambe
        soulier = boudin(s, cheville + v(0.0, 0.020, -0.046), boule_du_pied + v(0, 0.01, 0.020), 0.043, 0.041)
        soulier = fondre(soulier, boudin(s, boule_du_pied + v(0, 0.01, 0.016), boule_du_pied + v(0.006, -0.085, 0.004), 0.038, 0.021), 0.02)
        soulier = fondre(soulier, boudin(s, cheville + v(0, 0.004, -0.02), cheville + v(0, 0.0, 0.055), 0.043, 0.044), 0.022)
        soulier = np.maximum(soulier + 0.0015 * bruit(p, 38, 0), -z)
        cuir, laiton = np.maximum(soulier, z - (0.150 + 0.004 * np.sin(angle * 5))), loin

        # ---------- La ceinture, la bourse, le tablier ----------
        zc = 1.045 if not femme else 1.095
        tour_ = np.stack([0.156 if not femme else 0.131, 0.121 if not femme else 0.103]).astype(np.float32)
        ligne = (np.hypot(x / tour_[0], (y - 0.002) / tour_[1]) - 1) * tour_.min()
        demi = 0.017 if not femme else 0.010
        cuir = np.minimum(cuir, np.maximum(np.abs(ligne - 0.004) - 0.006, np.abs(z - zc) - demi))
        if not femme:
            cuir = np.minimum(cuir, fondre(boule(p, (0.118, -0.088, 0.965), (0.040, 0.026, 0.050)), boule(p, (0.116, -0.094, 0.992), (0.043, 0.024, 0.026)), 0.008))
            laiton = np.maximum(np.abs(bloc(p, (0, -0.123, zc), np.eye(3), (0.015, 0.020, 0.018), 0.004)) - 0.0028, np.abs(y + 0.126) - 0.006)
        if f["tablier"]:
            # Un pan devant : il suit la robe, à un demi-centimètre, et tient à la taille.
            z0 = f["tablier"].get("bas_m", 0.42)
            z1 = f["tablier"].get("haut_m", zc)
            borde = 0.112 + 0.05 * plein - 0.05 * marche(zc + 0.02, z1, z)
            pan = np.maximum(np.maximum(np.abs(au_dehors - 0.0065) - 0.0070, np.abs(x) - borde), np.maximum(z - z1, z0 + 0.008 * np.sin(x * 40) - z))
            pan = np.where(y < 0.02, pan, 9)
            if f["tablier"].get("de") == "cuir":
                cuir = np.minimum(cuir, pan)
            else:
                chausses = np.minimum(chausses, pan)

        # ---------- La tête : chaperon, voile, cale, cheveux ----------
        ouvert = boule(s, (0, -0.122, 1.578), (0.066, 0.086, 0.086))
        chaperon, cheveux = loin, loin
        poils = loin
        if f["barbe"]:
            poils = barbe(p, s, tete_nue)
            ouvert = fondre(ouvert, boudin(s, (0, -0.098, 1.536), (0, -0.100, 1.484), 0.060, 0.042), 0.02)
        if f["coiffe"] == "chaperon":
            tete = boule(s, (0, 0.022, 1.622), (0.096, 0.118, 0.116))
            tete = fondre(tete, boudin(p, (0, 0.10, 1.690), (0.012, 0.155, 1.655), 0.040, 0.026), 0.05)
            tete = fondre(tete, boudin(s, (0, 0.022, 1.42), (0, 0.010, 1.55), 0.092, 0.086), 0.04)
            # Il couvre les joues et leur barbe, qui sort par son ouverture.
            tete = fondre(tete, np.minimum(tete_nue, poils) - 0.005, 0.010)
            tete = np.maximum(tete, -ouvert + 0.0)
            tete = fondre(tete, np.maximum(np.abs(ouvert) - 0.008, boule(s, (0, 0.022, 1.622), (0.106, 0.128, 0.122))), 0.008)  # l'ourlet du visage
            cornette = np.minimum(boudin(p, (0.012, 0.155, 1.655), (0.030, 0.168, 1.52), 0.026, 0.017), boudin(p, (0.030, 0.168, 1.52), (0.034, 0.158, 1.33), 0.017, 0.013))
            tete = fondre(tete, cornette, 0.012)
            tc = np.clip((1.455 - z) / (1.455 - 1.262), 0, 1.1)
            a = np.arctan2(x, -(y - 0.014))
            cape = (np.hypot(x / (0.092 + 0.150 * tc ** 0.72), (y - 0.014) / (0.092 + 0.074 * tc ** 0.72)) - 1) * (0.092 + 0.074 * tc)
            cape = cape + (np.abs(np.sin(a * 3.5 + 0.4 + 0.6 * bruit(p, 5, 1))) - 0.5) * 0.017 * tc
            bord = 1.272 + 0.026 * np.abs(np.cos(a)) + 0.007 * np.sin(a * 9)
            cape = fondre(cape, robe - 0.014 - 0.006 * np.abs(np.sin(a * 5.5 + 2 * bruit(p, 6, 3))), 0.02)  # elle repose sur les épaules
            cape = np.maximum(np.maximum(cape, bord - z), z - 1.462)
            cape = np.maximum(cape, -np.maximum(cape + 0.015, z - (bord + 0.035)))
            chaperon = fondre(tete, cape, 0.03)
            chaperon = chaperon + 0.0040 * bruit(p, (15, 15, 24), 2) * marche(1.60, 1.46, z) + 0.0022 * bruit(p, (16, 9, 13), 3)
        elif f["coiffe"] == "voile":
            tete = boule(s, (0, 0.024, 1.624), (0.089, 0.112, 0.105))
            t2 = np.clip((1.640 - z) / (1.640 - 1.335), 0, 1.15)
            a = np.arctan2(x, -(y - 0.030))
            tombe = (np.hypot(x / (0.088 + 0.085 * t2 ** 1.3), (y - 0.026) / (0.100 + 0.030 * t2)) - 1) * (0.088 + 0.03 * t2)
            tombe = tombe + (np.abs(np.sin(a * 4.5 + 0.8 * bruit(p, 6, 2))) - 0.5) * 0.013 * t2
            bord = 1.330 + 0.050 * marche(-0.02, -0.10, y) + 0.008 * np.sin(a * 6)
            tombe = np.maximum(np.maximum(tombe, bord - z), z - 1.640)
            tombe = np.maximum(tombe, -np.maximum(tombe + 0.013, z - (bord + 0.05)))
            tete = fondre(tete, tombe, 0.03)
            menton = boule(s, (0, -0.108, 1.590), (0.055, 0.072, 0.066))
            chaperon = np.maximum(tete, -menton)
            chaperon = fondre(chaperon, np.maximum(np.abs(menton) - 0.006, boule(s, (0, 0.024, 1.624), (0.097, 0.120, 0.112))), 0.006)
            chaperon = chaperon + 0.0025 * bruit(p, (13, 13, 20), 2)
        else:
            chevelure = boule(s, (0, 0.016, 1.622), (0.085, 0.103, 0.097))
            front = boule(s, (0, -0.112, 1.570), (0.064, 0.080, 0.068))
            nuque = np.maximum(boule(s, (0, 0.034, 1.565), (0.080, 0.072, 0.075)), 1.500 - z)
            chevelure = np.maximum(fondre(chevelure, nuque, 0.03), -front)
            a = np.arctan2(x, -y)
            cheveux = chevelure + 0.0030 * np.sin(a * 34 + 9 * bruit(p, 9, 1)) * marche(1.70, 1.62, z) + 0.0035 * bruit(p, (22, 22, 8), 0)
            if f["coiffe"] == "cale":
                cale = boule(s, (0, 0.016, 1.626), (0.0885, 0.107, 0.1005))
                cale = np.maximum(cale, -boule(s, (0, -0.124, 1.565), (0.078, 0.092, 0.076)))
                cale = np.maximum(cale, 1.548 - z + 0.25 * np.maximum(0, -y - 0.01))
                cale = np.minimum(cale, np.maximum(np.abs(boule(s, (0, -0.020, 1.590), (0.080, 0.062, 0.088))) - 0.0035, np.maximum(np.abs(y + 0.022) - 0.006, z - 1.60)))  # les deux brides, nouées sous le menton
                chaperon = cale + 0.0014 * bruit(p, (18, 18, 18), 3)
        cheveux = np.minimum(cheveux, poils)
        return [peau, cheveux, chaperon, robe, chausses, cuir, laiton]

    # ---------- Les os de chaque sommet ----------

    def poids(self, points):
        """Quatre os par point et leur part. Un membre suit la chaîne de ses os ; une jupe suit les deux cuisses."""
        p, _ = self.au_repere(points)
        parts = self.parts(p, False)
        qui = np.stack(parts, 1).argmin(1)
        w = np.zeros((len(p), len(OS)), np.float64)
        x, z = p[:, 0], p[:, 2]
        gauche = x > 0
        s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]])

        def verser(os_, part):
            for nom, k in (("Left", gauche), ("Right", ~gauche)):
                w[k, RANG[nom + os_] if nom + os_ in RANG else RANG[os_]] += part[k]

        def chaine(noms, doux):
            """La part de chaque os d'une chaîne, d'après la place du point le long d'elle."""
            t = [np.asarray(REPOS["Left" + o], np.float32) for o in noms]
            r = [np.ones(len(p))]
            for k in range(1, len(noms)):
                d = gestes.unite(gestes.unite(t[k] - t[k - 1]) + (gestes.unite(t[k + 1] - t[k]) if k + 1 < len(noms) else gestes.unite(t[k] - t[k - 1]))).astype(np.float32)
                passe = marche(-doux[k - 1], doux[k - 1], (s - t[k]) @ d)
                r.append(r[-1] * passe)
                r[-2] = r[-2] * (1 - passe)
            return r
        # Le tronc et la tête, par étages.
        etages = [("Hips", None), ("Spine", 1.03), ("Spine1", 1.15), ("Spine2", 1.27), ("Neck", 1.425), ("Head", 1.52)]
        tronc = np.zeros_like(w)
        reste = np.ones(len(p))
        for k in range(len(etages) - 1, 0, -1):
            nom, ou = etages[k]
            demi = 0.025 if nom in ("Head", "Neck") else 0.06
            la = marche(ou - demi, ou + demi, z)
            if nom == "Head" and self.fiche["barbe"]:  # une barbe suit la tête, plus bas que le menton, et le bord du chaperon la suit
                la = np.maximum(la, marche(-0.030, -0.060, p[:, 1]) * np.where(qui == CHEVEUX, 1, marche(1.450, 1.480, z)))
            tronc[:, RANG[nom]] = reste * la
            reste = reste * (1 - la)
        tronc[:, RANG["Hips"]] = reste
        # Le bras : ce qui est plus près de la manche que du corps.
        epaule, coude, main = (np.asarray(REPOS[o], np.float32) for o in ("LeftArm", "LeftForeArm", "LeftHand"))
        au_bras = np.minimum(boudin(s, epaule, coude, 0.055, 0.048), np.minimum(boudin(s, coude, main, 0.048, 0.034), boudin(s, main, main + gestes.unite(main - coude) * 0.17, 0.034, 0.02)))
        au_tronc = np.minimum(boule(s, (0, 0.010, 1.265), (0.150, 0.125, 0.19)), boule(s, (0, 0.0, 1.0), (0.17, 0.14, 0.22)))
        bras = marche(-0.045, 0.040, au_tronc - au_bras) * marche(0.06, 0.03, au_bras)
        bras = np.where((qui == CHAPERON) | (z > 1.47), 0, bras)
        parts_du_bras = chaine(("Arm", "ForeArm", "Hand"), (0.045, 0.026))
        a_l_epaule = marche(-0.09, 0.06, (s - epaule) @ gestes.unite(coude - epaule).astype(np.float32) + 0.35 * (s[:, 0] - epaule[0]))
        w += tronc * (1 - bras)[:, None]
        for k, o in enumerate(("Arm", "ForeArm", "Hand")):
            verser(o, bras * parts_du_bras[k] * (a_l_epaule if k == 0 else 1))
        verser("Shoulder", bras * parts_du_bras[0] * (1 - a_l_epaule))
        # Le pli de l'aisselle et la cape suivent un peu l'épaule.
        cape = np.where(qui == CHAPERON, marche(0.05, 0.16, s[:, 0]) * marche(1.50, 1.40, z), 0)
        sur_le_bras = marche(0.11, 0.21, s[:, 0])
        for noms, part in (("Shoulder", 0.45 * (1 - 0.4 * sur_le_bras)), ("Arm", 0.15 + 0.60 * sur_le_bras)):
            verser(noms, cape * part)
        w[:, :] = np.where((cape > 0)[:, None], w / w.sum(1, keepdims=True), w)
        # Les jambes nues, chausses et souliers.
        jambe = (((qui == CHAUSSES) | (qui == CUIR)) & (z < 0.60) & (np.minimum(boudin(s, REPOS["LeftUpLeg"], REPOS["LeftLeg"], 0.085, 0.060), np.minimum(boudin(s, REPOS["LeftLeg"], REPOS["LeftFoot"], 0.062, 0.045), 0.18 - z + 0.0)) < 0.012)) | (z < 0.155) & (qui == CUIR)
        if self.fiche["tablier"]:  # un tablier est de cuir ou de toile, comme les souliers et les chausses : il ne suit pas la jambe
            jambe &= (z < 0.155) | (np.minimum(boudin(s, REPOS["LeftUpLeg"], REPOS["LeftLeg"], 0.084, 0.058), boudin(s, REPOS["LeftLeg"], REPOS["LeftFoot"], 0.056, 0.041)) < 0.008)
        cote = chaine(("UpLeg", "Leg", "Foot", "ToeBase"), (0.045, 0.030, 0.022))
        w[jambe] = 0
        for k, o in enumerate(("UpLeg", "Leg", "Foot", "ToeBase")):
            verser(o, np.where(jambe, cote[k], 0))
        # La jupe : elle pend des hanches, et chaque cuisse pousse son côté.
        haut = 1.02 if not self.fiche["femme"] else 1.05
        jupe = ~jambe & (z < haut) & (bras < 0.5) & ((qui == ROBE) | (qui == CHAUSSES) | (qui == CUIR) | (qui == LAITON))
        suit = np.where(jupe, 0.90 * marche(haut, 0.66, z), 0)
        mollet = suit * 0.62 * marche(0.62, 0.22, z)
        g = marche(-0.13, 0.13, x)
        w *= (1 - suit)[:, None]
        for nom, part in (("Left", g), ("Right", 1 - g)):
            w[:, RANG[nom + "UpLeg"]] += (suit - mollet) * part
            w[:, RANG[nom + "Leg"]] += mollet * part
        ordre = np.argsort(-w, 1)[:, :4]
        part = np.take_along_axis(w, ordre, 1)
        return ordre, part / part.sum(1, keepdims=True), qui


# ---------- La peau du champ ----------

def envelopper(m: Mannequin, pas=0.0065):
    """La surface du champ : un sommet par case qu'elle traverse, un carré par arête qu'elle coupe."""
    h = m.fiche["taille_m"]
    bas, haut = np.array([-0.62 * m.k, -0.42 * m.k, -0.03]), np.array([0.62 * m.k, 0.42 * m.k, h + 0.06])
    pas = pas * m.k ** 0.7
    n = np.ceil((haut - bas) / pas).astype(int)
    # Un premier passage à gros grain dit où regarder de près.
    gros = 5
    N = np.ceil(n / gros).astype(int) + 1
    axes = [bas[k] + np.arange(N[k]) * pas * gros for k in range(3)]
    G = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    large = m.champ(G, False)[0].reshape(N)
    pres = np.abs(large) < pas * gros * 1.9 + 0.01
    f = np.repeat(np.repeat(np.repeat(np.where(large > 0, 1.0, -1.0), gros, 0), gros, 1), gros, 2).astype(np.float32)
    la = np.repeat(np.repeat(np.repeat(pres, gros, 0), gros, 1), gros, 2)
    # Un bloc couvre les points qui suivent son coin : on regarde aussi ceux de ses voisins.
    for axe in range(3):
        la |= np.roll(la, gros, axe) | np.roll(la, -gros, axe)
    i = np.argwhere(la)
    for k in range(0, len(i), 400_000):
        j = i[k:k + 400_000]
        f[j[:, 0], j[:, 1], j[:, 2]] = m.champ(bas + j * pas)[0]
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


def gradient(m: Mannequin, p, e=0.0012):
    """La direction qui sort du corps, là où est chaque point."""
    g = np.zeros((len(p), 3), np.float32)
    for k in range(3):
        d = np.zeros(3)
        d[k] = e
        g[:, k] = m.champ(p + d)[0] - m.champ(p - d)[0]
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


def coller(m: Mannequin, p, fois=3):
    """Ramène des points proches sur la surface."""
    p = np.asarray(p, np.float32).copy()
    for _ in range(fois):
        d = m.champ(p)[0]
        p -= gradient(m, p) * np.clip(d, -0.01, 0.01)[:, None] * 0.9
    return p


# ---------- Ses images ----------

PEINTURE = {PEAU: (0.560, 0.380, 0.285), CHEVEUX: (0.045,) * 3, CHAPERON: (0.214,) * 3, ROBE: (0.214,) * 3, CHAUSSES: (0.214,) * 3, CUIR: (0.060, 0.036, 0.021), LAITON: (0.42, 0.30, 0.12)}


def peindre(m: Mannequin, p, fil):
    """La couleur, la normale, la rugosité et l'occlusion de points de la surface, la matière de chacun, et ce que ses poils ont de part
    dans sa couleur. `fil` : la trame du drap en ces points, autour de 1."""
    q, _ = m.au_repere(p)
    s = np.column_stack([np.abs(q[:, 0]), q[:, 1], q[:, 2]])
    qui = m.champ(p)[1]
    n = gradient(m, p)
    # Ce que le ciel voit d'un point : on s'en éloigne le long de sa normale, et on regarde si la matière reste.
    ombre = np.ones(len(p), np.float32)
    for h, w in ((0.004, 0.32), (0.012, 0.30), (0.030, 0.22), (0.070, 0.12)):  # pas plus loin : un bras bouge, et son ombre avec lui
        ombre -= w * np.clip(1 - m.champ(p + n * h)[0] / h, 0, 1)
    ombre = np.clip(ombre, 0.05, 1)
    c = np.array([PEINTURE[k] for k in range(len(MATIERES))], np.float32)[qui]
    rugosite = np.array([0.55, 0.62, 0.95, 0.95, 0.95, 0.60, 0.42], np.float32)[qui]
    tissu = np.isin(qui, (CHAPERON, ROBE, CHAUSSES))
    use = 1 + 0.10 * bruit(q, 7, 1) + 0.08 * bruit(q, 24, 2)
    c = np.where(tissu[:, None], c * (use * fil ** 1.3 * (0.72 + 0.28 * ombre))[:, None], c)
    peau = qui == PEAU
    # Le visage : le sang aux joues, au nez et aux oreilles, l'œil sous sa paupière, la bouche.
    rouge = np.exp(-(np.linalg.norm((s - v(0.040, -0.080, 1.572)) / v(0.022, 0.05, 0.018), axis=1)) ** 2) * 0.6 + np.exp(-(np.linalg.norm((s - v(0, -0.115, 1.580)) / v(0.012, 0.02, 0.014), axis=1)) ** 2) * 0.6 + (s[:, 0] > 0.070) * (q[:, 2] > 1.5) * 0.5
    rouge = rouge + np.where(q[:, 2] < 1.2, 0.35 * marche(0.02, 0.0, np.abs(np.linalg.norm(q - 0, axis=1) * 0 + 0.01)), 0)
    teint = np.stack([1 + 0.12 * rouge, 1 - 0.22 * rouge, 1 - 0.26 * rouge], 1) * (1 + 0.07 * bruit(q, 40, 3) + 0.05 * bruit(q, 120, 1))[:, None]
    oeil = np.linalg.norm((s[:, [0, 2]] - v(0.0305, 1.6015)) / v(0.0125, 0.0058), axis=1)
    devant = (q[:, 1] < -0.070) & (np.abs(q[:, 2] - 1.6015) < 0.02)
    blanc = np.where(devant, marche(1.02, 0.82, oeil), 0)[:, None]
    iris = np.where(devant, marche(1.15, 0.85, np.linalg.norm((s[:, [0, 2]] - v(0.0300, 1.6015)) / v(0.0056, 0.0056), axis=1)), 0)[:, None] * blanc
    cils = np.where(devant, np.exp(-((oeil - 1.05) / 0.16) ** 2) * (q[:, 2] > 1.5990), 0)[:, None]
    sourcil = np.exp(-((q[:, 2] - 1.6215 - 0.10 * np.abs(s[:, 0] - 0.032) * -1) / 0.0042) ** 2) * marche(0.010, 0.016, s[:, 0]) * marche(0.056, 0.046, s[:, 0]) * (q[:, 1] < -0.05) * (0.7 + 0.3 * bruit(q, (260, 60, 90), 2))
    levres = np.exp(-(np.linalg.norm((s[:, [0, 2]] - v(0, 1.5455)) / v(0.021, 0.0062), axis=1)) ** 4) * (q[:, 1] < -0.07)
    visage = c * teint
    visage = visage * (1 - 0.35 * levres[:, None]) + v(0.33, 0.13, 0.095) * 0.35 * levres[:, None]
    visage = visage * (1 - blanc) + v(0.50, 0.46, 0.41) * blanc
    visage = visage * (1 - iris) + v(0.035, 0.028, 0.020) * iris
    visage = visage * (1 - 0.75 * cils)
    visage = visage * (1 - np.clip(sourcil, 0, 1) * 0.72)[:, None]
    visage = visage * (0.55 + 0.45 * ombre)[:, None]
    c = np.where(peau[:, None], visage, c)
    rugosite = np.where(peau & (blanc[:, 0] > 0.5), 0.25, rugosite)
    meche = 1 + 0.45 * np.sin(np.arctan2(q[:, 0], -q[:, 1]) * 70 + 16 * bruit(q, 14, 1)) * 0.6 + 0.3 * bruit(q, (160, 160, 30), 2)
    c = np.where((qui == CHEVEUX)[:, None], c * np.clip(meche, 0.35, 1.9)[:, None] * (0.5 + 0.5 * ombre)[:, None], c)
    poils = (qui == CHEVEUX).astype(np.float32)
    if m.fiche["barbe"]:
        # Vers ses bords une barbe s'éclaircit : la peau se voit entre les mèches, puis sous des poils ras.
        la = np.isin(qui, (PEAU, CHEVEUX)) & (q[:, 1] < 0.02) & (q[:, 2] > 1.44) & (q[:, 2] < 1.61)
        n[la] = gradient(m, p[la], 0.0005)
        parts, brins = m.parts(q[la], True), meches(q[la], (0.5, 290, 32), (0.5, 560, 50))
        epais = parts[PEAU] - parts[CHEVEUX]
        levre = np.exp(-(np.linalg.norm((s[la][:, [0, 2]] - v(0, 1.5412)) / v(0.0180, 0.0058), axis=1)) ** 4)
        nue = visage[la] * (1 - 0.85 * levre)[:, None] + v(0.290, 0.112, 0.085) * (0.85 * levre * (0.5 + 0.5 * ombre[la]))[:, None]
        en_bas = marche(1.608, 1.590, q[la, 2])  # plus haut, ce sont des cheveux
        part = np.maximum(marche(-0.0026, 0.0030, epais + 0.0026 * brins * (1 - levre)), 0.30 * marche(-0.012, -0.001, epais) * (1 - levre))
        part = np.clip(en_bas * part + (1 - en_bas) * (qui[la] == CHEVEUX), 0, 1)
        part = (1 - (1 - part) ** 2.2)[:, None]  # l'œil juge un mélange à sa clarté, pas à sa lumière
        mele = PEINTURE[CHEVEUX] * np.clip(1 + 1.1 * brins + 0.25 * bruit(q[la], 45, 0), 0.30, 2.0)[:, None] * (0.5 + 0.5 * ombre[la])[:, None]
        c[la] = nue * (1 - part) + mele * part
        poils[la] = part[:, 0] * mele.mean(1) / c[la].mean(1)
    use = 1 + 0.35 * bruit(q, 30, 0) + 0.25 * bruit(q, 90, 3)
    c = np.where((qui == CUIR)[:, None], c * np.clip(use, 0.4, 1.8)[:, None] * (0.6 + 0.4 * ombre)[:, None], c)
    return c, n, rugosite + 0.05 * bruit(q, 30, 2), ombre, qui, poils
