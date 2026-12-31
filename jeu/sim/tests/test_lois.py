"""Les lois d'un pays (`sim/lois.py`, `sim/ordres_ia.py`).

- Une loi se paie de sa réserve, se donne dans son ordre et ne se reprend pas ; elle en ferme parfois une autre.
- Chacune change ce qu'elle dit : un taux, une jauge, une réserve, ce que doivent les vassaux, le métier et la solde des hommes.
- Les ordres la jugent puis s'y font ; mécontents et assez forts, ils l'empêchent.
- L'IA met de côté de quoi payer la suivante, et ne dépense pas deux fois les mêmes points.
"""
import copy
import json
import pickle
import tomllib

import pytest

from sim import (conseil as CS, diplomatie as D, famille as FA, gestes_d_etat as GE, guerre as G, ia as IA, intentions as I, jauges as J,
                 lois as L, modificateurs as M, monnaie as MO, ordres as O, ordres_ia as OI, rencontres as RE, sauvegarde, vassalite as V)
from sim.tests.test_guerre import _illisible
from sim.tests.test_ordres import _amener, _decider, _loyaute, _privilege, _raisons, _sans_points, _tenu
from sim.tests.test_vassalite import AN, FRANCE, GENEVE, JOUR, NICE, SAVOIE, _chef, _deposer, _jauge, _refus
from sim.world import World

CHAMBERY = 10433


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return L.charger_regles()


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    return monde


@pytest.fixture
def riche(monde):
    """La Savoie dont chaque réserve paie toutes les lois, et dont nul ordre n'est mécontent."""
    for reserve in J.charger_regles().points:
        _jauge(monde, reserve, 900.0)
    return monde


def _document():
    with open(L._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _loi(loi, maison=SAVOIE) -> dict:
    return {"type": GE.DONNER_UNE_LOI, "maison": maison, "loi": loi}


def _donnees(monde, *lois, depuis=JOUR, maison=SAVOIE) -> None:
    """Ces lois déjà données à ce tick, sans rien coûter."""
    present, monde.ticks_ecoules = monde.ticks_ecoules, depuis
    for loi in lois:
        L.donner(monde, maison, loi, 0.0)
    monde.ticks_ecoules = present


def _avant(loi, regles) -> list:
    """Les lois à donner avant celle-ci, de la première à la dernière."""
    apres = regles.lois[loi].apres
    return [] if apres is None else [*_avant(apres, regles), apres]


def _reserve(monde, nom, maison=SAVOIE) -> float:
    return J.etat(monde, maison, J.charger_regles())[nom]


# --- Les données -------------------------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("annees_pour_s_y_faire",), 0, "annees_pour_s_y_faire"),
    (("domaines",), {"plume": "Administration"}, "domaines"),
    (("lois", "comptes", "cout"), 0, "lois.comptes.cout"),
    (("lois", "comptes", "domaine"), "or", "lois.comptes.domaine"),
    (("lois", "comptes", "nom"), "", "lois.comptes.nom"),
    (("lois", "comptes", "modificateurs"), {}, "au moins une chose"),
    (("lois", "comptes", "modificateurs"), {"royaume": {"bonheur": 1}}, "bonheur"),
    (("lois", "comptes", "loyaute"), {"paysans": 5}, "lois.comptes.loyaute"),
    (("lois", "chatelains", "apres"), "juges", "lois.chatelains.apres"),
    (("lois", "comptes", "apres"), "feux", "lois.comptes.apres"),
    (("lois", "chatelains", "contre"), "comptes", "lois.chatelains.contre"),
    (("lois", "chancellerie", "points"), {"or": 1}, "lois.chancellerie.points"),
    (("lois", "compagnies", "solde"), -1, "lois.compagnies.solde"),
    (("lois", "compagnies", "metier"), "deux", "lois.compagnies.metier"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    L.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(O.OrdreInvalide, match=motif):
        L.lire_regles(document)


# --- Donner une loi -------------------------------------------------------------------------------------

def test_une_loi_se_paie_une_fois_et_reste(riche, regles):
    comptes = regles.lois["comptes"]
    taux = M.facteurs_du_monde(riche).get("impot", {}).get((CHAMBERY, 0), 1)
    _deposer(riche, _loi("comptes"))
    assert _reserve(riche, "plume") == 900 - comptes.cout and _reserve(riche, "sceau") == _reserve(riche, "epee") == 900
    assert L.donnees_par(riche, SAVOIE) == {"comptes": JOUR} and L.donnees_par(riche, FRANCE) == {}
    assert M.facteurs_du_monde(riche)["impot"][CHAMBERY, 0] - taux == pytest.approx(comptes.effets.modificateurs["royaume"]["impot"])
    assert _refus(riche, _loi("comptes")) == "cette loi est déjà donnée"
    riche.ticks_ecoules += 50 * AN
    M.expirer(riche)
    assert M.facteurs_du_monde(riche)["impot"][CHAMBERY, 0] - taux == pytest.approx(comptes.effets.modificateurs["royaume"]["impot"])


def test_deux_voies_se_ferment_l_une_l_autre(riche, regles):
    paires = {frozenset((loi.identifiant, loi.contre)) for loi in regles.lois.values() if loi.contre is not None}
    assert len(paires) == 3, "une dans chaque domaine"
    for paire in paires:
        for choisie in sorted(paire):
            autre, = paire - {choisie}
            monde = copy.deepcopy(riche)
            _donnees(monde, *_avant(choisie, regles), choisie)
            assert _refus(monde, _loi(autre)) == f"vous avez choisi l'autre voie : {regles.lois[choisie].nom}"


REFUS = [
    (None, _loi("tout"), "loi inconnue"),
    (None, _loi("feux"), "il faut d'abord : Poids et mesures"),
    (lambda m: _jauge(m, "plume", 79.0), _loi("comptes"), "pas assez de points de Plume : 80 points demandés, 79 points disponibles"),
    (lambda m: _amener(m, O.NOBLESSE, -40), _loi("comptes"), "vos seigneurs, mécontents, s'y opposent"),
    (lambda m: I.recevoir_intention(m, _loi("juges")), _loi("comptes"), "votre parole est déjà partie"),
    (None, _loi("comptes", maison=NICE), "c'est le droit du prince du pays"),
    (lambda m: setattr(m, "lois", None), _loi("comptes"), "ce monde n'a pas de lois"),
]


@pytest.mark.parametrize("changer, intention, motif", REFUS, ids=[str(i) for i in range(len(REFUS))])
def test_une_loi_se_refuse_avec_sa_raison(riche, changer, intention, motif):
    if changer is not None:
        changer(riche)
    refus = _refus(riche, intention)
    assert motif in refus and ("inconnue" in motif or not _illisible(refus)), refus


def test_un_ordre_mecontent_n_empeche_que_ce_qui_lui_deplait_et_s_il_pese_assez(riche, regles):
    """La noblesse et le clergé fâchés barrent chacun les leurs ; les villes de Savoie aussi, qui tiennent assez d'argent."""
    seuils, poids = O.charger_regles().seuils, D.Lecture(riche).poids_des_ordres(SAVOIE)
    assert min(poids.values()) >= seuils["poids_pour_s_opposer"], "en Savoie, chacun pèse assez"
    for ordre in O.ORDRES:
        monde = copy.deepcopy(riche)
        _amener(monde, ordre, seuils["mecontent"] - 1)
        lecture = D.Lecture(monde)
        for loi in regles.lois.values():
            _oppose = O.qui_s_oppose(lecture, SAVOIE, loi.loyaute)
            assert _oppose == (ordre if loi.loyaute.get(ordre, 0) < 0 else None), loi.identifiant
        _amener(monde, ordre, seuils["mecontent"] + 1)
        assert not any(O.qui_s_oppose(D.Lecture(monde), SAVOIE, loi.loyaute) for loi in regles.lois.values())
    # Le même mécontentement, d'un ordre qui ne pèse pas assez, n'empêche rien.
    _amener(riche, O.VILLES, -40)
    lecture = D.Lecture(riche)
    assert O.qui_s_oppose(lecture, SAVOIE, {O.VILLES: -5}) == O.VILLES
    lecture.poids_des_ordres = lambda _maison: {O.VILLES: seuils["poids_pour_s_opposer"] - 0.01}
    assert O.qui_s_oppose(lecture, SAVOIE, {O.VILLES: -5}) is None


# --- Ce que chacune change ---------------------------------------------------------------------------------

@pytest.mark.parametrize("identifiant", list(L.charger_regles().lois))
def test_chaque_loi_change_ce_qu_elle_dit(riche, regles, identifiant):
    """Le monde qui a la loi contre le même monde qui ne l'a pas : ses taux, ses jauges, ses points, les devoirs, les hommes."""
    loi, reglages = regles.lois[identifiant], J.charger_regles()
    _donnees(riche, *_avant(identifiant, regles), depuis=JOUR - 100 * AN)
    for reserve in reglages.points:
        _jauge(riche, reserve, 0.0)
    temoin = copy.deepcopy(riche)
    _jauge(riche, loi.domaine, loi.cout)
    _deposer(riche, _loi(identifiant))
    assert _reserve(riche, loi.domaine) == 0
    poses = {(p.cible, p.grandeur): p.valeur for p in riche.modificateurs if p.source == f"{L.SOURCE}:{identifiant}:{SAVOIE}"}
    assert poses == {((portee, SAVOIE), g): v for portee, taux in loi.effets.modificateurs.items() for g, v in taux.items()}
    for cle in (V.DUS, V.HOMMES):
        assert V.facteurs(riche, cle).get(NICE, 1) / V.facteurs(temoin, cle).get(NICE, 1) == pytest.approx(loi.facteurs.get(cle, 1))
    for ordre in O.ORDRES:
        assert _loyaute(riche, ordre) - _loyaute(temoin, ordre) == pytest.approx(loi.loyaute.get(ordre, 0))
    comptes = MO.charger_regles()
    assert MO.solde_d_un_homme(riche, SAVOIE, comptes) / MO.solde_d_un_homme(temoin, SAVOIE, comptes) == pytest.approx(loi.facteurs.get(L.SOLDE, 1))
    assert _commande(riche) - _commande(temoin) == pytest.approx(loi.metier)
    for m in (riche, temoin):
        J.mettre_a_jour(m)
    avec, sans = (J.etat(m, SAVOIE, reglages) for m in (riche, temoin))
    assert {p: avec[p] - sans[p] for p in reglages.points} == pytest.approx({p: loi.points.get(p, 0) for p in reglages.points})
    assert {j: avec[j] - sans[j] for j in reglages.jauges} == pytest.approx({j: loi.effets.jauges.get(j, 0) for j in reglages.jauges})


def _commande(monde, maison=SAVOIE, armees=()) -> float:
    """La compétence de guerre de qui mènerait les hommes de cette maison au combat."""
    return RE._commandement(monde, maison, armees, RE._bataille.charger_regles())[0]


def test_les_taux_d_une_loi_ne_touchent_que_son_pays(riche, regles):
    avant = {g: dict(par_lieu) for g, par_lieu in M.facteurs_du_monde(riche).items()}
    lecture = D.Lecture(riche)
    _donnees(riche, "comptes", "montres")
    for grandeur, valeur in (("impot", regles.lois["comptes"].effets.modificateurs["royaume"]["impot"]),
                             ("levee", regles.lois["montres"].effets.modificateurs["royaume"]["levee"])):
        apres, vus = M.facteurs_du_monde(riche)[grandeur], 0
        for cid, cellule in riche.cells.items():
            for lieu in cellule.lieux:
                sien = lieu.maitre is not None and lecture.tete(lieu.maitre) == SAVOIE
                vus += sien
                assert apres.get((cid, lieu.rang), 1) - avant.get(grandeur, {}).get((cid, lieu.rang), 1) == pytest.approx(valeur if sien else 0)
        assert vus == 31, "le pays entier, vassaux compris"


def test_le_metier_des_compagnies_s_arrete_au_plus_haut(riche, regles):
    """Un chef déjà au sommet n'y gagne rien : la compétence de guerre garde sa borne. Présent à la tête de ses hommes, ou
    remplacé par un meilleur maréchal, c'est toujours celui qui commande que la loi sert."""
    au_plus, metier = RE._bataille._COMPETENCE_MAXIMALE, regles.lois["compagnies"].metier
    chef, marechal = FA.chef_de(riche, SAVOIE).id, FA.chef_de(riche, NICE).id
    chez_l_autre, armee = _commande(riche, FRANCE), G.Armee(90, SAVOIE, CHAMBERY, 0, ((CHAMBERY, 0, 500),), 1e4, JOUR)
    riche.famille.meneurs[armee.identifiant] = chef
    _chef(riche, NICE, talents=(5, 5, 5), traits=(), naissance=JOUR - 30 * AN)
    presence = FA.regles_de_la_famille()["a_l_armee"]["presence"]

    def du_chef(talent, armees=()):
        _chef(riche, SAVOIE, talents=(talent, talent, talent), traits=(), naissance=JOUR - 30 * AN)
        return _commande(riche, armees=armees)

    def du_marechal():
        CS.nommer(riche, SAVOIE, "marechal", marechal)
        lue = du_chef(4), RE._commandement(riche, SAVOIE, (), RE._bataille.charger_regles())[1]
        riche.famille.conseils = {}
        return lue

    assert [du_chef(talent) for talent in (4, 9, 10)] == [4, 9, au_plus]
    assert (du_chef(4, (armee,)), du_marechal()) == (4 + presence, (5, marechal))
    _donnees(riche, "montres", "compagnies")
    assert metier > 1 and [du_chef(talent) for talent in (4, 9, 10)] == [4 + metier, au_plus, au_plus]
    assert (du_chef(4, (armee,)), du_marechal()) == (4 + presence + metier, (5 + metier, marechal))
    assert _commande(riche, FRANCE) == chez_l_autre, "chez un autre prince, rien ne change"


def test_la_solde_des_compagnies_se_paie_vraiment(riche, regles):
    """Au premier du mois, le trésor donne à chaque homme ce que la loi en dit."""
    riche.armees = [G.Armee(1, SAVOIE, CHAMBERY, 0, ((CHAMBERY, 0, 100),), 1e6, JOUR)]
    riche.monnaie.tresors[SAVOIE] = 1e5
    temoin = copy.deepcopy(riche)
    _donnees(riche, "montres", "compagnies")
    payes = []
    for m in (riche, temoin):
        m.monnaie.comptes = {}
        MO._payer_les_soldes(m, m.monnaie, MO.charger_regles(), {})
        payes.append(-m.monnaie.comptes[SAVOIE][MO.EN_COURS][MO.SOLDE])
    assert payes[1] == pytest.approx(100 * MO.charger_regles().solde["par_homme_et_par_mois"])
    assert payes[0] == pytest.approx(payes[1] * regles.lois["compagnies"].facteurs[L.SOLDE])


# --- Le prix et le temps -------------------------------------------------------------------------------------

def test_l_assemblee_rend_les_lois_plus_cheres_et_le_prix_dit_au_depot_ne_bouge_plus(riche, regles):
    plein, avec = regles.lois["comptes"].cout, O.charger_regles().privileges["assemblee"].facteurs[O.LOIS]
    _deposer(riche, _privilege("assemblee"), _loi("comptes"))
    assert _reserve(riche, "plume") == 900 - plein, "le privilège accordé le même jour ne change pas le prix annoncé"
    assert L.cout(riche, SAVOIE, "mesures") == regles.lois["mesures"].cout * avec > regles.lois["mesures"].cout
    riche.ticks_ecoules += 1
    _deposer(riche, _loi("mesures"))
    assert _reserve(riche, "plume") == 900 - plein - regles.lois["mesures"].cout * avec


def test_les_points_d_une_loi_deposee_ne_paient_rien_d_autre(monde, regles):
    """La réserve ne paie jamais deux fois : une loi, puis une province ou un geste de jauge, dans les deux sens."""
    _jauge(monde, "plume", 85.0)
    I.recevoir_intention(monde, _loi("comptes"))
    ameliorer = {"type": "ameliorer_une_province", "maison": SAVOIE, "cell": CHAMBERY}
    concorde = {"type": "depenser_jauge", "maison": SAVOIE, "geste": "affermir_la_concorde"}
    assert "85" not in _refus(monde, ameliorer) and "5 points disponibles" in _refus(monde, ameliorer)
    assert "5 points disponibles" in _refus(monde, concorde)
    monde.intentions_en_attente = []
    I.recevoir_intention(monde, ameliorer)
    assert "79 points disponibles" in _refus(monde, _loi("comptes"))


def test_un_ordre_se_fait_a_une_loi_avec_les_annees(riche, regles):
    _donnees(riche, "comptes")
    entiere = regles.lois["comptes"].loyaute[O.NOBLESSE]
    lues = []
    for _annee in range(regles.annees_pour_s_y_faire + 1):
        lues.append(_raisons(riche, O.NOBLESSE).get("loi:comptes", 0))
        riche.ticks_ecoules += AN
    assert lues == pytest.approx([entiere * (1 - n / regles.annees_pour_s_y_faire) for n in range(len(lues))]) and lues[0] < 0 == lues[-1]


# --- L'IA ------------------------------------------------------------------------------------------------------

def _tranquille(monde) -> None:
    _chef(monde, SAVOIE, traits=())
    monde.guerres = []
    _sans_points(monde)


def test_l_ia_donne_la_loi_qu_elle_peut_payer_et_la_paie_comme_le_joueur(monde, regles):
    _tranquille(monde)
    assert _decider(monde) == (None, None)
    _jauge(monde, "plume", regles.lois["comptes"].cout)
    intention, raison = _decider(monde)
    assert intention == _loi("comptes") and raison == {"regle": "elle_donne_une_loi", "cout": regles.lois["comptes"].cout}
    _deposer(monde, intention)
    assert set(L.donnees_par(monde, SAVOIE)) == {"comptes"} and _reserve(monde, "plume") == 0


def test_l_ia_ne_compte_pas_les_points_qu_un_autre_geste_du_jour_a_deja_pris(monde, regles):
    _tranquille(monde)
    _jauge(monde, "plume", regles.lois["comptes"].cout + 5)
    ameliorer = {"intention": {"type": "ameliorer_une_province", "maison": SAVOIE, "cell": CHAMBERY}}
    chez_un_autre = {"intention": {"type": "ameliorer_une_province", "maison": FRANCE, "cell": 10322}}
    assert I.points_d_une_intention(monde, ameliorer["intention"]) == {"plume": 6}
    assert _decider(monde, propositions=(ameliorer,)) == (None, None)
    assert _decider(monde, propositions=(chez_un_autre,))[0] == _loi("comptes")
    # Une autre réserve paie encore la sienne.
    _jauge(monde, "sceau", regles.lois["juges"].cout)
    assert _decider(monde, propositions=(ameliorer,))[0] == _loi("juges")


@pytest.mark.parametrize("intention, points", [
    ({"type": "depenser_jauge", "maison": SAVOIE, "geste": "affermir_la_concorde"}, {"plume": 50}),
    ({"type": "proposer_alliance", "maison": SAVOIE, "cible": FRANCE}, {"sceau": 20}),
    ({"type": "garantir", "maison": SAVOIE, "cible": GENEVE}, {"sceau": 15}),
    ({"type": "fixer_impot", "maison": SAVOIE, "niveau": "lourd"}, {})])
def test_ce_que_prendra_une_intention_est_ce_que_son_depot_engage(riche, intention, points):
    assert I.points_d_une_intention(riche, intention) == points
    avant = I.points_libres(riche, SAVOIE)
    I.recevoir_intention(riche, intention)
    assert {r: avant[r] - reste for r, reste in I.points_libres(riche, SAVOIE).items() if avant[r] != reste} == points


@pytest.fixture
def humeurs(monde, monkeypatch):
    """vassal de la Savoie → son humeur, celle qu'on y écrit, 0 sinon."""
    siens, vraie, ecrites = set(D.Lecture(monde).vassaux(SAVOIE)), D.Lecture.humeur, {}
    monkeypatch.setattr(D.Lecture, "humeur", lambda self, vassal: ecrites.get(vassal, 0) if vassal in siens else vraie(self, vassal))
    return ecrites


def test_un_prince_choisit_la_voie_qui_fache_le_moins_et_un_prince_dur_la_premiere(monde, regles, humeurs):
    _tranquille(monde)
    _donnees(monde, "comptes", "juges", "montres", depuis=JOUR - 100 * AN)
    lecture = D.Lecture(monde)
    assert OI.prochaine_loi(lecture, SAVOIE, "sceau") == "coutumes", "la noblesse tient le pays : on garde ses usages"
    _chef(monde, SAVOIE, traits=(O.charger_regles().ia["dur"],))
    _amener(monde, O.NOBLESSE, 0)
    choix = {domaine: OI.prochaine_loi(D.Lecture(monde), SAVOIE, domaine) for domaine in regles.domaines}
    assert choix == {"plume": "chatelains", "sceau": "statuts", "epee": "milices"}, "les premières que les données écrivent"
    # Un ordre qui s'oppose ferme la loi, dur ou pas.
    _amener(monde, O.NOBLESSE, -40)
    assert OI.prochaine_loi(D.Lecture(monde), SAVOIE, "sceau") == "coutumes"


def test_l_ia_attend_pour_une_loi_que_son_pays_ne_supporterait_pas(monde, regles, humeurs, monkeypatch):
    """Aucun prince, pas même un dur, ne donne la loi qui ferait refuser leurs devoirs à trop de ses vassaux, ni celle qui
    rendrait un ordre mécontent ; il la donne dès que son pays la supporte, et rien ne se garde pour elle d'ici là."""
    _tranquille(monde)
    _chef(monde, SAVOIE, traits=(O.charger_regles().ia["dur"],))
    points, refuse = regles.lois["comptes"].loyaute[O.NOBLESSE], V.charger_regles().seuils["refuse"]
    gens = {v: D.Lecture(monde).habitants(v) for v in D.Lecture(monde).vassaux(SAVOIE)}
    moindre, fort = min(gens, key=gens.get), max(gens, key=gens.get)
    part = O.charger_regles().ia["part_qui_refuserait"]
    assert gens[moindre] < part * sum(gens.values()) < gens[fort], "échantillon : un vassal qui ne pèse pas, un autre qui pèse"

    def loi():
        return OI.prochaine_loi(D.Lecture(monde), SAVOIE, "plume")

    assert loi() == "comptes"
    humeurs[moindre] = refuse - points - 1
    assert loi() == "comptes", "un petit vassal qui refuserait n'arrête pas un prince"
    humeurs[fort] = refuse - points - 1
    monde.ticks_ecoules = 5 * AN
    assert loi() is None and OI.a_garder(D.Lecture(monde), SAVOIE, "plume") == 0
    humeurs[fort] = refuse - points
    assert loi() == "comptes" and OI.a_garder(D.Lecture(monde), SAVOIE, "plume") > 0
    # Un ordre qu'elle rendrait mécontent l'arrête aussi.
    humeurs.clear()
    seuil = O.charger_regles().seuils["mecontent"]
    _donnees(monde, "comptes", depuis=0)
    monkeypatch.setattr(D.Lecture, "loyaute", lambda self, maison, ordre: seuil + 5 if ordre == O.VILLES else 0)
    assert regles.lois["chatelains"].loyaute[O.VILLES] == -5 and loi() == "villes_franches"
    monkeypatch.setattr(D.Lecture, "loyaute", lambda self, maison, ordre: seuil + 6 if ordre == O.VILLES else 0)
    assert loi() == "chatelains"


def test_l_ia_met_de_cote_de_quoi_payer_la_prochaine_loi(monde, regles):
    _tranquille(monde)
    cout, delai = regles.lois["comptes"].cout, O.charger_regles().ia["annees_entre_deux_lois"]
    gardes = []
    for annees in (1, 2, delai, 2 * delai):
        monde.ticks_ecoules = annees * AN
        gardes.append(OI.a_garder(D.Lecture(monde), SAVOIE, "plume"))
    assert gardes == pytest.approx([cout / delai, 2 * cout / delai, cout, cout])
    monde.ticks_ecoules = AN
    _jauge(monde, "plume", cout)
    assert OI.a_garder(D.Lecture(monde), SAVOIE, "plume") == cout, "la loi payable ne s'entame plus"
    assert OI.a_garder(D.Lecture(monde), NICE, "plume") == 0, "un vassal ne donne pas de loi"
    _donnees(monde, *(loi for loi in regles.lois if loi not in ("villes_franches", "coutumes", "compagnies")))
    assert OI.a_garder(D.Lecture(monde), SAVOIE, "plume") == 0, "elle n'en a plus à donner"


def test_l_ia_n_ameliore_pas_ses_provinces_avec_la_plume_de_sa_loi(monde, regles):
    """La Plume qui dépasse le plus cher des gestes de jauge va aux provinces, sauf ce qui attend la loi."""
    _tranquille(monde)
    des_jauges = J.charger_regles()
    plus_cher = max(geste["cout"].get("plume", 0) for geste in des_jauges.gestes.values())
    maison = next(m for m in monde.maisons if m.id == SAVOIE)

    class Fiche:
        sorte, id = maison.sorte, maison.id

    def ameliore(plume):
        _jauge(monde, "plume", plume)
        return IA._proposition_d_amelioration(monde, Fiche, SAVOIE, des_jauges, D.Lecture(monde))

    premier = des_jauges.amelioration["cout_premier_niveau"]
    assert ameliore(plus_cher + regles.lois["comptes"].cout + premier - 1) is None
    assert ameliore(plus_cher + regles.lois["comptes"].cout + premier) is not None


# --- Le monde gardé ------------------------------------------------------------------------------------------------

def test_les_lois_se_gardent_avec_la_partie_et_se_lisent_dans_la_photographie(monde):
    assert "lois" not in monde.to_dict()
    _donnees(monde, "comptes", "juges")
    document = monde.to_dict()["lois"]
    assert document == {SAVOIE: {"comptes": JOUR, "juges": JOUR}}
    json.dumps(document)
    relu = pickle.loads(pickle.dumps(monde))
    assert relu.lois == monde.lois and relu.to_dict() == monde.to_dict() and "lois" not in sauvegarde.DERIVES
    _tenu(relu, "assemblee")
    assert L.cout(relu, SAVOIE, "mesures") > L.cout(monde, SAVOIE, "mesures")
