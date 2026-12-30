"""Le livre d'une ville dessinée (`sim/livre.py`).

- Les comptes : ce qui entre moins ce qui sort redonne le stock, au panier du bourg, au grenier du maître et à la halle,
  sur un mois du vrai moteur, l'IA jouant ; un seul kilo déplacé casse la preuve.
- Les bras : tous les habitants du bourg y sont, chacun une fois.
- Ce qui manque : la raison est la vraie. Bâtir ce que le livre demande suffit, et c'est le bon maillon.
- Les lieux : chaque ligne mène là où est la chose dont elle parle.
- Les gestes : ceux des syndics et de l'IA pour cette ville, les derniers, refus compris.
"""
import copy
from http import HTTPStatus
import json
import math
from pathlib import Path
import random
import threading

import pytest

import sim.constants as c
from sim import cite as C, consignes as K, engine, guerre, ia, livre as L, metiers as T, quartiers as Q
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.intentions import recevoir_intention
from sim.model import contenus_des_paniers, ecrire_stock_marchandise
from sim.service import ServeurMonde
from sim.siege import Degat
from sim.site1400 import site_de
from sim.tests import plans_de_ville
from sim.tests.test_cite import _arrondi
from sim.tests.test_metiers import _assieger
from sim.tests.test_monde import requete_service
from sim.world import World

CHAMBERY, SAVOIE, BISKRA = 10433, "grande-12", 10103
NOURRITURE = c.MARCHANDISE_NOURRITURE


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


def _nus(monde):
    ville = C.lire_cite(monde, CHAMBERY)
    return [lot for lot in ville.lots if lot not in ville.maisons]


def _ajouter(monde, *maisons):
    cite = monde.cites.get(CHAMBERY, C.Cite())
    lots = {m.lot: m for m in (*cite.maisons, *(C.MaisonDeLot(*m) for m in maisons))}
    monde.cites = {**monde.cites, CHAMBERY: C.replace(cite, maisons=tuple(lots[lot] for lot in sorted(lots)))}


def _stocks(monde):
    """Le grain des deux greniers et ce qui attend à la halle, au soir."""
    etat = monde.metiers[CHAMBERY]
    return {"panier": contenus_des_paniers((monde.cells[CHAMBERY].lieux[0],), NOURRITURE)[0],
            "grenier": monde.greniers[SAVOIE].get(NOURRITURE, 0.0), **etat.halle}


def _vivre(monde, jours, releve=None):
    """Tant de jours du vrai moteur, l'IA jouant tous les pays ; rend les stocks de chaque soir, le premier avant tout."""
    maisons, rng, soirs = toutes_les_maisons_de_l_ia(monde), random.Random(0), [_stocks(monde)]
    for _ in range(jours):
        ia.jouer_ia(monde, [] if releve is None else releve, maisons)
        engine.tick(monde, rng, numero_tick=monde.ticks_ecoules)
        soirs.append(_stocks(monde))
    return soirs


@pytest.fixture(scope="module")
def vecu(depart):
    """Quarante jours du monde, d'où l'on bâtit, moud, vend et lève ; un soir par jour, et le journal de l'IA."""
    monde, releve = copy.deepcopy(depart), []
    monde.greniers[SAVOIE][NOURRITURE] = 2e5
    recevoir_intention(monde, {"type": "batir_sur_un_lot", "maison": SAVOIE, "cell": CHAMBERY, "lot": _nus(monde)[0], "usage": "forge"})
    soirs = _vivre(monde, 40, releve)
    return monde, soirs, releve


# --- Les comptes ----------------------------------------------------------------

def _verifier_les_comptes(livre, avant, apres):
    """`avant`, `apres` : les stocks au premier et au dernier soir de la fenêtre des flux."""
    presque = lambda kg: pytest.approx(kg, abs=1e-3)
    for ou in ("panier", "grenier"):
        compte = livre["grain"][ou]
        assert compte["stock_kg"] == presque(apres[ou]), ou
        assert avant[ou] + math.fsum(p["kg"] for p in compte["postes"]) == presque(apres[ou]), ou
    for ligne in livre["biens"] + livre["matieres"]:
        nom = ligne.get("bien") or ligne["matiere"]
        assert ligne["stock_kg"] == apres[nom] and avant[nom] + ligne["entre_kg"] - ligne["sort_kg"] == presque(apres[nom]), nom
        postes = {p["poste"]: p["kg"] for p in ligne["postes"]}
        assert ligne["entre_kg"] == presque(sum(postes.get(p, 0) for p in L.ENTREES)) and set(postes) <= {*L.ENTREES, *L.SORTIES}, nom


def test_ce_qui_entre_moins_ce_qui_sort_redonne_le_stock(vecu):
    monde, soirs, releve = vecu
    livre = L.document_du_livre(monde, CHAMBERY, releve)
    assert livre["jours"] == c.FENETRE_FLUX_TICKS == 30
    _verifier_les_comptes(livre, soirs[-31], soirs[-1])
    panier, grenier = ({p["poste"]: p["kg"] for p in livre["grain"][ou]["postes"]} for ou in ("panier", "grenier"))
    # Les postes disent ce qu'ils nomment : on mange sa ration, la levée part au grenier, les droits vont d'un panier à l'autre.
    ration = c.consommation_kg_par_habitant_par_tick(NOURRITURE)
    assert panier["repas"] == pytest.approx(-30 * ration * livre["habitants"], rel=0.01) and panier["recolte"] > 0 > panier["levee"]
    assert panier["droits"] == pytest.approx(-grenier["droits"]) and grenier["levees"] > 0 > grenier["pertes"] and panier["ventes"] > 0
    # Les entrées d'abord, du plus gros au plus petit, puis les sorties de même.
    for ou in ("panier", "grenier"):
        kilos = [p["kg"] for p in livre["grain"][ou]["postes"]]
        assert kilos == sorted((kg for kg in kilos if kg > 0), reverse=True) + sorted(kg for kg in kilos if kg < 0) and 0 not in kilos


def test_un_chantier_et_ses_planches_sont_au_livre(vecu):
    """Le chantier du premier jour est dans la fenêtre d'un livre ouvert tôt : ses journées et ses planches s'y lisent."""
    _monde, soirs, _releve = vecu
    monde = World.charger(rng_seed=0)
    monde.greniers[SAVOIE][NOURRITURE] = 2e5
    lot = _nus(monde)[0]
    devis = C.devis(monde, SAVOIE, CHAMBERY, "maison", lot, "forge")
    recevoir_intention(monde, {"type": "batir_sur_un_lot", "maison": SAVOIE, "cell": CHAMBERY, "lot": lot, "usage": "forge"})
    debut = _vivre(monde, 12)
    livre = L.document_du_livre(monde, CHAMBERY)
    assert livre["jours"] == 12 and [m.lot for m in monde.cites[CHAMBERY].maisons] == [lot]
    _verifier_les_comptes(livre, debut[0], debut[-1])
    (planches,) = [b for b in livre["biens"] if b["bien"] == "planches"]
    assert {p["poste"]: p["kg"] for p in planches["postes"]}["au_chantier"] == pytest.approx(devis["planches_kg"])
    panier, grenier = ({p["poste"]: p["kg"] for p in livre["grain"][ou]["postes"]} for ou in ("panier", "grenier"))
    assert panier["salaires"] == pytest.approx(devis["grain_kg"]) and grenier["salaires"] == pytest.approx(-devis["grain_kg"])


def test_la_farine_qui_attend_se_lit_aux_moulins(monde):
    """Des moulins de trop pour les fours : le grain qu'ils prennent au panier attend à la halle, et le compte le dit."""
    _ajouter(monde, *((lot, "moulin", 2) for lot in _a_batir(monde, "moulin")[:5]))
    soirs = _vivre(monde, 6)
    livre = L.document_du_livre(monde, CHAMBERY)
    _verifier_les_comptes(livre, soirs[0], soirs[-1])
    (moulins,) = [p for p in livre["grain"]["panier"]["postes"] if p["poste"] == "moulins"]
    assert moulins["kg"] < -1000 and soirs[-1]["farine"] > soirs[0]["farine"]
    assert T.commun(site_de(CHAMBERY), "moulin")["nom"] in [lieu["nom"] for lieu in moulins["lieux"]] and len(moulins["lieux"]) == 6


@pytest.mark.parametrize("ou, poste", [("panier", "recolte"), ("panier", "repas"), ("grenier", "levees"), ("grenier", "pertes")])
def test_un_kilo_deplace_casse_la_preuve(vecu, ou, poste):
    monde, soirs, _releve = vecu
    faux = copy.deepcopy(monde)
    faux.flux.jours[faux.ticks_ecoules - 1].grain[CHAMBERY][ou][poste] += 1
    with pytest.raises(AssertionError):
        _verifier_les_comptes(L.document_du_livre(faux, CHAMBERY), soirs[-31], soirs[-1])


def test_une_ville_affamee_se_lit_au_livre(monde):
    """Assiégée et sans réserve, la ville ne mange pas sa part : le livre dit ce qu'elle a mangé, et ce qu'on lui doit."""
    _assieger(monde)
    ecrire_stock_marchandise(monde.cells[CHAMBERY].lieux[0], NOURRITURE, 1000.0)
    ecrire_stock_marchandise(monde.cells[CHAMBERY], NOURRITURE, math.fsum(l.stocks[NOURRITURE] for l in monde.cells[CHAMBERY].lieux))
    gens, soirs = monde.cells[CHAMBERY].lieux[0].population, _vivre(monde, 3)
    livre = L.document_du_livre(monde, CHAMBERY)
    _verifier_les_comptes(livre, soirs[0], soirs[-1])
    panier = {p["poste"]: p["kg"] for p in livre["grain"]["panier"]["postes"]}
    du = 3 * c.consommation_kg_par_habitant_par_tick(NOURRITURE) * gens
    assert 0 < -panier["repas"] < 0.2 * du and "villages" not in panier
    # La place se rationne : ce qu'on lui doit s'arrête à la dette maximale d'un siège, à ses morts près.
    maximum = guerre.charger_regles().dette_maximale_rations
    assert maximum <= livre["grain"]["panier"]["dette_jours"] < maximum * 1.1
    assert livre["grain"]["panier"]["faim_jours"] == 3 and livre["grain"]["panier"]["reserve_jours"] < 0
    assert "recolte" not in panier and "ventes" not in panier


# --- Les bras -------------------------------------------------------------------

def test_tous_les_bras_du_bourg_sont_au_livre(vecu):
    monde, _soirs, _releve = vecu
    recevoir_intention(monde := copy.deepcopy(monde), {"type": "agrandir_la_ville", "maison": SAVOIE, "cell": CHAMBERY, "ouvrage": "forteresse"})
    monde.greniers[SAVOIE][NOURRITURE] = 1e6
    engine.tick(monde, random.Random(0), numero_tick=monde.ticks_ecoules)
    livre, regles = L.document_du_livre(monde, CHAMBERY), T.charger_regles()
    assert [b["metier"] for b in livre["bras"]] == [*(a["metier"] for a in regles.ateliers.values()), "marchands", c.METIER_OUVRIERS, L.AU_LIT, c.METIER_PAYSANS]
    assert sum(b["personnes"] for b in livre["bras"]) == livre["habitants"] and all(b["personnes"] >= 0 for b in livre["bras"])
    lignes = {b["metier"]: b for b in livre["bras"]}
    assert lignes[c.METIER_OUVRIERS]["bras"] == 120 and lignes["boulangers"]["arret_matiere"] == "farine" and lignes["meuniers"]["renfort"] == 1
    # Chaque métier mène à ses ateliers, les fermés d'abord ; les bras des chantiers, à leurs chantiers.
    servis = T.document_des_metiers(monde, CHAMBERY)
    ouverts = {a["lot"]: a["ouvert"] for a in servis["ateliers"] if a["usage"] == "four"}
    etats = [ouverts[lieu["lot"]] for lieu in lignes["boulangers"]["lieux"]]
    assert len(etats) == lignes["boulangers"]["ateliers"] and etats == sorted(etats) and set(etats) == {False, True}
    assert [lieu["lot"] for lieu in lignes[c.METIER_OUVRIERS]["lieux"]] == [None] and lignes[c.METIER_PAYSANS]["lieux"] == []


# --- Ce qui manque, et pourquoi -----------------------------------------------------

def _cause(monde, bien):
    (ligne,) = [b for b in L.document_du_livre(monde, CHAMBERY)["biens"] if b["bien"] == bien]
    return ligne["cause"]


def _a_batir(monde, usage):
    """Les lots nus où cet atelier peut se poser, du meilleur au moins bon."""
    ville = C.lire_cite(monde, CHAMBERY)
    lots = [lot for lot in _nus(monde) if T.refus_de_la_place(CHAMBERY, ville.lots[lot], usage) is None]
    return sorted(lots, key=lambda lot: -T.prevoir(monde, CHAMBERY, lot, usage)["kg_par_jour"])


@pytest.mark.parametrize("bien, usage", [("pain", "moulin"), ("outils", "forge"), ("cuir", "tannerie"), ("drap", "tissage")])
def test_loger_les_foyers_que_le_livre_demande_suffit(monde, bien, usage):
    """Un bien manque : le livre dit quel maillon, et de combien de foyers. En loger autant pourvoit toute la ville ; un de moins n'y suffit pas."""
    cause, regles = _cause(monde, bien), T.charger_regles()
    assert (cause["usage"], cause["arret"], cause["matiere"]) == (usage, "trop_peu", None) and cause["foyers_de_plus"] > 1
    ateliers, populations = T.au_travail(C.lire_cite(monde, CHAMBERY), 2185).ateliers[usage], [l.population for l in monde.cells[CHAMBERY].lieux]
    rendement = sum(a.kg_par_jour for a in ateliers) / sum(a.foyers for a in ateliers)
    lots = sorted(_a_batir(monde, usage), key=lambda lot: abs(T.prevoir(monde, CHAMBERY, lot, usage)["kg_par_jour"] - rendement))

    def part(n):
        essai = copy.deepcopy(monde)
        _ajouter(essai, *((lot, usage, 1) for lot in lots[:n]))  # une maison de bois loge un foyer
        return T.part_couverte(regles, usage, T.au_travail(C.lire_cite(essai, CHAMBERY), 2185).ateliers, populations)

    # Le compte est au rendement d'aujourd'hui : à un foyer près, sur les places qui en approchent le plus.
    assert part(cause["foyers_de_plus"] + 1) >= 1 > part(cause["foyers_de_plus"] - 1)


def test_le_pain_manque_par_ses_moulins_puis_par_ses_fours(monde):
    """La raison est celle du bon maillon : tant que la farine manque, bâtir des fours n'y ferait rien."""
    cause = _cause(monde, "pain")
    assert cause["usage"] == "moulin" and _cause(monde, "farine") == cause
    _ajouter(monde, *((lot, "moulin", 1) for lot in _a_batir(monde, "moulin")[:cause["foyers_de_plus"] + 1]))
    for _ in range(3):
        T.avancer(monde)
        monde.ticks_ecoules += 1
    assert (_cause(monde, "pain")["usage"], _cause(monde, "pain")["arret"], _cause(monde, "farine")) == ("four", "trop_peu", None)


def test_ce_qui_ne_manque_pas_n_a_pas_de_cause(monde):
    livre = L.document_du_livre(monde, CHAMBERY)
    (planches,) = [b for b in livre["biens"] if b["bien"] == "planches"]
    assert planches["couverture"] == 1 and planches["cause"] is None and not any(m["manque"] or m["epuisee"] for m in livre["matieres"])


def test_un_bien_que_nul_ne_fait_n_a_pas_d_atelier(monde):
    """Toutes les tanneries changées en boutiques : le cuir manque parce que personne n'en fait, et non parce qu'il tarde."""
    _ajouter(monde, *((lot, "echoppe", m.niveau) for lot, m in C.lire_cite(monde, CHAMBERY).maisons.items() if m.usage == "tannerie"))
    T.avancer(monde)
    cause = _cause(monde, "cuir")
    assert (cause["usage"], cause["arret"], cause["matiere"], cause["foyers_de_plus"], cause["lieux"]) == ("tannerie", "sans_atelier", None, 0, [])


def test_une_mine_vide_se_lit_au_livre(monde):
    regles, etat = T.charger_regles(), monde.metiers[CHAMBERY]
    monde.metiers = {CHAMBERY: T.replace(etat, tires={**etat.tires, "fer": regles.matieres["fer"]["gisement_kg"]}, halle={**etat.halle, "fer": 0.0})}
    T.avancer(monde)
    cause = _cause(monde, "outils")
    assert (cause["usage"], cause["arret"], cause["matiere"]) == ("forge", "sans_matiere", "fer")
    (fer,) = [m for m in L.document_du_livre(monde, CHAMBERY)["matieres"] if m["matiere"] == "fer"]
    assert fer["manque"] and fer["epuisee"] and fer["pour"] == ["forge"] and fer["donne_kg_par_jour"] is None


# --- Les lieux --------------------------------------------------------------------

def test_chaque_ligne_mene_la_ou_est_la_chose(vecu):
    monde, _soirs, releve = vecu
    livre, site = L.document_du_livre(monde, CHAMBERY, releve), site_de(CHAMBERY)
    halle, ville = T.commun(site, "halle"), C.lire_cite(monde, CHAMBERY)
    comptes = livre["grain"]
    lignes = [*livre["bras"], *livre["biens"], *livre["matieres"], *(b["cause"] for b in livre["biens"] if b["cause"]), *livre["gestes"],
              comptes["panier"], comptes["grenier"], *comptes["panier"]["postes"], *comptes["grenier"]["postes"]]
    # Seuls les bras des champs, et ceux des chantiers et les malades quand il n'y en a pas, n'ont pas d'endroit à eux.
    aucun = {c.METIER_OUVRIERS: not monde.cites[CHAMBERY].chantiers, L.AU_LIT: not Q.malades(monde, CHAMBERY), c.METIER_PAYSANS: True}
    assert [ligne.get("metier") for ligne in lignes if not ligne["lieux"]] == [metier for metier, sans in aucun.items() if sans]
    lieux = [lieu for ligne in lignes for lieu in ligne["lieux"]]
    assert len(lieux) > 150
    for lieu in lieux:
        assert set(lieu) == {"lot", "nom", "x", "y"} and isinstance(lieu["x"], (int, float)) and isinstance(lieu["y"], (int, float))
        if lieu["lot"] is not None:
            coins = site.emprise(site.lots[lieu["lot"]])
            assert min(x for x, _y in coins) < lieu["x"] < max(x for x, _y in coins) and min(y for _x, y in coins) < lieu["y"] < max(y for _x, y in coins)
    assert all(b["lieux"] == [{"lot": None, "nom": halle["nom"], "x": halle["x"], "y": halle["y"]}] for b in livre["biens"])
    # Le bois se coupe à la lisière du jour ; le reste arrive par la porte la plus proche de la halle.
    d_ou = {m["matiere"]: m["lieux"][0] for m in livre["matieres"]}
    assert (d_ou["bois"]["x"], d_ou["bois"]["y"]) == T.lisiere_du_jour(ville) and d_ou["bois"]["nom"] is None
    portes = {p["nom"]: math.dist((p["x"], p["y"]), (halle["x"], halle["y"])) for p in site.document["enceintes"][0]["portes"]}
    assert {lieu["nom"] for m, lieu in d_ou.items() if m != "bois"} == {min(portes, key=portes.get)}
    # Le grain des habitants est aux greniers de la ville, celui du maître au château ; chaque mouvement mène là où il se fait.
    au_panier = {p["poste"]: [lieu["nom"] for lieu in p["lieux"]] for p in comptes["panier"]["postes"]}
    assert [lieu["nom"] for lieu in comptes["panier"]["lieux"]] == ["Grenier de la porte", "Grenier de Lémenc"]
    assert [lieu["nom"] for lieu in comptes["grenier"]["lieux"]] == au_panier["levee"] == [site.document["forteresse"]["nom"]]
    assert au_panier["ventes"] == [min(portes, key=portes.get)]
    (champ,) = next(p for p in comptes["panier"]["postes"] if p["poste"] == "recolte")["lieux"]
    assert T._metres(CHAMBERY, 1, (champ["x"], champ["y"])).dans_les_murs is False


def test_les_murs_qu_on_repare_menent_au_pire_pan(monde):
    """Le chantier qui répare et l'ordre qui l'a ouvert mènent au pan percé plutôt qu'à la porte entamée ; tout relevé, l'ordre passé mène à
    la porte de la ville."""
    monde.degats = {CHAMBERY: (Degat("porte", 12.0, -190.0, 0.4, 0), Degat("pan", 48.0, -187.0, 0.0, 0))}
    C.ouvrir(monde, SAVOIE, CHAMBERY, C.REPARATION, None, None)
    releve = [{"maison": {"sorte": "grande maison", "id": 12}, "tick": 0, "intention": {"type": "reparer_les_murs", "maison": SAVOIE, "cell": CHAMBERY},
               "raison": {"regle": "murs_perces_se_reparent"}}]
    livre, breche = L.document_du_livre(monde, CHAMBERY, releve), {"lot": None, "nom": None, "x": 48.0, "y": -187.0}
    (chantiers,) = [b for b in livre["bras"] if b["metier"] == c.METIER_OUVRIERS]
    assert chantiers["lieux"] == livre["gestes"][0]["lieux"] == [breche]
    monde.degats = {CHAMBERY: (Degat("porte", 12.0, -190.0, 0.4, 0),)}
    assert [lieu["nom"] for lieu in L.document_du_livre(monde, CHAMBERY, releve)["gestes"][0]["lieux"]] == ["Porte Reine"]
    monde.degats = {}
    (lieu,) = L.document_du_livre(monde, CHAMBERY, releve)["gestes"][0]["lieux"]
    assert lieu["nom"] in {p["nom"] for p in site_de(CHAMBERY).document["enceintes"][0]["portes"]}


# --- Les gestes ---------------------------------------------------------------------

def test_le_livre_garde_les_derniers_gestes_des_syndics(monde):
    au_plus, base = K.charger_regles().livre["gestes"], {"maison": {"sorte": "grande maison", "id": 12}}
    monde.ticks_ecoules = 400
    batir = lambda tick, lot, **autres: {**base, "tick": tick, "intention": {"type": "amenager_une_maison", "maison": SAVOIE, "cell": CHAMBERY, "lot": lot, "usage": "four"},
                                         "raison": {"regle": "atelier_du_bien_qui_manque"}} | autres
    releve = [batir(30 * n, _nus(monde)[n]) for n in range(1, au_plus)]
    releve += [
        {**base, "tick": 380, "intention": {"type": "ouvrir_grenier", "maison": SAVOIE, "kg": 800.0}, "raison": {"regle": "secours_apres_faim"}, "syndics": CHAMBERY},
        {**base, "tick": 385, "intention": {"type": "donner_une_consigne", "maison": SAVOIE, "cell": CHAMBERY, "consigne": "d_abord", "valeur": "moulin"}, "raison": {}},
        batir(390, _nus(monde)[0], syndics=CHAMBERY, refus="grenier insuffisant"),
        # Rien de tout ceci n'est de cette ville : une autre cellule, un secours d'une autre ville, un bâtiment de province.
        {**base, "tick": 391, "intention": {"type": "batir_sur_un_lot", "maison": SAVOIE, "cell": BISKRA, "lot": 1, "usage": "logis"}, "raison": {}},
        {**base, "tick": 392, "intention": {"type": "ouvrir_grenier", "maison": SAVOIE, "kg": 1.0}, "raison": {}},
        {**base, "tick": 393, "intention": {"type": "batir_dans_une_province", "maison": SAVOIE, "cell": CHAMBERY, "nature": "moulin"}, "raison": {}}]
    gestes = L.document_du_livre(monde, CHAMBERY, releve)["gestes"]
    assert len(gestes) == au_plus < len(releve) - 3 + 1 and [g["tick"] for g in gestes] == sorted((g["tick"] for g in gestes), reverse=True)
    refuse, consigne, secours, dernier = gestes[:4]
    assert (consigne["consigne"], consigne["valeur"], consigne["syndics"]) == ("d_abord", "moulin", False) and consigne["lieux"][0]["nom"] == T.commun(site_de(CHAMBERY), "moulin")["nom"]
    assert (refuse["geste"], refuse["refus"], refuse["syndics"], refuse["il_y_a_jours"]) == ("amenager_une_maison", "grenier insuffisant", True, 10)
    assert (secours["geste"], secours["kg"], secours["syndics"], [lieu["nom"] for lieu in secours["lieux"]]) == (
        "ouvrir_grenier", 800.0, True, [site_de(CHAMBERY).document["forteresse"]["nom"]])
    assert dernier["syndics"] is False and dernier["lieux"][0]["lot"] == dernier["lot"] == _nus(monde)[au_plus - 1] and dernier["regle"] == "atelier_du_bien_qui_manque"


# --- Le service -----------------------------------------------------------------------

def test_le_livre_ne_change_pas_le_monde_et_une_ville_sans_dessin_n_en_a_pas(vecu):
    monde, _soirs, releve = vecu
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    livre = L.document_du_livre(monde, CHAMBERY, releve)
    assert livre == L.document_du_livre(monde, CHAMBERY, releve) and json.loads(json.dumps(livre)) == livre
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant and L.document_du_livre(monde, BISKRA) is None


def test_le_service_donne_le_livre_et_prend_les_consignes():
    with ServeurMonde(("127.0.0.1", 0), 0, 0) as service:
        fil = threading.Thread(target=service.serve_forever, daemon=True)
        fil.start()
        port = service.server_address[1]
        lire = lambda chemin: requete_service(port, chemin)[:2]
        poster = lambda corps: requete_service(port, "/intention", methode="POST", corps=json.dumps(corps).encode())[1]
        jouer = lambda n: requete_service(port, f"/tick?n={n}", methode="POST")
        consigne = {"type": "donner_une_consigne", "maison": SAVOIE, "cell": CHAMBERY, "consigne": "reserve", "valeur": 60}
        try:
            statut, livre = lire(f"/cite/livre?cell={CHAMBERY}")
            assert statut == HTTPStatus.OK and livre["jours"] == 0 and livre["gestes"] == [] and livre["consignes"]["reserve"]["valeur"] == 0
            assert lire(f"/cite/livre?cell={BISKRA}")[0] == HTTPStatus.NOT_FOUND and lire("/cite/livre?cell=x")[0] == HTTPStatus.BAD_REQUEST
            assert "départ non appliqué" in poster(consigne)["erreur"]
            assert poster({"type": "choisir_depart", "maison": SAVOIE})["acceptee"] is True
            jouer(1)
            assert "maison interdite" in poster(consigne | {"maison": "grande-1"})["erreur"] and "réserve inconnue" in poster(consigne | {"valeur": 61})["erreur"]
            assert poster(consigne)["acceptee"] is True
            servie = lire(f"/cite/livre?cell={CHAMBERY}")[1]["consignes"]["reserve"]
            assert (servie["valeur"], servie["demain"]) == (0, 60)
            jouer(1)
            livre = lire(f"/cite/livre?cell={CHAMBERY}")[1]
            assert (livre["consignes"]["reserve"]["valeur"], livre["consignes"]["reserve"]["demain"], livre["jours"]) == (60, None, 2)
            assert livre["grain"]["grenier"]["reserve_kg"] == pytest.approx(60 * 0.75 * livre["habitants"])
        finally:
            service.shutdown()
            fil.join(timeout=5)


# --- Ce que lisent les tests d'Unity ----------------------------------------------------

FIGEES = Path(__file__).resolve().parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"


def reponse_figee():
    """Trente-trois jours de la ville du joueur : ses syndics y bâtissent, un feu et une fièvre la frappent, une consigne est donnée, une autre attend."""
    monde, releve = World.charger(rng_seed=0), []
    monde.greniers[SAVOIE][NOURRITURE] = 3e5
    recevoir_intention(monde, {"type": "choisir_depart", "maison": SAVOIE})
    recevoir_intention(monde, {"type": "donner_une_consigne", "maison": SAVOIE, "cell": CHAMBERY, "consigne": "d_abord", "valeur": "four"})
    for jours, frappe in ((29, {"feu": True, "maisons": 4}), (2, {"fievre": True}), (2, {})):
        _vivre(monde, jours, releve)
        monde.graine_des_villes = plans_de_ville.ciel(Q.relever(C.lire_cite(monde, CHAMBERY), 2185), monde.ticks_ecoules, **frappe)
    recevoir_intention(monde, {"type": "donner_une_consigne", "maison": SAVOIE, "cell": CHAMBERY, "consigne": "reserve", "valeur": 30})
    return _arrondi(L.document_du_livre(monde, CHAMBERY, releve))


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_livre import figer; figer()"`, depuis `jeu/`."""
    livre = reponse_figee()
    assert livre["gestes"] and livre["gestes"][0]["syndics"] and any(b["cause"] for b in livre["biens"]) and livre["consignes"]["reserve"]["demain"] == 30
    assert all(next(b for b in livre["bras"] if b["metier"] == metier)["personnes"] > 0 for metier in (c.METIER_OUVRIERS, L.AU_LIT))
    assert len(livre["plan"]["incendies"][0]["lieux"]) >= 4 and livre["plan"]["fievres"][0]["en_cours"]
    assert json.loads((FIGEES / "livre-chambery.json").read_text(encoding="utf-8")) == livre


def figer():
    (FIGEES / "livre-chambery.json").write_text(json.dumps(reponse_figee(), ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
