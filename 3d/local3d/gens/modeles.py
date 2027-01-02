"""Prépare pour Unity les corps modelés ailleurs, un squelette Mixamo dedans.

    blender -b --factory-startup -P 3d/local3d/gens/modeles.py -- --depot <dossier>                          tous
    blender -b --factory-startup -P 3d/local3d/gens/modeles.py -- --depot <dossier> --corps marchand         un seul
    blender -b --factory-startup -P 3d/local3d/gens/modeles.py -- --depot <dossier> --corps marchand --planche <image.png>
                                                                                     ses gestes et ses étoffes, sans rien écrire d'autre

Les sources restent hors de git, dans `--depot` : `<source>/<source>.fbx` et ses images `_couleur`, `_normale`, `_rugosite`.
La fiche de chacun est dans `corps.json`, sous `modeles`. Il en sort les mêmes fichiers que de `corps.py`, et le jeu ne fait pas
la différence : mêmes os, mêmes gestes, mêmes prises.

Une fiche dit, dans l'ordre, comment reconnaître chaque étoffe à sa couleur et à sa place ; la première règle qui accepte un
point l'emporte. Ce que le jeu teint (`chaperon`, `robe`, `chausses`, `cheveux`) perd sa couleur et garde ses nuances ; le reste
garde tout. Une femme porte son tablier dans le canal des chausses.
"""

from __future__ import annotations

import argparse
import hashlib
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
sys.dont_write_bytecode = True
import corps  # noqa: E402
import gestes  # noqa: E402

GRIS, POIL = 0.2140, 0.045  # la luminance linéaire d'une étoffe neutre et celle des cheveux : ce à quoi le jeu rapporte une teinte
TEINTS = ("chaperon", "robe", "chausses", "cheveux")  # l'ordre des canaux de `_r.png`
JAMBE = 0.868  # de la hanche à la cheville, en hauteurs de hanche, chez l'homme de référence
DOIGTS = {"Thumb": (4, 10, 12), "Index": (14, 24, 16), "Middle": (18, 28, 18), "Ring": (22, 30, 20), "Pinky": (26, 32, 20)}  # de combien chaque phalange se plie, en degrés


def marche(bas, haut, x):
    t = np.clip((x - bas) / (haut - bas), 0, 1)
    return t * t * (3 - 2 * t)


def unites(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)


# ---------- Lire ----------

def lire_image(chemin, taille):
    """Une image en valeurs brutes, à cette taille : réduite par moyenne, ou agrandie point par point."""
    n = bpy.data.images.load(str(chemin), check_existing=True).size[0]
    if n >= taille:
        return corps.lire_image(chemin, taille)
    return corps.lire_image(chemin, n).repeat(taille // n, 0).repeat(taille // n, 1)


class Modele:
    """Un corps lu dans sa source, au repos, en mètres, les pieds au sol : ses sommets, ses triangles, son atlas, la part de chaque os."""

    def __init__(self, fiche, dossier: Path):
        self.fiche = fiche
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=str(dossier / f"{dossier.name}.fbx"))
        maillages = [o for o in bpy.data.objects if o.type == "MESH"]
        squelettes = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        if len(maillages) != 1 or len(squelettes) != 1:
            raise ValueError(f"{dossier.name} : un maillage et un squelette attendus, {len(maillages)} et {len(squelettes)} trouvés")
        o, squelette = maillages[0], squelettes[0]
        squelette.data.pose_position = "REST"
        bpy.context.view_layer.update()
        m = o.data
        m.calc_loop_triangles()
        monde = np.array(o.matrix_world)
        v = corps.sommets(o) @ monde[:3, :3].T + monde[:3, 3]
        pied = v[:, 2].min()
        echelle = fiche["taille_m"] / (v[:, 2].max() - pied)
        self.v = (v - [0, 0, pied]) * echelle
        t, b = (np.empty(len(m.loop_triangles) * 3, np.int64) for _ in range(2))
        m.loop_triangles.foreach_get("vertices", t)
        m.loop_triangles.foreach_get("loops", b)
        uv, nor = np.empty(len(m.loops) * 2), np.empty(len(m.loops) * 3)
        m.uv_layers[0].data.foreach_get("uv", uv)
        m.corner_normals.foreach_get("vector", nor)
        nor = nor.reshape(-1, 3) @ np.linalg.inv(monde[:3, :3])
        # Par coin de triangle : sa place dans l'atlas, et la normale contre laquelle le relief de la source a été cuit.
        self.t, self.uv, self.n = t.reshape(-1, 3), uv.reshape(-1, 2)[b.reshape(-1, 3)], unites(nor)[b.reshape(-1, 3)]

        # Ses os portent les noms de Mixamo, à la colonne et au cou près ; un doigt, un pan de robe reviennent à l'os qui les porte.
        os_ = {x.name.split(":")[-1]: x for x in squelette.data.bones}
        tete = os_["Head"]
        dos = []
        while tete.parent:
            tete = tete.parent
            dos.append(tete.name.split(":")[-1])
        if len(dos) != 5:
            raise ValueError(f"{dossier.name} : cinq os de la hanche à la tête attendus, {len(dos)} trouvés")
        noms = dict(zip(reversed(dos), ("Hips", "Spine", "Spine1", "Spine2", "Neck")))
        noms |= {nom: nom for nom in gestes.OS if nom in os_ and nom not in noms and not nom.startswith("Spine")}
        absents = set(gestes.OS) - set(noms.values())
        if absents:
            raise ValueError(f"{dossier.name} : os absents du squelette : {', '.join(sorted(absents))}")

        def porteur(nom):
            x = os_.get(nom)
            while x and x.name.split(":")[-1] not in noms:
                x = x.parent
            return gestes.RANG[noms[x.name.split(":")[-1]]] if x else None
        sq = np.array(squelette.matrix_world)
        ou = {nom: (((sq @ np.append(np.array(p), 1))[:3] - [0, 0, pied]) * echelle) for x in os_.values() for nom, p in ((x.name.split(":")[-1], x.head_local), (x.name.split(":")[-1] + "|bout", x.tail_local))}
        self.tetes = np.array([ou[next(k for k, n in noms.items() if n == nom)] for nom in gestes.OS])
        # Les gestes se mesurent en hauteurs de hanche : la sienne est celle que demandent ses jambes, pour que son pied posé ne glisse pas.
        R = gestes.RANG
        jambe = np.mean([np.linalg.norm(self.tetes[R[c + "Leg"]] - self.tetes[R[c + "UpLeg"]]) + np.linalg.norm(self.tetes[R[c + "Foot"]] - self.tetes[R[c + "Leg"]]) for c in ("Left", "Right")])
        self.tetes[0][2] = jambe / JAMBE

        groupes = {g.index: g.name.split(":")[-1] for g in o.vertex_groups}
        rang = {i: porteur(nom) for i, nom in groupes.items()}
        self.w, main = np.zeros((len(self.v), len(gestes.OS))), {}
        for i, s in enumerate(m.vertices):
            for x in s.groups:
                if x.weight > 1e-4 and rang[x.group] is not None:
                    self.w[i, rang[x.group]] += x.weight
                    if "Hand" in groupes[x.group] and groupes[x.group][-1].isdigit():
                        main.setdefault(groupes[x.group], {})[i] = x.weight
        nus = np.flatnonzero(self.w.sum(1) < 1e-4)
        if len(nus):
            raise ValueError(f"{dossier.name} : {len(nus)} sommets sans os")
        self.w /= self.w.sum(1, keepdims=True)
        self._fermer_les_mains(main, ou)
        self._souder()

    def _fermer_les_mains(self, main, ou):
        """Une main modelée à plat se détend : chaque phalange se plie vers la paume, et emmène celles qui la suivent."""
        bouge = np.zeros_like(self.v)
        for cote, dedans in (("Left", -1.0), ("Right", 1.0)):
            for doigt, angles in DOIGTS.items():
                noms = [f"{cote}Hand{doigt}{k}" for k in (1, 2, 3)]
                if noms[0] not in ou:
                    continue
                d = gestes.unite(ou[noms[1]] - ou[noms[0]])
                paume = np.array([dedans, 0.0, 0.0])
                axe = gestes.unite(np.cross(d, paume - d * (paume @ d)))
                tour, place = np.eye(3), np.zeros(3)
                for nom, angle in zip(noms, angles):
                    a = math.radians(angle)
                    k = np.array([[0, -axe[2], axe[1]], [axe[2], 0, -axe[0]], [-axe[1], axe[0], 0]])
                    r = np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k
                    place = tour @ (ou[nom] - r @ ou[nom]) + place
                    tour = tour @ r
                    for i, w in main.get(nom, {}).items():
                        bouge[i] += w * (tour @ self.v[i] + place - self.v[i])
        self.v += bouge

    def _souder(self):
        """Un seul sommet par place : la source en a un de chaque côté d'une couture de l'atlas, et l'allègement y ouvrirait une fente."""
        _, ou, groupe, compte = np.unique(np.round(self.v / 2e-5).astype(np.int64), axis=0, return_index=True, return_inverse=True, return_counts=True)
        groupe = groupe.ravel()
        w = np.zeros((len(ou), self.w.shape[1]))
        np.add.at(w, groupe, self.w)
        self.v, self.w, t = self.v[ou], w / compte[:, None], groupe[self.t]
        plein = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])
        self.t, self.uv, self.n = t[plein], self.uv[plein], self.n[plein]

    def objet(self, nom):
        """Ce corps en objet de Blender : son atlas, et un groupe de sommets par os."""
        o = corps.objet(nom, self.v, self.t)
        o.data.uv_layers.new(name="atlas").data.foreach_set("uv", self.uv.reshape(-1, 2).ravel())
        for k, nom_d_os in enumerate(gestes.OS):
            g = o.vertex_groups.new(name=nom_d_os)
            for i in np.flatnonzero(self.w[:, k] > 1e-4):
                g.add([int(i)], float(self.w[i, k]), "REPLACE")
        return o


def niveau(o):
    """Les tableaux d'un maillage : ses sommets, ses triangles, son atlas par coin, ses quatre os les plus forts et leurs parts."""
    d = o.data
    d.calc_loop_triangles()
    t, b = (np.empty(len(d.loop_triangles) * 3, np.int64) for _ in range(2))
    d.loop_triangles.foreach_get("vertices", t)
    d.loop_triangles.foreach_get("loops", b)
    uv = np.empty(len(d.loops) * 2)
    d.uv_layers[0].data.foreach_get("uv", uv)
    rang = {g.index: gestes.RANG.get(g.name) for g in o.vertex_groups}
    w = np.zeros((len(d.vertices), len(gestes.OS)))
    for i, s in enumerate(d.vertices):
        for g in s.groups:
            if rang[g.group] is not None:
                w[i, rang[g.group]] = g.weight
    ordre = np.argsort(-w, 1)[:, :4]
    part = np.take_along_axis(w, ordre, 1)
    return {"v": corps.sommets(o), "t": t.reshape(-1, 3), "b": b.reshape(-1, 3), "uv": uv.reshape(-1, 2), "os": ordre, "poids": part / part.sum(1, keepdims=True)}


def morceaux(t, n):
    """Le numéro du morceau de chacun des `n` sommets : ceux qu'un chemin de triangles relie portent le même."""
    marque = np.arange(n)
    while True:
        bas, avant = marque[t].min(1), marque.copy()
        for k in range(3):
            np.minimum.at(marque, t[:, k], bas)
        if (marque == avant).all():
            return marque


def ilots(m: Modele):
    """Le numéro d'îlot de chaque triangle : ceux qui se touchent dans l'atlas portent le même."""
    _, noeud = np.unique(np.column_stack([m.t.ravel(), np.round(m.uv.reshape(-1, 2) * 8192)]).astype(np.int64), axis=0, return_inverse=True)
    noeud = noeud.reshape(-1, 3)
    return morceaux(noeud, noeud.max() + 1)[noeud[:, 0]]


def accorder(tab, m: Modele, pas, n):
    """Rend à un niveau allégé ce que l'allègement brouille : la normale de la source en chaque coin, et, pour un triangle qui enjambe
    une couture, sa vraie place dans l'atlas. `pas` : ce que fait un point de l'atlas, en mètres ; `n` : sa taille."""
    arbre = BVHTree.FromPolygons([Vector(p) for p in m.v], m.t.tolist())
    face = unites(np.cross(m.v[m.t[:, 1]] - m.v[m.t[:, 0]], m.v[m.t[:, 2]] - m.v[m.t[:, 0]]))
    ilot, image = ilots(m), corps.lever(n, m.uv, m.v[m.t])[0]

    def pres(p, vers):
        """Le triangle de la source sous ce point, du même côté du drap : une étoffe mince a deux faces."""
        vus = [(d, i) for _, _, i, d in arbre.find_nearest_range(Vector(p), 0.04) if face[i] @ vers > 0.3]
        return min(vus)[1] if vus else arbre.find_nearest(Vector(p))[2]

    def parts(g, p):
        a, b, c = m.v[m.t[g]]
        x = np.linalg.lstsq(np.column_stack([b - a, c - a]), p - a, rcond=None)[0]
        return np.array([1 - x.sum(), *x])
    coins, uv = tab["v"][tab["t"]], tab["uv"][tab["b"]].copy()
    nor, deplaces = np.empty_like(coins), 0
    for k, (trois, vers) in enumerate(zip(coins, unites(np.cross(coins[:, 1] - coins[:, 0], coins[:, 2] - coins[:, 0])))):
        for j in range(3):
            g = pres(trois[j], vers)
            x = np.clip(parts(g, trois[j]), 0, 1)
            nor[k, j] = x @ m.n[g]
        milieu = trois.mean(0)
        g = pres(milieu, vers)
        ici = parts(g, milieu) @ m.uv[g]
        long_, large = np.linalg.norm(trois - np.roll(trois, 1, 0), axis=1) / (pas * n), np.linalg.norm(uv[k] - np.roll(uv[k], 1, 0), axis=1)
        if np.linalg.norm(ici - uv[k].mean(0)) < 0.02 + 0.3 * long_.max() and (large < 2.5 * long_ + 0.008).all():
            continue
        deplaces += 1
        la = np.array([parts(g, p) @ m.uv[g] for p in trois]) - ici
        for part in (1, 0.6, 0.3, 0.1, 0.01):
            essai = ici + la * part
            vus = (np.vstack([essai, (essai + np.roll(essai, 1, 0)) / 2]) * n).astype(int)
            if (vus >= 0).all() and (vus < n).all() and all(q >= 0 and ilot[q] == ilot[g] for q in image[vus[:, 1], vus[:, 0]]):
                break
        uv[k] = essai
    print(f"{m.fiche['id']} : un niveau de {len(coins)} triangles, {deplaces} remis à leur place dans l'atlas")
    return tab | {"uv": uv.reshape(-1, 2), "b": np.arange(len(coins) * 3).reshape(-1, 3), "n": unites(nor)}


# ---------- Les étoffes ----------

def flouter(a, k):
    """Une moyenne sur (2k+1)² points."""
    for axe in (0, 1):
        b = np.pad(a, [(k + 1, k) if x == axe else (0, 0) for x in range(a.ndim)], mode="edge").cumsum(axe, dtype=np.float64)
        n = a.shape[axe]
        a = ((b.take(np.arange(2 * k + 1, 2 * k + 1 + n), axe) - b.take(np.arange(n), axe)) / (2 * k + 1)).astype(np.float32)
    return a


def classer(regles, couleur, ou, os_du_triangle, qui):
    """La part de chaque étoffe en chaque point de l'atlas.

    Une règle borne ce qu'elle veut : `lum`, la clarté ; `sat` et `ton`, la saturation et la teinte en degrés (un `ton` qui part plus
    haut qu'il n'arrive passe par le rouge) ; `chaud`, le rouge moins le bleu ; `z`, `cote`, `devant`, la place, en mètres ; `os`, le membre."""
    haut, bas = couleur.max(2), couleur.min(2)
    ecart = np.maximum(haut - bas, 1e-6)
    r, v, b = couleur[..., 0], couleur[..., 1], couleur[..., 2]
    ton = np.where(haut == r, (v - b) / ecart % 6, np.where(haut == v, (b - r) / ecart + 2, (r - v) / ecart + 4)) * 60
    mesures = {"lum": couleur @ corps.LUM, "sat": ecart / np.maximum(haut, 1e-6), "ton": ton, "chaud": r - b, "z": ou[..., 2], "cote": np.abs(ou[..., 0]), "x": ou[..., 0], "devant": -ou[..., 1]}
    os_ici = os_du_triangle[np.maximum(qui, 0)]
    pris, parts = qui < 0, {}
    for regle in regles:
        ici = ~pris
        for nom, bornes in regle.items():
            if nom in mesures:
                a, z = bornes
                ici &= (mesures[nom] >= a) & (mesures[nom] <= z) if a <= z else (mesures[nom] >= a) | (mesures[nom] <= z)
        if "os" in regle:
            ici &= np.isin(os_ici, [gestes.RANG[o] for o in gestes.nommer(regle["os"])])
        parts[regle["etoffe"]] = parts.get(regle["etoffe"], 0) + ici.astype(np.float32)
        pris = pris | ici
    # Une étoffe est d'un tenant : un point isolé prend l'avis de ses voisins.
    la = (qui >= 0).astype(np.float32)
    lisses = {nom: flouter(p, 4) for nom, p in parts.items()}
    total = np.maximum(sum(lisses.values()), 1e-6)
    return {nom: marche(0.35, 0.65, p / total) * la for nom, p in lisses.items()}


def ombrer(o, n):
    """L'occlusion propre au corps, cuite au repos : ses plis, le dessous d'un chaperon, l'entre-jambes."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.world = scene.world or bpy.data.worlds.new("monde")
    scene.world.light_settings.distance = 0.22
    scene.cycles.device = carte()
    image = bpy.data.images.new("ombre", n, n, alpha=False, float_buffer=True)
    image.colorspace_settings.name = "Non-Color"
    matiere = bpy.data.materials.new("cuisson")
    matiere.use_nodes = True
    noeud = matiere.node_tree.nodes.new("ShaderNodeTexImage")
    noeud.image = image
    matiere.node_tree.nodes.active = noeud
    o.data.materials.clear()
    o.data.materials.append(matiere)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.bake(type="AO", margin=6)
    pixels = np.empty(n * n * 4, np.float32)
    image.pixels.foreach_get(pixels)
    return pixels.reshape(n, n, 4)[..., 0]


def carte():
    """La carte graphique si Cycles la trouve ; sans elle, le processeur fait le même calcul."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == "OPTIX"
        return "GPU"
    except Exception:
        return "CPU"


def peindre(m: Modele, o, dossier, n):
    """Les quatre images du corps, la part de chaque étoffe, ce que fait un point de l'atlas, et le carré de cuir où une ceinture se taille."""
    fiche, nom = m.fiche, dossier.name
    couleur = lire_image(dossier / f"{nom}_couleur.png", n)
    relief = lire_image(dossier / f"{nom}_normale.png", n) * 2 - 1
    rugosite = lire_image(dossier / f"{nom}_rugosite.png", n)[..., 0]
    place, nor = m.v[m.t], corps.normales(m.v, m.t)[m.t]
    qui, (ou, vers) = corps.lever(n, m.uv, place, nor)
    la = qui >= 0
    domine = np.add.reduce([m.w[m.t[:, c]] for c in range(3)]).argmax(1)
    parts = classer(fiche["regles"], couleur, ou, domine, qui)
    lin = corps.lineaire(couleur).astype(np.float32)
    lum = lin @ corps.LUM
    hauteur, fil = np.zeros((n, n), np.float32), np.ones((n, n), np.float32)
    vers = vers / np.maximum(np.linalg.norm(vers, axis=2, keepdims=True), 1e-9)
    hauteur[la], fil[la] = corps.tisser(ou[la], vers[la], fiche["toile_m"])
    tissage = fiche.get("tissage", 0.35)  # ce qu'on ajoute de fil à une étoffe : tout pour un cuir qui doit devenir laine, peu pour une laine
    sortie, masque, drap = lin.copy(), np.zeros((n, n, 4), np.float32), np.zeros((n, n), np.float32)
    for k, etoffe in enumerate(TEINTS):
        part = parts.get(etoffe)
        if part is None or not (part > 0.5).any():
            continue
        masque[..., k], dedans = part, part > 0.5
        moyenne = np.exp(np.log(np.maximum(lum[dedans], 1e-4)).mean())
        nuance = np.clip(lum / moyenne, 0.25, 4) ** fiche.get("nuance", 0.8)
        if etoffe != "cheveux":
            nuance, drap = nuance * fil ** (1.3 * tissage), drap + part
        nuance /= nuance[dedans].mean()
        sortie = sortie * (1 - part[..., None]) + ((POIL if etoffe == "cheveux" else GRIS) * nuance * part)[..., None]
    drap = np.clip(drap, 0, 1)
    if "peau" in parts:  # des gens qui vivent dehors : le même ton d'un corps à l'autre, que chaque passant nuance
        part = parts["peau"]
        sortie = sortie * (1 + part[..., None] * (np.array(fiche["peau"]) / np.median(lin[part > 0.5], 0) - 1))
    # Le fil a son relief : la pente de sa hauteur, lue dans l'atlas, dont un point fait `pas` mètres.
    aire = np.linalg.norm(np.cross(place[:, 1] - place[:, 0], place[:, 2] - place[:, 0]), axis=1).sum() / 2
    pas = math.sqrt(aire / la.sum())
    gy, gx = np.gradient(corps.combler(hauteur[..., None], la)[..., 0])
    force = fiche["relief_du_fil_m"] * tissage / pas
    relief[..., 0] -= gx * force * drap
    relief[..., 1] -= gy * force * drap
    relief /= np.maximum(np.linalg.norm(relief, axis=2, keepdims=True), 1e-6)
    rugosite = rugosite * (1 - drap) + np.maximum(rugosite, np.clip(0.93 - 0.10 * (fil - 1), 0.8, 1)) * drap
    ombre = ombrer(o, n // 2).repeat(2, 0).repeat(2, 1)
    images = {"c": corps.ecran(corps.combler(sortie, la)), "n": corps.combler(relief, la) * 0.5 + 0.5, "s": corps.combler(np.stack([rugosite, ombre, np.zeros_like(ombre)], -1), la),
              "r": corps.combler(masque, la).reshape(n // 2, 2, n // 2, 2, 4).mean((1, 3))}
    # Le plus grand carré de cuir du corps : une ceinture y prend sa matière.
    cuir = parts.get("cuir", np.zeros((n, n), np.float32)) > 0.9
    k, garde, reste = 0, cuir, cuir.copy()
    while reste.any() and k < 200:
        garde, k = reste, k + 1
        reste = reste & np.roll(reste, 1, 0) & np.roll(reste, -1, 0) & np.roll(reste, 1, 1) & np.roll(reste, -1, 1)
    y, x = np.argwhere(garde)[0] if cuir.any() else (0, 0)
    print(f"{fiche['id']} : atlas couvert à {la.mean():.0%} ; un point fait {pas * 1000:.2f} mm ; " + ", ".join(f"{e} {(p > 0.5).sum() / la.sum():.0%}" for e, p in parts.items()))
    return images, parts, pas, ((x + 0.5) / n, (y + 0.5) / n, max(1, k // 2) / n)


# ---------- La jupe et la ceinture ----------

def pendre_les_manches(m: Modele):
    """Une manche ouverte tient à l'avant-bras par le haut et pend tout droit. `manches` en donne le bord du côté du corps, de haut en bas.

    Le corps est modelé bras écartés, et nul ne l'y voit jamais : la manche se dessine donc comme elle pend les bras baissés, et sa place
    au repos est celle que ses os ramènent là. Plus elle descend, moins elle suit le bras. Rend les sommets qui en sont."""
    j = m.fiche.get("manches")
    if not j:
        return np.zeros(len(m.v), bool)
    R, (haut, bas) = gestes.RANG, j["bord_m"]

    def bord(z):
        return np.interp(z, [bas[0], haut[0]], [bas[1], haut[1]])
    tours, bassin, *_ = gestes.lire("debout")
    monde, place = (np.array(x) for x in gestes.poser(m.tetes, tours[0], bassin[0]))
    x, z = np.abs(m.v[:, 0]), m.v[:, 2]
    est = (z < haut[0]) & (z >= j["sous_m"]) & (x > bord(z))
    # Plus bas, une manche et la jupe se touchent presque, mais aucun triangle ne les relie.
    dessous = z < j["sous_m"]
    numero = morceaux(m.t[dessous[m.t].all(1)], len(m.v))
    for k in np.unique(numero[dessous]):
        morceau = dessous & (numero == k)
        est |= morceau & (x[morceau].mean() > 0.2)
    tourne = np.tile(np.eye(3), (len(m.v), 1, 1))  # ce que devient une normale au repos
    for c, signe in (("Left", 1), ("Right", -1)):
        bras = [R[c + o] for o in ("Arm", "ForeArm", "Hand")]
        coude, main = m.tetes[bras[1]], m.tetes[bras[2]]
        bout = main + gestes.unite(main - coude) * 0.2
        loin, pied = np.full(len(m.v), np.inf), np.zeros_like(m.v)
        for p, q in ((m.tetes[bras[0]], coude), (coude, bout)):
            s = np.clip((m.v - p) @ (q - p) / ((q - p) @ (q - p)), 0, 1)
            d = np.linalg.norm(m.v - p - s[:, None] * (q - p), axis=1)
            pied[d < loin], loin = (p + s[:, None] * (q - p))[d < loin], np.minimum(loin, d)
        ici = np.flatnonzero(est & (m.v[:, 0] * signe > 0) & (loin > 0.05))
        # Son point d'attache glisse vers le coude : la manche se resserre quand le bras descend, sans se réduire à un fil.
        attache = coude + (pied[ici] - coude) * j["glisse"]
        pend = monde[bras[1]] @ (attache - coude).T + place[bras[1]][:, None]
        pend = pend.T + (m.v[ici] - attache) * [j["ampleur"], 1, 1]
        ecart = pend[:, 0] * signe - bord(pend[:, 2])
        pend[:, 0] += signe * (0.04 * np.logaddexp(0, ecart / 0.04) - ecart)  # elle glisse le long de la jupe, jamais dedans
        suit = m.w[ici]
        suit = np.where(np.isin(np.arange(suit.shape[1]), bras), suit, 0)
        suit[:, bras[1]] += 1 - suit.sum(1)
        tenu = np.einsum("nb,bij->nij", suit, monde)
        colle = (tenu @ m.v[ici, :, None])[..., 0] + suit @ (place - np.einsum("bij,bj->bi", monde, m.tetes))
        h = marche(0.05, 0.16, loin[ici])[:, None]
        but = colle * (1 - h) + pend * h
        lache = marche(0.05, j["sur_m"], loin[ici])[:, None]
        w = suit * (1 - lache)
        w[:, R["Hips"]] += lache[:, 0]
        A = np.einsum("nb,bij->nij", w, monde)
        m.w[ici] = w
        m.v[ici] = np.linalg.solve(A, (but - w @ (place - np.einsum("bij,bj->bi", monde, m.tetes)))[..., None])[..., 0]
        tourne[ici] = np.linalg.solve(A, tenu * (1 - h[..., None]) + np.eye(3) * h[..., None])
    m.n = unites(np.einsum("tcij,tcj->tci", tourne[m.t], m.n))
    return est


def suivre_les_cuisses(m: Modele, parts, manches):
    """Une robe, une cotte, un tablier pendent des hanches, et chaque cuisse pousse son côté : sans quoi la jambe les traverse, ou les
    déchire en deux. `jupe` dit de quelles étoffes elle est, et d'où elle pend."""
    j = m.fiche.get("jupe")
    if not j:
        return
    n = next(iter(parts.values())).shape[0]
    x, y = (np.clip((m.uv * n).astype(int), 0, n - 1).transpose(2, 0, 1))
    compte, vu = np.zeros(len(m.v)), np.zeros(len(m.v))
    drap = np.clip(sum(parts[e] for e in j["etoffes"] if e in parts), 0, 1)
    np.add.at(compte, m.t, drap[y, x])
    np.add.at(vu, m.t, 1.0)
    est = compte / np.maximum(vu, 1)
    cotes = np.unique(np.sort(np.concatenate([m.t[:, [0, 1]], m.t[:, [1, 2]], m.t[:, [2, 0]]]), 1), axis=0)
    voisins = np.maximum(np.bincount(cotes.ravel(), minlength=len(m.v)), 1)
    for _ in range(3):  # une jupe est d'un tenant : un sommet mal reconnu suit ses voisins
        somme = np.zeros(len(m.v))
        np.add.at(somme, cotes[:, 0], est[cotes[:, 1]])
        np.add.at(somme, cotes[:, 1], est[cotes[:, 0]])
        est = 0.5 * est + 0.5 * somme / voisins
    R, taille, z = gestes.RANG, m.fiche["taille_m"] / 1.70, m.v[:, 2]
    loin = np.full(len(m.v), np.inf)  # de l'axe de la jambe la plus proche : ce qui en pend loin est du drap, quelle que soit sa couleur
    for c in ("Left", "Right"):
        for haut, bas in (("UpLeg", "Leg"), ("Leg", "Foot")):
            p, q = m.tetes[R[c + haut]], m.tetes[R[c + bas]]
            t = np.clip((m.v - p) @ (q - p) / ((q - p) @ (q - p)), 0, 1)
            loin = np.minimum(loin, np.linalg.norm(m.v - p - t[:, None] * (q - p), axis=1))
    bras = m.w[:, [R[o] for o in gestes.nommer(["bras", "mains"])]].sum(1)
    haut, ourlet = j["haut_m"], j["ourlet_m"]
    la = ((est > 0.45) | (loin > j.get("loin_m", 0.13))) & (z < haut) & (z > ourlet - 0.03) & (bras < 0.3) & ~manches
    devant = marche(0.06, -0.06, m.v[:, 1] - m.tetes[R["LeftUpLeg"]][1])
    suit = np.where(la, (0.90 + 0.10 * devant) * marche(haut, 0.72 * taille, z), 0)
    mollet = suit * j.get("mollet", 0.62) * marche(0.62 * taille, 0.22 * taille, z)
    g = marche(-0.13, 0.13, m.v[:, 0])
    # Ce que le squelette d'origine donnait à une jambe revient aux hanches : la jupe ne connaît plus que ses deux cuisses.
    jambes = [R[o] for o in gestes.nommer(["jambes", "pieds"])]
    m.w[la, R["Hips"]] += m.w[np.ix_(la, jambes)].sum(1)
    m.w[np.ix_(la, jambes)] = 0
    m.w *= (1 - suit)[:, None]
    for nom, part in (("Left", g), ("Right", 1 - g)):
        m.w[:, R[nom + "UpLeg"]] += (suit - mollet) * part
        m.w[:, R[nom + "Leg"]] += mollet * part
    m.w /= m.w.sum(1, keepdims=True)


def ceindre(m: Modele, carre):
    """Serre la robe à la taille et y passe une ceinture de cuir, prise dans le cuir des souliers."""
    c = m.fiche.get("ceinture")
    if not c:
        return
    R, v = gestes.RANG, m.v.copy()
    tronc = [R[o] for o in ("Hips", "Spine", "Spine1", "Spine2", "LeftUpLeg", "RightUpLeg")]
    du_tronc = np.isin(m.w.argmax(1), tronc) & (np.abs(v[:, 0]) < c["largeur_max_m"])
    z0 = c["hauteur_m"]
    axe = v[du_tronc & (np.abs(v[:, 2] - z0) < 0.08)].mean(0)
    serre = 1 - c["serrer"] * np.exp(-((v[:, 2] - z0) / c["sur_m"]) ** 2)
    v[du_tronc, :2] = axe[:2] + (v[du_tronc, :2] - axe[:2]) * serre[du_tronc, None]
    arbre = BVHTree.FromPolygons([Vector(p) for p in v], [tuple(int(i) for i in t) for t in m.t if du_tronc[t].all()])
    n, demi, epais = c.get("pans", 44), c["bande_m"] / 2, 0.0045
    tours = []
    for dz, dr in ((-demi, 0.0), (-demi, epais), (demi, epais), (demi, 0.0)):
        rayons = []
        for k in range(n):
            a = 2 * np.pi * k / n
            d, ici = Vector((np.sin(a), -np.cos(a), 0)), Vector((axe[0], axe[1], z0 + dz))
            touche = arbre.ray_cast(ici + d * 0.6, -d)[0]
            rayons.append((touche - ici).to_2d().length if touche else np.nan)
        rayons = np.array(rayons)
        if np.isnan(rayons).any():
            raise ValueError(f"{m.fiche['id']} : la ceinture ne trouve pas la robe à {z0 + dz:.2f} m")
        rayons = np.maximum(rayons, (np.roll(rayons, 1) + np.roll(rayons, -1)) / 2)  # le cuir est raide : il tend les creux du drap
        tours.append([(axe[0] + np.sin(2 * np.pi * k / n) * (r + dr + 0.001), axe[1] - np.cos(2 * np.pi * k / n) * (r + dr + 0.001), z0 + dz) for k, r in enumerate(rayons)])
    points = np.array(tours).reshape(-1, 3)
    u0, v0, r = carre

    def coin(s, k):
        onde = abs((k / 3) % 2 - 1) * 2 - 1  # va et vient dans le carré de cuir
        return (u0 + onde * r * 0.9, v0 + (s / 3 * 2 - 1) * r * 0.45)
    t, uv, base = [], [], len(v)
    for s in range(3):
        for k in range(n):
            a, b, e, f = (base + s * n + k, base + s * n + (k + 1) % n, base + (s + 1) * n + (k + 1) % n, base + (s + 1) * n + k)
            ua, ub, ue, uf = coin(s, k), coin(s, k + 1), coin(s + 1, k + 1), coin(s + 1, k)
            t += [(a, b, e), (a, e, f)]
            uv += [(ua, ub, ue), (ua, ue, uf)]
    pres = np.flatnonzero(du_tronc)
    m.w = np.vstack([m.w, [m.w[pres[((v[pres] - p) ** 2).sum(1).argmin()]] for p in points]])
    m.v, m.t, m.uv = np.vstack([v, points]), np.vstack([m.t, t]), np.vstack([m.uv, uv])
    m.n = np.vstack([m.n, corps.normales(points, np.array(t) - base)[np.array(t) - base]])


# ---------- Fabriquer ----------

def allure(cuits, m):
    """Une jambe courte pour sa taille se balance plus vite, une longue moins : comme un pendule, à la racine de sa longueur. Sans cela,
    qui a le pas court se traînerait derrière les autres."""
    vif = math.sqrt(gestes.REPOS["Hips"][2] * m.fiche["taille_m"] / 1.70 / m.tetes[0][2])
    return [c | {"cadence": round(c["cadence"] * vif, 3), "vitesse": c["vitesse"] * vif} if c["vitesse"] else c for c in cuits]


def fabriquer(fiche, depot, n, planche=None):
    dossier = depot / fiche["source"]
    m = Modele(fiche, dossier)
    images, parts, pas, carre = peindre(m, m.objet("cuisson"), dossier, n)
    suivre_les_cuisses(m, parts, pendre_les_manches(m))
    ceindre(m, carre)
    o = m.objet(fiche["id"])
    visage = m.w[:, gestes.RANG["Head"]] * marche(0.06, 0.0, m.v[:, 1] - m.tetes[gestes.RANG["Head"]][1])
    corps.garder(o, visage)
    tabs = [niveau(o) | {"n": m.n}, *(accorder(niveau(corps.alleger(o, t, 0.06)), m, pas, n) for t in fiche["niveaux"][1:])]
    if planche:
        dessiner(m, images, parts, tabs, *planche)
        return
    sorties = corps.UNITY / "Corps~"
    for c, image in images.items():
        corps.ecrire_image(image, sorties / f"{fiche['id']}_{c}.{'png' if c == 'r' else 'jpg'}", 95 if c == "n" else 93)
    empreintes = {c: hashlib.sha256((sorties / f"{fiche['id']}_{c}.{'png' if c == 'r' else 'jpg'}").read_bytes()).hexdigest()[:20] for c in "cnsr"}
    corps.ecrire(corps.UNITY / "Corps" / f"{fiche['id']}.corps", fiche, m.tetes, [corps.ranger(x) for x in tabs], allure(gestes.cuire(m.tetes, corps.VERS_UNITY), m), empreintes)


# ---------- La planche ----------

FAUSSES = {"chaperon": (0.9, 0.1, 0.1), "robe": (0.1, 0.35, 0.9), "chausses": (0.1, 0.75, 0.2), "cheveux": (0.9, 0.8, 0.1), "peau": (1.0, 0.65, 0.55), "cuir": (0.35, 0.18, 0.08)}


def dessiner(m, images, parts, tabs, sortie, voulus, cap):
    """Une image de contrôle : ses étoffes en fausses couleurs et teintes comme un passant, puis une rangée par geste."""
    sys.path.insert(0, str(ICI.parent / "montagne"))
    import kit
    n = images["c"].shape[0]
    teinte = {"chaperon": (0.42, 0.045, 0.03), "robe": (0.06, 0.12, 0.25), "chausses": (0.10, 0.07, 0.045), "cheveux": (0.09, 0.04, 0.015)}
    lin, masque = corps.lineaire(images["c"]), images["r"].repeat(2, 0).repeat(2, 1)
    for k, e in enumerate(TEINTS):
        lin = lin * (1 + masque[..., k:k + 1] * (np.array(teinte[e]) / (POIL if e == "cheveux" else GRIS) - 1))
    faux = sum(p[..., None] * np.array(FAUSSES.get(e, (0.75, 0.75, 0.75))) for e, p in parts.items()) + (sum(parts.values()) <= 0)[..., None] * 0.5

    def matiere(nom, pixels, lisse=False):
        image = bpy.data.images.new(nom, n, n, alpha=False, float_buffer=True)
        image.colorspace_settings.name = "Non-Color"
        image.pixels.foreach_set(np.concatenate([pixels, np.ones((n, n, 1))], 2).astype(np.float32).ravel())
        x = bpy.data.materials.new(nom)
        x.use_nodes = True
        t = x.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = image
        fond = next(q for q in x.node_tree.nodes if q.type == "BSDF_PRINCIPLED")
        fond.inputs["Roughness"].default_value = 0.9
        x.node_tree.links.new(t.outputs["Color"], fond.inputs["Base Color"])
        return x
    vraie, fausse = matiere("vraie", lin), matiere("fausse", faux)
    gris = bpy.data.materials.new("outil")
    gris.diffuse_color = (0.3, 0.2, 0.1, 1)
    for x in list(bpy.data.objects):
        x.hide_render = True
    scene, colonnes, R = bpy.context.scene, 4, gestes.RANG

    def poser(o_ou_tab, x, y, tourne, peau, geste=None, u=0.0, charge=None):
        tab = o_ou_tab
        v, nor = tab["v"], tab["n"]
        if geste:
            tours, bassin, *_ = gestes.lire(geste)
            k = int(u * len(tours)) % len(tours)
            monde, p = gestes.poser(m.tetes, tours[k], bassin[k])
            q, coin = np.zeros_like(v), tab["t"]
            nor = sum(tab["poids"][coin, j][..., None] * np.einsum("tcij,tcj->tci", np.array(monde)[tab["os"][coin, j]], nor) for j in range(4))
            for j in range(4):
                q += tab["poids"][:, j:j + 1] * (np.einsum("nij,nj->ni", np.array(monde)[tab["os"][:, j]], v - m.tetes[tab["os"][:, j]]) + np.array(p)[tab["os"][:, j]])
            bas = min(p[R[o]][2] + (monde[R[o]] @ [0, 0, -m.tetes[R[o]][2]])[2] for o in ("LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase"))
        else:
            q, bas = v, 0
        a = math.radians(tourne)
        vue = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
        ici = corps.objet("vue", (q - [0, 0, bas]) @ vue + [x, 0, y], tab["t"])
        ici.data.uv_layers.new(name="atlas").data.foreach_set("uv", tab["uv"][tab["b"]].reshape(-1, 2).ravel())
        ici.data.polygons.foreach_set("use_smooth", np.ones(len(tab["t"]), bool))
        ici.data.normals_split_custom_set((unites(nor) @ vue).reshape(-1, 3).tolist())
        ici.data.materials.append(peau)
        for prise in m.fiche["prises"] if geste and charge else ():
            if prise["nom"] != charge:
                continue
            rang, prend = gestes.tenir(m.tetes, prise)
            F = kit.dessiner(prise["piece"], 0)
            s = np.array(F.points) @ prend[:, :3].T + prend[:, 3]
            s = (s - m.tetes[rang]) @ np.array(monde[rang]).T + p[rang]
            corps.objet("tenu", (s - [0, 0, bas]) @ vue + [x, 0, y], F.faces).data.materials.append(gris)
    for c, (tab, tourne, peau) in enumerate(((tabs[0], 0, fausse), (tabs[0], 180, fausse), (tabs[0], 0, vraie), (tabs[0], 180, vraie), (tabs[1], 25, vraie), (tabs[2], 25, vraie))):
        poser(tab, c * 1.15, 0, tourne, peau)
    for k, voulu in enumerate(voulus):
        geste, _, charge = voulu.partition(":")
        for j in range(2):
            poser(tabs[0], (k * 2 + j) % 6 * 1.15, -2.0 * (1 + (k * 2 + j) // 6), cap, vraie, geste, j * 0.25 + 0.05, charge)
    rangs = 1 + math.ceil(len(voulus) * 2 / 6)
    camera = bpy.data.objects.new("vue", bpy.data.cameras.new("vue"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 6 * 1.15
    camera.location, camera.rotation_euler = (2.5 * 1.15, -20, 0.95 - (rangs - 1)), (math.radians(90), 0, 0)
    soleil = bpy.data.objects.new("soleil", bpy.data.lights.new("soleil", "SUN"))
    soleil.data.energy, soleil.data.angle, soleil.rotation_euler = 3.0, 0.1, (math.radians(52), math.radians(8), math.radians(-38))
    for x in (camera, soleil):
        scene.collection.objects.link(x)
    scene.camera, scene.world = camera, bpy.data.worlds.new("ciel")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.62, 0.72, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.7
    scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.device = "CYCLES", 24, False, carte()
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x, scene.render.resolution_y = 1800, int(1800 * 2.0 * rangs / 6.9)
    scene.render.filepath = str(sortie)
    bpy.ops.render.render(write_still=True)


def principal():
    lecteur = argparse.ArgumentParser(description="Prépare les corps modelés ailleurs.")
    lecteur.add_argument("--depot", type=Path, required=True, help="le dossier des sources, hors git")
    lecteur.add_argument("--corps", help="un seul, par son identifiant")
    lecteur.add_argument("--planche", type=Path, help="dessine le corps, ses étoffes et ses gestes, sans rien écrire d'autre")
    lecteur.add_argument("--gestes", default="marche,debout,parler,porter:sac,panier:panier plein,assis", help="les gestes de la planche, séparés par des virgules")
    lecteur.add_argument("--cap", type=float, default=35.0, help="d'où la planche regarde les gestes, en degrés")
    a = lecteur.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    recette = json.loads((ICI / "corps.json").read_text(encoding="utf-8"))
    commun = {k: recette[k] for k in ("toile_m", "relief_du_fil_m", "prises", "peau")}
    fiches = [{**commun, "niveaux": recette["niveaux_des_modeles"], **c} for c in recette["modeles"] if a.corps in (None, c["id"])]
    if not fiches:
        raise SystemExit(f"corps inconnu : {a.corps}")
    for fiche in fiches:
        fabriquer(fiche, a.depot.resolve(), recette["texture_des_modeles"], (a.planche.resolve(), a.gestes.split(","), a.cap) if a.planche else None)


if __name__ == "__main__":
    principal()
