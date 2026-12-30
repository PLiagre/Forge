"""La cité (`sim/cite.py`, `data/cite.toml`) : bâtir sur un lot, améliorer, agrandir.

- Les données : cinq étapes dont les parts font 1, des effets sur des grandeurs que le moteur lit.
- Le geste : refusé avec sa raison, sans rien écrire ; le devis dit d'avance ce que le dépôt dira.
- Le chantier : chaque kilo de bois sort de la futaie, chaque planche de la halle, chaque kilo de pierre
  de la carrière, chaque journée est payée en grain au bourg ; les étapes montent dans leur ordre.
- L'effet : une maison pèse par ses foyers, une forteresse fait tenir la place plus longtemps.
- L'IA bâtit par le même chemin, et le joueur qui fait le même geste obtient le même monde.
"""
import copy
from http import HTTPStatus
import json
import math
from pathlib import Path
import random
import threading
import tomllib

import pytest

import sim.constants as c
from sim import cite as C, consignes as K, engine, guerre, ia, metiers as T, modificateurs as M, quartiers as Q
from sim.batiments import embaucher
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.montages import monter_un_siege
from sim.model import (contenus_des_paniers, ecrire_habitants_par_metier, effacer_ouvriers_des_lieux,
                       lire_habitants_par_metier)
from sim.plan import Plan, Rue
from sim.service import ServeurMonde
from sim.siege import Degat
from sim.site1400 import site_de, villes_dessinees
from sim.tests.test_monde import requete_service
from sim.world import World

CHAMBERY, SAVOIE, BISKRA = 10433, "grande-12", 10103
NOURRITURE = c.MARCHANDISE_NOURRITURE


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def riche(depart):
    monde = copy.deepcopy(depart)
    monde.greniers[SAVOIE][NOURRITURE] = 1e7
    return monde


def _document():
    with open(C._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _octets(monde):
    return json.dumps(monde.to_dict(), sort_keys=True, ensure_ascii=False)


def _batir(lot, usage="logis"):
    return {"type": "batir_sur_un_lot", "maison": SAVOIE, "cell": CHAMBERY, "lot": lot, "usage": usage}


def _ameliorer(lot):
    return {"type": "ameliorer_une_maison", "maison": SAVOIE, "cell": CHAMBERY, "lot": lot}


def _agrandir(ouvrage="forteresse"):
    return {"type": "agrandir_la_ville", "maison": SAVOIE, "cell": CHAMBERY, "ouvrage": ouvrage}


def _amenager(lot, usage):
    return {"type": "amenager_une_maison", "maison": SAVOIE, "cell": CHAMBERY, "lot": lot, "usage": usage}


def _fermee(monde):
    """Une boutique de 1400 que ses chalands ont quittée : elle peut servir à autre chose."""
    return next(b["lot"] for b in T.document_des_metiers(monde, CHAMBERY)["boutiques"] if not b["ouverte"])


def _nus(monde):
    return C.lots_nus(C.lire_cite(monde, CHAMBERY))


def _poser(monde, lot, usage, niveau):
    """Une maison finie, ou un puits, sans chantier."""
    cite = monde.cites.get(CHAMBERY, C.Cite())
    maisons = {m.lot: m for m in cite.maisons} | {lot: C.MaisonDeLot(lot, usage, niveau)}
    monde.cites = {CHAMBERY: C.replace(cite, maisons=tuple(maisons[rang] for rang in sorted(maisons)))}


def _pourvoir(monde):
    """La ville a tous les ateliers et tous les puits que son IA voudrait : bâtis d'avance, ils ne lui font plus envie."""
    while (voulu := T.atelier_voulu(monde, CHAMBERY)) is not None:
        usage, lot, _part, _amenager = voulu
        _poser(monde, lot, usage, 3)
    while (voulu := Q.puits_voulu(C.lire_cite(monde, CHAMBERY), 2185)) is not None:
        _poser(monde, voulu[0], C.PUITS, 1)


def _des_maisons(monde):
    """Les modificateurs que la cité a posés ; ceux des métiers (`sim.metiers`) ont leur source à eux."""
    return [p for p in monde.modificateurs if p.source.startswith(f"{C.SOURCE}:cite-")]


def _jour(monde):
    """Un jour de la cité seule : les bras de la veille rentrent aux champs, les dépôts s'appliquent, le chantier avance."""
    cellule = monde.cells[CHAMBERY]
    effacer_ouvriers_des_lieux(cellule.lieux)
    metiers = dict(lire_habitants_par_metier(cellule))
    metiers[c.METIER_PAYSANS] += metiers.pop(c.METIER_OUVRIERS, 0)
    ecrire_habitants_par_metier(cellule, metiers)
    engine._appliquer_intentions(monde)
    C.avancer(monde)
    monde.ticks_ecoules += 1


def _a_la_halle(monde, jours=10):
    """Tant de jours des métiers seuls : la scierie refait la réserve de planches qu'un chantier a prise."""
    for _ in range(jours):
        T.avancer(monde)


def _finir(monde, jours=2000):
    for _ in range(jours):
        _jour(monde)
        if not monde.cites[CHAMBERY].chantiers:
            return
    raise AssertionError(f"chantier inachevé après {jours} jours")


# --- Les données -------------------------------------------------------------

def test_les_donnees_de_la_cite():
    regles = C.charger_regles()
    assert regles.etapes == ["fondations", "charpente", "echafaudage", "murs", "toit"]
    assert len(regles.niveaux) == 3 and set(regles.usages) == {"logis", "echoppe", "etable"}
    # Plus une maison est riche, plus elle demande de pierre et de journées.
    assert [n["pierre_kg_par_m2"] for n in regles.niveaux] == sorted({n["pierre_kg_par_m2"] for n in regles.niveaux})
    assert [n["pose_journees_par_m2"] for n in regles.niveaux] == sorted({n["pose_journees_par_m2"] for n in regles.niveaux})
    # Tout ce que le site dessine a ses chiffres.
    site = site_de(CHAMBERY).document
    assert {o["sorte"] for o in site["forteresse"]["ouvrages"]} <= set(regles.ouvrages)
    assert villes_dessinees() == (CHAMBERY,)


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("niveaux", 0, "bois"), [0.5, 0.5, 0.5, 0.0, 0.0], "somme 1"),
    (("niveaux", 1, "pose"), [1.0], "une part par étape"),
    (("niveaux", 2, "poids"), 0.5, "poids croissants"),
    (("bois", "kg_par_journee"), 0, "positif"),
    (("chantiers", "bras_d_une_maison"), True, "positif"),
    (("usages", "logis", "grandeur"), "bonheur", "ne lit pas"),
    (("agrandir", "forteresse", "par_etape"), {"gloire": 1.0}, "ne lit pas"),
    (("ouvrages", "porte", "mesure"), "pouces", "inconnue"),
    (("mots_des_etapes",), {"toit": "Toit"}, "un mot par étape"),
    (("amenager", "pierre"), 1.5, "une part d'une maison neuve"), (("amenager", "pose"), 0, "positif"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    assert C.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(C.CiteInvalide, match=motif):
        C.lire_regles(document)
    del document["bois"]
    with pytest.raises(C.CiteInvalide, match="table bois absente"):
        C.lire_regles(document)


def test_une_maison_grandit_en_s_ameliorant(riche):
    """Une maison pauvre n'a qu'un étage ; son lot dit jusqu'où elle montera. Les maisons de 1400 suivent la même règle."""
    ville = C.lire_cite(riche, CHAMBERY)
    premieres = [ville.site.lots[rang] for rang in ville.premieres]
    assert len(premieres) > 500 and all(lot.etages == C.etages_de(lot, lot.niveau) for lot in premieres)
    haut = next(lot for lot in _nus(riche) if ville.lots[lot].etages == 2)
    assert [C.etages_de(ville.lots[haut], niveau) for niveau in (1, 2, 3)] == [1, 2, 2]
    recevoir_intention(riche, _batir(haut))
    _jour(riche)
    assert C.document_de_la_cite(riche, CHAMBERY)["chantiers"][0]["etages"] == 1
    _finir(riche)
    assert _servie(C.document_de_la_cite(riche, CHAMBERY), haut)["etages"] == 1
    recevoir_intention(riche, _ameliorer(haut))
    _jour(riche)
    assert C.document_de_la_cite(riche, CHAMBERY)["chantiers"][0]["etages"] == 2
    recevoir_intention(riche, _agrandir())
    _jour(riche)
    assert C.document_de_la_cite(riche, CHAMBERY)["chantiers"][1]["etages"] is None


# --- Le geste ----------------------------------------------------------------

def test_un_geste_impossible_est_refuse_avec_sa_raison(depart):
    monde = copy.deepcopy(depart)
    monde.greniers[SAVOIE][NOURRITURE] = 5000.0
    ville = C.lire_cite(monde, CHAMBERY)
    nu, bati, riche = _nus(monde)[0], next(iter(ville.maisons)), next(l for l, m in ville.maisons.items() if m.niveau == 3)
    avant = _octets(monde)
    for intention, motif in [
        (_batir(nu) | {"maison": "maison-inventee"}, "maison inconnue"),
        (_batir(nu) | {"maison": "seigneurie-6"}, "pas sur vos terres"),
        (_batir(nu) | {"cell": BISKRA}, "aucune ville dessinée"),
        (_batir(nu) | {"cell": True}, "aucune ville dessinée"),
        (_batir(10**6), "lot inconnu"), (_batir(True), "lot inconnu"), (_batir("12"), "lot inconnu"),
        (_batir(nu, "taverne"), "usage inconnu"),
        (_batir(bati), "porte déjà une maison"),
        (_ameliorer(nu), "aucune maison à améliorer"),
        (_ameliorer(riche), "au plus haut niveau"),
        (_amenager(nu, "forge"), "aucune maison à aménager"),
        (_amenager(bati, ville.maisons[bati].usage), "sert déjà à cela"),
        (_amenager(bati, "taverne"), "usage inconnu"), (_amenager(bati, None), "usage inconnu"),
        (_amenager(bati, "moulin"), "trop loin de la rivière"),
        ({k: v for k, v in _amenager(bati, "forge").items() if k != "usage"}, "champ manquant : usage"),
        (_agrandir("cathedrale"), "ouvrage inconnu"),
        (_agrandir(), r"grenier insuffisant : 21.600 kg de grain d'avance demandés, 5.000 kg disponibles"),
        ({k: v for k, v in _batir(nu).items() if k != "usage"}, "champ manquant : usage"),
        (_batir(nu) | {"niveau": 3}, "champ inconnu : niveau"),
    ]:
        with pytest.raises(IntentionRefusee, match=motif):
            recevoir_intention(monde, intention)
    assert _octets(monde) == avant and monde.intentions_en_attente == []
    # Un second dépôt sur le même lot se refuse, déposé puis ouvert.
    recevoir_intention(monde, _batir(nu))
    with pytest.raises(IntentionRefusee, match="commence demain"):
        recevoir_intention(monde, _batir(nu))
    _jour(monde)
    with pytest.raises(IntentionRefusee, match="déjà ouvert"):
        recevoir_intention(monde, _batir(nu))


def test_le_grenier_ne_promet_pas_deux_fois_le_meme_grain(depart):
    """Chaque dépôt compte l'avance des précédents, puis celle des chantiers ouverts."""
    monde = copy.deepcopy(depart)
    nus = _nus(monde)
    devis = lambda lot: C.devis(monde, SAVOIE, CHAMBERY, "maison", lot, "logis")
    premier, seul = devis(nus[0]), devis(nus[1])
    monde.greniers[SAVOIE][NOURRITURE] = premier["avance_kg"]
    recevoir_intention(monde, _batir(nus[0]))
    # Les planches de la halle ne se promettent pas deux fois non plus : au second, il faut plus de bois et de journées.
    second = devis(nus[1])
    assert second["planches_kg"] == T.en_stock_kg(monde, CHAMBERY, "planches") // 1 - premier["planches_kg"] < seul["planches_kg"]
    assert second["bois_kg"] > seul["bois_kg"] and second["journees"] > seul["journees"]
    monde.greniers[SAVOIE][NOURRITURE] = premier["avance_kg"] + second["avance_kg"] - 1
    with pytest.raises(IntentionRefusee, match="grenier insuffisant"):
        recevoir_intention(monde, _batir(nus[1]))
    engine._appliquer_intentions(monde)
    with pytest.raises(IntentionRefusee, match="grenier insuffisant"):
        recevoir_intention(monde, _batir(nus[1]))
    # Le premier chantier ouvert, ses planches parties, le devis du second n'a pas bougé.
    assert devis(nus[1]) | {"refus": None} == second | {"refus": None}
    monde.greniers[SAVOIE][NOURRITURE] += 1
    recevoir_intention(monde, _batir(nus[1]))


def test_une_rue_tracee_et_une_maison_neuve_ne_se_marchent_pas_dessus(riche):
    lot = _nus(riche)[0]
    terrain = site_de(CHAMBERY).lots[lot]
    points = ((terrain.ax - 1, terrain.ay - 1), (terrain.bx + 1, terrain.by + 1))
    plan = riche.plans[CHAMBERY]
    riche.plans[CHAMBERY] = Plan(rues=[*plan.rues, Rue(0, points, 4.0)], parcelles=plan.parcelles, batiments=plan.batiments,
                                 enceinte=plan.enceinte)
    with pytest.raises(IntentionRefusee, match="une rue ou une parcelle tracée passe sur ce lot"):
        recevoir_intention(riche, _batir(lot))
    riche.plans[CHAMBERY] = plan
    recevoir_intention(riche, _batir(lot))
    route = {"type": "tracer_route", "maison": SAVOIE, "cell": CHAMBERY, "points": [list(p) for p in points], "largeur_m": 4.0}
    with pytest.raises(IntentionRefusee, match=f"maison neuve du lot {lot} touchée"):
        recevoir_intention(riche, route)
    _finir(riche)
    with pytest.raises(IntentionRefusee, match=f"maison neuve du lot {lot} touchée"):
        recevoir_intention(riche, route)


# --- Le chantier ---------------------------------------------------------------

def test_chaque_kilo_a_son_bois_sa_carriere_et_son_salaire(riche):
    lot = _nus(riche)[0]
    devis = C.devis(riche, SAVOIE, CHAMBERY, "maison", lot, "logis")
    recevoir_intention(riche, _batir(lot))
    cellule, bourg = riche.cells[CHAMBERY], riche.cells[CHAMBERY].lieux[0]
    grenier = riche.greniers[SAVOIE]
    grain, etapes, vues = grenier[NOURRITURE], C.charger_regles().etapes, []
    repousse = C.charger_regles().bois["repousse_par_an"] / c.CALENDAR_DAYS_PER_YEAR
    au_bourg = contenus_des_paniers((bourg,), NOURRITURE)[0]
    a_la_halle = T.en_stock_kg(riche, CHAMBERY, "planches")
    while True:
        avant = riche.cites.get(CHAMBERY, C.Cite())
        _jour(riche)
        cite = riche.cites[CHAMBERY]
        if not cite.chantiers:
            break
        chantier, etat = cite.chantiers[0], C.avancement(cite.chantiers[0])
        vues.append(etat.etape)
        assert 0 < chantier.bras <= C.charger_regles().chantiers["bras_d_une_maison"] and chantier.arret is None
        # La coupe de la veille a un peu repoussé ; ce qui manque de plus à la futaie est ce qui est arrivé au chantier.
        deja = C.avancement(avant.chantiers[0]).livre if avant.chantiers else dict.fromkeys(C.MATIERES, 0.0)
        assert cite.bois_coupe_kg == pytest.approx(avant.bois_coupe_kg * (1 - repousse) + etat.livre["bois"] - deja["bois"])
        assert cite.pierre_tiree_kg == pytest.approx(etat.livre["pierre"])
        # Les planches ont quitté la halle à l'ouverture, toutes à la fois.
        assert a_la_halle - T.en_stock_kg(riche, CHAMBERY, "planches") == pytest.approx(devis["planches_kg"])
        for matiere in C.MATIERES:
            assert -1e-6 <= etat.livre[matiere] - etat.monte[matiere] and etat.livre[matiere] <= devis[f"{matiere}_kg"] + 1e-6
        # Le grain du salaire n'a fait que changer de panier.
        paye = chantier.fourni * C.salaire_journee_kg(riche, CHAMBERY)
        assert grain - grenier[NOURRITURE] == pytest.approx(paye)
        assert contenus_des_paniers((bourg,), NOURRITURE)[0] - au_bourg == pytest.approx(paye)
        assert lire_habitants_par_metier(cellule)[c.METIER_OUVRIERS] == chantier.bras
    # Les étapes se suivent dans l'ordre des données ; aucune ne manque, même si la plus courte tient dans une journée.
    rangs = [etapes.index(etape) for etape in vues]
    assert list(dict.fromkeys(t.etape for t in chantier.taches)) == etapes
    assert rangs == sorted(rangs) and (rangs[0], rangs[-1]) == (0, len(etapes) - 1) and len(set(rangs)) >= len(etapes) - 1
    assert cite.maisons == (C.MaisonDeLot(lot, "logis", 1),)
    assert cite.pierre_tiree_kg == pytest.approx(devis["pierre_kg"]) and min(devis[f"{m}_kg"] for m in C.MATIERES) > 0
    assert 0.99 * devis["bois_kg"] < cite.bois_coupe_kg < devis["bois_kg"]
    assert grain - grenier[NOURRITURE] == pytest.approx(devis["grain_kg"])
    assert riche.ticks_ecoules == devis["jours"]


def test_une_etape_attend_ses_matieres(riche):
    """Rien ne se monte avec un kilo qui n'est pas arrivé : la pierre des fondations d'abord, puis les fondations."""
    recevoir_intention(riche, _batir(_nus(riche)[0]))
    _jour(riche)
    chantier = riche.cites[CHAMBERY].chantiers[0]
    assert [t.travail for t in chantier.taches if t.etape == "fondations"] == ["pierre", "pose"]
    for tache, suivante in zip(chantier.taches, chantier.taches[1:]):
        assert C.charger_regles().etapes.index(tache.etape) <= C.charger_regles().etapes.index(suivante.etape)
    for fourni in range(chantier.journees + 1):
        etat = C.avancement(C.replace(chantier, fourni=fourni))
        assert all(etat.monte[m] <= etat.livre[m] + 1e-9 for m in C.MATIERES)
    assert etat.monte == pytest.approx(etat.livre) and set(etat.par_etape.values()) == {(1, 1)}


def test_un_grand_ouvrage_ne_dort_pas_sur_sa_pierre(riche):
    """Une longue étape monte par tranches : jamais plus de quelques jours de matières au pied du mur."""
    recevoir_intention(riche, _agrandir())
    _jour(riche)
    chantier, regles = riche.cites[CHAMBERY].chantiers[0], C.charger_regles()
    bras, jours = regles.chantiers["bras_d_un_ouvrage"], regles.chantiers["tranche_jours"]
    tranche, pire, montees = [], 0, []
    for tache in chantier.taches:
        tranche.append(tache.journees)
        if tache.travail == C.POSE:
            assert sum(tranche) <= bras * jours + len(tranche)
            tranche = []
    for fourni in range(0, chantier.journees, 97):
        etat = C.avancement(C.replace(chantier, fourni=fourni))
        pire = max(pire, etat.livre["pierre"] - etat.monte["pierre"])
        montees.append(etat.par_etape["murs"][1])
    assert 0 < pire < bras * jours * regles.pierre["kg_par_journee"]
    assert montees == sorted(montees) and len(set(montees)) > 20  # le mur monte tout au long de son étape


def test_une_maison_s_ameliore_deux_fois_et_garde_son_lot(riche):
    lot = _nus(riche)[0]
    recevoir_intention(riche, _batir(lot, "echoppe"))
    _finir(riche)
    couts = []
    for niveau in (2, 3):
        _a_la_halle(riche)
        couts.append(C.devis(riche, SAVOIE, CHAMBERY, "maison", lot))
        recevoir_intention(riche, _ameliorer(lot))
        _finir(riche)
        assert riche.cites[CHAMBERY].maisons == (C.MaisonDeLot(lot, "echoppe", niveau),)
    assert couts[0]["vers"] == 2 and couts[1]["pierre_kg"] > couts[0]["pierre_kg"] and couts[1]["jours"] > couts[0]["jours"]
    with pytest.raises(IntentionRefusee, match="au plus haut niveau"):
        recevoir_intention(riche, _ameliorer(lot))
    # Ce que l'ancienne maison rend n'est pas abattu une seconde fois.
    regles, terrain = C.charger_regles(), site_de(CHAMBERY).lots[lot]
    plancher = C.aire_du_contour(site_de(CHAMBERY).emprise(terrain)) * (1 + C.etages_de(terrain, 1))
    attendu = plancher * (regles.niveaux[1]["bois_kg_par_m2"] - regles.bois["ressert"] * regles.niveaux[0]["bois_kg_par_m2"])
    # Les planches de la halle en remplacent une part, chacune le bois vert qu'elle a pris.
    assert couts[0]["planches_kg"] > 0
    assert couts[0]["bois_kg"] + regles.planches["bois_vert_par_kg"] * couts[0]["planches_kg"] == pytest.approx(attendu, abs=len(regles.etapes))


def test_une_boutique_fermee_devient_une_forge_sans_perdre_son_toit(riche):
    """Aménager change l'usage d'une maison debout : on y vit pendant les travaux, et son niveau ne bouge pas."""
    lot, regles, ville = _fermee(riche), C.charger_regles(), C.lire_cite(riche, CHAMBERY)
    debout, foyers = ville.maisons[lot], sum(l["foyers"] for l in T.document_des_metiers(riche, CHAMBERY)["logis"])
    devis = C.devis(riche, SAVOIE, CHAMBERY, "maison", lot, "forge")
    assert (debout.usage, devis["geste"], devis["de"], devis["vers"], devis["refus"]) == ("echoppe", "amenager", debout.niveau, debout.niveau, None)
    assert devis["atelier"]["produit"] == "outils"
    # Bien moins que de la bâtir : la part que disent les données, en pierre comme en journées de pose.
    neuve = C._besoin_d_une_maison(regles, ville.site, ville.lots[lot], debout.niveau)
    assert devis["pierre_kg"] == pytest.approx(regles.amenager["pierre"] * neuve["pierre"], abs=1)
    assert devis["journees"] < neuve["pose"] / 2
    recevoir_intention(riche, _amenager(lot, "forge"))
    _jour(riche)
    cite = C.document_de_la_cite(riche, CHAMBERY)
    (chantier,) = cite["chantiers"]
    assert C.lire_cite(riche, CHAMBERY).maisons[lot] == debout and sum(l["foyers"] for l in T.document_des_metiers(riche, CHAMBERY)["logis"]) == foyers
    assert (chantier["lot"], chantier["usage"], chantier["vers"], chantier["amenagement"], chantier["etape_dite"]) == (lot, "forge", debout.niveau, True, "Aménagement")
    assert [(e["etape"], e["prevue"], e["monte"]) for e in chantier["etapes"][1:]] == [(e, False, 0) for e in regles.etapes[1:]]
    assert chantier["etapes"][0]["prevue"] and chantier["etapes"][0]["dite"] == "Aménagement" and 0 < chantier["etapes"][0]["part"] < 1
    with pytest.raises(IntentionRefusee, match="déjà ouvert"):
        recevoir_intention(riche, _ameliorer(lot))
    boutiques = {b["lot"] for b in T.document_des_metiers(riche, CHAMBERY)["boutiques"]}
    _finir(riche)
    apres = C.lire_cite(riche, CHAMBERY).maisons[lot]
    assert (apres.usage, apres.niveau) == ("forge", debout.niveau) and riche.cites[CHAMBERY].pierre_tiree_kg == pytest.approx(devis["pierre_kg"])
    assert {b["lot"] for b in T.document_des_metiers(riche, CHAMBERY)["boutiques"]} == boutiques - {lot}
    # Dès le lendemain, ses forgerons y travaillent, et font ce que le devis annonçait.
    T.avancer(riche)
    (atelier,) = [a for a in T.document_des_metiers(riche, CHAMBERY)["ateliers"] if a["lot"] == lot]
    assert atelier["ouvert"] and atelier["plein_kg"] == pytest.approx(devis["atelier"]["kg_par_jour"], rel=1e-6)
    assert C.document_de_la_cite(riche, CHAMBERY)["effets"] == []  # ce sont ses outils qui servent, pas ses murs


def test_une_maison_change_d_usage_autant_de_fois_qu_on_veut(riche):
    """Le poids d'un usage suit la maison : un logis neuf devenu forge ne fait plus naître personne, puis il reloge."""
    nu = _nus(riche)[0]
    recevoir_intention(riche, _batir(nu))
    _finir(riche)
    logis = _des_maisons(riche)
    assert [p.grandeur for p in logis] == ["natalite"]
    for usage, effets in (("forge", []), ("logis", [(p.grandeur, p.valeur) for p in logis])):
        recevoir_intention(riche, _amenager(nu, usage))
        _finir(riche)
        assert [(p.grandeur, p.valeur) for p in _des_maisons(riche)] == effets
    # On l'améliore ensuite comme une autre, et le devis sait toujours de quel geste il parle.
    gestes = {usage: C.devis(riche, SAVOIE, CHAMBERY, "maison", nu, usage)["geste"] for usage in (None, "logis", "tissage")}
    assert gestes == {None: "ameliorer", "logis": "ameliorer", "tissage": "amenager"}
    assert C.devis(riche, SAVOIE, CHAMBERY, "maison", _nus(riche)[0], "logis")["geste"] == "batir"


def test_sans_grain_le_chantier_attend_puis_reprend(riche):
    recevoir_intention(riche, _batir(_nus(riche)[0]))
    _jour(riche)
    reserve, riche.greniers[SAVOIE][NOURRITURE] = riche.greniers[SAVOIE][NOURRITURE], 0.0
    fourni = riche.cites[CHAMBERY].chantiers[0].fourni
    _jour(riche)
    arrete = riche.cites[CHAMBERY].chantiers[0]
    assert (arrete.fourni, arrete.bras, arrete.arret) == (fourni, 0, "sans_grain")
    riche.greniers[SAVOIE][NOURRITURE] = reserve
    _jour(riche)
    assert riche.cites[CHAMBERY].chantiers[0].fourni > fourni


def test_l_embauche_dit_pourquoi_personne_ne_vient(riche):
    cellule = riche.cells[CHAMBERY]
    assert embaucher(riche, CHAMBERY, SAVOIE, 5) == (5, None)
    assert embaucher(riche, CHAMBERY, "maison-sans-grenier", 5) == (0, "payeur_absent")
    ecrire_habitants_par_metier(cellule, {c.METIER_ARTISANS: cellule.population})
    assert embaucher(riche, CHAMBERY, SAVOIE, 5) == (0, "sans_bras")


# --- Les matières ----------------------------------------------------------------

def test_le_bois_se_coupe_au_plus_pres_et_repousse(riche):
    regles, site = C.charger_regles(), site_de(CHAMBERY)
    loin = [math.dist((0, 0), site.lisiere(site.futaie_m2[-1] * part)) for part in (0, 0.1, 0.5, 0.9, 1.0)]
    assert loin == sorted(loin) and loin[-1] > loin[0] > 100, "la coupe ne s'éloigne pas"
    assert sum(m2 for _x, _y, m2 in site.futaie) == pytest.approx(site.futaie_m2[-1])
    # Une coupe plus lointaine coûte des journées de charroi, aux grandes maisons surtout.
    grand = max(_nus(riche), key=lambda lot: C.aire_du_contour(site.emprise(site.lots[lot])))
    pres = C.devis(riche, SAVOIE, CHAMBERY, "maison", grand, "logis")
    riche.cites = {CHAMBERY: C.Cite(bois_coupe_kg=0.9 * site.futaie_m2[-1] * regles.bois["kg_par_m2"])}
    assert C.devis(riche, SAVOIE, CHAMBERY, "maison", grand, "logis")["journees"] > pres["journees"]
    # Laissée en paix, la coupe se referme lentement : deux pour cent en un an.
    coupe = riche.cites[CHAMBERY].bois_coupe_kg
    for _ in range(c.CALENDAR_DAYS_PER_YEAR):
        C.avancer(riche)
    assert riche.cites[CHAMBERY].bois_coupe_kg == pytest.approx(coupe * (1 - regles.bois["repousse_par_an"]), rel=1e-3)


def test_sans_bois_ni_pierre_rien_ne_s_ouvre(riche):
    regles, site = C.charger_regles(), site_de(CHAMBERY)
    riche.cites = {CHAMBERY: C.Cite(bois_coupe_kg=site.futaie_m2[-1] * regles.bois["kg_par_m2"])}
    with pytest.raises(IntentionRefusee, match="pas assez de bois"):
        recevoir_intention(riche, _batir(_nus(riche)[0]))
    riche.cites = {CHAMBERY: C.Cite(pierre_tiree_kg=float(site.document["carriere"]["pierre_kg"]))}
    with pytest.raises(IntentionRefusee, match="pas assez de pierre"):
        recevoir_intention(riche, _agrandir())


# --- La forteresse et l'enceinte -----------------------------------------------------

def test_la_forteresse_monte_etape_par_etape_jusqu_a_la_citadelle(riche):
    noms, site = [], site_de(CHAMBERY).document
    for etape in range(2, len(site["forteresse"]["etapes"]) + 1):
        devis = C.devis(riche, SAVOIE, CHAMBERY, "forteresse")
        assert (devis["de"], devis["vers"], devis["refus"]) == (etape - 1, etape, None)
        assert devis["pierre_kg"] > 1e6 and devis["jours"] > 30
        noms.append(devis["nom"])
        recevoir_intention(riche, _agrandir())
        _finir(riche)
        assert C.lire_cite(riche, CHAMBERY).etapes == {"forteresse": etape, "enceinte": 1}
    assert noms == site["forteresse"]["etapes"][1:]
    with pytest.raises(IntentionRefusee, match="La forteresse est achevée"):
        recevoir_intention(riche, _agrandir())


def test_l_enceinte_ne_compte_que_ses_pans_neufs(riche):
    site, regles = site_de(CHAMBERY), C.charger_regles()
    neufs, otes = C._neufs_et_otes(site, regles, "enceinte", 2)
    metres = [C._MESURES["metres"](o) for o in neufs if o["sorte"] == "courtine"]
    tour = sum(math.dist(a, b) for a, b in zip(site.document["enceintes"][1]["contour"], site.document["enceintes"][1]["contour"][1:]))
    assert 0.2 * tour < sum(metres) < 0.95 * tour, "les deux enceintes partagent leurs vieux pans"
    assert otes and not [o for o in otes if o in neufs]
    assert [o["sorte"] for o in neufs].count("porte") == 2  # la porte du pont ne bouge pas
    devis = C.devis(riche, SAVOIE, CHAMBERY, "enceinte")
    assert devis["nom"] == "Les faubourgs dans les murs" and devis["refus"] is None


def test_une_place_mieux_muree_tient_plus_longtemps(riche):
    regles = guerre.charger_regles()
    assert guerre.jours_de_faim_avant_la_chute(riche, CHAMBERY, regles) == regles.jours_de_faim_avant_la_chute == 30
    levee = M.facteur(riche, "levee", CHAMBERY, 1)
    riche.cites = {CHAMBERY: C.Cite(forteresse=3, enceinte=2)}
    C.poser_les_effets(riche, CHAMBERY)
    assert guerre.jours_de_faim_avant_la_chute(riche, CHAMBERY, regles) == math.ceil(30 * (1 + 2 * 0.40 + 0.60))
    assert M.facteur(riche, "levee", CHAMBERY, 1) == pytest.approx(levee + 0.2)
    # La faim qui prend une ville de 1400 ne suffit plus à prendre celle-ci.
    armee = guerre.Armee(0, "grande-1", CHAMBERY, 0, ((10103, 0, 500),), 1e6, 0, siege=CHAMBERY)
    riche.armees, riche.guerres = [armee], [guerre.Guerre(0, "grande-1", SAVOIE, 0)]
    riche.cells[CHAMBERY].lieux[0].duree_faim_ticks = 40
    guerre.avancer(riche)
    assert not riche.prises
    riche.cells[CHAMBERY].lieux[0].duree_faim_ticks = 80
    guerre.avancer(riche)
    assert [p["cell_id"] for p in riche.prises] == [CHAMBERY]


def test_devant_un_siege_le_chantier_attend_et_change_de_maitre_avec_la_place(riche):
    recevoir_intention(riche, _batir(_nus(riche)[0]))
    _jour(riche)
    fourni = riche.cites[CHAMBERY].chantiers[0].fourni
    riche.guerres = [guerre.Guerre(0, "grande-1", SAVOIE, 0)]
    riche.armees = [guerre.Armee(0, "grande-1", CHAMBERY, 0, ((10103, 0, 500),), 1e6, 0, siege=CHAMBERY)]
    _jour(riche)
    chantier = riche.cites[CHAMBERY].chantiers[0]
    assert (chantier.fourni, chantier.arret, chantier.maison) == (fourni, "place_assiegee", SAVOIE)
    guerre.tomber(riche, riche.armees[0])
    assert riche.cites[CHAMBERY].chantiers[0].maison == "grande-1" == riche.cells[CHAMBERY].lieux[0].maitre
    with pytest.raises(IntentionRefusee, match="pas sur vos terres"):
        recevoir_intention(riche, _batir(_nus(riche)[1]))


# --- Les effets -----------------------------------------------------------------------

def test_une_maison_pese_par_ses_foyers_et_son_niveau(riche):
    ville, regles = C.lire_cite(riche, CHAMBERY), C.charger_regles()
    lot, foyers = _nus(riche)[0], ville.foyers
    loges = ville.site.lots[lot].foyers
    for usage, grandeur in (("logis", "natalite"), ("echoppe", "commerce"), ("etable", "recolte")):
        au_bourg, ailleurs = (M.facteur(riche, grandeur, CHAMBERY, rang) for rang in (0, 1))  # ce qu'y font déjà les métiers
        for niveau, poids in enumerate((n["poids"] for n in regles.niveaux), start=1):
            riche.cites = {CHAMBERY: C.Cite(maisons=(C.MaisonDeLot(lot, usage, niveau),))}
            C.poser_les_effets(riche, CHAMBERY)
            gain = regles.usages[usage]["par_part_des_foyers"] * poids * loges / foyers
            assert M.facteur(riche, grandeur, CHAMBERY, 0) == pytest.approx(au_bourg + gain)
            assert M.facteur(riche, grandeur, CHAMBERY, 1) == ailleurs  # hors du bourg, rien
            assert len(_des_maisons(riche)) == 1
        riche.cites = {}
        C.poser_les_effets(riche, CHAMBERY)
    # Un atelier n'a pas d'effet à lui : ce sont ses biens qui en ont.
    riche.cites = {CHAMBERY: C.Cite(maisons=(C.MaisonDeLot(lot, "forge", 3),))}
    C.poser_les_effets(riche, CHAMBERY)
    assert _des_maisons(riche) == []
    # Une maison de 1400 améliorée ne compte que ce qu'elle gagne.
    vieux = next(m for m in ville.maisons.values() if m.niveau == 2 and m.usage == "logis")
    riche.cites = {CHAMBERY: C.Cite(maisons=(C.MaisonDeLot(vieux.lot, "logis", 3),))}
    C.poser_les_effets(riche, CHAMBERY)
    gain = regles.niveaux[2]["poids"] - regles.niveaux[1]["poids"]
    assert M.facteur(riche, "natalite", CHAMBERY, 0) == pytest.approx(1 + gain * ville.site.lots[vieux.lot].foyers / foyers)


def test_le_devis_dit_ce_que_le_chantier_fera(riche):
    """Coûts, durée et effet annoncés sont ceux qui se posent ; le refus annoncé est celui du dépôt."""
    nu = _nus(riche)[0]
    annonce = C.devis(riche, SAVOIE, CHAMBERY, "maison", nu, "logis")
    recevoir_intention(riche, _batir(nu))
    refuse = C.devis(riche, SAVOIE, CHAMBERY, "maison", nu, "logis")["refus"]
    with pytest.raises(IntentionRefusee) as refus:
        recevoir_intention(riche, _batir(nu))
    assert refuse == str(refus.value)
    engine._appliquer_intentions(riche)
    chantier = riche.cites[CHAMBERY].chantiers[0]
    assert chantier.journees == annonce["journees"]
    assert sum(t.kg for t in chantier.taches if t.travail == "bois") == annonce["bois_kg"]
    _finir(riche)
    (effet,) = annonce["effets"]
    assert (effet["grandeur"], effet["grandeur_dite"], effet["nom"]) == ("natalite", "Natalité", "Logis neufs")
    assert M.facteur(riche, "natalite", CHAMBERY, 0) == pytest.approx(1 + effet["valeur"])


# --- Le monde ---------------------------------------------------------------------------

def test_un_monde_qui_ne_batit_rien_ne_porte_que_la_coupe_de_sa_scierie(depart):
    assert depart.cites == {} and "cites" not in depart.to_dict()
    monde = copy.deepcopy(depart)
    engine.tick(monde, random.Random(0), numero_tick=0)
    assert monde.cites == {CHAMBERY: C.Cite(bois_coupe_kg=monde.metiers[CHAMBERY].tires["bois"])}


def test_memes_gestes_meme_monde_par_le_vrai_tick(riche):
    mondes = [riche, copy.deepcopy(riche)]
    for monde in mondes:
        nus, rng = _nus(monde), random.Random(0)
        recevoir_intention(monde, _batir(nus[0]))
        recevoir_intention(monde, _agrandir())
        for tick in range(9):
            engine.tick(monde, rng, numero_tick=tick)
    assert _octets(mondes[0]) == _octets(mondes[1])
    document = mondes[0].to_dict()["cites"][str(CHAMBERY)]
    assert document["ouverts"] == 2 and json.loads(json.dumps(document)) == document
    # Le jour entier du moteur : le chantier a avancé, la maison est faite, le salaire est dans les flux.
    assert [m["lot"] for m in document["maisons"]] == [nus[0]] and document["chantiers"][0]["fourni"] == 9 * 120
    assert sum(j.salaires.get(SAVOIE, 0) for j in mondes[0].flux.jours.values()) > 0


def _vouloir(monde, fiche, confie=K.CONFIES):
    """Le chantier que l'IA de cette maison ouvrirait à Chambéry, si on lui confie cela ; tout, pour une maison qu'elle joue."""
    return ia._proposition_de_cite(monde, fiche, SAVOIE, CHAMBERY, confie)


def test_l_ia_batit_par_le_meme_chemin_que_le_joueur(riche, monkeypatch):
    monde = riche
    (fiche,) = [m for m in ia.maisons_de_l_ia(monde) if ia._cle_du_grenier(m) == SAVOIE]
    _pourvoir(monde)  # ce que l'IA fait des métiers et de l'eau se prouve dans test_metiers.py et test_quartiers.py
    pourvue = monde.cites
    # Un grenier plein : la forteresse d'abord, puis l'enceinte ; un chantier à la fois.
    proposition = _vouloir(monde, fiche)
    assert proposition["intention"] == _agrandir() and proposition["raison"]["regle"] == "forteresse_quand_le_grenier_deborde"
    joueur = copy.deepcopy(monde)
    for m in (monde, joueur):
        recevoir_intention(m, dict(proposition["intention"]))
    assert _vouloir(monde, fiche) is None
    for m in (monde, joueur):
        _jour(m)
    assert _octets(monde) == _octets(joueur) and _vouloir(monde, fiche) is None
    # Un grenier juste au-dessus de sa réserve : la plus pauvre maison ; et une maison neuve quand les gens arrivent.
    monde.cites = pourvue
    reserve = ia._reserve_voulue(monde, ia._lieux_de_la_maison(monde, SAVOIE))["reserve_voulue_kg"]
    monde.greniers[SAVOIE][NOURRITURE] = reserve + 5000.0
    proposition = _vouloir(monde, fiche)
    ville, vues = C.lire_cite(monde, CHAMBERY), Q.document_des_quartiers(monde, CHAMBERY)["maisons"]
    menace = {m["lot"]: m["mesures"][Q.VUES.index(Q.FEU)] for m in vues}
    pauvre = min(ville.maisons.values(), key=lambda m: (m.niveau, -menace[m.lot], m.lot)).lot
    assert proposition["intention"] == _ameliorer(pauvre) and menace[pauvre] > 0
    monkeypatch.setattr(ia, "_partis_et_arrives_30j", lambda *_: (3, 8))
    nu = _nus(monde)[0]
    assert _vouloir(monde, fiche)["intention"] == _batir(nu, ville.site.lots[nu].usage)
    # Sous sa réserve, elle ne bâtit rien ; et ses chantiers ouverts comptent dans la réserve.
    monde.greniers[SAVOIE][NOURRITURE] = reserve
    assert _vouloir(monde, fiche) is None
    monde.greniers[SAVOIE][NOURRITURE] = 1e7
    recevoir_intention(monde, _agrandir())
    engine._appliquer_intentions(monde)
    dues = C.journees_restantes(monde, SAVOIE)[CHAMBERY] * C.salaire_journee_kg(monde, CHAMBERY)
    assert ia._reserve_voulue(monde, ia._lieux_de_la_maison(monde, SAVOIE))["reserve_voulue_kg"] == pytest.approx(reserve + dues)


# --- Le service ----------------------------------------------------------------------------

def _servie(cite, lot):
    (maison,) = [m for m in cite["maisons"] if m["lot"] == lot]
    return maison


def test_le_dessin_du_site_et_la_reponse_montrent_la_ville_du_monde(riche):
    """Unity dresse le dessin du site, puis ce que dit `/cite` : il ne doit rien lui manquer, pas même l'usage d'un atelier de 1400."""
    lots = site_de(CHAMBERY).lots
    recevoir_intention(riche, _batir(_nus(riche)[0]))
    _finir(riche)
    recevoir_intention(riche, _ameliorer(next(lot for lot, m in C.lire_cite(riche, CHAMBERY).maisons.items() if m.niveau == 1 and m.usage == "logis")))
    _finir(riche)
    ville = C.lire_cite(riche, CHAMBERY)
    montree = {lot: (lots[lot].usage, lots[lot].niveau, lots[lot].etages) for lot in ville.premieres}
    montree |= {m["lot"]: (m["usage"], m["niveau"], m["etages"]) for m in C.document_de_la_cite(riche, CHAMBERY)["maisons"]}
    assert montree == {lot: (m.usage, m.niveau, C.etages_de(lots[lot], m.niveau)) for lot, m in ville.maisons.items()}
    assert sum(m.usage != lots[lot].usage for lot, m in ville.premieres.items()) > 40


def test_le_service_donne_la_cite_ses_devis_et_ses_chantiers():
    with ServeurMonde(("127.0.0.1", 0), 0, 0) as service:
        fil = threading.Thread(target=service.serve_forever, daemon=True)
        fil.start()
        port = service.server_address[1]
        lire = lambda chemin: requete_service(port, chemin)[:2]
        poster = lambda corps: requete_service(port, "/intention", methode="POST", corps=json.dumps(corps).encode())[1]
        jouer = lambda n: requete_service(port, f"/tick?n={n}", methode="POST")
        try:
            statut, cite = lire(f"/cite?cell={CHAMBERY}")
            assert statut == HTTPStatus.OK
            assert (cite["maitre"], cite["forteresse"], cite["enceinte"], cite["chantiers"], cite["promis"]) == (SAVOIE, 1, 1, [], [])
            assert cite["ruines"] == cite["puits"] == []
            premieres = cite["maisons"]
            assert premieres and {m["usage"] for m in premieres} == set(T.charger_regles().ateliers) - {"moulin"}
            assert cite["grenier_kg"] == cite["promis_kg"] == 0
            assert cite["foyers"] == 2185 and cite["habitants"] == service.world.cells[CHAMBERY].lieux[0].population
            assert lire(f"/cite?cell={BISKRA}")[0] == HTTPStatus.NOT_FOUND and lire("/cite?cell=x")[0] == HTTPStatus.BAD_REQUEST
            nu = _nus(service.world)[0]
            base = f"/cite/devis?cell={CHAMBERY}&maison={SAVOIE}"
            statut, devis = lire(f"{base}&ouvrage=maison&lot={nu}&usage=logis")
            assert statut == HTTPStatus.OK and devis["refus"].startswith("grenier insuffisant") and devis["bois_kg"] > 0
            assert lire(f"{base}&lot={nu}")[0] == HTTPStatus.BAD_REQUEST
            assert lire(f"/cite/devis?cell={CHAMBERY}&maison=personne&ouvrage=forteresse")[0] == HTTPStatus.NOT_FOUND
            assert lire(f"{base}&ouvrage=maison&lot=-5&usage=logis")[1]["refus"].startswith("lot inconnu")
            # Tant que la maison n'est pas celle du joueur, rien ne se dépose.
            service.world.greniers[SAVOIE][NOURRITURE] = 1e6
            assert "départ non appliqué" in poster(_batir(nu))["erreur"]
            assert poster({"type": "choisir_depart", "maison": SAVOIE})["acceptee"] is True
            jouer(1)
            # Un jour a passé, la halle a des planches de plus : le devis du jour est celui qu'on paiera.
            devis = lire(f"{base}&ouvrage=maison&lot={nu}&usage=logis")[1]
            assert "maison interdite" in poster(_batir(nu) | {"maison": "grande-1"})["erreur"]
            assert poster(_batir(nu))["acceptee"] is True
            cite = lire(f"/cite?cell={CHAMBERY}")[1]
            assert cite["promis"] == [{"ouvrage": "maison", "lot": nu}]
            assert cite["promis_kg"] == devis["avance_kg"] < cite["grenier_kg"]
            jouer(1)
            (chantier,) = lire(f"/cite?cell={CHAMBERY}")[1]["chantiers"]
            assert (chantier["lot"], chantier["etape"], chantier["etape_dite"], chantier["bras"], chantier["arret"]) == (
                nu, "fondations", "Fondations", 12, None)
            assert [e["etape"] for e in chantier["etapes"]] == C.charger_regles().etapes
            assert chantier["etapes"][0]["part"] > 0 == chantier["etapes"][1]["part"] == chantier["etapes"][1]["monte"]
            assert chantier["pierre_sur_place_kg"] > 0 == chantier["bois_livre_kg"]
            assert chantier["jours_restants"] == devis["jours"] - 1
            jouer(chantier["jours_restants"])
            cite = lire(f"/cite?cell={CHAMBERY}")[1]
            assert cite["usages"] == {u: d["nom"] for u, d in C.usages().items()} and len(cite["usages"]) == 10
            assert _servie(cite, nu) == {"lot": nu, "usage": "logis", "niveau": 1, "foyers": site_de(CHAMBERY).lots[nu].foyers,
                                         "etages": C.etages_de(site_de(CHAMBERY).lots[nu], 1)}
            assert [m for m in cite["maisons"] if m["lot"] != nu] == premieres
            assert [(e["grandeur_dite"], e["nom"]) for e in cite["effets"]] == [("Natalité", "Logis neufs")]
            assert cite["chantiers"] == cite["promis"] == [] and cite["tick"] == service.world.ticks_ecoules
        finally:
            service.shutdown()
            fil.join(timeout=5)


# --- Ce que lisent les tests d'Unity ------------------------------------------

FIGEES = Path(__file__).resolve().parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"


def _arrondi(valeur):
    """La même valeur, ses nombres au millionième : les derniers bits d'une distance changent d'une machine à l'autre."""
    if isinstance(valeur, dict):
        return {cle: _arrondi(v) for cle, v in sorted(valeur.items())}
    if isinstance(valeur, list):
        return [_arrondi(v) for v in valeur]
    return round(valeur, 6) if isinstance(valeur, float) else valeur


def reponses_figees():
    """nom → réponse : une cité où tout arrive à la fois, un puits creusé, une maison brûlée, deux fièvres et un mur percé compris, les dix
    sortes de devis, et l'assiégeant de la même ville un autre jour."""
    monde = World.charger(rng_seed=0)
    monde.greniers[SAVOIE][NOURRITURE] = 1e6
    monde.maison_du_joueur = SAVOIE
    lots = site_de(CHAMBERY).lots
    puits, brulee = Q.puits_voulu(C.lire_cite(monde, CHAMBERY), 2185)[0], next(lot for lot, m in C.lire_cite(monde, CHAMBERY).maisons.items() if m.niveau == 2 and m.usage == "logis")
    premier, deuxieme, troisieme = [lot for lot in _nus(monde) if lots[lot].etages == 2 and lot != puits][:3]
    recevoir_intention(monde, _batir(puits, C.PUITS))
    _finir(monde)
    monde.cites = {CHAMBERY: C.bruler(C.lire_cite(monde, CHAMBERY), [brulee], monde.ticks_ecoules)}
    C.poser_les_effets(monde, CHAMBERY)
    feu = Q.Incendie(monde.ticks_ecoules, brulee, (brulee,), 0, 0.0)
    monde.quartiers = {CHAMBERY: Q.Quartiers((feu,), tuple(Q.Fievre(feu.tick, feu.tick + 1, place, (), malades, 0) for place, malades in ((puits, 12), ("Puits de la place", 1))))}
    recevoir_intention(monde, _batir(premier, "echoppe"))
    _finir(monde)
    _a_la_halle(monde)
    recevoir_intention(monde, _ameliorer(premier))
    recevoir_intention(monde, _agrandir())
    for _ in range(7):
        _jour(monde)
    fermee = _fermee(monde)
    recevoir_intention(monde, _amenager(fermee, "tannerie"))
    # Un assaut a percé le mur au levant de la Porte Reine, et entamé cette porte.
    monde.degats = {CHAMBERY: (Degat("pan", 48.0, -187.0, 0.0, monde.ticks_ecoules), Degat("porte", 12.0, -190.0, 0.4, monde.ticks_ecoules))}
    reparation = C.devis(monde, SAVOIE, CHAMBERY, C.REPARATION)
    recevoir_intention(monde, {"type": "reparer_les_murs", "maison": SAVOIE, "cell": CHAMBERY})
    for _ in range(2):
        _jour(monde)
    recevoir_intention(monde, _batir(deuxieme, "etable"))
    fermee = next(b["lot"] for b in T.document_des_metiers(monde, CHAMBERY)["boutiques"] if not b["ouverte"] and b["lot"] != fermee)
    place = next(p for p in site_de(CHAMBERY).document["communs"] if p["nom"] == "Puits de la place")
    pres_du_puits = min(_nus(monde), key=lambda lot: math.dist(T.facade(lots[lot]), (place["x"], place["y"])))
    cite = C.document_de_la_cite(monde, CHAMBERY)
    maison, murs = ("maison", troisieme, "logis"), ("enceinte",)
    devis = {"reparation": reparation, "accepte": C.devis(monde, SAVOIE, CHAMBERY, *maison), "ouvrage": C.devis(monde, SAVOIE, CHAMBERY, *murs),
             "sans_place": C.devis(monde, SAVOIE, CHAMBERY, "maison", premier),
             "atelier": C.devis(monde, SAVOIE, CHAMBERY, "maison", troisieme, "forge"),
             "salissant": C.devis(monde, SAVOIE, CHAMBERY, "maison", pres_du_puits, "tannerie"),
             "puits": C.devis(monde, SAVOIE, CHAMBERY, "maison", troisieme, C.PUITS),
             "ruine": C.devis(monde, SAVOIE, CHAMBERY, "maison", brulee, "logis"),
             "amenagement": C.devis(monde, SAVOIE, CHAMBERY, "maison", fermee, "four")}
    monde.greniers[SAVOIE][NOURRITURE] = 0
    devis["sans_grain"] = C.devis(monde, SAVOIE, CHAMBERY, *maison)
    assiegee = World.charger(rng_seed=0)
    assiegee.maison_du_joueur = SAVOIE
    monter_un_siege(assiegee, 2500, 12, cell_id=CHAMBERY)
    return {"cite-chambery.json": _arrondi(cite), "cite-chambery-devis.json": _arrondi(devis),
            "cite-chambery-siege.json": C.document_de_la_cite(assiegee, CHAMBERY)["siege"]}


def test_les_reponses_figees_des_tests_d_unity_sont_celles_du_service():
    """Elles se refont par `py -c "from sim.tests.test_cite import figer; figer()"`, depuis `jeu/`."""
    reponses = reponses_figees()
    cite, devis, siege = (reponses[f"cite-chambery{nom}.json"] for nom in ("", "-devis", "-siege"))
    assert [(c["ouvrage"], c["amenagement"]) for c in cite["chantiers"]] == [("maison", False), ("forteresse", False), ("maison", True), ("reparation", False)] and cite["promis"] and cite["effets"]
    assert {nom: d["geste"] for nom, d in devis.items()} == {"accepte": "batir", "atelier": "batir", "salissant": "batir", "puits": "batir", "ruine": "batir", "sans_grain": "batir",
                                                             "ouvrage": "ameliorer", "sans_place": "ameliorer", "amenagement": "amenager", "reparation": "reparer"}
    assert [(d["genre"], d["rang"], d["nom"], d["il_y_a_jours"]) for d in cite["degats"]] == [("pan", 9, None, 2), ("porte", 2, "Porte Reine", 2)]
    assert cite["siege"] is None and siege["hommes"] > 0 < siege["garnison"] and siege["machines"] > 0 and siege["battu"] == siege["cote"] and siege["echelles"] > 0 < siege["beliers"]
    assert devis["reparation"]["refus"] is None and devis["reparation"]["pierre_kg"] > devis["reparation"]["bois_kg"] > 0 and not devis["reparation"]["effets"]
    (ruine,), (puits,) = cite["ruines"], cite["puits"]
    assert ruine["etages"] > 0 < ruine["il_y_a_jours"] and puits not in {m["lot"] for m in cite["maisons"]} and ruine["lot"] == devis["ruine"]["lot"]
    assert [(a["sorte"], a["lots"], a["nombre"]) for a in cite["avis"]] == [("feu", [ruine["lot"]], 1), ("fievre", [], 1), ("fievre", [puits], 12)]
    assert devis["ruine"]["bois_kg"] > 0 and devis["puits"]["endroit"]["eau"] is None and devis["puits"]["endroit"]["points"] and devis["atelier"]["endroit"]["vues"]
    assert any(p["souillure"] >= p["souillure_avant"] + 0.01 for p in devis["salissant"]["endroit"]["points"])
    assert (_servie(cite, cite["chantiers"][0]["lot"])["etages"], cite["chantiers"][0]["etages"]) == (1, 2)
    assert cite["chantiers"][0]["planches_kg"] > 0 and devis["atelier"]["atelier"]["produit"] == "outils" and devis["accepte"]["atelier"] is None
    assert devis["accepte"]["refus"] is None and "journees" not in devis["sans_place"] and devis["sans_grain"]["refus"].startswith("grenier insuffisant")
    for nom, reponse in reponses.items():
        assert json.loads((FIGEES / nom).read_text(encoding="utf-8")) == reponse, nom


def figer():
    for nom, reponse in reponses_figees().items():
        (FIGEES / nom).write_text(json.dumps(reponse, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
