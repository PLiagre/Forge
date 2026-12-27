"""La saison et le temps qu'il fait (`sim/temps.py`, `GET /temps`).

- Le temps se lit et n'agit sur rien : lire ne change ni le monde ni ses tirages, et le même jour rend le même ciel.
- Il est plausible sur toute la carte : le plus froid en hiver, la neige quand il gèle, la pluie où il pleut.
- La saison et sa récolte sont celles du moteur.
"""
import copy
import json
from pathlib import Path
import random
import tomllib

import pytest

import sim.constants as c
from sim import temps as T
from sim.champ import SAISONS, saison_du_jour
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.world import World

CHAMBERY, BERGEN, LE_CAIRE = 10433, 10104, 8992
AN = c.CALENDAR_DAYS_PER_YEAR
FIGEE = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/temps-chambery.json"


@pytest.fixture(scope="module")
def monde():
    return World.charger(rng_seed=0)


def _annee(monde, cell_id, graine=0):
    return [T.temps_du_jour(monde.carte[cell_id], cell_id, tick, graine) for tick in range(AN)]


def _document():
    with open(T._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def test_lire_le_temps_ne_change_ni_le_monde_ni_ses_tirages(monde):
    avant, etat = json.dumps(monde.to_dict(), sort_keys=True), random.getstate()
    lu = T.document_du_temps(monde, CHAMBERY)
    assert T.document_du_temps(monde, CHAMBERY) == lu
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant and random.getstate() == etat
    # Une autre graine, une autre terre ou une autre année ont un autre ciel.
    annee = _annee(monde, CHAMBERY)
    assert annee == _annee(monde, CHAMBERY)
    fiche = monde.carte[CHAMBERY]
    for autre in (_annee(monde, CHAMBERY, graine=1), _annee(monde, BERGEN),
                  [T.temps_du_jour(fiche, CHAMBERY, AN + tick) for tick in range(AN)]):
        assert sum(a.ciel != b.ciel for a, b in zip(annee, autre)) > AN // 4


def test_l_hiver_est_froid_et_la_neige_tombe_quand_il_gele(monde):
    vus = set()
    for cid in sorted(monde.carte)[::20]:
        fiche = monde.carte[cid]
        normales = [T.normale_c(fiche, jour) for jour in range(1, AN + 1)]
        assert saison_du_jour(1 + normales.index(min(normales))) == "hiver"
        assert saison_du_jour(1 + normales.index(max(normales))) == "ete"
        for temps in _annee(monde, cid):
            vus.add(temps.ciel)
            assert not (temps.ciel in (T.NEIGE, T.GEL) and temps.temperature_c > 5), (cid, temps)
            assert not (temps.ciel in (T.ORAGE, T.CHALEUR) and temps.temperature_c < 12), (cid, temps)
    assert vus == set(T.CIELS)


def test_il_pleut_ou_il_pleut_et_un_ciel_tient_quelques_jours(monde):
    mouilles = {cid: sum(t.ciel in (T.PLUIE, T.ORAGE, T.NEIGE) for t in _annee(monde, cid)) for cid in (BERGEN, CHAMBERY, LE_CAIRE)}
    assert mouilles[BERGEN] > 2 * mouilles[CHAMBERY] > 0 and mouilles[CHAMBERY] > 10 * mouilles[LE_CAIRE]
    sans_pluie = {**monde.carte[CHAMBERY], "pluie_mm_par_an": 0}
    assert not {T.temps_du_jour(sans_pluie, CHAMBERY, t).ciel for t in range(AN)} & {T.PLUIE, T.ORAGE, T.NEIGE, T.COUVERT, T.BROUILLARD}
    annee = _annee(monde, CHAMBERY)
    changements = [t for t in range(1, AN) if annee[t].ciel != annee[t - 1].ciel]
    assert changements and all(b - a >= 2 for a, b in zip(changements, changements[1:]))


def test_le_document_dit_la_saison_du_moteur_et_les_mois_de_l_annee(monde):
    fiche, lue = monde.carte[CHAMBERY], T.document_du_temps(monde, CHAMBERY)
    climat = fiche["climat"]
    duree = c.duree_jour_h(1, climat["duree_jour_solstice_ete_h"], climat["duree_jour_solstice_hiver_h"])
    assert lue["recolte"] == pytest.approx(c.facteur_saison(duree), abs=1e-3) and lue["jour_h"] == pytest.approx(duree, abs=0.05)
    mois = lue["mois"]
    assert [m["premier_jour"] for m in mois] == [1, *(m["dernier_jour"] + 1 for m in mois[:-1])] and mois[-1]["dernier_jour"] == AN
    assert [m["saison"] for m in mois] == [saison_du_jour(m["premier_jour"]) for m in mois] == [saison_du_jour(m["dernier_jour"]) for m in mois]
    assert {m["saison"] for m in mois} == set(SAISONS)
    assert max(mois, key=lambda m: m["recolte"])["saison"] == "ete" and min(mois, key=lambda m: m["recolte"])["saison"] == "hiver"


@pytest.mark.parametrize("chemin, valeur, mot", [
    (("ciels", "neige"), "", "ciels.neige"), (("saisons",), {"hiver": "Hiver"}, "saisons"),
    (("episodes", "coupe_jours"), [0, 6], "episodes"), (("episodes", "coupe_jours"), [2, 8], "episodes"),
    (("temperature", "moyenne"), [[15.0, 10.0], [14.0, 12.0]], "temperature.moyenne"),
    (("temperature", "relief", "montagne"), "haut", "temperature.relief.montagne"),
    (("pluie", "part_au_plus"), 1.5, "pluie.part_au_plus"), (("pluie", "mm_par_jour"), 0, "mm_par_jour"),
    (("sec", "ete"), {"soleil": 0, "eclaircies": 0}, "sec.ete"), (("sec", "gel_sous"), 40, "gel_sous"),
])
def test_une_donnee_fausse_est_refusee_en_la_nommant(chemin, valeur, mot):
    T.lire_regles(_document())
    document = _document()
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(T.TempsInvalide, match=mot.replace(".", r"\.")):
        T.lire_regles(document)


def test_le_service_sert_le_temps_de_chaque_terre(monde):
    with _service_local() as (serveur, port):
        statut, lue, _ = requete_service(port, f"/temps?cell={CHAMBERY}")
        assert statut == 200 and lue == json.loads(json.dumps(T.document_du_temps(serveur.world, CHAMBERY)))
        for chemin, attendu in (("/temps", 400), ("/temps?cell=x", 400), ("/temps?cell=1", 404)):
            statut, refus, _ = requete_service(port, chemin)
            assert statut == attendu and "cell" in refus["erreur"]


def reponse_figee():
    """Chambéry un jour de chaque saison."""
    monde = copy.copy(World.charger(rng_seed=0))
    reponse = {}
    for tick in (32, 120, 210, 300):
        monde.ticks_ecoules = tick
        reponse[saison_du_jour(tick + 1)] = T.document_du_temps(monde, CHAMBERY)
    return reponse


def test_la_reponse_figee_des_tests_d_unity_est_celle_du_service():
    """Elle se refait par `py -c "from sim.tests.test_temps import figer; figer()"`, depuis `jeu/`."""
    reponse = reponse_figee()
    assert set(reponse) == set(SAISONS)
    assert json.loads(FIGEE.read_text(encoding="utf-8")) == reponse


def figer():
    FIGEE.write_text(json.dumps(reponse_figee(), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
