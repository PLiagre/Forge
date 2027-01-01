"""Les pages servies et les décisions (`sim/pages.py`, `GET /page`, `GET /decisions`).

- Une page se dessine telle quelle : ses icônes existent, ses mots ne montrent aucun identifiant, chaque clic mène quelque part.
- Un geste que la page offre est accepté au dépôt ; un geste qu'elle éteint y est refusé pour la raison qu'elle écrit.
- Ce qu'elle dit est ce que lit l'IA : l'opinion raison par raison, ce qui retient d'attaquer, ce que pèse une réponse.
- Chaque chose à trancher a sa décision, et ce qu'elle annonce est ce que le monde fait.
- Lire ne change pas le monde.
"""
import copy
import json
from pathlib import Path
import re

import pytest

from sim import (batiments as B, decisions_servies as DS, dette as DE, diplomatie as D, diplomatie_ia as DI, empire as E, engine, famille as F, guerre as G, intrigue as N,
                 jauges as J, mariage as MA, monnaie as MO, pages as PG, paix as P, papes as PP, province_servie as PS, tresor_servi as TS, vassalite as V)
from sim.famille_servie import _pesee as peser_un_parti
from sim.gestes_de_la_cour import ECARTER, ENQUETER, FAIRE_UN_DON, PROMETTRE, RAPPELER
from sim.gestes_d_economie import CHAMPS as CHAMPS_D_ECONOMIE
from sim.gestes_d_empire import CHAMPS as CHAMPS_D_EMPIRE
from sim.gestes_d_etat import CHAMPS as CHAMPS_D_ETAT
from sim.gestes_d_intrigue import CHAMPS as CHAMPS_D_INTRIGUE
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.model import ecrire_maitre
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus, pays_tenus
from sim.tests.test_alertes import (AOSTE, BAVIERE, BOURGOGNE, CHAMBERY, FLORENCE, FRANCE, GENES, GENEVE, JOUR, LYON, MILAN, MOUDON, SAVOIE, TERRE_DE_GENEVE,
                                    _appelee, _calme, _convoitee, _demande, _engagee, _evenement, _hommage_offert, _refusee, _revoltee, _terre_offerte)
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_famille_vie import _ne
from sim.tests.test_guerre import _MOT_INTERDIT, _illisible
from sim.tests.test_monde import requete_service
from sim.world import World

ICONES = Path(__file__).parents[3] / "3d/unity/Assets/Interface/Resources/Forge/Icones"
CASTILLE, SUISSES, SALUCES, SION, NICE, AUTRICHE = "grande-5", "institution-12", "grande-72", "institution-101", "plausible-10447-2", "grande-30"
_IDENTIFIANT = re.compile(r"grande-|plausible-|institution-|seigneurie-|_|None|\{|\bnan\b|\binf\b")


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def lus(depart):
    return {"noms": noms_depuis_monde(depart), "pays": noms_des_pays_tenus(depart), "ecus": pays_tenus(depart)}


def _affaire(monde):
    """La Savoie au soixantième jour, où tout arrive : la France l'attaque et propose la paix, la Castille s'est alliée à
    elle, la Bourgogne l'appelle, Florence lui propose une alliance, Milan n'attend que son heure, une famine dure, Sion a
    reçu un cadeau, Genève offre sa terre, Lyon a prêté, Milan tient en gage un lieu d'Aoste, Moudon se révolte, Nice refuse
    ses devoirs et le seigneur de Grenoble offre son hommage. Elle a un homme à Milan et se forge un droit sur Bourg-en-Bresse ;
    le Montferrat l'a surprise, et elle a surpris Saluces. Le trône de l'Empire est vide, la Bavière et l'Autriche le veulent ; un
    concile siège à Pise ; le pape d'Avignon l'excommunie."""
    N._placer_un_homme(monde, SAVOIE, N.Affaire(N.HOMME, MILAN, 0, JOUR, 0, 0))
    N.commencer(monde, SAVOIE, N.DROIT, GENEVE, TERRE_DE_GENEVE)
    N._decouvrir(monde, SAVOIE, N.Affaire(N.BROUILLE, "grande-73", 0, JOUR, 60, 0.01, None, MILAN))
    N._decouvrir(monde, SALUCES, N.Affaire(N.MECONTENT, SAVOIE, 0, JOUR, 40, 0.02, None, NICE))
    monde.guerres = [g for g in monde.guerres if g.agresseur != MILAN]
    monde.guerres = [*monde.guerres, G.Guerre(90, FRANCE, SAVOIE, JOUR - 4, monde.revendications[0].raison, ((GENES, FRANCE, JOUR - 1),))]
    monde.alliances = [*monde.alliances, D.Alliance(SAVOIE, CASTILLE, D.ALLIANCE, 12)]
    monde.propositions = [P.Proposition(0, 90, FRANCE, SAVOIE, P.Termes(P.Part(), P.Part((), 5000.0, True), 5), JOUR - 3)]
    _appelee(monde, BAVIERE)
    _demande(monde, D.ALLIANCE, FLORENCE)
    _terre_offerte(monde)
    _hommage_offert(monde)
    _revoltee(monde)
    _refusee(monde, NICE)
    monde.dettes.prets = [DE.Pret(0, SAVOIE, LYON, 3000.0, 0.08, 10, JOUR + 3000)]
    _engagee(monde)
    _convoitee(monde, MILAN)
    _evenement(monde)
    P.poser_une_treve(monde, SAVOIE, SALUCES, 3, D.REGLE_RUPTURE, "Une trêve.")
    D._retenir(monde, [(SION, SAVOIE, D.CADEAU)])
    monde.demandes = [*monde.demandes, D.Demande(7, D.ALLIANCE, SAVOIE, SUISSES, JOUR - 6, None, D.REFUSEE,
                                                 {"tick": JOUR - 5, "total": -12.0, "raisons": [{"regle": "x", "nom": "Eux", "points": -12.0}]})]
    monde.jauges = {**monde.jauges, SAVOIE: J.etat(monde, SAVOIE, J.charger_regles()) | {"sceau": 60, "renom": 40}}
    monde.empire.empereur, monde.empire.election = None, E.Election(JOUR - 60, JOUR + 30, E.MORT, {BAVIERE: JOUR - 50, AUTRICHE: JOUR - 40})
    monde.eglise.concile = PP.Concile("pise", JOUR - 10, JOUR + 200, {BOURGOGNE: True})
    PP._excommunier(monde, SAVOIE, PP.COLERE)
    return monde


@pytest.fixture(scope="module")
def affaire(depart):
    return _affaire(_calme(depart))


def _document(monde, nom, lus, maison=SAVOIE, sujet=None):
    # Ce qui passe par le service est ce qui est servi : du JSON.
    return json.loads(json.dumps(PG.document_de_la_page(monde, maison, nom, sujet, **lus)))


def _decisions(monde, lus, maison=SAVOIE):
    return {d["cle"]: d for d in json.loads(json.dumps(PG.document_des_decisions(monde, maison, **lus)))["decisions"]}


def _toutes(monde, lus, maison=SAVOIE):
    """Chaque page de la maison : celles sans sujet, puis celle de chaque autre pays, de chacun de ses vassaux, des siens, du
    chef d'une autre maison et d'un mort."""
    lecture = D.Lecture(monde)
    famille, ailleurs = monde.famille, F.chef_de(monde, MILAN if maison != MILAN else FRANCE)
    mort = next(p.id for p in sorted(famille.personnes.values(), key=lambda p: p.id) if p.mort is not None)
    autres = [m for m in lecture.pays if m != lecture.tete(maison)]
    sujets = {"pays": autres, "intriguer": autres, "vassal": lecture.vassaux(maison),
              "personne": [*(p.id for p in F.vivants(monde, maison)), ailleurs.id, mort]}
    assert set(sujets) == PG.PAGES_D_UN_SUJET
    for nom in PG.noms_des_pages():
        for sujet in sujets.get(nom, (None,)):
            yield _document(monde, nom, lus, maison, sujet)


def _rangees(page):
    return [r for s in page["sections"] for r in s["rangees"]]


def _gestes(rangees, gestes=()):
    return [*gestes, *(g for r in rangees for g in (*r["gestes"], *([r["agir"]] if r["agir"] else [])))]


def _section(page, titre):
    return next((s for s in page["sections"] if s["titre"] == titre), None)


# --- La forme ----------------------------------------------------------------------------------

def _controler(monde, rangees, gestes, cles_de_decision):
    """Ce que toute rangée et tout geste servis doivent tenir. Rend les mots écrits."""
    mots, icones, destinations = [], [], []
    for r in rangees:
        assert set(r) == {"cle", "icone", "ecu", "nom", "ton", "cases", "part", "bulle", "vers", "agir", "gestes", "choisie", "place"}
        assert r["ton"] in PG.TONS and (r["icone"] is None) != (r["ecu"] is None) or r["cle"].startswith("raison:"), r
        assert r["part"] is None or 0 <= r["part"] <= 1
        for case in r["cases"]:
            assert case["ton"] in PG.TONS and (case["icone"] or case["texte"]), r
            icones.append(case["icone"])
            mots.append(case["texte"])
        mots.append(r["nom"])
        icones.append(r["icone"])
        destinations.append(r["vers"])
    for g in gestes:
        assert set(g) == {"nom", "icone", "libelle", "refus", "engage", "vers", "intention", "bulle"}
        assert (g["intention"] is None) != (g["vers"] is None) and g["icone"], g
        icones.append(g["icone"])
        mots += [g["nom"], g["libelle"], g["refus"]]
        destinations.append(g["vers"])
    for b in (x["bulle"] for x in (*rangees, *gestes)):
        assert b["titre"] and all(set(l) == {"libelle", "valeur", "ton"} and l["libelle"] and l["ton"] in PG.TONS for l in b["lignes"]), b
        mots += [b["titre"], b["phrase"], *(x for l in b["lignes"] for x in (l["libelle"], l["valeur"]))]
    for icone in filter(None, set(icones)):
        assert (ICONES / f"{icone}.png").is_file(), icone
    lecture = D.Lecture(monde)
    traitent = set(lecture.pays)
    sujets = {"pays": traitent, "intriguer": traitent, "vassal": {v for s in lecture.suzerains for v in lecture.vassaux(s)}, "personne": set(monde.famille.personnes)}
    for ou in filter(None, destinations):
        assert ou["ou"] in PG.DESTINATIONS
        assert {"page": ou["quoi"] in PG.noms_des_pages() and ou["sujet"] in sujets.get(ou["quoi"], {None}), "volet": ou["quoi"] in PG.VOLETS,
                "terre": ou["quoi"].isdigit() and int(ou["quoi"]) in monde.cells, "paix": ou["quoi"] in traitent,
                "decision": ou["quoi"] in cles_de_decision}[ou["ou"]], ou
    return [m for m in mots if m is not None]


def test_chaque_ligne_des_comptes_a_son_icone():
    """Le trésor écrit toute ligne où des pièces ont passé : une ligne sans icône fermerait la page ce mois-là."""
    assert set(TS._ICONES) == set(MO.LIGNES)
    assert all((ICONES / f"{icone}.png").is_file() for icone in TS._ICONES.values())


def _controler_les_places(section):
    """Un arbre donne à chaque rangée une place à elle, sous toutes celles qu'elle suit ; ailleurs, aucune n'en a."""
    places = {r["cle"]: r["place"] for r in section["rangees"]}
    if section["forme"] != PG.ARBRE:
        assert not any(places.values())
        return
    assert places and len({(p["colonne"], p["ligne"]) for p in places.values()}) == len(places)
    assert all(places[avant]["ligne"] < p["ligne"] for p in places.values() for avant in p["apres"])


@pytest.mark.parametrize("maison", [SAVOIE, FRANCE, FLORENCE, GENEVE, "plausible-10434-0"])
def test_une_page_se_dessine_telle_quelle(depart, affaire, lus, maison):
    """Un grand pays, une ville, un vassal, un seigneur de village ; au premier jour et quand tout arrive."""
    for monde in (depart, affaire):
        cles, mots, pages = set(_decisions(monde, lus, maison)), [], 0
        for page in _toutes(monde, lus, maison):
            assert page["titre"] and (page["icone"] or page["ecu"]) and page["maison"] == maison and page["tick"] == monde.ticks_ecoules
            assert page["icone"] is None or (ICONES / f"{page['icone']}.png").is_file()
            for s in page["sections"]:
                assert s["forme"] in PG.FORMES and (s["rangees"] or s["gestes"] or s["vide"])
                assert s["forme"] != PG.REGLAGE or [r["choisie"] for r in s["rangees"]].count(True) == 1
                cles_de_rangee = [r["cle"] for r in s["rangees"]]
                assert len(set(cles_de_rangee)) == len(cles_de_rangee), cles_de_rangee
                _controler_les_places(s)
                mots += _controler(monde, s["rangees"], _gestes(s["rangees"], s["gestes"]), cles) + [x for x in (s["titre"], s["droite"], s["vide"]) if x]
            pages += 1
        assert pages > 40 and len(mots) > 1000
        # Un mot que l'écran interdit y éteindrait la ligne qui le porte.
        assert sorted({m for m in mots if not m.strip() or _IDENTIFIANT.search(m) or m != m.strip() or _MOT_INTERDIT.search(m)}) == []


def _refus_servis(document) -> set:
    """Chaque refus d'un document servi, à toute profondeur, et ce qu'une section écrit à la place de ses lignes."""
    if isinstance(document, dict):
        siens = {document[cle] for cle in ("refus", "vide") if isinstance(document.get(cle), str)}
        return siens.union(*map(_refus_servis, document.values()))
    return set().union(*map(_refus_servis, document)) if isinstance(document, list) else set()


def test_ce_que_le_monde_refuse_se_lit_a_l_ecran(affaire, lus):
    """L'écran tait un refus qui montre un identifiant ou un nombre sans unité : le joueur ne saurait plus pourquoi. Un pays
    à qui tout manque les reçoit presque tous : ni pièces, ni grain, ni points, une province pleine, sa capitale perdue, une
    monnaie affaiblie, une banqueroute."""
    monde = copy.deepcopy(affaire)
    monde.monnaie.tresors[SAVOIE] = 53.0
    monde.greniers[SAVOIE] = {}
    monde.jauges = {**monde.jauges, SAVOIE: monde.jauges[SAVOIE] | {"plume": 1.5, "sceau": 0.0, "epee": 0.0}}
    monde.batiments_de_province = [*monde.batiments_de_province, *(
        B.BatimentDeProvince(900 + i, nature, TERRE_DE_GENEVE, SAVOIE, 10, 10, False, 0)
        for i, nature in enumerate(list(B.charger_types())[:B.charger_places().de_base]))]
    ecrire_maitre(monde.cells[CHAMBERY].lieux[0], MILAN)
    seule, ruinee = copy.deepcopy(monde), monde
    seule.dettes.affaiblies = {SAVOIE: JOUR - 10}
    ruinee.dettes.banqueroutes = {SAVOIE: JOUR - 10}
    refus, noms = set(), noms_depuis_monde(monde)
    for ici in (seule, ruinee):
        provinces = [PS.document_de_la_province(ici, cid, noms[cid], SAVOIE) for cid in (CHAMBERY, AOSTE, TERRE_DE_GENEVE)]
        refus |= _refus_servis([*_toutes(ici, lus), *_decisions(ici, lus).values(), *json.loads(json.dumps(provinces)),
                                J.document_des_jauges(ici, SAVOIE), G.devis_des_ordres(ici, SAVOIE, CHAMBERY)])
    identifiants = [m.id for m in monde.maisons]
    assert [(r, _illisible(r, *identifiants)) for r in sorted(refus) if _illisible(r, *identifiants)] == []
    for debut in ("le trésor ne suffit pas", "il manque", "toutes les places", "pas sur vos terres", "trop tôt", "Banqueroute", "pas assez de points"):
        assert any(r.startswith(debut) for r in refus), (debut, sorted(refus))


def test_une_page_ou_un_pays_inconnus_se_refusent_en_se_nommant(depart, lus):
    for nom, sujet, mot in (("peste", None, "'peste'"), *((page, *cas) for page in ("pays", "intriguer") for cas in ((None, "None"), ("x", "'x'"), (SAVOIE, "autre pays")))):
        with pytest.raises(PG.PageInconnue, match=mot):
            PG.document_de_la_page(depart, SAVOIE, nom, sujet, **lus)
    # Un vassal se lit à la page de son suzerain, qui parle pour lui.
    assert _document(depart, "pays", lus, sujet="plausible-10434-0" if D.Lecture(depart).tete("plausible-10434-0") != SAVOIE else GENES)["titre"]


def test_les_mots_d_une_date_d_un_nombre_et_d_un_signe():
    assert [PG.dire_date(t) for t in (0, 58, 59, 364, 365)] == ["1er janvier 1400", "28 février 1400", "1er mars 1400", "31 décembre 1400", "1er janvier 1401"]
    assert [PG.dire_signe(v, d) for v, d in ((10, 0), (-15, 0), (0.4, 0), (-0.04, 2), (0.0, 2))] == ["+10", "−15", "0", "−0,04", "0"]
    assert [PG.ton_du_signe(v, d) for v, d in ((10, 0), (-15, 0), (0.4, 0), (0.05, 2))] == [PG.BON, PG.MAUVAIS, PG.SOURD, PG.BON]
    # Moins de départs est un bien ; moins de récolte, un mal.
    assert [PG.pour_cent(g, v) for g, v in (("departs", -0.05), ("recolte", -0.05), ("recolte", 0.25))] == [
        ("−5 %", PG.BON), ("−5 %", PG.MAUVAIS), ("+25 %", PG.BON)]


# --- Les gestes ---------------------------------------------------------------------------------

def _deposer(monde, intention) -> str | None:
    """Ce qui empêche ce dépôt ; le monde est rendu tel quel."""
    attente = list(monde.intentions_en_attente)
    try:
        recevoir_intention(monde, json.loads(intention))
        return None
    except IntentionRefusee as refus:
        return str(refus)
    finally:
        monde.intentions_en_attente = attente


def test_le_depot_accepte_ce_que_la_page_offre_et_refuse_ce_qu_elle_eteint(affaire, lus):
    """Deux raisons ne sont qu'à la page : une alliance ou un mariage que l'autre refuserait aujourd'hui ne se propose pas."""
    # Un cousin vit loin de la cour : la page offre aussi de le rappeler.
    affaire = copy.deepcopy(affaire)
    cousin = _ne(affaire, "personne-cousin", 30, prenom="Humbert", nom="Humbert de Savoie").id
    affaire.cour.ecartes = {cousin: {"comment": "eloigner", "maison": SAVOIE, "depuis": JOUR, "par": "personne-grande-12"}}
    vus, lecture = {}, D.Lecture(affaire)
    examen, refuses = MA.Examen(affaire, lecture), 0
    gestes = [g for page in _toutes(affaire, lus) for s in page["sections"] for g in _gestes(s["rangees"], s["gestes"])]
    gestes += [g for d in _decisions(affaire, lus).values() for g in (*(c["geste"] for c in d["choix"]), *_gestes(d["rangees"]))]
    for g in gestes:
        if g["intention"] is None:
            continue
        intention = json.loads(g["intention"])
        assert intention["maison"] == SAVOIE
        attendu = g["refus"]
        if attendu == "ce pays refuserait aujourd'hui":
            assert not D.peser_une_alliance(lecture, SAVOIE, intention["cible"])["accepte"]
            attendu = None
        elif attendu == "cette maison refuserait aujourd'hui":
            assert not peser_un_parti(examen, SAVOIE, *(affaire.famille.personnes[intention[qui]] for qui in ("personne", "parti")),
                                      intention["dot"])["accepterait"]
            refuses, attendu = refuses + 1, None
        assert _deposer(affaire, g["intention"]) == attendu, g
        vus.setdefault(intention["type"], set()).add(attendu is None)
    assert set(vus) == {"envoyer_un_cadeau", "proposer_alliance", "garantir", "rompre_alliance", "appeler_aux_armes", "declarer_guerre", "fixer_impot",
                        "tenir_la_cour", "accepter_paix", "refuser_paix", "repondre_evenement", "repondre_a_une_demande", "accomplir_mission", *CHAMPS_D_ECONOMIE,
                        *CHAMPS_D_ETAT, *CHAMPS_D_INTRIGUE, *CHAMPS_D_EMPIRE, FAIRE_UN_DON, PROMETTRE, ECARTER, RAPPELER, ENQUETER,
                        "nommer_au_conseil", "confier_l_education", "proposer_un_mariage", "changer_la_loi"} and refuses
    assert {t for t, issues in vus.items() if issues == {True, False}} >= {"envoyer_un_cadeau", "proposer_alliance", "garantir", "declarer_guerre",
                                                                       "acheter_une_terre", "vendre_une_terre"}


def test_quitter_la_guerre_d_un_allie_s_offre_a_qui_la_suit_et_la_paix_a_qui_la_mene(depart, lus):
    monde = _calme(depart)
    monde.guerres = [G.Guerre(91, BAVIERE, BOURGOGNE, JOUR - 9, None, ((SAVOIE, BOURGOGNE, JOUR - 5),))]
    (rangee,) = _section(_document(monde, "affaires", lus), "Guerres")["rangees"]
    (quitter,) = rangee["gestes"]
    assert (rangee["nom"], quitter["nom"], quitter["engage"]) == ("Bavière", "Quitter la guerre", True) and _deposer(monde, quitter["intention"]) is None
    (rangee,) = _section(_document(monde, "affaires", lus, BOURGOGNE), "Guerres")["rangees"]
    (paix,) = rangee["gestes"]
    assert (paix["nom"], paix["vers"]) == ("Proposer la paix", {"ou": "paix", "quoi": BAVIERE, "sujet": None})


def test_un_clic_sur_un_reglage_le_change_au_jour_suivant(depart, lus):
    monde = copy.deepcopy(depart)

    def choisi(titre):
        return next(r["cle"] for r in _section(_document(monde, "tresor", lus), titre)["rangees"] if r["choisie"])

    for titre in ("Impôt", "Cour"):
        avant = choisi(titre)
        autre = next(r for r in _section(_document(monde, "tresor", lus), titre)["rangees"] if not r["choisie"] and r["agir"]["refus"] is None)
        recevoir_intention(monde, json.loads(autre["agir"]["intention"]))
        engine._appliquer_intentions(monde)
        assert avant != choisi(titre) == autre["cle"]


# --- Ce que lit l'IA -----------------------------------------------------------------------------

def _nombre(texte) -> float:
    return float(texte.replace("−", "-").replace(",", ".").replace("\u202f", "").replace("\xa0", "").replace("+", ""))


def test_la_page_d_un_pays_dit_ce_que_l_ia_y_lit(affaire, lus):
    lecture, retenus = D.Lecture(affaire), 0
    for page in _toutes(affaire, lus):
        if page["page"] != "pays":
            continue
        eux = page["sujet"]
        (mesure,), pourquoi = page["sections"][0]["rangees"], _section(page, "Pourquoi")["rangees"]
        assert mesure["nom"] == PG.dire_signe(lecture.opinion(eux, SAVOIE))
        assert [(r["nom"], r["cases"][-1]["texte"]) for r in pourquoi] == [(r["nom"], PG.dire_signe(r["points"])) for r in lecture.raisons(eux, SAVOIE)]
        s_il_attaquait = _section(page, "S'il vous attaquait")
        raison = None if lecture.lies(eux, SAVOIE) or eux in lecture.ennemis(SAVOIE) else lecture.raison_de_guerre(eux, SAVOIE)
        assert (s_il_attaquait is None) == (raison is None)
        if raison is not None:
            retenues = [r["nom"] for r in DI.retenues(lecture, eux, SAVOIE, raison)]
            assert [r["nom"] for r in s_il_attaquait["rangees"][1:]] == (retenues or ["Rien ne le retient"])
            retenus += 1
    assert retenus > 4


def test_les_voisins_passent_devant_puis_les_plus_forts(depart, lus):
    """Un petit voisin compte plus qu'un grand lointain ; dans chaque liste, les plus nombreux en hommes d'abord."""
    lecture = D.Lecture(depart)
    page = _document(depart, "pays_du_monde", lus)
    voisins, grands = ([r["vers"]["sujet"] for r in _section(page, titre)["rangees"]] for titre in ("Vos voisins", "Les grands pays"))
    assert set(voisins) == {m for m in lecture.pays if m != SAVOIE and lecture.se_touchent(SAVOIE, m)} and len(voisins) > 5
    for rang in (voisins, grands):
        assert [lecture.hommes(m) for m in rang] == sorted((lecture.hommes(m) for m in rang), reverse=True)
    oublies = set(lecture.pays) - {SAVOIE, *voisins, *grands}
    assert oublies and max(map(lecture.hommes, oublies)) <= lecture.hommes(grands[-1]) and lecture.hommes(voisins[-1]) < lecture.hommes(grands[0])
    # Ce que chacun écrit est ce qu'il pense du joueur et ses hommes.
    (milan,) = [r for r in _rangees(page) if r["vers"]["sujet"] == MILAN]
    assert _nombre(milan["cases"][-2]["texte"]) == round(lecture.opinion(MILAN, SAVOIE)) and _nombre(milan["cases"][-1]["texte"]) == lecture.hommes(MILAN)


def test_les_affaires_rassemblent_ce_qui_se_passe(affaire, lus):
    page = _document(affaire, "affaires", lus)
    assert [s["titre"] for s in page["sections"]] == ["À répondre", "Guerres", "Vos alliés et vos guerres", "Qui vous convoite", "Alliances et garanties", "Trêves",
                                                      "Vos demandes"]
    lu = {s["titre"]: [(r["nom"], [c["texte"] for c in r["cases"]]) for r in s["rangees"]] for s in page["sections"]}
    assert [nom for nom, _cases in lu["À répondre"]] == ["Bourgogne", "Florence", "Comté de Genève", "Seigneur de Grenoble", "France"]
    assert [r["vers"]["quoi"] for r in page["sections"][0]["rangees"]] == ["demande:0", "demande:1", "demande:2", "demande:3", "offre:0"]
    lecture = D.Lecture(affaire)
    (guerre,) = lu["Guerres"]
    assert guerre == ("France", [f"{G.ecrire_nombre(lecture.hommes(SAVOIE), 0)} contre {G.ecrire_nombre(lecture.hommes(FRANCE) + lecture.hommes(GENES), 0)}"])
    assert [nom for nom, _cases in lu["Vos alliés et vos guerres"]] == ["Bourgogne", "Castille"]
    convoitent = DI.convoitises(lecture, SAVOIE)
    assert [nom for nom, _cases in lu["Qui vous convoite"]] == [lus["pays"][pays] for pays, _raison, _retenues in convoitent]
    assert lu["Qui vous convoite"][0] == ("Milan", ["rien ne le retient", G.ecrire_nombre(lecture.hommes(MILAN), 0)])
    assert {nom for nom, _cases in lu["Alliances et garanties"]} == {"Bourgogne", "Castille"}
    assert lu["Vos demandes"] == [("Confédération des cantons suisses", ["alliance", "refusée"])]


# --- Les décisions ---------------------------------------------------------------------------------

def test_chaque_chose_a_trancher_a_sa_decision_la_plus_pressee_devant(affaire, lus):
    decisions = _decisions(affaire, lus)
    assert set(decisions) == {"guerre:90", "demande:0", "demande:1", "demande:2", "demande:3", "offre:0", f"evenement:famine:{JOUR}",
                              f"revolte:{MOUDON}:{JOUR - 3}", f"intrigue:{SALUCES}:{JOUR}", f"election:{JOUR + 30}", "concile:pise", f"excommunie:{JOUR}"}
    assert [d["jours"] for d in decisions.values()] == sorted(d["jours"] for d in decisions.values())
    mots = []
    for d in decisions.values():
        assert set(d) == {"cle", "titre", "icone", "ecu", "dit", "jours", "sinon", "rangees", "choix"} and d["jours"] >= 0 and d["choix"]
        cases = [{"cle": "raison:cases", "icone": None, "ecu": None, "nom": "x", "ton": "normal", "cases": c["cases"], "part": None, "bulle": {"titre": "x", "phrase": None, "lignes": []},
                  "vers": None, "agir": None, "gestes": [], "choisie": False, "place": None} for c in d["choix"]]
        mots += _controler(affaire, [*d["rangees"], *cases], [*(c["geste"] for c in d["choix"]), *_gestes(d["rangees"])], set(decisions)) + [d["titre"], d["dit"]]
        assert d["dit"][0].isupper() and d["dit"].endswith(".") and (ICONES / f"{d['icone']}.png").is_file()
    assert [m for m in mots if not m.strip() or _IDENTIFIANT.search(m)] == []
    # Ce que le monde fera sans réponse se dit ; une guerre déclarée n'attend pas de réponse.
    assert decisions[f"evenement:famine:{JOUR}"]["sinon"] and all(c["geste"]["intention"] is None for c in decisions["guerre:90"]["choix"])
    assert decisions["demande:0"]["dit"] == "La Bourgogne doit se défendre contre la Bavière et vous appelle aux armes."


def test_une_decision_garde_sa_cle_et_se_tait_une_fois_tranchee(affaire, lus):
    monde = copy.deepcopy(affaire)
    for cle, choix in (("demande:1", 1), ("offre:0", 1), (f"evenement:famine:{JOUR}", 0)):
        assert _decisions(monde, lus)[cle] == _decisions(affaire, lus)[cle]
        recevoir_intention(monde, json.loads(_decisions(monde, lus)[cle]["choix"][choix]["geste"]["intention"]))
        engine._appliquer_intentions(monde)
        assert cle not in _decisions(monde, lus)
    monde.ticks_ecoules += DS._JOURS_D_UNE_DECLARATION
    assert "guerre:90" not in _decisions(monde, lus)


def test_une_paix_qui_ne_tient_plus_ne_s_accepte_pas(affaire, lus):
    """La page le dit avec les mots du dépôt, et la refuser reste possible."""
    monde = copy.deepcopy(affaire)
    monde.propositions = [P.Proposition(0, 90, FRANCE, SAVOIE, P.Termes(P.Part(), P.Part((10433,)), 5), JOUR - 3)]
    accepter, refuser = (c["geste"] for c in _decisions(monde, lus)["offre:0"]["choix"])
    assert accepter["refus"] == _deposer(monde, accepter["intention"]) == "la terre de votre capitale ne se cède pas"
    assert refuser["refus"] is None and _deposer(monde, refuser["intention"]) is None


def _renom(monde) -> float:
    return J.etat(monde, SAVOIE, J.charger_regles())["renom"]


@pytest.mark.parametrize("cle, choix, eux, regle", [
    ("demande:0", 0, BOURGOGNE, D.APPEL_HONORE), ("demande:0", 1, BOURGOGNE, D.APPEL_REFUSE), ("demande:1", 0, FLORENCE, D.ALLIANCE),
    ("demande:1", 1, FLORENCE, None), ("demande:3", 0, FRANCE, D.HOMMAGE_DETOURNE), ("demande:3", 1, FRANCE, None)])
def test_ce_qu_une_reponse_annonce_est_ce_que_le_monde_fait(affaire, lus, cle, choix, eux, regle):
    """Les cases d'une réponse : ce que l'autre en pensera, et ce que notre Renom y perd. `regle` : la raison qu'elle ajoute à
    son opinion ; ce qui en découle ailleurs (un ennemi commun) n'est pas son fait."""
    monde = copy.deepcopy(affaire)
    dit = _decisions(monde, lus)[cle]["choix"][choix]
    annonce = {c["icone"]: _nombre(c["texte"]) for c in dit["cases"]}
    avant, renom = {r["regle"] for r in D.Lecture(monde).raisons(eux, SAVOIE)}, _renom(monde)
    recevoir_intention(monde, json.loads(dit["geste"]["intention"]))
    engine._appliquer_intentions(monde)
    gagnees = {r["regle"]: r["points"] for r in D.Lecture(monde).raisons(eux, SAVOIE) if r["regle"] not in avant}
    assert (regle in gagnees or regle is None) and gagnees.get(regle, 0) == pytest.approx(annonce.get("Diplomatie/opinion", 0))
    assert _renom(monde) - renom == pytest.approx(annonce.get("BarreDuPays/renom", 0))
    assert (SAVOIE in D.Lecture(monde).allies(eux)) == ((cle, choix) in {("demande:0", 0), ("demande:1", 0)})


def test_les_reponses_a_un_evenement_disent_leur_cout(affaire, lus):
    """Le grain que la réponse prend au grenier est celui qu'elle annonce."""
    monde = copy.deepcopy(affaire)
    (choix,) = [c for c in _decisions(monde, lus)[f"evenement:famine:{JOUR}"]["choix"] if any(x["icone"] == "BarreDuPays/grain" for x in c["cases"])][:1]
    avant = monde.greniers[SAVOIE]["nourriture"]
    recevoir_intention(monde, json.loads(choix["geste"]["intention"]))
    engine._appliquer_intentions(monde)
    from sim.province_servie import ecrire_masse
    pris = avant - monde.greniers[SAVOIE]["nourriture"]
    assert pris > 0 and next(x["texte"] for x in choix["cases"] if x["icone"] == "BarreDuPays/grain") == f"−{ecrire_masse(pris)}"


# --- Le service --------------------------------------------------------------------------------------

def test_lire_ne_change_pas_le_monde_et_le_service_sert_les_pages(affaire, lus):
    monde = copy.deepcopy(affaire)
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    assert len(list(_toutes(monde, lus))) > 40 and _decisions(monde, lus)
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant
    with _service_local() as (serveur, port):
        for chemin, attendue in ((f"/page?maison={SAVOIE}&nom=tresor", ("tresor", None)), (f"/page?maison={SAVOIE}&nom=pays&sujet={FRANCE}", ("pays", FRANCE))):
            statut, lue, _ = requete_service(port, chemin)
            assert statut == 200 and lue == json.loads(json.dumps(PG.document_de_la_page(serveur.world, SAVOIE, *attendue)))
        statut, lue, _ = requete_service(port, f"/decisions?maison={SAVOIE}")
        assert statut == 200 and lue == json.loads(json.dumps(PG.document_des_decisions(serveur.world, SAVOIE)))
        for chemin, attendu, mot in (("/page", 400, "paramètres"), (f"/page?maison={SAVOIE}", 400, "nom"), (f"/page?maison={SAVOIE}&nom=tresor&nom=pays", 400, "une fois"),
                                     (f"/page?maison={SAVOIE}&nom=tresor&couleur=x", 400, "couleur"), ("/page?maison=x&nom=tresor", 404, "maison"),
                                     (f"/page?maison={SAVOIE}&nom=x", 404, "page inconnue"), (f"/page?maison={SAVOIE}&nom=pays&sujet=x", 404, "pays inconnu"),
                                     ("/decisions", 400, "maison"), ("/decisions?maison=x", 404, "maison")):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and mot in refus["erreur"], (chemin, refus)


def test_un_monde_sans_monnaie_sert_ses_pages_sans_tresor(depart, lus):
    monde = copy.deepcopy(depart)
    monde.monnaie = None
    assert MO.monnaie_de(monde) is None
    assert _document(monde, "bandeau", lus)["sections"] == [] and _document(monde, "tresor", lus)["sections"][0]["vide"]
    assert not [g for g in _document(monde, "pays", lus, sujet=FRANCE)["sections"][0]["gestes"] if g["intention"] and "cadeau" in g["intention"]]
