"""Le négoce (`sim/negoce.py`, `data/negoce.toml`) : ce que les marchands portent, les péages, les sorties et les foires.

- Les données : des places qui sont bien les lieux de la carte, des voies, des niveaux de sortie.
- Le marché : un bien va où il vaut plus cher, jusqu'à ce que l'écart soit le prix de la route ; coupée, l'écart se creuse.
- Le pain d'abord : les marchands n'ont que la place que le grain laisse.
- Les pièces : l'acheteur paie le vendeur, la route, le péage et le droit de sortie ; aucune ne naît.
- Les choix d'un prince : son péage, ses foires, et ce que la prévision en dit, qui est ce que le mois rapporte.
"""
import copy
from dataclasses import replace
import math
import random
import tomllib

import pytest

import sim.constants as c
from sim import biens as B, diplomatie as D, engine, guerre as G, intentions as I, modificateurs as M, monnaie as MO, negoce as N, peste as P
from sim.noms import noms_depuis_monde
from sim.world import World

SAVOIE, FRANCE, MILAN, BOURGOGNE, SUISSES = "grande-12", "grande-3", "grande-10", "grande-27", "institution-12"
GENEVE = "grande-71"
CHAMBERY, TERRE_DE_GENEVE, AOSTE, SALINS, DIJON, LYON = 10433, 10434, 10444, 10432, 10420, 10424
DEPART = 60


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return N.charger_regles()


@pytest.fixture(scope="module")
def rang():
    return B.charger_regles().rang


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = DEPART
    return monde


def _document():
    with open(N._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _ecart(monde):
    etat = monde.monnaie
    return MO.total(etat) - (etat.depart + etat.frappe - etat.perdu - etat.en_orient)


def _lien(monde, regles, un, autre):
    return next(lien for lien in N.liens_du_monde(monde, regles) if (lien.de, lien.a) == (min(un, autre), max(un, autre)))


def _un_marche(monde, regles, lien, riches=False):
    """Un marché entre ces deux provinces, et ses comptes ; `riches` : la bourse n'arrête personne."""
    if riches:
        for cid in (lien.de, lien.a):
            monde.biens.etals[cid].achats = math.inf
    marches = N._Marches(monde, N.Jour(monde, regles))
    trafic = marches.echanger(lien)
    marches.regler()
    return trafic


def _marche_seul(monde, mois):
    """Le marché sans le reste du monde : ni moisson, ni impôt, ni guerre."""
    for _ in range(mois * c.FENETRE_FLUX_TICKS):
        B.avancer(monde)
        N.avancer(monde)
        monde.ticks_ecoules += 1


def _prix(monde, cid, bien) -> float:
    return monde.biens.etals[cid].prix[B.charger_regles().rang[bien]]


def _riche(monde, maison, florins=100_000.0):
    """De quoi payer, pris à la plus grosse bourse du monde : le total ne bouge pas."""
    etat = monde.monnaie
    cid = max(etat.bourses, key=lambda c_: math.fsum(etat.bourses[c_]))
    rang = max(range(len(etat.bourses[cid])), key=lambda r: etat.bourses[cid][r])
    manque = florins - MO.tresor_de(monde, maison)
    assert etat.bourses[cid][rang] > manque
    etat.bourses[cid][rang] -= manque
    etat.tresors[maison] = florins


# --- Les données --------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("voies", "terre", "km_par_jour"), 0, "voies.terre.km_par_jour"), (("voies", "mer", "par_jour"), 2, "voies.mer.par_jour"),
    (("voies", "portage"), {}, "voies"),
    (("voyage", "relief", "montagne"), 0, "voyage.relief.montagne"),
    (("peage", "par_defaut"), "dime", "peage.par_defaut"),
    (("sorties", "tenues"), [{"maison": FRANCE, "bien": "ambre", "niveau": "gabelle"}], "sorties.tenues"),
    (("sorties", "niveaux"), [{"id": "libre", "nom": "Libre", "part": 0.1}], "sorties.niveaux"),
    (("sorties", "niveaux"), [{"id": "interdite", "nom": "Interdite", "part": 2}], "sorties.niveaux.interdite"),
    (("tenues_par", "atlantide"), "institution-13", "tenues_par"),
    (("places", "geneve", "rang"), -1, "places.geneve.rang"),
    (("places", "geneve", "nom"), " ", "places.geneve.nom"),
    (("places", "geneve", "cell_id"), CHAMBERY, "une seule place par province"),
    (("octroi",), {}, "negoce"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    N.lire_regles(document)
    document["places"].setdefault("chambery", {"nom": "Chambéry", "cell_id": CHAMBERY})
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(N.NegoceInvalide, match=motif):
        N.lire_regles(document)


# Ces places de 1400 ne sont pas des lieux de la carte : la table les nomme, et leur province les porte.
_HORS_DE_LA_CARTE = {"venise", "nuremberg", "caffa", "stockholm", "phocee", "skanor"}


def test_chaque_place_porte_le_nom_de_son_lieu(depart, regles):
    noms = noms_depuis_monde(depart)
    autrement, sans_lieu = {}, set()
    for id_, place in regles.places.items():
        servi = noms[place.cell_id]["lieux"][place.rang]["nom"]
        if id_ in _HORS_DE_LA_CARTE:
            assert place.nom not in {lieu["nom"] for lieu in noms[place.cell_id]["lieux"]}, id_
            sans_lieu.add(id_)
        elif servi != place.nom and not servi.startswith(place.nom):
            autrement[id_] = (place.nom, servi)
    assert not autrement and sans_lieu == _HORS_DE_LA_CARTE


def test_une_place_dont_le_rang_n_existe_pas_arrete_le_monde(monde, regles, monkeypatch):
    geneve = regles.par_terre[TERRE_DE_GENEVE]
    faux = replace(regles, par_terre=regles.par_terre | {TERRE_DE_GENEVE: replace(geneve, rang=99)})
    monkeypatch.setattr(N, "charger_regles", lambda: faux)
    with pytest.raises(N.NegoceInvalide, match="places.geneve.rang"):
        N.installer(monde)


def test_au_premier_jour_les_marchands_ont_deja_porte_un_mois_et_rien_n_est_paye(depart, regles):
    etat = depart.negoce
    liens = N.liens_du_monde(depart, regles)
    assert list(etat.trafics) == [(lien.de, lien.a) for lien in liens] and len(liens) > 1000
    assert {trafic.le for trafic in etat.trafics.values()} == set(range(-c.FENETRE_FLUX_TICKS, 0))
    assert sum(bool(trafic.kilos) for trafic in etat.trafics.values()) > len(liens) / 2
    attendu = math.fsum(math.fsum((*trafic.peages, *trafic.droits)) for trafic in etat.trafics.values())
    assert math.fsum(math.fsum(jours.values()) for jours in etat.recettes.values()) == pytest.approx(attendu) and attendu > 10_000
    assert set(etat.foires) == set(regles.foires_du_premier_jour) and etat.foires
    assert not etat.peages and abs(_ecart(depart)) < 1e-3 and depart.monnaie.en_route == {}


def test_un_monde_construit_a_la_main_n_a_pas_de_negoce():
    monde = World(cells={}, adjacency=[])
    assert monde.negoce is None and "negoce" not in monde.to_dict()
    N.avancer(monde)
    N.tenir_les_foires(monde, {})
    assert N.recettes_du_mois(monde, SAVOIE) == 0.0 == N.depenses_du_mois(monde, SAVOIE)
    assert N.ventes_et_achats(monde) == ({}, {}) and N.sortie_du_pays(monde, SAVOIE, "sel") == N.LIBRE


# --- Les routes ------------------------------------------------------------------------------

def test_chaque_paire_de_voisines_echange_une_fois_par_la_voie_la_moins_chere(depart, regles):
    liens, voies = N.liens_du_monde(depart, regles), N.reseau_des_routes(depart, regles)
    assert len({(lien.de, lien.a) for lien in liens}) == len(liens) and all(lien.de < lien.a for lien in liens)
    assert sum(len(liste) for liste in voies.values()) == 2 * len(liens)
    sortes = {voie.sorte for liste in voies.values() for voie in liste}
    assert sortes == set(N.SORTES_DE_VOIE)
    # Le Rhône porte moins cher à la descente qu'à la remontée, et l'un et l'autre moins cher que la mule.
    descente, remontee = next(v for v in voies[LYON] if v.vers == 10422), next(v for v in voies[10422] if v.vers == LYON)
    assert (descente.sorte, remontee.sorte) == (N.DESCENTE, N.REMONTEE) and descente.fret < remontee.fret


def test_les_jours_de_route_sont_ceux_du_plus_court_chemin(depart, regles):
    jours, voies = N.jours_de_route(depart, CHAMBERY, regles), N.reseau_des_routes(depart, regles)
    assert jours[CHAMBERY] == 0 and len(jours) > 500
    for cid, liste in voies.items():
        for voie in liste:
            if voie.vers in jours:
                # L'arrondi au jour peut en ajouter un.
                assert jours[cid] <= voie.jours + jours[voie.vers] + 1, (cid, voie.vers)
    assert jours[TERRE_DE_GENEVE] <= jours[10456] < jours[10168]
    # Ce sont les jours de là jusqu'ici : au fil d'un fleuve, on arrive plus vite qu'on ne repart.
    amont, aval = next((de, voie.vers) for de, liste in sorted(voies.items()) for voie in liste if voie.sorte == N.DESCENTE and voie.jours > 2)
    assert N.jours_de_route(depart, aval, regles)[amont] < N.jours_de_route(depart, amont, regles)[aval]


def _route(monde, regles, de, a, **autrement):
    jour = N.Jour(monde, regles)
    jour = jour.autrement(**autrement) if autrement else jour
    return jour.route(next(voie for voie in N.reseau_des_routes(monde, regles)[de] if voie.vers == a), de)


def test_un_peage_se_paie_en_entrant_dans_un_pays_et_une_foire_attire(monde, regles):
    """De Besançon, en Bourgogne, à Genève, en Savoie ; de Genève à Chambéry, rien à payer."""
    coutume, lourd = regles.niveaux["coutume"].part, regles.niveaux["lourd"].part
    entre, dedans = _route(monde, regles, SALINS, TERRE_DE_GENEVE), _route(monde, regles, TERRE_DE_GENEVE, CHAMBERY)
    assert entre.peage == coutume and dedans.peage == 0
    cher = _route(monde, regles, SALINS, TERRE_DE_GENEVE, peages={SAVOIE: "lourd"})
    assert cher.peage == lourd and cher.part - entre.part == pytest.approx(lourd - coutume) and cher.fret == entre.fret
    foire = _route(monde, regles, TERRE_DE_GENEVE, CHAMBERY, foires={CHAMBERY})
    assert foire.halles == regles.foires["ventes"] > 0 == dedans.halles and foire.part < dedans.part


def test_un_hospice_et_une_halle_rendent_la_route_moins_chere(monde, regles):
    avant = _route(monde, regles, TERRE_DE_GENEVE, AOSTE)
    monde.modificateurs = [*monde.modificateurs,
                           M.Pose("hospice", "Hospice du col", N.GRANDEUR_VOYAGE, -0.5, "batiment:1", ("cellule", AOSTE), 0, None)]
    assert _route(monde, regles, TERRE_DE_GENEVE, AOSTE).fret == pytest.approx(avant.fret / 2)
    monde.modificateurs = [*monde.modificateurs,
                           M.Pose("halle", "Halle", N.GRANDEUR_VENTES, 0.25, "batiment:2", ("cellule", TERRE_DE_GENEVE), 0, None)]
    assert _route(monde, regles, TERRE_DE_GENEVE, AOSTE).fret == pytest.approx(avant.fret / 2 / 1.25)


@pytest.mark.parametrize("cause", ["armee", "peste"])
def test_ce_qui_effraie_un_marchand_rencherit_la_route(monde, regles, cause, monkeypatch):
    avant = _route(monde, regles, TERRE_DE_GENEVE, CHAMBERY)
    if cause == "armee":
        monde.armees = [G.Armee(1, FRANCE, CHAMBERY, 0, ((10322, 0, 500),), 5000.0, 0)]
    else:
        monkeypatch.setattr(P, "en_cours", lambda _monde: True)
        monkeypatch.setattr(P, "foyer_actif", lambda _monde, cid: True if cid == CHAMBERY else None)
    assert _route(monde, regles, TERRE_DE_GENEVE, CHAMBERY).part == pytest.approx(avant.part + regles.voyage[cause])


@pytest.mark.parametrize("cause", ["siege", "guerre", "quarantaine"])
def test_une_guerre_un_siege_ou_une_quarantaine_ferme_la_route(monde, regles, cause, monkeypatch):
    lien = _lien(monde, regles, SALINS, TERRE_DE_GENEVE)
    assert _un_marche(copy.deepcopy(monde), regles, lien).kilos
    if cause == "siege":
        monkeypatch.setattr(G, "places_assiegees", lambda _monde: {TERRE_DE_GENEVE})
    elif cause == "quarantaine":
        monkeypatch.setattr(P, "provinces_fermees", lambda _monde: {SALINS})
    else:
        monde.guerres = [G.Guerre(1, BOURGOGNE, SAVOIE, 10)]
    trafic = _un_marche(monde, regles, lien)
    assert trafic.kilos == {} and trafic.florins == (0.0, 0.0) and trafic.le == DEPART


# --- Le marché ------------------------------------------------------------------------------------

def test_un_marche_ramene_l_ecart_de_prix_au_prix_de_la_route(monde, regles, monkeypatch):
    """Quand ni la place, ni la bourse, ni le stock n'arrêtent le marchand, il reste entre deux provinces ce que coûte la route,
    dans un sens comme dans l'autre ; et il ne porte rien où l'écart ne la payait pas."""
    monkeypatch.setattr(N._Marches, "_place", lambda *_: math.inf)
    biens, jour, essais = B.charger_regles().biens, N.Jour(monde, regles), 0
    for lien in N.liens_du_monde(monde, regles)[::23]:
        if not jour.ouverte(lien.de, lien.a):
            continue
        un, autre = monde.biens.etals[lien.de], monde.biens.etals[lien.a]
        for etal, fois in ((un, 1.0), (autre, 0.25)):
            etal.magasins[:] = [stock * fois + 1 for stock in etal.magasins]
            etal.prix[:] = [bien.prix * etal.abondance * B.rarete(reserve, stock, 0.25, 4.0)
                            for bien, reserve, stock in zip(biens, etal.reserves, etal.magasins)]
        avant, prix = (list(un.magasins), list(autre.magasins)), (list(un.prix), list(autre.prix))
        trafic = _un_marche(monde, regles, lien, riches=True)
        for k, bien in enumerate(biens):
            porte = trafic.kilos.get(k, 0.0)
            for vend, achete, voie, sens, source in ((un, autre, lien.aller, 1, 0), (autre, un, lien.retour, -1, 1)):
                route = jour.route(voie, lien.de if sens > 0 else lien.a)
                taxes = jour.droits(lien.de, lien.a) if sens > 0 else jour.droits(lien.a, lien.de)
                cout = route.fret * bien.encombrement + prix[source][k] * (route.part + taxes.get(k, 0.0))
                if porte * sens > 0:
                    essais += 1
                    limite = avant[source][k] * regles.voyage["part_du_stock"]
                    assert prix[1 - source][k] - prix[source][k] > cout
                    if abs(porte) < limite * 0.999:
                        assert achete.prix[k] - vend.prix[k] == pytest.approx(cout, abs=0.05 * achete.prix[k]), (lien.de, lien.a, bien.id)
                elif porte == 0:
                    assert achete.prix[k] - vend.prix[k] <= cout + 1e-12, (lien.de, lien.a, bien.id)
    assert essais > 300


def test_une_route_coupee_creuse_l_ecart_et_rouverte_le_referme(monde, regles):
    """Le sel de Salins vers Genève : la Bourgogne l'arrête, il double presque ; elle le laisse repartir, il revient."""
    temoin = copy.deepcopy(monde)
    N.regler_la_sortie(monde, BOURGOGNE, "sel", N.INTERDITE)
    _marche_seul(monde, 4)
    _marche_seul(temoin, 4)
    assert _prix(monde, TERRE_DE_GENEVE, "sel") > 1.4 * _prix(temoin, TERRE_DE_GENEVE, "sel")
    assert _prix(monde, SALINS, "sel") < _prix(temoin, SALINS, "sel")
    N.regler_la_sortie(monde, BOURGOGNE, "sel", N.LIBRE)
    assert monde.negoce.sorties.get(BOURGOGNE) is None
    _marche_seul(monde, 5)
    _marche_seul(temoin, 5)
    assert _prix(monde, TERRE_DE_GENEVE, "sel") == pytest.approx(_prix(temoin, TERRE_DE_GENEVE, "sel"), rel=0.08)


def test_un_mois_de_marches_ne_cree_ni_un_kilo_ni_un_florin(monde, regles):
    _riche(monde, SAVOIE, 1_000.0)
    avant = {cid: math.fsum(bourses) for cid, bourses in monde.monnaie.bourses.items()}
    for _ in range(c.FENETRE_FLUX_TICKS):
        N.avancer(monde)
        monde.ticks_ecoules += 1
    assert {trafic.le for trafic in monde.negoce.trafics.values()} == set(range(DEPART, DEPART + c.FENETRE_FLUX_TICKS))
    assert max(map(abs, B.ecarts_du_compte(monde.biens))) < 0.05 and abs(_ecart(monde)) < 1e-3
    assert sum(abs(avant[cid] - math.fsum(bourses)) for cid, bourses in monde.monnaie.bourses.items()) > 100_000
    attendu = N.recettes_du_mois(monde, SAVOIE)
    en_route = math.fsum(pieces for jour in monde.monnaie.en_route.values() for (maison, ligne), pieces in jour.items()
                         if (maison, ligne) == (SAVOIE, MO.PEAGES))
    assert attendu > 0 and en_route == pytest.approx(attendu)


def test_l_acheteur_paie_le_vendeur_la_route_et_le_peage(monde, regles):
    """De Besançon à Genève, un marché : la bourse qui achète baisse de tout, celle qui vend monte du prix et de la moitié de la
    route, le péage part pour le coffre du comte."""
    lien = _lien(monde, regles, SALINS, TERRE_DE_GENEVE)
    avant = {cid: math.fsum(monde.monnaie.bourses[cid]) for cid in (SALINS, TERRE_DE_GENEVE)}
    trafic = _un_marche(monde, regles, lien)
    (vendu, achete), (peage, peage_retour) = trafic.florins, trafic.peages
    assert vendu > 0 and peage == pytest.approx(vendu * regles.niveaux["coutume"].part)
    apres = {cid: math.fsum(monde.monnaie.bourses[cid]) for cid in avant}
    assert math.fsum(avant.values()) - math.fsum(apres.values()) == pytest.approx(peage + peage_retour + math.fsum(trafic.droits))
    assert avant[TERRE_DE_GENEVE] - apres[TERRE_DE_GENEVE] > vendu - achete
    coffres = {cle: pieces for jour in monde.monnaie.en_route.values() for cle, pieces in jour.items()}
    assert coffres[SAVOIE, MO.PEAGES] == pytest.approx(peage) and abs(_ecart(monde)) < 1e-3


def test_une_bourse_vide_n_achete_rien_et_ne_s_endette_pas(monde, regles):
    lien = _lien(monde, regles, SALINS, TERRE_DE_GENEVE)
    libre = _un_marche(copy.deepcopy(monde), regles, lien)
    monde.biens.etals[TERRE_DE_GENEVE].achats = 10.0
    peu = _un_marche(monde, regles, lien)
    assert 0 < peu.florins[0] <= 10.0 < libre.florins[0]
    # Elle a pu vendre à son tour : ce qu'elle gagne ce jour-là se dépense.
    assert monde.biens.etals[TERRE_DE_GENEVE].achats >= 0


def test_le_grain_passe_d_abord(monde, regles):
    """Un mois de grain qui remplit la route ne laisse rien aux marchands ; à moitié pleine, elle porte ce qui rapporte le plus."""
    from sim.engine import _capacite_transport_arete_kg, _index_aretes
    lien = next(lien for lien in N.liens_du_monde(monde, regles) if lien.aller.sorte == N.TERRE and lien.de == TERRE_DE_GENEVE)
    plein = c.FENETRE_FLUX_TICKS * _capacite_transport_arete_kg(monde, lien.de, lien.a, _index_aretes(monde))
    for cid in (lien.de, lien.a):
        etal = monde.biens.etals[cid]
        etal.magasins[:] = [stock * (100 if cid == lien.de else 0.01) for stock in etal.magasins]
        etal.prix[:] = [bien.prix * B.rarete(reserve, stock, 0.25, 4.0)
                        for bien, reserve, stock in zip(B.charger_regles().biens, etal.reserves, etal.magasins)]
    assert _un_marche(copy.deepcopy(monde), regles, lien, riches=True).kilos

    def avec_du_grain(kilos):
        essai = copy.deepcopy(monde)
        for sens in ((lien.a, lien.de), (lien.de, lien.a)):
            N.noter_le_grain(essai, [(*sens, kilos / 2, None)])
        return _un_marche(essai, regles, lien, riches=True).kilos
    assert avec_du_grain(plein) == {}
    serre = avec_du_grain(plein * 0.999)
    assert 0 < math.fsum(serre.values()) <= plein * 0.001 * 1.0001


def test_le_grain_d_une_route_se_compte_depuis_son_dernier_marche(monde, regles):
    """Le marché tient son propre compte : il retrouve celui du journal, et repart de zéro chaque fois que la route a servi.
    Le grain d'un jour passe après les marchands de ce jour."""
    rng, depart = random.Random(0), monde.ticks_ecoules
    for _jour in range(5):
        engine.tick(monde, rng, monde.ticks_ecoules)
    joues, attendu = range(depart, monde.ticks_ecoules), {}
    for rang, lien in enumerate(N.liens_du_monde(monde, regles)):
        marches = [tick for tick in joues if tick % c.FENETRE_FLUX_TICKS == rang % c.FENETRE_FLUX_TICKS]
        passes = [monde.flux.jours[tick].commerce.get(sens) for tick in joues if not marches or tick >= marches[-1]
                  for sens in ((lien.de, lien.a), (lien.a, lien.de)) if tick in monde.flux.jours]
        if any(passes):
            attendu[min(lien.de, lien.a), max(lien.de, lien.a)] = math.fsum(filter(None, passes))
    assert len(attendu) > 5 and monde.negoce.grain == pytest.approx(attendu)


def test_des_marchands_portent_d_abord_ce_qui_rapporte_le_plus(monde, regles):
    marches = N._Marches(monde, N.Jour(monde, regles))
    offres = [(0.01, 3, 100.0), (2.0, 8, 30.0), (0.5, 1, 50.0)]
    assert marches._charger(offres, 1000.0) == offres
    assert marches._charger(offres, 60.0) == [(2.0, 8, 30.0), (0.5, 1, 30.0)]


# --- Les sorties ----------------------------------------------------------------------------------------

def test_une_sortie_taxee_rapporte_au_pays_quitte_et_une_sortie_interdite_ne_laisse_rien_passer(monde, regles, rang):
    lien, k = _lien(monde, regles, SALINS, TERRE_DE_GENEVE), rang["sel"]
    passe = {}
    for niveau in ("libre", "taxee", "interdite"):
        essai = copy.deepcopy(monde)
        N.regler_la_sortie(essai, BOURGOGNE, "sel", niveau)
        trafic = _un_marche(essai, regles, lien)
        passe[niveau] = trafic.kilos.get(k, 0.0)
        coffres = {cle: pieces for jour in essai.monnaie.en_route.values() for cle, pieces in jour.items()}
        attendu = passe[niveau] * monde.biens.etals[SALINS].prix[k] * (regles.sorties["niveaux"][niveau].part or 0.0)
        assert trafic.droits[0] == pytest.approx(attendu) and abs(_ecart(essai)) < 1e-3
        assert coffres.get((BOURGOGNE, MO.PEAGES), 0.0) == pytest.approx(trafic.droits[0] + trafic.peages[1])
    assert passe["libre"] > passe["taxee"] > 0 == passe["interdite"]


def test_une_sortie_interdite_a_un_seul_pays_laisse_passer_chez_les_autres(monde, regles, rang):
    N.regler_la_sortie(monde, BOURGOGNE, "sel", N.INTERDITE, SAVOIE)
    jour, k = N.Jour(monde, regles), rang["sel"]
    assert jour.droits(SALINS, TERRE_DE_GENEVE) == {k: math.inf} and jour.droits(SALINS, 10445) == {} == jour.droits(SALINS, DIJON)
    # Une sortie taxée pour tous et interdite à un seul : il subit la plus dure des deux.
    N.regler_la_sortie(monde, BOURGOGNE, "sel", "taxee")
    jour = N.Jour(monde, regles)
    assert jour.droits(SALINS, TERRE_DE_GENEVE) == {k: math.inf} and jour.droits(SALINS, 10445) == {k: regles.sorties["niveaux"]["taxee"].part}
    assert (N.sortie_du_pays(monde, BOURGOGNE, "sel"), N.sortie_du_pays(monde, BOURGOGNE, "sel", SAVOIE)) == ("taxee", N.INTERDITE)


def test_regler_une_sortie_est_au_prince_et_ne_vise_qu_un_bien_et_un_pays_connus(monde):
    lecture = D.Lecture(monde)
    vassal = next(m.id for m in monde.maisons if m.suzerain == SAVOIE)
    assert N.refus_d_une_sortie(lecture, SAVOIE, "sel", N.INTERDITE, FRANCE) is None
    for maison, bien, niveau, vers, motif in ((vassal, "sel", N.LIBRE, "", "droit du prince"), (SAVOIE, "ambre", N.LIBRE, "", "bien inconnu"),
                                              (SAVOIE, "sel", "dime", "", "niveau invalide"), (SAVOIE, "sel", N.LIBRE, SAVOIE, "un autre pays"),
                                              (SAVOIE, "sel", N.LIBRE, vassal, "un autre pays"), (SAVOIE, B.GRAIN, N.LIBRE, "", "bien inconnu")):
        assert motif in N.refus_d_une_sortie(lecture, maison, bien, niveau, vers), (maison, bien, niveau, vers)


# --- Ce qui est passé ------------------------------------------------------------------------------------

def test_ce_que_vend_une_province_est_ce_que_ses_voisines_achetent(depart):
    vendu, achete = N.ventes_et_achats(depart)
    total = math.fsum(math.fsum(trafic.florins) for trafic in depart.negoce.trafics.values())
    assert math.fsum(vendu.values()) == pytest.approx(total) == pytest.approx(math.fsum(achete.values())) and total > 1_000_000
    places = N.places_passantes(depart)
    assert places[CHAMBERY] == pytest.approx(vendu[CHAMBERY] + achete[CHAMBERY]) and list(places) == sorted(places)


# --- Les choix d'un prince ---------------------------------------------------------------------

@pytest.mark.parametrize("maison", [SAVOIE, MILAN, SUISSES])
def test_la_prevision_d_un_peage_est_ce_que_les_mois_rapportent(monde, regles, maison):
    """Ce que le prince en lit avant de choisir, puis ce que six mois de marché en font, à côté d'un pays qui n'a rien changé."""
    prevus = N.Prevision(monde, maison).niveaux
    parts = [niveau.part for niveau in regles.niveaux.values()]
    assert parts == sorted(parts) and [prevus[id_][1] for id_ in regles.niveaux] == sorted((v for _f, v in prevus.values()), reverse=True)
    assert prevus["franchise"][0] == 0 < prevus["leger"][0] < prevus["lourd"][0]
    essais = {}
    for niveau in ("coutume", "ecrasant"):
        essais[niveau] = copy.deepcopy(monde)
        N.fixer_peage(essais[niveau], maison, niveau)
        _marche_seul(essais[niveau], 6)
    entre = {niveau: N.Prevision(essai, maison).niveaux[niveau][1] for niveau, essai in essais.items()}
    assert entre["ecrasant"] / entre["coutume"] == pytest.approx(prevus["ecrasant"][1] / prevus["coutume"][1], rel=0.15)
    assert N.recettes_du_mois(essais["ecrasant"], maison) > N.recettes_du_mois(essais["coutume"], maison)


def test_la_prevision_d_une_foire_est_ce_qu_elle_amene(monde, regles):
    """Une foire à Chambéry : trois mois plus tard, la place achète plus qu'elle n'aurait fait, et ses halles en ont leur part."""
    peages, aux_halles, gagnees = N.Prevision(monde, SAVOIE).foire(CHAMBERY)
    assert min(peages, aux_halles, gagnees) > 0 and CHAMBERY in N.Prevision(monde, SAVOIE).places
    temoin = copy.deepcopy(monde)
    monde.negoce.foires = {**monde.negoce.foires, CHAMBERY: DEPART}
    _marche_seul(monde, 4)
    _marche_seul(temoin, 4)
    avec, sans = (N.ventes_et_achats(essai)[1][CHAMBERY] for essai in (monde, temoin))
    assert avec - sans == pytest.approx(gagnees, rel=0.75) and avec * regles.foires["ventes"] == pytest.approx(aux_halles, rel=0.25)


def _deposer(monde, **intention):
    geste = I.recevoir_intention(monde, intention)
    geste.appliquer(monde)
    monde.intentions_en_attente = []
    return geste


def _refus(monde, **intention) -> str:
    avant = list(monde.intentions_en_attente)
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, intention)
    assert monde.intentions_en_attente == avant
    return str(refus.value)


def test_un_prince_regle_son_peage_et_seule_la_tete_du_pays_le_fait(monde, regles):
    _deposer(monde, type="fixer_peage", maison=SAVOIE, niveau="lourd")
    assert monde.negoce.peages == {SAVOIE: "lourd"} and N.niveau_du_peage(monde, SAVOIE, regles).id == "lourd"
    jour = N.Jour(monde, regles)
    assert jour.peages[CHAMBERY] == regles.niveaux["lourd"].part
    assert N.derive_de_la_concorde(monde, SAVOIE) == regles.niveaux["lourd"].concorde < 0
    comptes = MO.charger_regles()
    avec = MO.derives_du_mois(monde, SAVOIE, comptes)["concorde"]
    # Revenir à la coutume n'écrit rien : le défaut ne se range pas.
    _deposer(monde, type="fixer_peage", maison=SAVOIE, niveau=regles.peage["par_defaut"])
    assert monde.negoce.peages == {} and N.derive_de_la_concorde(monde, SAVOIE) == 0
    assert avec == pytest.approx(MO.derives_du_mois(monde, SAVOIE, comptes)["concorde"] + regles.niveaux["lourd"].concorde)
    vassal = next(m.id for m in monde.maisons if m.suzerain == SAVOIE)
    assert "le droit du prince" in _refus(monde, type="fixer_peage", maison=vassal, niveau="lourd")
    assert "niveau invalide" in _refus(monde, type="fixer_peage", maison=SAVOIE, niveau="dime")


def test_deux_peages_du_meme_jour_n_en_font_qu_un_le_dernier(monde):
    for niveau in ("lourd", "leger"):
        I.recevoir_intention(monde, {"type": "fixer_peage", "maison": SAVOIE, "niveau": niveau})
    assert [geste.niveau for geste in monde.intentions_en_attente] == ["leger"]


def test_une_foire_se_paie_s_ouvre_attire_et_coute_au_mois(monde, regles):
    _riche(monde, SAVOIE)
    cid = CHAMBERY
    lecture = D.Lecture(monde)
    prix = N.prix_d_une_foire(lecture, SAVOIE, regles)
    avant = MO.tresor_de(monde, SAVOIE)
    _deposer(monde, type="tenir_une_foire", maison=SAVOIE, cell=cid, ouvre=True)
    assert cid in monde.negoce.foires and MO.tresor_de(monde, SAVOIE) == pytest.approx(avant - prix)
    assert abs(_ecart(monde)) < 1e-3
    lecture = D.Lecture(monde)
    assert N.foires_du_pays(lecture, SAVOIE, regles) == [cid]
    # La deuxième coûte plus cher que la première.
    assert N.prix_d_une_foire(lecture, SAVOIE, regles) > prix
    assert "déjà" in _refus(monde, type="tenir_une_foire", maison=SAVOIE, cell=cid, ouvre=True)
    avant = MO.tresor_de(monde, SAVOIE)
    N.tenir_les_foires(monde, {})
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(avant - regles.foires["par_mois_florins"])
    assert N.depenses_du_mois(monde, SAVOIE) == regles.foires["par_mois_florins"]
    _deposer(monde, type="tenir_une_foire", maison=SAVOIE, cell=cid, ouvre=False)
    assert cid not in monde.negoce.foires
    assert "aucune foire" in _refus(monde, type="tenir_une_foire", maison=SAVOIE, cell=cid, ouvre=False)


def test_une_foire_que_son_prince_ne_paie_plus_ferme(monde, regles):
    lecture = D.Lecture(monde)
    cid = min(monde.negoce.foires)
    prince = N.tenants_des_foires(lecture, regles)[cid]
    etat = monde.monnaie
    etat.perdu += etat.tresors[prince]
    etat.tresors[prince] = 0.0
    N.tenir_les_foires(monde, {})
    assert cid not in monde.negoce.foires and monde.negoce.foires


def test_la_foire_de_geneve_est_a_qui_tient_geneve_et_son_peage_au_pays_du_bourg(monde, regles):
    lecture = D.Lecture(monde)
    assert N.tenants_des_foires(lecture, regles)[TERRE_DE_GENEVE] == GENEVE
    assert N.tenants(lecture, regles)[TERRE_DE_GENEVE] == SAVOIE
    assert "ne tient pas cette place" in _refus(monde, type="tenir_une_foire", maison=SAVOIE, cell=TERRE_DE_GENEVE, ouvre=False)
    place = regles.par_terre[TERRE_DE_GENEVE]
    G.transmettre(monde, TERRE_DE_GENEVE, GENEVE, SAVOIE, (place.rang,))
    assert N.tenants_des_foires(D.Lecture(monde), regles)[TERRE_DE_GENEVE] == SAVOIE


def test_les_foires_deposees_le_meme_jour_se_partagent_le_tresor(monde, regles):
    lecture = D.Lecture(monde)
    prix = N.prix_d_une_foire(lecture, SAVOIE, regles)
    _riche(monde, SAVOIE, prix + 10.0)
    I.recevoir_intention(monde, {"type": "tenir_une_foire", "maison": SAVOIE, "cell": CHAMBERY, "ouvre": True})
    assert I.pieces_libres(monde, SAVOIE) == pytest.approx(10.0)
    assert "le trésor ne suffit pas" in _refus(monde, type="tenir_une_foire", maison=SAVOIE, cell=AOSTE, ouvre=True)
    assert "un ordre attend déjà" in _refus(monde, type="tenir_une_foire", maison=SAVOIE, cell=CHAMBERY, ouvre=True)


@pytest.mark.parametrize("champs, motif", [
    ({"cell": True, "ouvre": True}, "ne tient pas cette place"), ({"cell": 10322, "ouvre": True}, "ne tient pas cette place"),
    ({"cell": CHAMBERY, "ouvre": 1}, "vrai ou faux")])
def test_une_foire_mal_demandee_est_refusee(monde, champs, motif):
    assert motif in _refus(monde, type="tenir_une_foire", maison=SAVOIE, **champs)


