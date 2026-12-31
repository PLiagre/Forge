"""La place d'un assaut (`sim/place.py`) : le tracé des villes sans site, leurs murs, leurs rues et leurs portes.

Une troupe marche sur ce que cette place dit : une rue qui n'aboutit pas, un passage qui traverse une maison ou un
chemin de dehors qui coupe la ville se verraient à l'écran et fausseraient l'assaut.
"""
import math
from functools import lru_cache

import pytest

from sim import place as P, siege as S
from sim.site1400 import site_de
from sim.tests.assauts_a_la_main import CHAMBERY, chambery, ville
from sim.world import World


@lru_cache(maxsize=None)
def monde():
    return World.charger(rng_seed=0)


@lru_cache(maxsize=None)
def places_du_monde() -> tuple:
    """Une ville sur quatre, telle que le monde la tient, et la seule qui soit dessinée."""
    bourgs = [c for c in sorted(monde().cells) if monde().populations_bourg_amorcage.get(c, 0) > 0 and c != CHAMBERY]
    assert len(bourgs) > 400
    return tuple(P.dresser(S.entree_de(monde(), cell)) for cell in (*bourgs[::4], CHAMBERY))


def _points(place):
    return [p for voie in place.voies for p in voie.points]


# --- Le tracé d'une ville sans site -------------------------------------------------------

def test_le_meme_lieu_et_les_memes_habitants_rendent_le_meme_trace_et_plus_d_habitants_un_plus_grand():
    assert P.tracer_une_ville(1234, 6000) == P.tracer_une_ville(1234, 6000) != P.tracer_une_ville(1235, 6000)
    murs = [P.dresser(ville(1234, habitants)).longueur_des_murs for habitants in (500, 2000, 6000, 20000, 60000)]
    assert murs == sorted(murs) and murs[-1] > 2 * murs[1]
    portes = [len(P.tracer_une_ville(1234, habitants)[1]) for habitants in (500, 2000, 6000, 20000, 60000)]
    assert portes[0] == 2 and portes == sorted(portes) and portes[-1] == 5
    # Le contour tient les habitants à la densité dite, à l'irrégularité du tour près.
    contour, _portes = P.tracer_une_ville(1234, 20000)
    assert 20000 / (P.aire_signee(contour) / 10000) == pytest.approx(P.HABITANTS_PAR_HA, rel=0.12)


def test_un_mur_a_ses_tours_aux_sommets_et_une_porte_nue_n_en_a_pas():
    avec, sans = P.dresser(ville(77, 9000)), P.dresser(ville(77, 9000, tours=False))
    assert {p.tours for p in avec.pans} == {2} and {p.tours for p in sans.pans} == {0}
    x, y = (round(v, 1) for v in avec.pans[4].milieu)
    percee = P.dresser(ville(77, 9000, portes_en_plus=((x, y, False),)))
    # La poterne coupe un pan en deux ; de ce côté-là, plus de tour.
    assert len(percee.pans) == len(avec.pans) + 1 and sorted(p.tours for p in percee.pans)[:3] == [1, 1, 2]
    poterne = percee.portes[-1]
    assert not poterne.tour and len(poterne.pans) == 2 and math.dist((poterne.x, poterne.y), (x, y)) < 1
    ouverte = P.dresser(ville(77, 9000, muree=False))
    assert ouverte.longueur_des_murs == 0 and {p.tours for p in ouverte.pans} == {0} and avec.longueur_des_murs > 1000


# --- Toutes les villes du monde -------------------------------------------------------------

def test_chaque_ville_du_monde_se_dresse_et_toutes_ses_rues_menent_a_la_place():
    vues = places_du_monde()
    assert len(vues) > 100 and sum(p.entree.muree for p in vues) > 50 and any(not p.entree.muree for p in vues)
    for place in vues:
        distances = place.arbre(place.coeur)[0]
        assert max(distances) < math.inf, place.entree.cell_id
        assert len([p for p in place.portes if not p.chateau]) >= 2 and all(p.pans or p.chateau for p in place.portes)
        assert all(voie.longueur > 0 for voie in place.voies) and any(p.abordable for p in place.pans)
        # Les rues restent dans la ville : au bord, on s'arrête au couloir.
        assert all(P.contient(place.cloture, x, y) or min(math.dist((x, y), (p.x, p.y)) for p in place.portes) < 1
                   for x, y in _points(place)), place.entree.cell_id
        couloirs = [voie for voie in place.voies if voie.genre == P.COULOIR]
        assert not [v.rang for v in couloirs if any(place.barre(a, b) for a, b in zip(v.points, v.points[1:]))], place.entree.cell_id


def test_dehors_on_fait_le_tour_de_la_ville_sans_la_traverser():
    for place in places_du_monde()[::3]:
        loin = place.rayon + 120
        points = [(loin * math.cos(k * math.pi / 4), loin * math.sin(k * math.pi / 4)) for k in range(8)]
        for a in points[:4]:
            for b in points:
                if a == b:
                    continue
                route = place.route_dehors(a, b)
                assert route[-1] == b
                assert not any(place.barre(p, q) for p, q in zip((a, *route), route)), (place.entree.cell_id, a, b)
        # D'un bord à l'autre, il a bien fallu un détour.
        assert len(place.route_dehors(points[0], points[4])) > 1


def test_les_routes_du_dedans_se_suivent_sans_saut():
    place = P.dresser(ville(4021, 12000))
    for voie in place.voies[::5]:
        for noeud in range(0, len(place.noeuds), 7):
            route = place.route_dedans(voie, voie.longueur / 3, noeud)
            suite = [voie.point(voie.longueur / 3), *((x, y) for x, y, _voie in route)]
            assert suite[-1] == pytest.approx(place.noeuds[noeud])
            longueur = sum(math.dist(a, b) for a, b in zip(suite, suite[1:]))
            assert longueur == pytest.approx(place.distance_dedans(voie, voie.longueur / 3, noeud), rel=1e-6, abs=1e-6)


# --- Chambéry, sur son site --------------------------------------------------------------------

def test_chambery_se_dresse_avec_ses_portes_son_rocher_et_son_chateau():
    place = P.dresser(chambery(1, 5))
    assert [p.nom for p in place.portes] == ["Porte du pont", "Porte de Montmélian", "Porte Reine", "Porte du château"]
    assert [p.chateau for p in place.portes] == [False, False, False, True]
    document = site_de(CHAMBERY).document["enceintes"][0]
    assert place.longueur_des_murs == pytest.approx(sum(
        math.dist(a, b) for a, b in zip(document["contour"], document["contour"][1:])), rel=0.01)
    # Le rocher ferme le tour à l'ouest : il est du contour, et n'a pas de pan.
    assert len(place.cloture) > len(place.pans) + 1
    assert place.noeuds[place.coeur] == (0.0, 0.0) and place.refuge != place.coeur
    # Dans la cour, on est derrière la porte du château ; sur la place, non.
    cour, autre = place.noeuds[place.refuge], place.noeuds[place.coeur]
    voie_de = lambda point: place.voie_proche(*point)[1].rang
    assert place.au_chateau(voie_de(cour), *cour) and not place.au_chateau(voie_de(autre), *autre)
    assert P.dresser(chambery(1, 0)).refuge == P.dresser(chambery(1, 0)).coeur
    assert P.dresser(chambery(2, 5)).longueur_des_murs > place.longueur_des_murs


@pytest.mark.parametrize("enceinte", [1, 2])
def test_nul_couloir_ne_traverse_une_maison_de_chambery(enceinte):
    """Le long du mur, une troupe passe où nulle maison ne se bâtit ; les rues, elles, sont celles du site."""
    place = P.dresser(chambery(enceinte, 5))
    assert max(place.arbre(place.coeur)[0]) < math.inf
    couloirs = [voie for voie in place.voies if voie.genre == P.COULOIR]
    assert len(couloirs) > 20
    traverses = [voie.rang for voie in couloirs
                 if any(P._traverse(a, b, P._emprises(CHAMBERY)) for a, b in zip(voie.points, voie.points[1:]))]
    assert traverses == []


def _coins(maison, rogne=0.0):
    """Les quatre coins d'une maison servie, `rogne` mètres en moins de chaque côté."""
    x, y, ux, uy, facade, profondeur, _ = maison
    a, b = facade / 2 - rogne, profondeur / 2 - rogne
    return [(x + ux * s * a - uy * t * b, y + uy * s * a + ux * t * b) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _bande(a, b, largeur):
    """Les quatre coins d'un bout de rue."""
    d = math.dist(a, b)
    nx, ny = -(b[1] - a[1]) / d * largeur / 2, (b[0] - a[0]) / d * largeur / 2
    return [(a[0] - nx, a[1] - ny), (b[0] - nx, b[1] - ny), (b[0] + nx, b[1] + ny), (a[0] + nx, a[1] + ny)]


def _se_touchent(un, autre):
    """Vrai si aucun côté de deux quadrilatères ne passe entre eux."""
    for (x1, y1), (x2, y2) in [(q[i - 1], q[i]) for q in (un, autre) for i in range(4)]:
        ici, la = ([(y2 - y1) * x - (x2 - x1) * y for x, y in q] for q in (un, autre))
        if max(ici) <= min(la) or max(la) <= min(ici):
            return False
    return True


def test_la_place_se_sert_entiere_et_ses_maisons_ne_se_chevauchent_pas():
    place = P.dresser(ville(4021, 12000))
    document = place.en_document((("pan", 3, 0.0), ("porte", 0, 0.5)), ())
    assert document["muree"] and not document["dessinee"] and document["degats"] == [["pan", 3, 0.0], ["porte", 0, 0.5]]
    assert [p["pan"] for p in document["pans"]] == list(range(len(place.pans)))
    assert {v["genre"] for v in document["voies"]} <= set(P.GENRES)
    maisons = document["maisons"]
    assert len(maisons) > 300 and maisons == place.en_document((), ())["maisons"]
    assert all(P.contient(place.cloture, x, y) for x, y, *_ in maisons)
    # Aucune ne mord sur une rue, et deux voisines n'ont en commun qu'un mur : un mètre au plus, d'un coin à l'autre.
    for i, maison in enumerate(maisons):
        assert not any(_se_touchent(_coins(maison), _bande(a, b, voie.largeur - 0.1)) for voie in place.voies
                       for a, b in zip(voie.points, voie.points[1:]))
        assert not any(_se_touchent(_coins(maison), _coins(autre, 1.05)) for autre in maisons[:i]
                       if math.dist(maison[:2], autre[:2]) < 13)
    # Une bataille sert la place à chaque pas : ses maisons ne se retracent pas, et vider la réponse n'y touche pas.
    assert all(a is b for a, b in zip(maisons, P.dresser(place.entree).en_document((), ())["maisons"], strict=True))
    place.en_document((), ())["maisons"].clear()
    assert place.en_document((), ())["maisons"] == maisons
    # Chambéry sert ses lots debout, pas des maisons tracées.
    assert P.dresser(chambery()).en_document((), (4, 9))["maisons"] == [4, 9]
