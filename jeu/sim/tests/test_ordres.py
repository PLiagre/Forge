"""Les trois ordres d'un pays (`sim/ordres.py`, `sim/ordres_ia.py`).

- La loyauté : une somme de raisons nommées, chacune née de son fait et de lui seul ; celle de la noblesse est l'humeur de ses vassaux.
- Le poids : ce que chaque ordre tient du pays, lu sur ses gens et sur ses pièces.
- Le mois : un ordre fidèle, mécontent ou en colère change des taux là où il vit, et une jauge du pays.
- Les privilèges : ce qu'ils rapportent et ce qu'ils coûtent, un par an, et le souvenir de celui qu'on reprend.
- L'IA : le même chemin que le joueur, et le caractère du prince.
"""
import copy
import json
import math
import pickle
import random
import tomllib

import pytest

from sim import (batiments as B, diplomatie as D, engine, gestes_d_etat as GE, guerre as G, intentions as I, jauges as J, lois as L,
                 modificateurs as M, monnaie as MO, ordres as O, ordres_ia as OI, papes as P, sauvegarde, vassalite as V)
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.ia import _jour_de_la_part
from sim.tests.test_guerre import _illisible
from sim.tests.test_vassalite import (AN, FRANCE, GENEVE, JOUR, MILAN, NICE, PLUS_TARD, SAVOIE, _chef, _deposer, _jauge, _porter, _refus,
                                      _un_mois)
from sim.world import World

EGLISE, CHAMBERY, TERRE_DE_BOURG, TERRE_D_AOSTE = "institution-17", 10433, 10434, 10444


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return O.charger_regles()


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    return monde


def _document():
    with open(O._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _raisons(monde, ordre, maison=SAVOIE) -> dict:
    return {r["regle"]: r["points"] for r in D.Lecture(monde).raisons_de_l_ordre(maison, ordre)}


def _loyaute(monde, ordre, maison=SAVOIE) -> float:
    return D.Lecture(monde).loyaute(maison, ordre)


def _amener(monde, ordre, loyaute, maison=SAVOIE) -> None:
    """Un souvenir qui porte cet ordre à tant de loyauté ; la noblesse pense comme ses vassaux, chacun y va du même."""
    manque = loyaute - _loyaute(monde, ordre, maison)
    O.retenir(monde, maison, ordre, "epreuve", "Épreuve", manque, PLUS_TARD)


def _privilege(privilege, accorde=True, maison=SAVOIE) -> dict:
    return {"type": GE.ACCORDER_A_UN_ORDRE, "maison": maison, "privilege": privilege, "accorde": accorde}


def _tenu(monde, privilege, depuis=JOUR, maison=SAVOIE) -> None:
    """Le privilège déjà accordé à ce tick, ses taux posés."""
    present, monde.ticks_ecoules = monde.ticks_ecoules, depuis
    O.accorder(monde, maison, privilege, True)
    monde.ticks_ecoules = present


def _taux(monde, grandeur, cell_id, rang) -> float:
    """Ce que tous les modificateurs font de cette grandeur en ce lieu."""
    return M.facteurs_du_monde(monde).get(grandeur, {}).get((cell_id, rang), 1)


# --- Les données ----------------------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("seuils", "fidele"), "x", "seuils.fidele"),
    (("seuils", "mecontent"), 30, "seuils"),
    (("poids", "clerge"), -1, "poids.clerge"),
    (("ordres", "villes", "portee"), "pays", "ordres.villes.portee"),
    (("ordres", "villes", "oppose"), " ", "ordres.villes.oppose"),
    (("ordres", "villes", "fidele", "modificateurs"), {"bonheur": 0.1}, "bonheur"),
    (("ordres", "villes", "fidele", "modificateurs"), {"ventes": 0}, "ordres.villes.fidele"),
    (("ordres", "clerge", "colere", "jauges"), {"gloire": 1}, "ordres.clerge.colere.jauges"),
    (("raisons", "villes", "impot", "niveaux"), {"leger": 1}, "raisons.villes.impot.niveaux"),
    (("raisons", "villes", "batiments", "batiments"), ["palais"], "palais"),
    (("prince", "clerge"), {"beau": 5}, "prince.clerge"),
    (("privileges", "milice", "ordre"), "paysans", "privileges.milice.ordre"),
    (("privileges", "milice", "loyaute"), {"villes": -1}, "privileges.milice.loyaute"),
    (("privileges", "exemption_de_taille", "dus"), -1, "privileges.exemption_de_taille.dus"),
    (("regles_des_privileges", "repris_points"), math.nan, "repris_points"),
    (("ia", "dur"), "beau", "ia.dur"),
    (("ia", "part_qui_refuserait"), 10, "ia.part_qui_refuserait"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    O.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(O.OrdreInvalide, match=motif):
        O.lire_regles(document)
    sans = _document()
    del sans[chemin[0]]
    with pytest.raises(O.OrdreInvalide, match="attendus"):
        O.lire_regles(sans)


# --- La loyauté --------------------------------------------------------------------------------------

def _guerre(contre, annees=0):
    def changer(monde):
        monde.guerres = [G.Guerre(90, contre, SAVOIE, JOUR)]
        monde.ticks_ecoules += annees * AN
    return changer


def _batir(*natures):
    def changer(monde):
        monde.batiments_de_province = [*monde.batiments_de_province, *(
            B.BatimentDeProvince(100 + n, nature, cell_id, SAVOIE, 1, 1, False, 0, 1) for n, (nature, cell_id) in enumerate(natures))]
    return changer


def _affamer(monde):
    from sim.evenements import IDENTIFIANT_FAMINE, SOURCE_FAMINE
    M.poser(monde, IDENTIFIANT_FAMINE, SOURCE_FAMINE, {"lieu": [CHAMBERY, 0]})


def _part_de_chambery(monde) -> float:
    bourgs = D.Lecture(monde).bourgs(SAVOIE)
    gens = {cid: monde.cells[cid].lieux[0].population for cid in bourgs}
    assert len(bourgs) == 3
    return gens[CHAMBERY] / sum(gens.values())


def _regler(cle, valeur):
    return lambda monde: setattr(monde.monnaie, cle, {**getattr(monde.monnaie, cle), SAVOIE: valeur})


DES_VILLES = {
    "impot": (lambda m: MO.fixer_impot(m, SAVOIE, "lourd"), lambda _m, r: r["impot"].niveaux["lourd"]),
    "peages": (lambda m: m.negoce.peages.update({SAVOIE: "franchise"}), lambda _m, r: r["peages"].niveaux["franchise"]),
    "foires": (lambda m: m.negoce.foires.update({CHAMBERY: 0, TERRE_D_AOSTE: 0}), lambda _m, r: 2 * r["foires"].points),
    "batiments": (_batir(("marche", CHAMBERY), ("halle", TERRE_D_AOSTE)), lambda _m, r: 2 * r["batiments"].points),
    "concorde": (lambda m: _jauge(m, "concorde", -2.0), lambda _m, r: -2 * r["concorde"].points),
    "famine": (_affamer, lambda m, r: r["famine"].points * _part_de_chambery(m)),
    "monnaie": (lambda m: m.dettes.affaiblies.update({SAVOIE: JOUR}), lambda _m, r: r["monnaie"].points),
    "banqueroute": (lambda m: m.dettes.banqueroutes.update({SAVOIE: JOUR}), lambda _m, r: r["banqueroute"].points),
    "guerre": (_guerre(MILAN, 2), lambda _m, r: 2 * r["guerre"].points),
}
DU_CLERGE = {
    "impot": (lambda m: MO.fixer_impot(m, SAVOIE, "ecrasant"), lambda _m, r: r["impot"].niveaux["ecrasant"]),
    "droit": (lambda m: _jauge(m, "droit", 80.0), lambda _m, r: 30 * r["droit"].points),
    "batiments": (_batir(("hospice", TERRE_D_AOSTE), ("hotel_dieu", CHAMBERY)), lambda _m, r: 2 * r["batiments"].points),
    "eglise": (_guerre(EGLISE), lambda _m, r: r["eglise"].points),
    "sans_pape": (lambda m: P._suivre(m, SAVOIE, P.NEUTRE), lambda _m, r: r["sans_pape"].points),
    "excommunie": (lambda m: P._excommunier(m, SAVOIE, P.COLERE), lambda _m, r: r["excommunie"].points),
}
CAUSES = [(O.VILLES, regle, *cause) for regle, cause in DES_VILLES.items()] + [(O.CLERGE, regle, *cause) for regle, cause in DU_CLERGE.items()]


@pytest.fixture
def tranquille(monde):
    """La Savoie dont nul ordre n'a encore rien à dire : un prince sans caractère, en paix, sans foire ni bâtiment."""
    _chef(monde, SAVOIE, traits=())
    monde.guerres = [g for g in monde.guerres if SAVOIE not in (g.agresseur, g.defenseur)]
    for nom, neutre in (("concorde", 0.0), ("droit", 50.0), ("renom", 0.0)):
        _jauge(monde, nom, neutre)
    return monde


@pytest.mark.parametrize("ordre, regle, changer, attendus", CAUSES, ids=[f"{o}-{r}" for o, r, *_ in CAUSES])
def test_une_raison_nait_de_son_fait_et_de_lui_seul(tranquille, regles, ordre, regle, changer, attendus):
    avant = _raisons(tranquille, ordre)
    assert regle not in avant
    changer(tranquille)
    apres = _raisons(tranquille, ordre)
    assert apres.pop(regle) == pytest.approx(attendus(tranquille, regles.raisons[ordre]))
    assert apres == pytest.approx(avant), "aucune autre raison ne bouge"


def test_toutes_les_raisons_des_donnees_sont_prouvees(regles):
    assert set(DES_VILLES) == set(regles.raisons[O.VILLES]) and set(DU_CLERGE) == set(regles.raisons[O.CLERGE])


@pytest.mark.parametrize("ordre, trait", [(O.VILLES, "eloquent"), (O.VILLES, "cassant"), (O.CLERGE, "lettre"), (O.CLERGE, "brouillon")])
def test_le_caractere_du_prince_compte(tranquille, regles, ordre, trait):
    avant = _loyaute(tranquille, ordre)
    _chef(tranquille, SAVOIE, traits=(trait,))
    assert _loyaute(tranquille, ordre) - avant == regles.prince[ordre][trait] != 0


def test_une_raison_qui_grandit_s_arrete_a_sa_borne(tranquille, regles):
    regle = regles.raisons[O.VILLES]["guerre"]
    lues = []
    _guerre(MILAN)(tranquille)
    for _annee in range(6):
        lues.append(_raisons(tranquille, O.VILLES).get("guerre", 0))
        tranquille.ticks_ecoules += AN
    assert lues == [max(-regle.au_plus, regle.points * n) for n in range(6)] and lues[-1] == lues[-2] == -regle.au_plus
    tranquille.guerres = []
    _batir(*(("marche", cid) for cid in (CHAMBERY, TERRE_DE_BOURG, TERRE_D_AOSTE)), *(("halle", cid) for cid in (CHAMBERY, TERRE_DE_BOURG)))(tranquille)
    batis = regles.raisons[O.VILLES]["batiments"]
    assert _raisons(tranquille, O.VILLES)["batiments"] == batis.au_plus < 5 * batis.points


def test_la_noblesse_pense_ce_que_pensent_ses_vassaux_chacun_pour_ses_gens(monde):
    lecture = D.Lecture(monde)
    vassaux = lecture.vassaux(SAVOIE)
    gens = {v: lecture.habitants(v) for v in vassaux}
    assert len(vassaux) == 11 and len(set(gens.values())) > 5
    moyenne = sum(lecture.humeur(v) * gens[v] for v in vassaux) / sum(gens.values())
    assert lecture.loyaute(SAVOIE, O.NOBLESSE) == pytest.approx(moyenne)
    # Un grand vassal y pèse plus qu'un petit.
    grand, petit = max(gens, key=gens.get), min(gens, key=gens.get)
    ecarts = {}
    for vassal in (grand, petit):
        autre = copy.deepcopy(monde)
        _porter(autre, vassal, lecture.humeur(vassal) - 50)
        ecarts[vassal] = _loyaute(autre, O.NOBLESSE) - moyenne
    assert ecarts == pytest.approx({v: -50 * gens[v] / sum(gens.values()) for v in ecarts}) and ecarts[grand] < ecarts[petit] < 0


def test_ce_que_pense_toute_la_noblesse_pese_sur_chacun_de_ses_vassaux(monde, regles):
    avant = {v: D.Lecture(monde).humeur(v) for v in D.Lecture(monde).vassaux(SAVOIE)}
    chez_l_autre = {v: D.Lecture(monde).humeur(v) for v in D.Lecture(monde).vassaux(FRANCE)}
    _tenu(monde, "assemblee")
    gagne = regles.privileges["assemblee"].loyaute[O.NOBLESSE]
    assert {v: D.Lecture(monde).humeur(v) for v in avant} == pytest.approx({v: h + gagne for v, h in avant.items()})
    assert {v: D.Lecture(monde).humeur(v) for v in chez_l_autre} == chez_l_autre, "les vassaux d'un autre prince n'en savent rien"


# --- Le poids -----------------------------------------------------------------------------------------

def test_chaque_ordre_pese_ce_qu_il_tient_du_pays(depart, regles):
    lecture = D.Lecture(depart)
    poids = lecture.poids_des_ordres(SAVOIE)
    chez_ses_vassaux = sum(lecture.habitants(v) for v in lecture.vassaux(SAVOIE))
    assert poids[O.NOBLESSE] == pytest.approx(chez_ses_vassaux / lecture.habitants(SAVOIE)) and 0.5 < poids[O.NOBLESSE] < 1
    siens = [(cid, lieu.rang) for cid, cellule in depart.cells.items() for lieu in cellule.lieux if lieu.maitre and lecture.tete(lieu.maitre) == SAVOIE]
    pieces = {(cid, rang): depart.monnaie.bourses[cid][rang] for cid, rang in siens}
    assert poids[O.VILLES] == pytest.approx(sum(p for (_cid, rang), p in pieces.items() if rang == 0) / sum(pieces.values()))
    assert poids[O.CLERGE] == regles.poids[O.CLERGE]
    # Un pays sans vassal n'a pas de noblesse, un pays sans bourg n'a pas de ville.
    assert set(lecture.poids_des_ordres(GENEVE)) == {O.CLERGE} and not lecture.vassaux(GENEVE) and not lecture.bourgs(GENEVE)
    assert lecture.loyaute(GENEVE, O.NOBLESSE) is None


# --- Le mois -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ordre", O.ORDRES)
@pytest.mark.parametrize("loyaute, etat", [(24.5, None), (25.5, O.FIDELE), (-24.5, None), (-25.5, O.MECONTENT), (-49, O.MECONTENT), (-51, O.COLERE)])
def test_un_mois_de_loyaute_fait_un_ordre_fidele_mecontent_ou_en_colere(monde, ordre, loyaute, etat):
    _amener(monde, ordre, loyaute)
    _un_mois(monde)
    lu = monde.ordres.etats.get(SAVOIE, {}).get(ordre)
    assert (None if lu is None else lu[0]) == etat
    poses = [p for p in monde.modificateurs if p.source == f"{O.SOURCE}:{ordre}:{SAVOIE}"]
    attendus = {} if etat is None else O.charger_regles().ordres[ordre].etats[etat].effets.modificateurs
    assert {(p.cible, p.grandeur): p.valeur for p in poses} == {((portee, SAVOIE), g): v for portee, taux in attendus.items() for g, v in taux.items()}


def test_un_ordre_change_des_taux_la_ou_il_vit_et_nulle_part_ailleurs(monde, regles):
    """La noblesse en colère vide les fiefs d'hommes, les villes en colère ferment leurs étals ; Chambéry est au prince."""
    regles_de_guerre = G.charger_regles()
    lieux = {(cid, lieu.rang): lieu.maitre for cid in (CHAMBERY, TERRE_D_AOSTE) for lieu in monde.cells[cid].lieux
             if lieu.maitre and D.Lecture(monde).tete(lieu.maitre) == SAVOIE}
    fief = next(cle for cle, maitre in lieux.items() if maitre != SAVOIE and cle[1] == 0)
    avant = {g: {cle: _taux(monde, g, *cle) for cle in lieux} for g in ("levee", "ventes")}
    hommes = G.hommes_du_pays_maximum(monde, SAVOIE, regles_de_guerre)
    _amener(monde, O.NOBLESSE, -80)
    _amener(monde, O.VILLES, -80)
    _un_mois(monde)
    levee = regles.ordres[O.NOBLESSE].etats[O.COLERE].effets.modificateurs["fiefs"]["levee"]
    ventes = regles.ordres[O.VILLES].etats[O.COLERE].effets.modificateurs["bourgs"]["ventes"]
    for cle, maitre in lieux.items():
        assert _taux(monde, "levee", *cle) - avant["levee"][cle] == pytest.approx(levee if maitre != SAVOIE else 0)
        assert _taux(monde, "ventes", *cle) - avant["ventes"][cle] == pytest.approx(ventes if cle[1] == 0 else 0)
    assert (CHAMBERY, 0) in lieux and lieux[CHAMBERY, 0] == SAVOIE and fief[0] == TERRE_D_AOSTE
    assert G.hommes_du_pays_maximum(monde, SAVOIE, regles_de_guerre) < 0.75 * hommes


@pytest.mark.parametrize("ordre, loyaute, jauge", [(O.NOBLESSE, -80, "concorde"), (O.VILLES, -80, "concorde"), (O.CLERGE, -80, "droit"), (O.CLERGE, 60, "droit")])
def test_un_ordre_fait_deriver_une_jauge_au_premier_du_mois(monde, regles, ordre, loyaute, jauge):
    temoin = copy.deepcopy(monde)
    _amener(monde, ordre, loyaute)
    for m in (monde, temoin):
        _un_mois(m)
        J.mettre_a_jour(m)
    etat = O.etat_de(loyaute)
    attendu = regles.ordres[ordre].etats[etat].effets.jauges[jauge]
    lus = [J.etat(m, SAVOIE, J.charger_regles())[jauge] for m in (monde, temoin)]
    assert lus[0] - lus[1] == pytest.approx(attendu) and attendu != 0


def test_l_etat_garde_son_premier_jour_et_ses_taux_s_en_vont_quand_l_ordre_se_calme(monde):
    _amener(monde, O.VILLES, -30)
    _un_mois(monde)
    poses = [p for p in monde.modificateurs if p.source.startswith(f"{O.SOURCE}:")]
    monde.ticks_ecoules += 30
    _un_mois(monde)
    assert monde.ordres.etats[SAVOIE][O.VILLES] == (O.MECONTENT, JOUR)
    assert [p for p in monde.modificateurs if p.source.startswith(f"{O.SOURCE}:")] == poses and poses
    _amener(monde, O.VILLES, -60)
    _un_mois(monde)
    assert monde.ordres.etats[SAVOIE][O.VILLES] == (O.COLERE, JOUR + 30)
    _amener(monde, O.VILLES, 0)
    _un_mois(monde)
    assert O.VILLES not in monde.ordres.etats.get(SAVOIE, {})
    assert not any(p.source.startswith(f"{O.SOURCE}:{O.VILLES}:{SAVOIE}") for p in monde.modificateurs)


def test_un_mois_ou_rien_ne_change_ne_refait_pas_la_liste_des_modificateurs(monde):
    _amener(monde, O.VILLES, -30)
    _un_mois(monde)
    poses, monde.ticks_ecoules = monde.modificateurs, monde.ticks_ecoules + 30
    _un_mois(monde)
    assert monde.modificateurs is poses, "les lectures gardées d'après cette liste restent bonnes"


# --- Les privilèges ---------------------------------------------------------------------------------------

def test_un_privilege_pose_ses_taux_et_s_en_va_avec_eux(monde, regles):
    avant, taux = _loyaute(monde, O.VILLES), _taux(monde, "ventes", CHAMBERY, 0)
    _deposer(monde, _privilege("marches_francs"))
    milice, francs = regles.privileges["milice"], regles.privileges["marches_francs"]
    assert O.privileges_de(monde, SAVOIE) == {"marches_francs": JOUR}
    assert _loyaute(monde, O.VILLES) - avant == pytest.approx(francs.loyaute[O.VILLES])
    assert _taux(monde, "ventes", CHAMBERY, 0) - taux == pytest.approx(francs.effets.modificateurs["bourgs"]["ventes"])
    assert "trop tôt : un seul par an, encore 365 jours" == _refus(monde, _privilege("milice"))
    monde.ticks_ecoules += AN
    _deposer(monde, _privilege("milice"))
    assert _loyaute(monde, O.VILLES) - avant == pytest.approx(francs.loyaute[O.VILLES] + milice.loyaute[O.VILLES])
    assert _refus(monde, _privilege("marches_francs", accorde=False)) == "trop tôt : il se garde quelques années, encore 4 ans"
    monde.ticks_ecoules = JOUR + 5 * AN
    _deposer(monde, _privilege("marches_francs", accorde=False))
    assert set(O.privileges_de(monde, SAVOIE)) == {"milice"}
    assert _taux(monde, "ventes", CHAMBERY, 0) == pytest.approx(taux)
    amer = _raisons(monde, O.VILLES)["repris:marches_francs"]
    assert amer == regles.des_privileges["repris_points"] < 0
    monde.ticks_ecoules += 5 * AN
    assert _raisons(monde, O.VILLES)["repris:marches_francs"] == pytest.approx(amer / 2)
    monde.ticks_ecoules += 5 * AN
    assert "repris:marches_francs" not in _raisons(monde, O.VILLES)
    _un_mois(monde)
    assert not monde.ordres.memoires.get(SAVOIE), "un souvenir éteint quitte le monde"


@pytest.mark.parametrize("privilege", sorted(O.charger_regles().privileges))
def test_chaque_privilege_change_ce_qu_il_dit(monde, regles, privilege):
    voulu = regles.privileges[privilege]
    temoin = copy.deepcopy(monde)
    _deposer(monde, _privilege(privilege))
    for ordre in O.ORDRES:
        assert _loyaute(monde, ordre) - _loyaute(temoin, ordre) == pytest.approx(voulu.loyaute.get(ordre, 0))
    poses = {(p.cible, p.grandeur): p.valeur for p in monde.modificateurs if p.source == f"{O.SOURCE_D_UN_PRIVILEGE}:{privilege}:{SAVOIE}"}
    assert poses == {((portee, SAVOIE), g): v for portee, taux in voulu.effets.modificateurs.items() for g, v in taux.items()}
    for cle in (V.DUS, V.HOMMES):
        assert V.facteurs(monde, cle).get(NICE, 1) == pytest.approx(voulu.facteurs.get(cle, 1))
        assert not set(V.facteurs(monde, cle)) - set(D.Lecture(monde).vassaux(SAVOIE))
    assert L.cout(monde, SAVOIE, "comptes") / L.cout(temoin, SAVOIE, "comptes") == pytest.approx(voulu.facteurs.get(O.LOIS, 1))
    for m in (monde, temoin):
        J.mettre_a_jour(m)
    lues = [J.etat(m, SAVOIE, J.charger_regles()) for m in (monde, temoin)]
    # Le Droit et la Concorde bougent aussi d'eux-mêmes, du même pas dans les deux mondes.
    assert {j: lues[0][j] - lues[1][j] for j in J.charger_regles().jauges} == pytest.approx(
        {j: voulu.effets.jauges.get(j, 0) for j in J.charger_regles().jauges})
    assert poses or voulu.facteurs or voulu.effets.jauges, "un privilège qui ne change rien ne coûte rien"


REFUS = [
    (None, _privilege("tout"), "privilège inconnu"),
    (None, _privilege("milice", accorde=False), "ce privilège n'est pas accordé"),
    (lambda m: _tenu(m, "milice", JOUR - 400), _privilege("milice"), "ce privilège est déjà accordé"),
    (lambda m: _tenu(m, "milice", JOUR - 400), _privilege("milice", accorde=False), "trop tôt : il se garde quelques années, encore 4 ans"),
    (lambda m: _tenu(m, "milice", JOUR - 1), _privilege("assemblee"), "trop tôt : un seul par an, encore 364 jours"),
    (None, _privilege("assemblee", maison=GENEVE), "vous n'avez pas de vassal"),
    (None, _privilege("milice", maison=GENEVE), "votre pays n'a pas de bourg"),
    (None, _privilege("milice", maison=NICE), "c'est le droit du prince du pays"),
    (None, {**_privilege("milice"), "accorde": 1}, "accorde : vrai ou faux attendu"),
    (lambda m: I.recevoir_intention(m, _privilege("assemblee")), _privilege("milice"), "votre parole est déjà partie"),
]


@pytest.mark.parametrize("changer, intention, motif", REFUS, ids=[str(i) for i in range(len(REFUS))])
def test_un_privilege_se_refuse_avec_sa_raison(monde, changer, intention, motif):
    if changer is not None:
        changer(monde)
    refus = _refus(monde, intention)
    assert motif in refus
    if not ("inconnu" in motif or "attendu" in motif):
        assert not _illisible(refus), refus


# --- L'IA ------------------------------------------------------------------------------------------------------

def _decider(monde, maison=SAVOIE, joueur=None, pleine=True, propositions=()):
    while not _jour_de_la_part(maison, monde.ticks_ecoules):
        monde.ticks_ecoules += 1
    lues = OI.decider(D.Lecture(monde), toutes_les_maisons_de_l_ia(monde), joueur, pleine, propositions)
    return next(((d["intention"], d["raison"]) for d in lues if d["intention"]["maison"] == maison), (None, None))


def _sans_points(monde) -> None:
    for reserve in J.charger_regles().points:
        _jauge(monde, reserve, 0.0)


def test_un_prince_gagne_l_ordre_qui_lui_echappe_et_un_prince_dur_ne_cede_rien(tranquille, regles):
    _sans_points(tranquille)
    assert _decider(tranquille) == (None, None), "nul ordre ne lui échappe, et il n'a pas de quoi donner une loi"
    _amener(tranquille, O.VILLES, regles.ia["loyaute_a_gagner"] - 1)
    intention, raison = _decider(tranquille)
    assert intention["type"] == GE.ACCORDER_A_UN_ORDRE and intention["accorde"] and raison["regle"] == "elle_gagne_un_ordre"
    assert regles.privileges[intention["privilege"]].ordre == O.VILLES
    _deposer(tranquille, intention)
    tranquille.ticks_ecoules += 1
    assert _decider(tranquille) == (None, None), "un privilège par an"
    _chef(tranquille, SAVOIE, traits=(regles.ia["dur"],))
    tranquille.ticks_ecoules += AN
    assert _decider(tranquille) == (None, None)


def test_un_prince_dur_reprend_le_privilege_de_qui_l_aime_assez(tranquille, regles):
    _sans_points(tranquille)
    _tenu(tranquille, "dime_levee", JOUR - 6 * AN)
    _amener(tranquille, O.CLERGE, regles.ia["loyaute_pour_reprendre"] + 10)
    assert _decider(tranquille) == (None, None), "un prince sans dureté n'y touche pas"
    _chef(tranquille, SAVOIE, traits=(regles.ia["dur"],))
    _amener(tranquille, O.CLERGE, regles.ia["loyaute_pour_reprendre"] + 10)
    intention, raison = _decider(tranquille)
    assert intention == _privilege("dime_levee", accorde=False) and raison["regle"] == "elle_reprend_un_privilege"
    _amener(tranquille, O.CLERGE, regles.ia["loyaute_pour_reprendre"] - 10)
    tranquille.ticks_ecoules += 1
    assert _decider(tranquille) == (None, None)


def test_l_ia_ne_decide_rien_pour_le_joueur_ni_avant_que_le_mois_soit_plein(tranquille, regles):
    _amener(tranquille, O.VILLES, regles.ia["loyaute_a_gagner"] - 1)
    temoin = copy.deepcopy(tranquille)
    assert _decider(temoin)[0] is not None
    assert _decider(copy.deepcopy(tranquille), joueur=SAVOIE) == (None, None)
    assert _decider(copy.deepcopy(tranquille), pleine=False) == (None, None)


# --- Le monde entier -----------------------------------------------------------------------------------------------

def test_les_ordres_se_gardent_avec_la_partie_et_se_lisent_dans_la_photographie(monde):
    assert "ordres" not in monde.to_dict(), "rien ne s'est encore passé"
    _tenu(monde, "assemblee", JOUR - 400)
    _amener(monde, O.VILLES, -30)
    _un_mois(monde)
    document = monde.to_dict()["ordres"]
    assert document["privileges"] == {SAVOIE: {"assemblee": JOUR - 400}} and document["etats"][SAVOIE]["villes"] == [O.MECONTENT, JOUR]
    assert [m["ordre"] for m in document["memoires"][SAVOIE]] == [O.VILLES]
    json.dumps(document)
    relu = pickle.loads(pickle.dumps(monde))
    assert relu.ordres == monde.ordres and relu.to_dict() == monde.to_dict() and "ordres" not in sauvegarde.DERIVES
    assert _loyaute(relu, O.VILLES) == _loyaute(monde, O.VILLES)


def test_un_monde_bati_a_la_main_n_a_pas_d_ordres(monde):
    monde.ordres = None
    assert O.ordres_de(monde) is None and O.privileges_de(monde, SAVOIE) == {} and O.derives_du_mois(monde, SAVOIE) == {}
    O.juger(D.Lecture(monde))
    assert not any(p.source.startswith(f"{O.SOURCE}:") for p in monde.modificateurs)
    assert _refus(monde, _privilege("milice")) == "ce monde n'a pas d'ordres"


def test_trente_jours_d_ordres_en_colere_ne_creent_ni_ne_perdent_une_piece(monde):
    for ordre in O.ORDRES:
        _amener(monde, ordre, -70)
    _tenu(monde, "exemption_de_taille", JOUR - 400)
    rng, etat = random.Random(0), monde.monnaie
    for _ in range(30):
        J.avant_le_tick(monde)
        engine.tick(monde, rng)
    assert set(monde.ordres.etats[SAVOIE]) == set(O.ORDRES)
    assert abs(MO.total(etat) - (etat.depart + etat.frappe - etat.perdu - etat.en_orient)) < 1e-6 * MO.total(etat)
