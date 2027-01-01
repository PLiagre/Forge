"""La cour servie (`sim/cour_servie.py`, `GET /famille/cour`) et ce qu'en montrent les pages (`sim/maison_servie.py`).

- La route dit chaque regard cause par cause, les liens, les promesses et les gestes ; sa réponse est figée pour Unity.
- La page d'une personne dit ce qu'elle pense de qui gouverne et de qui elle est proche ; la famille, qui en pense le plus
  de mal.
- Ce que l'écran offre, le dépôt l'accepte, et ce qu'il éteint ou tait, le dépôt le refuse.
"""
import copy
import json
from pathlib import Path

import pytest

import sim.constants as c
from sim import complot as K, conseil as CS, cour as C, cour_servie as CV, engine, famille as F, famille_servie as S, famille_vie as V
from sim import gestes_de_la_cour as G, intentions as I, maison_servie as MS, monnaie as MO, pages as PG
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_complot import _poser_un_complot
from sim.tests.test_famille_vie import _changer, _ne
from sim.tests.test_monde import requete_service
from sim.tests.test_pages import _controler
from sim.tests.test_vassalite import GRUYERE
from sim.world import World

SAVOIE, SANS_CHEF = "grande-12", "grande-21"
AMEDEE, BONNE, MARIE = "personne-grande-12", "personne-bonne-savoie", "personne-marie-bourgogne"
AN = c.CALENDAR_DAYS_PER_YEAR
FIGEE = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/cour-savoie.json"
A_LA_COUR = "À votre cour"
PROCHES = "Ses proches et ses rivaux"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


def _garnie(monde):
    """La Savoie de 1406, par les gestes du moteur : le comte de Gruyère est trésorier, Bonne a été chancelière et ne l'est
    plus, on lui a promis une charge, et Amédée et Marie s'aiment."""
    monde.ticks_ecoules = 6 * AN
    CS.nommer(monde, SAVOIE, "tresorier", F.chef_de(monde, GRUYERE).id)
    CS.nommer(monde, SAVOIE, "chancelier", BONNE)
    monde.ticks_ecoules += AN + 1
    CS.nommer(monde, SAVOIE, "chancelier", None)
    I.recevoir_intention(monde, {"type": G.PROMETTRE, "maison": SAVOIE, "personne": BONNE, "quoi": C.UNE_CHARGE})
    engine._appliquer_intentions(monde)
    for _fois in range(3):
        C.retenir(monde, AMEDEE, MARIE, C.ENTENTE, "Une chasse ensemble")
        C.retenir(monde, MARIE, AMEDEE, C.ENTENTE, "Une chasse ensemble")
    C.un_mois(monde, SAVOIE)
    return monde


@pytest.fixture
def monde(depart):
    return _garnie(copy.deepcopy(depart))


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


def _page(monde, lus, nom, sujet=None):
    return json.loads(json.dumps(PG.document_de_la_page(monde, SAVOIE, nom, sujet, **lus)))


def _section(page, titre):
    return next((s for s in page["sections"] if s["titre"] == titre), None)


def _pense(page):
    return next((s for s in page["sections"] if (s["titre"] or "").endswith("pense de vous")), None)


def _servie(monde, maison=SAVOIE) -> dict:
    return json.loads(json.dumps(CV.document_de_la_cour(monde, maison)))


def _texte(rangee) -> list:
    return [case["texte"] for case in rangee["cases"]]


def _penser(monde, de, vers, points):
    cause = C.ENTENTE if points > 0 else C.QUERELLE
    monde.cour.souvenirs.setdefault(de, {})[vers] = (C.Souvenir(cause, points, monde.ticks_ecoules, monde.ticks_ecoules + AN),)


def _peupler(monde, combien) -> list:
    """Tant de gens de plus à la cour, sans parenté connue ni caractère."""
    return [_ne(monde, f"personne-gens-{rang}", 30 + rang, sexe=F.FEMME if rang % 2 else F.HOMME, prenom=nom,
                nom=f"{nom} de Savoie").id
            for rang, nom in enumerate(("Alix", "Berthe", "Conon", "Durand", "Eudes", "Flore", "Guy", "Hugues")[:combien])]


# ---------- La route ----------

def test_la_route_dit_chaque_regard_cause_par_cause(monde):
    lue = _servie(monde)
    cour = C.Lecture(monde, SAVOIE)
    ids = [p["id"] for p in lue["personnes"]]
    assert ids == [p.id for p in cour.gens] and {AMEDEE, MARIE, BONNE, F.chef_de(monde, GRUYERE).id} <= set(ids)
    assert (lue["maison"], lue["gouvernant"], lue["tick"]) == (SAVOIE, AMEDEE, monde.ticks_ecoules)
    assert [(r["de"], r["vers"]) for r in lue["regards"]] == [(de, vers) for de in ids for vers in ids if de != vers]
    for regard in lue["regards"]:
        assert regard["total"] == cour.opinion(regard["de"], regard["vers"])
        assert regard["total"] == pytest.approx(sum(r["points"] for r in regard["raisons"]))
    souvenirs = [r for regard in lue["regards"] for r in regard["raisons"] if r["depuis"] is not None]
    assert {r["points"] > 0 for r in souvenirs} == {True, False}
    assert all(set(r["depuis"]) == set(r["fin"]) == {"annee", "jour_de_l_annee"} for r in souvenirs)
    assert any(r["depuis"] is None and r["fin"] is None for regard in lue["regards"] for r in regard["raisons"])
    assert [(x["sorte"], x["personnes"], x["nom"]) for x in lue["liens"]] == [
        (C.AMOUR, sorted((AMEDEE, MARIE)), "Son amour")]
    assert lue["promesses"] == [{"personne": BONNE, "quoi": C.UNE_CHARGE, "quoi_nom": "Une charge au conseil", "jours": 720}]
    gestes = {g["personne"]: g for g in lue["gestes"]}
    assert set(gestes) == set(ids) - {AMEDEE}
    assert gestes[BONNE]["don"]["florins"] == G.prix_d_un_don(monde, SAVOIE)
    assert [p["quoi"] for p in gestes[BONNE]["promesses"]] == [C.UNE_CHARGE, C.UN_MARIAGE]
    assert gestes[BONNE]["promesses"][0]["refus"] == "une promesse attend déjà pour Bonne de Savoie"


def test_le_total_reste_dans_la_borne_meme_si_ses_causes_la_passent(monde):
    _penser(monde, MARIE, AMEDEE, 500)
    regard = next(r for r in _servie(monde)["regards"] if (r["de"], r["vers"]) == (MARIE, AMEDEE))
    assert regard["total"] == 100 < sum(r["points"] for r in regard["raisons"])


def test_une_maison_sans_chef_n_a_ni_regard_ni_geste(depart):
    lue = _servie(depart, SANS_CHEF)
    assert (lue["gouvernant"], lue["personnes"], lue["regards"], lue["gestes"]) == (None, [], [], [])


def test_le_service_sert_la_cour_et_refuse(monde):
    with _service_local() as (serveur, port):
        serveur.world.__dict__.update(copy.deepcopy(monde.__dict__))
        statut, lue, _ = requete_service(port, f"/famille/cour?maison={SAVOIE}")
        assert statut == 200
        assert lue == json.loads(json.dumps(CV.document_de_la_cour(serveur.world, SAVOIE, serveur._noms)))
        for chemin, attendu in (("/famille/cour", 400), ("/famille/cour?maison=", 400),
                                (f"/famille/cour?maison={SAVOIE}&maison={SAVOIE}", 400), ("/famille/cour?maison=x", 404)):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and "maison" in refus["erreur"], chemin


# ---------- La page d'une personne ----------

def test_la_page_d_une_personne_dit_ce_qu_elle_pense_de_vous(monde, lus):
    page = _page(monde, lus, "personne", BONNE)
    pense = _pense(page)
    cour = C.Lecture(monde, SAVOIE)
    assert pense["titre"] == "Ce qu'elle pense de vous" and pense["droite"] == PG.dire_signe(cour.opinion(BONNE, AMEDEE))
    causes = sorted(cour.raisons(BONNE, AMEDEE), key=lambda r: (-abs(r["points"]), r["cause"]))
    assert [(r["cle"], r["nom"], _texte(r)) for r in pense["rangees"]] == [
        (f"cause:{r['cause']}", r["nom"], [PG.dire_signe(r["points"])]) for r in causes]
    for rangee, cause in zip(pense["rangees"], causes):
        libelles = [ligne["libelle"] for ligne in rangee["bulle"]["lignes"]]
        assert libelles == ["Points"] + ([] if cause["depuis"] is None else ["Depuis le", "Jusqu'au"]), cause
    assert any(cause["depuis"] is None for cause in causes) and any(cause["depuis"] is not None for cause in causes)
    don, mariage = pense["gestes"][0], pense["gestes"][-1]
    assert don["libelle"] == "Faire un don" and don["refus"] is None and don["engage"]
    assert [(ligne["libelle"], ligne["valeur"]) for ligne in don["bulle"]["lignes"]] == [
        ("Florins", PG.dire_signe(-G.prix_d_un_don(monde, SAVOIE))), ("Ce qu'elle pense de vous", "+20"),
        ("S'efface en", "4 ans")]
    assert mariage["libelle"] == "Promettre un mariage" and mariage["refus"] == "une promesse attend déjà pour Bonne de Savoie"


def test_qui_gouverne_n_a_que_ses_proches_et_qui_n_est_pas_de_la_cour_rien(monde, lus):
    gouverne = _page(monde, lus, "personne", AMEDEE)
    assert _pense(gouverne) is None
    lien, *_reste = _section(gouverne, PROCHES)["rangees"]
    assert lien["cle"] == f"lien:{MARIE}" and _texte(lien) == ["Son amour", "depuis 1407"]
    assert lien["vers"] == {"ou": "page", "quoi": "personne", "sujet": MARIE}
    enfant = _ne(monde, "personne-enfant", 8).id
    for identifiant in (enfant, F.chef_de(monde, "grande-3").id):
        page = _page(monde, lus, "personne", identifiant)
        assert _pense(page) is None and _section(page, PROCHES) is None


def test_les_proches_sont_les_deux_plus_aimes_et_les_deux_moins_aimes_passe_le_seuil(monde, lus):
    alix, berthe, conon, durand, eudes, flore, guy = _peupler(monde, 7)
    gens = C.Lecture(monde, SAVOIE).gens
    monde.cour.souvenirs, monde.cour.liens = {}, {}
    for autre in gens:
        _changer(monde, autre.id, traits=())
    for autre, points in ((berthe, 60), (conon, 40), (durand, 30), (eudes, 10), (flore, -10), (guy, -50), (AMEDEE, 90)):
        _penser(monde, alix, autre, points)
    rangees = _section(_page(monde, lus, "personne", alix), PROCHES)["rangees"]
    assert [(r["cle"], _texte(r)) for r in rangees] == [
        (f"proche:{berthe}", ["+60"]), (f"proche:{conon}", ["+40"]), (f"proche:{guy}", ["−50"])]
    assert rangees[0]["vers"]["sujet"] == berthe
    _penser(monde, alix, flore, -11)
    _penser(monde, alix, eudes, -30)
    assert [r["cle"] for r in _section(_page(monde, lus, "personne", alix), PROCHES)["rangees"]][2:] == [
        f"proche:{guy}", f"proche:{eudes}"]
    # Un lien passe devant et ne se redit pas.
    monde.cour.liens[tuple(sorted((alix, berthe)))] = {"sorte": C.RIVALITE, "depuis": monde.ticks_ecoules}
    rangees = _section(_page(monde, lus, "personne", alix), PROCHES)["rangees"]
    assert [r["cle"] for r in rangees][:3] == [f"lien:{berthe}", f"proche:{conon}", f"proche:{durand}"]
    assert rangees[0]["cases"][0] == {"icone": None, "texte": "Sa rivale", "ton": "mauvais"}


def test_une_section_sans_rien_ne_se_montre_pas(monde, lus):
    monde.cour.souvenirs, monde.cour.liens = {}, {}
    alix, = _peupler(monde, 1)
    for autre in C.Lecture(monde, SAVOIE).gens:
        _changer(monde, autre.id, traits=())
    assert _section(_page(monde, lus, "personne", alix), PROCHES) is None


# ---------- La famille et le conseil ----------

def test_la_famille_montre_au_plus_six_gens_les_plus_mecontents_d_abord(monde, lus):
    gens = _peupler(monde, 8)
    for rang, identifiant in enumerate(gens):
        _penser(monde, identifiant, AMEDEE, -10 * (rang + 1))
    page = _page(monde, lus, "famille")
    assert [s["titre"] for s in page["sections"]][:2] == ["Qui gouverne", A_LA_COUR]
    rangees = _section(page, A_LA_COUR)["rangees"]
    cour = C.Lecture(monde, SAVOIE)
    attendus = sorted((p for p in cour.gens if p.id != AMEDEE),
                      key=lambda p: (cour.opinion(p.id, AMEDEE), p.naissance, p.id))[:6]
    assert [r["cle"] for r in rangees] == [f"cour:{p.id}" for p in attendus] and len(rangees) == 6
    assert [_texte(r)[-1] for r in rangees] == [PG.dire_signe(cour.opinion(p.id, AMEDEE)) for p in attendus]
    for rangee, individu in zip(rangees, attendus):
        causes = sorted(cour.raisons(individu.id, AMEDEE), key=lambda r: (-abs(r["points"]), r["cause"]))
        assert [ligne["libelle"] for ligne in rangee["bulle"]["lignes"]] == [r["nom"] for r in causes]
        assert rangee["vers"]["sujet"] == individu.id


def test_qui_attend_une_promesse_le_dit_et_chacun_des_siens_dit_ce_qu_il_pense(monde, lus):
    page = _page(monde, lus, "famille")
    bonne = next(r for r in _section(page, A_LA_COUR)["rangees"] if r["cle"] == f"cour:{BONNE}")
    assert bonne["cases"][0] == {"icone": None, "texte": "promesse", "ton": "sourd"} and len(bonne["cases"]) == 2
    cour = C.Lecture(monde, SAVOIE)
    siens = [r for s in page["sections"] if s["titre"] != A_LA_COUR for r in s["rangees"] if r["cle"] == MARIE]
    assert siens
    for rangee in siens:
        assert rangee["bulle"]["lignes"][-1]["libelle"] == "Ce qu'elle pense de vous"
        assert rangee["bulle"]["lignes"][-1]["valeur"] == PG.dire_signe(cour.opinion(MARIE, AMEDEE))
    chef = next(r for r in _section(page, "Qui gouverne")["rangees"] if r["cle"] == AMEDEE)
    assert not any("pense de vous" in ligne["libelle"] for ligne in chef["bulle"]["lignes"])


def test_le_conseil_dit_ce_que_pense_qui_est_de_la_cour(monde, lus):
    page = _page(monde, lus, "conseil")
    gruyere, dits = F.chef_de(monde, GRUYERE).id, {}
    for section in page["sections"]:
        for r in section["rangees"]:
            dits[r["cle"].split(":")[1]] = [x["libelle"] for x in r["bulle"]["lignes"] if "pense de vous" in x["libelle"]]
    assert dits[gruyere] == ["Ce qu'il pense de vous"] and dits[BONNE] == ["Ce qu'elle pense de vous"]
    # Un chef de vassal qui ne siège pas n'est pas de la cour.
    dehors = [i for i in dits if i not in {p.id for p in C.Lecture(monde, SAVOIE).gens}]
    assert dehors and all(dits[i] == [] for i in dehors)


# ---------- L'écran et le dépôt ----------

def _depot(monde, intention) -> str | None:
    attente = list(monde.intentions_en_attente)
    try:
        I.recevoir_intention(monde, intention)
        return None
    except I.IntentionRefusee as refus:
        return str(refus)
    finally:
        monde.intentions_en_attente = attente


@pytest.mark.parametrize("pauvre", [False, True])
def test_ce_que_l_ecran_offre_le_depot_l_accepte_et_inversement(monde, lus, pauvre):
    gens = _peupler(monde, 3)
    # Un marié, une charge déjà tenue, un don déjà reçu.
    _changer(monde, gens[0], conjoints=(gens[1],))
    _changer(monde, gens[1], conjoints=(gens[0],))
    monde.cour.dons[gens[2]] = monde.ticks_ecoules - 1
    monde.monnaie.tresors[SAVOIE] = 0.0 if pauvre else 100_000.0
    issues = set()
    for individu in C.Lecture(monde, SAVOIE).gens:
        pense = _pense(_page(monde, lus, "personne", individu.id))
        if individu.id == AMEDEE:
            assert pense is None
            continue
        offerts = {(x["type"], x.get("quoi")): g for g in pense["gestes"] for x in [json.loads(g["intention"])]}
        for type_, quoi in ((G.FAIRE_UN_DON, None), (G.PROMETTRE, C.UNE_CHARGE), (G.PROMETTRE, C.UN_MARIAGE)):
            intention = {"type": type_, "maison": SAVOIE, "personne": individu.id} | ({} if quoi is None else {"quoi": quoi})
            refus, offert = _depot(monde, intention), offerts.get((type_, quoi))
            if offert is None:
                assert refus is not None and G.interdite_par_nature(monde, SAVOIE, individu, quoi) == refus, intention
                issues.add("tue")
            else:
                assert json.loads(offert["intention"]) == intention and offert["refus"] == refus, intention
                issues.add(refus is None)
    assert issues == {True, False, "tue"}


def test_un_don_offert_par_la_page_se_fait(monde, lus):
    monde.monnaie.tresors[SAVOIE] = 100_000.0
    don = _pense(_page(monde, lus, "personne", MARIE))["gestes"][0]
    I.recevoir_intention(monde, json.loads(don["intention"]))
    assert _pense(_page(monde, lus, "personne", MARIE))["gestes"][0]["refus"] == "un don pour Marie de Bourgogne est déjà parti"
    engine._appliquer_intentions(monde)
    pense = _pense(_page(monde, lus, "personne", MARIE))
    assert "cause:don" in [r["cle"] for r in pense["rangees"]] and MO.tresor_de(monde, SAVOIE) < 100_000.0


def test_les_pages_de_la_cour_se_dessinent_telles_quelles(monde, lus):
    rangees, gestes = [], []
    for nom, sujet in (("famille", None), ("conseil", None), *(("personne", p.id) for p in C.Lecture(monde, SAVOIE).gens)):
        for section in _page(monde, lus, nom, sujet)["sections"]:
            assert len({r["cle"] for r in section["rangees"]}) == len(section["rangees"])
            rangees += section["rangees"]
            gestes += [*section["gestes"], *(g for r in section["rangees"] for g in (*r["gestes"], r["agir"]) if g)]
    assert _controler(monde, rangees, gestes, set())


def test_une_maison_sans_cour_garde_ses_pages(monde, lus):
    monde.cour = None
    assert _section(_page(monde, lus, "famille"), A_LA_COUR) is None
    assert _pense(_page(monde, lus, "personne", MARIE)) is None


# ---------- La réponse figée ----------

def _tramee(monde):
    """La même, où Bonne a manqué son coup contre Amédée, un signe trahit le comte de Gruyère, et un cousin vit loin de la
    cour."""
    cousin = _ne(monde, "personne-cousin", 30, prenom="Humbert", nom="Humbert de Savoie").id
    K.ecarter(monde, SAVOIE, cousin, K.ELOIGNER, False)
    manque = _poser_un_complot(monde, K.TUER, BONNE, AMEDEE, signes=1)
    K._finir(monde, manque, K.ECHOUE, 0.25, (("La chance d'une telle affaire", 0.15), ("Ses complices", 0.1)))
    _poser_un_complot(monde, K.VOLER, F.chef_de(monde, GRUYERE).id, AMEDEE, signes=1, identifiant=2)
    return monde


def reponse_figee():
    monde = _tramee(_garnie(World.charger(rng_seed=0)))
    return json.loads(json.dumps(CV.document_de_la_cour(monde, SAVOIE, noms_depuis_monde(monde))))


def test_la_reponse_figee_pour_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_cour_servie import figer; figer()"`, depuis `jeu/`."""
    reponse = reponse_figee()
    souvenirs = [r for regard in reponse["regards"] for r in regard["raisons"] if r["depuis"] is not None]
    assert {r["points"] > 0 for r in souvenirs} == {True, False} and reponse["liens"] and reponse["promesses"]
    assert reponse["complot"]["etat"] == "signe" and reponse["complot"]["meneur"] is None
    assert [a["issue"] for a in reponse["affaires"]] == [K.ECHOUE] and reponse["affaires"][0]["motifs"]["rancune"]["raisons"]
    assert [e["comment"] for e in reponse["ecartes"]] == [K.ELOIGNER] and reponse["enquete"]["sceau"]
    assert json.loads(FIGEE.read_text(encoding="utf-8")) == reponse


def figer():
    FIGEE.write_text(json.dumps(reponse_figee(), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                     newline="\n")
