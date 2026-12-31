"""Le paysage servi (MODELE.md, « Le paysage, vue dérivée »).

Ce qui couvre la terre d'un lieu et ce qui y est bâti suivent ses habitants : plus de gens font plus de champs et de
maisons et moins de bois ; une terre vidée de moitié perd des champs et des maisons, partout sur la carte. Les six parts
font mille. Le nom servi est un vrai nom ou rien. Un siège, un chantier, un incendie se lisent au bourg de leur terre, le
jour où ils ont lieu. Le document se lit sur des copies : le monde qui change après la publication ne le change pas.

Contre-épreuves : des champs qui ne suivent pas les gens, des maisons figées, une part perdue par l'arrondi et un seuil à
l'envers rougissent.
"""

import copy
import json
import pathlib
from http import HTTPStatus
from types import SimpleNamespace

import pytest

from sim import paysage, service
from sim.lieux import surfaces_des_lieux
from sim.noms import est_une_designation, sources_des_noms
from sim.paysage import (BOIS, BOURG, CHAMPS, CHANTIER, COUVERTS, INCENDIE, MILLIEMES, PRES, SIEGE, VILLAGE, VILLE,
                         PaysageInvalide, batis_du_monde, charger_regles, couvert_du_lieu, document_du_paysage, en_milliemes, etats_du_monde,
                         jours_des_temperatures, lire_regles, maisons_du_lieu, terres_du_monde)
from sim.plan import Plan, Rue
from sim.tests.test_monde import requete_service
from sim.tests.test_noms_de_l_atlas import _service_local
from sim.world import World

# Un peu de tout ce que la carte porte : plaine, montagne, désert, delta, Nord. (cellule, ce qu'elle est)
SAVOIE, MILAN, FLANDRE, ZAB, LE_CAIRE = 10433, 10466, 10391, 10103, 8992
# À partir de cette part servie, la moitié des gens en moins se lit même après l'arrondi au millième.
CHAMPS_VISIBLES = 10
# Sous ce nombre d'habitants, un hameau n'a qu'une ou deux maisons, et ne peut pas toujours en perdre une.
UN_VRAI_LIEU = 61


@pytest.fixture(scope="module")
def serveur():
    with service.ServeurMonde(("127.0.0.1", 0), 0, 0) as monte:
        yield monte


@pytest.fixture(scope="module")
def monde():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return charger_regles()


@pytest.fixture(scope="module")
def terres(monde, regles):
    _listes, table, vue = sources_des_noms(monde)
    return terres_du_monde(monde, table, vue, regles)


@pytest.fixture(scope="module")
def lieux(monde):
    """(cellule, rang, habitants, surface) de chaque lieu habité du monde."""
    tous = []
    for cell_id, cellule in monde.cells.items():
        surfaces = surfaces_des_lieux(cell_id, cellule.area_km2)
        tous += [(cell_id, lieu.rang, lieu.population, surfaces[lieu.rang]) for lieu in cellule.lieux if lieu.population > 1]
    assert len(tous) > 6000, "la carte n'a presque aucun lieu habité : l'épreuve ne prouverait rien"
    return tous


@pytest.fixture(scope="module")
def document(serveur):
    return json.loads(serveur.etat_publie.paysage.octets())


# --- Ce que les gens font à la terre ---

def _ne_se_dessinent_pas_pareil(terre, surface, regles):
    petit, grand = (couvert_du_lieu(terre, gens, surface, regles) for gens in (500, 10_000))
    assert grand[CHAMPS] > petit[CHAMPS], "dix mille habitants labourent comme cinq cents"
    assert terre.bois == 0 or grand[BOIS] < petit[BOIS], "dix mille habitants coupent comme cinq cents"
    assert en_milliemes(grand) != en_milliemes(petit)
    assert maisons_du_lieu(10_000, regles) >= 2 * maisons_du_lieu(500, regles), "dix mille habitants logent comme cinq cents"


@pytest.mark.parametrize("cell_id", [SAVOIE, MILAN, FLANDRE, LE_CAIRE])
def test_cinq_cents_et_dix_mille_habitants_ne_se_dessinent_pas_pareil(monde, terres, regles, cell_id):
    surface = surfaces_des_lieux(cell_id, monde.cells[cell_id].area_km2)[0]
    _ne_se_dessinent_pas_pareil(terres[cell_id], surface, regles)


def test_une_terre_videe_de_moitie_perd_des_champs_et_des_maisons_partout(terres, regles, lieux):
    vus = 0
    for cell_id, rang, gens, surface in lieux:
        plein, vide = (couvert_du_lieu(terres[cell_id], g, surface, regles) for g in (gens, gens // 2))
        assert vide[CHAMPS] < plein[CHAMPS], f"{cell_id} rang {rang} : {gens} habitants, la moitié en moins et tous les champs"
        assert vide[BOIS] >= plein[BOIS], f"{cell_id} rang {rang} : le bois recule d'une terre qui se vide"
        if gens >= UN_VRAI_LIEU:
            assert maisons_du_lieu(gens // 2, regles) < maisons_du_lieu(gens, regles), f"{cell_id} rang {rang} : {gens} habitants"
        servis = en_milliemes(plein)[0], en_milliemes(vide)[0]
        if servis[0] >= CHAMPS_VISIBLES:
            vus += 1
            assert servis[1] < servis[0], f"{cell_id} rang {rang} : {servis} millièmes servis"
    assert vus > 0.9 * len(lieux), f"{vus} lieux sur {len(lieux)} ont des champs visibles : le seuil cache trop de lieux"


def test_une_regle_qui_plafonne_les_champs_rougit(monde, terres, regles, lieux):
    # Un plafond net : au-delà des gens que ses champs nourrissent, un lieu les laboure tous, vidé de moitié ou non.
    plafonnes = [(c, r) for c, r, gens, surface in lieux if gens / surface > 2 * terres[c].nourris]
    assert plafonnes, "aucun lieu n'a le double des gens que sa terre nourrit : la contre-épreuve ne prouverait rien"
    sourd = SimpleNamespace(**{**vars(regles), "maisons": {"points": [[0, 7], [1, 7]]}, "champs": {"part_labouree": 0.0}})
    surface = surfaces_des_lieux(SAVOIE, monde.cells[SAVOIE].area_km2)[0]
    with pytest.raises(AssertionError):
        _ne_se_dessinent_pas_pareil(terres[SAVOIE], surface, sourd)


def test_les_champs_ne_depassent_jamais_ceux_de_la_recolte(terres, regles, lieux):
    for cell_id, rang, gens, surface in lieux:
        parts = couvert_du_lieu(terres[cell_id], gens, surface, regles)
        assert parts[CHAMPS] <= terres[cell_id].champs, f"{cell_id} rang {rang}"
        assert sum(parts.values()) == pytest.approx(1.0) and min(parts.values()) >= 0.0, f"{cell_id} rang {rang} : {parts}"


def test_les_parts_servies_font_mille(document):
    lus = [lieu for cellule in document["cells"] for lieu in cellule["lieux"]]
    assert len(lus) > 6000
    assert all(sum(l["couvert"]) == MILLIEMES and min(l["couvert"]) >= 0 and len(l["couvert"]) == len(COUVERTS) for l in lus)
    # Contre-épreuve : un arrondi au plus proche, sans rendre le reste, perd ou ajoute des millièmes.
    parts = {nom: 1 / len(COUVERTS) for nom in COUVERTS}
    assert sum(round(part * MILLIEMES) for part in parts.values()) != MILLIEMES and sum(en_milliemes(parts)) == MILLIEMES


def test_un_lieu_sans_personne_est_sans_champ_ni_pre_ni_maison(terres, regles):
    parts = couvert_du_lieu(terres[SAVOIE], 0, 100.0, regles)
    assert parts[CHAMPS] == 0 and parts[PRES] == 0 and parts[BOIS] > 0 and maisons_du_lieu(0, regles) == 0


def test_le_bois_ne_pousse_pas_au_desert_et_recule_dans_le_grand_nord(terres, regles):
    assert couvert_du_lieu(terres[ZAB], 350, 500.0, regles)[BOIS] == 0
    assert couvert_du_lieu(terres[SAVOIE], 10_000, 500.0, regles)[BOIS] > 0.2
    froides = [t for t in terres.values() if t.temperature_moyenne_c < regles.bois["froid_de_plein_bois_c"]]
    assert froides and all(t.bois < 1 for t in froides), "le froid ne borne aucun bois"


# --- Ce que le service donne ---

def test_la_route_sert_le_paysage_du_tick(serveur, document):
    monde = serveur.world
    assert document["tick"] == monde.ticks_ecoules and document["couverts"] == list(COUVERTS)
    assert [c["cell_id"] for c in document["cells"]] == sorted(monde.cells) and document["cell_count"] == len(monde.cells)
    assert document["jours_des_temperatures"] == list(jours_des_temperatures()) and len(jours_des_temperatures()) == 12
    for cellule in document["cells"]:
        assert [l["rang"] for l in cellule["lieux"]] == [l.rang for l in monde.cells[cellule["cell_id"]].lieux]
        assert len(cellule["temperatures_c"]) == 12
        assert min(cellule["temperatures_c"]) <= cellule["temperature_moyenne_c"] <= max(cellule["temperatures_c"])


def test_les_octets_de_la_route_sont_ceux_du_document(document):
    with _service_local() as (_, port):
        statut, servi, octets = requete_service(port, "/paysage")
        assert statut == HTTPStatus.OK and servi == document and octets == requete_service(port, "/paysage")[2]


def test_le_paysage_fige_du_pont_est_celui_du_service(document):
    # `paysage-graine0-ouest.json`, d'où les tests d'Unity lisent ce qui couvre la terre : les mêmes cellules que `formes-graine0-ouest.json`.
    dossier = pathlib.Path(__file__).resolve().parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"
    fige = json.loads((dossier / "paysage-graine0-ouest.json").read_bytes())
    ouest = [c["cell_id"] for c in json.loads((dossier / "formes-graine0-ouest.json").read_bytes())["cells"]]
    assert ouest and [c["cell_id"] for c in fige["cells"]] == ouest
    assert fige == {**document, "cell_count": len(ouest), "cells": [c for c in document["cells"] if c["cell_id"] in ouest]}


def figer():
    dossier = pathlib.Path(__file__).resolve().parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"
    ouest = [c["cell_id"] for c in json.loads((dossier / "formes-graine0-ouest.json").read_bytes())["cells"]]
    with service.ServeurMonde(("127.0.0.1", 0), 0, 0) as monte:
        servi = json.loads(monte.etat_publie.paysage.octets())
    fige = {**servi, "cell_count": len(ouest), "cells": [c for c in servi["cells"] if c["cell_id"] in ouest]}
    (dossier / "paysage-graine0-ouest.json").write_text(json.dumps(fige, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8", newline="\n")


def test_un_lieu_porte_son_vrai_nom_ou_aucun(document):
    lieux = {(c["cell_id"], l["rang"]): l for c in document["cells"] for l in c["lieux"]}
    noms = [l["nom"] for l in lieux.values() if l["nom"] is not None]
    assert len(noms) > 500 and not any(est_une_designation(nom) for nom in noms)
    assert (lieux[SAVOIE, 0]["nom"], lieux[SAVOIE, 0]["sorte"], lieux[SAVOIE, 0]["chateau"]) == ("Chambéry", VILLE, True)
    assert lieux[MILAN, 0]["nom"] == "Milan"
    # Un village n'a pas de nom, une ville close en a toujours un ; un bourg sans nom est celui d'une terre sans ville.
    assert all((l["sorte"] == VILLAGE) <= (l["nom"] is None) and (l["sorte"] == VILLE) <= (l["nom"] is not None) for l in lieux.values())
    assert all(rang == 0 for (_, rang), l in lieux.items() if l["sorte"] == BOURG and l["nom"] is None)


def test_un_chateau_est_la_ou_une_maison_a_son_siege(serveur, document):
    sieges = {(m.cell_id, m.rang) for m in serveur.world.maisons if m.cell_id is not None}
    batis = {(c["cell_id"], l["rang"]) for c in document["cells"] for l in c["lieux"] if l["chateau"]}
    assert batis and batis == {s for s in sieges if s[1] < len(serveur.world.cells[s[0]].lieux)}


def test_le_culte_est_celui_de_la_puissance_de_1400(document):
    cultes = {c["cell_id"]: c["culte"] for c in document["cells"]}
    assert cultes[LE_CAIRE] != cultes[SAVOIE] and cultes[SAVOIE] == cultes[MILAN]
    assert len({c for c in cultes.values() if c}) >= 3, "la carte de 1400 a au moins trois cultes"


def test_le_document_ne_suit_pas_le_monde_apres_la_publication():
    with service.ServeurMonde(("127.0.0.1", 0), 0, 0) as monte:
        publie, temoin = monte.etat_publie.paysage, monte._construire_etat(0, -1).paysage
        attendu = temoin.octets()
        for cellule in monte.world.cells.values():
            for lieu in cellule.lieux:
                lieu.population //= 2
        assert publie.octets() == attendu, "le paysage publié a lu le monde d'après"
        assert monte._construire_etat(0, -1).paysage.octets() != attendu, "la moitié des gens en moins ne change rien"


def test_le_tick_ne_calcule_aucun_paysage(monkeypatch):
    def sonde(*_args, **_kwargs):
        raise AssertionError("le tick a calculé le paysage")

    monkeypatch.setattr(service._paysage, "document_du_paysage", sonde)
    with service.ServeurMonde(("127.0.0.1", 0), 0, 0) as monte:
        monte.jouer_un_tick()


# --- Ce qui arrive ce jour-là ---

def test_un_siege_un_chantier_un_incendie_se_lisent_au_bourg(serveur, regles):
    rue = [(0.0, 0.0), (20.0, 0.0)]
    monde = SimpleNamespace(
        ticks_ecoules=40, sieges={SAVOIE: object()},
        batiments_de_province=[SimpleNamespace(cell_id=SAVOIE, en_chantier=True, nature="alpage"),
                               SimpleNamespace(cell_id=MILAN, en_chantier=False, nature="vignoble"),
                               SimpleNamespace(cell_id=MILAN, en_chantier=False, nature="forteresse")],
        cites={FLANDRE: SimpleNamespace(chantiers=(object(),)), MILAN: SimpleNamespace(chantiers=())},
        plans={ZAB: Plan(rues=[Rue(1, rue, 4.0, en_chantier=True, foyers=1, travail_requis=10)]), LE_CAIRE: Plan(rues=[Rue(1, rue, 4.0)])},
        quartiers={ZAB: SimpleNamespace(incendies=[SimpleNamespace(tick=39)]), LE_CAIRE: SimpleNamespace(incendies=[SimpleNamespace(tick=1)])})
    etats = etats_du_monde(monde)
    assert etats == {SAVOIE: (CHANTIER, SIEGE), FLANDRE: (CHANTIER,), ZAB: (CHANTIER, INCENDIE)}, "un ouvrage achevé et un vieux feu ne se voient plus"
    publie = serveur.etat_publie.paysage._document
    lus = document_du_paysage(paysage.Publie(publie[0], {c: (e.area_km2, [(l.rang, l.population) for l in e.lieux]) for c, e in publie[2].items()},
                                             publie[3], publie[1], etats, 40, publie[6], batis_du_monde(monde)), regles)
    portes = {(c["cell_id"], l["rang"]): l["etats"] for c in lus["cells"] for l in c["lieux"] if l["etats"]}
    assert portes == {(SAVOIE, 0): [CHANTIER, SIEGE], (FLANDRE, 0): [CHANTIER], (ZAB, 0): [CHANTIER, INCENDIE]}
    # Ce que la province a bâti se lit une fois achevé, dans l'ordre de ses données et non de ses dates.
    assert {c["cell_id"]: c["batis"] for c in lus["cells"] if c["batis"]} == {MILAN: ["forteresse", "vignoble"]}


# --- Les chiffres refusés ---

def _altere(regles, chemin, valeur):
    document = copy.deepcopy(vars(regles))
    table, cle = chemin
    document[table][cle] = valeur
    return document


@pytest.mark.parametrize("chemin, valeur, nomme", [
    (("champs", "part_labouree"), 1.0, "champs.part_labouree"),
    (("champs", "part_labouree"), 0, "champs.part_labouree"),
    (("roche", "montagne"), 1.2, "roche.montagne"),
    (("marais", "plaine"), None, "marais.plaine"),
    (("roche", "marais"), 0.7, "roche.marais"),
    (("pres", "part_au_plus"), -0.1, "pres.part_au_plus"),
    (("pres", "eau_sans_herbe_mm"), 900.0, "eau_sans_herbe_mm"),
    (("bois", "froid_de_plein_bois_c"), -5.0, "froid_sans_bois_c"),
    (("bois", "habitants_par_km2_au_plus"), 0, "habitants_par_km2_au_plus"),
    (("maisons", "points"), [[0, 0], [100, 5], [200, 3]], "maisons.points"),
    (("maisons", "points"), [[0, 0], [0, 5]], "maisons.points"),
    (("maisons", "points"), [[0, 0]], "maisons.points"),
    (("etats", "jours_d_un_incendie"), "dix", "jours_d_un_incendie"),
])
def test_un_chiffre_faux_est_refuse_en_le_nommant(regles, chemin, valeur, nomme):
    lire_regles(copy.deepcopy(vars(regles)))
    with pytest.raises(PaysageInvalide, match=nomme.replace(".", r"\.")):
        lire_regles(_altere(regles, chemin, valeur))
