"""Les pages de l'Empire et de l'Église, leurs fenêtres, et ce que les alertes en disent (`sim/empire_servi.py`).

- Ce qu'une ligne annonce est ce que le geste fera ; ce qu'elle refuse, le dépôt le refuse avec les mêmes mots.
- Les voix du jour sont celles du vote si rien ne change ; un changement de pape gagne ou perd l'opinion annoncée.
- Une fenêtre se pose une fois, à qui a son mot à dire, et se tait dès qu'il l'a dit.
- Une page tient dans le volet, même quand tout arrive.

La forme des rangées, les mots interdits et les refus lisibles sont à `test_pages.py`.
"""
import copy
import json

import pytest

import sim.constants as c
from sim import (alertes as A, diplomatie as D, empire as E, empire_servi as ES, engine, famille as F, gages as GA, intentions as I, jauges as J, monnaie as MO, ordres as O,
                 pages as PG, papes as P, vassalite as V)
from sim.model import ecrire_maitre
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_empire import (AUTRICHE, BAVIERE, BOHEME, PALATINAT, REGLES, SAXE, SUISSES, _aimer, _elever, _prete, _un_homme_fait, _vacance)
from sim.tests.test_intrigue import _doter, _vider
from sim.tests.test_intrigue_servie import LIGNES_AU_PLUS, _lignes, _rangee, _section, _textes
from sim.tests.test_papes import PISE, SION, _colere
from sim.tests.test_vassalite import BOURGOGNE, FRANCE, GENEVE, GRUYERE, JOUR, MILAN, SALUCES, SAVOIE, _deposer, _jauge
from sim.world import World

AN = c.CALENDAR_DAYS_PER_YEAR


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


@pytest.fixture
def monde(depart):
    """La Savoie en paix, riche en pièces et en points, au soixantième jour."""
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = JOUR
    J.avant_le_tick(monde)
    _jauge(monde, "sceau", 300.0)
    _doter(monde, SAVOIE, 80_000)
    return monde


@pytest.fixture
def page(monde, lus):
    """`page("empire")` : ce que le service rendrait maintenant."""
    return lambda nom, maison=SAVOIE, sujet=None: json.loads(json.dumps(PG.document_de_la_page(monde, maison, nom, sujet, **lus)))


@pytest.fixture
def decisions(monde, lus):
    return lambda maison=SAVOIE: {d["cle"]: d for d in json.loads(json.dumps(PG.document_des_decisions(monde, maison, **lus)))["decisions"]}


@pytest.fixture
def alertes(monde, lus):
    def lire(maison=SAVOIE):
        servies = A.document_des_alertes(monde, maison, lus["noms"], lus["pays"])
        return {a["sorte"]: a["cas"] for a in servies["alertes"]}, [n for n in servies["nouvelles"] if n["tick"] > 0]
    return lire


def _cliquer(monde, geste) -> None:
    assert geste["refus"] is None, geste["refus"]
    _deposer(monde, json.loads(geste["intention"]))


def _etat(monde, maison=SAVOIE) -> dict:
    return J.etat(monde, maison, J.charger_regles())


def _nombre(texte) -> float:
    return float(texte.split(" florins")[0].split(" points")[0].replace("−", "-").replace(",", ".").replace("\u202f", "").replace("\xa0", "").replace("+", ""))


def _geneve_au_pays(monde) -> None:
    for lieu in monde.cells[10434].lieux:
        if lieu.maitre == GENEVE:
            ecrire_maitre(lieu, SAVOIE)


def _duche_a_portee(monde) -> None:
    """Tout y est pour devenir duc, et l'empereur le veut bien."""
    _geneve_au_pays(monde)
    _prete(monde)
    _aimer(monde, BOHEME, SAVOIE, 60)


# --- Le titre -----------------------------------------------------------------------------------------------

def test_la_page_dit_ce_qui_manque_au_titre_et_ne_l_arrondit_jamais_au_dessus(monde, page):
    """Chaque condition est celle du dépôt ; à un cheveu du compte, elle ne se dit pas remplie."""
    voulus = REGLES.demandes[E.DUC]
    _jauge(monde, E.DROIT, voulus[E.DROIT] - 0.1)
    lues = {cle: (_nombre(cases[0]["texte"]), cases[0]["ton"], _nombre(cases[1]["texte"].removeprefix("sur "))) for cle, cases in (
        (r["cle"], r["cases"]) for r in _section(page("empire"), "Devenir duc")["rangees"][:4])}
    assert list(lues) == [cle for cle, _tenu, _voulu in E.conditions(D.Lecture(monde), SAVOIE, E.DUC)]
    assert lues[E.DROIT] == (voulus[E.DROIT] - 1, PG.MAUVAIS, voulus[E.DROIT]) and lues[E.PROVINCES] == (3, PG.BON, 3) and lues[E.HABITANTS][1] == PG.MAUVAIS
    assert _rangee(page("empire"), "titre")["nom"] == "Comte"


def test_un_renom_negatif_se_lit_avec_le_signe_moins(monde, page):
    _jauge(monde, E.RENOM, -5.2)
    renom = next(r for r in _section(page("empire"), "Devenir duc")["rangees"] if r["cle"] == E.RENOM)
    assert renom["cases"][0]["texte"] == "−6" and renom["part"] == 0
    assert [l["valeur"] for l in renom["bulle"]["lignes"]] == ["−6", str(REGLES.demandes[E.DUC][E.RENOM])]


def test_devenir_duc_coute_et_change_ce_que_la_page_annonce(monde, page, alertes):
    _duche_a_portee(monde)
    lue = page("empire")
    (bouton,) = _section(lue, "Devenir duc")["gestes"]
    accorde, annonce = _rangee(lue, "accorde"), _lignes(bouton["bulle"])
    assert bouton["engage"] and accorde["nom"] == "Bohême" and _textes(accorde) == ["l'accorde", "accepterait"] and _lignes(accorde["bulle"])["Total"].startswith("+")
    assert [(c["dit"], c["vers"]["quoi"]) for c in alertes()[0]["titre"]] == [("Tout y est pour devenir duc", ES.EMPIRE)]
    avant, tresor, opinion = _etat(monde), MO.tresor_de(monde, SAVOIE), D.Lecture(monde).opinion(SALUCES, SAVOIE)
    _cliquer(monde, bouton)
    assert _etat(monde)["sceau"] - avant["sceau"] == pytest.approx(-_nombre(annonce["Coûte"])) and "titre" not in alertes()[0]
    # Bohême répond le jour suivant : la demande part, puis l'empereur l'accorde.
    (demande,) = [d for d in monde.demandes if d.sorte == E.TITRE]
    assert demande.a == BOHEME and demande.titre["florins"] == _nombre(annonce["À qui l'accorde"])
    _deposer(monde, {"type": "repondre_a_une_demande", "maison": BOHEME, "demande": demande.identifiant, "accepte": True})
    apres = _etat(monde)
    assert [apres[cle] - avant[cle] for cle in (E.RENOM, E.DROIT)] == pytest.approx([_nombre(annonce["Renom"]), _nombre(annonce["Droit"])])
    assert tresor - MO.tresor_de(monde, SAVOIE) == pytest.approx(_nombre(annonce["À qui l'accorde"]))
    assert D.Lecture(monde).opinion(SALUCES, SAVOIE) - opinion == pytest.approx(0 if E.degre(monde, SALUCES) >= 2 else _nombre(annonce["Opinion des voisins dépassés"]), abs=3)
    lue = page("empire")
    assert _rangee(lue, "titre")["nom"] == "Duc" and _section(lue, "Devenir roi") and _section(lue, "Devenir duc") is None
    assert _lignes(_rangee(lue, "titre")["bulle"])["Renom par mois"] == annonce["Renom par mois"]
    (cas,), nouvelles = alertes()[0]["titre"], alertes()[1]
    chef = F.chef_de(monde, SAVOIE).nom
    assert cas["dit"] == nouvelles[0]["dit"] == f"La Savoie : {chef} devient duc" and nouvelles[0]["chez_vous"]


def test_l_empereur_qui_refuserait_et_le_trone_vide_se_lisent_avant_de_demander(monde, page):
    _geneve_au_pays(monde)
    _prete(monde)
    _aimer(monde, BOHEME, SAVOIE, -20)
    accorde = _rangee(page("empire"), "accorde")
    assert accorde["cases"][-1] == {"icone": None, "texte": "refuserait", "ton": PG.MAUVAIS} and _lignes(accorde["bulle"])["Total"].startswith("−")
    _vacance(monde)
    lue = page("empire")
    assert _rangee(lue, "accorde")["nom"] == "Le trône de l'Empire est vide" and _section(lue, "Devenir duc")["gestes"][0]["refus"] == "le trône de l'Empire est vide"
    assert _rangee(lue, "vide")["nom"] == "Le trône est vide"


def test_un_pays_que_seul_un_pape_eleve_lit_ce_que_son_clerge_en_dit(monde, page):
    """Milan à la couronne de fer, l'empereur chez lui : reste le pape de Rome."""
    monde.empire.empereur = MILAN
    accorde = _rangee(page("empire", MILAN), "accorde")
    loyaute, voulue = D.Lecture(monde).loyaute(MILAN, P.CLERGE), REGLES.reponse["loyaute_du_clerge"]
    assert accorde["nom"] == "Le pape de Rome" and _lignes(accorde["bulle"]) == {"Votre clergé vous estime": PG.dire_signe(loyaute), "Il faut": PG.dire_signe(voulue)}
    assert _textes(accorde)[-1] == ("accepterait" if loyaute >= voulue else "refuserait")


def test_un_titre_demande_au_pays_verse_ce_que_la_fenetre_annonce(monde, decisions, alertes, page):
    """La Savoie porte la couronne : la Bavière est duché, le comte de Wurtemberg veut l'être."""
    WURTEMBERG = "seigneurie-2"
    monde.empire.empereur, monde.empire.personne = SAVOIE, F.chef_de(monde, SAVOIE).id
    _doter(monde, WURTEMBERG, 50_000)
    monde.demandes = [*monde.demandes, D.Demande(40, E.TITRE, WURTEMBERG, SAVOIE, JOUR - 2, titre={"titre": E.DUC, "florins": 9000})]
    decision, (cas,) = decisions()["demande:40"], alertes()[0]["titre"]
    assert "le titre de duc, contre 9\xa0000 florins" in decision["dit"] and decision["jours"] == REGLES.reponse["jours_pour_repondre"] - 2 and decision["sinon"] is None
    assert "vous demande le titre de duc pour 9\xa0000 florins" in cas["dit"] and cas["vers"] == {"ou": "decision", "quoi": "demande:40", "sujet": None}
    assert [r["cases"][0]["texte"] for r in _section(page("affaires"), "À répondre")["rangees"]] == ["titre demandé"]
    for choix, titre, regle in ((0, E.DUC, D.TITRE_ACCORDE), (1, None, D.TITRE_REFUSE)):
        essai = copy.deepcopy(monde)
        reponse, opinion = decision["choix"][choix], D.Lecture(essai).opinion(WURTEMBERG, SAVOIE)
        _cliquer(essai, reponse["geste"])
        assert essai.empire.titres.get(WURTEMBERG) == (titre or monde.empire.titres.get(WURTEMBERG))
        assert D.Lecture(essai).opinion(WURTEMBERG, SAVOIE) - opinion == pytest.approx(_nombre(reponse["cases"][-1]["texte"]), abs=0.6) and any(s.regle == regle for s in essai.souvenirs)
        # L'or voyage : il part du trésor de l'un, et sera compté à l'autre.
        parti = MO.tresor_de(monde, WURTEMBERG) - MO.tresor_de(essai, WURTEMBERG)
        assert parti == pytest.approx(MO.en_route_vers(essai, SAVOIE, MO.HONNEURS)) == pytest.approx(9000 if titre else 0)


# --- L'empereur et l'élection --------------------------------------------------------------------------------------

def test_les_voix_du_jour_sont_celles_du_vote(monde, page):
    """La page le dit avant le vote ; le jour venu, si rien n'a changé, les électeurs votent ainsi."""
    for maison in (AUTRICHE, PALATINAT, SAXE):
        _un_homme_fait(monde, maison)
    _vacance(monde, AUTRICHE, PALATINAT, SAXE, vote=JOUR + 1)
    lue = page("empire")
    election, electeurs = _section(lue, "L'élection"), _section(lue, "Les électeurs")["rangees"]
    voix = {r["cle"].removeprefix("candidat:"): _nombre(r["cases"][0]["texte"].removesuffix(" voix")) for r in election["rangees"]}
    votes = [r["cases"][0]["texte"] for r in electeurs]
    assert len(electeurs) == 7 and sum(voix.values()) == sum(v != "personne" for v in votes) >= 4 and election["droite"] == f"vote le {PG.dire_date(JOUR + 1)}"
    assert all("Voteraient pour lui" in [l["libelle"] for l in r["bulle"]["lignes"]] for r in election["rangees"] if voix[r["cle"].removeprefix("candidat:")])
    monde.ticks_ecoules += 1
    E.avancer(monde)
    premier, siennes = max(voix.items(), key=lambda v: v[1])
    if siennes >= E.voix_pour_elire(D.Lecture(monde)):
        assert (E.empereur_de(monde), monde.empire.faits[-1]["voix"]) == (premier, siennes)
        assert _section(page("empire"), "L'empereur")["rangees"][0]["bulle"]["titre"] == _rangee(lue, f"candidat:{premier}")["nom"]
    else:
        assert E.empereur_de(monde) is None and monde.empire.faits[-1]["sorte"] == E.SANS_ELU
    assert siennes > 0


def test_soutenir_un_candidat_coute_et_rapporte_ce_que_la_page_dit(monde, page, decisions, alertes):
    _un_homme_fait(monde, AUTRICHE)
    _un_homme_fait(monde, SAXE)
    _vacance(monde, AUTRICHE, SAXE, vote=JOUR + 40)
    (geste,) = _rangee(page("empire"), f"candidat:{AUTRICHE}")["gestes"]
    annonce, avant = _lignes(geste["bulle"]), _etat(monde)["sceau"]
    pese = E.peser_un_candidat(D.Lecture(monde), PALATINAT, AUTRICHE)["total"]
    (cas,), decision = alertes()[0]["election"], decisions()[f"election:{JOUR + 40}"]
    assert cas["vers"]["quoi"] == decision["cle"] and decision["jours"] == 40 and decision["sinon"] == "Vous ne soutenez personne"
    assert decision["choix"][0]["geste"]["intention"] in {geste["intention"], _rangee(page("empire"), f"candidat:{SAXE}")["gestes"][0]["intention"]}
    _cliquer(monde, geste)
    assert avant - _etat(monde)["sceau"] == pytest.approx(_nombre(annonce["Coûte"]))
    assert E.peser_un_candidat(D.Lecture(monde), PALATINAT, AUTRICHE)["total"] - pese == pytest.approx(_nombre(annonce["Pèse chez les électeurs"]))
    # Sa parole donnée, plus rien ne l'interrompt ; la page garde celui qu'il soutient.
    assert not decisions() and "election" not in alertes()[0]
    lue = _rangee(page("empire"), f"candidat:{AUTRICHE}")
    assert lue["choisie"] and lue["gestes"] == [] and _rangee(page("empire"), f"candidat:{SAXE}")["gestes"][0]["refus"] == "vous soutenez déjà un candidat"
    for electeur in E.electeurs(D.Lecture(monde)):
        _aimer(monde, electeur, AUTRICHE, 100)
    opinion = D.Lecture(monde).opinion(AUTRICHE, SAVOIE)
    monde.ticks_ecoules = JOUR + 40
    E.avancer(monde)
    assert E.empereur_de(monde) == AUTRICHE
    assert D.Lecture(monde).opinion(AUTRICHE, SAVOIE) - opinion == pytest.approx(_nombre(annonce["S'il est élu, son opinion de vous"]), abs=0.6)
    (elu,) = alertes()[0]["empereur"]
    assert elu["dit"] == f"L'Autriche : {F.chef_de(monde, AUTRICHE).nom} est élu empereur" and elu["vers"]["quoi"] == ES.EMPIRE


def test_se_presenter_donne_les_voix_annoncees(monde, page, decisions):
    _elever(monde, SAVOIE)
    _un_homme_fait(monde, SAVOIE)
    for electeur in (PALATINAT, SAXE):
        _aimer(monde, electeur, SAVOIE, 120)
    _vacance(monde, vote=JOUR + 30)
    (bouton,) = _section(page("empire"), "L'élection")["gestes"]
    annonce, avant = _lignes(bouton["bulle"]), _etat(monde)["sceau"]
    assert _nombre(annonce["Voix que vous auriez"]) >= 2 and bouton["engage"]
    assert [c["geste"]["intention"] for c in decisions()[f"election:{JOUR + 30}"]["choix"]] == [bouton["intention"]]
    _cliquer(monde, bouton)
    assert avant - _etat(monde)["sceau"] == pytest.approx(_nombre(annonce["Coûte"])) and not decisions()
    election = _section(page("empire"), "L'élection")
    assert [(r["cle"], r["cases"][0]["texte"], r["gestes"]) for r in election["rangees"]] == [(f"candidat:{SAVOIE}", f"{annonce['Voix que vous auriez']} voix", [])] and not election["gestes"]
    # Candidat, il lit chez chaque électeur les raisons du vote.
    pese = E.peser_un_candidat(D.Lecture(monde), PALATINAT, SAVOIE)
    lignes = _rangee(page("empire"), f"electeur:{PALATINAT}")["bulle"]["lignes"]
    assert [l["libelle"] for l in lignes[1:1 + len(pese["raisons"])]] == [r["nom"] for r in pese["raisons"]]


def test_l_election_ne_se_demande_qu_a_l_empire_et_a_la_veille_du_vote(monde, decisions, alertes):
    _un_homme_fait(monde, AUTRICHE)
    veille = REGLES.election["jours_de_la_question"]
    _vacance(monde, AUTRICHE, vote=JOUR + veille + 1)
    assert not decisions() and "election" not in alertes()[0]
    _vacance(monde, AUTRICHE, vote=JOUR + veille)
    assert set(decisions()) == {f"election:{JOUR + veille}"} and not decisions(FRANCE) and not decisions(AUTRICHE) and "election" not in alertes(FRANCE)[0]
    # Sans candidat, un comte n'a rien à dire ; un duc, si.
    _vacance(monde, vote=JOUR + veille)
    assert not decisions() and set(decisions(BAVIERE)) == {f"election:{JOUR + veille}"}


def test_beaucoup_de_candidats_ne_debordent_pas_et_le_sien_reste(monde, page):
    """Six princes se présentent : la page en garde trois, et celui que le pays soutient."""
    princes = [m for m in D.Lecture(monde).pays if E.est_de_l_empire(D.Lecture(monde), m) and E.degre(monde, m) >= 2 and m != BOHEME][:6]
    assert len(princes) == 6
    for maison in princes:
        _un_homme_fait(monde, maison)
    _vacance(monde, *princes)
    dernier = E.depouiller(D.Lecture(monde))[-1][0]
    monde.empire.election = E.replace(monde.empire.election, appuis={SAVOIE: dernier})
    lus = [r["cle"].removeprefix("candidat:") for r in _section(page("empire"), "L'élection")["rangees"]]
    assert len(lus) == 4 and lus[-1] == dernier and lus[:3] == [m for m, _siens in E.depouiller(D.Lecture(monde))][:3]


# --- Le pape ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("pape", ["rome", P.NEUTRE])
def test_changer_de_pape_change_ce_que_la_page_annonce(monde, page, pape):
    """Le Sceau, le clergé, l'impôt, et l'opinion de ceux qui comptent, une à une puis en somme."""
    lue = page("eglise")
    reglage, autres = _section(lue, "Votre pape")["rangees"], _section(lue, "Vos alliés et vos voisins")["rangees"]
    assert [r["cle"] for r in reglage if r["choisie"]] == ["avignon"] and next(r for r in reglage if r["choisie"])["agir"] is None
    rangee = next(r for r in reglage if r["cle"] == pape)
    annonce, comptent = _lignes(rangee["agir"]["bulle"]), [r["vers"]["sujet"] for r in autres]
    assert BOURGOGNE == comptent[0] and MILAN in comptent and len(comptent) >= 6
    voisins = [m for m in D.Lecture(monde).pays if m != SAVOIE and P.est_catholique(monde, m)
               and (m in D.Lecture(monde).allies(SAVOIE) or m in D.Lecture(monde).menaces(SAVOIE) or D.Lecture(monde).se_touchent(SAVOIE, m))]
    lecture = D.Lecture(monde)
    avant, sceau, clerge = {m: lecture.opinion(m, SAVOIE) for m in voisins}, _etat(monde)["sceau"], lecture.loyaute(SAVOIE, P.CLERGE)
    impot = sum(p.valeur for p in monde.modificateurs if p.grandeur == P.IMPOT and p.source == f"{P.SOURCE}:{SAVOIE}")
    _cliquer(monde, rangee["agir"])
    lecture = D.Lecture(monde)
    assert sum(lecture.opinion(m, SAVOIE) - avant[m] for m in voisins) == pytest.approx(_nombre(annonce["Opinion des alliés et des voisins"])) != 0
    assert rangee["cases"][0]["texte"] == annonce["Opinion des alliés et des voisins"]
    assert sceau - _etat(monde)["sceau"] == pytest.approx(_nombre(annonce["Coûte"]))
    dure = _nombre(annonce.get("Votre clergé, tant que cela dure", "0"))
    assert lecture.loyaute(SAVOIE, P.CLERGE) - clerge == pytest.approx(_nombre(annonce["Votre clergé"]) + dure, abs=0.6) and (dure < 0) == (pape == P.NEUTRE)
    pose = sum(p.valeur for p in monde.modificateurs if p.grandeur == P.IMPOT and p.source == f"{P.SOURCE}:{SAVOIE}") - impot
    assert pose == pytest.approx(float(annonce["Impôt"].removesuffix(" %").removeprefix("+")) / 100 if pape == P.NEUTRE else 0)
    lue = page("eglise")
    assert [r["cle"] for r in _section(lue, "Votre pape")["rangees"] if r["choisie"]] == [pape]
    # On n'en change pas tous les jours : les autres disent pourquoi.
    assert all("d'attendre" in r["agir"]["refus"] or "à attendre" in r["agir"]["refus"] for r in _section(lue, "Votre pape")["rangees"] if not r["choisie"])


def test_une_autre_foi_n_a_pas_de_pape_et_un_monde_nu_n_a_rien(monde, page, lus):
    (seule,) = page("eglise", "grande-20")["sections"]
    assert seule["vide"] == "Votre foi n'a pas de pape." and not seule["rangees"]
    assert _section(page("empire", "grande-20"), "Les électeurs")
    monde.empire = monde.eglise = None
    assert [s["vide"] for nom in (ES.EMPIRE, ES.EGLISE) for s in page(nom)["sections"]] == ["Ce monde n'a ni titres ni empereur.", "Votre foi n'a pas de pape."]


# --- L'excommunication ------------------------------------------------------------------------------------------------------

def test_l_excommunication_change_ce_que_la_page_en_dit(monde, page, alertes, decisions):
    lecture = D.Lecture(monde)
    avant = lecture.opinion(BOURGOGNE, SAVOIE), sum(r["points"] for r in V.ce_que_vaut_le_prince(lecture, SAVOIE)), lecture.loyaute(SAVOIE, P.CLERGE)
    P._excommunier(monde, SAVOIE, P.COLERE)
    lecture = D.Lecture(monde)
    apres = lecture.opinion(BOURGOGNE, SAVOIE), sum(r["points"] for r in V.ce_que_vaut_le_prince(lecture, SAVOIE)), lecture.loyaute(SAVOIE, P.CLERGE)
    lue = page("eglise")
    section = _section(lue, "Excommunication")
    dites = {r["cle"]: r["cases"][0]["texte"] for r in section["rangees"] if r["cases"]}
    assert [_nombre(dites[cle]) for cle in ("princes", "vassaux", "clerge")] == pytest.approx([b - a for a, b in zip(avant, apres)], abs=0.6)
    combattent = [m for m in lecture.pays if m != SAVOIE and P.doit_le_combattre(monde, m, SAVOIE)]
    assert combattent and dites["raison"] == f"{len(combattent)} pays" and _rangee(lue, "cause")["nom"] == "Votre clergé s'est plaint de vous"
    (cas,), decision = alertes()[0]["excommunie"], decisions()[f"excommunie:{JOUR}"]
    assert cas["dit"] == "Le pape d'Avignon vous a excommunié, aujourd'hui" and cas["vers"]["quoi"] == decision["cle"] and decision["sinon"] == "Vous tenez bon"
    assert decision["jours"] == REGLES.excommunication["jours_de_la_question"]
    # Il plie : la pénitence coûte et rend ce qu'elle dit, et tout s'arrête.
    penitence = next(c for c in decision["choix"] if json.loads(c["geste"]["intention"])["type"] == "faire_penitence")
    assert section["gestes"][0]["intention"] == penitence["geste"]["intention"]
    tresor, renom, clerge = MO.tresor_de(monde, SAVOIE), _etat(monde)["renom"], lecture.loyaute(SAVOIE, P.CLERGE)
    dit = _lignes(penitence["geste"]["bulle"])
    _cliquer(monde, penitence["geste"])
    assert tresor - MO.tresor_de(monde, SAVOIE) == pytest.approx(_nombre(dit["Au siège du pape"])) and _etat(monde)["renom"] - renom == pytest.approx(_nombre(dit["Votre Renom"]))
    leve = -O.charger_regles().raisons[P.CLERGE][O.EXCOMMUNIE].points
    assert D.Lecture(monde).loyaute(SAVOIE, P.CLERGE) - clerge == pytest.approx(_nombre(dit["Votre clergé"]) + leve, abs=0.6)
    assert not decisions() and "excommunie" not in alertes()[0] and _section(page("eglise"), "Excommunication") is None


def test_changer_de_pape_leve_l_excommunication_et_la_fenetre_le_propose(monde, decisions, page):
    P._excommunier(monde, SAVOIE, P.GUERRE)
    choix = decisions()[f"excommunie:{JOUR}"]["choix"]
    reconnaitre = [c["geste"] for c in choix if json.loads(c["geste"]["intention"])["type"] == "reconnaitre_un_pape"]
    assert [json.loads(g["intention"])["pape"] for g in reconnaitre] == ["rome"] and _lignes(reconnaitre[0]["bulle"])["Votre excommunication"] == "est levée"
    _cliquer(monde, reconnaitre[0])
    assert not P.est_excommunie(monde, SAVOIE) and not decisions()


def test_la_question_de_l_excommunication_ne_dure_pas_et_la_page_reste(monde, decisions, alertes, page):
    P._excommunier(monde, SAVOIE, P.COLERE)
    monde.ticks_ecoules += REGLES.excommunication["jours_de_la_question"]
    assert not decisions() and alertes()[0]["excommunie"][0]["vers"] == {"ou": "page", "quoi": ES.EGLISE, "sujet": None}
    assert _section(page("eglise"), "Excommunication")["gestes"]


def test_un_clerge_en_colere_dit_le_jour_ou_le_pape_frappera(monde, page, alertes):
    """Le délai de la page est celui du pape, au jour près."""
    delai, ce_jour = REGLES.excommunication["jours_de_colere"], AN
    monde.ticks_ecoules = ce_jour
    _colere(monde, ce_jour - delai + 12)
    (rangee,), (cas,) = _section(page("eglise"), "Votre clergé")["rangees"], alertes()[0]["excommunie"]
    assert _textes(rangee) == ["frappe dans 12 jours"] and "le pape d'Avignon vous excommunie dans 12 jours" in cas["dit"]
    essais = []
    for jour in (ce_jour + 11, ce_jour + 12):
        monde.ticks_ecoules = jour
        P._frapper_les_colereux(monde)
        essais.append(P.est_excommunie(monde, SAVOIE))
    assert essais == [False, True]


# --- Le concile ----------------------------------------------------------------------------------------------------------------

def test_le_concile_se_lit_se_suit_ou_se_refuse(monde, page, decisions, alertes):
    monde.eglise.concile = P.Concile(PISE.id, JOUR - 10, JOUR + 200, {BOURGOGNE: True, FRANCE: True, MILAN: False})
    lue, decision, (cas,) = _section(page("eglise"), "Le concile de Pise"), decisions()["concile:pise"], alertes()[0]["concile"]
    part = P.part_du_concile(D.Lecture(monde))
    assert _textes(lue["rangees"][0]) == [f"{int(part * 100)} %", f"sur {round(REGLES.concile['part_pour_elire'] * 100)} %"] and 0.05 < part < 1
    assert _textes(_rangee(page("eglise"), f"allie:{BOURGOGNE}")) == ["le suit"] and [g["nom"] for g in lue["gestes"]] == ["Suivre le concile", "Garder votre pape"]
    assert decision["jours"] == REGLES.concile["jours_pour_repondre"] - 10 and decision["sinon"] == "Garder votre pape" and cas["vers"]["quoi"] == "concile:pise"
    assert not decisions("grande-20") and "concile" not in alertes("grande-20")[0]
    _cliquer(monde, decision["choix"][0]["geste"])
    lue = page("eglise")
    assert not decisions() and "concile" not in alertes()[0] and _textes(_rangee(lue, "vous")) == ["vous le suivez"] and not _section(lue, "Le concile de Pise")["gestes"]
    assert P.part_du_concile(D.Lecture(monde)) > part


def test_un_concile_qui_elit_donne_au_pays_le_pape_annonce(monde, decisions, alertes, page):
    lecture = D.Lecture(monde)
    monde.eglise.concile = P.Concile(PISE.id, JOUR - 10, JOUR + 1, {m: True for m in lecture.pays if P.est_catholique(monde, m) and m != SAVOIE})
    choix = decisions()["concile:pise"]["choix"][0]
    clerge, annonce = lecture.loyaute(SAVOIE, P.CLERGE), _lignes(choix["geste"]["bulle"])
    _cliquer(monde, choix["geste"])
    monde.ticks_ecoules += 1
    P.avancer(monde)
    assert P.pape_de(monde, SAVOIE) == PISE.id and D.Lecture(monde).loyaute(SAVOIE, P.CLERGE) - clerge == pytest.approx(_nombre(annonce["S'il élit, votre clergé"]), abs=0.6)
    lue = page("eglise")
    assert [(r["cle"], r["nom"]) for r in _section(lue, "Votre pape")["rangees"] if r["choisie"]] == [(PISE.id, "Le pape de Pise")]
    assert alertes()[0]["concile"][0]["dit"] == "Le concile de Pise élit un pape" and alertes()[1][0]["cell_id"] == PISE.siege


# --- Ailleurs, et la place -------------------------------------------------------------------------------------------------------

def test_la_page_d_un_pays_dit_son_titre_son_pape_et_qui_frapperait(monde, page):
    liens = {r["cle"]: (r["nom"], _textes(r)) for r in _section(page("pays", sujet=BOHEME), "Ses liens")["rangees"]}
    assert liens["titre"] == ("Roi", ["son titre", "empereur"]) and liens["pape"] == ("Le pape de Rome", ["son pape", "−10"])
    assert {r["cle"] for r in _section(page("pays", sujet=FRANCE), "Ses liens")["rangees"]} & {"titre", "pape"} == {"titre"}
    P._excommunier(monde, MILAN, P.COLERE)
    assert next(r for r in _section(page("pays", sujet=MILAN), "Ses liens")["rangees"] if r["cle"] == "excommunie")["cases"][0]["texte"] == "le pape de Rome"

    def frappe(maison, cible):
        (guerre,) = [g for g in page("pays", maison, cible)["sections"][0]["gestes"] if g["libelle"] == "Déclarer la guerre"]
        return _lignes(guerre["bulle"]).get("Vous excommunie")
    # Sion est à l'Église, et suit Rome comme les cantons ; la Savoie, qui suit Avignon, n'en craint rien.
    assert (frappe(SUISSES, SION), frappe(SAVOIE, SION), frappe(SUISSES, MILAN)) == ("le pape de Rome", None, None)


def test_une_nouvelle_garde_le_nom_du_prince_qu_elle_dit(monde, alertes):
    """Un an après, son successeur ne le remplace pas."""
    ancien = F.chef_de(monde, AUTRICHE)
    E.elever(monde, AUTRICHE, E.ROI, "rome")
    P._excommunier(monde, AUTRICHE, P.COLERE)
    successeur = F.chef_de(monde, BAVIERE)
    monde.chefs = {**monde.chefs, AUTRICHE: {**monde.chefs[AUTRICHE], "personnage": successeur.id}}
    monde.ticks_ecoules += 20
    assert {n["dit"] for n in alertes()[1]} == {f"L'Autriche : le pape de Rome excommunie {ancien.nom}", f"L'Autriche : {ancien.nom} devient roi"}
    assert ancien.nom != successeur.nom


def test_chaque_fait_a_sa_phrase_et_sa_sorte():
    """Un fait que le moteur note et que les alertes ne connaîtraient pas fermerait la liste des nouvelles."""
    faits = {E.ELEVE, E.ELU, E.SANS_ELU, E.DEPOSE, E.VACANCE, E.CANDIDAT, P.OBEDIENCE, P.FRAPPE, P.ABSOUS, P.OUVERTURE, P.NOUVEAU_PAPE, P.SANS_EFFET}
    assert set(A._NOUVELLES_DE_L_EMPIRE) == faits


def _tout_arrive(monde) -> None:
    """Le trône est vide et trois princes le veulent ; un concile siège ; le comte, excommunié, n'a encore rien dit."""
    for maison in (AUTRICHE, PALATINAT, SAXE):
        _un_homme_fait(monde, maison)
    _vacance(monde, AUTRICHE, PALATINAT, SAXE, vote=JOUR + 30)
    P._excommunier(monde, SAVOIE, P.COLERE)
    monde.eglise.concile = P.Concile(PISE.id, JOUR - 10, JOUR + 200, {BOURGOGNE: True})


def _lignes_de(page) -> int:
    """Ce qu'une page prend au volet : une ligne par titre de section, par rangée et par rangée de boutons."""
    return sum(bool(s["titre"]) + len(s["rangees"]) + bool(s["gestes"]) for s in page["sections"])


@pytest.mark.parametrize("maison", [SAVOIE, MILAN, FRANCE, SAXE, GENEVE, GRUYERE])
def test_une_page_tient_dans_le_volet_meme_quand_tout_arrive(monde, page, maison):
    calmes = [_lignes_de(page(nom, maison)) for nom in (ES.EMPIRE, ES.EGLISE)]
    _tout_arrive(monde)
    lues = [_lignes_de(page(nom, maison)) for nom in (ES.EMPIRE, ES.EGLISE)]
    assert max(calmes + lues) <= LIGNES_AU_PLUS and lues[0] > calmes[0] >= 9


def test_ce_que_les_deux_pages_refusent_le_depot_le_refuse_avec_les_memes_mots(monde, page, decisions):
    """Sans un point ni une pièce, chaque geste s'éteint ; le dépôt dit la même chose."""
    _tout_arrive(monde)
    _jauge(monde, "sceau", 0.0)
    _vider(monde, SAVOIE)
    gestes = [g for nom in (ES.EMPIRE, ES.EGLISE) for s in page(nom)["sections"] for g in (*s["gestes"], *(g for r in s["rangees"] for g in (*r["gestes"], *([r["agir"]] if r["agir"] else []))))]
    gestes += [c["geste"] for d in decisions().values() for c in d["choix"]]
    refus = 0
    for g in gestes:
        intention = json.loads(g["intention"])
        if g["refus"] is None:
            assert intention["type"] == "repondre_au_concile"
            continue
        with pytest.raises(I.IntentionRefusee) as leve:
            I.recevoir_intention(monde, intention)
        assert g["refus"] in str(leve.value)
        refus += 1
    assert refus >= 12 and len(decisions()) == 3


def test_lire_les_pages_ne_change_pas_le_monde(monde, page, decisions, alertes):
    _tout_arrive(monde)
    avant = json.dumps(monde.to_dict(), sort_keys=True, default=str)
    page("empire"), page("eglise"), decisions(), alertes()
    assert json.dumps(monde.to_dict(), sort_keys=True, default=str) == avant
