"""La place : ce qu'un assaut trouve devant lui, et par où l'on y va.

Pur et déterministe, comme `sim/bataille.py`. `dresser` fait d'une `Entree`, la photographie que
`sim/siege.py` prend au monde, une `Place` : des pans de mur entre deux sommets, des portes, et des voies
(les rues, le couloir au pied du mur dedans, l'anneau dehors). Une ville sans site dessiné prend un tracé
simple, déduit de ses habitants (`tracer_une_ville`). Une ville sans murs a la même forme : ses pans sont
ouverts.

Repère de la ville, en mètres : x vers l'est, y vers le nord, (0, 0) sur sa place. Les quatre opérations et
`math.sqrt` suffisent à tout, sauf au tracé d'une ville sans site, qui s'arrondit au décimètre.
"""
from dataclasses import dataclass
import functools
import heapq
import math
import random
from typing import NamedTuple

from sim.site1400 import site_de

# Où une troupe se tient : devant les murs, derrière eux, ou dessus.
LIEUX = DEHORS, DEDANS, MUR = ("dehors", "dedans", "mur")
GENRES = RUE, COULOIR, COEUR, MONTEE = ("rue", "couloir", "coeur", "montee")
# Ce qu'un assaut a abîmé avant ce jour, ou abîme : un pan percé, une porte brisée.
PAN, PORTE = "pan", "porte"

_MOITIE = 0.5
_DECIMALES = 1
_DEUX_POINTS = 2
_TROIS_POINTS = 3
# Une rue finit sur une autre quand son bout est à moins de tant de mètres de son bord.
_COLLE_M = 3.0
# Deux croisements plus proches que cela n'en font qu'un.
_MEME_NOEUD_M = 3.0
# Le couloir court à tant de mètres derrière le mur, l'anneau à tant de mètres devant.
COULOIR_M, ANNEAU_M = 6.0, 36.0
_LARGEUR_DU_COULOIR_M = 5.0
# Le pied du mur, dehors, et le seuil d'une porte.
PIED_M, _SEUIL_M = 2.5, 10.0
# Une rue qui finit à moins de tant de mètres du mur rejoint le couloir.
_RUE_AU_MUR_M = 48.0
# Un sommet du contour et une porte plus proches que cela sont le même point.
_MEME_SOMMET_M = 3.0
# On lit la pente devant un mur sur tant de mètres ; au-delà de cette pente, on n'y dresse pas d'échelle.
_GLACIS_M = 40.0
_PENTE_ABORDABLE = 0.35
# L'écart d'un sommet à son point de l'anneau ou du couloir, au plus, en fois la distance voulue.
_ANGLE_AU_PLUS = 2.5

# Le tracé d'une ville sans site : ses habitants par hectare dans les murs, un pan entre deux tours, ses rues.
HABITANTS_PAR_HA = 450.0
_M2_PAR_HA = 10000.0
_PAN_M = 90.0
_SOMMETS_AU_MOINS = 8
_IRREGULIER = 0.07
_PORTES_PAR_HABITANTS = (0, 0, 2500, 9000, 30000)
_LARGEUR_D_UNE_RUE_M, _LARGEUR_D_UNE_RUELLE_M = 6.0, 4.4
_COURBE_D_UNE_RUE = 0.08
_COTE_DE_LA_PLACE = 0.12
_DEMI_PLACE_AU_PLUS_M = 32.0
_DEMI_PLACE_AU_MOINS_M = 14.0
_ANNEAUX_DE_RUES = (0.5, 0.78)
_RAYON_D_UN_SECOND_ANNEAU_M = 260.0
# Les maisons d'une ville sans site : elles bordent ses rues.
_FACADE_M, _PROFONDEUR_M, _RETRAIT_M, _JEU_M, _MITOYEN_M = 7.5, 10.0, 0.8, 0.6, 1.0
_ETAGES_AU_PLUS = 2
_MAISONS_AU_PLUS = 700


@dataclass(frozen=True)
class Entree:
    """Une ville le jour de l'assaut. `contour` : les sommets de son enceinte, ou la limite de ses maisons quand elle
    n'est pas murée. `nom` : nul d'une ville que rien ne dessine, dont le monde ne sait que la cellule. `ferme` : faux
    quand le rocher du château ferme le contour. `tours` : une tour à chaque sommet.
    `portes` : `((x, y, nom, avec une tour), …)`. `chateau` : l'étape de la forteresse d'une ville
    dessinée, 0 tant qu'elle ne se ferme pas."""

    cell_id: int
    nom: str | None
    dessinee: bool
    habitants: int
    muree: bool
    contour: tuple
    ferme: bool
    tours: bool
    portes: tuple
    chateau: int = 0


@dataclass(frozen=True, slots=True)
class Pan:
    """Un pan de mur entre deux sommets. `tours` : combien le flanquent, de 0 à 2. `pente` : ce qu'on monte par mètre
    sur le glacis. `abordable` : faux au-dessus d'un escarpement."""

    rang: int
    a: tuple
    b: tuple
    longueur: float
    nx: float
    ny: float
    milieu: tuple
    pied: tuple
    couloir: int
    tours: int
    portes: tuple
    pente: float
    abordable: bool


@dataclass(frozen=True, slots=True)
class PorteDeVille:
    """Une porte. `pans` : ceux qui la touchent. `chateau` : celle de la forteresse, prise depuis la ville."""

    rang: int
    x: float
    y: float
    nom: str
    tour: bool
    chateau: bool
    nx: float
    ny: float
    seuil: tuple
    noeud: int
    pans: tuple


class Voie:
    """Une voie entre deux nœuds : sa ligne brisée, ses longueurs cumulées, sa largeur."""

    __slots__ = ("rang", "genre", "points", "cumul", "longueur", "largeur", "i", "j")

    def __init__(self, rang, genre, points, largeur, i, j):
        self.rang, self.genre, self.points, self.largeur, self.i, self.j = rang, genre, tuple(points), largeur, i, j
        cumul = [0.0]
        for a, b in zip(self.points, self.points[1:]):
            cumul.append(cumul[-1] + _distance(a, b))
        self.cumul, self.longueur = tuple(cumul), cumul[-1]

    def abscisse(self, x, y) -> tuple:
        """`(carré de l'écart, chemin depuis i)` du point de la voie le plus proche."""
        return _projeter(self.points, self.cumul, x, y)

    def point(self, s) -> tuple:
        """Le point de la voie à `s` mètres de son nœud i."""
        return _point_de(self.points, self.cumul, s)

    def troncon(self, de, vers) -> list:
        """Les points de la voie de l'abscisse `de` à l'abscisse `vers`, la première omise."""
        if de <= vers:
            entre = [p for p, s in zip(self.points, self.cumul) if de < s < vers]
        else:
            entre = [p for p, s in zip(reversed(self.points), reversed(self.cumul)) if vers < s < de]
        return [*entre, self.point(vers)]


def _net(point) -> list:
    return [round(valeur, _DECIMALES) for valeur in point]


def _distance(a, b) -> float:
    return math.sqrt((a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]))


def _projeter(points, cumul, x, y) -> tuple:
    meilleur, abscisse = math.inf, 0.0
    for k in range(len(points) - 1):
        (ax, ay), (bx, by) = points[k], points[k + 1]
        dx, dy = bx - ax, by - ay
        carre = dx * dx + dy * dy
        t = ((x - ax) * dx + (y - ay) * dy) / carre if carre else 0.0
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        ex, ey = x - ax - t * dx, y - ay - t * dy
        ecart = ex * ex + ey * ey
        if ecart < meilleur:
            meilleur, abscisse = ecart, cumul[k] + t * (cumul[k + 1] - cumul[k])
    return meilleur, abscisse


def _point_de(points, cumul, s) -> tuple:
    if s <= 0:
        return points[0]
    for k in range(1, len(points)):
        if s <= cumul[k]:
            longueur = cumul[k] - cumul[k - 1]
            t = (s - cumul[k - 1]) / longueur if longueur else 0.0
            (ax, ay), (bx, by) = points[k - 1], points[k]
            return ax + (bx - ax) * t, ay + (by - ay) * t
    return points[-1]


def se_coupent(a, b, c, d) -> bool:
    """Vrai si les segments ab et cd se croisent, un bout posé sur l'autre compris."""
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    produit = rx * sy - ry * sx
    if not produit:
        return False
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / produit
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / produit
    return 0 <= t <= 1 and 0 <= u <= 1


def aire_signee(contour) -> float:
    """Positive quand le contour tourne dans le sens inverse des aiguilles d'une montre."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(contour, (*contour[1:], contour[0]))) * _MOITIE


def contient(contour, x, y) -> bool:
    dedans = False
    for (ax, ay), (bx, by) in zip(contour, (*contour[1:], contour[0])):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            dedans = not dedans
    return dedans


# --- La place -------------------------------------------------------------------------

# Aucune voie fermée.
_TOUTES = frozenset()
# Les places dressées et les emprises lues qu'on garde sous la main.
_PLACES_GARDEES, _SITES_GARDES = 64, 8


class Place:
    """Une ville prête pour l'assaut : à lire, jamais à écrire. Les arbres des plus courts chemins s'y gardent.

    `cloture` : le contour fermé, rocher compris, que nul ne traverse hors d'un passage. `anneau` : les points
    par où l'on tourne autour. `coeur` : le nœud du milieu de la place. `refuge` : celui où les défenseurs se
    replient, la cour du château, sinon la place. `maisons` : le milieu de chaque lot d'une ville dessinée.
    """

    __slots__ = (
        "entree", "cloture", "anneau", "pans", "portes", "noeuds", "voies", "coeur", "refuge", "demi_place", "maisons",
        "rayon", "longueur_des_murs", "rang_du_noeud", "voisins", "se_voient", "_arbres", "_cotes", "porte_du_chateau",
        "voie_du_chateau", "voies_du_chateau", "_seuil_du_chateau",
    )

    def __init__(self, entree, cloture, anneau, pans, portes, noeuds, voies, coeur, refuge, demi_place, maisons):
        self.entree, self.cloture, self.anneau, self.pans, self.portes = entree, cloture, anneau, pans, portes
        self.noeuds, self.voies, self.coeur, self.refuge = noeuds, voies, coeur, refuge
        self.demi_place, self.maisons = demi_place, maisons
        self.rayon = max(math.sqrt(x * x + y * y) for x, y in cloture)
        self.longueur_des_murs = sum(p.longueur for p in pans) if entree.muree else 0.0
        self.rang_du_noeud = {point: rang for rang, point in enumerate(noeuds)}
        self.voisins = [[] for _ in noeuds]
        for voie in voies:
            self.voisins[voie.i].append((voie.j, voie.longueur, voie.rang))
            self.voisins[voie.j].append((voie.i, voie.longueur, voie.rang))
        # Deux voies se voient quand elles partagent un nœud : c'est là qu'on se bat et qu'on tire dans une rue. La place
        # est à découvert : d'un de ses bouts on voit tout ce qui touche l'autre.
        proches = [{rang for _n, _l, rang in voisins} for voisins in self.voisins]
        au_coeur = {n for v in voies if v.genre == COEUR for n in (v.i, v.j)}
        autour = set().union(*(proches[n] for n in au_coeur))
        for n in au_coeur:
            proches[n] = autour
        self.se_voient = tuple(frozenset(proches[v.i] | proches[v.j] | {v.rang}) for v in voies)
        self._arbres = {}
        self._cotes = tuple((a, b, min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1]))
                            for a, b in zip(cloture, (*cloture[1:], cloture[0])))
        # La voie que barre la porte du château, et cette porte.
        self.porte_du_chateau = next((p for p in portes if p.chateau), None)
        self.voie_du_chateau = None if self.porte_du_chateau is None else next(
            v.rang for v in voies if v.genre == MONTEE and refuge in (v.i, v.j) and self.porte_du_chateau.noeud in (v.i, v.j))
        self.voies_du_chateau = self._derriere_la_porte()
        self._seuil_du_chateau = None if self.voie_du_chateau is None else (
            self.voies[self.voie_du_chateau].abscisse(self.porte_du_chateau.x, self.porte_du_chateau.y)[1])

    # --- Dedans ---

    def _derriere_la_porte(self) -> frozenset:
        """Les voies de la cour du château, où l'on n'arrive que par sa porte."""
        if self.voie_du_chateau is None:
            return _TOUTES
        distances = self.arbre(self.refuge, frozenset((self.voie_du_chateau,)))[0]
        return frozenset(v.rang for v in self.voies if distances[v.i] < math.inf)

    def au_chateau(self, voie, x, y) -> bool:
        """Vrai si ce point d'une voie est derrière la porte du château."""
        if voie == self.voie_du_chateau and voie is not None:
            chemin, seuil = self.voies[voie], self._seuil_du_chateau
            s = chemin.abscisse(x, y)[1]
            return s >= seuil if chemin.j == self.refuge else s <= seuil
        return voie in self.voies_du_chateau

    def arbre(self, noeud, sans=_TOUTES) -> tuple:
        """`(distances, suivants)` vers ce nœud : de chaque nœud, le chemin qui reste et la voie à prendre.
        `sans` : les voies qu'on ne prend pas."""
        garde = self._arbres.get((noeud, sans))
        if garde is None:
            distances, suivants = [math.inf] * len(self.noeuds), [None] * len(self.noeuds)
            distances[noeud], file = 0.0, [(0.0, noeud)]
            while file:
                cout, n = heapq.heappop(file)
                if cout > distances[n]:
                    continue
                for autre, longueur, voie in self.voisins[n]:
                    if cout + longueur < distances[autre] and voie not in sans:
                        distances[autre], suivants[autre] = cout + longueur, voie
                        heapq.heappush(file, (cout + longueur, autre))
            garde = self._arbres[noeud, sans] = (distances, suivants)
        return garde

    def voie_proche(self, x, y) -> tuple:
        """`(écart en mètres, voie, abscisse)` de la voie la plus proche d'un point dedans."""
        meilleur = None
        for voie in self.voies:
            carre, s = voie.abscisse(x, y)
            if meilleur is None or carre < meilleur[0]:
                meilleur = (carre, voie, s)
        carre, voie, s = meilleur
        return math.sqrt(carre), voie, s

    def distance_dedans(self, voie, s, noeud, sans=_TOUTES) -> float:
        """Le chemin par les rues de l'abscisse `s` d'une voie à un nœud."""
        distances = self.arbre(noeud, sans)[0]
        return min(s + distances[voie.i], voie.longueur - s + distances[voie.j])

    def route_dedans(self, voie, s, noeud, fin=None, sans=_TOUTES) -> list | None:
        """Les étapes `(x, y, rang de la voie)` de l'abscisse `s` d'une voie à un nœud, puis, si `fin` est donnée,
        à l'abscisse `fin[1]` de la voie `fin[0]`, dont ce nœud est un bout. None si rien n'y mène."""
        distances = self.arbre(noeud, sans)[0]
        if min(distances[voie.i], distances[voie.j]) == math.inf:
            return None
        vers_i = s + distances[voie.i] <= voie.longueur - s + distances[voie.j]
        return self._d_un_bout(voie, s, voie.i if vers_i else voie.j, noeud, fin, sans)

    def _d_un_bout(self, voie, s, n, noeud, fin, sans) -> list:
        """La route qui quitte une voie par son bout `n`, le plus court chemin de là au nœud, puis `fin` (`route_dedans`)."""
        suivants = self.arbre(noeud, sans)[1]
        etapes = [(x, y, voie.rang) for x, y in voie.troncon(s, 0.0 if n == voie.i else voie.longueur)]
        while n != noeud:
            suivante = self.voies[suivants[n]]
            avant = suivante.i == n
            etapes += [(x, y, suivante.rang)
                       for x, y in suivante.troncon(0.0 if avant else suivante.longueur, suivante.longueur if avant else 0.0)]
            n = suivante.j if avant else suivante.i
        if fin is not None:
            derniere, bout = fin
            etapes += [(x, y, derniere.rang) for x, y in derniere.troncon(0.0 if derniere.i == noeud else derniere.longueur, bout)]
        return etapes

    def route_vers(self, voie, s, vers, bout, sans=_TOUTES) -> list | None:
        """Les étapes, par les rues, de l'abscisse `s` d'une voie à l'abscisse `bout` d'une autre, ou de la même."""
        if voie is vers:
            return [(x, y, voie.rang) for x, y in voie.troncon(s, bout)]
        par_i = self.distance_dedans(voie, s, vers.i, sans) + bout
        par_j = self.distance_dedans(voie, s, vers.j, sans) + vers.longueur - bout
        return self.route_dedans(voie, s, vers.i if par_i <= par_j else vers.j, (vers, bout), sans)

    def demi_tour(self, voie, s, noeud, vers, bout, sans) -> list | None:
        """Les étapes de l'abscisse `s` d'une voie à l'abscisse `bout` d'une autre, ou de la même, quand on quitte la
        première par ce bout-là sans la reprendre : on revient à elle par l'autre. None si rien n'y mène."""
        sans = sans | {voie.rang}
        choix = [(self.arbre(n, sans)[0][noeud] + reste, n) for n, reste in ((vers.i, bout), (vers.j, vers.longueur - bout))
                 if vers is not voie or n != noeud]
        longueur, arrivee = min(choix)
        return None if longueur == math.inf else self._d_un_bout(voie, s, noeud, arrivee, (vers, bout), sans)

    # --- Dehors ---

    def barre(self, a, b) -> bool:
        """Vrai si la ville est entre deux points de dehors."""
        ouest, est, sud, nord = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        for c, d, c_ouest, c_est, c_sud, c_nord in self._cotes:
            if c_est < ouest or c_ouest > est or c_nord < sud or c_sud > nord:
                continue
            if se_coupent(a, b, c, d):
                return True
        return False

    def route_dehors(self, a, b) -> list:
        """Les étapes `(x, y)` de `a` à `b` sans entrer dans la ville : tout droit, sinon par l'anneau dans le sens
        le plus court."""
        if not self.barre(a, b):
            return [b]
        anneau, n = self.anneau, len(self.anneau)
        depart, arrivee = self._sur_l_anneau(a), self._sur_l_anneau(b)
        choix = []
        for sens in (1, -1):
            etapes, i, total = [anneau[depart]], depart, _distance(a, anneau[depart])
            while i != arrivee:
                suivant = (i + sens) % n
                total += _distance(anneau[i], anneau[suivant])
                etapes.append(anneau[suivant])
                i = suivant
            # Les premiers et les derniers détours de l'anneau se coupent court.
            while len(etapes) > 1 and not self.barre(a, etapes[1]):
                del etapes[0]
            while len(etapes) > 1 and not self.barre(etapes[-_DEUX_POINTS], b):
                del etapes[-1]
            choix.append((total + _distance(anneau[arrivee], b), -sens, [*etapes, b]))
        return min(choix)[-1]

    def _sur_l_anneau(self, point) -> int:
        """Le point de l'anneau le plus proche qu'on voit de celui-ci, ou le plus proche de tous."""
        proches = sorted((_distance(point, p), i) for i, p in enumerate(self.anneau))
        return next((i for _ecart, i in proches if not self.barre(point, self.anneau[i])), proches[0][1])

    def en_document(self, degats, maisons) -> dict:
        """La place telle qu'elle se sert. `maisons` : les lots debout d'une ville dessinée, sinon les maisons du tracé."""
        entree = self.entree
        return {
            "nom": entree.nom, "dessinee": entree.dessinee, "muree": entree.muree, "habitants": entree.habitants,
            "contour": [_net(p) for p in self.cloture],
            "pans": [{"pan": p.rang, "a": _net(p.a), "b": _net(p.b), "tours": p.tours, "abordable": p.abordable} for p in self.pans],
            "portes": [{"porte": p.rang, "x_m": _net((p.x,))[0], "y_m": _net((p.y,))[0], "nom": p.nom, "tour": p.tour,
                        "chateau": p.chateau, "face": [round(p.nx, _TROIS_POINTS), round(p.ny, _TROIS_POINTS)]} for p in self.portes],
            "voies": [{"voie": v.rang, "genre": v.genre, "largeur_m": v.largeur, "points": [_net(p) for p in v.points]} for v in self.voies],
            "coeur": _net(self.noeuds[self.coeur]), "refuge": _net(self.noeuds[self.refuge]),
            "maisons": list(maisons if entree.dessinee else _maisons_gardees(entree)),
            "degats": [[genre, rang, reste] for genre, rang, reste in degats],
        }

    def pan_proche(self, x, y) -> tuple:
        """`(écart en mètres, pan)` du pan le plus proche d'un point."""
        meilleur = min((_projeter((p.a, p.b), (0.0, p.longueur), x, y)[0], p.rang) for p in self.pans)
        return math.sqrt(meilleur[0]), self.pans[meilleur[1]]


# --- Dresser une place ----------------------------------------------------------------

class _Reseau:
    """Les nœuds et les voies en train de se poser."""

    def __init__(self):
        self.noeuds, self.voies = [], []

    def noeud(self, x, y, colle=0.0) -> int:
        """Le nœud à ce point ; à moins de `colle` mètres d'un autre, c'est lui."""
        for rang, (nx, ny) in enumerate(self.noeuds):
            if (nx - x) * (nx - x) + (ny - y) * (ny - y) <= colle * colle:
                return rang
        self.noeuds.append((x, y))
        return len(self.noeuds) - 1

    def voie(self, genre, points, largeur, i, j):
        """Une voie de i à j ; ses bouts se posent sur ses nœuds."""
        if i == j:
            return
        points = [self.noeuds[i], *points[1:-1], self.noeuds[j]]
        self.voies.append(Voie(len(self.voies), genre, points, largeur, i, j))


def _croisement(a, b, c, d) -> float | None:
    """Où le segment cd coupe ab, en part de ab ; None s'ils ne se coupent pas."""
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    produit = rx * sy - ry * sx
    if not produit:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / produit
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / produit
    return t if 0 <= t <= 1 and 0 <= u <= 1 else None


def _boite(points, marge=0.0) -> tuple:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs) - marge, max(xs) + marge, min(ys) - marge, max(ys) + marge


def _se_touchent(a, b) -> bool:
    (a_ouest, a_est, a_sud, a_nord), (b_ouest, b_est, b_sud, b_nord) = a, b
    return a_ouest <= b_est and b_ouest <= a_est and a_sud <= b_nord and b_sud <= a_nord


class _Ligne(NamedTuple):
    """Une rue avant qu'on la coupe à ses croisements."""

    genre: str
    points: list
    largeur: float
    cumul: list
    boite: tuple


def _poser_les_rues(reseau, rues, attaches):
    """Coupe chaque rue où une autre finit sur elle ou la croise, et pose les voies entre ces points.

    `rues` : `(genre, points, largeur)`. `attaches` : `(x, y, rayon, nœud)`, où une rue qui finit s'accroche d'abord.
    Rend les nœuds des bouts qui n'aboutissent à rien.
    """
    lignes = []
    for genre, points, largeur in rues:
        cumul = [0.0]
        for a, b in zip(points, points[1:]):
            cumul.append(cumul[-1] + _distance(a, b))
        lignes.append(_Ligne(genre, points, largeur, cumul, _boite(points, largeur * _MOITIE + _COLLE_M)))
    coupes, bouts, seuls = [{} for _ in lignes], {}, []
    for rang, (_genre, points, _largeur, cumul, _boite_m) in enumerate(lignes):
        for s, (x, y) in ((0.0, points[0]), (cumul[-1], points[-1])):
            attache = next((n for ax, ay, rayon, n in attaches if (ax - x) * (ax - x) + (ay - y) * (ay - y) <= rayon * rayon), None)
            if attache is not None:
                bouts[rang, s] = attache
                continue
            meilleur = None
            for autre, ligne in enumerate(lignes):
                ouest, est, sud, nord = ligne.boite
                if autre == rang or not (ouest <= x <= est and sud <= y <= nord):
                    continue
                carre, abscisse = _projeter(ligne.points, ligne.cumul, x, y)
                ecart = math.sqrt(carre) - ligne.largeur * _MOITIE
                if ecart <= _COLLE_M and (meilleur is None or ecart < meilleur[0]):
                    meilleur = (ecart, autre, abscisse)
            if meilleur is None:
                bouts[rang, s] = reseau.noeud(x, y, _MEME_NOEUD_M)
                seuls.append(bouts[rang, s])
            else:
                _ecart, autre, abscisse = meilleur
                n = reseau.noeud(*_point_de(lignes[autre].points, lignes[autre].cumul, abscisse), _MEME_NOEUD_M)
                bouts[rang, s] = coupes[autre][abscisse] = n
    for rang, (_genre, points, _largeur, cumul, boite) in enumerate(lignes):
        for autre in range(rang + 1, len(lignes)):
            ligne = lignes[autre]
            if not _se_touchent(boite, ligne.boite):
                continue
            for k in range(len(points) - 1):
                for c, d in zip(ligne.points, ligne.points[1:]):
                    t = _croisement(points[k], points[k + 1], c, d)
                    if t is None:
                        continue
                    x = points[k][0] + (points[k + 1][0] - points[k][0]) * t
                    y = points[k][1] + (points[k + 1][1] - points[k][1]) * t
                    n = reseau.noeud(x, y, _MEME_NOEUD_M)
                    coupes[rang][cumul[k] + t * (cumul[k + 1] - cumul[k])] = n
                    coupes[autre][_projeter(ligne.points, ligne.cumul, x, y)[1]] = n
    for rang, (genre, points, largeur, cumul, _b) in enumerate(lignes):
        arrets = sorted({**coupes[rang], 0.0: bouts[rang, 0.0], cumul[-1]: bouts[rang, cumul[-1]]}.items())
        for (s, i), (t, j) in zip(arrets, arrets[1:]):
            entre = [p for p, c in zip(points, cumul) if s < c < t]
            reseau.voie(genre, [None, *entre, None], largeur, i, j)
    return seuls


def _bissectrices(contour, ferme) -> list:
    """Par sommet, le vecteur vers le dehors qui écarte ses deux pans d'un mètre."""
    n, normales = len(contour), []
    cotes = n if ferme else n - 1
    for k in range(cotes):
        a, b = contour[k], contour[(k + 1) % n]
        longueur = _distance(a, b)
        normales.append(((b[1] - a[1]) / longueur, (a[0] - b[0]) / longueur))
    vecteurs = []
    for k in range(n):
        avant = normales[k - 1] if ferme or k else normales[0]
        apres = normales[k] if k < cotes else normales[-1]
        x, y = avant[0] + apres[0], avant[1] + apres[1]
        carre = x * x + y * y
        echelle = min((1 + 1) / carre, _ANGLE_AU_PLUS / math.sqrt(carre)) if carre else 1.0
        vecteurs.append((x * echelle, y * echelle))
    return vecteurs


def _le_plus_grand_tour(contour, cour) -> list:
    """Les points de la cour du château qui ferment le contour par dehors : des deux arcs qui joignent ses bouts,
    celui qui enferme la plus grande aire."""
    n = len(cour)
    de = min(range(n), key=lambda i: (_distance(cour[i], contour[-1]), i))
    vers = min(range(n), key=lambda i: (_distance(cour[i], contour[0]), i))
    arcs = []
    for sens in (1, -1):
        i, arc = de, [cour[de]]
        while i != vers:
            i = (i + sens) % n
            arc.append(cour[i])
        arcs.append((abs(aire_signee([*contour, *arc])), sens, arc))
    return max(arcs)[-1]


def _sommets(entree) -> tuple:
    """Le contour tourné dans le sens inverse des aiguilles d'une montre, chaque porte étant un de ses sommets, et par
    sommet la porte qui s'y tient, ou None."""
    contour = [tuple(map(float, p)) for p in entree.contour]
    if aire_signee(contour) < 0:
        contour.reverse()
    portes = [None] * len(contour)
    for rang, (x, y, _nom, _tour) in enumerate(entree.portes):
        proche = min(range(len(contour)), key=lambda i: (_distance(contour[i], (x, y)), i))
        if _distance(contour[proche], (x, y)) <= _MEME_SOMMET_M and portes[proche] is None:
            portes[proche] = rang
            continue
        cotes = len(contour) if entree.ferme else len(contour) - 1
        k = min(range(cotes), key=lambda i: (_projeter((contour[i], contour[(i + 1) % len(contour)]), (0.0, 1.0), x, y)[0], i))
        contour.insert(k + 1, (float(x), float(y)))
        portes.insert(k + 1, rang)
    return contour, portes


def _chateau_du_site(site) -> tuple:
    """`(cour, porte, refuge)` de la forteresse d'un site : son contour, sa porte et le milieu de sa cour."""
    forteresse = site.document["forteresse"]
    cour = [tuple(p) for p in forteresse["cour"]]
    porte = next(((o["x"], o["y"]) for o in forteresse["ouvrages"] if o["sorte"] == PORTE), None)
    milieu = tuple(sum(p[k] for p in cour) / len(cour) for k in (0, 1))
    return cour, porte, milieu


@functools.lru_cache(maxsize=_SITES_GARDES)
def _emprises(cell_id) -> tuple:
    """Les maisons qu'une ville dessinée pourrait bâtir : `(boîte, coins)`, pour que nul passage n'en traverse une."""
    site = site_de(cell_id)
    return tuple((_boite(coins), coins) for coins in (site.emprise(lot) for lot in site.lots))


def _traverse(a, b, emprises) -> bool:
    boite = _boite((a, b))
    return any(_se_touchent(boite, autre) and any(se_coupent(a, b, c, d) for c, d in zip(coins, (*coins[1:], coins[0])))
               for autre, coins in emprises)


@functools.lru_cache(maxsize=_PLACES_GARDEES)
def dresser(entree) -> Place:
    """La place de cette entrée. Deux assauts de la même ville inchangée partagent la même."""
    site = site_de(entree.cell_id) if entree.dessinee else None
    hauteur = (lambda x, y: 0.0) if site is None else site.hauteur
    contour, portes_au_sommet = _sommets(entree)
    ferme, n = entree.ferme, len(contour)
    cour = porte_du_chateau = milieu_du_chateau = None
    rocher = []
    if site is not None:
        cour, porte_du_chateau, milieu_du_chateau = _chateau_du_site(site)
        if not ferme:
            rocher = _le_plus_grand_tour(contour, cour)
    cloture = tuple([*contour, *rocher])
    vecteurs, tour_du_rocher = _bissectrices(contour, ferme), _bissectrices(cloture, True)
    anneau = tuple((x + vx * ANNEAU_M, y + vy * ANNEAU_M) for (x, y), (vx, vy) in zip(cloture, tour_du_rocher))
    emprises = () if site is None else _emprises(entree.cell_id)
    reseau = _Reseau()
    # Le couloir : un nœud derrière chaque sommet, un derrière le milieu de chaque pan.
    aux_sommets = [reseau.noeud(x - vx * COULOIR_M, y - vy * COULOIR_M) for (x, y), (vx, vy) in zip(contour, vecteurs)]
    pans, cotes = [], n if ferme else n - 1
    for k in range(cotes):
        suivant = (k + 1) % n
        a, b = contour[k], contour[suivant]
        longueur = _distance(a, b)
        nx, ny = (b[1] - a[1]) / longueur, (a[0] - b[0]) / longueur
        mx, my = (a[0] + b[0]) * _MOITIE, (a[1] + b[1]) * _MOITIE
        milieu = reseau.noeud(mx - nx * COULOIR_M, my - ny * COULOIR_M)
        for bout in (aux_sommets[k], aux_sommets[suivant]):
            if not _traverse(reseau.noeuds[bout], reseau.noeuds[milieu], emprises):
                reseau.voie(COULOIR, [None, None], _LARGEUR_DU_COULOIR_M, bout, milieu)
        au_sommet = (portes_au_sommet[k], portes_au_sommet[suivant])
        tours = sum(entree.tours if p is None else bool(entree.portes[p][-1]) for p in au_sommet) if entree.muree else 0
        monte = (hauteur(mx, my) - hauteur(mx + nx * _GLACIS_M, my + ny * _GLACIS_M)) / _GLACIS_M
        pans.append(Pan(k, a, b, longueur, nx, ny, (mx, my), (mx + nx * PIED_M, my + ny * PIED_M), milieu, tours,
                        tuple(p for p in au_sommet if p is not None), monte, abs(monte) <= _PENTE_ABORDABLE))
    portes = []
    for rang, (x, y, nom, tour) in enumerate(entree.portes):
        k = portes_au_sommet.index(rang)
        norme = math.sqrt(vecteurs[k][0] * vecteurs[k][0] + vecteurs[k][1] * vecteurs[k][1])
        nx, ny = vecteurs[k][0] / norme, vecteurs[k][1] / norme
        x, y = contour[k]
        portes.append(PorteDeVille(rang, x, y, nom, bool(tour), False, nx, ny, (x + nx * _SEUIL_M, y + ny * _SEUIL_M), aux_sommets[k],
                                   tuple(p.rang for p in pans if rang in p.portes)))
    rues, demi_place = _rues_de_la_place(entree, site, cloture, contour, portes)
    attaches = [(p.x, p.y, _SEUIL_M, p.noeud) for p in portes]
    seuls = _poser_les_rues(reseau, rues, attaches)
    coeur = reseau.noeud(0.0, 0.0, _MEME_NOEUD_M)
    couloirs = [*aux_sommets, *(p.couloir for p in pans)]
    for seul in seuls:
        x, y = reseau.noeuds[seul]
        choix = sorted((_distance((x, y), reseau.noeuds[c]), c) for c in couloirs if c != seul)
        libre = next((c for ecart, c in choix if ecart <= _RUE_AU_MUR_M and not _traverse((x, y), reseau.noeuds[c], emprises)), None)
        if libre is not None:
            reseau.voie(COULOIR, [None, None], _LARGEUR_DU_COULOIR_M, seul, libre)
    refuge = coeur
    if entree.chateau:
        refuge = _poser_le_chateau(reseau, portes, porte_du_chateau, milieu_du_chateau)
    _relier(reseau, coeur, cloture, emprises)
    maisons = tuple(((ouest + est) * _MOITIE, (sud + nord) * _MOITIE) for (ouest, est, sud, nord), _coins in emprises)
    return Place(entree, cloture, anneau, tuple(pans), tuple(portes), tuple(reseau.noeuds), tuple(reseau.voies), coeur,
                 refuge, demi_place, maisons)


@functools.lru_cache(maxsize=_PLACES_GARDEES)
def _maisons_gardees(entree) -> tuple:
    """Les maisons tracées de cette entrée. Une bataille les sert à chaque pas : elles ne se tracent qu'une fois."""
    return tuple(maisons_tracees(dresser(entree)))


def _poser_le_chateau(reseau, portes, porte, milieu) -> int:
    """La porte de la forteresse, son seuil dans la ville et la cour derrière elle ; rend le nœud de la cour."""
    x, y = porte
    dx, dy = x - milieu[0], y - milieu[1]
    norme = math.sqrt(dx * dx + dy * dy) or 1.0
    nx, ny = dx / norme, dy / norme
    seuil = (x + nx * _SEUIL_M, y + ny * _SEUIL_M)
    dehors = reseau.noeud(*seuil)
    dedans = reseau.noeud(*milieu)
    # La montée du château finit au plus près de sa porte.
    proche = min((_distance(p, seuil), n) for n, p in enumerate(reseau.noeuds) if n not in (dehors, dedans))[1]
    reseau.voie(MONTEE, [None, None], _LARGEUR_DU_COULOIR_M, proche, dehors)
    reseau.voie(MONTEE, [None, (x, y), None], _LARGEUR_DU_COULOIR_M, dehors, dedans)
    portes.append(PorteDeVille(len(portes), x, y, "Porte du château", True, True, nx, ny, seuil, dehors, ()))
    return dedans


def _relier(reseau, coeur, cloture, emprises):
    """Un quartier que nulle voie ne joint à la place s'y rattache par le lien le plus court qui ne traverse ni maison ni
    mur ; faute d'un tel lien, par le plus court."""
    def barre(a, b) -> bool:
        return _traverse(a, b, emprises) or any(se_coupent(a, b, c, d) for c, d in zip(cloture, (*cloture[1:], cloture[0])))

    while True:
        voisins = {}
        for voie in reseau.voies:
            voisins.setdefault(voie.i, []).append(voie.j)
            voisins.setdefault(voie.j, []).append(voie.i)
        joints, file = {coeur}, [coeur]
        while file:
            for autre in voisins.get(file.pop(), ()):
                if autre not in joints:
                    joints.add(autre)
                    file.append(autre)
        seuls = [n for n in range(len(reseau.noeuds)) if n not in joints]
        if not seuls:
            return
        liens = sorted((_distance(reseau.noeuds[s], reseau.noeuds[j]), s, j) for s in seuls for j in joints)
        _ecart, seul, joint = next((lien for lien in liens if not barre(*(reseau.noeuds[n] for n in lien[1:]))), liens[0])
        reseau.voie(COULOIR, [None, None], _LARGEUR_DU_COULOIR_M, seul, joint)


def _rues_de_la_place(entree, site, cloture, contour, portes) -> tuple:
    """Les rues, `(genre, points, largeur)`, et la demi-longueur de la place, elle-même les deux premières."""
    if site is None:
        return _rues_tracees(entree, contour, portes)
    place = site.document["place"]
    ouest = tuple((place[0][k] + place[-1][k]) * _MOITIE for k in (0, 1))
    est = tuple((place[1][k] + place[_DEUX_POINTS][k]) * _MOITIE for k in (0, 1))
    large = _distance(place[1], place[_DEUX_POINTS])
    rues = [(COEUR, [ouest, (0.0, 0.0)], large), (COEUR, [(0.0, 0.0), est], large)]
    for rue in site.document["rues"]:
        points = [(p[0], p[1]) for p in rue["axe"]]
        dedans = [contient(cloture, x, y) or any(_distance((x, y), (p.x, p.y)) < 1 for p in portes) for x, y in points]
        # La rue s'arrête où elle sort de la ville ; hors les murs, on marche où l'on veut.
        morceau = []
        for point, garde in zip(points, dedans):
            if garde:
                morceau.append(point)
            elif len(morceau) > 1:
                break
            else:
                morceau = []
        if len(morceau) > 1:
            rues.append((RUE, morceau, rue["largeur_m"]))
    return rues, _distance(ouest, est) * _MOITIE


# --- Une ville sans site ----------------------------------------------------------------

def rayon_d_une_ville(habitants) -> float:
    """Le rayon d'une ville ronde de tant d'habitants, au décimètre."""
    return round(math.sqrt(habitants / HABITANTS_PAR_HA * _M2_PAR_HA / math.pi), _DECIMALES)


def tracer_une_ville(cell_id, habitants) -> tuple:
    """`(contour, portes)` d'une ville sans site : un tour irrégulier, un sommet tous les 90 m, et ses portes, de deux
    à cinq selon ses habitants. La même cellule et les mêmes habitants rendent le même tracé."""
    rng, rayon = random.Random(f"place:{cell_id}"), rayon_d_une_ville(habitants)
    nombre = max(_SOMMETS_AU_MOINS, round((math.pi + math.pi) * rayon / _PAN_M))
    depart = rng.random()
    contour = []
    for k in range(nombre):
        angle = (math.pi + math.pi) * (k + depart) / nombre
        loin = rayon * (1.0 + rng.uniform(-_IRREGULIER, _IRREGULIER))
        contour.append((round(loin * math.cos(angle), _DECIMALES), round(loin * math.sin(angle), _DECIMALES)))
    combien = sum(1 for seuil in _PORTES_PAR_HABITANTS if habitants >= seuil)
    aux_portes = sorted({(k * nombre) // combien for k in range(combien)})
    return tuple(contour), tuple(contour[k] for k in aux_portes)


def _rues_tracees(entree, contour, portes) -> tuple:
    """Une rue de la place à chaque porte, des rues en anneau à mi-chemin des murs, des ruelles jusqu'au couloir."""
    rng = random.Random(f"rues:{entree.cell_id}")
    loin = min(_distance((0.0, 0.0), p) for p in contour)
    demi = max(_DEMI_PLACE_AU_MOINS_M, min(_DEMI_PLACE_AU_PLUS_M, loin * _COTE_DE_LA_PLACE))
    rues = [(COEUR, [(-demi, 0.0), (0.0, 0.0)], demi), (COEUR, [(0.0, 0.0), (demi, 0.0)], demi)]
    for porte in portes:
        longueur = _distance((0.0, 0.0), (porte.x, porte.y))
        ecart = longueur * rng.uniform(-_COURBE_D_UNE_RUE, _COURBE_D_UNE_RUE)
        ux, uy = porte.x / longueur, porte.y / longueur
        milieu = (porte.x * _MOITIE - uy * ecart, porte.y * _MOITIE + ux * ecart)
        depart = demi * _MOITIE * _MOITIE
        rues.append((RUE, [(ux * depart, uy * depart), _au_decimetre(milieu), (porte.x, porte.y)], _LARGEUR_D_UNE_RUE_M))
    anneaux = _ANNEAUX_DE_RUES if loin >= _RAYON_D_UN_SECOND_ANNEAU_M else _ANNEAUX_DE_RUES[:1]
    for part in anneaux:
        tour = [_au_decimetre((x * part, y * part)) for x, y in contour]
        rues.append((RUE, [*tour, tour[0]], _LARGEUR_D_UNE_RUELLE_M))
    au_mur = {(p.x, p.y) for p in portes}
    for k, (x, y) in enumerate(contour):
        if (x, y) not in au_mur and not k % _DEUX_POINTS:
            longueur = _distance((0.0, 0.0), (x, y))
            fin = 1.0 - (COULOIR_M + _COLLE_M + _COLLE_M) / longueur
            rues.append((RUE, [_au_decimetre((x * anneaux[0], y * anneaux[0])), _au_decimetre((x * fin, y * fin))],
                         _LARGEUR_D_UNE_RUELLE_M))
    return rues, demi


def _au_decimetre(point) -> tuple:
    return round(point[0], _DECIMALES), round(point[1], _DECIMALES)


def _mordent(un, autre, mitoyen=0.0) -> bool:
    """Vrai si deux rectangles, `(x, y, ux, uy, demi-longueur le long de u, demi-largeur)`, se recouvrent de plus de
    `mitoyen` mètres : aucun de leurs côtés ne passe entre eux."""
    (x, y, ux, uy, long_un, large_un), (x2, y2, vx, vy, long_autre, large_autre) = un, autre
    dx, dy = x2 - x, y2 - y
    droit, travers = abs(ux * vx + uy * vy), abs(ux * vy - uy * vx)
    return (abs(dx * ux + dy * uy) < long_un + long_autre * droit + large_autre * travers - mitoyen
            and abs(dy * ux - dx * uy) < large_un + long_autre * travers + large_autre * droit - mitoyen
            and abs(dx * vx + dy * vy) < long_autre + long_un * droit + large_un * travers - mitoyen
            and abs(dy * vx - dx * vy) < large_autre + long_un * travers + large_un * droit - mitoyen)


def maisons_tracees(place) -> list:
    """Les maisons d'une ville sans site, pour l'écran seul : `[x, y, ux, uy, façade, profondeur, étages]`, le long de
    ses rues, sans mordre sur aucune ; deux voisines n'ont en commun qu'un mur. (ux, uy) va le long de la rue."""
    rng, poses, grille = random.Random(f"maisons:{place.entree.cell_id}"), [], {}
    voulues = min(_MAISONS_AU_PLUS, max(1, place.entree.habitants // (_SOMMETS_AU_MOINS + 1)))
    axes = [((a[0] + b[0]) * _MOITIE, (a[1] + b[1]) * _MOITIE, (b[0] - a[0]) / d, (b[1] - a[1]) / d, d * _MOITIE, v.largeur * _MOITIE)
            for v in place.voies for a, b in zip(v.points, v.points[1:]) if (d := _distance(a, b)) > 0.0]
    demi, fond, cote = _FACADE_M * _MOITIE, _PROFONDEUR_M * _MOITIE, _FACADE_M + _PROFONDEUR_M

    def libre(maison):
        x, y, *_ = maison
        if not contient(place.cloture, x, y) or any(_mordent(maison, axe) for axe in axes):
            return False
        i, j = int(x // cote), int(y // cote)
        return not any(_mordent(maison, autre, _MITOYEN_M)
                       for di in (-1, 0, 1) for dj in (-1, 0, 1) for autre in grille.get((i + di, j + dj), ()))

    for voie in sorted((v for v in place.voies if v.genre in (RUE, COEUR)), key=lambda v: (v.genre != COEUR, v.rang)):
        s = demi + _JEU_M
        while s < voie.longueur - demi:
            (x, y), (x2, y2) = voie.point(s), voie.point(s + 1.0)
            norme = _distance((x, y), (x2, y2)) or 1.0
            ux, uy = (x2 - x) / norme, (y2 - y) / norme
            for sens in (1, -1):
                recul = voie.largeur * _MOITIE + _RETRAIT_M + fond
                hx, hy = x - uy * recul * sens, y + ux * recul * sens
                maison = (hx, hy, ux, uy, demi, fond)
                if len(poses) < voulues and libre(maison):
                    grille.setdefault((int(hx // cote), int(hy // cote)), []).append(maison)
                    poses.append([round(hx, _DECIMALES), round(hy, _DECIMALES), round(ux * sens, _TROIS_POINTS), round(uy * sens, _TROIS_POINTS),
                                  _FACADE_M, _PROFONDEUR_M, 1 + int(rng.random() * _ETAGES_AU_PLUS)])
            s += _FACADE_M + _JEU_M
    return poses
