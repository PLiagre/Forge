"""Les pages de la maison qui gouverne (`sim/maison_servie.py`) : son conseil, sa famille, chacun des siens.

- Le conseil : ce que chacun rapporterait et demande est ce que le mois donnera et paiera ; un clic nomme, un autre reprend.
- La famille : qui gouverne, qui suivra, ce que donnerait la mort du chef, la loi qui en décide et qu'un clic change.
- Une personne : ce qu'elle est ; un des siens se confie à un maître et se marie, et un parti qui dirait non le dit d'avance.

La forme d'une page, ses mots et le dépôt de chaque geste sont à `test_pages.py`.
"""
import copy
import json
from dataclasses import replace

import pytest

from sim import (conseil as CS, constants as C, diplomatie as D, engine, famille as F, famille_ia as IAF, famille_vie as V, gages as GA, gestes_de_la_famille as G,
                 heritage as H, intentions as I, jauges as J, maison_servie as MS, mariage as M, monnaie as MO, pages as PG, succession as SU)
from sim.famille_servie import _pesee as peser_un_parti
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_conseil import CHANCELIER, MARECHAL, TRESORIER, _sieges
from sim.tests.test_famille_vie import _changer, _ne
from sim.tests.test_mariage import AMEDEE, BONNE, MARIE, SAVOIE, _preparer
from sim.tests.test_rencontres import _lever
from sim.tests.test_succession import _conquerir, _partage, _poser
from sim.tests.test_vassalite import FRANCE, GRUYERE, MILAN
from sim.world import World

CHARGES = (TRESORIER, CHANCELIER, MARECHAL)
FILLE, FILS = "personne-fille-savoie", "personne-fils-savoie"
I_OPINION, I_FLORINS = MS.I_OPINION, MS.I_FLORINS


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


@pytest.fixture
def monde(depart):
    """La Savoie riche, avec une fille et deux fils à marier, comme la France."""
    return _preparer(depart)


@pytest.fixture
def page(monde, lus):
    """`page("conseil")`, `page("personne", BONNE)` : ce que le service rendrait maintenant."""
    return lambda nom, sujet=None, maison=SAVOIE: json.loads(json.dumps(PG.document_de_la_page(monde, maison, nom, sujet, **lus)))


def _section(page, titre):
    return next(s for s in page["sections"] if s["titre"] == titre)


def _rangees(page, titre) -> dict:
    return {r["cle"]: r for r in _section(page, titre)["rangees"]}


def _cases(rangee) -> dict:
    """icône → texte : ce qu'une rangée mesure."""
    return {case["icone"]: case["texte"] for case in rangee["cases"]}


def _cliquer(monde, geste) -> None:
    """Dépose ce que le clic ferait partir, puis passe la nuit."""
    assert geste["refus"] is None, geste["refus"]
    I.recevoir_intention(monde, json.loads(geste["intention"]))


def _le_lendemain(monde) -> None:
    engine._appliquer_intentions(monde)


def _charge(place) -> tuple:
    fiche = F.regles_de_la_famille()["conseil"][place]
    return fiche["nom"], f"BarreDuPays/{fiche['reserve']}"


# --- Le conseil -------------------------------------------------------------------------------

def test_le_conseil_dit_ce_que_chacun_rapporterait_et_demande(monde, page):
    jauges, recettes, lue = V.regles_des_jauges(), GA.recettes_du_mois(monde, SAVOIE), page("conseil")
    assert [s["titre"] for s in lue["sections"]] == [_charge(place)[0] for place in CHARGES]
    compares = 0
    for place in CHARGES:
        nom, icone = _charge(place)
        candidats = CS.candidats(monde, SAVOIE, place, jauges)
        rangees = _section(lue, nom)["rangees"]
        assert [r["cle"] for r in rangees] == [f"{place}:{p.id}" for p in candidats] and len(rangees) > 3
        for individu, r in zip(candidats, rangees):
            cases = _cases(r)
            assert cases[icone] == PG.dire_signe(CS.rapporte(monde, individu, place, jauges), 1)
            assert cases[I_FLORINS] == PG.dire_signe(-GA.gages(monde, individu, place, recettes))
            pensee = sum(GA.loyaute_d_un_conseiller(individu).values())
            assert cases.get(I_OPINION) == (PG.dire_signe(pensee) if pensee else None)
            assert json.loads(r["agir"]["intention"]) == {"type": G.NOMMER_AU_CONSEIL, "maison": SAVOIE, "place": place, "personne": individu.id}
            assert r["agir"]["engage"] and not r["choisie"]
            compares += 1
    assert compares > 12


def test_un_clic_nomme_et_l_an_passe_un_autre_reprend(monde, page):
    nom, _icone = _charge(TRESORIER)
    premier = _section(page("conseil"), nom)["rangees"][0]
    choisi = premier["cle"].partition(":")[2]
    _cliquer(monde, premier["agir"])
    # Le jour même : il attend sa charge, et ne se propose plus pour une autre.
    lue = page("conseil")
    assert [(r["cle"], r["choisie"], r["agir"]) for r in _section(lue, nom)["rangees"] if r["choisie"]] == [(f"{TRESORIER}:{choisi}", True, None)]
    assert "demain" in [case["texte"] for case in _rangees(lue, nom)[f"{TRESORIER}:{choisi}"]["cases"]]
    assert all(choisi not in r["cle"] for s in lue["sections"] if s["titre"] != nom for r in s["rangees"])
    _le_lendemain(monde)
    assert _sieges(monde) == {TRESORIER: choisi}

    def tenant() -> dict:
        rangee, = _section(page("conseil"), nom)["rangees"][:1]
        assert rangee["cle"] == f"{TRESORIER}:{choisi}" and rangee["choisie"] and rangee["vers"]["sujet"] == choisi
        return rangee["gestes"][0]

    # Une charge donnée se garde un an ; la page n'offre personne d'autre avant.
    assert len(_section(page("conseil"), nom)["rangees"]) == 1 and tenant()["refus"].endswith("jours")
    monde.ticks_ecoules += C.CALENDAR_DAYS_PER_YEAR
    assert len(_section(page("conseil"), nom)["rangees"]) > 1
    _cliquer(monde, tenant())
    _le_lendemain(monde)
    assert _sieges(monde) == {} and not any(r["choisie"] for r in _section(page("conseil"), nom)["rangees"])


def test_ce_que_le_pays_pense_d_un_conseiller_se_lit_a_son_nom(monde, page):
    """La somme des ordres sur sa ligne, chacun au survol, et le gré du vassal qu'on honore."""
    chef = F.chef_de(monde, GRUYERE)
    _changer(monde, chef.id, traits=("cassant", "lettre"))
    attendus = GA.loyaute_d_un_conseiller(monde.famille.personnes[chef.id])
    assert len(attendus) == 3 and len(set(attendus.values())) == 2
    rangee = _rangees(page("conseil"), _charge(TRESORIER)[0])[f"{TRESORIER}:{chef.id}"]
    assert _cases(rangee)[I_OPINION] == PG.dire_signe(sum(attendus.values())) == "−5"
    dits = {l["libelle"]: l["valeur"] for l in rangee["bulle"]["lignes"]}
    assert [dits[ordre] for ordre in ("Noblesse", "Villes", "Clergé")] == ["−5", "−5", "+5"]
    assert [valeur for libelle, valeur in dits.items() if libelle.startswith("L'humeur") and "Gruyère" in libelle] == [
        PG.dire_signe(GA.charger_regles().vassal.humeur)]
    # Un des siens n'a pas de maison à honorer.
    parent = f"{TRESORIER}:{FILS}"
    assert not any(l["libelle"].startswith("L'humeur") for l in _rangees(page("conseil"), _charge(TRESORIER)[0])[parent]["bulle"]["lignes"])


def test_sans_pieces_chaque_nom_est_eteint_et_dit_pourquoi(monde, page):
    monde.monnaie.tresors[SAVOIE] = 0.0
    refus = [r["agir"]["refus"] for s in page("conseil")["sections"] for r in s["rangees"] if _cases(r)[I_FLORINS] != "0"]
    assert len(refus) > 12 and all(r is not None and r.startswith("le trésor ne suffit pas") for r in refus)


def test_une_maison_sans_chef_n_a_ni_conseil_ni_famille(monde, page):
    sans = next(m.id for m in monde.maisons if F.chef_de(monde, m.id) is None)
    for nom in ("conseil", "famille"):
        section, = page(nom, maison=sans)["sections"]
        assert section["vide"] == "Personne ne gouverne cette maison." and not section["rangees"]


# --- La famille -------------------------------------------------------------------------------

def test_la_famille_dit_qui_gouverne_et_qui_suivra(monde, page):
    lue = page("famille")
    chef, = _section(lue, "Qui gouverne")["rangees"]
    assert chef["cle"] == AMEDEE and chef["vers"] == {"ou": "page", "quoi": "personne", "sujet": AMEDEE}
    suite = _section(lue, "Qui lui succéderait")
    assert [r["cle"] for r in suite["rangees"]] == [i for i, _titre in SU.ordre(monde, SAVOIE)] and len(suite["rangees"]) >= 2
    assert suite["droite"] == F.regles_de_la_famille()["lois"][SU.loi(monde, SAVOIE)]["nom"]
    autres = _rangees(lue, "Les autres")
    assert {FILLE, MARIE, BONNE} <= set(autres) and "épouse d'Amédée" in [case["texte"] for case in autres[MARIE]["cases"]]
    # Personne n'y paraît deux fois, et tous les siens y sont.
    cles = [r["cle"] for titre in ("Qui gouverne", "Qui lui succéderait", "Les autres") for r in _section(lue, titre)["rangees"]]
    assert sorted(cles) == sorted(p.id for p in F.vivants(monde, SAVOIE))


def test_un_chef_trop_jeune_a_son_regent(monde, page):
    _changer(monde, AMEDEE, naissance=monde.ticks_ecoules - 10 * C.CALENDAR_DAYS_PER_YEAR)
    regent = F.gouvernant(monde, SAVOIE)
    assert regent.id != AMEDEE, "échantillon : quelqu'un gouverne pour lui"
    en_haut = _section(page("famille"), "Qui gouverne")["rangees"]
    charges = F.regles_de_la_famille()["charges"]
    assert [(r["cle"], r["cases"][0]["texte"]) for r in en_haut] == [
        (AMEDEE, charges["chef"][F.HOMME]), (regent.id, charges["regent"][regent.sexe])]


def test_ce_que_donnerait_la_mort_du_chef_est_ce_que_prevoit_la_succession(monde, page):
    """Trois fils, une terre conquise et un frère ambitieux : l'héritier, le Droit, chaque terre perdue et qui contesterait."""
    chef, fils, _prises = _partage(monde, fils=3, terres=1)
    _changer(monde, fils[1], traits=("ambitieux",))
    _poser(monde, SAVOIE, droit=80.0)
    prevu = H.prevoir(monde, SAVOIE)
    assert len(prevu["terres"]) >= 2 and prevu["contestation"] is not None, "échantillon vide"
    lues = _rangees(page("famille"), f"Si {chef.prenom} mourait aujourd'hui")
    personnes = monde.famille.personnes
    assert lues["heritier"]["nom"] == personnes[prevu["heritier"]].nom == personnes[fils[0]].nom
    assert lues["droit"]["cases"][0]["texte"] == f"80 → {round(prevu['droit'])}" and lues["droit"]["cases"][0]["ton"] == PG.MAUVAIS
    terres = [r for cle, r in lues.items() if cle.startswith("terre:")]
    assert [r["cases"][0]["texte"] for r in terres] == [f"à {personnes[qui].prenom}" for qui, _ou, _terre, _pourquoi in prevu["terres"]]
    qui, chance = prevu["contestation"]
    assert lues["contestation"]["nom"] == personnes[qui].nom and lues["contestation"]["cases"][0]["texte"] == f"{round(chance * 100)} % de le contester"
    # Contre-épreuve : l'ainesse des mâles ne partage rien.
    monde.famille.lois[SAVOIE] = {"loi": "males", "chef": "", "depuis": 0}
    assert not [cle for cle in _rangees(page("famille"), f"Si {chef.prenom} mourait aujourd'hui") if cle.startswith("terre:")]


def test_la_loi_de_succession_se_change_d_un_clic(monde, page):
    monde.ticks_ecoules = C.CALENDAR_DAYS_PER_YEAR
    _poser(monde, SAVOIE, plume=H.plume_de_la_loi() - 1.0, droit=50.0)
    lues = _rangees(page("famille"), "Loi de succession")
    assert [cle for cle, r in lues.items() if r["choisie"]] == ["loi:males"] and lues["loi:males"]["agir"] is None
    assert lues["loi:partage"]["agir"]["refus"].startswith("pas assez de points de Plume")
    _poser(monde, SAVOIE, plume=float(H.plume_de_la_loi()), droit=50.0)
    _cliquer(monde, _rangees(page("famille"), "Loi de succession")["loi:partage"]["agir"])
    _le_lendemain(monde)
    lue = page("famille")
    assert _section(lue, "Qui lui succéderait")["droite"] == F.regles_de_la_famille()["lois"]["partage"]["nom"]
    lues = _rangees(lue, "Loi de succession")
    assert [cle for cle, r in lues.items() if r["choisie"]] == ["loi:partage"]
    assert "sous ce règne" in lues["loi:males"]["agir"]["refus"]


# --- Une personne -----------------------------------------------------------------------------

def test_quelqu_un_d_ailleurs_se_regarde_sans_se_commander(monde, page):
    etranger = F.chef_de(monde, MILAN)
    lue = page("personne", etranger.id)
    assert (lue["titre"], [s["titre"] for s in lue["sections"]]) == (etranger.nom, [None, "Compétences"])
    son_pays = _rangees(lue, None)["maison"]
    assert son_pays["vers"] == {"ou": "page", "quoi": "pays", "sujet": MILAN}
    vaut = {r["cle"]: r["cases"][0]["texte"] for r in _section(lue, "Compétences")["rangees"]}
    assert [vaut[f"competence:{reserve}"] for reserve in ("epee", "plume", "sceau")] == [
        str(F.competences(etranger, monde.ticks_ecoules, V.regles_des_jauges())[domaine]) for domaine in ("guerre", "gestion", "diplomatie")]
    V.mourir(monde, etranger.id, "fievre")
    morte, = page("personne", etranger.id)["sections"]
    assert morte["vide"] == f"{etranger.nom} n'est plus de ce monde." and not morte["rangees"]
    for inconnu in ("personne-inconnue", None):
        with pytest.raises(PG.PageInconnue, match="personne inconnue"):
            page("personne", inconnu)


def test_ce_qu_est_un_des_siens_se_lit_sur_sa_page(monde, page):
    _changer(monde, FILS, mal="fievre", mal_depuis=monde.ticks_ecoules - 12)
    CS.nommer(monde, SAVOIE, MARECHAL, FILS)
    lues = _rangees(page("personne", FILS), None)
    assert lues["age"]["cases"][0]["texte"] == "20 ans" and lues["conseil"]["cases"][0]["texte"] == _charge(MARECHAL)[0]
    assert lues["mal"]["cases"][0]["texte"] == "depuis 12 jours" and "maison" not in lues
    comte = _rangees(page("personne", AMEDEE), None)
    assert comte[f"conjoint:{MARIE}"]["cases"][0]["texte"] == "son épouse" and "enfants" not in comte
    _ne(monde, "personne-enfant", 0, pere=AMEDEE, mere=MARIE)
    assert _rangees(page("personne", AMEDEE), None)["enfants"]["cases"][0]["texte"] == "1"


def test_le_chef_a_la_tete_de_son_armee_le_dit_et_y_mene(monde, page):
    """Un clic sur la rangée montre où est l'armée ; revenu chez lui, elle n'y est plus."""
    siege = next(m.cell_id for m in monde.maisons if m.id == SAVOIE)
    armee = _lever(monde, SAVOIE, 100, (siege, 0))
    assert "armee" not in _rangees(page("personne", AMEDEE), None)
    monde.famille.meneurs = {armee: AMEDEE}
    menee = _rangees(page("personne", AMEDEE), None)["armee"]
    assert menee["cases"][0]["texte"] == "Chambéry" and menee["mene" if "mene" in menee else "vers"] == {"ou": "terre", "quoi": str(siege), "sujet": None}
    assert "armee" not in _rangees(page("personne", BONNE), None)


def test_un_enfant_se_confie_puis_se_reprend_d_un_clic(monde, page):
    lues = _rangees(page("personne", BONNE), "Son éducation")
    assert [cle for cle, r in lues.items() if r["choisie"]] == ["parents"] and len(lues) > 4
    maitre = next(r for cle, r in lues.items() if cle.startswith("tuteur:"))
    choisi = maitre["cle"].partition(":")[2]
    vaut = F.competences(monde.famille.personnes[choisi], monde.ticks_ecoules, V.regles_des_jauges())
    assert _cases(maitre) == {f"BarreDuPays/{reserve}": str(vaut[domaine]) for reserve, domaine in (("epee", "guerre"), ("plume", "gestion"), ("sceau", "diplomatie"))}
    _cliquer(monde, maitre["agir"])
    assert _rangees(page("personne", BONNE), "Son éducation")[maitre["cle"]]["choisie"], "dès le dépôt"
    _le_lendemain(monde)
    assert monde.famille.personnes[BONNE].tuteur == choisi
    # Un maître qui a tous les élèves qu'il peut ne se propose plus, et reste choisi pour elle.
    for rang in range(F.regles_de_la_famille()["education"]["eleves_au_plus"]):
        _ne(monde, f"personne-eleve-{rang}", 8, pere=AMEDEE)
        _changer(monde, f"personne-eleve-{rang}", tuteur=choisi)
    lues = _rangees(page("personne", BONNE), "Son éducation")
    assert [cle for cle, r in lues.items() if r["choisie"]] == [maitre["cle"]]
    assert maitre["cle"] not in _rangees(page("personne", "personne-jeanne-savoie"), "Son éducation")
    _cliquer(monde, lues["parents"]["agir"])
    _le_lendemain(monde)
    assert monde.famille.personnes[BONNE].tuteur is None
    # Un adulte n'a plus de maître.
    assert "Son éducation" not in [s["titre"] for s in page("personne", FILS)["sections"]]


def test_les_partis_disent_ce_que_leur_maison_repondrait(monde, page):
    """Ceux qui diraient oui d'abord, puis trois grands qui diraient non, éteints, et qui le disent ; un clic, et l'autre maison
    répond ce que la page annonçait."""
    monde.maison_du_joueur = SAVOIE
    examen, fille = M.Examen(monde), monde.famille.personnes[FILLE]
    grands = [r for r in _section(page("personne", FILLE), "La marier")["rangees"] if not r["cle"].startswith(f"parti:{M.PETIT}")]
    diraient_oui = []
    for r in grands:
        parti = monde.famille.personnes[r["cle"].partition(":")[2]]
        dot = json.loads(r["agir"]["intention"])["dot"]
        avis = peser_un_parti(examen, SAVOIE, fille, parti, dot)
        assert _cases(r)[I_OPINION] == PG.dire_signe(avis["total"])
        assert r["agir"]["refus"] == (None if avis["accepterait"] else MS._REFUSERAIT)
        # La dot de coutume, payée par la maison de la fille.
        assert _cases(r)[I_FLORINS] == PG.dire_signe(-dot["florins"]) and dot["florins"] > 0
        diraient_oui.append(avis["accepterait"])
    assert diraient_oui == [True] * (MS._PARTIS_AU_PLUS - MS._QUI_DIRAIENT_NON) + [False] * MS._QUI_DIRAIENT_NON
    assert FRANCE in [monde.famille.personnes[r["cle"].partition(":")[2]].maison for r in grands[-MS._QUI_DIRAIENT_NON:]]
    choisi = grands[0]["cle"].partition(":")[2]
    _cliquer(monde, grands[0]["agir"])
    _le_lendemain(monde)
    demande, = monde.famille.demandes
    assert (demande.personne, demande.parti, demande.etat) == (FILLE, choisi, D.EN_ATTENTE)
    monde.ticks_ecoules += 1
    reponse, = [g["intention"] for g in IAF.decider(monde, [], SAVOIE, False) if g["intention"]["type"] == G.REPONDRE_A_UN_MARIAGE]
    assert reponse["accepte"] is True
    I.recevoir_intention(monde, reponse)
    _le_lendemain(monde)
    assert monde.famille.personnes[FILLE].conjoints == (choisi,)
    # Mariée, elle est partie : sa page se regarde encore, et n'offre plus rien.
    assert [s["titre"] for s in page("personne", FILLE)["sections"]] == [None, "Compétences"]


def test_les_plus_forts_partis_viennent_d_abord(monde, page):
    lecture, rangees = D.Lecture(monde), _section(page("personne", FILS), "Le marier")["rangees"]
    offerts = [monde.famille.personnes[r["cle"].partition(":")[2]].maison for r in rangees if r["agir"]["refus"] is None and M.PETIT not in r["cle"]]
    forces = [lecture.hommes(lecture.tete(maison)) for maison in offerts]
    assert len(offerts) > 2 and forces == sorted(forces, reverse=True) and forces[0] > forces[-1]


def test_un_enfant_ne_se_marie_pas_encore(monde, page):
    trop_jeune = _section(page("personne", BONNE), "La marier")
    assert trop_jeune["vide"] == f"{M.refus_d_age(monde.famille.personnes[BONNE], monde.ticks_ecoules)}." and not trop_jeune["rangees"]
    assert "Le marier" not in [s["titre"] for s in page("personne", AMEDEE)["sections"]], "il a déjà une épouse"
