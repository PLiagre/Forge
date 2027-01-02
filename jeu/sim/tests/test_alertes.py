"""Les alertes et les nouvelles d'une maison (`sim/alertes.py`, `GET /alertes`).

- Une alerte naît avec sa cause, la nomme et mène à son lieu ; elle se tait dès que la cause cesse. Ce que la maison
  tranche mène à sa décision, et ce qui tient à un pays, à la page de ce pays.
- La guerre et la famine se signalent aussi chez les vassaux ; le grain, les chantiers et les siens, chez la maison seule.
- Une nouvelle est un fait daté que le monde garde ; aucun texte ne montre un identifiant.
- Lire ne change pas le monde.
"""
import copy
from dataclasses import replace
import json
from pathlib import Path
import re
import tomllib

import pytest

import sim.constants as c
from sim import complot as K
from sim import (alertes as A, batiments as B, biens as BI, cite as C, conseil as CS, dette as DE, diplomatie as D, empire as EM, evenements as E, famille as FA, famille_vie as V,
                 foncier as FO, gages as GA, guerre as G, intrigue as IN, mariage as M, monnaie as MO, negoce as N, ordres as O, paix as P, papes as PP, peste as X, phrases as F,
                 quartiers as Q, rencontres as R, vassalite as VA)
from sim.model import ecrire_maitre, ecrire_stock_marchandise
from sim.noms import noms_depuis_monde
from sim.pages import document_des_decisions, noms_des_pages
from sim.raisons import REGLE_REVENDICATION, Raison, Revendication
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_complot import BONNE, _poser_un_complot
from sim.tests.test_famille_vie import AMEDEE, JEANNE, MARIE, _changer, _conseil_complet, _ne
from sim.tests.test_monde import requete_service
from sim.tests.test_rencontres import FLORENCE, MILAN, _face_a_face
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE
SAVOIE, FRANCE, CHAMBERY, PARIS = "grande-12", "grande-3", 10433, 10322
BOURGOGNE, GENES, BAVIERE, GENEVE, AUTRICHE, BOHEME = "grande-27", "institution-16", "grande-38", "grande-71", "grande-30", "grande-9"
LYON, TERRE_DE_GENEVE, AOSTE = 10424, 10434, 10444
# Un vassal de la Savoie, et un du roi de France, aux portes de Chambéry.
MOUDON, GRENOBLE = "plausible-10445-5", "plausible-10433-1"
GRUYERE = "vassal-3"
JOUR = 60
FIGEE = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/alertes-savoie.json"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def noms(depart):
    return noms_depuis_monde(depart)


def _calme(depart):
    """La Savoie au soixantième jour, le grenier et les lieux pleins : rien ne réclame personne."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    monde.greniers[SAVOIE][NOURRITURE] = 1e6
    for _cle, lieu in A._Releve(monde, SAVOIE, None, {}).a_moi():
        ecrire_stock_marchandise(lieu, NOURRITURE, lieu.population * 200.0)
    # Les siens ne réclament rien : des parents tiennent le conseil, et héritent à défaut d'un fils.
    _conseil_complet(monde, SAVOIE, FA.HOMME)
    return monde


@pytest.fixture
def calme(depart):
    return _calme(depart)


def _alertes(monde, noms, maison=SAVOIE):
    return {alerte["sorte"]: alerte for alerte in A.document_des_alertes(monde, maison, noms)["alertes"]}


def _lieu_d_un_vassal(monde):
    """La première terre dont le bourg est à un vassal de la Savoie, et ce vassal."""
    releve = A._Releve(monde, SAVOIE, None, {})
    return next((cid, lieu.maitre) for (cid, rang), lieu in sorted(releve.lieux.items()) if rang == 0 and lieu.maitre != SAVOIE)


# ---------- Une cause, son alerte, et la fin de la cause ----------

def _guerre(monde, debut=JOUR - 5):
    monde.guerres = [*monde.guerres, G.Guerre(90, FRANCE, SAVOIE, debut)]


def _armee(monde, **champs):
    ici = {"identifiant": 7, "maison": FRANCE, "cell_id": PARIS, "rang": 0, "effectifs": ((PARIS, 0, 1200),), "vivres_kg": 1e5, "debut": 50}
    monde.armees = [*monde.armees, G.Armee(**ici | champs)]


def _en_marche(monde):
    _guerre(monde)
    route = G.chemin(monde, PARIS, CHAMBERY)
    _armee(monde, destination=(CHAMBERY, 0), route=route)


def _assiegee(monde):
    _guerre(monde)
    cid, vassal = _lieu_d_un_vassal(monde)
    _armee(monde, cell_id=cid, siege=cid)
    monde.sieges = {cid: G.Siege(cid, FRANCE, vassal, JOUR - 12, 900)}


def _affamee(monde, jours=23):
    monde.cells[CHAMBERY].lieux[0].duree_faim_ticks = jours


def _a_court(monde):
    lieu = monde.cells[CHAMBERY].lieux[0]
    ecrire_stock_marchandise(lieu, NOURRITURE, lieu.population * c.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK * 12.5)


def _en_feu(monde):
    lots = sorted(C.lire_cite(monde, CHAMBERY).maisons)[:3]
    monde.quartiers = {CHAMBERY: Q.Quartiers(incendies=(Q.Incendie(JOUR - 2, lots[0], tuple(lots), 2, 100.0),))}


def _malade(monde, fin=JOUR + 20):
    place = Q.site_de(CHAMBERY).document["eau"]["nom"]
    monde.quartiers = {CHAMBERY: Q.Quartiers(fievres=(Q.Fievre(JOUR - 20, fin, place, (), 863, 43),))}


def _pestiferee(monde, malade=CHAMBERY):
    """La peste, depuis vingt jours, dans cette terre seule."""
    monde.ticks_ecoules = JOUR - 20
    monde.peste = X.Peste(prochaine=0, vagues=1, debut=JOUR - 20)
    X._coucher(monde, malade, None, None)
    monde.ticks_ecoules = JOUR


def _chantier(monde, arret="sans_grain", usage="forge"):
    ouverts = {x.lot for x in C.lire_cite(monde, CHAMBERY).cite.chantiers}
    lot = next(l for l in C.lots_nus(C.lire_cite(monde, CHAMBERY)) if l not in ouverts)
    C.ouvrir(monde, SAVOIE, CHAMBERY, C.MAISON, lot, usage)
    cite = monde.cites[CHAMBERY]
    monde.cites = {**monde.cites, CHAMBERY: replace(cite, chantiers=(*cite.chantiers[:-1], replace(cite.chantiers[-1], arret=arret)))}


def _grenier_a_sec(monde):
    monde.greniers[SAVOIE][NOURRITURE] = 0.0


def _evenement(monde):
    monde.evenements = {SAVOIE: {"identifiant": "famine", "ouvert": JOUR, "lieux": [[CHAMBERY, 0]]}}


def _offre(monde):
    _guerre(monde, debut=1)
    termes = P.Termes(P.Part(), P.Part(), 5)
    monde.propositions = [P.Proposition(0, 90, FRANCE, SAVOIE, termes, JOUR - 3)]


def _prise(monde, de, a):
    monde.prises = [{"tick": JOUR - 4, "cell_id": CHAMBERY, "de": de, "a": a, "armee": 7, "rangs": [0], "siege": None}]


def _grange(monde, fin=JOUR - 1):
    monde.batiments_de_province = [B.BatimentDeProvince(0, "grange", CHAMBERY, SAVOIE, 400, 400, False, 20, fin)]


def _geneve_au_pays(monde):
    """Toute la terre de Genève passe à la Savoie : les buts de sa première mission sont atteints."""
    for lieu in monde.cells[10434].lieux:
        ecrire_maitre(lieu, SAVOIE)


def _demande(monde, sorte, de=BOURGOGNE, guerre=None, etat=D.EN_ATTENTE):
    monde.demandes = [*monde.demandes, D.Demande(len(monde.demandes), sorte, de, SAVOIE, JOUR - 2, guerre, etat)]


def _appelee(monde, ennemi=MILAN):
    """La Bourgogne, qu'on attaque, appelle la Savoie."""
    monde.guerres = [*monde.guerres, G.Guerre(91, ennemi, BOURGOGNE, JOUR - 2)]
    _demande(monde, D.APPEL, guerre=91)


def _convoitee(monde, par=GENES):
    """Un pays plus fort et tout proche tient une revendication : rien ne le retient plus."""
    raison = Raison(REGLE_REVENDICATION, "Il réclame Chambéry.", "Chambéry", depuis=1400)
    monde.revendications = [*monde.revendications, Revendication(par, SAVOIE, raison)]


def _trahie(monde, cause=D.FIN_ROMPUE, sorte=D.ALLIANCE, maisons=(BOURGOGNE, SAVOIE)):
    monde.alliances_finies = [{"maisons": list(maisons), "sorte": sorte, "debut": 0, "fin": JOUR - 5, "cause": cause, "par": maisons[0]}]


def _comblee(monde):
    """La France, qui ne lui avait jamais rien offert, envoie un cadeau."""
    monde.ticks_ecoules = JOUR - 3
    D._retenir(monde, [(SAVOIE, FRANCE, D.CADEAU)])
    monde.ticks_ecoules = JOUR


def _endettee(monde, retard=2):
    """Les intérêts de Lyon attendent depuis deux mois."""
    monde.dettes.prets = [DE.Pret(0, SAVOIE, LYON, 3000.0, 0.08, 10, JOUR + 3000, retard)]


def _terre_offerte(monde, etat=D.EN_ATTENTE):
    """Le comte de Genève propose sa terre à la Savoie."""
    terre = {"cell_id": TERRE_DE_GENEVE, "florins": 24_000, "rachat": False}
    monde.demandes = [*monde.demandes, D.Demande(len(monde.demandes), FO.VENTE, GENEVE, SAVOIE, JOUR - 2, None, etat, terre=terre)]


def _engagee(monde, a=MILAN):
    """Le dernier lieu d'Aoste, engagé depuis l'hiver : la Savoie peut le reprendre."""
    lieu = monde.cells[AOSTE].lieux[-1]
    monde.foncier.gages = [FO.Gage(0, AOSTE, tuple(G.transmettre(monde, AOSTE, lieu.maitre, a, (lieu.rang,))), SAVOIE, a, 900, 20, 7000)]


def _revoltee(monde, vassal=MOUDON):
    """Le seigneur de Moudon ne reconnaît plus la Savoie depuis trois jours."""
    VA._ecrire(monde, vassal, refuse=0, revolte=JOUR - 3)


def _refusee(monde, vassal=MOUDON):
    VA._ecrire(monde, vassal, refuse=JOUR - 3)


def _calmee(monde, vassal=MOUDON):
    VA._ecrire(monde, vassal, refuse=None, revolte=None)


def _mecontente(monde, etat=O.MECONTENT):
    """Les villes de Savoie, jugées mécontentes il y a trois jours."""
    monde.ordres.etats = {**monde.ordres.etats, SAVOIE: {} if etat is None else {O.VILLES: (etat, JOUR - 3)}}


def _hommage_offert(monde, etat=D.EN_ATTENTE):
    """Le seigneur de Grenoble, révolté contre le roi de France, offre son hommage à la Savoie."""
    VA._ecrire(monde, GRENOBLE, refuse=0, revolte=0)
    _demande(monde, VA.HOMMAGE, GRENOBLE, etat=etat)


def _sel_cher(monde, fois=2.0, sortie=N.INTERDITE):
    """Le sel vaut tant de fois son prix d'habitude en Savoie ; la Bourgogne, d'où il vient, en règle la sortie."""
    k = BI.charger_regles().rang["sel"]
    for cid in (CHAMBERY, TERRE_DE_GENEVE, AOSTE):
        etal = monde.biens.etals[cid]
        etal.prix[k] = etal.habituels[k] * fois
    N.regler_la_sortie(monde, BOURGOGNE, "sel", sortie)


def _intrigue_finie(monde, issue, quand=JOUR - 2):
    """L'homme envoyé à Milan y est, ou y a été pris."""
    monde.intrigues.faits = [*monde.intrigues.faits, {"tick": quand, "maison": SAVOIE, "cible": MILAN, "sorte": IN.HOMME, "issue": issue}]


def _sans(champ, vide):
    return lambda monde: setattr(monde, champ, vide)


def _sans_heritier(monde):
    """Les parents mâles d'Amédée sont morts : personne ne reprendrait la maison."""
    for rang in range(len(FA.regles_de_la_famille()["conseil"])):
        _changer(monde, f"personne-parent-{rang}", mort=JOUR - 1)


def _malade_le_chef(monde):
    _changer(monde, AMEDEE, mal="fievre", mal_depuis=JOUR - 12)


def _charge_vide(monde):
    del monde.famille.conseils[SAVOIE]["chancelier"]


def _mariage_demande(monde, etat=D.EN_ATTENTE):
    """La France demande la sœur cadette du comte pour l'un de ses fils."""
    monde.famille.demandes = [FA.DemandeDeMariage(0, FRANCE, SAVOIE, "personne-louis", JEANNE, None, JOUR - 2, etat)]


def _en_deuil(monde):
    V.mourir(monde, JEANNE, "flux")


def _trone_vide(monde, appuis=()):
    """L'empereur est déposé depuis vingt jours, l'Autriche veut sa couronne, et les électeurs votent dans trente."""
    monde.empire.empereur = monde.empire.personne = None
    monde.empire.election = EM.Election(JOUR - 20, JOUR + 30, EM.DEPOSITION, {AUTRICHE: JOUR - 10}, dict(appuis))


def _concile(monde, reponses=()):
    monde.eglise.concile = PP.Concile("pise", JOUR - 10, JOUR + 200, dict(reponses))


def _elu(monde):
    """Les électeurs ont choisi le duc d'Autriche, avant-hier."""
    EM.noter(monde.empire, JOUR - 2, EM.ELU, AUTRICHE, personne=FA.chef_de(monde, AUTRICHE).id, voix=5)


def _nee(monde):
    """Une fille naît au comte : la maison n'en a pas plus d'héritier."""
    _ne(monde, "personne-nouvelle-nee", 0, sexe=FA.FEMME, pere=AMEDEE, mere=MARIE, prenom="Anne", nom="Anne de Savoie")
    monde.famille.chronique.append({"tick": monde.ticks_ecoules, "sorte": V.NAISSANCE, "maison": SAVOIE,
                                    "personne": "personne-nouvelle-nee", "autre": MARIE})


def _comploter(monde):
    """Deux signes trahissent Bonne : on sait qu'elle en veut à Amédée."""
    _poser_un_complot(monde, K.TUER, BONNE, AMEDEE, signes=2)


CAUSES = [
    ("siege", _assiegee, _sans("sieges", {})),
    ("attaque", _en_marche, _sans("armees", [])),
    ("famine", _affamee, lambda monde: _affamee(monde, 0)),
    ("reserve", _a_court, lambda monde: ecrire_stock_marchandise(monde.cells[CHAMBERY].lieux[0], NOURRITURE, 1e8)),
    ("incendie", _en_feu, lambda monde: setattr(monde, "ticks_ecoules", JOUR + 9)),
    ("peste", _pestiferee, lambda monde: setattr(monde, "ticks_ecoules", JOUR + 70)),
    ("fievre", _malade, lambda monde: _malade(monde, JOUR)),
    ("guerre", _guerre, lambda monde: setattr(monde, "ticks_ecoules", JOUR + 26)),
    ("appel", _appelee, _sans("demandes", [])),
    ("pacte", lambda monde: _demande(monde, D.ALLIANCE), lambda monde: (_sans("demandes", [])(monde), _demande(monde, D.ALLIANCE, etat=D.REFUSEE))),
    ("menace", _convoitee, _sans("revendications", [])),
    ("revolte", _revoltee, _calmee),
    ("refus", _refusee, _calmee),
    ("ordre", _mecontente, lambda monde: _mecontente(monde, None)),
    ("hommage", _hommage_offert, lambda monde: (_sans("demandes", [])(monde), _hommage_offert(monde, D.REFUSEE))),
    ("dette", _endettee, lambda monde: _endettee(monde, 0)),
    ("terre", _terre_offerte, lambda monde: (_sans("demandes", [])(monde), _terre_offerte(monde, etat=D.REFUSEE))),
    ("cherte", _sel_cher, lambda monde: _sel_cher(monde, 1.4)),
    ("rupture", _trahie, lambda monde: setattr(monde, "ticks_ecoules", JOUR + 26)),
    ("cadeau", _comblee, lambda monde: setattr(monde, "ticks_ecoules", JOUR + 8)),
    ("perte", lambda monde: _prise(monde, SAVOIE, FRANCE), _sans("prises", [])),
    ("prise", lambda monde: _prise(monde, FRANCE, SAVOIE), lambda monde: setattr(monde, "ticks_ecoules", JOUR + 7)),
    ("evenement", _evenement, _sans("evenements", {})),
    ("complot", _comploter, lambda monde: setattr(monde.cour, "complots", {})),
    ("vivres", lambda monde: _armee(monde, maison=SAVOIE, cell_id=CHAMBERY, vivres_kg=1200 * 2.5 * 3), _sans("armees", [])),
    ("grenier", _grenier_a_sec, lambda monde: monde.greniers[SAVOIE].update({NOURRITURE: 1e6})),
    ("chantier", _chantier, lambda monde: monde.cites.update({CHAMBERY: replace(monde.cites[CHAMBERY], chantiers=())})),
    ("offre", _offre, _sans("propositions", [])),
    ("acheve", _grange, lambda monde: _grange(monde, JOUR - 10)),
    ("mission", _geneve_au_pays, lambda monde: setattr(monde, "missions", {SAVOIE: {"geneve": JOUR}})),
    ("sans_heritier", _sans_heritier, lambda monde: _ne(monde, "personne-fils", 0, pere=AMEDEE)),
    ("maladie", _malade_le_chef, lambda monde: _changer(monde, AMEDEE, mal=None, mal_depuis=None)),
    ("conseil", _charge_vide, lambda monde: monde.famille.conseils[SAVOIE].update(
        chancelier={"personne": "personne-parent-1", "depuis": 0})),
    ("mariage", _mariage_demande, lambda monde: _mariage_demande(monde, D.REFUSEE)),
    ("agent", lambda monde: _intrigue_finie(monde, IN.DECOUVERTE), lambda monde: setattr(monde, "ticks_ecoules", JOUR + 28)),
    ("intrigue", lambda monde: _intrigue_finie(monde, IN.REUSSIE), lambda monde: setattr(monde, "ticks_ecoules", JOUR + 28)),
    ("deuil", _en_deuil, lambda monde: setattr(monde, "ticks_ecoules", JOUR + 10)),
    ("excommunie", lambda monde: PP._excommunier(monde, SAVOIE, PP.COLERE), lambda monde: setattr(monde.eglise, "excommunies", {})),
    ("election", _trone_vide, lambda monde: _trone_vide(monde, {SAVOIE: AUTRICHE})),
    ("titre", lambda monde: EM.elever(monde, SAVOIE, EM.DUC, BOHEME), lambda monde: setattr(monde, "ticks_ecoules", JOUR + 30)),
    ("empereur", _elu, lambda monde: setattr(monde, "ticks_ecoules", JOUR + 28)),
    ("concile", _concile, lambda monde: _concile(monde, {SAVOIE: False})),
    ("naissance", _nee, lambda monde: setattr(monde, "ticks_ecoules", JOUR + 10)),
]


@pytest.mark.parametrize("sorte, poser, lever", CAUSES, ids=[cause[0] for cause in CAUSES])
def test_une_alerte_nait_avec_sa_cause_et_se_tait_avec_elle(calme, noms, sorte, poser, lever):
    assert _alertes(calme, noms) == {}
    poser(calme)
    alerte = _alertes(calme, noms)[sorte]
    assert alerte["nombre"] == len(alerte["cas"]) == 1 and alerte["gravite"] == A.charger_regles().sortes[sorte]["gravite"]
    (cas,) = alerte["cas"]
    # Le lieu mène quelque part : la cellule et le rang existent.
    assert cas["cell_id"] in calme.cells and any(l.rang == cas["rang"] for l in calme.cells[cas["cell_id"]].lieux)
    assert cas["dit"] and cas["lieu"] and cas["mesure"]
    assert not re.search(r"grande-|plausible-|institution-|_|None|\{", cas["dit"] + cas["lieu"] + cas["mesure"]), cas
    # Où mène l'alerte existe : la décision attend, ou la page se sert.
    decisions = [d["cle"] for d in document_des_decisions(calme, SAVOIE, noms=noms)["decisions"]]
    ou = cas.get("vers") or {"ou": None, "quoi": None}
    assert (ou["ou"] == "decision") == (sorte in ("evenement", "offre", "appel", "pacte", "terre", "revolte", "hommage", "mariage", "excommunie", "election", "concile"))
    assert (ou["ou"] == "page") == (sorte in ("menace", "rupture", "cadeau", "dette", "cherte", "mission", "refus",
                                                   "ordre", "sans_heritier", "maladie", "conseil", "deuil", "naissance", "agent", "intrigue", "titre", "empereur",
                                                   "complot"))
    assert ou["quoi"] in {"decision": decisions, "page": noms_des_pages(), "volet": ("diplomatie",), None: (None,)}[ou["ou"]]
    lever(calme)
    assert sorte not in _alertes(calme, noms)


def test_une_cherte_dit_de_combien_et_ce_qui_retient_le_bien(calme, noms):
    """Une sortie interdite, puis taxée, une guerre qui ferme la route ; et, quand rien de neuf ne retient le bien, qu'il en reste peu."""
    def dite(maison=SAVOIE):
        (cas,) = _alertes(calme, noms, maison)["cherte"]["cas"]
        assert (cas["lieu"], cas["mesure"], cas["cle"]) == ("Sel", "+100 %", "cherte:sel") and cas["vers"] == {"ou": "page", "quoi": "commerce", "sujet": None}
        return cas["dit"]

    _sel_cher(calme)
    assert dite() == "Le sel, +100 % : la Bourgogne en interdit la sortie"
    _sel_cher(calme, sortie="gabelle")
    assert dite() == "Le sel, +100 % : la Bourgogne en taxe la sortie"
    # La gabelle du roi de France est de toujours : elle n'explique pas un prix qui monte.
    _sel_cher(calme, sortie=N.LIBRE)
    assert dite() == "Le sel, +100 % : il en reste peu"
    paix, calme.guerres = calme.guerres, [*calme.guerres, G.Guerre(91, BOURGOGNE, SAVOIE, 0)]
    assert dite() == "Le sel, +100 % : votre guerre contre la Bourgogne ferme la route"
    calme.guerres = paix
    # Un seigneur ne règle aucune frontière : personne ne l'en prévient.
    assert "cherte" not in _alertes(calme, noms, MOUDON)


def test_les_alertes_couvrent_toutes_les_sortes_du_fichier():
    """La bataille, la victoire et la défaite se jouent dans une vraie rencontre ; la paix et l'alliance jurée ne sont que des
    nouvelles."""
    assert {cause[0] for cause in CAUSES} | {"bataille", "victoire", "defaite", "paix", "alliance"} == set(A.SORTES)


def test_ce_qu_une_alerte_mesure(calme, noms):
    _en_marche(calme)
    _affamee(calme)
    _chantier(calme)
    lues = _alertes(calme, noms)
    jours = max(1, -(-G.km_de_marche(calme, calme.armees[0], calme.armees[0].route) // G.charger_regles().vitesse_marche_km_par_jour))
    assert lues["attaque"]["cas"][0]["mesure"] == f"{jours:.0f} jours" and "1 200 hommes de la France" in lues["attaque"]["cas"][0]["dit"].replace("\u202f", " ").replace("\xa0", " ")
    assert (lues["famine"]["cas"][0]["mesure"], lues["famine"]["cas"][0]["depuis"]) == ("23 jours", JOUR - 23)
    assert (lues["chantier"]["cas"][0]["lieu"], lues["chantier"]["cas"][0]["mesure"]) == ("Forge, Chambéry", "sans grain")
    # Un lieu qui meurt de faim n'est pas signalé une seconde fois pour sa réserve.
    ecrire_stock_marchandise(calme.cells[CHAMBERY].lieux[0], NOURRITURE, 0.0)
    assert "reserve" not in _alertes(calme, noms)
    # De la plus grave à la moins grave.
    gravites = [A.GRAVITES.index(a["gravite"]) for a in A.document_des_alertes(calme, SAVOIE, noms)["alertes"]]
    assert gravites == sorted(gravites) and len(set(gravites)) > 1


def test_un_pays_que_plus_rien_ne_retient_menace_et_un_allie_le_retient(calme, noms):
    """L'alerte suit ce que lit l'IA : le même pays se tait quand une retenue revient."""
    _convoitee(calme)
    (cas,) = _alertes(calme, noms)["menace"]["cas"]
    hommes = G.ecrire_nombre(D.Lecture(calme).hommes(GENES), 0)
    assert (cas["dit"], cas["vers"]) == (f"Rien ne retient Gênes de vous attaquer : {hommes} hommes", {"ou": "page", "quoi": "pays", "sujet": GENES})
    calme.alliances = [*calme.alliances, D.Alliance(*sorted((GENES, SAVOIE)), D.ALLIANCE, JOUR)]
    assert "menace" not in _alertes(calme, noms)


def test_l_allie_qui_entre_en_guerre_contre_nous_se_signale_et_le_notre_non(calme, noms):
    """Une guerre de l'année d'avant ne se signale plus ; l'allié que l'ennemi vient de gagner, si."""
    calme.ticks_ecoules = 500
    calme.guerres = [G.Guerre(90, FRANCE, SAVOIE, 100, None, ((GENES, FRANCE, 495), (BOURGOGNE, SAVOIE, 495)))]
    (cas,) = _alertes(calme, noms)["guerre"]["cas"]
    assert (cas["dit"], cas["mesure"], cas["guerre"]) == ("Gênes entre en guerre contre vous", "il y a 5 jours", 90)
    # Vue de la France, c'est la Bourgogne qui entre.
    assert [x["dit"] for x in _alertes(calme, noms, FRANCE)["guerre"]["cas"]] == ["La Bourgogne entre en guerre contre vous"]


@pytest.mark.parametrize("cause, sorte, dit, aux_autres", [
    (D.FIN_ROMPUE, D.ALLIANCE, "La Bourgogne rompt son alliance avec vous", "La Bourgogne rompt son alliance avec la Savoie"),
    (D.FIN_ROMPUE, D.GARANTIE, "La Bourgogne ne vous défend plus", "La Bourgogne ne défend plus la Savoie"),
    (D.FIN_REFUS, D.ALLIANCE, "La Bourgogne refuse de se battre à vos côtés", "La Bourgogne refuse de se battre aux côtés de la Savoie"),
    (D.FIN_RETRAIT, D.ALLIANCE, "La Bourgogne cesse de se battre à vos côtés", "La Bourgogne cesse de se battre aux côtés de la Savoie"),
])
def test_une_parole_reprise_se_dit_a_qui_la_perd_et_aux_autres(calme, noms, cause, sorte, dit, aux_autres):
    _trahie(calme, cause, sorte)
    assert _alertes(calme, noms)["rupture"]["cas"][0]["dit"] == dit
    # Celui qui l'a reprise n'est pas prévenu de son propre geste ; une promesse que les faits ont défaite n'accuse personne.
    assert "rupture" not in _alertes(calme, noms, BOURGOGNE)
    (nouvelle,) = [n for n in A.document_des_alertes(calme, FRANCE, noms)["nouvelles"] if n["sorte"] == "rupture"]
    assert nouvelle["dit"] == aux_autres
    calme.alliances_finies = [{**calme.alliances_finies[0], "cause": D.FIN_HOMMAGE, "par": None}]
    assert "rupture" not in _alertes(calme, noms)


def test_un_vassal_revolte_mene_a_sa_page_quand_il_n_y_a_plus_rien_a_trancher(calme, noms):
    """Les premiers jours, l'alerte ouvre la décision ; dès qu'il offre son hommage ailleurs, elle mène à sa page."""
    _revoltee(calme)
    (cas,) = _alertes(calme, noms)["revolte"]["cas"]
    assert cas["vers"] == {"ou": "decision", "quoi": f"revolte:{MOUDON}:{JOUR - 3}", "sujet": None}
    calme.ticks_ecoules = JOUR - 3 + VA.charger_regles().revolte["jours_avant_l_offre"]
    (cas,) = _alertes(calme, noms)["revolte"]["cas"]
    assert cas["vers"] == {"ou": "page", "quoi": "vassal", "sujet": MOUDON}
    # Son suzerain seul s'en alarme ; les autres pays le lisent dans les nouvelles.
    assert "revolte" not in _alertes(calme, noms, FRANCE)
    assert [(n["tick"], n["chez_vous"]) for n in A.document_des_alertes(calme, FRANCE, noms)["nouvelles"] if n["sorte"] == "revolte"] == [(JOUR - 3, False)]


def test_un_compte_nul_se_dit_en_mots(calme, noms):
    """Ce qui commence ce matin, ce qui est vide et ce qui finit aujourd'hui se disent avec des mots, jamais « 0 jour »."""
    _guerre(calme, debut=JOUR)
    cid, vassal = _lieu_d_un_vassal(calme)
    _armee(calme, cell_id=cid, siege=cid)
    calme.sieges = {cid: G.Siege(cid, FRANCE, vassal, JOUR, 900)}
    _armee(calme, identifiant=8, maison=SAVOIE, cell_id=CHAMBERY, vivres_kg=0.0)
    ecrire_stock_marchandise(calme.cells[CHAMBERY].lieux[0], NOURRITURE, 0.0)
    calme.propositions = [P.Proposition(0, 90, FRANCE, SAVOIE, P.Termes(P.Part(), P.Part(), 5), JOUR - P.charger_regles().proposition_jours)]
    calme.prises = [{"tick": JOUR, "cell_id": CHAMBERY, "de": SAVOIE, "a": FRANCE, "armee": 7, "rangs": [0], "siege": None}]
    _grange(calme, JOUR)
    _evenement(calme)
    duree = E.document_de_l_evenement(calme, SAVOIE)["evenement"]["ferme_au_tick"] - JOUR
    calme.evenements[SAVOIE]["ouvert"] -= duree
    lues = {sorte: (alerte["cas"][0]["dit"], alerte["cas"][0]["mesure"]) for sorte, alerte in _alertes(calme, noms).items()}
    assert duree > 0 and set(lues) == {"siege", "guerre", "perte", "evenement", "vivres", "reserve", "offre", "acheve"}
    assert not [dit for dit in lues.values() if re.search(r"\b0 jour", " ".join(dit))]
    assert lues["siege"][0].endswith(", depuis ce matin") and {lues[s][1] for s in ("guerre", "perte", "acheve")} == {"aujourd'hui"}
    assert lues["reserve"] == ("Chambéry n'a plus de grain", "vide") and lues["vivres"][0].endswith(" à Chambéry : plus de vivres")
    assert {lues[s][1] for s in ("evenement", "offre")} == {"dernier jour"}


def test_un_malheur_dit_sa_rue_ou_son_point_d_eau(calme, noms):
    """Le joueur sait où regarder : le feu nomme sa rue, la fièvre l'eau d'où elle est partie, telles que le site de la ville les nomme."""
    site = Q.site_de(CHAMBERY)
    points = {Q.RIVIERE: site.document["eau"]["nom"], **{p["nom"]: p["nom"] for p in site.document["communs"] if p["sorte"] in ("puits", "fontaine")}}

    def dit(sorte):
        return next(a["cas"][0]["dit"] for a in A.document_des_alertes(calme, SAVOIE, noms)["alertes"] if a["sorte"] == sorte)

    lots = sorted(C.lire_cite(calme, CHAMBERY).maisons)
    rues = set()
    for lot in lots[:: len(lots) // 12]:
        calme.quartiers = {CHAMBERY: Q.Quartiers(incendies=(Q.Incendie(JOUR - 2, lot, (lot,), 0, 0.0),))}
        rue = Q.rue_de(site, lot)
        rues.add(rue)
        assert rue and dit("incendie") == f"Le feu a pris 1 maison à Chambéry, {rue}"
    assert len(rues) > 3 and len(points) > 4
    for place, nom in points.items():
        calme.quartiers = {CHAMBERY: Q.Quartiers(fievres=(Q.Fievre(JOUR - 1, JOUR + 9, place, (), 12, 0),))}
        assert dit("fievre") == f"Fièvre à Chambéry : 12 malades, {nom}"


def test_un_vassal_compte_pour_la_guerre_et_la_famine_pas_pour_le_grain(calme, noms):
    cid, vassal = _lieu_d_un_vassal(calme)
    lieu = calme.cells[cid].lieux[0]
    ecrire_stock_marchandise(lieu, NOURRITURE, 0.0)
    assert _alertes(calme, noms) == {}
    lieu.duree_faim_ticks = 12
    assert _alertes(calme, noms)["famine"]["cas"][0]["tenue"] == "vassal"
    # Le même jour, le vassal lit la sienne, et la France ne lit rien.
    assert _alertes(calme, noms, vassal)["famine"]["cas"][0]["tenue"] == "vous"
    assert "famine" not in _alertes(calme, noms, FRANCE)


def test_les_cas_du_plus_au_moins_pressant_et_leur_nombre_entier(calme, noms, monkeypatch):
    releve = A._Releve(calme, FRANCE, None, {})
    lieux = [cle for cle, lieu in releve.a_moi() if lieu.population > 0][:6]
    assert len(lieux) == 6
    for rang, (cid, r) in enumerate(lieux):
        calme.cells[cid].lieux[r].duree_faim_ticks = 10 + rang
    famine = _alertes(calme, noms, FRANCE)["famine"]
    assert famine["nombre"] == 6 and [cas["mesure"] for cas in famine["cas"]] == [f"{jours} jours" for jours in range(15, 9, -1)]
    regles = A.charger_regles()
    monkeypatch.setattr(regles, "cas", {"au_plus": 2})
    famine = _alertes(calme, noms, FRANCE)["famine"]
    assert (famine["nombre"], len(famine["cas"])) == (6, 2)


def test_une_bataille_attend_puis_se_gagne_et_se_perd(depart, noms):
    monde = _face_a_face(depart, hommes=(3000, 400), joueur=MILAN)
    G.avancer(monde)
    assert R.batailles_qui_retiennent(monde)
    assert _alertes(monde, noms, MILAN)["bataille"]["cas"][0]["bataille"] == monde.batailles[0].identifiant
    monde = _face_a_face(depart, hommes=(3000, 400))
    G.avancer(monde)
    assert monde.batailles[0].etat == R.FINIE
    gagne, perd = _alertes(monde, noms, MILAN), _alertes(monde, noms, FLORENCE)
    assert "victoire" in gagne and "defaite" not in gagne and "defaite" in perd and "victoire" not in perd
    (nouvelle,) = [n for n in A.document_des_alertes(monde, SAVOIE, noms)["nouvelles"] if n["sorte"] == "bataille"]
    assert nouvelle["dit"].startswith("Milan bat Florence à ") and not nouvelle["chez_vous"]


def test_les_nouvelles_sont_les_faits_de_l_annee(calme, noms):
    calme.ticks_ecoules = 500
    calme.guerres = [G.Guerre(90, FRANCE, SAVOIE, 450), G.Guerre(91, MILAN, FRANCE, 100)]
    cid, vassal = _lieu_d_un_vassal(calme)
    _prise(calme, vassal, MILAN)
    calme.prises = [dict(calme.prises[0], tick=300, cell_id=cid)]
    _grange(calme, 460)
    E.poser_les_famines(calme, [(CHAMBERY, 0)])
    _affamee(calme)
    E.poser_les_famines(calme, [(CHAMBERY, 0)])
    calme.hommages = [{"vassal": MILAN, "suzerain": FRANCE, "tick": 320}]
    calme.paix = [{"tick": 400, "issue": "traite", "guerre": G.Guerre(80, FRANCE, FLORENCE, 200).en_document(), "proposition": None, "terres": [], "treve": None}]
    nouvelles = A.document_des_alertes(calme, SAVOIE, noms)["nouvelles"]
    assert [(n["tick"], n["sorte"], n["chez_vous"]) for n in nouvelles] == [
        (500, "famine", True), (460, "acheve", True), (450, "guerre", True), (400, "paix", False), (320, "hommage", False),
        (300, "perte", True), (200, "guerre", False)]
    assert [n["date"] for n in nouvelles] == [c.date_de_tick(n["tick"]) for n in nouvelles]
    dits = [n["dit"] for n in nouvelles]
    assert dits[1:] == ["Grange : chantier achevé à Chambéry", "La France déclare la guerre à la Savoie", "La France et Florence font la paix",
                        "Milan prête hommage à la France", f"Milan prend {noms[cid]['lieux'][0]['nom']} {F.a(noms[cid]['maisons'][vassal]['nom'])}",
                        "La France déclare la guerre à Florence"]
    # Un seigneur qui n'a plus rien garde le nom de son siège.
    orphelins = {cid: {**bloc, "maisons": {}} for cid, bloc in noms.items()}
    assert A.document_des_alertes(calme, SAVOIE, orphelins)["nouvelles"][5]["dit"] == dits[5]
    # Ce que les pays se promettent, et l'allié qui prend les armes.
    calme.guerres = [G.Guerre(90, FRANCE, SAVOIE, 450, None, ((GENES, FRANCE, 470),))]
    calme.alliances = [D.Alliance(BOURGOGNE, SAVOIE, D.ALLIANCE, 0), D.Alliance(MILAN, FLORENCE, D.ALLIANCE, 480), D.Alliance(FRANCE, SAVOIE, D.GARANTIE, 490)]
    lues = [(n["tick"], n["sorte"], n["dit"], n["chez_vous"]) for n in A.document_des_alertes(calme, SAVOIE, noms)["nouvelles"]]
    assert [n for n in lues if n[1] in ("alliance", "guerre")][:4] == [
        (490, "alliance", "La France promet de défendre la Savoie", True), (480, "alliance", "Milan et Florence jurent une alliance", False),
        (470, "guerre", "Gênes prend les armes aux côtés de la France", True), (450, "guerre", "La France déclare la guerre à la Savoie", True)]


def test_la_peste_se_compte_puis_s_annonce_a_nos_portes_jusqu_a_ce_qu_on_ferme(calme, noms):
    _pestiferee(calme)
    foyer = calme.peste.foyers[CHAMBERY]
    malades = f"{G.ecrire_nombre(foyer.malades, 0)} malades"
    (cas,) = _alertes(calme, noms)["peste"]["cas"]
    assert (cas["mesure"], cas["dit"], cas["depuis"]) == (malades, f"Peste à Chambéry : {malades}, depuis 20 jours", JOUR - 20)
    (nouvelle,) = [n for n in A.document_des_alertes(calme, SAVOIE, noms)["nouvelles"] if n["sorte"] == "peste"]
    assert nouvelle["dit"] == f"Peste à Chambéry · {malades}, {G.ecrire_nombre(X.morts_a_ce_jour(calme, foyer), 0)} morts" and nouvelle["chez_vous"]
    # Une terre plus malade, mais dont le bourg est à un autre, passe après la capitale.
    ailleurs = max((cid for cid in {cid for cid, _rang in A._Releve(calme, SAVOIE, noms, {}).lieux} if cid != CHAMBERY),
                   key=lambda cid: calme.cells[cid].population)
    X._coucher(calme, ailleurs, None, None)
    assert calme.peste.foyers[ailleurs].malades > foyer.malades
    assert [cas["cell_id"] for cas in _alertes(calme, noms)["peste"]["cas"]] == [CHAMBERY, ailleurs]
    # Chez une voisine qui n'est à personne des nôtres : la peste est aux portes, et la nouvelle vient d'ailleurs.
    calme.peste = None
    des_notres = {cid for cid, _rang in A._Releve(calme, SAVOIE, noms, {}).lieux}
    voisine = next(v for v in X._voisines(calme, CHAMBERY) if v not in des_notres)
    _pestiferee(calme, voisine)
    (cas,) = _alertes(calme, noms)["peste"]["cas"]
    ailleurs = noms[voisine]["lieux"][0]["nom"]
    assert (cas["dit"], cas["mesure"], cas["cell_id"]) == (f"La peste est à {ailleurs}, aux portes de Chambéry", "aux portes", CHAMBERY)
    (nouvelle,) = [n for n in A.document_des_alertes(calme, SAVOIE, noms)["nouvelles"] if n["sorte"] == "peste"]
    assert nouvelle["dit"] == f"La peste paraît à {ailleurs}" and not nouvelle["chez_vous"]
    X.fermer(calme, CHAMBERY)
    assert "peste" not in _alertes(calme, noms)


def test_un_feu_sans_mort_ne_compte_pas_ses_morts(calme, noms):
    def dit():
        return next(n["dit"] for n in A.document_des_alertes(calme, SAVOIE, noms)["nouvelles"] if n["sorte"] == "incendie")
    _en_feu(calme)
    assert dit().endswith(" · 3 maisons, 2 morts")
    calme.quartiers = {CHAMBERY: Q.Quartiers(incendies=(replace(calme.quartiers[CHAMBERY].incendies[0], morts=0),))}
    assert dit().endswith(" · 3 maisons")


def test_lire_ne_change_pas_le_monde_et_le_service_sert_les_alertes(calme, noms):
    _en_marche(calme)
    _malade(calme)
    avant = json.dumps(calme.to_dict(), sort_keys=True)
    A.document_des_alertes(calme, SAVOIE, noms)
    assert json.dumps(calme.to_dict(), sort_keys=True) == avant
    with _service_local() as (serveur, port):
        statut, lue, _ = requete_service(port, f"/alertes?maison={SAVOIE}")
        assert statut == 200 and lue == json.loads(json.dumps(A.document_des_alertes(serveur.world, SAVOIE, serveur._noms)))
        for chemin, attendu in (("/alertes", 400), ("/alertes?maison=", 400), ("/alertes?maison=x", 404)):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and "maison" in refus["erreur"]


@pytest.mark.parametrize("chemin, valeur, mot", [
    (("seuils", "reserve_jours"), 0, "seuils.reserve_jours"), (("jours", "perte"), 2.5, "jours.perte"),
    (("sortes", "siege", "gravite"), "grave", "sortes.siege.gravite"), (("sortes", "siege", "gravite"), "bonne", "sortes"),
    (("sortes", "lepre"), {"nom": "Lèpre", "gravite": "danger"}, "sortes"), (("sortes", "offre", "nom"), " ", "sortes.offre.nom"),
])
def test_une_donnee_fausse_est_refusee_en_la_nommant(chemin, valeur, mot):
    with open(A._CHEMIN, "rb") as fichier:
        document = tomllib.load(fichier)
    A.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(A.AlertesInvalides, match=mot.replace(".", r"\.")):
        A.lire_regles(document)


def _au_conseil(monde):
    """Le comte de Gruyère, trésorier."""
    CS.nommer(monde, SAVOIE, "tresorier", FA.chef_de(monde, GRUYERE).id)
    return monde


def test_les_siens_se_disent_dans_leurs_alertes(calme, noms):
    _sans_heritier(calme)
    calme.famille.conseils = {}
    (cas,) = _alertes(calme, noms)["sans_heritier"]["cas"]
    assert cas["dit"] == "Amédée VIII de Savoie n'a pas d'héritier : à sa mort, un cousin éloigné régnera"
    vides = _alertes(calme, noms)["conseil"]["cas"]
    assert [c["dit"] for c in vides] == [f"Votre conseil n'a pas de {nom}" for nom in ("trésorier", "chancelier", "maréchal")]
    # Un conseiller qu'on ne paie plus : l'alerte dit quelque temps pourquoi sa charge est vide.
    GA.payer_les_conseils(_au_conseil(calme), calme.monnaie, {SAVOIE: MO.tresor_de(calme, SAVOIE)})
    depart, *autres = _alertes(calme, noms)["conseil"]["cas"]
    assert (depart["dit"], depart["mesure"]) == ("Rodolphe IV de Gruyère quitte le conseil : ses gages ne sont plus payés", "gages impayés")
    assert {c["mesure"] for c in autres} == {"charge vide"} and len(autres) == 2
    calme.ticks_ecoules += A.charger_regles().jours[A.CONSEIL]
    assert [c["dit"] for c in _alertes(calme, noms)["conseil"]["cas"]] == [c["dit"] for c in vides], "un départ s'oublie"
    calme.ticks_ecoules = JOUR
    # Un héritier malade se signale comme le chef ; les autres parents, non.
    heritier = _ne(calme, "personne-fils", 1, pere=AMEDEE, nom="Louis de Savoie")
    _ne(calme, "personne-cadet", 0, pere=AMEDEE, nom="Philippe de Savoie")
    _malade_le_chef(calme)
    for identifiant in (heritier.id, "personne-cadet"):
        _changer(calme, identifiant, mal="fievre", mal_depuis=JOUR)
    mal = FA.regles_de_la_famille()["maux"]["fievre"]["nom"].lower()
    assert [c["dit"] for c in _alertes(calme, noms)["maladie"]["cas"]] == [
        f"Amédée VIII de Savoie, à la tête de la maison, est malade : {mal}, depuis 12 jours",
        f"Louis de Savoie, premier héritier, est malade : {mal}, depuis ce matin"]
    _mariage_demande(calme)
    (cas,) = _alertes(calme, noms)["mariage"]["cas"]
    jours = FA.regles_de_la_famille()["mariage"]["jours_pour_repondre"] - 2
    assert (cas["dit"], cas["mesure"], cas["vers"]["quoi"]) == (
        f"La France propose un mariage, Louis de France et Jeanne de Savoie : {jours} jours pour répondre",
        f"{jours} jours", "mariage:0")
    # La France, qui demande, n'attend rien d'elle-même.
    assert "mariage" not in _alertes(calme, noms, FRANCE)


def test_la_mort_du_chef_dit_son_successeur(calme, noms):
    V.mourir(calme, AMEDEE, "flux")
    successeur = FA.chef_de(calme, SAVOIE)
    (cas,) = _alertes(calme, noms)["deuil"]["cas"]
    mal = FA.regles_de_la_famille()["maux"]["flux"]["nom"].lower()
    assert cas["dit"] == f"Amédée VIII de Savoie meurt : {mal}. {successeur.nom} succède à Amédée VIII de Savoie"
    assert "deuil" not in _alertes(calme, noms, FRANCE)
    dites = [n["dit"] for n in A.document_des_alertes(calme, SAVOIE, noms)["nouvelles"] if n["sorte"] == "deuil"]
    assert sorted(dites) == sorted([f"Amédée VIII de Savoie meurt : {mal}", f"{successeur.nom} succède à Amédée VIII de Savoie"])
    # Ailleurs, la succession d'un chef de pays se sait, sa mort ne fait pas une seconde nouvelle.
    (ailleurs,) = [n for n in A.document_des_alertes(calme, FRANCE, noms)["nouvelles"] if n["sorte"] == "deuil"]
    assert (ailleurs["dit"], ailleurs["chez_vous"]) == (f"La Savoie : {successeur.nom} succède à Amédée VIII de Savoie", False)


def test_les_nouvelles_des_familles(calme, noms):
    """Tout chez la maison et ses vassaux ; ailleurs, le mariage d'un chef, une fois ; la naissance d'un autre, jamais."""
    calme.ticks_ecoules = 500
    noces = {"tick": 450, "sorte": M.MARIAGE, "dot": None, "couple": [AMEDEE, MARIE],
             "noms": ["Amédée VIII de Savoie", "Marie de Bourgogne"]}
    chronique = [{"tick": 200, "sorte": V.NAISSANCE, "maison": FRANCE, "personne": "personne-louis", "autre": "personne-isabeau"},
                 {**noces, "maison": BOURGOGNE, "personne": MARIE, "autre": AMEDEE},
                 {**noces, "maison": SAVOIE, "personne": AMEDEE, "autre": MARIE},
                 {"tick": 460, "sorte": V.NAISSANCE, "maison": SAVOIE, "personne": JEANNE, "autre": MARIE}]
    calme.famille.chronique = chronique

    def lues(maison):
        return [(n["tick"], n["sorte"], n["dit"], n["chez_vous"])
                for n in A.document_des_alertes(calme, maison, noms)["nouvelles"] if n["sorte"] in ("naissance", "mariage")]

    mariage = "Amédée VIII de Savoie épouse Marie de Bourgogne"
    assert lues(SAVOIE) == [(460, "naissance", "Marie de Bourgogne met au monde une fille, Jeanne", True),
                            (450, "mariage", mariage, True)]
    assert lues(FRANCE) == [(450, "mariage", mariage, False), (200, "naissance", "Isabeau de Bavière met au monde un fils, Louis", True)]
    assert lues(GENES) == [(450, "mariage", mariage, False)]
    # La chronique se lit par la fin et s'arrête au premier fait trop vieux : ce qui précède n'est pas parcouru.
    vieux = {**chronique[0], "tick": 100}
    calme.famille.chronique = [None, vieux, *chronique]
    assert lues(SAVOIE)[0][0] == 460


def reponse_figee():
    """Une Savoie où tout arrive à la fois, et la même un jour calme ; et toutes les sortes que le monde peut servir."""
    depart = World.charger(rng_seed=0)
    noms, calme, monde = noms_depuis_monde(depart), _calme(depart), _calme(depart)
    _assiegee(monde)
    monde.armees = [*monde.armees, G.Armee(8, FRANCE, PARIS, 0, ((PARIS, 0, 2500),), 1e5, 50, (CHAMBERY, 0), G.chemin(monde, PARIS, CHAMBERY)),
                    G.Armee(9, SAVOIE, CHAMBERY, 0, ((CHAMBERY, 0, 400),), 400 * 2.5 * 3, 50)]
    _affamee(monde)
    E.poser_les_famines(monde, [(CHAMBERY, 0)])
    _en_feu(monde)
    feu = monde.quartiers[CHAMBERY].incendies
    _malade(monde)
    monde.quartiers = {CHAMBERY: replace(monde.quartiers[CHAMBERY], incendies=feu)}
    _pestiferee(monde)
    _chantier(monde)
    _chantier(monde, "sans_bras", "logis")
    monde.greniers[SAVOIE][NOURRITURE] = 10.0
    _evenement(monde)
    monde.propositions = [P.Proposition(0, 90, FRANCE, SAVOIE, P.Termes(P.Part(), P.Part(), 5), JOUR - 3)]
    _grange(monde)
    _appelee(monde, BAVIERE)
    _demande(monde, D.ALLIANCE, FLORENCE)
    # Milan, en paix, n'attend plus que son heure ; Gênes suit la France, déjà en guerre.
    monde.guerres = [g for g in monde.guerres if g.agresseur != MILAN]
    _convoitee(monde, MILAN)
    _trahie(monde)
    _revoltee(monde)
    _refusee(monde, "plausible-10447-2")
    _hommage_offert(monde)
    # Chez les siens : plus d'héritier, un conseil incomplet, le chef malade, une demande, une naissance et un deuil.
    _nee(monde)
    _mariage_demande(monde)
    _sans_heritier(monde)
    _charge_vide(monde)
    _malade_le_chef(monde)
    V.mourir(monde, MARIE, "flux")
    # À Milan, un homme en place, et un autre pris ce matin.
    _intrigue_finie(monde, IN.REUSSIE)
    _intrigue_finie(monde, IN.DECOUVERTE, JOUR)
    # Le roi de Bohême a fait le comte duc, puis les électeurs l'ont déposé : l'Autriche veut sa couronne et l'on vote bientôt. Un
    # concile siège, et le pape excommunie le duc.
    monde.ticks_ecoules = JOUR - 25
    EM.elever(monde, SAVOIE, EM.DUC, BOHEME)
    monde.ticks_ecoules = JOUR
    EM.noter(monde.empire, JOUR - 20, EM.DEPOSE, BOHEME, personne=FA.chef_de(monde, BOHEME).id)
    EM.noter(monde.empire, JOUR - 10, EM.CANDIDAT, AUTRICHE, personne=FA.chef_de(monde, AUTRICHE).id)
    _trone_vide(monde)
    _concile(monde)
    PP._excommunier(monde, SAVOIE, PP.COLERE)
    _comploter(monde)
    _sel_cher(monde)
    return json.loads(json.dumps({"tout": A.document_des_alertes(monde, SAVOIE, noms), "calme": A.document_des_alertes(calme, SAVOIE, noms),
                                  "sortes": list(A.SORTES)}))


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_alertes import figer; figer()"`, depuis `jeu/`."""
    reponse = reponse_figee()
    assert {"siege", "attaque", "peste", "famine", "incendie", "fievre", "chantier", "offre", "acheve", "appel", "pacte", "menace", "rupture", "revolte", "refus", "hommage",
            "sans_heritier", "mariage", "maladie", "conseil", "deuil", "naissance", "agent", "intrigue", "excommunie", "election", "titre", "empereur", "concile",
            "complot", "cherte"} <= {
        a["sorte"] for a in reponse["tout"]["alertes"]}
    assert reponse["calme"]["alertes"] == []
    assert json.loads(FIGEE.read_text(encoding="utf-8")) == reponse


def figer():
    FIGEE.write_text(json.dumps(reponse_figee(), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
