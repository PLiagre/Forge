"""Le conseil d'une maison (`sim/conseil.py`, `gestes_de_la_famille.py`, `famille_ia.py`, `jauges.py`).

- Chaque mois, une réserve reçoit la compétence de qui gouverne, plus une part de celle de son conseiller.
- Donner une charge est une intention, du joueur comme de l'IA ; chaque refus dit sa raison, et une charge donnée se
  garde un an.
- Qui ne peut plus siéger ne rapporte plus rien et quitte sa place.
"""
import copy
import json
from dataclasses import replace

import pytest

import sim.constants as c
from sim import conseil as CS, engine, famille as F, famille_ia as IAF, famille_servie as S, ia as IA, intentions as I
from sim import gestes_de_la_famille as G, jauges as J, mariage as M
from sim.flux import JourDeFlux
from sim.gestes_de_la_cour import CHAMPS as GESTES_DE_LA_COUR
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_famille_vie import AMEDEE, FRANCE, MARIE, SANS_CHEF, SAVOIE, _changer, _mois, _ne, _personne
from sim.tests.test_monde import requete_service
from sim.world import World

TRESORIER, CHANCELIER, MARECHAL = "tresorier", "chancelier", "marechal"
GESTION, DIPLOMATE, GUERRIER, ENFANT = "personne-gestion", "personne-diplomate", "personne-guerrier", "personne-enfant"
GARDE = F.regles_de_la_famille()["regles_du_conseil"]["jours_avant_de_reprendre"]  # un an de jeu
NOMMER = G.NOMMER_AU_CONSEIL


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return J.charger_regles()


@pytest.fixture
def monde(depart):
    """La Savoie avec un chef moyen en tout, trois parents qui excellent chacun dans un domaine, et un enfant."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = c.FENETRE_FLUX_TICKS
    _changer(monde, AMEDEE, talents=(5.0, 5.0, 5.0))
    _ne(monde, GESTION, 40, talents=(9.0, 2.0, 1.0), sexe=F.FEMME, nom="Alix la Comptable")
    _ne(monde, DIPLOMATE, 35, talents=(2.0, 8.0, 1.0), sexe=F.FEMME, nom="Béatrice l'Envoyée")
    _ne(monde, GUERRIER, 30, talents=(1.0, 1.0, 7.0), nom="Guy le Preux")
    _ne(monde, ENFANT, 8, pere=AMEDEE, nom="Louis de Savoie")
    # Les chefs des vassaux, candidats eux aussi, restent sous les trois.
    for fiche in monde.maisons:
        chef = F.chef_de(monde, fiche.id) if fiche.suzerain == SAVOIE else None
        if chef is not None:
            _changer(monde, chef.id, talents=(3.0, 3.0, 3.0))
    return monde


def _nommer(personne, place=TRESORIER, maison=SAVOIE):
    return {"type": NOMMER, "maison": maison, "place": place, "personne": personne}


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


def _sieges(monde, maison=SAVOIE) -> dict:
    return {place: tenue["personne"] for place, tenue in monde.famille.conseils.get(maison, {}).items()}


def _au_complet(monde):
    _jouer(monde, _nommer(GESTION), _nommer(DIPLOMATE, CHANCELIER), _nommer(GUERRIER, MARECHAL))


def _vassal(monde, maison=SAVOIE):
    """Le chef majeur d'un vassal direct de la maison."""
    for fiche in sorted(monde.maisons, key=lambda m: m.id):
        chef = F.chef_de(monde, fiche.id)
        if fiche.suzerain == maison and chef is not None and F.age(chef, monde.ticks_ecoules) >= 16:
            return fiche, chef
    raise AssertionError("aucun vassal au chef majeur")


def _affranchir(monde, fiche):
    monde.maisons = [replace(m, suzerain=None) if m.id == fiche.id else m for m in monde.maisons]


def _points(monde, regles) -> dict:
    lu = J.document_des_jauges(monde, SAVOIE, regles)["points"]
    return {nom: (p["par_mois"], p["du_conseil"]) for nom, p in lu.items()}


# ---------- Les points du mois ----------

def test_le_conseil_ajoute_sa_part_aux_points_du_mois(monde, regles):
    seul = {"plume": (2.5, 0.0), "sceau": (2.5, 0.0), "epee": (2.5, 0.0)}
    assert _points(monde, regles) == seul
    J.mettre_a_jour(monde, regles)
    assert {nom: J.etat(monde, SAVOIE, regles)[nom] for nom in seul} == {"plume": 2.5, "sceau": 2.5, "epee": 2.5}
    _au_complet(monde)
    # 5 × 0,5 pour le chef, et 0,4 × (9, 8 ou 7) × 0,5 pour le conseiller du domaine.
    conseil = {"plume": (4.3, 1.8), "sceau": (4.1, 1.6), "epee": (3.9, 1.4)}
    assert _points(monde, regles) == conseil
    raisons = {}
    J.mettre_a_jour(monde, regles, raisons)
    assert {nom: J.etat(monde, SAVOIE, regles)[nom] for nom in conseil} == {"plume": 6.8, "sceau": 6.6, "epee": 6.4}
    assert raisons[SAVOIE]["du_conseil"] == {"plume": 1.8, "sceau": 1.6, "epee": 1.4}
    # Les mois s'ajoutent sans bruit de flottant : ce qui se lit paie ce qu'il dit.
    for _mois_de_plus in range(10):
        J.mettre_a_jour(monde, regles)
    assert J.etat(monde, SAVOIE, regles)["plume"] == 49.8
    lu = S.document_de_la_famille(monde, SAVOIE)["conseil"]
    assert [(p["place"], p["personne"], p["par_mois"], p["depuis"]) for p in lu] == [
        (TRESORIER, GESTION, 1.8, F.date_de(c.FENETRE_FLUX_TICKS)),
        (CHANCELIER, DIPLOMATE, 1.6, F.date_de(c.FENETRE_FLUX_TICKS)),
        (MARECHAL, GUERRIER, 1.4, F.date_de(c.FENETRE_FLUX_TICKS))]
    # Le plafond borne la réserve, pas ce que le mois dit rapporter.
    monde.jauges[SAVOIE] = J.etat(monde, SAVOIE, regles) | {"plume": regles.points["plume"]["plafond"] - 1}
    J.mettre_a_jour(monde, regles)
    assert J.etat(monde, SAVOIE, regles)["plume"] == regles.points["plume"]["plafond"]
    assert _points(monde, regles) == conseil
    # Contre-épreuve : les conseillers morts, le chef reste seul.
    for identifiant in (GESTION, DIPLOMATE, GUERRIER):
        _changer(monde, identifiant, mort=monde.ticks_ecoules)
    assert _points(monde, regles) == seul


def test_sans_chef_connu_aucun_point(monde, regles):
    lu = J.document_des_jauges(monde, SANS_CHEF, regles)
    assert all(p["par_mois"] is None and p["du_conseil"] is None for p in lu["points"].values())
    assert J.gains_du_mois(monde, SANS_CHEF, regles) == (None, {})


# ---------- Le geste et ses refus ----------

@pytest.mark.parametrize("maison, place, personne, raison", [
    ("x", TRESORIER, GESTION, "maison inconnue"),
    (7, TRESORIER, GESTION, "maison inconnue ou mal formée : 7"),
    (SANS_CHEF, TRESORIER, GESTION, "maison sans chef"),
    (SAVOIE, "bouffon", GESTION, "place au conseil inconnue : 'bouffon' (tresorier, chancelier, marechal)"),
    (SAVOIE, [TRESORIER], GESTION, "place au conseil inconnue"),
    (SAVOIE, TRESORIER, "personne-inconnue", "personne inconnue"),
    (SAVOIE, TRESORIER, 7, "personne inconnue : 7"),
    (SAVOIE, TRESORIER, "personne-amedee-vii", "plus de ce monde"),
    (SAVOIE, TRESORIER, ENFANT, "n'a pas sa majorité"),
    (SAVOIE, TRESORIER, MARIE, "n'a pas sa majorité"),
    (SAVOIE, TRESORIER, AMEDEE, "est le chef de la maison"),
    (SAVOIE, TRESORIER, "personne-isabeau", "n'est pas à portée"),
    (SAVOIE, TRESORIER, None, "la charge de trésorier est déjà vide"),
])
def test_chaque_refus_dit_sa_raison(monde, maison, place, personne, raison):
    assert raison in _refus(monde, _nommer(personne, place, maison))
    assert monde.intentions_en_attente == [] and monde.famille.conseils == {}


def test_une_personne_ne_tient_qu_une_charge(monde):
    _fiche_vassal, chef = _vassal(monde)
    I.recevoir_intention(monde, _nommer(chef.id))
    # En attente comme en place, elle siège : ni une autre charge, ni le conseil d'un autre.
    for intention in (_nommer(chef.id, CHANCELIER), _nommer(chef.id), _nommer(chef.id, TRESORIER, FRANCE)):
        assert "siège déjà" in _refus(monde, intention)
    engine._appliquer_intentions(monde)
    for intention in (_nommer(chef.id, CHANCELIER), _nommer(chef.id, TRESORIER, FRANCE)):
        assert "siège déjà" in _refus(monde, intention)
    assert _sieges(monde) == {TRESORIER: chef.id}


def test_un_regent_ne_siege_pas(monde):
    _ne(monde, "personne-mineur", 9, nom="Le Mineur")
    monde.chefs = {**monde.chefs, SAVOIE: {"personnage": "personne-mineur", "lacune": None}}
    regent = F.gouvernant(monde, SAVOIE).id
    assert "tient la régence" in _refus(monde, _nommer(regent))
    autre = next(i for i in (GESTION, DIPLOMATE, GUERRIER) if i != regent)
    assert CS.refus(monde, SAVOIE, TRESORIER, autre) is None


def test_redonnee_avant_le_tick_la_charge_remplace_le_geste_qui_attend(monde):
    I.recevoir_intention(monde, _nommer(GESTION))
    I.recevoir_intention(monde, _nommer(DIPLOMATE))
    assert monde.intentions_en_attente == [G.NommerAuConseil(SAVOIE, TRESORIER, DIPLOMATE)]
    I.recevoir_intention(monde, _nommer(None))
    assert monde.intentions_en_attente == [G.NommerAuConseil(SAVOIE, TRESORIER, None)]
    engine._appliquer_intentions(monde)
    assert _sieges(monde) == {}


def test_une_charge_donnee_se_garde_un_an(monde):
    _jouer(monde, _nommer(GESTION))
    donnee = monde.ticks_ecoules
    monde.ticks_ecoules = donnee + GARDE - 1
    for intention in (_nommer(None), _nommer(DIPLOMATE)):
        assert _refus(monde, intention) == "la charge de trésorier ne se reprend ni ne se redonne que dans 1 jour"
    monde.ticks_ecoules = donnee + 1
    assert f"dans {GARDE - 1} jours" in _refus(monde, _nommer(DIPLOMATE))
    assert S.document_de_la_famille(monde, SAVOIE)["conseil"][0]["reprise_dans_jours"] == GARDE - 1
    monde.ticks_ecoules = donnee + GARDE
    # Un seul geste change de titulaire, et le nouveau se garde à son tour.
    _jouer(monde, _nommer(DIPLOMATE))
    assert monde.famille.conseils[SAVOIE][TRESORIER] == {"personne": DIPLOMATE, "depuis": donnee + GARDE}
    assert f"dans {GARDE} jours" in _refus(monde, _nommer(None))
    monde.ticks_ecoules += GARDE
    _jouer(monde, _nommer(None))
    assert _sieges(monde) == {}


def test_une_charge_changee_libere_qui_la_tenait_pour_une_autre(monde):
    _jouer(monde, _nommer(GESTION))
    monde.ticks_ecoules += GARDE
    I.recevoir_intention(monde, _nommer(DIPLOMATE, CHANCELIER))
    I.recevoir_intention(monde, _nommer(GUERRIER))
    I.recevoir_intention(monde, _nommer(GESTION, CHANCELIER))
    engine._appliquer_intentions(monde)
    assert _sieges(monde) == {TRESORIER: GUERRIER, CHANCELIER: GESTION}


def test_un_geste_perime_ne_s_applique_pas(monde):
    I.recevoir_intention(monde, _nommer(GESTION))
    _changer(monde, GESTION, mort=monde.ticks_ecoules)
    engine._appliquer_intentions(monde)
    assert _sieges(monde) == {}


# ---------- Les départs ----------

def test_qui_meurt_ou_se_marie_ailleurs_quitte_sa_place(monde):
    from sim import famille_vie as V

    _au_complet(monde)
    V.mourir(monde, GESTION, "fievre")
    M._partir(monde, _personne(monde, DIPLOMATE))
    assert _sieges(monde) == {MARECHAL: GUERRIER}


def test_qui_devient_chef_quitte_sa_place(monde):
    from sim import famille_vie as V

    _au_complet(monde)
    _changer(monde, GUERRIER, pere=_personne(monde, AMEDEE).pere)
    del monde.famille.personnes[ENFANT]
    monde.famille.membres[SAVOIE] = tuple(i for i in monde.famille.membres[SAVOIE] if i != ENFANT)
    V.mourir(monde, AMEDEE, "fievre")
    assert F.chef_de(monde, SAVOIE).id == GUERRIER
    assert _sieges(monde) == {TRESORIER: GESTION, CHANCELIER: DIPLOMATE}


def test_la_regente_d_un_chef_mineur_quitte_sa_place(monde):
    from sim import famille_vie as V

    _au_complet(monde)
    _changer(monde, ENFANT, mere=GESTION)
    V.mourir(monde, AMEDEE, "fievre")
    assert (F.chef_de(monde, SAVOIE).id, F.gouvernant(monde, SAVOIE).id) == (ENFANT, GESTION)
    assert _sieges(monde) == {CHANCELIER: DIPLOMATE, MARECHAL: GUERRIER}


def test_un_vassal_qui_s_en_va_ne_rapporte_plus_et_perd_sa_place_au_mois(monde, regles):
    fiche, chef = _vassal(monde)
    _jouer(monde, _nommer(chef.id))
    assert J.document_des_jauges(monde, SAVOIE, regles)["points"]["plume"]["du_conseil"] > 0
    _affranchir(monde, fiche)
    assert J.document_des_jauges(monde, SAVOIE, regles)["points"]["plume"]["du_conseil"] == 0
    assert S.document_de_la_famille(monde, SAVOIE)["conseil"][0]["personne"] is None
    assert _sieges(monde) == {TRESORIER: chef.id}
    _mois(monde, SAVOIE)
    assert _sieges(monde) == {}


# ---------- Ce qui se sert ----------

def test_la_famille_sert_les_candidats_que_le_geste_accepte(monde, regles):
    _fiche_vassal, chef = _vassal(monde)
    lu = S.document_de_la_famille(monde, SAVOIE)
    au_plus = F.regles_de_la_famille()["regles_du_conseil"]["candidats_au_plus"]
    for place, domaine in zip(lu["conseil"], regles.domaines):
        candidats = place["candidats"]
        assert candidats and len(candidats) <= au_plus and (place["personne"], place["depuis"], place["par_mois"]) == (None, None, 0)
        vaut = [k["personne"]["competences"][domaine] for k in candidats]
        assert vaut == sorted(vaut, reverse=True)
        assert [k["par_mois"] for k in candidats] == [round(0.2 * v, 6) for v in vaut]
        for candidat in candidats:
            assert candidat["refus"] is None
            assert G.verifier(monde, _nommer(candidat["personne"]["id"], place["place"]))[0] is None
    assert lu["conseil"][0]["candidats"][0]["personne"]["id"] == GESTION
    _jouer(monde, _nommer(chef.id))
    lu = S.document_de_la_famille(monde, SAVOIE)
    assert lu["conseil"][0]["candidats"] == [] and chef.id not in [k["personne"]["id"] for k in lu["conseil"][1]["candidats"]]
    # Le chef d'un vassal qui siège se lit avec les siens.
    assert chef.id in [p["id"] for p in lu["personnes"]]
    vide = S.document_de_la_famille(monde, SANS_CHEF)["conseil"]
    assert [(p["par_mois"], p["reprise_dans_jours"], p["candidats"]) for p in vide] == [(0, 0, [])] * 3


def test_lire_le_conseil_ne_change_rien(monde, regles):
    _au_complet(monde)
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    S.document_de_la_famille(monde, SAVOIE)
    J.document_des_jauges(monde, SAVOIE, regles)
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant


# ---------- L'IA ----------

def _gestes_de(monde, maison=SAVOIE, joueur=None):
    jour = next(t for t in range(c.FENETRE_FLUX_TICKS, 2 * c.FENETRE_FLUX_TICKS) if IA._jour_de_la_part(maison, t))
    monde.ticks_ecoules += (jour - monde.ticks_ecoules) % c.FENETRE_FLUX_TICKS
    # Ses gestes envers sa cour viennent en plus (`test_cour.py`).
    return [g for g in IAF.decider(monde, [], joueur, True)
            if g["intention"]["maison"] == maison and g["intention"]["type"] not in GESTES_DE_LA_COUR]


def test_l_ia_donne_la_charge_vide_avant_de_marier_par_le_meme_chemin(monde):
    geste, = _gestes_de(monde)
    assert geste["intention"] == _nommer(GESTION)
    assert geste["raison"] == {"regle": IAF.REGLE_DE_LA_CHARGE_VIDE, "competence": 9, "avant": None}
    assert not [g for g in _gestes_de(monde, joueur=SAVOIE)]
    for tick in range(monde.ticks_ecoules - c.FENETRE_FLUX_TICKS, monde.ticks_ecoules):
        monde.flux.jours[tick] = JourDeFlux(tick)
    releve = []
    IA.jouer_ia(monde, releve)
    du_releve, = [e for e in releve if e["intention"]["type"] == NOMMER and e["intention"]["maison"] == SAVOIE]
    assert "refus" not in du_releve and G.NommerAuConseil(SAVOIE, TRESORIER, GESTION) in monde.intentions_en_attente
    assert IA.maisons_actives_30j(monde.ticks_ecoules + 1, [du_releve]) == 0
    engine._appliquer_intentions(monde)
    suivant, = _gestes_de(monde)
    assert suivant["intention"] == _nommer(DIPLOMATE, CHANCELIER)
    # Contre-épreuve : le conseil au complet, elle marie.
    _jouer(monde, _nommer(DIPLOMATE, CHANCELIER), _nommer(GUERRIER, MARECHAL))
    assert [g["intention"]["type"] for g in _gestes_de(monde)] != [NOMMER]


def test_l_ia_ne_donne_pas_une_charge_a_qui_ne_vaut_rien(monde):
    for personne in CS.libres(monde, SAVOIE):
        _changer(monde, personne.id, talents=(0.0, 0.0, 0.0))
    assert CS.libres(monde, SAVOIE)
    assert not [g for g in _gestes_de(monde) if g["intention"]["type"] == NOMMER]
    _changer(monde, GUERRIER, talents=(0.0, 0.0, 1.0))
    assert [g["intention"] for g in _gestes_de(monde)] == [_nommer(GUERRIER, MARECHAL)]


def test_l_ia_remplace_un_conseiller_pour_un_bien_meilleur(monde):
    for personne in CS.libres(monde, SAVOIE):
        _changer(monde, personne.id, talents=(0.0, 0.0, 0.0))
    for identifiant, talents in ((GESTION, (4.0, 0.0, 0.0)), (DIPLOMATE, (0.0, 4.0, 0.0)), (GUERRIER, (0.0, 0.0, 4.0))):
        _changer(monde, identifiant, talents=talents)
    _au_complet(monde)
    # Rien à marier ni à confier ne doit passer devant : la maison n'a plus que son chef marié et des sans-parents.
    del monde.famille.personnes[ENFANT]
    monde.famille.membres[SAVOIE] = (AMEDEE, DIPLOMATE, GESTION, GUERRIER)
    _ne(monde, "personne-mieux", 30, talents=(7.0, 0.0, 0.0), sexe=F.FEMME, nom="La Meilleure")
    heritiers = F.regles_de_la_famille()["mariage"]
    heritiers["heritiers_a_marier"], avant = 0, heritiers["heritiers_a_marier"]
    try:
        _changer(monde, GUERRIER, conjoints=(DIPLOMATE,))
        nominations = lambda: [g for g in _gestes_de(monde) if g["intention"]["type"] == NOMMER]
        assert nominations() == []
        monde.ticks_ecoules += GARDE
        geste, = nominations()
        assert geste["intention"] == _nommer("personne-mieux")
        assert geste["raison"] == {"regle": IAF.REGLE_DU_MEILLEUR_CONSEILLER, "competence": 7, "avant": 4}
        _changer(monde, "personne-mieux", talents=(6.0, 0.0, 0.0))
        assert nominations() == []
    finally:
        heritiers["heritiers_a_marier"] = avant


# ---------- Le service ----------

def test_le_service_ne_laisse_nommer_qu_au_conseil_du_joueur(monde):
    with _service_local() as (serveur, port):
        serveur.world.__dict__.update(copy.deepcopy(monde.__dict__))

        def nommer(maison=SAVOIE):
            return requete_service(port, "/intention", "POST", json.dumps(_nommer(GESTION, maison=maison)).encode())

        statut, refus, _ = nommer()
        assert statut >= 400 and "départ non appliqué" in refus["erreur"]
        serveur.world.maison_du_joueur = SAVOIE
        statut, refus, _ = nommer(FRANCE)
        assert statut >= 400 and "maison interdite" in refus["erreur"]
        statut, _lu, _ = nommer()
        assert statut < 300
        assert G.NommerAuConseil(SAVOIE, TRESORIER, GESTION) in serveur.world.intentions_en_attente


@pytest.mark.parametrize("champ", ["part", "jours_avant_de_reprendre", "candidats_au_plus", "ia_au_moins",
                                   "ia_ecart_pour_remplacer"])
def test_des_regles_du_conseil_mal_formees_sont_refusees(champ):
    regles = F.charger_regles()
    F.lire_regles(regles)
    regles["regles_du_conseil"][champ] = -1
    with pytest.raises(F.FamilleInvalide, match=champ):
        F.lire_regles(regles)
