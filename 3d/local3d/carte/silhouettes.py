"""Fabrique dans Blender la flore de la carte : chaque essence sous quatre hauteurs de vue, éclairée par le soleil de la carte.

    blender -b -Y -P 3d/local3d/carte/silhouettes.py                                  la planche
    blender -b -Y -P 3d/local3d/carte/silhouettes.py -- --apercu <image.png>          et une vue de tout, sur un fond d'herbe
    blender -b -Y -P 3d/local3d/carte/silhouettes.py -- --seulement chene,pin …       quelques essences, sans rien écrire dans Unity

La carte ne tourne jamais et sa lumière vient toujours du même côté : un arbre y est une image prise d'avance, avec l'ombre que
sa couronne se fait à elle-même. Deux images sortent d'ici, une case par silhouette et par hauteur de vue :

    arbres-de-carte.png          la couleur du feuillage et du bois ; la découpe en alpha
    arbres-de-carte-lumiere.png  rouge, le soleil reçu ; vert, le ciel vu ; bleu, 1 sur une feuille ; alpha, ce que la neige y tient

`Montagne/Modeles/arbres-de-carte.json` dit la case, la taille et l'essence de chacune. Les rameaux viennent de la planche des arbres de Chambéry
(`Montagne/Textures/arbres_c.png`, `3d/local3d/montagne/arbres.py`) ; palmes, roseaux et rochers sont modelés ici.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
from pathlib import Path
import random
import sys

import bpy
import numpy as np

ICI = Path(__file__).resolve().parent
ACTIFS = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D"
SORTIE = ACTIFS / "Pont" / "Resources" / "Forge"
_fiche = importlib.util.spec_from_file_location("arbres_de_chambery", ICI.parent / "montagne" / "arbres.py")
chambery = importlib.util.module_from_spec(_fiche)
_fiche.loader.exec_module(chambery)

CASE = 128                             # le côté d'une case, en pixels
COLONNES, RANGEES = 16, 16             # la planche ; une silhouette y prend quatre cases de suite
ELEVATIONS = (32, 46, 62, 85)          # les hauteurs de vue, en degrés au-dessus de l'horizon
LUMIERE = (-0.760, -0.240, 0.604)       # d'où vient le soleil : est, nord, haut ; celui d'`OmbresDeCarte.LUMIERE`
ECHANTILLONS = 256
BLANC = 0.74                           # ce qu'une feuille rend du jour, dans la passe qui le mesure
V = lambda *x: np.array(x, float)
lin = lambda r, g, b: tuple((v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4) for v in (r, g, b))


# ---------- Ce qui dresse un arbre ----------

class Modele:
    """Un arbre : ses rameaux et son bois, pris à la planche (`chambery.Arbre`), et ce qui se modèle sans image, chaque face avec sa couleur."""

    def __init__(self, graine):
        self.A, self.t = chambery.Arbre(graine), random.Random(graine * 7 + 1)
        self.p, self.f, self.c, self.lisse = [], [], [], False

    def face(self, points, couleur, feuille=1.0):
        debut = len(self.p)
        self.p += [tuple(float(v) for v in q) for q in points]
        self.f.append(tuple(range(debut, debut + len(points))))
        self.c.append((*couleur, feuille))


def _direction(a, pente):
    return V(math.cos(a) * math.cos(pente), math.sin(a) * math.cos(pente), math.sin(pente))


def couronne(m, lobes, coeur, taille, serre=1.0, rangee=1, nu=1.0, genre=0.5, tombe=0.06, pousse=0.35, colonnes=(0, 1, 2, 3), bas=0.3):
    """Des masses de feuillage, chacune un ellipsoïde couvert de rameaux qui poussent vers le dehors et vers la lumière."""
    t = m.t
    for centre, demis in lobes:
        r = float(np.mean(demis))
        nombre = max(7, round(serre * 15.0 * (demis[0] * demis[1] + (demis[0] + demis[1]) * demis[2]) / 3 / taille ** 2))
        # Une masse s'éclaire comme une boule, un peu tirée vers le cœur de l'arbre.
        source = centre + (coeur - centre) * 0.28
        for i in range(nombre):
            zz, a = 1 - 2 * (i + 0.5) / nombre * 0.9, i * 2.39996 + t.uniform(-0.3, 0.3)
            rr = math.sqrt(max(0.0, 1 - zz * zz))
            d = V(rr * math.cos(a), rr * math.sin(a), zz)
            bout = centre + d * demis * (t.uniform(0.84, 1.08) if i % 4 else t.uniform(0.45, 0.7))
            dehors = bout - centre
            dehors /= max(np.linalg.norm(dehors), 1e-6)
            l = taille * t.uniform(0.78, 1.22)
            vers = dehors * 0.8 + V(t.uniform(-0.5, 0.5), t.uniform(-0.5, 0.5), pousse + t.uniform(-0.3, 0.3))
            vers /= np.linalg.norm(vers)
            dessus = V(t.uniform(-0.7, 0.7), t.uniform(-0.7, 0.7), 1.0) + dehors * 0.6
            m.A.carte(bout - vers * l * 0.75, vers, dessus, l, t.choice(colonnes), rangee, 2, 2, tombe, 0.14, source, r * 1.05, genre, nu, bas)


def charpente(m, lobes, hauteur, pied, rayon, ecorce=1, courbe=0.02, tiges=1):
    """Un tronc qui se divise, et une branche jusqu'au cœur de chaque masse."""
    t, A = m.t, m.A
    cime = max(c[2] for c, _ in lobes)
    onde = courbe * hauteur
    for k in range(tiges):
        a0 = 6.28 * k / tiges + t.uniform(-0.3, 0.3)
        ecarte = V(math.cos(a0), math.sin(a0), 0) * (0.0 if tiges == 1 else 0.16 * hauteur)
        axe = lambda f: V(onde * math.sin(4.1 * f + a0) * f, onde * math.cos(3.3 * f + a0) * f, cime * f) + ecarte * f ** 0.8
        n = 8
        A.branche([axe(i / n) - V(0, 0, 0.3 if i == 0 else 0) for i in range(n + 1)], [rayon * ((1.35 if i == 0 else 1.0) * (1 - 0.86 * i / n)) / math.sqrt(tiges) + 0.02 for i in range(n + 1)], 8, ecorce, 0, 0.7)
        for q, (centre, demis) in enumerate(lobes):
            if q % tiges != k:
                continue
            depart = axe(min(0.95, max(pied / cime * 0.9, (centre[2] - 0.55 * math.hypot(centre[0], centre[1]) - 0.2 * demis[2]) / cime)))
            milieu = depart * 0.45 + centre * 0.55 + V(t.uniform(-1, 1), t.uniform(-1, 1), t.uniform(-0.5, 0.2)) * 0.06 * hauteur
            A.branche([depart, milieu, centre + V(0, 0, 0.2 * demis[2])], [rayon * 0.42 + 0.02, rayon * 0.26 + 0.015, 0.025], 6, ecorce, 0, 0.6)
            for s in range(4):
                bout = centre + _direction(t.uniform(0, 6.28), t.uniform(-0.2, 1.1)) * demis * 0.8
                A.branche([milieu * 0.4 + centre * 0.6, bout], [rayon * 0.12 + 0.012, 0.012], 4, ecorce, 0, 0.6)


def feuillu(graine, hauteur, demi, tronc=0.2, lobes=11, gros=0.46, haut=0.0, serre=1.0, taille=0.30, plat=0.86, tiges=1, rayon=None, **reste):
    """Un feuillu : une couronne de masses distinctes, dont les creux restent à l'ombre. `haut` monte les masses vers la cime ; `gros`,
    la grosseur d'une masse en parts de la demi-largeur de l'arbre."""
    m = Modele(graine)
    t = m.t
    bas = hauteur * tronc
    demis = V(demi, demi, (hauteur - bas) / 2)
    coeur = V(0, 0, bas + demis[2])
    masses = []
    for i in range(lobes):
        zz = 1 - 1.72 * (i + 0.5) / lobes + 0.25 * haut
        zz = max(-0.86, min(0.94, zz))
        a, rr = i * 2.39996 + t.uniform(-0.35, 0.35), math.sqrt(max(0.0, 1 - zz * zz))
        r = gros * demi * t.uniform(0.82, 1.18)
        d = V(rr * math.cos(a), rr * math.sin(a), zz) * t.uniform(0.86, 1.1)
        portee = np.maximum(demis - V(r, r, r * plat), 0.05 * demi)
        masses.append((coeur + d * portee, V(r, r, r * plat)))
    masses.append((coeur - V(0, 0, 0.1 * demis[2]), V(demi * 0.42, demi * 0.42, demis[2] * 0.55)))
    couronne(m, masses, coeur, taille * demi * t.uniform(0.94, 1.06), serre, **reste)
    charpente(m, masses[:-1], hauteur, bas, rayon or hauteur * 0.022, tiges=tiges, courbe=0.02)
    return m


def conifere(graine, hauteur, demi, clair=False, jeunesse=0.0):
    m = Modele(graine)
    m.A = chambery.conifere(graine, 0, hauteur, demi, jeunesse=jeunesse, clair=clair)
    return m


def pin(graine, hauteur, demi, tronc=0.55, etages=6, plat=0.46, penche=0.0):
    """Un pin des bois : un fût nu, et des plateaux d'aiguilles inégaux portés par quelques grosses branches."""
    m = Modele(graine)
    t = m.t
    masses, coeur = [], V(penche * hauteur * 0.7, 0, hauteur * (1 + tronc) / 2)
    for i in range(etages):
        f, a = i / max(1, etages - 1), i * 2.39996 + t.uniform(-0.4, 0.4)
        r = demi * (0.62 - 0.12 * f) * t.uniform(0.8, 1.15)
        ecart = demi * (0.62 * (1 - f) ** 0.6) * t.uniform(0.8, 1.1)
        z = hauteur * (tronc + (1 - tronc) * (0.12 + 0.80 * f))
        masses.append((V(math.cos(a) * ecart + penche * z, math.sin(a) * ecart, z), V(r, r, r * plat)))
    couronne(m, masses, coeur, 0.40 * demi, 2.1, rangee=0, nu=0.0, genre=1.0, tombe=0.0, pousse=0.55)
    charpente(m, masses, hauteur, hauteur * tronc * 0.8, hauteur * 0.018, ecorce=0, courbe=0.03)
    return m


def parasol(graine, hauteur, demi, tronc=0.62):
    """Un pin parasol : une calotte large et plate sur un fût nu qui se divise haut."""
    m = Modele(graine)
    t = m.t
    z = hauteur * (tronc + 0.55 * (1 - tronc))
    masses = [(V(0, 0, z + 0.16 * demi), V(0.52 * demi, 0.52 * demi, 0.30 * demi))]
    for i in range(7):
        a, r = 6.283 * i / 7 + t.uniform(-0.2, 0.2), demi * t.uniform(0.34, 0.44)
        masses.append((V(math.cos(a) * 0.60 * demi, math.sin(a) * 0.60 * demi, z + t.uniform(-0.05, 0.05) * demi), V(r, r, 0.26 * demi)))
    couronne(m, masses, V(0, 0, z - 0.35 * demi), 0.27 * demi, 1.35, rangee=0, nu=0.0, genre=1.0, tombe=0.0, pousse=0.75, bas=0.22)
    charpente(m, masses[1:], hauteur, hauteur * tronc * 0.8, hauteur * 0.026, ecorce=0, courbe=0.03)
    return m


def colonne(graine, hauteur, demi, serre=1.0, ventre=0.32):
    """Un cyprès : un fuseau serré, tous ses rameaux dressés le long de l'axe."""
    m = Modele(graine)
    t = m.t
    nombre = round(230 * serre)
    for i in range(nombre):
        h = 0.03 + 0.95 * (i + 0.5) / nombre
        r = demi * (min(1.0, h / ventre) ** 0.55 if h < ventre else max(0.0, 1 - ((h - ventre) / (1 - ventre)) ** 1.7) ** 0.8) * t.uniform(0.85, 1.12)
        a = i * 2.39996
        p = V(math.cos(a) * r, math.sin(a) * r, h * hauteur)
        l = hauteur * 0.105 * t.uniform(0.8, 1.2)
        vers = V(math.cos(a) * 0.16, math.sin(a) * 0.16, 1.0)
        m.A.carte(p - V(0, 0, 0.5 * l), vers, V(math.cos(a), math.sin(a), 0.2), l, t.choice((1, 3)), 0, 1, 2, 0, 0.12, V(0, 0, h * hauteur - 0.4 * demi), demi * 1.1, 1.0, 0.0, 0.3)
    m.A.branche([V(0, 0, -0.3), V(0, 0, hauteur * 0.5), V(0, 0, hauteur * 0.93)], [hauteur * 0.022, hauteur * 0.014, 0.02], 6, 0, 0, 0.5)
    return m


def saule(graine, hauteur, demi):
    """Un saule du bord de l'eau : une charpente large, et des rameaux qui retombent en rideau."""
    m = feuillu(graine, hauteur, demi, tronc=0.2, lobes=9, gros=0.44, haut=0.5, serre=0.8, taille=0.36, tombe=0.55, pousse=-0.1)
    t = m.t
    for i in range(90):
        a, f = i * 2.39996, math.sqrt((i + 0.5) / 90)
        p = V(math.cos(a) * demi * f, math.sin(a) * demi * f, hauteur * (0.93 - 0.33 * f * f))
        l = hauteur * t.uniform(0.22, 0.34)
        m.A.carte(p, V(math.cos(a) * 0.35, math.sin(a) * 0.35, -1), V(math.cos(a), math.sin(a), 0.4), l, t.randrange(4), 1, 2, 2, 0.05, 0.2, V(0, 0, hauteur * 0.55), demi, 0.5, 1.0, 0.3)
    return m


def tetard(graine, tronc, gerbe):
    m = Modele(graine)
    m.A = chambery.tetard(graine, 0, tronc, gerbe)
    return m


def palmier(graine, hauteur, palme):
    """Un dattier : un stipe écailleux, une gerbe de palmes arquées, des régimes sous elles."""
    m = Modele(graine)
    t = m.t
    penche = V(t.uniform(-0.05, 0.05), t.uniform(-0.05, 0.05), 0)
    tete = penche * hauteur + V(0, 0, hauteur)
    n = 26
    for i in range(n):  # les anneaux du stipe, un clair, un sombre
        f0, f1 = i / n, (i + 1) / n
        r = 0.27 + 0.10 * (1 - f0) ** 4 + 0.05 * (i % 2)
        for q in range(8):
            a, b = 6.2832 * q / 8, 6.2832 * (q + 1) / 8
            m.face([penche * hauteur * f + V(math.cos(x) * r, math.sin(x) * r, hauteur * f) for x, f in ((a, f0), (b, f0), (b, f1), (a, f1))], lin(126, 106, 82) if i % 2 else lin(92, 76, 60), 0.0)
    for i in range(46):
        a, f = i * 2.39996 + t.uniform(-0.15, 0.15), (i + 0.5) / 46
        pente, l = math.radians(84 - 118 * f ** 1.05 + t.uniform(-6, 6)), palme * t.uniform(0.86, 1.08)
        p, d = tete.copy(), _direction(a, pente)
        cote = V(-math.sin(a), math.cos(a), 0)
        vieux = max(0.0, (f - 0.84) / 0.16)
        vert = tuple(x * (1 - vieux) + y * vieux for x, y in zip(lin(*((104, 122, 66) if i % 3 else (120, 134, 74))), lin(150, 126, 82)))
        k = 14
        for s in range(k):
            suivant = p + d * l / k
            large = palme * 0.15 * math.sin(math.pi * min(1.0, 0.10 + 0.9 * (s + 0.5) / k)) ** 0.6
            haut = np.cross(d, cote)
            haut *= 1 if haut[2] >= 0 else -1
            for sens in (-1, 1):  # deux folioles de chaque côté de la nervure, relevées en gouttière
                for g in (0.0, 0.5):
                    q0 = p + (suivant - p) * g
                    q1 = p + (suivant - p) * (g + 0.34)
                    bout = q0 + (cote * sens * 0.86 + d * 0.55 + haut * 0.30) * large
                    m.face([q0, q1, bout], vert)
            p = suivant
            d = d + V(0, 0, -0.115 - 0.05 * f)
            d /= np.linalg.norm(d)
    return m


def roseaux(graine, hauteur, demi, nombre=150):
    m = Modele(graine)
    t = m.t
    for i in range(nombre):
        a, r = i * 2.39996, demi * math.sqrt((i + 0.5) / nombre) * t.uniform(0.85, 1.1)
        p, h = V(math.cos(a) * r, math.sin(a) * r, 0), hauteur * t.uniform(0.6, 1.05) * (1 - 0.3 * (r / demi) ** 2)
        plie, b = _direction(t.uniform(0, 6.28), 0) * h * t.uniform(0.05, 0.3), t.uniform(0, 3.14)
        cote = V(math.cos(b), math.sin(b), 0) * hauteur * 0.022
        c = lin(*t.choice(((128, 136, 76), (146, 144, 88), (110, 124, 66), (164, 150, 102))))
        m.face([p - cote, p + cote, p + plie * 0.35 + V(0, 0, h * 0.62) + cote * 0.7, p + plie * 0.35 + V(0, 0, h * 0.62) - cote * 0.7], c)
        m.face([p + plie * 0.35 + V(0, 0, h * 0.62) - cote * 0.7, p + plie * 0.35 + V(0, 0, h * 0.62) + cote * 0.7, p + plie + V(0, 0, h)], c)
        if i % 5 == 0:  # l'épi
            q = p + plie + V(0, 0, h)
            m.face([q - cote * 1.3, q + cote * 1.3, q + cote * 0.8 + V(0, 0, h * 0.16), q - cote * 0.8 + V(0, 0, h * 0.16)], lin(118, 88, 62), 0.0)
    return m


def buisson(graine, hauteur, demi, lobes=5, fleur=None, serre=1.1, **reste):
    m = feuillu(graine, hauteur, demi, tronc=0.02, lobes=lobes, gros=0.52, serre=serre, taille=0.42, tiges=3, rayon=hauteur * 0.02, **reste)
    if fleur:
        for i in range(900):
            a, zz = i * 2.39996, 1 - (i + 0.5) / 900
            p = V(math.cos(a) * demi * math.sqrt(1 - zz * zz), math.sin(a) * demi * math.sqrt(1 - zz * zz), hauteur * (0.35 + 0.66 * zz)) * m.t.uniform(0.86, 1.03)
            u, v = _direction(m.t.uniform(0, 6.28), m.t.uniform(-0.6, 0.6)) * 0.036 * demi, _direction(m.t.uniform(0, 6.28), m.t.uniform(0.3, 1.2)) * 0.036 * demi
            m.face([p - u, p - v, p + u, p + v], lin(*fleur), 0.0)
    return m


def rocher(graine, demi, plat=0.62, blocs=1):
    """Un bloc éboulé : un solide taillé par des plans au hasard, posé dans l'herbe."""
    import bmesh
    m = Modele(graine)
    t = m.t
    for b in range(blocs):
        r = demi * (1.0 if b == 0 else t.uniform(0.35, 0.6))
        ou = V(0, 0, 0) if b == 0 else _direction(b * 2.4 + t.uniform(-0.4, 0.4), 0) * demi * t.uniform(0.75, 1.05)
        corps = bmesh.new()
        bmesh.ops.create_icosphere(corps, subdivisions=3, radius=1.0)
        for _ in range(15):
            n = V(t.gauss(0, 1), t.gauss(0, 1), t.gauss(0, 1))
            n /= np.linalg.norm(n)
            bmesh.ops.bisect_plane(corps, geom=corps.verts[:] + corps.edges[:] + corps.faces[:], plane_co=n * t.uniform(0.60, 0.86), plane_no=n, clear_outer=True)
            bords = [e for e in corps.edges if len(e.link_faces) == 1]
            if bords:
                bmesh.ops.edgeloop_fill(corps, edges=bords)
        bmesh.ops.triangulate(corps, faces=corps.faces[:])
        tour, large = t.uniform(0, 6.28), t.uniform(0.75, 1.0)
        for f in corps.faces:
            pts = []
            for v in f.verts:
                x, y, z = v.co.x * r * large, v.co.y * r, v.co.z * r * plat + 0.30 * r * plat
                pts.append(ou + V(x * math.cos(tour) - y * math.sin(tour), x * math.sin(tour) + y * math.cos(tour), z))
            g = t.uniform(0.86, 1.10)
            mousse = f.normal.z > 0.72 and t.random() < 0.35
            c = lin(142, 146, 104) if mousse else lin(158, 154, 146)
            m.face(pts, tuple(v * g for v in c), 0.0)
        corps.free()
    return m


# ---------- La flore ----------
# Une essence : la couleur de son feuillage, celle de son bois, et ses variantes. `nue` : combien d'entre elles ont leur image d'hiver.
class Essence:
    def __init__(self, feuille, bois, variantes, nue=0, contraste=0.75):
        self.feuille, self.bois, self.variantes, self.nue, self.contraste = lin(*feuille), lin(*bois), variantes, nue, contraste


FLORE = {
    "chene": Essence((94, 110, 52), (104, 90, 74), [
        lambda: feuillu(3, 17, 9.4, 0.17, 12, 0.42), lambda: feuillu(11, 15, 8.4, 0.15, 10, 0.46, plat=0.8), lambda: feuillu(23, 19, 8.8, 0.2, 13, 0.40)], 2),
    "hetre": Essence((88, 116, 54), (136, 130, 120), [
        lambda: feuillu(7, 23, 7.6, 0.2, 13, 0.44, taille=0.32), lambda: feuillu(19, 20, 7.8, 0.18, 11, 0.47, taille=0.32), lambda: feuillu(43, 25, 7.2, 0.24, 13, 0.45, taille=0.33)], 2),
    "tilleul": Essence((112, 128, 58), (108, 96, 82), [
        lambda: feuillu(109, 19, 8.2, 0.16, 8, 0.54, serre=1.15), lambda: feuillu(113, 16, 7.6, 0.18, 7, 0.56, serre=1.1)], 1),
    "frene": Essence((106, 126, 66), (122, 114, 100), [
        lambda: feuillu(67, 23, 6.6, 0.3, 11, 0.42, haut=0.7, serre=0.85, taille=0.36), lambda: feuillu(71, 21, 7.2, 0.28, 10, 0.44, haut=0.8, serre=0.8, taille=0.36)], 1),
    "bouleau": Essence((130, 144, 72), (206, 202, 192), [
        lambda: feuillu(31, 17, 3.9, 0.24, 10, 0.50, serre=0.62, taille=0.42, tombe=0.3, pousse=0.1, rayon=0.24), lambda: feuillu(37, 15, 3.5, 0.2, 9, 0.52, serre=0.6, taille=0.44, tombe=0.3, pousse=0.1, tiges=2, rayon=0.24)], 1),
    "peuplier": Essence((116, 134, 70), (134, 126, 108), [
        lambda: feuillu(51, 27, 4.3, 0.14, 13, 0.60, serre=1.0, taille=0.40, pousse=0.8), lambda: feuillu(57, 24, 4.8, 0.16, 12, 0.56, serre=0.95, taille=0.40, pousse=0.7)], 1),
    "saule": Essence((136, 148, 96), (110, 98, 80), [lambda: saule(127, 12.5, 6.6), lambda: tetard(131, 2.4, 3.3)], 1),
    "fruitier": Essence((110, 130, 62), (106, 90, 74), [
        lambda: feuillu(83, 5.6, 2.9, 0.24, 7, 0.50, serre=0.9, taille=0.36), lambda: feuillu(89, 6.6, 2.6, 0.24, 7, 0.52, serre=0.9, taille=0.36)], 1),
    "meleze": Essence((122, 138, 70), (116, 92, 72), [lambda: conifere(53, 25, 5.0, clair=True), lambda: conifere(61, 20, 4.4, clair=True)], 1),
    "epicea": Essence((72, 94, 60), (98, 80, 66), [lambda: conifere(3, 29, 4.7), lambda: conifere(11, 25, 4.5), lambda: conifere(17, 21, 3.8)]),
    "sapin": Essence((78, 100, 74), (112, 104, 94), [lambda: conifere(29, 24, 5.7), lambda: conifere(47, 18, 4.9)]),
    "pin": Essence((92, 108, 72), (150, 104, 72), [
        lambda: pin(5, 21, 5.4), lambda: pin(13, 18, 5.0, 0.5, 5, 0.5, 0.05), lambda: pin(27, 16, 5.2, 0.42, 6, 0.54, -0.07)]),
    "parasol": Essence((88, 108, 58), (138, 104, 78), [lambda: parasol(9, 15, 7.6), lambda: parasol(21, 13, 6.4, 0.58)]),
    "cypres": Essence((70, 88, 56), (112, 94, 76), [lambda: colonne(15, 17, 1.9), lambda: colonne(33, 14, 2.1, ventre=0.4)]),
    "olivier": Essence((138, 144, 106), (128, 114, 96), [
        lambda: feuillu(39, 6.2, 3.7, 0.24, 7, 0.46, serre=0.85, taille=0.34, tiges=2, rayon=0.34), lambda: feuillu(41, 5.4, 3.3, 0.26, 6, 0.48, serre=0.8, taille=0.36, tiges=2, rayon=0.36)]),
    "yeuse": Essence((78, 92, 50), (96, 84, 70), [lambda: feuillu(73, 10, 6.0, 0.12, 9, 0.48, serre=1.3, taille=0.27), lambda: feuillu(79, 8.5, 5.4, 0.1, 8, 0.52, serre=1.3, taille=0.28)]),
    "palmier": Essence((104, 122, 66), (118, 98, 76), [lambda: palmier(5, 12.5, 4.7), lambda: palmier(8, 9.5, 4.4)]),
    "buisson": Essence((102, 118, 60), (110, 96, 80), [lambda: buisson(97, 2.7, 2.0), lambda: buisson(101, 2.1, 2.3, 6), lambda: buisson(107, 3.6, 2.1, 6)], 1),
    "genet": Essence((112, 124, 58), (104, 96, 70), [lambda: buisson(117, 2.4, 2.2, 6, fleur=(214, 176, 54))]),
    "bruyere": Essence((104, 100, 66), (100, 84, 70), [lambda: buisson(119, 1.3, 2.3, 7, fleur=(150, 104, 134), plat=0.5)]),
    "roseau": Essence((130, 138, 80), (120, 110, 80), [lambda: roseaux(7, 3.0, 2.2), lambda: roseaux(14, 2.4, 2.5, 170)]),
    "rocher": Essence((140, 140, 130), (158, 154, 146), [lambda: rocher(2, 3.6), lambda: rocher(9, 3.0, 0.9, 3), lambda: rocher(16, 3.2, 0.5, 4), lambda: rocher(31, 2.8, 1.25, 2)]),
}


# ---------- Les images ----------

def _noeud(arbre, genre, **entrees):
    n = arbre.nodes.new(genre)
    for cle, valeur in entrees.items():
        n.inputs[cle].default_value = valeur
    return n


def matiere(nom, passe, essence, planche, nue):
    """La matière d'un arbre pour une passe : sa couleur nue, ce qu'il reçoit du soleil ou du ciel, ou ce que la neige y tient."""
    m = bpy.data.materials.new(nom)
    m.use_nodes = True
    a = m.node_tree
    a.nodes.clear()
    n, l = a.nodes, a.links
    etat = n.new("ShaderNodeVertexColor" if hasattr(bpy.types, "ShaderNodeVertexColor") else "ShaderNodeAttribute")
    if etat.bl_idname == "ShaderNodeVertexColor":
        etat.layer_name = "Etat"
        genre = etat.outputs["Alpha"]
    else:
        etat.attribute_name = "Etat"
        genre = etat.outputs["Alpha"]
    feuille = n.new("ShaderNodeMath")
    feuille.operation = "GREATER_THAN"
    feuille.inputs[1].default_value = 0.25
    l.new(genre, feuille.inputs[0])
    if planche is None:  # modelé : la couleur est celle de la face
        teinte, alpha = etat.outputs["Color"], None
    else:
        uv, bas, image = n.new("ShaderNodeUVMap"), n.new("ShaderNodeUVMap"), n.new("ShaderNodeTexImage")
        uv.uv_map, bas.uv_map, image.image = "UVMap", "Nu", planche
        separe, joint, moins = n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeCombineXYZ"), n.new("ShaderNodeMath")
        rangs = n.new("ShaderNodeSeparateXYZ")
        moins.operation = "MULTIPLY_ADD"
        moins.inputs[1].default_value = -0.25 if nue else 0.0
        l.new(uv.outputs[0], separe.inputs[0])
        l.new(bas.outputs[0], rangs.inputs[0])
        l.new(rangs.outputs[0], moins.inputs[0])
        l.new(separe.outputs[1], moins.inputs[2])
        l.new(separe.outputs[0], joint.inputs[0])
        l.new(moins.outputs[0], joint.inputs[1])
        l.new(joint.outputs[0], image.inputs[0])
        alpha = image.outputs[1]
        # La planche ne donne que ses clairs et ses sombres ; l'essence donne la couleur.
        gris, force, melange = n.new("ShaderNodeRGBToBW"), n.new("ShaderNodeMath"), n.new("ShaderNodeMix")
        l.new(image.outputs[0], gris.inputs[0])
        moyenne = n.new("ShaderNodeMath")
        moyenne.operation = "DIVIDE"
        moyenne.inputs[1].default_value = 0.10
        l.new(gris.outputs[0], moyenne.inputs[0])
        force.operation = "POWER"
        force.inputs[1].default_value = essence.contraste
        l.new(moyenne.outputs[0], force.inputs[0])
        melange.data_type = "RGBA"
        melange.inputs[6].default_value = (*essence.bois, 1)
        melange.inputs[7].default_value = (*(essence.bois if nue else essence.feuille), 1)
        l.new(feuille.outputs[0], melange.inputs[0])
        produit = n.new("ShaderNodeVectorMath")
        produit.operation = "SCALE"
        l.new(melange.outputs[2], produit.inputs[0])
        l.new(force.outputs[0], produit.inputs["Scale"])
        teinte = produit.outputs[0]
    sortie = n.new("ShaderNodeOutputMaterial")
    if passe in ("couleur", "masque"):
        corps = n.new("ShaderNodeEmission")
        if passe == "couleur":
            l.new(teinte, corps.inputs[0])
        else:  # rouge : une feuille ; vert : ce que la neige y tient
            geometrie, z, joint2, borne = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeCombineXYZ"), n.new("ShaderNodeMath")
            borne.operation = "MAXIMUM"
            borne.inputs[1].default_value = 0.0
            l.new(geometrie.outputs["Normal"], z.inputs[0])
            l.new(z.outputs[2], borne.inputs[0])
            if nue:
                joint2.inputs[0].default_value = 0.0
            else:
                l.new(feuille.outputs[0], joint2.inputs[0])
            l.new(borne.outputs[0], joint2.inputs[1])
            l.new(joint2.outputs[0], corps.inputs[0])
        rendu = corps.outputs[0]
    else:
        # Une feuille laisse passer un peu du jour qui l'éclaire de l'autre côté.
        diffus, travers, mele = _noeud(a, "ShaderNodeBsdfDiffuse", Color=(BLANC, BLANC, BLANC, 1)), _noeud(a, "ShaderNodeBsdfTranslucent", Color=(BLANC, BLANC, BLANC, 1)), n.new("ShaderNodeMixShader")
        part = n.new("ShaderNodeMath")
        part.operation = "MULTIPLY"
        part.inputs[1].default_value = 0.0 if nue else 0.30
        l.new(feuille.outputs[0], part.inputs[0])
        l.new(part.outputs[0], mele.inputs[0])
        l.new(diffus.outputs[0], mele.inputs[1])
        l.new(travers.outputs[0], mele.inputs[2])
        rendu = mele.outputs[0]
    if alpha is not None:
        vide, decoupe = n.new("ShaderNodeBsdfTransparent"), n.new("ShaderNodeMixShader")
        l.new(alpha, decoupe.inputs[0])
        l.new(vide.outputs[0], decoupe.inputs[1])
        l.new(rendu, decoupe.inputs[2])
        rendu = decoupe.outputs[0]
    l.new(rendu, sortie.inputs[0])
    return m


def mailler(nom, modele):
    """Les objets d'un arbre : ce qui se lit dans la planche, et ce qui se modèle."""
    objets = []
    if modele.A.f:
        objets.append((chambery.maillage(nom + " planche", modele.A), True))
    if modele.f:
        m = bpy.data.meshes.new(nom + " modele")
        m.from_pydata(modele.p, [], modele.f)
        c = m.color_attributes.new(name="Etat", type="FLOAT_COLOR", domain="CORNER")
        c.data.foreach_set("color", [v for f, t in zip(modele.f, modele.c) for _ in f for v in t])
        m.update()
        objets.append((bpy.data.objects.new(nom + " modele", m), False))
    return objets


def _image(scene, tampon, nom, largeur, hauteur):
    scene.render.filepath = str(tampon / f"{nom}.exr")
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(scene.render.filepath, check_existing=False)
    pixels = np.empty(largeur * hauteur * 4, np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(hauteur, largeur, 4)


def ecran(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - 0.055)


def photographier(essences):
    """Rend les cases (silhouette, hauteur de vue) → couleur, lumière ; et la fiche de chaque silhouette."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    planche = bpy.data.images.load(str(ACTIFS / "Montagne" / "Textures" / "arbres_c.png"))
    planche.colorspace_settings.name = "sRGB"
    planche.alpha_mode = "CHANNEL_PACKED"
    silhouettes = []
    for nom in essences:
        e = FLORE[nom]
        for k, faire in enumerate(e.variantes):
            modele = faire()
            tout = np.array(modele.A.p + modele.p)
            bas, haut = max(float(tout[:, 2].min()), 0.0), float(tout[:, 2].max())
            demi = max((haut - bas) / 2, float(np.abs(tout[:, :2]).max())) * 1.05
            objets = mailler(f"{nom}_{k}", modele)
            for nue in (False, True) if k < e.nue else (False,):
                silhouettes.append(dict(essence=nom, variante=k, nue=nue, milieu=(bas + haut) / 2, demi=demi, objets=[(o.data, p) for o, p in objets], fiche=e))
            print(f"FLORE {nom}_{k} : {haut:.1f} m de haut, {2 * float(np.abs(tout[:, :2]).max()):.1f} de large, {modele.A.triangles() + len(modele.f)} faces")
    n = len(silhouettes)
    cote = math.ceil(math.sqrt(n))
    lignes = math.ceil(n / cote)
    largeur, hauteur = cote * CASE, lignes * CASE
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.data.type = "ORTHO"
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.ortho_scale = 2.0 * cote
    camera.data.clip_end = 1e6
    scene.collection.objects.link(camera)
    scene.camera = camera
    soleil = bpy.data.objects.new("Soleil", bpy.data.lights.new("Soleil", "SUN"))
    soleil.data.energy, soleil.data.angle = math.pi / LUMIERE[2], math.radians(2.0)
    import mathutils
    soleil.rotation_euler = mathutils.Vector(LUMIERE).to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(soleil)
    # Le ciel : clair en haut, et le sol qui rend un peu de jour par-dessous.
    monde = bpy.data.worlds.new("Ciel")
    monde.use_nodes = True
    a = monde.node_tree
    a.nodes.clear()
    fond, sortie, coord, z, rampe = a.nodes.new("ShaderNodeBackground"), a.nodes.new("ShaderNodeOutputWorld"), a.nodes.new("ShaderNodeTexCoord"), a.nodes.new("ShaderNodeSeparateXYZ"), a.nodes.new("ShaderNodeValToRGB")
    decale = a.nodes.new("ShaderNodeMath")
    decale.operation = "MULTIPLY_ADD"
    decale.inputs[1].default_value = decale.inputs[2].default_value = 0.5
    rampe.color_ramp.elements[0].position, rampe.color_ramp.elements[0].color = 0.44, (0.16, 0.16, 0.16, 1)
    rampe.color_ramp.elements[1].position, rampe.color_ramp.elements[1].color = 0.62, (1, 1, 1, 1)
    a.links.new(coord.outputs["Generated"], z.inputs[0])
    a.links.new(z.outputs[2], decale.inputs[0])
    a.links.new(decale.outputs[0], rampe.inputs[0])
    a.links.new(rampe.outputs[0], fond.inputs[0])
    a.links.new(fond.outputs[0], sortie.inputs[0])
    scene.world = monde
    scene.render.engine = "CYCLES"
    scene.cycles.use_denoising, scene.cycles.transparent_max_bounces, scene.cycles.max_bounces, scene.cycles.diffuse_bounces, scene.cycles.transmission_bounces = False, 96, 3, 3, 3
    scene.cycles.sample_clamp_direct = scene.cycles.sample_clamp_indirect = 0
    chambery.carte_graphique(scene)
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y = largeur, hauteur
    scene.render.image_settings.file_format, scene.render.image_settings.color_mode, scene.render.image_settings.color_depth = "OPEN_EXR", "RGBA", "32"
    scene.view_settings.view_transform = "Raw"
    tampon = ICI / "sorties" / "cache" / "silhouettes"
    tampon.mkdir(parents=True, exist_ok=True)
    poses = []
    for s in silhouettes:
        for maille, de_planche in s["objets"]:
            o = bpy.data.objects.new("pose", maille.copy())
            o.data.materials.clear()
            o.data.materials.append(None)
            scene.collection.objects.link(o)
            poses.append((s, o, de_planche))
    matieres = {passe: [matiere(f"{passe} {i}", "couleur" if passe == "couleur" else "masque" if passe == "masque" else "jour", s["fiche"], planche if dp else None, s["nue"]) for i, (s, _, dp) in enumerate(poses)] for passe in ("couleur", "masque", "jour")}
    cases = np.zeros((n, len(ELEVATIONS), CASE, CASE, 8), np.float32)
    for c, elevation in enumerate(ELEVATIONS):
        e = math.radians(elevation)
        vers = mathutils.Vector((0, -math.cos(e), math.sin(e)))
        droite, dessus = mathutils.Vector((1, 0, 0)), mathutils.Vector((0, math.sin(e), math.cos(e)))
        camera.rotation_euler = mathutils.Matrix((droite, dessus, vers)).transposed().to_euler()
        camera.location = vers * 5e4
        for s, o, _ in poses:
            i = next(k for k, x in enumerate(silhouettes) if x is s)
            x, y = 2.0 * (i % cote) - cote + 1, lignes - 1 - 2.0 * (i // cote)
            r = 1 / s["demi"]
            # Chacun à sa profondeur, très loin des autres : aucun ne fait d'ombre à son voisin.
            centre = droite * x + dessus * y + vers * (37.0 * ((i * 29) % n) - 18.0 * n)
            o.scale = (r, r, r)
            o.location = centre - mathutils.Vector((0, 0, s["milieu"] * r))
        for passe, echantillons in (("couleur", ECHANTILLONS), ("masque", ECHANTILLONS), ("soleil", ECHANTILLONS * 2), ("ciel", ECHANTILLONS * 2)):
            scene.cycles.samples = echantillons
            for (s, o, _), mat in zip(poses, matieres["jour" if passe in ("soleil", "ciel") else passe]):
                o.data.materials[0] = mat
            soleil.hide_render = passe != "soleil"
            fond.inputs[1].default_value = 1.0 if passe == "ciel" else 0.0
            px = _image(scene, tampon, f"{passe}-{elevation}", largeur, hauteur)
            for i in range(n):
                x0, y0 = (i % cote) * CASE, (lignes - 1 - i // cote) * CASE
                case = px[y0:y0 + CASE, x0:x0 + CASE]
                part = np.maximum(case[..., 3:4], 1e-4)
                if passe == "couleur":
                    cases[i, c, ..., 0:3], cases[i, c, ..., 3] = case[..., :3] / part, case[..., 3]
                elif passe == "masque":
                    cases[i, c, ..., 6], cases[i, c, ..., 7] = case[..., 0] / part[..., 0], case[..., 1] / part[..., 0]
                else:
                    cases[i, c, ..., 4 if passe == "soleil" else 5] = case[..., :3].mean(-1) / part[..., 0] / BLANC
        print(f"FLORE vue à {elevation}°")
    return silhouettes, cases


def planche_finale(silhouettes, cases):
    """Range les cases, étale chaque couleur hors de sa découpe, et écrit les deux images et la fiche."""
    couleur, lumiere = np.zeros((RANGEES * CASE, COLONNES * CASE, 4), np.float32), np.zeros((RANGEES * CASE, COLONNES * CASE, 4), np.float32)
    par_ligne = COLONNES // len(ELEVATIONS)
    fiche = []
    for i, s in enumerate(silhouettes):
        rangee, premiere = i // par_ligne, (i % par_ligne) * len(ELEVATIONS)
        for c in range(len(ELEVATIONS)):
            k = cases[i, c]
            # Un pixel vide tout autour de la case : agrandie, elle ne montre rien de sa voisine.
            a = k[..., 3].copy()
            a[[0, -1]] = a[:, [0, -1]] = 0
            plein = chambery._boucher(np.concatenate([k[..., :3], k[..., 4:8]], -1), a)
            # La première ligne d'une image de Blender est en bas, comme celle d'une texture d'Unity.
            y0, x0 = rangee * CASE, (premiere + c) * CASE
            couleur[y0:y0 + CASE, x0:x0 + CASE, :3], couleur[y0:y0 + CASE, x0:x0 + CASE, 3] = ecran(plein[..., :3]), np.clip(a, 0, 1)
            lumiere[y0:y0 + CASE, x0:x0 + CASE] = np.clip(np.stack([plein[..., 3] / 1.6, plein[..., 4] / 1.1, plein[..., 5], plein[..., 6]], -1), 0, 1)
        fiche.append(dict(essence=s["essence"], nue=s["nue"], case=rangee * COLONNES + premiere, milieu=round(s["milieu"], 3), demi=round(s["demi"], 3)))
    return couleur, lumiere, dict(cote=CASE, colonnes=COLONNES, rangees=RANGEES, elevations=list(ELEVATIONS), soleil=1.6, ciel=1.1, silhouettes=fiche)


def apercu(silhouettes, cases, chemin):
    """Chaque silhouette éclairée comme dans le jeu, sur un fond d'herbe, une ligne par hauteur de vue."""
    n = len(silhouettes)
    par = 16
    blocs = math.ceil(n / par)
    image = np.zeros((blocs * len(ELEVATIONS) * CASE, par * CASE, 3), np.float32) + np.array(lin(104, 118, 62), np.float32)
    for i in range(n):
        for c in range(len(ELEVATIONS)):
            k = cases[i, c]
            jour = 0.74 * k[..., 4:5] * np.array([1.07, 1.0, 0.89]) + 0.34 * k[..., 5:6] * np.array([0.84, 0.95, 1.12])
            y0, x0 = image.shape[0] - ((i // par) * len(ELEVATIONS) + c + 1) * CASE, (i % par) * CASE
            a = k[..., 3:4]
            image[y0:y0 + CASE, x0:x0 + CASE] = image[y0:y0 + CASE, x0:x0 + CASE] * (1 - a) + k[..., :3] * jour * a
    chambery._ecrire(ecran(image), Path(chemin))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--apercu")
    p.add_argument("--seulement")
    o = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    vues, prises = photographier(o.seulement.split(",") if o.seulement else list(FLORE))
    if o.apercu:
        apercu(vues, prises, o.apercu)
    if not o.seulement:
        c_, l_, f_ = planche_finale(vues, prises)
        chambery._ecrire(c_, SORTIE / "arbres-de-carte.png")
        chambery._ecrire(l_, SORTIE / "arbres-de-carte-lumiere.png")
        (ACTIFS / "Montagne" / "Modeles" / "arbres-de-carte.json").write_text(json.dumps(f_, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"FLORE {len(vues)} silhouettes")
