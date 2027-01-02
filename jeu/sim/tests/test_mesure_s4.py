import json
import pathlib
import time

import pytest

from sim import departs
from sim.tests.mesure_des_annees import MesureDesAnnees

SORTIES = pathlib.Path(__file__).resolve().parents[2] / "mesures"
RESTE = {"bourg": True, "borne": 365}
VARIANTES = {
    "a-reste": RESTE,
    "b-tous": RESTE | {"tous": True},
    "c-reste-appel": RESTE | {"appel": True},
    "d-casernes": RESTE | {"casernes": True},
    "e-casernes-cause": RESTE | {"casernes": True, "cause": 30},
    "f-casernes-cause-vendre": RESTE | {"casernes": True, "cause": 30, "vendre": 18},
}


@pytest.mark.longue
@pytest.mark.parametrize("graine", [0, 1])
@pytest.mark.parametrize("variante", list(VARIANTES))
def test_mesure(variante, graine, monkeypatch):
    for cle, valeur in VARIANTES[variante].items():
        monkeypatch.setitem(departs.S4, cle, valeur)
    debut = time.perf_counter()
    m = MesureDesAnnees(graine, 10, lambda t: print(t, flush=True))
    SORTIES.mkdir(exist_ok=True)
    (SORTIES / f"{variante}-graine-{graine}.json").write_text(json.dumps({"secondes": time.perf_counter() - debut, **m.document()}, ensure_ascii=False))
