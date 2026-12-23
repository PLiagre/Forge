"""Fabrique les rochers de la ville de montagne dans Blender et les exporte pour Unity.

    blender -b -Y -P 3d/local3d/montagne/roches.py                          tous les rochers
    blender -b -Y -P 3d/local3d/montagne/roches.py -- --apercu <image.png>  une vue de chacun

Les formes viennent de vraies parois et de vrais blocs numérisés (Poly Haven, CC0), allégés ici à trois niveaux de détail.
Leur image reste chez Poly Haven : le jeu les habille de la même roche que le sol (`Roche.shader`), et la falaise ne fait
qu'un avec ses rochers. Une paroi garde sa face ; son dos ouvert s'enfonce dans la pente, et une jupe y prolonge son bord :
de près, on ne passe pas la main derrière. La couleur d'un sommet dit au jeu, dans le rouge, l'occlusion de la roche par
elle-même.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
import numpy as np

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
import arbres  # noqa: E402

UNITY = arbres.UNITY
# nom : modèle, genre, triangles par niveau de détail, demi-tour (la face d'une paroi doit regarder vers -y).
ROCHES = {
    "paroi_0": ("mountainside", "paroi", (9000, 2200, 420), 0),
    "paroi_1": ("namaqualand_cliff_02", "paroi", (12000, 2800, 520), 0),
    "paroi_2": ("namaqualand_cliff_01", "paroi", (7000, 1700, 340), 0),
    "paroi_3": ("rock_face_01", "paroi", (6000, 1500, 300), 0),
    "paroi_4": ("rock_face_02", "paroi", (6000, 1500, 300), 0),
    "bloc_0": ("namaqualand_boulder_03", "bloc", (2600, 700, 150), 0),
    "bloc_1": ("namaqualand_boulder_04", "bloc", (2600, 700, 150), 0),
    "bloc_2": ("boulder_01", "bloc", (2200, 600, 130), 0),
}
RAYONS, PORTEE = 48, 0.42  # l'occlusion : rayons par sommet, portée en part de la plus grande dimension


def _directions(n):
    i = np.arange(n) + 0.5
    r, t = np.sqrt(i / n), i * math.pi * (3 - math.sqrt(5))
    return np.stack([r * np.cos(t), r * np.sin(t), np.sqrt(1 - r * r)], 1)


def charger(modele: str):
    """Le modèle entier en un maillage, au plus fin de ses niveaux, posé sur le sol et centré ; en mètres."""
    chemin = arbres.telecharger(modele)
    with bpy.data.libraries.load(str(chemin)) as (source, cible):
        cible.objects = source.objects
    objets = [o for o in cible.objects if o is not None and o.type == "MESH"]
    fins = [o for o in objets if o.name.endswith("LOD0")] or [o for o in objets if "LOD" not in o.name] or objets
    points, faces = [], []
    for o in fins:
        bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    for o in fins:
        m = o.data
        base = len(points)
        points += [o.matrix_world @ v.co for v in m.vertices]
        faces += [tuple(i + base for i in p.vertices) for p in m.polygons]
    for o in objets:
        bpy.data.objects.remove(o, do_unlink=True)
    p = np.array([tuple(v) for v in points])
    bas, haut = p.min(0), p.max(0)
    p -= ((bas[0] + haut[0]) / 2, (bas[1] + haut[1]) / 2, bas[2])
    maillage = bpy.data.meshes.new(modele)
    maillage.from_pydata([tuple(v) for v in p], [], faces)
    maillage.validate()
    maillage.update()
    return maillage


def border(maillage, profondeur: float):
    """Prolonge chaque bord ouvert vers l'intérieur de la pente, en se resserrant un peu."""
    b = bmesh.new()
    b.from_mesh(maillage)
    bords = [a for a in b.edges if a.is_boundary]
    dedans = {s: b.verts.new(s.co + Vector((-s.co.x * 0.14, profondeur, -profondeur * 0.25))) for a in bords for s in a.verts}
    for a in bords:
        coin = a.link_loops[0]
        p, q = coin.vert, coin.link_loop_next.vert
        b.faces.new((q, p, dedans[p], dedans[q]))
    b.normal_update()
    b.to_mesh(maillage)
    b.free()


def alleger(source, nom: str, triangles: int, jupe: float = 0.0):
    o = bpy.data.objects.new(nom, source.copy())
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    m = o.modifiers.new("t", "TRIANGULATE")
    bpy.context.view_layer.update()
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    d = o.modifiers.new("d", "DECIMATE")
    d.ratio = min(1.0, triangles / n)
    d.use_collapse_triangulate = True
    evalue = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    maillage = bpy.data.meshes.new_from_object(evalue)
    maillage.name = nom
    bpy.data.objects.remove(o, do_unlink=True)
    maillage.validate()
    if jupe:
        border(maillage, jupe)
    for p in maillage.polygons:
        p.use_smooth = True
    # Au-delà de cinquante degrés, une arête de roche reste vive.
    maillage.set_sharp_from_angle(angle=math.radians(50 if triangles > 1000 else 40))
    return maillage


def ombrer(maillage, arbre, portee: float):
    """L'occlusion de chaque sommet, lue dans la forme fine : les trois niveaux gardent la même clarté."""
    spirale, ombres = _directions(RAYONS), []
    for v in maillage.vertices:
        n = np.array(v.normal)
        a = np.array([0, 0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0, 0])
        e1 = np.cross(a, n)
        e1 /= max(np.linalg.norm(e1), 1e-9)
        e2 = np.cross(n, e1)
        o = v.co + v.normal * (portee * 0.02)
        somme = 0.0
        for d in spirale:
            distance = arbre.ray_cast(o, Vector(e1 * d[0] + e2 * d[1] + n * d[2]), portee)[3]
            somme += 0.0 if distance is None else (1 - distance / portee) ** 0.8
        ombres.append(1 - somme / len(spirale))
    couleurs = maillage.color_attributes.new(name="Etat", type="FLOAT_COLOR", domain="POINT")
    couleurs.data.foreach_set("color", [c for o in ombres for c in (o, 0.5, 0.0, 0.0)])


def fabriquer(apercu: str | None = None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    fiche = {}
    for rang, (nom, (modele, genre, comptes, tour)) in enumerate(ROCHES.items()):
        fin = charger(modele)
        if tour:
            fin.transform(Matrix.Rotation(math.radians(tour), 4, "Z"))
        fin.update()
        dims = np.array([tuple(v.co) for v in fin.vertices])
        taille = dims.max(0) - dims.min(0)
        portee = float(taille.max()) * PORTEE
        repere = alleger(fin, nom + "_repere", 20000)
        arbre = BVHTree.FromPolygons([tuple(v.co) for v in repere.vertices], [tuple(p.vertices) for p in repere.polygons])
        niveaux = []
        for k, n in enumerate(comptes):
            m = alleger(fin, f"{nom}_LOD{k}", n, float(taille[1]) * 0.6 if genre == "paroi" else 0.0)
            ombrer(m, arbre, portee)
            niveaux.append(sum(len(p.vertices) - 2 for p in m.polygons))
            o = bpy.data.objects.new(m.name, m)
            if apercu:
                if k != 0:
                    continue
                o.location = (sum(1.0 for _ in range(rang)) * 13 % 52, -(rang // 4) * 16, 0)
            bpy.context.scene.collection.objects.link(o)
        bpy.data.meshes.remove(repere)
        fiche[nom] = {"genre": genre, "source": modele, "taille": [round(float(v), 2) for v in taille], "triangles": niveaux}
        print(f"ROCHE {nom} : {modele}, {[round(float(v), 1) for v in taille]} m, {niveaux} triangles")
    if apercu:
        return photographier(apercu)
    sortie = UNITY / "Modeles" / "roches.fbx"
    bpy.ops.export_scene.fbx(filepath=str(sortie), object_types={"MESH"}, axis_forward="-Z", axis_up="Y", bake_space_transform=True, apply_scale_options="FBX_SCALE_ALL",
                             mesh_smooth_type="OFF", use_mesh_modifiers=False, colors_type="LINEAR", add_leaf_bones=False, bake_anim=False, path_mode="STRIP", use_custom_props=False)
    (UNITY / "Modeles" / "roches.json").write_text(json.dumps({"roches": fiche}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"ROCHES {len(fiche)} rochers, {sortie.stat().st_size // 1024} Ko")


def photographier(chemin: str):
    s = bpy.context.scene
    m = bpy.data.materials.new("roche")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    c = n.new("ShaderNodeVertexColor")
    c.layer_name = "Etat"
    r = n.new("ShaderNodeSeparateColor")
    l.new(c.outputs[0], r.inputs[0])
    l.new(r.outputs[0], n["Principled BSDF"].inputs["Base Color"])
    n["Principled BSDF"].inputs["Roughness"].default_value = 1
    for o in s.collection.objects:
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(m)
    soleil = bpy.data.objects.new("soleil", bpy.data.lights.new("soleil", "SUN"))
    soleil.data.energy, soleil.rotation_euler = 2.4, (0.9, 0.2, -0.7)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.location, camera.rotation_euler, camera.data.lens = (20, -62, 26), (math.radians(68), 0, 0), 38
    for o in (soleil, camera):
        s.collection.objects.link(o)
    s.camera = camera
    s.world = bpy.data.worlds.new("ciel")
    s.world.color = (0.35, 0.38, 0.42)
    s.render.resolution_x, s.render.resolution_y, s.render.filepath = 1800, 900, chemin
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--apercu")
    fabriquer(a.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []).apercu)
