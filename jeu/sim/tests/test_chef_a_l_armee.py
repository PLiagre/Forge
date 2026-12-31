"""Le chef à la tête de son armée (`gestes_de_la_famille.py`, `rencontres.py`, `famille_vie.py`, `famille_ia.py`).

- Le geste et ses refus ; il rentre d'un jour à l'autre, et la mort, la succession ou l'armée dissoute l'en retirent.
- Présent, il donne à son camp sa compétence et plus ; sans lui, le meilleur de qui gouverne et du maréchal.
- Après la bataille il peut être tué ou blessé ; sans chef présent, rien ne change.

Milan et Florence sont en guerre dès 1400 ; Jean Galéas Visconti a deux fils pour héritiers.
"""
import copy
import json
import random
from dataclasses import replace

import pytest

import sim.constants as c
from sim import alertes, engine, famille as F, famille_ia as IAF, famille_servie as S, famille_vie as V, guerre as G, ia as IA
from sim import intentions as I, jauges as J, rencontres as R, sauvegarde as SV, siege as SI
from sim.noms import noms_depuis_monde
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.tests.test_rencontres import CAPITALE_DE_FLORENCE, CAPITALE_DE_MILAN, FLORENCE, MILAN, _lever
from sim.world import World

SAVOIE = "grande-12"
GALEAS, GIAN_MARIA, CATERINA = "personne-grande-10", "personne-gian-maria", "personne-caterina-visconti"
CHEZ_MILAN, CHEZ_FLORENCE = (CAPITALE_DE_MILAN, 0), (CAPITALE_DE_FLORENCE, 0)
MENER = "mener_l_armee"
GUERRE = J.charger_regles().domaines.index("guerre")


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    """Le duc de Milan, bon à la guerre, sans trait, et une armée de mille hommes à son siège."""
    monde = copy.deepcopy(depart)
    _guerrier(monde, GALEAS, 6)
    _lever(monde, MILAN, 1000, CHEZ_MILAN)
    return monde


@pytest.fixture
def forcer(monkeypatch):
    """Remplace des valeurs de `[a_l_armee]`."""
    regles = F.charger_regles()
    monkeypatch.setattr(F, "regles_de_la_famille", lambda: regles)

    def forcer(**valeurs):
        regles["a_l_armee"] = {**regles["a_l_armee"], **valeurs}

    return forcer


def _sorts(forcer, meurt=0, blesse=0):
    forcer(meurt_vainqueur=meurt, meurt_vaincu=meurt, blesse_vainqueur=blesse, blesse_vaincu=blesse, par_part_des_pertes=0)


def _changer(monde, identifiant, **champs):
    F.ecrire(monde.famille, replace(monde.famille.personnes[identifiant], **champs))


def _guerrier(monde, identifiant, talent, traits=()):
    talents = list(monde.famille.personnes[identifiant].talents)
    talents[GUERRE] = float(talent)
    _changer(monde, identifiant, talents=tuple(talents), traits=traits)


def _intention(armee=0, mene=True, maison=MILAN):
    return {"type": MENER, "maison": maison, "armee": armee, "mene": mene}


def _refus(monde, *arguments, **options) -> str:
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, _intention(*arguments, **options))
    return str(refus.value)


def _appliquer(monde):
    gestes, monde.intentions_en_attente = monde.intentions_en_attente, []
    for geste in gestes:
        geste.appliquer(monde)


def _mener(monde, armee=0, mene=True, maison=MILAN):
    I.recevoir_intention(monde, _intention(armee, mene, maison))
    _appliquer(monde)


def _placer(monde, armee, lieu):
    G._remplacer(monde, replace(R._armee(monde, armee), cell_id=lieu[0], rang=lieu[1]))


def _face_a_face(monde, mene=True, hommes=1000):
    """Devant Florence, l'armée de Milan (0), menée par son duc avec `mene`, et celle de Florence (1)."""
    monde = copy.deepcopy(monde)
    if mene:
        _mener(monde)
    _placer(monde, 0, CHEZ_FLORENCE)
    _lever(monde, FLORENCE, hommes, CHEZ_FLORENCE)
    return monde


def _camp(monde, maison=MILAN, engagement=0):
    return next(camp for camp in monde.batailles[engagement].camps if camp.maison == maison)


# --- Le geste ----------------------------------------------------------------------------

def test_le_chef_prend_la_tete_et_rentre_d_un_jour_a_l_autre(monde):
    I.recevoir_intention(monde, _intention())
    assert monde.famille.meneurs == {}
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    assert monde.famille.meneurs == {0: GALEAS}
    assert monde.to_dict()["famille"]["meneurs"] == [{"armee": 0, "personne": GALEAS}]
    # Il rentre de n'importe où.
    _placer(monde, 0, CHEZ_FLORENCE)
    _mener(monde, mene=False)
    assert monde.famille.meneurs == {} and "meneurs" not in monde.to_dict()["famille"]


def test_il_prend_la_tete_avant_la_marche_du_jour(monde):
    I.recevoir_intention(monde, {"type": "marcher", "maison": MILAN, "armee": 0, "cell": CAPITALE_DE_FLORENCE, "rang": 0})
    I.recevoir_intention(monde, _intention())
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    armee = R._armee(monde, 0)
    assert (armee.cell_id, armee.avance_km) != (CAPITALE_DE_MILAN, 0) and monde.famille.meneurs == {0: GALEAS}


@pytest.mark.parametrize("preparer, arguments, raison", [
    (None, {"armee": 7}, "n'existe plus"),
    (None, {"armee": "0"}, "armée invalide"),
    (None, {"maison": SAVOIE}, "n'est pas à vous"),
    (None, {"maison": "maison-x"}, "maison inconnue"),
    (None, {"maison": FLORENCE}, "n'a pas de chef"),
    (None, {"mene": 1}, "vrai ou faux"),
    (None, {"mene": False}, "ne mène pas cette armée"),
    (lambda m: _changer(m, GALEAS, naissance=m.ticks_ecoules - 10 * c.CALENDAR_DAYS_PER_YEAR), {}, "n'a pas sa majorité"),
    (lambda m: _changer(m, GALEAS, mal="fievre", mal_depuis=0), {}, "est malade : fièvre"),
    (lambda m: _placer(m, 0, CHEZ_FLORENCE), {}, "n'est pas au siège"),
    (lambda m: _mener(m), {}, "mène déjà cette armée"),
    (lambda m: (_lever(m, MILAN, 500, CHEZ_MILAN), _mener(m, 1)), {}, "mène déjà une autre armée"),
    # Un geste qui attend compte comme fait.
    (lambda m: (_lever(m, MILAN, 500, CHEZ_MILAN), I.recevoir_intention(m, _intention(1))), {}, "mène déjà une autre armée"),
])
def test_chaque_refus_dit_sa_raison(monde, preparer, arguments, raison):
    if preparer is not None:
        preparer(monde)
    avant = list(monde.intentions_en_attente), dict(monde.famille.meneurs)
    assert raison in _refus(monde, **arguments)
    assert (monde.intentions_en_attente, monde.famille.meneurs) == avant


def test_pas_pendant_une_bataille_ouverte(monde):
    monde = _face_a_face(monde)
    monde.maison_du_joueur, monde.commande_ses_batailles = MILAN, True
    G.avancer(monde)
    assert R.batailles_qui_retiennent(monde)
    assert "aux prises" in _refus(monde, mene=False) and "aux prises" in _refus(monde)
    # Contre-épreuve : la même armée, sans bataille, le laisse rentrer.
    calme = copy.deepcopy(monde)
    calme.batailles = []
    I.recevoir_intention(calme, _intention(mene=False))


def test_redonne_avant_le_tick_le_geste_remplace(monde):
    I.recevoir_intention(monde, _intention())
    I.recevoir_intention(monde, _intention(mene=False))
    assert [(g.armee, g.mene) for g in monde.intentions_en_attente] == [(0, False)]
    _appliquer(monde)
    assert monde.famille.meneurs == {}


def test_un_heritier_ne_prend_pas_l_armee_a_la_place_du_mort(monde):
    I.recevoir_intention(monde, _intention())
    V.mourir(monde, GALEAS, "fievre")
    _appliquer(monde)
    assert monde.famille.meneurs == {}


def test_la_mort_la_succession_et_l_armee_dissoute_le_retirent(monde):
    _mener(monde)
    renvoi, malade, succede = (copy.deepcopy(monde) for _ in range(3))
    G.renvoyer(renvoi, 0)
    V.mourir(malade, GALEAS, "fievre")
    V.succeder(succede, MILAN)
    assert renvoi.famille.meneurs == malade.famille.meneurs == succede.famille.meneurs == {}
    assert R._armee(malade, 0) is not None and F.chef_de(renvoi, MILAN).id == GALEAS


def test_un_mari_a_l_armee_ne_concoit_pas(monde, monkeypatch):
    monkeypatch.setattr(V, "_tirage", lambda _monde, *_cles: 0.0)
    duchesse = next(monde.famille.personnes[i] for i in monde.famille.personnes[GALEAS].conjoints)
    _changer(monde, duchesse.id, naissance=-25 * c.CALENDAR_DAYS_PER_YEAR, terme=None)
    au_loin = copy.deepcopy(monde)
    _mener(au_loin)
    for cas, attendu in ((monde, GALEAS), (au_loin, None)):
        V._concevoir(cas, cas.famille.personnes[duchesse.id], F.regles_de_la_famille())
        assert cas.famille.personnes[duchesse.id].pere_attendu == attendu


# --- Qui commande un camp ------------------------------------------------------------------

def _marechal(monde, talent):
    """Une parente de Milan tient la charge de maréchal."""
    _guerrier(monde, CATERINA, talent)
    monde.famille.conseils[MILAN] = {"marechal": {"personne": CATERINA, "depuis": 0}}


@pytest.mark.parametrize("marechal, mene, attendu", [
    (None, False, (6, GALEAS, False)),
    (None, True, (8, GALEAS, True)),
    (9, False, (9, CATERINA, False)),
    (6, False, (6, GALEAS, False)),
    (2, False, (6, GALEAS, False)),
    # Présent, c'est lui qui commande, même quand le maréchal vaut mieux.
    (9, True, (8, GALEAS, True)),
])
def test_la_competence_du_camp(monde, marechal, mene, attendu):
    if marechal is not None:
        _marechal(monde, marechal)
    monde = _face_a_face(monde, mene)
    G.avancer(monde)
    camp = _camp(monde)
    assert (camp.competence, camp.chef, camp.presence) == attendu
    servi = next(x for x in R.resume(monde.batailles[0])["camps"] if x["maison"] == MILAN)["chef"]
    assert (servi["guerre"], servi["personnage"], servi["presence"]) == attendu
    assert servi["nom"] == monde.famille.personnes[camp.chef].nom
    lu = R.document_de(monde, 0)
    assert next(x for x in lu["camps"] if x["maison"] == MILAN)["chef"] == servi


def test_la_presence_ne_depasse_pas_le_maximum(monde):
    _guerrier(monde, GALEAS, 10)
    monde = _face_a_face(monde)
    G.avancer(monde)
    assert _camp(monde).competence == J.charger_regles().competence_max


def test_la_meme_bataille_gagne_en_force_quand_il_y_est(monde):
    regles, guerre = R._bataille.charger_regles(), G.charger_regles()
    forces = []
    for mene in (False, True):
        cas = _face_a_face(monde, mene)
        armee = R._armee(cas, 0)
        forces.append(R.force_des_armees(cas, [armee], regles, guerre))
        G.avancer(cas)
        forces.append(R._force(_camp(cas), regles))
    assert forces[2] > forces[0] and forces[3] > forces[1]


def test_la_levee_et_la_garnison_comptent_le_marechal_et_pas_le_chef_parti(monde):
    regles = R._bataille.charger_regles()

    def forces():
        return (R.force_d_une_levee(monde, MILAN, 1000, regles), R.force_d_une_garnison(monde, MILAN, 1000, 0.0, regles))

    seul = forces()
    _mener(monde)
    assert forces() == seul
    _marechal(monde, 9)
    assert all(avec > sans for avec, sans in zip(forces(), seul))


# --- Après la bataille ---------------------------------------------------------------------

def test_tue_l_heritier_regne_le_jour_meme_et_l_armee_continue(monde, forcer):
    _sorts(forcer, meurt=1)
    monde.maison_du_joueur = MILAN
    monde = _face_a_face(monde, hommes=200)
    jour = monde.ticks_ecoules
    G.avancer(monde)
    mort = monde.famille.personnes[GALEAS]
    assert (mort.mort, mort.cause) == (jour, "bataille") and monde.famille.meneurs == {}
    assert F.chef_de(monde, MILAN).id == GIAN_MARIA and monde.maison_du_joueur == MILAN
    assert monde.famille.regnes[MILAN] == {"depuis": jour, "titre": "fils", "avant": GALEAS}
    assert _camp(monde).sort == V.TUE and _camp(monde).chef == GALEAS
    assert next(x for x in R.resume(monde.batailles[0])["camps"] if x["maison"] == MILAN)["chef"]["sort"] == "tue"
    assert R._armee(monde, 0).hommes > 0
    lu = S.document_de_la_personne(monde, GALEAS)
    assert lu["mort"]["cause_nom"] == "Tué à la bataille"
    faits = [fait["dit"] for fait in S.document_de_la_famille(monde, MILAN)["chronique"]]
    assert any(dit.endswith("meurt : tué à la bataille.") for dit in faits)
    servi = alertes.document_des_alertes(monde, MILAN, noms_depuis_monde(monde))
    deuils = [cas["dit"] for alerte in servi["alertes"] if alerte["sorte"] == alertes.DEUIL for cas in alerte["cas"]]
    assert any("tué à la bataille" in dit for dit in deuils)


def test_blesse_il_rentre_et_son_mal_le_tient(monde, forcer):
    _sorts(forcer, blesse=1)
    monde = _face_a_face(monde)
    G.avancer(monde)
    blesse = monde.famille.personnes[GALEAS]
    assert (blesse.mort, blesse.mal, blesse.mal_depuis) == (None, "blessure", monde.ticks_ecoules)
    assert monde.famille.meneurs == {} and _camp(monde).sort == V.BLESSE
    faits = [fait["dit"] for fait in S.document_de_la_famille(monde, MILAN)["chronique"]]
    assert f"{blesse.nom} est blessé à la bataille." in faits
    _lever(monde, MILAN, 300, CHEZ_MILAN)
    assert "est malade : blessure" in _refus(monde, armee=2)


def test_sans_chef_present_la_bataille_ne_change_rien(monde, forcer):
    _lever(monde, MILAN, 300, CHEZ_MILAN)
    sans = _face_a_face(monde, mene=False)
    attendu = R._competence(sans, MILAN, R._bataille.charger_regles())
    ailleurs = copy.deepcopy(sans)
    G.avancer(sans)
    assert (_camp(sans).competence, _camp(sans).presence, _camp(sans).sort) == (attendu, False, None)
    # Les mêmes chances forcées, le chef à la tête d'une armée restée chez elle : la même issue au bit près.
    _sorts(forcer, meurt=1, blesse=1)
    forcer(presence=10)
    ailleurs.famille.meneurs[1] = GALEAS
    G.avancer(ailleurs)
    assert ailleurs.batailles[0].en_document() == sans.batailles[0].en_document()
    documents = [cas.to_dict() for cas in (sans, ailleurs)]
    assert documents[1]["famille"].pop("meneurs") == [{"armee": 1, "personne": GALEAS}]
    assert json.dumps(documents[0], sort_keys=True) == json.dumps(documents[1], sort_keys=True)


def test_une_derobade_ne_risque_rien(monde, forcer):
    _sorts(forcer, meurt=1, blesse=1)
    monde = _face_a_face(monde, hommes=3000)
    G.avancer(monde)
    assert monde.batailles[0].etat == R.DEROBEE
    assert monde.famille.personnes[GALEAS].mort is None and monde.famille.meneurs == {0: GALEAS}


def test_la_bataille_du_joueur(monde, forcer):
    _sorts(forcer, meurt=1)
    monde = _face_a_face(monde)
    monde.maison_du_joueur, monde.commande_ses_batailles = MILAN, True
    G.avancer(monde)
    assert monde.famille.personnes[GALEAS].mort is None
    R.livrer(monde, R.engagement(monde, 0))
    R.confier(monde, R.engagement(monde, 0), _camp(monde).role != R._bataille.ROLES[0], True)
    document = R.avancer(monde, 0, 10 ** 6)
    assert document["issue"] is not None
    assert next(x for x in document["camps"] if x["maison"] == MILAN)["chef"]["sort"] == V.TUE
    assert F.chef_de(monde, MILAN).id == GIAN_MARIA


def test_l_assaut(monde, forcer):
    _sorts(forcer, meurt=1)
    _mener(monde)
    _placer(monde, 0, CHEZ_FLORENCE)
    G.assieger(monde, 0)
    monde.ticks_ecoules += 1
    siege = monde.sieges[CAPITALE_DE_FLORENCE]
    monde.sieges[CAPITALE_DE_FLORENCE] = replace(siege, travaux=SI.Travaux(echelles=50, beliers=2))
    R.donner_les_assauts(monde, G.charger_regles(), [0])
    assaut = monde.batailles[0]
    assert assaut.assaut is not None and assaut.etat == R.FINIE
    assert assaut.camps[0].presence and assaut.camps[0].sort == V.TUE
    assert not assaut.camps[1].presence and assaut.camps[1].sort is None


@pytest.mark.parametrize("traits, assaut, vaincu, facteurs", [
    ((), False, True, ()),
    ((), True, True, ("assaut",)),
    (("vaillant",), False, True, ("vaillant",)),
    (("craintif",), False, True, ("craintif",)),
    ((), False, False, ()),
])
def test_ce_qu_il_risque(monde, monkeypatch, traits, assaut, vaincu, facteurs):
    """Juste sous la chance écrite il est tué, juste au-dessus il ne l'est plus ; de même pour la blessure."""
    _changer(monde, GALEAS, traits=traits)
    regles, part, marge = F.regles_de_la_famille()["a_l_armee"], 0.2, 1e-9
    facteur = 1
    for nom in facteurs:
        facteur *= regles[nom]
    issue = "vaincu" if vaincu else "vainqueur"
    mort, plaie = ((regles[f"{base}_{issue}"] + regles["par_part_des_pertes"] * part) * facteur
                   for base in ("meurt", "blesse"))

    def sort(tue, blesse):
        cas = copy.deepcopy(monde)
        monkeypatch.setattr(V, "_tirage", lambda _monde, nom, *_cles: tue if nom == V.TUE else blesse)
        return V.a_la_bataille(cas, GALEAS, 0, vaincu, part, assaut)

    assert sort(mort - marge, 1) == V.TUE
    assert sort(mort + marge, plaie - marge) == V.BLESSE
    assert sort(mort + marge, plaie + marge) is None


def test_la_meme_graine_le_meme_sort(monde, forcer):
    _sorts(forcer, meurt=0.5, blesse=0.5)
    monde = _face_a_face(monde)

    def sort(graine):
        cas = copy.deepcopy(monde)
        cas.graine_de_la_famille = graine
        G.avancer(cas)
        return _camp(cas).sort

    lus = [sort(graine) for graine in range(16)]
    assert lus == [sort(graine) for graine in range(16)]
    assert set(lus) == {V.TUE, V.BLESSE, None}


# --- Servir, sauver ------------------------------------------------------------------------

def test_la_famille_et_les_ordres_disent_qui_mene(monde):
    assert S.document_de_la_personne(monde, GALEAS)["en_campagne"] is None
    ordre, = G.devis_des_ordres(monde, MILAN)["armees"]
    assert (ordre["meneur"], ordre["mener"]["refus"]) == (None, None)
    assert "ne mène pas" in ordre["rentrer"]["refus"]
    _mener(monde)
    assert S.document_de_la_personne(monde, GALEAS)["en_campagne"] == {"armee": 0, "cell_id": CAPITALE_DE_MILAN}
    ordre, = G.devis_des_ordres(monde, MILAN)["armees"]
    assert ordre["meneur"] == {"personne": GALEAS, "nom": monde.famille.personnes[GALEAS].nom}
    assert "mène déjà" in ordre["mener"]["refus"] and ordre["rentrer"]["refus"] is None
    assert (ordre["mener"]["bulle"]["titre"], ordre["rentrer"]["bulle"]["titre"]) == ("Prendre la tête de l'armée", "Quitter l'armée")
    assert ordre["mener"]["bulle"]["lignes"] == ordre["rentrer"]["bulle"]["lignes"]


def test_le_geste_dit_ce_que_le_chef_donne_et_ce_qu_il_risque(monde, forcer):
    """L'infobulle du geste : la compétence de qui commanderait avec et sans lui, ses chances d'y laisser la vie, celles que
    la bataille tire, et son héritier."""
    def lue():
        bulle = G.devis_des_ordres(monde, MILAN)["armees"][0]["mener"]["bulle"]
        return bulle["phrase"], {l["libelle"]: l["valeur"] for l in bulle["lignes"] if l["valeur"] is not None}

    def ton():
        return next(l["ton"] for l in G.devis_des_ordres(monde, MILAN)["armees"][0]["mener"]["bulle"]["lignes"] if l["libelle"] == "Avec lui")

    presence = F.regles_de_la_famille()["a_l_armee"]["presence"]
    qui, dites = lue()
    assert qui == f"{monde.famille.personnes[GALEAS].nom}." and ton() == "bon"
    assert dites == {"Avec lui": str(6 + presence), "Sans lui": "6", "Battu": "tué 4 % · blessé 12 %", "Vainqueur": "tué 1 % · blessé 5 %",
                     "Lui succéderait": monde.famille.personnes[GIAN_MARIA].nom}
    # Vaillant, il s'expose davantage ; un maréchal qui le dépasse commande à sa place quand il n'y est pas.
    _changer(monde, GALEAS, traits=("vaillant",))
    _marechal(monde, 9)
    assert lue()[1] | {"Lui succéderait": None} == {"Avec lui": str(6 + presence), "Sans lui": "9", "Battu": "tué 5 % · blessé 16 %",
                                                    "Vainqueur": "tué 1 % · blessé 6 %", "Lui succéderait": None}
    assert ton() == "mauvais", "un chef qui vaut moins que son maréchal affaiblit ses hommes"
    # Les chances dites sont celles que la bataille tire quand personne n'y tombe.
    chef = monde.famille.personnes[GALEAS]
    for vaincu in (True, False):
        chances = V.risques_a_la_bataille(chef, vaincu)
        tires = [V.a_la_bataille(copy.deepcopy(monde), GALEAS, numero, vaincu, 0, False) for numero in range(400)]
        assert abs(tires.count(V.TUE) / len(tires) - chances[V.TUE]) < 0.03 and tires.count(V.BLESSE) > tires.count(V.TUE)
    for identifiant in (GIAN_MARIA, *[p.id for p in F.vivants(monde, MILAN) if p.id not in (GALEAS, GIAN_MARIA)]):
        V.mourir(monde, identifiant, "fievre")
    bulle = G.devis_des_ordres(monde, MILAN)["armees"][0]["mener"]["bulle"]
    assert (bulle["lignes"][-1]["valeur"], bulle["lignes"][-1]["ton"]) == ("aucun des siens", "mauvais")


def test_la_partie_sauvee_garde_qui_mene_et_le_geste_en_attente(monde):
    _mener(monde)
    I.recevoir_intention(monde, _intention(mene=False))
    repris, _service = SV.relire(SV.emballer(SV.capturer(monde, {}), {}), monde)
    assert repris.famille.meneurs == {0: GALEAS} and repris.intentions_en_attente == monde.intentions_en_attente
    _appliquer(repris)
    assert repris.famille.meneurs == {}


def test_le_service_garde_les_gestes_des_siens_au_joueur():
    with _service_local() as (_serveur, port):
        statut, corps, _ = requete_service(port, "/intention", "POST", json.dumps(_intention()).encode())
        assert statut == 400 and "départ non appliqué" in corps["erreur"]
        choisir = {"type": "choisir_depart", "maison": SAVOIE}
        assert requete_service(port, "/intention", "POST", json.dumps(choisir).encode())[0] == 200
        assert requete_service(port, "/tick?n=1", "POST")[0] == 200
        statut, corps, _ = requete_service(port, "/intention", "POST", json.dumps(_intention()).encode())
        assert statut == 400 and "seule la maison du joueur mène les siens" in corps["erreur"]


# --- L'IA ----------------------------------------------------------------------------------

def _de_l_ia(monde, joueur=None):
    return [g for g in IAF.decider(monde, [], joueur, False) if g["intention"]["type"] == MENER]


def test_l_ia_met_son_chef_a_la_tete_par_le_meme_chemin(monde):
    _lever(monde, MILAN, 1500, CHEZ_MILAN)
    geste, = _de_l_ia(monde)
    # La plus grosse des armées au siège.
    assert geste["intention"] == _intention(1)
    assert geste["raison"] == {"regle": IAF.REGLE_DU_CHEF_A_L_ARMEE, "guerre": 6, "age": 48, "heritier": "fils"}
    assert geste["intention"]["type"] in IA._GESTES_DE_FAMILLE
    I.recevoir_intention(monde, geste["intention"])
    assert _de_l_ia(monde) == []
    _appliquer(monde)
    assert monde.famille.meneurs == {1: GALEAS} and _de_l_ia(monde) == []
    # L'armée dissoute, il peut repartir avec une autre.
    G.renvoyer(monde, 1)
    assert _de_l_ia(monde)[0]["intention"] == _intention(0)


@pytest.mark.parametrize("empecher", [
    lambda m: _guerrier(m, GALEAS, F.regles_de_la_famille()["a_l_armee"]["ia_guerre"] - 1),
    lambda m: _changer(m, GALEAS, naissance=-(F.regles_de_la_famille()["a_l_armee"]["ia_age"] + 1) * c.CALENDAR_DAYS_PER_YEAR),
    lambda m: _changer(m, GALEAS, mal="goutte", mal_depuis=0),
    lambda m: _changer(m, GALEAS, sexe=F.FEMME),
    lambda m: m.famille.contestations.update({MILAN: {"pretendant": GIAN_MARIA, "depuis": 0}}),
    lambda m: [V.mourir(m, fils, "fievre") for fils in (GIAN_MARIA, "personne-filippo-maria")],
    lambda m: _placer(m, 0, CHEZ_FLORENCE),
])
def test_l_ia_le_garde_chez_lui(monde, empecher):
    assert _de_l_ia(monde)
    empecher(monde)
    assert _de_l_ia(monde) == []


def test_l_ia_ne_mene_pas_la_maison_du_joueur_et_ne_lit_rien_sans_armee(monde, monkeypatch):
    assert _de_l_ia(monde, MILAN) == []
    G.renvoyer(monde, 0)
    monkeypatch.setattr(IAF, "_a_la_tete", lambda *_: pytest.fail("aucune armée"))
    assert IAF.decider(monde, [], None, False) == []
    IAF.decider(monde, [], None, True)


def test_l_ia_du_jour_propose_le_geste_avant_la_fenetre_des_flux(monde):
    releve = []
    IA.jouer_ia(monde, releve)
    geste, = [e for e in releve if e["intention"]["type"] == MENER]
    assert "refus" not in geste and geste["intention"] == _intention()


# --- Les règles ----------------------------------------------------------------------------

@pytest.mark.parametrize("champ, abimer", [
    ("a_l_armee.presence", lambda r: r["a_l_armee"].update(presence=-1)),
    ("a_l_armee.meurt_vaincu", lambda r: r["a_l_armee"].update(meurt_vaincu=1.5)),
    ("a_l_armee.assaut", lambda r: r["a_l_armee"].update(assaut="fort")),
    ("a_l_armee.mal_de_la_blessure", lambda r: r["a_l_armee"].update(mal_de_la_blessure="entorse")),
    ("a_l_armee.ia_age", lambda r: r["a_l_armee"].update(ia_age=0)),
    ("a_l_armee.ia_guerre", lambda r: r["a_l_armee"].pop("ia_guerre")),
    ("a_l_armee.hasard", lambda r: r["a_l_armee"].update(hasard=1)),
    ("causes.bataille", lambda r: r["causes"]["bataille"].pop("f")),
    ("causes.bataille", lambda r: r.update(causes={})),
])
def test_des_regles_mal_formees_sont_refusees(champ, abimer):
    regles = F.charger_regles()
    abimer(regles)
    with pytest.raises(F.FamilleInvalide, match=champ):
        F.lire_regles(regles)
