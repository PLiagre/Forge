"""Dessine des corps tels que le jeu les lira : le fichier `.corps`, ses gestes cuits, ses quatre images et son métal.

    blender -b --factory-startup -P 3d/local3d/gens/planches.py -- --vue pres --corps milicien --sortie <image.png>
    ... --vue gestes --corps milicien --gestes garde,pret,frappe --instants 5       une rangée par geste
    ... --vue gestes --corps arbaletrier --gestes recharge --instants 24 --rangees 3  un seul geste, coupé en trois rangées
    ... --vue niveaux --corps milicien                                              chaque niveau de détail, de près puis à sa taille
    ... --vue rang --corps milicien,arbaletrier,sergent                             huit hommes mêlés, chacun ses teintes
    ... --vue controle --corps milicien                                             rien à voir : ce qui se traverse, s'enfonce ou glisse, geste par geste

`--de` dit où sont les corps (le dossier qui contient `Corps/` et `Corps~/`) : celui du jeu si on ne dit rien. Rien n'est écrit que l'image.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

import bpy
import numpy as np

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
sys.dont_write_bytecode = True
BATAILLE = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D" / "Bataille"
DEPUIS_UNITY = np.array([[-1.0, 0, 0], [0, 0, -1], [0, 1, 0]])  # x à droite, y en haut, z devant : vers Blender, le corps regardant vers -y
TEINTES = [  # livrée, seconde étoffe, chausses : ce qu'un pays et le hasard donnent, en couleurs linéaires
    ((0.34, 0.045, 0.035), (0.055, 0.06, 0.075), (0.060, 0.050, 0.042)),
    ((0.42, 0.36, 0.25), (0.26, 0.050, 0.035), (0.050, 0.044, 0.040)),
    ((0.050, 0.10, 0.25), (0.40, 0.34, 0.22), (0.075, 0.055, 0.040)),
    ((0.46, 0.41, 0.31), (0.050, 0.075, 0.045), (0.045, 0.045, 0.055)),
    ((0.40, 0.25, 0.05), (0.045, 0.045, 0.05), (0.085, 0.060, 0.040)),
    ((0.30, 0.050, 0.040), (0.42, 0.37, 0.27), (0.050, 0.045, 0.045)),
    ((0.055, 0.13, 0.075), (0.18, 0.13, 0.08), (0.050, 0.050, 0.055)),
    ((0.44, 0.38, 0.27), (0.09, 0.06, 0.045), (0.070, 0.060, 0.050)),
]


def lire(chemin):
    """Un fichier `.corps` : son en-tête, ses niveaux et ses gestes, en tableaux."""
    octets = Path(chemin).read_bytes()
    if octets[:8] != b"CORPS001":
        raise SystemExit(f"{chemin} n'est pas un corps")
    long_ = struct.unpack("<I", octets[8:12])[0]
    e, debut = json.loads(octets[12:12 + long_]), 12 + long_

    def lot(ou, nombre, sorte, colonnes):
        return np.frombuffer(octets, sorte, nombre * colonnes, debut + ou).reshape(nombre, colonnes)
    niveaux = [{"v": lot(n["position"], n["sommets"], "<f4", 3), "n": lot(n["normale"], n["sommets"], "<f4", 4)[:, :3], "uv": lot(n["uv"], n["sommets"], "<f4", 2),
                "os": lot(n["rangs"], n["sommets"], "u1", 4), "poids": lot(n["poids"], n["sommets"], "u1", 4) / 255.0, "t": lot(n["triangles"], n["indices"] // 3, "<i4", 3)} for n in e["niveaux"]]
    images = lot(e["animation"], e["images_de_gestes"] * e["os"] * 3, "<f4", 4).reshape(e["images_de_gestes"], e["os"], 3, 4)
    return e, niveaux, images


def relire_niveaux(chemin):
    """Les niveaux d'un corps déjà écrit, tels que `gestes_de_guerre.ecrire` les attend."""
    octets = Path(chemin).read_bytes()
    long_ = struct.unpack("<I", octets[8:12])[0]
    e, debut = json.loads(octets[12:12 + long_]), 12 + long_

    def lot(ou, nombre, sorte, colonnes):
        return np.frombuffer(octets, sorte, nombre * colonnes, debut + ou).reshape(nombre, colonnes)
    return [{"v": lot(n["position"], n["sommets"], "<f4", 3), "n": lot(n["normale"], n["sommets"], "<f4", 4)[:, :3], "t": lot(n["tangente"], n["sommets"], "<f4", 4), "uv": lot(n["uv"], n["sommets"], "<f4", 2),
             "os": lot(n["rangs"], n["sommets"], "u1", 4), "poids": lot(n["poids"], n["sommets"], "u1", 4), "triangles": lot(n["triangles"], n["indices"] // 3, "<i4", 3)} for n in e["niveaux"]]


def geste(e, nom):
    for g in e["gestes"]:
        if g["nom"] == nom:
            return g
    raise SystemExit(f"{e['id']} n'a pas de geste {nom}")


def image_a(e, images, nom, u):
    """Les matrices d'un geste à l'instant `u`, entre ses deux images voisines, comme le jeu les lit."""
    g = geste(e, nom)
    boucle = g["vitesse_m_s"] > 0 or nom in BOUCLES or nom == "debout"
    k = u * g["images"] if boucle else u * (g["images"] - 1)
    a = int(k) % g["images"] if boucle else min(int(k), g["images"] - 1)
    b = (a + 1) % g["images"] if boucle else min(a + 1, g["images"] - 1)
    return images[g["debut"] + a] * (1 - (k - int(k))) + images[g["debut"] + b] * (k - int(k))


def plier(n, m):
    """Les sommets et les normales d'un niveau, pliés par ces matrices, dans le repère d'Unity."""
    M = np.einsum("nk,nkij->nij", n["poids"], m[n["os"]])
    v = np.einsum("nij,nj->ni", M[:, :, :3], n["v"]) + M[:, :, 3]
    q = np.einsum("nij,nj->ni", M[:, :, :3], n["n"])
    return v, q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-9)


# ---------- Dessiner ----------

def armes_d_essai():
    """Un écu d'essai, 120 × 144 : de gueules à la croix d'argent, cerné de noir."""
    l, h = 120, 144
    x, y = np.meshgrid((np.arange(l) + 0.5) / l, (h - np.arange(h) - 0.5) / l)
    epaule = 1.2 - math.sqrt(0.75)
    bord = np.where(y <= epaule, np.minimum(x, 1 - x), np.minimum(1 - np.hypot(x, y - epaule), 1 - np.hypot(1 - x, y - epaule)))
    bord = np.minimum(bord, y)
    croix = (np.abs(x - 0.5) < 0.11) | (np.abs(y - 0.5) < 0.11)
    c = np.where(croix[..., None], (0.80, 0.77, 0.68), (0.62, 0.10, 0.08))
    c = np.where((bord < 0.062)[..., None], (0.45, 0.33, 0.18), c)
    c = np.where((bord < 0.022)[..., None], (0.08, 0.06, 0.05), c)
    image = bpy.data.images.new("armes", l, h)
    image.pixels.foreach_set(np.concatenate([c, np.ones((h, l, 1))], 2).astype(np.float32).ravel())
    return image


def matiere_du_corps(ident, dossier, armes):
    """La matière d'un corps, telle que le jeu la compose : ses étoffes teintes, son métal, sa normale."""
    m = bpy.data.materials.new(ident)
    m.use_nodes = True
    a = m.node_tree
    a.nodes.clear()
    lien = a.links.new

    def noeud(genre, **valeurs):
        n = a.nodes.new(genre)
        for k, v in valeurs.items():
            setattr(n, k, v)
        return n

    def image(lettre, suffixe, couleur):
        n = noeud("ShaderNodeTexImage")
        n.image = bpy.data.images.load(str(dossier / f"{ident}_{lettre}.{suffixe}"), check_existing=True)
        n.image.colorspace_settings.name = "sRGB" if couleur else "Non-Color"
        n.image.alpha_mode = "CHANNEL_PACKED"
        return n
    couleur, normale, surface, etoffes = image("c", "jpg", True), image("n", "jpg", False), image("s", "jpg", False), image("r", "png", False)
    masque = noeud("ShaderNodeSeparateColor")
    lien(etoffes.outputs["Color"], masque.inputs[0])
    courant = couleur.outputs["Color"]
    for k, canal in enumerate(("Red", "Green", "Blue")):
        teinte = noeud("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=f"teinte{k}")
        fois = noeud("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        lien(masque.outputs[canal], fois.inputs["Factor"])
        lien(courant, fois.inputs["A"])
        lien(teinte.outputs["Color"], fois.inputs["B"])
        courant = fois.outputs["Result"]
    uv = noeud("ShaderNodeUVMap", uv_map="atlas")
    # L'écu : u de 2 à 3 y lit les armes, sur un bois peint.
    coupe = noeud("ShaderNodeSeparateXYZ")
    lien(uv.outputs["UV"], coupe.inputs[0])
    est_ecu = noeud("ShaderNodeMath", operation="GREATER_THAN")
    est_ecu.inputs[1].default_value = 1.5
    lien(coupe.outputs["X"], est_ecu.inputs[0])
    blason = noeud("ShaderNodeTexImage")
    blason.image = armes
    lien(uv.outputs["UV"], blason.inputs["Vector"])
    choix = noeud("ShaderNodeMix", data_type="RGBA")
    lien(est_ecu.outputs[0], choix.inputs["Factor"])
    lien(courant, choix.inputs["A"])
    lien(blason.outputs["Color"], choix.inputs["B"])
    fond = noeud("ShaderNodeBsdfPrincipled")
    lien(choix.outputs["Result"], fond.inputs["Base Color"])

    def hors_de_l_ecu(prise, valeur):
        """La valeur d'une image, ou celle du bois peint sur la face d'un écu."""
        n = noeud("ShaderNodeMix", data_type="FLOAT")
        lien(est_ecu.outputs[0], n.inputs["Factor"])
        lien(prise, n.inputs["A"])
        n.inputs["B"].default_value = valeur
        return n.outputs["Result"]
    rs = noeud("ShaderNodeSeparateColor")
    lien(surface.outputs["Color"], rs.inputs[0])
    lien(hors_de_l_ecu(rs.outputs["Red"], 0.6), fond.inputs["Roughness"])
    lien(hors_de_l_ecu(etoffes.outputs["Alpha"], 0.0), fond.inputs["Metallic"])
    bosse = noeud("ShaderNodeNormalMap", uv_map="atlas")
    lien(normale.outputs["Color"], bosse.inputs["Color"])
    plein = noeud("ShaderNodeValue")
    plein.outputs[0].default_value = 1.0
    lien(hors_de_l_ecu(plein.outputs[0], 0.0), bosse.inputs["Strength"])
    lien(bosse.outputs["Normal"], fond.inputs["Normal"])
    sortie = noeud("ShaderNodeOutputMaterial")
    lien(fond.outputs[0], sortie.inputs["Surface"])
    return m


class Scene:
    """Des hommes posés dans une image."""

    def __init__(self, dossier):
        self.dossier, self.corps, self.matieres, self.armes = Path(dossier).resolve(), {}, {}, armes_d_essai()

    def lire(self, ident):
        if ident not in self.corps:
            self.corps[ident] = lire(self.dossier / "Corps" / f"{ident}.corps")
            self.matieres[ident] = matiere_du_corps(ident, self.dossier / "Corps~", self.armes)
        return self.corps[ident]

    def dresser(self, ident, nom, u, ou=(0, 0, 0), cap=0.0, niveau=0, teintes=TEINTES[0], taille=1.0):
        """Un homme : son geste à l'instant `u`, sa place, son cap en degrés, ses teintes."""
        e, niveaux, images = self.lire(ident)
        n = niveaux[niveau]
        v, q = plier(n, image_a(e, images, nom, u))
        a = math.radians(cap)
        r = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]]) @ DEPUIS_UNITY
        v, q = v @ r.T * taille + np.asarray(ou, float), q @ r.T
        m = bpy.data.meshes.new(ident)
        t = n["t"][:, ::-1]
        t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
        m.from_pydata(v.tolist(), [], t.tolist())
        atlas = m.uv_layers.new(name="atlas")
        atlas.data.foreach_set("uv", n["uv"][t.ravel()].astype(np.float32).ravel())
        m.normals_split_custom_set_from_vertices(q.tolist())
        o = bpy.data.objects.new(ident, m)
        for k, c in enumerate(teintes):
            o[f"teinte{k}"] = [x / 0.214 for x in c]
        m.materials.append(self.matieres[ident])
        bpy.context.scene.collection.objects.link(o)
        return v

    def sol(self, z=0.0, couleur=(0.115, 0.092, 0.066)):
        m = bpy.data.meshes.new("sol")
        c = 60.0
        m.from_pydata([(-c, -c, z), (c, -c, z), (c, c, z), (-c, c, z)], [], [(0, 1, 2, 3)])
        t = bpy.data.materials.new("sol")
        t.use_nodes = True
        f = next(n for n in t.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        f.inputs["Base Color"].default_value, f.inputs["Roughness"].default_value = (*couleur, 1), 0.95
        m.materials.append(t)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("sol", m))

    def rendre(self, sortie, taille, vise, de, large=None, focale=None, rayons=48, soleil=(50, 0, -40), force=3.6, ciel=0.75):
        """`vise` : le point regardé ; `de` : où est l'œil ; `large` : la largeur vue, sans perspective ; `focale` : en millimètres, avec."""
        from mathutils import Vector
        scene = bpy.context.scene
        camera = bpy.data.objects.new("vue", bpy.data.cameras.new("vue"))
        if focale:
            camera.data.lens = focale
        else:
            camera.data.type, camera.data.ortho_scale = "ORTHO", large
        camera.data.clip_end = 500
        camera.location = de
        camera.rotation_euler = (Vector(vise) - Vector(de)).to_track_quat("-Z", "Y").to_euler()
        lampe = bpy.data.objects.new("soleil", bpy.data.lights.new("soleil", "SUN"))
        lampe.data.energy, lampe.data.angle, lampe.data.color = force, math.radians(1.2), (1.0, 0.93, 0.82)
        lampe.rotation_euler = tuple(math.radians(x) for x in soleil)
        for o in (camera, lampe):
            scene.collection.objects.link(o)
        scene.camera = camera
        scene.world = bpy.data.worlds.new("ciel")
        scene.world.use_nodes = True
        a = scene.world.node_tree
        fond = a.nodes["Background"]
        # Un ciel clair en haut, une terre brune en bas : ce qu'un casque reflète.
        coord, separe, rampe = a.nodes.new("ShaderNodeTexCoord"), a.nodes.new("ShaderNodeSeparateXYZ"), a.nodes.new("ShaderNodeValToRGB")
        a.links.new(coord.outputs["Generated"], separe.inputs[0])
        a.links.new(separe.outputs["Z"], rampe.inputs["Fac"])
        e = rampe.color_ramp.elements
        e[0].position, e[0].color = 0.0, (0.09, 0.075, 0.055, 1)
        e[1].position, e[1].color = 1.0, (0.36, 0.50, 0.78, 1)
        for p, c in ((0.02, (0.16, 0.14, 0.11, 1)), (0.06, (0.80, 0.80, 0.78, 1)), (0.35, (0.58, 0.68, 0.86, 1))):
            x = e.new(p)
            x.color = c
        a.links.new(rampe.outputs["Color"], fond.inputs[0])
        fond.inputs[1].default_value = ciel
        scene.render.engine = "CYCLES"
        scene.cycles.samples, scene.cycles.use_denoising = rayons, True
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "OPTIX"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == "OPTIX"
            scene.cycles.device = "GPU"
        except Exception:  # sans carte, le processeur fait la même image
            scene.cycles.device = "CPU"
        scene.render.resolution_x, scene.render.resolution_y = taille
        scene.render.filepath = str(sortie)
        Path(sortie).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.render.render(write_still=True)


# ---------- Les vues ----------

def de_pres(s, ident, nom, u, caps, sortie, niveau=0, haut=2.0, taille=None, vise=0.95, teintes=TEINTES[0], pas=1.25):
    s.sol()
    for k, cap in enumerate(caps):
        s.dresser(ident, nom, u, (k * pas, 0, 0), cap, niveau, teintes)
    large = pas * len(caps)
    taille = taille or (min(2000, int(1100 * large / haut)), 1100)
    x = (len(caps) - 1) * pas / 2
    s.rendre(sortie, taille, (x, 0, vise), (x, -12, vise + 1.6), large=max(large, haut * taille[0] / taille[1]) if taille[0] >= taille[1] else haut)


def les_gestes(s, ident, noms, instants, sortie, cap=35.0, niveau=0, teintes=TEINTES[0], pas=1.5, rang=2.45, taille=None, large_max=2000, rangees=1):
    # Le premier instant et le dernier compris ; un geste qui boucle s'arrête avant de se répéter.
    suites = [[(nom, k / instants if nom in BOUCLES else k / (instants - 1)) for k in range(instants)] for nom in noms]
    par = math.ceil(instants / rangees)
    suites = [q[k:k + par] for q in suites for k in range(0, instants, par)]
    instants = par
    for j, q in enumerate(suites):
        for k, (nom, u) in enumerate(q):
            z = -j * rang
            s.dresser(ident, nom, u, (k * pas, 0, z), cap, niveau, teintes)
            ici = np.array([k * pas, 0, z])
            a = math.radians(cap)
            tourne = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
            if nom == "grimpe":
                import gestes_de_guerre as g
                for i in range(8):
                    h = (i * g.BARREAU - (u % 1.0) * 2 * g.BARREAU + 0.42) % (8 * g.BARREAU) - 0.10
                    barre(ici + tourne @ [-0.24, g.ECHELLE, h], ici + tourne @ [0.24, g.ECHELLE, h], 0.018)
                for x in (-0.24, 0.24):
                    barre(ici + tourne @ [x, g.ECHELLE, -0.1], ici + tourne @ [x, g.ECHELLE, 2.2], 0.026)
            elif nom == "pousse":
                import gestes_de_guerre as g
                barre(ici + tourne @ [-0.45, g.POUTRE[1], g.POUTRE[2]], ici + tourne @ [0.45, g.POUTRE[1], g.POUTRE[2]], 0.025)
            m = bpy.data.meshes.new("dalle")
            c = pas * 0.48
            m.from_pydata([(k * pas - c, -0.7, z), (k * pas + c, -0.7, z), (k * pas + c, 0.7, z), (k * pas - c, 0.7, z)], [], [(0, 1, 2, 3)])
            bpy.context.scene.collection.objects.link(bpy.data.objects.new("dalle", m))
    large, haut = instants * pas, len(suites) * rang
    if taille is None:
        r = min(large_max / large, 2000 / haut)
        taille = (int(large * r), int(haut * r))
    x, z = (instants - 1) * pas / 2, -(len(suites) - 1) * rang / 2 + rang * 0.5 - 0.12
    s.rendre(sortie, taille, (x, 0, z), (x, -30, z + 3.2), large=max(large, haut * taille[0] / taille[1]) if taille[0] >= taille[1] else haut, rayons=24)


def barre(a, b, rayon=0.021):
    """Un barreau ou une poutre d'essai, d'un point à un autre."""
    from mathutils import Vector
    m = bpy.data.meshes.new("barre")
    a, b = Vector(a), Vector(b)
    q = (b - a).to_track_quat("Z", "Y")
    n = 8
    p = [tuple(c + q @ Vector((math.cos(2 * math.pi * k / n) * rayon, math.sin(2 * math.pi * k / n) * rayon, 0))) for c in (a, b) for k in range(n)]
    m.from_pydata(p, [], [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)])
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("barre", m))


def les_niveaux(s, ident, nom, u, sortie, cap=35.0, teintes=TEINTES[0]):
    s.sol()
    n = len(s.lire(ident)[1])
    for k in range(n):
        s.dresser(ident, nom, u, (k * 1.3, 0, 0), cap, k, teintes)
    x = (n - 1) * 0.65
    s.rendre(sortie, (1800, 900), (x, 0, 1.15), (x, -12, 2.6), large=1.3 * n)


def un_rang(s, idents, sortie, nom="garde", rangs=2, colonnes=8, taille=(1920, 900), niveau=0, focale=60, recul=12.0, haut=2.2):
    s.sol()
    hasard = np.random.default_rng(3)
    for j in range(rangs):
        for k in range(colonnes):
            i = (k + 3 * j) % len(idents)
            s.dresser(idents[i], nom, float(hasard.random()), ((k - (colonnes - 1) / 2) * 0.95 + hasard.normal() * 0.05, j * 1.5 + hasard.normal() * 0.08, 0), float(hasard.normal() * 7), niveau, TEINTES[int(hasard.integers(len(TEINTES)))], 1 + float(hasard.normal()) * 0.02)
    s.rendre(sortie, taille, (0, 0, 1.05), (recul * 0.28, -recul, haut), focale=focale)


# ---------- Contrôler ----------

def au_dedans(arbre, q):
    """Un point est-il dans le corps ? Oui, si la plupart des rayons qui en partent le percent un nombre impair de fois."""
    voix = 0
    for vers in ((0.05, 0.08, 1.0), (1.0, 0.31, 0.12), (-0.22, 1.0, 0.17), (-1.0, -0.27, 0.15), (0.13, -1.0, 0.11)):
        ou, perce = q, 0
        for _ in range(40):
            touche, _, _, _ = arbre.ray_cast(ou, vers)
            if touche is None:
                break
            perce += 1
            ou = [a + 2e-5 * b for a, b in zip(touche, vers)]
        voix += perce % 2
    return voix > 2


def controler(s, ident, voulus=None, niveau=0):
    """Ce que l'œil ne voit pas toujours, image par image : ce qui passe sous terre, ce qui se traverse, les pieds posés qui glissent."""
    from mathutils.bvhtree import BVHTree
    e, niveaux, images = s.lire(ident)
    n = niveaux[niveau]
    t = n["t"][:, ::-1]
    porte = n["os"][np.arange(len(n["os"])), n["poids"].argmax(1)]
    noms = OS_D_UN_CORPS + OS_D_UN_SOLDAT + os_de_plus(ident)
    lot = np.array(noms)[porte[t[:, 0]]]
    # Le milieu de la face et son dos se touchent toujours ; une main tient son arme, un avant-bras son écu.
    groupes = {"arme": np.isin(lot, ["Arme", "Corde", "Bras1", "Bras2"]), "arme2": np.isin(lot, ["Arme2"]), "ecu": np.isin(lot, ["Ecu"]), "fourreau": np.isin(lot, ["Fourreau"])}
    chair = np.isin(lot, OS_D_UN_CORPS)
    paires = [("arme", "corps", ("LeftHand", "RightHand")), ("arme2", "corps", ("LeftHand", "RightHand")), ("fourreau", "corps", ("LeftHand",)), ("ecu", "corps", ("LeftHand", "LeftForeArm")), ("arme", "ecu", ()), ("arme2", "ecu", ()), ("arme2", "arme", ()), ("fourreau", "arme", ())]
    # Un avant-bras se pose sur l'étoffe, il n'y entre pas. Ses points près du coude ne disent rien : la surface du reste du corps y est ouverte.
    bras = {}
    for nom, cote in (("bras droit", "Right"), ("bras gauche", "Left")):
        a_lui = np.isin(lot, [cote + "ForeArm", cote + "Hand"])
        points = np.unique(t[a_lui])
        coude = n["v"][np.unique(t[np.isin(lot, [cote + "Arm"])])]
        coude = coude[coude[:, 1] < np.percentile(coude[:, 1], 8)].mean(0)
        bras[nom] = points[np.linalg.norm(n["v"][points] - coude, axis=1) > 0.13], chair & ~a_lui
    print(f"{ident}, niveau {niveau} :")
    for g in e["gestes"]:
        if voulus and g["nom"] not in voulus:
            continue
        boucle, dt = g["nom"] in BOUCLES, 1 / g["cadence"]
        bas, pris, entre, glisse, avant, encore = (9.0, 0, ""), {}, {}, 0.0, None, None
        for k in range(g["images"] + (1 if boucle else 0)):
            v, _ = plier(n, images[g["debut"] + k % g["images"]])
            v = v @ DEPUIS_UNITY.T
            montre = np.linalg.norm(v[t].max(1) - v[t].min(1), axis=1) > 1e-7
            i = t[chair].ravel()[v[t[chair]][..., 2].argmin()]
            if v[i, 2] < bas[0]:
                bas = (float(v[i, 2]), k, noms[porte[i]])
            for a, b, sauf in paires:
                la = groupes[a] & montre
                lb = (chair & ~np.isin(lot, sauf) if b == "corps" else groupes[b]) & montre
                if la.any() and lb.any():
                    x, y = (BVHTree.FromPolygons(v.tolist(), t[q].tolist(), epsilon=0.0) for q in (la, lb))
                    touches = x.overlap(y)
                    trop, qui = len({i for i, _ in touches}), lot[lb][list({j for _, j in touches})] if touches else []
                    if trop:
                        d = pris.setdefault((a, b), {"trop": 0, "images": 0, "la": k, "qui": {}})
                        d["images"] += 1
                        if trop > d["trop"]:
                            d["trop"], d["la"] = trop, k
                        for o in qui:
                            d["qui"][o] = d["qui"].get(o, 0) + 1
            for a, (points, la) in bras.items():
                la = la & montre
                arbre = BVHTree.FromPolygons(v.tolist(), t[la].tolist(), epsilon=0.0)
                for q in v[points]:
                    ou, dehors, i, loin = arbre.find_nearest(q.tolist(), 0.15)
                    if ou is not None and loin > 0.012 and (q - np.array(ou)) @ np.array(dehors) < -0.5 * loin and au_dedans(arbre, q.tolist()):
                        d = entre.setdefault(a, {"loin": 0.0, "images": set(), "la": k, "qui": {}})
                        d["images"].add(k)
                        o = lot[la][i]
                        d["qui"][o] = d["qui"].get(o, 0) + 1
                        if loin > d["loin"]:
                            d["loin"], d["la"] = loin, k
            pied = np.isin(np.array(noms)[porte], ["LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase"])
            if encore is not None and not g["nom"].startswith("mort"):
                # Un point posé l'est trois images de suite : celui qui arrive ou qui part bouge encore.
                pose = pied & (v[:, 2] < 0.006) & (avant[:, 2] < 0.006) & (encore[:, 2] < 0.006)
                if pose.any():
                    d = (v - avant)[pose][:, :2] / dt - [0, g["vitesse_m_s"] if g["nom"] not in ("grimpe",) else 0]
                    glisse = max(glisse, float(np.median(np.linalg.norm(d, axis=1))))
            avant, encore = v, avant
        fin = f" ; à la fin {v[t[chair]][..., 2].min() * 100:+.1f} cm, le ventre à {np.median(v[t[np.isin(lot, ['Hips', 'Spine', 'Spine1', 'Spine2'])]][..., 2]) * 100:.0f}" if g["nom"].startswith("mort") else ""
        dit = " ; ".join(f"{a} dans {b} : {x['trop']} faces, {x['images']} images, au pire la {x['la']}" + (f" ({', '.join(o for o, _ in sorted(x['qui'].items(), key=lambda q: -q[1])[:4])})" if b == "corps" else "") for (a, b), x in pris.items())
        dedans = " ; ".join(f"{a} entré de {x['loin'] * 100:.1f} cm, {len(x['images'])} images, au pire la {x['la']} ({', '.join(o for o, _ in sorted(x['qui'].items(), key=lambda q: -q[1])[:3])})" for a, x in entre.items())
        dit = " ; ".join(x for x in (dit, dedans) if x)
        print(f"   {g['nom']:9} {g['images']:3} images ; au plus bas {bas[0] * 100:+5.1f} cm (image {bas[1]}, {bas[2]}) ; un pied posé glisse de {glisse * 100:4.0f} cm/s{fin}" + (f" ; {dit}" if dit else ""))


def os_de_plus(ident):
    """Le nom des os qu'un soldat a en plus des autres, d'après sa fiche ; un corps sans fiche ici n'en dit rien."""
    fiches = json.loads((ICI / "soldats.json").read_text(encoding="utf-8"))["soldats"]
    return next((f.get("os_de_plus", []) for f in fiches if f["id"] == ident), []) + ["?"] * 8


BOUCLES = ("garde", "pret", "marche", "trot", "course", "charge", "fuite", "joie", "grimpe", "pousse", "vise")
OS_D_UN_CORPS = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand", "RightShoulder", "RightArm", "RightForeArm", "RightHand",
                 "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase"]
OS_D_UN_SOLDAT = ["Arme", "Arme2", "Ecu"]


def principal():
    lecteur = argparse.ArgumentParser(description="Dessine des corps tels que le jeu les lira.")
    lecteur.add_argument("--vue", default="pres", choices=("pres", "gestes", "niveaux", "rang", "controle"))
    lecteur.add_argument("--corps", default="milicien")
    lecteur.add_argument("--de", type=Path, default=BATAILLE)
    lecteur.add_argument("--sortie", type=Path, default=Path("planche.png"))
    lecteur.add_argument("--gestes", default="garde")
    lecteur.add_argument("--instants", type=int, default=5)
    lecteur.add_argument("--rangees", type=int, default=1, help="en combien de rangées couper chaque geste")
    lecteur.add_argument("--instant", type=float, default=0.0)
    lecteur.add_argument("--caps", default="35,-90,180")
    lecteur.add_argument("--niveau", type=int, default=0)
    lecteur.add_argument("--teinte", type=int, default=0)
    lecteur.add_argument("--haut", type=float, default=2.0, help="la hauteur vue, en mètres (vue de près)")
    lecteur.add_argument("--vise", type=float, default=0.95, help="la hauteur visée, en mètres (vue de près)")
    lecteur.add_argument("--pas", type=float, default=1.25, help="l'écart entre deux hommes, en mètres")
    a = lecteur.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s, sortie, noms = Scene(a.de), a.sortie.resolve(), a.gestes.split(",")
    caps = [float(c) for c in a.caps.split(",")]
    idents = a.corps.split(",")
    if a.vue == "controle":
        for ident in idents:
            controler(s, ident, None if a.gestes == "garde" else noms, a.niveau)
    elif a.vue == "pres":
        de_pres(s, idents[0], noms[0], a.instant, caps, sortie, a.niveau, a.haut, vise=a.vise, teintes=TEINTES[a.teinte], pas=a.pas)
    elif a.vue == "gestes":
        les_gestes(s, idents[0], noms, a.instants, sortie, caps[0], a.niveau, TEINTES[a.teinte], pas=a.pas, rangees=a.rangees)
    elif a.vue == "niveaux":
        les_niveaux(s, idents[0], noms[0], a.instant, sortie, caps[0], TEINTES[a.teinte])
    else:
        un_rang(s, idents, sortie, noms[0], niveau=a.niveau)


if __name__ == "__main__":
    principal()
