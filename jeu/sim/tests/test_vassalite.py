"""Les vassaux (`sim/vassalite.py`, `sim/gestes_d_etat.py`, `sim/vassalite_ia.py`, `sim/vassaux_servis.py`).

- L'humeur : une somme de raisons nommées, chacune née de son fait et de lui seul.
- Les devoirs : ce qu'un vassal rend en pièces, en grain et en hommes suit ce qu'on exige, ce qu'on accorde et ce qu'il refuse.
- Le refus, la révolte, l'hommage offert, la soumission, les terres reprises : ni pièce ni kilo n'y naît ou ne s'y perd.
- Les gestes : refusés avec leur raison ; l'IA passe par le même chemin, et son caractère se voit.
- Les pages : ce qu'elles annoncent est ce que le monde fait.
"""
import copy
from dataclasses import replace
import json
import math
import pickle
import random
import tomllib
import types

import pytest

import sim.constants as c
from sim import (alertes as A, batiments as B, conseil as CS, convois as CV, diplomatie as D, engine, famille as FA, gages as GA, gestes_d_etat as GE, guerre as G, ia as IA, intentions as I,
                 jauges as J, modificateurs as M, monnaie as MO, pages as PG, raisons as R, sauvegarde, vassalite as V, vassalite_ia as VI)
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.model import ecrire_maitre
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.routes_interieures import _places_de
from sim.tests.test_guerre import _borne_lue, _illisible, _lire_armee, _lire_guerre
from sim.world import World

SAVOIE, FRANCE, MILAN, BOURGOGNE, SALUCES, GENEVE = "grande-12", "grande-3", "grande-10", "grande-27", "grande-72", "grande-71"
PIEMONT, CHALLANT, GRUYERE, NICE, MOUDON, BOURG = "vassal-1", "vassal-2", "vassal-3", "plausible-10447-2", "plausible-10445-5", "plausible-10434-0"
PIGNEROL, TERRE_DE_BOURG, TERRE_D_AOSTE, MILAN_VILLE = 10446, 10434, 10444, 10466
JOUR, AN = 60, 365
PLUS_TARD = 10**6


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return V.charger_regles()


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    return monde


def _document():
    with open(V._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _raisons(monde, vassal) -> dict:
    return {r["regle"]: r["points"] for r in D.Lecture(monde).raisons_du_vassal(vassal)}


def _humeur(monde, vassal) -> float:
    return D.Lecture(monde).humeur(vassal)


def _porter(monde, vassal, points) -> None:
    """Un souvenir qui porte l'humeur de ce vassal à tant de points."""
    suzerain = next(m.suzerain for m in monde.maisons if m.id == vassal)
    monde.souvenirs = [s for s in monde.souvenirs if (s.de, s.vers) != (vassal, suzerain)]
    manque = points - _humeur(monde, vassal)
    monde.souvenirs = [*monde.souvenirs, D.Souvenir(vassal, suzerain, D.CADEAU, manque, monde.ticks_ecoules, monde.ticks_ecoules + PLUS_TARD)]


def _jauge(monde, nom, valeur, maison=SAVOIE) -> None:
    monde.jauges = {**monde.jauges, maison: {**J.etat(monde, maison, J.charger_regles()), nom: valeur}}


def _chef(monde, maison, **champs) -> None:
    FA.ecrire(monde.famille, replace(FA.chef_de(monde, maison), **champs))


def _deposer(monde, *intentions) -> None:
    for intention in intentions:
        I.recevoir_intention(monde, intention)
    engine._appliquer_intentions(monde)


def _geste(type_, vassal=None, maison=SAVOIE, **champs) -> dict:
    return {"type": type_, "maison": maison, **({} if vassal is None else {"vassal": vassal}), **champs}


def _refus(monde, intention) -> str:
    attente = list(monde.intentions_en_attente)
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, intention)
    assert monde.intentions_en_attente == attente, "un refus n'entre pas au monde"
    return str(refus.value)


def _ecart(monde) -> float:
    etat = monde.monnaie
    return MO.total(etat) - (etat.depart + etat.frappe - etat.perdu - etat.en_orient)


def _suzerain(monde, maison):
    return next(m.suzerain for m in monde.maisons if m.id == maison)


def _un_mois(monde) -> None:
    V._le_mois(monde, monde.vassalite)


def _jours(monde, combien) -> None:
    """Tant de jours des vassaux seuls."""
    for _ in range(combien):
        monde.ticks_ecoules += 1
        V.avancer(monde)


# --- Les données -------------------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("raisons", "serment", "points"), "x", "raisons.serment.points"),
    (("raisons", "force", "nom"), " ", "raisons.force.nom"),
    (("prince", "beau"), 5, "prince.beau"),
    (("caracteres", "loyal"), True, "caracteres.loyal"),
    (("niveaux", "presses", "dus"), -1, "niveaux.presses.dus"),
    (("privileges", "haute_justice", "absorbable"), 1, "privileges.haute_justice.absorbable"),
    (("devoirs", "par_defaut"), "rien", "devoirs.par_defaut"),
    (("seuils", "refuse"), 10, "seuils"),
    (("ia", "dur"), "beau", "ia.dur"),
    (("revolte", "jours"), math.nan, "revolte.jours"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    V.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(V.VassaliteInvalide, match=motif):
        V.lire_regles(document)
    sans = _document()
    del sans[chemin[0]]
    with pytest.raises(V.VassaliteInvalide, match="attendu"):
        V.lire_regles(sans)


# --- L'humeur ------------------------------------------------------------------------------------

def _presse_depuis(annees):
    def changer(monde):
        V._ecrire(monde, NICE, devoirs="presses", regle=JOUR)
        monde.ticks_ecoules += annees * AN
    return changer


def _guerre_depuis(annees):
    def changer(monde):
        monde.guerres = [G.Guerre(90, MILAN, SAVOIE, JOUR)]
        monde.ticks_ecoules += annees * AN
    return changer


CAUSES = {
    "justice": (lambda m: _jauge(m, "droit", 70.0), lambda r: 20 * r.raisons["justice"].points),
    "concorde": (lambda m: _jauge(m, "concorde", -2.0), lambda r: -2 * r.raisons["concorde"].points),
    "renom": (lambda m: _jauge(m, "renom", 40.0), lambda r: 40 * r.raisons["renom"].points),
    "regence": (lambda m: _chef(m, SAVOIE, naissance=JOUR - 10 * AN), lambda r: r.raisons["regence"].points),
    "guerre": (_guerre_depuis(2), lambda r: 2 * r.raisons["guerre"].points),
    "absorption": (lambda m: V._ecrire(m, NICE, absorbe=JOUR, reste=3.0), lambda r: r.raisons["absorption"].points),
    "devoirs:presses": (lambda m: V._ecrire(m, NICE, devoirs="presses", regle=JOUR), lambda r: r.niveaux["presses"].humeur),
    "devoirs:menages": (lambda m: V._ecrire(m, NICE, devoirs="menages", regle=JOUR), lambda r: r.niveaux["menages"].humeur),
    "privilege:haute_justice": (lambda m: V._ecrire(m, NICE, privileges=("haute_justice",)), lambda r: r.privileges["haute_justice"].humeur),
    "prince:cassant": (lambda m: _chef(m, SAVOIE, traits=("cassant",)), lambda r: r.prince["cassant"]),
    "caractere:ambitieux": (lambda m: _chef(m, NICE, traits=("ambitieux",)), lambda r: r.caracteres["ambitieux"]),
    GA.SOURCE: (lambda m: CS.nommer(m, SAVOIE, "tresorier", FA.chef_de(m, NICE).id), lambda _r: GA.charger_regles().vassal.humeur),
    D.ACCORD: (lambda m: D._retenir(m, [(NICE, SAVOIE, D.ACCORD)]), lambda _r: D.charger_regles().souvenirs[D.ACCORD].points),
}


@pytest.mark.parametrize("regle", sorted(CAUSES))
def test_une_raison_nait_de_son_fait_et_de_lui_seul(monde, regles, regle):
    changer, attendus = CAUSES[regle]
    _chef(monde, SAVOIE, traits=())
    _chef(monde, NICE, traits=())
    monde.guerres = [g for g in monde.guerres if SAVOIE not in (g.agresseur, g.defenseur)]
    avant = _raisons(monde, NICE)
    assert regle not in avant and avant["serment"] == regles.raisons["serment"].points
    changer(monde)
    apres = _raisons(monde, NICE)
    assert apres.pop(regle) == pytest.approx(attendus(regles))
    assert apres == pytest.approx(avant), "aucune autre raison ne bouge"


def test_la_lassitude_d_un_vassal_presse_grandit_puis_s_arrete(monde, regles):
    _presse_depuis(0)(monde)
    lues = []
    for annees in range(8):
        lues.append(_raisons(monde, NICE).get("lassitude", 0))
        monde.ticks_ecoules += AN
    pas, borne = regles.raisons["lassitude"].points, regles.raisons["lassitude"].au_plus
    assert lues == [max(-borne, pas * n) for n in range(8)] and lues[-1] == lues[-2] == -borne


def test_un_grand_vassal_et_un_vassal_lointain_pensent_moins_de_bien_du_prince(depart, regles):
    lecture = D.Lecture(depart)
    force, loin = regles.raisons["force"].points, regles.raisons["eloignement"]
    for vassal in lecture.vassaux(SAVOIE):
        siens = lecture.habitants(vassal)
        assert _raisons(depart, vassal)["force"] == pytest.approx(force * siens / (siens + lecture.propres(SAVOIE)))
    assert _raisons(depart, PIEMONT)["force"] < _raisons(depart, CHALLANT)["force"] < 0
    distances = {v: MO._route_du_du(depart, v)[1] for s in lecture.suzerains for v in lecture.vassaux(s) if MO._route_du_du(depart, v)}
    pres = min(distances, key=lambda v: (distances[v], v))
    lointain = max(distances, key=lambda v: (distances[v], v))
    assert distances[pres] <= loin.jours_libres < distances[lointain]
    assert "eloignement" not in _raisons(depart, pres)
    assert _raisons(depart, lointain)["eloignement"] == pytest.approx(max(-loin.au_plus, loin.points * (distances[lointain] - loin.jours_libres)))


def test_l_humeur_est_la_somme_de_ses_raisons_dans_ses_bornes(monde):
    lecture = D.Lecture(monde)
    assert len(lecture.vassaux(SAVOIE)) == 11
    for vassal in lecture.vassaux(SAVOIE):
        assert lecture.humeur(vassal) == pytest.approx(math.fsum(r["points"] for r in lecture.raisons_du_vassal(vassal)))
    monde.souvenirs = [D.Souvenir(NICE, SAVOIE, D.CADEAU, 500.0, JOUR, PLUS_TARD), D.Souvenir(MOUDON, SAVOIE, D.CADEAU, -500.0, JOUR, PLUS_TARD)]
    assert (_humeur(monde, NICE), _humeur(monde, MOUDON)) == (100, -100)


# --- Les devoirs -----------------------------------------------------------------------------------

def _rendu(monde, vassal, florins=100.0) -> float:
    """Ce que ce vassal fait partir vers son suzerain sur un impôt de tant de florins."""
    etat = monde.monnaie
    etat.en_route, etat.comptes = {}, {}
    MO.envoyer(etat, monde.ticks_ecoules, vassal, MO.IMPOT, florins)
    MO.avancer(monde)
    return -etat.comptes[vassal][MO.EN_COURS].get(MO.SUZERAIN, 0.0)


@pytest.mark.parametrize("champs, dus, hommes", [
    ({}, 1, 1), ({"devoirs": "menages"}, 0.5, 0.5), ({"devoirs": "presses"}, 1.5, 1.5), ({"privileges": ("haute_justice",)}, 0.75, 1),
    ({"devoirs": "presses", "privileges": ("haute_justice", "exemption_d_ost")}, 1.125, 0), ({"refuse": JOUR}, 0, 0),
    ({"devoirs": "presses", "revolte": JOUR}, 0, 0)])
def test_ce_que_rend_un_vassal_suit_ce_qu_on_exige_accorde_et_ce_qu_il_refuse(monde, champs, dus, hommes):
    """Les mêmes facteurs partout : ses pièces, ses gens qui servent, et le compte d'hommes que lisent la guerre et l'IA."""
    regles, part = G.charger_regles(), MO.charger_regles().impot["part_due_au_suzerain"]
    par_la_coutume, gens = _rendu(monde, NICE), D.Lecture(monde).habitants(NICE)
    servaient, tenait = D.Lecture(monde).servent(SAVOIE), G.hommes_du_pays_maximum(monde, SAVOIE, regles)
    assert par_la_coutume == pytest.approx(100 * part)
    if champs:
        V._ecrire(monde, NICE, **champs)
    assert _rendu(monde, NICE) == pytest.approx(par_la_coutume * dus)
    assert _rendu(monde, MOUDON) == pytest.approx(par_la_coutume), "un autre vassal n'y perd ni n'y gagne"
    lecture = D.Lecture(monde)
    assert lecture.servent(SAVOIE) == pytest.approx(servaient + (hommes - 1) * gens)
    assert lecture.hommes(SAVOIE) == G.hommes_du_pays_maximum(monde, SAVOIE, regles) == math.floor(regles.part_du_pays * lecture.servent(SAVOIE))
    assert _borne_lue(monde, SAVOIE, regles) == lecture.hommes(SAVOIE)
    assert (lecture.hommes(SAVOIE) > tenait) == (hommes > 1) and (lecture.hommes(SAVOIE) < tenait) == (hommes < 1)


def test_ce_qu_on_demande_a_tous_vaut_pour_chacun_sauf_qui_a_son_reglage(monde, regles):
    _deposer(monde, _geste(GE.REGLER_LES_DEVOIRS, niveau="presses"), _geste(GE.REGLER_UN_VASSAL, NICE, niveau="menages"))
    niveaux = {v: V.niveau_d_un_vassal(monde, v, SAVOIE, regles)[0].id for v in D.Lecture(monde).vassaux(SAVOIE)}
    assert niveaux.pop(NICE) == "menages" and set(niveaux.values()) == {"presses"} and len(niveaux) == 10
    monde.ticks_ecoules += AN
    _deposer(monde, _geste(GE.REGLER_UN_VASSAL, NICE, niveau=V.COMME_LES_AUTRES))
    assert V.niveau_d_un_vassal(monde, NICE, SAVOIE, regles)[0].id == "presses"
    # Les vassaux d'un autre prince n'en savent rien.
    assert V.facteurs(monde, V.DUS).keys() <= set(D.Lecture(monde).vassaux(SAVOIE))


def test_trente_jours_de_devoirs_inegaux_ne_creent_ni_ne_perdent_une_piece(monde):
    """Le mois entier du monde : pressés, ménagés, un qui refuse, un qui se révolte, et la gerbe qui suit la pièce."""
    for vassal, champs in ((NICE, {"devoirs": "presses"}), (MOUDON, {"refuse": JOUR}), (PIEMONT, {"revolte": JOUR}), (BOURG, {"devoirs": "menages"})):
        V._ecrire(monde, vassal, **champs)
        _porter(monde, vassal, -20)
    rng = random.Random(0)
    for _ in range(30):
        engine.tick(monde, rng)
    assert abs(_ecart(monde)) < 1e-6 * MO.total(monde.monnaie)
    comptes = monde.monnaie.comptes
    rendus = {v: -sum(comptes[v][m].get(MO.SUZERAIN, 0.0) for m in (MO.EN_COURS, MO.CLOS)) for v in (NICE, MOUDON, PIEMONT, BOURG)}
    assert rendus[NICE] > 0 and rendus[BOURG] > 0 and rendus[MOUDON] == rendus[PIEMONT] == 0


# --- Les gestes et leurs refus -------------------------------------------------------------------------

def _trop_tot(monde):
    V._ecrire(monde, NICE, devoirs="presses", regle=JOUR - 1)


def _hereditaire(monde):
    V._ecrire(monde, NICE, privileges=("fief_hereditaire",))


def _deux_a_la_fois(monde):
    _porter(monde, NICE, 40)
    V._ecrire(monde, GRUYERE, absorbe=JOUR, reste=4.0)


REFUS = [
    (None, _geste(GE.REGLER_LES_DEVOIRS, niveau="coutume"), "c'est déjà ce que vous leur demandez"),
    (None, _geste(GE.REGLER_LES_DEVOIRS, niveau="tout"), "niveau invalide"),
    (None, _geste(GE.REGLER_LES_DEVOIRS, maison=GENEVE, niveau="presses"), "vous n'avez pas de vassal"),
    (None, _geste(GE.REGLER_LES_DEVOIRS, maison=NICE, niveau="presses"), "c'est le droit du prince du pays"),
    (None, _geste(GE.REGLER_UN_VASSAL, FRANCE, niveau="presses"), "cette maison n'est pas votre vassale"),
    (None, _geste(GE.REGLER_UN_VASSAL, "personne", niveau="presses"), "vassal inconnu"),
    (None, _geste(GE.REGLER_UN_VASSAL, NICE, niveau=V.COMME_LES_AUTRES), "c'est déjà ce que vous lui demandez"),
    (_trop_tot, _geste(GE.REGLER_UN_VASSAL, NICE, niveau="menages"), "trop tôt : ces devoirs se règlent une fois l'an, encore 364 jours"),
    (None, _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="haute_justice", accorde=False), "il n'a pas ce privilège"),
    (_hereditaire, _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="fief_hereditaire", accorde=True), "il a déjà ce privilège"),
    (None, _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="tout", accorde=True), "privilège invalide"),
    (None, _geste(GE.ABSORBER_UN_VASSAL, NICE, commence=True), "il n'est pas assez fidèle : une humeur de 25 points est nécessaire"),
    (None, _geste(GE.ABSORBER_UN_VASSAL, NICE, commence=False), "vous ne reprenez pas ses terres"),
    (_hereditaire, _geste(GE.ABSORBER_UN_VASSAL, NICE, commence=True), "son privilège l'en garde : fief héréditaire"),
    (_deux_a_la_fois, _geste(GE.ABSORBER_UN_VASSAL, NICE, commence=True), "vous reprenez déjà les terres d'un autre vassal"),
    (lambda m: V._ecrire(m, NICE, refuse=JOUR), _geste(GE.ABSORBER_UN_VASSAL, NICE, commence=True), "il refuse ses devoirs"),
    (None, _geste(GE.APAISER_UN_VASSAL, NICE), "il vous rend ses devoirs"),
]


@pytest.mark.parametrize("changer, intention, motif", REFUS, ids=[f"{i}-{r[1]['type']}" for i, r in enumerate(REFUS)])
def test_un_geste_se_refuse_avec_sa_raison(monde, changer, intention, motif):
    if changer is not None:
        changer(monde)
    refus = _refus(monde, intention)
    assert refus.startswith(motif)
    # Ce que lit le joueur ne montre ni identifiant ni nombre nu ; un refus de forme garde ce qu'il a reçu.
    assert "invalide" in refus or "inconnu" in refus or not _illisible(refus, *[m.id for m in monde.maisons])


def test_une_intention_mal_formee_se_refuse(monde):
    for faux in ({"niveau": 3}, {"niveau": "presses", "couleur": "x"}, {}):
        assert _refus(monde, _geste(GE.REGLER_LES_DEVOIRS, **faux))
    assert _refus(monde, _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="haute_justice", accorde="oui"))


def test_un_reglage_redepose_avant_le_jour_remplace_celui_qui_attend(monde, regles):
    for niveau in ("presses", "menages"):
        I.recevoir_intention(monde, _geste(GE.REGLER_UN_VASSAL, NICE, niveau=niveau))
    assert len(monde.intentions_en_attente) == 1
    engine._appliquer_intentions(monde)
    assert V.vassal_de(monde, NICE).devoirs == "menages"
    # Ce qui n'est pas un réglage ne se dépose pas deux fois.
    I.recevoir_intention(monde, _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="haute_justice", accorde=True))
    assert _refus(monde, _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="haute_justice", accorde=True)) == GE._DEJA


def test_un_privilege_repris_laisse_un_souvenir_amer(monde, regles):
    avant = _humeur(monde, NICE)
    _deposer(monde, _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="exemption_d_ost", accorde=True))
    donne = regles.privileges["exemption_d_ost"].humeur
    assert _humeur(monde, NICE) == pytest.approx(avant + donne) and V.facteurs(monde, V.HOMMES)[NICE] == 0
    _deposer(monde, _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="exemption_d_ost", accorde=False))
    assert _humeur(monde, NICE) == pytest.approx(avant + D.charger_regles().souvenirs[D.PRIVILEGE_REPRIS].points) and _humeur(monde, NICE) < avant
    assert V.facteurs(monde, V.HOMMES) == {}


# --- Le refus et la révolte --------------------------------------------------------------------------------

@pytest.mark.parametrize("humeur, avant, apres", [
    (-24, {}, {}), (-26, {}, {"refuse"}), (-26, {"refuse": JOUR - 30}, {"refuse"}), (-16, {"refuse": JOUR - 30}, {"refuse"}), (-14, {"refuse": JOUR - 30}, set()),
    (-26, {"refuse": JOUR - 2 * AN}, {"refuse", "revolte"}), (-51, {"refuse": JOUR - 30}, {"refuse", "revolte"}), (-60, {"soumis": JOUR + 9}, set()),
    (-60, {"soumis": JOUR - 9}, {"refuse"})])
def test_un_mois_d_humeur_fait_refuser_se_revolter_ou_se_calmer(monde, humeur, avant, apres):
    if avant:
        V._ecrire(monde, NICE, **avant)
    _porter(monde, NICE, humeur)
    _un_mois(monde)
    lien = V.vassal_de(monde, NICE)
    assert {champ for champ in ("refuse", "revolte") if getattr(lien, champ) is not None} == set(apres)
    if apres and "refuse" not in avant:
        assert lien.refuse == JOUR and lien.absorbe is None


def test_la_maison_du_joueur_vassale_ne_decide_rien_d_elle_meme(monde):
    _porter(monde, NICE, -60)
    monde.maison_du_joueur = NICE
    _un_mois(monde)
    assert V.vassal_de(monde, NICE) == V.Vassal()
    monde.maison_du_joueur = SAVOIE
    _un_mois(monde)
    assert V.vassal_de(monde, NICE).refuse == JOUR


def test_le_jour_du_moteur_fait_avancer_les_vassaux_au_milieu_du_mois(monde):
    _porter(monde, NICE, -60)
    monde.ticks_ecoules = 74
    V.avancer(monde)
    assert V.vassal_de(monde, NICE) == V.Vassal()
    monde.ticks_ecoules = 75
    V.avancer(monde)
    assert V.vassal_de(monde, NICE).refuse == 75


def _revolter(monde, vassal=PIEMONT) -> None:
    V._ecrire(monde, vassal, refuse=JOUR - 100, revolte=monde.ticks_ecoules)


def _offres(monde, vassal=PIEMONT) -> list:
    return [d for d in monde.demandes if d.sorte == V.HOMMAGE and d.de == vassal]


def _repondre(monde, demande, accepte) -> None:
    I.recevoir_intention(monde, {"type": "repondre_a_une_demande", "maison": demande.a, "demande": demande.identifiant, "accepte": accepte})
    engine._appliquer_intentions(monde)


def test_un_revolte_offre_son_hommage_a_ses_voisins_l_un_apres_l_autre_puis_rentre(monde, regles):
    _revolter(monde)
    attendus = V.candidats(D.Lecture(monde), PIEMONT)
    assert len(attendus) > 3 and SAVOIE not in attendus and BOURGOGNE not in attendus, "l'allié de la Savoie n'en veut pas"
    touchent = {m for cid in (10446, 10447) for m in D.Lecture(monde).voisins(cid)}
    assert set(attendus) <= touchent
    _jours(monde, regles.revolte["jours_avant_l_offre"] - 1)
    assert _offres(monde) == []
    _jours(monde, 1)
    (offre,) = _offres(monde)
    assert (offre.a, offre.etat, offre.tick) == (attendus[0], D.EN_ATTENTE, JOUR + regles.revolte["jours_avant_l_offre"])
    while monde.ticks_ecoules < JOUR + regles.revolte["jours"] - 1:
        for demande in _offres(monde):
            if demande.etat == D.EN_ATTENTE:
                _repondre(monde, demande, False)
        _jours(monde, 1)
    sollicites = [d.a for d in _offres(monde)]
    assert sollicites == attendus[:len(sollicites)] and len(sollicites) > 3, "chacun une fois, dans l'ordre"
    _jours(monde, 1)
    lien = V.vassal_de(monde, PIEMONT)
    assert lien.revolte is None and lien.refuse == monde.ticks_ecoules and _suzerain(monde, PIEMONT) == SAVOIE
    assert monde.vassalite.finis[-1] == {"tick": monde.ticks_ecoules, "vassal": PIEMONT, "suzerain": SAVOIE, "issue": V.RENTRE, "nouveau": None}


def test_un_hommage_sans_reponse_se_refuse_au_bout_de_son_delai(monde, regles):
    """La demande suit le chemin des autres : son délai à elle, puis sans réponse."""
    _revolter(monde)
    demande = D._demander(monde, V.HOMMAGE, PIEMONT, FRANCE)
    monde.maison_du_joueur = FRANCE
    monde.ticks_ecoules += regles.revolte["jours_pour_repondre"] - 1
    D.avancer(monde)
    assert _offres(monde)[0].etat == D.EN_ATTENTE
    monde.ticks_ecoules += 1
    D.avancer(monde)
    assert _offres(monde)[0] == replace(demande, etat=D.SANS_REPONSE, reponse=_offres(monde)[0].reponse)
    assert _suzerain(monde, PIEMONT) == SAVOIE


def test_l_hommage_recu_change_le_suzerain_ses_devoirs_et_laisse_un_droit(monde, regles):
    V._ecrire(monde, PIEMONT, privileges=("haute_justice",), devoirs="presses", regle=JOUR - 9)
    _revolter(monde)
    demande = D._demander(monde, V.HOMMAGE, PIEMONT, MILAN)
    lieux, hommes = {(cid, l.rang) for cid, cell in monde.cells.items() for l in cell.lieux if l.maitre == PIEMONT}, D.Lecture(monde).hommes(SAVOIE)
    avant = {m: D.Lecture(monde).opinion(m, MILAN) for m in (SAVOIE, SALUCES)}
    monde.maison_du_joueur = MILAN
    _repondre(monde, demande, True)
    assert _suzerain(monde, PIEMONT) == MILAN and PIEMONT in D.Lecture(monde).vassaux(MILAN) and PIEMONT not in D.Lecture(monde).vassaux(SAVOIE)
    assert {(cid, l.rang) for cid, cell in monde.cells.items() for l in cell.lieux if l.maitre == PIEMONT} == lieux, "ses terres restent à lui"
    assert V.vassal_de(monde, PIEMONT) == V.Vassal(privileges=("haute_justice",)), "il garde ses privilèges et rend la coutume"
    assert D.Lecture(monde).hommes(SAVOIE) == hommes, "un révolté ne servait déjà plus"
    # La route de ce qu'il doit est celle qu'un registre neuf donnerait.
    refaite = CV.dus_des_vassaux(monde, {cid: _places_de(monde, cid) for cid in {m.cell_id for m in monde.maisons if m.cell_id in monde.cells}})
    assert vars(refaite) == vars(monde.dus_des_vassaux) and monde.dus_des_vassaux.routes[PIEMONT][0] == MILAN
    # L'ancien suzerain le réclame et s'en souvient ; les voisins de ces terres s'en alarment.
    (droit,) = [r for r in monde.revendications if r.raison.source == V.SOURCE]
    assert (droit.maison, droit.cible, droit.raison.cell_id) == (SAVOIE, MILAN, PIGNEROL)
    lecture = D.Lecture(monde)
    amer = {r["regle"]: r["points"] for r in lecture.raisons(SAVOIE, MILAN)}
    assert amer[D.HOMMAGE_DETOURNE] == D.charger_regles().souvenirs[D.HOMMAGE_DETOURNE].points and lecture.opinion(SAVOIE, MILAN) < avant[SAVOIE]
    assert lecture.opinion(SALUCES, MILAN) < avant[SALUCES]
    assert monde.vassalite.finis[-1]["nouveau"] == MILAN and monde.vassalite.finis[-1]["issue"] == V.PARTI
    monde.ticks_ecoules = (regles.hommage["annees_du_droit"] - 1) * AN
    V._oublier_les_vieux_droits(monde)
    assert droit in monde.revendications
    monde.ticks_ecoules += AN
    V._oublier_les_vieux_droits(monde)
    assert droit not in monde.revendications and len(monde.revendications) == 3


def test_qui_recoit_un_hommage_pese_ses_raisons_et_qui_ne_peut_pas_le_dit(monde, regles):
    _revolter(monde)
    offre = D.Demande(5, V.HOMMAGE, PIEMONT, MILAN, JOUR)

    def peser(m):
        pesee = V.peser_un_hommage(D.Lecture(m), offre)
        assert pesee["total"] == pytest.approx(math.fsum(r["points"] for r in pesee["raisons"])) and pesee["accepte"] == (pesee["total"] >= 0)
        return {r["regle"]: r["points"] for r in pesee["raisons"]}

    # Milan se bat déjà contre Florence : une guerre ailleurs le retient, une guerre contre la Savoie le pousse.
    base = peser(monde)
    assert (base["terre"], base["guerres"]) == (regles.hommage["terre"], regles.hommage["guerres"]) and "ennemi" not in base
    en_guerre, aime = copy.deepcopy(monde), copy.deepcopy(monde)
    en_guerre.guerres = [*monde.guerres, G.Guerre(90, MILAN, SAVOIE, JOUR)]
    assert (peser(en_guerre)["ennemi"], peser(en_guerre)["guerres"]) == (regles.hommage["ennemi"], base["guerres"])
    D._retenir(aime, [(MILAN, SAVOIE, D.CADEAU)])
    assert peser(aime)["opinion"] == pytest.approx(base["opinion"] + regles.hommage["opinion"] * D.charger_regles().souvenirs[D.CADEAU].points)
    pesees = {pays: V.peser_un_hommage(D.Lecture(monde), replace(offre, a=pays)) for pays in (GENEVE, SALUCES, FRANCE)}
    assert [p["accepte"] for p in pesees.values()] == [False, True, True], "un petit pays craint la Savoie, sauf s'il la hait"
    lecture = D.Lecture(monde)
    assert V.refus_de_l_hommage(lecture, PIEMONT, MILAN) is None
    assert V.refus_de_l_hommage(lecture, NICE, MILAN) == "ce seigneur ne cherche plus de suzerain"
    assert V.refus_de_l_hommage(lecture, PIEMONT, SAVOIE) == "ce pays ne peut pas recevoir son hommage"
    assert V.refus_de_l_hommage(lecture, PIEMONT, BOURGOGNE) == "vous avez promis de défendre son suzerain"
    treve = copy.deepcopy(monde)
    from sim.paix import poser_une_treve
    poser_une_treve(treve, MILAN, SAVOIE, 3, D.REGLE_RUPTURE, "Une trêve.")
    assert V.refus_de_l_hommage(D.Lecture(treve), PIEMONT, MILAN) == "une trêve vous lie à son suzerain"


def _camp(monde, hommes, maison=SAVOIE, cell_id=PIGNEROL) -> None:
    monde.armees = [*monde.armees, G.Armee(70 + len(monde.armees), maison, cell_id, 0, ((10433, 0, hommes),), 1e6, JOUR)]


def test_une_armee_plus_forte_a_son_siege_soumet_le_revolte(monde, regles):
    _revolter(monde)
    siens = V.ses_hommes(D.Lecture(monde), PIEMONT)
    faible, etrangere = copy.deepcopy(monde), copy.deepcopy(monde)
    _camp(monde, siens + 1)
    _camp(faible, siens)
    _camp(etrangere, siens + 1, FRANCE)
    tenir = regles.revolte["jours_pour_le_soumettre"]
    for m in (monde, faible, etrangere):
        _jours(m, tenir)
        assert V.vassal_de(m, PIEMONT).revolte == JOUR, "un jour de trop tôt"
        _jours(m, 1)
    lien = V.vassal_de(monde, PIEMONT)
    assert (lien.revolte, lien.refuse, lien.soumis) == (None, None, monde.ticks_ecoules + regles.revolte["annees_soumis"] * AN)
    assert _raisons(monde, PIEMONT)[D.REVOLTE_MATEE] == D.charger_regles().souvenirs[D.REVOLTE_MATEE].points
    assert monde.vassalite.finis[-1]["issue"] == V.SOUMIS
    assert V.vassal_de(faible, PIEMONT).revolte == V.vassal_de(etrangere, PIEMONT).revolte == JOUR
    # L'armée partie avant l'heure, tout est à refaire.
    parti = copy.deepcopy(faible)
    _camp(parti, siens + 1)
    _jours(parti, 5)
    assert V.vassal_de(parti, PIEMONT).cerne is not None
    parti.armees = []
    _jours(parti, 1)
    assert V.vassal_de(parti, PIEMONT).cerne is None


def test_ceder_apaise_un_revolte_et_coute_du_renom(monde, regles):
    _jauge(monde, "renom", 20.0)
    _revolter(monde)
    D._demander(monde, V.HOMMAGE, PIEMONT, MILAN)
    avant = _raisons(monde, PIEMONT)
    _deposer(monde, _geste(GE.APAISER_UN_VASSAL, PIEMONT))
    lien = V.vassal_de(monde, PIEMONT)
    assert (lien.revolte, lien.refuse, lien.devoirs) == (None, None, "menages") and _offres(monde) == []
    assert J.etat(monde, SAVOIE, J.charger_regles())["renom"] == pytest.approx(20 + regles.revolte["renom_pour_l_apaiser"])
    apres = _raisons(monde, PIEMONT)
    assert apres[D.ACCORD] == D.charger_regles().souvenirs[D.ACCORD].points and D.ACCORD not in avant


# --- Reprendre ses terres ---------------------------------------------------------------------------------

def test_les_terres_reprises_passent_au_prince_avec_tout_ce_qui_en_vient(monde, regles):
    nourriture = c.MARCHANDISE_NOURRITURE
    _porter(monde, CHALLANT, 60)
    _porter(monde, NICE, 0)
    _jauge(monde, "sceau", 50.0)
    monde.monnaie.depart += 900.0 - MO.tresor_de(monde, CHALLANT)
    monde.monnaie.tresors[CHALLANT] = 900.0
    MO.envoyer(monde.monnaie, monde.ticks_ecoules + 40, CHALLANT, MO.PEAGES, 0.0)
    monde.greniers.setdefault(CHALLANT, {})[nourriture] = 1234.0
    monde.maisons = tuple(replace(m, suzerain=CHALLANT) if m.id == GRUYERE else m for m in monde.maisons)
    lieux = V._lieux_de(monde, CHALLANT)
    prix = V.cout_de_l_absorption(D.Lecture(monde), CHALLANT)
    assert lieux and prix == pytest.approx(regles.absorption["sceau_par_millier"] * D.Lecture(monde).habitants(CHALLANT) / 1000)
    _deposer(monde, _geste(GE.ABSORBER_UN_VASSAL, CHALLANT, commence=True))
    pieces, grain = MO.total(monde.monnaie), sum(p.get(nourriture, 0.0) for p in monde.greniers.values())
    mois = 0
    while CHALLANT in monde.vassalite.vassaux:
        _un_mois(monde)
        mois += 1
        assert mois < 9
    assert mois == math.ceil(prix / regles.absorption["sceau_par_mois"])
    assert J.etat(monde, SAVOIE, J.charger_regles())["sceau"] == pytest.approx(50 - prix)
    assert V._lieux_de(monde, CHALLANT) == {} and all(monde.cells[cid].lieux[rang].maitre == SAVOIE for cid, rangs in lieux.items() for rang in rangs)
    assert MO.tresor_de(monde, CHALLANT) == 0 and not any(cle[0] == CHALLANT for coffres in monde.monnaie.en_route.values() for cle in coffres)
    assert MO.total(monde.monnaie) == pytest.approx(pieces) and abs(_ecart(monde)) < 1e-3
    assert sum(p.get(nourriture, 0.0) for p in monde.greniers.values()) <= grain and monde.greniers[CHALLANT].get(nourriture, 0.0) == 0
    assert _suzerain(monde, GRUYERE) == SAVOIE and monde.dus_des_vassaux.routes[GRUYERE][0] == SAVOIE, "ses vassaux suivent ses terres"
    assert monde.vassalite.finis[-1]["issue"] == V.ABSORBE
    assert _raisons(monde, NICE)[D.VASSAL_ABSORBE] == D.charger_regles().souvenirs[D.VASSAL_ABSORBE].points


def test_reprendre_des_terres_attend_le_sceau_et_s_abandonne(monde, regles):
    _porter(monde, NICE, 60)
    _jauge(monde, "sceau", 2.0)
    _deposer(monde, _geste(GE.ABSORBER_UN_VASSAL, NICE, commence=True))
    prix = V.vassal_de(monde, NICE).reste
    _un_mois(monde)
    assert V.vassal_de(monde, NICE).reste == pytest.approx(prix - 2) and J.etat(monde, SAVOIE, J.charger_regles())["sceau"] == pytest.approx(0)
    _un_mois(monde)
    assert V.vassal_de(monde, NICE).reste == pytest.approx(prix - 2), "sans Sceau, rien n'avance"
    _deposer(monde, _geste(GE.ABSORBER_UN_VASSAL, NICE, commence=False))
    assert V.vassal_de(monde, NICE) == V.Vassal() and J.etat(monde, SAVOIE, J.charger_regles())["sceau"] == pytest.approx(0)
    # Un vassal qui refuse interrompt la reprise.
    _porter(monde, NICE, 60)
    _deposer(monde, _geste(GE.ABSORBER_UN_VASSAL, NICE, commence=True))
    _porter(monde, NICE, -60)
    _un_mois(monde)
    assert V.vassal_de(monde, NICE).absorbe is None and V.vassal_de(monde, NICE).refuse is not None


# --- Bâtir chez lui ---------------------------------------------------------------------------------------------

def test_ce_que_le_prince_batit_chez_un_vassal_se_retient(monde):
    for cell_id in (TERRE_DE_BOURG, 10433):
        monde.batiments_de_province = [*monde.batiments_de_province, B.BatimentDeProvince(cell_id, "moulin", cell_id, SAVOIE, 1, 0, True, JOUR)]
    monde.greniers[SAVOIE] = {c.MARCHANDISE_NOURRITURE: 1e6}
    B.avancer(monde)
    assert not any(b.en_chantier for b in monde.batiments_de_province)
    assert [(s.de, s.vers) for s in monde.souvenirs if s.regle == D.BATI_CHEZ_LUI] == [(BOURG, SAVOIE)], "chez soi, nul ne s'en souvient"


def test_la_province_d_un_revolte_n_obeit_plus(monde):
    assert R.refus_de_gouverner(monde, SAVOIE, TERRE_DE_BOURG) is None
    V._ecrire(monde, BOURG, revolte=JOUR)
    assert R.refus_de_gouverner(monde, SAVOIE, TERRE_DE_BOURG) == R.SON_SEIGNEUR_SE_REVOLTE and not R.gouverne(monde, SAVOIE, TERRE_DE_BOURG)
    assert R.gouverne(monde, BOURG, TERRE_DE_BOURG) and R.gouverne(monde, SAVOIE, TERRE_D_AOSTE)
    batir = {"type": "batir_dans_une_province", "maison": SAVOIE, "cell": TERRE_DE_BOURG, "nature": "moulin"}
    assert _refus(monde, batir) == R.SON_SEIGNEUR_SE_REVOLTE
    assert _refus(monde, {"type": "ameliorer_une_province", "maison": SAVOIE, "cell": TERRE_DE_BOURG}) == R.SON_SEIGNEUR_SE_REVOLTE


# --- L'IA -------------------------------------------------------------------------------------------------------

def _sa_part(monde, maison) -> None:
    while not IA._jour_de_la_part(maison, monde.ticks_ecoules):
        monde.ticks_ecoules += 1


def _au_mois_de(monde, delai, maison=SAVOIE) -> None:
    """Avance de part en part jusqu'au mois où ce prince pense à ce geste."""
    prince = types.SimpleNamespace(monde=monde, maison=maison, regles=V.charger_regles())
    while not VI._y_pense(prince, delai):
        monde.ticks_ecoules += c.FENETRE_FLUX_TICKS


def _decider(monde, maison=SAVOIE, joueur=None, pleine=True):
    """Le geste de ce prince aujourd'hui, `(intention, raison)`, ou None ; chacun de ses gestes se dépose."""
    gestes = [d for d in VI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), joueur, pleine) if d["intention"]["maison"] == maison]
    assert len(gestes) <= 1
    for d in gestes:
        assert GE.verifier(monde, d["intention"], D.Lecture(monde))[0] is None
    return (gestes[0]["intention"], gestes[0]["raison"]) if gestes else None


@pytest.fixture
def tranquille(monde):
    """La Savoie de l'IA, au jour de sa part, sans guerre, aux comptes en ordre, ses vassaux ni mécontents ni pressables."""
    monde.guerres = []
    _chef(monde, SAVOIE, traits=())
    _sa_part(monde, SAVOIE)
    monde.monnaie.comptes[SAVOIE] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: 2000.0, MO.COUR: -1000.0}}
    monde.monnaie.tresors[SAVOIE] = 50_000.0
    for vassal in D.Lecture(monde).vassaux(SAVOIE):
        _porter(monde, vassal, 5)
    return monde


def test_un_prince_que_rien_ne_presse_ne_fait_rien(tranquille):
    assert _decider(tranquille) is None


def test_l_ia_menage_le_plus_mecontent_puis_lui_laisse_la_haute_justice(tranquille, regles):
    _porter(tranquille, NICE, -20)
    _porter(tranquille, MOUDON, -15)
    intention, raison = _decider(tranquille)
    assert (intention["type"], intention["vassal"], intention["niveau"], raison["regle"]) == (GE.REGLER_UN_VASSAL, NICE, "menages", "elle_menage_un_vassal")
    _deposer(tranquille, intention)
    _porter(tranquille, NICE, -20)
    intention, _raison = _decider(tranquille)
    assert (intention["type"], intention["vassal"], intention["privilege"], intention["accorde"]) == (GE.ACCORDER_UN_PRIVILEGE, NICE, "haute_justice", True)


def test_l_ia_presse_ses_fideles_en_guerre_quand_l_argent_manque(tranquille):
    for vassal in (NICE, CHALLANT):
        _porter(tranquille, vassal, 30)
    assert _decider(tranquille) is None
    tranquille.guerres = [G.Guerre(90, MILAN, SAVOIE, tranquille.ticks_ecoules)]
    for vassal in (NICE, CHALLANT):
        _porter(tranquille, vassal, 30)
    assert _decider(tranquille) is None, "en guerre, mais riche"
    tranquille.monnaie.tresors[SAVOIE] = 10.0
    intention, raison = _decider(tranquille)
    assert (intention["vassal"], intention["niveau"], raison["regle"]) == (NICE, "presses", "elle_presse_un_vassal"), "le plus peuplé des deux"
    _deposer(tranquille, intention)
    # La gêne passée, un an plus tard, il rend de nouveau comme les autres.
    tranquille.guerres, tranquille.monnaie.tresors[SAVOIE] = [], 50_000.0
    tranquille.ticks_ecoules += AN
    _sa_part(tranquille, SAVOIE)
    for vassal in D.Lecture(tranquille).vassaux(SAVOIE):
        _porter(tranquille, vassal, 5)
    intention, raison = _decider(tranquille)
    assert (intention["vassal"], intention["niveau"], raison["regle"]) == (NICE, V.COMME_LES_AUTRES, "elle_revient_a_la_coutume")


def test_l_ia_cede_au_revolte_qui_compte_et_laisse_partir_un_petit(tranquille):
    V._ecrire(tranquille, CHALLANT, revolte=tranquille.ticks_ecoules)
    assert _decider(tranquille) is None, "Verrès ne vaut pas du Renom"
    V._ecrire(tranquille, NICE, revolte=tranquille.ticks_ecoules)
    intention, raison = _decider(tranquille)
    assert (intention["type"], intention["vassal"], raison["regle"]) == (GE.APAISER_UN_VASSAL, NICE, "elle_cede_a_un_revolte")


def test_l_ia_reprend_les_terres_du_plus_petit_de_ses_fideles(tranquille, regles):
    for vassal in (CHALLANT, GRUYERE):
        _porter(tranquille, vassal, 30)
    _jauge(tranquille, "sceau", regles.ia["sceau_pour_absorber"] + 1.0)
    _au_mois_de(tranquille, "annees_entre_absorptions")
    intention, raison = _decider(tranquille)
    assert (intention["type"], intention["vassal"], intention["commence"], raison["regle"]) == (GE.ABSORBER_UN_VASSAL, CHALLANT, True, "elle_reprend_des_terres")
    en_guerre, sans_sceau, plus_tard = (copy.deepcopy(tranquille) for _ in range(3))
    en_guerre.guerres = [G.Guerre(90, MILAN, SAVOIE, en_guerre.ticks_ecoules)]
    _jauge(sans_sceau, "sceau", regles.ia["sceau_pour_absorber"] - 1.0)
    plus_tard.ticks_ecoules += c.FENETRE_FLUX_TICKS
    assert [_decider(m) for m in (en_guerre, sans_sceau, plus_tard)] == [None] * 3


def test_un_prince_dur_presse_en_paix_ne_menage_personne_et_ne_cede_pas(tranquille, regles):
    """Le même pays, le même jour : seul le caractère de son chef change ce qu'il fait."""
    doux, dur = tranquille, copy.deepcopy(tranquille)
    _chef(dur, SAVOIE, traits=(regles.ia["dur"],))
    for m in (doux, dur):
        for vassal in D.Lecture(m).vassaux(SAVOIE):
            _porter(m, vassal, 30 if vassal == GRUYERE else -20 if vassal == NICE else 5)
        _au_mois_de(m, "annees_entre_pressions")
    assert [(raison["regle"], intention["vassal"]) for intention, raison in map(_decider, (doux, dur))] == [
        ("elle_menage_un_vassal", NICE), ("elle_presse_un_vassal", GRUYERE)]
    for m in (doux, dur):
        V._ecrire(m, NICE, revolte=m.ticks_ecoules)
        m.ticks_ecoules += c.FENETRE_FLUX_TICKS
    assert _decider(doux)[1]["regle"] == "elle_cede_a_un_revolte" and _decider(dur) is None


def test_un_prince_dur_en_paix_leve_et_va_tenir_le_siege_de_son_revolte(tranquille, regles):
    """La levée, la marche, le camp, puis le retour : par les gestes de tout le monde."""
    _chef(tranquille, SAVOIE, traits=(regles.ia["dur"],))
    V._ecrire(tranquille, PIEMONT, revolte=tranquille.ticks_ecoules)
    guerre, capitale = G.charger_regles(), 10433
    maison = next(m for m in toutes_les_maisons_de_l_ia(tranquille) if IA._cle_du_grenier(m) == SAVOIE)

    def lire():
        lecture = D.Lecture(tranquille, regles_de_guerre=guerre)
        return guerre, lecture.par_id, lecture

    assert IA._propositions_de_guerre(tranquille, maison, SAVOIE, *lire()) == [], "sans caserne, nul ne se lève"
    tranquille.batiments_de_province = [*tranquille.batiments_de_province, B.BatimentDeProvince(900, "caserne", capitale, SAVOIE, 10, 10, False, 0)]
    tranquille.greniers[SAVOIE] = {c.MARCHANDISE_NOURRITURE: 3e6}
    (levee,) = IA._propositions_de_guerre(tranquille, maison, SAVOIE, *lire())
    siens = V.ses_hommes(D.Lecture(tranquille), PIEMONT)
    assert (levee["raison"]["regle"], levee["raison"]["place"]) == (IA.REGLE_D_UN_REBELLE, PIGNEROL)
    assert levee["raison"]["hommes"] == math.ceil(regles.ia["fois_ses_hommes"] * (siens + 1))
    # La preuve d'un an de la guerre lit les mêmes gestes sur le monde, les années où un prince va cerner son vassal.
    assert levee["raison"] == _lire_guerre(tranquille, SAVOIE, guerre)
    _deposer(tranquille, levee["intention"])
    (marche,) = IA._propositions_des_armees(tranquille, maison, SAVOIE, *lire())
    assert (marche["intention"]["type"], marche["intention"]["cell"]) == ("marcher", PIGNEROL)
    assert _lire_armee(tranquille, SAVOIE, marche["intention"]["armee"], guerre) == ("marcher", marche["raison"])
    (armee,) = [a for a in tranquille.armees if a.maison == SAVOIE]
    tranquille.armees = [replace(armee, cell_id=PIGNEROL)]
    assert IA._propositions_des_armees(tranquille, maison, SAVOIE, *lire()) == [], "elle tient son siège"
    V._ecrire(tranquille, PIEMONT, revolte=None)
    (retour,) = IA._propositions_des_armees(tranquille, maison, SAVOIE, *lire())
    assert retour["intention"]["type"] == "renvoyer_armee"
    # Un prince doux ne lève personne contre lui, ni un prince en guerre.
    V._ecrire(tranquille, PIEMONT, revolte=tranquille.ticks_ecoules)
    assert VI.rebelle_a_soumettre(D.Lecture(tranquille), SAVOIE, capitale, guerre)["vassal"] == PIEMONT
    tranquille.guerres = [G.Guerre(90, FRANCE, SAVOIE, tranquille.ticks_ecoules)]
    assert VI.rebelle_a_soumettre(D.Lecture(tranquille), SAVOIE, capitale, guerre) is None
    tranquille.guerres = []
    _chef(tranquille, SAVOIE, traits=())
    assert VI.rebelle_a_soumettre(D.Lecture(tranquille), SAVOIE, capitale, guerre) is None


def test_l_ia_ne_regle_rien_pour_le_joueur_ni_avant_que_le_mois_soit_plein(tranquille):
    _porter(tranquille, NICE, -20)
    assert _decider(tranquille) is not None
    assert _decider(tranquille, joueur=SAVOIE) is None and _decider(tranquille, pleine=False) is None
    tranquille.ticks_ecoules += 1
    assert _decider(tranquille) is None, "un seul jour par mois"


# --- La partie gardée ------------------------------------------------------------------------------------------------

def test_les_vassaux_se_gardent_avec_la_partie_et_se_lisent_dans_la_photographie(monde):
    assert monde.vassalite.en_document() == {} and "vassalite" not in monde.to_dict()
    _deposer(monde, _geste(GE.REGLER_LES_DEVOIRS, niveau="presses"), _geste(GE.ACCORDER_UN_PRIVILEGE, NICE, privilege="haute_justice", accorde=True))
    V._finir(monde, GRUYERE, SAVOIE, V.RENTRE)
    document = monde.to_dict()["vassalite"]
    assert document["niveaux"] == {SAVOIE: "presses"} and document["vassaux"][NICE]["privileges"] == ["haute_justice"] and len(document["finis"]) == 1
    json.dumps(document)
    relu = pickle.loads(pickle.dumps(monde))
    assert relu.vassalite == monde.vassalite and relu.to_dict() == monde.to_dict() and "vassalite" not in sauvegarde.DERIVES
    assert V.facteurs(relu, V.DUS) == V.facteurs(monde, V.DUS) != {}


def test_un_monde_bati_a_la_main_n_a_pas_de_vassaux(monde):
    monde.vassalite = None
    V.avancer(monde)
    assert V.facteurs(monde, V.DUS) == {} and V.vassal_de(monde, NICE) == V.Vassal()
    assert _refus(monde, _geste(GE.REGLER_UN_VASSAL, NICE, niveau="presses")) == "ce monde n'a pas de vassaux"


# --- Les pages ----------------------------------------------------------------------------------------------------------

def _page(monde, nom, lus, sujet=None):
    return json.loads(json.dumps(PG.document_de_la_page(monde, SAVOIE, nom, sujet, **lus)))


def _section(page, titre) -> dict:
    return {r["cle"]: r for r in next(s for s in page["sections"] if s["titre"] == titre)["rangees"]}


def _nombre(texte) -> float:
    return float(texte.replace("−", "-").replace(",", ".").replace("\u202f", "").replace("\xa0", "").replace("+", "").split(" ")[0])


def _rendent(monde) -> dict:
    """Les florins que chaque vassal de la Savoie rend par mois, d'après la règle du moteur."""
    part = V.facteurs(monde, V.DUS)
    return {v: f * part.get(v, 1.0) for v, f in MO.coutume_des_vassaux(monde, SAVOIE).items()}


@pytest.mark.parametrize("niveau", ["menages", "presses"])
def test_ce_que_la_page_annonce_d_un_niveau_est_ce_que_le_monde_rend(monde, lus, niveau):
    """Les florins, les refus et les hommes d'un choix, lus avant, puis retrouvés après le clic et le milieu du mois."""
    V._ecrire(monde, BOURG, devoirs="menages", regle=JOUR - 9)
    choix = _section(_page(monde, "vassaux", lus), "Ce que vous demandez à tous")
    assert choix["coutume"]["choisie"] and _nombre(choix["coutume"]["cases"][-1]["texte"]) == pytest.approx(sum(_rendent(monde).values()), abs=0.51)
    annonce = choix[niveau]
    bulle = {l["libelle"]: l["valeur"] for l in annonce["bulle"]["lignes"]}
    I.recevoir_intention(monde, json.loads(annonce["agir"]["intention"]))
    engine._appliquer_intentions(monde)
    _un_mois(monde)
    refusent = [v for v in D.Lecture(monde).vassaux(SAVOIE) if V.vassal_de(monde, v).refuse is not None]
    assert _nombre(annonce["cases"][-1]["texte"]) == pytest.approx(sum(_rendent(monde).values()), abs=0.51)
    assert _nombre(bulle["Vos hommes"]) == D.Lecture(monde).hommes(SAVOIE)
    assert sum(valeur == "refuserait" for valeur in bulle.values()) == len(refusent) == (4 if niveau == "presses" else 0)


@pytest.mark.parametrize("vassal, niveau", [(NICE, "presses"), (NICE, "menages"), (BOURG, "presses"), (BOURG, "menages")])
def test_ce_que_la_page_d_un_vassal_annonce_est_ce_qu_il_fait(monde, lus, vassal, niveau):
    page = _page(monde, "vassal", lus, vassal)
    choix = _section(page, "Ses devoirs")
    assert [cle for cle, r in choix.items() if r["choisie"]] == [V.COMME_LES_AUTRES] and set(choix) == {V.COMME_LES_AUTRES, "menages", "presses"}
    assert _nombre(page["sections"][0]["rangees"][0]["nom"]) == round(_humeur(monde, vassal))
    I.recevoir_intention(monde, json.loads(choix[niveau]["agir"]["intention"]))
    engine._appliquer_intentions(monde)
    _un_mois(monde)
    *_refus, humeur, florins = choix[niveau]["cases"]
    assert (_nombre(humeur["texte"]), _nombre(florins["texte"])) == (round(_humeur(monde, vassal)), pytest.approx(_rendent(monde)[vassal], abs=0.51))
    assert (len(choix[niveau]["cases"]) == 3) == (V.vassal_de(monde, vassal).refuse is not None) == ((vassal, niveau) == (NICE, "presses"))
    apres = _page(monde, "vassal", lus, vassal)
    assert [cle for cle, r in _section(apres, "Ses devoirs").items() if r["choisie"]] == [niveau]


@pytest.mark.parametrize("portee, du_domaine, des_vassaux", [("pays", 1, 0), ("fiefs", 0, 1), ("royaume", 1, 1)])
def test_les_modificateurs_de_la_levee_comptent_dans_les_hommes_du_pays(monde, portee, du_domaine, des_vassaux):
    regles, avant = G.charger_regles(), D.Lecture(monde)
    domaine, tous, tenait = avant.propres(SAVOIE), avant.habitants(SAVOIE), avant.hommes(SAVOIE)
    M.poser(monde, "epreuve", "loi:epreuve", {portee: SAVOIE}, M.Donnees(
        ("loi",), M.charger_donnees().grandeurs, {"epreuve": M.Definition("epreuve", "Épreuve", "levee", 0.2, portee, 0)}))
    touches = domaine * du_domaine + (tous - domaine) * des_vassaux
    hommes = G.hommes_du_pays_maximum(monde, SAVOIE, regles)
    # Chaque compte s'arrondit à l'homme : l'écart ne se juge qu'à un homme près.
    gagnes = regles.part_du_pays * 0.2 * touches
    assert 0 < domaine < tous and gagnes > 10 and hommes - tenait == pytest.approx(gagnes, abs=1)
    assert D.Lecture(monde).hommes(SAVOIE) == _borne_lue(monde, SAVOIE, regles) == hommes


def test_un_geste_deja_parti_ne_s_offre_plus_le_meme_jour(monde, lus):
    """La page demande son refus au dépôt lui-même, gestes du jour compris : ce qu'elle offre est accepté, ce qu'il refuse s'y lit."""
    _porter(monde, NICE, 60)
    _porter(monde, CHALLANT, -40)
    V._ecrire(monde, CHALLANT, refuse=JOUR - 5)

    def gestes(vassal):
        page = _page(monde, "vassal", lus, vassal)
        offerts = [*page["sections"][0]["gestes"], *(r["agir"] for r in _section(page, "Ses privilèges").values())]
        return {g["intention"]: g["refus"] for g in offerts if g["intention"] is not None and json.loads(g["intention"])["type"] in GE.CHAMPS}

    essais = 0
    for vassal in (NICE, CHALLANT, BOURG):
        if vassal == BOURG:
            V._ecrire(monde, BOURG, absorbe=JOUR - 5, reste=9.0)
        for intention in [i for i, refus in gestes(vassal).items() if refus is None]:
            I.recevoir_intention(monde, json.loads(intention))
            assert gestes(vassal)[intention] in (GE._DEJA, "vous reprenez déjà ses terres"), intention
            essais += 1
    assert essais == 12, "échantillon vide : reprendre, céder, renoncer, puis trois privilèges à chacun"


def test_les_plus_mecontents_passent_devant_et_chacun_mene_a_sa_page(monde, lus):
    V._ecrire(monde, CHALLANT, refuse=JOUR - 5)
    _porter(monde, CHALLANT, -40)
    page, lecture = _page(monde, "vassaux", lus), D.Lecture(monde)
    rangs = _section(page, "Vos vassaux")
    assert list(rangs) == sorted(lecture.vassaux(SAVOIE), key=lambda v: (lecture.humeur(v), v)) and next(iter(rangs)) == CHALLANT
    assert all(r["vers"] == {"ou": "page", "quoi": "vassal", "sujet": v} for v, r in rangs.items())
    assert [x["texte"] for x in rangs[CHALLANT]["cases"] if x["ton"] == PG.MAUVAIS] == ["refuse", "−40"]
    assert [r["nom"] for r in _section(_page(monde, "vassal", lus, CHALLANT), "Où il en est").values()] == ["Il refuse ses devoirs"]


def test_un_pays_aux_cent_vassaux_en_montre_quarante_et_compte_les_autres(depart, lus):
    from sim import vassaux_servis as VS
    hongrie = "grande-56"
    combien = len(D.Lecture(depart).vassaux(hongrie))
    page = json.loads(json.dumps(PG.document_de_la_page(depart, hongrie, "vassaux", None, **lus)))
    rangs = _section(page, "Vos vassaux")
    assert combien > 100 and len(rangs) == VS._LIGNES_AU_PLUS + 1 and rangs["autres"]["nom"] == f"et {combien - VS._LIGNES_AU_PLUS} autres, plus fidèles"


def test_une_page_de_vassal_ne_se_sert_qu_a_son_suzerain(depart, lus):
    for sujet in (None, FRANCE, "personne", "grande-10"):
        with pytest.raises(PG.PageInconnue, match="vassal inconnu"):
            PG.document_de_la_page(depart, SAVOIE, "vassal", sujet, **lus)
    with pytest.raises(PG.PageInconnue, match="vassal inconnu"):
        PG.document_de_la_page(depart, FRANCE, "vassal", NICE, **lus)


def _fenetre(monde, cle, lus, maison=SAVOIE) -> dict:
    return {d["cle"]: d for d in json.loads(json.dumps(PG.document_des_decisions(monde, maison, **lus)))["decisions"]}.get(cle)


def test_la_fenetre_d_une_revolte_dit_qui_le_prendrait_et_ce_que_ceder_change(monde, regles, lus):
    _revolter(monde, NICE)
    fenetre, lecture = _fenetre(monde, f"revolte:{NICE}:{JOUR}", lus), D.Lecture(monde)
    assert fenetre["jours"] == regles.revolte["jours_avant_l_offre"] and fenetre["sinon"]
    preneurs = [r["cle"].partition(":")[2] for r in fenetre["rangees"] if r["cle"].startswith("preneur:")]
    assert preneurs == V.candidats(lecture, NICE)[:len(preneurs)] and preneurs
    ceder, envoyer = (choix["geste"] for choix in fenetre["choix"])
    assert envoyer["vers"] == {"ou": "volet", "quoi": PG.VOLET_DES_ARMEES, "sujet": None}
    dit = {l["libelle"]: l["valeur"] for l in ceder["bulle"]["lignes"]}
    renom, humeur = J.etat(monde, SAVOIE, J.charger_regles())["renom"], _raisons(monde, NICE)
    _deposer(monde, json.loads(ceder["intention"]))
    apres = _raisons(monde, NICE)
    assert J.etat(monde, SAVOIE, J.charger_regles())["renom"] - renom == _nombre(dit["Renom"]) < 0
    # Le Renom perdu pèse à son tour sur tous les vassaux ; ce que la fenêtre annonce est propre à celui-ci.
    gagnees = {regle: points for regle, points in apres.items() if regle not in humeur}
    assert gagnees.pop("renom") < 0 and set(gagnees) == {"devoirs:menages", D.ACCORD}
    assert math.fsum(gagnees.values()) == _nombre(dit["Son humeur"]) > 0
    # Tranchée, ou les offres commencées, la fenêtre ne se pose plus.
    assert _fenetre(monde, f"revolte:{NICE}:{JOUR}", lus) is None
    _revolter(monde, MOUDON)
    monde.ticks_ecoules += regles.revolte["jours_avant_l_offre"]
    assert _fenetre(monde, f"revolte:{MOUDON}:{JOUR}", lus) is None


def test_la_fenetre_d_un_hommage_offert_dit_ce_qu_il_apporte(monde, lus):
    _revolter(monde)
    demande = D._demander(monde, V.HOMMAGE, PIEMONT, MILAN)
    fenetre = _fenetre(monde, f"demande:{demande.identifiant}", lus, MILAN)
    lues = {r["cle"]: r["cases"] for r in fenetre["rangees"]}
    florins = MO.coutume_des_vassaux(monde, SAVOIE)[PIEMONT]
    assert (_nombre(lues["habitants"][0]["texte"]), _nombre(lues["florins"][0]["texte"])) == (D.Lecture(monde).habitants(PIEMONT), round(florins))
    recevoir, decliner = fenetre["choix"]
    amer = D.charger_regles().souvenirs[D.HOMMAGE_DETOURNE].points
    assert [_nombre(x["texte"]) for x in recevoir["cases"]] == [amer, round(florins)] and decliner["cases"] == [] and recevoir["geste"]["engage"]
    # L'hommage reçu, ce vassal rend bien ces florins à Milan.
    I.recevoir_intention(monde, json.loads(recevoir["geste"]["intention"]))
    engine._appliquer_intentions(monde)
    assert MO.coutume_des_vassaux(monde, MILAN)[PIEMONT] == pytest.approx(florins) and PIEMONT not in MO.coutume_des_vassaux(monde, SAVOIE)


# --- Les alertes ------------------------------------------------------------------------------------------------------------

def test_un_vassal_qui_part_se_signale_a_qui_le_perd_et_se_raconte_aux_autres(monde, lus):
    _revolter(monde)
    demande = D._demander(monde, V.HOMMAGE, PIEMONT, MILAN)
    monde.maison_du_joueur = MILAN
    _repondre(monde, demande, True)
    def lues(maison):
        document = A.document_des_alertes(monde, maison, lus["noms"])
        return ({a["sorte"]: [x["dit"] for x in a["cas"]] for a in document["alertes"]}, {n["dit"]: n["chez_vous"] for n in document["nouvelles"] if n["sorte"] == "hommage"})
    dit = "Savoie-Achaïe quitte la Savoie pour Milan"
    perdues, nouvelles = lues(SAVOIE)
    assert perdues["perte"] == [dit] and nouvelles[dit] is True
    assert "perte" not in lues(FRANCE)[0] and lues(FRANCE)[1][dit] is False and lues(MILAN)[1][dit] is True
