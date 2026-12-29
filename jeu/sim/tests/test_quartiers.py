"""Le plan compte (`sim/quartiers.py`, `data/quartiers.toml`) : l'eau, la foule, le feu, la fièvre et les chemins.

- Les données : des chiffres positifs, des parts entre 0 et 1, un mot par degré.
- L'eau : chacun boit au plus près ; ce qu'on jette autour d'un puits le salit, et la rivière l'emporte vers l'aval.
- Le feu : la chance annoncée à chaque maison est exactement celle des feux qui courent, sur tous les départs et tous les
  vents ; l'ardoise, une cour et un puits la baissent.
- Ce qu'ils font au monde : un feu emporte des maisons, des biens et du grain, une fièvre couche ceux qui boivent à la même
  eau, et l'un comme l'autre tue autant qu'il le dit.
- Deux plans aux mêmes maisons : le bon et le mauvais ne promettent ni ne donnent la même ville.
- Avant de bâtir : le devis annonce ce que la place vaudra, et c'est ce qu'elle vaut une fois bâtie.
- L'IA relève ses ruines et creuse des puits, par les gestes du joueur, jusqu'à ce qu'il n'en faille plus.
"""
from collections import Counter
import copy
import heapq
from http import HTTPStatus
import json
import math
from pathlib import Path
import random
import statistics
import threading
from types import SimpleNamespace
import tomllib

import pytest

import sim.constants as c
from sim import cite as C, consignes as K, engine, ia, jauges, livre as L, metiers as T, quartiers as Q
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.intentions import recevoir_intention
from sim.model import contenus_des_paniers
from sim.service import ServeurMonde
from sim.site1400 import site_de
from sim.tests.plans_de_ville import ciel, deux_plans, dresser, maisons_brulees
from sim.tests.test_cite import _arrondi, _batir, _finir, _poser, _vouloir
from sim.tests.test_consignes import _au_jour, _jour_des_syndics
from sim.tests.test_monde import requete_service
from sim.world import World

CHAMBERY, SAVOIE, BISKRA, FOYERS = 10433, "grande-12", 10103, 2185
NOURRITURE = c.MARCHANDISE_NOURRITURE


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


@pytest.fixture
def riche(monde):
    monde.greniers[SAVOIE][NOURRITURE] = 1e7
    return monde


@pytest.fixture(scope="module")
def ville(depart):
    return C.lire_cite(depart, CHAMBERY)


@pytest.fixture(scope="module")
def releve(ville):
    """La ville de 1400, maison par maison."""
    return Q.relever(ville, FOYERS)


def _changee(ville, *maisons, sans=(), foyers=FOYERS):
    """Le relevé de cette ville avec ces maisons en plus ou changées, `(lot, usage, niveau)`, et celles-là en ruine."""
    lots = {m.lot: m for m in ville.cite.maisons} | {m[0]: C.MaisonDeLot(*m) for m in maisons}
    ruines = tuple(C.Ruine(lot, ville.maisons[lot].usage, ville.maisons[lot].niveau, 0) for lot in sorted(sans))
    cite = C.replace(ville.cite, maisons=tuple(lots[lot] for lot in sorted(lots)), ruines=ruines)
    return Q.relever(SimpleNamespace(**{**vars(ville), "cite": cite}), foyers)


def _bourg(monde):
    return monde.cells[CHAMBERY].lieux[0]


def _document():
    with open(Q._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


# --- Les données -------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("eau", "demi"), 0, "eau.demi : un nombre au-dessus de 0"),
    (("eau", "recoit"), {"puits": 1.0}, "eau.recoit : puits, fontaine, riviere attendus"),
    (("eau", "jette_de_plus"), {"puits": 3.0}, "eau.jette_de_plus : usage inconnu, 'puits'"),
    (("fievre", "tue"), 1.5, "fievre.tue : .*au plus 1"),
    (("feu", "etincelles"), {"chateau": 3.0}, "feu.etincelles : usage inconnu, 'chateau'"),
    (("feu", "prise"), [1.0, 0.35], "une part par niveau"),
    (("feu", "prise"), [0.1, 0.35, 0.08], "un toit plus riche prend moins"),
    (("ia", "puits_pour_foyers"), -1, "ia.puits_pour_foyers"),
    (("chemins", "nom"), "", "chemins.nom : un nom attendu"),
    (("avis", "jours"), 0, "avis.jours"),
    (("vues", "feu", "seuils"), [0.3, 0.1, 0.5], "vues.feu : .*seuils croissants"),
    (("vues", "eau", "mots"), ["Claire", "Sale"], "vues.eau.mots : un de plus que les seuils"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    Q.lire_regles(copy.deepcopy(document))
    *tables, cle = chemin
    table = document
    for nom in tables:
        table = table[nom]
    table[cle] = valeur
    with pytest.raises(Q.QuartiersInvalides, match=motif):
        Q.lire_regles(document)


def test_une_table_absente_est_refusee():
    for cle in ("eau", "fievre", "feu", "chemins", "avis", "ia", "vues"):
        document = _document()
        del document[cle]
        with pytest.raises(Q.QuartiersInvalides, match=f"table {cle} absente"):
            Q.lire_regles(document)


# --- L'eau -------------------------------------------------------------------

def test_chacun_boit_au_point_d_eau_le_plus_proche(ville, releve):
    document = ville.site.document
    points = [(p["x"], p["y"]) for p in document["communs"] if p["sorte"] in ("puits", "fontaine")]
    axe = [p[:2] for p in document["eau"]["axe"]]
    assert set(releve.boit) == set(ville.maisons) and len(releve.points) == len(points) + 1 and releve.points[-1].nom == document["eau"]["nom"]
    for lot, (rang, metres) in releve.boit.items():
        ici = T.facade(ville.site.lots[lot])
        loin = [math.dist(ici, p) for p in points] + [min(T._au_segment(ici, a, b) for a, b in zip(axe, axe[1:]))]
        assert metres == pytest.approx(min(loin), abs=1e-5) and loin[rang] == pytest.approx(metres, abs=1e-5)
    assert sum(releve.buveurs) == FOYERS * c.TAILLE_FOYER and all(releve.buveurs)


def test_chaque_point_d_eau_recoit_ce_qu_on_jette_a_sa_portee(ville, releve):
    """Souillure et fièvres de chaque point refaites à la main : soixante mètres autour d'un puits, quarante au bord de la rivière."""
    communs = {p["nom"]: (p["x"], p["y"]) for p in ville.site.document["communs"]}
    axe = [p[:2] for p in ville.site.document["eau"]["axe"]]
    facades = {lot: T.facade(ville.site.lots[lot]) for lot in ville.maisons}
    for rang, point in enumerate(releve.points):
        if point.sorte == "riviere":
            portee, loin = 40, lambda ici: min(T._au_segment(ici, a, b) for a, b in zip(axe, axe[1:]))
        else:
            portee, loin = 60, lambda ici: math.dist(ici, communs[point.nom])
        recu = 0.0
        for lot, maison in ville.maisons.items():
            jette = releve.loges[lot] + min(maison.niveau, releve.loges[lot]) * {"etable": 3, "tannerie": 29, "tissage": 3}.get(maison.usage, 0)
            recu += jette * max(0.0, 1 - loin(facades[lot]) / portee)
        recu *= {"puits": 1.0, "fontaine": 0.25, "riviere": 0.15}[point.sorte]
        if point.sorte != "riviere":
            assert releve.souillures[rang] == pytest.approx(recu / (recu + 80), abs=1e-6)
        else:
            assert 0 < releve.souillures[rang] < recu / (recu + 80)  # on n'y boit que ce qui vient d'amont
        par_an = 1.6 * releve.souillures[rang] ** 2
        assert releve.fievres[rang] == pytest.approx(par_an) and releve.attendues[rang] == pytest.approx(par_an / (1 + par_an * 240 / 365))


def test_une_tannerie_contre_un_puits_le_salit_et_loin_de_lui_non(ville, releve):
    rang = next(k for k, p in enumerate(releve.points) if p.nom == "Puits des Prêcheurs")
    logis = {lot for lot, m in ville.maisons.items() if m.usage == "logis"}
    salissent = {lot for lots in releve.autour for lot, _part in lots}
    contre = max((lot for lot, _part in releve.autour[rang] if lot in logis), key=dict(releve.autour[rang]).get)
    a_l_ecart = max(logis - salissent, key=lambda lot: releve.loges[lot])
    for lot, sali in ((contre, True), (a_l_ecart, False)):
        apres = _changee(ville, (lot, "tannerie", ville.maisons[lot].niveau))
        assert (apres.souillures[rang] > releve.souillures[rang]) is sali
        # Tous ceux qui boivent à ce puits boivent la même eau, et la fièvre y vient d'autant plus.
        assert {apres.sales[maison] for maison, (point, _m) in apres.boit.items() if point == rang} == {apres.souillures[rang]}
        assert (apres.attendues[rang] > releve.attendues[rang]) is sali
        assert (sum(apres.malades_par_an.values()) > sum(releve.malades_par_an.values())) is sali


def test_la_riviere_emporte_ce_qu_on_y_jette_vers_l_aval(ville, releve):
    riviere, bord = len(releve.points) - 1, dict(releve.autour[-1])
    buveurs = [lot for lot in releve.vers_l_aval if releve.boit[lot][0] == riviere]
    ici = next(k for k, lot in enumerate(buveurs) if k > 2 and lot in bord and ville.maisons[lot].usage == "logis")
    apres = _changee(ville, (buveurs[ici], "tannerie", 1))
    assert 0 < ici < len(buveurs) - 1
    assert all(apres.sales[lot] == releve.sales[lot] for lot in buveurs[:ici + 1])
    assert all(apres.sales[lot] > releve.sales[lot] for lot in buveurs[ici + 1:])
    # L'amont est bien l'amont : la rivière coule de sa source vers le pont.
    axe = [p[:2] for p in ville.site.document["eau"]["axe"]]
    au_fil = [min(range(len(axe)), key=lambda k: math.dist(axe[k], T.facade(ville.site.lots[lot]))) for lot in buveurs]
    assert au_fil == sorted(au_fil)


def test_un_puits_neuf_a_ses_buveurs_et_son_eau(ville, releve):
    lot, foyers = Q.puits_voulu(ville, FOYERS)
    apres = _changee(ville, (lot, C.PUITS, 1))
    rang = next(k for k, p in enumerate(apres.points) if p.place == lot)
    assert rang == len(apres.points) - 2 and apres.points[-1].nom == releve.points[-1].nom  # la rivière reste la dernière
    assert apres.buveurs[rang] >= foyers * c.TAILLE_FOYER and sum(apres.buveurs) == sum(releve.buveurs) and lot not in apres.maisons
    assert all(apres.boit[maison][1] <= releve.boit[maison][1] for maison in releve.boit)
    assert apres.temps_perdu < releve.temps_perdu and apres.maisons_par_an < releve.maisons_par_an


# --- La foule --------------------------------------------------------------------

def test_plus_ils_sont_serres_plus_la_fievre_en_couche(ville, releve):
    serres = _changee(ville, foyers=3 * FOYERS // 2)
    # À eau égale, la part des malades suit la place de chacun : moitié moins de plancher, deux fois plus de malades.
    for lot in releve.prend:
        attendu = (0.05 + 0.5 * serres.sales[lot]) * 8 / serres.par_personne[lot]
        assert serres.prend[lot] == pytest.approx(min(0.9, attendu))
    assert sum(serres.par_personne.values()) < sum(releve.par_personne.values()) and max(serres.prend.values()) == 0.9
    # Un étage de moins les serre.
    lots = ville.site.lots
    haute = next(lot for lot, m in ville.maisons.items() if m.niveau == 3 and C.etages_de(lots[lot], 3) > C.etages_de(lots[lot], 1) and releve.loges[lot])
    basse = _changee(ville, (haute, ville.maisons[haute].usage, 1))
    assert basse.par_personne[haute] == pytest.approx(releve.par_personne[haute] * 2 / 3) and basse.prend[haute] > releve.prend[haute]


# --- Le feu ------------------------------------------------------------------------

def test_la_chance_de_bruler_se_compte_a_la_main():
    """Quatre maisons en file et une à l'écart : un feu ne va au bout que si son vent franchit le passage le plus dur."""
    departs = {0: 0.01, 1: 0.02, 2: 0.04, 3: 0.08, 4: 0.16}
    passe = {0: {1: 0.8}, 1: {0: 0.8, 2: 0.3}, 2: {1: 0.3, 3: 0.6}, 3: {2: 0.6}, 4: {}}
    chances = Q._chances_de_bruler(departs, passe)
    assert chances == pytest.approx({0: 0.01 + 0.8 * 0.02 + 0.3 * 0.12, 1: 0.02 + 0.8 * 0.01 + 0.3 * 0.12,
                                     2: 0.04 + 0.6 * 0.08 + 0.3 * 0.03, 3: 0.08 + 0.6 * 0.04 + 0.3 * 0.03, 4: 0.16})
    courir = lambda vent: Q._courir(SimpleNamespace(passe=passe), 0, vent)
    assert [courir(vent) for vent in (0.0, 0.299, 0.3, 0.799, 0.8, 1.0)] == [(0, 1, 2, 3), (0, 1, 2, 3), (0, 1), (0, 1), (0,), (0,)]


def _passages_les_plus_durs(passe, arrivee):
    """lot → la chance du passage le plus dur sur le meilleur chemin de ce lot à `arrivee`, par la recherche du plus large chemin."""
    larges, tas = {}, [(-1.0, arrivee)]
    while tas:
        large, lot = heapq.heappop(tas)
        if lot not in larges:
            larges[lot] = -large
            for voisin, chance in passe[lot].items():
                heapq.heappush(tas, (-min(-large, chance), voisin))
    return larges


@pytest.mark.parametrize("nom", ["1400", "bon", "mauvais"])
def test_la_chance_annoncee_est_celle_des_feux_qui_courent(ville, nom):
    """Pour des maisons de toute la ville, sur tous les départs et tous les vents. Le devis et les vues ne promettent rien d'autre."""
    releve = Q.relever(ville, FOYERS) if nom == "1400" else _changee(ville, *((m.lot, m.usage, m.niveau) for m in deux_plans(FOYERS)[nom]))
    lots, courus = sorted(releve.brule, key=releve.brule.get, reverse=True)[::23], 0
    for arrivee in lots:
        larges = _passages_les_plus_durs(releve.passe, arrivee)
        assert releve.brule[arrivee] == pytest.approx(math.fsum(releve.departs[lot] * large for lot, large in larges.items()))
        for depart in sorted(larges, key=lambda lot: (larges[lot], lot))[:3]:
            for vent in (larges[depart] - 1e-9, larges[depart]) if depart != arrivee else ():
                assert (arrivee in Q._courir(releve, depart, vent)) is (vent < larges[depart])
                courus += 1
    assert len(lots) > 20 and courus > 20
    assert releve.maisons_par_an == pytest.approx(sum(releve.brule.values())) and releve.maisons_par_an > releve.feux_par_an > 0


def test_l_ardoise_la_cour_et_le_puits_protegent_du_feu(ville, releve):
    chaumes = {lot for lot, m in ville.maisons.items() if m.niveau == 1 and m.usage == "logis"}
    lot, voisin = max(((a, b) for a in chaumes for b in releve.passe[a] if b in chaumes), key=lambda paire: (releve.brule[paire[0]], paire))
    assert releve.passe[lot][voisin] == releve.passe[voisin][lot] > 0
    chez_soi, a_cote = _changee(ville, (lot, "logis", 3)), _changee(ville, (voisin, "logis", 3))
    sans_voisin, forge = _changee(ville, sans=[voisin]), _changee(ville, (voisin, "forge", 1))
    assert chez_soi.brule[lot] < a_cote.brule[lot] < releve.brule[lot] and voisin not in a_cote.passe[lot]
    assert sans_voisin.brule[lot] < releve.brule[lot] and voisin not in sans_voisin.passe[lot] and voisin not in sans_voisin.brule
    assert forge.brule[lot] > releve.brule[lot] and forge.departs[voisin] == pytest.approx(30 * releve.departs[voisin])
    # Un puits creusé tout près : le toit prend moins vite.
    pres = min((nu for nu in C.lots_nus(ville)), key=lambda nu: math.dist(T.facade(ville.site.lots[nu]), T.facade(ville.site.lots[lot])))
    puits = _changee(ville, (pres, C.PUITS, 1))
    assert puits.boit[lot][1] < releve.boit[lot][1] and puits.brule[lot] < releve.brule[lot]


def test_le_sort_ne_passe_que_d_une_maison_qui_change_a_une_autre():
    """Le même ciel désigne la même maison tant que sa chance ne baisse pas ; et chacune l'est à la mesure de la sienne."""
    chances = {lot: 1.0 + lot % 4 for lot in range(40)}
    moins, designes = {**chances, 17: 0.01}, Counter()
    for n in range(4000):
        avant, apres = Q._designer(chances, f"ciel {n}"), Q._designer(moins, f"ciel {n}")
        assert apres == avant or avant == 17
        designes[avant] += 1
    parts = [sum(n for lot, n in designes.items() if lot % 4 == k) / 4000 for k in range(4)]
    assert parts == pytest.approx([0.1, 0.2, 0.3, 0.4], abs=0.03) and Q._designer({1: 0.0}, "ciel") is None


# --- Ce qu'un feu fait au monde ------------------------------------------------------

def test_un_feu_emporte_des_maisons_des_biens_et_du_grain(monde, ville, releve):
    monde.graine_des_villes = ciel(releve, 0, feu=True, maisons=5)
    chantier = C.Chantier(0, "maison", max(releve.brule, key=releve.brule.get), "logis", 2, SAVOIE, 0, ())
    avant, etat = copy.deepcopy(monde), monde.metiers[CHAMBERY]
    Q.avancer(monde)
    (feu,), (maisons, points) = monde.quartiers[CHAMBERY].incendies, (Q._foyers_du_bourg(monde, CHAMBERY), releve.points)
    apres = C.lire_cite(monde, CHAMBERY)
    assert len(feu.lots) >= 5 and feu.lot in feu.lots and monde.quartiers[CHAMBERY].fievres == () and maisons == FOYERS and points
    assert set(ville.maisons) - set(apres.maisons) == set(feu.lots) and [r.lot for r in apres.cite.ruines] == list(feu.lots)
    assert all((r.usage, r.niveau, r.tick) == (ville.maisons[r.lot].usage, ville.maisons[r.lot].niveau, 0) for r in apres.cite.ruines)
    # Leurs gens se serrent ailleurs : personne n'est sans toit, et la part des biens et du grain est celle de leurs foyers.
    brules = sum(releve.loges[lot] for lot in feu.lots)
    assert sum(Q.relever(apres, FOYERS).loges.values()) == FOYERS and feu.morts == round(brules * c.TAILLE_FOYER * 0.02)
    grain = contenus_des_paniers((_bourg(avant),), NOURRITURE)[0]
    assert feu.grain_kg == pytest.approx(grain * brules / FOYERS) and feu.grain_kg > 0
    for lieu in ("bourg", "cellule"):
        panier = lambda m: contenus_des_paniers((_bourg(m) if lieu == "bourg" else m.cells[CHAMBERY],), NOURRITURE)[0]
        assert panier(avant) - panier(monde) == pytest.approx(feu.grain_kg)
    perdus = monde.flux.jours[0].metiers[CHAMBERY]["brule"]
    for bien, (du_bourg, *des_villages) in etat.en_service.items():
        reste, *aux_villages = monde.metiers[CHAMBERY].en_service[bien]
        assert aux_villages == des_villages and du_bourg - reste == pytest.approx(perdus.get(bien, 0.0))
        assert perdus.get(bien, 0.0) == pytest.approx(0 if bien == "pain" else du_bourg * brules / FOYERS)
    assert perdus["grain"] == feu.grain_kg and monde.metiers[CHAMBERY].halle == etat.halle  # la halle n'a pas brûlé
    # Le chantier qui s'y tenait brûle avec sa maison ; les autres continuent.
    ailleurs = C.replace(chantier, identifiant=1, lot=C.lots_nus(ville)[0])
    cite = C.bruler(SimpleNamespace(**{**vars(ville), "cite": C.replace(ville.cite, chantiers=(chantier, ailleurs))}), [chantier.lot], 3)
    assert cite.chantiers == (ailleurs,) and [r.lot for r in cite.ruines] == [chantier.lot]


def test_un_monde_sans_ciel_ne_connait_ni_feu_ni_fievre_et_un_jour_calme_ne_change_rien(depart, releve):
    for graine in (None, ciel(releve, 0)):
        calme = copy.deepcopy(depart)
        calme.graine_des_villes = graine
        avant = json.dumps(calme.to_dict(), sort_keys=True)
        Q.avancer(calme)
        assert json.dumps(calme.to_dict(), sort_keys=True) == avant and calme.quartiers == {} and "quartiers" not in calme.to_dict()


def test_une_ruine_se_releve_pour_moins_de_pierre_et_autant_de_bois(riche, ville):
    neuve = max((lot for lot, m in ville.maisons.items() if m.niveau == 1 and m.usage == "echoppe"), key=lambda lot: ville.site.lots[lot].foyers)
    riche.cites = {CHAMBERY: C.bruler(ville, [neuve], 0)}
    C.poser_les_effets(riche, CHAMBERY)
    perdues = [p for p in riche.modificateurs if p.nom == "Échoppes perdues"]
    assert len(perdues) == 1 and perdues[0].valeur < 0 and perdues[0].grandeur == "commerce"
    devis = C.devis(riche, SAVOIE, CHAMBERY, "maison", neuve, "echoppe")
    riche.cites = {CHAMBERY: C.replace(riche.cites[CHAMBERY], ruines=(C.Ruine(neuve, "echoppe", 3, 0),))}
    plus_riche = C.devis(riche, SAVOIE, CHAMBERY, "maison", neuve, "echoppe")
    assert devis["refus"] is None and devis["bois_kg"] == plus_riche["bois_kg"] > 0 and devis["pierre_kg"] > plus_riche["pierre_kg"]
    recevoir_intention(riche, _batir(neuve, "echoppe"))
    _finir(riche)
    assert riche.cites[CHAMBERY].ruines == () and C.lire_cite(riche, CHAMBERY).maisons[neuve] == ville.maisons[neuve]
    assert not [p for p in riche.modificateurs if p.nom == "Échoppes perdues"]


# --- Ce qu'une fièvre fait au monde -----------------------------------------------------

def test_une_fievre_couche_ceux_qui_boivent_a_la_meme_eau(monde, ville, releve):
    monde.graine_des_villes = ciel(releve, 0, fievre=True)
    Q.avancer(monde)
    (fievre,) = monde.quartiers[CHAMBERY].fievres
    rang = next(k for k, p in enumerate(releve.points) if p.place == fievre.place)
    buveurs = {lot for lot, (point, _m) in releve.boit.items() if point == rang}
    assert dict(fievre.couches) == {lot: gens for lot in buveurs for gens in [round(releve.loges[lot] * 5 * releve.prend[lot])] if gens}
    assert fievre.malades == sum(gens for _lot, gens in fievre.couches) > 100 and fievre.morts == round(0.05 * fievre.malades)
    assert monde.quartiers[CHAMBERY].incendies == () and C.lire_cite(monde, CHAMBERY).maisons == ville.maisons
    # Elle tue et vide les champs quarante jours, au nom de son puits.
    poses = {p.grandeur: p for p in monde.modificateurs if p.source.startswith("maladie:")}
    assert set(poses) == {"mort_ordinaire", "recolte"} and all((p.debut, p.fin, p.cible) == (0, 40, ("lieu", CHAMBERY, 0)) for p in poses.values())
    assert {p.nom for p in poses.values()} == {f"Fièvre, {releve.points[rang].nom}"}
    assert poses["recolte"].valeur == pytest.approx(-fievre.malades / _bourg(monde).population, abs=1e-4)
    # Un atelier dont les gens sont au lit fait moins, à leur mesure, et le service dit qui l'est.
    couches = Q.malades(monde, CHAMBERY)
    assert couches == fievre.couches
    sains, alites = (T.au_travail(ville, FOYERS, gens).ateliers for gens in ((), couches))
    plein = {a.place: a.journees for ateliers in sains.values() for a in ateliers}
    touches = 0
    for ateliers in alites.values():
        for a in ateliers:
            part = dict(couches).get(a.place, 0) / (5 * releve.loges.get(a.place, 1))
            assert a.journees == pytest.approx(plein[a.place] * (1 - part))
            touches += part > 0
    assert touches > 0 and {l["lot"]: l["malades"] for l in T.document_des_metiers(monde, CHAMBERY)["logis"] if l["malades"]} == dict(couches)
    # Une maison qui brûle entre-temps n'a plus de malades : ses gens sont ailleurs.
    saine = monde.cites
    monde.cites = {CHAMBERY: C.bruler(C.lire_cite(monde, CHAMBERY), [couches[0][0]], 0)}
    assert Q.malades(monde, CHAMBERY) == couches[1:]
    monde.cites = saine
    # Au quarantième jour, ils se lèvent ; ce puits n'en donne plus d'un moment, et le compte reste.
    monde.ticks_ecoules, monde.graine_des_villes = 40, ciel(releve, 40)
    Q.avancer(monde)
    assert Q.malades(monde, CHAMBERY) == () and monde.quartiers[CHAMBERY].fievres == (Q.replace(fievre, couches=()),)


@pytest.mark.parametrize("quoi, jours", [("feu", 1), ("fievre", 16)])
def test_un_feu_et_une_fievre_tuent_autant_qu_ils_le_disent(depart, releve, quoi, jours):
    """La même ville, frappée ou non, sur les jours du vrai moteur : la différence est le compte annoncé, à une personne près."""
    frappee, temoin = copy.deepcopy(depart), copy.deepcopy(depart)
    frappee.graine_des_villes, temoin.graine_des_villes = ciel(releve, 0, maisons=12, **{quoi: True}), None
    for m in (frappee, temoin):
        rng = random.Random(0)
        for tick in range(jours):
            engine.tick(m, rng, tick)
    etat = frappee.quartiers[CHAMBERY]
    (frappe,) = etat.incendies + etat.fievres
    annonces = frappe.morts if quoi == "feu" else frappe.malades * 0.05 * jours / 40
    assert annonces > 3 and _bourg(temoin).population - _bourg(frappee).population == pytest.approx(annonces, abs=1.5)


def test_dix_ans_de_fievres_laissent_a_chaque_puits_son_repit(monde):
    """La ville seule, sans récolte ni repas : dix ans de son ciel. Une fièvre finit avant qu'une autre parte du même point d'eau."""
    for tick in range(10 * c.CALENDAR_DAYS_PER_YEAR):
        monde.ticks_ecoules = tick
        Q.avancer(monde)
    fievres, par_place = monde.quartiers[CHAMBERY].fievres, {}
    for fievre in fievres:
        par_place.setdefault(fievre.place, []).append(fievre)
    assert max(len(suite) for suite in par_place.values()) > 1
    for suite in par_place.values():
        assert all(b.tick >= a.fin + 200 for a, b in zip(suite, suite[1:]))
    assert [f.tick for f in fievres] == sorted(f.tick for f in fievres) and all(not f.couches for f in fievres if f.fin <= monde.ticks_ecoules)
    # Rien n'a relevé les ruines, et chaque maison n'a brûlé qu'une fois.
    brules = [lot for feu in monde.quartiers[CHAMBERY].incendies for lot in feu.lots]
    assert brules and len(brules) == len(set(brules)) and {r.lot for r in monde.cites[CHAMBERY].ruines} == set(brules)


# --- Les chemins ---------------------------------------------------------------------------

def test_les_chemins_gagnes_rendent_du_temps_aux_champs(monde, ville, releve):
    """Des puits plus proches : ce que les gens ne perdent plus à porter l'eau, ils le rendent à la récolte du bourg."""
    pose = lambda: [p.valeur for p in monde.modificateurs if p.source == f"plan:{CHAMBERY}-chemins"]
    monde.graine_des_villes = ciel(releve, 0)
    Q.avancer(monde)
    assert pose() == []  # la ville de 1400 n'a rien gagné
    while (voulu := Q.puits_voulu(C.lire_cite(monde, CHAMBERY), FOYERS)) is not None:
        _poser(monde, voulu[0], C.PUITS, 1)
    gagne = releve.temps_perdu - Q.relever(C.lire_cite(monde, CHAMBERY), FOYERS).temps_perdu
    Q.avancer(monde)
    assert pose() == [round(gagne, 3)] and gagne > 0.001
    # Des maisons neuves au bout du faubourg marchent plus que la moyenne : la récolte y perd.
    loin = sorted(C.lots_nus(ville), key=lambda lot: -_changee(ville, (lot, "logis", 1)).chemins[lot])[:60]
    apres = _changee(ville, *((lot, "logis", 1) for lot in loin))
    assert apres.temps_perdu > releve.temps_perdu
    # Le temps de chacun : deux fois le chemin de sa porte, et l'eau du foyer à bras.
    lot = loin[0]
    porte = T._metres(CHAMBERY, 1, T.facade(ville.site.lots[lot])).porte
    eau_kg = 12 * c.TAILLE_FOYER
    assert apres.chemins[lot] == pytest.approx(2 * porte * 1.3 / 1000 / 30 + eau_kg * apres.boit[lot][1] * 1.3 / 1000 / 800 / 2, abs=1e-5)


# --- Deux plans aux mêmes maisons --------------------------------------------------------------

def test_un_bon_et_un_mauvais_plan_ne_promettent_pas_la_meme_ville(ville, releve):
    plans = {nom: _changee(ville, *((m.lot, m.usage, m.niveau) for m in maisons)) for nom, maisons in deux_plans(FOYERS).items()}
    compte = lambda r: Counter((m.usage, m.niveau) for m in r.maisons.values())
    assert compte(plans["bon"]) == compte(plans["mauvais"]) == compte(releve)  # rien n'est bâti de plus, seules les places changent
    bon, de_1400, mauvais = (Q._attendu(r) for r in (plans["bon"], releve, plans["mauvais"]))
    assert all(bon[quoi] < de_1400[quoi] < mauvais[quoi] for quoi in ("incendies", "maisons", "fievres", "morts"))
    assert mauvais["maisons"] > 10 * bon["maisons"] and mauvais["incendies"] > 2 * bon["incendies"]
    assert mauvais["morts"] > 2.5 * bon["morts"] and mauvais["fievres"] > 2 * bon["fievres"]


def test_le_meme_ciel_frappe_moins_fort_la_ville_bien_tracee(depart, releve):
    """Quatre jours où la ville bien tracée perd trois maisons ou plus : la mal tracée brûle aussi, sous le même vent, et en perd bien plus en tout.

    Un feu qui prend au bord de la ville mal tracée peut n'y rien trouver : un jour seul ne juge pas un plan.
    """
    villes = {nom: dresser(copy.deepcopy(depart), maisons) for nom, maisons in deux_plans(FOYERS).items()}
    releves = {nom: Q.relever(C.lire_cite(monde, CHAMBERY), FOYERS) for nom, monde in villes.items()}
    perdues, graine = {nom: [] for nom in villes}, None
    for _ in range(4):
        graine = ciel(releves["bon"], 0, feu=True, maisons=3, apres=graine)
        for nom, lu in releves.items():
            perdues[nom].append(len(maisons_brulees(lu, graine, 0)))
    assert min(perdues["bon"]) >= 3 and min(perdues["mauvais"]) >= 1 and sum(perdues["mauvais"]) > 3 * sum(perdues["bon"])
    # Le monde perd les maisons que ce ciel désigne.
    for nom, monde in villes.items():
        monde.graine_des_villes = graine
        Q.avancer(monde)
        (feu,) = monde.quartiers[CHAMBERY].incendies
        assert len(feu.lots) == perdues[nom][-1]


@pytest.mark.longue
@pytest.mark.parametrize("nom", ["1400", "bon", "mauvais"])
def test_les_tirages_tiennent_la_promesse_du_plan(depart, nom):
    """Vingt ciels de dix ans, la ville ne faisant que brûler et tomber malade : la moyenne est ce que le livre promet.

    La promesse vaut pour la ville debout : ce qui brûle y est relevé le lendemain, tel qu'il était.
    """
    ville = copy.deepcopy(depart) if nom == "1400" else dresser(copy.deepcopy(depart), deux_plans(FOYERS)[nom])
    promis, vus = Q._attendu(Q.relever(C.lire_cite(ville, CHAMBERY), FOYERS)), []
    for graine in range(20):
        monde = copy.deepcopy(ville)
        monde.graine_des_villes = graine
        for tick in range(10 * c.CALENDAR_DAYS_PER_YEAR):
            monde.ticks_ecoules, monde.cites = tick, dict(ville.cites)
            Q.avancer(monde)
        etat = monde.quartiers[CHAMBERY]
        vus.append((len(etat.incendies), sum(len(i.lots) for i in etat.incendies), len(etat.fievres)))
    incendies, maisons, fievres = (statistics.mean(v[k] for v in vus) for k in range(3))
    print(f"{nom} : promis {promis}, vu {incendies} incendies, {maisons} maisons, {fievres} fièvres")
    assert incendies == pytest.approx(promis["incendies"], rel=0.25) and fievres == pytest.approx(promis["fievres"], rel=0.2)
    assert 0.6 * promis["maisons"] < maisons < 1.5 * promis["maisons"]


# --- Avant de bâtir ------------------------------------------------------------------------------

@pytest.mark.parametrize("usage", ["tannerie", "forge", "logis", C.PUITS])
def test_le_devis_annonce_ce_que_la_place_vaudra(riche, ville, usage):
    """Chaque mesure, chaque point d'eau et toute la ville : annoncés par le devis, et lus les mêmes une fois le chantier fini."""
    puits = next(p for p in site_de(CHAMBERY).document["communs"] if p["nom"] == "Puits de la rue Basse")
    lot = min(C.lots_nus(ville), key=lambda nu: math.dist(T.facade(ville.site.lots[nu]), (puits["x"], puits["y"])))
    avant = Q.document_des_quartiers(riche, CHAMBERY)
    endroit = C.devis(riche, SAVOIE, CHAMBERY, "maison", lot, usage)["endroit"]
    assert endroit["avant"] == avant["attendu"] != endroit["apres"]
    recevoir_intention(riche, _batir(lot, usage))
    _finir(riche)
    apres = Q.document_des_quartiers(riche, CHAMBERY)
    assert endroit["apres"] == apres["attendu"]
    if usage == C.PUITS:
        assert endroit["eau"] is None and endroit["vues"] == [] and endroit["points"][-1]["lot"] == lot and endroit["points"][-1]["souillure_avant"] is None
    else:
        (maison,) = [m for m in apres["maisons"] if m["lot"] == lot]
        assert [(v["classe"], v["valeur"], v["classe_avant"]) for v in endroit["vues"]] == [(k, v, None) for k, v in zip(maison["classes"], maison["mesures"])]
        assert all(v["mot"] == vue["mots"][v["classe"]] for v, vue in zip(endroit["vues"], apres["vues"]))
    points, deja = ({p["nom"]: p for p in document["points"]} for document in (apres, avant))
    for point in endroit["points"]:
        assert {cle: v for cle, v in point.items() if not cle.endswith("_avant")} == points[point["nom"]]
        lu = deja.get(point["nom"], {"souillure": None, "habitants": None})
        assert (point["souillure_avant"], point["habitants_avant"]) == (lu["souillure"], lu["habitants"])
    if usage == "tannerie":
        # Le puits qu'elle salirait est nommé, avec l'eau qu'on y boit aujourd'hui et celle qu'on y boirait.
        (sali,) = [p for p in endroit["points"] if p["nom"] == puits["nom"]]
        assert sali["souillure"] > sali["souillure_avant"] and sali["souillent"][0]["usage"] == "tannerie" and lot in sali["souillent"][0]["lots"]
        assert endroit["apres"]["morts"] > endroit["avant"]["morts"]


def test_ameliorer_une_maison_dit_le_feu_qu_elle_craint_de_moins(riche, ville, releve):
    lot = Q.la_plus_pauvre(ville, FOYERS).lot
    aujourd_hui = next(m for m in Q.document_des_quartiers(riche, CHAMBERY)["maisons"] if m["lot"] == lot)
    endroit = C.devis(riche, SAVOIE, CHAMBERY, "maison", lot)["endroit"]
    assert [v["classe_avant"] for v in endroit["vues"]] == aujourd_hui["classes"] and endroit["points"] == []
    feu = next(v for v in endroit["vues"] if v["vue"] == "feu")
    assert feu["valeur"] < 0.7 * aujourd_hui["mesures"][Q.VUES.index("feu")] and endroit["apres"]["maisons"] < endroit["avant"]["maisons"]
    assert C.devis(riche, SAVOIE, CHAMBERY, "forteresse")["endroit"] is None


@pytest.mark.parametrize("usage", ["logis", "etable", "tannerie", C.PUITS])
def test_le_devis_ne_cite_que_l_eau_qui_change_a_vue(riche, ville, usage):
    """Un point d'eau se cite quand sa souillure change d'un centième, celui que le joueur lit ; les autres restent tus.

    Un logis de plus n'en salit aucun à ce point ; une tannerie, si."""
    cites, tus = 0, 0
    for lot in C.lots_nus(ville)[::24]:
        avant, apres = {p["nom"]: p["souillure"] for p in Q.document_des_quartiers(riche, CHAMBERY)["points"]}, _changee(ville, (lot, usage, 1))
        points = {p["nom"]: p for p in C.devis(riche, SAVOIE, CHAMBERY, "maison", lot, usage)["endroit"]["points"]}
        for point, sale in zip(apres.points, apres.souillures):
            if point.nom not in avant:
                assert points[point.nom]["souillure_avant"] is None
                continue
            assert (point.nom in points) == (abs(round(sale - avant[point.nom], 6)) >= 0.01), (lot, point.nom, sale, avant[point.nom])
            cites, tus = cites + (point.nom in points), tus + (point.nom not in points)
    assert tus > 0 and (cites > 0 or usage != "tannerie") and (cites == 0 or usage != "logis")


# --- L'avis --------------------------------------------------------------------------------------

def test_la_ville_dit_le_feu_et_la_fievre_qui_viennent_d_arriver(monde, ville):
    """`/cite` les porte le jour même, avec la rue ou le puits, et les tait une fois passé `avis.jours`."""
    avis = lambda: C.document_de_la_cite(monde, CHAMBERY)["avis"]
    assert avis() == []
    for jour, frappe in ((0, {"feu": True, "maisons": 4}), (3, {"fievre": True})):
        monde.ticks_ecoules, monde.graine_des_villes = jour, ciel(Q.relever(C.lire_cite(monde, CHAMBERY), FOYERS), jour, **frappe)
        Q.avancer(monde)
        assert avis()[0]["il_y_a_jours"] == 0 and avis()[0]["tick"] == jour
    (feu,), (fievre,) = monde.quartiers[CHAMBERY].incendies, monde.quartiers[CHAMBERY].fievres
    monde.ticks_ecoules = 5
    # Le plus récent d'abord : la fièvre et son point d'eau, puis le feu, sa rue et ses maisons.
    assert avis() == [
        {"sorte": "fievre", "tick": 3, "il_y_a_jours": 2, "nom": fievre.place, "lots": [], "nombre": fievre.malades},
        {"sorte": "feu", "tick": 0, "il_y_a_jours": 5, "nom": Q.rue_de(ville.site, feu.lot), "lots": list(feu.lots), "nombre": len(feu.lots)}]
    jours = Q.charger_regles().avis["jours"]
    monde.ticks_ecoules = jours - 1
    assert [a["sorte"] for a in avis()] == ["fievre", "feu"]
    monde.ticks_ecoules = jours
    assert [a["sorte"] for a in avis()] == ["fievre"]
    monde.ticks_ecoules = 3 + jours
    assert avis() == []


def test_une_fievre_dit_le_puits_qu_on_a_creuse_ou_la_riviere(monde, ville):
    lot, _foyers = Q.puits_voulu(ville, FOYERS)
    _poser(monde, lot, C.PUITS, 1)
    monde.quartiers = {CHAMBERY: Q.Quartiers(fievres=(Q.Fievre(0, 40, lot, (), 7, 0), Q.Fievre(0, 40, Q.RIVIERE, (), 9, 0)))}
    noms = {p["lot"]: p["nom"] for p in Q.document_des_quartiers(monde, CHAMBERY)["points"]}
    assert [(a["nom"], a["lots"], a["nombre"]) for a in Q.avis(monde, CHAMBERY)] == [("La Leysse", [], 9), (noms[lot], [lot], 7)]


# --- L'IA --------------------------------------------------------------------------------------

@pytest.fixture
def fiche(monde):
    (fiche,) = [m for m in ia.maisons_de_l_ia(monde) if ia._cle_du_grenier(m) == SAVOIE]
    return fiche


def test_l_ia_creuse_les_puits_ou_l_eau_est_loin_puis_s_arrete(riche, fiche, ville, releve):
    rapproches = lambda lot: sum(releve.loges[maison] for maison, (_point, metres) in releve.boit.items() if metres > 120
                                 and math.dist(T.facade(ville.site.lots[maison]), T.facade(ville.site.lots[lot])) < 120)
    lot, foyers = Q.puits_voulu(ville, FOYERS)
    assert foyers == rapproches(lot) == max(rapproches(nu) for nu in C.lots_nus(ville)) >= 40
    creuses = []
    while (proposition := _vouloir(riche, fiche, (K.MAISONS,)))["raison"]["regle"] == "puits_ou_l_eau_est_loin":
        creuses.append(proposition["intention"]["lot"])
        assert proposition["intention"] == _batir(creuses[-1], C.PUITS) and proposition["raison"]["foyers_loin_de_l_eau"] >= 40
        recevoir_intention(riche, dict(proposition["intention"]))
        _finir(riche)
    assert creuses[0] == lot and 1 < len(creuses) < 10 and C.lire_cite(riche, CHAMBERY).puits == tuple(sorted(creuses))
    assert Q.puits_voulu(C.lire_cite(riche, CHAMBERY), FOYERS) is None


def test_l_ia_met_ses_ateliers_a_l_ecart_de_l_eau_et_des_toits(monde, ville, monkeypatch):
    """Une tannerie va loin des puits et une forge loin des toits, tant qu'il y a une place ; sinon, la meilleure pour elles."""
    puits = [(p["x"], p["y"]) for p in site_de(CHAMBERY).document["communs"] if p["sorte"] == "puits"]
    lots = list(ville.lots.values())
    loin = lambda lot: min(math.dist(T.facade(lot), p) for p in puits) >= 60
    assert Q.a_l_ecart(ville, lots, "tannerie") == [lot for lot in lots if loin(lot)] != lots and Q.a_l_ecart(ville, lots, "logis") == lots
    assert 0 < len(Q.a_l_ecart(ville, lots, "forge")) < len(lots)
    # Un puits que l'on vient de creuser compte comme les autres.
    lot, _foyers = Q.puits_voulu(ville, FOYERS)
    _poser(monde, lot, C.PUITS, 1)
    ici, avec = T.facade(ville.site.lots[lot]), C.lire_cite(monde, CHAMBERY)
    ecartes = [l for l in Q.a_l_ecart(ville, lots, "tannerie") if math.dist(T.facade(l), ici) < 60]
    assert ecartes and Q.a_l_ecart(avec, lots, "tannerie") == [l for l in Q.a_l_ecart(ville, lots, "tannerie") if l not in ecartes]
    monde.cites = {}
    vus, choisis = set(), {}
    while (voulu := T.atelier_voulu(monde, CHAMBERY)) is not None:
        usage, lot, _part, amenager = voulu
        if usage in ("tannerie", "forge", "four"):
            permis = {l.rang for l in Q.a_l_ecart(C.lire_cite(monde, CHAMBERY), lots, usage)}
            vus.add(usage)
            choisis.setdefault(usage, lot)
            assert lot in permis, (usage, lot)
        _poser(monde, lot, usage, 3)
    assert vus == {"tannerie", "forge", "four"}
    monkeypatch.setattr(Q, "a_l_ecart", lambda ville, lots, usage: [])
    monde.cites = {}
    while (voulu := T.atelier_voulu(monde, CHAMBERY))[0] != "tannerie":
        _poser(monde, voulu[1], voulu[0], 3)
    assert voulu is not None


def test_l_ia_releve_ses_maisons_brulees_jour_apres_jour(riche, ville, releve):
    """Une par jour, quatre à la fois, à l'usage qu'elles avaient, sans attendre son jour du mois ; et jamais sur sa réserve."""
    brules = sorted(releve.passe, key=lambda lot: -releve.brule[lot])[:6]
    riche.cites = {CHAMBERY: C.bruler(ville, brules, 0)}
    maisons, journal, rng = [m for m in toutes_les_maisons_de_l_ia(riche) if ia._cle_du_grenier(m) == SAVOIE], [], random.Random(0)
    riche.graine_des_villes = None
    _au_jour(riche, _jour_des_syndics(riche) + 1)
    ouverts = []
    for _ in range(6):
        ia.jouer_ia(riche, journal, maisons)
        engine.tick(riche, rng, numero_tick=riche.ticks_ecoules)
        ouverts.append(sum(ch.lot in brules for ch in riche.cites[CHAMBERY].chantiers))
    gestes = [e for e in journal if e["raison"].get("regle") == "maison_brulee_se_releve"]
    assert [e["intention"]["lot"] for e in gestes[:4]] == sorted(brules)[:4] and max(ouverts) == 4 and ouverts[:4] == [1, 2, 3, 4]
    assert all("refus" not in e and e["intention"]["usage"] == ville.maisons[e["intention"]["lot"]].usage and e["raison"]["brulee_au_tick"] == 0 for e in gestes)
    riche.greniers[SAVOIE][NOURRITURE] = 0.0
    riche.cites = {CHAMBERY: C.bruler(ville, brules, 0)}
    avant = len(journal)
    ia.jouer_ia(riche, journal, maisons)
    assert not [e for e in journal[avant:] if e["raison"].get("regle") == "maison_brulee_se_releve"]


# --- Le livre et le service ------------------------------------------------------------------------

def test_le_livre_dit_ce_que_le_plan_vaut(monde, ville, releve):
    for jour, frappe in ((0, {"feu": True, "maisons": 4}), (3, {"fievre": True})):
        monde.ticks_ecoules, monde.graine_des_villes = jour, ciel(Q.relever(C.lire_cite(monde, CHAMBERY), FOYERS), jour, **frappe)
        Q.avancer(monde)
    monde.ticks_ecoules = 5
    livre, lu = L.document_du_livre(monde, CHAMBERY), Q.document_des_quartiers(monde, CHAMBERY)
    plan, (feu,), (fievre,) = livre["plan"], livre["plan"]["incendies"], livre["plan"]["fievres"]
    assert plan["attendu"] == lu["attendu"] and plan["ans"] == 10
    # Les points d'eau, du plus sale au plus clair : chacun y mène, et ce qui le salit mène à ses maisons.
    assert [e["souillure"] for e in plan["eaux"]] == sorted((e["souillure"] for e in plan["eaux"]), reverse=True) and sum(e["habitants"] for e in plan["eaux"]) == FOYERS * 5
    rue_basse = next(e for e in plan["eaux"] if e["nom"] == "Puits de la rue Basse")
    assert rue_basse["lieux"][0]["nom"] == rue_basse["nom"] and (plan["eaux"][0]["mot"], rue_basse["mot"]) == ("Infecte", "Sale")
    pire = rue_basse["souillent"][0]
    assert pire["usage"] == "tannerie" and pire["maisons"] == len(pire["lieux"]) > 0 and all(ville.maisons[lieu["lot"]].usage == "tannerie" for lieu in pire["lieux"])
    assert sum(s["part"] for s in rue_basse["souillent"]) == pytest.approx(1)
    # Chaque vue compte toutes les maisons, une fois, et mène à celles du pire mot.
    debout = C.lire_cite(monde, CHAMBERY).maisons
    for vue in plan["vues"]:
        assert sum(m["maisons"] for m in vue["mots"]) == len(debout) and sum(m["foyers"] for m in vue["mots"]) == FOYERS
        assert len(vue["lieux"]) == vue["mots"][vue["pire"]]["maisons"] > 0 and not any(m["maisons"] for m in vue["mots"][vue["pire"] + 1:])
    # Ce qui est arrivé, avec les kilos et les morts, et où.
    assert (feu["il_y_a_jours"], len(feu["lieux"]), feu["en_ruine"]) == (5, len(feu["lots"]), len(feu["lots"])) and feu["grain_kg"] > 0
    assert (fievre["il_y_a_jours"], fievre["en_cours"], fievre["lieux"][0]["nom"]) == (2, True, fievre["nom"])
    au_lit = next(b for b in livre["bras"] if b["metier"] == L.AU_LIT)
    assert au_lit["personnes"] == fievre["malades"] > 0 and len(au_lit["lieux"]) == len(Q.malades(monde, CHAMBERY))
    assert sum(b["personnes"] for b in livre["bras"]) == livre["habitants"]


def test_chaque_mesure_se_refait_a_la_main(monde, releve):
    """Les cinq vues d'une maison et la promesse de toute la ville, sur dix ans."""
    document, taille = Q.document_des_quartiers(monde, CHAMBERY), c.TAILLE_FOYER
    for maison in document["maisons"]:
        lot = maison["lot"]
        point = releve.boit[lot][0]
        attendu = (releve.sales[lot], 100 / releve.par_personne[lot] if releve.loges[lot] else 0.0, 10 * releve.attendues[point] * releve.prend.get(lot, 0.0),
                   1 - math.prod(1 - releve.brule[lot] for _an in range(10)), releve.chemins[lot])
        assert maison["mesures"] == pytest.approx(attendu, abs=1e-6)
    morts = sum(releve.loges[lot] * taille * (0.05 * releve.attendues[releve.boit[lot][0]] * releve.prend[lot] + 0.02 * releve.brule[lot]) for lot in releve.prend)
    assert document["attendu"] == pytest.approx({"incendies": 10 * sum(releve.departs.values()), "maisons": 10 * sum(releve.brule.values()),
                                                 "fievres": 10 * sum(releve.attendues), "morts": 10 * morts}, abs=1e-5)


def test_le_service_donne_les_quartiers():
    with ServeurMonde(("127.0.0.1", 0), 0, 0) as service:
        fil = threading.Thread(target=service.serve_forever, daemon=True)
        fil.start()
        lire = lambda chemin: requete_service(service.server_address[1], chemin)[:2]
        try:
            statut, document = lire(f"/cite/quartiers?cell={CHAMBERY}")
            assert statut == HTTPStatus.OK and document == json.loads(json.dumps(Q.document_des_quartiers(service.world, CHAMBERY)))
            assert lire(f"/cite/quartiers?cell={BISKRA}")[0] == HTTPStatus.NOT_FOUND and lire("/cite/quartiers?cell=x")[0] == HTTPStatus.BAD_REQUEST
        finally:
            service.shutdown()
            fil.join(timeout=5)
    assert [v["vue"] for v in document["vues"]] == list(Q.VUES) and all(len(v["mots"]) == len(v["seuils"]) + 1 for v in document["vues"])
    assert len(document["maisons"]) == 544 and document["incendies"] == document["fievres"] == []
    for maison in document["maisons"]:
        for vue, classe, mesure in zip(document["vues"], maison["classes"], maison["mesures"]):
            assert classe == sum(mesure >= seuil for seuil in vue["seuils"])


FIGEES = Path(__file__).resolve().parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"


def reponse_figee():
    """La ville au troisième jour : un puits creusé, un feu de plusieurs maisons avant-hier, une fièvre qui commence."""
    monde = World.charger(rng_seed=0)
    _poser(monde, Q.puits_voulu(C.lire_cite(monde, CHAMBERY), FOYERS)[0], C.PUITS, 1)
    for jour, frappe in ((0, {"feu": True, "maisons": 4}), (1, {}), (2, {"fievre": True})):
        monde.ticks_ecoules, monde.graine_des_villes = jour, ciel(Q.relever(C.lire_cite(monde, CHAMBERY), FOYERS), jour, **frappe)
        Q.avancer(monde)
    return _arrondi(Q.document_des_quartiers(monde, CHAMBERY))


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_quartiers import figer; figer()"`, depuis `jeu/`."""
    reponse = reponse_figee()
    (feu,), (fievre,) = reponse["incendies"], reponse["fievres"]
    assert len(feu["lots"]) == feu["en_ruine"] >= 4 and fievre["en_cours"] and any(p["lot"] is not None for p in reponse["points"])
    assert json.loads((FIGEES / "quartiers-chambery.json").read_text(encoding="utf-8")) == reponse


def figer():
    (FIGEES / "quartiers-chambery.json").write_text(json.dumps(reponse_figee(), ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


# --- Dix ans ------------------------------------------------------------------------------------------

def _dix_ans(monde):
    """Dix ans du monde entier, l'IA jouant tous les pays. Rend la ville au bout, et ce que ses feux et ses fièvres lui ont pris."""
    maisons, rng = toutes_les_maisons_de_l_ia(monde), random.Random(0)
    for tick in range(10 * c.CALENDAR_DAYS_PER_YEAR):
        jauges.avant_le_tick(monde)
        ia.jouer_ia(monde, [], maisons)
        engine.tick(monde, rng, tick)
    etat = monde.quartiers[CHAMBERY]
    return SimpleNamespace(gens=_bourg(monde).population, maisons=sum(len(i.lots) for i in etat.incendies), feux=len(etat.incendies),
                           morts=sum(e.morts for e in (*etat.incendies, *etat.fievres)), debout=len(C.lire_cite(monde, CHAMBERY).maisons))


@pytest.mark.longue
def test_dix_ans_sur_deux_plans_ne_font_pas_la_meme_ville(depart):
    """Le monde entier, l'IA comprise : deux villes aux mêmes maisons et aux mêmes gens, sous le même ciel."""
    bon, mauvais = (_dix_ans(dresser(copy.deepcopy(depart), deux_plans(FOYERS)[nom])) for nom in ("bon", "mauvais"))
    print(f"bon : {vars(bon)}\nmauvais : {vars(mauvais)}")
    assert mauvais.maisons > 2 * bon.maisons and mauvais.morts > 1.4 * bon.morts and bon.gens > mauvais.gens


@pytest.mark.longue
def test_une_ville_laissee_seule_dix_ans_ne_se_vide_pas(depart):
    """La ville de 1400, que l'IA tient : elle brûle et tombe malade, se relève, et garde ses gens et ses maisons."""
    ville = _dix_ans(copy.deepcopy(depart))
    print(f"1400 : {vars(ville)}")
    assert ville.feux > 0 and ville.morts > 0 and ville.gens > _bourg(depart).population and ville.debout >= len(C.lire_cite(depart, CHAMBERY).maisons)
