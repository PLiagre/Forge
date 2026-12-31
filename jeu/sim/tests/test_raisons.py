"""Les raisons de guerre (`sim/raisons.py`, `data/guerres-1400.json`) et les refus qu'elles portent.

- La table de 1400 : validée entière, et ses guerres et trêves posées au monde chargé.
- La paix : ni contre son suzerain, son vassal, une maison du même suzerain, un membre du même
  ensemble, ni sous une trêve.
- La raison : une revendication, une place perdue ou une terre disputée ; sans elle, refus.
- Les vassaux suivent leur suzerain, jamais l'inverse.
"""
import copy
import json

import pytest

import sim.constants as c
from sim import guerre as G, raisons as R
from sim.maisons import charger_maisons
from sim.model import ecrire_maitre
from sim.pays_servis import tete_de_puissance
from sim.tests.test_guerre import _illisible
from sim.world import World

BAR = "seigneurie-1"
MOREE = "seigneurie-3"
VENISE = "institution-13"
FRANCE = "grande-3"
ANGLETERRE = "grande-1"
LORRAINE = "grande-45"
SANS_RAISON = "^vous n'avez aucune raison de guerre contre cette maison"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


def _document():
    return json.loads(R._CHEMIN_TABLE_DE_1400.read_text(encoding="utf-8"))


def _ecrire(tmp_path, document):
    chemin = tmp_path / "guerres.json"
    chemin.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return chemin


def _refus(monde, maison, cible):
    return G.verifier_declaration(monde, maison, cible)


def _voisine_de_venise(monde):
    """Le bourg voisin de la capitale de la Morée que tient un seigneur de Venise : sa cellule et son maître."""
    par_id = R.index_des_maisons(monde)
    capitale = par_id[MOREE].cell_id
    for arete in sorted(monde.adjacency, key=lambda e: (e["a"], e["b"])):
        if capitale not in (arete["a"], arete["b"]) or arete["kind"] != "land-land":
            continue
        cid = arete["b"] if arete["a"] == capitale else arete["a"]
        maitre = monde.cells[cid].lieux[0].maitre if cid in monde.cells else None
        if maitre is not None and R.tete_du_pays(par_id, maitre) == VENISE:
            return cid, maitre
    raise AssertionError("aucun bourg de Venise à côté de la Morée : échantillon vide")


def _bar_perd_sa_capitale(depart, preneur=LORRAINE):
    """Le monde où `preneur` a fait tomber le bourg de la capitale de Bar, par le maillon du siège."""
    monde = copy.deepcopy(depart)
    cid = R.index_des_maisons(monde)[BAR].cell_id
    monde.armees = [G.Armee(0, preneur, cid, 0, ((cid, 0, 10),), 0.0, 0, siege=cid)]
    G.tomber(monde, monde.armees[0])
    monde.armees = []
    return monde, cid


# --- La table de 1400 -----------------------------------------------------------

def test_table_de_1400_se_charge_et_nomme_ses_puissances_et_ses_sources():
    table = R.charger_table_de_1400()
    document = _document()
    assert [(l.a, l.b) for l in table.guerres] == [(g["agresseur"], g["defenseur"]) for g in document["guerres"]]
    assert len(table.guerres) == len(document["guerres"]) > 0
    for ligne in (*table.guerres, *table.treves, *table.revendications):
        assert ligne.a != ligne.b and ligne.raison.source and ligne.raison.texte and ligne.raison.nom
        assert ligne.raison.depuis <= c.ANNEE_INITIALE
    # Chaque texte et chaque nom servis se lisent au joueur : ni nombre sans unité, ni identifiant.
    maisons = charger_maisons()
    lignes = (*table.guerres, *table.treves, *table.revendications)
    identifiants = sorted({tete_de_puissance(p, maisons) for ligne in lignes for p in (ligne.a, ligne.b)})
    servis = [t for ligne in lignes for t in (ligne.raison.texte, ligne.raison.nom)]
    servis += [R._TEXTE_PLACE_PERDUE, R._TEXTE_TERRE_DISPUTEE]
    assert servis and identifiants
    assert [(t, _illisible(t, *identifiants)) for t in servis if _illisible(t, *identifiants)] == []
    # Contre-épreuve : une année nue et un identifiant se voient.
    assert _illisible("Il bloque la ville depuis 1394.") == "1394"
    assert _illisible(f"La maison {identifiants[0]} assiège.", *identifiants) == identifiants[0]
    for ligne, brute in zip(table.treves, document["treves"]):
        fin = c.date_de_tick(ligne.fin)
        annee, mois, jour = (int(x) for x in brute["jusqu_au"].split("-"))
        assert fin["annee"] == annee and ligne.fin > 0 and fin["jour_de_l_annee"] > (mois - 1) * 28 + jour - 1


@pytest.mark.parametrize("section, champ, valeur, motif", [
    ("guerres", "agresseur", 999, "^guerres, ligne 1 : puissance inconnue 999$"),
    ("treves", "parties", [1, 999], "^treves, ligne 1 : puissance inconnue 999$"),
    ("treves", "parties", [1], "deux puissances attendues"),
    ("revendications", "cible", 999, "^revendications, ligne 1 : puissance inconnue 999$"),
    ("guerres", "defenseur", 26, "deux puissances différentes"),
    ("guerres", "raison", " ", "champ raison : texte absent ou vide"),
    ("guerres", "source", "", "champ source : texte absent ou vide"),
    ("guerres", "depuis", 1401, "champ depuis"),
    ("guerres", "vainqueur", 26, "champs"),
    ("treves", "jusqu_au", "1399-12-31", "date après le 1400-01-01"),
    ("treves", "jusqu_au", "1404-02-29", "date AAAA-MM-JJ"),
    ("treves", "jusqu_au", "bientôt", "date AAAA-MM-JJ"),
])
def test_table_de_1400_refuse_une_ligne_qui_ne_tient_pas(tmp_path, section, champ, valeur, motif):
    document = _document()
    document[section][0][champ] = valeur
    with pytest.raises(R.GuerreInvalide, match=motif):
        R.charger_table_de_1400(_ecrire(tmp_path, document))
    # Contre-épreuve : la table du dépôt, réécrite telle quelle, passe.
    assert R.charger_table_de_1400(_ecrire(tmp_path, _document())) == R.charger_table_de_1400()


@pytest.mark.parametrize("alterer, motif", [
    (lambda d: d.update(guerres=[]), "guerres : liste vide"),
    (lambda d: d.pop("treves"), "champ treves : liste attendue"),
    (lambda d: d.update(date="1401-01-01"), "champ date"),
    (lambda d: d.update(paix=[]), "champ inconnu : paix"),
    (lambda d: d["guerres"].append(dict(d["guerres"][0])), "identifiant dupliqué"),
])
def test_table_de_1400_refuse_un_document_qui_ne_tient_pas(tmp_path, alterer, motif):
    document = _document()
    alterer(document)
    with pytest.raises(R.GuerreInvalide, match=motif):
        R.charger_table_de_1400(_ecrire(tmp_path, document))
    assert R.charger_table_de_1400().guerres


def test_table_de_1400_le_monde_s_ouvre_avec_ses_guerres_et_ses_treves(depart):
    document, maisons = _document(), charger_maisons()
    tete = lambda puissance: tete_de_puissance(puissance, maisons)
    assert len(document["guerres"]) == 5 and len(document["treves"]) == 3
    assert [(g.identifiant, g.agresseur, g.defenseur, g.debut, g.raison.regle, g.raison.nom) for g in depart.guerres] \
        == [(n, tete(g["agresseur"]), tete(g["defenseur"]), 0, "guerre_de_1400", g["nom"])
            for n, g in enumerate(document["guerres"])]
    assert [(t.identifiant, t.a, t.b, t.raison.nom) for t in depart.treves] \
        == [(n, tete(t["parties"][0]), tete(t["parties"][1]), t["nom"]) for n, t in enumerate(document["treves"])]
    servi = G.document_de_la_guerre(depart)
    assert servi["treves"] == depart.to_dict()["treves"] and servi["guerres"] == depart.to_dict()["guerres"]
    assert servi["treves"][0]["maisons"] == [ANGLETERRE, FRANCE]
    assert servi["treves"][0]["date_de_fin"] == c.date_de_tick(servi["treves"][0]["fin"])
    assert [r.raison.regle for r in depart.revendications] == ["revendication"] * len(document["revendications"])
    # Une trêve échue n'est plus servie ; le monde la garde.
    plus_tard = copy.deepcopy(depart)
    plus_tard.ticks_ecoules = depart.treves[1].fin
    assert [t["identifiant"] for t in G.document_de_la_guerre(plus_tard)["treves"]] == [0]
    assert len(plus_tard.to_dict()["treves"]) == len(depart.treves)
    # Contre-épreuve : un monde construit à la main n'a ni guerre, ni trêve, ni lien.
    nu = World({}, [])
    assert (nu.guerres, nu.treves, nu.revendications, nu.liens_des_maisons) == ([], [], (), {})


# --- La paix --------------------------------------------------------------------

def test_la_treve_de_france_et_d_angleterre_refuse_puis_expire(depart):
    monde = copy.deepcopy(depart)
    fin = monde.treves[0].fin
    refus = "une trêve vous lie à cette maison jusqu'au 28 septembre 1426"
    assert _illisible(refus) is None
    for maison, cible in ((FRANCE, ANGLETERRE), (ANGLETERRE, FRANCE), (BAR, ANGLETERRE)):
        assert _refus(monde, maison, cible) == refus
        assert R.treve_entre(monde, maison, cible) == monde.treves[0]
    monde.ticks_ecoules = fin - 1
    assert _refus(monde, FRANCE, ANGLETERRE) == refus
    # Échue, la trêve ne lie plus : reste l'absence de raison.
    monde.ticks_ecoules = fin
    assert R.treve_entre(monde, FRANCE, ANGLETERRE) is None
    assert _refus(monde, FRANCE, ANGLETERRE).startswith(SANS_RAISON[1:])


def test_ni_suzerain_ni_vassal_ni_meme_suzerain(depart):
    cas = [
        (BAR, FRANCE, "cette maison est votre suzerain : on ne lui déclare pas la guerre"),
        (FRANCE, BAR, "cette maison est votre vassale : on ne lui déclare pas la guerre"),
        ("seigneurie-4", "seigneurie-5", "cette maison sert le même suzerain que vous : on ne lui déclare pas la guerre"),
    ]
    for maison, cible, texte in cas:
        assert R.verifier_paix_interieure(depart, maison, cible) == texte == _refus(depart, maison, cible)
    # Le suzerain que la puissance déclare compte comme celui du registre : la Bourgogne relève de la France.
    par_id = R.index_des_maisons(depart)
    assert par_id["grande-27"].suzerain is None and R.chaine(depart, par_id, "grande-27") == ["grande-27", FRANCE]
    # Le plausible sans État sous Bar : la paix intérieure ne dit rien, et la maison sans lien ni raison est refusée.
    assert R.verifier_paix_interieure(depart, BAR, LORRAINE) is None
    with pytest.raises(AssertionError):
        assert _refus(depart, BAR, LORRAINE) is None
    assert _refus(depart, BAR, LORRAINE).startswith(SANS_RAISON[1:])
    # Le Saint-Empire ne l'interdit pas à ses membres : ce que la guerre y coûte est dans test_diplomatie.py.
    assert "Saint-Empire" in R.ensembles(depart, R.chaine(depart, par_id, "seigneurie-2"))
    assert R.ensembles(depart, R.chaine(depart, par_id, "seigneurie-2")) == R.ensembles(depart, R.chaine(depart, par_id, "grande-38"))
    assert R.verifier_paix_interieure(depart, "seigneurie-2", "grande-38") is None


def test_un_seigneur_ne_declare_pas_sans_son_suzerain_et_la_cible_doit_tenir_un_lieu(depart):
    monde = copy.deepcopy(depart)
    cid, maitre = _voisine_de_venise(monde)
    assert _refus(monde, maitre, MOREE) == "un seigneur ne déclare pas la guerre sans son suzerain"
    assert _refus(monde, MOREE, MOREE) == "on ne se déclare pas la guerre à soi-même"
    assert _refus(monde, MOREE, VENISE) is None
    par_id = R.index_des_maisons(monde)
    for cellule in monde.cells.values():
        for lieu in cellule.lieux:
            if lieu.maitre is not None and VENISE in R.chaine(monde, par_id, lieu.maitre):
                ecrire_maitre(lieu, None)
    assert _refus(monde, MOREE, VENISE) == "cette maison ne tient aucun lieu : rien à prendre"


# --- Les raisons ------------------------------------------------------------------

def test_la_terre_disputee_est_une_raison(depart):
    monde = copy.deepcopy(depart)
    par_id = R.index_des_maisons(monde)
    partagees = [cid for cid, cellule in sorted(monde.cells.items())
                 if {MOREE, VENISE} <= {R.tete_du_pays(par_id, l.maitre) for l in cellule.lieux if l.maitre}]
    assert partagees, "aucune terre partagée : échantillon vide"
    _cid, maitre = _voisine_de_venise(monde)
    assert _refus(monde, MOREE, maitre) is None
    raison = R.raison_de_guerre(monde, MOREE, maitre)
    assert (raison.regle, raison.cell_id) == ("terre_disputee", partagees[0])
    # La guerre s'ouvre contre le pays du seigneur visé, une seule fois.
    avant = len(monde.guerres)
    ouverte = G.declarer(monde, MOREE, maitre)
    assert (ouverte.agresseur, ouverte.defenseur, ouverte.raison) == (MOREE, VENISE, raison)
    assert G.declarer(monde, MOREE, VENISE) is None and len(monde.guerres) == avant + 1
    assert _refus(monde, MOREE, VENISE) == "vous êtes déjà en guerre avec cette maison"
    # Contre-épreuve : Venise sortie des terres partagées, plus de raison, et rien ne s'ouvre.
    sans = copy.deepcopy(depart)
    for cid in partagees:
        for lieu in sans.cells[cid].lieux:
            if lieu.maitre is not None and R.tete_du_pays(par_id, lieu.maitre) == VENISE:
                ecrire_maitre(lieu, None)
    assert R.raison_de_guerre(sans, MOREE, maitre) is None
    assert _refus(sans, MOREE, maitre).startswith(SANS_RAISON[1:])
    assert G.declarer(sans, MOREE, maitre) is None and len(sans.guerres) == avant


def test_la_place_perdue_est_une_raison_tant_que_le_preneur_la_tient(depart):
    assert R.raison_de_guerre(depart, BAR, LORRAINE) is None
    monde, cid = _bar_perd_sa_capitale(depart)
    raison = R.raison_de_guerre(monde, BAR, LORRAINE)
    assert (raison.regle, raison.cell_id) == ("place_perdue", cid)
    assert _refus(monde, BAR, LORRAINE) is None
    # Contre-épreuves : la prise d'un autre, puis la place sortie des mains du preneur.
    autre = copy.deepcopy(monde)
    autre.prises = [dict(p, de=FRANCE) for p in autre.prises]
    assert R.raison_de_guerre(autre, BAR, LORRAINE) is None
    rendue = copy.deepcopy(monde)
    for rang in rendue.prises[0]["rangs"]:
        ecrire_maitre(rendue.cells[cid].lieux[rang], BAR)
    assert R.raison_de_guerre(rendue, BAR, LORRAINE) is None
    assert _refus(rendue, BAR, LORRAINE).startswith(SANS_RAISON[1:])


def test_la_place_prise_a_un_seigneur_du_pays_est_une_raison_pour_sa_tete(depart):
    par_id = R.index_des_maisons(depart)
    seigneur, cid = next((cellule.lieux[0].maitre, cid) for cid, cellule in sorted(depart.cells.items())
                         if cellule.lieux[0].maitre != FRANCE and cellule.lieux[0].maitre is not None
                         and R.tete_du_pays(par_id, cellule.lieux[0].maitre) == FRANCE)
    assert R.raison_de_guerre(depart, FRANCE, LORRAINE) is None
    monde = copy.deepcopy(depart)
    monde.armees = [G.Armee(0, LORRAINE, cid, 0, ((cid, 0, 10),), 0.0, 0, siege=cid)]
    G.tomber(monde, monde.armees[0])
    monde.armees = []
    assert monde.prises[0]["de"] == seigneur != FRANCE
    raison = R.raison_de_guerre(monde, FRANCE, LORRAINE)
    assert (raison.regle, raison.cell_id) == ("place_perdue", cid)
    # Contre-épreuve : prise à un seigneur d'un autre pays, elle ne donne rien à la France.
    autre = copy.deepcopy(monde)
    autre.prises = [dict(p, de=BAR) for p in autre.prises]
    assert R.raison_de_guerre(autre, FRANCE, LORRAINE) is None


def test_la_revendication_est_une_raison_pour_qui_la_porte(depart):
    sans = copy.copy(depart)
    sans.revendications = ()
    assert depart.revendications
    for revendication in depart.revendications:
        maison, cible = revendication.maison, revendication.cible
        assert R.raison_de_guerre(depart, maison, cible) == revendication.raison
        assert _refus(depart, maison, cible) is None
        assert R.raison_de_guerre(depart, cible, maison) != revendication.raison
        assert R.raison_de_guerre(sans, maison, cible) != revendication.raison
    # Contre-épreuve : au moins une revendication est la seule raison ; retirée, la guerre se refuse.
    seules = [r for r in depart.revendications if R.raison_de_guerre(sans, r.maison, r.cible) is None]
    assert seules, "aucune revendication seule : échantillon vide"
    assert all(_refus(sans, r.maison, r.cible).startswith(SANS_RAISON[1:]) for r in seules)


# --- Les vassaux ------------------------------------------------------------------

def test_le_vassal_suit_la_guerre_de_son_suzerain_et_ne_l_engage_pas(depart):
    monde = copy.deepcopy(depart)
    assert not G.en_guerre(monde, BAR, LORRAINE)
    monde.guerres = [*depart.guerres, G.Guerre(len(depart.guerres), FRANCE, LORRAINE, 0)]
    assert G.en_guerre(monde, BAR, LORRAINE) and G.en_guerre(monde, LORRAINE, BAR)
    monde.guerres = [*depart.guerres, G.Guerre(len(depart.guerres), BAR, LORRAINE, 0)]
    assert G.en_guerre(monde, BAR, LORRAINE) and not G.en_guerre(monde, FRANCE, LORRAINE)
    # Une déclaration déposée contre un seigneur engage son pays.
    _cid, maitre = _voisine_de_venise(depart)
    assert G.en_guerre(depart, MOREE, VENISE, [(MOREE, maitre)])
    assert not G.en_guerre(depart, MOREE, VENISE)


# --- Les rivaux -------------------------------------------------------------------

def test_les_rivaux_sont_ceux_a_qui_la_declaration_passe(depart):
    par_id = R.index_des_maisons(depart)
    tetes = sorted({R.tete_du_pays(par_id, m.id) for m in depart.maisons})
    perdu, _cid = _bar_perd_sa_capitale(depart)
    mondes = [(depart, maison) for maison in (BAR, MOREE, ANGLETERRE, "grande-2", FRANCE, "grande-10", "grande-15")]
    regles = set()
    for monde, maison in [*mondes, (perdu, BAR)]:
        trouves = R.rivaux(monde, maison)
        attendus = {t: R.raison_de_guerre(monde, maison, t, par_id) for t in tetes if _refus(monde, maison, t) is None}
        assert trouves == attendus and list(trouves) == sorted(trouves)
        regles |= {raison.regle for raison in trouves.values()}
    assert regles == {"revendication", "place_perdue", "terre_disputee"}, regles
    # Contre-épreuves : la guerre ouverte retire le rival, et un seigneur sous un autre n'en a aucun.
    assert VENISE in R.rivaux(depart, MOREE)
    en_guerre = copy.copy(depart)
    en_guerre.guerres = [*depart.guerres, G.Guerre(len(depart.guerres), MOREE, VENISE, 0)]
    assert VENISE not in R.rivaux(en_guerre, MOREE)
    assert R.rivaux(depart, _voisine_de_venise(depart)[1]) == {}


# --- Le service -------------------------------------------------------------------

def test_le_service_sert_la_raison_des_guerres_et_de_la_cible():
    from sim.tests.test_monde import _service_epreuve, requete_service

    with _service_epreuve() as (serveur, port):
        statut, document, _ = requete_service(port, "/guerres")
        noms = [g["nom"] for g in _document()["guerres"]]
        assert statut == 200 and [g["raison"]["nom"] for g in document["guerres"]] == noms
        assert all(g["raison"]["texte"] and g["raison"]["source"] for g in document["guerres"])
        assert [t["raison"]["regle"] for t in document["treves"]] == ["treve_de_1400"] * len(_document()["treves"])
        with serveur.verrou_tick:
            cid, maitre = _voisine_de_venise(serveur.world)
            attendue = R.raison_de_guerre(serveur.world, MOREE, maitre).en_document()
            paris = R.index_des_maisons(serveur.world)[FRANCE].cell_id
        cible = requete_service(port, f"/guerres/ordres?maison={MOREE}&cell={cid}")[1]["cible"]
        assert (cible["maitre"], cible["defenseur"], cible["raison"]) == (maitre, VENISE, attendue)
        assert cible["declaration"] == {"refus": None}
        refusee = requete_service(port, f"/guerres/ordres?maison={MOREE}&cell={paris}")[1]["cible"]
        assert refusee["declaration"]["refus"] and refusee["defenseur"] and refusee["raison"] is None
