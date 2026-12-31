"""Un nom de pays dans une phrase : son article, ses contractions, la minuscule d'un titre, l'accord du verbe ; et tous les pays du monde servis."""
import copy
import tomllib

import pytest

from sim import phrases as F
from sim.pays_servis import noms_des_pays_tenus
from sim.puissances import charger_table
from sim.world import World


@pytest.mark.parametrize("nom, le, a, de, sujet, verbe", [
    ("France", "la France", "à la France", "de la France", "La France", "prend"),
    ("Portugal", "le Portugal", "au Portugal", "du Portugal", "Le Portugal", "prend"),
    ("Angleterre", "l'Angleterre", "à l'Angleterre", "de l'Angleterre", "L'Angleterre", "prend"),
    ("Archevêché de Trèves", "l'archevêché de Trèves", "à l'archevêché de Trèves", "de l'archevêché de Trèves", "L'archevêché de Trèves", "prend"),
    ("Comté de Genève", "le comté de Genève", "au comté de Genève", "du comté de Genève", "Le comté de Genève", "prend"),
    ("Évêchés de Lorraine", "les évêchés de Lorraine", "aux évêchés de Lorraine", "des évêchés de Lorraine", "Les évêchés de Lorraine", "prennent"),
    ("Ordre teutonique", "l'Ordre teutonique", "à l'Ordre teutonique", "de l'Ordre teutonique", "L'Ordre teutonique", "prend"),
    ("Ottomans", "les Ottomans", "aux Ottomans", "des Ottomans", "Les Ottomans", "prennent"),
    ("Milan", "Milan", "à Milan", "de Milan", "Milan", "prend"),
    ("Orléans", "Orléans", "à Orléans", "d'Orléans", "Orléans", "prend"),
    ("Seigneur du Mans", "le seigneur du Mans", "au seigneur du Mans", "du seigneur du Mans", "Le seigneur du Mans", "prend"),
    ("Le Puy", "Le Puy", "au Puy", "du Puy", "Le Puy", "prend"),
    ("Les Baux", "Les Baux", "aux Baux", "des Baux", "Les Baux", "prend"),
    ("La Rochelle", "La Rochelle", "à La Rochelle", "de La Rochelle", "La Rochelle", "prend"),
    ("Lescar", "Lescar", "à Lescar", "de Lescar", "Lescar", "prend"),
])
def test_un_nom_prend_son_article(nom, le, a, de, sujet, verbe):
    assert (F.le(nom), F.a(nom), F.de(nom), F.sujet(nom), F.accorde(nom, "prend", "prennent")) == (le, a, de, sujet, verbe)


@pytest.mark.parametrize("mots, lien, dit", [
    (["Genève"], "et", "Genève"), (["Genève", "Nice"], "ou", "Genève ou Nice"), (["Genève", "Nice", "Turin"], "et", "Genève, Nice et Turin"),
])
def test_plusieurs_noms_se_disent_d_une_phrase(mots, lien, dit):
    assert F.enumerer(mots, lien) == dit


def test_chaque_pays_du_monde_a_son_article_declare():
    """Un pays neuf sans article écrirait « France déclare la guerre » : il se déclare, même quand il n'en prend pas."""
    puissances = {p.nom for p in charger_table().puissances}
    noms = puissances | set(noms_des_pays_tenus(World.charger(rng_seed=0)).values())
    assert {"France", "Milan", "Ottomans"} <= puissances and "Émirat du Zab" in noms - puissances
    connus, titres = F.charger_articles()
    assert sorted(n for n in noms if n.split()[0] not in connus) == []
    assert {"Comté", "Duché", "Seigneur"} <= titres and not titres & {"France", "Confédération", "Ordre"}


@pytest.mark.parametrize("fausser, mot", [
    (lambda d: d.pop("les"), "articles attendus"),
    (lambda d: d["la"].append("Milan"), "Milan : deux articles"),
    (lambda d: d["le"].append("Duché de Bar"), "un seul mot"),
    (lambda d: d["communs"].append("Baronnie"), "Baronnie : un titre a un article"),
])
def test_une_donnee_fausse_est_refusee_en_la_nommant(fausser, mot):
    with open(F._CHEMIN, "rb") as fichier:
        document = tomllib.load(fichier)
    F.lire_articles(copy.deepcopy(document))
    fausser(document)
    with pytest.raises(F.ArticlesInvalides, match=mot):
        F.lire_articles(document)
