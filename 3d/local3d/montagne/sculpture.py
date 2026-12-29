"""Sculpter une bête : des masses rondes fondues les unes dans les autres, tendues d'une peau, puis réduites au budget d'un
niveau de détail.

Une `Sculpture` réunit des ellipsoïdes et des capsules effilées ; chaque masse se fond dans les précédentes sur quelques
centimètres et porte le nom de la partie du corps qu'elle forme. `peau` en tire un maillage fin, `reduire` l'allège dans
Blender, `corps` rend celui d'un niveau, `poser` l'habille de sa robe. Mêmes mètres et même repère que `geometrie.py`, la
tête vers -y.
"""

from __future__ import annotations

import itertools
import math

import numpy as np

import geometrie as g
from details import case


# ---------- Les masses ----------

class Sculpture:
    def __init__(self, maille: float = 0.02, fondu: float = 0.05):
        self.maille, self.fondu = maille, fondu
        self.masses: list[tuple] = []
        self.pattes: list[tuple] = []  # l'axe et les rayons de chaque patte : de loin, elle n'est plus qu'un fût à trois pans
        self.tete: tuple | None = None  # ses deux bouts et leurs rayons : de loin, un fût à quatre pans
        self.boucles: tuple[float, float] = (0.0, 0.1)  # la hauteur des boucles d'une toison sur « corps », et leur largeur
        self.sol: float | None = None  # la hauteur où une bête couchée s'écrase

    def boule(self, centre, rayons, part="corps", fondu=None, tourne=0.0, miroir=False):
        """Un ellipsoïde. `tourne` le fait basculer dans le plan de profil, l'avant vers le bas ; `miroir` en ajoute un de
        l'autre côté."""
        r = np.asarray(rayons if isinstance(rayons, (tuple, list)) else (rayons,) * 3, float)
        for s in ((1, -1) if miroir else (1,)):
            self.masses.append(("boule", np.asarray(centre, float) * (s, 1, 1), r, tourne, part, self.fondu if fondu is None else fondu))
        return self

    def os(self, a, b, ra, rb=None, part="corps", fondu=None, plat=1.0, miroir=False):
        """Une capsule de rayon `ra` en a et `rb` en b ; `plat` la resserre en largeur."""
        for s in ((1, -1) if miroir else (1,)):
            self.masses.append(("os", np.asarray(a, float) * (s, 1, 1), np.asarray(b, float) * (s, 1, 1), (ra, ra if rb is None else rb, plat), part,
                                self.fondu if fondu is None else fondu))
        return self

    def membre(self, points, rayons, part="corps", fondu=None, plat=1.0, miroir=False):
        """Une suite de capsules de point en point : un cou, une échine."""
        for (a, b), (ra, rb) in zip(zip(points, points[1:]), zip(rayons, rayons[1:])):
            self.os(a, b, ra, rb, part, fondu, plat, miroir)
        return self

    def patte(self, points, rayons, fondu=0.04, serre=0.018, coupe=2, part="patte"):
        """Une patte, de l'épaule au pied. Ses `coupe` premiers segments se fondent dans le corps, les suivants restent secs."""
        for k, ((a, b), (ra, rb)) in enumerate(zip(zip(points, points[1:]), zip(rayons, rayons[1:]))):
            self.os(a, b, ra, rb, part, fondu if k < coupe else serre)
        self.pattes.append(([np.asarray(p, float) for p in points], list(rayons)))
        return self

    def sans(self, *parts: str) -> "Sculpture":
        """La même, moins ces parties."""
        S = Sculpture(self.maille, self.fondu)
        S.masses, S.boucles, S.sol = [m for m in self.masses if m[-2] not in parts], self.boucles, self.sol
        return S

    # ---------- Mesurer ----------

    def _une(self, m, p):
        if m[0] == "boule":
            _, c, r, tourne, *_ = m
            q = p - c
            if tourne:
                co, si = math.cos(tourne), math.sin(tourne)
                q = np.stack([q[:, 0], co * q[:, 1] + si * q[:, 2], -si * q[:, 1] + co * q[:, 2]], 1)
            k0, k1 = np.linalg.norm(q / r, axis=1), np.linalg.norm(q / (r * r), axis=1)
            return np.where(k1 > 1e-9, k0 * (k0 - 1) / np.maximum(k1, 1e-9), -r.min())
        _, a, b, (ra, rb, plat), *_ = m
        e = np.array([1 / plat, 1, 1])
        q, d = (p - a) * e, (b - a) * e
        t = np.clip(q @ d / max(float(d @ d), 1e-12), 0, 1)
        return (np.linalg.norm(q - t[:, None] * d, axis=1) - (ra + (rb - ra) * t)) * (0.5 + 0.5 * plat)

    def distance(self, p):
        """La distance signée de chaque point à la peau, négative dedans."""
        p = np.asarray(p, float)
        total, laine, reste = None, None, None
        haut, large = self.boucles
        for m in self.masses:
            d, k = self._une(m, p), max(m[-1], 1e-4)
            if haut:
                if m[-2] == "corps":
                    laine = d if laine is None else np.minimum(laine, d)
                else:
                    reste = d if reste is None else np.minimum(reste, d)
            if total is None:
                total = d
                continue
            h = np.maximum(k - np.abs(total - d), 0) / k
            total = np.minimum(total, d) - h * h * h * k / 6
        if haut and laine is not None:
            ici = 1.0 if reste is None else np.clip((reste - laine) / 0.04 + 0.2, 0, 1)
            total = total - haut * _boucles(p / large) * ici
        if self.sol is not None:
            total = np.maximum(total, self.sol - p[:, 2])
        return total

    def pente(self, p, e=2e-3):
        """La direction du dehors en chaque point."""
        n = np.stack([self.distance(p + d) - self.distance(p - d) for d in np.eye(3) * e], 1)
        return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)

    def parties(self, p):
        """Le nom de la partie dont chaque point est le plus près."""
        d = np.stack([self._une(m, p) for m in self.masses], 1)
        return [self.masses[k][-2] for k in d.argmin(1)]

    def bornes(self):
        bas, haut = [], []
        for m in self.masses:
            a, b = (m[1], m[1]) if m[0] == "boule" else (m[1], m[2])
            r = (m[2].max() if m[3] else m[2]) if m[0] == "boule" else max(m[3][:2])
            bas.append(np.minimum(a, b) - r)
            haut.append(np.maximum(a, b) + r)
        marge = 2.5 * self.maille + self.boucles[0]
        return np.min(bas, 0) - marge, np.max(haut, 0) + marge

    # ---------- Tendre la peau ----------

    def peau(self):
        """Un maillage fin et fermé de la surface : (sommets, quadrilatères tournés vers le dehors). Un sommet par cube de la
        grille que la surface traverse, au milieu de ses points d'entrée ; une face par arête de grille coupée."""
        bas, haut = self.bornes()
        pas = self.maille
        n = np.ceil((haut - bas) / pas).astype(int) + 1
        axes = [bas[k] + pas * np.arange(n[k]) for k in range(3)]
        grille = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
        d = np.concatenate([self.distance(t) for t in np.array_split(grille, max(1, len(grille) // 120000))]).reshape(n)
        cubes = tuple(n - 1)
        somme, compte = np.zeros((*cubes, 3)), np.zeros(cubes)
        coins = list(itertools.product((0, 1), repeat=3))
        vue = {c: d[c[0]:c[0] + cubes[0], c[1]:c[1] + cubes[1], c[2]:c[2] + cubes[2]] for c in coins}
        for a, b in itertools.combinations(coins, 2):
            if sum(x != y for x, y in zip(a, b)) != 1:
                continue
            da, db = vue[a], vue[b]
            coupe = (da < 0) != (db < 0)
            t = np.where(coupe, da / np.where(coupe, da - db, 1), 0)
            for k in range(3):
                somme[..., k] += coupe * (a[k] + (b[k] - a[k]) * t)
            compte += coupe
        pleins = compte > 0
        rang = np.full(cubes, -1)
        rang[pleins] = np.arange(int(pleins.sum()))
        points = (somme[pleins] / compte[pleins][:, None] + np.argwhere(pleins)) * pas + bas
        faces = []
        for axe in range(3):
            u, v = (axe + 1) % 3, (axe + 2) % 3
            avant, apres = [slice(1, -1)] * 3, [slice(1, -1)] * 3
            avant[axe], apres[axe] = slice(0, -1), slice(1, None)
            da, db = d[tuple(avant)], d[tuple(apres)]
            for passe, sens in (((da < 0) & (db >= 0), 1), ((da >= 0) & (db < 0), -1)):
                i = np.argwhere(passe)
                if not len(i):
                    continue
                i[:, u] += 1
                i[:, v] += 1
                quatre = []
                for du, dv in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
                    j = i.copy()
                    j[:, u] += du
                    j[:, v] += dv
                    quatre.append(rang[j[:, 0], j[:, 1], j[:, 2]])
                f = np.stack(quatre, 1)
                faces.append(f if sens > 0 else f[:, ::-1])
        return self.coller(points, 3), np.concatenate(faces)

    def coller(self, points, fois=2, force=1.0):
        """Ramène des points sur la peau."""
        for _ in range(fois):
            points = points - self.pente(points) * (self.distance(points) * force)[:, None]
        return points


def _boucles(q):
    """Des bosses serrées et rondes, de 0 à 1 : ce qui sépare un point du plus proche germe d'un semis dans l'espace."""
    base, proche = np.floor(q), np.full(len(q), 9.0)
    melange = np.array([[127.1, 311.7, 74.7], [269.5, 183.3, 246.1], [113.5, 271.9, 124.6]])
    for c in itertools.product((-1, 0, 1), repeat=3):
        cube = base + c
        s = np.sin(cube @ melange + 0.5) * 43758.5453
        germe = cube + 0.15 + 0.7 * (s - np.floor(s))
        proche = np.minimum(proche, ((q - germe) ** 2).sum(1))
    return 1 - np.clip(np.sqrt(proche), 0, 1)


# ---------- Réduire ----------

def reduire(points, faces, cible: int):
    """La même peau en `cible` triangles : Blender replie les arêtes qui comptent le moins dans la forme."""
    import bpy
    maillage = bpy.data.meshes.new("Peau")
    maillage.from_pydata([tuple(p) for p in points], [], [tuple(int(i) for i in f) for f in faces])
    objet = bpy.data.objects.new("Peau", maillage)
    bpy.context.scene.collection.objects.link(objet)
    total = sum(len(f) - 2 for f in faces)
    if cible < total:
        m = objet.modifiers.new("Réduire", "DECIMATE")
        m.ratio, m.use_collapse_triangulate = cible / total, True
    bpy.context.view_layer.update()
    tiree = objet.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    tiree.calc_loop_triangles()
    p, f = np.array([v.co[:] for v in tiree.vertices]), [tuple(t.vertices) for t in tiree.loop_triangles]
    bpy.data.objects.remove(objet)
    bpy.data.meshes.remove(maillage)
    return p, f


_TENDUES: dict[tuple, tuple] = {}


def _volume(p, f):
    """Le volume que ferme une peau, ses faces coupées en triangles depuis leur premier coin."""
    f = np.array([(t[0], t[k], t[k + 1]) for t in f for k in range(1, len(t) - 1)])
    a, b, c = (p[f[:, k]] for k in range(3))
    return float((np.cross(a, b) * c).sum()) / 6


def _regonfler(p, f, volume):
    """Pousse une peau réduite vers le dehors jusqu'à ce qu'elle retrouve son volume : ses facettes coupent les rondeurs, et la
    bête maigrirait à chaque niveau."""
    f = np.array([list(t) for t in f])
    dehors = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    normales = np.zeros_like(p)
    for k in range(3):
        np.add.at(normales, f[:, k], dehors)
    normales /= np.maximum(np.linalg.norm(normales, axis=1, keepdims=True), 1e-9)
    aire = float(np.linalg.norm(dehors, axis=1).sum()) / 2
    q = p
    for _ in range(3):
        q = q + normales * ((volume - _volume(q, f)) / aire)
    return q


def corps(nom: str, sculpter, n: int, cibles):
    """La peau de la bête `nom` au niveau n : (sommets, triangles, partie de chaque triangle, sculpture). De loin les pattes
    et la tête n'en sont pas : `poser` les remplace par des fûts, qu'une réduction ne pointe pas."""
    entiere = n < 2
    if (nom, entiere) not in _TENDUES:
        S = sculpter()
        T = S if entiere else S.sans("patte", *(("tete", "mufle", "nez") if S.tete else ()))
        _TENDUES[nom, entiere] = (S, T, *T.peau())
    S, T, points, faces = _TENDUES[nom, entiere]
    p, f = reduire(points, faces, cibles[n])
    if n < 2:
        p = T.coller(p, 1, 0.8)
    if n:
        p = _regonfler(np.asarray(p, float), f, _volume(np.asarray(points, float), faces))
    return p, f, T.parties(np.array([p[list(t)].mean(0) for t in f])), S


# ---------- Habiller ----------

def replier(t: float) -> float:
    """Un va-et-vient de 0 à 1 : au bout d'une case la texture revient sur ses pas, sans couture."""
    t %= 2.0
    return 2.0 - t if t > 1 else t


def _plan(p, echelle, du, dv):
    """Le point d'une robe sous le point p d'une bête, avant de le replier. Les deux flancs se répondent : rien ne se coupe à
    l'échine ni au ventre."""
    x = abs(float(p[0]))
    return (float(p[1]) + 0.5 * x) / echelle[0] + du, (float(p[2]) - x) / echelle[1] + dv


def _couper(points, triangles, parts, echelle, du, dv):
    """Coupe les triangles à cheval sur le bord d'une case : la texture y revient sur ses pas, et sa pliure doit suivre une
    arête."""
    points = list(points)
    for axe in (0, 1):
        t = [_plan(p, echelle, du, dv)[axe] for p in points]
        milieux, suite, noms = {}, [], []

        def entre(i, j, bord):
            cle = (min(i, j), max(i, j), bord)
            if cle not in milieux:
                f = (bord - t[i]) / (t[j] - t[i])
                points.append(points[i] * (1 - f) + points[j] * f)
                t.append(bord)
                milieux[cle] = len(points) - 1
            return milieux[cle]
        for tri, part in zip(triangles, parts):
            bas, haut = min(t[i] for i in tri), max(t[i] for i in tri)
            bord = math.floor(bas + 1e-4) + 1
            if haut <= bord + 1e-4:
                suite.append(tri)
                noms.append(part)
                continue
            dessous = [t[i] < bord for i in tri]
            k = dessous.index(True) if sum(dessous) == 1 else dessous.index(False)
            a, b, c = tri[k], tri[(k + 1) % 3], tri[(k + 2) % 3]
            ab, ac = entre(a, b, bord), entre(a, c, bord)
            suite += [(a, ab, ac), (ab, b, c), (ab, c, ac)]
            noms += [part] * 3
        triangles, parts = suite, noms
    return points, triangles, parts


def poser(F: g.Forme, bete, n, robes: dict, echelle=(1.3, 1.3), du=0.0, dv=0.02, segments=2, bas=None, loin=None):
    """Pose une peau dans la forme. `robes` donne à chaque partie sa case et sa variation ; `None` y vaut pour toutes les
    autres. `echelle` : ce que couvre une case, en long et en haut. `segments` : ceux d'une patte vue de loin.
    `bas=(hauteur, case, variation)` : la robe des pattes sous cette hauteur ; `loin` : celle des pattes vues de loin."""
    points, triangles, parts, S = bete
    if n == 0:
        points, triangles, parts = _couper(points, triangles, parts, echelle, du, dv)
    ids = [F.sommet(p) for p in points]
    for t, part in zip(triangles, parts):
        nom, variation = robes.get(part, robes[None])[:2]
        plan = [_plan(points[i], echelle, du, dv) for i in t]
        if bas and part == "patte" and sum(points[i][2] for i in t) < 3 * bas[0]:
            (nom, variation), plan = bas[1:], [(0.3 * a, 0.3 * b) for a, b in plan]
        F.face([ids[i] for i in t], "couleurs", [case(nom, replier(a), replier(b)) for a, b in plan], variation, 0.0, True)
    if n == 2:
        if S.tete:
            fuseau(F, *S.tete, 4, *robes.get("tete", robes[None])[:2], bouts=(False, True))
        nom, variation = loin or robes.get("patte", robes[None])[:2]
        for axe, rayons in S.pattes:
            k = (len(axe) - 1) // 2
            suite = [0, k, len(axe) - 1] if segments > 1 else [0, len(axe) - 1]
            for i, j in zip(suite, suite[1:]):
                debut = len(F.faces)
                fuseau(F, [axe[i], axe[j]], [rayons[q] * (1.15 if q else 0.95) for q in (i, j)], 3, *(bas[1:] if bas and i else (nom, variation)), bouts=(False, False))
                for q in range(debut, len(F.faces) if not loin and not (bas and i) else debut):  # la tache tombe où elle tombe de près
                    F.uvs[q] = [case(nom, replier(a), replier(b)) for a, b in (_plan(F.points[k], echelle, du, dv) for k in F.faces[q])]


def fuseau(F: g.Forme, axe, rayons, cotes, nom, variation=0.5, uv=None, bouts=(False, True), usure=0.0):
    """Un tube de `couleurs` : une corne, une queue, un doigt. Sa case se lit de `uv[0]` au pied à `uv[1]` au bout."""
    axe = [np.asarray(p, float) for p in axe]
    e1, anneaux = None, []
    for k, p in enumerate(axe):
        d = g.unitaire(axe[min(k + 1, len(axe) - 1)] - axe[max(k - 1, 0)])
        if e1 is None:
            e1 = g.unitaire(np.cross(g.v3(0.013, 1, 0.017) if abs(d[1]) < 0.9 else g.v3(1, 0.013, 0.017), d))
        e1 = g.unitaire(e1 - d * float(e1 @ d))
        e2 = np.cross(d, e1)
        if rayons[k] < 1e-4:
            anneaux.append([F.sommet(p)] * cotes)
        else:
            anneaux.append([F.sommet(p + (e1 * math.cos(q) + e2 * math.sin(q)) * rayons[k]) for q in (2 * math.pi * i / cotes for i in range(cotes))])
    (u0, v0), (u1, v1) = uv or ((0.4, 0.3), (0.6, 0.7))
    for k in range(len(axe) - 1):
        a, b = (v0 + (v1 - v0) * q / (len(axe) - 1) for q in (k, k + 1))
        for i in range(cotes):
            j = (i + 1) % cotes
            c, d = (u0 + (u1 - u0) * (1 - abs(2 * q / cotes - 1)) for q in (i, i + 1))
            F.face((anneaux[k][i], anneaux[k][j], anneaux[k + 1][j], anneaux[k + 1][i]), "couleurs", (case(nom, c, a), case(nom, d, a), case(nom, d, b), case(nom, c, b)), variation, usure, True)
    for bout, anneau, r, v in ((bouts[0], anneaux[0][::-1], rayons[0], v0), (bouts[1], anneaux[-1], rayons[-1], v1)):
        if bout and r > 1e-4:
            F.face(anneau, "couleurs", [case(nom, u0 + 0.03 * math.cos(2 * math.pi * i / cotes), v + 0.03 * math.sin(2 * math.pi * i / cotes)) for i in range(cotes)], variation, usure, True)


def lame(F: g.Forme, points, nom, uv, variation=0.5, epais=0.004, usure=0.0, envers=None, deux=True):
    """Une lame mince : une oreille, une crête, une plume, une feuille. `points` en font le tour ; elle se voit des deux côtés,
    ou d'un seul si `deux` est faux. `envers` peut lui donner une autre case dessous."""
    p = np.array([np.asarray(q, float) for q in points])
    nn = g.unitaire(np.cross(p, np.roll(p, -1, 0)).sum(0))
    for sens in (1, -1) if deux else (1,):
        ids = [F.sommet(q + nn * (epais * 0.5 * sens)) for q in p]
        ordre = list(range(len(p)))[::sens]
        c = nom if sens > 0 or envers is None else envers
        F.face([ids[i] for i in ordre], "couleurs", [case(c, *uv[i]) for i in ordre], variation, usure, True)


def perle(F: g.Forme, centre, r, dehors, cotes=5, nom="charbon", variation=0.3):
    """Un œil, une narine : une perle sombre à demi enfoncée, tournée vers `dehors`."""
    c, d = np.asarray(centre, float), g.unitaire(np.asarray(dehors, float))
    e1 = g.unitaire(np.cross(d, g.v3(0.1, 0.2, 1)))
    e2 = np.cross(d, e1)
    tour = [F.sommet(c + (e1 * math.cos(t) + e2 * math.sin(t)) * r) for t in (2 * math.pi * i / cotes for i in range(cotes))]
    bout = F.sommet(c + d * r * 0.75)
    for i in range(cotes):
        F.face((tour[i], tour[(i + 1) % cotes], bout), "couleurs", (case(nom, 0.30, 0.30), case(nom, 0.33, 0.30), case(nom, 0.31, 0.33)), variation, 0.0, True)
