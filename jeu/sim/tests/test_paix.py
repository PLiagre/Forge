"""La paix (`sim/paix.py`, `data/paix.toml`) : les données, les trois gestes, la signature et la fin des guerres.

- Les termes : une terre change de main (maîtres, routes, bâtiments, et la ville avec son bourg seul), la
  rançon voyage en convoi du grenier au grenier sans qu'un kilo se crée, l'hommage lie sans ôter le pays,
  la trêve se pose et les sièges se lèvent.
- Les fins sans traité : la conquête le jour d'une chute, l'épuisement au jour dit.
- La pesée : chaque raison contre une lecture du monde faite ici.
- Le service : le joueur traite pour sa maison, `/guerres` et `/guerres/paix`.

La guerre de 1400 entre le Portugal et la Castille sert de terrain : deux maisons sans suzerain, des terres
à plusieurs seigneurs.
"""
import copy
import json
import math
import random
import tomllib
from dataclasses import replace
from types import SimpleNamespace

import pytest

import sim.constants as c
from sim import batiments as B, engine, guerre as G, ia, paix as P, prelevement, raisons as R
from sim.intentions import IntentionRefusee, grain_libre, recevoir_intention
from sim.model import ecrire_maitre
from sim.tests.test_guerre import _borne_lue, _illisible, _refus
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


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("traite", "treve_annees_minimum"), 0, "entier au moins égal à 1"),
    (("traite", "treve_annees_minimum"), 21, "au plus traite.treve_annees_maximum"),
    (("traite", "treve_annees_maximum"), 2.5, "entier au moins égal à 1"),
    (("traite", "proposition_jours"), True, "entier au moins égal à 1"),
    (("epuisement", "jours_sans_avancer"), 0, "entier au moins égal à 1"),
    (("epuisement", "treve_annees"), 0, "entier au moins égal à 1"),
    (("poids", "guerre_en_cours"), 30, "guerre_en_cours"),
    (("poids", "place"), -1, "poids.place"),
    (("poids", "grain"), math.inf, "nombre fini"),
    (("poids", "hommage"), True, "nombre fini"),
    (("poids", "places_maximum"), 0, "entier au moins égal à 1"),
    (("poids", "gloire"), 3, "champs"),
    (("butin", "kg"), 3, "section inconnue"),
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
        assert refus == f"une trêve vous lie à cette maison jusqu'au jour 1 de {c.ANNEE_INITIALE + 5}"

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


def test_le_refus_garde_la_proposition_et_l_avis_de_qui_repond(depart):
    termes = _termes(donne=_part([PORTUGAISE]))
    for joueur in (None, CASTILLE):
        monde = _proposee(depart, termes)
        monde.maison_du_joueur = joueur
        guerre = P.guerre_directe(monde, PORTUGAL, CASTILLE)
        attendu = P.peser(monde, guerre, CASTILLE, P.lire_termes(termes)[1].inverses())
        _jouer(monde, _refuser())
        (proposition,) = monde.propositions
        assert proposition.etat == "refusee" and (PORTUGAL, CASTILLE) in _guerres(monde) and not monde.treves[2:]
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
    assert all(avancees[g.identifiant]["s_epuise_le"] == c.date_de_tick(attendues[g.agresseur, g.defenseur] + 730)
               for g in monde.guerres)
    assert _au_jour(monde, 729) == toutes
    assert _au_jour(monde, 730) == {(PORTUGAL, CASTILLE), (MILAN, FLORENCE)}
    assert [(p["issue"], p["tick"], p["proposition"], p["terres"]) for p in monde.paix] == [
        ("epuisement", 730, None, [])] * (len(toutes) - 2)
    treve = monde.treves[-1]
    assert (treve.fin, treve.raison.regle) == (730 + 3 * c.CALENDAR_DAYS_PER_YEAR, "guerre_epuisee")
    assert not _illisible(treve.raison.texte) and monde.paix[-1]["treve"] == treve.en_document()
    assert (PORTUGAL, CASTILLE) in _au_jour(monde, 1129)
    assert _au_jour(monde, 1130) == {(MILAN, FLORENCE)}
    assert _au_jour(monde, 1229) == {(MILAN, FLORENCE)}
    assert _au_jour(monde, 1230) == set()
    assert len({t.identifiant for t in monde.treves}) == len(monde.treves)
    # Le numéro d'une guerre finie ne se reprend pas.
    neuve = copy.deepcopy(monde)
    assert G.declarer(neuve, MOREE, VENISE).identifiant == max(g.identifiant for g in depart.guerres) + 1
    neuve = copy.deepcopy(monde)
    neuve.paix = []
    assert G.declarer(neuve, MOREE, VENISE).identifiant == 0


def test_le_tick_eteint_la_guerre_epuisee(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 729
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
        poids = tomllib.load(fichier)["poids"]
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

    def attendu(recues=(), cedees=(), grain_recu=0, grain_verse=0, hommage_recu=False, hommage_rendu=False):
        points = {"guerre_en_cours": poids["guerre_en_cours"],
                  "sans_avancer": poids["sans_avancer_par_an"] * 200 / c.CALENDAR_DAYS_PER_YEAR,
                  "hommes": poids["hommes"] * (siens - miens) / (siens + miens),
                  "grenier": poids["grenier"] * (1 - 1000 / reserve),
                  "places_perdues": poids["place"], "places_prises": poids["place"]}
        for regle, cellules, pays, signe in (("terres_recues", recues, CASTILLE, 1),
                                             ("terres_cedees", cedees, PORTUGAL, -1)):
            if cellules:
                points[regle] = signe * (poids["terre"] * len(cellules)
                                         + poids["part_du_pays"] * _habitants(monde, pays, cellules) / habitants)
        for regle, kg, signe in (("grain_recu", grain_recu, 1), ("grain_verse", grain_verse, -1)):
            if kg:
                points[regle] = signe * min(poids["grain"] * kg / reserve, poids["grain_maximum"])
        for regle, prete, signe in (("hommage_recu", hommage_recu, 1), ("hommage_rendu", hommage_rendu, -1)):
            if prete:
                points[regle] = signe * poids["hommage"]
        return points

    def lu(termes):
        pesee = P.peser(monde, guerre, PORTUGAL, termes)
        assert pesee["total"] == pytest.approx(sum(r["points"] for r in pesee["raisons"]))
        assert pesee["accepte"] is (pesee["total"] >= 0)
        assert not [r["texte"] for r in pesee["raisons"] if _illisible(r["texte"], PORTUGAL, CASTILLE)]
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
    assert lu(_lus())[1]["places_perdues"] == poids["places_maximum"] * poids["place"]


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
        assert devis["avis"]["raisons"] and devis["le_mien"]["raisons"]
        assert [t["cell_id"] for t in devis["terres_cedables"]["cible"]] == cedables
        assert 10231 not in [t["cell_id"] for t in devis["terres_cedables"]["maison"]]
        assert devis["grain_libre_kg"].keys() == {"maison", "cible"}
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
