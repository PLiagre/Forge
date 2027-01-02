"""Prépare les corps des gens de Chambéry pour Unity.

    blender -b --factory-startup -P 3d/local3d/gens/corps.py                              tous les corps
    blender -b --factory-startup -P 3d/local3d/gens/corps.py -- --corps homme             un seul
    blender -b --factory-startup -P 3d/local3d/gens/corps.py -- --planche <image.png>     les corps dans leurs gestes, sans rien écrire d'autre

`corps.json` donne la fiche de chacun, et ce qu'ils peuvent tenir ; `mannequin.py` les façonne, `gestes.py` les anime. Un corps
devient deux choses sous `Montagne/` :

    Corps/<id>.corps       trois niveaux de détail, les os de chaque sommet, tous les gestes cuits pour lui, et où il tient chaque objet
    Corps~/<id>_c.jpg      sa couleur ; une étoffe y est un gris moyen, que le jeu teint
    Corps~/<id>_n.jpg      sa normale, y vers le haut
    Corps~/<id>_s.jpg      rugosité, occlusion (rouge, vert)
    Corps~/<id>_r.png      ses étoffes : chaperon, robe, chausses (rouge, vert, bleu), cheveux (alpha)

Tous partagent les os de `gestes.OS` : un geste écrit une fois sert à tous. Le repère est celui d'Unity : le corps
regarde vers z, y monte, les pieds sont à l'origine.
"""

from __future__ import annotations

import argparse
import hashlib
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
import gestes  # noqa: E402
import mannequin  # noqa: E402

UNITY = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D" / "Montagne"
VERS_UNITY = np.array([[-1.0, 0, 0], [0, 0, 1], [0, -1, 0]])  # Blender (x à droite, y au fond, z en haut) vers Unity
PIECE_VERS_UNITY = np.array([[1.0, 0, 0], [0, 0, 1], [0, 1, 0]])  # de même pour une pièce du kit, qui n'a pas de visage
LUM = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
ETOFFES = (mannequin.CHAPERON, mannequin.ROBE, mannequin.CHAUSSES)  # l'ordre des canaux de `_r.png` et des teintes du jeu ; les cheveux suivent
AILLEURS = "hors du visage"  # le groupe des sommets qu'on allège comme d'habitude


def lineaire(c):
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def ecran(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


# ---------- Les images ----------

def lire_image(chemin, taille):
    """Une image en valeurs brutes, ligne 0 en bas, réduite à `taille` par moyenne."""
    image = bpy.data.images.load(str(chemin))
    image.colorspace_settings.name = "Non-Color"
    n = image.size[0]
    if image.size[1] != n or n % taille:
        raise ValueError(f"{chemin.name} : {tuple(image.size)}, une image carrée multiple de {taille} attendue")
    pixels = np.empty(n * n * 4, np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    k = n // taille
    return pixels.reshape(n, n, 4)[..., :3].reshape(taille, k, taille, k, 3).mean((1, 3))


def ecrire_image(pixels, chemin, qualite=93):
    n = pixels.shape[0]
    alpha = pixels.shape[2] == 4
    image = bpy.data.images.new("sortie", n, n, alpha=alpha)
    image.colorspace_settings.name = "Non-Color"
    plein = np.ones((n, n, 4), np.float32)
    plein[..., :pixels.shape[2]] = np.clip(pixels, 0, 1)
    if alpha:
        image.alpha_mode = "CHANNEL_PACKED"
    image.pixels.foreach_set(plein.ravel())
    image.file_format = "PNG" if chemin.suffix == ".png" else "JPEG"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    image.save(filepath=str(chemin), quality=qualite)
    bpy.data.images.remove(image)


def lever(n, uv, *attributs):
    """Pour chaque point de l'atlas : son triangle, et chaque attribut entre ses trois coins. `uv` et les attributs : un par coin."""
    qui = np.full((n, n), -1, np.int32)
    images = [np.zeros((n, n, a.shape[2]), np.float32) for a in attributs]
    for k, coins in enumerate(uv * n - 0.5):
        p, q, r = coins
        x0, y0 = np.maximum(np.floor(coins.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(coins.max(0)).astype(int), n - 1)
        d = (q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1])
        if abs(d) < 1e-9 or x1 < x0 or y1 < y0:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        s = ((X - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (Y - p[1])) / d
        u = ((q[0] - p[0]) * (Y - p[1]) - (X - p[0]) * (q[1] - p[1])) / d
        la = (s >= -0.03) & (u >= -0.03) & (s + u <= 1.03)
        s, u, Y, X = s[la, None], u[la, None], Y[la], X[la]
        for image, a in zip(images, attributs):
            image[Y, X] = a[k, 0] + s * (a[k, 1] - a[k, 0]) + u * (a[k, 2] - a[k, 0])
        qui[Y, X] = k
    return qui, images


def deborder(qui, images, uv, *attributs):
    """Étend chaque triangle d'un point de l'atlas là où aucun autre ne passe : le plus mince a encore sa couleur."""
    n = len(qui)
    vide, pres = qui < 0, np.ones((n, n), np.float32)
    for k, coins in enumerate(uv * n - 0.5):
        x0, y0 = np.maximum(np.floor(coins.min(0)).astype(int) - 1, 0)
        x1, y1 = np.minimum(np.ceil(coins.max(0)).astype(int) + 1, n - 1)
        Y, X = np.nonzero(vide[y0:y1 + 1, x0:x1 + 1])
        for i in range(3) if len(X) else ():
            a, b = coins[i], coins[(i + 1) % 3]
            ab, q = b - a, np.column_stack([X + x0, Y + y0]) - a
            t = np.clip(q @ ab / max(ab @ ab, 1e-12), 0, 1)
            loin = np.linalg.norm(q - t[:, None] * ab, axis=1)
            ici = loin < pres[Y + y0, X + x0]
            ou, t = (Y[ici] + y0, X[ici] + x0), t[ici, None]
            pres[ou], qui[ou] = loin[ici], k
            for image, c in zip(images, attributs):
                image[ou] = c[k, i] + t * (c[k, (i + 1) % 3] - c[k, i])


def combler(image, la):
    """Étend les îlots de l'atlas dans le vide : une réduction n'y mêle jamais le fond."""
    niveaux = [(image * la[..., None], la.astype(np.float32))]
    while niveaux[-1][0].shape[0] > 1:
        i, w = niveaux[-1]
        h = i.shape[0] // 2
        i, w = i.reshape(h, 2, h, 2, -1).sum((1, 3)), w.reshape(h, 2, h, 2).sum((1, 3))
        niveaux.append((i / np.maximum(w, 1e-9)[..., None], (w > 0).astype(np.float32)))
    plein = niveaux[-1][0]
    for i, w in reversed(niveaux[:-1]):
        plein = np.where(w[..., None] > 0, i, plein.repeat(2, 0).repeat(2, 1))
    return plein


def tisser(ou, vers, metres):
    """Une toile projetée sur le corps par ses trois faces : sa hauteur et son gris, autour de 1."""
    n, dossier = 512, UNITY / "Matieres~"
    surface, teinte = lire_image(dossier / "toile_s.jpg", n)[..., 2], lineaire(lire_image(dossier / "toile_c.jpg", n)) @ LUM
    poids = np.abs(vers) ** 6
    poids /= np.maximum(poids.sum(-1, keepdims=True), 1e-9)
    hauteur, gris = np.zeros(len(ou), np.float32), np.zeros(len(ou), np.float32)
    for k, (i, j) in enumerate(((1, 2), (0, 2), (0, 1))):
        x, y = (ou[:, i] / metres % 1 * n), (ou[:, j] / metres % 1 * n)
        x0, y0 = x.astype(np.int64), y.astype(np.int64)
        fx, fy = x - x0, y - y0
        for dx, px in ((0, 1 - fx), (1, fx)):
            for dy, py in ((0, 1 - fy), (1, fy)):
                a, b = (y0 + dy) % n, (x0 + dx) % n
                hauteur += poids[:, k] * px * py * surface[a, b]
                gris += poids[:, k] * px * py * teinte[a, b]
    return hauteur - surface.mean(), gris / teinte.mean()


def peindre(m, fiche, tab, range_, n):
    """Les quatre images du corps : ce que son champ dit en chaque point de l'atlas."""
    place = tab["v"][tab["t"]]
    coins = range_["triangles"][:, ::-1]
    uv, attributs = range_["uv"][coins], (place, range_["n"][coins], range_["t"][coins])
    qui, (ou, normale, tangente) = lever(n, uv, *attributs)
    # Un point de l'atlas fait `pas` mètres, moins au visage qu'ailleurs.
    aires = np.linalg.norm(np.cross(place[:, 1] - place[:, 0], place[:, 2] - place[:, 0]), axis=1)
    au_visage = m.part_du_visage(place.mean(1)) > 0.5 if "visage" in fiche else np.zeros(len(place), bool)
    pas = {bool(k): math.sqrt(aires[au_visage == k].sum() / 2 / (au_visage[qui[qui >= 0]] == k).sum()) for k in np.unique(au_visage)}
    if "visage" in fiche:
        deborder(qui, (ou, normale, tangente), uv, *attributs)
    la = qui >= 0
    p = mannequin.coller(m, ou[la])
    hauteur, fil = tisser(p, np.asarray(normale[la] @ VERS_UNITY), fiche["toile_m"])
    couleur, vers, rugosite, ombre, matiere, poils = mannequin.peindre(m, p, fil)

    def poser(valeurs):
        image = np.zeros((n, n, valeurs.shape[1] if valeurs.ndim > 1 else 1), np.float32)
        image[la] = valeurs if valeurs.ndim > 1 else valeurs[:, None]
        return image
    masque = np.stack([*((matiere == k).astype(np.float32) for k in ETOFFES), poils], 1)
    drap = masque[:, :3].sum(1)
    # La normale du champ, dans le repère que le jeu refait à chaque point : celui de la normale et de la tangente du maillage.
    N = normale[la] / np.maximum(np.linalg.norm(normale[la], axis=1, keepdims=True), 1e-9)
    T = tangente[la][:, :3]
    T = T - N * (T * N).sum(1, keepdims=True)
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    B = np.cross(N, T) * np.sign(tangente[la][:, 3:])
    dehors = vers @ VERS_UNITY.T
    relief = np.stack([(dehors * T).sum(1), (dehors * B).sum(1), np.maximum((dehors * N).sum(1), 0.05)], 1)
    # Le fil a son relief : la pente de sa hauteur, lue dans l'atlas.
    gy, gx = np.gradient(combler(poser(hauteur), la)[..., 0])
    force = np.where(au_visage[qui[la]], *(fiche["relief_du_fil_m"] / pas.get(k, 1.0) for k in (True, False))).astype(np.float32)
    relief[:, 0] -= gx[la] * force * drap
    relief[:, 1] -= gy[la] * force * drap
    relief /= np.linalg.norm(relief, axis=1, keepdims=True)
    couleur, masque = combler(poser(couleur), la), combler(poser(masque), la)
    clarte = couleur.mean(2, keepdims=True) if "visage" in fiche else np.ones((n, n, 1), np.float32)

    def reduire(image):
        return image.reshape(n // 2, 2, n // 2, 2, -1).mean((1, 3))
    # Le masque est deux fois moins fin que la couleur. Pesé par elle, il ne donne pas à la peau, au bord d'une barbe, la teinte des poils.
    masque = reduire(masque * clarte) / np.maximum(reduire(clarte), 1e-9)
    sorties = UNITY / "Corps~"
    ecrire_image(ecran(couleur), sorties / f"{fiche['id']}_c.jpg")
    ecrire_image(combler(poser(relief), la) * 0.5 + 0.5, sorties / f"{fiche['id']}_n.jpg", 95)
    ecrire_image(combler(poser(np.stack([rugosite, ombre, np.zeros_like(ombre)], 1)), la), sorties / f"{fiche['id']}_s.jpg")
    ecrire_image(masque, sorties / f"{fiche['id']}_r.png")
    print(f"{fiche['id']} : atlas couvert à {la.mean():.0%} ; un point fait " + ", au visage ".join(f"{pas[k] * 1000:.2f} mm" for k in sorted(pas)) + " ; " + ", ".join(f"{nom} {(matiere == k).mean():.0%}" for k, nom in enumerate(mannequin.MATIERES) if (matiere == k).any()))


# ---------- Le maillage ----------

def objet(nom, points, faces):
    m = bpy.data.meshes.new(nom)
    m.from_pydata([tuple(p) for p in points], [], [tuple(int(i) for i in f) for f in faces])
    o = bpy.data.objects.new(nom, m)
    bpy.context.scene.collection.objects.link(o)
    return o


def garder(o, visage):
    """Le visage gardera plus de triangles que le reste, dans tous les niveaux tirés de cet objet. `visage` : la part qu'y a chaque sommet."""
    groupe = o.vertex_groups.new(name=AILLEURS)
    poids = np.round(1 - 0.99 * visage, 2)
    for k in np.unique(poids):
        groupe.add(np.flatnonzero(poids == k).tolist(), float(k), "REPLACE")


def alleger(o, triangles, tient=0.01):
    """Une copie réduite à ce nombre de triangles. `tient` : ce que pèse une arête du visage, s'il faut le garder ; plus on allège, plus il en faut."""
    copie = o.copy()
    copie.data = o.data.copy()
    bpy.context.scene.collection.objects.link(copie)
    d = copie.modifiers.new("alleger", "DECIMATE")
    d.ratio = min(1.0, triangles / sum(len(p.vertices) - 2 for p in o.data.polygons))
    d.use_collapse_triangulate = True
    if AILLEURS in o.vertex_groups:
        d.vertex_group, d.vertex_group_factor = AILLEURS, tient
    vue = bpy.context.evaluated_depsgraph_get()
    m = bpy.data.meshes.new_from_object(copie.evaluated_get(vue), preserve_all_data_layers=True, depsgraph=vue)
    copie.modifiers.clear()
    copie.data = m
    return copie


def sommets(o):
    v = np.empty(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get("co", v)
    return v.reshape(-1, 3)


def deplier(o, visage=None, fois=1.0):
    """Étale la peau dans l'atlas, à la même échelle partout, sauf les faces du `visage`, `fois` plus grandes."""
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o

    def etaler():
        bpy.ops.uv.smart_project(angle_limit=math.radians(64), island_margin=0.0, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)

    if visage is not None:
        bpy.context.tool_settings.mesh_select_mode = (False, False, True)
        for faces in (~visage, visage):  # chacun ses îlots
            o.data.polygons.foreach_set("select", faces)
            bpy.ops.object.mode_set(mode="EDIT")
            etaler()
            bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    if visage is None:
        etaler()
    bpy.ops.uv.select_all(action="SELECT")
    if visage is not None:
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")
        uv = np.empty(len(o.data.loops) * 2)
        o.data.uv_layers[0].data.foreach_get("uv", uv)
        tours = np.empty(len(o.data.polygons), np.int64)
        o.data.polygons.foreach_get("loop_total", tours)
        o.data.uv_layers[0].data.foreach_set("uv", uv * np.where(visage, fois, 1.0).repeat(tours).repeat(2))
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", scale=True, shape_method="CONCAVE", margin_method="FRACTION", margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")


def niveau(m, o):
    """Les tableaux d'un maillage : ses sommets, ses triangles, son atlas par coin, ses os et leurs poids."""
    d = o.data
    d.calc_loop_triangles()
    v = sommets(o)
    t, b = (np.empty(len(d.loop_triangles) * 3, np.int64) for _ in range(2))
    d.loop_triangles.foreach_get("vertices", t)
    d.loop_triangles.foreach_get("loops", b)
    uv = np.empty(len(d.loops) * 2)
    d.uv_layers[0].data.foreach_get("uv", uv)
    os_, poids, _ = m.poids(v)
    return {"v": v, "t": t.reshape(-1, 3), "b": b.reshape(-1, 3), "uv": uv.reshape(-1, 2), "os": os_, "poids": poids}


def normales(v, t):
    """Lisses : la moyenne des faces, pesée par leur aire. Deux sommets au même endroit en partagent une."""
    _, meme = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    meme = meme.ravel()
    f = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    n = np.zeros((meme.max() + 1, 3))
    for k in range(3):
        np.add.at(n, meme[t[:, k]], f)
    n = n[meme]
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def ranger(tab):
    """Un niveau tel que le jeu le lit : des sommets sans doublon, et leurs triangles dans le sens d'Unity. `n`, s'il en a, dit sa
    normale en chaque coin ; sinon elle est lisse partout."""
    s, uv = tab["t"].ravel(), tab["uv"][tab["b"].ravel()]
    n = tab["n"].reshape(-1, 3) if "n" in tab else normales(tab["v"], tab["t"])[s]
    cles = np.column_stack([s, np.round(uv * 16384), *([np.round(n * 64)] if "n" in tab else [])]).astype(np.int64)
    _, premier, rang = np.unique(cles, axis=0, return_index=True, return_inverse=True)
    rang = rang.ravel()
    s, uv, n, t = s[premier], uv[premier], n[premier], rang.reshape(-1, 3)
    v = tab["v"][s]
    # Les tangentes suivent l'atlas : une par coin, puis la moyenne des triangles qui s'y touchent.
    e1, e2 = v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]
    d1, d2 = uv[t[:, 1]] - uv[t[:, 0]], uv[t[:, 2]] - uv[t[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    signe = np.where(det < 0, -1.0, 1.0)[:, None]
    tx = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * signe
    ty = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * signe
    T, B = np.zeros_like(v), np.zeros_like(v)
    for k in range(3):
        np.add.at(T, t[:, k], tx)
        np.add.at(B, t[:, k], ty)
    T -= n * (T * n).sum(1, keepdims=True)
    longueur = np.linalg.norm(T, axis=1, keepdims=True)
    secours = np.cross(n, np.where(np.abs(n[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]]))
    T = np.where(longueur > 1e-9, T / np.maximum(longueur, 1e-12), secours / np.maximum(np.linalg.norm(secours, axis=1, keepdims=True), 1e-9))
    main = np.where((np.cross(n, T) * B).sum(1) < 0, -1.0, 1.0)
    poids = np.floor(tab["poids"][s] * 255 + 0.5).astype(np.int64)
    poids[:, 0] += 255 - poids.sum(1)
    return {"v": v @ VERS_UNITY.T, "n": n @ VERS_UNITY.T, "t": np.column_stack([T @ VERS_UNITY.T, -main]), "uv": uv,
            "os": tab["os"][s], "poids": poids, "triangles": t[:, ::-1]}


# ---------- Le fichier ----------

def ecrire(chemin, fiche, tetes, niveaux, cuits, empreintes):
    """Le fichier `.corps` : un en-tête JSON, puis ses tableaux à la suite, tous petit-boutistes."""
    blocs, place = [], 0

    def poser(a):
        nonlocal place
        octets = a.tobytes()
        octets += b"\0" * (-len(octets) % 4)
        ici = place
        blocs.append(octets)
        place += len(octets)
        return ici

    entete = {"id": fiche["id"], "taille_m": fiche["taille_m"], "os": len(gestes.OS), "images": empreintes, "niveaux": [], "gestes": [], "prises": []}
    for prise in fiche["prises"]:
        os_, m = gestes.tenir(tetes, prise)
        m = np.column_stack([VERS_UNITY @ m[:, :3] @ PIECE_VERS_UNITY.T, VERS_UNITY @ m[:, 3]])
        entete["prises"].append({"nom": prise["nom"], "piece": prise["piece"], "os": os_, "matrice": [round(float(v), 5) for v in m.ravel()]})
    for n in niveaux:
        entete["niveaux"].append({
            "sommets": len(n["v"]), "indices": int(n["triangles"].size),
            "position": poser(n["v"].astype("<f4")), "normale": poser(np.column_stack([n["n"], np.zeros(len(n["n"]))]).astype("<f4")),
            "tangente": poser(n["t"].astype("<f4")), "uv": poser(n["uv"].astype("<f4")),
            "rangs": poser(n["os"].astype("u1")), "poids": poser(n["poids"].astype("u1")), "triangles": poser(n["triangles"].astype("<i4"))})
    lignes = np.concatenate([c["matrices"] for c in cuits])
    debut = 0
    for c in cuits:
        entete["gestes"].append({"nom": c["nom"], "debut": debut, "images": len(c["matrices"]), "cadence": c["cadence"], "vitesse_m_s": round(c["vitesse"] * tetes[0][2], 4), "main_m": [round(float(v), 4) for v in c["main"]]})
        debut += len(c["matrices"])
    entete["images_de_gestes"], entete["animation"] = debut, poser(lignes.astype("<f4"))
    texte = json.dumps(entete, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    texte += b" " * (-len(texte) % 4)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(b"CORPS001" + struct.pack("<I", len(texte)) + texte + b"".join(blocs))
    print(f"{chemin.name} : " + ", ".join(f"{n['triangles'].size // 3} triangles et {len(n['v'])} sommets" for n in niveaux) + f" ; {len(cuits)} gestes, {debut} images ; {len(fiche['prises'])} prises ; {chemin.stat().st_size // 1024} Ko")


def faconner(fiche):
    """Un mannequin et ses trois niveaux de détail, dépliés dans le même atlas."""
    m = mannequin.Mannequin(fiche)
    points, faces = mannequin.envelopper(m)
    dense = objet(fiche["id"] + " dense", points, faces)
    if "visage" in fiche:
        garder(dense, m.part_du_visage(points))
    fin = alleger(dense, fiche["niveaux"][0])
    colles = mannequin.coller(m, sommets(fin))
    fin.data.vertices.foreach_set("co", colles.astype(np.float64).ravel())
    fin.data.update()
    if "visage" in fiche:
        deplier(fin, m.part_du_visage(np.array([colles[list(f.vertices)].mean(0) for f in fin.data.polygons])) > 0.5, fiche["visage"])
    else:
        deplier(fin)
    return m, [fin, *(alleger(fin, n, 0.06) for n in fiche["niveaux"][1:])]


def fabriquer(fiche, n):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    m, objets = faconner(fiche)
    tabs = [niveau(m, o) for o in objets]
    ranges = [ranger(t) for t in tabs]
    peindre(m, fiche, tabs[0], ranges[0], n)
    tetes = m.tetes()
    images = {c: hashlib.sha256((UNITY / "Corps~" / f"{fiche['id']}_{c}.{'png' if c == 'r' else 'jpg'}").read_bytes()).hexdigest()[:20] for c in "cnsr"}
    ecrire(UNITY / "Corps" / f"{fiche['id']}.corps", fiche, tetes, ranges, gestes.cuire(tetes, VERS_UNITY), images)


# ---------- La planche ----------

def planche(fiches, sortie, voulus, instants=(0.0, 0.25, 0.5, 0.75), cap=35.0, taille=(1800, 1100)):
    """Une image de contrôle : chaque corps, une rangée par geste, peint de ses matières. « geste:nom » lui met en main l'objet nommé."""
    sys.path.insert(0, str(ICI.parent / "montagne"))
    import kit
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    teintes = np.array([(0.55, 0.36, 0.26), (0.07, 0.045, 0.03), (0.30, 0.10, 0.07), (0.16, 0.20, 0.28), (0.24, 0.20, 0.15), (0.09, 0.055, 0.03), (0.6, 0.45, 0.2)])
    colonnes, x = len(instants), 0.0
    for fiche in fiches:
        m, objets = faconner(fiche)
        o = objets[0]
        tetes, v = m.tetes(), sommets(o)
        os_, poids, _ = m.poids(v)
        o.data.calc_loop_triangles()
        t = np.array([tuple(f.vertices) for f in o.data.loop_triangles])
        matiere = m.champ(v[t].mean(1))[1]
        for rang, voulu in enumerate(voulus):
            nom, _, charge = voulu.partition(":")
            tours, bassin, *_ = gestes.lire(nom)
            objets_tenus = [(*gestes.tenir(tetes, q), kit.dessiner(q["piece"], 0)) for q in fiche["prises"] if q["nom"] == charge]
            if charge and not objets_tenus:
                raise SystemExit(f"prise inconnue : {charge}")
            for c, u in enumerate(instants):
                k = int(u * len(tours)) % len(tours)
                monde, p = gestes.poser(tetes, tours[k], bassin[k])
                q = np.zeros_like(v)
                for j in range(4):
                    r = np.array(monde)[os_[:, j]]
                    q += poids[:, j:j + 1] * (np.einsum("nij,nj->ni", r, v - tetes[os_[:, j]]) + np.array(p)[os_[:, j]])
                a = math.radians(cap)
                vue, place = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]]), [x + c * 1.15, 0, -rang * 2.15]
                for os_tenu, prise, F in objets_tenus:
                    s = np.array(F.points) @ prise[:, :3].T + prise[:, 3]
                    s = (s - tetes[os_tenu]) @ np.array(monde[os_tenu]).T + p[os_tenu]
                    tenu = objet(f"{voulu} {c}", s @ vue + place, F.faces)
                    couche = tenu.data.color_attributes.new("teinte", "FLOAT_COLOR", "CORNER")
                    fonds = {"fer": (0.05, 0.05, 0.06, 1), "couleurs": (0.62, 0.42, 0.20, 1), "toile": (0.62, 0.55, 0.42, 1)}
                    couche.data.foreach_set("color", np.array([fonds.get(m_, (0.36, 0.24, 0.13, 1)) for f, m_ in zip(F.faces, F.couches) for _ in f]).ravel())
                q = q @ vue
                ici = objet(f"{fiche['id']} {nom} {c}", q + place, t)
                for f in ici.data.polygons:
                    f.use_smooth = True
                couche = ici.data.color_attributes.new("teinte", "FLOAT_COLOR", "CORNER")
                couche.data.foreach_set("color", np.column_stack([teintes[matiere], np.ones(len(t))]).repeat(3, 0).ravel())
        for o in objets:
            bpy.data.objects.remove(o)
        bpy.data.objects.remove(bpy.data.objects[fiche["id"] + " dense"])
        x += colonnes * 1.15 + 0.35
    matiere = bpy.data.materials.new("corps")
    matiere.use_nodes = True
    arbre = matiere.node_tree
    lit = arbre.nodes.new("ShaderNodeVertexColor")
    lit.layer_name = "teinte"
    fond = next(n for n in arbre.nodes if n.type == "BSDF_PRINCIPLED")
    fond.inputs["Roughness"].default_value = 0.9
    arbre.links.new(lit.outputs["Color"], fond.inputs["Base Color"])
    for o in bpy.data.objects:
        o.data.materials.append(matiere)
    large, haut = x - 0.35, len(voulus) * 2.15
    camera = bpy.data.objects.new("vue", bpy.data.cameras.new("vue"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", max(large, haut * taille[0] / taille[1])
    camera.location, camera.rotation_euler = (large / 2 - 0.55, -20, -haut / 2 + 1.95), (math.radians(90), 0, 0)
    soleil = bpy.data.objects.new("soleil", bpy.data.lights.new("soleil", "SUN"))
    soleil.data.energy, soleil.data.angle, soleil.rotation_euler = 3.2, 0.1, (math.radians(52), math.radians(8), math.radians(-38))
    for o in (camera, soleil):
        scene.collection.objects.link(o)
    scene.camera = camera
    scene.world = bpy.data.worlds.new("ciel")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.62, 0.72, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising = 24, False
    scene.view_settings.view_transform = "Standard"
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
    bpy.ops.render.render(write_still=True)


def principal():
    lecteur = argparse.ArgumentParser(description="Prépare les corps des gens de Chambéry.")
    lecteur.add_argument("--corps", help="un seul, par son identifiant")
    lecteur.add_argument("--planche", type=Path, help="dessine les corps dans leurs gestes, sans rien écrire d'autre")
    lecteur.add_argument("--gestes", default="debout,marche", help="les gestes de la planche, séparés par des virgules")
    lecteur.add_argument("--cap", type=float, default=35.0, help="d'où la planche regarde les corps, en degrés")
    a = lecteur.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    recette = json.loads((ICI / "corps.json").read_text(encoding="utf-8"))
    commun = {k: recette[k] for k in ("niveaux", "toile_m", "relief_du_fil_m", "prises")}
    fiches = [{**commun, **c} for c in recette["mannequins"] if a.corps in (None, c["id"])]
    if not fiches:
        raise SystemExit(f"corps inconnu : {a.corps}")
    if a.planche:
        planche(fiches, a.planche.resolve(), a.gestes.split(","), cap=a.cap)
        return
    for fiche in fiches:
        fabriquer(fiche, recette["texture"])


if __name__ == "__main__":
    principal()
