"""Le mobilier des rues, par quartier : la foire, les métiers, les pauvres, les riches, les clercs, la rivière.

Même repère que `details.py` : ce qui s'adosse a son mur en y = 0 et avance vers -y ; le reste est posé autour de l'origine.
Ce qui touche terre descend sous z = 0 : le sol d'une rue penche. Une étoffe pend de ce qui la tient, le vent n'écarte que
son bord libre.
"""

from __future__ import annotations

import math
import random

import numpy as np

import details
import geometrie as g
from details import boule, case, etoffe, panier
from geometrie import Forme, v3


# ---------- Les formes communes ----------

# Où passent, en mètres depuis le bas, les joints des lames sur la photographie du bois clair.
JOINTS = (0.0645, 0.1641, 0.2695, 0.3750, 0.4785, 0.5762, 0.6797, 0.7891, 0.8887, 0.9941, 1.0938, 1.2012, 1.3008, 1.4102, 1.5254, 1.6387, 1.7500, 1.8457, 1.9531)


def _fil(F, debut):
    """Remet dans le sens de la longueur le fil du bois clair, ajouté depuis la face `debut` : sa photographie montre des lames
    couchées. Une perche ou une face de planche tient dans une seule lame, sans joint."""
    ids = [i for i in range(debut, len(F.faces)) if F.couches[i] == "bois_clair"]
    flancs = [i for i in ids if len(F.faces[i]) == 4]
    if not ids:
        return
    u0, u1 = min((q[0] for i in flancs for q in F.uvs[i]), default=0.0), max((q[0] for i in flancs for q in F.uvs[i]), default=1.0)
    q = int(abs(u0) * 977) % (len(JOINTS) - 1)
    rang, lame = JOINTS[q] + 0.008, JOINTS[q + 1] - JOINTS[q] - 0.016
    for i in ids:
        uv = F.uvs[i]
        a, b = min(q[0] for q in uv), max(q[0] for q in uv)
        c, d = min(q[1] for q in uv), max(q[1] for q in uv)
        if len(uv) != 4:  # un bout : la même lame, à l'échelle
            e = min(1.0, lame / max(b - a, d - c, 1e-6))
            F.uvs[i] = [((q[1] - c) * e + c, (q[0] - a) * e + rang) for q in uv]
            continue
        if u1 - u0 > 0.30:  # une planche : chaque face a sa lame
            debut_, large = a, b - a
        else:
            debut_, large = u0, u1 - u0
        e = min(1.0, lame / max(large, 1e-6))
        F.uvs[i] = [(q[1], (q[0] - debut_) * e + rang) for q in uv]


def _poutre(F, a, b, largeur, epaisseur, n=0, graine=0, **options):
    """Une pièce de bois du kit ; le bois clair y suit sa longueur."""
    debut = len(F.faces)
    g.poutre(F, a, b, largeur, epaisseur, n, graine, **options)
    if options.get("couche") == "bois_clair":
        _fil(F, debut)


def _tube(F, axe, rayons, cotes, couche, **options):
    """Un tube du kit ; le bois clair, sur ses flancs comme à ses bouts, y suit sa longueur. S'il revient à son départ, ses deux
    bouts se soudent."""
    debut, premier = len(F.faces), len(F.points)
    g.tube(F, axe, rayons, cotes, couche, **options)
    if len(axe) > 3 and math.dist(axe[0], axe[-1]) < 1e-6:
        dernier = premier + (len(axe) - 1) * cotes
        for i in range(cotes):
            p = (F.points[premier + i] + F.points[dernier + i]) / 2
            F.points[premier + i], F.points[dernier + i] = p, p.copy()
    if "bois_clair" in (couche, options.get("couche_bout")):
        _fil(F, debut)


def _pendue(a, b, fleche, k):
    """Les points d'une corde tendue de a à b, qui creuse de `fleche` en son milieu."""
    a, b = v3(*a), v3(*b)
    return [a * (1 - t) + b * t - v3(0, 0, 4 * fleche * t * (1 - t)) for t in (i / k for i in range(k + 1))]


def _corde(F, n, points, graine, r=0.012, teinte=0.3):
    _tube(F, points, [r] * len(points), (5, 4, 3)[n], "toile", graine=graine, bouts=(False, False), variation=teinte)


def _perche(F, n, points, r, graine, couche="rondins", bout=0.82):
    """Un bois rond, à peine tordu, plus mince vers son bout. De loin, il n'a plus que trois pans et file droit."""
    if n == 2:
        _tube(F, [points[0], points[-1]], [r * 1.15, r * bout * 1.15], 3, couche, graine=graine, bouts=(False, False))
        return
    k = len(points)
    _tube(F, points, [r * (1 - (1 - bout) * i / (k - 1)) for i in range(k)], (7, 5, 3)[n], couche, graine=graine, couche_bout="bois_clair")


def _courbee(a, b, graine, ecart=0.02):
    """L'axe d'une perche de a à b : en son milieu, elle s'écarte d'un rien."""
    tirage = random.Random(graine)
    a, b = v3(*a), v3(*b)
    return [a, (a + b) / 2 + v3(*(tirage.uniform(-ecart, ecart) for _ in range(3))), b]


def _lame(F, n, a, b, large, ep, graine, dehors=(0, 0, 1), couche="poutre", **options):
    """Une planche vue sur toutes ses faces."""
    debut = len(F.faces)
    g.planche(F, a, b, large, ep, n, graine, dehors=dehors, couche=couche, dos=True, **options)
    if couche == "bois_clair":
        _fil(F, debut)


def _ligature(F, ou, r, graine, axe="z", tours=3):
    """La corde qui tient deux bois : quelques tours serrés autour de l'axe donné."""
    T = Forme()
    for k in range(tours):
        z = 0.024 * (k - (tours - 1) / 2)
        _tube(T, [(r * math.cos(t), r * math.sin(t), z + 0.01 * math.sin(t + k)) for t in (math.pi * q / 3 for q in range(7))], [0.011] * 7, 4, "toile",
               graine=graine + k, bouts=(False, False), variation=0.35)
    if axe != "z":
        T.tourner(math.pi / 2, "y" if axe == "x" else "x")
    F.ajouter(T, ou)


def _alleger(anneaux, n):
    """Les anneaux d'une forme à un niveau de détail : tous, un sur deux, puis le pied, le plus large et le sommet."""
    if n == 0 or len(anneaux) < 4:
        return anneaux
    if n == 1:
        return anneaux[:-1:2] + [anneaux[-1]]
    large = max(range(1, len(anneaux) - 1), key=lambda i: anneaux[i][3] + anneaux[i][4])
    return [anneaux[0], anneaux[large], anneaux[-1]]


def _adoucir(anneaux):
    """Une courbe douce entre les anneaux d'une chair ou d'un drapé : un anneau de plus entre deux."""
    a = [np.asarray(q, float) for q in anneaux]
    sortie = []
    for i in range(len(a) - 1):
        avant, apres = a[max(0, i - 1)], a[min(len(a) - 1, i + 2)]
        sortie += [tuple(a[i]), tuple((9 * (a[i] + a[i + 1]) - avant - apres) / 16)]
    return sortie + [tuple(a[-1])]


def _empile(F, n, nom, anneaux, cotes=(12, 7, 5), graine=0, teinte=None, usure=0.05, bosse=0.0, fermes=(False, True), cote=0.0, tour=1.0, dessus=None, doux=False, rugueux=0.0, replis=0):
    """Une forme dressée faite d'anneaux couchés, du pied au sommet : (x, y, z, rayon en x, rayon en y). Un anneau peut redescendre
    dans le précédent : c'est le dedans d'un pot. `nom` est une case de la planche ou une matière du bâti ; `cote`, de 0 à 1, plisse
    sa surface ; `dessus` est la matière de ce qui la ferme en haut ; `doux` arrondit sa silhouette de près ;
    `rugueux`, en mètres, la casse en facettes ; `replis`, pair, fait faire à la case autant d'allers et retours autour d'un gros tas :
    le nombre de côtés en est un multiple, sinon la face où elle fait demi-tour la montre en bavures."""
    k, tirage = cotes[n], random.Random(graine)
    v = tirage.random() if teinte is None else teinte
    p1, p2, dep = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    anneaux = _adoucir(anneaux) if doux and n == 0 else _alleger(anneaux, n)
    peinte = nom in details.CASES
    parcours = [0.0]
    for a, b in zip(anneaux, anneaux[1:]):
        parcours.append(parcours[-1] + math.dist((a[2], a[3]), (b[2], b[3])) + 1e-6)
    large = 2 * math.pi * max(max(a[3], a[4]) for a in anneaux)
    ronds = []
    for x, y, z, rx, ry in anneaux:
        rond = []
        for i in range(k):
            t = dep * (cote == 0) + 2 * math.pi * i / k
            f = 1.0 if n == 2 else 1 + bosse * (math.sin(2 * t + p1 + z * 3) + 0.6 * math.sin(3 * t + p2 - z * 5)) + (0.09 * cote * (1 if i % 2 else -1) if n == 0 else 0.0)
            casse = v3(*(tirage.uniform(-rugueux, rugueux) for _ in range(3))) * min(1.0, rx * 3) if rugueux and n == 0 else 0.0
            rond.append(F.sommet(v3(x + rx * f * math.cos(t), y + ry * f * math.sin(t), z) + casse))
        ronds.append(rond)

    def lieu(i, q):
        u = 1 - abs(1 - replis * i / k % 2) if replis else tour * i / k % 1.0001
        return case(nom, u, parcours[q] / parcours[-1]) if peinte else (large * i / k + p1, parcours[q] + p2)
    for q in range(len(ronds) - 1):
        for i in range(k):
            j = (i + 1) % k
            F.face((ronds[q][i], ronds[q][j], ronds[q + 1][j], ronds[q + 1][i]), "couleurs" if peinte else nom, (lieu(i, q), lieu(i + 1, q), lieu(i + 1, q + 1), lieu(i, q + 1)), v, usure, not (rugueux and n == 0))
    for ferme, rond, sens, q in ((fermes[0], ronds[0], -1, 0), (fermes[1], ronds[-1], 1, -1)):
        if ferme and min(anneaux[q][3:]) > 1e-3:
            fond = dessus if dessus and q else nom
            r = anneaux[q][3]
            uv = [(math.cos(2 * math.pi * i / k), math.sin(2 * math.pi * i / k)) for i in range(k)]
            uv = [case(fond, 0.5 + 0.42 * a, 0.5 + 0.42 * b) for a, b in uv] if fond in details.CASES else [(a * r + p1, b * r + p2) for a, b in uv]
            F.plaque([F.points[i] for i in rond[::sens]], "couleurs" if fond in details.CASES else fond, uv[::sens], v, usure)
            if fond == "bois_clair":
                _fil(F, len(F.faces) - 1)
    return ronds


def _peau(F, n, nom, f, nu, nv, souple=None, graine=0, teinte=None, dessous=True, uv=None, plis=None, repete=1):
    """Une étoffe quelconque : `f(u, v)` donne son point, u d'un bord à l'autre, v du bas vers le haut ; elle regarde le côté d'où u va
    vers la droite. `nom` est une case de la planche ou une matière du bâti, dont `uv` donne alors la texture en mètres. `plis(u, v)`,
    de -1 à 1, éclaire ses crêtes et creuse ses plis. `repete` pose la case plusieurs fois d'un bord à l'autre ; `nu` en est un multiple."""
    grille = [[np.asarray(f(i / nu, j / nv), float) for i in range(nu + 1)] for j in range(nv + 1)]
    croises = [[np.cross(grille[j][min(i + 1, nu)] - grille[j][max(i - 1, 0)], grille[min(j + 1, nv)][i] - grille[max(j - 1, 0)][i]) for i in range(nu + 1)] for j in range(nv + 1)]
    moyenne = g.unitaire(sum(c for ligne in croises for c in ligne))
    normales = [[g.unitaire(c) if np.linalg.norm(c) > 1e-9 else moyenne for c in ligne] for ligne in croises]
    peinte = nom in details.CASES
    if peinte:
        lieu = (lambda u, v: case(nom, *uv(u, v))) if uv else (lambda u, v: case(nom, u, v))
    elif uv is None:
        long = sum(float(np.linalg.norm(grille[nv // 2][i + 1] - grille[nv // 2][i])) for i in range(nu))
        haut = sum(float(np.linalg.norm(grille[j + 1][nu // 2] - grille[j][nu // 2])) for j in range(nv))
        lieu = lambda u, v: (u * long, v * haut)
    else:
        lieu = uv
    v0 = random.Random(graine).uniform(0.45, 0.9) if teinte is None else teinte
    for sens in (1, -1) if dessous else (1,):
        ids = [[F.sommet(grille[j][i] + normales[j][i] * 0.0025 * sens) for i in range(nu + 1)] for j in range(nv + 1)]
        F.creux.update({ids[j][i]: 1.0 if plis is None else 0.78 + 0.22 * plis(i / nu, j / nv) * sens for i in range(nu + 1) for j in range(nv + 1)})
        for j in range(nv):
            for i in range(nu):
                quatre = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)) if sens > 0 else ((j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1))
                F.interieur = tuple(min(1.0, max(0.0, souple(k / nu, q / nv))) for q, k in quatre) if souple and peinte else 0.0
                bande = i * repete // nu
                F.face([ids[q][k] for q, k in quatre], "couleurs" if peinte else nom, [lieu(k * repete / nu - bande, q / nv) for q, k in quatre], v0, 0.0, True)
    F.interieur = 0.0
    return grille


def _cousue(F, n, nom, grille, u0, v0, du, dv, graine, tourne=0.0, teinte=None):
    """Une pièce cousue sur une étoffe : elle en épouse la grille, que rend `_peau`, à fleur de tissu."""
    nu, nv = len(grille[0]) - 1, len(grille) - 1

    def sur(u, v):
        a, b = min(max(u, 0), 1) * nu, min(max(v, 0), 1) * nv
        i, j = min(int(a), nu - 1), min(int(b), nv - 1)
        a, b = a - i, b - j
        return (grille[j][i] * (1 - a) + grille[j][i + 1] * a) * (1 - b) + (grille[j + 1][i] * (1 - a) + grille[j + 1][i + 1] * a) * b
    normale = g.unitaire(np.cross(sur(1, 0.5) - sur(0, 0.5), sur(0.5, 1) - sur(0.5, 0)))
    c, s = math.cos(tourne), math.sin(tourne)
    _peau(F, n, nom, lambda u, v: sur(u0 + du * ((u - 0.5) * c - (v - 0.5) * s), v0 + dv * ((u - 0.5) * s + (v - 0.5) * c)) + normale * 0.009, (3, 1, 1)[n], (3, 1, 1)[n], None, graine, teinte, dessous=False)


def _lambrequin(F, n, nom, a, b, h, dents, graine, dehors=(0, -1, 0), repete=1):
    """Le bord qui pend d'une toile, de a à b, découpé en dents rondes et plissé ; le vent le bat."""
    a, b, d = v3(*a), v3(*b), v3(*dehors)
    tirage = random.Random(graine)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    nu = (dents * 4, dents * 2, repete)[n]
    onde = lambda u: math.sin(2 * math.pi * dents * 0.5 * u + p1) * 0.7 + math.sin(2 * math.pi * dents * 0.83 * u + p2) * 0.3

    def f(u, v):
        long = h * (0.62 + 0.38 * abs(math.sin(math.pi * dents * u))) if n < 2 else h * 0.85
        return a * (1 - u) + b * u - v3(0, 0, long * (1 - v)) + d * (0.028 * onde(u) * (1 - v) * (n < 2) + 0.012 * (1 - v))
    _peau(F, n, nom, f, nu, (2, 1, 1)[n], lambda u, v: 0.38 * (1 - v), graine, plis=lambda u, v: onde(u) * (1 - v), uv=lambda u, v: (u, 0.1 + 0.2 * v), repete=repete)


def _toile_tendue(F, n, nom, bas_g, bas_d, haut_d, haut_g, creux, graine, mailles=(10, 6), vague=0.02, repete=1):
    """Un pan de toile entre quatre coins : son poids le creuse entre ses attaches, sa trame tire des plis vers elles."""
    a, b, c, d = v3(*bas_g), v3(*bas_d), v3(*haut_d), v3(*haut_g)
    tirage = random.Random(graine)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)

    def f(u, v):
        p = (a * (1 - u) + b * u) * (1 - v) + (d * (1 - u) + c * u) * v
        ride = vague * (math.sin(17 * u + p1 + 3 * v) * math.sin(math.pi * v) + 0.6 * math.sin(29 * u + p2 - 5 * v) * (1 - v) * v * 2) if n == 0 else 0.0
        return p - v3(0, 0, creux * (4 * u * (1 - u)) * (0.45 + 2.2 * v * (1 - v)) + ride)
    nu, nv = repete * max(1, (mailles[0] >> n) // repete), max(1, mailles[1] >> n)
    return _peau(F, n, nom, f, nu, nv, None, graine, plis=lambda u, v: math.sin(17 * u + p1 + 3 * v) * 0.5 * (n == 0) + 0.4, repete=repete)


def _table(F, n, graine, haut, l=2.5, y0=-0.55, y1=0.5, lames=5):
    """Des planches sur deux tréteaux ; `haut(y)` donne leur hauteur, pour une table qui penche vers l'acheteur."""
    tirage = random.Random(graine)
    m = lames if n < 2 else 1
    for k in range(m):
        y = y0 + (y1 - y0) * (k + 0.5) / m
        _lame(F, n, (-l / 2 + tirage.uniform(-0.05, 0.04), y, haut(y)), (l / 2 + tirage.uniform(-0.04, 0.05), y, haut(y)), (y1 - y0) / m - 0.008, 0.035, graine + k, (0, -0.1, 1))
    for x in (-l / 2 + 0.32, l / 2 - 0.32):
        for y, s in ((y0 + 0.19, -1), (y1 - 0.18, 1)):
            for k in ((-1, 1) if n < 2 else (0,)):
                _poutre(F, (x + k * 0.2, y + s * 0.06, -0.3), (x + k * 0.05, y, haut(y) - 0.02), 0.06, 0.06, min(n + 1, 2) if n else 0, graine + 10 + k + int(x * 3) + s, dos=True)
        if n < 2:
            _poutre(F, (x, y0 + 0.12, haut(y0 + 0.12) - 0.06), (x, y1 - 0.1, haut(y1 - 0.1) - 0.06), 0.08, 0.07, n, graine + 15 + int(x * 3), dehors=(0, 0, 1), dos=True)


# ---------- Les denrées et les hardes ----------

def _poisson(F, n, a, b, r, graine):
    """Un poisson de a (la tête) à b (la queue), couché sur le flanc ou pendu : un fuseau plat, le dos sombre, la queue fourchue."""
    a, b, tirage = v3(*a), v3(*b), random.Random(graine)
    d = b - a
    long = float(np.linalg.norm(d))
    d = d / long
    dos = g.unitaire(np.cross(d, v3(0, 0, 1)) if abs(d[2]) < 0.7 else v3(1, 0, 0) - d * d[0])
    flanc = np.cross(d, dos)
    k = (6, 4, 4)[n]
    profil = ((0.0, 0.18), (0.10, 0.72), (0.32, 1.0), (0.62, 0.68), (0.84, 0.2)) if n == 0 else ((0.0, 0.3), (0.35, 1.0), (0.84, 0.2))
    creux, teinte = tirage.uniform(-0.06, 0.06) * long, tirage.uniform(0.3, 1.0)
    anneaux = []
    for t, f in profil:
        c = a + d * (long * t) + dos * creux * math.sin(math.pi * t)
        anneaux.append([(F.sommet(c + dos * (math.cos(q) * r * f) + flanc * (math.sin(q) * r * f * 0.5)), t, 0.5 + 0.46 * math.cos(q)) for q in (2 * math.pi * i / k for i in range(k))])
    for p, q in zip(anneaux, anneaux[1:]):
        for i in range(k):
            j = (i + 1) % k
            quatre = (p[i], p[j], q[j], q[i])
            F.face([s[0] for s in quatre], "couleurs", [case("poisson", s[1], s[2]) for s in quatre], teinte, 0.1, True)
    F.face([s[0] for s in anneaux[0][::-1]], "couleurs", [case("poisson", 0.02, s[2]) for s in anneaux[0][::-1]], teinte * 0.6, 0.0, True)
    if n == 0 and r > 0.03:
        for s in (1, -1):  # l'œil et la fente de l'ouïe, sur ses deux flancs
            for t, haut_, l_, e_ in ((0.075, 0.30, 0.13, 0.13), (0.18, -0.05, 0.035, 0.46)):
                c = a + d * (long * t) + dos * (r * haut_) + flanc * (s * r * 0.5 * (0.52 if t < 0.1 else 0.97))
                p = [c - d * r * l_ - dos * r * e_, c + d * r * l_ - dos * r * e_, c + d * r * l_ + dos * r * e_, c - d * r * l_ + dos * r * e_]
                F.plaque(p[::-s], "couleurs", [case("charbon", x_, y_) for x_, y_ in ((0.4, 0.4), (0.5, 0.4), (0.5, 0.5), (0.4, 0.5))][::-s], 0.2, 0.0)
    pied, bout = a + d * (long * 0.82), a + d * long
    for s in (1, -1):
        coins = [pied + flanc * 0.003 * s, bout + dos * r * 0.85 + flanc * 0.004 * s, a + d * (long * 0.93) + flanc * 0.003 * s, bout - dos * r * 0.85 + flanc * 0.004 * s]
        F.plaque(coins[::-s], "couleurs", [case("poisson", 0.3, 0.7), case("poisson", 0.5, 1.0), case("poisson", 0.4, 0.8), case("poisson", 0.5, 1.0)][::-s], teinte * 0.7, 0.0)


def _fromage(F, n, ou, r, h, graine, part=1.0, cotes=(18, 9, 5)):
    """Une meule de fromage à plat ; `part` < 1 la montre entamée, sa pâte pâle dans la coupe."""
    x, y, z = ou
    tirage = random.Random(graine)
    k, teinte, dep = cotes[n], tirage.uniform(0.35, 1.0), tirage.uniform(3.6, 5.6)
    part = 1.0 if n == 2 else part
    k = max(3, round(k * part))
    angles = [dep + 2 * math.pi * part * i / k for i in range(k + (part < 1))]
    profil = ((0.93, 0.0, 0.0), (1.0, 0.22, 0.16), (1.0, 0.8, 0.3), (0.94, 1.0, 0.5)) if n == 0 else ((1.0, 0.0, 0.05), (1.0, 1.0, 0.35))
    rangs = [[F.sommet((x + r * f * math.cos(a), y + r * f * math.sin(a), z + h * q)) for a in angles] for f, q, _ in profil]
    m = len(angles)
    for (p, q, (_, _, v0), (_, _, v1)) in zip(rangs, rangs[1:], profil, profil[1:]):
        for i in range(m if part == 1 else m - 1):
            j = (i + 1) % m
            F.face((p[i], p[j], q[j], q[i]), "couleurs", (case("fromage", i / m, v0), case("fromage", (i + 1) / m, v0), case("fromage", (i + 1) / m, v1), case("fromage", i / m, v1)), teinte, 0.2, True)
    haut = [F.points[i] for i in rangs[-1]] + ([v3(x, y, z + h)] if part < 1 else [])
    F.plaque(haut, "couleurs", [case("fromage", 0.5 + (p[0] - x) * 0.4 / r, 0.75 + (p[1] - y) * 0.2 / r) for p in haut], teinte, 0.1)
    if part < 1:
        for a, s in ((angles[0], 1), (angles[-1], -1)):
            bord = v3(x + r * 0.97 * math.cos(a), y + r * 0.97 * math.sin(a), 0)
            coins = [v3(x, y, z), v3(bord[0], bord[1], z), v3(bord[0], bord[1], z + h), v3(x, y, z + h)]
            F.plaque(coins[::s], "couleurs", [case("ecru", 0.2, 0.5), case("ecru", 0.6, 0.5), case("ecru", 0.6, 0.7), case("ecru", 0.2, 0.7)][::s], 0.95, 0.0)


FORMES_DE_POT = {
    "jarre": ((0.60, 0.0), (0.92, 0.24), (1.0, 0.46), (0.86, 0.72), (0.50, 0.90), (0.58, 1.0)),
    "cruche": ((0.62, 0.0), (0.98, 0.26), (0.94, 0.48), (0.50, 0.74), (0.44, 0.90), (0.56, 1.0)),
    "ecuelle": ((0.42, 0.0), (0.72, 0.42), (1.0, 1.0)),
    "marmite": ((0.55, 0.0), (0.98, 0.34), (1.0, 0.62), (0.80, 0.86), (0.90, 1.0)),
}


def _pot(F, n, ou, r, h, forme, graine, nom="terre_cuite", cotes=(11, 7, 5), anse=True):
    """Une poterie tournée : son ventre, son col, son dedans noir ; une cruche a son anse."""
    x, y, z = ou
    tirage = random.Random(graine)
    teinte, dep = tirage.random(), tirage.uniform(0, 6.3)
    profil = FORMES_DE_POT[forme]
    if n == 1 and len(profil) > 4:
        profil = (profil[0], profil[2], profil[-2], profil[-1])
    elif n == 2:
        profil = ((0.62, 0.0), (1.0, 1.0)) if forme == "ecuelle" else ((0.90, 0.0), (0.64, 1.0))
    k = cotes[n]
    ronds = [[F.sommet((x + r * f * math.cos(dep + 2 * math.pi * i / k), y + r * f * math.sin(dep + 2 * math.pi * i / k), z + h * q)) for i in range(k)] for f, q in profil]
    for a in range(len(ronds) - 1):
        for i in range(k):
            j = (i + 1) % k
            F.face((ronds[a][i], ronds[a][j], ronds[a + 1][j], ronds[a + 1][i]), "couleurs", (case(nom, i / k, profil[a][1]), case(nom, (i + 1) / k, profil[a][1]), case(nom, (i + 1) / k, profil[a + 1][1]), case(nom, i / k, profil[a + 1][1])), teinte, 0.12, True)
    if n == 2:  # de loin, la gueule n'est qu'une tache sombre
        F.plaque([F.points[i] for i in ronds[-1]], "couleurs", [case(nom, 0.5 + 0.1 * math.cos(i), 0.85) for i in range(k)], teinte * 0.3)
    else:
        creux, serre = (-0.55 * h, 0.55) if forme == "ecuelle" else (-0.10 * h, 0.74)
        fond = [F.sommet(v3(x, y, 0) + (F.points[i] - v3(x, y, 0)) * (serre, serre, 1) + (0, 0, creux)) for i in ronds[-1]]
        for i in range(k):
            j = (i + 1) % k
            F.face((ronds[-1][i], ronds[-1][j], fond[j], fond[i]), "couleurs", (case(nom, i / k, 0.9), case(nom, (i + 1) / k, 0.9), case(nom, (i + 1) / k, 0.8), case(nom, i / k, 0.8)), teinte * 0.5, 0.0, True)
        F.face(fond, "couleurs", [case(nom, 0.5 + 0.1 * math.cos(i), 0.85) for i in range(k)], teinte * 0.3, 0.0, True)
    if forme == "cruche" and anse and n < 2:
        c, s = math.cos(dep), math.sin(dep)
        _tube(F, [(x + r * f * c, y + r * f * s, z + h * q) for f, q in ((0.48, 0.92), (0.95, 0.88), (1.08, 0.66), (0.84, 0.46))], [h * 0.035] * 4, 5 if n == 0 else 3, "couleurs", graine=graine, bouts=(False, False), variation=teinte)
        # La poignée est de la même terre : ses coins prennent un point de la case.
        for f in range(len(F.faces) - 3 * (5 if n == 0 else 3), len(F.faces)):
            F.uvs[f] = [case(nom, 0.3 + 0.1 * c_, 0.8) for c_ in range(len(F.faces[f]))]


def _volaille(F, n, ou, h, graine, nom="plume_blanche"):
    """Une volaille pendue par les pattes : le cou et la tête en bas, les ailes ouvertes par leur poids."""
    x, y, z = ou
    f, tirage = h / 0.5, random.Random(graine)
    T = Forme()
    _empile(T, n, nom, [(0.02, 0, -0.47 * f, 0.02, 0.02), (0.012, 0, -0.38 * f, 0.022, 0.022), (0.0, 0, -0.31 * f, 0.055, 0.05), (0.0, 0, -0.21 * f, 0.088, 0.075), (0.0, 0, -0.10 * f, 0.055, 0.05), (0.0, 0, -0.05 * f, 0.014, 0.014)], (10, 6, 4), graine, doux=True)
    if n < 2:
        for s in (-1, 1):  # les ailes
            _empile(T, 1, nom, [(s * 0.135, 0.0, -0.36 * f, 0.012, 0.01), (s * 0.12, 0.0, -0.27 * f, 0.04, 0.014), (s * 0.085, 0.0, -0.17 * f, 0.03, 0.014)], (6, 5, 4), graine + 5, 0.8)
            _tube(T, [(s * 0.018, 0, -0.07 * f), (s * 0.01, 0, 0.0)], [0.007, 0.006], 4, "bois_clair", graine=graine, bouts=(False, False), variation=0.9)
        boule(T, (0.026, 0, -0.49 * f), (0.026, 0.022, 0.03), n, nom, graine + 6)
        boule(T, (0.052, 0, -0.485 * f), (0.02, 0.008, 0.026), 2, "garance", graine + 7)
    F.ajouter(T.tourner(tirage.uniform(-0.7, 0.7)), (x, y, z))


def _sac_ouvert(F, n, ou, r, h, denree, graine):
    """Un sac dont on a roulé le bord : ce qu'il contient monte en dôme."""
    x, y, z = ou
    _empile(F, n, "toile", [(x, y, z, r * 0.86, r * 0.86), (x, y, z + h * 0.25, r * 1.04, r * 1.02), (x, y, z + h * 0.65, r * 0.98, r), (x, y, z + h * 0.93, r * 0.94, r * 0.95)], (12, 8, 5), graine, bosse=0.035, fermes=(False, False))
    if n < 2:
        k = 12 if n == 0 else 7
        _tube(F, [(x + r * 0.95 * math.cos(t), y + r * 0.95 * math.sin(t), z + h * (0.93 + 0.02 * math.sin(3 * t + graine))) for t in (2 * math.pi * q / k for q in range(k + 1))], [r * 0.12] * (k + 1), 5 if n == 0 else 3, "toile", graine=graine + 1, bouts=(False, False))
    _empile(F, n, denree, [(x, y, z + h * 0.88, r * 0.93, r * 0.93), (x, y, z + h * 1.02, r * 0.62, r * 0.62), (x + r * 0.06, y, z + h * 1.12, r * 0.22, r * 0.2)], (11, 6, 5), graine + 2, bosse=0.03)


def _cotte(F, n, nom, ou, l, h, graine, axe=(1, 0, 0), souple=0.5, manches=True, galon=None):
    """Une cotte pendue par les épaules sous le point `ou` : la taille serrée, le bas ample et plissé, de longues manches qui
    tombent, un galon au bas."""
    o, e, tirage = v3(*ou), g.unitaire(v3(*axe)), random.Random(graine)
    dehors = g.unitaire(np.cross(e, v3(0, 0, 1)))
    p1, p2, ample = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3), tirage.uniform(0.42, 0.62)
    onde = lambda u, v: (math.sin(20 * u + p1 + 2.5 * v) + 0.5 * math.sin(33 * u + p2)) * (1 - v) ** 0.7

    def corps(u, v):
        large = l * (1 + ample * (1 - v) ** 1.3 - 0.13 * math.exp(-((v - 0.58) / 0.15) ** 2))
        col = 0.075 * max(0.0, 1 - (2 * u - 1) ** 2 * 9) * max(0.0, (v - 0.8) / 0.2)
        return o + e * ((u - 0.5) * large) + dehors * (0.026 * onde(u, v) * (n < 2) + 0.05 * math.sin(math.pi * u) * (0.3 + v * (1 - v) * 2)) - (0, 0, h * (1 - v) + col + 0.02 * abs(2 * u - 1) * v)
    b = lambda v: souple * (1 - v) ** 1.2
    bas = 0.075 if galon and n == 0 else 0.0
    _peau(F, n, nom, lambda u, v: corps(u, bas + (1 - bas) * v), (8, 4, 1)[n], (6, 3, 1)[n], lambda u, v: b(bas + (1 - bas) * v), graine, plis=lambda u, v: onde(u, v) * 0.8)
    if bas:
        _peau(F, n, galon, lambda u, v: corps(u, bas * v), 8, 1, lambda u, v: b(bas * v), graine + 1)
    if n == 0:  # l'encolure bâille, sombre
        for s in (1, -1):
            c = o + dehors * (0.045 + 0.004 * s) - (0, 0, 0.01)
            p = [c + e * (l * 0.17 * math.cos(q)) - (0, 0, 0.07 * math.sin(q)) for q in (math.pi * i / 6 for i in range(7))]
            F.plaque(p[::-s], "couleurs", [case("charbon", 0.3 + 0.05 * i, 0.4) for i in range(7)], 0.15, 0.0)
    if manches and n < 2:
        for s in (-1, 1):
            a, long, ecart = o + e * (s * l * 0.47), h * tirage.uniform(0.52, 0.62), tirage.uniform(0.10, 0.24)

            def manche(u, v, s=s, a=a, long=long, ecart=ecart):
                large = 0.085 + 0.045 * v
                return a + e * (s * (ecart * long * (1 - v) + large * (u if s > 0 else 1 - u))) + dehors * (0.012 * math.sin(9 * u + 7 * v + p1) + 0.02) - (0, 0, long * (1 - v) + 0.05 * (u if s > 0 else 1 - u))
            _peau(F, n, nom, manche, (3, 1, 1)[n], (5, 2, 1)[n], lambda u, v: b(0.35 + 0.65 * v), graine + 3 + s, plis=lambda u, v: math.sin(9 * u + 7 * v + p1))


def _drap(F, n, nom, a, b, h, graine, souple=0.95, liteau=None, chute=0.03):
    """Un drap pendu de a à b, plissé par ses attaches ; `liteau` est la couleur d'une bande tissée près du bas."""
    a, b, tirage = v3(*a), v3(*b), random.Random(graine)
    long = float(np.linalg.norm(b - a))
    dehors = g.unitaire(np.cross(b - a, v3(0, 0, 1)))
    p1, p2, m = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3), max(3, round(long / 0.09))
    onde = lambda u, v: (math.sin(long * 19 * u + p1 + 1.6 * v) + 0.5 * math.sin(long * 31 * u + p2 - v)) * (0.35 + 0.65 * (1 - v))
    drap = lambda u, v: a * (1 - u) + b * u + dehors * (0.026 * onde(u, v) * (n < 2)) - (0, 0, h * (1 - v) * (1 - 0.03 * u) + chute * abs(math.sin(math.pi * u * max(1, round(long / 0.4)))) * v * (n < 2))
    bandes = ((0.0, 0.10, nom), (0.10, 0.17, liteau), (0.17, 1.0, nom)) if liteau and n == 0 else ((0.0, 1.0, nom),)
    for v0, v1, couleur in bandes:
        _peau(F, n, couleur, lambda u, v: drap(u, v0 + (v1 - v0) * v), (m, max(2, m // 2), 1)[n], (max(1, round(6 * (v1 - v0))), 2, 1)[n], lambda u, v: souple * (1 - v0 - (v1 - v0) * v) ** 1.2, graine, plis=lambda u, v: onde(u, v) * 0.7)


def _pile_de_draps(F, n, ou, l, p, couleurs, graine, ep=0.045):
    """Des draps pliés, empilés de travers ; leur pli rond est vers l'acheteur."""
    x, y, z = ou
    tirage = random.Random(graine)
    if n == 2:  # de loin, un seul bloc, de la couleur du drap du dessus
        h, nom = ep * len(couleurs), couleurs[-1]
        for coins in ([(-l / 2, -p / 2, 0), (l / 2, -p / 2, 0), (l / 2, -p / 2, h), (-l / 2, -p / 2, h)], [(l / 2, -p / 2, 0), (l / 2, p / 2, 0), (l / 2, p / 2, h), (l / 2, -p / 2, h)],
                      [(-l / 2, p / 2, 0), (-l / 2, -p / 2, 0), (-l / 2, -p / 2, h), (-l / 2, p / 2, h)], [(-l / 2, -p / 2, h), (l / 2, -p / 2, h), (l / 2, p / 2, h), (-l / 2, p / 2, h)]):
            F.plaque([(x + a, y + b, z + c) for a, b, c in coins], "couleurs", [case(nom, *q) for q in ((0.1, 0.3), (0.9, 0.3), (0.9, 0.7), (0.1, 0.7))], 0.6)
        return z + h
    for q, nom in enumerate(couleurs):
        e, a, f, dx, dy, teinte = ep * tirage.uniform(0.8, 1.2), tirage.uniform(-0.09, 0.09), tirage.uniform(0.9, 1.04), tirage.uniform(-0.02, 0.02), tirage.uniform(-0.015, 0.015), tirage.uniform(0.45, 1.0)
        T, ligne = Forme(), ((0.5, 0.0), (-0.44, 0.0), (-0.5, 0.3), (-0.5, 0.7), (-0.44, 1.0), (0.5, 1.0)) if n == 0 else ((0.5, 0.0), (-0.5, 0.0), (-0.5, 1.0), (0.5, 1.0))
        for (b0, c0), (b1, c1) in zip(ligne, ligne[1:]):
            T.plaque([(l * f / 2, p * b0, e * c0), (-l * f / 2, p * b0, e * c0), (-l * f / 2, p * b1, e * c1), (l * f / 2, p * b1, e * c1)][::-1], "couleurs",
                     [case(nom, 0.9, 0.5 + b0 * 0.6), case(nom, 0.1, 0.5 + b0 * 0.6), case(nom, 0.1, 0.5 + b1 * 0.6), case(nom, 0.9, 0.5 + b1 * 0.6)][::-1], teinte if c0 != c1 or c0 else teinte * 0.7)
        for s in (-1, 1):
            bord = [(s * l * f / 2, p * b, e * c) for b, c in ligne]
            T.plaque(bord[::-s], "couleurs", [case(nom, 0.5 + b * 0.5, 0.4 + 0.1 * c) for b, c in ligne][::-s], teinte * 0.55)
        F.ajouter(T.tourner(a), (x + dx, y + dy, z))
        z += e
    return z


def _petite_balance(F, n, ou, graine, h=0.42, l=0.36):
    """Une balance de comptoir pendue à sa potence : le fléau, deux plateaux et leurs chaînettes."""
    x, y, z = ou
    if n == 2:
        return
    g.bloc(F, x - 0.09, x + 0.09, y - 0.06, y + 0.06, z, z + 0.03, 1, graine, couche="poutre")
    _tube(F, [(x, y, z), (x, y, z + h)], [0.011, 0.008], 5, "fer")
    a, b = v3(x - l / 2, y - 0.01, z + h - 0.02), v3(x + l / 2, y - 0.01, z + h + 0.015)
    _tube(F, [a, (a + b) / 2 + (0, 0, 0.012), b], [0.005, 0.009, 0.005], 4, "fer")
    for c, bas in ((a, 0.24), (b, 0.25)):
        for t in range(3):
            q = 2 * math.pi * t / 3 + 0.4
            _tube(F, [c, c + (0.075 * math.cos(q), 0.075 * math.sin(q), -bas)], [0.0025] * 2, 3, "fer", bouts=(False, False))
        _empile(F, n, "fer", [(c[0], c[1], c[2] - bas - 0.02, 0.02, 0.02), (c[0], c[1], c[2] - bas, 0.08, 0.08)], (10, 6, 4), graine + 1, 0.9, 0.5, fermes=(True, True))


def _ballot(F, n, graine, l, p, h, nom="toile", cordes=2, teinte=None, carre=0.5, bout=7):
    """Un ballot cousu dans sa toile et cordé : un coussin carré que ses cordes étranglent. Il est posé en z = 0, sa longueur en x.
    `carre` : de 0,5, une caisse molle, à 1, un boudin ; `bout` : plus il est grand, plus ses extrémités sont droites."""
    tirage = random.Random(graine)
    a, b, v = tirage.uniform(0, 6), tirage.uniform(0, 6), tirage.random() if teinte is None else teinte
    liens = [(-0.5 + (q + 0.5) / cordes) * 1.35 for q in range(cordes)]
    arrondi = lambda c: math.copysign(abs(c) ** carre, c)
    mince = lambda t: max(0.0, 1 - abs(t) ** bout) ** 0.22 if cordes else max(0.0, 1 - abs(t) ** bout) ** 0.45

    def point(t, q, gonfle=1.0):
        if n == 2:  # de loin, un pavé ou un boudin droit, aux mesures de la pièce
            r = 1.13 if cordes else 1.0
            return v3(l / 2 * t, p / 2 * r * arrondi(math.cos(q)), h / 2 + h / 2 * r * arrondi(math.sin(q)))
        r = mince(t) * (1 - 0.075 * sum(math.exp(-((t - lien) / 0.09) ** 2) for lien in liens) * (n < 2)) * gonfle
        r *= 1 + (0.022 * math.sin(3 * q + a + 4 * t) + 0.02 * math.sin(5 * t + b + q)) * (n < 2)
        if not cordes and n == 0:  # l'étoffe fronce vers le col et vers le fond
            r *= 1 + 0.075 * abs(t) ** 2.5 * math.sin(7 * q + a) + 0.02 * math.sin(4 * q + 9 * t + b)
        return v3(l / 2 * t * (1 + 0.012 * math.sin(2 * q + b)), p / 2 * r * arrondi(math.cos(q)), h / 2 + h / 2 * r * arrondi(math.sin(q)))
    k = ((16, 8, 4) if cordes else (20, 8, 5))[n]
    ts = {0: [-1, -0.985, -0.93, -0.78, *sorted({-0.5, 0.0, 0.5} | {lien + e for lien in liens for e in (-0.09, 0.0, 0.09)}), 0.78, 0.93, 0.985, 1], 1: [-1, -0.93, *liens, 0.93, 1] if cordes else [-1, -0.88, -0.48, 0.48, 0.88, 1], 2: [-0.96, 0.96] if cordes else [-0.86, 0.86]}[n]
    ronds = [[F.sommet(point(t, 2 * math.pi * (i + 0.5) / k)) for i in range(k)] for t in ts]
    tour, peinte = 2 * (p + h), nom in details.CASES
    lieu = (lambda i, t: case(nom, i / k, (t + 1) / 2)) if peinte else (lambda i, t: (tour * i / k + a, l / 2 * t + b))
    for q in range(len(ronds) - 1):
        for i in range(k):
            j = (i + 1) % k
            F.face((ronds[q][i], ronds[q][j], ronds[q + 1][j], ronds[q + 1][i]), "couleurs" if peinte else nom, (lieu(i, ts[q]), lieu(i + 1, ts[q]), lieu(i + 1, ts[q + 1]), lieu(i, ts[q + 1])), v, 0.05, True)
    if n == 2:
        for rond, s in ((ronds[0], -1), (ronds[-1], 1)):
            F.plaque([F.points[i] for i in rond[::s]], "couleurs" if peinte else nom, [lieu(i, 0) if peinte else (i % 2 * p, i // 2 * h) for i in range(k)], v * 0.8)
        return
    m = 16 if n == 0 else 8
    for q, lien in enumerate(liens):
        _tube(F, [point(lien, 2 * math.pi * (i + 0.5) / m, 1.035) for i in range(m + 1)], [0.013] * (m + 1), 5 if n == 0 else 3, "toile", graine=graine + 5 + q, bouts=(False, False), variation=0.15)
    if n == 0 and cordes:
        dessus = [-0.97, -0.75, -0.3, 0.3, 0.75, 0.97]
        _tube(F, [point(t, math.pi / 2, 1.035) for t in dessus] + [v3(l / 2 + 0.012, 0, h * 0.5)] + [point(t, -math.pi / 2, 1.0) for t in dessus[::-1]] + [v3(-l / 2 - 0.012, 0, h * 0.5), point(-0.97, math.pi / 2, 1.035)], [0.013] * 15, 5, "toile", graine=graine + 9, bouts=(False, False), variation=0.15)


def _sac_couche(F, n, ou, l, p, h, cap, graine, penche=0.0):
    """Un sac plein couché : il s'étale, son col lié dépasse d'un bout."""
    T = Forme()
    _ballot(T, n, graine, l, p, h, "toile", 0, None, 0.72, 3.2)
    if n < 2:
        _empile(C := Forme(), n, "toile", [(0, 0, 0, 0.055, 0.05), (0, 0, 0.05, 0.03, 0.03), (0, 0, 0.12, 0.075, 0.05)], (9, 5, 4), graine + 1, bosse=0.1)
        T.ajouter(C.tourner(math.radians(84), "y"), (l / 2 - 0.035, 0, h * 0.46))
        if n == 0:
            _ligature(T, (l / 2 + 0.012, 0, h * 0.46), 0.036, graine + 2, "x", 2)
    F.ajouter(T.tourner(penche, "y").tourner(cap), ou)


def _roue_de_loin(F, centre, r, graine, e=0.09, cote=None):
    """Une roue vue de loin, d'axe x : sa jante à huit pans, par la bande et par le flanc du dehors, et deux rais en croix, à jour ;
    on n'en voit pas l'envers. `cote` est le sens de ce flanc ; sans lui, c'est celui où la roue se trouve."""
    c, k, large, v = v3(*centre), 8, 0.12, random.Random(graine).uniform(0.25, 0.4)
    s, pas = cote or (1 if c[0] > 0 else -1), 2 * r * math.sin(math.pi / 8)
    bord = lambda i, q, x: c + (x, math.cos(2 * math.pi * i / k) * q, math.sin(2 * math.pi * i / k) * q)
    for i in range(k):
        F.plaque([bord(i, r, -e / 2), bord(i + 1, r, -e / 2), bord(i + 1, r, e / 2), bord(i, r, e / 2)], "poutre", [(0, pas * i), (0, pas * (i + 1)), (e, pas * (i + 1)), (e, pas * i)], v)
        flanc, uv = [bord(i, r, s * e / 2), bord(i + 1, r, s * e / 2), bord(i + 1, r - large, s * e / 2), bord(i, r - large, s * e / 2)], [(0, pas * i), (0, pas * (i + 1)), (large, pas * (i + 1)), (large, pas * i)]
        F.plaque(flanc[::s], "poutre", uv[::s], v)
    for a in (0.5, 2.5):  # deux rais opposés font une planche d'un bord à l'autre
        d, f = bord(a, r - large / 2, 0) - c, bord(a + 2, 0.045, 0) - c
        F.plaque([c - d - f, c + d - f, c + d + f, c - d + f][::s], "poutre", [(0, 0), (0, 2 * r), (0.09, 2 * r), (0.09, 0)][::s], v)


def _caisse_roulante(F, n, graine):
    """La charrette du kit, sans sa charge ; de loin, elle ne garde que sa caisse, ses brancards et ses roues."""
    from kit import caisse_de_charrette
    if n < 2:
        caisse_de_charrette(F, n, graine)
        return
    zb, l, demi = 0.82, 2.3, 0.62
    tirage = random.Random(graine)

    def panneau(a, b, travers, normale):
        """Une planche sans chant, vue de ses deux côtés."""
        a, b, w, v = v3(*a), v3(*b), v3(*travers) / 2, tirage.uniform(0.3, 0.7)
        coins, lieu = [a - w, a + w, b + w, b - w], [(0, 0), (2 * np.linalg.norm(w), 0), (2 * np.linalg.norm(w), l), (0, l)]
        for s in (1, -1):
            F.plaque([p + v3(*normale) * 0.014 * s for p in coins[::s]], "poutre", lieu[::s], v)
    panneau((0, -l / 2, zb), (0, l / 2, zb), (2 * demi, 0, 0), (0, 0, 1))
    for s in (-1, 1):
        _poutre(F, (s * (demi - 0.08), l / 2 + 0.05, zb - 0.07), (s * (demi - 0.14), -l / 2 - 1.5, zb - 0.12), 0.09, 0.09, 2, graine + s, dehors=(0, 0, 1), dos=True)
        panneau((s * (demi + 0.07), -l / 2, zb + 0.40), (s * (demi + 0.07), l / 2, zb + 0.40), (0, 0, -0.46), (1, 0, 0))
        _roue_de_loin(F, (s * (demi + 0.24), 0.1, 0.62), 0.62, graine + 5 + s)


def _cercle(F, n, r0, r1, z0, z1, cotes, ep=0.007):
    """Un cercle de fer autour d'un fût : ses bords touchent le bois, on ne voit pas dessous."""
    profil = ((r0, z0), (r0 + ep, z0 + 0.002), (r1 + ep, z1 - 0.002), (r1, z1)) if n == 0 else ((r0 - 0.002, z0), ((r0 + r1) / 2 + ep * 1.3, (z0 + z1) / 2), (r1 - 0.002, z1))
    _tube(F, [(0, 0, z) for _, z in profil], [r for r, _ in profil], cotes, "fer", bouts=(False, False), variation=0.55)


def _fut(n, graine, r=0.36, h=0.92, cotes=(16, 8, 6)):
    """Un tonneau debout, fermé des deux bouts : les douelles dépassent des fonds, quatre cercles les serrent."""
    T, k = Forme(), cotes[n]
    ray = lambda t: r * (0.80 + 0.20 * math.sin(math.pi * t))
    douelles = {0: (0, 0.1, 0.26, 0.5, 0.74, 0.9, 1), 1: (0, 0.25, 0.75, 1), 2: (0, 0.5, 1)}[n]
    corps = [(0, 0, h * t, ray(t), ray(t)) for t in douelles]
    if n == 0:
        creux = r * 0.72
        corps = [(0, 0, h * 0.045, creux, creux), (0, 0, 0.0, creux, creux), *corps, (0, 0, h, creux, creux), (0, 0, h * 0.955, creux, creux)]
    v, anneaux = random.Random(graine).uniform(0.2, 0.7), []
    parcours = 0.0
    for q, (_, _, z, a, _) in enumerate(corps):
        parcours += math.dist(corps[q - 1][2:4], (z, a)) if q else 0.0
        anneaux.append(([F_ for F_ in (T.sommet((a * math.cos(2 * math.pi * i / k), a * math.sin(2 * math.pi * i / k), z)) for i in range(k))], parcours))
    tour = 2 * math.pi * r
    for (a, sa), (b, sb) in zip(anneaux, anneaux[1:]):
        for i in range(k):
            j = (i + 1) % k
            T.face((a[i], a[j], b[j], b[i]), "poutre", ((tour * i / k, sa), (tour * (i + 1) / k, sa), (tour * (i + 1) / k, sb), (tour * i / k, sb)), v, 0.12, True)
    for rond, s in ((anneaux[0][0], -1), (anneaux[-1][0], 1)):
        p = [T.points[i] for i in rond[::s]]
        T.plaque(p, "planches", [(q[0] + 0.3, q[1] + s) for q in p], 0.4)
    if n < 2:
        for t0, t1 in ((0.025, 0.075), (0.21, 0.26), (0.74, 0.79), (0.925, 0.975)):
            _cercle(T, n, ray(t0), ray(t1), h * t0, h * t1, k)
    return T


def _tonneau_couche(F, n, graine, ou, cap=0.0):
    """Un tonneau sur le flanc, d'axe x ; sa bonde regarde le ciel."""
    T = _fut(n, graine)
    if n == 0:
        boule(T, (-0.36, 0, 0.46), (0.02, 0.035, 0.035), 1, "drap_brun", graine)
    F.ajouter(T.deplacer(0, 0, -0.46).tourner(random.Random(graine).uniform(-0.5, 0.5)).tourner(math.pi / 2, "y").tourner(cap), ou)


def _rouleau(F, n, couleur, a, b, r, graine):
    """Une pièce de drap roulée sur elle-même : son bout montre l'enroulement."""
    k = (12, 7, 5)[n]
    a, b = v3(*a), v3(*b)
    d = g.unitaire(b - a)
    e1 = g.unitaire(np.cross(v3(0, 0, 1), d))
    e2 = np.cross(d, e1)
    teinte, long = random.Random(graine).uniform(0.6, 1), float(np.linalg.norm(b - a))
    tranche = lambda p, f: [p + (e1 * math.cos(2 * math.pi * i / k) + e2 * math.sin(2 * math.pi * i / k)) * r * f * (1 + 0.05 * math.sin(2 * math.pi * i / k + graine) * (n == 0)) for i in range(k)]
    ronds = [[F.sommet(p) for p in tranche(c, 1.0)] for c in (a, b)]
    for i in range(k):
        j = (i + 1) % k
        F.face((ronds[0][i], ronds[0][j], ronds[1][j], ronds[1][i]), "couleurs", (case(couleur, i / k, 0), case(couleur, (i + 1) / k, 0), case(couleur, (i + 1) / k, 1), case(couleur, i / k, 1)), teinte, 0.0, True)
    for c, s in ((a, -1), (b, 1)):
        rayons = (1.0, 0.62, 0.3) if n == 0 else (1.0,)
        for q, f in enumerate(rayons):  # trois spires, tour à tour claires et sombres, à peine en gradins
            p = [x + d * (s * 0.004 * q) for x in tranche(c, f)][::s]
            F.plaque(p, "couleurs", [case(couleur, 0.5 + 0.3 * math.cos(2 * math.pi * i / k), 0.5 + 0.3 * math.sin(2 * math.pi * i / k)) for i in range(k)], teinte * (0.62 if q % 2 == 0 else 0.35), 0.0)


def _seau(F, n, ou, graine, plein=False):
    """Un seau de douelles cerclé, vide ou plein d'eau, qu'on voit aussi du dedans ; `ou` est le milieu de son fond."""
    x, y, z = ou
    fond = 0.23 if plein else 0.04
    _empile(F, n, "poutre", [(x, y, z, 0.125, 0.125), (x, y, z + 0.30, 0.152, 0.152), (x, y, z + 0.30, 0.137, 0.137), (x, y, z + fond, 0.115 + 0.075 * fond, 0.115 + 0.075 * fond)] if n < 2 else [(x, y, z, 0.125, 0.125), (x, y, z + 0.30, 0.152, 0.152)], (13, 8, 5), graine,
            dessus="verre" if plein and n < 2 else "poutre")
    if n < 2:
        T = Forme()
        for z0 in (0.05, 0.22):
            _cercle(T, n, 0.125 + 0.09 * z0, 0.125 + 0.09 * (z0 + 0.028), z0, z0 + 0.028, (13, 8)[n], 0.007)
        F.ajouter(T, ou)
    if n == 0:
        penche = random.Random(graine).uniform(-0.9, 0.9)  # l'anse, retombée d'un côté ou de l'autre
        _tube(F, [(x + 0.152 * math.cos(q), y + 0.17 * math.sin(q) * math.sin(penche), z + 0.29 + 0.17 * math.sin(q) * math.cos(penche)) for q in (math.pi * i / 8 for i in range(9))], [0.007] * 9, 4, "fer", bouts=(False, False))


def _herbe(F, n, ou, r, h, graine, nom="feuille_vigne", brins=9):
    """Une touffe d'herbe folle : au milieu des brins droits, autour des brins qui ploient jusqu'à retomber. De loin, il n'en reste rien."""
    x, y, z = ou
    tirage = random.Random(graine)
    for k in range((brins, brins // 2, 0)[n]):
        t, penche = 2.4 * k + tirage.uniform(-0.5, 0.5), min(1.0, (k + 0.6) / brins) ** 0.7
        l, large = h * (1.15 - 0.45 * penche) * tirage.uniform(0.75, 1.1), r * tirage.uniform(0.09, 0.15) * (1 + 0.8 * n)
        d, e = v3(math.cos(t), math.sin(t), 0), v3(-math.sin(t), math.cos(t), 0)
        pied = v3(x, y, z) + d * r * tirage.uniform(0.05, 0.40) * penche
        coude = pied + d * r * 0.36 * penche + (0, 0, l * 0.62)
        bout = coude + d * r * 0.62 * penche + e * r * tirage.uniform(-0.15, 0.15) + (0, 0, l * (0.42 - 0.50 * penche))
        v, bombe = tirage.uniform(0.2, 1.0), g.unitaire(d * 0.8 - (0, 0, 0.3 * penche)) * 0.0008
        for s in (1, -1):
            for coins, uv in (([pied - e * large, pied + e * large, coude + e * large * 0.8, coude - e * large * 0.8], ((0.3, 0.1), (0.5, 0.1), (0.5, 0.5), (0.3, 0.5))), ([coude - e * large * 0.8, coude + e * large * 0.8, bout], ((0.3, 0.5), (0.5, 0.5), (0.4, 0.9)))):
                F.plaque([c + bombe * s for c in coins][::s], "couleurs", [case(nom, *q) for q in uv][::s], v * (1.0 if s > 0 else 0.7), 0.1)


def _facette(F, coins, dehors, nom, uv=None, teinte=0.6, usure=0.2):
    """Une petite face, tournée du côté `dehors` quel que soit l'ordre de ses coins. `nom` est une case ou une matière."""
    p = np.array([np.asarray(c, float) for c in coins])
    if float(np.cross(p, np.roll(p, -1, 0)).sum(0) @ v3(*dehors)) < 0:
        p, uv = p[::-1], uv[::-1] if uv else None
    if uv is None:
        axe = int(np.argmax(np.abs(v3(*dehors))))
        uv = [tuple(q[k] for k in range(3) if k != axe) for q in p]
        if nom in details.CASES:
            a, b = min(q[0] for q in uv), min(q[1] for q in uv)
            uv = [(0.3 + min(0.6, q[0] - a), 0.3 + min(0.6, q[1] - b)) for q in uv]
    peinte = nom in details.CASES
    F.plaque(list(p), "couleurs" if peinte else nom, [case(nom, *q) if peinte else q for q in uv], teinte, usure)


def _dresser(T, normale, tourne=0.0):
    """Couche une pièce sur un plan : son z suit la normale donnée, après un tour de `tourne` sur elle-même."""
    e3 = g.unitaire(v3(*normale))
    e1 = g.unitaire(np.cross(v3(0, 1, 0) if abs(e3[1]) < 0.9 else v3(0, 0, 1), e3))
    e2 = np.cross(e3, e1)
    T.tourner(tourne)
    T.points = [e1 * p[0] + e2 * p[1] + e3 * p[2] for p in T.points]
    return T


# ---------- Ce qui couvre ----------

def _tourne(liste, sens):
    """Le même tour, dans l'autre sens si `sens` est négatif, mais parti du même coin : les deux côtés d'une maille gauche se plient
    alors sur la même diagonale, et l'un ne traverse pas l'autre."""
    return list(liste) if sens > 0 else [liste[0], *liste[:0:-1]]


def _noir(k):
    """Le noir d'un intérieur, pour une face à k coins : un point sombre de la case du charbon, sans ses morceaux."""
    return [case("charbon", 0.52 + 0.015 * math.cos(2 * math.pi * q / k), 0.30 + 0.015 * math.sin(2 * math.pi * q / k)) for q in range(k)]


def _entre(a, b, t):
    return a * (1 - t) + b * t


def _pan_de_bardeaux(F, n, bas_g, bas_d, haut_d, haut_g, graine, dessous=True):
    """Un pan de toit entre quatre coins, vus du dehors : des bardeaux de largeurs inégales, chacun soulevé à sa façon, sur un fond
    sombre ; ses rives sont fermées."""
    from kit import rangs
    a, b, c, d = v3(*bas_g), v3(*bas_d), v3(*haut_d), v3(*haut_g)
    nn, tirage = g.unitaire(np.cross(b - a, d - a)), random.Random(graine)
    long = float(np.linalg.norm((c + d) / 2 - (a + b) / 2))
    suite, dv = rangs("bardeaux", long) if n < 2 else ([0, long], 0)
    ep, u0 = 0.034, tirage.uniform(0, 3)
    for k in range(len(suite) - 1):
        t0, t1 = suite[k] / long, min(1.0, suite[k + 1] / long)
        g0, d0, g1, d1 = _entre(a, d, t0), _entre(b, c, t0), _entre(a, d, t1), _entre(b, c, t1)
        large, x = float(np.linalg.norm(d0 - g0)), 0.0
        pied = 0.0 if k == 0 else ep * 0.35
        while x < 1 - 1e-6:
            pas = tirage.uniform(0.12, 0.24) / large if n == 0 else 1.0
            fin = 1.0 if 1 - x - pas < 0.07 / large else x + pas
            leve = ep * (tirage.uniform(0.75, 1.45) if n == 0 else 1.0)
            v, sort = tirage.random() if n == 0 else 0.5, tirage.uniform(-0.018, 0.018) if n == 0 else 0.0
            glisse = (a - d) / long * sort
            p, q, r, s = _entre(g0, d0, x) + glisse, _entre(g0, d0, fin) + glisse, _entre(g1, d1, fin), _entre(g1, d1, x)
            uv = lambda e, w: (u0 + e * large, suite[k] * (1 - w) + suite[k + 1] * w + dv)
            F.plaque([p + nn * leve, q + nn * leve, r + nn * ep * 0.35, s + nn * ep * 0.35], "bardeaux", [uv(x, 0), uv(fin, 0), uv(fin, 1), uv(x, 1)], v)
            F.plaque([p + nn * pied, q + nn * pied, q + nn * leve, p + nn * leve], "bardeaux", [uv(x, 0), uv(fin, 0), uv(fin, 0.12), uv(x, 0.12)], v * 0.4)
            if n < 2:  # les tranches, aux deux rives
                for e, m, o, sens in ((x, p, s, -1), (fin, q, r, 1)):
                    if e in (0.0, 1.0):
                        coins = [m, o, o + nn * ep * 0.35, m + nn * leve]
                        F.plaque(coins[::sens], "bardeaux", [(0, 0), (0.18, 0), (0.18, 0.02), (0, 0.03)][::sens], v * 0.4)
            x = fin
    if n < 2:
        F.plaque([p + nn * ep * 0.2 for p in (a, b, c, d)], "bardeaux", [(0, 0), (1, 0), (1, 1), (0, 1)], 0.0)
    if dessous:
        l = float(np.linalg.norm(b - a))
        F.plaque([b, a, d, c], "planches", [(0, l), (0, 0), (long, 0), (long, l)], 0.2)


def _pan_de_chaume(F, n, bas_g, bas_d, haut_d, haut_g, graine, ep=0.13, nom="chaume", faite=False):
    """Un pan de chaume entre quatre coins, vus du dehors : une paille épaisse, bosselée, dont le bas s'effiloche ; `faite` ferme aussi
    sa tranche du haut. Rend le point de son dessus en (u, v), et sa normale, pour ce qu'on y pose."""
    a, b, c, d = v3(*bas_g), v3(*bas_d), v3(*haut_d), v3(*haut_g)
    nn, tirage = g.unitaire(np.cross(b - a, d - a)), random.Random(graine)
    large, long = float(np.linalg.norm(b - a)), float(np.linalg.norm((c + d) / 2 - (a + b) / 2))
    p1, p2, p3 = (tirage.uniform(0, 6.3) for _ in range(3))
    nu, nv = {0: (max(4, round(large / 0.17)), max(3, round(long / 0.26))), 1: (max(2, round(large / 0.55)), max(1, round(long / 0.8))), 2: (1, 1)}[n]
    effile = [tirage.uniform(-0.07, 0.10) * (n == 0) for _ in range(nu + 1)]
    v0 = tirage.uniform(0.3, 0.8)

    def point(i, j, haut):
        u, v = i / nu, j / nv
        p = _entre(_entre(a, b, u), _entre(d, c, u), v)
        bosse = (0.030 * math.sin(9 * u + p1 + 4 * v) + 0.022 * math.sin(15 * u + p2 - 7 * v) + 0.02 * math.sin(13 * v + p3)) * (n < 2)
        pied = (a - d) / long * effile[i] if j == 0 else v3(0, 0, 0)
        return p + pied + nn * ((ep + bosse) * (0.72 if j == 0 and haut else 1.0) if haut else 0.0)
    dessus = [[F.sommet(point(i, j, True)) for i in range(nu + 1)] for j in range(nv + 1)]
    for j in range(nv):
        for i in range(nu):
            F.face((dessus[j][i], dessus[j][i + 1], dessus[j + 1][i + 1], dessus[j + 1][i]), nom, [(large * x / nu + p1, long * y / nv + p2) for x, y in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))], v0, 0.1, True)
    for i in range(nu):  # la tranche du bas, puis l'envers
        F.plaque([point(i, 0, False), point(i + 1, 0, False), point(i + 1, 0, True), point(i, 0, True)], nom, [(large * i / nu, 0), (large * (i + 1) / nu, 0), (large * (i + 1) / nu, ep), (large * i / nu, ep)], v0 * 0.35, 0.3)
        F.plaque([point(i + 1, 0, False), point(i, 0, False), point(i, nv, False), point(i + 1, nv, False)], nom, [(large * (i + 1) / nu, 0), (large * i / nu, 0), (large * i / nu, long), (large * (i + 1) / nu, long)], v0 * 0.25)
        if faite:
            F.plaque([point(i, nv, True), point(i + 1, nv, True), point(i + 1, nv, False), point(i, nv, False)], nom, [(large * i / nu, 0), (large * (i + 1) / nu, 0), (large * (i + 1) / nu, ep), (large * i / nu, ep)], v0 * 0.5, 0.3)
    for i, s in ((0, -1), (nu, 1)):
        for j in range(nv):
            coins = [point(i, j, False), point(i, j + 1, False), point(i, j + 1, True), point(i, j, True)]
            F.plaque(coins[::s], nom, [(long * j / nv, 0), (long * (j + 1) / nv, 0), (long * (j + 1) / nv, ep), (long * j / nv, ep)][::s], v0 * 0.4, 0.3)

    def sur(u, v, leve=0.0):
        """Le point du dessus de la paille, u le long de l'égout, v vers le faîte, relevé de `leve`."""
        i, j = min(int(u * nu), nu - 1), min(int(v * nv), nv - 1)
        x, y = u * nu - i, v * nv - j
        p = [[F.points[dessus[j + q][i + k]] for k in (0, 1)] for q in (0, 1)]
        return _entre(_entre(p[0][0], p[0][1], x), _entre(p[1][0], p[1][1], x), y) + nn * leve
    return sur, nn


def _caillou(F, c, r, nom, graine, plat=0.75, long=1.0):
    """Un éclat irrégulier, posé : charbon, gravats, motte, trognon. Cinq pans inégaux et un dessus de travers ; `nom` est une case de
    la planche ou une matière du bâti ; on n'en voit pas le dessous."""
    c, tirage, k = v3(*c), random.Random(graine), 5
    a = tirage.uniform(0, 6.28)
    e1, e2 = v3(math.cos(a), math.sin(a), tirage.uniform(-0.2, 0.2)) * r * long, v3(-math.sin(a), math.cos(a), tirage.uniform(-0.2, 0.2)) * r * tirage.uniform(0.65, 1.0)
    e3 = v3(tirage.uniform(-0.3, 0.3), tirage.uniform(-0.3, 0.3), 1.0) * r * plat
    tours, vrille = [2 * math.pi * (i + tirage.uniform(-0.28, 0.28)) / k for i in range(k)], tirage.uniform(-0.4, 0.4)
    autour = lambda t, f, h: c + (e1 * math.cos(t) + e2 * math.sin(t)) * f + e3 * h
    pied = [autour(t, tirage.uniform(0.85, 1.25), -tirage.uniform(0.7, 1.1)) for t in tours]
    tete = [autour(t + vrille, tirage.uniform(0.40, 0.85), tirage.uniform(0.45, 1.15)) for t in tours]
    v, peinte = tirage.random(), nom in details.CASES
    lieu = lambda x, y: case(nom, x, y) if peinte else (x * r * 8, y * r * 8)
    for i in range(k):
        j, u, w = (i + 1) % k, tirage.uniform(0.1, 0.6), tirage.uniform(0.1, 0.6)
        F.plaque([pied[i], pied[j], tete[j], tete[i]], "couleurs" if peinte else nom, [lieu(u, w), lieu(u + 0.25, w), lieu(u + 0.2, w + 0.22), lieu(u + 0.05, w + 0.22)], v * tirage.uniform(0.55, 0.8), 0.25)
    F.plaque(tete, "couleurs" if peinte else nom, [lieu(0.4 + 0.13 * math.cos(t), 0.4 + 0.13 * math.sin(t)) for t in tours], v, 0.25)


def _relief(F, debut=0):
    """Le dessus d'un tas tel qu'il est dessiné, de sa face `debut` à la dernière : une fonction qui rend le point de sa surface
    au-dessus de (x, y), relevé de `leve`, jamais sous le sol ; un point à côté du tas est ramené sur lui."""
    coins = np.array([[F.points[f[0]], F.points[f[i]], F.points[f[i + 1]]] for f in F.faces[debut:] for i in range(1, len(f) - 1)])
    a, b, c = coins[:, 0], coins[:, 1] - coins[:, 0], coins[:, 2] - coins[:, 0]
    aire = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]
    a, b, c, aire = (q[aire > 1e-9] for q in (a, b, c, aire))

    def sur(x, y, leve=0.0):
        for _ in range(60):
            px, py = x - a[:, 0], y - a[:, 1]
            s, q = (px * c[:, 1] - py * c[:, 0]) / aire, (b[:, 0] * py - b[:, 1] * px) / aire
            dans = (s > -1e-6) & (q > -1e-6) & (s + q < 1 + 1e-6)
            if dans.any():
                return v3(x, y, max(0.0, float((a[:, 2] + s * b[:, 2] + q * c[:, 2])[dans].max())) + leve)
            x, y = 0.96 * x, 0.96 * y
        return v3(x, y, leve)
    return sur


def _cuve(F, n, r, bord, niveau, liquide, graine, teinte=0.5, cotes=(26, 12, 7), bas=-0.30, evase=1.03, ep=0.055, cercles=(0.18, 0.80)):
    """Une cuve de douelles, ouverte, pleine jusqu'à `niveau` : ses douelles inégales, ses cercles, son dedans mouillé."""
    k, tirage = cotes[n], random.Random(graine)
    ray = lambda z: r * (1 / evase + (1 - 1 / evase) * (z - bas) / (bord - bas))
    sommet = [bord + (tirage.uniform(-0.014, 0.014) if n == 0 else 0.0) for _ in range(k)]
    tour, v = 2 * math.pi * r, tirage.uniform(0.2, 0.6)
    angle = lambda i: 2 * math.pi * i / k
    for i in range(k):
        a0, a1, z1 = angle(i), angle(i + 1), sommet[i]
        teint = v if n else min(1.0, max(0.0, v + tirage.uniform(-0.25, 0.25)))
        P = lambda a, q, z: (q * math.cos(a), q * math.sin(a), z)
        quatre = [P(a0, ray(bas), bas), P(a1, ray(bas), bas), P(a1, ray(z1), z1), P(a0, ray(z1), z1)]
        F.plaque(quatre, "poutre", [(tour * i / k, 0), (tour * (i + 1) / k, 0), (tour * (i + 1) / k, z1 - bas), (tour * i / k, z1 - bas)], teint, 0.12, n > 0)
        F.plaque([P(a0, ray(z1), z1), P(a1, ray(z1), z1), P(a1, ray(z1) - ep, z1), P(a0, ray(z1) - ep, z1)], "poutre", [(tour * i / k, 0), (tour * (i + 1) / k, 0), (tour * (i + 1) / k, ep), (tour * i / k, ep)], teint, 0.7)
        F.plaque([P(a1, ray(z1) - ep, niveau - 0.02), P(a0, ray(z1) - ep, niveau - 0.02), P(a0, ray(z1) - ep, z1), P(a1, ray(z1) - ep, z1)], "poutre", [(tour * (i + 1) / k, 0), (tour * i / k, 0), (tour * i / k, z1 - niveau), (tour * (i + 1) / k, z1 - niveau)], teint * 0.3)
    if n == 0:
        for i in range(k):  # là où une douelle dépasse sa voisine, on voit sa joue
            a1, z0, z1 = angle(i + 1), sommet[i], sommet[(i + 1) % k]
            coins = [(q * math.cos(a1), q * math.sin(a1), z) for q, z in ((ray(z0), min(z0, z1)), (ray(z0) - ep, min(z0, z1)), (ray(z0) - ep, max(z0, z1)), (ray(z0), max(z0, z1)))]
            F.plaque(coins if z0 > z1 else coins[::-1], "poutre", [(0, 0), (ep, 0), (ep, 0.02), (0, 0.02)], v * 0.6, 0.3)
    fond = [(ray(bord) - ep + 0.004) * v3(math.cos(angle(i)), math.sin(angle(i)), 0) + (0, 0, niveau) for i in range(k)]
    F.plaque(fond, "couleurs", [case(liquide, 0.5 + 0.45 * math.cos(angle(i)), 0.5 + 0.45 * math.sin(angle(i))) for i in range(k)], teinte)
    if n < 2:
        for t in cercles:
            z = bas + (bord - bas) * t
            _cercle(F, n, ray(z), ray(z + 0.05), z, z + 0.05, k, 0.009)


# ---------- Les étals de la foire ----------
#
# Six métiers, six silhouettes. Tous tiennent dans l'emprise de `details.etal` : x de -1,35 à 1,35, y de -1,05 à 0,77, l'acheteur
# du côté -y.

def _poteaux(F, n, graine, points, r=0.036):
    """Les perches d'un étal : (x, y, hauteur), plantées dans le sol, à peine d'aplomb."""
    tirage = random.Random(graine)
    for k, (x, y, h) in enumerate(points):
        e = tirage.uniform(-0.018, 0.018)
        _perche(F, n, [(x, y, -0.32), (x + e, y + e * 0.6, h * 0.55), (x, y, h)] if n == 0 else [(x, y, -0.32), (x, y, h)], r, graine + k, bout=0.78)


def _claie_de_poissons(F, n, x0, x1, y0, y1, haut, long, r, rangs_, graine):
    """Des poissons rangés tête-bêche sur un lit de fougères, dans un cadre de planches."""
    tirage = random.Random(graine)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    lit = [(x0, y0, haut(y0) + 0.03), (x1, y0, haut(y0) + 0.03), (x1, y1, haut(y1) + 0.03), (x0, y1, haut(y1) + 0.03)]
    F.plaque(lit, "couleurs", [case("feuille_sombre", u, v) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))], 0.6, 0.0)
    if n < 2:
        for a, b, d in (((x0, y0), (x1, y0), (0, -1, 0)), ((x0, y1), (x1, y1), (0, 1, 0)), ((x0, y0), (x0, y1), (-1, 0, 0)), ((x1, y0), (x1, y1), (1, 0, 0))):
            _lame(F, 1, (*a, haut(a[1]) + 0.035), (*b, haut(b[1]) + 0.035), 0.07, 0.016, graine + int(a[0] * 9 + b[1] * 7), d, "bois_clair")
    combien = {0: rangs_, 1: max(2, rangs_ // 2), 2: 1}[n]
    gros = {0: 1.0, 1: 1.55, 2: 1.0}[n]
    if n == 2:  # de loin, une nappe d'écailles sur les fougères
        F.plaque([(cx + (x - cx) * 0.84, cy + (y - cy) * 0.80, haut(y) + 0.075) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], "couleurs", [case("poisson", *q) for q in ((0.1, 0.15), (0.9, 0.15), (0.9, 0.8), (0.1, 0.8))], 0.6)
        return
    for k in range(combien):
        x = x0 + (x1 - x0) * (k + 0.5) / combien + tirage.uniform(-0.01, 0.01)
        sens, l, z = 1 if k % 3 else -1, long * tirage.uniform(0.88, 1.06), 0.045 + r * gros * 0.5 + (0.022 if k % 2 else 0)
        a, b = cy - sens * l / 2, cy + sens * l / 2
        _poisson(F, n, (x + tirage.uniform(-0.03, 0.03), a, haut(a) + z), (x + tirage.uniform(-0.03, 0.03), b, haut(b) + z), r * gros * tirage.uniform(0.9, 1.1), graine + k)


def etal_poisson(F, n, graine):
    """L'étal du poissonnier : un toit de toile à deux pans, le faîte le long de la rue ; truites et brochets sur des fougères, de
    grosses pièces pendues par la queue, des harengs en caque."""
    haut = lambda y: 0.80 + 0.17 * (y + 0.55)
    _table(F, n, graine, haut)
    l, zf, zb, yf, yd, ym = 1.27, 2.66, 2.02, -0.96, 0.68, -0.12
    _poteaux(F, n, graine + 30, [(s * l, y, h) for s in (-1, 1) for y, h in ((yf, zb + 0.05), (yd, zb + 0.05), (ym, zf + 0.06))])
    _perche(F, n, _courbee((-l - 0.08, ym, zf), (l + 0.08, ym, zf), graine + 40), 0.034, graine + 41, bout=0.9)
    if n < 2:
        for y in (yf, yd):
            _perche(F, n, _courbee((-l - 0.06, y, zb), (l + 0.06, y, zb), graine + 42 + int(y * 3)), 0.026, graine + 43, bout=0.9)
        for s in (-1, 1):
            _perche(F, n, [(s * l, yf, zb), (s * l, ym, zf - 0.02)], 0.024, graine + 45 + s)
            _perche(F, n, [(s * l, yd, zb), (s * l, ym, zf - 0.02)], 0.024, graine + 48 + s)
    if n == 0:
        for s in (-1, 1):
            _ligature(F, (s * l, ym, zf - 0.03), 0.045, graine + 50 + s)
            _ligature(F, (s * l, yf, zb - 0.01), 0.042, graine + 53 + s)
    x = l + 0.05
    _toile_tendue(F, n, "raye_bleu", (-x, yf - 0.05, zb + 0.02), (x, yf - 0.05, zb + 0.02), (x, ym, zf + 0.045), (-x, ym, zf + 0.045), 0.07, graine + 1, (12, 6), repete=2)
    _toile_tendue(F, n, "raye_bleu", (x, yd + 0.05, zb + 0.02), (-x, yd + 0.05, zb + 0.02), (-x, ym, zf + 0.045), (x, ym, zf + 0.045), 0.07, graine + 2, (12, 6), repete=2)
    _lambrequin(F, n, "raye_bleu", (-x, yf - 0.055, zb + 0.02), (x, yf - 0.055, zb + 0.02), 0.27, 8, graine + 3, repete=2)
    # La marchandise, sur la table qui penche.
    _claie_de_poissons(F, n, -1.16, -0.42, -0.50, -0.06, haut, 0.36, 0.036, 9, graine + 60)
    _claie_de_poissons(F, n, -0.36, 0.40, -0.50, 0.12, haut, 0.58, 0.056, 6, graine + 70)
    _claie_de_poissons(F, n, 0.46, 1.16, -0.50, -0.06, haut, 0.30, 0.028, 11, graine + 80)
    if n < 2:
        panier(F, n, graine + 90, (-0.78, 0.24, haut(0.24) + 0.02), 0.2, 0.17, None, anse=False)
        for k in range(5 if n == 0 else 3):
            t = 2.4 * k
            _poisson(F, n, (-0.78 + 0.11 * math.cos(t), 0.24 + 0.11 * math.sin(t), haut(0.24) + 0.13), (-0.78 - 0.08 * math.cos(t), 0.24 - 0.08 * math.sin(t), haut(0.24) + 0.31), 0.034 if n == 0 else 0.05, graine + 91 + k)
        _petite_balance(F, n, (0.86, 0.24, haut(0.24) + 0.02), graine + 97)
    # Trois grosses pièces pendent à la perche du devant, la gueule en bas.
    for k, (px, long, r) in enumerate(((-0.95, 0.72, 0.075), (-0.72, 0.60, 0.066), (0.98, 0.80, 0.082))):
        z = zb - 0.10
        if n == 0:
            _corde(F, n, [(px, yf, zb), (px, yf + 0.01, z - 0.02)], graine + 100 + k, 0.006)
        if n < 2 or k != 1:
            _poisson(F, min(n, 1) if n else 0, (px + 0.02, yf + 0.03, z - long), (px, yf + 0.02, z), r, graine + 104 + k)
    # La caque de harengs, au pied de la table.
    T = Forme()
    _empile(T, n, "poutre", [(0, 0, 0, 0.21, 0.21), (0, 0, 0.17, 0.245, 0.245), (0, 0, 0.36, 0.215, 0.215)], (14, 8, 5), graine + 110, 0.3, fermes=(False, False))
    if n < 2:
        for z in (0.05, 0.29):
            _tube(T, [(0, 0, z), (0, 0, z + 0.03)], [0.236, 0.24], 14 if n == 0 else 8, "fer", bouts=(False, False))
        for k in range(9 if n == 0 else 4):
            t, q = 2 * math.pi * k / (9 if n == 0 else 4), 0.12
            _poisson(T, n, (0.05 * math.cos(t), 0.05 * math.sin(t), 0.35), (0.05 * math.cos(t) + q * math.cos(t), 0.05 * math.sin(t) + q * math.sin(t), 0.39), 0.026 if n == 0 else 0.045, graine + 111 + k)
    k = (14, 8, 5)[n]
    T.plaque([(0.2 * math.cos(2 * math.pi * i / k), 0.2 * math.sin(2 * math.pi * i / k), 0.315) for i in range(k)], "couleurs", [case("poisson", 0.5 + 0.4 * math.cos(2 * math.pi * i / k), 0.5 + 0.4 * math.sin(2 * math.pi * i / k)) for i in range(k)], 0.3)
    F.ajouter(T, (0.92, -0.78, -0.02))


def etal_fromage(F, n, graine):
    """L'étal du fromager : une toile en appentis, haute derrière, basse devant ; des rayonnages au fond, pleins de meules."""
    haut = lambda y: 0.84 + 0.04 * (y + 0.55)
    _table(F, n, graine, haut, y1=0.30, lames=4)
    l, zd, zf, yd, yf = 1.25, 2.72, 1.98, 0.68, -0.98
    _poteaux(F, n, graine + 30, [(s * l, y, h) for s in (-1, 1) for y, h in ((yd, zd + 0.05), (yf, zf + 0.06))], 0.038)
    if n < 2:
        _perche(F, n, _courbee((-l - 0.08, yd, zd), (l + 0.08, yd, zd), graine + 40), 0.03, graine + 41, bout=0.9)
        _perche(F, n, _courbee((-l - 0.08, yf, zf), (l + 0.08, yf, zf), graine + 42), 0.028, graine + 43, bout=0.9)
        for s in (-1, 1):
            _perche(F, n, [(s * l, yf, zf - 0.03), (s * l, yd, zd - 0.04)], 0.026, graine + 45 + s)
    x = l + 0.07
    _toile_tendue(F, n, "raye_ocre", (-x, yf - 0.05, zf + 0.04), (x, yf - 0.05, zf + 0.04), (x, yd + 0.05, zd + 0.045), (-x, yd + 0.05, zd + 0.045), 0.09, graine + 1, (12, 7), repete=2)
    _lambrequin(F, n, "raye_ocre", (-x, yf - 0.055, zf + 0.04), (x, yf - 0.055, zf + 0.04), 0.24, 10, graine + 3, repete=2)
    # Le fond : trois planches entre deux montants, les meules couchées ou debout.
    tirage = random.Random(graine + 50)
    for s in (-1, 1):
        _poutre(F, (s * 1.12, 0.54, -0.2), (s * 1.12, 0.54, 2.12), 0.07, 0.24, n, graine + 51 + s, dehors=(0, -1, 0), dos=True)
    k = 0
    for rang, z in enumerate((0.92, 1.36, 1.80)):
        _lame(F, n, (-1.18, 0.54, z), (1.18, 0.54, z), 0.34, 0.032, graine + 55 + rang)
        if n == 2:  # de loin, chaque rang de meules n'est plus que deux masses de hauteurs inégales
            for a, b, h in ((-1.02, -0.10 + 0.16 * rang, 0.15 + 0.03 * (rang % 2)), (0.0 + 0.16 * rang, 0.98, 0.11 + 0.05 * ((rang + 1) % 2))):
                p = [v3(a, 0.38, z), v3(b, 0.38, z), v3(b, 0.38, z + h), v3(a, 0.38, z + h), v3(b, 0.66, z + h), v3(a, 0.66, z + h)]
                for coins in ((0, 1, 2, 3), (3, 2, 4, 5)):
                    F.plaque([p[i] for i in coins], "couleurs", [case("fromage", *q) for q in ((0.1, 0.1), (0.9, 0.1), (0.9, 0.35), (0.1, 0.35))], 0.65 if coins[0] else 0.5)
        x = -1.02
        while x < 0.95:
            r, debout = tirage.uniform(0.12, 0.165), tirage.random() < 0.32
            h = tirage.uniform(0.075, 0.115)
            if n == 2:
                pass
            elif debout:  # appuyée sur sa tranche, sa croûte vers l'acheteur
                T = Forme()
                _fromage(T, n, (0, 0, 0), r, h, graine + 60 + k)
                F.ajouter(T.tourner(math.radians(78), "x"), (x + r, 0.50, z + 0.016 + r))
            else:
                _fromage(F, n, (x + r, 0.52, z + 0.016), r, h, graine + 60 + k)
                if tirage.random() < 0.55:
                    _fromage(F, n, (x + r + 0.01, 0.53, z + 0.016 + h), r * 0.92, h * 0.9, graine + 90 + k)
            x += 2 * r + tirage.uniform(0.015, 0.05)
            k += 1
    # Le comptoir : la grande meule entamée, les petits fromages sur la paille, la motte de beurre dans son linge.
    z = haut(-0.1) + 0.022
    _fromage(F, n, (-0.72, -0.14, z), 0.27, 0.15, graine + 120, 0.80)
    if n < 2:
        a, b = v3(-0.60, -0.40, z), v3(-0.42, -0.44, z)
        _fromage(F, n, (-0.44, -0.40, z), 0.15, 0.13, graine + 121, 0.16)
        _tube(F, [(-0.30, -0.16, z + 0.02), (-0.30, -0.40, z + 0.02)], [0.012, 0.012], 5, "poutre", graine=graine + 122)
    F.plaque([(-0.18, -0.46, z + 0.004), (0.44, -0.46, z + 0.004), (0.44, 0.0, z + 0.006), (-0.18, 0.0, z + 0.006)], "chaume", [(0, 0), (0.62, 0), (0.62, 0.46), (0, 0.46)], 0.8)
    for i in range(5 if n < 2 else 2):
        for j in range(3 if n < 2 else 1):
            m = 5 if n < 2 else 2
            _fromage(F, n, (-0.12 + 0.52 * (i + 0.5) / m + 0.01 * (j % 2), -0.38 + 0.14 * j + (0.14 if n == 2 else 0), z + 0.004), 0.05 if n < 2 else 0.13, 0.045 if n < 2 else 0.05, graine + 130 + i * 3 + j, cotes=(11, 6, 5))
    if n < 2:
        etoffe(F, n, "ecru", ((0.54, -0.50, z + 0.004), (1.10, -0.48, z + 0.004), (1.12, -0.04, z + 0.01), (0.56, -0.06, z + 0.01)), (5, 4), None, 0, 0.006, graine + 140, dessous=False)
    _empile(F, n, "fromage", [(0.83, -0.26, z, 0.15, 0.14), (0.83, -0.26, z + 0.10, 0.155, 0.15), (0.83, -0.26, z + 0.20, 0.10, 0.10), (0.84, -0.26, z + 0.245, 0.03, 0.03)] if n < 2 else [(0.83, -0.26, z, 0.155, 0.15), (0.83, -0.26, z + 0.21, 0.09, 0.09)], (13, 8, 5), graine + 141, 0.98, 0.0, 0.03)
    if n < 2:
        # Deux fromages en gourde pendus au bandeau, un pot de lait, un seau et des paniers dessous.
        for k, x in enumerate((-0.42, -0.16, 0.66)):
            _corde(F, n, [(x, yf, zf), (x, yf + 0.01, zf - 0.17)], graine + 150 + k, 0.006)
            _empile(F, n, "fromage", [(x, yf + 0.01, zf - 0.47, 0.03, 0.03), (x, yf + 0.01, zf - 0.40, 0.085, 0.085), (x, yf + 0.01, zf - 0.29, 0.075, 0.075), (x, yf + 0.01, zf - 0.215, 0.022, 0.022), (x, yf + 0.01, zf - 0.17, 0.035, 0.035)], (9, 6, 4), graine + 153 + k, bosse=0.03)
        _pot(F, n, (1.08, 0.12, z), 0.095, 0.27, "cruche", graine + 160)
        panier(F, n, graine + 161, (-0.62, 0.0, 0), 0.24, 0.26, None)
        F.ajouter(_fut(n, graine + 162, 0.18, 0.44, (13, 8, 5)), (0.58, -0.02, -0.02))


def etal_poterie(F, n, graine):
    """L'étal du potier : des gradins de planches sur des caisses, sous une claie de roseaux jetée sur quatre perches."""
    from kit import caisse
    marches = ((-0.62, 0.36), (-0.20, 0.70), (0.24, 1.04))
    for k, (y, z) in enumerate(marches):
        if n == 2:
            F.plaque([(-1.24, y - 0.20, z + 0.02), (1.22, y - 0.20, z + 0.02), (1.22, y + 0.20, z + 0.02), (-1.24, y + 0.20, z + 0.02)], "planches", [(0, 0), (0, 2.46), (0.4, 2.46), (0.4, 0)], 0.5)
            continue
        _lame(F, n, (-1.24 + 0.03 * k, y, z), (1.22 - 0.02 * k, y, z), 0.40, 0.04, graine + k)
        for x in (-0.95, 0.0, 0.93):
            _poutre(F, (x, y - 0.13, -0.3), (x, y - 0.13, z - 0.02), 0.08, 0.07, n, graine + 5 + k * 3 + int(x), dos=True)
            if n == 0:
                _poutre(F, (x, y + 0.13, -0.3), (x, y + 0.13, z - 0.02), 0.08, 0.07, n, graine + 15 + k * 3 + int(x), dos=True)
    if n == 2:
        F.plaque([(-1.2, -0.80, 0), (1.2, -0.80, 0), (1.2, 0.05, 1.02), (-1.2, 0.05, 1.02)], "planches", [(0, 0), (2.4, 0), (2.4, 1.3), (0, 1.3)], 0.2)
    # Les pots : de gros ventres en bas, des cruches au milieu, des écuelles empilées et des plats dressés en haut.
    tirage = random.Random(graine + 30)
    rangees = ((-0.62, 0.38, (("jarre", 0.145, 0.34), ("marmite", 0.15, 0.22), ("cruche", 0.105, 0.30))), (-0.20, 0.72, (("cruche", 0.10, 0.30), ("jarre", 0.105, 0.24), ("cruche", 0.085, 0.24))),
               (0.24, 1.06, (("ecuelle", 0.115, 0.075), ("marmite", 0.105, 0.16), ("jarre", 0.10, 0.27))))
    k = 0
    for y, z, sortes in rangees:
        x = -1.08
        while x < 1.04:
            forme, r, h = sortes[tirage.randrange(3)]
            r, h, dy = r * tirage.uniform(0.86, 1.12), h * tirage.uniform(0.88, 1.12), tirage.uniform(-0.03, 0.03)
            if x + 2 * r > 1.16:
                break
            if n < 2 or k % 2 == 0:
                _pot(F, n, (x + r, y + dy, z), r * (1.25 if n == 2 else 1), h, forme, graine + 40 + k, "terre_cuite", (10, 6, 4), anse=n == 0)
                if forme == "ecuelle" and n < 2:
                    for q in range(1, 4 if n == 0 else 2):
                        _pot(F, 1 if n else 0, (x + r + 0.004 * q, y + dy, z + 0.032 * q * (1 if n == 0 else 2)), r, h, forme, graine + 40 + k + 100 * q, "terre_cuite", (10, 6, 4))
            x += 2 * r + tirage.uniform(0.02, 0.06)
            k += 1
    # Deux grandes jarres au pied, un plat appuyé contre la première marche.
    _pot(F, n, (-1.10, -0.90, -0.04), 0.13, 0.46, "jarre", graine + 90, cotes=(12, 7, 4))
    _pot(F, n, (1.12, -0.88, -0.04), 0.15, 0.40, "jarre", graine + 91, cotes=(12, 7, 4))
    if n < 2:
        for q, x in enumerate((-0.55, 0.28)):
            T = Forme()
            _empile(T, n, "terre_cuite", [(0, 0, 0, 0.10, 0.10), (0, 0, 0.025, 0.16, 0.16), (0, 0, 0.045, 0.19, 0.19), (0, 0, 0.026, 0.14, 0.14), (0, 0, 0.018, 0.02, 0.02)], (14, 8, 5), graine + 95 + q, fermes=(True, True))
            F.ajouter(T.tourner(math.radians(68), "x"), (x, -0.90, 0.17))
    # Le toit : une claie de roseaux, ses bouts inégaux, liée à quatre perches.
    l, yf, yd, zf, zd = 1.22, -0.92, 0.64, 1.98, 2.50
    _poteaux(F, n, graine + 100, [(s * l, y, h) for s in (-1, 1) for y, h in ((yd, zd + 0.06), (yf, zf + 0.06))], 0.034)
    for y, z in ((yf, zf), (yd, zd)) if n < 2 else ():
        _perche(F, n, _courbee((-l - 0.1, y, z), (l + 0.1, y, z), graine + 104 + int(y * 3)), 0.028, graine + 105, bout=0.88)
    bottes = {0: 17, 1: 7, 2: 1}[n]
    bords = random.Random(graine + 110)
    pente = (zd - zf) / (yd - yf)
    for k in range(bottes):
        a, b, e0, e1, ep, teinte = -1.33 + 2.66 * k / bottes, -1.33 + 2.66 * (k + 1) / bottes + 0.012, bords.uniform(0.02, 0.11), bords.uniform(0.02, 0.11), bords.uniform(0.045, 0.075), bords.uniform(0.35, 0.9)
        y0, y1 = yf - e0, yd + e1
        z0, z1 = zf + 0.03 + (y0 - yf) * pente, zf + 0.03 + (y1 - yf) * pente
        m, c = (a + b) / 2, (y0 + y1) / 2
        for (xa, ha), (xb, hb) in (((a, 0.4), (m, 1.0)), ((m, 1.0), (b, 0.4))) if n == 0 else (((a, 0.9), (b, 0.9)),):
            F.plaque([(xa, y0, z0 + ep * ha), (xb, y0, z0 + ep * hb), (xb, y1, z1 + ep * hb), (xa, y1, z1 + ep * ha)], "chaume", [(xa, 0), (xb, 0), (xb, y1 - y0), (xa, y1 - y0)], teinte, 0.1, n == 0)
            F.plaque([(xa, y0, z0 - 0.004), (xb, y0, z0 - 0.004), (xb, y0, z0 + ep * hb), (xa, y0, z0 + ep * ha)], "chaume", [(xa, 0), (xb, 0), (xb, 0.05), (xa, 0.05)], teinte * 0.5, 0.2)
        F.plaque([(b, y0, z0 - 0.004), (a, y0, z0 - 0.004), (a, y1, z1 - 0.004), (b, y1, z1 - 0.004)], "chaume", [(b, 0), (a, 0), (a, 1.6), (b, 1.6)], teinte * 0.4)
    if n < 2:
        for q, t in enumerate((0.2, 0.55, 0.88) if n == 0 else (0.5,)):  # les lattes qui serrent les roseaux
            y = yf + (yd - yf) * t
            z = zf + 0.10 + (y - yf) * pente
            _perche(F, 1, [(-1.36, y, z), (1.36, y, z + 0.01)], 0.014, graine + 120 + q)
        # Des cruches pendues par l'anse au bandeau.
        for q, x in enumerate((-0.85, -0.52, 0.40, 0.80)):
            _corde(F, n, [(x, yf, zf), (x, yf + 0.01, zf - 0.13)], graine + 130 + q, 0.006)
            _pot(F, 1, (x, yf + 0.01, zf - 0.34 - 0.02 * (q % 2)), 0.075, 0.21, "cruche", graine + 131 + q, anse=n == 0)


def _carcasse(F, n, ou, h, graine, nom="viande"):
    """Une demi-bête ouverte, pendue par le jarret : la cuisse en haut, les côtes au milieu, le cou en bas."""
    x, y, z = ou
    tirage = random.Random(graine)
    f, lacet = h / 1.15, tirage.uniform(-0.5, 0.5)
    T = Forme()
    _empile(T, n, nom, [(0.04, 0, -1.15 * f, 0.035, 0.03), (0.03, 0, -1.04 * f, 0.075, 0.055), (0.0, 0, -0.86 * f, 0.155, 0.085), (0.0, 0, -0.62 * f, 0.165, 0.10), (0.0, 0, -0.44 * f, 0.125, 0.085),
                        (0.01, 0, -0.27 * f, 0.135, 0.095), (0.02, 0, -0.13 * f, 0.075, 0.06), (0.02, 0, -0.03 * f, 0.03, 0.028), (0.02, 0, 0.02 * f, 0.036, 0.03)], (12, 7, 4), graine, tirage.uniform(0.5, 1.0), bosse=0.05, doux=True)
    if n < 2:
        # Le dedans : la panse vidée, une entaille sombre où se voient les côtes.
        cotes_ = 6 if n == 0 else 0
        F_ = [(-0.055, -0.101, -0.92 * f), (0.065, -0.098, -0.92 * f), (0.075, -0.112, -0.52 * f), (-0.045, -0.112, -0.52 * f)]
        T.plaque(F_, "couleurs", [case("braise", 0.2, 0.02), case("braise", 0.6, 0.02), case("braise", 0.6, 0.06), case("braise", 0.2, 0.06)], 0.05)
        for q in range(cotes_):
            a = -0.90 * f + 0.38 * f * (q + 0.5) / cotes_
            _tube(T, [(-0.058, -0.103, a), (0.01, -0.122, a + 0.02), (0.072, -0.106, a + 0.035)], [0.008] * 3, 3, "couleurs", graine=graine + q, bouts=(False, False), variation=0.9)
            for i in range(len(T.faces) - 6, len(T.faces)):
                T.uvs[i] = [case("ecru", 0.4 + 0.05 * c, 0.5) for c in range(len(T.faces[i]))]
        for s in (-1, 1):  # la patte de devant
            _empile(T, 1, nom, [(0.10 + 0.02 * s, 0.03 * s, -1.02 * f, 0.022, 0.022), (0.12, 0.03 * s, -0.90 * f, 0.034, 0.032), (0.11, 0.03 * s, -0.78 * f, 0.05, 0.045)], (6, 5, 4), graine + 20 + s, 0.8)
    F.ajouter(T.tourner(lacet), (x, y, z))


def _jambon(F, n, ou, h, graine, nom="viande"):
    """Un jambon ou une épaule, pendu par l'os."""
    x, y, z = ou
    _empile(F, n, nom, [(x, y, z - h, 0.05, 0.04), (x, y, z - h * 0.88, 0.10, 0.07), (x, y, z - h * 0.62, 0.115, 0.08), (x + 0.01, y, z - h * 0.34, 0.065, 0.05), (x + 0.01, y, z - h * 0.12, 0.026, 0.024), (x + 0.01, y, z, 0.022, 0.02)], (10, 6, 4), graine, bosse=0.05, doux=True)


def _saucisses(F, n, a, b, combien, graine, pend=0.12):
    """Un chapelet de saucisses entre deux clous."""
    points = _pendue(a, b, pend, combien)
    for k in range(combien):
        p, q = points[k], points[k + 1]
        d = (q - p) * 0.08
        _tube(F, [p + d, p * 0.75 + q * 0.25, p * 0.25 + q * 0.75, q - d] if n == 0 else [p + d, q - d], [0.008, 0.024, 0.024, 0.008] if n == 0 else [0.02, 0.02], 6 if n == 0 else 4, "couleurs", graine=graine + k, bouts=(False, False), variation=0.45)
        m = (3 if n == 0 else 1) * (6 if n == 0 else 4)
        for i in range(len(F.faces) - m, len(F.faces)):
            F.uvs[i] = [case("viande", 0.15 + 0.12 * c, 0.3 + 0.1 * (c > 1)) for c in range(len(F.faces[i]))]


def etal_boucher(F, n, graine):
    """L'étal du boucher : une forte charpente, un auvent de planches, une barre à crocs chargée de carcasses ; le billot à côté."""
    haut = lambda y: 0.86
    for k in range(3 if n < 2 else 1):
        m = 3 if n < 2 else 1
        y = -0.62 + 0.66 * (k + 0.5) / m
        _lame(F, n, (-1.18, y, 0.84), (0.72, y, 0.84), 0.66 / m - 0.006, 0.075, graine + k)
    for x in (-1.02, 0.56):
        for y in (-0.52, -0.06):
            _poutre(F, (x, y, -0.3), (x, y, 0.80), 0.10, 0.10, n, graine + 5 + int(x * 3 + y * 7), dos=True)
        if n < 2:
            _poutre(F, (x, -0.52, 0.30), (x, -0.06, 0.30), 0.07, 0.06, n, graine + 9 + int(x), dehors=(1, 0, 0), dos=True)
    # Quatre poteaux équarris, leurs liens, un toit de planches à recouvrement qui penche vers la rue.
    l, yf, yd, zf, zd = 1.24, -0.86, 0.64, 2.06, 2.58
    for k, (x, y, h) in enumerate((s * l, y, h) for s in (-1, 1) for y, h in ((yf, zf), (yd, zd))):
        _poutre(F, (x, y, -0.32), (x, y, h), 0.11, 0.11, n, graine + 20 + k, dos=True, biseau=0.018)
        if n < 2:
            s = -1 if x > 0 else 1
            _poutre(F, (x, y, h - 0.42), (x + s * 0.36, y, h - 0.04), 0.07, 0.06, n, graine + 26 + k, dos=True)
    for y, z in ((yf, zf), (yd, zd)):
        _poutre(F, (-l - 0.09, y, z), (l + 0.09, y, z), 0.11, 0.10, n, graine + 31 + int(y * 3), dehors=(0, 0, 1), dos=True)
    if n < 2:
        for x in (-l, 0.0, l):
            _poutre(F, (x, yf - 0.10, zf + 0.03), (x, yd + 0.08, zd + 0.09), 0.07, 0.07, n, graine + 35 + int(x), dehors=(0, -0.3, 1), dos=True)
    t = g.unitaire(v3(0, yd - yf, zd - zf))
    nn, long = v3(0, -t[2], t[1]), math.dist((yf, zf), (yd, zd)) + 0.26
    pied, tirage = v3(0, yf - 0.16, zf + 0.09) - t * 0.02 + v3(0, 0, -0.04), random.Random(graine + 40)
    rangs_ = 6 if n < 2 else 1
    for k in range(rangs_):  # chaque planche couvre le haut de celle du dessous
        s, e = long * (k + 0.5) / rangs_, tirage.uniform(-0.05, 0.05)
        c = pied + t * s + nn * (0.028 if n < 2 else 0)
        _lame(F, n, c + (-1.33 + max(e, 0), 0, 0), c + (1.33 + min(e, 0), 0, 0), long / rangs_ + (0.05 if n < 2 else 0), 0.026, graine + 41 + k, tuple(nn + t * (-0.10 if n < 2 else 0)), "planches" if k % 3 else "poutre", variation=tirage.uniform(0.15, 0.95))
    # La barre à crocs, derrière l'étal, à hauteur de bras.
    yb, zb = 0.40, 2.16
    _perche(F, n, _courbee((-l - 0.05, yb, zb), (l + 0.05, yb, zb), graine + 50), 0.04, graine + 51, bout=0.92)
    for k, (x, h, nom) in enumerate(((-0.93, 1.16, "viande"), (-0.52, 1.06, "viande"), (-0.08, 1.20, "viande"), (0.34, 0.98, "viande"))):
        if n == 0:
            _tube(F, [(x, yb - 0.05, zb + 0.01), (x, yb, zb + 0.05), (x, yb + 0.045, zb), (x + 0.02, yb + 0.02, zb - 0.09), (x + 0.02, yb - 0.02, zb - 0.12)], [0.008] * 5, 4, "fer", bouts=(False, True))
        _carcasse(F, n, (x, yb, zb - 0.10), h, graine + 55 + k * 7, nom)
    if n < 2:
        for k, x in enumerate((0.70, 0.94)):
            _corde(F, n, [(x, yb, zb), (x, yb, zb - 0.16)], graine + 90 + k, 0.007)
            _jambon(F, n, (x, yb, zb - 0.15), 0.42, graine + 91 + k)
        _saucisses(F, n, (-1.0, yf + 0.05, zf - 0.06), (-0.25, yf + 0.05, zf - 0.06), 8 if n == 0 else 5, graine + 95, 0.10)
        _saucisses(F, n, (-0.25, yf + 0.05, zf - 0.06), (0.35, yf + 0.05, zf - 0.06), 7 if n == 0 else 4, graine + 105, 0.13)
        # Deux volailles pendues par les pattes.
        for k, x in enumerate((0.62, 0.86)):
            _corde(F, n, [(x, yf + 0.03, zf - 0.04), (x, yf + 0.03, zf - 0.18)], graine + 115 + k, 0.006)
            _volaille(F, n, (x, yf + 0.03, zf - 0.16), 0.50, graine + 117 + k, ("plume_blanche", "plume_rousse")[k])
    # Sur l'étal : une échine, un tas de tripes dans une écuelle, le couperet.
    _empile(F, n, "viande", [(-0.86, -0.32, 0.875, 0.21, 0.13), (-0.86, -0.32, 0.93, 0.23, 0.145), (-0.85, -0.32, 0.99, 0.15, 0.09)], (12, 7, 5), graine + 120, 0.9, bosse=0.06, doux=True)
    if n < 2:
        _empile(F, n, "viande", [(-0.35, -0.36, 0.875, 0.16, 0.10), (-0.35, -0.36, 0.925, 0.175, 0.11), (-0.34, -0.36, 0.965, 0.10, 0.06)], (12, 6, 5), graine + 121, 0.6, bosse=0.07, doux=True)
    if n < 2:
        for k in range(4):  # des côtes levées, l'os blanc au bout
            x = 0.0 + 0.085 * k
            boule(F, (x, -0.24, 0.90), (0.036, 0.085, 0.03), n, "viande", graine + 125 + k)
            _tube(F, [(x, -0.33, 0.90), (x + 0.01, -0.46, 0.915)], [0.011, 0.009], 4, "bois_clair", graine=graine + 129 + k, variation=1.0)
        _pot(F, n, (0.52, -0.30, 0.878), 0.15, 0.085, "ecuelle", graine + 135)
        boule(F, (0.52, -0.30, 0.955), (0.115, 0.11, 0.05), n, "viande", graine + 136)
    # Le billot, le couperet planté dedans, un seau.
    _empile(F, n, "rondins", [(1.02, -0.62, -0.32, 0.235, 0.235), (1.02, -0.62, 0.3, 0.225, 0.225), (1.02, -0.62, 0.72, 0.232, 0.232)] if n < 2 else [(1.02, -0.62, -0.32, 0.24, 0.24), (1.02, -0.62, 0.72, 0.24, 0.24)], (14, 8, 6), graine + 140, 0.5, dessus="bois_clair")
    if n < 2:
        for s in (1, -1):
            p = [(0.98, -0.66 + 0.004 * s, 0.70), (1.16, -0.60 + 0.004 * s, 0.735), (1.14, -0.60 + 0.004 * s, 0.86), (0.96, -0.66 + 0.004 * s, 0.825)]
            F.plaque(p[::s], "fer", [(q[0], q[2]) for q in p[::s]], 0.8, 0.6)
        _tube(F, [(0.97, -0.66, 0.80), (0.80, -0.715, 0.765)], [0.014, 0.017], 6 if n == 0 else 4, "poutre", graine=graine + 142)
        boule(F, (1.03, -0.50, 0.745), (0.10, 0.07, 0.035), n, "viande", graine + 143)
        _seau(F, n, (0.86, -0.18, 0), graine + 145)


def etal_epices(F, n, graine):
    """L'étal de l'épicier : un parasol carré à bandes, planté au milieu de la table ; des sacs ouverts, chacun sa couleur."""
    haut = lambda y: 0.80 + 0.10 * (y + 0.55)
    _table(F, n, graine, haut, y1=0.42)
    x, yf, yd, zb, zh, ym = 1.29, -1.0, 0.72, 2.04, 2.72, -0.14
    _perche(F, n, [(0, 0.10, -0.32), (0.01, 0.10, 1.2), (0, ym + 0.12, zh + 0.04)], 0.046, graine + 30, bout=0.7)
    pointe = v3(0, ym, zh)
    coins = [v3(-x, yf, zb), v3(x, yf, zb), v3(x, yd, zb), v3(-x, yd, zb)]
    if n < 2:
        for k, c in enumerate(coins):  # les baleines, et les bras qui les poussent
            _perche(F, 1 + n, [pointe - (0, 0, 0.05), c + (0, 0, -0.02)], 0.018, graine + 32 + k, "bois_clair")
            _perche(F, 1 + n, [v3(0, 0.06, zb - 0.30), pointe * 0.42 + c * 0.58 - (0, 0, 0.05)], 0.014, graine + 36 + k, "bois_clair")
        for k in range(4):
            _perche(F, 1 + n, [coins[k] - (0, 0, 0.02), coins[(k + 1) % 4] - (0, 0, 0.02)], 0.013, graine + 40 + k, "bois_clair")
    couleurs = ("raye_rouge", "gaude", "raye_rouge", "gaude")
    for k in range(4):
        a, b = coins[k], coins[(k + 1) % 4]
        creux = 0.10

        def pan(u, v, a=a, b=b):
            bord = a * (1 - u) + b * u - v3(0, 0, 0.05 * 4 * u * (1 - u))
            return bord * (1 - v) + pointe * v - v3(0, 0, creux * 4 * v * (1 - v) * (0.55 + 0.45 * 4 * u * (1 - u)))
        # Les bandes montent droit et se coupent aux arêtes : elles restent nettes quel que soit le nombre de mailles.
        _peau(F, n, couleurs[k], pan, (8, 4, 4)[n], (6, 3, 1)[n], None, graine + 45 + k, 0.8 if k % 2 else 0.7, dessous=n < 2, uv=lambda u, v: (0.5 + (u - 0.5) * (1 - v), v))
        d = g.unitaire(np.cross(b - a, v3(0, 0, 1)))
        _lambrequin(F, n, couleurs[k], a + (0, 0, 0.0), b + (0, 0, 0.0), 0.22, 7 if k % 2 == 0 else 5, graine + 50 + k, tuple(d))
    if n < 2:
        boule(F, pointe + (0, 0, 0.07), (0.05, 0.05, 0.06), n, "gaude", graine)
    # Les épices : un rang de sacs roulés, un rang d'écuelles devant.
    z = haut(-0.1) + 0.02
    denrees = ("gaude", "drap_brun", "garance", "charbon", "drap_vert", "pain", "terre_cuite")
    for k in range(7 if n < 2 else 3):
        m = 7 if n < 2 else 3
        px = -1.08 + 2.16 * (k + 0.5) / m
        if n < 2 and abs(px) < 0.02:
            continue
        _sac_ouvert(F, n, (px, -0.10, haut(-0.1) + 0.015), 0.125 if n < 2 else 0.24, 0.17, denrees[k % 7], graine + 60 + k * 3)
    if n < 2:
        for k in range(8):
            px, nom = -1.06 + 2.12 * (k + 0.5) / 8, ("braise", "gaude", "drap_vert", "charbon", "fromage", "garance", "cuir", "pain")[k]
            _pot(F, n, (px, -0.42, haut(-0.42) + 0.016), 0.088, 0.055, "ecuelle", graine + 80 + k, "osier" if k % 3 == 0 else "terre_cuite", (9, 5, 4))
            tas_ = [(px, -0.42, haut(-0.42) + 0.05, 0.078, 0.078), (px, -0.42, haut(-0.42) + 0.085, 0.042, 0.042), (px + 0.005, -0.42, haut(-0.42) + 0.115, 0.008, 0.008)]
            _empile(F, n, nom, tas_ if n == 0 else tas_[::2], (9, 5, 4), graine + 81 + k, 0.7)
        # Derrière, un petit meuble à tiroirs, la balance, des pains de sucre dans leur papier bleu.
        zt = haut(0.24) + 0.02
        g.bloc(F, 0.42, 1.02, 0.12, 0.36, zt, zt + 0.32, n, graine + 100, couche="poutre", biseau=0.01, jeu=0.002, faces="agdhf")
        for i in range(3):
            for j in range(2):
                a, b = 0.45 + 0.185 * i, zt + 0.03 + 0.14 * j
                g.bloc(F, a, a + 0.165, 0.105, 0.125, b, b + 0.12, max(n, 1) if n else 0, graine + 101 + i + 3 * j, couche="bois_clair", biseau=0.005, jeu=0.001, faces="agdhb")
                if n == 0:
                    boule(F, (a + 0.083, 0.098, b + 0.06), 0.012, 1, "gaude", graine)
        _petite_balance(F, n, (-0.32, 0.26, zt), graine + 110)
        for k, px in enumerate((-1.0, -0.80, -0.62)):
            _empile(F, n, ("guede", "ecru", "guede")[k], [(px, 0.24, zt, 0.07, 0.07), (px, 0.24, zt + 0.27 - 0.02 * k, 0.012, 0.012)], (10, 6, 4), graine + 111 + k, 0.8)
        # Des tresses d'ail et des bouquets d'herbes sèches aux baleines.
        for k, px in enumerate((-1.02, -0.62, 0.55, 0.98)):
            _corde(F, n, [(px, yf + 0.03, zb - 0.02), (px, yf + 0.03, zb - (0.52 if k % 2 == 0 else 0.26))], graine + 120 + k, 0.006)
            if k % 2 == 0:
                for q in range(8 if n == 0 else 3):
                    s, dz = (-1 if q % 2 else 1), 0.16 + 0.045 * q * (1 if n == 0 else 2.6)
                    boule(F, (px + 0.026 * s, yf + 0.02, zb - dz), (0.03, 0.03, 0.027), 1 if n == 0 else 2, "navet" if k else "oignon", graine + 121 + q)
            else:
                _empile(F, n, "feuille_sombre", [(px, yf + 0.03, zb - 0.55, 0.075, 0.06), (px, yf + 0.03, zb - 0.44, 0.065, 0.055), (px, yf + 0.03, zb - 0.28, 0.016, 0.016), (px, yf + 0.03, zb - 0.22, 0.03, 0.028)], (9, 5, 4), graine + 130 + k, 0.55, bosse=0.12, cote=1.0, fermes=(True, True))
    # Une étoffe claire sur le devant, un sac de réserve et un coffre dessous.
    etoffe(F, n, "ecru", ((-1.2, -0.60, 0.28), (1.2, -0.60, 0.28), (1.2, -0.585, haut(-0.56)), (-1.2, -0.585, haut(-0.56))), (10, 3), lambda u, v: 0.12 * (1 - v), 0, (0.028, 0.018, 0.0)[n], graine + 2)
    if n < 2:
        S = Forme()
        from kit import sac
        sac(S, n, graine + 140)
        F.ajouter(S, (-1.02, -0.80, -0.03))


def etal_fripier(F, n, graine):
    """L'étal du fripier : une tente ouverte, le faîte vers la rue, toile cent fois reprise ; des hardes pendues tout autour."""
    haut = lambda y: 0.72
    x, yf, yd, zb, zh = 1.16, -1.0, 0.72, 1.78, 2.66
    # Deux chevalets de perches croisées portent le faîte.
    for k, y in enumerate((yf + 0.03, yd - 0.03)):
        for s in (-1, 1):
            _perche(F, n, [(s * (x + 0.10), y, -0.32), (s * 0.55, y, 1.62), (-s * 0.07, y, zh + 0.12)], 0.036, graine + 30 + k * 2 + s)
        if n == 0:
            _ligature(F, (0, y, zh + 0.0), 0.06, graine + 36 + k, "y")
    _perche(F, n, _courbee((0, yf - 0.05, zh + 0.03), (0, yd + 0.05, zh + 0.03), graine + 40), 0.034, graine + 41, bout=0.9)
    for s in (-1, 1):  # une lisse de chaque côté : on y pend les cottes
        _perche(F, n, _courbee((s * 0.80, yf - 0.02, zb - 0.02), (s * 0.80, yd + 0.02, zb - 0.02), graine + 42 + s), 0.026, graine + 43 + s, bout=0.9)
        a, b = (yf - 0.04, yd + 0.04) if s < 0 else (yd + 0.04, yf - 0.04)
        grille = _toile_tendue(F, n, "ecru" if s < 0 else "haillon", (s * (x + 0.02), b if s > 0 else yd + 0.04, 1.50), (s * (x + 0.02), a if s > 0 else yf - 0.04, 1.50), (s * 0.015, a if s > 0 else yf - 0.04, zh + 0.07), (s * 0.015, b if s > 0 else yd + 0.04, zh + 0.07), 0.06, graine + 45 + s)
        if n < 2:  # des pièces cousues
            for k, (u, v, du, dv, nom) in enumerate(((0.24, 0.22, 0.20, 0.24, "haillon"), (0.62, 0.50, 0.15, 0.20, "drap_brun"), (0.80, 0.16, 0.14, 0.17, "raye_ocre"), (0.36, 0.74, 0.12, 0.16, "cuir")) if s < 0 else ((0.30, 0.55, 0.16, 0.2, "ecru"), (0.72, 0.25, 0.18, 0.22, "drap_vert"))):
                _cousue(F, n, nom, grille, u, v, du, dv, graine + 48 + k, 0.2 * (k - 1.5))
    # La table, ses piles de draps pliés, des souliers alignés devant.
    for k in range(3 if n < 2 else 1):
        m = 3 if n < 2 else 1
        _lame(F, n, (-0.98, -0.46 + 0.62 * (k + 0.5) / m, 0.70), (0.98, -0.46 + 0.62 * (k + 0.5) / m, 0.70), 0.62 / m - 0.008, 0.035, graine + 50 + k)
    for px in (-0.78, 0.78):
        for y in (-0.36, 0.06):
            _poutre(F, (px * 1.06, y, -0.3), (px, y, 0.69), 0.065, 0.06, n, graine + 54 + int(px * 3 + y * 9), dos=True)
    teintes = (("garance", "ecru", "drap_brun", "guede", "gaude", "ecru"), ("drap_vert", "drap_brun", "ecru", "garance"), ("guede", "haillon", "gaude", "ecru", "drap_vert"), ("ecru", "garance", "drap_brun"))
    for k, noms in enumerate(teintes):
        _pile_de_draps(F, n, (-0.70 + 0.46 * k, -0.17 + 0.03 * (k % 2), 0.722), 0.38, 0.34, noms, graine + 60 + k)
    etoffe(F, n, "drap_brun", ((-0.96, -0.52, 0.16), (0.96, -0.52, 0.16), (0.96, -0.495, 0.72), (-0.96, -0.495, 0.72)), (10, 3), lambda u, v: 0.14 * (1 - v), 0, (0.026, 0.017, 0.0)[n], graine + 66)
    if n < 2:
        for k in range(5):
            for s in (-1, 1):
                px, py = -0.70 + 0.32 * k + 0.05 * s, -0.80 + 0.03 * (k % 2)
                _empile(F, n, "cuir" if k % 2 else "drap_brun", [(px, py - 0.03, 0.02, 0.042, 0.115), (px, py - 0.02, 0.055, 0.042, 0.10), (px, py + 0.035, 0.085, 0.036, 0.05), (px, py + 0.045, 0.14, 0.034, 0.042)], (8, 5, 4), graine + 70 + k * 2 + s, 0.5, dessus="charbon")
        _lame(F, n, (-0.92, -0.79, 0.0), (0.92, -0.79, 0.0), 0.32, 0.035, graine + 80)
    # Les hardes : des cottes le long des lisses, une robe et un manteau en façade.
    for s in (-1, 1):
        noms = ("guede", "drap_brun", "garance", "ecru") if s < 0 else ("gaude", "drap_vert", "haillon", "garance")
        for k, nom in enumerate(noms):
            y = yf + 0.22 + 0.40 * k
            if n < 2 or k % 2 == 0:
                _cotte(F, n, nom, (s * 0.80, y, zb - 0.03), 0.30 if n < 2 else 0.5, 0.92 + 0.10 * ((k * 3) % 4) / 4, graine + 85 + k + 7 * s, (0, -s, 0) if s > 0 else (0, 1, 0), 0.4, True, ("gaude", None, "ecru", "guede")[k])
    for k, (px, nom, l, h) in enumerate(((-0.44, "garance", 0.33, 0.98), (0.42, "guede", 0.36, 0.86))):
        if n < 2:
            _corde(F, n, [(px, yf + 0.0, 1.93 + 0.0), (px, yf - 0.02, 1.78)], graine + 100 + k, 0.006)
            _perche(F, 1, [(px - l * 0.52, yf - 0.02, 1.76), (px + l * 0.52, yf - 0.02, 1.76)], 0.011, graine + 101 + k, "bois_clair")
        _cotte(F, n, nom, (px, yf - 0.02, 1.75), l, h, graine + 105 + k, (1, 0, 0), 0.5, True, ("gaude", "ecru")[k])
    if n < 2:
        # Des chaperons et un chapeau de paille sur les bouts de perche.
        for k, (px, nom) in enumerate(((-0.02, "raye_vert"),)):
            _empile(F, n, "chaume", [(px, yf + 0.13, zh - 0.34, 0.19, 0.17), (px, yf + 0.13, zh - 0.31, 0.10, 0.09), (px, yf + 0.13, zh - 0.21, 0.075, 0.07), (px, yf + 0.13, zh - 0.19, 0.02, 0.02)], (12, 7, 5), graine + 110 + k, 0.8, bosse=0.03, fermes=(True, True))
        panier(F, n, graine + 115, (0.55, 0.30, 0.0), 0.24, 0.28, None)
        etoffe(F, n, "haillon", ((0.34, 0.12, 0.27), (0.74, 0.12, 0.27), (0.76, 0.48, 0.30), (0.36, 0.48, 0.30)), (4, 4), None, -0.08, 0.02, graine + 116, dessous=False)


# ---------- La foire, sur la place ----------

def _natte(F, n, nom, x0, x1, y0, y1, graine, haut=0.03, bord=0.32):
    """Une toile étendue à terre : froissée, ses bords plongent dans le sol qui penche."""
    tirage = random.Random(graine)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    m = (12, 6, 1)[n]
    haut, bord = (haut, bord) if n < 2 else (0.05, 0.0)  # de loin, elle est plate et reste au-dessus du sol
    pas = lambda t: 0.5 - 0.5 * math.cos(math.pi * t) if n < 2 else t

    def f(u, v):
        u, v = pas(u), pas(v)
        d = min(u, 1 - u, v, 1 - v)
        ride = (0.012 * math.sin(11 * u + p1 + 5 * v) + 0.01 * math.sin(17 * v + p2 - 4 * u)) * (n < 2)
        return v3(x0 + (x1 - x0) * u + 0.03 * math.sin(7 * v + p1), y0 + (y1 - y0) * v + 0.03 * math.sin(6 * u + p2), haut + ride - bord * max(0.0, 1 - d * 16) ** 1.5)
    return _peau(F, n, nom, f, m, m, None, graine, 0.75, dessous=False, plis=lambda u, v: math.sin(11 * u + p1 + 5 * v))


def _botte_de_legumes(F, n, ou, cap, graine, bulbe="navet", fane="feuille"):
    """Une botte de légumes liée : les racines d'un bout, les fanes de l'autre."""
    T, tirage = Forme(), random.Random(graine)
    for k in range((7, 3, 1)[n]):
        x, z = (k % 4 - 1.5) * 0.05, 0.04 + 0.055 * (k // 4)
        boule(T, (x, -0.13, z), (0.036, 0.05, 0.036), n, bulbe, graine + k)
    _empile(C := Forme(), n, fane, [(0, 0, 0, 0.07, 0.04), (0, 0, 0.10, 0.05, 0.035), (0, 0, 0.26, 0.13, 0.05), (0, 0, 0.36, 0.09, 0.03)], (9, 5, 4), graine + 9, 0.7, bosse=0.16, cote=1.2)
    T.ajouter(C.tourner(math.radians(-84), "x"), (0, -0.08, 0.06))
    F.ajouter(T.tourner(cap + tirage.uniform(-0.1, 0.1)), ou)


def etal_a_terre_0(F, n, graine):
    """Une paysanne vend à même le sol : des légumes et des œufs sur une toile rapiécée, des paniers, deux poules liées par les pattes."""
    grille = _natte(F, n, "haillon", -0.85, 0.85, -0.70, 0.70, graine)
    if n < 2:
        _cousue(F, n, "ecru", grille, 0.70, 0.30, 0.20, 0.24, graine + 1, 0.2)
    panier(F, n, graine + 2, (-0.56, 0.40, 0.02), 0.22, 0.22, "pomme" if n < 2 else None, anse=True)
    panier(F, n, graine + 3, (-0.03, 0.44, 0.02), 0.20, 0.18, "oignon" if n < 2 else None, anse=False)
    # Les choux en pyramide, les navets en bottes, les pains de cire et les œufs dans la paille.
    tirage = random.Random(graine + 4)
    if n == 2:
        _empile(F, 2, "chou", [(0.54, 0.29, 0.0, 0.30, 0.22), (0.54, 0.29, 0.20, 0.23, 0.16), (0.54, 0.33, 0.36, 0.08, 0.08)], (8, 6, 6), graine, 0.8)
        for k, (x, y, nom) in enumerate(((-0.42, -0.10, "oignon"), (-0.42, -0.42, "navet"))):  # deux rangs de bottes, fanes au fond
            _empile(F, 2, "feuille", [(x, y + 0.08, 0.0, 0.40, 0.17), (x, y + 0.08, 0.11, 0.30, 0.10)], (8, 6, 5), graine + 1 + k, 0.6)
            F.plaque([(x - 0.30, y - 0.19, 0.06), (x + 0.30, y - 0.19, 0.06), (x + 0.30, y - 0.05, 0.10), (x - 0.30, y - 0.05, 0.10)], "couleurs", [case(nom, *q) for q in ((0.1, 0.3), (0.9, 0.3), (0.9, 0.9), (0.1, 0.9))], 0.8)
        _empile(F, 2, "chaume", [(0.22, -0.36, 0.0, 0.20, 0.17), (0.22, -0.36, 0.10, 0.15, 0.13)], (8, 6, 5), graine + 5, 0.9)
        _empile(F, 2, "plume_blanche", [(0.60, -0.12, 0.02, 0.28, 0.13), (0.60, -0.12, 0.16, 0.16, 0.06)], (8, 6, 5), graine + 6, 0.8)
        return
    for k, (x, y, z) in enumerate(((0.34, 0.20, 0), (0.54, 0.18, 0), (0.73, 0.22, 0), (0.40, 0.40, 0), (0.61, 0.40, 0), (0.45, 0.28, 0.13), (0.64, 0.29, 0.13), (0.54, 0.34, 0.25)) if n == 0 else ((0.40, 0.24, 0.02), (0.66, 0.24, 0.02), (0.54, 0.42, 0.02), (0.54, 0.30, 0.18))):
        e = 1.0 if n == 0 else 1.3
        boule(F, (x + tirage.uniform(-0.01, 0.01), y, z + 0.10), (0.098 * e, 0.096 * e, 0.088 * e), n, "chou", graine + 5 + k)
    # Les bottes se couvrent comme des tuiles, leurs racines vers la cliente.
    for k, (x, y, z, c) in enumerate(((-0.66, -0.20, 0.07, 0.12), (-0.42, -0.23, 0.07, -0.1), (-0.17, -0.20, 0.07, 0.08), (-0.56, -0.50, 0.02, -0.12), (-0.30, -0.50, 0.02, 0.1))):
        if n == 0 or k % 2 == 0:
            _botte_de_legumes(F, n, (x, y, z), c, graine + 20 + 11 * k, "navet" if k % 2 else "oignon")
    _empile(F, n, "chaume", [(0.22, -0.36, 0.02, 0.19, 0.16), (0.22, -0.36, 0.09, 0.20, 0.17), (0.22, -0.36, 0.065, 0.13, 0.11), (0.22, -0.36, 0.055, 0.02, 0.02)], (14, 8, 5), graine + 80, bosse=0.07)
    for k in range(9 if n == 0 else 3):
        t = 2.4 * k
        q = 0.028 * math.sqrt(k)
        boule(F, (0.22 + q * math.cos(t), -0.36 + q * math.sin(t), 0.088), (0.022, 0.027, 0.021) if n == 0 else (0.04, 0.045, 0.03), n if n else 1, "ecru", graine + 81 + k)
    # Deux poules liées, couchées sur le flanc, le cou allongé.
    for k, (x, y, c, nom) in enumerate(((0.70, -0.05, 0.10, "plume_rousse"), (0.52, -0.17, 0.04, "plume_blanche"))):
        T = Forme()
        _empile(T, n, nom, [(0, 0, 0, 0.02, 0.015), (0, 0, 0.07, 0.06, 0.045), (0, 0, 0.17, 0.085, 0.075), (0, 0, 0.26, 0.065, 0.055), (0, 0, 0.33, 0.026, 0.024), (0, 0, 0.42, 0.018, 0.018)], (10, 6, 4), graine + 90 + k, doux=True)
        boule(T, (0, 0, 0.44), (0.024, 0.022, 0.028), n, nom, graine + 92)
        boule(T, (0.0, 0.022, 0.455), (0.007, 0.018, 0.018), 2, "garance", graine + 93)
        for s in (-1, 1):
            _tube(T, [(0.012 * s, 0, 0.03), (0.008 * s, 0, -0.09)], [0.007, 0.006], 4, "bois_clair", graine=graine, bouts=(False, False), variation=0.9)
        _plat = T.tourner(math.radians(-92), "x").tourner(c + math.pi)
        F.ajouter(_plat, (x, y, 0.10))


def etal_a_terre_1(F, n, graine):
    """Un vannier-boisselier : des paniers emboîtés, des écuelles et des cuillers de bois, des balais, des sabots sur une natte rayée."""
    _natte(F, n, "raye_ocre", -0.85, 0.85, -0.70, 0.70, graine)
    if n == 2:
        for k, (x, y, r, h, nom) in enumerate(((-0.58, 0.36, 0.23, 0.40, "osier"), (-0.12, 0.42, 0.20, 0.32, "osier"), (0.60, 0.38, 0.26, 0.30, "osier"), (-0.50, -0.18, 0.24, 0.13, "pain"), (0.45, -0.42, 0.24, 0.10, "pain"))):
            _empile(F, 2, nom, [(x, y, 0, r * 0.8, r * 0.8), (x, y, h, r, r)], (8, 6, 5), graine + k)
        return
    tirage = random.Random(graine + 1)
    # Trois piles de paniers emboîtés, une corbeille renversée, un grand panier à dos.
    for k, (x, y, r, m) in enumerate(((-0.58, 0.36, 0.21, 4), (-0.12, 0.42, 0.18, 3), (0.60, 0.38, 0.24, 2))):
        for q in range(m if n == 0 else 0):
            panier(F, 0 if q == m - 1 else 1, graine + 5 + k * 5 + q, (x + 0.008 * q, y, 0.02 + 0.075 * q), r * (1 - 0.01 * q), 0.24, None, anse=q == m - 1 and k != 1)
        if n:  # de plus loin, une seule corbeille, posée à la hauteur de la dernière
            panier(F, n, graine + 6 + k * 5, (x, y, 0.02 + 0.065 * (m - 1)), r, 0.24, None, anse=False)
    # Les écuelles tournées, en piles, et des cuillers en éventail.
    for k, (x, y, r, m) in enumerate(((-0.66, -0.14, 0.10, 6), (-0.44, -0.10, 0.085, 5), (-0.22, -0.14, 0.095, 7), (-0.56, -0.38, 0.12, 4))):
        for q in range(m if n == 0 else 1):
            _pot(F, 1 if n == 0 and q < m - 1 else n, (x + 0.003 * q, y, 0.03 + 0.024 * q), r * (1.0 - 0.012 * q), 0.055 if n == 0 else 0.055 + 0.024 * m, "ecuelle", graine + 40 + 9 * k + q, "pain", (10, 7, 5))
    if n < 2:
        for k in range(8 if n == 0 else 4):
            a = -0.95 + 0.27 * k * (1 if n == 0 else 2)
            c, s = math.cos(a + math.pi / 2), math.sin(a + math.pi / 2)
            p = v3(0.12, -0.52, 0.045)
            _tube(F, [p, p + (0.24 * c, 0.24 * s, 0.01)], [0.008, 0.009], 5 if n == 0 else 3, "bois_clair", graine=graine + 60 + k, variation=0.8)
            boule(F, p + (0.27 * c, 0.27 * s, 0.01), (0.03, 0.03, 0.012), 1 if n == 0 else 2, "pain", graine + 61 + k)
    # Une paire de sabots, puis une autre.
    for k in range(3 if n < 2 else 0):
        for s in (-1, 1):
            x, y = 0.42 + 0.17 * k + 0.042 * s, -0.46 + 0.05 * (k % 2)
            _empile(F, n, "pain", [(x, y, 0.02, 0.036, 0.11), (x, y - 0.01, 0.06, 0.038, 0.10), (x, y - 0.035, 0.09, 0.03, 0.055), (x, y - 0.10, 0.12, 0.008, 0.012)], (8, 5, 4), graine + 70 + k * 2 + s, 0.4 + 0.2 * k)
    # Deux balais de genêt couchés en travers, une tresse de corde.
    for k, (x, y, c) in enumerate(((0.28, -0.10, 1.2), (0.32, -0.18, 1.35))):
        T = Forme()
        _tube(T, [(0, 0, 0), (0.01, 0, 0.62)], [0.014, 0.012], (6, 4, 3)[n], "rondins", graine=graine + 80 + k)
        _empile(T, n, "chaume", [(0, 0, -0.34, 0.10, 0.05), (0, 0, -0.18, 0.075, 0.045), (0, 0, 0.0, 0.03, 0.028)], (10, 6, 4), graine + 82 + k, 0.35, bosse=0.06, cote=0.8, fermes=(True, True))
        if n == 0:
            _ligature(T, (0, 0, -0.03), 0.034, graine + 83 + k)
        F.ajouter(T.tourner(math.radians(88), "y").tourner(c - 1.2), (x - 0.10, y, 0.075 + 0.03 * k))


def _pile_de_pieces(F, n, ou, combien, r, graine, nom="gaude"):
    x, y, z = ou
    tirage = random.Random(graine)
    if n == 0:
        z0 = z
        for k in range(min(3, combien)):  # une pile un peu déversée : trois tronçons
            h, dx, dy = 0.006 * combien / min(3, combien), tirage.uniform(-0.002, 0.002), tirage.uniform(-0.002, 0.002)
            _empile(F, 0, nom, [(x + dx, y + dy, z0, r, r), (x + dx, y + dy, z0 + h, r, r)], (8, 6, 4), graine + k, 0.75 + 0.2 * (k % 2), 0.3)
            z0 += h
    else:
        _empile(F, n, nom, [(x, y, z, r, r), (x, y, z + 0.006 * combien, r, r)], (8, 5, 4), graine, 0.8, 0.3)


def table_de_changeur(F, n, graine):
    """Le banc du changeur : un drap vert à carreaux, des piles d'or et d'argent, le trébuchet, le coffret ferré, le registre."""
    z = 0.83
    _lame(F, n, (-0.75, 0, z - 0.02), (0.75, 0, z - 0.02), 0.68, 0.045, graine)
    for x in (-0.58, 0.58):  # deux pieds pleins, chantournés, leur entretoise
        for y in (-0.22, 0.22):
            _poutre(F, (x, y * 1.2, -0.3), (x, y, z - 0.04), 0.09, 0.07, n, graine + int(x * 7 + y * 9), dehors=(math.copysign(1, x), 0, 0), dos=True)
        if n < 2:
            _poutre(F, (x, -0.24, 0.16), (x, 0.24, 0.16), 0.07, 0.06, n, graine + 5 + int(x * 3), dehors=(math.copysign(1, x), 0, 0), dos=True)
    if n < 2:
        _poutre(F, (-0.58, 0, 0.17), (0.58, 0, 0.17), 0.08, 0.045, n, graine + 8, dos=True)
    # Le drap : il couvre la table et tombe devant, une frange d'or au bord.
    F.plaque([(-0.70, -0.345, z + 0.006), (0.70, -0.345, z + 0.006), (0.70, 0.30, z + 0.006), (-0.70, 0.30, z + 0.006)], "couleurs", [case("drap_vert", u, v) for u, v in ((0, 0.3), (1, 0.3), (1, 1), (0, 1))], 0.8)
    etoffe(F, n, "drap_vert", ((-0.71, -0.375, z - 0.34), (0.71, -0.375, z - 0.34), (0.70, -0.35, z + 0.006), (-0.70, -0.35, z + 0.006)), (10, 3), lambda u, v: 0.18 * (1 - v), 0, (0.026, 0.017, 0.0)[n], graine + 10)
    if n < 2:
        etoffe(F, n, "gaude", ((-0.71, -0.380, z - 0.365), (0.71, -0.380, z - 0.365), (0.71, -0.377, z - 0.33), (-0.71, -0.377, z - 0.33)), (10, 1), lambda u, v: 0.18, 0, (0.026, 0.017, 0.0)[n], graine + 10)
        for k in range(7):  # les cases où l'on compte
            x = -0.36 + 0.12 * k
            F.plaque([(x - 0.004, -0.32, z + 0.009), (x + 0.004, -0.32, z + 0.009), (x + 0.004, 0.16, z + 0.009), (x - 0.004, 0.16, z + 0.009)], "couleurs", [case("ecru", 0.4, 0.4)] + [case("ecru", 0.45, 0.4), case("ecru", 0.45, 0.6), case("ecru", 0.4, 0.6)], 0.9)
        for k in range(5):
            y = -0.32 + 0.12 * k
            F.plaque([(-0.36, y - 0.004, z + 0.0095), (0.36, y - 0.004, z + 0.0095), (0.36, y + 0.004, z + 0.0095), (-0.36, y + 0.004, z + 0.0095)], "couleurs", [case("ecru", 0.2, 0.4), case("ecru", 0.8, 0.4), case("ecru", 0.8, 0.45), case("ecru", 0.2, 0.45)], 0.9)
    tirage = random.Random(graine + 20)
    if n < 2:
        k = 0
        for i in range(6):
            for j in range(4):
                if tirage.random() < (0.72 if n == 0 else 0.4):
                    _pile_de_pieces(F, n, (-0.30 + 0.12 * i, -0.26 + 0.12 * j, z + 0.01), tirage.randrange(3, 13), 0.021 if n == 0 else 0.03, graine + 21 + k, "gaude" if (i + j) % 3 else "poisson")
                k += 1
        if n == 0:
            for k in range(14):  # des pièces éparses devant lui
                x, y = tirage.uniform(-0.62, -0.42), tirage.uniform(-0.28, 0.05)
                _pile_de_pieces(F, 1, (x, y, z + 0.008), 1, 0.02, graine + 50 + k, "gaude" if k % 3 else "poisson")
    else:
        boule(F, (0, -0.08, z), (0.32, 0.20, 0.05), 2, "gaude", graine)
    _petite_balance(F, n, (-0.52, 0.18, z + 0.005), graine + 70, 0.40, 0.30)
    # Le coffret ouvert, plein, et la bourse.
    x0, x1, y0, y1, h = 0.44, 0.70, 0.04, 0.24, 0.13
    if n < 2:
        for a, b, d in (((x0, y0), (x1, y0), (0, -1, 0)), ((x0, y1), (x1, y1), (0, 1, 0)), ((x0, y0), (x0, y1), (-1, 0, 0)), ((x1, y0), (x1, y1), (1, 0, 0))):
            _lame(F, 1, (*a, z + 0.005 + h / 2), (*b, z + 0.005 + h / 2), h, 0.016, graine + 72, d)
            _lame(F, 1, (*a, z + 0.03), (*b, z + 0.03), 0.018, 0.022, graine + 73, d, "fer")
        _lame(F, 1, (x0, y1 + 0.03, z + 0.20), (x1, y1 + 0.03, z + 0.20), 0.18, 0.018, graine + 74, (0, -1, 0.25))
        boule(F, ((x0 + x1) / 2, (y0 + y1) / 2, z + 0.10), (0.115, 0.085, 0.05), n, "gaude", graine + 75)
        _empile(F, n, "cuir", [(0.58, -0.22, z, 0.05, 0.045), (0.58, -0.22, z + 0.045, 0.062, 0.055), (0.58, -0.22, z + 0.10, 0.022, 0.022), (0.58, -0.22, z + 0.13, 0.045, 0.04)], (10, 6, 4), graine + 76, 0.8, bosse=0.06)
        # Le registre ouvert et sa plume.
        for s in (-1, 1):
            T = Forme()
            T.plaque([(0, -0.10, 0.02), (s * 0.14, -0.10, 0.012), (s * 0.14, 0.10, 0.012), (0, 0.10, 0.02)][::s], "couleurs", [case("ecru", u, v) for u, v in ((0, 0), (0.3, 0), (0.3, 0.4), (0, 0.4))][::s], 1.0)
            T.plaque([(s * 0.14, -0.10, 0), (s * 0.14, 0.10, 0), (s * 0.14, 0.10, 0.012), (s * 0.14, -0.10, 0.012)][::s], "couleurs", [case("cuir", u, v) for u, v in ((0, 0), (0.3, 0), (0.3, 0.1), (0, 0.1))][::s], 0.5)
            T.plaque([(0, -0.10, 0), (s * 0.14, -0.10, 0), (s * 0.14, -0.10, 0.012), (0, -0.10, 0.02)][::s], "couleurs", [case("ecru", u, v) for u, v in ((0, 0), (0.3, 0), (0.3, 0.1), (0, 0.1))][::s], 0.6)
            F.ajouter(T.tourner(0.25), (-0.24, 0.24, z + 0.007))
    else:
        g.bloc(F, x0, x1, y0, y1, z, z + 0.2, 2, graine, couche="poutre", faces="agdh")


def balance(F, n, graine):
    """Le poids public : une potence de charpente, un grand fléau de fer et ses deux plateaux de bois ; un ballot d'un côté, les
    poids de l'autre."""
    h = 2.68
    _poutre(F, (0, 0.42, -0.35), (0, 0.42, h - 0.05), 0.20, 0.20, n, graine, dos=True, biseau=0.028)
    _poutre(F, (0, 0.62, h - 0.10), (0, -0.30, h - 0.10), 0.17, 0.18, n, graine + 1, dehors=(0, 0, 1), dos=True, biseau=0.025)
    if n < 2:
        _poutre(F, (0, 0.38, h - 0.75), (0, -0.06, h - 0.20), 0.11, 0.10, n, graine + 2, dehors=(1, 0, 0), dos=True)
        for s in (-1, 1):  # les jambes de force
            _poutre(F, (s * 0.60, 0.42, -0.28), (s * 0.06, 0.42, 0.78), 0.11, 0.10, n, graine + 3 + s, dos=True)
        _poutre(F, (-0.66, 0.42, 0.02), (0.66, 0.42, 0.02), 0.16, 0.13, n, graine + 6, dos=True)
    y, z, tilt = -0.20, h - 0.52, 0.055
    a, b = v3(-0.92, y, z + 0.92 * tilt), v3(0.92, y, z - 0.92 * tilt)
    _tube(F, [a, (a * 3 + b) / 4 + (0, 0, 0.02), (a + b) / 2 + (0, 0, 0.035), (a + 3 * b) / 4 + (0, 0, 0.02), b] if n < 2 else [a, b], [0.018, 0.028, 0.045, 0.028, 0.018] if n < 2 else [0.03, 0.03], (7, 5, 3)[n], "fer", graine=graine + 7)
    if n < 2:
        _tube(F, [(0, y, h - 0.18), (0, y, z + 0.03)], [0.016, 0.016], 5, "fer", graine=graine)
        _tube(F, [(0, y - 0.012, z + 0.05), (0.02, y - 0.012, z + 0.30)], [0.012, 0.004], 4, "fer", graine=graine)
    for c, plat, charge in ((a, 0.50, "ballot"), (b, 0.38, "poids")):
        for q in range(4):
            t = math.pi / 4 + q * math.pi / 2
            coin = v3(c[0] + 0.33 * math.cos(t), y + 0.33 * math.sin(t), plat + 0.03)
            if n < 2 or q % 2:
                _tube(F, [c - (0, 0, 0.02), coin] if n else [c - (0, 0, 0.02), (c + coin) / 2 + (0.008, 0, 0), coin], [0.010] * (2 if n else 3), 4 if n == 0 else 3, "fer", graine=graine + q, bouts=(False, False))
        lames = 4 if n < 2 else 1
        for q in range(lames):
            x = c[0] - 0.27 + 0.54 * (q + 0.5) / lames
            _lame(F, n, (x, y - 0.27, plat), (x, y + 0.27, plat), 0.54 / lames - 0.006, 0.03, graine + 12 + q + int(c[0] * 9))
        if n < 2:
            for s in (-1, 1):
                _lame(F, n, (c[0] - 0.28, y + 0.22 * s, plat - 0.03), (c[0] + 0.28, y + 0.22 * s, plat - 0.03), 0.06, 0.03, graine + 18 + s)
        if charge == "ballot":
            T = Forme()
            _ballot(T, n, graine + 20, 0.52, 0.40, 0.36, "toile", 2, 0.7)
            F.ajouter(T.tourner(0.12), (c[0], y, plat + 0.012))
        else:
            for k, (dx, dy, r, hh) in enumerate(((-0.10, 0.04, 0.10, 0.20), (0.12, 0.07, 0.08, 0.16), (0.03, -0.13, 0.065, 0.13), (0.16, -0.10, 0.045, 0.09)) if n < 2 else ((0, 0, 0.17, 0.2),)):
                _empile(F, n, "fer", [(c[0] + dx, y + dy, plat + 0.015, r, r), (c[0] + dx, y + dy, plat + 0.015 + hh * 0.75, r * 0.92, r * 0.92), (c[0] + dx, y + dy, plat + 0.015 + hh, r * 0.4, r * 0.4)], (11, 7, 5), graine + 25 + k, 0.8, 0.4)
                if n == 0:
                    zz = plat + 0.015 + hh
                    _tube(F, [(c[0] + dx + 0.3 * r * math.cos(t), y + dy, zz + 0.45 * r * math.sin(t)) for t in (math.pi * q / 5 for q in range(6))], [0.007] * 6, 4, "fer", bouts=(False, False))
    # Au pied : un sac qui attend, et le gros poids de pierre à anneau.
    if n < 2:
        _empile(F, n, "pierre_taille", [(0.42, 0.10, -0.1, 0.17, 0.17), (0.42, 0.10, 0.16, 0.16, 0.16), (0.42, 0.10, 0.23, 0.09, 0.09)], (11, 7, 5), graine + 40, bosse=0.03)
        _tube(F, [(0.42 + 0.06 * math.cos(t), 0.10, 0.23 + 0.07 * math.sin(t)) for t in (math.pi * q / 5 for q in range(6))], [0.010] * 6, 4, "fer", bouts=(False, False))
        _sac_couche(F, n, (-0.36, 0.10, -0.02), 0.62, 0.36, 0.24, 0.5, graine + 41)


def ballots(F, n, graine):
    """Les ballots d'un marchand de draps, à l'abri de la boue sur deux madriers : de grosses balles cordées, un rouleau de garance et
    un de guède échappés dessus."""
    for y in (-0.26, 0.30):
        _poutre(F, (-0.80, y, -0.12), (0.80, y, -0.12), 0.36, 0.12, n, graine + 50 + int(y * 9), dos=True, biseau=0.018)
    debut = len(F.points)
    for k, (x, y, z, l, p, h, cap, nom, cordes) in enumerate(((-0.36, 0.04, -0.03, 0.84, 0.92, 0.52, 0.04, "toile", 2), (0.44, -0.04, -0.03, 0.74, 0.86, 0.47, -0.07, "toile", 2), (-0.02, 0.06, 0.45, 0.92, 0.66, 0.44, 0.16, "toile", 3), (-0.30, -0.33, 0.455, 0.50, 0.34, 0.26, -0.3, "drap_brun", 2))):
        T = Forme()
        _ballot(T, n, graine + 7 * k, l, p, h, nom, cordes, 0.25 + 0.2 * k)
        F.ajouter(T.tourner(cap), (x, y, z))
    for k, (a, b, r, nom) in enumerate((((-0.44, 0.01, 0.960), (0.40, 0.08, 0.950), 0.085, "garance"), ((-0.34, 0.19, 0.945), (0.47, 0.235, 0.935), 0.075, "guede"), ((0.24, -0.27, 0.515), (0.68, -0.30, 0.515), 0.070, "gaude"))):
        if n < 2 or k < 1:
            _rouleau(F, n, nom, a, b, r, graine + 30 + k)
    if n < 2:  # le rouleau de gaude se déroule sur le devant de la balle
        chute = ((-0.285, 0.447), (-0.38, 0.452), (-0.455, 0.430), (-0.505, 0.350), (-0.520, 0.240), (-0.522, 0.130))

        def deroule(u, v):
            s = (1 - v) * (len(chute) - 1)
            i = min(int(s), len(chute) - 2)
            y, z = (chute[i][m] * (1 - s + i) + chute[i + 1][m] * (s - i) for m in (0, 1))
            return v3(0.27 + 0.38 * u, y - 0.03 * u - 0.010 * math.sin(11 * u + 1.0) * (1 - v) ** 1.5, z)
        _peau(F, n, "gaude", deroule, (6, 3, 1)[n], (10, 5, 1)[n], lambda u, v: 0.35 * max(0.0, 0.5 - v), graine + 40, 0.8, plis=lambda u, v: math.sin(11 * u + 1.0))
    F.points[debut:] = [p + (0, 0, 0.07) for p in F.points[debut:]]


def tonneaux_en_pile(F, n, graine):
    """Cinq tonneaux couchés sur leur chantier, trois dessous et deux dessus, le robinet mis à l'un, une écuelle dessous."""
    for y in (-0.28, 0.28):
        _poutre(F, (-1.14, y, -0.108), (1.14, y, -0.108), 0.386, 0.16, n, graine + int(y * 5), dos=True, biseau=0.02)
    tirage = random.Random(graine)
    z = 0.10 + 0.33
    for k, (x, zz) in enumerate(((-0.74, z), (0.0, z), (0.74, z), (-0.37, z + 0.615), (0.37, z + 0.615))):
        _tonneau_couche(F, n, graine + 5 + k, (x, tirage.uniform(-0.025, 0.025), zz), math.pi / 2 + (math.pi if k % 2 else 0) + tirage.uniform(-0.03, 0.03))
    if n < 2:
        for k, x in enumerate((-1.12, -0.37, 0.37, 1.12)):  # les cales
            for y in (-0.28, 0.28):
                T = Forme()
                g.bloc(T, -0.075, 0.075, -0.05, 0.05, 0, 0.10, n, graine + 20 + k, couche="poutre", biseau=0.014)
                T.points = [p * (1 - 0.8 * max(0.0, p[2]) / 0.12, 1, 1) for p in T.points]
                F.ajouter(T, (x, y, 0.09))
        _tube(F, [(0, -0.42, 0.24), (0, -0.53, 0.235), (0, -0.545, 0.19)], [0.016, 0.018, 0.014], 6, "poutre", graine=graine)
        boule(F, (0, -0.51, 0.275), (0.012, 0.03, 0.02), 1, "pain", graine)
        _pot(F, n, (0.0, -0.50, -0.01), 0.085, 0.075, "ecuelle", graine + 30, "pain")


def coffre(F, n, graine):
    """Un coffre ferré : couvercle bombé, pentures, serrure et deux poignées."""
    l, p, h = 0.88, 0.48, 0.36
    tirage = random.Random(graine)
    for y, s in ((-p / 2, -1), (p / 2, 1)):
        for k in range(3 if n < 2 else 1):
            m = 3 if n < 2 else 1
            b = l / 2 + 0.015 * (n == 2)
            _lame(F, n, (-b, y, 0.03 + h * (k + 0.5) / m), (b, y, 0.03 + h * (k + 0.5) / m), h / m - 0.004, 0.03, graine + k + 5 * s, (0, s, 0))
        if n < 2:  # entre les planches, le noir du dedans
            F.plaque([(-s * l / 2, y - s * 0.012, 0.03), (s * l / 2, y - s * 0.012, 0.03), (s * l / 2, y - s * 0.012, 0.03 + h), (-s * l / 2, y - s * 0.012, 0.03 + h)][::-1], "couleurs", _noir(4), 0.0)
    for x, s in ((-l / 2, -1), (l / 2, 1)):
        _lame(F, n, (x, -p / 2, 0.03 + h / 2), (x, p / 2, 0.03 + h / 2), h, 0.03, graine + 12 + s, (s, 0, 0))
    F.plaque([(-l / 2, -p / 2, 0.04), (-l / 2, p / 2, 0.04), (l / 2, p / 2, 0.04), (l / 2, -p / 2, 0.04)], "planches", [(0, 0), (0, p), (l, p), (l, 0)], 0.2)
    if n < 2:
        for x in (-l / 2 + 0.06, l / 2 - 0.06):  # les patins, qui rattrapent le sol
            _lame(F, n, (x, -p / 2 - 0.01, -0.13), (x, p / 2 + 0.01, -0.13), 0.08, 0.34, graine + 14 + int(x * 3))
    # Le couvercle : une voûte de lames, ses joues, ses bandes de fer.
    pas = (7, 4, 2)[n]
    arc = lambda t, r=0.0: ((p / 2 + 0.015 + r) * -math.cos(t), 0.03 + h + 0.012 + (0.165 + r) * math.sin(t))
    for k in range(pas):
        t0, t1 = math.pi * k / pas, math.pi * (k + 1) / pas
        (y0, z0), (y1, z1) = arc(t0), arc(t1)
        v = tirage.uniform(0.3, 0.8)
        F.plaque([(-l / 2 - 0.02, y0, z0), (l / 2 + 0.02, y0, z0), (l / 2 + 0.02, y1, z1), (-l / 2 - 0.02, y1, z1)], "poutre", [(-k * 0.1, 0), (-k * 0.1, l), (-k * 0.1 - 0.09, l), (-k * 0.1 - 0.09, 0)], v)
    for s in (-1, 1):
        joue = [(s * (l / 2 + 0.02), *arc(math.pi * k / pas)) for k in range(pas + 1)]
        F.plaque(joue[::-s] if s > 0 else joue[::1], "poutre", [(q[1], q[2]) for q in (joue[::-s] if s > 0 else joue[::1])], 0.3)
    F.plaque([(-l / 2 - 0.02, -p / 2 - 0.015, 0.03 + h + 0.012), (-l / 2 - 0.02, p / 2 + 0.015, 0.03 + h + 0.012), (l / 2 + 0.02, p / 2 + 0.015, 0.03 + h + 0.012), (l / 2 + 0.02, -p / 2 - 0.015, 0.03 + h + 0.012)], "poutre", [(0, 0), (0, p), (l, p), (l, 0)], 0.1)
    F.plaque([(-l / 2, -p / 2, 0.03 + h), (l / 2, -p / 2, 0.03 + h), (l / 2, p / 2, 0.03 + h), (-l / 2, p / 2, 0.03 + h)], "poutre", [(0, 0), (l, 0), (l, p), (0, p)], 0.0)
    bandes = (-l / 2 + 0.03, -0.16, 0.16, l / 2 - 0.03) if n < 2 else ()
    for x in bandes:
        for k in range(pas):
            (y0, z0), (y1, z1) = arc(math.pi * k / pas, 0.008), arc(math.pi * (k + 1) / pas, 0.008)
            F.plaque([(x - 0.022, y0, z0), (x + 0.022, y0, z0), (x + 0.022, y1, z1), (x - 0.022, y1, z1)], "fer", [(0, k * 0.1), (0.044, k * 0.1), (0.044, k * 0.1 + 0.09), (0, k * 0.1 + 0.09)], 0.7, 0.5)
            (a0, b0), (a1, b1) = arc(math.pi * k / pas, -0.004), arc(math.pi * (k + 1) / pas, -0.004)
            for s in (-1, 1):
                F.plaque([(x + s * 0.022, a0, b0), (x + s * 0.022, y0, z0), (x + s * 0.022, y1, z1), (x + s * 0.022, a1, b1)][::-s], "fer", [(0, 0), (0.01, 0), (0.01, 0.09), (0, 0.09)][::-s], 0.4, 0.3)
        for y, s in ((-p / 2 - 0.022, -1), (p / 2 + 0.022, 1)):
            _lame(F, 1, (x, y, 0.03), (x, y, 0.03 + h), 0.044, 0.008, graine + 20, (0, s, 0), "fer")
        if n == 0:
            for q in range(4):  # les clous
                boule(F, (x, -p / 2 - 0.028, 0.08 + 0.09 * q), (0.009, 0.006, 0.009), 2, "poisson", graine + q)
    if n < 2:
        _lame(F, 1, (0, -p / 2 - 0.024, 0.20), (0, -p / 2 - 0.024, 0.36), 0.12, 0.014, graine + 30, (0, -1, 0), "fer")
        _lame(F, 1, (0, -p / 2 - 0.036, 0.28), (0, -p / 2 - 0.036, 0.42), 0.045, 0.012, graine + 31, (0, -1, 0), "fer")
        for s in (-1, 1):
            _tube(F, [(s * (l / 2 + 0.018 + 0.035 * math.sin(t)), 0.085 * math.cos(t), 0.27 - 0.05 * math.sin(t)) for t in (math.pi * q / (6 if n == 0 else 4) for q in range(7 if n == 0 else 5))], [0.009] * (7 if n == 0 else 5), 5 if n == 0 else 4, "fer", bouts=(False, False))


def sacs_en_tas(F, n, graine):
    """Des sacs de grain jetés en tas sur un lit de paille ; l'un, ouvert, laisse couler son blé."""
    _empile(F, n, "chaume", [(0, 0, -0.30, 0.74, 0.54), (0, 0, -0.02, 0.72, 0.52), (0, 0.02, 0.035, 0.60, 0.42), (0, 0.05, 0.04, 0.2, 0.15)], (18, 9, 5), graine + 70, 0.6, bosse=0.045, cote=0.8)
    places = ((-0.40, 0.14, -0.01, 0.68, 0.42, 0.27, 1.45), (0.04, 0.15, -0.01, 0.70, 0.44, 0.28, 1.68), (0.47, 0.13, -0.01, 0.68, 0.42, 0.26, 1.5), (-0.18, 0.14, 0.23, 0.74, 0.42, 0.26, 0.14), (0.26, 0.16, 0.24, 0.70, 0.40, 0.25, -0.35), (0.02, 0.15, 0.46, 0.68, 0.40, 0.25, 1.1))
    for k, (x, y, z, l, p, h, cap) in enumerate(places if n < 2 else ((0, 0.16, -0.03, 1.35, 0.72, 0.34, 0.0), (0.02, 0.16, 0.26, 0.95, 0.55, 0.42, 0.1))):
        _sac_couche(F, n, (x, y, z), l, p, h, cap, graine + 5 * k, 0.05 * (-1) ** k * (k > 2))
    _sac_ouvert(F, n, (-0.46, -0.32, -0.02), 0.19, 0.40, "fromage", graine + 50)
    if n < 2:
        T = Forme()
        _empile(T, n, "fromage", [(0, 0, -0.02, 0.23, 0.17), (0, 0, 0.03, 0.13, 0.10), (0.01, 0, 0.065, 0.03, 0.02)], (13, 8, 5), graine + 60, 0.7, bosse=0.12)
        F.ajouter(T, (0.06, -0.33, 0.02))
        F.ajouter(_pelle_a_grain(n, graine + 61), (0.18, -0.35, 0.07))


def _pelle_a_grain(n, graine):
    """Une pelle de bois creuse, manche court, posée sur son tas."""
    T = Forme()
    _tube(T, [(0.10, 0, 0.02), (0.36, 0.03, 0.06)], [0.016, 0.014], (6, 4, 3)[n], "bois_clair", graine=graine)
    _peau(T, n, "bois_clair", lambda u, v: v3(-0.12 + 0.24 * u, (v - 0.5) * 0.17, 0.045 * (2 * v - 1) ** 2 + 0.012 * u), (3, 2, 1)[n], (4, 3, 2)[n], None, graine)
    return T.tourner(0.5)


# ---------- Les charrettes chargées ----------

def chariot_bache(F, n, graine):
    """Le chariot d'un marchand : la charrette du kit sous une bâche tendue sur quatre arceaux, les pans noués devant et derrière,
    ses ballots, son seau et sa lanterne."""
    from kit import deteler
    _caisse_roulante(F, n, graine)
    zb, demi, bas = 0.82, 0.71, 1.40
    haut, bouts = 2.42, (-1.24, 1.22)
    arcs = (-1.10, -0.38, 0.36, 1.08)
    galbe = lambda t: (-math.cos(math.pi * t), math.sin(math.pi * t) ** 0.8)  # t de 0 (à gauche) à 1 (à droite)

    def bache(u, v, e=0.0):
        y = bouts[0] + (bouts[1] - bouts[0]) * v
        entre = min(abs(y - a) for a in arcs) / 0.37
        creux = 0.055 * min(1.0, entre) ** 1.6 * (n < 2)
        x, z = galbe(u)
        lache = 0.05 * math.sin(13 * v * 2.4 + 2.0) * (1 - math.sin(math.pi * u)) ** 2 * (n == 0)
        return v3(x * (demi + e - creux), y, bas - 0.16 * (1 - math.sin(math.pi * u)) ** 3 + lache + (haut - bas + e - creux * 1.3) * z)
    # u court de droite à gauche vu de dessus : la bâche regarde dehors.
    _peau(F, n, "toile", lambda u, v: bache(1 - v, u), (13, 6, 2)[n], (12, 8, 5)[n], None, graine + 1, 0.62, plis=lambda u, v: math.cos(2 * math.pi * u * 3.4) * 0.6)
    if n < 2:
        for k, y in enumerate(arcs):
            m = 9 if n == 0 else 6
            pts = [v3(galbe(t)[0] * (demi - 0.03), y, zb + 0.35) if t in (0, 1) else v3(galbe(t)[0] * (demi - 0.055 - 0.015 * n), y, bas + (haut - 0.055 - 0.015 * n - bas) * galbe(t)[1]) for t in (q / m for q in range(m + 1))]
            _tube(F, pts, [0.018] * len(pts), 5 if n == 0 else 3, "bois_clair", graine=graine + 5 + k, bouts=(False, False))
        for k, y in enumerate((-0.74, 0.0, 0.72)):  # les cordes qui la tiennent aux ridelles
            for s in (-1, 1):
                _corde(F, n, [bache(0.0 if s < 0 else 1.0, (y - bouts[0]) / (bouts[1] - bouts[0])) + (0, 0, 0.03), (s * (demi + 0.02), y + 0.05, zb + 0.44)], graine + 10 + k, 0.009)
    # Les bouts : devant, la toile froncée laisse un œil ; derrière, elle est relevée sur la charge. Ils ont les mailles de la bâche,
    # pour s'y coudre sans jour.
    for bout, y, s, ouvert in ((0, bouts[0], -1, 0.42), (1, bouts[1], 1, 0.74)):
        c = v3(0, y + s * 0.10, bas + 0.36)

        def fronce(u, v, y=y, s=s, ouvert=ouvert, c=c):
            t = u if s < 0 else 1 - u
            bord = bache(t, 0.0 if s < 0 else 1.0)
            dedans = c + (bord - c) * ouvert * (1, 1, 0.9 if bord[2] < c[2] else 1.0)
            return bord * (1 - v) + dedans * v + v3(0, s * 0.03 * math.sin(26 * u) * v * (n < 2), 0)
        _peau(F, n, "toile", fronce, (12, 8, 5)[n], (3, 1, 1)[n], None, graine + 20 + bout, 0.5, plis=lambda u, v: math.sin(26 * u) * v)
    # Ce qu'on voit dedans : des ballots, un coffre, un tapis roulé, un sac.
    for k, (x, y, z, l, p, h, cap, nom) in enumerate(((-0.26, 0.74, 0.0, 0.56, 0.62, 0.50, 0.1, "toile"), (0.32, 0.78, 0.0, 0.50, 0.52, 0.42, -0.1, "drap_brun"), (0.02, 0.62, 0.47, 0.72, 0.50, 0.36, 0.08, "toile"), (0.0, -0.72, 0.0, 1.0, 0.62, 0.46, 0.0, "toile"))):
        if n < 2 or k == 0:
            T = Forme()
            _ballot(T, max(n, 1), graine + 30 + k, l, p, h, nom, 1 if n else 2)
            F.ajouter(T.tourner(cap), (x, y, zb + 0.03 + z))
    if n < 2:
        _rouleau(F, n, "garance", (-0.42, 1.0, zb + 0.92), (0.42, 1.0, zb + 0.90), 0.075, graine + 40)
        _rouleau(F, n, "gaude", (-0.30, 1.05, zb + 0.51), (0.45, 1.10, zb + 0.49), 0.06, graine + 41)
        S = Forme()
        _seau(S, n, (0, 0, -0.34), graine + 42)
        F.ajouter(S, (0.34, 1.26, 0.62))
        F.ajouter(_fut(n, graine + 43, 0.15, 0.40, (12, 7, 5)).tourner(math.pi / 2, "x"), (-0.86, 0.95, 1.02))
        _tube(F, [(0.0, -1.36, 2.12), (0.0, -1.38, 1.99)], [0.006, 0.006], 4, "fer", graine=graine, bouts=(False, False))
        g.bloc(F, -0.055, 0.055, -1.435, -1.325, 1.78, 1.96, 1, graine, couche="verre", faces="agdf")
        _tube(F, [(0, -1.38, 1.95), (0, -1.38, 2.02)], [0.09, 0.012], 4 if n else 6, "fer")
        _tube(F, [(0, -1.38, 1.76), (0, -1.38, 1.785)], [0.075, 0.075], 4 if n else 6, "fer")
    deteler(F)


def charrette_de_tonneaux(F, n, graine):
    """La charrette du vigneron : trois tonneaux en travers, deux dessus, tenus par des cales et deux cordes."""
    from kit import deteler
    _caisse_roulante(F, n, graine)
    z = 0.84 + 0.36
    places = ((0.0, -0.76, z), (0.0, 0.0, z), (0.0, 0.76, z), (0.0, -0.38, z + 0.625), (0.0, 0.38, z + 0.625))
    for k, (x, y, zz) in enumerate(places if n < 2 else (places[0], places[1], places[2], (0.0, 0.0, z + 0.60))):
        T = Forme()
        if n == 2 and k == 1:  # pris entre les autres : un rondin suffit
            _tube(T, [(-0.45, 0, 0), (0.45, 0, 0)], [0.34, 0.34], 6, "poutre", graine=graine + 5, variation=0.4, couche_bout="planches")
        else:
            _tonneau_couche(T, n, graine + 5 + k, (0, 0, 0), math.pi * (k % 2) + 0.02 * (k - 2))
        F.ajouter(T, (x + 0.02 * (k % 3 - 1), y, zz))
    if n < 2:
        for x in (-0.22, 0.24):  # les cordes, passées par-dessus et nouées aux ridelles de bout
            pts = [(x, -1.20, 0.86), (x, -1.14, z + 0.10), (x, -0.60, z + 0.95), (x, -0.38, z + 1.0), (x, 0.38, z + 1.0), (x, 0.60, z + 0.95), (x, 1.14, z + 0.10), (x, 1.20, 0.86)]
            _corde(F, n, pts, graine + 20 + int(x * 9), 0.014)
        F.ajouter(_entonnoir(n, graine + 25), (0.42, 1.24, 0.98))
    deteler(F)


def _entonnoir(n, graine):
    """Le grand entonnoir de bois du tonnelier, pendu derrière la charrette."""
    T = Forme()
    _empile(T, n, "poutre", [(0, 0, -0.16, 0.03, 0.03), (0, 0, -0.06, 0.035, 0.035), (0, 0, 0.10, 0.15, 0.15), (0, 0, 0.085, 0.13, 0.13), (0, 0, -0.03, 0.02, 0.02)], (11, 7, 4), graine, fermes=(True, True))
    return T.tourner(math.radians(80), "x")


# ---------- La justice, le mât, les jeux ----------

def _planche_percee(F, n, x0, x1, y, z0, z1, ep, trous, vers_le_haut, graine):
    """Une planche de champ dont un bord est échancré de demi-cercles : la moitié d'un carcan."""
    m = (7, 4, 1)[n]
    coupes = [x0]
    for c, r in trous if n < 2 else ():
        coupes += [c - r * math.cos(math.pi * i / m) for i in range(m + 1)]
    coupes.append(x1)

    def echancre(x):
        for c, r in trous if n < 2 else ():
            if abs(x - c) < r:
                return math.sqrt(max(0.0, r * r - (x - c) ** 2))
        return 0.0
    bas = lambda x: z0 + (0 if vers_le_haut else echancre(x))
    haut = lambda x: z1 - (echancre(x) if vers_le_haut else 0)
    v, d = random.Random(graine).random(), random.Random(graine + 1).uniform(0, 3)
    for a, b in zip(coupes, coupes[1:]):
        if b - a < 1e-6:
            continue
        for s in (-1, 1):
            p = [(a, y + s * ep / 2, bas(a)), (b, y + s * ep / 2, bas(b)), (b, y + s * ep / 2, haut(b)), (a, y + s * ep / 2, haut(a))]
            F.plaque(p[::-s], "poutre", [(q[2] + d, q[0]) for q in p[::-s]], v, 0.1)
        for f, s in ((haut, 1), (bas, -1)):
            p = [(a, y - ep / 2, f(a)), (b, y - ep / 2, f(b)), (b, y + ep / 2, f(b)), (a, y + ep / 2, f(a))]
            F.plaque(p[::s], "poutre", [(q[1] + d, q[0]) for q in p[::s]], v * 0.7, 0.4)
    for x, s in ((x0, -1), (x1, 1)):
        p = [(x, y - ep / 2, z0), (x, y + ep / 2, z0), (x, y + ep / 2, z1), (x, y - ep / 2, z1)]
        F.plaque(p[::s], "bois_clair", [(q[1], q[2]) for q in p[::s]], v * 0.6, 0.2)


def pilori(F, n, graine):
    """Le pilori : un massif de pierre, un plancher où l'on monte par trois marches, le carcan à trois trous sur son poteau, des
    fers ; à son pied, ce que la foule a jeté."""
    tirage = random.Random(graine)
    # Le massif : deux assises de pierre ébréchée, un remplissage sombre derrière les joints.
    r, zp = 0.80, 0.92
    if n == 2:
        g.bloc(F, -r, r, -r + 0.16, r + 0.16, -0.35, zp, 2, graine, faces="agdhf", variation=0.5)
    else:
        g.bloc(F, -r + 0.05, r - 0.05, -r + 0.21, r + 0.11, -0.35, zp - 0.06, 1, graine, couche="moellons", faces="agdhf")
        k = 0
        for a, (z0, z1) in enumerate(((-0.35, 0.12), (0.12, 0.49), (0.49, zp - 0.05))):
            for face in range(4):
                x = -r + (0.0 if a % 2 else 0.17)
                debut = -r
                coupes = [-r]
                while debut < r - 1e-6:
                    pas = tirage.uniform(0.34, 0.56)
                    fin = r if r - debut - pas < 0.24 else debut + pas
                    coupes.append(fin)
                    debut = fin
                for u0, u1 in zip(coupes, coupes[1:]):
                    P = Forme()
                    g.bloc(P, u0 + 0.004, u1 - 0.004, -r - tirage.uniform(0.0, 0.03), -r + 0.16, z0 + 0.004, z1 - 0.004, n, graine + 3 + k, couche="pierre_taille", faces="agdhb" if n == 0 else "agdh", biseau=0.028, jeu=0.012)
                    F.ajouter(P.tourner(face * math.pi / 2), (0, 0.16, 0))
                    k += 1
    # Le plancher déborde ; ses planches ne s'arrêtent pas au même endroit.
    for k in range(7 if n < 2 else 1):
        m = 7 if n < 2 else 1
        x = -0.90 + 1.80 * (k + 0.5) / m
        _lame(F, n, (x, -0.76 - tirage.uniform(0, 0.05), zp + 0.01), (x, 1.06 + tirage.uniform(-0.03, 0.03), zp + 0.01), 1.80 / m - 0.008, 0.055, graine + 60 + k)
    for k, (y, z) in enumerate(((-1.06, 0.24), (-0.88, 0.48), (-0.72, 0.71)) if n < 2 else ((-0.9, 0.4),)):  # les marches
        _poutre(F, (-0.42, y + 0.04, z - 0.04), (0.42, y + 0.04, z - 0.04), 0.27, 0.08, n, graine + 70 + k, dehors=(0, 0, 1), dos=True, biseau=0.018)
    for s in (-1, 1):
        _poutre(F, (s * 0.36, -1.10, -0.30), (s * 0.36, -0.62, 0.72), 0.09, 0.16, n, graine + 75 + s, dehors=(s, 0, 0), dos=True)
    # Deux montants, une traverse, un petit toit de bardeaux ; le carcan coulisse entre eux, à hauteur de cou d'un homme debout.
    yp, zt, xm = 0.10, 2.92, 0.68
    for s in (-1, 1):
        _poutre(F, (s * xm, yp, zp - 0.1), (s * xm, yp, zt), 0.17, 0.17, n, graine + 80 + s, dos=True, biseau=0.028)
        if n < 2:
            _poutre(F, (s * xm, yp + 0.52, zp), (s * xm, yp + 0.06, zp + 0.86), 0.09, 0.09, n, graine + 83 + s, dehors=(s, 0, 0), dos=True)
            _poutre(F, (s * (xm - 0.05), yp, zt - 0.34), (s * (xm - 0.34), yp, zt - 0.03), 0.08, 0.08, n, graine + 86 + s, dos=True)
    _poutre(F, (-0.90, yp, zt + 0.05), (0.90, yp, zt + 0.05), 0.16, 0.16, n, graine + 82, dehors=(0, 0, 1), dos=True, biseau=0.025)
    demi, haut_, xt = 0.46, 0.34, 0.98
    for s in (-1, 1):
        # Vu du dehors, le pan de devant va de gauche à droite, celui de derrière revient.
        bas, faite = v3(s * xt, yp + s * demi, zt + 0.12), v3(s * xt, yp, zt + 0.12 + haut_)
        _pan_de_bardeaux(F, n, bas, bas * (-1, 1, 1), faite * (-1, 1, 1), faite, graine + 92 + s)
        joue = [v3(s * (xt - 0.05), yp - demi + 0.05, zt + 0.12), v3(s * (xt - 0.05), yp + demi - 0.05, zt + 0.12), v3(s * (xt - 0.05), yp, zt + 0.11 + haut_)]
        F.plaque(joue[::s], "planches", [(p[1], p[2]) for p in joue[::s]], 0.35)
    _poutre(F, (-xt - 0.03, yp, zt + 0.14 + haut_), (xt + 0.03, yp, zt + 0.14 + haut_), 0.13, 0.06, n, graine + 84, dehors=(0, 0, 1), dos=True)
    zc, y = zp + 1.40, yp
    trous = ((-0.36, 0.055), (0.0, 0.088), (0.36, 0.055))
    _planche_percee(F, n, -0.60, 0.60, y, zc - 0.21, zc, 0.075, trous, True, graine + 85)
    _planche_percee(F, n, -0.60, 0.60, y, zc + (0.004 if n < 2 else 0.0), zc + 0.20, 0.075, trous, False, graine + 87)
    if n < 2:
        _lame(F, 1, (-0.52, y - 0.042, zc - 0.17), (-0.52, y - 0.042, zc + 0.16), 0.05, 0.012, graine + 90, (0, -1, 0), "fer")
        _lame(F, 1, (0.52, y - 0.042, zc - 0.17), (0.52, y - 0.042, zc + 0.16), 0.05, 0.012, graine + 90, (0, -1, 0), "fer")
        g.bloc(F, 0.48, 0.56, y - 0.085, y - 0.045, zc - 0.10, zc - 0.01, n, graine + 91, couche="fer", faces="agdhb", biseau=0.008)
        for s in (-1, 1):  # les fers, au bout d'une chaîne, sur chaque montant
            a = v3(s * xm, yp - 0.095, zp + 0.78)
            m = 6 if n == 0 else 3
            pts = [a + v3(s * 0.05 * math.sin(math.pi * q / m), -0.05 * q / m, -0.40 * q / m) for q in range(m + 1)]
            if n == 0:
                for q in range(m):  # maillon après maillon, un quart de tour entre deux
                    p, d = (pts[q] + pts[q + 1]) / 2, pts[q + 1] - pts[q]
                    e = v3(0.022, 0, 0) if q % 2 else v3(0, 0.022, 0)
                    _tube(F, [p + d * 0.62 * math.cos(t) + e * math.sin(t) for t in (2 * math.pi * w / 6 for w in range(7))], [0.007] * 7, 3, "fer", bouts=(False, False))
            else:
                _tube(F, pts, [0.012] * len(pts), 3, "fer", bouts=(False, False))
            c = pts[-1] - (0, 0, 0.055)
            _tube(F, [c + (0.055 * math.cos(t), 0, 0.055 * math.sin(t)) for t in (2 * math.pi * w / 9 for w in range(10))], [0.012] * 10, 4, "fer", bouts=(False, False))
        # Le méfait du jour, sur un parchemin cloué au montant.
        xp, yp_ = -xm, yp - 0.088
        F.plaque([(xp - 0.10, yp_, zc - 0.16), (xp + 0.10, yp_, zc - 0.15), (xp + 0.095, yp_ - 0.002, zc + 0.10), (xp - 0.095, yp_ - 0.002, zc + 0.09)], "couleurs", [case("ecru", u, v) for u, v in ((0.2, 0.2), (0.6, 0.2), (0.6, 0.8), (0.2, 0.8))], 0.9)
        for q in range(4):
            x, z = xp - 0.07, zc - 0.10 + 0.045 * q
            F.plaque([(x, yp_ - 0.004, z), (x + 0.13 - 0.02 * (q % 2), yp_ - 0.004, z), (x + 0.13 - 0.02 * (q % 2), yp_ - 0.004, z + 0.014), (x, yp_ - 0.004, z + 0.014)], "couleurs", [case("charbon", 0.3, 0.3), case("charbon", 0.6, 0.3), case("charbon", 0.6, 0.35), case("charbon", 0.3, 0.35)], 0.2)
        # Choux, navets et œufs jetés.
        for k, (x, y_, z, r_, nom) in enumerate(((-0.52, -0.28, zp + 0.09, 0.075, "chou"), (0.38, -0.46, zp + 0.075, 0.045, "navet"), (0.62, 0.02, zp + 0.07, 0.04, "pomme"), (-0.22, -0.52, zp + 0.065, 0.035, "oignon"), (-0.86, -0.80, 0.06, 0.08, "chou"), (0.72, -0.92, 0.035, 0.045, "navet"))):
            boule(F, (x, y_, z), (r_, r_ * 0.94, r_ * 0.86), n, nom, graine + 100 + k)


def _rameau_en_anneau(F, n, c, R, r, graine, brins=30):
    """Une couronne de feuillage persistant autour de c : un boudin touffu, hérissé de petites feuilles de près."""
    k = (18, 10, 6)[n]
    tirage = random.Random(graine)
    pts = [c + v3(R * math.cos(t), R * math.sin(t), 0.02 * math.sin(3 * t)) for t in (2 * math.pi * q / k for q in range(k + 1))]
    cotes = (7, 5, 4)[n]
    debut = len(F.faces)
    _tube(F, pts, [r * (1 + 0.22 * math.sin(5 * q + graine)) if q % k else r for q in range(k + 1)], cotes, "couleurs", graine=graine, bouts=(False, False), variation=0.6)
    for f in range(debut, len(F.faces)):
        i = (f - debut) % cotes
        q = (f - debut) // cotes
        F.uvs[f] = [case("feuille_sombre", (i + a) / cotes, (q % 3 + b) / 3) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
    if n == 0:
        for q in range(brins):
            t, a = 2 * math.pi * (q + tirage.random() * 0.6) / brins, tirage.uniform(0, 6.3)
            o = c + v3(R * math.cos(t), R * math.sin(t), 0)
            d = g.unitaire(v3(math.cos(t) * math.cos(a), math.sin(t) * math.cos(a), math.sin(a)) + v3(-math.sin(t), math.cos(t), 0) * tirage.uniform(0.4, 1.0))
            cote = g.unitaire(np.cross(d, v3(0.3, 0.2, 1))) * tirage.uniform(0.022, 0.036)
            p, bout, teinte = o + d * r * 0.7, o + d * (r + tirage.uniform(0.07, 0.13)), tirage.uniform(0.3, 1.0)
            for s in (1, -1):
                F.plaque([p, (p + bout) / 2 + cote * s, bout, (p + bout) / 2 - cote * s], "couleurs", [case("feuille_sombre", 0.5, 0.1), case("feuille_sombre", 0.9, 0.5), case("feuille_sombre", 0.5, 0.9), case("feuille_sombre", 0.1, 0.5)], teinte)


def _ruban(F, n, nom, haut, long, large, graine, axe=(1, 0, 0), envol=0.10):
    """Un ruban qui pend et que le vent emporte ; il vrille de haut en bas."""
    h, tirage = v3(*haut), random.Random(graine)
    e, p1, vrille = g.unitaire(v3(*axe)), tirage.uniform(0, 6.3), tirage.uniform(-1.6, 1.6)
    d = np.cross(v3(0, 0, 1), e)

    def f(u, v):
        s = 1 - v
        a = vrille * s if n < 2 else 0.0
        cote = e * math.cos(a) + d * math.sin(a)
        return h + cote * ((u - 0.5) * large) + d * (envol * math.sin(4.2 * s + p1) * s) + e * (envol * 0.8 * math.sin(3.1 * s + p1 * 1.7) * s) - (0, 0, long * s)
    _peau(F, n, nom, f, 1, (9, 4, 1)[n], lambda u, v: (1 - v) ** 1.1, graine)


def mat_de_foire(F, n, graine):
    """Le mât de la foire : un sapin écorcé et enduit, sa couronne de buis où pendent les prix — un jambon, une oie, une bourse, une
    écharpe — des rubans, et le pennon du prince au sommet."""
    h = 9.0
    pts = [(0, 0, -0.5), (0.012, 0.0, h * 0.25), (-0.01, 0.015, h * 0.5), (0.008, 0.0, h * 0.75), (0, 0, h - 0.35)] if n == 0 else [(0, 0, -0.5), (0, 0, h * 0.5), (0, 0, h - 0.35)] if n == 1 else [(0, 0, -0.5), (0, 0, h - 0.35)]
    _tube(F, pts, [0.125 - 0.075 * (p[2] + 0.5) / h for p in pts], (11, 7, 4)[n], "poutre", graine=graine, variation=0.85)
    tours, z0, z1 = 5, 1.3, 6.7  # une bande de drap rouge et or monte autour du fût
    m = (9, 5, 4)[n]
    for k in range(tours * m):
        coins = []
        for q, dz in ((k, 0.0), (k + 1, 0.0), (k + 1, 0.17), (k, 0.17)):
            t, z = 2 * math.pi * q / m, z0 + (z1 - z0) * q / (tours * m) + dz
            r_ = (0.125 - 0.075 * (z + 0.5) / h) * (1.0 if n == 0 else 1.12) + 0.012
            coins.append((r_ * math.cos(t), r_ * math.sin(t), z))
        F.plaque(coins, "couleurs", [case("garance" if k // m % 2 == 0 else "gaude", (k % m + a) / m, b) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))], 0.8, 0.0, True)
    # Les coins et les pierres qui le calent.
    if n < 2:
        tirage = random.Random(graine + 1)
        for k in range(8):
            t, c = 2 * math.pi * k / 8 + tirage.uniform(-0.2, 0.2), tirage.uniform(0.11, 0.16)
            P = Forme()
            g.bloc(P, -c, c, -c * 0.8, c * 0.8, -0.24, c * tirage.uniform(0.8, 1.5), n, graine + 2 + k, couche="moellons", faces="agdhf", biseau=0.035, jeu=0.025)
            F.ajouter(P.tourner(t), (0.30 * math.cos(t), 0.30 * math.sin(t), 0))
    else:
        _empile(F, 2, "moellons", [(0, 0, -0.25, 0.42, 0.42), (0, 0, 0.16, 0.30, 0.30)], (6, 6, 6), graine)
    # Le cercle, à sept mètres : deux bras en croix, la couronne, quatre cordes.
    z, R = 7.05, 0.72
    c = v3(0, 0, z)
    _rameau_en_anneau(F, n, c, R, 0.085, graine + 20, 90)
    if n < 2:
        for k in range(2):
            t = k * math.pi / 2 + 0.3
            _tube(F, [c + (R * math.cos(t), R * math.sin(t), 0), c - (R * math.cos(t), R * math.sin(t), 0)], [0.022, 0.022], 5, "bois_clair", graine=graine + 21 + k)
        for k in range(4):
            t = k * math.pi / 2 + 0.3
            _corde(F, n, [c + (R * math.cos(t), R * math.sin(t), 0), (0, 0, z + 0.85)], graine + 23 + k, 0.010)
    # Les prix.
    lieu = lambda t: c + v3(R * math.cos(t), R * math.sin(t), -0.05)
    prix = ((0.3, "jambon"), (1.87, "oie"), (3.44, "bourse"), (5.0, "jambon"))
    if n < 2:
        for k, (t, sorte) in enumerate(prix):
            p = lieu(t)
            _corde(F, n, [p, p - (0, 0, 0.26)], graine + 30 + k, 0.009)
            q = p - (0, 0, 0.25)
            if sorte == "jambon":
                _jambon(F, n, tuple(q), 0.56, graine + 31 + k)
            elif sorte == "oie":
                _volaille(F, n, tuple(q), 0.72, graine + 32)
            else:
                _empile(F, n, "gaude", [(q[0], q[1], q[2] - 0.26, 0.06, 0.06), (q[0], q[1], q[2] - 0.20, 0.10, 0.09), (q[0], q[1], q[2] - 0.10, 0.08, 0.075), (q[0], q[1], q[2] - 0.035, 0.028, 0.028), (q[0], q[1], q[2], 0.06, 0.06)], (9, 6, 4), graine + 33, 0.8, bosse=0.05)
    teintes = ("garance", "gaude", "guede", "ecru", "raye_vert", "garance", "gaude", "guede")
    for k in range(8 if n < 2 else 4):
        t = 2 * math.pi * k / (8 if n < 2 else 4) + 0.72
        _ruban(F, n, teintes[k], lieu(t), 1.55 + 0.3 * ((k * 5) % 3) / 2, 0.075 if n < 2 else 0.12, graine + 40 + k, (-math.sin(t), math.cos(t), 0), 0.16)
    # Le pennon, à deux queues, sur sa hampe ; un coq de cuivre à la pointe.
    zf = h - 0.42

    def pennon(u, v):
        s = u
        haut_ = 0.52 * (1 - 0.72 * s)
        fourche = 0.0 if s < 0.62 else (s - 0.62) / 0.38 * 0.20 * (2 * v - 1)
        return v3(0.045 + 1.75 * s, 0.10 * math.sin(6.2 * s + 0.6) * s * (n < 2), zf - 0.26 + haut_ * (v - 0.5) + fourche - 0.16 * s * s)
    _peau(F, n, "livree_gueules", pennon, (12, 5, 2)[n], (4, 2, 1)[n], lambda u, v: u ** 1.1, graine + 60, 0.8, plis=lambda u, v: math.cos(6.2 * u))
    _tube(F, [(0, 0, h - 0.4), (0, 0, h - 0.06)], [0.018, 0.012], (6, 4, 3)[n], "fer", graine=graine)
    boule(F, (0, 0, h - 0.045), (0.05, 0.05, 0.045), n, "gaude", graine)


def treteaux(F, n, graine):
    """Les tréteaux des farceurs : un plancher sur des chevalets, une toile peinte au fond — un château, un soleil, des collines —,
    deux rideaux, une jupe rayée devant, un escabeau, un tambour."""
    zp, l, y0, y1 = 1.05, 1.74, -1.10, 0.98
    lames = 9 if n < 2 else 1
    tirage = random.Random(graine)
    for k in range(lames):
        y = y0 + (y1 - y0) * (k + 0.5) / lames
        _lame(F, n, (-l - tirage.uniform(0, 0.05), y, zp), (l + tirage.uniform(0, 0.05), y, zp), (y1 - y0) / lames - 0.008, 0.05, graine + k, couche="planches" if k % 2 else "poutre")
    for x in (-1.45, 0.0, 1.45):
        if n < 2:
            _poutre(F, (x, y0 + 0.08, zp - 0.09), (x, y1 - 0.06, zp - 0.09), 0.10, 0.10, n, graine + 12 + int(x), dehors=(0, 0, 1), dos=True)
        for y in (y0 + 0.25, y1 - 0.25):
            for s in (-1, 1) if n < 2 else (0,):
                _poutre(F, (x + s * 0.05, y + s * 0.26, -0.32), (x, y + s * 0.05, zp - 0.10), 0.075, 0.07, min(n, 2), graine + 15 + int(x * 3 + y * 5) + s, dehors=(1, 0, 0), dos=True)
    # Le cadre du fond et sa toile.
    yf, zh = 1.06, 3.55  # un homme debout passe sous le lambrequin
    for s in (-1, 1):
        _perche(F, n, [(s * 1.62, yf, -0.32), (s * 1.63, yf + 0.01, 1.4), (s * 1.62, yf, zh + 0.06)] if n == 0 else [(s * 1.62, yf, -0.32), (s * 1.62, yf, zh + 0.06)], 0.045, graine + 30 + s)
        if n < 2:
            _perche(F, n, [(s * 1.62, yf + 0.02, zh - 0.12), (s * 1.66, y0 + 0.10, zh - 0.42)], 0.03, graine + 33 + s)
            _perche(F, n, [(s * 1.66, y0 + 0.12, zp - 0.4), (s * 1.66, y0 + 0.12, zh - 0.34)], 0.036, graine + 35 + s)
    _perche(F, n, _courbee((-1.74, yf - 0.01, zh - 0.03), (1.74, yf - 0.01, zh - 0.03), graine + 37), 0.036, graine + 38, bout=0.9)
    fond = lambda x, z, k=0: v3(x, yf - 0.055 - 0.006 * k + 0.018 * math.sin(3.1 * x + 0.6) * (n < 2), z)
    x0, x1, z0, z1 = -1.56, 1.56, zp + 0.03, zh - 0.05

    def ciel(u, v):
        return fond(x0 + (x1 - x0) * u, z0 + (z1 - z0) * v)
    _peau(F, n, "guede", ciel, (12, 6, 1)[n], (3, 1, 1)[n], None, graine + 40, 0.95, dessous=False, plis=lambda u, v: math.cos(3.1 * (x0 + (x1 - x0) * u) + 0.6))

    def peindre(points, nom, k, teinte):
        """Une forme peinte sur la toile : un contour en coordonnées de la toile, posé devant les précédents."""
        F.plaque([fond(x, z, k) for x, z in points], "couleurs", [case(nom, 0.5 + 0.28 * x, (z - z0) / (z1 - z0)) for x, z in points], teinte)
    if n < 2:
        m = 10 if n == 0 else 5
        for k, (nom, base, amp, phase, teinte) in enumerate((("drap_vert", 0.62, 0.16, 0.4, 0.95), ("gaude", 0.36, 0.10, 2.0, 0.75), ("drap_vert", 0.20, 0.09, 4.1, 0.55))):
            haut_ = lambda x: z0 + base + amp * math.sin(2.1 * x + phase) + 0.03 * math.sin(6 * x)
            for q in range(m):
                a, b = x0 + (x1 - x0) * q / m, x0 + (x1 - x0) * (q + 1) / m
                peindre([(a, z0 + 0.01), (b, z0 + 0.01), (b, haut_(b)), (a, haut_(a))], nom, 1 + k + (k > 0), teinte)
        # Le château : deux tours, une courtine, des créneaux, une porte, des toits rouges.
        for a, b, bas, haut_ in ((-0.16, 0.10, 0.50, 1.16), (0.10, 0.62, 0.46, 0.88), (0.62, 0.88, 0.48, 1.24)):
            peindre([(a, z0 + bas), (b, z0 + bas), (b, z0 + haut_), (a, z0 + haut_)], "ecru", 2, 0.95)
            for q in range(3 if b - a < 0.4 else 4):
                w = (b - a) / (5 if b - a < 0.4 else 7)
                peindre([(a + 2 * q * w, z0 + haut_ - 0.005), (a + (2 * q + 1) * w, z0 + haut_ - 0.005), (a + (2 * q + 1) * w, z0 + haut_ + 0.06), (a + 2 * q * w, z0 + haut_ + 0.06)], "ecru", 2, 0.95)
        for a, b, z in ((-0.12, 0.06, 1.22), (0.66, 0.84, 1.30)):
            peindre([(a, z0 + z), (b, z0 + z), ((a + b) / 2, z0 + z + 0.26)], "garance", 3, 0.9)
        peindre([(0.28, z0 + 0.46), (0.44, z0 + 0.46), (0.44, z0 + 0.66), (0.36, z0 + 0.74), (0.28, z0 + 0.66)], "charbon", 3, 0.3)
        for x, z in ((-0.05, 0.86), (0.73, 0.92), (-0.05, 1.02)):
            peindre([(x, z0 + z), (x + 0.05, z0 + z), (x + 0.05, z0 + z + 0.10), (x, z0 + z + 0.10)], "charbon", 3, 0.3)
        # Le soleil et ses rayons, deux nuages.
        sx, sz = -0.92, z0 + 1.32
        for q in range(12):
            a = 2 * math.pi * q / 12
            peindre([(sx + 0.17 * math.cos(a - 0.13), sz + 0.17 * math.sin(a - 0.13)), (sx + (0.34 if q % 2 else 0.27) * math.cos(a), sz + (0.34 if q % 2 else 0.27) * math.sin(a)), (sx + 0.17 * math.cos(a + 0.13), sz + 0.17 * math.sin(a + 0.13))][::1], "gaude", 1, 0.95)
        peindre([(sx + 0.155 * math.cos(2 * math.pi * q / 14), sz + 0.155 * math.sin(2 * math.pi * q / 14)) for q in range(14)], "gaude", 2, 1.0)
        for x, z, e in ((1.12, 1.42, 1.0), (-0.42, 1.52, 0.7)):
            peindre([(x + e * 0.26 * math.cos(2 * math.pi * q / 12) * (1 + 0.12 * math.cos(6 * math.pi * q / 12)), z0 + z + e * 0.085 * math.sin(2 * math.pi * q / 12) * (1.2 if q < 6 else 0.7)) for q in range(12)], "ecru", 1, 1.0)
    else:
        peindre([(x0, z0 + 0.01), (x1, z0 + 0.01), (x1, z0 + 0.55), (x0, z0 + 0.6)], "drap_vert", 1, 0.8)
        peindre([(-0.16, z0 + 0.5), (0.88, z0 + 0.5), (0.88, z0 + 1.1), (-0.16, z0 + 1.1)], "ecru", 2, 0.9)
    # L'envers de la toile, vu de la ruelle : la même, sans peinture.
    _peau(F, n, "ecru", lambda u, v: ciel(1 - u, v) + (0, 0.004, 0), (12, 6, 1)[n], (3, 1, 1)[n], None, graine + 41, 0.6, dessous=False)
    if n < 2:
        # Ce qui la tend : deux lattes en croix, une traverse ; et les pièces d'une toile qui a déjà servi.
        for k, (a, b) in enumerate(((zp + 0.12, zh - 0.14), (zh - 0.14, zp + 0.12), ((zp + zh) / 2, (zp + zh) / 2 + 0.03))):
            _poutre(F, (-1.62, yf + 0.03 + 0.03 * k, a), (1.62, yf + 0.03 + 0.03 * k, b), 0.095, 0.03, n, graine + 42 + k, dehors=(0, 1, 0), dos=True)
        for x, z, l_, h, nom, teinte in ((-0.95, 0.62, 0.34, 0.28, "drap_brun", 0.7), (0.55, 1.28, 0.26, 0.22, "gaude", 0.5), (1.08, 0.40, 0.30, 0.24, "raye_rouge", 0.5)):
            F.plaque([v3(q, yf - 0.038 + 0.018 * math.sin(3.1 * q + 0.6), z0 + w) for q, w in ((x + l_, z), (x, z + 0.02), (x + 0.02, z + h), (x + l_ - 0.02, z + h - 0.02))], "couleurs", [case(nom, u, w) for u, w in ((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9))], teinte)
    # Les deux rideaux tirés, leur embrasse, un lambrequin entre eux.
    for s in (-1, 1):
        def rideau(u, v, s=s):
            serre = 1 - 0.55 * math.exp(-((v - 0.42) / 0.2) ** 2)
            x = s * (1.70 - (0.54 if n < 2 else 0.42) * serre * ((1 - u) if s > 0 else u))
            return v3(x, y0 + 0.13 + 0.045 * math.sin(30 * u + 1.0) * (0.35 + serre) * (n < 2), zp + 0.05 + (zh - 0.42 - zp - 0.05) * v)
        _peau(F, n, "garance", rideau, (12, 5, 1)[n], (6, 3, 1)[n], lambda u, v: 0.12 * (1 - v), graine + 50 + s, 0.75, plis=lambda u, v: math.sin(30 * u + 1.0))
        if n < 2:
            _tube(F, [(s * (1.44 + 0.26 * math.cos(t)), y0 + 0.13 + 0.055 * math.sin(t), zp + 0.05 + 0.42 * (zh - 0.47 - zp)) for t in (2 * math.pi * q / 8 for q in range(9))], [0.013] * 9, 4, "toile", graine=graine, bouts=(False, False))
    if n < 2:
        _perche(F, n, _courbee((-1.76, y0 + 0.12, zh - 0.38), (1.76, y0 + 0.12, zh - 0.38), graine + 55), 0.028, graine + 56, bout=0.9)
    _lambrequin(F, n, "raye_rouge", (-1.70, y0 + 0.08, zh - 0.36), (1.70, y0 + 0.08, zh - 0.36), 0.30, 11, graine + 57, repete=2)
    # La jupe du plancher, plissée, retroussée à un coin.
    etoffe(F, n, "raye_rouge", ((-l, y0 - 0.03, 0.10), (0.02, y0 - 0.03, 0.12), (0.02, y0 - 0.02, zp - 0.02), (-l, y0 - 0.02, zp - 0.02)), (10, 4), lambda u, v: 0.30 * (1 - v), 0, (0.034, 0.020, 0.0)[n], graine + 60)
    etoffe(F, n, "raye_rouge", ((-0.02, y0 - 0.03, 0.12), (l, y0 - 0.03, 0.34 if n < 2 else 0.15), (l, y0 - 0.02, zp - 0.02), (-0.02, y0 - 0.02, zp - 0.02)), (10, 4), lambda u, v: 0.30 * (1 - v), 0, (0.034, 0.020, 0.0)[n], graine + 61)
    if n < 2:
        # L'escabeau, à droite ; le tambour, le tabouret et la marotte du fou sur le plancher.
        for k in range(3):
            _lame(F, n, (1.52, y0 + 0.36 + 0.02, 0.22 + 0.27 * k), (1.98 - 0.16, y0 + 0.36, 0.22 + 0.27 * k), 0.24, 0.04, graine + 70 + k)
        for y in (y0 + 0.26, y0 + 0.47):
            _poutre(F, (1.80, y, -0.30), (1.80, y, 0.80), 0.07, 0.06, n, graine + 75, dos=True)
        T = Forme()
        _empile(T, n, "garance", [(0, 0, 0, 0.17, 0.17), (0, 0, 0.26, 0.17, 0.17)], (14, 8, 5), graine + 80, 0.8, fermes=(False, False))
        for z in (0.0, 0.235):
            _empile(T, n, "pain", [(0, 0, z - 0.004, 0.172, 0.172), (0, 0, z, 0.182, 0.182), (0, 0, z + 0.03, 0.182, 0.182), (0, 0, z + 0.034, 0.166, 0.166)], (14, 8, 5), graine + 81, 0.5, fermes=(True, True), dessus="ecru")
        if n == 0:
            for q in range(10):
                a, b = 2 * math.pi * q / 10, 2 * math.pi * (q + 0.5) / 10
                for t0, t1 in ((a, b), (b, a + 2 * math.pi / 10)):
                    up = t0 == a
                    _corde(T, 1, [(0.177 * math.cos(t0), 0.177 * math.sin(t0), 0.03 if up else 0.235), (0.177 * math.cos(t1), 0.177 * math.sin(t1), 0.235 if up else 0.03)], graine, 0.005)
        F.ajouter(T.tourner(0.3), (-1.02, 0.18, zp + 0.027))
        for q in range(3):
            t = 2 * math.pi * q / 3 + 0.4
            _poutre(F, (0.96 + 0.17 * math.cos(t), 0.30 + 0.17 * math.sin(t), zp + 0.02), (0.96 + 0.09 * math.cos(t), 0.30 + 0.09 * math.sin(t), zp + 0.44), 0.04, 0.04, 1, graine + 85 + q, dos=True)
        _empile(F, n, "poutre", [(0.96, 0.30, zp + 0.43, 0.19, 0.19), (0.96, 0.30, zp + 0.48, 0.19, 0.19)], (13, 8, 5), graine + 88, fermes=(True, True))
        _empile(F, n, "gaude", [(0.96, 0.30, zp + 0.48, 0.12, 0.11), (0.96, 0.30, zp + 0.53, 0.115, 0.105), (0.96, 0.30, zp + 0.66, 0.05, 0.05), (1.02, 0.28, zp + 0.71, 0.026, 0.026), (1.10, 0.25, zp + 0.725, 0.010, 0.010)], (10, 6, 4), graine + 89, 0.9, bosse=0.05)  # le bonnet du fou
        boule(F, (1.115, 0.245, zp + 0.72), (0.022, 0.022, 0.022), 1, "poisson", graine)


def guirlande(F, n, graine):
    """Une guirlande de fête en travers d'une rue : une corde, des rameaux de buis, des pennons aux couleurs du prince."""
    k = (24, 12, 6)[n]
    corde = lambda x: v3(x, 0, -0.5 * (1 - (x / 2.5) ** 2))
    _tube(F, [corde(-2.5 + 5 * i / k) for i in range(k + 1)], [0.013] * (k + 1), (5, 4, 3)[n], "toile", graine=graine, bouts=(False, False), variation=0.3)
    noms = ("livree_gueules", "gaude", "livree_azur", "ecru", "livree_or", "garance", "livree_azur", "gaude", "livree_gueules", "ecru", "livree_or")
    tirage = random.Random(graine)
    for i, nom in enumerate(noms):
        x = -2.12 + 4.24 * i / (len(noms) - 1)
        large, long = 0.27, 0.42 + 0.05 * ((i * 7) % 3) / 2
        p, phase = corde(x), tirage.uniform(0, 6.3)

        def pennon(u, v, p=p, phase=phase, large=large, long=long):
            s = 1 - v
            fente = 0.34 * long * (1 - abs(2 * u - 1)) * s  # deux pointes
            a, b = corde(p[0] - large / 2), corde(p[0] + large / 2)
            q = a * (1 - u) + b * u
            return q - (0, 0, long * s - fente * s) + v3(0, 0.05 * math.sin(5 * s + 3 * u + phase) * s, 0) * (n < 2)
        _peau(F, n, nom, pennon, (4, 2, 2)[n], (4, 2, 1)[n], lambda u, v: 0.9 * (1 - v) ** 1.1, graine + 3 + i, tirage.uniform(0.7, 1.0), plis=lambda u, v: math.cos(5 * (1 - v) + 3 * u + phase))
        if i and n < 2:  # le rameau, à mi-chemin du précédent ; de loin il ne se voit plus
            q = corde(x - 2.12 / (len(noms) - 1))
            _touffe(F, n, q, 0.085, graine + 30 + i)


def _touffe(F, n, c, r, graine):
    """Une touffe de buis : une boule de feuilles, hérissée de près."""
    c, tirage = v3(*c), random.Random(graine)
    boule(F, c, (r, r * 0.9, r * 0.85), max(1, n), "feuille_sombre", graine)
    if n == 0:
        for q in range(16):
            d = g.unitaire(v3(tirage.gauss(0, 1), tirage.gauss(0, 1), tirage.gauss(0, 1)))
            cote = g.unitaire(np.cross(d, v3(0.31, 0.17, 1.0))) * 0.022
            p, bout, teinte = c + d * r * 0.75, c + d * r * tirage.uniform(1.4, 1.75), tirage.uniform(0.3, 1.0)
            for s in (1, -1):
                F.plaque([p, (p + bout) / 2 + cote * s, bout, (p + bout) / 2 - cote * s], "couleurs", [case("feuille_sombre", 0.5, 0.1), case("feuille_sombre", 0.9, 0.5), case("feuille_sombre", 0.5, 0.9), case("feuille_sombre", 0.1, 0.5)], teinte)


def linge_de_rue(F, n, graine):
    """La lessive d'une rue pauvre, d'une fenêtre à l'autre : chemises, draps, braies, un tablier rapiécé, tenus par des pinces fendues."""
    k = (20, 10, 4)[n]
    corde = lambda x: v3(x, 0, -0.5 * (1 - (x / 2.5) ** 2))
    _tube(F, [corde(-2.5 + 5 * i / k) for i in range(k + 1)], [0.009] * (k + 1), (5, 3, 3)[n], "toile", graine=graine, bouts=(False, False), variation=0.3)
    pieces = ((-2.02, 0.36, 0.86, "cotte", "ecru", None), (-1.38, 0.62, 0.98, "drap", "ecru", None), (-0.76, 0.34, 0.62, "drap", "haillon", None), (-0.22, 0.34, 0.92, "cotte", "drap_brun", "ecru"), (0.40, 0.44, 0.60, "braies", "ecru", None), (1.04, 0.70, 0.86, "drap", "ecru", "raye_bleu"), (1.70, 0.34, 0.78, "cotte", "guede", None), (2.16, 0.24, 0.42, "drap", "garance", None))
    for i, (x, l, h, sorte, nom, galon) in enumerate(pieces):
        a, b = corde(x - l / 2), corde(x + l / 2)
        c = (a + b) / 2
        if sorte == "cotte":
            _cotte(F, n, nom, c + (0, 0, 0.0), l, h, graine + 5 + 7 * i, tuple(b - a), 0.95, True, galon)
        elif sorte == "drap":
            _drap(F, n, nom, a, b, h, graine + 5 + 7 * i, 0.95, galon)
        else:  # des braies : deux jambes sous une ceinture
            for s in (-1, 1):
                m = c + v3(s * l * 0.25, 0, 0)
                etoffe(F, n, nom, (m - (l * 0.24, 0, h), m - (-l * 0.24, 0, h), c + v3(max(0, s) * l / 2, 0, 0), c + v3(min(0, s) * l / 2, 0, 0)), (4, 5), lambda u, v: 0.9 * (1 - v) ** 1.2, 0, 0.04, graine + 40 + s)
        if n == 0:
            for q in (a, b) if sorte != "cotte" else (c - (b - a) * 0.4, c + (b - a) * 0.4):
                _poutre(F, q + (0, -0.012, -0.05), q + (0, -0.004, 0.03), 0.014, 0.012, 1, graine + i, couche="bois_clair", dos=True)


# ---------- Les métiers : tanneurs, teinturiers, charrons, potiers ----------

def _peau_etalee(F, n, nom, centre, e1, e2, l, h, graine, bosse=0.03, teinte=None, bord="peau", raclee=None):
    """Une peau à plat dans le plan (e1, e2) : le cou en haut, les quatre pattes, la queue ; l'envers est de cuir. `raclee` est la
    couleur de son milieu, là où la lame a passé."""
    c, e1, e2, tirage = v3(*centre), g.unitaire(v3(*e1)), g.unitaire(v3(*e2)), random.Random(graine)
    normale = np.cross(e1, e2)
    k = (28, 14, 8)[n]
    contour = []
    for i in range(k):
        t = 2 * math.pi * i / k + (0 if n else 0.0)
        f = 0.76 + 0.24 * max(0.0, math.cos(4 * (t - math.pi / 4))) ** 1.5 + 0.10 * math.exp(-((t - math.pi / 2) / 0.22) ** 2) + 0.05 * math.exp(-((t - 3 * math.pi / 2) / 0.10) ** 2)
        f *= 1 + (tirage.uniform(-0.03, 0.03) if n == 0 else 0)
        contour.append((f * math.cos(t), f * math.sin(t)))
    p1 = tirage.uniform(0, 6.3)
    lieu = lambda x, y, s: c + e1 * (x * l / 2) + e2 * (y * h / 2) + normale * (bosse * (math.sin(3.1 * x + p1) * math.cos(2.7 * y) - 0.6 * (1 - x * x) * (1 - y * y)) * (n < 2) + 0.003 * s)
    v = tirage.uniform(0.45, 0.9) if teinte is None else teinte
    couronnes = (0.0, 0.55, 1.0) if n < 2 else (0.0, 1.0)
    for s, quoi in ((1, nom), (-1, bord)):
        centre_ = F.sommet(lieu(0, 0, s))
        rangs_ = [[F.sommet(lieu(x * q, y * q, s)) for x, y in contour] for q in couronnes[1:]]
        uv = lambda x, y: case(quoi, 0.5 + 0.46 * x, 0.5 + 0.46 * y)
        for i in range(k):
            j = (i + 1) % k
            (x0, y0), (x1, y1) = contour[i], contour[j]
            q = couronnes[1]
            dedans = (lambda x, y: case(raclee, 0.5 + 0.46 * x, 0.5 + 0.46 * y)) if raclee and s > 0 else uv
            F.face((centre_, rangs_[0][i], rangs_[0][j])[::s], "couleurs", (dedans(0, 0), dedans(x0 * q, y0 * q), dedans(x1 * q, y1 * q))[::s], v, 0.0, True)
            for m in range(len(rangs_) - 1):
                q0, q1 = couronnes[m + 1], couronnes[m + 2]
                quatre = _tourne(((m, i, x0 * q0, y0 * q0), (m + 1, i, x0 * q1, y0 * q1), (m + 1, j, x1 * q1, y1 * q1), (m, j, x1 * q0, y1 * q0)), s)
                F.face([rangs_[a][b] for a, b, _, _ in quatre], "couleurs", [uv(x, y) for _, _, x, y in quatre], v, 0.0, True)
    return [lieu(x, y, 0) for x, y in contour]


def _peau_au_bord(F, n, nom, angle, r, bord, niveau, large, graine, tombe=0.34):
    """Une peau jetée sur le bord d'une cuve : un pan pend dehors, l'autre trempe."""
    c, s = math.cos(angle), math.sin(angle)
    tirage = random.Random(graine)
    p1 = tirage.uniform(0, 6.3)
    chemin = [(r + 0.055, bord - tombe), (r + 0.045, bord - tombe * 0.5), (r + 0.03, bord + 0.005), (r - 0.03, bord + 0.028), (r - 0.09, bord - 0.0), (r - 0.11, niveau + 0.01), (r - 0.24, niveau + 0.012)]

    def f(u, v):
        t = v * (len(chemin) - 1)
        i = min(int(t), len(chemin) - 2)
        q, z = (chemin[i][m] * (1 - t + i) + chemin[i + 1][m] * (t - i) for m in (0, 1))
        ecart = (u - 0.5) * large * (1 + 0.18 * math.sin(9 * v + p1) * (n < 2)) * (0.8 if v == 0 else 1)
        creux = 0.018 * math.sin(11 * u + p1) * (n < 2) * (1 if v < 0.3 else 0.3)
        return v3((q + creux) * c - ecart * s, (q + creux) * s + ecart * c, z + (0.03 * math.sin(7 * u + p1) if v < 0.05 else 0))
    _peau(F, n, nom, f, (5, 2, 1)[n], (6, 3, 3)[n], None, graine, tirage.uniform(0.35, 0.8))


def cuve_de_tan(F, n, graine):
    """La cuve du tanneur, à demi enterrée : une eau brune d'écorce, des peaux qui trempent, d'autres au bord, la perche à brasser."""
    r, bord, niveau = 0.92, 0.55, 0.42
    _cuve(F, n, r, bord, niveau, "cuir", graine, 0.12, evase=1.02, ep=0.07)
    for k, (a, large, nom, tombe) in enumerate(((-1.25, 0.62, "peau", 0.36), (0.35, 0.50, "peau", 0.28), (2.5, 0.56, "cuir", 0.32)) if n < 2 else ((-1.25, 0.62, "peau", 0.36), (1.2, 0.6, "peau", 0.3))):
        _peau_au_bord(F, n, nom, a, r, bord, niveau, large, graine + 5 + k, tombe)
    if n < 2:
        tirage = random.Random(graine + 20)
        _peau_etalee(F, max(n, 1), "peau", (-0.18, 0.20, niveau + 0.020), (0.8, 0.6, 0), (-0.6, 0.8, 0), 0.80, 0.72, graine + 21, 0.010, 0.3)
        for k in range(34 if n == 0 else 0):  # l'écorce de chêne flotte
            a, q, t = tirage.uniform(0, 6.3), 0.78 * math.sqrt(tirage.random()), tirage.uniform(0, 3.1)
            c, s, l, e = math.cos(t), math.sin(t), tirage.uniform(0.02, 0.05), tirage.uniform(0.008, 0.02)
            x, y = q * math.cos(a), q * math.sin(a)
            F.plaque([(x - l * c + e * s, y - l * s - e * c, niveau + 0.006), (x + l * c + e * s, y + l * s - e * c, niveau + 0.01), (x + l * c - e * s, y + l * s + e * c, niveau + 0.006), (x - l * c - e * s, y - l * s + e * c, niveau + 0.01)], "rondins", [(0, 0), (2 * l, 0), (2 * l, 2 * e), (0, 2 * e)], tirage.random())
        # La perche à brasser, posée en travers, son sabot dans l'eau.
        a, b = v3(0.30, -0.55, niveau - 0.05), v3(-0.62, 1.00, 1.02)
        a, b = v3(0.45, -0.30, niveau - 0.03), v3(-0.80, 0.62, 0.86)
        _perche(F, n, [a, (a + b) / 2 + (0, 0, 0.012), b], 0.022, graine + 60)
        d = g.unitaire(b - a)
        _lame(F, n, a - d * 0.04, a + d * 0.16, 0.16, 0.03, graine + 61, (0.2, 0.1, 1))


def cuve_de_teinture(F, n, graine, couleur):
    """La cuve du teinturier : un bain de couleur, un tour de bois au-dessus, un drap qui y passe et goutte ; les douelles en ont pris
    la teinte."""
    r, bord, niveau = 0.70, 0.80, 0.68
    _cuve(F, n, r, bord, niveau, couleur, graine, 0.34, cotes=(24, 11, 7), evase=1.05, cercles=(0.30, 0.86))
    for s in (-1, 1):  # les montants, cloués aux douelles, et leurs fourches
        _poutre(F, (s * 0.745, 0.02, -0.30), (s * 0.745, 0.02, 1.62), 0.10, 0.08, n, graine + 5 + s, dehors=(s, 0, 0), dos=True, biseau=0.016)
        if n < 2:
            for q in (-1, 1):
                _poutre(F, (s * 0.745, 0.02 + q * 0.02, 1.58), (s * 0.745, 0.02 + q * 0.09, 1.74), 0.05, 0.05, 1, graine + 8 + s + q, dehors=(s, 0, 0), dos=True)
    zr = 1.66
    _tube(F, [(-0.80, 0.02, zr), (0.80, 0.02, zr)], [0.055, 0.055], (10, 6, 4)[n], "rondins", graine=graine + 12, couche_bout="bois_clair")
    if n < 2:  # la manivelle
        _poutre(F, (0.79, 0.02, zr), (0.79, -0.20, zr - 0.12), 0.05, 0.03, 1, graine + 13, dehors=(1, 0, 0), dos=True)
        _tube(F, [(0.76, -0.20, zr - 0.12), (0.80, -0.20, zr - 0.12)], [0.018, 0.018], 5, "bois_clair", graine=graine)
    # Le drap : il monte du bain, passe sur le tour, redescend ; son bas mouillé est plus sombre.
    tirage = random.Random(graine + 15)
    p1 = tirage.uniform(0, 6.3)
    chemin = [(-0.30, niveau - 0.02), (-0.18, niveau + 0.34), (-0.075, zr - 0.10), (0.02 - 0.045, zr + 0.055), (0.02 + 0.05, zr + 0.05), (0.02 + 0.075, zr - 0.10), (0.17, niveau + 0.40), (0.26, niveau - 0.02)]
    if n == 2:
        chemin = [chemin[0], (0.0, zr + 0.07), chemin[-1]]

    def f(u, v, v0=0.0, v1=1.0):
        t = (v0 + (v1 - v0) * v) * (len(chemin) - 1)
        i = min(int(t), len(chemin) - 2)
        y, z = (chemin[i][m] * (1 - t + i) + chemin[i + 1][m] * (t - i) for m in (0, 1))
        serre = 1 - 0.16 * math.sin(math.pi * min(1.0, abs(t / (len(chemin) - 1) - 0.5) * 2)) * (n < 2)
        return v3((u - 0.5) * 1.02 * serre, y + 0.030 * math.sin(17 * u + p1) * (n < 2) * (0 if 2.5 < t < 4.5 else 1), z)
    _peau(F, n, couleur, f, (9, 4, 1)[n], ((len(chemin) - 1) if n < 2 else 2), None, graine + 16, 0.8, plis=lambda u, v: math.sin(17 * u + p1))
    if n < 2:
        # Les coulures sur les douelles, le bâton à brasser.
        for k in range(12 if n == 0 else 5):
            a, l, w = tirage.uniform(-2.9, -0.2) if k % 3 else tirage.uniform(0.2, 2.9), tirage.uniform(0.12, 0.52), tirage.uniform(0.025, 0.07)
            q0, q1 = r + 0.012, r * 0.985 + 0.012
            c = [((q1) * math.cos(a - w * 0.5), q1 * math.sin(a - w * 0.5), bord - l), (q1 * math.cos(a + w * 0.4), q1 * math.sin(a + w * 0.4), bord - l * 0.94), (q0 * math.cos(a + w), q0 * math.sin(a + w), bord + 0.002), (q0 * math.cos(a - w), q0 * math.sin(a - w), bord + 0.002)]
            F.plaque(c, "couleurs", [case(couleur, x, y) for x, y in ((0.3, 0.1), (0.6, 0.1), (0.7, 0.8), (0.2, 0.8))], 0.35)
        _perche(F, n, [(0.36, -0.40, niveau - 0.05), (0.50, -0.62, 1.30)], 0.018, graine + 40, "bois_clair")


def rame_a_drap(F, n, graine, couleur):
    """La rame du drapier : une pièce de drap mouillé, tendue par des crochets entre deux traverses pour sécher d'équerre."""
    l, zb, zh = 1.50, 0.48, 1.76
    tirage = random.Random(graine)
    for k, x in enumerate((-l, 0.0, l)):
        _poutre(F, (x, 0, -0.32), (x + tirage.uniform(-0.015, 0.015), 0, 1.90 - 0.03 * (k == 1)), 0.11, 0.10, n, graine + k, dos=True, biseau=0.018)
        if n < 2:
            for s in (-1, 1):
                _poutre(F, (x, s * 0.29, -0.22), (x, s * 0.04, 0.62), 0.07, 0.06, n, graine + 4 + k + s, dehors=(1, 0, 0), dos=True)
    for z in (zb - 0.06, zh + 0.06):
        _poutre(F, (-l - 0.10, -0.075, z), (l + 0.10, -0.075, z + tirage.uniform(-0.02, 0.02)), 0.10, 0.06, n, graine + 12 + int(z * 9), dos=True)
    crocs = 24
    p1 = tirage.uniform(0, 6.3)

    def drap(u, v):
        feston = 0.022 * abs(math.sin(math.pi * crocs * u / 2)) if n == 0 else 0.0
        z = zb + feston + (zh - zb - 2 * feston) * v
        creux = math.sin(math.pi * v) * (0.05 * math.sin(math.pi * u * 2) ** 2 + 0.018 * math.sin(16 * u + p1)) * (n < 2)
        return v3(-l + 0.05 + 2 * (l - 0.05) * u, -0.128 - creux, z)
    _peau(F, n, couleur, drap, (24, 6, 2)[n], (5, 3, 1)[n], lambda u, v: 0.20 * math.sin(math.pi * v) * math.sin(2 * math.pi * u) ** 2, graine + 20, 0.85, plis=lambda u, v: math.sin(16 * u + p1) * math.sin(math.pi * v), repete=2 if n < 2 else 1)
    if n == 0:
        for k in range(crocs + 1):  # les crochets
            x = -l + 0.05 + 2 * (l - 0.05) * k / crocs
            for z, s in ((zb + 0.004, -1), (zh - 0.004, 1)):
                _tube(F, [(x, -0.10, z + s * 0.045), (x, -0.135, z + s * 0.03), (x, -0.135, z - s * 0.012)], [0.004] * 3, 3, "fer", bouts=(False, False))
        for z, c in ((zb + 0.055, "ecru"), (zh - 0.055, "ecru")):  # les lisières, plus claires
            _peau(F, n, c, lambda u, v: drap(u, (z - 0.014 - zb) / (zh - zb) + 0.022 * v) + (0, -0.004, 0), 24, 1, None, graine, 0.85, dessous=False)


def peau_tendue(F, n, graine, sorte):
    """Une peau tendue sur son cadre de perches, cent fois lacée, à demi raclée ; le cadre s'appuie sur sa béquille."""
    penche = math.radians(9)
    T, tirage = Forme(), random.Random(graine)
    # Le cadre, dans le plan y = 0, avant de pencher.
    x, z0, z1 = 0.60, 0.16, 1.52
    for s in (-1, 1):
        _perche(T, n, [(s * x, 0, -0.30), (s * (x + 0.012), 0, 0.8), (s * x, 0, z1 + 0.09)] if n == 0 else [(s * x, 0, -0.30), (s * x, 0, z1 + 0.09)], 0.034, graine + s)
    for z in (z0, z1):
        _perche(T, n, _courbee((-x - 0.10, -0.03, z), (x + 0.10, -0.03, z), graine + int(z * 5)), 0.030, graine + 4 + int(z * 5), bout=0.9)
    if n == 0:
        for s in (-1, 1):
            for z in (z0, z1):
                _ligature(T, (s * x, -0.012, z), 0.05, graine + 6 + int(z * 3) + s, "x")
    nom = ("peau", "robe_pie", "robe_rousse")[sorte]
    contour = _peau_etalee(T, n, nom, (0, -0.012, (z0 + z1) / 2), (1, 0, 0), (0, 0, 1), 1.02, 1.16, graine + 10, 0.022, 0.75, raclee="ecru" if sorte == 0 else None)
    if n < 2:
        for i, p in enumerate(contour):  # le lacet, de la peau au cadre
            if n and i % 2:
                continue
            dx, dz = p[0], p[2] - (z0 + z1) / 2
            f = min(x / max(abs(dx), 1e-6), (z1 - z0) / 2 / max(abs(dz), 1e-6))
            _corde(T, 1, [p, (dx * f, -0.02, (z0 + z1) / 2 + dz * f)], graine + 20 + i, 0.006)
    T.tourner(-penche, "x")
    F.ajouter(T, (0, -0.12, 0))
    _perche(F, n, [(0, 0.34, -0.25), (0, 0.17, 1.50)] if n else [(0.03, 0.34, -0.25), (-0.01, 0.27, 0.6), (0, 0.17, 1.50)], 0.03, graine + 60)
    if n < 2 and sorte == 0:  # le couteau rond du parcheminier, accroché au cadre
        _tube(F, [(0.50 + 0.07 * math.cos(t), -0.10, 1.18 + 0.07 * math.sin(t)) for t in (math.pi * (1 + q / 6) for q in range(7))], [0.010] * 7, 4, "fer", bouts=(True, True))


def pile_de_planches(F, n, graine):
    """Des planches de sciage qui sèchent : des lits espacés par des cales, des bouts inégaux, un plateau appuyé, de la sciure."""
    tirage = random.Random(graine)
    loin = random.Random(graine + 1)
    demi, yc = 0.40, 0.09  # la pile laisse devant elle la place du plateau appuyé
    for x in (-0.95, 0.0, 0.95):
        _poutre(F, (x, yc - demi, -0.095), (x, yc + demi, -0.095), 0.14, 0.41, n, graine + int(x * 3), dehors=(0, 0, 1), dos=True)
    z = 0.12
    if n == 2:  # de loin : quatre lits épais, un jour sombre entre eux, le plateau appuyé
        for rang in range(4):
            e, h = (0.0, 0.05, -0.03, 0.03)[rang], z + 0.185 * rang
            g.bloc(F, -1.22 + e, 1.22 + e, yc - demi, yc + demi, h, h + 0.135, 2, graine + rang, couche="bois_clair" if rang else "poutre", faces="agdhf")
        _lame(F, 2, (0.62, -0.52, -0.26), (0.67, -0.34, 0.95), 0.25, 0.038, graine + 82, (0, -1, 0.15), "bois_clair")
        return
    for rang in range(7):
        larges, y = (4 if rang % 2 else 3), yc - demi + 0.01
        for k in range(larges):
            w = (2 * demi - 0.02) / larges * loin.uniform(0.90, 1.0)
            e, f = loin.uniform(-0.10, 0.06), loin.uniform(-0.06, 0.10)
            dz = loin.uniform(0, 0.006)
            couche = "bois_clair" if loin.random() < 0.72 else "poutre"
            _lame(F, n, (-1.20 + e, y + w / 2, z + 0.025 + dz), (1.20 + f, y + w / 2, z + 0.025 + dz + loin.uniform(-0.006, 0.006)), w - 0.012, 0.046, graine + 10 + rang * 7 + k, couche=couche)
            y += (2 * demi - 0.02) / larges
        z += 0.054
        if rang < 6:
            for x in (-0.95, 0.0, 0.95):
                _poutre(F, (x + loin.uniform(-0.03, 0.03), yc - demi - 0.01, z + 0.018), (x + loin.uniform(-0.03, 0.03), yc + demi + 0.01, z + 0.018), 0.05, 0.034, max(n, 1), graine + 50 + rang * 3 + int(x), dehors=(0, 0, 1), dos=True)
        z += 0.040
    if n < 2:  # des bouts jetés dessus, un plateau appuyé, une chute par terre
        _lame(F, n, (-0.90, -0.02, z + 0.01), (0.72, 0.24, z + 0.05), 0.24, 0.04, graine + 80, (0.05, 0, 1), "bois_clair")
        _lame(F, n, (-0.35, 0.30, z + 0.05), (1.10, 0.08, z + 0.03), 0.18, 0.035, graine + 81, (0, 0, 1), "poutre")
        _lame(F, n, (0.62, -0.52, -0.26), (0.67, -0.34, 0.95), 0.25, 0.038, graine + 82, (0, -1, 0.15), "bois_clair")
        _lame(F, n, (-1.02, -0.46, 0.02), (0.05, -0.41, 0.025), 0.15, 0.035, graine + 83, couche="bois_clair")
        _empile(F, n, "fromage", [(-0.35, -0.41, -0.06, 0.34, 0.13), (-0.35, -0.41, 0.012, 0.22, 0.08), (-0.35, -0.41, 0.03, 0.04, 0.02)], (12, 7, 5), graine + 84, 0.95, bosse=0.12)


def pile_de_troncs(F, n, graine):
    """Des troncs débardés, leur écorce encore dessus : neuf billes de grosseurs inégales entre quatre pieux, une hache plantée."""
    tirage = random.Random(graine)
    for x in (-1.05, 1.05):
        _poutre(F, (x, -0.74, -0.11), (x, 0.74, -0.11), 0.17, 0.38, n, graine + int(x * 9), dehors=(0, 0, 1), dos=True, biseau=0.03)
    # Chaque lit repose dans les creux du précédent.
    billes, k = [(-0.535, 0.185, 0.182), (-0.175, 0.178, 0.170), (0.175, 0.183, 0.175), (0.532, 0.188, 0.186), (-0.356, 0.500, 0.166), (0.0, 0.492, 0.180), (0.356, 0.502, 0.170), (-0.176, 0.812, 0.162), (0.182, 0.816, 0.166)], 0
    billes = [(y, z + 0.06, r) for y, z, r in billes]
    for y, z, r in billes if n < 2 else billes[:4] + billes[5:7] + billes[7:8]:
        e, l, tord = tirage.uniform(-0.16, 0.16), 1.58 * tirage.uniform(0.94, 1.0), tirage.uniform(-0.03, 0.03)
        a, b = (-l + e, l + e) if tirage.random() < 0.5 else (l + e, -l + e)
        pts = [(a, y, z), (a * 0.3 + b * 0.7, y + tord, z + 0.012), (b, y, z)] if n < 2 else [(a, y, z), (b, y, z)]
        _tube(F, pts, [r, r * 0.94, r * 0.87][: len(pts)] if n < 2 else [r, r * 0.88], (13, 7, 5)[n], "rondins", graine=graine + 5 + k, couche_bout="bois_clair")
        if n == 0:
            for q in range(2):  # des chicots de branches
                x, t = tirage.uniform(-1.2, 1.2), tirage.uniform(0.4, 2.7)
                d = v3(0.25, math.cos(t), math.sin(t))
                p = v3(x, y, z) + d * r * 0.8
                _tube(F, [p, p + d * r * 0.62], [0.035, 0.026], 6, "rondins", graine=graine + 30 + k + q, couche_bout="bois_clair")
        k += 1
    if n < 2:
        for x in (-1.22, 1.22):
            for s in (-1, 1):
                _perche(F, n, [(x, s * 0.755, -0.32), (x + 0.01, s * 0.765, 0.95)], 0.040, graine + 60 + s + int(x))
        # La hache, son fer dans le bois.
        a, b = v3(0.34, -0.20, 1.11), v3(0.78, -0.40, 1.42)
        _tube(F, [a, (a + b) / 2 + (0, 0, 0.02), b], [0.017, 0.015, 0.018], 6 if n == 0 else 4, "bois_clair", graine=graine + 70)
        d = g.unitaire(b - a)
        bas = v3(0.02, -0.04, -0.17)
        for s in (1, -1):
            cote = np.cross(d, v3(0, 0, 1)) * 0.012 * s
            p = [a + d * 0.05 + cote, a - d * 0.05 + cote, a - d * 0.11 + bas, a + d * 0.09 + bas]
            F.plaque(p[::s], "fer", [(0, 0), (0.1, 0), (0.15, 0.17), (-0.05, 0.17)][::s], 0.8, 0.6)
        F.plaque([a + d * 0.05 + np.cross(d, v3(0, 0, 1)) * 0.012, a - d * 0.05 + np.cross(d, v3(0, 0, 1)) * 0.012, a - d * 0.05 - np.cross(d, v3(0, 0, 1)) * 0.012, a + d * 0.05 - np.cross(d, v3(0, 0, 1)) * 0.012], "fer", [(0, 0), (0.1, 0), (0.1, 0.02), (0, 0.02)], 0.6, 0.5)
        for q in range(16 if n == 0 else 0):  # les éclats et l'écorce tombés
            x, y, c = tirage.uniform(-1.6, 1.6), tirage.choice((-1, 1)) * tirage.uniform(0.70, 0.78), tirage.uniform(0.025, 0.05)
            _caillou(F, (x, y, 0.012), c, "rondins" if q % 2 else "bois_clair", graine + 80 + q, 0.35)


def tas_de_charbon(F, n, graine):
    """Le charbon de bois du forgeron, sous le ciel : un tas noir de morceaux, une pelle plantée, une manne et un sac noircis."""
    tirage = random.Random(graine)
    _empile(F, n, "charbon", [(0, 0.05, -0.30, 0.90, 0.72), (0, 0.05, 0.04, 0.80, 0.62), (0.03, 0.06, 0.28, 0.55, 0.42), (0.02, 0.05, 0.47, 0.30, 0.24), (0.0, 0.04, 0.58, 0.07, 0.06)], (24, 8, 6), graine, 0.35, bosse=0.06, fermes=(False, True), doux=True, rugueux=0.034, replis=4 if n < 2 else 2)
    tas_ = _relief(F)
    if n == 0:
        for k in range(105):  # les morceaux, sur la pente et au pied
            a, q = tirage.uniform(0, 6.3), math.sqrt(tirage.random())
            _caillou(F, tas_(0.86 * q * math.cos(a), 0.05 + 0.67 * q * math.sin(a), 0.010), tirage.uniform(0.022, 0.052), "charbon", graine + 5 + k, 0.7, tirage.uniform(1.0, 2.0))
    elif n == 1:
        for k in range(12):
            a, q = 2.4 * k, math.sqrt((k + 0.5) / 12)
            _caillou(F, tas_(0.84 * q * math.cos(a), 0.05 + 0.66 * q * math.sin(a), 0.01), 0.075, "charbon", graine + 5 + k, 0.8)
    if n < 2:
        a, b = v3(0.26, -0.26, 0.24), v3(0.60, -0.52, 1.22)
        _tube(F, [a, b], [0.018, 0.016], 6 if n == 0 else 4, "bois_clair", graine=graine + 200)
        _tube(F, [b + (-0.07, -0.02, 0.0), b + (0.07, 0.02, 0.01)], [0.016, 0.016], 5, "bois_clair", graine=graine + 201)
        d = g.unitaire(b - a)
        _lame(F, 1, a - d * 0.18, a + d * 0.12, 0.23, 0.014, graine + 202, (0.55, 0.75, 0.1), "fer")
        panier(F, n, graine + 203, (-0.62, -0.52, -0.02), 0.22, 0.24, None, anse=False)
        _empile(F, n, "charbon", [(-0.62, -0.52, 0.15, 0.19, 0.19), (-0.62, -0.52, 0.24, 0.13, 0.13), (-0.62, -0.52, 0.28, 0.03, 0.03)], (10, 6, 4), graine + 204, 0.4, bosse=0.09)
        for k in range(9 if n == 0 else 0):
            _caillou(F, (-0.62 + 0.12 * math.cos(2.4 * k) * math.sqrt(k / 9), -0.52 + 0.12 * math.sin(2.4 * k) * math.sqrt(k / 9), 0.26), 0.04, "charbon", graine + 205 + k)


def meule_a_aiguiser(F, n, graine):
    """La meule du rémouleur : une roue de grès usée sur son bâti, sa manivelle, son auget d'eau, une faux qui attend."""
    zc, r = 0.70, 0.30
    for s in (-1, 1):  # deux flasques en A
        y = s * 0.15
        for q in (-1, 1):
            _poutre(F, (q * 0.40, y * 1.35, -0.30), (q * 0.07, y, zc + 0.02), 0.075, 0.065, n, graine + s + 3 * q, dos=True)
        if n < 2:
            _poutre(F, (-0.32, y * 1.24, 0.14), (0.32, y * 1.24, 0.14), 0.06, 0.05, n, graine + 8 + s, dos=True)
        _poutre(F, (-0.13, y, zc + 0.045), (0.13, y, zc + 0.045), 0.09, 0.075, n, graine + 10 + s, dos=True)
    if n < 2:
        for x in (-0.34, 0.34):
            _poutre(F, (x, -0.20, 0.14), (x, 0.20, 0.14), 0.06, 0.05, n, graine + 12 + int(x * 5), dehors=(0, 0, 1), dos=True)
    # La pierre : ronde, un peu creusée en son milieu, un plat où on l'a trop usée.
    k = (26, 13, 8)[n]
    profil = ((-0.055, 0.94), (-0.048, 1.0), (0.0, 0.982), (0.048, 1.0), (0.055, 0.94)) if n == 0 else ((-0.055, 1.0), (0.055, 1.0))
    usee = lambda t: 1 - 0.035 * math.exp(-((t - 1.1) / 0.5) ** 2) * (n == 0)
    ronds = [[F.sommet((r * f * usee(t) * math.cos(t), y, zc + r * f * usee(t) * math.sin(t))) for t in (2 * math.pi * i / k for i in range(k))] for y, f in profil]
    for a, b in zip(ronds, ronds[1:]):
        for i in range(k):
            j = (i + 1) % k
            F.face((a[j], a[i], b[i], b[j]), "pierre_taille", (((i + 1) * 0.07, 0), (i * 0.07, 0), (i * 0.07, 0.03), ((i + 1) * 0.07, 0.03)), 0.9, 0.05, True)
    for rond, s in ((ronds[0], 1), (ronds[-1], -1)):
        p = [F.points[i] for i in rond[::s]]
        F.plaque(p, "pierre_taille", [(q[0] + 1, q[2] + s) for q in p], 0.8, 0.05)
    _tube(F, [(0, -0.29, zc), (0, 0.24, zc)], [0.022, 0.022], (7, 5, 3)[n], "fer", graine=graine)
    if n < 2:
        _tube(F, [(0, -0.28, zc), (0.03, -0.285, zc - 0.17), (0.03, -0.36, zc - 0.175)], [0.014, 0.014, 0.014], 5, "fer", graine=graine)
        _tube(F, [(0.03, -0.30, zc - 0.175), (0.03, -0.40, zc - 0.175)], [0.022, 0.022], 7 if n == 0 else 5, "bois_clair", graine=graine)
    # L'auget, creusé dans un demi-tronc ; l'eau y tient.
    _auget(F, n, (0, 0, 0.30), 0.62, 0.20, 0.15, graine + 20)
    if n < 2:  # la faux appuyée au bâti
        pts = [v3(-0.46, 0.20, -0.02), v3(-0.36, 0.27, 0.55), v3(-0.40, 0.24, 1.02)]
        _tube(F, pts, [0.016] * 3, 6 if n == 0 else 4, "bois_clair", graine=graine + 30)
        m = 6 if n == 0 else 3
        lame = [(pts[-1] + v3(0.62 * t, -0.03, 0.02 + 0.10 * math.sin(math.pi * t * 0.8) - 0.16 * t * t), 0.06 * (1 - t) ** 0.6 + 0.004) for t in (q / m for q in range(m + 1))]
        for (p, w), (q, x) in zip(lame, lame[1:]):
            for s in (1, -1):
                e = v3(0, 0.003 * s, 0)
                F.plaque([p - (0, 0, w) + e, q - (0, 0, x) + e, q + e, p + e][::-s], "fer", [(0, 0), (0.1, 0), (0.1, 0.06), (0, 0.06)][::-s], 0.95, 0.6)


def _auget(F, n, ou, l, p, h, graine, eau="verre"):
    """Un auget de bois creusé, plein d'eau, posé sur ses cales."""
    x, y, z = ou
    k = (8, 5, 3)[n]
    dehors_ = [(-math.cos(math.pi * i / k) * p / 2, -math.sin(math.pi * i / k) * h) for i in range(k + 1)]
    v = random.Random(graine).random()
    for (a, b), (c, d) in zip(dehors_, dehors_[1:]):
        F.plaque([(x + l / 2, y + a, z + b), (x - l / 2, y + a, z + b), (x - l / 2, y + c, z + d), (x + l / 2, y + c, z + d)], "poutre", [(a, l), (a, 0), (c, 0), (c, l)], v, 0.1, True)
    for s in (-1, 1):
        q = [(x + s * l / 2, y + a, z + b) for a, b in dehors_]
        F.plaque(q[::s], "poutre", [(c[1], c[2]) for c in q[::s]], v * 0.6)
    e = 0.024
    for a, b, c, d in ((-l / 2, l / 2, -p / 2, -p / 2 + e), (-l / 2, l / 2, p / 2 - e, p / 2), (-l / 2, -l / 2 + 0.05, -p / 2, p / 2), (l / 2 - 0.05, l / 2, -p / 2, p / 2)):
        F.plaque([(x + a, y + c, z), (x + b, y + c, z), (x + b, y + d, z), (x + a, y + d, z)], "poutre", [(c, a), (c, b), (d, b), (d, a)], v, 0.6)
    a, c, bas = l / 2 - 0.05, p / 2 - e, z - 0.02
    for (x0, y0), (x1, y1) in (((a, -c), (-a, -c)), ((a, c), (a, -c)), ((-a, c), (a, c)), ((-a, -c), (-a, c))):
        F.plaque([(x + x0, y + y0, bas), (x + x1, y + y1, bas), (x + x1, y + y1, z), (x + x0, y + y0, z)], "poutre", [(0, 0), (0, l), (0.02, l), (0.02, 0)], v * 0.3)
    F.plaque([(x - l / 2 + 0.04, y - p / 2 + 0.018, z - 0.012), (x + l / 2 - 0.04, y - p / 2 + 0.018, z - 0.012), (x + l / 2 - 0.04, y + p / 2 - 0.018, z - 0.012), (x - l / 2 + 0.04, y + p / 2 - 0.018, z - 0.012)], eau, [(0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02)], 0.1)


def roues_de_charron(F, n, graine):
    """Le mur du charron : une grande roue ferrée, une petite, une autre sans jantes, des rais en faisceau, des moyeux dégrossis."""
    from kit import roue
    for k, (x, y, r, penche, sorte) in enumerate(((-0.20, -0.27, 0.60, 13, "roue"), (0.36, -0.36, 0.44, 19, "roue"), (0.28, -0.15, 0.50, 7, "etoile"))):
        R = Forme()
        if n == 2:
            if sorte == "etoile":
                continue
            _roue_de_loin(R, (0, 0, 0), r, graine + k, cote=-1)
        elif sorte == "roue":
            roue(R, (0, 0, 0), r, n, graine + 40 * k, 12 if k == 0 else 8)
        else:  # le moyeu et ses rais, avant qu'on les coiffe de jantes
            _tube(R, [(-0.14, 0, 0), (-0.05, 0, 0), (0.05, 0, 0), (0.14, 0, 0)], [0.07, 0.095, 0.095, 0.07], 10 if n == 0 else 6, "bois_clair", graine=graine)
            for i in range(10):
                t = 2 * math.pi * i / 10
                d = v3(0, math.cos(t), math.sin(t))
                _poutre(R, d * 0.08, d * (r - 0.02), 0.05, 0.038, 1, graine + 50 + i, dehors=(1, 0, 0), dos=True, couche="bois_clair")
        F.ajouter(R.tourner(math.pi / 2, "z").tourner(math.radians(-penche), "x"), (x, y, r * math.cos(math.radians(penche)) + 0.035))
    _poutre(F, (-0.80, -0.36, -0.13), (0.80, -0.36, -0.13), 0.35, 0.34, n, graine + 89, dos=True, biseau=0.02)  # le madrier qui les garde de la boue
    # Le faisceau de rais, dressé dans le coin ; les moyeux par terre.
    tirage = random.Random(graine + 90)
    if n < 2:
        for i in range(9 if n == 0 else 4):
            x = -0.72 + 0.020 * i + tirage.uniform(-0.01, 0.01)
            _poutre(F, (x, -0.20 + 0.03 * (i % 3), -0.28), (x + tirage.uniform(-0.04, 0.04), -0.05, tirage.uniform(0.72, 0.92)), 0.05, 0.036, 1, graine + 91 + i, dos=True, couche="bois_clair")
        for i, (x, y, r, h) in enumerate(((0.66, -0.54, 0.12, 0.30), (-0.10, -0.58, 0.10, 0.26))):
            _empile(F, n, "rondins", [(x, y, -0.30, r, r), (x, y, h * 0.3, r * 1.08, r * 1.08), (x, y, h, r * 0.94, r * 0.94)], (11, 7, 5), graine + 100 + i, dessus="bois_clair")
        for i in range(3):  # des jantes, taillées en arc
            T = Forme()
            m = 5 if n == 0 else 2
            arc = [(0.52 * math.cos(math.pi * (0.35 + 0.30 * q / m)), 0.52 * math.sin(math.pi * (0.35 + 0.30 * q / m)) - 0.46) for q in range(m + 1)]
            for p, q in zip(arc, arc[1:]):
                _poutre(T, (p[0], 0, p[1]), (q[0], 0, q[1]), 0.10, 0.065, 1, graine + 110 + i, dos=True, couche="bois_clair", bouts=(p is arc[0], q is arc[-1]), variation=0.4 + 0.2 * i)
            F.ajouter(T.tourner(math.pi / 2, "x").tourner(0.3 * i - 0.2), (0.30, -0.56 + 0.03 * i, 0.04 + 0.07 * i))


def pots_au_sechage(F, n, graine):
    """L'étagère du potier contre son mur : la terre crue sèche à l'ombre d'un auvent, les pièces cuites sont en bas."""
    l, p = 0.70, 0.36
    for s in (-1, 1):
        for y in (-0.05, -p):
            _poutre(F, (s * l, y, -0.30), (s * l, y, 1.52 if y > -0.1 else 1.36), 0.07, 0.06, n, graine + s + int(y * 9), dos=True)
    etages = ((0.14, "terre_cuite", (("jarre", 0.135, 0.34), ("jarre", 0.12, 0.30), ("marmite", 0.14, 0.22))), (0.62, "ecru", (("cruche", 0.09, 0.27), ("jarre", 0.10, 0.25), ("marmite", 0.105, 0.17))), (1.02, "ecru", (("ecuelle", 0.10, 0.07), ("marmite", 0.085, 0.14), ("cruche", 0.075, 0.21))))
    tirage, k = random.Random(graine + 10), 0
    for z, terre, sortes in etages:
        for q in range(2 if n < 2 else 1):
            m = 2 if n < 2 else 1
            _lame(F, n, (-l - 0.05, -0.03 - (p - 0.02) * (q + 0.5) / m, z), (l + 0.05, -0.03 - (p - 0.02) * (q + 0.5) / m, z), (p - 0.02) / m - 0.008, 0.032, graine + 20 + k + q)
        x = -l + 0.06
        while x < l - 0.12:
            forme, r, h = sortes[tirage.randrange(3)]
            r, h = r * tirage.uniform(0.9, 1.1), h * tirage.uniform(0.92, 1.08)
            if x + 2 * r > l - 0.02:
                break
            y = -0.19 + tirage.uniform(-0.025, 0.025)
            if n < 2 or k % 2 == 0:
                _pot(F, n, (x + r, y, z + 0.016), r * (1.3 if n == 2 else 1), h, forme, graine + 40 + k, terre, (11, 7, 5))
                if forme == "ecuelle" and n < 2:
                    for q in range(1, 5 if n == 0 else 2):
                        _pot(F, 1, (x + r, y, z + 0.016 + 0.028 * q * (1 if n == 0 else 3)), r, h, forme, graine + 40 + k + 90 * q, terre, (10, 7, 4))
            k += 1
            x += 2 * r + tirage.uniform(0.02, 0.05)
    _pan_de_bardeaux(F, n, (-l - 0.10, -p - 0.12, 1.34), (l + 0.10, -p - 0.12, 1.34), (l + 0.10, 0.0, 1.62), (-l - 0.10, 0.0, 1.62), graine + 80)


# ---------- La rivière : pêcheurs et lavandières ----------

def filets(F, n, graine):
    """Des filets qui sèchent sur une perche entre deux fourches : le gros du filet froncé en paquet, un pan qui pend et laisse voir
    ses mailles, les flotteurs de liège au bord."""
    tirage = random.Random(graine)
    zh, l = 1.86, 1.42
    for s in (-1, 1):
        x = s * l
        _perche(F, n, [(x, 0.02, -0.32), (x + 0.02 * s, 0.0, 0.9), (x, 0.0, zh - 0.10)] if n == 0 else [(x, 0.02, -0.32), (x, 0.0, zh - 0.10)], 0.046, graine + s)
        if n < 2:  # la fourche, et une jambe de force
            for q in (-1, 1):
                _tube(F, [(x, 0, zh - 0.14), (x + 0.01, q * 0.075, zh + 0.10)], [0.028, 0.018], 5 if n == 0 else 3, "rondins", graine=graine + 4 + s + q, couche_bout="bois_clair")
            _perche(F, n, [(x + s * 0.12, 0.19, -0.28), (x, 0.0, 1.05)], 0.03, graine + 9 + s)
    _perche(F, n, _courbee((-l - 0.18, 0, zh - 0.02), (l + 0.18, 0, zh - 0.02), graine + 12, 0.03), 0.034, graine + 13, bout=0.85)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    # Le pan : une nappe imaginaire, dont on ne dessine que les fils. u le long de la perche, v du haut vers le bas.
    chute = lambda u: 1.22 + 0.22 * math.sin(2.3 * u * math.pi + 0.4) - 0.30 * math.exp(-((u - 0.30) / 0.10) ** 2)

    def nappe(u, v):
        x = -l + 0.14 + (2 * l - 0.28) * u
        x += 0.10 * math.sin(3 * math.pi * u + p1) * v
        y = -0.045 - 0.085 * v * (0.6 + 0.4 * math.sin(7 * u + p2)) - 0.03 * math.sin(21 * u + p1) * v
        return v3(x, y, zh + 0.01 - chute(u) * v)
    if n < 2:
        fils, pas, r = ((34, 7, 0.0042) if n == 0 else (13, 3, 0.011))
        for sens in (1, -1):
            for k in range(-fils // 2, fils):  # des fils en biais, qui se croisent en losanges
                a = k / fils * 1.5
                pts = []
                for q in range(pas + 1):
                    v = q / pas
                    u = a + 0.5 * v if sens > 0 else 1 - a - 0.5 * v
                    if 0 <= u <= 1:
                        pts.append(nappe(u, v))
                if len(pts) > 1:
                    g.tube(F, pts, [r] * len(pts), 3, "toile", graine=graine + 20, bouts=(False, False), variation=0.1)
    else:  # de loin, des pans froncés, avec du jour entre eux
        for u0, u1 in ((0.02, 0.20), (0.36, 0.58), (0.74, 0.97)):
            _peau(F, 2, "chaume", lambda u, v: nappe(u0 + (u1 - u0) * u * (0.5 + 0.5 * v) + 0.0, 1 - v), 1, 1, None, graine + int(u0 * 9), 0.2)
    # Le gros du filet, froncé sur la perche, en trois paquets.
    for k, (x, w, h) in enumerate(((-0.92, 0.42, 0.46), (0.10, 0.60, 0.34), (0.98, 0.40, 0.58))):
        T = Forme()
        _empile(T, n, "chaume", [(0, 0, -h, 0.05, 0.03), (0.01, 0, -h * 0.72, 0.62 * w / 2, 0.060), (0, 0, -h * 0.35, w / 2 * 0.86, 0.082), (0, 0, 0.0, w / 2, 0.075), (0, 0, 0.055, w / 2 * 0.9, 0.03)], (20, 9, 5), graine + 40 + k, 0.12, bosse=0.05, cote=1.0, doux=True, fermes=(True, True))
        F.ajouter(T, (x, 0.0, zh + 0.015))
    # La ralingue du bas et ses flotteurs.
    m = 18 if n == 0 else 8 if n == 1 else 3
    bord = [nappe(q / m, 1.0) for q in range(m + 1)]
    _corde(F, n, bord, graine + 50, 0.011 if n == 0 else 0.016, 0.5)
    if n < 2:
        for u in (0.004, 0.996):
            _corde(F, n, [nappe(u, q / 5) for q in range(6)], graine + 52, 0.009 if n == 0 else 0.013, 0.4)
        for q in range(1, m, 1 if n == 0 else 2):
            d = g.unitaire(bord[q + 1] - bord[q - 1])
            _tube(F, [bord[q] - d * 0.035, bord[q] + d * 0.035], [0.034, 0.034], 8 if n == 0 else 5, "bois_clair", graine=graine + 60 + q, variation=0.3 + 0.05 * (q % 5))
        panier(F, n, graine + 80, (0.86, -0.02, -0.03), 0.17, 0.16, None, anse=False)  # la manne aux poissons, dessous
        _dans_le_panier(F, n, (0.86, -0.02, 0.11), graine + 81)


def _dans_le_panier(F, n, ou, graine, long=0.26):
    """Une prise de poissons, jetés dans un panier à peu près dans le même sens."""
    c, tirage = v3(*ou), random.Random(graine)
    for k in range(7 if n == 0 else 3):
        a, e = tirage.uniform(0.2, 1.1) + (math.pi if k % 3 == 0 else 0), (k % 4 - 1.5) * 0.045
        d = v3(math.cos(a), math.sin(a), tirage.uniform(-0.15, 0.2))
        m = c + v3(-math.sin(a) * e, math.cos(a) * e, 0.016 * k)
        _poisson(F, n, m + d * long * 0.45, m - d * long * 0.55, 0.028 if n == 0 else 0.045, graine + 1 + k)


def _coque(F, n, graine, quille=-0.06):
    """La coque d'une barque de rivière, longue de 4,6 m en y : des virures à clin, un fond plat, l'étrave relevée en -y, un tableau
    étroit derrière. Rend `section(t, s)`, le point de la coque : t de 0 (étrave) à 1 (poupe), s de 0 (quille) à 1 (plat-bord)."""
    def demi(t):
        return 0.74 * max(0.0, 1 - abs(2 * t - 1.06) ** 2.6) ** 0.62 if t < 0.97 else 0.74 * 0.40
    fond = lambda t: quille + 0.30 * max(0.0, 1 - t / 0.30) ** 2 + 0.16 * max(0.0, (t - 0.72) / 0.28) ** 2
    plat = lambda t: 0.40 + 0.30 * max(0.0, 1 - t / 0.42) ** 1.7 + 0.12 * max(0.0, (t - 0.60) / 0.40) ** 1.6

    def section(t, s, e=0.0):
        w, b, h = max(0.018 if n < 2 else 0.0, demi(t)), fond(t), plat(t)  # de loin, sans étrave, les deux bords se touchent
        x = w * (0.62 + 0.38 * min(1.0, s) ** 0.75) if s > 0 else w * 0.62
        return v3(max(0.0, x - e), -2.3 + 4.6 * t, b + (h - b) * s)
    m, virures = {0: (16, 4), 1: (8, 2), 2: (4, 1)}[n]
    tirage = random.Random(graine)
    teintes = [tirage.uniform(0.2, 0.9) for _ in range(virures * 2 + 6)]
    ts = [q / m for q in range(m + 1)]
    for cote in (-1, 1):
        for k in range(virures):
            s0, s1, v = k / virures, (k + 1) / virures, teintes[k + (virures if cote > 0 else 0)]
            leve = 0.016 if n == 0 else 0.0  # le bas d'une virure couvre le haut de la précédente
            for t0, t1 in zip(ts, ts[1:]):
                a, b, c, d = (section(t, s) * (cote, 1, 1) + (cote * o, 0, 0) for t, s, o in ((t0, s0, leve), (t1, s0, leve), (t1, s1, 0.0), (t0, s1, 0.0)))
                uv = [(s0 * 0.6 + k, t0 * 4.6), (s0 * 0.6 + k, t1 * 4.6), (s1 * 0.6 + k, t1 * 4.6), (s1 * 0.6 + k, t0 * 4.6)]
                F.plaque(_tourne([a, b, c, d], cote), "poutre", _tourne(uv, cote), v, 0.1)
                if n == 0:  # l'ombre sous le clin
                    p, q = section(t0, s0) * (cote, 1, 1), section(t1, s0) * (cote, 1, 1)
                    F.plaque([p, q, b, a][::cote], "poutre", [(0, 0), (0, 0.3), (0.02, 0.3), (0.02, 0)][::cote], v * 0.3)
                i0, i1, i2, i3 = (section(t, s, 0.03) * (cote, 1, 1) for t, s in ((t0, s0), (t1, s0), (t1, s1), (t0, s1)))
                F.plaque(_tourne([i0, i1, i2, i3], -cote), "poutre", _tourne(uv, -cote), v * 0.7, 0.05)
        for t0, t1 in zip(ts, ts[1:]):  # le plat-bord
            a, b, c, d = section(t0, 1) * (cote, 1, 1), section(t1, 1) * (cote, 1, 1), section(t1, 1, 0.05) * (cote, 1, 1), section(t0, 1, 0.05) * (cote, 1, 1)
            haut = v3(0, 0, 0.022)
            dehors_ = v3(cote * 0.022, 0, 0)
            dedans = haut if n < 2 else 0 * haut  # de loin, sans chant au-dedans, le plat-bord descend jusqu'au bordé
            F.plaque([a + haut + dehors_, b + haut + dehors_, c + dedans, d + dedans][::cote], "poutre", [(0, t0 * 4.6), (0, t1 * 4.6), (0.07, t1 * 4.6), (0.07, t0 * 4.6)][::cote], 0.75, 0.7)
            F.plaque([a - haut * 1.3 + dehors_, b - haut * 1.3 + dehors_, b + haut + dehors_, a + haut + dehors_][::cote], "poutre", [(0, t0 * 4.6), (0, t1 * 4.6), (0.05, t1 * 4.6), (0.05, t0 * 4.6)][::cote], 0.6, 0.5)
            F.plaque([a - haut * 1.3, b - haut * 1.3, b - haut * 1.3 + dehors_, a - haut * 1.3 + dehors_][::cote], "poutre", [(0, t0 * 4.6), (0, t1 * 4.6), (0.03, t1 * 4.6), (0.03, t0 * 4.6)][::cote], 0.2, 0.2)
            if n < 2:
                F.plaque([d - haut, c - haut, c + haut, d + haut][::-cote], "poutre", [(0, t0 * 4.6), (0, t1 * 4.6), (0.05, t1 * 4.6), (0.05, t0 * 4.6)][::-cote], 0.4, 0.3)
    for t0, t1 in zip(ts, ts[1:]):  # le fond, dehors et dedans
        a, b = section(t0, 0), section(t1, 0)
        F.plaque([a * (-1, 1, 1), b * (-1, 1, 1), b, a], "poutre", [(-a[0], t0 * 4.6), (-b[0], t1 * 4.6), (b[0], t1 * 4.6), (a[0], t0 * 4.6)], 0.3)
        c, d = (section(t, 0.095 / (plat(t) - fond(t)), 0.012) for t in (t0, t1))  # le plancher va jusque dans le bordé
        F.plaque([c, d, d * (-1, 1, 1), c * (-1, 1, 1)], "planches", [(c[0], t0 * 4.6), (d[0], t1 * 4.6), (-d[0], t1 * 4.6), (-c[0], t0 * 4.6)], 0.35)
    # Le tableau de poupe et l'étrave.
    ligne = [section(1.0, s) for s in (0.0, 0.5, 1.0)]
    tableau = [p * (-1, 1, 1) for p in ligne[::-1]] + ligne
    F.plaque(tableau[::-1], "poutre", [(p[2], p[0]) for p in tableau[::-1]], 0.5, 0.2)
    F.plaque([p + (0, -0.03, 0) for p in tableau], "poutre", [(p[2], p[0]) for p in tableau], 0.3, 0.2)
    if n < 2:  # le chant du tableau, poli par les mains
        x, y, z = ligne[-1]
        F.plaque([(-x, y - 0.03, z), (x, y - 0.03, z), (x, y, z), (-x, y, z)], "poutre", [(0, 0), (0, 2 * x), (0.03, 2 * x), (0.03, 0)], 0.75, 0.7)
    if n < 2:
        a, b, c = section(0.0, 0.0) * (0, 1, 1), section(0.0, 0.6) * (0, 1, 1), section(0.0, 1.0) * (0, 1, 1)
        _poutre(F, a + (0, 0.02, -0.02), c + (0, -0.05, 0.16), 0.075, 0.10, n, graine + 3, dehors=(0, -1, 0.4), dos=True, biseau=0.02)
    return section


def barque(F, n, graine):
    """Une barque de pêche, son fond plat sous l'eau ou sur la grève : deux bancs, les rames rentrées, une manne, un filet en tas."""
    section = _coque(F, n, graine)
    for t in (0.36, 0.66) if n < 2 else (0.5,):
        p = section(t, 0.70)
        _lame(F, n, (-p[0] + 0.01, p[1], p[2]), (p[0] - 0.01, p[1], p[2]), 0.24, 0.035, graine + 10 + int(t * 9))
    if n == 2:
        return
    for t in (0.2, 0.36, 0.51, 0.66, 0.82):  # les membrures
        for s in (-1, 1):
            pts = [section(t, q, 0.045) * (s, 1, 1) + (0, 0, 0.03) for q in (0.0, 0.35, 0.94)]
            _poutre(F, pts[0], pts[1], 0.05, 0.04, 1, graine + 20, dehors=(-s, 0, 0.3), dos=True, bouts=(False, False))
            _poutre(F, pts[1], pts[2], 0.05, 0.04, 1, graine + 21, dehors=(-s, 0, 0.1), dos=True, bouts=(False, True))
        a = section(t, 0.0, 0.05)
        _poutre(F, (-a[0], a[1], a[2] + 0.045), (a[0], a[1], a[2] + 0.045), 0.05, 0.035, 1, graine + 22, dehors=(0, 0, 1), dos=True, bouts=(False, False))
    for s, t0, t1, dx in ((-1, 0.30, 0.93, 0.26), (1, 0.26, 0.90, 0.20)):  # les rames, couchées sur les bancs
        a, b = v3(s * dx, -2.3 + 4.6 * t0, 0.42), v3(s * (dx + 0.10), -2.3 + 4.6 * t1, 0.38)
        _tube(F, [a, (a + b) / 2, b], [0.020, 0.024, 0.022], 7 if n == 0 else 4, "bois_clair", graine=graine + 30 + s)
        d = g.unitaire(a - b)
        _lame(F, n, a + d * 0.02, a + d * 0.62, 0.15, 0.022, graine + 32 + s, couche="bois_clair")
    panier(F, n, graine + 40, (0.0, 1.45, section(0.8, 0)[2] + 0.05), 0.22, 0.22, None)
    _dans_le_panier(F, n, (0.0, 1.45, section(0.8, 0)[2] + 0.23), graine + 41, 0.32)
    # Le filet en tas à l'avant, ses lièges ; l'amarre lovée.
    z = section(0.2, 0)[2]
    _empile(F, n, "chaume", [(0, -1.22, z + 0.02, 0.36, 0.42), (0.02, -1.24, z + 0.15, 0.28, 0.32), (0.0, -1.25, z + 0.25, 0.12, 0.14), (0, -1.25, z + 0.28, 0.02, 0.02)], (18, 8, 5), graine + 50, 0.12, bosse=0.09, cote=0.8, doux=True)
    for k in range(9 if n == 0 else 3):
        t, q = 2.4 * k, 0.10 + 0.022 * k
        c = v3(q * math.cos(t), -1.24 + q * 1.1 * math.sin(t), z + 0.25 - q * 0.42)
        _tube(F, [c - (0.03, 0, 0), c + (0.03, 0.01, 0.01)], [0.03, 0.03], 7 if n == 0 else 4, "bois_clair", graine=graine + 51 + k, variation=0.4)
    m = 26 if n == 0 else 10
    spire = [(0.11 * (1 - 0.22 * q / m) * math.cos(4 * math.pi * q / m), -1.86 + 0.09 * (1 - 0.22 * q / m) * math.sin(4 * math.pi * q / m), section(0.09, 1.0)[2] - 0.12 + 0.03 * (q > m / 2)) for q in range(m + 1)]
    _corde(F, n, spire, graine + 60, 0.014)


def barque_retournee(F, n, graine):
    """Une barque hissée sur deux chevalets bas, la quille en l'air, qu'on calfate : ses coutures brayées, le pot de poix, l'étoupe."""
    T = Forme()
    _coque(T, n, graine, -0.12)
    if n < 2:  # les coutures passées à la poix, une pièce clouée au fond
        for x in (-0.22, 0.10):
            T.plaque([(x - 0.018, 0.98, -0.123), (x + 0.018, 0.98, -0.123), (x + 0.022, -0.86, -0.123), (x - 0.016, -0.86, -0.123)], "couleurs", [case("charbon", 0.4, 0.2), case("charbon", 0.45, 0.2), case("charbon", 0.45, 0.8), case("charbon", 0.4, 0.8)], 0.3)
        _lame(T, n, (0.0, 0.30, -0.130), (0.40, 0.28, -0.130), 0.34, 0.022, graine + 70, (0, 0, -1), "bois_clair")
    # On la retourne autour de sa longueur ; son plat-bord repose sur les chevalets.
    T.tourner(math.pi + math.radians(4), "y")
    F.ajouter(T, (0, 0, 0.62))
    for y in (-1.05, 1.20):
        z = 0.62 - (0.46 if y > 0 else 0.55)
        _tube(F, [(-0.98, y, z - 0.065), (0.98, y, z - 0.065)], [0.07, 0.06], (8, 5, 3)[n], "rondins", graine=graine + int(y * 5), couche_bout="bois_clair")
        for s in (-1, 1):
            _poutre(F, (s * 0.80, y - 0.02, -0.30), (s * 0.78, y, max(0.02, z - 0.10)), 0.10, 0.12, n, graine + 80 + s, dos=True)
    if n < 2:
        x, y = 0.98, -0.30
        _empile(F, n, "fer", [(x, y, 0.08, 0.10, 0.10), (x, y, 0.13, 0.15, 0.15), (x, y, 0.24, 0.155, 0.155), (x, y, 0.29, 0.135, 0.135), (x, y, 0.27, 0.12, 0.12)], (13, 8, 5), graine + 85, 0.5, dessus="charbon")
        for k in range(3):
            t = 2 * math.pi * k / 3
            _tube(F, [(x + 0.10 * math.cos(t), y + 0.10 * math.sin(t), 0.12), (x + 0.15 * math.cos(t), y + 0.15 * math.sin(t), -0.10)], [0.013, 0.011], 4, "fer")
        _tube(F, [(x + 0.02, y, 0.24), (x + 0.10, y - 0.14, 0.62)], [0.014, 0.016], 5, "bois_clair", graine=graine + 86)
        _empile(F, n, "pain", [(0.92, 0.42, -0.04, 0.16, 0.13), (0.92, 0.42, 0.06, 0.13, 0.10), (0.92, 0.42, 0.11, 0.03, 0.03)], (13, 7, 5), graine + 87, 0.9, bosse=0.12, cote=1.0, doux=True)  # l'étoupe


def escalier_de_berge(F, n, graine):
    """Un escalier de pierre couché dans un talus : ses marches usées entre deux murs qui descendent avec elles, une borne de chaque côté
    en haut. Il part du chemin, au niveau 0, et descend vers -y ; en bas, la terre recouvre les marches qui ne servent pas. La pente
    des marches est `Descente.PENTE`, dans ScenesDeLaCite.cs."""
    tirage = random.Random(graine)
    haut, giron, demi, marches, palier = 0.20, 0.32, 0.85, 13, 0.95
    pente, bas = haut / giron, -0.16 - giron * (marches - 1)
    if n == 2:
        for y0, y1, z0, z1 in ((-0.16, palier, 0.0, 0.0), (bas, -0.16, (bas + 0.03) * pente, -0.08)):
            F.plaque([(-demi, y0, z0), (demi, y0, z0), (demi, y1, z1), (-demi, y1, z1)], "pierre_taille", [(-demi, y0), (demi, y0), (demi, y1), (-demi, y1)], 0.5, 0.4)
    else:
        for k in range(marches):
            y0, y1, z = -0.16 - giron * k - 0.03, 0.42 if k == 0 else 0.20 - giron * k, -haut * k  # chaque marche passe sous celle d'avant
            coupes = [-demi] + sorted(tirage.uniform(-0.45, 0.45) for _ in range(1 + (k % 3 == 1))) + [demi] if n == 0 else [-demi, demi]
            for q, (x0, x1) in enumerate(zip(coupes, coupes[1:])):
                # Le milieu, où l'on passe, est plus creusé que les bords.
                use = lambda x: 0.034 * (1 - (x / demi) ** 2) * (n == 0)
                g.pierre(F, {(i, j, r): ((x0 + 0.004, x1 - 0.004)[i], (y0, y1)[j], (z - haut - 0.06, z - use((x0, x1)[i]) * (1, 0.5)[j])[r]) for i in (0, 1) for j in (0, 1) for r in (0, 1)}, n, graine + 10 * k + q,
                         couche="pierre_taille" if (k + q) % 4 else "moellons", biseau=0.026, jeu=0.012, faces="agdh")
        for k, x in enumerate([-demi, -0.28, 0.31] if n == 0 else [-demi]):  # les dalles du palier, au ras du chemin
            suite = [-demi, -0.28, 0.31, demi]
            g.bloc(F, x + 0.005, (suite[k + 1] if n == 0 else demi) - 0.005, 0.425, palier + (0.03 * (k - 1) if n == 0 else 0), -0.24, 0.0, n, graine + 180 + k, couche="pierre_taille", biseau=0.026, jeu=0.012, faces="agdhf")
    for s in (-1, 1):
        x0, x1 = sorted((s * (demi + 0.005), s * (demi + 0.32)))
        long_, k, y = 0.66 if n == 0 else 0.99, 0, 0.02
        while y > bas and n < 2:
            fin = max(bas, y - long_ * (tirage.uniform(0.85, 1.15) if n == 0 else 1))
            z = (y + fin) / 2 * pente + 0.30
            g.bloc(F, x0, x1, fin + 0.004, y - 0.004, z - 1.25, z - 0.08, n, graine + 200 + 9 * k + s, couche="moellons", biseau=0.022, jeu=0.012, faces="agdfh")
            g.bloc(F, x0 - 0.035, x1 + 0.035, fin - 0.012, y + 0.002, z - 0.085, z + tirage.uniform(-0.01, 0.02), n, graine + 300 + 9 * k + s, biseau=0.028, jeu=0.012, faces="agdfhb")
            y, k = fin, k + 1
        if n == 2:
            for a, b, c, d in (((x0, bas), (x1, bas), (x1, 0.02), (x0, 0.02)),):
                p = [(q[0], q[1], q[1] * pente + 0.30) for q in (a, b, c, d)]
                F.plaque(p, "moellons", [(q[0], q[1]) for q in (a, b, c, d)], 0.5, 0.3)
            for x, sens in ((x0, 1), (x1, -1)):
                p = [(x, bas, bas * pente - 0.9), (x, 0.02, -0.9), (x, 0.02, 0.30), (x, bas, bas * pente + 0.30)]
                F.plaque(p[::-1] if sens > 0 else p, "moellons", [(q[1], q[2]) for q in (p[::-1] if sens > 0 else p)], 0.45, 0.2)
        g.bloc(F, x0 - 0.05, x1 + 0.05, 0.02, 0.44, -0.9, 0.84, n, graine + 400 + s, couche="moellons", faces="agdfh", biseau=0.034, jeu=0.014)
        g.pierre(F, {(i, j, r): ((x0 - 0.10, x1 + 0.10)[i] + (1, -1)[i] * 0.09 * r, (-0.03, 0.49)[j] + (1, -1)[j] * 0.09 * r, (0.83, 1.0)[r]) for i in (0, 1) for j in (0, 1) for r in (0, 1)}, n, graine + 420 + s, biseau=0.03, jeu=0.012, faces="agdfhb")
        if n == 0:
            for k in range(5):
                y = -0.35 - 0.7 * k + tirage.uniform(-0.15, 0.15)
                _herbe(F, n, (s * (demi + 0.40), y, y * pente - 0.02), 0.10, 0.30, graine + 500 + k + s, "feuille" if k % 2 else "feuille_vigne", 7)


def ponton(F, n, graine):
    """Un ponton de rive, travée après travée : ses planches usées à fleur de berge, ses pieux qui plongent."""
    loin = random.Random(graine)
    lames = 7
    if n < 2:
        for k in range(lames):  # chaque planche s'arrête où elle peut, côté rivière
            x0, x1 = -0.75 + 1.5 * k / lames, -0.75 + 1.5 * (k + 1) / lames
            bout, dz = -1.60 + loin.uniform(0.0, 0.10), loin.uniform(-0.012, 0.008)
            _lame(F, n, ((x0 + x1) / 2, bout, 0.0 + dz), ((x0 + x1) / 2, 0.06, 0.004 + dz * 0.5), 1.5 / lames - 0.010, 0.05, graine + k, couche="planches" if k % 3 else "poutre")
    else:
        F.plaque([(-0.75, -1.56, 0.02), (0.75, -1.56, 0.02), (0.75, 0.05, 0.02), (-0.75, 0.05, 0.02)], "planches", [(0, 0), (1.5, 0), (1.5, 1.6), (0, 1.6)], 0.5)
        F.plaque([(-0.75, -1.56, -0.12), (0.75, -1.56, -0.12), (0.75, -1.56, 0.02), (-0.75, -1.56, 0.02)], "poutre", [(0, 0), (0, 1.5), (0.14, 1.5), (0.14, 0)], 0.4)
    # Les longrines vont d'un bout à l'autre de la travée, exactement : la suivante les continue.
    for y in (-1.38, -0.22) if n < 2 else ():
        _poutre(F, (-0.75, y, -0.10), (0.75, y, -0.10), 0.15, 0.13, n, graine + 20 + int(y * 5), dos=True, jeu=0.0, variation=0.5)
    for y, h in ((-1.40, 0.42), (-0.24, -0.05)):
        _tube(F, [(0.02, y, -2.3), (0.0, y, -0.6), (-0.01, y - 0.12 * (h > 0), h)] if n < 2 else [(0.02, y, -2.3), (0.0, y - 0.06, h)], [0.10, 0.092, 0.085] if n < 2 else [0.095, 0.085], (10, 6, 4)[n], "rondins", graine=graine + 30 + int(y * 3), couche_bout="bois_clair")
    if n < 2:
        _poutre(F, (0.09, -1.50, -0.24), (0.09, -0.10, -0.24), 0.11, 0.10, n, graine + 40, dehors=(1, 0, 0), dos=True)
        if n == 0:  # une amarre passée au pieu
            _ligature(F, (-0.01, -1.51, 0.22), 0.098, graine + 41, "z", 3)


def lavoir(F, n, graine):
    """Le lavoir : un long bassin de pierre aux margelles usées en pente, l'eau qui y coule d'une borne, un toit de bardeaux sur six
    poteaux ; du linge qu'on bat, des paniers, des battoirs, la planche à genoux."""
    tirage = random.Random(graine)
    l, p, h, niveau = 1.42, 0.80, 0.50, 0.38
    if n == 2:
        g.bloc(F, -l, l, -p, p, -0.32, h, 2, graine, couche="pierre_taille", faces="agdhf")
        F.plaque([(-l + 0.3, -p + 0.3, h + 0.006), (l - 0.3, -p + 0.3, h + 0.006), (l - 0.3, p - 0.3, h + 0.006), (-l + 0.3, p - 0.3, h + 0.006)], "verre", [(0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02)], 0.1)
    else:
        k = 0
        for cote in range(4):  # les parements, puis les margelles inclinées vers l'eau
            long_, large = (l, p) if cote % 2 == 0 else (p, l)
            x = -long_
            while x < long_ - 1e-6:
                pas = tirage.uniform(0.42, 0.66)
                fin = long_ if long_ - x - pas < 0.3 else x + pas
                P = Forme()
                g.bloc(P, x + 0.004, fin - 0.004, -large, -large + 0.24, -0.34, h - 0.075, n, graine + k, faces="agdf", couche="moellons" if k % 5 == 0 else "pierre_taille", biseau=0.024, jeu=0.010)
                z0, z1 = h - 0.115, h + tirage.uniform(-0.008, 0.008)
                creux = tirage.uniform(0.035, 0.065)
                g.pierre(P, {(i, j, q): ((x + 0.004, fin - 0.004)[i], (-large - 0.05, -large + 0.30)[j], (z0 + 0.003, (z1, z1 - creux)[j])[q]) for i in (0, 1) for j in (0, 1) for q in (0, 1)}, n, graine + 40 + k, biseau=0.026, jeu=0.008, faces="agdhbf")
                F.ajouter(P.tourner(cote * math.pi / 2))
                x, k = fin, k + 1
        F.plaque([(-l + 0.2, -p + 0.2, niveau), (l - 0.2, -p + 0.2, niveau), (l - 0.2, p - 0.2, niveau), (-l + 0.2, p - 0.2, niveau)], "verre", [(0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02)], 0.1)
        g.bloc(F, l - 0.10, l + 0.26, -0.20, 0.20, -0.3, 1.02, n, graine + 60, faces="agdhf", biseau=0.045, jeu=0.012)  # la borne et son bec
        _tube(F, [(l - 0.06, 0, 0.84), (l - 0.30, 0, 0.83), (l - 0.36, 0, 0.76)], [0.026, 0.022, 0.022], 6 if n == 0 else 4, "fer")
        F.plaque([(l - 0.375, -0.016, niveau), (l - 0.375, 0.016, niveau), (l - 0.36, 0.016, 0.77), (l - 0.36, -0.016, 0.77)][::-1], "verre", [(0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02)], 0.6)
        F.plaque([(l - 0.375, -0.016, niveau), (l - 0.375, 0.016, niveau), (l - 0.36, 0.016, 0.77), (l - 0.36, -0.016, 0.77)], "verre", [(0, 0), (0.02, 0), (0.02, 0.02), (0, 0.02)], 0.6)
    # La charpente.
    xp, yp, zs = 1.80, 1.10, 1.83
    for x in (-xp, 0.0, xp):
        for s in (-1, 1):
            if n == 2 and x == 0.0:
                continue
            _poutre(F, (x, s * yp, -0.32), (x, s * yp, zs), 0.13, 0.13, n, graine + 70 + int(x) + s, dos=True, biseau=0.02)
            if n < 2:
                for q in (-1, 1):
                    if abs(x + q * 0.4) < xp:
                        _poutre(F, (x + q * 0.04, s * yp, zs - 0.40), (x + q * 0.38, s * yp, zs - 0.03), 0.07, 0.07, n, graine + 75 + q + int(x), dos=True)
    for s in (-1, 1):
        _poutre(F, (-xp - 0.14, s * yp, zs + 0.04), (xp + 0.14, s * yp, zs + 0.04), 0.14, 0.14, n, graine + 80 + s, dehors=(0, 0, 1), dos=True)
    if n < 2:
        for x in (-xp, 0.0, xp):
            _poutre(F, (x, -yp - 0.05, zs + 0.04), (x, yp + 0.05, zs + 0.04), 0.12, 0.12, n, graine + 84 + int(x), dehors=(0, 0, 1), dos=True)
            _poutre(F, (x, 0, zs + 0.08), (x, 0, 2.60), 0.10, 0.10, n, graine + 88 + int(x), dos=True)
    zf, zb, bord = 2.66, 1.86, 1.30
    _pan_de_bardeaux(F, n, (-2.0, -bord, zb), (2.0, -bord, zb), (2.0, 0.0, zf), (-2.0, 0.0, zf), graine + 90)
    _pan_de_bardeaux(F, n, (2.0, bord, zb), (-2.0, bord, zb), (-2.0, 0.0, zf), (2.0, 0.0, zf), graine + 91)
    _poutre(F, (-2.03, 0, zf + 0.035), (2.03, 0, zf + 0.035), 0.20, 0.07, n, graine + 92, dehors=(0, 0, 1), dos=True)
    if n == 2:
        return
    # Le linge : un drap sur la margelle qui trempe, un autre tordu, une pile, un panier, deux battoirs, des planches à genoux.
    chemin = ((-p - 0.075, 0.20), (-p - 0.07, h - 0.02), (-p - 0.02, h + 0.022), (-p + 0.26, h - 0.025), (-p + 0.33, niveau + 0.01), (-p + 0.62, niveau + 0.012))

    def drap(u, v, x0=-0.95, large=0.62):
        t = (1 - v) * (len(chemin) - 1)
        i = min(int(t), len(chemin) - 2)
        y, z = (chemin[i][m] * (1 - t + i) + chemin[i + 1][m] * (t - i) for m in (0, 1))
        return v3(x0 + large * u + 0.03 * math.sin(5 * v + 9 * u), y - 0.012 * abs(math.sin(9 * u)), z + 0.012 * abs(math.sin(8 * u + 6 * v)))
    _peau(F, n, "ecru", lambda u, v: drap(u, 1 - v), (6, 3, 1)[n], 5, None, graine + 100, 0.95)
    _peau(F, n, "guede", lambda u, v: drap(u, 1 - v, 0.62, 0.36) + (0, 0, 0.004), (4, 2, 1)[n], 5, None, graine + 101, 0.7)
    m = 9 if n == 0 else 4
    tors = [(-0.12 + 0.55 * q / m, -p + 0.08 + 0.05 * math.sin(4 * q / m), h + 0.045 + 0.012 * math.sin(9 * q / m)) for q in range(m + 1)]
    debut = len(F.faces)
    g.tube(F, tors, [0.045 * (0.6 + 0.4 * math.sin(math.pi * q / m) + 0.12 * (q % 2)) for q in range(m + 1)], 7 if n == 0 else 4, "couleurs", graine=graine, variation=0.9)
    for f in range(debut, len(F.faces)):
        F.uvs[f] = [case("ecru", 0.2 + 0.12 * (c % 4), 0.3 + 0.05 * (f % 9)) for c in range(len(F.faces[f]))]
    _pile_de_draps(F, n, (-1.55, -0.95, 0.0), 0.42, 0.34, ("ecru", "ecru", "raye_bleu", "ecru", "garance"), graine + 105, 0.05)
    for k, (x, y, r) in enumerate(((1.42, -1.12, 0.25), (-1.60, 0.35, 0.23))):
        panier(F, n, graine + 110 + k, (x, y, -0.02), r, 0.28, None, anse=False)
        _empile(F, n, "ecru", [(x, y, 0.16, r * 0.88, r * 0.88), (x + 0.02, y, 0.30, r * 0.78, r * 0.72), (x, y, 0.37, r * 0.25, r * 0.22)], (12, 7, 5), graine + 112 + k, 0.9, bosse=0.09, cote=0.5, doux=True)
    for k, (x, y, z, a) in enumerate(((0.52, -p + 0.03, h + 0.045, 0.5), (-1.10, -1.06, 0.02, -0.4))):
        T = Forme()
        _lame(T, n, (0, 0, 0), (0.24, 0, 0), 0.15, 0.032, graine + 115 + k, couche="bois_clair")
        _tube(T, [(-0.17, 0, 0), (0.02, 0, 0)], [0.017, 0.017], 6 if n == 0 else 4, "bois_clair", graine=graine + 116 + k)
        F.ajouter(T.tourner(a), (x, y, z))
    for k, x in enumerate((-0.62, 0.34)):  # la caisse à genoux, garnie de paille
        _lame(F, n, (x - 0.24, -1.12, 0.03), (x + 0.24, -1.12, 0.03), 0.34, 0.03, graine + 120 + k)
        _lame(F, n, (x - 0.24, -0.95, 0.15), (x + 0.24, -0.95, 0.15), 0.26, 0.025, graine + 122 + k, (0, -1, 0))
        for s in (-1, 1):
            _lame(F, n, (x + s * 0.25, -1.28, 0.12), (x + s * 0.25, -0.95, 0.12), 0.20, 0.025, graine + 124 + k + s, (s, 0, 0))
        _empile(F, n, "chaume", [(x, -1.12, 0.04, 0.22, 0.14), (x, -1.12, 0.10, 0.18, 0.12), (x, -1.12, 0.12, 0.03, 0.03)], (11, 7, 5), graine + 126 + k, bosse=0.08)


# ---------- Les pauvres, au pied du rempart ----------

def _mur_de_bric(F, n, p0, p1, haut, graine, bas=-0.30, baie=None, garni=()):
    """Une paroi de planches dépareillées, de p0 à p1 vus du dehors ; `haut(u)` donne sa crête, u de 0 à 1. `baie` : (u0, u1, z), une
    porte béante. `garni` : les tronçons qu'une étoffe ou une peau bouche, (u0, u1, z0, z1, case)."""
    a, b = v3(p0[0], p0[1], 0), v3(p1[0], p1[1], 0)
    long = float(np.linalg.norm(b - a))
    dehors = np.cross((b - a) / long, v3(0, 0, 1))
    tirage = random.Random(graine)
    if n == 2:
        # La baie, vue de loin, n'est qu'une plaque sombre.
        F.plaque([a + (0, 0, bas), b + (0, 0, bas), b + (0, 0, haut(1)), a + (0, 0, haut(0))], "poutre", [(0, 0), (0, long), (haut(1) - bas, long), (haut(0) - bas, 0)][::1], 0.45, 0.1)
        F.plaque([b - dehors * 0.05 + (0, 0, bas), a - dehors * 0.05 + (0, 0, bas), a - dehors * 0.05 + (0, 0, haut(0)), b - dehors * 0.05 + (0, 0, haut(1))], "poutre", [(0, 0), (0, long), (haut(0) - bas, long), (haut(1) - bas, 0)], 0.1)
        if baie:
            F.plaque([_entre(a, b, baie[0]) + dehors * 0.02 + (0, 0, 0), _entre(a, b, baie[1]) + dehors * 0.02, _entre(a, b, baie[1]) + dehors * 0.02 + (0, 0, baie[2]), _entre(a, b, baie[0]) + dehors * 0.02 + (0, 0, baie[2])], "couleurs", _noir(4), 0.0)
        return
    x = 0.0
    while x < long - 0.02:
        w = min(long - x, tirage.uniform(0.11, 0.25) * (1 if n == 0 else 2.2))
        u = (x + w / 2) / long
        if not (baie and baie[0] < u < baie[1]):
            z1 = haut(u) - (tirage.uniform(0.0, 0.10) if n == 0 else 0.03)
            trou = next((q for q in garni if q[0] < u < q[1]), None)
            couche = tirage.choice(("poutre", "poutre", "planches", "poutre", "bois_clair" if tirage.random() < 0.4 else "planches"))
            e, penche = tirage.uniform(-0.02, 0.02), tirage.uniform(-0.018, 0.018) * (n == 0)
            pied, tete = _entre(a, b, u) + dehors * e, _entre(a, b, u) + (b - a) / long * penche + dehors * e * 0.6
            for z0_, z1_ in ((bas, z1),) if trou is None else ((bas, trou[2]), (trou[3], z1)):
                if z1_ - z0_ > 0.05:
                    _lame(F, n, pied + (0, 0, z0_), tete + (0, 0, z1_), w * tirage.uniform(0.90, 1.0) - 0.008, 0.03, graine + int(x * 100), tuple(dehors), couche)
        x += w
    # Le noir derrière les fentes et dans la baie.
    fond = [a - dehors * 0.05 + (0, 0, bas), b - dehors * 0.05 + (0, 0, bas), b - dehors * 0.05 + (0, 0, haut(1) - 0.08), a - dehors * 0.05 + (0, 0, haut(0) - 0.08)]
    if baie:
        u0, u1 = baie[0], baie[1]
        for v0, v1 in ((0.0, u0), (u1, 1.0)):
            p, q = _entre(fond[0], fond[1], v0), _entre(fond[0], fond[1], v1)
            F.plaque([p, q, _entre(fond[3], fond[2], v1), _entre(fond[3], fond[2], v0)], "couleurs", _noir(4), 0.0)
    else:
        F.plaque(fond, "couleurs", _noir(4), 0.0)
    for u0, u1, z0, z1, nom in garni:
        p, q = _entre(a, b, u0) + dehors * 0.035, _entre(a, b, u1) + dehors * 0.035
        etoffe(F, n, nom, (p + (0, 0, z0 - 0.08), q + (0, 0, z0 - 0.05), q + (0, 0, z1 + 0.06), p + (0, 0, z1 + 0.07)), (4, 4), lambda u, v: 0.12 * (1 - v), 0, 0.02, graine + 50, dessous=False)


def _dedans(F, x0, x1, y0, y1, toit):
    """Le dedans d'une cabane, vu par sa porte : du noir jusque sous le toit, dont `toit(x, y)` donne la hauteur."""
    m = (x0 + x1) / 2
    F.plaque([(x0, y1, -0.05), (x1, y1, -0.05), (x1, y1, toit(x1, y1)), (m, y1, toit(m, y1)), (x0, y1, toit(x0, y1))], "couleurs", _noir(5), 0.0)
    F.plaque([(x0, y0, -0.05), (x0, y1, -0.05), (x0, y1, toit(x0, y1)), (x0, y0, toit(x0, y0))], "couleurs", _noir(4), 0.0)
    F.plaque([(x1, y1, -0.05), (x1, y0, -0.05), (x1, y0, toit(x1, y0)), (x1, y1, toit(x1, y1))], "couleurs", _noir(4), 0.0)


def _pierres_de_toit(F, n, sur, normale, graine, combien=5):
    """Des pierres et des branches posées sur un chaume, dont `sur` donne le dessus, pour que le vent ne l'emporte pas."""
    tirage = random.Random(graine)
    for k in range(combien if n == 0 else 3 if n == 1 else 0):
        P, s = Forme(), tirage.uniform(0.085, 0.135)
        g.bloc(P, -s, s, -s * 0.8, s * 0.8, -0.05, s * 0.75, n, graine + k, couche="moellons", faces="agdhf", biseau=0.034, jeu=0.024)
        F.ajouter(_dresser(P, normale, tirage.uniform(0, 3)), sur(tirage.uniform(0.08, 0.92), tirage.uniform(0.10, 0.80)))
    for k, (u0, v0, u1, v1) in enumerate(((0.02, 0.34, 0.98, 0.30), (0.04, 0.72, 0.96, 0.76)) if n < 2 else ()):
        m = 5 if n == 0 else 2
        _perche(F, n, [sur(u0 + (u1 - u0) * q / m, v0 + (v1 - v0) * q / m, 0.018) for q in range(m + 1)], 0.022, graine + 20 + k)


def cabane_0(F, n, graine):
    """Une cabane d'indigents, appuyée au rempart : des planches dépareillées, un pan de clayonnage, un chaume mangé qu'on retient avec
    des pierres, un haillon en guise de porte."""
    x, yf, z0, z1 = 1.32, -1.92, 1.50, 2.30
    toit = lambda y: z1 + (z1 - z0) / 2.12 * y  # la hauteur du toit au droit de y
    for s in (-1, 1):
        _perche(F, n, [(s * x, yf, -0.32), (s * (x - 0.03), yf + 0.02, 0.8), (s * x, yf, toit(yf) - 0.02)] if n == 0 else [(s * x, yf, -0.32), (s * x, yf, toit(yf) - 0.02)], 0.06, graine + s)
    # La façade : la porte à droite, un trou bouché d'une peau à gauche. Puis les deux joues, qui montent vers le rempart.
    _mur_de_bric(F, n, (-x, yf), (x, yf), lambda u: toit(yf) - 0.02 + 0.03 * math.sin(9 * u), graine + 10, baie=(0.56, 0.84, 1.36), garni=((0.14, 0.32, 0.72, 1.14, "peau"),))
    _mur_de_bric(F, n, (x, yf), (x, 0.0), lambda u: toit(yf * (1 - u)) - 0.03, graine + 20)
    _mur_de_bric(F, n, (-x, 0.0), (-x, yf), lambda u: toit(yf * u) - 0.03, graine + 30, garni=((0.40, 0.66, 0.50, 1.10, "haillon"),))
    if n < 2:
        _dedans(F, -x + 0.06, x - 0.06, yf + 0.06, -0.15, lambda px, y: toit(y) - 0.04)
        # Le cadre de la porte, le haillon qui la ferme à moitié.
        xa, xb = -x + 2 * x * 0.56, -x + 2 * x * 0.84
        for q in (xa, xb):
            _poutre(F, (q, yf - 0.02, -0.30), (q, yf - 0.02, 1.42), 0.08, 0.08, n, graine + 40 + int(q * 9), dos=True)
        _poutre(F, (xa - 0.10, yf - 0.03, 1.40), (xb + 0.12, yf - 0.03, 1.43), 0.10, 0.09, n, graine + 43, dos=True)

        def porte(u, v):
            tire = 0.62 - 0.22 * (1 - v)
            return v3(xa + 0.03 + (xb - xa - 0.04) * u * tire, yf - 0.085 - 0.03 * math.sin(15 * u + 1) - 0.05 * (1 - v), 0.10 + 1.29 * v)
        _peau(F, n, "haillon", porte, (7, 3, 1)[n], (6, 3, 1)[n], lambda u, v: 0.7 * (1 - v) ** 1.2, graine + 45, 0.55, plis=lambda u, v: math.sin(15 * u + 1))
    # Le chaume : il déborde, plus maigre d'un côté ; une bâche rapiécée bouche son plus gros trou.
    coins = ((-1.46, -2.21, toit(-2.21)), (1.44, -2.17, toit(-2.17)), (1.45, 0.0, z1 + 0.02), (-1.44, 0.0, z1 + 0.03))
    sur, nn = _pan_de_chaume(F, n, *coins, graine + 50, 0.12)
    if n < 2:
        _pierres_de_toit(F, n, sur, nn, graine + 60, 6)

        def bache(u, v):
            bord = max(abs(2 * u - 1), abs(2 * v - 1)) > 0.99
            return sur(0.50 + 0.38 * u + 0.03 * math.sin(4 * v), 0.33 + 0.33 * v + 0.02 * math.sin(3 * u), 0.008 if bord else 0.030 + 0.012 * math.sin(19 * u + 11 * v))
        grille = _peau(F, n, "haillon", bache, (9, 3, 1)[n], (6, 2, 1)[n], None, graine + 61, 0.35, dessous=False, plis=lambda u, v: math.sin(19 * u + 11 * v))
        for k, (u, v) in enumerate(((0.08, 0.10), (0.93, 0.14), (0.90, 0.90), (0.10, 0.88))):  # quatre pierres la tiennent
            P = Forme()
            g.bloc(P, -0.07, 0.07, -0.055, 0.055, -0.03, 0.07, n, graine + 63 + k, couche="moellons", faces="agdhf", biseau=0.022, jeu=0.014)
            F.ajouter(_dresser(P, nn, 0.7 * k), bache(u, v))
        # Devant : un billot pour s'asseoir, une jarre ébréchée, un seau, trois bûches, une loque qui sèche sous l'avancée.
        _empile(F, n, "rondins", [(-0.62, -2.10, -0.2, 0.15, 0.15), (-0.62, -2.10, 0.34, 0.145, 0.145)], (11, 7, 5), graine + 70, dessus="bois_clair")
        _pot(F, n, (-1.08, -2.12, -0.03), 0.13, 0.33, "jarre", graine + 71)
        from kit import _buche
        _seau(F, n, (0.86, -2.13, -0.02), graine + 72)
        for k in range(3):
            T = Forme()
            _buche(T, 0, 0, 0.06, -0.24, 0.24, n, graine + 73 + k)
            F.ajouter(T.tourner(1.45 + 0.1 * k), (1.18, -2.10 + 0.02 * k, 0.045 + 0.10 * (k == 2)))
        _corde(F, n, _pendue((-1.30, yf - 0.13, 1.36), (-0.14, yf - 0.10, 1.32), 0.05, 5 if n == 0 else 2), graine + 76, 0.007)
        _drap(F, n, "ecru", (-1.22, yf - 0.125, 1.33), (-0.94, yf - 0.12, 1.31), 0.42, graine + 77, 0.8)
        _drap(F, n, "haillon", (-0.60, yf - 0.115, 1.28), (-0.28, yf - 0.11, 1.30), 0.34, graine + 78, 0.8)


def cabane_1(F, n, graine):
    """Une cabane plus basse, faîte vers la rue : des murets de pierres sèches, un pignon de branches tressées, un pan de chaume et un
    pan de vieilles planches, un auvent de toile rapiécée sur deux perches."""
    tirage = random.Random(graine)
    x, yf, ze, zf = 1.14, -1.72, 1.02, 2.30
    # Les murets, puis le pignon, dont le bas est clayonné et le haut fait de bouts de planches.
    if n < 2:
        for s in (-1, 1):
            g.bloc(F, s * x - 0.16, s * x + 0.16, yf, 0.0, -0.32, ze - 0.06, 1, graine + s, couche="moellons", faces="agdhf")
            if n == 0:  # le dessus du muret, des pierres une à une
                y = yf + 0.02
                while y < -0.12:
                    c = tirage.uniform(0.20, 0.34)
                    P = Forme()
                    g.bloc(P, -0.17, 0.17, 0, min(c, -y) - 0.01, -0.08, tirage.uniform(0.05, 0.12), 0, graine + int(-y * 50) + s, couche="moellons", faces="agdhf", biseau=0.03, jeu=0.022)
                    F.ajouter(P, (s * x + tirage.uniform(-0.02, 0.02), y, ze - 0.05))
                    y += c
    else:
        for s in (-1, 1):
            g.bloc(F, s * x - 0.16, s * x + 0.16, yf, 0.0, -0.32, ze, 2, graine + s, couche="moellons", faces="agdh")
    pignon = lambda px: ze + (zf - ze) * (1 - abs(px) / (x + 0.12))
    if n == 2:
        F.plaque([(-x, yf, -0.3), (x, yf, -0.3), (x, yf, ze), (0, yf, zf), (-x, yf, ze)], "chaume", [(0, 0), (0, 2.4), (1.3, 2.4), (2.6, 1.2), (1.3, 0)], 0.1)
        F.plaque([(-0.36, yf - 0.02, 0.0), (0.26, yf - 0.02, 0.0), (0.24, yf - 0.02, 1.30), (-0.34, yf - 0.02, 1.30)], "couleurs", _noir(4), 0.0)
    else:
        for k, px in enumerate((-1.06, -0.72, -0.38, 0.30, 0.66, 1.04)):  # les piquets du clayonnage
            _tube(F, [(px, yf, -0.32), (px + tirage.uniform(-0.02, 0.02), yf, pignon(px) - 0.04)], [0.032, 0.024], 6 if n == 0 else 4, "rondins", graine=graine + 10 + k)
        rangs_ = 17 if n == 0 else 7
        for cote, (a, b) in enumerate(((-1.10, -0.36), (0.28, 1.08))):  # les brins, tressés de part et d'autre de la porte
            for k in range(rangs_):
                z, s = 0.03 + 1.04 * k / rangs_, 1 if k % 2 else -1
                m = 7 if n == 0 else 3
                pts = [(a + (b - a) * q / m, yf + s * 0.036 * math.cos(math.pi * (a + (b - a) * q / m) / 0.35), z + tirage.uniform(-0.008, 0.008)) for q in range(m + 1)]
                _tube(F, pts, [0.026 if n == 0 else 0.062] * (m + 1), 5 if n == 0 else 4, "rondins", graine=graine + 20 + k + 40 * cote, bouts=(True, True), couche_bout="bois_clair")
        px = -1.02
        while px < 1.0:  # le haut du pignon, en planches de rebut
            w = tirage.uniform(0.11, 0.20) * (1 if n == 0 else 2)
            c = px + w / 2
            bas = 1.36 if -0.40 < c < 0.30 else 1.05
            if pignon(c) - bas > 0.10:
                _lame(F, n, (c, yf - 0.03, bas), (c + tirage.uniform(-0.01, 0.01), yf - 0.03, pignon(c) - tirage.uniform(0.02, 0.07)), w - 0.008, 0.026, graine + 60 + int(px * 20), (0, -1, 0), tirage.choice(("poutre", "planches", "poutre", "bois_clair")))
            px += w
        fond = lambda px: (px, yf + 0.06, pignon(px) - 0.01)  # le noir monte jusque sous le toit
        F.plaque([(-1.1, yf + 0.06, 0.0), (-0.36, yf + 0.06, 0.0), fond(-0.36), fond(-1.1)], "couleurs", _noir(4), 0.0)
        F.plaque([(0.28, yf + 0.06, 0.0), (1.1, yf + 0.06, 0.0), fond(1.1), fond(0.28)], "couleurs", _noir(4), 0.0)
        F.plaque([(-0.36, yf + 0.06, 1.36), (0.28, yf + 0.06, 1.36), fond(0.28), fond(0.0), fond(-0.36)], "couleurs", _noir(5), 0.0)
        _dedans(F, -x + 0.18, x - 0.18, yf + 0.06, -0.15, lambda px, y: pignon(px) - 0.005)
        for q in (-0.37, 0.29):
            _poutre(F, (q, yf - 0.03, -0.30), (q, yf - 0.03, 1.38), 0.075, 0.075, n, graine + 70 + int(q * 9), dos=True)
        _poutre(F, (-0.46, yf - 0.04, 1.36), (0.38, yf - 0.04, 1.34), 0.09, 0.08, n, graine + 73, dos=True)
        _peau(F, n, "cuir", lambda u, v: v3(-0.33 + (0.30 + 0.10 * v) * u, yf - 0.085 - 0.03 * math.sin(11 * u) - 0.04 * (1 - v), 0.12 + 1.22 * v), (5, 2, 1)[n], (5, 2, 1)[n], lambda u, v: 0.5 * (1 - v) ** 1.2, graine + 74, 0.35, plis=lambda u, v: math.sin(11 * u))
    # Le toit : du chaume à gauche, des planches de rebut à droite, une perche sur le faîte.
    y0, xb, zb = -2.02, 1.37, ze - 0.12
    _perche(F, n, [(0.0, y0 - 0.10, zf + 0.07), (0.01, -0.02, zf + 0.10)], 0.05, graine + 130, bout=0.9)
    gauche = ((-xb, 0.0, zb), (-xb, y0, zb), (0.03, y0 - 0.05, zf), (0.03, 0.0, zf))
    _pierres_de_toit(F, n, *_pan_de_chaume(F, n, *gauche, graine + 80, 0.13, faite=True), graine + 85, 4)
    a, b, c, d = (v3(*q) for q in ((xb, y0, zb), (xb, 0.0, zb), (-0.02, 0.0, zf + 0.02), (-0.02, y0 - 0.03, zf + 0.02)))
    nn = g.unitaire(np.cross(b - a, d - a))
    if n == 2:
        F.plaque([p + nn * 0.05 for p in (a, b, c, d)], "poutre", [(0, 0), (0, 2), (1.9, 2), (1.9, 0)][::1], 0.5)
        F.plaque([p for p in (b, a, d, c)], "poutre", [(0, 2), (0, 0), (1.9, 0), (1.9, 2)], 0.2)
        F.plaque([a, a + nn * 0.05, d + nn * 0.05, d][::-1], "poutre", [(0, 0), (0.05, 0), (0.05, 1.9), (0, 1.9)][::-1], 0.3)
    else:
        rangs_ = 3
        for k in range(rangs_):  # trois rangs de bouts de planches, qui se couvrent
            y = 0.0
            while y > y0 + 0.05:
                w = min(y - y0, tirage.uniform(0.13, 0.27) * (1 if n == 0 else 2))
                u = (y - w / 2 - y0) / (0.0 - y0)
                p, q = _entre(_entre(a, b, u), _entre(d, c, u), max(0.0, k / rangs_ - 0.05)), _entre(_entre(a, b, u), _entre(d, c, u), min(1.0, (k + 1) / rangs_ + 0.05))
                leve = 0.028 + 0.030 * (k % 2) + tirage.uniform(0, 0.014)
                _lame(F, n, p + nn * (leve + 0.012) + (a - d) * tirage.uniform(0, 0.03), q + nn * leve, w - 0.006, 0.024, graine + 90 + k * 13 + int(-y * 20), tuple(nn), tirage.choice(("poutre", "planches", "poutre", "bois_clair", "poutre")))
                y -= w
        F.plaque([b, a, d, c], "planches", [(0, 2), (0, 0), (1.9, 0), (1.9, 2)], 0.1)
        F.plaque([p + nn * 0.012 for p in (a, b, c, d)], "couleurs", _noir(4), 0.0)
        _lame(F, n, a + nn * 0.02 + (0, -0.012, 0), d + nn * 0.02 + (0, -0.012, 0), 0.12, 0.025, graine + 129, (0, -1, 0))  # la planche de rive
        # L'auvent rapiécé, bas sur la droite, et la perche qui le lève.
        grille = _toile_tendue(F, n, "haillon", (0.34, -2.28, 1.10), (1.40, -2.28, 1.02), (1.34, yf - 0.04, 1.34), (0.36, yf - 0.05, 1.42), 0.10, graine + 140, (7, 4))
        for q, z in ((0.36, 1.14), (1.38, 1.06)):
            _perche(F, n, [(q, -2.26, -0.30), (q + 0.01, -2.27, z)], 0.026, graine + 141 + int(q))
        _cousue(F, n, "raye_bleu", grille, 0.30, 0.55, 0.26, 0.4, graine + 143, 0.2)
        # Dessous, une paillasse roulée, un panier percé, une écuelle ; de l'autre côté, un fagot.
        T = Forme()
        _empile(T, n, "chaume", [(0, 0, 0, 0.13, 0.12), (0, 0, 0.34, 0.15, 0.14), (0, 0, 0.72, 0.13, 0.12)], (11, 7, 5), graine + 144, 0.6, bosse=0.05, fermes=(True, True))
        F.ajouter(T.tourner(math.pi / 2, "y"), (0.50, -1.98, 0.11))
        panier(F, n, graine + 145, (1.0, -2.10, -0.02), 0.15, 0.15, None, anse=False)
        _pot(F, n, (0.62, -2.16, 0.0), 0.08, 0.05, "ecuelle", graine + 146)
        for k in range(9 if n == 0 else 4):
            t, q = 2.4 * k, 0.034 * math.sqrt(k)
            _tube(F, [(-1.30 + tirage.uniform(-0.05, 0.05), -1.86 + q * math.cos(t), 0.10 + q * math.sin(t)), (-0.58 + tirage.uniform(-0.05, 0.05), -1.90 + q * math.cos(t), 0.10 + q * math.sin(t))], [0.018, 0.013], 5 if n == 0 else 3, "rondins", graine=graine + 150 + k, couche_bout="bois_clair")


def tente(F, n, graine):
    """La tente d'un pèlerin ou d'un sans-toit : une toile cent fois rapiécée sur une faîtière, ses pans piqués au sol, de la paille,
    une couverture, un baluchon."""
    y0, y1, zf, xb = -0.96, 0.96, 1.62, 1.04
    for y in (y0 + 0.06, y1 - 0.05):
        _perche(F, n, [(0.02, y, -0.30), (-0.015, y, 0.8), (0, y, zf + 0.14)] if n == 0 else [(0, y, -0.30), (0, y, zf + 0.14)], 0.034, graine + int(y * 5))
    _perche(F, n, _courbee((0, y0 - 0.06, zf - 0.01), (0, y1 + 0.06, zf - 0.03), graine + 5), 0.028, graine + 6, bout=0.9)
    tirage = random.Random(graine + 7)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)

    def pan(s):
        def f(u, v):
            y = y0 + (y1 - y0) * (u if s < 0 else 1 - u) if s > 0 else y1 + (y0 - y1) * u
            x = xb * (1 - v) + 0.012
            z = zf * v + 0.028 - 0.16 * math.sin(math.pi * v) * 0.9 - 0.05 * math.sin(math.pi * u) * v
            plis_ = 0.03 * math.sin(14 * u + p1 + 3 * v) * (1 - v) * (n < 2)
            feston = 0.06 * abs(math.sin(2.5 * math.pi * u)) * (1 - v) ** 3 * (n < 2)
            return v3(s * (x + plis_), y, max(-0.05, z + feston - 0.02))
        return f
    for s in (-1, 1):
        # Vu du dehors, u va vers la droite : le pan de gauche se lit du fond vers l'avant.
        f = pan(s)
        if s > 0:
            f = lambda u, v, h=pan(1): h(1 - u, v)
        grille = _peau(F, n, "toile" if s < 0 else "haillon", f, (10, 5, 1)[n], (7, 4, 2)[n], None, graine + 10 + s, 0.55, plis=lambda u, v: math.sin(14 * u + p1 + 3 * v))
        if n < 2:
            for k, (u, v, du, dv, nom) in enumerate(((0.26, 0.55, 0.20, 0.20, "haillon"), (0.68, 0.32, 0.16, 0.18, "drap_brun"), (0.55, 0.76, 0.13, 0.13, "raye_ocre")) if s < 0 else ((0.60, 0.50, 0.2, 0.2, "ecru"), (0.25, 0.30, 0.16, 0.16, "drap_vert"))):
                _cousue(F, n, nom, grille, u, v, du, dv, graine + 12 + k, 0.25 * (k - 1))
            for u in (0.03, 0.40, 0.80, 0.97):  # les piquets et leurs boucles
                p = f(u, 0.0)
                _tube(F, [p + (s * 0.05, 0, -0.16), p + (s * 0.02, 0, 0.07)], [0.012, 0.015], 5 if n == 0 else 3, "bois_clair", graine=graine + 20)
    # Le fond, fermé ; devant, un rabat relevé.
    _peau(F, n, "toile", lambda u, v: v3((1 - 2 * u) * xb * (1 - v) * 0.98, y1 - 0.02 - 0.05 * math.sin(math.pi * v) * math.sin(math.pi * u), 0.01 + (zf - 0.02) * v - 0.11 * math.sin(math.pi * v) * abs(2 * u - 1)), (5, 3, 1)[n], (5, 3, 1)[n], None, graine + 30, 0.4)
    _peau(F, n, "toile", lambda u, v: v3(-xb * (1 - v) * (1 - 0.42 * u) + 0.0, y0 + 0.03 - 0.10 * u * (1 - v) - 0.03 * math.sin(9 * u), 0.01 + (zf - 0.03) * v - 0.12 * math.sin(math.pi * v) * (1 - u)), (4, 2, 1)[n], (6, 3, 1)[n], None, graine + 31, 0.5, plis=lambda u, v: math.sin(9 * u))
    if n < 2:
        _empile(F, n, "chaume", [(0.05, 0.05, -0.05, 0.62, 0.78), (0.05, 0.05, 0.06, 0.50, 0.68), (0.05, 0.05, 0.10, 0.12, 0.2)], (15, 8, 5), graine + 40, 0.7, bosse=0.07)
        _peau(F, n, "drap_brun", lambda u, v: v3(-0.24 + 0.62 * u, -0.46 + 0.86 * v, 0.13 + 0.05 * math.sin(math.pi * u) + 0.015 * math.sin(11 * v + 6 * u)), (6, 3, 1)[n], (7, 3, 1)[n], None, graine + 41, 0.6, dessous=False)
        _ballot(T := Forme(), n, graine + 42, 0.36, 0.28, 0.24, "raye_bleu", 1, 0.6, 0.8, 4)
        F.ajouter(T.tourner(0.4), (0.12, 0.62, 0.08))
        _pot(F, n, (0.60, -0.72, 0.0), 0.075, 0.20, "cruche", graine + 43)
        _perche(F, n, [(-0.30, -0.93, -0.02), (-0.14, -0.90, 1.30)], 0.016, graine + 44, "bois_clair")  # le bourdon
        boule(F, (-0.137, -0.90, 1.33), (0.03, 0.03, 0.035), n, "pain", graine)


def feu_de_camp(F, n, graine):
    """Un foyer à même la rue : un rond de pierres, des bûches noircies en étoile, un trépied, sa crémaillère et la marmite. Le jeu y
    pose la flamme, au centre."""
    tirage = random.Random(graine)
    pierres = 10 if n < 2 else 5
    for k in range(pierres):
        t = 2 * math.pi * k / pierres + tirage.uniform(-0.1, 0.1)
        c = tirage.uniform(0.075, 0.115) * (1 if n < 2 else 1.5)
        P = Forme()
        g.bloc(P, -c * 1.15, c * 1.15, -c * 0.8, c * 0.8, -0.30, c * tirage.uniform(0.9, 1.35), n, graine + k, couche="moellons", faces="agdhf", biseau=0.032, jeu=0.022)
        F.ajouter(P.tourner(t + math.pi / 2 + tirage.uniform(-0.3, 0.3)), (0.40 * math.cos(t), 0.40 * math.sin(t), 0))
    _empile(F, n, "charbon", [(0, 0, -0.30, 0.36, 0.36), (0, 0, 0.02, 0.30, 0.30), (0, 0, 0.05, 0.10, 0.10)], (14, 8, 5), graine + 20, 0.9, bosse=0.06)
    for k in range(5 if n < 2 else 2):
        t = 2 * math.pi * k / 5 + 0.3
        a, b = v3(0.36 * math.cos(t), 0.36 * math.sin(t), 0.05), v3(0.03 * math.cos(t), 0.03 * math.sin(t), 0.13)
        _tube(F, [a, b], [0.042, 0.030], 7 if n == 0 else 4, "rondins", graine=graine + 25 + k, couche_bout="bois_clair")
        if n < 2:  # le bout qui a brûlé
            debut = len(F.faces)
            g.tube(F, [a * 0.55 + b * 0.45, b * 1.02], [0.041, 0.033], 7 if n == 0 else 4, "couleurs", graine=graine + 30 + k, variation=0.2)
            for f in range(debut, len(F.faces)):
                F.uvs[f] = [case("charbon", 0.3 + 0.07 * c, 0.4 + 0.05 * k) for c in range(len(F.faces[f]))]
    tete = v3(0, 0, 1.52)
    for k in range(3):
        t = 2 * math.pi * k / 3 + 0.85
        d = v3(math.cos(t), math.sin(t), 0)
        pied = d * 0.585 + (0, 0, -0.30)
        _perche(F, n, [pied, d * 0.28 + (0, 0, 0.76), tete - d * 0.055 + (0, 0, 0.07)] if n == 0 else [pied, tete - d * 0.055 + (0, 0, 0.07)], 0.026, graine + 40 + k)
    if n < 2:
        _ligature(F, tete - (0, 0, 0.02), 0.055, graine + 44)
        _tube(F, [tete - (0, 0, 0.05), (0, 0, 0.92)], [0.007, 0.007], 4, "fer", bouts=(False, False))
        g.tube(F, [(0.155 * math.cos(q), 0, 0.72 + 0.20 * math.sin(q)) for q in (math.pi * i / 8 for i in range(9))], [0.008] * 9, 4, "fer", bouts=(False, False))
    _empile(F, n, "fer", [(0, 0, 0.45, 0.06, 0.06), (0, 0, 0.50, 0.14, 0.14), (0, 0, 0.60, 0.175, 0.175), (0, 0, 0.69, 0.155, 0.155), (0, 0, 0.73, 0.165, 0.165), (0, 0, 0.725, 0.145, 0.145), (0, 0, 0.695, 0.14, 0.14)] if n < 2 else [(0, 0, 0.45, 0.07, 0.07), (0, 0, 0.60, 0.18, 0.18), (0, 0, 0.73, 0.16, 0.16)], (14, 8, 5), graine + 45, 0.5, fermes=(True, True), dessus="drap_brun")
    if n < 2:
        for k in range(4):
            boule(F, (0.07 * math.cos(2.1 * k), 0.07 * math.sin(2.1 * k), 0.70), (0.022, 0.022, 0.016), 2, ("navet", "oignon", "chou", "fromage")[k], graine + 46 + k)
        _tube(F, [(0.02, 0.03, 0.64), (0.13, 0.10, 0.98)], [0.010, 0.012], 5 if n == 0 else 3, "bois_clair", graine=graine + 50)


def tas_d_ordures(F, n, graine):
    """Un tas d'ordures au coin d'une ruelle : du fumier, des fanes et des trognons, des tessons, des os, des loques, un panier crevé,
    l'arête d'un poisson."""
    tirage = random.Random(graine)
    _empile(F, n, "fumier", [(0, 0, -0.30, 0.80, 0.64), (0, 0, 0.0, 0.73, 0.57), (0.03, 0.02, 0.17, 0.56, 0.43), (0.0, 0.0, 0.33, 0.31, 0.25), (-0.02, 0.01, 0.43, 0.06, 0.05)], (24, 8, 6), graine, 0.35, bosse=0.09, doux=True, rugueux=0.028, replis=4 if n < 2 else 2)

    sur = _relief(F)
    if n == 2:
        return
    # Le menu : épluchures, tessons, coquilles d'œuf, cendres, semés en traînées par sortes.
    sortes = ("chou", "terre_cuite", "ecru", "navet", "charbon", "pomme", "oignon")
    for k in range(64 if n == 0 else 9):
        nom = sortes[k % len(sortes)]
        t = 2 * math.pi * (sortes.index(nom) / len(sortes)) + tirage.gauss(0, 0.75)
        q = 0.25 + 0.80 * math.sqrt(tirage.random())
        s = tirage.uniform(0.012, 0.026) * (1 if n == 0 else 2.2)
        _caillou(F, sur(0.70 * q * math.cos(t), 0.55 * q * math.sin(t), s * 0.3), s, nom, graine + 5 + k, 0.4, tirage.uniform(1.0, 2.2))
    for k in range(9 if n == 0 else 3):  # les feuilles de chou gâtées, en coupe
        t, q = tirage.uniform(2.6, 5.6), tirage.uniform(0.5, 1.02)
        c, a, s = sur(0.70 * q * math.cos(t), 0.55 * q * math.sin(t), 0.012), tirage.uniform(0, 6.3), tirage.uniform(0.06, 0.10)
        d, e = v3(math.cos(a), math.sin(a), 0) * s, v3(-math.sin(a), math.cos(a), 0) * s * 0.72
        _peau(F, 0, "chou" if k % 3 else "feuille_vigne", lambda u, v: c + e * (2 * u - 1) * (1 - 0.55 * abs(2 * v - 1) ** 2) + d * (2 * v - 1) + (0, 0, 0.45 * s * ((2 * u - 1) ** 2 + 0.7 * (2 * v - 1) ** 2)), (3, 2)[n], (3, 2)[n], None, graine + 200 + k, tirage.uniform(0.35, 1.0))
    # Une jarre cassée en deux.
    T = Forme()
    k = 11 if n == 0 else 6
    profil = ((0.085, 0.0), (0.135, 0.06), (0.150, 0.13), (0.125, 0.22), (0.085, 0.27)) if n == 0 else ((0.085, 0.0), (0.150, 0.13), (0.09, 0.27))
    for i in range(k - 4):
        a, b = 2 * math.pi * i / k, 2 * math.pi * (i + 1) / k
        for q, ((r0, z0), (r1, z1)) in enumerate(zip(profil, profil[1:])):
            if q == len(profil) - 2 and i % 3 == 1:
                continue  # l'ébréchure
            quatre = [(r0 * math.cos(a), r0 * math.sin(a), z0), (r0 * math.cos(b), r0 * math.sin(b), z0), (r1 * math.cos(b), r1 * math.sin(b), z1), (r1 * math.cos(a), r1 * math.sin(a), z1)]
            uv = [case("terre_cuite", i / k, z0 * 3.5), case("terre_cuite", (i + 1) / k, z0 * 3.5), case("terre_cuite", (i + 1) / k, z1 * 3.5), case("terre_cuite", i / k, z1 * 3.5)]
            T.plaque(quatre, "couleurs", uv, 0.6)
            T.plaque([v3(*p) * (0.93, 0.93, 1) for p in quatre[::-1]], "couleurs", uv[::-1], 0.3)
    fond = [(0.085 * math.cos(2 * math.pi * i / k), 0.085 * math.sin(2 * math.pi * i / k), 0.004) for i in range(k)]
    for s in (1, -1):
        T.plaque(fond[::s], "couleurs", [case("terre_cuite", 0.5 + 4 * x, 0.3 + 3 * y) for x, y, _ in fond[::s]], 0.4)
    F.ajouter(T.tourner(-0.9).tourner(1.25, "x").tourner(0.5), sur(0.46, -0.30, 0.02))
    # Un panier crevé, couché.
    P = Forme()
    panier(P, n, graine + 70, (0, 0, 0), 0.15, 0.17, None, anse=False)
    F.ajouter(P.tourner(1.75, "x").tourner(-0.7), sur(-0.40, -0.20, 0.10))
    # Des loques, qui épousent le tas.
    for k, (x, y, l, w, nom, cap) in enumerate(((0.02, -0.34, 0.44, 0.26, "haillon", 0.35), (0.40, 0.16, 0.36, 0.22, "drap_brun", 1.4), (-0.48, 0.18, 0.32, 0.22, "raye_bleu", -0.5))):
        def loque(u, v, x=x, y=y, l=l, w=w, cap=cap):
            a, b = (u - 0.5) * l * (1 + 0.12 * math.sin(7 * v)), (v - 0.5) * w * (1 + 0.15 * math.sin(6 * u + 1))
            return sur(x + a * math.cos(cap) - b * math.sin(cap), y + a * math.sin(cap) + b * math.cos(cap), 0.022 + 0.022 * abs(math.sin(13 * u + 6 * v)) - 0.02 * (max(abs(2 * u - 1), abs(2 * v - 1)) > 0.99))
        _peau(F, n, nom, loque, (8, 3, 1)[n], (5, 2, 1)[n], None, graine + 75 + k, 0.45, dessous=False, plis=lambda u, v: 1.4 * abs(math.sin(13 * u + 6 * v)) - 0.6)
    for k, (x, y, cap) in enumerate(((-0.16, -0.46, 0.4), (0.26, -0.14, 2.3), (-0.12, -0.06, 1.2), (-0.62, -0.26, 2.0))[:4 if n == 0 else 2]):  # des os
        d = v3(math.cos(cap), math.sin(cap), 0.0) * 0.085
        a, b = sur(x - d[0], y - d[1], 0.018), sur(x + d[0], y + d[1], 0.018)
        for bout, s in ((a, -1), (b, 1)):
            for e in (-1, 1):
                boule(F, tuple(bout + d * 0.10 * s + v3(-d[1], d[0], 0) * 0.16 * e), 0.016, 2, "ecru", graine + 80 + k)
        _os(F, n, a, b, 0.010, graine + 85 + k)
    if n == 0:  # l'arête d'un poisson, couchée sur la pente, sa tête et sa queue encore aux bouts
        fil = lambda s: sur(0.16 + 0.34 * s, -0.10 + 0.05 * s, 0.026)  # s de 0, la queue, à 1, la tête
        for q in range(6):
            _os(F, 1, fil(0.14 + 0.13 * q), fil(0.27 + 0.13 * q), 0.0075, graine)
        for q in range(8):
            s = 0.24 + 0.085 * q
            for cote in (-1, 1):
                p, w = fil(s), 0.030 + 0.034 * s
                _os(F, 1, p, sur(p[0] - 0.024, p[1] + cote * w, 0.018), 0.0042, graine)
        a, b, d = fil(0.90), fil(1.06), fil(0.14)
        boule(F, tuple((a + b) / 2), (0.040, 0.027, 0.020), 1, "poisson", graine + 90)
        for cote in (-1, 1):
            F.plaque([d, sur(d[0] - 0.070, d[1] + cote * 0.052, 0.024), sur(d[0] - 0.040, d[1], 0.026)][::-cote], "couleurs", [case("poisson", x, 0.3) for x in (0.3, 0.5, 0.7)], 0.8)


def _os(F, n, a, b, r, graine):
    """Un os nu, blanchi."""
    debut = len(F.faces)
    g.tube(F, [a, b], [r, r], 5 if n == 0 and r > 0.004 else 3, "couleurs", graine=graine, bouts=(False, False), variation=0.95)
    for f in range(debut, len(F.faces)):
        F.uvs[f] = [case("ecru", 0.2 + 0.1 * c, 0.5 + 0.05 * (c > 1)) for c in range(len(F.faces[f]))]


def charrette_cassee(F, n, graine):
    """Une charrette abandonnée : l'essieu a cédé, un coin de la caisse est à terre, une roue gît à côté, un brancard est rompu, le bois
    a servi au feu."""
    from kit import roue
    tirage = random.Random(graine)
    T = Forme()
    zb, l, demi = 0.82, 2.3, 0.62
    lames = 5 if n < 2 else 1
    for k in range(lames):
        if n < 2 and k == 3:
            continue  # cette planche a brûlé un soir d'hiver
        larg = 2 * demi / lames
        x = -demi + larg * (k + 0.5)
        _lame(T, n, (x, -l / 2 + (0.62 if k == 1 and n < 2 else 0), zb), (x + 0.01, l / 2 - (0.30 if k == 4 else 0), zb), larg - 0.012, 0.035, graine + k)
    for s, bout in ((-1, -l / 2 - 1.5), (1, -l / 2 - 0.38)):
        _poutre(T, (s * (demi - 0.08), l / 2 + 0.05, zb - 0.07), (s * (demi - 0.12), bout, zb - 0.12), 0.09, 0.09, n, graine + 11 + s, dehors=(0, 0, 1), dos=True, biseau=0.02)
        if n < 2:
            for k in range(4):
                if s > 0 and k == 0:
                    continue
                y = -l / 2 + 0.12 + k * (l - 0.24) / 3
                _poutre(T, (s * demi, y, zb), (s * (demi + 0.09), y, zb + (0.74 if (k + s) % 3 else 0.42)), 0.055, 0.045, n, graine + 30 + k + s, dehors=(s, 0, 0), dos=True)
    for s, z, y0, y1 in ((-1, 0.20, -l / 2, l / 2), (-1, 0.42, -0.40, l / 2), (1, 0.20, -0.30, l / 2)) if n < 2 else ((-1, 0.25, -l / 2, l / 2), (1, 0.18, -0.3, l / 2)):
        _lame(T, n, (s * (demi + 0.02 + z * 0.12), y0, zb + z), (s * (demi + 0.02 + z * 0.12), y1, zb + z - 0.02), 0.1, 0.028, graine + 20 + s + int(z * 20), (s, 0, 0))
    _poutre(T, (-demi - 0.30, 0.1, 0.62), (demi - 0.10, 0.1, 0.62), 0.09, 0.09, n, graine + 5, dehors=(0, 0, 1), dos=True)
    if n < 2:  # l'éclat de l'essieu rompu
        for q in range(3):
            _poutre(T, (demi - 0.12, 0.07 + 0.03 * q, 0.62), (demi + 0.02 + 0.03 * q, 0.07 + 0.03 * q, 0.625), 0.022, 0.03, 1, graine + 6 + q, dehors=(0, 0, 1), dos=True, couche="bois_clair")
        roue(T, (-demi - 0.24, 0.1, 0.62), 0.62, n, graine + 59)
    else:
        _roue_de_loin(T, (-demi - 0.24, 0.1, 0.62), 0.62, graine + 59)
    # La caisse bascule du côté sans roue, puis du nez.
    T.tourner(math.radians(23), "y", (-demi - 0.24, 0.1, 0.0)).tourner(math.radians(5), "x", (0, 0.1, 0.62))
    F.ajouter(T, (0, 0, 0.0))
    # La roue tombée, à plat, deux rais en moins ; des éclats, une touffe d'herbe.
    R = Forme()
    if n < 2:
        roue(R, (0, 0, 0), 0.62, n, graine + 61, 7)
    else:
        _roue_de_loin(R, (0, 0, 0), 0.62, graine + 61)
    F.ajouter(R.tourner(math.radians(82), "y").tourner(0.4), (1.02, -0.92, 0.13))
    if n < 2:
        for k in range(4):
            x, y, a = tirage.uniform(0.3, 1.3), tirage.uniform(0.6, 1.4), tirage.uniform(0, 3)
            _lame(F, 1, (x, y, 0.015), (x + 0.42 * math.cos(a), y + 0.42 * math.sin(a), 0.03), 0.10, 0.026, graine + 70 + k)
        for k, (x, y) in enumerate(((1.20, -0.86), (0.90, -0.70), (1.06, -1.12), (0.72, -1.16), (-0.95, 0.42), (0.60, 0.92))):
            _herbe(F, n, (x, y, -0.03), 0.13, 0.30 if k < 4 else 0.22, graine + 80 + k, "feuille_vigne" if k % 2 else "feuille")


# ---------- La pierre usée, le bois peint, les statues ----------

def _pierre_usee(F, n, x0, x1, y0, y1, z0, z1, graine, creux=0.02, couche="pierre_taille", variation=None, vers=-1):
    """Une pierre taillée d'équerre que les pas ont usée : son dessus se creuse, plus près du bord foulé (`vers` -1 : devant, 0 : au
    milieu) ; ses arêtes sont rondes, ébréchées par places. On n'en voit pas le dessous."""
    if n:
        g.bloc(F, x0, x1, y0, y1, z0, z1, n, graine, couche=couche, faces="agdhf", variation=variation)
        return
    tirage = random.Random(graine)
    v, du, dv, b = tirage.random() if variation is None else variation, tirage.uniform(0, 2), tirage.uniform(0, 2), 0.024
    nx, ny = max(2, round((x1 - x0) / 0.13)), max(2, round((y1 - y0) / 0.13))

    def dessus(i, j):
        u, w = i / nx, j / ny
        foule = math.exp(-((u - 0.5) / 0.32) ** 2) * (1.0 if vers == 0 else (1 - 0.75 * w if vers < 0 else 0.25 + 0.75 * w))
        return v3(x0 + b + (x1 - x0 - 2 * b) * u, y0 + b + (y1 - y0 - 2 * b) * w, z1 - creux * foule + tirage.uniform(-0.003, 0.003))
    grille = [[F.sommet(dessus(i, j)) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            ids = (grille[j][i], grille[j][i + 1], grille[j + 1][i + 1], grille[j + 1][i])
            F.face(ids, couche, [(F.points[q][0] + du, F.points[q][1] + dv) for q in ids], v, 0.25, True)
    # Le tour, dans le sens direct vu d'en haut : une arête ronde, puis la face éclatée au marteau, jusque sous le sol.
    tour = [(0, i, v3(0, -1, 0)) for i in range(nx)] + [(j, nx, v3(1, 0, 0)) for j in range(ny)] + [(ny, i, v3(0, 1, 0)) for i in range(nx, 0, -1)] + [(j, 0, v3(-1, 0, 0)) for j in range(ny, 0, -1)]
    haut = [grille[j][i] for j, i, _ in tour]
    m = len(tour)
    dehors = [tour[q][2] if tour[q][2] @ tour[q - 1][2] > 0.5 else g.unitaire(tour[q][2] + tour[q - 1][2]) * 1.35 for q in range(m)]
    anneaux = [haut]
    ebreche = [tirage.random() < 0.17 for _ in range(m)]
    for part, recul, bouge in ((0.0, 0.0, 0.004), (0.45, -0.002, 0.007), (1.0, 0.0, 0.004)):
        rond = []
        for q in range(m):
            p = F.points[haut[q]]
            z = (z1 - b) * (1 - part) + z0 * part
            d = dehors[q] * (b + recul + tirage.uniform(-bouge, bouge))
            if part == 0.0:
                z += min(0.0, p[2] - z1) * 0.8
                if ebreche[q]:
                    d, z = d - dehors[q] * tirage.uniform(0.012, 0.034), z - tirage.uniform(0.014, 0.045)
            rond.append(F.sommet((p[0] + d[0], p[1] + d[1], z)))
        anneaux.append(rond)
    longs = [0.0]
    for q in range(m):
        longs.append(longs[-1] + float(np.linalg.norm(F.points[haut[(q + 1) % m]] - F.points[haut[q]])))
    for k, (a, c) in enumerate(zip(anneaux, anneaux[1:])):
        for q in range(m):
            s = (q + 1) % m
            F.face((c[q], c[s], a[s], a[q]), couche, ((longs[q] + du, F.points[c[q]][2] + dv), (longs[q + 1] + du, F.points[c[s]][2] + dv), (longs[q + 1] + du, F.points[a[s]][2] + dv), (longs[q] + du, F.points[a[q]][2] + dv)), v, 0.85 if k == 0 else 0.12, True)


def _anneau_de_fer(F, n, ou, r, dehors=(0, -1, 0)):
    """Un anneau pendu à son piton, scellé dans ce qui est derrière lui."""
    o, d = v3(*ou), g.unitaire(v3(*dehors))
    e = np.cross(v3(0, 0, 1), d)
    k = 12 if n == 0 else 6
    _tube(F, [o - d * 0.03, o + d * 0.035], [0.013, 0.013], 5 if n == 0 else 3, "fer")
    c = o + d * 0.03 - (0, 0, r * 0.92)
    _tube(F, [c + (e * math.cos(t) + v3(0, 0, 1) * math.sin(t)) * r + d * (0.012 * math.sin(t)) for t in (2 * math.pi * q / k for q in range(k + 1))], [0.0085] * (k + 1), 5 if n == 0 else 3, "fer", bouts=(False, False))


def _boite(F, x0, x1, y0, y1, z0, z1, nom, teinte=0.6, faces="agdhbf", entiere="", usure=0.15):
    """Un pavé peint d'une case de la planche. `entiere` nomme les faces qui portent la case entière : des armes sur un panneau."""
    x, y, z = (x0, x1), (y0, y1), (z0, z1)
    tour = {"a": ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), "f": ((1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)), "g": ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)),
            "d": ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)), "h": ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), "b": ((0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0))}
    for quoi in faces:
        p = [v3(x[i], y[j], z[k]) for i, j, k in tour[quoi]]
        l, h = (1.0, 1.0) if quoi in entiere else (min(0.9, float(np.linalg.norm(p[1] - p[0]))), min(0.9, float(np.linalg.norm(p[3] - p[0]))))
        o = 0.0 if quoi in entiere else 0.05
        F.plaque(p, "couleurs", [case(nom, o + a * l, o + b * h) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))], teinte * (1.0 if quoi in "ah" else 0.85), usure)


def _tige(F, n, nom, points, rayons, cotes=(6, 4, 3), teinte=0.7, bouts=(False, False)):
    """Un tube peint d'une seule couleur de la planche : un jonc doré, une hampe, un cierge."""
    debut = len(F.faces)
    _tube(F, points, rayons, cotes[n], "couleurs", variation=teinte, bouts=bouts)
    for f in range(debut, len(F.faces)):
        F.uvs[f] = [case(nom, 0.3 + 0.08 * (c % 3), 0.35 + 0.08 * c) for c in range(len(F.faces[f]))]


def _cierge(F, n, ou, h, graine, r=0.013):
    """Un cierge entamé, penché d'un rien, sa coulure de cire au pied."""
    x, y, z = ou
    tirage = random.Random(graine)
    dx, dy = tirage.uniform(-0.03, 0.03) * h, tirage.uniform(-0.03, 0.03) * h
    if n == 0:
        _empile(F, 0, "ecru", [(x, y, z, r * 2.0, r * 1.9), (x, y, z + 0.008, r * 1.2, r * 1.2)], (7, 5, 4), graine, 0.95)
    _tige(F, n, "ecru", [(x, y, z), (x + dx, y + dy, z + h)], [r, r * 0.9], teinte=1.0, bouts=(False, True))
    if n == 0:
        _tige(F, 0, "charbon", [(x + dx, y + dy, z + h), (x + dx * 1.1 + 0.003, y + dy, z + h + 0.016)], [0.0025, 0.0015], (3, 3, 3), 0.2)


def _bouquet(F, n, ou, r, graine, pot=None):
    """Des fleurs coupées en gerbe, dans une cruche si `pot` donne sa hauteur."""
    x, y, z = ou
    if pot:
        _pot(F, n, ou, pot * 0.42, pot, "cruche", graine, anse=False)
        z += pot * 0.92
    if n == 2:
        return
    tirage = random.Random(graine + 1)
    _empile(F, max(n, 1), "feuille_vigne", [(x, y, z, r * 0.25, r * 0.25), (x, y, z + r * 0.8, r * 0.8, r * 0.75), (x, y, z + r * 1.15, r * 0.2, r * 0.2)], (9, 6, 4), graine + 2, 0.4, bosse=0.12)
    for k in range(13 if n == 0 else 4):
        t, q = 2.4 * k, math.sqrt((k + 0.5) / 13) if n == 0 else 0.6
        c = v3(x + r * q * math.cos(t), y + r * q * math.sin(t), z + r * (1.25 - 0.55 * q * q) + tirage.uniform(-0.01, 0.015))
        s, nom = r * tirage.uniform(0.16, 0.24) * (1 + 1.2 * n), ("garance", "plume_blanche", "gaude", "guede")[k % 4]
        p = [c + (s * math.cos(a), s * math.sin(a), 0.35 * s * (i % 2)) for i, a in enumerate(2 * math.pi * i / 6 + t for i in range(6))]
        F.plaque(p, "couleurs", [case(nom, 0.4 + 0.1 * math.cos(i), 0.5 + 0.1 * math.sin(i)) for i in range(6)], tirage.uniform(0.7, 1.0))


def _vierge(F, n, ou, h, graine, manteau="guede", robe="garance"):
    """Une Vierge à l'Enfant de bois peint : hanchée, la robe à plis, le manteau qui part du voile, la couronne, l'Enfant sur le bras."""
    T = Forme()
    hanche = lambda z: 0.030 * math.sin(math.pi * min(1.0, max(0.0, z)) * 1.35)
    ligne = [(0.0, 0.150, 0.120), (0.03, 0.162, 0.128), (0.26, 0.134, 0.108), (0.50, 0.112, 0.090), (0.60, 0.094, 0.076), (0.71, 0.112, 0.080), (0.80, 0.112, 0.064), (0.838, 0.044, 0.042), (0.865, 0.034, 0.034)]
    if n == 2:
        _empile(T, 2, manteau, [(0, 0, 0, 0.17, 0.14), (0, 0, 0.62, 0.13, 0.11), (0, 0, 0.99, 0.05, 0.05)], (6, 6, 5), graine, 0.6)
        boule(T, (0, -0.030, 0.915), (0.05, 0.05, 0.065), 2, "ecru", graine)
        T.plaque([(-0.07, -0.150, 0.02), (0.07, -0.150, 0.02), (0.045, -0.125, 0.62), (-0.045, -0.125, 0.62)], "couleurs", [case(robe, *q) for q in ((0.3, 0.1), (0.6, 0.1), (0.6, 0.8), (0.3, 0.8))], 0.55)
    else:
        _empile(T, n, robe, [(hanche(z), 0, z, a, b) for z, a, b in ligne], (16, 8, 5), graine, 0.55, cote=0.75, doux=True)
        nu, nv = (14, 10) if n == 0 else (7, 4)
        p1 = random.Random(graine).uniform(0, 6.3)

        def pan(u, v):
            z = 0.075 + 0.925 * v
            a = (0.5 + 0.5 * (2 * u - 1) * (0.80 + 0.10 * math.sin(3 * z))) * 2 * math.pi - math.pi / 2  # il s'ouvre devant
            large = float(np.interp(z, (0.07, 0.35, 0.60, 0.78, 0.84, 0.90, 0.95, 1.0), (0.196, 0.172, 0.158, 0.146, 0.094, 0.070, 0.062, 0.018)))
            pli = 0.010 * math.sin(26 * u + p1 + 3 * z) * max(0.0, 0.8 - z) if n == 0 else 0.0
            recul = 0.012 if z > 0.82 else 0.0
            return v3(hanche(z) + (large + pli) * math.cos(a), recul + (large * 0.86 + pli) * math.sin(a), z)
        _peau(T, n, manteau, pan, nu, nv, None, graine + 1, 0.62, plis=lambda u, v: math.sin(26 * u + p1 + 2.8 * v) * (v < 0.8))
        x = hanche(0.91)
        boule(T, (x, -0.012, 0.912), (0.041, 0.045, 0.054), n, "ecru", graine + 2)
        for k in range(8 if n == 0 else 0):  # les fleurons de la couronne
            t = 2 * math.pi * k / 8
            c, s = math.cos(t), math.sin(t)
            for e in (1, -1):
                pointe = [v3(x + 0.056 * c + 0.016 * s, 0.056 * s - 0.016 * c, 0.968), v3(x + 0.056 * c - 0.016 * s, 0.056 * s + 0.016 * c, 0.968), v3(x + 0.064 * c, 0.064 * s, 1.022)]
                T.plaque([p + v3(c, s, 0) * 0.002 * e for p in pointe][::e], "couleurs", [case("gaude", *q) for q in ((0.3, 0.3), (0.5, 0.3), (0.4, 0.6))][::e], 0.9)
        _empile(T, n, "gaude", [(x, 0, 0.945, 0.060, 0.060), (x, 0, 0.982, 0.062, 0.062), (x, 0, 0.982, 0.054, 0.054), (x, 0, 0.95, 0.050, 0.050)], (12, 7, 5), graine + 3, 0.95, 0.3, fermes=(False, False))
        # L'Enfant, assis sur le bras gauche ; la main droite tient une tige dorée.
        _empile(T, n, "gaude", [(0.112, -0.095, 0.60, 0.040, 0.036), (0.116, -0.100, 0.66, 0.046, 0.040), (0.108, -0.096, 0.74, 0.030, 0.026), (0.106, -0.096, 0.755, 0.014, 0.014)], (9, 5, 4), graine + 4, 0.95, doux=True)
        boule(T, (0.106, -0.102, 0.788), (0.028, 0.030, 0.034), max(1, n), "ecru", graine + 5)
        _tige(T, n, robe, [(0.135, -0.02, 0.76), (0.165, -0.07, 0.62), (0.095, -0.13, 0.595)], [0.034, 0.030, 0.020], (7, 4, 3), 0.55, (False, True))
        _tige(T, n, robe, [(-0.095, -0.02, 0.76), (-0.135, -0.06, 0.63), (-0.085, -0.135, 0.665)], [0.034, 0.030, 0.018], (7, 4, 3), 0.55, (False, True))
        if n == 0:
            boule(T, (-0.080, -0.146, 0.672), (0.016, 0.018, 0.018), 2, "ecru", graine + 6)
            _tige(T, 0, "gaude", [(-0.080, -0.150, 0.60), (-0.086, -0.152, 0.86)], [0.005, 0.004], (4, 3, 3), 0.95)
            boule(T, (-0.086, -0.152, 0.875), (0.022, 0.012, 0.026), 2, "gaude", graine + 7)
    T.points = [p * h for p in T.points]
    F.ajouter(T, ou)


# ---------- Les riches : l'hôtel, la rue droite ----------

def montoir(F, n, graine):
    """Le montoir d'un hôtel : trois pierres en escalier, creusées par les bottes, l'anneau où l'on noue la bride."""
    y = 0.25
    if n == 2:
        for k in range(3):
            g.bloc(F, -0.45 + 0.30 * k, 0.45, -y, y, -0.30 if k == 0 else 0.20 * k, 0.20 * (k + 1), 2, graine + k, faces="agdhf")
        return
    for k, (x0, z0, z1) in enumerate(((-0.45, -0.32, 0.20), (-0.145, 0.155, 0.405), (0.155, 0.360, 0.60))):
        e = 0.012 * k  # chaque pierre est en retrait d'un rien sur celle qui la porte
        _pierre_usee(F, n, x0, 0.45 - e, -y + e, y - e * 0.5, z0, z1, graine + 3 * k, 0.026, vers=0)
    _anneau_de_fer(F, n, (0.05, -y + 0.006, 0.335), 0.055)
    for k, (x, y_) in enumerate(((-0.47, -0.16), (-0.30, -0.28), (0.34, -0.28), (0.47, 0.10))):
        _herbe(F, n, (x, y_, -0.02), 0.07, 0.13, graine + 20 + k, "feuille_vigne", 7)


def banniere(F, n, graine, livree, frange):
    """Une bannière de confrérie au bout de sa potence de fer, en travers de la rue. (0, 0, 0) est le pied de la potence, au ras du
    mur ; l'étoffe pend du bras, à 40 cm au-dessus, et tombe de 2,2 m en deux pointes."""
    zt, chute, queue, y0, y1 = 0.40, 2.20, 0.36, -0.12, -0.92
    _poutre(F, (0, -0.012, -0.03), (0, -0.012, zt + 0.12), 0.055, 0.024, n, graine, couche="fer", dos=n > 0)
    _tube(F, [(0, 0.02, zt), (0, -0.5, zt + 0.006), (0, -1.0, zt)] if n < 2 else [(0, 0.0, zt), (0, -1.0, zt)], [0.016, 0.015, 0.012] if n < 2 else [0.018, 0.014], (7, 5, 3)[n], "fer")
    if n < 2:
        _tube(F, [(0, 0.0, 0.0), (0, -0.07, 0.03), (0, -0.16, 0.13), (0, -0.25, 0.28), (0, -0.40, zt - 0.02), (0, -0.52, zt - 0.005)], [0.011] * 6, 5 if n == 0 else 3, "fer", bouts=(False, False))
        boule(F, (0, -1.02, zt), 0.034, n, "gaude", graine)
    if n == 0:  # les volutes, dans l'angle
        for c, r, t0, s in ((v3(0, -0.10, zt - 0.10), 0.055, 0.0, 1), (v3(0, -0.105, 0.135), 0.036, 2.0, -1)):
            _tube(F, [c + v3(0, math.cos(t0 + s * t), math.sin(t0 + s * t)) * r * (1 - 0.10 * t) for t in (0.75 * q for q in range(11))], [0.007] * 11, 4, "fer", bouts=(True, True))
    tirage = random.Random(graine)
    p1, p2 = tirage.uniform(0, 6.3), tirage.uniform(0, 6.3)
    haut_ = zt - 0.045
    bas = lambda u: chute - 0.045 - queue * (1 - abs(2 * u - 1))
    onde = lambda u, z: math.sin(8.2 * u + p1 + 0.9 * z) + 0.55 * math.sin(17 * u + p2 - 1.3 * z)
    demi = 1.08  # une hauteur de case ; la bande oblique ne se répète pas sans coupure, sa case couvre toute la bannière
    entiere = livree == "livree_or"

    def panneau(u, z):
        """Le point de l'étoffe à `z` mètres sous sa couture, u du mur vers la rue."""
        t = z / (chute - 0.045)
        return v3(0.034 * onde(u, z) * (0.12 + t) ** 0.8 * (n < 2), y0 + (y1 - y0) * u, haut_ - z)
    souple = lambda z: 0.66 * (min(1.0, z / chute)) ** 1.25
    bandes = ((0.0, 0.05, frange), (0.05, 0.95, livree), (0.95, 1.0, frange)) if n == 0 else ((0.0, 1.0, livree),)
    for etage in (0, 1):
        for u0, u1, nom in bandes:
            fond = lambda u: demi if etage == 0 else bas(u)
            z = lambda u, v: etage * demi + (fond(u) - etage * demi) * (1 - v)
            u_ = lambda u: u0 + (u1 - u0) * u
            nu = ((1 if u1 - u0 < 0.1 else 8), 4, 2)[n]
            _peau(F, n, nom, lambda u, v: panneau(u_(u), z(u_(u), v)), nu, ((7, 3, 1) if etage == 0 else (6, 3, 1))[n], lambda u, v: souple(z(u_(u), v)), graine + 1, 0.82,
                  uv=lambda u, v: (u, 1 - z(u_(u), v) / (2 * demi) if entiere else 1 - (z(u_(u), v) - etage * demi) / demi), plis=lambda u, v: 0.65 * onde(u_(u), z(u_(u), v)))
    if n == 0:
        m = 36  # la frange, mèche après mèche
        _peau(F, 0, frange, lambda u, v: panneau(u, bas(u)) - v3(0, 0, (0.060 if round(u * m) % 2 else 0.022) * (1 - v)), m, 1, lambda u, v: souple(chute), graine + 2, 0.9)
        for q in range(6):  # les anneaux qui la portent
            y = y0 + (y1 - y0) * (0.03 + 0.94 * q / 5)
            _tube(F, [(0.024 * math.cos(t), y, zt - 0.012 + 0.036 * math.sin(t)) for t in (2 * math.pi * w / 7 for w in range(8))], [0.005] * 8, 3, "fer", bouts=(False, False))


def tenture(F, n, graine, livree, frange):
    """Une tenture de fête jetée sur l'appui d'une fenêtre : elle passe le rebord et tombe de 1,30 m devant le mur."""
    l, chute = 1.15, 1.30
    tirage = random.Random(graine)
    p1 = tirage.uniform(0, 6.3)
    tombee = [(-0.128, -chute * q) for q in ((1.0, 0.86, 0.72, 0.58, 0.44, 0.30, 0.16, 0.06) if n == 0 else (1.0, 0.66, 0.33, 0.05) if n == 1 else (0.965, 0.04))]
    chemin = tombee + ([(-0.112, 0.008), (-0.04, 0.015), (0.11, 0.012)] if n < 2 else [(-0.10, 0.012), (0.10, 0.012)])
    m, dents = len(chemin) - 1, 5
    arcs = [0.0]
    for a, b in zip(chemin, chemin[1:]):
        arcs.append(arcs[-1] + math.dist(a, b))
    onde = lambda u, z: math.sin(15 * u + p1 + 1.2 * z) + 0.5 * math.sin(29 * u - p1 - 2 * z)

    def f(u, v):
        y, z = chemin[round(v * m)]
        t = max(0.0, -z / chute)
        feston = 0.085 * (1 - abs(math.sin(math.pi * dents * u))) if v < 0.01 and n < 2 else 0.0
        return v3((u - 0.5) * (l - 0.03 * math.sin(math.pi * min(1.0, t * 1.3))), y - 0.016 * (1.5 + onde(u, z)) * t * (n < 2), z + feston)
    lieu = lambda u, v: (u, min(1.0, arcs[round(v * m)] / chute))
    souple = lambda u, v: 0.20 * max(0.0, -chemin[round(v * m)][1] / chute) ** 1.3
    _peau(F, n, livree, f, (20, 10, 1)[n], m, souple, graine, 0.85, uv=lieu, plis=lambda u, v: 0.65 * onde(u, chemin[round(v * m)][1]) * (v < 0.7))
    if n == 0:
        k = 40
        _peau(F, 0, frange, lambda u, v: f(u, 0.0) - v3(0, 0.001, (0.050 if round(u * k) % 2 else 0.018) * (1 - v)), k, 1, lambda u, v: 0.20, graine + 1, 0.9)
        # Un galon suit le feston, un autre borde les côtés.
        _peau(F, 0, frange, lambda u, v: f(u, 0.0) + v3(0, -0.006, 0.020 + 0.032 * v), 20, 1, lambda u, v: 0.19, graine + 2, 0.9, dessous=False)
        for s in (0, 1):
            _peau(F, 0, frange, lambda u, v: f(0.012 + 0.030 * u + 0.946 * s, v) + v3(0, -0.005, 0.004 if v > 0.75 else 0), 1, m, souple, graine + 3 + s, 0.9, dessous=False)


def barre_d_attache(F, n, graine):
    """La barre où l'on attache les chevaux devant l'auberge : polie par les longes, ses anneaux, un licol oublié, du crottin."""
    x, h = 0.98, 0.98
    for s in (-1, 1):
        _tube(F, [(s * x, 0, -0.32), (s * (x + 0.01), 0.005, 0.5), (s * x, 0, h + 0.10)] if n < 2 else [(s * x, 0, -0.30), (s * x, 0, h + 0.10)], [0.078, 0.072, 0.066] if n < 2 else [0.08, 0.07], (9, 6, 4)[n], "rondins", graine=graine + s, couche_bout="bois_clair")
        if n < 2:
            _perche(F, n, [(s * x, 0.36, -0.30), (s * x, 0.05, 0.70)], 0.042, graine + 4 + s)
    axe = [(-1.10, -0.012, h), (-0.45, -0.018, h - 0.012), (0.30, -0.010, h - 0.020), (1.10, -0.012, h + 0.012)]
    _tube(F, axe if n < 2 else [axe[0], axe[-1]], [0.052, 0.045, 0.045, 0.050] if n < 2 else [0.052, 0.05], (10, 6, 4)[n], "poutre", graine=graine + 8, couche_bout="bois_clair", usure=0.55)
    if n == 2:
        return
    for q, px in enumerate((-0.62, 0.02, 0.64)):
        _anneau_de_fer(F, n, (px, -0.050, h - 0.012), 0.050)
    # Le licol : deux tours sur la barre, un bout qui pend, la têtière au bout de la longe.
    px = 0.30
    m = 14 if n == 0 else 6
    _tube(F, [(px + 0.05 * q / m, -0.012 + 0.062 * math.cos(4 * math.pi * q / m), h - 0.018 + 0.062 * math.sin(4 * math.pi * q / m)) for q in range(m + 1)], [0.011] * (m + 1), 5 if n == 0 else 3, "toile", graine=graine + 11, bouts=(True, True), variation=0.25)
    longe = [(px + 0.02, -0.075, h - 0.03), (px + 0.03, -0.10, 0.62), (px + 0.06, -0.12, 0.34), (px + 0.14, -0.16, 0.05), (px + 0.28, -0.24, 0.015), (px + 0.36, -0.12, 0.012), (px + 0.24, -0.04, 0.012), (px + 0.12, -0.14, 0.022)]
    _tube(F, longe if n == 0 else longe[::2], [0.011] * len(longe if n == 0 else longe[::2]), 5 if n == 0 else 3, "toile", graine=graine + 12, variation=0.25)
    for q in range(2 if n == 0 else 1):  # la têtière de cuir
        c, r = v3(px + 0.10 + 0.06 * q, -0.17 - 0.03 * q, 0.022 + 0.008 * q), 0.10 - 0.025 * q
        _tige(F, n, "cuir", [c + v3(r * 1.25 * math.cos(t), r * math.sin(t), 0.010 * math.sin(2 * t)) for t in (2 * math.pi * w / 10 for w in range(11))], [0.010] * 11, (4, 3, 3), 0.4)
    tirage = random.Random(graine + 20)
    for k in range(9 if n == 0 else 3):  # le crottin, la paille foulée
        t = tirage.uniform(0, 6.3)
        boule(F, (-0.42 + 0.085 * math.cos(t) * math.sqrt(k / 4), -0.30 + 0.07 * math.sin(t) * math.sqrt(k / 4), 0.022 + 0.030 * (k < 3)), (0.030, 0.027, 0.024), max(1, n), "fumier", graine + 21 + k)
    for k, (px, py, r) in enumerate(((0.52, -0.33, 0.22), (-0.70, 0.12, 0.17))):
        _empile(F, n, "chaume", [(px, py, -0.10, r, r * 0.7), (px, py, 0.012, r * 0.8, r * 0.55), (px, py, 0.035, r * 0.25, r * 0.2)], (13, 7, 5), graine + 40 + k, 0.6, bosse=0.10, cote=1.4)


def litiere(F, n, graine):
    """La litière d'une dame, sur ses pieds, sans ses mules : deux longs brancards, une caisse à panneaux armoriés, des rideaux noués,
    un ciel voûté frangé d'or."""
    x, y, zp, zr, zt = 0.43, 0.70, 0.60, 1.03, 1.50
    for s in (-1, 1):
        _tube(F, [(s * 0.47, -1.30, 0.66), (s * 0.475, 0.0, zp - 0.005), (s * 0.47, 1.30, 0.66)] if n < 2 else [(s * 0.47, -1.30, 0.63), (s * 0.47, 1.30, 0.63)], [0.030, 0.040, 0.030] if n < 2 else [0.04, 0.04], (9, 6, 4)[n], "poutre", graine=graine + s, couche_bout="bois_clair")
    if n == 2:
        for s, quoi in ((-1, "g"), (1, "d")):  # trois panneaux armoriés de chaque côté, deux à chaque bout
            for k in range(3):
                _boite(F, min(s * x, 0), max(s * x, 0), -y + 2 * y * k / 3, -y + 2 * y * (k + 1) / 3, zp - 0.04, zr, "livree_azur", 0.8, quoi, quoi)
        for s, quoi in ((-1, "a"), (1, "f")):
            for k in range(2):
                _boite(F, -x + x * k, x * k, min(s * y, 0), max(s * y, 0), zp - 0.04, zr, "livree_azur", 0.8, quoi, quoi)
        _boite(F, -x - 0.035, x + 0.035, -y - 0.035, y + 0.035, zr, zr + 0.035, "gaude", 0.9, "agdhf")
        _boite(F, -x + 0.02, x - 0.02, -y + 0.02, y - 0.02, zr + 0.035, zt + 0.06, "garance", 0.7, "agdf")
    else:
        for k in range(4):  # le plancher, vu de dessous et par les rideaux
            _lame(F, n, (-x + 0.02 + (2 * x - 0.04) * (k + 0.5) / 4, -y, zp - 0.02), (-x + 0.02 + (2 * x - 0.04) * (k + 0.5) / 4, y, zp - 0.02), (2 * x - 0.04) / 4 - 0.006, 0.04, graine + 5 + k)
        # Les panneaux armoriés, entre des pilastres dorés.
        for s, quoi in ((-1, "g"), (1, "d")):
            for k in range(3):
                a = -y + 2 * y * k / 3
                _boite(F, min(s * x, s * (x - 0.025)), max(s * x, s * (x - 0.025)), a + 0.02, a + 2 * y / 3 - 0.02, zp, zr, "livree_azur", 0.85, "gd", quoi)
        for s, quoi in ((-1, "a"), (1, "f")):
            for k in range(2):
                a = -x + x * k
                _boite(F, a + 0.02, a + x - 0.02, min(s * y, s * (y - 0.025)), max(s * y, s * (y - 0.025)), zp, zr, "livree_azur", 0.85, "af", quoi)
        for px, py in [(s * x, -y + 2 * y * k / 3) for s in (-1, 1) for k in range(4)] + [(0.0, -y), (0.0, y)]:
            _boite(F, px - 0.026, px + 0.026, py - 0.026, py + 0.026, zp - 0.02, zr, "gaude", 0.8, "agdf")
        for z, e, h in ((zp - 0.045, 0.034, 0.045), (zr, 0.040, 0.035), (zt, 0.036, 0.040)):  # les moulures : en bas, à l'accoudoir, sous le ciel
            for s in (-1, 1):
                _boite(F, s * x - e, s * x + e, -y - e, y + e, z, z + h, "gaude", 0.9, "agdhbf")
                _boite(F, -x + e, x - e, s * y - e, s * y + e, z, z + h, "gaude", 0.9, "ahbf")
        # Les colonnettes tournées et les pieds.
        for px in (-x, x):
            for py in (-y, y):
                _empile(F, n, "gaude", [(px, py, zr + 0.03, 0.024, 0.024), (px, py, zr + 0.07, 0.030, 0.030), (px, py, zr + 0.10, 0.016, 0.016), (px, py, zr + 0.24, 0.024, 0.024), (px, py, zt - 0.06, 0.015, 0.015), (px, py, zt, 0.026, 0.026)], (8, 5, 4), graine + 20, 0.85, doux=True, fermes=(False, False))
    for px in (-0.36, 0.36):
        for py in (-0.56, 0.56):
            _empile(F, n, "poutre", [(px, py, -0.30, 0.030, 0.030), (px, py, 0.06, 0.038, 0.038), (px, py, 0.14, 0.022, 0.022), (px, py, 0.34, 0.040, 0.040), (px, py, zp - 0.05, 0.028, 0.028)], (8, 5, 4), graine + 24, doux=True, fermes=(False, False))
    # Le ciel : une voûte de drap sur ses arceaux, des joues, une frange tout autour.
    fleche, l, demi = 0.27, y + 0.05, x + 0.05
    arc = lambda t, r=0.0: ((demi + r) * -math.cos(t), zt + 0.03 + (fleche + r) * math.sin(t) ** 0.85)
    nu, nv = (14, 6, 4)[n], (6, 2, 1)[n]

    def voute(u, v):
        px, pz = arc(math.pi * u)
        creux = 0.012 * math.sin(math.pi * v * 3) ** 2 * math.sin(math.pi * u) * (n == 0)
        return v3(px, l * (2 * v - 1), pz - creux)
    _peau(F, n, "garance", voute, nu, nv, None, graine + 30, 0.8, repete=1)
    for s in (-1, 1):
        joue = [v3(arc(math.pi * q / nu)[0], s * (l - 0.005), arc(math.pi * q / nu)[1]) for q in range(nu + 1)]
        F.plaque(joue[::-1] if s < 0 else joue, "couleurs", [case("guede", 0.5 + p[0], 0.2 + 1.5 * (p[2] - zt)) for p in (joue[::-1] if s < 0 else joue)], 0.8)
    if n < 2:
        for t in (-1.0, -0.34, 0.34, 1.0):  # les arceaux dorés
            _tige(F, n, "gaude", [(arc(math.pi * q / nu, 0.006)[0], l * t, arc(math.pi * q / nu, 0.006)[1]) for q in range(nu + 1)], [0.013] * (nu + 1), (5, 3, 3), 0.9)
        for s in (-1, 1):
            _lambrequin(F, n, "raye_ocre", (s * demi, -s * -l, zt + 0.035) if s > 0 else (-demi, l, zt + 0.035), (demi, -l, zt + 0.035) if s > 0 else (-demi, -l, zt + 0.035), 0.12, 13, graine + 35 + s, (s, 0, 0), 2)
            _lambrequin(F, n, "raye_ocre", (-demi * -s, s * l, zt + 0.035), (demi * -s, s * l, zt + 0.035), 0.12, 8, graine + 37 + s, (0, s, 0), 1)
            for t in (-1, 1):
                boule(F, (t * demi, s * l, zt + 0.055), 0.032, n, "gaude", graine + 40)
        # Les rideaux : noués aux colonnettes sur les côtés, tirés aux deux bouts.
        for s in (-1, 1):
            for t in (-1, 1):
                def rideau(u, v, s=s, t=t):
                    z = zr + 0.045 + (zt - zr - 0.05) * v
                    large = float(np.interp(v, (0.0, 0.30, 0.42, 0.75, 1.0), (0.16, 0.115, 0.075, 0.26, 0.40)))
                    w = u if s * t < 0 else 1 - u  # u va vers la droite pour qui regarde du dehors
                    return v3(s * (x - 0.012 + 0.010 * math.sin(15 * w + 4 * v)), t * (y - 0.03 - large * w), z)
                _peau(F, n, "garance", rideau, (7, 3, 1)[n], (7, 4, 1)[n], None, graine + 45 + s + 3 * t, 0.62, plis=lambda u, v: math.sin(15 * u + 4 * v))
                _tige(F, n, "gaude", [(s * (x - 0.012) + 0.034 * math.cos(a), t * (y - 0.068) + 0.046 * math.sin(a), zr + 0.045 + (zt - zr - 0.05) * 0.42) for a in (2 * math.pi * q / 7 for q in range(8))], [0.009] * 8, (4, 3, 3), 0.95)
            _peau(F, n, "garance", lambda u, v: v3(-s * -(x - 0.03) * (2 * u - 1) * -1, s * (y - 0.014 + 0.012 * math.sin(24 * u + 2 * v)), zr + 0.03 + (zt - zr - 0.03) * v), (14, 5, 1)[n], (3, 1, 1)[n], None, graine + 50 + s, 0.6, plis=lambda u, v: math.sin(24 * u + 2 * v))
        # Dedans : une banquette, deux coussins ; aux bouts des brancards, les sangles des mules.
        _boite(F, -x + 0.05, x - 0.05, -0.10, y - 0.06, zp, zp + 0.26, "drap_brun", 0.5, "agdh")
        for k, (px, py, nom, a) in enumerate(((-0.14, 0.34, "gaude", 0.3), (0.16, 0.20, "drap_vert", -0.4))):
            C = Forme()
            _ballot(C, n, graine + 55 + k, 0.32, 0.30, 0.13, nom, 0, 0.8, 0.6, 3)
            F.ajouter(C.tourner(a), (px, py, zp + 0.25))
        for s in (-1, 1):
            for t in (-1, 1):
                _tige(F, n, "cuir", [(s * 0.47 + 0.038 * math.cos(a), t * 1.17, 0.53 + 0.17 * math.sin(a)) for a in (2 * math.pi * q / 9 for q in range(10))], [0.013] * 10, (4, 3, 3), 0.4)


def _console(F, n, profil, nom="pierre_taille", graine=0, cotes=(18, 5, 3), dessus=True):
    """Une demi-forme tournée contre le mur : du bas vers le haut, (z, rayon le long du mur, saillie), et au besoin la profondeur de
    ses cannelures, en part du rayon. Une console, une tablette."""
    k, tirage = cotes[n], random.Random(graine)
    v, du = tirage.random(), tirage.uniform(0, 3)
    ronds = []
    for z, rx, ry, *creux in profil:
        taille = lambda i: 1 - (creux[0] if creux and i % 2 else 0.0)
        ronds.append([F.sommet((rx * taille(i) * math.cos(math.pi * (1 + i / k)), ry * taille(i) * math.sin(math.pi * (1 + i / k)), z)) for i in range(k + 1)])
    s = 0.0
    for q in range(len(ronds) - 1):
        ds = math.dist(profil[q][:3], profil[q + 1][:3])
        for i in range(k):
            large = math.pi * 0.25 / k
            F.face((ronds[q][i], ronds[q][i + 1], ronds[q + 1][i + 1], ronds[q + 1][i]), nom, ((du + large * i, s), (du + large * (i + 1), s), (du + large * (i + 1), s + ds), (du + large * i, s + ds)), v, 0.3, len(profil[q]) < 4)
        s += ds
    if dessus:
        F.plaque([F.points[i] for i in ronds[-1]], nom, [(F.points[i][0] + du, F.points[i][1]) for i in ronds[-1]], v, 0.3)


def niche(F, n, graine):
    """La Vierge d'un coin de rue, dans sa niche : une console sculptée, un dais de pierre à gâble, une lampe et des fleurs. (0, 0, 0)
    est au ras du mur, sous la console."""
    zs, zd = 0.36, 1.14
    _console(F, n, ((0.0, 0.03, 0.03), (0.035, 0.075, 0.07), (0.07, 0.055, 0.052), (0.10, 0.085, 0.08, 0.14), (0.17, 0.155, 0.145, 0.20), (0.225, 0.25, 0.23, 0.17), (0.262, 0.335, 0.305, 0.07), (0.285, 0.36, 0.33), (zs - 0.03, 0.40, 0.36), (zs, 0.385, 0.345)) if n == 0 else ((0.0, 0.05, 0.05), (0.20, 0.17, 0.16), (0.285, 0.38, 0.34), (zs, 0.39, 0.35)) if n == 1 else ((0.0, 0.05, 0.05), (0.285, 0.38, 0.34), (zs, 0.39, 0.35)), graine=graine)
    # Le fond peint de bleu, semé d'étoiles d'or, dans son cadre.
    xe, zf, ye = 0.42, 1.46, -0.38
    zc = zf - (zf - zd) * 0.30 / xe  # la hauteur du dais au bord du fond, qui monte jusque dessous
    F.plaque([(-0.30, -0.012, zs), (0.30, -0.012, zs), (0.30, -0.012, zc), (0.0, -0.012, zf), (-0.30, -0.012, zc)], "couleurs", [case("guede", *q) for q in ((0.1, 0.05), (0.7, 0.05), (0.7, 0.75), (0.4, 0.95), (0.1, 0.75))], 0.55)
    if n == 0:
        tirage = random.Random(graine + 5)
        for i in range(4):
            for j in range(6):
                px, pz, r = -0.235 + 0.155 * i + 0.075 * (j % 2), zs + 0.10 + 0.135 * j, 0.016
                if abs(px) < 0.27:
                    p = [v3(px + r * (1.0 if q % 2 == 0 else 0.42) * math.sin(math.pi * q / 4), -0.015, pz + r * (1.0 if q % 2 == 0 else 0.42) * math.cos(math.pi * q / 4)) for q in range(8)]
                    F.plaque(p[::-1], "couleurs", [case("gaude", 0.4 + 0.05 * (q % 3), 0.5) for q in range(8)], tirage.uniform(0.75, 1.0))
    for s in (-1, 1):  # les jambes ; de loin elles avancent, à défaut des colonnettes
        g.bloc(F, s * 0.335 - 0.045, s * 0.335 + 0.045, -0.06 if n < 2 else -0.12, 0.02, zs, zd + 0.10 * (n < 2), n, graine + 10 + s, faces="agd", biseau=0.018, jeu=0.004)
        if n < 2:
            # Une colonnette devant, qui porte le dais.
            _empile(F, n, "pierre_taille", [(s * 0.315, -0.235, zs, 0.042, 0.042), (s * 0.315, -0.235, zs + 0.03, 0.038, 0.038), (s * 0.315, -0.235, zs + 0.05, 0.024, 0.024), (s * 0.315, -0.235, zd - 0.08, 0.022, 0.022), (s * 0.315, -0.235, zd - 0.03, 0.046, 0.046), (s * 0.315, -0.235, zd + 0.01, 0.050, 0.050)], (9, 5, 4), graine + 14, 0.8, fermes=(False, False))
    # Le dais : deux rampants de dalles, un gâble percé d'un arc brisé, des crochets, une croix.
    for s in (-1, 1):
        a, b = v3(s * xe, 0.0, zd), v3(s * xe, ye, zd)
        c, d = v3(0, ye, zf), v3(0, 0.0, zf)
        coins = [a, b, c, d] if s < 0 else [b, a, d, c]
        nn = g.unitaire(np.cross(coins[1] - coins[0], coins[3] - coins[0])) * 0.045
        F.plaque([p + nn for p in coins], "pierre_taille", [(0, 0), (0.38, 0), (0.38, 0.54), (0, 0.54)], 0.35, 0.3)
        F.plaque([p for p in coins[::-1]], "pierre_taille", [(0, 0), (0.38, 0), (0.38, 0.54), (0, 0.54)], 0.2)
        bout = [a, b, b + nn, a + nn] if s < 0 else [b, a, a + nn, b + nn]
        F.plaque(bout, "pierre_taille", [(0, 0), (0.38, 0), (0.38, 0.045), (0, 0.045)], 0.6, 0.8)
        rive = [b, c, c + nn, b + nn] if s < 0 else [c, b, b + nn, c + nn]
        F.plaque(rive, "pierre_taille", [(0, 0), (0.54, 0), (0.54, 0.045), (0, 0.045)], 0.7, 0.8)
        if n == 0:  # les crochets, le long du rampant
            for q in range(4):
                p = _entre(b, c, 0.10 + 0.24 * q) + nn
                px, py, pz = p + (0, 0.02, -0.012)
                _empile(F, 0, "pierre_taille", [(px, py, pz, 0.016, 0.016), (px + s * 0.006, py, pz + 0.020, 0.030, 0.026), (px + s * 0.016, py, pz + 0.042, 0.022, 0.020), (px + s * 0.024, py, pz + 0.050, 0.006, 0.006)], (7, 5, 4), graine + 20 + q, 0.9, 0.6)
    _poutre(F, (0, ye - 0.01, zf + 0.045), (0, 0.0, zf + 0.045), 0.10, 0.05, n, graine + 25, dehors=(0, 0, 1), couche="pierre_taille", dos=True, jeu=0.2)
    if n == 2:  # de loin la pierre de faîte n'a pas de bouts : on ferme celui de devant
        _facette(F, [(-0.06, ye - 0.011, zf - 0.03), (0.06, ye - 0.011, zf - 0.03), (0.05, ye - 0.011, zf + 0.07), (-0.05, ye - 0.011, zf + 0.07)], (0, -1, 0), "pierre_taille", [(0, 0), (0.12, 0), (0.11, 0.1), (0.01, 0.1)], 0.6)
    k = (10, 6, 0)[n]
    r = 0.265
    arcb = lambda t: (-r * (1 - 2 * t), zd + (0.235 * math.sin(math.pi * t) ** 0.72 if 0 < t < 1 else 0.0))  # l'intrados, en tiers-point
    if k:
        ligne = lambda px: zd + (zf - zd) * (1 - abs(px) / xe)
        for y, sens in ((ye + 0.012, 1), (ye + 0.075, -1)):
            for q in range(k):
                (x0, z0), (x1, z1) = arcb(q / k), arcb((q + 1) / k)
                F.plaque([(x0, y, z0), (x1, y, z1), (x1, y, ligne(x1)), (x0, y, ligne(x0))][::sens], "pierre_taille", [(x0, z0), (x1, z1), (x1, ligne(x1)), (x0, ligne(x0))][::sens], 0.75, 0.1)
            for s in (-1, 1):
                p = [(s * xe, y, zd), (s * r, y, zd), (s * r, y, ligne(r))]
                F.plaque(p[::s * -sens], "pierre_taille", [(q[0], q[2]) for q in p[::s * -sens]], 0.75, 0.1)
        for q in range(k):
            (x0, z0), (x1, z1) = arcb(q / k), arcb((q + 1) / k)
            F.plaque([(x0, ye + 0.012, z0), (x0, ye + 0.075, z0), (x1, ye + 0.075, z1), (x1, ye + 0.012, z1)], "pierre_taille", [(0, 0), (0.06, 0), (0.06, 0.05), (0, 0.05)], 0.9, 0.6)
    else:
        F.plaque([(-xe, ye + 0.012, zd), (xe, ye + 0.012, zd), (0, ye + 0.012, zf)], "pierre_taille", [(0, 0), (0.88, 0), (0.44, 0.32)], 0.7)
    _empile(F, n, "pierre_taille", [(0, ye + 0.06, zf, 0.045, 0.045), (0, ye + 0.06, zf + 0.05, 0.030, 0.030), (0, ye + 0.06, zf + 0.075, 0.052, 0.052), (0, ye + 0.06, zf + 0.10, 0.022, 0.022), (0, ye + 0.06, 1.62, 0.010, 0.010)], (8, 5, 3), graine + 30, 0.9)
    _vierge(F, n, (0.0, -0.165, zs), 0.70, graine + 40)
    if n < 2:
        _cierge(F, n, (-0.22, -0.20, zs), 0.10, graine + 50)
        _cierge(F, n, (-0.175, -0.25, zs), 0.065, graine + 51)
        _bouquet(F, n, (0.215, -0.20, zs), 0.055, graine + 52, 0.09)


# ---------- Les clercs et les morts ----------

def _crucifie(F, n, ou, h, graine, envergure):
    """Un Christ en croix, taillé puis peint : les bras tirés, la tête tombée sur l'épaule, le linge noué. `ou` est le milieu des
    mains, `h` va du sommet de la tête aux pieds ; il regarde vers -y."""
    T, chair = Forme(), 0.62
    x = lambda z: 0.035 * math.sin(math.pi * -z / 0.95)  # le corps s'affaisse d'un côté
    if n == 2:
        _empile(T, 2, "ecru", [(0, -0.03, -0.92, 0.035, 0.03), (0, -0.05, -0.20, 0.085, 0.05), (0, -0.05, -0.04, 0.06, 0.05)], (5, 5, 4), graine, chair)
        _tige(T, 2, "ecru", [(-envergure / h, -0.02, 0.02), (0, -0.05, -0.12), (envergure / h, -0.02, 0.02)], [0.02, 0.03, 0.02], (3, 3, 3), chair)
    else:
        torse = [(-0.50, 0.066, 0.048), (-0.43, 0.074, 0.054), (-0.36, 0.060, 0.044), (-0.28, 0.072, 0.052), (-0.19, 0.090, 0.056), (-0.13, 0.078, 0.046), (-0.10, 0.034, 0.032), (-0.06, 0.028, 0.028)]
        _empile(T, n, "ecru", [(x(z), -0.050, z, a, b) for z, a, b in torse], (12, 7, 4), graine, chair, doux=True, fermes=(False, False))
        for s in (-1, 1):
            main = v3(s * envergure / h, -0.028, 0.015 * s)
            _tige(T, n, "ecru", [(x(-0.15) + s * 0.070, -0.050, -0.155), (s * (0.07 + 0.42 * (envergure / h - 0.07)), -0.052, -0.085), tuple(main - (s * 0.05, 0, 0.012)), tuple(main + (s * 0.02, 0, 0.004))], [0.033, 0.024, 0.017, 0.020], (7, 4, 3), chair, (False, True))
            # Les jambes se croisent aux pieds, le genou en avant.
            _tige(T, n, "ecru", [(x(-0.48) + s * 0.036, -0.050, -0.47), (x(-0.68) + s * 0.030 + 0.012, -0.092, -0.68), (0.010 + s * 0.010, -0.045 - 0.012 * (s > 0), -0.90), (0.010 + s * 0.012, -0.075 - 0.012 * (s > 0), -0.965)], [0.046, 0.033, 0.022, 0.018], (8, 4, 3), chair, (False, True))
        c = v3(x(-0.02) - 0.040, -0.082, -0.012)
        boule(T, c, (0.038, 0.044, 0.052), n, "ecru", graine + 2)
        _empile(T, n, "drap_brun", [(c[0] - 0.01, c[1] + 0.022, c[2] - 0.085, 0.040, 0.020), (c[0], c[1] + 0.014, c[2] - 0.02, 0.046, 0.038), (c[0], c[1] + 0.008, c[2] + 0.035, 0.043, 0.044), (c[0], c[1] + 0.004, c[2] + 0.060, 0.018, 0.020)], (9, 6, 4), graine + 3, 0.25)
        k = 9 if n == 0 else 5
        _tige(T, n, "robe_baie", [(c[0] + 0.047 * math.cos(t), c[1] + 0.050 * math.sin(t), c[2] + 0.024 + 0.006 * math.sin(3 * t)) for t in (2 * math.pi * q / k for q in range(k + 1))], [0.0085] * (k + 1), (4, 3, 3), 0.2)
        _empile(T, n, "plume_blanche", [(x(-0.58), -0.056, -0.585, 0.076, 0.060), (x(-0.5), -0.053, -0.50, 0.080, 0.062), (x(-0.44), -0.050, -0.435, 0.078, 0.058)], (12, 7, 4), graine + 4, 0.8, cote=0.9, fermes=(False, False))
        _peau(T, n, "plume_blanche", lambda u, v: v3(x(-0.45) + 0.074 + 0.045 * u + 0.01 * math.sin(6 * v), -0.075 + 0.02 * u, -0.66 + 0.21 * v), (2, 1, 1)[n], (4, 2, 1)[n], None, graine + 5, 0.8)
    T.points = [p * h for p in T.points]
    F.ajouter(T, ou)


def calvaire(F, n, graine):
    """Un calvaire de carrefour : trois marches à huit pans, un socle, un fût à nœud, la croix fleuronnée et son Christ peint ; des
    cierges, des fleurs, l'herbe dans les joints."""
    zs, k = 0.0, 0
    marches = ((1.12, -0.32, 0.20), (0.80, 0.14, 0.40), (0.50, 0.34, 0.58))
    if n == 2:
        for q, (r, z0, z1) in enumerate(marches):
            _empile(F, 2, "pierre_taille", [(0, 0, z0, r * 1.04, r * 1.04), (0, 0, z1, r * 1.04, r * 1.04)], (8, 8, 7), graine + q)
    else:
        for q, (r, z0, z1) in enumerate(marches):
            fond = r - 0.34 if q < 2 else 0.12
            pan = math.tan(math.pi / 8)
            for m in range(8):  # une pierre par pan, taillée face au client puis tournée : un joint à chaque angle
                P = Forme()
                coins = {(i, j, w): ((-1, 1)[i] * (r, fond)[j] * pan, -(r, fond)[j], (z0, z1 - 0.012 * (1 - j) * (m % 3 == 0))[w]) for i in (0, 1) for j in (0, 1) for w in (0, 1)}
                g.pierre(P, coins, n, graine + 10 * q + m, biseau=0.030, jeu=0.013, faces="agdh")
                F.ajouter(P.tourner(2 * math.pi * m / 8))
            F.plaque([(fond * 1.13 * math.cos(2 * math.pi * (m + 0.5) / 8), fond * 1.13 * math.sin(2 * math.pi * (m + 0.5) / 8), z1 - 0.035) for m in range(8)], "pierre_taille", [(math.cos(m), math.sin(m)) for m in range(8)], 0.2)
    # Le socle, ses angles abattus en griffes.
    zb = marches[-1][2]
    g.bloc(F, -0.235, 0.235, -0.235, 0.235, zb - 0.07, zb + 0.30, n, graine + 40, faces="agdhf", biseau=0.05, jeu=0.008)
    huit = lambda z, r: (0, 0, z, r, r)
    fut = [huit(zb + 0.29, 0.150), huit(zb + 0.36, 0.145), huit(zb + 0.40, 0.105), huit(1.55, 0.098), huit(1.58, 0.135), huit(1.64, 0.150), huit(1.70, 0.135), huit(1.73, 0.096), huit(2.36, 0.086), huit(2.40, 0.110), huit(2.47, 0.150), huit(2.54, 0.158), huit(2.56, 0.120)]
    if n == 2:
        fut = [huit(zb + 0.29, 0.13), huit(2.56, 0.10)]
    elif n == 1:
        fut = [fut[0], fut[2], fut[3], fut[5], fut[7], fut[8], fut[11]]
    T = Forme()
    p = random.Random(graine + 41).uniform(0, 2)
    m, s, avant = (8, 6, 4)[n], 0.0, None
    for (_, _, z, a, _), suivant in zip(fut, fut[1:] + [None]):
        rond = [T.sommet((a * math.cos(2 * math.pi * (i + 0.5) / m), a * math.sin(2 * math.pi * (i + 0.5) / m), z)) for i in range(m)]
        if avant:
            rond0, z0, a0 = avant
            ds = math.dist((z0, a0), (z, a))
            for i in range(m):
                j = (i + 1) % m
                T.face((rond0[i], rond0[j], rond[j], rond[i]), "pierre_taille", ((0.09 * i + p, s), (0.09 * i + 0.09 + p, s), (0.09 * i + 0.09 + p, s + ds), (0.09 * i + p, s + ds)), 0.72, 0.35 if ds < 0.12 else 0.12, m < 8)
            s += ds
        avant = (rond, z, a)
    T.plaque([T.points[i] for i in avant[0]], "pierre_taille", [(T.points[i][0], T.points[i][1]) for i in avant[0]], 0.7)
    F.ajouter(T)
    # La croix : quatre bras qui s'élargissent, un fleuron au bout de trois d'entre eux.
    zc, e = 3.16, 0.058
    bras = ((v3(0, 0, 2.54), v3(0, 0, 3.52)), (v3(-0.40, 0, zc), v3(0.40, 0, zc)))
    for q, (a, b) in enumerate(bras):
        _poutre(F, a, b, 0.115, 2 * e, n, graine + 45 + q, couche="pierre_taille", dos=True, biseau=0.022, jeu=0.6)
    if n < 2:
        for c, d in ((v3(0, 0, 3.52), v3(0, 0, 1)), (v3(-0.40, 0, zc), v3(-1, 0, 0)), (v3(0.40, 0, zc), v3(1, 0, 0))):
            cote = v3(d[2], 0, -d[0])
            for o, r in ((d * 0.035, 0.050), (cote * 0.062 - d * 0.012, 0.040), (-cote * 0.062 - d * 0.012, 0.040)):  # trois lobes
                p_ = c + o
                _tube(F, [p_ - (0, e * 0.92, 0), p_ - (0, e * 0.6, 0), p_ + (0, e * 0.6, 0), p_ + (0, e * 0.92, 0)] if n == 0 else [p_ - (0, e * 0.9, 0), p_ + (0, e * 0.9, 0)], [r * 0.80, r, r, r * 0.80] if n == 0 else [r, r], 9 if n == 0 else 6, "pierre_taille", graine=graine + 50, variation=0.72)
        _lame(F, n, (-0.075, -e - 0.012, zc + 0.215), (0.075, -e - 0.012, zc + 0.225), 0.055, 0.018, graine + 52, (0, -1, 0), "bois_clair")  # l'écriteau
    _crucifie(F, n, (0, -e, zc + 0.025), 0.80, graine + 55, 0.335)
    if n == 2:
        return
    # Au pied : des cierges, une gerbe dans sa cruche, une couronne, l'herbe et la mousse dans les joints.
    for q, (px, py, h) in enumerate(((-0.33, -0.36, 0.13), (-0.26, -0.40, 0.08), (0.32, -0.33, 0.11), (0.16, -0.62, 0.07))):
        _cierge(F, n, (px, py, 0.578 if py > -0.5 else 0.398), h, graine + 60 + q, 0.016)
    _bouquet(F, n, (0.02, -0.38, 0.575), 0.085, graine + 65, 0.13)
    _couronne(F, n, (-0.02, -0.262, zb + 0.10), 0.115, graine + 66, 0.35)
    for q, (a, r, z) in enumerate(((0.4, 1.14, -0.02), (1.9, 1.15, -0.02), (3.5, 1.13, -0.02), (4.9, 1.15, -0.02), (2.75, 0.82, 0.19), (5.5, 0.82, 0.19), (5.1, 0.53, 0.39))):
        _herbe(F, n, (r * math.cos(a), r * math.sin(a), z), 0.09 if q < 4 else 0.055, 0.17 if q < 4 else 0.09, graine + 70 + q, "feuille_vigne" if q % 2 else "feuille", 8)


def _couronne(F, n, ou, r, graine, penche=0.0):
    """Une couronne de feuillage et de fleurs, appuyée contre une pierre qui regarde vers -y."""
    T, tirage = Forme(), random.Random(graine)
    k = 16 if n == 0 else 8
    rond = [v3(r * math.cos(2 * math.pi * q / k), 0, r * math.sin(2 * math.pi * q / k)) for q in range(k + 1)]
    _tige(T, n, "feuille_sombre", [tuple(p) for p in rond], [r * 0.20 * (1 + 0.18 * (q % 2)) for q in range(k)] + [r * 0.20], (6, 4, 3), 0.6)
    if n == 0:
        for q in range(26):
            t = 2 * math.pi * q / 26 + tirage.uniform(-0.1, 0.1)
            c, d = v3(math.cos(t), 0, math.sin(t)), g.unitaire(v3(math.cos(t) * tirage.uniform(-0.6, 1.0), -0.7, math.sin(t) * tirage.uniform(-0.6, 1.0)))
            a = c * r + d * r * 0.14
            e = g.unitaire(np.cross(d, c + v3(0.1, 0.2, 0.1))) * r * 0.10
            if q % 4:
                _facette(T, [a - e, a + d * r * 0.22, a + e, a - d * r * 0.05], np.cross(e, d) if np.cross(e, d)[1] < 0 else -np.cross(e, d), "feuille", [(0.3, 0.3), (0.5, 0.9), (0.7, 0.3), (0.5, 0.1)], tirage.uniform(0.3, 0.9))
            else:
                f = v3(-math.sin(t), 0, math.cos(t))
                _facette(T, [a + (c * math.cos(w) + f * math.sin(w)) * r * 0.13 + v3(0, -0.012, 0) for w in (2 * math.pi * i / 6 for i in range(6))], (0, -1, 0), ("garance", "plume_blanche", "gaude")[q // 4 % 3], [(0.5 + 0.2 * math.cos(i), 0.5 + 0.2 * math.sin(i)) for i in range(6)], 0.9)
    F.ajouter(T.tourner(-penche, "x"), ou)


def _dalles_de_toit(F, n, bas_g, bas_d, haut_d, haut_g, graine, rangs_=3):
    """Un pan de lauzes entre quatre coins, vus du dehors : de grosses dalles inégales, chacune sur la tête de la précédente."""
    a, b, c, d = v3(*bas_g), v3(*bas_d), v3(*haut_d), v3(*haut_g)
    nn, tirage = g.unitaire(np.cross(b - a, d - a)), random.Random(graine)
    large, long = float(np.linalg.norm(b - a)), float(np.linalg.norm(d - a))
    lieu = lambda u, v, w: _entre(_entre(a, b, u), _entre(d, c, u), v) + nn * w
    if n == 2:
        p = [q + nn * 0.05 for q in (a, b, c, d)]
        F.plaque(p, "pierre_taille", [(0, 0), (large, 0), (large, long), (0, long)], 0.35)
        F.plaque([a, b, p[1], p[0]], "pierre_taille", [(0, 0), (large, 0), (large, 0.05), (0, 0.05)], 0.3)
        F.plaque([b, a, d, c], "pierre_taille", [(0, 0), (large, 0), (large, long), (0, long)], 0.2)
        return
    for k in range(rangs_):
        u, v0, v1 = 0.0, max(0.0, k / rangs_ - 0.03), min(1.0, (k + 1) / rangs_ + 0.07)
        while u < 1 - 1e-6:
            pas = tirage.uniform(0.24, 0.44) / large
            fin = 1.0 if 1 - u - pas < 0.16 / large else u + pas
            e, leve, sort = tirage.uniform(0.034, 0.055), 0.042 * (k > 0) + tirage.uniform(0.0, 0.012), tirage.uniform(-0.05, 0.03)
            coins = {}
            for i, x in ((0, u + 0.004 / large), (1, fin - 0.004 / large)):
                bas_ = v0 + (sort + tirage.uniform(-0.02, 0.02)) / long
                for j, (v, w) in ((0, (bas_, leve)), (1, (v1, 0.0))):
                    coins[i, j, 0], coins[i, j, 1] = lieu(x, v, w), lieu(x, v, w + e)
            g.pierre(F, coins, n, graine + 31 * k + int(u * 97), biseau=0.014, jeu=0.007, faces="agdhb")
            u = fin
    e, p, q = 0.05 / large, _entre(a, d, 0.05 / long), _entre(b, c, 0.05 / long)  # le dessous, en retrait des dalles du bord
    F.plaque([_entre(p, q, 1 - e), _entre(p, q, e), _entre(d, c, e), _entre(d, c, 1 - e)], "pierre_taille", [(0, 0), (large, 0), (large, long), (0, long)], 0.15)


def oratoire(F, n, graine):
    """Un oratoire au bord du chemin : un édicule de moellons à chaînes d'angle, sa baie en plein cintre, la Vierge peinte dedans, des
    cierges et des offrandes, un toit de lauzes et sa croix de fer."""
    from kit import metres
    x, y, zb, zh, zs, r, zc = 0.52, 0.44, 0.20, 1.66, 0.86, 0.29, 1.22
    tirage = random.Random(graine)
    if n == 2:
        g.bloc(F, -0.62, 0.62, -0.53, 0.53, -0.32, zb, 2, graine, faces="agdhf")
        g.bloc(F, -x, x, -y, y, zb, zh, 2, graine + 1, couche="moellons", faces="agdf")
        F.plaque([(-r, -y - 0.012, zs), (r, -y - 0.012, zs), (r, -y - 0.012, zc + 0.06), (0, -y - 0.012, zc + r), (-r, -y - 0.012, zc + 0.06)], "couleurs", [case("guede", *q) for q in ((0.2, 0.1), (0.8, 0.1), (0.8, 0.6), (0.5, 0.9), (0.2, 0.6))], 0.3)
    else:
        # Le soubassement, en pierres de taille ; la marche où l'on s'agenouille.
        for k, (x0, x1, y0, y1) in enumerate(((-0.62, 0.02, -0.53, 0.0), (0.02, 0.62, -0.53, 0.0), (-0.62, -0.05, 0.0, 0.53), (-0.05, 0.62, 0.0, 0.53))):
            g.bloc(F, x0 + 0.003, x1 - 0.003, y0 + 0.003, y1 - 0.003, -0.34, zb, n, graine + k, faces="agdhf", biseau=0.032, jeu=0.012)
        # Les trois murs pleins, sculptés dans leurs moellons.
        for a, l in ((math.pi / 2, y), (-math.pi / 2, y), (math.pi, x)):
            M = Forme()
            g.surface(M, -l, l, zb - 0.02, zh, n, "moellons", 0.0, pas=0.085, relief_m=0.05, metres=metres("moellons"), decalage=a + 3)
            F.ajouter(M.deplacer(0, -(x if l == y else y), 0).tourner(a))
        # Les chaînes d'angle, une longue une courte.
        for sx in (-1, 1):
            for sy in (-1, 1):
                z, k = zb, 0
                while z < zh - 0.02:
                    h = min(tirage.uniform(0.20, 0.27), zh - z)
                    h = zh - z if zh - z - h < 0.12 else h
                    lx, ly = (0.21, 0.15) if (k + (sx > 0) + (sy > 0)) % 2 else (0.13, 0.26)
                    if sy < 0:
                        lx = min(lx, x - r - 0.012)
                    xa, ya = sx * (x + 0.022), sy * (y + 0.022)
                    g.bloc(F, min(xa, xa - sx * lx), max(xa, xa - sx * lx), min(ya, ya - sy * ly), max(ya, ya - sy * ly), z + 0.003, z + h - 0.003, n, graine + 100 + 40 * (sx > 0) + 20 * (sy > 0) + k, faces="agdhfb" if n == 0 else "agdf", biseau=0.020, jeu=0.008)
                    z, k = z + h, k + 1
        # Devant : l'allège, les écoinçons, les claveaux.
        g.surface(F, -x, x, zb - 0.02, zs - 0.05, n, "moellons", -y, pas=0.085, relief_m=0.05, metres=metres("moellons"), decalage=1.3)
        m = 12 if n == 0 else 6
        cercle = lambda t, q: v3(q * math.cos(t), 0, zc + q * math.sin(t))
        for q in range(m):
            t0, t1 = math.pi * q / m, math.pi * (q + 1) / m
            p0, p1 = cercle(t0, r + 0.10) + (0, -y, 0), cercle(t1, r + 0.10) + (0, -y, 0)
            F.plaque([p1, p0, (p0[0], -y, zh), (p1[0], -y, zh)], "moellons", [(p1[0], p1[2]), (p0[0], p0[2]), (p0[0], zh), (p1[0], zh)], 0.5)
        for s in (-1, 1):
            p = [(s * (r + 0.10), -y, zs - 0.05), (s * x, -y, zs - 0.05), (s * x, -y, zh), (s * (r + 0.10), -y, zh)][::s]
            F.plaque(p, "moellons", [(c[0], c[2]) for c in p], 0.5)
        for k in range(7):
            a, b = math.pi * k / 7 + 0.006, math.pi * (k + 1) / 7 - 0.006
            ext = r + (0.20 if k == 3 else 0.155) + tirage.uniform(-0.01, 0.015)
            coins = {(i, j, q): tuple(cercle(t, rayon) + (0, yy, 0)) for i, t in ((0, b), (1, a)) for j, yy in ((0, -y - (0.045 if k == 3 else 0.028)), (1, -y + 0.20)) for q, rayon in ((0, r), (1, ext))}
            g.pierre(F, coins, n, graine + 200 + k, faces="agdhb", biseau=0.014, jeu=0.005)
        for s in (-1, 1):  # les piédroits
            for k in range(2):
                z0, z1 = zs + (zc - zs) * k / 2 - 0.035 * (k == 0), zs + (zc - zs) * (k + 1) / 2
                xa, xb = sorted((s * r, s * (r + (0.13 if (k + (s > 0)) % 2 else 0.19))))
                g.bloc(F, xa, xb, -y - 0.028, -y + 0.20, z0 + 0.003, z1 - 0.003, n, graine + 210 + k + 3 * s, faces="agdh", biseau=0.016, jeu=0.005)
        # La tablette, usée par les mains, et le dedans de la niche : un enduit peint, une voûte bleue.
        _pierre_usee(F, n, -r - 0.10, r + 0.10, -y - 0.085, 0.22, zs - 0.085, zs, graine + 220, 0.012)
        yf, rd = 0.20, r + 0.02  # le dedans est plus large que la baie : ses bords se cachent derrière les piédroits
        for s in (-1, 1):
            p = [(s * rd, -y + 0.12, zs - 0.01), (s * rd, yf, zs - 0.01), (s * rd, yf, zc), (s * rd, -y + 0.12, zc)][::-s]
            F.plaque(p, "enduit", [(c[1], c[2]) for c in p], 0.75)
        for q in range(m):
            t0, t1 = math.pi * q / m, math.pi * (q + 1) / m
            a, b = cercle(t0, rd), cercle(t1, rd)
            F.face([F.sommet(p) for p in (a + (0, -y + 0.12, 0), a + (0, yf, 0), b + (0, yf, 0), b + (0, -y + 0.12, 0))][::-1], "couleurs", [case("guede", *w) for w in ((q / m, 0.2), (q / m, 0.8), ((q + 1) / m, 0.8), ((q + 1) / m, 0.2))][::-1], 0.6, 0.0, True)
        fond = [v3(-rd, yf, zs - 0.01), v3(rd, yf, zs - 0.01)] + [cercle(math.pi * q / m, rd) + (0, yf, 0) for q in range(m + 1)]
        F.plaque(fond, "couleurs", [case("guede", 0.5 + p[0], 0.1 + (p[2] - zs)) for p in fond], 0.55)
        if n == 0:  # des rayons d'or derrière la statue
            for q in range(13):
                t = math.pi * (-0.12 + 1.24 * q / 12)
                c, d, e = v3(0, yf - 0.004, zc - 0.03), v3(math.cos(t), 0, math.sin(t)), v3(-math.sin(t), 0, math.cos(t))
                _facette(F, [c + d * 0.13 - e * 0.010, c + d * 0.13 + e * 0.010, c + d * (0.255 if q % 2 == 0 else 0.215)], (0, -1, 0), "gaude", [(0.3, 0.3), (0.5, 0.3), (0.4, 0.8)], 0.95)
        _vierge(F, n, (0.0, -0.02, zs), 0.56, graine + 230)
        for q, (px, py, h) in enumerate(((-0.21, -0.26, 0.12), (-0.16, -0.34, 0.075), (-0.23, -0.36, 0.05), (0.20, -0.18, 0.10), (0.12, -0.42, 0.045))):
            _cierge(F, n, (px, py, zs), h, graine + 240 + q)
        _bouquet(F, n, (0.21, -0.36, zs), 0.060, graine + 250, 0.10)
        _pot(F, n, (0.02, -0.44, zs - 0.004), 0.045, 0.032, "ecuelle", graine + 251)
        _couronne(F, n, (0.0, -y - 0.075, zs - 0.30), 0.12, graine + 252, 0.0)
        _pierre_usee(F, n, -0.40, 0.42, -0.70, -0.52, -0.32, 0.12, graine + 260, 0.022, vers=0)
        for q, (px, py) in enumerate(((-0.66, -0.45), (0.65, -0.20), (-0.55, -0.60), (0.60, 0.50), (-0.66, 0.35))):
            _herbe(F, n, (px, py, -0.02), 0.09, 0.19, graine + 270 + q, "feuille_vigne" if q % 2 else "feuille", 8)
    # Le toit : deux pans de lauzes, leurs pignons, un faîte, une croix de fer.
    xe, ye, zf = 0.65, 0.56, 2.10
    ze = zh - (xe - x) * (zf - zh) / x + 0.01
    for s in (-1, 1):  # le pignon, derrière ses rives
        p = [(-x - 0.01, s * (y + 0.006), zh - 0.01), (x + 0.01, s * (y + 0.006), zh - 0.01), (0, s * (y + 0.006), zf - 0.03)][::-s]
        F.plaque(p, "moellons", [(c[0], c[2]) for c in p], 0.5)
    if n < 2:  # les chevrons de rive, sous les lauzes des deux pignons
        for s in (-1, 1):
            for c in (-1, 1):
                _poutre(F, (c * (xe - 0.03), s * (ye - 0.05), ze + 0.01), (0, s * (ye - 0.05), zf - 0.025), 0.075, 0.07, n, graine + 270 + s + 3 * c, dehors=(0, s, 0), dos=True)
    _dalles_de_toit(F, n, (-xe, ye, ze), (-xe, -ye, ze), (0.0, -ye, zf), (0.0, ye, zf), graine + 280)
    _dalles_de_toit(F, n, (xe, -ye, ze), (xe, ye, ze), (0.0, ye, zf), (0.0, -ye, zf), graine + 281)
    if n < 2:
        for k in range(3):
            y0 = -ye - 0.01 + (2 * ye + 0.02) * k / 3
            g.bloc(F, -0.10, 0.10, y0 + 0.004, y0 + (2 * ye + 0.02) / 3 - 0.004, zf - 0.045, zf + 0.085, n, graine + 290 + k, faces="agdhf", biseau=0.028, jeu=0.012)
    zt = zf + 0.07 if n < 2 else zf - 0.05
    _tube(F, [(0, -ye + 0.16, zt), (0, -ye + 0.16, 2.52)], [0.013, 0.011], (6, 4, 3)[n], "fer")
    _tube(F, [(-0.115, -ye + 0.16, 2.40), (0.115, -ye + 0.16, 2.40)], [0.011, 0.011], (6, 4, 3)[n], "fer")
    if n == 0:
        for p in ((0, 2.53), (-0.12, 2.40), (0.12, 2.40)):
            _empile(F, 0, "fer", [(p[0], -ye + 0.16, p[1] - 0.020, 0.008, 0.008), (p[0], -ye + 0.16, p[1], 0.021, 0.021), (p[0], -ye + 0.16, p[1] + 0.020, 0.004, 0.004)], (6, 5, 4), graine, 0.8, 0.5, fermes=(True, True))


def tombe_0(F, n, graine):
    """Une tombe de notable : une dalle chanfreinée sur son lit de pierre, une croix pattée en relief dans son cercle, un cierge."""
    if n == 2:
        g.bloc(F, -0.35, 0.35, -0.95, 0.95, -0.30, 0.09, 2, graine, faces="agdhf")
        g.bloc(F, -0.29, 0.29, -0.88, 0.88, 0.08, 0.27, 2, graine + 1, faces="agdhf")
        return
    for k, (y0, y1) in enumerate(((-0.95, -0.33), (-0.32, 0.30), (0.31, 0.95))):
        _pierre_usee(F, n, -0.35, 0.35, y0, y1, -0.32, 0.09 + 0.008 * (k == 1), graine + k, 0.006, vers=0)
    # La dalle : ses bords en biseau, l'angle du pied cassé.
    D = Forme()
    bas, haut_ = ((-0.30, -0.89), (0.30, -0.89), (0.30, 0.89), (-0.30, 0.89)), ((-0.245, -0.835), (0.245, -0.835), (0.245, 0.835), (-0.245, 0.835))
    if n == 0:
        bas = ((-0.30, -0.89), (0.17, -0.89), (0.215, -0.82), (0.30, -0.74), (0.30, 0.89), (-0.30, 0.89))
        haut_ = ((-0.245, -0.835), (0.13, -0.835), (0.185, -0.77), (0.245, -0.70), (0.245, 0.835), (-0.245, 0.835))
    v = 0.62
    for i in range(len(bas)):
        j = (i + 1) % len(bas)
        (a0, b0), (a1, b1), (c0, d0), (c1, d1) = bas[i], bas[j], haut_[i], haut_[j]
        l = math.dist(bas[i], bas[j])
        D.plaque([(a0, b0, 0.07), (a1, b1, 0.07), (a1, b1, 0.155), (a0, b0, 0.155)], "pierre_taille", [(0, 0), (l, 0), (l, 0.085), (0, 0.085)], v * 0.9, 0.15)
        D.plaque([(a0, b0, 0.155), (a1, b1, 0.155), (c1, d1, 0.225), (c0, d0, 0.225)], "pierre_taille", [(0, 0.1), (l, 0.1), (l, 0.18), (0, 0.18)], v, 0.55)
    D.plaque([(a, b, 0.225) for a, b in haut_], "pierre_taille", [(a + 1, b + 1) for a, b in haut_], v, 0.15)
    D.ajouter(_croix_pattee(n, 0.17, 0.034, graine + 5), (0, 0.42, 0.225))
    _poutre(D, (0, 0.24, 0.225), (0, -0.62, 0.225), 0.052, 0.034 * 2, n, graine + 6, dehors=(0, 0, 1), couche="pierre_taille", biseau=0.014, variation=0.8)
    _poutre(D, (-0.10, -0.62, 0.225), (0.10, -0.62, 0.225), 0.050, 0.034 * 2, n, graine + 7, dehors=(0, 0, 1), couche="pierre_taille", biseau=0.014, variation=0.8)
    F.ajouter(D.tourner(math.radians(1.6), "y").tourner(math.radians(0.9), "x"))
    _cierge(F, n, (0.17, 0.66, 0.222), 0.09, graine + 10, 0.016)
    _cierge(F, n, (-0.18, 0.72, 0.232), 0.055, graine + 11, 0.016)
    _bouquet(F, n, (-0.13, -0.30, 0.225), 0.075, graine + 12)
    for k, (x, y) in enumerate(((-0.37, 0.50), (0.37, 0.12), (-0.37, -0.55), (0.30, -0.93), (-0.10, 0.98))):
        _herbe(F, n, (x, y, -0.02), 0.075, 0.16, graine + 20 + k, "feuille_vigne" if k % 2 else "feuille", 8)


def _croix_pattee(n, r, ep, graine):
    """Une croix pattée dans son cercle, en relief sur un plan : son milieu à l'origine, son relief vers z."""
    T = Forme()
    for k in range(4):  # chaque bras s'évase vers le cercle
        a = math.pi / 2 * k
        d, e = v3(math.cos(a), math.sin(a), 0), v3(-math.sin(a), math.cos(a), 0)
        p = [d * 0.012 - e * 0.016, d * r * 0.80 - e * r * 0.36, d * r * 0.80 + e * r * 0.36, d * 0.012 + e * 0.016]
        haut_ = [q * (0.97, 0.97, 1) + (0, 0, ep) for q in p]
        T.plaque(haut_, "pierre_taille", [(q[0] + 1, q[1]) for q in haut_], 0.85, 0.5)
        for i in range(4) if n == 0 else ():
            j = (i + 1) % 4
            T.plaque([p[i], p[j], haut_[j], haut_[i]], "pierre_taille", [(0, 0), (0.05, 0), (0.05, ep), (0, ep)], 0.5, 0.3)
    m = 24 if n == 0 else 12
    _tube(T, [(r * math.cos(2 * math.pi * q / m), r * math.sin(2 * math.pi * q / m), ep * 0.35) for q in range(m + 1)], [ep * 0.75] * (m + 1), 5 if n == 0 else 3, "pierre_taille", graine=graine, bouts=(False, False), variation=0.8)
    return T


def tombe_1(F, n, graine):
    """Une tombe fraîche : la terre bombée, un rang de cailloux autour, une croix de deux bouts de bois, des fleurs des champs."""
    tirage = random.Random(graine)
    _empile(F, n, "drap_brun", [(0, 0, -0.30, 0.34, 0.92), (0, 0, 0.0, 0.32, 0.88), (0, 0.01, 0.12, 0.25, 0.76), (0, 0.02, 0.20, 0.14, 0.56), (0, 0.02, 0.23, 0.04, 0.24)], (28, 8, 6), graine, 0.30, bosse=0.03, doux=True, rugueux=0.022, replis=4 if n < 2 else 2)
    tertre = _relief(F)
    for k in range(26 if n == 0 else 0):  # des mottes
        t, q = 2.4 * k, math.sqrt((k + 0.5) / 26)
        px, py = 0.27 * q * math.cos(t), 0.80 * q * math.sin(t)
        _caillou(F, tertre(px, py, 0.008), tirage.uniform(0.020, 0.040), "drap_brun", graine + 60 + k, 0.7, tirage.uniform(0.9, 1.5))
    _poutre(F, (0, 0.80, -0.30), (0.02, 0.83, 1.06), 0.085, 0.050, n, graine + 1, dos=True, biseau=0.016)
    _poutre(F, (-0.27, 0.765, 0.74), (0.28, 0.775, 0.79), 0.080, 0.042, n, graine + 2, dos=True, biseau=0.016)
    if n == 0:
        _ligature(F, (0.012, 0.795, 0.765), 0.066, graine + 3, "z", 3)
    if n == 2:  # de loin, les cailloux du tour ne font plus qu'un bourrelet bosselé, à deux pentes
        m, bords = 8, []
        for k in range(m):
            t, f = 2 * math.pi * (k + 0.5) / m, tirage.uniform(0.96, 1.06)
            bords.append([v3(a * f * math.cos(t), b * f * math.sin(t), z) for a, b, z in ((0.39, 0.98, -0.10), (0.32, 0.90, tirage.uniform(0.035, 0.085)), (0.21, 0.74, -0.03))])
        for k in range(m):
            (a, b, c), (d, e, f) = bords[k], bords[(k + 1) % m]
            x, long = 0.37 * k, float(np.linalg.norm(e - b))
            F.plaque([a, d, e, b], "moellons", [(x, 0), (x + long, 0), (x + long, 0.17), (x, 0.17)], tirage.uniform(0.35, 0.75))
            F.plaque([b, e, f, c], "moellons", [(x, 0.17), (x + long, 0.17), (x + long, 0.34), (x, 0.34)], tirage.uniform(0.35, 0.75))
        return
    m = (20, 14)[n]
    for k in range(m):  # les cailloux du tour : moins nombreux et plus longs à mesure qu'on s'éloigne
        t = 2 * math.pi * (k + 0.5) / m
        P, s = Forme(), tirage.uniform(0.045, 0.075)
        g.bloc(P, -s * (1.25, 1.7)[n], s * (1.25, 1.7)[n], -s, s, -0.10, s * 0.95, n, graine + 5 + k, couche="moellons", faces="agdhf", biseau=0.024, jeu=0.016)
        F.ajouter(P.tourner(t + math.pi / 2 + tirage.uniform(-0.3, 0.3)), (0.30 * math.cos(t), 0.88 * math.sin(t), 0))
    _couronne(F, n, (0.015, 0.735, 0.70), 0.13, graine + 40, 0.05)
    _bouquet(F, n, (0.0, 0.30, 0.19), 0.085, graine + 41)
    _bouquet(F, n, (0.05, -0.22, 0.20), 0.065, graine + 42)
    _pot(F, n, (-0.10, 0.60, 0.06), 0.055, 0.045, "ecuelle", graine + 43)
    for k, (x, y) in enumerate(((-0.33, -0.70), (0.33, -0.36), (-0.33, 0.30), (0.26, 0.80), (0.10, -0.92))):
        _herbe(F, n, (x, y, -0.02), 0.075, 0.15, graine + 50 + k, "feuille_vigne" if k % 2 else "feuille", 8)


def tombe_2(F, n, graine):
    """Une vieille tombe : une stèle ronde qui penche, sa croix pattée mangée de mousse, l'herbe haute sur le tertre affaissé."""
    _empile(F, n, "feuille_sombre", [(0, -0.08, -0.30, 0.34, 0.84), (0, -0.08, -0.01, 0.31, 0.80), (0.01, -0.06, 0.07, 0.22, 0.64), (0.0, -0.05, 0.105, 0.09, 0.36)], (24, 8, 6), graine, 0.55, bosse=0.05, doux=True, rugueux=0.014, replis=4 if n < 2 else 2)
    S, r, e = Forme(), 0.255, 0.065
    zc, k = 0.70, (20, 11, 7)[n]
    # Le contour de la stèle : le pied, le col, le disque ; puis la même devant et derrière.
    tour = [(-0.17, -0.34), (0.17, -0.34), (0.125, 0.42)] + [(r * math.cos(t), zc + r * math.sin(t)) for t in (-math.pi * 0.34 + math.pi * 1.68 * q / k for q in range(k + 1))] + [(-0.125, 0.42)]
    for s in (-1, 1):
        face = [(0.955 * a if n == 0 else a, s * e, zc + (b - zc) * (0.955 if n == 0 else 1) if b > 0.4 else b) for a, b in tour][::-s]
        S.plaque(face, "pierre_taille", [(p[0] + 1, p[2] + 1) for p in face], 0.45, 0.15)
    m = len(tour)
    for i in range(m):
        (a0, b0), (a1, b1) = tour[i], tour[(i + 1) % m]
        l = math.dist(tour[i], tour[(i + 1) % m])
        if n == 0:
            f = lambda a, b: (0.955 * a, zc + (b - zc) * 0.955 if b > 0.4 else b)
            (c0, d0), (c1, d1) = f(a0, b0), f(a1, b1)
            q = e - 0.016
            for bande, us in (([(c0, -e, d0), (a0, -q, b0), (a1, -q, b1), (c1, -e, d1)], 0.85), ([(a0, -q, b0), (a0, q, b0), (a1, q, b1), (a1, -q, b1)], 0.25), ([(a0, q, b0), (c0, e, d0), (c1, e, d1), (a1, q, b1)], 0.85)):
                S.plaque(bande, "pierre_taille", [(0, 0), (0, 0.1), (l, 0.1), (l, 0)], 0.45, us)
        else:
            S.plaque([(a0, -e, b0), (a0, e, b0), (a1, e, b1), (a1, -e, b1)], "pierre_taille", [(0, 0), (0, 0.13), (l, 0.13), (l, 0)], 0.45, 0.3)
    if n < 2:
        S.ajouter(_croix_pattee(n, 0.185, 0.026, graine + 5).tourner(math.pi / 2, "x"), (0, -e, zc))
        # La mousse et le lichen, à cheval sur la tête de la pierre : leur bord s'émiette, leurs bouts se perdent.
        for q, (t, w, h, nom) in enumerate(((1.95, 0.95, 0.085, "feuille_sombre"), (0.80, 0.55, 0.050, "feuille_vigne"), (2.95, 0.42, 0.045, "feuille_sombre")) if n == 0 else ((1.8, 1.2, 0.08, "feuille_sombre"),)):
            m_ = 14 if n == 0 else 4
            bord = [[(0.55 + 0.45 * random.Random(graine + 90 + q + 7 * a + c).random()) * math.sin(math.pi * a / m_) ** 0.6 for a in range(m_ + 1)] for c in (0, 1)]

            def mousse(u, v, t=t, w=w, h=h, bord=bord, m_=m_):
                a, angle = round(u * m_), t - w * (u - 0.5)
                part = 1 - 2 * v  # de 1, devant, à -1, derrière
                descend = h * bord[0 if part > 0 else 1][a] * max(0.0, abs(part) - 0.5) * 2
                y = -math.copysign(min(1.0, abs(part) * 2), part) * (e + 0.008) if part else 0.0
                rayon = r + (0.004 + 0.012 * (abs(part) < 0.4)) * math.sin(math.pi * u) ** 0.5 - descend
                return v3(rayon * math.cos(angle), y, zc + rayon * math.sin(angle))
            _peau(S, 0, nom, mousse, m_, 4, None, graine + 9, 0.35, dessous=False, uv=lambda u, v: (0.1 + 0.8 * u, 0.2 + 0.5 * v))
    F.ajouter(S.tourner(math.radians(-7), "x").tourner(math.radians(4), "y"), (0.0, 0.78, 0.0))
    if n < 2:
        _pierre_usee(F, n, -0.13, 0.14, -0.94, -0.83, -0.32, 0.17, graine + 20, 0.01, vers=0)  # la borne du pied
        for k in range(14 if n == 0 else 6):
            t = 2.4 * k
            q = math.sqrt((k + 0.5) / 14)
            _herbe(F, n, (0.27 * q * math.cos(t), -0.10 + 0.74 * q * math.sin(t), 0.09 * (1 - q * q) - 0.01), 0.085, 0.24, graine + 30 + k, "feuille_vigne" if k % 3 else "feuille", 7)
        _bouquet(F, n, (0.10, 0.52, 0.06), 0.06, graine + 60)


def inscrire(inscrire_une):
    for f in (etal_poisson, etal_fromage, etal_poterie, etal_boucher, etal_epices, etal_fripier, etal_a_terre_0, etal_a_terre_1, table_de_changeur, balance, ballots, tonneaux_en_pile, coffre, sacs_en_tas,
              chariot_bache, charrette_de_tonneaux, pilori, mat_de_foire, treteaux, guirlande, linge_de_rue,
              cuve_de_tan, pile_de_planches, pile_de_troncs, tas_de_charbon, meule_a_aiguiser, roues_de_charron, pots_au_sechage,
              filets, barque, barque_retournee, lavoir, ponton, escalier_de_berge,
              cabane_0, cabane_1, tente, feu_de_camp, tas_d_ordures, charrette_cassee,
              montoir, barre_d_attache, litiere, niche, calvaire, oratoire, tombe_0, tombe_1, tombe_2):
        inscrire_une(f.__name__, "rues", 0, f)
    for k, couleur in enumerate(("guede", "garance", "gaude")):
        inscrire_une(f"cuve_de_teinture_{k}", "rues", 0, cuve_de_teinture, couleur=couleur)
        inscrire_une(f"rame_a_drap_{k}", "rues", 0, rame_a_drap, couleur=couleur)
    for k in range(2):
        inscrire_une(f"peau_tendue_{k}", "rues", 0, peau_tendue, sorte=k)
    for k, (livree, frange) in enumerate((("livree_azur", "gaude"), ("livree_or", "charbon"), ("livree_gueules", "ecru"))):
        inscrire_une(f"banniere_{k}", "rues", 0, banniere, livree=livree, frange=frange)
        inscrire_une(f"tenture_{k}", "rues", 0, tenture, livree=livree, frange=frange)
