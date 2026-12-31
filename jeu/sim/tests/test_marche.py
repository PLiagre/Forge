"""Le prix du grain et le grenier des princes au marché (`sim/marche.py`, `data/marche.toml`).

- Le prix : celui du grain d'ici, ou celui d'une voisine rendu chez elle ; il monte quand le grain manque.
- Le commerce entre provinces : le grain qui arrive se paie, sur les pièces qu'on a, et aucune ne naît.
- Le grenier : l'ordre du prince vend ou achète une fois par mois, grain contre pièces.
"""
import copy
import math
import random
import tomllib

import pytest

import sim.constants as c
from sim import engine, guerre as G, intentions as I, marche as MA, monnaie as MO, negoce as N
from sim.model import lire_stock_marchandise
from sim.raisons import index_des_maisons
from sim.world import World

SAVOIE, MILAN = "grande-12", "grande-10"
CHAMBERY = 10433
NOURRITURE = c.MARCHANDISE_NOURRITURE


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return MA.charger_regles()


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 60
    return monde


def _document():
    with open(MA._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _ecart(monde):
    etat = monde.monnaie
    return MO.total(etat) - (etat.depart + etat.frappe - etat.perdu)


def _affamer(monde, cid, part):
    """Ne laisse à une province que cette part de son grain."""
    cellule = monde.cells[cid]
    for panier in (cellule, *cellule.lieux):
        panier.stocks[NOURRITURE] = panier.stocks.get(NOURRITURE, 0.0) * part


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("prix", "elasticite"), 2, "prix.elasticite"), (("prix", "florins_par_tonne"), True, "florins_par_tonne"),
    (("grenier", "par_defaut"), "donner", "par_defaut"), (("ia", "cher"), -1, "ia.cher"), (("sel",), {}, "sections")])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    MA.lire_regles(document)
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(MA.MarcheInvalide, match=motif):
        MA.lire_regles(document)


@pytest.mark.parametrize("champ, valeur", [("sens", 2), ("mois", -1), ("id", "vendre")])
def test_un_ordre_qui_ne_tient_pas_est_refuse(champ, valeur):
    document = _document()
    document["grenier"]["ordres"][0][champ] = valeur
    with pytest.raises(MA.MarcheInvalide, match="grenier.ordres"):
        MA.lire_regles(document)


def test_un_monde_construit_a_la_main_n_a_pas_de_marche():
    monde = World(cells={}, adjacency=[])
    assert monde.marche is None and "marche" not in monde.to_dict()
    MA.avancer(monde)
    MA.payer_le_grain(monde, [(1, 2, 100.0, 0)])
    assert MA.florins_du_mois(monde, SAVOIE) == 0.0


# --- Le prix ------------------------------------------------------------------------

def test_le_grain_qui_manque_encherit_jusqu_a_sa_borne(monde, regles):
    cellule, prix = monde.cells[CHAMBERY], []
    for part in (1.0, 0.5, 0.5, 0.1, 0.0):
        _affamer(monde, CHAMBERY, part)
        prix.append(MA.prix_du_grain_d_ici(cellule, regles))
    assert prix == sorted(prix) and prix[0] < prix[-1] == regles.prix["florins_par_tonne"] * regles.prix["au_plus"]
    cellule.stocks[NOURRITURE] = cellule.population * 1e6
    assert MA.prix_du_grain_d_ici(cellule, regles) == regles.prix["florins_par_tonne"] * regles.prix["au_moins"]


def test_une_province_paie_le_grain_de_sa_voisine_charroi_compris(monde, regles):
    """Le prix d'une terre qui n'a plus de grain est celui du voisinage, plus les journées de charroi ; jamais davantage."""
    _affamer(monde, CHAMBERY, 0.0)
    MA.etablir_les_prix(monde, regles)
    prix, reseau = monde.marche.prix, N.reseau_des_routes(monde, N.charger_regles())
    par_jour = {False: regles.prix["charroi_par_jour"], True: regles.prix["mer_par_jour"]}
    rendus = [prix[voisine] + jours * par_jour[mer] for voisine, _cout, jours, mer in reseau[CHAMBERY]]
    assert prix[CHAMBERY] == pytest.approx(min(rendus))
    assert prix[CHAMBERY] < MA.prix_du_grain_d_ici(monde.cells[CHAMBERY], regles)
    for cid, voisines in reseau.items():
        for voisine, _cout, jours, mer in voisines:
            assert prix[voisine] <= prix[cid] + jours * par_jour[mer] + 1e-9


def test_une_place_assiegee_ne_recoit_pas_le_prix_de_ses_voisines(monde, regles, monkeypatch):
    _affamer(monde, CHAMBERY, 0.0)
    monkeypatch.setattr(G, "places_assiegees", lambda _monde: {CHAMBERY})
    MA.etablir_les_prix(monde, regles)
    assert monde.marche.prix[CHAMBERY] == MA.prix_du_grain_d_ici(monde.cells[CHAMBERY], regles)


def test_les_prix_se_font_une_fois_par_mois(monde):
    avant = dict(monde.marche.prix)
    for cid in monde.cells:
        _affamer(monde, cid, 0.2)
    jours = []
    for _ in range(c.FENETRE_FLUX_TICKS):
        MA.avancer(monde)
        if monde.marche.prix != avant:
            jours.append(monde.ticks_ecoules % c.FENETRE_FLUX_TICKS)
            avant = dict(monde.marche.prix)
        monde.ticks_ecoules += 1
    assert jours == [MA.JOUR_DU_MARCHE]


# --- Le commerce entre provinces -----------------------------------------------------------

def test_le_grain_qui_arrive_se_paie_a_mi_chemin_des_deux_prix(monde, regles):
    source, receveur, kg = 10424, CHAMBERY, 50_000.0
    prix, bourses = monde.marche.prix, copy.deepcopy(monde.monnaie.bourses)
    MA.payer_le_grain(monde, [(source, receveur, kg, 0)])
    florins = kg / MA.KG_PAR_TONNE * (prix[source] + prix[receveur]) / 2
    apres = monde.monnaie.bourses
    assert math.fsum(bourses[receveur]) - math.fsum(apres[receveur]) == pytest.approx(florins)
    assert apres[source][0] - bourses[source][0] == pytest.approx(florins)
    assert abs(_ecart(monde)) < 1e-3


def test_une_province_ne_paie_jamais_plus_que_sa_part_du_jour(monde, regles):
    bourses = math.fsum(monde.monnaie.bourses[CHAMBERY])
    MA.payer_le_grain(monde, [(10424, CHAMBERY, 1e9, 0), (10435, CHAMBERY, 1e9, 0)])
    paye = bourses - math.fsum(monde.monnaie.bourses[CHAMBERY])
    assert paye == pytest.approx(bourses * regles.commerce["part_des_pieces_par_jour"]) and abs(_ecart(monde)) < 1e-3


def test_le_jour_du_moteur_fait_payer_ce_que_le_commerce_porte(monde, monkeypatch):
    portes = []
    original = MA.payer_le_grain
    monkeypatch.setattr(MA, "payer_le_grain", lambda m, transferts: (portes.extend(transferts), original(m, transferts)))
    for _ in range(3):
        engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    assert portes and all(kg > 0 for _source, _receveur, kg, _arete in portes) and abs(_ecart(monde)) < 1e-3


# --- Le grenier du prince ---------------------------------------------------------------------

def _ordonner(monde, maison, ordre):
    I.recevoir_intention(monde, {"type": "regler_le_grain", "maison": maison, "ordre": ordre}).appliquer(monde)
    monde.intentions_en_attente = []


def _tout_le_grain(monde):
    return math.fsum([*(panier.get(NOURRITURE, 0.0) for panier in monde.greniers.values()),
                      *(lire_stock_marchandise(cellule, NOURRITURE) for cellule in monde.cells.values())])


@pytest.mark.parametrize("ordre, vend", [("vendre", True), ("acheter", False)])
def test_le_grenier_vend_ou_achete_grain_contre_pieces(monde, regles, ordre, vend):
    fiche = index_des_maisons(monde)[SAVOIE]
    pain = MA.pain_du_mois_kg(monde, SAVOIE)
    monde.greniers[SAVOIE][NOURRITURE] = pain * (8 if vend else 2)
    grain, florins = monde.greniers[SAVOIE][NOURRITURE], MO.tresor_de(monde, SAVOIE)
    tout, bourg = _tout_le_grain(monde), lire_stock_marchandise(monde.cells[CHAMBERY].lieux[fiche.rang], NOURRITURE)
    _ordonner(monde, SAVOIE, ordre)
    kg, prix = MA.vente_du_mois(monde, fiche, regles.ordres[ordre], regles)
    assert (kg > 0 < prix) if vend else (kg < 0 > prix)
    assert MA.florins_du_mois(monde, SAVOIE) == pytest.approx(prix)
    # Le prince vend un peu au-dessous du prix et achète un peu au-dessus : la marge reste au marché.
    tonne = monde.marche.prix[fiche.cell_id]
    assert prix / kg * MA.KG_PAR_TONNE == pytest.approx(tonne * (1 - regles.grenier["marge"] * (1 if vend else -1)))
    MA._au_marche(monde, fiche, regles.ordres[ordre], regles)
    assert monde.greniers[SAVOIE][NOURRITURE] == pytest.approx(grain - kg)
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(florins + prix)
    assert lire_stock_marchandise(monde.cells[CHAMBERY].lieux[fiche.rang], NOURRITURE) == pytest.approx(bourg + kg)
    assert _tout_le_grain(monde) == pytest.approx(tout) and abs(_ecart(monde)) < 1e-3


def test_le_grenier_ne_vend_que_ce_qui_depasse_ses_mois_de_pain(monde, regles):
    fiche, pain = index_des_maisons(monde)[SAVOIE], MA.pain_du_mois_kg(monde, SAVOIE)
    ordre = regles.ordres["vendre"]
    monde.greniers[SAVOIE][NOURRITURE] = pain * ordre.mois * 0.9
    assert MA.vente_du_mois(monde, fiche, ordre, regles) == (0.0, 0.0)
    monde.greniers[SAVOIE][NOURRITURE] = pain * (ordre.mois + 0.5)
    assert MA.vente_du_mois(monde, fiche, ordre, regles)[0] == pytest.approx(pain * 0.5)
    assert MA.vente_du_mois(monde, fiche, regles.ordres["garder"], regles) == (0.0, 0.0)


def test_le_grenier_n_achete_pas_au_dela_de_son_tresor(monde, regles):
    fiche = index_des_maisons(monde)[SAVOIE]
    monde.greniers[SAVOIE][NOURRITURE] = 0.0
    kg, florins = MA.vente_du_mois(monde, fiche, regles.ordres["acheter"], regles, pieces_libres=100.0)
    assert florins == pytest.approx(-100.0 * regles.grenier["part_du_tresor"]) and kg < 0


def test_un_siege_ferme_le_marche_du_grenier(monde, regles, monkeypatch):
    fiche = index_des_maisons(monde)[SAVOIE]
    assert MA.refus_du_marche(monde, fiche) is None
    monkeypatch.setattr(G, "places_assiegees", lambda _monde: {CHAMBERY})
    monde.greniers[SAVOIE][NOURRITURE] = 1e9
    assert "assiégé" in MA.refus_du_marche(monde, fiche)
    assert MA.vente_du_mois(monde, fiche, regles.ordres["vendre"], regles) == (0.0, 0.0)


def test_un_ordre_tient_jusqu_au_suivant_et_garder_ne_s_ecrit_pas(monde, regles):
    _ordonner(monde, SAVOIE, "vendre")
    assert monde.marche.ordres == {SAVOIE: "vendre"} and MA.ordre_du_grenier(monde, SAVOIE, regles).id == "vendre"
    _ordonner(monde, SAVOIE, "garder")
    assert monde.marche.ordres == {}
    with pytest.raises(I.IntentionRefusee, match="ordre invalide"):
        I.recevoir_intention(monde, {"type": "regler_le_grain", "maison": SAVOIE, "ordre": "jeter"})
    vassal = next(m.id for m in monde.maisons if m.suzerain == SAVOIE)
    with pytest.raises(I.IntentionRefusee, match="le droit du prince"):
        I.recevoir_intention(monde, {"type": "regler_le_grain", "maison": vassal, "ordre": "vendre"})
