"""Ce qu'un écran offre, le monde l'accepte : un joueur au hasard le vérifie geste après geste."""

import json

import pytest

import joueur_au_hasard
from joueur_au_hasard import SAVOIE, Joueur
from sim import pages, service

JOURS, SORTES = 240, 12


@pytest.mark.longue
@pytest.mark.parametrize("riche", (False, True), ids=("pauvre", "riche"))
def test_tout_geste_offert_est_accepte(riche):
    joueur = Joueur(graine=2, riche=riche)
    for _ in range(JOURS):
        joueur.un_jour()
    joueur.fermer()
    assert (joueur.refuses, joueur.erreurs) == ([], [])
    assert len(joueur.faits) >= SORTES, joueur.faits


@pytest.fixture
def joueur():
    joueur = Joueur(graine=1)
    yield joueur
    joueur.fermer()


def test_un_geste_offert_a_tort_et_une_page_en_erreur_se_voient(joueur, monkeypatch):
    """Une page qui allume un réglage que le monde ne connaît pas, une autre qui ne sait pas répondre : les deux se comptent."""
    vraie = service.document_de_la_page

    def fautive(monde, maison, nom, sujet=None, **lus):
        if nom == "bandeau":
            raise KeyError("trou")
        page = vraie(monde, maison, nom, sujet, **lus)
        if nom == "tresor":
            for r in (r for s in page["sections"] for r in s["rangees"]):
                r["agir"] = None if r["agir"] is None else r["agir"] | {"refus": None, "intention": json.dumps(
                    {"type": "fixer_impot", "maison": SAVOIE, "niveau": "inconnu"})}
        return page

    monkeypatch.setattr(service, "document_de_la_page", fautive)
    monkeypatch.setattr(joueur.hasard, "sample", lambda choses, n: [c for c in choses if c == ("page tresor", "fixer_impot")] or list(choses)[:n])
    joueur.un_jour()
    assert {(nom, erreur) for _tick, nom, _sujet, erreur in joueur.erreurs} == {("bandeau", "KeyError('trou')")}
    assert [i["type"] for _tick, i, refus in joueur.refuses if refus] == ["fixer_impot"] * joueur_au_hasard.GESTES


def test_ses_reponses_portent_chaque_page(joueur):
    joueur.un_jour()
    reponses = json.loads(json.dumps(joueur.reponses()))
    assert {f"page_{nom}" for nom in pages.noms_des_pages() if nom not in pages.PAGES_D_UN_SUJET} <= set(reponses)
    assert set(reponses["provinces"]) > {str(cid) for cid in joueur._provinces()} and all(reponses[f"des_{nom}"] for nom in pages.PAGES_D_UN_SUJET)
