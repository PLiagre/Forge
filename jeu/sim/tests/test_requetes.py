"""Les requêtes (`sim/requetes.py`, `sim/requetes_ia.py`, `sim/requetes_servies.py`).

- Les données : une requête qui promet ce que sa cause ou le moteur ne donne pas est refusée.
- Les causes : chacune naît d'un état du monde, et de lui seul.
- S'ouvrir : une à la fois, espacées, l'urgence d'abord, seule en guerre ; le pays qui a autre chose à trancher attend ; une
  affaire sans objet se ferme sans suite.
- Répondre : chaque réponse change ce qu'elle dit et rien d'autre ; ni pièce ni kilo ne naît ou ne se perd.
- Le délai : la réponse par défaut vaut au dernier jour, pas avant.
- L'IA : le même chemin que le joueur, le trésor, les gens touchés et le caractère du prince.
- La fenêtre : ce qu'elle annonce est ce que le monde fait.
"""
import copy
import json
import math
import pickle
import random

import pytest

import sim.constants as c
from sim import (alertes as A, diplomatie as D, engine, evenements as E, guerre as G, intentions as I, intrigue as IN, jauges as J,
                 modificateurs as M, monnaie as MO, negoce as N, ordres as O, pages as PG, papes as P, requetes as R, requetes_ia as RI, sauvegarde,
                 vassalite as V)
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.ia import _jour_de_la_part
from sim.lecture_toml import lire_toml
from sim.model import ecrire_maitre
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_guerre import _illisible
from sim.tests.test_ordres import _affamer, _amener, _batir
from sim.tests.test_pages import ICONES, _controler
from sim.tests.test_vassalite import (AN, BOURG, BOURGOGNE, FRANCE, JOUR, MILAN, MOUDON, NICE, SAVOIE, _chef, _deposer, _ecart, _geste,
                                      _jauge, _porter, _refus)
from sim.voies import charger_voies
from sim.world import World

CHAMBERY, TERRE_DE_BOURG, TERRE_D_AOSTE = 10433, 10434, 10444
BOHEME, OTTOMANS, EGLISE = "grande-9", "grande-16", "institution-17"
MOIS = 2000  # les florins d'un mois de recettes, dans ces essais
REQUETES = R.charger_regles().requetes
REPONSES = [(i, choix) for i, sorte in REQUETES.items() for choix in sorte.choix]
ACTEURS = {R.LIEU: {"cell_id": CHAMBERY, "rang": 0}, R.VASSAL: {"vassal": NICE}, R.AUTRE: {"autre": MOUDON}, R.VOISIN: {"voisin": MILAN}}


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return R.charger_regles().regles


@pytest.fixture
def monde(depart):
    """La Savoie en paix, riche en pièces et en points, un prince sans caractère."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    _chef(monde, SAVOIE, traits=())
    for reserve in J.charger_regles().points:
        _jauge(monde, reserve, 200.0)
    for maison in (SAVOIE, NICE):
        MO.payer(monde, FRANCE, 20_000, MO.CADEAUX, CHAMBERY)
        monde.monnaie.bourses[CHAMBERY][0] -= 20_000
        MO.encaisser(monde.monnaie, maison, MO.CADEAUX, 20_000)
    return monde


def _document() -> dict:
    return copy.deepcopy(lire_toml(R._CHEMIN))


def _ouvrir(monde, identifiant, maison=SAVOIE, **champs) -> R.Requete:
    """Cette requête attend la réponse de la maison, posée par ceux que nomme sa cause."""
    _lire, acteurs, _seuils = R._CAUSES[REQUETES[identifiant].cause]
    qui = {cle: valeur for acteur in acteurs for cle, valeur in ACTEURS[acteur].items()}
    requete = R.Requete(identifiant, monde.ticks_ecoules, **{"mois": MOIS, **qui, **champs})
    monde.requetes.ouvertes = {**monde.requetes.ouvertes, maison: requete}
    return requete


def _reponse(choix, maison=SAVOIE) -> dict:
    return {"type": R.REPONDRE, "maison": maison, "choix": choix}


def _cause(monde, cause, seuils, maison=SAVOIE, cle="essai"):
    lire, _acteurs, _seuils = R._CAUSES[cause]
    return lire(R._Affaire(D.Lecture(monde), maison, seuils, cle))


# --- Les données ----------------------------------------------------------------------------------

def _choix(document, requete, identifiant) -> dict:
    return next(x for x in document["requetes"][requete]["choix"] if x["id"] == identifiant)


FAUTES = [
    (lambda d: d["regles"].pop("delai_jours"), "regles"),
    (lambda d: d["regles"].update(delai_jours=30), "regles.delai_jours"),
    (lambda d: d["regles"].update(part_d_une_bourse=0), "regles.part_d_une_bourse"),
    (lambda d: d["ia"].update(point="x"), "ia.point"),
    (lambda d: d["ia"]["jauges"].pop("droit"), "ia.jauges"),
    (lambda d: d["ia"]["grandeurs"].update(bonheur=1), "ia.grandeurs"),
    (lambda d: d.update(requetes={}), "requetes"),
    (lambda d: d["requetes"]["charte"].update(cause="une envie"), "requetes.charte.cause"),
    (lambda d: d["requetes"]["charte"].update(seuils={}), "requetes.charte.seuils"),
    (lambda d: d["requetes"]["charte"].update(seuils={"habitants": "x"}), "habitants"),
    (lambda d: d["requetes"]["don"]["seuils"].update(ordre="paysans"), "requetes.don.seuils.ordre"),
    (lambda d: d["requetes"]["haute_justice"]["seuils"].update(privilege="tout"), "requetes.haute_justice.seuils.privilege"),
    (lambda d: d["requetes"]["paysans"]["seuils"].update(impots=["immense"]), "requetes.paysans.seuils.impots"),
    (lambda d: d["requetes"]["pont"]["seuils"].update(saisons=[[300, 400]]), "requetes.pont.seuils.saisons"),
    (lambda d: d["requetes"]["charte"].update(urgente=1), "requetes.charte.urgente"),
    (lambda d: d["requetes"]["clerc"].update(catholique="oui"), "requetes.clerc.catholique"),
    (lambda d: d["requetes"]["charte"].update(annees_entre=0), "requetes.charte.annees_entre"),
    (lambda d: d["requetes"]["charte"].update(par_defaut="rien"), "requetes.charte.par_defaut"),
    (lambda d: d["requetes"]["charte"].update(par_defaut="vendre"), "requetes.charte.par_defaut"),
    (lambda d: d["requetes"]["charte"].update(choix=d["requetes"]["charte"]["choix"][:1]), "requetes.charte.choix"),
    (lambda d: d["requetes"]["charte"]["choix"].append(d["requetes"]["charte"]["choix"][0]), "deux réponses"),
    (lambda d: d["requetes"]["charte"].update(dit="{vassal} demande"), "vassal"),
    (lambda d: d["requetes"]["charte"].update(dit="{lieu:chez} demande"), "chez"),
    (lambda d: d["requetes"]["charte"].update(dit="{lieu demande"), "accolades"),
    (lambda d: _choix(d, "charte", "vendre").pop("avec"), "avec"),
    (lambda d: _choix(d, "charte", "refuser").update(avec="lieu"), "avec"),
    (lambda d: _choix(d, "charte", "vendre").update(avec="meneurs"), "avec"),
    (lambda d: _choix(d, "charte", "vendre").update(avec="vassal"), "avec"),
    (lambda d: _choix(d, "charte", "accorder").update(jauges={"gloire": 1}), "jauges"),
    (lambda d: _choix(d, "charte", "accorder").update(points={"plume": 0}), "points.plume"),
    (lambda d: _choix(d, "charte", "accorder").update(ordres={"paysans": 1}), "ordres"),
    (lambda d: _choix(d, "charte", "accorder").update(gens={"vassal": "faveur"}), "gens"),
    (lambda d: _choix(d, "lisiere", "juger").update(gens={"vassal": "peut-être"}), "gens.vassal"),
    (lambda d: _choix(d, "charte", "accorder").update(privilege="haute_justice"), "privilege"),
    (lambda d: _choix(d, "charte", "accorder").update(penchant={"beau": 1}), "penchant"),
    (lambda d: _choix(d, "charte", "accorder").pop("annees"), "vont ensemble"),
    (lambda d: _choix(d, "charte", "accorder").pop("trace"), "vont ensemble"),
    (lambda d: _choix(d, "charte", "accorder").update(annees=0), "annees"),
    (lambda d: _choix(d, "charte", "accorder").update(modificateurs={"lieu": {"bonheur": 1}}), "bonheur"),
    (lambda d: _choix(d, "charte", "accorder").update(modificateurs={"pays": {"ventes": 1}}), "portée"),
    (lambda d: _choix(d, "haute_justice", "refuser").update(annees=1, trace="x", modificateurs={"lieu": {"ventes": 1}}), "portée"),
]


@pytest.mark.parametrize("fausser, motif", FAUTES, ids=[str(i) for i in range(len(FAUTES))])
def test_une_donnee_qui_ne_tient_pas_est_refusee(fausser, motif):
    document = _document()
    R.lire_regles(copy.deepcopy(document))
    fausser(document)
    with pytest.raises(R.OrdreInvalide) as refus:
        R.lire_regles(document)
    assert motif in str(refus.value)


def test_nulle_reponse_n_est_vide_et_nulle_cause_ne_sert_a_rien():
    """Une réponse qui ne change rien laisse au moins les autres changer quelque chose ; chaque cause a sa requête."""
    assert {s.cause for s in REQUETES.values()} == set(R._CAUSES) and len(REQUETES) >= 40
    vides = {(i, choix.identifiant) for i, sorte in REQUETES.items() for choix in sorte.choix.values()
             if not (choix.florins or choix.points or choix.jauges or choix.ordres or choix.gens or choix.privilege or choix.modificateurs)}
    assert vides == {("maitre_d_oeuvre", "laisser_partir"), ("chroniqueur", "renvoyer")}
    assert all(choix == REQUETES[i].par_defaut for i, choix in vides), "ne rien faire est ce qui arrive sans réponse"


# --- Les causes --------------------------------------------------------------------------------------

def _en_guerre(monde, depuis):
    monde.guerres = [*monde.guerres, G.Guerre(90, MILAN, SAVOIE, monde.ticks_ecoules - depuis)]


def _tous(monde, faire):
    for vassal in D.Lecture(monde).vassaux(SAVOIE):
        faire(monde, vassal)


def _vider(monde):
    monde.monnaie.tresors = {**monde.monnaie.tresors, SAVOIE: 1.0}


def _au(jour):
    """Le même monde, un jour donné de l'année suivante."""
    def changer(monde):
        monde.ticks_ecoules = AN + jour - 1
    return changer


def _sans_marchands(monde):
    monde.negoce.trafics = {}


def _loin_des_fleuves(monde):
    """Les bourgs de la Savoie que touche un fleuve qui porte bateau passent à Milan."""
    riverains = {cid for bouts in charger_voies().aval for cid in bouts} & set(D.Lecture(monde).bourgs(SAVOIE))
    assert riverains, "aucun bourg de Savoie sur un fleuve : rien n'est jugé"
    for cid in riverains:
        ecrire_maitre(monde.cells[cid].lieux[0], MILAN)


def _amis(monde):
    """La Savoie s'allie à tous ceux qui touchent ses bourgs."""
    lecture = D.Lecture(monde)
    voisins = {v for cid in lecture.bourgs(SAVOIE) for v in lecture.voisins(cid)} - {SAVOIE}
    monde.alliances = [*monde.alliances, *(D.Alliance(SAVOIE, v, D.ALLIANCE, monde.ticks_ecoules) for v in sorted(voisins))]


def _en_chantier(chez):
    """Une halle que `chez` bâtit à Chambéry, et qui n'est pas finie."""
    def changer(monde):
        _batir(("halle", CHAMBERY))(monde)
        *autres, halle = monde.batiments_de_province
        monde.batiments_de_province = [*autres, copy.replace(halle, maison=chez, en_chantier=True, fin=None)]
    return changer


def _tous_sous(pape):
    def changer(monde):
        monde.eglise.obediences = {maison: pape for maison in monde.eglise.obediences}
    return changer


def _regner(maison):
    def changer(monde):
        monde.empire.empereur = maison
    return changer


_ORDRE_VILLES = {"ordre": "villes", "loyaute": 20}
CAUSES = {
    "vassal_sans_privilege": [
        (None, {"privilege": "haute_justice", "humeur_au_moins": -45, "humeur_au_plus": 35, "parmi": 3}, True),
        (lambda m: _tous(m, lambda monde, v: V._ecrire(monde, v, privileges=("haute_justice",))),
         {"privilege": "haute_justice", "humeur_au_moins": -45, "humeur_au_plus": 35, "parmi": 3}, False),
        (None, {"privilege": "haute_justice", "humeur_au_moins": 60, "humeur_au_plus": 70, "parmi": 3}, False)],
    "deux_vassaux_voisins": [(None, {}, True), (lambda m: _tous(m, lambda monde, v: V._ecrire(monde, v, revolte=JOUR, refuse=JOUR)), {}, False)],
    "paix_et_tresor": [(None, {"mois": 3.0, "renom_au_plus": 70}, True), (lambda m: _en_guerre(m, 1), {"mois": 3.0, "renom_au_plus": 70}, False),
                       (_vider, {"mois": 3.0, "renom_au_plus": 70}, False), (lambda m: _jauge(m, "renom", 80.0), {"mois": 3.0, "renom_au_plus": 70}, False)],
    "ordre_mecontent": [(lambda m: _amener(m, "villes", -46), {"ordre": "villes", "loyaute": -45}, True),
                        (lambda m: _amener(m, "villes", -44), {"ordre": "villes", "loyaute": -45}, False)],
    "ordre_fidele": [(lambda m: _amener(m, "villes", 21), _ORDRE_VILLES, True), (lambda m: _amener(m, "villes", 19), _ORDRE_VILLES, False)],
    "en_guerre": [(lambda m: _en_guerre(m, 30), {"jours": 30}, True), (lambda m: _en_guerre(m, 29), {"jours": 30}, False), (None, {"jours": 30}, False)],
    "bourg_du_domaine": [(None, {"habitants": 5000}, True), (None, {"habitants": 11_000}, False)],
    "grande_ville": [(None, {"habitants": 11_000}, True), (None, {"habitants": 12_000}, False)],
    "un_bourg": [(None, {}, True), (lambda m: [ecrire_maitre(m.cells[cid].lieux[0], MILAN) for cid in D.Lecture(m).bourgs(SAVOIE)], {}, False)],
    "route_marchande": [(None, {"droit_au_plus": 65}, True), (lambda m: _jauge(m, "droit", 66.0), {"droit_au_plus": 65}, False), (_sans_marchands, {"droit_au_plus": 65}, False)],
    "place_de_commerce": [(_batir(("halle", CHAMBERY)), {}, True), (lambda m: setattr(m.negoce, "foires", {}), {}, False)],
    "campagne_chargee": [(lambda m: MO.fixer_impot(m, SAVOIE, "lourd"), {"impots": ["lourd"]}, True), (_affamer, {"impots": ["lourd"]}, True),
                         (None, {"impots": ["lourd"]}, False)],
    "crue": [(_au(90), {"saisons": [[60, 151]]}, True), (_au(20), {"saisons": [[60, 151]]}, False),
             (lambda m: (_au(90)(m), _loin_des_fleuves(m)), {"saisons": [[60, 151]]}, False)],
    "voisin_a_la_frontiere": [(None, {}, True), (_amis, {}, False)],
    "saison": [(_au(20), {"saisons": [[1, 75], [335, 365]]}, True), (_au(340), {"saisons": [[1, 75], [335, 365]]}, True),
               (_au(90), {"saisons": [[1, 75], [335, 365]]}, False)],
    "chantier_ouvert": [(_en_chantier(SAVOIE), {}, True), (_en_chantier(MILAN), {}, False), (_batir(("halle", CHAMBERY)), {}, False)],
    "autre_pape": [(None, {}, True), (_tous_sous("avignon"), {}, False), (_tous_sous(P.NEUTRE), {}, False)],
    "suit_un_pape": [(None, {}, True), (_tous_sous(P.NEUTRE), {}, False)],
    "prince_de_l_empire": [(None, {}, True), (_regner(None), {}, False), (_regner(SAVOIE), {}, False),
                           (lambda m: setattr(m, "guerres", [*m.guerres, G.Guerre(90, BOHEME, SAVOIE, m.ticks_ecoules)]), {}, False)],
}


@pytest.mark.parametrize("cause, changer, seuils, naît", [(cause, *cas) for cause, tous in CAUSES.items() for cas in tous],
                         ids=[f"{cause}-{n}" for cause, tous in CAUSES.items() for n in range(len(tous))])
def test_une_requete_nait_de_sa_cause_et_d_elle_seule(monde, cause, changer, seuils, naît):
    if changer is not None:
        changer(monde)
    lue = _cause(monde, cause, seuils)
    assert (lue is not None) == naît
    if naît:
        _lire, acteurs, _seuils = R._CAUSES[cause]
        assert set(lue) == {cle for acteur in acteurs for cle in ACTEURS[acteur]}, "elle nomme ceux que les textes et les réponses citent"
        assert lue == _cause(monde, cause, seuils), "toujours les mêmes pour ce pays et ce mois"
        assert R.tient(D.Lecture(monde), SAVOIE, R.Requete("essai", JOUR, MOIS, **lue))


def test_chaque_cause_est_prouvee_vraie_et_fausse():
    assert set(CAUSES) == set(R._CAUSES) and all({naît for _c, _s, naît in tous} == {True, False} for tous in CAUSES.values())


def test_une_cause_nomme_les_bons(monde):
    """Le bourg où passent le plus de marchandises, une terre affamée, deux vassaux de la même cellule, un voisin qui touche."""
    lecture = D.Lecture(monde)
    passent = {cid: N.places_passantes(monde).get(cid, 0.0) for cid in lecture.bourgs(SAVOIE)}
    assert passent[_cause(monde, "route_marchande", {"droit_au_plus": 65})["cell_id"]] == max(passent.values()) > 0
    lue = _cause(monde, "deux_vassaux_voisins", {})
    assert any({lue["vassal"], lue["autre"]} <= {lieu.maitre for lieu in cellule.lieux} for cellule in monde.cells.values())
    assert {lue["vassal"], lue["autre"]} <= set(lecture.vassaux(SAVOIE)) and lue["vassal"] != lue["autre"]
    lue = _cause(monde, "voisin_a_la_frontiere", {})
    assert lue["voisin"] in lecture.voisins(lue["cell_id"]) and lue["voisin"] != BOURGOGNE, "un allié ne vient pas s'y battre"
    assert _cause(monde, "prince_de_l_empire", {})["voisin"] == BOHEME == monde.empire.empereur
    assert _cause(monde, "prince_de_l_empire", {}, maison=FRANCE) is None, "la France n'est pas de l'Empire"
    abbaye = _cause(monde, "autre_pape", {})["cell_id"]
    assert P.pape_de(monde, SAVOIE) == "avignon" and "rome" in {P.pape_de(monde, voisin) for voisin in lecture.voisins(abbaye)}
    assert _cause(monde, "suit_un_pape", {}, maison=EGLISE) is None, "le pape ne lève rien sur lui-même"
    _affamer(monde)
    assert _cause(monde, "campagne_chargee", {"impots": ["lourd"]}) == {"cell_id": CHAMBERY, "rang": 0}


def test_un_bourg_deja_servi_ne_redemande_pas(monde):
    """Une réponse qui tient encore un bourg laisse la même requête à un autre."""
    seuils = {"habitants": 4000}
    choisis = set()
    for cid in D.Lecture(monde).bourgs(SAVOIE):
        lue = _cause(monde, "grande_ville", seuils, cle=f"lombards:{SAVOIE}:2")
        choisis.add(lue["cell_id"])
        monde.modificateurs = [*monde.modificateurs, M.Pose("requete-lombards", "Table de change", "ventes", 0.15, f"requete:lombards:{SAVOIE}",
                                                            ("lieu", lue["cell_id"], 0), JOUR, JOUR + AN)]
    assert choisis == {CHAMBERY, TERRE_DE_BOURG, TERRE_D_AOSTE}
    assert _cause(monde, "grande_ville", seuils, cle=f"lombards:{SAVOIE}:2") is None
    assert _cause(monde, "grande_ville", seuils, cle=f"precheur:{SAVOIE}:2") is not None


# --- S'ouvrir --------------------------------------------------------------------------------------------

def _mois_apres_mois(monde, mois, repondre=True) -> list:
    """`(tick, requête)` de chaque requête de la Savoie, mois après mois ; chacune reçoit sa réponse par défaut."""
    vues = []
    for _ in range(mois):
        monde.ticks_ecoules += c.FENETRE_FLUX_TICKS
        R.ouvrir(D.Lecture(monde))
        requete = R.requete_de(monde, SAVOIE)
        if requete is not None and requete.ouverte == monde.ticks_ecoules:
            vues.append((monde.ticks_ecoules, requete.identifiant))
            if repondre:
                R.repondre(monde, SAVOIE, REQUETES[requete.identifiant].par_defaut)
    return vues


def test_les_requetes_viennent_une_a_une_espacees_et_sans_se_repeter(monde, regles):
    monde.ticks_ecoules = 0
    vues = _mois_apres_mois(monde, 60)
    ticks = [tick for tick, _ in vues]
    assert regles["premiere_jours"] <= ticks[0] <= regles["premiere_jours"] + regles["etalement_jours"] + c.FENETRE_FLUX_TICKS
    assert min(b - a for a, b in zip(ticks, ticks[1:])) >= regles["jours_entre_deux"]
    assert 18 <= len(vues) <= 21, "quatre par an"
    for identifiant in {i for _, i in vues}:
        siennes = [tick for tick, i in vues if i == identifiant]
        assert all(b - a >= REQUETES[identifiant].annees_entre * AN for a, b in zip(siennes, siennes[1:]))
    assert len({i for _, i in vues}) >= 15, "elles changent"
    assert _mois_apres_mois(copy.deepcopy(monde), 12) == _mois_apres_mois(copy.deepcopy(monde), 12), "rien ne se tire au sort"


def test_une_requete_sans_reponse_en_empeche_une_autre_et_une_famine_aussi(monde):
    monde.ticks_ecoules = 0
    assert len(_mois_apres_mois(monde, 36, repondre=False)) == 1
    assert R.requete_de(monde, SAVOIE) is not None
    monde.requetes = R.Requetes()
    monde.evenements = {SAVOIE: {"identifiant": E.IDENTIFIANT_FAMINE, "ouvert": monde.ticks_ecoules, "lieux": [(CHAMBERY, 0)]}}
    assert _mois_apres_mois(monde, 6) == []
    monde.evenements = {}
    assert len(_mois_apres_mois(monde, 1)) == 1


def _une_offre(monde):
    monde.demandes = [*monde.demandes, D.Demande(90, D.ALLIANCE, FRANCE, SAVOIE, monde.ticks_ecoules)]


def _un_agent_pris(monde):
    monde.intrigues.decouvertes = [IN.Decouverte(monde.ticks_ecoules, SAVOIE, MILAN, "homme")]


def _une_revolte(monde):
    V._ecrire(monde, NICE, revolte=monde.ticks_ecoules, refuse=monde.ticks_ecoules)


def _une_querelle(monde):
    monde.cour.evenements[SAVOIE] = {"identifiant": "querelle", "ouvert": monde.ticks_ecoules}


@pytest.mark.parametrize("arriver, finir", [
    (_une_querelle, lambda m: m.cour.evenements.clear()),
    (_une_offre, lambda m: setattr(m, "demandes", [copy.replace(d, etat="refusee") for d in m.demandes])),
    (_un_agent_pris, lambda m: setattr(m.intrigues, "decouvertes", [copy.replace(d, reponse="denoncer", repondue=d.tick) for d in m.intrigues.decouvertes])),
    (_une_revolte, lambda m: V._ecrire(m, NICE, revolte=None))], ids=["querelle", "offre", "agent", "revolte"])
def test_le_pays_qui_a_autre_chose_a_trancher_attend_le_mois_suivant(monde, arriver, finir):
    monde.ticks_ecoules = 180
    temoin = copy.deepcopy(monde)
    arriver(monde)
    assert SAVOIE in R.deja_occupes(D.Lecture(monde)) and len(_mois_apres_mois(temoin, 1)) == 1
    assert _mois_apres_mois(monde, 1) == [], "une question à la fois"
    finir(monde)
    assert SAVOIE not in R.deja_occupes(D.Lecture(monde)) and len(_mois_apres_mois(monde, 1)) == 1


def test_un_vassal_revolte_de_longue_date_ne_fait_plus_attendre(monde):
    delai = V.charger_regles().revolte["jours_avant_l_offre"]
    _une_revolte(monde)
    for passes, occupe in ((delai - 1, True), (delai, False)):
        V._ecrire(monde, NICE, revolte=monde.ticks_ecoules - passes)
        assert (SAVOIE in R.deja_occupes(D.Lecture(monde))) == occupe


def test_en_guerre_seules_les_urgences_viennent(monde):
    monde.ticks_ecoules = 180
    temoin = copy.deepcopy(monde)
    monde.guerres = [*monde.guerres, G.Guerre(90, MILAN, SAVOIE, monde.ticks_ecoules)]
    lues = [identifiant for _, identifiant in _mois_apres_mois(monde, 24)]
    assert lues and all(REQUETES[i].urgente for i in lues) and "capitaine" in lues
    assert any(not REQUETES[i].urgente for _, i in _mois_apres_mois(temoin, 24))


def test_les_affaires_d_eglise_ne_vont_qu_aux_pays_latins(monde):
    """Les Ottomans n'ont ni évêque ni abbé : on ne vient pas leur en parler."""
    latines = {i for i, sorte in REQUETES.items() if sorte.catholique}
    assert {"clerc", "interdit", "lombards", "relique", "ecole"} <= latines and not P.est_catholique(monde, OTTOMANS)
    monde.ticks_ecoules, monde.guerres = 0, []
    for _ in range(120):
        monde.ticks_ecoules += c.FENETRE_FLUX_TICKS
        R.ouvrir(D.Lecture(monde))
        monde.requetes.ouvertes = {}
    vues = {maison: set(monde.requetes.vues.get(maison, ())) for maison in (SAVOIE, OTTOMANS)}
    assert len(vues[OTTOMANS]) >= 8 and not vues[OTTOMANS] & latines and len(vues[SAVOIE] & latines) >= 4


def test_une_urgence_passe_devant(monde):
    temoin = copy.deepcopy(monde)
    _amener(monde, O.VILLES, -60)
    calme, fache = (next(iter(_mois_apres_mois(m, 6)))[1] for m in (temoin, monde))
    assert not REQUETES[calme].urgente and fache == "villes_fermees" and REQUETES[fache].urgente


def test_une_affaire_sans_objet_se_ferme_sans_suite(monde):
    """Le vassal s'en va, le bourg est pris, le voisin devient un maître : nul effet, nulle fenêtre, nulle alerte."""
    _ouvrir(monde, "haute_justice")
    assert _fenetre(monde) is not None and _alerte(monde) is not None
    monde.maisons = tuple(copy.replace(m, suzerain=MILAN) if m.id == NICE else m for m in monde.maisons) if isinstance(monde.maisons, tuple) \
        else [copy.replace(m, suzerain=MILAN) if m.id == NICE else m for m in monde.maisons]
    assert _fenetre(monde) is None and _alerte(monde) is None
    assert _refus(monde, _reponse("refuser")) == "l'affaire n'a plus d'objet"
    avant = pickle.dumps((monde.jauges, monde.souvenirs, monde.vassalite))
    R.repondre(monde, SAVOIE, "refuser")
    assert pickle.dumps((monde.jauges, monde.souvenirs, monde.vassalite)) == avant and R.requete_de(monde, SAVOIE) is None
    _ouvrir(monde, "charte")
    ecrire_maitre(monde.cells[CHAMBERY].lieux[0], MILAN)
    monde.requetes.vues = {SAVOIE: {"charte": monde.ticks_ecoules}}
    R.ouvrir(D.Lecture(monde))
    assert R.requete_de(monde, SAVOIE) is None


# --- Répondre ---------------------------------------------------------------------------------------------

def _argent(monde, maison) -> float:
    """Les pièces d'une maison, celles qui voyagent vers elle comprises."""
    return MO.tresor_de(monde, maison) + math.fsum(
        pieces for coffres in monde.monnaie.en_route.values() for (vers, _ligne), pieces in coffres.items() if vers == maison)


def _facteurs(monde) -> dict:
    """Ce que les modificateurs font de chaque taux, ceux que la valeur d'une jauge du pays pose d'elle-même mis à part."""
    seul = copy.copy(monde)
    seul.modificateurs = [p for p in monde.modificateurs if not p.source.startswith("jauge")]
    return M.facteurs_du_monde(seul)


def _touche(monde, portee, requete) -> set:
    """Les lieux que touche une portée, comptés sur la carte."""
    lecture = D.Lecture(monde)
    tous = {(cid, lieu.rang): lieu.maitre for cid, cellule in monde.cells.items() for lieu in cellule.lieux}
    if portee == "lieu":
        return {(requete.cell_id, requete.rang)}
    if portee == "cellule":
        return {ou for ou in tous if ou[0] == requete.cell_id}
    miens = {ou for ou, maitre in tous.items() if lecture.tete(maitre) == SAVOIE}
    return {"royaume": miens, "bourgs": {ou for ou in miens if ou[1] == 0}, "fiefs": {ou for ou in miens if tous[ou] != SAVOIE}}[portee]


@pytest.mark.parametrize("identifiant, voulu", REPONSES, ids=[f"{i}-{v}" for i, v in REPONSES])
def test_chaque_reponse_change_ce_qu_elle_dit_et_rien_d_autre(monde, identifiant, voulu):
    _amener(monde, O.NOBLESSE, 0)
    requete, choix = _ouvrir(monde, identifiant), REQUETES[identifiant].choix[voulu]
    temoin, lecture = copy.deepcopy(monde), D.Lecture(monde)
    florins, meneurs = R.florins_de(lecture, SAVOIE, requete, choix), R._meneurs(lecture, SAVOIE)
    _deposer(monde, _reponse(voulu))
    assert R.requete_de(monde, SAVOIE) is None and abs(_ecart(monde) - _ecart(temoin)) < 1e-3

    # Les pièces : ce que l'un paie, l'autre l'a.
    recus = lambda maison: _argent(monde, maison) - _argent(temoin, maison)
    bourses = lambda m: {cid: m.monnaie.bourses[cid][0] for cid in lecture.bourgs(SAVOIE)}
    donnent = {cid: bourses(monde)[cid] - avant for cid, avant in bourses(temoin).items()}
    assert recus(SAVOIE) == pytest.approx(florins) and (florins == 0) == (choix.florins == 0) and (florins < 0) == (choix.florins < 0)
    en_face = {None: 0.0, R.LIEU: donnent[CHAMBERY], R.VILLES: sum(donnent.values()), R.VASSAL: recus(NICE), R.MENEURS: sum(map(recus, meneurs))}
    assert en_face[choix.avec] == pytest.approx(-florins)
    if choix.avec == R.MENEURS:
        assert len(meneurs) == 2 and recus(meneurs[0]) == pytest.approx(recus(meneurs[1]))

    # Les réserves et les jauges.
    lues = [J.etat(m, SAVOIE, J.charger_regles()) for m in (monde, temoin)]
    assert {cle: lues[0][cle] - lues[1][cle] for cle in lues[0]} == pytest.approx({cle: {**choix.points, **choix.jauges}.get(cle, 0) for cle in lues[0]})

    # Ce qu'en retiennent les ordres ; la noblesse, par chacun de ses vassaux.
    memoire, la = f"requete:{identifiant}", D.Lecture(monde)
    pensent = {O.VILLES: la.raisons_de_l_ordre(SAVOIE, O.VILLES), O.CLERGE: la.raisons_de_l_ordre(SAVOIE, O.CLERGE), O.NOBLESSE: la.raisons_du_vassal(BOURG)}
    assert {o: next((r["points"] for r in lues_ if r["regle"] == memoire), 0) for o, lues_ in pensent.items()} == {o: choix.ordres.get(o, 0) for o in O.ORDRES}

    # Ce qu'en retiennent les gens, et le privilège.
    neufs = [s for s in monde.souvenirs if s not in temoin.souvenirs]
    regle_de = {R.FAVEUR: D.FAVEUR, R.REFUS: D.DEMANDE_REFUSEE}
    assert {(s.de, s.vers, s.regle) for s in neufs} == {(getattr(requete, acteur), SAVOIE, regle_de[geste]) for acteur, geste in choix.gens.items()}
    assert set(V.vassal_de(monde, NICE).privileges) == ({choix.privilege} if choix.privilege else set())

    # Les taux, là où ils disent et nulle part ailleurs, avec leur fin.
    facteurs = [_facteurs(m) for m in (monde, temoin)]
    voulus = {}
    for portee, taux in choix.modificateurs.items():
        for grandeur, valeur in taux.items():
            for ou in _touche(monde, portee, requete):
                voulus[(grandeur, ou)] = voulus.get((grandeur, ou), 0) + valeur
    changes = {(g, ou): facteurs[0].get(g, {}).get(ou, 1) - facteurs[1].get(g, {}).get(ou, 1)
               for g in {*facteurs[0], *facteurs[1]} for ou in {*facteurs[0].get(g, {}), *facteurs[1].get(g, {})}}
    assert {cle: ecart for cle, ecart in changes.items() if abs(ecart) > 1e-12} == pytest.approx(voulus)
    poses = [p for p in monde.modificateurs if p.source == f"requete:{identifiant}:{SAVOIE}"]
    assert bool(poses) == bool(voulus) and all(p.nom == choix.trace and p.fin - p.debut == math.floor(choix.annees * AN) for p in poses)


def test_la_meme_reponse_ne_s_ajoute_pas_a_elle_meme(monde):
    for _ in range(2):
        _ouvrir(monde, "marchands")
        _deposer(monde, _reponse("laisser_faire"))
        monde.ticks_ecoules += 30
    source = f"requete:marchands:{SAVOIE}"
    poses = [p for p in monde.modificateurs if p.source == source]
    assert [(p.valeur, p.debut) for p in poses] == [(-0.08, monde.ticks_ecoules - 30)]


def test_nul_ne_paie_plus_qu_une_part_de_ce_qu_il_a(monde, regles):
    requete, lecture = _ouvrir(monde, "don", mois=10**6), D.Lecture(monde)
    choix, bourses = REQUETES["don"].choix["accepter"], {cid: monde.monnaie.bourses[cid][0] for cid in lecture.bourgs(SAVOIE)}
    assert R.florins_de(lecture, SAVOIE, requete, choix) == math.floor(sum(bourses.values()) * regles["part_d_une_bourse"])
    _deposer(monde, _reponse("accepter"))
    rendent = {cid: 1 - monde.monnaie.bourses[cid][0] / avant for cid, avant in bourses.items()}
    assert rendent == pytest.approx({cid: regles["part_d_une_bourse"] for cid in bourses}, abs=1e-3), "chacun selon ce qu'il porte"
    monde.monnaie.tresors = {**monde.monnaie.tresors, NICE: 40.0}
    _ouvrir(monde, "haute_justice")
    assert _refus(monde, _reponse("vendre")) == "ils n'ont pas de quoi payer"


REFUS = [
    (lambda m: None, "refuser", "nulle requête n'attend votre réponse"),
    (lambda m: _ouvrir(m, "tournoi"), "danser", "réponse inconnue"),
    (lambda m: _ouvrir(m, "tournoi", mois=10**6), "tournoi", "le trésor ne suffit pas"),
    (lambda m: (_ouvrir(m, "interdit"), _jauge(m, "sceau", 3.0)), "plaider", "pas assez de points"),
    (lambda m: (_ouvrir(m, "haute_justice"), V._ecrire(m, NICE, privileges=("haute_justice",))), "accorder", "il a déjà ce privilège"),
    (lambda m: (_ouvrir(m, "tournoi"), I.recevoir_intention(m, _reponse("banquet"))), "refuser", "votre parole est déjà partie"),
]


@pytest.mark.parametrize("preparer, voulu, motif", REFUS, ids=[motif for *_, motif in REFUS])
def test_une_reponse_se_refuse_avec_sa_raison(monde, preparer, voulu, motif):
    preparer(monde)
    refus = _refus(monde, _reponse(voulu))
    assert motif in refus
    if "inconnue" not in motif:
        assert not _illisible(refus), refus


def test_ce_qu_une_reponse_prendra_ne_se_depense_pas_deux_fois(monde):
    _ouvrir(monde, "interdit")
    libres = I.points_libres(monde, SAVOIE), I.pieces_libres(monde, SAVOIE)
    I.recevoir_intention(monde, _reponse("plaider"))
    assert libres[0]["sceau"] - I.points_libres(monde, SAVOIE)["sceau"] == 25
    monde.intentions_en_attente.clear()
    I.recevoir_intention(monde, _reponse("amende"))
    assert libres[1] - I.pieces_libres(monde, SAVOIE) == 2 * MOIS
    assert I.points_d_une_intention(monde, _reponse("plaider")) == {"sceau": 25}


# --- Le délai -----------------------------------------------------------------------------------------------

def test_sans_reponse_celle_par_defaut_vaut_au_dernier_jour(monde, regles):
    requete = _ouvrir(monde, "ligue")
    concorde = lambda: J.etat(monde, SAVOIE, J.charger_regles())["concorde"]
    depart = concorde()
    for jour in range(1, regles["delai_jours"]):
        monde.ticks_ecoules = requete.ouverte + jour
        R.avancer(monde)
    assert R.requete_de(monde, SAVOIE) == requete and concorde() == depart
    monde.ticks_ecoules += 1
    R.avancer(monde)
    assert R.requete_de(monde, SAVOIE) is None
    assert concorde() - depart == pytest.approx(REQUETES["ligue"].choix["tenir"].jauges["concorde"])


def test_la_reponse_deposee_le_dernier_jour_compte(monde, regles):
    requete = _ouvrir(monde, "ligue")
    monde.ticks_ecoules = requete.ouverte + regles["delai_jours"] - 1
    I.recevoir_intention(monde, _reponse("ceder"))
    droit = J.etat(monde, SAVOIE, J.charger_regles())["droit"]
    engine.tick(monde, random.Random(0))
    assert R.requete_de(monde, SAVOIE) is None
    assert J.etat(monde, SAVOIE, J.charger_regles())["droit"] - droit == pytest.approx(REQUETES["ligue"].choix["ceder"].jauges["droit"])


# --- L'IA ------------------------------------------------------------------------------------------------------

def _decider(monde, maison=SAVOIE, joueur=None, pleine=True, propositions=()):
    """La réponse que l'IA de cette maison décide, au jour de sa part."""
    while not _jour_de_la_part(maison, monde.ticks_ecoules):
        monde.ticks_ecoules += 1
    lues = RI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), joueur, pleine, propositions)
    return next((d["intention"] for d in lues if d["intention"]["maison"] == maison), None)


def test_l_ia_repond_par_l_intention_du_joueur_et_jamais_pour_lui(monde):
    _ouvrir(monde, "precheur")
    assert _decider(copy.deepcopy(monde), joueur=SAVOIE) is None and _decider(copy.deepcopy(monde), pleine=False) is None
    intention = _decider(monde)
    assert intention["type"] == R.REPONDRE and intention["choix"] in REQUETES["precheur"].choix
    _deposer(monde, intention)
    assert R.requete_de(monde, SAVOIE) is None


def _poids(monde, voulu, maison=SAVOIE, pris=()) -> float:
    prince = RI._Prince(D.Lecture(monde), maison, dict(pris))
    return prince.poids(REQUETES[prince.requete.identifiant].choix[voulu])


def test_un_tresor_plein_paie_plus_volontiers_et_un_tresor_vide_ne_paie_pas(monde):
    _ouvrir(monde, "tournoi")
    riche = _poids(monde, "tournoi")
    monde.monnaie.tresors = {**monde.monnaie.tresors, SAVOIE: 3.5 * MOIS}
    assert _poids(monde, "tournoi") < riche
    monde.monnaie.tresors = {**monde.monnaie.tresors, SAVOIE: 2.5 * MOIS}
    prince = RI._Prince(D.Lecture(monde), SAVOIE, {})
    assert not prince.permet(REQUETES["tournoi"].choix["tournoi"]) and prince.permet(REQUETES["tournoi"].choix["banquet"]), "il garde un mois au trésor"


def test_un_grand_vassal_obtient_ce_qu_un_petit_se_voit_refuser(monde):
    """La faveur pèse ce que l'homme a de gens, et moins quand il est déjà fidèle."""
    from sim.tests.test_vassalite import CHALLANT
    lourd = {}
    for vassal in (NICE, CHALLANT):
        _ouvrir(monde, "haute_justice", vassal=vassal)
        lourd[vassal] = _poids(monde, "accorder") - _poids(monde, "refuser")
    assert lourd[NICE] > lourd[CHALLANT]
    _ouvrir(monde, "haute_justice")
    _porter(monde, NICE, 40)
    assert _poids(monde, "accorder") - _poids(monde, "refuser") < lourd[NICE]


def test_le_caractere_du_prince_change_sa_reponse(monde):
    """À trésor égal, un prince cassant tient tête à la ligue qu'un autre achète ou contente."""
    _amener(monde, O.NOBLESSE, -45)
    _ouvrir(monde, "ligue")
    doux = _decider(copy.deepcopy(monde))["choix"]
    _chef(monde, SAVOIE, traits=("cassant",))
    _amener(monde, O.NOBLESSE, -45)
    dur = _decider(monde)["choix"]
    assert doux in ("ceder", "acheter") and dur == "tenir"


def test_l_ia_ne_compte_pas_deux_fois_les_memes_points(monde):
    _ouvrir(monde, "interdit")
    _jauge(monde, "sceau", 30.0)
    prince, plaider = RI._Prince(D.Lecture(monde), SAVOIE, {}), REQUETES["interdit"].choix["plaider"]
    assert prince.permet(plaider) and not RI._Prince(D.Lecture(monde), SAVOIE, {"sceau": 10}).permet(plaider)
    alliance = {"intention": {"type": I.TYPE_PROPOSER_ALLIANCE, "maison": SAVOIE, "cible": FRANCE}}
    pris = I.points_pris(monde, [alliance, {"intention": _reponse("plaider")}])
    assert pris == {SAVOIE: {"sceau": D.charger_regles().gestes["alliance_sceau"] + 25}}


def test_l_ia_ne_compte_pas_deux_fois_les_memes_pieces(monde):
    """Ce qu'un chantier du jour prend au trésor n'y est plus quand elle répond."""
    _ouvrir(monde, "tournoi")
    monde.monnaie.tresors = {**monde.monnaie.tresors, SAVOIE: 3.5 * MOIS}
    prince, tournoi = RI._Prince(D.Lecture(monde), SAVOIE, {}), REQUETES["tournoi"].choix["tournoi"]
    assert prince.permet(tournoi) and not RI._Prince(D.Lecture(monde), SAVOIE, {}, MOIS).permet(tournoi)
    pris = I.pieces_prises(monde, [{"intention": _reponse("tournoi")}])
    assert pris == {SAVOIE: -R.florins_de(D.Lecture(monde), SAVOIE, R.requete_de(monde, SAVOIE), tournoi)}


# --- La fenêtre -----------------------------------------------------------------------------------------------------

def _lus(monde) -> dict:
    return {"noms": noms_depuis_monde(monde), "pays": noms_des_pays_tenus(monde), "ecus": pays_tenus(monde)}


def _fenetre(monde, maison=SAVOIE, lus=None):
    document = PG.document_des_decisions(monde, maison, **(_lus(monde) if lus is None else lus))
    return next((d for d in document["decisions"] if d["cle"].startswith("requete:")), None)


def _alerte(monde, maison=SAVOIE):
    lues = A.document_des_alertes(monde, maison, noms_depuis_monde(monde))["alertes"]
    return next((cas for a in lues for cas in a["cas"] if cas["cle"].startswith("requete:")), None)


@pytest.fixture(scope="module")
def lus_du_depart(depart):
    return _lus(depart)


@pytest.mark.parametrize("identifiant", sorted(REQUETES))
def test_la_fenetre_dit_qui_demande_et_ce_que_chaque_reponse_change(monde, lus_du_depart, identifiant):
    requete, sorte = _ouvrir(monde, identifiant), REQUETES[identifiant]
    lue = _fenetre(monde, lus=lus_du_depart)
    assert lue["cle"] == f"requete:{identifiant}:{JOUR}" and lue["titre"] == sorte.nom and lue["jours"] == 40
    assert lue["icone"] == sorte.icone and (ICONES / f"{lue['icone']}.png").is_file()
    mots = _controler(monde, lue["rangees"], [x["geste"] for x in lue["choix"]], {lue["cle"]}) + [lue["dit"], lue["sinon"]]
    assert not any(set("{}|") & set(mot) for mot in mots), "nul mot du modèle ne reste"
    assert [mot for mot in mots if _illisible(mot) and not mot.lstrip("+−").replace(" ", "").replace("%", "").replace(",", "").isdigit()] == []
    assert lue["rangees"] or identifiant in ("lisiere",), "on sait à qui l'on répond"
    assert len(lue["choix"]) == len(sorte.choix)
    for servi, choix in zip(lue["choix"], sorte.choix.values()):
        geste = servi["geste"]
        assert json.loads(geste["intention"]) == _reponse(choix.identifiant) and geste["refus"] is None and geste["libelle"] == geste["nom"]
        effets = (bool(choix.florins) + len(choix.points) + len(choix.jauges) + len(choix.ordres) + len(choix.gens) + bool(choix.privilege)
                  + sum(map(len, choix.modificateurs.values())))
        assert len(servi["cases"]) == effets, "une case par effet"
        florins = R.florins_de(D.Lecture(monde), SAVOIE, requete, choix)
        assert not florins or servi["cases"][0]["texte"] == PG.dire_signe(florins)
    defaut = sorte.choix[sorte.par_defaut]
    assert lue["sinon"] in [x["geste"]["nom"] for x in lue["choix"]] and lue["sinon"].startswith(defaut.nom.split("{")[0])


def test_les_noms_s_accordent_dans_les_phrases(monde, lus_du_depart):
    _ouvrir(monde, "haute_justice")
    assert _fenetre(monde, lus=lus_du_depart)["dit"] == ("Le seigneur de Nice demande à juger les crimes de sang sur ses terres, sans en répondre à vos juges.")
    _ouvrir(monde, "lisiere")
    lue = _fenetre(monde, lus=lus_du_depart)
    assert lue["dit"].startswith("Le seigneur de Nice et le seigneur de Moudon se disputent un bois")
    assert [x["geste"]["libelle"] for x in lue["choix"]][:2] == ["Raison à Nice", "Raison à Moudon"]
    _ouvrir(monde, "frontiere", voisin=FRANCE)
    assert "ceux de la France" in _fenetre(monde, lus=lus_du_depart)["dit"]


def test_la_fenetre_eteint_ce_que_le_depot_refuserait(monde, lus_du_depart):
    _ouvrir(monde, "tournoi")
    _vider(monde)
    refus = {json.loads(x["geste"]["intention"])["choix"]: x["geste"]["refus"] for x in _fenetre(monde, lus=lus_du_depart)["choix"]}
    assert refus["refuser"] is None
    for choix in ("tournoi", "banquet"):
        assert refus[choix] == _refus(monde, _reponse(choix)) and not _illisible(refus[choix])


def test_l_alerte_mene_a_la_fenetre_et_compte_les_jours(monde):
    _ouvrir(monde, "charte")
    monde.ticks_ecoules += 35
    alerte, fenetre = _alerte(monde), _fenetre(monde)
    assert alerte["cle"] == fenetre["cle"] and alerte["vers"] == PG.vers(PG.UNE_DECISION, fenetre["cle"]) and fenetre["jours"] == 5
    assert alerte["dit"] == "Une charte de franchises : 5 jours pour décider" and (alerte["cell_id"], alerte["rang"]) == (CHAMBERY, 0)
    _deposer(monde, _reponse("refuser"))
    assert _alerte(monde) is None and _fenetre(monde) is None


# --- Le monde entier ---------------------------------------------------------------------------------------------------

def test_les_requetes_se_gardent_avec_la_partie_et_se_lisent_dans_la_photographie(monde):
    assert "requetes" not in monde.to_dict(), "nul n'a encore rien demandé"
    _ouvrir(monde, "haute_justice")
    monde.requetes.vues = {SAVOIE: {"haute_justice": JOUR}}
    document = monde.to_dict()["requetes"]
    assert document == {"ouvertes": {SAVOIE: {"identifiant": "haute_justice", "ouverte": JOUR, "mois": MOIS, "vassal": NICE}},
                        "vues": {SAVOIE: {"haute_justice": JOUR}}}
    json.dumps(document)
    relu = pickle.loads(pickle.dumps(monde))
    assert relu.requetes == monde.requetes and relu.to_dict() == monde.to_dict() and "requetes" not in sauvegarde.DERIVES


def test_un_monde_bati_a_la_main_n_a_pas_de_requetes(monde):
    monde.requetes = None
    R.ouvrir(D.Lecture(monde))
    R.avancer(monde)
    assert R.requete_de(monde, SAVOIE) is None and _decider(monde) is None
    assert _refus(monde, _reponse("refuser")) == "nulle requête n'attend votre réponse"
    assert _refus(monde, _geste(R.REPONDRE)) == "champ manquant : choix"


@pytest.mark.longue
def test_une_annee_de_requetes_ne_cree_ni_ne_perd_une_piece():
    """Toute l'Europe reçoit des requêtes et y répond : l'IA partout, par le même dépôt, sans un refus ni une réponse manquée."""
    from sim import service
    serveur = service.ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True)
    try:
        monde, vues, ouvertes, manquees = serveur.world, set(), 0, 0
        for _ in range(AN):
            serveur.jouer_un_tick()
            etat = monde.requetes
            manquees += sum(R.jours_pour_repondre(monde, r) <= 0 for r in etat.ouvertes.values())
            for maison, lues in etat.vues.items():
                ouvertes += sum(tick == monde.ticks_ecoules - 1 for tick in lues.values())
                vues |= set(lues)
        assert abs(_ecart(monde)) < 1e-6 * MO.total(monde.monnaie)
        assert manquees == 0 and len(vues) >= 10 and ouvertes >= 1.5 * len(D.Lecture(monde).pays)
        assert any(p.source.startswith("requete:") for p in monde.modificateurs)
    finally:
        serveur.server_close()
