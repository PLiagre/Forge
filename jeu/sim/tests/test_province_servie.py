"""La province servie d'un seul tenant (`sim/province_servie.py`, `GET /province`).

- Un refus est `None` exactement quand le dépôt accepte le geste au même instant, et ses mots ne montrent aucun identifiant.
- Ce qu'on lit est le monde : la récolte et le prélèvement par jour sont ceux du registre des flux, un bâtiment
  passe d'absent à commandé, en chantier puis bâti, et les modificateurs rendent les totaux du moteur.
- Lire ne change pas le monde.
"""
import copy
import json
from pathlib import Path
import random
import re

import pytest

import sim.constants as c
from sim import batiments as B, engine, flux, jauges as J, modificateurs as M, peste as X, province_servie as P
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.noms import noms_depuis_monde
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE
SAVOIE, CHAMBERY, TERRE_DE_GENEVE = "grande-12", 10433, 10434
FIGEES = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests"
FIGEE = "provinces-savoie.json"
JOURS = 12


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def noms(depart):
    return noms_depuis_monde(depart)


@pytest.fixture(scope="module")
def joue(depart):
    monde, rng = copy.deepcopy(depart), random.Random(0)
    for numero in range(JOURS):
        J.avant_le_tick(monde)
        engine.tick(monde, rng, numero)
    return monde


def _lire(monde, noms, cell_id, maison=SAVOIE):
    return P.document_de_la_province(monde, cell_id, noms[cell_id], maison)


def _batir(cell_id, nature, maison=SAVOIE):
    return {"type": "batir_dans_une_province", "maison": maison, "cell": cell_id, "nature": nature}


def _ameliorer(cell_id, maison=SAVOIE):
    return {"type": "ameliorer_une_province", "maison": maison, "cell": cell_id}


def _accepte(monde, intention) -> bool:
    try:
        recevoir_intention(copy.deepcopy(monde), intention)
    except IntentionRefusee:
        return False
    return True


def _provinces(monde):
    """Chambéry, une province dont le bourg est à un vassal, une d'un autre pays et, s'il y en a, une sans maître."""
    par_tenue = {}
    for cid in sorted(monde.cells):
        par_tenue.setdefault(P.tenue_du_bourg(monde, SAVOIE, cid), cid)
    assert {P.A_VOUS, P.A_UN_VASSAL, P.A_UN_AUTRE} <= set(par_tenue)
    return par_tenue


def _riche(monde, plume=100.0):
    """La Savoie avec la Plume d'une amélioration : au premier jour, elle n'en a pas."""
    monde = copy.deepcopy(monde)
    monde.jauges[SAVOIE] = {**J.etat(monde, SAVOIE, J.charger_regles()), "plume": plume}
    return monde


def test_un_refus_servi_est_celui_du_depot(joue, noms):
    vus = {True: 0, False: 0}
    pauvre = _riche(joue)
    pauvre.greniers[SAVOIE][NOURRITURE] = 1500.0
    for monde in (joue, _riche(joue), pauvre):
        for cid in _provinces(monde).values():
            lue = _lire(monde, noms, cid)
            gestes = [(b["refus"], _batir(cid, b["nature"])) for b in lue["batiments"]]
            for refus, intention in [*gestes, (lue["amelioration"]["refus"], _ameliorer(cid))]:
                assert (refus is None) == _accepte(monde, intention), (cid, intention, refus)
                assert refus is None or not re.search(r"\d{4,}|grande-|plausible-|\bNone\b", refus), refus
                vus[refus is None] += 1
    assert vus[True] and vus[False]
    # 1 500 kg paient la grange, pas le moulin : le refus dit ce qui manque.
    moulin = next(b for b in _lire(pauvre, noms, CHAMBERY)["batiments"] if b["nature"] == "moulin")
    assert moulin["refus"] == "il manque 300 kg de grain à votre grenier" and moulin["cout_kg"] == 1800


def test_la_declaration_suit_le_depot_et_se_tait_dans_son_pays(joue, noms):
    tenues = _provinces(joue)
    assert _lire(joue, noms, tenues[P.A_VOUS])["declaration"] is None
    assert _lire(joue, noms, tenues[P.A_UN_VASSAL])["declaration"] is None
    issues = set()
    # Un échantillon de l'Europe, et le siège de la France, à qui la Savoie dispute une terre.
    for cid in [*sorted(joue.cells)[::40], next(m.cell_id for m in joue.maisons if m.id == "grande-3")]:
        lue = _lire(joue, noms, cid)
        if lue["tenue"] != P.A_UN_AUTRE:
            continue
        declaration = lue["declaration"]
        attendu = _accepte(joue, {"type": "declarer_guerre", "maison": SAVOIE, "cible": lue["seigneur"]["id"]})
        assert (declaration["refus"] is None) == attendu == (declaration["raison"] is not None)
        issues.add(attendu)
    assert issues == {True, False}


def test_le_grain_par_jour_est_celui_du_registre(depart, joue, noms):
    avant = _lire(depart, noms, CHAMBERY)["grain"]
    assert avant["jours"] == 0 and avant["mange_par_jour_kg"] > 0
    assert all(avant[f"{cle}_par_jour_kg"] is None for cle in ("recolte", "preleve", "recu", "envoye"))
    grain = _lire(joue, noms, CHAMBERY)["grain"]
    cellule = joue.cells[CHAMBERY]
    assert grain["jours"] == JOURS
    recolte = sum(sum(jour.recoltes[CHAMBERY]) for jour in joue.flux.jours.values())
    assert grain["recolte_par_jour_kg"] == pytest.approx(recolte / JOURS) and recolte > 0
    preleve = sum(flux.flux_de_lieu(joue, CHAMBERY, lieu.rang)["preleve_kg"] for lieu in cellule.lieux)
    assert grain["preleve_par_jour_kg"] == pytest.approx(preleve / JOURS) and preleve > 0
    assert grain["reserve_jours"] == pytest.approx(grain["reserve_kg"] / grain["mange_par_jour_kg"])
    # Ce qu'une province a envoyé, ses voisines l'ont reçu.
    envoyeur = next(de for jour in joue.flux.jours.values() for (de, _a), kg in sorted(jour.commerce.items()) if kg > 0)
    voisines = flux.commerce_par_voisine(joue, envoyeur)
    grain = _lire(joue, noms, envoyeur)["grain"]
    envoye = sum(v["envoye_kg"] for v in voisines.values())
    assert envoye > 0 and grain["envoye_par_jour_kg"] * JOURS == pytest.approx(envoye)
    assert grain["recu_par_jour_kg"] * JOURS == pytest.approx(sum(v["recu_kg"] for v in voisines.values()))


def test_un_batiment_se_suit_du_devis_a_l_achevement(joue, noms):
    monde, rng = copy.deepcopy(joue), random.Random(1)

    def grange():
        return next(b for b in _lire(monde, noms, CHAMBERY)["batiments"] if b["nature"] == "grange")

    devis = grange()
    assert (devis["etat"], devis["cout_kg"], devis["jours"], devis["refus"]) == (P.ABSENT, 1200, 20, None)
    recevoir_intention(monde, _batir(CHAMBERY, "grange"))
    assert (grange()["etat"], grange()["cout_kg"]) == (P.COMMANDE, None)
    engine.tick(monde, rng, monde.ticks_ecoules)
    chantier = grange()
    assert chantier["etat"] == P.EN_CHANTIER and 0 < chantier["travail_fourni"] < chantier["travail_requis"] == 400
    for _ in range(devis["jours"]):
        engine.tick(monde, rng, monde.ticks_ecoules)
    assert grange()["etat"] == P.BATI
    pose = next(m for m in _lire(monde, noms, CHAMBERY)["modificateurs"] if m["nom"] == M.charger_donnees().definitions["grange"].nom)
    (effet,) = pose["effets"]
    assert (effet["bourg"], effet["ailleurs_min"], effet["ailleurs_max"]) == (-0.25, -0.25, -0.25) == tuple(
        e["valeur"] for e in devis["effets"]) * 3


def test_les_modificateurs_rendent_les_totaux_du_moteur(joue, noms):
    lue = _lire(joue, noms, CHAMBERY)["modificateurs"]
    assert lue and len({m["nom"] for m in lue}) == len(lue)
    moteur = {l["rang"]: l["grandeurs"] for l in M.document_des_modificateurs(joue)["lieux"] if l["cell_id"] == CHAMBERY}
    for grandeur, attendu in moteur[0].items():
        total = sum(e["bourg"] or 0 for m in lue for e in m["effets"] if e["grandeur"] == grandeur)
        assert total == pytest.approx(attendu["total"])
    # Une province sans pose n'en montre aucune.
    nue = next(cid for cid in sorted(joue.cells) if not any(
        p.cible[0] != "pays" and p.cible[1] == cid for p in joue.modificateurs)
        and not any(p.cible[0] == "pays" for p in joue.modificateurs))
    assert _lire(joue, noms, nue)["modificateurs"] == []


def test_l_amelioration_compte_celles_deja_deposees(joue, noms):
    monde = _riche(joue, plume=6.0)
    avant = _lire(monde, noms, CHAMBERY)["amelioration"]
    assert (avant["niveau"], avant["commandees"], avant["cout"], avant["refus"], avant["places"]) == (0, 0, 6, None, 1)
    recevoir_intention(monde, _ameliorer(CHAMBERY))
    apres = _lire(monde, noms, CHAMBERY)["amelioration"]
    assert (apres["commandees"], apres["cout"]) == (1, 9) and apres["refus"].startswith("pas assez de points de Plume")


def test_une_amelioration_dit_les_places_qu_elle_ouvre(joue, noms):
    """Une par niveau, jusqu'au plafond des données : au-delà, elle n'en ouvre plus."""
    regle, dites = B.charger_places(), []
    for niveau in range(regle.au_plus - regle.de_base + 1):
        monde = _riche(joue, plume=1.0)
        monde.niveaux_de_province = {CHAMBERY: niveau}
        lue = _lire(monde, noms, CHAMBERY)
        dites.append((lue["amelioration"]["niveau"], lue["amelioration"]["places"], lue["places"]["toutes"]))
    assert dites == [(n, int(regle.de_base + n < regle.au_plus), regle.de_base + n) for n in range(len(dites))] and len(dites) > 1


def test_lire_ne_change_pas_le_monde_et_le_service_sert_la_province(joue, noms):
    avant = json.dumps(joue.to_dict(), sort_keys=True)
    _lire(joue, noms, CHAMBERY)
    assert json.dumps(joue.to_dict(), sort_keys=True) == avant
    with _service_local() as (serveur, port):
        statut, lue, _ = requete_service(port, f"/province?cell={CHAMBERY}&maison={SAVOIE}")
        assert statut == 200
        assert lue == json.loads(json.dumps(_lire(serveur.world, serveur._noms, CHAMBERY)))
        assert (lue["nom"], lue["tenue"], lue["seigneur"]["nom"], lue["maison"]) == ("Chambéry", "vous", "Savoie", SAVOIE)
        assert sum(l["habitants"] for l in lue["lieux"]) == lue["habitants"]
        # Sans maison, la province se lit sans prix ni geste.
        _, nue, _ = requete_service(port, f"/province?cell={CHAMBERY}")
        assert (nue["tenue"], nue["maison"], nue["amelioration"], nue["declaration"]) == ("autre", None, None, None)
        types = B.charger_types()
        assert [b["nature"] for b in nue["batiments"]] == sorted(types, key=lambda n: types[n].rang) and all(b["cout_kg"] is None for b in nue["batiments"])
        for chemin, attendu, mot in (
                ("/province", 400, "cell"), (f"/province?cell={CHAMBERY}&maison=", 400, "maison"),
                ("/province?cell=1", 404, "cell"), (f"/province?cell={CHAMBERY}&maison=x", 404, "maison")):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and mot in refus["erreur"]


def _arrondi(valeur):
    """La même valeur, ses nombres au millionième : les derniers bits changent d'une machine à l'autre."""
    if isinstance(valeur, dict):
        return {cle: _arrondi(v) for cle, v in sorted(valeur.items())}
    if isinstance(valeur, list):
        return [_arrondi(v) for v in valeur]
    return round(valeur, 6) if isinstance(valeur, float) else valeur


def _achever(monde, cell_id, nature):
    """Un bâtiment de la Savoie dans cette province, dont il ne manquait qu'une journée la veille."""
    grenier = dict(monde.greniers[SAVOIE])
    pose = B.poser(monde, SAVOIE, cell_id, nature)
    monde.batiments_de_province = [B.replace(b, travail_fourni=b.travail_requis - 1) if b.identifiant == pose.identifiant else b
                                   for b in monde.batiments_de_province]
    B.avancer(monde)
    monde.greniers[SAVOIE] = grenier
    assert next(b for b in monde.batiments_de_province if b.identifiant == pose.identifiant).en_chantier is False


def reponse_figee():
    """La Savoie où tout arrive à la fois : une grange bâtie, un moulin en chantier, un marché commandé, une caserne qui
    manque de grain, une amélioration payée et une autre à payer, aucune spécialité encore ; puis Genève, à un vassal, où le
    prince fait du fromage, Paris, et Chambéry sans maison ; enfin, la peste venue, Chambéry qui l'a à ses portes, la même
    fermée, et la voisine malade."""
    monde, rng = _riche(World.charger(rng_seed=0), plume=20.0), random.Random(0)
    monde.greniers[SAVOIE][NOURRITURE] = 40000.0
    recevoir_intention(monde, _batir(CHAMBERY, "grange"))
    recevoir_intention(monde, _ameliorer(CHAMBERY))
    for numero in range(35):
        if numero == 28:
            recevoir_intention(monde, _batir(CHAMBERY, "moulin"))
        J.avant_le_tick(monde)
        engine.tick(monde, rng, numero)
    monde.greniers[SAVOIE][NOURRITURE] = 3000.0
    recevoir_intention(monde, _batir(CHAMBERY, "marche"))
    noms = noms_depuis_monde(monde)
    france = next(m.cell_id for m in monde.maisons if m.id == "grande-3")
    geneve = next(cid for cid in sorted(monde.cells) if P.tenue_du_bourg(monde, SAVOIE, cid) == P.A_UN_VASSAL)
    _achever(monde, geneve, "alpage")
    figees = {"chambery": _lire(monde, noms, CHAMBERY), "vassal": _lire(monde, noms, geneve),
                     "france": _lire(monde, noms, france), "sans_maison": _lire(monde, noms, CHAMBERY, None)}
    voisine = X._voisines(monde, CHAMBERY)[0]
    monde.peste = X.Peste(prochaine=0, vagues=1, debut=monde.ticks_ecoules)
    X._coucher(monde, voisine, None, None)
    monde.ticks_ecoules += 10
    figees |= {"aux_portes": _lire(monde, noms, CHAMBERY), "malade": _lire(monde, noms, voisine)}
    X.fermer(monde, CHAMBERY)
    return _arrondi(figees | {"fermee": _lire(monde, noms, CHAMBERY)})


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_province_servie import figer; figer()"`, depuis `jeu/`."""
    reponse = reponse_figee()
    batiments = {b["nature"]: b for b in reponse["chambery"]["batiments"]}
    assert set(batiments) == set(B.charger_types())
    assert {n: b["etat"] for n, b in batiments.items() if b["etat"] != P.ABSENT} == {
        "grange": P.BATI, "moulin": P.EN_CHANTIER, "marche": P.COMMANDE}
    assert reponse["chambery"]["places"] == {"prises": 3, "toutes": B.charger_places().dans(1)}
    fromages = next(b for b in reponse["vassal"]["batiments"] if b["nature"] == "alpage")
    assert (fromages["etat"], fromages["bien"]) == (P.BATI, "Fromages") and fromages["vente"]["florins_par_an"] > 0
    assert batiments["caserne"]["refus"].startswith("il manque") and reponse["chambery"]["amelioration"]["niveau"] == 1
    assert (reponse["vassal"]["tenue"], reponse["france"]["tenue"]) == (P.A_UN_VASSAL, P.A_UN_AUTRE)
    assert reponse["france"]["declaration"]["raison"]
    assert reponse["chambery"]["peste"] is None and reponse["aux_portes"]["peste"]["aux_portes"] and reponse["malade"]["peste"]["morts"] > 0
    assert (reponse["fermee"]["peste"]["fermee"], reponse["fermee"]["peste"]["jours_avant_ouverture"]) == (True, 40)
    assert json.loads((FIGEES / FIGEE).read_text(encoding="utf-8")) == reponse


def figer():
    (FIGEES / FIGEE).write_text(json.dumps(reponse_figee(), ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                encoding="utf-8", newline="\n")


def test_une_specialite_dit_ou_elle_se_vendrait_et_ce_qu_elle_rapporterait(joue, noms):
    from sim import biens as BI, marchandises as MS, monnaie as O, negoce as N
    monde, types = _riche(copy.deepcopy(joue)), B.charger_types()

    def ventes(cell_id=CHAMBERY, maison=SAVOIE):
        return {b["nature"]: b["vente"] for b in _lire(monde, noms, cell_id, maison)["batiments"]}

    def place(cell_id):
        grande = N.charger_regles().par_terre.get(cell_id)
        return next(e["nom"] for e in noms[cell_id]["lieux"] if e["rang"] == 0) if grande is None else grande.nom

    lues, marche = ventes(), MS.Marchandises(monde)
    rapports = {n: marche.rapport(CHAMBERY, t) for n, t in types.items() if t.produits and B.manque_a_la_terre(monde, t, CHAMBERY) is None}
    assert len(rapports) > 3 and {n for n, vente in lues.items() if vente is not None} == {n for n, rapport in rapports.items() if rapport.florins > 0} == set(rapports)
    for nature, rapport in rapports.items():
        assert (lues[nature]["marche"], lues[nature]["florins_par_an"]) == (place(rapport.ou), rapport.florins)
        assert next(b["bien"] for b in _lire(monde, noms, CHAMBERY)["batiments"] if b["nature"] == nature) == BI.charger_regles().biens[rapport.k].nom
    # Chez un autre, ou sans maison, rien ne se propose.
    france = next(m.cell_id for m in monde.maisons if m.id == "grande-3")
    assert not any(ventes(france).values()) and not any(ventes(CHAMBERY, None).values())
    # Le trésor n'en touche que l'impôt : rien sans impôt, moins du double quand il double, jamais plus que ce que le bien laisse.
    niveaux, au_tresor = O.charger_regles().niveaux, {}
    for niveau in niveaux.values():
        monde.monnaie.impots[SAVOIE] = niveau.id
        au_tresor[niveau.par_mois] = {nature: vente["au_tresor"] for nature, vente in ventes().items() if vente}
    monde.monnaie.impots.clear()
    leger = min(taux for taux in au_tresor if taux)
    assert set(au_tresor[0].values()) == {0} and 2 * leger in au_tresor
    for nature, florins in au_tresor[leger].items():
        assert 0 < florins < au_tresor[2 * leger][nature] < 2 * florins < lues[nature]["florins_par_an"]
    # Chez un vassal, l'impôt est à lui, et le prince en a sa part ; un étranger n'en a rien.
    maitre = monde.cells[TERRE_DE_GENEVE].lieux[0].maitre
    assert maitre != SAVOIE
    rente = {maison: O.impot_d_une_rente(monde, maison, TERRE_DE_GENEVE, 0, 1000) for maison in (maitre, SAVOIE, "grande-3")}
    assert rente[maitre] > 0 == rente["grande-3"]
    assert rente[SAVOIE] == pytest.approx(rente[maitre] * O.charger_regles().impot["part_due_au_suzerain"])
    # Bâtie, elle dit ce qu'elle rapporte ; les autres, que la province ne peut plus avoir, ne disent plus rien.
    promis = lues["vignoble"]
    _achever(monde, CHAMBERY, "vignoble")
    lues = ventes()
    assert {n for n, vente in lues.items() if vente is not None} == {"vignoble"}
    assert lues["vignoble"]["marche"] == promis["marche"] and lues["vignoble"]["florins_par_an"] == pytest.approx(promis["florins_par_an"], rel=0.02)
