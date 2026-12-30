"""Le kit modulaire de la ville de montagne : ses pièces, leurs cotes et leurs variantes.

Tout se pose sur une trame de 0,75 m. Une travée de façade fait 1,5 m de large ; le rez-de-chaussée 3 m de haut, un
étage 2,7 m, et le plancher qui les sépare 0,17 m. Le nu du mur est le plan y = 0 ; les bois saillent de quelques
centimètres vers la rue. Le jeu assemble les pièces (`Montagne/Assemblage`) ; aucune n'a de poteau à ses bords, c'est
l'assemblage qui pose les poteaux entre deux travées.

`PIECES` donne chaque pièce par son nom : la fonction qui la dessine, sa famille (un fichier FBX), et sa largeur en
travées. Une pièce se dessine à trois niveaux de détail.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import random

import geometrie as g
from geometrie import Forme, v3

TRAVEE, RDC, ETAGE, PLANCHER = 1.5, 3.0, 2.7, 0.17
SAILLIE = 0.42           # l'encorbellement d'un étage sur celui du dessous
DEBORD = 0.42            # ce que l'égout du toit dépasse du mur
RIVE = 0.40              # ce que le toit dépasse du pignon
PENTE = math.radians(54)
COYAU = math.radians(37)  # le bas du toit s'adoucit au-dessus du mur
RETOUR = 0.45            # largeur du coyau à l'intérieur du mur
LARGEURS = (3, 4, 5, 6)  # travées d'un pignon
COUVERTURES = ("chaume", "bardeaux", "ardoise", "tuiles")
RABAT = math.radians(59)  # la pente d'une demi-croupe
EPAISSEURS = {"bardeaux": 0.024, "ardoise": 0.013, "tuiles": 0.019}
LARGEURS_D_ECAILLE = {"bardeaux": (0.11, 0.25), "ardoise": (0.19, 0.3), "tuiles": (0.15, 0.18)}

_MATIERES = {c["id"]: c for t in json.loads((Path(__file__).parent / "matieres.json").read_text(encoding="utf-8"))
             ["tableaux"].values() for c in t}


def metres(couche: str) -> float:
    return _MATIERES[couche]["metres"]


# ---------- Le bois de la façade ----------

def bois(F, x0, z0, x1, z1, largeur, n, graine, saillie=0.04, ep=0.09, **options):
    """Une pièce de charpente dans le plan de la façade, qui saille de `saillie` devant le nu du mur."""
    y = ep / 2 - saillie
    g.poutre(F, (x0, y, z0), (x1, y, z1), largeur, ep, n, graine, **options)


def volet(l, h, n, graine):
    """Un vantail de volet, gonds en x = 0, extérieur vers -y quand il est fermé."""
    V, k = Forme(), max(2, round(l / 0.15))
    tirage = random.Random(graine)
    if n == 2:
        for y, sens in ((-0.03, 1), (0.0, -1)):
            coins = [(0, y, 0), (l, y, 0), (l, y, h), (0, y, h)]
            V.plaque(coins[::sens], "planches", [(c[0], c[2]) for c in coins[::sens]], 0.5)
        return V
    v = tirage.random()
    for i in range(k):
        x = l * (i + 0.5) / k
        g.planche(V, (x, -0.014, tirage.uniform(-0.006, 0.004)), (x, -0.014, h + tirage.uniform(-0.004, 0.006)), l / k - 0.006,
                  0.026, n, graine * 9 + i, couche="poutre", dos=True, variation=min(1, max(0, v + tirage.uniform(-0.14, 0.14))))
    for z in (0.17 * h, 0.83 * h):
        g.planche(V, (0.02, 0.011, z), (l - 0.02, 0.011, z), 0.085, 0.022, n, graine + int(z * 90), dehors=(0, 1, 0),
                  couche="poutre", dos=True, variation=v)
        if n == 0:
            g.poutre(V, (0.0, -0.031, z), (l * 0.78, -0.031, z), 0.034, 0.008, 0, graine + 3, biseau=0.003, couche="fer")
    return V


def cadre_de_pierre(F, x0, x1, z0, z1, n, graine, fond=0.15, appui=True):
    """L'encadrement d'une baie en pierre de taille : linteau, appui saillant, piédroits en besace."""
    tirage = random.Random(graine + 5)
    if n == 2:
        for a, b, c, d in ((x0 - 0.15, x1 + 0.15, z1, z1 + 0.2), (x0 - 0.12, x1 + 0.12, z0 - 0.12, z0),
                           (x0 - 0.15, x0, z0, z1), (x1, x1 + 0.15, z0, z1)):
            F.plaque([(a, -0.03, c), (b, -0.03, c), (b, -0.03, d), (a, -0.03, d)], "pierre_taille",
                     [(a, c), (b, c), (b, d), (a, d)], 0.5)
        return
    g.bloc(F, x0 - 0.17, x1 + 0.17, -0.035, fond, z1, z1 + 0.21, n, graine + 1, faces="agdhb")
    if appui:
        g.bloc(F, x0 - 0.14, x1 + 0.14, -0.09, fond, z0 - 0.12, z0, n, graine + 2, faces="agdhb")
    k = max(2, round((z1 - z0) / 0.32))
    for cote in (0, 1):
        for i in range(k):
            a, b = z0 + (z1 - z0) * i / k, z0 + (z1 - z0) * (i + 1) / k
            l = (0.13 if (i + cote) % 2 else 0.23) + tirage.uniform(-0.015, 0.02)
            xa, xb = (x0 - l, x0) if cote == 0 else (x1, x1 + l)
            g.bloc(F, xa, xb, -0.03 + tirage.uniform(-0.006, 0.006), fond, a + 0.003, b - 0.003, n, graine + 10 + i + 20 * cote,
                   faces="agd")


def fenetre(F, x0, x1, z0, z1, n, graine, cadre="bois", vantaux=1, traverse=False, volets=None, fond=0.12, vitree=True,
            grille=False):
    """Une baie : embrasure, châssis, vitrage au plomb (ou planche pleine), encadrement, volets.

    `volets` donne l'ouverture en degrés de chaque vantail, 0 fermé, 175 rabattu contre le mur ; None, aucun volet."""
    tirage = random.Random(graine)
    l, h, xc = x1 - x0, z1 - z0, (x0 + x1) / 2
    matiere = "poutre" if cadre == "bois" else "pierre_taille"
    uv = [(-l / 2, 0), (l / 2, 0), (l / 2, h), (-l / 2, h)]
    y = -0.012 if n == 2 or not fond else fond  # sans embrasure, la vitre se pose devant le mur plein
    F.interieur = 1.0 if vitree else 0.0
    F.plaque([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], "verre" if vitree else "planches", uv, tirage.random())
    F.interieur = 0.0
    if n < 2:
        v = tirage.random()
        for coins in ([(x0, 0, z0), (x1, 0, z0), (x1, fond, z0), (x0, fond, z0)],
                      [(x0, fond, z1), (x1, fond, z1), (x1, 0, z1), (x0, 0, z1)],
                      [(x0, 0, z0), (x0, fond, z0), (x0, fond, z1), (x0, 0, z1)],
                      [(x1, fond, z0), (x1, 0, z0), (x1, 0, z1), (x1, fond, z1)]) if fond else ():
            F.plaque(coins, matiere, [(c[0] + c[1], c[2] + c[1]) for c in coins], v, 0.2)
        if n == 0:
            for a, b in (((x0 + 0.02, z0), (x0 + 0.02, z1)), ((x1 - 0.02, z0), (x1 - 0.02, z1)),
                         ((x0, z0 + 0.02), (x1, z0 + 0.02)), ((x0, z1 - 0.02), (x1, z1 - 0.02))):
                g.poutre(F, (a[0], fond - 0.012, a[1]), (b[0], fond - 0.012, b[1]), 0.045, 0.03, 0, graine + int(a[1] * 50 + b[0] * 9),
                         biseau=0.005, jeu=0.2, bouts=(False, False))
        for i in range(1, vantaux):
            x = x0 + l * i / vantaux
            g.poutre(F, (x, fond - 0.035, z0), (x, fond - 0.035, z1), 0.075, 0.09, n, graine + 31 + i, couche=matiere, jeu=0.3)
        if traverse:
            z = z0 + h * 0.62
            g.poutre(F, (x0, fond - 0.03, z), (x1, fond - 0.03, z), 0.065, 0.08, n, graine + 41, couche=matiere, jeu=0.3)
        if grille:
            for i in range(1, max(2, round(l / 0.14))):
                x = x0 + l * i / max(2, round(l / 0.14))
                g.tube(F, [(x, 0.03, z0 - 0.02), (x, 0.03, z1 + 0.02)], [0.011, 0.011], 6 if n == 0 else 4, "fer", bouts=(False, False))
            for z in (z0 + h * 0.33, z0 + h * 0.67):
                g.tube(F, [(x0 - 0.02, 0.03, z), (x1 + 0.02, 0.03, z)], [0.011, 0.011], 6 if n == 0 else 4, "fer", bouts=(False, False))
    if cadre == "pierre":
        cadre_de_pierre(F, x0, x1, z0, z1, n, graine + 60)
    else:
        for x in (x0 - 0.05, x1 + 0.05):
            bois(F, x, z0 - 0.06, x, z1 + 0.06, 0.11, n, graine + int(x * 77), saillie=0.052, bouts=(False, False))
        bois(F, x0 - 0.15, z1 + 0.06, x1 + 0.15, z1 + 0.06, 0.13, n, graine + 71, saillie=0.06)
        bois(F, x0 - 0.13, z0 - 0.045, x1 + 0.13, z0 - 0.045, 0.085, n, graine + 72, saillie=0.105, ep=0.14, biseau=0.02)
    if volets:
        demi = l / len(volets)
        for k, ouvert in enumerate(volets):
            V = volet(demi - 0.004, h + 0.03, n, graine + 90 + k).tourner(-math.radians(ouvert), "z")
            droite = k == 1 or (len(volets) == 1 and tirage.random() < 0.5)
            F.ajouter(V, (x1 if droite else x0, -0.066, z0 - 0.015), miroir=droite)


def vantail(F, x0, x1, z0, z1, y, n, graine, planches=5):
    """Une porte de planches, ses deux pentures et son anneau."""
    tirage = random.Random(graine)
    if n == 2:
        F.plaque([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], "planches", [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], 0.4)
        return
    l, v = (x1 - x0) / planches, tirage.random()
    for i in range(planches):
        x = x0 + l * (i + 0.5)
        g.planche(F, (x, y + tirage.uniform(0, 0.006), z0), (x, y, z1), l - 0.005, 0.03, n, graine * 5 + i, couche="poutre",
                  variation=min(1, max(0, v + tirage.uniform(-0.12, 0.12))))
    for z in (z0 + 0.38, z0 + (z1 - z0) * 0.74):
        g.poutre(F, (x0 + 0.01, y - 0.019, z), (x0 + (x1 - x0) * 0.86, y - 0.019, z), 0.05, 0.01, n, graine + 7, biseau=0.004, couche="fer")
        if n == 0:
            for i in range(planches):
                g.bloc(F, x0 + l * (i + 0.42), x0 + l * (i + 0.58), y - 0.032, y - 0.02, z - 0.013, z + 0.013, 0, graine + i, couche="fer", biseau=0.004, jeu=0)
    if n == 0:
        c = v3(x1 - 0.14, y - 0.035, z0 + 1.02)
        g.tube(F, [c + v3(math.cos(t) * 0.055, 0, math.sin(t) * 0.055) for t in [i * math.pi / 5 for i in range(11)]], [0.008] * 11, 5, "fer", bouts=(False, False))


# ---------- Les travées de façade ----------

def colombage(F, n, graine, h=ETAGE, motif="grille", matiere="enduit"):
    """Une travée à pans de bois : sablières basse et haute, un motif de charpente, son remplissage enduit."""
    r = 1.0 if h < 2.9 else 1.05  # le dessus de l'allège
    bas, haut = 0.2, h - 0.18
    trous = []
    tirage = random.Random(graine * 13 + 1)
    j = lambda e=0.02: tirage.uniform(-e, e)
    if motif == "fenetre":
        trous = [(0.42, 1.08, r + 0.12, r + 1.1)]
    elif motif == "fenetre_double":
        trous = [(0.24, 1.26, r + 0.12, r + 1.12)]
    g.surface(F, 0, TRAVEE, 0, h, n, matiere, trous=trous if n < 2 else (), pas=0.17, bombe=0.012, graine=graine)
    bois(F, 0, 0.1, TRAVEE, 0.1, 0.2, n, graine + 1, saillie=0.06, bouts=(False, False))
    bois(F, 0, h - 0.09, TRAVEE, h - 0.09, 0.18, n, graine + 2, saillie=0.05, bouts=(False, False))
    if motif != "decharge":
        bois(F, 0, r + 0.05, TRAVEE, r + 0.05, 0.13, n, graine + 3, saillie=0.044, bouts=(False, False))
    colombe = lambda x, a, b, k, l=0.125: bois(F, x + j(), a, x + j(), b, l, n, graine + 20 + k, saillie=0.032, bouts=(False, False))
    if motif == "grille":
        for k, x in enumerate((0.5, 1.0)):
            colombe(x, bas, r, k)
            colombe(x, r + 0.11, haut, k + 4)
    elif motif == "croix":
        bois(F, 0.12, bas - 0.02, 1.38, r + 0.02, 0.125, n, graine + 5, saillie=0.034, arc=0.035, bouts=(False, False))
        bois(F, 1.38, bas - 0.02, 0.12, r + 0.02, 0.125, n, graine + 6, saillie=0.042, arc=0.035, bouts=(False, False))
        colombe(0.75, r + 0.11, haut, 1, 0.14)
    elif motif == "decharge":
        colombe(0.5, bas, haut, 1)
        colombe(1.0, bas, haut, 2)
        bois(F, 0.1, bas - 0.02, 1.4, haut + 0.02, 0.15, n, graine + 7, saillie=0.05, arc=0.07, bouts=(False, False))
    elif motif == "fourche":
        colombe(0.75, bas, haut, 1, 0.15)
        bois(F, 0.06, r + 0.02, 0.68, bas - 0.02, 0.115, n, graine + 8, saillie=0.04, arc=-0.07, bouts=(False, False))
        bois(F, 1.44, r + 0.02, 0.82, bas - 0.02, 0.115, n, graine + 9, saillie=0.04, arc=0.07, bouts=(False, False))
    elif motif in ("fenetre", "fenetre_double"):
        x0, x1, z0, z1 = [(0.42, 1.08, r + 0.12, r + 1.1), (0.24, 1.26, r + 0.12, r + 1.12)][motif == "fenetre_double"]
        ouverture = tirage.choice((None, (168, 172), (174, 150), (171, 176), (8, 174)))
        fenetre(F, x0, x1, z0, z1, n, graine + 200, vantaux=2, traverse=tirage.random() < 0.4, volets=ouverture)
        for k, x in enumerate((x0 - 0.05, x1 + 0.05)):
            colombe(x, z1 + 0.1, haut, k, 0.11)
        if tirage.random() < 0.5:
            bois(F, 0.12, bas - 0.02, 0.75, r + 0.01, 0.105, n, graine + 10, saillie=0.034, arc=0.05, bouts=(False, False))
            bois(F, 1.38, bas - 0.02, 0.75, r + 0.01, 0.105, n, graine + 11, saillie=0.034, arc=-0.05, bouts=(False, False))
        else:
            for k, x in enumerate((0.42, 1.08)):
                colombe(x, bas, r, k + 6, 0.115)


def colombage_porte(F, n, graine, matiere="enduit"):
    """Le rez-de-chaussée d'une maison à pans de bois, côté porte."""
    x0, x1, z1 = 0.26, 1.24, 2.08
    g.surface(F, 0, TRAVEE, 0, RDC, n, matiere, trous=[(x0, x1, 0, z1)] if n < 2 else (), pas=0.17, bombe=0.012, graine=graine)
    bois(F, 0, RDC - 0.09, TRAVEE, RDC - 0.09, 0.18, n, graine + 2, saillie=0.05, bouts=(False, False))
    for k, x in enumerate((x0 - 0.07, x1 + 0.07)):
        bois(F, x, 0, x, RDC - 0.18, 0.15, n, graine + 3 + k, saillie=0.06, bouts=(False, False))
    bois(F, x0 - 0.14, z1 + 0.09, x1 + 0.14, z1 + 0.09, 0.19, n, graine + 6, saillie=0.075)
    for k, x in enumerate((0.5, 1.0)):
        bois(F, x, z1 + 0.18, x, RDC - 0.18, 0.11, n, graine + 8 + k, saillie=0.032, bouts=(False, False))
    if n < 2:
        for x, y0, y1 in ((x0, 0, 0.14), (x1, 0.14, 0)):
            coins = [(x, y0, 0), (x, y1, 0), (x, y1, z1), (x, y0, z1)]
            F.plaque(coins, "poutre", [(c[1], c[2]) for c in coins], 0.4)
    vantail(F, x0, x1, 0, z1, 0.13 if n < 2 else -0.02, n, graine + 30)
    g.bloc(F, x0 - 0.12, x1 + 0.12, -0.16, 0.14, -0.1, 0.012, n, graine + 40, faces="agdh")


def paroi_de_planches(F, n, graine, h=RDC, ouverture=None):
    """Une travée pauvre : planches debout, larges et mal jointes, sur deux traverses."""
    tirage = random.Random(graine)
    x, k = 0.0, 0
    x0, x1, z0, z1 = ouverture[1:] if ouverture else (9, 9, 0, 0)
    if n == 2:
        g.surface(F, 0, TRAVEE, 0, h, 2, "planches", variation=0.5)
    else:
        while x < TRAVEE - 1e-6:
            l = min(tirage.uniform(0.17, 0.3), TRAVEE - x)
            if TRAVEE - x - l < 0.1:
                l = TRAVEE - x
            y, xc = tirage.uniform(-0.012, 0.012), x + l / 2
            bouts = [(0.0, h)] if not (x0 < xc < x1) else [(0.0, z0), (z1, h)]
            for a, b in bouts:
                if b - a > 0.05:
                    g.planche(F, (xc, y, a + tirage.uniform(-0.02, 0.01)), (xc, y + tirage.uniform(-0.006, 0.006), b), l - 0.008, 0.035,
                              n, graine * 3 + k, couche="poutre", bouts=(True, False))
            x, k = x + l, k + 1
        F.plaque([(0, 0.03, 0), (TRAVEE, 0.03, 0), (TRAVEE, 0.03, h), (0, 0.03, h)], "planches",
                 [(0, 0), (TRAVEE, 0), (TRAVEE, h), (0, h)], 0.0)
    bois(F, 0, 0.09, TRAVEE, 0.09, 0.18, n, graine + 61, saillie=0.07, bouts=(False, False))
    bois(F, 0, h - 0.08, TRAVEE, h - 0.08, 0.16, n, graine + 62, saillie=0.06, bouts=(False, False))
    if ouverture and ouverture[0] == "fenetre":
        fenetre(F, x0, x1, z0, z1, n, graine + 100, volets=(tirage.choice((0, 25, 160)),), vitree=tirage.random() < 0.35, fond=0.08)
    elif ouverture:
        for q, xx in enumerate((x0 - 0.06, x1 + 0.06)):
            bois(F, xx, 0, xx, z1 + 0.1, 0.14, n, graine + 70 + q, saillie=0.065)
        bois(F, x0 - 0.16, z1 + 0.07, x1 + 0.16, z1 + 0.07, 0.15, n, graine + 73, saillie=0.075)
        vantail(F, x0, x1, 0.02, z1, 0.02 if n < 2 else -0.03, n, graine + 80, planches=max(4, round((x1 - x0) / 0.22)))


def torchis(F, n, graine, h=RDC, motif="plein"):
    """Une travée pauvre en torchis : peu de bois, un enduit de terre épais et inégal."""
    tirage = random.Random(graine)
    baie = {"plein": None, "fenetre": (0.5, 1.02, 1.25, 1.85), "porte": (0.32, 1.2, 0.0, 1.95)}[motif]
    g.surface(F, 0, TRAVEE, 0, h, n, "torchis", trous=[baie] if baie and n < 2 else (), pas=0.15, bombe=0.026, graine=graine)
    bois(F, 0, 0.09, TRAVEE, 0.09, 0.18, n, graine + 1, saillie=0.06, bouts=(False, False))
    bois(F, 0, h - 0.08, TRAVEE, h - 0.08, 0.16, n, graine + 2, saillie=0.05, bouts=(False, False))
    if motif == "plein":
        x = tirage.uniform(0.6, 0.9)
        bois(F, x, 0.18, x + tirage.uniform(-0.05, 0.05), h - 0.16, 0.13, n, graine + 3, saillie=0.028, arc=tirage.uniform(-0.05, 0.05), bouts=(False, False))
        if tirage.random() < 0.6:
            bois(F, 0.08, h * 0.55, x, 0.16, 0.12, n, graine + 4, saillie=0.022, arc=0.06, bouts=(False, False))
    elif motif == "fenetre":
        fenetre(F, *baie, n, graine + 100, volets=(tirage.choice((15, 165, 172)),), vitree=False, fond=0.09)
    else:
        for q, x in enumerate((baie[0] - 0.06, baie[1] + 0.06)):
            bois(F, x, 0, x, baie[3] + 0.1, 0.14, n, graine + 70 + q, saillie=0.05)
        bois(F, baie[0] - 0.16, baie[3] + 0.07, baie[1] + 0.16, baie[3] + 0.07, 0.15, n, graine + 73, saillie=0.06)
        vantail(F, baie[0], baie[1], 0.02, baie[3], 0.06 if n < 2 else -0.02, n, graine + 80, planches=4)


def mur(F, x0, x1, z0, z1, n, couche, decalage, trous=(), y=0.0, graine=0):
    """Un pan de maçonnerie. La pierre se sculpte sur sa propre texture ; l'enduit garde la main du maçon."""
    if couche in ("enduit", "torchis"):
        g.surface(F, x0, x1, z0, z1, n, couche, y, trous if n < 2 else (), pas=0.2, bombe=0.014, graine=graine, decalage=decalage)
    else:
        creux = {"moellons": 0.055, "rempart": 0.05, "pierre_enduite": 0.022}[couche]
        g.surface(F, x0, x1, z0, z1, n, couche, y, trous if n < 2 else (), pas=0.075, relief_m=creux, metres=metres(couche), decalage=decalage)


def maconnerie(F, n, graine, couche="moellons", h=RDC, motif="plein", pair=0):
    """Une travée de pierre. `pair` dit quelle moitié du carreau de 3 m elle porte : deux travées voisines alternent,
    et leurs pierres se raccordent."""
    d = TRAVEE * pair
    if motif == "plein":
        mur(F, 0, TRAVEE, 0, h, n, couche, d, graine=graine)
    elif motif == "fenetre":
        b = (0.46, 1.04, 1.25, 2.05) if h > 2.9 else (0.42, 1.08, 1.0, 1.95)
        mur(F, 0, TRAVEE, 0, h, n, couche, d, [b], graine=graine)
        fenetre(F, *b, n, graine + 100, cadre="pierre", fond=0.15, grille=h > 2.9, volets=None if h > 2.9 else (172, 169))
    elif motif == "meneaux":
        b = (0.3, 1.2, 0.95, 2.1)
        mur(F, 0, TRAVEE, 0, h, n, couche, d, [b], graine=graine)
        fenetre(F, *b, n, graine + 100, cadre="pierre", vantaux=2, traverse=True, fond=0.16)
    elif motif == "soupirail":
        b = (0.5, 1.0, 0.16, 0.44)
        mur(F, 0, TRAVEE, 0, h, n, couche, d, [b], graine=graine)
        fenetre(F, *b, n, graine + 100, cadre="pierre", fond=0.17, grille=True, vitree=False)
    elif motif == "porte":
        arc(F, n, graine, couche, h, 0.75, 0.5, 1.62, d)


def arc(F, n, graine, couche, h, xc, r, zs, decalage, largeur=TRAVEE, claveaux=9, fermee=True, e=0.24):
    """Une porte en plein cintre : piédroits, claveaux, seuil, vantail au fond de l'embrasure."""
    R, tirage = r + e, random.Random(graine + 9)
    if n == 2:
        mur(F, 0, largeur, 0, h, 2, couche, decalage)
        vantail(F, xc - r, xc + r, 0, zs + r * 0.8, -0.02, 2, graine)
        return
    mur(F, 0, largeur, 0, h, n, couche, decalage, [(xc - R, xc + R, 0, zs + R)])
    creux = 0.0 if n or couche == "enduit" else 0.05
    pas, rangs = (14, 3) if n == 0 else (8, 1)

    def tympan(t, s):
        x, z = xc + R * math.cos(t), zs + R * math.sin(t)
        z += (zs + R - z) * s
        return (x, g.creuser(couche, metres(couche), x + decalage, z, creux) if creux else 0.0, z)

    grille = [[F.sommet(tympan(math.pi * i / pas, s / rangs)) for s in range(rangs + 1)] for i in range(pas + 1)]
    for i in range(pas):
        for s in range(rangs):
            ids = [grille[i + 1][s], grille[i][s], grille[i][s + 1], grille[i + 1][s + 1]]
            if s == rangs - 1 or True:
                F.face(ids, couche, [(F.points[q][0] + decalage, F.points[q][2]) for q in ids], 0.5, 0, n == 0)
    fond = 0.2
    # Le mortier, en retrait des pierres : au fond d'un joint, de face comme dans l'embrasure, et entre une pierre courte et le mur, on voit
    # de la maçonnerie, jamais ce que la maison a derrière. Son profil, de l'embrasure au mur : le tableau, le fond, et le retour qui
    # ferme ce fond, sans quoi un regard de biais passerait à côté.
    profil = ((r + 0.012, fond), (r + 0.012, 0.03), (R + 0.005, 0.03), (R + 0.005, -0.004))
    tour = [(1.0, 0.0, 0.0), *((math.cos(math.pi * i / pas), math.sin(math.pi * i / pas), zs) for i in range(pas + 1)), (-1.0, 0.0, 0.0)]
    for (c0, s0, z0), (c1, s1, z1) in zip(tour, tour[1:]):
        for (q0, y0), (q1, y1) in zip(profil, profil[1:]):
            coins = [(xc + q0 * c0, y0, z0 + q0 * s0), (xc + q1 * c0, y1, z0 + q1 * s0), (xc + q1 * c1, y1, z1 + q1 * s1), (xc + q0 * c1, y0, z1 + q0 * s1)]
            F.plaque(coins, "pierre_taille", [(x + y, z) for x, y, z in coins], 0.3, 0.0)
    for k in range(claveaux):
        a, b = math.pi * k / claveaux + 0.004, math.pi * (k + 1) / claveaux - 0.004
        ext = R + tirage.uniform(-0.01, 0.045)
        # i suit l'angle décroissant pour garder la gauche à gauche ; k va du dedans au dehors.
        coins = {}
        for i, t in ((0, b), (1, a)):
            for j, y in ((0, -0.04), (1, fond)):
                for q, rayon in ((0, r), (1, ext)):
                    coins[i, j, q] = (xc + rayon * math.cos(t), y, zs + rayon * math.sin(t))
        g.pierre(F, coins, n, graine + 300 + k, faces="agdhb")
    k = 4
    for cote in (0, 1):
        for i in range(k):
            a, b = zs * i / k, zs * (i + 1) / k
            l = (e - 0.03 if (i + cote) % 2 else e + 0.1) + tirage.uniform(-0.01, 0.02)
            l = min(l, (xc - r if cote == 0 else largeur - xc - r) - 0.012)  # jamais dans la travée voisine
            xa, xb = (xc - r - l, xc - r) if cote == 0 else (xc + r, xc + r + l)
            g.bloc(F, xa, xb, -0.038 + tirage.uniform(-0.006, 0.006), fond, a + 0.003, b - 0.003, n, graine + 340 + i + 9 * cote, faces="agdh")
    if fermee:
        vantail(F, xc - r - 0.02, xc + r + 0.02, 0, zs + r + 0.03, fond - 0.02, n, graine + 30)
    g.bloc(F, xc - r - 0.12, xc + r + 0.12, -0.18, fond, -0.12, 0.01, n, graine + 390, faces="agdh")


def echoppe(F, n, graine, matiere="moellons"):
    """Deux travées ouvertes sur la rue : l'étal rabattu, l'auvent relevé, le fond garni de l'échoppe."""
    l, x0, x1, z0, z1 = 2 * TRAVEE, 0.34, 2.66, 0.92, 2.28
    tirage = random.Random(graine)
    mur(F, 0, l, 0, RDC, n, matiere, 0.0, [(x0, x1, z0, z1)], graine=graine)
    bois(F, 0.06, z1 + 0.14, l - 0.06, z1 + 0.14, 0.27, n, graine + 1, saillie=0.09, ep=0.16)
    for k, x in enumerate((x0 - 0.07, x1 + 0.07)):
        bois(F, x, z0 - 0.05, x, z1 + 0.02, 0.17, n, graine + 2 + k, saillie=0.07, ep=0.16, bouts=(True, False))
    if n == 2:
        F.interieur = 0.8
        F.plaque([(x0, -0.015, z0), (x1, -0.015, z0), (x1, -0.015, z1), (x0, -0.015, z1)], "planches", [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], 0.1)
        F.interieur = 0.0
    else:
        f = 1.15  # la profondeur de l'échoppe
        F.interieur = 1.0
        for coins in ([(x0, f, z0), (x1, f, z0), (x1, f, z1), (x0, f, z1)], [(x0, 0, z0), (x0, f, z0), (x0, f, z1), (x0, 0, z1)],
                      [(x1, f, z0), (x1, 0, z0), (x1, 0, z1), (x1, f, z1)], [(x0, f, z1), (x1, f, z1), (x1, 0, z1), (x0, 0, z1)],
                      [(x0, 0, z0), (x1, 0, z0), (x1, f, z0), (x0, f, z0)]):
            F.plaque(coins, "planches", [(c[0] + c[1], c[2] + c[1] * (c[2] in (z0, z1))) for c in coins], 0.3)
        for z in (z0 + 0.55, z0 + 0.95):
            g.planche(F, (x0, f - 0.14, z), (x1, f - 0.14, z), 0.26, 0.03, n, graine + int(z * 10), dehors=(0, 0, 1), couche="poutre", dos=True)
            x = x0 + 0.14
            while x < x1 - 0.14:
                quoi, r = tirage.random(), tirage.uniform(0.055, 0.095)
                if quoi < 0.45:
                    hp = r * tirage.uniform(1.8, 2.8)
                    g.tube(F, [(x, f - 0.14, z + 0.015 + hp * q) for q in (0, 0.3, 0.65, 0.88, 1)], [r * 0.6, r, r * 0.95, r * 0.5, r * 0.62],
                           8 if n == 0 else 5, "enduit", bouts=(False, True), graine=int(x * 100))
                elif quoi < 0.8:
                    g.tube(F, [(x, f - 0.26, z + 0.015 + r * 0.8), (x, f - 0.03, z + 0.015 + r * 0.8)], [r * 0.8] * 2, 8 if n == 0 else 5, "toile", graine=int(x * 90))
                x += r * 2 + tirage.uniform(0.03, 0.16)
        F.interieur = 0.0
    # L'étal, planche épaisse sur trois aisseliers, et ce qu'on y vend.
    g.planche(F, (x0 - 0.04, -0.27, z0 + 0.02), (x1 + 0.04, -0.27, z0 + 0.02), 0.62, 0.055, n, graine + 11, dehors=(0, 0, 1), couche="poutre", dos=True)
    if n < 2:
        for k, x in enumerate((x0 + 0.1, (x0 + x1) / 2, x1 - 0.1)):
            g.poutre(F, (x, -0.02, z0 - 0.5), (x, -0.47, z0 - 0.01), 0.075, 0.075, n, graine + 12 + k, dehors=(0, -1, -1), dos=True)
    # L'auvent : le volet du haut, relevé et tenu par deux perches.
    bas, haut = v3(0, -1.02, z1 + 0.02), v3(0, -0.06, z1 + 0.3)
    k = 1 if n else 5
    for i in range(k):
        a, b = bas + (haut - bas) * (i / k), bas + (haut - bas) * ((i + 1.08) / k)
        c, d = (a + b) / 2, b - a
        g.planche(F, (x0 - 0.1, c[1], c[2] + 0.012 * (k - i) / k), (x1 + 0.1, c[1], c[2] + 0.012 * (k - i) / k), float((d @ d) ** 0.5), 0.026, n, graine + 21 + i,
                  dehors=(0, -d[2], d[1]) if d[1] > 0 else (0, d[2], -d[1]), couche="poutre", dos=True)
    if n < 2:
        for k, x in enumerate((x0 + 0.05, x1 - 0.05)):
            g.poutre(F, (x, -0.5, z0 + 0.04), (x, -0.9, z1 + 0.03), 0.045, 0.045, n, graine + 31 + k, dehors=(0, -1, 0), dos=True)


def etable(F, n, graine, matiere="planches"):
    """Deux travées de grande porte : deux vantaux de planches sous un linteau de bois, l'un entrouvert."""
    l, x0, x1, z1 = 2 * TRAVEE, 0.4, 2.6, 2.35
    if matiere == "planches":
        for q, (a, b) in enumerate(((0, x0), (x1, l))):
            for k in range(2):
                xa = a + (b - a) * k / 2
                g.planche(F, (xa + (b - a) / 4, 0, 0), (xa + (b - a) / 4, 0, RDC), (b - a) / 2 - 0.008, 0.035, n, graine + q * 4 + k, couche="poutre")
        g.surface(F, x0, x1, z1, RDC, n, "planches", variation=0.4)
        bois(F, 0, RDC - 0.08, l, RDC - 0.08, 0.16, n, graine + 62, saillie=0.06, bouts=(False, False))
    else:
        mur(F, 0, l, 0, RDC, n, matiere, 0.0, [(x0, x1, 0, z1)], graine=graine)
    for q, x in enumerate((x0 - 0.02, x1 + 0.02)):
        bois(F, x, 0, x, z1 + 0.05, 0.2, n, graine + 70 + q, saillie=0.08, ep=0.18)
    bois(F, x0 - 0.3, z1 + 0.13, x1 + 0.3, z1 + 0.13, 0.26, n, graine + 73, saillie=0.1, ep=0.2)
    if n == 2:
        vantail(F, x0, x1, 0, z1, -0.02, 2, graine)
        return
    f, bas = 0.7, 0.02  # la profondeur de ce qu'on voit derrière le vantail : fermée de tous côtés, on ne voit pas dehors au travers
    for coins in ([(x0, f, bas), (x1, f, bas), (x1, f, z1), (x0, f, z1)], [(x0, 0, bas), (x0, f, bas), (x0, f, z1), (x0, 0, z1)],
                  [(x1, f, bas), (x1, 0, bas), (x1, 0, z1), (x1, f, z1)], [(x0, f, z1), (x1, f, z1), (x1, 0, z1), (x0, 0, z1)],
                  [(x0, 0, bas), (x1, 0, bas), (x1, f, bas), (x0, f, bas)]):
        F.plaque(coins, "planches", [(c[0] + c[1], c[2] + c[1] * (c[2] in (bas, z1))) for c in coins], 0.0)
    vantail(F, x0 + 0.08, (x0 + x1) / 2, 0.03, z1, 0.05, n, graine + 80, planches=5)
    V = Forme()
    vantail(V, 0, (x1 - x0) / 2 - 0.08, 0.03, z1, 0.0, n, graine + 90, planches=5)
    F.ajouter(V.tourner(-math.radians(24), "z"), (x1 - 0.08, 0.05, 0), miroir=True)


# ---------- La charpente entre les travées ----------

def poteau(F, n, graine, h, largeur=0.2, saillie=0.055):
    bois(F, 0, 0, 0, h, largeur, n, graine, saillie=saillie, ep=0.13, bouts=(False, False))


def poteau_cornier(F, n, graine, h):
    """Le poteau d'angle d'une façade : il se voit sur deux côtés. Son arête est en (0, 0)."""
    g.poutre(F, (0.105, 0.06, 0), (0.105, 0.06, h), 0.25, 0.24, n, graine, bouts=(False, False), biseau=0.02, dos=True)


def chaine_d_angle(F, n, graine, h):
    """Des pierres de taille en besace, une longue une courte, sur les deux faces d'un angle."""
    tirage, z, k = random.Random(graine), 0.0, 0
    if n == 2:
        g.bloc(F, -0.04, 0.24, -0.04, 0.38, 0, h, 2, graine, faces="ag")
        return
    while z < h - 0.05:
        e = min(tirage.uniform(0.26, 0.37), h - z)
        if h - z - e < 0.14:
            e = h - z
        # Sur la rue, la longue s'arrête avant l'ouverture d'une échoppe voisine.
        lx, ly = (0.3, 0.26) if k % 2 else (0.17, 0.5)
        g.bloc(F, -0.045 + tirage.uniform(-0.006, 0.004), lx + tirage.uniform(-0.02, 0.015), -0.045 + tirage.uniform(-0.006, 0.004),
               ly + tirage.uniform(-0.03, 0.03), z + 0.004, z + e - 0.004, n, graine + k, faces="agdhb" if n == 0 else "agd")
        z, k = z + e, k + 1


def encorbellement(F, n, graine):
    """Sous un étage qui avance : les bouts de solives, le plancher vu d'en dessous, un aisselier au droit du poteau.
    z = 0 est le bas de l'étage, y = 0 le nu du mur du dessous."""
    y = -SAILLIE
    coins = [(0, y, -0.004), (0, 0.02, -0.004), (TRAVEE, 0.02, -0.004), (TRAVEE, y, -0.004)]
    F.plaque(coins, "planches", [(c[1], c[0]) for c in coins], 0.3)
    if n == 2:
        F.plaque([(0, -0.02, -PLANCHER), (TRAVEE, -0.02, -PLANCHER), (TRAVEE, y, 0), (0, y, 0)], "poutre", [(0, 0), (1.5, 0), (1.5, 0.5), (0, 0.5)], 0.3)
        return
    for k, x in enumerate((0.25, 0.75, 1.25)):
        g.poutre(F, (x, 0.05, -PLANCHER / 2), (x, y - 0.03, -PLANCHER / 2), 0.15, PLANCHER - 0.012, n, graine + k, dehors=(0, 0, -1),
                 biseau=0.022, bouts=(False, True), dos=True)
    F.plaque([(0, 0.0, -PLANCHER), (TRAVEE, 0.0, -PLANCHER), (TRAVEE, 0.0, 0), (0, 0.0, 0)], "poutre", [(0, 0), (0, 1.5), (0.17, 1.5), (0.17, 0)], 0.2)


def aisselier(F, n, graine):
    """La jambe courbe qui porte l'encorbellement au droit d'un poteau."""
    if n == 2:
        return
    g.poutre(F, (0, -0.03, -PLANCHER - 0.62), (0, -SAILLIE + 0.05, -PLANCHER + 0.02), 0.13, 0.13, n, graine, dehors=(0, -1, -1), dos=True, biseau=0.02)
    g.poutre(F, (0, 0.05, -PLANCHER / 2), (0, -SAILLIE - 0.05, -PLANCHER / 2), 0.19, PLANCHER + 0.02, n, graine + 1, dehors=(0, 0, -1), biseau=0.026,
             bouts=(False, True), dos=True)


def solives(F, n, graine):
    """Entre deux étages au même nu : la ligne des bouts de solives. z = 0 est le bas de l'étage."""
    F.plaque([(0, 0.0, -PLANCHER), (TRAVEE, 0.0, -PLANCHER), (TRAVEE, 0.0, 0), (0, 0.0, 0)], "poutre", [(0, 0), (0, 1.5), (0.17, 1.5), (0.17, 0)], 0.35)
    if n < 2:
        for k, x in enumerate((0.0, 0.5, 1.0)):
            g.poutre(F, (x, 0.05, -PLANCHER / 2), (x, -0.075, -PLANCHER / 2), 0.14, PLANCHER - 0.02, n, graine + k, dehors=(0, 0, -1), bouts=(False, True), dos=True)


def bandeau(F, n, graine):
    """Entre deux étages de pierre : un larmier taillé."""
    g.bloc(F, 0.002, TRAVEE - 0.002, -0.075, 0.05, -PLANCHER, 0, n, graine, faces="agdhb", biseau=0.03)


def soubassement(F, n, graine, pair=0, haut=0.0, bas=-2.6):
    """Le socle de pierre qui rattrape la pente : il descend bien au-dessous du seuil. Un peu en avant du mur."""
    d = TRAVEE * pair
    g.surface(F, 0, TRAVEE, bas, haut - 0.09, n, "moellons", -0.075, pas=0.085, relief_m=0.07, metres=metres("moellons"), decalage=d)
    k, tirage = 3, random.Random(graine)
    x = 0.0
    for i in range(k):
        l = TRAVEE / k
        g.bloc(F, x + 0.003, x + l - 0.003, -0.11 + tirage.uniform(-0.012, 0.008), 0.03, haut - 0.1, haut + tirage.uniform(-0.006, 0.004), n, graine + i, faces="agdh")
        x += l


# ---------- Le toit ----------

def profil(l: float):
    """La ligne du toit d'un versant, de l'égout au faîte, pour un bâtiment de largeur l : trois points (x, z)."""
    z0 = 0.1
    z1 = z0 + RETOUR * math.tan(COYAU)
    return [(-DEBORD, z0 - DEBORD * math.tan(COYAU)), (RETOUR, z1), (l / 2, z1 + (l / 2 - RETOUR) * math.tan(PENTE))]


def hauteur_du_toit(l: float, x: float) -> float:
    """Le dessus du toit à l'abscisse x de la façade d'un bâtiment de largeur l."""
    x = min(x, l - x)
    (xa, za), (xb, zb), (xc, zc) = profil(l)
    return za + (x - xa) * math.tan(COYAU) if x < xb else zb + (x - xb) * math.tan(PENTE)


def rabat(l: float) -> float:
    """La hauteur où commence une demi-croupe, sur le nu du pignon d'un bâtiment de largeur l."""
    return profil(l)[2][1] * (0.4 + l / TRAVEE / 30)


class Versant:
    """Un versant paramétré par s, la distance à l'égout le long de la pente. `ligne` : son profil, s'il n'est pas celui d'un toit
    de largeur l."""

    def __init__(self, l, ligne=None):
        self.p = [v3(x, 0, z) for x, z in (ligne or profil(l))]
        self.l1 = float(((self.p[1] - self.p[0]) @ (self.p[1] - self.p[0])) ** 0.5)
        self.l2 = float(((self.p[2] - self.p[1]) @ (self.p[2] - self.p[1])) ** 0.5)
        self.longueur = self.l1 + self.l2

    def point(self, s, y, leve=0.0):
        """Le point à la distance s de l'égout, à `leve` au-dessus du plan du toit ; le pli s'arrondit."""
        t = (s - self.l1 + 0.18) / 0.36
        t = min(1.0, max(0.0, t))
        t = t * t * (3 - 2 * t)
        d1, d2 = g.unitaire(self.p[1] - self.p[0]), g.unitaire(self.p[2] - self.p[1])
        base = self.p[0] + d1 * s if s < self.l1 else self.p[1] + d2 * (s - self.l1)
        d = g.unitaire(d1 * (1 - t) + d2 * t)
        q = base + v3(-d[2], 0, d[0]) * leve
        q[1] = y
        return q


def rangs(couche: str, longueur: float):
    """Les bas de rang le long de la pente, calés sur ceux que porte la texture, et le décalage de sa verticale."""
    m, r = metres(couche), _MATIERES[couche]["rangs"]
    v = sorted(m * (1 - f) for f in r)
    suite, k = [], 0
    while True:
        s = v[k % len(v)] + m * (k // len(v)) - v[0]
        if s >= longueur - 0.02:
            break
        suite.append(s)
        k += 1
    return suite + [longueur], v[0]


def versant_ecaille(F, l, couche, y0, y1, n, graine):
    """Bardeaux, ardoises ou tuiles : chaque rang recouvre celui du dessous, chaque pièce a son jeu."""
    V, tirage = Versant(l), random.Random(graine)
    suite, dv = rangs(couche, V.longueur)
    ep = EPAISSEURS[couche]
    if n == 2:
        for a, b in ((0, V.l1), (V.l1, V.longueur)):
            F.plaque([V.point(a, y0), V.point(b, y0), V.point(b, y1), V.point(a, y1)], couche, [(y0, a + dv), (y0, b + dv), (y1, b + dv), (y1, a + dv)], 0.5)
        return
    for k in range(len(suite) - 1):
        a, b = suite[k], suite[k + 1]
        y = y0
        while y < y1 - 1e-6:
            pas = (y1 - y0) if n else tirage.uniform(*LARGEURS_D_ECAILLE[couche])
            fin = y1 if y1 - y - pas < 0.07 else y + pas
            leve = ep * (1.0 if n else tirage.choice((0.75, 0.9, 1.0, 1.1, 1.3, 1.7)))
            bas = max(0.0, a + (0 if n else tirage.uniform(-0.013, 0.012)))
            v = tirage.random()
            uv = lambda s, yy: (yy, s + dv)
            haut = min(b + 0.012, V.longueur)
            F.plaque([V.point(bas, y, leve), V.point(haut, y, 0.001), V.point(haut, fin, 0.001), V.point(bas, fin, leve * (1 if n else tirage.uniform(0.85, 1.15)))],
                     couche, [uv(a, y), uv(b, y), uv(b, fin), uv(a, fin)], v)
            F.plaque([V.point(bas, y, -0.006), V.point(bas, y, leve), V.point(bas, fin, leve), V.point(bas, fin, -0.006)], couche,
                     [uv(a + 0.02, y), uv(a + 0.05, y), uv(a + 0.05, fin), uv(a + 0.02, fin)], v * 0.4, 0.5)
            y = fin


EPAISSEUR_CHAUME = 0.3


def dessus_du_chaume(V: Versant, s: float, y: float, n: int) -> float:
    """L'épaisseur du chaume au point (s, y) : arrondie à l'égout, bosselée de près. Elle ne dépend que de la position,
    avec une période d'une travée le long du faîte : deux tronçons voisins se raccordent."""
    bord = min(1.0, max(0.0, s) / 0.24)
    e = EPAISSEUR_CHAUME * (0.6 + 0.4 * math.sqrt(bord * (2 - bord)))
    if n == 0:
        w = 2 * math.pi * y / TRAVEE
        e += 0.026 * math.sin(w + s * 1.7) + 0.018 * math.sin(s * 5.1 + 1.3) * math.cos(2 * w + 0.6) + 0.011 * math.sin(s * 11 + 3 * w)
    return e


def versant_chaume(F, l, y0, y1, n, graine):
    """Un versant de chaume : épais, bosselé, arrondi à l'égout, coupé net dessous."""
    V, tirage = Versant(l), random.Random(graine)
    ny = {0: max(1, round((y1 - y0) / 0.19)), 1: max(1, round((y1 - y0) / 0.75)), 2: 1}[n]
    ns = {0: 16, 1: 7, 2: 3}[n]
    ss = [V.longueur * (k / ns) ** 1.25 for k in range(ns + 1)]
    ys = [y0 + (y1 - y0) * i / ny for i in range(ny + 1)]
    grille = [[F.sommet(V.point(s - (0.03 if s == 0 else 0), y, dessus_du_chaume(V, s, y, n))) for y in ys] for s in ss]
    for k in range(ns):
        for i in range(ny):
            F.face((grille[k][i], grille[k + 1][i], grille[k + 1][i + 1], grille[k][i + 1]), "chaume",
                   ((ys[i], ss[k]), (ys[i], ss[k + 1]), (ys[i + 1], ss[k + 1]), (ys[i + 1], ss[k])), 0.5, 0, True)
    for i in range(ny):
        r = tirage.uniform(-0.02, 0.02) if n == 0 else 0
        F.plaque([V.point(0.07 + r, ys[i], -0.02), F.points[grille[0][i]], F.points[grille[0][i + 1]], V.point(0.07 + r, ys[i + 1], -0.02)],
                 "chaume", ((ys[i], 0), (ys[i], 0.3), (ys[i + 1], 0.3), (ys[i + 1], 0)), 0.12, 0.3)


def faite(F, n, graine, l, couche, y0, y1, bout):
    """Ce qui coiffe la rencontre des deux versants, de y0 à y1 : un bourrelet de chaume et ses liens, deux planches, des faîtières.
    `bout`, comme pour `toit` ; « bout » : ce qui reste du faîte derrière une croupe."""
    (_xe, _ze), (_xr, _zr), (xf, zf) = profil(l)
    if couche == "chaume":
        k = max(1, round((y1 - y0) / 0.25)) if n == 0 else 1
        ys = [y0 + (y1 - y0) * i / k for i in range(k + 1)]
        g.tube(F, [(xf, y, zf + 0.21 + (0.014 * math.sin(4 * math.pi * y / TRAVEE) if n == 0 else 0)) for y in ys], [0.3] * (k + 1), 11 if n == 0 else 7 if n == 1 else 4,
               "chaume", bouts=(bout != "courant", False), variation=0.35)
        if n < 2 and bout != "plat":
            for y in ([0.2, 0.7, 1.2] if bout == "courant" else [y0 + 0.14] if bout == "avant" else [y1 - 0.3 - 0.5 * i for i in range(int((y1 - y0 - 0.1) / 0.5))]):
                for s in (-1, 1):
                    e = random.Random(int(y * 100) + s + graine).uniform(-0.04, 0.04)
                    g.poutre(F, (xf + s * 0.52, y + e, zf - 0.12), (xf - s * 0.16, y - e, zf + 0.74), 0.05, 0.05, n, graine + int(y * 30) + s, dehors=(0, -1, 0), dos=True)
    elif couche == "bardeaux":
        for s in (-1, 1):
            d = g.unitaire(v3(math.cos(PENTE) * -s, 0, math.sin(PENTE)))
            nn = v3(-math.sin(PENTE) * -s * -1, 0, math.cos(PENTE)) if s < 0 else v3(math.sin(PENTE), 0, math.cos(PENTE))
            c = v3(xf, 0, zf) - d * (0.1 - 0.02 * s) + nn * 0.045
            g.planche(F, (c[0], y0, c[2]), (c[0], y1, c[2]), 0.24, 0.03, n, graine + 81 + s, dehors=tuple(nn), couche="poutre", bouts=(bout != "courant", False), dos=n == 0)
    else:
        k = max(1, round((y1 - y0) / 0.38)) if n == 0 else 1
        for i in range(k):
            a, b = y0 + (y1 - y0) * i / k, y0 + (y1 - y0) * (i + 1) / k
            g.tube(F, [(xf, a, zf - 0.028), (xf, b + (0.03 if n == 0 else 0), zf - 0.045 if n == 0 else zf - 0.028)], [0.125, 0.11] if n == 0 else [0.12, 0.12], 8 if n == 0 else 5,
                   "tuiles" if couche == "tuiles" else "pierre_taille", graine=graine + i, bouts=(True, False), usure=0.2)


def toit(F, n, graine, travees, couche, bout):
    """Un tronçon de toit. `bout` : « courant », 1,5 m ; « avant », la rive qui déborde du pignon ; « plat », le bord
    d'un toit mitoyen. Le mur commence en x = 0 et finit en x = l ; y = 0 est le nu du pignon."""
    l = travees * TRAVEE
    y0, y1 = {"courant": (0.0, TRAVEE), "avant": (-RIVE, 0.0), "plat": (-0.07, 0.0)}[bout]
    V = Versant(l)
    for cote in (0, 1):
        T = Forme()
        if couche == "chaume":
            versant_chaume(T, l, y0, y1, n, graine + 50 * cote)
        else:
            versant_ecaille(T, l, couche, y0, y1, n, graine + 50 * cote)
        # La sous-face : les planches qu'on voit sous l'égout et sous la rive.
        fin = V.longueur if bout == "avant" else V.l1
        for a, b in ((0.02, V.l1), (V.l1, V.longueur)):
            if a < fin - 0.05:
                T.plaque([V.point(a, y1, -0.03), V.point(b, y1, -0.03), V.point(b, y0, -0.03), V.point(a, y0, -0.03)], "planches",
                         [(a, y1), (b, y1), (b, y0), (a, y0)], 0.25)
        if n < 2:
            # Les bouts de chevrons sous l'égout, et la planche qui les ferme.
            if bout == "courant":
                for k in range(3):
                    y = 0.25 + 0.5 * k
                    g.poutre(T, V.point(V.l1 - 0.12, y, -0.09), V.point(0.06, y, -0.09), 0.09, 0.11, n, graine + 7 * k + cote, dehors=(0.6, 0, -0.8), bouts=(False, True), dos=True)
            if couche != "chaume":
                a, b = V.point(0.012, y0, -0.03), V.point(0.012, y1, -0.03)
                g.planche(T, a, b, 0.05, 0.03, n, graine + 91 + cote, dehors=(-0.8, 0, -0.6), couche="poutre", bouts=(False, False))
        if bout != "courant":
            if couche == "chaume":
                # La tranche du chaume, au bord du pignon.
                k = {0: 16, 1: 7, 2: 3}[n]
                ss = [V.longueur * (i / k) ** 1.25 for i in range(k + 1)]
                for a, b in zip(ss, ss[1:]):
                    T.plaque([V.point(a, y0, -0.03), V.point(b, y0, -0.03), V.point(b, y0, dessus_du_chaume(V, b, y0, n)), V.point(a, y0, dessus_du_chaume(V, a, y0, n))],
                             "chaume", ((a, 0), (b, 0), (b, 0.3), (a, 0.3)), 0.12, 0.3)
            largeur = 0.2 if bout == "avant" else 0.12
            for a, b in ((-0.02, V.l1 + 0.02), (V.l1 - 0.02, V.longueur + 0.02)):
                p, q = V.point(a, y0 + 0.012, -0.075), V.point(b, y0 + 0.012, -0.075)
                g.planche(T, p, q, largeur, 0.034, n, graine + 95 + cote + int(a), couche="poutre", bouts=(True, True))
        if bout == "avant" and n < 2:
            for s in (V.l1 * 0.72, V.l1 + V.l2 * 0.5):
                g.poutre(T, V.point(s, 0.1, -0.13), V.point(s, y0 + 0.05, -0.13), 0.15, 0.17, n, graine + int(s * 10), dehors=(0, 0, -1), bouts=(False, True), dos=True, biseau=0.02)
        F.ajouter(T, (l, 0, 0) if cote else (0, 0, 0), miroir=bool(cote))
    faite(F, n, graine, l, couche, y0, y1, bout)
    xf, zf = V.p[2][0], V.p[2][2]
    if bout == "avant" and n < 2:
        g.poutre(F, (xf, 0.1, zf - 0.25), (xf, y0 + 0.05, zf - 0.25), 0.16, 0.18, n, graine + 60, dehors=(0, 0, -1), bouts=(False, True), dos=True, biseau=0.02)


def pignon(F, n, graine, travees, style, rabattu=False):
    """Le triangle sous le toit. Son nu est celui de l'étage du dessous, sa base la sablière de cet étage. `rabattu` : il
    s'arrête sous une demi-croupe."""
    l = travees * TRAVEE
    pleine = lambda x: max(0.0, hauteur_du_toit(l, min(max(x, 0.0), l)) - 0.1)
    coupe = rabat(l) - 0.1 if rabattu else math.inf
    ligne = lambda x: min(coupe, pleine(x))
    H, xc, tirage = ligne(l / 2), l / 2, random.Random(graine)
    xk = RETOUR + (coupe + 0.1 - profil(l)[1][1]) / math.tan(PENTE) if rabattu else xc  # où les rampants finissent
    baie = None
    if l >= 5.9:
        baie = (xc - 0.32, xc + 0.32, H * 0.3, H * 0.3 + 0.82)
    elif style != "planches":
        baie = (xc - 0.24, xc + 0.24, H * 0.28, H * 0.28 + 0.6)
    couche = {"colombage": "enduit", "torchis": "torchis", "enduit": "enduit", "planches": "planches", "rempart": "rempart"}[style]
    if style == "planches" and n < 2:
        x, k = 0.0, 0
        while x < l - 1e-6:
            e = min(tirage.uniform(0.18, 0.3), l - x)
            if l - x - e < 0.1:
                e = l - x
            y, v = tirage.uniform(-0.03, -0.006), tirage.random()
            morceaux = [(x, x + e)] if not x < xc < x + e else [(x, xc), (xc, x + e)]
            du, dv = tirage.uniform(0, 3), tirage.uniform(0, 3)
            for xa, xb in morceaux:
                xa, xb = xa + (0.004 if xa == x else 0), xb - (0.004 if xb == x + e else 0)
                coins = [(xa, y, 0), (xb, y, 0), (xb, y, ligne(xb)), (xa, y, ligne(xa))]
                F.plaque(coins, "poutre", [(c[0] + du, c[2] + dv) for c in coins], v, 0.12)
                for c, cy0, cy1 in ((xa, 0.03, y), (xb, y, 0.03)):
                    cote = [(c, cy0, 0), (c, cy1, 0), (c, cy1, ligne(c)), (c, cy0, ligne(c))]
                    F.plaque(cote, "poutre", [(q[1] + du, q[2] + dv) for q in cote], v * 0.6, 0.5)
            x, k = x + e, k + 1
    pas = 0.24 if n == 0 else None
    xs = [RETOUR, xc, l - RETOUR, *((xk, l - xk) if rabattu else ())]
    g.surface(F, 0, l, 0, H, 0 if n == 0 else n, couche, 0.03 if style == "planches" else 0.0, trous=[baie] if baie and n < 2 else (), pas=pas or 1e9, bombe=0.012 if n == 0 else 0,
              graine=graine, haut=ligne, abscisses=(xk, l - xk) if rabattu else ()) if n == 0 else _triangle(F, l, ligne, couche, 0.03 if style == "planches" else 0.0, xs, baie if n < 2 else None)
    if style in ("colombage", "torchis"):
        bois(F, 0, 0.08, l, 0.08, 0.16, n, graine + 1, saillie=0.055, bouts=(False, False))
        for s in (0, 1):
            f = lambda x: l - x if s else x
            bois(F, f(0.02), ligne(0.02) - 0.03, f(RETOUR), ligne(RETOUR) - 0.05, 0.15, n, graine + 2 + s, saillie=0.045, bouts=(False, False))
            bois(F, f(RETOUR - 0.03), ligne(RETOUR) - 0.1, f(xk), H - 0.1, 0.15, n, graine + 4 + s, saillie=0.045, bouts=(False, False))
        ze = baie[3] + 0.17
        demi = (H - ze - 0.1) / math.tan(PENTE)
        if rabattu:
            bois(F, xk - 0.08, H - 0.07, l - xk + 0.08, H - 0.07, 0.15, n, graine + 8, saillie=0.05, bouts=(False, False))
            ze, demi = H - 0.1, 0.0
        if demi > 0.25:
            bois(F, xc - demi, ze, xc + demi, ze, 0.14, n, graine + 6, saillie=0.04, bouts=(False, False))
            bois(F, xc, ze + 0.05, xc, H - 0.15, 0.13, n, graine + 7, saillie=0.034, bouts=(False, False))
        for k in range(1, 2 * travees):
            x = k * TRAVEE / 2
            if style == "torchis" and k % 2:
                continue
            if abs(x - xc) < (baie[1] - xc) + 0.12:
                continue
            haut = min(ligne(x) - 0.12, ze - 0.05 if abs(x - xc) < demi else 99)
            if haut > 0.35:
                bois(F, x, 0.15, x, haut, 0.125, n, graine + 20 + k, saillie=0.032, bouts=(False, False))
        if style == "colombage" and l > 4.6:
            for s in (0, 1):
                f = lambda x: l - x if s else x
                a, b = xc - 0.45 - (baie[1] - xc), 0.75
                bois(F, f(b), 0.15, f(a), min(ligne(a) - 0.15, ze - 0.1), 0.125, n, graine + 60 + s, saillie=0.042, arc=0.05 if s else -0.05, bouts=(False, False))
    if baie:
        fenetre(F, *baie, n, graine + 100, cadre="pierre" if style in ("enduit", "rempart") else "bois", vantaux=2 if l >= 5.9 else 1,
                volets=None if style in ("enduit", "rempart") else (tirage.choice((0, 166)),) * (2 if l >= 5.9 else 1), vitree=tirage.random() < 0.6)
        if n < 2:
            for k, x in enumerate((baie[0] - 0.05, baie[1] + 0.05)):
                if style == "colombage":
                    bois(F, x, 0.15, x, baie[2] - 0.02, 0.11, n, graine + 80 + k, saillie=0.034, bouts=(False, False))


def _triangle(F, l, ligne, couche, y, xs, baie):
    """Le pignon vu de loin : quatre bandes sous la ligne du toit, percées d'une baie s'il y en a une."""
    bords = sorted({0.0, l, *xs, *((baie[0], baie[1]) if baie else ())})
    for a, b in zip(bords, bords[1:]):
        za, zb = ligne(a), ligne(b)
        morceaux = [(0.0, 0.0, za, zb)]
        if baie and a >= baie[0] - 1e-6 and b <= baie[1] + 1e-6:
            morceaux = [(0.0, 0.0, baie[2], baie[2]), (baie[3], baie[3], za, zb)]
        for ba, bb, ha, hb in morceaux:
            coins = [(a, y, ba), (b, y, bb), (b, y, hb), (a, y, ha)]
            coins = [c for i, c in enumerate(coins) if abs(c[0] - coins[i - 1][0]) + abs(c[2] - coins[i - 1][2]) > 1e-5]
            if len(coins) >= 3:
                F.plaque(coins, couche, [(c[0], c[2]) for c in coins], 0.5)


def cheminee(F, n, graine, matiere="pierre"):
    """Une souche de cheminée : elle descend sous le toit, porte un chaperon et sa mitre. z = 0 est son sommet."""
    a, b = 0.42, 0.32
    if n == 2:
        g.bloc(F, -a, a, -b, b, -3.4, 0, 2, graine, couche="moellons" if matiere == "pierre" else "enduit", faces="agdhf")
        return
    couche = "moellons" if matiere == "pierre" else "enduit"
    for dx, dy, l, angle in ((-a, -b, 2 * a, 0), (a, -b, 2 * b, 1), (a, b, 2 * a, 2), (-a, b, 2 * b, 3)):
        M = Forme()
        g.surface(M, 0, l, -3.4, -0.1, n, couche, 0, pas=0.09 if couche == "moellons" else 0.3, relief_m=0.03 if couche == "moellons" else 0,
                  metres=metres(couche), bombe=0.012 if couche == "enduit" else 0, graine=graine, decalage=angle * 0.7)
        F.ajouter(M.tourner(angle * math.pi / 2, "z"), (dx, dy, 0))
    g.bloc(F, -a - 0.07, a + 0.07, -b - 0.07, b + 0.07, -0.62, -0.52, n, graine + 1, faces="agdhbf")
    g.bloc(F, -a - 0.09, a + 0.09, -b - 0.09, b + 0.09, -0.12, 0.0, n, graine + 2, faces="agdhbf")
    for k, (x, y) in enumerate(((-a + 0.05, -b + 0.05), (a - 0.05, -b + 0.05), (-a + 0.05, b - 0.05), (a - 0.05, b - 0.05))):
        g.bloc(F, x - 0.06, x + 0.06, y - 0.06, y + 0.06, 0, 0.24, n, graine + 3 + k, faces="agdf", biseau=0.01)
    g.bloc(F, -a - 0.03, a + 0.03, -b - 0.03, b + 0.03, 0.24, 0.31, n, graine + 9, faces="agdhbf")


def lucarne(F, n, graine, couche):
    """Une lucarne à pignon d'une travée. Son seuil est posé sur le toit ; z = 0, y = 0 est le bas de sa face avant."""
    l, h = 1.24, 1.12
    x0 = -l / 2
    couvre = 0.3 if couche == "chaume" else 0.03
    fond = (h + 1.0) / math.tan(PENTE) + 0.2
    pente = math.radians(48)
    zf = h + l / 2 * math.tan(pente)
    for coins in ([(x0, 0, 0), (x0, 0, h), (x0, h / math.tan(PENTE) + 0.1, h)], [(-x0, 0, 0), (-x0, h / math.tan(PENTE) + 0.1, h), (-x0, 0, h)]):
        F.plaque(coins, "enduit" if couche != "chaume" else "torchis", [(c[1], c[2]) for c in coins], 0.5)
    coins = [(x0, 0, 0), (-x0, 0, 0), (-x0, 0, h), (0, 0, zf), (x0, 0, h)]
    F.plaque(coins, "enduit" if couche != "chaume" else "torchis", [(c[0], c[2]) for c in coins], 0.5)
    fenetre(F, -0.3, 0.3, 0.2, 0.98, n, graine + 5, vantaux=1 + (couche == "ardoise"), fond=0.0, volets=None)
    for k, x in enumerate((x0 + 0.06, -x0 - 0.06)):
        bois(F, x, 0, x, h, 0.12, n, graine + 10 + k, saillie=0.05)
    bois(F, x0, h + 0.03, -x0, h + 0.03, 0.12, n, graine + 13, saillie=0.055)
    d = 0.24
    for s in (-1, 1):
        T = Forme()
        a, b = v3(-l / 2 - d, 0, h - d * math.tan(pente)), v3(0, 0, zf)
        long = float(((b - a) @ (b - a)) ** 0.5)
        t, nn = (b - a) / long, None
        nn = v3(-t[2], 0, t[0])
        y0, y1 = -0.24, fond
        if couche == "chaume" or n == 2:
            q = [a + nn * couvre, b + nn * couvre]
            T.plaque([q[0] + (0, y0, 0), q[1] + (0, y0, 0), q[1] + (0, y1, 0), q[0] + (0, y1, 0)], couche, [(y0, 0), (y0, long), (y1, long), (y1, 0)], 0.5)
            T.plaque([a + (0, y0, 0), q[0] + (0, y0, 0), q[0] + (0, y1, 0), a + (0, y1, 0)], couche, [(y0, 0), (y0, 0.3), (y1, 0.3), (y1, 0)], 0.1)
            T.plaque([a + (0, y0, 0), b + (0, y0, 0), q[1] + (0, y0, 0), q[0] + (0, y0, 0)], couche, [(0, 0), (long, 0), (long, 0.3), (0, 0.3)], 0.1)
        else:
            suite, dv = rangs(couche, long)
            for i in range(len(suite) - 1):
                sa, sb = suite[i], suite[i + 1]
                p, q = a + t * sa + nn * 0.02, a + t * sb
                T.plaque([p + (0, y0, 0), q + (0, y0, 0), q + (0, y1, 0), p + (0, y1, 0)], couche, [(y0, sa + dv), (y0, sb + dv), (y1, sb + dv), (y1, sa + dv)], 0.5)
                T.plaque([p - nn * 0.022 + (0, y0, 0), p + (0, y0, 0), p + (0, y1, 0), p - nn * 0.022 + (0, y1, 0)], couche, [(y0, 0), (y0, 0.02), (y1, 0.02), (y1, 0)], 0.1)
        if n < 2:
            g.planche(T, a - nn * 0.05 + (0, y0 + 0.01, 0), b - nn * 0.05 + (0, y0 + 0.01, 0), 0.12, 0.03, n, graine + 30 + s, couche="poutre")
        F.ajouter(T, (0, 0, 0), miroir=s > 0)


# ---------- Les abords ----------

def perron(F, n, graine, marches):
    """Des marches de pierre devant un seuil ; z = 0 est le seuil. Chaque marche est pleine : elle descend jusque sous le
    sol et court jusqu'au mur, sous celle d'au-dessus."""
    tirage = random.Random(graine)
    for k in range(marches):
        z, y, demi = -0.17 * (k + 1), -0.2 - 0.31 * (k + 1), 0.7 + 0.07 * k
        coupes = [-demi, demi] if n == 2 else [-demi, tirage.uniform(-0.28, 0.1) + 0.2 * (k % 2), demi]
        for i, (xa, xb) in enumerate(zip(coupes, coupes[1:])):
            g.bloc(F, xa + 0.003, xb - 0.003, y + tirage.uniform(-0.012, 0.012), 0.02, -0.17 * marches - 0.6, z + tirage.uniform(-0.008, 0.004), n, graine + 10 * k + i,
                   faces="agdh", biseau=0.026, jeu=0.01)


def auvent(F, n, graine, couche="bardeaux"):
    """Un petit toit au-dessus d'une porte, sur deux aisseliers. z = 0 est sa ligne haute, contre le mur."""
    l, d, pente = 1.5, 0.95, math.radians(33)
    long = d / math.cos(pente)
    suite, dv = rangs(couche, long)
    t, nn = v3(0, math.cos(pente), math.sin(pente)), v3(0, -math.sin(pente), math.cos(pente))
    a = v3(0, -d, -d * math.tan(pente))
    tirage = random.Random(graine)
    for i in range(len(suite) - 1):
        x = -l / 2
        while x < l / 2 - 1e-6:
            pas = l if n else tirage.uniform(0.11, 0.24)
            fin = l / 2 if l / 2 - x - pas < 0.07 else x + pas
            leve = 0.024 * (1 if n else tirage.uniform(0.7, 1.5))
            p, q, v = a + t * suite[i] + nn * leve, a + t * min(suite[i + 1] + 0.01, long), tirage.random()
            T = [p + (x, 0, 0), p + (fin, 0, 0), q + (fin, 0, 0), q + (x, 0, 0)]
            F.plaque(T, couche, [(x, suite[i] + dv), (fin, suite[i] + dv), (fin, suite[i + 1] + dv), (x, suite[i + 1] + dv)], v)
            F.plaque([p - nn * 0.03 + (x, 0, 0), p - nn * 0.03 + (fin, 0, 0), p + (fin, 0, 0), p + (x, 0, 0)], couche, [(x, 0), (fin, 0), (fin, 0.02), (x, 0.02)], v * 0.4)
            x = fin
    b = v3(0, 0, 0)
    F.plaque([a - nn * 0.03 + (l / 2, 0, 0), a - nn * 0.03 + (-l / 2, 0, 0), b - nn * 0.03 + (-l / 2, 0, 0), b - nn * 0.03 + (l / 2, 0, 0)], "planches", [(0, 0), (1.5, 0), (1.5, 1), (0, 1)], 0.3)
    if n < 2:
        for k, x in enumerate((-l / 2 + 0.12, l / 2 - 0.12)):
            g.poutre(F, (x, 0.0, -0.06), (x, -d + 0.06, -d * math.tan(pente) - 0.02), 0.08, 0.09, n, graine + 3 + k, dehors=(0, -0.5, -0.8), dos=True)
            g.poutre(F, (x, -0.02, -1.0), (x, -d * 0.62, -d * 0.62 * math.tan(pente) - 0.05), 0.08, 0.08, n, graine + 6 + k, dehors=(0, -1, -1), dos=True)
        g.poutre(F, (-l / 2, -d + 0.03, -d * math.tan(pente) - 0.04), (l / 2, -d + 0.03, -d * math.tan(pente) - 0.04), 0.08, 0.06, n, graine + 9, dos=True)


def puits(F, n, graine):
    """Le puits de la place : margelle ronde de trois assises, deux poteaux, un treuil et son petit toit."""
    tirage, r0, r1 = random.Random(graine), 0.62, 0.92
    if n == 2:
        g.tube(F, [(0, 0, -0.4), (0, 0, 0.86)], [r1, r1], 8, "moellons", bouts=(False, True))
    else:
        for assise in range(4):
            k, z0 = 11, -0.3 + 0.29 * assise
            for i in range(k):
                a = 2 * math.pi * (i + 0.5 * (assise % 2)) / k + 0.006
                b = a + 2 * math.pi / k - 0.012
                e = 0.05 if assise == 3 else 0.0
                R = r1 + e + tirage.uniform(-0.015, 0.02)
                coins = {}
                for ii, t in ((0, a), (1, b)):
                    for j, rayon in ((0, R), (1, r0 - e * 0.4)):
                        for q, z in ((0, z0 + 0.003), (1, z0 + (0.2 if assise == 3 else 0.29) - 0.003)):
                            coins[ii, j, q] = (rayon * math.cos(t), rayon * math.sin(t), z)
                g.pierre(F, coins, n, graine + 40 * assise + i, faces="agdhf" if n == 0 else "ahf", biseau=0.022, jeu=0.01)
        g.tube(F, [(0, 0, 0.5), (0, 0, 0.3)], [r0 * 0.99, r0 * 0.99], 12, "fer", bouts=(True, False))
    for s in (-1, 1):
        g.poutre(F, (s * 0.99, 0, -0.35), (s * 0.99, 0, 2.3), 0.17, 0.17, n, graine + 5 + s, dos=True, biseau=0.02)
        if n < 2:
            g.poutre(F, (s * 0.99, 0, 1.62), (s * 0.5, 0, 2.24), 0.09, 0.09, n, graine + 8 + s, dos=True)
    g.poutre(F, (-1.25, 0, 2.3), (1.25, 0, 2.3), 0.16, 0.16, n, graine + 11, dos=True)
    if n < 2:
        g.tube(F, [(-0.93, 0, 1.42), (0.93, 0, 1.42)], [0.085, 0.085], 9 if n == 0 else 6, "poutre", graine=2)
        g.tube(F, [(-0.17, 0, 1.42), (0.17, 0, 1.42)], [0.108, 0.108], 9 if n == 0 else 6, "toile", graine=5, variation=0.2)
        g.tube(F, [(0.93, 0, 1.42), (1.2, 0, 1.42), (1.22, 0.0, 1.14), (1.42, 0, 1.12)], [0.016] * 4, 5, "fer")
        g.tube(F, [(0.02, -0.1, 1.4), (0.02, -0.1, 1.03)], [0.013, 0.013], 5, "toile", variation=0.2)
        seau(F, (0.02, -0.1, 0.72), n, graine + 20)
    # Le toit : deux versants de bardeaux.
    pente, demi, lg = math.radians(45), 0.86, 1.42
    long = demi / math.cos(pente)
    suite, dv = rangs("bardeaux", long)
    for cote in (0, 1):
        T = Forme()
        t, nn = v3(0, math.cos(pente), math.sin(pente)), v3(0, -math.sin(pente), math.cos(pente))
        a = v3(0, -demi, 2.42)
        for i in range(len(suite) - 1 if n < 2 else 1):
            sa, sb = (suite[i], suite[i + 1]) if n < 2 else (0, long)
            x = -lg
            while x < lg - 1e-6:
                pas = 2 * lg if n else tirage.uniform(0.11, 0.24)
                fin = lg if lg - x - pas < 0.07 else x + pas
                leve = 0.024 * (1 if n else tirage.uniform(0.7, 1.6))
                p, q, v = a + t * (sa + (0 if n else tirage.uniform(-0.01, 0.01))) + nn * leve, a + t * min(sb + 0.01, long), tirage.random()
                T.plaque([p + (x, 0, 0), p + (fin, 0, 0), q + (fin, 0, 0), q + (x, 0, 0)], "bardeaux", [(x, sa + dv), (fin, sa + dv), (fin, sb + dv), (x, sb + dv)], v)
                T.plaque([p - nn * 0.03 + (x, 0, 0), p - nn * 0.03 + (fin, 0, 0), p + (fin, 0, 0), p + (x, 0, 0)], "bardeaux", [(x, 0), (fin, 0), (fin, 0.02), (x, 0.02)], v * 0.4)
                x = fin
        q = a + t * long
        T.plaque([a - nn * 0.02 + (lg, 0, 0), a - nn * 0.02 + (-lg, 0, 0), q - nn * 0.02 + (-lg, 0, 0), q - nn * 0.02 + (lg, 0, 0)], "planches", [(0, 0), (2.8, 0), (2.8, 1.2), (0, 1.2)], 0.3)
        if n < 2:
            for k, x in enumerate((-lg + 0.03, -0.45, 0.45, lg - 0.03)):
                g.poutre(T, a - nn * 0.05 + (x, 0, 0), q - nn * 0.05 + (x, 0, 0), 0.07, 0.08, n, graine + 31 + k, dehors=tuple(-nn), dos=True)
        F.ajouter(T.tourner(math.pi * cote, "z"))


def seau(F, ou, n, graine):
    """Un seau de douelles cerclé de fer ; `ou` est le centre de son fond."""
    o, k = v3(*ou), 12 if n == 0 else 8
    g.tube(F, [o, o + v3(0, 0, 0.3)], [0.125, 0.155], k, "poutre", graine=graine, bouts=(True, False), tour_uv=0.9)
    g.tube(F, [o + v3(0, 0, 0.3), o + v3(0, 0, 0.05)], [0.14, 0.115], k, "poutre", graine=graine + 1, bouts=(False, True), tour_uv=0.9, variation=0.1, dedans=True)
    for z, r in ((0.06, 0.134), (0.23, 0.151)):
        g.tube(F, [o + v3(0, 0, z), o + v3(0, 0, z + 0.028)], [r, r + 0.002], k, "fer", bouts=(False, False))
    if n == 0:
        g.tube(F, [o + v3(math.cos(t) * 0.155, 0, 0.29 + math.sin(t) * 0.17) for t in [i * math.pi / 8 for i in range(9)]], [0.008] * 9, 5, "fer", bouts=(False, False))


def tonneau(F, n, graine):
    """Un tonneau debout, ventru, quatre cercles de fer."""
    h, k = 0.92, 16 if n == 0 else 10 if n == 1 else 7
    q = [0, 0.12, 0.3, 0.5, 0.7, 0.88, 1] if n == 0 else [0, 0.5, 1]
    ray = lambda t: 0.285 + 0.075 * math.sin(math.pi * t)
    g.tube(F, [(0, 0, h * t) for t in q], [ray(t) for t in q], k, "poutre", graine=graine, bouts=(False, False), tour_uv=2.2)
    F.plaque([(ray(0.95) * 0.94 * math.cos(2 * math.pi * i / k), ray(0.95) * 0.94 * math.sin(2 * math.pi * i / k), h * 0.955) for i in range(k)], "planches",
             [(0.28 * math.cos(2 * math.pi * i / k), 0.28 * math.sin(2 * math.pi * i / k)) for i in range(k)], 0.4)
    if n < 2:
        for t in (0.03, 0.22, 0.72, 0.91):
            g.tube(F, [(0, 0, h * t), (0, 0, h * t + 0.045)], [ray(t) + 0.006, ray(t + 0.05) + 0.006], k, "fer", bouts=(False, False))


def caisse(F, n, graine, l=0.8, p=0.55, h=0.5):
    """Une caisse de planches, ses montants aux angles."""
    if n == 2:
        g.bloc(F, -l / 2, l / 2, -p / 2, p / 2, 0, h, 2, graine, couche="planches", faces="agdhf")
        return
    tirage = random.Random(graine)
    for z in range(3):
        a = h * (z + 0.5) / 3
        for y, s in ((-p / 2, -1), (p / 2, 1)):
            g.planche(F, (-l / 2, y, a), (l / 2, y, a), h / 3 - 0.008, 0.022, n, graine * 7 + z + s, dehors=(0, s, 0), couche="poutre")
        for x, s in ((-l / 2, -1), (l / 2, 1)):
            g.planche(F, (x, -p / 2, a), (x, p / 2, a), h / 3 - 0.008, 0.022, n, graine * 8 + z + s, dehors=(s, 0, 0), couche="poutre")
    for i in range(4):
        y = -p / 2 + p * (i + 0.5) / 4
        g.planche(F, (-l / 2 - 0.012, y, h + 0.006), (l / 2 + 0.012, y, h + 0.006 + tirage.uniform(-0.004, 0.004)), p / 4 - 0.006, 0.022, n, graine * 9 + i, dehors=(0, 0, 1), couche="poutre")
    for x in (-l / 2 + 0.035, l / 2 - 0.035):
        for y, s in ((-p / 2 - 0.018, -1), (p / 2 + 0.018, 1)):
            g.planche(F, (x, y, 0), (x, y, h), 0.065, 0.02, n, graine + int(x * 9 + y * 5), dehors=(0, s, 0), couche="poutre")


def _buche(F, x, z, r, y0, y1, n, graine):
    """Une bûche couchée, bout vers la rue : ronde, fendue en deux ou en quartier."""
    tirage = random.Random(graine)
    part = tirage.choice((1.0, 1.0, 0.5, 0.5, 0.25))
    cotes = max(4, round((11 if n == 0 else 7) * (0.35 + 0.65 * part)))
    tour, dep = 2 * math.pi * part, tirage.uniform(0, 6.28) if part == 1 else tirage.choice((0.2, 1.7, 3.3, 4.9)) + tirage.uniform(-0.3, 0.3)
    r *= {1.0: 1.0, 0.5: 1.22, 0.25: 1.5}[part]
    bord = [(r * tirage.uniform(0.93, 1.05) * math.cos(dep + tour * i / cotes), r * tirage.uniform(0.93, 1.05) * math.sin(dep + tour * i / cotes)) for i in range(cotes + (part < 1))]
    if part < 1:
        bord.append((0.0, 0.0))
    cx, cz = (sum(p[k] for p in bord) / len(bord) for k in (0, 1))
    bord = [(p - cx, q - cz) for p, q in bord]
    v, du, dv = tirage.random(), tirage.uniform(0, 3), tirage.uniform(0, 3)
    avant, fond = [F.sommet((x + p, y0, z + q)) for p, q in bord], [F.sommet((x + p, y1, z + q)) for p, q in bord]
    s = 0.0
    for i in range(len(bord)):
        j = (i + 1) % len(bord)
        l = math.dist(bord[i], bord[j])
        fendu = part < 1 and i >= cotes
        F.face((avant[j], avant[i], fond[i], fond[j]), "bois_clair" if fendu else "rondins", ((s + l + du, dv), (s + du, dv), (s + du, dv + y1 - y0), (s + l + du, dv + y1 - y0)),
               v * (0.5 if fendu else 0.7), 0.1, not fendu)
        s += l
    F.plaque([(x + p, y0, z + q) for p, q in bord], "bois_clair", [(du + q, dv + p * 0.3) for p, q in bord], v * 0.55, 0.0)


def buches(F, n, graine, l=1.7, rangs_=6, long=0.42):
    """Un tas de bûches fendues contre un mur, bouts vers la rue, tenu par deux piquets."""
    tirage = random.Random(graine)
    if n == 2:
        g.bloc(F, -l / 2, l / 2, -long, 0, 0, rangs_ * 0.13, 2, graine, couche="rondins", faces="agdh")
        return
    for k in range(rangs_):
        x = -l / 2 + 0.07 * (k % 2)
        while x < l / 2 - 0.05:
            d = tirage.uniform(0.056, 0.084)
            _buche(F, x + d, 0.07 + k * 0.126 + tirage.uniform(-0.012, 0.012), d, -long + tirage.uniform(-0.035, 0.03), 0.0, n, int(x * 1000) + k * 77 + graine)
            x += d * 1.92
    for x in (-l / 2 - 0.04, l / 2 + 0.05):
        g.poutre(F, (x, -long * 0.5, -0.2), (x + tirage.uniform(-0.02, 0.02), -long * 0.5, rangs_ * 0.135 + 0.12), 0.07, 0.07, n, graine + int(x * 10), dos=True)


def banc(F, n, graine):
    """Un banc de bois : une demi-bille sur quatre pieds."""
    g.poutre(F, (-0.75, 0, 0.44), (0.75, 0, 0.44), 0.3, 0.085, n, graine, dehors=(0, 0, 1), dos=True, biseau=0.02)
    if n < 2:
        for k, (x, y) in enumerate(((-0.55, -0.1), (0.55, -0.1), (-0.55, 0.1), (0.55, 0.1))):
            g.poutre(F, (x * 1.06, y * 1.35, -0.1), (x, y, 0.42), 0.062, 0.062, n, graine + 1 + k, dos=True)


def enseigne(F, n, graine):
    """Une enseigne de bois pendue à sa potence de fer, en saillie sur la rue. (0, 0, 0) est l'attache au mur."""
    k = 6 if n == 0 else 4
    g.tube(F, [(0, 0.02, 0), (0, -0.95, 0.02)], [0.016, 0.013], k, "fer")
    if n < 2:
        g.tube(F, [(0, 0.02, -0.42), (0, -0.16, -0.24), (0, -0.4, -0.07), (0, -0.62, 0.0)], [0.012] * 4, k, "fer")
        for y in (-0.34, -0.8):
            g.tube(F, [(0, y, 0.0), (0, y, -0.12)], [0.006, 0.006], 4, "fer", bouts=(False, False))
    for i in range(3 if n < 2 else 1):
        larg = 0.6 / (3 if n < 2 else 1)
        y = -0.27 - larg * (i + 0.5)
        g.planche(F, (0, y, -0.58), (0, y, -0.12), larg - 0.004, 0.028, n, graine + i, dehors=(1, 0, 0), couche="poutre", dos=True, variation=0.6)
    if n == 0:
        g.poutre(F, (0, -0.27, -0.12), (0, -0.87, -0.12), 0.04, 0.045, 0, graine + 8, dehors=(1, 0, 0), dos=True)


def lanterne(F, n, graine):
    """Une lanterne de fer et de corne sur sa console. (0, 0, 0) est l'attache au mur."""
    g.tube(F, [(0, 0.02, 0), (0, -0.36, 0.05)], [0.013, 0.011], 5, "fer")
    c = v3(0, -0.34, -0.17)
    F.interieur = 1.0
    g.bloc(F, c[0] - 0.062, c[0] + 0.062, c[1] - 0.062, c[1] + 0.062, c[2] - 0.11, c[2] + 0.1, 1, graine, couche="verre", faces="agdf")
    F.interieur = 0.0
    g.bloc(F, c[0] - 0.08, c[0] + 0.08, c[1] - 0.08, c[1] + 0.08, c[2] - 0.13, c[2] - 0.108, n, graine, couche="fer", faces="agdhbf", biseau=0.004, jeu=0)
    if n < 2:
        g.tube(F, [c + v3(0, 0, 0.1), c + v3(0, 0, 0.2)], [0.105, 0.02], 4, "fer", lisse=False)
        for x in (-0.066, 0.066):
            for y in (-0.066, 0.066):
                g.tube(F, [c + v3(x, y, -0.11), c + v3(x, y, 0.11)], [0.008, 0.008], 4, "fer", bouts=(False, False))


def roue(F, centre, r, n, graine, rayons=10):
    """Une roue de bois cerclée, d'axe x."""
    c, k = v3(*centre), 20 if n == 0 else 12 if n == 1 else 8
    cercle = lambda rayon, i: c + v3(0, math.cos(2 * math.pi * i / k) * rayon, math.sin(2 * math.pi * i / k) * rayon)
    for rayon, e, couche, l in ((r - 0.045, 0.08, "poutre", 0.09), (r, 0.018, "fer", 0.075)):
        for i in range(k):
            a, b = cercle(rayon, i), cercle(rayon, i + 1)
            g.poutre(F, a, b, l, e, max(n, 1), graine + i, dehors=tuple((a + b) / 2 - c), couche=couche, dos=True, bouts=(False, False), variation=0.4)
    g.tube(F, [c + v3(-0.15, 0, 0), c + v3(0.15, 0, 0)], [0.085, 0.085], 8, "poutre", graine=graine)
    if n < 2:
        for i in range(rayons):
            t = 2 * math.pi * i / rayons
            d = v3(0, math.cos(t), math.sin(t))
            g.poutre(F, c + d * 0.07, c + d * (r - 0.08), 0.045, 0.035, 1, graine + 50 + i, dehors=(1, 0, 0), dos=True, bouts=(False, False), variation=0.45)


def charrette(F, n, graine):
    """Une charrette à deux roues, dételée, ridelles à claire-voie."""
    caisse_de_charrette(F, n, graine)
    deteler(F)


def deteler(F):
    """Sans bête, la charrette bascule autour de son essieu jusqu'à ce que ses brancards touchent le sol."""
    F.tourner(math.asin(0.2375), "x", (0, 0.1, 0.62))


def caisse_de_charrette(F, n, graine, roulante=False):
    """Les roues, la caisse et les brancards, à plat comme sur la route. `roulante` : la caisse seule, celle dont les roues
    tournent (`attelages.py`)."""
    zb, l, demi = 0.82, 2.3, 0.62
    for k in range(5 if n < 2 else 1):
        larg = 2 * demi / (5 if n < 2 else 1)
        x = -demi + larg * (k + 0.5)
        g.planche(F, (x, -l / 2, zb), (x, l / 2, zb), larg - 0.01, 0.035, n, graine + k, dehors=(0, 0, 1), couche="poutre", dos=True)
    for s in (-1, 1):
        if not roulante:
            g.poutre(F, (s * (demi - 0.08), l / 2 + 0.05, zb - 0.07), (s * (demi - 0.14), -l / 2 - 1.5, zb - 0.12), 0.09, 0.09, n, graine + 11 + s, dehors=(0, 0, 1), dos=True, biseau=0.02)
        for z in ((0.2, 0.42, 0.62) if n < 2 else (0.42,)):
            g.planche(F, (s * (demi + 0.02 + z * 0.12), -l / 2, zb + z), (s * (demi + 0.02 + z * 0.12), l / 2, zb + z), 0.1, 0.028, n, graine + 20 + s + int(z * 20), dehors=(s, 0, 0), couche="poutre", dos=True)
        if n < 2:
            for k in range(4):
                y = -l / 2 + 0.12 + k * (l - 0.24) / 3
                g.poutre(F, (s * demi, y, zb), (s * (demi + 0.09), y, zb + 0.74), 0.055, 0.045, n, graine + 30 + k + s, dehors=(s, 0, 0), dos=True)
        if not roulante:
            roue(F, (s * (demi + 0.24), 0.1, 0.62), 0.62, n, graine + 60 + s)
    g.poutre(F, (-demi - 0.3, 0.1, 0.62), (demi + 0.3, 0.1, 0.62), 0.09, 0.09, n, graine + 5, dehors=(0, 0, 1), dos=True)


def sac(F, n, graine):
    """Un sac de grain debout : ventre affaissé, plis qui montent vers le lien, col ouvert au-dessus."""
    tirage = random.Random(graine)
    k = {0: 20, 1: 9, 2: 5}[n]
    z = [0, 0.03, 0.1, 0.2, 0.32, 0.43, 0.52, 0.575, 0.6, 0.64, 0.7] if n == 0 else [0, 0.1, 0.32, 0.52, 0.6, 0.7] if n == 1 else [0, 0.3, 0.7]
    r = [0.2, 0.245, 0.268, 0.268, 0.25, 0.215, 0.15, 0.075, 0.052, 0.075, 0.115] if n == 0 else [0.2, 0.268, 0.25, 0.15, 0.052, 0.11] if n == 1 else [0.24, 0.25, 0.07]
    dx, dy = tirage.uniform(-0.07, 0.07), tirage.uniform(-0.07, 0.07)
    g.tube(F, [(dx * (q / 0.7) ** 2, dy * (q / 0.7) ** 2, q) for q in z], r, k, "toile", graine=graine, bouts=(False, True), usure=0.0)
    if n == 0:
        a, b, c = tirage.uniform(0, 6), tirage.uniform(0, 6), tirage.uniform(0, 6)
        for i in range(len(z) * k):
            p, h = F.points[i], z[i // k]
            t = math.atan2(p[1], p[0])
            haut = min(1.0, max(0.0, (h - 0.25) / 0.3))
            pli = 0.05 * math.sin(2 * t + a) + 0.035 * math.sin(3 * t + b + h * 5) + haut * 0.11 * math.sin(7 * t + c) + (1 - haut) * 0.02 * math.sin(5 * t + h * 21)
            F.points[i] = p * (1 + pli, 1 + pli, 1) + (0, 0, 0.012 * math.sin(3 * t + a) * (h > 0.05))


# ---------- Le catalogue ----------

PIECES: dict[str, tuple] = {}


def _inscrire(nom, famille, largeur, fonction, /, **options):
    if nom in PIECES:
        raise ValueError(f"pièce inscrite deux fois : {nom}")
    PIECES[nom] = (fonction, famille, largeur, options)


for _h, _e in ((RDC, "rdc"), (ETAGE, "etage")):
    for _m in ("grille", "croix", "decharge", "fourche"):
        _inscrire(f"{_e}_colombage_{_m}", "facades", 1, colombage, h=_h, motif=_m)
    for _k in range(3):
        _inscrire(f"{_e}_colombage_fenetre_{_k}", "facades", 1, colombage, h=_h, motif="fenetre")
        _inscrire(f"{_e}_colombage_fenetre_double_{_k}", "facades", 1, colombage, h=_h, motif="fenetre_double")
    for _p in (0, 1):
        for _c in ("moellons", "pierre_enduite"):
            _inscrire(f"{_e}_{_c}_plein_{_p}", "facades", 1, maconnerie, couche=_c, h=_h, pair=_p)
            _inscrire(f"{_e}_{_c}_fenetre_{_p}", "facades", 1, maconnerie, couche=_c, h=_h, motif="fenetre", pair=_p)
        _inscrire(f"{_e}_pierre_enduite_meneaux_{_p}", "facades", 1, maconnerie, couche="pierre_enduite", h=_h, motif="meneaux", pair=_p)
    _inscrire(f"{_e}_enduit_plein", "facades", 1, maconnerie, couche="enduit", h=_h)
    _inscrire(f"{_e}_enduit_fenetre", "facades", 1, maconnerie, couche="enduit", h=_h, motif="fenetre")
    _inscrire(f"{_e}_enduit_meneaux", "facades", 1, maconnerie, couche="enduit", h=_h, motif="meneaux")
    for _k in range(2):
        _inscrire(f"{_e}_planches_plein_{_k}", "facades", 1, paroi_de_planches, h=_h)
        _inscrire(f"{_e}_planches_fenetre_{_k}", "facades", 1, paroi_de_planches, h=_h, ouverture=("fenetre", 0.5, 1.02, 1.2, 1.8))
        _inscrire(f"{_e}_torchis_plein_{_k}", "facades", 1, torchis, h=_h)
        _inscrire(f"{_e}_torchis_fenetre_{_k}", "facades", 1, torchis, h=_h, motif="fenetre")
    _inscrire(f"{_e}_poteau", "facades", 0, poteau, h=_h)
    _inscrire(f"{_e}_poteau_cornier", "facades", 0, poteau_cornier, h=_h)
    _inscrire(f"{_e}_chaine_d_angle", "facades", 0, chaine_d_angle, h=_h)
for _p in (0, 1):
    for _c in ("moellons", "pierre_enduite"):
        _inscrire(f"rdc_{_c}_porte_{_p}", "facades", 1, maconnerie, couche=_c, motif="porte", pair=_p)
        _inscrire(f"rdc_{_c}_soupirail_{_p}", "facades", 1, maconnerie, couche=_c, motif="soupirail", pair=_p)
    _inscrire(f"soubassement_{_p}", "facades", 1, soubassement, pair=_p)
_inscrire("rdc_enduit_porte", "facades", 1, maconnerie, couche="enduit", motif="porte")
for _k in range(2):
    _inscrire(f"rdc_colombage_porte_{_k}", "facades", 1, colombage_porte)
_inscrire("rdc_planches_porte", "facades", 1, paroi_de_planches, ouverture=("porte", 0.3, 1.22, 0.0, 1.95))
_inscrire("rdc_torchis_porte", "facades", 1, torchis, motif="porte")
for _c in ("moellons", "pierre_enduite", "enduit", "torchis"):
    _inscrire(f"rdc_{_c}_echoppe", "facades", 2, echoppe, matiere=_c)
    if _c not in ("enduit", "torchis"):
        _inscrire(f"rdc_{_c}_etable", "facades", 2, etable, matiere=_c)
_inscrire("rdc_planches_etable", "facades", 2, etable)
for _nom, _f in (("encorbellement", encorbellement), ("solives", solives), ("bandeau", bandeau)):
    _inscrire(_nom, "facades", 1, _f)
_inscrire("aisselier", "facades", 0, aisselier)

for _t in LARGEURS:
    for _s in ("colombage", "torchis", "planches", "enduit", "rempart"):
        _inscrire(f"pignon_{_s}_{_t}", "pignons", _t, pignon, travees=_t, style=_s)
    for _c in COUVERTURES:
        for _b in ("courant", "avant", "plat"):
            _inscrire(f"toit_{_c}_{_t}_{_b}", "toits", _t, toit, travees=_t, couche=_c, bout=_b)
for _c in COUVERTURES:
    _inscrire(f"lucarne_{_c}", "toits", 1, lucarne, couche=_c)
for _m in ("pierre", "enduit"):
    _inscrire(f"cheminee_{_m}", "toits", 0, cheminee, matiere=_m)

for _k in range(1, 6):
    _inscrire(f"perron_{_k}", "abords", 1, perron, marches=_k)
for _nom, _f in (("auvent", auvent), ("puits", puits), ("tonneau", tonneau), ("banc", banc), ("enseigne", enseigne), ("lanterne", lanterne),
                 ("charrette", charrette)):
    _inscrire(_nom, "abords", 0, _f)
for _k in range(2):
    _inscrire(f"caisse_{_k}", "abords", 0, caisse, l=(0.8, 0.56)[_k], p=(0.55, 0.5)[_k], h=(0.5, 0.42)[_k])
    _inscrire(f"buches_{_k}", "abords", 0, buches, l=(1.7, 1.1)[_k], rangs_=(7, 5)[_k])
    _inscrire(f"sac_{_k}", "abords", 0, sac)
_inscrire("seau", "abords", 0, lambda F, n, graine: seau(F, (0, 0, 0), n, graine))


# La forteresse et ce qui complète un quartier vivent dans leurs propres fichiers, et entrent au même catalogue.
import ateliers  # noqa: E402
import attelages  # noqa: E402
import betes  # noqa: E402
import chantier  # noqa: E402
import communs  # noqa: E402
import details  # noqa: E402
import feu  # noqa: E402
import forteresse  # noqa: E402
import jardins  # noqa: E402
import murets  # noqa: E402
import rues  # noqa: E402
import siege  # noqa: E402
import toitures  # noqa: E402

communs.inscrire(_inscrire)
chantier.inscrire(_inscrire)
details.inscrire(_inscrire)
forteresse.inscrire(_inscrire)
ateliers.inscrire(_inscrire)
feu.inscrire(_inscrire)
betes.inscrire(_inscrire)
jardins.inscrire(_inscrire)
murets.inscrire(_inscrire)
rues.inscrire(_inscrire)
toitures.inscrire(_inscrire)
attelages.inscrire(_inscrire)
siege.inscrire(_inscrire)


# Ce qu'une pièce a toujours autour d'elle : elle en reçoit l'ombre, cuite avec la sienne.
ENTOURAGES = {"belier_poutre": "belier_toit", **{f"fort_vantaux_{etat}": "fort_porte" for etat in ("ouverts", "clos", "brises")}}


def graine_de(nom: str) -> int:
    """La graine d'une pièce vient de son nom : la même pièce est toujours la même."""
    return sum(ord(c) * (k + 3) for k, c in enumerate(nom)) % 9973


def dessiner(nom: str, n: int) -> Forme:
    """La pièce au niveau de détail n."""
    fonction, _famille, _travees, options = PIECES[nom]
    F = Forme()
    fonction(F, n, graine_de(nom), **options)
    return F.nettoyer()
