"""Les bouts de toit qui ne sont pas un pignon droit, et les tourelles des maisons riches.

Une croupe descend jusqu'à l'égout et tient lieu de pignon ; une demi-croupe n'en rabat que la pointe. L'une et l'autre
couvrent le bout du toit et ses premières travées, `travees_du_bout` ; le reste vient de `kit.toit`. Même repère : le mur
commence en x = 0 et finit en x = l, y = 0 est le nu du pignon, le toit s'étend vers y > 0.
"""

from __future__ import annotations

import math
import random

import geometrie as g
import kit
from geometrie import Forme, v3

TRAVEE, RDC, ETAGE, PLANCHER, RIVE = kit.TRAVEE, kit.RDC, kit.ETAGE, kit.PLANCHER, kit.RIVE
AVANCEE = {3: 1.5, 4: 2.1, 5: 2.6, 6: 3.0}  # où commence le faîte derrière une croupe : elle est plus raide que les versants
TOURELLE = 7.2                              # la circonférence d'une tourelle


def travees_du_bout(genre: str, travees: int) -> int:
    return 1 if genre == "demi" or travees == 3 else 2


class Bout:
    """Où commence chaque versant derrière le pan qui le ferme, et ce pan. Les distances `s` suivent la pente depuis l'égout."""

    def __init__(self, l: float, genre: str):
        self.l, self.genre, self.versant = l, genre, kit.Versant(l)
        (xa, za), (xb, zb), (xc, zc) = kit.profil(l)
        self.coudes = []
        if genre == "croupe":
            self.q = AVANCEE[round(l / TRAVEE)] / xc
            ligne = [(xa * self.q, za), (xb * self.q, zb), (xc * self.q, zc)]
        else:
            self.bas, self.p = kit.rabat(l), math.tan(kit.RABAT)
            z0, y1 = self.bas - RIVE * self.p, (zc - self.bas) / self.p
            ligne = [(-RIVE, z0), (-RIVE + 0.4 * (y1 + RIVE), z0 + 0.4 * (zc - z0)), (y1, zc)]
            self.coudes = [self.a_hauteur(z) for z in (z0, self.bas)]
        self.debut = ligne[2][0]
        self.pan = kit.Versant(l, ligne)

    def a_hauteur(self, z: float) -> float:
        """La distance, le long d'un versant, du point à la hauteur z ; au-dessus du coyau."""
        return self.versant.l1 + (z - kit.profil(self.l)[1][1]) / math.sin(kit.PENTE)

    def y_du_versant(self, s: float) -> float:
        p = self.versant.p
        s = min(s, self.versant.longueur)
        if s < self.versant.l1:
            q = p[0] + (p[1] - p[0]) * (s / self.versant.l1)
        else:
            q = p[1] + (p[2] - p[1]) * ((s - self.versant.l1) / self.versant.l2)
        return float(q[0] * self.q) if self.genre == "croupe" else max(-RIVE, float(q[2] - self.bas) / self.p)

    def x_du_pan(self, s: float) -> float:
        """Le bord gauche du pan rabattu, à la distance s de son égout."""
        p = self.pan.p
        s = min(s, self.pan.longueur)
        if s < self.pan.l1:
            q = p[0] + (p[1] - p[0]) * (s / self.pan.l1)
        else:
            q = p[1] + (p[2] - p[1]) * ((s - self.pan.l1) / self.pan.l2)
        if self.genre == "croupe":
            return float(q[0] / self.q)
        (_xa, _za), (xb, zb), _faite = kit.profil(self.l)
        return xb + (float(q[2]) - zb) / math.tan(kit.PENTE)


def _ecailles(F, V, couche, ya, yb, n, graine, coupes=()):
    """Des rangs d'écailles entre deux bords qui changent avec la hauteur : une écaille du bord y est taillée."""
    tirage = random.Random(graine)
    suite, dv = kit.rangs(couche, V.longueur)
    ep = kit.EPAISSEURS[couche]
    if n == 2:
        ss = sorted({0.0, V.l1, V.longueur, *coupes})
        for a, b in zip(ss, ss[1:]):
            F.plaque([V.point(a, ya(a)), V.point(b, ya(b)), V.point(b, yb(b)), V.point(a, yb(a))], couche,
                     [(ya(a), a + dv), (ya(b), b + dv), (yb(b), b + dv), (yb(a), a + dv)], 0.5)
        return

    def borne(s, y):
        return min(max(y, ya(s)), yb(s))

    for k in range(len(suite) - 1):
        a, b = suite[k], suite[k + 1]
        haut = min(b + 0.012, V.longueur)
        y, bout = min(ya(a), ya(haut)), max(yb(a), yb(haut))
        while y < bout - 1e-6:
            pas = (bout - y) if n else tirage.uniform(*kit.LARGEURS_D_ECAILLE[couche])
            fin = bout if bout - y - pas < 0.07 else y + pas
            leve = ep * (1.0 if n else tirage.choice((0.75, 0.9, 1.0, 1.1, 1.3, 1.7)))
            bas = max(0.0, a + (0 if n else tirage.uniform(-0.013, 0.012)))
            v = tirage.random()
            y0, y1, y2, y3 = borne(bas, y), borne(haut, y), borne(haut, fin), borne(bas, fin)
            if y3 - y0 > 1e-4 or y2 - y1 > 1e-4:
                F.plaque([V.point(bas, y0, leve), V.point(haut, y1, 0.001), V.point(haut, y2, 0.001), V.point(bas, y3, leve * (1 if n else tirage.uniform(0.85, 1.15)))],
                         couche, [(y0, a + dv), (y1, b + dv), (y2, b + dv), (y3, a + dv)], v)
                F.plaque([V.point(bas, y0, -0.006), V.point(bas, y0, leve), V.point(bas, y3, leve), V.point(bas, y3, -0.006)], couche,
                         [(y0, a + 0.02 + dv), (y0, a + 0.05 + dv), (y3, a + 0.05 + dv), (y3, a + 0.02 + dv)], v * 0.4, 0.5)
            y = fin


def _chaume(F, V, ya, yb, n, graine, coupes=()):
    """Du chaume entre deux bords qui changent avec la hauteur."""
    tirage = random.Random(graine)
    debut, bout = min(ya(0.0), ya(V.longueur)), max(yb(0.0), yb(V.longueur))
    ny = {0: max(1, round((bout - debut) / 0.19)), 1: max(1, round((bout - debut) / 0.75)), 2: 1}[n]
    ns = {0: 16, 1: 7, 2: 3}[n]
    ss = sorted({*(V.longueur * (k / ns) ** 1.25 for k in range(ns + 1)), *coupes})
    ys = [debut + (bout - debut) * i / ny for i in range(ny + 1)]
    grille = []
    for s in ss:
        ligne = [min(max(y, ya(s)), yb(s)) for y in ys]
        grille.append([(F.sommet(V.point(s - (0.03 if s == 0 else 0), y, kit.dessus_du_chaume(V, s, y, n))), y) for y in ligne])
    for k in range(len(ss) - 1):
        for i in range(ny):
            q = (grille[k][i], grille[k + 1][i], grille[k + 1][i + 1], grille[k][i + 1])
            if q[3][1] - q[0][1] < 1e-5 and q[2][1] - q[1][1] < 1e-5:
                continue
            F.face([c[0] for c in q], "chaume", ((q[0][1], ss[k]), (q[1][1], ss[k + 1]), (q[2][1], ss[k + 1]), (q[3][1], ss[k])), 0.5, 0, True)
    for i in range(ny):
        (p, y0), (q, y1) = grille[0][i], grille[0][i + 1]
        if y1 - y0 > 1e-4:
            r = tirage.uniform(-0.02, 0.02) if n == 0 else 0
            F.plaque([V.point(0.07 + r, y0, -0.02), F.points[p], F.points[q], V.point(0.07 + r, y1, -0.02)], "chaume",
                     ((y0, 0), (y0, 0.3), (y1, 0.3), (y1, 0)), 0.12, 0.3)


def _dessous(T, V, a, b, ya, yb):
    """La sous-face, les planches qu'on voit d'en bas, de la distance a à la distance b."""
    T.plaque([V.point(a, yb(a), -0.03), V.point(b, yb(b), -0.03), V.point(b, ya(b), -0.03), V.point(a, ya(a), -0.03)], "planches",
             [(a, yb(a)), (b, yb(b)), (b, ya(b)), (a, ya(a))], 0.25)


def _egout(T, V, couche, n, graine, y0, y1):
    """Les bouts de chevrons sous un égout, et la planche qui les ferme."""
    if n == 2:
        return
    k = 0
    while y0 + 0.25 + 0.5 * k < y1 - 0.12:
        y = y0 + 0.25 + 0.5 * k
        g.poutre(T, V.point(V.l1 - 0.12, y, -0.09), V.point(0.06, y, -0.09), 0.09, 0.11, n, graine + 7 * k, dehors=(0.6, 0, -0.8), bouts=(False, True), dos=True)
        k += 1
    if couche != "chaume":
        g.planche(T, V.point(0.012, y0, -0.03), V.point(0.012, y1, -0.03), 0.05, 0.03, n, graine + 91, dehors=(-0.8, 0, -0.6), couche="poutre", bouts=(False, False))


def bout_de_toit(F, n, graine, travees, couche, genre):
    """Le bout d'un toit : ses deux versants, taillés sur l'arêtier, le pan rabattu, les arêtiers, le faîte qui reste."""
    l = travees * TRAVEE
    B, fin = Bout(l, genre), travees_du_bout(genre, travees) * TRAVEE
    V, P = B.versant, B.pan
    couvrir = lambda T, W, ya, yb, gr, coupes=(): _chaume(T, W, ya, yb, n, gr, coupes) if couche == "chaume" else _ecailles(T, W, couche, ya, yb, n, gr, coupes)
    for cote in (0, 1):
        T = Forme()
        couvrir(T, V, B.y_du_versant, lambda s: fin, graine + 50 * cote, B.coudes[:1])
        _dessous(T, V, 0.02, V.l1, B.y_du_versant, lambda s: fin)
        _egout(T, V, couche, n, graine + cote, B.y_du_versant(V.l1) if genre == "croupe" else 0.0, fin)
        if genre == "demi":
            sa, sb = B.coudes
            _dessous(T, V, V.l1, sa, B.y_du_versant, lambda s: 0.0)
            _dessous(T, V, sa, sb, B.y_du_versant, lambda s: 0.0)
            if couche == "chaume":
                k = {0: 9, 1: 4, 2: 2}[n]
                ss = [sa * (i / k) ** 1.2 for i in range(k + 1)]
                for a, b in zip(ss, ss[1:]):
                    T.plaque([V.point(a, -RIVE, -0.03), V.point(b, -RIVE, -0.03), V.point(b, -RIVE, kit.dessus_du_chaume(V, b, -RIVE, n)), V.point(a, -RIVE, kit.dessus_du_chaume(V, a, -RIVE, n))],
                             "chaume", ((a, 0), (b, 0), (b, 0.3), (a, 0.3)), 0.12, 0.3)
            for a, b in ((-0.02, V.l1 + 0.02), (V.l1 - 0.02, sa + 0.03)):
                g.planche(T, V.point(a, -RIVE + 0.012, -0.075), V.point(b, -RIVE + 0.012, -0.075), 0.2, 0.034, n, graine + 95 + cote + int(a), couche="poutre")
            if n < 2:
                for s in (V.l1 * 0.72, sa * 0.86):
                    g.poutre(T, V.point(s, 0.1, -0.13), V.point(s, -RIVE + 0.05, -0.13), 0.15, 0.17, n, graine + int(s * 10), dehors=(0, 0, -1), bouts=(False, True), dos=True, biseau=0.02)
        F.ajouter(T, (l, 0, 0) if cote else (0, 0, 0), miroir=bool(cote))
    # Le pan rabattu se bâtit comme un versant, puis fait un quart de tour.
    T = Forme()
    gauche, droite = (lambda s: B.x_du_pan(s) - l), (lambda s: -B.x_du_pan(s))
    couvrir(T, P, gauche, droite, graine + 200)
    if genre == "croupe":
        _dessous(T, P, 0.02, P.l1, gauche, droite)
        _egout(T, P, couche, n, graine + 230, gauche(P.l1), droite(P.l1))
    else:
        _dessous(T, P, 0.02, RIVE / math.cos(kit.RABAT), gauche, droite)
        if n < 2 and couche != "chaume":
            g.planche(T, P.point(0.012, gauche(0), -0.05), P.point(0.012, droite(0), -0.05), 0.12, 0.03, n, graine + 231, dehors=(-0.8, 0, -0.6), couche="poutre")
    F.ajouter(T.tourner(math.pi / 2))
    # Les arêtiers, de l'égout du pan au faîte.
    debut = 0.0 if genre == "croupe" else B.coudes[0]
    long = V.longueur - debut
    rayon, matiere, leve = {"chaume": (0.24, "chaume", 0.17), "tuiles": (0.1, "tuiles", -0.02), "bardeaux": (0.075, "poutre", 0.0), "ardoise": (0.065, "pierre_taille", 0.0)}[couche]
    m = {0: max(4, round(long / 0.38)), 1: 3, 2: 1}[n]
    ss = sorted({*(debut + long * i / m for i in range(m + 1)), *([V.l1] if genre == "croupe" and n < 2 else [])})
    cotes = {0: 8, 1: 5, 2: 3}[n]
    for cote in (0, 1):
        axe = [V.point(s, B.y_du_versant(s)) + v3(0, 0, leve) for s in ss]
        axe = [v3(l - p[0], p[1], p[2]) if cote else p for p in axe]
        if couche == "tuiles" and n == 0:
            for i, (a, b) in enumerate(zip(axe, axe[1:])):
                g.tube(F, [a, b + (b - a) * 0.08], [rayon * 1.12, rayon * 0.92], cotes, matiere, graine=graine + 300 + 40 * cote + i, bouts=(True, False), usure=0.2)
        else:
            g.tube(F, axe, [rayon] * len(axe), cotes, matiere, graine=graine + 300 + cote, bouts=(True, False), usure=0.2, variation=0.35 if couche == "chaume" else None)
    if fin - B.debut > 0.02:
        kit.faite(F, n, graine, l, couche, B.debut - 0.02, fin, "bout")


# ---------- Les tourelles ----------

def _fut(F, n, graine, z0, z1, baies, couche):
    """Un fût rond percé de petites fenêtres : un mur plat, cintré ensuite."""
    from forteresse import cintrer
    tour, M = TOURELLE, Forme()
    k = {0: 14, 1: 10, 2: 7}[n]
    trous = [(x - 0.2, x + 0.2, a, b) for x, a, b in baies]
    g.surface(M, -tour / 2, tour / 2, z0, z1, n, couche, trous=trous if n < 2 else (), pas=0.16, relief_m=0.03, metres=kit.metres(couche), graine=graine, pas_loin=tour / k,
              hauteurs=(0.0,) if z0 < 0 else ())
    for i, (x, a, b) in enumerate(baies):
        kit.fenetre(M, x - 0.2, x + 0.2, a, b, n, graine + 20 + i, cadre="pierre", vantaux=1, volets=None)
    F.ajouter(cintrer(M, tour))


def tourelle(F, n, graine, etage=False):
    """Un étage de tourelle d'escalier. Ses fenêtres montent avec les marches."""
    h = (ETAGE if etage else RDC) + PLANCHER
    baies = [(-0.9, 1.0, 1.65), (1.5, 1.7, 2.35)] if etage else [(0.5, 1.5, 2.15)]
    _fut(F, n, graine, 0.0 if etage else -2.6, h, baies, "pierre_enduite")
    if n < 2:
        R = TOURELLE / (2 * math.pi)
        g.tube(F, [(0, 0, h - 0.13), (0, 0, h - 0.11), (0, 0, h - 0.02), (0, 0, h)], [R - 0.02, R + 0.05, R + 0.05, R - 0.02], 20 if n == 0 else 10, "pierre_taille",
               graine=graine + 60, bouts=(False, False), usure=0.35)


def tourelle_toit(F, n, graine, couche="ardoise"):
    """Le toit pointu d'une tourelle, sur sa corniche. z = 0 est le haut du mur."""
    from forteresse import cone
    R = TOURELLE / (2 * math.pi)
    if n < 2:
        g.tube(F, [(0, 0, -0.16), (0, 0, 0.02), (0, 0, 0.1)], [R, R + 0.12, R + 0.12], 20 if n == 0 else 10, "pierre_taille", graine=graine, bouts=(False, True), usure=0.35)
    T = Forme()
    cone(T, R + 0.1, 3.5, n, graine + 3, couche=couche, evase=0.26)
    F.ajouter(T, (0, 0, 0.08))


def guette(F, n, graine, couche="ardoise"):
    """Une tourelle accrochée à l'angle d'une façade : son cul-de-lampe, une pièce ronde, son toit. z = 0 est le plancher de l'étage."""
    from forteresse import cintrer, cone
    tour = 5.6
    R = tour / (2 * math.pi)
    k = {0: 14, 1: 9, 2: 6}[n]
    for i, (z0, z1, r0, r1) in enumerate(((-1.5, -1.05, 0.1, 0.42), (-1.05, -0.55, 0.42, 0.74), (-0.55, -0.1, 0.74, R + 0.05))):
        g.tube(F, [(0, 0, z0), (0, 0, z1)], [r0, r1], k, "pierre_taille", graine=graine + i, bouts=(i == 0, False), usure=0.3)
    M, h = Forme(), ETAGE + PLANCHER
    xs = (-1.4, 0.0, 1.4)
    trous = [(x - 0.22, x + 0.22, 0.9, 1.8) for x in xs]
    g.surface(M, -tour / 2, tour / 2, -0.14, h, n, "enduit", trous=trous if n < 2 else (), pas=0.2, bombe=0.01, graine=graine, pas_loin=tour / k)
    for i, x in enumerate(xs):
        kit.fenetre(M, x - 0.22, x + 0.22, 0.9, 1.8, n, graine + 30 + i, cadre="pierre", vantaux=1, volets=None)
    F.ajouter(cintrer(M, tour))
    T = Forme()
    cone(T, R + 0.1, 2.9, n, graine + 9, couche=couche, evase=0.24)
    F.ajouter(T, (0, 0, h - 0.04))


def inscrire(inscrire_):
    """Ajoute les pièces de ce fichier au catalogue du kit."""
    for t in kit.LARGEURS:
        for c in kit.COUVERTURES:
            for genre in ("croupe", "demi"):
                inscrire_(f"toit_{c}_{t}_{genre}", "bouts", t, bout_de_toit, travees=t, couche=c, genre=genre)
        for s in ("colombage", "torchis", "planches", "enduit"):
            inscrire_(f"pignon_{s}_{t}_demi", "bouts", t, kit.pignon, travees=t, style=s, rabattu=True)
    inscrire_("tourelle_rdc", "tourelles", 0, tourelle)
    inscrire_("tourelle_etage", "tourelles", 0, tourelle, etage=True)
    for c in ("ardoise", "tuiles"):
        inscrire_(f"tourelle_toit_{c}", "tourelles", 0, tourelle_toit, couche=c)
        inscrire_(f"guette_{c}", "tourelles", 0, guette, couche=c)
