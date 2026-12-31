"""La monnaie et le trésor (`sim/monnaie.py`, `data/monnaie.toml`).

- La conservation : bourses, trésors et coffres en route valent toujours ce que le monde portait le premier
  jour, plus la frappe, moins l'usure ; et chaque trésor bouge de la somme de ses lignes.
- Les recettes : le minerai d'argent et d'or devient des pièces, l'impôt entame les bourses, le suzerain a sa
  part, une place prise se pille.
- Les dépenses : la cour, la solde (impayée, l'armée fond), les bâtiments ; ce qu'un geste engage est gardé.
- Les choix : l'impôt et le train de la cour, par le même chemin pour le joueur et l'IA, et ce qu'ils font aux
  jauges et aux départs.
"""
import copy
from dataclasses import replace
import math
import random
import tomllib

import pytest

import sim.constants as c
from sim import batiments as B, diplomatie as D, empire as E, engine, guerre as G, ia as IA, jauges as J, modificateurs as M, monnaie as MO, papes as P
from sim import intentions as I
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.lieux import accorder_marchandise
from sim.model import Cell, ecrire_stock_marchandise, lire_habitants_par_metier, lire_stock_marchandise
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE
SAVOIE = "grande-12"
JOURS = 59  # les premiers comptes, puis tout un mois avant les suivants


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return MO.charger_regles()


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


@pytest.fixture(scope="module")
def deux_mois(depart):
    """Deux mois du monde livré, IA comprise ; à chaque jour, l'écart de ses pièces à leur compte."""
    monde, rng, releve, ecarts = copy.deepcopy(depart), random.Random(0), [], []
    maisons = toutes_les_maisons_de_l_ia(monde)
    for _ in range(JOURS):
        J.avant_le_tick(monde)
        IA.jouer_ia(monde, releve, maisons)
        engine.tick(monde, rng, monde.ticks_ecoules)
        ecarts.append(_ecart(monde))
    return monde, releve, ecarts


def _ecart(monde):
    """Ce que le monde porte de pièces en trop, ou en moins, de ce que ses comptes disent."""
    etat = monde.monnaie
    return MO.total(etat) - (etat.depart + etat.frappe - etat.perdu)


def _maison(monde, identifiant):
    return next(m for m in monde.maisons if m.id == identifiant)


def _tenus(monde, maison):
    return [(cid, lieu.rang) for cid, cellule in sorted(monde.cells.items()) for lieu in cellule.lieux
            if lieu.maitre == maison]


def _document():
    with open(MO._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


# --- Les données -------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("pieces", "perte_par_an"), 1.5, "perte_par_an"),
    (("pieces", "par_habitant"), -1, "par_habitant"),
    (("solde", "part_des_deserteurs"), True, "part_des_deserteurs"),
    (("frappe", "metaux", "argent", "grammes_par_florin"), 0, "strictement positif"),
    (("frappe", "metaux", "cuivre"), {"teneur": 0.1, "grammes_par_florin": 9}, "metaux"),
    (("impot", "par_defaut"), "dime", "par_defaut"),
    (("cour", "trains"), [], "liste non vide"),
    (("lignes", "impot"), "", "un nom"),
    (("gabelle",), {}, "sections"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    MO.lire_regles(document)
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(MO.MonnaieInvalide, match=motif):
        MO.lire_regles(document)


def test_deux_niveaux_du_meme_nom_se_refusent():
    document = _document()
    document["impot"]["niveaux"].append(dict(document["impot"]["niveaux"][0]))
    with pytest.raises(MO.MonnaieInvalide, match="deux fois"):
        MO.lire_regles(document)


# --- Le premier jour ----------------------------------------------------------

def test_le_premier_jour_chaque_habitant_a_ses_pieces_dont_ses_maitres_ont_leur_part(depart, regles):
    etat = depart.monnaie
    par_habitant, poids = regles.pieces["par_habitant"], regles.pieces["poids_du_bourg"]
    attendu = par_habitant * sum(lieu.population * (poids if lieu.rang == 0 else 1)
                                 for cellule in depart.cells.values() for lieu in cellule.lieux)
    assert etat.depart == pytest.approx(attendu) and MO.total(etat) == pytest.approx(attendu)
    # Un lieu d'un vassal de la Savoie : son maître, puis la Savoie, ont leur part ; le reste est à ses gens.
    vassal = next(m for m in depart.maisons if m.suzerain == SAVOIE and _tenus(depart, m.id))
    cid, rang = _tenus(depart, vassal.id)[0]
    pieces = par_habitant * depart.cells[cid].lieux[rang].population * (poids if rang == 0 else 1)
    au_maitre, au_suzerain = regles.pieces["au_maitre_le_premier_jour"], regles.pieces["au_suzerain_le_premier_jour"]
    assert _maison(depart, SAVOIE).suzerain is None
    assert etat.bourses[cid][rang] == pytest.approx(pieces * (1 - au_maitre - au_suzerain))
    assert etat.tresors[vassal.id] > 0 and etat.tresors[SAVOIE] > 0
    assert set(etat.tresors) == {m.id for m in depart.maisons}


def test_un_monde_construit_a_la_main_n_a_pas_de_monnaie(regles):
    cellule = Cell(cell_id=1, area_km2=10.0, population=100, stocks={NOURRITURE: 1e4}, hunger_ticks=0,
                   food_deficit_kg=0.0, mortality_remainder=0.0, natalite_remainder=0.0, migration_remainder=0.0)
    monde = World(cells={1: cellule}, adjacency=[])
    assert monde.monnaie is None and "monnaie" not in monde.to_dict()
    MO.au_mois(monde)
    MO.avancer(monde)
    assert MO.payer(monde, "x", 10, MO.COUR, 1) == 0.0 and MO.tresor_de(monde, "x") == 0.0
    assert B.pieces_disponibles(monde, "x") is None


# --- La conservation ------------------------------------------------------------

def test_aucune_piece_ne_nait_ni_ne_se_perd_hors_de_la_frappe_et_de_l_usure(deux_mois):
    monde, releve, ecarts = deux_mois
    etat = monde.monnaie
    assert max(map(abs, ecarts)) < 1e-3, "des pièces sont nées ou ont disparu sans cause"
    # Tout ce qui déplace des pièces a joué, sinon la preuve ne dit rien.
    lignes = {ligne for compte in etat.comptes.values() for ligne in compte[MO.EN_COURS]}
    assert {MO.IMPOT, MO.VASSAUX, MO.MINES, MO.SUZERAIN, MO.COUR, MO.CHANTIERS} <= lignes
    assert etat.frappe > 0 and etat.perdu > 0 and etat.compte_le == c.FENETRE_FLUX_TICKS
    assert any(e["intention"]["type"] == "batir_dans_une_province" for e in releve)
    # Le juge voit une seule pièce de trop.
    fausse = copy.deepcopy(monde)
    next(iter(fausse.monnaie.bourses.values()))[0] += 1
    assert _ecart(fausse) == pytest.approx(1, abs=1e-3)


def test_chaque_tresor_bouge_de_la_somme_de_ses_lignes(deux_mois, depart):
    monde, _releve, _ecarts = deux_mois
    etat, avant = monde.monnaie, depart.monnaie.tresors
    bouges = {m: p - avant[m] for m, p in etat.tresors.items() if p != avant[m]}
    assert len(bouges) > 1000
    for maison, ecart in bouges.items():
        lignes = [pieces for mois in etat.comptes[maison].values() for pieces in mois.values()]
        assert math.fsum(lignes) == pytest.approx(ecart, abs=1e-6), maison
    assert all(p >= 0 for p in etat.tresors.values()) and all(p >= 0 for b in etat.bourses.values() for p in b)


def test_les_comptes_d_un_jour_ne_se_font_qu_une_fois(monde):
    """Un jour rejoué parce que l'IA a échoué retrouve les comptes déjà faits."""
    monde.ticks_ecoules = c.FENETRE_FLUX_TICKS
    MO.au_mois(monde)
    une_fois = monde.monnaie.en_document()
    MO.au_mois(monde)
    assert monde.monnaie.en_document() == une_fois
    monde.ticks_ecoules += c.FENETRE_FLUX_TICKS
    MO.au_mois(monde)
    assert monde.monnaie.en_document() != une_fois


# --- Les recettes -----------------------------------------------------------------

def test_le_minerai_du_mois_devient_des_pieces_dont_le_maitre_a_sa_part(monde, regles):
    cid = next(cid for cid, raw in sorted(monde.carte.items())
               if any(g["ressource"] == "argent" for g in raw.get("gisements") or ()))
    cellule, etat = monde.cells[cid], monde.monnaie
    maitre, avant = cellule.lieux[0].maitre, etat.bourses[cid][0]
    ecrire_stock_marchandise(cellule, "argent", 1000.0)
    accorder_marchandise(cellule, "argent")
    MO._frapper(monde, etat, regles)
    metal = regles.frappe["metaux"]["argent"]
    pieces = 1000.0 * metal["teneur"] * MO.GRAMMES_PAR_KG / metal["grammes_par_florin"]
    part = regles.frappe["part_du_maitre"]
    assert etat.frappe == pytest.approx(pieces) and etat.fondu_kg == 1000.0
    assert etat.bourses[cid][0] - avant == pytest.approx(pieces * (1 - part))
    assert [(m, l, p) for coffres in etat.en_route.values() for (m, l), p in coffres.items()] == [
        (maitre, MO.MINES, pytest.approx(pieces * part))]
    assert all(lire_stock_marchandise(entite, "argent") == 0.0 for entite in (cellule, *cellule.lieux))


def test_le_minerai_a_frapper_ne_se_faconne_pas_en_objet(monde):
    cellule = monde.cells[next(iter(monde.cells))]
    for marchandise in ("argent", "or", "fer"):
        ecrire_stock_marchandise(cellule, marchandise, 100.0)
        accorder_marchandise(cellule, marchandise)
    engine._apply_fabrication(cellule)
    assert lire_stock_marchandise(cellule, "argent") == lire_stock_marchandise(cellule, "or") == 100.0
    assert lire_stock_marchandise(cellule, "fer") < 100.0, "le fer ne s'est pas façonné : l'épreuve ne juge rien"


def test_l_impot_entame_chaque_bourse_et_voyage_jusqu_au_tresor(monde, regles):
    etat = monde.monnaie
    MO.fixer_impot(monde, SAVOIE, "ecrasant")
    monde.modificateurs = [*monde.modificateurs, M.Pose("essai", "Essai", "impot", 0.5, "loi:essai", ("pays", SAVOIE), 0, None)]
    avant = copy.deepcopy(etat.bourses)
    MO._lever_l_impot(monde, etat, regles)
    routes, vus, lecture, sans_pape = monde.routes_des_lieux, 0, D.Lecture(monde), E.charger_regles().obedience["sans_pape_impot"]
    attendus = {}
    for cid, (indices, durees) in routes.par_cellule.items():
        for rang, (indice, jours) in enumerate(zip(indices, durees)):
            if indice < 0:
                assert etat.bourses[cid][rang] == avant[cid][rang]
                continue
            maison = routes.noms[indice]
            taux = regles.niveaux["ecrasant"].par_mois * 1.5 if maison == SAVOIE else regles.niveaux["coutume"].par_mois
            # Un pays sans pape garde aussi les taxes que le sien levait, jusque chez ses vassaux.
            taux *= 1 + sans_pape * (monde.eglise.obediences.get(lecture.tete(maison)) == P.NEUTRE)
            pris = avant[cid][rang] * taux
            assert etat.bourses[cid][rang] == pytest.approx(avant[cid][rang] - pris)
            cle = (monde.ticks_ecoules + jours - 1, maison)
            attendus[cle] = attendus.get(cle, 0.0) + pris
            vus += maison == SAVOIE
    recus = {(t, m): p for t, coffres in etat.en_route.items() for (m, ligne), p in coffres.items() if ligne == MO.IMPOT}
    assert vus and recus == pytest.approx(attendus)


def test_un_bourg_assiege_ne_paie_pas_l_impot(monde, regles):
    cid = _maison(monde, SAVOIE).cell_id
    avant = list(monde.monnaie.bourses[cid])
    monde.armees = [G.Armee(0, "grande-10", cid, 0, ((cid, 0, 100),), 0.0, 0, siege=cid)]
    assert G.places_assiegees(monde) == {cid}
    MO._lever_l_impot(monde, monde.monnaie, regles)
    assert monde.monnaie.bourses[cid][0] == avant[0]
    assert all(apres < pieces for apres, pieces in zip(monde.monnaie.bourses[cid][1:], avant[1:]))


def test_le_suzerain_recoit_sa_part_des_recettes_ordinaires_et_d_elles_seules(monde, regles):
    etat, dus = monde.monnaie, monde.dus_des_vassaux.routes
    vassal, (_suzerain, jours) = next((v, r) for v, r in sorted(dus.items()) if r[0] == SAVOIE)
    avant = dict(etat.tresors)
    MO.envoyer(etat, 0, vassal, MO.IMPOT, 100.0)
    MO.envoyer(etat, 0, vassal, MO.BUTIN, 40.0)
    MO.avancer(monde)
    part = regles.impot["part_due_au_suzerain"]
    assert etat.tresors[vassal] - avant[vassal] == pytest.approx(140 - 100 * part)
    assert etat.comptes[vassal][MO.EN_COURS] == {MO.IMPOT: 100.0, MO.BUTIN: 40.0, MO.SUZERAIN: -100 * part}
    assert etat.en_route == {jours: {(SAVOIE, MO.VASSAUX): 100 * part}} and etat.tresors[SAVOIE] == avant[SAVOIE]
    monde.ticks_ecoules = jours
    MO.avancer(monde)
    assert etat.tresors[SAVOIE] - avant[SAVOIE] == pytest.approx(100 * part) and etat.en_route == {}


def test_un_suzerain_hors_de_la_carte_recoit_sa_part_par_la_mer_et_la_depense_chez_ses_vassaux(monde, regles):
    etat, dus = monde.monnaie, monde.dus_des_vassaux
    vassaux = {}
    for vassal, suzerain in sorted(dus.par_mer.items()):
        assert _maison(monde, suzerain).cell_id is None and _maison(monde, vassal).suzerain == suzerain
        vassaux.setdefault(suzerain, []).append(vassal)
    assert vassaux and not set(dus.par_mer) & set(dus.routes), "aucun suzerain hors carte : l'épreuve ne juge rien"
    for suzerain, siens in vassaux.items():
        avant, part = dict(etat.tresors), regles.impot["part_due_au_suzerain"]
        MO.envoyer(etat, monde.ticks_ecoules, siens[0], MO.IMPOT, 100.0)
        MO.avancer(monde)
        arrivee = monde.ticks_ecoules + c.JOURS_DE_MER
        assert etat.en_route == {arrivee: {(suzerain, MO.VASSAUX): 100 * part}}
        monde.ticks_ecoules = arrivee
        MO.avancer(monde)
        assert etat.tresors[suzerain] - avant[suzerain] == pytest.approx(100 * part)
        # Sa cour se tient chez le plus peuplé de ses vassaux : ses pièces ne quittent pas le monde.
        sieges = {(v.cell_id, v.rang): monde.cells[v.cell_id].lieux[v.rang].population
                  for v in (_maison(monde, vassal) for vassal in siens)}
        cid, rang = max(sieges, key=sieges.get)
        tresor, bourse = etat.tresors[suzerain], etat.bourses[cid][rang]
        etat.comptes[suzerain] = {MO.EN_COURS: {}, MO.CLOS: {MO.VASSAUX: 80.0}}
        engagees = {m.id: math.inf for m in monde.maisons if m.id != suzerain}
        MO._tenir_les_cours(monde, etat, regles, engagees)
        train = regles.trains[regles.cour["par_defaut"]]
        depense = min(tresor, train.des_recettes * 80.0 + train.du_tresor * tresor)
        assert depense > 0 and etat.tresors[suzerain] == pytest.approx(tresor - depense)
        assert etat.bourses[cid][rang] == pytest.approx(bourse + depense)


@pytest.mark.parametrize("capitale", [True, False])
def test_une_place_prise_se_pille_et_le_tresor_du_vaincu_avec_sa_capitale(monde, regles, capitale):
    etat, vainqueur, vaincu = monde.monnaie, "grande-10", SAVOIE
    cid = _maison(monde, SAVOIE).cell_id
    if not capitale:
        # Un bourg que la Savoie tient sans y siéger.
        cid = next(m.cell_id for m in monde.maisons if m.suzerain == SAVOIE and m.cell_id != cid)
        assert G.transmettre(monde, cid, monde.cells[cid].lieux[0].maitre, SAVOIE)
    bourse, tresor = etat.bourses[cid][0], etat.tresors[vaincu]
    armee = G.Armee(0, vainqueur, cid, 0, ((cid, 0, 100),), 0.0, 0, siege=cid)
    monde.armees = [armee]
    G.tomber(monde, armee)
    pille = bourse * regles.butin["de_la_bourse"]
    pris = tresor * regles.butin["du_tresor"] if capitale else 0.0
    assert monde.cells[cid].lieux[0].maitre == vainqueur
    assert etat.bourses[cid][0] == pytest.approx(bourse - pille) and etat.tresors[vaincu] == pytest.approx(tresor - pris)
    jours = monde.routes_des_lieux.par_cellule[cid][1][0]
    assert etat.en_route == {jours: {(vainqueur, MO.BUTIN): pytest.approx(pille + pris)}}
    assert _ecart(monde) == pytest.approx(0, abs=1e-3)


# --- Les dépenses -------------------------------------------------------------------

def test_la_cour_depense_au_siege_et_laisse_ce_qu_un_geste_engage(monde, regles):
    etat, savoie = monde.monnaie, _maison(monde, SAVOIE)
    tresor, bourse = etat.tresors[SAVOIE], etat.bourses[savoie.cell_id][savoie.rang]
    etat.comptes[SAVOIE] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: 1000.0, MO.VASSAUX: 500.0, MO.BUTIN: 9999.0}}
    MO.tenir_la_cour(monde, SAVOIE, "fastueuse")
    MO._tenir_les_cours(monde, etat, regles, {})
    train = regles.trains["fastueuse"]
    depense = train.des_recettes * 1500.0 + train.du_tresor * tresor
    assert etat.tresors[SAVOIE] == pytest.approx(tresor - depense)
    assert etat.bourses[savoie.cell_id][savoie.rang] == pytest.approx(bourse + depense)
    # Un moulin déposé engage son prix : la cour ne prend que le reste.
    monde.greniers[SAVOIE][NOURRITURE] = 1e6
    prix = B.cout_pieces(monde, B.charger_types()["moulin"], savoie.cell_id)
    etat.tresors[SAVOIE] = prix + 1.0
    recevoir_intention(monde, {"type": "batir_dans_une_province", "maison": SAVOIE, "cell": savoie.cell_id, "nature": "moulin"})
    assert I.pieces_engagees(monde) == {SAVOIE: prix} and I.pieces_libres(monde, SAVOIE) == 1.0
    MO._tenir_les_cours(monde, etat, regles, I.pieces_engagees(monde))
    assert etat.tresors[SAVOIE] == pytest.approx(prix)


def _armee(monde, hommes=1000, siege=None):
    """Mille Savoyards levés dans les lieux de Chambéry, retirés de leurs habitants."""
    cid = _maison(monde, SAVOIE).cell_id
    cellule = monde.cells[cid]
    moitie = hommes // 2
    rangs = [lieu.rang for lieu in cellule.lieux if lieu.maitre == SAVOIE][:2]
    for rang in rangs:
        cellule.lieux[rang].population -= moitie
        G._changer_paysans(cellule, -moitie)
    armee = G.Armee(0, SAVOIE, cid, 0, tuple((cid, rang, moitie) for rang in rangs), 0.0, 0, siege=siege)
    monde.armees = [armee]
    return armee


def _vivants(monde):
    return (sum(l.population for cel in monde.cells.values() for l in cel.lieux) + sum(a.hommes for a in monde.armees),
            sum(cel.population for cel in monde.cells.values()) + sum(a.hommes for a in monde.armees),
            sum(lire_habitants_par_metier(cel).get(c.METIER_PAYSANS, 0) for cel in monde.cells.values())
            + sum(a.hommes for a in monde.armees))


def test_une_armee_payee_tient_et_une_armee_impayee_rentre_peu_a_peu(monde, regles):
    etat, armee = monde.monnaie, _armee(monde)
    du, avant = armee.hommes * regles.solde["par_homme_et_par_mois"], _vivants(monde)
    etat.tresors[SAVOIE] = du + 10.0
    bourse = etat.bourses[armee.cell_id][0]
    MO._payer_les_soldes(monde, etat, regles, {})
    assert etat.tresors[SAVOIE] == pytest.approx(10.0) and monde.armees == [armee]
    assert etat.bourses[armee.cell_id][0] == pytest.approx(bourse + du)
    # Le trésor n'a plus qu'un quart du dû : une part des trois quarts impayés rentre chez elle.
    etat.tresors[SAVOIE] = du / 4
    MO._payer_les_soldes(monde, etat, regles, {})
    partis = math.floor(armee.hommes * 0.75 * regles.solde["part_des_deserteurs"])
    assert partis > 0 and monde.armees[0].hommes == armee.hommes - partis and etat.tresors[SAVOIE] == 0.0
    assert _vivants(monde) == avant, "la désertion a créé ou perdu des gens"
    G.deserter(monde, monde.armees[0], monde.armees[0].hommes)
    assert monde.armees == [] and _vivants(monde) == avant


def test_une_armee_devant_une_place_depense_sa_solde_aux_champs(monde, regles):
    etat = monde.monnaie
    armee = _armee(monde, siege=_maison(monde, SAVOIE).cell_id)
    avant = list(etat.bourses[armee.cell_id])
    etat.tresors[SAVOIE] = 1e6
    MO._payer_les_soldes(monde, etat, regles, {})
    apres = etat.bourses[armee.cell_id]
    assert apres[0] == avant[0] and apres[1] > avant[1]


def test_un_batiment_se_paie_en_pieces_le_jour_ou_il_s_ouvre(monde):
    etat, cid = monde.monnaie, _maison(monde, SAVOIE).cell_id
    monde.greniers[SAVOIE][NOURRITURE] = 1e6
    types = B.charger_types()
    moulin = {"type": "batir_dans_une_province", "maison": SAVOIE, "cell": cid, "nature": "moulin"}
    prix, celui_de_la_grange = (B.cout_pieces(monde, types[nature], cid) for nature in ("moulin", "grange"))
    # Un prix de base, et tant par millier d'habitants que le bâtiment sert.
    habitants = monde.cells[cid].population
    assert prix == round(types["moulin"].pieces + types["moulin"].pieces_par_millier * habitants / 1000)
    assert prix > types["moulin"].pieces > 0
    monde.cells[cid].population = 0
    assert B.cout_pieces(monde, types["moulin"], cid) == types["moulin"].pieces
    monde.cells[cid].population = habitants
    etat.tresors[SAVOIE] = prix - 0.5
    devis = B.devis(monde, SAVOIE, cid, "moulin")
    assert devis["florins"] == prix and devis["manque_florins"] == 0.5
    assert devis["refus"] == f"le trésor ne suffit pas : {MO.dire_florins(prix)} à payer, {MO.dire_florins(prix - 1)} dans vos coffres"
    with pytest.raises(IntentionRefusee, match="le trésor ne suffit pas"):
        recevoir_intention(monde, moulin)
    etat.tresors[SAVOIE] = prix + celui_de_la_grange - 1.0
    recevoir_intention(monde, moulin)
    # Le moulin déposé a déjà pris ses pièces : la grange n'en trouve plus assez.
    with pytest.raises(IntentionRefusee, match="le trésor ne suffit pas"):
        recevoir_intention(monde, moulin | {"nature": "grange"})
    bourse = etat.bourses[cid][0]
    engine._appliquer_intentions(monde)
    assert etat.tresors[SAVOIE] == celui_de_la_grange - 1.0
    assert etat.bourses[cid][0] == pytest.approx(bourse + prix)
    assert etat.comptes[SAVOIE][MO.EN_COURS] == {MO.CHANTIERS: -prix}


@pytest.mark.parametrize("pieces, dit", [(0.4, "0 florin"), (1, "1 florin"), (2.9, "2 florins"), (12345, "12\u00a0345 florins")])
def test_les_florins_se_lisent_entiers(pieces, dit):
    assert MO.dire_florins(pieces) == dit


# --- Les choix ------------------------------------------------------------------------

def test_l_impot_et_la_cour_se_reglent_par_une_intention(monde):
    impot = {"type": "fixer_impot", "maison": SAVOIE, "niveau": "lourd"}
    cour = {"type": "tenir_la_cour", "maison": SAVOIE, "train": "fastueuse"}
    for faux, motif in ((impot | {"maison": "personne"}, "maison inconnue"), (impot | {"niveau": "dime"}, "niveau invalide"),
                        (impot | {"niveau": 3}, "niveau invalide"), (cour | {"train": None}, "train invalide")):
        with pytest.raises(IntentionRefusee, match=motif):
            recevoir_intention(monde, faux)
    # Redonné avant le tick, un réglage remplace celui qui attend ; les deux réglages cohabitent.
    for geste in (impot | {"niveau": "leger"}, cour, impot):
        recevoir_intention(monde, geste)
    assert monde.intentions_en_attente == [I.FixerImpot(SAVOIE, "lourd"), I.TenirLaCour(SAVOIE, "fastueuse")]
    engine._appliquer_intentions(monde)
    assert monde.monnaie.impots == {SAVOIE: "lourd"} and monde.monnaie.cours == {SAVOIE: "fastueuse"}


def test_un_impot_lourd_chasse_des_foyers_et_use_la_concorde(monde, regles):
    regles_des_jauges = J.charger_regles()

    def poses():
        return [(p.grandeur, p.valeur, p.source, p.cible) for p in monde.modificateurs if p.source.startswith("impot:")]

    temoin = copy.deepcopy(monde)
    MO.fixer_impot(monde, SAVOIE, "lourd")
    MO.tenir_la_cour(monde, SAVOIE, "fastueuse")
    lourd = regles.niveaux["lourd"]
    assert lourd.departs > 0 > lourd.concorde
    assert poses() == [("departs", lourd.departs, f"impot:{SAVOIE}", ("pays", SAVOIE))]
    assert M.charger_mots_des_sources()["impot"] == "impôt"
    J.mettre_a_jour(monde, regles_des_jauges)
    J.mettre_a_jour(temoin, regles_des_jauges)
    chauffe, ordinaire = (J.etat(m, SAVOIE, regles_des_jauges) for m in (monde, temoin))
    assert chauffe["concorde"] - ordinaire["concorde"] == pytest.approx(lourd.concorde)
    assert chauffe["renom"] - ordinaire["renom"] == pytest.approx(regles.trains["fastueuse"].renom)
    # Un second niveau remplace le premier ; la coutume ne pose rien.
    MO.fixer_impot(monde, SAVOIE, "franchises")
    assert poses() == [("departs", regles.niveaux["franchises"].departs, f"impot:{SAVOIE}", ("pays", SAVOIE))]
    MO.fixer_impot(monde, SAVOIE, regles.impot["par_defaut"])
    assert poses() == [] and monde.monnaie.impots == {}


# --- L'IA -----------------------------------------------------------------------------

def _comptes_de_l_ia(monde, regles, mois, concorde=0.0, armee=False, train=None):
    """Ce que l'IA règle quand la Savoie a tant de mois de dépenses au trésor."""
    etat, regles_des_jauges = monde.monnaie, J.charger_regles()
    monde.armees = [G.Armee(0, SAVOIE, _maison(monde, SAVOIE).cell_id, 0, ((10433, 0, 100),), 0.0, 0)] if armee else []
    etat.comptes[SAVOIE] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: 2000.0, MO.COUR: -1000.0}}
    etat.tresors[SAVOIE] = mois * MO.depenses_courantes(monde, SAVOIE, regles)
    etat.cours = {} if train is None else {SAVOIE: train}
    monde.jauges[SAVOIE] = {**J.etat_initial(regles_des_jauges), "concorde": concorde}
    gestes = IA._propositions_de_comptes(monde, _maison(monde, SAVOIE), SAVOIE, regles_des_jauges, regles)
    for geste in gestes:
        recevoir_intention(monde, geste["intention"])
    monde.intentions_en_attente.clear()
    return {g["intention"].get("niveau", g["intention"].get("train")): g["raison"]["regle"] for g in gestes}


@pytest.mark.parametrize("cas, attendu", [
    ({"mois": 10}, {}),
    ({"mois": 1}, {"lourd": "comptes_a_court", "modeste": "comptes_a_court"}),
    ({"mois": 1, "armee": True}, {"ecrasant": "comptes_a_court", "modeste": "comptes_a_court"}),
    ({"mois": 1, "concorde": -1}, {"modeste": "comptes_a_court"}),
    ({"mois": 30}, {"fastueuse": "comptes_abondants"}),
    ({"mois": 10, "concorde": -0.5}, {"leger": "comptes_en_ordre"}),
    # On ne quitte la gêne ou l'abondance qu'en repassant par la réserve.
    ({"mois": 4, "train": "modeste"}, {"lourd": "comptes_a_court"}),
    ({"mois": 7, "train": "modeste"}, {"tenue": "comptes_en_ordre"}),
    ({"mois": 7, "train": "fastueuse"}, {}),
    ({"mois": 5, "train": "fastueuse"}, {"tenue": "comptes_en_ordre"}),
])
def test_l_ia_regle_son_impot_et_sa_cour_sur_ce_que_tient_son_tresor(monde, regles, cas, attendu):
    assert _comptes_de_l_ia(monde, regles, **cas) == attendu


def test_l_ia_ne_batit_ni_ne_leve_sans_pieces(monde, regles):
    savoie, types = _maison(monde, SAVOIE), B.charger_types()
    monde.greniers[SAVOIE][NOURRITURE] = 1e8
    etat = monde.monnaie
    etat.comptes[SAVOIE] = {MO.EN_COURS: {}, MO.CLOS: {MO.COUR: -100.0}}
    reserve = regles.ia["mois_de_reserve"] * 100.0
    etat.tresors[SAVOIE] = reserve + B.cout_pieces(monde, types["moulin"], savoie.cell_id) - 1
    assert IA._proposition_de_batiment(monde, savoie, SAVOIE, types) is None
    etat.tresors[SAVOIE] += 1
    assert IA._proposition_de_batiment(monde, savoie, SAVOIE, types)["intention"]["nature"] == "moulin"
    # La levée : autant d'hommes que le trésor en paie `mois_de_solde` mois, personne sans lui.
    regles_de_guerre = G.charger_regles()
    portugal = _maison(monde, "grande-4")
    journees = types[regles_de_guerre.batiment_de_levee].journees
    monde.batiments_de_province = [B.BatimentDeProvince(0, regles_de_guerre.batiment_de_levee, portugal.cell_id, portugal.id,
                                                        journees, journees, False, 0, 0)]
    monde.greniers[portugal.id][NOURRITURE] = 1e8
    par_id = {m.id: m for m in monde.maisons}
    prix = regles.solde["par_homme_et_par_mois"] * regles.ia["mois_de_solde"]

    def leves(tresor):
        etat.tresors[portugal.id] = tresor
        gestes = IA._propositions_de_guerre(monde, portugal, portugal.id, regles_de_guerre, par_id)
        return sum(n for g in gestes if g["intention"]["type"] == "lever_armee" for _c, _r, n in g["intention"]["lieux"])

    assert leves(0.0) == 0
    assert leves(300 * prix + 1) == 300
    assert leves(1e9) > 300


# --- Le service -----------------------------------------------------------------------

def test_le_tresor_servi_dit_les_comptes_et_ce_que_chaque_choix_y_changerait(monde, regles):
    monde.ticks_ecoules = c.FENETRE_FLUX_TICKS
    _armee(monde, 500)
    document = MO.document_du_tresor(monde, SAVOIE)
    etat = monde.monnaie
    assert document["florins"] == etat.tresors[SAVOIE] == document["libres"]
    assert [n["id"] for n in document["impot"]["choix"]] == list(regles.niveaux)
    assert document["impot"]["choisi"] == regles.impot["par_defaut"] and document["cour"]["choisi"] == regles.cour["par_defaut"]
    prevues = {l["ligne"]: l["florins"] for l in document["prevu"]}
    assert document["solde_prevu"] == pytest.approx(sum(prevues.values()))
    assert [l["florins"] > 0 for l in document["prevu"]] == sorted((l["florins"] > 0 for l in document["prevu"]), reverse=True)
    assert prevues[MO.SOLDE] == -500 * regles.solde["par_homme_et_par_mois"]
    # Ce que l'impôt prévoit est ce que les comptes lèveront : la circulation du mois n'y change presque rien.
    MO.au_mois(monde)
    leve = sum(p for coffres in etat.en_route.values() for (m, l), p in coffres.items() if (m, l) == (SAVOIE, MO.IMPOT))
    assert prevues[MO.IMPOT] == pytest.approx(leve, rel=0.1)
    choisi = next(n for n in document["impot"]["choix"] if n["id"] == "coutume")
    assert choisi["florins"] == pytest.approx(prevues[MO.IMPOT])


def test_le_service_sert_le_tresor():
    from sim.tests.test_carte_servie import _service_local
    from sim.tests.test_monde import requete_service
    with _service_local() as (_serveur, port):
        statut, document, _ = requete_service(port, f"/tresor?maison={SAVOIE}")
        assert statut == 200 and document["maison"] == SAVOIE and document["florins"] > 0
        assert requete_service(port, "/tresor?maison=")[0] == 400
        assert requete_service(port, "/tresor?maison=personne")[0] == 404
