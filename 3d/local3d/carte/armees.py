"""Modèle dans Blender les soldats, les tentes et les engins que la carte pose là où le monde a une armée.

    blender -b -Y -P 3d/local3d/carte/armees.py                                   les deux fichiers, dans Unity
    blender -b -Y -P 3d/local3d/carte/armees.py -- --apercu <dossier>             et deux vues : tous les modèles, puis leurs dessins à la plume
    blender -b -Y -P 3d/local3d/carte/armees.py -- --sec --apercu <dossier>       les vues seules, sans rien écrire dans Unity

Ce sont des figurines, pas des portraits : une tête grosse, des armes épaisses, pour qu'un homme de cinquante pixels se lise encore. Un modèle se dit en
mètres, x vers la droite, y vers le haut, z devant lui, le pied à l'origine. Chaque sommet dit sa couleur, le jour qui l'atteint, et ce qu'il est :

    0 la couleur telle quelle   1 du métal   2 la livrée, que Unity teint à la couleur du pays   3 l'écu et 4 la bannière, où Unity met ses armes
    5 une étoffe à la livrée, que le vent agite   6 une flamme

Deux fichiers sortent d'ici :

    armees-de-carte.bytes   les modèles, que la carte dresse de près ; `TroupesDeCarte` en compose les groupes
    armees-de-carte.png     les mêmes, dessinés à la plume pour la carte de papier : une case par groupe ; en haut les couleurs, en bas ce qui prend la livrée
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import struct
import sys
import zlib

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

ICI = Path(__file__).resolve().parent
SORTIE = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D" / "Pont" / "Resources" / "Forge"
SIGNE = b"FAC1"
MAT, METAL, LIVREE, ECU, BANNIERE, ETOFFE, FLAMME = range(7)

ACIER, MAILLE, FER, DORE = (186, 192, 200), (112, 116, 124), (92, 96, 104), (212, 170, 86)
CUIR, SOMBRE, BOIS, VIEUX_BOIS, CORDE = (120, 80, 50), (66, 48, 38), (136, 98, 62), (112, 84, 58), (196, 176, 134)
CHAIR, LIN, GAMBOISON, CHAUSSES, BOTTES = (222, 176, 144), (236, 226, 204), (212, 198, 166), (96, 74, 62), (62, 46, 38)
BAI, CRIN, SABOT, BLANC = (132, 84, 54), (44, 32, 28), (58, 48, 42), (255, 255, 255)
PROPORTION = 1.2      # la hauteur d'un écu pour une largeur, celle de `Blasons`
V = lambda *x: np.array(x, float)


# ---------- Les formes ----------

class Modele:
    """Un modèle : des morceaux, chacun d'une couleur et d'un genre, dont les faces se lissent entre elles tant que l'angle reste sous `lisse` degrés."""

    def __init__(self, nom):
        self.nom, self.morceaux, self.repere = nom, [], np.eye(4)

    # Ce qui suit se pose dans ce repère : une place, puis un cap et une inclinaison, en degrés.
    def placer(self, ou=(0, 0, 0), cap=0.0, penche=0.0, roule=0.0, taille=1.0):
        a, b, c = (math.radians(v) for v in (cap, penche, roule))
        y = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
        x = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
        z = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
        self.repere = np.eye(4)
        self.repere[:3, :3], self.repere[:3, 3] = y @ x @ z * taille, ou
        return self

    def ajouter(self, sommets, faces, couleur, genre=MAT, lisse=50.0, ferme=True, uv=None, souple=None):
        p = np.asarray(sommets, float)
        t = np.array([(f[0], f[k], f[k + 1]) for f in faces for k in range(1, len(f) - 1)], int)
        if ferme and np.einsum("ij,ij->", p[t[:, 0]], np.cross(p[t[:, 1]], p[t[:, 2]])) < 0:
            t = t[:, ::-1]
        p = p @ self.repere[:3, :3].T + self.repere[:3, 3]
        n = len(p)
        c = np.broadcast_to(np.asarray(couleur, float), (n, 3)).copy()
        self.morceaux.append((p, t, c, genre, lisse, np.zeros((n, 2)) if uv is None else np.asarray(uv, float), np.zeros(n) if souple is None else np.asarray(souple, float)))

    def tourne(self, profil, couleur, genre=MAT, n=12, ax=1.0, az=1.0, centre=(0, 0, 0), plis=0, creux=0.0, lisse=50.0, bandes=None, ferme=True, carre=2.0):
        """Un volume tourné autour de la verticale : son profil (rayon, hauteur), du bas vers le haut ou l'inverse. `plis` ondes creusent son premier bord ;
        `bandes` : une couleur et un genre par quartier ; `carre` : 2 pour un tour rond, plus pour un tour aux flancs droits."""
        r = np.array(profil, float)
        m = len(r)
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        reste = np.linspace(1, 0, m)[:, None] ** 1.5
        rayon = r[:, 0:1] * (1 + creux * reste * np.cos(plis * a + 0.6)[None, :]) / (abs(np.cos(a)) ** carre + abs(np.sin(a)) ** carre)[None, :] ** (1 / carre)
        x, z, y = rayon * np.cos(a) * ax + centre[0], rayon * np.sin(a) * az + centre[2], np.repeat(r[:, 1:2], n, 1) + centre[1]
        p = np.stack([x, y, z], -1).reshape(-1, 3)
        faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]
        if ferme:
            if r[0, 0] > 1e-4:
                faces.append(tuple(range(n - 1, -1, -1)))
            if r[-1, 0] > 1e-4:
                faces.append(tuple((m - 1) * n + i for i in range(n)))
        if bandes is None:
            self.ajouter(p, faces, couleur, genre, lisse, ferme)
            return
        # Chaque quartier est un morceau : la couleur y tranche net.
        for k, (teinte, sorte) in enumerate(bandes):
            siennes = [f for f in faces if len(f) == 4 and (f[0] % n) * len(bandes) // n == k]
            self.ajouter(p, siennes, teinte, sorte, lisse, False)

    def boule(self, centre, rayons, couleur, genre=MAT, n=10, m=7):
        r = np.broadcast_to(np.asarray(rayons, float), 3)
        profil = [(math.sin(math.pi * k / (m - 1)) if 0 < k < m - 1 else 0.0, -math.cos(math.pi * k / (m - 1))) for k in range(m)]
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        p = [(q * math.cos(t) * r[0] + centre[0], y * r[1] + centre[1], q * math.sin(t) * r[2] + centre[2]) for q, y in profil for t in a]
        faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]
        self.ajouter(p, faces, couleur, genre, 80.0)

    def tube(self, points, rayons, couleur, genre=MAT, n=7, plat=1.0, lisse=60.0):
        """Un membre, une hampe, une corde : une section ronde le long d'une ligne brisée ; `plat` l'aplatit de côté."""
        q = [V(*p) for p in points]
        r = np.broadcast_to(np.asarray(rayons, float), len(q))
        cotes, p = None, []
        for k, c in enumerate(q):
            sens = (q[min(k + 1, len(q) - 1)] - q[max(k - 1, 0)])
            sens = sens / np.linalg.norm(sens)
            if cotes is None:
                u = np.cross(sens, V(0, 0, 1) if abs(sens[2]) < 0.9 else V(1, 0, 0))
            else:
                u = cotes - sens * np.dot(cotes, sens)
            u = u / np.linalg.norm(u)
            cotes, w = u, np.cross(sens, u)
            p += [c + r[k] * (math.cos(t) * u * plat + math.sin(t) * w) for t in np.linspace(0, 2 * np.pi, n, endpoint=False)]
        faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(len(q) - 1) for i in range(n)]
        self.ajouter(p, [*faces, tuple(range(n - 1, -1, -1)), tuple((len(q) - 1) * n + i for i in range(n))], couleur, genre, lisse)

    def boite(self, centre, cotes, couleur, genre=MAT):
        x, y, z = (V(-0.5, 0.5) * c + o for c, o in zip(cotes, centre))
        p = [(a, b, c) for a in x for b in y for c in z]
        self.ajouter(p, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], couleur, genre, 10.0)

    def lame(self, contour, epais, couleur, genre=METAL):
        """Une plaque découpée dans le plan (x, y), son fil aminci."""
        c = np.array(contour, float)
        m, n = c.mean(0), len(c)
        coeur = m + 0.72 * (c - m)
        p = [(x, y, 0) for x, y in c] + [(x, y, s * epais / 2) for s in (-1, 1) for x, y in coeur]
        faces = [tuple(range(n, 2 * n)), tuple(range(3 * n - 1, 2 * n - 1, -1))]
        for k in range(n):
            s = (k + 1) % n
            faces += [(k, s, n + s, n + k), (s, k, 2 * n + k, 2 * n + s)]
        self.ajouter(p, faces, couleur, genre, 20.0)

    def fondre(self, pieces, couleur, genre=MAT, pas=0.035, lisse=8, triangles=900):
        """Des volumes pétris en un seul : ce qui fait la chair d'une bête."""
        atelier = Modele("")
        pieces(atelier)
        p = np.concatenate([m[0] for m in atelier.morceaux])
        debuts = np.cumsum([0] + [len(m[0]) for m in atelier.morceaux])
        t = np.concatenate([m[1] + d for m, d in zip(atelier.morceaux, debuts)])
        maille = bpy.data.meshes.new("chair")
        maille.from_pydata(p.tolist(), [], t.tolist())
        objet = bpy.data.objects.new("chair", maille)
        bpy.context.scene.collection.objects.link(objet)
        petrir = objet.modifiers.new("petrir", "REMESH")
        petrir.mode, petrir.voxel_size = "VOXEL", pas
        adoucir = objet.modifiers.new("adoucir", "SMOOTH")
        adoucir.factor, adoucir.iterations = 0.6, lisse
        fait = lambda: objet.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        nombre = sum(len(f.vertices) - 2 for f in fait().polygons)
        alleger = objet.modifiers.new("alleger", "DECIMATE")
        alleger.ratio = min(1.0, triangles / nombre)
        bpy.context.view_layer.update()
        faite = fait()
        sommets, faces = [tuple(v.co) for v in faite.vertices], [tuple(f.vertices) for f in faite.polygons]
        bpy.data.objects.remove(objet)
        self.ajouter(sommets, faces, couleur, genre, 80.0)

    # ---------- Ce qu'Unity lit ----------

    def finir(self):
        """Les sommets du modèle, séparés là où une arête est vive : place, normale, couleur, genre, place sur l'image, souplesse, et leurs triangles."""
        sortie, triangles, debut = [], [], 0
        for p, t, c, genre, lisse, uv, souple in self.morceaux:
            normale = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
            aire = np.linalg.norm(normale, axis=1)
            t, normale = t[aire > 1e-9], normale[aire > 1e-9]
            unite = normale / np.linalg.norm(normale, axis=1, keepdims=True)
            # Les sommets d'une même place comptent pour un : une boule se referme sur ses pôles.
            _, meme = np.unique(np.round(p, 5), axis=0, return_inverse=True)
            meme = meme.reshape(-1)
            autour = {}
            for k, f in enumerate(t):
                for s in f:
                    autour.setdefault(meme[s], []).append(k)
            connus, seuil = {}, math.cos(math.radians(lisse))
            for k, f in enumerate(t):
                coin = []
                for s in f:
                    voisines = [v for v in autour[meme[s]] if unite[v] @ unite[k] >= seuil]
                    n = normale[voisines].sum(0)
                    n = n / max(np.linalg.norm(n), 1e-9)
                    cle = (int(s), *np.round(n, 2))
                    if cle not in connus:
                        connus[cle] = debut + len(connus)
                        sortie.append((*p[s], *n, *c[s], genre, *uv[s], souple[s]))
                    coin.append(connus[cle])
                triangles.append(coin)
            debut += len(connus)
        return np.array(sortie), np.array(triangles)


def eclairer(sommets, triangles, rayons=64, portee=1.4):
    """Le jour qui atteint chaque sommet : la part du ciel que ni le modèle ni la terre sous lui n'arrêtent."""
    arbre = BVHTree.FromPolygons([tuple(p) for p in sommets[:, :3]], [tuple(int(i) for i in t) for t in triangles])
    k = np.arange(rayons) + 0.5
    phi, z = np.pi * (1 + 5 ** 0.5) * k, np.sqrt(1 - k / rayons)
    r = np.sqrt(1 - z * z)
    base = np.stack([r * np.cos(phi), r * np.sin(phi), z], 1)
    jour = np.zeros(len(sommets))
    for i, s in enumerate(sommets):
        n = s[3:6]
        u = np.cross(n, V(0, 1, 0) if abs(n[1]) < 0.9 else V(1, 0, 0))
        u /= np.linalg.norm(u)
        w = np.cross(n, u)
        ou = s[:3] + 0.012 * n
        total = 0.0
        for d in base:
            vers = d[0] * u + d[1] * w + d[2] * n
            loin = arbre.ray_cast(tuple(ou), tuple(vers), portee)[3]
            if vers[1] < -1e-3 and ou[1] > 0:
                sol = ou[1] / -vers[1]
                loin = sol if loin is None else min(loin, sol)
            total += 1.0 if loin is None or loin > portee else (loin / portee) ** 0.7
        jour[i] = total / rayons
    return jour


# ---------- Les hommes ----------

def ecu(m, large=0.62, creux=0.09):
    """Un écu, sa face tournée vers z : le haut droit, les flancs, puis deux arcs jusqu'à la pointe, comme `Blasons` les dessine."""
    epaule = PROPORTION - math.sqrt(0.75)
    tour = [(0.5, 0.0), (0.75, 0.0), (1.0, 0.0), (1.0, epaule * 0.6), (1.0, epaule)]
    tour += [(math.cos(a), epaule + math.sin(a)) for a in np.linspace(0, math.pi / 3, 8)[1:]]
    tour += [(1 - x, y) for x, y in tour[-2:0:-1]]
    tour = np.array(tour)
    coeur = V(0.5, 0.46)
    p, uv = [], []
    for part in (0.0, 0.5, 1.0):
        for x, y in tour if part else [coeur]:
            q = coeur + part * (V(x, y) - coeur)
            p.append(((q[0] - 0.5) * large, (PROPORTION * 0.46 - q[1]) * large, creux * (1 - (2 * q[0] - 1) ** 2)))
            uv.append((q[0], 1 - q[1] / PROPORTION))
    n = len(tour)
    faces = [(0, 1 + (k + 1) % n, 1 + k) for k in range(n)] + [(1 + k, 1 + (k + 1) % n, 1 + n + (k + 1) % n, 1 + n + k) for k in range(n)]
    p = np.array(p)
    m.ajouter(p, faces, BLANC, ECU, 80.0, False, uv)
    m.ajouter(p - V(0, 0, 0.05), [f[::-1] for f in faces], VIEUX_BOIS, MAT, 80.0, False)
    m.ajouter(np.concatenate([p[1 + n:], p[1 + n:] - V(0, 0, 0.05)]), [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], FER, METAL, 40.0, False)


def jambes(m, pas=0.0, ecart=0.12, couleur=CHAUSSES, metal=False):
    """Deux jambes ; `pas` : ce que l'une avance quand l'autre recule."""
    for s in (-1, 1):
        d = s * pas
        plie = max(0.0, -d) * 0.5
        m.tube([(s * 0.10, 0.90, 0.0), (s * ecart, 0.50, d * 0.55 + 0.05), (s * ecart, 0.11 + plie * 0.3, d - plie * 0.25)], [0.115, 0.085, 0.062], couleur, METAL if metal else MAT)
        m.boule((s * (ecart + 0.012), 0.06 + plie * 0.3, d + 0.07 - plie * 0.25), (0.075, 0.062, 0.155), ACIER if metal else BOTTES, METAL if metal else MAT, 8, 5)
        if metal:
            m.boule((s * ecart, 0.50, d * 0.55 + 0.075), (0.085, 0.085, 0.075), ACIER, METAL, 8, 5)


def bras(m, cote, coude, main, manche=MAILLE, genre=METAL, gant=ACIER, epaule=True):
    m.tube([(cote * 0.225, 1.42, 0.0), coude, main], [0.088, 0.072, 0.055], manche, genre)
    m.boule(main, 0.068, gant, METAL if gant == ACIER else MAT, 8, 6)
    if epaule:
        m.boule((cote * 0.255, 1.44, 0.0), (0.115, 0.095, 0.115), ACIER, METAL, 9, 6)


def corps(m, couleur=BLANC, genre=LIVREE, ourlet=0.58, ceinture=CUIR, bordure=None):
    """Le torse et sa cotte, serrée à la taille, ample jusqu'au genou."""
    m.tourne([(0.335, ourlet), (0.300, 0.74), (0.245, 0.92), (0.215, 1.02), (0.245, 1.18), (0.265, 1.32), (0.225, 1.45), (0.10, 1.52)], couleur, genre, 14, 1.0, 0.80, plis=7, creux=0.10)
    if bordure:
        m.tourne([(0.345, ourlet - 0.02), (0.335, ourlet + 0.055)], bordure, MAT, 14, 1.01, 0.81, plis=7, creux=0.10, ferme=False)
    m.tourne([(0.232, 0.985), (0.238, 1.055)], ceinture, MAT, 14, 1.01, 0.82)
    m.boule((0.0, 1.02, 0.195), (0.045, 0.045, 0.02), DORE, METAL, 6, 4)


def visage(m, y=1.68):
    m.boule((0, y, 0.015), (0.115, 0.145, 0.125), CHAIR, MAT, 10, 8)


def tete(m, sorte):
    """Ce qui coiffe la tête : un chapel de fer, un bacinet ouvert, un bacinet à visière ou un chaperon à la livrée."""
    camail = [(0.285, 1.40), (0.225, 1.50), (0.150, 1.58), (0.150, 1.70)]
    if sorte == "chapel":
        m.tourne(camail, MAILLE, METAL, 12, 1.0, 0.9)
        visage(m)
        m.tourne([(0.300, 1.715), (0.290, 1.745), (0.172, 1.79), (0.160, 1.87), (0.105, 1.945), (0.0, 1.97)], ACIER, METAL, 14)
    elif sorte == "bacinet":
        m.tourne(camail, MAILLE, METAL, 12, 1.0, 0.9)
        visage(m)
        # Il laisse le visage libre : la nuque et les joues, puis le timbre pointu.
        a = [math.radians(v) for v in range(130, 411, 28)]
        p = [(0.165 * math.cos(t) * k, y, 0.165 * math.sin(t) * k + 0.01) for y, k in ((1.56, 1.02), (1.70, 1.04), (1.80, 1.0)) for t in a]
        m.ajouter(p, [(j * len(a) + i, j * len(a) + i + 1, (j + 1) * len(a) + i + 1, (j + 1) * len(a) + i) for j in range(2) for i in range(len(a) - 1)], ACIER, METAL, 60.0, False)
        m.tourne([(0.172, 1.775), (0.168, 1.83), (0.125, 1.95), (0.050, 2.04), (0.0, 2.07)], ACIER, METAL, 12, centre=(0, 0, 0))
    elif sorte == "visiere":
        m.tourne(camail, MAILLE, METAL, 12, 1.0, 0.9)
        m.tourne([(0.150, 1.54), (0.172, 1.64), (0.172, 1.80), (0.125, 1.94), (0.050, 2.03), (0.0, 2.06)], ACIER, METAL, 12)
        m.tube([(0, 1.70, 0.06), (0, 1.685, 0.17), (0, 1.655, 0.33)], [0.155, 0.115, 0.018], ACIER, METAL, 10)
        m.boite((0, 1.775, 0.165), (0.20, 0.022, 0.05), SOMBRE)
    else:
        visage(m)
        m.tourne([(0.310, 1.38), (0.235, 1.50), (0.150, 1.57), (0.158, 1.68), (0.150, 1.80), (0.090, 1.88), (0.0, 1.90)], BLANC, LIVREE, 12, 1.0, 0.95, centre=(0, 0, -0.035))
        m.tube([(0, 1.86, -0.08), (0, 1.84, -0.22), (0.02, 1.66, -0.27)], [0.075, 0.050, 0.015], BLANC, LIVREE, 7)


def lance(m, x, z, bas, haut, fer="lance", penche=0.0):
    ou = lambda y: (x, y, z + (y - 1.0) * math.tan(math.radians(penche)))
    m.tube([ou(bas), ou(haut)], [0.030, 0.026], BOIS, MAT, 6)
    ici = m.repere.copy()
    p = V(*ou(haut), 1)
    fixe = np.eye(4)
    a = math.radians(penche)
    fixe[:3, :3] = [[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]]
    fixe[:3, 3] = p[:3]
    m.repere = ici @ fixe
    if fer == "lance":
        m.lame([(0, -0.05), (0.030, 0.0), (0.068, 0.12), (0.0, 0.40), (-0.068, 0.12), (-0.030, 0.0)], 0.05, ACIER)
    else:
        # Une hallebarde : le fer, la dague au bout, le bec derrière.
        m.lame([(0.0, -0.42), (0.10, -0.46), (0.27, -0.42), (0.31, -0.22), (0.25, -0.03), (0.10, -0.08), (0.0, -0.10)], 0.045, ACIER)
        m.lame([(-0.035, -0.12), (0.035, -0.12), (0.045, 0.02), (0.0, 0.34), (-0.045, 0.02)], 0.05, ACIER)
        m.lame([(0.0, -0.32), (-0.22, -0.24), (0.0, -0.18)], 0.04, ACIER)
    m.repere = ici


def epee(m, x=-0.27, penche=18.0):
    ici = m.repere.copy()
    a = math.radians(penche)
    fixe = np.eye(4)
    fixe[:3, :3] = [[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]]
    fixe[:3, 3] = (x, 1.02, 0.03)
    m.repere = ici @ fixe
    m.tube([(0, -0.02, 0), (0, -0.80, 0)], [0.036, 0.022], SOMBRE, MAT, 6, 1.5)
    m.boite((0, 0.02, 0), (0.05, 0.035, 0.24), DORE, METAL)
    m.tube([(0, 0.03, 0), (0, 0.17, 0)], [0.022, 0.022], CUIR, MAT, 6)
    m.boule((0, 0.20, 0), 0.038, DORE, METAL, 7, 5)
    m.repere = ici


def piquier(pas):
    m = Modele("piquier" + (" en marche" if pas else ""))
    jambes(m, pas)
    corps(m, ourlet=0.62)
    bras(m, -1, (-0.36, 1.16, 0.06), (-0.22, 1.10, 0.27))
    bras(m, 1, (0.37, 1.17, 0.05), (0.31, 1.24, 0.27))
    lance(m, 0.31, 0.27, 0.12, 3.05, "lance", 4.0 if pas else 0.0)
    tete(m, "chapel")
    epee(m)
    return m


def hallebardier(pas):
    m = Modele("hallebardier" + (" en marche" if pas else ""))
    jambes(m, pas, couleur=ACIER, metal=True)
    corps(m, ourlet=0.70)
    bras(m, -1, (-0.37, 1.18, 0.04), (-0.25, 1.02, 0.26), ACIER)
    bras(m, 1, (0.37, 1.17, 0.05), (0.32, 1.22, 0.27), ACIER)
    lance(m, 0.32, 0.27, 0.10, 2.55, "hallebarde", 5.0 if pas else 0.0)
    tete(m, "bacinet")
    epee(m)
    return m


def homme_a_l_ecu(pas):
    """L'écu au bras, l'épée au côté : c'est à lui que les armes du pays se lisent de près."""
    m = Modele("homme à l'écu" + (" en marche" if pas else ""))
    jambes(m, pas, couleur=MAILLE, metal=True)
    corps(m, ourlet=0.60, bordure=DORE)
    bras(m, -1, (-0.36, 1.20, 0.10), (-0.24, 1.14, 0.30))
    bras(m, 1, (0.38, 1.15, -0.02), (0.36, 0.98, 0.20))
    lance(m, 0.36, 0.20, 0.10, 2.50, "lance", 5.0 if pas else 0.0)
    tete(m, "bacinet")
    ici = m.repere.copy()
    m.placer((-0.20, 1.10, 0.39), -14, -6)
    ecu(m, 0.66)
    m.repere = ici
    return m


def arbaletrier(pas):
    m = Modele("arbalétrier" + (" en marche" if pas else ""))
    jambes(m, pas)
    corps(m, GAMBOISON, MAT, 0.66)
    bras(m, -1, (-0.36, 1.18, 0.10), (-0.10, 1.16, 0.34), GAMBOISON, MAT, CUIR, False)
    bras(m, 1, (0.37, 1.16, 0.02), (0.20, 1.10, 0.28), GAMBOISON, MAT, CUIR, False)
    # L'arbalète en travers du corps : le fût, puis l'arc d'acier et sa corde.
    m.tube([(0.30, 1.02, 0.30), (-0.30, 1.32, 0.40)], [0.050, 0.038], BOIS, MAT, 6)
    m.tube([(-0.42, 0.98, 0.40), (-0.36, 1.16, 0.43), (-0.28, 1.33, 0.42), (-0.16, 1.48, 0.43), (-0.02, 1.62, 0.40)], [0.016, 0.030, 0.034, 0.030, 0.016], FER, METAL, 6)
    m.tube([(-0.42, 0.98, 0.40), (0.02, 1.17, 0.36), (-0.02, 1.62, 0.40)], 0.009, LIN, MAT, 4)
    m.tube([(0.30, 1.12, -0.08), (0.36, 0.72, -0.12)], [0.075, 0.060], CUIR, MAT, 7)
    tete(m, "chaperon")
    m.tourne([(0.250, 1.775), (0.240, 1.80), (0.165, 1.835), (0.120, 1.925), (0.0, 1.95)], ACIER, METAL, 12, centre=(0, 0, -0.01))
    return m


def banniere(m, x, z, bas, haut, large=1.42, cote=1):
    """Une hampe à pointe dorée et sa bannière, qui part vers la droite, ou la gauche ; Unity y met les armes du pays et l'agite."""
    m.tube([(x, bas, z), (x, haut, z)], [0.040, 0.034], VIEUX_BOIS, MAT, 7)
    m.boule((x, haut + 0.05, z), (0.065, 0.075, 0.065), DORE, METAL, 8, 6)
    m.lame([(x - 0.045, haut + 0.10), (x + 0.045, haut + 0.10), (x + 0.060, haut + 0.20), (x, haut + 0.42), (x - 0.060, haut + 0.20)], 0.05, DORE)
    colonnes, rangs, h = 11, 7, large * PROPORTION
    p, uv, souple = [], [], []
    for j in range(rangs):
        for i in range(colonnes):
            u, v = i / (colonnes - 1), j / (rangs - 1)
            p.append((x + 0.035 + u * large if cote > 0 else x - 0.035 - (1 - u) * large, haut - 0.10 - h * (1 - v), z))
            uv.append((u, v))
            souple.append(u if cote > 0 else 1 - u)
    # Le tissu regarde vers -z : d'où la carte le voit.
    faces = [(j * colonnes + i, (j + 1) * colonnes + i, (j + 1) * colonnes + i + 1, j * colonnes + i + 1) for j in range(rangs - 1) for i in range(colonnes - 1)]
    m.ajouter(p, faces, BLANC, BANNIERE, 80.0, False, uv, souple)


def porte_banniere(pas):
    m = Modele("porte-bannière" + (" en marche" if pas else ""))
    jambes(m, pas, couleur=ACIER, metal=True)
    corps(m, ourlet=0.60, bordure=DORE)
    bras(m, -1, (-0.36, 1.18, 0.10), (-0.02, 1.02, 0.32), ACIER)
    bras(m, 1, (0.37, 1.22, 0.08), (0.04, 1.34, 0.32), ACIER)
    tete(m, "bacinet")
    epee(m)
    return m


def hampe(cote=1):
    """La bannière à part : elle reste tournée vers la carte, quel que soit le cap de celui qui la porte."""
    m = Modele("bannière" if cote > 0 else "bannière à gauche")
    banniere(m, 0.0, 0.0, 0.25, 4.15, cote=cote)
    return m


# ---------- Le cavalier ----------

def cheval(m, couleur, pas):
    """Un cheval caparaçonné ; `pas` : ses membres au pas, sinon à l'arrêt."""
    def chair(c):
        c.boule((0, 1.18, 0.00), (0.30, 0.34, 0.72), BLANC, n=14, m=9)
        c.boule((0, 1.22, -0.58), (0.275, 0.32, 0.36), BLANC, n=14, m=9)
        c.boule((0, 1.20, 0.58), (0.27, 0.38, 0.34), BLANC, n=14, m=9)
        c.tube([(0, 1.28, 0.62), (0, 1.62, 0.90), (0, 1.94, 1.10)], [0.27, 0.20, 0.145], BLANC, n=12)
        c.tube([(0, 2.02, 1.06), (0, 1.88, 1.24), (0, 1.68, 1.46), (0, 1.62, 1.52)], [0.135, 0.145, 0.095, 0.080], BLANC, n=12)
        for s in (-1, 1):
            c.tube([(s * 0.075, 2.08, 1.06), (s * 0.085, 2.24, 1.08)], [0.045, 0.012], BLANC, n=6)
        allure = ((0.30, -0.10), (-0.22, 0.26)) if pas else ((0.03, -0.02), (0.0, 0.05))
        for s, k in ((-1, 0), (1, 1)):
            av, ar = allure[0][k], allure[1][k]
            leve = 0.16 if pas and k == 0 else 0.0
            c.tube([(s * 0.14, 1.08, 0.58), (s * 0.16, 0.66 + leve, 0.66 + av * 0.8), (s * 0.17, 0.30 + leve, 0.60 + av * 0.9), (s * 0.17, 0.08 + leve, 0.62 + av)], [0.13, 0.085, 0.055, 0.060], BLANC, n=9)
            c.tube([(s * 0.13, 1.12, -0.58), (s * 0.16, 0.74, -0.70 + ar * 0.5), (s * 0.18, 0.46, -0.84 + ar * 0.8), (s * 0.18, 0.08, -0.74 + ar)], [0.15, 0.100, 0.062, 0.062], BLANC, n=9)
    m.fondre(chair, couleur, MAT, 0.04, 5, 1100)
    m.tube([(0, 1.38, -1.00), (0, 1.20, -1.19), (0.02, 0.80, -1.24), (0.0, 0.50, -1.16)], [0.055, 0.085, 0.075, 0.015], CRIN, MAT, 7)
    m.tube([(0, 2.10, 0.98), (0, 1.86, 0.84), (0, 1.60, 0.66)], [0.045, 0.085, 0.060], CRIN, MAT, 6, 0.6)
    # Le caparaçon : une cloche d'étoffe sur le corps, à la livrée, son ourlet doré ; puis sa cagoule, d'où sort le museau.
    m.tourne([(1.17, 0.46), (1.12, 0.62), (1.05, 0.90), (1.00, 1.18), (0.93, 1.42), (0.72, 1.60), (0.36, 1.645), (0.0, 1.65)], BLANC, LIVREE, 24, 0.395, 1.05, plis=11, creux=0.075, ferme=False, carre=2.9)
    m.tourne([(1.185, 0.425), (1.17, 0.52)], DORE, MAT, 24, 0.395, 1.05, plis=11, creux=0.075, ferme=False, carre=2.9)
    m.tube([(0, 1.36, 0.74), (0, 1.64, 0.93), (0, 1.95, 1.09), (0, 2.03, 1.12), (0, 1.90, 1.26), (0, 1.78, 1.38)], [0.335, 0.245, 0.185, 0.170, 0.175, 0.150], BLANC, LIVREE, 12)
    m.tube([(0, 1.80, 1.36), (0, 1.775, 1.385)], [0.158, 0.156], DORE, MAT, 12)
    m.boule((0, 1.66, 1.485), (0.085, 0.090, 0.110), couleur, MAT, 9, 6)
    for s in (-1, 1):
        m.boule((s * 0.135, 1.955, 1.215), (0.030, 0.034, 0.038), SOMBRE, MAT, 6, 5)
        m.tube([(s * 0.085, 2.12, 1.05), (s * 0.095, 2.27, 1.07)], [0.052, 0.012], BLANC, LIVREE, 6)


def chevalier(pas, banneret=False):
    m = Modele("banneret" if banneret else "chevalier" + (" en marche" if pas else ""))
    cheval(m, BAI, pas)
    # La selle, puis le cavalier : la jambe d'acier, la cotte à la livrée, l'écu au bras, la lance droite et son pennon.
    m.boite((0, 1.66, -0.40), (0.46, 0.30, 0.09), CUIR)
    m.boite((0, 1.64, 0.26), (0.36, 0.24, 0.08), CUIR)
    for s in (-1, 1):
        m.tube([(s * 0.15, 1.66, -0.08), (s * 0.40, 1.42, 0.24), (s * 0.455, 0.98, 0.10)], [0.130, 0.100, 0.070], ACIER, METAL, 8)
        m.boule((s * 0.41, 1.43, 0.26), (0.095, 0.095, 0.095), ACIER, METAL, 8, 6)
        m.boule((s * 0.46, 0.92, 0.17), (0.075, 0.060, 0.17), ACIER, METAL, 8, 5)
    ici = m.repere.copy()
    m.repere = ici @ np.array([[1, 0, 0, 0], [0, 1, 0, 0.58], [0, 0, 1, -0.08], [0, 0, 0, 1.0]])
    m.tourne([(0.36, 0.94), (0.30, 1.02), (0.245, 1.12), (0.262, 1.30), (0.225, 1.45), (0.10, 1.52)], BLANC, LIVREE, 14, 1.0, 0.85, plis=7, creux=0.08)
    m.tourne([(0.262, 1.055), (0.262, 1.115)], DORE, METAL, 14, 1.0, 0.85)
    bras(m, -1, (-0.38, 1.18, 0.10), (-0.26, 1.08, 0.32), ACIER)
    bras(m, 1, (0.43, 1.18, 0.00), (0.47, 1.12, 0.24), ACIER)
    tete(m, "visiere")
    if not banneret:
        m.tube([(0.47, 0.42, 0.24), (0.47, 3.05, 0.24)], [0.046, 0.030], LIN, MAT, 7)
        m.lame([(0.44, 3.04), (0.50, 3.04), (0.535, 3.14), (0.47, 3.40), (0.405, 3.14)], 0.05, ACIER)
        # Le pennon, à deux pointes.
        p = [(0.49, 2.98, 0.24), (0.49, 2.66, 0.24), (0.78, 2.95, 0.24), (0.78, 2.69, 0.24), (1.06, 2.91, 0.24), (1.06, 2.73, 0.24), (1.34, 2.94, 0.24), (1.34, 2.70, 0.24), (1.10, 2.82, 0.24)]
        m.ajouter(p, [(0, 2, 3, 1), (2, 4, 5, 3), (4, 6, 8), (4, 8, 5), (5, 8, 7)], BLANC, ETOFFE, 80.0, False, None, [0, 0, 0.34, 0.34, 0.67, 0.67, 1, 1, 0.75])
    garde = m.repere.copy()
    fixe = np.eye(4)
    a = math.radians(-22)
    fixe[:3, :3], fixe[:3, 3] = [[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]], (-0.30, 1.06, 0.40)
    m.repere = garde @ fixe
    ecu(m, 0.66)
    m.repere = ici
    return m


# ---------- Le camp et le siège ----------

def pavillon():
    """La tente ronde d'un seigneur : douze laizes, une sur deux à la livrée, un pommeau doré et sa flamme."""
    m = Modele("pavillon")
    laizes = [(BLANC, LIVREE) if k % 2 else (LIN, MAT) for k in range(12)]
    m.tourne([(1.42, 0.0), (1.36, 0.70), (1.32, 1.36)], LIN, MAT, 48, plis=24, creux=0.028, bandes=laizes, lisse=35.0, ferme=False)
    m.tourne([(1.50, 1.26), (1.36, 1.46), (0.92, 1.92), (0.46, 2.52), (0.10, 3.12), (0.0, 3.16)], LIN, MAT, 48, plis=12, creux=0.03, bandes=laizes, lisse=35.0, ferme=False)
    m.tourne([(1.525, 1.17), (1.505, 1.30)], DORE, MAT, 48, plis=24, creux=0.035, ferme=False)
    m.tube([(0, 3.05, 0), (0, 3.72, 0)], [0.035, 0.028], BOIS, MAT, 6)
    m.boule((0, 3.20, 0), 0.095, DORE, METAL, 8, 6)
    p = [(0.03, 3.68, 0), (0.03, 3.38, 0), (0.40, 3.63, 0), (0.40, 3.43, 0), (0.86, 3.53, 0)]
    m.ajouter(p, [(0, 2, 3, 1), (2, 4, 3)], BLANC, ETOFFE, 80.0, False, None, [0, 0, 0.5, 0.5, 1])
    # L'entrée, un pan relevé de chaque côté.
    m.ajouter([(-0.34, 0.0, 1.44), (0.34, 0.0, 1.44), (0.10, 1.24, 1.36), (-0.10, 1.24, 1.36)], [(0, 1, 2, 3)], (52, 38, 32), MAT, 80.0, False)
    for s in (-1, 1):
        m.tube([(s * 0.12, 1.24, 1.38), (s * 0.30, 0.74, 1.45), (s * 0.42, 0.02, 1.46)], [0.035, 0.075, 0.050], LIN, MAT, 6)
    # Ses cordes et ses piquets.
    for k in range(8):
        a = 2 * math.pi * (k + 0.5) / 8
        if abs(math.sin(a) - 1) < 0.2:
            continue
        x, z = math.cos(a), math.sin(a)
        m.tube([(1.45 * x, 1.30, 1.45 * z), (2.02 * x, 0.02, 2.02 * z)], 0.013, CORDE, MAT, 4)
        m.tube([(2.02 * x, 0.12, 2.02 * z), (2.04 * x, -0.05, 2.04 * z)], 0.028, VIEUX_BOIS, MAT, 5)
    return m


def tente():
    """La tente d'une chambrée : deux pans sur une faîtière, sa bande à la livrée."""
    m = Modele("tente")
    long, demi, haut = 1.05, 0.88, 1.52
    for s in (-1, 1):
        for a, b, couleur, genre in ((0.0, 0.70, LIN, MAT), (0.70, 0.86, BLANC, LIVREE), (0.86, 1.0, LIN, MAT)):
            p, rangs = [], 7
            for part in (a, b):
                for i in range(rangs):
                    z = -long + 2 * long * i / (rangs - 1)
                    tombe = 0.05 * math.sin(math.pi * i / (rangs - 1)) * 4 * part * (1 - part)
                    p.append((s * demi * (1 - part) * (1 + 0.03 * math.cos(3 * z)), haut * part - tombe, z))
            m.ajouter(p, [(i, i + 1, rangs + i + 1, rangs + i) for i in range(rangs - 1)], couleur, genre, 60.0, False)
    m.ajouter([(-demi, 0, long - 0.02), (demi, 0, long - 0.02), (0, haut, long - 0.02)], [(0, 1, 2)], (232, 220, 196), MAT, 80.0, False)
    m.ajouter([(-demi, 0, -long + 0.02), (demi, 0, -long + 0.02), (0, haut, -long + 0.02)], [(1, 0, 2)], (232, 220, 196), MAT, 80.0, False)
    m.ajouter([(-0.24, 0, long), (0.24, 0, long), (0, 1.15, long)], [(0, 1, 2)], (56, 42, 34), MAT, 80.0, False)
    m.tube([(0, haut - 0.03, -long - 0.10), (0, haut - 0.03, long + 0.10)], 0.030, VIEUX_BOIS, MAT, 6)
    for z in (-1, 1):
        m.tube([(0, 0, z * (long + 0.06)), (0, haut + 0.10, z * (long + 0.06))], 0.030, VIEUX_BOIS, MAT, 6)
    return m


def feu():
    """Un feu de camp sous sa marmite."""
    m = Modele("feu")
    for k in range(9):
        a = 2 * math.pi * k / 9
        m.boule((0.44 * math.cos(a), 0.05, 0.44 * math.sin(a)), (0.11, 0.08, 0.10), (126, 118, 108), MAT, 6, 4)
    for k in range(4):
        a = math.pi * k / 4 + 0.3
        m.tube([(-0.32 * math.cos(a), 0.05, -0.32 * math.sin(a)), (0.10 * math.cos(a), 0.20, 0.10 * math.sin(a))], 0.050, SOMBRE, MAT, 6)
    for x, z, h, r in ((0, 0, 0.62, 0.15), (0.13, 0.05, 0.42, 0.10), (-0.12, -0.06, 0.46, 0.11), (0.02, -0.13, 0.36, 0.09)):
        m.tourne([(r * 0.7, 0.06), (r, 0.16), (r * 0.62, h * 0.55), (0.0, h)], (255, 176, 74), FLAMME, 7, centre=(x, 0, z))
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.5
        m.tube([(0.66 * math.cos(a), 0, 0.66 * math.sin(a)), (-0.03 * math.cos(a), 1.42, -0.03 * math.sin(a))], 0.030, VIEUX_BOIS, MAT, 5)
    m.tube([(0, 1.36, 0), (0, 0.98, 0)], 0.012, FER, METAL, 4)
    m.tourne([(0.10, 0.62), (0.23, 0.70), (0.25, 0.84), (0.20, 0.96), (0.22, 0.99)], (58, 54, 54), METAL, 10)
    return m


def trebuchet():
    """L'engin d'un siège : deux chevalets sur leur châssis, la verge et sa huche pleine de terre, la poche et sa pierre."""
    m = Modele("trébuchet")
    haut, x0 = 2.62, 0.56
    for s in (-1, 1):
        m.tube([(s * x0, 0.12, -1.75), (s * x0, 0.12, 1.85)], 0.105, BOIS, MAT, 4, lisse=10.0)
        for z in (-1.15, 1.15):
            m.tube([(s * x0, 0.12, z), (s * x0 * 0.92, haut, z * 0.06)], [0.105, 0.085], BOIS, MAT, 4, lisse=10.0)
        m.tube([(s * x0, 1.22, -0.66), (s * x0, 1.22, 0.66)], 0.062, VIEUX_BOIS, MAT, 4, lisse=10.0)
        m.tube([(s * x0, 0.15, -0.02), (s * x0 * 0.95, haut, 0)], 0.075, VIEUX_BOIS, MAT, 4, lisse=10.0)
        m.tube([(s * (x0 + 0.72), 0.02, 0), (s * x0, 1.55, 0)], 0.062, VIEUX_BOIS, MAT, 4, lisse=10.0)
    for z in (-1.70, -0.60, 0.60, 1.78):
        m.tube([(-x0 - 0.16, 0.14, z), (x0 + 0.16, 0.14, z)], 0.095, VIEUX_BOIS, MAT, 4, lisse=10.0)
    m.tube([(-x0 - 0.14, haut, 0), (x0 + 0.14, haut, 0)], 0.085, FER, METAL, 8)
    # La verge : armée, sa pointe basse derrière et sa huche levée devant.
    a = math.radians(38)
    d = V(0, math.sin(a), math.cos(a))
    bout, talon = V(0, haut, 0) - 3.05 * d, V(0, haut, 0) + 1.02 * d
    m.tube([tuple(talon), (0, haut, 0), tuple(bout)], [0.130, 0.120, 0.062], (150, 110, 72), MAT, 4, lisse=10.0)
    for k in range(5):
        c = V(0, haut, 0) + (0.45 - 0.62 * k) * d
        m.tube([tuple(c - 0.045 * d), tuple(c + 0.045 * d)], 0.150 - 0.013 * k, CORDE, MAT, 6)
    m.tube([tuple(talon), tuple(talon - V(0, 0.34, 0))], 0.045, FER, METAL, 6)
    h = talon - V(0, 0.80, 0)
    m.boite(tuple(h), (0.84, 0.92, 0.80), VIEUX_BOIS)
    for y in (-0.34, 0.34):
        m.boite((h[0], h[1] + y, h[2]), (0.89, 0.085, 0.85), FER, METAL)
    m.boule((h[0], h[1] + 0.46, h[2]), (0.38, 0.14, 0.36), (118, 92, 66), MAT, 9, 5)
    m.tube([tuple(bout), (0.05, 0.16, bout[2] + 0.62), (0, 0.16, bout[2] + 0.98)], 0.017, CORDE, MAT, 4)
    m.boule((0, 0.22, bout[2] + 1.05), (0.19, 0.17, 0.19), (150, 144, 134), MAT, 9, 6)
    return m


def mantelet():
    """Un pan de planches sur ses béquilles : ce qui couvre ceux qui tirent devant un mur."""
    m = Modele("mantelet")
    for k in range(6):
        x = -0.62 + 0.248 * k
        h = 1.44 + 0.07 * math.sin(2.3 * k + 1)
        ici = m.repere.copy()
        fixe = np.eye(4)
        a = math.radians(-14)
        fixe[:3, :3], fixe[:3, 3] = [[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]], (x, 0, 0.10)
        m.repere = ici @ fixe
        m.boite((0, h / 2, 0), (0.232, h, 0.07), [int(v * (0.92 + 0.06 * (k % 3))) for v in BOIS])
        m.repere = ici
    for y in (0.36, 1.06):
        m.tube([(-0.76, y, 0.02 - 0.25 * y + 0.12), (0.76, y, 0.02 - 0.25 * y + 0.12)], 0.045, VIEUX_BOIS, MAT, 4, lisse=10.0)
    for s in (-1, 1):
        m.tube([(s * 0.52, 1.12, -0.16), (s * 0.56, 0.0, -0.86)], 0.042, VIEUX_BOIS, MAT, 5)
    return m


def faisceau():
    """Des lances en faisceau et deux écus posés contre elles, au milieu d'un camp."""
    m = Modele("faisceau")
    for k in range(5):
        a = 2 * math.pi * k / 5
        m.tube([(0.42 * math.cos(a), 0, 0.42 * math.sin(a)), (-0.10 * math.cos(a), 2.15, -0.10 * math.sin(a))], [0.026, 0.022], BOIS, MAT, 5)
        ici = m.repere.copy()
        m.placer((-0.105 * math.cos(a), 2.13, -0.105 * math.sin(a)), 72 * k)
        m.lame([(0, -0.03), (0.055, 0.10), (0.0, 0.32), (-0.055, 0.10)], 0.045, ACIER)
        m.repere = ici
    for cap in (18, -52):
        a = math.radians(cap)
        m.placer((0.47 * math.sin(a), 0.38, 0.47 * math.cos(a)), cap, -16)
        ecu(m, 0.62)
    m.placer()
    return m


MODELES = (
    lambda: piquier(0.0), lambda: piquier(0.24), lambda: hallebardier(0.0), lambda: hallebardier(-0.24), lambda: homme_a_l_ecu(0.0), lambda: homme_a_l_ecu(0.22),
    lambda: arbaletrier(0.0), lambda: arbaletrier(-0.22), lambda: porte_banniere(0.0), lambda: porte_banniere(0.22), hampe, lambda: hampe(-1), lambda: chevalier(0.0), lambda: chevalier(1.0),
    lambda: chevalier(1.0, True), pavillon, tente, feu, trebuchet, mantelet, faisceau,
)


# ---------- Le fichier ----------

def ecrire(modeles, fiches, colonnes, rangs):
    """Le signe, le nombre de modèles, puis pour chacun son nom et ses comptes ; et, serrés, ses sommets (21 octets) et ses triangles."""
    tete, suite = [SIGNE, struct.pack("<i", len(modeles))], []
    for nom, s, t, jour in modeles:
        octets = nom.encode("utf-8")
        tete.append(struct.pack("<B", len(octets)) + octets + struct.pack("<ii", len(s), 3 * len(t)))
        octets_d_un_sommet = [np.asarray(np.c_[s[:, :3], s[:, 12]], "<f2").view("u1").reshape(len(s), -1),
                              np.clip(np.round(np.c_[s[:, 3:6], np.zeros(len(s))] * 127), -127, 127).astype("i1").view("u1").reshape(len(s), -1),
                              np.clip(np.round(np.c_[s[:, 6:9], jour * 255]), 0, 255).astype("u1"),
                              np.asarray(s[:, 10:12], "<f2").view("u1").reshape(len(s), -1),
                              np.c_[s[:, 9].astype("u1")]]
        # Les octets de même rang se suivent : ils se serrent mieux.
        suite.append(np.concatenate(octets_d_un_sommet, 1).T.tobytes() + t.astype("<u2").reshape(-1).tobytes())
    # Les dessins à la plume : le nombre de colonnes et de rangs, la hauteur du pied, puis pour chaque case les coins de la bannière, ce que le groupe couvre à
    # gauche et à droite de son pied, et sa hauteur, en côtés de la case.
    tete.append(struct.pack("<iiif", len(fiches), colonnes, rangs, PIED / CASE))
    for coins, gauche, droite, haut in fiches:
        tete.append(struct.pack("<11f", *(v for c in coins for v in c), gauche, droite, haut))
    serre = zlib.compressobj(9, zlib.DEFLATED, -15)
    return b"".join(tete) + serre.compress(b"".join(suite)) + serre.flush()


# ---------- À la plume, pour la carte de papier ----------

CASE, FIN = 256, 4                 # le côté d'une case, en pixels, et combien de pixels de travail pour chacun
PIED = 26                          # la hauteur du pied d'un dessin au-dessus du bas de sa case, comme dans `encres.py`
ENCRE, PAPIER = (52, 38, 30), (236, 226, 204)
HAUTEUR_DE_VUE = 17.0              # d'où la plume regarde, en degrés au-dessus de l'horizon
# Les groupes, une case chacun : le côté de la case en mètres, ce qui le décale de côté, puis ce qui s'y tient : le modèle, sa place (à droite, au fond), son cap,
# sa taille et la hauteur de son pied.
# `cote` : 1 vers l'est, -1 vers l'ouest.
def marche(cote):
    qui = lambda nom, x, z, taille=1.0: (nom, x * cote, z, 64 * cote, taille, 0)
    tenue = lambda x, z, taille, y=0: ("bannière" if cote > 0 else "bannière à gauche", x * cote, z, 0, taille, y)
    return [(3.75, -0.20 * cote, [qui("porte-bannière en marche", 0.0, 0.0), tenue(0.29, 0.13, 0.70), qui("arbalétrier en marche", -0.92, 0.35)]),
            (4.35, -0.26 * cote, [qui("banneret", 0.0, 0.0), tenue(0.40, -0.32, 0.66, 0.92)]),
            (4.60, 0.02 * cote, [qui("banneret", 0.50, -0.2), tenue(0.90, -0.52, 0.70, 0.92), qui("hallebardier en marche", -0.98, 0.5), qui("arbalétrier en marche", -1.68, 0.0)])]
def groupes():
    camp = [(4.0, 0.0, [("tente", -0.45, 0.2, 158, 1.0, 0), ("bannière", 0.75, 0.1, 0, 0.72, 0)]),
            (4.7, 0.02, [("pavillon", -0.42, 0.4, 180, 0.94, 0), ("bannière", 1.00, -0.4, 0, 0.72, 0)]),
            (5.8, 0.0, [("tente", 1.48, 0.9, 152, 0.98, 0), ("pavillon", -0.72, 0.4, 180, 1.02, 0), ("bannière", 0.80, -0.6, 0, 0.84, 0), ("feu", 0.52, -0.98, 0, 1.0, 0)])]
    siege = [(4.3, 0.12, [("trébuchet", -0.30, 0.3, 74, 0.76, 0), ("bannière", 0.72, -0.6, 0, 0.70, 0)]),
             (4.6, 0.14, [("trébuchet", -0.36, 0.4, 74, 0.80, 0), ("bannière", 0.80, -0.6, 0, 0.72, 0), ("mantelet", -1.25, -0.9, 168, 0.78, 0)]),
             (4.9, 0.14, [("trébuchet", -0.36, 0.4, 74, 0.86, 0), ("bannière", 0.95, -0.6, 0, 0.76, 0), ("mantelet", -1.30, -0.9, 168, 0.82, 0), ("hallebardier", 0.42, -1.0, 178, 0.92, 0)])]
    return [*marche(1), *marche(-1), *camp, *siege]


def etaler(masque, rayon):
    """Ce masque, élargi d'un disque."""
    sortie, r = masque.copy(), int(math.ceil(rayon))
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= rayon * rayon and (dx or dy):
                y0, y1, x0, x1 = max(0, dy), min(0, dy), max(0, dx), min(0, dx)
                sortie[y0:masque.shape[0] + y1, x0:masque.shape[1] + x1] |= masque[-y1:masque.shape[0] - y0, -x1:masque.shape[1] - x0]
    return sortie


def dessiner(groupe, catalogue):
    """Une case : les couleurs, ce qui prend la livrée, et les quatre coins de sa bannière, en parts de la case depuis son pied."""
    cote, glisse, qui = groupe
    n, a = CASE * FIN, math.radians(HAUTEUR_DE_VUE)
    parPixel = cote / n
    loin, qui_est, teinte, genre, jour, normales = np.full((n, n), 1e9), np.zeros((n, n), int), np.zeros((n, n, 3)), np.zeros((n, n), int), np.ones((n, n)), np.zeros((n, n, 3))
    numero, coins = 0, None
    for nom, x, z, cap, taille, y in qui:
        s, t, clair = catalogue[nom]
        c, d = math.cos(math.radians(cap)), math.sin(math.radians(cap))
        tourner = np.array([[c, 0, d], [0, 1, 0], [-d, 0, c]])
        p, nor = (s[:, :3] * taille) @ tourner.T + V(x + glisse, y, z), s[:, 3:6] @ tourner.T
        # L'écran : x vers la droite, y vers le haut, et la profondeur vers le nord.
        ecran = np.c_[p[:, 0], p[:, 1] * math.cos(a) + p[:, 2] * math.sin(a), p[:, 2] * math.cos(a) - p[:, 1] * math.sin(a)]
        px, py = ecran[:, 0] / parPixel + n / 2, n - PIED * FIN - ecran[:, 1] / parPixel
        if (s[:, 9] == BANNIERE).any():
            b = s[:, 9] == BANNIERE
            coins = [((ecran[b][k][0] / cote), (ecran[b][k][1] / cote)) for k in (int(np.argmin(abs(s[b, 10] - u) + abs(s[b, 11] - v))) for u, v in ((0, 0), (1, 0), (0, 1), (1, 1)))]
        # Un morceau : les triangles d'une même couleur qui se touchent ; ici, tous ceux d'un genre et d'une teinte.
        _, morceau = np.unique(np.c_[s[:, 6:9], s[:, 9]], axis=0, return_inverse=True)
        morceau = morceau.reshape(-1)
        for f in t:
            X, Y = px[f], py[f]
            x0, x1, y0, y1 = max(0, int(X.min())), min(n - 1, int(X.max()) + 1), max(0, int(Y.min())), min(n - 1, int(Y.max()) + 1)
            aire = (X[1] - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (Y[1] - Y[0])
            if x1 < x0 or y1 < y0 or abs(aire) < 1e-6:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            u = ((gx - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (gy - Y[0])) / aire
            v = ((X[1] - X[0]) * (gy - Y[0]) - (gx - X[0]) * (Y[1] - Y[0])) / aire
            w = 1 - u - v
            zed = w * ecran[f[0], 2] + u * ecran[f[1], 2] + v * ecran[f[2], 2]
            ici = (u >= -1e-6) & (v >= -1e-6) & (w >= -1e-6) & (zed < loin[y0:y1 + 1, x0:x1 + 1])
            if not ici.any():
                continue
            ou = (slice(y0, y1 + 1), slice(x0, x1 + 1))
            loin[ou][ici], qui_est[ou][ici] = zed[ici], numero + 1 + morceau[f[0]]
            teinte[ou][ici], genre[ou][ici] = s[f[0], 6:9], int(s[f[0], 9])
            jour[ou][ici] = (w * clair[f[0]] + u * clair[f[1]] + v * clair[f[2]])[ici]
            normales[ou][ici] = (w[..., None] * nor[f[0]] + u[..., None] * nor[f[1]] + v[..., None] * nor[f[2]])[ici]
        numero += int(morceau.max()) + 1
    plein = loin < 1e8
    # La lumière vient de la gauche : deux tons, et un éclat sur le métal.
    vers = np.where((normales[..., 2] * math.cos(a) - normales[..., 1] * math.sin(a) > 0)[..., None], -normales, normales)
    eclat = vers @ (V(-0.62, 0.62, -0.48) / np.linalg.norm(V(-0.62, 0.62, -0.48)))
    ton = np.clip((eclat - 0.02) / 0.16, 0, 1) * np.clip((jour - 0.10) / 0.22, 0, 1)
    ombre = teinte * 0.60 * 0.86 + np.array((74, 56, 66)) * 0.14
    livree = np.isin(genre, (LIVREE, ETOFFE))
    couleur = np.where(ton[..., None] > 0, ombre + (teinte - ombre) * ton[..., None], ombre)
    couleur = np.where(((genre == METAL) & (eclat > 0.86))[..., None], 0.35 * couleur + 0.65 * 255, couleur)
    couleur = np.where(np.isin(genre, (BANNIERE, ECU))[..., None], np.array(PAPIER, float), couleur)
    # Les traits : le contour, franc ; au-dedans, plus fins, là où une chose passe devant une autre ou change de matière.
    bord = np.zeros((n, n), bool)
    dedans = np.zeros((n, n), bool)
    for axe in (0, 1):
        va, vb = [slice(None)] * 2, [slice(None)] * 2
        va[axe], vb[axe] = slice(0, -1), slice(1, None)
        va, vb = tuple(va), tuple(vb)
        contour = plein[va] != plein[vb]
        saut = plein[va] & plein[vb] & (abs(loin[va] - loin[vb]) > 0.26)
        coupe = plein[va] & plein[vb] & (qui_est[va] != qui_est[vb])
        bord[va] |= contour
        dedans[va] |= saut | coupe
    # Une chose fine garde sa couleur entre ses deux traits.
    fin = etaler(bord, 0.0) | etaler(dedans, 3.2)
    trait = etaler(bord, 6.5) | fin
    couvre = plein | etaler(bord, 6.5)
    image = np.where(trait[..., None], np.array(ENCRE, float), couleur)
    masque = livree & ~trait
    # Réduite d'un coup, l'encre en fond : une miniature n'a pas de halo.
    reduire = lambda v: v.reshape(CASE, FIN, CASE, FIN, -1).mean((1, 3))
    alpha = reduire(couvre.astype(float))
    rvb = np.where(alpha > 0.02, reduire(image * couvre[..., None]) / np.maximum(alpha, 0.02), np.array(ENCRE, float))
    return np.c_[rvb.reshape(-1, 3), 255 * alpha.reshape(-1)].reshape(CASE, CASE, 4), 255 * reduire(masque.astype(float))[..., 0], coins, reduire(plein.astype(float))[..., 0]


def planche(modeles):
    """La planche des groupes à la plume, quatre par rang ; en bas, ce qui prend la livrée ; et la fiche de chaque case."""
    catalogue = {nom: (s, t, jour) for nom, s, t, jour in modeles}
    tous, colonnes = groupes(), 6
    rangs = (len(tous) + colonnes - 1) // colonnes
    feuille, fiches = np.zeros((2 * rangs * CASE, colonnes * CASE, 4)), []
    feuille[..., :3] = ENCRE
    for k, groupe in enumerate(tous):
        case, masque, coins, plein = dessiner(groupe, catalogue)
        j, i = k // colonnes, k % colonnes
        feuille[j * CASE:(j + 1) * CASE, i * CASE:(i + 1) * CASE] = case
        bas = feuille[(rangs + j) * CASE:(rangs + j + 1) * CASE, i * CASE:(i + 1) * CASE]
        bas[..., :3], bas[..., 3] = masque[..., None], 255
        ou = np.argwhere(plein > 0.4)
        fiches.append((coins, (CASE / 2 - ou[:, 1].min()) / CASE, (ou[:, 1].max() + 1 - CASE / 2) / CASE, (CASE - PIED - ou[:, 0].min()) / CASE))
    return np.clip(np.round(feuille), 0, 255).astype("u1"), fiches, colonnes, rangs


def enregistrer(image, chemin):
    """Une image en PNG, de quatre octets par pixel."""
    h, l = image.shape[:2]
    bloc = lambda sorte, octets: struct.pack(">I", len(octets)) + sorte + octets + struct.pack(">I", zlib.crc32(sorte + octets))
    lignes = np.concatenate([np.zeros((h, 1), "u1"), image.reshape(h, -1)], 1).tobytes()
    Path(chemin).write_bytes(b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", l, h, 8, 6, 0, 0, 0)) + bloc(b"IDAT", zlib.compress(lignes, 9)) + bloc(b"IEND", b""))


def apercu_a_la_plume(feuille, chemin, livree=(168, 44, 36), papier=(206, 214, 178), cote=66):
    """La moitié haute de la planche sur un papier teinté, à la livrée de gueules ; puis à sa taille d'écran."""
    moitie = feuille.shape[0] // 2
    c, m = feuille[:moitie].astype(float), feuille[moitie:, :, 0:1].astype(float) / 255
    c[..., :3] = c[..., :3] * (1 - m) + c[..., :3] * np.array(livree) / 255 * m
    poser = lambda v: v[..., :3] * v[..., 3:] / 255 + np.array(papier, float) * (1 - v[..., 3:] / 255)
    grande = poser(c)
    k = CASE // cote
    petite = c[:c.shape[0] // k * k, :c.shape[1] // k * k]
    pre = np.concatenate([petite[..., :3] * petite[..., 3:] / 255, petite[..., 3:]], -1).reshape(petite.shape[0] // k, k, petite.shape[1] // k, k, 4).mean((1, 3))
    petite = pre[..., :3] + np.array(papier, float) * (1 - pre[..., 3:] / 255)
    vue = np.broadcast_to(np.array(papier, float), (grande.shape[0] + petite.shape[0] + 20, grande.shape[1], 3)).copy()
    vue[:grande.shape[0]] = grande
    vue[grande.shape[0] + 10:grande.shape[0] + 10 + petite.shape[0], :petite.shape[1]] = petite
    enregistrer(np.concatenate([vue, np.full((*vue.shape[:2], 1), 255.0)], -1).round().astype("u1"), chemin)


# ---------- L'aperçu ----------

def apercu(modeles, chemin, hauteur_de_vue=42.0, colonnes=7):
    """Tous les modèles, éclairés par le soleil de la carte, vus comme elle les voit, à la livrée de gueules."""
    scene = bpy.context.scene
    lineaire = lambda c: np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    livree = V(168, 44, 36)
    for k, (nom, s, t, jour) in enumerate(modeles):
        ou = V((k % colonnes) * 3.6, 0, -(k // colonnes) * 4.6)
        maille = bpy.data.meshes.new(nom)
        p = s[:, :3] * V(-1, 1, -1) + ou   # tournés vers la vue
        maille.from_pydata([(a, c, b) for a, b, c in p], [], [tuple(int(i) for i in f[::-1]) for f in t])
        c = s[:, 6:9] / 255.0
        teint = np.isin(s[:, 9], (LIVREE, ETOFFE, BANNIERE, ECU))
        c = np.where(teint[:, None], c * livree / 255.0, c)
        c = lineaire(c) * (0.35 + 0.65 * jour[:, None])
        couche = maille.color_attributes.new("teinte", "FLOAT_COLOR", "POINT")
        couche.data.foreach_set("color", np.c_[c, np.ones(len(c))].reshape(-1))
        maille.normals_split_custom_set_from_vertices([(-a, -c, b) for a, b, c in s[:, 3:6]])
        objet = bpy.data.objects.new(nom, maille)
        scene.collection.objects.link(objet)
        matiere = bpy.data.materials.new(nom)
        matiere.use_nodes = True
        noeuds, liens = matiere.node_tree.nodes, matiere.node_tree.links
        teinte = noeuds.new("ShaderNodeVertexColor")
        teinte.layer_name = "teinte"
        liens.new(teinte.outputs["Color"], noeuds["Principled BSDF"].inputs["Base Color"])
        noeuds["Principled BSDF"].inputs["Roughness"].default_value = 0.75
        maille.materials.append(matiere)
    rangs = (len(modeles) + colonnes - 1) // colonnes
    centre = V((colonnes - 1) * 1.8, 1.2, -(rangs - 1) * 2.3)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(centre[0], centre[2], 0))
    herbe = bpy.data.materials.new("herbe")
    herbe.use_nodes = True
    herbe.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.13, 0.18, 0.06, 1)
    bpy.context.object.data.materials.append(herbe)
    a = math.radians(hauteur_de_vue)
    oeil = bpy.data.objects.new("oeil", bpy.data.cameras.new("oeil"))
    oeil.data.type, oeil.data.ortho_scale = "ORTHO", colonnes * 3.6 + 0.6
    oeil.location = (centre[0], centre[2] - 40 * math.cos(a), centre[1] + 40 * math.sin(a))
    oeil.rotation_euler = (math.pi / 2 - a, 0, 0)
    scene.collection.objects.link(oeil)
    soleil = bpy.data.objects.new("soleil", bpy.data.lights.new("soleil", "SUN"))
    soleil.data.energy, soleil.data.angle = 4.2, 0.03
    from mathutils import Vector
    soleil.rotation_euler = Vector((-0.760, -0.240, 0.604)).to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(soleil)
    scene.world = bpy.data.worlds.new("ciel")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.85, 1.0, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    scene.camera, scene.render.engine = oeil, "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising = 48, False
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x, scene.render.resolution_y = 1800, int(1800 * (rangs * 4.6 * math.sin(a) + 3.6 * math.cos(a)) / (colonnes * 3.6 + 0.6))
    scene.render.filepath = str(Path(chemin).resolve())
    bpy.ops.render.render(write_still=True)


def principal():
    lecteur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    lecteur.add_argument("--apercu", help="le dossier où poser les deux vues")
    lecteur.add_argument("--sec", action="store_true", help="ne rien écrire dans Unity")
    voulu = lecteur.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    modeles = []
    for faire in MODELES:
        m = faire()
        s, t = m.finir()
        jour = eclairer(s, t)
        modeles.append((m.nom, s, t, jour))
        print(f"{m.nom} : {len(s)} sommets, {len(t)} triangles, haut de {s[:, 1].max():.2f} m, jour moyen {jour.mean():.2f}", flush=True)
    feuille, fiches, colonnes, rangs = planche(modeles)
    if not voulu.sec:
        octets = ecrire(modeles, fiches, colonnes, rangs)
        (SORTIE / "armees-de-carte.bytes").write_bytes(octets)
        enregistrer(feuille, SORTIE / "armees-de-carte.png")
        print(f"armees-de-carte.bytes : {len(octets) // 1024} Ko")
    if voulu.apercu:
        apercu_a_la_plume(feuille, Path(voulu.apercu) / "plume.png")
        apercu(modeles, Path(voulu.apercu) / "modeles.png")


if __name__ == "__main__":
    principal()
