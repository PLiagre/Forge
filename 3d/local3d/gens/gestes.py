"""Les gestes des gens de Chambéry, écrits une fois pour tous les corps.

Un geste dit, à chaque image, de combien chaque os tourne depuis le repos, dans les axes du repos (x vers la gauche du
corps, y vers son dos, z vers le haut), et où va le bassin, en hauteurs de hanche. Il ne sait rien d'un corps : `cuire`
le pose sur des os d'une autre taille, bras plus ou moins écartés.

Chaque geste est une fonction du temps, de 0 à 1, sur l'homme de référence (`REPOS`) : on incline son tronc, on amène ses
mains et ses pieds à leur place, et le calcul plie ses bras et ses jambes. Le dernier instant rejoint le premier. Un pied
posé recule exactement à la vitesse de la marche : le jeu fait avancer le corps d'autant, et rien ne glisse.
"""

from __future__ import annotations

import math

import numpy as np

PARENTS = {
    "Hips": None, "Spine": "Hips", "Spine1": "Spine", "Spine2": "Spine1", "Neck": "Spine2", "Head": "Neck",
    "LeftShoulder": "Spine2", "LeftArm": "LeftShoulder", "LeftForeArm": "LeftArm", "LeftHand": "LeftForeArm",
    "RightShoulder": "Spine2", "RightArm": "RightShoulder", "RightForeArm": "RightArm", "RightHand": "RightForeArm",
    "LeftUpLeg": "Hips", "LeftLeg": "LeftUpLeg", "LeftFoot": "LeftLeg", "LeftToeBase": "LeftFoot",
    "RightUpLeg": "Hips", "RightLeg": "RightUpLeg", "RightFoot": "RightLeg", "RightToeBase": "RightFoot",
}
OS = list(PARENTS)
RANG = {nom: k for k, nom in enumerate(OS)}
PARENT = [RANG[p] if p else -1 for p in PARENTS.values()]
SUITE = {"Spine": "Spine1", "Spine1": "Spine2", "Neck": "Head", "LeftArm": "LeftForeArm", "LeftForeArm": "LeftHand", "RightArm": "RightForeArm", "RightForeArm": "RightHand",
         "LeftUpLeg": "LeftLeg", "LeftLeg": "LeftFoot", "RightUpLeg": "RightLeg", "RightLeg": "RightFoot"}  # l'os qui dit la direction d'un autre
MEMBRES = {"tronc": ["Hips", "Spine", "Spine1", "Spine2", "LeftShoulder", "RightShoulder"], "tete": ["Neck", "Head"], "mains": ["LeftHand", "RightHand"],
           "bras": ["LeftArm", "LeftForeArm", "RightArm", "RightForeArm"], "jambes": ["LeftUpLeg", "LeftLeg", "RightUpLeg", "RightLeg"],
           "pieds": ["LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase"]}

# L'homme de référence, 1,70 m, debout, les bras à trente degrés du corps : la tête de chaque os, en mètres. La gauche
# suffit ; la droite est son image.
_GAUCHE = {
    "Hips": (0, 0.005, 0.930), "Spine": (0, 0.005, 1.030), "Spine1": (0, 0.008, 1.150), "Spine2": (0, 0.012, 1.280), "Neck": (0, 0.018, 1.425), "Head": (0, 0.004, 1.515),
    "LeftShoulder": (0.030, 0.008, 1.375), "LeftArm": (0.172, 0.014, 1.378), "LeftForeArm": (0.306, 0.020, 1.126), "LeftHand": (0.411, -0.013, 0.902),
    "LeftUpLeg": (0.092, 0.005, 0.895), "LeftLeg": (0.102, -0.008, 0.485), "LeftFoot": (0.108, 0.022, 0.088), "LeftToeBase": (0.116, -0.105, 0.022),
}
REPOS = {o: np.array(_GAUCHE[o] if o in _GAUCHE else (-_GAUCHE["Left" + o[5:]][0], *_GAUCHE["Left" + o[5:]][1:])) for o in OS}


def nommer(membres):
    """Les os d'une liste qui peut nommer un membre entier."""
    return [o for m in membres for o in MEMBRES.get(m, [m])]


# ---------- Tourner ----------

def rx(a):
    """Autour de l'axe des hanches : un angle positif penche le tronc en avant, et mène un bras qui pend en arrière."""
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    """Autour de l'axe du regard : un angle positif rapproche le bras gauche du corps."""
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(a):
    """Autour de la verticale : un angle positif tourne le corps vers sa gauche."""
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def unite(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def mener(a, b):
    """La plus courte rotation qui mène la direction a sur la direction b."""
    a, b = unite(a), unite(b)
    c, v = float(a @ b), np.cross(a, b)
    if c < -0.9999:
        v = unite(np.cross(a, [1.0, 0, 0] if abs(a[0]) < 0.9 else [0, 1.0, 0]))
        return 2 * np.outer(v, v) - np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def repere(x, y):
    """Trois axes : le premier suit x, le deuxième penche vers y."""
    x = unite(x)
    z = unite(np.cross(x, y))
    return np.column_stack([x, np.cross(z, x), z])


# ---------- Doser ----------

def onde(t, phase=0.0, fois=1):
    return math.sin(2 * math.pi * (t * fois + phase))


def doux(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def suivre(t, *etapes):
    """La valeur au temps t d'une suite d'étapes (temps, valeur) qui boucle : on passe de l'une à l'autre en douceur."""
    t %= 1.0
    for k, (t0, v0) in enumerate(etapes):
        t1, v1 = etapes[(k + 1) % len(etapes)]
        if k + 1 == len(etapes):
            t1 += 1
        for u in (t, t + 1):
            if t0 <= u <= t1:
                v0, v1 = np.asarray(v0, float), np.asarray(v1, float)
                return v0 + (v1 - v0) * doux((u - t0) / max(t1 - t0, 1e-9))
    raise ValueError(f"étapes sans instant {t}")


# ---------- Poser ----------

PAUME = (0.085, 0.030)  # où un manche passe dans la main : depuis le poignet, vers les doigts, puis vers le creux de la paume


class Pose:
    """L'homme de référence dans une pose : on incline son tronc, on tient ses mains et ses pieds à leur place."""

    manche = None  # l'outil qu'il tient à deux mains : où va son bout qui travaille, et de quel côté il travaille

    def __init__(self):
        self.tetes = np.array([REPOS[o] for o in OS])
        self.hanche = self.tetes[0][2]
        self.tours = [np.eye(3) for _ in OS]
        self.bassin = np.zeros(3)

    def tourner(self, os_, m):
        self.tours[RANG[os_]] = m @ self.tours[RANG[os_]]
        return self

    def pencher(self, devant=0.0, cote=0.0, tour=0.0, hanches=0.35):
        """Le tronc, en degrés : vers l'avant, vers sa gauche, tourné vers sa gauche ; `hanches` : la part que prend le bassin."""
        self.tourner("Hips", rx(devant * hanches))
        for o in ("Spine", "Spine1", "Spine2"):
            self.tourner(o, rx(devant * (1 - hanches) / 3) @ ry(cote / 3) @ rz(tour / 3))
        return self

    def regarder(self, bas=0.0, tour=0.0):
        self.tourner("Neck", rx(bas * 0.45) @ rz(tour * 0.45))
        self.tourner("Head", rx(bas * 0.55) @ rz(tour * 0.55))
        return self

    def monde(self):
        """La rotation et la tête de chaque os, dans le monde."""
        r, p = [None] * len(OS), [None] * len(OS)
        for k, parent in enumerate(PARENT):
            r[k] = self.tours[k] if parent < 0 else r[parent] @ self.tours[k]
            p[k] = self.tetes[k] + self.bassin if parent < 0 else p[parent] + r[parent] @ (self.tetes[k] - self.tetes[parent])
        return r, p

    def _plier(self, haut, bas, bout, cible, vers):
        """Deux os amènent `bout` sur `cible`, le coude ou le genou tourné vers `vers`."""
        r, p = self.monde()
        h, b, e = RANG[haut], RANG[bas], RANG[bout]
        d1, d2 = self.tetes[b] - self.tetes[h], self.tetes[e] - self.tetes[b]
        l1, l2 = np.linalg.norm(d1), np.linalg.norm(d2)
        v = np.asarray(cible) - p[h]
        l = min(np.linalg.norm(v), (l1 + l2) * 0.9995)
        l = max(l, abs(l1 - l2) * 1.02)
        axe = unite(v)
        vers = unite(np.asarray(vers) - axe * (np.asarray(vers) @ axe))
        a = (l1 * l1 - l2 * l2 + l * l) / (2 * l)
        coude = p[h] + axe * a + vers * math.sqrt(max(0, l1 * l1 - a * a))
        fin = p[h] + axe * l
        # Un repère porté par l'os et par le côté où il se plie : l'os ne se tord pas.
        plie = np.array([0, -1.0, 0]) if haut.endswith("UpLeg") else np.array([0, 1.0, 0])
        w1 = repere(coude - p[h], vers) @ repere(d1, plie).T
        w2 = repere(fin - coude, vers) @ repere(d2, plie).T
        self.tours[h] = r[PARENT[h]].T @ w1
        self.tours[b] = w1.T @ w2
        return w2

    def poser_un_pied(self, cote, cible, tour_du_pied=np.eye(3), genou=None, orteils=0.0):
        """Amène une cheville sur `cible`, le pied tourné de `tour_du_pied` ; `orteils` : de combien ils se relèvent, en degrés."""
        jambe = self._plier(cote + "UpLeg", cote + "Leg", cote + "Foot", cible, np.array([0, -1.0, 0]) if genou is None else np.asarray(genou, float))
        self.tours[RANG[cote + "Foot"]] = jambe.T @ tour_du_pied
        self.tours[RANG[cote + "ToeBase"]] = rx(-orteils)
        return self

    def planter(self, ecart=(0.0, 0.0), avance=(0.0, 0.0), ouvrir=(8, 8), leve=(0.0, 0.0)):
        """Tient les deux pieds à plat au sol, là où ils sont au repos, écartés ou avancés si on le demande."""
        for k, cote in enumerate(("Left", "Right")):
            s = 1 if k == 0 else -1
            cible = self.tetes[RANG[cote + "Foot"]] + [s * ecart[k], -avance[k], leve[k]]
            ouvert = rz(s * ouvrir[k])
            self.poser_un_pied(cote, cible, ouvert, ouvert @ np.array([0, -1.0, 0.0]))
        return self

    def tendre(self, cote, cible, coude=(0.4, 0.8, -0.4), doigts=None, paume=None):
        """Amène un poignet (« Left », « Right ») sur `cible` ; le coude part vers `coude` (x vers l'extérieur). `doigts` et
        `paume` : où pointe la main et vers quoi elle se tourne ; sans eux, elle suit l'avant-bras."""
        s = 1 if cote == "Left" else -1
        bras = self._plier(cote + "Arm", cote + "ForeArm", cote + "Hand", np.asarray(cible, float), np.array([s * coude[0], coude[1], coude[2]]))
        if doigts is not None:
            au_repos = self.tetes[RANG[cote + "Hand"]] - self.tetes[RANG[cote + "ForeArm"]]
            self.tours[RANG[cote + "Hand"]] = bras.T @ repere(doigts, paume) @ repere(au_repos, [-s, 0, 0]).T
        return self

    def saisir(self, cote, ou, pouce, vers, coude=(0.7, 0.5, -0.4)):
        """Ferme une main sur un manche : `ou`, le point du manche qu'elle tient ; `pouce`, où va le manche du côté du pouce ;
        `vers`, où pointent les doigts."""
        pouce, vers = unite(pouce), np.asarray(vers, float)
        doigts = unite(vers - pouce * (vers @ pouce))
        paume = np.cross(doigts, pouce) * (1 if cote == "Left" else -1)
        return self.tendre(cote, np.asarray(ou, float) - doigts * PAUME[0] - paume * PAUME[1], coude, doigts, paume)

    def pendre(self, cote, devant=4, ecart=8, plier=14):
        """Laisse pendre un bras : `devant` et `ecart`, ses angles à la verticale ; `plier`, celui du coude."""
        s = 1 if cote == "Left" else -1
        self.tourner(cote + "Arm", rx(-devant) @ ry(s * (28 - ecart)))
        self.tourner(cote + "ForeArm", rx(-plier) @ ry(s * 8))
        return self


# ---------- Marcher ----------

TALON, BOULE = np.array([0, 0.045, -0.088]), np.array([0, -0.125, -0.088])  # depuis la cheville : ce qui touche le sol au début du pas, puis à la fin


def pas(t, v, cycle, appui, avant, leve, talon, pousse):
    """Où est la cheville d'une jambe, d'avant en arrière et en hauteur, et de combien le pied pique du nez, `t` cycles après que son
    talon a touché. Le point qui porte recule à `v` mètres par seconde, sans glisser."""
    t %= 1.0
    haut = REPOS["LeftFoot"][2]

    def porte(t):
        y = -avant + v * cycle * t
        if t < 0.09:
            pique = -talon * (1 - doux(t / 0.09))
            point = TALON
        else:
            pique = pousse * max(0.0, (t - 0.42 * appui) / (0.58 * appui)) ** 2.2 if t > 0.42 * appui else 0.0
            point = BOULE
        a = np.array([0, y, haut]) + point - rx(pique) @ point
        return a, pique
    if t < appui:
        return porte(t)
    u = (t - appui) / (1 - appui)
    (a, pique0), (b, pique1) = porte(appui - 1e-6), porte(0.0)
    recule = v * cycle * (1 - appui)
    h = (2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2)
    y = h[0] * a[1] + h[1] * recule * 1.4 + h[2] * b[1] + h[3] * recule * 0.8
    z = h[0] * a[2] + h[1] * 0.10 + h[2] * b[2] - h[3] * 0.02 + leve * math.sin(math.pi * u) ** 2
    pique = suivre(u * 0.999, (0.0, pique0), (0.16, pique0 * 1.12), (0.62, 2.0), (0.92, pique1), (0.9999, pique1)) if u < 0.999 else pique1
    return np.array([0, y, z]), float(pique)


def avancer(t, v, cycle, appui=0.62, avant=None, leve=0.030, talon=17, pousse=46, bas=0.024, rebond=0.018, hanche=0.02, tour=5.0, roule=3.0, ecart=0.0, ouvrir=6, penche=3.0, contre=6.0):
    """Les jambes, le bassin et le tronc de qui marche ; ses bras restent à poser."""
    p = Pose()
    avant = v * cycle * appui * 0.47 if avant is None else avant
    c = math.cos(2 * math.pi * t)
    p.bassin = np.array([hanche * onde(t, -0.06), 0.0, -bas - rebond * 0.5 * (1 + math.cos(4 * math.pi * (t - 0.05)))])
    p.tourner("Hips", rz(-tour * c) @ ry(-roule * onde(t, -0.03)))
    p.pencher(penche, tour=(tour + contre) * c, cote=roule * 0.8 * onde(t, -0.03), hanches=0.2)
    p.regarder(-penche * 0.5, -contre * 0.7 * c)
    for cote, phase in (("Left", 0.0), ("Right", 0.5)):
        s = 1 if cote == "Left" else -1
        a, pique = pas(t + phase, v, cycle, appui, avant, leve, talon, pousse)
        cible = np.array([s * (abs(REPOS["LeftFoot"][0]) * 0.72 + ecart), a[1] + REPOS["LeftFoot"][1], a[2]])
        p.poser_un_pied(cote, cible, rz(s * ouvrir) @ rx(pique), [s * 0.10, -1, 0], max(0.0, pique) * 0.75)
    return p


def balancer(p, t, cote, ampleur=18, devant=4, plier=16, ecart=8, suit=10):
    """Un bras va avec la jambe d'en face."""
    a = (1 if cote == "Left" else -1) * math.cos(2 * math.pi * t)  # 1 : il est derrière
    return p.pendre(cote, devant - ampleur * a, ecart, plier - suit * a)


V_MARCHE, C_MARCHE = 1.20, 32 / 30
V_CHARGE, C_CHARGE = 1.02, 34 / 30
V_COURSE, C_COURSE = 2.9, 20 / 30
V_TRAINE, C_TRAINE = 0.52, 36 / 24


def marche(t):
    """Il marche."""
    p = avancer(t, V_MARCHE, C_MARCHE)
    return balancer(balancer(p, t, "Left"), t, "Right")


def course(t):
    """Il court."""
    p = avancer(t, V_COURSE, C_COURSE, appui=0.36, avant=0.30, leve=0.17, talon=2, pousse=52, bas=0.055, rebond=0.05, tour=8, roule=2, penche=9, contre=9)
    for cote in ("Left", "Right"):
        balancer(p, t, cote, ampleur=38, devant=0, plier=82, ecart=12, suit=14)
    return p


def panier(t):
    """Il marche, un panier au bras."""
    p = avancer(t, V_MARCHE, C_MARCHE, contre=3.5)
    _, tetes = p.monde()
    epaule = tetes[RANG["LeftArm"]]
    p.tendre("Left", epaule + [0.035, -0.215, -0.335 + 0.008 * onde(t, 0, 2)], coude=(0.35, 0.9, -0.5), doigts=[-0.35, -1, 0.05], paume=[-0.4, 0, 1])
    return balancer(p, t, "Right")


def porter(t):
    """Il marche, un sac sur l'épaule droite, que sa main tient."""
    p = avancer(t, V_CHARGE, C_CHARGE, penche=9, contre=1.5, tour=4, bas=0.034, hanche=0.026)
    p.tourner("Spine1", ry(5))
    p.regarder(-4, 6)
    _, tetes = p.monde()
    p.tendre("Right", tetes[RANG["RightArm"]] + [0.015, -0.215, 0.155], coude=(0.75, -0.55, -0.5), doigts=[0.55, 0.3, 0.75], paume=[0.25, 0.95, -0.2])
    return balancer(p, t, "Left", ampleur=15)


def outil(t):
    """Il marche, un outil à long manche sur l'épaule droite : sa main en tient le bout devant lui, le fer est derrière."""
    p = avancer(t, V_MARCHE, C_MARCHE, penche=4, contre=3.0)
    p.regarder(-1, 3)
    _, tetes = p.monde()
    axe = unite([0.05, 0.80, 0.60])
    p.manche = axe, np.array([0.0, 0.60, -0.80])
    p.saisir("Right", tetes[RANG["RightArm"]] + [0.025, -0.01, 0.085] - axe * 0.36, axe, [1.0, -0.2, 0.2], coude=(0.6, 0.15, -0.9))
    return balancer(p, t, "Left")


def seaux(t):
    """Il marche, un seau à chaque main : ses bras tirent droit et ne balancent pas."""
    p = avancer(t, V_CHARGE, C_CHARGE, penche=5, contre=1.0, tour=4, bas=0.030, ecart=0.012)
    for cote in ("Left", "Right"):
        balancer(p, t, cote, ampleur=4, devant=2, plier=5, ecart=13, suit=2)
    return p


def mener_une_bete(t):
    """Il marche à la tête d'une bête, qu'il a à sa droite, et la tient par la longe : sa main reste devant lui, à hauteur du mors."""
    p = avancer(t, V_MARCHE, C_MARCHE, contre=2.5)
    p.regarder(-1, -4)
    p.tendre("Right", [-0.29, -0.42, 1.17 + 0.010 * onde(t, 0, 2)], coude=(0.55, 0.3, -0.8), doigts=[-0.30, -0.95, 0.10], paume=[0.8, -0.2, -0.3])
    return balancer(p, t, "Left")


def trainer(t):
    """Il n'a pas mangé : il traîne les pieds, voûté, les bras morts."""
    p = avancer(t, V_TRAINE, C_TRAINE, appui=0.68, leve=0.006, talon=4, pousse=26, bas=0.062, rebond=0.008, hanche=0.03, tour=3, roule=4, penche=17, contre=2, ecart=0.01)
    p.regarder(26, 0)
    for cote in ("Left", "Right"):
        balancer(p, t, cote, ampleur=5, devant=14, plier=12, ecart=5, suit=2)
    return p


# ---------- Se tenir ----------

def debout(t):
    """Il attend : son poids passe d'une jambe à l'autre, sa poitrine respire, il regarde un peu alentour."""
    p = Pose()
    c = 0.5 * onde(t)
    p.bassin = np.array([c * 0.05, 0.004, -0.012 - 0.006 * abs(onde(t))])
    p.tourner("Hips", ry(-5 * c))
    p.pencher(1 + 0.8 * onde(t, 0, 2), cote=6 * c, hanches=0.0)
    p.regarder(4 + 2 * onde(t, 0.45), 16 * onde(t, 0.2))
    p.pendre("Left", 4 + 2 * onde(t, 0.1), 9, 14).pendre("Right", 7 + 2 * onde(t, 0.6), 10, 20)
    return p.planter(ecart=(0.01, 0.01), avance=(0.04, -0.03), ouvrir=(12, 17))


def parler(t):
    """Il parle à quelqu'un devant lui : une main ponctue, la tête approuve."""
    p = Pose()
    c = 0.5 * onde(t)
    p.bassin = np.array([c * 0.035, 0.0, -0.012])
    p.tourner("Hips", ry(-3 * c))
    p.pencher(4 + 2 * onde(t, 0.3), tour=7 * onde(t, 0.1), cote=3 * c, hanches=0.1)
    p.regarder(2 + 5 * onde(t, 0.05, 3), 6 * onde(t, 0.35))
    p.pendre("Left", 8, 9, 24)
    _, tetes = p.monde()
    bat = 0.5 + 0.5 * onde(t, 0.0, 2)
    p.tendre("Right", tetes[RANG["RightArm"]] + [0.03 - 0.05 * onde(t, 0.1), -0.27 - 0.05 * bat, -0.24 + 0.10 * bat], coude=(0.35, 0.5, -0.8), doigts=[0.25, -1, 0.35 + 0.3 * bat], paume=[0.6, 0.1, 0.6])
    return p.planter(ecart=(0.01, 0.01), avance=(0.05, -0.04), ouvrir=(10, 14))


def vendre(t):
    """Derrière son étal : une main posée, l'autre montre, prend, tend."""
    p = Pose()
    p.bassin = np.array([0.012 * onde(t), 0.02, -0.014])
    p.pencher(10 + 4 * onde(t, 0.1), tour=9 * onde(t, 0.15), hanches=0.4)
    p.regarder(suivre(t, (0, 16), (0.3, 18), (0.5, -2), (0.85, -4)), suivre(t, (0, -12), (0.3, 10), (0.55, 4), (0.85, 8)))
    p.tendre("Left", [0.24, -0.40, 0.96], coude=(0.6, 0.6, -0.3), doigts=[-0.25, -1, -0.25], paume=[0, -0.2, -1])
    main = suivre(t, (0, (-0.22, -0.42, 0.98)), (0.18, (-0.02, -0.52, 0.97)), (0.34, (-0.05, -0.48, 0.99)), (0.52, (-0.10, -0.52, 1.16)), (0.74, (-0.14, -0.50, 1.13)))
    leve = float(suivre(t, (0, 0), (0.34, 0), (0.52, 1), (0.74, 1)))
    p.tendre("Right", main, coude=(0.6, 0.6, -0.5), doigts=[0.15, -1, 0.35 * leve - 0.2], paume=[0.2 * leve, 0, 2 * leve - 1])
    return p.planter(ecart=(0.03, 0.03), avance=(0.03, -0.02), ouvrir=(12, 14))


def prier(t):
    """Il prie, les mains jointes, la tête basse."""
    p = Pose()
    p.bassin = np.array([0.006 * onde(t), 0.006, -0.010])
    p.pencher(5 + 0.8 * onde(t, 0, 2), hanches=0.2)
    p.regarder(26 + 2 * onde(t, 0.3), 0)
    haut = 1.235 + 0.004 * onde(t, 0, 2)
    for cote, s in (("Left", 1), ("Right", -1)):
        p.tendre(cote, [s * 0.022, -0.235, haut], coude=(0.7, 0.35, -0.8), doigts=[-s * 0.05, -0.55, 0.85], paume=[-s, 0, 0])
    return p.planter(ouvrir=(9, 9))


def assis(t):
    """Il est assis sur un banc, à quarante-cinq centimètres du sol, les mains sur les cuisses."""
    p = Pose()
    p.bassin = np.array([0.0, 0.10, 0.535 - REPOS["Hips"][2]])
    p.pencher(9 + 1.5 * onde(t, 0, 2), tour=3 * onde(t, 0.2), hanches=-0.15)
    p.regarder(3 + 3 * onde(t, 0.1), 24 * onde(t, 0.3))
    for cote, s in (("Left", 1), ("Right", -1)):
        p.tendre(cote, [s * 0.155, -0.235, 0.655], coude=(0.75, 0.55, -0.2), doigts=[-s * 0.35, -1, -0.22], paume=[0, -0.15, -1])
    return p.planter(ecart=(0.02, 0.03), avance=(0.37, 0.33), ouvrir=(12, 16))


def mendier(t):
    """À genoux, la main tendue."""
    p = Pose()
    p.bassin = np.array([0.0, 0.03, 0.525 - REPOS["Hips"][2]])
    p.pencher(16 + 2 * onde(t), tour=8, hanches=0.1)
    p.regarder(suivre(t, (0, 14), (0.35, 12), (0.5, -10), (0.8, -8)), suivre(t, (0, 0), (0.35, 6), (0.5, -8), (0.8, 8)))
    p.tendre("Right", [-0.12, -0.43 - 0.03 * onde(t, 0.2), 0.88 + 0.03 * onde(t, 0.2)], coude=(0.4, 0.4, -0.8), doigts=[0.1, -1, 0.12], paume=[0.15, 0, 1])
    p.tendre("Left", [0.10, -0.20, 0.72], coude=(0.8, 0.4, -0.5), doigts=[-0.6, -0.8, -0.1], paume=[-0.3, 0.8, -0.2])
    for cote, s in (("Left", 1), ("Right", -1)):
        p.poser_un_pied(cote, [s * 0.115, 0.365, 0.160], rx(78), [s * 0.15, -1, 0.02], 60)
    return p


# ---------- Travailler ----------

def marteler(t):
    """Il frappe devant lui, à hauteur de taille : le marteau monte, tombe, rebondit."""
    p = Pose()
    leve = float(suivre(t, (0, 0), (0.05, 0.12), (0.48, 1.0), (0.60, 1.0), (0.74, 0.0)))
    p.bassin = np.array([-0.010 - 0.012 * leve, 0.03, -0.045 + 0.012 * leve])
    p.pencher(20 - 9 * leve, tour=-12 * leve + 4, hanches=0.35)
    p.regarder(16 + 4 * leve, 6 * leve)
    p.tendre("Left", [0.13, -0.40, 0.90], coude=(0.8, 0.5, -0.4), doigts=[-0.55, -0.85, -0.15], paume=[-0.3, 0.1, -1])
    main = np.array([-0.10, -0.44, 0.98]) * (1 - leve) + np.array([-0.29, -0.10, 1.52]) * leve + [0, -0.10 * math.sin(math.pi * leve), 0]
    p.tendre("Right", main, coude=(0.8, 0.45, -0.35), doigts=np.array([0.35, -0.75, -0.55]) * (1 - leve) + np.array([0.15, -0.35, 0.9]) * leve, paume=[1, 0.35, 0.05])
    return p.planter(ecart=(0.05, 0.06), avance=(0.13, -0.12), ouvrir=(10, 26))


def scier(t):
    """Il tire et pousse une scie, les deux mains à la poignée."""
    p = Pose()
    a = 0.5 + 0.5 * onde(t)  # 1 : la scie est poussée
    p.bassin = np.array([0.0, 0.06 - 0.05 * a, -0.06])
    p.pencher(30 + 9 * a, tour=5 - 6 * a, hanches=0.45)
    p.regarder(-4, 0)
    main = np.array([-0.05, -0.36, 1.00]) * (1 - a) + np.array([-0.05, -0.66, 0.88]) * a
    p.tendre("Right", main, coude=(0.5, 0.8, 0.1), doigts=[0.25, -0.8, -0.6], paume=[1, 0, -0.1])
    p.tendre("Left", main + [0.085, 0.01, 0.05], coude=(0.6, 0.7, 0.0), doigts=[-0.35, -0.8, -0.5], paume=[-1, 0, -0.1])
    return p.planter(ecart=(0.05, 0.05), avance=(0.24, -0.16), ouvrir=(6, 24))


def puiser(t):
    """Il hisse un seau du puits, une main après l'autre sur la corde."""
    p = Pose()
    p.bassin = np.array([0.012 * onde(t), 0.02, -0.03])
    p.pencher(15 + 4 * onde(t, 0, 2), tour=5 * onde(t), hanches=0.4)
    p.regarder(20, 0)
    for cote, s, phase in (("Left", 1, 0.0), ("Right", -1, 0.5)):
        u = (t + phase) % 1.0
        # Elle tire de haut en bas, lâche, remonte devant l'autre.
        z = float(suivre(u, (0, 1.42), (0.55, 0.98), (0.60, 0.98), (0.96, 1.42)))
        devant = float(suivre(u, (0, 0), (0.55, 0), (0.78, 1), (0.99, 0)))
        p.tendre(cote, [s * (0.030 + 0.05 * devant), -0.42 - 0.05 * devant, z], coude=(0.8, 0.4, -0.6), doigts=[-s * 0.8, -0.55, 0.1], paume=[-s * 0.3, 0.3, -0.8])
    return p.planter(ecart=(0.05, 0.05), avance=(0.10, -0.08), ouvrir=(12, 18))


def enfourner(t):
    """De côté, l'épaule gauche devant, il pousse et retire une longue pelle qui passe à sa droite."""
    p = Pose()
    a = float(suivre(t, (0, 0), (0.12, 0), (0.36, 1), (0.50, 1), (0.74, 0)))
    p.bassin = np.array([0.02, 0.05 - 0.13 * a, -0.035 - 0.02 * a])
    p.tourner("Hips", rz(-26))
    p.pencher(9 + 15 * a, tour=-16 + 10 * a, hanches=0.3)
    p.regarder(3, 34 - 6 * a)
    axe = unite([0.0, -1.0, 0.02])
    p.manche = axe, np.array([0.0, 0.02, 1.0])
    avant = np.array([-0.20, -0.33 - 0.25 * a, 1.05 + 0.02 * a])
    p.saisir("Left", avant, axe, [-0.9, 0.0, 0.35], coude=(0.5, 0.2, -0.8))
    p.saisir("Right", avant - axe * 0.42, axe, [0.35, 0.0, -0.9], coude=(0.7, 0.8, 0.1))
    return p.planter(ecart=(0.03, 0.04), avance=(0.25, -0.15), ouvrir=(-6, 44))


def gratter(t):
    """Penché, il pousse un racloir devant lui et le ramène : une peau sur son chevalet, un linge sur la pierre."""
    p = Pose()
    a = float(suivre(t, (0, 0), (0.42, 1), (0.52, 1), (0.95, 0)))
    p.bassin = np.array([0.0, 0.10 - 0.05 * a, -0.075])
    p.pencher(42 + 10 * a, hanches=0.5)
    p.regarder(-12, 0)
    for cote, s in (("Left", 1), ("Right", -1)):
        p.tendre(cote, np.array([s * 0.15, -0.44, 0.90]) * (1 - a) + np.array([s * 0.14, -0.70, 0.70]) * a, coude=(0.8, 0.5, 0.1), doigts=[-s * 0.35, -0.75, -0.55], paume=[0, -0.4, -1])
    return p.planter(ecart=(0.06, 0.06), avance=(0.16, -0.14), ouvrir=(10, 20))


def balayer(t):
    """Il balaie devant lui, de droite à gauche, et ramène son balai en l'air."""
    p = Pose()
    a = float(suivre(t, (0, 0), (0.45, 1), (0.95, 0)))
    leve = 0.5 - 0.5 * math.cos(2 * math.pi * min(1, max(0, (t - 0.45) / 0.55)))
    p.bassin = np.array([0.02 * (2 * a - 1), 0.02, -0.03])
    p.pencher(15, tour=-16 + 28 * a, hanches=0.35)
    p.regarder(15, 8 - 12 * a)
    cap = math.radians(-36 + 70 * a)
    axe = unite([0.55 * math.sin(cap), -0.55 * math.cos(cap), -0.84])
    p.manche = axe, np.array([0.0, -0.84, 0.55])
    bas = np.array([-0.04 + 0.05 * a, -0.37, 0.93 + 0.07 * leve])
    p.saisir("Left", bas, -axe, [-0.9, -0.4, 0.0], coude=(0.8, 0.5, -0.4))
    p.saisir("Right", bas - axe * 0.40, -axe, [0.9, -0.4, 0.0], coude=(0.9, 0.3, -0.2))
    return p.planter(ecart=(0.04, 0.04), avance=(0.12, -0.10), ouvrir=(12, 18))


def piocher(t):
    """Il lève une houe au-dessus de son épaule et l'abat dans la terre, devant lui."""
    p = Pose()
    leve = float(suivre(t, (0, 0), (0.10, 0.0), (0.24, 0.12), (0.62, 1.0), (0.70, 1.0), (0.86, 0.0)))
    p.bassin = np.array([0.0, 0.05 + 0.03 * (1 - leve), -0.045 - 0.05 * (1 - leve)])
    p.pencher(33 - 27 * leve, tour=-6 - 10 * leve, hanches=0.5)
    p.regarder(6 + 2 * leve, 5 * leve)
    cap = math.radians(-54 + 156 * leve)
    axe = np.array([0.0, -math.cos(cap), math.sin(cap)])
    p.manche = axe, np.array([0.0, -math.sin(cap), -math.cos(cap)])
    droite = np.array([-0.04, -0.52, 0.62]) * (1 - leve) + np.array([-0.15, -0.20, 1.45]) * leve + np.array([-0.03, -0.16, 0.02]) * math.sin(math.pi * leve)
    p.saisir("Right", droite, axe, [1.0, 0.0, -0.2], coude=(0.8, 0.5, -0.4))
    p.saisir("Left", droite - axe * 0.38, axe, [-1.0, 0.0, -0.2], coude=(0.8, 0.4, -0.4))
    return p.planter(ecart=(0.06, 0.06), avance=(0.16, -0.13), ouvrir=(8, 24))


def filer(t):
    """La quenouille au bras gauche, elle tire le fil, et le fuseau tourne sous sa main."""
    p = Pose()
    p.bassin = np.array([0.014 * onde(t), 0.004, -0.012])
    p.pencher(3, tour=3 * onde(t, 0.2), hanches=0.1)
    p.regarder(17 + 3 * onde(t, 0.1), 5)
    _, tetes = p.monde()
    p.tendre("Left", [0.115, -0.265, 1.205 + 0.006 * onde(t, 0, 2)], coude=(0.6, 0.6, -0.7), doigts=[-0.6, -0.6, 0.45], paume=[-0.7, 0.4, 0.1])
    z = float(suivre(t, (0, 1.17), (0.62, 0.90), (0.72, 0.90), (0.95, 1.17)))
    p.tendre("Right", [-0.055, -0.31, z], coude=(0.7, 0.6, -0.4), doigts=[0.45, -0.7, -0.4], paume=[0.8, 0.3, 0])
    return p.planter(ecart=(0.01, 0.01), avance=(0.03, -0.02), ouvrir=(12, 14))


def maconner(t):
    """Il pose une pierre à hauteur de genou, l'ajuste, la cale de petits coups."""
    p = Pose()
    a = float(suivre(t, (0, 1), (0.30, 1), (0.48, 0), (0.62, 0), (0.84, 1)))  # 1 : penché sur la pierre
    coup = 0.05 * max(0.0, onde(t, 0.0, 9)) if t < 0.30 else 0.0
    p.bassin = np.array([0.0, 0.05 + 0.09 * a, -0.05 - 0.17 * a])
    p.pencher(14 + 42 * a, tour=-8 * (1 - a), hanches=0.5)
    p.regarder(4 - 14 * a, 8 * (1 - a))
    bas, haut = np.array([0.0, -0.50, 0.50]), np.array([0.0, -0.36, 0.98])
    ici = bas * a + haut * (1 - a)
    p.tendre("Left", ici + [0.14, 0, 0], coude=(0.8, 0.5, 0.1), doigts=[-0.3, -0.75, -0.55], paume=[-1, 0, -0.1])
    p.tendre("Right", ici + [-0.14, 0, coup], coude=(0.8, 0.5, 0.1), doigts=[0.3, -0.75, -0.55], paume=[1, 0, -0.1])
    return p.planter(ecart=(0.08, 0.08), avance=(0.12, -0.10), ouvrir=(16, 24))


# nom → (la pose au temps t, sa durée en secondes, ses images par seconde, la vitesse où il avance)
GESTES = {
    "debout": (debout, 6.0, 8, 0), "marche": (marche, C_MARCHE, 30, V_MARCHE), "course": (course, C_COURSE, 30, V_COURSE), "parler": (parler, 4.0, 12, 0),
    "panier": (panier, C_MARCHE, 30, V_MARCHE), "porter": (porter, C_CHARGE, 30, V_CHARGE), "seaux": (seaux, C_CHARGE, 30, V_CHARGE), "trainer": (trainer, C_TRAINE, 24, V_TRAINE),
    "vendre": (vendre, 7.0, 10, 0), "prier": (prier, 6.0, 8, 0), "assis": (assis, 8.0, 8, 0), "mendier": (mendier, 6.0, 8, 0),
    "marteler": (marteler, 1.25, 24, 0), "scier": (scier, 1.5, 20, 0), "puiser": (puiser, 1.6, 20, 0), "enfourner": (enfourner, 5.0, 12, 0),
    "gratter": (gratter, 1.7, 20, 0), "balayer": (balayer, 2.2, 16, 0), "filer": (filer, 3.5, 12, 0), "maconner": (maconner, 5.0, 14, 0),
    "piocher": (piocher, 2.0, 20, 0), "outil": (outil, C_MARCHE, 30, V_MARCHE), "mener": (mener_une_bete, C_MARCHE, 30, V_MARCHE),
}


def lire(nom):
    """Un geste tel qu'il s'applique : ses tours par image et par os, ses déplacements du bassin, sa cadence, sa vitesse ; ces deux
    longueurs en hauteurs de hanche."""
    pose, duree, cadence, vitesse = GESTES[nom]
    n = round(duree * cadence)
    poses = [pose(k / n) for k in range(n)]
    return np.array([p.tours for p in poses]), np.array([p.bassin / p.hanche for p in poses]), cadence, vitesse / REPOS["Hips"][2]


def poser(tetes, tours, deplace):
    """Le corps dont les os ont ces têtes, dans une pose : la rotation et la tête de chaque os."""
    reference = np.array([REPOS[o] for o in OS])
    r, p, monde = [None] * len(OS), [None] * len(OS), [None] * len(OS)
    for k, parent in enumerate(PARENT):
        # Un corps au repos n'a pas les bras exactement écartés comme la référence : chacun de ses os rattrape la différence.
        s = SUITE.get(OS[k])
        aligne = mener(tetes[RANG[s]] - tetes[k], reference[RANG[s]] - reference[k]) if s else np.eye(3)
        r[k] = tours[k] if parent < 0 else r[parent] @ tours[k]
        monde[k] = r[k] @ aligne
        p[k] = tetes[k] + deplace * tetes[0][2] if parent < 0 else p[parent] + monde[parent] @ (tetes[k] - tetes[parent])
    return monde, p


def paume(monde, places, cote, echelle):
    """Le creux d'une main (« Left », « Right »), par où passe un manche, dans une pose telle que `poser` la rend."""
    main, doigts = RANG[cote + "Hand"], unite(REPOS[cote + "Hand"] - REPOS[cote + "ForeArm"])
    return places[main] + monde[main] @ repere(doigts, [-1.0 if cote == "Left" else 1.0, 0, 0]) @ np.array([PAUME[0], PAUME[1], 0]) * echelle


def tenir(tetes, prise):
    """Où se tient un objet dans une main ou sur une épaule : l'os qui le porte, et la matrice (trois lignes) qui mène du repère de
    l'objet au corps au repos. `prise` le place à un instant de son geste ; l'os l'emmène pour tout le reste."""
    pose, *_ = GESTES[prise["geste"]]
    tetes, p = np.asarray(tetes), pose(prise["instant"])
    monde, places = poser(tetes, np.array(p.tours), p.bassin / p.hanche)
    k, echelle = RANG[prise["os"]], tetes[0][2] / REPOS["Hips"][2]

    def main(cote):
        return paume(monde, places, cote, echelle)
    ancre = {"paume": lambda: main("Left" if prise["os"].startswith("Left") else "Right"), "mains": lambda: (main("Left") + main("Right")) / 2,
             "epaule": lambda: places[RANG["RightArm"]], "avant-bras": lambda: places[RANG["LeftForeArm"]] * 0.45 + places[RANG["LeftHand"]] * 0.55}[prise["ancre"]]()
    axe, vers = (unite(prise["axe"]), np.asarray(prise["vers"], float)) if "axe" in prise else p.manche
    y = -unite(vers - axe * (vers @ axe))
    tour = np.column_stack([np.cross(y, axe), y, axe])
    ou = ancre + np.array(prise.get("decale", [0, 0, 0])) * echelle - axe * prise.get("glisse", 0.0)
    return k, np.column_stack([monde[k].T @ tour, tetes[k] + monde[k].T @ (ou - places[k])])


def cuire(tetes, repere):
    """Chaque geste posé sur les os d'un corps : pour chaque image et chaque os, les trois lignes de sa matrice, dans `repere` ; et où il
    tient sa main droite, en moyenne."""
    tetes = np.asarray(tetes)
    cuits = []
    for nom in GESTES:
        tours, bassin, cadence, vitesse = lire(nom)
        images = [poser(tetes, image, deplace) for image, deplace in zip(tours, bassin)]
        # Les pieds touchent le sol au plus bas du geste, quelle que soit la longueur des jambes.
        bas = min(min(p[RANG[o]][2] + (m[RANG[o]] @ [0, 0, -tetes[RANG[o]][2]])[2] for o in ("LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase")) for m, p in images)
        matrices = [[np.column_stack([repere @ m @ repere.T, repere @ (q - m @ t - np.array([0, 0, bas]))]) for m, q, t in zip(monde, p, tetes)] for monde, p in images]
        main = np.mean([paume(monde, p, "Right", tetes[0][2] / REPOS["Hips"][2]) for monde, p in images], axis=0) - [0, 0, bas]
        cuits.append({"nom": nom, "matrices": np.array(matrices).reshape(len(images), len(OS) * 3, 4), "cadence": cadence, "vitesse": vitesse, "main": repere @ main})
    return cuits
