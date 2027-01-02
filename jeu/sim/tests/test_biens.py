"""Les marchandises (`sim/biens.py`, `data/biens.toml`, `data/marches-1400.json`) : ce qu'une province a, use et paie.

- Le compte : chaque kilo d'un bien vient d'une production ou d'Orient, et finit mangé, employé, gâté ou emporté.
- Le prix : il naît du stock, et chacun achète selon lui et selon sa bourse.
- Le premier jour : des marchés qui ont déjà trouvé leur assiette, sur les règles d'aujourd'hui.
"""
import copy
import math
import tomllib

import pytest

import sim.constants as c
from sim import biens as B, monnaie as MO, negoce as N, productions as P
from sim.world import World

CHAMBERY, SALINS, LONDRES, ALEXANDRIE = 10433, 10432, 10237, 10168


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return B.charger_regles()


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


def _document():
    with open(B._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _un_mois(monde, cid):
    """Le mois d'une seule province, sans ses voisines."""
    B._MoisDuMonde(monde, monde.biens).jouer(cid)
    return monde.biens.etals[cid]


def _jours_de_marche(monde, jours):
    """Le marché seul : ni moisson, ni guerre, ni impôt."""
    for _ in range(jours):
        B.avancer(monde)
        N.avancer(monde)
        monde.ticks_ecoules += 1


# --- Les données ------------------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("prix", "au_plus"), 0.5, "prix"), (("prix", "pieces_par_habitant"), 0, "prix.pieces_par_habitant"),
    (("mois", "part_mangee"), 1.5, "mois.part_mangee"), (("orient", "achats"), {"ambre": 1}, "orient.achats"),
    (("reserve", "par_mois"), -1, "reserve.par_mois"), (("epices",), {}, "biens.toml")])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    B.lire_regles(document)
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(B.BiensInvalides, match=motif):
        B.lire_regles(document)


@pytest.mark.parametrize("champ, valeur, motif", [
    ("prix", 0, "prix"), ("famille", "jeux", "famille"), ("elasticite", 0.3, "un multiple de un quart"), ("perte", 2, "perte"),
    ("reserve", 0, "reserve"), ("nom", " ", "nom"), ("id", "grain", "jamais le grain"), ("id", "sel", "un identifiant par bien")])
def test_un_bien_qui_ne_tient_pas_est_refuse(champ, valeur, motif):
    document = _document()
    document["biens"][0][champ] = valeur
    with pytest.raises(B.BiensInvalides, match=motif):
        B.lire_regles(document)


def test_vingt_biens_dont_le_grain(regles):
    """Le grain se compte au jour, dans les paniers ; les dix-neuf autres, au mois."""
    assert len(regles.biens) + 1 == 20 and B.GRAIN not in regles.rang and regles.grain["nom"] == "Grain"
    assert {bien.famille for bien in regles.biens} == set(B.FAMILLES)


# --- Les formules -------------------------------------------------------------------------------

@pytest.mark.parametrize("quarts", range(B._QUARTS_AU_PLUS + 1))
def test_une_puissance_en_quarts_est_la_puissance(quarts):
    for nombre in (0.3, 1.0, 2.7, 16.0):
        assert B.puissance(nombre, quarts) == pytest.approx(nombre ** (quarts / B._QUARTS), rel=1e-14)


def test_le_prix_double_quand_il_ne_reste_que_le_quart_de_la_reserve(regles):
    bornes = regles.prix["au_moins"], regles.prix["au_plus"]
    assert B.rarete(100, 100, *bornes) == 1 and B.rarete(100, 25, *bornes) == 2 and B.rarete(100, 400, *bornes) == 0.5
    assert B.rarete(100, 0, *bornes) == B.rarete(100, 1e-9, *bornes) == bornes[1] and B.rarete(100, 1e9, *bornes) == bornes[0]


# --- Le compte ------------------------------------------------------------------------------------

def test_le_compte_de_chaque_bien_tombe_juste_et_casse_pour_un_kilo(monde, regles):
    _jours_de_marche(monde, 2 * c.FENETRE_FLUX_TICKS)
    etat = monde.biens
    assert max(map(abs, B.ecarts_du_compte(etat))) < 0.05
    # Un échantillon vide ne prouverait rien : chaque bien est né et s'est usé, et l'Orient a livré et remporté.
    assert all(produit > 0 or venu > 0 for produit, venu in zip(etat.produits, etat.venus))
    assert all(mange + employe > 0 for mange, employe in zip(etat.manges, etat.employes))
    assert sum(etat.venus) > 0 and sum(etat.emportes) > 0 and sum(etat.perdus) > 0
    for k in range(len(regles.biens)):
        etat.etals[CHAMBERY].magasins[k] += 1
        assert abs(B.ecarts_du_compte(etat)[k]) > 0.9, regles.biens[k].id


def test_les_pieces_passees_en_orient_quittent_le_monde_et_se_comptent(monde):
    etat, portes = monde.monnaie, [cid for cid, terroir in monde.terroirs.items() if terroir.orient]
    avant = math.fsum(math.fsum(etat.bourses[cid]) for cid in portes)
    for cid in portes:
        _un_mois(monde, cid)
    assert len(portes) > 5 and abs(etat.en_orient) > 100
    assert avant - math.fsum(math.fsum(etat.bourses[cid]) for cid in portes) == pytest.approx(etat.en_orient)
    assert MO.total(etat) - (etat.depart + etat.frappe - etat.perdu - etat.en_orient) == pytest.approx(0, abs=1e-3)


def test_l_orient_se_paie_au_prix_et_ne_prend_pas_ce_qu_une_bourse_n_a_pas(monde, regles):
    """Ce qu'il laisse vaut le prix de son pays, ce qu'il emporte celui du marché : rien d'autre ne change de mains."""
    etat, pieces, etal = monde.biens, monde.monnaie, monde.biens.etals[ALEXANDRIE]
    avant, parties = copy.deepcopy((etal, etat.venus, etat.emportes)), pieces.en_orient
    _un_mois(monde, ALEXANDRIE)
    (ancien, venus, emportes), payes = avant, 0.0
    for k, bien in enumerate(regles.biens):
        ici = bien.prix * etal.abondance * B.rarete(ancien.reserves[k], ancien.magasins[k], regles.prix["au_moins"], regles.prix["au_plus"])
        payes += (etat.venus[k] - venus[k]) * bien.prix * regles.orient["prix"] - (etat.emportes[k] - emportes[k]) * ici
    assert sum(etat.venus) > sum(venus) and sum(etat.emportes) > sum(emportes)
    assert pieces.en_orient - parties == pytest.approx(payes) and abs(payes) > 10
    # Une note plus lourde que la bourse la vide, et le compte ne dit que ce qui est parti.
    fortune, parties = math.fsum(pieces.bourses[ALEXANDRIE]), pieces.en_orient
    MO.solder_avec_l_orient(monde, ALEXANDRIE, -3 * fortune)
    assert sum(pieces.bourses[ALEXANDRIE]) == 0 and pieces.en_orient - parties == pytest.approx(fortune)


# --- Ce que les gens achètent --------------------------------------------------------------------------

def _manges(depart, cid, bien, regles, changer) -> float:
    """Les kilos d'un bien usés en un mois après avoir changé l'étal, le reste égal : un mois sans ateliers ni champs."""
    monde = copy.deepcopy(depart)
    k = regles.rang[bien]
    changer(monde, monde.biens.etals[cid], k)
    return _un_mois(monde, cid).mois.manges[k]


def test_un_bien_plus_rare_coute_plus_et_se_mange_moins(depart, regles):
    for bien in ("sel", "vin", "draps"):
        k = regles.rang[bien]
        peu = _manges(depart, CHAMBERY, bien, regles, lambda m, etal, k: etal.magasins.__setitem__(k, etal.magasins[k] / 4))
        assert peu < _manges(depart, CHAMBERY, bien, regles, lambda *_: None), bien
        monde = copy.deepcopy(depart)
        avant = _un_mois(monde, CHAMBERY).prix[k]
        rare = copy.deepcopy(depart)
        rare.biens.etals[CHAMBERY].magasins[k] /= 4
        assert _un_mois(rare, CHAMBERY).prix[k] > avant * 1.3, bien


def test_le_sel_se_passe_moins_que_le_vin(depart, regles):
    """Ce dont on ne se passe pas coûte plus quand il manque, et se mange presque autant."""
    def reste(bien):
        rare = _manges(depart, LONDRES, bien, regles, lambda m, etal, k: etal.magasins.__setitem__(k, etal.magasins[k] / 2))
        return rare / _manges(depart, LONDRES, bien, regles, lambda *_: None)
    assert 1 > reste("sel") > reste("vin") > 0


def test_une_province_riche_veut_plus_de_soie_et_pas_plus_de_sel(depart, regles):
    def riche(monde, etal, k):
        """Quatre fois plus de pièces par tête, et le temps que les prix les suivent."""
        monde.monnaie.bourses[CHAMBERY] = [pieces * 4 for pieces in monde.monnaie.bourses[CHAMBERY]]
        etal.abondance = B.abondance_voulue(math.fsum(monde.monnaie.bourses[CHAMBERY]), monde.cells[CHAMBERY].population, regles.prix)
        etal.magasins[:] = [stock * 10 for stock in etal.magasins]

    def garni(monde, etal, k):
        etal.magasins[:] = [stock * 10 for stock in etal.magasins]
    assert _manges(depart, CHAMBERY, "soieries", regles, riche) > 2 * _manges(depart, CHAMBERY, "soieries", regles, garni)
    assert _manges(depart, CHAMBERY, "sel", regles, riche) == pytest.approx(_manges(depart, CHAMBERY, "sel", regles, garni), rel=0.05)


def test_un_mois_ne_vide_jamais_un_etal(monde, regles):
    for k in range(len(regles.biens)):
        monde.biens.etals[LONDRES].magasins[k] = 10.0
    etal = _un_mois(monde, LONDRES)
    assert all(stock >= 0 for stock in etal.magasins) and all(prix > 0 for prix in etal.prix)
    # Ses gens n'usent que leur part de ce qu'il y a, si fort qu'ils en manquent.
    restait = [stock + gate + mange for stock, gate, mange in zip(etal.magasins, etal.mois.perdus, etal.mois.manges)]
    parts = [mange / reste for mange, reste in zip(etal.mois.manges, restait) if reste]
    assert max(parts) == pytest.approx(regles.mois["part_mangee"]) and sum(part > 0.99 * max(parts) for part in parts) > 5
    # Sans rien à employer, un métier ne fait presque rien : il ne crée pas son bien.
    draperie = P.charger_regles().rang["draperie"]
    laine = regles.rang["laine"]
    emploie = dict(P.charger_regles().facons[draperie].emploie)[laine]
    assert 0 < etal.mois.faits[draperie] * emploie <= 10.0 + etal.mois.produits[laine]


def test_une_province_sans_habitants_ne_casse_rien(monde, regles):
    """Les comptes d'un pays vidé par la peste restent des nombres."""
    for cellule in (monde.cells[CHAMBERY], *monde.cells[CHAMBERY].lieux):
        cellule.population = 0
    monde.monnaie.bourses[CHAMBERY] = [0.0] * len(monde.monnaie.bourses[CHAMBERY])
    etal = _un_mois(monde, CHAMBERY)
    assert all(math.isfinite(valeur) for liste in (etal.magasins, etal.prix, etal.reserves, etal.habituels) for valeur in liste)
    assert sum(etal.mois.manges) == 0


# --- Le premier jour ------------------------------------------------------------------------------------

def test_le_premier_jour_est_l_assiette_des_regles_du_jour(depart, regles):
    """Une saison de marché seul ne déplace guère les prix ; sinon, `premier_marche.py` est à rejouer. Le contrôle voit des
    marchés deux fois trop garnis."""
    def deplaces(monde):
        avant = {cid: list(etal.prix) for cid, etal in monde.biens.etals.items()}
        _jours_de_marche(monde, 3 * c.FENETRE_FLUX_TICKS)
        ecarts = sorted(abs(math.log(apres / prix)) for cid, etal in monde.biens.etals.items() for prix, apres in zip(avant[cid], etal.prix))
        return ecarts[len(ecarts) // 2], ecarts[len(ecarts) * 9 // 10]

    milieu, loin = deplaces(copy.deepcopy(depart))
    assert milieu < 0.05 and loin < 0.20, (milieu, loin)
    derange = copy.deepcopy(depart)
    for etal in derange.biens.etals.values():
        etal.magasins[:] = [stock * 2 for stock in etal.magasins]
        etal.prix[:] = [prix / math.sqrt(2) for prix in etal.prix]
    assert deplaces(derange)[0] > 0.05


def test_le_premier_mois_prolonge_celui_d_avant(monde):
    """Rien ne saute quand la partie commence : ce que les marchands portent au premier mois est ce qu'ils portaient avant."""
    def commerce():
        return math.fsum(florins for trafic in monde.negoce.trafics.values() for florins in trafic.florins)

    avant = commerce()
    _jours_de_marche(monde, c.FENETRE_FLUX_TICKS)
    assert avant > 1_000_000 and commerce() == pytest.approx(avant, rel=0.02)


@pytest.mark.longue
def test_le_fichier_du_premier_jour_sort_de_son_calcul():
    """Ce que `premier_marche.py` calcule aujourd'hui est ce que le jeu lit, à un arrondi près."""
    import premier_marche
    ecrit, calcule = B.premier_jour(), premier_marche.calculer()
    assert set(ecrit) == set(calcule) and ecrit["provinces"].keys() == calcule["provinces"].keys() and len(ecrit["routes"]) == len(calcule["routes"])

    def nombres(valeur):
        if isinstance(valeur, (list, dict)):
            for un in valeur.values() if isinstance(valeur, dict) else valeur:
                yield from nombres(un)
        else:
            yield valeur

    lus, refaits = list(nombres(ecrit)), list(nombres(calcule))
    assert len(lus) == len(refaits) > 50_000
    assert [(lu, refait) for lu, refait in zip(lus, refaits) if lu != refait and not (type(lu) is not str and abs(lu - refait) <= 1)] == []


def test_un_fichier_d_un_autre_jeu_est_refuse(depart, monkeypatch):
    document = copy.deepcopy(B.premier_jour())
    document["biens"][0] = "ambre"
    monkeypatch.setattr(B, "premier_jour", lambda: document)
    with pytest.raises(B.BiensInvalides, match="marches-1400.json"):
        B.installer(copy.deepcopy(depart))


def test_au_premier_jour_le_monde_porte_ce_qu_il_a_compte(depart, regles):
    etat = depart.biens
    assert set(etat.etals) == set(depart.cells) and list(etat.etals) == sorted(etat.etals)
    assert B.ecarts_du_compte(etat) == [0.0] * len(regles.biens)
    # Le mois d'avant est écrit : une page dit dès le premier jour ce que la province fait et use.
    salins = etat.etals[SALINS].mois
    assert salins.produits[regles.rang["sel"]] > 500_000 and salins.employes[regles.rang["bois"]] > salins.produits[regles.rang["sel"]]


def test_un_monde_construit_a_la_main_n_a_pas_de_marche():
    monde = World(cells={}, adjacency=[])
    assert B.biens_de(monde) is None and "biens" not in monde.to_dict()
    B.avancer(monde)
    N.avancer(monde)
