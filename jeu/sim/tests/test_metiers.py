"""Les métiers d'une ville dessinée (`sim/metiers.py`, `data/metiers.toml`).

- Les données : une matière vient de quelque part, un bien sert à quelque chose, un effet touche un taux lu.
- Le premier jour : les gens de métier sont des habitants, et la ville est déjà à son rythme.
- Les kilos : chaque bien, chaque matière et chaque grain se retrouve, jour après jour, l'IA jouant ; un seul
  kilo ôté casse la preuve.
- L'usage : la même ville sans ses ateliers récolte moins, enterre plus de monde, et son maître encaisse moins.
- La place : un atelier fait ce que sa prévision annonce, et moins loin de la halle ; un moulin veut la rivière.
- Ce qui l'arrête : un siège, une mine vide, une halle pleine, chacun avec sa raison.
- L'IA bâtit l'atelier qui manque par le geste du joueur, puis s'arrête.
"""
import copy
from http import HTTPStatus
import json
import math
from pathlib import Path
import random
import threading
import tomllib

import pytest

import sim.constants as c
from sim import cite as C, consignes as K, engine, guerre, ia, jauges, metiers as T, modificateurs as M, quartiers as Q
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.foyers import ranger_en_foyers
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.model import contenus_des_paniers, ecrire_stock_marchandise, lire_habitants_par_metier
from sim.service import ServeurMonde
from sim.site1400 import site_de
from sim.tests import plans_de_ville
from sim.tests.test_cite import _arrondi
from sim.tests.test_monde import requete_service
from sim.world import World

CHAMBERY, SAVOIE, BISKRA = 10433, "grande-12", 10103
NOURRITURE = c.MARCHANDISE_NOURRITURE
SERVIS = ("pain", "planches", "outils", "cuir", "drap")


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


@pytest.fixture
def riche(monde):
    monde.greniers[SAVOIE][NOURRITURE] = 1e7
    return monde


def _document():
    with open(T._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _batir(lot, usage):
    return {"type": "batir_sur_un_lot", "maison": SAVOIE, "cell": CHAMBERY, "lot": lot, "usage": usage}


def _populations(monde):
    return [l.population for l in sorted(monde.cells[CHAMBERY].lieux, key=lambda l: l.rang)]


def _couverture(monde, bien, rang=0):
    return T.couverture(T.charger_regles(), bien, monde.metiers[CHAMBERY].en_service, _populations(monde), rang)


def _travail(monde):
    ville = C.lire_cite(monde, CHAMBERY)
    return T.au_travail(ville, ranger_en_foyers(_populations(monde)[0]).nombre)


def _nus(monde):
    ville = C.lire_cite(monde, CHAMBERY)
    return [lot for lot in ville.lots if lot not in ville.maisons]


def _ajouter(monde, *maisons):
    """Des maisons finies de plus, sans chantier : pour éprouver la ville qu'elles font."""
    cite = monde.cites.get(CHAMBERY, C.Cite())
    lots = {m.lot: m for m in (*cite.maisons, *(C.MaisonDeLot(*m) for m in maisons))}
    monde.cites = {**monde.cites, CHAMBERY: C.replace(cite, maisons=tuple(lots[lot] for lot in sorted(lots)))}


def _metiers_seuls(monde, jours):
    """Des jours où seuls les métiers travaillent : ni récolte, ni repas, ni mort."""
    for _ in range(jours):
        T.avancer(monde)
        monde.ticks_ecoules += 1


def _assieger(monde):
    monde.guerres = [guerre.Guerre(0, "grande-1", SAVOIE, 0)]
    monde.armees = [guerre.Armee(0, "grande-1", CHAMBERY, 0, ((10103, 0, 500),), 1e6, 0, siege=CHAMBERY)]


# --- Les données -------------------------------------------------------------

def test_les_donnees_des_metiers():
    regles = T.charger_regles()
    assert list(regles.ateliers) == ["moulin", "four", "scierie", "forge", "tannerie", "tissage"]
    assert tuple(b for b, d in regles.biens.items() if d.get("par_habitant_kg")) == SERVIS
    # Ce qu'on bâtit en ville : les trois usages de la cité, les ateliers, puis un puits, chacun avec ses mots.
    assert list(C.usages()) == [*C.charger_regles().usages, *regles.ateliers, C.PUITS]
    assert all(d["nom"] and d["dit"] for d in C.usages().values())
    # Un bien qui demande plus de travail vaut plus de grain, et le pain ne coûte guère plus que son grain.
    prix = {b: T.juste_prix_kg(b) for b in SERVIS}
    assert prix["drap"] > prix["outils"] > prix["cuir"] > prix["planches"] > prix["pain"] > 0


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("biens", "cuir", "effets"), {}, "un bien sans usage"),
    (("biens", "cuir", "effets"), {"bonheur": 0.1}, "ne lit pas"),
    (("biens", "drap", "effets"), {"mort_ordinaire": -1}, "au-dessus de"),
    (("biens", "farine"), {"nom": "Farine", "par_habitant_kg": 0}, None),
    (("ateliers", "four", "matieres"), {"fagots": 0.6}, "ni habitant ni atelier"),
    (("ateliers", "four", "matieres"), {"farine": 0.75, "fagots": 0.6, "tourbe": 1.0}, "ne vient de nulle part"),
    (("ateliers", "moulin", "matieres"), {"pain": 1.0}, "se fait plus tard"),
    (("ateliers", "moulin", "matieres"), {}, "ne sort pas de rien"),
    (("ateliers", "forge", "metier"), "tanneurs", "un métier par atelier"),
    (("ateliers", "forge", "produit"), "epees", "inconnu"),
    (("matieres", "fer", "source"), "ciel", "inconnue"),
    (("matieres", "laine", "par_km2_et_par_an"), 0, "positif"),
    (("matieres", "tourbe"), {"source": "pays", "garde_jours": 1, "kg_par_journee": 1, "km": 1, "par_km2_et_par_an": 1}, "un atelier et un seul"),
    (("halle", "part_a_vendre"), 1.5, "une part de 0 à 1"),
    (("droits", "mouture"), True, "positif"),
    (("depart", "parts", "four"), 0.9, "leur somme"),
    (("depart", "places", "four"), "partout", "une place par part"),
    (("depart", "rues"), {"Rue Basse": "taverne"}, "atelier inconnu"),
    (("ia", "urgente_a"), 0.95, "au plus pourvue_a"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    assert T.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    if motif is None:  # contre-épreuve : un bien que le four emploie n'a pas besoin d'habitants
        assert T.lire_regles(document)
        return
    with pytest.raises(T.MetiersInvalides, match=motif):
        T.lire_regles(document)


# --- Le premier jour ----------------------------------------------------------

def test_la_ville_de_1400_a_ses_metiers(depart):
    regles, site, ville = T.charger_regles(), site_de(CHAMBERY), C.lire_cite(depart, CHAMBERY)
    pris = T.usages_de_1400(CHAMBERY, ville.foyers)
    # Chaque atelier est une échoppe bâtie de 1400, et sa part des échoppes est celle des données.
    echoppes = [m["lot"] for m in site.base(ville.foyers)["maisons"] if site.lots[m["lot"]].usage == "echoppe"]
    assert set(pris) < set(echoppes) and len(echoppes) > 100
    for usage, part in regles.depart["parts"].items():
        assert sum(u == usage for u in pris.values()) == round(part * len(echoppes)) > 0
    # Les tanneurs cherchent la rivière, les tisserands les ruelles : loin de la halle.
    metres = {lot: T._metres(CHAMBERY, 1, T.facade(site.lots[lot])) for lot in echoppes}
    moyenne = lambda lots, quoi: math.fsum(getattr(metres[l], quoi) for l in lots) / len(lots)
    assert moyenne([l for l in pris if pris[l] == "tannerie"], "riviere") < 0.7 * moyenne(echoppes, "riviere")
    assert moyenne([l for l in pris if pris[l] == "tissage"], "halle") > 1.3 * moyenne(echoppes, "halle")
    # Les gens de métier sont des habitants : ils quittent les champs, personne n'apparaît.
    cellule, etat = depart.cells[CHAMBERY], depart.metiers[CHAMBERY]
    gens = lire_habitants_par_metier(cellule)
    assert sum(gens.values()) == cellule.population
    for usage, atelier in regles.ateliers.items():
        assert gens[atelier["metier"]] == c.TAILLE_FOYER * sum(f for u, _p, f, _kg in etat.ouverts if u == usage) > 0
    # Un foyer de marchands pour tant de foyers servis : les boutiques ouvrent entières, jamais au-delà.
    servis = ville.foyers / regles.marchands["foyers_servis"]
    assert 0.9 * servis < gens["marchands"] / c.TAILLE_FOYER <= servis
    # Le moulin et le four de la ville, dessinés parmi ses communs, travaillent.
    assert {p for _u, p, _f, _kg in etat.ouverts if isinstance(p, str)} == {
        T.commun(site, "moulin")["nom"], T.commun(site, "four")["nom"]}
    # Les autres villes du monde n'ont pas de métiers, et l'état se relit tel quel.
    assert set(depart.metiers) == {CHAMBERY}
    document = depart.to_dict()["metiers"][str(CHAMBERY)]
    assert json.loads(json.dumps(document)) == document and set(document["halle"]) == {*regles.biens, *regles.matieres}


def test_le_premier_jour_est_deja_a_son_rythme(monde):
    """Soixante jours de métiers seuls ne changent presque rien : le départ n'est ni une disette ni un trésor."""
    avant = {b: _couverture(monde, b) for b in SERVIS}
    assert all(0.2 < part <= 1 for part in avant.values()) and avant["pain"] < 0.5
    villages = {b: _couverture(monde, b, rang=1) for b in ("outils", "cuir", "drap")}
    assert all(0 < part < 0.2 for part in villages.values())
    grain = contenus_des_paniers((monde.cells[CHAMBERY].lieux[0],), NOURRITURE)[0]
    _metiers_seuls(monde, 60)
    for bien in SERVIS:
        assert _couverture(monde, bien) == pytest.approx(avant[bien], abs=0.02), bien
    for bien, part in villages.items():
        assert _couverture(monde, bien, rang=1) == pytest.approx(part, abs=0.02), bien
    # Le pain rend son grain : seuls les droits du maître quittent le panier, et ce que les villages paient y entre.
    apres = contenus_des_paniers((monde.cells[CHAMBERY].lieux[0],), NOURRITURE)[0]
    assert 0 < grain - apres < monde.greniers[SAVOIE][NOURRITURE]


def test_chaque_maison_loge_son_foyer_avant_d_en_serrer_deux():
    assert T.loger({5: 1, 7: 3, 9: 2}, 0) == {5: 0, 7: 0, 9: 0}
    assert T.loger({5: 1, 7: 3, 9: 2}, 4) == {5: 1, 7: 2, 9: 1}
    assert T.loger({5: 1, 7: 3, 9: 2}, 6) == {5: 1, 7: 3, 9: 2}
    assert T.loger({5: 1, 7: 3, 9: 2}, 8) == {5: 2, 7: 4, 9: 2}  # pleines, elles se serrent à tour de rôle
    assert T.loger({}, 4) == {}


# --- Les kilos ----------------------------------------------------------------

def _photo(monde):
    """Ce que la ville et sa province ont au soir : les biens et matières, ce qui sert, et tout le grain des métiers."""
    etat, cellule = monde.metiers[CHAMBERY], monde.cells[CHAMBERY]
    grain = [l.stocks[NOURRITURE] for l in cellule.lieux] + [monde.greniers[SAVOIE].get(NOURRITURE, 0.0),
                                                             etat.halle["farine"], etat.halle["pain"] * 0.75]
    return {"stocks": dict(etat.halle), "service": {b: math.fsum(kg) for b, kg in etat.en_service.items()},
            "tires": dict(etat.tires), "grain": math.fsum(grain), "cellule": cellule.stocks[NOURRITURE],
            "paniers": math.fsum(l.stocks[NOURRITURE] for l in cellule.lieux),
            "coupe": monde.cites.get(CHAMBERY, C.Cite()).bois_coupe_kg}


def _verifier_le_jour(monde, avant, apres, emporte):
    """Chaque kilo du jour a une source et une suite, d'après le registre des flux : rien ne se crée, rien ne se perd.

    `avant` et `apres` : les photos prises autour des métiers. `emporte` : ce que les chantiers et le feu avaient déjà pris ce jour.
    """
    regles, flux = T.charger_regles(), monde.flux.jours[monde.ticks_ecoules].metiers[CHAMBERY]
    kg = lambda poste, bien: flux.get(poste, {}).get(bien, 0.0)
    presque = lambda valeur: pytest.approx(valeur, abs=1e-6)
    assert _emporte(monde) == emporte
    for bien in {**regles.biens, **regles.matieres}:
        entre, sort = kg("apporte", bien) + kg("fait", bien), kg("employe", bien) + kg("a_la_ville", bien) + kg("vendu", bien)
        assert apres["stocks"][bien] - avant["stocks"][bien] == presque(entre - sort), bien
        assert apres["stocks"][bien] > -1e-6, bien
    for bien in SERVIS:
        assert apres["service"][bien] - avant["service"][bien] == presque(kg("a_la_ville", bien) + kg("vendu", bien) - kg("use", bien)), bien
    for matiere in regles.matieres:
        assert apres["tires"].get(matiere, 0.0) - avant["tires"].get(matiere, 0.0) == presque(kg("apporte", matiere)), matiere
    # Un bien ne sort pas de rien : ses matières y sont, à leur recette.
    for atelier in regles.ateliers.values():
        for matiere, par_kg in atelier["matieres"].items():
            assert kg("employe", matiere) == presque(par_kg * kg("fait", atelier["produit"])), matiere
    # Le bois d'œuvre de la scierie est coupé dans la futaie du site, celle des chantiers.
    assert apres["coupe"] - avant["coupe"] == presque(kg("apporte", "bois"))
    # Le grain ne fait que changer de panier, et la cellule reste la somme de ses lieux.
    assert apres["grain"] == presque(avant["grain"])
    assert apres["cellule"] - avant["cellule"] == presque(apres["paniers"] - avant["paniers"])


def _emporte(monde):
    """Les kilos que la ville a déjà perdus aujourd'hui avant que ses métiers travaillent : à la halle, les planches des chantiers ; chez les gens, ce qui a brûlé."""
    jour = monde.flux.jours.get(monde.ticks_ecoules)
    postes = {} if jour is None else jour.metiers.get(CHAMBERY, {})
    return {poste: dict(postes[poste]) for poste in ("au_chantier", "brule") if poste in postes}


def _vivre(monde, jours, monkeypatch, gestes=()):
    """Tant de jours du vrai moteur, l'IA jouant tous les pays, chaque journée de métiers vérifiée.

    Rend `(photo d'avant, photo d'après, ce que les chantiers et le feu ont pris)` pour chaque jour.
    """
    maisons, vecus, rng, vrai = toutes_les_maisons_de_l_ia(monde), [], random.Random(0), T.avancer

    def avancer(m):
        avant, emporte = _photo(m), _emporte(m)
        vrai(m)
        vecus.append((avant, _photo(m), emporte))
        _verifier_le_jour(m, *vecus[-1])

    monkeypatch.setattr(T, "avancer", avancer)
    for geste in gestes:
        recevoir_intention(monde, geste)
    for _ in range(jours):
        jauges.avant_le_tick(monde)
        ia.jouer_ia(monde, [], maisons)
        engine.tick(monde, rng, numero_tick=monde.ticks_ecoules)
    assert len(vecus) == jours
    return vecus


def _verifier_la_duree(vecus):
    """D'un soir au matin suivant, la halle ne perd que les planches des chantiers, et les gens que ce qui a brûlé ; et chaque matière est vraiment venue."""
    regles = T.charger_regles()
    for (_a, soir, _e), (matin, _s, emporte) in zip(vecus, vecus[1:]):
        for ou, poste in (("stocks", "au_chantier"), ("service", "brule")):
            for bien, kg in soir[ou].items():
                assert kg - matin[ou][bien] == pytest.approx(emporte.get(poste, {}).get(bien, 0.0), abs=1e-9), (ou, bien)
    for matiere in regles.matieres:
        assert vecus[-1][1]["tires"][matiere] > vecus[0][0]["tires"].get(matiere, 0.0), f"{matiere} : rien n'est venu"


def _jours_de_feu(monde, vecus):
    """Les jours où un feu a pris aux gens de leurs biens et de leur grain : ceux des incendies que la ville a connus."""
    brules = {jour: emporte["brule"] for jour, (*_photos, emporte) in enumerate(vecus) if "brule" in emporte}
    incendies = {i.tick: i.grain_kg for i in monde.quartiers[CHAMBERY].incendies}
    assert {jour: brule["grain"] for jour, brule in brules.items()} == incendies
    assert all(kg > 0 for brule in brules.values() for kg in brule.values()) and all(set(SERVIS) - set(brule) == {"pain"} for brule in brules.values())
    return sorted(incendies)


def test_chaque_bien_garde_ses_kilos(riche, monkeypatch):
    """Vingt jours du vrai moteur, avec l'IA, un chantier qui emporte des planches et un feu qui en brûle."""
    riche.graine_des_villes = plans_de_ville.ciel(Q.relever(C.lire_cite(riche, CHAMBERY), 2185), 5, feu=True)
    lot, au_depart = _nus(riche)[0], riche.metiers[CHAMBERY].halle["planches"]
    planches = C.devis(riche, SAVOIE, CHAMBERY, "maison", lot, "forge")["planches_kg"]
    vecus = _vivre(riche, 20, monkeypatch, [_batir(lot, "forge")])
    # Le chantier s'ouvre avant la première journée des métiers.
    assert vecus[0][2] == {"au_chantier": {"planches": planches}} and planches > 0
    assert vecus[0][0]["stocks"]["planches"] == pytest.approx(au_depart - planches)
    assert 5 in _jours_de_feu(riche, vecus)
    _verifier_la_duree(vecus)


@pytest.mark.longue
def test_chaque_bien_garde_ses_kilos_pendant_un_an(riche, monkeypatch):
    """Une année du monde avec l'IA, qui bâtit des ateliers et emporte des planches, et avec les feux de son ciel."""
    vecus = _vivre(riche, c.CALENDAR_DAYS_PER_YEAR, monkeypatch)
    assert {m.usage for m in riche.cites[CHAMBERY].maisons} & set(T.charger_regles().ateliers), "l'IA n'a bâti aucun atelier"
    assert sum("au_chantier" in emporte for *_x, emporte in vecus) > 1, "aucun chantier n'a pris de planches"
    assert _jours_de_feu(riche, vecus), "aucun feu dans l'année"
    _verifier_la_duree(vecus)


@pytest.mark.parametrize("quoi", ["pain", "planches", "outils", "cuir", "drap", "farine", "bois", "fagots", "charbon", "fer", "peaux",
                                  "laine", "grain", "service", "coupe"])
def test_un_kilo_perdu_casse_la_preuve(monde, quoi):
    """Contre-épreuve : la vérification du jour voit un seul kilo ôté, où qu'il soit."""
    avant = _photo(monde)
    T.avancer(monde)
    apres = _photo(monde)
    _verifier_le_jour(monde, avant, apres, {})
    fausse = copy.deepcopy(apres)
    if quoi == "service":
        fausse["service"]["drap"] -= 1
    elif quoi in ("grain", "coupe"):
        fausse[quoi] -= 1
    else:
        fausse["stocks"][quoi] -= 1
    with pytest.raises(AssertionError):
        _verifier_le_jour(monde, avant, fausse, {})


# --- L'usage : la ville vit autrement --------------------------------------------

def _sans_metiers(monde):
    """La même ville où personne ne moud, ne cuit ni ne forge : tous aux champs, et rien en service."""
    monde.metiers = {}
    monde.modificateurs = [p for p in monde.modificateurs if not p.source.startswith("atelier:")]
    T.ecrire_habitants_par_metier(monde.cells[CHAMBERY], {c.METIER_PAYSANS: monde.cells[CHAMBERY].population})
    return monde


def _bourg_vecu(monde, jours, monkeypatch):
    """Ce que le bourg a récolté et enterré en tant de jours, sans IA."""
    bilan, bourg, rng, mourir = {"recolte": 0.0, "morts": 0}, monde.cells[CHAMBERY].lieux[0], random.Random(0), engine._apply_mortality

    def compter(cellule, *facteurs):
        avant = bourg.population
        mourir(cellule, *facteurs)
        bilan["morts"] += avant - bourg.population

    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_apply_mortality", compter)
        for tick in range(jours):
            engine.tick(monde, rng, numero_tick=tick)
            bilan["recolte"] += monde.flux.jours[tick].recoltes[CHAMBERY][0]
    return bilan | {"grenier": monde.greniers[SAVOIE][NOURRITURE], "habitants": bourg.population}


def _comparer(depart, jours, monkeypatch):
    avec = _bourg_vecu(copy.deepcopy(depart), jours, monkeypatch)
    sans = _bourg_vecu(_sans_metiers(copy.deepcopy(depart)), jours, monkeypatch)
    assert avec["morts"] < 0.95 * sans["morts"] and sans["morts"] > 0
    assert avec["recolte"] > 1.02 * sans["recolte"]
    assert avec["grenier"] > 1.05 * sans["grenier"]
    return avec, sans


def test_la_meme_ville_sans_forge_ni_moulin_ni_four_vit_moins_bien(depart, monkeypatch):
    _comparer(depart, 30, monkeypatch)


@pytest.mark.longue
def test_un_an_plus_tard_les_deux_villes_n_ont_pas_les_memes_habitants(depart, monkeypatch):
    avec, sans = _comparer(depart, c.CALENDAR_DAYS_PER_YEAR, monkeypatch)
    assert avec["habitants"] > sans["habitants"]


def test_un_effet_suit_ce_que_les_gens_ont(monde):
    """Le pain manque, son effet s'en va le jour même ; un cuir s'use, le sien décroît ; ce qui dure garde son premier jour."""
    regles = T.charger_regles()
    effet = lambda bien, grandeur, rang=0: next((p for p in monde.modificateurs if p.identifiant == f"{bien}-{grandeur}"
                                                 and p.cible == ("lieu", CHAMBERY, rang)), None)
    for bien in SERVIS:
        for grandeur, valeur in regles.biens[bien]["effets"].items():
            pose = effet(bien, grandeur)
            assert pose.valeur == pytest.approx(valeur * round(_couverture(monde, bien), 2), abs=1e-4) and pose.nom == regles.biens[bien]["effet"]
    assert M.facteur(monde, "mort_ordinaire", CHAMBERY, 0) == pytest.approx(
        1 + effet("pain", "mort_ordinaire").valeur + effet("drap", "mort_ordinaire").valeur)
    # Le commerce se lit au bourg : aucun village ne porte le sien. Les villages n'achètent ni pain ni planches.
    assert effet("cuir", "commerce", 1) is None and effet("cuir", "levee", 1).valeur > 0 and effet("pain", "mort_ordinaire", 1) is None
    # Plus un sac de grain dans la province : plus de farine, plus de pain, plus d'effet.
    cellule, cuir = monde.cells[CHAMBERY], effet("cuir", "levee").valeur
    monde.ticks_ecoules = 5
    for lieu in cellule.lieux:
        T._verser((lieu, cellule), -contenus_des_paniers((lieu,), NOURRITURE)[0])
    T.avancer(monde)
    T.avancer(monde)
    assert effet("pain", "mort_ordinaire") is None and _couverture(monde, "pain") == 0
    assert monde.metiers[CHAMBERY].arrets["moulin"] == ("sans_matiere", "grain")
    # Sans peaux, le cuir de la halle s'écoule, puis celui des gens s'use.
    monde.metiers = {CHAMBERY: T.replace(monde.metiers[CHAMBERY], halle={**monde.metiers[CHAMBERY].halle, "peaux": 0.0, "cuir": 0.0})}
    _assieger(monde)
    _metiers_seuls(monde, 60)
    assert 0 < effet("cuir", "levee").valeur < cuir and effet("cuir", "levee").debut == 0


# --- La place ------------------------------------------------------------------

def test_la_place_change_ce_qu_un_atelier_fait(monde):
    """Loin de la halle, de la porte et de l'eau, les mêmes bras font moins ; les parts de la journée le disent."""
    prevoir = {usage: {lot: T.prevoir(monde, CHAMBERY, lot, usage) for lot in _nus(monde)} for usage in ("four", "forge", "tannerie")}
    for usage, lots in prevoir.items():
        pire, mieux = (choisir(lots.values(), key=lambda p: p["kg_par_jour"]) for choisir in (min, max))
        assert mieux["kg_par_jour"] > 1.05 * pire["kg_par_jour"] > 0, usage
        assert mieux["halle_m"] < pire["halle_m"] or usage == "tannerie" and mieux["riviere_m"] < pire["riviere_m"]
        for p in lots.values():
            parts = [p[f"part_{quoi}"] for quoi in ("en_chemin", "a_la_matiere", "a_la_halle", "a_l_eau", "a_l_etabli")]
            assert all(0 <= part <= 1 for part in parts) and math.fsum(parts) == pytest.approx(1)
            # Tous portent leur ouvrage à la halle ; seul le tanneur, de ces trois, porte aussi son eau.
            assert p["part_a_la_halle"] > 0 and (p["part_a_l_eau"] > 0) == (usage == "tannerie")
    # Un second foyer double les bras, un logis n'est pas un atelier.
    lot = next(l for l in _nus(monde) if C.lire_cite(monde, CHAMBERY).lots[l].foyers > 1)
    assert T.prevoir(monde, CHAMBERY, lot, "forge", 2)["kg_par_jour"] == pytest.approx(2 * T.prevoir(monde, CHAMBERY, lot, "forge")["kg_par_jour"])
    assert T.prevoir(monde, CHAMBERY, lot, "logis") is None


def test_un_moulin_veut_le_bord_de_l_eau(riche):
    sec = [lot for lot in _nus(riche) if T.refus_de_la_place(CHAMBERY, C.lire_cite(riche, CHAMBERY).lots[lot], "moulin")]
    mouille = [lot for lot in _nus(riche) if lot not in sec]
    assert len(sec) > 100 and len(mouille) >= 5
    with pytest.raises(IntentionRefusee, match="trop loin de la rivière"):
        recevoir_intention(riche, _batir(sec[0], "moulin"))
    assert "trop loin de la rivière" in C.devis(riche, SAVOIE, CHAMBERY, "maison", sec[0], "moulin")["refus"]
    recevoir_intention(riche, _batir(sec[0], "forge"))
    recevoir_intention(riche, _batir(mouille[0], "moulin"))


def test_un_atelier_neuf_fait_ce_que_sa_prevision_annonce(riche):
    """Du geste au produit : le chantier prend ses planches, un foyer s'y loge, quitte les champs et forge ce qui était prévu."""
    lot = next(l for l in _nus(riche) if C.lire_cite(riche, CHAMBERY).lots[l].foyers > 1)
    prevu = C.devis(riche, SAVOIE, CHAMBERY, "maison", lot, "forge")["atelier"]
    avant, rng = lire_habitants_par_metier(riche.cells[CHAMBERY])["forgerons"], random.Random(0)
    faits = math.fsum(kg for u, _p, _f, kg in riche.metiers[CHAMBERY].ouverts if u == "forge")
    recevoir_intention(riche, _batir(lot, "forge"))
    for tick in range(40):
        engine.tick(riche, rng, numero_tick=tick)
        if any(m.lot == lot for m in riche.cites[CHAMBERY].maisons):
            break
    else:
        raise AssertionError("le chantier n'a pas fini")
    (ici,) = [o for o in riche.metiers[CHAMBERY].ouverts if o[1] == lot]
    assert ici[:3] == ("forge", lot, 1) == ("forge", lot, prevu["foyers"])
    assert ici[3] == pytest.approx(prevu["kg_par_jour"], rel=1e-6)
    assert math.fsum(kg for u, _p, _f, kg in riche.metiers[CHAMBERY].ouverts if u == "forge") > faits
    assert lire_habitants_par_metier(riche.cells[CHAMBERY])["forgerons"] == avant + c.TAILLE_FOYER


def _fait(monde, usage):
    """Ce que tous les ateliers de cet usage font en un jour, une fois la ville à son nouveau rythme."""
    _metiers_seuls(monde, 45)
    return math.fsum(kg for u, _p, _f, kg in monde.metiers[CHAMBERY].ouverts if u == usage)


@pytest.mark.parametrize("usage, frein", [("moulin", None), ("four", "farine"), ("scierie", "halle_pleine"), ("forge", None), ("tannerie", None)])
def test_la_prevision_dit_ce_que_la_ville_en_tirera_vraiment(monde, usage, frein):
    """Un four de plus ne cuit rien tant que la farine manque, et l'on n'a pas besoin d'une troisième scierie : cela se lit avant de bâtir."""
    ville, temoin = C.lire_cite(monde, CHAMBERY), copy.deepcopy(monde)
    lot = next(l for l in _nus(monde) if T.refus_de_la_place(CHAMBERY, ville.lots[l], usage) is None)
    prevu = T.prevoir(monde, CHAMBERY, lot, usage)
    assert prevu["frein"] == frein and prevu["kg_par_jour"] > 0
    assert prevu["utile_kg_par_jour"] == (0 if frein else prevu["kg_par_jour"]) <= max(prevu["manque_kg_par_jour"], 0)
    _ajouter(monde, (lot, usage, 1))
    gagne = _fait(monde, usage) - _fait(temoin, usage)
    assert gagne == pytest.approx(prevu["utile_kg_par_jour"], rel=0.02, abs=2 if usage == "scierie" else 1e-6)


def test_la_prevision_compte_ce_qui_reste_de_chaque_matiere(monde):
    regles, lot = T.charger_regles(), _nus(monde)[0]
    # Le pays donne tant de peaux par jour, les tanneries en prennent leur part à plein : le reste est à prendre.
    (peaux,) = T.prevoir(monde, CHAMBERY, lot, "tannerie")["matieres"]
    plein = math.fsum(a.kg_par_jour for a in _travail(monde).ateliers["tannerie"])
    recette, ville = regles.ateliers["tannerie"]["matieres"]["peaux"], C.lire_cite(monde, CHAMBERY)
    donne = T.limite_du_jour(monde, CHAMBERY, regles, ville, _travail(monde).etables, {}, "peaux")
    assert (peaux["matiere"], peaux["nom"]) == ("peaux", "Peaux") and peaux["reste_kg_par_jour"] > 0
    assert peaux["reste_kg_par_jour"] == pytest.approx(donne - recette * plein)
    assert peaux["kg_par_jour"] == pytest.approx(recette * T.prevoir(monde, CHAMBERY, lot, "tannerie")["kg_par_jour"])
    # Le grain n'est compté nulle part au jour : il y en a tant qu'il y en a. La farine, elle, est toute aux fours.
    bord = next(l for l in _nus(monde) if T.refus_de_la_place(CHAMBERY, ville.lots[l], "moulin") is None)
    assert [(m["matiere"], m["reste_kg_par_jour"]) for m in T.prevoir(monde, CHAMBERY, bord, "moulin")["matieres"]] == [("grain", None)]
    assert {m["matiere"]: m["reste_kg_par_jour"] for m in T.prevoir(monde, CHAMBERY, lot, "four")["matieres"]}["farine"] == 0
    # Une mine vide retient une forge de plus ; et sur un lot qui en porte déjà une, on ne se compte pas deux fois.
    assert T.prevoir(monde, CHAMBERY, lot, "forge")["frein"] is None
    monde.metiers = {CHAMBERY: T.replace(monde.metiers[CHAMBERY], tires={"fer": regles.matieres["fer"]["gisement_kg"]})}
    assert (T.prevoir(monde, CHAMBERY, lot, "forge")["frein"], T.prevoir(monde, CHAMBERY, lot, "forge")["utile_kg_par_jour"]) == ("fer", 0)
    tannee = next(a.place for a in _travail(monde).ateliers["tannerie"])
    sur_place = T.prevoir(monde, CHAMBERY, tannee, "tannerie", ville.maisons[tannee].niveau)
    assert sur_place["matieres"][0]["reste_kg_par_jour"] > peaux["reste_kg_par_jour"]


def test_deux_moulins_de_plus_donnent_du_pain_a_plus_de_monde(monde):
    """La farine est le goulot de 1400 : des moulins de plus, sans un four de plus, et le pain gagne la ville."""
    avant = _couverture(monde, "pain")
    assert monde.metiers[CHAMBERY].arrets["four"] == ("sans_matiere", "farine")
    lots = [lot for lot in _nus(monde) if T.refus_de_la_place(CHAMBERY, C.lire_cite(monde, CHAMBERY).lots[lot], "moulin") is None]
    _ajouter(monde, *((lot, "moulin", 1) for lot in lots[:2]))
    _metiers_seuls(monde, 2)
    assert _couverture(monde, "pain") > 1.4 * avant


# --- Ce qui arrête un atelier -------------------------------------------------------

def test_dans_une_place_assiegee_rien_n_entre_et_le_moulin_est_dehors(monde):
    _assieger(monde)
    tires, flux = dict(monde.metiers[CHAMBERY].tires), monde.flux
    _metiers_seuls(monde, 3)
    etat = monde.metiers[CHAMBERY]
    assert etat.tires == tires and etat.arrets["moulin"] == ("hors_les_murs", None)
    # Sans farine, les fours s'éteignent ; la forge vit de ce qu'elle a en réserve, et rien ne se vend dehors.
    assert _couverture(monde, "pain") == 0 and etat.arrets["four"] == ("sans_matiere", "farine")
    assert any(u == "forge" for u, *_x in etat.ouverts) and all("vendu" not in j.metiers.get(CHAMBERY, {}) for j in flux.jours.values())
    murs = {a.place: a.dans_les_murs for liste in _travail(monde).ateliers.values() for a in liste}
    assert murs[T.commun(site_de(CHAMBERY), "moulin")["nom"]] is False and all(murs[p] for _u, p, _f, _kg in etat.ouverts)


def test_une_mine_vide_eteint_les_forges_et_rend_les_bras_aux_champs(monde):
    regles, etat = T.charger_regles(), monde.metiers[CHAMBERY]
    mine = regles.matieres["fer"]["gisement_kg"]
    monde.metiers = {CHAMBERY: T.replace(etat, tires={"fer": mine - 50.0})}
    _metiers_seuls(monde, 60)
    etat = monde.metiers[CHAMBERY]
    assert etat.tires["fer"] == pytest.approx(mine) and etat.halle["fer"] == pytest.approx(0, abs=1e-6)
    assert etat.arrets["forge"] == ("sans_matiere", "fer") and not any(u == "forge" for u, *_x in etat.ouverts)
    assert "forgerons" not in lire_habitants_par_metier(monde.cells[CHAMBERY])
    # Aucun atelier de plus n'y ferait rien : l'IA ne bâtit pas de forge.
    _ajouter(monde, *((lot, usage, 3) for lot, usage in zip(_nus(monde), ("four", "tannerie", "tissage") * 40)))
    voulu = T.atelier_voulu(monde, CHAMBERY)
    assert voulu is None or voulu[0] != "forge"


def test_une_halle_pleine_ferme_les_ateliers(monde):
    regles, etat = T.charger_regles(), monde.metiers[CHAMBERY]
    plein = T._garde_kg(regles, "planches", _populations(monde))
    monde.metiers = {CHAMBERY: T.replace(etat, halle={**etat.halle, "planches": plein + 1e4})}
    T.avancer(monde)
    assert monde.metiers[CHAMBERY].arrets["scierie"] == ("halle_pleine", None)
    assert "scieurs" not in lire_habitants_par_metier(monde.cells[CHAMBERY])


def test_les_chantiers_prennent_leurs_bras_avant_les_ateliers(monde):
    """Quand presque toute la ville porte des pierres, les ateliers ferment, et ils le disent."""
    cellule = monde.cells[CHAMBERY]
    T.ecrire_habitants_par_metier(cellule, {c.METIER_OUVRIERS: _populations(monde)[0] - 12,
                                            c.METIER_PAYSANS: cellule.population - _populations(monde)[0] + 12})
    T.avancer(monde)
    etat, gens = monde.metiers[CHAMBERY], lire_habitants_par_metier(cellule)
    assert sum(gens.values()) == cellule.population and sum(n for m, n in gens.items() if m not in (c.METIER_OUVRIERS, c.METIER_PAYSANS)) <= 12
    assert etat.arrets["forge"] == ("sans_bras", None)


# --- L'IA ------------------------------------------------------------------------------

def test_l_ia_ouvre_l_atelier_qui_manque_a_sa_meilleure_place(riche):
    (fiche,) = [m for m in ia.maisons_de_l_ia(riche) if ia._cle_du_grenier(m) == SAVOIE]
    proposition = ia._proposition_de_cite(riche, fiche, SAVOIE, CHAMBERY, K.CONFIES)
    # Le pain manque, mais les fours attendent la farine : c'est un moulin qu'il faut, et le meilleur bord de l'eau.
    usage, lot, part, amenager = T.atelier_voulu(riche, CHAMBERY)
    assert usage == "moulin" and not amenager and part == pytest.approx(_couverture(riche, "pain"), abs=1e-6)
    bords = [l for l in _nus(riche) if T.refus_de_la_place(CHAMBERY, C.lire_cite(riche, CHAMBERY).lots[l], "moulin") is None]
    assert lot == max(bords, key=lambda l: T.prevoir(riche, CHAMBERY, l, "moulin")["kg_par_jour"])
    assert proposition["intention"] == _batir(lot, "moulin")
    assert proposition["raison"]["regle"] == "atelier_du_bien_qui_manque" and proposition["raison"]["part_du_besoin_couverte"] == part
    # Sans grain au-delà de sa réserve, elle n'ouvre rien : aucun passe-droit.
    riche.greniers[SAVOIE][NOURRITURE] = 0.0
    assert ia._proposition_de_cite(riche, fiche, SAVOIE, CHAMBERY, K.CONFIES) is None


def test_l_ia_s_arrete_quand_la_ville_est_pourvue(monde):
    """Atelier après atelier, le bien le moins couvert monte, et l'IA finit par ne plus rien vouloir.

    Une boutique sans chalands change d'usage avant qu'on bâtisse sur un lot nu ; un moulin, lui, veut le bord de l'eau.
    """
    parts, usages, amenages = [], [], []
    while (voulu := T.atelier_voulu(monde, CHAMBERY)) is not None:
        usage, lot, part, amenager = voulu
        ville = C.lire_cite(monde, CHAMBERY)
        assert amenager == (lot in ville.maisons) and (not amenager or ville.maisons[lot].usage == "echoppe")
        parts.append(part)
        usages.append(usage)
        amenages.append(amenager)
        _ajouter(monde, (lot, usage, 3))
        assert len(parts) < 100, "l'IA bâtit sans fin"
    assert parts[0] < 0.5 and parts[-1] < T.charger_regles().ia["pourvue_a"] and set(usages) == {"moulin", "four", "forge", "tannerie", "tissage"}
    assert not any(a for a, usage in zip(amenages, usages) if usage == "moulin") and all(a for a, usage in zip(amenages, usages) if usage != "moulin")
    regles, ateliers = T.charger_regles(), _travail(monde).ateliers
    for usage in ("four", "forge", "tannerie", "tissage", "scierie"):
        assert T.part_du_besoin(regles, usage, ateliers, _populations(monde))[0] >= regles.ia["pourvue_a"], usage


# --- Le service ---------------------------------------------------------------------------

def test_le_service_dit_les_metiers(depart):
    with ServeurMonde(("127.0.0.1", 0), 0, 0) as service:
        fil = threading.Thread(target=service.serve_forever, daemon=True)
        fil.start()
        lire = lambda chemin: requete_service(service.server_address[1], chemin)[:2]
        try:
            statut, document = lire(f"/cite/metiers?cell={CHAMBERY}")
            assert statut == HTTPStatus.OK and document["tick"] == 0
            assert document == json.loads(json.dumps(T.document_des_metiers(service.world, CHAMBERY)))
            assert lire(f"/cite/metiers?cell={BISKRA}")[0] == HTTPStatus.NOT_FOUND
            assert lire("/cite/metiers?cell=x")[0] == HTTPStatus.BAD_REQUEST
            nu = _nus(service.world)[0]
            devis = lire(f"/cite/devis?cell={CHAMBERY}&maison={SAVOIE}&ouvrage=maison&lot={nu}&usage=forge")[1]
            assert devis["atelier"]["produit"] == "outils" and devis["atelier"]["kg_par_jour"] > 0
            requete_service(service.server_address[1], "/tick?n=2", methode="POST")
            document = lire(f"/cite/metiers?cell={CHAMBERY}")[1]
        finally:
            service.shutdown()
            fil.join(timeout=5)
    regles = T.charger_regles()
    # Chaque atelier dit où il est, qui y travaille et ce qu'il a fait ; les kilos des ateliers font ceux du mois.
    for metier in document["metiers"]:
        siens = [a for a in document["ateliers"] if a["metier"] == metier["metier"]]
        if metier["produit"] is not None:
            assert metier["ateliers"] == len(siens) and metier["ouverts"] == sum(a["ouvert"] for a in siens)
            assert metier["personnes"] == c.TAILLE_FOYER * sum(a["foyers"] for a in siens if a["ouvert"])
            assert document["flux_30j"]["fait"][metier["produit"]] >= math.fsum(a["fait_kg"] for a in siens) > 0
    assert all((a["lot"] is None) != (a["commun"] is None) and a["ouvert"] == (a["arret"] is None) for a in document["ateliers"])
    # Tous les foyers ont un toit, et les biens disent ce qui manque.
    assert sum(l["foyers"] for l in document["logis"]) == document["foyers"]
    assert {b["bien"] for b in document["biens"] if b["couverture"] is not None} == set(SERVIS)
    assert [m["matiere"] for m in document["matieres"]] == list(regles.matieres)
    assert {"apporte", "fait", "employe", "a_la_ville", "vendu", "use", "droits", "paye"} <= set(document["flux_30j"])


def test_les_vivres_servis_disent_la_faim(monde):
    """Ce que mange un habitant du bourg : sa ration et sa réserve quand il en a, les jours sans et ce qui lui manque ensuite."""
    bourg = min(monde.cells[CHAMBERY].lieux, key=lambda l: l.rang)
    repus = T.document_des_metiers(monde, CHAMBERY)["vivres"]
    assert repus["ration_kg"] == c.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK and (repus["faim_jours"], repus["dette_jours"]) == (0, 0)
    assert repus["reserve_jours"] == pytest.approx(contenus_des_paniers([bourg], NOURRITURE)[0] / (bourg.population * repus["ration_kg"])) and repus["reserve_jours"] > 1
    ecrire_stock_marchandise(monde.cells[CHAMBERY], NOURRITURE, 0.0)
    for lieu in monde.cells[CHAMBERY].lieux:
        ecrire_stock_marchandise(lieu, NOURRITURE, 0.0)
    engine._apply_consumption(monde.cells[CHAMBERY], monde.carte)
    engine._apply_consumption(monde.cells[CHAMBERY], monde.carte)
    affames = T.document_des_metiers(monde, CHAMBERY)["vivres"]
    # Deux jours sans rien : deux jours de faim, deux rations dues à chacun et celles des premiers morts, et une réserve qui ne couvre rien.
    assert affames["faim_jours"] == 2 and 2 <= affames["dette_jours"] < 2.01 and affames["reserve_jours"] == -affames["dette_jours"]
    assert affames["ration_kg"] == repus["ration_kg"]


FIGEES = Path(__file__).resolve().parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"


def reponses_figees():
    """nom → réponse : les métiers de la ville au soir de son deuxième jour, quand ses ateliers ont ouvert et qu'une fièvre commence."""
    monde, hasard = World.charger(rng_seed=0), random.Random(0)
    monde.graine_des_villes = plans_de_ville.ciel(Q.relever(C.lire_cite(monde, CHAMBERY), 2185), 1, fievre=True)
    for _ in range(2):
        jauges.avant_le_tick(monde)
        engine.tick(monde, hasard, numero_tick=monde.ticks_ecoules)
    return {"metiers-chambery.json": _arrondi(T.document_des_metiers(monde, CHAMBERY))}


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_metiers import figer; figer()"`, depuis `jeu/`."""
    for nom, reponse in reponses_figees().items():
        assert any(a["ouvert"] for a in reponse["ateliers"]) and any(b["ouverte"] for b in reponse["boutiques"]) and sum(l["foyers"] for l in reponse["logis"]) == reponse["foyers"]
        assert 0 < sum(l["malades"] > 0 for l in reponse["logis"]) < len(reponse["logis"])
        assert json.loads((FIGEES / nom).read_text(encoding="utf-8")) == reponse, nom


def figer():
    for nom, reponse in reponses_figees().items():
        (FIGEES / nom).write_text(json.dumps(reponse, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


def test_les_metiers_servis_ne_changent_pas_le_monde(monde):
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    assert T.document_des_metiers(monde, CHAMBERY) == T.document_des_metiers(monde, CHAMBERY)
    T.atelier_voulu(monde, CHAMBERY)
    T.prevoir(monde, CHAMBERY, _nus(monde)[0], "forge")
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant
