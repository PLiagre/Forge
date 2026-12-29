"""Le réseau des cours d'eau connus : où ils se rejoignent, dans quel sens l'eau y va, et ce que chacun en porte.

Natural Earth donne des lignes coupées à chaque changement de nom, de lac ou d'importance, tracées tantôt vers l'aval, tantôt vers
l'amont, et dont certaines s'arrêtent avant la côte de la carte. `tisser` en fait des cours entiers, de la source à la mer :

1. les lignes se nouent là où elles se touchent ; chacune se coupe à ses nœuds, et au col quand elle en franchit un (`nouer`) ;
2. un bout que l'eau quitte ailleurs que par son tracé se prolonge par le terrain, jusqu'à la mer ou au cours qui le reçoit
   (`prolonger`) ; quand il faudrait trop remonter, c'est un bassin fermé ;
3. l'eau de chaque brin va vers la fin qui lui coûte le moins à remonter (`orienter`) ;
4. la pluie de chaque case descend au brin qui la reçoit, et les débits s'ajoutent de l'amont à l'aval (`couler`).

Deux bassins ne se mêlent jamais par le terrain : seul un nœud fait passer l'eau d'un brin à l'autre.
"""

from __future__ import annotations

import heapq
import math

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from grille import (HAUT, LARGE, PRIX_DU_BORD_M, accumuler, adoucir, denivelee, dire, drainer, en_cases, en_metres, lire, lisser,
                    longueurs, onduler, platitude)

TOUCHER_M = 1100.0              # deux tracés qui s'approchent d'aussi près se touchent
RACCORD = 5                     # un bout ramené sur un nœud entraîne tant de points après lui
PRIX_DU_KM = 0.02               # ce que coûte un km de lit, quand un mètre à remonter coûte 1
PRES_DE_LA_MER_KM = 2.5         # un nœud aussi près d'une eau sans issue y finit
# Un tracé plus haut que ses deux bouts d'autant, au plus bas de tant de km, franchit un col : peu en plaine, davantage en montagne, où
# une grille d'un kilomètre ne voit pas le fond des gorges.
COL_MIN_M, COL_PART_DU_RELIEF, COL_MAX_M, PLAT_DU_COL_KM = 15.0, 0.35, 100.0, 11
BOUT_DE_COL_KM = 25             # le bout d'un tracé, passé un col, qui ne va pas plus loin est une erreur du dessin
MONTE_MAX_M = 40.0              # un prolongement qui remonterait davantage n'existe pas : le bassin est fermé
AVAL_KM = (5, 25)               # d'un bout, la part de son brin qui dit si l'eau y monte ou y descend
FAUX_COL_M = 30.0               # un brin que son sens ferait remonter d'autant de plus que l'autre mènerait l'eau par-dessus un partage
RAS_DE_LA_MER_M = 10.0          # un bout aussi bas, au bord d'une terre aussi basse, est une bouche et pas une source
PASSES = 5
# À une fourche, ce que prend le bras qui garde le nom du fleuve, et un bras sans nom, quand un autre prend 1.
PART_DU_MEME_NOM, PART_SANS_NOM = 3.0, 0.3


class Brin:
    """Un bout de cours entre deux nœuds : ses points, de l'amont à l'aval une fois orienté."""

    def __init__(self, nom, de, vers, points):
        self.nom, self.de, self.vers, self.points = nom, de, vers, points
        self.apport = None      # ce que ses rives lui donnent, point par point, en m³/s
        self.debits = None

    def retourner(self):
        self.de, self.vers, self.points = self.vers, self.de, self.points[::-1]


def cases(p):
    """Les cases (j, i) de la grille sous des points en mètres."""
    i, j = en_cases(p[..., 0], p[..., 1])
    return np.clip(np.round(j).astype(int), 0, HAUT - 1), np.clip(np.round(i).astype(int), 0, LARGE - 1)


# ---------- Les lignes ----------

def rogner(lignes, mer, inconnue):
    """Les tracés sans ce qu'ils font en mer, avant leur première case de terre et après leur dernière, ni dans les terres dont on n'a
    pas le relevé, où ils se coupent."""
    gardes = []
    for nom, avant, apres in lignes:
        sue = ~inconnue[cases(apres)]
        bords = np.flatnonzero(np.diff(np.concatenate([[False], sue, [False]]).astype(int)))
        for debut, fin in zip(bords[::2], bords[1::2]):
            terre = debut + np.flatnonzero(~mer[cases(apres[debut:fin])])
            if len(terre):
                a, b = max(terre[0] - 1, debut), min(terre[-1] + 2, fin)
                if b - a >= 2:
                    gardes.append((nom, avant[a:b], apres[a:b]))
    return gardes


def couper_aux_cols(lignes, bas, releve):
    """Un tracé qui franchit un col est deux cours, un par versant ; le nom reste à celui qui descend le plus bas."""
    coupees = []
    for nom, avant, apres in lignes:
        n, plat = len(apres), PLAT_DU_COL_KM
        if n <= 3 * plat:
            coupees.append((nom, avant, apres))
            continue
        h = lire(bas, apres)
        debut, fin = float(np.median(h[:plat])), float(np.median(h[-plat:]))
        h = ndimage.minimum_filter1d(h, plat, mode="nearest")
        k = plat + int(np.argmax(h[plat:-plat]))
        seuil = min(COL_MIN_M + COL_PART_DU_RELIEF * float(lire(releve, apres[k:k + 1])[0]), COL_MAX_M)
        if h[k] - max(debut, fin) <= seuil:
            coupees.append((nom, avant, apres))
            continue
        dire("un tracé franchit un col :", nom or "sans nom", [round(v) for v in (debut, float(h[k]), fin)], "m")
        premier = debut <= fin
        versants = (nom if premier else "", avant[:k - 1], apres[:k - 1]), ("" if premier else nom, avant[k + 2:], apres[k + 2:])
        coupees += [v for v in versants if v[0] or len(v[2]) > BOUT_DE_COL_KM]
    return coupees


# ---------- Les nœuds ----------

def ensembles():
    """De quoi réunir des choses qui se touchent : `tete(a)` nomme l'ensemble de `a`, `chef[tete(a)] = tete(b)` en réunit deux."""
    chef = {}

    def tete(a):
        chef.setdefault(a, a)
        while chef[a] != a:
            chef[a] = chef[chef[a]]
            a = chef[a]
        return a
    return chef, tete


def nouer(lignes):
    """Les nœuds (leur place) et les brins. Les lignes se touchent là où leurs tracés d'origine se touchent vraiment ; les places
    sont celles des mêmes points au fond de leur vallée."""
    avant = [a for _, a, _ in lignes]
    points = np.concatenate(avant)
    ligne = np.concatenate([np.full(len(q), k) for k, q in enumerate(avant)])
    rang = np.concatenate([np.arange(len(q)) for q in avant])
    debut = np.cumsum([0] + [len(q) for q in avant])
    arbre = cKDTree(points)
    chef, tete = ensembles()
    for k, q in enumerate(avant):
        for bout in (0, len(q) - 1):
            ici = int(debut[k]) + bout
            tete(ici)
            vus = set()
            for v in sorted(arbre.query_ball_point(q[bout], TOUCHER_M), key=lambda v: float(np.hypot(*(points[v] - q[bout])))):
                m = int(ligne[v])
                if m == k or m in vus:
                    continue
                vus.add(m)
                r, n = int(rang[v]), len(avant[m])
                r = 0 if r <= 1 else n - 1 if r >= n - 2 else r
                chef[tete(ici)] = tete(int(debut[m]) + r)
    numeros, membres = {}, []

    def noeud(a):
        c = tete(a)
        if c not in numeros:
            numeros[c] = len(membres)
            membres.append([])
        return numeros[c]

    coupes = [set() for _ in lignes]
    for a in list(chef):
        k, r = int(ligne[a]), int(rang[a])
        coupes[k].add(r)
        # Un tracé qui passe par un nœud le tient mieux qu'un tracé qui y finit.
        membres[noeud(a)].append((0 if 0 < r < len(avant[k]) - 1 else 1, -len(avant[k]), k, r))
    ou = np.array([lignes[k][2][r] for _, _, k, r in (min(m) for m in membres)])
    brins = []
    for k, (nom, _, p) in enumerate(lignes):
        rangs = sorted(coupes[k])
        for a, b in zip(rangs, rangs[1:]):
            n, m = noeud(int(debut[k]) + a), noeud(int(debut[k]) + b)
            if n == m and b - a <= 3:
                continue
            q = p[a:b + 1].copy()
            for bout, place in ((0, ou[n]), (-1, ou[m])):
                ecart = place - q[bout]
                for t in range(min(RACCORD, len(q) - 1)):
                    q[t if bout == 0 else -1 - t] += ecart * (1 - t / RACCORD)
            q[0], q[-1] = ou[n], ou[m]
            brins.append(Brin(nom, n, m, q))
    return ou, brins


def familles(nombre, brins):
    """Le numéro du bassin de chaque nœud : les nœuds qu'un chemin de brins relie."""
    chef, tete = ensembles()
    for b in brins:
        chef[tete(b.de)] = tete(b.vers)
    return np.array([tete(a) for a in range(nombre)])


def dessiner(brins):
    """Pour chaque case de la grille, le brin qui y passe (-1 sans) et le rang du point de ce brin."""
    qui, rang = np.full((HAUT, LARGE), -1, np.int32), np.zeros((HAUT, LARGE), np.int32)
    for k, b in enumerate(brins):
        s = np.linspace(0, len(b.points) - 1, 2 * len(b.points))
        jj, ii = cases(np.stack([np.interp(s, np.arange(len(b.points)), b.points[:, c]) for c in (0, 1)], 1))
        qui[jj, ii], rang[jj, ii] = k, np.round(s).astype(int)
    return qui, rang


# ---------- Le sens de l'eau ----------

def remontee(h):
    """La plus grande remontée d'un seul tenant le long d'un profil, en mètres : les bosses d'un relevé au kilomètre ne s'ajoutent pas."""
    return float(np.max(h - np.minimum.accumulate(h)))


def remontees(brin, bas):
    """Ce qu'un brin remonte dans son sens, puis à rebours."""
    h = ndimage.minimum_filter1d(lire(bas, brin.points), 5, mode="nearest")
    return remontee(h), remontee(h[::-1])


def orienter(nombre, brins, bas, fins):
    """Tourne chaque brin dans le sens de l'eau. `fins` : {nœud : ce qu'il coûte encore d'y finir}. Rend ce que l'eau de chaque nœud
    remonte jusqu'à sa fin."""
    voisins = [[] for _ in range(nombre)]
    for b in brins:
        km = longueurs(b.points)[-1] / 1000 * PRIX_DU_KM
        aller, retour = remontees(b, bas)
        voisins[b.vers].append((b.de, km + aller))
        voisins[b.de].append((b.vers, km + retour))
    cout = np.full(nombre, math.inf)
    tas = []
    for n, c in fins.items():
        cout[n] = c
        tas.append((float(c), n))
    heapq.heapify(tas)
    while tas:
        c, n = heapq.heappop(tas)
        if c > cout[n]:
            continue
        for m, prix in voisins[n]:
            if c + prix < cout[m]:
                cout[m] = c + prix
                heapq.heappush(tas, (c + prix, m))
    for b in brins:
        if cout[b.de] < cout[b.vers]:
            b.retourner()
    return cout


def detacher(ou, brins, bas, cout):
    """Un brin qui touche deux cours de part et d'autre d'un partage des eaux ne mène pas l'eau de l'un à l'autre : il se détache de celui
    vers lequel il monte, et en descend. Rend les nœuds et leurs coûts, avec les sources ainsi ajoutées."""
    ou, cout = [*ou], [*cout]
    for b in brins:
        aller, retour = remontees(b, bas)
        km = longueurs(b.points)[-1] / 1000 * PRIX_DU_KM
        if aller > retour + FAUX_COL_M and cout[b.de] < cout[b.vers] + aller + km - 0.01:
            ou.append(b.points[-1])
            cout.append(cout[b.de] + retour + km)
            b.vers = len(ou) - 1
            b.retourner()
    return np.array(ou), np.array(cout)


class Eaux:
    """Ce que le terrain dit de l'eau : où elle finit, et le chemin que prend celle de chaque case."""

    def __init__(self, z, mer, inconnue, basses, puits, lacs):
        self.z, self.mer, self.inconnue, self.terre = z, mer, inconnue, ~mer & ~inconnue
        self.bas = ndimage.minimum_filter(np.where(mer, 0, z), 3)
        self.releve = denivelee(z, mer)
        # Le bord : celui de la grille, et celui des terres dont on n'a pas le relevé.
        self.bord = inconnue.copy()
        self.bord[[0, -1]] = self.bord[:, [0, -1]] = True
        self.hors = ndimage.binary_dilation(self.bord, iterations=6)
        self.bord = ndimage.binary_dilation(self.bord)
        self.puits, self.lacs = puits, ndimage.binary_dilation(lacs, iterations=2)
        self.finies = mer | basses                    # la mer et les lagunes : l'eau y est arrivée
        self.loin = ndimage.distance_transform_edt(~self.finies)
        self.exutoire = ndimage.binary_dilation(self.finies) | puits
        self.numero, self.jj, self.ii, _, self.aval = self.drainer()

    def drainer(self, lits=False):
        """Le chemin de l'eau vers la mer et vers ces lits."""
        return drainer(self.z, self.terre, self.exutoire | lits, self.bord)

    def chemin(self, j, i, qui, sauf, aval=None):
        """Les cases que suit l'eau de la case (j, i), jusqu'à sa fin ou au premier brin à toucher une case voisine, hors ceux de
        `sauf` ; et ce brin (-1 sans)."""
        aval = self.aval if aval is None else aval
        c = self.numero[j, i]
        suite = []
        while c >= 0:
            suite.append(c)
            j, i = self.jj[c], self.ii[c]
            proches = [k for k in (qui[j, i], *qui[max(j - 1, 0):j + 2, max(i - 1, 0):i + 2].ravel().tolist()) if k >= 0 and k not in sauf]
            if proches:
                return np.array(suite), int(proches[0])
            c = aval[c]
        return np.array(suite, int), -1


def monte_au_bout(k, siens, bas):
    """Vrai si l'eau descend du nœud `k`, où finit le brin `siens` : sa hauteur passe celle que le brin a plus loin."""
    p = siens.points if siens.de == k else siens.points[::-1]
    h = lire(bas, p)
    assez_long = len(p) > 2 * AVAL_KM[0]
    return h[0] > max(float(np.median(h[AVAL_KM[0]:AVAL_KM[1]] if assez_long else h[1:])) + 1, RAS_DE_LA_MER_M if assez_long else -math.inf)


def fins_du_reseau(ou, brins, eaux):
    """Les nœuds où l'eau peut finir, {nœud : ce qu'il coûte encore}, et ceux où finit, au plus bas, un bassin sans mer, sans puits ni bord."""
    n = len(ou)
    jj, ii = cases(ou)
    haut = lire(eaux.bas, ou)
    degre = np.bincount([m for b in brins for m in (b.de, b.vers)], minlength=n)
    seul = {m: b for b in brins for m in (b.de, b.vers)}
    fins, fermes = {}, set()
    for k in range(n):
        if eaux.loin[jj[k], ii[k]] <= PRES_DE_LA_MER_KM or eaux.puits[jj[k], ii[k]]:
            fins[k] = max(0.0, float(haut[k]))
        elif degre[k] == 1 and eaux.hors[jj[k], ii[k]] and not monte_au_bout(k, seul[k], eaux.bas):
            fins[k] = PRIX_DU_BORD_M
    bassin = familles(n, brins)
    ouverts = {bassin[k] for k in fins}
    for b in np.unique(bassin):
        if b not in ouverts:
            m = np.flatnonzero(bassin == b)
            fermes.add(int(m[np.argmin(haut[m] + np.where(degre[m] == 1, 0, 5))]))
    return {**fins, **{k: 0.0 for k in fermes}}, fermes, degre, haut, bassin


def prolonger(lignes, eaux):
    """Prolonge chaque bout que l'eau quitte ailleurs que par son tracé. Rend les lignes de plus, vides quand il n'y a rien à faire."""
    ou, brins = nouer(lignes)
    fins, fermes, degre, haut, bassin = fins_du_reseau(ou, brins, eaux)
    qui, _ = dessiner(brins)
    jj, ii = cases(ou)
    # L'eau d'un bassin fermé cherche les cours qui, eux, vont à la mer : ce que leur lit remonte par les bosses du relevé ne compte pas.
    clos = {bassin[k] for k in fermes}
    ouvert = np.array([bassin[b.de] not in clos for b in brins] + [False])
    vers_les_cours = eaux.drainer(ouvert[qui])[-1] if fermes else None
    siens = [set() for _ in ou]
    for numero, b in enumerate(brins):
        siens[b.de].add(numero)
        siens[b.vers].add(numero)
    neuves = []
    for k in range(len(ou)):
        if degre[k] != 1 and k not in fermes or k in fins and k not in fermes or not siens[k] or eaux.hors[jj[k], ii[k]]:
            continue
        b = max((brins[n] for n in siens[k]), key=lambda b: len(b.points))
        suite, recu = eaux.chemin(jj[k], ii[k], qui, siens[k], vers_les_cours if k in fermes else None)
        if k not in fermes:
            if monte_au_bout(k, b, eaux.bas):
                continue                                # l'eau descend de ce bout : c'est une source
            if len(suite) < 3 or np.mean(np.isin(qui[eaux.jj[suite[1:9]], eaux.ii[suite[1:9]]], list(siens[k]))) > 0.3:
                continue                                # l'eau repart le long du tracé
        if not len(suite):
            continue
        monte = remontee(eaux.bas[eaux.jj[suite], eaux.ii[suite]])
        but = "à " + (brins[recu].nom or "un affluent") if recu >= 0 else "à la mer" if eaux.loin[eaux.jj[suite[-1]], eaux.ii[suite[-1]]] <= 1.5 else "au bout d'un puits ou du bord"
        dire(f"{b.nom or 'sans nom'} finit à ({ou[k][0] / 1000:.0f} ; {ou[k][1] / 1000:.0f}), {haut[k]:.0f} m : {len(suite)} km de plus jusqu'{but}, en remontant {monte:.0f} m" + (" : bassin fermé" if monte > MONTE_MAX_M else ""))
        if monte > MONTE_MAX_M:
            continue
        q = np.stack(en_metres(eaux.ii[suite], eaux.jj[suite]), 1).astype(float)
        if recu >= 0:
            r = brins[recu].points
            q = np.concatenate([q, r[[int(np.argmin(np.hypot(*(r - q[-1]).T)))]]])
        if len(q) < 3:
            q = np.linspace(ou[k], q[-1], 3)
        q[0] = ou[k]
        q = lisser(q, 4)
        plat = platitude(eaux.releve, q)
        q = onduler(adoucir(q, plat), plat)
        neuves.append((b.nom, q.copy(), q))
    return neuves


# ---------- Les débits ----------

def couler(nombre, brins, cout, venues):
    """Le débit de chaque brin, de l'amont à l'aval : l'eau d'un nœud se partage entre les bras qui en partent."""
    arrive, nom_du_plus_gros = np.zeros(nombre), {}
    for n, q in venues.items():
        arrive[n] += q
    partent = [[] for _ in range(nombre)]
    for b in brins:
        partent[b.de].append(b)
    for n in np.argsort(-np.where(np.isfinite(cout), cout, -1)):
        nom = nom_du_plus_gros.get(n, (0.0, None))[1]
        parts = [PART_SANS_NOM if not b.nom else PART_DU_MEME_NOM if b.nom == nom else 1.0 for b in partent[n]]
        for b, part in zip(partent[n], parts):
            b.debits = arrive[n] * part / sum(parts) + np.cumsum(b.apport)
            arrive[b.vers] += b.debits[-1]
            if b.debits[-1] > nom_du_plus_gros.get(b.vers, (0.0, None))[0]:
                nom_du_plus_gros[b.vers] = (float(b.debits[-1]), b.nom)
    return arrive


def enchainer(nombre, brins):
    """Les cours entiers, de l'amont à l'aval : un brin continue celui du même nom qui lui apporte le plus d'eau. Chacun est un nom,
    ses points, ses débits, et ses deux nœuds."""
    arrivent = [[] for _ in range(nombre)]
    for b in brins:
        arrivent[b.vers].append(b)
    suite = {}
    for b in sorted(brins, key=lambda b: -b.debits[0]):
        amont = [a for a in arrivent[b.de] if a.nom == b.nom and id(a) not in suite]
        if amont:
            suite[id(max(amont, key=lambda a: a.debits[-1]))] = b
    tenus = {id(b) for b in suite.values()}
    cours = []
    for b in brins:
        if id(b) in tenus:
            continue
        chaine = [b]
        while id(chaine[-1]) in suite:
            chaine.append(suite[id(chaine[-1])])
        cours.append((chaine[0].nom, np.concatenate([c.points if k == 0 else c.points[1:] for k, c in enumerate(chaine)]),
                      np.concatenate([c.debits if k == 0 else c.debits[1:] for k, c in enumerate(chaine)]), chaine[0].de, chaine[-1].vers))
    return cours


class Reseau:
    """Le réseau tissé : ses nœuds, ses brins orientés, et la grille des cases qu'il occupe."""

    def __init__(self, lignes, eaux):
        lignes = couper_aux_cols(rogner(lignes, eaux.mer, eaux.inconnue), eaux.bas, eaux.releve)
        for passe in range(PASSES):
            neuves = prolonger(lignes, eaux)
            dire("passe", passe + 1, ":", len(neuves), "prolongements")
            if not neuves:
                break
            lignes = lignes + neuves
        self.ou, self.brins = nouer(lignes)
        self.fins, self.fermes, self.degre, self.haut, _ = fins_du_reseau(self.ou, self.brins, eaux)
        self.cout = orienter(len(self.ou), self.brins, eaux.bas, self.fins)
        self.ou, self.cout = detacher(self.ou, self.brins, eaux.bas, self.cout)
        self.degre = np.bincount([m for b in self.brins for m in (b.de, b.vers)], minlength=len(self.ou))
        self._jusqu_a_l_eau(eaux)
        self.brins.sort(key=lambda b: -self.cout[b.de])      # les cours d'aval se dessinent par-dessus ceux d'amont
        self.qui, self.rang = dessiner(self.brins)
        self.numero, self.jj, self.ii, self.distance, self.aval = eaux.drainer(self.qui >= 0)
        self.lits = np.nonzero((self.qui >= 0) & eaux.terre)

    def _jusqu_a_l_eau(self, eaux):
        """Un cours qui finit tout près de la mer va jusqu'à elle."""
        _, (vj, vi) = ndimage.distance_transform_edt(~eaux.finies, return_indices=True)
        jj, ii = cases(self.ou)
        for b in self.brins:
            k = b.vers
            if self.degre[k] == 1 and 0 < eaux.loin[jj[k], ii[k]] <= PRES_DE_LA_MER_KM:
                b.points = np.concatenate([b.points, np.array(en_metres(vi[jj[k], ii[k]], vj[jj[k], ii[k]]), float)[None]])

    def verser(self, par_case, venues=None):
        """Verse dans le réseau ce que donne chaque case de terre. Rend ce que porte chaque case hors des lits ; les brins gardent leurs
        débits."""
        q = accumuler(self.distance, self.aval, par_case[self.jj, self.ii])
        grille = np.zeros((HAUT, LARGE), np.float32)
        grille[self.jj, self.ii] = q
        for b in self.brins:
            b.apport = np.zeros(len(b.points))
        for k, r, v in zip(self.qui[self.lits].tolist(), self.rang[self.lits].tolist(), grille[self.lits].tolist()):
            b = self.brins[k]
            b.apport[min(r, len(b.points) - 1)] += v
        couler(len(self.ou), self.brins, self.cout, venues or {})
        return grille

    def cours(self):
        return enchainer(len(self.ou), self.brins)

    def ferme(self, k, eaux):
        """Vrai si l'eau du nœud `k` finit en pleine terre, au point le plus bas d'un bassin que rien n'ouvre."""
        j, i = cases(self.ou[k])
        return k in self.fermes and not (eaux.lacs[j, i] or eaux.hors[j, i])
