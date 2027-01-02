import json
import pathlib
import time

import pytest

from sim.tests.mesure_des_annees import MesureDesAnnees

SORTIES = pathlib.Path(__file__).resolve().parents[2] / "mesures"


@pytest.mark.longue
@pytest.mark.parametrize("graine", [0, 1])
def test_mesure(graine):
    debut = time.perf_counter()
    m = MesureDesAnnees(graine, 10, lambda t: print(t, flush=True))
    SORTIES.mkdir(exist_ok=True)
    (SORTIES / f"graine-{graine}.json").write_text(json.dumps({"secondes": time.perf_counter() - debut, **m.document()}, ensure_ascii=False))
