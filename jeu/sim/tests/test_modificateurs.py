"""Le registre des modificateurs (MODELE.md « Les modificateurs »).

Ce que ces épreuves prouvent, et ce qui les fait échouer :

- sans famine ni geste, une année ne porte que les biens d'une ville dessinée,
  dans sa cellule, et ce que les ordres d'un pays et un prince sans pape
  posent sur ses terres : rien d'autre, nulle part ; le monde et la
  photographie à 365 jours sont épinglés octet pour octet ;
- un +10 % sur la récolte d'une cellule récolte exactement 10 % de grain en
  plus, et ces kilos se retrouvent dans les stocks, les convois et les
  greniers : la masse du monde ne grandit que de la récolte en plus ;
- un modificateur sans source, sur une grandeur que le moteur ne lit pas, ou
  qui porterait des kilos plutôt qu'un taux, est refusé ;
- chaque grandeur lue change son taux dans le bon sens, et l'IA lit les mêmes ;
- le détail de l'infobulle s'additionne dans un ordre fixé, quel que soit
  l'ordre des poses, et le service et la photographie le servent.
"""
import copy
import dataclasses
import hashlib
import json
import math
import random
import sys

import pytest

import sim.constants as c
from sim import chantiers, empire as E, engine, modificateurs as M, ordres as O, papes as P, requetes as R
from sim.model import ecrire_maitre
from sim.raisons import index_des_maisons, pays_du_registre, tete_du_pays
from sim.snapshot_export import build_snapshot_document, serialize_snapshot
from sim.tests.amorcage_d_avant import couper_la_famine, garder_le_commerce_d_avant
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE

# Empreintes du monde (to_dict canonique) et de la photographie au 365e tick,
# graine 0, sans IA, registre des personnages compris. Les flottants de la
# trigonométrie (la durée du jour) diffèrent au dernier bit d'un système à
# l'autre : chaque système a la sienne, et la CI juge sous Linux.
# Quand le registre des personnages change, seule la clé `personnages` de
# `World.to_dict()` diffère de l'empreinte d'avant, et la photographie est identique.
# Les frontières de 1400 changent le registre des maisons, les maîtres de 345 lieux et, par eux, les
# greniers, les convois et leurs cumuls ; aucune population ne change en un an. Celles de l'Empire, du
# Nord et de l'Est changent de même le registre, les maîtres et les greniers ; la population au bout
# d'un an reste 37 481 793. Celles des Balkans, de l'Orient et du Maghreb changent encore, au 365e tick, le
# registre (32 maisons neuves, 24 retirées, le suzerain de 242), le maître de 100 lieux, 1 183 greniers (et 32
# neufs, 24 retirés), les convois (140 groupes au lieu de 99) et les cumuls mangé et perdu ; la photographie, la
# puissance de 80 cellules, la maison de 71, les noms de 49, le maître de 100 lieux et le nom de 187. Aucune
# cellule ne change hors du maître de ses lieux, ni le bassin : la population reste 37 481 793. Les dix pays
# attestés qui remplacent des terres sans pays changent encore, au 365e tick, le registre (huit grandes maisons et
# deux institutions neuves avec leurs chefs, 22 maisons plausibles neuves, 43 retirées, le suzerain de 26) et
# les personnes, le maître de 119 lieux de onze cellules, les greniers (32 neufs, 43 retirés, 30 changés), les
# convois et les cumuls mangé et perdu ; la photographie, la puissance, la maison, les noms et les lieux de 30
# cellules. Aucune cellule ne change hors du maître de ses lieux : la population reste 37 481 793.
# Le nom de chaque terre d'après sa vraie ville de 1400 et le siège des Tocco au château de Saint-Georges
# (Agios Georgios, et non plus Argostoli) ne changent, au 365e tick, que le siège de leur fiche du registre,
# et dans la photographie les noms des lieux et des terres, et le point du bourg de Céphalonie.
# Le mieux-vivre au rythme de l'année change, au 365e tick, les cellules (la population de 383 sur 596, leurs
# métiers et leurs lieux, chaque lieu portant son report de départ), et par elles 794 greniers sur 2 261, les
# convois et les cumuls mangé et perdu ; dans la photographie, les cellules seules. Le registre, les maisons et
# les personnes sont inchangés. La population passe de 37 481 793 à 37 147 031 : dans ce monde sans famine posée
# et au commerce d'avant, l'ancien taux vidait le bourg de Paris vers ses champs et masquait sa disette ;
# gardés au bourg, ses gens y meurent de faim (523 habitants au lieu de 131 966 dans la cellule).
# Les lieux nommés d'après la ville qui tombe chez eux ou désignés d'après leur province, les seigneurs plausibles
# servis comme tels (« Seigneur de … », leurs chefs « <prénom>, seigneur de … ») et l'Irlande de 1400 changent, au
# 365e tick, le registre (six grandes maisons d'Irlande, 9 maisons plausibles neuves, 19 retirées, le suzerain de 5)
# et les personnes, le maître de 53 lieux d'Irlande, les greniers (15 neufs, 19 retirés, 8 changés) et les convois ;
# dans la photographie, les noms des lieux et des maisons, et la puissance, la maison et les places des cellules
# d'Irlande. Sans les maîtres, les cellules sont celles d'avant : la population reste 37 147 031.
# Les habitants de 1400 (la part cultivée de chaque région, le rendement et la ration recalés, la mort
# ordinaire, la coutume à 0,05) changent, au 365e tick, toutes les cellules, leurs greniers, convois et cumuls,
# et dans la photographie les cellules : la population part de 65 217 511 et finit à 65 270 701.
# Les métiers de Chambéry changent, au 365e tick, sa cellule (97 964 habitants au lieu de 97 835) et, par les départs
# et le grain vendu, huit voisines, d'une quarantaine d'habitants au plus ; avec elles, huit greniers, des convois et
# les cumuls mangé et perdu ; s'y ajoutent l'état de sa halle, son bois coupé et les biens posés (`metiers`, `cites`,
# `modificateurs`). Les 587 autres cellules, le registre et les personnes sont inchangés : la population finit à 65 270 769.
# Le plan de Chambéry change, au 365e tick, sa cellule (97 876 habitants au lieu de 97 964 : deux incendies, huit
# maisons brûlées, deux fièvres) et, par les départs et le grain vendu, six voisines, de onze habitants au plus ; avec
# elles, le grenier de son maître, un convoi et les cumuls mangé et perdu ; s'y ajoutent l'état de ses quartiers, ses
# ruines et ce qu'il pose (`quartiers`, `cites`, `modificateurs`). Les 589 autres cellules sont inchangées : la
# population finit à 65 270 697.
# Les voisins de la Savoie (Genève, Sion, Saluces, Montferrat) changent, au 365e tick, le registre et les personnes
# (19 maisons neuves, 16 retirées), le maître de 49 lieux de sept cellules, les greniers (19 neufs, 16 retirés,
# 13 changés), les convois et les cumuls mangé et perdu ; dans la photographie, les noms, le maître et la place des
# lieux de ces cellules, la puissance et la maison de deux d'entre elles. Aucune cellule ne change hors du maître de
# ses lieux : la population reste 65 270 697.
# Les trois vassaux nommés de la Savoie changent, au 365e tick, le registre et les personnes (10 maisons neuves, 10
# retirées), le maître de 27 lieux de quatre cellules, les greniers (10 neufs, 10 retirés, 7 changés), les convois et
# les cumuls mangé et perdu ; dans la photographie, les noms, le maître et la place des lieux de ces cellules. Aucune
# cellule ne change hors du maître de ses lieux : la population reste 65 270 697.
# Les quartiers de Chambéry (la classe de chacun décide de ses maisons) changent, au 365e tick, sa cellule (97 935
# habitants au lieu de 97 876 : treize maisons brûlées au lieu de huit, une fièvre à peine plus forte) et, par les départs
# et le grain vendu, six voisines, de trente-quatre habitants au plus ; avec elles, huit greniers, des convois et les
# cumuls mangé et perdu ; s'y ajoutent l'état de sa halle, son bois coupé, ses ruines et ce qu'il pose (`metiers`,
# `cites`, `quartiers`, `modificateurs`). Les 589 autres cellules, le registre et les personnes sont inchangés : la
# population reste 65 270 697.
# Les villes sourcées posées à leur point changent, au 365e tick, le maître de 1 053 lieux de 104 cellules et, avec eux,
# le registre et les personnes (2 258 maisons au lieu de 2 262), 372 greniers, les convois et les cumuls mangé et perdu ;
# dans la photographie, s'y ajoutent le point de 1 808 lieux, le nom de 2 052 et les noms de 140 cellules. Aucune cellule
# ne change hors du maître de ses lieux : la population reste 65 270 697.
# Les bourgs posés au point de leur chef-lieu changent, au 365e tick, les distances entre les lieux de leurs terres, donc
# les convois et 586 greniers, avec les cumuls mangé et perdu, et le nom de 850 seigneurs plausibles, désignés d'après
# leur lieu ; dans la photographie, le point de 1 512 lieux, le nom de 2 750 et les noms de 196 cellules. Aucun maître ni
# aucune cellule ne change : la population reste 65 270 697.
# La monnaie ajoute sa clé `monnaie` au monde, avec les pièces du premier jour (les comptes du mois se font hors du tick,
# que cette année joue seul) ; l'argent et l'or, que la frappe attend, ne se façonnent plus : au monde comme dans la
# photographie, sept cellules à mine gardent leur minerai et n'ont plus d'objets. Rien d'autre ne change : la population
# reste 65 270 697.
# Les alliances ajoutent leur clé `alliances` au monde, les sept de 1400, et à chaque guerre la liste de ses alliés,
# vide dans une année sans geste. Rien d'autre ne change, ni dans la photographie : la population reste 65 270 697.
# Le négoce, le prix du grain, la dette et les terres ajoutent leurs clés `negoce`, `marche`, `dettes` et `foncier` au
# monde, et déplacent des pièces : les marchands paient leurs péages et vident ou remplissent les bourses des places
# (`monnaie`). Rien d'autre ne change, ni une cellule, ni la photographie : la population reste 65 270 697.
# Les spécialités des provinces ajoutent à `negoce` la liste `ouverts` des courants qu'elles ouvrent, vide dans une année
# sans geste. Rien d'autre ne change : la population reste 65 270 697.
# L'humeur des vassaux ajoute la clé `vassalite` : ceux qui refusent leurs devoirs gardent leur grain, et les greniers, les
# convois et les cumuls mangé et perdu en route changent avec lui. Aucune cellule ne change : la population reste 65 270 697.
# Les trois ordres ajoutent la clé `ordres` : quatre noblesses y deviennent fidèles, et chacune pose un modificateur de levée,
# que nulle armée ne lit cette année. Rien d'autre ne change : la population reste 65 270 697.
# Les titres et les deux papes ajoutent les clés `empire` et `eglise`, et sept taux d'impôt, ceux des pays qui ne suivent aucun
# pape (`modificateurs`). Le titre d'un roi ou d'un sultan compte pour ses vassaux : plus aucun ne refuse ses devoirs (la clé
# `vassalite` disparaît), et la noblesse est fidèle à six princes de plus (`ordres`, avec leur modificateur de levée). Les deux
# vassaux des Mamelouks qui les refusaient envoient leur grain : trois greniers, des convois et les cumuls mangé et perdu en route
# changent. Aucune cellule ne change : la population reste 65 270 697.
# Le grain partagé entre le bourg et ses champs au mieux-vivre, et les réfugiés de la famine répartis entre les lieux
# d'accueil selon leur nourriture, changent, au 365e tick, la population, les vivres et les reports de 3 812 lieux, 357
# cellules, et avec eux 719 greniers, les convois, le marché, la monnaie, le négoce, la ville dessinée (`cites`,
# `metiers`, `quartiers`, deux de ses modificateurs) et les cumuls mangé et perdu ; dans la photographie, les cellules
# et ces modificateurs. La population passe de 65 270 697 à 65 267 294.
# L'accueil borné (un lieu ne loge pas plus de nouveaux venus par an que ce que disent ses données) retient des gens chez
# eux : au 365e tick, 4 149 lieux de 274 cellules diffèrent par leurs habitants, leurs vivres et leurs reports, et avec
# eux 343 greniers, les convois, le marché, la monnaie, le négoce, la ville dessinée et le cumul mangé. La population passe
# de 65 267 294 à 65 271 928.
EMPREINTES_365 = {
    "linux": ("5bee33fe81eaa1a95da5f6ecc7741c793d07e9cb2533dc100bd1b2da0936dde7",
              "b4f528211ae63b061bbe408e116966b8512b7e9204ff8cf88fd96b99f149faf5"),
}


@pytest.fixture(scope="module")
def donnees():
    return M.charger_donnees()


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


def _paris(monde):
    return monde.attribution_villes.placees["Paris"]


def _hors_du_depart(monde):
    """Les poses du monde, sans ce qu'il porte dès le premier jour : les biens des ateliers d'une ville dessinée, et la taxe que
    garde un prince sans pape."""
    return [p for p in monde.modificateurs if not p.source.startswith(("atelier:", f"{P.SOURCE}:"))]


def _empreintes(monde, ticks):
    # Sans les guerres et les trêves de 1400, que le chargement pose (test_raisons.py) et qu'aucun tick ne change ici.
    document, photographie = monde.to_dict(), build_snapshot_document(monde, 0, ticks)
    for lu in (document, photographie):
        assert lu.pop("guerres") and lu.pop("treves")
    # Ni la famille des maisons, posée de même par le chargement (test_famille.py) : aucun tick ne la change.
    assert document.pop("famille")
    texte = json.dumps(document, sort_keys=True, ensure_ascii=False)
    photo = serialize_snapshot(photographie)
    return hashlib.sha256(texte.encode()).hexdigest(), hashlib.sha256(photo).hexdigest()


def _avec(donnees, **champs):
    """Les données du dépôt, plus une définition d'épreuve."""
    definition = M.Definition(**{"identifiant": "epreuve", "nom": "Épreuve", "portee": "cellule",
                                 "duree_jours": 0, **champs})
    return M.Donnees(donnees.sources, donnees.grandeurs, {**donnees.definitions, "epreuve": definition})


def _masse(monde):
    """Toute la nourriture du monde : paniers des cellules, greniers, convois, mer, et ce qui s'est perdu."""
    cellules = math.fsum(cellule.stocks.get(NOURRITURE, 0.0) for cellule in monde.cells.values())
    greniers = math.fsum(panier.get(NOURRITURE, 0.0) for panier in monde.greniers.values())
    convois = math.fsum(groupe.total for groupe in monde.convois.values())
    return cellules + greniers + convois + monde.stocks_mer.get(NOURRITURE, 0.0) + monde.mange_convois_kg + monde.pertes_kg


def _recoltes_mesurees(monkeypatch):
    """Le grain versé par la récolte, cellule par cellule, tel que le moteur le verse."""
    verse = {}
    original = engine._verser_recolte

    def mesurer(cell, recolte, carte, saison, recoltes, facteurs=None, facteurs_carte=None):
        avant = cell.stocks.get(NOURRITURE, 0.0)
        original(cell, recolte, carte, saison, recoltes, facteurs, facteurs_carte)
        verse[cell.cell_id] = verse.get(cell.cell_id, 0.0) + cell.stocks.get(NOURRITURE, 0.0) - avant

    monkeypatch.setattr(engine, "_verser_recolte", mesurer)
    return verse


# --- Les données -------------------------------------------------------------

def test_les_donnees_disent_les_grandeurs_du_moteur(donnees):
    assert set(donnees.grandeurs) == {"recolte", "prelevement", "natalite", "mortalite", "mort_ordinaire", "departs",
                                      "cout_chantier", "duree_chantier", "levee", "commerce", "siege", "impot", "voyage", "ventes"}
    # La levée et la tenue d'un siège sont lues depuis la guerre (sim/guerre.py), l'impôt depuis les comptes du mois
    # (sim/monnaie.py), le voyage et les ventes depuis les marchands (sim/negoce.py) : le moteur lit toutes les grandeurs
    # déclarées.
    assert {g for g, grandeur in donnees.grandeurs.items() if not grandeur.lue} == set()
    assert set(donnees.sources) == {"batiment", "loi", "idee", "conseiller", "evenement", "jauge", "atelier", "incendie", "maladie", "plan",
                                    "impot", "mission", "ordre", "privilege", "requete", "eglise"}
    moulin = donnees.definitions["moulin"]
    assert (moulin.grandeur, moulin.valeur, moulin.portee, moulin.duree_jours) == ("recolte", 0.10, "cellule", 0)


@pytest.mark.parametrize("champs, motif", [
    ({"grandeur": "nourriture_kg"}, "le moteur ne lit que des taux"),
    ({"kg": 500}, "jamais des kilos"),
    ({"pieces": 3}, "jamais des kilos"),
    ({"valeur": -1}, "−100 %"),
    ({"valeur": True}, "nombre fini"),
    ({"valeur": float("nan")}, "nombre fini"),
    ({"portee": "empire"}, "portee"),
    ({"duree_jours": -3}, "duree_jours"),
])
def test_une_definition_qui_n_est_pas_un_taux_est_refusee(champs, motif):
    with open(M._CHEMIN, "rb") as fichier:
        document = __import__("tomllib").load(fichier)
    document["modificateurs"]["moulin"] = {**document["modificateurs"]["moulin"], **champs}
    with pytest.raises(M.ModificateurInvalide, match=motif):
        M.lire_donnees(document)
    # Contre-épreuve : le document du dépôt passe.
    with open(M._CHEMIN, "rb") as fichier:
        assert M.lire_donnees(__import__("tomllib").load(fichier)).definitions["moulin"]


# --- Les poses ---------------------------------------------------------------

def test_une_pose_sans_source_ou_hors_de_sa_portee_est_refusee(depart, donnees):
    monde = copy.deepcopy(depart)
    paris = _paris(monde)
    for source in (None, "", "moulin", "inconnue:moulin", "batiment:", "batiment: "):
        with pytest.raises(M.ModificateurInvalide, match="source"):
            M.poser(monde, "moulin", source, {"cellule": paris}, donnees)
    with pytest.raises(M.ModificateurInvalide, match="se pose sur un cellule, pas sur un lieu"):
        M.poser(monde, "moulin", "batiment:x", {"lieu": [paris, 0]}, donnees)
    for cible in ({"cellule": -5}, {"cellule": True}, {"lieu": [paris, 999]}, {"pays": "maison-inventee"},
                  {"royaume": 1}, {"cellule": paris, "lieu": [paris, 0]}):
        with pytest.raises(M.ModificateurInvalide, match="cible"):
            M.poser(monde, "moulin", "batiment:x", cible, donnees)
    with pytest.raises(M.ModificateurInvalide, match="inconnu"):
        M.poser(monde, "moulin-inventé", "batiment:x", {"cellule": paris}, donnees)
    non_lue = _avec(donnees, grandeur="epreuve_non_lue", valeur=0.2)
    non_lue = M.Donnees(non_lue.sources, {**non_lue.grandeurs, "epreuve_non_lue": M.Grandeur(
        "epreuve_non_lue", "Épreuve", "une grandeur que le moteur ne lit pas", False, "le moteur ne la lit pas")},
        non_lue.definitions)
    with pytest.raises(M.ModificateurInvalide, match="le moteur ne la lit pas"):
        M.poser(monde, "epreuve", "loi:epreuve", {"cellule": paris}, non_lue)
    assert monde.modificateurs == depart.modificateurs and monde.to_dict() == depart.to_dict()
    pose = M.poser(monde, "moulin", "batiment:moulin-1", {"cellule": paris}, donnees)
    assert [p for p in monde.modificateurs if p not in depart.modificateurs] == [pose] and pose.debut == 0 and pose.fin is None
    assert monde.to_dict()["modificateurs"] == [p.en_document() for p in monde.modificateurs]


def test_les_valeurs_s_additionnent_dans_un_ordre_fixe(depart, donnees):
    monde = copy.deepcopy(depart)
    paris = _paris(monde)
    bourg = monde.cells[paris].lieux[0]
    maitre = bourg.maitre
    pays = _avec(donnees, grandeur="recolte", valeur=-0.25, portee="pays")
    lieu = M.Donnees(pays.sources, pays.grandeurs, {**pays.definitions, "champ": M.Definition(
        "champ", "Champ d'épreuve", "recolte", 0.05, "lieu", 0)})
    poses = [("moulin", "batiment:b", {"cellule": paris}), ("epreuve", "evenement:famine", {"pays": maitre}),
             ("champ", "idee:a", {"lieu": [paris, 0]}), ("moulin", "batiment:a", {"cellule": paris})]
    details = []
    for ordre in (poses, poses[::-1], poses[1:] + poses[:1]):
        essai = copy.deepcopy(depart)
        for identifiant, source, cible in ordre:
            M.poser(essai, identifiant, source, cible, lieu)
        details.append(M.detail(essai, paris, 0))
        assert M.facteurs_du_monde(essai)["recolte"][(paris, 0)] == 1 + math.fsum((0.10, 0.10, -0.25, 0.05))
        assert M.facteur(essai, "recolte", paris, 0) == M.facteurs_du_monde(essai)["recolte"][(paris, 0)]
    assert details[0] == details[1] == details[2]
    lignes = details[0]["recolte"]["lignes"]
    assert [ligne["cible"] for ligne in lignes] == [{"pays": maitre}, {"cellule": paris}, {"cellule": paris},
                                                    {"lieu": [paris, 0]}]
    assert [ligne["source"] for ligne in lignes[1:3]] == ["batiment:a", "batiment:b"]
    assert details[0]["recolte"]["total"] == pytest.approx(0.0)
    # Le modificateur du pays touche les lieux de son maître, et ceux-là seuls.
    facteurs = M.facteurs_du_monde(essai)["recolte"]
    champs = [l for l in essai.cells[paris].lieux if l.rang != 0]
    assert champs
    for l in champs:
        assert facteurs[(paris, l.rang)] == pytest.approx(0.95 if l.maitre == maitre else 1.20)
    livres = M.facteurs_du_monde(depart)["recolte"]
    ailleurs = [(cid, l.rang) for cid, cell in essai.cells.items() if cid != paris for l in cell.lieux
                if (cid, l.rang) not in livres]
    assert ailleurs and all((cle in facteurs) == (essai.cells[cle[0]].lieux[cle[1]].maitre == maitre)
                            for cle in ailleurs)
    assert livres and all(facteurs[cle] == facteur for cle, facteur in livres.items())
    assert M.facteur(essai, "natalite", paris, 0) == 1.0 and "natalite" not in M.facteurs_du_monde(essai)


def _additionnes(monde) -> dict:
    """grandeur → {lieu → facteur} : chaque pose ajoutée à chaque lieu que sa cible touche, une à une, sans rien garder."""
    tenus, valeurs = M._tenus(monde, monde.modificateurs), {}
    for pose in monde.modificateurs:
        for lieu in M._lieux_touches(monde, pose.cible, tenus):
            valeurs.setdefault(pose.grandeur, {}).setdefault(lieu, []).append(pose.valeur)
    return {grandeur: {lieu: 1 + math.fsum(siennes) for lieu, siennes in par_lieu.items()} for grandeur, par_lieu in valeurs.items()}


def test_les_facteurs_gardes_se_refont_des_qu_une_pose_ou_un_maitre_change(depart, donnees):
    monde = copy.deepcopy(depart)
    paris = _paris(monde)
    maitre, autre = monde.cells[paris].lieux[0].maitre, "grande-12"
    assert maitre != autre
    pays = _avec(donnees, grandeur="recolte", valeur=-0.25, portee="pays")

    def lus():
        facteurs = M.facteurs_du_monde(monde)
        assert facteurs == _additionnes(monde), "le monde garde des facteurs périmés"
        return facteurs.get("recolte", {})

    avant = lus()
    assert lus() is avant and M.facteurs_du_monde(monde, grandeurs=("recolte",)) == {"recolte": avant}
    assert M.facteurs_du_monde(monde, grandeurs=("siege",)) == {}
    M.poser(monde, "epreuve", "evenement:famine", {"pays": maitre}, pays)
    assert lus()[paris, 0] == 0.75
    ecrire_maitre(monde.cells[paris].lieux[0], autre)
    assert (paris, 0) not in lus()
    M.retirer(monde, "evenement:famine")
    assert lus() == avant


SAVOIE, FRANCE = "grande-12", "grande-3"


def _lieux_du_pays(monde, garder):
    """Les lieux du pays de la Savoie que `garder` retient, lus en descendant du suzerain vers ses vassaux."""
    pays = pays_du_registre(index_des_maisons(monde), SAVOIE)
    return {(cid, lieu.rang) for cid, cellule in monde.cells.items() for lieu in cellule.lieux
            if lieu.maitre in pays and garder(lieu)}


@pytest.mark.parametrize("portee, garder", [
    ("pays", lambda lieu: lieu.maitre == SAVOIE), ("royaume", lambda lieu: True), ("bourgs", lambda lieu: lieu.rang == 0),
    ("fiefs", lambda lieu: lieu.maitre != SAVOIE)])
def test_un_royaume_ses_bourgs_et_ses_fiefs_se_touchent_chacun_a_part(depart, donnees, portee, garder):
    monde = copy.deepcopy(depart)
    M.poser(monde, "epreuve", "loi:epreuve", {portee: SAVOIE}, _avec(donnees, grandeur="ventes", valeur=0.5, portee=portee))
    touches, attendus = M.facteurs_du_monde(monde).get("ventes", {}), _lieux_du_pays(monde, garder)
    assert len(attendus) > 1 and set(touches) == attendus and set(touches.values()) == {1.5}
    # Le détail d'un lieu et le document servi disent la même cible que le facteur.
    cid, rang = min(attendus)
    assert [ligne["cible"] for ligne in M.detail(monde, cid, rang)["ventes"]["lignes"]] == [{portee: SAVOIE}]
    assert {(l["cell_id"], l["rang"]) for l in M.document_des_modificateurs(monde)["lieux"] if "ventes" in l["grandeurs"]} == attendus


def test_un_lieu_que_plusieurs_cibles_touchent_les_additionne_toutes(depart, donnees):
    """Une somme sert à tous les lieux que les mêmes cibles touchent : elle vaut toujours celle qu'on fait pose par pose, et le
    facteur d'un lieu, lu seul, celui de la table."""
    monde = copy.deepcopy(depart)
    vassal = next(m.id for m in monde.maisons if m.suzerain == SAVOIE and any(
        lieu.maitre == m.id and lieu.rang == 0 for cellule in monde.cells.values() for lieu in cellule.lieux))
    cid = next(cid for cid, cellule in monde.cells.items() if cellule.lieux[0].maitre == vassal)
    pays = {(c, lieu.rang) for c, cellule in monde.cells.items() for lieu in cellule.lieux
            if lieu.maitre in pays_du_registre(index_des_maisons(monde), SAVOIE)}

    def juger():
        attendus = _additionnes(monde)
        assert M.facteurs_du_monde(monde) == attendus
        for grandeur, table in attendus.items():
            for c, cellule in monde.cells.items():
                for lieu in cellule.lieux:
                    assert M.facteur(monde, grandeur, c, lieu.rang) == table.get((c, lieu.rang), 1.0), (grandeur, c, lieu.rang)
        return attendus

    poses = [("royaume", SAVOIE, 0.1), ("bourgs", SAVOIE, 0.03), ("fiefs", SAVOIE, -0.07), ("pays", SAVOIE, 0.2), ("pays", vassal, 0.011),
             ("pays", FRANCE, 0.4), ("fiefs", FRANCE, 0.5), ("royaume", vassal, 0.9), ("cellule", cid, 0.0013), ("lieu", [cid, 0], 0.00017)]
    for rang, (portee, cible, valeur) in enumerate(poses):
        M.poser(monde, "epreuve", f"loi:{rang}", {portee: cible}, _avec(donnees, grandeur="ventes", valeur=valeur, portee=portee))
    ventes = juger()["ventes"]
    # Le bourg du vassal porte son royaume, ses bourgs, ses fiefs, sa maison, sa cellule et le lieu ; un vassal n'est la tête de rien.
    assert ventes[cid, 0] == 1 + math.fsum((0.1, 0.03, -0.07, 0.011, 0.0013, 0.00017))
    assert len({ventes[lieu] for lieu in pays}) > 5 and len(pays) > 20, "échantillon trop pauvre"
    ecrire_maitre(monde.cells[cid].lieux[0], SAVOIE)
    assert juger()["ventes"][cid, 0] == 1 + math.fsum((0.1, 0.03, 0.2, 0.0013, 0.00017))
    ecrire_maitre(monde.cells[cid].lieux[0], None)
    assert juger()["ventes"][cid, 0] == 1 + math.fsum((0.0013, 0.00017))
    monde.maisons = [dataclasses.replace(m, suzerain=FRANCE) if m.id == vassal else m for m in monde.maisons]
    juger()


def test_une_pose_ne_refait_que_les_facteurs_de_sa_grandeur(depart, donnees):
    monde = copy.deepcopy(depart)
    for grandeur in ("ventes", "voyage"):
        M.poser(monde, "epreuve", f"loi:{grandeur}", {"royaume": SAVOIE}, _avec(donnees, grandeur=grandeur, valeur=0.1, portee="royaume"))
    avant = M.facteurs_du_monde(monde)
    M.poser(monde, "epreuve", "loi:encore", {"royaume": SAVOIE}, _avec(donnees, grandeur="ventes", valeur=0.2, portee="royaume"))
    apres = M.facteurs_du_monde(monde)
    assert apres["voyage"] is avant["voyage"] and apres["recolte"] is avant["recolte"] and apres["ventes"] != avant["ventes"]
    # Des poses remplacées par les mêmes taux n'y changent rien non plus.
    monde.modificateurs = [dataclasses.replace(p, debut=p.debut + 1) for p in monde.modificateurs]
    assert all(M.facteurs_du_monde(monde)[g] is table for g, table in apres.items())


def test_un_vassal_qui_change_de_maitre_emporte_ses_lieux(depart, donnees):
    monde = copy.deepcopy(depart)
    for portee in ("royaume", "fiefs"):
        M.poser(monde, "epreuve", f"loi:{portee}", {portee: SAVOIE}, _avec(donnees, grandeur="ventes", valeur=0.1, portee=portee))
    parti = next(m.id for m in monde.maisons if m.suzerain == SAVOIE and any(
        lieu.maitre == m.id for cellule in monde.cells.values() for lieu in cellule.lieux))
    siens = {(cid, lieu.rang) for cid, cellule in monde.cells.items() for lieu in cellule.lieux if lieu.maitre == parti}
    avant = M.facteurs_du_monde(monde)["ventes"]
    assert siens and all(avant[cle] == pytest.approx(1.2) for cle in siens)
    monde.maisons = [dataclasses.replace(m, suzerain=FRANCE) if m.id == parti else m for m in monde.maisons]
    apres = M.facteurs_du_monde(monde)["ventes"]
    assert set(avant) - set(apres) == siens and all(apres[cle] == avant[cle] for cle in apres)


def test_une_pose_datee_expire_et_une_source_se_retire(depart, donnees):
    monde = copy.deepcopy(depart)
    paris = _paris(monde)
    famine = _avec(donnees, grandeur="natalite", valeur=-0.5, duree_jours=10)
    M.poser(monde, "epreuve", "evenement:famine", {"cellule": paris}, famine)
    M.poser(monde, "moulin", "batiment:moulin-1", {"cellule": paris}, famine)
    rng = random.Random(0)
    def de_paris():
        return {grandeur for grandeur, facteurs in monde.facteurs_du_tick.items() if any(cid == paris for cid, _ in facteurs)}
    # Paris porte aussi, tous les jours, la taxe de la France : elle ne suit aucun pape.
    for numero in range(10):
        engine.tick(monde, rng, numero)
        assert len(_hors_du_depart(monde)) == 2 and de_paris() == {"natalite", "recolte", "impot"}
    engine.tick(monde, rng, 10)
    assert [p.identifiant for p in _hors_du_depart(monde)] == ["moulin"]
    assert "natalite" not in monde.facteurs_du_tick and de_paris() == {"recolte", "impot"}
    assert M.retirer(monde, "batiment:moulin-1") == 1 and _hors_du_depart(monde) == []
    engine.tick(monde, rng, 11)
    assert de_paris() == {"impot"} and "modificateurs" in monde.to_dict()
    # Le registre vide ne laisse pas de clé.
    for source in {p.source for p in monde.modificateurs}:
        M.retirer(monde, source)
    assert M.facteurs_du_monde(monde) == {} and "modificateurs" not in monde.to_dict()


# --- La preuve : hors des poses, rien ne change ; avec, de vrais kilos ---------------

def _provinces_des_ordres(monde) -> set:
    """Les provinces où l'état d'un ordre change un taux ce jour-là, lues sur les états et sur le registre."""
    fiches, regles, touchees = index_des_maisons(monde), O.charger_regles(), set()
    for cid, cellule in monde.cells.items():
        for lieu in cellule.lieux:
            tete = None if lieu.maitre is None else tete_du_pays(fiches, lieu.maitre)
            la = {"royaume"} | ({"bourgs"} if lieu.rang == 0 else set()) | ({"fiefs"} if lieu.maitre != tete else set())
            if any(la & set(regles.ordres[ordre].etats[etat].effets.modificateurs)
                   for ordre, (etat, _depuis) in monde.ordres.etats.get(tete, {}).items()):
                touchees.add(cid)
    return touchees


def _provinces_sans_pape(monde) -> tuple:
    """Les pays qui ne reconnaissent aucun pape, dont le prince garde les taxes, et leurs provinces."""
    fiches, neutres = index_des_maisons(monde), {maison for maison, pape in monde.eglise.obediences.items() if pape == P.NEUTRE}
    return neutres, {cid for cid, cellule in monde.cells.items() for lieu in cellule.lieux
                     if lieu.maitre is not None and tete_du_pays(fiches, lieu.maitre) in neutres}


def test_une_annee_ne_porte_que_ce_qui_arrive_a_une_ville_dessinee_et_ce_que_font_les_ordres_et_les_papes(monkeypatch):
    # La famine pose un modificateur au lieu affamé, une ville affamée garde sa réserve, et une requête restée sans réponse
    # a la sienne : cette année se joue sans elles, pour ne voir que ce que le monde pose de lui-même.
    couper_la_famine(monkeypatch)
    garder_le_commerce_d_avant(monkeypatch)
    monkeypatch.setattr(R, "ouvrir", lambda _lecture: None)
    monde, rng = World.charger(0), random.Random(0)
    for numero in range(c.CALENDAR_DAYS_PER_YEAR):
        engine.tick(monde, rng, numero)
        des_ordres, (neutres, sans_pape) = _provinces_des_ordres(monde), _provinces_sans_pape(monde)
        assert {cid for facteurs in monde.facteurs_du_tick.values() for cid, _ in facteurs} == set(monde.metiers) | des_ordres | sans_pape
    # Un ordre fidèle, mécontent ou en colère pose les taux de son pays : ceux de son état, et rien de plus.
    par_les_ordres = [p for p in monde.modificateurs if p.source.startswith(f"{O.SOURCE}:")]
    assert des_ordres - set(monde.metiers) and {p.source for p in par_les_ordres} == {
        f"{O.SOURCE}:{ordre}:{maison}" for maison, lus in monde.ordres.etats.items() for ordre in lus}
    # Un prince sans pape garde les taxes que le sien levait, et rien d'autre.
    par_l_eglise = [p for p in monde.modificateurs if p.source.startswith(f"{P.SOURCE}:")]
    assert neutres and sorted((p.source, p.grandeur, p.cible) for p in par_l_eglise) == sorted((f"{P.SOURCE}:{m}", "impot", ("royaume", m)) for m in neutres)
    # Ses biens, ses maisons brûlées, ses feux, ses fièvres et ses chemins : rien ailleurs, et rien d'autre.
    de_la_ville = [p for p in monde.modificateurs if p not in par_les_ordres and p not in par_l_eglise]
    assert de_la_ville and all(p.cible[0] == "lieu" and p.cible[1] in monde.metiers for p in de_la_ville)
    assert {p.source.split(":")[0] for p in de_la_ville} <= {"atelier", "batiment", "incendie", "maladie", "plan"}
    assert [cid for cid, etat in monde.quartiers.items() if etat.incendies] == list(monde.metiers)
    if sys.platform not in EMPREINTES_365:
        # Les flottants de la trigonométrie diffèrent d'un système à l'autre, et seule la CI (Linux) tient
        # la référence à jour : ailleurs, l'année a tourné, mais rien ne compare ses octets.
        pytest.skip(f"empreintes mesurées pour {', '.join(sorted(EMPREINTES_365))} seulement : la CI les juge")
    assert _empreintes(monde, c.CALENDAR_DAYS_PER_YEAR) == EMPREINTES_365[sys.platform]


def test_un_moulin_recolte_dix_pour_cent_de_vrais_kilos_en_plus(depart, donnees, monkeypatch):
    temoin, moulin = copy.deepcopy(depart), copy.deepcopy(depart)
    paris = _paris(temoin)
    M.poser(moulin, "moulin", "batiment:moulin-de-paris", {"cellule": paris}, donnees)
    masses = {}
    verses = {}
    for nom, monde in (("temoin", temoin), ("moulin", moulin)):
        with monkeypatch.context() as ctx:
            verses[nom] = _recoltes_mesurees(ctx)
            masses[nom] = (_masse(monde), None)
            engine.tick(monde, random.Random(0), 0)
            masses[nom] = (masses[nom][0], _masse(monde))
    # Exactement 10 % de grain récolté en plus à Paris ; rien ailleurs.
    assert verses["moulin"][paris] == pytest.approx(verses["temoin"][paris] * 1.10, rel=1e-12)
    autres = [cid for cid in verses["temoin"] if cid != paris]
    assert autres and all(verses["moulin"][cid] == verses["temoin"][cid] for cid in autres)
    # Ces kilos sont dans le monde, et rien d'autre : stocks, convois, greniers, pertes.
    en_plus = verses["moulin"][paris] - verses["temoin"][paris]
    assert en_plus > 0
    gain = (masses["moulin"][1] - masses["moulin"][0]) - (masses["temoin"][1] - masses["temoin"][0])
    assert gain == pytest.approx(en_plus, rel=1e-9)
    # Les lieux font la cellule, au kilo près.
    cellule = moulin.cells[paris]
    assert math.fsum(l.stocks.get(NOURRITURE, 0.0) for l in cellule.lieux) == pytest.approx(
        cellule.stocks[NOURRITURE], rel=1e-12)
    # Le prélèvement porte la récolte en plus : les convois de Paris en chargent davantage.
    assert math.fsum(g.total for g in moulin.convois.values()) > math.fsum(g.total for g in temoin.convois.values())


def test_un_modificateur_qui_creerait_des_kilos_rompt_la_conservation(depart, donnees, monkeypatch):
    """Contre-épreuve : 10 % ajoutés au panier sans passer par la récolte se voient au bilan."""
    temoin, faux = copy.deepcopy(depart), copy.deepcopy(depart)
    paris = _paris(temoin)
    verses = {}
    bilans = {}
    for nom, monde in (("temoin", temoin), ("faux", faux)):
        with monkeypatch.context() as ctx:
            verses[nom] = _recoltes_mesurees(ctx)
            avant = _masse(monde)
            if nom == "faux":
                cellule = monde.cells[paris]
                cree = cellule.stocks[NOURRITURE] * 0.10
                cellule.stocks[NOURRITURE] += cree
                cellule.lieux[0].stocks[NOURRITURE] += cree
            engine.tick(monde, random.Random(0), 0)
            bilans[nom] = _masse(monde) - avant
    en_plus = verses["faux"][paris] - verses["temoin"][paris]
    with pytest.raises(AssertionError):
        assert bilans["faux"] - bilans["temoin"] == pytest.approx(en_plus, rel=1e-9, abs=1e-6)


# --- Chaque grandeur lue -------------------------------------------------------

def _deux_mondes(depart, donnees, grandeur, valeur, cible_de, portee="cellule"):
    temoin, modifie = copy.deepcopy(depart), copy.deepcopy(depart)
    epreuve = _avec(donnees, grandeur=grandeur, valeur=valeur, portee=portee)
    M.poser(modifie, "epreuve", "loi:epreuve", cible_de(modifie), epreuve)
    return temoin, modifie


def _jouer(monde, ticks):
    rng = random.Random(0)
    for numero in range(ticks):
        engine.tick(monde, rng, numero)


def test_prelevement_d_un_pays(depart, donnees):
    maitre = depart.cells[_paris(depart)].lieux[0].maitre
    temoin, modifie = _deux_mondes(depart, donnees, "prelevement", 0.5, lambda m: {"pays": maitre}, "pays")
    _jouer(temoin, 1)
    _jouer(modifie, 1)
    i = list(temoin.routes_des_lieux.noms).index(maitre)
    jour_t, jour_m = temoin.flux.jours[0], modifie.flux.jours[0]
    assert jour_m.preleve[i] == pytest.approx(jour_t.preleve[i] * 1.5, rel=1e-9)
    autres = [k for k in range(len(jour_t.preleve)) if k != i]
    assert all(jour_m.preleve[k] == jour_t.preleve[k] for k in autres)
    # Jamais plus que la récolte : un prélèvement à +10 000 % prend toute la récolte, pas plus.
    gourmand = copy.deepcopy(depart)
    M.poser(gourmand, "epreuve", "loi:dime", {"pays": maitre},
            _avec(donnees, grandeur="prelevement", valeur=100.0, portee="pays"))
    _jouer(gourmand, 1)
    recoltes = gourmand.flux.jours[0].recoltes
    tenus = [cle for cle, route in gourmand.routes_des_lieux.items() if route.maitre == maitre]
    assert gourmand.flux.jours[0].preleve[i] == pytest.approx(math.fsum(recoltes[cid][rang] for cid, rang in tenus))


def test_natalite_et_mortalite_d_une_cellule(depart, donnees):
    paris = _paris(depart)
    temoin, modifie = _deux_mondes(depart, donnees, "natalite", 1.0, lambda m: {"cellule": paris})
    _jouer(temoin, 20)
    _jouer(modifie, 20)
    assert modifie.cells[paris].population > temoin.cells[paris].population
    # La mortalité : une cellule sans vivres, plus de morts de faim avec +100 %.
    affame = copy.deepcopy(depart)
    for lieu in affame.cells[paris].lieux:
        lieu.stocks[NOURRITURE] = 0.0
    affame.cells[paris].stocks[NOURRITURE] = 0.0
    temoin, modifie = _deux_mondes(affame, donnees, "mortalite", 1.0, lambda m: {"cellule": paris})
    _jouer(temoin, 10)
    _jouer(modifie, 10)
    morts_t = affame.cells[paris].population - temoin.cells[paris].population
    morts_m = affame.cells[paris].population - modifie.cells[paris].population
    assert morts_t > 0 and morts_m > morts_t


def test_departs_d_un_lieu(depart, donnees):
    paris = _paris(depart)
    vide = copy.deepcopy(depart)
    # Un champ de Paris sans grain, à côté d'un bourg qui n'en a pas à lui rendre et d'autres champs pleins : ses foyers
    # partent vers le mieux-vivre.
    cellule = vide.cells[paris]
    for lieu in cellule.lieux[:2]:
        cellule.stocks[NOURRITURE] -= lieu.stocks[NOURRITURE]
        lieu.stocks[NOURRITURE] = 0.0
    temoin, modifie = _deux_mondes(vide, donnees, "departs", -0.5, lambda m: {"lieu": [paris, 1]}, "lieu")
    # Les départs sont une fraction annuelle : de ce champ, un foyer entier ne part pas
    # chaque jour, le reste attend au report. Dix jours, sommés, en font partir assez pour
    # que la moitié se voie. Plus de départs buteraient sur ce que le champ d'arrivée peut loger.
    jours = 10
    _jouer(temoin, jours)
    _jouer(modifie, jours)
    partis_t = sum(jour.partis.get((paris, 1), 0) for jour in temoin.flux.jours.values())
    partis_m = sum(jour.partis.get((paris, 1), 0) for jour in modifie.flux.jours.values())
    assert len(temoin.flux.jours) == len(modifie.flux.jours) == jours
    assert partis_t > partis_m > 0


def test_cout_et_duree_d_un_chantier_et_l_ia_les_lit(donnees):
    from sim import programme_ia
    from sim.tests.test_programme_ia import _monter
    monde, maisons = _monter()
    proposition = next(p for p in (programme_ia.proposer_route_vers_le_champ(monde, m, []) for m in maisons) if p)
    cid = proposition["intention"]["cell"]
    base_journees, base_cout = proposition["raison"]["journees"], proposition["raison"]["cout_kg"]
    assert base_cout == base_journees * c.SALAIRE_JOURNEE_KG
    chantier = _avec(donnees, grandeur="cout_chantier", valeur=1.0, portee="lieu")
    M.poser(monde, "epreuve", "loi:corvee", {"lieu": [cid, 0]}, chantier)
    duree = M.Donnees(chantier.sources, chantier.grandeurs, {**chantier.definitions, "lent": M.Definition(
        "lent", "Chantier lent", "duree_chantier", 0.5, "lieu", 0)})
    M.poser(monde, "lent", "evenement:pluies", {"lieu": [cid, 0]}, duree)
    assert chantiers.salaire_journee_kg(monde, cid) == c.SALAIRE_JOURNEE_KG * 2
    assert M.ajuster_journees(monde, cid, base_journees) == math.ceil(base_journees * 1.5)
    # L'IA lit les mêmes : sa route coûte et dure ce que le joueur paierait.
    modifiee = next(p for p in (programme_ia.proposer_route_vers_le_champ(monde, m, []) for m in maisons)
                    if p and p["intention"]["cell"] == cid)
    assert modifiee["raison"]["journees"] == math.ceil(base_journees * 1.5)
    assert modifiee["raison"]["cout_kg"] == modifiee["raison"]["journees"] * c.SALAIRE_JOURNEE_KG * 2


def test_commerce_d_une_cellule(depart, donnees):
    paris = _paris(depart)
    monde = copy.deepcopy(depart)
    monde.facteurs_du_tick = M.facteurs_du_monde(monde)
    index = engine._index_aretes(monde)
    avant = engine._capacites_aretes(monde, index)
    M.poser(monde, "epreuve", "batiment:foire", {"cellule": paris},
            _avec(donnees, grandeur="commerce", valeur=1.0, portee="cellule"))
    monde.facteurs_du_tick = M.facteurs_du_monde(monde)
    apres = engine._capacites_aretes(monde, index)
    touchees = [cle for cle in avant if paris in cle]
    assert touchees and all(apres[cle] == pytest.approx(avant[cle] * 2) for cle in touchees)
    assert all(apres[cle] == avant[cle] for cle in avant if paris not in cle)
    a, b = touchees[0]
    assert engine._capacite_transport_arete_kg(monde, a, b) == pytest.approx(
        engine._capacite_transport_arete_kg(depart, a, b) * 2)


# --- Ce que le joueur en voit -------------------------------------------------

def test_le_service_et_la_photographie_servent_le_detail(depart, donnees):
    from sim.service import ServeurMonde
    monde = copy.deepcopy(depart)
    nu = copy.deepcopy(depart)
    nu.modificateurs = []
    assert "modificateurs" not in build_snapshot_document(nu, 0, 0)
    # L'Angleterre suit un pape : Londres ne porte rien avant son moulin.
    londres = monde.attribution_villes.placees["Londres"]
    livre = build_snapshot_document(monde, 0, 0)["modificateurs"]
    assert londres not in {l["cell_id"] for l in livre["lieux"]}
    M.poser(monde, "moulin", "batiment:moulin-de-londres", {"cellule": londres}, donnees)
    photo = build_snapshot_document(monde, 0, 0)["modificateurs"]
    assert [p["source"] for p in photo["poses"] if p not in livre["poses"]] == ["batiment:moulin-de-londres"]
    lieu0 = next(l for l in photo["lieux"] if (l["cell_id"], l["rang"]) == (londres, 0))
    assert lieu0["grandeurs"]["recolte"]["facteur"] == pytest.approx(1.10)
    assert len(photo["lieux"]) == len(livre["lieux"]) + len(monde.cells[londres].lieux)
    with ServeurMonde(("127.0.0.1", 0), 0, 0) as serveur:
        avant = json.loads(serveur._construire_etat(0, -1).modificateurs.octets())
        assert avant["poses"] == livre["poses"] and avant["lieux"] == livre["lieux"] and avant["tick"] == 0
        assert {l["cell_id"] for l in avant["lieux"]} == set(serveur.world.metiers) | _provinces_sans_pape(serveur.world)[1]
        M.poser(serveur.world, "moulin", "batiment:moulin-de-londres", {"cellule": londres}, donnees)
        servi = json.loads(serveur._construire_etat(0, -1).modificateurs.octets())
        assert servi["poses"] == photo["poses"] and servi["lieux"] == photo["lieux"]


def test_le_detail_ne_nait_qu_a_sa_premiere_lecture_et_dit_le_jour_publie(donnees, monkeypatch):
    """Le détail coûte d'autant plus que les princes bâtissent : le jour ne le paie que si quelqu'un le lit."""
    from sim import service
    faits, faire = [], service.document_des_modificateurs
    monkeypatch.setattr(service, "document_des_modificateurs", lambda monde: faits.append(monde.ticks_ecoules) or faire(monde))
    with service.ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True) as serveur:
        etat = serveur.jouer_un_tick()
        assert faits == []
        attendu = json.loads(service._serialiser(faire(serveur.world) | {"date": etat.date}))
        # Le monde change après la publication, le document reste celui du jour publié.
        M.poser(serveur.world, "moulin", "batiment:apres", {"cellule": _paris(serveur.world)}, donnees)
        serveur.releve.append({"apres": True})
        assert json.loads(etat.modificateurs.octets()) == attendu and attendu["poses"]
        assert etat.modificateurs.octets() is etat.modificateurs.octets() and faits == [etat.tick]
        assert {"apres": True} not in json.loads(etat.ia.octets())["releve"]


@pytest.mark.parametrize("portee", ["pays", "royaume", "bourgs", "fiefs"])
def test_le_service_dit_les_terres_d_un_royaume_du_jour_publie(donnees, portee):
    """Le registre dit où finit un royaume : le document lu plus tard garde celui du jour publié."""
    from sim.service import ServeurMonde
    with ServeurMonde(("127.0.0.1", 0), 0, 0) as serveur:
        monde = serveur.world
        M.poser(monde, "epreuve", "loi:epreuve", {portee: SAVOIE}, _avec(donnees, grandeur="ventes", valeur=0.5, portee=portee))
        voulus = {(l["cell_id"], l["rang"]) for l in M.document_des_modificateurs(monde)["lieux"] if "ventes" in l["grandeurs"]}
        etat = serveur._construire_etat(0, -1)
        monde.maisons = [dataclasses.replace(m, suzerain=FRANCE) if m.suzerain == SAVOIE else m for m in monde.maisons]
        servis = {(l["cell_id"], l["rang"]) for l in json.loads(etat.modificateurs.octets())["lieux"] if "ventes" in l["grandeurs"]}
    assert servis == voulus and len(voulus) > 1


# --- Les mots et le reste de l'infobulle ------------------------------------

def test_le_document_dit_le_nom_de_la_grandeur_le_mot_de_la_source_et_le_reste(depart, donnees):
    from sim.service import ServeurMonde
    with ServeurMonde(("127.0.0.1", 0), 0, 0) as serveur:
        paris = _paris(serveur.world)
        M.poser(serveur.world, "moulin", "batiment:moulin-de-paris", {"cellule": paris}, donnees)
        servi = json.loads(serveur._construire_etat(0, -1).modificateurs.octets())
    bourg = next(l for l in servi["lieux"] if (l["cell_id"], l["rang"]) == (paris, 0))
    recolte = bourg["grandeurs"]["recolte"]
    assert recolte["nom"] == "Récolte" == donnees.grandeurs["recolte"].nom
    assert [(l["source_dite"], l["reste_jours"]) for l in recolte["lignes"]] == [("bâtiment", None)]
    # Le détail du registre reste tel quel : les trois champs ne sont que dans le document servi.
    brut = M.detail(serveur.world, paris, 0)["recolte"]
    assert set(brut) == {"lignes", "total", "facteur"} and "source_dite" not in brut["lignes"][0]
    assert "source_dite" not in serveur.world.modificateurs[0].en_document()


def test_le_reste_d_une_pose_datee_se_compte_depuis_le_tick_publie(depart, donnees):
    monde = copy.deepcopy(depart)
    paris = _paris(monde)
    famine = _avec(donnees, grandeur="natalite", valeur=-0.5, duree_jours=90)
    M.poser(monde, "epreuve", "evenement:famine", {"cellule": paris}, famine)

    def reste():
        bourg = next(l for l in M.document_des_modificateurs(monde)["lieux"] if (l["cell_id"], l["rang"]) == (paris, 0))
        return bourg["grandeurs"]["natalite"]["lignes"][0]["reste_jours"]

    pose, = _hors_du_depart(monde)
    assert reste() == 90
    engine.tick(monde, random.Random(0), 0)
    assert monde.ticks_ecoules == 1 and reste() == 89
    # Contre-épreuve : un reste compté depuis `debut` donne 90 au second tick, et le cas échoue.
    depuis_le_debut = (pose.fin - pose.debut) * c.TICK_DURATION_DAYS
    with pytest.raises(AssertionError):
        assert depuis_le_debut == reste()


def test_un_mot_de_source_manquant_ou_en_trop_est_refuse():
    with open(M._CHEMIN, "rb") as fichier:
        document = __import__("tomllib").load(fichier)
    assert set(M.lire_mots_des_sources(document)) == set(document["sources"])
    assert M.charger_mots_des_sources()["jauge"] == "jauge du pays"
    sans = {**document, "mots_des_sources": {k: v for k, v in document["mots_des_sources"].items() if k != "jauge"}}
    avec = {**document, "mots_des_sources": {**document["mots_des_sources"], "decret": "décret"}}
    vide = {**document, "mots_des_sources": {**document["mots_des_sources"], "loi": " "}}
    for lecture in (M.lire_mots_des_sources, M.lire_donnees):
        with pytest.raises(M.ModificateurInvalide, match="jauge"):
            lecture(sans)
        with pytest.raises(M.ModificateurInvalide, match="decret"):
            lecture(avec)
        with pytest.raises(M.ModificateurInvalide, match="loi"):
            lecture(vide)
    # Contre-épreuve : le document du dépôt passe.
    assert M.lire_donnees(document).definitions["moulin"]


# --- L'amorçage de la photo --------------------------------------------------

def _amorcer_paris_cinq_poses(monkeypatch):
    """`World.charger` rend Paris avec cinq poses : un moulin, trois jauges de sa maison, une épreuve datée.

    Un banc d'essai de l'infobulle, pas le monde : la capture lance le service ainsi.
    """
    from sim import jauges
    original = World.charger

    def charger(cls, rng_seed=0, carte_doc=None):
        monde = original(rng_seed, carte_doc)
        paris = _paris(monde)
        maison = next(l for l in monde.cells[paris].lieux if l.rang == 0).maitre
        donnees = M.charger_donnees()
        M.poser(monde, "moulin", "batiment:moulin-paris", {"cellule": paris}, donnees)
        regles = jauges.charger_regles()
        monde.jauges[maison] = {**jauges.etat_initial(regles), "concorde": -2, "droit": 40, "renom": 20}
        jauges.poser_les_modificateurs(monde, regles)
        epreuve = M.Definition("epreuve-de-l-infobulle", "Épreuve de l'infobulle", "natalite", -0.05, "lieu", 90)
        M.poser(monde, "epreuve-de-l-infobulle", "evenement:epreuve-de-l-infobulle", {"lieu": [paris, 0]},
                M.Donnees(donnees.sources, donnees.grandeurs, {**donnees.definitions, epreuve.identifiant: epreuve}))
        return monde

    monkeypatch.setattr(World, "charger", classmethod(charger))


def _servir_trente_ticks():
    """Le service à l'arrêt, poussé de 30 ticks : (monde servi, document de /modificateurs)."""
    import threading
    from urllib.request import Request, urlopen
    from sim.service import ServeurMonde
    serveur = ServeurMonde(("127.0.0.1", 0), 0, 0)
    fil = threading.Thread(target=serveur.serve_forever)
    fil.start()
    try:
        def requete(chemin, methode="GET"):
            with urlopen(Request(f"http://127.0.0.1:{serveur.server_port}{chemin}", method=methode)) as reponse:
                return json.loads(reponse.read())
        requete("/tick?n=30", "POST")
        return serveur.world, requete("/modificateurs")
    finally:
        serveur.shutdown()
        fil.join()
        serveur.server_close()


def test_l_amorcage_sert_paris_et_ses_cinq_poses(monkeypatch):
    def du_bourg(monde, servi):
        paris = _paris(monde)
        bourg = next(l for l in servi["lieux"] if (l["cell_id"], l["rang"]) == (paris, 0))
        return bourg, [(grandeur, ligne["nom"], ligne["valeur"], ligne["source_dite"], ligne["reste_jours"])
                       for grandeur, detail in bourg["grandeurs"].items() for ligne in detail["lignes"]]

    with monkeypatch.context() as amorce:
        _amorcer_paris_cinq_poses(amorce)
        monde, servi = _servir_trente_ticks()
    assert servi["tick"] == 30
    bourg, lignes = du_bourg(monde, servi)
    # La taxe que garde un prince sans pape ne vient pas de l'amorçage : Paris la porte aussi sans lui.
    taxe = ("impot", "Sans pape", E.charger_regles().obedience["sans_pape_impot"], "Église", None)
    assert lignes == [
        ("commerce", "Renom (+20)", pytest.approx(0.02), "jauge du pays", None),
        ("departs", "Concorde (−2)", pytest.approx(0.10), "jauge du pays", None),
        taxe,
        ("natalite", "Épreuve de l'infobulle", -0.05, "événement", 60),
        ("prelevement", "Droit (+40)", pytest.approx(-0.02), "jauge du pays", None),
        ("recolte", "Moulin", 0.10, "bâtiment", None),
    ]
    assert bourg["grandeurs"]["natalite"]["nom"] == "Natalité"
    # Contre-épreuve : sans amorçage, Paris ne porte au tick 30 que cette taxe.
    monde, servi = _servir_trente_ticks()
    assert servi["tick"] == 30 and du_bourg(monde, servi)[1] == [taxe]


def _document_d_avant(monde):
    """Le document rebâti lieu par lieu, chaque `detail` relisant les maîtres : la façon d'avant."""
    poses = sorted(monde.modificateurs, key=M._ordre)
    touches = sorted({cle for grandeur in M.facteurs_du_monde(monde).values() for cle in grandeur})
    lieux = [{"cell_id": cid, "rang": rang, "grandeurs": M.detail(monde, cid, rang)} for cid, rang in touches]
    fichier = M._lire_fichier()
    noms = {identifiant: g.nom for identifiant, g in M.lire_donnees(fichier).grandeurs.items()}
    mots = M.lire_mots_des_sources(fichier)
    for lieu in lieux:
        for identifiant, grandeur in lieu["grandeurs"].items():
            grandeur["nom"] = noms[identifiant]
            for ligne in grandeur["lignes"]:
                ligne["source_dite"] = mots[ligne["source"].partition(":")[0]]
                ligne["reste_jours"] = (None if ligne["fin"] is None
                                        else (ligne["fin"] - monde.ticks_ecoules) * c.TICK_DURATION_DAYS)
                ligne["fin_date"] = None if ligne["fin"] is None else c.date_de_tick(ligne["fin"])
    return {"tick": monde.ticks_ecoules, "poses": [p.en_document() for p in poses], "lieux": lieux}


def test_le_document_lit_les_maitres_une_fois(depart, donnees, monkeypatch):
    monde = copy.deepcopy(depart)
    maitre = monde.cells[_paris(monde)].lieux[0].maitre
    M.poser(monde, "epreuve", "loi:dime", {"pays": maitre},
            _avec(donnees, grandeur="prelevement", valeur=0.5, portee="pays"))
    M.poser(monde, "epreuve", "evenement:famine", {"cellule": _paris(monde)},
            _avec(donnees, grandeur="natalite", valeur=-0.5, duree_jours=90))
    appels = []
    lire = M._tenus

    def compte(*arguments):
        appels.append(1)
        return lire(*arguments)

    monkeypatch.setattr(M, "_tenus", compte)
    document = M.document_des_modificateurs(monde)
    # Un échantillon vide ne prouve rien : le pays tient plusieurs lieux, la cellule en a au moins un.
    assert len(document["lieux"]) > 2 and len(appels) <= 1
    # Les octets sont ceux d'avant : mêmes noms, mêmes mots, même ordre.
    appels.clear()
    assert document == _document_d_avant(monde)
    assert len(appels) > 1
    # Contre-épreuve : un document qui appelle `detail` sans tenus pour chaque lieu lit les maîtres bien plus d'une fois.
    appels.clear()
    for cid, rang in [(l["cell_id"], l["rang"]) for l in document["lieux"]]:
        M.detail(monde, cid, rang)
    with pytest.raises(AssertionError):
        assert len(appels) <= 1


def test_le_document_parcourt_les_poses_une_fois(depart, donnees, monkeypatch):
    monde = copy.deepcopy(depart)
    paris = _paris(monde)
    maitre = monde.cells[paris].lieux[0].maitre
    M.poser(monde, "epreuve", "loi:dime", {"pays": maitre},
            _avec(donnees, grandeur="prelevement", valeur=0.5, portee="pays"))
    M.poser(monde, "epreuve", "evenement:famine", {"cellule": paris},
            _avec(donnees, grandeur="natalite", valeur=-0.5, duree_jours=90))
    M.poser(monde, "epreuve", "batiment:moulin", {"lieu": [paris, 0]},
            _avec(donnees, grandeur="recolte", valeur=0.1, portee="lieu"))
    M.poser(monde, "epreuve", "loi:corvee", {"lieu": [paris, 0]},
            _avec(donnees, grandeur="recolte", valeur=0.2, portee="lieu"))
    appels = []
    toucher = M._lieux_touches

    def compte(*arguments):
        appels.append(1)
        return toucher(*arguments)

    monkeypatch.setattr(M, "_lieux_touches", compte)
    document = M.document_des_modificateurs(monde)
    # Chaque pose dit une fois les lieux qu'elle touche, quel que soit leur nombre.
    assert len(appels) == len(monde.modificateurs) == len(depart.modificateurs) + 4
    # La dîme touche tout un pays, où rien ne prélevait avant elle.
    preleves, avant = ([l for l in lu["lieux"] if "prelevement" in l["grandeurs"]]
                       for lu in (document, M.document_des_modificateurs(depart)))
    assert 4 < len(preleves) and avant == []
    # Le bourg de Paris porte les quatre poses, deux sur la même grandeur, dans l'ordre de l'addition.
    bourg = next(l for l in document["lieux"] if (l["cell_id"], l["rang"]) == (paris, 0))
    assert [ligne["source"] for ligne in bourg["grandeurs"]["recolte"]["lignes"]] == ["batiment:moulin", "loi:corvee"]
    assert sorted(bourg["grandeurs"]) == ["impot", "natalite", "prelevement", "recolte"]
    # Le document est celui que `detail` rebâtit lieu par lieu, qui relit les poses pour chacun.
    appels.clear()
    assert document == _document_d_avant(monde)
    assert len(appels) > len(monde.modificateurs) * len(document["lieux"])
