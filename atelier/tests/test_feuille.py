"""La feuille de route : la vraie se lit, une mauvaise est refusée."""

from __future__ import annotations

import pytest

from atelier import feuille
from atelier.chaine import charger
from conftest import RACINE

PROMPT = "Ce que le joueur a de plus. " * 10


def ecrire(*fonctionnalites: tuple[str, str]) -> str:
    return "# CAP\n\n## Une chaîne\n\n" + "\n".join(
        f"### {cle} — Titre de {cle}\n\nÉtat : {etat}\n\n{PROMPT}\n" for cle, etat in fonctionnalites)


def test_la_vraie_feuille_de_route_donne_du_travail_a_chaque_chaine():
    lues = feuille.lire((RACINE / "CAP.md").read_text(encoding="utf-8"))
    lettres = {c["lettre"] for c in charger(RACINE)["chaines"].values()}
    assert {f.cle[0] for f in lues} == lettres, "une fonctionnalité sans chaîne, ou une chaîne sans fonctionnalité"
    for f in lues:
        assert f.etat == feuille.LIVREE or "Fini quand" in f.prompt, f"{f.cle} ne dit pas quand elle est finie"


def test_un_prompt_s_arrete_au_titre_suivant():
    lues = feuille.lire(ecrire(("S1", "livrée"), ("S2", "à faire")) + "\n## Autre partie\n\nhors du prompt")
    assert [(f.cle, f.titre, f.etat) for f in lues] == [("S1", "Titre de S1", "livrée"), ("S2", "Titre de S2", "à faire")]
    assert lues[1].prompt == PROMPT.strip()


@pytest.mark.parametrize("texte,faute", [
    ("# CAP\n", "aucune"),
    (ecrire(("S1", "bientôt")), "S1"),
    (ecrire(("S1", "à faire")).replace("État : à faire\n", ""), "S1"),
    (ecrire(("S1", "à faire")).replace(PROMPT, "fais-le"), "prompt"),
    (ecrire(("S1", "à faire"), ("S1", "à faire")), "deux fois"),
])
def test_une_feuille_qui_ne_dit_pas_clairement_quoi_faire_est_refusee(texte, faute):
    with pytest.raises(feuille.FeuilleIllisible, match=faute):
        feuille.lire(texte)


def test_la_suivante_est_celle_en_cours_puis_la_premiere_a_faire_de_la_lettre():
    lues = feuille.lire(ecrire(("S1", "livrée"), ("V1", "à faire"), ("S2", "à faire"), ("S3", "à faire")))
    assert feuille.suivante(lues, "S").cle == "S2"
    assert feuille.suivante(lues, "S", en_cours="S3").cle == "S3"
    assert feuille.suivante(lues, "S", en_cours="S1").cle == "S2"
    assert feuille.suivante(lues, "S", {"S2"}, "S2").cle == "S3"
    assert feuille.suivante(lues, "S", {"S2", "S3"}) is None
