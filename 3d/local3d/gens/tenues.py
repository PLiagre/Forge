"""Les habits de guerre de 1400 : gambison, jaque, surcot, jupon, mailles et plates, chaperon, camail, bottines.

Un soldat est un `Mannequin` d'une autre étoffe : le même homme de référence, les mêmes os, mais ses propres couches, chacune un champ
de distance et une matière. Le champ se lit de deux façons : sans ses piqûres quand on en tire la peau (`sculpte = False`), avec elles
quand on en cuit les images. Ce qui est dur et mince (casque, arme, écu) n'est pas ici : c'est un maillage, dans `armes.py`.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os

import numpy as np

import gestes
import mannequin
from gestes import OS, RANG, REPOS
from mannequin import bloc, boudin, boule, bruit, fondre, marche, ouvrir, v

PEAU, CHEVEUX, SECONDE, LIVREE, CHAUSSES, CUIR, LAITON, ACIER, MAILLES, TOILE, BOIS, CORDE, ECU = range(13)
MATIERES = ("peau", "cheveux", "seconde étoffe", "livrée", "chausses", "cuir", "laiton", "acier", "mailles", "toile", "bois", "corde", "face d'écu")
FILS = ThreadPoolExecutor(max(2, min(12, (os.cpu_count() or 4) // 2)))

R = {o: np.asarray(REPOS[o], np.float32) for o in OS}
EPAULE, COUDE, POIGNET = R["LeftArm"], R["LeftForeArm"], R["LeftHand"]
HANCHE, GENOU, CHEVILLE, ORTEILS = R["LeftUpLeg"], R["LeftLeg"], R["LeftFoot"], R["LeftToeBase"]


def dir_(a, b):
    return gestes.unite(np.asarray(b, float) - np.asarray(a, float)).astype(np.float32)


BRAS, AVANT_BRAS, CUISSE, TIBIA = dir_(EPAULE, COUDE), dir_(COUDE, POIGNET), dir_(HANCHE, GENOU), dir_(GENOU, CHEVILLE)
LONG_DU_BRAS, LONG_DE_L_AVANT = float(np.linalg.norm(COUDE - EPAULE)), float(np.linalg.norm(POIGNET - COUDE))
# Le repère d'une main au repos : vers les doigts, vers le pouce, vers le dos de la main.
DOIGTS = AVANT_BRAS
POUCE = gestes.unite(np.array([0, -1.0, 0]) + DOIGTS * DOIGTS[1]).astype(np.float32)
DOS = np.cross(POUCE, DOIGTS).astype(np.float32)
MANCHE = POIGNET + DOIGTS * gestes.PAUME[0] - DOS * gestes.PAUME[1]  # par où passe la hampe qu'elle serre, le long de POUCE


def courbe(cles, valeurs, x):
    """Une courbe douce par ces points, qui ne dépasse jamais entre deux (Hermite monotone)."""
    k, y, x = np.asarray(cles, float), np.asarray(valeurs, float), np.clip(np.asarray(x, float), cles[0], cles[-1])
    h, d = np.diff(k), np.diff(y) / np.diff(k)
    m = np.zeros(len(k))
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(k) - 1):
        if d[i - 1] * d[i] > 0:
            a, b = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (a + b) / (a / d[i - 1] + b / d[i])
    i = np.clip(np.searchsorted(k, x, side="right") - 1, 0, len(h) - 1)
    t = (x - k[i]) / h[i]
    return (2 * t ** 3 - 3 * t ** 2 + 1) * y[i] + (t ** 3 - 2 * t ** 2 + t) * h[i] * m[i] + (3 * t ** 2 - 2 * t ** 3) * y[i + 1] + (t ** 3 - t ** 2) * h[i] * m[i + 1]


class Profil:
    """Un volume dressé dont on donne le tour à quelques hauteurs : demi-largeur, creux devant, creux derrière, milieu."""

    def __init__(self, lignes):
        z, *colonnes = np.array(lignes, float).T
        self.z = np.arange(z[0], z[-1] + 0.002, 0.002)
        self.t = [courbe(z, c, self.z).astype(np.float32) for c in colonnes]
        self.z = self.z.astype(np.float32)

    def tour(self, z):
        return [np.interp(z, self.z, c).astype(np.float32) for c in self.t]

    def __call__(self, x, y, z):
        """La distance à ce volume, et l'angle autour de lui, nul devant, positif vers la gauche du corps."""
        a, bf, bb, y0 = self.tour(z)
        dy = y - y0
        b = np.where(dy < 0, bf, bb)
        u, w = x / a, dy / b
        k0, k1 = np.hypot(u, w), np.hypot(u / a, w / b)
        return k0 * (k0 - 1) / np.maximum(k1, 1e-5), np.arctan2(u, -w)


def le_long(s, a, b):
    """Le long d'un os : l'abscisse, bornée à ses bouts, et la distance à son axe."""
    ab = np.asarray(b, np.float32) - np.asarray(a, np.float32)
    l = np.linalg.norm(ab)
    t = np.clip((s - a) @ (ab / l), 0, l)
    return t, np.linalg.norm(s - a - t[:, None] * (ab / l), axis=1)


def vagues(x):
    """Une ondulation aux creux vifs, de 0 (le creux) à 1 (la crête), de période 1."""
    return np.sqrt(np.abs(np.sin(np.pi * x)) + 1e-9)


class Points:
    """Des points, et ce que plusieurs habits leur demandent."""

    def __init__(self, p):
        self.p = p
        self.x, self.y, self.z = p[:, 0], p[:, 1], p[:, 2]
        self.s = np.column_stack([np.abs(self.x), self.y, self.z])  # les deux côtés se ressemblent
        self.cote = np.where(self.x > 0, 1.0, -1.0).astype(np.float32)


# Le tour du corps sous chaque habit : hauteur, demi-largeur, devant, derrière, milieu.
GAMBISON = [(0.50, .238, .200, .196, .008), (0.62, .233, .194, .191, .008), (0.74, .222, .182, .184, .007), (0.84, .210, .168, .177, .006), (0.92, .198, .156, .167, .006),
            (0.99, .183, .144, .149, .006), (1.030, .168, .132, .130, .006), (1.060, .168, .132, .129, .006), (1.10, .184, .147, .134, .006), (1.17, .194, .152, .138, .008),
            (1.25, .200, .150, .145, .010), (1.32, .196, .139, .147, .012), (1.38, .168, .112, .130, .014), (1.43, .108, .084, .102, .016), (1.47, .080, .074, .084, .015), (1.56, .072, .068, .076, .012)]


# La corazzina : la poitrine ronde, la taille prise, des lames qui s'évasent sur les hanches.
CORAZZINA = [(0.80, .222, .188, .190, .006), (0.86, .214, .181, .183, .006), (0.92, .205, .170, .174, .006), (0.99, .189, .153, .157, .006), (1.030, .176, .141, .139, .006), (1.060, .176, .142, .138, .006), (1.10, .189, .160, .143, .006),
             (1.17, .200, .178, .147, .008), (1.25, .2035, .178, .153, .010), (1.32, .197, .160, .154, .012), (1.38, .170, .126, .137, .014), (1.43, .112, .092, .108, .016), (1.47, .084, .080, .090, .015), (1.56, .075, .072, .080, .012)]
DESSOUS = [(z, a - (0.012 if z > 0.95 else 0.004), f - (0.012 if z > 0.95 else 0.004), b - (0.012 if z > 0.95 else 0.004), y) for z, a, f, b, y in GAMBISON]  # la même cotte, sous une cuirasse
# Un surcot de laine, large, ceint ; dessous, le haubergeon ; le camail, qui pend d'un bassinet léger.
SURCOT = [(0.50, .234, .198, .194, .008), (0.62, .236, .200, .197, .008), (0.74, .229, .192, .192, .007), (0.84, .216, .178, .183, .006), (0.92, .203, .164, .172, .006), (0.99, .188, .152, .155, .006), (1.030, .174, .140, .137, .006), (1.060, .174, .141, .136, .006),
          (1.10, .191, .157, .142, .006), (1.17, .202, .165, .148, .008), (1.25, .206, .164, .155, .010), (1.32, .200, .151, .156, .012), (1.38, .171, .121, .137, .014), (1.43, .111, .089, .107, .016), (1.47, .083, .078, .088, .015), (1.56, .074, .071, .079, .012)]
HAUBERT = [(z, a - 0.007, f - 0.007, b - 0.007, y) for z, a, f, b, y in GAMBISON]
CAMAIL = [(1.28, .196, .168, .144, .014), (1.34, .189, .163, .148, .014), (1.38, .168, .147, .146, .014), (1.42, .140, .128, .136, .014), (1.46, .108, .114, .117, .013), (1.495, .0850, .1085, .1010, .012), (1.53, .0815, .1075, .0980, .012), (1.60, .0820, .0980, .1000, .012)]
# Une jaque : une étoffe épaisse, ceinte, sur une cotte de laine qui la dépasse.
JAQUE = [(z, a + (0.006 if z > 1.06 else 0.004), f + (0.008 if z > 1.06 else 0.004), b + (0.006 if z > 1.06 else 0.004), y) for z, a, f, b, y in GAMBISON]
COTTE = [(z, *(r - (0.011 if z > 0.95 else 0.005) for r in (a, f, b)), y) for z, a, f, b, y in GAMBISON]
MANCHE_DE_MAILLES, MANCHE_DE_COTTE = (0.066, 0.064, 0.0625, 0.0610, 0.0600), (0.056, 0.053, 0.050, 0.0475, 0.0375)
MANCHE_DE_GAMBISON = (0.068, 0.066, 0.060, 0.053, 0.0405)  # le rayon d'une manche matelassée : à l'épaule, au milieu du bras, au coude, sous lui, au poignet


class Soldat(mannequin.Mannequin):
    """Un soldat d'après sa fiche. `sculpte` : son champ porte ses piqûres et ses petits plis."""

    def __init__(self, fiche):
        super().__init__({"habit": "gambison", "piqure": "bandes", "chaperon": None, "dessous": "cheveux", "barbe": True, "bottes_m": 0.30, "ourlet_m": 0.64, "ceinture": True, "bourse": True, "jugulaire": True, **fiche})
        self.sculpte, self.plein = True, False  # `plein` : sans le creux des pans, pour une peau grossière
        self.partie = None                      # une seule part du corps (« tronc », « tete », « bras », « jambes »), ou toutes
        self.tronc = Profil({"corazzina": CORAZZINA, "haubergeon": SURCOT, "jaque": JAQUE}.get(self.fiche["habit"], GAMBISON))  # le tour de ce qu'il a sur le dos
        self.dessous = Profil({"haubergeon": HAUBERT, "jaque": COTTE}.get(self.fiche["habit"], DESSOUS))
        self.cou = Profil(CAMAIL)
        self.ourlet = float(self.fiche["ourlet_m"])
        self.pique = {"corazzina": TOILE, "haubergeon": TOILE}.get(self.fiche["habit"], LIVREE)  # l'étoffe matelassée
        self.sans_manches = (LIVREE, LAITON) if self.fiche["habit"] in ("corazzina", "haubergeon", "jaque") else ()  # un habit que les bras ne tirent pas
        self.libre = 0.080, 0.135  # d'où à où, sous l'épaule, sa manche devient libre du flanc
        self.flanc = None          # pour les os seulement : les points qui sont du côté du flanc

    # ---------- Le champ ----------

    def champ(self, p, fin=True):
        """La distance de chaque point à la surface, et la matière qu'on y trouve."""
        p = np.asarray(p, np.float32)
        if len(p) > 30_000:
            lots = np.array_split(p, max(2, min(24, len(p) // 15_000)))
            faits = list(FILS.map(lambda q: self._champ(q, fin), lots))
            return np.concatenate([d for d, _ in faits]), np.concatenate([m for _, m in faits])
        return self._champ(p, fin)

    def _champ(self, p, fin):
        q, large = self.au_repere(p)
        couches = self.couches(Points(q), fin and self.sculpte)
        noms, d = np.array(list(couches)), np.stack(list(couches.values()), 1)
        qui = noms[d.argmin(1)]
        fondu = d[:, 0]
        for k in range(1, d.shape[1]):
            fondu = fondre(fondu, d[:, k], 0.004)
        return fondu * large, qui

    def couches(self, c, fin):
        """Chaque matière et sa distance, sur l'homme de référence."""
        f, r = self.fiche, {}

        def mettre(matiere, d):
            r[matiere] = d if matiere not in r else np.minimum(r[matiere], d)

        def de(*parties):
            return self.partie is None or self.partie in parties
        if de("tronc", "bras"):
            habits, lisse, tronc, angle = getattr(self, f["habit"])(c, fin)
            for matiere, d in habits.items():
                mettre(matiere, d)
        if de("bras"):
            mettre(PEAU, self.mains(c))
        if de("tete"):
            visage = self.visage(c)
            mettre(PEAU, visage)
            mettre(CHEVEUX, self.poils(c, visage, fin))
            if f["jugulaire"]:
                mettre(CUIR, self.jugulaire(c, visage))
        if de("jambes"):
            mettre(CHAUSSES, self.chausses(c, fin))
            mettre(CUIR, self.bottines(c, fin))
        if de("tronc") and f["bourse"]:
            cuir, laiton = self.bourse(c)
            mettre(CUIR, cuir)
            mettre(LAITON, laiton)
        if de("tronc") and f["chaperon"] in ("rabattu", "court"):
            mettre(SECONDE, self.chaperon_rabattu(c, lisse, fin, 0.80 if f["chaperon"] == "court" else 1.0))
        elif de("tronc") and f["chaperon"] == "mailles":
            mettre(MAILLES, self.coiffe_de_mailles(c, lisse, 1.656))
        elif de("tronc", "tete") and f["chaperon"] == "relevé":
            mettre(SECONDE, self.chaperon_releve(c, lisse if de("tronc") else None, fin))
        return r

    # ---------- La tête et les mains ----------

    def visage(self, c):
        s = c.s
        d = fondre(boule(s, (0, 0.006, 1.612), (0.0735, 0.092, 0.094)), boule(s, (0, -0.034, 1.572), (0.059, 0.055, 0.074)), 0.03)
        d = fondre(d, boule(s, (0, -0.046, 1.529), (0.044, 0.041, 0.034)), 0.025)                      # la mâchoire
        d = fondre(d, boule(s, (0.043, -0.060, 1.579), (0.021, 0.021, 0.016)), 0.018)                   # les pommettes
        d = fondre(d, boudin(s, (0, -0.0835, 1.6215), (0.040, -0.0745, 1.6215), 0.0115, 0.0095), 0.013)  # l'arcade
        d = ouvrir(d, boule(s, (0.0315, -0.1015, 1.6015), (0.0180, 0.0170, 0.0125)), 0.010)
        d = ouvrir(d, boule(s, (0.060, -0.070, 1.553), (0.014, 0.016, 0.020)), 0.026)                   # la joue se creuse un peu
        d = fondre(d, boudin(s, (0, -0.0905, 1.6100), (0, -0.1100, 1.5795), 0.0068, 0.0112), 0.010)       # le nez
        d = fondre(d, boule(s, (0.0100, -0.0980, 1.5745), (0.0078, 0.0092, 0.0070)), 0.006)
        d = np.minimum(d, boule(s, (0.0305, -0.0775, 1.6010), 0.0122))                                  # l'œil
        d = fondre(d, boudin(s, (0.0170, -0.0905, 1.6085), (0.0440, -0.0800, 1.6060), 0.0034, 0.0030), 0.004)  # la paupière
        d = fondre(d, boule(s, (0, -0.0850, 1.5455), (0.0210, 0.0085, 0.0085)), 0.010)
        d = ouvrir(d, boule(s, (0, -0.0945, 1.5455), (0.0215, 0.0075, 0.0016)), 0.003)
        d = fondre(d, boule(s, (0, -0.0755, 1.514), (0.0190, 0.0145, 0.0135)), 0.015)
        cou = boudin(s, (0, 0.022, 1.38), (0, 0.006, 1.545), 0.060, 0.055)
        return fondre(d, cou, 0.022)

    def mains(self, c):
        """Des poings fermés sur une hampe : elle passe par `MANCHE`, le long de `POUCE`."""
        s = c.s
        creux, rayon = MANCHE, 0.0262
        d = bloc(s, POIGNET + DOIGTS * 0.050 - DOS * 0.001, (DOIGTS, POUCE, DOS), (0.046, 0.039, 0.0145), 0.012)
        d = fondre(d, boudin(s, POIGNET - DOIGTS * 0.050, POIGNET + DOIGTS * 0.015, 0.029, 0.026), 0.02)
        d = fondre(d, boule(s, POIGNET + DOIGTS * 0.036 + POUCE * 0.026 - DOS * 0.012, (0.026, 0.024, 0.020)), 0.014)  # la base du pouce

        def autour(phi, le_long_, r=rayon):
            a = np.radians(phi)
            return creux + (DOIGTS * np.cos(a) + DOS * np.sin(a)) * r + POUCE * le_long_
        for k in range(4):
            la, gros = 0.0300 - 0.0195 * k, (0.0102, 0.0106, 0.0102, 0.0090)[k]
            points = [autour(98, la, 0.0262), autour(34, la, 0.0272), autour(-38, la * 0.96, 0.0262), autour(-104, la * 0.94, 0.0245), autour(-150, la * 0.94, 0.0215)]
            for i in range(4):
                d = fondre(d, boudin(s, points[i], points[i + 1], gros * (1 - 0.05 * i), gros * (0.95 - 0.05 * i)), 0.0035)
            d = fondre(d, boule(s, points[1], gros * 1.10), 0.004)
        a, b, e = POIGNET + DOIGTS * 0.030 + POUCE * 0.034 - DOS * 0.014, creux + POUCE * 0.043 - DOS * 0.013 + DOIGTS * 0.000, creux + POUCE * 0.030 - DOS * 0.0365 + DOIGTS * 0.020
        d = fondre(d, boudin(s, a, b, 0.0150, 0.0115), 0.010)
        return fondre(d, boudin(s, b, e, 0.0112, 0.0092), 0.004)

    def poils(self, c, peau, fin):
        """Les cheveux que le casque laisse voir, et la barbe : une épaisseur posée sur la peau, là où elle pousse."""
        f, s, z, y, x = self.fiche, c.s, c.z, c.y, s_x(c)
        d = np.full(len(z), 9.0, np.float32)
        if f["dessous"] == "cheveux":
            crane = boule(s, (0, 0.016, 1.618), (0.0845, 0.1020, 0.0960))
            nuque = np.maximum(boule(s, (0, 0.036, 1.560), (0.082, 0.070, 0.085)), 1.478 + 0.010 * np.sin(c.x * 60) - z)
            front = boule(s, (0, -0.120, 1.565), (0.0665, 0.094, 0.082))
            d = np.maximum(fondre(crane, nuque, 0.03), -front)
            if fin:
                a = np.arctan2(c.x, -y)
                d = d + 0.0030 * np.sin(a * 32 + 9 * bruit(c.p, 9, 1)) + 0.0040 * bruit(c.p, (26, 26, 8), 0)
            else:
                d = d + 0.0040 * bruit(c.p, (16, 16, 7), 0)
        if f["barbe"]:
            # La barbe pousse de rien à son bord jusqu'à son épaisseur : aucun ressaut ne la découpe sur la joue.
            haut = 1.5500 + 0.030 * marche(0.030, 0.070, x) - 0.004 * marche(0.012, 0.034, x)          # sa ligne monte vers l'oreille
            epais = 0.0045 + 0.0085 * marche(0.055, 0.0, np.hypot(x / 1.1, z - 1.512)) + 0.0035 * marche(1.55, 1.51, z)
            bouche = np.hypot(x / 0.0270, (z - 1.5450) / 0.0095)
            pousse = marche(-0.002, 0.020, haut - z + 0.0030 * bruit(c.p, 90, 2)) * marche(0.90, 1.75, np.where(y < -0.05, bouche, 9)) * marche(0.012, -0.004, y) * marche(1.462, 1.476, z)
            barbe = peau - (epais * pousse - 0.0016) if f["barbe"] != "moustache" else np.full(len(z), 9.0, np.float32)
            moustache = peau - (0.0072 * np.exp(-(((x - 0.0135) / 0.0215) ** 2 + ((z - 1.5570 + 0.16 * np.maximum(x - 0.012, 0)) / 0.0062) ** 2) ** 1.4) * (y < -0.05) - 0.0016)
            barbe = fondre(barbe, moustache, 0.002)
            if fin:
                barbe = barbe + 0.0012 * bruit(c.p, (170, 170, 45), 1) + 0.0010 * bruit(c.p, (75, 75, 24), 3)
            d = np.minimum(d, np.where(z < 1.455, 9, barbe))
        return d

    def jugulaire(self, c, peau):
        """La courroie du casque : elle descend des tempes et passe sous le menton."""
        ici = np.interp(c.z, (1.488, 1.500, 1.530, 1.620), (-0.075, -0.052, -0.030, -0.004)).astype(np.float32)
        dessous = np.abs(c.y + 0.052 - 0.4 * (c.z - 1.500)) - 0.0070
        bande = np.where(c.z < 1.506, dessous, np.abs(c.y - ici) - 0.0070)
        return np.maximum(np.maximum(peau - 0.0034, bande), np.maximum(c.z - 1.625, 1.470 - c.z))

    # ---------- Le gambison ----------

    def piqures(self, c, angle, tronc, manche, fin=True):
        """Les coutures du matelassage : 1 au fond d'une piqûre, 0 sur le bourrelet. Des bandes qui montent, reprises de loin en loin."""
        t, _, tourne = self.repere_du_bras(c)
        sur_le_bras = manche < tronc
        if self.fiche["piqure"] == "colonnes":  # de haut en bas, serrées, sans reprise
            bande = 1 - vagues(angle * 38 / (2 * np.pi) + 0.07 * bruit(c.p, (5, 5, 9), 1))
            return bande, bande
        rang = np.where(sur_le_bras, tourne * 13 / (2 * np.pi), angle * 30 / (2 * np.pi) + 0.10 * bruit(c.p, (5, 5, 9), 1))
        long_ = np.where(sur_le_bras, t, c.z)
        if self.fiche["piqure"] == "losanges":
            rang, monte = np.where(sur_le_bras, tourne * 6 / (2 * np.pi), angle * 16 / (2 * np.pi) + 0.06 * bruit(c.p, (5, 5, 9), 1)), long_ / 0.098
            bande = 1 - np.minimum(vagues(rang + monte), vagues(rang - monte))
            return bande, bande
        bande = 1 - vagues(rang)
        travers = 1 - vagues(long_ / 0.112 + 0.5 * (np.floor(rang) % 2) + 0.12 * bruit(c.p, 13, 2)) ** 0.7
        return np.maximum(bande, 0.34 * travers), bande

    def repere_du_bras(self, c):
        """Un point près d'un bras : son abscisse de l'épaule au poignet, sa distance à l'os, son angle autour."""
        s = c.s
        t1, d1 = le_long(s, EPAULE, COUDE)
        t2, d2 = le_long(s, COUDE, POIGNET)
        bas = d2 < d1
        q = np.where(bas[:, None], s - COUDE - t2[:, None] * AVANT_BRAS, s - EPAULE - t1[:, None] * BRAS)
        dehors = np.array([1.0, 0, 0], np.float32)
        dehors = gestes.unite(dehors - BRAS * (dehors @ BRAS)).astype(np.float32)
        devant = np.cross(dehors, BRAS).astype(np.float32)
        return np.where(bas, LONG_DU_BRAS + t2, t1), np.minimum(d1, d2), np.arctan2(q @ devant, q @ dehors)

    def manche(self, c, gros, fin, bout=0.004):
        """Une manche, de l'épaule à `bout` mètres du poignet ; `gros` : son rayon à l'épaule, au milieu du bras, au coude, sous le coude, au
        poignet."""
        s = c.s
        t1, d1 = le_long(s, EPAULE + v(-0.012, 0, 0.004), COUDE)
        t2, d2 = le_long(s, COUDE, POIGNET)
        r1 = courbe((0, 0.11, 0.22, 0.30), (gros[0], gros[1], gros[2] * 0.99, gros[2]), t1).astype(np.float32)
        r2 = courbe((0, 0.05, 0.13, 0.20, 0.26), (gros[2], gros[2] * 0.985, gros[3], gros[4] * 1.05, gros[4]), t2).astype(np.float32)
        d = fondre(d1 - r1, d2 - r2, 0.035)
        # Le coude plie : l'étoffe s'y chiffonne en travers, davantage en dedans.
        t = np.where(d2 < d1, LONG_DU_BRAS + t2, t1)
        dedans = marche(0.03, -0.03, (s - COUDE) @ v(0, 1, 0)) * 0.6 + 0.4
        chiffon = np.exp(-((t - LONG_DU_BRAS) / 0.070) ** 2) * dedans + 0.45 * np.exp(-((t - 0.49) / 0.045) ** 2) + 0.35 * np.exp(-((t - 0.06) / 0.06) ** 2)
        d = d + 0.0060 * chiffon * np.sin(t * 118 + 5.5 * bruit(c.p, (11, 11, 8), 2)) + 0.0045 * bruit(c.p, (9, 9, 12), 3)
        return np.maximum(d, (s - POIGNET) @ DOIGTS + bout)

    def jour(self, c, tronc, manche):
        """Sous l'aisselle, un centimètre de vide sépare le flanc d'une manche qui n'y est pas cousue : le bras s'en écarte sans tirer l'étoffe.
        Rend deux distances, positives là où le flanc s'arrête et là où la manche s'arrête : ce que leurs épaisseurs d'étoffe y perdent."""
        if self.plein or self.partie:
            return (np.full(len(tronc), -9, np.float32),) * 2
        vers_le_bras, dessous = (tronc - manche) * 0.5, (c.s - EPAULE) @ BRAS - 0.085
        if self.flanc is not None:
            self.flanc = np.where((dessous > -0.02) & (vers_le_bras < 0), True, False)
        return np.minimum(vers_le_bras + 0.0050, dessous), np.minimum(0.0050 - vers_le_bras, dessous)

    def gambison(self, c, fin):
        cotte, lisse, tronc, angle = self.cotte_matelassee(c, fin, self.tronc)
        return {LIVREE: cotte}, lisse, tronc, angle

    def corazzina(self, c, fin):
        """Des plates rivées sous une étoffe à la livrée, lacées au dos, sur une cotte matelassée de toile : la cuirasse d'un homme de trait."""
        x, y, z, s = c.x, c.y, c.z, c.s
        cotte, dessous, _, _ = self.cotte_matelassee(c, fin and self.partie is None, self.dessous, False)
        tronc, angle = self.tronc(x, y, z)
        if self.partie == "bras":
            return {TOILE: cotte}, dessous, tronc, angle
        # Sous la ceinture, des lames qui se recouvrent comme des tuiles ; au-dessus, de grandes plates bombées.
        lame = 0.050
        rang = (1.012 - z) / lame
        tuile = np.where((z < 1.012) & (z > 0.80), rang - np.floor(rang), 0)
        d = tronc - 0.0052 * tuile * marche(0.0, 0.3, rang)
        d = d + 0.0032 * bruit(c.p, (7, 7, 9), 3) + 0.0030 * np.exp(-((z - 1.045) / 0.030) ** 2) * np.sin(angle * 9 + 2 * bruit(c.p, 6, 0))
        d = fondre(d, boudin(s, (0.035, 0.018, 1.420), (0.120, 0.012, 1.388), 0.048, 0.052), 0.040)
        bas = 0.822 + 0.006 * np.sin(angle * 3 + 1.0)
        # L'emmanchure échancre l'épaule, l'encolure le cou ; dessous l'ourlet, la cotte sort sans jour : un creux coûterait mille triangles.
        d = ouvrir(d, boudin(s, EPAULE + v(0.020, 0.0, -0.050), EPAULE + v(0.080, 0.0, 0.060), 0.094, 0.110), 0.010)
        d = np.maximum(d, np.maximum(bas - z, z - 1.452 - 0.25 * np.minimum(y, 0.03)))
        cotte = cotte + 0.007 * marche(bas + 0.004, bas + 0.018, z) * marche(0.030, 0.0, d)  # la toile reste dessous, plis compris
        au_flanc, au_bras = self.jour(c, d, self.manche(c, MANCHE_DE_GAMBISON, False))
        d, cotte = np.maximum(d, au_flanc), np.maximum(cotte, np.minimum(au_flanc + 0.003, au_bras))
        lisse = fondre(d, dessous, 0.045)
        if not fin:
            return {TOILE: cotte, LIVREE: d}, lisse, tronc, angle
        # Le bord des plates se devine sous l'étoffe ; chaque rang porte ses rivets, par trois.
        bords = np.concatenate([1.012 - lame * np.arange(0, 4), [1.092, 1.152, 1.214, 1.278, 1.342]]).astype(np.float32)
        k = np.abs(z[:, None] - bords[None]).argmin(1)
        ecart = z - bords[k]
        dehors = marche(-0.012, -0.004, tronc)
        d = d + (0.0016 * np.exp(-((ecart + 0.0065) / 0.0030) ** 2) + 0.0008 * bruit(c.p, 40, 1) + 0.0006 * bruit(c.p, 90, 2)) * dehors
        devant = np.where((y < 0) & (z < 1.44), np.abs(x), 9)  # la fente de devant, fermée de courroies
        d = d + 0.0022 * np.exp(-(devant / 0.0028) ** 2) * dehors
        d = d - 0.0016 * np.where(np.minimum(np.abs(z - bas - 0.006), 9) < 0.0055, 1, 0) * dehors  # l'ourlet, bordé
        r = np.interp(z, self.tronc.z, self.tronc.t[0]).astype(np.float32)
        long_ = angle * (r * 0.5 + 0.075)
        groupe = 0.078
        u = (long_ / groupe + 0.5 * (k % 2)) % 1 * groupe - groupe / 2
        plus_pres = np.minimum(np.abs(u), np.abs(np.abs(u) - 0.0155))
        rivets = np.maximum(np.hypot(plus_pres, ecart - 0.0045) - 0.0047, d - 0.0024)
        rivets = np.where((np.abs(ecart) < 0.02) & (d < 0.02) & (d > -0.01) & (z < 1.40), rivets, 9)
        return {TOILE: cotte, LIVREE: d, LAITON: rivets}, lisse, tronc, angle

    def jaque(self, c, fin):
        """Une jaque sans manches, piquée de haut en bas, lacée devant, sur une cotte de laine dont on voit les manches et le bas."""
        x, y, z, s = c.x, c.y, c.z, c.s
        laine = SECONDE if self.flanc is None else TOILE  # pour ses os, une manche n'est pas un chaperon
        cotte, dessous, _, _ = self.cotte_matelassee(c, fin and self.partie is None, self.dessous, False, MANCHE_DE_COTTE, False)
        tronc, angle = self.tronc(x, y, z)
        if self.partie == "bras":
            return {laine: cotte}, dessous, tronc, angle
        tombe = marche(1.00, 0.76, z)
        tordu = angle + 0.10 * bruit(np.column_stack([np.sin(angle), np.cos(angle), z * 0.7]), 1.4, 1)
        serre = np.exp(-(np.maximum(np.abs(z - 1.045) - 0.016, 0) / 0.050) ** 1.3) * marche(0.010, 0.020, np.abs(z - 1.045))
        d = tronc + tombe * (0.0080 * np.sin(tordu * 6 + 0.4) + 0.0035 * np.sin(tordu * 11 + 1.2)) + 0.0070 * serre * (np.abs(np.sin(tordu * 9 + 1.4 * bruit(c.p, 6, 0))) - 0.45) + 0.0040 * bruit(c.p, (8, 8, 12), 3)
        d = fondre(d, boudin(s, (0.035, 0.020, 1.424), (0.145, 0.014, 1.380), 0.052, 0.064), 0.045)
        d = ouvrir(d, boudin(s, EPAULE + v(0.026, 0.0, -0.058), EPAULE + v(0.084, 0.0, 0.060), 0.084, 0.104), 0.010)  # l'emmanchure
        bas = self.ourlet + 0.092 + 0.005 * np.sin(tordu * 3 + 1.0)
        t = np.clip((0.925 - z) / (0.925 - self.ourlet), 0, 1.3)
        fente = np.where((y < 0) & (z < 0.94), np.abs(x - 0.004) - (0.003 + 0.026 * t ** 1.2), 9)
        d = np.maximum(d, np.maximum((bas - z) * 0.95, z - 1.452 - 0.25 * np.minimum(y, 0.03)))
        d = d if self.plein else ouvrir(d, np.maximum(fente, z - 0.925), 0.007)
        cotte = cotte + 0.007 * marche(bas + 0.004, bas + 0.018, z) * marche(0.030, 0.0, d)  # la laine reste dessous, plis compris
        au_flanc, au_bras = self.jour(c, d, self.manche(c, MANCHE_DE_COTTE, False))
        d, cotte = np.maximum(d, au_flanc), np.maximum(cotte, np.minimum(au_flanc + 0.003, au_bras))
        lisse = fondre(d, dessous, 0.045)
        if not fin:
            return {laine: cotte, LIVREE: d}, lisse, tronc, angle
        dehors = marche(-0.012, -0.004, tronc)
        coutures, _ = self.piqures(c, angle, d, np.full(len(d), 9.0, np.float32))
        au_bord = np.minimum(z - bas, np.where(fente > 8, 9, fente))  # l'ourlet et la fente sont bordés, sans piqûre
        d = d + (0.0060 * coutures * marche(0.012, 0.020, au_bord) + 0.0012 * bruit(c.p, 36, 0) + 0.0007 * bruit(c.p, 80, 1)) * dehors * marche(1.455, 1.430, z)
        d = d + 0.0020 * np.exp(-((au_bord - 0.016) / 0.0024) ** 2) * dehors
        devant = (y < 0) & (z > 0.93) & (z < 1.44)
        d = d + 0.0055 * np.exp(-(x / 0.0032) ** 2) * devant
        # Des lacets de cuir ferment le devant : un brin d'un bord à l'autre, un nœud, ses deux bouts qui pendent.
        k = np.clip(np.round((z - 1.098) / 0.049), 0, 7)
        q = np.column_stack([x, np.zeros_like(x), z - 1.098 - 0.049 * k]).astype(np.float32)
        penche = 0.004 * np.where(k % 2 == 0, 1, -1)
        q[:, 2] -= penche * np.clip(x / 0.018, -1, 1)
        lacet = np.minimum(boudin(q, (-0.019, 0, 0), (0.019, 0, 0), 0.0027, 0.0027), boule(q, (0.0195, 0, 0), 0.0052))
        lacet = np.minimum(lacet, np.minimum(boudin(q, (0.0195, 0, 0), (0.0165, 0, -0.026), 0.0024, 0.0020), boudin(q, (0.0195, 0, 0), (0.0265, 0, -0.022), 0.0024, 0.0020)))
        lacet = np.where(devant, np.maximum(lacet, d - 0.0036), 9)
        return {laine: cotte, LIVREE: d, CUIR: lacet}, lisse, tronc, angle

    def chaperon_releve(self, c, habit, fin):
        """Un chaperon sur la tête : la capuche s'ouvre autour du visage, son bord roulé, elle se plisse au cou ; sa cape pose sur les épaules,
        sa cornette pend dans le dos. `habit` : ce qu'il a sur les épaules, ou rien pour la tête seule."""
        x, y, z, s = c.x, c.y, c.z, c.s
        cone, tour = self.cou(x, y, z)
        crane = fondre(boule(s, (0, 0.024, 1.622), (0.0985, 0.1190, 0.1110)), boule(s, (0, 0.104, 1.672), (0.046, 0.058, 0.046)), 0.055)
        crane = crane + 0.0050 * bruit(c.p, (9, 9, 11), 1) + 0.0030 * bruit(c.p, 19, 2)
        loin = np.linalg.norm(np.column_stack([x, y - 0.012, np.minimum(z - 1.432, 0)]) / v(0.232, 0.246, 0.184), axis=1)
        d = fondre(np.maximum(np.maximum(cone - 0.0050, z - 1.575), (loin - 0.86) * 0.200), crane, 0.034)
        au_cou = np.exp(-((z - 1.478 - 0.22 * np.clip(y, -0.09, 0.07)) / 0.046) ** 2)
        d = d + 0.0070 * au_cou * np.sin(z * 112 + 2.2 * np.cos(tour) - 24 * y + 2.6 * bruit(c.p, 7, 3)) - 0.0050 * au_cou
        if habit is not None:
            a = np.arctan2(x, -(y - 0.012))
            onde = np.sin(a * 5 + 1.9 + 1.4 * bruit(c.p, 4, 1)) * 0.6 + np.sin(a * 8 + 0.4 + 1.1 * bruit(c.p, 5, 2)) * 0.4
            cape = habit - 0.0110 - 0.0080 * marche(0.45, 0.98, loin) * (onde + 0.30) - 0.0030 * bruit(c.p, (9, 9, 13), 3)
            bord = 1.0 + 0.030 * bruit(c.p, 7, 0) + 0.018 * np.sin(a * 3)
            cape = np.maximum(cape, (loin - bord) * 0.200)
            d = fondre(d, cape, 0.036)
        if not self.plein:
            visage = boule(s, (0, -0.145, 1.589), (0.0740, 0.1230, 0.0885))
            d = d - 0.0060 * np.exp(-((visage - 0.003) / 0.0100) ** 2) * marche(0.02, -0.02, y)
            d = ouvrir(d, visage, 0.004)
            if habit is not None:
                d = fondre(d, self.cornette(c), 0.010)
        if fin:
            d = d + 0.0015 * bruit(c.p, 34, 1) + 0.0008 * bruit(c.p, 88, 3)
            if habit is not None:
                d = d + 0.0018 * np.exp(-((loin - bord + 0.050) / 0.007) ** 2)
        return d

    def cornette(self, c):
        """La queue du chaperon : une bande d'étoffe, plus large que gonflée, de la pointe de la capuche au milieu du dos."""
        q = c.p * v(0.62, 1, 1)
        d = np.full(len(q), 9.0, np.float32)
        for (a, ra), (b, rb) in zip(CORNETTE, CORNETTE[1:]):
            d = np.minimum(d, boudin(q, v(a[0] * 0.62, *a[1:]), v(b[0] * 0.62, *b[1:]), ra, rb))
        return d + 0.0022 * bruit(c.p, (30, 30, 13), 1)

    def haubergeon(self, c, fin):
        """Un haubergeon de mailles sur une cotte matelassée, dont les manches le dépassent sous le coude ; par-dessus, un surcot sans manches
        à la livrée, ceint, fendu devant et derrière ; un camail qui pend du casque et laisse voir le visage."""
        x, y, z, s = c.x, c.y, c.z, c.s
        tronc, angle = self.tronc(x, y, z)
        tordu = angle + 0.15 * bruit(np.column_stack([np.sin(angle), np.cos(angle), z * 0.7]), 1.4, 1)
        tombe = marche(1.02, 0.74, z)
        toile = self.manche(c, MANCHE_DE_COTTE, fin)
        bras = self.manche(c, MANCHE_DE_MAILLES, fin, 0.165 + 0.008 * np.sin(6 * np.arctan2(s[:, 1], s[:, 0] - 0.33)))
        if self.partie == "bras":
            return {TOILE: toile, MAILLES: bras}, np.minimum(toile, bras), tronc, angle
        serre = np.exp(-(np.maximum(np.abs(z - 1.045) - 0.016, 0) / 0.060) ** 1.3) * marche(0.010, 0.020, np.abs(z - 1.045))
        epaules = boudin(s, (0.035, 0.020, 1.424), (0.150, 0.014, 1.374), 0.046, 0.058)
        # Les mailles pèsent : elles tombent droit, à peine plissées.
        sous, _ = self.dessous(x, y, z)
        sous = sous + tombe * (0.006 * np.sin(tordu * 8 + 0.9) + 0.004 * np.sin(tordu * 15 + 2.2))
        mailles = fondre(sous, epaules, 0.045)
        bas = self.ourlet + 0.004 * np.sin(tordu * 5 + 1.1)
        mailles = np.maximum(mailles, np.maximum((bas - z) * 0.95, z - 1.455))
        ouverte = lambda large: np.where(z < 0.94, np.abs(x) - (0.004 + large * np.clip((0.925 - z) / (0.925 - self.ourlet), 0, 1.3) ** 1.4), 9)
        if not self.plein:
            mailles = ouvrir(ouvrir(mailles, np.maximum(sous + 0.018, z - np.minimum(self.ourlet + 0.10 + 0.24 * np.exp(-(x / 0.075) ** 2), 0.900)), 0.006), np.maximum(ouverte(0.030), z - 0.905), 0.006)
        # Le surcot : de longs plis sous la ceinture, de courts plis au-dessus, une emmanchure large, l'encolure sous les mailles.
        d = tronc + tombe * (0.0150 * np.sin(tordu * 7 + 0.5) + 0.0120 * (np.abs(np.sin(tordu * 8.5 + 1.7 + z * 2)) - 0.5) + 0.006 * np.sin(tordu * 19 + 5 * z))
        d = d + 0.0085 * serre * (np.abs(np.sin(tordu * 11 + 1.6 * bruit(c.p, 6, 0))) - 0.45) + 0.0060 * bruit(c.p, (9, 9, 14), 3) * marche(1.04, 1.14, z)
        d = fondre(d, boudin(s, (0.035, 0.020, 1.424), (0.135, 0.014, 1.380), 0.050, 0.060), 0.045)
        d = ouvrir(d, boudin(s, EPAULE + v(0.018, 0.0, -0.060), EPAULE + v(0.080, 0.0, 0.060), 0.086, 0.110), 0.010)
        ourlet = self.ourlet + 0.068 + 0.007 * np.sin(tordu * 3 + 0.4) + 0.004 * np.sin(tordu * 8)
        d = np.maximum(d, np.maximum((ourlet - z) * 0.95, z - 1.450))
        d = np.maximum(d, -np.maximum(ouverte(0.052), z - 0.925))
        mailles = np.maximum(mailles, d + 0.0045 - 0.060 * marche(ourlet + 0.014, ourlet + 0.002, z))  # elles restent dessous, plis compris
        rideau = self.coiffe_de_mailles(c, d, 1.640)
        au_flanc, au_bras = self.jour(c, d, bras)
        d, toile = np.maximum(d, au_flanc), np.maximum(toile, au_bras + 0.003)
        mailles = np.minimum(np.minimum(np.maximum(mailles, au_flanc + 0.003), np.maximum(bras, au_bras) if self.partie is None else 9), rideau)
        lisse = np.minimum(d, mailles)
        if self.partie == "tronc":
            return {LIVREE: d, MAILLES: mailles}, lisse, tronc, angle
        if fin:
            coutures, _ = self.piqures(c, angle, np.minimum(d, mailles), toile)
            toile = toile + 0.0045 * coutures + 0.0010 * bruit(c.p, 40, 0)
            d = d + 0.0010 * bruit(c.p, 38, 0) + 0.0007 * bruit(c.p, 85, 1)
            bord = np.minimum(np.abs(z - ourlet - 0.016), np.where(z < 0.925, np.abs(ouverte(0.052) - 0.016), 9))
            d = d + 0.0016 * np.exp(-(bord / 0.0022) ** 2) + 0.0018 * np.exp(-((s[:, 0] - 0.112) / 0.0025) ** 2) * (z > 1.38)  # l'ourlet, la couture d'épaule
        return {TOILE: toile, LIVREE: d, MAILLES: mailles}, lisse, tronc, angle

    def coiffe_de_mailles(self, c, habit, haut):
        """Un camail : il épouse le menton et les joues, laisse voir le visage et s'étale sur les épaules, par-dessus `habit` ; `haut` : où il
        disparaît sous le casque."""
        cone, tour = self.cou(c.x, c.y, c.z)
        rideau = fondre(fondre(cone, self.visage(c) - 0.0085, 0.020), habit - 0.0100, 0.036)
        loin = np.linalg.norm((c.p - v(0, 0.012, 1.462)) / v(0.250, 0.222, 0.182), axis=1)
        rideau = rideau + 0.0042 * marche(0.55, 0.95, loin) * np.sin(tour * 9 + 0.4 + 1.5 * bruit(c.p, 5, 1)) + 0.0025 * bruit(c.p, (9, 9, 14), 2)
        rideau = np.maximum(np.maximum(rideau, (loin - 1.0 - 0.012 * np.sin(tour * 9)) * 0.20), c.z - haut)
        return np.maximum(rideau, -boule(c.s, (0, -0.125, 1.592), (0.0520, 0.085, 0.0660)))

    def cotte_matelassee(self, c, fin, profil, libre=True, gros=MANCHE_DE_GAMBISON, piquee=True):
        """Une cotte matelassée, ceinte, fendue devant sous la ceinture, qui tombe à mi-cuisse ; `profil` : son tour ; `libre` : sa manche, cousue
        à l'emmanchure, s'écarte du flanc dessous ; `gros` : ce qu'elle a d'épais ; `piquee` : sinon, c'est de la laine unie."""
        x, y, z, s = c.x, c.y, c.z, c.s
        tronc, angle = profil(x, y, z)
        # Les pans : de larges godets qui naissent sous la ceinture et s'ouvrent vers l'ourlet.
        tombe = marche(1.02, 0.72, z)
        tordu = angle + 0.16 * bruit(np.column_stack([np.sin(angle), np.cos(angle), z * 0.7]), 1.4, 1)
        tronc = tronc + tombe * (0.010 * np.sin(tordu * 6 + 0.9) + 0.007 * np.sin(tordu * 11 + 2.2 + z * 2))
        # La ceinture serre : de courts plis au-dessus et au-dessous d'elle.
        serre = np.exp(-(np.maximum(np.abs(z - 1.045) - 0.016, 0) / 0.055) ** 1.3) * marche(0.010, 0.020, np.abs(z - 1.045))
        tronc = tronc + 0.0075 * serre * (np.abs(np.sin(tordu * 10 + 1.6 * bruit(c.p, 6, 0))) - 0.45)
        # La poitrine tire et se creuse un peu, de biais.
        tronc = tronc + 0.0060 * bruit(c.p, (8, 8, 13), 3) * marche(1.02, 1.12, z) + 0.004 * bruit(c.p, (5, 5, 5), 2)
        epaules = boudin(s, (0.035, 0.020, 1.424), (0.150, 0.014, 1.374), 0.050, 0.064)
        haut = fondre(tronc, epaules, 0.045)
        manche = self.manche(c, gros, fin)
        if self.partie == "bras":
            return manche, manche, tronc, angle
        # Le bas : l'ourlet, le creux sous les pans, la fente de devant.
        bas = self.ourlet + 0.008 * np.sin(tordu * 3 + 1.1) + 0.005 * np.sin(tordu * 7)
        haut = np.maximum(haut, np.maximum((bas - z) * 0.95, z - 1.468 - 0.20 * np.minimum(y, 0.04)))
        t = np.clip((0.925 - z) / (0.925 - self.ourlet), 0, 1.3)
        fente = np.where((y < 0) & (z < 0.94), np.abs(x - 0.010 - 0.018 * t) - (0.004 + 0.040 * t ** 1.4), 9)
        profond = np.minimum(self.ourlet + 0.10 + 0.26 * np.exp(-(x / 0.075) ** 2) * (y < 0), 0.905)
        creux = np.maximum(tronc + 0.021, z - profond)
        haut = haut if self.plein else ouvrir(ouvrir(haut, creux, 0.006), np.maximum(fente, z - 0.925), 0.008)
        if self.partie == "tronc":
            return haut, fondre(haut, manche, 0.036), tronc, angle
        couture = 0.036
        if libre:
            au_flanc, au_bras = self.jour(c, haut, manche)
            haut, manche, couture = np.maximum(haut, au_flanc), np.maximum(manche, au_bras), 0.036 * marche(0.100, 0.062, (s - EPAULE) @ BRAS) + 1e-4
        d = lisse = fondre(haut, manche, couture)
        if fin and not piquee:
            d = d + 0.0016 * bruit(c.p, (34, 34, 26), 0) + 0.0008 * bruit(c.p, 78, 1) - 0.0016 * (np.abs(z - bas - 0.008) < 0.006) + 0.0018 * np.exp(-(((s - POIGNET) @ DOIGTS + 0.016) / 0.0022) ** 2) * (manche < haut)
        elif fin:
            coutures, bande = self.piqures(c, angle, haut, manche)
            dehors = marche(-0.012, -0.004, tronc)  # la doublure, dedans, n'est pas piquée
            plat = marche(0.010, 0.022, z - bas) * marche(0.004, 0.012, np.where(fente > 8, 1, fente)) * marche(1.45, 1.42, z)
            d = d + (0.0062 * coutures + 0.0018 * bruit(c.p, 34, 0)) * dehors * plat + 0.0010 * bruit(c.p, 75, 1)
            d = d + 0.0022 * (1 - marche(0.0, 0.0035, np.abs(haut - manche))) * (z > 1.15)  # la couture de l'emmanchure
            # Des boutons d'étoffe, du col à la ceinture.
            k = np.round((z - 1.10) / 0.047)
            bouton = np.where((k >= 0) & (k <= 7) & (y < 0), np.hypot(x - 0.004, z - 1.10 - 0.047 * k) - 0.0075, 9)
            d = d - 0.0045 * marche(0.002, -0.004, bouton) + 0.003 * np.exp(-((x + 0.012) / 0.003) ** 2) * (y < 0) * (z > 1.06) * (z < 1.44)
        return d, lisse, tronc, angle

    # ---------- Ce que la peinture demande ----------

    def creux(self, c, qui):
        """Le fond des piqûres, de 0 à 1 : la crasse s'y loge et l'étoffe y est à l'ombre."""
        r = np.zeros(len(qui), np.float32)
        la = qui == self.pique
        if la.any():
            q = Points(c.p[la])
            tronc, angle = self.tronc(q.x, q.y, q.z)
            _, bande = self.piqures(q, angle, tronc, self.manche(q, MANCHE_DE_GAMBISON, False) if self.fiche["habit"] != "jaque" else np.full(len(tronc), 9.0, np.float32))
            r[la] = np.clip(bande, 0, 1) ** 2 * marche(1.46, 1.42, q.z)
        return r

    def vif(self, c, qui):
        """Le bord usé d'une tôle portée, de 0 à 1."""
        return np.zeros(len(qui), np.float32)

    def plan_des_mailles(self, c):
        """Les mailles à plat : la longueur autour du corps ou du membre, et la chute."""
        t, _, tourne = self.repere_du_bras(c)
        tronc, angle = self.tronc(c.x, c.y, c.z)
        s = c.s
        t = np.minimum(t, np.maximum((s - EPAULE) @ BRAS, -0.12) + 9 * (t > 0.02))  # au-dessus de l'épaule, les rangs montent encore
        au_bras = np.minimum(le_long(s, EPAULE, COUDE)[1], le_long(s, COUDE, POIGNET)[1]) - 0.055 < tronc
        return np.where(au_bras[:, None], np.column_stack([tourne * 0.055, -t]), np.column_stack([angle * 0.170, c.z]))

    # ---------- Les jambes ----------

    def chausses(self, c, fin):
        s, z = c.s, c.z
        cuisse, tibia = boudin(s, HANCHE, GENOU, 0.090, 0.062), boudin(s, GENOU, CHEVILLE, 0.059, 0.041)
        d = fondre(cuisse, tibia, 0.03)
        d = fondre(d, boule(s, (0.108, 0.028, 0.365), (0.054, 0.058, 0.110)), 0.03)
        d = fondre(d, boule(s, (0, 0.004, 0.885), (0.150, 0.118, 0.090)), 0.04)
        plis = np.exp(-((z - 0.47) / 0.060) ** 2) + 0.6 * np.exp(-((z - 0.345) / 0.035) ** 2)
        d = d + 0.0052 * plis * np.sin(z * 135 + 5 * bruit(c.p, (9, 9, 6), 2)) + 0.0050 * bruit(c.p, (12, 12, 26), 2) + 0.004 * bruit(c.p, (8, 8, 6), 1)
        if fin:
            d = d + 0.0010 * bruit(c.p, 60, 0)
        return d

    def bottines(self, c, fin):
        """Des bottines de cuir, à mi-mollet, le haut rabattu, serrées à la cheville par deux courroies."""
        s, z, haut = c.s, c.z, float(self.fiche["bottes_m"])
        axe = CHEVILLE + (GENOU - CHEVILLE) * np.clip((z - CHEVILLE[2]) / (GENOU[2] - CHEVILLE[2]), -0.1, 1.0)[:, None]
        rayon = courbe((0.05, 0.10, 0.15, 0.22, 0.30, 0.42), (0.047, 0.0455, 0.0475, 0.0560, 0.0640, 0.0680), z).astype(np.float32)
        tige = np.hypot(s[:, 0] - axe[:, 0], s[:, 1] - axe[:, 1] - 0.004) - rayon
        plis = np.exp(-((z - 0.125) / 0.045) ** 2)
        tige = tige + 0.0042 * plis * np.sin(z * 210 + 6 * bruit(c.p, (12, 12, 7), 1)) + 0.0040 * bruit(c.p, (14, 14, 22), 3)
        bord = haut + 0.006 * np.sin(np.arctan2(s[:, 0] - axe[:, 0], s[:, 1] - axe[:, 1]) * 2 + 1)
        tige_ = np.maximum(np.maximum(tige, z - bord), 0.045 - z)
        revers = np.maximum(tige - 0.0075, np.abs(z - bord + 0.026) - 0.028)
        d = fondre(tige_, revers, 0.004)
        pied = boudin(s, CHEVILLE + v(0.0, 0.014, -0.044), ORTEILS + v(0, 0.02, 0.018), 0.0425, 0.0400)
        pied = fondre(pied, boudin(s, ORTEILS + v(0, 0.02, 0.015), ORTEILS + v(0.004, -0.066, 0.002), 0.0385, 0.0225), 0.02)
        pied = fondre(pied, boule(s, CHEVILLE + v(0, -0.028, -0.012), (0.036, 0.052, 0.040)), 0.03)  # le cou-de-pied
        d = fondre(d, pied, 0.026)
        semelle = np.maximum(pied - 0.0030, np.abs(z - 0.007) - 0.007)
        d = np.maximum(np.minimum(d, semelle), -z)
        for h, l in ((0.118, 0.0085), (0.205, 0.0075)) if haut > 0.21 else ((0.118, 0.0085),):
            d = np.minimum(d, np.maximum(tige - 0.0042, np.abs(z - h - 0.10 * (s[:, 1] - 0.02)) - l))
        if fin:
            d = d + 0.0013 * bruit(c.p, 42, 0) + 0.0007 * bruit(c.p, 110, 2)
        return d

    # ---------- La ceinture et la bourse ----------

    def bourse(self, c):
        """Une bourse de cuir pendue à la ceinture, à droite, son rabat, son bouton de laiton. La ceinture, elle, est une pièce dure."""
        q = (c.p - v(-0.150, -0.118, 0.950)) @ TOUR_DE_BOURSE
        sac = boule(q, (0, 0, -0.012), (0.056, 0.030, 0.066))
        sac = fondre(sac, bloc(q, (0, 0, 0.022), np.eye(3), (0.046, 0.022, 0.030), 0.016), 0.02) + 0.003 * bruit(c.p, 22, 1)
        rabat = np.maximum(np.maximum(sac - 0.0050, 0.004 + 0.022 * np.abs(q[:, 0] / 0.05) ** 2 - q[:, 2] - 0.020), q[:, 1] - 0.004)
        sac = np.minimum(np.minimum(sac, rabat), bloc(q, (0, 0.004, 0.078), np.eye(3), (0.017, 0.007, 0.045), 0.004))
        return sac, boule(q, (0, -0.0335, -0.018), 0.0065)

    def rayon(self, depart, vers, loin=0.32):
        """À quelle distance de `depart`, vers `vers`, on sort du seul habit : ni manches, ni chaperon, ni bourse."""
        r = np.linspace(0.0, loin, 90)
        p = np.asarray(depart, float)[:, None] + np.asarray(vers, float)[:, None] * r[None, :, None]
        garde, self.partie = self.partie, "tronc"
        c = Points(self.au_repere(p.reshape(-1, 3).astype(np.float32))[0])
        d = np.min(list(getattr(self, self.fiche["habit"])(c, False)[0].values()), 0).reshape(len(p), -1)
        self.partie = garde
        fin = []
        for ligne in d:
            dans = np.nonzero(ligne < 0)[0]
            k = min(dans[-1], len(r) - 2) if len(dans) else 0
            fin.append(r[k] + (r[k + 1] - r[k]) * np.clip(ligne[k] / min(ligne[k] - ligne[k + 1], -1e-9), 0, 1))
        return np.array(fin)

    # ---------- Le chaperon rabattu ----------

    def chaperon_rabattu(self, c, habit, fin, ample=1.0):
        """Un chaperon baissé : sa cape couvre les épaules, déchiquetée à l'ourlet, et sa coiffe fait un gros rouleau autour du cou ; `ample` :
        jusqu'où elle descend."""
        x, y, z, s = c.x, c.y, c.z, c.s
        a = np.arctan2(x, -(y - 0.012))
        rayons = v(0.292, 0.315, 0.242) * ample
        loin = np.linalg.norm((c.p - v(0, 0.012, 1.432)) / rayons, axis=1)
        # De longs plis partent du cou et s'ouvrent vers l'ourlet ; devant, l'étoffe fait gouttière.
        ouvre = marche(0.30, 0.95, loin)
        onde = np.sin(a * 5 + 0.8 + 1.5 * bruit(c.p, 4, 1)) * 0.6 + np.sin(a * 9 + 2.4 + 1.2 * bruit(c.p, 5, 2)) * 0.4
        cape = habit - 0.0125 - 0.0085 * ouvre * (onde + 0.35) - 0.0035 * bruit(c.p, (9, 9, 13), 3)
        gouttiere = np.exp(-(x / 0.10) ** 2) * (y < 0) * marche(1.44, 1.36, z) * marche(1.22, 1.30, z)
        cape = cape - 0.0060 * gouttiere * np.sin((z + 1.1 * x * x) * 95 + 2 * bruit(c.p, 6, 0))
        dents = np.abs(((a * 21 / (2 * np.pi) + 0.25 * bruit(c.p, 3, 3)) % 1) - 0.5) * 2
        bord = 1.0 + 0.060 * (dents - 0.5) + 0.035 * bruit(c.p, 11, 0)
        cape = np.maximum(cape, (loin - bord) * 0.235)
        # Le rouleau : deux bourrelets l'un sur l'autre, plus bas devant.
        z0 = 1.447 + 0.20 * np.minimum(y, 0.05)
        gros = 0.0285 + 0.0045 * np.sin(a * 2 + 0.7) + 0.0045 * bruit(c.p, 9, 1)
        haut = np.hypot((np.hypot(x / 0.078, (y - 0.014) / 0.084) - 1) * 0.081, (z - z0 - 0.020) * 0.90) - gros * 0.86
        bas = np.hypot((np.hypot(x / 0.100, (y - 0.018) / 0.104) - 1) * 0.102, (z - z0 + 0.020) * 0.95) - gros
        rouleau = fondre(haut, bas, 0.010)
        poche = boule(s, (0, 0.128, 1.402), (0.076, 0.045, 0.078)) + 0.007 * np.sin(z * 75 + 9 * np.abs(x) + 3 * bruit(c.p, 7, 2))
        rouleau = fondre(rouleau, poche, 0.030)
        rouleau = rouleau + 0.0050 * np.sin(a * 4 + z * 120 + 4 * bruit(c.p, 7, 3)) * 0.8 + 0.0035 * bruit(c.p, 17, 2)
        d = fondre(cape, rouleau, 0.022)
        if fin:
            d = d + 0.0016 * bruit(c.p, 36, 1) + 0.0008 * bruit(c.p, 90, 3)
            d = d + 0.0018 * np.exp(-((loin - bord + 0.045) / 0.006) ** 2)  # la couture de l'ourlet
        return d

    # ---------- Les os de chaque sommet ----------

    def poids(self, points):
        """Quatre os par point et leur part. Une main est toute à la main, une bottine à son pied ; un pan suit sa cuisse."""
        q, _ = self.au_repere(np.asarray(points, np.float32))
        c = Points(q)
        self.flanc = np.zeros(len(q), bool)
        couches, flanc, self.flanc = self.couches(c, False), self.flanc, None
        noms = np.array(list(couches))
        qui = noms[np.stack(list(couches.values()), 1).argmin(1)]
        p, s, x, z, n = c.p, c.s, c.x, c.z, len(q)
        w, gauche = np.zeros((n, len(OS))), x > 0

        def verser(os_, part):
            for nom, k in (("Left", gauche), ("Right", ~gauche)):
                w[k, RANG[nom + os_]] += part[k]

        def chaine(noms_, doux_):
            """La part de chaque os d'une chaîne, d'après la place du point le long d'elle."""
            t = [R["Left" + o] for o in noms_]
            r = [np.ones(n)]
            for k in range(1, len(noms_)):
                avant = dir_(t[k - 1], t[k])
                d = gestes.unite(avant + (dir_(t[k], t[k + 1]) if k + 1 < len(noms_) else avant)).astype(np.float32)
                passe = marche(-doux_[k - 1], doux_[k - 1], (s - t[k]) @ d)
                r.append(r[-1] * passe)
                r[-2] = r[-2] * (1 - passe)
            return r
        # Le tronc et la tête, par étages.
        reste, tronc = np.ones(n), np.zeros_like(w)
        for nom, ou, demi in (("Head", 1.525, 0.022), ("Neck", 1.440, 0.028), ("Spine2", 1.27, 0.065), ("Spine1", 1.15, 0.06), ("Spine", 1.03, 0.06)):
            la = marche(ou - demi, ou + demi, z)
            tronc[:, RANG[nom]] = reste * la
            reste = reste * (1 - la)
        tronc[:, RANG["Hips"]] = reste
        tete = (qui == PEAU) & (z > 1.44) | (qui == CHEVEUX) | (qui == CUIR) & (z > 1.46)
        haut = marche(1.470, 1.515, z)
        for k, part in ((RANG["Head"], haut), (RANG["Neck"], 1 - haut)):
            tronc[:, k] = np.where(tete, part, tronc[:, k])
        tronc[np.ix_(tete, [RANG[o] for o in ("Hips", "Spine", "Spine1", "Spine2")])] = 0
        # Le chaperon : son rouleau tient au cou et au dos, sa cape à la poitrine et aux épaules.
        chaperon = qui == SECONDE
        if chaperon.any() and self.fiche["chaperon"] in ("rabattu", "court"):
            cou = np.where(chaperon, 0.45 * marche(1.42, 1.48, z), 0)
            for k in range(len(OS)):
                tronc[:, k] = np.where(chaperon, 0, tronc[:, k])
            tronc[:, RANG["Neck"]] += cou
            poitrine = np.where(chaperon, (1 - cou) * marche(1.20, 1.30, z), 0)
            tronc[:, RANG["Spine2"]] += poitrine
            tronc[:, RANG["Spine1"]] += np.where(chaperon, 1 - cou - poitrine, 0)
        elif chaperon.any() and self.fiche["chaperon"] == "relevé":  # sur la tête, la capuche la suit, sa cape tient à la poitrine ; sa cornette passe de l'une à l'autre
            queue = chaperon & (c.y > 0.10) & (self.cornette(c) < 0.004)
            tete_ = np.where(queue, marche(1.28, 1.62, z), marche(1.468, 1.520, z))
            cou = np.where(queue, 0, marche(1.405, 1.465, z) * (1 - tete_))
            for k in range(len(OS)):
                tronc[:, k] = np.where(chaperon, 0, tronc[:, k])
            for nom, part in (("Head", tete_), ("Neck", cou), ("Spine2", 1 - tete_ - cou)):
                tronc[:, RANG[nom]] += np.where(chaperon, part, 0)
        # Le bras : ce qui est plus près de la manche que du corps.
        t1, d1 = le_long(s, EPAULE, COUDE)
        t2, d2 = le_long(s, COUDE, POIGNET + DOIGTS * 0.12)
        au_bras = np.minimum(d1 - 0.062, d2 - 0.050)
        au_tronc = np.minimum(boule(s, (0, 0.010, 1.255), (0.165, 0.135, 0.20)), boule(s, (0, 0.0, 1.0), (0.18, 0.15, 0.24)))
        bras = marche(-0.040, 0.042, au_tronc - au_bras) * marche(0.060, 0.028, au_bras)
        if self.sans_manches:  # c'est la manche, dessous, qui s'étire à l'aisselle, d'autant moins qu'elle est près de l'emmanchure
            habit = np.min([d for m, d in couches.items() if m in self.sans_manches], 0)
            bras = np.maximum(marche(0.0, 0.085, habit), marche(*self.libre, (s - EPAULE) @ BRAS)) * marche(0.060, 0.028, au_bras)
            bras = np.where(np.isin(qui, self.sans_manches) | flanc, 0, bras)
        else:  # une manche cousue : passé l'aisselle, le flanc la quitte et elle quitte le flanc
            t = (s - EPAULE) @ BRAS
            bras = np.where(flanc, bras * marche(0.165, 0.095, t), np.maximum(bras, marche(0.095, 0.160, t) * marche(0.060, 0.028, au_bras)))
        bras = np.where((z > 1.455) | tete, 0, bras)
        parts = chaine(("Arm", "ForeArm", "Hand"), (0.050, 0.018))
        main = (qui == PEAU) & (z < 1.2)
        poing = marche(-0.012, 0.028, (s - POIGNET) @ DOIGTS)  # la peau du poignet se plie sur quatre centimètres
        parts = [np.where(main, 0, parts[0]), np.where(main, 1 - poing, parts[1] + parts[2]), np.where(main, poing, 0)]
        bras = np.where(main, 1.0, bras)
        a_l_epaule = marche(-0.095, 0.055, (s - EPAULE) @ BRAS + 0.35 * (s[:, 0] - EPAULE[0]))
        w += tronc * (1 - bras)[:, None]
        for k, o in enumerate(("Arm", "ForeArm", "Hand")):
            verser(o, bras * parts[k] * (a_l_epaule if k == 0 else 1))
        verser("Shoulder", bras * parts[0] * (1 - a_l_epaule))
        # Le haut des épaules et la cape suivent un peu la clavicule.
        clavicule = np.where(~tete & (z > 1.25), 0.55 * marche(0.045, 0.13, s[:, 0]) * marche(1.26, 1.36, z) * marche(1.50, 1.45, z) * (1 - bras), 0)
        w *= (1 - clavicule)[:, None]
        verser("Shoulder", clavicule)
        # Les jambes : chausses et bottines.
        jambe = ((qui == CHAUSSES) | (qui == CUIR) & (z < 0.42)) & (z < 0.93)
        cotes = chaine(("UpLeg", "Leg", "Foot", "ToeBase"), (0.050, 0.030, 0.022))
        bassin = np.where(jambe, marche(0.845, 0.925, z + 0.35 * np.maximum(0, 0.06 - s[:, 0])), 0)
        w[jambe] = 0
        w[:, RANG["Hips"]] += bassin
        for k, o in enumerate(("UpLeg", "Leg", "Foot", "ToeBase")):
            verser(o, np.where(jambe, cotes[k] * (1 - bassin), 0))
        # Les pans pendent des hanches, et chaque cuisse pousse le sien ; la fente les sépare devant.
        jupe = ~jambe & (z < 1.02) & (bras < 0.5) & (z > 0.42)
        dur = jupe & ((qui == CUIR) | (qui == LAITON)) & (z > 0.86)  # la bourse et la boucle ne se plient pas
        suit = np.where(jupe, 0.92 * marche(1.00, 0.70, z), 0)
        suit = np.where(dur, 0.22, suit)
        mollet = suit * 0.5 * marche(0.60, 0.25, z)
        demi = np.where(c.y < 0, 0.055, 0.13)
        g = marche(-1.0, 1.0, x / demi)
        w *= (1 - suit)[:, None]
        for nom, part in (("Left", g), ("Right", 1 - g)):
            w[:, RANG[nom + "UpLeg"]] += (suit - mollet) * part
            w[:, RANG[nom + "Leg"]] += mollet * part
        ordre = np.argsort(-w, 1)[:, :4]
        part = np.take_along_axis(w, ordre, 1)
        return ordre, part / part.sum(1, keepdims=True), qui


# La queue du chaperon, de la pointe de la capuche au milieu du dos : où elle passe, sa demi-épaisseur.
CORNETTE = [((0.0, 0.150, 1.668), 0.0190), ((0.003, 0.178, 1.628), 0.0135), ((0.008, 0.180, 1.540), 0.0098), ((0.012, 0.183, 1.440), 0.0092), ((0.018, 0.188, 1.360), 0.0090), ((0.024, 0.176, 1.250), 0.0088), ((0.030, 0.163, 1.150), 0.0085)]


def s_x(c):
    return c.s[:, 0]


def _tour_de_bourse():
    a, b = np.radians(-52.0), np.radians(6.0)
    r = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]]) @ np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    return r.astype(np.float32)


TOUR_DE_BOURSE = _tour_de_bourse()
