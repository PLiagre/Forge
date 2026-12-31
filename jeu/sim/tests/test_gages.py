"""Ce qu'un conseil coûte, et ce que le pays en pense (`sim/gages.py`, `monnaie.py`, `ordres.py`, `vassalite.py`, `famille_ia.py`).

- Un homme demande au carré de son talent une part de ce qu'un mois ordinaire rapporte ; son caractère y change.
- Le trésor le paie chaque mois à la cour du prince ; celui qu'il ne peut pas payer en entier s'en va, sans rien prendre.
- Chaque trait qui compte se lit dans la loyauté des ordres, et le vassal qui siège estime mieux son suzerain.
- Qui n'a pas de quoi payer ne nomme personne ; l'IA garde un an de gages devant elle.
"""
import copy
import math
import tomllib
from dataclasses import replace

import pytest

from sim import (conseil as CS, constants as C, diplomatie as D, famille as F, famille_ia as IAF, famille_servie as S, gages as GA, gestes_de_la_famille as G,
                 intentions as I, jauges as J, monnaie as MO, ordres as O)
from sim.tests.test_conseil import CHANCELIER, MARECHAL, TRESORIER, _sieges
from sim.tests.test_famille_vie import _changer, _ne
from sim.tests.test_guerre import _illisible
from sim.tests.test_vassalite import FRANCE, GRUYERE, JOUR, MOUDON, NICE, SAVOIE
from sim.world import World

PLACES = (TRESORIER, CHANCELIER, MARECHAL)
RECETTES = 1000.0


@pytest.fixture(scope="module")
def depart():
    monde = World.charger(rng_seed=0)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    return monde


@pytest.fixture
def monde(depart):
    """La Savoie, son trésor plein, et trois parents sans caractère ni qualité qui excellent chacun dans un domaine."""
    monde = copy.deepcopy(depart)
    monde.monnaie.tresors[SAVOIE] = 10_000.0
    for rang, place in enumerate(PLACES):
        _ne(monde, f"personne-{place}", 40, talents=tuple(9.0 if domaine == rang else 1.0 for domaine in range(3)), nom=f"Alix de {place}")
    return monde


@pytest.fixture(scope="module")
def regles():
    return GA.charger_regles()


def _document():
    with open(GA._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _asseoir(monde, *places, maison=SAVOIE) -> list:
    """Chacun à la charge qui porte son nom."""
    for place in places:
        CS.nommer(monde, maison, place, f"personne-{place}")
    return [monde.famille.personnes[f"personne-{place}"] for place in places]


def _doue(individu, talent, *traits):
    """Le même, qui vaut autant dans tous les domaines, avec ces traits."""
    return replace(individu, talents=(talent,) * 3, traits=traits)


# --- Les données ------------------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("gages", "des_recettes"), 1.5, "gages.des_recettes"),
    (("gages", "mois_d_avance"), -1, "gages.mois_d_avance"),
    (("traits", "ambitieux", "gages"), "cher", "traits.ambitieux.gages"),
    (("traits", "lettre", "loyaute"), {"paysans": 5}, "traits.lettre.loyaute"),
    (("traits", "ruse"), {"gages": 2}, "traits.ruse"),
    (("traits", "lettre"), {}, "traits.lettre"),
    (("vassal", "humeur"), math.nan, "vassal.humeur"),
    (("vassal", "nom"), " ", "vassal.nom"),
    (("ia", "mois_d_avance"), "un an", "ia.mois_d_avance"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    GA.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(O.OrdreInvalide, match=motif):
        GA.lire_regles(document)
    sans = _document()
    del sans[chemin[0]]
    with pytest.raises(O.OrdreInvalide, match="attendus"):
        GA.lire_regles(sans)


# --- Ce qu'il demande ---------------------------------------------------------------------------

def test_un_homme_demande_au_carre_de_son_talent_et_selon_son_caractere(monde, regles):
    individu, part = monde.famille.personnes[f"personne-{TRESORIER}"], regles.gages.des_recettes

    def demande(talent, *traits, recettes=RECETTES):
        return GA.gages(monde, _doue(individu, talent, *traits), TRESORIER, recettes)

    assert demande(10) == pytest.approx(RECETTES * part) and demande(5) == pytest.approx(demande(10) / 4) and demande(0) == 0
    assert demande(10, recettes=2 * RECETTES) == pytest.approx(2 * demande(10))
    assert demande(8, "ambitieux") / demande(8) == pytest.approx(regles.traits["ambitieux"].gages)
    assert demande(8, "loyal") / demande(8) == pytest.approx(regles.traits["loyal"].gages)
    assert demande(8, "loyal", "ambitieux") / demande(8) == pytest.approx(regles.traits["loyal"].gages * regles.traits["ambitieux"].gages)
    assert demande(8, "robuste") == demande(8), "un trait qui n'est pas aux données ne change pas son prix"
    # Le talent compté est celui de la charge : un bon comptable demande peu pour mener l'ost.
    comptable = monde.famille.personnes[f"personne-{TRESORIER}"]
    assert GA.gages(monde, comptable, MARECHAL, RECETTES) < GA.gages(monde, comptable, TRESORIER, RECETTES) / 10


def test_les_gages_se_comptent_sur_un_mois_ordinaire(monde):
    """Le mois de janvier 1400 ne rapporte rien encore : un homme demande quand même ce qu'il demandera au printemps."""
    clos = monde.monnaie.comptes[SAVOIE][MO.CLOS]
    assert MO.recettes_ordinaires(monde.monnaie, SAVOIE) < MO.recettes_prevues(monde, SAVOIE) / 2, "échantillon : un mois creux"
    voulues = GA.recettes_du_mois(monde, SAVOIE)
    assert voulues == MO.recettes_prevues(monde, SAVOIE) > 0
    monde.monnaie.comptes[SAVOIE][MO.CLOS] = {ligne: 10 * pieces for ligne, pieces in clos.items()}
    assert GA.recettes_du_mois(monde, SAVOIE) == voulues
    _asseoir(monde, *PLACES)
    assert GA.du_mois(monde, SAVOIE) == pytest.approx(sum(
        GA.gages(monde, monde.famille.personnes[f"personne-{place}"], place, voulues) for place in PLACES))
    assert GA.du_mois(monde, FRANCE) == 0, "un conseil vide ne coûte rien"


# --- Le mois --------------------------------------------------------------------------------------

def _payer(monde, engagees=()) -> dict:
    """Paie les conseils et rend ce que la Savoie a versé, et ce que la bourse de sa cour a reçu."""
    etat, (cell_id, rang) = monde.monnaie, MO._lieu_de_depense(monde, next(m for m in monde.maisons if m.id == SAVOIE))
    tresor, bourse, total = etat.tresors[SAVOIE], etat.bourses[cell_id][rang], MO.total(etat)
    GA.payer_les_conseils(monde, etat, dict(engagees))
    assert MO.total(etat) == pytest.approx(total, abs=1e-6), "aucune pièce ne naît ni ne se perd"
    return {"verse": tresor - etat.tresors[SAVOIE], "recu": etat.bourses[cell_id][rang] - bourse,
            "ligne": -etat.comptes[SAVOIE][MO.EN_COURS].get(MO.GAGES, 0.0)}


def test_le_tresor_paie_chaque_mois_son_conseil_a_sa_cour(monde):
    assert _payer(monde) == {"verse": 0, "recu": 0, "ligne": 0}
    _asseoir(monde, *PLACES)
    du = GA.du_mois(monde, SAVOIE)
    assert du > 100 and MO.prevoir(monde, SAVOIE)[MO.GAGES] == pytest.approx(-du), "la page du trésor annonce ce que le mois prendra"
    paye = _payer(monde)
    assert paye == pytest.approx({"verse": du, "recu": du, "ligne": du}) and set(_sieges(monde)) == set(PLACES)


def test_le_mois_du_monde_paie_le_conseil_avant_la_cour(monde):
    """Par le mois du moteur : la ligne des gages y est, et la cour ne prend que ce qui reste."""
    monde.ticks_ecoules += C.FENETRE_FLUX_TICKS
    temoin = copy.deepcopy(monde)
    _asseoir(monde, *PLACES)
    for m in (monde, temoin):
        MO.au_mois(m)
    lignes, sans = (m.monnaie.comptes[SAVOIE][MO.EN_COURS] for m in (monde, temoin))
    assert -lignes[MO.GAGES] > 100 and MO.GAGES not in sans
    assert lignes[MO.COUR] > sans[MO.COUR], "la cour, comptée sur le trésor qui reste, dépense moins"
    assert {ligne: pieces for ligne, pieces in lignes.items() if ligne not in (MO.GAGES, MO.COUR)} == {
        ligne: pieces for ligne, pieces in sans.items() if ligne != MO.COUR}


@pytest.mark.parametrize("payes", [0, 1, 2, 3])
def test_celui_qu_on_ne_peut_pas_payer_s_en_va_sans_rien_prendre(monde, payes):
    _asseoir(monde, *PLACES)
    recettes = GA.recettes_du_mois(monde, SAVOIE)
    demandes = [GA.gages(monde, p, place, recettes) for place, p in CS.titulaires(monde, SAVOIE).items()]
    # De quoi payer les premiers, et un florin de moins qu'il n'en faut pour le suivant ; un de trop quand tous le sont.
    engagees = 40.0
    monde.monnaie.tresors[SAVOIE] = engagees + sum(demandes[:payes + 1]) + (1 if payes == len(demandes) else -1)
    avant = len(monde.famille.chronique)
    paye = _payer(monde, {SAVOIE: engagees})
    assert paye["verse"] == pytest.approx(sum(demandes[:payes])) == pytest.approx(paye["ligne"])
    assert list(_sieges(monde)) == list(PLACES[:payes]), "qui n'est pas payé s'en va, les autres restent"
    faits = monde.famille.chronique[avant:]
    assert [(f["sorte"], f["maison"], f["personne"], f["place"]) for f in faits] == [(GA.DEPART, SAVOIE, f"personne-{p}", p) for p in PLACES[payes:]]
    assert all("Alix de" in S.dire_le_fait(monde.famille, f) for f in faits)
    # Sa charge ne rapporte plus rien : le mois compte ses points après la paie.
    reserves = [F.regles_de_la_famille()["conseil"][place]["reserve"] for place in PLACES]
    assert [reserve for reserve, points in CS.apports(monde, SAVOIE, J.charger_regles()).items() if points] == reserves[:payes]


def test_un_monde_sans_monnaie_ne_paie_ni_ne_refuse_personne(monde):
    monde.monnaie = None
    assert GA.recettes_du_mois(monde, SAVOIE) == 0 and GA.refus_faute_de_gages(monde, SAVOIE, monde.famille.personnes[f"personne-{TRESORIER}"], TRESORIER) is None


# --- Nommer ----------------------------------------------------------------------------------------

def test_sans_de_quoi_le_payer_on_ne_nomme_personne(monde, regles):
    intention = {"type": G.NOMMER_AU_CONSEIL, "maison": SAVOIE, "place": TRESORIER, "personne": f"personne-{TRESORIER}"}
    demande = GA.gages(monde, monde.famille.personnes[f"personne-{TRESORIER}"], TRESORIER, GA.recettes_du_mois(monde, SAVOIE))
    monde.monnaie.tresors[SAVOIE] = regles.gages.mois_d_avance * demande - 1
    refus = G.verifier(monde, intention)[0]
    assert refus is not None and refus == MO.refus_faute_de_pieces(regles.gages.mois_d_avance * demande, monde.monnaie.tresors[SAVOIE])
    assert not _illisible(refus, *[m.id for m in monde.maisons])
    with pytest.raises(I.IntentionRefusee):
        I.recevoir_intention(monde, intention)
    monde.monnaie.tresors[SAVOIE] += 2
    assert G.verifier(monde, intention)[0] is None
    I.recevoir_intention(monde, intention)


def test_l_ia_garde_un_an_de_gages_devant_elle(monde, regles):
    """La même Savoie, plus ou moins riche : au complet, à moitié, ou sans personne."""
    recettes = GA.recettes_du_mois(monde, SAVOIE)

    def nommes(tresor) -> dict:
        essai = copy.deepcopy(monde)
        essai.monnaie.tresors[SAVOIE] = tresor
        lus = {}
        for _jour in PLACES:
            choix = IAF._nomination(essai, SAVOIE, remplacer=False)
            if choix is None:
                break
            intention, _raison = choix
            assert G.verifier(essai, intention)[0] is None
            CS.nommer(essai, SAVOIE, intention["place"], intention["personne"])
            lus[intention["place"]] = essai.famille.personnes[intention["personne"]]
        return lus

    riche, gene, pauvre = nommes(50_000.0), nommes(900.0), nommes(0.0)
    assert set(riche) == set(PLACES) and pauvre == {}
    for tresor, choisis in ((50_000.0, riche), (900.0, gene)):
        assert choisis and all(regles.ia.mois_d_avance * GA.gages(monde, p, place, recettes) <= tresor for place, p in choisis.items())
    assert any(GA.talent(monde, gene[p], p) < GA.talent(monde, riche[p], p) for p in gene), "gênée, elle prend moins habile et moins cher"


# --- Ce qu'on en pense -----------------------------------------------------------------------------

DES_TRAITS = [(trait, ordre) for trait, lu in sorted(GA.charger_regles().traits.items()) for ordre in lu.loyaute]


def _raisons(monde, ordre) -> dict:
    return {r["regle"]: r["points"] for r in D.Lecture(monde).raisons_de_l_ordre(SAVOIE, ordre)}


@pytest.mark.parametrize("trait, ordre", DES_TRAITS)
def test_le_caractere_d_un_conseiller_compte_pour_un_ordre_du_pays(monde, regles, trait, ordre):
    regle, temoins = f"{GA.SOURCE}:{TRESORIER}", [o for o in O.ORDRES if o not in regles.traits[trait].loyaute]
    _asseoir(monde, TRESORIER)
    avant = {o: _raisons(monde, o) for o in O.ORDRES}
    assert all(regle not in lues for lues in avant.values()), "un homme sans caractère ne plaît ni ne déplaît"
    _changer(monde, f"personne-{TRESORIER}", traits=(trait,))
    apres = {o: _raisons(monde, o) for o in O.ORDRES}
    points = apres[ordre].pop(regle)
    assert points == regles.traits[trait].loyaute[ordre] != 0 and apres[ordre] == pytest.approx(avant[ordre]), "aucune autre raison ne bouge"
    assert D.Lecture(monde).loyaute(SAVOIE, ordre) == pytest.approx(math.fsum(avant[ordre].values()) + points)
    assert all(apres[o] == pytest.approx(avant[o]) for o in temoins)
    # Il part, on n'en pense plus rien.
    CS.quitter(monde.famille, f"personne-{TRESORIER}")
    assert {o: _raisons(monde, o) for o in O.ORDRES} == {o: pytest.approx(lues) for o, lues in avant.items()}


def test_chaque_ordre_a_de_quoi_se_rejouir_ou_se_plaindre_d_un_conseil():
    assert {ordre for _trait, ordre in DES_TRAITS} == set(O.ORDRES)


def test_un_vassal_qui_siege_en_sait_gre_a_son_suzerain(monde, regles):
    humeurs = {v: D.Lecture(monde).humeur(v) for v in (GRUYERE, MOUDON, NICE)}
    chef = F.chef_de(monde, GRUYERE)
    CS.nommer(monde, SAVOIE, TRESORIER, chef.id)
    lues = {r["regle"]: (r["nom"], r["points"]) for r in D.Lecture(monde).raisons_du_vassal(GRUYERE)}
    assert lues[GA.SOURCE] == (regles.vassal.nom, regles.vassal.humeur)
    assert D.Lecture(monde).humeur(GRUYERE) == pytest.approx(humeurs[GRUYERE] + regles.vassal.humeur)
    # Son caractère ne plaît qu'aux ordres : les autres vassaux n'en pensent rien.
    assert {v: D.Lecture(monde).humeur(v) for v in (MOUDON, NICE)} == pytest.approx({v: humeurs[v] for v in (MOUDON, NICE)})
    CS.quitter(monde.famille, chef.id)
    assert D.Lecture(monde).humeur(GRUYERE) == pytest.approx(humeurs[GRUYERE])
