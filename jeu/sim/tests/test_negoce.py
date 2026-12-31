"""Le négoce (`sim/negoce.py`, `data/negoce.toml`) : les courants de marchands, leur route, les péages et les foires.

- Les données : des places qui sont bien les lieux de la carte, des courants entre deux d'entre elles.
- La route : la moins chère ; un péage, une armée, la peste, un siège, une guerre la détournent, une foire l'attire.
- Les pièces : l'arrivée paie le départ, la route et les péages ; aucune ne naît.
- Les choix d'un prince : son péage, ses foires, et ce que la prévision en dit, qui est ce que le mois rapporte.
"""
import copy
from dataclasses import replace
import math
import tomllib

import pytest

import sim.constants as c
from sim import diplomatie as D, guerre as G, intentions as I, modificateurs as M, monnaie as MO, negoce as N, peste as P
from sim.noms import noms_depuis_monde
from sim.world import World

SAVOIE, FRANCE, MILAN, GENEVE, SUISSES = "grande-12", "grande-3", "grande-10", "grande-71", "institution-12"
CHAMBERY, TERRE_DE_GENEVE, AOSTE = 10433, 10434, 10444


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return N.charger_regles()


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 60
    return monde


def _document():
    with open(N._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _ecart(monde):
    etat = monde.monnaie
    return MO.total(etat) - (etat.depart + etat.frappe - etat.perdu)


def _courant(regles, id_):
    return next(courant for courant in regles.courants if courant.id == id_)


def _chez_la_savoie(monde, regles):
    """Un courant qui traverse la Savoie sans y partir ni y arriver, et sa route du jour."""
    jour = N.Jour(monde, regles)
    for courant in regles.courants:
        chemin, cout = N.choisir_la_route(jour, courant)
        if SAVOIE in jour.pays_traverses(chemin) and SAVOIE not in (jour.tenants.get(courant.de), jour.tenants.get(courant.a)):
            return courant, chemin, cout
    pytest.fail("aucun courant ne traverse la Savoie : échantillon vide")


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
    (("commerce", "marge"), 1.5, "commerce.marge"),
    (("voyage", "km_par_jour"), -3, "voyage.km_par_jour"),
    (("voyage", "relief", "montagne"), 0, "voyage.relief.montagne"),
    (("peage", "par_defaut"), "dime", "peage.par_defaut"),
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


@pytest.mark.parametrize("champ, valeur, motif", [
    ("sorte", "ambre", "sorte"), ("de", "atlantide", "de"), ("florins_par_an", -1, "florins_par_an"), ("nom", "", "nom")])
def test_un_courant_qui_ne_tient_pas_est_refuse(champ, valeur, motif):
    document = _document()
    document["courants"][0][champ] = valeur
    with pytest.raises(N.NegoceInvalide, match=motif):
        N.lire_regles(document)


def test_un_courant_ne_part_pas_d_ou_il_arrive_et_ne_se_repete_pas():
    document = _document()
    document["courants"][0]["a"] = document["courants"][0]["de"]
    with pytest.raises(N.NegoceInvalide, match="entre deux places"):
        N.lire_regles(document)
    document = _document()
    document["courants"].append(dict(document["courants"][0]))
    with pytest.raises(N.NegoceInvalide, match="un courant neuf"):
        N.lire_regles(document)


# Ces places de 1400 ne sont pas des lieux de la carte : la table les nomme, et leur province les porte.
_HORS_DE_LA_CARTE = {"venise", "nuremberg", "caffa"}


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


def test_une_place_dont_le_rang_n_existe_pas_arrete_le_monde(monde, regles):
    geneve = regles.par_terre[TERRE_DE_GENEVE]
    faux = replace(regles, par_terre=regles.par_terre | {TERRE_DE_GENEVE: replace(geneve, rang=99)})
    with pytest.raises(N.NegoceInvalide, match="places.geneve.rang"):
        N.installer(monde, faux)


def test_au_premier_jour_chaque_courant_a_sa_route_et_rien_n_est_paye(depart, regles):
    etat = depart.negoce
    assert set(etat.passages) == {courant.id for courant in regles.courants}
    for courant in regles.courants:
        passage = etat.passages[courant.id]
        assert passage.chemin[0] == courant.de and passage.chemin[-1] == courant.a, courant.id
        assert passage.florins > 0 and passage.jours > 0, courant.id
    assert set(etat.foires) == set(regles.foires_du_premier_jour) and etat.foires
    assert not etat.peages and abs(_ecart(depart)) < 1e-3
    assert depart.monnaie.en_route == {}


def test_un_monde_construit_a_la_main_n_a_pas_de_negoce():
    monde = World(cells={}, adjacency=[])
    assert monde.negoce is None and "negoce" not in monde.to_dict()
    N.avancer(monde)
    N.tenir_les_foires(monde, {})
    assert N.recettes_du_mois(monde, SAVOIE) == 0.0 == N.depenses_du_mois(monde, SAVOIE)


# --- La route -------------------------------------------------------------------------

def test_la_route_est_la_moins_chere_et_son_cout_est_celui_de_ses_etapes(monde, regles):
    jour = N.Jour(monde, regles)
    for courant in regles.courants[::9]:
        chemin, cout = N.choisir_la_route(jour, courant)
        pas = [jour.pas(de, a, base) for de, a, base, _jours, _mer in jour.etapes(chemin)]
        assert cout == pytest.approx(math.fsum(pas))
        # Aucune terre voisine de la route ne la raccourcit d'un détour.
        for de, a in zip(chemin, chemin[1:]):
            direct = min(jour.pas(de, a, arete[1]) for arete in jour.reseau[de] if arete[0] == a)
            for milieu, base, _jours, _mer in jour.reseau[de]:
                for bout, suite, _jours_, _mer_ in jour.reseau.get(milieu, ()):
                    if bout == a:
                        assert jour.pas(de, milieu, base) + jour.pas(milieu, a, suite) >= direct - 1e-12


def test_un_autre_peage_ou_une_autre_foire_relit_le_cout_de_chaque_terre(monde, regles):
    """Les coûts des arêtes se gardent le temps d'un jour, jamais d'un choix à l'autre."""
    jour = N.Jour(monde, regles)
    courant, chemin, _cout = _chez_la_savoie(monde, regles)
    lourd = max(regles.niveaux.values(), key=lambda n: n.part).id
    choix = [jour, jour.autrement(peages={**jour.niveaux, SAVOIE: lourd}), jour.autrement(foires=jour.foires | set(chemin))]
    couts = []
    for essai in choix:
        for a_rebours in (False, True):
            lus, precedentes = essai.arbre(courant.de, a_rebours=a_rebours)
            assert len(precedentes) > len(chemin)
            for cid, venue in precedentes.items():
                base = min(arete[1] for arete in essai.reseau[venue] if arete[0] == cid)
                pas = essai.pas(cid, venue, base) if a_rebours else essai.pas(venue, cid, base)
                assert lus[cid] == pytest.approx(lus[venue] + pas)
        couts.append(essai.arbre(courant.de)[0][courant.a])
    assert couts[1] > couts[0] > couts[2]


def test_un_peage_plus_lourd_laisse_partir_des_marchands(monde, regles):
    prevision = N.Prevision(monde, SAVOIE)
    entrent = [prevision.niveaux[n.id][1] for n in sorted(regles.niveaux.values(), key=lambda n: n.part)]
    assert entrent == sorted(entrent, reverse=True) and entrent[0] > entrent[-1] > 0
    assert prevision.niveaux["franchise"][0] == 0 < prevision.niveaux["leger"][0]


@pytest.mark.parametrize("cause", ["siege", "armee", "guerre", "peste"])
def test_ce_qui_effraie_un_marchand_le_detourne(monde, regles, cause, monkeypatch):
    courant, chemin, cout = _chez_la_savoie(monde, regles)
    tenants = N.Jour(monde, regles).tenants
    lieu = next(cid for cid in chemin[1:-1] if tenants[cid] == SAVOIE)
    armee = G.Armee(1, FRANCE, lieu, 0, ((10322, 0, 500),), 5000.0, 0)
    if cause == "siege":
        monkeypatch.setattr(G, "places_assiegees", lambda _monde: {lieu})
    elif cause == "armee":
        monde.armees = [armee]
    elif cause == "guerre":
        monde.guerres = [G.Guerre(1, tenants[courant.de], SAVOIE, 10)]
    else:
        monkeypatch.setattr(P, "en_cours", lambda _monde: True)
        monkeypatch.setattr(P, "foyer_actif", lambda _monde, cid: True if cid == lieu else None)
    neuf, apres = N.choisir_la_route(N.Jour(monde, regles), courant)
    assert apres > cout
    if cause == "siege":
        assert lieu not in neuf
    if cause == "guerre":
        assert SAVOIE not in {tenants[cid] for cid in neuf}


def test_un_courant_que_rien_ne_laisse_passer_ne_part_pas(monde, regles, monkeypatch):
    courant = regles.courants[0]
    monkeypatch.setattr(G, "places_assiegees", lambda _monde: {courant.de})
    passage = N._passer(N.Jour(monde, regles), courant, monde.negoce.passages[courant.id])
    assert passage.chemin == () and passage.florins == 0 and passage.pays == ()
    assert passage.avant == monde.negoce.passages[courant.id].pays and passage.change_le == monde.ticks_ecoules


def test_un_hospice_au_col_raccourcit_la_route(monde, regles):
    """Un modificateur de voyage rend les journées d'une terre moins chères, sans toucher à ses voisines."""
    courant, chemin, cout = _chez_la_savoie(monde, regles)
    tenants = N.Jour(monde, regles).tenants
    lieu = next(cid for cid in chemin[1:-1] if tenants[cid] == SAVOIE)
    monde.modificateurs = [*monde.modificateurs, M.Pose("hospice", "Hospice du col", N.GRANDEUR_VOYAGE, -0.5, "batiment:1", ("cellule", lieu), 0, None)]
    jour = N.Jour(monde, regles)
    assert jour.facteurs[lieu] == pytest.approx(0.5)
    assert N.choisir_la_route(jour, courant)[1] < cout


# --- Le mois ------------------------------------------------------------------------------

def test_un_courant_paie_ses_vendeurs_la_route_et_les_peages_sans_creer_une_piece(monde, regles):
    courant, _chemin, _cout = _chez_la_savoie(monde, regles)
    monde.ticks_ecoules = 60 + regles.courants.index(courant) % c.FENETRE_FLUX_TICKS
    avant, etat = copy.deepcopy(monde.monnaie.bourses), monde.monnaie
    jour = N.Jour(monde, regles)
    passage = N._passer(jour, courant, None)
    N._livrer(jour, courant, passage)
    paye = math.fsum(avant[courant.a]) - math.fsum(etat.bourses[courant.a])
    peages = {cle: pieces for jour_ in etat.en_route.values() for cle, pieces in jour_.items()}
    # Ce que les marchands rachètent sur place avant de rentrer y reste ; le reste, la route et les péages en partent.
    aux_vendeurs = passage.florins * (1 - regles.commerce["retour"])
    assert paye > aux_vendeurs + math.fsum(passage.peages.values()) > 0 and abs(_ecart(monde)) < 1e-3
    assert peages[SAVOIE, MO.PEAGES] == pytest.approx(passage.peages[SAVOIE])
    assert passage.peages[SAVOIE] == pytest.approx(passage.florins * jour.peages[CHAMBERY] * passage.pays.count(SAVOIE))
    rang = N.rang_de_la_place(regles, courant.de)
    assert etat.bourses[courant.de][rang] > avant[courant.de][rang]


def test_un_mois_du_monde_tous_les_courants_partent_une_fois_et_le_peage_arrive_au_tresor(monde, regles):
    for _ in range(c.FENETRE_FLUX_TICKS):
        N.avancer(monde)
        monde.ticks_ecoules += 1
    partis = [passage.le for passage in monde.negoce.passages.values()]
    assert min(partis) >= 60 and len(set(partis)) == min(c.FENETRE_FLUX_TICKS, len(regles.courants))
    attendu = N.recettes_du_mois(monde, SAVOIE)
    en_route = math.fsum(pieces for jour in monde.monnaie.en_route.values() for (maison, ligne), pieces in jour.items()
                         if (maison, ligne) == (SAVOIE, MO.PEAGES))
    assert attendu > 0 and en_route == pytest.approx(attendu) and abs(_ecart(monde)) < 1e-3


def test_une_place_ruinee_n_achete_qu_une_part_de_ses_pieces(monde, regles):
    courant = regles.courants[0]
    etat = monde.monnaie
    etat.perdu += math.fsum(etat.bourses[courant.a]) * 0.999
    etat.bourses[courant.a] = [pieces * 0.001 for pieces in etat.bourses[courant.a]]
    avant = math.fsum(etat.bourses[courant.a])
    jour = N.Jour(monde, regles)
    passage = N._passer(jour, courant, None)
    N._livrer(jour, courant, passage)
    # La dernière journée de route se dépense chez les acheteurs : elle leur revient.
    _de, _a, base, _jours, _mer = jour.etapes(passage.chemin)[-1]
    paye = avant - math.fsum(etat.bourses[courant.a]) + passage.florins * base * jour.facteurs.get(courant.a, 1.0)
    assert paye == pytest.approx(avant * regles.commerce["part_des_acheteurs"]) and abs(_ecart(monde)) < 1e-3


# --- Les choix d'un prince ---------------------------------------------------------------------

@pytest.mark.parametrize("maison", [SAVOIE, FRANCE, MILAN, "grande-27", SUISSES])
def test_la_prevision_d_un_peage_est_ce_que_le_mois_rapporte(monde, regles, maison):
    for niveau in regles.niveaux:
        prevu, entrent = N.Prevision(monde, maison).niveaux[niveau]
        essai = copy.deepcopy(monde)
        N.fixer_peage(essai, maison, niveau)
        jour = N.Jour(essai, regles)
        passages = [N._passer(jour, courant, None) for courant in regles.courants]
        assert prevu == pytest.approx(math.fsum(p.peages.get(maison, 0.0) for p in passages)), niveau
        assert entrent == sum(maison in p.pays for p in passages), niveau


def test_la_prevision_d_une_foire_est_ce_qu_elle_amene(monde, regles):
    prevision = N.Prevision(monde, SAVOIE)
    amenent = 0
    for cid in sorted(prevision.places)[:4]:
        peages, au_lieu, gagnees = prevision.foire(cid)
        jour, avec = N.Jour(monde, regles), N.Jour(monde, regles).autrement(foires={*monde.negoce.foires, cid})
        avant, apres = ([N._passer(j, courant, None) for courant in regles.courants] for j in (jour, avec))
        assert peages == pytest.approx(math.fsum(p.peages.get(SAVOIE, 0) for p in apres) - math.fsum(p.peages.get(SAVOIE, 0) for p in avant))
        assert au_lieu == pytest.approx(math.fsum(p.florins for p in apres if cid in p.chemin) * regles.foires["ventes"])
        assert gagnees == sum(SAVOIE in b.pays and SAVOIE not in a.pays for a, b in zip(avant, apres))
        amenent += au_lieu > 0
    assert amenent, "aucune foire de Savoie n'amène de marchand : échantillon vide"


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


