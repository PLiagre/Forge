"""La province servie d'un seul tenant (`sim/province_servie.py`, `GET /province`).

- Un refus est `None` exactement quand le dépôt accepte le geste au même instant, et ses mots ne montrent aucun identifiant.
- Ce qu'on lit est le monde : la récolte et le prélèvement par jour sont ceux du registre des flux, un bâtiment
  passe d'absent à commandé, en chantier puis bâti, et les modificateurs rendent les totaux du moteur.
- Lire ne change pas le monde.
"""
import copy
import json
import random
import re

import pytest

import sim.constants as c
from sim import batiments as B, engine, flux, jauges as J, modificateurs as M, province_servie as P
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.noms import noms_depuis_monde
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.world import World

NOURRITURE = c.MARCHANDISE_NOURRITURE
SAVOIE, CHAMBERY = "grande-12", 10433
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
    assert (avant["niveau"], avant["commandees"], avant["cout"], avant["refus"]) == (0, 0, 6, None)
    recevoir_intention(monde, _ameliorer(CHAMBERY))
    apres = _lire(monde, noms, CHAMBERY)["amelioration"]
    assert (apres["commandees"], apres["cout"]) == (1, 9) and apres["refus"].startswith("pas assez de points de Plume")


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
        assert [b["nature"] for b in nue["batiments"]] == sorted(B.charger_types()) and all(b["cout_kg"] is None for b in nue["batiments"])
        for chemin, attendu, mot in (
                ("/province", 400, "cell"), (f"/province?cell={CHAMBERY}&maison=", 400, "maison"),
                ("/province?cell=1", 404, "cell"), (f"/province?cell={CHAMBERY}&maison=x", 404, "maison")):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and mot in refus["erreur"]
