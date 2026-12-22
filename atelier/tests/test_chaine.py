"""Un passage de chaîne, sur un GitHub et un git dictés."""

from __future__ import annotations

from datetime import datetime, timedelta
import json

import pytest

from atelier import agents
from atelier.agents import Resultat
from atelier.chaine import Passage, charger
from atelier.verrous import Verrous
from conftest import RACINE
from test_feuille import ecrire

MARDI = datetime(2026, 12, 22, 9, 0)
DIMANCHE = datetime(2026, 12, 27, 9, 0)


class Monde:
    """Ce que git et gh répondent, l'heure qu'il est, et les appels reçus."""

    def __init__(self, tmp_path):
        self.depot, self.etat = tmp_path / "depot", tmp_path / "etat"
        self.cap = ecrire(("S1", "à faire"), ("S2", "à faire"), ("V1", "à faire"))
        self.variables: dict[str, str] = {}
        self.fusionnees: list[str] = []
        self.arrets: list[str] = []
        self.sale = ""
        self.maintenant = MARDI
        self.commandes: list[list[str]] = []
        self.appels: list[agents.Appel] = []
        self.pendant = lambda: None
        self.rendu = Resultat(0, texte="fait")

    def lancer(self, commande, cwd):
        self.commandes.append(commande)
        if commande[:2] == ["git", "show"]:
            return self.cap
        if commande[:2] == ["git", "status"]:
            return self.sale
        if commande[:3] == ["git", "worktree", "add"]:
            (self.depot / commande[-2]).mkdir(parents=True)
            (self.depot / commande[-2] / ".git").write_text("")
        if commande[:2] == ["gh", "api"]:
            return json.dumps({"variables": [{"name": n, "value": v} for n, v in self.variables.items()]})
        if commande[:3] == ["gh", "issue", "list"]:
            return json.dumps([{"title": t} for t in self.arrets])
        if commande[:3] == ["gh", "pr", "list"]:
            return json.dumps([{"headRefName": b} for b in self.fusionnees])
        if commande[:3] == ["gh", "issue", "create"]:
            self.arrets.append(commande[commande.index("--title") + 1])
        return ""

    def invoquer(self, appel, cwd, delai, trace):
        self.appels.append(appel)
        self.pendant()
        return self.rendu

    def passer(self, nom="simulation"):
        return Passage(charger(RACINE), nom, self.depot, self.etat, lancer=self.lancer, invoquer=self.invoquer,
                       maintenant=lambda: self.maintenant).passer()

    def livrer(self, cle):
        self.cap = self.cap.replace(f"Titre de {cle}\n\nÉtat : à faire", f"Titre de {cle}\n\nÉtat : livrée")


@pytest.fixture
def monde(tmp_path):
    return Monde(tmp_path)


def test_une_fonctionnalite_se_mene_dans_une_seule_session_jusqu_a_sa_livraison(monde):
    assert monde.passer().startswith("APPEL — S1")
    assert monde.passer().startswith("APPEL — S1")
    premier, second = monde.appels
    assert "S1 — Titre de S1" in premier.consigne and not premier.reprendre
    assert second.session == premier.session and second.reprendre

    monde.livrer("S1")
    assert "livré aujourd'hui : S1" in monde.passer()
    assert len(monde.appels) == 2

    monde.maintenant += timedelta(days=1)
    assert monde.passer().startswith("APPEL — S2")
    assert monde.appels[-1].session != premier.session and not monde.appels[-1].reprendre


def test_livree_la_veille_au_soir_ne_prend_pas_la_journee_suivante(monde):
    monde.passer()
    monde.livrer("S1")
    monde.maintenant += timedelta(days=1)
    assert monde.passer().startswith("APPEL — S2")


def test_chaque_chaine_prend_sa_lettre_ses_modeles_et_sa_machine(monde):
    monde.passer("simulation")
    monde.passer("ville")
    simulation, ville = monde.appels
    assert simulation.modele == ville.modele == "claude-opus-5-6"
    assert simulation.sous_agents["developpeur"]["model"] == simulation.modele_sous_agents == "claude-sonnet-5-6"
    assert "V1 — Titre de V1" in ville.consigne and "Unity" in ville.consigne
    assert not ville.sous_agents and ville.modele_sous_agents == "claude-opus-5-6"


def test_une_attente_ne_compte_ni_appel_ni_jour(monde):
    monde.rendu = Resultat(1, attente=True, raison="quota épuisé")
    for _ in range(20):
        assert monde.passer().startswith("ATTENTE")
        monde.maintenant += timedelta(hours=12)
    monde.rendu = Resultat(0, texte="fait")
    assert monde.passer().startswith("APPEL — S1")
    assert not monde.arrets and len({a.session for a in monde.appels}) == 1


def test_les_appels_du_jour_sont_bornes(monde):
    for _ in range(8):
        assert monde.passer().startswith("APPEL")
    assert "la suite demain" in monde.passer()
    monde.maintenant += timedelta(days=1)
    assert monde.passer().startswith("APPEL")


def test_trois_jours_sans_fusion_previennent_le_proprietaire_et_passent_a_la_suite(monde):
    for _ in range(3):
        assert monde.passer().startswith("APPEL — S1")
        monde.maintenant += timedelta(days=1)
    assert monde.passer().startswith("ARRÊT — S1")
    assert monde.arrets == ["S1 n'avance plus"]
    assert monde.passer().startswith("APPEL — S2")


def test_une_pr_fusionnee_remet_le_compte_a_zero(monde):
    for jour in range(6):
        assert monde.passer().startswith("APPEL — S1")
        monde.maintenant += timedelta(days=1)
        if jour == 2:
            # Une branche S10 n'est pas un progrès de S1.
            monde.fusionnees += ["direct/s1-la-regle", "direct/s10-autre"]
    assert monde.passer().startswith("ARRÊT — S1")


@pytest.mark.parametrize("valeur,arretee", [("non", True), ("Non", True), ("oui", False), (None, False)])
def test_l_interrupteur_du_proprietaire(monde, valeur, arretee):
    if valeur:
        monde.variables["VPS_ACTIF"] = valeur
    assert ("en pause" in monde.passer()) == arretee
    assert monde.passer("ville").startswith("APPEL"), "chaque chaîne a son interrupteur"


def test_un_passage_en_cours_fait_partir_le_suivant(monde):
    pendant = []
    monde.pendant = lambda: pendant.append((Verrous(monde.etat / "verrous").prendre("simulation"),
                                            Verrous(monde.etat / "verrous").prendre("ville")))
    monde.passer()
    assert pendant == [(False, True)], "les deux chaînes tournent ensemble, jamais deux fois la même"


def test_la_session_est_gardee_avant_l_appel(monde):
    def couper():
        raise KeyboardInterrupt
    monde.pendant = couper
    with pytest.raises(KeyboardInterrupt):
        monde.passer()
    monde.pendant = lambda: None
    monde.passer()
    assert monde.appels[0].session == monde.appels[1].session


def test_un_travail_laisse_en_route_est_garde_avant_une_fonctionnalite_neuve(monde):
    monde.passer()
    monde.sale = " M jeu/sim/engine.py"
    monde.commandes.clear()
    monde.passer()
    assert not any("commit" in c for c in monde.commandes), "la même fonctionnalité garde son worktree tel quel"
    monde.livrer("S1")
    monde.maintenant += timedelta(days=1)
    monde.commandes.clear()
    monde.passer()
    gestes = [c[1] for c in monde.commandes if c[0] == "git"]
    assert gestes.index("commit") < len(gestes) - 1 - gestes[::-1].index("checkout")
    assert any(c[:3] == ["git", "checkout", "-b"] and c[3].startswith("secours/") for c in monde.commandes)


def test_avant_l_heure_rien_ne_part(monde):
    monde.maintenant = MARDI.replace(hour=5, minute=59)
    assert monde.passer().startswith("RIEN") and not monde.commandes


def test_la_feuille_se_met_a_jour_une_fois_par_semaine(monde):
    assert monde.passer("feuille").startswith("RIEN") and not monde.appels
    monde.maintenant = DIMANCHE
    assert monde.passer("feuille").startswith("APPEL")
    assert "roadmap/2026-12-27" in monde.appels[0].consigne
    # Le lundi finit ce que le dimanche n'a pas fusionné, dans la même session.
    monde.maintenant = DIMANCHE + timedelta(days=1)
    assert monde.passer("feuille").startswith("APPEL")
    assert monde.appels[1].session == monde.appels[0].session and monde.appels[1].reprendre
    monde.fusionnees = ["roadmap/2026-12-27"]
    assert "fusionnée" in monde.passer("feuille")
    monde.maintenant = DIMANCHE + timedelta(days=7)
    monde.fusionnees = []
    assert monde.passer("feuille").startswith("APPEL")
    assert monde.appels[2].session != monde.appels[0].session
