"""Le squelette du cheval de guerre et ses allures, puis les gestes du cavalier qui le monte.

Même repère que `gestes.py` : x vers la gauche du corps, y vers sa queue, z vers le haut, en mètres ; le cheval regarde vers -y,
et le sol est à zéro sous le milieu de son tronc.

Une allure est une fonction du temps, de 0 à 1. Elle dit où est le tronc et où vont les quatre pieds ; le calcul plie les jambes. Un
sabot posé recule à la vitesse de l'allure : le jeu fait avancer le cheval d'autant, et rien ne glisse. Sous le poids le boulet
descend, l'épaule remonte le long des côtes ; le jarret et le grasset, que les mêmes cordes tiennent, se plient et s'ouvrent ensemble.
"""

from __future__ import annotations

import math

import numpy as np

import gestes
from gestes import RANG, doux, mener, onde, repere, rx, ry, rz, unite
from gestes_de_guerre import BIAIS, MILIEU, RECUL, Guerrier, PiqueEtEcu, bras_qui_tombent, choir, couche, entre, suite, tomber_derriere, tomber_devant, tour_de, tourner_de

V = lambda *c: np.array(c, float)

# ---------- Le squelette ----------

# Au repos, d'aplomb, 1,55 m au garrot : la tête de chaque os. La gauche suffit ; la droite est son image.
_MILIEU = {
    "Croupe": (None, (0, 0.30, 1.34)), "Dos": ("Croupe", (0, 0.20, 1.31)),
    "Cou": ("Dos", (0, -0.52, 1.24)), "Cou1": ("Cou", (0, -0.70, 1.45)), "Cou2": ("Cou1", (0, -0.86, 1.66)), "Tete": ("Cou2", (0, -1.000, 1.845)),
    "Queue": ("Croupe", (0, 0.700, 1.390)), "Queue1": ("Queue", (0, 0.800, 1.230)), "Queue2": ("Queue1", (0, 0.830, 0.950)),
}
_JAMBES = {
    "Epaule": ("Dos", (0.115, -0.460, 1.330)), "AvantBras": ("Epaule", (0.160, -0.385, 0.920)), "CanonAv": ("AvantBras", (0.152, -0.436, 0.495)),
    "PaturonAv": ("CanonAv", (0.148, -0.446, 0.183)), "SabotAv": ("PaturonAv", (0.148, -0.512, 0.082)),
    "Cuisse": ("Croupe", (0.120, 0.545, 1.250)), "Jambe": ("Cuisse", (0.176, 0.388, 0.930)), "CanonAr": ("Jambe", (0.154, 0.676, 0.594)),
    "PaturonAr": ("CanonAr", (0.150, 0.690, 0.203)), "SabotAr": ("PaturonAr", (0.150, 0.618, 0.085)),
}
PARENTS = {nom: p for nom, (p, _) in _MILIEU.items()}
REPOS = {nom: np.array(ou, float) for nom, (_, ou) in _MILIEU.items()}
for _cote, _s in (("G", 1), ("D", -1)):
    for _nom, (_p, _ou) in _JAMBES.items():
        PARENTS[_nom + _cote] = _p + _cote if _p in _JAMBES else _p
        REPOS[_nom + _cote] = np.array((_s * _ou[0], *_ou[1:]), float)
OS_DU_CHEVAL = list(PARENTS)
COEUR = np.array([0.0, -0.15, 1.10])  # le milieu de sa masse : le tronc tourne autour
AVANT = np.array([0.0, -1.0, 0.0])


# ---------- Doser ----------

def boucle(t, cles):
    """La valeur au temps t d'une courbe qui passe par les points (temps, valeur…) et se referme sur elle-même, sans à-coup."""
    c = np.array([np.concatenate([[k[0]], np.ravel(np.asarray(k[1:], float))]) for k in cles], float)
    s, y, n = c[:, 0], c[:, 1:], len(c)
    h = np.diff(np.append(s, s[0] + 1))
    A, b = np.zeros((n, n)), np.zeros((n, y.shape[1]))
    for k in range(n):
        a, d = h[k - 1], h[k]
        A[k, k - 1] += a
        A[k, k] += 2 * (a + d)
        A[k, (k + 1) % n] += d
        b[k] = 6 * ((y[(k + 1) % n] - y[k]) / d - (y[k] - y[k - 1]) / a)
    m = np.linalg.solve(A, b)
    t = (t - s[0]) % 1.0 + s[0]
    k = int(np.searchsorted(s, t, "right")) - 1
    l, u = h[k], t - s[k]
    e, j = l - u, (k + 1) % n
    r = (m[k] * e ** 3 + m[j] * u ** 3) / (6 * l) + (y[k] / l - m[k] * l / 6) * e + (y[j] / l - m[j] * l / 6) * u
    return r if len(r) > 1 else float(r[0])


def trajet(t, cles, depart=None, arrivee=None):
    """La valeur au temps t d'une courbe qui passe une fois par les points (temps, valeur…) ; `depart`, `arrivee` : ses pentes aux deux
    bouts (nulles si on n'en dit rien)."""
    c = np.array([np.concatenate([[k[0]], np.ravel(np.asarray(k[1:], float))]) for k in cles], float)
    s, y, n = c[:, 0], c[:, 1:], len(c)
    t = min(max(t, s[0]), s[-1])
    h = np.diff(s)
    A, b = np.zeros((n, n)), np.zeros((n, y.shape[1]))
    d0, d1 = (np.zeros(y.shape[1]) if d is None else np.ravel(np.asarray(d, float)) for d in (depart, arrivee))
    A[0, :2], b[0] = (2 * h[0], h[0]), 6 * ((y[1] - y[0]) / h[0] - d0)
    A[-1, -2:], b[-1] = (h[-1], 2 * h[-1]), 6 * (d1 - (y[-1] - y[-2]) / h[-1])
    for k in range(1, n - 1):
        A[k, k - 1:k + 2] = h[k - 1], 2 * (h[k - 1] + h[k]), h[k]
        b[k] = 6 * ((y[k + 1] - y[k]) / h[k] - (y[k] - y[k - 1]) / h[k - 1])
    m = np.linalg.solve(A, b)
    k = min(int(np.searchsorted(s, t, "right")) - 1, n - 2)
    l, u = h[k], t - s[k]
    e = l - u
    r = (m[k] * e ** 3 + m[k + 1] * u ** 3) / (6 * l) + (y[k] / l - m[k] * l / 6) * e + (y[k + 1] / l - m[k + 1] * l / 6) * u
    return r if len(r) > 1 else float(r[0])


def bosse(t, milieu, demi):
    """Une bosse de 0 à 1, sur un tour : haute à `milieu`, nulle à `demi` de là."""
    d = abs((t - milieu + 0.5) % 1.0 - 0.5) / demi
    return doux(1 - d) if d < 1 else 0.0


# ---------- Le cheval dans une pose ----------

def _longueur(a, b):
    return float(np.linalg.norm(REPOS[a] - REPOS[b]))


BRAS, HAUT_DE_JAMBE = _longueur("EpauleG", "AvantBrasG"), (_longueur("AvantBrasG", "CanonAvG"), _longueur("CanonAvG", "PaturonAvG"))
FEMUR, TIBIA, CANON = _longueur("CuisseG", "JambeG"), _longueur("JambeG", "CanonArG"), _longueur("CanonArG", "PaturonArG")


def _angle(a, b, c):
    u, w = unite(a - b), unite(c - b)
    return math.degrees(math.acos(float(np.clip(u @ w, -1, 1))))


GRASSET, JARRET = _angle(REPOS["CuisseG"], REPOS["JambeG"], REPOS["CanonArG"]), _angle(REPOS["JambeG"], REPOS["CanonArG"], REPOS["PaturonArG"])


def _derriere(q):
    """La jambe de derrière pliée de `q` degrés : où sont le grasset, le jarret et le boulet, la hanche à l'origine et la cuisse vers le
    bas, dans le plan (avant, haut)."""
    a = math.radians(180 - (GRASSET - q))
    b = math.radians(180 - (JARRET - 0.90 * q))
    grasset = np.array([0.0, -FEMUR])
    # Le tibia part en arrière du fémur, le canon revient en avant du tibia.
    d = np.array([-math.sin(a), -math.cos(a)])
    jarret = grasset + TIBIA * d
    e = np.array([d[0] * math.cos(b) - d[1] * math.sin(b), d[0] * math.sin(b) + d[1] * math.cos(b)])
    return grasset, jarret, jarret + CANON * e


_PLIS = np.linspace(-32, 95, 255)
_PORTEES = np.array([np.linalg.norm(_derriere(q)[2]) for q in _PLIS])
PORTEE_AR, PORTEE_AV = float(_PORTEES.max()), BRAS + sum(HAUT_DE_JAMBE)


class Cheval:
    """Le cheval dans une pose : on place son tronc, puis ses pieds, son encolure et sa queue. Chaque os y a sa rotation et sa tête."""

    def __init__(self):
        self.r, self.p = {o: np.eye(3) for o in OS_DU_CHEVAL}, {o: REPOS[o].copy() for o in OS_DU_CHEVAL}
        self.manque = 0.0  # de combien le pied le plus mal servi est resté court
        self.souffle = 0.0  # de quelle part ses flancs s'ouvrent quand il respire

    def suivre(self, os_, tour=np.eye(3), pousse=(0, 0, 0)):
        """Un os suit son parent, tourné de `tour` dans les axes du repos et poussé un peu."""
        parent = PARENTS[os_]
        self.r[os_] = self.r[parent] @ tour
        self.p[os_] = self.p[parent] + self.r[parent] @ (REPOS[os_] - REPOS[parent] + np.asarray(pousse, float))
        return self

    def tronc(self, ou=(0, 0, 0), pique=0.0, roule=0.0, cap=0.0, reins=0.0, cambre=0.0, bascule=0.0):
        """Le tronc, déplacé de `ou` : `pique` le nez vers le bas, `roule` vers sa gauche, `cap` tourné vers sa gauche ; `reins` : de combien
        la croupe remonte, négatif quand elle s'engage sous lui ; `cambre` : elle chasse de côté ; `bascule` : sa hanche gauche descend."""
        r = rz(cap) @ ry(roule) @ rx(pique)
        self.r["Dos"], self.p["Dos"] = r, COEUR + np.asarray(ou, float) + r @ (REPOS["Dos"] - COEUR)
        c = r @ rz(cambre) @ ry(bascule) @ rx(reins)
        self.r["Croupe"], self.p["Croupe"] = c, self.p["Dos"] + c @ (REPOS["Croupe"] - REPOS["Dos"])
        return self

    def tete(self, base=0.0, milieu=0.0, haut=0.0, nuque=0.0, tour=0.0, penche=0.0):
        """L'encolure, d'os en os : un angle positif la baisse vers l'avant. `tour` : vers sa gauche."""
        for os_, a, part in (("Cou", base, 0.25), ("Cou1", milieu, 0.30), ("Cou2", haut, 0.25), ("Tete", nuque, 0.20)):
            self.suivre(os_, rz(tour * part) @ ry(penche * part) @ rx(a))
        return self

    def queue(self, leve=(0.0, 0.0, 0.0), cote=(0.0, 0.0, 0.0)):
        """La queue : `leve`, de combien chaque os se relève en arrière ; `cote`, de combien il va vers la gauche."""
        for os_, a, b in zip(("Queue", "Queue1", "Queue2"), leve, cote):
            self.suivre(os_, ry(-b) @ rx(a))
        return self

    # ---------- Les pieds ----------

    def _dresser(self, os_, a, b, vers):
        """Tourne un os pour que son bout suive la ligne de a à b, son côté avant tourné vers `vers`."""
        suite = {"Epaule": "AvantBras", "AvantBras": "CanonAv", "CanonAv": "PaturonAv", "Cuisse": "Jambe", "Jambe": "CanonAr", "CanonAr": "PaturonAr"}[os_[:-1]] + os_[-1]
        self.r[os_], self.p[os_] = repere(b - a, vers) @ repere(REPOS[suite] - REPOS[os_], AVANT).T, a

    def pied(self, cote, avant, couronne, pique_du_sabot, pique_du_paturon, porte=True, epaule=None, sens=None):
        """Pose un pied : `couronne`, où est la tête du sabot ; les piques, en degrés, le tournent la pince vers le bas. Devant, un pied qui
        `porte` (de 0 à 1) a le genou droit, et l'épaule s'y prête ; en l'air, `epaule` donne son angle et ce qu'elle a glissé le long des
        côtes."""
        t = "Av" if avant else "Ar"
        cap = np.eye(3) if sens is None else sens
        vers = cap @ AVANT
        sabot, paturon = "Sabot" + t + cote, "Paturon" + t + cote
        self.r[sabot], self.p[sabot] = cap @ rx(pique_du_sabot), np.asarray(couronne, float)
        self.r[paturon] = cap @ rx(pique_du_paturon)
        boulet = self.p[paturon] = self.p[sabot] - self.r[paturon] @ (REPOS[sabot] - REPOS[paturon])
        if avant:
            return self._devant(cote, boulet, vers, porte, epaule)
        return self._arriere(cote, boulet, vers)

    def _arriere(self, cote, boulet, vers):
        self.suivre("Cuisse" + cote)
        h = self.p["Cuisse" + cote]
        d = boulet - h
        l = float(np.linalg.norm(d))
        self.manque = max(self.manque, l - PORTEE_AR)
        q = float(np.interp(-l, -_PORTEES[_PORTEES.argmax():], _PLIS[_PORTEES.argmax():]))
        g, j, f = _derriere(q)
        # Le plan de la jambe : la ligne de la hanche au boulet, et l'avant.
        bas = d / l
        devant = unite(vers - bas * (vers @ bas))
        a = math.atan2(f[0], -f[1])
        c, s = math.cos(a), math.sin(a)
        ou = [h + devant * (c * m[0] + s * m[1]) + bas * (s * m[0] - c * m[1]) for m in (g, j)]
        self._dresser("Cuisse" + cote, h, ou[0], vers)
        self._dresser("Jambe" + cote, ou[0], ou[1], vers)
        self._dresser("CanonAr" + cote, ou[1], boulet, vers)

    def epaule_libre(self, cote, boulet):
        """L'angle que prend une épaule que rien ne force : elle suit le pied vers l'avant ou l'arrière, et monte quand la jambe se plie."""
        r = self.r["Dos"].T
        d = r @ (boulet - self.p["Dos"] - self.r["Dos"] @ (REPOS["Epaule" + cote] - REPOS["Dos"]))
        ligne = math.degrees(math.atan2(-d[1], -d[2]))
        return float(np.clip(0.55 * ligne + 38 * max(0.0, 1 - np.linalg.norm(d) / 1.13), -20, 32)), 0.0

    def _devant(self, cote, boulet, vers, porte, epaule):
        """L'épaule tourne et glisse le long des côtes. Sous un pied qui porte, le genou est droit : c'est elle qui cède. Rend ce qu'elle a
        fait : son angle vers l'avant, et ce qu'elle a glissé vers le haut."""
        l1, l2 = HAUT_DE_JAMBE
        r, os_ = self.r["Dos"], "Epaule" + cote
        ou = self.p["Dos"] + r @ (REPOS[os_] - REPOS["Dos"])
        au_coude = REPOS["AvantBras" + cote] - REPOS[os_]
        angle, glisse = self.epaule_libre(cote, boulet) if epaule is None else epaule
        if porte > 0:
            # Le coude est à une jambe droite du boulet : on glisse d'abord un peu, puis on tourne jusqu'à ce qu'il y soit.
            droit = (l1 + l2) * 0.9998

            def reste(a, g):
                return float(np.linalg.norm(ou + r @ (np.array([0, 0, g]) + rx(-a) @ au_coude) - boulet)) - droit
            libre, glisse = (angle, glisse), float(np.clip(-reste(angle, 0.0), -0.060, 0.045))
            k = angle
            for _ in range(12):
                e = reste(k, glisse)
                pente = (reste(k + 0.5, glisse) - e) / 0.5
                if abs(e) < 1e-6 or abs(pente) < 1e-7:
                    break
                k += float(np.clip(-e / pente, -6, 6))
            angle = float(np.clip(k, angle - 26, angle + 26))
            if porte >= 1:
                self.manque = max(self.manque, reste(angle, glisse))
            angle, glisse = libre[0] + (angle - libre[0]) * porte, libre[1] + (glisse - libre[1]) * porte
        epaule_, coude = ou + r @ np.array([0, 0, glisse]), ou + r @ (np.array([0, 0, glisse]) + rx(-angle) @ au_coude)
        w = boulet - coude
        m = float(np.linalg.norm(w))
        self.manque = max(self.manque, m - l1 - l2)
        axe = w / m
        m = min(max(m, 0.36), (l1 + l2) * 0.99999)
        face = unite(vers - axe * (vers @ axe))
        a = (l1 * l1 - l2 * l2 + m * m) / (2 * m)
        genou = coude + axe * a + face * math.sqrt(max(0.0, l1 * l1 - a * a))
        self.r[os_], self.p[os_] = r @ rx(-angle), epaule_
        self._dresser("AvantBras" + cote, coude, genou, vers)
        self._dresser("CanonAv" + cote, genou, boulet, vers)
        return angle, glisse

    # ---------- Un membre qu'aucun sol ne tient ----------

    def membre(self, cote, avant, haut=0.0, milieu=0.0, bas=0.0, boulet=0.0, sabot=0.0, ecarte=0.0):
        """Une jambe libre : chaque os tourne sur le précédent, en degrés, un angle positif menant son bout vers l'arrière ; `ecarte` : elle
        s'éloigne du corps."""
        s, t = 1 if cote == "G" else -1, "Av" if avant else "Ar"
        noms = ("Epaule", "AvantBras", "CanonAv", "PaturonAv", "SabotAv") if avant else ("Cuisse", "Jambe", "CanonAr", "PaturonAr", "SabotAr")
        for k, (nom, a) in enumerate(zip(noms, (haut, milieu, bas, boulet, sabot))):
            self.suivre(nom + cote, ry(-s * ecarte) @ rx(a) if k == 0 else rx(a))
        return self

    def meler(self, autre, part):
        """Ses jambes à la part `part` du chemin vers celles d'un autre, sur son propre tronc. `part` : un nombre, ou un par jambe."""
        for cote in "GD":
            for t, noms in (("A", ("Epaule", "AvantBras", "CanonAv", "PaturonAv", "SabotAv")), ("P", ("Cuisse", "Jambe", "CanonAr", "PaturonAr", "SabotAr"))):
                u = part[t + cote] if isinstance(part, dict) else part
                tours = [entre(self.r[PARENTS[n + cote]].T @ self.r[n + cote], autre.r[PARENTS[n + cote]].T @ autre.r[n + cote], u) for n in noms]
                pousse = (self.r["Dos" if t == "A" else "Croupe"].T @ (self.p[noms[0] + cote] - self.p["Dos" if t == "A" else "Croupe"]) - REPOS[noms[0] + cote] + REPOS["Dos" if t == "A" else "Croupe"]) * (1 - u)
                for k, (n, r) in enumerate(zip(noms, tours)):
                    self.suivre(n + cote, r, pousse if k == 0 else (0, 0, 0))
        return self

    def reposer(self):
        """Ce qui passerait sous terre s'y pose : d'os en os, une jambe, l'encolure ou la queue plie juste assez pour rester dessus."""
        for chaine in _CHAINES:
            for k, (os_, bouts) in enumerate(chaine):
                for bout, gros in bouts:
                    ou = self.sur_lui(*bout, os_=os_)
                    if ou[2] >= gros:
                        continue
                    d = ou - self.p[os_]
                    l = float(np.linalg.norm(d))
                    haut = float(np.clip((gros - self.p[os_][2]) / l, -0.98, 0.98))
                    plat = unite(d * V(1, 1, 0)) * math.sqrt(1 - haut * haut)
                    m = mener(d, V(plat[0], plat[1], haut))
                    for suivant, _ in chaine[k:]:
                        self.p[suivant] = self.p[os_] + m @ (self.p[suivant] - self.p[os_])
                        self.r[suivant] = m @ self.r[suivant]
        return self

    def sur_lui(self, x, y, z, os_="Dos"):
        """Un point donné comme si le cheval était au repos, emmené par un de ses os."""
        return self.p[os_] + self.r[os_] @ (V(x, y, z) - REPOS[os_])

    def matrices(self):
        """Pour chaque os : son tour (et ce que le souffle y gonfle) et sa tête, dans l'ordre de `OS_DU_CHEVAL`."""
        g = np.diag([1 + self.souffle, 1.0, 1 + 0.4 * self.souffle])
        return [self.r[o] @ g if o == "Dos" else self.r[o] for o in OS_DU_CHEVAL], [self.p[o] for o in OS_DU_CHEVAL]


def _chaines():
    """Ce qui peut toucher terre quand il tombe : pour chaque os, des points de lui au repos, et la distance du sol à laquelle ils s'arrêtent."""
    suites = []
    for cote, s in (("G", 1), ("D", -1)):
        for noms, gros in ((("Epaule", "AvantBras", "CanonAv", "PaturonAv", "SabotAv"), (0.085, 0.058, 0.044, 0.050)), (("Cuisse", "Jambe", "CanonAr", "PaturonAr", "SabotAr"), (0.090, 0.068, 0.046, 0.050))):
            suite_ = [(a + cote, [(REPOS[b + cote], g)]) for a, b, g in zip(noms, noms[1:], gros)]
            c = REPOS[noms[-1] + cote]
            y = PINCE[noms[-1] == "SabotAv"][1]
            suites.append(suite_ + [(noms[-1] + cote, [(V(c[0], y, 0.0), 0.0), (V(c[0] + 0.06, y + 0.055, 0.0), 0.0), (V(c[0] - 0.06, y + 0.055, 0.0), 0.0), (V(c[0], y + 0.125, 0.0), 0.0)])])
    suites.append([("Cou", [(REPOS["Cou1"], 0.150)]), ("Cou1", [(REPOS["Cou2"], 0.120)]), ("Cou2", [(REPOS["Tete"], 0.105)]), ("Tete", [(V(0.0, -1.42, 1.49), 0.062), (V(0.095, -1.10, 1.76), 0.012), (V(-0.095, -1.10, 1.76), 0.012), (V(0.0, -1.18, 1.52), 0.030)])])
    suites.append([("Queue", [(REPOS["Queue1"], 0.055)]), ("Queue1", [(REPOS["Queue2"], 0.050)]), ("Queue2", [(V(0.0, 0.830, 0.480), 0.030)])])
    return suites


# ---------- Un pied au long d'une foulée ----------

PINCE = {True: np.array([0.0, -0.590, 0.0]), False: np.array([0.0, 0.533, 0.0])}  # le bout du sabot, qui quitte le sol le dernier


_CHAINES = _chaines()


def rouler(avant, pince, pique):
    """Où est la couronne d'un sabot dont la pince touche le sol en `pince`, le talon levé de `pique` degrés."""
    c = REPOS["SabotAvG" if avant else "SabotArG"]
    d = c - PINCE[avant]
    return np.asarray(pince, float) + rx(pique) @ np.array([0.0, d[1], d[2]])


class Foulee:
    """Ce que fait un pied d'une allure. Posé sur la part `appui` du temps, il recule de `course` mètres, `devant` mètres en avant de son aplomb
    quand il touche ; le boulet descend de `cede` degrés sous le poids ; le talon quitte le sol à `leve` de l'appui, et `pousse` est son
    angle quand la pince part. En l'air, `vol` donne à chaque instant (0 à 1) où est la couronne depuis l'aplomb (en arrière, en haut), l'angle
    du sabot et celui du paturon."""

    def __init__(self, avant, appui, course, devant, cede, leve, pousse, vol, x=None):
        self.avant, self.appui, self.course, self.devant, self.cede, self.leve, self.pousse = avant, appui, course, devant, cede, leve, pousse
        c = REPOS["SabotAvG" if avant else "SabotArG"]
        self.x, self.aplomb = c[0] if x is None else x, c[1]
        e = 1e-4
        a, b = self._pose(1.0), self._pose(0.0)
        va, vb = (self._pose(1.0) - self._pose(1.0 - e)) / e, (self._pose(e) - self._pose(0.0)) / e
        k = (1 - appui) / appui  # du temps de l'appui à celui du vol
        self.vol, self.pentes = [(0.0, *a), *vol, (1.0, *b)], (va * k, vb * k)

    def _pose(self, s):
        """La couronne (en arrière, en haut), l'angle du sabot, celui du paturon, à l'instant `s` de l'appui."""
        roule = max(0.0, (s - self.leve) / (1 - self.leve))
        pique = self.pousse * roule ** 1.7
        pince = PINCE[self.avant][1] - self.devant + self.course * s
        c = rouler(self.avant, [0, pince, 0], pique)
        charge = math.sin(math.pi * min(1.0, s / 0.92)) ** 0.8 if s < 0.92 else 0.0
        return np.array([c[1] - self.aplomb, c[2], pique, -self.cede * charge + pique * (0.35 + 0.35 * roule)])

    def lire(self, t):
        """À l'instant t de la foulée, 0 quand il touche : la couronne et les deux angles ; s'il porte ; où il en est."""
        t %= 1.0
        if t < self.appui:
            return self._pose(t / self.appui), True, t / self.appui
        u = (t - self.appui) / (1 - self.appui)
        return trajet(u, self.vol, *self.pentes), False, u


class Allure:
    """Une allure : ce que fait le tronc (`corps`, une fonction qui rend un cheval à l'instant t), la foulée des pieds de devant et de
    derrière, et quand chacun touche."""

    def __init__(self, corps, devant, derriere, phases, vitesse, duree):
        self.corps, self.foulees, self.phases, self.vitesse, self.duree = corps, (devant, derriere), phases, vitesse, duree
        # Ce que fait chaque épaule quand son pied quitte le sol et quand il le touche : en l'air, elle va de l'un à l'autre.
        self.bouts = {}
        for nom, phase in phases.items():
            if nom[0] == "A":
                self.bouts[nom] = tuple(self._ecart(nom, phase + part * devant.appui) for part in (0.99999, 0.0))

    def _ecart(self, nom, t):
        c, f = self.corps(t % 1.0), self.foulees[0]
        (y, z, sabot, paturon), *_ = f.lire(t - self.phases[nom])
        a, g = c.pied(nom[1], True, [f.x if nom[1] == "G" else -f.x, f.aplomb + y, z], sabot, paturon)
        return a - c.epaule_libre(nom[1], c.p["PaturonAv" + nom[1]])[0], g

    def __call__(self, t):
        c = self.corps(t % 1.0)
        for nom, phase in self.phases.items():
            avant, cote = nom[0] == "A", nom[1]
            f = self.foulees[0 if avant else 1]
            (y, z, sabot, paturon), porte, u = f.lire(t - phase)
            ou, epaule = [f.x if cote == "G" else -f.x, f.aplomb + y, z], None
            if avant and not porte:
                boulet = np.asarray(ou) - rx(paturon) @ (REPOS["SabotAv" + cote] - REPOS["PaturonAv" + cote])
                (a0, g0), (a1, g1) = self.bouts[nom]
                depart, arrive = 1 - doux(u / 0.4), doux((u - 0.6) / 0.4)
                epaule = c.epaule_libre(cote, boulet)[0] + a0 * depart + a1 * arrive, g0 * depart + g1 * arrive
            c.pied(cote, avant, ou, sabot, paturon, porte, epaule)
        return c


# ---------- Les allures ----------

V_PAS, C_PAS = 1.60, 1.00
V_TROT, C_TROT = 2.80, 0.74
V_GALOP, C_GALOP = 7.40, 0.50
W = 2 * math.pi


def _corps_au_pas(t):
    """Le pas : le dos ondule, l'encolure va et vient deux fois par foulée, la queue se balance."""
    c = Cheval()
    c.tronc((0.014 * math.sin(W * (t - 0.05)), 0, -0.030 - 0.010 * math.cos(2 * W * (t - 0.17))), pique=0.6 + 1.0 * math.sin(2 * W * (t - 0.05)), roule=1.6 * math.sin(W * (t + 0.02)), cap=1.0 * math.cos(W * t),
            reins=1.4 * math.sin(2 * W * (t - 0.10)), cambre=-1.6 * math.cos(W * t))
    b = math.cos(2 * W * (t - 0.36))
    c.tete(9 + 3.2 * b, 6 + 2.0 * b, 2 + 0.6 * b, -8 - 3.4 * b, tour=2.0 * math.sin(W * (t - 0.2)))
    return c.queue((3 + 1.5 * math.sin(2 * W * t), 0, 0), (4 * math.sin(W * (t - 0.10)), 5 * math.sin(W * (t - 0.22)), 6 * math.sin(W * (t - 0.36))))


# Quatre temps : chaque postérieur, puis l'antérieur du même côté.
_COURSE = V_PAS * C_PAS * 0.61
PAS = Allure(_corps_au_pas,
             Foulee(True, 0.61, _COURSE, 0.470, 10, 0.62, 50, [(0.22, 0.375, 0.205, 78, 50), (0.46, 0.060, 0.255, 62, 40), (0.72, -0.330, 0.185, 16, 10), (0.91, -0.487, 0.106, -7, -4)]),
             Foulee(False, 0.61, _COURSE, 0.480, 9, 0.62, 48, [(0.22, 0.360, 0.180, 56, 34), (0.46, 0.040, 0.190, 34, 20), (0.72, -0.340, 0.150, 8, 5), (0.91, -0.500, 0.103, -7, -4)]),
             {"PG": 0.0, "AG": 0.25, "PD": 0.5, "AD": 0.75}, V_PAS, C_PAS)


def _corps_au_trot(t):
    """Le petit trot : le tronc rebondit deux fois par foulée, presque sans piquer ; l'encolure reste haute."""
    c = Cheval()
    c.tronc((0.006 * math.sin(W * t), 0, -0.040 - 0.026 * math.cos(2 * W * (t - 0.215))), pique=0.4 + 0.9 * math.cos(2 * W * (t - 0.10)), roule=1.3 * math.sin(W * (t - 0.02)), cap=0.8 * math.cos(W * (t - 0.05)),
            reins=1.2 * math.sin(2 * W * (t - 0.02)), cambre=-1.0 * math.cos(W * (t - 0.05)))
    b = math.cos(2 * W * (t - 0.24))
    c.tete(2 + 1.6 * b, 1 + 1.4 * b, 1, -3 - 2.6 * b, tour=0.8 * math.sin(W * t))
    return c.queue((14 + 4 * math.sin(2 * W * (t - 0.1)), 4 + 5 * math.sin(2 * W * (t - 0.22)), -4 + 7 * math.sin(2 * W * (t - 0.34))), (2 * math.sin(W * t), 3 * math.sin(W * (t - 0.1)), 4 * math.sin(W * (t - 0.2))))


# Deux temps : chaque antérieur avec le postérieur d'en face, et un court instant en l'air entre deux.
_COURSE = V_TROT * C_TROT * 0.44
TROT = Allure(_corps_au_trot,
              Foulee(True, 0.44, _COURSE, 0.455, 17, 0.58, 56, [(0.18, 0.470, 0.250, 104, 68), (0.42, 0.120, 0.350, 104, 72), (0.68, -0.330, 0.270, 30, 22), (0.90, -0.500, 0.118, -8, -4)]),
              Foulee(False, 0.44, _COURSE, 0.470, 15, 0.58, 56, [(0.18, 0.430, 0.235, 80, 50), (0.42, 0.110, 0.270, 58, 36), (0.68, -0.330, 0.190, 12, 8), (0.90, -0.500, 0.110, -8, -4)]),
              {"AG": 0.0, "PD": 0.01, "AD": 0.5, "PG": 0.51}, V_TROT, C_TROT)


def _corps_au_galop(t, allonge=0.0):
    """Le galop : le cheval bascule autour de sa selle, engage sa croupe sous lui, puis la détend. `allonge` : de 0 à 1, l'encolure qui se
    tend vers l'avant."""
    c = Cheval()
    c.tronc((0, 0.012 * math.sin(W * (t - 0.1)), -0.062 + 0.045 * math.cos(W * (t - 0.86))), pique=0.8 - 4.6 * math.cos(W * (t - 0.07)), roule=1.2 * math.sin(W * t), reins=-7.5 * math.cos(W * (t + 0.02)))
    b = math.cos(W * (t - 0.60))  # 1 : l'avant-main est au plus bas
    c.tete(6 + 5.5 * b + 14 * allonge, 5 + 3.5 * b + 8 * allonge, 2 + 1.0 * b + 2 * allonge, -6 - 7.0 * b - 16 * allonge)
    return c.queue((38 + 8 * math.sin(W * (t - 0.1)), 14 + 12 * math.sin(W * (t - 0.28)), -14 + 16 * math.sin(W * (t - 0.45))), (0, 3 * math.sin(W * t), 5 * math.sin(W * (t - 0.2))))


# Trois temps, à droite : le postérieur gauche, puis la diagonale, puis l'antérieur droit ; ensuite tout le cheval est en l'air.
_COURSE = V_GALOP * C_GALOP * 0.285
_GALOP = (Foulee(True, 0.285, _COURSE, 0.525, 26, 0.55, 62, [(0.16, 0.655, 0.270, 118, 78), (0.36, 0.330, 0.360, 128, 92), (0.58, -0.130, 0.360, 88, 66), (0.78, -0.500, 0.265, 26, 22), (0.92, -0.605, 0.130, -8, -4)]),
          Foulee(False, 0.285, _COURSE, 0.600, 24, 0.55, 66, [(0.16, 0.560, 0.265, 98, 62), (0.36, 0.300, 0.325, 92, 56), (0.60, -0.180, 0.270, 44, 27), (0.80, -0.560, 0.180, 6, 4), (0.93, -0.680, 0.114, -8, -4)]),
          {"PG": 0.0, "PD": 0.175, "AG": 0.205, "AD": 0.430}, V_GALOP, C_GALOP)
GALOP = Allure(_corps_au_galop, *_GALOP)
CHARGE = Allure(lambda t: _corps_au_galop(t, 0.35), *_GALOP)
FUITE = Allure(lambda t: _corps_au_galop(t, 0.6), *_GALOP)


# ---------- Sur place ----------

def plateau(t, a, b, c, d):
    """De 0 à 1 entre `a` et `b`, de retour à 0 entre `c` et `d`."""
    return doux((t - a) / (b - a)) * (1 - doux((t - c) / (d - c)))


def sabot(c: Cheval, nom, dx=0.0, dy=0.0, leve=0.0, pique=0.0, paturon=None, porte=None, cap=0.0):
    """Pose un sabot près de son aplomb : `dx` vers l'extérieur, `dy` vers l'arrière, `leve` au-dessus du sol ; `pique` : le talon se lève et la
    pince reste. `porte` : de 0 à 1 ; sans lui, un sabot levé ne porte plus."""
    avant, cote = nom[0] == "A", nom[1]
    s = 1 if cote == "G" else -1
    ou = rouler(avant, PINCE[avant] + V(0, dy, leve), pique)
    ou[0] = REPOS[("SabotAv" if avant else "SabotAr") + cote][0] + s * dx
    c.pied(cote, avant, ou, pique, pique * 0.45 if paturon is None else paturon, max(0.0, 1 - leve / 0.05) if porte is None else porte, sens=rz(cap) if cap else None)
    return c


def a_l_arret(t):
    """Il attend : il souffle, repose un postérieur puis l'autre sur la pince, encense une fois, tourne la tête, bat de la queue."""
    c = Cheval()
    g, d = plateau(t, 0.04, 0.14, 0.42, 0.52), plateau(t, 0.54, 0.64, 0.90, 0.99)
    c.souffle = 0.012 * onde(t, 0, 3)
    c.tronc((-0.020 * g + 0.020 * d, 0.004 * onde(t), -0.012 + 0.003 * onde(t, 0.1, 3)), 0.4, 0.8 * (g - d), 0.6 * onde(t), 0.7 * onde(t, 0, 3), 1.2 * (g - d), 2.6 * (g - d))
    encense = plateau(t, 0.22, 0.27, 0.27, 0.33) + 0.7 * plateau(t, 0.33, 0.38, 0.38, 0.45)
    regarde = plateau(t, 0.56, 0.66, 0.76, 0.88) - 0.5 * plateau(t, 0.02, 0.10, 0.12, 0.20)
    c.tete(5 + 9 * encense, 3 + 7 * encense, 1 + 3 * encense, -4 - 9 * encense + 2 * onde(t, 0.2), 26 * regarde, 4 * regarde)
    fouette = plateau(t, 0.10, 0.17, 0.17, 0.24) - plateau(t, 0.17, 0.25, 0.25, 0.36) + 0.8 * plateau(t, 0.68, 0.74, 0.74, 0.82) - 0.7 * plateau(t, 0.74, 0.82, 0.82, 0.93)
    apres = plateau(t, 0.13, 0.20, 0.20, 0.28) - plateau(t, 0.21, 0.29, 0.29, 0.40) + 0.8 * plateau(t, 0.71, 0.77, 0.77, 0.86) - 0.7 * plateau(t, 0.78, 0.86, 0.86, 0.97)
    c.queue((2 + 5 * abs(fouette), 6 * abs(apres), 0), (16 * fouette, 26 * apres, 22 * apres))
    tape = plateau(t, 0.78, 0.83, 0.84, 0.87)
    for nom, part, saut in (("PG", g, plateau(t, 0.03, 0.09, 0.09, 0.15) + plateau(t, 0.41, 0.47, 0.47, 0.53)), ("PD", d, plateau(t, 0.53, 0.59, 0.59, 0.65) + plateau(t, 0.89, 0.94, 0.94, 0.995))):
        sabot(c, nom, 0.0, -0.075 * part, 0.045 * saut, 34 * part, 24 * part)
    sabot(c, "AG", 0.0, -0.02 * tape, 0.13 * tape, 46 * tape, 34 * tape)
    return sabot(c, "AD")


def _trepigner(c, t, haut=0.17, arriere=0.095, avance=0.0, appui=0.60):
    """Les pieds d'un cheval qui piaffe : une diagonale, puis l'autre, sans avancer."""
    for nom, phase in (("AG", 0.0), ("PD", 0.02), ("AD", 0.5), ("PG", 0.52)):
        u = (t + phase) % 1.0
        leve = math.sin(math.pi * u / (1 - appui)) ** 2 if u < 1 - appui else 0.0
        if nom[0] == "A":
            sabot(c, nom, 0.0, avance - 0.05 * leve, haut * leve, 58 * leve, 44 * leve, 1 - min(1.0, 2.2 * leve))
        else:
            sabot(c, nom, 0.0, avance - 0.12, arriere * leve, 30 * leve, 20 * leve)
    return c


def au_piaffer(t, fougue=1.0):
    """Il ne tient plus en place : il piaffe deux fois, ramassé, l'encolure rouée, et secoue la tête."""
    c, u = Cheval(), 2 * t
    c.souffle = 0.014 * onde(t, 0, 3)
    c.tronc((0.012 * onde(u), -0.030, -0.052 + 0.016 * fougue * onde(u, 0.05, 2)), -1.5 + 0.8 * onde(u, 0.2, 2), 1.4 * onde(u), 1.6 * onde(t), -5 + 1.0 * onde(u, 0.1, 2), 1.5 * onde(u, 0.2), 1.6 * onde(u, 0.1))
    secoue = plateau(t, 0.52, 0.60, 0.60, 0.68) - 0.8 * plateau(t, 0.61, 0.70, 0.70, 0.80)
    c.tete(-7 + 2.0 * onde(u, 0.3, 2) - 9 * secoue, 5 + 1.5 * onde(u, 0.3, 2) - 5 * secoue, 8 - 2 * secoue, 8 + 2.5 * onde(u, 0.55, 2) + 8 * secoue, 7 * onde(t, 0.1) + 9 * secoue, 10 * secoue)
    c.queue((16 + 5 * onde(u, 0, 2), 4 + 6 * onde(u, 0.2, 2), -6 + 6 * onde(u, 0.35, 2)), (11 * onde(t, 0.1), 15 * onde(t, -0.02), 16 * onde(t, -0.12)))
    return _trepigner(c, u, 0.17 * fougue, 0.095 * fougue)


def sous_le_coup(t, cote):
    """Le cheval sous un homme qui frappe : il se ramasse, pivote d'un pas de côté pour l'aider, revient. `cote` : 1, le coup part à
    droite ; -1, à gauche."""
    c = Cheval()
    pas_, frappe = suite(t, (0, 0.0), (0.12, 0.0), (0.40, 1.0), (0.60, 1.0), (0.92, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.26, -0.6), (0.45, 1.0), (0.62, 0.6), (1.0, 0.0))
    leve = plateau(t, 0.10, 0.24, 0.24, 0.40) + 0.8 * plateau(t, 0.60, 0.74, 0.74, 0.92)
    c.souffle = 0.012 * onde(t, 0, 2)
    c.tronc((-cote * 0.080 * pas_, -0.030 - 0.03 * frappe, -0.052 - 0.030 * max(0, frappe) + 0.030 * leve), -1.5 - 4.5 * leve + 2.0 * max(0, frappe), cote * -2.2 * frappe, -cote * 8 * pas_, -5 - 2.5 * leve, cote * 4 * pas_)
    c.tete(-7 - 8 * leve + 5 * max(0, frappe), 5 - 3 * leve, 8, 8 + 8 * leve - 4 * max(0, frappe), cote * 15 * pas_ + 5 * onde(t), cote * 5 * leve)
    c.queue((18 + 14 * leve, 6 + 12 * max(0, frappe), -8 + 10 * leve), (cote * 14 * frappe, cote * 18 * pas_, cote * 14 * pas_))
    for nom, retard in (("AG", 0.0 if cote > 0 else 0.05), ("AD", 0.05 if cote > 0 else 0.0)):
        s = 1 if nom[1] == "G" else -1
        va = suite(t, (0.12 + retard, 0.0), (0.36 + retard, 1.0), (0.60 + retard, 1.0), (0.86 + retard, 0.0))
        l = plateau(t, 0.10 + retard, 0.23 + retard, 0.23 + retard, 0.37 + retard) + 0.8 * plateau(t, 0.59 + retard, 0.73 + retard, 0.73 + retard, 0.87 + retard)
        sabot(c, nom, -cote * s * 0.165 * va, -0.03 * va, 0.20 * l, 62 * l, 46 * l, 1 - min(1.0, 2.2 * l), -cote * 6 * va)
    for nom, a in (("PG", 0.0), ("PD", 0.08)):
        l = 0.6 * plateau(t, 0.30 + a, 0.38 + a, 0.38 + a, 0.46 + a) + 0.6 * plateau(t, 0.76 + a, 0.83 + a, 0.83 + a, 0.90 + a)
        s, va = 1 if nom[1] == "G" else -1, suite(t, (0.30 + a, 0.0), (0.46 + a, 1.0), (0.76 + a, 1.0), (0.90 + a, 0.0))
        sabot(c, nom, -cote * s * 0.040 * va, -0.12, 0.09 * l, 26 * l, 18 * l)
    return c


def au_cabrer(t):
    """Il se dérobe : l'avant-main se lève, les genoux pliés, les postérieurs sous lui, puis il retombe d'aplomb."""
    c = Cheval()
    k = suite(t, (0, 0.0), (0.10, -0.12), (0.40, 1.0), (0.52, 0.96), (0.80, 0.0), (0.88, -0.08), (1.0, 0.0))
    haut = max(0.0, k)
    c.tronc((0.030 * haut, -0.030 + 0.060 * haut, -0.052 + 0.215 * haut + 0.10 * min(0.0, k)), -1.5 - 24.5 * k, 2.5 * haut, 7 * haut, -5 - 5 * haut)
    c.tete(-7 + 13 * haut + 20 * min(0.0, k), 5 + 6 * haut, 8 + 2 * haut, 8 - 8 * haut, 14 * haut, 6 * haut)
    c.queue((16 + 26 * haut, 4 + 14 * haut, -6 + 8 * haut), (6 * onde(t), 8 * onde(t, -0.1), 8 * onde(t, -0.2)))
    for nom, part, pli in (("AG", haut, 1.0), ("AD", max(0.0, suite(t, (0, 0.0), (0.06, 0.0), (0.38, 1.0), (0.50, 0.96), (0.84, 0.0), (1.0, 0.0))), 0.82)):
        s = 1 if nom[1] == "G" else -1
        au_sol = Cheval()
        au_sol.r, au_sol.p = dict(c.r), dict(c.p)
        quitte = doux(min(1.0, part / 0.40))  # le pied se lève d'abord, puis la jambe se plie
        sabot(au_sol, nom, 0.0, 0.03 * quitte, 0.26 * quitte, 60 * quitte, 46 * quitte)
        en_l_air = Cheval()
        en_l_air.r, en_l_air.p = dict(c.r), dict(c.p)
        en_l_air.membre(nom[1], True, -20 - 10 * pli, -10 * pli, 98 * pli, 44, 26, 3)
        u = doux((part - 0.10) / 0.70)
        for n in ("Epaule", "AvantBras", "CanonAv", "PaturonAv", "SabotAv"):
            c.r[n + nom[1]], c.p[n + nom[1]] = au_sol.r[n + nom[1]], au_sol.p[n + nom[1]]
        c.meler(en_l_air, {"AG": u if nom == "AG" else 0, "AD": u if nom == "AD" else 0, "PG": 0, "PD": 0})
    sabot(c, "PG", 0.02, -0.12)
    return sabot(c, "PD", 0.03, -0.12)


# ---------- Tomber ----------

def s_abattre(t):
    """Il s'abat sur l'avant : ses genoux lâchent, le poitrail laboure la terre, la croupe suit, et il verse sur le flanc droit."""
    c, debout = Cheval(), au_piaffer(0.0)
    ou = suite(t, (0, (0.0, -0.030, -0.052)), (0.06, (0.0, 0.03, -0.045)), (0.17, (0.0, -0.08, -0.230)), (0.29, (0.0, -0.28, -0.530)), (0.37, (0.0, -0.42, -0.610)), (0.47, (-0.03, -0.53, -0.660)), (0.58, (-0.12, -0.60, -0.740)), (0.67, (-0.24, -0.63, -0.815)), (0.75, (-0.26, -0.635, -0.785)), (0.83, (-0.27, -0.64, -0.812)), (1.0, (-0.27, -0.64, -0.812)))
    c.tronc(ou, suite(t, (0, -1.5), (0.06, -7.0), (0.17, 11.0), (0.29, 25.0), (0.38, 23.0), (0.50, 13.0), (0.62, 4.0), (0.72, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.28, 2.0), (0.40, -9.0), (0.50, -30.0), (0.60, -68.0), (0.67, -92.0), (0.75, -83.0), (0.84, -89.0), (1.0, -88.0)), suite(t, (0, 0.0), (0.4, 4.0), (0.8, 10.0), (1.0, 10.0)),
            suite(t, (0, -5.0), (0.2, 3.0), (0.42, 9.0), (0.68, -1.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.5, 5.0), (0.8, 3.0), (1.0, 3.0)), suite(t, (0, 0.0), (0.42, -6.0), (0.66, 0.0), (1.0, 0.0)))
    # L'encolure s'allonge, le nez touche avant l'épaule ; puis elle verse en retard sur le corps.
    c.tete(suite(t, (0, -7.0), (0.06, -20.0), (0.20, 4.0), (0.32, 12.0), (0.46, 8.0), (0.66, 10.0), (1.0, 12.0)), suite(t, (0, 5.0), (0.06, -4.0), (0.32, 10.0), (0.50, 6.0), (1.0, 6.0)), suite(t, (0, 8.0), (0.32, 0.0), (0.66, 6.0), (1.0, 6.0)), suite(t, (0, 8.0), (0.08, -4.0), (0.32, -34.0), (0.46, -30.0), (0.70, -20.0), (1.0, -18.0)),
           suite(t, (0, 0.0), (0.35, 6.0), (0.56, 34.0), (0.68, 30.0), (0.77, -14.0), (0.85, -6.0), (0.92, -13.0), (1.0, -12.0)), suite(t, (0, 0.0), (0.40, 0.0), (0.60, 12.0), (0.78, -6.0), (1.0, -5.0)))
    c.queue((suite(t, (0, 16.0), (0.3, 54.0), (0.6, 36.0), (0.85, 12.0), (1.0, 12.0)), suite(t, (0, 4.0), (0.35, 34.0), (0.7, 20.0), (1.0, 8.0)), suite(t, (0, -6.0), (0.4, 22.0), (0.8, 10.0), (1.0, 6.0))), (suite(t, (0, 0.0), (0.58, 20.0), (0.78, -10.0), (1.0, -9.0)), suite(t, (0, 0.0), (0.62, 20.0), (0.84, -9.0), (1.0, -8.0)), suite(t, (0, 0.0), (0.66, 12.0), (0.88, -6.0), (1.0, -5.0))))
    couche_ = Cheval()
    couche_.r, couche_.p = {o: r.copy() for o, r in c.r.items()}, {o: p.copy() for o, p in c.p.items()}
    genoux = Cheval()
    genoux.r, genoux.p = {o: r.copy() for o, r in c.r.items()}, {o: p.copy() for o, p in c.p.items()}
    for nom in ("AG", "AD", "PG", "PD"):
        p = debout.p[("SabotAv" if nom[0] == "A" else "SabotAr") + nom[1]]
        recule, l = (suite(t, (0, 0.0), (0.08, 0.0), (0.24, 0.10), (1.0, 0.10)), suite(t, (0, 0.0), (0.08, 0.0), (0.24, 0.05), (1.0, 0.05))) if nom[0] == "A" else (suite(t, (0, 0.0), (0.28, 0.0), (0.42, -0.10), (1.0, -0.10)), suite(t, (0, 0.0), (0.42, 0.0), (0.56, 0.05), (1.0, 0.05)))
        c.pied(nom[1], nom[0] == "A", p + V(0, recule, l), 60 * l / 0.05 if nom[0] == "A" else 24 * l / 0.05, 44 * l / 0.05 if nom[0] == "A" else 16 * l / 0.05, max(0.0, 1 - 18 * l) if nom[0] == "A" else 1.0)
    # À genoux, l'avant-bras va devant lui et le canon se replie dessous ; couché, les jambes du dessous restent pliées, celles du dessus tombent.
    genoux.membre("G", True, -30, -62, 142, 24, 14, 3).membre("D", True, -36, -66, 146, 22, 12, 3)
    genoux.membre("G", False, -30, 34, -34, 18, 10, 4).membre("D", False, -34, 38, -38, 18, 10, 4)
    bat = suite(t, (0, 0.0), (0.60, 0.0), (0.72, 1.0), (0.84, 0.0), (0.91, 0.3), (1.0, 0.0))
    couche_.membre("D", True, -18, -34, 74, 26, 14, 4).membre("G", True, -8 - 6 * bat, -20 - 18 * bat, 40 + 20 * bat, 20, 10, -16 + 14 * bat)
    couche_.membre("D", False, -12, 24, -24, 20, 12, 5).membre("G", False, 6 + 8 * bat, 8 - 12 * bat, -10, 14, 8, -14 + 12 * bat)
    c.meler(genoux, {"AG": doux((t - 0.11) / 0.17), "AD": doux((t - 0.13) / 0.18), "PG": doux((t - 0.34) / 0.18), "PD": doux((t - 0.38) / 0.18)})
    return c.meler(couche_, {"AG": doux((t - 0.42) / 0.26), "AD": doux((t - 0.44) / 0.24), "PG": doux((t - 0.46) / 0.24), "PD": doux((t - 0.48) / 0.22)}).reposer()


def se_coucher(t):
    """Il roule : frappé, il se dresse à demi, ses jambes se dérobent, et il tombe de tout son long sur le flanc gauche."""
    c, debout = Cheval(), au_piaffer(0.0)
    ou = suite(t, (0, (0.0, -0.030, -0.052)), (0.12, (-0.02, 0.06, 0.02)), (0.24, (0.03, 0.10, -0.03)), (0.38, (0.17, 0.10, -0.22)), (0.52, (0.40, 0.08, -0.56)), (0.62, (0.52, 0.06, -0.805)), (0.70, (0.54, 0.06, -0.775)), (0.78, (0.55, 0.06, -0.805)), (1.0, (0.55, 0.06, -0.805)))
    c.tronc(ou, suite(t, (0, -1.5), (0.13, -13.0), (0.26, -8.0), (0.40, 2.0), (0.62, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.12, -4.0), (0.24, 6.0), (0.38, 27.0), (0.52, 62.0), (0.62, 91.0), (0.70, 84.0), (0.79, 90.0), (1.0, 89.0)), suite(t, (0, 0.0), (0.4, -4.0), (0.7, -8.0), (1.0, -8.0)),
            suite(t, (0, -5.0), (0.13, -10.0), (0.4, 2.0), (1.0, 3.0)), 0.0, suite(t, (0, 0.0), (0.24, 4.0), (0.5, 6.0), (0.7, 0.0), (1.0, 0.0)))
    # L'encolure retarde sur le corps, puis s'abat à son tour et rebondit.
    c.tete(suite(t, (0, -7.0), (0.12, -14.0), (0.35, 0.0), (0.6, 10.0), (1.0, 14.0)), suite(t, (0, 5.0), (0.35, 4.0), (0.7, 6.0), (1.0, 8.0)), suite(t, (0, 8.0), (0.4, 2.0), (1.0, 4.0)), suite(t, (0, 8.0), (0.15, -10.0), (0.5, -6.0), (1.0, -14.0)),
           suite(t, (0, 0.0), (0.15, -12.0), (0.40, -26.0), (0.58, -34.0), (0.70, 16.0), (0.78, 4.0), (0.86, 16.0), (1.0, 15.0)), suite(t, (0, 0.0), (0.5, -10.0), (0.75, 4.0), (1.0, 4.0)))
    c.queue((suite(t, (0, 16.0), (0.3, 40.0), (0.7, 30.0), (1.0, 12.0)), suite(t, (0, 4.0), (0.4, 26.0), (1.0, 8.0)), suite(t, (0, -6.0), (0.5, 20.0), (1.0, 6.0))), (suite(t, (0, 0.0), (0.4, -26.0), (0.66, -20.0), (0.8, 10.0), (1.0, 9.0)), suite(t, (0, 0.0), (0.45, -24.0), (0.70, -10.0), (0.82, 10.0), (1.0, 8.0)), suite(t, (0, 0.0), (0.5, -16.0), (0.85, 6.0), (1.0, 5.0))))
    au_sol = Cheval()
    au_sol.r, au_sol.p = {o: r.copy() for o, r in c.r.items()}, {o: p.copy() for o, p in c.p.items()}
    for nom in ("AG", "AD", "PG", "PD"):
        p = debout.p[("SabotAv" if nom[0] == "A" else "SabotAr") + nom[1]]
        l = suite(t, (0, 0.0), (0.03, 0.0), (0.14, 0.16), (0.27, 0.05), (1.0, 0.05)) if nom[0] == "A" else 0.0
        c.pied(nom[1], nom[0] == "A", p + V(suite(t, (0, 0.0), (0.24, 0.0), (0.6, -0.35), (1.0, -0.35)), 0, l), 60 * l / 0.16, 44 * l / 0.16, max(0.0, 1 - 9 * l) if nom[0] == "A" else 1.0)
    bat = suite(t, (0, 0.0), (0.55, 0.0), (0.68, 1.0), (0.80, 0.0), (0.88, 0.35), (1.0, 0.0))  # les jambes battent une dernière fois
    au_sol.membre("G", True, -4, -14 - 16 * bat, 34 + 22 * bat, 14, 8, 5).membre("D", True, -14, -30 - 20 * bat, 58 + 24 * bat, 22, 12, -15 + 12 * bat)
    au_sol.membre("G", False, 8 + 8 * bat, 6 - 14 * bat, -12, 12, 6, 6).membre("D", False, -10 + 12 * bat, 18, -16 - 10 * bat, 18, 8, -13 + 12 * bat)
    u = {"AG": doux((t - 0.10) / 0.36), "AD": doux((t - 0.08) / 0.34), "PG": doux((t - 0.24) / 0.30), "PD": doux((t - 0.20) / 0.30)}
    return c.meler(au_sol, u).reposer()


# ---------- Le cavalier ----------

ASSIETTE = V(0.0, 0.040, 1.700)         # où sont ses hanches, sur un cheval au repos
ETRIER = V(0.385, -0.255, 0.965)        # où est sa cheville gauche, dans l'étrier
RENES = V(0.045, -0.345, 1.855)         # où sa main gauche tient les rênes
TOUCHE = V(0.0, -0.640, 1.640)          # où elles quittent l'encolure pour monter à la main
LONGE = V(0.190, -0.560, 1.420)         # où retombent des rênes lâchées : à plat sur l'encolure, du côté qui regarde le ciel
FAUCRE = 0.92                           # où sa main droite tient la lance, depuis son talon
PRETE = V(0.16, -0.62, 0.78)            # où pointe l'épée d'un homme prêt à frapper
HAUT_DE_L_ECU = 0.005                   # à combien l'avant-bras passe au-dessus du milieu de l'écu : un cavalier le porte haut, au-dessus de l'arçon
PEND = unite(V(0.40, 0.62, -0.67))      # de l'entrée du fourreau à sa pointe, l'homme debout
CEINT = V(0.238, -0.012, 0.945)         # où la ceinture tient cette entrée, l'homme debout, ses pieds à zéro
OBJETS = ("Renes", "EtrierG", "EtrierD", "Fourreau")
OBJETS_AU_REPOS = {"Renes": RENES, "EtrierG": ETRIER, "EtrierD": ETRIER * V(-1, 1, 1)}


class EnSelle(Guerrier):
    """Un homme sur son cheval. Son bassin suit la selle, son dos amortit, ses pieds restent aux étriers ; ce qu'il tient se place comme pour
    un homme à pied, dans le monde."""

    def __init__(self, cheval: Cheval):
        super().__init__()
        self.cheval, self.autres = cheval, {}
        self.fourreau = None  # son tour dans le monde ; sans rien, il fait corps avec la hanche

    def asseoir(self, leve=0.0, avance=0.0, penche=4.0, cote=0.0, tour=0.0, renverse=-12.0, suit=0.75, dehors=0.0):
        """Le bassin sur la selle, le buste où l'on veut : `penche` vers l'avant, `cote` vers sa gauche, `tour` vers sa gauche, en degrés dans le
        monde. `renverse` : le bassin bascule en arrière quand on s'assied ; `suit` : ce qu'il prend des balancements du dos."""
        c = self.cheval
        ou = c.sur_lui(ASSIETTE[0] + dehors, ASSIETTE[1] - avance, ASSIETTE[2] + leve)
        self.bassin = ou - gestes.REPOS["Hips"]
        base = tourner_de(tour_de(c.r["Dos"]) * suit)
        self.tours[0] = base @ rz(tour * 0.25) @ ry(cote * 0.2) @ rx(renverse)
        d = tour_de(self.tours[0].T @ (rz(tour) @ ry(cote) @ rx(penche)))
        for o, part in (("Spine", 0.36), ("Spine1", 0.34), ("Spine2", 0.30)):
            self.tours[RANG[o]] = tourner_de(d * part)
        return self

    def chausser(self, cote, ou=ETRIER, recule=0.0, monte=0.0, ecarte=0.0, talon=9.0, ouvre=12.0, genou=(0.95, -0.62, 0.10)):
        """Un pied dans l'étrier : `recule`, `monte`, `ecarte` depuis sa place ; `talon` : de combien il descend sous la pointe."""
        s, c = 1 if cote == "Left" else -1, self.cheval
        cible = c.sur_lui(s * (ou[0] + ecarte), ou[1] + recule, ou[2] + monte)
        base = tourner_de(tour_de(c.r["Dos"]) * 0.6)
        pied = base @ rz(s * ouvre) @ rx(-talon)
        self.poser_un_pied(cote, cible, pied, base @ V(s * genou[0], genou[1], genou[2]))
        self._tordre_la_jambe(cote, base, 40.0, 26.0)
        r, q = self.monde()
        k = RANG[cote + "Foot"]
        self.autres["EtrierG" if cote == "Left" else "EtrierD"] = r[k], q[k]
        return self

    def _tordre_la_jambe(self, cote, base, cuisse, jambe):
        """La cuisse et la jambe tournent sur elles-mêmes, du genou ouvert au pied qui regarde devant : `cuisse`, `jambe`, de combien leur devant
        s'ouvre vers l'extérieur, en degrés. Aucune jointure ne bouge."""
        s = 1 if cote == "Left" else -1
        for nom, apres, angle in (("UpLeg", "Leg", cuisse), ("Leg", "Foot", jambe)):
            r, q = self.monde()
            k, suivant = RANG[cote + nom], RANG[cote + apres]
            axe, au_repos = unite(q[suivant] - q[k]), unite(self.tetes[suivant] - self.tetes[k])
            devant = V(0, -1, 0) - au_repos * (V(0, -1, 0) @ au_repos)
            a, b = r[k] @ unite(devant), base @ rz(s * angle) @ V(0, -1, 0)
            b = unite(b - axe * (b @ axe))
            tour = tourner_de(axe * math.atan2(float(np.cross(a, b) @ axe), float(a @ b)))
            fini = tour @ r[k]
            self.tours[k] = r[gestes.PARENT[k]].T @ fini
            self.tours[suivant] = fini.T @ r[suivant]
        return self

    def pendre_l_etrier(self, cote, balance=0.0):
        """Un étrier vide : il pend au bout de son cuir, à plat contre le quartier. Son arche est à neuf centimètres devant la cheville qu'il portait."""
        s, c = 1 if cote == "Left" else -1, self.cheval
        self.autres["EtrierG" if cote == "Left" else "EtrierD"] = c.r["Dos"] @ rx(balance) @ rz(s * 84), c.sur_lui(s * 0.238, -0.085, 0.985)
        return self

    def balancer_le_fourreau(self, leve=0.0, recule=0.0):
        """Le fourreau quitte le flanc du cheval, où il pend : `leve`, sa pointe vers le dehors ; `recule`, vers l'arrière ; en degrés."""
        self.fourreau = self.monde()[0][0] @ ry(-leve) @ rx(recule)
        return self

    def coucher_le_fourreau(self, part):
        """L'homme à terre, il se couche le long de sa jambe : `part`, de 0 à 1, où il en est de sa chute."""
        r, q = self.monde()
        h, axe = r[0], r[0] @ PEND
        haut = (q[0] + h @ (CEINT - gestes.REPOS["Hips"]))[2]
        z = float(np.clip((0.035 - haut) / 0.80, -0.6, 0.0))
        pieds, dehors = -h[:, 2] * V(1, 1, 0), h[:, 0] * V(1, 1, 0)
        a_plat = unite(unite(pieds) + unite(dehors) * 0.12) * math.sqrt(1 - z * z) + V(0, 0, z)
        self.fourreau = entre(h, mener(axe, a_plat) @ h, part)
        return self

    def en_main(self, x=RENES[0], y=RENES[1], z=RENES[2], rend=0.0):
        """Où est la main gauche, qui tient les rênes au-dessus du garrot ; `rend` : de combien elle suit l'encolure vers l'avant."""
        return self.cheval.sur_lui(x, y - rend, z)

    def tenir_les_renes(self):
        """Les rênes partent du poing et vont droit à l'encolure, comme que la main soit tournée."""
        r, q = self.monde()
        main, c = gestes.paume(r, q, "Left", 1.0), self.cheval
        dos = c.r["Dos"]
        self.autres["Renes"] = mener(dos @ (TOUCHE - RENES), c.sur_lui(*TOUCHE, os_="Cou1") - main) @ dos, main
        return self

    def lacher_les_renes(self, part=1.0, depuis=None, cote=1):
        """Les rênes sur l'encolure, à sa gauche (1) ou à sa droite (-1) ; `part` : le chemin fait depuis la main qui les a lâchées."""
        c = self.cheval
        r1, p1 = c.r["Cou"], c.sur_lui(cote * LONGE[0], *LONGE[1:], os_="Cou")
        if depuis is not None and part < 1:
            r0, p0 = depuis
            r1, p1 = entre(r0, r1, part), p0 + (p1 - p0) * part
        self.autres["Renes"] = r1, p1
        return self

    def ecu_au_bras(self, ou=None, face=(0.80, -0.60, 0.04), coude=(1.0, 0.55, -0.25), pouce=(-0.30, -0.25, 1.0)):
        """L'écu au bras gauche, dont la main tient les rênes en `ou`. `face` : où il regarde ; l'avant-bras y passe en biais."""
        self.empoigner("Left", self.en_main() if ou is None else ou, pouce, coude)
        r, q = self.monde()
        poignet, au_coude = q[RANG["LeftHand"]], q[RANG["LeftForeArm"]]
        axe, face = unite(au_coude - poignet), np.asarray(face, float)
        tour = repere(axe, face - axe * (face @ axe)) @ repere(BIAIS, (0, -1, 0)).T
        self.objets["Ecu"] = tour, poignet + (au_coude - poignet) * (1 - MILIEU) - tour @ V(0, RECUL, HAUT_DE_L_ECU)
        return self.tenir_les_renes()

    def lance(self, main, axe, coude=(0.75, 0.55, -0.45), prise=FAUCRE):
        """La lance dans la main droite."""
        axe = unite(axe)
        self.tenir("Arme", np.asarray(main, float) - axe * prise, axe, (0, 0, -1))
        return self.empoigner("Right", main, axe, coude)

    def epee(self, main, vers, ouvre=80.0, coude=(0.8, 0.45, -0.35), prise=0.085):
        """L'épée dans la main droite. La lame fait un angle `ouvre` avec l'avant-bras, du côté de `vers` : 90, elle est d'équerre ; 40, elle
        le prolonge presque. Son fil suit les jointures du poing."""
        main, vers = np.asarray(main, float), np.asarray(vers, float)
        axe, a, combien = unite(vers), math.radians(ouvre), len(self.ecarts)
        for _ in range(5):
            del self.ecarts[combien:]
            self.empoigner("Right", main, axe, coude)
            r, q = self.monde()
            bras = unite(q[RANG["RightHand"]] - q[RANG["RightForeArm"]])
            cote = unite(vers - bras * (vers @ bras))
            axe = bras * math.cos(a) + cote * math.sin(a)
        self.empoigner("Right", main, axe, coude)
        del self.ecarts[combien:-1]
        return self.tenir("Arme2", main - axe * prise, axe, bras)


def _en_route(c, t, leve=0.0, avance=0.0, penche=3.0, fois=1, bat=0.012, retard=0.0, face=(0.80, -0.60, 0.04), rend=0.0, jambes=0.0, fourreau=1.5, **buste):
    """L'homme d'un cheval qui avance : ses pieds et sa main gauche, l'écu au bras. `fourreau` : de combien de degrés le sien se balance."""
    p = EnSelle(c).asseoir(leve, avance, penche, **buste)
    for cote, s in (("Left", 1), ("Right", -1)):
        p.chausser(cote, recule=jambes + bat * onde(t, retard + 0.05 * s, fois), monte=bat * 0.5 * onde(t, retard + 0.25, fois))
    p.fixer(V(0, -1, -0.05)).balancer_le_fourreau(fourreau * (0.6 + 0.6 * onde(t, retard + 0.30, fois)), fourreau * 0.8 * onde(t, retard + 0.15, fois))
    return p.ecu_au_bras(p.en_main(rend=rend), face)


class Gestes:
    """Tous les gestes d'un homme à cheval, sous les noms que portent ceux des hommes à pied."""

    # nom → durée en secondes, images par seconde, vitesse où il avance, s'il boucle
    MESURES = {
        "garde": (5.0, 12, 0, True), "pret": (1.8, 20, 0, True), "marche": (C_PAS, 24, V_PAS, True), "trot": (C_TROT, 32, V_TROT, True), "course": (C_GALOP, 40, V_GALOP, True), "charge": (C_GALOP, 40, V_GALOP, True),
        "frappe": (1.15, 24, 0, False), "frappe2": (1.15, 24, 0, False), "pare": (0.90, 24, 0, False), "mort1": (2.0, 24, 0, False), "mort2": (1.9, 24, 0, False), "fuite": (C_GALOP, 40, V_GALOP, True), "joie": (2.4, 20, 0, True),
    }
    INSTANTS = {"frappe": 0.46, "frappe2": 0.45, "pare": 0.40}

    def __init__(self, lance=3.6):
        self.longue = lance

    # La lance droite, le talon au ras de l'étrier.
    def _lance_droite(self, p, balance=0.0, cote=0.0):
        c = p.cheval
        main = c.sur_lui(-0.415, -0.205, 1.895)
        return p.lance(main, V(-0.035 + cote, -0.055 + balance, 1.0), coude=(0.80, 0.50, -0.55))

    def garde(self, t):
        c = a_l_arret(t)
        p = EnSelle(c).asseoir(0.0, 0.0, 2 + 0.8 * onde(t, 0, 2), 2.0 * onde(t, 0.05), 4 * onde(t, 0.3))
        p.chausser("Left", recule=0.010 * onde(t, 0.1)).chausser("Right", recule=0.008 * onde(t, 0.4))
        cap = math.radians(18 * (plateau(t, 0.12, 0.22, 0.34, 0.46) - 1.1 * plateau(t, 0.60, 0.70, 0.80, 0.92)))
        p.fixer(V(math.sin(cap), -math.cos(cap), -0.05))
        p.ecu_au_bras()
        return self._lance_droite(p, 0.010 * onde(t, 0.2), 0.008 * onde(t))

    def pret(self, t):
        c = au_piaffer(t)
        p = EnSelle(c).asseoir(0.004, 0.01, 7 + 1.5 * onde(t, 0, 2), 1.5 * onde(2 * t), -8 + 2 * onde(t))
        p.chausser("Left", recule=0.012 * onde(2 * t)).chausser("Right", recule=0.012 * onde(2 * t, 0.5)).fixer(V(0, -1, -0.10))
        p.ecu_au_bras(p.en_main(0.050, -0.395, 1.900 + 0.01 * onde(t, 0, 2)), (0.62, -0.78, 0.06))
        return p.epee(p.du_buste(-0.385, -0.215, 1.115 + 0.012 * onde(t, 0.2, 2)), PRETE, 84, coude=(0.85, 0.55, -0.45))

    def marche(self, t):
        c = PAS(t)
        p = _en_route(c, t, penche=2 + 1.2 * onde(t, 0.05, 2), fois=2, bat=0.008, cote=1.6 * onde(t, 0.02), tour=2.0 * onde(t, 0.25))
        return self._lance_droite(p, 0.012 * onde(t, 0.05, 2), 0.010 * onde(t))

    def trot(self, t):
        c = TROT(t)
        p = _en_route(c, t, leve=0.012 + 0.014 * onde(t, 0.02, 2), penche=6 + 1.5 * onde(t, 0.10, 2), fois=2, bat=0.010, fourreau=4.0, cote=1.0 * onde(t), tour=1.5 * onde(t, 0.25))
        return self._lance_droite(p, 0.018 * onde(t, 0.02, 2), 0.006 * onde(t))

    def course(self, t):
        c = GALOP(t)
        p = _en_route(c, t, leve=0.018 + 0.016 * onde(t, 0.45), avance=0.02 * onde(t, 0.2), penche=12 - 4 * onde(t, 0.32), bat=0.018, rend=0.03 * math.cos(W * (t - 0.6)), jambes=0.02, fourreau=6.0, cote=0.8 * onde(t))
        return self._lance_droite(p, -0.030 + 0.030 * onde(t, 0.32), 0.0)

    def charge(self, t):
        """La lance couchée sous le bras, l'homme arc-bouté entre ses arçons, l'écu devant lui."""
        c = CHARGE(t)
        p = _en_route(c, t, leve=0.022 + 0.014 * onde(t, 0.45), avance=0.01, penche=24 - 3.5 * onde(t, 0.32), bat=0.014, face=(0.50, -0.86, 0.05), rend=0.03 * math.cos(W * (t - 0.6)), jambes=-0.035, fourreau=6.0, tour=-13.0, cote=1.5)
        p.fixer(V(0.02, -1, -0.06))
        r, q = p.monde()
        aisselle = q[RANG["RightArm"]] + r[RANG["Spine2"]] @ V(-0.075, -0.020, -0.172)  # sous l'aisselle, au ras du flanc
        axe = unite(V(0.020, -1.0, -0.125 + 0.012 * onde(t, 0.35)))  # à droite de la tête du cheval
        return p.lance(aisselle + axe * 0.345, axe, coude=(0.95, 0.30, -0.60), prise=FAUCRE)

    def frappe(self, t):
        """Un coup de taille à droite : l'épée se lève derrière l'épaule et s'abat vers l'avant, le long de l'encolure."""
        c = sous_le_coup(t, 1)
        p = EnSelle(c).asseoir(suite(t, (0, 0.004), (0.26, 0.045), (0.46, 0.015), (1.0, 0.004)), suite(t, (0, 0.01), (0.26, -0.01), (0.46, 0.05), (1.0, 0.01)), suite(t, (0, 7.0), (0.24, -7.0), (0.46, 25.0), (0.58, 27.0), (1.0, 7.0)),
                                suite(t, (0, 0.0), (0.24, 5.0), (0.46, -17.0), (0.60, -18.0), (1.0, 0.0)), suite(t, (0, -8.0), (0.24, -38.0), (0.46, 14.0), (0.60, 20.0), (1.0, -8.0)))
        p.chausser("Left").chausser("Right", monte=-0.01).fixer(V(-0.42, -1, suite(t, (0, -0.10), (0.24, -0.10), (0.46, -0.42), (0.62, -0.42), (1.0, -0.10))))
        p.ecu_au_bras(p.en_main(0.070, -0.385, 1.890), (0.70, -0.70, 0.06))
        main = suite(t, (0, (-0.385, -0.215, 1.115)), (0.12, (-0.440, -0.110, 1.420)), (0.26, (-0.390, 0.030, 1.680)), (0.36, (-0.400, -0.260, 1.620)), (0.46, (-0.330, -0.440, 1.290)), (0.55, (-0.390, -0.330, 1.050)), (0.66, (-0.460, -0.170, 1.010)), (0.84, (-0.420, -0.200, 1.070)), (1.0, (-0.385, -0.215, 1.115)))
        vers = suite(t, (0, PRETE), (0.14, (0.10, 0.20, 1.0)), (0.26, (0.16, 0.85, 0.50)), (0.35, (0.05, 0.60, 0.80)), (0.42, (-0.10, -0.40, 0.95)), (0.47, (-0.25, -0.90, 0.10)), (0.56, (-0.30, -0.60, -0.75)), (0.66, (-0.25, 0.20, -1.0)), (0.80, (-0.12, -0.70, -0.45)), (0.90, (0.05, -0.85, 0.40)), (1.0, PRETE))
        ouvre = suite(t, (0, 84.0), (0.26, 72.0), (0.36, 78.0), (0.46, 44.0), (0.60, 50.0), (0.72, 66.0), (1.0, 84.0))
        return p.epee(p.du_buste(*main), vers, ouvre, coude=(0.9, 0.5, suite(t, (0, -0.45), (0.26, -0.55), (0.46, -0.05), (0.6, -0.15), (1.0, -0.45))))

    def frappe2(self, t):
        """Un coup de revers à gauche, par-dessus l'encolure : l'épée passe derrière la tête et balaie."""
        c = sous_le_coup(t, -1)
        p = EnSelle(c).asseoir(suite(t, (0, 0.004), (0.26, 0.050), (0.45, 0.020), (1.0, 0.004)), suite(t, (0, 0.01), (0.26, 0.0), (0.45, 0.06), (1.0, 0.01)), suite(t, (0, 7.0), (0.24, 0.0), (0.45, 26.0), (0.58, 27.0), (1.0, 7.0)),
                                suite(t, (0, 0.0), (0.24, -5.0), (0.45, 15.0), (0.60, 15.0), (1.0, 0.0)), suite(t, (0, -8.0), (0.24, -30.0), (0.45, 24.0), (0.60, 34.0), (1.0, -8.0)))
        p.chausser("Left", monte=-0.01).chausser("Right").fixer(V(0.45, -1, suite(t, (0, -0.10), (0.24, -0.10), (0.45, -0.38), (0.62, -0.38), (1.0, -0.10))))
        ouvre = suite(t, (0, 0.0), (0.26, 0.4), (0.44, 1.0), (0.62, 1.0), (1.0, 0.0))
        p.ecu_au_bras(p.en_main(0.050 + 0.10 * ouvre, -0.395 + 0.12 * ouvre, 1.900 - 0.04 * ouvre), (0.62 + 0.35 * ouvre, -0.78 + 0.5 * ouvre, 0.06), coude=(1.0, 0.55 + 0.6 * ouvre, -0.25))
        main = suite(t, (0, (-0.385, -0.215, 1.115)), (0.12, (-0.420, -0.170, 1.440)), (0.26, (-0.300, -0.020, 1.700)), (0.35, (-0.230, -0.290, 1.680)), (0.45, (-0.050, -0.490, 1.410)), (0.55, (0.060, -0.450, 1.290)), (0.64, (0.040, -0.420, 1.250)), (0.80, (-0.240, -0.330, 1.130)), (1.0, (-0.385, -0.215, 1.115)))
        vers = suite(t, (0, PRETE), (0.14, (-0.10, 0.20, 1.0)), (0.26, (-0.40, 0.80, 0.45)), (0.35, (-0.10, 0.35, 0.95)), (0.42, (0.40, -0.40, 0.75)), (0.47, (0.85, -0.30, 0.10)), (0.56, (0.85, 0.35, -0.20)), (0.62, (0.80, 0.20, 0.10)), (0.71, (0.40, -0.55, 0.85)), (0.84, (0.25, -0.55, 0.85)), (1.0, PRETE))
        ouvre = suite(t, (0, 84.0), (0.26, 76.0), (0.36, 76.0), (0.46, 46.0), (0.60, 48.0), (0.72, 70.0), (1.0, 84.0))
        return p.epee(p.du_buste(*main), vers, ouvre, coude=(suite(t, (0, 0.9), (0.45, 0.5), (0.62, 0.5), (1.0, 0.9)), suite(t, (0, 0.5), (0.45, 0.1), (0.6, 0.1), (1.0, 0.5)), suite(t, (0, -0.45), (0.26, -0.40), (0.45, -0.20), (1.0, -0.45))))

    def pare(self, t):
        """Le cheval se cabre à demi ; l'homme se couche sur l'encolure derrière son écu levé."""
        c = au_cabrer(t)
        k = suite(t, (0, 0.0), (0.22, 0.7), (0.40, 1.0), (0.56, 0.9), (1.0, 0.0))
        p = EnSelle(c).asseoir(0.004 + 0.03 * k, 0.01 + 0.03 * k, 7 + 3 * k, -2 * k, -8 + 16 * k)
        p.chausser("Left", recule=0.05 * k).chausser("Right", recule=0.05 * k).fixer(V(0.05, -1, -0.12))
        base = p.en_main(0.050, -0.395, 1.900)
        haut = p.du_buste(0.075, -0.330, 1.330)
        p.ecu_au_bras(base + (haut - base) * k, V(0.62, -0.78, 0.06) * (1 - k) + V(0.22, -0.97, 0.20) * k)
        main = V(-0.385, -0.215, 1.115) * (1 - k) + V(-0.430, -0.020, 1.190) * k
        return p.epee(p.du_buste(*main), PRETE * (1 - k) + V(0.10, 0.20, 1.0) * k, 84 - 6 * k, coude=(0.9, 0.6, -0.4))

    def fuite(self, t):
        """Couché sur l'encolure, les deux mains dans la crinière, il pousse son cheval."""
        c = FUITE(t)
        p = EnSelle(c).asseoir(0.050 + 0.018 * onde(t, 0.45), 0.045 + 0.02 * onde(t, 0.2), 64 - 5 * onde(t, 0.32), 0.0, 0.0, renverse=14.0)
        for cote, s in (("Left", 1), ("Right", -1)):
            p.chausser(cote, recule=0.13 + 0.03 * onde(t, 0.6), monte=0.045 + 0.02 * onde(t, 0.3), talon=-14, ouvre=8)
        p.fixer(V(0.10, -1, -0.02)).balancer_le_fourreau(5 + 4 * onde(t, 0.30), 4 * onde(t, 0.15))
        for cote, s in (("Left", 1), ("Right", -1)):
            p.empoigner(cote, c.sur_lui(s * 0.070, -0.450, 1.745 if s > 0 else 1.720, os_="Cou"), V(-s, -0.35, 0.25), coude=(0.9, 0.35, -0.55))
        return p.tenir_les_renes()

    def joie(self, t):
        """L'épée haute, debout sur ses étriers, deux fois ; le cheval piaffe et secoue la tête."""
        c = au_piaffer(t, 1.15)
        saut = 0.5 - 0.5 * math.cos(4 * math.pi * t)
        p = EnSelle(c).asseoir(0.015 + 0.055 * saut, 0.015, 2 - 5 * saut, 2.0 * onde(t), 6 * onde(t, 0.1))
        p.chausser("Left").chausser("Right").fixer(V(0.16 * onde(t), -1, 0.10 + 0.14 * saut))
        p.ecu_au_bras(p.en_main(0.060, -0.360, 1.880), (0.80, -0.58, 0.05))
        return p.epee(p.du_buste(-0.400 + 0.030 * saut, -0.060 - 0.050 * saut, 1.600 + 0.200 * saut), V(0.10 + 0.05 * onde(t), -0.50 + 0.10 * onde(t, 0.2, 2), 1.0), 62 - 16 * saut, coude=(0.95, 0.35, -0.45))

    # ---------- Mourir ----------

    def _chute(self, t, c, D, couche_, place, cap, chemin, depart=0.10, dure=0.62, dessus=1, ecu=(0.80, 0.10)):
        """L'homme quitte sa selle : du corps assis au corps couché `couche_`, que l'on tourne de `cap` et pose en `place`. `dessus` : le flanc du
        cheval qui regardera le ciel, 1 le gauche, -1 le droit ; `ecu` : où l'écu finit, depuis l'homme."""
        assis = self.pret(0.0)
        p = EnSelle(c).asseoir(0.004, 0.01, suite(t, (0, 7.0), (0.08, -10.0), (0.2, 16.0), (1.0, 16.0)), 0.0, suite(t, (0, -8.0), (0.1, -20.0), (1.0, 0.0)))
        p.chausser("Left").chausser("Right").fixer(V(0, -1, -0.10))
        u = doux((t - depart) / dure)
        fin = couche_
        tour = rz(cap)
        for k in range(len(gestes.OS)):
            a = p.tours[k] if k in _TRONC_ET_JAMBES else assis.tours[k]
            b = tour @ fin.tours[0] if k == 0 else fin.tours[k]
            p.tours[k] = entre(a, b, doux((t - depart - 0.04 * (k in _BRAS)) / dure) if k else u)
        arrivee = tour @ (gestes.REPOS["Hips"] + fin.bassin) + V(*place, 0)
        haut = p.bassin + gestes.REPOS["Hips"]
        x = suite(t, (0, 0.0), (depart, 0.0), (depart + dure, 1.0), (1.0, 1.0))
        z = suite(t, (0, 0.0), (depart, 0.0), *chemin, (1.0, 1.0))
        ou = V(*(haut[:2] + (arrivee[:2] - haut[:2]) * x), haut[2] + (arrivee[2] - haut[2]) * z)
        p.bassin = ou - gestes.REPOS["Hips"]
        p.coucher_le_fourreau(u)
        # Ce qu'il tenait tombe avec lui.
        s = t * D
        p.objets["Arme2"] = choir(s, 0.24, assis.objets["Arme2"], (couche(tour @ V(-0.55, -0.83, 0.0), (0, 0, 1)), tour @ V(-0.75, -0.35, 0.0) + V(*place, 0.030)), 0.62, 0.05)
        p.objets["Ecu"] = choir(s, 0.30, assis.objets["Ecu"], (couche(tour @ V(0.45, 0.89, 0.0), (0, 0, 1)), tour @ V(*ecu, 0.0) + V(*place, 0.085)), 0.66, 0.04)
        p.lacher_les_renes(doux((t - 0.10) / 0.3), assis.autres["Renes"], dessus)
        for cote, dit in (("Left", "EtrierG"), ("Right", "EtrierD")):
            r0, p0 = assis.autres[dit]
            p.pendre_l_etrier(cote)
            r1, p1 = p.autres[dit]
            v = doux((t - 0.10) / 0.22)
            # Assis, l'étrier suit le pied ; lâché, il pend à la selle.
            ici = c.r["Dos"] @ assis.cheval.r["Dos"].T
            p.autres[dit] = entre(ici @ r0, r1, v), (c.p["Dos"] + ici @ (p0 - assis.cheval.p["Dos"])) * (1 - v) + p1 * v
        return p

    def mort1(self, t):
        p, s = tomber_devant(1.0)
        bras_qui_tombent(p, s, _A_PIED, True)
        return self._chute(t, s_abattre(t), 2.0, p, (-0.90, -1.70), -26, [(0.30, 0.16), (0.46, 0.55), (0.57, 0.96), (0.64, 1.0), (0.70, 0.975), (0.76, 1.0)], 0.12, 0.46, ecu=(0.62, -1.22))

    def mort2(self, t):
        p, s = tomber_derriere(1.0)
        bras_qui_tombent(p, s, _A_PIED, False)
        return self._chute(t, se_coucher(t), 1.9, p, (1.62, 0.10), -64, [(0.24, -0.04), (0.42, 0.40), (0.60, 0.94), (0.68, 1.03), (0.76, 1.0)], 0.14, 0.50, -1)


_A_PIED = PiqueEtEcu()
_BRAS = {RANG[o] for o in gestes.nommer(["bras", "mains"])} | {RANG["LeftShoulder"], RANG["RightShoulder"]}
_TRONC_ET_JAMBES = set(range(len(gestes.OS))) - _BRAS


def poses(famille, nom):
    """Les poses d'un geste, image par image ; sa cadence, sa vitesse, son instant."""
    duree, cadence, vitesse, boucle_ = famille.MESURES[nom]
    n = max(2, round(duree * cadence))
    geste_ = getattr(famille, nom)
    return [geste_(k / n) for k in range(n if boucle_ else n + 1)], n / duree, vitesse, 0.0 if boucle_ else famille.INSTANTS.get(nom, 0.0)
