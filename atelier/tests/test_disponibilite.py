"""La fenêtre des chaînes et du PC (`pc/disponibilite.py`) : ce qu'elle lit,
sans Windows. La fenêtre elle-même et les appels système ne se jouent pas ici.

Ce que ces tests gardent : un nom de service ou un état que `sc` écrit dans la
langue de Windows se lit pareil, chaque chaîne d'atelier.toml a son bouton, une
variable absente laisse travailler, et le lanceur nomme un fichier qui existe.
"""

from __future__ import annotations

import importlib.util
import json
import sys

import pytest

from atelier.chaine import charger
from conftest import RACINE

SCRIPT = RACINE / "pc" / "disponibilite.py"
spec = importlib.util.spec_from_file_location("disponibilite", SCRIPT)
disponibilite = importlib.util.module_from_spec(spec)
sys.modules["disponibilite"] = disponibilite
spec.loader.exec_module(disponibilite)

TASKLIST = '''"System Idle Process","0","Services","0","8 Ko"
"python.exe","41352","Console","1","119 224 Ko"
"python.exe","35420","Console","1","116 100 Ko"
"Unity.exe","9001","Console","1","2 400 000 Ko"
"UnityShaderCompiler.exe","9002","Console","1","80 000 Ko"
"Runner.Worker.exe","7000","Services","0","90 000 Ko"
"chrome.exe","1234","Console","1","300 000 Ko"
"ligne cassée"
'''


def test_les_processus_lourds_se_comptent_par_famille():
    familles, travail = disponibilite.regrouper(disponibilite.lire_tasklist(TASKLIST))
    assert familles == {"Python": [41352, 35420], "Unity": [9001, 9002]}
    assert travail


def test_sans_runner_worker_aucun_travail_n_est_en_cours():
    _, travail = disponibilite.regrouper(disponibilite.lire_tasklist('"python.exe","1","Console","1","1 Ko"\n'))
    assert not travail


def test_la_charge_est_la_part_du_temps_qui_n_est_pas_inactive():
    # Le temps noyau compte déjà l'inactif : 30 % de 1000 = 700 inactifs sur 1000.
    assert disponibilite.charge((0, 0, 0), (700, 800, 200)) == pytest.approx(30.0)
    assert disponibilite.charge((0, 0, 0), (1000, 1000, 0)) == 0.0
    assert disponibilite.charge((5, 10, 10), (5, 10, 10)) == 0.0   # aucun temps écoulé


def test_seule_une_priorite_normale_ou_plus_haute_se_rabaisse():
    d = disponibilite
    assert [d.a_baisser(c) for c in (d.NORMAL, d.ABOVE_NORMAL, d.HIGH)] == [True, True, True]
    assert [d.a_baisser(c) for c in (d.IDLE, d.BELOW_NORMAL, 0)] == [False, False, False]


@pytest.mark.parametrize("sortie", [
    # Windows en anglais, puis en français : seuls les libellés changent.
    "SERVICE_NAME: actions.runner.PLiagre-Forge.pc-forge\nDISPLAY_NAME: GitHub Actions Runner (PLiagre-Forge.pc-forge)\n"
    "        TYPE               : 10  WIN32_OWN_PROCESS\n        STATE              : 4  RUNNING\n",
    "NOM_SERVICE: actions.runner.PLiagre-Forge.pc-forge\nNOM_AFFICHAGE: GitHub Actions Runner (PLiagre-Forge.pc-forge)\n"
    "        TYPE               : 10  WIN32_OWN_PROCESS\n        ÉTAT               : 4  RUNNING\n",
])
def test_le_service_du_runner_se_lit_dans_n_importe_quelle_langue(sortie):
    assert disponibilite.noms_des_services(sortie) == ["actions.runner.PLiagre-Forge.pc-forge"]
    assert disponibilite.etat_du_service(sortie) == "RUNNING"


def test_un_service_absent_ou_sans_etat_n_invente_rien():
    assert disponibilite.noms_des_services("SERVICE_NAME: Spooler\n") == []
    assert disponibilite.etat_du_service("rien ici") is None
    assert disponibilite.etat_du_service("STATE : 1  STOPPED") == "STOPPED"


PREMIER, SECOND = "actions.runner.PLiagre-Forge.pc-forge", "actions.runner.PLiagre-Forge.pc-forge-2"


def test_les_deux_runners_du_pc_se_lisent_chacun_une_fois():
    """Le PC a deux services : n'en lire qu'un laisserait l'autre prendre les
    travaux quand on croit avoir tout arrêté."""
    sortie = (f"SERVICE_NAME: {SECOND}\nDISPLAY_NAME: GitHub Actions Runner (PLiagre-Forge.pc-forge-2)\n"
              "        STATE              : 4  RUNNING\n\n"
              "SERVICE_NAME: Spooler\n        STATE              : 4  RUNNING\n\n"
              f"SERVICE_NAME: {PREMIER}\nDISPLAY_NAME: GitHub Actions Runner (PLiagre-Forge.pc-forge)\n"
              "        STATE              : 1  STOPPED\n")
    assert disponibilite.noms_des_services(sortie) == [PREMIER, SECOND]
    assert [disponibilite.nom_court(nom) for nom in (PREMIER, SECOND)] == ["pc-forge", "pc-forge-2"]


@pytest.mark.parametrize("services, attendu", [
    ({PREMIER: "RUNNING", SECOND: "RUNNING"}, ("stop", [PREMIER, SECOND])),
    # Un seul encore en marche : c'est lui qu'on arrête, on ne relance pas l'autre.
    ({PREMIER: "STOPPED", SECOND: "RUNNING"}, ("stop", [SECOND])),
    ({PREMIER: "STOPPED", SECOND: "STOPPED"}, ("start", [PREMIER, SECOND])),
    # Un service qui change d'état ou qu'on ne sait pas lire ne se commande pas.
    ({PREMIER: "STOPPED", SECOND: "STOP_PENDING"}, ("start", [PREMIER])),
    ({PREMIER: None, SECOND: "START_PENDING"}, ("start", [])),
    ({}, ("start", [])),
])
def test_le_bouton_arrete_tout_ce_qui_tourne_puis_demarre_ce_qui_est_arrete(services, attendu):
    assert disponibilite.a_commander(services) == attendu


def test_une_seule_elevation_commande_tous_les_services_et_rien_d_autre():
    d = disponibilite
    assert d.arguments_de_cmd("stop", [PREMIER, SECOND]) == f"/c sc stop {PREMIER} & sc stop {SECOND}"
    assert d.arguments_de_cmd("start", [PREMIER]) == f"/c sc start {PREMIER}"
    # Ce qui part élevé ne porte que des noms de runner.
    assert d.arguments_de_cmd("stop", [PREMIER, "Spooler", f"{SECOND} & del x"]) == f"/c sc stop {PREMIER}"


def variables(**valeurs) -> str:
    return json.dumps({"total_count": len(valeurs), "variables": [{"name": n, "value": v} for n, v in valeurs.items()]})


@pytest.mark.parametrize("code, sortie, vps, pc", [
    (0, variables(VPS_ACTIF="non", PC_ACTIF="oui"), "non", "oui"),
    (0, variables(VPS_ACTIF=" NON\n", PC_ACTIF=""), "non", "oui"),   # une valeur vide ne met pas en pause
    (0, variables(PC_ACTIF="non", AUTRE="non"), "oui", "non"),       # variable pas encore créée
    (0, variables(), "oui", "oui"),
    (1, variables(VPS_ACTIF="non"), None, None),                     # gh a échoué : rien ne se croit
    (127, "", None, None),
    (0, "pas du JSON", None, None),
    (0, '{"message": "Not Found"}', None, None),
])
def test_une_variable_absente_laisse_travailler_et_l_illisible_ne_dit_rien(code, sortie, vps, pc):
    assert disponibilite.lire_les_interrupteurs(code, sortie) == {"VPS_ACTIF": vps, "PC_ACTIF": pc}


def test_chaque_chaine_d_atelier_toml_a_son_bouton_et_aucun_ne_commande_dans_le_vide():
    reglages = charger(RACINE)
    lus = {c["interrupteur"] for c in reglages["chaines"].values()} | {reglages["feuille"]["interrupteur"]}
    assert len(lus) >= 2
    assert set(disponibilite.INTERRUPTEURS) == lus
    assert disponibilite.VARIABLE_PC == reglages["chaines"]["ville"]["interrupteur"]
    assert disponibilite.depot_du_projet(RACINE) == "PLiagre/Forge"


@pytest.mark.parametrize("vps, pc, a_arreter, a_relancer", [
    ("oui", "oui", ["VPS_ACTIF", "PC_ACTIF"], []),
    ("non", "non", [], ["VPS_ACTIF", "PC_ACTIF"]),
    ("oui", "non", ["VPS_ACTIF"], ["PC_ACTIF"]),
    # Ce qu'on n'a pas su lire se pose quand même : rien ne reste en marche par erreur.
    (None, "non", ["VPS_ACTIF"], ["VPS_ACTIF", "PC_ACTIF"]),
])
def test_tout_arreter_et_tout_relancer_ne_posent_que_ce_qui_change(vps, pc, a_arreter, a_relancer):
    etats = {"VPS_ACTIF": vps, "PC_ACTIF": pc}
    assert disponibilite.a_basculer(etats, "non") == a_arreter
    assert disponibilite.a_basculer(etats, "oui") == a_relancer


def test_une_chaine_du_pc_relancee_sans_runner_le_dit():
    dire = disponibilite.dire_la_chaine
    arretes, un_seul = {PREMIER: "STOPPED", SECOND: "STOPPED"}, {PREMIER: "STOPPED", SECOND: "RUNNING"}
    assert "rien ne partira" in dire("PC_ACTIF", "oui", arretes)
    assert "rien ne partira" in dire("PC_ACTIF", "oui", {})
    assert dire("PC_ACTIF", "oui", un_seul).startswith("en marche")
    assert dire("PC_ACTIF", "oui", None).startswith("en marche")       # pas encore relevés : rien ne s'affirme
    assert dire("VPS_ACTIF", "oui", arretes).startswith("en marche")   # le VPS ne dépend pas des runners du PC
    assert dire("PC_ACTIF", "non", arretes).startswith("en pause")
    assert dire("VPS_ACTIF", None, arretes).startswith("état illisible")


def test_un_depot_sans_toml_retombe_sur_le_depot_par_defaut(tmp_path):
    assert disponibilite.depot_du_projet(tmp_path) == disponibilite.DEPOT_PAR_DEFAUT


def test_le_lanceur_nomme_un_fichier_qui_existe_et_les_workflows_lisent_la_meme_variable():
    VARIABLE_PC = charger(RACINE)["chaines"]["ville"]["interrupteur"]

    lanceur = (RACINE / "pc" / "Disponibilite.cmd").read_text(encoding="utf-8")
    assert 'set "PANNEAU=%~dp0disponibilite.py"' in lanceur
    assert (RACINE / "pc" / "disponibilite.py").is_file()
    for nom in ("build-nuit.yml", "chaine-pc.yml"):
        texte = (RACINE / ".github" / "workflows" / nom).read_text(encoding="utf-8")
        assert f"if: ${{{{ vars.{VARIABLE_PC} != 'non' ||" in texte, nom
        assert "pull_request:" not in texte, "une fourche ne lance rien sur le PC"
