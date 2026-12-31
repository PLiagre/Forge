"""Les quatre voisins de la Savoie au 1er janvier 1400 : le comté de Genève, l'évêché de Sion, Saluces et le
Montferrat.

- Chacun est un pays servi, avec sa tête, son chef nommé, son siège, au moins trois lieux et ses sources.
- Le comte de Genève et l'évêque de Sion siègent hors du bourg, au point de leur ville : les bourgs d'Annecy et de
  Sion restent aux vassaux de la Savoie, et ces deux sièges ne lèvent pas d'armée et ne s'assiègent pas.
- Chaque lieu des cellules autour de la Savoie a un maître et un seul, et le pays de sa ville de partage.
- La Savoie a une raison de guerre contre Saluces, plus faible qu'elle ; une trêve la retient devant le Montferrat ;
  le comté de Genève et l'évêque de Sion sont comme elle du Saint-Empire : les attaquer en rompt la paix.
"""
import copy
import dataclasses
import json
from pathlib import Path
import random

import pytest

from sim import diplomatie as D, diplomatie_ia as DIA, guerre as G, jauges as J, province_servie as P, raisons as R
from sim.engine import tick
from sim.frontieres import charger_frontieres, puissances_des_lieux
from sim.intentions import recevoir_intention
from sim.maisons import charger_maisons
from sim.maitres import AttributionInvalide, attribuer_maitres
from sim.model import ecrire_maitre
from sim.places import places_du_monde
from sim.projection import projeter_epsg3035
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.world import World

SAVOIE, FRANCE, MILAN = "grande-12", "grande-3", "grande-10"
CHAMBERY = 10433
GENEVE, SION, SALUCES, MONTFERRAT = "grande-71", "institution-101", "grande-72", "grande-73"
# puissance → maison qui la tient, nom du pays, chef, cellule de son siège, siège.
VOISINS = {
    100: (GENEVE, "Comté de Genève", "Humbert de Villars", 10434, "Annecy"),
    101: (SION, "Évêché de Sion", "Guillaume Ier de Rarogne", 10444, "Sion"),
    102: (SALUCES, "Marquisat de Saluces", "Thomas III de Saluces", 10447, "Saluces"),
    103: (MONTFERRAT, "Marquisat de Montferrat", "Théodore II de Montferrat", 10446, "Chivasso"),
}
# Les maisons qui siègent hors du bourg → le nom de ce bourg, à la Savoie.
HORS_DU_BOURG = {GENEVE: "Bourg-en-Bresse", SION: "Aoste"}
# Les cellules partagées autour de la Savoie.
CELLULES = (10433, 10434, 10444, 10445, 10446, 10447, 10454, 10456)
TABLE = Path(__file__).parents[2] / "data" / "puissances-1400.json"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def service():
    with _service_local() as (serveur, port):
        yield serveur, port


def _lire(service, chemin):
    statut, document, _ = requete_service(service[1], chemin)
    assert statut == 200, (chemin, document)
    return document


@pytest.fixture(scope="module")
def terres(service):
    return _lire(service, "/terres")


def _pays_servis(terres):
    """(cell_id, rang) → pays servi : celui du bourg, sauf pour les lieux que la terre nomme à part."""
    servis = {}
    for terre in terres["terres"]:
        rangs = [autre["rang"] for autre in terre["autres_pays"]]
        assert 0 not in rangs and len(rangs) == len(set(rangs)), f"cellule {terre['cell_id']} : un lieu à deux pays"
        servis[terre["cell_id"]] = (terre["pays"], {a["rang"]: a["pays"] for a in terre["autres_pays"]})
    return lambda cid, rang: servis[cid][1].get(rang, servis[cid][0])


def _villes_des_lieux(monde):
    """(cell_id, rang) → la ville de partage la plus proche du lieu ; à égalité, la première déclarée."""
    places, partages = places_du_monde(monde), charger_frontieres().partages
    villes = {}
    for cid in CELLULES:
        for lieu in monde.cells[cid].lieux:
            place = places[cid][lieu.rang]
            distances = []
            for indice, ville in enumerate(partages[cid]):
                x, y = projeter_epsg3035(ville.lat, ville.lon)
                distances.append(((place.x_m - x) ** 2 + (place.y_m - y) ** 2, indice, ville))
            villes[cid, lieu.rang] = min(distances)[2]
    return villes


def _ceder(monde, maison, couples):
    """Une copie du monde où les lieux `couples` passent à `maison`."""
    copie = copy.deepcopy(monde)
    for cid, rang in couples:
        ecrire_maitre(next(l for l in copie.cells[cid].lieux if l.rang == rang), maison)
    return copie


def _lieux_de(monde, maison, cellules=None):
    """Les lieux que `maison` tient, par elle-même ou par un vassal du registre."""
    par_id = R.index_des_maisons(monde)
    return [(cid, lieu.rang) for cid in sorted(monde.cells) if cellules is None or cid in cellules
            for lieu in monde.cells[cid].lieux if maison in R.lignee_du_registre(par_id, lieu.maitre)]


# --- Les quatre pays --------------------------------------------------------------

def _juger_le_pays(puissance, monde, terres, liste, fiche, province):
    maison, nom, _chef, cell_id, siege = VOISINS[puissance]
    pays, bourg_savoyard = f"puissance-{puissance}", HORS_DU_BOURG.get(maison)
    rang = 0 if bourg_savoyard is None else 1
    servi = next(p for p in terres["pays"] if p["id"] == pays)
    assert (servi["nom"], servi["maison"]["id"]) == (nom, maison)
    bourg = next(t for t in terres["terres"] if t["cell_id"] == cell_id)
    pays_du_lieu = _pays_servis(terres)
    if bourg_savoyard is None:
        assert (bourg["pays"], bourg["maitre"]) == (pays, maison)
    else:
        assert (bourg["pays"], bourg["maison"]) == ("puissance-20", SAVOIE) and bourg["maitre"] != maison
    lieux = {(cid, lieu.rang) for cid, cellule in monde.cells.items() for lieu in cellule.lieux
             if pays_du_lieu(cid, lieu.rang) == pays}
    assert (cell_id, rang) in lieux and len(lieux) >= 3, (nom, sorted(lieux))
    ligne = next(m for m in liste["maisons"] if m["id"] == maison)
    assert ligne["siege"] == {"cell_id": cell_id, "rang": rang}
    assert (fiche["id"], fiche["siege"]["nom"], fiche["siege"]["cell_id"], fiche["siege"]["rang"]) == (
        maison, siege, cell_id, rang)
    assert fiche["lieux"] and all(pays_du_lieu(l["cell_id"], l["rang"]) == pays for l in fiche["lieux"])
    lieu = next(l for l in province["lieux"] if l["rang"] == rang)
    assert (lieu["nom"], lieu["maitre"]) == (siege, maison)
    if bourg_savoyard is None:
        assert (province["nom"], province["seigneur"]["id"], province["tenue"]) == (siege, maison, "autre")
    else:
        assert (province["nom"], province["tenue"]) == (bourg_savoyard, P.A_UN_VASSAL)
        assert province["seigneur"]["id"] != maison
        # Le siège est posé au point sourcé de sa ville, pas tiré.
        ville = next(v for v in charger_frontieres().partages[cell_id] if v.nom == siege)
        point = fiche["siege"]["point"]
        assert abs(point["latitude"] - ville.lat) < 0.001 and abs(point["longitude"] - ville.lon) < 0.001


@pytest.mark.parametrize("puissance", sorted(VOISINS))
def test_chaque_voisin_est_un_pays_servi_avec_sa_tete_son_siege_et_ses_lieux(depart, service, terres, puissance):
    maison, _nom, _chef, cell_id, _siege = VOISINS[puissance]
    liste = _lire(service, "/maisons")
    fiche = _lire(service, f"/maison?id={maison}")
    province = _lire(service, f"/province?cell={cell_id}&maison={SAVOIE}")
    _juger_le_pays(puissance, depart, terres, liste, fiche, province)
    pays_du_lieu, pays = _pays_servis(terres), f"puissance-{puissance}"
    rang = fiche["siege"]["rang"]

    def redistribuer(change):
        """Une copie des terres où `change(cid, rang)` rend le pays et le maître d'un lieu, ou `None` s'il reste."""
        copie = copy.deepcopy(terres)
        for terre in copie["terres"]:
            cid, autres = terre["cell_id"], []
            for lieu in depart.cells[cid].lieux:
                nouveau = change(cid, lieu.rang) or (pays_du_lieu(cid, lieu.rang), lieu.maitre)
                if lieu.rang == 0:
                    terre.update(pays=nouveau[0], maitre=nouveau[1])
                else:
                    autres.append({"rang": lieu.rang, "pays": nouveau[0], "maitre": nouveau[1]})
            terre["autres_pays"] = autres
        return copie

    # Contre-épreuves : le siège à la Savoie, le pays sans nom, ou réduit à son siège ; et, pour qui siège hors du
    # bourg, le bourg pris à la Savoie ou un siège tiré loin de sa ville.
    sans_nom = copy.deepcopy(terres)
    next(p for p in sans_nom["pays"] if p["id"] == pays)["nom"] = None
    faux = [(redistribuer(lambda c, r: ("puissance-20", SAVOIE) if (c, r) == (cell_id, rang) else None), fiche),
            (sans_nom, fiche),
            (redistribuer(lambda c, r: ("puissance-20", SAVOIE)
                          if pays_du_lieu(c, r) == pays and (c, r) != (cell_id, rang) else None), fiche)]
    if maison in HORS_DU_BOURG:
        ailleurs = {**fiche, "siege": {**fiche["siege"], "point": {**fiche["siege"]["point"], "latitude": 44.0}}}
        faux += [(redistribuer(lambda c, r: (pays, maison) if (c, r) == (cell_id, 0) else None), fiche),
                 (terres, ailleurs)]
    for fausses_terres, fausse_fiche in faux:
        with pytest.raises(AssertionError):
            _juger_le_pays(puissance, depart, fausses_terres, liste, fausse_fiche, province)


# --- Les bourgs, et les sièges hors du bourg ---------------------------------------

def test_la_savoie_garde_les_bourgs_des_pays_qu_elle_ne_peut_attaquer(depart):
    assert P.tenue_du_bourg(depart, SAVOIE, CHAMBERY) == P.A_VOUS
    for voisin, cid in ((GENEVE, 10434), (SION, 10444)):
        assert P.tenue_du_bourg(depart, SAVOIE, cid) == P.A_UN_VASSAL
        # Contre-épreuve : le bourg au voisin, la Savoie ne le tient plus.
        assert P.tenue_du_bourg(_ceder(depart, voisin, [(cid, 0)]), SAVOIE, cid) == P.A_UN_AUTRE
    for cid in (10446, 10447):
        assert P.tenue_du_bourg(depart, SAVOIE, cid) == P.A_UN_AUTRE


@pytest.mark.parametrize("voisin,cid,puissance", [(GENEVE, 10434, 100), (SION, 10444, 101)])
def test_un_siege_hors_du_bourg_perdu_ou_au_bourg_de_son_pays_est_refuse(depart, voisin, cid, puissance):
    lieux = puissances_des_lieux(depart)
    maitres, _plausibles = attribuer_maitres(depart, puissances_lieux=lieux)
    assert maitres[cid, 1] == voisin != maitres[cid, 0]
    for couple, pays, motif in (((cid, 1), 20, "n'est pas à elle"), ((cid, 0), puissance, "le bourg est de son pays")):
        with pytest.raises(AttributionInvalide, match=motif):
            attribuer_maitres(depart, puissances_lieux={**lieux, couple: pays})


def test_un_siege_hors_du_bourg_ne_leve_pas_d_armee(depart):
    regles = G.charger_regles()
    sans_caserne = f"la levée est fermée : aucune {regles.batiment_de_levee} achevée dans votre capitale"
    for voisin, cid in ((GENEVE, 10434), (SION, 10444)):
        assert G.raison_levee_fermee(depart, voisin, regles) == (
            "la levée est fermée : votre siège n'est pas le bourg de sa terre")
        # Contre-épreuve : le bourg pris, il ne manque plus que la caserne.
        assert G.raison_levee_fermee(_ceder(depart, voisin, [(cid, 0)]), voisin, regles) == sans_caserne
    for voisin, cid in ((SALUCES, 10447), (MONTFERRAT, 10446)):
        assert G.raison_levee_fermee(depart, voisin, regles) == sans_caserne
        assert G.raison_levee_fermee(_ceder(depart, SAVOIE, [(cid, 0)]), voisin, regles) == (
            "la levée est fermée : le bourg de votre capitale n'est plus à vous")


def test_un_siege_hors_du_bourg_ne_s_assiege_pas(depart):
    regles = G.charger_regles()

    def place(monde, voisin, cid):
        """La place de `voisin` à prendre pour la Savoie, cherchée depuis la cellule de son siège."""
        return G.place_a_prendre(monde, SAVOIE, cid, regles, lambda maitre: maitre == voisin)

    for voisin, cid in ((GENEVE, 10434), (SION, 10444)):
        assert _lieux_de(depart, voisin) and place(depart, voisin, cid) is None
        # Contre-épreuve : à son bourg, il s'assiégerait.
        assert place(_ceder(depart, voisin, [(cid, 0)]), voisin, cid)[0] == cid
    # Saluces et le Montferrat tiennent leur bourg : ce sont eux qui se prennent.
    for voisin, cid in ((SALUCES, 10447), (MONTFERRAT, 10446)):
        assert place(depart, voisin, cid)[0] == cid


def _juger_le_chef(personnes, puissance):
    maison, _nom, chef, _cell_id, _siege = VOISINS[puissance]
    personne = next(p for p in personnes if p["id"] == f"personne-{maison}")
    assert (personne["maison"], personne["nom"]) == (maison, chef)
    identite = personne["sources"]["identite"]
    assert identite["url"].startswith("https://") and identite["fait"].strip()


def _juger_les_sources(document, puissance, maisons, villes):
    """La puissance, sa maison et chaque ville de partage qui lui donne un lieu citent leur source."""
    ligne = next(p for p in document["puissances"] if p["id"] == puissance)
    ancres = [a for a in document["ancres"] if a["puissance"] == puissance]
    cites = [a["source"] for a in ancres]
    for lien in ("ensemble", "suzerain"):
        if lien in ligne:
            cites.append(ligne[f"source_{lien}"])
    if "maison" in ligne:
        cites.append(next(m for m in maisons if m.id == ligne["maison"]).source)
    siennes = [v for v in villes.values() if v.pays == puissance]
    assert ancres and siennes
    cites += [v.source for v in siennes]
    assert all(isinstance(source, str) and "https://" in source for source in cites), cites


@pytest.mark.parametrize("puissance", sorted(VOISINS))
def test_chaque_voisin_a_un_chef_nomme_et_des_sources(depart, puissance):
    document = json.loads(TABLE.read_text(encoding="utf-8"))
    maisons, villes = charger_maisons().maisons, _villes_des_lieux(depart)
    _juger_le_chef(depart.personnages, puissance)
    _juger_les_sources(document, puissance, maisons, villes)
    # Contre-épreuves : un chef anonyme, une ancre ou une ville de partage sans source échouent.
    anonymes = copy.deepcopy(list(depart.personnages))
    next(p for p in anonymes if p["id"] == f"personne-{VOISINS[puissance][0]}")["nom"] = ""
    with pytest.raises(AssertionError):
        _juger_le_chef(anonymes, puissance)
    muet = copy.deepcopy(document)
    next(a for a in muet["ancres"] if a["puissance"] == puissance)["source"] = " "
    sans = {couple: dataclasses.replace(v, source="") if v.pays == puissance else v for couple, v in villes.items()}
    for arguments in ((muet, puissance, maisons, villes), (document, puissance, maisons, sans)):
        with pytest.raises(AssertionError):
            _juger_les_sources(*arguments)


def _juger_la_fiche_sourcee(puissance, fiche):
    """La fiche servie cite la source de sa maison, son chef nommé avec la sienne, et celle de chaque lieu."""
    chef = VOISINS[puissance][2]
    assert "https://" in (fiche["source"] or "")
    assert fiche["chef"]["nom"] == chef
    source = fiche["chef"]["source"]
    assert source["url"].startswith("https://") and source["fait"].strip()
    assert fiche["lieux"] and all("https://" in lieu["source"] for lieu in fiche["lieux"])


@pytest.mark.parametrize("puissance", sorted(VOISINS))
def test_le_service_sert_la_source_le_chef_et_les_lieux_de_chaque_voisin(service, puissance):
    fiche = _lire(service, f"/maison?id={VOISINS[puissance][0]}")
    _juger_la_fiche_sourcee(puissance, fiche)
    premier, *reste = fiche["lieux"]
    for faux in (fiche | {"source": None}, fiche | {"chef": None},
                 fiche | {"chef": fiche["chef"] | {"nom": "Un autre"}},
                 fiche | {"chef": fiche["chef"] | {"source": None}},
                 fiche | {"lieux": []}, fiche | {"lieux": [premier | {"source": "sans adresse"}, *reste]}):
        with pytest.raises((AssertionError, TypeError)):
            _juger_la_fiche_sourcee(puissance, faux)


# --- Un maître et un pays par lieu ------------------------------------------------

def _juger_les_maitres(monde, villes, pays_servi):
    par_id = R.index_des_maisons(monde)
    assert all(lieu.maitre is not None for cellule in monde.cells.values() for lieu in cellule.lieux)
    for cid in CELLULES:
        for lieu in monde.cells[cid].lieux:
            assert lieu.maitre in par_id, (cid, lieu.rang, lieu.maitre)
            attendu = villes[cid, lieu.rang].pays
            assert pays_servi(cid, lieu.rang) == f"puissance-{attendu}", (cid, lieu.rang, lieu.maitre, attendu)


def test_chaque_lieu_autour_de_la_savoie_a_le_pays_de_sa_ville_de_partage(depart, terres):
    villes, pays_servi = _villes_des_lieux(depart), _pays_servis(terres)
    assert set(CELLULES) <= set(charger_frontieres().partages) and len(villes) > len(CELLULES)
    _juger_les_maitres(depart, villes, pays_servi)
    # Contre-épreuves : un lieu sans maître, un maître inconnu, un lieu servi à un autre pays.
    couple = (10444, 2)  # un lieu à la Savoie, à côté d'Aoste.
    for faux in (None, "grande-inconnue"):
        with pytest.raises(AssertionError):
            _juger_les_maitres(_ceder(depart, faux, [couple]), villes, pays_servi)
    with pytest.raises(AssertionError):
        _juger_les_maitres(depart, villes, lambda cid, rang: "puissance-101" if (cid, rang) == couple
                           else pays_servi(cid, rang))


def _juger_les_fiches(monde, liste, fiches):
    """Les fiches des maîtres se partagent les lieux des cellules : chacun dans une, et une seule."""
    assert sum(ligne["lieux"] for ligne in liste["maisons"]) == sum(len(c.lieux) for c in monde.cells.values())
    reclames = [(l["cell_id"], l["rang"]) for fiche in fiches for l in fiche["lieux"] if l["cell_id"] in CELLULES]
    assert sorted(reclames) == sorted((cid, lieu.rang) for cid in CELLULES for lieu in monde.cells[cid].lieux)


def test_aucun_lieu_autour_de_la_savoie_n_est_a_deux_maitres(depart, service):
    liste = _lire(service, "/maisons")
    maitres = sorted({lieu.maitre for cid in CELLULES for lieu in depart.cells[cid].lieux})
    fiches = [_lire(service, f"/maison?id={maitre}") for maitre in maitres]
    _juger_les_fiches(depart, liste, fiches)
    # Contre-épreuves : un lieu réclamé deux fois, un lieu que personne ne réclame.
    premier = next(l for l in fiches[0]["lieux"] if l["cell_id"] in CELLULES)
    double = [*fiches, {"lieux": [premier]}]
    manque = [{**fiches[0], "lieux": [l for l in fiches[0]["lieux"] if l != premier]}, *fiches[1:]]
    for faux in (double, manque):
        with pytest.raises(AssertionError):
            _juger_les_fiches(depart, liste, faux)


# --- Saluces : la revendication ---------------------------------------------------

def _juger_la_force(monde):
    regles = G.charger_regles()
    assert G.hommes_du_pays_maximum(monde, SALUCES, regles) < G.hommes_du_pays_maximum(monde, SAVOIE, regles)


def _juger_le_rival(monde):
    raison = R.rivaux(monde, SAVOIE).get(SALUCES)
    assert raison is not None and raison.regle == "revendication"
    assert (raison.nom, raison.depuis) == ("L'hommage de Saluces", 1394) and "https://" in raison.source
    assert G.verifier_declaration(monde, SAVOIE, SALUCES) is None


def _sans_partage(monde):
    """Le monde où la Savoie ne côtoie plus Saluces dans aucune cellule : ses lieux d'à côté sont à Milan."""
    communes = {cid for cid, _ in _lieux_de(monde, SAVOIE)} & {cid for cid, _ in _lieux_de(monde, SALUCES)}
    assert communes
    return _ceder(monde, MILAN, _lieux_de(monde, SAVOIE, communes))


def test_la_savoie_revendique_saluces_plus_faible_qu_elle(depart):
    _juger_la_force(depart)
    _juger_le_rival(depart)
    monde = copy.deepcopy(depart)
    recevoir_intention(monde, {"type": "declarer_guerre", "maison": SAVOIE, "cible": SALUCES})
    tick(monde, random.Random(0), 0)
    guerre = next(g for g in monde.guerres if (g.agresseur, g.defenseur) == (SAVOIE, SALUCES))
    assert guerre.raison.regle == "revendication"
    # La revendication ou le partage suffit à une raison ; retirés tous deux, la guerre se refuse.
    sans_revendication = copy.copy(depart)
    sans_revendication.revendications = tuple(r for r in depart.revendications if r.cible != SALUCES)
    assert R.raison_de_guerre(sans_revendication, SAVOIE, SALUCES).regle == "terre_disputee"
    _juger_le_rival(_sans_partage(depart))
    nu = _sans_partage(sans_revendication)
    assert SALUCES not in R.rivaux(nu, SAVOIE)
    assert G.verifier_declaration(nu, SAVOIE, SALUCES).startswith("vous n'avez aucune raison de guerre")
    with pytest.raises(AssertionError):
        _juger_le_rival(nu)
    # Contre-épreuve de la force : Saluces à qui l'on donne la France lève plus d'hommes que la Savoie.
    with pytest.raises(AssertionError):
        _juger_la_force(_ceder(depart, SALUCES, _lieux_de(depart, FRANCE)))


def test_le_service_sert_la_raison_contre_saluces_et_sa_source(depart, service):
    raison = next(r for r in depart.revendications if (r.maison, r.cible) == (SAVOIE, SALUCES)).raison
    province = _lire(service, f"/province?cell=10447&maison={SAVOIE}")
    assert province["declaration"] == {"refus": None, "raison": raison.texte}
    cible = _lire(service, f"/guerres/ordres?maison={SAVOIE}&cell=10447")["cible"]
    assert (cible["defenseur"], cible["declaration"]) == (SALUCES, {"refus": None})
    assert cible["raison"] == raison.en_document() and "https://" in cible["raison"]["source"]


# --- Le Montferrat : la trêve -----------------------------------------------------

def test_la_treve_de_piemont_retient_la_savoie_jusqu_a_son_terme(depart):
    treve = R.treve_entre(depart, SAVOIE, MONTFERRAT)
    assert treve.raison.nom == "Trêve de Piémont"
    monde = copy.copy(depart)
    refus = "une trêve vous lie à cette maison jusqu'au 31 décembre 1402"
    for jour in (0, treve.fin - 1):
        monde.ticks_ecoules = jour
        assert G.verifier_declaration(monde, SAVOIE, MONTFERRAT) == refus
        assert MONTFERRAT not in R.rivaux(monde, SAVOIE)
    monde.ticks_ecoules = treve.fin
    assert G.verifier_declaration(monde, SAVOIE, MONTFERRAT) is None
    assert R.rivaux(monde, SAVOIE)[MONTFERRAT].regle == "terre_disputee"
    # Contre-épreuve : sans la trêve, la guerre passe dès le départ.
    libre = copy.copy(depart)
    libre.treves = [t for t in depart.treves if t != treve]
    assert G.verifier_declaration(libre, SAVOIE, MONTFERRAT) is None


# --- Genève et Sion : la paix de l'Empire -----------------------------------------

@pytest.mark.parametrize("voisin", [GENEVE, SION])
def test_attaquer_un_voisin_du_saint_empire_en_rompt_la_paix(depart, voisin):
    """La terre partagée en fait un rival ; la rupture se paie en Droit, et l'IA qui en a trop peu s'en garde."""
    regles, seuil = D.charger_regles(), D.charger_regles().ia["droit_pour_rompre_la_paix"]

    def juger(monde):
        raison = R.rivaux(monde, SAVOIE)[voisin]
        assert raison.regle == "terre_disputee" and G.verifier_declaration(monde, SAVOIE, voisin) is None
        attaque = copy.deepcopy(monde)
        attaque.jauges = {**attaque.jauges, SAVOIE: J.etat(attaque, SAVOIE, J.charger_regles()) | {"droit": seuil - 1}}
        retenues = [r["regle"] for r in DIA.retenues(D.Lecture(attaque), SAVOIE, voisin, raison)]
        G.declarer(attaque, SAVOIE, voisin)
        return "droit" in retenues, J.etat(attaque, SAVOIE, J.charger_regles())["droit"] - (seuil - 1)

    prix = regles.gestes["empire_droit"]
    assert prix < 0 and juger(depart) == (True, prix)
    # Contre-épreuve : hors de l'Empire, la même terre partagée ne coûte rien et ne retient personne.
    hors = copy.copy(depart)
    hors.liens_des_maisons = {m: lien for m, lien in depart.liens_des_maisons.items() if m != voisin}
    assert juger(hors) == (False, 0)
