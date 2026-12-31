"""L'assaut : ce que les murs, les portes et les rues d'une place changent à une bataille.

Le combat reste celui de `sim/bataille.py` : mêmes coups, mêmes traits, même peur, mêmes ordres, même journal. Ce
module tient la place pendant qu'on se bat : où chaque troupe se tient (dehors, dans une rue, sur un pan), par où
elle passe, qui peut la toucher, et ce que deviennent les murs, les portes et les maisons.

Dehors, une troupe marche où elle veut, sans traverser la ville. Dedans, elle suit les voies de `sim/place.py`, en
colonne large comme la rue. On entre par une brèche, par une porte enfoncée ou ouverte du dedans, ou par des
échelles. Les chiffres sont la section `[assaut]` de `data/bataille.toml` (niveau 2).
"""
import math
from typing import NamedTuple

from sim.bataille import (
    ARMES, AVANCER, CHARGE, CHARGER, DEROUTE, DOS, ENFONCER, ESCALADER, FRONT, GARNIR, IMMOBILE, MARCHE, SE_REPLIER,
    TENIR, TIREURS, TIRER, a_sa_hauteur, allonge, contacts_des_rectangles, former_au_front, placements, pivoter, tenir_dans)
from sim.champ import EAU
from sim.place import DEDANS, DEHORS, MUR, PAN, PORTE, contient

# Ce qu'une étape de route met à la place d'une voie : hors de la ville, et sur le chemin de ronde.
HORS, RONDE = -1, -2
_MOITIE = 0.5
_ASSAILLANT, _DEFENSEUR = 0, 1
_ARRIVE_M = 1.0
# Le voisinage se recalcule tous les trois pas : la marge couvre ce que deux troupes parcourent entre-temps.
_MARGE_DES_PROCHES_M = 105.0
# De part et d'autre d'un passage, on se touche à moins de tant de mètres de lui.
_PRES_D_UN_PASSAGE_M = 34.0
# Une cible qui a bougé de tant de mètres fait refaire la route de qui la charge.
_CIBLE_BOUGEE_M = 9.0
# Une étape de moins de tant de mètres ne tourne pas la face.
_PAS_QUI_TOURNE_M = 0.5
# On ne tire pas de plus près que cela d'un mur tenu.
_LOIN_DU_MUR_M = 45.0
_PROFONDEUR_SUR_LE_MUR_M = 2.0
# Un écart de hauteur entre la ligne de départ et le pied du mur, au plus, par mètre.
_PENTE_DU_CAMP = 0.12
_DETOUR = 1.6
# Deux des siens à moins de tant de mètres l'un devant l'autre sont côte à côte : le premier levé passe d'abord.
_COTE_A_COTE_M = 0.5
# Deux pans regardent du même côté au-dessus de ce cosinus.
_DE_FACE = 0.7
# Au-dessus de ce cosinus, qui marche regarde déjà où il va.
_DROIT_DEVANT = 0.9999
_UN_SUR = 4
_TROIS = 3
_MILLIEME = 0.001
# Au-dessous de cette part, ce qui reste d'un pan ou d'une porte n'est que la poussière d'un calcul.
_POUSSIERE = 1e-9


class Passage(NamedTuple):
    """Par où l'on entre : une porte ou une brèche. `voie` : la première qu'on prend dedans."""

    genre: str
    rang: int
    x: float
    y: float
    dehors: tuple
    noeud: int
    voie: int
    largeur: float


class Moyens(NamedTuple):
    """Ce que l'assiégeant a bâti. `machines` : par machine, le pan qu'elle bat."""

    echelles: int = 0
    beliers: int = 0
    machines: tuple = ()


def _ecart(ax, ay, bx, by) -> float:
    return math.sqrt((ax - bx) * (ax - bx) + (ay - by) * (ay - by))


def _un_est_pres(troupes, point, metres) -> bool:
    x, y = point
    for t in troupes:
        dx, dy = t.x - x, t.y - y
        if dx * dx + dy * dy < metres * metres:
            return True
    return False


def _longueur(t, route) -> float:
    x, y, total = t.x, t.y, 0.0
    for bx, by, _voie, _large in reversed(route):
        total += _ecart(x, y, bx, by)
        x, y = bx, by
    return total


def _force_d_une_porte(place, rang, r) -> float:
    """Ce que vaut une porte entière, 1 pour celle d'une tour de la ville : moins sans tour, plus au château à chaque étape."""
    porte = place.portes[rang]
    return (1.0 if porte.tour else r["porte_sans_tour"]) * (r["porte_du_chateau"] * place.entree.chateau if porte.chateau else 1.0)


def _tenue(place, portes, rang, r) -> float:
    """Ce qui reste à enfoncer d'une porte."""
    return portes[rang] * _force_d_une_porte(place, rang, r)


def ce_qui_tient(place, degats) -> tuple:
    """`(pans, portes)` : ce qui reste de chacun, de 1 à 0. Une ville ouverte n'a de clos que son château."""
    entier = 1.0 if place.entree.muree else 0.0
    pans, portes = [entier] * len(place.pans), [1.0 if p.chateau else entier for p in place.portes]
    for genre, rang, reste in degats:
        (pans if genre == PAN else portes)[rang] = reste
    return pans, portes


def user(reste, part) -> float:
    """Ce qu'il reste d'un pan ou d'une porte à qui l'on ôte cette part ; 0, il est tombé."""
    apres = reste - part
    return apres if apres > _POUSSIERE else 0.0


def _reste_servi(reste) -> float:
    """Ce qu'il en reste, au millième : 0 veut dire tombé, et ce qui tient encore n'est jamais arrondi jusque-là."""
    return max(_MILLIEME, round(reste, _TROIS)) if reste else 0.0


def cote_a_assaillir(place, champ, pans, portes, r) -> int:
    """Le pan devant lequel l'assaillant se range : le plus abîmé, le plus près d'une porte faible, en terrain plat.

    `pans`, `portes` : ce qui reste de chacun, de 1 à 0 ; `r` : la section `[assaut]`."""
    choix, loin = [], r["deploiement_m"]
    for pan in place.pans:
        x, y = pan.milieu[0] + pan.nx * loin, pan.milieu[1] + pan.ny * loin
        pied, camp = champ.noeud(*pan.pied), champ.noeud(x, y)
        monte = abs(champ.hauteurs[camp] - champ.hauteurs[pied]) / loin
        # Une brèche d'abord, puis une porte faible ; de la place devant le mur, et des tours en moins.
        valeur = (1.0 - pans[pan.rang]) * len(ARMES) + max((_DETOUR - _tenue(place, portes, k, r) for k in pan.portes), default=0.0)
        valeur += sum(p.longueur for p in place.pans if p.abordable and p.nx * pan.nx + p.ny * pan.ny > _DE_FACE
                      and _ecart(*p.milieu, *pan.milieu) < loin) / loin
        if not pan.abordable or monte > _PENTE_DU_CAMP or champ.terrain[camp] & EAU or place.barre((x, y), pan.pied):
            valeur -= len(place.pans)
        choix.append((-valeur, pan.tours, pan.rang))
    return min(choix)[-1]


def cote_du_camp(place, champ, r) -> int:
    """Le pan devant lequel l'assiégeant a planté ses tentes : celui que des murs entiers lui font choisir. Une brèche déplace
    l'assaut, pas le camp."""
    return cote_a_assaillir(place, champ, *ce_qui_tient(place, ()), r)


class Assaut:
    """L'état de la place pendant l'assaut.

    `pans`, `portes` : ce qui reste de chacun, de 1 à 0 ; à 0, un pan est percé et une porte brisée. `ouvertes` : les
    portes qu'on a ouvertes du dedans. `moyens` : ce que l'assiégeant avait bâti en se rangeant ; `echelles`, `beliers` :
    ce qui lui en reste. `au_pied` : par pan, les échelles dressées. `camp` : où l'assaillant s'est
    rangé. `guet` : les troupes de la garnison qui gardent le reste du tour ; `garde` : celle qui ne quitte pas le château
    qui se ferme. `coeur_tenu_s` : depuis quand l'assaillant tient la place en nombre. `submerges` : vrai quand ceux qui défendent encore les rues y sont trop peu contre qui est entré.
    `brulees` : les maisons brûlées, dans l'ordre.
    """

    __slots__ = (
        "place", "r", "pas_s", "muree", "acharnement", "hauteur_du_mur_m", "pans", "portes", "ouvertes", "ouvre_s",
        "assaillants", "defenseurs", "garnison", "moyens", "echelles", "beliers", "machines", "au_pied", "debout", "brulees",
        "coeur_tenu_s", "submerges", "couloirs", "_tous", "_breches", "guet", "garde", "perces", "passages", "cote", "camp",
    )

    def __init__(self, bataille):
        champ, place = bataille.champ, bataille.champ.place
        self.place, self.r, self.pas_s = place, bataille.regles.assaut, bataille.regles.temps["pas_s"]
        self.muree, self.acharnement = place.entree.muree, self.r["acharnement"]
        self.hauteur_du_mur_m = self.r["hauteur_du_mur_m"]
        self.pans, self.portes = ce_qui_tient(place, champ.degats)
        self.ouvertes = [False] * len(place.portes)
        self.ouvre_s = [0.0] * len(place.portes)
        self.assaillants, self.defenseurs = bataille.camp_de(_ASSAILLANT), bataille.camp_de(_DEFENSEUR)
        self.garnison = sum(t.hommes_au_depart for t in self.defenseurs)
        moyens = bataille.camps[_ASSAILLANT].moyens or Moyens()
        self.moyens, self.echelles, self.beliers, self.machines = moyens, moyens.echelles, moyens.beliers, moyens.machines
        self.au_pied = [0] * len(place.pans)
        self.debout = dict.fromkeys(champ.maisons)
        self.brulees, self.coeur_tenu_s, self.submerges = [], 0.0, False
        self.couloirs = [frozenset(rang for _n, _l, rang in place.voisins[p.couloir]) for p in place.pans]
        self._tous = [self._passage(PORTE, p.rang, p.x, p.y, p.seuil, p.noeud, self.r["porte_m"])
                      for p in place.portes if not p.chateau]
        self._breches = [self._passage(PAN, p.rang, *p.milieu, p.pied, p.couloir, self.r["breche_m"]) for p in place.pans]
        self.guet, self.garde = frozenset(), None
        self.passages, self.cote = [], cote_a_assaillir(place, champ, self.pans, self.portes, self.r)
        pan = place.pans[self.cote]
        loin = self.r["deploiement_m"]
        self.camp = (pan.milieu[0] + pan.nx * loin, pan.milieu[1] + pan.ny * loin)
        self._ouvrir()

    def _passage(self, genre, rang, x, y, dehors, noeud, largeur) -> Passage:
        return Passage(genre, rang, x, y, dehors, noeud, self.place.voisins[noeud][0][-1], largeur)

    def _ouvrir(self):
        """Refait la liste de ce par où l'assaillant entre."""
        self.perces = [p for p in self._breches if self.pans[p.rang] <= 0]
        self.passages = [p for p in self._tous if self.ouvertes[p.rang] or self.portes[p.rang] <= 0] + self.perces

    def passages_de(self, camp) -> list:
        """Les passages d'un camp : le défenseur ouvre ses portes quand il veut."""
        return self.passages if camp == _ASSAILLANT else self._tous + [p for p in self.passages if p.genre == PAN]

    def portes_de_la_ville(self) -> list:
        """Les portes de l'enceinte, comme des passages, ouvertes ou non."""
        return self._tous

    def chateau_clos(self) -> bool:
        porte = self.place.porte_du_chateau
        return porte is not None and self.portes[porte.rang] > 0 and not self.ouvertes[porte.rang]

    def _voies_fermees(self, camp) -> frozenset:
        return frozenset((self.place.voie_du_chateau,)) if camp == _ASSAILLANT and self.chateau_clos() else frozenset()

    # --- Le déploiement ---

    def tenue_d_une_porte(self, rang) -> float:
        return _tenue(self.place, self.portes, rang, self.r)

    def deployer(self, bataille):
        """Range l'assaillant devant le côté choisi, et la garnison sur les pans les plus près de lui, dans la place et au
        château."""
        dehors, dedans = self.assaillants, self.defenseurs
        for t in bataille.troupes:
            t.former()
        pan, champ = self.place.pans[self.cote], bataille.champ
        demi_l, demi_p = champ.largeur_m * _MOITIE - _ARRIVE_M, champ.profondeur_m * _MOITIE - _ARRIVE_M
        for t, u, recul in placements(dehors, bataille.regles.troupes):
            x = self.camp[0] + pan.nx * recul - pan.ny * u
            y = self.camp[1] + pan.ny * recul + pan.nx * u
            t.lieu, t.voie, t.route = DEHORS, HORS, []
            t.x, t.y, t.fx, t.fy = tenir_dans(x, demi_l), tenir_dans(y, demi_p), -pan.nx, -pan.ny
        # Des tireurs et des piétons côte à côte sur les murs, un quart de la garnison en réserve sur la place.
        tireurs = [t for t in dedans if t.arme == TIREURS]
        pietons = [t for t in dedans if t.arme != TIREURS]
        reserve = [pietons.pop() for _ in range(min(len(pietons) - 1, len(dedans) // _UN_SUR)) if len(pietons) > 1]
        for t in reserve:
            t.reserve = True
        if reserve and self.chateau_clos():
            self.garde = reserve[-1].identifiant
            self._au_noeud(reserve.pop(), self.place.refuge, 0)
        postes = []
        while tireurs or pietons:
            for file in (pietons, tireurs):
                if file:
                    postes.append(file.pop(0))
        if self.muree:
            gardes = [p for p in self.par_distance(self.camp) if p.abordable or p.portes]
            guet = self._guet(postes, gardes)
            self.guet = frozenset(t.identifiant for t, _pan in guet)
            postes = [t for t in postes if t.identifiant not in self.guet]
            for t, pan in guet:
                self._poster(bataille, t, pan)
            for i, t in enumerate(postes):
                self._poster(bataille, t, gardes[i % len(gardes)].rang)
            self._etendre_partout(bataille)
        else:
            entrees = sorted(self._tous, key=lambda p: (_ecart(p.x, p.y, *self.camp), p.rang))
            for i, t in enumerate(postes):
                self._au_noeud(t, entrees[i % len(entrees)].noeud, i // len(entrees))
        for i, t in enumerate(reserve):
            self._au_noeud(t, self.place.coeur, i)

    def _guet(self, postes, gardes) -> list:
        """`[(troupe, rang du pan), …]` : le guet, qui garde le reste du tour. Il lui faut tant d'hommes par mètre de
        mur ; il se partage les pans loin du camp ennemi."""
        r = self.r
        loin = sorted(p.rang for p in gardes if _ecart(*p.milieu, *self.camp) > r["guet_au_dela_m"])
        voulus = min(self.place.longueur_des_murs / r["metres_par_guetteur"], r["guet_au_plus"] * sum(t.hommes for t in postes))
        guet, hommes = [], 0
        for t in reversed(postes):
            if hommes + t.hommes * _MOITIE > voulus:
                break
            guet.append(t)
            hommes += t.hommes
        return [(t, loin[(i + i + 1) * len(loin) // (len(guet) + len(guet))]) for i, t in enumerate(guet)] if loin else []

    def par_distance(self, point) -> list:
        """Les pans, du plus proche au plus loin d'un point."""
        return sorted(self.place.pans, key=lambda p: (_ecart(*p.milieu, *point), p.rang))

    def _poster(self, bataille, t, pan):
        p = self.place.pans[pan]
        t.lieu, t.voie, t.route, t.pan, t.ordre, t.ocible = MUR, RONDE, [], pan, GARNIR, pan
        (t.x, t.y), t.fx, t.fy = p.milieu, p.nx, p.ny
        t.etendue = p.longueur

    def _au_noeud(self, t, noeud, rang):
        """Pose une troupe dans une voie qui touche ce nœud, la `rang`-ième à y venir."""
        voisins = self.place.voisins[noeud]
        _autre, longueur, rang_de_voie = voisins[rang % len(voisins)]
        voie = self.place.voies[rang_de_voie]
        self._dans_la_voie(t, voie)
        recul = min(longueur, t.demi_profondeur + rang // len(voisins) * (t.profondeur + _ARRIVE_M))
        s = recul if voie.i == noeud else longueur - recul
        (t.x, t.y), (bx, by) = voie.point(s), self.place.noeuds[noeud]
        ux, uy = bx - t.x, by - t.y
        norme = math.sqrt(ux * ux + uy * uy)
        t.fx, t.fy = (ux / norme, uy / norme) if norme else (0.0, 1.0)
        t.route = []

    def _dans_la_voie(self, t, voie):
        t.lieu, t.voie, t.pan, t.etendue, t.colonne = DEDANS, voie.rang, None, 0.0, self.r["colonne_au_plus_m"]
        t.files = max(1, min(t.files_au_depart, int(voie.largeur / t.espacement)))
        t.former()

    def _etendre_partout(self, bataille):
        """Les troupes d'un même pan se le partagent, côte à côte."""
        par_pan = {}
        for t in bataille.troupes:
            if t.lieu == MUR and t.en_ordre and not t.route:
                par_pan.setdefault(t.pan, []).append(t)
        for rang, ensemble in par_pan.items():
            pan = self.place.pans[rang]
            part = pan.longueur / len(ensemble)
            for i, t in enumerate(ensemble):
                u = (i + _MOITIE) / len(ensemble)
                t.x, t.y = pan.a[0] + (pan.b[0] - pan.a[0]) * u, pan.a[1] + (pan.b[1] - pan.a[1]) * u
                t.etendue = part
                t.former()

    # --- Les ordres ---

    def refuser(self, bataille, troupe, ordre, donnes):
        """Le motif de refus d'un ordre d'assaut, ou None."""
        cible, pans, portes = donnes.get("cible"), self.place.pans, self.place.portes
        if ordre in (GARNIR, ESCALADER):
            if not self.muree:
                return "cette ville n'a pas de murs"
            if not 0 <= cible < len(pans):
                return "ce pan de mur n'existe pas"
            if self.pans[cible] <= 0:
                return "ce pan est percé : on passe par la brèche"
        if ordre == GARNIR and troupe.camp != _DEFENSEUR:
            return "seuls les défenseurs garnissent les murs"
        if ordre == ESCALADER:
            if troupe.camp != _ASSAILLANT:
                return "seul l'assaillant escalade les murs"
            if troupe.lieu != DEHORS:
                return "cette troupe est déjà dans la ville"
            if not pans[cible].abordable:
                return "la pente est trop raide devant ce pan"
            if not self.echelles and not self.au_pied[cible]:
                return "il ne reste plus d'échelles"
        if ordre == ENFONCER:
            if troupe.camp != _ASSAILLANT:
                return "seul l'assaillant enfonce les portes"
            if not 0 <= cible < len(portes):
                return "cette porte n'existe pas"
            if self.portes[cible] <= 0 or self.ouvertes[cible]:
                return "cette porte est déjà ouverte"
            if portes[cible].chateau != (troupe.lieu == DEDANS):
                return "cette porte ne s'aborde pas de ce côté"
        if ordre == AVANCER and not self._mene_a(troupe, self.lieu_du_point(donnes["x_m"], donnes["y_m"])):
            return "aucun passage n'y mène : il faut une brèche, une porte ouverte ou des échelles"
        return None

    def recevoir(self, t):
        """Un ordre neuf : la route se refait, et qui grimpait ou enfonçait laisse son ouvrage."""
        t.route, t.echelles, t.franchis, t.attente = None, 0, 0.0, 0.0

    def lieu_du_point(self, x, y) -> tuple:
        """Où mène un point du champ : `(DEHORS, x, y)`, ou `(DEDANS, voie, abscisse)` de la voie la plus proche."""
        noeud = self.place.rang_du_noeud.get((x, y))
        if noeud is not None:
            return self._bout(noeud)
        if not contient(self.place.cloture, x, y):
            return DEHORS, x, y
        _ecart_m, voie, s = self.place.voie_proche(x, y)
        return DEDANS, voie, s

    def lieu_de(self, t) -> tuple:
        if t.lieu == DEHORS:
            return DEHORS, t.x, t.y
        if t.lieu == MUR:
            return self._bout(self.place.pans[t.pan].couloir)
        voie = self.place.voies[t.voie]
        return DEDANS, voie, voie.abscisse(t.x, t.y)[1]

    def _bout(self, noeud) -> tuple:
        """Un nœud, comme un bout de la première voie qui le touche."""
        voie = self.place.voies[self.place.voisins[noeud][0][-1]]
        return DEDANS, voie, 0.0 if voie.i == noeud else voie.longueur

    # --- Les routes : des étapes `(x, y, voie, largeur)`, la dernière d'abord ---

    def _mene_a(self, t, vers) -> bool:
        """Vrai si `_route` trouve un chemin d'une troupe à un lieu."""
        place, sans, de = self.place, self._voies_fermees(t.camp), self.lieu_de(t)
        if de[0] == vers[0]:
            return de[0] == DEHORS or min(place.distance_dedans(*de[1:], n, sans) for n in (vers[1].i, vers[1].j)) < math.inf
        voie, s = (vers if vers[0] == DEDANS else de)[1:]
        return any(place.distance_dedans(voie, s, p.noeud, sans) < math.inf for p in self.passages_de(t.camp))

    def _route(self, t, vers, sortie=None) -> list | None:
        """La route d'une troupe jusqu'à un lieu, ou None. `sortie` : un passage que lui seul prend."""
        place, sans = self.place, self._voies_fermees(t.camp)
        de = self.lieu_de(t)
        etapes = []
        if t.lieu == MUR:
            pan = place.pans[t.pan]
            etapes.append((*place.noeuds[pan.couloir], place.voisins[pan.couloir][0][-1], _PROFONDEUR_SUR_LE_MUR_M))
        if de[0] == DEHORS and vers[0] == DEHORS:
            etapes += self._dehors((t.x, t.y), vers[1:])
        elif de[0] == DEDANS and vers[0] == DEDANS:
            dedans = place.route_vers(*de[1:], *vers[1:], sans)
            if dedans is None:
                return None
            etapes += self._en_colonne(dedans)
        else:
            passages = self.passages_de(t.camp) + ([] if sortie is None else [sortie])
            entre = vers[0] == DEDANS
            voie, s = (vers if entre else de)[1:]
            x, y = (de if entre else vers)[1:]
            choix = []
            for rang, p in enumerate(passages):
                dedans = place.distance_dedans(voie, s, p.noeud, sans)
                if dedans < math.inf:
                    dehors = _ecart(x, y, *p.dehors) * (_DETOUR if place.barre((x, y), p.dehors) else 1.0)
                    choix.append((dehors + dedans, rang))
            if not choix:
                return None
            p = passages[min(choix)[-1]]
            if entre:
                etapes += self._dehors((x, y), p.dehors)
                etapes.append((p.x, p.y, HORS, p.largeur))
                etapes.append((*place.noeuds[p.noeud], p.voie, p.largeur))
                etapes += self._en_colonne(place.route_vers(*self._bout(p.noeud)[1:], voie, s, sans))
            else:
                etapes += self._en_colonne(place.route_dedans(voie, s, p.noeud, None, sans))
                etapes.append((p.x, p.y, p.voie, p.largeur))
                etapes.append((*p.dehors, HORS, p.largeur))
                etapes += self._dehors(p.dehors, (x, y))
        etapes.reverse()
        return etapes

    def _dehors(self, de, vers) -> list:
        return [(x, y, HORS, 0.0) for x, y in self.place.route_dehors(de, vers)]

    def _en_colonne(self, etapes) -> list:
        voies = self.place.voies
        return [(x, y, rang, voies[rang].largeur) for x, y, rang in etapes]

    def _vers_un_pan(self, t, rang) -> list | None:
        """Du dedans au chemin de ronde : le long du mur s'il y est déjà et que rien ne le coupe, sinon par le couloir."""
        pans, n = self.place.pans, len(self.place.pans)
        pan = pans[rang]
        if t.lieu == MUR:
            for sens in (1, -1):
                etapes, k = [], t.pan
                while k != rang and len(etapes) < _UN_SUR:
                    sommet = pans[k].b if sens > 0 else pans[k].a
                    k = (k + sens) % n
                    if (pans[k].a if sens > 0 else pans[k].b) != sommet or self.pans[k] <= 0:
                        break
                    etapes.append((*sommet, RONDE, k))
                if k == rang and self.pans[t.pan] > 0:
                    return [(*pan.milieu, RONDE, rang), *reversed(etapes)]
        route = self._route(t, self._bout(pan.couloir))
        return None if route is None else [(*pan.milieu, RONDE, rang), *route]

    def _pied_du_pan(self, bataille, t, rang) -> tuple:
        """La place d'une troupe au pied d'un pan, à côté de celles qui y montent déjà."""
        pan = self.place.pans[rang]
        places = max(1, int(pan.longueur / self.r["front_au_mur_m"]))
        prises = {int(autre.u_du_pan * places) for autre in bataille.troupes
                  if autre is not t and autre.ordre == ESCALADER and autre.ocible == rang and autre.en_ordre and autre.u_du_pan is not None}
        libres = [k for k in range(places) if k not in prises] or list(range(places))
        ax, ay, bx, by = *pan.a, *pan.b
        def point(k):
            u = (k + _MOITIE) / places
            return ax + (bx - ax) * u + pan.pied[0] - pan.milieu[0], ay + (by - ay) * u + pan.pied[1] - pan.milieu[1]
        choix = min(libres, key=lambda k: (_ecart(t.x, t.y, *point(k)), k))
        t.u_du_pan = (choix + _MOITIE) / places
        return point(choix)

    def _route_de_l_ordre(self, bataille, t) -> list:
        """La route qu'un ordre demande ; vide quand on reste, et l'ordre tombe quand rien n'y mène."""
        ordre, route, t.but = t.ordre, None, None
        if ordre == TENIR:
            return []
        if ordre == AVANCER:
            t.but = self.lieu_du_point(t.ox, t.oy)
            route = self._route(t, t.but)
        elif ordre == SE_REPLIER:
            route = self._repli(bataille, t)
        elif ordre == GARNIR:
            route = [] if t.lieu == MUR and t.pan == t.ocible else self._vers_un_pan(t, t.ocible)
        elif ordre == ESCALADER:
            route = self._route(t, (DEHORS, *self._pied_du_pan(bataille, t, t.ocible)))
        elif ordre == ENFONCER:
            porte = self.place.portes[t.ocible]
            route = self._route(t, self._bout(porte.noeud) if porte.chateau else (DEHORS, *porte.seuil))
            if route and not porte.chateau:
                pres = self.r["porte_m"]
                route.insert(0, (porte.x + porte.nx * pres, porte.y + porte.ny * pres, HORS, self.r["porte_m"]))
        elif ordre == TIRER:
            route = self._approche_de_tir(bataille, t)
        elif ordre == CHARGER:
            route = self._vers_l_ennemi(t, bataille.troupes[t.ocible])
        if route is None:
            t.ordre, t.ocible, route = TENIR, None, []
        return route

    def _vers_l_ennemi(self, t, cible):
        t.ox, t.oy = cible.x, cible.y
        if cible.lieu == MUR and t.lieu == DEHORS:
            return None
        t.but = self.lieu_de(cible)
        return self._route(t, t.but)

    def _approche_de_tir(self, bataille, t):
        """Le chemin d'un tireur vers sa cible : rien si elle est à portée et en vue."""
        cible = t.ennemi if t.ocible is None else bataille.troupes[t.ocible]
        if cible is None or not cible.en_champ:
            t.ocible = None
            return []
        portee = bataille.regles.tir["portee_m"]
        dx, dy = cible.x - t.x, cible.y - t.y
        distance = math.sqrt(dx * dx + dy * dy)
        voulu = portee * self.r["tir_a_la_part_de_portee"]
        if t.lieu == MUR or distance <= voulu and self.se_voient(t, cible):
            return []
        if t.lieu == DEHORS and cible.lieu != DEDANS:
            part = 1.0 - max(voulu, _LOIN_DU_MUR_M) / distance if distance > voulu else 0.0
            return self._route(t, (DEHORS, t.x + dx * part, t.y + dy * part)) if part > 0 else []
        return self._vers_l_ennemi(t, cible)

    def _repli(self, bataille, t):
        """L'assaillant regagne le bord du champ derrière son camp ; le défenseur, le château, ou la place s'il ne se ferme pas."""
        if t.camp == _DEFENSEUR:
            # Qui fuit court à la place, où l'on se reprend, tant qu'elle n'est pas perdue.
            return self._route(t, self._bout(self.place.refuge if t.en_ordre or self.coeur_tenu_s else self.place.coeur))
        champ = bataille.champ
        demi_l, demi_p = champ.largeur_m * _MOITIE, champ.profondeur_m * _MOITIE
        # Le bord dans la direction du camp, ou dans la sienne s'il en est plus loin que du centre.
        x, y = (t.x, t.y) if t.lieu == DEHORS else self.camp
        norme = max(abs(x) / demi_l, abs(y) / demi_p) or 1.0
        bord = (DEHORS, x / norme, y / norme)
        sortie = None if t.entree is None else self._breches[t.entree]
        return self._route(t, bord, sortie) or []

    # --- Qui voit qui ---

    def se_voient(self, a, b) -> bool:
        """Vrai si un trait ou un coup va de l'un à l'autre : les maisons et les murs cachent."""
        la, lb = a.lieu, b.lieu
        if la == DEHORS:
            return lb != DEDANS
        if lb == DEHORS:
            return la == MUR
        if la == DEDANS:
            return (b.voie in self.place.se_voient[a.voie]) if lb == DEDANS else a.voie in self.couloirs[b.pan]
        return lb == DEDANS and b.voie in self.couloirs[a.pan]

    def _par_un_passage(self, a, b) -> bool:
        """Vrai si, l'un dehors et l'autre dedans, les deux sont devant le même passage."""
        if (a.lieu == DEHORS) == (b.lieu == DEHORS) or MUR in (a.lieu, b.lieu):
            return False
        return any(abs(t.x - p.x) < _PRES_D_UN_PASSAGE_M + t.demi_profondeur and abs(t.y - p.y) < _PRES_D_UN_PASSAGE_M + t.demi_profondeur
                   and abs(u.x - p.x) < _PRES_D_UN_PASSAGE_M + u.demi_profondeur and abs(u.y - p.y) < _PRES_D_UN_PASSAGE_M + u.demi_profondeur
                   for t, u in ((a, b),) for p in self.passages)

    def voisinage(self, bataille):
        """L'ennemi le plus proche que chacun voit, les couples qui peuvent se toucher, et les amis que la déroute
        d'une troupe ébranle."""
        assaillants, defenseurs = [], []
        for t in bataille.troupes:
            t.ennemi, t.distance = None, math.inf
            if t.en_champ:
                t.amis = []
                (defenseurs if t.camp else assaillants).append((t, t.x, t.y, t.lieu, t.voie, t.rayon, t.en_deroute))
        paires, couloirs, se_voient = [], self.couloirs, self.place.se_voient
        for a, ax, ay, ou, rue, marge, fuit in assaillants:
            marge += _MARGE_DES_PROCHES_M
            vues = se_voient[rue] if ou == DEDANS else ()
            proche, vu, passages = math.inf, None, self.passages
            for b, bx, by, la, sa_rue, rayon, l_autre_fuit in defenseurs:
                dx, dy = bx - ax, by - ay
                d2 = dx * dx + dy * dy
                rayon += marge
                pres = d2 < rayon * rayon
                if not pres and d2 >= proche and d2 >= b.distance:
                    continue
                # Qui se voit : ce que dit `se_voient`, sans un appel par couple ; l'assaillant n'est jamais sur un mur.
                if (la != DEDANS) if ou == DEHORS else (sa_rue in vues) if la == DEDANS else (la == MUR and rue in couloirs[b.pan]):
                    touche = ou == la
                else:
                    touche = pres and passages and self._par_un_passage(a, b)
                    if not touche:
                        continue
                if d2 < proche and not l_autre_fuit:
                    proche, vu = d2, b
                if d2 < b.distance and not fuit:
                    b.distance, b.ennemi = d2, a
                if pres and touche:
                    paires.append((a, b))
            a.distance, a.ennemi = proche, vu
        bataille.paires = paires
        large = bataille.regles.peur["rayon_des_amis_m"] + _MARGE_DES_PROCHES_M
        for camp in (assaillants, defenseurs):
            restent = [ligne[:_TROIS] for ligne in camp]
            while restent:
                a, x, y = restent.pop()
                amis = a.amis
                for b, bx, by in restent:
                    if -large < bx - x < large and -large < by - y < large:
                        amis.append(b)
                        b.amis.append(a)
        for t in bataille.troupes:
            # Une cible qui s'en va, ou un tireur à qui la sienne échappe : la route se refait.
            if t.ordre in (CHARGER, TIRER) and t.en_ordre and not t.melee:
                if t.ordre == CHARGER:
                    cible = bataille.troupes[t.ocible]
                    if not cible.en_champ:
                        t.ordre, t.ocible, t.route = TENIR, None, []
                    elif t.route is not None and (_ecart(cible.x, cible.y, t.ox, t.oy) > _CIBLE_BOUGEE_M
                                                  or not t.route and t.lieu == DEDANS and cible.lieu == DEDANS):
                        # Elle a bougé, ou l'un des siens barrait la rue.
                        t.route = None
                elif t.lieu != MUR:
                    t.route = None

    # --- Les contacts ---

    def contacts(self, bataille, contact) -> list:
        """Les contacts du pas : dehors et dans les rues, ceux du champ ; aux échelles, aux portes et au pied des
        escaliers, ceux que les murs donnent."""
        liste = contacts_des_rectangles(bataille, contact) if bataille.paires else []
        if self.submerges or self.coeur_tenu_s >= self.r["coeur_a_tenir_s"]:
            self._perdre_courage(bataille)
        a_l_ouvrage = [t for t in self.assaillants if t.route == [] and (t.echelles or t.ordre == ENFONCER or t.ordre == CHARGER and t.lieu == DEDANS)
                       and t.en_ordre]
        if a_l_ouvrage:
            garde = {}
            for t in self.defenseurs:
                if t.lieu == MUR and t.en_ordre:
                    garde.setdefault(t.pan, []).append(t)
            if garde:
                self._aux_murs(bataille, a_l_ouvrage, garde, liste)
        return liste

    def _aux_murs(self, bataille, a_l_ouvrage, garde, liste):
        r, frappent = self.r, bataille.regles.troupes["rangs_qui_frappent"]
        aux_echelles = {}
        for t in a_l_ouvrage:
            if t.echelles:
                aux_echelles[t.ocible] = aux_echelles.get(t.ocible, 0) + t.echelles
        for t in a_l_ouvrage:
            if t.echelles:
                gardes = garde.get(t.ocible)
                if not gardes:
                    continue
                d = min(gardes, key=lambda g: (_ecart(g.x, g.y, t.x, t.y), g.identifiant))
                # En haut de chaque échelle, un homme contre deux ; ceux qui ont passé le parapet se battent d'égal à égal.
                passes = t.franchis / t.hommes
                part = min(1.0, sum(g.hommes for g in gardes) / (r["defenseurs_par_echelle"] * aux_echelles[t.ocible]))
                monte = t.echelles + t.franchis * _MOITIE
                tient = r["defenseurs_par_echelle"] * t.echelles * part + t.franchis * _MOITIE
                tours = self.place.pans[t.ocible].tours
                d.avantage = r["acharnement"] * (1.0 + (r["avantage_du_parapet"] + r["avantage_d_une_tour"] * tours) * (1.0 - passes))
                t.avantage = r["acharnement"] * (r["coup_a_l_echelle"] + (1.0 - r["coup_a_l_echelle"]) * passes)
                self._opposer(liste, frappent, t, d, monte, tient)
            elif t.ordre == ENFONCER:
                porte = self.place.portes[t.ocible]
                gardes = [d for pan in porte.pans for d in garde.get(pan, ())]
                # Au-dessus d'une porte, il n'y a de place que pour quelques hommes, d'où qu'ils viennent.
                part = min(1.0, r["defenseurs_a_la_porte"] / max(1, sum(d.hommes for d in gardes)))
                for d in gardes:
                    d.avantage = r["acharnement"] * (1.0 + r["avantage_du_parapet"] + (r["avantage_d_une_tour"] if porte.tour else 0.0))
                    self._opposer(liste, frappent, t, d, 0.0, d.hommes * part)
            else:
                cible = bataille.troupes[t.ocible]
                if cible.lieu == MUR and cible.en_ordre and t.voie in self.couloirs[cible.pan]:
                    hommes = r["front_aux_escaliers"]
                    self._opposer(liste, frappent, t, cible, hommes, hommes, DOS if cible.melee or cible.pan in aux_echelles else FRONT)

    @staticmethod
    def _opposer(liste, frappent, t, d, hommes_de_t, hommes_de_d, cote_de_d=FRONT):
        """Un contact qui oppose tant d'hommes à tant d'autres, sans que l'un pousse l'autre."""
        t.ancree = d.ancree = True
        liste.append((t, d, FRONT, hommes_de_t * t.espacement / frappent[t.arme], cote_de_d, hommes_de_d * d.espacement / frappent[d.arme]))

    # --- La marche ---

    def marcher(self, bataille):
        """La marche de chacun le long de sa route, d'après l'état du début du pas."""
        r = bataille.regles
        contact, rotation = r.melee["contact_m"] * _MOITIE, r.marche["rotation_par_s"] * self.pas_s
        rotation = min(1.0, rotation)
        for t in bataille.troupes:
            if not t.en_champ:
                continue
            t.nx, t.ny, t.pas_m, t.allure = t.x, t.y, 0.0, IMMOBILE
            if t.lieu == MUR and t.route == [] and not t.en_deroute:
                # Au repos ou au contact sur son pan, on regarde le dehors.
                t.nfx, t.nfy, t.px, t.py = t.fx, t.fy, 0.0, 0.0
                continue
            deroute, face = t.en_deroute, None
            if deroute:
                if t.route is None:
                    t.route = self._repli(bataille, t) or []
            elif t.melee and t.ordre != SE_REPLIER:
                self._sous_la_poussee(t)
                if not t.de_front:
                    autre = bataille.troupes[t.adversaire]
                    pivoter(t, autre.x - t.x, autre.y - t.y, rotation)
                else:
                    t.nfx, t.nfy = t.fx, t.fy
                continue
            elif t.route is None:
                t.route = self._route_de_l_ordre(bataille, t)
                if not t.route:
                    self._arriver(bataille, t)
            t.px = t.py = 0.0
            if t.route:
                face = self._suivre(bataille, t, contact)
            else:
                face = self._face_au_repos(bataille, t)
            if face is None:
                t.nfx, t.nfy = t.fx, t.fy
            elif t.route and (t.lieu != DEHORS or face[0] * t.fx + face[1] * t.fy > _DROIT_DEVANT):
                t.nfx, t.nfy = face
            else:
                pivoter(t, *face, rotation)

    def _sous_la_poussee(self, t):
        """Au contact dans une rue, on ne recule et n'avance que le long d'elle."""
        if t.ancree or t.lieu == MUR:
            t.px = t.py = 0.0
        elif t.lieu == DEDANS and (t.px or t.py):
            voie = self.place.voies[t.voie]
            t.nx, t.ny = voie.point(voie.abscisse(t.x + t.px, t.y + t.py)[1])
            t.px = t.py = 0.0

    def _face_au_repos(self, bataille, t):
        """Où regarde une troupe arrêtée hors des murs : le mur au pied d'une échelle, la porte, sinon l'ennemi."""
        if t.ordre == ESCALADER:
            pan = self.place.pans[t.ocible]
            return -pan.nx, -pan.ny
        if t.ordre == ENFONCER:
            porte = self.place.portes[t.ocible]
            return -porte.nx, -porte.ny
        if t.ordre == TIRER and t.ocible is not None:
            cible = bataille.troupes[t.ocible]
            return cible.x - t.x, cible.y - t.y
        if t.oface is not None:
            return t.oface
        return None if t.ennemi is None else (t.ennemi.x - t.x, t.ennemi.y - t.y)

    def _suivre(self, bataille, t, contact):
        """Avance le long de la route et rend la face de la marche."""
        route, r = t.route, bataille.regles
        bx, by, voie, large = route[-1]
        if voie != t.voie or voie == RONDE and large != t.pan:
            self._entrer(t, voie, large)
        dx, dy = bx - t.x, by - t.y
        premiere = math.sqrt(dx * dx + dy * dy)
        k = len(route) - 1
        while premiere < _PAS_QUI_TOURNE_M and k:
            k -= 1
            dx, dy = route[k][0] - t.x, route[k][1] - t.y
            premiere = math.sqrt(dx * dx + dy * dy)
        if premiere:
            dx, dy = dx / premiere, dy / premiere
        if t.en_deroute:
            allure = DEROUTE
        elif t.ordre in (CHARGER, ESCALADER) and self._reste(t, r.charge["course_sur_les_derniers_m"]):
            allure = CHARGE
        else:
            allure = MARCHE
        longueur = allonge(bataille, t, allure, dx, dy)
        if allure == MARCHE:
            longueur *= self.r["allure_pressee"]
        if not t.en_deroute:
            for ecart, ux, uy, autre in t.bornes:
                if dx * ux + dy * uy > 0:
                    libre = (ecart - contact) * (_MOITIE if autre.en_marche else 1.0)
                    if libre < longueur:
                        longueur = max(0.0, libre)
            longueur, devant = self._derriere_les_siens(t, dx, dy, longueur, t.lieu == DEDANS or large)
            if devant is not None and longueur < _ARRIVE_M:
                if devant.melee:
                    if t.lieu == DEDANS and self._contourner(bataille, t):
                        return None
                elif not devant.en_marche:
                    # Un des siens tient déjà le but : on s'arrête derrière lui.
                    t.route = []
                    self._arriver(bataille, t)
                    return None
        x, y, reste = t.x, t.y, longueur
        while route:
            bx, by, voie, large = route[-1]
            if voie != t.voie or voie == RONDE and large != t.pan:
                self._entrer(t, voie, large)
            ex, ey = bx - x, by - y
            d = math.sqrt(ex * ex + ey * ey)
            if d > reste:
                x, y = x + ex * reste / d, y + ey * reste / d
                break
            x, y, reste = bx, by, reste - d
            route.pop()
        t.nx, t.ny, t.pas_m, t.allure = x, y, longueur, allure
        if not route:
            self._arriver(bataille, t)
        if t.lieu == MUR:
            pan = self.place.pans[t.pan]
            return pan.nx, pan.ny
        return (dx, dy) if premiere else None

    def _reste(self, t, metres) -> bool:
        """Vrai si la route finit à moins de tant de mètres."""
        x, y, total = t.x, t.y, 0.0
        for bx, by, _v, _l in reversed(t.route):
            total += _ecart(x, y, bx, by)
            if total >= metres:
                return False
            x, y = bx, by
        return True

    def _derriere_les_siens(self, t, dx, dy, longueur, en_colonne) -> tuple:
        """`(ce qu'on avance, qui l'on suit)`. Partout, on marche derrière les siens qui vont du même pas ; dans une rue
        ou un passage, on attend aussi derrière ceux qui se battent, ou qui tiennent déjà le but."""
        fin, devant = t.route[0], None
        x, y, lieu, demi_profondeur, demi_front = t.x, t.y, t.lieu, t.demi_profondeur, t.demi_front
        for ami in t.amis:
            if ami.lieu != lieu or ami.en_deroute or not ami.en_champ:
                continue
            ax, ay = ami.x - x, ami.y - y
            long = ax * dx + ay * dy
            serres = demi_profondeur + ami.demi_profondeur
            if long > longueur + serres or long < -_COTE_A_COTE_M or long <= _COTE_A_COTE_M and ami.identifiant > t.identifiant:
                continue
            travers = ax * dy - ay * dx
            if (travers if travers > 0 else -travers) > ami.demi_front + demi_front:
                continue
            if ami.en_marche and ami.fx * dx + ami.fy * dy > 0 or en_colonne and (
                    ami.melee or _ecart(ami.x, ami.y, fin[0], fin[1]) < serres):
                libre = max(0.0, long - serres)
                if libre < longueur:
                    longueur, devant = libre, ami
        return longueur, devant

    def _contourner(self, bataille, t) -> bool:
        """Qui attend depuis trop longtemps derrière les siens fait demi-tour et prend un autre chemin, sans les rues où
        l'on se bat."""
        t.attente += self.pas_s
        if t.attente < self.r["attente_s"]:
            return False
        t.attente = 0.0
        if t.but is None or t.but[0] == DEHORS:
            return False
        prises = frozenset(a.voie for a in t.amis if a.melee and a.lieu == DEDANS)
        prises |= frozenset(e.voie for e in bataille.troupes if e.camp != t.camp and e.en_ordre and e.lieu == DEDANS)
        voie, but, bout = self.place.voies[t.voie], *t.but[1:]
        s = voie.abscisse(t.x, t.y)[1]
        (ax, ay), (bx, by) = voie.point(s - _ARRIVE_M), voie.point(s + _ARRIVE_M)
        derriere = voie.i if (bx - ax) * t.fx + (by - ay) * t.fy > 0 else voie.j
        etapes = self.place.demi_tour(voie, s, derriere, but, bout, prises | self._voies_fermees(t.camp))
        if etapes is None:
            return False
        route = self._en_colonne(etapes)
        route.reverse()
        if _longueur(t, route) > self.r["detour_au_plus"] * (_longueur(t, t.route) + _LOIN_DU_MUR_M):
            return False
        t.route = route
        return True

    def _entrer(self, t, voie, large):
        """Change de lieu ou de rue : la colonne prend la largeur du passage."""
        if voie == RONDE:
            pan = self.place.pans[large]
            t.lieu, t.voie, t.pan, t.etendue, t.fx, t.fy = MUR, RONDE, large, pan.longueur, pan.nx, pan.ny
            t.former()
            return
        t.lieu, t.voie, t.pan, t.etendue = (DEHORS if voie == HORS else DEDANS), voie, None, 0.0
        t.colonne = self.r["colonne_au_plus_m"] if large else 0.0
        files = t.files_au_depart if not large else max(1, min(t.files_au_depart, int(large / t.espacement)))
        if files != t.files:
            t.files = files
        t.former()

    def _arriver(self, bataille, t):
        """Au bout de la route : on garnit le pan, on dresse les échelles, ou l'on reprend son front."""
        if t.en_deroute:
            return
        if t.ordre == GARNIR and t.lieu == MUR:
            t.nx, t.ny = t.x, t.y
            t.route = []
            self._partager_le_pan(bataille, t)
        elif t.ordre == ESCALADER:
            r = self.r
            voulues = max(1, min(int(r["front_au_mur_m"] / r["metres_par_echelle"]), t.hommes))
            deja = max(0, self.au_pied[t.ocible] - sum(a.echelles for a in self.assaillants if a.ocible == t.ocible))
            neuves = min(self.echelles, max(0, voulues - deja))
            self.echelles -= neuves
            self.au_pied[t.ocible] += neuves
            t.echelles, t.franchis = min(voulues, deja + neuves), 0.0
            if not t.echelles:
                t.ordre, t.ocible = TENIR, None
        elif t.ordre == AVANCER:
            if t.lieu == DEHORS:
                former_au_front(t)
            t.ofront = None

    def _partager_le_pan(self, bataille, t):
        """Qui arrive sur un pan le partage avec ceux qui y sont."""
        pan = self.place.pans[t.pan]
        ensemble = [a for a in bataille.troupes if a.lieu == MUR and a.pan == t.pan and a.en_ordre and (a is t or not a.route)]
        for i, a in enumerate(ensemble):
            u = (i + _MOITIE) / len(ensemble)
            a.x, a.y = pan.a[0] + (pan.b[0] - pan.a[0]) * u, pan.a[1] + (pan.b[1] - pan.a[1]) * u
            a.nx, a.ny, a.etendue = a.x, a.y, pan.longueur / len(ensemble)
            a.former()
            a_sa_hauteur(bataille, a)

    # --- Le tir ---

    def cible_du_tir(self, bataille, t):
        """Celle que l'ordre nomme si elle est en vue et à portée, sinon l'ennemi en vue le plus proche."""
        portee = bataille.regles.tir["portee_m"]
        if t.ordre == TIRER and t.ocible is not None:
            cible = bataille.troupes[t.ocible]
            dx, dy = cible.x - t.x, cible.y - t.y
            if cible.en_champ and dx * dx + dy * dy <= portee * portee and self.se_voient(t, cible):
                return cible
        return t.ennemi if t.ennemi is not None and t.ennemi.en_champ else None

    def abri(self, t, cible) -> float:
        """Ce que les créneaux laissent passer, et ce que les tours ajoutent aux traits du mur."""
        if cible.lieu == MUR and t.lieu == DEHORS:
            return 1.0 - self.r["couverture_des_creneaux"]
        if t.lieu == MUR:
            return 1.0 + self.r["traits_d_une_tour"] * self.place.pans[t.pan].tours
        return 1.0

    # --- Ce que le pas change à la place ---

    def apres(self, bataille, faits):
        """Les échelles montent, le bélier frappe, les machines tirent, les maisons brûlent, le cœur change de mains."""
        r, dt = self.r, self.pas_s
        dedans = []
        if self.perces:
            for t in self.defenseurs:
                if t.lieu == MUR and self.pans[t.pan] <= 0 and t.en_ordre and t.route == []:
                    # Le pan s'est écroulé sous elle.
                    t.route = self._route(t, self._bout(self.place.pans[t.pan].couloir))
                    t.ordre, t.ocible = TENIR, None
        for t in self.assaillants:
            if t.en_deroute or not t.en_champ:
                t.echelles, t.franchis = 0, 0.0
                continue
            if t.echelles and not t.melee:
                self._monter(bataille, t, r, dt, faits)
            elif t.ordre == ENFONCER and t.route == []:
                self._enfoncer(bataille, t, r, dt, faits)
            if t.lieu == DEDANS:
                dedans.append(t)
        if self.machines and not bataille.pas % r["machine_tire_tous_les_pas"]:
            self._tirer_des_machines(bataille, r, faits)
        if dedans:
            self._dans_la_ville(bataille, dedans, r, dt, faits)

    def _monter(self, bataille, t, r, dt, faits):
        """Personne en haut : les échelles passent leurs hommes l'un après l'autre."""
        t.franchis += t.echelles * r["hommes_par_echelle_et_s"] * dt
        if t.franchis < t.hommes:
            return
        rang = t.ocible
        pan = self.place.pans[rang]
        voie = self.place.voies[self.place.voisins[pan.couloir][0][-1]]
        faits.append(("escalade", t.identifiant, rang, t.hommes))
        t.entree, t.echelles, t.franchis = rang, 0, 0.0
        t.ordre, t.ocible, t.route, t.u_du_pan = TENIR, None, [], None
        self._dans_la_voie(t, voie)
        t.x, t.y = self.place.noeuds[pan.couloir]
        a_sa_hauteur(bataille, t)

    def _enfoncer(self, bataille, t, r, dt, faits):
        rang = t.ocible
        if self.portes[rang] <= 0 or self.ouvertes[rang]:
            t.ordre, t.ocible = TENIR, None
            return
        # Une troupe au bélier par porte, tant qu'il y en a, et une autre à la hache : il n'y a pas de place pour plus.
        portes = [a.ocible for a in bataille.troupes[:t.identifiant] if a.ordre == ENFONCER and a.route == [] and a.en_ordre and not a.camp]
        if portes.count(rang) > 1:
            return
        au_belier = rang not in portes and len(set(portes)) < self.beliers
        effort = min(t.hommes, r["hommes_au_belier"]) * dt * (1.0 if au_belier else r["aux_haches"])
        self.portes[rang] = user(self.portes[rang], effort / (r["porte_resiste"] * _force_d_une_porte(self.place, rang, r)))
        if not self.portes[rang]:
            faits.append(("porte_brisee", t.identifiant, rang, 0))
            t.ordre, t.ocible = TENIR, None
            self._ouvrir()

    def _tirer_des_machines(self, bataille, r, faits):
        """Chaque machine bat son pan : la pierre s'use, et qui se tient dessus paie."""
        for rang in self.machines:
            if self.pans[rang] <= 0:
                continue
            for t in bataille.troupes:
                if t.lieu == MUR and t.pan == rang and t.en_ordre:
                    t.reste_pertes += r["machine_tue"]
                    t.peur = min(1.0, t.peur + r["machine_effraie"] / t.courage)
            self.battre(rang, r["machine_use"], faits)

    def battre(self, rang, part, faits):
        """Ôte cette part à un pan ; vide, il tombe d'un bloc."""
        self.pans[rang] = user(self.pans[rang], part)
        if not self.pans[rang]:
            faits.append(("breche", None, rang, 0))
            self._ouvrir()

    def _dans_la_ville(self, bataille, dedans, r, dt, faits):
        place = self.place
        defenseurs = [t for t in self.defenseurs if t.en_ordre]
        libres = [t for t in dedans if not t.melee]
        aux_rues = [t for t in defenseurs if t.lieu == DEDANS]
        # Qui arrive au dos d'une porte sans personne pour la garder l'ouvre aux siens.
        pres = r["pres_d_une_porte_m"]
        for p in self._tous:
            if self.portes[p.rang] <= 0 or self.ouvertes[p.rang]:
                continue
            noeud = place.noeuds[p.noeud]
            if _un_est_pres(libres, noeud, pres) and not _un_est_pres(aux_rues, noeud, pres):
                self.ouvre_s[p.rang] += dt
                if self.ouvre_s[p.rang] >= r["ouvrir_une_porte_s"]:
                    self.ouvertes[p.rang] = True
                    faits.append(("porte_ouverte", None, p.rang, 0))
                    self._ouvrir()
        # Le feu : chaque troupe libre met la torche aux maisons de sa rue.
        if self.debout:
            for t in libres:
                t.torche += r["maisons_brulees_par_s"] * dt
                if t.torche >= 1:
                    t.torche -= 1.0
                    self._bruler(t, r["torche_m"], faits)
        # Le cœur : tenu assez longtemps par assez d'hommes, il fait perdre courage à qui n'est pas derrière la porte du château.
        clos, entres = self.chateau_clos(), sum(t.hommes for t in dedans)
        tiennent = sum(t.hommes for t in defenseurs if not (clos and self.au_chateau(t)))
        rayon, coeur = place.demi_place + pres, place.noeuds[place.coeur]
        if entres >= r["coeur_tenu_a"] * tiennent and _un_est_pres(libres, coeur, rayon) and not _un_est_pres(aux_rues, coeur, rayon):
            self.coeur_tenu_s += dt
        else:
            self.coeur_tenu_s = 0.0
        self.submerges = entres > r["submerges_a"] * tiennent or tiennent < r["garnison_brisee_a"] * self.garnison

    def _perdre_courage(self, bataille):
        """La ville est perdue : qui n'est pas derrière la porte close du château s'effraie à chaque pas."""
        clos, peur = self.chateau_clos(), self.r["peur_du_coeur_par_s"] * self.pas_s
        for t in self.defenseurs:
            if t.en_ordre and not (clos and self.au_chateau(t)):
                t.dpeur += peur

    def au_chateau(self, t) -> bool:
        return t.lieu == DEDANS and self.place.au_chateau(t.voie, t.x, t.y)

    def _bruler(self, t, rayon, faits):
        maisons, x, y = self.place.maisons, t.x, t.y
        proches = [lot for lot in self.debout if -rayon <= maisons[lot][0] - x <= rayon and -rayon <= maisons[lot][-1] - y <= rayon]
        proche = min(((_ecart(x, y, *maisons[lot]), lot) for lot in proches), default=None)
        if proche is not None and proche[0] <= rayon:
            del self.debout[proche[1]]
            self.brulees.append(proche[1])
            faits.append(("feu", t.identifiant, proche[1], 0))

    # --- La fin et le document ---

    def en_document(self, champ) -> dict:
        """Le pan devant lequel l'assiégeant campe, celui devant lequel il s'est rangé, ce qu'il avait bâti, tous les combien de pas ses
        machines tirent, et combien de temps il doit tenir le cœur de la place."""
        moyens = self.moyens
        return {"camp": cote_du_camp(self.place, champ, self.r), "cote": self.cote, "echelles": moyens.echelles, "beliers": moyens.beliers, "machines": list(moyens.machines),
                "machine_tire_tous_les_pas": self.r["machine_tire_tous_les_pas"], "coeur_a_tenir_s": self.r["coeur_a_tenir_s"]}

    def photo(self, bataille) -> tuple:
        """`(l'état de la place, où est chaque troupe)`, prêts à servir : seuls les pans et les portes abîmés y sont."""
        etat = {"degats": [[genre, rang, _reste_servi(reste)] for genre, rang, reste in self.degats()],
                "ouvertes": [rang for rang, ouverte in enumerate(self.ouvertes) if ouverte],
                "echelles": self.echelles, "brulees": len(self.brulees), "coeur_tenu_s": round(self.coeur_tenu_s)}
        return etat, tuple({"lieu": t.lieu, "voie": t.voie if t.lieu == DEDANS else None, "pan": self._pan_de(t),
                            "echelles": t.echelles, "franchis": int(t.franchis)} for t in bataille.troupes)

    @staticmethod
    def _pan_de(t):
        """Le pan sur lequel une troupe se tient, ou au pied duquel elle a dressé ses échelles."""
        return t.pan if t.lieu == MUR else t.ocible if t.echelles else None

    def sortir(self, bataille, t) -> bool:
        """Vrai quand un assaillant a gagné le bord du champ. Un défenseur ne quitte pas sa ville : rattrapé au bout de sa
        fuite, il jette ses armes et se cache dans les maisons."""
        if t.camp == _DEFENSEUR:
            return t.en_deroute and t.melee and t.route == []
        champ = bataille.champ
        return abs(t.x) >= champ.largeur_m * _MOITIE - _ARRIVE_M or abs(t.y) >= champ.profondeur_m * _MOITIE - _ARRIVE_M

    def degats(self) -> tuple:
        """Ce que l'assaut a changé aux pans et aux portes, `((genre, rang, ce qu'il en reste), …)`."""
        if not self.muree:
            return tuple((PORTE, p.rang, reste) for p, reste in zip(self.place.portes, self.portes) if p.chateau and reste < 1)
        return (*((PAN, rang, reste) for rang, reste in enumerate(self.pans) if reste < 1),
                *((PORTE, rang, reste) for rang, reste in enumerate(self.portes) if reste < 1))
