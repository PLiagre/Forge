"""Deux instances sur le même dossier se comportent comme deux processus."""

from __future__ import annotations

import pytest

from atelier.verrous import VerrouOccupe, Verrous


def test_un_verrou_pris_par_un_passage_ne_se_prend_pas_ailleurs(tmp_path):
    a, b = Verrous(tmp_path), Verrous(tmp_path)
    assert a.prendre("ville") and a.prendre("ville"), "un passage qui tient déjà son verrou le garde"
    assert not b.prendre("ville") and b.prendre("simulation")
    a.lacher("ville")
    assert b.prendre("ville")


def test_un_verrou_lache_par_un_processus_mort_se_reprend(tmp_path):
    a = Verrous(tmp_path)
    assert a.prendre("ville")
    for f in a._tenus.values():
        f.close()
    assert Verrous(tmp_path).prendre("ville")


def test_tenir_attend_son_tour_puis_renonce(tmp_path):
    a, b = Verrous(tmp_path), Verrous(tmp_path)
    b.ATTENTE_ENTRE_ESSAIS = 0.01
    with a.tenir("git"):
        with pytest.raises(VerrouOccupe, match="git"), b.tenir("git", attente=0.05):
            pass
    with b.tenir("git", attente=0.05):
        pass
