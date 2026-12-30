"""Les pièces de la forteresse, du pont et des terrasses : courtine, tours, porte, chapelle, soutènements.

Même repère que `kit.py` : x le long du mur, vers la droite pour qui le regarde du dehors ; y vers l'intérieur ; z vers
le haut. La trame reste de 1,5 m, un niveau de forteresse fait 3 m. Une tour ronde se bâtit à plat, comme un mur de sa
circonférence, puis se cintre : ses archères, ses corbeaux et ses merlons suivent la courbe.
"""

from __future__ import annotations

import math
import random

import geometrie as g
from geometrie import Forme, v3

TRAVEE, NIVEAU = 1.5, 3.0
COURTINE = 3.0         # la longueur d'un pan de courtine
EPAISSEUR = 1.8        # son épaisseur
CHEMIN = 7.2           # la hauteur de son chemin de ronde
PIED = -7.0            # jusqu'où un mur descend sous son pied : la pente ne le découvre jamais
TOUR = 21.0            # la circonférence d'une tour ronde : sept carreaux de pierre
GROSSE_TOUR = 30.0     # celle d'un donjon rond
GUETTE = 9.0           # celle d'une échauguette
AVANCE = 0.55          # ce qu'un couronnement avance sur son mur
PASSAGE = (3 * TRAVEE / 2, 2.9, 2.5)  # l'arc d'une porte de ville : son milieu, sa largeur, la hauteur où il naît
_METRES = {"rempart": 3.0, "moellons": 3.0, "pierre_enduite": 3.0, "pierre_taille": 2.2, "paves": 2.6}
_FACETTES = {TOUR: (0.17, 21.0 / 14, 21.0 / 9), GROSSE_TOUR: (0.18, 30.0 / 18, 30.0 / 10), GUETTE: (0.15, 9.0 / 9, 9.0 / 6)}


def rayon(circonference: float) -> float:
    return circonference / (2 * math.pi)


def cintrer(F: Forme, circonference: float) -> Forme:
    """Enroule un mur plat autour d'un axe vertical : x = 0 regarde vers -y."""
    R = rayon(circonference)
    for i, p in enumerate(F.points):
        a, r = p[0] / R, R - p[1]
        F.points[i] = v3(math.sin(a) * r, -math.cos(a) * r, p[2])
    return F


def paroi(F, x0, x1, z0, z1, n, couche="rempart", trous=(), pas=0.16, creux=0.05, large=None, y=0.0, decalage=0.0, talus=None, haut=None):
    """Un pan de maçonnerie. `large` : le pas horizontal gardé de loin, pour un mur cintré ; `talus(z)` l'avance au pied.
    Ce qui descend sous -2,5 m n'est qu'une fondation : on ne la sculpte pas."""
    if n == 0 and z0 < -2.5 < z1:
        paroi(F, x0, x1, z0, -2.5, 1, couche, large=large or x1 - x0, y=y, decalage=decalage, talus=talus)
        z0 = -2.5
    debut = len(F.points)
    g.surface(F, x0, x1, z0, z1, n, couche, y, trous if n < 2 else (), pas=pas, relief_m=creux, metres=_METRES[couche], decalage=decalage, pas_loin=large, haut=haut,
              hauteurs=(z for z in (0.0, 1.5, 3.0) if talus and z0 < z < z1))
    if talus:
        for i in range(debut, len(F.points)):
            F.points[i] = F.points[i] - (0, talus(F.points[i][2]), 0)


def fente(F, x, z0, z1, n, graine, croix=False):
    """Une archère : une fente noire dans son ébrasement ; de loin, un trait sombre."""
    l = 0.075
    if n == 2:
        F.plaque([(x - 0.09, -0.03, z0), (x + 0.09, -0.03, z0), (x + 0.09, -0.03, z1), (x - 0.09, -0.03, z1)], "fer", [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], 0.0)
        return
    f = 0.5
    for coins in ([(x - l, f, z0), (x + l, f, z0), (x + l, f, z1), (x - l, f, z1)],):
        F.plaque(coins, "fer", [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], 0.0)
    for coins in ([(x - l, 0, z0), (x - l, f, z0), (x - l, f, z1), (x - l, 0, z1)], [(x + l, f, z0), (x + l, 0, z0), (x + l, 0, z1), (x + l, f, z1)],
                  [(x - l, 0, z0), (x + l, 0, z0), (x + l, f, z0), (x - l, f, z0)], [(x - l, f, z1), (x + l, f, z1), (x + l, 0, z1), (x - l, 0, z1)]):
        F.plaque(coins, "pierre_taille", [(c[0] + c[1], c[2] + c[1]) for c in coins], 0.35)
    if n == 0:
        for k, z in enumerate((z0 - 0.07, z1 + 0.07)):
            g.bloc(F, x - 0.24, x + 0.24, -0.02, 0.1, z - 0.09, z + 0.09, 0, graine + k, faces="agdhb", biseau=0.012)
        if croix:
            F.plaque([(x - 0.26, -0.012, (z0 + z1) / 2 - 0.045), (x + 0.26, -0.012, (z0 + z1) / 2 - 0.045), (x + 0.26, -0.012, (z0 + z1) / 2 + 0.045), (x - 0.26, -0.012, (z0 + z1) / 2 + 0.045)],
                     "fer", [(0, 0), (0.1, 0), (0.1, 0.02), (0, 0.02)], 0.0)


def _trou_de_fente(x, z0, z1):
    return (x - 0.075, x + 0.075, z0, z1)


# ---------- L'ogive ----------

def _ogive(xc, w, zs, e, pas):
    """L'arc brisé d'une baie de largeur w dont l'arc naît à zs, décalé de e vers le dehors : des points de gauche à
    droite."""
    R, sortie = w + e, []
    fin = math.acos((w / 2) / R)
    for i in range(pas + 1):
        a = math.pi - (math.pi - (math.pi - fin)) * i / pas
        sortie.append((xc + w / 2 + R * math.cos(a), zs + R * math.sin(a)))
    return sortie + [(2 * xc - x, z) for x, z in reversed(sortie[:-1])]


def sommet_d_ogive(w, zs, e=0.0):
    return zs + math.sqrt((w + e) ** 2 - (w / 2) ** 2)


def trou_d_ogive(xc, z0, w, zs, e=0.22):
    return (xc - w / 2 - e, xc + w / 2 + e, z0, sommet_d_ogive(w, zs, e))


def ogive(F, xc, z0, w, zs, n, graine, couche="rempart", e=0.22, fond=0.4, vitree=True, meneau=True, seuil=True, decalage=0.0, ferme=True):
    """Une baie en arc brisé : claveaux, piédroits, remplage, et le mur qui l'entoure jusqu'au bord de son trou."""
    haut = sommet_d_ogive(w, zs, e)
    if n == 2:
        pts = [(xc - w / 2, z0), (xc + w / 2, z0), *reversed(_ogive(xc, w, zs, 0.0, 3))]
        F.interieur = 1.0 if vitree else 0.0
        F.plaque([(x, -0.03, z) for x, z in pts], "verre" if vitree else "planches", [(x, z) for x, z in pts], 0.5)
        F.interieur = 0.0
        return
    pas = 7 if n == 0 else 3
    dehors, dedans = _ogive(xc, w, zs, e, pas), _ogive(xc, w, zs, 0.0, pas)
    # Le mur, de l'arc au linteau du trou.
    for a, b in zip(dehors, dehors[1:]):
        coins = [(a[0], 0, a[1]), (b[0], 0, b[1]), (b[0], 0, haut), (a[0], 0, haut)]
        coins = [c for i, c in enumerate(coins) if abs(c[0] - coins[i - 1][0]) + abs(c[2] - coins[i - 1][2]) > 1e-4]
        if len(coins) >= 3:
            F.plaque(coins, couche, [(c[0] + decalage, c[2]) for c in coins], 0.5)
    for k in range(len(dehors) - 1):
        a, b, c, d = dedans[k], dedans[k + 1], dehors[k + 1], dehors[k]
        coins = {}
        for i, (bas, sur) in ((0, (a, d)), (1, (b, c))):
            for j, y in ((0, -0.05), (1, fond)):
                coins[i, j, 0], coins[i, j, 1] = (bas[0], y, bas[1]), (sur[0], y, sur[1])
        g.pierre(F, coins, n, graine + k, faces="agdhb", jeu=0.004)
    if zs > z0 + 0.1:
        rangs = max(2, round((zs - z0) / 0.36))
        for cote in (0, 1):
            for i in range(rangs):
                za, zb = z0 + (zs - z0) * i / rangs, z0 + (zs - z0) * (i + 1) / rangs
                xa, xb = (xc - w / 2 - e, xc - w / 2) if cote == 0 else (xc + w / 2, xc + w / 2 + e)
                g.bloc(F, xa, xb, -0.05, fond, za + 0.003, zb - 0.003, n, graine + 40 + i + 20 * cote, faces="agd")
    if seuil:
        g.bloc(F, xc - w / 2 - e, xc + w / 2 + e, -0.12, fond, z0 - 0.16, z0, n, graine + 90, faces="agdhb")
    if not ferme:
        return
    pts = [(xc - w / 2, z0), (xc + w / 2, z0), *reversed(dedans)]
    F.interieur = 1.0 if vitree else 0.0
    F.plaque([(x, fond - 0.02, z) for x, z in pts], "verre" if vitree else "planches", [(x, z) for x, z in pts], random.Random(graine).random())
    F.interieur = 0.0
    if meneau and n == 0:
        # Le remplage : un meneau, deux petits arcs, un cercle au sommet.
        r, s, y = w / 4, 0.045, fond - 0.07
        g.poutre(F, (xc, y, z0), (xc, y, zs), 0.08, 0.1, 0, graine + 91, couche="pierre_taille", jeu=0, dos=True, bouts=(False, False))
        for cote in (-1, 1):
            arcs = _ogive(xc + cote * r, w / 2, zs - 0.05, 0.0, 4)
            g.tube(F, [(x, y, z) for x, z in arcs], [s] * len(arcs), 5, "pierre_taille", bouts=(False, False))
        zc = zs + (sommet_d_ogive(w, zs) - zs) * 0.6
        g.tube(F, [(xc + math.cos(t) * r * 0.62, y, zc + math.sin(t) * r * 0.62) for t in [i * math.pi / 6 for i in range(13)]], [s] * 13, 5, "pierre_taille", bouts=(False, False))


# ---------- La courtine ----------

def _merlons(F, x0, x1, z, n, graine, y=0.0, ep=0.46, plein=0.95, vide=0.55, bas=0.95, haut=1.95, archere=True, depart=0.0):
    """Le parapet crénelé : une allège continue, des merlons couverts d'une dalle en pente. `depart` décale la suite."""
    couche = "rempart"
    if n == 2:
        g.bloc(F, x0, x1, y, y + ep, z, z + (bas * vide + haut * plein) / (plein + vide), 2, graine, couche=couche, faces="agdhf")
        return
    for face, yy in ((1, y), (-1, y + ep)):
        coins = [(x0, yy, z), (x1, yy, z), (x1, yy, z + bas), (x0, yy, z + bas)]
        F.plaque(coins[::face], couche, [(c[0], c[2]) for c in coins[::face]], 0.5)
    x, k = x0 - depart, 0
    while x < x1 - 1e-6:
        a, b = max(x, x0), min(x + plein, x1)
        if b - a > 0.05:
            g.bloc(F, a, b, y, y + ep, z + bas - 0.01, z + haut, n, graine + k, couche=couche, faces="agdf", biseau=0.02, jeu=0.006)
            g.bloc(F, a - 0.05 * (a > x0 + 1e-6 or depart == 0), b + 0.05 * (b < x1 - 1e-6 or depart == 0), y - 0.06, y + ep + 0.06, z + haut, z + haut + 0.12, n, graine + 50 + k, faces="agdhbf", biseau=0.03)
            if archere and n == 0 and k % 2 == 0 and b - a > 0.6:
                m = (a + b) / 2
                F.plaque([(m - 0.05, y - 0.012, z + bas + 0.1), (m + 0.05, y - 0.012, z + bas + 0.1), (m + 0.05, y - 0.012, z + haut - 0.2), (m - 0.05, y - 0.012, z + haut - 0.2)],
                         "fer", [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], 0.0)
        a, b = max(x + plein, x0), min(x + plein + vide, x1)
        if b - a > 0.05:
            g.bloc(F, a, b, y - 0.04, y + ep + 0.04, z + bas - 0.02, z + bas + 0.06, n, graine + 90 + k, faces="ahf", biseau=0.02)
        x, k = x + plein + vide, k + 1


def _talus(z):
    """L'empattement du pied : 60 cm d'avance au sol, rien au-dessus de trois mètres."""
    return 0.6 * max(0.0, min(1.0, 1 - z / 3.0)) ** 1.6 if z > 0 else 0.6 - 0.05 * z


def courtine(F, n, graine, sorte="plein"):
    """Trois mètres de courtine : le mur et son talus, le chemin de ronde dallé, le parapet crénelé, le garde-corps de bois."""
    trous = [_trou_de_fente(1.5, 2.6, 3.8)] if sorte == "archere" else []
    paroi(F, 0, COURTINE, PIED, CHEMIN, n, trous=trous, talus=_talus, pas=0.15)
    if trous:
        fente(F, 1.5, 2.6, 3.8, n, graine + 5, croix=True)
    if sorte == "contrefort":
        for k, (z0, z1, p) in enumerate(((PIED, 2.4, 1.35), (2.4, 4.6, 0.95), (4.6, 6.0, 0.55))):
            g.bloc(F, 1.05, 1.95, -p, 0.05, z0, z1, n, graine + 60 + k, couche="rempart", faces="agdh", biseau=0.03)
            g.pierre(F, {(i, j, q): (1.0 + 1.0 * i, -p - 0.06 + (p + 0.06) * j, z1 + (0.02 if j == 0 else 0.42) * q) for i in (0, 1) for j in (0, 1) for q in (0, 1)}, n, graine + 70 + k, faces="agdh")
    # Le dedans du mur, et son dallage.
    M = Forme()
    paroi(M, 0, COURTINE, PIED, CHEMIN, max(n, 1), couche="moellons", large=COURTINE)
    F.ajouter(M.tourner(math.pi, "z"), (COURTINE, EPAISSEUR, 0))
    if n < 2:
        for k in range(3):
            g.bloc(F, k * 1.0 + 0.004, k + 0.996, 0.35, EPAISSEUR + 0.06, CHEMIN - 0.12, CHEMIN + random.Random(graine + k).uniform(-0.008, 0.006), n, graine + 20 + k, faces="hf", biseau=0.015)
    else:
        F.plaque([(0, 0, CHEMIN), (COURTINE, 0, CHEMIN), (COURTINE, EPAISSEUR, CHEMIN), (0, EPAISSEUR, CHEMIN)], "pierre_taille", [(0, 0), (3, 0), (3, 1.8), (0, 1.8)], 0.5)
    if sorte == "hourd":
        _hourd(F, n, graine)
        return
    g.bloc(F, 0, COURTINE, -0.09, 0.0, CHEMIN - 0.24, CHEMIN - 0.1, n, graine + 30, faces="ahb", biseau=0.03)
    _merlons(F, 0, COURTINE, CHEMIN, n, graine + 100, depart=0.475)
    if n < 2:
        for x in (0.75, 2.25):
            g.poutre(F, (x, EPAISSEUR - 0.08, CHEMIN), (x, EPAISSEUR - 0.08, CHEMIN + 1.0), 0.09, 0.09, n, graine + 40, dos=True)
        for z in (0.52, 0.96):
            g.poutre(F, (0, EPAISSEUR - 0.08, CHEMIN + z), (COURTINE, EPAISSEUR - 0.08, CHEMIN + z), 0.075, 0.06, n, graine + 41 + int(z * 9), dos=True, bouts=(False, False))


def _hourd(F, n, graine):
    """Une galerie de bois en avant du parapet, sur corbeaux, couverte de bardeaux."""
    from kit import rangs
    y0, y1, z0, z1 = -1.05, 0.0, CHEMIN - 0.1, CHEMIN + 1.95
    for k, x in enumerate((0.3, 1.5, 2.7)):
        g.poutre(F, (x, 0.3, z0 - 0.1), (x, y0 - 0.08, z0 - 0.1), 0.2, 0.2, n, graine + k, dehors=(0, 0, 1), dos=True, biseau=0.025)
        if n < 2:
            g.poutre(F, (x, -0.02, z0 - 1.15), (x, y0 + 0.25, z0 - 0.2), 0.14, 0.14, n, graine + 5 + k, dehors=(0, -1, -1), dos=True)
            for y in (y0, EPAISSEUR - 0.1):
                g.poutre(F, (x, y, z0), (x, y, z1 + (0.55 if y > 0 else 0)), 0.14, 0.14, n, graine + 9 + k, dos=True)
    if n == 2:
        F.plaque([(0, y0, z0), (COURTINE, y0, z0), (COURTINE, y0, z1), (0, y0, z1)], "planches", [(0, 0), (3, 0), (3, 2), (0, 2)], 0.4)
    else:
        k = 14
        for i in range(k):
            x = COURTINE * (i + 0.5) / k
            bas = z0 + (1.15 if i % 5 == 2 else 0.0)
            g.planche(F, (x, y0 - 0.04, bas), (x, y0 - 0.04, z1), COURTINE / k - 0.008, 0.035, n, graine + 30 + i, couche="poutre", dos=True)
            if bas > z0:
                g.planche(F, (x, y0 - 0.04, z0), (x, y0 - 0.04, z0 + 0.62), COURTINE / k - 0.008, 0.035, n, graine + 60 + i, couche="poutre", dos=True)
    F.plaque([(0, y0, z0), (0, 0.3, z0), (COURTINE, 0.3, z0), (COURTINE, y0, z0)], "planches", [(0, 0), (0, 1.3), (3, 1.3), (3, 0)], 0.25)
    # Le toit : deux pentes, l'une sur le hourd, l'autre sur le chemin de ronde.
    faite, yf = z1 + 1.35, 0.35
    for cote, (ye, ze) in ((0, (y0 - 0.4, z1 - 0.16)), (1, (EPAISSEUR + 0.35, z1 + 0.42))):
        a, b = v3(0, ye, ze), v3(0, yf, faite)
        long = float(((b - a) @ (b - a)) ** 0.5)
        t, nn = (b - a) / long, None
        nn = v3(0, -t[2], t[1]) if cote == 0 else v3(0, t[2], -t[1])
        suite, dv = rangs("bardeaux", long) if n < 2 else ([0, long], 0)
        for i in range(len(suite) - 1):
            p, q = a + t * suite[i] + nn * 0.026, a + t * suite[i + 1]
            T = [p, p + (COURTINE, 0, 0), q + (COURTINE, 0, 0), q]
            uv = [(0, suite[i] + dv), (COURTINE, suite[i] + dv), (COURTINE, suite[i + 1] + dv), (0, suite[i + 1] + dv)]
            F.plaque(T if cote == 0 else T[::-1], "bardeaux", uv if cote == 0 else uv[::-1], random.Random(i + graine).random())
            if n < 2:
                B = [p - nn * 0.03, p - nn * 0.03 + (COURTINE, 0, 0), p + (COURTINE, 0, 0), p]
                F.plaque(B if cote == 0 else B[::-1], "bardeaux", [(0, 0), (3, 0), (3, 0.02), (0, 0.02)][:: 1 if cote == 0 else -1], 0.1)
        S = [a - nn * 0.02, b - nn * 0.02, b - nn * 0.02 + (COURTINE, 0, 0), a - nn * 0.02 + (COURTINE, 0, 0)]
        F.plaque(S if cote == 0 else S[::-1], "planches", [(0, 0), (0, long), (3, long), (3, 0)][:: 1 if cote == 0 else -1], 0.2)


# ---------- Les tours rondes ----------

def _couronne_plate(F, x0, x1, n, graine, corbeaux=True, large=None):
    """Un couronnement en avant du mur : corbeaux à trois ressauts, dalle, parapet crénelé. z = 0 est la tête du mur."""
    tirage = random.Random(graine)
    if n == 2:
        k = max(1, round((x1 - x0) / (large or (x1 - x0))))
        for i in range(k):
            a, b = x0 + (x1 - x0) * i / k, x0 + (x1 - x0) * (i + 1) / k
            F.plaque([(a, 0, -0.95), (b, 0, -0.95), (b, -AVANCE, 0), (a, -AVANCE, 0)], "pierre_taille", [(a, 0), (b, 0), (b, 1), (a, 1)], 0.2)
            g.bloc(F, a, b, -AVANCE, -AVANCE + 0.46, 0, 1.55, 2, graine, couche="rempart", faces="ahf")
            F.plaque([(a, -AVANCE, 0.04), (b, -AVANCE, 0.04), (b, 1.2, 0.04), (a, 1.2, 0.04)], "pierre_taille", [(a, 0), (b, 0), (b, 1.7), (a, 1.7)], 0.4)
        return
    if corbeaux:
        nombre = round((x1 - x0) / 0.75)
        for i in range(nombre):
            x = x0 + (x1 - x0) * (i + 0.5) / nombre
            for k, (z, p) in enumerate(((-0.95, 0.2), (-0.64, 0.38), (-0.33, 0.56))):
                g.bloc(F, x - 0.14, x + 0.14, -p, 0.04, z, z + 0.3, n, graine + i * 3 + k, faces="agdb" if n == 0 else "agb", biseau=0.03, jeu=0.008)
    k = max(1, round((x1 - x0) / (0.75 if n == 0 else large or 1.5)))
    for i in range(k):
        a, b = x0 + (x1 - x0) * i / k, x0 + (x1 - x0) * (i + 1) / k
        g.bloc(F, a + 0.002, b - 0.002, -AVANCE - 0.05, 0.05, -0.04, 0.1, n, graine + 200 + i, faces="ab", biseau=0.02)
        coins = [(a, -AVANCE, 0.05), (b, -AVANCE, 0.05), (b, 1.2, 0.05), (a, 1.2, 0.05)]
        F.plaque(coins, "pierre_taille", [(c[0], c[1]) for c in coins], tirage.random())
    if large:
        # Sur une courbe, chaque merlon et chaque créneau est droit : la suite tourne par petites cordes.
        m = round((x1 - x0) / 1.5)
        for i in range(m):
            a = x0 + (x1 - x0) * i / m
            _merlons(F, a, a + (x1 - x0) / m, 0.08, n, graine + 300 + 7 * i, y=-AVANCE, plein=(x1 - x0) / m * 0.63, vide=(x1 - x0) / m * 0.37, depart=0.0)
    else:
        _merlons(F, x0, x1, 0.08, n, graine + 300, y=-AVANCE, plein=0.95, vide=0.55)


def tour_pied(F, n, graine, tour=TOUR):
    """Le pied d'une tour ronde, évasé, de PIED à trois mètres."""
    pas, moyen, loin = _FACETTES[tour]
    paroi(F, -tour / 2, tour / 2, PIED, NIVEAU, n, talus=lambda z: _talus(z) * 1.25, pas=pas, large=(pas * 3, moyen, loin)[n])
    if n < 2:
        k = round(tour / 0.75)
        for i in range(k):
            a = -tour / 2 + tour * i / k
            g.bloc(F, a + 0.003, a + tour / k - 0.003, -0.07, 0.02, NIVEAU - 0.13, NIVEAU + 0.03, n, graine + i, faces="ahb", biseau=0.03)
    cintrer(F, tour)


def tour_corps(F, n, graine, tour=TOUR, sorte="plein"):
    """Trois mètres de fût. `archere` : quatre fentes ; `fenetre` : deux petites baies qui s'éclairent."""
    pas, moyen, loin = _FACETTES[tour]
    xs = [tour * (i / 4 + 0.03) - tour / 2 for i in range(4)] if sorte == "archere" else [tour * 0.06, -tour * 0.31] if sorte == "fenetre" else []
    if sorte == "archere":
        trous = [_trou_de_fente(x, 0.8, 2.0) for x in xs]
    else:
        trous = [(x - 0.3, x + 0.3, 1.0, 2.1) for x in xs]
    paroi(F, -tour / 2, tour / 2, 0, NIVEAU, n, trous=trous, pas=pas, large=moyen if n == 1 else loin)
    from kit import fenetre
    for i, x in enumerate(xs):
        if sorte == "archere":
            fente(F, x, 0.8, 2.0, n, graine + i, croix=i == 0)
        else:
            fenetre(F, x - 0.3, x + 0.3, 1.0, 2.1, n, graine + 10 * i, cadre="pierre", fond=0.3, grille=True)
    cintrer(F, tour)


def tour_couronne(F, n, graine, tour=TOUR):
    _couronne_plate(F, -tour / 2, tour / 2, n, graine, large=_FACETTES[tour][min(n, 2)] if n else 1.5)
    cintrer(F, tour)


def cone(F, R, H, n, graine, couche="ardoise", evase=0.45, cotes=None):
    """Un toit conique ou en pavillon : des rangs d'ardoises, le bas évasé. z = 0 est son égout, R son rayon là."""
    from kit import rangs
    k = cotes or {0: 26, 1: 14, 2: 9}[n]
    pli = 0.2  # la part basse, plus douce

    def rayon_a(z):
        t = z / H
        return R * (1 - t) if t > pli else R * (1 - pli) + (R * pli + evase) * (1 - t / pli) ** 1.35

    pts = [(rayon_a(H * i / 60), H * i / 60) for i in range(61)]
    longs = [0.0]
    for (a, b), (c, d) in zip(pts, pts[1:]):
        longs.append(longs[-1] + math.hypot(c - a, d - b))

    def au(s):
        i = max(0, min(59, next((j for j in range(60) if longs[j + 1] >= s), 59)))
        f = (s - longs[i]) / max(longs[i + 1] - longs[i], 1e-9)
        return pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f

    suite, dv = rangs(couche, longs[-1]) if n == 0 else ([longs[-1] * q for q in ((0, 0.12, 0.25, 0.5, 0.75, 1) if n == 1 else (0, 0.25, 1))], 0)
    tirage = random.Random(graine)
    coin = math.pi / 4 if cotes == 4 else 0.0
    if cotes == 4:
        R_ = math.sqrt(2)
        k = 4
    else:
        R_ = 1.0
    for i in range(len(suite) - 1):
        (r0, z0), (r1, z1) = au(suite[i]), au(min(suite[i + 1] + (0.01 if n == 0 else 0), longs[-1]))
        leve = 0.016 if n == 0 else 0.0
        m = 1 if not (cotes == 4 and n == 0) else max(1, round(2 * r0 / 0.42))
        for j in range(k):
            a, b = 2 * math.pi * j / k + coin, 2 * math.pi * (j + 1) / k + coin
            for q in range(m):
                fa, fb = q / m, (q + 1) / m
                P = lambda r, z, f: v3(math.sin(a) * r * R_ * (1 - f) + math.sin(b) * r * R_ * f, -(math.cos(a) * r * R_ * (1 - f) + math.cos(b) * r * R_ * f), z)
                e = leve * (1 if n else tirage.choice((0.8, 1, 1.3)))
                bas = [P(r0 + e, z0 + e * 0.5, fa), P(r0 + e, z0 + e * 0.5, fb)]
                coins = [bas[0], bas[1], P(r1, z1, fb), P(r1, z1, fa)]
                u0, u1 = (j + fa) * 2 * math.pi * R / k, (j + fb) * 2 * math.pi * R / k
                uv, v = [(u0, suite[i] + dv), (u1, suite[i] + dv), (u1, suite[i + 1] + dv), (u0, suite[i + 1] + dv)], tirage.random()
                if r1 < 1e-3:
                    coins, uv = coins[:3], uv[:3]
                F.plaque(coins, couche, uv, v)
                if n == 0:
                    F.plaque([P(r0 - 0.012, z0 - 0.006, fa), P(r0 - 0.012, z0 - 0.006, fb), bas[1], bas[0]], couche, [(u0, 0), (u1, 0), (u1, 0.03), (u0, 0.03)], v * 0.4, 0.4)
    # La sous-face de l'égout, et l'épi du sommet.
    r0 = rayon_a(0)
    for j in range(k):
        a, b = 2 * math.pi * j / k + coin, 2 * math.pi * (j + 1) / k + coin
        P = lambda r, z, t: v3(math.sin(t) * r * R_, -math.cos(t) * r * R_, z)
        F.plaque([P(R * 0.7, 0.02, a), P(R * 0.7, 0.02, b), P(r0, -0.03, b), P(r0, -0.03, a)], "planches", [(0, 0), (1, 0), (1, 1), (0, 1)], 0.2)
    g.tube(F, [(0, 0, H - 0.35), (0, 0, H + 0.05), (0, 0, H + 0.9)], [0.12, 0.05, 0.018], 6 if n == 0 else 4, "fer", bouts=(False, True))
    if n < 2:
        g.tube(F, [(0, 0, H + z) for z in (0.12, 0.2, 0.3, 0.38)], [0.03, 0.1, 0.1, 0.03], 8 if n == 0 else 5, "fer")


def tour_toit(F, n, graine, tour=TOUR):
    """Le toit d'une tour ronde, posé dans son couronnement."""
    R = rayon(tour) + AVANCE - 0.5
    paroi(F, -math.pi * R, math.pi * R, 0.05, 2.1, max(n, 1), couche="moellons", large=2 * math.pi * R / (14 if n < 2 else 8))
    cintrer(F, 2 * math.pi * R)
    T = Forme()
    cone(T, R + 0.12, R * 2.15, n, graine)
    F.ajouter(T, (0, 0, 2.05))


def echauguette(F, n, graine):
    """Une guette d'angle : un cul-de-lampe, trois mètres de fût percé, un toit pointu. z = 0 est le plancher du chemin."""
    tour, R = GUETTE, rayon(GUETTE)
    k = {0: 12, 1: 9, 2: 6}[n]
    for i, (z0, z1, r0, r1) in enumerate(((-1.7, -1.2, 0.2, 0.62), (-1.2, -0.7, 0.62, 1.05), (-0.7, -0.15, 1.05, R + 0.05))):
        g.tube(F, [(0, 0, z0), (0, 0, z1)], [r0, r1], k, "pierre_taille", graine=graine + i, bouts=(i == 0, False), usure=0.3, lisse=True)
    M = Forme()
    xs = [tour * (i / 3) - tour / 3 for i in range(3)]
    paroi(M, -tour / 2, tour / 2, -0.2, 2.7, n, trous=[_trou_de_fente(x, 0.7, 1.8) for x in xs], pas=0.15, large=tour / k)
    for i, x in enumerate(xs):
        fente(M, x, 0.7, 1.8, n, graine + 20 + i)
    F.ajouter(cintrer(M, tour))
    T = Forme()
    cone(T, R + 0.1, 3.6, n, graine + 9, evase=0.3)
    F.ajouter(T, (0, 0, 2.66))


# ---------- Les murs droits : donjon, logis, porte ----------

def mur_fort(F, n, graine, sorte="plein", pair=0, couche="rempart"):
    """Une travée de mur fort, 1,5 m sur 3 m. `pair` : la moitié du carreau de pierre qu'elle porte."""
    from kit import fenetre
    d = TRAVEE * pair
    if sorte == "plein":
        paroi(F, 0, TRAVEE, 0, NIVEAU, n, couche, pas=0.1, decalage=d)
    elif sorte == "archere":
        paroi(F, 0, TRAVEE, 0, NIVEAU, n, couche, [_trou_de_fente(0.75, 0.9, 2.1)], pas=0.1, decalage=d)
        fente(F, 0.75, 0.9, 2.1, n, graine, croix=True)
    elif sorte == "croisee":
        b = (0.25, 1.25, 0.85, 2.45)
        paroi(F, 0, TRAVEE, 0, NIVEAU, n, couche, [b], pas=0.1, decalage=d)
        fenetre(F, *b, n, graine, cadre="pierre", vantaux=2, traverse=True, fond=0.32)
    elif sorte == "lancette":
        w, zs, z0 = 0.62, 1.75, 0.75
        paroi(F, 0, TRAVEE, 0, NIVEAU, n, couche, [trou_d_ogive(0.75, z0, w, zs, 0.18)], pas=0.1, decalage=d)
        ogive(F, 0.75, z0, w, zs, n, graine, couche, e=0.18, fond=0.34, meneau=False, decalage=d)


def mur_fort_pied(F, n, graine, pair=0):
    """Le pied d'un mur fort : il descend de sept mètres en s'évasant."""
    paroi(F, 0, TRAVEE, PIED, 0, n, pas=0.12, decalage=TRAVEE * pair, talus=lambda z: 0.12 - 0.06 * z)
    g.bloc(F, 0.002, TRAVEE - 0.002, -0.14, 0.02, -0.14, 0.02, n, graine, faces="ahb", biseau=0.04)


def angle_fort_pied(F, n, graine):
    """L'angle du pied, qui ferme les deux talus."""
    h, k = -PIED, 5 if n < 2 else 1
    for i in range(k):
        z0, z1 = PIED + h * i / k, PIED + h * (i + 1) / k
        a, b = 0.14 - 0.06 * z0, 0.14 - 0.06 * z1
        coins = {}
        for x in (0, 1):
            for y in (0, 1):
                for q, (z, p) in enumerate(((z0, a), (z1, b))):
                    coins[x, y, q] = (-p + x * (0.45 + p + (0.12 if (i + x) % 2 else 0)), -p + y * (0.45 + p), z)
        g.pierre(F, coins, n, graine + i, faces="agh" if n < 2 else "ag", biseau=0.03)


def couronne(F, n, graine):
    """Un mètre et demi de couronnement droit ; z = 0 est la tête du mur."""
    _couronne_plate(F, 0, TRAVEE, n, graine)


def couronne_angle(F, n, graine):
    """L'angle d'un couronnement, en (0, 0) : il remplit le carré que les deux côtés laissent en avant du mur."""
    a = AVANCE
    g.bloc(F, -a - 0.05, 0.02, -a - 0.05, 0.02, -0.04, 0.1, n, graine, faces="agb", biseau=0.02)
    if n < 2:
        for k, (z, p) in enumerate(((-0.95, 0.2), (-0.64, 0.38), (-0.33, 0.56))):
            g.bloc(F, -p, 0.12, -p, 0.12, z, z + 0.3, n, graine + 1 + k, faces="agb", biseau=0.03)
    F.plaque([(-a, -a, 0.05), (0, -a, 0.05), (0, 0, 0.05), (-a, 0, 0.05)], "pierre_taille", [(0, 0), (a, 0), (a, a), (0, a)], 0.5)
    g.bloc(F, -a, 0.0, -a, 0.0, 0.08, 2.03, n, graine + 7, couche="rempart", faces="agdf", biseau=0.02)
    if n < 2:
        g.bloc(F, -a - 0.06, 0.06, -a - 0.06, 0.06, 2.03, 2.15, n, graine + 8, faces="agdhbf", biseau=0.03)


def pavillon(F, n, graine, travees):
    """Un toit en pavillon sur un carré de `travees`, dans son couronnement. Origine au milieu ; z = 0, la tête du mur."""
    demi = travees * TRAVEE / 2 - 0.35
    for k in range(4):
        M = Forme()
        paroi(M, -demi, demi, 0.05, 1.5, max(n, 1), couche="moellons", large=2 * demi, y=-demi)
        F.ajouter(M.tourner(k * math.pi / 2, "z"))
    T = Forme()
    cone(T, demi + 0.12, demi * 2.35, n, graine, cotes=4, evase=0.4)
    F.ajouter(T, (0, 0, 1.46))


def porte_forte(F, n, graine):
    """La porte : trois travées sur deux niveaux, l'arc brisé, la herse à demi levée, et trois mètres de passage voûté. Ses vantaux sont
    des pièces à part, au même repère : ouverts, clos ou brisés."""
    l, h, e = 3 * TRAVEE, 2 * NIVEAU, 0.42
    xc, w, zs = PASSAGE
    paroi(F, 0, l, 0, h, n, trous=[trou_d_ogive(xc, 0, w, zs, e)], pas=0.12)
    if n == 2:
        pts = [(xc - w / 2, 0), (xc + w / 2, 0), *reversed(_ogive(xc, w, zs, 0.0, 3))]
        F.plaque([(x, -0.03, z) for x, z in pts], "fer", [(x * 0.1, z * 0.1) for x, z in pts], 0.0)
        return
    ogive(F, xc, 0, w, zs, n, graine, e=e, fond=0.8, vitree=False, meneau=False, seuil=False, ferme=False)
    arc = _ogive(xc, w, zs, 0.0, 7 if n == 0 else 3)
    contour = [(xc - w / 2, 0.0), *arc, (xc + w / 2, 0.0)]
    s = 0.0
    for a, b in zip(contour, contour[1:]):
        t = s + math.hypot(b[0] - a[0], b[1] - a[1])
        F.plaque([(a[0], 0.7, a[1]), (a[0], 3.0, a[1]), (b[0], 3.0, b[1]), (b[0], 0.7, b[1])], "moellons", [(0.7, s), (3.0, s), (3.0, t), (0.7, t)], 0.4)
        s = t
    F.plaque([(xc - w / 2, 0.0, 0.0), (xc + w / 2, 0.0, 0.0), (xc + w / 2, 3.0, 0.0), (xc - w / 2, 3.0, 0.0)], "pierre_taille", [(0, 0), (3, 0), (3, 3), (0, 3)], 0.3)
    # La herse, à demi levée : ses pointes à hauteur de cavalier.
    y, bas = 0.98, 2.75
    for i in range(9):
        x = xc - w / 2 + w * (i + 0.5) / 9
        haut = zs + math.sqrt(max(0.0, w ** 2 - (abs(x - xc) + w / 2) ** 2))
        g.poutre(F, (x, y, bas), (x, y, haut + 0.05), 0.075, 0.07, max(n, 1), graine + i, dos=True)
        g.tube(F, [(x, y, bas - 0.17), (x, y, bas)], [0.008, 0.04], 4, "fer")
    for z in (3.05, 3.55, 4.05):
        demi = w / 2 if z < zs else math.sqrt(max(0.0, w ** 2 - (z - zs) ** 2)) - w / 2
        g.poutre(F, (xc - demi, y - 0.03, z), (xc + demi, y - 0.03, z), 0.075, 0.05, max(n, 1), graine + 20, dos=True, bouts=(False, False))


def vantaux_ouverts(F, n, _graine):
    """Les deux vantaux de `fort_porte`, rabattus contre son passage ; de loin, l'ombre de l'arc les cache. Leur graine est celle de la
    porte : ses planches gardent leurs teintes."""
    from kit import graine_de, vantail
    xc, w, zs = PASSAGE
    for cote in (0, 1) if n < 2 else ():
        V = Forme()
        vantail(V, 0, w / 2 - 0.04, 0.04, zs + 0.5, 0.0, n, graine_de("fort_porte") + 30 + cote, planches=6)
        F.ajouter(V.tourner(math.radians(-84), "z"), (xc + w / 2 - 0.05, 2.9, 0) if cote else (xc - w / 2 + 0.05, 2.9, 0), miroir=bool(cote))


# ---------- La chapelle ----------

def _contrefort(F, x, n, graine, haut=6.4, p=0.95, l=0.62):
    for k, (z0, z1, q) in enumerate(((PIED, 2.2, p), (2.2, 4.6, p * 0.74), (4.6, haut, p * 0.48))):
        g.bloc(F, x - l / 2, x + l / 2, -q, 0.05, z0, z1, n, graine + k, faces="agdh", biseau=0.025)
        g.pierre(F, {(i, j, s): (x - l / 2 - 0.05 + (l + 0.1) * i, -q - 0.07 + (q + 0.07) * j, z1 + (0.02 if j == 0 else 0.36) * s) for i in (0, 1) for j in (0, 1) for s in (0, 1)}, n, graine + 10 + k, faces="agdh")


def chapelle_travee(F, n, graine):
    """Trois mètres de nef : un contrefort à sa gauche, une haute lancette au milieu."""
    l, h, w, z0, zs = 3.0, 7.5, 1.15, 2.1, 4.9
    paroi(F, 0, l, PIED, h, n, trous=[trou_d_ogive(1.5, z0, w, zs)], pas=0.13)
    ogive(F, 1.5, z0, w, zs, n, graine)
    if n < 2:
        for z in (1.7, h - 0.2):
            g.bloc(F, 0.002, l - 0.002, -0.12, 0.02, z - 0.1, z + 0.08, n, graine + 60 + int(z), faces="ahb", biseau=0.035)
    _contrefort(F, 0.0, n, graine + 70)


def chapelle_facade(F, n, graine):
    """La façade de 7,5 m : le portail sous son gâble, deux contreforts, une rose au-dessus."""
    l, h, w, zs = 7.5, 7.5, 1.9, 2.3
    xc = l / 2
    rose = (xc, 5.75, 0.95)
    trous = [trou_d_ogive(xc, 0, w, zs, 0.5), (rose[0] - 1.2, rose[0] + 1.2, rose[1] - 1.2, rose[1] + 1.2)]
    paroi(F, 0, l, 0, h, n, trous=trous, pas=0.14)
    paroi(F, 0, l, PIED, 0, max(n, 1))
    ogive(F, xc, 0, w, zs, n, graine, e=0.5, fond=0.7, vitree=False, meneau=False)
    if n < 2:
        for e, y in ((0.14, 0.18), (0.27, 0.05)):
            arc = _ogive(xc, w, zs, e, 7 if n == 0 else 3)
            pts = [(xc - w / 2 - e, 0.05), *arc, (xc + w / 2 + e, 0.05)]
            g.tube(F, [(x, y - 0.09, z) for x, z in pts], [0.065] * len(pts), 6 if n == 0 else 4, "pierre_taille", bouts=(False, False))
        from kit import vantail
        vantail(F, xc - w / 2, xc + w / 2, 0.02, zs + 1.2, 0.6, n, graine + 9, planches=8)
    # La rose : un cercle de pierre, douze rayons, son vitrage.
    k = {0: 24, 1: 12, 2: 8}[n]
    cx, cz, r = rose
    F.interieur = 1.0
    F.plaque([(cx + math.cos(2 * math.pi * i / k) * r, 0.3 if n < 2 else -0.03, cz + math.sin(2 * math.pi * i / k) * r) for i in range(k)], "verre",
             [(math.cos(2 * math.pi * i / k) * r, math.sin(2 * math.pi * i / k) * r) for i in range(k)], 0.6)
    F.interieur = 0.0
    if n < 2:
        for i in range(k):
            a, b = 2 * math.pi * i / k, 2 * math.pi * (i + 1) / k
            coins = {}
            for q, t in ((0, b), (1, a)):
                for j, y in ((0, -0.05), (1, 0.32)):
                    coins[q, j, 0], coins[q, j, 1] = (cx + math.cos(t) * r, y, cz + math.sin(t) * r), (cx + math.cos(t) * (r + 0.22), y, cz + math.sin(t) * (r + 0.22))
            g.pierre(F, coins, n, graine + 100 + i, faces="ahb")
            # Le mur, du cercle au bord carré de son trou.
            bord = lambda t: (cx + math.cos(t) * 1.2 / max(abs(math.cos(t)), abs(math.sin(t))), cz + math.sin(t) * 1.2 / max(abs(math.cos(t)), abs(math.sin(t))))
            (xa, za), (xb, zb) = bord(a), bord(b)
            ia, ib = (cx + math.cos(a) * (r + 0.22), cz + math.sin(a) * (r + 0.22)), (cx + math.cos(b) * (r + 0.22), cz + math.sin(b) * (r + 0.22))
            coins = [(ia[0], 0, ia[1]), (xa, 0, za), (xb, 0, zb), (ib[0], 0, ib[1])]
            F.plaque(coins, "rempart", [(c[0], c[2]) for c in coins], 0.5)
        if n == 0:
            for i in range(12):
                t = 2 * math.pi * i / 12
                g.tube(F, [(cx + math.cos(t) * 0.2, 0.22, cz + math.sin(t) * 0.2), (cx + math.cos(t) * r, 0.22, cz + math.sin(t) * r)], [0.03, 0.035], 5, "pierre_taille", bouts=(False, False))
            for rr in (0.2, 0.62):
                g.tube(F, [(cx + math.cos(t) * rr, 0.21, cz + math.sin(t) * rr) for t in [i * math.pi / 8 for i in range(17)]], [0.035] * 17, 5, "pierre_taille", bouts=(False, False))
    for i, x in enumerate((0.35, l - 0.35)):
        _contrefort(F, x, n, graine + 200 + 20 * i, haut=7.3, l=0.75)


def chapelle_abside(F, n, graine):
    """Le chevet : trois pans percés, un demi-toit. Il prolonge une nef de 7,5 m ; y = 0 est la fin de la nef."""
    l, h = 7.5, 7.5
    pts = [(0.0, 0.0), (1.25, 2.9), (l - 1.25, 2.9), (l, 0.0)]  # en x et vers le fond
    toit = 0.1 + 0.45 * math.tan(math.radians(37)) + (l / 2 - 0.45) * math.tan(math.radians(54))
    for i in range(3):
        a, b = v3(*pts[i], 0), v3(*pts[i + 1], 0)
        long = float(((b - a) @ (b - a)) ** 0.5)
        M = Forme()
        w = 1.0
        paroi(M, 0, long, PIED, h, n, trous=[trou_d_ogive(long / 2, 2.1, w, 4.9)], pas=0.14)
        ogive(M, long / 2, 2.1, w, 4.9, n, graine + 30 * i)
        if n < 2:
            g.bloc(M, 0.0, long, -0.12, 0.02, h - 0.3, h - 0.12, n, graine + 5 + i, faces="ahb", biseau=0.035)
        # Le mur regarde dehors : on le lit de droite à gauche depuis le fond.
        d = (a - b) / long
        angle = math.atan2(d[1], d[0])
        M.tourner(angle, "z")
        F.ajouter(M, b)
        C = Forme()
        if i:
            _contrefort(C, 0, n, graine + 90 + 20 * i)
            F.ajouter(C.tourner(math.pi + (0.5 if i == 1 else -0.5) * -0.75, "z"), a)
        bas = [v3(a[0], a[1], h), v3(b[0], b[1], h)]
        dehors = g.unitaire(np_croix(b - a, (0, 0, 1)))
        bas = [p - dehors * 0.4 * -1 - (0, 0, 0.22) for p in bas]
        faite = v3(l / 2, 0.0, h + toit)
        coins = [bas[1], bas[0], faite]
        lu = float(((bas[1] - bas[0]) @ (bas[1] - bas[0])) ** 0.5)
        ls = float((((bas[0] + bas[1]) / 2 - faite) @ ((bas[0] + bas[1]) / 2 - faite)) ** 0.5)
        k = 14 if n == 0 else 1
        for q in range(k):
            f0, f1 = q / k, (q + 1) / k
            P = lambda s, f: (bas[1] * (1 - s) + bas[0] * s) * (1 - f) + faite * f
            e = v3(0, 0, 0.03 if n == 0 else 0)
            T = [P(0, f0) + e, P(1, f0) + e, P(1, f1), P(0, f1)]
            uv = [(lu * f0 / 2, ls * f0), (lu * (1 - f0 / 2), ls * f0), (lu * (1 - f1 / 2), ls * f1), (lu * f1 / 2, ls * f1)]
            if q == k - 1:
                T, uv = T[:3], uv[:3]
            F.plaque(T, "ardoise", uv, 0.5)
            if n == 0:
                F.plaque([P(0, f0) - e * 0.3, P(1, f0) - e * 0.3, P(1, f0) + e, P(0, f0) + e], "ardoise", [(0, 0), (lu, 0), (lu, 0.03), (0, 0.03)], 0.15)


def np_croix(a, b):
    return v3(a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def clocheton(F, n, graine):
    """Le clocheton posé à cheval sur le faîte : une cage de bois à abat-son, une flèche d'ardoise. z = 0 est le faîte."""
    demi, h = 0.85, 2.5
    for sx in (-1, 1):
        for sy in (-1, 1):
            g.poutre(F, (sx * demi, sy * demi, -1.5), (sx * demi, sy * demi, h), 0.2, 0.2, n, graine + sx + 3 * sy, dos=True)
    for k in range(4):
        M = Forme()
        M.plaque([(-demi, -demi + 0.02, -1.5), (demi, -demi + 0.02, -1.5), (demi, -demi + 0.02, 0.55), (-demi, -demi + 0.02, 0.55)], "ardoise", [(0, 0), (1.7, 0), (1.7, 2), (0, 2)], 0.4)
        if n < 2:
            for i in range(5):
                z = 0.75 + i * 0.32
                g.planche(M, (-demi + 0.08, -demi + 0.08, z), (demi - 0.08, -demi + 0.08, z), 0.3, 0.03, n, graine + 10 * k + i, dehors=(0, -0.7, 0.7), couche="poutre", dos=True)
        else:
            M.plaque([(-demi, -demi + 0.05, 0.55), (demi, -demi + 0.05, 0.55), (demi, -demi + 0.05, h), (-demi, -demi + 0.05, h)], "planches", [(0, 0), (1.7, 0), (1.7, 2), (0, 2)], 0.1)
        F.ajouter(M.tourner(k * math.pi / 2, "z"))
    T = Forme()
    cone(T, demi + 0.1, 5.4, n, graine + 50, cotes=4, evase=0.3)
    F.ajouter(T, (0, 0, h))


# ---------- Le pont et les terrasses ----------

LARGEUR_PONT, PORTEE = 4.8, 7.6


def pont_arche(F, n, graine):
    """Une arche de dix mètres, piles comprises. z = 0 est la chaussée, l'eau passe dessous ; x va le long du pont."""
    l, r, zc = 10.0, PORTEE / 2, -4.6
    k = {0: 16, 1: 8, 2: 4}[n]
    arc = [(l / 2 - r * math.cos(math.pi * i / k), zc + r * math.sin(math.pi * i / k)) for i in range(k + 1)]
    demi = LARGEUR_PONT / 2
    for cote in (0, 1):
        M = Forme()
        bords = [(0.0, PIED - 1.5), (0.0, 0.0), (l, 0.0), (l, PIED - 1.5)]
        for (xa, za), (xb, zb) in zip(arc, arc[1:]):
            coins = [(xa, 0, za), (xb, 0, zb), (xb, 0, 0.0), (xa, 0, 0.0)]
            M.plaque(coins, "rempart", [(c[0], c[2]) for c in coins], 0.5)
        for xa, xb in ((0.0, arc[0][0]), (arc[-1][0], l)):
            paroi(M, xa, xb, bords[0][1], 0.0, max(n, 1) if n else 0, pas=0.2)
        if n < 2:
            for i in range(k):
                a, b = math.pi * i / k, math.pi * (i + 1) / k
                coins = {}
                for q, t in ((0, a), (1, b)):
                    for j, y in ((0, -0.06), (1, 0.3)):
                        for s, rr in ((0, r), (1, r + 0.42)):
                            coins[q, j, s] = (l / 2 - rr * math.cos(t), y, zc + rr * math.sin(t))
                g.pierre(M, coins, n, graine + i + 30 * cote, faces="agdhb", biseau=0.03)
        # Le parapet, et l'avant-bec qui fend le courant devant chaque pile.
        g.bloc(M, 0, l, 0.0, 0.42, -0.05, 0.95, n, graine + 60 + cote, couche="rempart", faces="af", biseau=0.02)
        for q in range(5 if n < 2 else 1):
            m = 5 if n < 2 else 1
            g.bloc(M, l * q / m + 0.004, l * (q + 1) / m - 0.004, -0.07, 0.49, 0.95, 1.09, n, graine + 70 + q, faces="ahbf", biseau=0.03)
        for x, s in ((0.0, 1), (l, -1)):
            pts = [v3(x, -1.5, 0), v3(x + s * 1.2, 0, 0)]
            z0, z1 = PIED - 1.5, -2.2
            A = [(pts[0][0], pts[0][1], z0), (pts[1][0], pts[1][1], z0), (pts[1][0], pts[1][1], z1), (pts[0][0], pts[0][1], z1)]
            uv = [(0, z0), (1.9, z0), (1.9, z1), (0, z1)]
            M.plaque(A if s > 0 else A[::-1], "rempart", uv if s > 0 else uv[::-1], 0.5)
            C = [(pts[0][0], pts[0][1], z1), (pts[1][0], pts[1][1], z1), (x, 0, z1 + 1.1)]
            M.plaque(C if s > 0 else C[::-1], "pierre_taille", [(0, 0), (1.9, 0), (0, 1.8)][:: 1 if s > 0 else -1], 0.5)
        if cote == 0:
            F.ajouter(M, (0, -demi, 0))
        else:
            F.ajouter(M.tourner(math.pi, "z"), (l, demi, 0))
    s = 0.0
    for (xa, za), (xb, zb) in zip(arc, arc[1:]):
        t = s + math.hypot(xb - xa, zb - za)
        F.plaque([(xa, -demi, za), (xa, demi, za), (xb, demi, zb), (xb, -demi, zb)], "moellons", [(-demi, s), (demi, s), (demi, t), (-demi, t)], 0.4)
        s = t
    for x, sens in ((arc[0][0], 1), (arc[-1][0], -1)):
        coins = [(x, -demi, PIED - 1.5), (x, demi, PIED - 1.5), (x, demi, zc), (x, -demi, zc)]
        F.plaque(coins[::sens], "moellons", [(c[1], c[2]) for c in coins[::sens]], 0.4)
    F.plaque([(0, -demi, -0.02), (l, -demi, -0.02), (l, demi, -0.02), (0, demi, -0.02)], "pierre_taille", [(0, 0), (l, 0), (l, 4.8), (0, 4.8)], 0.3)


FRUIT = 0.23  # ce dont un mur de terrasse avance par mètre de profondeur : il porte la terre


def soutenement(F, n, graine, pair=0, coin=False):
    """Un mur de soutènement d'une travée : son fruit, son couronnement. z = 0 est la terrasse qu'il tient. À un `coin`, il
    s'élargit vers le bas, à droite, du même fruit que le mur d'à côté : les deux se rejoignent sur l'arête."""
    def talus(z):
        return 0.02 - FRUIT * z

    bandes = [(PIED, -2.5, 1), (-2.5, -0.12, 0)] if n == 0 else [(PIED, -0.12, n)]
    for bas, haut, m in bandes:
        droite = TRAVEE - FRUIT * haut if coin else TRAVEE
        paroi(F, 0, droite, bas, haut, m, "moellons", pas=0.12, creux=0.07, decalage=TRAVEE * pair, talus=talus)
        if coin:
            paroi(F, droite, TRAVEE - FRUIT * bas, bas, haut, m, "moellons", pas=0.12, creux=0.07, decalage=TRAVEE * pair, talus=talus, haut=lambda x: (TRAVEE - x) / FRUIT)
    for i in range(2 if n < 2 else 1):
        m = 2 if n < 2 else 1
        g.bloc(F, TRAVEE * i / m + 0.003, TRAVEE * (i + 1) / m - 0.003, -0.13, 0.36, -0.14, 0.02 + random.Random(graine + i).uniform(-0.01, 0.01), n, graine + i, faces="agdhf", biseau=0.03, jeu=0.012)


def soutenement_angle(F, n, graine):
    """La chaîne de pierre à l'angle de deux murs de terrasse, dehors à gauche et devant ; l'origine est l'angle, en haut."""
    k = 14 if n < 2 else 3
    for i in range(k):
        bas, haut = PIED + (-0.12 - PIED) * i / k, PIED + (-0.12 - PIED) * (i + 1) / k
        cotes = (0.66, 0.4) if i % 2 else (0.4, 0.66)
        coins = {(x, y, q): (-p + x * cotes[0], -p + y * cotes[1], z) for x in (0, 1) for y in (0, 1) for q, (z, p) in enumerate((z, 0.06 - FRUIT * z) for z in (bas, haut))}
        g.pierre(F, coins, max(n, 1) if haut < -3 else n, graine + i, faces="agdhf" if n < 2 else "ag", biseau=0.025)
    g.bloc(F, -0.17, 0.42, -0.17, 0.42, -0.13, 0.05, n, graine + 40, faces="agdhf", biseau=0.03)


def escalier_de_rue(F, n, graine, large=2.4):
    """Neuf marches de pierre entre deux murets : 1,5 m de montée sur 3 m. y monte vers le fond ; z = 0 est le bas."""
    for k in range(9):
        z, y = 1.5 * (k + 1) / 9, 3.0 * k / 9
        if n == 2 and k % 3:
            continue
        m = 2 if n < 2 else 1
        for i in range(m):
            g.bloc(F, -large / 2 + large * i / m + 0.004, -large / 2 + large * (i + 1) / m - 0.004, y - 0.03, y + 3.0 / 9 + (0.7 if n == 2 else 0.03), z - (0.55 if n == 2 else 0.24), z, n, graine + 3 * k + i, faces="ah", biseau=0.02, jeu=0.01)
    F.plaque([(-large / 2, 0, -0.1), (large / 2, 0, -0.1), (large / 2, 3.1, 1.4), (-large / 2, 3.1, 1.4)], "pierre_taille", [(0, 0), (large, 0), (large, 3.4), (0, 3.4)], 0.1)
    for s in (-1, 1):
        x = s * (large / 2 + 0.17)
        coins = {}
        for i in (0, 1):
            for j in (0, 1):
                for q in (0, 1):
                    coins[i, j, q] = (x + (i - 0.5) * 0.34, -0.1 + 3.2 * j, -1.6 if q == 0 else 0.28 + 1.55 * j)
        g.pierre(F, coins, n, graine + 60 + s, couche="rempart", faces="agdhf", biseau=0.03)


def dalle(F, n, graine, pair=0):
    """Un pan de sol dallé d'une travée, le long d'un mur de terrasse. z = 0 est sa surface ; son bord du fond descend en terre."""
    u, v = TRAVEE * pair, 0.5
    F.plaque([(0, 0, 0), (TRAVEE, 0, 0), (TRAVEE, TRAVEE, 0), (0, TRAVEE, 0)], "pierre_taille", [(u, 0), (u + TRAVEE, 0), (u + TRAVEE, TRAVEE), (u, TRAVEE)], v)
    if n < 2:
        F.plaque([(TRAVEE, TRAVEE, -0.25), (0, TRAVEE, -0.25), (0, TRAVEE, 0), (TRAVEE, TRAVEE, 0)], "pierre_taille", [(u, 0), (u + TRAVEE, 0), (u + TRAVEE, 0.25), (u, 0.25)], v)


def inscrire(inscrire_):
    """Range les pièces de ce fichier dans le catalogue du kit."""
    for s in ("plein", "archere", "contrefort", "hourd"):
        inscrire_(f"courtine_{s}", "enceinte", 2, courtine, sorte=s)
    for nom, tour in (("tour", TOUR), ("grosse_tour", GROSSE_TOUR)):
        inscrire_(f"{nom}_pied", "tours", 0, tour_pied, tour=tour)
        for s in ("plein", "archere", "fenetre"):
            inscrire_(f"{nom}_{s}", "tours", 0, tour_corps, tour=tour, sorte=s)
        inscrire_(f"{nom}_couronne", "tours", 0, tour_couronne, tour=tour)
        inscrire_(f"{nom}_toit", "tours", 0, tour_toit, tour=tour)
    inscrire_("echauguette", "tours", 0, echauguette)
    for p in (0, 1):
        inscrire_(f"fort_plein_{p}", "chateau", 1, mur_fort, pair=p)
        for s in ("archere", "croisee", "lancette"):
            inscrire_(f"fort_{s}_{p}", "chateau", 1, mur_fort, sorte=s, pair=p)
        inscrire_(f"fort_pied_{p}", "chateau", 1, mur_fort_pied, pair=p)
        inscrire_(f"soutenement_{p}", "terrasses", 1, soutenement, pair=p)
        inscrire_(f"dalle_{p}", "terrasses", 1, dalle, pair=p)
    inscrire_("soutenement_coin", "terrasses", 1, soutenement, coin=True)
    inscrire_("soutenement_angle", "terrasses", 0, soutenement_angle)
    inscrire_("fort_pied_angle", "chateau", 0, angle_fort_pied)
    inscrire_("fort_couronne", "chateau", 1, couronne)
    inscrire_("fort_couronne_angle", "chateau", 0, couronne_angle)
    for t in (4, 5, 6, 7):
        inscrire_(f"pavillon_{t}", "chateau", t, pavillon, travees=t)
    inscrire_("fort_porte", "chateau", 3, porte_forte)
    inscrire_("fort_vantaux_ouverts", "chateau", 3, vantaux_ouverts)
    inscrire_("chapelle_travee", "chapelle", 2, chapelle_travee)
    inscrire_("chapelle_facade", "chapelle", 5, chapelle_facade)
    inscrire_("chapelle_abside", "chapelle", 5, chapelle_abside)
    inscrire_("clocheton", "chapelle", 0, clocheton)
    inscrire_("pont_arche", "terrasses", 0, pont_arche)
    inscrire_("escalier_de_rue", "terrasses", 0, escalier_de_rue)
