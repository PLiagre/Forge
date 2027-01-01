"""Le mariage entre deux maisons (`sim/mariage.py`, `gestes_de_la_famille.py`, `famille_ia.py`).

- Une demande acceptée marie, déménage, paie la dot sans rien créer et lie les deux pays ; chaque refus dit sa raison.
- Une demande qui ne tient plus devient caduque, sans réponse elle s'éteint.
- Le joueur et l'IA passent par le même chemin ; la décision du joueur annonce ce qui se fait.
- Sur vingt ans, les mariages de l'IA remplacent les morts sans que les maisons se vident ni débordent.
"""
import collections
import copy
import json
import math
import zlib
from dataclasses import replace

import pytest

import sim.constants as c
from sim import diplomatie as D
from sim import engine, famille as F, famille_ia as IAF, famille_servie as S, famille_vie as V, ia as IA
from sim import foncier as FO
from sim import gestes_de_la_famille as G, guerre as GU, intentions as I, mariage as M, monnaie as MO, sauvegarde as SV
from sim.gestes_de_la_cour import CHAMPS as GESTES_DE_LA_COUR
from sim.noms import noms_depuis_monde
from sim.pages import document_des_decisions
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_famille_vie import _changer, _conseil_complet, _foyer, _mois, _ne, _personne
from sim.tests.test_monde import requete_service
from sim.tests.test_pages import ICONES, _IDENTIFIANT, _controler
from sim.world import World

SAVOIE, FRANCE, BRABANT, BOURGOGNE, OSMAN = "grande-12", "grande-3", "grande-43", "grande-27", "grande-16"
AMEDEE, BONNE, MARIE = "personne-grande-12", "personne-bonne-savoie", "personne-marie-bourgogne"
PROPOSER, REPONDRE = G.PROPOSER_UN_MARIAGE, G.REPONDRE_A_UN_MARIAGE
NOURRITURE = c.MARCHANDISE_NOURRITURE


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


def _preparer(depart):
    """La Savoie et la France avec une fille et un fils à marier chacune, sans parents connus, et de quoi doter."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = c.FENETRE_FLUX_TICKS
    for maison, nom in ((SAVOIE, "savoie"), (FRANCE, "france")):
        _ne(monde, f"personne-fille-{nom}", 18, maison=maison, sexe=F.FEMME, prenom="Alix", nom=f"Alix de {nom.title()}")
        _ne(monde, f"personne-fils-{nom}", 20, maison=maison, prenom="Raoul", nom=f"Raoul de {nom.title()}")
        _ne(monde, f"personne-cadet-{nom}", 18, maison=maison, prenom="Eudes", nom=f"Eudes de {nom.title()}")
        monde.monnaie.tresors[maison] = 100_000.0
        monde.monnaie.comptes[maison] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: 1_000.0}}
        monde.greniers[maison] = {NOURRITURE: 1_000_000.0}
    return monde


@pytest.fixture
def monde(depart):
    return _preparer(depart)


def _proposer(personne="personne-fille-savoie", parti="personne-fils-france", dot=None, maison=SAVOIE):
    return {"type": PROPOSER, "maison": maison, "personne": personne, "parti": parti, "dot": dot}


def _repondre(accepte, demande=0, maison=FRANCE):
    return {"type": REPONDRE, "maison": maison, "demande": demande, "accepte": accepte}


def _jouer(monde, *intentions):
    for intention in intentions:
        I.recevoir_intention(monde, intention)
    engine._appliquer_intentions(monde)


def _refus(monde, intention) -> str:
    avant = list(monde.intentions_en_attente)
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, intention)
    assert monde.intentions_en_attente == avant
    return str(refus.value)


def _raisons(monde, de, vers) -> dict:
    return {r["regle"]: r["points"] for r in D.Lecture(monde).raisons(de, vers)}


def _kilos(monde) -> float:
    return math.fsum([*(p.get(NOURRITURE, 0.0) for p in monde.greniers.values()),
                      *(groupe.total for groupe in monde.convois.values())])


def _terre(monde):
    """Une terre qu'une maison suivie peut donner en dot à une autre, avec une fille et un gendre pour la recevoir :
    `(cell_id, donneur, receveur)`. En 1400, presque toutes n'ont à donner qu'un village de la cellule de leur siège."""
    examen = M.Examen(monde)
    suivies = list(monde.famille.suivies)
    for donneur in suivies:
        for receveur in suivies:
            if (receveur != donneur and examen.foi(receveur) == examen.foi(donneur)
                    and receveur not in examen.lecture.ennemis(donneur)):
                terres = M.terres_a_donner(examen, donneur, receveur)
                if terres:
                    _ne(monde, "personne-dotee", 18, maison=donneur, sexe=F.FEMME, nom="La Dotée")
                    _ne(monde, "personne-gendre", 20, maison=receveur, nom="Gendre")
                    return terres[0], donneur, receveur
    raise AssertionError("aucune terre à donner")


def _fiche(monde, maison):
    return next(m for m in monde.maisons if m.id == maison)


def _en_terre(donneur, cid):
    return _proposer("personne-dotee", "personne-gendre", {"cell": cid}, maison=donneur)


# ---------- Marier ----------

def test_une_demande_acceptee_marie_demenage_et_paie_la_dot_en_florins(monde):
    assert "mariage" not in _raisons(monde, SAVOIE, FRANCE)
    tresor, pieces = MO.tresor_de(monde, SAVOIE), MO.total(monde.monnaie)
    _changer(monde, "personne-cadet-savoie", tuteur="personne-fille-savoie")
    monde.famille.conseils[SAVOIE] = {"chancelier": {"personne": "personne-fille-savoie", "depuis": 0}}
    I.recevoir_intention(monde, _proposer(dot={"florins": 5000}))
    # La maison qui propose paie : ses florins sont engagés jusqu'au tick.
    assert I.pieces_libres(monde, SAVOIE) == tresor - 5000
    engine._appliquer_intentions(monde)
    demande, = monde.famille.demandes
    assert (demande.de, demande.a, demande.etat, demande.dot) == (SAVOIE, FRANCE, D.EN_ATTENTE, {"florins": 5000})
    assert MO.tresor_de(monde, SAVOIE) == tresor and _personne(monde, "personne-fille-savoie").conjoints == ()
    I.recevoir_intention(monde, _repondre(True))
    engine._appliquer_intentions(monde)
    mariee, epoux = _personne(monde, "personne-fille-savoie"), _personne(monde, "personne-fils-france")
    assert (mariee.maison, mariee.nee, mariee.conjoints) == (FRANCE, SAVOIE, ("personne-fils-france",))
    assert (epoux.maison, epoux.conjoints) == (FRANCE, ("personne-fille-savoie",))
    assert mariee.id in monde.famille.membres[FRANCE] and mariee.id not in monde.famille.membres[SAVOIE]
    assert monde.famille.conseils[SAVOIE] == {} and _personne(monde, "personne-cadet-savoie").tuteur is None
    assert monde.famille.demandes[0].etat == D.ACCEPTEE and monde.famille.demandes[0].reponse["raisons"]
    assert MO.tresor_de(monde, SAVOIE) == tresor - 5000 and MO.total(monde.monnaie) == pytest.approx(pieces)
    assert MO.en_route_vers(monde, FRANCE, MO.DOTS) == 5000
    for de, vers in ((SAVOIE, FRANCE), (FRANCE, SAVOIE)):
        assert _raisons(monde, de, vers)["mariage"] == D.charger_regles().raisons["mariage"].points
    for maison, personne in ((SAVOIE, mariee.id), (FRANCE, epoux.id)):
        fait = S.document_de_la_famille(monde, maison, noms_depuis_monde(monde))["chronique"][0]
        assert (fait["sorte"], fait["personne"]) == (M.MARIAGE, personne)
        assert fait["dit"] == "Raoul de France épouse Alix de Savoie. Dot : 5\u00a0000 florins."
    # Contre-épreuve : un des deux morts, les pays ne sont plus parents.
    V.mourir(monde, epoux.id, "fievre")
    assert "mariage" not in _raisons(monde, SAVOIE, FRANCE)


def test_les_mariages_de_1400_lient_les_pays_des_le_premier_jour(depart):
    assert "mariage" in _raisons(depart, SAVOIE, BOURGOGNE) and "mariage" in _raisons(depart, BOURGOGNE, SAVOIE)
    assert "mariage" not in _raisons(depart, SAVOIE, FRANCE)


def test_la_dot_en_grain_part_en_convoi_sans_rien_perdre(monde):
    avant, grenier = _kilos(monde), monde.greniers[SAVOIE][NOURRITURE]
    I.recevoir_intention(monde, _proposer(dot={"grain_kg": 250_000.0}))
    assert I.grain_libre(monde, SAVOIE) == grenier - 250_000
    engine._appliquer_intentions(monde)
    _jouer(monde, _repondre(True))
    assert monde.greniers[SAVOIE][NOURRITURE] == grenier - 250_000
    assert _kilos(monde) == pytest.approx(avant) and monde.convois


def test_la_dot_en_terre_change_de_maitre_avec_ses_routes(monde):
    cid, donneur, receveur = _terre(monde)
    rangs = FO.lot_d_une_dot(monde, _fiche(monde, donneur), cid)
    _jouer(monde, _en_terre(donneur, cid))
    assert rangs and all(monde.cells[cid].lieux[r].maitre == donneur for r in rangs)
    _jouer(monde, _repondre(True, maison=receveur))
    routes = monde.routes_des_lieux
    indices, _jours = routes.par_cellule[cid]
    for rang in rangs:
        assert monde.cells[cid].lieux[rang].maitre == receveur and routes.noms[indices[rang]] == receveur


def test_le_tick_applique_le_mariage_et_la_partie_sauvee_le_garde(depart, monde):
    I.recevoir_intention(monde, _proposer(dot={"florins": 500}))
    engine.tick(monde, __import__("random").Random(0), monde.ticks_ecoules)
    relu, _service = SV.relire(SV.emballer(SV.capturer(monde, {}), {}), socle=depart)
    assert relu.famille.en_document() == monde.famille.en_document()
    assert relu.famille.demandes[0].etat == D.EN_ATTENTE and relu.famille.demandes_deposees == 1


def test_l_epoux_d_une_femme_chef_vient_chez_elle_et_elle_paie(monde):
    duchesse = F.chef_de(monde, BRABANT)
    assert duchesse.sexe == F.FEMME and not duchesse.conjoints
    _changer(monde, duchesse.id, naissance=monde.ticks_ecoules - 25 * c.CALENDAR_DAYS_PER_YEAR)
    _changer(monde, "personne-cadet-france", naissance=monde.ticks_ecoules - 25 * c.CALENDAR_DAYS_PER_YEAR)
    monde.monnaie.tresors[BRABANT] = 100_000.0
    partis = [p.id for p in M.partis(monde, BRABANT, F.chef_de(monde, BRABANT))]
    heritier = M.Examen(monde).heritier(SAVOIE)
    assert partis and not any(M.Examen(monde).est_chef(_personne(monde, p)) for p in partis) and heritier not in partis
    cadet = _personne(monde, "personne-cadet-france")
    assert cadet.id != M.Examen(monde).heritier(FRANCE)
    # Elle est aussi un parti pour lui, et lui seul vient.
    assert duchesse.id in [p.id for p in M.partis(monde, FRANCE, cadet)]
    tresor = MO.tresor_de(monde, BRABANT)
    _jouer(monde, _proposer(cadet.id, duchesse.id, {"florins": 1000}, maison=FRANCE))
    _jouer(monde, _repondre(True, maison=BRABANT))
    assert _personne(monde, cadet.id).maison == BRABANT and _personne(monde, duchesse.id).maison == BRABANT
    assert MO.tresor_de(monde, BRABANT) == tresor - 1000 and MO.en_route_vers(monde, FRANCE, MO.DOTS) == 1000


def test_un_chef_ni_un_premier_heritier_ne_quittent_leur_maison(monde):
    duchesse = F.chef_de(monde, BRABANT)
    _changer(monde, duchesse.id, naissance=monde.ticks_ecoules - 25 * c.CALENDAR_DAYS_PER_YEAR)
    _changer(monde, F.chef_de(monde, FRANCE).id, conjoints=())
    refus = _refus(monde, _proposer(F.chef_de(monde, FRANCE).id, duchesse.id, maison=FRANCE))
    assert "chef de sa maison" in refus
    heritier = M.Examen(monde).heritier(FRANCE)
    _changer(monde, heritier, naissance=monde.ticks_ecoules - 20 * c.CALENDAR_DAYS_PER_YEAR)
    assert "premier héritier" in _refus(monde, _proposer(heritier, duchesse.id, maison=FRANCE))


# ---------- Les refus ----------

@pytest.mark.parametrize("intention, raison", [
    (_proposer(maison="maison-x"), "maison inconnue"),
    (_proposer(maison="grande-21"), "n'a pas de chef"),
    (_proposer("personne-inconnue"), "pas de la maison"),
    (_proposer("personne-fils-france"), "pas de la maison"),
    (_proposer("personne-amedee-vii"), "plus de ce monde"),
    (_proposer(AMEDEE), "déjà un conjoint"),
    (_proposer(BONNE), "trop jeune"),
    (_proposer(parti="personne-inconnue"), "parti inconnu"),
    (_proposer(parti="petit:maison-x"), "petit seigneur"),
    (_proposer(parti="personne-amedee-vii"), "même maison"),
    (_proposer(parti="personne-cadet-savoie"), "même maison"),
    (_proposer(parti="personne-marie-bohun"), "ne se marie pas ici|plus de ce monde"),
    (_proposer(parti=F.chef_de.__name__), "parti inconnu"),
    (_proposer(parti="personne-fille-france"), "même sexe"),
    (_proposer("personne-fils-savoie", BONNE), "même maison"),
    (_proposer(dot={"perles": 1}), "dot mal formée"),
    (_proposer(dot={"florins": 1, "cell": 1}), "dot mal formée"),
    (_proposer(dot={"florins": -3}), "au-dessus de zéro"),
    (_proposer(dot={"florins": 1.5}), "florins entiers"),
    (_proposer(dot={"grain_kg": float("inf")}), "au-dessus de zéro"),
    (_proposer(dot={"florins": 100_001}), "n'a que 100"),
    (_proposer(dot={"grain_kg": 2_000_000}), "n'a pas ce grain"),
    (_proposer(dot={"cell": -5}), "terre inconnue"),
    (_proposer("personne-fils-savoie", "personne-fille-france", {"florins": 10**9}), "n'a que"),
])
def test_chaque_refus_dit_sa_raison(monde, intention, raison):
    lu = _refus(monde, intention)
    assert any(morceau in lu for morceau in raison.split("|")), lu
    assert "grande-" not in lu or "maison-x" in lu


def test_les_refus_du_marie_du_jeune_du_proche_et_de_la_foi(monde):
    _ne(monde, "personne-petit-france", 9, maison=FRANCE, nom="Petit de France")
    _ne(monde, "personne-osman", 20, maison=OSMAN, nom="Osman le jeune")
    _ne(monde, "personne-mort-france", 20, maison=FRANCE, nom="Feu France")
    V.mourir(monde, "personne-mort-france", "fievre")
    assert "trop jeune" in _refus(monde, _proposer(parti="personne-petit-france"))
    assert "même foi" in _refus(monde, _proposer(parti="personne-osman"))
    assert "plus de ce monde" in _refus(monde, _proposer(parti="personne-mort-france"))
    assert "déjà un conjoint" in _refus(monde, _proposer(parti=F.chef_de(monde, FRANCE).id))
    _changer(monde, "personne-fils-france", pere="personne-amedee-vii")
    _changer(monde, "personne-fille-savoie", pere="personne-amedee-vii")
    assert "proche parenté" in _refus(monde, _proposer())


def test_ni_en_guerre_ni_deux_fois(monde):
    I.recevoir_intention(monde, _proposer())
    # Le geste déposé retient déjà les deux personnes.
    assert "attend déjà" in _refus(monde, _proposer("personne-cadet-france", "personne-fille-savoie", maison=FRANCE))
    assert "attend déjà" in _refus(monde, _proposer())
    engine._appliquer_intentions(monde)
    assert "attend déjà" in _refus(monde, _proposer())
    monde.guerres = [*monde.guerres, GU.Guerre(90, FRANCE, SAVOIE, monde.ticks_ecoules)]
    assert "en guerre" in _refus(monde, _proposer("personne-cadet-savoie", "personne-fille-france"))
    assert "en guerre" in _refus(monde, _repondre(True))
    # Refuser reste possible.
    I.recevoir_intention(monde, _repondre(False))


def test_la_terre_d_une_dot(monde):
    cid, donneur, receveur = _terre(monde)
    fiche, examen = _fiche(monde, donneur), M.Examen(monde)

    def refus(terre, qui=receveur):
        return M.refus_de_la_terre(M.Examen(monde), terre, donneur, qui)

    assert refus(cid) is None and cid in M.terres_a_donner(examen, donneur, receveur)
    # La cellule du siège ne se refuse que sans village à y donner.
    sans_village = copy.deepcopy(monde)
    villages = FO.detachables(sans_village, fiche, fiche.cell_id)
    if villages:
        GU.transmettre(sans_village, fiche.cell_id, donneur, "grande-1", villages)
    assert "siège" in M.refus_de_la_terre(M.Examen(sans_village), fiche.cell_id, donneur, receveur)
    etrangere = next(i for i in sorted(monde.cells) if not FO.lot(monde, fiche, i) and i != fiche.cell_id)
    assert "pas de terre" in refus(etrangere)
    hors_carte = next(m.id for m in monde.maisons if m.cell_id is None)
    assert "hors de la carte" in refus(cid, hors_carte)
    assert any("ne touche" in (M.refus_de_la_terre(examen, cid, donneur, m) or "") for m in monde.famille.suivies)
    rangs = FO.lot(monde, fiche, cid)
    monde.foncier.gages = [FO.Gage(0, cid, rangs, "grande-1", donneur, 100, 0, 10_000)]
    assert "en gage" in refus(cid)
    monde.foncier.gages = []
    monde.armees = [GU.Armee(99, "grande-1", cid, 0, ((cid, 0, 100),), 1e4, 50, siege=cid)]
    assert "assiégée" in refus(cid)


def test_chaque_refus_d_une_reponse(monde):
    _jouer(monde, _proposer())
    assert "n'existe plus" in _refus(monde, _repondre(True, demande=7))
    assert "demande invalide" in _refus(monde, _repondre(True, demande="0"))
    assert "pas adressée" in _refus(monde, _repondre(True, maison=BOURGOGNE))
    assert "vrai ou faux" in _refus(monde, _repondre("oui"))
    I.recevoir_intention(monde, _repondre(False))
    assert "déjà partie" in _refus(monde, _repondre(True))
    engine._appliquer_intentions(monde)
    assert monde.famille.demandes[0].etat == D.REFUSEE and "n'attend plus" in _refus(monde, _repondre(True))
    assert _personne(monde, "personne-fille-savoie").conjoints == ()


# ---------- Ce qui ne tient plus ----------

def test_une_proposition_qui_ne_tient_plus_au_tick_est_caduque(monde):
    tresor = MO.tresor_de(monde, SAVOIE)
    I.recevoir_intention(monde, _proposer(dot={"florins": 5000}))
    V.mourir(monde, "personne-fils-france", "fievre")
    engine._appliquer_intentions(monde)
    assert monde.famille.demandes[0].etat == M.CADUQUE and MO.tresor_de(monde, SAVOIE) == tresor


@pytest.mark.parametrize("gater", [
    lambda m: m.monnaie.tresors.__setitem__(SAVOIE, 10.0),
    lambda m: _changer(m, "personne-fils-france", conjoints=(MARIE,)),
    lambda m: setattr(m, "guerres", [*m.guerres, GU.Guerre(90, FRANCE, SAVOIE, m.ticks_ecoules)]),
])
def test_un_oui_qui_ne_tient_plus_ne_marie_pas(monde, gater):
    _jouer(monde, _proposer(dot={"florins": 5000}))
    I.recevoir_intention(monde, _repondre(True))
    gater(monde)
    tresors, chronique = dict(monde.monnaie.tresors), list(monde.famille.chronique)
    engine._appliquer_intentions(monde)
    assert monde.famille.demandes[0].etat == M.CADUQUE and monde.famille.demandes[0].reponse is None
    assert monde.monnaie.tresors == tresors and monde.famille.chronique == chronique
    assert _personne(monde, "personne-fille-savoie").conjoints == ()


def test_sans_reponse_caduque_puis_oubliee(monde):
    regles, debut = F.regles_de_la_famille()["mariage"], monde.ticks_ecoules
    _jouer(monde, _proposer(), _proposer("personne-cadet-savoie", "personne-fille-france"))
    V.mourir(monde, "personne-fille-france", "fievre")
    monde.ticks_ecoules = debut + regles["jours_pour_repondre"] - 1
    V.avancer(monde)
    assert [d.etat for d in monde.famille.demandes] == [D.EN_ATTENTE, M.CADUQUE]
    monde.ticks_ecoules += 1
    V.avancer(monde)
    assert [d.etat for d in monde.famille.demandes] == [D.SANS_REPONSE, M.CADUQUE]
    monde.ticks_ecoules = debut + regles["demandes_gardees_jours"]
    V.avancer(monde)
    assert monde.famille.demandes == [] and monde.famille.demandes_deposees == 2


def test_un_mariage_fait_tomber_les_demandes_qui_attendaient(monde):
    _jouer(monde, _proposer())
    M.conclure(M.Examen(monde), _personne(monde, "personne-cadet-savoie"), _personne(monde, "personne-fille-france"), None)
    assert monde.famille.demandes[0].etat == D.EN_ATTENTE
    M.conclure(M.Examen(monde), _personne(monde, "personne-fils-savoie"), _personne(monde, "personne-fille-savoie"), None)
    assert monde.famille.demandes[0].etat == M.CADUQUE


# ---------- Les petits partis ----------

def test_un_petit_parti_se_marie_au_tick_suivant(monde):
    examen, bas_haut = M.Examen(monde), F.regles_de_la_famille()["mariage"]["ages_d_un_petit_parti"]
    fille = _personne(monde, "personne-fille-savoie")
    petits = M.petits_partis(examen, SAVOIE, fille)
    assert 0 < len(petits) <= F.regles_de_la_famille()["mariage"]["petits_partis"]
    petit = petits[0]
    maison = petit.id.removeprefix(M.PETIT)
    assert petit.sexe == F.HOMME and next(m for m in monde.maisons if m.id == maison).suzerain == SAVOIE
    assert bas_haut[0] <= F.age(petit, monde.ticks_ecoules) <= bas_haut[1]
    assert petit.nom.startswith(f"{petit.prenom}, fils du seigneur ")
    # Le même toute l'année.
    monde.ticks_ecoules += 100
    assert M.petits_partis(M.Examen(monde), SAVOIE, fille) == petits
    assert "ne donne ni ne reçoit de dot" in _refus(monde, _proposer(parti=petit.id, dot={"florins": 1}))
    _jouer(monde, _proposer(parti=petit.id))
    mariee = _personne(monde, fille.id)
    ne = _personne(monde, mariee.conjoints[0])
    # La fille part chez lui.
    assert (mariee.maison, ne.maison, ne.nee, ne.origine) == (maison, maison, maison, V.DU_JEU)
    assert (ne.nom, ne.talents, ne.traits, ne.naissance) == (petit.nom, petit.talents, petit.traits, petit.naissance)
    assert monde.famille.demandes == [] and monde.famille.chronique[-1]["maison"] == SAVOIE
    assert petit.id not in [p.id for p in M.petits_partis(M.Examen(monde), SAVOIE, _personne(monde, "personne-cadet-savoie"))
                            if p.sexe == petit.sexe]
    assert petit.id not in [p.id for p in M.petits_partis(M.Examen(monde), SAVOIE, _ne(monde, "personne-soeur", 20, sexe=F.FEMME))]


def test_une_maison_sans_vassal_trouve_un_petit_parti_chez_ceux_de_son_suzerain(monde):
    """Evrenos n'a pas de vassal, et aucun prince n'a de fille à lui donner : ses pairs chez Osman en ont."""
    examen, evrenos = M.Examen(monde), "seigneurie-5"
    par_id = examen.par_id
    assert not [m for m in monde.maisons if m.suzerain == evrenos]
    petits = M.petits_partis(examen, evrenos, F.chef_de(monde, evrenos))
    assert petits and all(par_id[p.maison].suzerain == par_id[evrenos].suzerain and p.sexe == F.FEMME for p in petits)


def test_un_fils_recoit_la_fille_d_un_petit_seigneur(monde):
    fils = _personne(monde, "personne-fils-savoie")
    petit = M.petits_partis(M.Examen(monde), SAVOIE, fils)[0]
    assert petit.sexe == F.FEMME
    _jouer(monde, _proposer(fils.id, petit.id))
    epouse = _personne(monde, _personne(monde, fils.id).conjoints[0])
    assert (epouse.maison, epouse.nee) == (SAVOIE, petit.id.removeprefix(M.PETIT))
    # Contre-épreuve : mariés chez un vassal, les pays sont les mêmes, rien ne les lie de neuf.
    assert "mariage" not in _raisons(monde, SAVOIE, SAVOIE)


def test_le_fils_d_un_petit_seigneur_prend_son_titre_en_lui_succedant(monde):
    petit = M.petits_partis(M.Examen(monde), SAVOIE, _personne(monde, "personne-fille-savoie"))[0]
    maison = petit.id.removeprefix(M.PETIT)
    _jouer(monde, _proposer(parti=petit.id))
    fils = _personne(monde, "personne-fille-savoie").conjoints[0]
    V.mourir(monde, F.chef_de(monde, maison).id, "fievre")
    chef = F.chef_de(monde, maison)
    assert chef.id == fils and chef.nom.startswith(f"{petit.prenom}, seigneur ")
    # Mort à son tour, il sort du monde : la chronique de sa femme garde son nom.
    V.mourir(monde, fils, "fievre")
    assert fils not in monde.famille.personnes
    dits = [f["dit"] for f in S.document_de_la_famille(monde, SAVOIE, noms_depuis_monde(monde))["chronique"]]
    assert any(petit.nom in dit for dit in dits)


def test_un_petit_seigneur_joueur_mort_avant_la_reponse_ne_casse_rien(monde):
    petit = next(m.id for m in monde.maisons if m.sorte == "plausible" and m.suzerain == SAVOIE)
    monde.maison_du_joueur = petit
    chef = F.chef_de(monde, petit)
    _changer(monde, chef.id, naissance=monde.ticks_ecoules - 30 * c.CALENDAR_DAYS_PER_YEAR)
    _jouer(monde, _proposer(chef.id, "personne-fille-france", maison=petit))
    V.mourir(monde, chef.id, "fievre")
    assert S.document_de_la_famille(monde, petit, noms_depuis_monde(monde))["demandes"]
    monde.ticks_ecoules += 1
    V.avancer(monde)
    assert monde.famille.demandes[0].etat == M.CADUQUE


# ---------- L'IA ----------

def _jour_de(monde, maison):
    """Porte le monde au jour du mois de la maison."""
    jour = zlib.crc32(maison.encode("utf-8")) % c.FENETRE_FLUX_TICKS
    tick = monde.ticks_ecoules + 1
    monde.ticks_ecoules = tick + (jour - tick) % c.FENETRE_FLUX_TICKS


def _gestes_de(monde, maison, joueur=None):
    return [g for g in IAF.decider(monde, [], joueur) if g["intention"]["maison"] == maison]


def test_l_ia_repond_des_le_lendemain_par_le_meme_chemin(monde):
    monde.maison_du_joueur = SAVOIE
    _jouer(monde, _proposer(dot={"florins": 90_000}))
    reponses = lambda: [g for g in IAF.decider(monde, [], SAVOIE, False) if g["intention"]["type"] == REPONDRE]
    assert reponses() == []
    monde.ticks_ecoules += 1
    releve = []
    IA.jouer_ia(monde, releve)
    du_releve, = [e for e in releve if e["intention"]["type"] == REPONDRE]
    assert "refus" not in du_releve and du_releve["raison"]["regle"] == IAF.REGLE_DE_LA_REPONSE
    assert du_releve["intention"]["accepte"] is (du_releve["raison"]["total"] >= 0)
    assert IA.maisons_actives_30j(monde.ticks_ecoules + 1, [du_releve]) == 0
    # La maison du joueur répond seule.
    monde.intentions_en_attente = []
    assert [g for g in IAF.decider(monde, [], FRANCE, False) if g["intention"]["type"] == REPONDRE] == []


def test_l_ia_marie_son_chef_d_abord_et_une_seule_fois(monde):
    # Une charge vide au conseil passerait avant le mariage.
    _conseil_complet(monde, SAVOIE)
    for identifiant in (AMEDEE, MARIE):
        _changer(monde, identifiant, conjoints=())
    _jour_de(monde, SAVOIE)
    # En plus, elle peut ménager quelqu'un de sa cour (`test_cour.py`).
    geste, = [g for g in _gestes_de(monde, SAVOIE) if g["intention"]["type"] not in GESTES_DE_LA_COUR]
    assert geste["intention"]["type"] == PROPOSER and geste["intention"]["personne"] == AMEDEE
    assert geste["raison"]["regle"] == IAF.REGLE_DU_MARIAGE and geste["raison"]["pour_eux"] >= 0
    assert _gestes_de(monde, SAVOIE, SAVOIE) == []
    _jouer(monde, geste["intention"])
    demande, = monde.famille.demandes
    assert demande.etat == D.EN_ATTENTE
    # Tant qu'elle attend, la maison ne marie personne d'autre.
    assert all(g["intention"]["type"] != PROPOSER for g in _gestes_de(monde, SAVOIE))


def test_sans_parti_de_son_rang_un_petit_parti_passe_un_age(monde, monkeypatch):
    monkeypatch.setattr(M, "partis", lambda *a, **k: [])
    # Une charge vide au conseil passerait avant le mariage.
    _conseil_complet(monde, SAVOIE)
    _jour_de(monde, SAVOIE)
    assert [g for g in _gestes_de(monde, SAVOIE) if g["intention"]["type"] == PROPOSER] == []
    _changer(monde, "personne-fils-savoie", naissance=monde.ticks_ecoules - 30 * c.CALENDAR_DAYS_PER_YEAR)
    geste = next(g for g in _gestes_de(monde, SAVOIE) if g["intention"]["type"] == PROPOSER)
    assert geste["raison"]["regle"] == IAF.REGLE_DU_PETIT_PARTI
    assert geste["intention"]["parti"].startswith(M.PETIT)
    _jouer(monde, geste["intention"])
    assert _personne(monde, geste["intention"]["personne"]).conjoints


def test_une_seule_demande_au_joueur_et_pas_deux_dans_l_annee(monde):
    """Toute la France mariée au joueur près : les demandes à la Savoie ne s'empilent pas."""
    monde.maison_du_joueur = SAVOIE
    entre = F.regles_de_la_famille()["mariage"]["jours_entre_demandes"]
    assert IAF._le_joueur_peut_recevoir(M.Examen(monde), SAVOIE)
    _jouer(monde, _proposer("personne-fille-france", "personne-fils-savoie", maison=FRANCE))
    assert not IAF._le_joueur_peut_recevoir(M.Examen(monde), SAVOIE)
    monde.ticks_ecoules += entre - 1
    monde.famille.demandes = [replace(d, etat=D.REFUSEE) for d in monde.famille.demandes]
    assert not IAF._le_joueur_peut_recevoir(M.Examen(monde), SAVOIE)
    monde.ticks_ecoules += 1
    assert IAF._le_joueur_peut_recevoir(M.Examen(monde), SAVOIE)


# ---------- La décision du joueur ----------

def test_la_decision_annonce_ce_que_le_oui_fait(monde):
    monde.maison_du_joueur = SAVOIE
    monde.monnaie.tresors[FRANCE] = 100_000.0
    _jouer(monde, _proposer("personne-fille-france", "personne-fils-savoie", {"florins": 7000}, maison=FRANCE))
    noms = noms_depuis_monde(monde)
    decision, = [d for d in document_des_decisions(monde, SAVOIE, noms=noms)["decisions"] if d["cle"] == "mariage:0"]
    assert decision["titre"] == "Mariage proposé" and "Alix de France pour Raoul de Savoie" in decision["dit"]
    assert decision["jours"] == F.regles_de_la_famille()["mariage"]["jours_pour_repondre"]
    oui, non = decision["choix"]
    assert [case["texte"] for case in oui["cases"]] == ["+15", "+7\u00a0000 florins"] and non["cases"] == []
    assert oui["geste"]["refus"] is None and non["geste"]["refus"] is None
    # La décision se dessine comme les autres : chaque rangée a son icône, aucun mot ne montre un identifiant.
    mots = _controler(monde, decision["rangees"], [choix["geste"] for choix in decision["choix"]], ())
    assert not [m for m in mots if _IDENTIFIANT.search(m)]
    assert all((ICONES / f"{case['icone']}.png").is_file() for case in oui["cases"])
    avant = D.Lecture(monde).opinion(FRANCE, SAVOIE)
    _jouer(monde, json.loads(oui["geste"]["intention"]))
    assert D.Lecture(monde).opinion(FRANCE, SAVOIE) - avant == pytest.approx(15)
    assert MO.en_route_vers(monde, SAVOIE, MO.DOTS) == 7000
    assert _personne(monde, "personne-fille-france").maison == SAVOIE
    assert not [d for d in document_des_decisions(monde, SAVOIE, noms=noms)["decisions"] if d["cle"] == "mariage:0"]


def test_le_non_ne_change_rien(monde):
    _jouer(monde, _proposer("personne-fille-france", "personne-fils-savoie", maison=FRANCE))
    decision, = [d for d in document_des_decisions(monde, SAVOIE, noms=noms_depuis_monde(monde))["decisions"]
                 if d["cle"].startswith("mariage:")]
    avant = D.Lecture(monde).opinion(FRANCE, SAVOIE)
    _jouer(monde, json.loads(decision["choix"][1]["geste"]["intention"]))
    assert monde.famille.demandes[0].etat == D.REFUSEE and D.Lecture(monde).opinion(FRANCE, SAVOIE) == avant


# ---------- Ce qui se sert ----------

def test_les_partis_le_devis_et_les_demandes(monde):
    noms = noms_depuis_monde(monde)
    lu = S.document_des_partis(monde, SAVOIE, "personne-fille-savoie", noms)
    princes = [p for p in lu["partis"] if not p["personne"]["id"].startswith(M.PETIT)]
    petits = lu["partis"][len(princes):]
    assert lu["refus"] is None and princes and petits
    assert all(p["dot"]["donnee_par"] == SAVOIE and p["accepterait"] is (p["total"] >= 0) for p in princes)
    assert all(p["dot"] is None and p["accepterait"] and p["refus"] is None and p["personne"]["maison_nom"] for p in petits)
    parti = next(p for p in princes if p["refus"] is None and p["personne"]["maison"] == FRANCE)
    devis = S.document_du_devis(monde, SAVOIE, "personne-fille-savoie", parti["personne"]["id"],
                                {"florins": parti["dot"]["florins"]}, noms)
    # Le devis pèse exactement la proposition composée.
    assert (devis["total"], devis["raisons"], devis["refus"]) == (parti["total"], parti["raisons"], None)
    assert devis["donnee_par"] == SAVOIE and devis["florins_au_plus"] == 100_000
    assert devis["grain_kg_au_plus"] == 1_000_000
    sans = S.document_du_devis(monde, SAVOIE, "personne-fille-savoie", parti["personne"]["id"], None, noms)
    assert sans["total"] < devis["total"] and "sans_dot" in {r["regle"] for r in sans["raisons"]}
    trop = S.document_du_devis(monde, SAVOIE, "personne-fille-savoie", parti["personne"]["id"], {"florins": 10**9}, noms)
    assert "n'a que" in trop["refus"]
    _jouer(monde, _proposer(parti=parti["personne"]["id"]))
    for maison, recue in ((SAVOIE, False), (FRANCE, True)):
        demande, = S.document_de_la_famille(monde, maison, noms)["demandes"]
        assert (demande["recue"], demande["dot"], demande["jours"]) == (recue, None, 30)
        assert demande["personne"]["id"] == "personne-fille-savoie" and demande["parti"]["id"] == parti["personne"]["id"]


def test_dans_la_cellule_du_siege_la_dot_donne_le_village_le_moins_peuple(monde):
    examen = M.Examen(monde)
    fiche = _fiche(monde, FRANCE)
    cid = fiche.cell_id
    lieux = monde.cells[cid].lieux
    villages = FO.detachables(monde, fiche, cid)
    assert len(villages) > 1 and 0 not in villages and fiche.rang not in villages
    assert list(villages) == sorted(villages, key=lambda r: (lieux[r].population, r))
    receveur = next(m for m in monde.famille.suivies if m != FRANCE and cid in M.terres_a_donner(examen, FRANCE, m))
    _ne(monde, "personne-dotee", 18, maison=FRANCE, sexe=F.FEMME, nom="La Dotée")
    _ne(monde, "personne-gendre", 20, maison=receveur, nom="Gendre")
    noms = noms_depuis_monde(monde)
    attendu = next(l["nom"] for l in noms[cid]["lieux"] if l["rang"] == villages[0])
    devis = S.document_du_devis(monde, FRANCE, "personne-dotee", "personne-gendre", {"cell": cid}, noms)
    assert {"cell_id": cid, "rangs": [villages[0]], "nom": attendu} in devis["terres"] and devis["refus"] is None
    maitres = [l.maitre for l in lieux]
    _jouer(monde, _en_terre(FRANCE, cid))
    demande, = S.document_de_la_famille(monde, receveur, noms)["demandes"]
    assert demande["dot"]["rangs"] == [villages[0]] and demande["dot"]["dit"] == attendu
    decision, = [d for d in document_des_decisions(monde, receveur)["decisions"] if d["cle"].startswith("mariage:")]
    assert any(attendu in case["texte"] for r in decision["rangees"] for case in r["cases"])
    _jouer(monde, _repondre(True, maison=receveur))
    assert [l.maitre for l in lieux] == [receveur if rang == villages[0] else m for rang, m in enumerate(maitres)]


@pytest.mark.parametrize("tresor, donneur_de_terre, attendu", [
    (0.0, 3, "terre"), (0.0, 1_000, "rien"), (100_000.0, 3, "florins"),
])
def test_sans_florins_l_ia_offre_une_terre_a_qui_refuse_sans_dot(monde, monkeypatch, tresor, donneur_de_terre, attendu):
    cid = _fiche(monde, FRANCE).cell_id
    receveur = next(m for m in monde.famille.suivies
                    if m != FRANCE and cid in M.terres_a_donner(M.Examen(monde), FRANCE, m))
    fille = _ne(monde, "personne-dotee", 18, maison=FRANCE, sexe=F.FEMME, nom="La Dotée")
    gendre = _ne(monde, "personne-gendre", 20, maison=receveur, nom="Gendre")
    monde.monnaie.tresors[FRANCE] = tresor
    monkeypatch.setitem(F.regles_de_la_famille()["succession"]["pretendant"], "ia_terres", donneur_de_terre)
    monkeypatch.setattr(M, "partis", lambda *a, **k: [gendre])
    monkeypatch.setattr(M, "verifier_proposition", lambda *a, **k: (None, 0, 0.0))
    # La maison du gendre ne dit oui qu'à une dot, florins ou terre.
    monkeypatch.setattr(M, "peser", lambda _m, _l, d, _e=None: {"accepte": d.dot is not None or d.a == FRANCE,
                                                                "total": 0.0, "raisons": []})
    trouve = IAF._un_parti(M.Examen(monde), FRANCE, fille, None, set())
    if attendu == "rien":
        assert trouve is None
    else:
        assert list(trouve[0]["dot"]) == (["cell"] if attendu == "terre" else ["florins"])


def test_deux_dots_promises_le_meme_jour_ne_sortent_pas_des_memes_pieces(monde, monkeypatch):
    """La France donnerait bien ses deux filles, chacune avec les six dixièmes de son trésor : la seconde attendra."""
    _ne(monde, "personne-autre-fille", 18, maison=FRANCE, sexe=F.FEMME, nom="L'Autre")
    monkeypatch.setattr(M, "peser", lambda *a, **k: {"accepte": True, "total": 0.0, "raisons": []})
    monde.famille.demandes = [
        F.DemandeDeMariage(rang, SAVOIE, FRANCE, epoux, fille, {"florins": 60_000}, monde.ticks_ecoules - 1)
        for rang, (epoux, fille) in enumerate((("personne-fils-savoie", "personne-fille-france"),
                                               ("personne-cadet-savoie", "personne-autre-fille")))]
    reponses = IAF._reponses(M.Examen(monde), None)
    assert [(maison, geste["accepte"]) for maison, geste, _raison in reponses] == [(FRANCE, True), (FRANCE, False)]
    # Un autre geste du jour a déjà pris de quoi payer la première.
    assert [geste["accepte"] for _m, geste, _r in IAF._reponses(M.Examen(monde, None, {FRANCE: 50_000}), None)] == [False, False]
    assert M.Examen(monde, None, {FRANCE: 100_000}).coutume(FRANCE) is None and M.Examen(monde).coutume(FRANCE)


def test_les_terres_du_devis(monde):
    cid, donneur, _receveur = _terre(monde)
    devis = S.document_du_devis(monde, donneur, "personne-dotee", "personne-gendre", {"cell": cid},
                                noms_depuis_monde(monde))
    assert devis["refus"] is None and cid in [t["cell_id"] for t in devis["terres"]] and all(t["nom"] for t in devis["terres"])
    # La maison du gendre reçoit la terre : elle pèse dans son oui.
    assert "dot_recue" in {r["regle"] for r in devis["raisons"]} and "sans_dot" not in {r["regle"] for r in devis["raisons"]}


def test_le_service_sert_le_devis_et_ne_laisse_marier_que_les_siens(monde):
    with _service_local() as (serveur, port):
        serveur.world.__dict__.update(copy.deepcopy(monde.__dict__))

        def poster(intention):
            return requete_service(port, "/intention", "POST", json.dumps(intention).encode())

        for intention in (_proposer(), _repondre(True)):
            statut, refus, _ = poster(intention)
            assert statut >= 400 and "départ non appliqué" in refus["erreur"]
        serveur.world.maison_du_joueur = SAVOIE
        statut, refus, _ = poster(_proposer("personne-fille-france", "personne-fils-savoie", maison=FRANCE))
        assert statut >= 400 and "maison interdite" in refus["erreur"]
        base = f"/famille/devis?maison={SAVOIE}&personne=personne-fille-savoie&parti=personne-fils-france"
        for suite, dot in (("", None), ("&florins=10", {"florins": 10}), ("&grain_kg=2.5", {"grain_kg": 2.5}),
                           ("&cell=3", {"cell": 3})):
            statut, lu, _ = requete_service(port, base + suite)
            assert statut == 200 and lu["dot"] == dot, suite
        for chemin, attendu, mot in ((base + "&florins=x", 400, "florins"), (base + "&grain_kg=inf", 400, "grain_kg"),
                                     (base + "&florins=1&cell=2", 400, "un seul"),
                                     (f"/famille/devis?maison={SAVOIE}&personne=personne-fille-savoie", 400, "parti"),
                                     (base.replace("fils-france", "x"), 404, "personne")):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and mot in refus["erreur"], chemin
        statut, _lu, _ = poster(_proposer())
        assert statut == 200


@pytest.mark.parametrize("champ, abimer", [
    ("mariage.jours_pour_repondre", lambda r: r["mariage"].update(jours_pour_repondre=0)),
    ("mariage.demandes_gardees_jours", lambda r: r["mariage"].update(demandes_gardees_jours=10)),
    ("mariage.dot_annees", lambda r: r["mariage"].update(dot_annees=-1)),
    ("mariage.dot_part_du_tresor", lambda r: r["mariage"].update(dot_part_du_tresor=2)),
    ("mariage.petits_partis", lambda r: r["mariage"].pop("petits_partis")),
    ("mariage.ages_d_un_petit_parti", lambda r: r["mariage"].update(ages_d_un_petit_parti=[25, 15])),
    ("poids_du_mariage.rang", lambda r: r["poids_du_mariage"].update(rang="fort")),
    ("poids_du_mariage.age", lambda r: r["poids_du_mariage"].pop("age")),
    ("poids_du_mariage.dot_au_plus", lambda r: r["poids_du_mariage"].update(dot_au_plus=-1)),
    ("poids_du_mariage.noms.opinion", lambda r: r["poids_du_mariage"]["noms"].update(opinion="")),
])
def test_des_regles_du_mariage_mal_formees_sont_refusees(champ, abimer):
    regles = F.charger_regles()
    abimer(regles)
    with pytest.raises(F.FamilleInvalide, match=champ):
        F.lire_regles(regles)


# ---------- Vingt ans ----------

def test_vingt_ans_de_mariages_tiennent_les_maisons(depart):
    """Les familles seules, sans le monde : les mariages de l'IA et les naissances remplacent les morts."""
    monde = copy.deepcopy(depart)
    suivies = monde.famille.suivies
    # Sans tick, aucun mois ne se clôt : chaque maison garde pour recettes celles que le premier jour prévoit.
    for maison in suivies:
        monde.monnaie.comptes[maison] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: MO.recettes_prevues(monde, maison)}}
    vivants = lambda: sum(len(monde.famille.membres.get(m, ())) for m in suivies)
    au_depart = vivants()
    for tick in range(1, 20 * c.CALENDAR_DAYS_PER_YEAR + 1):
        monde.ticks_ecoules = tick
        V.avancer(monde)
        MO.avancer(monde)
        for geste in IAF.decider(monde, [], None, tick >= c.FENETRE_FLUX_TICKS):
            I.recevoir_intention(monde, geste["intention"])
        engine._appliquer_intentions(monde)
    faits = collections.Counter(f["sorte"] for f in monde.famille.chronique)
    mariages = {tuple(f["couple"]) for f in monde.famille.chronique if f["sorte"] == M.MARIAGE}
    petits = {couple for couple in mariages if any(i.endswith(("-h", "-f")) and "-a" in i for i in couple)}
    successions = [f for f in monde.famille.chronique if f["sorte"] == V.SUCCESSION]
    seules = sum(len(monde.famille.membres.get(m, ())) == 1 for m in suivies)
    print(f"mariages={len(mariages)} dont petits={len(petits)} naissances={faits[V.NAISSANCE]} morts={faits[V.MORT]} "
          f"successions={len(successions)} dont lointaines={sum(f['titre'] == V.LOINTAIN for f in successions)} "
          f"vivants={au_depart}->{vivants()} maisons réduites à une personne={seules} "
          f"demandes={monde.famille.demandes_deposees}")
    assert mariages and petits and faits[V.NAISSANCE] > faits[V.MORT]
    assert 0.8 * au_depart <= vivants() <= 1.6 * au_depart
    assert all(monde.famille.personnes[i].mort is None for ids in monde.famille.membres.values() for i in ids)
