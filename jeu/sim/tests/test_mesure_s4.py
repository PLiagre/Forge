import dataclasses
import json
import pathlib
import time
from types import SimpleNamespace

import pytest

from sim import diplomatie, guerre, paix
from sim.tests.mesure_des_annees import MesureDesAnnees

SORTIES = pathlib.Path(__file__).resolve().parents[2] / "mesures"
VARIANTES = {
    "a-livre": {},
    "b-m35": {"guerre": {"ia_jours_de_marche_max": 35}},
}


@pytest.mark.longue
@pytest.mark.parametrize("graine", [0, 1, 2, 3])
@pytest.mark.parametrize("variante", list(VARIANTES))
def test_mesure(variante, graine, monkeypatch):
    v = VARIANTES[variante]
    for module, cle in ((guerre, "guerre"), (paix, "paix")):
        if cle in v:
            neuves = dataclasses.replace(module.charger_regles(), **v[cle])
            monkeypatch.setattr(module, "charger_regles", lambda *a, neuves=neuves: neuves)
    if "diplomatie" in v:
        regles = diplomatie.charger_regles()
        autres = SimpleNamespace(**{**vars(regles), "ia": {**regles.ia, **v["diplomatie"]}})
        monkeypatch.setattr(diplomatie, "charger_regles", lambda: autres)
    debut = time.perf_counter()
    m = MesureDesAnnees(graine, 10, lambda t: print(t, flush=True))
    SORTIES.mkdir(exist_ok=True)
    (SORTIES / f"{variante}-graine-{graine}.json").write_text(json.dumps({"secondes": time.perf_counter() - debut, **m.document()}, ensure_ascii=False))
