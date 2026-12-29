"""Fabrique les arbres de la ville de montagne dans Blender et les exporte pour Unity.

    blender -b -Y -P 3d/local3d/montagne/arbres.py                          la planche et les arbres
    blender -b -Y -P 3d/local3d/montagne/arbres.py -- --sans-planche        les arbres seuls
    blender -b -Y -P 3d/local3d/montagne/arbres.py -- --apercu <image.png>  une vue de tous les arbres

Un arbre de près est un tronc, des branches et des cartes de feuillage. Les cartes viennent de vrais rameaux modélisés
(Poly Haven, CC0), photographiés de dessus : `arbres_c.png` porte leur couleur et leur découpe, `arbres_n.png` leur
normale. La planche est une grille de quatre cases sur quatre :

    rangée 0   quatre rameaux de sapin
    rangée 1   quatre rameaux feuillus
    rangée 2   les mêmes, nus : un feuillu ou un mélèze passe de l'une à l'autre quand ses feuilles tombent
    rangée 3   deux écorces, deux touffes d'herbe haute

La couleur d'un sommet dit au jeu : rouge, la lumière qui entre dans la couronne ; vert, le hasard de la carte ; bleu,
ce que le vent plie ; alpha, 0 le bois, 1 un feuillage persistant, 0,5 un feuillage qui tombe. La seconde coordonnée de
texture dit de combien de rangées descendre pour trouver le rameau nu.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import urllib.request

import bpy
import numpy as np

ICI = Path(__file__).resolve().parent
UNITY = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D" / "Montagne"
CACHE = ICI / "sorties" / "cache" / "modeles"
NAVIGATEUR = {"User-Agent": "Forge/1.0 (jeu libre, github.com/PLiagre/Forge)"}
COTE, CASES = 2048, 4
MARGE = 10  # pixels vides autour d'une case : ses réductions ne débordent pas sur la voisine
METRES = {0: (2.1, 2.1, 2.1, 1.8), 1: (2.0, 2.0, 1.8, 1.7)}  # le côté de chaque case, rangée 0 puis rangées 1 et 2


# ---------- Les sources ----------

def _lire(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=NAVIGATEUR), timeout=900) as reponse:
        return reponse.read()


def telecharger(modele: str) -> Path:
    """Le fichier Blender d'un modèle de Poly Haven et ses textures 1K, md5 vérifiés ; rien n'est redemandé deux fois."""
    dossier = CACHE / modele
    cible = dossier / f"{modele}.blend"
    if (dossier / "complet").exists():
        return cible
    fiche = json.loads(_lire(f"https://api.polyhaven.com/files/{modele}"))["blend"]["1k"]["blend"]
    for nom, entree in ((cible.name, fiche), *fiche.get("include", {}).items()):
        chemin = (dossier / nom).resolve()
        if dossier.resolve() not in chemin.parents:
            raise RuntimeError(f"{modele} : chemin hors du dossier, {nom}")
        octets = _lire(entree["url"])
        if hashlib.md5(octets).hexdigest() != entree["md5"]:
            raise RuntimeError(f"{modele}, {nom} : md5 différent de celui du catalogue")
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(octets)
    (dossier / "complet").touch()
    return cible


def importer(modele: str, noms) -> dict:
    """Les objets nommés d'un modèle, ajoutés à la scène courante sans exécuter aucun script du fichier."""
    with bpy.data.libraries.load(str(telecharger(modele)), link=False) as (source, cible):
        cible.objects = [n for n in source.objects if n in set(noms)]
    trouves = {o.name.split(".")[0]: o for o in cible.objects if o}
    absents = [n for n in noms if n not in trouves]
    if absents:
        raise RuntimeError(f"{modele} : objets absents, {absents}")
    return trouves


# ---------- La planche ----------

def _emission(materiau, passe: str):
    """Remplace un matériau par ce que la planche demande : sa couleur nue, ou sa normale vue de dessus."""
    arbre = materiau.node_tree
    n, l = arbre.nodes, arbre.links
    images = {}
    for t in n:
        if t.type == "TEX_IMAGE" and t.image:
            nom = t.image.name.lower()
            for cle in ("alpha", "diff", "nor"):
                if f"_{cle}" in nom and "dry" not in nom:
                    images[cle] = t
    sortie = next((x for x in n if x.type == "OUTPUT_MATERIAL" and x.is_active_output), None) or n.new("ShaderNodeOutputMaterial")
    lumiere = n.new("ShaderNodeEmission")
    if passe == "couleur":
        if "diff" in images:
            l.new(images["diff"].outputs[0], lumiere.inputs[0])
    else:
        geometrie, relief = n.new("ShaderNodeNewGeometry"), None
        source = geometrie.outputs["Normal"]
        if "nor" in images:
            images["nor"].image.colorspace_settings.name = "Non-Color"
            relief = n.new("ShaderNodeNormalMap")
            l.new(images["nor"].outputs[0], relief.inputs[1])
            source = relief.outputs[0]
        echelle = n.new("ShaderNodeVectorMath")
        echelle.operation = "MULTIPLY_ADD"
        echelle.inputs[1].default_value = echelle.inputs[2].default_value = (0.5, 0.5, 0.5)
        l.new(source, echelle.inputs[0])
        l.new(echelle.outputs[0], lumiere.inputs[0])
    if "alpha" in images:
        images["alpha"].image.colorspace_settings.name = "Non-Color"
        vide, melange = n.new("ShaderNodeBsdfTransparent"), n.new("ShaderNodeMixShader")
        l.new(images["alpha"].outputs[0], melange.inputs[0])
        l.new(vide.outputs[0], melange.inputs[1])
        l.new(lumiere.outputs[0], melange.inputs[2])
        l.new(melange.outputs[0], sortie.inputs[0])
    else:
        l.new(lumiere.outputs[0], sortie.inputs[0])


def _bois(nom, couleur):
    m = bpy.data.materials.new(nom)
    m.use_nodes = True
    m["teinte"] = couleur
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    return m


def _emission_de_bois(m, passe):
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    sortie, lumiere = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeEmission")
    if passe == "couleur":
        bruit, rampe = n.new("ShaderNodeTexNoise"), n.new("ShaderNodeValToRGB")
        bruit.inputs["Scale"].default_value = 26
        c = m["teinte"]
        rampe.color_ramp.elements[0].color, rampe.color_ramp.elements[1].color = (c[0] * 0.55, c[1] * 0.55, c[2] * 0.55, 1), (c[0] * 1.5, c[1] * 1.5, c[2] * 1.5, 1)
        l.new(bruit.outputs[0], rampe.inputs[0])
        l.new(rampe.outputs[0], lumiere.inputs[0])
    else:
        g, e = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeVectorMath")
        e.operation = "MULTIPLY_ADD"
        e.inputs[1].default_value = e.inputs[2].default_value = (0.5, 0.5, 0.5)
        l.new(g.outputs["Normal"], e.inputs[0])
        l.new(e.outputs[0], lumiere.inputs[0])
    l.new(lumiere.outputs[0], sortie.inputs[0])


def squelette(graine: int, longueur: float):
    """Un rameau feuillu à plat : un axe vers +y, des rameaux de part et d'autre. Rend des tiges (points, rayon) et les
    points où s'attachent les bouquets (position, direction, taille)."""
    tirage = random.Random(graine)
    tiges, bouquets = [], []

    def tige(p, angle, l, r, rang):
        points, a = [np.array(p, float)], angle
        k = max(3, round(l / 0.16))
        for i in range(k):
            a += tirage.uniform(-0.16, 0.16) + (0.05 if angle < 0 else -0.05) * (rang > 0)
            points.append(points[-1] + np.array([math.sin(a), math.cos(a), 0]) * (l / k) + (0, 0, tirage.uniform(-0.012, 0.012)))
        tiges.append((points, r))
        for i in range(1, k + 1):
            reste = 1 - i / k
            if rang < 3 and i < k and l > 0.2:
                for cote in (-1, 1):
                    if tirage.random() < (0.92 if rang == 0 else 0.62):
                        ll = l * (0.52 if rang == 0 else 0.5) * (0.35 + 0.65 * math.sin(math.pi * min(1, (i / k) ** 0.75 * 0.86 + 0.1))) * tirage.uniform(0.8, 1.15)
                        if ll > 0.07:
                            tige(points[i], a + cote * tirage.uniform(0.62, 0.98), ll, r * 0.55, rang + 1)
            if (rang == 2 and i % 2 == 0) or i == k and rang < 3 or (rang == 1 and tirage.random() < 0.5):
                bouquets.append((points[i], a + tirage.uniform(-0.5, 0.5), tirage.uniform(0.75, 1.15) * (0.75 + 0.25 * reste)))

    tige((0, 0.0, 0), 0.0, longueur, 0.011, 0)
    return tiges, bouquets


def _tiges(nom, tiges, materiau, decalage):
    """Les tiges d'un rameau, en tubes triangulaires."""
    pts, faces = [], []
    for points, r in tiges:
        debut = len(pts)
        for i, p in enumerate(points):
            t = np.array(points[min(i + 1, len(points) - 1)]) - points[max(i - 1, 0)]
            t /= max(np.linalg.norm(t), 1e-9)
            a = np.array([t[1], -t[0], 0])
            a /= max(np.linalg.norm(a), 1e-9)
            b = np.cross(t, a)
            rr = r * (1 - 0.65 * i / len(points)) + 0.0026
            pts += [tuple(p + decalage + (a * math.cos(q) + b * math.sin(q)) * rr) for q in (0.5, 2.6, 4.7)]
        for i in range(len(points) - 1):
            for q in range(3):
                a, b = debut + i * 3 + q, debut + i * 3 + (q + 1) % 3
                faces.append((a, b, b + 3, a + 3))
    m = bpy.data.meshes.new(nom)
    m.from_pydata(pts, [], faces)
    m.materials.append(materiau)
    o = bpy.data.objects.new(nom, m)
    bpy.context.scene.collection.objects.link(o)
    return o


def _plan(nom, x, y, l, h, chemin, chemin_normale):
    """Une écorce : une image qui remplit sa case."""
    m = bpy.data.meshes.new(nom)
    m.from_pydata([(x, y, 0), (x + l, y, 0), (x + l, y + h, 0), (x, y + h, 0)], [], [(0, 1, 2, 3)])
    uv = m.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", [0, 0, 1, 0, 1, 1, 0, 1])
    mat = bpy.data.materials.new(nom)
    mat.use_nodes = True
    n = mat.node_tree.nodes
    n.clear()
    for c, suffixe in ((chemin, "_diff"), (chemin_normale, "_nor")):
        t = n.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(c))
        t.image.name = nom + suffixe
    m.materials.append(mat)
    o = bpy.data.objects.new(nom, m)
    bpy.context.scene.collection.objects.link(o)
    return o


def _boucher(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Prolonge la couleur sous le vide, de proche en proche : les réductions de la texture n'ont pas de liseré noir."""
    pyramide = [(rgb * alpha[..., None], alpha)]
    while pyramide[-1][1].shape[0] > 1:
        c, a = pyramide[-1]
        moitie = lambda x: (x[0::2, 0::2] + x[1::2, 0::2] + x[0::2, 1::2] + x[1::2, 1::2]) / 4
        pyramide.append((moitie(c), moitie(a)))
    fond = pyramide[-1][0] / np.maximum(pyramide[-1][1], 1e-6)[..., None]
    for c, a in reversed(pyramide[:-1]):
        fond = fond.repeat(2, 0).repeat(2, 1)
        fond = np.where(a[..., None] > 1e-3, c / np.maximum(a, 1e-3)[..., None], fond)
    return fond


def _ecrire(pixels: np.ndarray, chemin: Path):
    """Un PNG 8 bits, première ligne en bas comme Blender les range."""
    h, l, k = pixels.shape
    image = bpy.data.images.new(chemin.stem, l, h, alpha=k == 4)
    image.alpha_mode = "STRAIGHT"
    image.colorspace_settings.name = "Non-Color"
    plein = np.ones((h, l, 4), np.float32)
    plein[..., :k] = pixels
    image.pixels.foreach_set(plein.ravel())
    image.filepath_raw, image.file_format = str(chemin), "PNG"
    image.save()
    bpy.data.images.remove(image)


def _rendre(scene, chemin: Path) -> np.ndarray:
    scene.render.filepath = str(chemin)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(chemin))
    image.colorspace_settings.name = "Non-Color"
    pixels = np.empty(COTE * COTE * 4, np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(COTE, COTE, 4)


def carte_graphique(scene):
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        scene.cycles.device = "GPU"
    except (KeyError, TypeError, AttributeError) as erreur:
        print(f"ARBRES sans carte graphique : {erreur}")


def planche():
    """Photographie les rameaux de dessus, d'aplomb : une case mesure un mètre dans cette scène."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene, utile = bpy.context.scene, 1 - 2 * MARGE * CASES / COTE
    coin = lambda colonne, rangee: (colonne + 0.5, CASES - 1 - rangee + MARGE * CASES / COTE)  # le pied du rameau
    lies = []

    def poser(o, x, y, echelle, angle=0.0, z=0.0, autour=None):
        c = o.copy()
        c.location, c.rotation_euler, c.scale = (x, y, z), autour or (0, 0, angle), (echelle,) * 3
        scene.collection.objects.link(c)
        lies.append(c)
        return c

    sapin = importer("fir_sapling_medium", [f"fir_sapling_medium_twigs_{n}_LOD0" for n in ("a", "b", "tips_c", "tips_d")])
    bois = _bois("Rameau", (0.115, 0.095, 0.078))
    for k in range(4):
        # Un vrai rameau de sapin est un plan serré : un axe, et de part et d'autre des brindilles qui se touchent.
        tirage, e, (x, y) = random.Random(200 + k), utile / METRES[0][k], coin(k, 0)
        long = METRES[0][k] * 0.96
        brin = lambda nom, l0, p, a, l: poser(sapin[f"fir_sapling_medium_twigs_{nom}_LOD0"], x + p[0] * e, y + p[1] * e, e * l / l0, z=0.03 + tirage.uniform(-0.03, 0.03),
                                              autour=(tirage.uniform(-0.12, 0.12), tirage.uniform(-0.25, 0.25), a))
        o = _tiges(f"Axe {k}", [([np.array([0, long * i / 6, 0]) for i in range(7)], 0.013)], bois, np.zeros(3))
        o.location, o.scale = (x, y, 0), (e,) * 3
        rangs = 11
        for i in range(rangs):
            f = i / rangs
            for cote in (-1, 1):
                l = long * 0.52 * min(1.0, 0.45 + 2.4 * f) * (1 - f) ** 0.62 * tirage.uniform(0.86, 1.12)
                nom, l0 = (("b", 1.5) if l > 0.5 else ("tips_c", 0.74)) if tirage.random() < 0.75 else (("tips_d", 1.86) if l > 0.6 else ("tips_c", 0.74))
                brin(nom, l0, (0, long * (0.05 + 0.86 * f) + tirage.uniform(-0.03, 0.03)), -cote * math.radians(58 - 24 * f + tirage.uniform(-6, 6)), l)
        brin("tips_c", 0.74, (0, long * 0.74), tirage.uniform(-0.05, 0.05), long * 0.26)
        brin("b", 1.5, (0, long * 0.42), tirage.uniform(-0.1, 0.1), long * 0.45)
    feuilles = importer("tree_small_02", [f"tree_small_02_leaves_{c}_LOD0" for c in "abc"])
    for k in range(4):
        metres = METRES[1][k]
        tiges, bouquets = squelette(31 + 7 * k, metres * 0.8)
        # Le rameau, avec puis sans ses feuilles, à la même place dans sa case.
        larges = np.array([p for t, _ in tiges for p in t])
        x0, e = (larges[:, 0].min() + larges[:, 0].max()) / 2, utile / metres
        for rangee in (1, 2):
            x, y = coin(k, rangee)
            o = _tiges(f"Tiges {k} {rangee}", tiges, bois, np.array([-x0, 0, 0]))
            o.location, o.scale = (x, y, 0), (e,) * 3
        tirage = random.Random(k)
        x, y = coin(k, 1)
        for p, a, t in bouquets:
            o = feuilles[f"tree_small_02_leaves_{tirage.choice('abc')}_LOD0"]
            poser(o, x + (p[0] - x0) * e, y + p[1] * e, e * t * 0.8, z=0.02 + tirage.uniform(0, 0.05), autour=(tirage.uniform(-0.45, 0.45), tirage.uniform(-0.6, 0.6), -a))
    for k, (source, nom) in enumerate((("pine_bark", "Ecorce de sapin"), ("bark_brown_01", "Ecorce de hetre"))):
        dossier = ICI / "sorties" / "cache" / "ecorces" / source
        cartes = []
        for cle in ("Diffuse", "nor_gl"):
            chemin = dossier / f"{cle}.jpg"
            if not chemin.exists():
                entree = json.loads(_lire(f"https://api.polyhaven.com/files/{source}"))[cle]["1k"]["jpg"]
                octets = _lire(entree["url"])
                if hashlib.md5(octets).hexdigest() != entree["md5"]:
                    raise RuntimeError(f"{source}, carte {cle} : md5 différent de celui du catalogue")
                chemin.parent.mkdir(parents=True, exist_ok=True)
                chemin.write_bytes(octets)
            cartes.append(chemin)
        _plan(nom, k, 0, 1, 1, *cartes)
    herbes = importer("grass_medium_01", [f"grass_medium_01_geonodes_{t}_LOD0" for t in ("tall_a", "tall_b", "tall_c", "mid_b", "mid_c", "large_b")])
    for k, (genres, nombre) in enumerate(((("tall_a", "tall_b", "tall_c"), 26), (("mid_b", "mid_c", "large_b", "tall_c"), 22))):
        x, y = coin(2 + k, 3)
        tirage = random.Random(90 + k)
        for i in range(nombre):
            o = herbes[f"grass_medium_01_geonodes_{tirage.choice(genres)}_LOD0"]
            poser(o, x + tirage.uniform(-0.33, 0.33), y - 0.01, tirage.uniform(1.6, 2.5) * (1 if k == 0 else 1.25), z=tirage.uniform(-0.2, 0.2), autour=(-math.pi / 2 + tirage.uniform(-0.15, 0.15), 0, tirage.uniform(-0.16, 0.16)))

    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", CASES
    camera.location = (CASES / 2, CASES / 2, 10)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.transparent_max_bounces = 64, False, 64
    carte_graphique(scene)
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = COTE
    scene.render.image_settings.file_format, scene.render.image_settings.color_mode = "PNG", "RGBA"
    scene.render.image_settings.compression = 15
    materiaux = {m.name: m for m in bpy.data.materials if m.use_nodes and m is not bois}
    rendus, tampon = {}, ICI / "sorties" / "cache" / "planche"
    tampon.mkdir(parents=True, exist_ok=True)
    for passe in ("couleur", "normale"):
        for m in materiaux.values():
            _emission(m, passe)
        _emission_de_bois(bois, passe)
        # Une couleur sort en valeurs d'écran, une normale telle quelle.
        scene.view_settings.view_transform = "Standard" if passe == "couleur" else "Raw"
        rendus[passe] = _rendre(scene, tampon / f"{passe}.png")
    couleur, alpha = rendus["couleur"][..., :3], rendus["couleur"][..., 3]
    normale = _boucher(rendus["normale"][..., :3], rendus["normale"][..., 3])
    # Une feuille vue par-dessous regarde quand même la caméra.
    v = normale * 2 - 1
    v[v[..., 2] < 0] *= -1
    v[..., 2] = np.maximum(v[..., 2], 0.25)
    v /= np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-6)
    _ecrire(np.concatenate([_boucher(couleur, alpha), alpha[..., None]], -1), UNITY / "Textures" / "arbres_c.png")
    _ecrire(v * 0.5 + 0.5, UNITY / "Textures" / "arbres_n.png")
    print("ARBRES planche faite, couverture par rangée :", [round(float(alpha[(3 - r) * 512:(4 - r) * 512].mean()), 3) for r in range(4)])


# ---------- Les arbres ----------

class Arbre:
    """Un arbre en construction : des sommets avec leur normale, des triangles et des quadrilatères."""

    def __init__(self, graine):
        self.t = random.Random(graine)
        self.p, self.n, self.uv, self.c, self.nu, self.f = [], [], [], [], [], []

    def sommet(self, p, n, uv, c, nu=0.0):
        self.p.append(tuple(float(x) for x in p))
        self.n.append(tuple(float(x) for x in n / max(np.linalg.norm(n), 1e-9)))
        self.uv.append(uv)
        self.c.append(c)
        self.nu.append(nu)
        return len(self.p) - 1

    def branche(self, points, rayons, cotes, ecorce, plie=0.0, lumiere=0.8):
        """Un tronc ou une branche. Son écorce se répète en miroir d'un anneau au suivant : la case n'a pas de couture."""
        points = [np.asarray(p, float) for p in points]
        anneaux, e1 = [], None
        for i, p in enumerate(points):
            d = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
            d /= max(np.linalg.norm(d), 1e-9)
            if e1 is None:
                e1 = np.cross(d, (0.13, 1, 0.09))
            e1 = e1 - d * (e1 @ d)
            e1 /= max(np.linalg.norm(e1), 1e-9)
            e2 = np.cross(d, e1)
            v, anneau = i % 2, []
            for q in range(cotes + 1):
                a = 2 * math.pi * q / cotes
                r = e1 * math.cos(a) + e2 * math.sin(a)
                u = (ecorce + 0.04 + 0.92 * abs(q / cotes * 2 - 1)) / CASES
                anneau.append(self.sommet(p + r * rayons[i], r, (u, (0.03 + 0.94 * v) / CASES), (lumiere, 0.5, plie * i / max(1, len(points) - 1), 0.0)))
            anneaux.append(anneau)
        for a, b in zip(anneaux, anneaux[1:]):
            for q in range(cotes):
                self.f.append((a[q], a[q + 1], b[q + 1], b[q]))

    def carte(self, base, vers, dessus, taille, colonne, rangee, lignes=2, larges=2, tombe=0.0, pli=0.0, centre=None, rayon=1.0,
              genre=1.0, nu=0.0, bas=0.45, moitie=0):
        """Une carte de feuillage : la case (colonne, rangee) posée à `base`, qui pousse vers `vers`, sa face vers
        `dessus`. `tombe` courbe son bout vers le sol, `pli` abaisse ses bords. Sa normale regarde hors de la couronne."""
        vers = np.asarray(vers, float) / np.linalg.norm(vers)
        cote = np.cross(vers, dessus)
        cote /= max(np.linalg.norm(cote), 1e-9)
        face = np.cross(cote, vers)
        hasard = self.t.random()
        grille = []
        for j in range(lignes + 1):
            ligne = []
            for i in range(larges + 1):
                x, y = i / larges - 0.5, j / lignes
                if moitie:
                    x = i / larges * 0.5 * moitie
                p = np.asarray(base, float) + cote * (x * taille) + vers * (y * taille) - face * (abs(x) * 2 * pli * taille)
                p = p - np.array([0, 0, 1.0]) * (tombe * y * y * taille)
                n = face
                lum = 1.0
                if centre is not None:
                    dehors = (p - centre) / rayon
                    lum = bas + (1 - bas) * min(1.0, float(np.linalg.norm(dehors)))
                    n = face * 0.35 * (1 if face[2] >= 0 else -1) + dehors / max(np.linalg.norm(dehors), 1e-6) * 0.75 + np.array([0, 0, 0.25])
                marge = MARGE / COTE
                u = colonne / CASES + marge + (x + 0.5) * (1 / CASES - 2 * marge)
                v = 1 - (rangee + 1) / CASES + marge + y * (1 / CASES - 2 * marge)
                ligne.append(self.sommet(p, n, (u, v), (lum, hasard, 0.25 + 0.75 * y, genre), nu))
            grille.append(ligne)
        for a, b in zip(grille, grille[1:]):
            for i in range(larges):
                self.f.append((a[i], a[i + 1], b[i + 1], b[i]))

    def triangles(self):
        return sum(len(f) - 2 for f in self.f)


def conifere(graine, n, hauteur, demi, jeunesse=0.0, clair=False):
    """Un sapin, ou un mélèze plus clairsemé (`clair`) : des verticilles serrés, les branches du bas tombent, celles du
    haut se dressent. Une carte verticale sous chaque branche lui donne son épaisseur vue de côté."""
    A = Arbre(graine)
    t = A.t
    penche = np.array([t.uniform(-0.012, 0.012), t.uniform(-0.012, 0.012)])
    axe = lambda z: np.array([penche[0] * z + 0.05 * math.sin(z * 0.5 + graine), penche[1] * z + 0.05 * math.cos(z * 0.43 + graine), z])
    k = 9 if n == 0 else 4
    A.branche([axe(hauteur * i / k - (0.4 if i == 0 else 0)) for i in range(k + 1)], [hauteur * 0.0125 * (1 - i / k) ** 0.8 + 0.012 for i in range(k + 1)], 7 if n == 0 else 4, 0, 0.12, 0.6)
    z, pas = hauteur * (0.05 if jeunesse else t.uniform(0.09, 0.14)), hauteur * (0.030 if not clair else 0.037) * (1 if n == 0 else 1.75)
    tour = t.uniform(0, 6)
    while z < hauteur * 0.975:
        h = z / hauteur
        large = demi * ((1 - h) ** 0.78 * (1 if h > 0.2 else 0.8 + h) + 0.06)
        nombre = max(3, round((5.6 if not clair else 4.4) * (1 - 0.3 * h)))
        for b in range(nombre):
            a = tour + 2 * math.pi * b / nombre + t.uniform(-0.3, 0.3)
            l = large * t.uniform(0.78, 1.14)
            releve = math.radians(-20 + 62 * h ** 1.4 + t.uniform(-7, 7)) + (0.12 if clair else 0)
            vers = np.array([math.cos(a) * math.cos(releve), math.sin(a) * math.cos(releve), math.sin(releve)])
            zz = z + t.uniform(-0.3, 0.3) * pas
            colonne = t.choice((0, 1, 2, 3)) if h < 0.8 else t.choice((1, 3))
            tombe = (0.16 if h < 0.7 else 0.04) * (0.6 if clair else 1)
            centre = axe(max(0.5, zz - 0.25 * large))
            genre, nu = (0.5, 2.0) if clair else (1.0, 0.0)
            A.carte(axe(zz), vers, (0, 0, 1), l * (1.05 if n == 0 else 1.25), colonne, 0, 2 if n == 0 else 1, 2, tombe, 0.13, centre, max(large, 0.4), genre, nu, 0.28)
            if n == 0 or b % 2 == 0:
                # Le rideau : la moitié d'un rameau, debout sous la branche.
                A.carte(axe(zz) + vers * l * 0.12, vers, np.cross(vers, (0, 0, 1)), l * 0.86, t.choice((0, 2)), 0, 1, 1, tombe * 0.9, 0, centre, max(large, 0.4), genre, nu, 0.2, moitie=1)
        z += pas * t.uniform(0.85, 1.15) * (1 - 0.35 * h)
        tour += 2.4
    # La flèche.
    for q in range(2):
        A.carte(axe(hauteur * 0.93), (0.02, 0.01, 1), (math.cos(q * 1.57), math.sin(q * 1.57), 0), hauteur * 0.07, 1, 0, 1, 2, 0, 0, axe(hauteur * 0.93), 1.0, 0.5 if clair else 1.0, 2.0 if clair else 0.0, 0.6)
    return A


def feuillu(graine, n, hauteur, demi, tronc=0.24, serre=1.0, dresse=0.0, tiges=1, persistant=False):
    """Un feuillu : un tronc qui se divise, des charpentières, et une couronne bosselée remplie de rameaux qui se dénudent,
    chacun tenu à la charpente par une branche. `persistant` : un if ou un buis, dont les rameaux d'aiguilles restent verts."""
    A = Arbre(graine)
    t = A.t
    bas = hauteur * tronc * 0.85
    centre = np.array([0, 0, (bas + hauteur) / 2 + 0.03 * hauteur])
    demis = np.array([demi, demi, (hauteur - bas) / 2])
    bosses = [(t.uniform(0, 6.28), t.uniform(0, 6.28)) for _ in range(3)]

    def bord(d):
        """Jusqu'où va la couronne depuis son centre, dans la direction d ; plus large en bas, bosselée."""
        a = math.atan2(d[1], d[0])
        r = 1 / math.sqrt(sum((d[i] / demis[i]) ** 2 for i in range(3)))
        r *= 1 + 0.13 * math.sin(2 * a + bosses[0][0] + d[2] * 2) + 0.10 * math.sin(3 * a + bosses[1][0] - d[2] * 3) + 0.06 * math.sin(5 * a + bosses[2][0])
        return r * (1 - 0.1 * max(0, d[2]) * (1 - dresse))

    charpente = []  # des points du bois, avec leur rayon : les rameaux s'y accrochent

    def branche(points, r0, r1, cotes, plie, lumiere=0.7):
        k = len(points) - 1
        A.branche(points, [r0 + (r1 - r0) * i / k for i in range(k + 1)], cotes, 1, plie, lumiere)
        for p, q in zip(points, points[1:]):
            charpente.extend(p + (q - p) * f for f in (0.33, 0.66, 1.0))

    rt = hauteur * 0.0165 / math.sqrt(tiges)
    for tige in range(tiges):
        a0 = t.uniform(0, 6.28) if tiges == 1 else 6.28 * tige / tiges + t.uniform(-0.4, 0.4)
        incline = np.array([math.cos(a0), math.sin(a0), 0]) * (0.42 if tiges > 1 else 0.03)
        k = (7 if tiges == 1 else 4) if n == 0 else 3
        haut = hauteur * (0.84 if tiges == 1 else 0.7)
        onde = 0.012 * hauteur
        fut = [incline * (haut * i / k) + np.array([onde * math.sin(i * 1.3 + graine) * (i > 0), onde * math.cos(i * 1.1 + graine) * (i > 0), haut * i / k - (0.4 if i == 0 else 0)]) for i in range(k + 1)]
        A.branche(fut, [rt * (1.3 if i == 0 else (1 - i / k) ** 0.75) + 0.014 for i in range(k + 1)], 8 if n == 0 else 4, 1, 0.1, 0.65)
        charpente.extend(p for p in fut if p[2] > bas)
        if n:
            continue
        tour = t.uniform(0, 6)
        nombre = round((11 if tiges == 1 else 4) * serre)
        for b in range(nombre):
            f = b / max(1, nombre - 1)
            z = bas + (haut * 0.9 - bas) * f ** 0.9
            q = min(k - 0.001, z / haut * k)
            p = fut[int(q)] * (1 - q % 1) + fut[int(q) + 1] * (q % 1)
            tour += 2.399 + t.uniform(-0.3, 0.3)
            pente = math.radians(16 + 40 * f + 28 * dresse + t.uniform(-7, 7))
            d = np.array([math.cos(tour) * math.cos(pente), math.sin(tour) * math.cos(pente), math.sin(pente)])
            l = 0.72 * bord(np.array([d[0], d[1], d[2] * 0.6])) * (1 - 0.45 * f)
            points = [p]
            for i in range(4):
                d = d + np.array([t.uniform(-0.17, 0.17), t.uniform(-0.17, 0.17), 0.13 + t.uniform(-0.08, 0.1)])
                d /= np.linalg.norm(d)
                points.append(points[-1] + d * l / 4)
            branche(points, rt * (0.55 - 0.25 * f), 0.018, 5, 0.3)
            for s in range(3 if l > 2 else 2):
                i = 1 + s
                e = np.cross(d, (0, 0, 1)) * (1 if s % 2 else -1) * t.uniform(0.6, 1.0) + d * 0.7 + np.array([0, 0, t.uniform(0, 0.5)])
                e /= np.linalg.norm(e)
                branche([points[i], points[i] + e * l * 0.2, points[i] + e * l * 0.4 + np.array([0, 0, 0.05 * l])], rt * 0.2, 0.012, 3, 0.5)

    # La couronne : des rameaux répartis sur toute sa surface, et quelques-uns dedans.
    taille = max(0.42 * demi, 0.5) if tiges == 1 else 0.62 * demi
    nombre = round((190 if tiges == 1 else 70) * serre) if n == 0 else round((165 if tiges == 1 else 44) * serre)
    if n:
        taille *= 1.12
    bois = np.array(charpente)
    for i in range(nombre):
        zz = 1 - 2 * (i + 0.5) / nombre * 0.93
        a = i * 2.39996 + t.uniform(-0.25, 0.25)
        rr = math.sqrt(max(0.0, 1 - zz * zz))
        d = np.array([rr * math.cos(a), rr * math.sin(a), zz])
        fond = t.uniform(0.86, 1.03) if i % 4 else t.uniform(0.5, 0.75)
        bout = centre + d * bord(d) * fond
        dehors = (bout - centre) / np.linalg.norm(bout - centre)
        l = taille * t.uniform(0.82, 1.2)
        # Un rameau pousse vers le dehors et vers la lumière, jamais tout à fait droit.
        vers = dehors * 0.8 + np.array([t.uniform(-0.55, 0.55), t.uniform(-0.55, 0.55), 0.35 + t.uniform(-0.3, 0.3)])
        vers /= np.linalg.norm(vers)
        pied = bout - vers * l * 0.8
        dessus = np.array([t.uniform(-0.75, 0.75), t.uniform(-0.75, 0.75), 1.0]) + dehors * 0.5
        genre, rangee, nu = (1.0, 0, 0.0) if persistant else (0.5, 1, 1.0)
        A.carte(pied, vers, dessus, l, t.randrange(4), rangee, 1, 2 if n == 0 else 1, 0.06, 0.16 if n == 0 else 0, centre, float(demis.mean()), genre, nu, 0.34)
        if n == 0:
            proche = bois[np.argmin(((bois - pied) ** 2).sum(1) + 2.0 * np.maximum(0, bois[:, 2] - pied[2]) ** 2)]
            if 0.15 < np.linalg.norm(proche - pied) < 0.7 * demi:
                A.branche([proche, pied + vers * l * 0.15], [0.016 + 0.0012 * hauteur, 0.008], 3, 1, 0.5, 0.55)
    return A


def tetard(graine, n, tronc, gerbe):
    """Un saule têtard : un tronc court, creusé à la taille et renflé à la tête, d'où part une gerbe de longues perches. On le
    coupe tous les quatre ans pour ses osiers : il ne fait jamais d'ombre à la rive."""
    A = Arbre(graine)
    t = A.t
    penche = (t.uniform(-0.14, 0.14), t.uniform(-0.14, 0.14))
    axe = lambda z: np.array([penche[0] * z + 0.06 * math.sin(z * 1.9 + graine), penche[1] * z + 0.06 * math.cos(z * 1.6 + graine), z])
    profil = [(-0.4, 0.50), (0.15, 0.42), (0.40 * tronc, 0.31), (0.74 * tronc, 0.34), (0.93 * tronc, 0.50), (1.04 * tronc, 0.44), (1.11 * tronc, 0.03)]
    if n:
        profil = [profil[0], profil[2], profil[4], profil[6]]
    A.branche([axe(z) for z, _ in profil], [e * t.uniform(0.94, 1.06) for _, e in profil], 10 if n == 0 else 5, 1, 0.0, 0.62)
    tete, nombre = axe(tronc * 1.03), 30 if n == 0 else 15
    centre, rayon = tete + np.array([0, 0, 0.45 * gerbe]), 0.8 * gerbe
    for b in range(nombre):
        a, f = b * 2.39996 + t.uniform(-0.3, 0.3), math.sqrt((b + 0.5) / nombre)
        pente = math.radians(86 - 58 * f + t.uniform(-7, 7))
        d = np.array([math.cos(a) * math.cos(pente), math.sin(a) * math.cos(pente), math.sin(pente)])
        l = gerbe * t.uniform(0.72, 1.08) * (1 - 0.18 * f)
        points = [tete + np.array([math.cos(a), math.sin(a), 0]) * 0.34 * f - np.array([0, 0, 0.12 * f])]
        for i in range(4):  # la perche monte, puis ploie sous son poids
            d = d + np.array([math.cos(a) * 0.05, math.sin(a) * 0.05, -0.035 - 0.05 * i * f])
            d /= np.linalg.norm(d)
            points.append(points[-1] + d * l / 4)
        if n == 0:
            A.branche(points, [0.032, 0.026, 0.02, 0.013, 0.006], 3, 1, 0.55, 0.7)
        for i, part in ((1, 0.46), (2, 0.48), (3, 0.5)) if n == 0 else ((1, 0.78), (2, 0.74)):
            vers = points[i + 1] - points[i] + np.array([t.uniform(-0.12, 0.12), t.uniform(-0.12, 0.12), 0.02]) * l
            A.carte(points[i], vers, (t.uniform(-1, 1), t.uniform(-1, 1), 0.5), l * part * t.uniform(0.9, 1.15), t.randrange(4), 1, 1, 2 if n == 0 else 1, 0.1, 0.14 if n == 0 else 0, centre, rayon, 0.5, 1.0, 0.4)
    return A


# Une espèce : ce qui la dessine, ses variantes. Les tailles sont celles d'un bel arbre ; le jeu les fait varier.
ESPECES = {
    "sapin": [lambda n: conifere(3, n, 22.0, 4.6), lambda n: conifere(11, n, 18.5, 4.3), lambda n: conifere(29, n, 14.0, 3.7), lambda n: conifere(41, n, 7.0, 2.5, jeunesse=1)],
    "meleze": [lambda n: conifere(53, n, 21.0, 4.8, clair=True), lambda n: conifere(61, n, 16.5, 4.1, clair=True)],
    "hetre": [lambda n: feuillu(7, n, 17.5, 5.6), lambda n: feuillu(19, n, 15.0, 5.2, tronc=0.2), lambda n: feuillu(43, n, 11.5, 3.9, tronc=0.18, serre=0.85)],
    "frene": [lambda n: feuillu(67, n, 18.0, 3.9, tronc=0.3, serre=0.95, dresse=0.8), lambda n: feuillu(71, n, 13.5, 3.2, tronc=0.26, serre=0.8, dresse=0.8)],
    # Un pommier, un poirier plus droit, un vieux noyer étalé.
    "fruitier": [lambda n: feuillu(83, n, 5.2, 2.3, tronc=0.3, serre=0.65), lambda n: feuillu(89, n, 6.3, 1.9, tronc=0.27, serre=0.6, dresse=0.6), lambda n: feuillu(103, n, 7.0, 3.6, tronc=0.24, serre=0.8)],
    "buisson": [lambda n: feuillu(97, n, 2.3, 1.35, tronc=0.05, serre=0.9, tiges=3), lambda n: feuillu(101, n, 1.6, 1.2, tronc=0.04, serre=0.8, tiges=3)],
    # L'arbre d'une place ou d'une porte d'église : large, rond, bas de couronne.
    "tilleul": [lambda n: feuillu(109, n, 14.5, 6.0, tronc=0.2, serre=1.15), lambda n: feuillu(113, n, 11.0, 4.6, tronc=0.23, serre=1.0)],
    "saule": [lambda n: tetard(127, n, 2.3, 2.7), lambda n: tetard(131, n, 1.8, 2.2)],
    # Ce qui reste vert en hiver au milieu des maisons : l'if des cimetières, le houx et le buis des haies.
    "if": [lambda n: feuillu(137, n, 7.6, 2.7, tronc=0.1, serre=1.1, dresse=0.5, persistant=True)],
    "houx": [lambda n: feuillu(139, n, 2.7, 1.25, tronc=0.04, serre=0.95, tiges=3, persistant=True)],
}


def maillage(nom, A: Arbre):
    m = bpy.data.meshes.new(nom)
    m.from_pydata(A.p, [], A.f)
    coins = [i for f in A.f for i in f]
    uv = m.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", [v for i in coins for v in A.uv[i]])
    nu = m.uv_layers.new(name="Nu")
    nu.data.foreach_set("uv", [v for i in coins for v in (A.nu[i], 0.0)])
    m.uv_layers["UVMap"].active_render = True
    c = m.color_attributes.new(name="Etat", type="FLOAT_COLOR", domain="CORNER")
    c.data.foreach_set("color", [v for i in coins for v in A.c[i]])
    m.polygons.foreach_set("use_smooth", [True] * len(A.f))
    m.normals_split_custom_set([A.n[i] for i in coins])
    m.update()
    return bpy.data.objects.new(nom, m)


def fabriquer():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    fiche = {}
    for espece, variantes in ESPECES.items():
        for k, faire in enumerate(variantes):
            triangles = []
            for n in (0, 1):
                A = faire(n)
                bpy.context.scene.collection.objects.link(maillage(f"{espece}_{k}_LOD{n}", A))
                triangles.append(A.triangles())
            p = np.array(faire(0).p)
            fiche[f"{espece}_{k}"] = {"triangles": triangles, "bas": [round(float(v), 3) for v in p.min(0)], "haut": [round(float(v), 3) for v in p.max(0)]}
            print(f"ARBRES {espece}_{k} : {triangles} triangles")
    sortie = UNITY / "Modeles" / "arbres.fbx"
    bpy.ops.export_scene.fbx(filepath=str(sortie), object_types={"MESH"}, axis_forward="-Z", axis_up="Y", bake_space_transform=True,
                             apply_scale_options="FBX_SCALE_ALL", mesh_smooth_type="OFF", use_mesh_modifiers=False, colors_type="LINEAR",
                             add_leaf_bones=False, bake_anim=False, path_mode="STRIP", use_custom_props=False)
    (UNITY / "Modeles" / "arbres.json").write_text(json.dumps({"arbres": fiche}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"ARBRES {len(fiche)} arbres, {sortie.stat().st_size // 1024} Ko")


def apercu(sortie: str):
    """Tous les arbres côte à côte, le premier niveau devant, le second derrière."""
    scene = bpy.context.scene
    m = bpy.data.materials.new("Feuillage")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    o_, pbr = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeBsdfPrincipled")
    t = n.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(UNITY / "Textures" / "arbres_c.png"))
    l.new(t.outputs[0], pbr.inputs["Base Color"])
    l.new(t.outputs[1], pbr.inputs["Alpha"])
    l.new(pbr.outputs[0], o_.inputs[0])
    x = 0.0
    for o in [o for o in scene.objects if o.type == "MESH"]:
        o.data.materials.append(m)
        if o.name.endswith("LOD0"):
            x += o.dimensions.x / 2
        o.location = (x, 0 if o.name.endswith("LOD0") else 26, 0)
        if o.name.endswith("LOD1"):
            x += o.dimensions.x / 2 + 0.8
    c = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    c.data.type, c.data.ortho_scale = "ORTHO", x + 4
    c.location, c.rotation_euler = (x / 2, -80, 28), (math.radians(78), 0, 0)
    s = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN"))
    s.data.energy, s.rotation_euler = 4, (math.radians(50), 0, math.radians(-35))
    for q in (c, s):
        scene.collection.objects.link(q)
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    fond = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    fond.inputs[0].default_value = (0.62, 0.7, 0.82, 1)
    scene.world, scene.camera = w, c
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.transparent_max_bounces = 48, True, 64
    carte_graphique(scene)
    scene.render.resolution_x, scene.render.resolution_y = 2000, 760
    scene.render.filepath = sortie
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sans-planche", action="store_true")
    p.add_argument("--apercu")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if not a.sans_planche:
        planche()
    fabriquer()
    if a.apercu:
        apercu(a.apercu)
