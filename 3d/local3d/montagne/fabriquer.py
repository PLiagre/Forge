"""Fabrique le kit de montagne dans Blender et l'exporte pour Unity.

    blender -b -P 3d/local3d/montagne/fabriquer.py                       tout le kit
    blender -b -P 3d/local3d/montagne/fabriquer.py -- --famille toits    une famille
    blender -b -P 3d/local3d/montagne/fabriquer.py -- --apercu rdc_moellons_echoppe,puits --sortie <image.png>

Une famille fait un fichier FBX, `Montagne/Modeles/<famille>.fbx` ; chaque pièce y porte trois maillages,
`<pièce>_LOD0` à `_LOD2`. La couleur d'un sommet dit au jeu : rouge, l'occlusion cuite ici par lancer de rayons ;
vert, la variation de l'élément ; bleu, l'usure de l'arête ; alpha, l'intérieur éclairé, ou pour une étoffe de `couleurs`
de combien le vent l'écarte. La seconde coordonnée de texture porte le rang de la matière dans le tableau `Bati` de `matieres.json`. `kit.json` garde l'ordre de ces matières,
et pour chaque pièce sa famille, sa largeur, ses bornes et ses triangles.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
import geometrie as g  # noqa: E402
import kit  # noqa: E402

UNITY = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D" / "Montagne"
COUCHES = [c["id"] for c in json.loads((ICI / "matieres.json").read_text(encoding="utf-8"))["tableaux"]["Bati"]]
PORTEE = 0.9   # au-delà, en mètres, un obstacle n'assombrit plus
RAYONS = 40


def charger_les_reliefs():
    """La hauteur des murs de pierre, lue dans la texture que le jeu dessine : la géométrie suit les pierres peintes."""
    for couche in ("moellons", "rempart", "pierre_enduite"):
        image = bpy.data.images.load(str(UNITY / "Matieres~" / f"{couche}_s.jpg"))
        image.colorspace_settings.name = "Non-Color"
        l, h = image.size
        pixels = np.empty(l * h * 4, np.float32)
        image.pixels.foreach_get(pixels)
        carte = pixels.reshape(h, l, 4)[::-1, :, 2]
        # Adoucie au pas de la grille sculptée : plus fine, elle ne ferait que du bruit.
        k = 9
        noyau = np.ones(k) / k
        carte = np.pad(carte, k, mode="wrap")
        carte = np.apply_along_axis(lambda v: np.convolve(v, noyau, "same"), 0, carte)
        carte = np.apply_along_axis(lambda v: np.convolve(v, noyau, "same"), 1, carte)
        g.RELIEFS[couche] = carte[k:-k, k:-k]
        bpy.data.images.remove(image)


def _directions(n: int) -> np.ndarray:
    """Des directions de l'hémisphère z > 0, denses vers le haut (cosinus), réparties en spirale."""
    i = np.arange(n) + 0.5
    r, t = np.sqrt(i / n), i * math.pi * (3 - math.sqrt(5))
    return np.stack([r * np.cos(t), r * np.sin(t), np.sqrt(1 - r * r)], 1)


def occlusion(F: g.Forme, normales, autour: g.Forme | None = None):
    """L'occlusion de chaque coin de face, de 0 à 1, par lancer de rayons dans la pièce elle-même, et dans ce qu'elle a `autour`."""
    tout = g.Forme()
    for forme in (F, autour) if autour else (F,):
        tout.ajouter(forme)
    arbre = BVHTree.FromPolygons([tuple(p) for p in tout.points], tout.faces, epsilon=0.0)
    spirale, memoire = _directions(RAYONS), {}

    def ombre(p, nn):
        cle = (*np.round(p, 4), *np.round(nn, 2))
        if cle not in memoire:
            a = np.array([0, 0, 1.0]) if abs(nn[2]) < 0.9 else np.array([1.0, 0, 0])
            e1 = g.unitaire(np.cross(a, nn))
            e2 = np.cross(nn, e1)
            o, somme, colle = Vector(p + nn * 0.004), 0.0, 0
            for d in spirale:
                distance = arbre.ray_cast(o, Vector(e1 * d[0] + e2 * d[1] + nn * d[2]), PORTEE)[3]
                if distance is not None:
                    somme += (1 - distance / PORTEE) ** 0.7
                    colle += distance < 0.09
            # Presque tous les rayons butent aussitôt : le sommet est caché sous une autre pièce.
            memoire[cle] = None if colle > 0.72 * len(spirale) else 1 - somme / len(spirale)
        return memoire[cle]

    sortie = []
    for k, f in enumerate(F.faces):
        p = np.array([F.points[i] for i in f])
        milieu = p.mean(0)
        # Tiré vers le milieu de la face : au ras d'une arête, un rayon partirait de l'intérieur de la voisine.
        valeurs = [ombre(q + (milieu - q) * min(0.12, 0.012 / max(np.linalg.norm(milieu - q), 1e-6)), normales[k][c])
                   for c, q in enumerate(p)]
        # Un coin caché prend l'ombre d'un contact franc, pas le noir : il ne tache pas toute la face.
        visibles = [v for v in valeurs if v is not None]
        contact = min(0.5, min(visibles, default=0.5))
        sortie.append([contact if v is None else v for v in valeurs])
    return sortie


def heriter(F: g.Forme, normales, source: g.Forme, normales_source, ombres_source):
    """L'occlusion d'un niveau lointain : celle, moyenne, des faces proches de même matière et de même orientation. La
    pièce garde sa clarté en s'éloignant."""
    aires = source.normales_des_faces()[1]
    milieux = np.array([np.mean([source.points[i] for i in f], 0) for f in source.faces])
    sens = np.array([c[0] for c in normales_source])
    valeurs = np.array([np.mean(o) for o in ombres_source])
    couches = np.array(source.couches)
    sortie = []
    for k, f in enumerate(F.faces):
        p = np.array([F.points[i] for i in f])
        portee = max(0.3, float(np.linalg.norm(p.max(0) - p.min(0))) * 0.5)
        poids = aires * np.clip(sens @ normales[k][0], 0, 1) ** 2 * np.exp(-((milieux - p.mean(0)) ** 2).sum(1) / portee ** 2)
        for filtre in (couches == F.couches[k], np.ones(len(couches), bool)):
            if poids[filtre].sum() > 1e-7:
                sortie.append([float((poids[filtre] * valeurs[filtre]).sum() / poids[filtre].sum())] * len(f))
                break
        else:
            sortie.append([0.8] * len(f))
    return sortie


def niveaux(nom: str):
    """Les trois niveaux d'une pièce, chacun avec ses normales et son occlusion ; le premier la calcule, les autres en
    héritent."""
    def creuser(F, ombres):
        # Une étoffe est mince : la perche qui la touche ne la noircit pas, seuls ses plis l'assombrissent.
        return [[max(v, 0.82) * F.creux[i] if i in F.creux else v for i, v in zip(f, o)] for f, o in zip(F.faces, ombres)]
    proche = kit.dessiner(nom, 0)
    normales = proche.normales()
    autour = kit.ENTOURAGES.get(nom)
    ombres = occlusion(proche, normales, kit.dessiner(autour, 0) if autour else None)
    yield proche, normales, creuser(proche, ombres)
    for n in (1, 2):
        F = kit.dessiner(nom, n)
        nn = F.normales()
        yield F, nn, creuser(F, heriter(F, nn, proche, normales, ombres))


def objet(nom: str, F: g.Forme, normales, ombres, materiaux: dict | None = None):
    """Le maillage Blender d'une forme : coordonnées de texture, rang de la matière, couleurs et normales par coin. Avec
    `materiaux`, un par matière en plus : c'est l'aperçu qui les demande, le jeu n'en a qu'un."""
    maillage = bpy.data.meshes.new(nom)
    maillage.from_pydata([tuple(p) for p in F.points], [], F.faces)
    if materiaux is not None:
        presentes = list(dict.fromkeys(F.couches))
        for c in presentes:
            maillage.materials.append(materiaux.setdefault(c, bpy.data.materials.new(c)))
        maillage.polygons.foreach_set("material_index", [presentes.index(c) for c in F.couches])
    uv = maillage.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", [v for face in F.uvs for coin in face for v in coin])
    rang = maillage.uv_layers.new(name="Couche")
    rang.data.foreach_set("uv", [v for k, face in enumerate(F.faces) for _ in face for v in (COUCHES.index(F.couches[k]), 0.0)])
    maillage.uv_layers["UVMap"].active_render = True
    couleurs = maillage.color_attributes.new(name="Etat", type="FLOAT_COLOR", domain="CORNER")
    couleurs.data.foreach_set("color", [v for k, face in enumerate(F.faces) for c in range(len(face))
                                        for v in (ombres[k][c], F.variations[k], F.usures[k], F.interieurs[k][c] if isinstance(F.interieurs[k], tuple) else F.interieurs[k])])
    maillage.polygons.foreach_set("use_smooth", [True] * len(F.faces))
    if maillage.validate(clean_customdata=False):
        raise RuntimeError(f"{nom} : faces dégénérées ou doublées")
    maillage.normals_split_custom_set([tuple(c) for face in normales for c in face])
    maillage.update()
    return bpy.data.objects.new(nom, maillage)


def vider():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def fabriquer(familles):
    charger_les_reliefs()
    fiche_kit = UNITY / "Modeles" / "kit.json"
    fiche = json.loads(fiche_kit.read_text(encoding="utf-8"))["pieces"] if fiche_kit.exists() else {}
    fiche = {nom: v for nom, v in fiche.items() if nom in kit.PIECES}
    for famille in familles:
        vider()
        for nom, (_f, fam, travees, _o) in kit.PIECES.items():
            if fam != famille:
                continue
            triangles = []
            for n, (F, normales, ombres) in enumerate(niveaux(nom)):
                triangles.append(F.triangles())
                if n == 0:
                    bas, haut = F.bornes()
                if F.faces:
                    bpy.context.scene.collection.objects.link(objet(f"{nom}_LOD{n}", F, normales, ombres))
            fiche[nom] = {"famille": famille, "travees": travees, "triangles": triangles,
                          "bas": [round(float(v), 3) for v in bas], "haut": [round(float(v), 3) for v in haut]}
        sortie = UNITY / "Modeles" / f"{famille}.fbx"
        sortie.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.export_scene.fbx(filepath=str(sortie), object_types={"MESH"}, axis_forward="-Z", axis_up="Y",
                                 bake_space_transform=True, apply_scale_options="FBX_SCALE_ALL", mesh_smooth_type="OFF",
                                 use_mesh_modifiers=False, colors_type="LINEAR", add_leaf_bones=False, bake_anim=False,
                                 path_mode="STRIP", use_custom_props=False)
        print(f"KIT {famille} : {sum(1 for v in fiche.values() if v['famille'] == famille)} pièces, {sortie.stat().st_size // 1024} Ko")
    fiche_kit.write_text(json.dumps({"travee": kit.TRAVEE, "rdc": kit.RDC, "etage": kit.ETAGE, "plancher": kit.PLANCHER,
                                     "saillie": kit.SAILLIE, "couches": COUCHES, "pieces": dict(sorted(fiche.items()))}, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8", newline="\n")


# ---------- L'aperçu ----------

TEINTES = {"enduit": (0.78, 0.70, 0.56), "torchis": (0.62, 0.47, 0.30), "poutre": (0.26, 0.18, 0.12), "planches": (0.24, 0.18, 0.13),
           "rondins": (0.3, 0.22, 0.16), "pierre_taille": (0.62, 0.58, 0.5), "toile": (0.55, 0.45, 0.33), "tuiles": (0.46, 0.25, 0.17)}


def _materiau_d_apercu(m, couche):
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    sortie, pbr = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeBsdfPrincipled")
    l.new(pbr.outputs[0], sortie.inputs[0])
    uv, ech = n.new("ShaderNodeUVMap"), n.new("ShaderNodeMapping")
    ech.inputs["Scale"].default_value = [1 / kit.metres(couche)] * 3
    l.new(uv.outputs[0], ech.inputs[0])

    def carte(suffixe, donnees):
        t = n.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(UNITY / "Matieres~" / f"{couche}_{suffixe}.jpg"), check_existing=True)
        if donnees:
            t.image.colorspace_settings.name = "Non-Color"
        l.new(ech.outputs[0], t.inputs[0])
        return t

    c, nn, s = carte("c", False), carte("n", True), carte("s", True)
    etat = n.new("ShaderNodeVertexColor")
    etat.layer_name = "Etat"
    rgb = n.new("ShaderNodeSeparateColor")
    l.new(etat.outputs[0], rgb.inputs[0])
    mult = n.new("ShaderNodeMix")
    mult.data_type, mult.blend_type = "RGBA", "MULTIPLY"
    mult.inputs[0].default_value = 1
    l.new(c.outputs[0], mult.inputs[6])
    t = [2.2 * v for v in TEINTES[couche]] if couche in TEINTES else (1, 1, 1)
    teinte = n.new("ShaderNodeCombineColor")
    for k in range(3):
        f = n.new("ShaderNodeMath")
        f.operation = "MULTIPLY_ADD"
        f.inputs[1].default_value, f.inputs[2].default_value = t[k] * 0.5, t[k] * 0.75
        l.new(rgb.outputs[1], f.inputs[0])
        g2 = n.new("ShaderNodeMath")
        g2.operation = "MULTIPLY"
        l.new(f.outputs[0], g2.inputs[0])
        l.new(rgb.outputs[0], g2.inputs[1])
        l.new(g2.outputs[0], teinte.inputs[k])
    l.new(teinte.outputs[0], mult.inputs[7])
    l.new(mult.outputs[2], pbr.inputs["Base Color"])
    relief, sr = n.new("ShaderNodeNormalMap"), n.new("ShaderNodeSeparateColor")
    l.new(nn.outputs[0], relief.inputs[1])
    l.new(relief.outputs[0], pbr.inputs["Normal"])
    l.new(s.outputs[0], sr.inputs[0])
    l.new(sr.outputs[0], pbr.inputs["Roughness"])


def apercu(noms, sortie, niveau=0, cap=-32.0, colonnes=5):
    """Une planche des pièces nommées, éclairées de biais, avec leurs vraies matières."""
    charger_les_reliefs()
    vider()
    charger_les_reliefs()
    materiaux, x, z, ligne = {}, 0.0, 0.0, 0.0
    for k, nom in enumerate(noms):
        F, normales, ombres = list(niveaux(nom))[niveau]
        if not F.faces:
            continue
        o = objet(nom, F, normales, ombres, materiaux)
        bas, haut = F.bornes()
        if k and k % colonnes == 0:
            x, z, ligne = 0.0, z - ligne - 1.0, 0.0
        o.location = (x - bas[0], 0, z - bas[2])
        x += haut[0] - bas[0] + 0.7
        ligne = max(ligne, haut[2] - bas[2])
        bpy.context.scene.collection.objects.link(o)
    for couche, m in materiaux.items():
        _materiau_d_apercu(m, couche)
    scene = bpy.context.scene
    pts = np.array([o.matrix_world @ Vector(c) for o in scene.objects for c in o.bound_box] or [(0, 0, 0)])
    bpy.context.view_layer.update()
    pts = np.array([(o.matrix_world @ Vector(c))[:] for o in scene.objects for c in o.bound_box])
    bas, haut = pts.min(0), pts.max(0)
    centre = (bas + haut) / 2
    soleil = bpy.data.objects.new("Soleil", bpy.data.lights.new("Soleil", "SUN"))
    soleil.data.energy, soleil.data.angle = 3.2, 0.03
    soleil.rotation_euler = (math.radians(52), 0, math.radians(-38))
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.data.lens = 60
    direction = Vector((math.sin(math.radians(cap)), -math.cos(math.radians(cap)), 0.24)).normalized()
    l, h = haut[0] - bas[0] + 0.6, haut[2] - bas[2] + 0.6
    ratio = max(0.4, min(2.6, l / h))
    distance = max(l / ratio, h) * 60 / 36 * (ratio if ratio > 1 else 1) * 1.12
    camera.location = Vector(centre) + direction * distance
    camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    for o in (soleil, camera):
        scene.collection.objects.link(o)
    scene.camera = camera
    monde = bpy.data.worlds.new("Ciel")
    monde.use_nodes = True
    fond = monde.node_tree.nodes.get("Background") or monde.node_tree.nodes.new("ShaderNodeBackground")
    fond.inputs[0].default_value, fond.inputs[1].default_value = (0.55, 0.65, 0.8, 1), 0.9
    scene.world = monde
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising = 48, True
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        scene.cycles.device = "GPU"
    except (KeyError, TypeError, AttributeError) as erreur:
        print(f"APERCU sans carte graphique : {erreur}")
    scene.render.resolution_x = int(1500 if ratio >= 1 else 1500 * ratio)
    scene.render.resolution_y = int(scene.render.resolution_x / ratio)
    scene.view_settings.view_transform = "AgX"
    scene.render.filepath = str(sortie)
    bpy.ops.render.render(write_still=True)


def principal():
    p = argparse.ArgumentParser()
    p.add_argument("--famille", action="append", choices=sorted({v[1] for v in kit.PIECES.values()}))
    p.add_argument("--apercu", help="des pièces, séparées par des virgules ; un * en fin de nom en prend plusieurs")
    p.add_argument("--niveau", type=int, default=0)
    p.add_argument("--colonnes", type=int, default=5)
    p.add_argument("--cap", type=float, default=-32.0)
    p.add_argument("--sortie")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if a.apercu:
        noms = [n for motif in a.apercu.split(",") for n in kit.PIECES if n == motif or (motif.endswith("*") and n.startswith(motif[:-1]))]
        apercu(noms, a.sortie, a.niveau, a.cap, a.colonnes)
    else:
        fabriquer(a.famille or sorted({v[1] for v in kit.PIECES.values()}))


if __name__ == "__main__":
    principal()
