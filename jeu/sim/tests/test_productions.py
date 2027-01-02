"""Ce que donne la terre et ce que font les métiers (`sim/productions.py`, `data/productions.toml`, `data/terroirs.toml`).

- Les données : une façon fait un bien avec d'autres et y gagne ; un lieu a son nom, sa place sur la carte et sa source.
- La carte : chaque bien vient d'où il venait vers 1400, et les gisements de la carte figée sont au marché.
- Le mois : on fait plus d'un bien qui laisse plus, rien d'un bien qui ne laisse plus rien.
"""
import copy
from dataclasses import replace
import json
import tomllib
from pathlib import Path

import pytest

from sim import batiments as BA, biens as B, productions as P
from sim.paysage import charger_regles as regles_du_paysage
from sim.world import World

CARTE = Path(__file__).parents[2] / "data/world-1400.json"
CHAMBERY, SALINS, DIJON, BERGEN, AVIGNON, NANTES = 10433, 10432, 10420, 10104, 10426, 10191
# Le nom que la carte figée donne à un bien du marché ; l'or et l'argent vont aux ateliers de monnaie (`sim.monnaie`), et le
# marché ne connaît ni le charbon de terre, ni le mercure, ni le plomb.
BIEN_D_UN_GISEMENT = {"fer": "fer", "sel": "sel", "cuivre": "cuivre", "etain": "cuivre", "alun": "teintures"}
HORS_DU_MARCHE = {"argent", "charbon", "mercure", "or", "plomb"}


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return P.charger_regles()


def _document(chemin=P._CHEMIN):
    with open(chemin, "rb") as fichier:
        return tomllib.load(fichier)


def _lire(document):
    return P.lire_regles(document, B.charger_regles())


def _facon(document, id_):
    return next(facon for facon in document["facons"] if facon["id"] == id_)


# --- Les données ------------------------------------------------------------------------

@pytest.mark.parametrize("champ, valeur, motif", [
    ("bien", "ambre", "bien"), ("sorte", "magie", "sorte"), ("emploie", {"vin": 1}, "d'autres biens que le sien"),
    ("emploie", {"soieries": 1}, "moins que ce que le bien vaut"), ("rend", {"mer": 3}, "rend"), ("climat", {"ete_c": [20]}, "deux seuils"),
    ("climat", {"ete_c": [20, 20]}, "deux seuils"), ("relief", {"abysse": 2}, "relief"), ("au_plus_par_habitant", -1, "au_plus_par_habitant"),
    ("nom", "", "nom"), ("bonus", 2, "facons.vigne")])
def test_une_facon_qui_ne_tient_pas_est_refusee(champ, valeur, motif):
    document = _document()
    _lire(document)
    _facon(document, "vigne")[champ] = valeur
    with pytest.raises(P.ProductionInvalide, match=motif):
        _lire(document)


def test_deux_facons_du_meme_nom_et_un_metier_toujours_ouvert_sont_refuses():
    document = _document()
    document["facons"].append(copy.deepcopy(document["facons"][0]))
    with pytest.raises(P.ProductionInvalide, match="un identifiant par façon"):
        _lire(document)
    document = _document()
    document["offre"]["metier"]["rien_sous"] = 1
    with pytest.raises(P.ProductionInvalide, match="rien_sous"):
        _lire(document)


@pytest.mark.parametrize("ligne, motif", [
    (["Salins", 46.94, 5.88, 14000], "une source du fichier"), (["Salins", 46.94, 5.88, 14000, "personne"], "une source du fichier"),
    (["Salins", 46.94, 5.88, 0, "hls"], "strictement positif"), (["Salins", "nord", 5.88, 1, "hls"], "nombre")])
def test_un_lieu_sans_source_ou_sans_nombre_est_refuse(regles, ligne, motif):
    document = _document(P._CHEMIN_DES_LIEUX)
    document["tonnes"]["chaudiere"][0] = ligne
    with pytest.raises(P.ProductionInvalide, match=motif):
        P.lire_lieux(document, regles, B.charger_regles().rang)


def test_une_facon_neuve_s_ajoute_sans_toucher_au_code(depart, regles):
    """Un moulin à foulon, écrit dans la seule table, fait des draps avec la laine du pays."""
    document = _document()
    document["facons"].append({"id": "foulon", "nom": "Moulins à foulon", "bien": "draps", "sorte": "metier", "par_habitant": 0.2,
                               "emploie": {"laine": 1.1, "bois": 0.5}})
    avec = _lire(document)
    terroirs = P.terroirs_du_monde(depart, avec, P.lire_lieux(_document(P._CHEMIN_DES_LIEUX), avec, B.charger_regles().rang))
    neuve = P.capacites(depart.cells[CHAMBERY], terroirs[CHAMBERY], regles_du_paysage())[avec.rang["foulon"]]
    assert "foulon" not in regles.rang and neuve == pytest.approx(0.2 * depart.cells[CHAMBERY].population * P.part_du_mois())


# --- La carte ------------------------------------------------------------------------------

def _peut(monde, cid, regles, *facons) -> float:
    """Les kilos d'un mois que la province tirerait de ces façons au prix d'ordinaire."""
    capacites = P.capacites(monde.cells[cid], monde.terroirs[cid], regles_du_paysage())
    return sum(capacites[regles.rang[facon]] for facon in facons)


def test_chaque_bien_de_la_terre_vient_d_ou_il_venait(depart, regles):
    def par_tete(cid, *facons):
        return _peut(depart, cid, regles, *facons) / depart.cells[cid].population
    assert par_tete(DIJON, "vigne") > 2 * par_tete(CHAMBERY, "vigne") and par_tete(BERGEN, "vigne") == 0
    assert par_tete(AVIGNON, "olivier") > 0 == par_tete(CHAMBERY, "olivier") == par_tete(BERGEN, "olivier")
    assert par_tete(CHAMBERY, "laitage") > 1.5 * par_tete(AVIGNON, "laitage")
    assert par_tete(SALINS, "chaudiere") > 1 > par_tete(CHAMBERY, "chaudiere") and par_tete(NANTES, "marais_salant") > 10
    assert par_tete(BERGEN, "peche") > 10 * par_tete(CHAMBERY, "peche")


def test_chaque_gisement_de_la_carte_figee_est_au_marche(depart, regles):
    """La carte donne 27 gisements ; celui dont le marché a le bien a son lieu dans la même province."""
    lieux, biens = P.charger_lieux(), B.charger_regles()
    provinces = P._provinces_des_lieux(depart, [lieu for liste in lieux["tonnes"].values() for lieu in liste])
    au_marche = {(provinces[lieu], regles.facons[rang].bien) for rang, liste in lieux["tonnes"].items() for lieu in liste}
    vus, manquent = set(), []
    for cellule in json.loads(CARTE.read_text(encoding="utf-8"))["cellules"]:
        for gisement in cellule["gisements"]:
            bien = BIEN_D_UN_GISEMENT.get(gisement["ressource"])
            if bien is None:
                assert gisement["ressource"] in HORS_DU_MARCHE, gisement
                continue
            vus.add(gisement["ressource"])
            if (cellule["cell_id"], biens.rang[bien]) not in au_marche:
                manquent.append(gisement["nom"])
    assert vus == set(BIEN_D_UN_GISEMENT) and not manquent


def test_chaque_lieu_est_dans_sa_province_ou_tout_pres(depart):
    """Un lieu de mer ou de côte que la carte découpe de trop près va à la province voisine ; aucun ne part au bout du monde."""
    from sim.projection import projeter_epsg3035
    lieux = [lieu for section in P.charger_lieux().values() for liste in section.values() for lieu in liste]
    provinces = P._provinces_des_lieux(depart, lieux)
    assert len(lieux) > 200
    for lieu, cid in provinces.items():
        x, y = projeter_epsg3035(lieu.latitude, lieu.longitude)
        centre = depart.carte[cid]["centroid"]
        assert ((x - centre["x_m"]) ** 2 + (y - centre["y_m"]) ** 2) ** 0.5 < 400_000, lieu.nom
    assert next(cid for lieu, cid in provinces.items() if lieu.nom == "Salins") == SALINS


# --- Le mois ------------------------------------------------------------------------------------

def test_on_fait_plus_d_un_bien_qui_laisse_plus_et_rien_d_un_bien_qui_ne_laisse_rien(regles):
    for sorte in (P.TERRE, P.METIER):
        faits = [P.part_faite(regles.offre, sorte, gain) for gain in (0.0, 0.5, 1.0, 1.5, 50.0)]
        assert faits == sorted(faits) and faits[0] == 0 and faits[2] == 1 < faits[3] and faits[4] == regles.offre[sorte]["au_plus"], sorte
    # Un métier se replie à la racine de son gain ; la terre, tout droit jusqu'à ne plus rien donner.
    assert P.part_faite(regles.offre, P.METIER, 0.25) == 0.5
    assert P.part_faite(regles.offre, P.TERRE, (1 + regles.offre[P.TERRE]["rien_sous"]) / 2) == pytest.approx(0.5)


def _un_mois(monde, cid, prix=None):
    """Le mois de la province, à des prix posés par leur stock."""
    etal = monde.biens.etals[cid]
    for bien, fois in (prix or {}).items():
        etal.magasins[B.charger_regles().rang[bien]] /= fois * fois
    B._MoisDuMonde(monde, monde.biens).jouer(cid)
    return etal.mois


def test_des_draps_qui_ne_valent_plus_leur_laine_ne_se_tissent_plus(depart, regles):
    drap = regles.rang["drap_de_pays"]
    ordinaire = _un_mois(copy.deepcopy(depart), CHAMBERY).faits[drap]
    cher = _un_mois(copy.deepcopy(depart), CHAMBERY, {"draps": 1.5}).faits[drap]
    mevente = _un_mois(copy.deepcopy(depart), CHAMBERY, {"draps": 0.3, "laine": 2.0}).faits[drap]
    assert cher > ordinaire > 0 == mevente


def test_un_metier_sans_matiere_s_arrete_et_ne_cree_rien(depart, regles):
    monde, biens = copy.deepcopy(depart), B.charger_regles()
    terroir, stocks = monde.terroirs[CHAMBERY], monde.biens.etals[CHAMBERY].magasins
    sans_lin = [None if rang == regles.rang["liniere"] else kilos for rang, kilos in enumerate(terroir.par_km2)]
    monde.terroirs = {**monde.terroirs, CHAMBERY: replace(terroir, par_km2=tuple(sans_lin))}
    stocks[biens.rang["lin"]], avant = 0.0, stocks[biens.rang["toiles"]]
    mois = _un_mois(monde, CHAMBERY)
    assert mois.faits[regles.rang["tissage"]] == 0 and stocks[biens.rang["toiles"]] < avant


def test_une_specialite_achevee_donne_a_sa_province_et_emploie_ce_qu_il_faut(depart, regles):
    """La saline de Moûtiers fait du sel avec le bois du pays ; le même chantier, pas encore fini, ne fait rien."""
    biens, k = B.charger_regles(), regles.rang["chaudiere"]
    type_, faits = "saline", {}
    for fini in (False, True):
        monde = copy.deepcopy(depart)
        monde.batiments_de_province = [BA.BatimentDeProvince(1, type_, CHAMBERY, "grande-12", 1, int(fini), not fini, 0)]
        mois = _un_mois(monde, CHAMBERY)
        faits[fini] = mois.faits[k], mois.employes[biens.rang["bois"]]
    produit = BA.produit_ici(depart, BA.charger_types()[type_], CHAMBERY)
    assert produit.facon == "chaudiere"
    en_plus = produit.kg_par_millier * depart.cells[CHAMBERY].population / P.MILLIER * P.part_du_mois()
    sel_bois = dict(regles.facons[k].emploie)[biens.rang["bois"]]
    assert faits[True][0] - faits[False][0] > en_plus / 2
    assert faits[True][1] - faits[False][1] == pytest.approx((faits[True][0] - faits[False][0]) * sel_bois, rel=0.2)
