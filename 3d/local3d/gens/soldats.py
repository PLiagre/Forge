"""Prépare les soldats à pied de 1400 pour les batailles d'Unity.

    blender -b --factory-startup -P 3d/local3d/gens/soldats.py                                tous les soldats
    blender -b --factory-startup -P 3d/local3d/gens/soldats.py -- --corps milicien            un seul
    blender -b --factory-startup -P 3d/local3d/gens/soldats.py -- --corps milicien --gestes   ses gestes seuls, dans le fichier déjà écrit
    ... --vers <dossier>                                                                       ailleurs que dans le jeu

`soldats.json` donne la fiche de chacun ; `tenues.py` façonne son corps et ses habits, `armes.py` ce qu'il porte de dur,
`gestes_de_guerre.py` l'anime. Un soldat devient `Bataille/Corps/<id>.corps` et quatre images dans `Bataille/Corps~/`, au même
format que les habitants (`corps.py`), avec quatre niveaux de détail et trois os de plus (`Arme`, `Arme2`, `Ecu`).

Se servir d'un soldat ailleurs, sans rien lancer (un cavalier, par exemple) :

    import soldats
    h = soldats.habiller(soldats.fiche("homme_d_armes"))
    h.champ(points)          la distance de chaque point à son corps habillé, et la matière qu'on y trouve (`tenues.MATIERES`)
    h.poids(points)          quatre rangs d'os, leur part, et la matière, pour des points de ce corps
    h.pieces(niveau)         ce qu'il porte de dur, à ce niveau de détail : des `armes.Piece`, chacune avec son os
    h.tetes                  la tête de chaque os de `gestes.OS` au repos
    soldats.peau(h, 8000)    son corps en 8 000 triangles : un objet de Blender, dont `corps.sommets` lit les points
    soldats.faconner(h, [10000, 3200, 900, 260])   les noms de ses os, ses quatre niveaux de détail et la place de chaque étoffe

On regarde ce qui sort d'ici par `planches.py`, qui relit le fichier comme le jeu le lira.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
sys.dont_write_bytecode = True
import armes  # noqa: E402
import corps  # noqa: E402
import gestes  # noqa: E402
import mannequin  # noqa: E402
import tenues  # noqa: E402
from corps import VERS_UNITY  # noqa: E402
from mannequin import bruit, marche, v  # noqa: E402
from tenues import ACIER, BOIS, CHAUSSES, CHEVEUX, CORDE, CUIR, ECU, LAITON, LIVREE, MAILLES, PEAU, SECONDE, TOILE  # noqa: E402

BATAILLE = corps.UNITY.parent / "Bataille"


# ---------- Un homme habillé et armé ----------

class Homme:
    """Un soldat d'après sa fiche : son corps en étoffe et en chair (un champ), et ses pièces dures."""

    def __init__(self, fiche):
        self.fiche, self.harnois = fiche, None  # `harnois` : ce qu'un homme en plates a de plus que les autres
        if fiche.get("habit") == "harnois":
            import harnois
            self.harnois = harnois
        self.m = self.harnois.Souple(fiche) if self.harnois else tenues.Soldat(fiche)
        self.tetes = self.m.tetes()
        self.champ, self.poids = self.m.champ, self.m.poids

    def pieces(self, niveau):
        r = armes.equiper(self.fiche, niveau)
        if self.harnois:
            r += self.harnois.casque(niveau) + (self.harnois.plates(niveau) if niveau < 2 else [])
        elif self.m.fiche["ceinture"]:
            r.append(armes.ceinturon(niveau, self.m))
        return [q for q in r if q.faces]


def recette():
    return json.loads((ICI / "soldats.json").read_text(encoding="utf-8"))


def fiche(ident):
    r = recette()
    for f in r["soldats"]:
        if f["id"] == ident:
            return {**r["commun"], **f}
    raise SystemExit(f"soldat inconnu : {ident}")


def habiller(fiche_):
    return Homme(fiche_)


def os_de(homme):
    """Les os d'un soldat : ceux de tous les corps, puis ce qu'il tient."""
    return gestes.OS + armes.os_de_plus(homme.fiche)


# ---------- La peau ----------

def dense(h, pas=0.0060):
    """Le corps sans ses piqûres, à grain fin."""
    h.m.sculpte = False
    points, faces = mannequin.envelopper(h.m, pas)
    if h.harnois:
        points, faces = h.harnois.decouvrir(h, points, faces)
    h.m.sculpte = True
    return corps.objet(h.fiche["id"] + " dense", points, faces)


def alleger(o, triangles, retenir=None, force=2.5e-4):
    """Une copie réduite à ce nombre de triangles ; `retenir` : par sommet, de 0 à 1, ce qui doit garder les siens."""
    copie = o.copy()
    copie.data = o.data.copy()
    bpy.context.scene.collection.objects.link(copie)
    d = copie.modifiers.new("alleger", "DECIMATE")
    d.ratio = min(1.0, triangles / sum(len(p.vertices) - 2 for p in o.data.polygons))
    d.use_collapse_triangulate = True
    if retenir is not None:
        groupe = copie.vertex_groups.new(name="retenir")
        part = 1 - np.clip(retenir, 0, 1)
        for niveau in np.unique(np.round(part, 1)):
            groupe.add(np.nonzero(np.round(part, 1) == niveau)[0].tolist(), float(niveau), "REPLACE")
        d.vertex_group, d.vertex_group_factor = "retenir", force
    vue = bpy.context.evaluated_depsgraph_get()
    m = bpy.data.meshes.new_from_object(copie.evaluated_get(vue), preserve_all_data_layers=True, depsgraph=vue)
    copie.modifiers.clear()
    copie.data = m
    return copie


def anneau(h, partie, centre, u, w, n, loin, a_gauche=False, arbre=None):
    """n points de la surface d'une part du corps, vus de `centre` dans le plan (u, w), à `loin` mètres au plus ; `a_gauche` : sans
    passer le milieu du corps ; `arbre` : la surface se mesure sur ces triangles, et non dans le champ."""
    a = 2 * math.pi * (np.arange(n) + 0.5) / n
    d = np.outer(np.cos(a), u) + np.outer(np.sin(a), w)
    r = np.linspace(0.004, loin, 30)
    p = np.asarray(centre, float) + d[:, None] * r[None, :, None]
    fin = []
    if arbre:
        touches = [arbre.ray_cast((np.asarray(centre, float) + x * loin).tolist(), (-x).tolist(), loin)[3] for x in d]
        connus = [loin - x for x in touches if x is not None] or [0.02]
        fin = [float(np.mean(connus)) if x is None else loin - x for x in touches]
    else:
        h.m.sculpte, h.m.plein, h.m.partie = False, True, partie
        dehors = h.champ(p.reshape(-1, 3), False)[0].reshape(n, -1)
        h.m.sculpte, h.m.plein, h.m.partie = True, False, None
        if a_gauche:
            dehors = np.where(p[..., 0] < 0.002, 1.0, dehors)
        for ligne in dehors:
            dans = np.nonzero(ligne < 0)[0]
            k = dans[-1] if len(dans) else 0
            fin.append(r[k] if k + 1 == len(r) or not len(dans) else r[k] + (r[k + 1] - r[k]) * ligne[k] / (ligne[k] - ligne[k + 1]))
    # Un polygone dans un rond est plus maigre que lui : ses coins sortent d'autant.
    gonfle = (2 * math.pi / (n * math.sin(2 * math.pi / n))) ** 0.42
    q = np.asarray(centre, float) + d * np.array(fin)[:, None] * gonfle
    return np.maximum(q, (0.002, -9, 0.0)) if a_gauche else q


def tourner(h, niveau, arbres=None):
    """Le corps vu de loin : le tronc, la tête, les bras et les jambes, chacun un tube d'anneaux posés sur sa surface. Une réduction
    ordinaire mange les jambes avant les plis d'une cotte ; ici chaque membre garde ses pans jusqu'au dernier niveau. `arbres` : les
    triangles d'un homme en plates, membre par membre ; sa tête est toute dans son casque."""
    X, Y, Z = v(1, 0, 0), v(0, 1, 0), v(0, 0, 1)
    T, bas = tenues, h.m.ourlet
    de_loin = niveau == 3
    tubes = []

    def membre(partie, points, sens, n, loin, bouts, gauche=False):
        anneaux = []
        for c, s, l in zip(points, sens, np.broadcast_to(loin, len(points))):
            u = gestes.unite(np.cross(Y, s)) if abs(s[1]) < 0.9 else X
            anneaux.append(anneau(h, partie, c, u, np.cross(s, u), n, l, gauche, arbres and arbres[partie]))
            if partie == "tronc" and (perdus := int((np.linalg.norm(anneaux[-1] - np.asarray(c), axis=1) < 0.06).sum())):
                print(f"   {h.fiche['id']} : vu de loin, {perdus} points du tronc sur {n} ne trouvent pas d'étoffe à {c[2]:.3f} m")
        tubes.append((anneaux, bouts))
        if partie in ("bras", "jambes"):
            tubes.append(([a * (-1, 1, 1) for a in anneaux], bouts))
    bas = bas + 0.022  # l'ourlet ondule : plus bas, un rayon passerait sous l'étoffe et le pan rentrerait jusqu'à la jambe
    z = [bas, 1.0, 1.29, 1.395, 1.47] if de_loin else [bas, (bas + 0.93) / 2, 0.93, 1.045, 1.16, 1.25, 1.32, 1.375, 1.43, 1.475]
    if arbres:
        z = [*z[:-1], 1.505]
    membre("tronc", [(0, 0.008, k) for k in z], [Z] * len(z), 6 if de_loin else 12, 0.36, (True, True))
    if not arbres:
        if h.m.fiche["chaperon"] == "relevé":  # rien ne coiffe la capuche : elle finit en rond
            z = [1.46, 1.545, 1.655, 1.718] if de_loin else [1.46, 1.515, 1.575, 1.635, 1.685, 1.722]
        else:
            z = [1.46, 1.545, 1.66] if de_loin else [1.46, 1.51, 1.555, 1.605, 1.66]
        membre("tete", [(0, -0.004, k) for k in z], [Z] * len(z), 5 if de_loin else 8, 0.17, (False, True))
    A, F, D = T.BRAS, T.AVANT_BRAS, T.DOIGTS
    points = [T.EPAULE + A * 0.01, T.EPAULE + A * 0.14, T.COUDE, T.COUDE + F * 0.13, T.POIGNET - F * 0.012, T.POIGNET + D * 0.045, T.POIGNET + D * 0.108]
    sens = [A, A, gestes.unite(A + F), F, F, D, D]
    if de_loin:
        points, sens = [points[k] for k in (0, 2, 4, 6)], [sens[k] for k in (0, 2, 4, 6)]
    membre("bras", points, sens, 3 if de_loin else 6, 0.13, (True, True))

    def jambe(z):
        a, b = (T.HANCHE, T.GENOU) if z > T.GENOU[2] else (T.GENOU, T.CHEVILLE)
        return a + (b - a) * min(1.0, (z - a[2]) / (b[2] - a[2])) * (1, 1, 0) + (0, 0, z - a[2])
    haut = min(0.86, bas + 0.11)
    z = [haut, T.GENOU[2], 0.30, 0.050] if de_loin else [haut, 0.58 if haut > 0.66 else haut - 0.06, T.GENOU[2], 0.375, 0.245, 0.060]
    # Le bas d'une jambe entre dans son pied : il n'en prend pas le tour.
    membre("jambes", [jambe(k) for k in z], [Z] * len(z), 4 if de_loin else 6, [0.13] * (len(z) - 1) + [0.040], (False, False), True)
    y = [0.064, -0.155] if de_loin else [0.068, 0.015, -0.045, -0.110, -0.168]
    x = np.interp(y, (-0.17, 0.02), (0.119, 0.108))
    membre("jambes", [(a, b, 0.036) for a, b in zip(x, y)], [-Y] * len(y), 4 if de_loin else 5, 0.062, (True, True), True)
    p, t, dehors = [], [], []
    for anneaux, bouts in tubes:
        n, base = len(anneaux[0]), len(p)
        p += [q for a in anneaux for q in a]
        milieux = [a.mean(0) for a in anneaux]
        for i in range(len(anneaux) - 1):
            for j in range(n):
                k = (j + 1) % n
                a, b, c, d = base + i * n + j, base + i * n + k, base + (i + 1) * n + k, base + (i + 1) * n + j
                for f in ((a, b, c), (a, c, d)):
                    t.append(f)
                    dehors.append(np.mean([p[s] for s in f], 0) - (milieux[i] + milieux[i + 1]) / 2)
        for bout, i, voisin in ((bouts[0], 0, 1), (bouts[1], len(anneaux) - 1, len(anneaux) - 2)):
            if bout:
                for j in range(1, n - 1):
                    t.append((base + i * n, base + i * n + j, base + i * n + j + 1))
                    dehors.append(milieux[i] - milieux[voisin])
    p, t, dehors = np.array(p), np.array(t), np.array(dehors)
    envers = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * dehors).sum(1) < 0
    t[envers] = t[envers][:, ::-1]
    return p, t


def a_retenir(h, points):
    """Ce qu'on regarde d'abord garde ses triangles : le visage, puis les mains."""
    if h.harnois:
        return h.harnois.a_retenir(h, points)
    qui = h.champ(points, False)[1]
    p = np.asarray(points)
    visage = (qui == PEAU) & (p[:, 2] > 1.48) & (p[:, 1] < -0.02)
    mains = (qui == PEAU) & (p[:, 2] < 1.2)
    return np.where(visage, 1.0, np.where(mains, 0.45, 0.0))


def triangles_de(o):
    d = o.data
    d.calc_loop_triangles()
    t, b = (np.empty(len(d.loop_triangles) * 3, np.int64) for _ in range(2))
    d.loop_triangles.foreach_get("vertices", t)
    d.loop_triangles.foreach_get("loops", b)
    return t.reshape(-1, 3), b.reshape(-1, 3)


def lire_uv(o):
    uv = np.empty(len(o.data.loops) * 2)
    o.data.uv_layers[0].data.foreach_get("uv", uv)
    return uv.reshape(-1, 2)


def peau(h, triangles):
    """Le corps d'un homme en `triangles` triangles : un objet de Blender, collé à son champ."""
    d = dense(h)
    p = corps.sommets(d)
    fin = alleger(d, triangles, a_retenir(h, p))
    h.m.sculpte = False
    colles = mannequin.coller(h.m, corps.sommets(fin), 2)
    h.m.sculpte = True
    fin.data.vertices.foreach_set("co", colles.astype(np.float64).ravel())
    fin.data.update()
    bpy.data.objects.remove(d)
    return fin


# ---------- L'atlas ----------

def ilots_de(t, b, uv):
    """Le numéro d'îlot de chaque triangle : deux triangles se tiennent s'ils partagent une arête et ses deux places dans l'atlas."""
    parent = np.arange(len(t))

    def racine(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    vus = {}
    for k in range(len(t)):
        for i in range(3):
            j = (i + 1) % 3
            a, c = (int(t[k, i]), *np.round(uv[b[k, i]], 5)), (int(t[k, j]), *np.round(uv[b[k, j]], 5))
            cle = (a, c) if a < c else (c, a)
            if cle in vus:
                parent[racine(k)] = racine(vus[cle])
            else:
                vus[cle] = k
    return np.unique([racine(k) for k in range(len(t))], return_inverse=True)[1].ravel()


def enveloppe(p):
    """Le contour convexe d'un nuage de points à plat."""
    p = sorted(set(map(tuple, np.round(p, 6))))
    if len(p) < 3:
        return np.array(p)

    def moitie(q):
        r = []
        for x in q:
            while len(r) > 1 and (r[-1][0] - r[-2][0]) * (x[1] - r[-2][1]) - (r[-1][1] - r[-2][1]) * (x[0] - r[-2][0]) <= 0:
                r.pop()
            r.append(x)
        return r[:-1]
    return np.array(moitie(p) + moitie(p[::-1]))


def deplier(h, o):
    """Déplie la peau par projections. Chaque membre l'est pour lui : un bras projeté avec le flanc derrière lui tomberait dessus."""
    o.data.uv_layers.new(name="atlas") if not o.data.uv_layers else None
    n = len(o.data.polygons)
    os_, _, _ = h.poids(corps.sommets(o))
    premier = np.empty(n, np.int64)
    o.data.polygons.foreach_get("loop_start", premier)
    sommet = np.empty(len(o.data.loops), np.int64)
    o.data.loops.foreach_get("vertex_index", sommet)
    porte = os_[sommet[premier], 0]
    lot = np.zeros(n, np.int64)
    for k, noms in enumerate((("LeftArm", "LeftForeArm", "LeftHand"), ("RightArm", "RightForeArm", "RightHand"), ("LeftLeg", "LeftFoot", "LeftToeBase"), ("RightLeg", "RightFoot", "RightToeBase"))):
        lot[np.isin(porte, [gestes.RANG[x] for x in noms])] = k + 1
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    total = np.zeros((len(o.data.loops), 2))
    combien = np.diff(np.append(premier, len(o.data.loops)))
    for k in range(5):
        o.data.polygons.foreach_set("select", lot == k)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.context.tool_settings.mesh_select_mode = (False, False, True)
        bpy.ops.object.mode_set(mode="OBJECT")
        o.data.polygons.foreach_set("select", lot == k)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(64), island_margin=0.0, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
        bpy.ops.object.mode_set(mode="OBJECT")
        la = np.repeat(lot == k, combien)
        ici, uv = np.nonzero(la)[0], lire_uv(o)
        # Une projection remplit toujours le carré : chaque lot retrouve ses mètres, loin des autres.
        t, b = triangles_de(o)
        q = la[b[:, 0]]
        p = corps.sommets(o)
        aire = np.linalg.norm(np.cross(p[t[q, 1]] - p[t[q, 0]], p[t[q, 2]] - p[t[q, 0]]), axis=1).sum()
        d1, d2 = uv[b[q, 1]] - uv[b[q, 0]], uv[b[q, 2]] - uv[b[q, 0]]
        plate = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum()
        total[ici] = uv[ici] * math.sqrt(aire / max(plate, 1e-12)) + [20.0 * k, 0]
    return total


def doubles(uv, qui, n=512):
    """Combien de points d'un atlas de n sur n sont pris deux fois, et par quels îlots. `uv` : trois coins par triangle."""
    image, total, fautifs = np.full((n, n), -1), 0, {}
    for k, q in enumerate(uv * n):
        (x0, y0), (x1, y1) = np.maximum(np.floor(q.min(0)), 0).astype(int), np.minimum(np.ceil(q.max(0)), n).astype(int)
        d = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[1, 1] - q[0, 1]) * (q[2, 0] - q[0, 0])
        if x1 <= x0 or y1 <= y0 or abs(d) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
        x, y = gx + 0.5 - q[0, 0], gy + 0.5 - q[0, 1]
        u, v = (x * (q[2, 1] - q[0, 1]) - y * (q[2, 0] - q[0, 0])) / d, ((q[1, 0] - q[0, 0]) * y - (q[1, 1] - q[0, 1]) * x) / d
        la = (u > 1e-3) & (v > 1e-3) & (u + v < 0.999)
        deja = image[gy[la], gx[la]]
        for o in deja[deja >= 0]:
            total += 1
            cle = (int(qui[o]), int(qui[k]))
            fautifs[cle] = fautifs.get(cle, 0) + 1
        image[gy[la], gx[la]] = k
    return total, fautifs


def etaler(h, o, dures, lointain):
    """Un seul atlas : la peau dépliée, un contour par îlot de pièce dure, et la feuille du dernier niveau. Rend la place de chaque
    îlot dur (une matrice de deux lignes) et celle de la feuille lointaine ; la peau reçoit la sienne."""
    uv = deplier(h, o)  # en mètres, puis à la densité que chaque îlot mérite
    t, b = triangles_de(o)
    p = corps.sommets(o)
    aire = np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1) / 2
    qui = ilots_de(t, b, uv)
    centre = p[t].mean(1)
    nor = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-12)
    ouvert = np.mean([np.clip(h.champ(centre + nor * e, False)[0] / e, 0, 1) for e in (0.02, 0.06, 0.12)], axis=0)
    matiere = h.champ(centre, False)[1]
    voulu = np.clip(0.30 + 0.80 * ouvert, 0.32, 1.0)
    voulu = np.where((matiere == PEAU) & (centre[:, 2] > 1.46) & (centre[:, 1] < 0.0), 1.75, voulu)
    voulu = np.where((matiere == CHEVEUX) & (centre[:, 2] < 1.575) & (centre[:, 1] < 0.0), 1.5, voulu)
    voulu = np.where((matiere == PEAU) & (centre[:, 2] < 1.2), 1.1, voulu)
    voulu = np.where((matiere == CHAUSSES) & (centre[:, 2] > 0.70), voulu * 0.7, voulu)
    voulu = np.where(matiere == MAILLES, voulu * 1.25, voulu)
    n = qui.max() + 1
    poids = np.bincount(qui, aire, n)
    densite = np.bincount(qui, aire * voulu, n) / np.maximum(poids, 1e-12)
    par_coin = np.empty(len(uv), np.int64)
    par_coin[b.ravel()] = np.repeat(qui, 3)
    uv = uv * densite[par_coin][:, None]
    # Un maillage à plat ne porte que des îlots : ceux de la peau, puis un contour par îlot dur. Chacun est loin des autres : deux
    # îlots posés l'un sur l'autre passeraient pour un seul.
    plats, faces, a_qui = [], [], []
    for k in range(n):
        la = np.nonzero(qui == k)[0]
        coins_ = uv[b[la]].reshape(-1, 2)
        ronds, rang = np.unique(np.round(coins_ * 1e6).astype(np.int64), axis=0, return_inverse=True)
        t_ = rang.ravel().reshape(-1, 3)
        t_ = t_[(t_[:, 0] != t_[:, 1]) & (t_[:, 1] != t_[:, 2]) & (t_[:, 0] != t_[:, 2])]
        base = sum(len(x) for x in plats)
        plats.append(ronds / 1e6)
        faces += [tuple(int(x) + base for x in f) for f in t_]
        a_qui += [k] * len(t_)
    cles = [*dures, *lointain]
    for q, contour in enumerate([*dures.values(), *lointain.values()]):
        base = sum(len(x) for x in plats)
        plats.append(contour)
        faces.append(tuple(range(base, base + len(contour))))
        a_qui.append(n + q)
    ecarts = np.concatenate([np.full(len(x), 3.0 * k) for k, x in enumerate(plats)])
    plats = np.concatenate(plats)
    feuille = corps.objet("feuille", np.column_stack([plats[:, 0] + ecarts, plats[:, 1], np.zeros(len(plats))]), faces)
    couche = feuille.data.uv_layers.new(name="atlas")
    ordre = np.empty(len(feuille.data.loops), np.int64)
    feuille.data.loops.foreach_get("vertex_index", ordre)
    couche.data.foreach_set("uv", np.column_stack([plats[ordre, 0] + ecarts[ordre], plats[ordre, 1]]).astype(np.float32).ravel())
    bpy.ops.object.select_all(action="DESELECT")
    feuille.select_set(True)
    bpy.context.view_layer.objects.active = feuille
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", scale=True, shape_method="CONCAVE", margin_method="FRACTION", margin=0.0035)
    bpy.ops.object.mode_set(mode="OBJECT")
    fini = lire_uv(feuille)
    if len(feuille.data.polygons) != len(faces):
        raise SystemExit("l'atlas a perdu des faces")
    par_boucle = np.repeat(a_qui, [len(f) for f in faces])
    # Chaque îlot n'a fait que tourner, glisser et changer de taille : on retrouve son chemin, et tous ses coins le prennent.
    chemins = {}
    for k in range(n + len(cles)):
        la = np.nonzero(par_boucle == k)[0]
        if not len(la):
            continue
        depart, arrivee = plats[ordre[la]], fini[la]
        chemins[k] = np.linalg.lstsq(np.column_stack([depart, np.ones(len(la))]), arrivee, rcond=None)[0].T
    secours = next(iter(chemins.values()))
    neuf = np.empty_like(uv)
    for k in range(n):
        la = par_coin == k
        M = chemins.get(k, secours)
        neuf[la] = uv[la] @ M[:, :2].T + M[:, 2]
    h.empruntes = emprunter(t, b, neuf, qui)
    o.data.uv_layers[0].data.foreach_set("uv", neuf.astype(np.float32).ravel())
    bpy.data.objects.remove(feuille)
    trop, fautifs = doubles(neuf[b[~h.empruntes]], qui[~h.empruntes])
    if trop > 60:
        for (i, j), x in sorted(fautifs.items(), key=lambda q: -q[1])[:6]:
            print(f"{h.fiche['id']} : l'atlas donne {x} points deux fois, îlots {i} et {j}, vers {np.round(centre[qui == i].mean(0), 2)} et {np.round(centre[qui == j].mean(0), 2)}")
    return {cle: chemins[n + q] for q, cle in enumerate(cles)}


def emprunter(t, b, uv, qui, cote=1024, moins=6.0):
    """Un îlot de moins de `moins` points n'a pas de couleur à lui : ses triangles prennent la place d'un voisin. Change `uv`, rend ces
    triangles, que la cuisson ne peint pas."""
    d1, d2 = uv[b[:, 1]] - uv[b[:, 0]], uv[b[:, 2]] - uv[b[:, 0]]
    aire = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / 2 * cote * cote
    seuls = np.bincount(qui, aire)[qui] < moins
    par_arete = {}
    for k, f in enumerate(t):
        for i in range(3):
            par_arete.setdefault(tuple(sorted((int(f[i]), int(f[(i + 1) % 3])))), []).append(k)
    reste = [int(k) for k in np.nonzero(seuls)[0]]
    for _ in range(8):
        encore = []
        for k in reste:
            voisins = [(aire[j], j) for i in range(3) for j in par_arete[tuple(sorted((int(t[k, i]), int(t[k, (i + 1) % 3]))))] if j != k and j not in reste]
            if not voisins:
                encore.append(k)
                continue
            j = max(voisins)[1]
            for i in range(3):
                ou = np.nonzero(t[j] == t[k, i])[0]
                uv[b[k, i]] = uv[b[j, ou[0]]] if len(ou) else uv[b[j]].mean(0)
        reste = encore
    return seuls


# ---------- Les niveaux ----------

def niveau_de_peau(h, p, t, uv):
    """Les coins du corps à un niveau : place, normale, atlas, os et poids. `uv` : par triangle, celles de ses trois coins."""
    n = corps.normales(p, t)
    os_, poids, qui = h.poids(p)
    os_, poids = accorder(p, t, os_, poids)
    if h.harnois and len(t) > 1000:  # de loin, un bras n'est qu'un tube
        os_, poids = h.harnois.tendre(p, t, os_, poids, qui)
    return {"p": p[t], "n": n[t], "uv": uv, "os": os_[t], "poids": poids[t], "dans": np.zeros((len(t), 3, 4)), "matiere": np.full(len(t), -1), "piece": np.full(len(t), -1),
            "vetu": np.ones(len(t), bool), "cuit": np.ones(len(t), bool), "matiere_du_corps": qui[t[:, 0]]}


def accorder(p, t, os_, poids, fois=3):
    """Les parts d'os, adoucies de proche en proche le long du maillage : deux points voisins que leurs os écarteraient se partagent le chemin, et
    leur triangle ne se déchire pas. Un point qui bouge déjà comme ses voisins garde les siennes."""
    n = len(p)
    w = np.zeros((n, len(gestes.OS)))
    np.put_along_axis(w, os_, poids, 1)
    a = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    a = np.unique(np.sort(a, 1), axis=0)
    a = np.concatenate([a, a[:, ::-1]])
    tient = 1 / np.maximum(np.linalg.norm(p[a[:, 0]] - p[a[:, 1]], axis=1), 0.004)
    total = np.bincount(a[:, 0], tient, n)
    for _ in range(fois):
        ecart = np.abs(w[a[:, 0]] - w[a[:, 1]]).sum(1) / 2 * np.minimum(1, 0.025 * tient)
        pire = np.zeros(n)
        np.maximum.at(pire, a[:, 0], ecart)
        moyen = np.zeros_like(w)
        np.add.at(moyen, a[:, 0], w[a[:, 1]] * tient[:, None])
        cede = (0.7 * marche(0.10, 0.45, pire))[:, None]
        w = w * (1 - cede) + cede * moyen / np.maximum(total, 1e-9)[:, None]
    ordre = np.argsort(-w, 1)[:, :4]
    part = np.take_along_axis(w, ordre, 1)
    return ordre, part / part.sum(1, keepdims=True)


def deplie(h, o):
    """Un niveau tiré de la peau dépliée : il garde l'atlas du premier."""
    t, b = triangles_de(o)
    c = niveau_de_peau(h, corps.sommets(o), t, lire_uv(o)[b])
    if len(h.empruntes) == len(t):
        c["cuit"] = ~h.empruntes
    return c


def niveau_dur(h, pieces, places, noms_d_os):
    """Les coins des pièces dures."""
    lots = []
    for rang, q in enumerate(pieces):
        c = armes.coins(q)
        n = len(c["p"])
        uv = c["uv"].copy()
        for cle in set(c["ilots"]):
            la = np.array([i == cle for i in c["ilots"]])
            ecu = c["matiere"][la] == ECU
            if ecu.all():
                continue
            M = places[(q.nom, cle)]
            uv[la] = uv[la] @ M[:, :2].T + M[:, 2]
        os_, poids = np.zeros((n, 3, 4), np.int64), np.zeros((n, 3, 4))
        os_[..., 0], poids[..., 0] = noms_d_os.index(q.os), 1.0
        souples = [k for k, x in enumerate(q.poids) if x is not None]
        if souples:
            for k in souples:
                ou = np.nonzero(c["sommet"] == k)
                for i, (nom, part) in enumerate(q.poids[k]):
                    os_[ou[0], ou[1], i], poids[ou[0], ou[1], i] = noms_d_os.index(nom), part
        lots.append({"p": c["p"], "n": c["n"], "uv": uv, "os": os_, "poids": poids, "dans": c["dans"], "matiere": c["matiere"], "piece": np.full(n, rang),
                     "vetu": np.full(n, getattr(q, "habille", False)), "cuit": np.ones(n, bool), "matiere_du_corps": np.full(n, -1)})
    return lots


def joindre(lots):
    """Un seul lot de triangles, sans ceux qui n'ont pas de surface."""
    c = {k: np.concatenate([x[k] for x in lots]) for k in lots[0]}
    p = np.round(c["p"], 5)
    plein = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) > 1e-9
    return {k: x[plein] for k, x in c.items()}


def ranger(c):
    """Un niveau tel que le jeu le lit : des sommets sans doublon, leurs triangles dans le sens d'Unity, une tangente par sommet."""
    cles = np.column_stack([np.round(c["p"].reshape(-1, 3) * 1e5), np.round(c["n"].reshape(-1, 3) * 250), np.round(c["uv"].reshape(-1, 2) * 16384), c["os"].reshape(-1, 4), np.round(c["poids"].reshape(-1, 4) * 255)]).astype(np.int64)
    _, premier, rang = np.unique(cles, axis=0, return_index=True, return_inverse=True)
    t = rang.ravel().reshape(-1, 3)
    p, nor, uv = c["p"].reshape(-1, 3)[premier], c["n"].reshape(-1, 3)[premier], c["uv"].reshape(-1, 2)[premier]
    e1, e2 = p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]
    d1, d2 = uv[t[:, 1]] - uv[t[:, 0]], uv[t[:, 2]] - uv[t[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    signe = np.where(det < 0, -1.0, 1.0)[:, None]
    tx, ty = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * signe, (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * signe
    T, B = np.zeros_like(p), np.zeros_like(p)
    for k in range(3):
        np.add.at(T, t[:, k], tx)
        np.add.at(B, t[:, k], ty)
    T -= nor * (T * nor).sum(1, keepdims=True)
    longueur = np.linalg.norm(T, axis=1, keepdims=True)
    secours = np.cross(nor, np.where(np.abs(nor[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]]))
    T = np.where(longueur > 1e-10, T / np.maximum(longueur, 1e-12), secours / np.maximum(np.linalg.norm(secours, axis=1, keepdims=True), 1e-9))
    main = np.where((np.cross(nor, T) * B).sum(1) < 0, -1.0, 1.0)
    poids = np.floor(c["poids"].reshape(-1, 4)[premier] * 255 + 0.5).astype(np.int64)
    poids[:, 0] += 255 - poids.sum(1)
    return {"v": p @ VERS_UNITY.T, "n": nor @ VERS_UNITY.T, "t": np.column_stack([T @ VERS_UNITY.T, -main]), "uv": uv, "os": c["os"].reshape(-1, 4)[premier], "poids": poids,
            "triangles": t[:, ::-1], "tangente": T, "main": main, "rang": t}


# ---------- Les images ----------

POIL = (0.085, 0.050, 0.028)
AISSELLE = tenues.EPAULE + v(0.012, 0.0, -0.130)
ACIER_NU, ROUILLE, BOUE = v(0.335, 0.330, 0.325), v(0.115, 0.054, 0.027), v(0.105, 0.077, 0.050)


def ombre_large(tab, noms_d_os):
    """Ce que chaque coin voit du ciel, à moins d'un empan : le casque ombre le visage, le bord d'un chapel la nuque."""
    corps_ = np.array([o in gestes.OS for o in noms_d_os])[tab["os"][:, 0, 0]]
    p = tab["p"][corps_]
    arbre = BVHTree.FromPolygons(p.reshape(-1, 3).tolist(), np.arange(len(p) * 3).reshape(-1, 3).tolist(), epsilon=0.0)
    cles = np.column_stack([np.round(tab["p"].reshape(-1, 3) * 1e4), np.round(tab["n"].reshape(-1, 3) * 20)]).astype(np.int64)
    _, premier, rang = np.unique(cles, axis=0, return_index=True, return_inverse=True)
    points, normales = tab["p"].reshape(-1, 3)[premier], tab["n"].reshape(-1, 3)[premier]
    tirage = np.random.default_rng(5)
    rayons = tirage.normal(size=(40, 3))
    rayons /= np.linalg.norm(rayons, axis=1, keepdims=True)
    PORTEE, vu = 0.22, np.ones(len(points))
    sien = np.repeat(corps_, 3)[premier]
    for k, (a, n) in enumerate(zip(points, normales)):
        if not sien[k]:
            continue
        depart, somme, total = (a + n * 0.004).tolist(), 0.0, 0.0
        for r in rayons:
            d = n + r * 0.98
            l = math.sqrt(float(d @ d))
            touche = arbre.ray_cast(depart, (d / l).tolist(), PORTEE)
            total += 1
            somme += 1 if touche[3] is None else (touche[3] / PORTEE) ** 0.8
        vu[k] = somme / total
    return np.clip(vu, 0, 1)[rang.ravel()].reshape(-1, 3)


def peindre(h, pieces, tab, rng, n, large):
    """Les quatre images : ce que le corps et ses pièces sont en chaque point de l'atlas du premier niveau. `large` : ce que chaque coin
    voit du ciel."""
    hors = (tab["uv"][:, :, 0].max(1) < 1.5) & tab["cuit"]  # la face de l'écu n'est pas dans l'atlas
    qui, (ou, normale, tangente, dans, ciel) = corps.lever(n, np.where(hors[:, None, None], tab["uv"], -9.0), tab["p"], tab["n"] @ VERS_UNITY.T, rng["t"][rng["rang"]], tab["dans"], large[..., None])
    la = qui >= 0
    dur = np.zeros_like(la)
    dur[la] = tab["piece"][qui[la]] >= 0
    N = normale[la] / np.maximum(np.linalg.norm(normale[la], axis=1, keepdims=True), 1e-9)
    total = la.sum()
    couleur, rugosite, metal, masque = np.zeros((total, 3), np.float32), np.zeros(total, np.float32), np.zeros(total, np.float32), np.zeros((total, 3), np.float32)
    hauteur, dehors, ombre = np.zeros(total, np.float32), N.copy(), np.ones(total, np.float32)
    mou = ~dur[la]
    matiere = np.zeros(total, np.int64)
    # Le corps : son champ, piqûres comprises.
    p = coller(h.m, ou[la][mou])
    nor = gradient(h.m, p)
    _, fil = corps.tisser(p, nor, h.fiche["toile_m"])
    relief_du_fil, _ = corps.tisser(p, nor, h.fiche["toile_m"])
    matiere[mou] = h.champ(p)[1]
    fin = np.ones(len(p), np.float32)
    for e, w in ((0.004, 0.34), (0.012, 0.30), (0.030, 0.20)):
        fin -= w * np.clip(1 - h.champ(p + nor * e)[0] / e, 0, 1)
    # Au fond d'un pli, un point peut se coller à l'étoffe d'en face : là où les deux normales se fâchent, celle du maillage l'emporte.
    d_accord = marche(0.15, 0.60, ((nor @ VERS_UNITY.T) * N[mou]).sum(1))
    nor = nor * d_accord[:, None] + (N[mou] @ VERS_UNITY) * (1 - d_accord)[:, None]
    nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
    fin = fin * d_accord + np.maximum(fin, 0.62) * (1 - d_accord)
    dehors[mou], ombre[mou] = nor @ VERS_UNITY.T, np.clip(fin, 0.06, 1)
    ombre *= 0.25 + 0.75 * ciel[la][:, 0]
    # Le creux de l'aisselle ne se cuit pas noir : un bras qui se lève l'étale au jour.
    aisselle = np.exp(-(np.linalg.norm(np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]]) - AISSELLE, axis=1) / 0.085) ** 3)
    ombre[mou] = np.maximum(ombre[mou], 0.66 * aisselle)
    c, r, m, k, e = peindre_le_mou(h, p, nor, matiere[mou], ombre[mou], fil)
    couleur[mou], rugosite[mou], metal[mou], masque[mou], hauteur[mou] = c, r, m, k, e
    drap = np.isin(matiere[mou], (LIVREE, SECONDE, CHAUSSES, TOILE))
    hauteur[mou] += np.where(drap, relief_du_fil * h.fiche["relief_du_fil_m"], 0)
    # Les pièces dures.
    matiere[~mou] = tab["matiere"][qui[la][~mou]]
    relief_grave, creuse, laquelle = np.zeros(int((~mou).sum()), np.float32), np.zeros(int((~mou).sum()), np.float32), tab["piece"][qui[la][~mou]]
    for i, piece in enumerate(pieces):
        ici = laquelle == i
        if piece.graver and ici.any():
            q = dans[la][~mou][ici, :3].astype(np.float32)
            relief_grave[ici], creuse[ici] = piece.graver(q)
            if getattr(piece, "dorer", None):
                matiere[np.flatnonzero(~mou)[np.flatnonzero(ici)[piece.dorer(q)]]] = LAITON
    ombre[~mou] *= 1 - 0.7 * creuse
    c, r, m, k, e = peindre_le_dur(h, dans[la][~mou], matiere[~mou], ombre[~mou])
    couleur[~mou], rugosite[~mou], metal[~mou], masque[~mou], hauteur[~mou] = c, r, m, k, e + relief_grave

    def poser(valeurs):
        image = np.zeros((n, n, valeurs.shape[1] if valeurs.ndim > 1 else 1), np.float32)
        image[la] = valeurs if valeurs.ndim > 1 else valeurs[:, None]
        return image
    # La normale, dans le repère que le jeu refait à chaque point.
    T = tangente[la][:, :3]
    T = T - N * (T * N).sum(1, keepdims=True)
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    B = np.cross(N, T) * np.sign(tangente[la][:, 3:])
    relief = np.stack([(dehors * T).sum(1), (dehors * B).sum(1), np.maximum((dehors * N).sum(1), 0.08)], 1)
    # Ce qui n'est qu'une hauteur (fil, mailles, coups de marteau) y ajoute sa pente ; un point y fait tant de mètres, îlot par îlot.
    par_point = echelle(tab, n)[qui[la]]
    gy, gx = np.gradient(corps.combler(poser(hauteur), la)[..., 0])
    relief[:, 0] -= np.clip(gx[la] / par_point, -1.6, 1.6) * relief[:, 2]
    relief[:, 1] -= np.clip(gy[la] / par_point, -1.6, 1.6) * relief[:, 2]
    relief /= np.linalg.norm(relief, axis=1, keepdims=True)
    images = {"c": corps.combler(poser(couleur), la), "n": corps.combler(poser(relief), la) * 0.5 + 0.5, "s": corps.combler(poser(np.stack([np.clip(rugosite, 0.05, 1), ombre, np.zeros_like(ombre)], 1)), la),
              "r": corps.combler(poser(np.column_stack([masque, metal])), la)}
    print(f"{h.fiche['id']} : atlas couvert à {la.mean():.0%} ; un point fait {np.median(par_point) * 1000:.2f} mm ; " + ", ".join(f"{nom} {(matiere == k).mean():.0%}" for k, nom in enumerate(tenues.MATIERES) if (matiere == k).any()))
    return images


def echelle(tab, n):
    """Ce que mesure un point de l'atlas, en mètres, dans chaque triangle."""
    p, uv = tab["p"], tab["uv"] * n
    aire = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    plate = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0])
    return np.sqrt(aire / np.maximum(plate, 1e-9)).clip(2e-4, 0.02).astype(np.float32)


def gradient(m, p, e=0.0011):
    g = np.stack([m.champ(p + v(*(e if i == k else 0 for i in range(3))))[0] - m.champ(p - v(*(e if i == k else 0 for i in range(3))))[0] for k in range(3)], 1)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


def coller(m, p, fois=2, e=0.0015):
    """Ramène des points proches sur la surface piquée."""
    p = np.asarray(p, np.float32).copy()
    for _ in range(fois):
        d = m.champ(p)[0]
        g = np.stack([m.champ(p + v(*(e if i == k else 0 for i in range(3))))[0] - d for k in range(3)], 1)
        p -= g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9) * np.clip(d, -0.012, 0.012)[:, None] * 0.9
    return p


def melanger(c, autre, part):
    return c * (1 - part[:, None]) + np.asarray(autre, np.float32) * part[:, None]


def acier(q, ombre, vif, graine=0.0):
    """Un acier de guerre : bosselé au marteau, terni, rayé, piqué de rouille dans ses creux. `vif` : l'arête usée, plus claire."""
    p = q + graine
    terni, fin = 0.5 + 0.5 * bruit(p, 9, 1), bruit(p, 55, 2)
    coule = 0.5 + 0.5 * bruit(p, (30, 30, 7), 3)  # la pluie et la graisse y descendent
    c = np.broadcast_to(ACIER_NU, (len(q), 3)) * (0.70 + 0.30 * terni + 0.14 * coule + 0.09 * fin)[:, None]
    rouille = np.clip(marche(0.42, 0.95, 0.50 * bruit(p, 17, 3) + 0.45 * bruit(p, 48, 0) + 0.80 * (1 - ombre)) - 0.6 * vif, 0, 1) * 0.70
    piques = marche(0.55, 0.80, bruit(p, 150, 1)) * marche(0.0, 0.6, bruit(p, 12, 2)) * 0.6
    rouille = np.maximum(rouille, piques)
    c = melanger(c, ROUILLE * 1.2, rouille) * (0.40 + 0.60 * ombre)[:, None]
    raye = np.clip(np.abs(bruit(p @ RAYURES, (210, 14, 14), 1)) - 0.60, 0, 1) * 2.2 + np.clip(np.abs(bruit(p @ RAYURES.T, (12, 240, 12), 2)) - 0.64, 0, 1) * 2.0
    c = melanger(c, ACIER_NU * 1.6, np.clip(0.65 * np.clip(vif, 0, 1) + 0.30 * raye, 0, 0.8))
    r = 0.43 + 0.08 * bruit(p, 13, 0) + 0.05 * fin + 0.30 * rouille - 0.11 * vif - 0.05 * coule + 0.05 * raye
    m = 1.0 - 0.75 * rouille
    marteau = 0.00040 * bruit(p, 30, 3) + 0.00024 * bruit(p, 58, 1) + 0.000035 * bruit(p, 420, 2) - 0.00006 * raye - 0.00012 * piques
    return c.astype(np.float32), np.clip(r, 0.28, 0.85), m, marteau


RAYURES = np.array([[0.80, 0.42, -0.43], [-0.55, 0.80, -0.24], [0.24, 0.43, 0.87]], np.float32)


def bois_(q, ombre, vif, teinte=(0.235, 0.140, 0.070)):
    """Un bois vieux et gras : son fil suit le troisième axe."""
    fil = bruit(q, (120, 120, 5), 1) * 0.6 + bruit(q, (260, 260, 11), 2) * 0.4
    veine = 0.5 + 0.5 * np.sin((q[:, 0] * 160 + 7 * bruit(q, (22, 22, 2.2), 3)))
    c = np.broadcast_to(v(*teinte), (len(q), 3)) * (0.80 + 0.30 * fil + 0.16 * veine + 0.16 * bruit(q, (9, 9, 4), 0))[:, None]
    c = c * (0.40 + 0.60 * ombre)[:, None]
    fente = np.clip(np.abs(fil) - 0.62, 0, 1) * 2.4
    c = c * (1 - 0.55 * fente)[:, None]
    c = melanger(c, v(0.36, 0.24, 0.14), np.clip(vif, 0, 1) * 0.5)
    return c.astype(np.float32), 0.66 + 0.08 * fil, np.zeros(len(q)), 0.00022 * fil - 0.0004 * fente


def cuir_(q, ombre, vif=0.0, teinte=(0.072, 0.040, 0.022)):
    """Un cuir gras, craquelé, blanchi là où il frotte."""
    grain = bruit(q, 130, 1) * 0.5 + bruit(q, 260, 2) * 0.5
    use = np.clip(marche(0.15, 0.75, 0.6 * bruit(q, 20, 0) + 0.5 * bruit(q, 55, 3) + 0.45 * (ombre - 0.55)) + vif * 0.7, 0, 1)
    c = np.broadcast_to(v(*teinte), (len(q), 3)) * (0.86 + 0.24 * bruit(q, 12, 3) + 0.10 * grain)[:, None]
    c = melanger(c, v(0.175, 0.105, 0.060), use * 0.45) * (0.42 + 0.58 * ombre)[:, None]
    return c.astype(np.float32), 0.58 + 0.12 * use + 0.06 * grain, np.zeros(len(q)), 0.00012 * grain


def peindre_le_mou(h, p, nor, qui, ombre, fil):
    """La couleur, la rugosité, le métal, le masque des étoffes et la petite hauteur de points du corps."""
    q, _ = h.m.au_repere(p)
    s = np.column_stack([np.abs(q[:, 0]), q[:, 1], q[:, 2]])
    c = tenues.Points(q)
    n = len(q)
    z = q[:, 2]
    couleur, rug, metal, masque, haut = np.zeros((n, 3), np.float32), np.full(n, 0.92, np.float32), np.zeros(n, np.float32), np.zeros((n, 3), np.float32), np.zeros(n, np.float32)
    # Les étoffes : un gris moyen, sa trame, son usure ; la crasse et la boue n'y prennent pas la teinte.
    drap = np.isin(qui, (LIVREE, SECONDE, CHAUSSES, TOILE))
    use = 1 + 0.13 * bruit(q, 6, 1) + 0.09 * bruit(q, 21, 2) + 0.05 * bruit(q, 70, 3)
    creux = h.m.creux(c, qui)
    gris = 0.222 * use * fil ** 1.4 * (0.50 + 0.50 * ombre) * (1 - 0.50 * creux)
    rape = marche(0.35, 0.85, 0.6 * bruit(q, 15, 3) + 0.5 * bruit(q, 44, 0) + 0.8 * (ombre - 0.75))  # l'étoffe s'éclaircit où elle frotte
    gris = gris * (1 + 0.32 * rape)
    crasse = np.clip(0.55 * marche(0.25, 0.9, bruit(q, 8, 0) * 0.7 + bruit(q, 27, 1) * 0.5) + 0.35 * creux + 0.35 * (1 - ombre), 0, 1) * h.fiche.get("crasse", 0.6)
    eclats = bruit(q, 19, 1) * 0.6 + bruit(q, 60, 2) * 0.4
    boue = marche(0.62, 0.06, z + 0.20 * eclats) * 0.9 + np.where(np.isin(qui, (LIVREE, SECONDE)), marche(0.16, 0.0, z - h.m.ourlet + 0.09 * eclats) * 0.45, 0) + 0.5 * marche(0.58, 0.72, bruit(q, 48, 3)) * marche(1.35, 0.5, z)
    boue = np.clip(boue, 0, 0.92) * h.fiche.get("boue", 0.8)
    sale = np.clip(0.45 * crasse + boue, 0, 0.95)
    etoffe = np.repeat(gris[:, None], 3, 1)
    lin = etoffe * v(1.80, 1.55, 1.15) * 1.0
    base = np.where((qui == TOILE)[:, None], lin, etoffe)
    teinte_de_boue = np.broadcast_to(BOUE, (n, 3)) * (0.75 + 0.45 * bruit(q, 26, 0) * 0.5 + 0.35 * ombre)[:, None]
    base = melanger(base, 0, crasse * 0.22)
    base = base * (1 - boue[:, None]) + teinte_de_boue * boue[:, None]
    couleur = np.where(drap[:, None], base, couleur)
    for k, m in enumerate((LIVREE, SECONDE, CHAUSSES)):
        masque[:, k] = np.where(qui == m, 1 - boue - 0.18 * crasse * (1 - boue), 0)
    # Le cuir, le laiton, l'acier, les mailles.
    la = qui == CUIR
    if la.any():
        a, r, m, e = cuir_(q[la], ombre[la])
        b = boue[la]
        couleur[la], rug[la], haut[la] = a * (1 - b[:, None]) + teinte_de_boue[la] * b[:, None], r + 0.25 * b, e
    la = qui == LAITON
    if la.any():
        couleur[la] = v(0.52, 0.36, 0.13) * (0.60 + 0.40 * ombre[la] + 0.15 * bruit(q[la], 60, 1))[:, None]
        rug[la], metal[la] = 0.42, 1.0
    la = qui == ACIER
    if la.any():
        a, r, m, e = acier(q[la], ombre[la], h.m.vif(c, qui)[la])
        couleur[la], rug[la], metal[la], haut[la] = a, r, m, e
    la = qui == MAILLES
    if la.any():
        a, r, m, e = mailles(h.m.plan_des_mailles(c)[la], q[la], ombre[la])
        couleur[la], rug[la], metal[la], haut[la] = a, r, m, e
    la = qui == PEAU
    if la.any():
        a, r, e = chair(h, q[la], s[la], ombre[la])
        couleur[la], rug[la], haut[la] = a, r, e
    la = qui == CHEVEUX
    if la.any():
        t = q[la]
        meche = 1 + 0.42 * np.sin(np.arctan2(t[:, 0], -t[:, 1]) * 74 + 15 * bruit(t, 14, 1)) * 0.6 + 0.35 * bruit(t, (170, 170, 30), 2)
        poil = v(*h.fiche.get("poil", POIL)) * (np.clip(meche, 0.45, 1.9) * (0.45 + 0.55 * ombre[la]))[:, None]
        mince = marche(0.0050, 0.0002, h.m.visage(tenues.Points(t)) + 0.0016 * bruit(t, 210, 1)) * (t[:, 2] < 1.585) * (t[:, 1] < 0.0)
        couleur[la] = melanger(poil, chair(h, t, s[la], ombre[la])[0], 0.80 * mince)
        rug[la], haut[la] = 0.62, 0.0005 * bruit(t, (240, 240, 40), 0) * (1 - mince)
    return couleur, np.clip(rug + 0.05 * bruit(q, 30, 2), 0.05, 1), metal, masque, haut


def mailles(plan, q, ombre):
    """Des anneaux rivés, un rang sur deux tourné : le plan des mailles donne deux longueurs, le tour et la chute."""
    PAS, RANG = 0.0105, 0.0078
    x, y = plan[:, 0] / PAS, plan[:, 1] / RANG
    rang = np.floor(y)
    x = x + 0.5 * (rang % 2)
    u, w = (x - np.floor(x) - 0.5) * PAS, (y - rang - 0.5) * RANG
    # Chaque point voit l'anneau de son rang et celui d'au-dessous, qui le chevauche.
    plus = np.full(len(q), -1.0, np.float32)
    for dx, dy, penche in ((0.0, 0.0, 1), (0.5, 1.0, -1), (-0.5, 1.0, -1), (0.5, -1.0, -1), (-0.5, -1.0, -1)):
        a, b = u - dx * PAS, w - dy * RANG
        r = np.hypot(a / 0.98, b / 0.92)
        fil = 1 - ((r - 0.0045) / 0.00125) ** 2
        plus = np.maximum(plus, np.where(fil > 0, np.sqrt(np.maximum(fil, 0)) * 0.8 + 0.35 * penche * a / 0.0045 * (1 if dy == 0 else 1), -1))
    plein = plus > -0.9
    h_ = np.where(plein, plus, -0.9)
    c = np.broadcast_to(v(0.40, 0.395, 0.39), (len(q), 3)) * (0.60 + 0.34 * np.clip(h_, -1, 1) + 0.16 * bruit(q, 11, 2))[:, None]
    c = np.where(plein[:, None], c, v(0.030, 0.025, 0.021))
    rouille = marche(0.40, 0.95, 0.6 * bruit(q, 9, 3) + 0.4 * bruit(q, 32, 1) + 0.5 * (1 - ombre)) * 0.55
    c = melanger(c, ROUILLE, rouille * plein) * (0.40 + 0.60 * ombre)[:, None]
    return c.astype(np.float32), np.where(plein, 0.44 + 0.2 * rouille, 0.8), np.where(plein, 0.95 - 0.6 * rouille, 0.25), 0.00085 * h_


def chair(h, q, s, ombre):
    """Une peau tannée : le sang aux joues et au nez, l'œil sous sa paupière, la bouche, la barbe naissante, la crasse."""
    f, z, y = h.fiche, q[:, 2], q[:, 1]

    def tache(centre, rayons, dur=2):
        return np.exp(-np.linalg.norm((s - v(*centre)) / v(*rayons), axis=1) ** dur)
    rouge = tache((0.043, -0.078, 1.574), (0.024, 0.05, 0.018)) * 0.7 + tache((0, -0.115, 1.579), (0.014, 0.02, 0.015)) * 0.75 + np.where(z < 1.2, 0.35 + 0.3 * marche(0.2, 0.8, bruit(q, 60, 1)), 0)
    c = np.broadcast_to(v(0.430, 0.255, 0.168), (len(q), 3)) * np.stack([1 + 0.10 * rouge, 1 - 0.24 * rouge, 1 - 0.28 * rouge], 1) * (1 + 0.09 * bruit(q, 38, 3) + 0.07 * bruit(q, 120, 1) + 0.05 * bruit(q, 9, 0))[:, None]
    # Le hâle s'arrête sous le casque ; la crasse va dans les plis.
    c = c * (0.40 + 0.60 * ombre)[:, None]
    devant = (y < -0.066) & (np.abs(z - 1.601) < 0.022)
    oeil = np.linalg.norm((s[:, [0, 2]] - v(0.0305, 1.6010)) / v(0.0128, 0.0056), axis=1)
    blanc = np.where(devant, marche(1.04, 0.84, oeil), 0)
    iris = np.where(devant, marche(1.12, 0.88, np.linalg.norm((s[:, [0, 2]] - v(0.0302, 1.6012)) / v(0.0056, 0.0056), axis=1)), 0) * blanc
    cils = np.where(devant, np.exp(-((oeil - 1.08) / 0.17) ** 2) * (0.35 + 0.65 * (z > 1.600)), 0)
    cerne = np.where(devant, np.exp(-((oeil - 1.75) / 0.6) ** 2) * (z < 1.600), 0)
    sourcil = np.exp(-((z - 1.6215 + 0.10 * np.abs(s[:, 0] - 0.030)) / 0.0048) ** 2) * marche(0.009, 0.015, s[:, 0]) * marche(0.058, 0.046, s[:, 0]) * (y < -0.05) * (0.75 + 0.35 * bruit(q, (260, 60, 90), 2))
    levres = np.exp(-np.linalg.norm((s[:, [0, 2]] - v(0, 1.5455)) / v(0.0215, 0.0060), axis=1) ** 4) * (y < -0.07)
    c = melanger(c, v(0.270, 0.095, 0.068), 0.45 * levres)
    c = melanger(c, v(0.190, 0.105, 0.080), 0.35 * cerne)
    naissante = marche(1.585, 1.545, z + 0.004 * bruit(q, 80, 2)) * (y < 0.01) * (z > 1.46) * (1 - levres)
    c = melanger(c, v(*f.get("poil", POIL)) * 1.3, naissante * (0.30 + 0.16 * bruit(q, 330, 1)))
    c = melanger(c, v(0.42, 0.38, 0.33), blanc)
    c = melanger(c, v(0.040, 0.030, 0.020), iris)
    c = melanger(c, v(0.020, 0.014, 0.010), np.clip(0.85 * cils, 0, 1))
    c = melanger(c, v(*f.get("poil", POIL)) * 0.8, np.clip(sourcil, 0, 1) * 0.85)
    ongle = marche(0.35, 0.9, bruit(q, 34, 2) * 0.5 + 0.7 * (1 - ombre)) * 0.5 * h.fiche.get("crasse", 0.6)
    c = melanger(c, v(0.085, 0.060, 0.042), ongle * (1 - blanc))
    r = np.where(blanc > 0.5, 0.25, 0.56 + 0.06 * bruit(q, 60, 1))
    rides = np.exp(-((np.abs(z - 1.633) % 0.0085 - 0.0042) / 0.0014) ** 2) * (np.abs(z - 1.636) < 0.014) * (y < -0.05)
    return c.astype(np.float32), r, 0.00022 * bruit(q, 170, 2) * (1 - blanc) - 0.0005 * rides


def peindre_le_dur(h, dans, qui, ombre):
    """La même chose pour les pièces dures ; `dans` : la place dans la matière, puis ce que l'arête a de vif."""
    q, vif = dans[:, :3].astype(np.float32), dans[:, 3].astype(np.float32)
    n = len(q)
    couleur, rug, metal, masque, haut = np.zeros((n, 3), np.float32), np.full(n, 0.7, np.float32), np.zeros(n, np.float32), np.zeros((n, 3), np.float32), np.zeros(n, np.float32)
    fil_vif = marche(0.45, 1.0, vif)
    for matiere, peintre in ((ACIER, lambda k: acier(q[k], ombre[k], fil_vif[k], 0.37)), (BOIS, lambda k: bois_(q[k], ombre[k], fil_vif[k])), (CUIR, lambda k: cuir_(q[k], ombre[k], fil_vif[k]))):
        la = qui == matiere
        if la.any():
            couleur[la], rug[la], metal[la], haut[la] = peintre(la)
    la = qui == LAITON
    if la.any():
        couleur[la], rug[la], metal[la] = v(0.52, 0.36, 0.13) * (0.75 + 0.25 * ombre[la] + 0.12 * bruit(q[la], 60, 1))[:, None], 0.40, 1.0
    la = qui == TOILE  # la plume d'une flèche : ses barbes, plus sombres d'une plume à l'autre
    if la.any():
        barbes = np.sin(q[la, 2] * 1900 + q[la, 0] * 900) * 0.5 + 0.5
        couleur[la] = v(0.47, 0.44, 0.38) * (0.78 + 0.22 * barbes + 0.30 * bruit(q[la], 34, 1))[:, None] * (0.45 + 0.55 * ombre[la])[:, None]
        rug[la], haut[la] = 0.80, 0.0002 * barbes
    la = qui == CORDE
    if la.any():
        torsade = np.sin((q[la, 2] * 900 + np.arctan2(q[la, 1], q[la, 0]) * 2))
        couleur[la], rug[la], haut[la] = v(0.33, 0.265, 0.165) * (0.85 + 0.15 * torsade)[:, None], 0.85, 0.0003 * torsade
    for k, matiere in enumerate((LIVREE, SECONDE, CHAUSSES)):
        la = qui == matiere
        if la.any():
            couleur[la] = 0.214 * (1 + 0.12 * bruit(q[la], 14, 1) + 0.08 * bruit(q[la], 50, 2))[:, None] * (0.6 + 0.4 * ombre[la])[:, None]
            rug[la], masque[la, k] = 0.9, 1.0
    return couleur, rug, metal, masque, haut


# ---------- Les deux derniers niveaux : leur feuille à eux ----------

LOINTAIN = 0.18                       # la densité de la feuille lointaine : un homme y fait cent trente points de haut
CADRE = (-0.62, -0.08, 0.62, 1.84)    # ce qu'elle montre de lui, en mètres


def feuille_lointaine():
    """Deux contours, le devant et le dos : une vue droite de l'homme, étalée à part."""
    a, b, c, d = CADRE
    f = np.array([(a, b), (c, b), (c, d), (a, d)]) * LOINTAIN
    return {("lointain", "devant"): f, ("lointain", "dos"): f}


def projeter(p, places):
    """La place d'un corps lointain dans sa feuille : chaque triangle prend la vue qu'il regarde."""
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    devant = n[:, 1] <= 0
    uv = np.empty((len(p), 3, 2))
    for cle, la in ((("lointain", "devant"), devant), (("lointain", "dos"), ~devant)):
        M = places[cle]
        uv[la] = (p[la][..., [0, 2]] * LOINTAIN) @ M[:, :2].T + M[:, 2]
    return uv


def peindre_au_loin(images, tab, places, n):
    """Remplit la feuille lointaine de ce que le premier niveau montre de face, puis de dos ; hors de l'homme, de ce qui en est le plus
    près : une réduction n'y mêle jamais l'îlot voisin."""
    chair_ = tab["vetu"]
    p, uv = tab["p"][chair_], tab["uv"][chair_]
    arbre = BVHTree.FromPolygons(p.reshape(-1, 3).tolist(), np.arange(len(p) * 3).reshape(-1, 3).tolist(), epsilon=0.0)
    floues = {k: flou(i, 5) for k, i in images.items()}
    images = {k: i.copy() for k, i in images.items()}
    Y, X = np.mgrid[0:n, 0:n]
    for cle, sens in (("devant", 1.0), ("dos", -1.0)):
        M = places[("lointain", cle)]
        ou = np.linalg.solve(M[:, :2], np.stack([(X.ravel() + 0.5) / n, (Y.ravel() + 0.5) / n]) - M[:, 2:]).T / LOINTAIN
        la = np.nonzero((ou[:, 0] > CADRE[0]) & (ou[:, 0] < CADRE[2]) & (ou[:, 1] > CADRE[1]) & (ou[:, 1] < CADRE[3]))[0]
        if not len(la):
            raise SystemExit("la feuille lointaine est vide")
        d = []
        for x, z in ou[la]:
            touche = arbre.ray_cast((float(x), -sens, float(z)), (0.0, sens, 0.0), 2.0)
            if touche[2] is None:
                touche = arbre.find_nearest((float(x), 0.0, float(z)))
            d.append(barycentre(np.array(touche[0]), p[touche[2]]) @ uv[touche[2]])
        d = np.clip(np.array(d) * n, 0, n - 1).astype(int)
        for c in images:
            images[c][Y.ravel()[la], X.ravel()[la]] = floues[c][d[:, 1], d[:, 0]] if c != "n" else (0.5, 0.5, 1.0)
    return images


def flou(image, fois):
    for _ in range(fois):
        image = (image + np.roll(image, 1, 0) + np.roll(image, -1, 0) + np.roll(image, 1, 1) + np.roll(image, -1, 1)) / 5
    return image


def barycentre(q, t):
    a, b, c = t
    v0, v1, v2 = b - a, c - a, q - a
    d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
    d = d00 * d11 - d01 * d01
    if abs(d) < 1e-18:
        return np.array([1.0, 0, 0])
    x, y = (d11 * d20 - d01 * d21) / d, (d00 * d21 - d01 * d20) / d
    return np.clip([1 - x - y, x, y], 0, 1)


# ---------- Tout ensemble ----------

def rentrer(lots):
    """Une pièce grossie pour se voir de loin garde la feuille du premier niveau : ce qui en déborderait s'y resserre."""
    def bornes(q, cle):
        tous = [u for u, i, m in zip(q.uv, q.ilots, q.matieres) if i == cle and m != ECU]
        return (np.concatenate(tous).min(0), np.concatenate(tous).max(0)) if tous else None
    siennes = {(q.nom, cle): bornes(q, cle) for q in lots[0] for cle in set(q.ilots)}
    for q in (q for lot in lots[1:] for q in lot):
        for cle in set(q.ilots):
            ici, la = bornes(q, cle), siennes.get((q.nom, cle))
            if ici is None or la is None or (ici[0] >= la[0] - 1e-6).all() and (ici[1] <= la[1] + 1e-6).all():
                continue
            serre = np.minimum(1, (la[1] - la[0]) / np.maximum(ici[1] - ici[0], 1e-9))
            demi, milieu = (ici[1] - ici[0]) * serre / 2, (ici[0] + ici[1]) / 2
            pose = np.clip(milieu, la[0] + demi, np.maximum(la[0] + demi, la[1] - demi))
            q.uv = [pose + (u - milieu) * serre if i == cle and m != ECU else u for u, i, m in zip(q.uv, q.ilots, q.matieres)]


def faconner(h, voulus):
    """Les quatre niveaux d'un soldat, dans un seul atlas : ce que `ranger` attend, niveau par niveau."""
    noms = os_de(h)
    pieces = [h.pieces(k) for k in range(4)]
    durs = [sum(sum(len(f) - 2 for f in q.faces) for q in lot) for lot in pieces]
    print(f"{h.fiche['id']} : pièces dures : {durs} triangles")
    rentrer(pieces)
    fin = peau(h, max(400, voulus[0] - durs[0]))
    contours = {}
    for q in pieces[0]:
        for cle in dict.fromkeys(q.ilots):
            la = [u for u, i, m in zip(q.uv, q.ilots, q.matieres) if i == cle and m != ECU]
            if la:
                contours.setdefault((q.nom, cle), enveloppe(np.concatenate(la)) * q.densite)
    for lot in pieces:
        for q in lot:
            q.uv = [u if m == ECU else u * q.densite for u, m in zip(q.uv, q.matieres)]
    places = etaler(h, fin, contours, feuille_lointaine())
    entier = lambda k, q: joindre([q, *niveau_dur(h, pieces[k], places, noms)])
    niveaux = [entier(0, deplie(h, fin)), entier(1, deplie(h, alleger(fin, max(200, voulus[1] - durs[1]))))]
    arbres = h.harnois.arbres(niveaux[0], noms) if h.harnois else None
    for k in (2, 3):
        p, t = tourner(h, k, arbres)
        niveaux.append(entier(k, niveau_de_peau(h, p, t, projeter(p[t], places))))
    return noms, niveaux, places


def fabriquer(f, n, dossier):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    t0 = time.time()
    h = habiller(f)
    noms, niveaux, places = faconner(h, f["niveaux"])
    ranges = [ranger(c) for c in niveaux]
    print(f"{f['id']} : façonné en {time.time() - t0:.0f} s")
    images = peindre(h, h.pieces(0), niveaux[0], ranges[0], n, ombre_large(niveaux[0], noms))
    images = peindre_au_loin(images, niveaux[0], places, n)
    ident, sorties = f["id"], dossier / "Corps~"
    corps.ecrire_image(corps.ecran(images["c"]), sorties / f"{ident}_c.jpg")
    corps.ecrire_image(images["n"], sorties / f"{ident}_n.jpg", 95)
    corps.ecrire_image(images["s"], sorties / f"{ident}_s.jpg")
    corps.ecrire_image(images["r"], sorties / f"{ident}_r.png")
    print(f"{ident} : peint à {time.time() - t0:.0f} s")
    ecrire(dossier, h, noms, ranges)
    print(f"{ident} : fini en {time.time() - t0:.0f} s")


def empreintes(dossier, ident):
    return {c: hashlib.sha256((dossier / "Corps~" / f"{ident}_{c}.{'png' if c == 'r' else 'jpg'}").read_bytes()).hexdigest()[:20] for c in "cnsr"}


def en_chair(h, n):
    """Les points d'un niveau déjà rangé qui sont du corps, dans le repère de Blender, leurs os et leurs parts. Un bord de casque n'en est
    pas : il s'enfonce dans l'herbe, il ne porte personne."""
    v = n["v"] @ VERS_UNITY
    la = np.asarray(n["os"])[:, 0] < len(gestes.OS)
    if not h.harnois:  # un homme en plates porte sur ses tôles
        la &= np.abs(h.champ(v, False)[0]) < 0.012
    return v[la], np.asarray(n["os"])[la].astype(int), np.asarray(n["poids"])[la] / 255


def ecrire(dossier, h, noms, ranges):
    import gestes_de_guerre
    cuits = gestes_de_guerre.cuire(h.fiche, h.tetes, VERS_UNITY, en_chair(h, ranges[1]))
    gestes_de_guerre.ecrire(dossier / "Corps" / f"{h.fiche['id']}.corps", h.fiche, h.tetes, ranges, cuits, empreintes(dossier, h.fiche["id"]), noms)


def recuire(f, dossier):
    """Ses gestes seuls : le corps et les images restent ce qu'ils étaient."""
    import gestes_de_guerre
    import planches
    chemin, h = dossier / "Corps" / f"{f['id']}.corps", habiller(f)
    niveaux = planches.relire_niveaux(chemin)
    gestes_de_guerre.ecrire(chemin, f, h.tetes, niveaux, gestes_de_guerre.cuire(f, h.tetes, VERS_UNITY, en_chair(h, niveaux[1])), empreintes(dossier, f["id"]), os_de(h))


def principal():
    lecteur = argparse.ArgumentParser(description="Prépare les soldats à pied pour les batailles.")
    lecteur.add_argument("--corps", help="un seul, ou plusieurs séparés par des virgules")
    lecteur.add_argument("--gestes", action="store_true", help="recuit les gestes dans le fichier déjà écrit, sans refaire le corps")
    lecteur.add_argument("--vers", type=Path, default=BATAILLE, help="le dossier qui reçoit Corps/ et Corps~/")
    lecteur.add_argument("--image", type=int, help="le côté des images, pour un essai rapide")
    a = lecteur.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    r, dossier = recette(), a.vers.resolve()
    voulus = a.corps.split(",") if a.corps else [f["id"] for f in r["soldats"]]
    for ident in voulus:
        f = fiche(ident)
        if a.gestes:
            recuire(f, dossier)
        else:
            fabriquer(f, a.image or r["texture"], dossier)


if __name__ == "__main__":
    principal()
