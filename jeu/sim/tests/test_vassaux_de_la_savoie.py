"""Les vassaux nommés de la Savoie au 1er janvier 1400 : Savoie-Achaïe, Challant et Gruyère.

- Chacun est une maison servie, avec son nom, son chef, ses sources, son suzerain et son siège au point de sa ville.
- Il tient les lieux dont la ville de partage la plus proche le nomme, et ses lieux restent du pays de la Savoie.
- Savoie-Achaïe, branche cadette de la Savoie, tient le Piémont dans deux cellules.
- Ses hommes comptent parmi ceux du pays, comme ceux d'un seigneur sans nom.
"""
import copy
import dataclasses
import json

import pytest

from sim import guerre as G, raisons as R
from sim.frontieres import _CHEMIN as FRONTIERES, charger_frontieres, villes_des_lieux
from sim.jouables import maisons_jouables
from sim.maitres import AttributionInvalide, attribuer_maitres
from sim.puissances import PuissanceInvalide
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.vassaux import _CHEMIN as TABLE, charger_vassaux
from sim.world import World

SAVOIE, ACHAIE = "grande-12", "vassal-1"
# vassal → son nom, son chef, son siège, la cellule et le rang de ce siège, les cellules où il tient des lieux.
VASSAUX = {
    ACHAIE: ("Savoie-Achaïe", "Amédée de Savoie-Achaïe", "Pignerol", 10446, 1, {10446, 10447}),
    "vassal-2": ("Challant", "Iblet de Challant", "Verrès", 10444, 2, {10444}),
    "vassal-3": ("Gruyère", "Rodolphe IV de Gruyère", "Gruyères", 10445, 1, {10445}),
}


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def service():
    with _service_local() as (_serveur, port):
        yield port


def _lire(port, chemin):
    statut, document, _ = requete_service(port, chemin)
    assert statut == 200, (chemin, document)
    return document


def _tenus(monde, maison):
    return {(cid, lieu.rang) for cid, cellule in monde.cells.items() for lieu in cellule.lieux if lieu.maitre == maison}


def _juger_la_fiche(identifiant, fiche):
    nom, chef, siege, cell_id, rang, cellules = VASSAUX[identifiant]
    assert (fiche["nom"], fiche["sorte"], fiche["suzerain"]) == (nom, "vassal", SAVOIE)
    assert (fiche["siege"]["nom"], fiche["siege"]["cell_id"], fiche["siege"]["rang"]) == (siege, cell_id, rang)
    ligne = next(v for v in charger_vassaux() if v.nom == nom)
    point = fiche["siege"]["point"]
    assert abs(point["latitude"] - ligne.lat) < 0.001 and abs(point["longitude"] - ligne.lon) < 0.001
    assert fiche["chef"]["nom"] == chef and fiche["chef"]["source"]["url"].startswith("https://")
    assert "https://" in fiche["source"] and all("https://" in lieu["source"] for lieu in fiche["lieux"])
    assert (cell_id, rang) in {(l["cell_id"], l["rang"]) for l in fiche["lieux"]}
    assert {l["cell_id"] for l in fiche["lieux"]} == cellules


@pytest.mark.parametrize("identifiant", sorted(VASSAUX))
def test_chaque_vassal_est_une_maison_servie_avec_son_nom_son_chef_et_ses_lieux(service, identifiant):
    fiche = _lire(service, f"/maison?id={identifiant}")
    _juger_la_fiche(identifiant, fiche)
    premier, *_ = fiche["lieux"]
    for faux in (fiche | {"nom": "Seigneur de Turin"}, fiche | {"suzerain": "grande-3"}, fiche | {"lieux": [premier]}
                 if len(VASSAUX[identifiant][5]) > 1 else fiche | {"lieux": []},
                 fiche | {"chef": fiche["chef"] | {"nom": "Un autre"}}, fiche | {"source": ""}):
        with pytest.raises(AssertionError):
            _juger_la_fiche(identifiant, faux)


def test_savoie_achaie_est_la_branche_cadette_et_elle_seule(service):
    assert _lire(service, f"/maison?id={ACHAIE}")["branche_de"] == {"id": SAVOIE, "nom": "Savoie"}
    for autre in ("vassal-2", "vassal-3", SAVOIE, "grande-3"):
        assert _lire(service, f"/maison?id={autre}")["branche_de"] is None


def test_un_vassal_tient_les_lieux_que_sa_ville_nomme_et_eux_seuls(depart):
    villes = villes_des_lieux(depart)
    for identifiant in VASSAUX:
        numero = int(identifiant.removeprefix("vassal-"))
        nommes = {couple for couple, ville in villes.items() if ville.vassal == numero}
        assert nommes and _tenus(depart, identifiant) == nommes
    # Contre-épreuve : quand aucune ville ne le nomme, son siège n'est plus à lui, et l'attribution se refuse.
    muettes = {couple: dataclasses.replace(v, vassal=None) if v.vassal == 2 else v for couple, v in villes.items()}
    with pytest.raises(AttributionInvalide, match="le siège hors du bourg de vassal-2 n'est pas à elle"):
        attribuer_maitres(depart, villes=muettes)


def test_leurs_hommes_comptent_dans_le_pays_de_la_savoie(depart):
    regles, par_id = G.charger_regles(), R.index_des_maisons(depart)
    assert all(R.tete_du_pays(par_id, v) == SAVOIE for v in VASSAUX)
    avec = G.hommes_du_pays_maximum(depart, SAVOIE, regles)
    essai = copy.deepcopy(depart)
    perdus = 0
    for cid, rang in _tenus(depart, ACHAIE):
        essai.cells[cid].lieux[rang].maitre = "grande-10"
        perdus += essai.cells[cid].lieux[rang].population
    sans = G.hommes_du_pays_maximum(essai, SAVOIE, regles)
    assert perdus and avec - sans == pytest.approx(regles.part_du_pays * perdus, abs=1)


def test_un_vassal_se_joue_apres_les_grandes_maisons(depart):
    fiches = maisons_jouables(depart)
    rangs = {f["id"]: indice for indice, f in enumerate(fiches)}
    derniere = max(rangs[f["id"]] for f in fiches if f["sorte"] == "grande maison")
    premier_seigneur = min(rangs[f["id"]] for f in fiches if f["sorte"] == "plausible")
    for identifiant, (nom, _chef, siege, cell_id, _rang, _cellules) in VASSAUX.items():
        fiche = fiches[rangs[identifiant]]
        assert derniere < rangs[identifiant] < premier_seigneur
        assert (fiche["nom"], fiche["siege"]["nom"], fiche["siege"]["cell_id"]) == (nom, siege, cell_id)
        assert fiche["pays"] == {"id": "puissance-20", "nom": "Savoie"} and fiche["suzerain"]["id"] == SAVOIE


def _table(tmp_path, retouche):
    document = json.loads(TABLE.read_text(encoding="utf-8"))
    retouche(document)
    chemin = tmp_path / "vassaux.json"
    chemin.write_text(json.dumps(document), encoding="utf-8")
    return chemin


@pytest.mark.parametrize("retouche,motif", [
    (lambda d: d.update(vassaux=[]), "liste absente ou vide"),
    (lambda d: d.update(date="1401-01-01"), "champ date"),
    (lambda d: d["vassaux"][1].update(id=1), "identifiant dupliqué"),
    (lambda d: d["vassaux"][0].update(puissance=9999), "champ puissance : puissance inconnue"),
    (lambda d: d["vassaux"][0].update(branche_de=9999), "champ branche_de : maison inconnue"),
    (lambda d: d["vassaux"][0].update(source=" "), "champ source"),
    (lambda d: d["vassaux"][0].pop("source"), "champ ligne"),
    (lambda d: d["vassaux"][0]["siege"].pop("lat"), "champ siege"),
])
def test_la_table_des_vassaux_refuse_une_ligne_qui_ne_tient_pas(tmp_path, retouche, motif):
    assert len(charger_vassaux(_table(tmp_path, lambda d: None))) == len(VASSAUX)
    with pytest.raises(PuissanceInvalide, match=motif):
        charger_vassaux(_table(tmp_path, retouche))


@pytest.mark.parametrize("vassal,motif", [
    (9, "vassal inconnu 9"), (True, "vassal inconnu True"), (None, "vassal inconnu None"),
])
def test_une_ville_de_partage_ne_nomme_qu_un_vassal_connu(tmp_path, vassal, motif):
    document = json.loads(FRONTIERES.read_text(encoding="utf-8"))
    villes = {v["nom"]: v for p in document["partages"] for v in p["villes"]}
    villes["Verrès"]["vassal"] = vassal
    chemin = tmp_path / "frontieres.json"
    chemin.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(PuissanceInvalide, match=motif):
        charger_frontieres(chemin)
    # Une ville d'un autre pays que le vassal, puis un vassal que plus aucune ville ne nomme.
    villes["Verrès"]["vassal"], villes["Sion"]["vassal"] = 2, 2
    chemin.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(PuissanceInvalide, match="la ville n'est pas de la puissance du vassal 2"):
        charger_frontieres(chemin)
    del villes["Verrès"]["vassal"], villes["Sion"]["vassal"]
    chemin.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(PuissanceInvalide, match="vassal 2, champ villes : nommé par aucune ville"):
        charger_frontieres(chemin)
