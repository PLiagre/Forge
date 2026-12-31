"""La famille des maisons (`sim/famille.py`, `succession.py`, `mariage.py`, `GET /famille`).

- Les personnes de 1400 et les familles plausibles vivent dans le monde ; les mêmes dans toutes les parties.
- Chaque loi range ses héritiers dans son ordre ; un bâtard n'hérite pas.
- Parents, conjoints, maisons et âges se tiennent.
- Lire ne change pas le monde ; le service sert la famille, ses partis et une personne, et refuse avec sa raison.
"""
import copy
from dataclasses import replace
import json
from pathlib import Path
import zlib

import pytest

from sim import famille as F
from sim import famille_servie as S
from sim import jauges as J
from sim import mariage as M
from sim import succession as U
from sim.raisons import index_des_maisons
from sim.maisons_servies import avec_les_sources, document_de_maison, matiere_des_maisons
from sim.noms import noms_depuis_monde
from sim.pays_servis import sources_des_pays
from sim.places import places_du_monde
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.world import World

SAVOIE, FRANCE, BOURGOGNE, NAVARRE, OSMAN, BRETAGNE = (
    "grande-12", "grande-3", "grande-27", "grande-7", "grande-16", "grande-28")
AMEDEE, BONNE, MARIE = "personne-grande-12", "personne-bonne-savoie", "personne-marie-bourgogne"
FIGEE = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/famille-savoie.json"
AGE_AU_PLUS = 110


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def noms(depart):
    return noms_depuis_monde(depart)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


def _changer(monde, identifiant, **champs):
    F.ecrire(monde.famille, replace(monde.famille.personnes[identifiant], **champs))


def _heritiers(monde, maison):
    return [identifiant.removeprefix("personne-") for identifiant, _titre in U.ordre(monde, maison)]


def test_la_savoie_de_1400(monde):
    amedee, marie = F.chef_de(monde, SAVOIE), F.personne(monde, MARIE)
    assert amedee.id == AMEDEE and F.age(amedee, 0) == 16 and amedee.conjoints == (MARIE,)
    assert (marie.maison, marie.nee, marie.conjoints, F.age(marie, 0)) == (SAVOIE, BOURGOGNE, (AMEDEE,), 13)
    assert {p.id for p in F.vivants(monde, SAVOIE)} == {AMEDEE, MARIE, BONNE, "personne-jeanne-savoie"}
    assert F.enfants(monde.famille, "personne-amedee-vii") == [AMEDEE, BONNE, "personne-jeanne-savoie"]
    assert F.personne(monde, "personne-amedee-vii").mort < 0 and F.gouvernant(monde, SAVOIE) == amedee
    # La maison n'a aucun héritier en vie chez elle : les mâles seuls, et Marie est trop jeune pour avoir un fils.
    assert U.loi(monde, SAVOIE) == U.MALES and U.ordre(monde, SAVOIE) == []
    # Contre-épreuve : un frère né du même père et vivant à Chambéry est héritier.
    _changer(monde, BONNE, sexe=F.HOMME)
    assert U.ordre(monde, SAVOIE) == [(BONNE, "frere")]


def test_les_maries_vivent_chez_le_mari(depart):
    for identifiant, maison, nee in (("personne-valentine-visconti", "grande-32", "grande-10"),
                                     ("personne-marguerite-bourgogne", "grande-44", BOURGOGNE),
                                     ("personne-isabeau", FRANCE, None)):
        individu = F.personne(depart, identifiant)
        assert (individu.maison, individu.nee) == (maison, nee), identifiant


def test_la_france_range_ses_fils_par_age(monde):
    assert _heritiers(monde, FRANCE) == ["charles", "louis", "jean"]
    _changer(monde, "personne-charles", mort=0)
    assert _heritiers(monde, FRANCE) == ["louis", "jean"]


def test_en_bourgogne_le_petit_fils_passe_avant_les_cadets(monde):
    attendus = ["jean-sans-peur", "philippe-le-bon", "antoine-bourgogne", "philippe-nevers"]
    assert U.loi(monde, BOURGOGNE) == "partage" and _heritiers(monde, BOURGOGNE) == attendus
    assert [titre for _i, titre in U.ordre(monde, BOURGOGNE)] == ["fils", "petit_enfant", "fils", "fils"]
    # Représentation : le fils d'un fils mort prend son rang.
    _changer(monde, "personne-jean-sans-peur", mort=0)
    assert _heritiers(monde, BOURGOGNE) == attendus[1:]


def test_en_navarre_le_fils_avant_les_filles_et_jamais_un_batard(monde):
    attendus = ["charles-navarre", "jeanne-foix", "marie-navarre", "blanche-navarre", "beatrice-navarre",
                "isabelle-navarre"]
    assert U.loi(monde, NAVARRE) == "ainesse" and _heritiers(monde, NAVARRE) == attendus
    godofre = F.personne(monde, "personne-godofre-navarre")
    assert F.BATARD in godofre.traits and godofre.maison == NAVARRE
    # Contre-épreuve : né du mariage, il passerait avant toutes les filles.
    _changer(monde, godofre.id, traits=())
    assert _heritiers(monde, NAVARRE)[:2] == ["godofre-navarre", "charles-navarre"]


def test_chez_les_osmanlis_le_plus_capable_d_abord(monde):
    regles, majorite = J.charger_regles(), F.regles_de_la_famille()["ages"]["majorite"]

    def lus():
        return [F.personne(monde, i) for i, _titre in U.ordre(monde, OSMAN)]

    ordre = lus()
    majeurs = [p for p in ordre if F.age(p, 0) >= majorite]
    mineurs = [p for p in ordre if F.age(p, 0) < majorite]
    assert U.loi(monde, OSMAN) == U.APTITUDE and len(majeurs) > 1 and mineurs and ordre == majeurs + mineurs
    sommes = [sum(F.competences(p, 0, regles).values()) for p in majeurs]
    assert sommes == sorted(sommes, reverse=True) and all(p.sexe == F.HOMME for p in ordre)
    assert [p.naissance for p in mineurs] == sorted(p.naissance for p in mineurs)
    _changer(monde, majeurs[-1].id, talents=(11.0, 11.0, 11.0))
    assert lus()[0].id == majeurs[-1].id


def _incoherences(monde) -> list:
    famille, fautes = monde.famille, []
    for p in famille.personnes.values():
        for parent in (p.pere, p.mere):
            if parent is not None and not famille.personnes[parent].naissance < p.naissance:
                fautes.append((p.id, "parent", parent))
        for conjoint in p.conjoints:
            autre = famille.personnes[conjoint]
            if p.id not in autre.conjoints or autre.maison != p.maison or autre.mort is not None:
                fautes.append((p.id, "conjoint", conjoint))
        if p.mort is None and not (p.naissance <= 0 and 0 <= F.age(p, 0) <= AGE_AU_PLUS):
            fautes.append((p.id, "age", F.age(p, 0)))
        if (p.mort is None) != (p.id in famille.membres.get(p.maison, ())):
            fautes.append((p.id, "membres", p.maison))
    return fautes


def test_toutes_les_personnes_se_tiennent(monde):
    famille = monde.famille
    assert {p["id"] for p in monde.personnages} <= set(famille.personnes) and _incoherences(monde) == []
    assert all(famille.personnes[i].mort is None for ids in famille.membres.values() for i in ids)
    for maison in famille.membres:
        fratries = {}
        for p in F.vivants(monde, maison):
            if p.pere is not None and p.origine == F.PLAUSIBLE:
                fratries.setdefault(p.pere, []).append(p.prenom)
        assert all(len(prenoms) == len(set(prenoms)) for prenoms in fratries.values()), maison
    _changer(monde, AMEDEE, naissance=famille.personnes["personne-amedee-vii"].naissance)
    assert (AMEDEE, "parent", "personne-amedee-vii") in _incoherences(monde)


def test_les_familles_plausibles_ne_remplissent_que_les_silences(depart):
    famille, donnees = depart.famille, F.donnees_de_1400()
    inventes = [p for p in famille.personnes.values()
                if p.origine == F.PLAUSIBLE and p.id.startswith("personne-grande-")
                and p.id.endswith(("-epouse", "-frere", "-pere", *(f"-enfant-{n}" for n in range(1, 6))))]
    assert inventes and {p.maison for p in inventes} <= set(famille.suivies)
    assert {p.maison for p in inventes}.isdisjoint(donnees["sans_famille"])
    assert all(p.precision == F.ESTIMEE for p in inventes) and {SAVOIE, FRANCE}.isdisjoint(p.maison for p in inventes)
    mineur = F.regles_de_la_famille()["ages"]["mariage_fille"]
    assert all(F.age(p, 0) >= mineur for p in inventes if p.id.endswith("-epouse"))
    # Une maison sans nom de famille nomme ses enfants à sa façon.
    assert all("None" not in p.nom for p in famille.personnes.values())


def test_les_chefs_adultes_gardent_leurs_competences_un_mineur_a_son_regent(depart):
    regles, majorite = J.charger_regles(), F.regles_de_la_famille()["ages"]["majorite"]
    etendue = int(regles.competence_max - regles.competence_min) + 1
    adultes, mineurs = 0, []
    for maison, lien in depart.chefs.items():
        chef = F.chef_de(depart, maison)
        if chef is None:
            assert J.competences(depart, maison, regles) is None
        elif F.age(chef, 0) >= majorite:
            adultes += 1
            assert J.competences(depart, maison, regles) == {
                d: int(regles.competence_min) + zlib.crc32(f"{lien['personnage']}:{d}".encode()) % etendue
                for d in regles.domaines}
        else:
            mineurs.append(maison)
    assert adultes > len(depart.maisons) // 2 and BRETAGNE in mineurs
    chef, regente = F.chef_de(depart, BRETAGNE), F.gouvernant(depart, BRETAGNE)
    assert (regente.id, chef.mere) == ("personne-jeanne-navarre-bretagne", regente.id)
    assert J.competences(depart, BRETAGNE, regles) == F.competences(regente, 0, regles)
    # Le mineur lui-même n'a que la part de sa majorité.
    assert F.competences(chef, 0, regles) == {
        d: round(talent * F.age(chef, 0) / majorite) for d, talent in zip(regles.domaines, chef.talents)}


def test_la_meme_famille_dans_toutes_les_parties(depart):
    autre = World.charger(rng_seed=42)
    assert autre.famille.en_document() == depart.famille.en_document()
    assert autre.graine_de_la_famille != depart.graine_de_la_famille
    assert depart.to_dict()["famille"] == depart.famille.en_document()
    assert "famille" not in World({}, []).to_dict() and World({}, []).graine_de_la_famille is None
    assert F.tirage(1, "a") == F.tirage(1, "a") != F.tirage(2, "a") and 0 <= F.tirage(1, "a") < 1


def test_la_lecture_ne_change_rien(monde, noms):
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    for maison in (SAVOIE, FRANCE, BRETAGNE, "grande-21"):
        S.document_de_la_famille(monde, maison, noms)
    S.document_des_partis(monde, SAVOIE, BONNE, noms)
    S.document_d_une_personne(monde, AMEDEE, noms)
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant


def test_la_famille_servie(depart, noms):
    lu = S.document_de_la_famille(depart, SAVOIE, noms)
    assert (lu["nom"], lu["chef"], lu["regent"], lu["suivie"], lu["heritiers"]) == ("Savoie", AMEDEE, None, True, [])
    personnes = {p["id"]: p for p in lu["personnes"]}
    assert list(personnes) == sorted(personnes) and {AMEDEE, BONNE, MARIE, "personne-amedee-vii"} <= set(personnes)
    assert personnes[AMEDEE]["charge"] == {"id": "chef", "nom": "Chef de la maison"}
    assert personnes[AMEDEE]["naissance"]["valeur"] == "1383-09-04" and personnes[AMEDEE]["age"] == 16
    assert personnes["personne-amedee-vii"]["mort"] == {"date": {"annee": 1391, "jour_de_l_annee": 305}, "cause": None,
                                                       "cause_nom": None}
    assert [p["place"] for p in lu["conseil"]] == ["tresorier", "chancelier", "marechal"]
    assert all(p["personne"] is None for p in lu["conseil"])
    bretagne = S.document_de_la_famille(depart, BRETAGNE, noms)
    assert bretagne["regent"] == "personne-jeanne-navarre-bretagne"
    france = S.document_de_la_famille(depart, FRANCE, noms)
    assert [h["titre_nom"] for h in france["heritiers"]] == ["Fils", "Fils", "Fils"]
    vide = S.document_de_la_famille(depart, "grande-21", noms)
    assert (vide["chef"], vide["suivie"]) == (None, False) and vide["absents"]["chef"]
    # Une mort que les données ne datent pas ne sert ni date ni âge.
    morte = S.document_de_la_personne(depart, "personne-marie-bohun", noms)
    assert (morte["vivante"], morte["age"], morte["mort"]) == (False, None, {"date": None, "cause": None, "cause_nom": None})


def test_les_partis_de_bonne_de_savoie(monde, noms):
    lu = S.document_des_partis(monde, SAVOIE, BONNE, noms)
    bonne, par_id = F.personne(monde, BONNE), index_des_maisons(monde)
    princes = [p for p in lu["partis"] if not p["personne"]["id"].startswith(M.PETIT)]
    partis = [F.personne(monde, p["personne"]["id"]) for p in princes]
    # Elle a onze ans : ses partis se lisent, et le refus de chacun dit pourquoi pas encore.
    assert "trop jeune" in lu["refus"] and partis and all("trop jeune" in p["refus"] for p in lu["partis"])
    # Les petits seigneurs viennent à la fin.
    assert lu["partis"][:len(princes)] == princes and len(lu["partis"]) > len(princes)
    assert len(partis) <= F.regles_de_la_famille()["mariage"]["partis_au_plus"]
    assert all(M.foi(monde, par_id, p.maison) == "catholique" and p.sexe == F.HOMME and not p.conjoints and p.maison != SAVOIE
               and F.age(p, 0) >= 14 and not M.trop_proches(monde.famille, bonne, p) for p in partis)
    ecarts = [abs(p.naissance - bonne.naissance) for p in partis]
    assert ecarts == sorted(ecarts)
    assert M.trop_proches(monde.famille, bonne, F.chef_de(monde, SAVOIE))
    # Contre-épreuve : un parti qui devient son frère sort de la liste.
    _changer(monde, partis[0].id, pere=bonne.pere)
    assert partis[0].id not in [p.id for p in M.partis(monde, SAVOIE, bonne)]
    for identifiant, raison in ((AMEDEE, "conjoint"), ("personne-amedee-vii", "plus de ce monde"),
                                ("personne-charles", "pas de la maison")):
        refuse = S.document_des_partis(monde, SAVOIE, identifiant, noms)
        assert raison in refuse["refus"] and refuse["partis"] == []


def test_un_musulman_peut_avoir_quatre_epouses(depart):
    bayezid = F.chef_de(depart, OSMAN)
    assert len(bayezid.conjoints) == 4 and "conjoint" in M.refus_du_sujet(depart, OSMAN, bayezid)
    assert M.refus_du_sujet(depart, OSMAN, replace(bayezid, conjoints=bayezid.conjoints[1:])) is None


def test_la_fiche_d_une_maison_lit_un_chef_que_1400_ne_porte_pas(monde, noms):
    def chef():
        matiere = matiere_des_maisons(monde, noms, places_du_monde(monde))
        return avec_les_sources(document_de_maison(matiere, SAVOIE), matiere, sources_des_pays(monde))["chef"]

    avant = chef()
    assert avant["nom"] == "Amédée VIII de Savoie" and avant["source"]
    monde.chefs = {**monde.chefs, SAVOIE: {"personnage": BONNE, "lacune": None}}
    assert chef() == {"nom": "Bonne de Savoie", "naissance": {"valeur": "1388-07-02", "precision": "annee"},
                      "source": None}


def test_le_service_sert_la_famille_et_refuse(monde):
    with _service_local() as (serveur, port):
        for chemin in (f"/famille?maison={SAVOIE}", f"/famille/partis?maison={SAVOIE}&personne={BONNE}",
                       f"/famille/personne?id={AMEDEE}"):
            statut, lu, _ = requete_service(port, chemin)
            assert statut == 200 and lu["tick"] == serveur.world.ticks_ecoules, chemin
        _, lu, _ = requete_service(port, f"/famille?maison={SAVOIE}")
        assert lu == json.loads(json.dumps(S.document_de_la_famille(serveur.world, SAVOIE, serveur._noms)))
        for chemin, attendu, mot in (("/famille", 400, "maison"), ("/famille?maison=", 400, "maison"),
                                     ("/famille?maison=x", 404, "maison"),
                                     (f"/famille/partis?maison={SAVOIE}", 400, "personne"),
                                     (f"/famille/partis?maison=x&personne={BONNE}", 404, "maison"),
                                     (f"/famille/partis?maison={SAVOIE}&personne=x", 404, "personne"),
                                     ("/famille/personne", 400, "id"), ("/famille/personne?id=x", 404, "personne")):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and mot in refus["erreur"], chemin


@pytest.mark.parametrize("champ, abimer", [
    ("clés", lambda d: d.update(intrus=1)),
    ("maisons", lambda d: d["maisons"].update({"grande-999": d["maisons"][SAVOIE]})),
    ("loi", lambda d: d["maisons"][SAVOIE].update(loi="hasard")),
    ("culture", lambda d: d["maisons"][SAVOIE].update(culture="martienne")),
    ("femmes", lambda d: d["femmes"].append("personne-inconnue")),
    ("liens", lambda d: d["liens"][AMEDEE].update(pere="personne-inconnue")),
    ("unions", lambda d: d["unions"][0].update(conjoints=[AMEDEE, AMEDEE])),
    ("unions", lambda d: d["unions"][0].update(conjoints=[AMEDEE, "personne-amedee-vii"])),
    ("complements", lambda d: d["complements"][0].update(intrus=1)),
    ("cycle", lambda d: d["liens"].update({"personne-jean-de-gand": {"pere": "personne-grande-1"}})),
])
def test_des_donnees_mal_formees_sont_refusees(depart, champ, abimer):
    donnees, regles = F.charger_donnees(), F.regles_de_la_famille()
    assert F.valider_donnees(donnees, depart.personnages, depart.maisons, regles)
    abimer(donnees)
    with pytest.raises(F.FamilleInvalide, match=champ):
        F.valider_donnees(donnees, depart.personnages, depart.maisons, regles)


def test_des_regles_mal_formees_sont_refusees():
    for abimer in (lambda r: r.pop("ages"), lambda r: r["ages"].update(majorite="seize"),
                   lambda r: r["lois"].pop("males"), lambda r: r["traits"]["robuste"].update(contraire="absent")):
        regles = F.charger_regles()
        abimer(regles)
        with pytest.raises(F.FamilleInvalide):
            F.lire_regles(regles)


def reponse_figee():
    """La Savoie au départ, les partis de Bonne, la personne d'Amédée VIII et, Bonne ni Marie n'étant à marier, le devis
    d'Antoine de Bourgogne, un parti de Bonne, avec Marie de Navarre."""
    monde = World.charger(rng_seed=0)
    noms = noms_depuis_monde(monde)
    return json.loads(json.dumps({"famille": S.document_de_la_famille(monde, SAVOIE, noms),
                                  "partis": S.document_des_partis(monde, SAVOIE, BONNE, noms),
                                  "devis": S.document_du_devis(monde, BOURGOGNE, "personne-antoine-bourgogne",
                                                               "personne-marie-navarre", {M.FLORINS: 4700}, noms),
                                  "personne": S.document_d_une_personne(monde, AMEDEE, noms)}))


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_famille import figer; figer()"`, depuis `jeu/`."""
    reponse = reponse_figee()
    assert reponse["partis"]["partis"] and reponse["personne"]["id"] == AMEDEE
    assert reponse["devis"]["refus"] is None and reponse["devis"]["raisons"] and reponse["devis"]["florins_au_plus"] >= 4700
    assert json.loads(FIGEE.read_text(encoding="utf-8")) == reponse


def figer():
    FIGEE.write_text(json.dumps(reponse_figee(), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
