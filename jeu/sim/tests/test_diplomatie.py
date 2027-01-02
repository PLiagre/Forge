"""L'opinion et les alliances (`sim/diplomatie.py`, `sim/diplomatie_ia.py`, `data/diplomatie.toml`).

- L'opinion est la somme de raisons nommées : chacune naît d'un fait du monde et cesse avec lui ; un souvenir s'efface.
- Une promesse amène un allié à la guerre, ou se paie ; nul ne promet aux deux camps d'une même guerre.
- Chaque geste se refuse avec sa raison, coûte ce que disent les données et ne crée pas une pièce.
- L'IA n'attaque que si rien ne la retient, répond d'après ce que la réponse pèse, et ne décide rien pour le joueur.
- La lecture d'un jour dit la même chose que les fonctions qui relisent le monde une à une.
"""
import copy
from dataclasses import replace
import math
import random
import re
import tomllib
from types import SimpleNamespace

import pytest

import sim.constants as c
from sim import diplomatie as D, diplomatie_ia as DI, engine, guerre as G, ia, jauges as J, monnaie as MO, paix as P, raisons as R
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.intentions import IntentionRefusee, points_des_gestes, recevoir_intention, sceau_libre, verifier_diplomatie
from sim.tests.test_guerre import _illisible
from sim.world import World

FRANCE, CASTILLE, PORTUGAL, ANGLETERRE, ECOSSE = "grande-3", "grande-5", "grande-4", "grande-1", "grande-2"
SAVOIE, BOURGOGNE, MILAN, GENEVE = "grande-12", "grande-27", "grande-10", "grande-71"
FLORENCE, BOLOGNE, GENES, SUISSES, SION = "institution-15", "institution-84", "institution-16", "institution-12", "institution-101"
OTTOMANS, BYZANCE, VALACHIE, HONGRIE = "grande-16", "grande-15", "grande-19", "grande-56"
SALUCES, MONTFERRAT, EMPEREUR = "grande-72", "grande-73", "grande-9"
AN = c.CALENDAR_DAYS_PER_YEAR


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    """Le monde de départ, sans guerre : ce qu'un test y met est la seule cause de ce qu'il lit."""
    neuf = copy.deepcopy(depart)
    neuf.guerres = []
    return neuf


@pytest.fixture(scope="module")
def regles():
    return D.charger_regles()


def _document():
    with open(D._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _raisons(monde, de, vers) -> dict:
    return {r["regle"]: r["points"] for r in D.Lecture(monde).raisons(de, vers)}


def _opinion(monde, de, vers) -> float:
    return D.Lecture(monde).opinion(de, vers)


def _jauge(monde, maison, reserve) -> float:
    return J.etat(monde, maison, J.charger_regles())[reserve]


def _riche(monde, maison, sceau=100, florins=100_000.0):
    """Des points de Sceau et des florins, pour que rien d'autre qu'une règle ne refuse un geste."""
    monde.jauges = {**monde.jauges, maison: J.etat(monde, maison, J.charger_regles()) | {"sceau": sceau}}
    monde.monnaie.tresors[maison] = florins
    return monde


def _deposer(monde, *intentions):
    for intention in intentions:
        recevoir_intention(monde, intention)
    engine._appliquer_intentions(monde)


def _geste(type_, maison, cible=None, **champs):
    return {"type": type_, "maison": maison} | ({} if cible is None else {"cible": cible}) | champs


def _refuse(monde, intention) -> str:
    avant = monde.to_dict()
    with pytest.raises(IntentionRefusee) as refus:
        recevoir_intention(monde, intention)
    assert monde.to_dict() == avant and not monde.intentions_en_attente
    return str(refus.value)


def _guerre(monde, agresseur, defenseur, allies=(), identifiant=50):
    guerre = G.Guerre(identifiant, agresseur, defenseur, monde.ticks_ecoules, None, tuple(allies))
    monde.guerres = [*monde.guerres, guerre]
    return guerre


def _allier(monde, une, autre, sorte=D.ALLIANCE):
    a, b = sorted((une, autre)) if sorte == D.ALLIANCE else (une, autre)
    monde.alliances = [*monde.alliances, D.Alliance(a, b, sorte, monde.ticks_ecoules)]


def _attendre(monde, jours):
    """Les jours passent pour la seule diplomatie."""
    for _ in range(jours):
        monde.ticks_ecoules += 1
        D.avancer(monde)


def _liens(monde) -> set:
    return {(lien.a, lien.b, lien.sorte) for lien in monde.alliances}


# --- Les données -----------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("raisons", "alliance", "points"), "beaucoup", "nombre fini"),
    (("raisons", "alliance", "points"), math.inf, "nombre fini"),
    (("raisons", "alliance", "nom"), " ", "un nom attendu"),
    (("raisons", "amitie"), {"nom": "Amitié", "points": 3}, "raisons"),
    (("souvenirs", "cadeau", "annees"), 0, "entier au moins égal à 1"),
    (("souvenirs", "cadeau", "au_plus"), 5, "au moins 20 attendu"),
    (("gestes", "alliance_sceau"), True, "nombre fini"),
    (("gestes", "jours_pour_repondre"), 2.5, "entier au moins égal à 1"),
    (("alliance", "amour"), 3, "champs"),
    (("noms", "forces"), "", "un nom attendu"),
    (("retenues", "alliance"), 3, "un nom attendu"),
    (("amours",), {}, "sections"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    *avant, dernier = chemin
    ou = document
    for cle in avant:
        ou = ou[cle]
    ou[dernier] = valeur
    with pytest.raises(D.DiplomatieInvalide, match=motif):
        D.lire_regles(document)
    # Contre-épreuve : le document du dépôt passe.
    assert D.lire_regles(_document()).ia == D.charger_regles().ia


def test_les_mots_de_la_diplomatie_ne_montrent_aucun_identifiant(regles):
    mots = [r.nom for r in (*regles.raisons.values(), *regles.souvenirs.values())] + [*regles.noms.values(), *regles.retenues.values()]
    assert len(mots) > 40 and not any("_" in mot or mot != mot.strip() for mot in mots)
    assert set(DI._QUESTIONS) == set(regles.retenues)


def test_les_alliances_de_1400_lient_des_pays_qui_traitent_et_disent_leur_source(depart):
    lecture = D.Lecture(depart)
    assert len(depart.alliances) >= 5 and (SAVOIE, BOURGOGNE, D.ALLIANCE) in _liens(depart)
    for lien in depart.alliances:
        assert lecture.traite(lien.a) and lecture.traite(lien.b) and lien.a < lien.b, lien
        assert not lecture.lies(lien.a, lien.b) and lien.a not in lecture.ennemis(lien.b), lien
        assert lien.raison.source and lien.raison.depuis <= 1400 and lien.debut == 0, lien
    _nul_n_a_promis_aux_deux_camps(depart)
    # Les faits de 1400 n'en défont aucune : le chargement les note jugées, et les rejuger n'y change rien.
    monde = copy.copy(depart)
    del monde._promesses_jugees
    D.avancer(monde)
    assert monde.alliances == depart.alliances and monde.alliances_finies == [] and not D._promesses_a_rejuger(monde)


# --- L'opinion -------------------------------------------------------------------------

def _renommee(monde):
    monde.jauges = {**monde.jauges, SAVOIE: J.etat(monde, SAVOIE, J.charger_regles()) | {"renom": 40}}


def _prise(monde):
    """Milan prend le bourg de Genève."""
    par_id = R.index_des_maisons(monde)
    cid = par_id[GENEVE].cell_id
    monde.prises = [{"tick": 0, "cell_id": cid, "de": GENEVE, "a": MILAN, "rangs": [], "armee": 0}]
    from sim.model import ecrire_maitre
    ecrire_maitre(monde.cells[cid].lieux[0], MILAN)


# (la raison, ce qui la fait naître, qui pense, de qui)
CAUSES = [
    ("alliance", lambda m: _allier(m, SAVOIE, MONTFERRAT), MONTFERRAT, SAVOIE),
    ("protection", lambda m: _allier(m, SAVOIE, MONTFERRAT, D.GARANTIE), MONTFERRAT, SAVOIE),
    ("ami_d_un_proche", lambda m: _allier(m, MONTFERRAT, BOURGOGNE), FRANCE, MONTFERRAT),
    ("ennemi_commun", lambda m: (_guerre(m, FRANCE, SAVOIE), _guerre(m, FRANCE, MONTFERRAT, identifiant=51)), MONTFERRAT, SAVOIE),
    ("renom", _renommee, MONTFERRAT, SAVOIE),
    ("revendication_faite", lambda m: setattr(m, "revendications", (*m.revendications, R.Revendication(MILAN, SAVOIE, m.revendications[0].raison))), MILAN, SAVOIE),
    ("revendication_subie", lambda m: setattr(m, "revendications", (*m.revendications, R.Revendication(SAVOIE, MILAN, m.revendications[0].raison))), MILAN, SAVOIE),
    ("place_perdue", _prise, GENEVE, MILAN),
    ("ami_de_l_ennemi", lambda m: (_guerre(m, FRANCE, MILAN), _allier(m, FRANCE, FLORENCE)), MILAN, FLORENCE),
    ("guerre", lambda m: _guerre(m, FRANCE, SAVOIE), SAVOIE, FRANCE),
]


@pytest.mark.parametrize("regle, causer, de, vers", CAUSES, ids=[cas[0] for cas in CAUSES])
def test_une_raison_nait_de_son_fait_et_pese_ce_que_disent_les_donnees(monde, regles, regle, causer, de, vers):
    avant = _raisons(monde, de, vers)
    assert regle not in avant
    causer(monde)
    apres = _raisons(monde, de, vers)
    attendu = regles.raisons[regle].points * (40 if regle == "renom" else 1)
    assert apres[regle] == pytest.approx(attendu)
    # Seule cette raison a changé ; une terre qui passe à un pays en fait aussi un voisin.
    autres = {r: p for r, p in apres.items() if r != regle}
    assert autres == avant if regle != "place_perdue" else set(autres) > set(avant)
    assert _opinion(monde, de, vers) == pytest.approx(math.fsum(autres.values()) + attendu)


def test_les_raisons_du_pays_lui_meme_la_foi_l_empire_l_hommage_et_les_terres(monde, regles):
    poids = {regle: r.points for regle, r in regles.raisons.items()}
    assert _raisons(monde, SUISSES, SAVOIE)["meme_ensemble"] == poids["meme_ensemble"]
    assert "meme_ensemble" not in _raisons(monde, FRANCE, SAVOIE)
    assert _raisons(monde, BYZANCE, OTTOMANS)["autre_foi"] == poids["autre_foi"]
    assert "autre_foi" not in _raisons(monde, FRANCE, SAVOIE)
    assert _raisons(monde, FRANCE, BOURGOGNE)["vassalite"] == _raisons(monde, BOURGOGNE, FRANCE)["vassalite"] == poids["vassalite"]
    assert _raisons(monde, FRANCE, SAVOIE)["terre_disputee"] == poids["terre_disputee"]
    # L'allié de son vassal, ou de son suzerain ; pas son propre allié, ni l'allié d'un inconnu.
    assert _raisons(monde, FRANCE, SAVOIE)["ami_d_un_proche"] == _raisons(monde, BOURGOGNE, ECOSSE)["ami_d_un_proche"] == poids["ami_d_un_proche"]
    for de, vers in ((BOURGOGNE, SAVOIE), (FRANCE, ECOSSE), (MILAN, SAVOIE)):
        assert "ami_d_un_proche" not in _raisons(monde, de, vers), (de, vers)
    # Un voisin plus fort inquiète, d'autant plus qu'il est plus fort ; un plus faible, un lointain, un suzerain, non.
    lecture = D.Lecture(monde)
    assert lecture.ecart(SAVOIE, SION) > 0 and _raisons(monde, SION, SAVOIE)["voisin_plus_fort"] == pytest.approx(
        poids["voisin_plus_fort"] * lecture.ecart(SAVOIE, SION))
    for de, vers in ((SAVOIE, SION), (SION, ANGLETERRE), (BOURGOGNE, FRANCE)):
        assert "voisin_plus_fort" not in _raisons(monde, de, vers), (de, vers)


def test_un_souvenir_s_efface_jour_apres_jour_et_s_ajoute_a_ce_qui_en_reste(monde, regles):
    cadeau = regles.souvenirs[D.CADEAU]
    base = _opinion(monde, SUISSES, SAVOIE)
    D._retenir(monde, [(SUISSES, SAVOIE, D.CADEAU)])
    assert _opinion(monde, SUISSES, SAVOIE) == pytest.approx(base + cadeau.points)
    monde.ticks_ecoules += cadeau.annees * AN // 2
    assert _opinion(monde, SUISSES, SAVOIE) == pytest.approx(base + cadeau.points / 2, abs=0.01)
    # Le même acte s'ajoute à ce qui en reste, sans passer la borne.
    D._retenir(monde, [(SUISSES, SAVOIE, D.CADEAU)])
    assert _opinion(monde, SUISSES, SAVOIE) == pytest.approx(base + 1.5 * cadeau.points, abs=0.01)
    assert len(monde.souvenirs) == 1
    for _ in range(5):
        D._retenir(monde, [(SUISSES, SAVOIE, D.CADEAU)])
    assert _raisons(monde, SUISSES, SAVOIE)[D.CADEAU] == cadeau.au_plus
    monde.ticks_ecoules += cadeau.annees * AN
    assert _opinion(monde, SUISSES, SAVOIE) == pytest.approx(base)
    # Un souvenir effacé sort du monde quand un autre y entre.
    D._retenir(monde, [(SION, SAVOIE, D.CADEAU)])
    assert [(s.de, s.vers) for s in monde.souvenirs] == [(SION, SAVOIE)]


def test_l_opinion_reste_dans_ses_bornes(monde):
    _guerre(monde, FRANCE, SAVOIE)
    for regle in (D.GUERRE_DECLAREE, D.PLACE_PRISE, D.PAIX_DU_CHEF, D.APPEL_REFUSE):
        for _ in range(4):
            D._retenir(monde, [(SAVOIE, FRANCE, regle)])
    assert math.fsum(_raisons(monde, SAVOIE, FRANCE).values()) < -100 == _opinion(monde, SAVOIE, FRANCE)


# --- La lecture d'un jour dit ce que le monde dit ------------------------------------------

def test_la_lecture_du_jour_egale_les_fonctions_qui_relisent_le_monde(depart):
    par_id, lecture, regles = R.index_des_maisons(depart), D.Lecture(depart), G.charger_regles()
    assert len(lecture.pays) > 80 and SAVOIE in lecture.pays
    for pays in lecture.pays:
        assert lecture.hommes(pays) == G.hommes_du_pays_maximum(depart, pays, regles, par_id), pays
        rivaux = R.rivaux(depart, pays, par_id)
        assert {autre: raison for autre in lecture.pays if autre != pays
                and (raison := lecture.raison_de_guerre(pays, autre)) is not None
                and R.verifier_paix_interieure(depart, pays, autre, par_id) is None
                and not G.en_guerre(depart, pays, autre, par_id=par_id)
                and R.treve_entre(depart, pays, autre, par_id) is None} == {
                    autre: raison for autre, raison in rivaux.items() if autre in lecture.pays}, pays
    for guerre in depart.guerres:
        assert guerre.defenseur in lecture.ennemis(guerre.agresseur) and guerre.agresseur in lecture.ennemis(guerre.defenseur)


def test_un_souverain_menace_est_plus_fort_a_portee_et_a_une_raison(depart):
    lecture, menaces = D.Lecture(depart), 0
    for pays in lecture.pays:
        for autre in lecture.menaces(pays):
            menaces += 1
            assert lecture.hommes(autre) > lecture.hommes(pays) and lecture.a_portee(autre, pays)
            assert autre in lecture.ennemis(pays) or lecture.raison_de_guerre(autre, pays) is not None, (autre, pays)
    assert menaces > 20 and FRANCE in lecture.menaces(SAVOIE) and BOURGOGNE not in lecture.menaces(SAVOIE)


# --- Qui traite ----------------------------------------------------------------------------

@pytest.mark.parametrize("maison, cible, motif", [
    ("seigneurie-1", SAVOIE, None),
    (SAVOIE, SAVOIE, "^on ne traite pas avec soi-même$"),
    (SAVOIE, "plausible-10430-4", "suzerain parle pour elle|pas de chancellerie"),
    ("grande-999", SAVOIE, "^maison inconnue ou mal formée"),
    (SAVOIE, "grande-999", "^cible inconnue"),
    (SAVOIE, 12, "^cible inconnue"),
])
def test_qui_traite_avec_qui(monde, maison, cible, motif):
    refus = D.refus_de_traiter(D.Lecture(monde), maison, cible)
    assert refus is None if motif is None else re.search(motif, refus)


# --- Le cadeau -----------------------------------------------------------------------------

def test_un_cadeau_quitte_le_tresor_voyage_et_se_retient_sans_creer_une_piece(monde, regles):
    _riche(monde, SAVOIE, florins=5_000.0)
    total, base = MO.total(monde.monnaie), _opinion(monde, SUISSES, SAVOIE)
    florins = D.prix_du_cadeau(D.Lecture(monde), SUISSES)
    assert florins == math.ceil(regles.gestes["cadeau_florins"] * math.sqrt(D.Lecture(monde).habitants(SUISSES))) > 100
    recu = monde.monnaie.tresors[SUISSES]
    _deposer(monde, _geste("envoyer_un_cadeau", SAVOIE, SUISSES))
    assert monde.monnaie.tresors[SAVOIE] == pytest.approx(5_000 - florins) and monde.monnaie.tresors[SUISSES] == recu
    assert MO.total(monde.monnaie) == pytest.approx(total)
    assert _opinion(monde, SUISSES, SAVOIE) == pytest.approx(base + regles.souvenirs[D.CADEAU].points)
    arrivee = max(tick for tick, coffres in monde.monnaie.en_route.items() if (SUISSES, MO.CADEAUX) in coffres)
    assert monde.monnaie.en_route[arrivee][SUISSES, MO.CADEAUX] == pytest.approx(florins) and arrivee > monde.ticks_ecoules
    # Un second la même année se refuse ; l'année passée, il part.
    assert re.search("^votre dernier cadeau est encore dans les mémoires : 365 jours", _refuse(monde, _geste("envoyer_un_cadeau", SAVOIE, SUISSES)))
    monde.ticks_ecoules += regles.gestes["cadeau_jours"]
    assert verifier_diplomatie(monde, _geste("envoyer_un_cadeau", SAVOIE, SUISSES))[0] is None


def test_deux_cadeaux_du_meme_jour_se_partagent_le_tresor(monde):
    lecture = D.Lecture(monde)
    _riche(monde, SAVOIE, florins=D.prix_du_cadeau(lecture, SUISSES) + 10.0)
    recevoir_intention(monde, _geste("envoyer_un_cadeau", SAVOIE, SUISSES))
    with pytest.raises(IntentionRefusee, match="florins"):
        recevoir_intention(monde, _geste("envoyer_un_cadeau", SAVOIE, MILAN))
    with pytest.raises(IntentionRefusee, match="^votre ambassade est déjà en chemin$"):
        recevoir_intention(monde, _geste("envoyer_un_cadeau", SAVOIE, SUISSES))


def test_on_ne_fait_pas_de_cadeau_a_l_ennemi(monde):
    _riche(monde, SAVOIE)
    _guerre(monde, MILAN, SAVOIE)
    assert _refuse(monde, _geste("envoyer_un_cadeau", SAVOIE, MILAN)) == "on n'envoie pas de cadeau à l'ennemi"


# --- L'alliance ----------------------------------------------------------------------------

def test_une_alliance_se_propose_coute_du_sceau_et_attend_la_reponse(monde, regles):
    _riche(monde, SAVOIE, sceau=25)
    _deposer(monde, _geste("proposer_alliance", SAVOIE, MONTFERRAT))
    assert _jauge(monde, SAVOIE, "sceau") == 25 - regles.gestes["alliance_sceau"]
    [demande] = monde.demandes
    assert (demande.sorte, demande.de, demande.a, demande.etat) == (D.ALLIANCE, SAVOIE, MONTFERRAT, D.EN_ATTENTE)
    assert "déjà proposée" in _refuse(monde, _geste("proposer_alliance", MONTFERRAT, SAVOIE))
    monde.maison_du_joueur = MONTFERRAT
    _deposer(monde, _geste("repondre_a_une_demande", MONTFERRAT, demande=demande.identifiant, accepte=True))
    assert (SAVOIE, MONTFERRAT, D.ALLIANCE) in _liens(monde) and monde.demandes[0].etat == D.ACCEPTEE
    assert _raisons(monde, MONTFERRAT, SAVOIE)["alliance"] == _raisons(monde, SAVOIE, MONTFERRAT)["alliance"] == regles.raisons["alliance"].points
    assert _refuse(monde, _geste("proposer_alliance", SAVOIE, MONTFERRAT)) == "cette maison est déjà votre alliée"
    assert "n'attend plus de réponse" in _refuse(monde, _geste("repondre_a_une_demande", MONTFERRAT, demande=demande.identifiant, accepte=True))


def test_une_demande_sans_reponse_se_refuse_au_bout_du_delai_puis_s_oublie(monde, regles):
    _riche(monde, SAVOIE)
    monde.maison_du_joueur = MONTFERRAT
    _deposer(monde, _geste("proposer_alliance", SAVOIE, MONTFERRAT))
    _attendre(monde, regles.gestes["jours_pour_repondre"] - 1)
    assert monde.demandes[0].etat == D.EN_ATTENTE
    _attendre(monde, 1)
    assert monde.demandes[0].etat == D.SANS_REPONSE and not _liens(monde) & {(SAVOIE, MONTFERRAT, D.ALLIANCE)}
    _attendre(monde, regles.gestes["demandes_gardees_jours"])
    assert monde.demandes == []


def test_le_jour_du_moteur_fait_avancer_la_diplomatie(monde, regles):
    monde.demandes = [D.Demande(0, D.ALLIANCE, SAVOIE, MONTFERRAT, monde.ticks_ecoules)]
    monde.ticks_ecoules += regles.gestes["jours_pour_repondre"]
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    assert monde.demandes[0].etat == D.SANS_REPONSE


def test_le_sceau_engage_par_les_gestes_deposes_ne_sert_pas_deux_fois(monde, regles):
    couts = regles.gestes
    _riche(monde, SAVOIE, sceau=couts["alliance_sceau"] + couts["garantie_sceau"] - 1)
    recevoir_intention(monde, _geste("proposer_alliance", SAVOIE, MONTFERRAT))
    assert points_des_gestes(monde, SAVOIE) == {"sceau": couts["alliance_sceau"]}
    assert sceau_libre(monde, SAVOIE) == couts["garantie_sceau"] - 1
    with pytest.raises(IntentionRefusee, match="points de Sceau"):
        recevoir_intention(monde, _geste("garantir", SAVOIE, SION))
    # Les gestes de jauge comptent la même réserve.
    cher = next(g for g, geste in J.charger_regles().gestes.items() if geste["cout"].get("sceau", 0) >= couts["garantie_sceau"])
    with pytest.raises(IntentionRefusee, match="points de Sceau"):
        recevoir_intention(monde, {"type": "depenser_jauge", "maison": SAVOIE, "geste": cher})


def test_ce_que_pese_une_alliance_suit_ses_causes(monde, regles):
    poids = regles.alliance

    def pese(regle):
        avis = D.peser_une_alliance(D.Lecture(monde), SAVOIE, MONTFERRAT)
        assert avis["total"] == pytest.approx(math.fsum(r["points"] for r in avis["raisons"])) and avis["accepte"] == (avis["total"] >= 0)
        return next((r["points"] for r in avis["raisons"] if r["regle"] == regle), 0)

    assert pese("engagement") == poids["engagement"]
    assert pese("opinion") == pytest.approx(poids["opinion"] * _opinion(monde, MONTFERRAT, SAVOIE))
    assert pese("forces") == pytest.approx(poids["forces"] * D.Lecture(monde).ecart(SAVOIE, MONTFERRAT)) and pese("forces") > 0
    # La Savoie a déjà la Bourgogne ; une alliance du Montferrat pèse davantage.
    assert pese("alliances") == poids["alliances_de_l_autre"]
    _allier(monde, MONTFERRAT, VALACHIE)
    assert pese("alliances") == poids["alliances_de_l_autre"] + poids["alliances"]
    # Une menace commune rapproche.
    assert (pese("menace_commune") > 0) == bool(set(D.Lecture(monde).menaces(MONTFERRAT)) & set(D.Lecture(monde).menaces(SAVOIE)))
    # Une guerre de la Savoie retient, sauf contre un ennemi du Montferrat.
    _guerre(monde, FRANCE, SAVOIE)
    assert pese("guerres") == poids["guerres"]
    _guerre(monde, FRANCE, MONTFERRAT, identifiant=51)
    assert pese("guerres") == 0 and pese("menace_commune") == poids["menace_commune"]
    # Et l'ennemi d'un allié ne s'allie pas à lui.
    _guerre(monde, SAVOIE, VALACHIE, identifiant=52)
    assert pese("ennemi_d_un_proche") == poids["ennemi_d_un_proche"]


def test_l_eloignement_ne_pese_qu_au_dela_des_jours_libres(regles):
    poids = regles.alliance
    assert D._eloignement(poids, poids["jours_libres"]) == 0
    assert D._eloignement(poids, poids["jours_libres"] + 4) == 4 * poids["eloignement"]
    assert D._eloignement(poids, 10_000) == D._eloignement(poids, None) == poids["eloignement_maximum"]


# --- La garantie et la rupture ----------------------------------------------------------------

def test_une_garantie_protege_un_plus_faible_et_ne_lie_que_qui_la_donne(monde, regles):
    _riche(monde, SAVOIE, sceau=50)
    _deposer(monde, _geste("garantir", SAVOIE, SION))
    lecture = D.Lecture(monde)
    assert _jauge(monde, SAVOIE, "sceau") == 50 - regles.gestes["garantie_sceau"]
    assert lecture.proteges(SAVOIE) == {SION} and lecture.garants(SION) == {SAVOIE} and SION not in lecture.allies(SAVOIE)
    assert _refuse(monde, _geste("garantir", SAVOIE, SION)) == "vous protégez déjà cette maison"
    assert _refuse(monde, _geste("garantir", SAVOIE, FRANCE)) == "cette maison est plus forte que vous : elle ne veut pas de votre protection"
    assert _refuse(monde, _geste("declarer_guerre", SAVOIE, SION)) == "vous protégez cette maison : retirez d'abord votre garantie"
    # L'alliance prend la place de la garantie.
    monde.maison_du_joueur = SION
    _deposer(monde, _geste("proposer_alliance", SAVOIE, SION))
    _deposer(monde, _geste("repondre_a_une_demande", SION, demande=0, accepte=True))
    assert {lien for lien in _liens(monde) if SION in lien} == {(SAVOIE, SION, D.ALLIANCE)} and monde.alliances_finies == []


def test_rompre_une_alliance_coute_du_renom_laisse_un_souvenir_et_une_treve(monde, regles):
    monde.jauges = {**monde.jauges, SAVOIE: J.etat(monde, SAVOIE, J.charger_regles()) | {"renom": 30}}
    assert _refuse(monde, _geste("declarer_guerre", SAVOIE, BOURGOGNE)) == "cette maison est votre alliée : rompez d'abord l'alliance"
    _deposer(monde, _geste("rompre_alliance", SAVOIE, BOURGOGNE))
    assert (SAVOIE, BOURGOGNE, D.ALLIANCE) not in _liens(monde)
    assert _jauge(monde, SAVOIE, "renom") == 30 + regles.gestes["rupture_renom"]
    assert _raisons(monde, BOURGOGNE, SAVOIE)[D.ALLIANCE_ROMPUE] == regles.souvenirs[D.ALLIANCE_ROMPUE].points
    treve = R.treve_entre(monde, SAVOIE, BOURGOGNE)
    assert treve.fin == monde.ticks_ecoules + regles.gestes["rupture_treve_annees"] * AN and treve.raison.regle == D.REGLE_RUPTURE
    assert [(f["maisons"], f["cause"], f["par"]) for f in monde.alliances_finies] == [([SAVOIE, BOURGOGNE], D.FIN_ROMPUE, SAVOIE)]
    assert _refuse(monde, _geste("rompre_alliance", SAVOIE, BOURGOGNE)) == "vous n'avez rien promis à cette maison"
    _attendre(monde, regles.gestes["demandes_gardees_jours"])
    assert monde.alliances_finies == []


# --- L'appel aux armes --------------------------------------------------------------------------

def _attaquer(monde, agresseur, cible, raison=True):
    """`agresseur` déclare la guerre à `cible`, avec une revendication pour raison."""
    if raison:
        monde.revendications = (*monde.revendications, R.Revendication(agresseur, cible, monde.revendications[0].raison))
    _deposer(monde, _geste("declarer_guerre", agresseur, cible))
    return monde.guerres[-1]


def test_une_guerre_declaree_appelle_les_allies_du_pays_attaque_et_inquiete_ses_voisins(monde, regles):
    guerre = _attaquer(monde, MILAN, SAVOIE)
    assert (guerre.agresseur, guerre.defenseur, guerre.allies) == (MILAN, SAVOIE, ())
    assert [(d.sorte, d.de, d.a, d.guerre) for d in monde.demandes] == [(D.APPEL, SAVOIE, BOURGOGNE, guerre.identifiant)]
    assert _raisons(monde, SAVOIE, MILAN)[D.GUERRE_DECLAREE] == regles.souvenirs[D.GUERRE_DECLAREE].points
    lecture = D.Lecture(monde)
    voisins = {m for cid in lecture.cellules(SAVOIE) for m in lecture.voisins(cid)} - {MILAN, SAVOIE}
    inquiets = {s.de for s in monde.souvenirs if s.regle == D.GUERRE_VOISINE}
    assert SUISSES in inquiets and inquiets <= voisins and MILAN not in inquiets


def test_un_allie_qui_vient_combat_a_ses_cotes_et_la_paix_des_tetes_le_libere(monde, regles):
    guerre = _attaquer(monde, MILAN, SAVOIE)
    monde.maison_du_joueur = BOURGOGNE
    _deposer(monde, _geste("repondre_a_une_demande", BOURGOGNE, demande=0, accepte=True))
    guerre = monde.guerres[-1]
    assert guerre.allies == ((BOURGOGNE, SAVOIE, monde.ticks_ecoules),) and R.camps(guerre) == ([MILAN], [SAVOIE, BOURGOGNE])
    assert guerre.en_document()["allies"] == [{"maison": BOURGOGNE, "tete": SAVOIE, "depuis": monde.ticks_ecoules}]
    assert G.en_guerre(monde, BOURGOGNE, MILAN) and G.en_guerre(monde, MILAN, BOURGOGNE)
    assert not G.en_guerre(monde, BOURGOGNE, SAVOIE) and not G.en_guerre(monde, FRANCE, MILAN)
    assert _raisons(monde, SAVOIE, BOURGOGNE)[D.APPEL_HONORE] == regles.souvenirs[D.APPEL_HONORE].points
    assert "vous combattez à ses côtés" in _refuse(monde, _geste("rompre_alliance", BOURGOGNE, SAVOIE))
    # La paix se signe entre les têtes ; l'allié la suit, et une trêve lie chacun à l'ennemi.
    [(refus, termes)] = [P.lire_termes({"donne": {"terres": [], "grain_kg": 0, "hommage": False},
                                        "recoit": {"terres": [], "grain_kg": 0, "hommage": False}, "treve_annees": 5})]
    assert refus is None
    _deposer(monde, {"type": "proposer_paix", "maison": MILAN, "cible": SAVOIE, "termes": termes.en_document()})
    _deposer(monde, {"type": "accepter_paix", "maison": SAVOIE, "proposition": monde.propositions[0].identifiant})
    assert monde.guerres == [] and not G.en_guerre(monde, BOURGOGNE, MILAN)
    assert R.treve_entre(monde, BOURGOGNE, MILAN) is not None and R.treve_entre(monde, SAVOIE, MILAN) is not None
    assert (SAVOIE, BOURGOGNE, D.ALLIANCE) in _liens(monde)


@pytest.mark.parametrize("attendre", [False, True], ids=["il refuse", "il se tait"])
def test_un_allie_qui_ne_vient_pas_perd_l_alliance_et_du_renom(monde, regles, attendre):
    _attaquer(monde, MILAN, SAVOIE)
    monde.maison_du_joueur = BOURGOGNE
    monde.jauges = {**monde.jauges, BOURGOGNE: J.etat(monde, BOURGOGNE, J.charger_regles()) | {"renom": 30}}
    if attendre:
        _attendre(monde, regles.gestes["jours_pour_repondre"])
    else:
        _deposer(monde, _geste("repondre_a_une_demande", BOURGOGNE, demande=0, accepte=False))
    assert monde.guerres[-1].allies == () and (SAVOIE, BOURGOGNE, D.ALLIANCE) not in _liens(monde)
    assert _jauge(monde, BOURGOGNE, "renom") == 30 + regles.gestes["refus_renom"]
    assert _raisons(monde, SAVOIE, BOURGOGNE)[D.APPEL_REFUSE] == regles.souvenirs[D.APPEL_REFUSE].points
    assert [(f["cause"], f["par"]) for f in monde.alliances_finies] == [(D.FIN_REFUS, BOURGOGNE)]


def test_un_allie_appele_a_attaquer_peut_rester_chez_lui_sans_manquer_a_sa_parole(monde, regles):
    guerre = _attaquer(monde, SAVOIE, MILAN)
    assert monde.demandes == []
    _deposer(monde, _geste("appeler_aux_armes", SAVOIE, BOURGOGNE, guerre=guerre.identifiant))
    monde.maison_du_joueur, renom = BOURGOGNE, _jauge(monde, BOURGOGNE, "renom")
    _deposer(monde, _geste("repondre_a_une_demande", BOURGOGNE, demande=0, accepte=False))
    assert _jauge(monde, BOURGOGNE, "renom") == renom and (SAVOIE, BOURGOGNE, D.ALLIANCE) in _liens(monde)
    assert _raisons(monde, SAVOIE, BOURGOGNE)[D.APPEL_DECLINE] == regles.souvenirs[D.APPEL_DECLINE].points
    assert "déjà appelé" in _refuse(monde, _geste("appeler_aux_armes", SAVOIE, BOURGOGNE, guerre=guerre.identifiant))


def test_qui_ne_peut_pas_venir_n_est_ni_appele_ni_coupable(monde):
    """Gênes et la Bourgogne ont la France pour suzerain : la Bourgogne ne combat pas Gênes, et son alliance tient."""
    guerre = _attaquer(monde, GENES, SAVOIE)
    assert monde.demandes == []
    _attendre(monde, 1)
    assert (SAVOIE, BOURGOGNE, D.ALLIANCE) in _liens(monde)
    assert _refuse(monde, _geste("appeler_aux_armes", SAVOIE, BOURGOGNE, guerre=guerre.identifiant)) == "l'hommage le lie à l'ennemi"
    assert _refuse(monde, _geste("appeler_aux_armes", SAVOIE, SUISSES, guerre=guerre.identifiant)) == "cette maison ne vous a rien promis"
    assert _refuse(monde, _geste("appeler_aux_armes", SAVOIE, BOURGOGNE, guerre=999)) == "cette guerre est finie"


def test_un_allie_que_nulle_route_n_amene_n_est_pas_appele(monde):
    """L'Écosse n'a de route ni vers la France ni vers la Savoie ; la Castille en a une, et bien longue pour attaquer."""
    guerre, lecture = _guerre(monde, FRANCE, SAVOIE), D.Lecture(monde)
    assert {CASTILLE, ECOSSE} <= lecture.allies(FRANCE) and lecture.jours(ECOSSE, FRANCE) is lecture.jours(ECOSSE, SAVOIE) is None
    assert _refuse(monde, _geste("appeler_aux_armes", FRANCE, ECOSSE, guerre=50)) == "aucune route ne le mène à cette guerre"
    assert D.refus_d_aider(lecture, CASTILLE, FRANCE, guerre) is None
    # Pour attaquer, la route va jusqu'à l'ennemi ; pour défendre, jusqu'au plus proche des deux.
    loin, pres = lecture.jours(CASTILLE, SAVOIE), lecture.jours(CASTILLE, FRANCE)
    assert loin > pres and D._jours_jusqu_a_la_guerre(lecture, CASTILLE, FRANCE, guerre) == loin
    assert D._jours_jusqu_a_la_guerre(lecture, CASTILLE, FRANCE, replace(guerre, agresseur=SAVOIE, defenseur=FRANCE)) == pres


def test_un_allie_dont_le_suzerain_nous_attaque_le_suit(monde):
    """La France attaque la Savoie : la Bourgogne suit son suzerain, et l'alliance tombe sans que personne l'ait rompue."""
    guerre = _attaquer(monde, FRANCE, SAVOIE)
    assert monde.demandes == [] and G.en_guerre(monde, BOURGOGNE, SAVOIE)
    assert _refuse(monde, _geste("appeler_aux_armes", SAVOIE, BOURGOGNE, guerre=guerre.identifiant)) == "ce pays combat déjà de l'autre côté"
    _attendre(monde, 1)
    assert (SAVOIE, BOURGOGNE, D.ALLIANCE) not in _liens(monde)
    assert [(f["cause"], f["par"]) for f in monde.alliances_finies] == [(D.FIN_GUERRE, None)]


def test_quitter_la_guerre_d_un_allie_se_paie_et_interdit_d_y_revenir(monde, regles):
    _attaquer(monde, MILAN, SAVOIE)
    monde.maison_du_joueur = BOURGOGNE
    monde.jauges = {**monde.jauges, BOURGOGNE: J.etat(monde, BOURGOGNE, J.charger_regles()) | {"renom": 30}}
    _deposer(monde, _geste("repondre_a_une_demande", BOURGOGNE, demande=0, accepte=True))
    guerre = monde.guerres[-1]
    assert _refuse(monde, _geste("se_retirer", SAVOIE, guerre=guerre.identifiant)) == "vous menez cette guerre : seule une paix la finit"
    assert _refuse(monde, _geste("se_retirer", FRANCE, guerre=guerre.identifiant)) == "vous n'êtes pas dans cette guerre"
    _deposer(monde, _geste("se_retirer", BOURGOGNE, guerre=guerre.identifiant))
    assert monde.guerres[-1].allies == () and not G.en_guerre(monde, BOURGOGNE, MILAN)
    assert _jauge(monde, BOURGOGNE, "renom") == 30 + regles.gestes["retrait_renom"]
    assert _raisons(monde, SAVOIE, BOURGOGNE)[D.GUERRE_ABANDONNEE] == regles.souvenirs[D.GUERRE_ABANDONNEE].points
    assert (SAVOIE, BOURGOGNE, D.ALLIANCE) not in _liens(monde)
    treve = R.treve_entre(monde, BOURGOGNE, MILAN)
    assert treve.raison.regle == D.REGLE_RETRAIT and treve.fin == monde.ticks_ecoules + regles.gestes["retrait_treve_annees"] * AN


def test_ce_que_pese_un_appel_suit_ses_causes(monde, regles):
    guerre, poids = _guerre(monde, MILAN, SAVOIE), regles.appel

    def pese(regle, allie=BOURGOGNE, tete=SAVOIE, laquelle=guerre):
        avis = D.peser_un_appel(D.Lecture(monde), allie, tete, laquelle)
        return next((r["points"] for r in avis["raisons"] if r["regle"] == regle), 0)

    assert pese("parole_en_defense") == poids["parole_en_defense"] and pese("parole_en_attaque") == 0
    offensive = replace(guerre, agresseur=SAVOIE, defenseur=MILAN)
    assert pese("parole_en_attaque", laquelle=offensive) == poids["parole_en_attaque"]
    assert pese("opinion") == pytest.approx(poids["opinion"] * _opinion(monde, BOURGOGNE, SAVOIE))
    assert pese("opinion_de_l_ennemi") == pytest.approx(poids["opinion_de_l_ennemi"] * _opinion(monde, BOURGOGNE, MILAN))
    lecture = D.Lecture(monde)
    nous, eux = lecture.hommes(BOURGOGNE) + lecture.hommes(SAVOIE), lecture.hommes(MILAN)
    assert pese("forces") == pytest.approx(poids["forces"] * (nous - eux) / (nous + eux))
    assert pese("guerres") == pese("ami_de_l_ennemi") == pese("sans_pieces") == 0
    monde.monnaie.tresors[BOURGOGNE] = 0.0
    assert pese("sans_pieces") == poids["sans_pieces"]
    _guerre(monde, CASTILLE, BOURGOGNE, identifiant=51)
    assert pese("guerres") == poids["guerres"]
    _allier(monde, BOURGOGNE, MILAN)
    assert pese("ami_de_l_ennemi") == poids["ami_de_l_ennemi"]


# --- Nul n'est l'allié des deux camps ---------------------------------------------------------------

def _nul_n_a_promis_aux_deux_camps(monde):
    """Pour chaque guerre, aucun pays n'a promis de défendre un pays de chaque camp ; un appel sans réponse n'a pas
    encore choisi."""
    lecture = D.Lecture(monde)
    attendus = {(d.a, d.guerre) for d in monde.demandes if d.sorte == D.APPEL and d.etat == D.EN_ATTENTE}
    for guerre in monde.guerres:
        attaquants, attaques = map(set, R.camps(guerre))
        for pays in lecture.pays:
            if (pays, guerre.identifiant) not in attendus:
                promis = lecture.promis(pays)
                assert not (promis & attaquants and promis & attaques), (pays, guerre)


def test_nul_ne_promet_aux_deux_camps_d_une_guerre(monde):
    for maison in (MONTFERRAT, SAVOIE, SUISSES):
        _riche(monde, maison)
    _allier(monde, SAVOIE, MONTFERRAT)
    _guerre(monde, MILAN, SAVOIE)
    assert _refuse(monde, _geste("proposer_alliance", MONTFERRAT, MILAN)) == "cette maison combat un pays que vous avez promis de défendre"
    assert _refuse(monde, _geste("proposer_alliance", MILAN, MONTFERRAT)).startswith("cette maison a promis de défendre votre ennemi")
    assert verifier_diplomatie(monde, _geste("proposer_alliance", MONTFERRAT, SUISSES))[0] is None


def test_l_allie_des_deux_camps_garde_la_promesse_faite_au_pays_attaque(monde):
    """La Hongrie, alliée de la Savoie et de Milan, est appelée : elle n'a pas choisi. Une trêve l'empêche de répondre :
    sa promesse à l'agresseur tombe."""
    monde.alliances = []
    _allier(monde, HONGRIE, SAVOIE)
    _allier(monde, HONGRIE, MILAN)
    _attaquer(monde, MILAN, SAVOIE)
    assert [(d.a, d.etat) for d in monde.demandes] == [(HONGRIE, D.EN_ATTENTE)]
    _attendre(monde, 1)
    assert len(monde.alliances) == 2
    P.poser_une_treve(monde, HONGRIE, MILAN, 5, D.REGLE_RUPTURE, "Une trêve.")
    monde.maison_du_joueur = HONGRIE
    _deposer(monde, _geste("repondre_a_une_demande", HONGRIE, demande=0, accepte=True))
    assert monde.demandes[0].etat == D.REFUSEE and monde.guerres[-1].allies == ()
    _attendre(monde, 1)
    assert _liens(monde) == {(SAVOIE, HONGRIE, D.ALLIANCE)}
    assert [(set(f["maisons"]), f["cause"]) for f in monde.alliances_finies] == [({HONGRIE, MILAN}, D.FIN_DEUX_CAMPS)]


def test_une_promesse_tombe_quand_la_guerre_l_hommage_ou_la_ruine_la_defont(monde):
    monde.alliances = []
    _allier(monde, MILAN, FLORENCE)
    _allier(monde, SAVOIE, SION)
    _allier(monde, FRANCE, CASTILLE)
    _guerre(monde, MILAN, FLORENCE)
    monde.liens_des_maisons = {**monde.liens_des_maisons, SION: R.Lien(SAVOIE, ())}
    D.avancer(monde)
    assert _liens(monde) == {(FRANCE, CASTILLE, D.ALLIANCE)}
    # Le jour où sa dernière terre change de main, un pays perd ses alliances.
    par_id = R.index_des_maisons(monde)
    for cellule in monde.cells.values():
        for lieu in cellule.lieux:
            if lieu.maitre is not None and R.tete_du_pays(par_id, lieu.maitre) == CASTILLE:
                from sim.model import ecrire_maitre
                ecrire_maitre(lieu, PORTUGAL)
    monde.prises = [{"tick": monde.ticks_ecoules, "cell_id": 10210, "de": CASTILLE, "a": PORTUGAL, "rangs": [], "armee": 0}]
    D.avancer(monde)
    assert _liens(monde) == set()
    assert {frozenset(f["maisons"]): f["cause"] for f in monde.alliances_finies} == {
        frozenset((MILAN, FLORENCE)): D.FIN_GUERRE, frozenset((SAVOIE, SION)): D.FIN_HOMMAGE,
        frozenset((FRANCE, CASTILLE)): D.FIN_SANS_TERRE}


# --- L'Empire et les conquêtes -----------------------------------------------------------------------

def test_la_guerre_entre_deux_membres_de_l_empire_se_paie(monde, regles):
    droit = _jauge(monde, SAVOIE, "droit")
    _attaquer(monde, SAVOIE, GENEVE)
    assert _jauge(monde, SAVOIE, "droit") == max(J.charger_regles().jauges["droit"]["minimum"], droit + regles.gestes["empire_droit"])
    assert _raisons(monde, EMPEREUR, SAVOIE)[D.PAIX_DU_CHEF] == regles.souvenirs[D.PAIX_DU_CHEF].points
    assert _raisons(monde, SUISSES, SAVOIE)[D.PAIX_DE_L_EMPIRE] == regles.souvenirs[D.PAIX_DE_L_EMPIRE].points
    assert not any(s.regle in (D.PAIX_DU_CHEF, D.PAIX_DE_L_EMPIRE) for s in monde.souvenirs if s.de in (GENEVE, FRANCE))


def test_hors_de_l_empire_la_guerre_ne_coute_ni_droit_ni_estime(monde):
    droit = _jauge(monde, SAVOIE, "droit")
    _attaquer(monde, SAVOIE, SALUCES)
    assert _jauge(monde, SAVOIE, "droit") == droit
    assert not any(s.regle in (D.PAIX_DU_CHEF, D.PAIX_DE_L_EMPIRE) for s in monde.souvenirs)


@pytest.mark.parametrize("arrive, regle", [(D.la_place_est_prise, D.PLACE_PRISE), (D.la_terre_est_cedee, D.TERRE_CEDEE)])
def test_grandir_inquiete_ceux_qui_bordent_la_terre_prise(monde, regles, arrive, regle):
    cid = R.index_des_maisons(monde)[GENEVE].cell_id
    voisins = {m for m in D.Lecture(monde).voisins(cid)} - {GENEVE, SAVOIE}
    arrive(monde, cid, GENEVE, SAVOIE)
    assert _raisons(monde, GENEVE, SAVOIE)[regle] == regles.souvenirs[regle].points
    inquiets = {s.de: s.points for s in monde.souvenirs if s.regle == D.CONQUETE_VOISINE}
    # L'alliée ne s'inquiète pas.
    assert inquiets and set(inquiets) == voisins - {BOURGOGNE} and set(inquiets.values()) == {regles.souvenirs[D.CONQUETE_VOISINE].points}
    # Une terre passée d'un vassal à son suzerain n'a pas changé de pays.
    par_id, avant = R.index_des_maisons(monde), list(monde.souvenirs)
    vassal = next(m for m in par_id if m != SAVOIE and R.tete_du_pays(par_id, m) == SAVOIE)
    arrive(monde, cid, vassal, SAVOIE)
    assert monde.souvenirs == avant
    # Un seigneur sans chancellerie ne se souvient pas ; les voisins de sa terre, si.
    seul = next(m for m in par_id if par_id[m].sorte == "plausible" and R.tete_du_pays(par_id, m) == m)
    arrive(monde, cid, seul, MILAN)
    assert seul not in {s.de for s in monde.souvenirs} and MILAN in {s.vers for s in monde.souvenirs}


# --- Ce qui retient d'attaquer --------------------------------------------------------------------------

def _regles_des_retenues(monde, maison, cible):
    lecture = D.Lecture(monde)
    raison = lecture.raison_de_guerre(maison, cible) or monde.revendications[0].raison
    lues = DI.retenues(lecture, maison, cible, raison)
    assert (cible in DI.rivaux_sans_retenue(lecture, maison, {cible: raison})) == (not lues)
    return {r["regle"]: r["maisons"] for r in lues}


def _mur(monde):
    """Vingt ans de paix : la paix trop jeune ne retient plus personne."""
    monde.ticks_ecoules = 20 * AN
    return monde


def test_milan_que_rien_ne_retient_attaque_et_chaque_retenue_l_en_empeche(monde, regles):
    """Milan, plus fort que Montferrat et à portée : chaque fait nouveau ajoute sa retenue, et elle seule."""
    _mur(monde)
    monde.alliances = []
    monde.jauges = {**monde.jauges, MILAN: J.etat(monde, MILAN, J.charger_regles()) | {"droit": 80}}
    assert _regles_des_retenues(monde, MILAN, MONTFERRAT) == {}

    def avec(faire):
        neuf = copy.deepcopy(monde)
        faire(neuf)
        return set(_regles_des_retenues(neuf, MILAN, MONTFERRAT))

    assert avec(lambda m: _allier(m, MILAN, MONTFERRAT, D.GARANTIE)) == {"alliance"}
    assert avec(lambda m: P.poser_une_treve(m, MILAN, MONTFERRAT, 5, D.REGLE_RUPTURE, "Une trêve.")) == {"treve"}
    assert avec(lambda m: m.liens_des_maisons.update({MONTFERRAT: R.Lien(MILAN, ())})) >= {"suzerain"}
    assert avec(lambda m: _guerre(m, FRANCE, MILAN)) == {"guerre"}
    assert avec(lambda m: [D._retenir(m, [(MILAN, MONTFERRAT, D.CADEAU)]) for _ in range(3)]) == {"opinion"}

    def fraiche(m):
        m.paix = [{"tick": m.ticks_ecoules - 30, "guerre": {"agresseur": MILAN, "defenseur": FRANCE, "allies": [], "identifiant": 9}}]
    assert avec(fraiche) == {"paix"}


def test_les_defenseurs_et_les_forces_retiennent(monde):
    _mur(monde)
    lecture = D.Lecture(monde)
    seuil = lecture.regles.ia["rapport_pour_attaquer"]
    assert "forces" in _regles_des_retenues(monde, SAVOIE, FRANCE) and lecture.hommes(SAVOIE) < lecture.hommes(FRANCE)
    # Milan, plus fort que la Savoie seule, l'est encore assez contre elle et la Bourgogne, qui viendrait ; il ne l'est
    # plus quand Gênes viendrait aussi.
    assert lecture.hommes(MILAN) > seuil * (lecture.hommes(SAVOIE) + lecture.hommes(BOURGOGNE))
    assert "defenseurs" not in _regles_des_retenues(monde, MILAN, SAVOIE)
    _allier(monde, SAVOIE, GENES)
    assert lecture.hommes(MILAN) < seuil * sum(map(lecture.hommes, (SAVOIE, BOURGOGNE, GENES)))
    assert _regles_des_retenues(monde, MILAN, SAVOIE)["defenseurs"] == [BOURGOGNE, GENES]
    monde.alliances = []
    assert "defenseurs" not in _regles_des_retenues(monde, MILAN, SAVOIE)


def test_l_alliance_de_bourgogne_protege_de_la_france_un_prince_peu_estime(monde):
    """La France ménage l'allié de son vassal malgré la terre qu'ils se disputent, même quand son Renom baisse ; seul, plus rien ne
    retient son opinion."""
    _mur(monde)
    for renom in (0, -20):
        monde.jauges = {**monde.jauges, SAVOIE: J.etat(monde, SAVOIE, J.charger_regles()) | {"renom": renom}}
        assert "opinion" in _regles_des_retenues(monde, FRANCE, SAVOIE), renom
    monde.alliances = []
    assert "opinion" not in _regles_des_retenues(monde, FRANCE, SAVOIE)


def test_un_membre_de_l_empire_sans_droit_n_en_rompt_pas_la_paix(monde, regles):
    _mur(monde)
    seuil = regles.ia["droit_pour_rompre_la_paix"]
    for droit, retenu in ((seuil - 1, True), (seuil, False)):
        monde.jauges = {**monde.jauges, SAVOIE: J.etat(monde, SAVOIE, J.charger_regles()) | {"droit": droit}}
        assert ("droit" in _regles_des_retenues(monde, SAVOIE, SION)) == retenu
        assert "droit" not in _regles_des_retenues(monde, SAVOIE, SALUCES)


def test_une_proie_seule_fait_attendre_moins_longtemps(monde, regles, monkeypatch):
    """La France contre la Savoie seule : elle a deux fois ses hommes. Avec un défenseur qui viendrait, ou une cible plus
    forte, la paix entière compte. Les données livrées donnent à la proie les mêmes années qu'aux autres : un délai de
    proie d'un an, posé ici, montre qu'il raccourcit l'attente."""
    longue = G.charger_regles().ia_annees_de_paix
    assert regles.ia["annees_de_paix_d_une_proie"] <= longue
    courte = 1
    proie = SimpleNamespace(**{**vars(regles), "ia": {**regles.ia, "annees_de_paix_d_une_proie": courte}})
    monkeypatch.setattr(D, "charger_regles", lambda: proie)
    monde.alliances = []
    monde.ticks_ecoules = 20 * AN

    def depuis(annees):
        monde.paix = [{"tick": monde.ticks_ecoules - annees * AN, "guerre": {
            "agresseur": FRANCE, "defenseur": ANGLETERRE, "allies": [], "identifiant": 9}}]
        return "paix" in _regles_des_retenues(monde, FRANCE, SAVOIE)
    assert [depuis(annees) for annees in (courte - 1, courte, longue)] == [True, False, False]
    _allier(monde, SAVOIE, CASTILLE)
    assert [m for m, avis in D.defenseurs(D.Lecture(monde), FRANCE, SAVOIE) if avis["accepte"]] == [CASTILLE]
    assert [depuis(annees) for annees in (courte, longue)] == [True, False]


# --- L'IA ------------------------------------------------------------------------------------------------

def _decider(monde, joueur=None, pleine=True):
    monde.maison_du_joueur = joueur
    return DI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), joueur, pleine)


def test_l_ia_repond_le_lendemain_d_apres_ce_que_la_reponse_pese(monde):
    _attaquer(monde, MILAN, SAVOIE)
    assert not [g for g in _decider(monde, pleine=False) if g["intention"]["type"] == "repondre_a_une_demande"]
    monde.ticks_ecoules += 1
    [geste] = [g for g in _decider(monde, pleine=False) if g["intention"]["maison"] == BOURGOGNE]
    avis = D.peser_un_appel(D.Lecture(monde), BOURGOGNE, SAVOIE, monde.guerres[-1])
    assert geste["intention"]["accepte"] == avis["accepte"] and geste["raison"]["total"] == avis["total"]
    assert geste["raison"]["raisons"] == avis["raisons"] and geste["raison"]["cible"] == SAVOIE
    # Une alliance qui pèse contre elle se refuse.
    monde.demandes = [*monde.demandes, D.Demande(9, D.ALLIANCE, SAVOIE, SALUCES, monde.ticks_ecoules - 1)]
    [refus] = [g for g in _decider(monde, pleine=False) if g["intention"]["maison"] == SALUCES]
    assert not refus["intention"]["accepte"] and refus["raison"]["total"] < 0
    # Le joueur répond seul.
    assert not [g for g in _decider(monde, joueur=BOURGOGNE) if g["intention"]["maison"] == BOURGOGNE]


def test_l_ia_cherche_un_allie_contre_ce_qui_la_menace_et_chacun_de_ses_gestes_se_depose(depart):
    """Un mois de décisions du premier jour : chaque geste passe par le dépôt, et une alliance vise une menace commune."""
    monde = copy.deepcopy(depart)
    for maison in D.Lecture(monde).pays:
        _riche(monde, maison)
    vus = []
    for jour in range(c.FENETRE_FLUX_TICKS):
        monde.ticks_ecoules = c.FENETRE_FLUX_TICKS + jour
        vus += _decider(monde)
    par_type = {}
    for geste in vus:
        par_type.setdefault(geste["intention"]["type"], []).append(geste)
        assert verifier_diplomatie(monde, geste["intention"])[0] is None, geste
    assert {"proposer_alliance", "envoyer_un_cadeau", "appeler_aux_armes"} <= set(par_type), {k: len(v) for k, v in par_type.items()}
    lecture = D.Lecture(monde)
    for geste in par_type["proposer_alliance"]:
        maison, cible = geste["intention"]["maison"], geste["intention"]["cible"]
        assert D.peser_une_alliance(lecture, cible, maison)["accepte"] and D.peser_une_alliance(lecture, maison, cible)["accepte"]


def test_l_ia_n_offre_que_ce_qui_depasse_sa_reserve(monde):
    monde.ticks_ecoules, comptes, offerts = c.FENETRE_FLUX_TICKS, MO.charger_regles(), 0
    for maison in D.Lecture(monde).pays:
        # Sa cour lui a coûté mille florins le mois fini : elle garde de quoi la tenir.
        monde.monnaie.comptes[maison] = {MO.CLOS: {MO.COUR: -1000.0}}
        monde.monnaie.tresors[maison] = 1e7
        trouve = DI._offrir(D.Lecture(monde), maison, comptes)
        if trouve is None:
            continue
        offerts, (intention, raison) = offerts + 1, trouve
        # Le même trésor, à un florin du prix au-delà de sa réserve : ce cadeau-là ne part plus.
        monde.monnaie.tresors[maison] = 1e7 - raison["florins_au_dela_de_la_reserve"] + raison["florins"] - 1
        moins = DI._offrir(D.Lecture(monde), maison, comptes)
        assert moins is None or moins[0]["cible"] != intention["cible"], maison
        monde.monnaie.tresors[maison] += 1
        assert DI._offrir(D.Lecture(monde), maison, comptes)[0] == intention
        # Un autre geste du jour a déjà pris ce florin.
        moins = DI._offrir(D.Lecture(monde), maison, comptes, 1)
        assert moins is None or moins[0]["cible"] != intention["cible"], maison
    assert offerts > 10


def test_l_ia_rompt_avec_qui_elle_deteste_et_quitte_une_guerre_sans_issue(monde, regles):
    monde.ticks_ecoules = c.FENETRE_FLUX_TICKS
    assert DI._rompre(D.Lecture(monde), BOURGOGNE, None) is None
    for regle in (D.PLACE_PRISE, D.APPEL_REFUSE, D.TERRE_CEDEE):
        D._retenir(monde, [(BOURGOGNE, SAVOIE, regle)])
    assert _opinion(monde, BOURGOGNE, SAVOIE) < regles.ia["opinion_pour_rompre"]
    intention, raison = DI._rompre(D.Lecture(monde), BOURGOGNE, None)
    assert (intention["type"], intention["cible"], raison["regle"]) == ("rompre_alliance", SAVOIE, "elle_rompt_une_promesse")
    # Elle est entrée en guerre aux côtés de la Savoie contre Milan : elle n'y viendrait plus.
    _guerre(monde, MILAN, SAVOIE, [(BOURGOGNE, SAVOIE, 0)])
    assert DI._rompre(D.Lecture(monde), BOURGOGNE, None) is None
    _guerre(monde, CASTILLE, BOURGOGNE, identifiant=51)
    monde.monnaie.tresors[BOURGOGNE] = 0.0
    avis = D.peser_un_appel(D.Lecture(monde), BOURGOGNE, SAVOIE, monde.guerres[0])
    trouve = DI._quitter_une_guerre(D.Lecture(monde), BOURGOGNE, None)
    assert (trouve is not None) == (avis["total"] < regles.ia["appel_pour_quitter"])


def test_l_ia_ne_derange_le_joueur_qu_une_fois_par_saison(monde, regles):
    lecture = D.Lecture(monde)
    assert DI._joueur_a_deranger(lecture, SAVOIE)
    monde.demandes = [D.Demande(0, D.ALLIANCE, MONTFERRAT, SAVOIE, monde.ticks_ecoules)]
    assert not DI._joueur_a_deranger(D.Lecture(monde), SAVOIE)
    monde.demandes = [replace(monde.demandes[0], etat=D.REFUSEE)]
    assert not DI._joueur_a_deranger(D.Lecture(monde), SAVOIE)
    monde.ticks_ecoules += regles.ia["jours_entre_demandes"]
    assert DI._joueur_a_deranger(D.Lecture(monde), SAVOIE)


def test_aucun_refus_ne_montre_un_identifiant(monde):
    """Chaque refus que le joueur peut lire, pour chaque geste contre chacun de ses voisins."""
    _allier(monde, SAVOIE, SION, D.GARANTIE)
    _guerre(monde, MILAN, SAVOIE)
    lus, lecture = set(), D.Lecture(monde)
    for cible in lecture.pays:
        for type_ in ("envoyer_un_cadeau", "proposer_alliance", "garantir", "rompre_alliance"):
            lus.add(verifier_diplomatie(monde, _geste(type_, SAVOIE, cible), lecture)[0])
        lus.add(verifier_diplomatie(monde, _geste("appeler_aux_armes", SAVOIE, cible, guerre=50), lecture)[0])
    lus.discard(None)
    assert len(lus) >= 8
    for refus in lus:
        assert not re.search(r"grande-|institution-|seigneurie-|_", refus) and _illisible(refus) is None, refus


# --- Une année du monde -------------------------------------------------------------------------------------

@pytest.mark.longue
def test_en_un_an_une_guerre_entraine_un_allie_et_nul_n_est_l_allie_des_deux_camps(depart):
    monde, rng, releve, entres = copy.deepcopy(depart), random.Random(0), [], set()
    maisons, demandes = toutes_les_maisons_de_l_ia(monde), 0
    for _ in range(AN):
        J.avant_le_tick(monde)
        ia.jouer_ia(monde, releve, maisons)
        engine.tick(monde, rng, monde.ticks_ecoules)
        entres |= {(allie, tete) for g in monde.guerres for allie, tete, _depuis in g.allies}
        demandes = max(demandes, len(monde.demandes))
        _nul_n_a_promis_aux_deux_camps(monde)
        for guerre in monde.guerres:
            une, autre = map(set, R.camps(guerre))
            assert une.isdisjoint(autre)
    assert entres and demandes and monde.souvenirs
    # Aucun geste de l'IA n'a été refusé au dépôt sans qu'un autre du même jour l'ait devancé.
    refuses = [e for e in releve if "refus" in e and e["intention"]["type"] in I_TYPES]
    acceptes = [e for e in releve if "refus" not in e and e["intention"]["type"] in I_TYPES]
    assert acceptes and len(refuses) <= len(acceptes) // 20, [e["refus"] for e in refuses[:5]]


I_TYPES = ("envoyer_un_cadeau", "proposer_alliance", "garantir", "rompre_alliance", "appeler_aux_armes", "se_retirer",
           "repondre_a_une_demande")
