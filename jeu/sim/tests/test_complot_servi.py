"""Ce que le joueur voit des complots (`sim/complot_servi.py`) : pages, décisions, alertes, `/famille/cour`, `/evenement`.

- On ne sert que ce que la cour a vu : sans signe, rien ne trahit un complot ; au premier, les textes des signes ; au soupçon,
  qui et contre qui ; pris, tout.
- Une décision annonce ce que sa réponse fait.
- Une famine et une affaire de cour attendent ensemble.
- Un geste offert est accepté au dépôt, un geste éteint y est refusé pour la raison qu'il écrit.
"""
import copy
from dataclasses import replace
import json

import pytest

from sim import alertes as A, complot as K, cour as C, cour_servie as CV, engine, evenements as E, jauges as J, pages as PG
from sim import complot_servi as KS, famille as F, monnaie as MO
from sim.intentions import recevoir_intention
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_complot import (AMEDEE, AMI, MARIE, MOIS, SAVOIE, _affaire, _changer, _droit, _ecarte_de, _femme, _homme,
                                    _naitre, _penser, _poser_un_complot, _rivaux, calme, depart, monde, regler, scene)
from sim.tests.test_pages import _controler, _deposer, _gestes
from sim.tests.test_vassalite import GRUYERE

FRANCE = "grande-3"
TRAME, A_FAIRE = "Ce qui se trame", "Ce que vous pouvez en faire"
TITRE_DES_PENSEES = "Ce qu'on en pensera de vous"


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


def _servi(document):
    return json.loads(json.dumps(document))


def _page(monde, lus, nom="famille", sujet=None):
    return _servi(PG.document_de_la_page(monde, SAVOIE, nom, sujet, **lus))


def _section(page, titre):
    return next((s for s in page["sections"] if s["titre"] == titre), None)


def _trame(monde, lus):
    return _section(_page(monde, lus), TRAME)


def _decisions(monde, lus):
    return {d["cle"]: d for d in _servi(PG.document_des_decisions(monde, SAVOIE, **lus))["decisions"]}


def _alertes(monde, lus):
    return {a["sorte"]: a for a in _servi(A.document_des_alertes(monde, SAVOIE, lus["noms"], lus["pays"]))["alertes"]}


def _cour_servie(monde):
    return _servi(CV.document_de_la_cour(monde, SAVOIE))


def _tout_ce_qui_se_sert(monde, lus) -> dict:
    """Chaque document où un complot pourrait se trahir : les pages de la maison et de chacun des siens et de sa cour, la
    cour, ce qui attend, les alertes et les nouvelles, les décisions."""
    gens = {p.id for p in C.Lecture(monde, SAVOIE).gens} | {p.id for p in F.vivants(monde, SAVOIE)}
    documents = {f"personne {i}": _page(monde, lus, "personne", i) for i in sorted(gens)}
    documents |= {nom: _page(monde, lus, nom) for nom in ("famille", "conseil", "affaires", "bandeau")}
    documents |= {"cour": _cour_servie(monde), "evenement": _servi(E.document_de_l_evenement(monde, SAVOIE)),
                  "alertes": _servi(A.document_des_alertes(monde, SAVOIE, lus["noms"], lus["pays"])),
                  "decisions": _decisions(monde, lus)}
    return documents


def _sans_complot(monde):
    autre = copy.deepcopy(monde)
    autre.cour.complots, autre.cour.affaires, autre.cour.complots_nes = {}, [], 0
    return autre


def _egaux(avec, sans, lus):
    ici, la = _tout_ce_qui_se_sert(avec, lus), _tout_ce_qui_se_sert(sans, lus)
    assert ici.keys() == la.keys()
    for nom in ici:
        assert ici[nom].keys() == la[nom].keys(), nom
        for cle in ici[nom]:
            assert ici[nom][cle] == la[nom][cle], (nom, cle)


# ---------- La règle d'or ----------

@pytest.mark.parametrize("sorte", K.SORTES)
def test_un_complot_sans_signe_ne_se_trahit_nulle_part(monde, scene, lus, sorte):
    scene(sorte)
    _naitre(monde, sorte)
    assert monde.cour.complots[SAVOIE].signes == ()
    _egaux(monde, _sans_complot(monde), lus)
    trame = _trame(monde, lus)
    assert trame["rangees"] == [] and trame["vide"] == "Rien ne s'y dit."
    assert [g["libelle"] for g in trame["gestes"]] == ["Faire enquêter"]


@pytest.mark.parametrize("issue, sorte", [
    (K.APAISE, K.TUER), (K.SANS_OCCASION, K.TUER), (K.DISSOUS, K.RECLAMER), (K.REUSSI, K.VOLER)])
def test_ce_que_nul_n_a_su_ne_laisse_rien_meme_apres_des_signes(monde, scene, lus, issue, sorte):
    meneur, cible = scene(sorte)
    complot = _poser_un_complot(monde, sorte, meneur, cible, signes=2)
    K._finir(monde, complot, issue)
    assert KS.ce_qu_on_sait(monde, SAVOIE).affaires == []
    _egaux(monde, _sans_complot(monde), lus)


def test_sans_cour_rien_ne_se_trame(monde, lus):
    monde.cour = None
    assert _trame(monde, lus) is None and KS.ce_qu_on_sait(monde, SAVOIE).complot is None
    assert _cour_servie(monde)["affaires"] == [] == _cour_servie(monde)["ecartes"]


# ---------- Les stades ----------

def _mots(document) -> str:
    return json.dumps(document, ensure_ascii=False)


@pytest.mark.parametrize("sorte", K.SORTES)
def test_au_premier_signe_on_sait_qu_on_complote_et_rien_d_autre(monde, scene, lus, sorte):
    meneur, cible = scene(sorte)
    complot = _poser_un_complot(monde, sorte, meneur, cible, signes=1)
    (tick, texte), = complot.signes
    trame = _trame(monde, lus)
    rumeur, = trame["rangees"]
    assert (rumeur["nom"], [c["texte"] for c in rumeur["cases"]], rumeur["vers"]) == (
        "On parle bas à votre cour", ["1 signe"], None)
    assert [(x["libelle"], x["valeur"]) for x in rumeur["bulle"]["lignes"]] == [(PG.dire_date(tick), texte)]
    alerte = _alertes(monde, lus)["complot"]
    assert (alerte["nom"], alerte["gravite"]) == ("À votre cour", "attention")
    cas, = alerte["cas"]
    assert cas["dit"] == f"On parle bas à votre cour : {texte[0].lower()}{texte[1:]}" and cas["lieu"] == "Votre cour"
    assert cas["vers"] == {"ou": "page", "quoi": "famille", "sujet": None} and cas["depuis"] == tick
    servie = _cour_servie(monde)
    assert servie["complot"] == {"etat": "signe", "signes": [{"texte": texte, "date": F.date_de(tick)}], "meneur": None,
                                 "cible": None, "sorte": None, "sorte_nom": None}
    assert servie["affaires"] == []
    nom = monde.famille.personnes[meneur].nom
    assert nom not in _mots(rumeur) + _mots(cas) and K.charger_regles().sortes[sorte].nom not in _mots([trame, alerte])
    # Rien d'autre n'a bougé : ni les pages de chacun, ni les décisions, ni ce qui attend.
    ici, la = _tout_ce_qui_se_sert(monde, lus), _tout_ce_qui_se_sert(_sans_complot(monde), lus)
    assert {nom for nom in ici if ici[nom] != la[nom]} == {"famille", "cour", "alertes"}


@pytest.mark.parametrize("sorte", K.SORTES)
def test_au_soupcon_on_sait_qui_et_contre_qui_pas_quoi(monde, scene, lus, sorte):
    meneur, cible = scene(sorte)
    complot = _poser_un_complot(monde, sorte, meneur, cible, signes=2)
    nom = monde.famille.personnes[meneur].nom
    rumeur, = _trame(monde, lus)["rangees"]
    assert (rumeur["nom"], [c["texte"] for c in rumeur["cases"]]) == (nom, ["contre vous", "2 signes"])
    assert rumeur["vers"] == {"ou": "page", "quoi": "personne", "sujet": meneur}
    assert [x["valeur"] for x in rumeur["bulle"]["lignes"]] == [nom, *(texte for _tick, texte in complot.signes)]
    cas, = _alertes(monde, lus)["complot"]["cas"]
    dernier = complot.signes[-1][1]
    assert cas["dit"] == (f"On parle bas à votre cour : {nom} comploterait contre vous ; dernier signe : "
                          f"{dernier[0].lower()}{dernier[1:]}")
    # La clé ne change pas d'un signe à l'autre.
    essai = copy.deepcopy(monde)
    _poser_un_complot(essai, sorte, meneur, cible, signes=1)
    essai.cour.complots[SAVOIE] = replace(essai.cour.complots[SAVOIE], signes=complot.signes[:1])
    assert _alertes(essai, lus)["complot"]["cas"][0]["cle"] == cas["cle"]
    lue = _cour_servie(monde)["complot"]
    assert (lue["etat"], lue["meneur"], lue["cible"], lue["sorte"], lue["sorte_nom"]) == ("soupcon", meneur, cible, None, None)


def test_un_complot_contre_un_autre_que_vous_le_nomme(monde, scene, lus):
    meneur, _cible = scene(K.TUER)
    autre = _homme(monde, "personne-vise")
    _poser_un_complot(monde, K.TUER, meneur, autre, signes=2)
    rumeur, = _trame(monde, lus)["rangees"]
    assert rumeur["cases"][0]["texte"] == "contre Vise de Savoie"
    assert "comploterait contre Vise de Savoie ; " in _alertes(monde, lus)["complot"]["cas"][0]["dit"]


@pytest.mark.parametrize("signes, nomme", [(0, False), (1, False), (2, True)])
def test_une_mort_par_le_poison_ne_nomme_le_meneur_que_si_le_soupcon_l_avait_nomme(monde, scene, signes, nomme):
    meneur, cible = scene(K.TUER)
    K._finir(monde, _poser_un_complot(monde, K.TUER, meneur, cible, signes=signes, complices=(AMI,)), K.REUSSI, 0.9,
             (("La chance d'une telle affaire", 0.9),))
    affaire, = _cour_servie(monde)["affaires"]
    assert (affaire["sorte"], affaire["issue"], affaire["cible"]) == (K.TUER, K.REUSSI, cible)
    assert affaire["meneur"] == (meneur if nomme else None)
    assert set(affaire["noms"]) == ({meneur, cible} if nomme else {cible})
    assert [affaire[cle] for cle in ("complices", "motifs", "chance", "raisons", "florins", "debut", "reponse")] == [None] * 7
    assert len(affaire["signes"]) == signes


def test_qui_reclame_la_place_se_sait_sans_ses_motifs(monde, scene):
    meneur, cible = scene(K.RECLAMER)
    K._finir(monde, _poser_un_complot(monde, K.RECLAMER, meneur, cible, complices=(AMI,)), K.REUSSI, 0.9, ())
    affaire, = _cour_servie(monde)["affaires"]
    assert (affaire["meneur"], affaire["cible"], affaire["motifs"], affaire["complices"]) == (meneur, cible, None, None)


@pytest.mark.parametrize("issue", K.PRIS)
def test_pris_tout_est_su(monde, scene, issue):
    meneur, cible = scene(K.TUER)
    complot = _poser_un_complot(monde, K.TUER, meneur, cible, signes=1, complices=(AMI,))
    raisons = None if issue == K.DECOUVERT else (("La chance d'une telle affaire", 0.15), ("Ses complices", 0.1))
    K._finir(monde, complot, issue, None if raisons is None else 0.25, raisons)
    servie = _cour_servie(monde)
    affaire, = servie["affaires"]
    regles = K.charger_regles()
    assert (affaire["identifiant"], affaire["sorte"], affaire["nom"], affaire["dit"]) == (
        1, K.TUER, regles.sortes[K.TUER].nom, regles.sortes[K.TUER].dit)
    assert (affaire["issue"], affaire["issue_nom"], affaire["meneur"], affaire["cible"], affaire["complices"]) == (
        issue, regles.issues[issue], meneur, cible, [AMI])
    assert affaire["motifs"] == {cle: complot.motifs[cle] for cle in ("ambitions", "rancune", "complices", "occasions")}
    assert affaire["noms"][AMI] == "Ami de Savoie" and affaire["reponse"] is None and affaire["florins"] == 0
    assert affaire["raisons"] == (None if raisons is None else [{"nom": n, "points": p} for n, p in raisons])
    assert servie["complot"] is None


def test_les_affaires_les_dernieres_d_abord(monde, scene):
    meneur, cible = scene(K.TUER)
    for identifiant in (1, 2):
        monde.ticks_ecoules += MOIS
        K._finir(monde, _poser_un_complot(monde, K.TUER, meneur, cible, identifiant=identifiant), K.ECHOUE, 0.1, ())
    assert [a["identifiant"] for a in _cour_servie(monde)["affaires"]] == [2, 1]


# ---------- La page ----------

def test_un_complot_pris_attend_a_la_page_puis_mene_a_sa_decision(monde, scene, regler, lus):
    meneur, cible = scene(K.TUER)
    K._finir(monde, _poser_un_complot(monde, K.TUER, meneur, cible), K.DECOUVERT)
    rangee, = _trame(monde, lus)["rangees"]
    assert rangee["cases"][0]["texte"] == "preuve faite" and rangee["vers"]["quoi"] == "personne"
    regler(("regles", "naissance_par_mois"), 0)
    E.au_mois(monde)
    rangee, = _trame(monde, lus)["rangees"]
    assert rangee["cases"][0]["texte"] == "à trancher"
    assert rangee["vers"]["ou"] == "decision" and rangee["vers"]["quoi"] in _decisions(monde, lus)


def test_un_ecarte_se_lit_a_la_page_et_a_la_sienne(monde, lus):
    un, deux = _homme(monde, "personne-un"), _femme(monde, "personne-deux")
    _ecarte_de(monde, un, K.ARRETER)
    _ecarte_de(monde, deux)
    rangees = _trame(monde, lus)["rangees"]
    assert [(r["nom"], r["cases"][0]["texte"]) for r in rangees] == [
        ("Deux de Savoie", "loin de la cour"), ("Un de Savoie", "au cachot")]
    assert [(e["personne"], e["comment"], e["jours"]) for e in _cour_servie(monde)["ecartes"]] == [
        (deux, K.ELOIGNER, 1800), (un, K.ARRETER, None)]
    for identifiant, titre, libelle, reviendra in (
            (un, "Au cachot", "Le rappeler", "quand qui l'a fait arrêter ne gouvernera plus"),
            (deux, "Loin de la cour", "La rappeler", "dans 1\xa0800 jours")):
        page = _page(monde, lus, "personne", identifiant)
        section = _section(page, titre)
        assert section["rangees"][-1]["cases"][0]["texte"] == reviendra
        assert [g["libelle"] for g in section["gestes"]] == [libelle]
        assert _section(page, A_FAIRE) is None


def test_qui_s_ecarte_ou_se_rappelle_a_qui(monde, lus):
    un = _homme(monde, "personne-un")
    vassal = F.chef_de(monde, GRUYERE).id
    monde.famille.conseils[SAVOIE] = {"tresorier": {"personne": vassal, "depuis": 0}}
    assert [g["libelle"] for g in _section(_page(monde, lus, "personne", un), A_FAIRE)["gestes"]] == ["Éloigner", "Arrêter"]
    for identifiant in (AMEDEE, vassal):
        assert _section(_page(monde, lus, "personne", identifiant), A_FAIRE) is None
    ecarter = {e["personne"]: e["ecarter"] for e in _cour_servie(monde)["gestes"]}
    assert [(x["comment"], x["nom"], x["droit"], x["preuve"], x["refus"]) for x in ecarter[un]] == [
        (K.ELOIGNER, "Éloigner de la cour", -4, False, None), (K.ARRETER, "Arrêter", -10, False, None)]
    assert all("vassaux" in x["refus"] for x in ecarter[vassal])


def test_l_enquete_dit_ce_qu_elle_coute_et_ce_qui_reste(monde, lus):
    regles = J.charger_regles()
    monde.jauges = {**monde.jauges, SAVOIE: J.etat(monde, SAVOIE, regles) | {"sceau": 40.0}}
    assert _cour_servie(monde)["enquete"] == {"sceau": 15, "jours": 180, "facteur": 2.5, "refus": None, "reste": 0}
    geste, = _trame(monde, lus)["gestes"]
    assert [(x["libelle"], x["valeur"]) for x in geste["bulle"]["lignes"]] == [
        ("Coûte", "15 points de Sceau"), ("Dure", "180 jours"), ("Signes d'un complot", "2,5 fois plus fréquents")]
    monde.cour.enquetes = {SAVOIE: monde.ticks_ecoules + 70}
    assert (_cour_servie(monde)["enquete"]["reste"], _cour_servie(monde)["enquete"]["refus"]) == (70, "une enquête court déjà")


# ---------- Les gestes offerts ----------

@pytest.mark.parametrize("preuve", [False, True])
def test_ce_que_la_cour_offre_le_depot_l_accepte_et_ce_qu_il_annonce_arrive(monde, lus, preuve):
    un, epouse = _homme(monde, "personne-un"), _femme(monde, "personne-epouse")
    _changer(monde, un, conjoints=(epouse,))
    _changer(monde, epouse, conjoints=(un,))
    loin = _homme(monde, "personne-loin")
    _ecarte_de(monde, loin)
    monde.jauges = {**monde.jauges, SAVOIE: J.etat(monde, SAVOIE, J.charger_regles()) | {"sceau": 40.0}}
    _droit(monde, 0)
    if preuve:
        K._finir(monde, _poser_un_complot(monde, K.TUER, un, AMEDEE), K.ECHOUE, 0.1, ())
    pages = [_page(monde, lus), *(_page(monde, lus, "personne", i) for i in (un, epouse, loin, AMEDEE, MARIE))]
    vus, gestes = set(), []
    for page in pages:
        for s in page["sections"]:
            assert _controler(monde, s["rangees"], _gestes(s["rangees"], s["gestes"]), set(_decisions(monde, lus))) is not None
            if s["titre"] in (TRAME, A_FAIRE, "Loin de la cour"):
                gestes += s["gestes"]
    for g in gestes:
        intention = json.loads(g["intention"])
        assert _deposer(monde, g["intention"]) == g["refus"], g
        vus.add(intention["type"])
    assert vus == {"enqueter", "ecarter_un_des_siens", "rappeler_un_des_siens"}
    # Ce qu'écarter annonce est ce qui arrive.
    for g in gestes:
        intention = json.loads(g["intention"])
        if intention.get("personne") != un or g["refus"] is not None:
            continue
        essai = copy.deepcopy(monde)
        avant = J.etat(essai, SAVOIE, J.charger_regles())["droit"]
        recevoir_intention(essai, intention)
        engine._appliquer_intentions(essai)
        annonce = {x["libelle"]: x["valeur"] for x in g["bulle"]["lignes"]}
        assert annonce["Preuve"] == ("vous en avez une" if preuve else "aucune")
        assert annonce["Droit"] == PG.dire_signe(J.etat(essai, SAVOIE, J.charger_regles())["droit"] - avant)
        assert un in essai.cour.ecartes
        for qui, cle in ((un, "Ce qu'il pense de vous"), (epouse, "Epouse de Savoie")):
            laisses = sum(s.points for s in essai.cour.souvenirs.get(qui, {}).get(AMEDEE, ())
                          if s.cause in (C.ELOIGNEMENT, C.ARRESTATION, C.PROCHE_FRAPPE, C.INJUSTICE))
            assert annonce[cle] == PG.dire_signe(laisses), qui


# ---------- Les décisions ----------

def _nombre(texte) -> float:
    return float(texte.replace("−", "-").replace(",", ".").replace(" ", "").replace("\xa0", "").replace("+", ""))


def _annonce(monde, choix) -> tuple:
    """`(jauges, florins, personne → points)` que l'infobulle d'une réponse annonce."""
    regles = J.charger_regles()
    cles = {table[cle]["nom"]: cle for table in (regles.jauges, regles.points) for cle in table}
    noms = {p.nom: i for i, p in monde.famille.personnes.items()}
    jauges, florins, pensees, des_gens = {}, 0, {}, False
    for x in choix["geste"]["bulle"]["lignes"]:
        if x["libelle"] == TITRE_DES_PENSEES:
            des_gens = True
        elif des_gens:
            pensees[noms[x["libelle"]]] = _nombre(x["valeur"])
        elif x["libelle"] == "Florins":
            florins = _nombre(x["valeur"])
        else:
            jauges[cles[x["libelle"]]] = _nombre(x["valeur"])
    return jauges, florins, pensees


def _souvenirs_envers(monde, gouvernant=AMEDEE) -> dict:
    """personne → les points de ce qu'elle retient de qui gouverne."""
    lus = {de: sum(s.points for s in vers.get(gouvernant, ())) for de, vers in monde.cour.souvenirs.items()}
    return {de: points for de, points in lus.items() if points}


def _verifier_chaque_choix(monde, decision) -> int:
    """Chaque réponse, jouée sur une copie, fait ce que son infobulle et ses cases annoncent."""
    regles, faites = J.charger_regles(), 0
    for choix in decision["choix"]:
        if choix["geste"]["refus"] is not None:
            continue
        essai = copy.deepcopy(monde)
        avant, tresor, jauges = _souvenirs_envers(essai), MO.tresor_de(essai, SAVOIE), J.etat(essai, SAVOIE, regles)
        recevoir_intention(essai, json.loads(choix["geste"]["intention"]))
        engine._appliquer_intentions(essai)
        annoncees, florins, pensees = _annonce(monde, choix)
        apres, ensuite = _souvenirs_envers(essai), J.etat(essai, SAVOIE, regles)
        changes = {de: apres.get(de, 0) - avant.get(de, 0) for de in {*avant, *apres}}
        assert {de: round(p) for de, p in changes.items() if round(p)} == {de: round(p) for de, p in pensees.items()}, choix
        for cle in ("concorde", "renom", "droit"):
            assert ensuite[cle] - jauges[cle] == pytest.approx(annoncees.get(cle, 0)), (choix["geste"]["nom"], cle)
        assert MO.tresor_de(essai, SAVOIE) - tresor == pytest.approx(florins, abs=0.5), choix
        cases = [c["texte"] for c in choix["cases"]]
        assert all(f"{monde.famille.personnes[de].prenom} {PG.dire_signe(p)}" in cases for de, p in list(pensees.items())[:3])
        assert essai.cour.evenements == {}
        faites += 1
    return faites


def _controler_la_decision(monde, decisions, decision):
    assert set(decision) == {"cle", "titre", "icone", "ecu", "dit", "jours", "sinon", "rangees", "choix"}
    gestes = [*(c["geste"] for c in decision["choix"]), *_gestes(decision["rangees"])]
    cases = [{"cle": "raison:cases", "icone": None, "ecu": None, "nom": "x", "ton": "normal", "cases": c["cases"],
              "part": None, "bulle": {"titre": "x", "phrase": None, "lignes": []}, "vers": None, "agir": None, "gestes": [],
              "choisie": False, "place": None} for c in decision["choix"]]
    assert _controler(monde, [*decision["rangees"], *cases], gestes, set(decisions))
    assert len({r["cle"] for r in decision["rangees"]}) == len(decision["rangees"])
    assert len({c["geste"]["icone"] for c in decision["choix"]}) == len(decision["choix"])


@pytest.mark.parametrize("sorte, choix", [
    (K.TUER, ["le_gagner", "l_eloigner", "l_arreter"]), (K.RECLAMER, ["le_gagner", "l_eloigner", "l_arreter"]),
    (K.VOLER, ["lui_faire_rendre", "le_renvoyer", "fermer_les_yeux"])])
def test_la_decision_d_un_complot_dit_qui_pourquoi_et_ce_que_chaque_reponse_fait(monde, scene, regler, lus, sorte, choix):
    regler(("sortes", K.VOLER, "des_recettes"), 0.5)
    regler(("sortes", K.VOLER, "signe"), 0)
    meneur, cible = _affaire(monde, scene, regler, sorte)
    # Un proche du meneur, qui s'en souviendra ; le Droit à son neutre laisse voir ce qu'il perd.
    ami = _homme(monde, "personne-proche")
    monde.cour.liens[tuple(sorted((meneur, ami)))] = {"sorte": C.AMITIE, "depuis": 0}
    _droit(monde, 0)
    if sorte == K.VOLER:
        lieu = K.siege_de_la_maison(monde, SAVOIE)
        monde.monnaie.bourses[lieu[0]][lieu[1]] += monde.cour.affaires[-1].complot.florins
    decisions = _decisions(monde, lus)
    attente = monde.cour.evenements[SAVOIE]
    decision = decisions[f"evenement:{attente['identifiant']}:{attente['ouvert']}"]
    _controler_la_decision(monde, decisions, decision)
    rangees = {r["cle"]: r for r in decision["rangees"]}
    assert set(rangees) == {"personne", "autre", "sorte", "ambitions", "rancune", "complices", "occasions"} | (
        {"pris"} if sorte == K.VOLER else set())
    assert rangees["personne"]["vers"]["sujet"] == meneur and rangees["autre"]["vers"]["sujet"] == cible
    cour = C.Lecture(monde, SAVOIE)
    assert rangees["personne"]["cases"][-1]["texte"] == PG.dire_signe(cour.opinion(meneur, AMEDEE))
    rancune = monde.cour.affaires[-1].complot.motifs["rancune"]
    assert [x["libelle"] for x in rangees["rancune"]["bulle"]["lignes"]] == [r["nom"] for r in rancune["raisons"]]
    if sorte == K.VOLER:
        assert rangees["pris"]["cases"][0]["texte"] == MO.dire_florins(monde.cour.affaires[-1].complot.florins)
    assert [json.loads(c["geste"]["intention"])["choix"] for c in decision["choix"]] == choix
    defaut = E.charger_evenements()[attente["identifiant"]]
    assert decision["sinon"] == defaut.choix_de(defaut.par_defaut).nom.replace("{personne}", monde.famille.personnes[meneur].prenom)
    assert _verifier_chaque_choix(monde, decision) == 3


def test_les_signes_vus_se_lisent_a_la_decision(monde, scene, regler, lus):
    meneur, cible = scene(K.TUER)
    complot = _poser_un_complot(monde, K.TUER, meneur, cible, signes=3)
    K._finir(monde, complot, K.DECOUVERT)
    regler(("regles", "naissance_par_mois"), 0)
    E.au_mois(monde)
    decision = _decisions(monde, lus)[f"evenement:complot:{monde.ticks_ecoules}"]
    signes = next(r for r in decision["rangees"] if r["cle"] == "signes")
    assert signes["cases"][0]["texte"] == "3 signes"
    assert [x["valeur"] for x in signes["bulle"]["lignes"]] == [texte for _tick, texte in complot.signes]


def test_une_grace_deja_haute_n_annonce_que_ce_qu_elle_ajoute(monde, scene, regler, lus):
    meneur, _cible = _affaire(monde, scene, regler, K.TUER)
    _droit(monde, 0)
    monde.cour.souvenirs[meneur][AMEDEE] = (C.Souvenir(C.GRACE, 35, monde.ticks_ecoules, monde.ticks_ecoules + 365),)
    decision = _decisions(monde, lus)[f"evenement:complot:{monde.ticks_ecoules}"]
    gagner = decision["choix"][0]
    assert _annonce(monde, gagner)[2][meneur] == 10
    assert _verifier_chaque_choix(monde, decision) == 3


def test_la_decision_d_une_querelle_montre_ce_qu_ils_pensent_l_un_de_l_autre(monde, regler, calme, lus):
    un, autre = _rivaux(monde, regler)
    _penser(monde, un, autre, -60)
    _penser(monde, autre, un, -40)
    decisions = _decisions(monde, lus)
    decision = decisions[f"evenement:querelle:{monde.ticks_ecoules}"]
    _controler_la_decision(monde, decisions, decision)
    assert [r["cle"] for r in decision["rangees"]] == ["personne", "autre", "entre_eux"]
    cour = C.Lecture(monde, SAVOIE)
    assert [c["texte"] for c in decision["rangees"][-1]["cases"]] == [
        PG.dire_signe(cour.opinion(de, vers)) for de, vers in ((un, autre), (autre, un))]
    assert decision["dit"] == (f"{monde.famille.personnes[un].nom} et {monde.famille.personnes[autre].nom} ne se parlent "
                               "plus, et chacun vous demande raison.")
    assert _verifier_chaque_choix(monde, decision) == 3


# ---------- La famine et la cour ensemble ----------

def test_une_famine_et_une_affaire_de_cour_se_servent_ensemble(monde, scene, regler, lus):
    _affaire(monde, scene, regler, K.TUER)
    seule = _servi(E.document_de_l_evenement(monde, SAVOIE))
    assert seule["evenement"]["identifiant"] == "complot" and seule["evenements"] == [seule["evenement"]]
    fiche = next(m for m in monde.maisons if m.id == SAVOIE)
    monde.evenements[SAVOIE] = {"identifiant": "famine", "ouvert": monde.ticks_ecoules, "lieux": [[fiche.cell_id, fiche.rang]]}
    document = _servi(E.document_de_l_evenement(monde, SAVOIE))
    assert document["evenement"]["identifiant"] == "famine" and "autre" not in document["evenement"]
    assert [e["identifiant"] for e in document["evenements"]] == ["famine", "complot"]
    cour = document["evenements"][1]
    assert cour == seule["evenement"]
    noms = {qui: monde.famille.personnes[monde.cour.evenements[SAVOIE][qui]].nom for qui in ("personne", "autre")}
    assert cour["dit"] == f"{noms['personne']} complotait contre {noms['autre']}, et vous en avez la preuve"
    for qui, nom in noms.items():
        assert set(cour[qui]) == {"id", "nom", "age", "competences", "traits"} and cour[qui]["nom"] == nom
    assert [x["florins"] for x in cour["choix"]] == [K.prix_pour_gagner(monde, SAVOIE), None, None]
    assert {f"evenement:famine:{monde.ticks_ecoules}", f"evenement:complot:{monde.ticks_ecoules}"} <= set(_decisions(monde, lus))
    alerte = _alertes(monde, lus)["evenement"]
    assert alerte["nombre"] == 2 and {c["vers"]["quoi"] for c in alerte["cas"]} == {
        f"evenement:famine:{monde.ticks_ecoules}", f"evenement:complot:{monde.ticks_ecoules}"}


def test_la_succession_garde_ses_champs(monde, scene, regler):
    meneur, _cible = scene(K.RECLAMER)
    monde.famille.contestations[SAVOIE] = {"pretendant": meneur, "depuis": monde.ticks_ecoules}
    regler(("regles", "naissance_par_mois"), 0)
    E.au_mois(monde)
    document = _servi(E.document_de_l_evenement(monde, SAVOIE))
    assert set(document) == {"maison", "tick", "date", "evenement", "evenements"}
    evenement = document["evenement"]
    assert set(evenement) == {"identifiant", "nom", "dit", "ouvert", "ouvert_date", "ferme_au_tick", "par_defaut", "lieux",
                              "choix", "personne"}
    assert set(evenement["personne"]) == {"id", "nom", "age", "lien", "competences", "traits"}
    assert all(set(x) == {"id", "nom", "dit", "grenier_kg", "jauges", "modificateurs", "refus", "terre", "florins", "hote"}
               for x in evenement["choix"])


# ---------- Les nouvelles ----------

def test_les_nouvelles_disent_le_complot_pris_et_qui_part_ou_revient(monde, scene, lus):
    meneur, cible = scene(K.TUER)
    K._finir(monde, _poser_un_complot(monde, K.TUER, meneur, cible), K.DECOUVERT)
    K.ecarter(monde, SAVOIE, meneur, K.ARRETER, True)
    K.rappeler(monde, SAVOIE, meneur)
    K.ecarter(monde, SAVOIE, meneur, K.ELOIGNER, True)
    # Chez un vassal suivi, cela se dit ; chez un autre pays, non.
    assert {GRUYERE, FRANCE} <= set(monde.famille.suivies)
    for maison in (GRUYERE, FRANCE):
        K._noter(monde, K.ARRESTATION, maison, F.chef_de(monde, maison).id, noms=[F.chef_de(monde, maison).nom])
    nouvelles = [n for n in A.document_des_alertes(monde, SAVOIE, lus["noms"], lus["pays"])["nouvelles"]
                 if n["sorte"] == "complot"]
    nom, vassal = monde.famille.personnes[meneur].nom, F.chef_de(monde, GRUYERE).nom
    assert sorted(n["dit"] for n in nouvelles) == sorted([
        f"Le complot de {nom} contre {monde.famille.personnes[cible].nom} a été découvert à temps", f"{nom} est arrêtée",
        f"{nom} revient à la cour", f"{nom} est éloignée de la cour", f"{vassal} est arrêté"])
    assert all(n["chez_vous"] and n["nom"] == "À votre cour" for n in nouvelles)
    assert len({n["cle"] for n in nouvelles}) == len(nouvelles)


def test_un_ecarte_n_est_pas_une_alerte(monde, lus):
    _ecarte_de(monde, _homme(monde, "personne-un"))
    assert "complot" not in _alertes(monde, lus)
