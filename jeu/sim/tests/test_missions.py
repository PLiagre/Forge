"""Les missions d'un pays (`sim/missions.py`, `sim/missions_servies.py`, `data/missions.toml`).

- L'arbre : chaque mission demande un état du monde, à une place à elle, sous celles qu'elle attend.
- Chaque but se manque puis s'atteint par un fait du monde, et par lui seul.
- Le geste : refusé avec sa raison tant que la mission n'est pas prête, une fois prise ensuite ; il donne sa récompense,
  ni plus ni moins, et ses buts se relisent le jour où il s'applique.
- L'IA prend celles de son pays par le même chemin ; l'alerte, la nouvelle et la page disent le même état.
"""
import copy
import json
import pickle
import random
import tomllib

import pytest

import sim.constants as c
from sim import (batiments as B, dette as DE, diplomatie as D, empire as E, engine, ia, jauges as J, lois as L, missions as MI, missions_servies as MS,
                 modificateurs as M, monnaie as MO, negoce as N, ordres as O, pages as PG, paix as P)
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.model import ecrire_maitre
from sim.world import World

SAVOIE, FRANCE, BOURGOGNE, MILAN, EMPEREUR, SALUCES, GENEVE = "grande-12", "grande-3", "grande-27", "grande-10", "grande-9", "grande-72", "grande-71"
CHAMBERY, TERRE_DE_GENEVE, AOSTE, TURIN, TERRE_DE_SALUCES = 10433, 10434, 10444, 10446, 10447


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 60
    J.avant_le_tick(monde)
    return monde


@pytest.fixture(scope="module")
def arbre():
    return MI.missions_de(SAVOIE)


def _document():
    with open(MI._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _prendre(mission, maison=SAVOIE):
    return {"type": "accomplir_mission", "maison": maison, "mission": mission}


def _tenir(monde, cell_id, maison=SAVOIE):
    """Tous les lieux de la province passent à cette maison."""
    for lieu in monde.cells[cell_id].lieux:
        ecrire_maitre(lieu, maison)


def _etat(monde, mission, maison=SAVOIE):
    return MI.etat_de(D.Lecture(monde), maison, MI.missions_de(maison)[mission])


def _jauges(monde, maison=SAVOIE):
    return J.etat(monde, maison, J.charger_regles())


# --- L'arbre ---------------------------------------------------------------------------------

def test_l_arbre_de_la_savoie_se_lit_et_ne_nomme_que_le_monde(depart, arbre):
    assert len(arbre) == 18
    maisons, donnees = {m.id for m in depart.maisons}, M.charger_donnees()
    for mission in arbre.values():
        for but in mission.buts:
            assert but.maison is None or but.maison in maisons, mission.id
            assert set(but.terres) <= set(depart.cells), mission.id
        assert set(mission.ou) | set(mission.droits) <= set(depart.cells), mission.id
        assert mission.jauges or mission.points or mission.modificateurs or mission.droits, f"{mission.id} ne donne rien"
        assert all(donnees.definitions[nom].duree_jours > 0 or mission.id == "royaume" for nom in mission.modificateurs), mission.id
    # Au premier jour, aucune ne se prend sans rien faire, et seules les premières de chaque colonne sont ouvertes.
    lecture = D.Lecture(depart)
    etats = {id_: MI.etat_de(lecture, SAVOIE, m) for id_, m in arbre.items()}
    assert MI.PRETE not in etats.values(), "une mission se prend sans rien faire"
    assert {i for i, e in etats.items() if e == MI.OUVERTE} == {i for i, m in arbre.items() if not m.apres}
    assert len(etats) - sum(e == MI.OUVERTE for e in etats.values()) >= 10


def _changer(document, id_, **champs):
    mission = next(m for m in document["arbres"][0]["missions"] if m["id"] == id_)
    for nom, valeur in champs.items():
        if valeur is None:
            del mission[nom]
        else:
            mission[nom] = valeur
    return document


@pytest.mark.parametrize("id_, champs, motif", [
    ("geneve", {"nom": ""}, "geneve.nom"),
    ("geneve", {"colonne": -1}, "geneve.colonne"),
    ("geneve", {"or": 1000}, "champs d'une mission"),
    ("geneve", {"buts": []}, "au moins un but"),
    ("geneve", {"buts": [{"quoi": "gloire"}]}, "un but parmi"),
    ("geneve", {"buts": [{"quoi": "tenir"}]}, "tenir avec terres"),
    ("geneve", {"buts": [{"quoi": "tenir", "terres": []}]}, "cell_id"),
    ("geneve", {"buts": [{"quoi": "tenir", "terres": [10434], "lieux": "un"}]}, "tous"),
    ("geneve", {"buts": [{"quoi": "opinion", "maison": FRANCE}]}, "opinion avec"),
    ("geneve", {"buts": [{"quoi": "tresor", "au_moins": float("nan")}]}, "un seuil"),
    ("geneve", {"buts": [{"quoi": "sans_dette", "au_moins": 1}]}, "sans_dette avec rien"),
    ("geneve", {"buts": [{"quoi": "titre", "titre": "pape"}]}, "un titre parmi"),
    ("geneve", {"recompense": {"florins": 1000}}, "recompense"),
    ("geneve", {"recompense": {"jauges": {"gloire": 5}}}, "des gains parmi"),
    ("geneve", {"recompense": {"jauges": {"renom": -5}}}, "des gains parmi"),
    ("geneve", {"recompense": {"modificateurs": ["famine"]}}, "un modificateur de cellule"),
    ("geneve", {"recompense": {"ou": [10434]}}, "un modificateur à y poser"),
    ("empereur", {"apres": ["duche"]}, "sur une ligne au-dessus"),
    ("empereur", {"apres": ["couronne"]}, "sur une ligne au-dessus"),
    ("royaume", {"apres": ["foires"]}, "qu'aucune autre ne sépare d'elle"),
    ("empereur", {"ligne": 0}, "un id et une place à elle"),
    ("empereur", {"id": "geneve"}, "un id et une place à elle"),
])
def test_un_arbre_mal_ecrit_est_refuse(id_, champs, motif):
    assert MI.lire_arbres(_document())
    with pytest.raises(MI.MissionInvalide, match=motif):
        MI.lire_arbres(_changer(_document(), id_, **champs))


def test_un_pays_a_un_arbre_au_plus_et_un_document_vide_ne_passe_pas():
    document = _document()
    document["arbres"].append(document["arbres"][0])
    with pytest.raises(MI.MissionInvalide, match="une maison, une fois"):
        MI.lire_arbres(document)
    with pytest.raises(MI.MissionInvalide, match="au moins un arbre"):
        MI.lire_arbres({})
    assert MI.missions_de(FRANCE) == {}


# --- Chaque but, manqué puis atteint -----------------------------------------------------------

def _tresor(florins):
    def changer(monde):
        monde.monnaie.tresors[SAVOIE] = florins
    return changer


def _jauge(nom, valeur):
    def changer(monde):
        monde.jauges = {**monde.jauges, SAVOIE: {**_jauges(monde), nom: valeur}}
    return changer


def _lier(monde, *maisons):
    """Une alliance de plus entre la Savoie et chacune."""
    for maison in maisons:
        monde.alliances = [*monde.alliances, D.Alliance(*sorted((SAVOIE, maison)), D.ALLIANCE, monde.ticks_ecoules)]


def _aimer(monde, de, points):
    """Un souvenir qui porte l'opinion de cette maison sur la Savoie à tant de points."""
    manque = points - D.Lecture(monde).opinion(de, SAVOIE)
    monde.souvenirs = [*monde.souvenirs, D.Souvenir(de, SAVOIE, D.CADEAU, manque, monde.ticks_ecoules, monde.ticks_ecoules + 10**6)]


def _devoir(monde):
    monde.dettes.prets = [*monde.dettes.prets, DE.Pret(10**6, SAVOIE, 10466, 1000.0, 0.08, 0, 720)]


def _batir(monde, nature, cell_id, acheve=True):
    batiment = B.poser(monde, SAVOIE, cell_id, nature)
    monde.batiments_de_province = [B.replace(b, en_chantier=not acheve, travail_fourni=b.travail_requis * acheve)
                                   if b.identifiant == batiment.identifiant else b for b in monde.batiments_de_province]


def _foire(monde, cell_id):
    monde.negoce.foires = {**monde.negoce.foires, cell_id: SAVOIE}


def _vassaux_contents(monde, lesquels=None):
    """Tous les vassaux de la Savoie, ou ceux-là, se souviennent d'un accord."""
    vassaux = D.Lecture(monde).vassaux(SAVOIE) if lesquels is None else lesquels
    monde.souvenirs = [*monde.souvenirs, *(D.Souvenir(v, SAVOIE, D.ACCORD, 45, 0, 10**6) for v in vassaux)]


def _des_lois(monde):
    for loi in ("comptes", "juges"):
        L.donner(monde, SAVOIE, loi, 0.0)


BUTS = {
    "tenir": (MI.But("tenir", terres=(TURIN,)), lambda m: _tenir(m, TURIN), (0, 1), (1, 1)),
    "tenir_une_de": (MI.But("tenir", terres=(TURIN, 10466), au_moins=1), lambda m: _tenir(m, 10466), (0, 1), (1, 1)),
    "tenir_tous": (MI.But("tenir", terres=(TERRE_DE_GENEVE,), lieux="tous"), lambda m: _tenir(m, TERRE_DE_GENEVE), (5, 8), (8, 8)),
    "vassal": (MI.But("vassal", maison=SALUCES, terres=(TERRE_DE_SALUCES,)), lambda m: _tenir(m, TERRE_DE_SALUCES), (0, 1), (1, 1)),
    "provinces": (MI.But("provinces", au_moins=4), lambda m: _tenir(m, TURIN), (3, 4), (4, 4)),
    "tresor": (MI.But("tresor", au_moins=60000), _tresor(60000.0), None, (60000.0, 60000)),
    "renom": (MI.But("renom", au_moins=40), _jauge("renom", 41.0), None, (41.0, 40)),
    "concorde": (MI.But("concorde", au_moins=2), _jauge("concorde", 2.0), None, (2.0, 2)),
    "droit": (MI.But("droit", au_moins=65), _jauge("droit", 70.0), None, (70.0, 65)),
    "allies": (MI.But("allies", au_moins=2), lambda m: _lier(m, MILAN), (1, 2), (2, 2)),
    "fideles": (MI.But("fideles", au_moins=75), _vassaux_contents, (0, 75), (100, 75)),
    "lois": (MI.But("lois", au_moins=2), _des_lois, (0, 2), (2, 2)),
    "foire": (MI.But("foire", terres=(CHAMBERY,)), lambda m: _foire(m, CHAMBERY), (0, 1), (1, 1)),
    "foires": (MI.But("foires", au_moins=1), lambda m: _foire(m, CHAMBERY), (0, 1), (1, 1)),
    "sans_dette": (MI.But("sans_dette"), _devoir, (1, 1), (0, 1)),
    "batiments": (MI.But("batiments", au_moins=1), lambda m: _batir(m, "moulin", AOSTE), (0, 1), (1, 1)),
    "specialites": (MI.But("specialites", au_moins=1), lambda m: _batir(m, "mine", AOSTE), (0, 1), (1, 1)),
    "ameliorations": (MI.But("ameliorations", au_moins=2), lambda m: m.niveaux_de_province.update({AOSTE: 2, 10322: 3}), (0, 2), (2, 2)),
    "opinion": (MI.But("opinion", maison=FRANCE, au_moins=40), lambda m: _aimer(m, FRANCE, 45), None, None),
    "clerge": (MI.But("clerge", au_moins=40), lambda m: [O.accorder(m, SAVOIE, privilege, True) for privilege in O.charger_regles().privileges
                                                        if O.charger_regles().privileges[privilege].ordre == O.CLERGE], None, None),
    "titre": (MI.But("titre", titre=E.DUC), lambda m: E.elever(m, SAVOIE, E.DUC, EMPEREUR), (0, 1), (1, 1)),
    "estime_de_l_empereur": (MI.But("estime_de_l_empereur", au_moins=30), lambda m: _aimer(m, EMPEREUR, 35), None, None),
}


@pytest.mark.parametrize("nom", sorted(BUTS))
def test_un_but_se_manque_puis_s_atteint_par_un_fait_du_monde(monde, nom):
    but, changer, avant, apres = BUTS[nom]
    a, voulu = MI.mesurer(D.Lecture(monde), SAVOIE, but)
    assert avant is None or (a, voulu) == avant
    if nom != "sans_dette":
        assert a < voulu
    changer(monde)
    b, voulu = MI.mesurer(D.Lecture(monde), SAVOIE, but)
    assert apres is None or (b, voulu) == apres
    assert (b >= voulu) is (nom != "sans_dette") and a != b


def test_un_chantier_ne_compte_ni_comme_batiment_ni_comme_specialite(monde):
    _batir(monde, "mine", AOSTE, acheve=False)
    lecture = D.Lecture(monde)
    assert [MI.mesurer(lecture, SAVOIE, BUTS[n][0])[0] for n in ("batiments", "specialites")] == [0, 0]
    _batir(monde, "moulin", 10322)  # bâti par la Savoie dans une province qui n'est pas à elle
    assert MI.mesurer(D.Lecture(monde), SAVOIE, BUTS["batiments"][0])[0] == 0


def test_un_vassal_compte_quand_il_prete_l_hommage(monde):
    but = MI.But("vassal", maison=SALUCES)
    assert MI.mesurer(D.Lecture(monde), SAVOIE, but) == (0, 1)
    assert MI.mesurer(D.Lecture(monde), FRANCE, but) == (1, 1), "le marquis de Saluces rend l'hommage au roi de France"
    assert MI.mesurer(D.Lecture(monde), SALUCES, but) == (0, 1), "nul n'est son propre vassal"
    P._preter_hommage(monde, SALUCES, SAVOIE)
    assert MI.mesurer(D.Lecture(monde), SAVOIE, but) == (1, 1) and MI.mesurer(D.Lecture(monde), FRANCE, but) == (0, 1)


def test_les_fideles_se_comptent_en_gens_et_un_pays_sans_vassal_ne_manque_de_rien(monde):
    but, lecture = MI.But("fideles", au_moins=75), D.Lecture(monde)
    grand = max(lecture.vassaux(SAVOIE), key=lecture.habitants)
    gens = {v: lecture.habitants(v) for v in lecture.vassaux(SAVOIE)}
    _vassaux_contents(monde, [grand])
    assert MI.mesurer(D.Lecture(monde), SAVOIE, but)[0] == pytest.approx(100 * gens[grand] / sum(gens.values()))
    assert D.Lecture(monde).vassaux(GENEVE) == () and MI.mesurer(D.Lecture(monde), GENEVE, but) == (100, 75)


def test_l_empereur_a_gagner_est_celui_du_jour(monde):
    """Élu, un autre prince prend sa place ; vide, le trône n'estime personne ; et l'empereur n'a plus à se plaire."""
    but = BUTS["estime_de_l_empereur"][0]
    _aimer(monde, EMPEREUR, 35)
    _aimer(monde, MILAN, 12)
    lus = []
    for empereur in (EMPEREUR, MILAN, None, SAVOIE):
        monde.empire.empereur = empereur
        lus.append(MI.mesurer(D.Lecture(monde), SAVOIE, but)[0])
    assert lus == pytest.approx([35, 12, 0, 30])


def test_un_roi_porte_plus_que_le_titre_de_duc(monde):
    lecture = D.Lecture(monde)
    assert [MI.mesurer(lecture, maison, MI.But("titre", titre=E.DUC)) for maison in (SAVOIE, MILAN, FRANCE)] == [(0, 1), (1, 1), (1, 1)]
    assert [MI.mesurer(lecture, maison, MI.But("titre", titre=E.ROI))[0] for maison in (MILAN, FRANCE)] == [0, 1]


def test_les_habitants_et_les_peages_sont_ceux_du_pays(monde):
    lecture = D.Lecture(monde)
    habitants, _voulu = MI.mesurer(lecture, SAVOIE, MI.But("habitants", au_moins=1))
    assert habitants == lecture.habitants(SAVOIE) > monde.cells[CHAMBERY].population
    peages, _voulu = MI.mesurer(lecture, SAVOIE, MI.But("peages", au_moins=1))
    assert peages == N.recettes_du_mois(monde, SAVOIE) > 0
    assert MI.mesurer(lecture, MILAN, MI.But("peages", au_moins=1))[0] != peages


def test_chaque_but_de_l_arbre_a_sa_preuve(arbre):
    """Un but neuf dans les données sans preuve ci-dessus se verrait ici."""
    prouves = {but.quoi for but, *_ in BUTS.values()} | {"habitants", "peages"}
    assert {but.quoi for mission in arbre.values() for but in mission.buts} <= prouves
    assert prouves == set(MI._BUTS)


# --- Le geste ----------------------------------------------------------------------------------

def test_une_mission_se_refuse_avec_sa_raison(monde):
    vassal = monde.cells[AOSTE].lieux[0].maitre
    assert (_etat(monde, "geneve"), _etat(monde, "empereur")) == (MI.OUVERTE, MI.FERMEE)
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    for intention, motif in [
        (_prendre("geneve"), "ses buts ne sont pas encore atteints"),
        (_prendre("empereur"), "il faut d'abord « Acheter Genève »"),
        (_prendre("foires"), "il faut d'abord « Maîtres des cols » et « Acheter Genève »"),
        (_prendre("couronne"), "votre pays n'a pas cette mission"),
        (_prendre(3), "votre pays n'a pas cette mission"),
        (_prendre("geneve", FRANCE), "votre pays n'a pas cette mission"),
        (_prendre("geneve", vassal), "votre pays n'a pas cette mission"),
        (_prendre("geneve", "maison-inventee"), "maison inconnue"),
        (_prendre("geneve", None), "maison inconnue"),
        ({"type": "accomplir_mission", "maison": SAVOIE}, "mission"),
    ]:
        with pytest.raises(IntentionRefusee, match=motif):
            recevoir_intention(monde, intention)
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant and monde.intentions_en_attente == []


def test_une_mission_prise_donne_sa_recompense_une_seule_fois(monde, arbre):
    _tenir(monde, TERRE_DE_GENEVE)
    assert _etat(monde, "geneve") == MI.PRETE and [m.id for m in MI.pretes(D.Lecture(monde), SAVOIE)] == ["geneve"]
    recevoir_intention(monde, _prendre("geneve"))
    with pytest.raises(IntentionRefusee, match="sa récompense arrive demain"):
        recevoir_intention(monde, _prendre("geneve"))
    assert monde.missions == {}, "rien n'est donné avant que l'intention s'applique"
    avant, pieces, droits = _jauges(monde), MO.total(monde.monnaie), monde.revendications
    engine._appliquer_intentions(monde)
    apres = _jauges(monde)
    mission = arbre["geneve"]
    assert monde.missions == {SAVOIE: {"geneve": 60}}
    gains = {**mission.jauges, **mission.points}
    assert gains and {k: apres[k] - avant[k] for k in apres if apres[k] != avant[k]} == pytest.approx(gains)
    poses = [p for p in monde.modificateurs if p.source.startswith(MI.SOURCE)]
    [definition] = [M.charger_donnees().definitions[nom] for nom in mission.modificateurs]
    assert [(p.identifiant, p.cible, p.fin) for p in poses] == [("mission_geneve", ("cellule", TERRE_DE_GENEVE), 60 + definition.duree_jours)]
    # Ni une pièce, ni un droit que les données ne disent pas.
    assert MO.total(monde.monnaie) == pieces and monde.revendications == droits
    assert _etat(monde, "geneve") == MI.ACCOMPLIE and _etat(monde, "empereur") != MI.FERMEE
    with pytest.raises(IntentionRefusee, match="déjà accomplie"):
        recevoir_intention(monde, _prendre("geneve"))
    assert not MI.accomplir(monde, SAVOIE, "geneve") and _jauges(monde) == apres


def test_une_mission_perd_sa_recompense_si_ses_buts_ne_tiennent_plus_le_jour_dit(monde):
    _tenir(monde, TERRE_DE_GENEVE)
    recevoir_intention(monde, _prendre("geneve"))
    ecrire_maitre(monde.cells[TERRE_DE_GENEVE].lieux[2], "grande-71")
    avant = _jauges(monde)
    engine._appliquer_intentions(monde)
    assert monde.missions == {} and _jauges(monde) == avant and _etat(monde, "geneve") == MI.OUVERTE


def test_une_mission_ouvre_un_droit_sur_une_terre_et_l_oublie_si_on_la_tient_deja(monde, arbre):
    from sim import raisons as R
    monde.missions = {SAVOIE: {"allies": 0}}
    P._preter_hommage(monde, SALUCES, SAVOIE)
    assert arbre["saluces"].droits == (TURIN,)
    deja = copy.deepcopy(monde)
    assert MI.accomplir(monde, SAVOIE, "saluces")
    [droit] = [r for r in monde.revendications if r.raison.source == MI.SOURCE]
    maitre = monde.cells[TURIN].lieux[0].maitre
    assert (droit.maison, droit.cible, droit.raison.cell_id) == (SAVOIE, R.tete_du_pays(R.index_des_maisons(monde), maitre), TURIN)
    raison = R.raison_de_guerre(monde, SAVOIE, droit.cible)
    assert raison is not None and raison.regle == "revendication", "un droit gagné est une raison de guerre"
    _tenir(deja, TURIN)
    assert MI.accomplir(deja, SAVOIE, "saluces") and not [r for r in deja.revendications if r.raison.source == MI.SOURCE]


def test_une_recompense_sans_lieu_se_pose_sur_chaque_province_du_pays(monde, arbre):
    monde.missions = {SAVOIE: {"vallees": 0, "batir": 0}}
    _vassaux_contents(monde)
    assert not arbre["vassaux"].ou and MI.accomplir(monde, SAVOIE, "vassaux")
    tenues = {cid for cid, pays in D.Lecture(monde).tenants.items() if pays == SAVOIE}
    assert {p.cible for p in monde.modificateurs if p.source.startswith(f"{MI.SOURCE}:vassaux")} == {("cellule", cid) for cid in tenues}
    assert len(tenues) == 3


def test_des_points_gagnes_ne_depassent_pas_le_plafond_de_leur_reserve(monde):
    regles = J.charger_regles()
    plafond = regles.points["sceau"]["plafond"]
    monde.jauges = {**monde.jauges, SAVOIE: {**_jauges(monde), "sceau": plafond - 5, "plume": 3.0}}
    J.recevoir_des_points(monde, SAVOIE, {"sceau": 20, "plume": 20}, regles)
    assert (_jauges(monde)["sceau"], _jauges(monde)["plume"]) == (plafond, 23.0)


# --- L'IA, la photographie et les vues -----------------------------------------------------------

def test_l_ia_prend_les_missions_de_son_pays_par_le_chemin_du_joueur(depart):
    monde = copy.deepcopy(depart)
    monde.guerres = []
    rng = random.Random(0)
    while monde.ticks_ecoules < c.FENETRE_FLUX_TICKS or not ia._jour_de_la_part(SAVOIE, monde.ticks_ecoules):
        engine.tick(monde, rng, monde.ticks_ecoules)
    _tenir(monde, TERRE_DE_GENEVE)
    joueur = copy.deepcopy(monde)
    joueur.maison_du_joueur = SAVOIE
    releve, sien = [], []
    ia.jouer_ia(monde, releve)
    ia.jouer_ia(joueur, sien)

    def prises(entrees):
        return [e["intention"] for e in entrees if e["intention"]["type"] == "accomplir_mission"]

    assert prises(releve) == [_prendre("geneve")] and prises(sien) == [], "l'IA ne prend rien pour le joueur"
    [entree] = [e for e in releve if e["intention"]["type"] == "accomplir_mission"]
    assert "refus" not in entree and entree["raison"] == {"regle": "mission_accomplie", "mission": "geneve"}
    engine._appliquer_intentions(monde)
    assert monde.missions == {SAVOIE: {"geneve": monde.ticks_ecoules}}
    # Le lendemain n'est plus son jour, et la mission n'est plus à prendre.
    monde.ticks_ecoules += c.FENETRE_FLUX_TICKS
    suite = []
    ia.jouer_ia(monde, suite)
    assert prises(suite) == []


def test_les_missions_se_gardent_avec_la_partie_et_se_lisent_dans_la_photographie(monde):
    from sim import sauvegarde
    _tenir(monde, TERRE_DE_GENEVE)
    assert "missions" not in monde.to_dict()
    assert MI.accomplir(monde, SAVOIE, "geneve")
    monde.missions[SAVOIE]["allies"] = 7
    P._preter_hommage(monde, SALUCES, SAVOIE)
    assert MI.accomplir(monde, SAVOIE, "saluces")
    document = monde.to_dict()
    assert document["missions"] == {SAVOIE: {"geneve": 60, "allies": 7, "saluces": 60}}
    [gagne] = document["droits_gagnes"]
    assert (gagne["maison"], gagne["raison"]["cell_id"]) == (SAVOIE, TURIN)
    relu = pickle.loads(pickle.dumps(monde))
    assert relu.missions == monde.missions and relu.revendications == monde.revendications and relu.to_dict() == document
    assert "missions" not in sauvegarde.DERIVES


@pytest.fixture(scope="module")
def service_ouvert():
    from sim import service
    serveur = service.ServeurMonde(("127.0.0.1", 0), 0, 0, ia=False)
    serveur.world.maison_du_joueur = SAVOIE
    serveur.jouer_un_tick()
    yield serveur
    serveur.server_close()


def test_une_mission_ouverte_mene_la_ou_se_joue_son_premier_but_qui_manque(monde, arbre):
    lecteur = PG.Lecteur(monde, SAVOIE)
    sortes = {"tenir": "terre", "foire": "terre", "vassal": "page", "opinion": "page", "peages": "page", "foires": "page", "tresor": "page",
              "sans_dette": "page", "allies": "page", "fideles": "page", "lois": "page", "clerge": "page", "titre": "page", "estime_de_l_empereur": "page",
              "renom": "volet", "concorde": "volet", "droit": "volet"}
    vues = {}
    for mission in arbre.values():
        for but in mission.buts:
            # Les buts atteints avant lui ne mènent nulle part.
            ou = MS._ou_se_joue(lecteur, [*((atteint, (1, 1)) for atteint in mission.buts if atteint is not but), (but, (0, 1))])
            vues.setdefault(but.quoi, set()).add(ou["ou"])
            assert ou["ou"] != "terre" or int(ou["quoi"]) in monde.cells
            assert (ou["quoi"], ou["sujet"]) == ("pays", but.maison or EMPEREUR) or ou["sujet"] is None
    assert vues == {quoi: {sortes.get(quoi, "terre")} for quoi in vues} and set(vues) == {b.quoi for m in arbre.values() for b in m.buts}


def test_la_page_l_alerte_et_la_nouvelle_disent_le_meme_etat(service_ouvert, arbre):
    serveur, monde = service_ouvert, service_ouvert.world

    def page(maison=SAVOIE):
        return json.loads(serveur.octets_de_la_page(maison, "missions", None))

    def alertes():
        return [cas for a in json.loads(serveur.octets_des_alertes(SAVOIE))["alertes"] if a["sorte"] == "mission" for cas in a["cas"]]

    avancee, dessin = page()["sections"]
    assert dessin["forme"] == "arbre" and avancee["rangees"][0]["nom"] == f"0 sur {len(arbre)}"
    rangees = {r["cle"]: r for r in dessin["rangees"]}
    assert list(rangees) == list(arbre)
    for cle, rangee in rangees.items():
        mission = arbre[cle]
        assert rangee["place"] == {"colonne": mission.colonne, "ligne": mission.ligne, "apres": list(mission.apres)}
        assert not rangee["choisie"] and rangee["cases"] == [] and 0 <= rangee["part"] <= 1
        assert [ligne["libelle"] for ligne in rangee["bulle"]["lignes"]].index("Récompense") == len(mission.buts)
        # Fermée, elle nomme celles qui viennent d'abord ; ouverte, elle mène là où elle se joue.
        assert (rangee["vers"] is None) is (rangee["agir"] is not None) is bool(mission.apres)
        assert all(f"« {arbre[avant].nom} »" in rangee["agir"]["refus"] for avant in mission.apres)
    assert {cle: (r["vers"]["ou"], r["vers"]["quoi"]) for cle, r in rangees.items() if r["vers"]} == {
        "vallees": ("terre", str(CHAMBERY)), "cols": ("page", "commerce"), "geneve": ("terre", str(TERRE_DE_GENEVE)),
        "allies": ("page", "pays_du_monde")}
    assert alertes() == []
    # Genève toute au pays : une alerte, un bouton, le même geste que l'IA.
    _tenir(monde, TERRE_DE_GENEVE)
    serveur.jouer_un_tick()
    geneve = next(r for r in page()["sections"][1]["rangees"] if r["cle"] == "geneve")
    assert json.loads(geneve["agir"]["intention"]) == _prendre("geneve") and geneve["ton"] == "attention" and geneve["agir"]["refus"] is None
    assert [c["texte"] for c in geneve["cases"]] == ["À prendre"] and geneve["vers"] is None
    [cas] = alertes()
    assert arbre["geneve"].nom in cas["dit"] and cas["vers"] == {"ou": "page", "quoi": "missions", "sujet": None}
    recevoir_intention(monde, json.loads(geneve["agir"]["intention"]))
    # Prise, elle ne s'offre plus le jour même.
    geneve = next(r for r in page()["sections"][1]["rangees"] if r["cle"] == "geneve")
    assert "déjà prise" in geneve["agir"]["refus"]
    serveur.jouer_un_tick()
    assert alertes() == [] and page()["sections"][0]["rangees"][0]["nom"] == f"1 sur {len(arbre)}"
    geneve = next(r for r in page()["sections"][1]["rangees"] if r["cle"] == "geneve")
    assert geneve["choisie"] and geneve["agir"] is None and geneve["part"] is None
    nouvelles = json.loads(serveur.octets_des_alertes(SAVOIE))["nouvelles"]
    assert [n["dit"] for n in nouvelles if n["sorte"] == "mission"] == [f"La Savoie : « {arbre['geneve'].nom} »"]
    # Un pays sans arbre a sa page, vide.
    [vide] = page(FRANCE)["sections"]
    assert vide["rangees"] == [] and "pas encore d'arbre" in vide["vide"]
