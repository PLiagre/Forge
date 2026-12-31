"""Les pages de l'intrigue, la fenêtre d'un agent démasqué, et ce que les alertes en disent (`sim/intrigue_servie.py`).

- Ce qu'une rangée annonce est ce que le geste fera ; ce qu'elle refuse, le dépôt le refuse avec les mêmes mots.
- Ce qu'un pays cache ne s'écrit que si l'on a un homme à sa cour ; ce qu'un autre mène en secret ne se dit jamais.
- La fenêtre offre trois réponses, dit ce que chacune change, et ce qui arrive si l'on se tait.
- Une page tient dans le volet.

La forme des rangées, les mots interdits et les refus lisibles sont à `test_pages.py`.
"""
import copy
import json
import math
from dataclasses import replace

import pytest

from sim import (alertes as A, constants as C, diplomatie as D, famille as F, intentions as I, intrigue as N, intrigue_servie as NS, jauges as J, monnaie as MO,
                 pages as PG, raisons as R)
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_intrigue import (COME, ECOSSE, FORTUNE, TERRE_DE_GENEVE, _au_premier_jour_de, _des_mois, _doter, _placer, _pretendant, _surprise, _vassal, _vider)
from sim.tests.test_vassalite import FRANCE, GENEVE, GRUYERE, JOUR, MILAN, NICE, SALUCES, SAVOIE, _deposer, _jauge
from sim.world import World

LIGNES_AU_PLUS = 24


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    _jauge(monde, "sceau", 200.0)
    _doter(monde, SAVOIE, FORTUNE)
    return monde


@pytest.fixture
def page(monde, lus):
    """`page("intrigue")`, `page("intriguer", MILAN)` : ce que le service rendrait maintenant."""
    return lambda nom, sujet=None, maison=SAVOIE: json.loads(json.dumps(PG.document_de_la_page(monde, maison, nom, sujet, **lus)))


@pytest.fixture(autouse=True)
def surpris(monkeypatch):
    """Rien n'est découvert, sauf `surpris(True)`."""
    def regler(toujours):
        monkeypatch.setattr(N, "_surpris", lambda monde, risque, *cles: toujours)
    regler(False)
    return regler


def _section(page, titre):
    return next((s for s in page["sections"] if s["titre"] == titre), None)


def _rangee(page, cle):
    return next(r for s in page["sections"] for r in s["rangees"] if r["cle"] == cle)


def _textes(rangee) -> list:
    return [c["texte"] for c in rangee["cases"]]


def _lignes(bulle) -> dict:
    return {l["libelle"]: l["valeur"] for l in bulle["lignes"]}


def _cliquer(monde, geste) -> None:
    assert geste["refus"] is None, geste["refus"]
    _deposer(monde, json.loads(geste["intention"]))


# --- Contre un pays -----------------------------------------------------------------------------------------

def test_ce_que_la_page_annonce_d_une_intrigue_est_ce_qui_arrive(monde, page):
    """Le Sceau, les florins, la date et le risque : ceux de l'infobulle sont ceux que l'affaire porte."""
    for sorte, cible, cle in ((N.HOMME, MILAN, "homme"), (N.DROIT, GENEVE, f"terre:{TERRE_DE_GENEVE}"), (N.BROUILLE, FRANCE, f"allie:{ECOSSE}"),
                              (N.MECONTENT, MILAN, f"vassal:{_vassal(monde)}"), (N.PRETENDANT, GENEVE, f"pretendant:{_pretendant(monde)}")):
        if N.charger_regles().sortes[sorte].un_homme:
            _placer(monde, cible)
        rangee = _rangee(page("intriguer", cible), cle)
        dit, sceau = _lignes(rangee["agir"]["bulle"]), J.etat(monde, SAVOIE, J.charger_regles())["sceau"]
        assert rangee["agir"]["engage"] and rangee["bulle"] == rangee["agir"]["bulle"]
        _cliquer(monde, rangee["agir"])
        affaire = N.affaire_de(monde, SAVOIE)
        assert (affaire.sorte, affaire.cible) == (sorte, cible)
        mois = (affaire.fin - affaire.debut) / C.FENETRE_FLUX_TICKS
        assert dit["Coûte"] == f"{round(sceau - J.etat(monde, SAVOIE, J.charger_regles())['sceau'])} points de Sceau"
        assert dit["Florins par mois"] == PG.dire_signe(-affaire.florins) and dit["Dure"] == f"{math.ceil(mois)} mois"
        assert dit["Découvert avant la fin"] == f"{round(100 * (1 - (1 - affaire.risque) ** math.ceil(mois)))} %"
        N.abandonner(monde, SAVOIE)
        monde.intrigues.hommes = {}


def test_la_page_dit_ce_qu_il_en_couterait_d_etre_decouvert(monde, page, surpris):
    """L'opinion, le Renom et la raison de guerre annoncés sont ceux que la découverte donne ; un simple espion coûte moins."""
    droit, homme = (_lignes(_rangee(page("intriguer", GENEVE), cle)["agir"]["bulle"]) for cle in (f"terre:{TERRE_DE_GENEVE}", "homme"))
    assert "Votre Renom" not in homme and "Une raison de vous attaquer" not in homme
    opinion, renom = D.Lecture(monde).opinion(GENEVE, SAVOIE), J.etat(monde, SAVOIE, J.charger_regles())["renom"]
    _cliquer(monde, _rangee(page("intriguer", GENEVE), f"terre:{TERRE_DE_GENEVE}")["agir"])
    surpris(True)
    _des_mois(monde)
    assert droit["Votre Renom"] == PG.dire_signe(J.etat(monde, SAVOIE, J.charger_regles())["renom"] - renom)
    souvenir = next(s for s in monde.souvenirs if (s.de, s.vers, s.regle) == (GENEVE, SAVOIE, D.INTRIGUE_DECOUVERTE))
    assert droit["Alors, son opinion de vous"] == PG.dire_signe(souvenir.points) and D.Lecture(monde).opinion(GENEVE, SAVOIE) < opinion + souvenir.points / 2
    offense = next(r for r in monde.revendications if N.est_une_offense(r))
    assert (offense.maison, offense.cible) == (GENEVE, SAVOIE) and droit["Une raison de vous attaquer"] == f"{N.charger_regles().decouverte['offense_annees']} ans"


def test_ce_que_la_page_refuse_le_depot_le_refuse_avec_les_memes_mots(monde, page):
    N.commencer(monde, SAVOIE, N.DROIT, GENEVE, TERRE_DE_GENEVE)
    _placer(monde, MILAN)
    lus = [(r["agir"]["refus"], json.loads(r["agir"]["intention"])) for cible in (MILAN, FRANCE, GENEVE)
           for s in page("intriguer", cible)["sections"] for r in s["rangees"] if r["agir"]]
    assert len(lus) > 8 and all(refus for refus, _intention in lus)
    for refus, intention in lus:
        with pytest.raises(I.IntentionRefusee) as leve:
            I.recevoir_intention(monde, intention)
        assert refus in str(leve.value)
    # Celui que l'hommage lie ne s'intrigue pas : la page le dit d'une phrase, sans rien offrir.
    liee = page("intriguer", "grande-27", FRANCE)
    assert [(s["vide"], s["rangees"]) for s in liee["sections"]] == [("L'hommage vous lie à ce pays.", [])]


def test_les_secrets_d_un_pays_ne_se_lisent_qu_avec_un_homme_a_sa_cour(monde, page):
    N.commencer(monde, MILAN, N.HOMME, SAVOIE, None)
    sans = page("intriguer", MILAN)
    dites = json.dumps(sans, ensure_ascii=False)
    assert "contre vous" not in dites and MO.dire_florins(MO.tresor_de(monde, MILAN)) not in dites
    assert [r["cle"] for r in _section(sans, "À sa cour")["rangees"]] == ["homme"]
    assert _section(sans, "Soutenir un vassal")["rangees"][0]["agir"]["refus"] == "il vous faut d'abord un homme à cette cour"
    _placer(monde, MILAN)
    avec = page("intriguer", MILAN)
    assert _textes(_rangee(avec, "tresor")) == [MO.dire_florins(MO.tresor_de(monde, MILAN))]
    assert (_rangee(avec, "secret")["nom"], _textes(_rangee(avec, "secret"))) == ("Un homme à leur cour", ["contre vous"]) or _textes(_rangee(avec, "secret")) == ["contre vous"]
    lecture = D.Lecture(monde)
    assert _textes(_rangee(avec, "grondent"))[0].endswith(f" sur {len(lecture.vassaux(MILAN))}")
    # À une autre cour, on n'en sait toujours rien.
    assert "tresor" not in [r["cle"] for s in page("intriguer", FRANCE)["sections"] for r in s["rangees"]]


def test_l_homme_en_place_ecrit_qui_son_prince_attaquera(monde, page):
    """Il voit venir la guerre avant qu'elle ne soit déclarée : la proie est celle que l'IA de ce pays ne se retient plus d'attaquer."""
    from sim.diplomatie_ia import retenues
    lecture = D.Lecture(monde)
    prets = {m: [p for p in lecture.pays if p != m and not lecture.lies(m, p) and lecture.raison_de_guerre(m, p) is not None
                 and not retenues(lecture, m, p, lecture.raison_de_guerre(m, p))] for m in lecture.pays if m != SAVOIE and N.refus_d_une_cible(lecture, SAVOIE, m) is None}
    guerrier, paisible = next(m for m, proies in prets.items() if proies), next(m for m, proies in prets.items() if not proies)
    for cible in (guerrier, paisible):
        _placer(monde, cible)
        texte, = _textes(_rangee(page("intriguer", cible), "proies"))
        assert texte == "personne" if cible == paisible else len(texte.split(", ")) == min(3, len(prets[cible])), (cible, texte)


def test_un_pays_sans_objet_n_offre_pas_la_ligne(monde, page):
    """Ni allié, ni vassal, ni terre voisine : la section ne s'écrit pas."""
    titres = {cible: [s["titre"] for s in page("intriguer", cible)["sections"]] for cible in (MILAN, GENEVE, ECOSSE)}
    assert "Un droit sur une terre" not in titres[ECOSSE] and "Le brouiller avec un allié" in titres[ECOSSE]
    assert "Soutenir un prétendant" in titres[GENEVE] and "Le brouiller avec un allié" not in titres[GENEVE]


# --- Les siennes -----------------------------------------------------------------------------------------------

def test_la_page_dit_l_intrigue_en_cours_ses_hommes_et_ses_droits(monde, page, surpris):
    assert _section(page("intrigue"), "Votre intrigue")["vide"] == "Vous n'en menez aucune."
    N.commencer(monde, SAVOIE, N.DROIT, GENEVE, TERRE_DE_GENEVE)
    affaire = N.affaire_de(monde, SAVOIE)
    _placer(monde, MILAN)
    _placer(monde, FRANCE, florins=0, risque=0, fin=JOUR + 1000)
    _des_mois(monde, 5)
    lue = page("intrigue")
    en_cours, contre = _section(lue, "Votre intrigue")["rangees"]
    restent = math.ceil((affaire.fin - monde.ticks_ecoules) / 30)
    assert en_cours["part"] == pytest.approx(5 * 30 / (affaire.fin - affaire.debut)) and _textes(en_cours) == [f"{restent} mois", PG.dire_signe(-affaire.florins)]
    assert _lignes(en_cours["bulle"])["Aboutit le"] == PG.dire_date(affaire.fin)
    assert _textes(contre)[1] == f"{round(100 * (1 - (1 - affaire.risque) ** restent))} %"
    hommes = {r["cle"]: _textes(r) for r in _section(lue, "Vos hommes")["rangees"]}
    assert hommes == {f"homme:{FRANCE}": ["agent retourné"], f"homme:{MILAN}": ["5 %", "−20"]}
    # On rappelle l'un, on renonce à l'autre, d'un clic.
    _cliquer(monde, _rangee(lue, f"homme:{MILAN}")["gestes"][0])
    _cliquer(monde, en_cours["gestes"][0])
    assert set(N.hommes_de(monde, SAVOIE)) == {FRANCE} and N.affaire_de(monde, SAVOIE) is None
    # Un droit forgé dit son terme ; ceux de l'histoire n'en ont pas.
    N._ajouter_une_revendication(monde, SAVOIE, GENEVE, R.REGLE_REVENDICATION, "Une charte.", "Droit retrouvé", TERRE_DE_GENEVE)
    droits = {r["nom"]: _textes(r) for r in _section(page("intrigue"), "Vos raisons de guerre")["rangees"]}
    assert droits["Comté de Genève"] == ["Bourg-en-Bresse", f"jusqu'en {1400 + N.charger_regles().sortes[N.DROIT].annees}"]
    assert all(textes[1] == "sans terme" for nom, textes in droits.items() if nom != "Comté de Genève") and len(droits) > 1


def test_la_page_nomme_ceux_qui_ont_une_raison_contre_soi(monde, page):
    assert _section(page("intrigue"), "Qui vous a surpris") is None
    N._decouvrir(monde, SAVOIE, N.Affaire(N.DROIT, SALUCES, 0, JOUR, 50, 0.01, 10447))
    (rangee,) = _section(page("intrigue"), "Qui vous a surpris")["rangees"]
    assert rangee["nom"] == "Marquisat de Saluces" and _textes(rangee) == ["Intrigue", f"jusqu'en {1400 + N.charger_regles().decouverte['offense_annees']}"]


def test_ou_intriguer_commence_par_ses_hommes_puis_par_ceux_qui_menacent(monde, page):
    _placer(monde, "institution-13")
    cles = [r["cle"].partition(":")[2] for r in _section(page("intrigue"), "Où intriguer")["rangees"]]
    lecture = D.Lecture(monde)
    menaces = set(lecture.menaces(SAVOIE))
    ordre = [(m != "institution-13", m not in menaces, lecture.opinion(m, SAVOIE)) for m in cles]
    assert cles[0] == "institution-13" and ordre == sorted(ordre) and 5 < len(cles) <= 10 and SAVOIE not in cles


def test_les_pages_tiennent_dans_le_volet(monde, page):
    """La page la plus pleine : une intrigue en cours, tous ses hommes, six droits, deux offenses ; et celle de chaque pays."""
    N.commencer(monde, SAVOIE, N.DROIT, GENEVE, TERRE_DE_GENEVE)
    for cible in (MILAN, FRANCE, SALUCES):
        _placer(monde, cible)
    for cible in (SALUCES, "grande-73"):
        N._decouvrir(monde, SAVOIE, N.Affaire(N.MECONTENT, cible, 0, JOUR, 50, 0.01))
    lignes = {None: page("intrigue")} | {cible: page("intriguer", cible) for cible in D.Lecture(monde).pays if cible != SAVOIE}
    hautes = {cible: sum(len(s["rangees"]) + (s["titre"] is not None) + (s["vide"] is not None) for s in lue["sections"]) for cible, lue in lignes.items()}
    assert len(hautes) > 100 and max(hautes.values()) <= LIGNES_AU_PLUS + 2 and hautes[None] <= LIGNES_AU_PLUS, sorted(hautes.items(), key=lambda x: -x[1])[:4]


# --- La fenêtre -----------------------------------------------------------------------------------------------------

def _fenetre(monde, lus, maison=SAVOIE):
    document = json.loads(json.dumps(PG.document_des_decisions(monde, maison, **lus)))
    return next((d for d in document["decisions"] if d["cle"].startswith("intrigue:")), None)


def test_un_agent_demasque_ouvre_une_fenetre_a_trois_reponses(monde, lus):
    assert _fenetre(monde, lus) is None
    _doter(monde, GENEVE, 8_000)
    trouvee = _surprise(monde, GENEVE, N.MECONTENT)
    monde.intrigues.decouvertes = [replace(trouvee, sujet=NICE)]
    lue = _fenetre(monde, lus)
    jours = N.charger_regles().decouverte["jours_pour_repondre"]
    assert (lue["titre"], lue["jours"], lue["sinon"]) == ("Un agent démasqué", jours, "Le dénoncer") and lue["dit"] == "Un agent du comté de Genève portait des florins au seigneur de Nice."
    assert [c["geste"]["libelle"] for c in lue["choix"]] == ["Le dénoncer", "Exiger réparation", "Retourner l'agent"] and lue["sinon"] == lue["choix"][0]["geste"]["libelle"]
    # Chaque réponse fait ce que son bouton annonce.
    regles = N.charger_regles().decouverte
    denoncer, reparation, retourner = (copy.deepcopy(monde) for _ in range(3))
    renom, tresor, sceau = J.etat(monde, GENEVE, J.charger_regles())["renom"], MO.tresor_de(monde, GENEVE), J.etat(monde, SAVOIE, J.charger_regles())["sceau"]
    for ici, choix in zip((denoncer, reparation, retourner), lue["choix"]):
        _cliquer(ici, choix["geste"])
        assert _fenetre(ici, lus) is None
    textes = [[c["texte"] for c in choix["cases"]] for choix in lue["choix"]]
    assert textes[0] == [f"son Renom {PG.dire_signe(J.etat(denoncer, GENEVE, J.charger_regles())['renom'] - renom)}"]
    assert textes[1] == [PG.dire_signe(tresor - MO.tresor_de(reparation, GENEVE))]
    assert textes[2] == [PG.dire_signe(J.etat(retourner, SAVOIE, J.charger_regles())["sceau"] - sceau)] == [PG.dire_signe(-regles["retourne_sceau"])]


@pytest.mark.parametrize("sorte, cell_id, sujet, dit", [
    (N.DROIT, 10433, None, "Un clerc de Milan falsifiait une charte sur Chambéry."), (N.BROUILLE, None, "grande-27", "Un agent de Milan vous brouillait avec la Bourgogne."),
    (N.MECONTENT, None, GRUYERE, "Un agent de Milan portait des florins à Gruyère."), (N.PRETENDANT, None, "personne-bonne-savoie", "Un agent de Milan promettait votre place à Bonne de Savoie."),
])
def test_la_fenetre_dit_ce_que_l_agent_faisait(monde, lus, sorte, cell_id, sujet, dit):
    N._decouvrir(monde, MILAN, N.Affaire(sorte, SAVOIE, 0, JOUR, 50, 0.01, cell_id, sujet))
    assert _fenetre(monde, lus)["dit"].replace("du duché de Milan", "de Milan") == dit


# --- Les alertes et les nouvelles -----------------------------------------------------------------------------------

def _alertes(monde, lus, maison=SAVOIE):
    return json.loads(json.dumps(A.document_des_alertes(monde, maison, lus["noms"])))


def _dites(monde, lus, sorte, maison=SAVOIE) -> list:
    return [c["dit"] for a in _alertes(monde, lus, maison)["alertes"] if a["sorte"] == sorte for c in a["cas"]]


def test_une_intrigue_finie_se_dit_un_mois_et_mene_a_la_page_du_pays(monde, lus):
    affaire = N.commencer(monde, SAVOIE, N.DROIT, GENEVE, TERRE_DE_GENEVE) or N.affaire_de(monde, SAVOIE)
    _des_mois(monde, (affaire.fin - affaire.debut) // 30)
    (cas,) = next(a for a in _alertes(monde, lus)["alertes"] if a["sorte"] == "intrigue")["cas"]
    assert cas["dit"] == "Vos juristes ont trouvé un droit sur Bourg-en-Bresse" and (cas["vers"]["quoi"], cas["vers"]["sujet"]) == ("intriguer", GENEVE)
    monde.ticks_ecoules += A.charger_regles().jours[A.INTRIGUE]
    assert _dites(monde, lus, "intrigue") == []


def test_une_decouverte_attend_sa_reponse_et_se_dit_des_deux_cotes(monde, lus, surpris):
    N.commencer(monde, SAVOIE, N.DROIT, GENEVE, TERRE_DE_GENEVE)
    surpris(True)
    _des_mois(monde)
    assert _dites(monde, lus, "agent") == ["Votre intrigue contre le comté de Genève est découverte"]
    chez_eux = [c for a in _alertes(monde, lus, GENEVE)["alertes"] if a["sorte"] == "evenement" for c in a["cas"]]
    assert [c["dit"] for c in chez_eux] == ["Un agent de la Savoie est démasqué chez vous : 40 jours pour décider"] and chez_eux[0]["vers"]["ou"] == PG.UNE_DECISION
    N.repondre(monde, GENEVE, SAVOIE, N.DENONCER)
    assert not [c for a in _alertes(monde, lus, GENEVE)["alertes"] if a["sorte"] == "evenement" for c in a["cas"]]


def test_un_tresor_qui_ne_porte_plus_l_intrigue_et_un_droit_qui_s_eteint_se_disent(monde, lus):
    N.commencer(monde, SAVOIE, N.DROIT, GENEVE, TERRE_DE_GENEVE)
    assert _dites(monde, lus, "intrigue") == []
    _vider(monde, SAVOIE)
    assert _dites(monde, lus, "intrigue") == [f"Votre intrigue contre le comté de Genève attend {MO.dire_florins(N.affaire_de(monde, SAVOIE).florins)}"]
    N.abandonner(monde, SAVOIE)
    N._ajouter_une_revendication(monde, SAVOIE, GENEVE, R.REGLE_REVENDICATION, "Une charte.", "Droit retrouvé", TERRE_DE_GENEVE)
    annees = N.charger_regles().sortes[N.DROIT].annees
    for annee, voulues in ((1400 + annees - 1, []), (1400 + annees, ["Votre droit sur Bourg-en-Bresse s'éteint à la fin de l'année"])):
        _au_premier_jour_de(monde, annee)
        assert _dites(monde, lus, "intrigue") == voulues


def test_les_nouvelles_taisent_le_secret_des_autres_et_disent_ce_qui_est_public(monde, lus):
    """Un droit retrouvé et une intrigue dénoncée se savent partout ; un homme en place ou une brouille, jamais."""
    fait = {"tick": JOUR - 3, "maison": MILAN, "cible": "institution-13", "issue": N.REUSSIE}
    monde.intrigues.faits = [fait | {"sorte": N.HOMME}, fait | {"sorte": N.BROUILLE, "sujet": FRANCE}, fait | {"sorte": N.DROIT, "cell_id": COME}]
    denoncee = N.Decouverte(JOUR - 5, FRANCE, MILAN, N.DROIT, COME, None, N.DENONCER, JOUR - 2)
    monde.intrigues.decouvertes = [denoncee, replace(denoncee, tick=JOUR - 6, reponse=N.RETOURNER, repondue=JOUR - 4), replace(denoncee, victime=GENEVE, reponse=None, repondue=None)]

    def nouvelles(maison):
        return [n["dit"] for n in _alertes(monde, lus, maison)["nouvelles"] if n["sorte"] in ("agent", "intrigue")]

    assert nouvelles(SAVOIE) == ["La France dénonce une intrigue de Milan", "Milan retrouve un droit sur Côme"]
    assert sorted(nouvelles(MILAN)) == ["Venise et la France se brouillent", "Vos juristes ont trouvé un droit sur Côme", "Votre homme est en place à la cour de Venise"]
    # Un agent pris à Chambéry, la Savoie le sait avant de l'avoir dénoncé.
    monde.intrigues.decouvertes = [replace(denoncee, victime=SAVOIE, reponse=None, repondue=None)]
    assert "Un agent de Milan est démasqué chez vous" in nouvelles(SAVOIE) and "Un agent de Milan est démasqué chez vous" not in nouvelles(FRANCE)


def test_un_monde_sans_intrigues_le_dit(depart, lus):
    monde = copy.deepcopy(depart)
    del monde.intrigues
    lue = PG.document_de_la_page(monde, SAVOIE, NS.INTRIGUE, None, **lus)
    assert [s["vide"] for s in lue["sections"]] == ["Ce monde n'a pas d'intrigues."] and _fenetre(monde, lus) is None and _dites(monde, lus, "intrigue") == []
