"""Les consignes d'une ville dessinée (`sim/consignes.py`, `data/consignes.toml`).

- Les données : chaque consigne a ses mots et ses choix, et ce que suit une ville sans maître attentif en fait partie.
- Le geste : une consigne se donne une fois, se remplace, et se refuse avec sa raison.
- Le métier d'abord : des paysans du bourg y prêtent la main, à lui et à ceux dont il attend sa matière.
- La réserve : aucun chantier n'y touche, ni pour s'ouvrir ni pour payer sa journée.
- Les syndics : ils ne font que ce qu'on leur confie, par les gestes du maître et sur son grenier.
- Une ville prise oublie les consignes de son ancien maître.
"""
import copy
import json
import random
import tomllib

import pytest

import sim.constants as c
from sim import cite as C, consignes as K, engine, guerre, ia, metiers as T, quartiers as Q
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.flux import JourDeFlux
from sim.gestes_d_economie import CHAMPS as GESTES_D_ECONOMIE
from sim.gestes_d_empire import CHAMPS as GESTES_D_EMPIRE
from sim.gestes_d_etat import CHAMPS as GESTES_D_ETAT
from sim.gestes_de_la_cour import CHAMPS as GESTES_DE_LA_COUR
from sim.gestes_de_la_famille import CHAMPS as GESTES_DE_FAMILLE
from sim.intentions import TYPES_DE_DIPLOMATIE, DonnerUneConsigne, IntentionRefusee, recevoir_intention
from sim.model import lire_habitants_par_metier
from sim.world import World

CHAMBERY, SAVOIE, BISKRA = 10433, "grande-12", 10103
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


def _document():
    with open(K._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _consigne(consigne, valeur, **autres):
    return {"type": "donner_une_consigne", "maison": SAVOIE, "cell": CHAMBERY, "consigne": consigne, "valeur": valeur} | autres


def _donner(monde, consigne, valeur):
    """Par le geste du maître, appliqué comme au tick suivant."""
    recevoir_intention(monde, _consigne(consigne, valeur))
    engine._appliquer_intentions(monde)


def _octets(monde):
    return json.dumps(monde.to_dict(), sort_keys=True)


def _nus(monde):
    ville = C.lire_cite(monde, CHAMBERY)
    return [lot for lot in ville.lots if lot not in ville.maisons]


def _batir(lot, usage="logis"):
    return {"type": "batir_sur_un_lot", "maison": SAVOIE, "cell": CHAMBERY, "lot": lot, "usage": usage}


def _metiers_seuls(monde, jours):
    for _ in range(jours):
        T.avancer(monde)
        monde.ticks_ecoules += 1


def _bourg(monde):
    return monde.cells[CHAMBERY].lieux[0]


def _foyers(monde, usage):
    return {place: foyers for u, place, foyers, _kg in monde.metiers[CHAMBERY].ouverts if u == usage}


# --- Les données -------------------------------------------------------------

def test_les_donnees_des_consignes(depart):
    regles = K.charger_regles()
    assert K.lire(depart, CHAMBERY) == K.Consignes("", 0, ("ateliers", "maisons", "secours"))
    # Au premier jour, personne n'a rien dit : le monde ne porte aucune consigne.
    assert depart.consignes == {} and "consignes" not in depart.to_dict()
    assert all(regles.syndics[quoi]["nom"] and regles.syndics[quoi]["dit"] for quoi in K.CONFIES)


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("d_abord", "nom"), "", "des mots attendus"),
    (("d_abord", "foyers_de_renfort"), 0, "un nombre de foyers"),
    (("d_abord", "foyers_de_renfort"), True, "un nombre de foyers"),
    (("reserve", "jours"), [10, 30], "à partir de 0"),
    (("reserve", "jours"), [0, 30, 10], "croissants"),
    (("reserve", "jours"), [], "croissants"),
    (("syndics", "impots"), {"nom": "Impôts", "dit": "lèvent"}, "attendus"),
    (("syndics", "ateliers", "dit"), None, "des mots attendus"),
    (("livre", "gestes"), 0, "un nombre de lignes"),
    (("defaut", "d_abord"), "taverne", "métier inconnu"),
    (("defaut", "reserve"), 7, "réserve inconnue"),
    (("defaut", "syndics"), ["ateliers", "ateliers"], "une liste parmi"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    assert K.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(K.ConsignesInvalides, match=motif):
        K.lire_regles(document)
    del document["defaut"]
    with pytest.raises(K.ConsignesInvalides, match="table defaut absente"):
        K.lire_regles(document)


# --- Le geste ----------------------------------------------------------------

@pytest.mark.parametrize("intention, motif", [
    (_consigne("reserve", 30, maison="maison-inventee"), "maison inconnue"),
    (_consigne("reserve", 30, maison="seigneurie-6"), "pas sur vos terres"),
    (_consigne("reserve", 30, cell=BISKRA), "aucune ville dessinée"),
    (_consigne("reserve", 30, cell=True), "aucune ville dessinée"),
    (_consigne("impots", 30), "consigne inconnue"),
    (_consigne("reserve", 31), "réserve inconnue"), (_consigne("reserve", True), "réserve inconnue"), (_consigne("reserve", "30"), "réserve inconnue"),
    (_consigne("d_abord", "echoppe"), "métier inconnu"), (_consigne("d_abord", None), "métier inconnu"),
    (_consigne("syndics", "ateliers"), "une liste parmi"), (_consigne("syndics", ["impots"]), "une liste parmi"),
    (_consigne("syndics", ["secours", "secours"]), "une liste parmi"), (_consigne("syndics", [["secours"]]), "une liste parmi"),
    ({k: v for k, v in _consigne("reserve", 30).items() if k != "valeur"}, "champ manquant : valeur"),
])
def test_une_consigne_impossible_est_refusee_avec_sa_raison(monde, intention, motif):
    avant = _octets(monde)
    with pytest.raises(IntentionRefusee, match=motif):
        recevoir_intention(monde, intention)
    assert _octets(monde) == avant and monde.intentions_en_attente == []


def test_une_consigne_se_donne_une_fois_et_tient(monde):
    recevoir_intention(monde, _consigne("reserve", 30))
    recevoir_intention(monde, _consigne("syndics", ["secours", "ateliers"]))
    # Redonnée avant le tick, elle remplace celle qui attend, et les autres ne bougent pas.
    recevoir_intention(monde, _consigne("reserve", 60))
    assert [(i.consigne, i.valeur) for i in monde.intentions_en_attente] == [("reserve", 60), ("syndics", ("secours", "ateliers"))]
    servie = K.document_des_consignes(monde, CHAMBERY)
    assert (servie["reserve"]["valeur"], servie["reserve"]["demain"], servie["reserve"]["depuis"]) == (0, 60, None)
    assert servie["syndics"]["demain"] == ["secours", "ateliers"] and servie["d_abord"]["demain"] is None
    monde.ticks_ecoules = 5
    engine._appliquer_intentions(monde)
    assert K.lire(monde, CHAMBERY) == K.Consignes("", 60, ("ateliers", "secours"), (("reserve", 5), ("syndics", 5)))
    monde.ticks_ecoules = 9
    _donner(monde, "d_abord", "four")
    assert K.lire(monde, CHAMBERY) == K.Consignes("four", 60, ("ateliers", "secours"), (("d_abord", 9), ("reserve", 5), ("syndics", 5)))
    servie = K.document_des_consignes(monde, CHAMBERY)
    assert [servie[quoi]["valeur"] for quoi in K.CONSIGNES] == ["four", 60, ["ateliers", "secours"]]
    assert [servie[quoi]["demain"] for quoi in K.CONSIGNES] == [None] * 3 and servie["d_abord"]["depuis"] == 9
    # Chaque valeur servie est l'un des choix servis, et chaque choix se dépose.
    for quoi in K.CONSIGNES:
        choix = [ligne["valeur"] for ligne in servie[quoi]["choix"]]
        assert set(servie[quoi]["valeur"] if quoi == "syndics" else [servie[quoi]["valeur"]]) <= set(choix)
        for valeur in ([choix] if quoi == "syndics" else choix):
            assert isinstance(recevoir_intention(monde, _consigne(quoi, valeur)), DonnerUneConsigne)
    document = monde.to_dict()["consignes"][str(CHAMBERY)]
    assert json.loads(json.dumps(document)) == document and document["d_abord"] == "four"


# --- Le métier d'abord ---------------------------------------------------------

def test_le_metier_d_abord_prend_des_bras_aux_champs_et_fait_plus(monde):
    """Le pain manque faute de farine : servi d'abord, c'est le moulin qui reçoit des bras, et les fours qui rouvrent."""
    temoin = copy.deepcopy(monde)
    _donner(monde, "d_abord", "four")
    for m in (monde, temoin):
        _metiers_seuls(m, 40)
    fait = {m: (monde if m == "servi" else temoin).metiers[CHAMBERY] for m in ("servi", "temoin")}
    moulin = T.commun(C.lire_cite(monde, CHAMBERY).site, "moulin")["nom"]
    renfort = K.charger_regles().d_abord["foyers_de_renfort"]
    assert _foyers(monde, "moulin") == {moulin: _foyers(temoin, "moulin")[moulin] + renfort}
    farine = {quoi: next(kg for u, _p, _f, kg in etat.ouverts if u == "moulin") for quoi, etat in fait.items()}
    avant = _foyers(temoin, "moulin")[moulin]
    assert farine["servi"] / farine["temoin"] == pytest.approx((avant + renfort) / avant)
    assert len(_foyers(monde, "four")) > len(_foyers(temoin, "four"))
    parts = {m: T.couverture(T.charger_regles(), "pain", etat.en_service, [l.population for l in monde.cells[CHAMBERY].lieux], 0) for m, etat in fait.items()}
    assert parts["servi"] > 1.4 * parts["temoin"]
    # Ces bras quittent les champs ; personne n'apparaît, et les autres métiers gardent les leurs.
    gens = [lire_habitants_par_metier(m.cells[CHAMBERY]) for m in (monde, temoin)]
    assert sum(gens[0].values()) == sum(gens[1].values()) and gens[0][c.METIER_PAYSANS] < gens[1][c.METIER_PAYSANS]
    assert gens[0]["meuniers"] == gens[1]["meuniers"] + renfort * c.TAILLE_FOYER
    assert all(gens[0][metier] == gens[1][metier] for metier in ("forgerons", "tanneurs", "tisserands", "scieurs"))
    servis = T.document_des_metiers(monde, CHAMBERY)
    (atelier,) = [a for a in servis["ateliers"] if a["usage"] == "moulin"]
    assert (atelier["renfort"], atelier["foyers"], atelier["bras"]) == (renfort, avant + renfort, 2 * (avant + renfort))
    assert atelier["fait_kg"] == pytest.approx(atelier["plein_kg"]) and all(a["renfort"] == 0 for a in servis["ateliers"] if a["usage"] != "moulin")
    # La consigne levée, ils rentrent aux champs dès le lendemain.
    _donner(monde, "d_abord", "")
    _metiers_seuls(monde, 1)
    assert _foyers(monde, "moulin") == {moulin: avant}


def test_un_metier_qui_a_assez_de_bras_n_en_recoit_pas(monde):
    """Il ne manque à la halle que quelques planches : la scierie servie d'abord n'enlève personne de plus aux champs."""
    regles, etat = T.charger_regles(), monde.metiers[CHAMBERY]
    plein = T._garde_kg(regles, "planches", [l.population for l in monde.cells[CHAMBERY].lieux])
    monde.metiers = {CHAMBERY: T.replace(etat, halle={**etat.halle, "planches": plein - 50.0})}
    temoin = copy.deepcopy(monde)
    _donner(monde, "d_abord", "scierie")
    for m in (monde, temoin):
        T.avancer(m)
    assert len(_foyers(monde, "scierie")) == 1 and _foyers(monde, "scierie") == _foyers(temoin, "scierie")
    assert lire_habitants_par_metier(monde.cells[CHAMBERY]) == lire_habitants_par_metier(temoin.cells[CHAMBERY])
    # Vidée, la halle appelle tous ses scieurs, qui n'y suffisent pas : là, les champs prêtent la main.
    for m in (monde, temoin):
        m.metiers = {CHAMBERY: T.replace(m.metiers[CHAMBERY], halle={**m.metiers[CHAMBERY].halle, "planches": 0.0})}
        T.avancer(m)
    assert sum(_foyers(monde, "scierie").values()) > sum(_foyers(temoin, "scierie").values())


def test_le_metier_d_abord_passe_devant_quand_les_bras_manquent(monde):
    """Presque toute la ville porte des pierres : les derniers bras vont au métier que le maître veut."""
    cellule, restent = monde.cells[CHAMBERY], 4 * c.TAILLE_FOYER
    T.ecrire_habitants_par_metier(cellule, {c.METIER_OUVRIERS: _bourg(monde).population - restent,
                                            c.METIER_PAYSANS: cellule.population - _bourg(monde).population + restent})
    temoin = copy.deepcopy(monde)
    _donner(monde, "d_abord", "tissage")
    for m in (monde, temoin):
        T.avancer(m)
    gens, sans = (lire_habitants_par_metier(m.cells[CHAMBERY]) for m in (monde, temoin))
    assert 0 < gens["tisserands"] <= restent and "tisserands" not in sans
    assert sum(gens.values()) == sum(sans.values()) == cellule.population


# --- La réserve ----------------------------------------------------------------

def test_la_reserve_nourrit_le_bourg_tant_de_jours(monde):
    assert K.reserve_kg(monde, CHAMBERY) == 0 and K.reserve_kg(monde, BISKRA) == 0
    _donner(monde, "reserve", 30)
    ration = T.document_des_metiers(monde, CHAMBERY)["vivres"]["ration_kg"]
    assert K.reserve_kg(monde, CHAMBERY) == pytest.approx(30 * ration * _bourg(monde).population)
    assert K.document_des_consignes(monde, CHAMBERY)["reserve"]["kg"] == K.reserve_kg(monde, CHAMBERY)


def test_un_chantier_s_arrete_plutot_que_de_toucher_a_la_reserve(riche):
    grenier, lot = riche.greniers[SAVOIE], _nus(riche)[0]
    recevoir_intention(riche, _batir(lot))
    engine._appliquer_intentions(riche)
    _donner(riche, "reserve", 60)
    garde, salaire = K.reserve_kg(riche, CHAMBERY), C.salaire_journee_kg(riche, CHAMBERY)
    # De quoi payer quinze journées au-delà de la réserve : une journée de douze bras, une de trois, puis plus personne.
    grenier[NOURRITURE] = garde + 15 * salaire + 1
    bras = []
    for _ in range(4):
        C.avancer(riche)
        (chantier,) = riche.cites[CHAMBERY].chantiers
        bras.append((chantier.bras, chantier.arret))
    assert bras == [(12, None), (3, None), (0, "reserve"), (0, "reserve")]
    assert grenier[NOURRITURE] == pytest.approx(garde + 1) and grenier[NOURRITURE] >= garde
    # Le même grenier, sans consigne, le paie ; et un grenier vide n'est pas une réserve gardée.
    _donner(riche, "reserve", 0)
    C.avancer(riche)
    assert riche.cites[CHAMBERY].chantiers[0].bras == 12
    _donner(riche, "reserve", 60)
    grenier[NOURRITURE] = 0.0
    C.avancer(riche)
    assert riche.cites[CHAMBERY].chantiers[0].arret == "sans_grain"


def test_un_chantier_ne_s_ouvre_pas_sur_la_reserve(monde):
    lot = _nus(monde)[0]
    _donner(monde, "reserve", 90)
    avance, garde = C.devis(monde, SAVOIE, CHAMBERY, "maison", lot, "logis")["avance_kg"], K.reserve_kg(monde, CHAMBERY)
    monde.greniers[SAVOIE][NOURRITURE] = garde + avance - 1
    with pytest.raises(IntentionRefusee, match="grenier insuffisant : .* disponibles, la réserve de 90 jours mise à part"):
        recevoir_intention(monde, _batir(lot))
    assert C.devis(monde, SAVOIE, CHAMBERY, "maison", lot, "logis")["refus"].endswith("la réserve de 90 jours mise à part")
    monde.greniers[SAVOIE][NOURRITURE] += 1
    recevoir_intention(monde, _batir(lot))


# --- Les syndics ----------------------------------------------------------------

def _jour_des_syndics(monde):
    """Le jour du mois où l'IA de la Savoie décide de ses chantiers : celui de ses syndics."""
    return next(t for t in range(c.FENETRE_FLUX_TICKS, 3 * c.FENETRE_FLUX_TICKS) if ia._jour_de_la_part(SAVOIE, t))


def _au_jour(monde, tick):
    """Le monde à ce jour, trente jours de flux derrière lui : avant, l'IA ne décide pas de son mois."""
    monde.ticks_ecoules = tick
    monde.flux.jours = {t: JourDeFlux(t) for t in range(tick - c.FENETRE_FLUX_TICKS, tick)}


def _decider(monde, tick):
    _au_jour(monde, tick)
    return [p for p in ia.decider_intentions(monde, [], toutes_les_maisons_de_l_ia(monde)) if p["intention"].get("maison") == SAVOIE]


@pytest.fixture
def joue(riche):
    """La Savoie est au joueur, son grenier est plein, et l'on est au jour où ses syndics bâtissent."""
    recevoir_intention(riche, {"type": "choisir_depart", "maison": SAVOIE})
    engine._appliquer_intentions(riche)
    assert riche.maison_du_joueur == SAVOIE
    return riche


def test_les_syndics_ne_font_que_ce_qu_on_leur_confie(joue):
    jour = _jour_des_syndics(joue)
    faits = {}
    for confie in ([], ["ateliers"], ["maisons"], ["ouvrages"], list(K.CONFIES)):
        _donner(joue, "syndics", confie)
        faits[tuple(confie)] = [(p["intention"]["type"], p["raison"]["regle"], p["syndics"]) for p in _decider(joue, jour)]
    # Le grenier déborde : tout leur serait permis. Chacun ne fait que sa part, et sans rien de confié, rien.
    assert faits[()] == []
    assert faits["ateliers",] == [("batir_sur_un_lot", "atelier_du_bien_qui_manque", CHAMBERY)]
    assert faits["maisons",] == [("batir_sur_un_lot", "puits_ou_l_eau_est_loin", CHAMBERY)]
    assert faits["ouvrages",] == [("agrandir_la_ville", "forteresse_quand_le_grenier_deborde", CHAMBERY)]
    assert faits[K.CONFIES] == faits["ateliers",]  # le pain manque : c'est urgent, et un seul chantier à la fois
    # Quand personne n'a plus l'eau trop loin, ceux des maisons améliorent la plus pauvre.
    _donner(joue, "syndics", ["maisons"])
    sans_puits = joue.cites
    while (voulu := Q.puits_voulu(C.lire_cite(joue, CHAMBERY), 2185)) is not None:
        cite = joue.cites.get(CHAMBERY, C.Cite())
        joue.cites = {CHAMBERY: C.replace(cite, maisons=tuple(sorted((*cite.maisons, C.MaisonDeLot(voulu[0], C.PUITS, 1)), key=lambda m: m.lot)))}
    assert [(p["intention"]["type"], p["raison"]["regle"]) for p in _decider(joue, jour)] == [("ameliorer_une_maison", "la_plus_pauvre_maison_s_ameliore")]
    joue.cites = sans_puits
    # Un autre jour du mois, ils ne bâtissent pas ; et tant que le joueur n'a pas sa maison, ils n'existent pas.
    assert _decider(joue, jour + 1) == []
    joue.maison_du_joueur = None
    recevoir_intention(joue, {"type": "choisir_depart", "maison": SAVOIE})
    assert _decider(joue, jour) == []


def test_les_syndics_relevent_les_maisons_brulees_sans_attendre_leur_jour(joue):
    jour, ville = _jour_des_syndics(joue), C.lire_cite(joue, CHAMBERY)
    brules = sorted(lot for lot, m in ville.maisons.items() if m.usage == "logis")[:2]
    joue.cites = {CHAMBERY: C.bruler(ville, brules, jour)}
    for confie, faits in ((["ateliers", "ouvrages", "secours"], []), (["maisons"], [("maison_brulee_se_releve", brules[0], "logis", CHAMBERY)])):
        _donner(joue, "syndics", confie)
        assert [(p["raison"]["regle"], p["intention"]["lot"], p["intention"]["usage"], p["syndics"]) for p in _decider(joue, jour + 1)] == faits


def test_les_syndics_gardent_la_reserve_de_leur_maitre(joue):
    jour = _jour_des_syndics(joue)
    _donner(joue, "syndics", ["ateliers"])
    _donner(joue, "reserve", 180)
    grenier, garde = joue.greniers[SAVOIE], K.reserve_kg(joue, CHAMBERY)
    (proposition,) = _decider(joue, jour)
    cout = proposition["raison"]["cout_kg"]
    assert proposition["raison"]["reserve_voulue_kg"] == garde > ia._reserve_voulue(joue, ia._lieux_de_la_maison(joue, SAVOIE))["reserve_voulue_kg"]
    grenier[NOURRITURE] = garde + cout
    assert _decider(joue, jour) == []
    grenier[NOURRITURE] = garde + cout + 1
    assert _decider(joue, jour) == [proposition | {"raison": proposition["raison"] | {"grenier_nourriture_kg": garde + cout + 1}}]


def test_les_syndics_ouvrent_le_grenier_quand_la_ville_a_faim(joue):
    jour = _jour_des_syndics(joue) + 3  # la faim n'attend pas le jour des chantiers
    bourg = _bourg(joue)
    bourg.duree_faim_ticks, bourg.dette_alimentaire_kg = c.FAIM_AVANT_SECOURS_JOURS + 1, 40000.0
    _donner(joue, "syndics", ["ateliers", "maisons", "ouvrages"])
    assert _decider(joue, jour) == []
    _donner(joue, "syndics", ["secours"])
    (proposition,) = _decider(joue, jour)
    assert proposition["intention"] == {"type": "ouvrir_grenier", "maison": SAVOIE, "kg": 40000.0} and proposition["syndics"] == CHAMBERY


def test_les_syndics_batissent_par_le_geste_du_maitre(joue):
    """Même geste, même juge, même grenier : le monde est celui d'un maître qui l'aurait fait lui-même, et le journal le dit."""
    _au_jour(joue, _jour_des_syndics(joue))
    maitre, releve = copy.deepcopy(joue), []
    maisons = [m for m in toutes_les_maisons_de_l_ia(joue) if ia._cle_du_grenier(m) == SAVOIE]
    ia.jouer_ia(joue, releve, maisons)
    (geste,) = [g for g in releve if "syndics" in g]
    assert geste["syndics"] == CHAMBERY and geste["tick"] == joue.ticks_ecoules and "refus" not in geste
    # Les autres pays traitent, comptent, gouvernent, élèvent les leurs et briguent l'Empire le même jour : leurs gestes passent aussi
    # par le dépôt.
    des_pays = {*TYPES_DE_DIPLOMATIE, *GESTES_D_ECONOMIE, *GESTES_D_ETAT, *GESTES_D_EMPIRE, *GESTES_DE_FAMILLE, *GESTES_DE_LA_COUR}
    assert all(g["intention"]["type"] in des_pays and g["intention"]["maison"] != SAVOIE for g in releve if g is not geste)
    for depose in releve:
        recevoir_intention(maitre, dict(depose["intention"]))
    for monde in (joue, maitre):
        engine._appliquer_intentions(monde)
        C.avancer(monde)
    assert _octets(joue) == _octets(maitre) and joue.cites[CHAMBERY].chantiers[0].maison == SAVOIE
    # Ils travaillent pour le joueur : sa maison ne compte pas parmi celles que l'IA joue.
    assert ia.maisons_actives_30j(joue.ticks_ecoules + 1, [geste]) == 0
    assert ia.maisons_actives_30j(joue.ticks_ecoules + 1, [{k: v for k, v in geste.items() if k != "syndics"}]) == 1


# --- L'IA et la prise ------------------------------------------------------------

def test_l_ia_donne_sa_consigne_par_le_meme_geste(riche):
    jour = _jour_des_syndics(riche)
    consignes = [p for p in _decider(riche, jour) if p["intention"]["type"] == "donner_une_consigne"]
    assert [p["intention"] for p in consignes] == [_consigne("d_abord", "four")] and consignes[0]["raison"] == {
        "regle": "metier_du_bien_qui_manque", "avant": ""}
    recevoir_intention(riche, dict(consignes[0]["intention"]))
    engine._appliquer_intentions(riche)
    # Donnée, elle tient : l'IA ne la redit pas chaque mois.
    assert not [p for p in _decider(riche, jour) if p["intention"]["type"] == "donner_une_consigne"]


def test_des_bras_ne_servent_a_rien_sans_matiere(monde):
    """Le métier à servir est celui à qui des bras suffisent : ni un métier sans matière, ni une ville pourvue."""
    assert T.metier_a_servir(monde, CHAMBERY) == "four" and T.metier_a_servir(monde, BISKRA) == ""
    etat, regles = monde.metiers[CHAMBERY], T.charger_regles()
    monde.metiers = {CHAMBERY: T.replace(etat, arrets={**etat.arrets, "moulin": (T.HORS_LES_MURS, None)})}
    assert T.metier_a_servir(monde, CHAMBERY) == "tannerie"
    monde.metiers = {CHAMBERY: T.replace(etat, arrets={**etat.arrets, "four": (T.SANS_MATIERE, "fagots")})}
    assert T.metier_a_servir(monde, CHAMBERY) == "tannerie"
    populations = [l.population for l in monde.cells[CHAMBERY].lieux]
    pleins = {b: tuple(regles.biens[b]["par_habitant_kg"] * n for n in populations) for b in etat.en_service}
    monde.metiers = {CHAMBERY: T.replace(etat, en_service=pleins)}
    assert T.metier_a_servir(monde, CHAMBERY) == ""


def test_une_ville_prise_oublie_les_consignes_de_son_ancien_maitre(monde):
    for consigne, valeur in (("d_abord", "forge"), ("reserve", 180), ("syndics", [])):
        _donner(monde, consigne, valeur)
    assert K.lire(monde, CHAMBERY).reserve == 180
    guerre.tomber(monde, guerre.Armee(0, "grande-1", CHAMBERY, 0, ((BISKRA, 0, 500),), 1e6, 0, siege=CHAMBERY))
    assert _bourg(monde).maitre == "grande-1" and monde.consignes == {}
    assert K.lire(monde, CHAMBERY) == K.Consignes("", 0, ("ateliers", "maisons", "secours")) and K.reserve_kg(monde, CHAMBERY) == 0
    with pytest.raises(IntentionRefusee, match="pas sur vos terres"):
        recevoir_intention(monde, _consigne("reserve", 30))


def test_memes_consignes_meme_monde_par_le_vrai_tick(riche):
    mondes = [riche, copy.deepcopy(riche)]
    for monde in mondes:
        rng, maisons = random.Random(0), toutes_les_maisons_de_l_ia(monde)
        for intention in (_consigne("d_abord", "four"), _consigne("reserve", 30), _batir(_nus(monde)[0])):
            recevoir_intention(monde, intention)
        for tick in range(8):
            ia.jouer_ia(monde, [], maisons)
            engine.tick(monde, rng, numero_tick=tick)
    assert _octets(mondes[0]) == _octets(mondes[1]) and mondes[0].consignes[CHAMBERY].d_abord == "four"
    assert sum(_foyers(mondes[0], "moulin").values()) == 3 and [m.usage for m in mondes[0].cites[CHAMBERY].maisons] == ["logis"]
