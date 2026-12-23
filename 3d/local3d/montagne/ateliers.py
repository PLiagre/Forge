"""Le travail dehors : ce qui se pose devant un atelier, et ce que les gens tiennent en main ou portent sur l'épaule.

Un ouvrage d'atelier a le repère de `kit.py` : x le long du mur, y vers l'intérieur, z vers le haut, le mur en y = 0.

Un outil ou une charge a pour origine l'endroit où on le tient. z suit son manche, vers le bout qui travaille ; -y est le côté qui
travaille : la face d'un marteau, les dents d'une scie, le tranchant d'une houe, le dessus d'une pelle à four. `corps.json` dit
comment chaque main le prend.
"""

from __future__ import annotations

import math
import random

import details
import geometrie as g
from details import boule, etoffe, panier
from geometrie import v3


# ---------- Devant un atelier ----------

def enclume(F, n, graine):
    """L'enclume du forgeron, à une corne, sur sa bille cerclée."""
    k = (14, 8, 5)[n]
    g.tube(F, [(0, 0, -0.06), (0, 0, 0.55)], [0.265, 0.235], k, "rondins", graine=graine, couche_bout="bois_clair", bouts=(False, True))
    if n < 2:
        g.tube(F, [(0, 0, 0.45), (0, 0, 0.49)], [0.247, 0.245], k, "fer", bouts=(False, False))
        g.bloc(F, -0.13, 0.13, -0.075, 0.075, 0.55, 0.61, n, graine + 1, couche="fer", biseau=0.008, jeu=0.001)
        g.bloc(F, -0.075, 0.075, -0.045, 0.045, 0.61, 0.71, n, graine + 2, couche="fer", biseau=0.008, jeu=0.001, faces="agdf")
    g.bloc(F, -0.20, 0.17, -0.058, 0.058, 0.55 if n == 2 else 0.71, 0.81, n, graine + 3, couche="fer", biseau=0.007, jeu=0.001)
    g.tube(F, [(0.16, 0, 0.765), (0.27, 0, 0.772), (0.37, 0, 0.79)] if n == 0 else [(0.16, 0, 0.765), (0.37, 0, 0.79)], [0.044, 0.032, 0.006] if n == 0 else [0.044, 0.006], (8, 5, 3)[n], "fer", graine=graine, bouts=(False, True))


def chevalet_a_peaux(F, n, graine):
    """La poutre du tanneur : une bille ronde en pente, haute du côté où il se penche, une peau jetée dessus."""
    a, b = v3(-0.64, 0, 0.86), v3(0.66, 0, 0.10)
    g.tube(F, [a, b], [0.155, 0.17], (14, 8, 5)[n], "bois_clair", graine=graine, couche_bout="bois_clair")
    for s in (-1, 1):
        g.poutre(F, (-0.50, s * 0.30, -0.06), (-0.44, s * 0.07, 0.68), 0.07, 0.07, n, graine + 2 + s, dehors=(1, 0, 0), dos=True)
    # La peau pend des deux côtés, plus longue vers le bas.
    axe = lambda t: a * (1 - t) + b * t
    for s in (-1, 1):
        haut = lambda t: axe(t) + v3(0.09, 0, 0.158)
        flanc = lambda t: axe(t) + v3(0.02, s * 0.185, -0.03)
        bas = lambda t, l: axe(t) + v3(0.0, s * 0.215, -l)
        coins = [(flanc(0.03), flanc(0.60), haut(0.64), haut(0.0)), (bas(0.08, 0.32), bas(0.55, 0.26), flanc(0.60), flanc(0.03))]
        for k, c in enumerate(coins):
            etoffe(F, n, "cuir", c if s < 0 else (c[1], c[0], c[3], c[2]), plis=(4, 3), onde=0.012 if k else 0.0, graine=graine + k + s)


def chevre(F, n, graine):
    """Deux croix de bois portent une bille à scier, son bout vers la rue ; les billots tombés dessous."""
    from kit import _buche
    g.tube(F, [(0, -1.02, 0.80), (0.0, 0.0, 0.81)], [0.105, 0.115], (12, 7, 5)[n], "rondins", graine=graine, couche_bout="bois_clair")
    for y in (-0.74, -0.22):
        for s in (-1, 1):
            g.poutre(F, (s * 0.31, y + s * 0.025, -0.05), (-s * 0.17, y + s * 0.025, 0.98), 0.065, 0.055, n, graine + 3 + s + int(y * 10), dehors=(0, -1, 0), dos=True)
    if n < 2:
        tirage = random.Random(graine)
        for k in range(5 if n == 0 else 3):
            S = g.Forme()
            _buche(S, 0, 0, tirage.uniform(0.07, 0.1), -0.17, 0.17, n, graine + 10 + k)
            F.ajouter(S.tourner(tirage.uniform(0, 3.1), "z").deplacer(tirage.uniform(-0.3, 0.3), tirage.uniform(-0.85, -0.12), 0.07))


def billot_haut(F, n, graine):
    """Le billot où l'on fend le bois du four, une bûche dressée dessus, les éclats autour."""
    from kit import _buche
    g.tube(F, [(0, 0, -0.05), (0, 0, 0.66)], [0.245, 0.225], (14, 8, 5)[n], "rondins", graine=graine, couche_bout="bois_clair", bouts=(False, True))
    g.tube(F, [(0.02, 0.01, 0.66), (0.0, 0.0, 0.90)], [0.062, 0.058], (9, 6, 4)[n], "rondins", graine=graine + 1, couche_bout="bois_clair", bouts=(False, True))
    if n < 2:
        tirage = random.Random(graine)
        for k in range(9 if n == 0 else 5):
            S, t, r = g.Forme(), tirage.uniform(-0.4, 3.6), tirage.uniform(0.33, 0.5)
            _buche(S, 0, 0, tirage.uniform(0.05, 0.075), -0.17, 0.17, n, graine + 20 + k)
            F.ajouter(S.tourner(tirage.uniform(0, 3.1), "z").deplacer(r * math.cos(t), r * math.sin(t) * 0.7, 0.05 + 0.07 * (k % 3 == 2)))


# ---------- En main ----------

def _manche(F, n, z0, z1, r, graine, couche="bois_clair"):
    g.tube(F, [(0, 0, z0), (0, 0, z1)], [r, r * 0.92], (7, 5, 3)[n], couche, graine=graine)


def marteau(F, n, graine):
    _manche(F, n, -0.13, 0.27, 0.015, graine)
    g.bloc(F, -0.024, 0.024, -0.085, 0.060, 0.235, 0.29, n, graine, couche="fer", biseau=0.006, jeu=0.0)


def pince(F, n, graine):
    """Les tenailles, et le fer qu'elles sortent du feu."""
    for s in (-1, 1):
        g.tube(F, [(s * 0.020, 0, -0.20), (s * 0.006, 0, 0.16), (-s * 0.014, 0, 0.27), (-s * 0.006, 0, 0.36)] if n == 0 else [(s * 0.018, 0, -0.20), (-s * 0.006, 0, 0.36)], [0.008] * (4 if n == 0 else 2), (5, 4, 3)[n], "fer", graine=graine + s)
    boule(F, (0, 0, 0.42), (0.017, 0.013, 0.13), min(n, 1), "braise", graine)


def hache(F, n, graine):
    _manche(F, n, -0.16, 0.52, 0.017, graine)
    x = 0.014
    for s in (1, -1):  # ses deux joues se rejoignent au tranchant
        p = [(s * x, 0.035, 0.44), (s * x, 0.035, 0.51), (0.0, -0.135, 0.55), (0.0, -0.135, 0.40)]
        F.plaque(p if s > 0 else p[::-1], "fer", [(q[1], q[2]) for q in (p if s > 0 else p[::-1])], 0.5, 0.5)
    F.plaque([(-x, 0.035, 0.44), (-x, 0.035, 0.51), (x, 0.035, 0.51), (x, 0.035, 0.44)][::-1], "fer", [(0, 0), (0, 0.07), (0.03, 0.07), (0.03, 0)], 0.5)


def scie(F, n, graine):
    """Une lame large au bout de sa poignée, les dents vers le bas."""
    _manche(F, n, -0.10, 0.10, 0.018, graine)
    y0, y1, z0, z1 = -0.075, 0.045, 0.08, 0.86
    dents = 26 if n == 0 else 1
    bord = [v3(0, y0 * (1 - 0.35 * t / dents) + (0.012 if n == 0 and t % 2 else 0.0), z0 + (z1 - z0) * t / dents) for t in range(dents + 1)]
    for s in (1, -1):
        for a, b in zip(bord, bord[1:]):
            q = [a + (s * 0.0015, 0, 0), v3(s * 0.0015, y1, a[2]), v3(s * 0.0015, y1, b[2]), b + (s * 0.0015, 0, 0)]
            q = q if s < 0 else q[::-1]
            F.plaque(q, "fer", [(p[1], p[2]) for p in q], 0.8, 0.25)


def pelle_a_four(F, n, graine):
    """Une longue pelle de bois, une miche sur sa planche."""
    _manche(F, n, -0.95, 1.02, 0.017, graine)
    g.planche(F, (0, 0, 0.98), (0, 0, 1.40), 0.32, 0.018, n, graine + 1, dehors=(0, -1, 0), couche="bois_clair", dos=True)
    boule(F, (0, -0.055, 1.21), (0.14, 0.055, 0.14), n, "pain", graine)


def balai(F, n, graine):
    """Un balai de bouleau."""
    _manche(F, n, -0.42, 0.66, 0.015, graine)
    if n:
        g.tube(F, [(0, 0, 0.60), (0, 0, 1.06)], [0.035, 0.10], (6, 4)[n - 1], "rondins", graine=graine, bouts=(False, True))
        return
    tirage = random.Random(graine)
    for k in range(34):
        t, r = 2.4 * k, 0.034 * math.sqrt((k + 0.5) / 34)
        a = v3(r * math.cos(t), r * math.sin(t), 0.58)
        b = v3(3.0 * r * math.cos(t), 2.2 * r * math.sin(t), tirage.uniform(0.98, 1.10))
        g.tube(F, [a, a * 0.4 + b * 0.6 + (0, 0, 0), b], [0.006, 0.005, 0.002], 3, "rondins", graine=graine + k, bouts=(False, False))
    for z in (0.62, 0.68):
        g.tube(F, [(0, 0, z), (0, 0, z + 0.02)], [0.040, 0.041], 8, "toile", graine=graine, bouts=(False, False))


def quenouille(F, n, graine):
    """Le bâton chargé de laine que la fileuse serre sous son bras."""
    _manche(F, n, -0.42, 0.50, 0.009, graine)
    boule(F, (0, 0, 0.36), (0.062, 0.062, 0.15), n, "ecru", graine)


def fuseau(F, n, graine):
    """Le fil, et le fuseau qui tourne au bout."""
    if n < 2:
        g.tube(F, [(0, 0, 0), (0, 0, -0.36)], [0.0022, 0.0022], 3, "toile", graine=graine, bouts=(False, False))
    g.tube(F, [(0, 0, -0.35), (0, 0, -0.44), (0, 0, -0.58)], [0.003, 0.017, 0.003], (7, 4, 3)[n], "bois_clair", graine=graine)
    if n == 0:
        g.tube(F, [(0, 0, -0.52), (0, 0, -0.535)], [0.026, 0.026], 9, "bois_clair", graine=graine + 1)


def racloir(F, n, graine):
    """Une lame courbe entre deux poignées : on la pousse à deux mains. L'origine est sous la main droite, z va vers la gauche."""
    for z0, z1 in ((-0.07, 0.05), (0.23, 0.35)):
        g.tube(F, [(0, 0, z0), (0, 0, z1)], [0.015, 0.015], (6, 4, 3)[n], "bois_clair", graine=graine)
    pas = 6 if n == 0 else 2
    for s in (1, -1):
        for k in range(pas):
            z0, z1 = 0.04 + 0.20 * k / pas, 0.04 + 0.20 * (k + 1) / pas
            creux = lambda z: -0.012 * math.sin(math.pi * (z - 0.04) / 0.20)
            q = [(s * 0.002, creux(z0) + 0.022, z0), (s * 0.002, creux(z1) + 0.022, z1), (s * 0.001, creux(z1) - 0.030, z1), (s * 0.001, creux(z0) - 0.030, z0)]
            q = q if s > 0 else q[::-1]
            F.plaque(q, "fer", [(p[1], p[2]) for p in q], 0.85, 0.5)


def houe(F, n, graine):
    _manche(F, n, -0.62, 0.72, 0.017, graine)
    for s in (1, -1):
        q = [(-0.075, 0.0 + s * 0.004, 0.73), (0.075, 0.0 + s * 0.004, 0.73), (0.095, -0.24, 0.63 + s * 0.003), (-0.095, -0.24, 0.63 + s * 0.003)]
        q = q[::-1] if s > 0 else q
        F.plaque(q, "fer", [(p[0], p[1]) for p in q], 0.4, 0.5)
    if n < 2:
        g.tube(F, [(0, 0, 0.68), (0, 0, 0.75)], [0.024, 0.024], 6, "fer", graine=graine)


def ecuelle(F, n, graine):
    """Une écuelle de bois ; on la tient par-dessous."""
    k = (12, 7, 5)[n]
    g.tube(F, [(0, 0, 0), (0, 0, 0.022), (0, 0, 0.058)], [0.036, 0.066, 0.084], k, "bois_clair", graine=graine, bouts=(True, False))
    g.tube(F, [(0, 0, 0.058), (0, 0, 0.026), (0, 0, 0.012)], [0.077, 0.058, 0.030], k, "poutre", graine=graine, bouts=(False, True))


def miche(F, n, graine):
    boule(F, (0, 0, 0.055), (0.135, 0.125, 0.065), n, "pain", graine)


def pierre(F, n, graine):
    g.bloc(F, -0.14, 0.14, -0.10, 0.10, -0.085, 0.085, n, graine, biseau=0.016, jeu=0.008)


def seau_plein(F, n, graine):
    """Un seau d'eau."""
    from kit import seau
    seau(F, (0, 0, 0), n, graine)
    k = 12 if n == 0 else 8
    F.plaque([(0.134 * math.cos(2 * math.pi * i / k), 0.134 * math.sin(2 * math.pi * i / k), 0.255) for i in range(k)], "fer",
             [(0.1 * math.cos(2 * math.pi * i / k), 0.1 * math.sin(2 * math.pi * i / k)) for i in range(k)], 0.9, 0.0)


def panier_de_pain(F, n, graine):
    panier(F, n, graine, r=0.24, h=0.24)
    for k, (x, y, z) in enumerate(((-0.075, 0.0, 0.215), (0.085, 0.05, 0.22), (0.03, -0.09, 0.25))):
        boule(F, (x, y, z), (0.115, 0.095, 0.06), n, "pain", graine + k)


def corde(F, n, graine):
    """La corde du puits, tendue par ce qu'elle remonte."""
    g.tube(F, [(0, 0, -0.62), (0, 0, 0.62)], [0.011, 0.011], (6, 4, 3)[n], "toile", graine=graine, bouts=(False, False))


# ---------- Sur l'épaule ----------

def sac_porte(F, n, graine):
    """Un sac de grain couché sur l'épaule, qui retombe devant et derrière. L'origine est là où il porte ; -y est le dessus."""
    k = {0: 16, 1: 9, 2: 5}[n]
    z = [-0.41, -0.39, -0.33, -0.22, -0.08, 0.08, 0.22, 0.31, 0.36, 0.40, 0.46] if n == 0 else [-0.41, -0.33, -0.1, 0.12, 0.31, 0.38, 0.46] if n == 1 else [-0.40, 0.0, 0.40]
    r = [0.07, 0.125, 0.170, 0.182, 0.160, 0.158, 0.170, 0.130, 0.060, 0.050, 0.088] if n == 0 else [0.09, 0.170, 0.162, 0.165, 0.130, 0.052, 0.085] if n == 1 else [0.12, 0.17, 0.09]
    g.tube(F, [(0, -0.150 + 0.115 * min(1.0, abs(q) / 0.40) ** 2, q) for q in z], r, k, "toile", graine=graine, bouts=(True, True), usure=0.0)
    tirage = random.Random(graine)
    a, b = tirage.uniform(0, 6), tirage.uniform(0, 6)
    for i in range(len(z) * k):
        p, axe = F.points[i], -0.150 + 0.115 * min(1.0, abs(z[i // k]) / 0.40) ** 2
        t = math.atan2(p[1] - axe, p[0])
        pli = 1 + (0.06 * math.sin(2 * t + a) + 0.05 * math.sin(5 * t + b + p[2] * 9) if n == 0 else 0.0)
        # Il s'écrase là où il porte, et s'élargit.
        F.points[i] = v3(p[0] * 1.12 * pli, axe + (p[1] - axe) * (0.82 if p[1] > axe else 0.95) * pli, p[2])



def planches_portees(F, n, graine):
    for k in range(3):
        g.planche(F, (0.012 * (k % 2), 0.030 * k, -1.32 + 0.03 * k), (0.012 * (k % 2), 0.030 * k, 1.28 + 0.04 * k), 0.20, 0.027, n, graine + k, dehors=(0, 1, 0), couche="bois_clair", dos=True)


def fagot(F, n, graine):
    """Des branches liées de deux harts."""
    if n == 2:
        g.tube(F, [(0, 0, -0.60), (0, 0, 0.60)], [0.155, 0.150], 5, "rondins", graine=graine)
        return
    tirage = random.Random(graine)
    nombre = 26 if n == 0 else 9
    for k in range(nombre):
        t, r = 2.4 * k, 0.135 * math.sqrt((k + 0.4) / nombre)
        a, b = v3(r * math.cos(t), r * math.sin(t), -tirage.uniform(0.52, 0.66)), v3(r * 1.12 * math.cos(t + 0.2), r * 1.12 * math.sin(t + 0.2), tirage.uniform(0.50, 0.72))
        epais = (0.017 if n == 0 else 0.034) * tirage.uniform(0.7, 1.25)
        g.tube(F, [a, b], [epais, epais * 0.7], 5 if n == 0 else 4, "rondins", graine=graine + k, couche_bout="bois_clair")
    for z in (-0.30, 0.28):
        g.tube(F, [(0, 0, z), (0, 0, z + 0.024)], [0.163, 0.163], 11 if n == 0 else 7, "toile", graine=graine, bouts=(False, False))


def _roule(F, n, couleur, demi, r, graine, liens):
    """Une étoffe ou un cuir roulé, debout : son bord libre dépasse, ses liens le serrent, ses bouts montrent ses tours."""
    k, tirage = (18, 9, 5)[n], random.Random(graine)
    a, b = tirage.uniform(0, 6), tirage.uniform(0, 6)
    z = [-demi, demi] if n == 2 else sorted({-demi, demi, 0.0} | ({q + e for q in liens for e in (-0.05, 0.0, 0.05)} if n == 0 else set()))
    ombres = [0.66 + 0.20 * math.sin(5 * 2 * math.pi * i / k + b) + tirage.uniform(-0.10, 0.12) for i in range(k)]

    def rayon(i, q, part=1.0):
        t = 2 * math.pi * i / k
        serre = max([0.0] + [1 - abs(q - lien) / 0.05 for lien in liens]) if n == 0 else 0.0
        return part * r * (0.95 + 0.10 * i / k) * (1 + 0.055 * math.sin(2 * t + a + 2 * q) + 0.030 * math.sin(5 * t + b - 5 * q)) * (1 - 0.10 * serre)

    def point(i, q, part=1.0):
        t = 2 * math.pi * i / k
        return v3(rayon(i, q, part) * math.cos(t), rayon(i, q, part) * math.sin(t), q)

    tours = [[F.sommet(point(i, q)) for i in range(k + 1)] for q in z]
    for bas, haut, q0, q1 in zip(tours, tours[1:], z, z[1:]):
        v0, v1 = (q0 + demi) / (2 * demi), (q1 + demi) / (2 * demi)
        for i in range(k):
            F.face((bas[i + 1], bas[i], haut[i], haut[i + 1]), "couleurs", (details.case(couleur, (i + 1) / k, v0), details.case(couleur, i / k, v0), details.case(couleur, i / k, v1), details.case(couleur, (i + 1) / k, v1)), ombres[i], 0.0, True)
        F.plaque([point(0, q0), point(k, q0), point(k, q1), point(0, q1)], "couleurs", [details.case(couleur, 0, v0), details.case(couleur, 0.04, v0), details.case(couleur, 0.04, v1), details.case(couleur, 0, v1)], 0.35, 0.0)
    parts = (1.0, 0.8, 0.6, 0.4, 0.2) if n == 0 else (1.0,)
    for q, sens in ((z[0], 1), (z[-1], -1)):
        for m, part in enumerate(parts):
            dedans = parts[m + 1] if m + 1 < len(parts) else 0.0
            for i in range(k):
                coins = [point(i, q, part), point(i + 1, q, part)] + ([point(i + 1, q, dedans), point(i, q, dedans)] if dedans else [v3(0, 0, q)])
                F.plaque(coins[::sens], "couleurs", [details.case(couleur, 0.5 + c[0] / (2.4 * r), 0.5 + c[1] / (2.4 * r)) for c in coins][::sens], 0.18 if m % 2 else 0.85, 0.0)
    for q in liens if n < 2 else ():  # un lien épouse ce qu'il serre
        bas, haut = [[F.sommet(point(i % k, q, 1.12) + v3(0, 0, e)) for i in range(k + 1)] for e in (-0.014, 0.014)]
        for i in range(k):
            F.face((bas[i + 1], bas[i], haut[i], haut[i + 1]), "toile", ((0.05 * i + 0.05, 0), (0.05 * i, 0), (0.05 * i, 0.028), (0.05 * i + 0.05, 0.028)), 0.8, 0.0, True)


def drap_porte(F, n, graine, couleur="guede"):
    _roule(F, n, couleur, 0.52, 0.112, graine, (-0.28, 0.25))


def cuirs_portes(F, n, graine):
    """Des cuirs roulés, tenus d'une corde."""
    _roule(F, n, "cuir", 0.42, 0.12, graine, (0.02,))


def inscrire(inscrire_une):
    for nom, f in (("enclume", enclume), ("chevalet_a_peaux", chevalet_a_peaux), ("chevre", chevre), ("billot_haut", billot_haut)):
        inscrire_une(nom, "ateliers", 0, f)
    for nom, f in (("marteau", marteau), ("pince", pince), ("hache", hache), ("scie", scie), ("pelle_a_four", pelle_a_four), ("balai", balai), ("quenouille", quenouille), ("fuseau", fuseau),
                   ("racloir", racloir), ("houe", houe), ("ecuelle", ecuelle), ("miche", miche), ("pierre", pierre), ("seau_plein", seau_plein), ("panier_de_pain", panier_de_pain), ("corde", corde), ("sac_porte", sac_porte), ("planches_portees", planches_portees), ("fagot", fagot), ("cuirs_portes", cuirs_portes)):
        inscrire_une(nom, "ateliers", 0, f)
    for k, couleur in enumerate(("guede", "garance", "gaude")):
        inscrire_une(f"drap_porte_{k}", "ateliers", 0, drap_porte, couleur=couleur)
