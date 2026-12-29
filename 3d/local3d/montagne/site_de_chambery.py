"""Fabrique le site de Chambéry en 1400 : son relief, sa rivière, ses rues, ses lots, son enceinte et sa forteresse.

    py 3d/local3d/montagne/site_de_chambery.py                    écrit jeu/data/sites/chambery.json et le relief lointain
    py 3d/local3d/montagne/site_de_chambery.py --plan <image>     dessine en plus le plan, vu de dessus

Le site est une donnée du monde : `jeu/sim/site1400.py` le lit, en tire la ville des habitants servis, et le service le
donne à Unity. Ce script ne se joue qu'ici, à la main ; le jeu n'en lit que le résultat, figé. Le dessin des rues et des
murs est dans `plan_de_chambery.py`. Le grand relief est le vrai (tuiles « terrarium », SRTM de l'USGS) ; l'éperon du château
est plus haut et plus raide que la butte réelle, et le plan des rues est plausible, pas relevé.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import math
from pathlib import Path
import random
import urllib.request

import numpy as np
from PIL import Image, ImageDraw

import plan_de_chambery as plan

ICI = Path(__file__).resolve().parent
DEPOT = ICI.parents[2]
SORTIE = DEPOT / "jeu" / "data" / "sites" / "chambery.json"
LOINTAIN = DEPOT / "3d" / "unity" / "Assets" / "ForgeLocal3D" / "Montagne" / "Textures" / "lointain.png"
CACHE = ICI / "sorties" / "cache" / "relief"
CELLULE = 10433
# La place Saint-Léger. Les tuiles sont au zoom 12, 27 m le point à cette latitude.
LAT, LON, ZOOM = 45.5655, 5.9218, 12
KX, KY = 111320 * math.cos(math.radians(LAT)), 111132.0
DEMI, PAS = 1000, 5                 # le site : deux kilomètres de côté, un point tous les cinq mètres
PAS_DU_COUVERT = 20                 # le bois : une case tous les vingt mètres
LOIN_DEMI, LOIN_COTE = 25600, 2048  # le lointain : 51 km de côté, un point tous les 25 m
RESOLUTION = 0.5                    # la finesse, en mètres, des tests d'occupation
PENTE_MAX = 0.25                    # au-delà, le monde refuse de bâtir
FOYERS_SERVIS = 2185                # ceux du bourg en 1400, pour le compte rendu et le dessin seulement


# ---------- Le vrai relief ----------

def _tuile(t):
    x, y = t
    chemin = CACHE / f"{ZOOM}_{x}_{y}.png"
    if not chemin.exists():
        url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{ZOOM}/{x}/{y}.png"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Forge/1.0"}), timeout=90) as r:
            chemin.parent.mkdir(parents=True, exist_ok=True)
            chemin.write_bytes(r.read())
    a = np.asarray(Image.open(chemin).convert("RGB"), np.float64)
    return t, a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


def charger_le_relief():
    """Rend une fonction (x, y) → altitude, en mètres du plan."""
    n = 256 * 2 ** ZOOM

    def pixel(lat, lon):
        return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    d = LOIN_DEMI + 600
    (x0, y0), (x1, y1) = pixel(LAT + d / KY, LON - d / KX), pixel(LAT - d / KY, LON + d / KX)
    tx, ty = range(int(x0 // 256), int(x1 // 256) + 1), range(int(y0 // 256), int(y1 // 256) + 1)
    mosaique = np.zeros((len(ty) * 256, len(tx) * 256))
    with cf.ThreadPoolExecutor(8) as executeur:
        for (x, y), a in executeur.map(_tuile, [(x, y) for x in tx for y in ty]):
            mosaique[(y - ty[0]) * 256:(y - ty[0] + 1) * 256, (x - tx[0]) * 256:(x - tx[0] + 1) * 256] = a

    def lire(x, y):
        lat, lon = LAT + y / KY, LON + x / KX
        u = (lon + 180) / 360 * n - tx[0] * 256 - 0.5
        v = (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * n - ty[0] * 256 - 0.5
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        fu, fv = u - i, v - j

        def g(a, b):
            return mosaique[np.clip(b, 0, mosaique.shape[0] - 1), np.clip(a, 0, mosaique.shape[1] - 1)]
        return (g(i, j) * (1 - fu) + g(i + 1, j) * fu) * (1 - fv) + (g(i, j + 1) * (1 - fu) + g(i + 1, j + 1) * fu) * fv
    return lire


# ---------- La géométrie ----------

def lisser(a, rayon, axes=(0, 1)):
    """Une moyenne glissante passée trois fois : presque une gaussienne."""
    k = 2 * int(rayon) + 1
    for _ in range(3):
        for axe in axes:
            p = np.pad(a, [(rayon, rayon) if q == axe else (0, 0) for q in range(a.ndim)], mode="edge")
            c = np.cumsum(np.insert(p, 0, 0, axis=axe), axis=axe)
            a = (np.take(c, range(k, c.shape[axe]), axe) - np.take(c, range(0, c.shape[axe] - k), axe)) / k
    return a


def bruit(x, y, maille, graine):
    """Un bruit lisse de −1 à 1, à la maille donnée, le même partout où on le redemande."""
    u, v = np.asarray(x, float) / maille, np.asarray(y, float) / maille
    i, j = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    fu, fv = u - i, v - j
    fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)

    def h(a, b):
        q = (a * 374761393 + b * 668265263 + graine * 982451653) & 0xFFFFFFFF
        q = ((q ^ (q >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((q ^ (q >> 16)) & 0xFFFF) / 32767.5 - 1
    return (h(i, j) * (1 - fu) + h(i + 1, j) * fu) * (1 - fv) + (h(i, j + 1) * (1 - fu) + h(i + 1, j + 1) * fu) * fv


def arrondir(p, n=2):
    return [round(float(v), n) for v in p]


def abscisses(p):
    return np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.asarray(p)[:, :2], axis=0), axis=1))])


def le_long(points, pas=2.0):
    """Une ligne brisée, arrondie à ses coudes, rendue en points espacés d'environ `pas`. Ses deux bouts ne bougent pas."""
    p = np.array(points, float)
    for _ in range(3):
        if len(p) < 3:
            break
        q = [p[0]]
        for k, (a, b) in enumerate(zip(p, p[1:])):
            q += [a * 0.75 + b * 0.25] if k > 0 else []
            q += [a * 0.25 + b * 0.75] if k < len(p) - 2 else []
        p = np.array(q + [p[-1]])
    longs = abscisses(p)
    s = np.linspace(0, longs[-1], max(1, round(longs[-1] / pas)) + 1)
    return np.stack([np.interp(s, longs, p[:, k]) for k in range(p.shape[1])], 1)


def simplifier(p, tolerance=0.12):
    """La même ligne en moins de points : aucun point ôté n'était à plus de `tolerance` de ce qui reste, en plan comme en hauteur."""
    a, b = p[0], p[-1]
    d = b - a
    t = np.clip(((p - a) @ d) / max(1e-9, d @ d), 0, 1)
    ecarts = np.linalg.norm(p - a - t[:, None] * d, axis=1)
    k = int(np.argmax(ecarts))
    if ecarts[k] <= tolerance:
        return [arrondir(a), arrondir(b)]
    return simplifier(p[:k + 1], tolerance)[:-1] + simplifier(p[k:], tolerance)


def distance_a(X, Y, points):
    """La distance de chaque point de la grille à une ligne brisée, et l'abscisse du plus proche, de 0 à 1."""
    p = np.array(points, float)
    longs = abscisses(p)
    meilleur, ou = np.full(np.shape(X), 1e9), np.zeros(np.shape(X))
    for k, (a, b) in enumerate(zip(p, p[1:])):
        d = b[:2] - a[:2]
        t = np.clip(((X - a[0]) * d[0] + (Y - a[1]) * d[1]) / (d @ d), 0, 1)
        r = np.hypot(X - a[0] - d[0] * t, Y - a[1] - d[1] * t)
        m = r < meilleur
        meilleur = np.where(m, r, meilleur)
        ou = np.where(m, (longs[k] + t * (longs[k + 1] - longs[k])) / longs[-1], ou)
    return meilleur, ou


def doux(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def dans_le_polygone(X, Y, contour):
    dedans = np.zeros(np.shape(X), bool)
    n = len(contour)
    for i in range(n):
        (xa, ya), (xb, yb) = contour[i], contour[(i + 1) % n]
        if ya != yb:
            dedans ^= ((ya > Y) != (yb > Y)) & (X < (xb - xa) * (Y - ya) / (yb - ya) + xa)
    return dedans


def rectangle(x, y, cap, largeur, profondeur, marge=0.0):
    """Les coins d'une emprise dite par son milieu et son lacet."""
    a = math.radians(cap)
    ux, uy, vx, vy = math.cos(a), -math.sin(a), math.sin(a), math.cos(a)
    w, d = largeur / 2 + marge, profondeur / 2 + marge
    return [(x + s * w * ux + t * d * vx, y + s * w * uy + t * d * vy) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


# ---------- Le terrain ----------

class Terrain:
    """Le relief du site : le vrai, adouci, où l'on creuse la rivière, dresse l'éperon et couche les chemins."""

    def __init__(self, lire):
        c = np.linspace(-DEMI, DEMI, 2 * DEMI // PAS + 1)
        self.X, self.Y = np.meshgrid(c, c)
        X, Y = self.X, self.Y
        self.vrai = lire(X, Y)
        h = lisser(self.vrai, 13)
        # Le fond de la vallée descend doucement vers le lac : la ville n'est ni dans un trou, ni sur une bosse.
        fond = 279.5 + 0.0042 * X - 0.004 * np.minimum(Y, 260)
        ville = doux(470, 300, np.hypot((X - 90) * 0.8, Y - 10))
        h = h * (1 - ville) + fond * ville
        h += 0.3 * bruit(X, Y, 60, 3) + 0.8 * bruit(X, Y, 170, 5) * (1 - ville)
        self.h = self._eperon(h)
        for t in plan.TERRASSES:
            self.aplanir(t["contour"], t["niveau"], 5)
        self._riviere()
        # Au bord du site, le terrain redevient le vrai relief : le lointain le prolonge sans marche.
        bord = doux(820, 985, np.maximum(np.abs(X), np.abs(Y)))
        self.h = self.h * (1 - bord) + self.vrai * bord

    def _eperon(self, h):
        """Un dos qui part du coteau sud et finit en falaises : la paroi tombe des trois cinquièmes, l'éboulis fait le reste."""
        X, Y = self.X, self.Y
        d, t = distance_a(X, Y, plan.AXE_DE_L_EPERON)
        large = 57 - 10 * t + 10 * bruit(X, Y, 41, 11) + 5 * bruit(X, Y, 17, 12)
        x0, y0 = plan.AXE_DE_L_EPERON[0]
        pied = float(h[int((y0 + DEMI) / PAS), int((x0 + DEMI) / PAS)])
        dessus = pied + (plan.NIVEAU_DU_CHATEAU - pied) * doux(0.0, 0.6, t) + 0.6 * bruit(X, Y, 40, 13)
        e = d - large
        paroi = 11 + 5 * bruit(X, Y, 28, 16)
        eboulis = 0.4 * (1 - np.clip((e - paroi) / (36 + 8 * bruit(X, Y, 50, 14)), 0, 1)) ** 1.4
        chute = np.where(e <= 0, 1, np.where(e < paroi, 1 - 0.6 * doux(0, 1, e / paroi), eboulis))
        h = np.where(dessus > h, h + (dessus - h) * chute, h)
        # La cour du château est plane, et un fossé la coupe du dos de l'éperon.
        cour = doux(80, 61, np.hypot((X + 249) * 1.2, (Y + 152) * 0.8))
        h = h * (1 - cour) + plan.NIVEAU_DU_CHATEAU * cour
        f = plan.FOSSE
        fosse = doux(f["largeur"] / 2 + 1.5, f["largeur"] / 2 - 4, np.abs(Y - f["y"])) * doux(120, 60, np.abs(X + 250))
        return np.where(fosse > 0, np.minimum(h, h * (1 - fosse) + f["fond"] * fosse), h)

    def aplanir(self, contour, niveau, talus):
        dedans = dans_le_polygone(self.X, self.Y, contour)
        d, _ = distance_a(self.X, self.Y, [*contour, contour[0]])
        poids = np.where(dedans, 1.0, doux(talus, 2, d))
        self.h = self.h * (1 - poids) + niveau * poids

    def _riviere(self):
        axe = le_long(plan.EAU, 10)
        d, t = distance_a(self.X, self.Y, axe)
        brut = np.array([self.lire(x, y) for x, y in axe])
        # L'eau ne remonte jamais : elle prend le plus bas de ce qu'elle a déjà traversé.
        eau = np.minimum.accumulate(lisser(brut[None, :], 12, (1,))[0]) - 3.2 - np.linspace(0, 1.5, len(brut))
        self.eau = np.column_stack([axe, eau])
        niveau = np.interp(t, np.linspace(0, 1, len(eau)), eau)
        demi = plan.LARGEUR_EAU / 2 + 1.8 * bruit(self.X, self.Y, 55, 21)
        berge = np.clip((d - demi) / 11, 0, 1)
        profil = np.where(d < demi, niveau - 1.6 * doux(demi, demi - 5, d), niveau + (np.maximum(self.h, niveau + 0.4) - niveau) * berge ** 0.8)
        self.h = np.where(d < demi + 11, profil, self.h)

    def coucher(self, axe, largeur, niveaux=None, bord=9.0):
        """Couche un chemin : son profil en long se lisse, et le terrain le rejoint sur ses bords."""
        d, t = distance_a(self.X, self.Y, axe)
        if niveaux is None:
            niveaux = lisser(np.array([self.lire(x, y) for x, y in axe])[None, :], 6, (1,))[0]
        z = np.interp(t, np.linspace(0, 1, len(niveaux)), niveaux)
        poids = doux(largeur / 2 + bord, largeur / 2 + 1.0, d)
        self.h = self.h * (1 - poids) + z * poids
        return niveaux

    def rouvrir_sous_le_pont(self, x):
        """Le chemin a comblé la rivière en la traversant : elle repasse."""
        d, t = distance_a(self.X, self.Y, self.eau[:, :2])
        lit = np.interp(t, np.linspace(0, 1, len(self.eau)), self.eau[:, 2])
        demi = plan.LARGEUR_EAU / 2
        self.h = np.where(np.abs(self.X - x) >= 16, self.h, np.where(d < demi, lit - 1.4, np.where(d < demi + 6.5, np.minimum(self.h, lit + (d - demi) * 0.45), self.h)))

    def lire(self, x, y):
        h = self.h
        u, v = np.clip((x + DEMI) / PAS, 0, h.shape[1] - 1.001), np.clip((y + DEMI) / PAS, 0, h.shape[0] - 1.001)
        i, j = int(u), int(v)
        fu, fv = u - i, v - j
        return float((h[j, i] * (1 - fu) + h[j, i + 1] * fu) * (1 - fv) + (h[j + 1, i] * (1 - fu) + h[j + 1, i + 1] * fu) * fv)

    def pente(self):
        gy, gx = np.gradient(self.h, PAS)
        return np.hypot(gx, gy)


class Occupation:
    """Une image de ce qui est pris, à cinquante centimètres : chemins, eau, maisons, ouvrages."""

    def __init__(self):
        self.n = int(2 * DEMI / RESOLUTION)
        self.image = Image.new("L", (self.n, self.n), 0)
        self.trait = ImageDraw.Draw(self.image)

    def _px(self, p):
        return ((p[0] + DEMI) / RESOLUTION, (p[1] + DEMI) / RESOLUTION)

    def ligne(self, points, largeur):
        q = [self._px(p) for p in points]
        self.trait.line(q, fill=255, width=max(1, round(largeur / RESOLUTION)), joint="curve")
        r = largeur / RESOLUTION / 2
        for x, y in q:
            self.trait.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def polygone(self, points):
        self.trait.polygon([self._px(p) for p in points], fill=255)

    def libre(self, points):
        q = np.array([self._px(p) for p in points])
        x0, y0 = (int(v) for v in np.maximum(np.floor(q.min(0)), 0))
        x1, y1 = (int(v) for v in np.minimum(np.ceil(q.max(0)) + 1, self.n))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return False
        masque = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(masque).polygon([(a - x0, b - y0) for a, b in q], fill=255)
        return not np.any(np.asarray(self.image.crop((x0, y0, x1, y1))) & np.asarray(masque))


# ---------- Les lots ----------

def emprise(a, b, profondeur, avant=0.0):
    """Le rectangle derrière la façade a→b, vue de la rue de gauche à droite."""
    a, b = np.array(a, float), np.array(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    n = np.array([-d[1], d[0]])
    return [a + n * avant, b + n * avant, b + n * profondeur, a + n * profondeur]


def retrecir(q, marge):
    c = np.mean(q, 0)
    return [c + (p - c) * max(0.0, 1 - marge / max(1e-6, np.linalg.norm(p - c))) for p in np.array(q)]


def enfoncement(p, q):
    """De combien de mètres deux quadrilatères convexes s'enfoncent l'un dans l'autre ; 0 s'ils se touchent ou s'évitent."""
    p, q, mini = np.array(p), np.array(q), 1e9
    for r in (p, q):
        for a, b in zip(r, np.roll(r, -1, 0)):
            n = np.array([a[1] - b[1], b[0] - a[0]]) / np.linalg.norm(b - a)
            u, v = p @ n, q @ n
            mini = min(mini, min(u.max(), v.max()) - max(u.min(), v.min()))
    return max(0.0, mini)


def mitoyennes(l, m):
    """Vrai si les deux façades se suivent et partagent un coin."""
    return min(np.linalg.norm(l["b"] - m["a"]), np.linalg.norm(l["a"] - m["b"])) < 0.05


def serree(l):
    """L'emprise de la maison, ses deux coins du fond rapprochés de ce que ses voisines lui prennent."""
    a, b, c, d = emprise(l["a"], l["b"], l["p"])
    u = (b - a) / np.linalg.norm(b - a)
    return [a, b, c - u * l["serre_b"], d + u * l["serre_a"]]


def serrer(lots):
    """Le mur commun de deux mitoyennes qui se croisent au fond passe entre elles : chacune y perd la moitié de ce qu'elles s'enfoncent."""
    for l in lots:
        l["serre_a"] = l["serre_b"] = 0.0
    for i, l in enumerate(lots):
        for m in lots[:i]:
            if np.hypot(*(l["corps"] - m["corps"])) < 16 and mitoyennes(l, m):
                gauche = np.linalg.norm(l["a"] - m["b"]) < 0.05
                while (perdu := enfoncement(serree(l), serree(m))) > 0.001:
                    l["serre_a" if gauche else "serre_b"] += perdu / 2 + 0.01
                    m["serre_b" if gauche else "serre_a"] += perdu / 2 + 0.01
                # Trois centimètres de jeu : arrondis au centimètre, les deux murs ne se croisent jamais.
                l["serre_a" if gauche else "serre_b"] += 0.03
                m["serre_b" if gauche else "serre_a"] += 0.03


def fronts(traces):
    """Les lignes de façade, du cœur vers les faubourgs : nom, axe, recul depuis l'axe, côtés, quartier, rang de la rue, portée."""
    place = plan.PLACE
    lignes = [("Place Saint-Léger", np.array([a, b], float), 0.3, (-1,), "bourg", 0, None) for a, b in zip(place, place[1:] + place[:1])]
    for r in traces:
        if r["sorte"] in ("principale", "ruelle") and r["nom"] not in plan.DU_VILLAGE and "Terrasse" not in r["nom"]:
            lignes.append((r["nom"], r["axe"], r["largeur"] / 2 + 0.35, (-1, 1), "bourg", 0 if r["sorte"] == "principale" else 1, None))
    lignes += [(r["nom"], r["axe"], r["largeur"] / 2 + 1.6, (-1, 1), "village", 1, 400) for r in traces if r["nom"] in plan.DU_VILLAGE]
    lignes += [(r["nom"], r["axe"], r["largeur"] / 2 + 1.4, (-1, 1), "faubourg", 1, plan.FAUBOURGS[r["nom"]]) for r in traces if r["nom"] in plan.FAUBOURGS]
    lignes += [(r["nom"], r["axe"], r["largeur"] / 2 + 0.8, (1,), "terrasse", 1, None) for r in traces if "Terrasse" in r["nom"]]
    return lignes


def lotir(terrain, occupation, traces, tirage):
    """Range des lots le long des rues, mitoyens par suites, avec des passages ; puis donne à chacun la cour qui reste derrière."""
    lots, pente, sol = [], terrain.pente(), occupation.image.copy()
    chaussees = []  # chaque bout de rue tel qu'il sera publié : son milieu, sa demi-longueur, son emprise élargie d'une main
    for r in traces:
        axe = np.array(simplifier(np.column_stack([r["axe"], r["z"]])))[:, :2]
        for a, b in zip(axe, axe[1:]):
            d = (b - a) / np.linalg.norm(b - a)
            n = np.array([-d[1], d[0]]) * (r["largeur"] / 2 + 0.1)
            chaussees.append(((a + b) / 2, float(np.linalg.norm(b - a)) / 2, [a - n, b - n, b + n, a + n]))

    # La pente d'une case, comme le moteur la juge : deux fois la montée moyenne entre ses coins, sur les décimètres publiés.
    h = np.round(terrain.h * 10)
    a, b, c, d = h[:-1, :-1], h[:-1, 1:], h[1:, :-1], h[1:, 1:]
    case = np.hypot(b - a + d - c, c - a + d - b) / (20 * PAS)

    def raide(q, limite):
        c = np.mean(q, 0)
        i, j = int(round((c[0] + DEMI) / PAS)), int(round((c[1] + DEMI) / PAS))
        tour = [p + (r - p) * t for p, r in zip(q, np.roll(q, -1, 0)) for t in np.linspace(0, 1, 9)]
        return pente[max(0, j - 1):j + 2, max(0, i - 1):i + 2].max() > limite or max(case[int((y + DEMI) // PAS), int((x + DEMI) // PAS)] for x, y in tour) > PENTE_MAX - 0.01

    for nom, axe, recul, cotes, quartier, rang, portee in fronts(traces):
        longs = abscisses(axe)
        bout = longs[-1] if portee is None else min(longs[-1], portee)
        serre = quartier in ("bourg", "terrasse")
        for cote in cotes:
            def au(s):
                s = min(max(s, 0.0), longs[-1])
                p, q, r = (np.array([np.interp(min(max(v, 0.0), longs[-1]), longs, axe[:, k]) for k in (0, 1)]) for v in (s, s + 1, s - 1))
                d = (q - r) / np.linalg.norm(q - r)
                return p + np.array([-d[1], d[0]]) * cote * recul
            s, suite, passage = 0.6, 0, tirage.randint(4, 8)
            while s < bout - 5.5:
                loin = float(np.hypot(*(au(s) - (5, 0))))
                if serre:
                    largeur = tirage.choice((6.0, 6.0, 7.5, 7.5, 7.5, 9.0)) + tirage.uniform(-0.3, 0.5)
                    p = tirage.uniform(8.6, 11.2) if loin < 170 else tirage.uniform(8.0, 9.6)
                else:
                    largeur, p = tirage.choice((7.5, 9.0, 9.0, 10.5)) + tirage.uniform(-0.3, 0.4), tirage.uniform(7.6, 9.0)
                fin = s + largeur
                for _ in range(4):
                    fin += largeur - float(np.linalg.norm(au(fin) - au(s)))
                if fin > bout - 0.4:
                    break
                a, b = (au(s), au(fin)) if cote > 0 else (au(fin), au(s))
                q = emprise(a, b, p)
                corps = np.mean(q, 0)
                dedans = bool(dans_le_polygone(np.array(corps[0]), np.array(corps[1]), plan.MURS))
                # L'image dit ce qui est pris avant tout lot ; entre deux lots, on mesure : deux mitoyennes se touchent vraiment.
                bon = occupation.libre(retrecir(emprise(a, b, p + (1.2 if serre else 3.0)), 0.4)) and dedans == serre and not raide(q, 0.17 if serre else 0.24)
                bon = bon and not any(np.hypot(*(corps - c)) < 12 + r and enfoncement(q, chaussee) > 0 for c, r, chaussee in chaussees)
                # Deux mitoyennes d'une rue courbe se serrent au fond, de quatre-vingts centimètres au plus ; toute autre rencontre se refuse.
                bon = bon and not any(np.hypot(*(corps - l["corps"])) < 16 and enfoncement(q, emprise(l["a"], l["b"], l["p"])) > (0.8 if mitoyennes({"a": a, "b": b}, l) else 0.005) for l in lots)
                if not bon:
                    s, suite = s + 1.5, 0
                    continue
                lots.append({"a": a, "b": b, "p": p, "corps": corps, "quartier": quartier, "loin": loin, "rang_rue": rang})
                suite, s = suite + 1, fin
                if quartier == "bourg" and suite >= passage:
                    s, suite, passage = s + tirage.uniform(2.2, 3.4), 0, tirage.randint(4, 8)
                elif not serre:
                    s += tirage.uniform(3.5, 11.0)
    # Les cours poussent toutes ensemble, un mètre à la fois, jusqu'à buter contre une rue, un mur, une maison ou une autre cour ;
    # le long d'une rue courbe, deux cours voisines se frôlent de quelques décimètres.
    dur = Occupation()
    dur.image.paste(sol)
    voisins = [[k for k, l in enumerate(lots) if k != i and np.hypot(*(l["corps"] - lots[i]["corps"])) < 62] for i in range(len(lots))]
    for l in lots:
        l["fond"] = l["p"]
    pousse = list(range(len(lots)))
    while pousse:
        reste = []
        for i in pousse:
            l = lots[i]
            if l["fond"] + 1 - l["p"] > (19 if l["quartier"] in ("bourg", "terrasse") else 27) or not dur.libre(retrecir(emprise(l["a"], l["b"], l["fond"] + 1.4, l["fond"] - 0.5), 0.3)):
                continue
            q = emprise(l["a"], l["b"], l["fond"] + 1)
            if all(enfoncement(q, emprise(lots[k]["a"], lots[k]["b"], lots[k]["fond"])) <= 0.75 for k in voisins[i]):
                l["fond"] += 1
                reste.append(i)
        pousse = reste
    return lots


def zone_de(l):
    """Le rang du quartier où se tient la maison d'un lot."""
    c = np.mean(emprise(l["a"], l["b"], l["p"]), 0)
    for k, (_nom, _classe, contour) in enumerate(plan.ZONES):
        if dans_le_polygone(np.array(c[0]), np.array(c[1]), contour):
            return k
    raise ValueError(f"un lot hors de tout quartier, en ({c[0]:.0f}, {c[1]:.0f})")


def peupler(lots, tirage):
    """Dit de chaque lot ce qu'il porterait : son quartier, son niveau, ses étages, son usage, ses foyers, et dans quel ordre il se bâtit.

    La classe du quartier fait la maison (`plan.CLASSES`) ; à classe égale, la plus riche donne sur une grande rue ou touche aux riches."""
    for l in lots:
        c = np.mean(emprise(l["a"], l["b"], l["p"]), 0)
        largeur = float(np.linalg.norm(l["b"] - l["a"]))
        l["zone"] = zone_de(l)
        classe, sien = plan.CLASSES[plan.ZONES[l["zone"]][1]], random.Random(f"maison en {c[0]:.1f}, {c[1]:.1f}")
        grande, serre = l["rang_rue"] == 0, l["quartier"] in ("bourg", "terrasse")
        # Le rang d'un lot est sa clé dans une partie enregistrée : cette suite de tirages, dont l'ordre dépend, ne change pas, même là
        # où plus rien ne la lit. Ce que porte un lot a ses propres tirages.
        for _ in range(3 if serre else 2):
            tirage.random()
        if tirage.random() >= (0.62 if grande else 0.22) and serre:
            tirage.random()
        # Un rang de fortune entre 0 et 1, le même pour des voisines à un tirage près : les maisons riches se tiennent par pâtés.
        fortune = sien.random() * 0.7 + 0.3 * (0.5 + 0.5 * float(bruit(c[0], c[1], 38, 73))) + (0.09 if grande else -0.03)
        l["fortune"] = fortune
        haut, haute, metier = sien.random(), sien.random(), sien.random()
        l["etages"] = 0 if haut < classe["bas"] else 2 if haute < classe["haut"] else 1
        l["usage"] = "echoppe" if metier < classe["echoppes"][grande] else "etable" if sien.random() < classe["etables"] else "logis"
        l["serres"] = classe["foule"] * tirage.uniform(0.85, 1.15)
        l["pignon"] = bool(largeur < 8.2 and tirage.random() < 0.72)
        # Les quartiers se remplissent par taches, du centre vers les murs : les lots vides se touchent.
        tache = float(bruit(c[0], c[1], 44, 71)) + 0.5 * float(bruit(c[0], c[1], 19, 72))
        l["ordre"] = {"bourg": l["loin"] / 330 - 0.42 * tache + tirage.uniform(0, 0.2), "village": 0.35 + tirage.uniform(0, 0.42),
                      "faubourg": 0.62 + tirage.uniform(0, 0.4), "terrasse": 9 + tirage.random()}[l["quartier"]]
    # Dans chaque quartier, les plus fortunés tiennent les belles maisons, à la part que dit leur classe.
    for k, (_nom, classe, _contour) in enumerate(plan.ZONES):
        siens = sorted((l for l in lots if l["zone"] == k), key=lambda l: l["fortune"])
        pauvres, moyens, _riches = plan.CLASSES[classe]["niveaux"]
        for rang, l in enumerate(siens):
            part = (rang + 0.5) / len(siens)
            l["niveau"] = 1 if part < pauvres else 2 if part < pauvres + moyens else 3
            if l["niveau"] == 1:
                l["etages"] = min(1, l["etages"])
            largeur = float(np.linalg.norm(l["b"] - l["a"]))
            l["foyers"] = max(1, round((largeur * l["p"]) / 29 * (1 + 0.62 * l["etages"]) * (1.0 if l["quartier"] == "bourg" else 0.62) * l["serres"]))
    lots.sort(key=lambda l: l["ordre"])


# ---------- Le site ----------

def boiser(terrain, traces, lots):
    """Le couvert de bois, de 0 à 9 par case de vingt mètres : les versants, le bord de l'eau, les bosquets ; jamais un champ ni une cour."""
    c = np.arange(-DEMI + PAS_DU_COUVERT / 2, DEMI, PAS_DU_COUVERT)
    X, Y = np.meshgrid(c, c)
    rangs = np.round((Y + DEMI) / PAS).astype(int), np.round((X + DEMI) / PAS).astype(int)
    h, pente = terrain.h[rangs], terrain.pente()[rangs]
    grand, petit = bruit(X, Y, 210, 31), bruit(X, Y, 62, 32)
    bois = doux(-0.25, 0.55, grand * 0.7 + petit * 0.45 + 2.6 * (pente - 0.13) + 0.012 * (h - 300) + 0.55 * doux(430, 900, np.hypot(X - 60, Y - 60)))
    bosquet = doux(0.62, 0.8, 0.5 + 0.5 * bruit(X, Y, 78, 33)) * 0.55
    rive = doux(34, 14, distance_a(X, Y, terrain.eau[:, :2])[0]) * (0.45 + 0.35 * petit)
    bois = np.maximum(np.maximum(bois, bosquet), rive)
    for _, contour in plan.CHAMPS:
        d, _t = distance_a(X, Y, [*contour, contour[0]])
        bois *= np.where(dans_le_polygone(X, Y, contour), 0, doux(4, 22, d))
    murs = plan.MURS_AGRANDIS
    ville = np.where(dans_le_polygone(X, Y, murs), 0, doux(10, 60, distance_a(X, Y, [*murs, murs[0]])[0]))
    chateau = doux(74, 104, np.hypot((X + 250) * 1.1, (Y + 160) * 0.8))
    bois *= np.minimum(ville, chateau)
    for r in traces:
        bois *= doux(6, 20, distance_a(X, Y, r["axe"])[0])
    for l in lots:
        m = np.mean(emprise(l["a"], l["b"], l["fond"]), 0)
        bois *= doux(18, 40, np.hypot(X - m[0], Y - m[1]))
    return ["".join(str(int(v)) for v in ligne) for ligne in np.clip(np.round(bois * 9), 0, 9)]


def voisins_de_la_cellule():
    """Les cellules voisines par terre et la direction de chacune, lues sur la carte figée."""
    carte = json.loads((DEPOT / "jeu" / "data" / "world-1400.json").read_text(encoding="utf-8"))
    cellules = {c["cell_id"]: c for c in carte["cellules"]}
    ici, directions = cellules[CELLULE]["centroid"], {}
    for arete in carte["adjacence"]:
        if arete.get("kind") == "land-land" and CELLULE in (arete["a"], arete["b"]):
            autre = arete["b"] if arete["a"] == CELLULE else arete["a"]
            la = cellules[autre]["centroid"]
            directions[autre] = math.atan2(la["y_m"] - ici["y_m"], la["x_m"] - ici["x_m"])
    return directions


def routes_des_voisines(traces):
    """Chaque voisine part par le chemin dont le bout est le plus près de sa direction."""
    bouts = {r["nom"]: math.atan2(r["axe"][-1][1], r["axe"][-1][0]) for r in traces if max(abs(r["axe"][-1])) > DEMI - 5}
    vers = {}
    for cellule, angle in sorted(voisins_de_la_cellule().items()):
        choix = min(bouts, key=lambda nom: (round(abs((bouts[nom] - angle + math.pi) % (2 * math.pi) - math.pi), 6), nom))
        vers.setdefault(choix, []).append(cellule)
    return vers


def ecrire(document):
    """Une ligne par rangée de relief, par rue et par lot : un changement se lit dans un diff."""
    def court(v):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))

    def en_lignes(v, retrait):
        return "[\n" + retrait + (",\n" + retrait).join(court(e) for e in v) + "]" if isinstance(v, list) and v and isinstance(v[0], (list, dict, str)) else court(v)
    parties = []
    for cle, v in document.items():
        corps = "{\n" + ",\n".join(f" {court(k)}:{en_lignes(w, '  ')}" for k, w in v.items()) + "}" if isinstance(v, dict) else en_lignes(v, " ")
        parties.append(f"{court(cle)}:{corps}")
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text("{\n" + ",\n".join(parties) + "\n}\n", encoding="utf-8", newline="\n")


def fabriquer(image=None):
    tirage = random.Random(1400)
    lire = charger_le_relief()
    terrain, occupation = Terrain(lire), Occupation()
    traces = []
    for nom, sorte, largeur, points in plan.RUES:
        axe, niveaux = le_long(points), None
        if sorte == "montee":
            # La montée part de la rue et arrive au fossé du château, d'une pente égale ; le pont fait le reste.
            haut = plan.NIVEAU_DU_CHATEAU
            niveaux = np.interp(abscisses(axe) / abscisses(axe)[-1], [0, 0.86, 1], [terrain.lire(*axe[0]), haut, haut])
        elif sorte == "sentier":
            niveaux = np.full(len(axe), plan.NIVEAU_DU_CHATEAU)  # dans la cour, tout est plat
        traces.append({"nom": nom, "sorte": sorte, "largeur": largeur, "axe": axe, "z": terrain.coucher(axe, largeur, niveaux, 5.0 if sorte == "montee" else 9.0)})
    terrain.aplanir(plan.PLACE, float(np.mean([terrain.lire(*p) for p in plan.PLACE])), 10)
    rives = terrain.lire(-30, 243), terrain.lire(-30, 291)
    terrain.rouvrir_sous_le_pont(-30)
    ponts = [{"nom": "Pont de la Leysse", "x": -30.0, "y": 266.5, "cap": 270.0, "arches": 3, "z": round(max(rives) + 0.5, 2)}]

    occupation.polygone(plan.PLACE)
    for r in traces:
        occupation.ligne(r["axe"], r["largeur"] + 0.3)
    occupation.ligne(terrain.eau[:, :2], plan.LARGEUR_EAU + 14)
    occupation.ligne(plan.MURS, 9.0)
    for _, (x, y) in plan.PORTES:
        occupation.polygone(rectangle(x, y, 0, 18, 18))
    for c in plan.COMMUNS:
        occupation.polygone(rectangle(c["x"], c["y"], c["cap"], *plan.tailles(c), 1.6))
    lots = lotir(terrain, occupation, traces, tirage)
    peupler(lots, tirage)
    serrer(lots)
    vers = routes_des_voisines(traces)

    h = np.round(terrain.h * 10).astype(int)
    bas = int(h.min())

    def quartier(r):
        return "forteresse" if r["sorte"] in ("montee", "sentier") else "village" if r["nom"] in plan.DU_VILLAGE else "campagne" if r["sorte"] == "chemin" else "bourg"
    enceintes = (("Les murs de 1400", plan.MURS, plan.PORTES), ("Les faubourgs dans les murs", plan.MURS_AGRANDIS, plan.PORTES_AGRANDIES))
    ecrire({
        "description": "Le site de Chambéry vers 1400, figé par 3d/local3d/montagne/site_de_chambery.py. Repère du plan : x vers l'est, y vers le nord, en mètres depuis la place Saint-Léger. Le grand relief est réel (SRTM) ; l'éperon, les rues et les lots sont plausibles (niveau 2).",
        "cell_id": CELLULE, "nom": "Chambéry",
        # À partir de combien de foyers la ville a son village, ses murs, sa forteresse ; et jusqu'où, autour de la place, on compte le sol à bâtir.
        "seuils": {"village": 700, "enceinte": 500, "forteresse": 350}, "pente_max": PENTE_MAX, "rayon_a_batir_m": 620,
        "relief": {"coin": [-DEMI, -DEMI], "pas": PAS, "cote": len(h), "bas_dm": bas, "lignes": [[int(l[0]) - bas, *(int(v) for v in np.diff(l))] for l in h]},
        "couvert": {"coin": [-DEMI, -DEMI], "pas": PAS_DU_COUVERT, "bois_des": 4, "lignes": boiser(terrain, traces, lots)},
        "carriere": plan.CARRIERE,
        "eau": {"nom": "La Leysse", "largeur_m": plan.LARGEUR_EAU, "berge_m": 6, "axe": [arrondir(p) for p in terrain.eau]},
        "place": [arrondir(p) for p in plan.PLACE],
        "rues": [{"nom": r["nom"], "sorte": r["sorte"], "quartier": quartier(r), "largeur_m": r["largeur"], "vers": vers.get(r["nom"], []),
                  "axe": simplifier(np.column_stack([r["axe"], r["z"]]))} for r in traces],
        "ponts": ponts,
        "enceintes": [{"nom": n, "contour": [arrondir(p) for p in m], "portes": [{"nom": q, "x": x, "y": y} for q, (x, y) in p]} for n, m, p in enceintes],
        "forteresse": plan.FORTERESSE,
        "zones": [{"nom": n, "classe": c, "contour": [arrondir(p) for p in q]} for n, c, q in plan.ZONES],
        "terrasses": [{**t, "contour": [arrondir(p) for p in t["contour"]]} for t in plan.TERRASSES],
        "communs": [{**c, "rayon_m": round(math.hypot(*plan.tailles(c)) / 2, 1), "z": round(terrain.lire(c["x"], c["y"]), 2)} for c in plan.COMMUNS],
        "champs": [{"culture": k, "contour": [arrondir(p) for p in c]} for k, c in plan.CHAMPS],
        "lots": {"champs": ["ax", "ay", "bx", "by", "profondeur_m", "fond_m", "quartier", "foyers", "niveau", "etages", "usage", "pignon", "serre_a", "serre_b", "zone"],
                 "lignes": [[*arrondir(l["a"]), *arrondir(l["b"]), round(l["p"], 2), round(l["fond"], 2), l["quartier"], l["foyers"], l["niveau"], l["etages"], l["usage"], int(l["pignon"]), round(l["serre_a"], 2), round(l["serre_b"], 2), l["zone"]] for l in lots]},
    })

    # Le lointain : le vrai relief, au seizième de mètre, sur seize bits.
    c = ((np.arange(LOIN_COTE) + 0.5) / LOIN_COTE * 2 - 1) * LOIN_DEMI
    X, Y = np.meshgrid(c, c[::-1])
    LOINTAIN.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(np.round(lire(X, Y) * 16), 0, 65535).astype(np.uint16)).save(LOINTAIN)

    cumul = np.cumsum([l["foyers"] for l in lots])
    batis = int(np.searchsorted(cumul, FOYERS_SERVIS)) + 1
    compte = {q: (sum(1 for l in lots[:batis] if l["quartier"] == q), sum(1 for l in lots if l["quartier"] == q)) for q in ("bourg", "faubourg", "village", "terrasse")}
    print(f"SITE {len(lots)} lots, {int(cumul[-1])} foyers au plus ; {FOYERS_SERVIS} foyers en bâtissent {batis} ; bâtis sur lots, par quartier : {compte} ; "
          f"{SORTIE.stat().st_size // 1024} Ko ; lointain {LOINTAIN.stat().st_size // 1024} Ko ; routes {vers}")
    if image:
        dessiner(image, terrain, traces, lots, batis)


def dessiner(chemin, terrain, traces, lots, batis):
    """Le plan vu de dessus, sur le relief ombré ; un mètre par point."""
    demi = 640
    gy, gx = np.gradient(terrain.h, PAS)
    ombre = np.clip(0.62 + (gx * 0.7 - gy * 0.7) * 0.9, 0.05, 1)
    rgb = np.stack([ombre * 0.92, ombre * 0.97, ombre * 0.85], -1)
    rgb[np.abs((terrain.h / 5) % 1 - 0.5) > 0.44] *= 0.8
    fond = Image.fromarray((rgb[::-1] * 255).astype(np.uint8)).resize((2 * DEMI,) * 2, Image.BICUBIC).crop((DEMI - demi, DEMI - demi, DEMI + demi, DEMI + demi))
    d = ImageDraw.Draw(fond)

    def P(p):
        return (float(p[0]) + demi, demi - float(p[1]))
    for j, ligne in enumerate(boiser(terrain, traces, lots)):
        for i, v in enumerate(ligne):
            x, y = P((-DEMI + (i + 0.5) * PAS_DU_COUVERT, -DEMI + (j + 0.5) * PAS_DU_COUVERT))
            r = int(v) * 1.1
            if r > 1:
                d.ellipse([x - r, y - r, x + r, y + r], fill=(58, 92, 52))
    for _, c in plan.CHAMPS:
        d.polygon([P(p) for p in c], fill=(196, 178, 120))
    d.line([P(p) for p in terrain.eau], fill=(92, 132, 168), width=int(plan.LARGEUR_EAU))
    d.polygon([P(p) for p in plan.PLACE], fill=(224, 208, 176))
    for r in traces:
        d.line([P(p) for p in r["axe"]], fill=(222, 204, 168), width=max(1, round(r["largeur"])))
    for l in lots:
        d.polygon([P(p) for p in emprise(l["a"], l["b"], l["fond"])], outline=(120, 140, 96))
    for i, l in enumerate(lots):
        d.polygon([P(p) for p in emprise(l["a"], l["b"], l["p"])], fill=((150, 110, 74), (178, 84, 62), (92, 104, 130))[l["niveau"] - 1] if i < batis else (120, 190, 110), outline=(60, 40, 30))
    d.line([P(p) for p in plan.MURS], fill=(70, 70, 76), width=4)
    d.line([P(p) for p in plan.MURS_AGRANDIS], fill=(150, 150, 160), width=1)
    for _, p in plan.PORTES:
        x, y = P(p)
        d.rectangle([x - 5, y - 5, x + 5, y + 5], fill=(40, 40, 44))
    for t in plan.TERRASSES:
        d.polygon([P(p) for p in t["contour"]], outline=(30, 130, 40), width=2)
    for f in plan.FORTERESSE["ouvrages"]:
        if "points" in f:
            d.line([P(p) for p in f["points"]], fill=(80, 60, 110), width=3)
        else:
            x, y = P((f["x"], f["y"]))
            d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(110, 60, 140))
    for c in plan.COMMUNS:
        d.polygon([P(p) for p in rectangle(c["x"], c["y"], c["cap"], *plan.tailles(c))], fill=(200, 60, 40))
    fond.save(chemin)


if __name__ == "__main__":
    analyse = argparse.ArgumentParser()
    analyse.add_argument("--plan")
    fabriquer(analyse.parse_args().plan)
