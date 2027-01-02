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
VARIANTES = {
    "a-g60": GUERRE | {"guerre_en_cours": -60.0},
    "b-g60-p5": GUERRE | {"guerre_en_cours": -60.0, "annees": 5},
    "c-g80-p5": GUERRE | {"guerre_en_cours": -80.0, "annees": 5},
    "d-g60-p3": GUERRE | {"guerre_en_cours": -60.0, "annees": 3},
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
        neuves = dataclasses.replace(regles, guerre_en_cours=VARIANTES[variante]["guerre_en_cours"])
        monkeypatch.setattr(paix, "charger_regles", lambda *a: neuves)
    if "annees" in VARIANTES[variante]:
        autres = dataclasses.replace(de_guerre, ia_annees_de_paix=VARIANTES[variante]["annees"])
        monkeypatch.setattr(guerre, "charger_regles", lambda *a: autres)
    debut = time.perf_counter()
    m = MesureDesAnnees(graine, 10, lambda t: print(t, flush=True))
    SORTIES.mkdir(exist_ok=True)
    (SORTIES / f"{variante}-graine-{graine}.json").write_text(json.dumps({"secondes": time.perf_counter() - debut, **m.document()}, ensure_ascii=False))
