"""La guerre (`sim/guerre.py`, `data/guerre.toml`) : les données, les cinq gestes et leurs refus.

- Les données : des taux et des jours de niveau 2, et un bâtiment de levée qui
  existe parmi les bâtiments de province ; une donnée qui ne tient pas se refuse.
- Le refus : sans caserne achevée dans sa capitale tenue, la levée est refusée
  et dit pourquoi ; avec elle, la même levée passe.
- La part : un lieu ne donne pas plus que sa part de ses habitants sous les
  armes, levées déjà déposées comprises ; le modificateur « levee » la change.
- La conservation : la levée retire les hommes des lieux et des paysans et les
  vivres du grenier, le renvoi les rend ; personne ni aucun kilo ne se crée.
- Le siège : le bourg se rationne, des habitants fuient, et le compte du siège
  rend chaque jour sa population ; la place est fermée aux personnes.
"""
import copy
import json
import math
from pathlib import Path
import random
import re
import tomllib
import zlib
from dataclasses import replace

import pytest

import sim.constants as c
from sim import bataille as BA, conseil, famille as F, jauges as J, lois, rencontres, siege
from sim import batiments as B, diplomatie as D, engine, guerre as G, intentions as I, modificateurs as M, paix as P, raisons as R
from sim.intentions import IntentionRefusee, grain_libre, recevoir_intention
from sim import foyers
from sim.model import ecrire_habitants_par_metier, lire_habitants_par_metier
from sim.tests.disette import perdre_la_recolte
from sim.tests.test_famille_vie import _changer
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE
BAR = "seigneurie-1"
# La terre de départ qui a une raison de guerre contre le maître d'une place voisine : elle partage une terre
# avec Venise, qui tient le bourg d'à côté. Bar n'a de rival que sans place voisine à prendre.
MOREE = "seigneurie-3"
VENISE = "institution-13"
# La campagne a besoin d'un grand pays : deux mille hommes dépassent ce qu'une terre de départ peut tenir.
MILAN = "grande-10"
PORTUGAL = "grande-4"
POMERANIE = "grande-51"
BRUNSWICK = "grande-49"
STRAUBING = "grande-44"
LORRAINE = "grande-45"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def regles():
    return G.charger_regles()


def _capitale(monde, maison=BAR):
    return next(m for m in monde.maisons if m.id == maison).cell_id


def _avec_caserne(depart, maison=BAR, grain=20000.0):
    """Le monde de départ, une caserne achevée dans la capitale de la maison et du grain au grenier."""
    monde = copy.deepcopy(depart)
    cid = _capitale(monde, maison)
    regles = G.charger_regles()
    journees = B.charger_types()[regles.batiment_de_levee].journees
    monde.batiments_de_province = [B.BatimentDeProvince(0, regles.batiment_de_levee, cid, maison, journees, journees,
                                                        False, 0, 0)]
    monde.greniers[maison][NOURRITURE] = grain
    return monde


def _levee(cid, hommes=None, maison=BAR, vivres=500.0):
    """La levée de `hommes` (rang → hommes ; dix au bourg et cinq au rang 1 sans eux) dans la cellule `cid`."""
    hommes = {0: 10, 1: 5} if hommes is None else hommes
    return {"type": "lever_armee", "maison": maison, "lieux": [[cid, rang, n] for rang, n in sorted(hommes.items())],
            "vivres_kg": vivres}


def _voisine(monde, cid):
    """La première voisine terrestre, par cell_id, et le maître de son bourg."""
    voisines = sorted({e["b"] if e["a"] == cid else e["a"] for e in monde.adjacency
                       if cid in (e["a"], e["b"]) and e["a"] in monde.cells and e["b"] in monde.cells})
    assert voisines, f"cellule {cid} sans voisine terrestre : échantillon vide"
    return voisines[0], monde.cells[voisines[0]].lieux[0].maitre


def _cible_permise(monde, maison=MOREE):
    """La première voisine terrestre, par cell_id, dont le maître du bourg peut recevoir la guerre de `maison`,
    et ce maître."""
    cid = _capitale(monde, maison)
    voisines = sorted({e["b"] if e["a"] == cid else e["a"] for e in monde.adjacency
                       if e["kind"] == "land-land" and cid in (e["a"], e["b"])
                       and e["a"] in monde.cells and e["b"] in monde.cells})
    for voisine in voisines:
        maitre = monde.cells[voisine].lieux[0].maitre
        if G.verifier_declaration(monde, maison, maitre) is None:
            return voisine, maitre
    raise AssertionError(f"aucune voisine de {maison} à qui déclarer la guerre : échantillon vide")


def _appliquer(monde):
    engine._appliquer_intentions(monde)


def _comptes(monde):
    """Les habitants des lieux et des cellules, les paysans et le grain des greniers, armées comprises."""
    lieux = sum(l.population for cel in monde.cells.values() for l in cel.lieux)
    cellules = sum(cel.population for cel in monde.cells.values())
    paysans = sum(lire_habitants_par_metier(cel).get(c.METIER_PAYSANS, 0) for cel in monde.cells.values())
    soldats = sum(a.hommes for a in monde.armees)
    grain = math.fsum(p.get(NOURRITURE, 0.0) for p in monde.greniers.values())
    vivres = math.fsum(a.vivres_kg for a in monde.armees)
    return {"habitants": lieux + soldats, "cellules": cellules + soldats, "paysans": paysans + soldats,
            "grain": grain + vivres}


# --- Les données -------------------------------------------------------------

def test_les_regles_viennent_des_donnees(regles):
    with open(G._CHEMIN, "rb") as fichier:
        brut = tomllib.load(fichier)
    assert regles == G.Regles(brut["levee"]["part_maximale"], brut["levee"]["batiment"], brut["marche"]["km_par_jour"],
                              brut["marche"]["relief"], brut["vivres"]["ration_kg_par_homme_par_jour"], brut["vivres"]["part_prise_par_jour"],
                              brut["siege"]["jours_de_faim_avant_la_chute"], brut["ia"]["jours_de_marche_max"],
                              brut["ia"]["jours_de_siege_voulus"], brut["ia"]["hommes_minimum"],
                              brut["levee"]["part_du_pays"], brut["levee"]["hommes_maximum"],
                              brut["ia"]["annees_de_paix"], brut["siege"]["dette_maximale_rations"],
                              brut["siege"]["fuite_a_l_arrivee"], brut["siege"]["fuite_par_jour_de_faim"],
                              brut["ia"]["rapport_pour_secourir"], brut["siege"]["retour_des_fuyards"],
                              brut["ia"]["annees_de_paix_du_caractere"])
    caserne = B.charger_types()[regles.batiment_de_levee]
    assert caserne.modificateurs == () and caserne.pieces > 0 and caserne.un_par_cellule
    assert M.charger_donnees().grandeurs[G.GRANDEUR_LEVEE].lue


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("levee", "part_maximale"), 0, "part_maximale"),
    (("levee", "part_maximale"), 1.5, "part_maximale"),
    (("levee", "part_maximale"), True, "nombre fini"),
    (("levee", "batiment"), "donjon", "absent des bâtiments"),
    (("marche", "km_par_jour"), -2, "km_par_jour"),
    (("marche", "relief"), {"plaine": 1.0}, "marche.relief"),
    (("marche", "relief"), dict.fromkeys(c.facteurs_transport_par_relief(), 1.0) | {"montagne": 0}, "marche.relief.montagne"),
    (("marche", "relief"), dict.fromkeys(c.facteurs_transport_par_relief(), 1.0) | {"plaine": 1.5}, "marche.relief.plaine"),
    (("vivres", "part_prise_par_jour"), 2, "part_prise_par_jour"),
    (("siege", "jours_de_faim_avant_la_chute"), 0, "entier au moins égal à 1"),
    (("siege", "jours_de_faim_avant_la_chute"), 2.5, "entier au moins égal à 1"),
    (("siege", "dette_maximale_rations"), 0, "dette_maximale_rations"),
    (("siege", "dette_maximale_rations"), True, "nombre fini"),
    (("siege", "fuite_a_l_arrivee"), 1.5, "fuite_a_l_arrivee"),
    (("siege", "fuite_a_l_arrivee"), -0.1, "fuite_a_l_arrivee"),
    (("siege", "fuite_par_jour_de_faim"), 2, "fuite_par_jour_de_faim"),
    (("siege", "retour_des_fuyards"), 1.5, "retour_des_fuyards"),
    (("siege", "retour_des_fuyards"), -0.1, "retour_des_fuyards"),
    (("ia", "jours_de_marche_max"), 0, "entier au moins égal à 1"),
    (("ia", "hommes_minimum"), True, "entier au moins égal à 1"),
    (("ia", "annees_de_paix"), 0, "entier au moins égal à 1"),
    (("ia", "rapport_pour_secourir"), 0, "rapport_pour_secourir"),
    (("ia", "annees_de_paix_du_caractere"), 2, "table attendue"),
    (("ia", "annees_de_paix_du_caractere"), {"glouton": 1.0}, "trait inconnu : glouton"),
    (("ia", "annees_de_paix_du_caractere"), {"ambitieux": 0}, "annees_de_paix_du_caractere.ambitieux"),
    (("ia", "annees_de_paix_du_caractere"), {"craintif": -1.5}, "annees_de_paix_du_caractere.craintif"),
    (("levee", "part_du_pays"), 0, "part_du_pays"),
    (("levee", "part_du_pays"), 1.5, "part_du_pays"),
    (("levee", "hommes_maximum"), 0.5, "entier au moins égal à 1"),
    (("vivres", "kg"), 100, "champs"),
    (("solde", "pieces"), 3, "section inconnue"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    with open(G._CHEMIN, "rb") as fichier:
        document = tomllib.load(fichier)
    document.setdefault(chemin[0], {})[chemin[1]] = valeur
    with pytest.raises(G.GuerreInvalide, match=motif):
        G.lire_regles(document)
    # Contre-épreuve : le document du dépôt passe.
    assert G.charger_regles().batiment_de_levee == "caserne"


# --- Le refus sans caserne -------------------------------------------------------

@pytest.mark.parametrize("valeur, decimales, attendu", ((-5.2, 0, "−5"), (-0.4, 0, "0"), (-1234.5, 1, "−1\xa0234,5"), (1234.5, 2, "1\xa0234,5"), (0, 2, "0")))
def test_un_nombre_sous_zero_porte_le_vrai_signe_moins(valeur, decimales, attendu):
    assert G.ecrire_nombre(valeur, decimales) == attendu


def test_sans_caserne_achevee_la_levee_est_refusee_et_dit_pourquoi(depart):
    monde = copy.deepcopy(depart)
    cid = _capitale(monde)
    monde.greniers[BAR][NOURRITURE] = 20000.0
    with pytest.raises(IntentionRefusee, match="^la levée est fermée : aucune caserne achevée dans votre capitale$"):
        recevoir_intention(monde, _levee(cid))
    # Une caserne en chantier ne l'ouvre pas encore.
    journees = B.charger_types()["caserne"].journees
    monde.batiments_de_province = [B.BatimentDeProvince(0, "caserne", cid, BAR, journees, journees - 1, True, 0)]
    with pytest.raises(IntentionRefusee, match="aucune caserne achevée"):
        recevoir_intention(monde, _levee(cid))
    assert monde.intentions_en_attente == []
    # Son dernier jour de chantier l'achève : la même levée passe.
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    assert not monde.batiments_de_province[0].en_chantier
    geste = recevoir_intention(monde, _levee(cid))
    assert monde.intentions_en_attente == [geste]


def test_une_capitale_qui_n_est_plus_tenue_ferme_la_levee(depart):
    monde = _avec_caserne(depart)
    cid = _capitale(monde)
    recevoir_intention(monde, _levee(cid))
    monde.intentions_en_attente.clear()
    monde.cells[cid].lieux[0].maitre = "grande-3"
    with pytest.raises(IntentionRefusee, match="^la levée est fermée : le bourg de votre capitale n'est plus à vous$"):
        recevoir_intention(monde, _levee(cid))


# --- La part et les autres refus ----------------------------------------------------

def test_un_lieu_ne_donne_que_sa_part(depart, regles):
    # Le Portugal : son pays tient plus d'hommes que la part d'un de ses lieux, qui refuse donc le premier.
    monde = _avec_caserne(depart, PORTUGAL)
    cid = _capitale(monde, PORTUGAL)
    lieu = monde.cells[cid].lieux[1]
    assert lieu.maitre == PORTUGAL
    maximum = math.floor(regles.part_maximale_levee * lieu.population)
    assert G.hommes_du_pays_maximum(monde, PORTUGAL, regles) > maximum + 1
    assert maximum > 0 and G.levee_maximale(monde, cid, 1, regles) == maximum
    with pytest.raises(IntentionRefusee, match=f"peut en donner {G.ecrire_nombre(maximum)} hommes, "
                                               f"{G.ecrire_nombre(maximum + 1)} hommes demandés \\(au plus 10 %"):
        recevoir_intention(monde, _levee(cid, {1: maximum + 1}, maison=PORTUGAL))
    recevoir_intention(monde, _levee(cid, {1: maximum - 3}, maison=PORTUGAL, vivres=0))
    # Une levée déjà déposée compte : il ne reste que trois hommes à ce lieu.
    with pytest.raises(IntentionRefusee, match="peut en donner 3 hommes, 4 hommes demandés"):
        recevoir_intention(monde, _levee(cid, {1: 4}, maison=PORTUGAL, vivres=0))
    recevoir_intention(monde, _levee(cid, {1: 3}, maison=PORTUGAL, vivres=0))
    _appliquer(monde)
    # Levés, ils comptent encore dans la part : le lieu ne donne plus rien.
    assert G.levee_maximale(monde, cid, 1, regles) == 0
    # Le modificateur « levee » du lieu change la part.
    donnees = M.charger_donnees()
    definition = M.Definition("epreuve", "Épreuve", G.GRANDEUR_LEVEE, 0.5, "cellule", 0)
    M.poser(monde, "epreuve", "loi:levee", {"cellule": cid},
            M.Donnees(donnees.sources, donnees.grandeurs, {**donnees.definitions, "epreuve": definition}))
    leves = maximum
    assert G.levee_maximale(monde, cid, 1, regles) == math.floor(
        regles.part_maximale_levee * 1.5 * (lieu.population + leves)) - leves > 0


def test_les_refus_des_gestes_de_guerre(depart):
    monde = _avec_caserne(depart, grain=1000.0)
    cid = _capitale(monde)
    voisine, cible = _voisine(monde, cid)
    autre = next(l for l in monde.cells[cid].lieux if l.maitre != BAR)
    cas = [
        ({"type": "lever_armee", "maison": BAR, "lieux": [], "vivres_kg": 0}, "liste non vide"),
        ({"type": "lever_armee", "maison": BAR, "lieux": [[cid, 0]], "vivres_kg": 0}, "entiers attendus"),
        ({"type": "lever_armee", "maison": BAR, "lieux": [[cid, 0, 0]], "vivres_kg": 0}, "au moins un homme"),
        ({"type": "lever_armee", "maison": BAR, "lieux": [[cid, 0, 1], [cid, 0, 2]], "vivres_kg": 0}, "deux fois"),
        (_levee(cid, vivres=-1), "vivres_kg invalide"),
        (_levee(cid, vivres=1000.5), "^grenier insuffisant : 1 000,5 kg de vivres demandés, 1 000 kg disponibles$"),
        ({"type": "lever_armee", "maison": BAR, "lieux": [[cid, autre.rang, 1]], "vivres_kg": 0},
         "^ce lieu n'est pas à vous$"),
        ({"type": "lever_armee", "maison": BAR, "lieux": [[cid, 99, 1]], "vivres_kg": 0},
         "^ce lieu n'existe pas sur la carte$"),
        ({"type": "declarer_guerre", "maison": BAR, "cible": BAR}, "à soi-même"),
        ({"type": "declarer_guerre", "maison": BAR, "cible": "maison-inventee"}, "cible inconnue"),
        ({"type": "declarer_guerre", "maison": "maison-inventee", "cible": cible}, "maison inconnue"),
        ({"type": "marcher", "maison": BAR, "armee": 0, "cell": voisine, "rang": 0}, "^cette armée n'existe plus$"),
        ({"type": "assieger", "maison": BAR, "armee": True}, "armée invalide"),
        ({"type": "renvoyer_armee", "maison": BAR, "armee": 7}, "^cette armée n'existe plus$"),
        ({"type": "lever_armee", "maison": BAR, "lieux": [[cid, 0, 1]], "vivres_kg": 0, "jour": 3}, "champ inconnu"),
        ({"type": "marcher", "maison": BAR, "armee": 0, "cell": voisine}, "champ manquant : rang"),
    ]
    for intention, motif in cas:
        with pytest.raises(IntentionRefusee, match=motif):
            recevoir_intention(monde, intention)
    assert monde.intentions_en_attente == []
    # Les paysans : une cellule sans paysans ne lève personne, même dans sa part.
    sans = copy.deepcopy(monde)
    metiers = lire_habitants_par_metier(sans.cells[cid])
    paysans = metiers.pop(c.METIER_PAYSANS)
    metiers[c.METIER_OUVRIERS] = paysans
    sans.cells[cid].habitants_par_metier = metiers
    with pytest.raises(IntentionRefusee, match="^pas assez de paysans : 15 hommes demandés sur cette terre, 0 paysans$"):
        recevoir_intention(sans, _levee(cid, vivres=0))


def test_la_guerre_se_declare_puis_l_armee_marche_et_assiege(depart):
    monde = _avec_caserne(depart, MOREE)
    cid = _capitale(monde, MOREE)
    voisine, cible = _cible_permise(monde)
    assert cible != VENISE and R.tete_du_pays(R.index_des_maisons(monde), cible) == VENISE
    recevoir_intention(monde, _levee(cid, maison=MOREE))
    _appliquer(monde)
    armee = monde.armees[0]
    assert (armee.identifiant, armee.maison, armee.cell_id, armee.rang) == (0, MOREE, cid, 0)
    # L'armée n'assiège pas sa propre place, ni une place d'une maison avec qui elle n'est pas en guerre.
    with pytest.raises(IntentionRefusee, match="^cette place est à vous$"):
        recevoir_intention(monde, {"type": "assieger", "maison": MOREE, "armee": 0})
    # Une autre maison ne commande pas l'armée de la Morée.
    with pytest.raises(IntentionRefusee, match="^cette armée n'est pas à vous$"):
        recevoir_intention(monde, {"type": "renvoyer_armee", "maison": cible, "armee": 0})
    # Un seul geste par armée et par jour, le dernier donné : le renvoi efface la marche, la marche efface le renvoi.
    marcher = {"type": "marcher", "maison": MOREE, "armee": 0, "cell": voisine, "rang": 0}
    recevoir_intention(monde, marcher)
    recevoir_intention(monde, {"type": "renvoyer_armee", "maison": MOREE, "armee": 0})
    assert monde.intentions_en_attente == [I.RenvoyerArmee(MOREE, 0)]
    recevoir_intention(monde, marcher)
    assert monde.intentions_en_attente == [I.Marcher(MOREE, 0, voisine, 0)]
    # Un ordre refusé n'efface pas celui qui attend.
    with pytest.raises(IntentionRefusee, match="^l'armée est déjà à ce lieu$"):
        recevoir_intention(monde, marcher | {"cell": cid})
    assert monde.intentions_en_attente == [I.Marcher(MOREE, 0, voisine, 0)]
    _appliquer(monde)
    armee = monde.armees[0]
    assert armee.destination == (voisine, 0) and armee.route == (voisine,)
    with pytest.raises(IntentionRefusee, match="^l'armée marche encore : elle assiège une fois arrivée$"):
        recevoir_intention(monde, {"type": "assieger", "maison": MOREE, "armee": 0})
    # Arrivée (le maillon de la marche la pose là) : pas encore en guerre avec le maître.
    G._remplacer(monde, G.replace(armee, cell_id=voisine, rang=0, destination=None, route=()))
    with pytest.raises(IntentionRefusee, match="^vous n'êtes pas en guerre avec le maître de cette place$"):
        recevoir_intention(monde, {"type": "assieger", "maison": MOREE, "armee": 0})
    recevoir_intention(monde, {"type": "declarer_guerre", "maison": MOREE, "cible": cible})
    with pytest.raises(IntentionRefusee, match="^vous êtes déjà en guerre avec cette maison$"):
        recevoir_intention(monde, {"type": "declarer_guerre", "maison": VENISE, "cible": MOREE})
    # La déclaration déposée vaut pour le siège déposé après elle.
    recevoir_intention(monde, {"type": "assieger", "maison": MOREE, "armee": 0})
    _appliquer(monde)
    # La guerre s'ouvre contre le pays du maître visé, après celles de 1400, avec la raison lue.
    nouvelles = [g.en_document() for g in monde.guerres[len(depart.guerres):]]
    assert nouvelles == [
        {"identifiant": len(depart.guerres), "agresseur": MOREE, "defenseur": VENISE, "debut": monde.ticks_ecoules,
         "raison": R.raison_de_guerre(depart, MOREE, cible).en_document(), "allies": []}]
    assert nouvelles[0]["raison"]["regle"] == "terre_disputee"
    assert monde.armees[0].siege == voisine
    with pytest.raises(IntentionRefusee, match="^l'armée assiège déjà cette place$"):
        recevoir_intention(monde, {"type": "assieger", "maison": MOREE, "armee": 0})
    # Un lieu qui n'est pas un bourg n'est pas une place.
    G._remplacer(monde, G.replace(monde.armees[0], rang=1, siege=None))
    with pytest.raises(IntentionRefusee, match="^ce lieu n'est pas une place : l'armée n'est pas dans un bourg$"):
        recevoir_intention(monde, {"type": "assieger", "maison": MOREE, "armee": 0})


def test_un_siege_qui_remplace_une_marche_suit_la_declaration_qui_l_ouvre(depart):
    """La marche d'abord, la guerre ensuite, puis le siège à la place de la marche : le siège s'applique en dernier."""
    monde = _avec_caserne(depart, MOREE)
    cid = _capitale(monde, MOREE)
    voisine, cible = _cible_permise(monde)
    recevoir_intention(monde, _levee(cid, maison=MOREE))
    _appliquer(monde)
    G._remplacer(monde, G.replace(monde.armees[0], cell_id=voisine, rang=0))
    recevoir_intention(monde, {"type": "marcher", "maison": MOREE, "armee": 0, "cell": cid, "rang": 0})
    recevoir_intention(monde, {"type": "declarer_guerre", "maison": MOREE, "cible": cible})
    recevoir_intention(monde, {"type": "assieger", "maison": MOREE, "armee": 0})
    assert monde.intentions_en_attente == [I.DeclarerGuerre(MOREE, cible), I.Assieger(MOREE, 0)]
    _appliquer(monde)
    assert monde.armees[0].siege == voisine and monde.armees[0].destination is None


def test_une_armee_en_marche_dit_les_jours_qui_lui_restent(depart, regles):
    """Le devis compte les jours comme le maillon les fait : servi le jour J, « n jours » arrive au jour J + n."""
    monde = _avec_caserne(depart)
    cid = _capitale(monde)
    recevoir_intention(monde, _levee(cid, {1: 5}, vivres=0))
    _appliquer(monde)
    # Partie d'un lieu de campagne, elle gagne d'abord son bourg : ce tronçon compte aussi.
    G._remplacer(monde, replace(monde.armees[0], rang=1))
    but = max(sorted(_voisines_terrestres_de(monde, cid) & set(monde.cells)),
              key=lambda b: G.km_de_marche(monde, monde.armees[0], [b]))
    assert G.devis_des_ordres(monde, BAR)["armees"][0]["arrivee"] is None
    recevoir_intention(monde, {"type": "marcher", "maison": BAR, "armee": 0, "cell": but, "rang": 0})
    _appliquer(monde)
    lus = []
    while monde.armees[0].destination is not None:
        lus.append(G.devis_des_ordres(monde, BAR)["armees"][0]["arrivee"])
        monde.armees = [G._marcher_un_jour(monde, monde.armees[0], regles)]
    assert (monde.armees[0].cell_id, monde.armees[0].rang) == (but, 0) and len(lus) > 2, "échantillon vide"
    assert [lu["jours"] for lu in lus] == list(range(len(lus), 0, -1))
    ecarts = [a["km"] - b["km"] for a, b in zip(lus, lus[1:])]
    assert ecarts == pytest.approx([regles.vitesse_marche_km_par_jour] * len(ecarts))
    assert G.devis_des_ordres(monde, BAR)["armees"][0]["arrivee"] is None


def test_sans_chemin_terrestre_l_armee_ne_marche_pas(depart):
    monde = _avec_caserne(depart)
    cid = _capitale(monde)
    recevoir_intention(monde, _levee(cid))
    _appliquer(monde)
    terrestres = {x for e in monde.adjacency for x in (e["a"], e["b"])
                  if e["a"] in monde.cells and e["b"] in monde.cells}
    ile = min(set(monde.cells) - terrestres)
    with pytest.raises(IntentionRefusee, match="^aucun chemin terrestre jusqu'à ce lieu$"):
        recevoir_intention(monde, {"type": "marcher", "maison": BAR, "armee": 0, "cell": ile, "rang": 0})
    # Contre-épreuve : vers une voisine, la route existe.
    assert G.chemin(monde, cid, _voisine(monde, cid)[0]) is not None


ZAB = "seigneurie-6"


def _places_depuis_biskra(monde, regles):
    """cell_id → jours de marche de chaque bourg d'une autre racine que le Zab, par les chemins terrestres
    que le geste `marcher` du joueur suit : ce geste ne borne pas les jours, que seule l'IA limite."""
    from sim.convois import _plus_court
    par_id = {m.id: m for m in monde.maisons}
    sienne = G.racine(par_id, ZAB)
    places = {}
    for cid, km in _plus_court(monde, _capitale(monde, ZAB), facteur=G._allure).items():
        bourg = G._bourg(monde.cells[cid])
        if bourg is not None and bourg.maitre is not None and G.racine(par_id, bourg.maitre) != sienne:
            places[cid] = max(1, math.ceil(km / regles.vitesse_marche_km_par_jour))
    return places


def test_le_relief_freine_une_armee_moins_qu_un_convoi(depart, regles):
    from sim.convois import _longueur_arete
    plaine = max(regles.relief_de_marche, key=regles.relief_de_marche.get)
    vus = set()
    for arete in depart.adjacency:
        a, b = arete["a"], arete["b"]
        if arete["kind"] != "land-land" or a not in depart.cells or b not in depart.cells:
            continue
        reliefs = [depart.carte[cid]["relief"] for cid in (a, b)]
        rude = min(reliefs, key=regles.relief_de_marche.get)
        # L'arête nue, puis à l'allure du plus rude des deux bouts, dans les deux sens.
        nue = _longueur_arete(depart, a, b, lambda _carte, _cid: 1.0)
        assert G.longueur_de_marche(depart, a, b) == G.longueur_de_marche(depart, b, a) == pytest.approx(nue / regles.relief_de_marche[rude])
        if rude != plaine:
            assert nue < G.longueur_de_marche(depart, a, b) < _longueur_arete(depart, a, b)
        vus.add(rude)
    assert vus == set(regles.relief_de_marche), "un relief sans arête : échantillon incomplet"


def test_les_grands_voisins_de_la_savoie_peuvent_l_atteindre(depart, regles):
    """Dijon et Milan ont chacun une terre de la Savoie à la portée que l'IA se donne : le pays est exposé des deux côtés."""
    par_id = R.index_des_maisons(depart)
    des_siens = {cid for cid, cellule in depart.cells.items()
                 if G._bourg(cellule) is not None and "grande-12" in R.chaine(depart, par_id, G._bourg(cellule).maitre)}
    assert _capitale(depart, "grande-12") in des_siens and len(des_siens) > 1
    for voisin in ("grande-27", "grande-10"):
        a_portee = des_siens & set(G.jours_de_marche(depart, _capitale(depart, voisin), regles))
        assert a_portee, f"{par_id[voisin].nom} n'atteint aucune terre de la Savoie"


def test_depuis_biskra_une_place_d_un_autre_maitre_reste_a_portee_de_marche(depart, regles):
    from sim.puissances import charger_table, puissances_depuis_monde
    places = _places_depuis_biskra(depart, regles)
    assert places, "aucune place d'un autre maître à portée de marche de Biskra"
    cid = min(places, key=lambda c: (places[c], c))
    biskra = _capitale(depart, ZAB)
    assert cid != biskra and G.chemin(depart, biskra, cid) is not None
    # La plus proche est une voisine terrestre de Biskra, et aucune place d'un pays de la table n'est plus
    # proche qu'elle : le voisinage du Zab se joue d'abord avec les terres du désert qui l'entourent.
    voisines = {e["b"] if e["a"] == biskra else e["a"] for e in depart.adjacency
                if e["kind"] == "land-land" and biskra in (e["a"], e["b"])}
    assert cid in voisines, f"la place la plus proche, {cid}, n'est pas une voisine de Biskra"
    vue = puissances_depuis_monde(depart)
    d_un_pays = {c: jours for c, jours in places.items() if vue[c] is not None}
    assert d_un_pays, "aucune place d'un pays de la table à portée de marche de Biskra"
    pays_le_plus_proche = min(d_un_pays, key=lambda c: (d_un_pays[c], c))
    assert places[cid] <= d_un_pays[pays_le_plus_proche]
    par_id = {m.id: m for m in depart.maisons}
    maitre = G._bourg(depart.cells[cid]).maitre
    noms = {p.id: p.nom for p in charger_table().puissances}
    print(f"place={cid}, jours_de_marche={places[cid]}, maitre={maitre}, suzerain={par_id[maitre].suzerain}, "
          f"pays={noms.get(vue[cid])}, a_portee_de_l_ia={places[cid] <= regles.ia_jours_de_marche_max} ; "
          f"place d'un pays la plus proche={pays_le_plus_proche}, {noms[vue[pays_le_plus_proche]]}, "
          f"{d_un_pays[pays_le_plus_proche]} jours")
    # Contre-épreuve : les voisines de Biskra passées à son suzerain, la place la plus proche n'est plus une
    # voisine.
    voisinage = copy.deepcopy(depart)
    for voisine in voisines:
        G._bourg(voisinage.cells[voisine]).maitre = G.racine(par_id, ZAB)
    restantes = _places_depuis_biskra(voisinage, regles)
    assert min(restantes, key=lambda c: (restantes[c], c)) not in voisines
    # Contre-épreuve : chaque bourg qu'on atteint passé à la racine du Zab, il n'y a plus de place à prendre.
    monde = copy.deepcopy(depart)
    racine = G.racine(par_id, ZAB)
    for voisine in places:
        G._bourg(monde.cells[voisine]).maitre = racine
    assert _places_depuis_biskra(monde, regles) == {}


# --- La conservation ------------------------------------------------------------

def _verifier_conservation(monde, avant):
    assert _comptes(monde) == avant


def test_la_levee_puis_le_renvoi_conservent_habitants_et_kilos(depart, monkeypatch):
    monde = _avec_caserne(depart)
    cid = _capitale(monde)
    avant, document_avant = _comptes(monde), monde.to_dict()
    lieux_avant = [l.population for l in monde.cells[cid].lieux]
    recevoir_intention(monde, _levee(cid, vivres=500.0))
    assert grain_libre(monde, BAR) == 20000.0 - 500.0
    # Le grenier ne paie pas deux fois : la seconde levée voit les vivres déjà engagés.
    with pytest.raises(IntentionRefusee, match="19 500 kg disponibles"):
        recevoir_intention(monde, _levee(cid, {2: 1}, vivres=19500.5))
    _appliquer(monde)
    armee = monde.armees[0]
    assert armee.effectifs == ((cid, 0, 10), (cid, 1, 5)) and armee.hommes == 15 and armee.vivres_kg == 500.0
    assert [l.population for l in monde.cells[cid].lieux] == [lieux_avant[0] - 10, lieux_avant[1] - 5,
                                                              *lieux_avant[2:]]
    assert monde.greniers[BAR][NOURRITURE] == 20000.0 - 500.0
    _verifier_conservation(monde, avant)
    document = monde.to_dict()
    assert document["armees"] == [armee.en_document()] and document["armees_levees"] == 1
    recevoir_intention(monde, {"type": "renvoyer_armee", "maison": BAR, "armee": 0})
    _appliquer(monde)
    # Tout revient au départ ; seul reste le compte des armées levées, qui numérote la suivante.
    document = monde.to_dict()
    assert monde.armees == [] and document.pop("armees_levees") == 1 and document == document_avant
    _verifier_conservation(monde, avant)
    # Contre-épreuve : une levée qui ne retire personne des foyers crée des hommes, et se voit.
    monkeypatch.setattr(G, "_changer_paysans", lambda cellule, ecart: None)
    faux = _avec_caserne(depart)
    monkeypatch.setattr(G, "lever", _lever_sans_retirer(G.lever))
    recevoir_intention(faux, _levee(cid))
    _appliquer(faux)
    assert faux.armees
    with pytest.raises(AssertionError):
        _verifier_conservation(faux, avant)


def _lever_sans_retirer(lever):
    """La levée qui forme l'armée sans toucher aux foyers : les lieux gardent leurs habitants."""
    def faux(monde, maison, lieux, vivres_kg):
        habitants = {(cid, rang): monde.cells[cid].lieux[rang].population for cid, rang, _h in lieux}
        armee = lever(monde, maison, lieux, vivres_kg)
        for (cid, rang), population in habitants.items():
            monde.cells[cid].lieux[rang].population = population
        return armee
    return faux


def test_sans_armee_le_monde_ne_porte_que_les_guerres_et_les_treves_de_1400(depart):
    monde = copy.deepcopy(depart)
    document = monde.to_dict()
    assert not {"armees", "armees_levees", "prises", "morts_des_armees"} & set(document)
    assert document["guerres"] == [g.en_document() for g in depart.guerres] != []
    assert document["treves"] == [t.en_document() for t in depart.treves] != []
    engine.tick(monde, random.Random(0), 0)
    apres = monde.to_dict()
    assert not {"armees", "armees_levees", "prises", "morts_des_armees"} & set(apres)
    assert (apres["guerres"], apres["treves"]) == (document["guerres"], document["treves"])


# --- Le maillon : la marche, le siège, la chute ------------------------------------

JOURS_DE_CAMPAGNE = 100  # la place sans réserve tombe vers le quarantième jour : l'horizon garde de la marge
JOURS_DE_RESERVE = 10  # ce qui reste au bourg de la place quand l'armée part : dix jours de ration
JOUR_DU_SECOURS = 15  # l'armée arrive devant la place vers le dixième jour : la maison visée la secourt après
VIVRES_DE_CAMPAGNE_KG = 150000.0  # avec la récolte de la place, l'armée tient jusqu'à la chute ; sans elle, non
SECOURS_KG = 5000.0


def _place_sans_reserve(monde, cid, jours=JOURS_DE_RESERVE):
    """Le bourg de la place ne garde que `jours` jours de ration ; sa cellule perd la même nourriture."""
    bourg, cellule = monde.cells[cid].lieux[0], monde.cells[cid]
    garde = bourg.population * c.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK * jours
    ecart = bourg.stocks[NOURRITURE] - garde
    assert ecart > 0, "la place a déjà moins que sa réserve : échantillon vide"
    bourg.stocks[NOURRITURE] = garde
    cellule.stocks[NOURRITURE] -= ecart


def _recu_du_jour(monde, cid, tick):
    jour = monde.flux.jours.get(tick)
    return 0.0 if jour is None else math.fsum(kg for (_a, b), kg in jour.commerce.items() if b == cid)


def _campagne(depart, assieger=True, ravitailler=False, renvoyer=True, jours=JOURS_DE_CAMPAGNE, disette=True):
    """Milan lève deux mille hommes, déclare la guerre au maître de la voisine qu'il peut viser, y marche
    et l'assiège.

    La place n'a que dix jours de ration ; sous la `disette`, le bourg de la place perd aussi sa récolte
    toute la campagne (sim/tests/disette.py) : la faim y gagne et des soldats meurent sous les armes. Au jour
    du secours, la maison visée ouvre son grenier pour ses lieux. Chaque jour, on relève l'identité des
    habitants : les lieux, les soldats, leurs morts, les morts et les naissances ordinaires (mesurés autour
    des maillons du moteur), qui doit rendre les habitants d'avant. `ravitailler` : chaque jour, la place reçoit
    exactement ce que ses habitants mangent. `renvoyer` : la place prise, l'armée rentre.
    """
    monde = _avec_caserne(depart, MILAN, grain=400000.0)
    cid = _capitale(monde, MILAN)
    voisine, cible = _cible_permise(monde, MILAN)
    _place_sans_reserve(monde, voisine)
    monde.greniers[cible][NOURRITURE] = 4 * SECOURS_KG
    ordinaires = {"morts": 0, "naissances": 0}
    mortalite, natalite = engine._apply_mortality, engine._apply_natalite

    def compter(original, cle, signe):
        def mesure(cellule, *args):
            avant = cellule.population
            original(cellule, *args)
            ordinaires[cle] += signe * (cellule.population - avant)
        return mesure

    def total(m):
        lieux = sum(l.population for cel in m.cells.values() for l in cel.lieux)
        assert lieux == sum(cel.population for cel in m.cells.values())
        return (lieux + sum(a.hommes for a in m.armees) + m.morts_des_armees
                + ordinaires["morts"] - ordinaires["naissances"])

    releve = {"identites": [], "recus": [], "secourus": [], "assiegee": [], "prise": None, "renvoi": None, "voisine": voisine,
              "comptes": [], "arrives": [], "cible": cible, "rangs_de_la_cible": [l.rang for l in monde.cells[voisine].lieux if l.maitre == cible]}
    avant = total(monde)
    rng = random.Random(0)
    with pytest.MonkeyPatch.context() as patch:
        if disette:
            perdre_la_recolte(patch, (voisine,))
        patch.setattr(engine, "_apply_mortality", compter(mortalite, "morts", -1))
        patch.setattr(engine, "_apply_natalite", compter(natalite, "naissances", 1))
        livrer, livres = engine.prelevement._livrer_secours, {}

        def relever_les_secours(m, charges):
            livres[m.ticks_ecoules] = charges.get((voisine, 0), 0.0)
            return livrer(m, charges)

        patch.setattr(engine.prelevement, "_livrer_secours", relever_les_secours)
        recevoir_intention(monde, _levee(cid, {r: 500 for r in range(4)}, maison=MILAN, vivres=VIVRES_DE_CAMPAGNE_KG))
        for numero in range(jours):
            if numero == 1:
                recevoir_intention(monde, {"type": "declarer_guerre", "maison": MILAN, "cible": cible})
                recevoir_intention(monde, {"type": "marcher", "maison": MILAN, "armee": 0, "cell": voisine, "rang": 0})
            armee = monde.armees[0] if monde.armees else None
            if (assieger and armee is not None and armee.destination is None and armee.siege is None
                    and armee.cell_id == voisine and releve["prise"] is None):
                recevoir_intention(monde, {"type": "assieger", "maison": MILAN, "armee": 0})
            if renvoyer and releve["prise"] is not None and monde.armees and releve["renvoi"] is None:
                recevoir_intention(monde, {"type": "renvoyer_armee", "maison": MILAN, "armee": 0})
                releve["renvoi"] = numero
            if numero == JOUR_DU_SECOURS:
                recevoir_intention(monde, {"type": "ouvrir_grenier", "maison": cible, "kg": SECOURS_KG})
            if ravitailler:
                bourg, cellule = monde.cells[voisine].lieux[0], monde.cells[voisine]
                ration = bourg.population * c.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
                bourg.stocks[NOURRITURE] += ration
                cellule.stocks[NOURRITURE] += ration
            engine.tick(monde, rng, numero)
            releve["identites"].append(total(monde) == avant)
            releve["recus"].append(_recu_du_jour(monde, voisine, numero))
            releve["secourus"].append(livres.get(numero, 0.0))
            releve["assiegee"].append(voisine in G.places_assiegees(monde))
            # Le compte du siège du jour, le bourg et les arrivées de ce jour-là.
            if voisine in monde.sieges:
                bourg, jour = monde.cells[voisine].lieux[0], monde.flux.jours.get(numero)
                releve["comptes"].append((numero, monde.sieges[voisine], bourg.population, bourg.duree_faim_ticks,
                                          bourg.dette_alimentaire_kg))
                releve["arrives"].append({} if jour is None else dict(jour.arrives))
            if monde.prises and releve["prise"] is None:
                releve["prise"] = numero
            if releve["renvoi"] is not None and numero > releve["renvoi"]:
                break
    releve["monde"] = monde
    return releve


@pytest.fixture(scope="module")
def campagne(depart):
    return _campagne(depart)


def _controler_les_morts_sous_les_armes(monde):
    assert monde.morts_des_armees > 0, "aucun mort sous les armes : la conservation n'éprouve pas les morts"


def test_les_habitants_se_conservent_de_la_levee_au_renvoi(campagne, depart, monkeypatch):
    monde = campagne["monde"]
    assert campagne["prise"] is not None and campagne["renvoi"] is not None and monde.armees == []
    assert campagne["identites"] and all(campagne["identites"])
    _controler_les_morts_sous_les_armes(monde)
    # Contre-épreuve : sans la disette, la même campagne ne perd aucun soldat, et le même contrôle rougit.
    nourrie = _campagne(depart, disette=False)
    assert nourrie["prise"] is not None and nourrie["renvoi"] is not None
    with pytest.raises(AssertionError, match="aucun mort sous les armes"):
        _controler_les_morts_sous_les_armes(nourrie["monde"])
    # Contre-épreuve : une levée qui ne retire personne des foyers crée des hommes, et se voit dès le premier jour.
    monkeypatch.setattr(G, "lever", _lever_sans_retirer(G.lever))
    monkeypatch.setattr(G, "_changer_paysans", lambda cellule, ecart: None)
    faux = _campagne(depart, assieger=False, jours=3)
    assert faux["identites"] and not any(faux["identites"])


def test_la_place_assiegee_ne_recoit_rien_et_tombe(campagne, depart):
    monde, voisine, cible = campagne["monde"], campagne["voisine"], campagne["cible"]
    jours = [n for n, assiegee in enumerate(campagne["assiegee"]) if assiegee]
    assert jours, "aucun jour de siège : échantillon vide"
    assert JOUR_DU_SECOURS in jours, "le secours ne part pas pendant le siège : échantillon vide"
    assert all(campagne["recus"][n] == 0.0 and campagne["secourus"][n] == 0.0 for n in jours)
    # Le témoin : la même place, la même armée qui ne l'assiège pas, reçoit le secours de sa maison.
    temoin = _campagne(depart, assieger=False, jours=jours[-1] + 1)
    assert temoin["prise"] is None and any(temoin["secourus"][n] > 0 for n in jours)
    # Le siège tenu, la place ne reçoit ni n'envoie rien par ses frontières ni par la mer.
    ravitaillee = _campagne(depart, ravitailler=True, renvoyer=False, jours=jours[0] + 2)
    assiegee = ravitaillee["monde"]
    assert voisine in G.places_assiegees(assiegee)
    capacites = engine._initialiser_capacite_aretes(assiegee)
    ouvertes = dict(capacites)
    engine._fermer_les_places(assiegee, capacites, None)
    touchees = [cle for cle in engine._aretes_par_cellule(assiegee)[voisine] if cle in capacites]
    assert touchees and all(capacites[cle] == 0.0 for cle in touchees) and any(ouvertes[cle] > 0 for cle in touchees)
    assert all(capacites[cle] == ouvertes[cle] for cle in capacites if cle not in touchees)
    # Elle est tombée : ses lieux tenus par la maison visée sont à Milan, la prise est notée.
    prise = monde.prises[0]
    assert (prise["cell_id"], prise["de"], prise["a"], prise["rangs"]) == (voisine, cible, MILAN,
                                                                           campagne["rangs_de_la_cible"])
    assert all(monde.cells[voisine].lieux[r].maitre == MILAN for r in prise["rangs"])
    assert all(monde.routes_des_lieux[voisine, r].maitre == MILAN for r in prise["rangs"])
    # Le prélèvement de ces lieux part désormais vers le grenier de Milan.
    indices = monde.routes_des_lieux.par_cellule[voisine][0]
    assert {indices[r] for r in prise["rangs"]} == {monde.routes_des_lieux.noms.index(MILAN)}


def test_la_place_ravitaillee_ne_tombe_pas(campagne, depart):
    ravitaillee = _campagne(depart, ravitailler=True, renvoyer=False)
    assert any(ravitaillee["assiegee"]) and ravitaillee["prise"] is None
    assert len(ravitaillee["assiegee"]) > campagne["prise"] + _regles_du_depot().jours_de_faim_avant_la_chute
    assert ravitaillee["monde"].cells[campagne["voisine"]].lieux[0].maitre == campagne["cible"]


def _regles_du_depot():
    return G.charger_regles()


# --- Le siège : la dette bornée, la fuite, le compte ------------------------------------

def _compte_tient(siege, population):
    """L'identité d'un siège : ses habitants d'avant, les naissances, moins les morts, les levés et les fuyards."""
    return siege.habitants + siege.naissances - siege.morts - siege.leves - siege.fuyards == population


def _voisines_terrestres_de(monde, cid):
    return {e["b"] if e["a"] == cid else e["a"] for e in monde.adjacency
            if e["kind"] == "land-land" and cid in (e["a"], e["b"])}


def test_le_bourg_assiege_se_rationne_laisse_fuir_et_reste_peuple(campagne, regles):
    monde, voisine, comptes = campagne["monde"], campagne["voisine"], campagne["comptes"]
    assert comptes, "aucun jour de compte : échantillon vide"
    assert all(_compte_tient(siege, population) for _n, siege, population, _f, _d in comptes)
    # Chaque jour de faim, la part des données fuit, la fraction au compte ; la dette du bourg ne passe ni son
    # plafond ni celle de la veille.
    ration = c.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    jours_de_fuite = 0
    for (_n, veille, avant, _f, dette_avant), (_m, siege, population, faim, dette) in zip(comptes, comptes[1:]):
        assert dette <= max(regles.dette_maximale_rations * ration * avant, dette_avant) * (1 + 1e-9)
        partis = siege.fuyards - veille.fuyards
        assert faim > 0 and partis == int((population + partis) * regles.fuite_par_jour_de_faim + veille.reste_fuite)
        jours_de_fuite += 1
    assert jours_de_fuite > 0
    # À la chute, le compte est dans la prise et le bourg reste peuplé.
    siege = monde.prises[0]["siege"]
    assert (siege["cell_id"], siege["assiegeant"], siege["defenseur"]) == (voisine, MILAN, campagne["cible"])
    assert siege["habitants"] + siege["naissances"] - siege["morts"] - siege["leves"] - siege["fuyards"] == (
        siege["restent"])
    assert siege["restent"] > siege["habitants"] / 2
    assert 0 < siege["morts"] < siege["habitants"] / 5
    assert siege["fuyards"] == sum(n for _c, _r, n in siege["refuges"]) > int(
        siege["habitants"] * regles.fuite_a_l_arrivee) > 0
    # Chaque refuge est un lieu ouvert, et ses arrivées pendant le siège couvrent ses fuyards.
    recus = {}
    for jour in campagne["arrives"]:
        for cle, personnes in jour.items():
            recus[cle] = recus.get(cle, 0) + personnes
    assert (voisine, 0) not in recus, "des habitants sont arrivés au bourg assiégé"
    voisines = _voisines_terrestres_de(monde, voisine)
    for cid, rang, personnes in siege["refuges"]:
        assert (cid == voisine and rang > 0) or (cid in voisines and rang == 0)
        assert 0 < personnes <= recus.get((cid, rang), 0)
    assert {cid == voisine for cid, _r, _n in siege["refuges"]} == {True, False}
    # Tombée, la place n'a plus de compte.
    assert monde.sieges == {} and "sieges" not in monde.to_dict()


def test_sans_dette_bornee_le_bourg_assiege_se_vide(depart, regles, monkeypatch):
    monkeypatch.setattr(G, "charger_regles", lambda chemin=None: replace(regles, dette_maximale_rations=1e9))
    siege = _campagne(depart)["monde"].prises[0]["siege"]
    assert siege["restent"] < siege["habitants"] / 2


@pytest.fixture(scope="module")
def assiegee(depart):
    """La campagne arrêtée devant la place, quelques jours après la pose du siège."""
    releve = _campagne(depart, jours=13)
    assert releve["prise"] is None and releve["comptes"]
    return releve


@pytest.mark.parametrize("geste", ["marcher", "renvoyer_armee"])
def test_le_siege_leve_sans_chute_efface_le_compte(assiegee, geste):
    from sim.snapshot_export import build_snapshot_document
    monde, voisine = copy.deepcopy(assiegee["monde"]), assiegee["voisine"]
    siege = monde.sieges[voisine]
    (servi,) = G.document_de_la_guerre(monde)["sieges"]
    assert set(servi) == {"cell_id", "assiegeant", "defenseur", "debut", "habitants", "morts", "naissances", "leves",
                          "fuyards", "refuges", "reste_fuite", "restent", "travaux"}
    assert servi["restent"] == monde.cells[voisine].lieux[0].population and servi["travaux"]["echelles"] > 0
    assert monde.to_dict()["sieges"] == [siege.en_document()] == [{k: v for k, v in servi.items() if k != "restent"}]
    assert build_snapshot_document(monde, 0, monde.ticks_ecoules)["sieges"] == [servi]
    # Le témoin : sans geste, le compte court toujours le lendemain.
    temoin = copy.deepcopy(monde)
    engine.tick(temoin, random.Random(0), temoin.ticks_ecoules)
    assert temoin.sieges[voisine].debut == siege.debut
    ordre = {"type": geste, "maison": MILAN, "armee": 0}
    if geste == "marcher":
        ordre |= {"cell": _capitale(monde, MILAN), "rang": 0}
    recevoir_intention(monde, ordre)
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    assert monde.sieges == {} and monde.prises == [] and "sieges" not in monde.to_dict()
    assert G.document_de_la_guerre(monde)["sieges"] == []
    assert "sieges" not in build_snapshot_document(monde, 0, monde.ticks_ecoules)


def _capitale_de_bar_assiegee(depart):
    """Une armée lorraine posée au bourg de la capitale de Bar, qui l'assiège ; Bar lève le même jour."""
    monde = _avec_caserne(depart)
    cid = _capitale(monde)
    monde.guerres = [*monde.guerres, G.Guerre(len(monde.guerres), LORRAINE, BAR, 0)]
    monde.armees = [G.Armee(0, LORRAINE, cid, 0, ((_capitale(monde, LORRAINE), 0, 100),), 10000.0, 0)]
    monde.armees_levees = 1
    habitants = monde.cells[cid].lieux[0].population
    recevoir_intention(monde, {"type": "assieger", "maison": LORRAINE, "armee": 0})
    recevoir_intention(monde, _levee(cid))
    _appliquer(monde)
    return monde, cid, habitants


def test_une_levee_dans_la_capitale_assiegee_entre_au_compte(depart, regles, monkeypatch):
    monde, cid, habitants = _capitale_de_bar_assiegee(depart)
    siege = monde.sieges[cid]
    assert (siege.habitants, siege.leves, siege.debut) == (habitants, 10, monde.ticks_ecoules)
    assert siege.fuyards == int(habitants * regles.fuite_a_l_arrivee) > 0
    assert _compte_tient(siege, monde.cells[cid].lieux[0].population)
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    siege = monde.sieges[cid]
    assert siege.morts > 0 and siege.naissances > 0
    assert _compte_tient(siege, monde.cells[cid].lieux[0].population)
    # Renvoyés pendant le siège, les hommes rentrent au bourg et sortent des levés.
    recevoir_intention(monde, {"type": "renvoyer_armee", "maison": BAR, "armee": 1})
    _appliquer(monde)
    siege = monde.sieges[cid]
    assert siege.leves == 0 and _compte_tient(siege, monde.cells[cid].lieux[0].population)
    # Contre-épreuve : une levée qui n'entre pas au compte fausse l'identité.
    monkeypatch.setattr(G, "_compter_les_leves", lambda *a: None)
    faux, cid, _habitants = _capitale_de_bar_assiegee(depart)
    assert not _compte_tient(faux.sieges[cid], faux.cells[cid].lieux[0].population)


# --- Le siège fini, les réfugiés rentrent ------------------------------------------------

def _siege_avec_refuges(depart):
    """La capitale de Bar assiégée, ses fuyards au champ et chez ses voisines ; le compte et ses refuges."""
    monde, cid, _habitants = _capitale_de_bar_assiegee(depart)
    siege = monde.sieges[cid]
    assert {c == cid for c, _r, _n in siege.refuges} == {True, False}, "refuges dans la cellule et hors d'elle attendus"
    return monde, cid, siege


def _habitants_des_lieux(monde):
    return {(cid, l.rang): l.population for cid, cel in monde.cells.items() for l in cel.lieux}


def _grains(monde):
    return {(cid, l.rang): dict(l.stocks) for cid, cel in monde.cells.items() for l in cel.lieux}


def _lever_le_camp(monde):
    """L'assiégeant quitte la place et le compte se ferme, comme à la fin du maillon de la guerre."""
    G._remplacer(monde, replace(monde.armees[0], siege=None))
    G._clore_les_sieges_leves(monde)


def _controler_le_retour(monde, cid, siege, avant, retenus=()):
    """Depuis `avant` : neuf fuyards sur dix sont rentrés, refuge par refuge, au plus les habitants du lieu ; les
    cellules de `retenus` gardent les leurs. Habitants et métiers se conservent."""
    apres = _habitants_des_lieux(monde)
    rentres = 0
    for c_id, rang, personnes in siege.refuges:
        attendu = 0 if c_id in retenus else min(personnes * 9 // 10, avant[c_id, rang])
        assert apres[c_id, rang] == avant[c_id, rang] - attendu, (c_id, rang)
        rentres += attendu
    assert rentres > 0 and apres[cid, 0] == avant[cid, 0] + rentres
    assert sum(apres.values()) == sum(avant.values())
    for c_id in {cid, *(c_id for c_id, _r, _n in siege.refuges)}:
        cellule = monde.cells[c_id]
        assert cellule.population == sum(l.population for l in cellule.lieux), c_id
        assert sum(lire_habitants_par_metier(cellule).values()) == cellule.population, c_id


@pytest.mark.parametrize("fin", ["levee", "chute"])
def test_le_siege_fini_neuf_fuyards_sur_dix_rentrent(depart, regles, monkeypatch, fin):
    notes = []
    monkeypatch.setattr(G._flux, "noter_personnes", lambda monde, partis, arrives: notes.append((partis, arrives)))

    def finir(monde, cid, siege):
        if fin == "levee":
            _lever_le_camp(monde)
        else:
            servi = G._siege_servi(monde, siege)
            G.tomber(monde, monde.armees[0])
            # La prise garde le compte d'avant le retour.
            assert monde.prises[-1]["siege"] == servi
        assert monde.sieges == {}

    monde, cid, siege = _siege_avec_refuges(depart)
    avant, grains = _habitants_des_lieux(monde), _grains(monde)
    notes.clear()
    finir(monde, cid, siege)
    _controler_le_retour(monde, cid, siege, avant)
    assert _grains(monde) == grains
    (partis, arrives), = notes
    assert arrives == {(cid, 0): sum(partis.values())} and set(partis) <= {(c_id, r) for c_id, r, _n in siege.refuges}
    # Contre-épreuve : sans retour, chacun reste à son refuge.
    monkeypatch.setattr(G, "charger_regles", lambda chemin=None: replace(regles, retour_des_fuyards=0))
    monde, cid, siege = _siege_avec_refuges(depart)
    avant = _habitants_des_lieux(monde)
    finir(monde, cid, siege)
    with pytest.raises(AssertionError):
        _controler_le_retour(monde, cid, siege, avant)


def test_un_refuge_assiege_garde_les_siens(depart):
    monde, cid, siege = _siege_avec_refuges(depart)
    voisine = next(c_id for c_id, _r, n in siege.refuges if c_id != cid and n > 1)
    autre = copy.deepcopy(monde)
    monde.armees = [*monde.armees, G.Armee(5, LORRAINE, voisine, 0, (), 0.0, 0, siege=voisine)]
    avant = _habitants_des_lieux(monde)
    _lever_le_camp(monde)
    _controler_le_retour(monde, cid, siege, avant, retenus={voisine})
    # Contre-épreuve : la voisine ouverte rend les siens.
    avant = _habitants_des_lieux(autre)
    _lever_le_camp(autre)
    with pytest.raises(AssertionError):
        _controler_le_retour(autre, cid, siege, avant, retenus={voisine})


def test_un_siege_pose_le_jour_ou_un_autre_se_leve(depart):
    monde, cid, siege = _siege_avec_refuges(depart)
    voisine = next(c_id for c_id, _r, n in siege.refuges if c_id != cid and n > 1)
    # L'assiégeant de la capitale s'en va, un second pose le même jour son siège devant un de ses refuges.
    G._remplacer(monde, replace(monde.armees[0], siege=None))
    monde.armees = [*monde.armees, G.Armee(5, LORRAINE, voisine, 0, (), 0.0, 0)]
    au_refuge = monde.cells[voisine].lieux[0].population
    G.assieger(monde, 5)
    assert set(monde.sieges) == {voisine}
    nouveau = monde.sieges[voisine]
    # Le refuge assiégé n'a rien rendu avant que son compte s'ouvre, et ce compte tient.
    assert nouveau.habitants == au_refuge and _compte_tient(nouveau, monde.cells[voisine].lieux[0].population)


def test_un_refuge_vide_ne_descend_pas_sous_zero(depart):
    monde, cid, siege = _siege_avec_refuges(depart)
    rang, personnes = next((r, n) for c_id, r, n in siege.refuges if c_id == cid and n > 3)
    champ = monde.cells[cid].lieux[rang]
    monde.cells[cid].population -= champ.population - 3
    metiers = lire_habitants_par_metier(monde.cells[cid])
    ecrire_habitants_par_metier(monde.cells[cid], foyers.retirer(metiers, sum(metiers.values()) - monde.cells[cid].population))
    champ.population = 3
    avant = _habitants_des_lieux(monde)
    _lever_le_camp(monde)
    assert champ.population == 0 < personnes * 9 // 10 - 3
    _controler_le_retour(monde, cid, siege, avant)


def _poser_un_siege(monde, cid):
    monde.armees = [G.Armee(0, LORRAINE, cid, 0, (), 0.0, 0, siege=cid)]


def test_la_migration_de_famine_ne_part_pas_du_bourg_assiege_et_n_y_arrive_pas():
    from sim.tests.test_commerce import _cellule_bourg

    def migrer(assiegee=None):
        source = _cellule_bourg(1, [1000, 1000, 500], [0., 20., 0.], (0, 1))
        cible = _cellule_bourg(2, [10, 20], [100., 50.])
        monde = World({1: source, 2: cible}, [{"a": 1, "b": 2}])
        if assiegee is not None:
            _poser_un_siege(monde, assiegee)
        engine._apply_migration(monde, {1: 1.})
        return [l.population for l in source.lieux], [l.population for l in cible.lieux]

    # Sans siège : le bourg et le champ affamés partent ; la voisine les partage selon sa nourriture.
    assert migrer() == ([990, 990, 500], [23, 27])
    # La place assiégée garde son bourg ; son champ part.
    assert migrer(assiegee=1) == ([1000, 990, 500], [17, 23])
    # La voisine assiégée reçoit hors de son bourg.
    assert migrer(assiegee=2) == ([990, 990, 500], [10, 40])


@pytest.mark.parametrize("assiegee, pauvre", [(1, 0), (1, 1), (2, 0)])
def test_le_mieux_vivre_ne_part_pas_du_bourg_assiege_et_n_y_arrive_pas(assiegee, pauvre):
    from sim.departs import appliquer_departs
    from sim.tests.test_commerce import _POPULATION_DEPARTS, _cellule_bourg, _kilos_de_reserve

    def partir(siege):
        # Un lieu nombreux sans vivres, un autre bien garni, assez grand pour loger qui vient : dans la même cellule, ou
        # chez la voisine.
        populations, stocks = [_POPULATION_DEPARTS] * 2, [0., _kilos_de_reserve(61, _POPULATION_DEPARTS)]
        if pauvre:
            populations, stocks = populations[::-1], stocks[::-1]
        if assiegee == 1:
            # Le grain du bourg est aussi celui de son champ : il n'attire que s'il en a pour toute la
            # cellule, et seul un champ qui a faim ne compte pas dessus.
            faim = ()
            if pauvre:
                stocks, faim = [_kilos_de_reserve(61, sum(populations)), 0.], (1,)
            monde = World({1: _cellule_bourg(1, populations, stocks, faim)}, [])
        else:
            monde = World({n + 1: _cellule_bourg(n + 1, [p], [s]) for n, (p, s) in enumerate(zip(populations, stocks))},
                          [{"a": 1, "b": 2}])
        if siege:
            _poser_un_siege(monde, assiegee)
        return appliquer_departs(monde)

    # Sans siège, des foyers partent : vers le bourg ou depuis lui ; assiégé, il ne part ni ne reçoit.
    assert partir(False) > 0
    assert partir(True) == 0


def _lieu_aux_bras_justes(monde, juillet, regles):
    """Le premier lieu, par (cell_id, rang), d'une maison qui tient le bourg de sa capitale, dont les paysans
    suffisent à la moisson de juillet et ne suffisent plus une fois sa part levée."""
    from sim import foyers, lieux as L
    capitales = {m.id: m.cell_id for m in monde.maisons if m.cell_id is not None}
    for cid, cellule in sorted(monde.cells.items()):
        carte = monde.carte
        km2 = (cellule.area_km2 * engine._facteur_relief_pour_cellule(cellule, carte)
               * engine._facteur_eau_pour_cellule(cellule, carte) * engine._facteur_agricole(cellule, carte)
               * engine._facteur_saison_pour_cellule(cellule, carte, c.jour_de_tick(juillet)))
        besoin_par_km2 = foyers.besoin_bras(km2 / cellule.area_km2)
        surfaces = L.surfaces_des_lieux(cid, cellule.area_km2)
        for lieu in cellule.lieux[1:]:
            capitale = capitales.get(lieu.maitre)
            if capitale is None or monde.cells[capitale].lieux[0].maitre != lieu.maitre:
                continue
            besoin = surfaces[lieu.rang] * besoin_par_km2
            leves = G.levee_maximale(monde, cid, lieu.rang, regles)
            if leves > G.hommes_du_pays_maximum(monde, lieu.maitre, regles):
                continue
            if lieu.population >= besoin > lieu.population - leves:
                return cid, lieu.rang, lieu.maitre, leves
    return None


def test_un_lieu_leve_en_juillet_recolte_moins_que_son_temoin(depart, regles, monkeypatch):
    juillet = next(n for n in range(c.CALENDAR_DAYS_PER_YEAR) if c.date_de_tick(n)["jour_de_l_annee"] > 181)
    choisi = _lieu_aux_bras_justes(depart, juillet, regles)
    assert choisi is not None, "aucun lieu aux bras justes : échantillon vide"
    cid, rang, maison, hommes = choisi
    recoltes = {}
    prelever = engine.prelevement.prelever

    def relever(monde, recoltes_du_jour):
        recoltes[id(monde)] = recoltes_du_jour[cid][rang]
        return prelever(monde, recoltes_du_jour)

    monkeypatch.setattr(engine.prelevement, "prelever", relever)
    mondes = []
    for lever in (False, True):
        monde = _avec_caserne(depart, maison)
        monde.ticks_ecoules = juillet
        if lever:
            recevoir_intention(monde, {"type": "lever_armee", "maison": maison, "lieux": [[cid, rang, hommes]],
                                       "vivres_kg": 0})
        engine.tick(monde, random.Random(0), juillet)
        mondes.append(monde)
    temoin, leve = (recoltes[id(m)] for m in mondes)
    assert mondes[1].armees and mondes[1].armees[0].hommes == hommes
    print(f"lieu {(cid, rang)} de {maison} : {hommes} levés, récolte {leve:.1f} kg contre {temoin:.1f} au témoin")
    assert 0 < leve < temoin


# --- La photographie et le service portent la guerre ----------------------------------

def test_photographie_porte_les_armees_levees_et_se_tait_sans_guerre(depart):
    from sim.snapshot_export import build_snapshot_document, serialize_snapshot
    sans = build_snapshot_document(depart, 0, depart.ticks_ecoules)
    assert not {"armees", "prises"} & set(sans)
    # Les guerres et les trêves de 1400 y sont dès l'ouverture ; un monde sans elles en tait les clés.
    assert sans["guerres"] and sans["treves"]
    assert [g["raison"]["regle"] for g in sans["guerres"]] == ["guerre_de_1400"] * len(depart.guerres)
    paix = copy.deepcopy(depart)
    paix.guerres, paix.treves = [], []
    assert not {"guerres", "treves"} & set(build_snapshot_document(paix, 0, paix.ticks_ecoules))
    assert serialize_snapshot(sans) == serialize_snapshot(
        build_snapshot_document(copy.deepcopy(depart), 0, depart.ticks_ecoules))

    monde = _avec_caserne(depart)
    cid = _capitale(monde)
    recevoir_intention(monde, _levee(cid))
    engine._appliquer_intentions(monde)
    photographie = build_snapshot_document(monde, 0, monde.ticks_ecoules)
    assert photographie["armees"] == G.document_de_la_guerre(monde)["armees"]
    (armee,) = photographie["armees"]
    assert armee["effectifs"] == [[cid, 0, 10], [cid, 1, 5]] and armee["hommes"] == 15
    assert photographie["guerres"] == sans["guerres"] and "prises" not in photographie


def test_service_sert_les_guerres_et_refuse_les_gestes_d_une_autre_maison():
    import json
    from sim.tests.test_monde import _service_epreuve, requete_service

    def poster(port, corps):
        return requete_service(port, "/intention", "POST", json.dumps(corps).encode())

    with _service_epreuve() as (serveur, port):
        statut, document, _ = requete_service(port, "/guerres")
        de_1400 = [g.en_document() for g in serveur.world.guerres]
        # Servie, chaque guerre dit sa dernière avancée et le jour où elle s'épuiserait.
        epuisement = c.date_de_tick(P.charger_regles().epuisement_jours_sans_avancer)
        assert statut == 200 and de_1400 and document == {
            "tick": 0, "date": c.date_de_tick(0),
            "guerres": [g | {"derniere_avancee": 0, "s_epuise_le": epuisement} for g in de_1400],
            "treves": [t.en_document() for t in serveur.world.treves], "armees": [], "prises": [],
            "morts_des_armees": 0, "sieges": [], "propositions": [], "paix": [], "hommages": [], "batailles": []}

        cible = next(iter(R.rivaux(serveur.world, BAR)))
        declaration = {"type": "declarer_guerre", "maison": BAR, "cible": cible}
        statut, refus, _ = poster(port, declaration)
        assert statut == 400 and refus == {
            "acceptee": False, "erreur": "départ non appliqué : choisir une terre avant de faire la guerre"}
        assert serveur.world.intentions_en_attente == []

        assert poster(port, {"type": "choisir_depart", "seigneurie": 1})[0] == 200
        assert requete_service(port, "/tick?n=1", "POST")[0] == 200
        assert serveur.world.maison_du_joueur == BAR

        statut, refus, _ = poster(port, {"type": "declarer_guerre", "maison": cible, "cible": BAR})
        assert statut == 400 and refus == {
            "acceptee": False, "erreur": "maison interdite : seule la maison du joueur fait ses guerres"}
        assert serveur.world.intentions_en_attente == []
        assert [g.en_document() for g in serveur.world.guerres] == de_1400

        statut, recu, _ = poster(port, declaration)
        assert statut == 200 and recu["acceptee"] is True
        assert requete_service(port, "/tick?n=1", "POST")[0] == 200
        document = requete_service(port, "/guerres")[1]
        assert [(g["agresseur"], g["defenseur"]) for g in document["guerres"][len(de_1400):]] == [(BAR, cible)]
        assert document["guerres"][-1]["raison"]["regle"] == "terre_disputee"


# --- Ce que l'écran lit : les refus, le devis, les terres --------------------------------

# Les deux juges de l'écran (`TexteDuMonde.Interdit` et `SansUnite`, côté Unity), dans les mêmes termes :
# un mot de mise au point ou un identifiant de lieu, et un nombre sans unité ni place dans une date.
_MOT_INTERDIT = re.compile(r"(?<!\w)(?:cellule|rang|ticks?)(?!\w)", re.IGNORECASE)
_IDENTIFIANT_DE_LIEU = re.compile(r"(?<![^\W_])[0-9]+-[0-9]+(?![^\W_])")
_NOMBRE_ECRIT = re.compile(r"(?<![^\W_])(?:[0-9]{1,3}(?:[   ][0-9]{3})+(?![0-9])|[0-9]+)(?:,[0-9]+)?")
_ECRAN = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/TexteDuMonde.cs"
_MOIS = "|".join(mois for mois, _jours in c._MOIS)
_DATE_ECRITE = re.compile(rf"(?<![^\W_])(?:jour[  ]([0-9]+)[  ]de[  ]([0-9]+)|([0-9]+)(?:er)?[  ](?:{_MOIS})[  ]([0-9]+))", re.IGNORECASE)


def _unites_de_l_ecran() -> str:
    """Les unités que l'écran connaît, lues dans son code : une seule liste, la sienne."""
    [unites] = re.findall(r'Regex Unite = new Regex\(@"\\G\[[^]]*\]\?\(\?:(.+?)\)\(\?!', _ECRAN.read_text(encoding="utf-8-sig"))
    assert {"kg", "jours?", "florins?"} <= set(unites.split("|"))
    return unites


_UNITE = re.compile(rf"[  ]?(?:{_unites_de_l_ecran()})(?![^\W\d_])", re.IGNORECASE)


def _illisible(texte, *identifiants):
    """Ce que l'écran refuserait de montrer dans `texte`, ou None : le premier mot interdit, sinon le premier
    nombre sans unité."""
    trouves = [m for m in (_MOT_INTERDIT.search(texte), _IDENTIFIANT_DE_LIEU.search(texte)) if m]
    trouves += [m for i in identifiants if (m := re.search(rf"(?<!\w){re.escape(i)}(?!\w)", texte))]
    if trouves:
        return min(trouves, key=lambda m: m.start()).group()
    dates = {m.span(g) for m in _DATE_ECRITE.finditer(texte) for g in range(1, 5)}
    for n in _NOMBRE_ECRIT.finditer(texte):
        if (n.start(), n.end()) not in dates and not _UNITE.match(texte, n.end()):
            return n.group()
    return None


def _refus(monde, intention):
    """Le refus que le dépôt rend à l'intention, ou None s'il l'accepte ; le monde est rendu tel quel."""
    attente = list(monde.intentions_en_attente)
    try:
        recevoir_intention(monde, intention)
        return None
    except IntentionRefusee as refus:
        return str(refus)
    finally:
        monde.intentions_en_attente[:] = attente


def test_les_refus_de_guerre_se_lisent_au_joueur(depart):
    monde = _avec_caserne(depart, MOREE, grain=1000.0)
    cid = _capitale(monde, MOREE)
    voisine, cible = _cible_permise(monde)
    autre = next(l for l in monde.cells[cid].lieux if l.maitre != MOREE)
    sans_caserne = copy.deepcopy(depart)
    refus = [
        _refus(sans_caserne, _levee(cid, maison=MOREE)),
        _refus(monde, _levee(cid, maison=MOREE, vivres=1000.5)),
        _refus(monde, _levee(cid, {1: 10 ** 6}, maison=MOREE)),
        _refus(monde, {"type": "lever_armee", "maison": MOREE, "lieux": [[cid, autre.rang, 1]], "vivres_kg": 0}),
        _refus(monde, {"type": "lever_armee", "maison": MOREE, "lieux": [[cid, 99, 1]], "vivres_kg": 0}),
        _refus(monde, {"type": "marcher", "maison": MOREE, "armee": 0, "cell": voisine, "rang": 0}),
    ]
    recevoir_intention(monde, _levee(cid, maison=MOREE, vivres=0))
    _appliquer(monde)
    refus += [
        _refus(monde, {"type": "assieger", "maison": MOREE, "armee": 0}),
        _refus(monde, {"type": "renvoyer_armee", "maison": cible, "armee": 0}),
        _refus(monde, {"type": "marcher", "maison": MOREE, "armee": 0, "cell": cid, "rang": 0}),
    ]
    G._remplacer(monde, G.replace(monde.armees[0], cell_id=voisine, rang=0))
    refus.append(_refus(monde, {"type": "assieger", "maison": MOREE, "armee": 0}))
    recevoir_intention(monde, {"type": "declarer_guerre", "maison": MOREE, "cible": cible})
    refus.append(_refus(monde, {"type": "declarer_guerre", "maison": MOREE, "cible": cible}))
    assert all(refus) and len(set(refus)) == len(refus), refus
    # Les refus de la règle : le seigneur sans son suzerain, le suzerain, le vassal, le même suzerain, l'allié et
    # l'absence de raison.
    for maison, vise in ((cible, MOREE), (BAR, "grande-3"), ("grande-3", BAR), ("seigneurie-4", "seigneurie-5"),
                         ("grande-12", "grande-27"), (BAR, "grande-45")):
        refus.append(_refus(depart, {"type": "declarer_guerre", "maison": maison, "cible": vise}))
    # La trêve, qui nomme le jour où elle finit, et la borne du pays, avant puis après une levée.
    refus.append(_refus(depart, {"type": "declarer_guerre", "maison": "grande-3", "cible": "grande-1"}))
    assert refus[-1] == "une trêve vous lie à cette maison jusqu'au 28 septembre 1426"
    pays = _avec_caserne(depart, MOREE)
    tenus = G.hommes_du_pays_maximum(pays, MOREE, G.charger_regles())
    refus.append(_refus(pays, _levee(cid, {0: tenus + 1}, maison=MOREE, vivres=0)))
    recevoir_intention(pays, _levee(cid, {0: tenus - 1}, maison=MOREE, vivres=0))
    _appliquer(pays)
    refus.append(_refus(pays, _levee(cid, {1: 2}, maison=MOREE, vivres=0)))
    assert refus[-2].startswith("trop d'hommes : votre pays peut tenir ")
    assert refus[-1] == "trop d'hommes : votre pays peut encore lever 1 hommes, 2 hommes demandés"
    assert all(refus) and len(set(refus)) == len(refus), refus
    identifiants = (MOREE, BAR, VENISE, cible, autre.maitre, str(cid), str(voisine))
    assert [(r, _illisible(r, *identifiants)) for r in refus if _illisible(r, *identifiants)] == []
    # Contre-épreuve : les textes d'avant montraient la cellule, la maison ou un nombre nu ; le juge les voit.
    anciens = [f"la levée est fermée : aucune caserne achevée dans la capitale (cellule {cid})",
               f"trop d'hommes : ({cid}, 1) peut en donner 42, 43 demandés",
               "grenier insuffisant : 1000.5 kg de vivres demandés, 1000 kg disponibles",
               f"déjà en guerre avec {cible}", "armée inconnue : 7"]
    assert all(_illisible(a, *identifiants) for a in anciens)


def test_le_devis_dit_le_refus_du_depot(depart, regles):
    sans_caserne = copy.deepcopy(depart)
    cid = _capitale(sans_caserne, MOREE)
    voisine, cible = _cible_permise(sans_caserne)
    devis = G.devis_des_ordres(sans_caserne, MOREE)
    # Sans armée ni terre visée : la levée seule, fermée avec la raison du dépôt.
    assert devis["cible"] is None and devis["armees"] == []
    assert devis["levee"]["refus"] == _refus(sans_caserne, _levee(cid, maison=MOREE)) is not None

    monde = _avec_caserne(depart, MOREE)
    avant, attente = monde.to_dict(), list(monde.intentions_en_attente)
    devis = G.devis_des_ordres(monde, MOREE, voisine)
    assert monde.to_dict() == avant and monde.intentions_en_attente == attente, "le devis a écrit au monde"
    levee = devis["levee"]
    assert levee["refus"] is None and levee["grain_libre_kg"] == grain_libre(monde, MOREE) == 20000.0
    assert levee["ration_kg_par_homme_par_jour"] == regles.ration_kg_par_homme_par_jour
    assert [(l["cell_id"], l["rang"]) for l in levee["lieux"]] == [
        (cid, l.rang) for l in monde.cells[cid].lieux if l.maitre == MOREE] and levee["lieux"]
    # Le maximum servi de chaque lieu passe au dépôt, un homme de plus non.
    reste = G.hommes_du_pays_maximum(monde, MOREE, regles)
    assert levee["hommes_max_du_pays"] == reste > 0
    offerts = {}
    for lieu in levee["lieux"]:
        n = lieu["hommes_max"]
        assert n == min(levee["paysans"], G.levee_maximale(monde, cid, lieu["rang"], regles), reste)
        reste -= n
        if n:
            offerts[lieu["rang"]] = n
            assert _refus(monde, _levee(cid, {lieu["rang"]: n}, maison=MOREE, vivres=0)) is None
    # Tous les maximums servis passent ensemble au dépôt, un homme de plus dans un lieu non.
    assert offerts and _refus(monde, _levee(cid, offerts, maison=MOREE, vivres=0)) is None
    for lieu in levee["lieux"]:
        de_trop = offerts | {lieu["rang"]: offerts.get(lieu["rang"], 0) + 1}
        assert _refus(monde, _levee(cid, de_trop, maison=MOREE, vivres=0)) is not None
    # Une levée déposée compte dans le devis comme au dépôt.
    rang = levee["lieux"][0]["rang"]
    recevoir_intention(monde, _levee(cid, {rang: levee["lieux"][0]["hommes_max"]}, maison=MOREE, vivres=500.0))
    suivant = G.devis_des_ordres(monde, MOREE)["levee"]
    assert suivant["lieux"][0]["hommes_max"] == 0 and suivant["grain_libre_kg"] == 19500.0
    assert suivant["hommes_max_du_pays"] == levee["hommes_max_du_pays"] - levee["lieux"][0]["hommes_max"]
    # La déclaration vise le maître du bourg de la terre ; déposée, la seconde est refusée par les deux.
    raison = R.raison_de_guerre(monde, MOREE, cible).en_document()
    assert devis["cible"] == {"cell_id": voisine, "maitre": cible, "declaration": {"refus": None},
                              "defenseur": VENISE, "raison": raison}
    declaration = {"type": "declarer_guerre", "maison": MOREE, "cible": cible}
    assert _refus(monde, declaration) is None
    recevoir_intention(monde, declaration)
    deposee = G.devis_des_ordres(monde, MOREE, voisine)["cible"]
    assert deposee["declaration"]["refus"] == _refus(monde, declaration)
    assert (deposee["defenseur"], deposee["raison"]) == (VENISE, None)
    assert G.devis_des_ordres(monde, MOREE, cid)["cible"]["declaration"]["refus"] == _refus(
        monde, {"type": "declarer_guerre", "maison": MOREE, "cible": MOREE}) is not None
    _appliquer(monde)

    # Une armée : sa marche, son siège et son renvoi, chacun avec le refus du dépôt.
    (armee,) = G.devis_des_ordres(monde, MOREE, voisine)["armees"]
    gestes = {"assieger": {"type": "assieger", "maison": MOREE, "armee": armee["identifiant"]},
              "renvoyer": {"type": "renvoyer_armee", "maison": MOREE, "armee": armee["identifiant"]}}
    marcher = {"type": "marcher", "maison": MOREE, "armee": armee["identifiant"], "cell": voisine, "rang": 0}
    assert armee["marche"]["refus"] is None and _refus(monde, marcher) is None
    assert armee["marche"]["route"] == list(G.chemin(monde, cid, voisine)) == [voisine]
    assert armee["marche"]["km"] == G.longueur_de_marche(monde, cid, voisine) > 0
    assert armee["marche"]["jours"] == max(1, math.ceil(armee["marche"]["km"] / regles.vitesse_marche_km_par_jour))
    # La route visée passe par les places que l'armée suivra une fois l'ordre donné : son bourg d'abord si elle part d'un autre lieu.
    from sim.places import places_du_monde
    places = places_du_monde(monde)
    assert armee["marche"]["etapes"] == [places[voisine][0].en_document()]
    au_bourg = monde.armees[0]
    G._remplacer(monde, replace(au_bourg, rang=1))
    d_ailleurs = G.devis_des_ordres(monde, MOREE, voisine)["armees"][0]["marche"]
    assert d_ailleurs["refus"] is None
    assert d_ailleurs["etapes"] == [places[cid][0].en_document(), places[voisine][0].en_document()]
    G._remplacer(monde, au_bourg)
    for nom, geste in gestes.items():
        assert armee[nom]["refus"] == _refus(monde, geste), nom
    assert armee["assieger"]["refus"] is not None and armee["renvoyer"]["refus"] is None
    assert (armee["renvoyer"]["hommes"], armee["renvoyer"]["vivres_kg"]) == (monde.armees[0].hommes, 500.0)
    vers_soi = G.devis_des_ordres(monde, MOREE, cid)["armees"][0]["marche"]
    assert vers_soi["refus"] == _refus(monde, marcher | {"cell": cid}) is not None
    assert vers_soi["route"] == vers_soi["etapes"] == []
    # Un ordre donné se relit au devis tant qu'il attend, et n'en refuse aucun autre : le suivant le remplace.
    assert armee["ordre"] is None
    recevoir_intention(monde, marcher)
    (donnee,) = G.devis_des_ordres(monde, MOREE, voisine)["armees"]
    assert donnee["ordre"] == {"type": "marcher", "destination": [voisine, 0]}
    assert {cle: v for cle, v in donnee.items() if cle != "ordre"} == {cle: v for cle, v in armee.items() if cle != "ordre"}
    recevoir_intention(monde, gestes["renvoyer"])
    assert G.devis_des_ordres(monde, MOREE)["armees"][0]["ordre"] == {"type": "renvoyer_armee", "destination": None}
    recevoir_intention(monde, marcher)
    _appliquer(monde)
    (partie,) = G.devis_des_ordres(monde, MOREE)["armees"]
    assert partie["ordre"] is None and partie["destination"] == [voisine, 0]
    with pytest.raises(G.GuerreInvalide):
        G.devis_des_ordres(monde, "maison-inventee")


def test_le_devis_dit_le_prix_de_la_caserne_et_le_refus_de_son_depot(depart, regles):
    monde = copy.deepcopy(depart)
    cid = _capitale(monde)
    caserne = B.charger_types()[regles.batiment_de_levee]
    batiment = G.devis_des_ordres(monde, BAR)["levee"]["batiment"]
    # Son prix est celui du dépôt : ses journées au salaire du bourg ; sans grain, le refus du dépôt.
    cout = B.cout_kg(monde, caserne, cid)
    grenier = (monde.greniers.get(BAR) or {}).get(NOURRITURE, 0.0)
    # Ses pièces sont au trésor de Bar : seul le grain manque, et le devis le dit.
    florins = B.cout_pieces(monde, caserne, cid)
    assert 0 < florins < monde.monnaie.tresors[BAR]
    # Le grain qui manque : le coût moins le grenier.
    attendu = {"nature": "caserne", "nom": caserne.nom, "cell_id": cid, "journees": caserne.journees,
               "bras_par_jour": caserne.bras_par_jour, "cout_kg": cout, "manque_kg": cout - grenier,
               "florins": florins, "manque_florins": 0.0, "manque": B.LE_GRAIN}
    assert {k: v for k, v in batiment.items() if k != "refus"} == attendu and attendu["cout_kg"] > 0
    assert batiment["manque_kg"] > 0
    depot = {"type": "batir_dans_une_province", "maison": BAR, "cell": cid, "nature": "caserne"}
    assert batiment["refus"] == _refus(monde, depot) is not None and batiment["refus"].startswith("grenier insuffisant")
    # Le grain au grenier : le devis ne refuse plus, le dépôt passe, rien ne manque ; déposée, la seconde se refuse
    # des deux côtés et le manque compte la caserne déjà déposée.
    monde.greniers[BAR][NOURRITURE] = 20000.0
    batiment = G.devis_des_ordres(monde, BAR)["levee"]["batiment"]
    assert batiment["refus"] is None is _refus(monde, depot) and batiment["manque_kg"] == 0
    recevoir_intention(monde, depot)
    batiment = G.devis_des_ordres(monde, BAR)["levee"]["batiment"]
    assert batiment["refus"] == _refus(monde, depot) and "une seule caserne" in batiment["refus"]
    # Un grenier d'une caserne et demie : sans la caserne déposée, rien ne manquerait ; avec elle, une demi-caserne.
    monde.greniers[BAR][NOURRITURE] = 1.5 * cout
    manque = G.devis_des_ordres(monde, BAR)["levee"]["batiment"]["manque_kg"]
    assert manque == pytest.approx(cout / 2) and manque > 0
    # De même pour les pièces : la caserne déposée a déjà pris les siennes.
    monde.monnaie.tresors[BAR] = 1.5 * florins
    assert G.devis_des_ordres(monde, BAR)["levee"]["batiment"]["manque_florins"] == pytest.approx(florins / 2)


def test_le_pays_d_une_terre_change_a_la_chute_et_pas_sans_elle(campagne, depart):
    from types import SimpleNamespace
    from sim.carte_servie import terres_et_pays
    from sim.noms import noms_depuis_monde
    from sim.pays_servis import pays_des_terres, sources_des_pays
    noms = SimpleNamespace(noms=noms_depuis_monde(depart))
    sources = sources_des_pays(depart)
    par_id = {m.id: m for m in depart.maisons}

    def pays(monde):
        document = terres_et_pays(monde, noms, sources)
        assert [t["cell_id"] for t in document["terres"]] == sorted(monde.cells)
        fiches = {p["id"] for p in document["pays"]}
        assert {t["pays"] for t in document["terres"]} - {None} <= fiches
        assert {p["suzerain"] for p in document["pays"]} - {None} <= fiches
        return {t["cell_id"]: t["pays"] for t in document["terres"]}, document

    avant, document = pays(depart)
    # La maison d'une terre est la racine de la suzeraineté du maître du bourg ; son pays est celui de la vue des pays.
    attendus = pays_des_terres(depart, sources.vue, sources.maisons)
    for terre in document["terres"]:
        maitre = depart.cells[terre["cell_id"]].lieux[0].maitre
        assert terre["maitre"] == maitre and terre["maison"] == (None if maitre is None else G.racine(par_id, maitre))
        assert terre["pays"] == attendus[terre["cell_id"]]
    assert any(t["maitre"] != t["maison"] for t in document["terres"] if t["maitre"]), "aucun vassal : échantillon vide"
    # Une maison qui règne sur plusieurs puissances sert plusieurs pays : le pays n'est plus la maison.
    servis = {}
    for terre in document["terres"]:
        servis.setdefault(terre["maison"], set()).add(terre["pays"])
    assert any(len(p) > 1 for m, p in servis.items() if m is not None), "aucune maison à plusieurs pays : échantillon vide"
    assert all(p["nom"] for p in document["pays"])
    # Une place prise à une maison d'un autre pays passe au pays du preneur, et elle seule : prise par Bar,
    # terre de départ, elle entre dans le duché de Bar.
    monde = copy.deepcopy(depart)
    place = next(cid for cid, cel in sorted(monde.cells.items())
                 if cel.lieux[0].maitre is not None and G.racine(par_id, cel.lieux[0].maitre) != G.racine(par_id, BAR))
    armee = G.Armee(0, BAR, place, 0, ((_capitale(monde), 0, 10),), 0.0, 0, siege=place)
    monde.armees = [armee]
    assert pays(monde)[0] == avant, "une armée devant la place ne change aucun pays"
    G.tomber(monde, armee)
    apres, _ = pays(monde)
    assert {cid for cid in avant if avant[cid] != apres[cid]} == {place} and apres[place] == BAR
    # Une place prise dans le même pays par la maison qui y règne change de maître, pas de pays : sa couleur reste.
    roi = G.racine(par_id, BAR)
    monde = copy.deepcopy(depart)
    vassale = next(cid for cid, cel in sorted(monde.cells.items())
                   if cel.lieux[0].maitre not in (None, roi) and G.racine(par_id, cel.lieux[0].maitre) == roi
                   and avant[cid] != BAR)
    armee = G.Armee(0, roi, vassale, 0, ((_capitale(monde, roi), 0, 10),), 0.0, 0, siege=vassale)
    G.tomber(monde, armee)
    apres, _ = pays(monde)
    assert monde.cells[vassale].lieux[0].maitre == roi != depart.cells[vassale].lieux[0].maitre
    assert apres == avant
    # La campagne : prise par Milan à un autre seigneur, la voisine passe au pays de sa capitale et à sa maison.
    voisine, cible = campagne["voisine"], campagne["cible"]
    milanais = avant[_capitale(depart, MILAN)]
    assert G.racine(par_id, cible) != MILAN, "la voisine de Milan a changé de maître : échantillon à revoir"
    document = terres_et_pays(campagne["monde"], noms, sources)
    terre = next(t for t in document["terres"] if t["cell_id"] == voisine)
    assert (terre["maitre"], terre["maison"], terre["pays"]) == (MILAN, MILAN, milanais)
    assert avant[voisine] != milanais and depart.cells[voisine].lieux[0].maitre == cible


def test_le_service_sert_les_terres_les_armees_dessinees_et_le_devis():
    import json
    from sim.places import places_du_monde
    from sim.service import _serialiser
    from sim.tests.test_monde import _service_epreuve, requete_service

    with _service_epreuve() as (serveur, port):
        statut, terres, octets = requete_service(port, "/terres")
        assert statut == 200 and octets == _serialiser(terres)
        assert (terres["tick"], terres["date"]) == (0, serveur.world.date_simulation)
        assert {t["cell_id"]: t["maitre"] for t in terres["terres"]} == {
            cid: c.lieux[0].maitre for cid, c in serveur.world.cells.items()}
        # Les habitants de chaque pays servi : ceux de ses lieux, tous les lieux tenus comptés une fois.
        assert set(terres["habitants_des_pays"]) == {p["id"] for p in terres["pays"]}
        with serveur.verrou_tick:
            tenus = sum(l.population for c in serveur.world.cells.values() for l in c.lieux if l.maitre is not None)
        assert tenus > 0 and sum(terres["habitants_des_pays"].values()) == tenus
        assert requete_service(port, "/guerres/ordres")[0] == 400
        assert requete_service(port, "/guerres/ordres?maison=maison-inventee")[0] == 404
        assert requete_service(port, f"/guerres/ordres?maison={MOREE}&cell=sept")[0] == 400
        assert requete_service(port, f"/guerres/ordres?maison={MOREE}&cell=999999")[0] == 404

        assert requete_service(port, "/intention", "POST",
                               json.dumps({"type": "choisir_depart", "seigneurie": 3}).encode())[0] == 200
        assert requete_service(port, "/tick?n=1", "POST")[0] == 200
        with serveur.verrou_tick:
            prepare = _avec_caserne(serveur.world, MOREE)
            serveur.world.batiments_de_province = prepare.batiments_de_province
            serveur.world.greniers[MOREE][NOURRITURE] = 20000.0
        cid = _capitale(serveur.world, MOREE)
        with serveur.verrou_tick:
            voisine, cible = _cible_permise(serveur.world)
        statut, devis, _ = requete_service(port, f"/guerres/ordres?maison={MOREE}&cell={voisine}")
        with serveur.verrou_tick:
            attendu = json.loads(_serialiser(G.devis_des_ordres(serveur.world, MOREE, voisine)))
        assert statut == 200 and devis == attendu and devis["levee"]["refus"] is None
        for corps in (_levee(cid, maison=MOREE), {"type": "declarer_guerre", "maison": MOREE, "cible": cible}):
            assert requete_service(port, "/intention", "POST", json.dumps(corps).encode())[0] == 200
        assert requete_service(port, "/tick?n=1", "POST")[0] == 200
        marche = {"type": "marcher", "maison": MOREE, "armee": 0, "cell": voisine, "rang": 0}
        assert requete_service(port, "/intention", "POST", json.dumps(marche).encode())[0] == 200
        assert requete_service(port, "/tick?n=1", "POST")[0] == 200

        (armee,) = requete_service(port, "/guerres")[1]["armees"]
        places = places_du_monde(serveur.world)
        monde_armee = serveur.world.armees[0]
        depart = places[monde_armee.cell_id][monde_armee.rang].en_document()
        if monde_armee.destination is not None:
            assert armee["etapes"] == [places[c][0].en_document() for c in monde_armee.route] != []
            # En marche, elle est dessinée sur son tronçon, avancée de la part qu'elle en a faite.
            assert monde_armee.avance_km > 0, "l'armée n'a pas avancé : échantillon vide"
            part = monde_armee.avance_km / G._troncon_km(serveur.world, monde_armee)[0]
            assert 0 < part < 1 and armee["point"] == {
                cle: depart[cle] + (armee["etapes"][0][cle] - depart[cle]) * part for cle in depart}
        else:
            assert armee["point"] == depart
            assert armee["etapes"] == [] and (monde_armee.cell_id, monde_armee.rang) == (voisine, 0)
        # Le tick a avancé, les terres ne changent pas : seuls le tick, la date et les habitants des pays se récrivent.
        statut, apres, octets = requete_service(port, "/terres")
        assert octets == _serialiser(apres) and apres["tick"] == 3
        assert (apres["terres"], apres["pays"]) == (terres["terres"], terres["pays"])
        with serveur.verrou_tick:
            tenus = sum(l.population for c in serveur.world.cells.values() for l in c.lieux if l.maitre is not None)
        assert sum(apres["habitants_des_pays"].values()) == tenus
        # La photographie garde la guerre sans les places.
        assert "point" not in G.document_de_la_guerre(serveur.world)["armees"][0]


# --- La borne du pays ------------------------------------------------------------

def _borne_lue(monde, cle, regles):
    """Les hommes que le pays de `cle` peut tenir, relus lieu par lieu sans `guerre.hommes_du_pays_maximum` : ses gens, soldats
    compris, la levée comme elle y est changée, et de ceux d'un vassal ce qu'il en doit à chaque degré."""
    from sim import vassalite
    par_id, doivent = {m.id: m for m in monde.maisons}, vassalite.facteurs(monde, vassalite.HOMMES)
    levee = M.facteurs_du_monde(monde, (G.GRANDEUR_LEVEE,)).get(G.GRANDEUR_LEVEE, {})

    def part(maison):
        servie = 1
        while maison is not None and maison != cle:
            servie *= doivent.get(maison, 1)
            maison = par_id[maison].suzerain if maison in par_id else None
        return 0 if maison is None else servie

    gens = [*((cid, l.rang, l.population) for cid, cellule in monde.cells.items() for l in cellule.lieux),
            *(effectif for armee in monde.armees for effectif in armee.effectifs)]
    servent = math.fsum(n * levee.get((cid, rang), 1) * part(monde.cells[cid].lieux[rang].maitre) for cid, rang, n in gens)
    return min(regles.hommes_maximum, math.floor(regles.part_du_pays * servent))


def test_une_maison_ne_tient_pas_plus_d_hommes_que_son_pays_n_en_porte(depart, regles):
    monde = _avec_caserne(depart)
    cid = _capitale(monde)
    borne = G.hommes_du_pays_maximum(monde, BAR, regles)
    offerts = [G.levee_maximale(monde, cid, l.rang, regles) for l in monde.cells[cid].lieux if l.maitre == BAR]
    assert borne == _borne_lue(monde, BAR, regles) and 100 < borne < offerts[0] < sum(offerts)
    # Au plafond la levée passe, un homme de plus non, quel que soit le nombre de lieux.
    assert _refus(monde, _levee(cid, {0: borne}, vivres=0)) is None
    assert _refus(monde, _levee(cid, {0: borne, 1: 1}, vivres=0)) == (
        f"trop d'hommes : votre pays peut tenir {G.ecrire_nombre(borne)} hommes sous les armes, "
        f"{G.ecrire_nombre(borne + 1)} hommes demandés")
    # Une levée déposée, puis levée, compte : il reste cent hommes.
    recevoir_intention(monde, _levee(cid, {0: borne - 100}, vivres=0))
    reste = "trop d'hommes : votre pays peut encore lever 100 hommes, 101 hommes demandés"
    assert _refus(monde, _levee(cid, {1: 101}, vivres=0)) == reste
    assert _refus(monde, _levee(cid, {1: 100}, vivres=0)) is None
    # Une levée de Bar ne compte pour aucune autre maison.
    en_attente = [(cid, 0, borne - 100)]
    assert G.hommes_de_la_maison_sous_les_armes(monde, BAR, en_attente) == borne - 100
    assert G.hommes_de_la_maison_sous_les_armes(monde, PORTUGAL, en_attente) == 0
    _appliquer(monde)
    assert G.hommes_du_pays_maximum(monde, BAR, regles) == borne == _borne_lue(monde, BAR, regles)
    assert _refus(monde, _levee(cid, {1: 101}, vivres=0)) == reste
    # Le devis dit ce qui reste, et les maximums de ses lieux ne le dépassent pas ensemble.
    levee = G.devis_des_ordres(monde, BAR)["levee"]
    assert levee["hommes_max_du_pays"] == 100 == sum(l["hommes_max"] for l in levee["lieux"])
    assert [l["hommes_max"] for l in levee["lieux"]][0] == 100 and len(levee["lieux"]) > 1
    # Contre-épreuve : avec une part plus grande, la même levée passe et le devis s'élargit.
    large = replace(regles, part_du_pays=2 * regles.part_du_pays)
    assert G.verifier_levee(monde, BAR, ((cid, 1, 101),), 0, large, 0) is None
    assert G.devis_des_ordres(monde, BAR, regles=large)["levee"]["hommes_max_du_pays"] > 100
    # Le plafond vaut pour tous : la France, ses vassaux compris, s'y heurte.
    assert G.hommes_du_pays_maximum(depart, "grande-3", regles) == regles.hommes_maximum
    assert G.hommes_du_pays_maximum(depart, BAR, replace(regles, hommes_maximum=7)) == 7


# --- Quand l'IA prend les armes ----------------------------------------------------

def _maison_ia(monde, cle):
    from sim.capitales import cle_du_registre, toutes_les_maisons_de_l_ia
    return next(m for m in toutes_les_maisons_de_l_ia(monde) if cle_du_registre(m) == cle)


def _prete(depart, *cles, tick=0):
    """Le monde de départ au jour `tick`, chaque maison de `cles` avec sa caserne achevée et un grenier plein."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = tick
    journees = B.charger_types()["caserne"].journees
    casernes = []
    for numero, cle in enumerate(cles):
        casernes.append(B.BatimentDeProvince(numero, "caserne", _capitale(monde, cle), cle, journees, journees,
                                             False, 0, 0))
        monde.greniers[cle][NOURRITURE] = 1e7
    monde.batiments_de_province = casernes
    return monde


def _guerre_proposee(monde, cle, regles):
    from sim import ia
    return ia._propositions_de_guerre(monde, _maison_ia(monde, cle), cle, regles, R.index_des_maisons(monde))


def _types(propositions):
    return [p["intention"]["type"] for p in propositions]


def _jour_de_paix(cle, regles):
    return zlib.crc32(cle.encode("utf-8")) % (regles.ia_annees_de_paix * c.CALENDAR_DAYS_PER_YEAR)


def test_l_ia_sans_raison_ne_propose_ni_declaration_ni_levee(depart, regles):
    from sim import ia
    tard = regles.ia_annees_de_paix * c.CALENDAR_DAYS_PER_YEAR

    def la_guerre(monde):
        par_id = R.index_des_maisons(monde)
        return regles, par_id, D.Lecture(monde, par_id, regles_de_guerre=regles)

    for tick in (0, tard):
        monde = _prete(depart, BAR, tick=tick)
        assert G.raison_levee_fermee(monde, BAR, regles) is None and _guerre_proposee(monde, BAR, regles) == []
        # Sans place de guerre ni menace, pas de caserne non plus.
        monde.batiments_de_province = []
        types = {"caserne": B.charger_types()["caserne"]}
        assert ia._proposition_de_batiment(monde, _maison_ia(monde, BAR), BAR, types, la_guerre(monde)) is None
    # Une revendication contre le maître d'une voisine ne suffit pas : la Lorraine a plus d'hommes. Contre-épreuve :
    # la Lorraine dépeuplée, Bar déclare, lève et bâtirait.
    monde = _prete(depart, BAR)
    monde.revendications = (*monde.revendications, R.Revendication(BAR, LORRAINE, depart.revendications[0].raison))
    assert _guerre_proposee(monde, BAR, regles) == []
    lorraine = R.pays_du_registre(R.index_des_maisons(monde), LORRAINE)
    for lieu in (l for cellule in monde.cells.values() for l in cellule.lieux if l.maitre in lorraine):
        lieu.population //= 5
    assert _types(_guerre_proposee(monde, BAR, regles)) == ["declarer_guerre", "lever_armee"]
    monde.batiments_de_province = []
    caserne = ia._proposition_de_batiment(monde, _maison_ia(monde, BAR), BAR, types, la_guerre(monde))
    assert (caserne["raison"]["regle"], caserne["raison"]["cible"]) == ("caserne_pour_la_guerre", LORRAINE)


@pytest.mark.parametrize("traits", ((), ("lettre",), ("ambitieux",), ("vaillant",), ("craintif",),
                                    ("ambitieux", "vaillant"), ("craintif", "ambitieux")))
def test_le_caractere_de_qui_gouverne_allonge_ou_raccourcit_ses_annees_de_paix(depart, regles, traits):
    """La Poméranie, dont le prince n'a que les traits posés ici : chaque trait de la donnée multiplie ses années de
    paix, avant sa première guerre comme après la dernière ; un monde sans famille n'a pas de prince."""
    from sim import ia
    facteur = math.prod(regles.ia_annees_de_paix_du_caractere.get(trait, 1) for trait in traits)
    base = copy.deepcopy(depart)
    prince = F.gouvernant(base, POMERANIE)
    _changer(base, prince.id, traits=traits)
    assert F.gouvernant(base, POMERANIE).traits == traits
    par_id = R.index_des_maisons(base)

    def mure(tick, paix=(), famille=True):
        monde = copy.deepcopy(base)
        monde.ticks_ecoules, monde.paix = tick, list(paix)
        if not famille:
            monde.famille = None
        return ia._paix_assez_longue(monde, POMERANIE, regles, par_id)

    # Sans guerre finie : le jour dérivé de son identifiant, avancé ou reculé d'autant.
    jour = math.floor(_jour_de_paix(POMERANIE, regles) * facteur)
    assert (mure(jour - 1), mure(jour)) == (False, True)
    # Après une guerre : tant d'années, fois le caractère.
    finie = [{"tick": 0, "guerre": G.Guerre(90, POMERANIE, MILAN, 0).en_document()}]
    delai = math.ceil(regles.ia_annees_de_paix * c.CALENDAR_DAYS_PER_YEAR * facteur)
    assert (mure(delai - 1, finie), mure(delai, finie)) == (False, True)
    # Contre-épreuve : sans famille, les traits ne comptent pas.
    entier = regles.ia_annees_de_paix * c.CALENDAR_DAYS_PER_YEAR
    assert (mure(entier - 1, finie, famille=False), mure(entier, finie, famille=False)) == (False, True)


def test_l_ia_en_guerre_leve_sans_declarer_pour_la_raison_de_sa_campagne(depart, regles):
    monde = _prete(depart, PORTUGAL)
    (levee,) = _guerre_proposee(monde, PORTUGAL, regles)
    assert levee["intention"]["type"] == "lever_armee" and levee["raison"] == _lire_guerre(monde, PORTUGAL, regles)
    assert levee["raison"]["regle"] == "campagne_contre_l_ennemi"
    assert G.en_guerre(monde, PORTUGAL, levee["raison"]["maitre_de_la_place"])
    assert levee["raison"]["hommes"] <= _borne_lue(monde, PORTUGAL, regles)
    # Des soldats à gages, mieux payés et mieux menés : elle en lève moins, et chacun vaut plus.
    a_gages = _prete(depart, PORTUGAL)
    a_gages.lois.donnees = {PORTUGAL: {"compagnies": 0}}
    (autre,) = _guerre_proposee(a_gages, PORTUGAL, regles)
    assert autre["raison"] == _lire_guerre(a_gages, PORTUGAL, regles) and autre["raison"]["hommes"] < levee["raison"]["hommes"]
    vaut, valait = _force_lue(a_gages, PORTUGAL, 1000), _force_lue(monde, PORTUGAL, 1000)
    assert vaut == pytest.approx(rencontres.force_d_une_levee(a_gages, PORTUGAL, 1000, BA.charger_regles())) and vaut > valait
    recevoir_intention(monde, levee["intention"])
    # Contre-épreuve : sans la guerre de 1400, sa paix n'est pas mûre et elle se tait.
    paix = _prete(depart, PORTUGAL)
    paix.guerres = []
    assert _jour_de_paix(PORTUGAL, regles) > 0 and _guerre_proposee(paix, PORTUGAL, regles) == []


def test_l_ia_ne_prend_jamais_les_armes_contre_son_suzerain_quelle_que_soit_sa_raison(depart, regles):
    from sim.capitales import cle_du_registre, toutes_les_maisons_de_l_ia
    par_id = R.index_des_maisons(depart)
    cles = [cle_du_registre(m) for m in toutes_les_maisons_de_l_ia(depart) if m.cell_id in depart.cells]
    cles = [cle for cle in cles if depart.cells[par_id[cle].cell_id].lieux[0].maitre == cle]
    monde = _prete(depart, *cles, tick=regles.ia_annees_de_paix * c.CALENDAR_DAYS_PER_YEAR)
    vassales = []
    for cle in cles:
        propositions = _guerre_proposee(monde, cle, regles)
        for proposition in propositions:
            raison = proposition["raison"]
            chaine = R.chaine(monde, par_id, cle)
            assert raison["cible"] not in chaine and raison["maitre_de_la_place"] not in chaine
            assert R.verifier_paix_interieure(monde, cle, raison["cible"]) is None
            assert R.verifier_paix_interieure(monde, cle, raison["maitre_de_la_place"]) is None
        if propositions and len(R.chaine(monde, par_id, cle)) > 1:
            vassales.append(cle)
    assert vassales, "aucune maison vassale en armes : échantillon vide"
    # Contre-épreuve : la place la plus proche de plusieurs vassales est à leur suzerain ou chez lui, et la règle seule
    # la leur refuse.
    chez_leur_suzerain = {}
    for cle in cles:
        plus_proche = G.place_a_prendre(monde, cle, _capitale(monde, cle), regles, lambda maitre: maitre != cle)
        if plus_proche is not None and set(R.chaine(monde, par_id, cle)[1:]) & set(R.chaine(monde, par_id, plus_proche[2])):
            chez_leur_suzerain[cle] = plus_proche[0]
    assert chez_leur_suzerain, "aucune place d'un suzerain à portée : échantillon vide"
    assert not [cle for cle, place in chez_leur_suzerain.items() for p in _guerre_proposee(monde, cle, regles) if p["raison"]["place"] == place]


def test_l_ia_dont_la_paix_n_est_pas_mure_se_tait_puis_donne_sa_raison(depart, regles):
    jour = _jour_de_paix(POMERANIE, regles)
    assert jour > 0
    assert _guerre_proposee(_prete(depart, POMERANIE, tick=jour - 1), POMERANIE, regles) == []
    monde = _prete(depart, POMERANIE, tick=jour)
    propositions = _guerre_proposee(monde, POMERANIE, regles)
    assert _types(propositions) == ["declarer_guerre", "lever_armee"]
    raison = propositions[0]["raison"]
    assert raison == propositions[1]["raison"] == _lire_guerre(monde, POMERANIE, regles)
    assert raison["regle"] == "guerre_pour_une_raison" and raison["raison_de_la_guerre"]["texte"]
    assert propositions[0]["intention"]["cible"] == raison["cible"]
    for proposition in propositions:
        recevoir_intention(monde, proposition["intention"])
    # La donnée règle le délai : avec une paix d'un an, une maison sans guerre est prête la première année.
    court = replace(regles, ia_annees_de_paix=1)
    tot = _jour_de_paix(BRUNSWICK, court)
    assert tot < c.CALENDAR_DAYS_PER_YEAR < _jour_de_paix(BRUNSWICK, regles)
    en_paix = _prete(depart, BRUNSWICK, tick=tot)
    assert _guerre_proposee(en_paix, BRUNSWICK, regles) == []
    assert _types(_guerre_proposee(en_paix, BRUNSWICK, court)) == ["declarer_guerre", "lever_armee"]
    # Une revendication n'attend pas.
    tot = _prete(depart, POMERANIE)
    tot.revendications = (R.Revendication(POMERANIE, raison["cible"], depart.revendications[0].raison),)
    declaration = _guerre_proposee(tot, POMERANIE, regles)[0]
    assert declaration["raison"]["raison_de_la_guerre"] == depart.revendications[0].raison.en_document()


GENES = "institution-16"


def test_une_institution_menacee_batit_sa_caserne_puis_peut_lever(depart, regles):
    from sim import ia
    monde = copy.deepcopy(depart)
    monde.greniers[GENES][NOURRITURE], monde.monnaie.tresors[GENES] = 1e8, 1e7
    cid, types = _capitale(monde, GENES), B.charger_types()

    def proposee(monde):
        par_id = R.index_des_maisons(monde)
        guerre_ = (regles, par_id, D.Lecture(monde, par_id, regles_de_guerre=regles))
        return ia._proposition_de_batiment(monde, _maison_ia(monde, GENES), GENES, {"caserne": types["caserne"]}, guerre_)

    assert D.Lecture(monde).menaces(GENES) == (MILAN,)
    assert "aucune caserne achevée" in G.raison_levee_fermee(monde, GENES, regles)
    geste = proposee(monde)
    assert (geste["raison"]["regle"], geste["raison"]["cible"]) == ("caserne_contre_une_menace", MILAN)
    # Contre-épreuve : Milan dépeuplé ne menace plus, et rien ne se bâtit.
    calme = copy.deepcopy(monde)
    milan = R.pays_du_registre(R.index_des_maisons(calme), MILAN)
    for lieu in (l for cellule in calme.cells.values() for l in cellule.lieux if l.maitre in milan):
        lieu.population //= 20
    assert D.Lecture(calme).menaces(GENES) == () and proposee(calme) is None
    recevoir_intention(monde, geste["intention"])
    _appliquer(monde)
    monde.batiments_de_province = [replace(b, travail_fourni=b.travail_requis, en_chantier=False)
                                   if b.maison == GENES else b for b in monde.batiments_de_province]
    assert G.raison_levee_fermee(monde, GENES, regles) is None
    recevoir_intention(monde, _levee(cid, {0: 10}, maison=GENES))


# --- L'IA fait la guerre par les gestes du joueur ----------------------------------------

JOURS_DE_L_IA = 90  # un mois peut aller à un autre chantier, puis la marche : l'horizon garde de la marge
GESTES_DE_GUERRE = ("declarer_guerre", "lever_armee", "marcher", "assieger", "donner_l_assaut", "renvoyer_armee")


@pytest.fixture(scope="module", params=[(PORTUGAL, "campagne_contre_l_ennemi"), (STRAUBING, "guerre_pour_une_raison")],
                ids=["campagne", "guerre_neuve"])
def guerre_de_l_ia(depart, request):
    """Un mois du monde, puis une maison avec sa caserne achevée et 300 t de grain de plus ; l'IA joue jusqu'à
    son siège. Le Portugal est en guerre en 1400 ; Straubing déclare la sienne au Brabant, le mois finissant le jour
    où sa paix est mûre : aucun cadeau de ce voisin ne la retient.

    Rend la maison et sa règle, le monde préparé et son aléa (avant l'IA), le relevé, le monde au jour du
    siège, et le monde que l'IA a lu chaque jour de la part de la maison.
    """
    from sim import ia
    from sim.capitales import toutes_les_maisons_de_l_ia
    cle, regle = request.param
    monde, rng = copy.deepcopy(depart), random.Random(0)
    if regle == "guerre_pour_une_raison":
        monde.ticks_ecoules = max(0, _jour_de_paix(cle, G.charger_regles()) - c.FENETRE_FLUX_TICKS)
    for _ in range(c.FENETRE_FLUX_TICKS):
        engine.tick(monde, rng, monde.ticks_ecoules)
    cid = _capitale(monde, cle)
    journees = B.charger_types()["caserne"].journees
    identifiant = max((b.identifiant for b in monde.batiments_de_province), default=-1) + 1
    monde.batiments_de_province = [*monde.batiments_de_province, B.BatimentDeProvince(
        identifiant, "caserne", cid, cle, journees, journees, False, 0, 0)]
    monde.greniers[cle][NOURRITURE] = monde.greniers[cle].get(NOURRITURE, 0.0) + 300000.0
    prepare, alea = copy.deepcopy(monde), copy.deepcopy(rng)
    maisons, releve, lectures = toutes_les_maisons_de_l_ia(monde), [], {}
    for _ in range(JOURS_DE_L_IA):
        deja = len(releve)
        if ia._jour_de_la_part(cle, monde.ticks_ecoules):
            lectures[monde.ticks_ecoules] = copy.deepcopy(monde)
        ia.jouer_ia(monde, releve, maisons)
        engine.tick(monde, rng, monde.ticks_ecoules)
        if any(e["intention"]["type"] == "assieger" and e["intention"]["maison"] == cle for e in releve[deja:]):
            break
    return cle, regle, prepare, alea, releve, monde, lectures


def _de(cle, releve):
    return [e for e in releve if e["intention"]["type"] in GESTES_DE_GUERRE and e["intention"]["maison"] == cle]


def test_l_ia_declare_leve_marche_et_assiege_par_les_gestes_du_joueur(guerre_de_l_ia, regles, depart):
    cle, regle, prepare, alea, releve, monde, lectures = guerre_de_l_ia
    gestes = _de(cle, releve)
    declare = ["declarer_guerre"] if regle == "guerre_pour_une_raison" else []
    assert _types(gestes) == [*declare, "lever_armee", "marcher", "assieger"]
    assert all("refus" not in e for e in gestes)
    levee, marche, siege = gestes[-3:]
    # La raison de la guerre se lit sur le monde du jour, avant tout dépôt.
    raison, avant = levee["raison"], lectures[levee["tick"]]
    assert raison == _lire_guerre(avant, cle, regles) and raison["regle"] == regle
    assert avant.cells[raison["place"]].lieux[0].maitre == raison["maitre_de_la_place"]
    de_1400 = {g.identifiant for g in depart.guerres}
    nouvelles = [g for g in monde.guerres if g.identifiant not in de_1400 and g.agresseur == cle]
    if declare:
        declaration = gestes[0]
        assert declaration["tick"] == levee["tick"] and declaration["raison"] == raison
        assert declaration["intention"]["cible"] == raison["cible"]
        assert [(g.defenseur, g.raison.en_document()) for g in nouvelles] == [
            (raison["cible"], raison["raison_de_la_guerre"])]
    else:
        assert nouvelles == [] and G.en_guerre(avant, cle, raison["maitre_de_la_place"])
    assert raison["hommes"] == sum(n for _c, _r, n in levee["intention"]["lieux"]) >= regles.ia_hommes_minimum
    assert raison["hommes"] <= _borne_lue(avant, cle, regles)
    par_homme = regles.ration_kg_par_homme_par_jour * (raison["jours_de_marche"] + regles.ia_jours_de_siege_voulus)
    assert levee["intention"]["vivres_kg"] == raison["vivres_kg"] == raison["hommes"] * par_homme
    assert raison["grenier_nourriture_kg"] == avant.greniers[cle][NOURRITURE]
    assert raison["grenier_nourriture_kg"] - raison["reserve_voulue_kg"] >= raison["vivres_kg"]
    assert all(c_ == _capitale(avant, cle) and n <= G.levee_maximale(avant, c_, r, regles)
               for c_, r, n in levee["intention"]["lieux"])
    # Elle marche vers la place, puis l'assiège à son arrivée.
    assert (marche["intention"]["cell"], marche["intention"]["rang"]) == (raison["place"], 0)
    assert marche["tick"] == levee["tick"] + 1 and marche["raison"]["regle"] == "marche_vers_la_place"
    assert siege["raison"]["regle"] == "place_ennemie" and siege["raison"]["cell_id"] == raison["place"]
    armee = next(a for a in monde.armees if a.maison == cle)
    assert armee.siege == raison["place"]


def test_le_joueur_qui_rejoue_les_gestes_de_l_ia_obtient_le_meme_monde(guerre_de_l_ia):
    _cle, _regle, prepare, alea, releve, monde, _lectures = guerre_de_l_ia
    alea = copy.deepcopy(alea)
    par_tick = {}
    for entree in releve:
        if "refus" not in entree:
            par_tick.setdefault(entree["tick"], []).append(entree["intention"])
    joueur = copy.deepcopy(prepare)
    while joueur.ticks_ecoules < monde.ticks_ecoules:
        for intention in par_tick.get(joueur.ticks_ecoules, ()):
            recevoir_intention(joueur, copy.deepcopy(intention))
        engine.tick(joueur, alea, joueur.ticks_ecoules)
    egaux = json.dumps(joueur.to_dict(), sort_keys=True) == json.dumps(monde.to_dict(), sort_keys=True)
    assert egaux and joueur.armees


def test_l_ia_garde_la_place_prise_puis_rentre_et_rentre_affamee(guerre_de_l_ia, regles, monkeypatch):
    from sim import ia
    cle, _regle, _prepare, _alea, _releve, monde, _lectures = guerre_de_l_ia
    maison = _maison_ia(monde, cle)
    armee = next(a for a in monde.armees if a.maison == cle)
    # Devant la place, elle tient le siège : aucun geste.
    assert ia._propositions_des_armees(monde, maison, cle, regles) == []
    affamee = copy.deepcopy(monde)
    G._remplacer(affamee, G.replace(armee, vivres_kg=0.0, dette_kg=10.0))
    (renvoi,) = ia._propositions_des_armees(affamee, maison, cle, regles)
    assert renvoi["raison"]["regle"] == "armee_affamee" and renvoi["intention"]["type"] == "renvoyer_armee"
    recevoir_intention(affamee, renvoi["intention"])
    prise = copy.deepcopy(monde)
    G.tomber(prise, next(a for a in prise.armees if a.maison == cle))
    # La guerre l'engage, elle a des vivres et n'est pas battue : elle garde la place qu'elle vient de prendre.
    assert ia._propositions_des_armees(prise, maison, cle, regles) == []
    assert _lire_armee(prise, cle, armee.identifiant, regles) is None

    def renvoyee(monde_):
        (renvoi,) = ia._propositions_des_armees(monde_, maison, cle, regles)
        assert (renvoi["intention"]["type"], renvoi["raison"]["regle"], renvoi["raison"]["place"]) == (
            "renvoyer_armee", "place_prise", armee.siege)
        return renvoi

    # Contre-épreuves : la guerre finie, les vivres mangés, la place quittée ou l'armée battue, elle rentre.
    finie, sans_vivres, partie = (copy.deepcopy(prise) for _ in range(3))
    finie.guerres = []
    G._remplacer(sans_vivres, G.replace(next(a for a in sans_vivres.armees if a.maison == cle), vivres_kg=0.0))
    G._remplacer(partie, G.replace(next(a for a in partie.armees if a.maison == cle), cell_id=maison.cell_id))
    for autre in (finie, sans_vivres, partie):
        assert _lire_armee(autre, cle, armee.identifiant, regles)[1] == renvoyee(autre)["raison"]
    with monkeypatch.context() as m:
        m.setattr(rencontres, "battue", lambda _monde, _identifiant: True)
        renvoyee(prise)
    recevoir_intention(finie, renvoyee(finie)["intention"])
    # Contre-épreuve : le siège levé, sans prise ni faim, devant la place ennemie, elle l'assiège de nouveau.
    levee = copy.deepcopy(monde)
    G._remplacer(levee, G.replace(armee, siege=None))
    (geste,) = ia._propositions_des_armees(levee, maison, cle, regles)
    assert geste["raison"]["regle"] == "place_ennemie"


MAYENCE, TREVES = "institution-71", "institution-11"


def test_l_ia_secourt_la_place_d_un_compagnon_d_armes(depart, regles):
    """Mayence en campagne, la place de Trèves assiégée : elle la secourt si Trèves combat à ses côtés, et le lecteur
    indépendant lit le même geste."""
    from sim import ia
    chez_elle, assiegee = _capitale(depart, MAYENCE), _capitale(depart, TREVES)

    def jouer(allies):
        monde = copy.deepcopy(depart)
        guerres = [G.Guerre(len(monde.guerres), LORRAINE, MAYENCE, 0, allies=allies)]
        if not allies:
            guerres.append(G.Guerre(len(monde.guerres) + 1, LORRAINE, TREVES, 0))
        monde.guerres = [*monde.guerres, *guerres]
        monde.armees = [G.Armee(0, MAYENCE, chez_elle, 0, ((chez_elle, 0, 500),), 1e6, 0),
                        G.Armee(1, LORRAINE, assiegee, 0, ((_capitale(monde, LORRAINE), 0, 50),), 1e4, 0, siege=assiegee)]
        monde.armees_levees = 2
        (geste,) = ia._propositions_des_armees(monde, _maison_ia(monde, MAYENCE), MAYENCE, regles)
        assert (geste["intention"]["type"], geste["raison"]) == _lire_armee(monde, MAYENCE, 0, regles)
        return geste["raison"]

    raison = jouer(((TREVES, MAYENCE, 0),))
    assert (raison["regle"], raison["place"], raison["maitre_de_la_place"]) == ("secours_d_une_place", assiegee, TREVES)
    # Contre-épreuve : le même ennemi, mais chacune sa guerre ; la place de Trèves n'est pas à secourir.
    assert jouer(())["regle"] != "secours_d_une_place"


# --- La preuve de l'IA sur un an -----------------------------------------------------------

def _force_lue(monde, maison, hommes, faim=0.0, marche=False, armees=()):
    """Ce que le capitaine compte à `hommes` sous qui commande pour `maison`, relu sur les données de la bataille : son chef
    s'il mène une de ces `armees`, sinon le meilleur de qui la gouverne et de son maréchal ; et le métier que ses lois donnent."""
    regles = BA.charger_regles()
    reglage, moyenne = regles.rencontre, regles.troupes["competence_moyenne"]
    competences = J.competences(monde, maison, J.charger_regles())
    chef = moyenne if competences is None else competences["guerre"]
    famille, tenue, lues = monde.famille, monde.famille.conseils.get(maison, {}).get("marechal"), J.charger_regles()
    if tenue is not None:
        marechal = famille.personnes[tenue["personne"]]
        if conseil.peut_sieger(monde, maison, marechal):
            chef = max(chef, F.competences(marechal, monde.ticks_ecoules, lues)["guerre"])
    meneur = next((famille.meneurs[a] for a in armees if a in famille.meneurs), None)
    if meneur is not None:
        presence = F.regles_de_la_famille()["a_l_armee"]["presence"]
        chef = F.competences(famille.personnes[meneur], monde.ticks_ecoules, lues)["guerre"] + presence
    chef = min(lues.competence_max, chef + lois.metier(monde, maison))
    fatigue = reglage["fatigue_de_la_marche"] if marche else 0.0
    return (hommes * (1 - reglage["force_perdue_par_faim"] * faim) * (1 - reglage["force_perdue_par_fatigue"] * fatigue)
            * (1 + reglage["force_par_competence"] * (chef - moyenne)))


def _faim_lue(armee, regles):
    pleine = armee.hommes * regles.ration_kg_par_homme_par_jour * BA.charger_regles().rencontre["jours_de_faim_pleine"]
    return min(1.0, max(0.0, armee.dette_kg) / pleine)


def _ennemies_lues(monde, cle):
    """cellule → les armées ennemies de `cle` qui se tiennent à son bourg, sans marche ordonnée."""
    lues = {}
    for armee in monde.armees:
        if (armee.rang == 0 and armee.avance_km == 0 and armee.destination is None and armee.hommes
                and G.en_guerre(monde, cle, armee.maison)):
            lues.setdefault(armee.cell_id, []).append(armee)
    return lues


def _force_des_ennemies_lue(monde, armees, regles):
    """La force de ces armées réunies, sous le chef de la maison qui parle pour elles."""
    joueur = monde.maison_du_joueur
    parle = (joueur if any(a.maison == joueur for a in armees)
             else max(armees, key=lambda a: (a.hommes, -a.identifiant)).maison)
    part = BA.charger_regles().rencontre["force_perdue_par_faim"]
    return _force_lue(monde, parle, sum(a.hommes * (1 - part * _faim_lue(a, regles)) for a in armees),
                      armees=[a.identifiant for a in armees if a.maison == parle])


def _barree_lue(monde, cle, depart, notre_force, regles):
    """Le prédicat d'une route barrée : une ennemie s'y tient, contre qui le capitaine ne livrerait pas ; None
    sans ennemie. La route est celle que la marche ferait (`guerre.chemin`)."""
    ennemies = _ennemies_lues(monde, cle)
    if not ennemies:
        return None
    rapport = BA.charger_regles().rencontre["rapport_pour_livrer"]

    def barree(route, jours):
        lieux = (depart, *G.chemin(monde, depart, route[-1]))
        return any(cid in ennemies and notre_force(jours, cid != depart)
                   < rapport * _force_des_ennemies_lue(monde, ennemies[cid], regles) for cid in lieux)
    return barree


def _secours_lu(monde, cle, depart, notre_force, regles, seulement=None):
    """`(cellule, jours, maître, assiégeant)` de la place de son camp à secourir, ou None : à elle, à sa chaîne, à un de
    ses vassaux, ou à un pays qui combat du même côté d'une guerre."""
    par_id = {m.id: m for m in monde.maisons}
    siens = set(R.chaine(monde, par_id, cle))
    compagnons = {m for g in monde.guerres for cote in R.camps(g) if siens & set(cote) for m in cote} - siens
    ennemies, candidates = _ennemies_lues(monde, cle), []
    jours = G.jours_de_marche(monde, depart, regles)
    portee = G.jours_de_marche(monde, par_id[cle].cell_id, regles)
    for cid, armees in ennemies.items():
        assiegeants = [a.maison for a in armees if a.siege == cid]
        bourg = monde.cells[cid].lieux[0]
        chaine = R.chaine(monde, par_id, bourg.maitre)
        du_camp = cle in chaine or bourg.maitre in siens or bool(compagnons & set(chaine))
        if assiegeants and du_camp and cid in jours and cid in portee and seulement in (None, cid):
            candidates.append((jours[cid], bourg.population, cid, bourg.maitre, assiegeants[0]))
    barree = _barree_lue(monde, cle, depart, notre_force, regles)
    for duree, _population, cid, maitre, assiegeant in sorted(candidates):
        ennemie = _force_des_ennemies_lue(monde, ennemies[cid], regles)
        if (notre_force(duree, cid != depart) >= regles.ia_rapport_pour_secourir * ennemie
                and not barree([cid], duree)):
            return cid, duree, maitre, assiegeant
    return None


def _place_de_guerre_lue(monde, cle, regles, barree=None):
    """La place que la maison a à prendre et pourquoi, lue sur le monde au tick, sans sim/ia.py ; ou None.

    En guerre (elle, un suzerain ou un camp qu'ils aident), la plus proche place d'un ennemi ; sinon la plus proche
    d'un de ses rivaux que rien ne la retient d'attaquer (`diplomatie_ia.retenues`, jugée dans test_diplomatie.py).
    Une route barrée l'écarte.
    """
    from sim import diplomatie, diplomatie_ia
    par_id = {m.id: m for m in monde.maisons}
    chaine = R.chaine(monde, par_id, cle)
    rivaux = None
    if any(m in chaine for g in monde.guerres for cote in R.camps(g) for m in cote):
        def vise(maitre):
            return G.en_guerre(monde, cle, maitre, par_id=par_id)
    else:
        lecture = diplomatie.Lecture(monde, par_id)
        rivaux = {t: r for t, r in R.rivaux(monde, cle).items() if not diplomatie_ia.retenues(lecture, cle, t, r)}

        def vise(maitre):
            return R.tete_du_pays(par_id, maitre) in rivaux
    place = G.place_a_prendre(monde, cle, par_id[cle].cell_id, regles, vise, barree=barree)
    if place is None:
        return None
    cid, jours, maitre = place
    cible = R.tete_du_pays(par_id, maitre)
    lue = {"regle": "campagne_contre_l_ennemi" if rivaux is None else "guerre_pour_une_raison",
           "cible": cible, "maitre_de_la_place": maitre, "place": cid, "jours_de_marche": jours}
    if rivaux is not None:
        lue["raison_de_la_guerre"] = rivaux[cible].en_document()
    return lue


def _rebelle_lu(monde, cle, depart, regles):
    """Le siège du vassal révolté que ce prince irait cerner depuis là (jugé dans test_vassalite.py), les hommes du rebelle et
    ceux qu'on lève contre lui ; ou None."""
    from sim import diplomatie, vassalite_ia
    par_id = {m.id: m for m in monde.maisons}
    rebelle = vassalite_ia.rebelle_a_soumettre(diplomatie.Lecture(monde, par_id, regles_de_guerre=regles), cle, depart, regles)
    if rebelle is None:
        return None
    return ({"regle": "siege_d_un_vassal_revolte", "place": rebelle["place"], "jours_de_marche": rebelle["jours"],
             "maitre_de_la_place": rebelle["vassal"]}, rebelle["siens"], rebelle["hommes"])


def _hommes_payes_lus(monde, cle):
    """Les hommes que le trésor de `cle` paie le temps que l'IA veut tenir, lus sur les données de la monnaie, la solde comme ses
    lois la changent."""
    from sim import monnaie
    with open(monnaie._CHEMIN, "rb") as fichier:
        brut = tomllib.load(fichier)
    par_homme = brut["solde"]["par_homme_et_par_mois"] * lois.facteur(monde, cle, lois.SOLDE) * brut["ia"]["mois_de_solde"]
    return int(monde.monnaie.tresors.get(cle, 0.0) // par_homme)


def _lire_guerre(monde, cle, regles):
    """La raison de la levée, lue sur le monde au tick, sans sim/ia.py : une place à secourir d'abord."""
    from sim.tests.test_monde import _reserve_lue
    par_id = {m.id: m for m in monde.maisons}
    capitale = par_id[cle].cell_id
    parts = [G.levee_maximale(monde, capitale, l.rang, regles) for l in monde.cells[capitale].lieux if l.maitre == cle]
    grenier, reserve = monde.greniers[cle].get(NOURRITURE, 0), _reserve_lue(monde, cle)
    au_plus = min(sum(parts), G._paysans(monde.cells[capitale]), _borne_lue(monde, cle, regles),
                  _hommes_payes_lus(monde, cle))

    def par_homme(jours):
        return regles.ration_kg_par_homme_par_jour * c.TICK_DURATION_DAYS * (jours + regles.ia_jours_de_siege_voulus)

    def hommes_pour(jours):
        return min(au_plus, int((grenier - reserve) // par_homme(jours)) if grenier > reserve else 0)

    def notre_force(jours, marche):
        hommes = hommes_pour(jours)
        return _force_lue(monde, cle, hommes, marche=marche) if hommes >= regles.ia_hommes_minimum else 0.0

    secours = _secours_lu(monde, cle, capitale, notre_force, regles)
    # La capitale assiégée et elle trop faible : aucune levée.
    assert secours or not any(a.siege == capitale for a in _ennemies_lues(monde, cle).get(capitale, ()))
    rebelle = None if secours else _rebelle_lu(monde, cle, capitale, regles)
    if secours is not None:
        cid, jours, maitre, assiegeant = secours
        place = {"regle": "secours_d_une_place", "cible": R.tete_du_pays(par_id, assiegeant),
                 "maitre_de_la_place": maitre, "place": cid, "jours_de_marche": jours}
    elif rebelle is not None:
        place = rebelle[0] | {"cible": rebelle[0]["maitre_de_la_place"]}
    else:
        place = _place_de_guerre_lue(monde, cle, regles, _barree_lue(monde, cle, capitale, notre_force, regles))
    jours = place["jours_de_marche"]
    # Contre un ennemi, tout ce qu'elle peut tenir ; contre un rebelle, de quoi le cerner.
    hommes = hommes_pour(jours) if rebelle is None else max(regles.ia_hommes_minimum, rebelle[-1])
    return place | {"habitants_de_la_place": monde.cells[place["place"]].lieux[0].population, "hommes": hommes,
                    "grenier_nourriture_kg": grenier, "reserve_voulue_kg": reserve,
                    "vivres_kg": hommes * par_homme(jours)}


def _battue_lue(monde, identifiant):
    """Vrai si l'armée a perdu son dernier engagement clos en rase campagne : un assaut repoussé ne la bat pas."""
    clos = [e for e in monde.batailles if e.assaut is None and e.etat in ("finie", "derobee")
            and any(identifiant in camp.armees for camp in e.camps)]
    if not clos:
        return False
    camp = 0 if identifiant in clos[-1].camps[0].armees else 1
    return camp == clos[-1].derobade if clos[-1].etat == "derobee" else camp != clos[-1].issue["vainqueur"]


def _lire_armee(monde, cle, identifiant, regles):
    """Le geste du jour d'une armée et sa raison, lus sur le monde au tick, sans sim/ia.py ; None sans geste."""
    armee = next(a for a in monde.armees if a.identifiant == identifiant)
    capitale = next(m for m in monde.maisons if m.id == cle).cell_id
    base = {"armee": identifiant, "cell_id": armee.cell_id, "rang": armee.rang, "hommes": armee.hommes,
            "vivres_kg": armee.vivres_kg, "dette_kg": armee.dette_kg}
    prises = [p for p in monde.prises if p["armee"] == identifiant]
    if prises:
        chaine = set(R.chaine(monde, R.index_des_maisons(monde), cle))
        engagee = any(chaine & set(cote) for guerre in monde.guerres for cote in R.camps(guerre))
        if (armee.cell_id == prises[-1]["cell_id"] and armee.vivres_kg > 0 and engagee
                and not _battue_lue(monde, identifiant)):
            return None
        return "renvoyer_armee", {"regle": "place_prise", **base, "place": prises[-1]["cell_id"]}
    if armee.vivres_kg <= 0 and armee.dette_kg > 0:
        return "renvoyer_armee", {"regle": "armee_affamee", **base}
    if _battue_lue(monde, identifiant):
        return "renvoyer_armee", {"regle": "armee_battue", **base}
    if siege.camp_a_lever(monde, armee):
        return "renvoyer_armee", {"regle": "assaut_repousse", **base, "place": armee.siege,
                                  "garnison": siege.garnison(monde, armee.siege)}

    def notre_force(_jours, marche):
        return _force_lue(monde, cle, armee.hommes, _faim_lue(armee, regles), marche, (identifiant,))

    secours = _secours_lu(monde, cle, armee.cell_id, notre_force, regles,
                          None if armee.siege is None else capitale)
    if secours is not None:
        cid, jours, maitre, _assiegeant = secours
        ici = armee.destination is None and (armee.cell_id, armee.rang) == (cid, 0)
        if armee.destination == (cid, 0) or ici:
            return None
        return "marcher", {"regle": "secours_d_une_place", **base, "place": cid, "jours_de_marche": jours,
                           "maitre_de_la_place": maitre}
    # Ce que le capitaine pense de l'assaut se juge dans test_siege.py.
    if armee.siege is not None and G.verifier_assaut(monde, cle, identifiant) is None:
        avis = siege.avis(monde, armee)
        if not avis["garnison"] or avis["pret"] and avis["rapport"] >= siege.charger_regles().avis["rapport_de_l_ia"]:
            return "donner_l_assaut", {"regle": "assaut_d_une_place", **base, "place": armee.siege, "garnison": avis["garnison"],
                                       "rapport": avis["rapport"],
                                       "maitre_de_la_place": monde.cells[armee.siege].lieux[0].maitre}
    rebelle = _rebelle_lu(monde, cle, armee.cell_id, regles)
    if rebelle is not None and armee.hommes > rebelle[1]:
        ici = armee.destination is None and (armee.cell_id, armee.rang) == (rebelle[0]["place"], 0)
        return None if ici or armee.destination == (rebelle[0]["place"], 0) else ("marcher", rebelle[0] | base)
    maitre = monde.cells[armee.cell_id].lieux[0].maitre
    if (armee.destination is None and armee.rang == 0 and armee.siege != armee.cell_id and maitre != cle
            and G.en_guerre(monde, cle, maitre)):
        return "assieger", {"regle": "place_ennemie", **base, "maitre_de_la_place": maitre}
    place = G.place_a_prendre(monde, cle, armee.cell_id, regles, lambda m: G.en_guerre(monde, cle, m),
                              barree=_barree_lue(monde, cle, armee.cell_id, notre_force, regles))
    if place is None:
        return "renvoyer_armee", {"regle": "sans_place_a_prendre", **base}
    cid, jours, maitre = place
    return "marcher", {"regle": "marche_vers_la_place", **base, "place": cid, "jours_de_marche": jours,
                       "maitre_de_la_place": maitre}


@pytest.mark.longue
def test_un_an_l_ia_mene_ses_guerres_par_les_gestes_du_joueur(monkeypatch, regles):
    """Un an de la graine 0 avec l'IA : des maisons lèvent, marchent et assiègent, au moins une déclare sa
    guerre, chaque raison égale au monde de son tick ; le relevé rejoué comme gestes du joueur donne le même
    monde."""
    from sim import __main__ as cli
    reel, lectures = cli.jouer_ia, {}

    def enveloppe(monde, releve, maisons=None):
        deja = len(releve)
        reel(monde, releve, maisons)
        # Le dépôt ne change pas le monde : il est celui que l'IA a lu.
        for rang, entree in enumerate(releve[deja:], deja):
            intention = entree["intention"]
            if intention["type"] in ("declarer_guerre", "lever_armee"):
                lectures[rang] = (intention["type"], _lire_guerre(monde, intention["maison"], regles))
            elif intention["type"] in GESTES_DE_GUERRE:
                lectures[rang] = _lire_armee(monde, intention["maison"], intention["armee"], regles)
                assert lectures[rang] is not None, (entree["tick"], entree)

    monkeypatch.setattr(cli, "jouer_ia", enveloppe)
    resume, monde = cli._simulate(c.CALENDAR_DAYS_PER_YEAR, 0, ia=True)
    monkeypatch.setattr(cli, "jouer_ia", reel)
    releve = resume["ia"]["releve"]
    guerre = [(rang, e) for rang, e in enumerate(releve) if e["intention"]["type"] in GESTES_DE_GUERRE]
    assert guerre and all("refus" not in e for _r, e in guerre)
    for rang, entree in guerre:
        type_, raison = lectures[rang]
        assert type_ == entree["intention"]["type"] and raison == entree["raison"], (entree["tick"], entree)
    menees = {}
    for _r, entree in guerre:
        menees.setdefault(entree["intention"]["maison"], set()).add(entree["intention"]["type"])
    completes = sorted(m for m, types in menees.items() if {"lever_armee", "marcher", "assieger"} <= types)
    declarantes = sorted(m for m, types in menees.items() if "declarer_guerre" in types)
    print(f"{len(completes)} maisons de l'IA mènent une guerre : {completes} ; déclarent : {declarantes} ; "
          f"prises : {len(monde.prises)}, morts sous les armes : {monde.morts_des_armees}", flush=True)
    assert completes and declarantes
    # Le même relevé, rejoué comme gestes du joueur, donne le même monde.
    par_tick = {}
    for entree in releve:
        if "refus" not in entree:
            par_tick.setdefault(entree["tick"], []).append(entree["intention"])

    def joueur(m, _releve, maisons=None):
        for intention in par_tick.get(m.ticks_ecoules, ()):
            recevoir_intention(m, copy.deepcopy(intention))

    monkeypatch.setattr(cli, "jouer_ia", joueur)
    _, rejoue = cli._simulate(c.CALENDAR_DAYS_PER_YEAR, 0, ia=True)
    egaux = json.dumps(rejoue.to_dict(), sort_keys=True) == json.dumps(monde.to_dict(), sort_keys=True)
    assert egaux


# --- L'Europe de 1400 au jour 243 -----------------------------------------------------------

JOUR_DE_L_EUROPE = 243
GUERRES_AU_PLUS = 10


def _controler_l_europe(document, monde, de_1400):
    """Les guerres servies au jour jugé : celles de 1400 qu'aucun traité n'a closes et une née du jeu au moins, dix
    au plus, chacune avec sa raison ; aucune entre maisons liées ni sous une trêve."""
    par_id = R.index_des_maisons(monde)
    couples = [(g["agresseur"], g["defenseur"]) for g in document["guerres"]]
    closes = set(de_1400) - set(couples)
    assert closes < set(de_1400) and all(R.treve_entre(monde, a, b, par_id) is not None for a, b in closes)
    assert set(couples) - set(de_1400) and len(couples) == len(set(couples)) <= GUERRES_AU_PLUS
    assert document["treves"]
    for guerre in document["guerres"]:
        raison = guerre["raison"]
        assert raison["regle"] and raison["texte"] and _illisible(raison["texte"], *par_id) is None
        assert R.verifier_paix_interieure(monde, guerre["agresseur"], guerre["defenseur"], par_id) is None
        assert R.treve_entre(monde, guerre["agresseur"], guerre["defenseur"], par_id) is None


@pytest.mark.longue
def test_au_jour_243_l_europe_n_est_pas_toute_en_guerre(monkeypatch, regles):
    """Graine 0, IA active, sans joueur : au jour 243, `/guerres` sert au plus une dizaine de guerres, chacune
    avec sa raison, et aucune armée n'a passé la borne de son pays."""
    from sim import service
    from sim.tests.test_monde import _service_ia_en_processus, requete_service
    reel, levees = service.jouer_ia, []

    def enveloppe(monde, releve, maisons=None):
        deja = len(releve)
        reel(monde, releve, maisons)
        # Le dépôt ne change pas le monde : la borne se lit sur celui où la levée a été décidée.
        for entree in releve[deja:]:
            if entree["intention"]["type"] == "lever_armee":
                maison = entree["intention"]["maison"]
                levees.append((entree["tick"], maison, sum(h for _c, _r, h in entree["intention"]["lieux"]),
                               _borne_lue(monde, maison, regles)))

    monkeypatch.setattr(service, "jouer_ia", enveloppe)
    with _service_ia_en_processus() as (serveur, port):
        monde = serveur.world
        de_1400 = [(g.agresseur, g.defenseur) for g in monde.guerres]
        for _ in range(JOUR_DE_L_EUROPE):
            serveur.jouer_un_tick()
            assert all(armee.hommes <= regles.hommes_maximum for armee in monde.armees)
        document = requete_service(port, "/guerres")[1]
    print(f"guerres au jour {document['tick']} : "
          f"{[(g['agresseur'], g['defenseur'], g['debut'], g['raison']['regle']) for g in document['guerres']]} ; "
          f"levées (jour, maison, hommes, borne) : {levees}", flush=True)
    assert document["tick"] == JOUR_DE_L_EUROPE and levees
    # Les autres armées sont les habitants d'une place assaillie, sous les armes le temps de l'assaut.
    assauts = sum(e.assaut is not None for e in monde.batailles)
    assert len(levees) + assauts == monde.armees_levees and all(hommes <= borne for _j, _m, hommes, borne in levees)
    _controler_l_europe(document, monde, de_1400)
    # Contre-épreuves : une guerre muette, une guerre de 1400 disparue sans traité, et une Europe toute en guerre ne passent pas.
    muette = copy.deepcopy(document)
    muette["guerres"][-1]["raison"]["texte"] = ""
    escamotee = copy.deepcopy(document)
    escamotee["guerres"].remove(next(g for g in escamotee["guerres"] if (g["agresseur"], g["defenseur"]) in de_1400))
    embrasee = copy.deepcopy(document)
    embrasee["guerres"] += [dict(document["guerres"][0], agresseur=f"grande-{n}") for n in range(GUERRES_AU_PLUS)]
    for faux in (muette, escamotee, embrasee):
        with pytest.raises(AssertionError):
            _controler_l_europe(faux, monde, de_1400)
