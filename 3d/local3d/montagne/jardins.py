"""Les jardins : planches de légumes, haies taillées, treilles, lierres, abris des bêtes, et ce qu'on y laisse.

Même repère que `details.py`. Un module qui se répète en ligne couvre une travée d'un mètre cinquante, de x = -0,75 à 0,75 :
ses buttes, ses lattes et ses brins finissent là où commencent ceux du suivant.

Une feuille qui tombe porte l'usure `CADUQUE` et une variation à elle : le jeu l'ôte l'hiver, et la pièce tient alors par son
bois, ses rames et sa terre. Son canal « intérieur » dit de combien le vent agite sa pointe.
"""

from __future__ import annotations

import math
import random

import numpy as np

import geometrie as g
from details import CADUQUE, case
from geometrie import v3
from sculpture import fuseau, lame, replier

DEMI = 0.75  # la demi-largeur d'un module
SOL = -0.30  # ce qui touche terre descend jusque-là : le sol d'un jardin penche


# ---------- La terre ----------

def _bruit(graine, periode=2 * DEMI, serre=1.0):
    """Une ondulation douce, entre -1 et 1 environ, qui se répète en x tous les `periode` mètres."""
    t, ondes = random.Random(graine), []
    for k in range(7):
        m = t.choice((1, 1, 2, 2, 3, 4)) if k < 5 else t.choice((5, 6, 7))
        ondes.append((2 * math.pi * m / periode * t.choice((-1, 1)), t.uniform(2.5, 11) * t.choice((-1, 1)) * serre, t.uniform(2.5, 11) * t.choice((-1, 1)) * serre, t.uniform(0, 6.3), 1 / (1 + 0.35 * m)))
    total = sum(o[-1] for o in ondes)
    return lambda x, y, z=0.0: 1.6 * sum(p * math.sin(a * x + b * y + c * z + d) for a, b, c, d, p in ondes) / total


def _nappe(F, grille, nom, variation=0.5, mailles=(6, 6), dep=(0, 0), usure=0.0, lisse=True, ferme=False, metres=None):
    """Une surface tendue sur une grille de points : ses rangs montent, ses points vont vers la droite pour qui la regarde du
    dehors. Une case de la planche y couvre `mailles` pas, puis revient sur ses pas : rien ne s'y coupe. `ferme` : chaque
    rang fait un tour. `metres` : `nom` est alors une matière entière ; un couple dit ce qu'y vaut chaque pas, une fonction
    y lit chaque point."""
    ids = [[F.sommet(p) for p in ligne] for ligne in grille]
    k = len(ids[0])
    for j in range(len(ids) - 1):
        for i in range(k if ferme else k - 1):
            quatre = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))
            coins = [ids[a][b % k] for a, b in quatre]
            if callable(metres):
                uv = [metres(F.points[c]) for c in coins]
            elif metres:
                uv = [(b * metres[0] + dep[0], a * metres[1] + dep[1]) for a, b in quatre]
            else:
                uv = [case(nom, replier((b + dep[0]) / mailles[0]), replier((a + dep[1]) / mailles[1])) for a, b in quatre]
            F.face(coins, nom if metres else "couleurs", uv, variation, usure, lisse)
    return ids


def _terre(F, n, haut, y0, y1, x0=-DEMI, x1=DEMI, pas=((16, 12), (6, 4), (2, 2)), nom="drap_brun", variation=0.2, bouts=True, grain=0.011, mottes=9, graine=0):
    """Une butte de terre : `haut(x, y)` sur un rectangle, et ses côtés qui s'enfoncent dans le sol. De près, elle est
    grumeleuse et porte quelques mottes. `nom` en change le dessus : de l'herbe, des fleurs. `bouts` ferme ses deux bouts."""
    nx, ny = pas[n]
    fin, t = _bruit(graine + 77, x1 - x0, 3.0), random.Random(graine + 5)
    h = (lambda x, y: haut(x, y) + grain * fin(x, y)) if n == 0 and grain else haut
    dessus = [[v3(x, y, h(x, y)) for x in np.linspace(x0, x1, nx + 1)] for y in np.linspace(y0, y1, ny + 1)]
    m = (max(1, nx // 2), max(1, ny // 2))
    _nappe(F, dessus, nom, variation, m)
    cotes = [dessus[0], dessus[-1][::-1]]
    if bouts:
        cotes += [[l[0] for l in dessus][::-1], [l[-1] for l in dessus]]
    for bord in cotes:
        _nappe(F, [[p * (1, 1, 0) + (0, 0, SOL) for p in bord], bord], "drap_brun", 0.2, (m[0], 1))
    for _ in range(mottes if n == 0 else 0):
        x, y, r = t.uniform(x0 + 0.05, x1 - 0.05), t.uniform(y0 + 0.06, y1 - 0.06), t.uniform(0.016, 0.034)
        _fruit(F, (x, y, h(x, y) + r * 0.25), r, nom, 1, t, 0.0, 0.7)


# ---------- Les feuilles, les tiges et les fruits ----------

def _feuille(F, pied, vers, dessus, long_, large, t, nom="feuille", usure=0.0, pli=0.14, tombe=0.18, envers=False, vent=0.12, variation=None, seule=True):
    """Une feuille : deux pans pliés sur la nervure, la pointe qui retombe. `vers` : où va la pointe ; `dessus` : ce qu'elle
    montre. `envers` ajoute son dessous. Pas `seule` : elle en vaut plusieurs, et n'a pas de nervure à elle."""
    p, d = v3(*pied), g.unitaire(v3(*vers))
    haut = v3(*dessus)
    haut = haut - d * float(haut @ d)
    haut = g.unitaire(haut) if float(np.linalg.norm(haut)) > 1e-3 else g.unitaire(np.cross(d, v3(0.3, 1, 0.2)))
    w, m, bout = np.cross(d, haut) * large / 2, p + d * long_ * 0.42 + haut * large * pli, p + d * long_ - haut * long_ * tombe
    variation = t.random() if variation is None else variation
    if nom == "feuille" and seule:
        uv = ((0.5, 0.03), (0.93, 0.42), (0.5, 0.97), (0.07, 0.42))
    else:
        c = 0.17 if long_ < 0.25 else 0.33
        a, b = t.uniform(c, 1 - c), t.uniform(c, 1 - c)
        uv = ((a, b - c), (a + c, b), (a, b + c), (a - c, b))
    for sens in (1, -1) if envers else (1,):
        o = haut * (0.0 if sens > 0 else -0.004)
        i = [F.sommet(q + o) for q in (p, m + w, bout, m - w)]
        for ordre, souple in (((0, 1, 2), (0, 0.5, 1)), ((0, 2, 3), (0, 1, 0.5))):
            F.interieur = tuple(vent * s for s in souple[::sens])
            F.face([i[k] for k in ordre[::sens]], "couleurs", [case(nom, *uv[k]) for k in ordre[::sens]], variation, usure, True)
    F.interieur = 0.0


def _semer(F, n, combien, ou, taille, t, noms, usure=0.0, large=0.85, **options):
    """Des feuilles semées par `ou(k)`, qui rend un point, la direction de la pointe et celle du dessus pour k de 0 à 1, ou
    rien. De loin, moins nombreuses et plus grandes."""
    k = (combien, max(6, combien // 5), max(3, combien // 16))[n]
    for i in range(k):
        pose = ou((i + 0.5) / k)
        if pose is None:
            continue
        p, vers, dessus = pose
        nom, e = t.choice(noms), t.uniform(0.75, 1.2) * taille * (1.0, 2.1, 3.3)[n]
        _feuille(F, p, vers, dessus, e, e * large, t, nom, usure, seule=n == 0, **options)


def _voile(F, sur, nu, nv, plein, t, mailles=(4, 4), noms=("feuille_sombre",), deux=True, teintes=(0.35, 0.7), bouge=0.32):
    """Le fond d'un feuillage : une nappe trouée, au bord déchiré. `sur(u, v)` en donne les points, `plein(u, v)` dit où elle
    existe. Ses nœuds hésitent, sauf aux deux bouts, qui joignent le voisin. Chaque triangle a sa variation : l'hiver les ôte
    un à un."""
    P = [[sur((i + (t.uniform(-bouge, bouge) if 0 < i < nu else 0)) / nu, (j + (t.uniform(-bouge, bouge) if 0 < j < nv else 0)) / nv) for i in range(nu + 1)] for j in range(nv + 1)]
    trois = []
    for j in range(nv):
        for i in range(nu):
            a, b, c, d = (j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)
            for q in ((a, b, c), (a, c, d)) if (i + j) % 2 else ((a, b, d), (b, c, d)):
                if plein(sum(k[1] for k in q) / 3 / nu, sum(k[0] for k in q) / 3 / nv):
                    trois.append((q, t.uniform(*teintes), t.choice(noms)))
    for sens in (1, -1) if deux else (1,):
        ids = {}
        for q, teinte, nom in trois:
            for c in q:
                if c not in ids:
                    ids[c] = F.sommet(P[c[0]][c[1]])
            F.face([ids[c] for c in q[::sens]], "couleurs", [case(nom, replier(b / mailles[0]), replier(a / mailles[1])) for a, b in q[::sens]], teinte, CADUQUE, True)


def _pend(t, dehors, tombe=0.55, ecart=0.35):
    """Comment se tient une feuille sur sa tige : la pointe pend, le dessus se tourne vers `dehors` et vers le ciel."""
    d = g.unitaire(v3(*dehors))
    travers = np.cross(v3(0, 0, 1), d)
    return travers * t.uniform(-1.0, 1.0) + d * t.uniform(0.15, 0.5) - v3(0, 0, t.uniform(0.0, 2 * tombe)), d + v3(0, 0, 0.55) + v3(*(t.uniform(-ecart, ecart) for _ in range(3)))


def _ruban(F, axe, larges, dessus, nom, variation, usure=0.0, uv=(0.08, 0.92, 0.03, 0.97), deux=True, vent=0.0, creux=0.0):
    """Une feuille en lanière le long d'un axe : `larges` en donne la largeur à chaque point, `creux` relève ses bords."""
    p = [v3(*q) for q in axe]
    haut, rangs = v3(*dessus), []
    for k, q in enumerate(p):
        d = g.unitaire(p[min(k + 1, len(p) - 1)] - p[max(k - 1, 0)])
        h = haut - d * float(haut @ d)
        h = g.unitaire(h) if float(np.linalg.norm(h)) > 1e-3 else v3(0, -1, 0)
        w = np.cross(d, h) * larges[k] / 2
        rangs.append((q - w + h * creux * larges[k], q + w + h * creux * larges[k]))
    for sens in (1, -1) if deux else (1,):
        ids = [[F.sommet(q) for q in rang] for rang in rangs]
        for k in range(len(p) - 1):
            a, b = (uv[2] + (uv[3] - uv[2]) * q / (len(p) - 1) for q in (k, k + 1))
            coins = ((ids[k][0], uv[0], a, k), (ids[k][1], uv[1], a, k), (ids[k + 1][1], uv[1], b, k + 1), (ids[k + 1][0], uv[0], b, k + 1))[::sens]
            F.interieur = tuple(vent * (c[3] / (len(p) - 1)) ** 2 for c in coins) if vent else 0.0
            F.face([c[0] for c in coins], "couleurs", [case(nom, c[1], c[2]) for c in coins], variation, usure, True)
    F.interieur = 0.0


def _touffe(F, c, r, h, brins, nom, t, usure=0.0, large=0.02, courbe=0.5, segments=2, uv=(0.1, 0.9, 0.03, 0.97), vent=0.1, deux=True, epi=None):
    """Des brins qui partent d'un pied, montent et s'ouvrent. `epi=(case, longueur, rayon)` en coiffe chacun."""
    c = v3(*c)
    for k in range(brins):
        a, e, f = 2 * math.pi * (k + t.uniform(-0.3, 0.3)) / brins * 2.4, t.uniform(0.25, 1.0), t.uniform(0.75, 1.1)
        d = v3(math.cos(a), math.sin(a), 0)
        axe = [c + d * r * 0.12 + d * r * e * (s ** (1 + courbe)) + v3(0, 0, h * f * (s - 0.22 * courbe * e * s * s)) for s in (q / segments for q in range(segments + 1))]
        _ruban(F, axe, [large * (0.8 if s == 0 else 1.0 if s < segments else 0.0) for s in range(segments + 1)], d * 0.4 + v3(-d[1], d[0], 0.6), nom, t.random(), usure, uv, deux, vent)
        if epi:
            quoi, l, rayon = epi
            u = g.unitaire(axe[-1] - axe[-2])
            w, m, teinte = v3(-d[1], d[0], 0) * rayon, axe[-1] + u * l * 0.05, t.random()
            for q in ((axe[-1] - u * l * 0.45, m + w, axe[-1] + u * l * 0.6, m - w), (axe[-1] - u * l * 0.45, m - w, axe[-1] + u * l * 0.6, m + w)):
                F.plaque(q, "couleurs", [case(quoi, 0.5, 0.72), case(quoi, 0.7, 0.85), case(quoi, 0.5, 1.0), case(quoi, 0.3, 0.85)], teinte, usure, True)


def _serpente(a, b, k, ecart, t):
    """De a à b en k segments qui hésitent : une branche, un sarment."""
    a, b = v3(*a), v3(*b)
    return [a + (b - a) * q / k + (v3(*(t.uniform(-ecart, ecart) for _ in range(3))) if 0 < q < k else 0) for q in range(k + 1)]


def _lisser(points, k=2):
    """Une ligne brisée rendue souple : k pas entre deux points, et la courbe passe par chacun d'eux."""
    p, sortie = [v3(*q) for q in points], []
    for i in range(len(p) - 1):
        a, b, c, d = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, len(p) - 1)]
        for q in range(k):
            s = q / k
            sortie.append(0.5 * (2 * b + (c - a) * s + (2 * a - 5 * b + 4 * c - d) * s * s + (3 * b - a - 3 * c + d) * s ** 3))
    return sortie + [p[-1]]


def _bois(F, points, r0, r1, n, graine, couche="rondins", cotes=None, variation=None, souple=False):
    """Un cep, une branche, un sarment : une tige de bois qui s'amincit. `souple` : de près, ses coudes s'arrondissent."""
    points = (_lisser(points) if souple else points) if n == 0 else points[::2] + ([points[-1]] if len(points) % 2 == 0 else []) if n == 1 else [points[0], points[-1]]
    k = len(points) - 1
    g.tube(F, points, [r0 + (r1 - r0) * q / k for q in range(k + 1)], cotes or (6 if r0 > 0.02 else 4, 4, 3)[n], couche, graine=graine, bouts=(False, r1 > 0.006), variation=variation)


def _fruit(F, c, r, nom, n, t, usure=0.0, aplati=0.92):
    """Un fruit : une boule dont la couleur fait le tour."""
    k, m = ((7, 4), (4, 3), (3, 2))[n]
    c, dep, teinte = v3(*c), t.uniform(0, 6.3), t.random()
    ronds = [[F.sommet(c + (r * math.cos(q) * math.cos(dep + 2 * math.pi * i / k), r * math.cos(q) * math.sin(dep + 2 * math.pi * i / k), r * aplati * math.sin(q))) for i in range(k)]
             for q in (-1.25 + 2.5 * j / (m - 1) for j in range(m))]
    for j in range(m - 1):
        for i in range(k):
            q = (i + 1) % k
            u0, u1 = replier(2 * i / k), replier(2 * (i + 1) / k)
            F.face((ronds[j][i], ronds[j][q], ronds[j + 1][q], ronds[j + 1][i]), "couleurs", (case(nom, u0, j / m), case(nom, u1, j / m), case(nom, u1, (j + 1) / m), case(nom, u0, (j + 1) / m)), teinte, usure, True)
    F.face(ronds[-1], "couleurs", [case(nom, 0.5 + 0.1 * math.cos(2 * math.pi * i / k), 0.9 + 0.08 * math.sin(2 * math.pi * i / k)) for i in range(k)], teinte, usure, True)


def _grappe(F, attache, h, r, n, t, usure=CADUQUE):
    """Une grappe noire : un cône bosselé, un grain par sommet."""
    a, k = v3(*attache), (6, 4, 3)[n]
    rangs = ((0.0, 0.35), (0.16, 1.0), (0.45, 0.88), (0.75, 0.55), (1.0, 0.12)) if n == 0 else ((0.0, 0.6), (0.35, 1.0), (1.0, 0.1))
    teinte = t.uniform(0.0, 0.15)
    ronds = [[F.sommet(a + (r * f * e * math.cos(q), r * f * e * math.sin(q), -h * z)) for i in range(k) for q in (2 * math.pi * (i + 0.5 * (j % 2)) / k,) for e in (t.uniform(0.82, 1.16),)] for j, (z, f) in enumerate(rangs)]
    for j in range(len(ronds) - 1):
        for i in range(k):
            q = (i + 1) % k
            F.face((ronds[j + 1][i], ronds[j + 1][q], ronds[j][q], ronds[j][i]), "couleurs", (case("navet", i / k, 0.80), case("navet", (i + 1) / k, 0.80), case("navet", (i + 1) / k, 1.0), case("navet", i / k, 1.0)), teinte, usure, n > 0)


def _fleur(F, c, vers, r, nom, t, usure=CADUQUE, coeur="gaude", petales=6, creux=0.35):
    """Une fleur ouverte : une étoile creuse et son cœur."""
    c, d = v3(*c), g.unitaire(v3(*vers))
    e1 = g.unitaire(np.cross(d, v3(0.2, 0.9, 0.37)))
    e2, dep, teinte = np.cross(d, e1), t.uniform(0, 6.3), t.random()
    bords = [c + (e1 * math.cos(dep + math.pi * i / petales) + e2 * math.sin(dep + math.pi * i / petales)) * r * (1.0 if i % 2 == 0 else 0.62) + d * r * creux for i in range(2 * petales)]
    uv = (case(nom, 0.5, 0.35), case(nom, 0.35, 0.6), case(nom, 0.5, 0.75), case(nom, 0.65, 0.6))
    for sens, recul in ((1, 0.0), (-1, 0.003)):  # le dessus, puis le dessous des pétales
        fond, tour = F.sommet(c - d * recul), [F.sommet(q - d * recul) for q in bords]
        for i in range(petales):
            F.face((fond, tour[(2 * i - 1) % (2 * petales)], tour[2 * i], tour[2 * i + 1])[::sens], "couleurs", uv[::sens], teinte * (1.0 if sens > 0 else 0.6), usure, True)
    if coeur:
        F.plaque([c + d * r * creux * 0.55 + (e1 * math.cos(q) + e2 * math.sin(q)) * r * 0.3 for q in (2 * math.pi * i / 5 for i in range(5))], "couleurs", [case(coeur, 0.5 + 0.1 * math.cos(1.26 * i), 0.5 + 0.1 * math.sin(1.26 * i)) for i in range(5)], teinte, usure)


def _rose(F, c, vers, r, nom, n, t, usure=CADUQUE):
    """Une rose : deux couronnes de pétales emboîtées, la seconde plus serrée. De loin, une seule."""
    c, d = v3(*c), g.unitaire(v3(*vers))
    e1 = g.unitaire(np.cross(d, v3(0.2, 0.9, 0.37)))
    e2, teinte = np.cross(d, e1), t.random()
    for rayon, fond, bord, k in ((1.0, -0.35, 0.18, 6), (0.62, 0.0, 0.42, 5))[:2 if n == 0 else 1]:
        dep = t.uniform(0, 6.3)
        bas, haut = F.sommet(c + d * r * fond), F.sommet(c + d * r * (0.36 if rayon < 1 or n else 0.1))
        tour = [F.sommet(c + (e1 * math.cos(q) + e2 * math.sin(q)) * r * rayon * t.uniform(0.86, 1.12) + d * r * bord) for q in (dep + 2 * math.pi * i / k for i in range(k))]
        for i in range(k):
            j = (i + 1) % k
            F.face((tour[i], tour[j], haut), "couleurs", (case(nom, 0.2, 0.3), case(nom, 0.6, 0.3), case(nom, 0.4, 0.8)), teinte * (0.75 if rayon < 1 else 1.0), usure, n > 0)
            if rayon == 1.0:
                F.face((tour[j], tour[i], bas), "couleurs", (case(nom, 0.6, 0.3), case(nom, 0.2, 0.3), case(nom, 0.4, 0.8)), teinte * 0.5, usure, True)


def _brin(F, p, vers, l, large, variation=0.95, couche="chaume"):
    """Un brin de paille ou de foin, vu des deux côtés."""
    p, d = v3(*p), g.unitaire(v3(*vers))
    w = np.cross(d, v3(0.13, 0.21, 1.0))
    w = (g.unitaire(w) if float(np.linalg.norm(w)) > 1e-3 else v3(1, 0, 0)) * large / 2
    for a, b in ((p - w, p + w), (p + w, p - w)):
        F.plaque([a, b, p + d * l], couche, [(0.3, 0), (0.3 + large, 0), (0.3 + large / 2, l)], variation, 0.0, True)


# ---------- La pierre et l'osier ----------

def _caillou(F, c, r, n, graine, couche="pierre_taille", variation=None):
    """Une pierre brute : un galet anguleux, plus plat dessous, un peu de guingois. `r` : ses trois demi-axes."""
    t = random.Random(graine)
    k, m = ((7, 4), (5, 3), (4, 2))[n]
    c, r = v3(*c), v3(*r)
    v, du, dv = t.random() if variation is None else variation, t.uniform(0, 4), t.uniform(0, 4)
    dep, penche = t.uniform(0, 6.3), (t.uniform(-0.22, 0.22), t.uniform(-0.22, 0.22))
    ronds = []
    for j in range(m):
        q = -0.95 + 2.05 * j / (m - 1)
        cq, sq = math.cos(q) ** 0.55, math.copysign(abs(math.sin(q)) ** 0.85, q)
        ronds.append([F.sommet(c + r * (cq * math.cos(a) * e + penche[0] * sq, cq * math.sin(a) * e + penche[1] * sq, sq * t.uniform(0.88, 1.08))) for i in range(k) for a in (dep + 2 * math.pi * (i + t.uniform(-0.2, 0.2)) / k,) for e in (t.uniform(0.8, 1.12),)])
    tour, haut = 2 * math.pi * max(r[0], r[1]), 2 * r[2]
    for j in range(m - 1):
        for i in range(k):
            q = (i + 1) % k
            F.face((ronds[j][i], ronds[j][q], ronds[j + 1][q], ronds[j + 1][i]), couche, ((tour * i / k + du, haut * j / m + dv), (tour * (i + 1) / k + du, haut * j / m + dv), (tour * (i + 1) / k + du, haut * (j + 1) / m + dv), (tour * i / k + du, haut * (j + 1) / m + dv)), v, 0.25, True)
    F.face(ronds[-1], couche, [(F.points[i][0] + du, F.points[i][1] + dv) for i in ronds[-1]], v, 0.35, True)


def _pan(F, coins, dehors, couche, variation=0.5, usure=0.0, uv=None, lisse=False):
    """Un pan plat tourné vers `dehors`, sa texture en mètres le long de son premier bord."""
    p = [v3(*c) for c in coins]
    normale = g.unitaire(sum(np.cross(a, b) for a, b in zip(p, p[1:] + p[:1])))
    if uv is None:
        e = g.unitaire(p[1] - p[0])
        f = np.cross(normale, e)
        uv = [(float((q - p[0]) @ e), float((q - p[0]) @ f)) for q in p]
    if float(normale @ v3(*dehors)) < 0:
        p, uv = p[::-1], list(uv)[::-1]
    F.plaque(p, couche, uv, variation, usure, lisse)


def _couronne(F, n, r1, r0, z0, z1, k, graine, faces, dephase=0.0, biseau=0.03, jeu=0.014, bosse=0.03, variation=None):
    """Une assise ronde de k pierres, de rayon `r1` dehors et `r0` dedans : chacune se taille de face, puis se tourne à sa
    place. `bosse` en fait une assise de pierres mal dressées."""
    t = random.Random(graine)
    h = math.pi / k - 0.003 / r1
    for i in range(k):
        K, e = g.Forme(), t.uniform(-bosse, bosse)
        coins = {(a, j, q): (rayon * math.sin(h) * (2 * a - 1), -rayon * math.cos(h), z + (t.uniform(-0.02, 0.02) if bosse and q else 0.0)) for a in (0, 1) for j, rayon in ((0, r1 + e), (1, r0)) for q, z in ((0, z0), (1, z1))}
        g.pierre(K, coins, n, graine + i, faces=faces, biseau=biseau, jeu=jeu, variation=t.uniform(0.3, 0.85) if variation is None else variation)
        F.ajouter(K.tourner(2 * math.pi * (i + dephase) / k, "z"))


def _clayon(F, n, y, h, graine, sens, z0=0.0, brins=5, x0=-DEMI, x1=DEMI):
    """Des brins d'osier tressés entre des piquets, le long de x : une bordure, une claie. `sens` : -1 s'il regarde -y."""
    t = random.Random(graine)
    if n:
        k, e = (2, 0.018) if n == 1 else (1, 0.003)
        for i in range(k):
            a, b = x0 + (x1 - x0) * i / k, x0 + (x1 - x0) * (i + 1) / k
            for s in (sens, -sens):
                _pan(F, [(a, y + s * e, z0 - 0.05), (b, y + s * e, z0 - 0.05), (b, y + s * e, z0 + h), (a, y + s * e, z0 + h)], (0, s, 0), "rondins", 0.25, 0.0, [(-0.05, a), (-0.05, b), (h, b), (h, a)])
        if n == 1:
            _pan(F, [(x0, y - e, z0 + h), (x1, y - e, z0 + h), (x1, y + e, z0 + h), (x0, y + e, z0 + h)], (0, 0, 1), "rondins", 0.45, 0.0, [(0, x0), (0, x1), (2 * e, x1), (2 * e, x0)])
        return
    pas = 0.375
    debut, m = x0 + pas / 2, round((x1 - x0) / pas * 2)
    for k in range(m // 2):
        x = debut + pas * k
        g.tube(F, [(x, y, z0 - 0.3), (x + t.uniform(-0.015, 0.015), y + t.uniform(-0.01, 0.01), z0 + h + t.uniform(0.02, 0.09))], [0.021, 0.015], 5, "rondins", graine=graine + k, bouts=(False, True))
    r = h / brins * 0.56
    for k in range(brins):
        z, s = z0 + (h - 0.01) * (k + 0.4) / brins, 1 if k % 2 else -1
        pts = [(x, y + s * 0.025 * math.cos(math.pi * (x - debut) / pas), z + (t.uniform(-0.007, 0.007) if 0 < j < m else 0)) for j in range(m + 1) for x in (x0 + (x1 - x0) * j / m,)]
        g.tube(F, pts, [r] * (m + 1), 4, "rondins", graine=graine + 10 + k, bouts=(True, True))


def _planches_de_bord(F, n, y, h, graine, sens):
    """Une bordure de vieilles planches, un piquet à leur rencontre."""
    t = random.Random(graine)
    if n == 2:
        g.planche(F, (-DEMI, y, h / 2 - 0.04), (DEMI, y, h / 2 - 0.04), h + 0.08, 0.035, 2, graine, dehors=(0, sens, 0), couche="poutre", dos=True, variation=0.5)
        return
    x, z = t.uniform(-0.22, 0.22), t.uniform(-0.015, 0.02)
    for k, (a, b) in enumerate((((-DEMI, y, h / 2 - 0.04), (x, y, h / 2 - 0.04 + z)), ((x + 0.006, y, h / 2 - 0.045 - z * 0.5), (DEMI, y, h / 2 - 0.04)))):
        g.planche(F, a, b, h + 0.08, 0.032, n, graine + k, dehors=(0, sens, 0), couche="poutre", dos=True)
    g.tube(F, [(x, y + sens * 0.036, SOL), (x + 0.01, y + sens * 0.038, h + 0.05)], [0.024, 0.018], 5 if n == 0 else 4, "rondins", graine=graine + 5, bouts=(False, True))


def _pierres_de_bord(F, n, y, h, graine):
    """Une bordure de pierres brutes, à demi enterrées."""
    t = random.Random(graine)
    k = (6, 4, 2)[n]
    for i in range(k):
        x = -DEMI + 2 * DEMI * (i + 0.5) / k
        _caillou(F, (x, y + t.uniform(-0.015, 0.015), h * 0.32), (DEMI / k * t.uniform(0.94, 1.06), t.uniform(0.06, 0.085), h * t.uniform(0.55, 0.85)), min(2, max(1, n)), graine + i)


# ---------- Les planches du potager ----------

def _motte(F, c, r, h, nom, variation, usure=0.0):
    """Une touffe basse vue de loin : cinq pans et une pointe."""
    c = v3(*c)
    tour, haut = [F.sommet(c + (r * math.cos(q), r * math.sin(q), 0.02)) for q in (2 * math.pi * i / 5 for i in range(5))], F.sommet(c + (0, 0, h))
    for i in range(5):
        F.face((tour[i], tour[(i + 1) % 5], haut), "couleurs", (case(nom, 0.1, 0.1), case(nom, 0.9, 0.1), case(nom, 0.5, 0.9)), variation, usure, True)


def _chou(F, n, c, r, graine, usure=0.0):
    """Un chou pommé : sa pomme, puis des feuilles de plus en plus ouvertes."""
    t, c = random.Random(graine), v3(*c)
    if n == 2:
        _motte(F, c, 1.15 * r, 1.05 * r, "chou", 0.5, usure)
        return
    _fruit(F, c + (0, 0, r * 0.62), r * 0.50, "chou", n, t, usure, 1.05)
    for combien, axe, larges, nom in ((5, ((0.22, 0.12), (0.60, 0.50), (0.52, 1.05)), (0.5, 1.02, 0.62), "chou"), (6, ((0.2, 0.05), (0.80, 0.34), (1.18, 0.30)), (0.45, 1.10, 0.66), "feuille"))[0 if n == 0 else 1:]:
        dep = t.uniform(0, 6.3)
        for k in range(combien):
            a, f = dep + 2 * math.pi * (k + t.uniform(-0.2, 0.2)) / combien, t.uniform(0.86, 1.12)
            d = v3(math.cos(a), math.sin(a), 0)
            pts = [c + d * r * x * f + (0, 0, r * z * (f if q else 1)) for q, (x, z) in enumerate(axe)]
            if n:
                pts = pts[::2]
            _ruban(F, pts, [r * w for w in (larges if n == 0 else larges[1:])], v3(0, 0, 1) - d * 0.9, nom, t.uniform(0.35, 1.0), usure, deux=n == 0, creux=0.10)


def planche_chou(F, n, graine):
    """Deux rangs de choux pommés sur une butte bordée d'osier."""
    b = _bruit(graine)
    haut = lambda x, y: 0.05 + 0.10 * (1 - (y / 0.55) ** 2) + 0.022 * b(x, y)
    _terre(F, n, haut, -0.5, 0.5, graine=graine)
    for s in (-1, 1):
        _clayon(F, n, s * 0.52, 0.17, graine + s, s)
    for k in range(8):
        x, y = -DEMI + 0.375 * (k // 2 + 0.5) + (0.05 if k % 2 else -0.05) * (1 if 0 < k // 2 < 3 else 0.2), (0.24 if k % 2 else -0.24)
        _chou(F, n, (x, y, haut(x, y) - 0.01), (0.175, 0.19, 0.16, 0.185, 0.125, 0.18, 0.17, 0.165)[k], graine * 10 + k)


def planche_poireau(F, n, graine):
    """Trois rangs de poireaux buttés, entre des planches."""
    t, b = random.Random(graine), _bruit(graine)
    haut = lambda x, y: 0.075 + 0.035 * math.cos(2 * math.pi * y / 0.32) + 0.018 * b(x, y)
    _terre(F, n, haut, -0.5, 0.5, pas=((16, 12), (4, 6), (1, 2)), graine=graine)
    for s in (-1, 1):
        _planches_de_bord(F, n, s * 0.52, 0.15, graine + 3 * s, s)
    for rang, y in enumerate((-0.32, 0.0, 0.32)):
        if n == 2:  # de loin, un rang en dents de scie
            for k in range(5):
                x, nom = -DEMI + 0.3 * k, "chou" if (k + rang) % 3 == 0 else "feuille"
                bas, pointe = (v3(x, y, 0.09), v3(x + 0.3, y, 0.09)), v3(x + t.uniform(0.09, 0.21), y + t.uniform(-0.08, 0.08), t.uniform(0.46, 0.58))
                for q in ((*bas, pointe), (*bas[::-1], pointe)):
                    F.plaque(q, "couleurs", [case(nom, 0.1, 0.1), case(nom, 0.9, 0.1), case(nom, 0.5, 0.9)], 0.7, 0.0, True)
            continue
        for k in range(7):
            x = -DEMI + 1.5 * (k + 0.5) / 7 + t.uniform(-0.03, 0.03)
            # L'éventail d'un poireau regarde le long du rang ; aux deux bouts il se tourne, pour ne pas sortir de la planche.
            c, a, e = v3(x, y + t.uniform(-0.025, 0.025), haut(x, y) - 0.01), t.uniform(-0.5, 0.5) + (math.pi / 2 if k in (0, 6) or t.random() < 0.35 else 0), t.uniform(0.85, 1.2)
            d, w = v3(math.cos(a), math.sin(a), 0), v3(-math.sin(a), math.cos(a), 0)
            if n == 0:
                fuseau(F, [c, c + (0, 0, 0.13 * e)], [0.022, 0.019], 5, "chou", t.uniform(0.6, 1), ((0.3, 0.2), (0.6, 0.6)), bouts=(False, False))
            for q in range(7 if n == 0 else 3):  # les feuilles s'ouvrent dans un seul plan
                s, h = (1 if q % 2 else -1) * (0.3 + 0.7 * (q // 2) / 3), e * t.uniform(0.85, 1.1)
                p = c + (0, 0, (0.10 + 0.011 * q) * e)
                axe = [p, p + d * s * 0.07 * h + (0, 0, 0.17 * h), p + d * s * 0.17 * h + (0, 0, 0.27 * h) + w * t.uniform(-0.03, 0.03), p + d * s * 0.28 * h + (0, 0, (0.30 - 0.18 * abs(s)) * h) + w * t.uniform(-0.05, 0.05)]
                if n:
                    axe = [axe[0], axe[2]]
                _ruban(F, axe, [0.036, 0.040, 0.032, 0.0] if n == 0 else [0.08, 0.035], v3(0, 0, 1) - d * s * 1.4 + w * 0.3, "feuille", t.uniform(0.0, 0.8), 0.0, vent=0.05)


def planche_feve(F, n, graine):
    """Des fèves grimpées sur leurs rames croisées, deux à deux, sous une perche."""
    t, b = random.Random(graine), _bruit(graine)
    haut = lambda x, y: 0.03 + 0.09 * (1 - (y / 0.55) ** 2) + 0.022 * b(x, y)
    _terre(F, n, haut, -0.5, 0.5, graine=graine)
    for s in (-1, 1):  # un rondin de chaque côté tient la terre
        g.tube(F, [(-DEMI, s * 0.515, 0.02), (0.0, s * 0.525, 0.03), (DEMI, s * 0.515, 0.02)] if n < 2 else [(-DEMI, s * 0.515, 0.02), (DEMI, s * 0.515, 0.02)], [0.05] * (3 if n < 2 else 2), (7, 5, 3)[n], "rondins", graine=graine + s, bouts=(True, True))
    g.tube(F, [(-DEMI, 0.0, 1.70), (0.05, 0.01, 1.685), (DEMI, 0.0, 1.70)] if n < 2 else [(-DEMI, 0.0, 1.70), (DEMI, 0.0, 1.70)], [0.017] * (3 if n < 2 else 2), (6, 4, 3)[n], "rondins", graine=graine + 4, bouts=(True, True))
    rames = []
    for k in range(4):
        x = -DEMI + 0.375 * (k + 0.5)
        for s in (-1, 1) if n < 2 else ((-1) ** k,):
            a = v3(x + t.uniform(-0.04, 0.04), s * 0.36, -0.2)
            c = v3(x + s * 0.02, s * 0.012, 1.68)
            bout = c + (c - a) * t.uniform(0.10, 0.19)
            rames.append((a, bout))
            g.tube(F, [a, (a + bout) / 2 + (t.uniform(-0.02, 0.02), 0, 0), bout] if n == 0 else [a, bout], [0.017, 0.015, 0.011] if n == 0 else [0.017, 0.012], (6, 4, 3)[n], "rondins", graine=graine + 11 * k + s, bouts=(False, n == 0))
    for k, (a, bout) in enumerate(rames):  # la tige s'enroule, sèche l'hiver ; les feuilles, elles, tombent
        d, fin = bout - a, t.uniform(0.80, 0.97)
        tour = lambda f: a + d * (0.13 + (fin - 0.13) * f) + v3(math.cos(f * 17 + k), math.sin(f * 17 + k), 0) * 0.024
        if n == 0:
            g.tube(F, [tour(q / 11) for q in range(12)], [0.006 - 0.0003 * q for q in range(12)], 3, "rondins", graine=graine + 60 + k, bouts=(False, False), variation=0.7)

        def ou(f):
            q = t.uniform(-3.14, 3.14)
            dehors = v3(math.cos(q), math.sin(q), 0)
            return tour(f ** 0.9) + dehors * t.uniform(0.0, 0.07), *_pend(t, dehors, 0.6)
        if n == 2:
            for u in (-1, 1):
                _ruban(F, [a + d * 0.14, a + d * fin], [0.19, 0.13], (0.7 * u, -0.7, 0), ("feuille", "feuille_vigne")[k % 2], t.random(), CADUQUE, vent=0.1)
            continue
        if n == 0:
            _semer(F, n, 33, ou, 0.155, t, ("feuille", "feuille", "feuille_vigne"), CADUQUE, 0.76, envers=True, vent=0.16)
        else:  # à trente mètres, deux fois plus de feuilles deux fois plus petites, chacune d'une seule face : son buisson reste rond
            _semer(F, n, 60, ou, 0.108, t, ("feuille", "feuille", "feuille_vigne"), CADUQUE, 0.76, vent=0.16)
        for q in range(3 if n == 0 else 0):  # les cosses pendent
            p = tour(t.uniform(0.2, 0.85)) + v3(t.uniform(-0.07, 0.07), t.uniform(-0.07, 0.07), 0)
            fuseau(F, [p, p + (0.012, 0, -0.07), p + (0.02, 0, -0.145)], [0.004, 0.012, 0.002], 3, "chou", t.random(), bouts=(False, False), usure=CADUQUE)


HERBES = ("lavande", "sauge", "menthe", "thym", "ciboule", "fenouil")


def _herbe(F, n, c, r, quoi, t):
    """Une touffe d'un simple, reconnaissable à son port. L'hiver il en reste des tiges sèches ; le thym, lui, garde ses
    feuilles."""
    c = v3(*c)
    if n == 2:
        if quoi in ("thym", "sauge", "menthe"):
            _motte(F, c, r, {"thym": 0.15, "sauge": 0.27, "menthe": 0.30}[quoi], "feuille_sombre" if quoi == "thym" else "feuille", 0.6, 0.0 if quoi == "thym" else CADUQUE)
        else:
            nom, h, large, uv = {"lavande": ("navet", 0.40, 0.085, (0.1, 0.9, 0.80, 0.98)), "ciboule": ("feuille", 0.33, 0.10, (0.2, 0.8, 0.1, 0.9)), "fenouil": ("feuille_vigne", 0.74, 0.12, (0.2, 0.8, 0.1, 0.9))}[quoi]
            _touffe(F, c, r, h, 4, nom, t, CADUQUE, large, 0.3, 1, uv)
        return
    e = 1 if n == 0 else 3  # de loin, trois fois moins de brins, trois fois plus larges
    if quoi != "thym" and n == 0:
        for k in range(6):
            a = t.uniform(0, 6.3)
            q = c + v3(math.cos(a), math.sin(a), 0) * r * 0.6 + (0, 0, t.uniform(0.10, 0.24))
            lame(F, [c + (0.006, 0, -0.02), c + (-0.006, 0.005, -0.02), q], "drap_brun", [(0.4, 0.2), (0.5, 0.2), (0.45, 0.8)], 0.6, 0.003)
    if quoi == "lavande":
        _touffe(F, c, r, 0.33, 24 // e, "feuille", t, CADUQUE, 0.008 * e, 0.3, 1, vent=0.10, epi=("navet", 0.13 if n == 0 else 0.2, 0.013 * (1 if n == 0 else 2)))
        _touffe(F, c, r * 1.15, 0.20, 18 // e, "chou", t, CADUQUE, 0.018 * e, 0.6, 1, vent=0.04)
    elif quoi == "ciboule":
        _touffe(F, c, r * 0.8, 0.34, 34 // e, "feuille", t, CADUQUE, 0.012 * e, 0.5, 2 if n == 0 else 1, vent=0.08)
        for k in range(6 if n == 0 else 0):
            a, h = t.uniform(0, 6.3), t.uniform(0.33, 0.40)
            q = c + v3(math.cos(a) * r * 0.5, math.sin(a) * r * 0.5, h)
            _ruban(F, [c, q], [0.008, 0.006], (0.3, -1, 0), "feuille", 0.8, CADUQUE)
            _fruit(F, q, 0.024, "navet", 1, t, CADUQUE)
    elif quoi == "fenouil":
        _touffe(F, c, r * 0.8, 0.72, 13 // e, "feuille_vigne", t, CADUQUE, 0.026 * e, 0.4, 3 if n == 0 else 2, vent=0.18)
        _touffe(F, c + (0, 0, 0.18), r * 1.1, 0.36, 16 // e, "feuille_vigne", t, CADUQUE, 0.024 * e, 0.6, 2 if n == 0 else 1, vent=0.14)
        for k in range(5 if n == 0 else 0):  # les ombelles
            a = 1.3 * k + t.uniform(-0.3, 0.3)
            q = c + v3(math.cos(a) * r * 0.5, math.sin(a) * r * 0.5, t.uniform(0.62, 0.80))
            _ruban(F, [c + (0, 0, 0.1), q], [0.012, 0.008], (0.3, -1, 0), "feuille_vigne", 0.6, CADUQUE)
            _fleur(F, q, (math.cos(a) * 0.3, math.sin(a) * 0.3, 1), 0.050, "gaude", t, coeur=None, petales=8, creux=0.30)
    elif quoi == "thym":
        k, m = (9, 3) if n == 0 else (6, 2)
        ronds = [[c + v3(math.cos(a) * r * f * e_, math.sin(a) * r * f * e_, z * t.uniform(0.85, 1.15) - 0.01) for i in range(k) for a in (2 * math.pi * i / k,) for e_ in (t.uniform(0.85, 1.12),)] for f, z in ((1.0, 0.0), (0.88, 0.08), (0.45, 0.13), (0.02, 0.14))[:m] + ((0.02, 0.14),)]
        _nappe(F, ronds, "feuille_sombre", 0.8, (3, 2), ferme=True)
        for q in range(34 if n == 0 else 6):
            a, f = t.uniform(0, 6.3), math.sqrt(t.random())
            d = v3(math.cos(a), math.sin(a), 0)
            _feuille(F, c + d * r * f * 0.9 + (0, 0, 0.13 * (1 - f * f * 0.75)), d + (0, 0, 0.7), v3(0, 0, 1), 0.05 * (1 if n == 0 else 1.9), 0.034 * (1 if n == 0 else 1.9), t, "feuille_sombre" if q % 3 else "feuille", 0.0, vent=0.0)
    else:
        nom = {"sauge": ("chou", "feuille"), "menthe": ("feuille", "feuille_vigne")}[quoi]
        h, taille = (0.28, 0.115) if quoi == "sauge" else (0.32, 0.085)

        def ou(f):
            a, z = f * 34, t.uniform(0.12, 1.0)
            d = v3(math.cos(a), math.sin(a), 0)
            return c + d * r * 0.75 * math.sqrt(t.random()) * (1.15 - 0.4 * z) + (0, 0, h * z), d + (0, 0, 0.35), v3(0, 0, 1) + d * 0.4
        _semer(F, n, 44, ou, taille * 1.08, t, nom, CADUQUE, 0.62, envers=True, vent=0.05)


def planche_herbes(F, n, graine):
    """Des simples mêlés dans une bordure de pierres, quelques-uns avec leur étiquette de bois."""
    t, b = random.Random(graine), _bruit(graine)
    haut = lambda x, y: 0.05 + 0.06 * (1 - (y / 0.55) ** 2) + 0.020 * b(x, y)
    _terre(F, n, haut, -0.48, 0.48, graine=graine)
    for s in (-1, 1):
        _pierres_de_bord(F, n, s * 0.485, 0.14, graine + 40 * s)
    for k, (quoi, x, y) in enumerate((("lavande", -0.55, -0.26), ("menthe", -0.15, -0.30), ("thym", 0.20, -0.28), ("sauge", 0.55, -0.27), ("thym", -0.40, 0.05), ("ciboule", 0.03, 0.02),
                                      ("lavande", 0.40, 0.06), ("fenouil", -0.58, 0.30), ("sauge", -0.18, 0.31), ("menthe", 0.22, 0.32), ("thym", 0.60, 0.30))):
        _herbe(F, n, (x, y, haut(x, y)), t.uniform(0.155, 0.185), quoi, t)
    if n == 0:
        for x, y in ((-0.70, -0.40), (0.02, -0.42), (0.38, -0.41)):
            z = haut(x, y)
            g.planche(F, (x, y, z - 0.08), (x + 0.01, y - 0.01, z + 0.17), 0.055, 0.010, 1, graine + int(x * 90), dehors=(0, -1, 0.2), couche="bois_clair", dos=True)


def planche_fleurs(F, n, graine):
    """Des fleurs de bouquet serrées : lys, soucis, bleuets, giroflées."""
    t, b = random.Random(graine), _bruit(graine)
    haut = lambda x, y: 0.05 + 0.09 * (1 - (y / 0.55) ** 2) + 0.022 * b(x, y)
    _terre(F, n, haut, -0.5, 0.5, graine=graine, pas=((12, 9), (6, 4), (2, 2)), mottes=4)
    for s in (-1, 1):
        _clayon(F, n, s * 0.52, 0.15, graine + 7 * s, s, brins=4)
    if n == 2:
        for y0 in (-0.22, 0.22):
            grille = [[v3(x, y0 + y, haut(x, y0) + z + (0.05 * math.sin(9 * x + 7 * y0) if z > 0.1 else 0)) for x in np.linspace(-0.72, 0.72, 4)] for y, z in ((-0.21, 0.02), (0.0, 0.25), (0.21, 0.02))]
            for j in range(2):
                for i in range(3):
                    nom = "fleurs" if (i + j) % 2 else "feuille"
                    F.plaque([grille[j][i], grille[j][i + 1], grille[j + 1][i + 1], grille[j + 1][i]], "couleurs", [case(nom, 0.02, 0.1), case(nom, 0.98, 0.1), case(nom, 0.98, 0.7), case(nom, 0.02, 0.7)], t.uniform(0.0, 0.8), CADUQUE, True)
        return

    def ou(f):
        x, y = -0.70 + 1.40 * f, t.uniform(-0.42, 0.42)
        a = t.uniform(0, 6.3)
        d = v3(math.cos(a), math.sin(a), 0)
        return v3(x, y, haut(x, y) + 0.24 * t.random() ** 1.6), d + (0, 0, t.uniform(0.2, 1.3)), v3(0, 0, 1)
    _semer(F, n, 190, ou, 0.165, t, ("feuille", "feuille", "feuille_vigne", "feuille_sombre"), CADUQUE, 0.40, envers=True, vent=0.06)
    sortes = (("plume_blanche", 0.062, 0.60, "gaude"), ("gaude", 0.046, 0.36, "cuir"), ("guede", 0.040, 0.48, "guede"), ("garance", 0.048, 0.40, "gaude"), ("soies", 0.044, 0.44, "garance"))
    combien = 36 if n == 0 else 16
    for k in range(combien):
        nom, r, h, coeur = sortes[(k // (3 if n == 0 else 2)) % 5]
        x, y = max(-0.71, min(0.71, -DEMI + 1.5 * (k + 0.5) / combien + t.uniform(-0.03, 0.03))), t.uniform(-0.40, 0.40)
        p = v3(x, y, haut(x, y))
        q = p + v3(t.uniform(-0.06, 0.06), t.uniform(-0.09, 0.03), h * t.uniform(0.8, 1.12))
        if n == 0:
            sec = k % 4 == 0  # quelques tiges sèches tiennent l'hiver
            _ruban(F, [p, (p + q) / 2 + (t.uniform(-0.015, 0.015), 0, 0.02), q], [0.014, 0.012, 0.010], (0.4, -1, 0), "drap_brun" if sec else "feuille", t.random(), 0.0 if sec else CADUQUE, vent=0.10)
            _fleur(F, q, (q - p) + (0, -0.12, 0.10), r, nom, t, coeur=coeur, petales=5 if r < 0.06 else 6)
        else:
            _ruban(F, [p, q], [0.026, 0.018], (0.4, -1, 0), "feuille", t.random(), CADUQUE)
            _fleur(F, q, (0, -0.4, 1), r * 1.7, nom, t, coeur=None, petales=3, creux=0.2)


def planche_nue(F, n, graine):
    """Une planche ratissée qui attend sa graine : quatre sillons, un cordeau entre deux piquets."""
    t, b, fin = random.Random(graine), _bruit(graine), _bruit(graine + 9, serre=3.2)
    haut = lambda x, y: 0.070 + 0.036 * math.cos(2 * math.pi * y / 0.25) + 0.012 * b(x, y) + (0.013 * fin(x, y) if n == 0 else 0)
    _terre(F, n, haut, -0.5, 0.5, pas=((22, 24), (6, 12), (1, 3)), grain=0, mottes=22, graine=graine)
    for s in (-1, 1):
        _planches_de_bord(F, n, s * 0.52, 0.13, graine + 5 * s, s)
    if n == 2:
        return
    for x in (-0.66, 0.66):
        g.tube(F, [(x, -0.125, -0.05), (x * 1.02, -0.13, 0.27)], [0.015, 0.012], 5 if n == 0 else 3, "rondins", graine=graine + int(x * 10))
    if n == 0:
        g.tube(F, [(-0.67, -0.128, 0.215), (0.0, -0.127, 0.195), (0.67, -0.128, 0.215)], [0.004] * 3, 3, "toile", graine=graine, bouts=(False, False), variation=0.9)


def carre_de_simples(F, n, graine):
    """Le carré des simples : quatre planches en croix, un buis taillé sur sa tige au milieu."""
    t = random.Random(graine)
    plantes = (("lavande",) * 4, ("sauge", "thym", "thym", "sauge"), ("ciboule", "fenouil", "fenouil", "ciboule"), ("menthe", "souci", "souci", "menthe"))
    for q, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        cx, cy, d, e = sx * 0.63, sy * 0.63, 0.43, 0.015 if n < 2 else 0.002
        b = _bruit(graine + q, 0.86)
        haut = lambda x, y: 0.09 + 0.05 * (1 - ((x - cx) / d) ** 2) * (1 - ((y - cy) / d) ** 2) + 0.012 * b(x, y)
        _terre(F, n, haut, cy - d, cy + d, cx - d, cx + d, pas=((6, 6), (2, 2), (1, 1)), graine=graine + q, mottes=3)
        for k, (a, c, dehors) in enumerate((((-1, -1), (1, -1), (0, -1, 0)), ((1, -1), (1, 1), (1, 0, 0)), ((1, 1), (-1, 1), (0, 1, 0)), ((-1, 1), (-1, -1), (-1, 0, 0)))):
            z = t.uniform(0.0, 0.02)
            coins = [v3(cx + p[0] * (d + e), cy + p[1] * (d + e), 0.03 + z) for p in (a, c)]
            if n == 2:
                _pan(F, [coins[0] - (0, 0, 0.1), coins[1] - (0, 0, 0.1), coins[1] * (1, 1, 0) + (0, 0, 0.095), coins[0] * (1, 1, 0) + (0, 0, 0.095)], dehors, "poutre", 0.5)
                continue
            g.planche(F, coins[0], coins[1] + (0, 0, t.uniform(-0.01, 0.01)), 0.20, 0.03, max(1, n), graine + q * 5 + k, dehors=dehors, couche="poutre", dos=True)
        for k, quoi in enumerate(plantes[q]):
            x, y = cx + (0.20 if k % 2 else -0.20) + t.uniform(-0.03, 0.03), cy + (0.20 if k > 1 else -0.20) + t.uniform(-0.03, 0.03)
            _herbe(F, n, (x, y, haut(x, y)), 0.215 if quoi != "souci" else 0.19, "sauge" if quoi == "souci" else quoi, t)
            for m in range((8, 4, 0)[n] if quoi == "souci" else 0):
                a = t.uniform(0, 6.3)
                _fleur(F, (x + math.cos(a) * 0.13, y + math.sin(a) * 0.13, haut(x, y) + t.uniform(0.29, 0.36)), (math.cos(a) * 0.4, math.sin(a) * 0.4 - 0.3, 1), 0.050 if n == 0 else 0.08, "gaude", t, coeur="cuir" if n == 0 else None, petales=5 if n == 0 else 3)
    _bois(F, [(0, 0, SOL), (0.012, 0.0, 0.2), (0.0, 0.01, 0.55)], 0.026, 0.02, n, graine)
    _buis(F, n, (0, 0, 0.74), 0.24, graine + 3, 110)


# ---------- Le buis et les haies ----------

def _buis(F, n, c, r, graine, feuilles, haut=None):
    """Une boule de buis taillé : son cœur sombre, et les pousses que les ciseaux n'ont pas prises. `haut` en fait un cône
    de cette hauteur, posé en z = 0."""
    t, b, c = random.Random(graine), _bruit(graine, 0.9, 1.3), v3(*c)
    k, m = ((14, 9), (8, 5), (6, 4))[n]

    def point(a, s, dehors=0.0):
        """L'angle a, et s de 0, le bas, à 1, la pointe."""
        if haut:
            rayon, z = r * (1 - s) ** 0.86 * (1 - 0.35 * max(0.0, 0.12 - s) / 0.12) + 0.03 * (1 - s ** 6), 0.10 + (haut - 0.10) * s
        else:
            rayon, z = r * math.cos(-1.35 + 2.92 * s), r * math.sin(-1.35 + 2.92 * s)
        d = v3(math.cos(a), math.sin(a), 0)
        ride = 0.075 * r * b(rayon * d[0] * 2, rayon * d[1] * 2, z * 1.4) if n < 2 else 0.12 * r
        return c + d * (max(0.004, rayon + ride + dehors) if s < 0.999 else 0.004) + (0, 0, z + (ride if s > 0.9 and not haut else 0))
    _nappe(F, [[point(2 * math.pi * i / k, j / (m - 1)) for i in range(k)] for j in range(m)], "feuille_sombre", 0.55 if n < 2 else 0.7, (max(1, k // 2), max(1, m // 2)), ferme=True)

    def ou(f):
        a, s = t.uniform(0, 6.3), (1 - math.sqrt(1 - 0.985 * f) if haut else math.acos(1 - 2 * min(0.995, 0.08 + 0.92 * f)) / math.pi)
        p = point(a, s)
        d = v3(math.cos(a), math.sin(a), 0.35 if haut else 1.8 * (s - 0.45))
        return p - d * 0.012, d + v3(t.uniform(-0.6, 0.6), t.uniform(-0.6, 0.6), t.uniform(0.0, 0.9)), v3(0, 0, 1) + d * 0.6
    if n < 2:
        _semer(F, n, feuilles, ou, 0.066, t, ("feuille_sombre", "feuille_sombre", "feuille"), 0.0, 0.62, vent=0.0, pli=0.2)


def buis_boule(F, n, graine):
    """Un buis en boule."""
    if n < 2:
        _bois(F, [(0.0, 0, SOL), (0.02, 0.01, 0.15)], 0.045, 0.04, n, graine)
    _buis(F, n, (0, 0, 0.42), 0.42, graine, 250)


def buis_cone(F, n, graine):
    """Un buis en cône, un peu penché."""
    if n < 2:
        _bois(F, [(0, 0, SOL), (0.0, 0.0, 0.16)], 0.045, 0.04, n, graine)
    _buis(F, n, (0, 0, 0), 0.38, graine, 330, haut=1.47)


def _haie(F, n, graine, profil, bosse, feuilles, taille, noms, rangs, coins):
    """Une haie le long de x. `profil` : la moitié avant de sa coupe, du pied au sommet, en (y, z). `coins` : les deux points du
    profil, le pied et l'épaule, qu'on garde seuls de loin."""
    t, b = random.Random(graine), _bruit(graine)
    coupe = [*profil, *[(-y, z) for y, z in profil[-2::-1]]]
    s = np.concatenate([[0], np.cumsum([math.dist(p, q) for p, q in zip(coupe, coupe[1:])])])
    nx, m = ((14, rangs[0]), (4, rangs[1]), (2, 4))[n]
    pied, epaule = (s[k] / s[-1] for k in coins)
    hauteurs = [j / m for j in range(m + 1)] if n < 2 else [pied, epaule, 0.5, 1 - epaule, 1 - pied]
    lu = lambda e, k: float(np.interp(min(s[-1], max(0.0, e)), s, [p[k] for p in coupe]))

    def point(x, f):
        e = f * s[-1]
        dehors = g.unitaire(v3(0, -(lu(e + 0.05, 1) - lu(e - 0.05, 1)), lu(e + 0.05, 0) - lu(e - 0.05, 0)))
        return v3(x, lu(e, 0), lu(e, 1)) + dehors * bosse * (b(x, lu(e, 0) * 1.6, lu(e, 1)) * (1 if n < 2 else 0.4) + (0.4 if n == 2 else 0)), dehors
    grille = [[point(-DEMI + 2 * DEMI * i / nx, f)[0] for i in range(nx + 1)] for f in hauteurs]
    _nappe(F, grille, noms[0], 0.55 if n < 2 else 0.7, (max(1, nx // 2), max(1, m // 4)))
    for i, sens in ((0, -1), (nx, 1)):  # les deux bouts, en échelle du pied au sommet
        for j in range(m // 2):
            q = [(grille[j][i], j), (grille[m - j][i], j), (grille[m - j - 1][i], j + 1), (grille[j + 1][i], j + 1)][:3 if 2 * (j + 1) == m else 4]
            _pan(F, [p for p, _ in q], (sens, 0, 0), "couleurs", 0.45, 0.0, [case(noms[0], p[1] + 0.5, r / (m // 2)) for p, r in q], True)

    def ou(f):
        """Une pousse sur trois pointe dehors ; les autres se couchent contre la haie et montrent leur face."""
        x, h = -DEMI + 2 * DEMI * ((f * 7.0) % 1.0), t.uniform(0.12, 0.88)
        p, d = point(x, h)
        if t.random() < 0.34:
            return p - d * taille * 0.2, d + v3(t.uniform(-0.8, 0.8), t.uniform(-0.3, 0.3), t.uniform(-0.1, 0.9)), v3(0, 0, 1) + d * 0.7
        monte = np.cross(d, v3(1, 0, 0))
        return p + d * 0.004, v3(t.uniform(-1, 1), 0, 0) + monte * t.uniform(0.0, 1.0) * (1 if monte[2] > 0 else -1) + d * t.uniform(0.15, 0.45), _autour(t, d + (0, 0, 0.35), 0.35)
    if n < 2:
        _semer(F, n, feuilles, ou, taille, t, noms, 0.0, 0.64, vent=0.0, pli=0.2)


def haie_taillee(F, n, graine):
    """Une bordure de buis taillée à hauteur de hanche."""
    _haie(F, n, graine, [(-0.225, SOL), (-0.235, 0.05), (-0.245, 0.35), (-0.235, 0.60), (-0.19, 0.69), (-0.10, 0.725), (0.0, 0.735)], 0.034, 380, 0.074, ("feuille_sombre", "feuille_sombre", "feuille"), (16, 8), (0, 3))


def haie_haute(F, n, graine):
    """Une haute haie d'if et de charme, moins sage, dont on voit les pieds."""
    t = random.Random(graine)
    if n < 2:
        for k in range(4):
            x = -DEMI + 0.375 * (k + 0.5) + t.uniform(-0.05, 0.05)
            _bois(F, [(x, t.uniform(-0.1, 0.1), SOL), (x + 0.02, 0.0, 0.1), (x + t.uniform(-0.06, 0.06), 0.02, 0.36)], 0.036, 0.028, n, graine + k)
    _haie(F, n, graine, [(0.0, 0.14), (-0.10, 0.15), (-0.24, 0.19), (-0.28, 0.45), (-0.295, 0.95), (-0.26, 1.34), (-0.18, 1.54), (-0.08, 1.60), (0.0, 1.61)], 0.085, 580, 0.110, ("feuille_sombre", "feuille_sombre", "feuille", "feuille_sombre"), (20, 8), (2, 5))


# ---------- Les vignes, les treilles et les murs verts ----------

VIGNE = ("feuille", "feuille_vigne", "feuille")


def _autour(t, dessus, ecart=0.55):
    """Une direction, à peu près celle-là."""
    return v3(*dessus) + v3(*(t.uniform(-ecart, ecart) for _ in range(3)))


def treille(F, n, graine):
    """Une treille contre un mur : un poteau, une sablière, des chevrons, des lattes, la vigne qui les couvre."""
    t = random.Random(graine)
    toit = lambda y: 2.06 + 0.13 * (y + 1.62) / 1.6  # la pente des chevrons
    g.poutre(F, (0.0, -1.52, SOL), (0.02, -1.52, 1.98), 0.11, 0.11, n, graine, dos=True, biseau=0.02)
    g.poutre(F, (-DEMI, -1.52, 2.02), (DEMI, -1.52, 2.02), 0.10, 0.09, n, graine + 1, dos=True)
    g.poutre(F, (-DEMI, -0.05, 2.12), (DEMI, -0.05, 2.12), 0.10, 0.07, n, graine + 2, dos=n < 2)
    for s in (-1, 1) if n < 2 else ():
        g.poutre(F, (0.02, -1.52, 1.58), (s * 0.38, -1.52, 1.97), 0.055, 0.05, n, graine + 3 + s, dos=True)
    for k, x in enumerate((-0.5, 0.0, 0.5) if n < 2 else (0.0,)):
        g.poutre(F, (x, 0.0, toit(0.0)), (x + t.uniform(-0.02, 0.02), -1.68, toit(-1.68)), 0.06, 0.07, max(n, 1) if k != 1 else n, graine + 6 + k, dehors=(0, 0, 1), dos=True)
    for k, y in enumerate((-0.30, -0.62, -0.95, -1.27, -1.60) if n < 2 else ()):
        g.tube(F, [(-DEMI, y, toit(y) + 0.045), (t.uniform(-0.2, 0.2), y + t.uniform(-0.02, 0.02), toit(y) + 0.04), (DEMI, y, toit(y) + 0.045)], [0.013] * 3, 5 if n == 0 else 3, "rondins", graine=graine + 20 + k, bouts=(True, True))
    # Le cep monte au poteau et se partage sur les lattes.
    tete = v3(0.07, -1.50, 2.12)
    _bois(F, [(0.17, -1.44, SOL), (0.15, -1.46, 0.10), (0.075, -1.42, 0.45), (-0.045, -1.44, 0.85), (-0.075, -1.53, 1.20), (0.02, -1.60, 1.55), (0.085, -1.55, 1.85), tuple(tete)], 0.040, 0.026, n, graine + 30, souple=True)
    bouts = ((-0.62, -1.15, 0.0), (0.60, -0.95, 0.0), (-0.35, -0.30, 0.0), (0.42, -0.22, 0.0), (0.68, -1.58, 0.0))
    for k, (x, y, _) in enumerate(bouts[:5 if n == 0 else 3 if n == 1 else 0]):
        _bois(F, _serpente(tete, (x, y, toit(y) + 0.09), 5, 0.045, t), 0.016, 0.006, n, graine + 40 + k)

    def dessus(f):
        x, y = -DEMI + 2 * DEMI * ((f * 13.0) % 1.0), -1.74 + 1.68 * math.sqrt(t.random()) if t.random() < 0.35 else -t.uniform(0.08, 1.74)
        return v3(x, y, toit(y) + t.uniform(0.06, 0.17)), (t.uniform(-1, 1), t.uniform(-1, 0.6), t.uniform(-0.35, 0.15)), _autour(t, (0, -0.15, 1), 0.45)

    def fond(f):
        x, y = -0.62 + 1.24 * ((f * 7.0) % 1.0), -1.60 * ((f * 3.0 + t.uniform(-0.1, 0.1)) % 1.0) - 0.05
        return v3(x, y, toit(y) + t.uniform(0.055, 0.08)), (t.uniform(-1, 1), t.uniform(-1, 1), 0.0), (0, 0, 1)

    def frange(f):
        x, h = -DEMI + 2 * DEMI * f, t.random() ** 1.6
        return v3(x, -1.70 - 0.05 * t.random(), toit(-1.7) + 0.10 - 0.25 * h * (0.65 + 0.35 * math.sin(x * 16.75 + 1))), (t.uniform(-0.5, 0.5), -0.35, -1), _autour(t, (0, -1, 0.5), 0.4)
    if n == 2:
        _voile(F, lambda u, v: v3(-DEMI + 2 * DEMI * u, -1.82 + 1.76 * v, toit(-1.82 + 1.76 * v) + 0.12 - (0.16 if v == 0 else 0)), 3, 3, lambda u, v: (u * 7 + v * 5) % 1 > 0.16, t, (1, 1), VIGNE + ("feuille_sombre",), teintes=(0.0, 1.0))
        _semer(F, n, 64, frange, 0.10, t, VIGNE, CADUQUE, 0.92)
        return
    _semer(F, n, 330, dessus, 0.165, t, VIGNE, CADUQUE, 0.92)
    _semer(F, n, 48, fond, 0.30, t, ("feuille_sombre", "feuille"), CADUQUE, 0.95, envers=True, pli=0.05, tombe=0.10)
    _semer(F, n, 80, frange, 0.150, t, VIGNE, CADUQUE, 0.92, envers=True)
    for k in range(8 if n == 0 else 4):
        x, y = -0.65 + 1.3 * (k + 0.5) / (8 if n == 0 else 4), t.uniform(-1.62, -0.4)
        _grappe(F, (x, y, toit(y) + 0.02), t.uniform(0.20, 0.27), 0.062, n, t)


def _arceau(f):
    """Le point (y, z) d'un arceau de tonnelle et sa direction du dehors, pour f de 0, le pied avant, à 1, le pied arrière.
    Deux montants droits d'un mètre vingt-cinq, un berceau de deux mètres quatre-vingt-quinze entre eux."""
    s = f * 5.45
    if s < 1.25:
        return -0.92, s, (-1.0, 0.0)
    if s > 4.20:
        return 0.92, 5.45 - s, (1.0, 0.0)
    a = math.pi * (s - 1.25) / 2.95
    return -0.92 * math.cos(a), 1.25 + 1.03 * math.sin(a), (-math.cos(a), math.sin(a))


def tonnelle(F, n, graine):
    """Une tonnelle : des perches ployées en berceau, des lattes, des rosiers grimpants qui en font une voûte."""
    t, b, trous = random.Random(graine), _bruit(graine, serre=0.8), _bruit(graine + 1, serre=1.1)
    m = (8, 5, 3)[n]
    for k, x in enumerate((-0.375, 0.375)):
        pts = [(x, -0.92, SOL)] + [(x + t.uniform(-0.012, 0.012), -0.92 * math.cos(math.pi * q / m), 1.25 + 1.03 * math.sin(math.pi * q / m)) for q in range(m + 1)] + [(x, 0.92, SOL)]
        for troncon in (pts,) if n < 2 else (pts[:2], pts[:-3:-1]):  # de loin, le berceau se perd dans les feuilles
            g.tube(F, troncon, [0.028] * len(troncon), (6, 4, 3)[n], "rondins", graine=graine + k, bouts=(False, False))
    for k, f in enumerate((0.09, 0.20, 0.31, 0.41, 0.5, 0.59, 0.69, 0.80, 0.91) if n == 0 else (0.13, 0.32, 0.5, 0.68, 0.87) if n == 1 else (0.5,)):
        y, z, d = _arceau(f)
        y, z = y + d[0] * 0.04, z + d[1] * 0.04
        g.tube(F, [(-DEMI, y, z), (t.uniform(-0.2, 0.2), y + t.uniform(-0.01, 0.01), z + t.uniform(-0.015, 0.015)), (DEMI, y, z)] if n < 2 else [(-DEMI, y, z), (DEMI, y, z)], [0.014] * (3 if n < 2 else 2), (4, 3, 3)[n], "rondins", graine=graine + 10 + k, bouts=(True, True))

    def sur(x, f, e):
        """Le point de la tonnelle à l'abscisse x et au rang f, à la distance e devant ses lattes."""
        y, z, d = _arceau(min(1.0, max(0.0, f)))
        return v3(x, y + d[0] * e, z + d[1] * e)
    for k, (x, f0, f1) in enumerate(((-0.36, 0.0, 0.52), (0.40, 0.0, 0.42), (0.02, 0.02, 0.30), (0.34, 1.0, 0.50), (-0.40, 1.0, 0.62))[:(5, 3, 0)[n]]):
        pts = [sur(x + 0.07 * math.sin(q * 1.3 + 2 * k), f0 + (f1 - f0) * q / 7, 0.045 + 0.010 * math.sin(q * 1.7)) for q in range(8)]
        pts[0] = pts[0] + v3(0, 0, SOL)
        _bois(F, pts, 0.021, 0.007, n, graine + 30 + k, cotes=4 if n == 0 else 3)
    rang = lambda v: 0.045 + 0.91 * v
    ou_x = lambda u: -DEMI + 2 * DEMI * u
    plein = lambda u, v: min(v, 1 - v) > 0.055 + 0.075 * b(ou_x(u), 9.0 * (v > 0.5)) and trous(ou_x(u), 4.4 * v) > (-0.60 if n < 2 else -9)
    nu, nv = ((7, 24), (4, 10), (2, 6))[n]
    _voile(F, lambda u, v: sur(ou_x(u), rang(v), 0.060 + 0.045 * b(ou_x(u), 5.0 * v)), nu, nv, plein, t, (max(1, nu // 2), 4) if n < 2 else (1, 1), ("feuille_sombre",) if n < 2 else ("feuille_sombre", "feuille"), teintes=(0.15, 0.85))

    def place(ecart):
        """Un endroit de la voûte, là où elle est pleine."""
        for _ in range(40):
            u, v = t.random(), 0.5 + (t.random() - 0.5) * ecart
            if plein(u, v):
                return ou_x(u), rang(v)
        return 0.0, 0.5

    def dehors(f):
        x, h = place(0.98)
        d = _arceau(h)[2]
        vers, dessus = _pend(t, (0.0, d[0], 0.0) if abs(d[0]) > 0.35 else (0, t.choice((-1, 1)), 0.0), 0.45)
        return sur(x, h, t.uniform(0.07, 0.17)), vers, dessus * (1, abs(d[0]) + 0.2, 1) + (0, 0, 1.2 * max(0.0, d[1]))

    def dedans(f):
        x, h = place(0.8)
        d = _arceau(h)[2]
        return sur(x, h, t.uniform(-0.03, 0.03)), (t.uniform(-0.9, 0.9), 0.0, -0.8), _autour(t, (0, -d[0], -d[1]), 0.35)

    def masse(f):
        x, h = place(0.96)
        d = _arceau(h)[2]
        return sur(x, h, t.uniform(0.09, 0.13)), (t.uniform(-1, 1), t.uniform(-0.3, 0.3) - 0.6 * d[1], t.uniform(-1.0, 0.2) * abs(d[0])), _autour(t, (0, d[0], d[1]), 0.45)
    _semer(F, n, 420, dehors, 0.162, t, ("feuille", "feuille_vigne", "feuille", "feuille_sombre"), CADUQUE, 0.72)
    if n < 2:
        _semer(F, n, 100, masse, 0.32 if n == 0 else 0.18, t, ("feuille_sombre", "feuille_vigne", "feuille_sombre"), CADUQUE, 0.85, pli=0.08)
    if n < 2:
        _semer(F, n, 110, dedans, 0.150, t, ("feuille", "feuille_sombre"), CADUQUE, 0.74)
    if n == 2:
        _semer(F, n, 80, dehors, 0.07, t, ("garance",), CADUQUE, 0.9)
    for k in range((24, 12, 0)[n]):
        x, h = place(0.95)
        d = _arceau(h)[2]
        _rose(F, sur(x, h, 0.145), _autour(t, (0, d[0], d[1] + 0.2), 0.3), t.uniform(0.058, 0.074) * (1 if n == 0 else 1.5), ("garance", "soies", "garance", "plume_blanche")[k % 4], n, t)


def vigne(F, n, graine):
    """Un rang de vigne : deux ceps tordus, chacun lié à son échalas, sur une terre remontée."""
    t, b = random.Random(graine), _bruit(graine)
    haut = lambda x, y: 0.085 * max(0.0, 1 - (y / 0.34) ** 2) + 0.018 * b(x, y) * (1 if abs(y) < 0.3 else 0) - 0.01
    _terre(F, n, haut, -0.34, 0.34, pas=((14, 8), (2, 3), (1, 2)), graine=graine, mottes=7)
    for k, x in enumerate((-0.375, 0.375)):
        c, e = v3(x, 0.0, 0.0), t.uniform(-0.04, 0.04)
        g.tube(F, [c + (0.03, 0.02, -0.25), c + (0.03 + e, 0.03, 1.52 + t.uniform(-0.05, 0.06))], [0.022, 0.017], (6, 4, 3)[n], "rondins", graine=graine + k, bouts=(False, True))
        tete = c + (-0.02, 0.0, 0.50)
        cep = [c + (-0.06, -0.01, SOL), c + (-0.05, -0.01, 0.05), c + (0.025, -0.03, 0.17), c + (-0.06, -0.01, 0.31), c + (0.0, 0.01, 0.41), tuple(tete)]
        _bois(F, cep if n == 0 else [cep[0], cep[2], cep[3], cep[5]], 0.047, 0.038, n, graine + 5 + k, cotes=(7, 4, 3)[n], souple=True)
        for q in range(3 if n == 0 else 0):  # la tête du cep, bosselée par les tailles
            _caillou(F, tete + (t.uniform(-0.03, 0.03), t.uniform(-0.03, 0.03), t.uniform(-0.03, 0.02)), (0.045, 0.042, 0.038), 1, graine + 70 + q + 5 * k, "rondins", 0.35)
        sarments = [[tete, tete + (0.05, 0.02, 0.35), c + (0.05 + e * 0.6, 0.0, 1.0), c + (0.02 + e, 0.02, 1.44)], [tete, tete + (0.0, -0.05, 0.30), c + (0.0 + e * 0.6, 0.05, 0.95), c + (0.06 + e, 0.05, 1.36)],
                    [tete, tete + (-0.18, -0.03, 0.22), tete + (-0.27, -0.05, 0.05), tete + (-0.20, -0.05, -0.13)], [tete, tete + (0.17, 0.03, 0.24), tete + (0.28, 0.04, 0.09), tete + (0.23, 0.05, -0.12)]]
        for q, s in enumerate(sarments[:(4, 2, 0)[n]]):
            _bois(F, s, 0.012, 0.006, n, graine + 20 + 7 * k + q, variation=0.75, souple=q > 1)
        for z in (0.92, 1.28) if n == 0 else ():  # les liens d'osier
            o = c + (0.035 + e * z / 1.5, 0.028, z)
            g.tube(F, [o + v3(math.cos(q) * 0.04, math.sin(q) * 0.04, 0.012 * math.sin(2 * q)) for q in (2 * math.pi * i / 6 for i in range(7))], [0.006] * 7, 3, "rondins", graine=graine, bouts=(False, False), variation=0.9)

        def ou(f):
            s = sarments[t.choice((0, 0, 1, 1, 2, 3))]
            q = t.random() * 2.999
            p = s[int(q)] + (s[int(q) + 1] - s[int(q)]) * (q % 1)
            a = t.uniform(0, 6.3)
            d = v3(math.cos(a), math.sin(a), 0)
            return p + d * t.uniform(0.02, 0.14) * (1.25 - 0.35 * p[2]), *_pend(t, d, 0.55)
        if n == 2:
            for u in (-1, 1):
                _ruban(F, [c + (0, 0, 0.42), c + (0.01, 0, 0.80), c + (0.03 + e, 0.02, 1.42)], [0.40, 0.44, 0.22], (0.7 * u, -0.7, 0), VIGNE[k + (u > 0)], t.random(), CADUQUE, vent=0.08)
            continue
        _semer(F, n, 96 if n == 0 else 64, ou, 0.160 if n == 0 else 0.19, t, VIGNE, CADUQUE, 0.95, envers=True, vent=0.10)
        for q in range((6, 1)[n]):
            a = 1.05 * q + t.uniform(-0.3, 0.3)
            _grappe(F, c + v3(math.cos(a) * t.uniform(0.14, 0.25), math.sin(a) * 0.15, t.uniform(0.56, 0.82)), t.uniform(0.17, 0.22), 0.055, n, t)


def espalier(F, n, graine):
    """Un pommier en palmette contre un mur : quatre étages de bras liés à leurs lattes."""
    t = random.Random(graine)
    etages = (0.46, 0.90, 1.34, 1.76)
    for k, z in enumerate(etages if n < 2 else etages[1::2]):
        g.poutre(F, (-DEMI, -0.035, z), (DEMI, -0.035, z), 0.035, 0.022, max(1, n), graine + k, dos=n < 2, variation=0.6)
    for k, x in enumerate((-0.5, 0.0, 0.5) if n < 2 else ()):
        g.poutre(F, (x, -0.012, 0.18), (x + t.uniform(-0.01, 0.01), -0.012, 1.96), 0.032, 0.02, 1, graine + 6 + k, dos=False, variation=0.45)
    _bois(F, [(0.02, -0.12, SOL), (0.0, -0.12, 0.02), (-0.03, -0.10, 0.42), (0.025, -0.09, 0.86), (-0.015, -0.085, 1.30), (0.0, -0.08, 1.74)], 0.048, 0.016, n, graine + 10, cotes=(8, 5, 3)[n], souple=True)
    bras = []
    for k, z in enumerate(etages):
        for s in (-1, 1):
            r = 0.021 - 0.003 * k
            axe = [v3(0, -0.09, z - 0.10), v3(s * 0.12, -0.085, z - 0.015), v3(s * 0.32, -0.075, z + 0.02 + t.uniform(-0.01, 0.015)), v3(s * 0.52, -0.075, z + 0.015), v3(s * 0.65, -0.075, z + 0.06), v3(s * 0.70, -0.08, z + 0.19)]
            bras.append(axe)
            _bois(F, axe, r, 0.008, n, graine + 20 + 2 * k + s, cotes=(5, 3, 3)[n])
            for q in range(5 if n == 0 else 0):  # les coursons, qui portent les fruits
                p = v3(s * (0.16 + 0.11 * q), -0.08, z + 0.01)
                _bois(F, [p, p + v3(t.uniform(-0.03, 0.03), -0.035, t.uniform(0.05, 0.09))], 0.008, 0.005, 1, graine + 50 + q, cotes=3)

    def ou(f):
        axe = bras[int(f * 7.999)]
        q = t.uniform(0.3, 4.999)
        p = axe[int(q)] + (axe[int(q) + 1] - axe[int(q)]) * (q % 1)
        d = v3(t.uniform(-1.0, 1.0), -0.40, t.uniform(-0.5, 0.9))
        return p + v3(t.uniform(-0.04, 0.04), -0.02 - 0.06 * t.random(), t.uniform(-0.07, 0.16)), d, _autour(t, (0, -1, 0.6), 0.4)
    if n == 2:
        for k, axe in enumerate(bras):
            _ruban(F, [axe[1] + (0, -0.05, 0.03), axe[3] + (0, -0.06, 0.05), axe[5] + (0, -0.05, -0.04)], [0.24, 0.27, 0.20], (0, -1, 0.2), ("feuille", "feuille_vigne", "feuille_sombre", "feuille")[k % 4], t.uniform(0.0, 0.8), CADUQUE, deux=False, vent=0.06)
    else:
        _semer(F, n, 400, ou, 0.118, t, ("feuille", "feuille", "feuille_vigne", "feuille_sombre"), CADUQUE, 0.64, vent=0.08)
    for k in range((17, 8, 3)[n]):
        axe = bras[(k * 5) % 8]
        p = axe[2] + (axe[4] - axe[2]) * t.random()
        _fruit(F, p + (0, -0.105, -0.045 if k % 2 else 0.03), 0.044 if n == 0 else 0.056 if n == 1 else 0.085, "pomme", n, t, CADUQUE)


def lierre(F, n, graine, demi=1.0, h=2.6, etroit=0.55):
    """Un lierre sur un mur : ses troncs, une nappe sombre au bord déchiré, et ses feuilles en écailles."""
    t, b = random.Random(graine), _bruit(graine, 3.1, 0.55)
    large = lambda z: demi * (1.0 - (1 - etroit) * (z / h)) * (0.86 + 0.16 * math.sin(z * 3.1 + graine))

    def dedans(x, z):
        """La distance au bord, en gros ; positive dans la nappe."""
        haut = h * (0.87 + 0.15 * math.sin(x * 5.2 / demi + graine) - 0.10 * abs(x) / demi)
        return min(large(z) - abs(x + 0.10 * math.sin(z * 2.2 + graine * 0.7)), (haut - z) * 0.7, demi - abs(x), h - z) + 0.07 * b(x, 0, z)
    pas = (0.17, 0.29, 0.36)[n]
    nx, nz, noeuds = round(2 * demi / pas), round((h + 0.3) / pas), {}

    def noeud(i, j):
        """Un nœud de la nappe et s'il en est : elle s'arrête un peu avant le bord, que des feuilles seules dépassent ; de loin,
        elle le déborde."""
        if (i, j) not in noeuds:
            x, z = -demi + 2 * demi * i / nx + (t.uniform(-0.25, 0.25) * pas if 0 < i < nx else 0), SOL + (h - SOL) * j / nz + (t.uniform(-0.25, 0.25) * pas if 0 < j < nz else 0)
            e = dedans(x, max(0.0, z)) - (0.05 if n < 2 else -0.07)
            noeuds[i, j] = F.sommet((x, -0.022 - 0.05 * max(0.0, min(1.0, e * 4)) * (0.6 + 0.4 * b(x, 3, z)), z)), e > 0
        return noeuds[i, j]
    for i in range(nx):
        for j in range(nz):
            q = [c for c in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)) if noeud(*c)[1]]
            if len(q) > 2:
                F.face([noeud(*c)[0] for c in q], "couleurs", [case("feuille_sombre", replier(a * pas), replier(c * pas)) for a, c in q], 0.35 if n < 2 else 0.6, 0.0, True)
    for k in range((4, 2, 0)[n]):  # les troncs, qui s'arrêtent sous les feuilles
        x, pts = (k - (3 if n == 0 else 1) / 2) * demi * 0.38 + t.uniform(-0.05, 0.05), []
        for q in range(9):
            p = v3(x * (0.55 + 0.6 * q / 8) + 0.05 * math.sin(q * 1.3 + k), -0.05, h * 0.70 * q / 8)
            if q > 2 and dedans(p[0], p[2]) < 0.12:
                break
            pts.append(p)
        pts[0] = v3(x * 0.55, -0.055, SOL)
        _bois(F, pts, 0.034 - 0.003 * k, 0.008, n, graine + k)

    def ou(f):
        bord = t.random() < 0.16
        for _ in range(80):
            x, z = t.uniform(-demi, demi), h * ((f + t.uniform(-0.05, 0.05)) % 1.0)
            if 0 < dedans(x, z) < (0.10 if bord and n < 2 else 9):
                e = min(1.0, dedans(x, z) * 4)
                return v3(x, -0.035 - 0.06 * e - 0.03 * t.random(), z), (t.uniform(-0.75, 0.75), -0.30, -1), _autour(t, (0, -1, 0.45), 0.32)
    _semer(F, n, round((330 if n < 2 else 170) * demi * h / 1.3), ou, 0.118 if n < 2 else 0.095, t, ("feuille_sombre", "feuille_sombre", "feuille", "feuille_sombre"), 0.05, 0.95, vent=0.05, pli=0.10)


def vigne_grimpante(F, n, graine):
    """Un vieux cep qui monte au mur et s'étend sur trois mètres, au-dessus d'une porte."""
    t = random.Random(graine)
    if n < 2:  # la perche où elle s'appuie, sur trois corbelets de bois
        g.tube(F, [(-1.46, -0.15, 2.40), (0.0, -0.155, 2.385), (1.46, -0.15, 2.41)], [0.020] * 3, 6 if n == 0 else 4, "rondins", graine=graine)
        for x in (-1.15, 0.0, 1.15):
            g.poutre(F, (x, 0.0, 2.355), (x, -0.19, 2.355), 0.045, 0.05, 1, graine + int(x * 9), dehors=(0, 0, 1), dos=True)
    _bois(F, [(0.13, -0.15, SOL), (0.10, -0.14, 0.05), (0.02, -0.11, 0.50), (0.075, -0.13, 1.00), (-0.03, -0.10, 1.50), (0.03, -0.12, 2.00), (0.02, -0.14, 2.40)], 0.064, 0.034, n, graine + 1, cotes=(8, 5, 4)[n], souple=True)
    if n < 2:
        _bois(F, [(-0.05, -0.12, SOL), (-0.02, -0.10, 0.10), (0.075, -0.16, 0.62), (0.0, -0.09, 1.20), (0.05, -0.15, 1.75), (-0.04, -0.13, 2.38)], 0.034, 0.02, n, graine + 2, cotes=(6, 4)[n], souple=True)
    for k, (x, z) in enumerate(((-1.42, 2.62), (1.40, 2.58), (-0.95, 2.72), (1.02, 2.74), (-0.35, 2.80), (0.42, 2.77))):
        axe = [v3(0.02, -0.13, 2.36 - 0.03 * k)] + [v3(x * q / 6, -0.15 - 0.03 * t.random(), 2.44 + (z - 2.44) * (q / 6) ** 1.6 + t.uniform(-0.035, 0.035)) for q in range(1, 7)]
        if n < 2 or k < 2:
            _bois(F, axe, 0.026 - 0.003 * k, 0.007, n, graine + 10 + k, cotes=(5, 3, 3)[n])

    def ou(f):
        x = -1.48 + 2.96 * ((f * 17.0) % 1.0)
        z = 2.24 + (0.74 - 0.16 * abs(x)) * t.betavariate(1.6, 1.5)
        d = v3(t.uniform(-0.8, 0.8), -0.45, t.uniform(-1.0, 0.1))
        return v3(x, -0.10 - 0.20 * t.random(), z), d, _autour(t, (0, -1, 0.75), 0.45)
    _semer(F, n, 430, ou, 0.155, t, VIGNE, CADUQUE, 0.94, vent=0.10)
    for k in range((9, 5, 0)[n]):
        x = -1.3 + 2.6 * (k + 0.5) / (9 if n == 0 else 5) + t.uniform(-0.08, 0.08)
        _grappe(F, (x, -0.25 - 0.04 * t.random(), t.uniform(2.36, 2.52)), t.uniform(0.19, 0.25), 0.058, n, t)


def rosiers(F, n, graine):
    """Un massif de rosiers : des tiges arquées, une masse de feuilles, des roses rouges et blanches."""
    t, b = random.Random(graine), _bruit(graine, 2 * math.pi)
    k = (12, 8, 5)[n]
    rond = [[v3(math.cos(a) * r * (1 + 0.08 * b(a, r)), math.sin(a) * r * (1 + 0.08 * b(a, r)), z + (0.02 * b(a, r * 4) if z > 0 else 0)) for a in (2 * math.pi * i / k for i in range(k))] for r, z in ((0.54, SOL), (0.52, 0.01), (0.34, 0.055), (0.01, 0.075))]
    _nappe(F, rond, "drap_brun", 0.2, (max(1, k // 2), 2), ferme=True)
    for q in range((11, 6, 0)[n]):
        a = 2.4 * q + t.uniform(-0.3, 0.3)
        d, e = v3(math.cos(a), math.sin(a), 0), t.uniform(0.18, 0.34)
        h = (0.44 + 0.37 * math.sqrt(1 - ((0.08 + e) / 0.47) ** 2)) * t.uniform(0.84, 0.96)
        _bois(F, [d * 0.08, d * (0.08 + e * 0.30) + (0, 0, h * 0.55), d * (0.08 + e * 0.72) + (0, 0, h * 0.95), d * (0.08 + e) + (0, 0, h)], 0.013, 0.005, n, graine + q, cotes=(4, 3, 3)[n], variation=0.4)
    centre, rayons = v3(0, 0, 0.44), v3(0.47, 0.47, 0.37)
    bosse = lambda a, q: 1 + 0.14 * b(a, q * 1.4)
    autour = lambda a, q: v3(math.cos(a) * math.cos(q), math.sin(a) * math.cos(q), math.sin(q))
    nu, nv = ((10, 6), (7, 4), (5, 3))[n]
    e = 0.70 if n < 2 else 0.92
    _voile(F, lambda u, v: centre + autour(2 * math.pi * (u % 1.0), -0.75 + 2.32 * v) * rayons * e * bosse(2 * math.pi * (u % 1.0), 0), nu, nv, lambda u, v: True, t, (max(1, nu // 2), max(1, nv // 2)) if n < 2 else (1, 1), ("feuille_sombre",) if n < 2 else ("feuille_sombre", "feuille"), deux=False)

    def ou(f):
        a, q = f * 6.283 * 13, math.asin(t.uniform(-0.55, 1.0))
        d = autour(a, q)
        vers, dessus = _pend(t, d * (1, 1, 0) + (0.01, 0, 0), 0.4)
        return centre + d * rayons * t.uniform(0.74, 1.0) * bosse(a % (2 * math.pi), 0), vers, dessus + (0, 0, max(0.0, d[2]))
    _semer(F, n, 300, ou, 0.100, t, ("feuille", "feuille_sombre", "feuille"), CADUQUE, 0.66, vent=0.06)
    for q in range((22, 10, 5)[n]):
        a, e = 2.4 * q + 0.4, math.asin(t.uniform(0.05, 0.98))
        d = autour(a, e)
        _rose(F, centre + d * rayons * 1.06 * bosse(a % (2 * math.pi), 0), _autour(t, d, 0.25), (0.058, 0.080, 0.125)[n] * t.uniform(0.85, 1.1), ("garance", "garance", "plume_blanche", "soies")[q % 4], n, t)


# ---------- Les bancs et la fontaine ----------

def banc_de_gazon(F, n, graine):
    """Un banc de gazon fleuri : de la terre tenue par deux claies, l'herbe par-dessus."""
    t, b = random.Random(graine), _bruit(graine)
    for s in (-1, 1):
        _clayon(F, n, s * 0.235, 0.40, graine + 3 * s, s, brins=9)
    haut = lambda x, y: 0.405 + 0.055 * (1 - (y / 0.27) ** 2) + 0.020 * b(x, y)
    _terre(F, n, haut, -0.225, 0.225, pas=((14, 6), (6, 3), (2, 1)), nom="feuille_vigne", variation=0.12, graine=graine, mottes=0, grain=0.014)
    if n == 2:
        return
    for k in range(66 if n == 0 else 12):
        x, y = t.uniform(-0.73, 0.73), t.choice((t.uniform(-0.25, 0.25), t.uniform(-0.25, 0.25), -0.245, 0.245))
        _touffe(F, (x, y, haut(x, y) - 0.02), 0.055, t.uniform(0.05, 0.12) * (1 if n == 0 else 1.4), 5, "feuille" if k % 3 else "feuille_vigne", t, 0.0, 0.016 if n == 0 else 0.04, 0.9, 1, vent=0.03)
    for k in range(24 if n == 0 else 8):
        x, y = t.uniform(-0.71, 0.71), t.uniform(-0.25, 0.23)
        _fleur(F, (x, y, haut(x, y) + t.uniform(0.05, 0.09)), _autour(t, (0, -0.4, 1), 0.3), t.uniform(0.022, 0.032) * (1 if n == 0 else 1.7), ("plume_blanche", "gaude", "soies", "plume_blanche", "guede")[k % 5], t, coeur="gaude" if n == 0 else None, petales=5 if n == 0 else 3, creux=0.15)


def _dalle(F, n, x0, x1, y0, y1, z0, z1, graine, couche="pierre_taille", creux=0.0, variation=None):
    """Une dalle usée : son dessus se creuse au milieu, ses bords s'ébrèchent."""
    if n:
        g.bloc(F, x0, x1, y0, y1, z0, z1, n, graine, couche=couche, faces="agdhbf", variation=variation)
        return
    t = random.Random(graine)
    nx, ny, v = max(3, round((x1 - x0) / 0.16)), 3, t.random() if variation is None else variation
    e = lambda: t.uniform(-0.007, 0.007)
    r = 0.022
    X, Y = np.linspace(x0, x1, nx + 1), [y0, y0 + r, y1 - r, y1]
    haut = [[v3(x + e(), y + e(), z1 - (r if j in (0, 3) else 0) - (r if i in (0, nx) else 0) * 0.7 - creux * (1 - (2 * i / nx - 1) ** 2) * (1.0 if j in (1, 2) else 0.8) + e() * 0.5) for i, x in enumerate(X)] for j, y in enumerate(Y)]
    ids = [[F.sommet(p) for p in l] for l in haut]
    bas = {}

    def pied(j, i):
        if (j, i) not in bas:
            bas[j, i] = F.sommet(haut[j][i] * (1, 1, 0) + (0, 0, z0))
        return bas[j, i]
    for j in range(ny):
        for i in range(nx):
            q = (ids[j][i], ids[j][i + 1], ids[j + 1][i + 1], ids[j + 1][i])
            F.face(q, couche, [(F.points[k][0], F.points[k][1]) for k in q], v, 0.8 if j != 1 else 0.15, True)
    tour = [(0, i) for i in range(nx + 1)] + [(j, nx) for j in range(1, ny + 1)] + [(ny, i) for i in range(nx - 1, -1, -1)] + [(j, 0) for j in range(ny - 1, 0, -1)]
    s = 0.0
    for a, b in zip(tour, tour[1:] + tour[:1]):
        l = float(np.linalg.norm((haut[a[0]][a[1]] - haut[b[0]][b[1]])[:2]))
        F.face((pied(*a), pied(*b), ids[b[0]][b[1]], ids[a[0]][a[1]]), couche, ((s, 0), (s + l, 0), (s + l, z1 - z0), (s, z1 - z0)), v, 0.2, True)
        s += l
    F.plaque([(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)], couche, [(x1, y0), (x0, y0), (x0, y1), (x1, y1)], v * 0.6)


def banc_de_pierre(F, n, graine):
    """Un banc de pierre creusé par l'usage, sur deux dés, l'herbe à ses pieds."""
    t = random.Random(graine)
    _dalle(F, n, -0.75, 0.75, -0.225, 0.225, 0.37, 0.49, graine, creux=0.022, variation=0.7)
    for s in (-1, 1):
        a, b = 0.13, 0.105  # le dé s'évase au pied
        coins = {(i, j, k): (s * 0.50 + (2 * i - 1) * (a if k == 0 else b), (2 * j - 1) * (0.20 if k == 0 else 0.165), SOL if k == 0 else 0.405) for i in (0, 1) for j in (0, 1) for k in (0, 1)}
        g.pierre(F, coins, n, graine + 3 + s, faces="agdf", biseau=0.03, jeu=0.012, variation=0.45)
    if n == 2:
        return
    for k in range(9 if n == 0 else 4):
        s = t.choice((-1, 1))
        _touffe(F, (s * 0.50 + t.uniform(-0.19, 0.19), t.choice((-1, 1)) * t.uniform(0.17, 0.235), -0.02), 0.07, t.uniform(0.10, 0.2), 6 if n == 0 else 4, "feuille", t, 0.0, 0.016 if n == 0 else 0.03, 0.7, 2 if n == 0 else 1, vent=0.05)
    if n == 0:  # de la mousse au bord de la dalle
        for k in range(26):
            x, y = t.uniform(-0.70, -0.30) if k % 3 else t.uniform(0.45, 0.7), t.choice((-0.21, 0.2)) + t.uniform(-0.02, 0.03)
            _feuille(F, (x, y, 0.483), (t.uniform(-1, 1), t.uniform(-1, 1), 0.05), (0, 0, 1), 0.05, 0.05, t, "feuille_sombre", 0.0, 0.05, 0.05, vent=0.0)


def _rond_d_eau(F, z, r, k, variation=0.3):
    F.plaque([(r * math.cos(2 * math.pi * i / k), r * math.sin(2 * math.pi * i / k), z) for i in range(k)], "fer", [(r * math.cos(2 * math.pi * i / k), r * math.sin(2 * math.pi * i / k)) for i in range(k)], variation)


def _moulure(F, n, profil, k, graine, couche="pierre_taille", variation=0.55, bosse=0.0):
    """Une pièce de pierre tournée autour de z : `profil` en (rayon, hauteur), du bas vers le haut. À huit pans si k vaut 8."""
    t = random.Random(graine)
    ids = [[F.sommet((r * math.cos(a) * e, r * math.sin(a) * e, z)) for a in (2 * math.pi * (i + 0.5) / k for i in range(k)) for e in (1 + t.uniform(-bosse, bosse),)] for r, z in profil]
    s = 0.0
    for q in range(len(profil) - 1):
        l = math.dist(profil[q], profil[q + 1])
        for i in range(k):
            j, tour = (i + 1) % k, 2 * math.pi * max(profil[q][0], profil[q + 1][0])
            F.face((ids[q][i], ids[q][j], ids[q + 1][j], ids[q + 1][i]), couche, ((tour * i / k, s), (tour * (i + 1) / k, s), (tour * (i + 1) / k, s + l), (tour * i / k, s + l)), variation, 0.35 if l < 0.05 else 0.1, True)
        s += l


def fontaine_de_jardin(F, n, graine):
    """Une fontaine de jardin : un bassin à huit pans, une vasque sur son fût, quatre filets d'eau."""
    t = random.Random(graine)
    if n == 2:
        _moulure(F, 2, [(1.0, SOL), (0.96, 0.53), (0.76, 0.53), (0.76, 0.40)], 8, graine)
        _rond_d_eau(F, 0.44, 0.77, 8)
        _moulure(F, 2, [(0.14, 0.38), (0.09, 1.0), (0.40, 1.16), (0.05, 1.18), (0.02, 1.58)], 6, graine)
        return
    for q, (z0, z1, r1, r0, faces, biseau) in enumerate(((SOL, 0.10, 1.0, 0.80, "ah", 0.024), (0.10, 0.40, 0.935, 0.80, "a", 0.012), (0.40, 0.53, 0.99, 0.74, "agdhfb", 0.022))):
        _couronne(F, n, r1, r0, z0, z1, 8, graine + 20 * q, faces if n == 0 else faces.replace("g", "").replace("d", ""), biseau=biseau, jeu=0.003, bosse=0.0)
    _moulure(F, n, [(0.905, SOL), (0.905, 0.45)], 8, graine, variation=0.1)  # le cœur du mur, au fond des joints
    _rond_d_eau(F, 0.44, 0.80, 8)
    k = 12 if n == 0 else 7
    _moulure(F, n, [(0.20, 0.30), (0.20, 0.50), (0.13, 0.54), (0.095, 0.60), (0.085, 0.80), (0.10, 0.98), (0.15, 1.03), (0.11, 1.06)] if n == 0 else [(0.20, 0.30), (0.19, 0.52), (0.09, 0.60), (0.10, 1.0), (0.13, 1.06)], k, graine + 1)
    _moulure(F, n, [(0.10, 1.05), (0.25, 1.08), (0.37, 1.14), (0.415, 1.205), (0.40, 1.225), (0.365, 1.215), (0.36, 1.19)] if n == 0 else [(0.10, 1.05), (0.30, 1.10), (0.41, 1.21), (0.36, 1.22), (0.36, 1.19)], k + 4, graine + 2, bosse=0.012)
    _rond_d_eau(F, 1.203, 0.372, k + 4)
    _moulure(F, n, [(0.075, 1.19), (0.05, 1.28), (0.055, 1.34), (0.10, 1.40), (0.105, 1.46), (0.07, 1.54), (0.012, 1.60)] if n == 0 else [(0.07, 1.19), (0.05, 1.32), (0.105, 1.44), (0.01, 1.60)], 9 if n == 0 else 6, graine + 3)
    for i in range(4):  # l'eau tombe de la vasque et trouble le bassin
        a = math.pi * (i / 2 + 0.25)
        d = v3(math.cos(a), math.sin(a), 0)
        axe = [d * r + (0, 0, z) for r, z in ((0.37, 1.215), (0.445, 1.20), (0.50, 1.05), (0.535, 0.80), (0.555, 0.44))]
        fuseau(F, axe if n == 0 else axe[1::3], [0.010, 0.016, 0.013, 0.015, 0.022] if n == 0 else [0.016, 0.02], 5 if n == 0 else 3, "glace", 0.8, ((0.2, 0.2), (0.8, 0.8)), bouts=(False, False))
        if n == 0:
            F.plaque([d * 0.557 + v3(math.cos(q) * 0.085 * e, math.sin(q) * 0.085 * e, 0.447) for q, e in ((2 * math.pi * j / 9, t.uniform(0.7, 1.15)) for j in range(9))], "couleurs", [case("glace", 0.5 + 0.3 * math.cos(0.7 * j), 0.5 + 0.3 * math.sin(0.7 * j)) for j in range(9)], 0.7)


# ---------- Les abris des bêtes ----------

def _bardeaux(F, n, a, ex, t_, large, long_, graine, leve=0.022):
    """Un pan de bardeaux : `a` est le bout gauche de son égout, `ex` court le long, `t_` monte. Chaque bardeau a son jeu ;
    deux planches de rive et un dessous ferment le pan."""
    from kit import rangs
    a, ex, t_ = v3(*a), g.unitaire(v3(*ex)), g.unitaire(v3(*t_))
    nn, tirage = np.cross(ex, t_), random.Random(graine)
    suite, dv = rangs("bardeaux", long_) if n < 2 else ([0, long_], 0)
    for i in range(len(suite) - 1):
        x = 0.0
        while x < large - 1e-6:
            pas = large if n else tirage.uniform(0.11, 0.24)
            fin = large if large - x - pas < 0.07 else x + pas
            h = leve * (1 if n else tirage.uniform(0.6, 1.8))
            p, q, v = a + t_ * (suite[i] + (0 if n else tirage.uniform(-0.014, 0.010))) + nn * h, a + t_ * min(long_, suite[i + 1] + 0.012), tirage.random()
            F.plaque([p + ex * x, p + ex * fin, q + ex * fin, q + ex * x], "bardeaux", [(x, suite[i] + dv), (fin, suite[i] + dv), (fin, suite[i + 1] + dv), (x, suite[i + 1] + dv)], v)
            if n < 2 or i == 0:
                bas = nn * (h + 0.012)
                F.plaque([p - bas + ex * x, p - bas + ex * fin, p + ex * fin, p + ex * x], "bardeaux", [(x, 0), (fin, 0), (fin, 0.02), (x, 0.02)], v * 0.4)
            x = fin
    for x, dehors in ((0.0, -ex), (large, ex)):
        rive = a + ex * x
        _pan(F, [rive - nn * 0.012, rive + t_ * long_ - nn * 0.012, rive + t_ * long_ + nn * 0.020, rive + nn * 0.020], dehors, "poutre", 0.35, 0.3, [(0, 0), (0, long_), (0.026, long_), (0.026, 0)])
    dessous = [a + ex * large - nn * 0.012, a - nn * 0.012, a + t_ * long_ - nn * 0.012, a + ex * large + t_ * long_ - nn * 0.012]
    F.plaque(dessous, "planches", [(large, 0), (0, 0), (0, long_), (large, long_)], 0.25)


def _chaume(F, n, a, ex, t_, large, long_, graine, epais=0.16):
    """Un pan de chaume : bombé, l'égout effiloché, les rives rondes. `a` est le bout gauche de son égout, `ex` court le
    long, `t_` monte. Ses quatre tranches et son dessous sont fermés."""
    a, ex, t_ = v3(*a), g.unitaire(v3(*ex)), g.unitaire(v3(*t_))
    nn, b, t = np.cross(ex, t_), _bruit(graine, 1.7, 1.2), random.Random(graine)
    nx, m = ((12, 6), (4, 3), (1, 1))[n]

    def point(i, j):
        x, s = i / nx, j / m
        bord = min(1.0, 5 * min(x, 1 - x) + 0.35) if n < 2 else 1.0
        return a + ex * (large * x) + t_ * (long_ * s + (t.uniform(-0.035, 0.02) if j == 0 and n == 0 else 0)) + nn * (epais * bord * (0.72 if j == 0 else 1.0) + (0.022 * b(large * x, long_ * s) if n < 2 else 0))
    grille = [[point(i, j) for i in range(nx + 1)] for j in range(m + 1)]
    v = t.uniform(0.45, 0.75)
    _nappe(F, grille, "chaume", v, metres=(large / nx, long_ / m))
    dessous = lambda i, j: a + ex * large * i / nx + t_ * long_ * j / m
    for i in range(nx):  # la tranche de l'égout, puis celle du haut
        for j, dehors in ((0, -t_), (m, t_)):
            _pan(F, [dessous(i, j), dessous(i + 1, j), grille[j][i + 1], grille[j][i]], dehors, "chaume", v * 0.45, 0.0, [(large * i / nx, 0), (large * (i + 1) / nx, 0), (large * (i + 1) / nx, epais), (large * i / nx, epais)])
    for i, dehors in ((0, -ex), (nx, ex)):
        for j in range(m):
            _pan(F, [dessous(i, j), dessous(i, j + 1), grille[j + 1][i], grille[j][i]], dehors, "chaume", v * 0.55, 0.0, [(0, long_ * j / m), (0, long_ * (j + 1) / m), (epais, long_ * (j + 1) / m), (epais, long_ * j / m)])
    _pan(F, [dessous(nx, 0), dessous(0, 0), dessous(0, m), dessous(nx, m)], -nn, "chaume", 0.15)
    for _ in range(34 if n == 0 else 0):  # des brins dépassent de l'égout
        x = t.uniform(0.02, 0.98) * large
        _brin(F, a + ex * x + nn * t.uniform(0.02, epais * 0.7) + t_ * 0.03, -t_ - v3(0, 0, 0.35) + ex * t.uniform(-0.3, 0.3), t.uniform(0.07, 0.15), 0.014)


def _bardage(F, n, a, b, z0, haut, dehors, graine, large=0.14, jour=0.008, couche="poutre", trou=None):
    """Des planches debout de a à b, au sol, inégales. `haut(f)` : leur hauteur le long du mur. `trou=(f0, f1, z0, z1)` y ménage
    une ouverture."""
    a, b, t = v3(*a), v3(*b), random.Random(graine)
    l = float(np.linalg.norm(b - a))
    d, dh = (b - a) / l, v3(*dehors)
    k = max(1, round(l / large)) if n < 2 else 1
    for i in range(k):
        f0, f1 = i / k, (i + 1) / k
        m = (f0 + f1) / 2
        morceaux = [(z0, haut(m))]
        if trou and trou[0] < m < trou[1] and n < 2:
            morceaux = [(z0, trou[2]), (trou[3], haut(m))]
        for q0, q1 in morceaux:
            if q1 - q0 < 0.03:
                continue
            c = a + d * l * m
            if n == 2:  # de loin, un seul pan, son pignon compris
                pan = [a + (0, 0, q0), b + (0, 0, q0), b + (0, 0, haut(1)), *([c + (0, 0, haut(0.5))] if haut(0.5) > haut(0) + 0.05 < haut(1) + 0.1 else []), a + (0, 0, haut(0))]
                _pan(F, pan, dehors, couche, 0.5)
                _pan(F, pan, -dh, couche, 0.2)
                continue
            e = t.uniform(-0.012, 0.012)
            g.planche(F, c + (0, 0, q0 + (t.uniform(-0.02, 0.01) if q0 == z0 else 0)) + dh * e * 0.5, c + (0, 0, q1 + t.uniform(-0.015, 0.012)) + dh * e * 0.3, l / k - jour - t.uniform(0, 0.006), 0.022, 1, graine + 3 * i, dehors=dehors, couche=couche, dos=True)


def _paille(F, n, c, r, h, graine, variation=0.85, brins=24):
    """Un tas de paille ou de foin, ébouriffé. Haut, ses brins suivent la pente ; bas, ils se couchent."""
    t, b, c = random.Random(graine), _bruit(graine, 1.3), v3(*c)
    k = (12, 7, 5)[n]
    rx, ry = r if isinstance(r, tuple) else (r, r)
    rond = lambda f, z: [c + v3(math.cos(a) * rx * f * e, math.sin(a) * ry * f * e, z + 0.16 * h * b(a * 0.2, f * 3)) for a in (2 * math.pi * i / k for i in range(k)) for e in (1 + 0.13 * b(a * 0.21, f, z * 2),)]
    plat = lambda p: (0.8 * p[0] + 0.6 * p[1] + 0.05 * math.sin(9 * p[1]), 0.8 * p[1] - 0.6 * p[0] + 0.05 * math.sin(8 * p[0]))
    _nappe(F, [rond(f, z) for f, z in (((1.0, -0.03), (0.93, h * 0.38), (0.66, h * 0.80), (0.32, h * 0.97), (0.02, h)) if n == 0 else ((1.0, -0.03), (0.70, h * 0.78), (0.02, h)))], "chaume", variation, ferme=True,
           metres=plat if h < 0.25 else (2 * math.pi * max(rx, ry) / k, h * (0.3 if n == 0 else 0.6)))
    for q in range(brins if n == 0 else 0):  # des brins se relèvent à peine
        a, f = t.uniform(0, 6.3), t.uniform(0.3, 1.05)
        d = v3(math.cos(a) * rx, math.sin(a) * ry, 0)
        _brin(F, c + d * f + (0, 0, h * max(0.0, 1 - f ** 2.6) + 0.005), g.unitaire(d) * t.uniform(0.2, 1) + v3(t.uniform(-0.8, 0.8), t.uniform(-0.8, 0.8), t.uniform(-0.5, 0.3)), t.uniform(0.09, 0.22), 0.012, t.uniform(0.6, 1.0))


def poulailler(F, n, graine):
    """Un poulailler de planches sur quatre pieds, son échelle, sa trappe, son toit de bardeaux."""
    t = random.Random(graine)
    x1, y1, z0, z1 = 0.58, 0.44, 0.46, 1.10
    pente = math.radians(38)
    faite = z1 + x1 * math.tan(pente)
    for k, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        g.poutre(F, (sx * x1, sy * y1, SOL), (sx * x1, sy * y1, z1 + 0.02), 0.075, 0.075, max(1, n), graine + k, dos=True, variation=0.4)
    g.planche(F, (-x1 - 0.03, 0, z0), (x1 + 0.03, 0, z0), 2 * y1 + 0.08, 0.035, max(1, n), graine + 5, dehors=(0, 0, 1), couche="planches", dos=True)
    pignon = lambda f: z1 + (x1 - abs(2 * f - 1) * x1) * math.tan(pente) - 0.02
    _bardage(F, n, (-x1, -y1 - 0.02, 0), (x1, -y1 - 0.02, 0), z0, pignon, (0, -1, 0), graine + 10, 0.115, trou=(0.36, 0.64, z0 + 0.02, z0 + 0.36))
    _bardage(F, n, (x1, y1 + 0.02, 0), (-x1, y1 + 0.02, 0), z0, pignon, (0, 1, 0), graine + 20, 0.13)
    for s in (-1, 1):
        _bardage(F, n, (s * (x1 + 0.02), -y1, 0), (s * (x1 + 0.02), y1, 0), z0, lambda f: z1, (s, 0, 0), graine + 30 + s, 0.13)
    if n < 2:
        _pan(F, [(-0.17, -y1 + 0.02, z0), (0.17, -y1 + 0.02, z0), (0.17, -y1 + 0.02, z0 + 0.38), (-0.17, -y1 + 0.02, z0 + 0.38)], (0, -1, 0), "couleurs", 0.0, 0.0, [case("charbon", 0.1, 0.1), case("charbon", 0.3, 0.1), case("charbon", 0.3, 0.3), case("charbon", 0.1, 0.3)])
        # La trappe levée.
        g.planche(F, (0.0, -y1 - 0.045, z0 + 0.34), (0.01, -y1 - 0.052, z0 + 0.66), 0.31, 0.02, max(1, n), graine + 44, dehors=(0, -1, 0), couche="planches", dos=True, variation=0.65)
    a, b = v3(0.02, -1.30, -0.06), v3(0.0, -y1 - 0.03, z0 + 0.01)  # l'échelle : une planche et ses tasseaux
    g.planche(F, a, b, 0.20, 0.028, max(1, n), graine + 45, dehors=(0, -0.5, 1), couche="poutre", dos=True, variation=0.7)
    for q in range(6 if n == 0 else 0):
        c = a + (b - a) * (0.16 + 0.14 * q) + v3(0, -0.010, 0.022)
        g.poutre(F, c - (0.095, 0, 0), c + (0.095, t.uniform(-0.01, 0.01), 0), 0.022, 0.018, 1, graine + 50 + q, dehors=(0, -0.5, 1), dos=True)
    ex, long_ = v3(0, 1, 0), (x1 + 0.17) / math.cos(pente)
    for s in (-1, 1):
        a = v3(s * (x1 + 0.17), -s * -0.60 if s > 0 else 0.60, faite - (x1 + 0.17) * math.tan(pente) + 0.03)
        a = v3(s * (x1 + 0.17), -0.60 if s > 0 else 0.60, a[2])
        _bardeaux(F, n, a, ex * s, (-s * math.cos(pente), 0, math.sin(pente)), 1.20, long_, graine + 60 + s)
    g.poutre(F, (0, -0.63, faite + 0.055), (0, 0.63, faite + 0.055), 0.15, 0.05, max(1, n), graine + 70, dehors=(0, 0, 1), dos=True, variation=0.5)
    for s in (-1, 1) if n < 2 else ():
        for y in (-1, 1):
            q = [v3(s * u, y * (y1 + 0.052), faite - abs(u) * math.tan(pente) - 0.035) for u in (0.0, x1 + 0.10)]
            g.planche(F, q[0], q[1], 0.10, 0.02, 1, graine + 72 + 2 * s + y, dehors=(0, y, 0), couche="poutre", dos=False, variation=0.55)
    if n < 2:
        _paille(F, n, (0.05, -0.02, -0.02), (0.42, 0.30), 0.10, graine + 80, brins=16)


def _muret(F, n, a, b, h, graine, epais=0.34):
    """Un muret de pierres sèches de a à b, sa crête inégale coiffée de pierres."""
    a, b, t = v3(*a), v3(*b), random.Random(graine)
    l = float(np.linalg.norm(b - a))
    d = (b - a) / l
    w, bruit = v3(-d[1], d[0], 0), _bruit(graine, max(1.5, l))
    nx, nz = (max(2, round(l / 0.19)), 5) if n == 0 else (max(1, round(l / 0.7)), 1) if n == 1 else (1, 1)
    crete, cotes = lambda x: h + 0.035 * bruit(x, 1.0) * (1 if n < 2 else 0), {}
    for s in (-1, 1):  # la face avant, puis l'arrière, tourné
        du, ids = t.uniform(0, 3), []
        for j in range(nz + 1):
            ligne = []
            for i in range(nx + 1):
                x = l * (i / nx if s < 0 else 1 - i / nx)
                z = SOL + (crete(x) - SOL) * j / nz
                creux = g.creuser("moellons", 3.0, x + du, z, 0.07) + 0.02 * bruit(x, z * 2) if n == 0 else 0.0
                ligne.append(F.sommet(a + d * x + w * s * (epais / 2 * (1.12 - 0.22 * j / nz) - creux) + (0, 0, z)))
            ids.append(ligne)
        for j in range(nz):
            for i in range(nx):
                q = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))
                F.face([ids[p][o] for p, o in q], "moellons", [(l * (o / nx if s < 0 else 1 - o / nx) * (1 if s < 0 else -1) + du, F.points[ids[p][o]][2]) for p, o in q], 0.5, 0.0, n == 0)
        cotes[s] = ids
    for i, dehors in ((0, -d), (nx, d)):  # les deux bouts rejoignent les faces là où leur relief les a menées
        for j in range(nz):
            p = [F.points[cotes[-1][j][i]], F.points[cotes[1][j][nx - i]], F.points[cotes[1][j + 1][nx - i]], F.points[cotes[-1][j + 1][i]]]
            _pan(F, p, dehors, "moellons", 0.5, 0.0, [(e, q[2]) for e, q in zip((0, epais, epais, 0), p)])
    for i in range(nx):  # le dessus, d'une face à l'autre : entre les pierres de la crête, on ne voit pas dedans
        p = [F.points[cotes[-1][nz][i]], F.points[cotes[-1][nz][i + 1]], F.points[cotes[1][nz][nx - i - 1]], F.points[cotes[1][nz][nx - i]]]
        _pan(F, p, (0, 0, 1), "moellons", 0.2 if n == 0 else 0.6)
    x = 0.0
    while x < l - 0.05 and n == 0:
        pas = min(l - x, t.uniform(0.20, 0.36))
        K = g.Forme()
        _caillou(K, (0, 0, 0), (pas * 0.56, epais * t.uniform(0.46, 0.60), t.uniform(0.055, 0.08)), 1, graine + int(x * 100))
        F.ajouter(K.tourner(math.atan2(d[1], d[0]) + t.uniform(-0.12, 0.12), "z"), a + d * (x + pas / 2) + (0, 0, crete(x + pas / 2) + 0.012))
        x += pas


def soue(F, n, graine):
    """Une soue : une petite cour de pierres sèches ouverte devant, un abri bas sous deux pans de chaume, la paille, l'auge."""
    t = random.Random(graine)
    _muret(F, n, (-1.225, 0.83, 0), (1.225, 0.83, 0), 0.74, graine)
    for s in (-1, 1):
        _muret(F, n, (s * 1.02, -0.72, 0), (s * 1.02, 0.70, 0), 0.68, graine + 3 + s)
    _muret(F, n, (-1.225, -0.83, 0), (-0.38, -0.83, 0), 0.60, graine + 7)
    _muret(F, n, (0.50, -0.83, 0), (1.225, -0.83, 0), 0.62, graine + 9)
    yf, zf, y0, ze = 0.40, 1.17, -0.20, 0.80  # le faîte, l'égout de devant
    pente = math.atan2(zf - ze, yf - y0)
    for k, x in enumerate((-0.40, 0.42) if n < 2 else ()):
        g.tube(F, [(x, -0.10, SOL), (x + t.uniform(-0.03, 0.03), -0.11, 0.80)], [0.050, 0.042], 7 if n == 0 else 5, "rondins", graine=graine + 20 + k)
    if n < 2:
        g.tube(F, [(-1.12, -0.11, 0.80), (0.0, -0.12, 0.785), (1.12, -0.11, 0.80)], [0.046, 0.044, 0.042], 7 if n == 0 else 5, "rondins", graine=graine + 23)
        for s in (-1, 1):  # les pignons, bardés de planches
            for e in (1, -1):
                _pan(F, [(s * 1.03, -0.12, 0.72), (s * 1.03, 0.90, 0.72), (s * 1.03, 0.90, 0.88), (s * 1.03, yf, zf), (s * 1.03, -0.12, 0.86)], (s * e, 0, 0), "planches", 0.35 if e > 0 else 0.1, 0.0, [(y, z) for y, z in ((-0.12, 0.72), (0.90, 0.72), (0.90, 0.88), (yf, zf), (-0.12, 0.86))])
    long_ = (yf - y0) / math.cos(pente)
    _chaume(F, n, (-1.24, y0, ze), (1, 0, 0), (0, math.cos(pente), math.sin(pente)), 2.48, long_, graine + 30, 0.13)
    _chaume(F, n, (1.24, 2 * yf - y0, ze), (-1, 0, 0), (0, -math.cos(pente), math.sin(pente)), 2.48, long_, graine + 31, 0.13)
    m = (9, 4, 1)[n]  # le faîtage, un boudin de paille
    axe = [v3(-1.25 + 2.50 * q / m, yf, zf + 0.10 + (t.uniform(-0.012, 0.012) if n == 0 else 0)) for q in range(m + 1)]
    g.tube(F, axe, [0.085 * (t.uniform(0.9, 1.1) if n == 0 else 1) for _ in axe], (8, 6, 4)[n], "chaume", graine=graine + 33, variation=0.4)
    if n == 2:
        return
    _paille(F, n, (0.05, 0.25, 0.0), (0.72, 0.42), 0.13, graine + 40, brins=30)
    A = g.Forme()
    _auge(A, n, graine + 50, 0.62, 0.27, 0.22)
    F.ajouter(A.tourner(math.radians(80), "z"), (0.68, -0.40, 0))
    if n == 0:  # la claie qui ferme la cour, tirée de côté
        C = g.Forme()
        _clayon(C, 0, 0.0, 0.58, graine + 60, -1, 0.03, 7, -0.375, 0.375)
        F.ajouter(C.tourner(math.radians(-7), "x").tourner(math.radians(5), "z"), (0.86, -1.10, 0))


def abri(F, n, graine):
    """Un appentis ouvert contre un mur : le bois fendu, le foin, les outils au sec."""
    from kit import buches
    t = random.Random(graine)
    zb, zh, y = 1.62, 2.12, -1.52
    for k, x in enumerate((-1.18, 0.02, 1.18)):
        g.poutre(F, (x, y, SOL), (x + t.uniform(-0.02, 0.02), y, zb), 0.12, 0.12, n, graine + k, dos=True, biseau=0.02)
        if n < 2:
            g.poutre(F, (x, 0.0, zh - 0.07), (x, y - 0.16, zb + 0.02), 0.075, 0.085, max(1, n), graine + 5 + k, dehors=(0, 0, -1), dos=True)
    g.poutre(F, (-1.29, y, zb + 0.02), (1.29, y, zb + 0.02), 0.12, 0.11, n, graine + 8, dos=True)
    for s, x in ((1, -1.18), (-1, 1.18)) if n == 0 else ():
        g.poutre(F, (x, y, 1.22), (x + s * 0.36, y, zb - 0.03), 0.07, 0.06, 0, graine + 9 + s, dos=True)
    pente = math.atan2(zh - zb, -y)
    a = v3(-1.30, y - 0.18, zb + 0.09 - 0.18 * math.tan(pente))
    _bardeaux(F, n, a, (1, 0, 0), (0, math.cos(pente), math.sin(pente)), 2.60, (-y + 0.18) / math.cos(pente), graine + 12)
    haut = lambda f: zh - 0.05 - (zh - zb) * f
    _bardage(F, n, (-1.24, 0.0, 0), (-1.24, y, 0), SOL, haut, (-1, 0, 0), graine + 20, 0.19)
    _bardage(F, n, (1.24, y, 0), (1.24, 0.0, 0), SOL, lambda f: 0.92 + (0.03 * math.sin(9 * f) if n < 2 else 0), (1, 0, 0), graine + 40, 0.21)  # l'autre joue, à mi-hauteur
    B = g.Forme()
    buches(B, n if n else 1, graine + 60, 1.05, 7, 0.42)
    F.ajouter(B, (-0.58, -0.03, 0))
    _paille(F, n, (0.62, -0.58, 0.0), (0.54, 0.50), 0.72, graine + 70, brins=70)
    if n == 2:
        return
    # Des outils contre le mur du fond : un râteau, une faux.
    g.tube(F, [(1.10, -0.62, 0.02), (1.07, -0.40, 0.8), (1.04, -0.10, 1.66)], [0.017, 0.016, 0.014], 6 if n == 0 else 4, "poutre", graine=graine + 80, variation=0.8)
    if n == 0:
        g.poutre(F, (0.84, -0.10, 1.66), (1.23, -0.10, 1.66), 0.035, 0.03, 1, graine + 84, dos=True)
        for k in range(7):
            x = 0.87 + 0.055 * k
            g.poutre(F, (x, -0.11, 1.66), (x, -0.19, 1.68), 0.012, 0.012, 1, graine + 85 + k, dos=True)
        g.tube(F, [(-0.02, -0.46, 0.0), (0.03, -0.24, 0.75), (0.0, -0.06, 1.52)], [0.016, 0.018, 0.015], 6, "poutre", graine=graine + 90, variation=0.6)
        for q, r in ((0.55, 1), (1.05, -1)):
            g.tube(F, [(0.02, -0.30 + 0.16 * q, q), (0.02 + 0.10 * r, -0.34 + 0.16 * q, q + 0.02)], [0.011, 0.011], 5, "poutre", graine=graine + 91)
        lame(F, [(-0.02, -0.07, 1.50), (0.06, -0.08, 1.54), (0.30, -0.11, 1.50), (0.52, -0.14, 1.36), (0.60, -0.15, 1.24), (0.46, -0.135, 1.345), (0.26, -0.105, 1.445)], "robe_grise", [(0.1, 0.5), (0.2, 0.6), (0.5, 0.6), (0.8, 0.5), (0.9, 0.4), (0.75, 0.4), (0.45, 0.45)], 0.6, 0.006)


def clapier(F, n, graine):
    """Un clapier de deux cases à claire-voie, contre un mur ; un lapin blanc y regarde passer."""
    t = random.Random(graine)
    l, p, z0, z1, zh = 0.66, 0.50, 0.24, 0.70, 0.80
    for k, (x, y) in enumerate(((-l, -p), (l, -p), (-l, -0.04), (l, -0.04), (0.0, -p))):
        g.poutre(F, (x, y, SOL if k < 4 else z0), (x, y, (z1 if y < -0.2 else zh)), 0.055, 0.055, max(1, n), graine + k, dos=True)
    g.planche(F, (-l - 0.02, -p / 2, z0), (l + 0.02, -p / 2, z0), p + 0.05, 0.03, max(1, n), graine + 6, dehors=(0, 0, 1), couche="planches", dos=True)
    haut = lambda f: zh - (zh - z1) * f
    for s in (-1, 1):
        _bardage(F, n, (s * (l + 0.02), 0.0, 0), (s * (l + 0.02), -p, 0), z0, haut, (s, 0, 0), graine + 10 + s, 0.16)
        _pan(F, [(s * l, 0.0, z0), (s * l, -p, z0), (s * l, -p, z1), (s * l, 0, zh)], (-s, 0, 0), "planches", 0.15)
    _pan(F, [(-l, -0.03, z0), (l, -0.03, z0), (l, -0.03, zh), (-l, -0.03, zh)], (0, -1, 0), "planches", 0.05)
    if n < 2:
        for s in (-1, 1):  # les deux portes : un cadre et des baguettes
            x0, x1 = (-l + 0.035, -0.035) if s < 0 else (0.035, l - 0.035)
            for z in (z0 + 0.045, z1 - 0.03):
                g.poutre(F, (x0, -p - 0.012, z), (x1, -p - 0.012, z), 0.04, 0.025, 1, graine + 20 + s + int(z * 10), dos=True, variation=0.6)
            m = 8 if n == 0 else 5
            for q in range(m):
                x = x0 + (x1 - x0) * (q + 0.5) / m
                g.tube(F, [(x, -p - 0.012, z0 + 0.04), (x + t.uniform(-0.008, 0.008), -p - 0.012, z1 - 0.025)], [0.0075] * 2, 4 if n == 0 else 3, "rondins", graine=graine + 30 + q, bouts=(False, False))
        _paille(F, n, (-0.34, -0.26, z0 + 0.02), (0.27, 0.20), 0.07, graine + 40, brins=10)
        _paille(F, n, (0.32, -0.25, z0 + 0.02), (0.28, 0.20), 0.09, graine + 41, brins=12)
    if n == 0:  # le lapin, assis derrière ses barreaux
        c = v3(-0.36, -0.36, z0 + 0.13)
        for (x, y, z), r in (((0, 0.05, 0.015), (0.085, 0.11, 0.09)), ((0.0, -0.065, 0.065), (0.052, 0.062, 0.052))):
            K = g.Forme()
            _fruit(K, (0, 0, 0), 1.0, "plume_blanche", 0, t, 0.0, 1.0)
            K.points = [q * r for q in K.points]
            F.ajouter(K, c + (x, y, z))
        for s in (-1, 1):
            lame(F, [c + (s * 0.012, -0.045, 0.10), c + (s * 0.036, -0.04, 0.105), c + (s * 0.044, -0.02, 0.19), c + (s * 0.022, -0.018, 0.195)], "plume_blanche", [(0.3, 0.2), (0.6, 0.2), (0.6, 0.8), (0.3, 0.8)], 0.6, 0.008, envers="soies")
    pente = math.atan2(zh - z1, p)
    _bardeaux(F, n, (-l - 0.06, -p - 0.10, z1 + 0.035 - 0.10 * math.tan(pente)), (1, 0, 0), (0, math.cos(pente), math.sin(pente)), 2 * l + 0.12, (p + 0.09) / math.cos(pente), graine + 50, 0.016)


def _pigeon(F, n, c, cap, t, nom="plume_blanche"):
    """Un pigeon posé en c, le bec tourné de `cap` radians à partir de -y."""
    P = g.Forme()
    fuseau(P, [v3(0, 0.165, 0.055), v3(0, 0.095, 0.068), v3(0, 0.03, 0.078), v3(0, -0.035, 0.092), v3(0, -0.062, 0.135), v3(0, -0.088, 0.158), v3(0, -0.108, 0.150)] if n == 0 else [v3(0, 0.165, 0.055), v3(0, 0.0, 0.080), v3(0, -0.085, 0.150)],
           [0.018, 0.034, 0.052, 0.046, 0.026, 0.025, 0.010] if n == 0 else [0.012, 0.055, 0.022], 6 if n == 0 else 4, nom, t.uniform(0.6, 1.0), bouts=(True, True))
    if n == 0:
        fuseau(P, [v3(0, -0.106, 0.150), v3(0, -0.130, 0.142)], [0.007, 0.0], 3, "gaude", 0.3, bouts=(False, False))
    F.ajouter(P.tourner(cap, "z"), c)


def colombier(F, n, graine):
    """Un colombier sur son poteau : une maisonnette à douze trous, un toit pointu, des pigeons blancs qui rentrent."""
    t = random.Random(graine)
    g.poutre(F, (0, 0, -0.5), (0, 0, 2.30), 0.16, 0.16, n, graine, dos=True, biseau=0.03)
    if n < 2:
        for k, (x, y) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
            g.poutre(F, (x * 0.06, y * 0.06, 1.80), (x * 0.34, y * 0.34, 2.28), 0.06, 0.06, max(1, n), graine + 1 + k, dehors=(y, -x, 0), dos=True)
    for k in range(4 if n < 2 else 1):
        y = -0.33 + 0.22 * k if n < 2 else 0.0
        g.planche(F, (-0.46, y, 2.32), (0.46 + t.uniform(-0.02, 0.02), y, 2.32), 0.215 if n < 2 else 0.88, 0.035, max(1, n), graine + 6 + k, dehors=(0, 0, 1), couche="poutre", dos=True)
    r, z0, z1 = 0.32, 2.335, 2.93
    for k, (dx, dy) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
        w = v3(-dy, dx, 0)  # la droite de qui regarde cette face
        for q in range(3 if n < 2 else 1):  # trois planches de bois clair par face
            m = 3 if n < 2 else 1
            u0, u1 = -r + 2 * r * q / m + (0.003 if q else 0), -r + 2 * r * (q + 1) / m - (0.003 if q < m - 1 else 0)
            _pan(F, [v3(dx * r, dy * r, 0) + w * u + (0, 0, z) for u, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))], (dx, dy, 0), "bois_clair", t.uniform(0.15, 0.55) if n < 2 else 0.35, 0.1, [(z, u + k) for u, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))])
        if n == 0:
            g.poutre(F, v3((dx - dy) * r, (dy + dx) * r, z0), v3((dx - dy) * r, (dy + dx) * r, z1), 0.045, 0.045, 1, graine + 40 + k, dehors=(dx, dy, 0), dos=True)
        for x, z in ((-0.14, 2.50), (0.14, 2.50), (0.0, 2.76)) if n < 2 else ((0.0, 2.62),):  # les trous d'envol, un perchoir dessous
            c = v3(dx * (r + 0.006), dy * (r + 0.006), z) + w * x
            m, rayon = (8, 5, 4)[n], 0.062 if n < 2 else 0.12
            _pan(F, [c + w * rayon * math.cos(q) + (0, 0, rayon * 1.15 * math.sin(q)) for q in (2 * math.pi * i / m for i in range(m))], (dx, dy, 0), "couleurs", 0.0, 0.0, [case("charbon", 0.3 + 0.02 * i, 0.3) for i in range(m)])
            if n == 0:
                g.tube(F, [c + (0, 0, -0.092), c + v3(dx, dy, 0) * 0.085 + (0, 0, -0.092)], [0.009, 0.009], 4, "rondins", graine=graine + k)
    # Quatre pans de bardeaux en pointe.
    demi, hz = 0.47, 3.52
    for k in range(4):
        T, base, rangs_ = g.Forme(), z1 - 0.06, (6, 3, 1)[n]
        for q in range(rangs_):
            f0, f1 = q / rangs_, (q + 1) / rangs_ + (0.03 if q < rangs_ - 1 else 0)
            x0, x1 = demi * (1 - f0), max(0.004, demi * (1 - f1))
            m = max(1, round(2 * x0 / 0.16)) if n == 0 else 1
            for i in range(m):
                u0, u1 = i / m, (i + 1) / m
                h = 0.022 * (t.uniform(0.6, 1.7) if n == 0 else 1 if n == 1 else 0)
                p = [v3(-x0 + 2 * x0 * u, -x0, base + (hz - base) * f0) + v3(0, -h * 0.75, h * 0.6) for u in (u0, u1)] + [v3(-x1 + 2 * x1 * u, -x1, base + (hz - base) * f1) for u in (u1, u0)]
                v = t.random()
                T.plaque(p, "bardeaux", [(-x0 + 2 * x0 * u0, f0 * 0.75), (-x0 + 2 * x0 * u1, f0 * 0.75), (-x1 + 2 * x1 * u1, f1 * 0.75), (-x1 + 2 * x1 * u0, f1 * 0.75)], v)
                if n < 2:
                    T.plaque([p[0] + (0, 0.02, -0.025), p[1] + (0, 0.02, -0.025), p[1], p[0]], "bardeaux", [(0, 0), (0.1, 0), (0.1, 0.02), (0, 0.02)], v * 0.4)
        T.plaque([(demi, -demi, base - 0.01), (-demi, -demi, base - 0.01), (0, 0, base + 0.05)], "planches", [(1, 0), (0, 0), (0.5, 0.5)], 0.2)
        F.ajouter(T.tourner(k * math.pi / 2, "z"))
    fuseau(F, [(0, 0, hz - 0.06), (0, 0, hz + 0.02), (0, 0, hz + 0.08)], [0.035, 0.042, 0.0], (6, 4, 3)[n], "cuir", 0.2, bouts=(False, False))
    for c, cap in (((0.25, -0.40, 2.338), 0.4), ((-0.30, -0.395, 2.338), -1.2), ((0.40, 0.10, 2.338), 2.0), ((-0.14, -0.41, 2.41), 3.3))[:4 if n == 0 else 2 if n == 1 else 0]:
        _pigeon(F, n, c, cap, t)


# ---------- La cour ----------

def fumier(F, n, graine):
    """Un tas de fumier : paille et terre mêlées, jetées à la fourche ; une planche le retient, la fourche y est plantée."""
    t, b = random.Random(graine), _bruit(graine, 2 * math.pi)
    k, m = ((26, 8), (12, 4), (6, 3))[n]
    bosses = ((-0.32, 0.10, 0.62, 0.40), (0.30, 0.22, 0.52, 0.34), (0.42, -0.28, 0.34, 0.26), (-0.55, -0.30, 0.30, 0.25), (0.02, -0.42, 0.30, 0.28))  # x, y, hauteur, largeur

    def sur(a, f):
        """Le point du tas à l'angle a, à la part f de son rayon : cinq pelletées qui se touchent, et un pied qui s'étale."""
        bord = 1 + (0.13 * b(a, 0.0) if n < 2 else 0.08)
        x, y = 1.0 * f * bord * math.cos(a), 0.82 * f * bord * math.sin(a)
        z = math.log(sum(math.exp(9 * h * math.exp(-((x - p) ** 2 + (y - q) ** 2) / (2 * l * l))) for p, q, h, l in bosses) / len(bosses)) / 9
        return v3(x, y, (z * 1.18 + 0.05 * b(a, f * 2.2) * (n < 2)) * (1 - f ** 5) + 0.05 * (1 - f))
    rangs = [f for f in (1.0, *(((m - 1 - j) / (m - 1)) ** 0.8 for j in range(1, m - 1)), 0.01)]
    _nappe(F, [[sur(2 * math.pi * i / k, 1.0) * (1.02, 1.02, 0) + (0, 0, SOL) for i in range(k)]] + [[sur(2 * math.pi * i / k, f) for i in range(k)] for f in rangs], "fumier", (0.3, 0.7, 1.0)[n], (max(1, k // 4), 2), ferme=True)
    if n == 2:
        g.planche(F, (-0.92, -0.80, 0.09), (0.38, -0.86, 0.07), 0.24, 0.035, 2, graine + 3, dehors=(0, -1, 0.1), couche="poutre", dos=True, variation=0.3)
        return
    for q in range(170 if n == 0 else 26):  # la paille, couchée sur la pente
        a, f = t.uniform(0, 6.3), t.uniform(0.02, 0.97) ** 0.6
        p, bas = sur(a, f), sur(a + t.uniform(-0.3, 0.3), min(1.0, f + 0.15))
        d = g.unitaire((bas - p) * t.choice((1, 1, -0.6)) + v3(t.uniform(-0.08, 0.08), t.uniform(-0.08, 0.08), 0)) + v3(0, 0, t.uniform(-0.05, 0.22))
        _brin(F, p + (0, 0, 0.006), d, t.uniform(0.10, 0.28), 0.018 if n == 0 else 0.035, t.uniform(0.5, 1.0))
    g.planche(F, (-0.92, -0.78, 0.09), (0.38, -0.84, 0.07), 0.24, 0.035, max(1, n), graine + 3, dehors=(0, -1, 0.1), couche="poutre", dos=True, variation=0.3)
    for x in (-0.80, 0.22):
        g.tube(F, [(x, -0.88, SOL), (x + 0.01, -0.865, 0.30)], [0.028, 0.022], 5 if n == 0 else 4, "rondins", graine=graine + int(x * 10))
    pied, haut = v3(-0.18, 0.0, 0.52), v3(0.16, -0.22, 1.66)
    g.tube(F, [pied, (pied + haut) / 2 + (0.012, 0, 0), haut], [0.017, 0.016, 0.017], 6 if n == 0 else 4, "poutre", graine=graine + 9, variation=0.8)


def _auge(F, n, graine, l, large, h):
    """Une auge creusée dans une demi-bille, l'eau au fond."""
    t = random.Random(graine)
    k, m = ((9, 7), (6, 2), (4, 1))[n]
    r, bout = large / 2, min(0.07, l * 0.09)
    dehors, dedans = [], []
    for i in range(m + 1):
        x = -l / 2 + l * i / m
        e = 1 + (t.uniform(-0.04, 0.04) if n == 0 else 0)
        dehors.append([v3(x, -math.cos(a) * r * e, 0.02 + (h - 0.02) * (1 - math.sin(a)) + (t.uniform(-0.006, 0.006) if n == 0 else 0)) for a in (math.pi * q / k for q in range(k + 1))])
        xi = max(-l / 2 + bout, min(l / 2 - bout, x))
        dedans.append([v3(xi, -math.cos(a) * (r - 0.045), h - (h - 0.075) * math.sin(a)) for a in (math.pi * q / k for q in range(k + 1))])
    _nappe(F, dehors, "rondins", 0.55, metres=(large * 1.6 / k, l / m), usure=0.1)
    _nappe(F, [d[::-1] for d in dedans], "poutre", 0.25, metres=(large * 1.6 / k, l / m), usure=0.1)
    for i in range(m):
        for q in (0, k):  # le dessus des deux longs bords
            _pan(F, [dehors[i][q], dehors[i + 1][q], dedans[i + 1][q], dedans[i][q]], (0, 0, 1), "poutre", 0.75, 0.5, [(0, l * i / m), (0, l * (i + 1) / m), (0.05, l * (i + 1) / m), (0.05, l * i / m)])
    for i, s in ((0, -1), (m, 1)):  # les deux bouts pleins : le bois debout dehors, la paroi dedans, le dessus entre eux
        _pan(F, dehors[i], (s, 0, 0), "bois_clair", 0.35, 0.0, [(p[1], p[2]) for p in dehors[i]])
        _pan(F, dedans[i], (-s, 0, 0), "poutre", 0.2, 0.0, [(p[1], p[2]) for p in dedans[i]])
        _pan(F, [dehors[i][0], dehors[i][k], dedans[i][k], dedans[i][0]], (0, 0, 1), "poutre", 0.8, 0.5, [(0, 0), (large, 0), (large, bout), (0, bout)])
    z = h - 0.065
    dy = (r - 0.045) * math.sqrt(max(0.05, 1 - (0.065 / (h - 0.075)) ** 2)) * 0.98
    _pan(F, [(-l / 2 + bout, -dy, z), (l / 2 - bout, -dy, z), (l / 2 - bout, dy, z), (-l / 2 + bout, dy, z)], (0, 0, 1), "fer", 0.3)


def auge(F, n, graine):
    """Une auge de bois pleine d'eau, calée sur deux pierres."""
    A = g.Forme()
    _auge(A, n, graine, 1.5, 0.46, 0.34)
    F.ajouter(A.tourner(math.radians(1.2), "y"), (0, 0, 0.13))
    for k, x in enumerate((-0.48, 0.46)):
        g.bloc(F, x - 0.12, x + 0.12, -0.19, 0.19, SOL, 0.17, n, graine + k, faces="agdhf", biseau=0.035, jeu=0.016)
    if n == 0:
        t = random.Random(graine)
        for k in range(7):
            _touffe(F, (t.uniform(-0.65, 0.65), t.choice((-1, 1)) * t.uniform(0.17, 0.22), -0.02), 0.06, t.uniform(0.08, 0.17), 5, "feuille", t, 0.0, 0.015, 0.7, 1, vent=0.04)


def mangeoire(F, n, graine):
    """Un râtelier double : deux échelles en V sur leurs croix de bois, le foin entre elles."""
    t = random.Random(graine)
    for k, x in enumerate((-0.80, 0.80)):
        for s in (-1, 1):
            g.tube(F, [(x + s * 0.02, s * 0.34, SOL), (x + s * 0.02, -s * 0.33, 1.06)], [0.040, 0.034], (7, 5, 3)[n], "rondins", graine=graine + 2 * k + s)
    for s in (-1, 1):
        for q, (y, z) in enumerate(((0.045, 0.50), (0.335, 1.00))):
            g.tube(F, [(-0.90, s * y, z), (0.0, s * (y + 0.008), z - 0.012), (0.90, s * y, z)] if n < 2 else [(-0.90, s * y, z), (0.90, s * y, z)], [0.028] * (3 if n < 2 else 2), (6, 4, 3)[n], "rondins", graine=graine + 10 + 3 * q + s)
        m = (11, 6, 0)[n]
        for q in range(m):
            x = -0.72 + 1.44 * q / (m - 1)
            g.tube(F, [(x, s * 0.05, 0.49), (x + t.uniform(-0.02, 0.02), s * 0.335, 1.01)], [0.012, 0.011], 5 if n == 0 else 3, "rondins", graine=graine + 20 + q + 15 * s, bouts=(False, True))
    # Le foin déborde.
    b, nx = _bruit(graine, 1.6), (12, 6, 2)[n]
    coupe = ((-0.02, 0.50), (-0.19, 0.80), (-0.27, 1.00), (-0.17, 1.10), (0.0, 1.13), (0.17, 1.10), (0.27, 1.00), (0.19, 0.80), (0.02, 0.50)) if n < 2 else ((-0.02, 0.50), (-0.28, 1.0), (0.0, 1.10), (0.28, 1.0), (0.02, 0.50))
    grille = [[v3(-0.74 + 1.48 * i / nx, y * (1 + 0.12 * b(i * 0.13, y * 3, z)), z - (0.12 if i in (0, nx) and z > 0.9 else 0) + 0.05 * b(i * 0.13, y * 2, z * 2) * (z > 0.6)) for i in range(nx + 1)] for y, z in coupe]
    _nappe(F, grille, "chaume", 0.9, metres=(1.48 / nx, 0.18 if n < 2 else 0.4))
    for i, s in ((0, -1), (nx, 1)):
        p = [ligne[i] for ligne in grille]
        _pan(F, p, (s, 0, 0), "chaume", 0.7, 0.0, [(q[1], q[2]) for q in p])
    for q in range((110, 20, 0)[n]):
        s, h = t.choice((-1, 1)), t.random()
        cote = q % 4 > 0
        p = v3(t.uniform(-0.74, 0.74), s * (0.06 + 0.24 * h), 0.55 + 0.48 * h) if cote else v3(t.uniform(-0.7, 0.7), t.uniform(-0.26, 0.26), 1.10)
        _brin(F, p, (t.uniform(-0.8, 0.8), s * t.uniform(0.25, 0.8), t.uniform(-1.4, 0.0) if cote else t.uniform(-0.1, 0.45)), t.uniform(0.10, 0.26), 0.014 if n == 0 else 0.03, t.uniform(0.6, 1.0))
    if n == 0:
        _paille(F, 0, (0.15, -0.05, -0.01), (0.62, 0.30), 0.05, graine + 50, brins=34)


def puits_a_balancier(F, n, graine):
    """Un puits à balancier : la margelle, le poteau fourchu derrière, la longue perche lestée d'une pierre, le seau pendu."""
    from kit import seau
    t, r0, r1 = random.Random(graine), 0.50, 0.76
    if n == 2:
        _moulure(F, 2, [(r1, SOL), (r1 * 0.97, 0.62), (r0, 0.62), (r0, 0.30)], 8, graine)
        _rond_d_eau(F, 0.32, r0, 8)
    else:
        for q in range(3):
            _couronne(F, n, r1, r0, SOL + 0.31 * q, SOL + 0.31 * (q + 1) - 0.006, 9, graine + 40 * q, ("a", "agdhb", "agdhf")[q] if n == 0 else ("a", "a", "ahf")[q], 0.5 * (q % 2), 0.030, 0.012, 0.025)
        g.tube(F, [(0, 0, SOL), (0, 0, 0.58)], [r1 * 0.90] * 2, 18, "moellons", bouts=(False, False), variation=0.1)  # le cœur du mur, au fond des joints
        _moulure(F, n, [(r0 * 1.03, 0.42), (r0 * 1.03, 0.18)], 10, graine, "moellons", 0.1)  # la paroi : du haut vers le bas, elle regarde l'axe
        _rond_d_eau(F, 0.20, r0 * 1.04, 10)
    # Le poteau : un tronc fourchu, à deux mètres derrière.
    py, pz = 1.95, 2.35
    _bois(F, [(0.02, py, -0.5), (0.0, py, 0.4), (0.03, py - 0.02, 1.2), (0.0, py, 1.95)], 0.105, 0.085, n, graine + 5, cotes=(9, 6, 4)[n], souple=True)
    for s in (-1, 1):
        _bois(F, [(s * 0.02, py, 1.86), (s * 0.10, py, 2.10), (s * 0.13, py, 2.34), (s * 0.15, py + 0.01, 2.56)], 0.062, 0.042, n, graine + 6 + s, cotes=(7, 5, 3)[n])
    if n < 2:
        g.tube(F, [(-0.22, py, pz), (0.22, py, pz)], [0.020, 0.020], 6 if n == 0 else 4, "poutre", graine=graine + 8)
    # La perche bascule sur sa cheville : le gros bout, lesté, derrière ; la pointe au-dessus du puits.
    pente = math.radians(46)
    d, c = v3(0, -math.cos(pente), math.sin(pente)), v3(0.0, py, pz)
    pointe, culot = c + d * 2.80, c - d * 1.35
    _bois(F, [culot, c - d * 0.65 + (0.015, 0, -0.01), c, c + d * 1.4 + (-0.02, 0, 0.04), pointe], 0.082, 0.030, n, graine + 9, cotes=(8, 5, 4)[n])
    pierre = culot + v3(0, 0.02, -0.12)
    _caillou(F, pierre, (0.17, 0.21, 0.16), n, graine + 10, variation=0.5)
    for s in (-0.07, 0.08) if n == 0 else ():
        g.tube(F, [pierre + v3(math.cos(q) * 0.180, s, math.sin(q) * 0.175 + (0.08 if math.sin(q) > 0.6 else 0)) for q in (2 * math.pi * i / 10 for i in range(11))], [0.011] * 11, 4, "toile", graine=graine, bouts=(False, False), variation=0.4)
    # La tige de bois et son seau, à portée de main au-dessus de l'eau.
    bas = v3(0.0, 0.02, 1.12)
    _bois(F, [pointe, pointe + (bas - pointe) * 0.35 + (0.02, 0, 0), pointe + (bas - pointe) * 0.7, bas], 0.017, 0.015, n, graine + 12, cotes=(5, 3, 3)[n])
    if n < 2:
        seau(F, bas + v3(0, 0, -0.47), n, graine + 20)
    else:
        g.tube(F, [bas + v3(0, 0, -0.47), bas + v3(0, 0, -0.17)], [0.13, 0.155], 5, "poutre", graine=graine)


def epouvantail(F, n, graine):
    """Un épouvantail : deux perches en croix, une vieille cotte bourrée de paille, un chapeau crevé."""
    t = random.Random(graine)
    g.tube(F, [(0.02, 0, SOL), (0.0, 0, 0.8), (0.01, 0, 1.62)] if n < 2 else [(0.02, 0, SOL), (0.01, 0, 1.62)], [0.027, 0.025, 0.022] if n < 2 else [0.027, 0.022], (6, 4, 3)[n], "rondins", graine=graine)
    g.tube(F, [(-0.66, 0.0, 1.30), (0.0, 0.03, 1.33), (0.66, 0.0, 1.27)] if n < 2 else [(-0.66, 0, 1.30), (0.66, 0, 1.27)], [0.019] * (3 if n < 2 else 2), (6, 4, 3)[n], "rondins", graine=graine + 1)
    # La cotte : un tronc qui s'évase, sa lisière en loques, le col serré au cou.
    k, phases = (14, 8, 5)[n], [t.uniform(0, 6.3) for _ in range(3)]
    ronds = []
    for j, (z, rx, ry) in enumerate(((0.50, 0.275, 0.20), (0.66, 0.245, 0.175), (0.86, 0.19, 0.135), (1.08, 0.20, 0.135), (1.28, 0.21, 0.11), (1.37, 0.11, 0.080), (1.405, 0.050, 0.050)) if n < 2 else ((0.50, 0.275, 0.20), (0.86, 0.19, 0.135), (1.28, 0.21, 0.11), (1.40, 0.05, 0.05))):
        ronds.append([v3(math.cos(a) * rx * e, math.sin(a) * ry * e, z + (t.uniform(-0.075, 0.05) if j == 0 and n < 2 else 0)) for a in (2 * math.pi * i / k for i in range(k)) for e in (1 + (0.10 * math.sin(5 * a + phases[0] + z) + 0.05 * math.sin(8 * a + phases[1])) * (1.4 - z) if n < 2 else 1,)])
    if n == 2:
        _pan(F, ronds[0], (0, 0, -1), "couleurs", 0.1, 0.0, [case("haillon", 0.5 + 0.3 * math.cos(1.26 * i), 0.3 + 0.2 * math.sin(1.26 * i)) for i in range(k)])
    for sens in (1, -1) if n < 2 else (1,):
        ids = [[F.sommet(p if sens > 0 else p * (0.985, 0.985, 1)) for p in l] for l in ronds]
        for j in range(len(ids) - 1):
            for i in range(k):
                q = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))[::sens]
                F.interieur = tuple(max(0.0, 0.35 - 0.12 * a) for a, _ in q)
                F.face([ids[a][b % k] for a, b in q], "couleurs", [case("haillon", replier(2 * b / k), a / (len(ids) - 1)) for a, b in q], 0.55 if sens > 0 else 0.1, 0.0, True)
    F.interieur = 0.0
    for s in (-1, 1):  # les manches, d'où sort la paille
        m = (8, 5, 4)[n]
        axe = [v3(s * x, 0.0, z) for x, z in ((0.10, 1.29), (0.30, 1.275), (0.50, 1.255 if s < 0 else 1.235))]
        rond = [[p + v3(0, math.cos(a) * r, math.sin(a) * r - (0.035 * (q / 2) if math.sin(a) < 0 else 0)) for a in (2 * math.pi * i / m for i in range(m))] for q, (p, r) in enumerate(zip(axe, (0.082, 0.078, 0.092)))]
        for e in (1, -1) if n < 2 else (1,):
            _nappe(F, [l[::s * e] for l in rond] if e > 0 else [[p * (1, 0.96, 1) for p in l[::s * e]] for l in rond], "haillon", 0.7 if e > 0 else 0.0, (max(1, m // 2), 2), (0, 1), ferme=True)
        if n == 2:
            _pan(F, rond[-1], (s, 0, 0), "chaume", 0.6)
        for q in range((13, 4, 0)[n]):
            a = t.uniform(0, 6.3)
            _brin(F, axe[-1] + v3(-s * 0.03, math.cos(a) * 0.045, math.sin(a) * 0.045), (s * 1.0, math.cos(a) * 0.4, math.sin(a) * 0.4 - 0.3), t.uniform(0.12, 0.22), 0.016 if n == 0 else 0.03)
    for q in range((18, 5, 0)[n]):  # la paille au bas de la cotte
        a = t.uniform(0, 6.3)
        _brin(F, (math.cos(a) * 0.20, math.sin(a) * 0.14, 0.60), (math.cos(a) * 0.3, math.sin(a) * 0.3, -1), t.uniform(0.14, 0.26), 0.018 if n == 0 else 0.035)
    # La tête : un sac noué, deux trous d'yeux, le chapeau par-dessus.
    c, T = v3(0.01, -0.005, 1.545), g.Forme()
    _fruit(T, (0, 0, 0), 1.0, "ecru", min(n, 1), t, 0.0, 1.0)
    T.points = [p * (0.115, 0.115, 0.145) for p in T.points]
    F.ajouter(T, c)
    if n == 0:
        for s in (-1, 1):
            _pan(F, [c + v3(s * 0.042 + 0.017 * math.cos(q), -0.116, 0.012 + 0.019 * math.sin(q)) for q in (2 * math.pi * i / 6 for i in range(6))], (0, -1, 0), "couleurs", 0.0, 0.0, [case("charbon", 0.3 + 0.01 * i, 0.3) for i in range(6)])
        g.tube(F, [(0.01 + 0.062 * math.cos(q), 0.062 * math.sin(q), 1.405) for q in (2 * math.pi * i / 8 for i in range(9))], [0.011] * 9, 4, "toile", graine=graine, bouts=(False, False), variation=0.3)
    m = (12, 7, 5)[n]
    bord = lambda r, z, e=0.0: [c + v3(math.cos(a) * r * (1 + e * math.sin(3 * a + 1)), math.sin(a) * r, z + e * 0.16 * math.sin(2 * a + 0.6) * r / 0.2) for a in (2 * math.pi * i / m for i in range(m))]
    H = g.Forme()
    _nappe(H, [bord(0.245, 0.075, 0.12), bord(0.125, 0.105), bord(0.112, 0.20), bord(0.055, 0.26, 0.1), bord(0.003, 0.25)] if n < 2 else [bord(0.245, 0.078, 0.12), bord(0.11, 0.19), bord(0.004, 0.25)], "cuir", 0.15, (max(1, m // 2), 2), ferme=True)
    _nappe(H, [bord(0.10, 0.098), bord(0.245, 0.072, 0.12)], "cuir", 0.0, (max(1, m // 2), 2), ferme=True)
    F.ajouter(H.tourner(math.radians(7), "y", tuple(c)))


def claie(F, n, graine):
    """Un panneau de clayonnage haut comme la hanche, ses piquets inégaux, un brin qui s'échappe."""
    _clayon(F, n, 0.0, 1.02, graine, -1, 0.02, 15)
    t = random.Random(graine)
    for k in range(4 if n == 1 else 0):
        x = -DEMI + 0.375 * (k + 0.5)
        g.tube(F, [(x, 0, SOL), (x, 0, 1.12)], [0.024, 0.018], 4, "rondins", graine=graine + k, bouts=(False, True))
    for k in range(6 if n == 0 else 0):
        x, z, s = t.uniform(-0.6, 0.5), t.uniform(0.2, 0.95), t.choice((-1, 1))
        _bois(F, [(x, s * 0.03, z), (x + 0.10, s * 0.075, z + 0.03), (x + 0.21, s * 0.12, z + t.uniform(0.02, 0.10))], 0.010, 0.005, 0, graine + 50 + k, cotes=4)


def tas_de_pierres(F, n, graine):
    """Un tas de pierres ramassées au champ, l'herbe déjà entre elles."""
    t = random.Random(graine)
    if n == 2:
        for k, (x, y, z, a, b, c) in enumerate(((-0.27, -0.10, 0.09, 0.42, 0.40, 0.26), (0.28, -0.08, 0.08, 0.42, 0.42, 0.25), (0.02, 0.16, 0.11, 0.52, 0.38, 0.27), (0.0, 0.0, 0.33, 0.33, 0.27, 0.21))):
            _caillou(F, (x, y, z), (a, b, c), 2, graine + k, variation=0.35 + 0.1 * k)
        return
    places = []
    for rang, (combien, r) in enumerate(((11, 1.0), (8, 0.62), (4, 0.25))):
        for k in range(combien):
            a = 2 * math.pi * (k + 0.5 * rang + t.uniform(-0.2, 0.2)) / combien
            places.append((math.cos(a) * 0.46 * r, math.sin(a) * 0.33 * r, 0.03 + 0.145 * rang))
    places += [(0.0, 0.0, 0.10), (0.18, 0.05, 0.14), (-0.2, -0.04, 0.13), (0.02, 0.0, 0.40)]
    for k, (x, y, z) in enumerate(places):
        e = t.uniform(0.75, 1.25) * (1.0 if z < 0.3 else 0.85)
        K = g.Forme()
        _caillou(K, (0, 0, 0), (0.155 * e, 0.115 * e, 0.092 * e), n, graine + k)
        F.ajouter(K.tourner(t.uniform(-0.45, 0.45), "x").tourner(t.uniform(0, 6.3), "z"), (x, y, z + 0.02))
    if n == 0:
        for k in range(9):
            a = t.uniform(0, 6.3)
            _touffe(F, (math.cos(a) * 0.56, math.sin(a) * 0.42, -0.02), 0.07, t.uniform(0.12, 0.24), 6, "feuille" if k % 3 else "feuille_vigne", t, 0.0, 0.015, 0.7, 2, vent=0.05)


def _cuve(F, n, r0, r1, h, graine, cercles, epais=0.028, ventre=0.0):
    """Une cuve de douelles, ouverte : chaque douelle a sa teinte et sa hauteur ; les cercles de fer les serrent."""
    t, k = random.Random(graine), (18, 10, 7)[n]
    zs = (0.0, 0.5, 1.0) if ventre else (0.0, 1.0)
    rayon = lambda f: r0 + (r1 - r0) * f + ventre * math.sin(math.pi * f)
    point = lambda i, r, z: v3(math.cos(2 * math.pi * i / k) * r, math.sin(2 * math.pi * i / k) * r, z)
    for i in range(k):
        v, z1, u = t.random() if n < 2 else 0.5, h + (t.uniform(-0.010, 0.012) if n == 0 else 0), i * 0.13
        for f0, f1 in zip(zs, zs[1:]):
            F.plaque([point(i, rayon(f0), z1 * f0), point(i + 1, rayon(f0), z1 * f0), point(i + 1, rayon(f1), z1 * f1), point(i, rayon(f1), z1 * f1)], "poutre", [(u, f0 * h), (u + 0.12, f0 * h), (u + 0.12, f1 * h), (u, f1 * h)], v, 0.1, True)
        fond = max(0.0, 1 - (0.5 if n < 2 else 0.25))  # la paroi du dedans descend sous l'eau
        F.plaque([point(i, r1, z1), point(i + 1, r1, z1), point(i + 1, r1 - epais, z1), point(i, r1 - epais, z1)], "poutre", [(0, 0), (0.12, 0), (0.12, 0.03), (0, 0.03)], v, 0.8)
        F.plaque([point(i, r1 - epais, z1), point(i + 1, r1 - epais, z1), point(i + 1, rayon(fond) - epais, z1 * fond), point(i, rayon(fond) - epais, z1 * fond)], "poutre", [(0, 0), (0.12, 0), (0.12, 0.3), (0, 0.3)], v * 0.4)
        for f in cercles if n < 2 else ():
            a, b = f, f + 0.045 / h
            q = [point(i, rayon(a) + 0.007, h * a), point(i + 1, rayon(a) + 0.007, h * a), point(i + 1, rayon(b) + 0.007, h * b), point(i, rayon(b) + 0.007, h * b)]
            F.plaque(q, "fer", [(u, 0), (u + 0.13, 0), (u + 0.13, 0.045), (u, 0.045)], 0.5, 0.2, True)
            if n == 0:
                F.plaque([q[3], q[2], point(i + 1, rayon(b) - 0.004, h * b), point(i, rayon(b) - 0.004, h * b)], "fer", [(u, 0), (u + 0.13, 0), (u + 0.13, 0.01), (u, 0.01)], 0.8, 0.2)


def tonneau_d_eau(F, n, graine):
    """Un tonneau défoncé qui recueille la pluie, sa louche au bord."""
    t = random.Random(graine)
    _cuve(F, n, 0.285, 0.300, 0.86, graine, (0.05, 0.24, 0.70, 0.92), ventre=0.062)
    _rond_d_eau(F, 0.775, 0.28, (18, 10, 7)[n], 0.35)
    if n == 2:
        return
    g.tube(F, [(0.05, -0.02, 0.80), (0.18, -0.12, 0.87), (0.36, -0.26, 0.965)], [0.011, 0.011, 0.012], 5 if n == 0 else 3, "poutre", graine=graine + 3, variation=0.8)
    if n == 0:
        for k in range(3):  # trois feuilles mortes sur l'eau
            a = t.uniform(0, 6.3)
            _feuille(F, (math.cos(a) * 0.15, math.sin(a) * 0.15, 0.781), (math.sin(a), math.cos(a), 0), (0, 0, 1), 0.07, 0.05, t, "cuir", 0.0, 0.03, 0.0, vent=0.0)
        for k in range(8):
            a = t.uniform(0, 6.3)
            _touffe(F, (math.cos(a) * 0.31, math.sin(a) * 0.31, -0.02), 0.06, t.uniform(0.10, 0.2), 5, "feuille", t, 0.0, 0.015, 0.7, 2, vent=0.04)


def cuvier(F, n, graine):
    """Un cuvier à lessive sur ses trois pierres, le linge qui trempe et déborde, le battoir."""
    C = g.Forme()
    _cuve(C, n, 0.455, 0.54, 0.52, graine, (0.10, 0.74))
    F.ajouter(C, (0, 0, 0.16))
    m = (18, 10, 7)[n]
    _pan(F, [(0.45 * math.cos(2 * math.pi * i / m), 0.45 * math.sin(2 * math.pi * i / m), 0.165) for i in range(m)], (0, 0, -1), "planches", 0.2)
    for k in range(3):
        a = 2.1 * k + 0.5
        _caillou(F, (0.33 * math.cos(a), 0.33 * math.sin(a), 0.02), (0.15, 0.12, 0.155), n, graine + 5 + k)
    _rond_d_eau(F, 0.585, 0.505, (18, 10, 7)[n], 0.9)
    # Le linge : trois bosses mouillées et froissées, et un drap qui pend par-dessus le bord.
    for k, (x, y, r, z, nom) in enumerate(((-0.17, 0.10, 0.25, 0.10, "ecru"), (0.17, 0.06, 0.21, 0.08, "ecru"), (-0.02, -0.17, 0.22, 0.07, "guede"))[::1 if n < 2 else 2]):
        b, m = _bruit(graine + k, 2 * math.pi, 1.6), (16, 7, 5)[n]
        rond = lambda f, h: [v3(x + math.cos(a) * r * f * (1 + 0.18 * b(a, f)), y + math.sin(a) * r * f * (1 + 0.18 * b(a, f)), 0.575 + h * (1 + 0.45 * b(a, f * 2, 0.7) * f) + (z * 1.7 * f * (1 - f) * (abs(math.sin(2.5 * a + 5 * f + k)) - 0.6) if n == 0 else 0)) for a in (2 * math.pi * i / m for i in range(m))]
        _nappe(F, [rond(1.0, 0.0), rond(0.80, z * 0.70), rond(0.55, z * 1.05), rond(0.28, z * 1.22), rond(0.02, z * 1.26)] if n == 0 else [rond(1.0, 0.0), rond(0.6, z * 1.1), rond(0.02, z * 1.1)], nom, 0.95 - 0.2 * k, (max(1, m // 2), 2), ferme=True)
    ny, nt = ((7, 9), (3, 5), (1, 3))[n]
    grille = []
    for j in range(nt + 1):
        f, ligne = j / nt, []
        for i in range(ny + 1):
            u = i / ny - 0.5
            a = -math.pi / 2 + 0.55 + u * 0.95
            if f < 0.62:  # du bas pendu jusqu'au bord
                r, z = 0.585 - 0.035 * (1 - f / 0.62) + 0.022 * math.sin(u * 21 + 1) * (1 - f / 0.62), 0.28 + 0.415 * f / 0.62 + (0.03 * math.sin(u * 9) if j == 0 else 0)
            else:
                q = (f - 0.62) / 0.38
                r, z = 0.575 - 0.25 * q, 0.70 + 0.014 * math.sin(q * 3.1) - 0.10 * q ** 1.6
            ligne.append(v3(math.cos(a) * r, math.sin(a) * r, z))
        grille.append(ligne)
    for sens in (1, -1):
        ids = [[F.sommet(p) for p in l] for l in grille]
        for j in range(nt):
            for i in range(ny):
                q = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))[::sens]
                F.interieur = tuple(max(0.0, 0.22 - 0.36 * a / nt) for a, _ in q)
                F.face([ids[a][c] for a, c in q], "couleurs", [case("raye_bleu", c / ny, a / nt) for a, c in q], 0.7, 0.0, True)
    F.interieur = 0.0
    if n < 2:  # le battoir, posé en travers du bord
        g.planche(F, (0.10, 0.30, 0.700), (0.27, 0.50, 0.705), 0.13, 0.025, max(1, n), graine + 30, dehors=(0, 0, 1), couche="bois_clair", dos=True)
        g.tube(F, [(0.27, 0.50, 0.705), (0.40, 0.655, 0.71)], [0.014, 0.013], 5 if n == 0 else 3, "bois_clair", graine=graine + 31)


def inscrire(inscrire_une):
    for f in (planche_chou, planche_poireau, planche_feve, planche_herbes, planche_fleurs, planche_nue, carre_de_simples, haie_taillee, haie_haute, buis_boule, buis_cone,
              treille, tonnelle, vigne, espalier, vigne_grimpante, rosiers, banc_de_gazon, banc_de_pierre, fontaine_de_jardin, poulailler, soue, abri, clapier, colombier,
              fumier, auge, mangeoire, puits_a_balancier, epouvantail, claie, tas_de_pierres, tonneau_d_eau, cuvier):
        inscrire_une(f.__name__, "jardins", 0, f)
    inscrire_une("lierre_0", "jardins", 0, lierre)
    inscrire_une("lierre_1", "jardins", 0, lierre, demi=0.7, h=3.4, etroit=0.45)
