"""La paix (`sim/paix.py`, `data/paix.toml`) : les données, les trois gestes, la signature et la fin des guerres.

- Les termes : une terre change de main (maîtres, routes, bâtiments, et la ville avec son bourg seul), la
  rançon voyage en convoi du grenier au grenier sans qu'un kilo se crée, l'hommage lie sans ôter le pays,
  la trêve se pose et les sièges se lèvent.
- Les fins sans traité : la conquête le jour d'une chute, l'épuisement au jour dit.
- La pesée : chaque raison contre une lecture du monde faite ici.
- L'IA : elle répond et propose par les gestes du joueur, jamais à sa place, ses termes contre une
  énumération faite ici ; la paix mûre, les armées qui rentrent, et la preuve qu'une guerre finit seule.
- Le service : le joueur traite pour sa maison, `/guerres` et `/guerres/paix`.

La guerre de 1400 entre le Portugal et la Castille sert de terrain : deux maisons sans suzerain, des terres
à plusieurs seigneurs.
"""
import copy
import json
import math
import random
import tomllib
import zlib
from dataclasses import replace
from types import SimpleNamespace

import pytest

import sim.constants as c
from sim import batiments as B, engine, guerre as G, ia, paix as P, paix_ia, prelevement, raisons as R
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.intentions import IntentionRefusee, grain_libre, recevoir_intention
from sim.model import ecrire_maitre
from sim.tests.test_guerre import (
    POMERANIE, _borne_lue, _guerre_proposee, _illisible, _jour_de_paix, _maison_ia, _prete, _refus, _types,
)
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE
PORTUGAL = "grande-4"
CASTILLE = "grande-5"
MILAN = "grande-10"
# Les deux maisons de la guerre de Sardaigne : la plus courte route d'un siège à l'autre.
ARAGON = "grande-16"
ARBOREE = "grande-15"
FLORENCE = "institution-15"
BAR = "seigneurie-1"
MOREE = "seigneurie-3"
VENISE = "institution-13"
LORRAINE = "grande-45"
# Des terres de la Castille : son bourg et plusieurs seigneurs ; un bourg d'un autre pays ; la place assiégée.
TERRE = 10210
SANS_BOURG = 10209
PLACE = 10216
# Des terres du Portugal dont il tient le bourg.
PORTUGAISE = 10225


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


def _part(terres=(), grain=0, hommage=False):
    return {"terres": list(terres), "grain_kg": grain, "hommage": hommage}


def _termes(donne=None, recoit=None, annees=5):
    return {"donne": donne or _part(), "recoit": recoit or _part(), "treve_annees": annees}


def _lus(**champs):
    return P.lire_termes(_termes(**champs))[1]


def _proposition(termes=None, de=PORTUGAL, a=CASTILLE):
    return {"type": "proposer_paix", "maison": de, "cible": a, "termes": _termes() if termes is None else termes}


def _accepter(identifiant=0, maison=CASTILLE):
    return {"type": "accepter_paix", "maison": maison, "proposition": identifiant}


def _refuser(identifiant=0, maison=CASTILLE):
    return {"type": "refuser_paix", "maison": maison, "proposition": identifiant}


def _jouer(monde, *intentions):
    for intention in intentions:
        recevoir_intention(monde, intention)
    engine._appliquer_intentions(monde)


def _proposee(depart, termes=None, de=PORTUGAL, a=CASTILLE, greniers=None):
    """Une copie du monde de départ où la proposition est entrée."""
    monde = copy.deepcopy(depart)
    for maison, kg in (greniers or {}).items():
        monde.greniers[maison][NOURRITURE] = kg
    _jouer(monde, _proposition(termes, de, a))
    assert [(p.de, p.a, p.etat) for p in monde.propositions] == [(de, a, "en_attente")]
    return monde


def _guerres(monde):
    return {(g.agresseur, g.defenseur) for g in monde.guerres}


def _pays(monde, maitre):
    return None if maitre is None else R.tete_du_pays(R.index_des_maisons(monde), maitre)


def _habitants(monde, pays, cellules=None):
    return sum(lieu.population for cid, cellule in monde.cells.items() if cellules is None or cid in cellules
               for lieu in cellule.lieux if _pays(monde, lieu.maitre) == pays)


def _assiegeant(monde, cid, maison=PORTUGAL, siege=True):
    """Une armée de la maison au bourg de `cid`, qui l'assiège avec ou sans compte."""
    origine = next(m for m in monde.maisons if m.id == maison).cell_id
    monde.armees = [G.Armee(0, maison, cid, 0, ((origine, 0, 500),), 100000.0, 0, siege=cid if siege else None)]
    monde.armees_levees = 1
    if siege:
        bourg = monde.cells[cid].lieux[0]
        monde.sieges = {cid: G.Siege(cid, maison, bourg.maitre, monde.ticks_ecoules, bourg.population)}


# --- Les données -----------------------------------------------------------------

def test_les_regles_viennent_des_donnees():
    with open(P._CHEMIN, "rb") as fichier:
        brut = tomllib.load(fichier)
    regles = P.charger_regles()
    assert (regles.treve_annees_minimum, regles.treve_annees_maximum, regles.proposition_jours) == tuple(
        brut["traite"].values())
    assert (regles.epuisement_jours_sans_avancer, regles.epuisement_treve_annees) == tuple(brut["epuisement"].values())
    assert {nom: getattr(regles, nom) for nom in brut["poids"]} == brut["poids"]
    assert {nom: getattr(regles, f"ia_{nom}") for nom in brut["ia"]} == brut["ia"] | {
        "parts_du_grenier": tuple(brut["ia"]["parts_du_grenier"])}
    assert regles.noms == brut["noms"]


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("traite", "treve_annees_minimum"), 0, "entier au moins égal à 1"),
    (("traite", "treve_annees_minimum"), 21, "au plus traite.treve_annees_maximum"),
    (("traite", "treve_annees_maximum"), 2.5, "entier au moins égal à 1"),
    (("traite", "proposition_jours"), True, "entier au moins égal à 1"),
    (("epuisement", "jours_sans_avancer"), 0, "entier au moins égal à 1"),
    (("epuisement", "treve_annees"), 0, "entier au moins égal à 1"),
    (("poids", "guerre_en_cours"), 30, "guerre_en_cours"),
    (("poids", "place_prise"), -1, "poids.place_prise"),
    (("poids", "grain"), math.inf, "nombre fini"),
    (("poids", "hommage"), True, "nombre fini"),
    (("poids", "places_maximum"), 0, "entier au moins égal à 1"),
    (("poids", "bataille_perdue"), -1, "poids.bataille_perdue"),
    (("poids", "bataille_gagnee"), -1, "poids.bataille_gagnee"),
    (("poids", "batailles_maximum"), 0, "entier au moins égal à 1"),
    (("poids", "gloire"), 3, "champs"),
    (("butin", "kg"), 3, "section inconnue"),
    (("ia", "treve_annees"), 0, "entier au moins égal à 1"),
    (("ia", "treve_annees"), 21, "ia.treve_annees : entre"),
    (("ia", "jours_entre_propositions"), 2.5, "entier au moins égal à 1"),
    (("ia", "parts_du_grenier"), [], "liste de parts"),
    (("ia", "parts_du_grenier"), 0.5, "liste de parts"),
    (("ia", "parts_du_grenier"), [1.5], "nombre dans"),
    (("ia", "parts_du_grenier"), [0.5, 0], "nombre dans"),
    (("ia", "parts_du_grenier"), [0.1, 0.5], "parts décroissantes"),
    (("ia", "hommage_rapport_des_hommes"), 0.5, "nombre dans"),
    (("noms", "hommes"), " ", "noms.hommes : un nom attendu"),
    (("noms", "gloire"), "Gloire", "champs"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    with open(P._CHEMIN, "rb") as fichier:
        document = tomllib.load(fichier)
    P.lire_regles(document)
    document.setdefault(chemin[0], {})[chemin[1]] = valeur
    with pytest.raises(R.GuerreInvalide, match=motif):
        P.lire_regles(document)


# --- Les refus ---------------------------------------------------------------------

def test_les_refus_de_proposer_dans_l_ordre_et_lisibles(depart):
    monde = copy.deepcopy(depart)
    par_id = R.index_des_maisons(monde)
    seigneur = next(l.maitre for l in monde.cells[TERRE].lieux if l.maitre != CASTILLE)
    assert _pays(monde, seigneur) == CASTILLE
    capitale, leur_capitale = par_id[PORTUGAL].cell_id, par_id[CASTILLE].cell_id
    assert _refus(monde, _proposition()) is None
    for intention, motif in [
            (_proposition(de="maison-inventee"), "maison inconnue"),
            (_proposition(a="maison-inventee"), "cible inconnue"),
            (_proposition(a="maison-inventee") | {"cible": 3}, "cible inconnue")]:
        assert motif in _refus(monde, intention)
    assert _refus(monde, _proposition(_termes(donne=_part([1.5])))).startswith("termes invalides : donne.terres")
    for termes in ({}, _termes() | {"solde": 1}, _termes(donne={"terres": []}), _termes(donne=_part(grain=-1)),
                   _termes(recoit=_part(grain=math.nan)), _termes(recoit=_part(grain=10 ** 400)),
                   _termes(donne=_part(hommage=1)), _termes(annees=2.5)):
        assert _refus(monde, _proposition(termes)).startswith("termes invalides")
    cas = [
        (_proposition(de=seigneur), "un seigneur ne traite pas sans son suzerain"),
        (_proposition(a=MILAN), "aucune guerre ne vous oppose directement à cette maison"),
        (_proposition(a=seigneur), "aucune guerre ne vous oppose directement à cette maison"),
        (_proposition(_termes(donne=_part([TERRE]))), "vous ne tenez rien sur une des terres à céder"),
        (_proposition(_termes(recoit=_part([10231]))), "cette maison ne tient rien sur une des terres demandées"),
        (_proposition(_termes(recoit=_part([-1]))), "cette maison ne tient rien sur une des terres demandées"),
        (_proposition(_termes(donne=_part([capitale]))), "la terre de votre capitale ne se cède pas"),
        (_proposition(_termes(recoit=_part([leur_capitale]))),
         "la terre de la capitale de cette maison ne se cède pas"),
        (_proposition(_termes(recoit=_part([TERRE, TERRE]))), "une terre est nommée deux fois"),
        (_proposition(_termes(donne=_part(grain=1), recoit=_part(grain=1))), "le grain ne va que dans un sens"),
        (_proposition(_termes(donne=_part(grain=1000.5))),
         f"grenier insuffisant : {G.ecrire_nombre(1000.5)} kg de grain à verser, 0 kg disponibles"),
        (_proposition(_termes(recoit=_part(grain=5))),
         "cette maison n'a pas tant de grain : 5 kg à verser, 0 kg à son grenier"),
        (_proposition(_termes(donne=_part(hommage=True), recoit=_part(hommage=True))),
         "l'hommage ne se prête que dans un sens"),
        (_proposition(_termes(annees=0)), "une trêve de traité dure au moins 1 an et au plus 20 ans"),
        (_proposition(_termes(annees=21)), "une trêve de traité dure au moins 1 an et au plus 20 ans"),
    ]
    refus = [_refus(monde, intention) for intention, _motif in cas]
    assert refus == [motif for _intention, motif in cas]
    # La même terre des deux côtés : les deux pays y tiennent des lieux.
    partagee = 10223
    refus.append(_refus(monde, _proposition(_termes(_part([partagee]), _part([partagee])))))
    assert refus[-1] == "une terre est nommée deux fois"
    # Qui a déjà un suzerain ne prête pas hommage ; qui dépend déjà de vous n'en reçoit pas le vôtre.
    bar = copy.deepcopy(depart)
    bar.guerres = [G.Guerre(0, BAR, LORRAINE, 0)]
    refus.append(_refus(bar, _proposition(_termes(donne=_part(hommage=True)), BAR, LORRAINE)))
    assert refus[-1] == "vous avez déjà un suzerain : vous ne prêtez pas un second hommage"
    refus.append(_refus(bar, _proposition(_termes(recoit=_part(hommage=True)), LORRAINE, BAR)))
    assert refus[-1] == "cette maison a déjà un suzerain : elle ne prête pas un second hommage"
    lie = copy.deepcopy(depart)
    lie.liens_des_maisons = {**lie.liens_des_maisons, CASTILLE: R.Lien(PORTUGAL)}
    refus.append(_refus(lie, _proposition(_termes(donne=_part(hommage=True)))))
    assert refus[-1] == "cette maison dépend déjà de vous : vous ne lui prêtez pas hommage"
    refus.append(_refus(lie, _proposition(_termes(recoit=_part(hommage=True)), CASTILLE, PORTUGAL)))
    assert refus[-1] == "vous dépendez déjà de cette maison : elle ne vous prête pas hommage"
    # Une maison sans siège sur la carte ne reçoit ni terre ni grain.
    sans_siege = copy.deepcopy(depart)
    sans_siege.maisons = tuple(replace(m, cell_id=None) if m.id == CASTILLE else m for m in sans_siege.maisons)
    sans_siege.greniers[PORTUGAL][NOURRITURE] = 100.0
    refus.append(_refus(sans_siege, _proposition(_termes(donne=_part([PORTUGAISE])))))
    assert refus[-1] == "aucune terre ne passe à une maison sans siège sur la carte"
    refus.append(_refus(sans_siege, _proposition(_termes(donne=_part(grain=1)))))
    assert refus[-1] == "une rançon ne va que d'un siège sur la carte à un autre"
    # Contre-épreuves : avec un siège, les deux mêmes propositions passent.
    avec = copy.deepcopy(depart)
    avec.greniers[PORTUGAL][NOURRITURE] = 100.0
    assert _refus(avec, _proposition(_termes(donne=_part([PORTUGAISE])))) is None
    assert _refus(avec, _proposition(_termes(donne=_part(grain=1)))) is None
    # Le grain déjà engagé ne se verse pas deux fois.
    recevoir_intention(avec, {"type": "ouvrir_grenier", "maison": PORTUGAL, "kg": 80})
    refus.append(_refus(avec, _proposition(_termes(donne=_part(grain=30)))))
    assert refus[-1] == "grenier insuffisant : 30 kg de grain à verser, 20 kg disponibles"
    # Une seule proposition par jour et par guerre, d'un côté comme de l'autre.
    recevoir_intention(monde, _proposition())
    for intention in (_proposition(), _proposition(de=CASTILLE, a=PORTUGAL)):
        refus.append(_refus(monde, intention))
        assert refus[-1] == "une proposition de paix est déjà envoyée aujourd'hui pour cette guerre"
    identifiants = (PORTUGAL, CASTILLE, MILAN, BAR, LORRAINE, seigneur, str(TERRE), str(capitale))
    assert [(r, _illisible(r, *identifiants)) for r in refus if _illisible(r, *identifiants)] == []
    assert monde.propositions == [] and len(monde.intentions_en_attente) == 1


def test_les_refus_des_reponses(depart):
    monde = _proposee(depart)
    assert _refus(monde, _accepter()) is None and _refus(monde, _refuser()) is None
    refus = []
    for geste in (_accepter, _refuser):
        for intention, motif in [
                (geste(7), "cette proposition n'existe plus"),
                (geste(maison=PORTUGAL), "cette proposition ne vous est pas adressée"),
                (geste(maison="maison-inventee"), "cette proposition ne vous est pas adressée")]:
            refus.append(_refus(monde, intention))
            assert refus[-1] == motif
        assert _refus(monde, geste(True)).startswith("proposition invalide")
    recevoir_intention(monde, _refuser())
    for intention in (_accepter(), _refuser()):
        refus.append(_refus(monde, intention))
        assert refus[-1] == "une réponse à cette proposition est déjà envoyée aujourd'hui"
    engine._appliquer_intentions(monde)
    for intention in (_accepter(), _refuser()):
        refus.append(_refus(monde, intention))
        assert refus[-1] == "cette proposition n'attend plus de réponse"
    assert not [r for r in refus if _illisible(r, PORTUGAL, CASTILLE)]
    with pytest.raises(IntentionRefusee, match="champ manquant : proposition"):
        recevoir_intention(monde, {"type": "accepter_paix", "maison": CASTILLE})


def test_des_termes_qui_ne_tiennent_plus_n_ecrivent_rien(depart):
    monde = _proposee(depart, _termes(donne=_part(grain=500)), greniers={PORTUGAL: 500.0})
    monde.greniers[PORTUGAL][NOURRITURE] = 400.0
    assert _refus(monde, _accepter()) == "cette maison n'a pas tant de grain : 500 kg à verser, 400 kg à son grenier"
    # Refuser reste possible.
    assert _refus(monde, _refuser()) is None
    monde.greniers[PORTUGAL][NOURRITURE] = 500.0
    recevoir_intention(monde, _accepter())
    monde.greniers[PORTUGAL][NOURRITURE] = 400.0
    avant = monde.to_dict()
    engine._appliquer_intentions(monde)
    assert monde.to_dict() == avant and monde.propositions[0].etat == "en_attente"
    # Contre-épreuve : le grain revenu, la paix se signe.
    monde.greniers[PORTUGAL][NOURRITURE] = 500.0
    _jouer(monde, _accepter())
    assert (PORTUGAL, CASTILLE) not in _guerres(monde)


def test_la_rancon_acceptee_engage_le_grain_du_payeur(depart):
    for donne, recoit, payeur in ((_part(grain=600), _part(), PORTUGAL), (_part(), _part(grain=600), CASTILLE)):
        monde = _proposee(depart, _termes(donne, recoit), greniers={PORTUGAL: 1000.0, CASTILLE: 1000.0})
        recevoir_intention(monde, _accepter())
        assert grain_libre(monde, payeur) == 400.0
        assert _refus(monde, {"type": "ouvrir_grenier", "maison": payeur, "kg": 500}).startswith("grenier insuffisant")
        autre = CASTILLE if payeur == PORTUGAL else PORTUGAL
        assert grain_libre(monde, autre) == 1000.0


def test_une_proposition_dont_la_guerre_a_fini_n_entre_pas(depart):
    monde = copy.deepcopy(depart)
    recevoir_intention(monde, _proposition())
    monde.guerres = [g for g in monde.guerres if g.agresseur != PORTUGAL]
    engine._appliquer_intentions(monde)
    assert monde.propositions == [] and monde.propositions_deposees == 0


# --- La signature -------------------------------------------------------------------

def _batiment(identifiant, cid, maison):
    return B.BatimentDeProvince(identifiant, "caserne", cid, maison, 1, 1, False, 0, 0)


def test_la_paix_signee_cede_les_terres_finit_la_guerre_pose_la_treve_et_leve_le_siege(depart, monkeypatch):
    villes, oublis = [], []
    monkeypatch.setattr("sim.cite.changer_de_maitre", lambda monde, cid, de, vers: villes.append((cid, de, vers)))
    monkeypatch.setattr("sim.consignes.oublier", lambda monde, cid: oublis.append(cid))
    monde = _proposee(depart, _termes(recoit=_part([TERRE, SANS_BOURG])))
    cedes = {cid: [l.rang for l in monde.cells[cid].lieux if _pays(monde, l.maitre) == CASTILLE]
             for cid in (TERRE, SANS_BOURG)}
    maitres = {cid: sorted({monde.cells[cid].lieux[r].maitre for r in rangs}) for cid, rangs in cedes.items()}
    bourg = monde.cells[TERRE].lieux[0].maitre
    autre_bourg = monde.cells[SANS_BOURG].lieux[0].maitre
    assert len(maitres[TERRE]) > 1 and bourg in maitres[TERRE]
    assert autre_bourg not in maitres[SANS_BOURG] and cedes[SANS_BOURG]
    monde.batiments_de_province = [_batiment(0, TERRE, bourg), _batiment(1, SANS_BOURG, maitres[SANS_BOURG][0]),
                                   _batiment(2, SANS_BOURG, autre_bourg)]
    _assiegeant(monde, PLACE)
    temoin = copy.deepcopy(monde)
    intacts = {(cid, l.rang): l.maitre for cid in cedes for l in monde.cells[cid].lieux if l.rang not in cedes[cid]}
    prises = list(monde.prises)

    _jouer(monde, _accepter())
    for cid, rangs in cedes.items():
        for rang in rangs:
            assert monde.cells[cid].lieux[rang].maitre == PORTUGAL
            route = monde.routes_des_lieux[cid, rang]
            assert (route.maitre, route.siege[0]) == (PORTUGAL, 10231)
    assert intacts and all(monde.cells[cid].lieux[rang].maitre == m for (cid, rang), m in intacts.items())
    assert [b.maison for b in monde.batiments_de_province] == [PORTUGAL, PORTUGAL, autre_bourg]
    # La ville et ses consignes suivent le bourg, et lui seul.
    assert villes == [(TERRE, bourg, PORTUGAL)] and oublis == [TERRE]
    assert monde.prises == prises and monde.propositions == []
    assert (PORTUGAL, CASTILLE) not in _guerres(monde) and len(monde.guerres) == len(depart.guerres) - 1

    treve = monde.treves[-1]
    assert (treve.identifiant, treve.a, treve.b, treve.fin, treve.raison.regle, treve.raison.depuis) == (
        len(depart.treves), PORTUGAL, CASTILLE, 5 * c.CALENDAR_DAYS_PER_YEAR, "traite_de_paix", c.ANNEE_INITIALE)
    assert not _illisible(treve.raison.texte)
    (paix,) = monde.paix
    assert (paix["tick"], paix["issue"], paix["treve"]) == (0, "traite", treve.en_document())
    assert paix["guerre"] == next(g for g in depart.guerres if g.agresseur == PORTUGAL).en_document()
    assert paix["terres"] == [{"cell_id": cid, "rangs": cedes[cid], "de": CASTILLE, "a": PORTUGAL}
                              for cid in sorted(cedes)]
    assert paix["proposition"]["etat"] == "acceptee" and paix["proposition"]["reponse"]["tick"] == 0
    assert monde.to_dict()["paix"] == monde.paix and monde.to_dict()["propositions_deposees"] == 1
    for maison, cible in ((PORTUGAL, CASTILLE), (CASTILLE, PORTUGAL)):
        refus = _refus(monde, {"type": "declarer_guerre", "maison": maison, "cible": cible})
        assert refus == f"une trêve vous lie à cette maison jusqu'au 1er janvier {c.ANNEE_INITIALE + 5}"

    # Le siège se lève au maillon de la guerre ; sans la paix, il tient.
    for m in (monde, temoin):
        engine.tick(m, random.Random(0), m.ticks_ecoules)
    assert temoin.armees[0].siege == PLACE and PLACE in temoin.sieges
    assert monde.armees[0].siege is None and monde.sieges == {}


def test_le_siege_ordonne_apres_la_paix_du_jour_ne_se_pose_pas(depart):
    monde = _proposee(depart)
    _assiegeant(monde, PLACE, siege=False)
    temoin = copy.deepcopy(monde)
    habitants = monde.cells[PLACE].lieux[0].population
    ordre = {"type": "assieger", "maison": PORTUGAL, "armee": 0}
    _jouer(monde, _accepter(), ordre)
    assert monde.sieges == {} and monde.armees[0].siege is None
    assert monde.cells[PLACE].lieux[0].population == habitants
    _jouer(temoin, ordre)
    assert PLACE in temoin.sieges and temoin.cells[PLACE].lieux[0].population < habitants


@pytest.mark.parametrize("payeur, beneficiaire", [(ARAGON, ARBOREE), (ARBOREE, ARAGON)])
def test_la_rancon_voyage_du_grenier_au_grenier_sans_creer_un_kilo(depart, monkeypatch, payeur, beneficiaire):
    from sim.convois import _plus_court
    monkeypatch.setattr(c, "PERTE_GRENIER_PAR_AN", 0)
    kg = 90000.0
    part = "donne" if payeur == ARAGON else "recoit"
    monde = _proposee(depart, _termes(**{part: _part(grain=kg)}), ARAGON, ARBOREE, {payeur: 2 * kg})
    temoin = _proposee(depart, None, ARAGON, ARBOREE, {payeur: 2 * kg})
    par_id = R.index_des_maisons(monde)
    km = _plus_court(monde, par_id[payeur].cell_id)[par_id[beneficiaire].cell_id]
    jours = math.ceil(km / c.VITESSE_CONVOI_KM_PAR_JOUR)
    assert jours > 1
    indice = monde.routes_des_lieux.noms.index(payeur)

    def en_route(m):
        charges = dict.fromkeys(m.routes_des_lieux.noms, 0.0)
        for nom, _arrivee, charge in prelevement.charges_en_route(m):
            charges[nom] += charge
        return charges

    def grenier(m, maison):
        return m.greniers[maison].get(NOURRITURE, 0.0)

    for m in (monde, temoin):
        recevoir_intention(m, _accepter(maison=ARBOREE))
    rendus = []
    for jour in range(jours):
        for m in (monde, temoin):
            avant = math.fsum(en_route(m).values()), m.mange_convois_kg
            tick = m.ticks_ecoules
            engine.tick(m, random.Random(0), tick)
            releve = m.flux.jours[tick]
            # Rien ne part en route sans avoir été prélevé ou sorti d'un grenier.
            assert sum(releve.preleve) + sum(releve.rendu) == pytest.approx(
                math.fsum(en_route(m).values()) - avant[0] + sum(releve.recu) + m.mange_convois_kg - avant[1],
                rel=1e-9)
            assert list(m.flux.en_route) == pytest.approx(list(en_route(m).values()), rel=1e-9)
        rendus.append(monde.flux.jours[jour].rendu[indice] - temoin.flux.jours[jour].rendu[indice])
        reste = kg * (1 - c.PERTE_CONVOI_PAR_JOUR) ** (jour + 1)
        arrive = reste if jour == jours - 1 else 0.0
        assert grenier(monde, payeur) - grenier(temoin, payeur) == pytest.approx(-kg)
        assert grenier(monde, beneficiaire) - grenier(temoin, beneficiaire) == pytest.approx(arrive, abs=1e-3)
        assert en_route(monde)[beneficiaire] - en_route(temoin)[beneficiaire] == pytest.approx(reste - arrive, abs=1e-3)
        assert monde.mange_convois_kg - temoin.mange_convois_kg == pytest.approx(kg - reste, abs=1e-3)
    # Le rendu du payeur la compte, le seul jour où elle part.
    assert rendus == [kg] + [0] * (jours - 1)


def test_l_hommage_lie_sans_oter_le_pays(depart):
    from sim.carte_servie import terres_pays_et_lieux
    from sim.noms import noms_depuis_monde
    from sim.pays_servis import sources_des_pays
    noms = SimpleNamespace(noms=noms_depuis_monde(depart))
    sources = sources_des_pays(depart)

    def terres(monde):
        document, des_lieux = terres_pays_et_lieux(monde, noms, sources)
        return {p["id"]: p["suzerain"] for p in document["pays"]}, des_lieux

    monde = _proposee(depart, _termes(recoit=_part(hommage=True)))
    monde.liens_des_maisons = {**monde.liens_des_maisons, CASTILLE: R.Lien(None, ("Hanse",))}
    monde.guerres = [*monde.guerres, G.Guerre(9, PORTUGAL, MILAN, 0)]
    assert not G.en_guerre(monde, CASTILLE, MILAN)
    suzerains, des_lieux = terres(monde)
    pays_du_portugal = des_lieux[10231, 0]
    pays_de_castille = des_lieux[10204, 0]
    assert suzerains[pays_de_castille] is None
    _jouer(monde, _accepter())
    assert monde.hommages == [{"vassal": CASTILLE, "suzerain": PORTUGAL, "tick": 0}] == monde.to_dict()["hommages"]
    assert monde.liens_des_maisons[CASTILLE] == R.Lien(PORTUGAL, ("Hanse",))
    par_id = R.index_des_maisons(monde)
    assert par_id[CASTILLE].suzerain is None and R.tete_du_pays(par_id, CASTILLE) == CASTILLE
    assert R.chaine(monde, par_id, CASTILLE) == [CASTILLE, PORTUGAL]
    assert R.verifier_paix_interieure(monde, CASTILLE, PORTUGAL).startswith("cette maison est votre suzerain")
    assert R.verifier_paix_interieure(monde, PORTUGAL, CASTILLE).startswith("cette maison est votre vassale")
    assert G.en_guerre(monde, CASTILLE, MILAN)
    apres, des_lieux_apres = terres(monde)
    assert des_lieux_apres == des_lieux and apres[pays_de_castille] == pays_du_portugal


def test_la_savoie_obtient_l_hommage_de_saluces_que_la_france_tient(depart):
    """Un suzerain de la table se quitte par traité pour le pays qui réclame l'hommage, et pour lui seul."""
    savoie, saluces, france, milan = "grande-12", "grande-72", "grande-3", "grande-10"
    hommage = _proposition(_termes(recoit=_part(hommage=True)), savoie, saluces)
    refus = "cette maison a déjà un suzerain : elle ne prête pas un second hommage"
    monde = copy.deepcopy(depart)
    par_id = R.index_des_maisons(monde)
    assert R.chaine(monde, par_id, saluces) == [saluces, france]
    monde.guerres = [*monde.guerres, G.Guerre(9, savoie, saluces, 0), G.Guerre(10, milan, saluces, 0)]
    # Sans la revendication, ou pour un autre preneur, le suzerain reste.
    muet = copy.copy(monde)
    muet.revendications = tuple(r for r in monde.revendications if r.cible != saluces)
    assert _refus(muet, hommage) == refus
    assert _refus(monde, _proposition(_termes(recoit=_part(hommage=True)), milan, saluces)) == refus
    _jouer(monde, hommage)
    _jouer(monde, _accepter(monde.propositions[-1].identifiant, saluces))
    assert monde.hommages == [{"vassal": saluces, "suzerain": savoie, "tick": 0}]
    assert R.chaine(monde, par_id, saluces) == [saluces, savoie]
    assert (savoie, saluces) not in _guerres(monde)
    # Elle suit la Savoie dans ses guerres, et plus la France.
    monde.guerres = [G.Guerre(11, france, "grande-8", 0)]
    assert not G.en_guerre(monde, saluces, "grande-8")
    monde.guerres = [G.Guerre(12, savoie, "institution-16", 0)]
    assert G.en_guerre(monde, saluces, "institution-16")
    # L'hommage rendu, la Savoie n'en reçoit pas un second.
    assert R.verifier_paix_interieure(monde, savoie, saluces).startswith("cette maison est votre vassale")


def test_le_refus_garde_la_proposition_et_l_avis_de_qui_repond(depart):
    termes = _termes(donne=_part([PORTUGAISE]))
    for joueur in (None, CASTILLE):
        monde = _proposee(depart, termes)
        monde.maison_du_joueur = joueur
        guerre = P.guerre_directe(monde, PORTUGAL, CASTILLE)
        attendu = P.peser(monde, guerre, CASTILLE, P.lire_termes(termes)[1].inverses())
        _jouer(monde, _refuser())
        (proposition,) = monde.propositions
        assert proposition.etat == "refusee" and (PORTUGAL, CASTILLE) in _guerres(monde) and monde.treves == depart.treves
        assert proposition.reponse == ({"tick": 0, "total": None, "raisons": None} if joueur == CASTILLE else
                                       {"tick": 0, "total": attendu["total"], "raisons": attendu["raisons"]})
        assert attendu["raisons"] and monde.to_dict()["propositions"] == [proposition.en_document()]


def test_une_proposition_sans_reponse_devient_caduque_et_une_neuve_la_remplace(depart):
    monde = _proposee(depart)
    monde.ticks_ecoules = 29
    P.avancer(monde)
    assert monde.propositions[0].etat == "en_attente"
    monde.ticks_ecoules = 30
    P.avancer(monde)
    assert monde.propositions[0].etat == "caduque" and monde.propositions[0].reponse is None
    assert _refus(monde, _accepter()) == "cette proposition n'attend plus de réponse"
    # La neuve du même auteur remplace la sienne ; celle de l'autre côté reste.
    _jouer(monde, _proposition(de=CASTILLE, a=PORTUGAL))
    _jouer(monde, _proposition(_termes(annees=7)))
    assert [(p.identifiant, p.de, p.etat) for p in monde.propositions] == [
        (1, CASTILLE, "en_attente"), (2, PORTUGAL, "en_attente")]
    assert monde.propositions_deposees == 3


# --- Les fins sans traité ---------------------------------------------------------

def _prise(monde, tick, de, a, cid=PLACE):
    return {"tick": tick, "cell_id": cid, "de": de, "a": a, "armee": 0, "rangs": [0], "siege": None}


def _au_jour(monde, tick):
    monde.ticks_ecoules = tick
    P.avancer(monde)
    return _guerres(monde)


def test_la_guerre_s_epuise_au_jour_dit_et_pas_la_veille(depart):
    monde = copy.deepcopy(depart)
    toutes = _guerres(monde)
    seigneur = monde.cells[TERRE].lieux[0].maitre
    # Une prise du Portugal à un seigneur castillan, un siège de Milan devant Florence : les deux repoussent.
    monde.prises = [_prise(monde, 400, seigneur, PORTUGAL), _prise(monde, 600, MILAN, CASTILLE)]
    florentine = next(cid for cid, cel in sorted(monde.cells.items()) if cel.lieux[0].maitre == FLORENCE)
    monde.sieges = {florentine: G.Siege(florentine, MILAN, FLORENCE, 500, 1000)}
    avancees = P.avancees_des_guerres(monde)
    attendues = {(g.agresseur, g.defenseur): {PORTUGAL: 400, MILAN: 500}.get(g.agresseur, 0) for g in monde.guerres}
    assert {(g.agresseur, g.defenseur): avancees[g.identifiant]["derniere_avancee"] for g in monde.guerres} == attendues
    assert all(avancees[g.identifiant]["s_epuise_le"] == c.date_de_tick(attendues[g.agresseur, g.defenseur] + 1095)
               for g in monde.guerres)
    assert _au_jour(monde, 1094) == toutes
    assert _au_jour(monde, 1095) == {(PORTUGAL, CASTILLE), (MILAN, FLORENCE)}
    assert [(p["issue"], p["tick"], p["proposition"], p["terres"]) for p in monde.paix] == [
        ("epuisement", 1095, None, [])] * (len(toutes) - 2)
    treve = monde.treves[-1]
    assert (treve.fin, treve.raison.regle) == (1095 + 3 * c.CALENDAR_DAYS_PER_YEAR, "guerre_epuisee")
    assert not _illisible(treve.raison.texte) and monde.paix[-1]["treve"] == treve.en_document()
    assert (PORTUGAL, CASTILLE) in _au_jour(monde, 1494)
    assert _au_jour(monde, 1495) == {(MILAN, FLORENCE)}
    assert _au_jour(monde, 1594) == {(MILAN, FLORENCE)}
    assert _au_jour(monde, 1595) == set()
    assert len({t.identifiant for t in monde.treves}) == len(monde.treves)
    # Le numéro d'une guerre finie ne se reprend pas.
    neuve = copy.deepcopy(monde)
    assert G.declarer(neuve, MOREE, VENISE).identifiant == max(g.identifiant for g in depart.guerres) + 1
    neuve = copy.deepcopy(monde)
    neuve.paix = []
    assert G.declarer(neuve, MOREE, VENISE).identifiant == 0


def test_une_place_reprise_n_avance_personne(depart):
    monde = _vieillie(depart, 800)
    guerre = monde.guerres[0]

    def avancee(*prises):
        monde.prises = [_prise(monde, *prise) for prise in prises]
        immobile = next(r for r in P.lire_la_balance(monde, guerre, PORTUGAL).raisons if r["regle"] == "sans_avancer")
        derniere = P.avancees_des_guerres(monde)[guerre.identifiant]["derniere_avancee"]
        assert immobile["valeur"] == monde.ticks_ecoules - derniere
        return derniere

    prise = (100, CASTILLE, PORTUGAL)
    assert avancee(prise) == 100
    # Reprise puis reprise encore, la même place ne repousse pas l'épuisement.
    disputee = (prise, (400, PORTUGAL, CASTILLE), (700, CASTILLE, PORTUGAL))
    assert avancee(*disputee) == 100
    # Contre-épreuve : une autre place, prise pour la première fois, avance la guerre.
    assert avancee(*disputee, (750, CASTILLE, PORTUGAL, SANS_BOURG)) == 750
    avancee(*disputee)
    monde.ticks_ecoules = 100 + P.charger_regles().epuisement_jours_sans_avancer
    P.avancer(monde)
    assert monde.guerres == [] and monde.paix[-1]["issue"] == "epuisement"


def test_le_tick_eteint_la_guerre_epuisee(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 1094
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    assert len(monde.guerres) == len(depart.guerres) and monde.paix == []
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    assert monde.guerres == [] and len(monde.paix) == len(depart.guerres)


def test_la_conquete_finit_la_guerre_le_jour_de_la_chute(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 10
    _jouer(monde, _proposition(de=MILAN, a=FLORENCE))
    florentins = [(cid, l.rang) for cid, cel in sorted(monde.cells.items()) for l in cel.lieux
                  if _pays(monde, l.maitre) == FLORENCE]
    for cid, rang in florentins[1:]:
        ecrire_maitre(monde.cells[cid].lieux[rang], MILAN)
    monde.prises = [_prise(monde, 10, FLORENCE, MILAN, florentins[-1][0])]
    # Un lieu reste à Florence : la guerre continue.
    P.avancer(monde)
    assert (MILAN, FLORENCE) in _guerres(monde)
    ecrire_maitre(monde.cells[florentins[0][0]].lieux[florentins[0][1]], MILAN)
    # Sans place tombée ce jour-là, rien ne finit.
    veille = copy.deepcopy(monde)
    veille.prises = [_prise(monde, 9, FLORENCE, MILAN, florentins[-1][0])]
    P.avancer(veille)
    assert (MILAN, FLORENCE) in _guerres(veille)
    P.avancer(monde)
    assert _guerres(monde) == _guerres(depart) - {(MILAN, FLORENCE)} and monde.propositions == []
    (paix,) = monde.paix
    assert (paix["issue"], paix["treve"], paix["proposition"], paix["terres"]) == ("conquete", None, None, [])
    assert len(monde.treves) == len(depart.treves)


# --- Ce que pèse une paix ----------------------------------------------------------

def _reserve_lue(monde, maison):
    habitants = sum(l.population for cel in monde.cells.values() for l in cel.lieux if l.maitre == maison)
    return (c.consommation_kg_par_habitant_par_tick(NOURRITURE) * c.RESERVE_VOULUE_JOURS / c.TICK_DURATION_DAYS
            * habitants * c.RESERVE_VOULUE_PART_DES_HABITANTS)


def test_peser_lit_chaque_raison_sur_le_monde(depart):
    with open(P._CHEMIN, "rb") as fichier:
        donnees = tomllib.load(fichier)
    poids, noms = donnees["poids"], donnees["noms"]
    monde = copy.deepcopy(depart)
    for tick, cid, maison in ((100, PLACE, PORTUGAL), (200, PORTUGAISE, CASTILLE)):
        monde.ticks_ecoules = tick
        monde.armees = [G.Armee(0, maison, cid, 0, ((10231, 0, 10),), 0.0, 0, siege=cid)]
        G.tomber(monde, monde.armees[0])
    monde.armees, monde.ticks_ecoules = [], 400
    monde.greniers[PORTUGAL][NOURRITURE] = 1000.0
    guerre = P.guerre_directe(monde, PORTUGAL, CASTILLE)
    regles_de_guerre = G.charger_regles()
    miens, siens = (_borne_lue(monde, m, regles_de_guerre) for m in (PORTUGAL, CASTILLE))
    reserve = _reserve_lue(monde, PORTUGAL)
    habitants = _habitants(monde, PORTUGAL)
    assert reserve > 1000 and miens != siens

    def attendu(recues=(), cedees=(), grain_recu=0, grain_verse=0, hommage_recu=False, hommage_rendu=False, rendues=0):
        points = {"guerre_en_cours": poids["guerre_en_cours"],
                  "sans_avancer": poids["sans_avancer_par_an"] * 200 / c.CALENDAR_DAYS_PER_YEAR,
                  "hommes": poids["hommes"] * (siens - miens) / (siens + miens),
                  "grenier": poids["grenier"] * (1 - 1000 / reserve),
                  "places_perdues": poids["place_perdue"], "places_prises": poids["place_prise"]}
        for regle, cellules, pays, signe in (("terres_recues", recues, CASTILLE, 1),
                                             ("terres_cedees", cedees, PORTUGAL, -1)):
            if cellules:
                points[regle] = signe * (poids["terre"] * len(cellules)
                                         + poids["part_du_pays"] * _habitants(monde, pays, cellules) / habitants)
        if rendues:
            points["places_rendues"] = -poids["place_prise"] * rendues
        for regle, kg, signe in (("grain_recu", grain_recu, 1), ("grain_verse", grain_verse, -1)):
            if kg:
                points[regle] = signe * min(poids["grain"] * kg / reserve, poids["grain_maximum"])
        for regle, prete, signe in (("hommage_recu", hommage_recu, 1), ("hommage_rendu", hommage_rendu, -1)):
            if prete:
                points[regle] = signe * poids["hommage"]
        # Le Portugal a déclaré cette guerre, sans terre en cause : l'hommage reçu lui donne ce qu'il voulait.
        if hommage_recu:
            points["cause_obtenue"] = poids["cause"]
        return points

    def lu(termes):
        pesee = P.peser(monde, guerre, PORTUGAL, termes)
        assert pesee["total"] == pytest.approx(sum(r["points"] for r in pesee["raisons"]))
        assert pesee["accepte"] is (pesee["total"] >= 0)
        assert not [r["texte"] for r in pesee["raisons"] if _illisible(r["texte"], PORTUGAL, CASTILLE)]
        assert not [r["regle"] for r in pesee["raisons"] if r["regle"] not in noms], "une raison sans nom"
        return pesee, {r["regle"]: r["points"] for r in pesee["raisons"]}

    blanche, points = lu(_lus())
    assert points == pytest.approx(attendu()) and list(points) == list(attendu())
    valeurs = {r["regle"]: r["valeur"] for r in blanche["raisons"]}
    assert (valeurs["sans_avancer"], valeurs["hommes"], valeurs["places_prises"]) == (
        200, {"miens": miens, "siens": siens}, 1)
    # Un cas accepté et un cas refusé, avec chaque raison des termes.
    bons = lu(_lus(recoit=_part([TERRE, SANS_BOURG], grain=10.0, hommage=True)))
    mauvais = lu(_lus(donne=_part([10229], grain=1e12, hommage=True)))
    assert bons[1] == pytest.approx(attendu(recues=(TERRE, SANS_BOURG), grain_recu=10.0, hommage_recu=True))
    assert mauvais[1] == pytest.approx(attendu(cedees=(10229,), grain_verse=1e12, hommage_rendu=True))
    assert bons[0]["accepte"] and not mauvais[0]["accepte"]
    assert mauvais[1]["grain_verse"] == -poids["grain_maximum"]
    # Une place prise qu'elle rend ne la contente plus.
    assert lu(_lus(donne=_part([PLACE])))[1] == pytest.approx(attendu(cedees=(PLACE,), rendues=1))
    # La balance se lit une fois : le monde peut changer, elle pèse de même.
    balance = P.lire_la_balance(monde, guerre, PORTUGAL)
    monde.greniers[PORTUGAL][NOURRITURE] = 10 * reserve
    assert P.peser_les_termes(balance, _lus()) == blanche
    assert "grenier" not in [r["regle"] for r in P.peser(monde, guerre, PORTUGAL, _lus())["raisons"] if r["points"]]
    # Une place que le preneur ne tient plus ne pèse plus ; au plus `places_maximum` comptent.
    ecrire_maitre(monde.cells[PLACE].lieux[0], MILAN)
    assert "places_prises" not in lu(_lus())[1]
    monde.prises = [*monde.prises, *(_prise(monde, 300, PORTUGAL, CASTILLE, cid)
                                     for cid in (10216, 10217, 10220, 10221))]
    for cid in (10216, 10217, 10220, 10221):
        ecrire_maitre(monde.cells[cid].lieux[0], CASTILLE)
    assert lu(_lus())[1]["places_perdues"] == poids["places_maximum"] * poids["place_perdue"]


def _assieger_la_capitale(monde, maison, par):
    """Le siège de `par` devant le bourg de la capitale de `maison`, sans armée."""
    cid = _maison_ia(monde, maison).cell_id
    bourg = monde.cells[cid].lieux[0]
    monde.sieges = {cid: G.Siege(cid, par, bourg.maitre, monde.ticks_ecoules, bourg.population)}
    return cid


def test_la_capitale_en_peril_presse_de_traiter(depart):
    poids = P.charger_regles().capitale
    neuf = _vieillie(depart, 100)
    capitale = R.index_des_maisons(neuf)[CASTILLE].cell_id
    assert R.index_des_maisons(neuf)[CASTILLE].rang == 0

    def pese(monde, maison=CASTILLE):
        return {r["regle"]: r["points"] for r in P.lire_la_balance(monde, monde.guerres[0], maison).raisons}.get(
            "capitale_perdue")

    assert pese(neuf) is None and pese(neuf, PORTUGAL) is None
    assiegee = copy.deepcopy(neuf)
    _assieger_la_capitale(assiegee, CASTILLE, PORTUGAL)
    assert (pese(assiegee), pese(assiegee, PORTUGAL)) == (poids, None)
    raisons = P.peser(assiegee, assiegee.guerres[0], CASTILLE, _lus())["raisons"]
    assert not [r["texte"] for r in raisons if _illisible(r["texte"], PORTUGAL, CASTILLE)]
    prise = copy.deepcopy(neuf)
    ecrire_maitre(prise.cells[capitale].lieux[0], PORTUGAL)
    assert (pese(prise), pese(prise, PORTUGAL)) == (poids, None)
    # Contre-épreuves : un siège ou un maître hors de cette guerre ne la menace pas.
    ailleurs = copy.deepcopy(neuf)
    _assieger_la_capitale(ailleurs, CASTILLE, MILAN)
    assert pese(ailleurs) is None
    ecrire_maitre(ailleurs.cells[capitale].lieux[0], MILAN)
    assert pese(ailleurs) is None
    # Qui siège hors du bourg ne le perd pas comme sa capitale ; un siège devant sa terre pèse de même.
    for monde, attendu in ((prise, None), (assiegee, poids)):
        monde.maisons = type(monde.maisons)(replace(m, rang=1) if m.id == CASTILLE else m for m in monde.maisons)
        assert pese(monde) == attendu


def test_la_cause_obtenue_pese_pour_l_agresseur_seul(depart):
    poids = P.charger_regles().cause
    monde = _vieillie(depart, 100)

    def cause(raison, maison=PORTUGAL, **termes):
        monde.guerres = [replace(monde.guerres[0], raison=raison)]
        pesee = P.peser(monde, monde.guerres[0], maison, _lus(**termes))
        assert not [r["texte"] for r in pesee["raisons"] if _illisible(r["texte"], PORTUGAL, CASTILLE)]
        return [r["points"] for r in pesee["raisons"] if r["regle"] == "cause_obtenue"]

    pour_une_terre = R.Raison("terre_disputee", "Une terre.", cell_id=TERRE)
    assert cause(pour_une_terre, recoit=_part([TERRE])) == [poids]
    assert cause(pour_une_terre, recoit=_part(hommage=True)) == [poids]
    assert cause(pour_une_terre, recoit=_part([TERRE], hommage=True)) == [poids]
    sans_terre = R.Raison("revendication", "Un hommage.")
    assert cause(sans_terre, recoit=_part(hommage=True)) == [poids]
    # Contre-épreuves : une autre terre, du grain, sans raison de guerre, ce qu'il cède, et le défenseur.
    assert cause(pour_une_terre, recoit=_part([SANS_BOURG], grain=10)) == []
    assert cause(sans_terre, recoit=_part([TERRE])) == []
    assert cause(None, recoit=_part([TERRE], hommage=True)) == []
    assert cause(pour_une_terre, donne=_part([TERRE], hommage=True)) == []
    assert cause(pour_une_terre, CASTILLE, recoit=_part(hommage=True)) == []
    assert cause(R.Raison("terre_disputee", "Une terre.", cell_id=PORTUGAISE), CASTILLE, recoit=_part([PORTUGAISE])) == []


# --- Les batailles livrées ---------------------------------------------------------

def _apres_une_bataille(depart, hommes=(1000, 700), tick=100):
    """Le Portugal et la Castille seuls en guerre, leurs armées réunies à une place, au jour `tick` : le plus fort
    d'abord."""
    monde = _vieillie(depart, tick)
    monde.armees = [G.Armee(n, maison, PLACE, 0, ((_maison_ia(monde, maison).cell_id, 0, combien),), 1e5, -1)
                    for n, (maison, combien) in enumerate(zip((PORTUGAL, CASTILLE), hommes))]
    monde.armees_levees = len(monde.armees)
    G.avancer(monde)
    return monde


def _des_batailles(monde, maison):
    balance = P.lire_la_balance(monde, monde.guerres[0], maison)
    return {r["regle"]: (r["valeur"], r["points"]) for r in balance.raisons if r["regle"].startswith("batailles_")}


def test_une_bataille_livree_presse_le_vaincu_et_contente_le_vainqueur(depart):
    with open(P._CHEMIN, "rb") as fichier:
        poids = tomllib.load(fichier)["poids"]
    monde = _apres_une_bataille(depart)
    (bataille,) = monde.batailles
    assert bataille.etat == "finie"
    gagne = bataille.camps[bataille.issue["vainqueur"]].maison
    perd = {PORTUGAL: CASTILLE, CASTILLE: PORTUGAL}[gagne]
    assert _des_batailles(monde, perd) == {"batailles_perdues": (1, poids["bataille_perdue"])}
    assert _des_batailles(monde, gagne) == {"batailles_gagnees": (1, poids["bataille_gagnee"])}
    pesee = P.peser(monde, monde.guerres[0], perd, P.lire_termes(BLANCHE)[1])
    assert not [r["texte"] for r in pesee["raisons"] if _illisible(r["texte"], PORTUGAL, CASTILLE)]
    # Au plus `batailles_maximum` comptent.
    plusieurs = copy.deepcopy(monde)
    plusieurs.batailles = [replace(bataille, identifiant=n) for n in range(poids["batailles_maximum"] + 2)]
    assert _des_batailles(plusieurs, perd) == {"batailles_perdues": (
        poids["batailles_maximum"] + 2, poids["batailles_maximum"] * poids["bataille_perdue"])}
    # Un assaut pèse par la place qu'il prend, pas comme une bataille ; il reste une avancée.
    assaut = copy.deepcopy(monde)
    assaut.batailles = [replace(bataille, assaut=SimpleNamespace())]
    assert _des_batailles(assaut, PORTUGAL) == _des_batailles(assaut, CASTILLE) == {}
    numero = assaut.guerres[0].identifiant
    assert P.avancees_des_guerres(assaut)[numero]["derniere_avancee"] == bataille.tick
    # Contre-épreuves : une bataille d'avant la guerre et une dérobade ne pèsent pas.
    avant = copy.deepcopy(monde)
    avant.guerres = [replace(avant.guerres[0], debut=bataille.tick + 1)]
    derobee = _apres_une_bataille(depart, hommes=(1000, 100))
    assert derobee.batailles[0].etat == "derobee"
    for sans in (avant, derobee):
        assert _des_batailles(sans, PORTUGAL) == _des_batailles(sans, CASTILLE) == {}


def test_une_bataille_livree_est_une_avancee_et_pas_une_derobade(depart):
    jours = P.charger_regles().epuisement_jours_sans_avancer
    for hommes, avancee in (((1000, 700), 500), ((1000, 100), 0)):
        monde = _apres_une_bataille(depart, hommes, tick=500)
        numero = monde.guerres[0].identifiant
        assert P.avancees_des_guerres(monde)[numero]["derniere_avancee"] == avancee
        # Elle repousse l'épuisement, sans compter comme une place prise.
        monde.armees = []
        assert bool(_au_jour(monde, jours)) is bool(avancee)
    monde = _apres_une_bataille(depart, tick=500)
    immobile = next(r for r in P.lire_la_balance(monde, monde.guerres[0], PORTUGAL).raisons
                    if r["regle"] == "sans_avancer")
    assert immobile["valeur"] == 500


@pytest.mark.parametrize("gagnant, regle", [(False, "d_une_bataille_perdue"), (True, "d_un_gain")])
def test_la_paix_proposee_dit_la_bataille_qui_pese_le_plus(depart, gagnant, regle):
    monde = _apres_une_bataille(depart, hommes=(1000, 700))
    bataille = monde.batailles[0]
    assert bataille.camps[bataille.issue["vainqueur"]].maison == PORTUGAL
    monde.armees = []
    monde.batailles = [replace(bataille, identifiant=n) for n in range(P.charger_regles().batailles_maximum)]
    maison = PORTUGAL if gagnant else CASTILLE
    # Trois batailles pèsent encore plus que l'immobilité. La capitale de la Castille est assiégée et le Portugal
    # fait la guerre pour une terre : cette terre et du grain font accepter les deux côtés. La victoire ne se dit
    # qu'à un vainqueur qui n'a rien de plus lourd : six mois sans place et son grenier plein ; le vaincu attend un an.
    jours, grenier = (180, _reserve_lue(monde, PORTUGAL)) if gagnant else (365, 0.0)
    monde.ticks_ecoules = _jour(maison, jours)
    monde.greniers[PORTUGAL][NOURRITURE] = grenier
    monde.greniers[CASTILLE][NOURRITURE] = 6 * _reserve_lue(monde, CASTILLE)
    monde.guerres = [replace(monde.guerres[0], raison=R.Raison("terre_disputee", "Une terre.", cell_id=TERRE))]
    _assieger_la_capitale(monde, CASTILLE, PORTUGAL)
    (proposee,) = [p for p in _decider(monde) if p["intention"]["maison"] == maison]
    assert proposee["raison"]["regle"] == regle
    # Contre-épreuve : sans bataille, ce n'est pas elle qu'on dit.
    monde.batailles = []
    assert all(p["raison"]["regle"] != regle for p in _decider(monde))


# --- Le service -------------------------------------------------------------------

def test_le_service_traite_pour_le_joueur_et_sert_la_paix():
    from urllib.parse import quote
    from sim.service import _serialiser
    from sim.tests.test_monde import _service_epreuve, requete_service

    with _service_epreuve() as (serveur, port):
        def poster(corps):
            return requete_service(port, "/intention", "POST", json.dumps(corps).encode())

        def tick():
            assert requete_service(port, "/tick?n=1", "POST")[0] == 200

        def lire(maison=PORTUGAL, cible=CASTILLE, termes=None):
            suite = "" if termes is None else "&termes=" + quote(json.dumps(termes))
            return requete_service(port, f"/guerres/paix?maison={maison}&cible={cible}{suite}")[:2]

        assert poster(_proposition())[1] == {
            "acceptee": False, "erreur": "départ non appliqué : choisir une terre avant de faire la guerre"}
        assert poster({"type": "choisir_depart", "maison": PORTUGAL})[0] == 200
        tick()
        for intention in (_proposition(de=CASTILLE, a=PORTUGAL), _accepter(), _refuser()):
            statut, refus, _ = poster(intention)
            assert statut == 400 and refus["erreur"] == "maison interdite : seule la maison du joueur fait ses guerres"

        statut, devis = lire()
        with serveur.verrou_tick:
            attendu = json.loads(_serialiser(P.devis_de_la_paix(serveur.world, PORTUGAL, CASTILLE)))
            guerre = P.guerre_directe(serveur.world, PORTUGAL, CASTILLE)
            cedables = sorted(cid for cid, cel in serveur.world.cells.items() if cid != 10204
                              and any(_pays(serveur.world, l.maitre) == CASTILLE for l in cel.lieux))
        assert statut == 200 and devis == attendu and devis["refus"] is None
        assert devis["guerre"] == guerre.en_document() and devis["termes"] == _termes(annees=1)
        noms = P.charger_regles().noms
        for pesee in (devis["avis"], devis["le_mien"]):
            assert pesee["raisons"] and [r["nom"] for r in pesee["raisons"]] == [noms[r["regle"]] for r in pesee["raisons"]]
        assert [t["cell_id"] for t in devis["terres_cedables"]["cible"]] == cedables
        assert 10231 not in [t["cell_id"] for t in devis["terres_cedables"]["maison"]]
        assert devis["grain_libre_kg"].keys() == {"maison", "cible"}
        # Les bornes servies sont celles que le dépôt juge.
        assert [lire(termes=_termes(annees=devis["treve_permise"][borne] + pas))[1]["refus"] is None
                for borne, pas in (("minimum", 0), ("maximum", 0), ("minimum", -1), ("maximum", 1))] == [True, True, False, False]
        refuse = lire(termes=_termes(annees=50))[1]
        assert refuse["refus"].startswith("une trêve de traité") and refuse["avis"] is refuse["le_mien"] is None
        sans = lire(cible=MILAN)[1]
        assert sans["guerre"] is sans["avis"] is None and sans["refus"].startswith("aucune guerre")
        assert lire(cible="maison-inventee")[0] == 404 and lire(maison="maison-inventee")[0] == 404
        assert requete_service(port, f"/guerres/paix?maison={PORTUGAL}")[0] == 400
        for illisible in ("{", "null"):
            assert requete_service(port, f"/guerres/paix?maison={PORTUGAL}&cible={CASTILLE}&termes={quote(illisible)}"
                                   )[0] == 400

        assert poster(_proposition())[0] == 200
        assert lire()[1]["refus"].startswith("une proposition de paix est déjà envoyée")
        tick()
        servies = requete_service(port, "/guerres")[1]
        assert [(p["identifiant"], p["de"], p["etat"]) for p in servies["propositions"]] == [(0, PORTUGAL, "en_attente")]

        avant = requete_service(port, "/terres")[1]
        with serveur.verrou_tick:
            recevoir_intention(serveur.world, _proposition(_termes(donne=_part(hommage=True)), CASTILLE, PORTUGAL))
        tick()
        assert poster(_accepter(1, PORTUGAL))[0] == 200
        tick()
        apres = requete_service(port, "/guerres")[1]
        assert apres["propositions"] == [] and guerre.identifiant not in [g["identifiant"] for g in apres["guerres"]]
        assert apres["hommages"] == [{"vassal": CASTILLE, "suzerain": PORTUGAL, "tick": apres["tick"] - 1}]
        (paix,) = apres["paix"]
        assert (paix["issue"], paix["proposition"]["identifiant"]) == ("traite", 1)
        assert paix["proposition"]["reponse"] == {"tick": apres["tick"] - 1, "total": None, "raisons": None}
        fiche = {p["maison"]["id"]: p for p in requete_service(port, "/terres")[1]["pays"] if p["maison"]}
        assert fiche[CASTILLE]["suzerain"] == fiche[PORTUGAL]["id"]
        assert {p["id"]: p["suzerain"] for p in avant["pays"]}[fiche[CASTILLE]["id"]] is None


def test_la_photographie_porte_la_paix_et_se_tait_sans_elle(depart, monkeypatch):
    from sim.snapshot_export import build_snapshot_document
    # La sonde des couches joue des mondes à part, sans rien lire de la paix.
    monkeypatch.setattr("sim.snapshot_export._couches", lambda meta: {})
    cles = {"propositions", "paix", "hommages"}
    assert not cles & set(build_snapshot_document(depart, 0, 0)) and not cles & set(depart.to_dict())
    monde = _proposee(depart, _termes(recoit=_part(hommage=True)))
    photographie = build_snapshot_document(monde, 0, 0)
    assert cles & set(photographie) == {"propositions"}
    _jouer(monde, _accepter())
    photographie = build_snapshot_document(monde, 0, 0)
    assert cles & set(photographie) == {"paix", "hommages"}
    assert "derniere_avancee" not in photographie["guerres"][0]


# --- L'IA fait la paix par les gestes du joueur --------------------------------------

# Un jour où la guerre de 1400 entre le Portugal et la Castille, sans place prise, pèse assez pour les deux.
VIEILLE = 1000
GESTES_DE_PAIX = ("proposer_paix", "accepter_paix", "refuser_paix")
BLANCHE = _termes()


def _jour(maison, depuis):
    """Le premier jour à partir de `depuis` qui est celui de la part de la maison."""
    periode = c.FENETRE_FLUX_TICKS
    return next(t for t in range(depuis, depuis + periode) if t % periode == zlib.crc32(maison.encode()) % periode)


def _vieillie(depart, tick, couple=(PORTUGAL, CASTILLE), joueur=None):
    """Le monde au jour `tick`, avec la seule guerre de ce couple, née au jour 0."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules, monde.maison_du_joueur = tick, joueur
    monde.guerres = [g for g in monde.guerres if (g.agresseur, g.defenseur) == couple]
    assert len(monde.guerres) == 1
    return monde


def _decider(monde, du_jour=()):
    from sim.intentions import maison_choisie
    return paix_ia.decider(monde, toutes_les_maisons_de_l_ia(monde), maison_choisie(monde), du_jour)


def _gestes(propositions):
    return [(p["intention"]["type"], p["intention"]["maison"]) for p in propositions]


def _jouer_les_jours(monde, jours):
    """Le vrai `jouer_ia` et le vrai tick ; rend les gestes de paix du relevé."""
    maisons, releve, rng = toutes_les_maisons_de_l_ia(monde), [], random.Random(0)
    for _ in range(jours):
        ia.jouer_ia(monde, releve, maisons)
        engine.tick(monde, rng, monde.ticks_ecoules)
    return [e for e in releve if e["intention"]["type"] in GESTES_DE_PAIX]


def test_deux_maisons_de_l_ia_finissent_seules_une_vieille_guerre(depart):
    tick = min(_jour(PORTUGAL, VIEILLE), _jour(CASTILLE, VIEILLE))
    monde = _vieillie(depart, tick)
    guerre = monde.guerres[0]
    temoin = copy.deepcopy(monde)
    gestes = _jouer_les_jours(monde, 2)
    assert [e["intention"]["type"] for e in gestes] == ["proposer_paix", "accepter_paix"]
    proposee, acceptee = gestes
    assert all("refus" not in e for e in gestes) and (proposee["tick"], acceptee["tick"]) == (tick, tick + 1)
    auteur, autre = proposee["intention"]["maison"], proposee["intention"]["cible"]
    assert {auteur, autre} == {PORTUGAL, CASTILLE} and acceptee["intention"]["maison"] == autre
    # La forme des autres gestes de la maison : la mesure des maisons actives ne la compte qu'une fois.
    for entree, maison in ((proposee, auteur), (acceptee, autre)):
        fiche = _maison_ia(monde, maison)
        assert entree["maison"] == {"sorte": fiche.sorte, "id": fiche.id}
    # Chaque avis est celui que la pesée rend sur le monde lu ce jour-là.
    termes = P.lire_termes(proposee["intention"]["termes"])[1]
    raison = proposee["raison"]
    assert (raison["cible"], raison["guerre"]) == (autre, guerre.identifiant)
    pesee = P.peser(temoin, guerre, auteur, termes)
    avis = P.peser(temoin, guerre, autre, termes.inverses())
    assert (raison["total"], raison["raisons"]) == (pesee["total"], pesee["raisons"]) and pesee["total"] >= 0
    assert raison["avis"] == {"total": avis["total"], "raisons": avis["raisons"]} and avis["total"] >= 0
    assert raison["regle"] == "la_guerre_n_avance_plus"
    assert (acceptee["raison"]["regle"], acceptee["raison"]["proposition"]) == ("la_paix_pese_assez", 0)
    assert acceptee["raison"]["total"] >= 0 and acceptee["raison"]["raisons"]
    (paix,) = monde.paix
    assert (paix["issue"], paix["proposition"]["de"], paix["tick"]) == ("traite", auteur, tick + 1)
    assert paix["proposition"]["reponse"]["raisons"] == acceptee["raison"]["raisons"] and monde.guerres == []
    # Les mêmes gestes, rejoués comme ceux d'un joueur, donnent le même monde.
    rng = random.Random(0)
    for entree in gestes:
        recevoir_intention(temoin, copy.deepcopy(entree["intention"]))
        engine.tick(temoin, rng, temoin.ticks_ecoules)
    assert temoin.paix == monde.paix


def test_une_guerre_jeune_l_ia_se_tait(depart):
    for maison in (PORTUGAL, CASTILLE):
        monde = _vieillie(depart, _jour(maison, 0))
        assert _decider(monde) == []
        # Contre-épreuve : le même jour du mois, la guerre vieillie, elle parle.
        monde.ticks_ecoules = _jour(maison, VIEILLE)
        assert ("proposer_paix", maison) in _gestes(_decider(monde))
    # Hors de son jour du mois, personne ne propose.
    jours = {_jour(m, VIEILLE) for m in (PORTUGAL, CASTILLE)}
    assert _decider(_vieillie(depart, next(t for t in range(VIEILLE, VIEILLE + 30) if t not in jours))) == []


def test_l_ia_refuse_au_joueur_une_paix_trop_chere_et_accepte_celle_qui_pese_assez(depart):
    # La Castille exige l'hommage et une terre : trop cher. Une paix blanche pèse assez.
    cas = (_termes(recoit=_part([TERRE], hommage=True)), "refuser_paix", "la_paix_ne_pese_pas_assez", "refusee"), (
        BLANCHE, "accepter_paix", "la_paix_pese_assez", "acceptee")
    for termes, geste, regle, etat in cas:
        monde = _vieillie(depart, VIEILLE, joueur=PORTUGAL)
        _jouer(monde, _proposition(termes))
        # Le jour même de son entrée, pas encore de réponse.
        assert _decider(monde) == []
        monde.ticks_ecoules += 1
        temoin = copy.deepcopy(monde)
        (reponse,) = _jouer_les_jours(monde, 1)
        assert (reponse["intention"]["type"], reponse["intention"]["maison"]) == (geste, CASTILLE)
        assert "refus" not in reponse and reponse["raison"]["regle"] == regle
        attendu = P.peser(temoin, temoin.guerres[0], CASTILLE, P.lire_termes(termes)[1].inverses())
        assert (reponse["raison"]["total"], reponse["raison"]["raisons"]) == (attendu["total"], attendu["raisons"])
        assert attendu["accepte"] is (etat == "acceptee")
        servie = monde.paix[0]["proposition"] if etat == "acceptee" else monde.propositions[0].en_document()
        assert servie["etat"] == etat and servie["reponse"]["raisons"] == attendu["raisons"]


def test_l_ia_refuse_des_termes_qui_ne_tiennent_plus_grain_du_jour_compte(depart):
    monde = _vieillie(depart, VIEILLE, joueur=PORTUGAL)
    monde.greniers[CASTILLE][NOURRITURE] = 1000.0
    _jouer(monde, _proposition(_termes(recoit=_part(grain=600))))
    monde.ticks_ecoules += 1
    monde.greniers[PORTUGAL][NOURRITURE] = 0.0

    def regle(du_jour=()):
        (reponse,) = _decider(monde, du_jour)
        return reponse["intention"]["type"], reponse["raison"]["regle"]

    # La guerre assez vieille, elle accepte la rançon.
    monde.ticks_ecoules = 1094
    assert regle() == ("accepter_paix", "la_paix_pese_assez")
    # Le même jour, ses vivres de campagne ont déjà engagé ce grain : le dépôt refuserait.
    levee = {"intention": {"type": "lever_armee", "maison": CASTILLE, "lieux": [], "vivres_kg": 500.0}, "raison": {}}
    assert regle([levee]) == ("refuser_paix", "les_termes_ne_tiennent_plus")
    monde.greniers[CASTILLE][NOURRITURE] = 500.0
    assert regle() == ("refuser_paix", "les_termes_ne_tiennent_plus")


def test_l_ia_propose_au_joueur_et_n_agit_jamais_a_sa_place(depart):
    tick = _jour(PORTUGAL, VIEILLE)
    monde = _vieillie(depart, tick, joueur=CASTILLE)
    gestes = _jouer_les_jours(monde, 35)
    assert gestes and {(e["intention"]["type"], e["intention"]["maison"]) for e in gestes} == {("proposer_paix", PORTUGAL)}
    assert monde.guerres and monde.paix == [] and [p.de for p in monde.propositions] == [PORTUGAL]
    # Contre-épreuve : sans joueur, la Castille répond.
    libre = _jouer_les_jours(_vieillie(depart, tick), 2)
    assert ("accepter_paix", CASTILLE) in {(e["intention"]["type"], e["intention"]["maison"]) for e in libre}
    # Au jour de la Castille, elle ne propose rien, que son choix soit appliqué ou seulement déposé.
    leur_jour = _jour(CASTILLE, VIEILLE)
    assert ("proposer_paix", CASTILLE) in _gestes(_decider(_vieillie(depart, leur_jour)))
    applique = _vieillie(depart, leur_jour, joueur=CASTILLE)
    depose = _vieillie(depart, leur_jour)
    recevoir_intention(depose, {"type": "choisir_depart", "maison": CASTILLE})
    for choisie in (applique, depose):
        assert ("proposer_paix", CASTILLE) not in _gestes(_decider(choisie))
    # Déposée par le joueur, sa proposition du jour arrête aussi l'autre camp.
    attente = _vieillie(depart, tick, joueur=CASTILLE)
    recevoir_intention(attente, _proposition(de=CASTILLE, a=PORTUGAL))
    assert _decider(attente) == []


def test_l_ia_attend_apres_un_refus_ou_un_silence(depart):
    delai = P.charger_regles().ia_jours_entre_propositions
    tick = _jour(PORTUGAL, VIEILLE - 200)
    for refuser in (True, False):
        monde = _vieillie(depart, tick, joueur=CASTILLE)
        monde.ticks_ecoules = _jour(PORTUGAL, VIEILLE - 50)
        debut = monde.ticks_ecoules
        (proposee,) = _decider(monde)
        _jouer(monde, proposee["intention"])
        if refuser:
            _jouer(monde, _refuser())
        else:
            monde.ticks_ecoules += P.charger_regles().proposition_jours
            P.avancer(monde)
        assert monde.propositions[0].etat == ("refusee" if refuser else "caduque")
        for jour in range(debut + 30, debut + delai, 30):
            monde.ticks_ecoules = jour
            assert _decider(monde) == [], (refuser, jour)
        monde.ticks_ecoules = debut + delai
        assert _gestes(_decider(monde)) == [("proposer_paix", PORTUGAL)]


def test_une_institution_traite_et_une_maison_ne_repond_qu_une_fois_par_jour(depart):
    couple = (MILAN, FLORENCE)
    tick = _jour(FLORENCE, VIEILLE)
    monde = _vieillie(depart, tick, couple)
    proposees = [p for p in _decider(monde) if p["intention"]["maison"] == FLORENCE]
    assert _gestes(proposees) == [("proposer_paix", FLORENCE)]
    assert proposees[0]["maison"] == {"sorte": "institution", "id": FLORENCE}
    repond = _vieillie(depart, tick, couple, joueur=MILAN)
    _jouer(repond, _proposition(de=MILAN, a=FLORENCE))
    repond.ticks_ecoules += 1
    (reponse,) = _decider(repond)
    assert reponse["maison"] == {"sorte": "institution", "id": FLORENCE}
    assert reponse["intention"]["type"] in ("accepter_paix", "refuser_paix")
    # Deux propositions le même jour à la même maison : le relevé n'en porte qu'une réponse de chaque sorte.
    deux = _vieillie(depart, VIEILLE, joueur=None)
    deux.guerres = [*deux.guerres, G.Guerre(9, MILAN, CASTILLE, 0)]
    chere = _termes(recoit=_part(hommage=True))
    _jouer(deux, _proposition(chere), _proposition(chere, MILAN, CASTILLE))
    deux.ticks_ecoules += 1
    refus = [p for p in _decider(deux) if p["intention"]["type"] == "refuser_paix"]
    assert [(p["intention"]["maison"], p["intention"]["proposition"]) for p in refus] == [(CASTILLE, 0)]


def _choix_lu(monde, maison, autre):
    """Les termes que la maison doit proposer, lus sur le monde sans `sim/paix_ia.py`, ou None."""
    regles = P.charger_regles()
    regles_de_guerre = G.charger_regles()
    par_id = R.index_des_maisons(monde)
    guerre = P.guerre_directe(monde, maison, autre)
    pays = {l.maitre: R.tete_du_pays(par_id, l.maitre) for cel in monde.cells.values() for l in cel.lieux if l.maitre}
    terres = {m: {cid for cid, cel in monde.cells.items() if any(pays.get(l.maitre) == m for l in cel.lieux)}
              - {par_id[m].cell_id} for m in (maison, autre)}
    assiegees = [a.siege for a in monde.armees if a.maison == maison and a.siege in terres[autre]]
    if assiegees:
        terre = assiegees[0]
    elif guerre.raison is not None and guerre.raison.cell_id in terres[autre]:
        terre = guerre.raison.cell_id
    else:
        jours = G.jours_de_marche(monde, par_id[maison].cell_id, regles_de_guerre)
        portee = sorted((jours[cid], monde.cells[cid].lieux[0].population, cid) for cid in terres[autre]
                        if cid in jours and pays.get(monde.cells[cid].lieux[0].maitre) == autre)
        terre = portee[0][2] if portee else None
    miens, siens = (_borne_lue(monde, m, regles_de_guerre) for m in (maison, autre))
    grenier = {m: monde.greniers[m].get(NOURRITURE, 0.0) for m in (maison, autre)}
    leur_grain, mon_grain = ([p * grenier[m] for p in regles.ia_parts_du_grenier if grenier[m] > 0]
                             for m in (autre, maison))
    reclame = (guerre.agresseur == maison and guerre.raison is not None
               and (guerre.raison.regle, guerre.raison.cell_id) == ("revendication", None))
    suzerain = miens >= regles.ia_hommage_rapport_des_hommes * siens or reclame and miens > siens
    a_terre = [] if terre is None else [terre]
    demandes = ([_part(a_terre)] if a_terre else []) + ([_part(hommage=True)] if suzerain else [])
    demandes += [_part(grain=kg) for kg in leur_grain]
    demandes += [_part(a_terre, kg) for kg in leur_grain if a_terre]
    demandes += [_part(a_terre, hommage=True)] if a_terre and suzerain else []
    offres = [_part(grain=kg) for kg in mon_grain]
    prises = [p["cell_id"] for p in monde.prises
              if (R.tete_du_pays(par_id, p["de"]), R.tete_du_pays(par_id, p["a"])) == (autre, maison)
              and p["cell_id"] in terres[maison]]
    offres += [_part([prises[-1]])] if prises else []
    offres += [_part(hommage=True)] if siens >= regles.ia_hommage_rapport_des_hommes * miens else []
    choix = None
    annees = regles.ia_treve_annees
    for termes in [_termes(annees=annees), *(_termes(recoit=p, annees=annees) for p in demandes),
                   *(_termes(donne=p, annees=annees) for p in offres)]:
        lus = P.lire_termes(termes)[1]
        mien = P.peser(monde, guerre, maison, lus)
        sien = P.peser(monde, guerre, autre, lus.inverses())
        if (mien["accepte"] and sien["accepte"] and _refus(monde, _proposition(termes, maison, autre)) is None
                and (choix is None or mien["total"] > choix[0])):
            choix = mien["total"], termes
    return None if choix is None else choix[1]


def test_une_revendication_sans_terre_reclame_l_hommage_sans_attendre_le_rapport(depart):
    """La Castille tient plus d'hommes que le Portugal, sans en tenir assez de fois plus pour demander son hommage."""
    regles = P.charger_regles()
    monde = _vieillie(depart, VIEILLE)
    par_id = R.index_des_maisons(monde)
    regles_de_guerre = G.charger_regles()
    forte, faible = (_borne_lue(monde, m, regles_de_guerre) for m in (CASTILLE, PORTUGAL))
    assert faible < forte < regles.ia_hommage_rapport_des_hommes * faible

    def demande_l_hommage(agresseur, raison, maison=CASTILLE):
        autre = PORTUGAL if maison == CASTILLE else CASTILLE
        defenseur = PORTUGAL if agresseur == CASTILLE else CASTILLE
        guerre = replace(monde.guerres[0], agresseur=agresseur, defenseur=defenseur, raison=raison)
        monde.guerres = [guerre]
        balance = P.lire_la_balance(monde, guerre, maison)
        candidats = paix_ia._candidats(monde, guerre, maison, autre, par_id, balance,
                                       lambda m: grain_libre(monde, m))
        return P.Part(hommage=True) in [termes.recoit for termes in candidats]

    sans_terre = R.Raison("revendication", "Un hommage.")
    assert demande_l_hommage(CASTILLE, sans_terre)
    # Contre-épreuves : une revendication d'une terre, une autre raison, aucune, le défenseur et le plus faible.
    assert not demande_l_hommage(CASTILLE, R.Raison("revendication", "Une terre.", cell_id=PORTUGAISE))
    assert not demande_l_hommage(CASTILLE, R.Raison("guerre_de_1400", "Une guerre."))
    assert not demande_l_hommage(CASTILLE, None)
    assert not demande_l_hommage(PORTUGAL, sans_terre)
    assert not demande_l_hommage(PORTUGAL, sans_terre, PORTUGAL)


def test_une_capitale_assiegee_n_attend_pas_le_jour_du_mois(depart):
    jours = {_jour(m, VIEILLE) for m in (PORTUGAL, CASTILLE)}
    tick = next(t for t in range(VIEILLE, VIEILLE + c.FENETRE_FLUX_TICKS) if t not in jours)
    monde = _vieillie(depart, tick, joueur=PORTUGAL)
    assert _decider(monde) == []
    _assieger_la_capitale(monde, CASTILLE, PORTUGAL)
    (proposee,) = _decider(monde)
    assert _gestes([proposee]) == [("proposer_paix", CASTILLE)]
    # Contre-épreuve : les mêmes conditions tiennent, dont les jours après une proposition refusée.
    _jouer(monde, proposee["intention"])
    _jouer(monde, _refuser(maison=PORTUGAL))
    assert monde.propositions[0].etat == "refusee" and _decider(monde) == []


def _prend(monde, maison, cid):
    """La maison prend la place de `cid` à son maître."""
    monde.armees = [G.Armee(0, maison, cid, 0, ((_maison_ia(monde, maison).cell_id or 10231, 0, 10),), 0.0, 0, siege=cid)]
    G.tomber(monde, monde.armees[0])
    monde.armees = []


def test_les_termes_choisis_sont_ceux_d_une_enumeration_independante(depart):
    sortes = set()
    for greniers, places, assiegee, tick in (
            ({}, (), None, VIEILLE),
            ({CASTILLE: 2e6}, (), None, VIEILLE),
            ({PORTUGAL: 3e7, CASTILLE: 1e5}, (), None, 450),
            ({}, ((PORTUGAL, PLACE),), None, 850),
            ({}, ((PORTUGAL, PLACE),), None, VIEILLE),
            ({PORTUGAL: 5e6, CASTILLE: 5e6}, ((CASTILLE, PORTUGAISE),), None, VIEILLE),
            ({PORTUGAL: 1e6, CASTILLE: 1e6}, ((PORTUGAL, PLACE),), None, VIEILLE),
            ({PORTUGAL: 3e7, CASTILLE: 3e7}, (), PORTUGAL, 850)):
        monde = _vieillie(depart, 10)
        for maison, cid in places:
            _prend(monde, maison, cid)
        for maison, kg in greniers.items():
            monde.greniers[maison][NOURRITURE] = kg
        if assiegee is not None:
            _assieger_la_capitale(monde, assiegee, CASTILLE if assiegee == PORTUGAL else PORTUGAL)
        for maison, autre in ((PORTUGAL, CASTILLE), (CASTILLE, PORTUGAL)):
            # Assiégée, une capitale propose chaque jour et avant l'autre : seuls ses termes se lisent alors.
            if assiegee not in (None, maison):
                continue
            monde.ticks_ecoules = _jour(maison, tick)
            attendu = _choix_lu(monde, maison, autre)
            proposees = [p for p in _decider(monde) if p["intention"]["maison"] == maison]
            assert [p["intention"]["termes"] for p in proposees] == ([] if attendu is None else [attendu]), (
                greniers, places, assiegee, tick, maison)
            if attendu is not None:
                sortes |= {(cote, champ) for cote in ("donne", "recoit") for champ, v in attendu[cote].items() if v}
                sortes |= {()} if attendu["donne"] == attendu["recoit"] else set()
    # L'échantillon couvre la paix blanche, ce qu'elle demande et ce qu'elle offre.
    assert {(), ("recoit", "grain_kg"), ("recoit", "terres")} < sortes and any(s and s[0] == "donne" for s in sortes), sortes


def test_la_paix_est_mure_des_annees_apres_la_derniere_guerre_finie(depart):
    regles = G.charger_regles()
    delai = regles.ia_annees_de_paix * c.CALENDAR_DAYS_PER_YEAR
    fin = _jour_de_paix(POMERANIE, regles) + 100

    def finie(tick, agresseur):
        return {"tick": tick, "issue": "traite", "guerre": G.Guerre(90, agresseur, MILAN, 0).en_document()}

    avant, apres = (_prete(depart, POMERANIE, tick=fin + delai + ecart) for ecart in (-1, 0))
    # Sans guerre finie, le jour dérivé de son identifiant est passé depuis longtemps.
    assert _guerre_proposee(avant, POMERANIE, regles)
    for monde in (avant, apres):
        monde.paix = [finie(fin - 50, POMERANIE), finie(fin, POMERANIE), finie(fin + 1, PORTUGAL)]
    assert _guerre_proposee(avant, POMERANIE, regles) == []
    assert _types(_guerre_proposee(apres, POMERANIE, regles)) == ["declarer_guerre", "lever_armee"]
    # La guerre finie d'un suzerain engageait aussi ses vassaux.
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = delai - 1
    par_id = R.index_des_maisons(monde)
    assert R.chaine(monde, par_id, BAR)[-1] == "grande-3"
    court = replace(regles, ia_annees_de_paix=1)
    assert ia._paix_assez_longue(monde, BAR, court, par_id)
    monde.paix = [finie(delai - 2, "grande-3")]
    assert not ia._paix_assez_longue(monde, BAR, court, par_id)


def test_l_armee_rentre_quand_la_paix_la_laisse_sans_guerre(depart):
    monde = _vieillie(depart, VIEILLE)
    regles = G.charger_regles()
    maison = _maison_ia(monde, PORTUGAL)
    _assiegeant(monde, PLACE)
    origine = maison.cell_id
    marche = copy.deepcopy(monde)
    marche.armees = [replace(marche.armees[0], cell_id=origine, siege=None, destination=(PLACE, 0))]
    for armee in (monde, marche):
        # En guerre, elle tient son siège ou poursuit sa marche.
        assert ia._propositions_des_armees(armee, maison, PORTUGAL, regles) == []
        armee.guerres = []
        (renvoi,) = ia._propositions_des_armees(armee, maison, PORTUGAL, regles)
        assert (renvoi["intention"]["type"], renvoi["raison"]["regle"]) == ("renvoyer_armee", "sans_place_a_prendre")
        _jouer(armee, renvoi["intention"])
        assert armee.armees == []


def _controler_la_paix(paix, prises, releve, monde):
    """Un traité entre deux maisons de l'IA, proposé et accepté au relevé avec leurs raisons ; une terre
    changée de main par traité ; chaque bourg pris rend compte de ses habitants."""
    traites = [p for p in paix if p["issue"] == "traite"]
    assert traites
    for traite in traites:
        proposition = traite["proposition"]
        (proposee,) = [e for e in releve if e["intention"]["type"] == "proposer_paix" and "refus" not in e
                       and (e["intention"]["maison"], e["tick"]) == (proposition["de"], proposition["tick"])]
        (acceptee,) = [e for e in releve if e["intention"]["type"] == "accepter_paix" and "refus" not in e
                       and e["intention"]["proposition"] == proposition["identifiant"]]
        assert proposee["intention"]["cible"] == proposition["a"] == acceptee["intention"]["maison"]
        assert proposee["raison"]["total"] >= 0 and proposee["raison"]["raisons"]
        assert acceptee["raison"]["total"] >= 0
        pesees, repondues = acceptee["raison"]["raisons"], proposition["reponse"]["raisons"]
        if pesees != repondues:
            # Un siège posé le même jour, avant la réponse, a fait fuir des habitants d'une terre à l'autre : les mêmes
            # règles, à un centième près.
            assert any(e["tick"] == acceptee["tick"] and e["intention"]["type"] == "assieger" and "refus" not in e
                       for e in releve)
            assert [r["regle"] for r in pesees] == [r["regle"] for r in repondues]
            assert [r["points"] for r in pesees] == pytest.approx([r["points"] for r in repondues], rel=0.01)
    cedees = [(t, terre) for t in traites for terre in t["terres"]]
    assert cedees
    # Une au moins n'est pas une place rendue : le traité donne une terre que les armes n'avaient pas prise.
    assert any((terre["cell_id"], terre["de"]) not in {(p["cell_id"], p["a"]) for p in prises} for _t, terre in cedees)
    par_id = R.index_des_maisons(monde)
    for traite, terre in cedees:
        assert terre["rangs"]
        for rang in terre["rangs"]:
            if not any(p["cell_id"] == terre["cell_id"] and p["tick"] > traite["tick"] for p in prises):
                assert R.tete_du_pays(par_id, monde.cells[terre["cell_id"]].lieux[rang].maitre) == terre["a"]
    assert prises
    for prise in prises:
        siege = prise["siege"]
        fuyards = sum(n for _cid, _rang, n in siege["refuges"])
        assert fuyards == siege["fuyards"]
        assert (siege["habitants"] + siege["naissances"] - siege["morts"] - siege["leves"] - fuyards
                == siege["restent"])
        assert 2 * siege["restent"] > siege["habitants"]


JOURS_DE_LA_PAIX = 500


@pytest.mark.longue
def test_une_guerre_entre_deux_pays_de_l_ia_finit_seule_par_un_traite(monkeypatch):
    """Graine 0, IA active, sans joueur : des guerres finissent par un traité que l'IA propose et accepte par
    les gestes du joueur, une terre change de main, et le relevé rejoué donne le même monde."""
    from sim import __main__ as cli
    resume, monde = cli._simulate(JOURS_DE_LA_PAIX, 0, ia=True)
    releve = resume["ia"]["releve"]
    print([(p["tick"], p["issue"], p["guerre"]["agresseur"], p["guerre"]["defenseur"], p["terres"])
           for p in monde.paix], flush=True)
    _controler_la_paix(monde.paix, monde.prises, releve, monde)
    # Contre-épreuves : un monde sans paix, une prise au compte faussé, et une réponse qui pèse autrement, ne passent pas.
    faussees, autrement = copy.deepcopy(monde.prises), copy.deepcopy(monde.paix)
    faussees[0]["siege"]["morts"] += 1
    next(p for p in autrement if p["issue"] == "traite")["proposition"]["reponse"]["raisons"][0]["points"] -= 1
    for paix, prises in (([], monde.prises), (monde.paix, faussees), (autrement, monde.prises)):
        with pytest.raises(AssertionError):
            _controler_la_paix(paix, prises, releve, monde)
    par_tick = {}
    for entree in releve:
        if "refus" not in entree:
            par_tick.setdefault(entree["tick"], []).append(entree["intention"])

    def joueur(m, _releve, maisons=None):
        for intention in par_tick.get(m.ticks_ecoules, ()):
            recevoir_intention(m, copy.deepcopy(intention))

    monkeypatch.setattr(cli, "jouer_ia", joueur)
    _, rejoue = cli._simulate(JOURS_DE_LA_PAIX, 0, ia=True)
    egaux = json.dumps(rejoue.to_dict(), sort_keys=True) == json.dumps(monde.to_dict(), sort_keys=True)
    assert egaux
