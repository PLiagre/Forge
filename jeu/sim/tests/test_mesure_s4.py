import json
import pathlib
import time

import pytest

from sim import departs
from sim.tests.mesure_des_annees import MesureDesAnnees

SORTIES = pathlib.Path(__file__).resolve().parents[2] / "mesures"
VARIANTES = {
    "borne": {"bourg": False, "borne": 365, "perte": 0.0, "appel": False},
    "bourg-borne": {"bourg": True, "borne": 365, "perte": 0.0, "appel": False},
    "bourg-borne-perte": {"bourg": True, "borne": 365, "perte": 0.3, "appel": False},
    "bourg-borne-perte-appel": {"bourg": True, "borne": 365, "perte": 0.3, "appel": True},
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
