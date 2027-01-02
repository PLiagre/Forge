import dataclasses
import json
import pathlib
import time

import pytest

from sim import departs
from sim.tests.mesure_des_annees import MesureDesAnnees

SORTIES = pathlib.Path(__file__).resolve().parents[2] / "mesures"
RESTE = {"bourg": True, "borne": 365, "tire": True, "refuges": True, "champs": True}
GUERRE = RESTE | {"casernes": True, "cause": 30, "institutions": True}
NEUVE = GUERRE | {"guerre_en_cours": -60.0, "annees": 5, "au_champ": True}
TRAITS = {"ambitieux": 0.5, "vaillant": 0.7, "craintif": 1.5}
POIDS = {"part_du_pays": 120.0, "ia_hommage_rapport_des_hommes": 2.0, "hommage": 35.0, "grain_maximum": 25.0}
TOUT = NEUVE | {"capitale": 40, "traits": TRAITS, "reclame": True, "paix": POIDS}
P3 = TOUT | {"annees": 3, "rapport": 1.1}
V = P3 | {"vendre": 2, "accueil": 0.03, "retour": 0.9, "garde": True, "neuves": True, "guerre_en_cours": -75.0,
          "paix": POIDS | {"epuisement_jours_sans_avancer": 1095}}
T3 = V | {"paix": V["paix"] | {"ia_treve_annees": 3}}
VARIANTES = {
    "a-t3": T3,
    "b-t2": V | {"paix": V["paix"] | {"ia_treve_annees": 2}},
    "c-t3-1.0": T3 | {"rapport": 1.0},
    "d-t3-p2": T3 | {"annees": 2},
}


@pytest.mark.longue
@pytest.mark.parametrize("graine", [0, 1])
@pytest.mark.parametrize("variante", list(VARIANTES))
def test_mesure(variante, graine, monkeypatch):
    for cle, valeur in VARIANTES[variante].items():
        monkeypatch.setitem(departs.S4, cle, valeur)
    from sim import guerre, paix
    regles, de_guerre = paix.charger_regles(), guerre.charger_regles()
    if "guerre_en_cours" in VARIANTES[variante]:
        neuves = dataclasses.replace(regles, guerre_en_cours=VARIANTES[variante]["guerre_en_cours"], **VARIANTES[variante].get("paix", {}))
        monkeypatch.setattr(paix, "charger_regles", lambda *a: neuves)
    if "annees" in VARIANTES[variante]:
        autres = dataclasses.replace(de_guerre, ia_annees_de_paix=VARIANTES[variante]["annees"],
                                     ia_jours_de_marche_max=VARIANTES[variante].get("marche", de_guerre.ia_jours_de_marche_max))
        monkeypatch.setattr(guerre, "charger_regles", lambda *a: autres)
    if "rapport" in VARIANTES[variante]:
        from sim import diplomatie
        les_regles = diplomatie.charger_regles()
        monkeypatch.setitem(les_regles.ia, "rapport_pour_attaquer", VARIANTES[variante]["rapport"])
        monkeypatch.setattr(diplomatie, "charger_regles", lambda *a: les_regles)
    debut = time.perf_counter()
    m = MesureDesAnnees(graine, 10, lambda t: print(t, flush=True))
    SORTIES.mkdir(exist_ok=True)
    (SORTIES / f"{variante}-graine-{graine}.json").write_text(json.dumps({"secondes": time.perf_counter() - debut, **m.document()}, ensure_ascii=False))
