"""Les formes de base du kit de montagne, en mètres, sans Blender.

Repère d'une pièce : x le long de la façade, vers la droite pour qui la regarde de la rue ; y vers l'intérieur de
la maison ; z vers le haut. Une façade regarde donc vers -y.

Chaque face porte sa matière (`couche`, un identifiant de `matieres.json`), ses coordonnées de texture en mètres, et
trois nombres que le jeu lit : `variation`, tirée une fois par élément (une poutre, une pierre, un bardeau), `usure`,
forte sur les arêtes, et `interieur`, à 1 sur ce qu'éclaire la pièce (une vitre, le fond d'une échoppe). Le niveau `n` va de 0, la pièce vue de près, à 2, vue de loin.
"""

from __future__ import annotations

import math
import random

import numpy as np

SEUIL_LISSE = math.cos(math.radians(62))  # au-delà, deux faces voisines gardent une arête vive
RELIEFS: dict[str, np.ndarray] = {}  # couche → hauteur de 0 à 1, première ligne en haut ; remplie par le fabricant


def v3(*c) -> np.ndarray:
    return np.array(c, float)


def unitaire(a: np.ndarray) -> np.ndarray:
    return a / max(float(np.linalg.norm(a)), 1e-12)


def relief(couche: str, metres: float, u: float, v: float) -> float:
    """La hauteur de la matière au point (u, v), en mètres, lue comme le jeu la dessine ; 0,5 sans relief chargé."""
    carte = RELIEFS.get(couche)
    if carte is None:
        return 0.5
    h, l = carte.shape
    x, y = (u / metres) % 1 * l - 0.5, (1 - (v / metres) % 1) * h - 0.5
    i, j = math.floor(x), math.floor(y)
    fx, fy = x - i, y - j
    a, b = carte[j % h, i % l], carte[j % h, (i + 1) % l]
    c, d = carte[(j + 1) % h, i % l], carte[(j + 1) % h, (i + 1) % l]
    return float((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy)


def creuser(couche: str, metres: float, u: float, v: float, relief_m: float) -> float:
    """De combien le mur s'enfonce au point (u, v) ; négatif là où une pierre avance."""
    return (0.5 - relief(couche, metres, u, v)) * relief_m


class Forme:
    """Un maillage en construction : des sommets partagés, des faces de trois sommets ou plus."""

    def __init__(self):
        self.points: list[np.ndarray] = []
        self.faces: list[tuple[int, ...]] = []
        self.couches: list[str] = []
        self.uvs: list[list[tuple[float, float]]] = []
        self.variations: list[float] = []
        self.usures: list[float] = []
        self.lisses: list[bool] = []
        self.interieurs: list[float | tuple[float, ...]] = []
        self.interieur = 0.0  # celui des faces qu'on ajoute maintenant ; un par coin s'il varie
        self.creux: dict[int, float] = {}  # une étoffe : ce que ce sommet garde de lumière dans le pli où il est

    # ---------- Construire ----------

    def sommet(self, p) -> int:
        self.points.append(np.asarray(p, float))
        return len(self.points) - 1

    def face(self, indices, couche, uv, variation=0.5, usure=0.0, lisse=False):
        self.faces.append(tuple(indices))
        self.couches.append(couche)
        self.uvs.append([(float(a), float(b)) for a, b in uv])
        self.variations.append(variation)
        self.usures.append(usure)
        self.lisses.append(lisse)
        self.interieurs.append(self.interieur)

    def plaque(self, coins, couche, uv, variation=0.5, usure=0.0, lisse=False):
        """Une face isolée, aux sommets à elle."""
        self.face([self.sommet(p) for p in coins], couche, uv, variation, usure, lisse)

    def ajouter(self, autre: "Forme", origine=(0, 0, 0), miroir=False):
        """Copie une autre forme, décalée ; `miroir` la retourne en x autour de son origine."""
        base, o = len(self.points), np.asarray(origine, float)
        s = v3(-1, 1, 1) if miroir else v3(1, 1, 1)
        self.points += [p * s + o for p in autre.points]
        self.creux.update({base + i: v for i, v in autre.creux.items()})
        for k, f in enumerate(autre.faces):
            ordre = range(len(f) - 1, -1, -1) if miroir else range(len(f))
            self.face([f[i] + base for i in ordre], autre.couches[k], [autre.uvs[k][i] for i in ordre],
                      autre.variations[k], autre.usures[k], autre.lisses[k])
            i = autre.interieurs[k]
            self.interieurs[-1] = tuple(i[c] for c in ordre) if isinstance(i, tuple) else i

    def tourner(self, angle: float, axe="z", centre=(0, 0, 0)):
        c, s, o = math.cos(angle), math.sin(angle), np.asarray(centre, float)
        i, j = {"x": (1, 2), "y": (2, 0), "z": (0, 1)}[axe]
        for k, p in enumerate(self.points):
            q = p - o
            q[i], q[j] = c * q[i] - s * q[j], s * q[i] + c * q[j]
            self.points[k] = q + o
        return self

    def deplacer(self, dx=0.0, dy=0.0, dz=0.0):
        self.points = [p + (dx, dy, dz) for p in self.points]
        return self

    def nettoyer(self):
        """Retire ce qui n'a pas de surface : un quadrilatère replié devient un triangle, une face plate disparaît. L'import
        de Unity le ferait de toute façon, et les comptes ne tomberaient plus juste."""
        champs = (self.faces, self.couches, self.uvs, self.variations, self.usures, self.lisses, self.interieurs)
        lignes = []
        for ligne in zip(*champs):
            f, uv = ligne[0], ligne[2]
            garde = [k for k in range(len(f)) if np.linalg.norm(self.points[f[k]] - self.points[f[k - 1]]) > 1e-5]
            p = np.array([self.points[f[k]] for k in garde])
            if len(garde) < 3 or np.linalg.norm(np.cross(p, np.roll(p, -1, 0)).sum(0)) < 1e-8:
                continue
            interieur = tuple(ligne[6][k] for k in garde) if isinstance(ligne[6], tuple) else ligne[6]
            lignes.append((tuple(f[k] for k in garde), ligne[1], [uv[k] for k in garde], *ligne[3:6], interieur))
        for champ, valeurs in zip(champs, zip(*lignes) if lignes else [()] * len(champs)):
            champ[:] = valeurs
        return self

    # ---------- Lire ----------

    def triangles(self) -> int:
        return sum(len(f) - 2 for f in self.faces)

    def bornes(self):
        p = np.array(self.points)
        return p.min(0), p.max(0)

    def normales_des_faces(self):
        """Normale unitaire et aire de chaque face (somme de Newell : juste pour un polygone à peine gauche)."""
        n, aires = np.zeros((len(self.faces), 3)), np.zeros(len(self.faces))
        for k, f in enumerate(self.faces):
            p = np.array([self.points[i] for i in f])
            somme = np.cross(p, np.roll(p, -1, 0)).sum(0)
            aires[k] = np.linalg.norm(somme) / 2
            n[k] = unitaire(somme)
        return n, aires

    def normales(self) -> list[np.ndarray]:
        """Une normale par coin de face. Les faces lisses d'un même sommet se fondent, pesées par leur aire : une
        grande face reste plane, et c'est le chanfrein qui s'arrondit."""
        n, aires = self.normales_des_faces()
        autour: dict[int, list[int]] = {}
        for k, f in enumerate(self.faces):
            if self.lisses[k]:
                for i in f:
                    autour.setdefault(i, []).append(k)
        sortie = []
        for k, f in enumerate(self.faces):
            coins = np.repeat(n[k][None], len(f), 0)
            if self.lisses[k]:
                for c, i in enumerate(f):
                    voisines = [q for q in autour[i] if float(n[q] @ n[k]) > SEUIL_LISSE]
                    coins[c] = unitaire(sum(n[q] * aires[q] for q in voisines))
            sortie.append(coins)
        return sortie


# ---------- Le bois ----------

def poutre(F: Forme, a, b, largeur, epaisseur, n=0, graine=0, dehors=(0, -1, 0), biseau=0.014, couche="poutre",
           jeu=1.0, bouts=(True, True), dos=False, arc=0.0, usure=0.12, variation=None, pas=0.5):
    """Une pièce de bois d'axe a→b. `largeur` se mesure dans le plan de la façade, `epaisseur` vers `dehors`. Sans
    `dos`, la face cachée contre le mur n'existe pas. Les bouts restent justes : deux poutres se joignent ; entre
    eux, la section respire et l'axe s'écarte d'un rien, tous les `pas` mètres. `arc` courbe l'axe dans le plan de la
    façade, en mètres."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    longueur = float(np.linalg.norm(b - a))
    if longueur < 1e-6:
        return
    tirage = random.Random(graine * 7919 + int(longueur * 1000))
    d = (b - a) / longueur
    e2 = np.asarray(dehors, float)
    e2 = unitaire(e2 - d * float(e2 @ d))
    e1 = np.cross(e2, d)
    w, t = largeur / 2, epaisseur / 2
    c = 0.0 if n else min(biseau, w * 0.45, t * 0.9)
    if n == 0:
        profil = [(w, -t), (w, t - c), (w - c, t), (-w + c, t), (-w, t - c), (-w, -t)]
        if dos:
            profil = [(w - c, -t), (w, -t + c)] + profil[1:5] + [(-w, -t + c), (-w + c, -t)]
    elif n == 1:
        profil = [(w, -t), (w, t), (-w, t), (-w, -t)]
    else:
        profil = [(w, -t), (w, t), (-w, t), (-w, -t)] if dos or min(largeur, epaisseur) > 0.16 else [(w, t), (-w, t)]
    ferme = dos
    segments = 1
    if n == 0:
        segments = max(1, min(7, round(longueur / pas)))
    if arc and n < 2:
        segments = max(segments, 6 if n == 0 else 3)
    v = tirage.random() if variation is None else variation
    du, dv = tirage.uniform(0, 3), tirage.uniform(0, 3)
    perimetre = [0.0]
    for (x0, y0), (x1, y1) in zip(profil, profil[1:] + profil[:1]):
        perimetre.append(perimetre[-1] + math.hypot(x1 - x0, y1 - y0))
    anneaux = []
    for k in range(segments + 1):
        s = k / segments
        libre = 0.0 if k in (0, segments) or n else jeu
        gx = 1 + tirage.uniform(-0.05, 0.05) * libre
        o1, o2 = tirage.uniform(-0.007, 0.007) * libre, tirage.uniform(-0.004, 0.004) * libre
        centre = a + d * (longueur * s) + e1 * (o1 + arc * math.sin(math.pi * s)) + e2 * o2
        anneaux.append([F.sommet(centre + e1 * (x * gx) + e2 * y) for x, y in profil])
    cotes = len(profil) if ferme else len(profil) - 1
    for k in range(segments):
        z0, z1 = longueur * k / segments + dv, longueur * (k + 1) / segments + dv
        for i in range(cotes):
            j = (i + 1) % len(profil)
            p0, p1 = perimetre[i] + du, perimetre[i + 1] + du
            chanfrein = n == 0 and perimetre[i + 1] - perimetre[i] < biseau * 1.6
            F.face((anneaux[k][i], anneaux[k][j], anneaux[k + 1][j], anneaux[k + 1][i]), couche,
                   ((p0, z0), (p1, z0), (p1, z1), (p0, z1)), v, 0.75 if chanfrein else usure, n == 0)
    if n < 2:
        for bout, anneau, sens in ((bouts[0], anneaux[0], -1), (bouts[1], anneaux[-1], 1)):
            if bout:
                ordre = anneau if sens > 0 else anneau[::-1]
                pts = profil if sens > 0 else profil[::-1]
                F.plaque([F.points[i] for i in ordre], couche, [(x + du, y + dv) for x, y in pts], v, 0.4)


def planche(F, a, b, largeur, epaisseur, n=0, graine=0, dehors=(0, -1, 0), couche="planches", **options):
    """Une planche : une poutre mince, aux arêtes à peine abattues."""
    options.setdefault("biseau", 0.006)
    options.setdefault("jeu", 0.5)
    poutre(F, a, b, largeur, epaisseur, n, graine, dehors, couche=couche, **options)


def bois_rompu(F, a, b, largeur, epaisseur, n=0, graine=0, dehors=(0, -1, 0), couche="poutre", rompus=(False, True), eclats=0.22,
               usure=0.15, variation=None):
    """Une planche ou une poutre d'axe a→b, arrachée à ses bouts `rompus` : il en sort des éclats inégaux, longs de `eclats` au
    plus, dont la tranche est de bois clair. Rien ne dépasse a ni b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    longueur = float(np.linalg.norm(b - a))
    tirage = random.Random(graine * 7907 + int(longueur * 1000))
    d = (b - a) / longueur
    e2 = np.asarray(dehors, float)
    e2 = unitaire(e2 - d * float(e2 @ d))
    e1 = np.cross(e2, d)
    m = (max(2, min(5, round(largeur / 0.05))), 2, 1)[n]
    v = tirage.random() if variation is None else variation
    du, dv, eclats = tirage.uniform(0, 3), tirage.uniform(0, 3), min(eclats, longueur * 0.45)

    def dents(rompu):
        """De combien chaque fil du bois s'arrête avant le bout, dessus puis dessous : une pointe, un creux, une pointe."""
        if not rompu:
            return [(0.0, 0.0)] * (m + 1)
        sens = tirage.randrange(2)
        dessus = [eclats * (tirage.uniform(0.0, 0.35) if (j + sens) % 2 else tirage.uniform(0.45, 1.0)) for j in range(m + 1)]
        return [(r, max(0.0, r + tirage.uniform(-0.35, 0.35) * eclats * 0.5)) for r in dessus]
    dents_ = dents(rompus[0]), dents(rompus[1])
    travers = [largeur * (j / m - 0.5) for j in range(m + 1)]
    place = {}
    for bout in (0, 1):
        for face in (0, 1):
            for j in range(m + 1):
                s = longueur - dents_[1][j][face] if bout else dents_[0][j][face]
                place[bout, face, j] = F.sommet(a + d * s + e1 * travers[j] + e2 * (epaisseur * (0.5 - face))), s
    pose = lambda cles, uv, matiere, u: F.face([place[c][0] for c in cles], matiere, uv, v, u, False)
    for j in range(m):
        dessus = ((0, 0, j), (1, 0, j), (1, 0, j + 1), (0, 0, j + 1))
        for face, cles in ((0, dessus), (1, tuple((q, 1, i) for q, _, i in dessus[::-1]))):
            pose(cles, [(travers[c[2]] + du + face * largeur, place[c][1] + dv) for c in cles], couche, usure)
        for bout in (0, 1):
            cles = ((bout, 0, j), (bout, 1, j), (bout, 1, j + 1), (bout, 0, j + 1))[::1 if bout else -1]
            if rompus[bout]:
                uv, matiere = [(place[c][1] + dv, 0.075 + 0.08 * c[1]) for c in cles], "bois_clair"
            else:
                uv, matiere = [(travers[c[2]] + du, epaisseur * c[1] + dv) for c in cles], couche
            pose(cles, uv, matiere, 0.35)
    for cles in (((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)), ((0, 1, m), (0, 0, m), (1, 0, m), (1, 1, m))):
        pose(cles, [(epaisseur * c[1] + du, place[c][1] + dv) for c in cles], couche, 0.3)


# ---------- Les surfaces ----------

def _coupes(debut, fin, pas, imposees):
    """Des abscisses de `debut` à `fin`, espacées d'au plus `pas`, qui passent par les valeurs imposées."""
    bornes = sorted({round(debut, 6), round(fin, 6), *(round(i, 6) for i in imposees if debut < i < fin)})
    sortie = [bornes[0]]
    for a, b in zip(bornes, bornes[1:]):
        k = max(1, math.ceil((b - a) / pas - 1e-6)) if pas else 1
        sortie += [a + (b - a) * i / k for i in range(1, k + 1)]
    return sortie


def surface(F: Forme, x0, x1, z0, z1, n, couche, y=0.0, trous=(), pas=0.16, relief_m=0.0, metres=1.0, graine=0,
            bombe=0.0, decalage=0.0, variation=0.5, haut=None, pas_loin=None, hauteurs=(), abscisses=()):
    """Un pan de mur dans le plan y, percé de trous rectangulaires (x0, x1, z0, z1). De près il est sculpté :
    `relief_m` le creuse selon la hauteur de sa matière, `bombe` lui donne l'irrégularité d'un enduit posé à la main.
    `haut` borne le mur par une ligne z = haut(x), pour un pignon. `decalage` glisse la texture le long du mur. De loin,
    `pas_loin` garde des coupes verticales, pour un mur qu'on cintre, et `hauteurs` des coupes à ces hauteurs ; `abscisses`,
    des coupes verticales où la ligne du haut se brise."""
    fin = n == 0 and pas
    xs = _coupes(x0, x1, pas if fin else pas_loin, [*(t for tr in trous for t in tr[:2]), *abscisses])
    zs = _coupes(z0, z1, pas if fin else None, [*(t for tr in trous for t in tr[2:]), *hauteurs])
    tirage = random.Random(graine + 17)
    phases = [(tirage.uniform(1.6, 5.2), tirage.uniform(1.6, 5.2), tirage.uniform(0, 6.3)) for _ in range(4)]

    def creux(x, z):
        c = 0.0
        if n == 0 and relief_m:
            c += creuser(couche, metres, x + decalage, z, relief_m)
        if n == 0 and bombe:
            c += bombe * sum(math.sin(x * a + z * b + p) for a, b, p in phases) / 4
        return c

    grille = {}

    def point(i, j):
        if (i, j) not in grille:
            x, z = xs[i], zs[j]
            if haut is not None:
                z = min(z, haut(x))
            grille[i, j] = F.sommet((x, y + creux(x, z), z))
        return grille[i, j]

    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            mx, mz = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
            if any(a < mx < b and c < mz < d for a, b, c, d in trous):
                continue
            if haut is not None and zs[j] >= max(haut(xs[i]), haut(xs[i + 1])) - 1e-6:
                continue
            coins = [point(i, j), point(i + 1, j), point(i + 1, j + 1), point(i, j + 1)]
            utiles = [c for k, c in enumerate(coins)
                      if np.linalg.norm(F.points[c] - F.points[coins[k - 1]]) > 1e-5]
            if len(utiles) >= 3:
                F.face(utiles, couche, [(F.points[c][0] + decalage, F.points[c][2]) for c in utiles],
                       variation, 0.0, n == 0)


def pierre(F: Forme, coins: dict, n=0, graine=0, couche="pierre_taille", biseau=0.018, jeu=0.006, faces="agdhb",
           variation=None):
    """Une pierre à huit coins, (i, j, k) → point, i vers la droite, j vers le fond, k vers le haut. `faces` nomme
    celles qui se voient : avant, gauche, droite, haut, bas, fond. De près, ses arêtes sont abattues et ses coins
    bougent d'un rien."""
    tirage = random.Random(graine * 104729 + 31)
    v = tirage.random() if variation is None else variation
    du, dv = tirage.uniform(0, 5), tirage.uniform(0, 5)
    bouge = jeu if n == 0 else 0.0
    p = {q: np.asarray(c, float) + v3(*(tirage.uniform(-bouge, bouge) for _ in range(3))) for q, c in coins.items()}
    centre = sum(p.values()) / 8
    # Chaque coin se dédouble en trois points, un par face qu'il touche, reculés du biseau le long de ses arêtes.
    points = {}
    for q in p:
        bords = []
        for axe in range(3):
            voisin = tuple(1 - q[axe] if k == axe else q[k] for k in range(3))
            arete = p[voisin] - p[q]
            l = float(np.linalg.norm(arete))
            bords.append(arete / max(l, 1e-9) * (min(biseau, l * 0.3) if n == 0 else 0.0))
        points[q] = [F.sommet(p[q] + sum(bords[k] for k in range(3) if k != axe)) for axe in range(3)]
    tour = {"a": (1, [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]), "f": (1, [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)]),
            "g": (0, [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)]), "d": (0, [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]),
            "h": (2, [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]), "b": (2, [(0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)])}
    cote = {"a": (1, 0), "f": (1, 1), "g": (0, 0), "d": (0, 1), "h": (2, 1), "b": (2, 0)}

    def uv(i, axe):
        a, b = [q for q in range(3) if q != axe]
        return F.points[i][a] + du, F.points[i][b] + dv

    for nom in faces:
        axe, cs = tour[nom]
        ids = [points[q][axe] for q in cs]
        F.face(ids, couche, [uv(i, axe) for i in ids], v, 0.08, n == 0)
    if n:
        return
    vus = [cote[nom] for nom in faces]
    for x in range(len(vus)):
        for y in range(x + 1, len(vus)):
            (ax, sx), (ay, sy) = vus[x], vus[y]
            if ax == ay:
                continue
            bouts = []
            for e in (0, 1):
                q = [e, e, e]
                q[ax], q[ay] = sx, sy
                bouts.append(tuple(q))
            ids = [points[bouts[0]][ax], points[bouts[1]][ax], points[bouts[1]][ay], points[bouts[0]][ay]]
            _face_dehors(F, ids, centre, couche, [uv(i, ax) for i in ids], v, 0.9)
    for q in p:
        if sum(1 for axe, s in vus if q[axe] == s) == 3:
            _face_dehors(F, points[q], centre, couche, [uv(i, 1) for i in points[q]], v, 1.0)


def bloc(F: Forme, x0, x1, y0, y1, z0, z1, n=0, graine=0, **options):
    """Une pierre taillée d'équerre."""
    x, y, z = (x0, x1), (y0, y1), (z0, z1)
    pierre(F, {(i, j, k): (x[i], y[j], z[k]) for i in (0, 1) for j in (0, 1) for k in (0, 1)}, n, graine, **options)


def _face_dehors(F, ids, centre, couche, uv, variation, usure):
    """Ajoute une face lisse en l'orientant vers l'extérieur du volume de centre donné."""
    p = np.array([F.points[i] for i in ids])
    if float(np.cross(p, np.roll(p, -1, 0)).sum(0) @ (p.mean(0) - centre)) < 0:
        ids, uv = list(ids)[::-1], list(uv)[::-1]
    F.face(ids, couche, uv, variation, usure, True)


def tube(F: Forme, axe, rayons, cotes, couche, n=0, graine=0, bouts=(True, True), couche_bout=None, variation=None,
         usure=0.1, tour_uv=None, lisse=True, dedans=False):
    """Un tube le long de points successifs, de rayon donné en chacun : tronc, rondin, tonneau, conduit, corde. `dedans` : on le voit
    de l'intérieur, comme le creux d'un seau."""
    debut = len(F.faces)
    tirage = random.Random(graine * 31 + 5)
    v = tirage.random() if variation is None else variation
    axe = [np.asarray(p, float) for p in axe]
    du, dv = tirage.uniform(0, 3), tirage.uniform(0, 3)
    anneaux, parcours, s = [], [], 0.0
    e1 = None
    for k, p in enumerate(axe):
        d = unitaire(axe[min(k + 1, len(axe) - 1)] - axe[max(k - 1, 0)])
        if e1 is None:
            e1 = unitaire(np.cross(v3(0.013, 1, 0.017) if abs(d[1]) < 0.9 else v3(1, 0.013, 0.017), d))
        e1 = unitaire(e1 - d * float(e1 @ d))
        e2 = np.cross(d, e1)
        if k:
            s += float(np.linalg.norm(p - axe[k - 1]))
        parcours.append(s)
        anneaux.append([F.sommet(p + (e1 * math.cos(q) + e2 * math.sin(q)) * rayons[k])
                        for q in (2 * math.pi * i / cotes for i in range(cotes))])
    tour = tour_uv or 2 * math.pi * max(rayons)
    for k in range(len(axe) - 1):
        for i in range(cotes):
            j = (i + 1) % cotes
            u0, u1 = tour * i / cotes + du, tour * (i + 1) / cotes + du
            F.face((anneaux[k][i], anneaux[k][j], anneaux[k + 1][j], anneaux[k + 1][i]), couche,
                   ((u0, parcours[k] + dv), (u1, parcours[k] + dv), (u1, parcours[k + 1] + dv), (u0, parcours[k + 1] + dv)),
                   v, usure, lisse)
    for bout, anneau, k in ((bouts[0], anneaux[0][::-1], 0), (bouts[1], anneaux[-1], -1)):
        if bout and rayons[k] > 1e-4:
            q = [2 * math.pi * i / cotes for i in range(cotes)]
            uv = [(math.cos(t) * rayons[k] + du, math.sin(t) * rayons[k] + dv) for t in q]
            F.plaque([F.points[i] for i in anneau], couche_bout or couche, uv if k else uv[::-1], v, 0.5)
    for i in range(debut, len(F.faces)) if dedans else ():
        F.faces[i], F.uvs[i] = F.faces[i][::-1], F.uvs[i][::-1]
