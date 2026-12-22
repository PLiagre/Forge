"""Appeler un agent : son argv, son environnement, sa session, sa mesure, et
la garde de ses commandes.

Aucun vrai agent n'est appelé : l'exécuteur est une doublure, sauf pour
`executer`, qui lance un petit script Python écrit dans le dossier du test.
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import sys
import textwrap
import time

import pytest

from atelier import agents, garde_commandes
from atelier.agents import Appel, Introuvable

SESSION = "6f1c2f0e-5c62-5b8e-9d0a-3f2b1c4d5e6f"


def appel(**plus) -> Appel:
    return Appel(**({"modele": "opus", "effort": "high", "consigne": "Mène S1.", "suite": "Continue S1.",
                     "session": SESSION} | plus))


def flux(texte: str = "fait", **plus) -> str:
    return "\n".join(json.dumps(e) for e in (
        {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"five_hour": {"utilization": 0.2},
                                                                            "seven_day": {"utilization": 0.4}}}},
        {"type": "result", "result": texte, "total_cost_usd": 1.5, "duration_ms": 61000,
         "modelUsage": {"opus": {}}} | plus))


class Executeur:
    """Rend, appel après appel, ce qu'on lui a dicté."""

    def __init__(self, *rendus):
        self.rendus, self.appels = list(rendus), []

    def __call__(self, argv, cwd, env, delai, consigne, trace):
        self.appels.append({"argv": argv, "env": env, "consigne": consigne})
        return self.rendus.pop(0)


def invoquer(tmp_path, un_appel, *rendus):
    executeur = Executeur(*rendus)
    return agents.invoquer(un_appel, tmp_path, 900, tmp_path / "t.jsonl", executeur=executeur), executeur.appels


# ------------------------------------------------------------------- l'appel
def test_la_consigne_et_le_jeton_ne_passent_jamais_par_l_argv(tmp_path, monkeypatch):
    fichier = tmp_path / "claude.token"
    fichier.write_text("  jeton-du-test-0123\n", encoding="utf-8")
    monkeypatch.setattr(agents, "FICHIER_JETON_CLAUDE", fichier)
    for cle in agents.CLES_API:
        monkeypatch.setenv(cle, "une-cle")
    _, [recu] = invoquer(tmp_path, appel(modele_sous_agents="sonnet"), (0, flux(), ""))
    assert recu["consigne"] == "Mène S1."
    assert not any("Mène S1." in m or "jeton-du-test" in m for m in recu["argv"])
    env = recu["env"]
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "jeton-du-test-0123" and not set(agents.CLES_API) & set(env)
    assert env["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] == "1" and env["CLAUDE_CODE_SUBAGENT_MODEL"] == "sonnet"


def test_seule_une_session_qui_a_des_sous_agents_peut_en_appeler():
    seul = agents.argv(appel(), reprise=False, windows=True)
    assert seul[seul.index("--disallowedTools") + 1] == "Agent"
    assert "Agent" not in seul[seul.index("--allowedTools") + 1] and "PowerShell" in seul[-1]
    equipe = agents.argv(appel(sous_agents={"developpeur": {"model": "sonnet"}}), reprise=False, windows=False)
    assert "Agent" in equipe[-1].split(",") and "--disallowedTools" not in equipe
    assert json.loads(equipe[equipe.index("--agents") + 1])["developpeur"]["model"] == "sonnet"


def test_un_appel_fini_rend_son_texte_et_sa_mesure(tmp_path):
    rendu, _ = invoquer(tmp_path, appel(), (0, flux("S1 est livrée"), ""))
    assert (rendu.code, rendu.texte, rendu.attente) == (0, "S1 est livrée", False)
    assert rendu.mesure == {"limites": {"cinq_heures": 0.2, "semaine": 0.4}, "cout": 1.5, "duree": 61, "modeles": ["opus"]}


def test_une_session_reprise_recoit_la_suite_et_une_session_perdue_la_consigne(tmp_path):
    _, [recu] = invoquer(tmp_path, appel(reprendre=True), (0, flux(), ""))
    assert recu["consigne"] == "Continue S1." and "--resume" in recu["argv"]
    perdue = (1, "", f"No conversation found with session ID: {SESSION}")
    rendu, recus = invoquer(tmp_path, appel(reprendre=True), perdue, (0, flux(), ""))
    assert rendu.code == 0 and recus[1]["consigne"] == "Mène S1." and "--session-id" in recus[1]["argv"]
    prise = (1, "", f"Error: Session ID {SESSION} is already in use.")
    rendu, recus = invoquer(tmp_path, appel(), prise, (0, flux(), ""))
    assert rendu.code == 0 and recus[1]["consigne"] == "Continue S1." and "--resume" in recus[1]["argv"]


@pytest.mark.parametrize("rendu", [
    (1, flux("You've hit your limit · resets 3pm", is_error=True), ""),
    (0, flux("Claude usage limit reached", is_error=True), ""),
    (1, "", "Not logged in · Please run /login"),
    (127, "", "binaire introuvable : claude"),
])
def test_personne_ne_repond_est_une_attente(tmp_path, rendu):
    assert invoquer(tmp_path, appel(), rendu)[0].attente


def test_un_echec_ou_une_coupure_ne_sont_pas_des_attentes(tmp_path):
    assert not invoquer(tmp_path, appel(), (1, flux("le test est rouge", is_error=True), ""))[0].attente
    dit = json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "quota de blé"}]}})
    coupe, _ = invoquer(tmp_path, appel(), (agents.CODE_COUPE, dit, "délai dépassé après 900 s"))
    assert (coupe.attente, coupe.code, coupe.texte) == (False, agents.CODE_COUPE, "quota de blé")


def test_la_derniere_ligne_ne_montre_rien_qui_ressemble_a_un_jeton():
    assert agents.derniere_ligne("a\nclé sk-abcdefghijkl refusée\n\n") == "clé … refusée"


# ------------------------------------------------- le lancement sous Windows
SHIM = textwrap.dedent("""\
    @ECHO off
    IF EXIST "%dp0%\\node.exe" (
      SET "_prog=%dp0%\\node.exe"
    ) ELSE (
      SET "_prog=node"
    )
    "%_prog%"  "%dp0%\\node_modules\\@anthropic-ai\\claude-code\\cli.js" %*
    """)


def _shim(dossier: Path, *, avec_script: bool = True) -> tuple[Path, Path]:
    """Le `claude.cmd` que pose npm, et le .js qu'il fait lancer par node."""
    dossier.mkdir(parents=True, exist_ok=True)
    cmd = dossier / "claude.cmd"
    cmd.write_text(SHIM, encoding="utf-8")
    script = dossier / "node_modules" / "@anthropic-ai" / "claude-code" / "cli.js"
    if avec_script:
        script.parent.mkdir(parents=True)
        script.write_text("// l'outil", encoding="utf-8")
    return cmd, script


def test_sous_windows_un_exe_se_lance_tel_quel(tmp_path):
    exe = tmp_path / "claude.exe"
    commande, env = agents.lancement(["claude", "-p", "a & b"], {"X": "1"}, windows=True, chercher=lambda nom: str(exe))
    assert commande == [str(exe), "-p", "a & b"] and env == {"X": "1"}


def test_sous_windows_un_shim_npm_devient_node_et_son_script(tmp_path):
    """Le défaut gardé : lancer le `.cmd` ferait passer les arguments par cmd.exe, qui interprète `& | % ^`."""
    cmd, script = _shim(tmp_path)
    chercher = {"claude": str(cmd), "node": str(tmp_path / "ailleurs" / "node.exe")}.get
    commande, _ = agents.lancement(["claude", "-p", "a & b"], {}, windows=True, chercher=chercher)
    assert commande == [str(tmp_path / "ailleurs" / "node.exe"), str(script), "-p", "a & b"]
    (tmp_path / "node.exe").write_bytes(b"")
    commande, _ = agents.lancement(["claude"], {}, windows=True, chercher=chercher)
    assert commande == [str(tmp_path / "node.exe"), str(script)], "le node posé à côté du shim passe d'abord"


def test_sous_windows_ce_qui_n_a_pas_de_lancement_sur_est_introuvable(tmp_path):
    with pytest.raises(Introuvable, match="binaire introuvable : claude"):
        agents.lancement(["claude", "-p"], {}, windows=True, chercher=lambda nom: None)
    with pytest.raises(Introuvable, match="binaire introuvable : claude"):
        agents.lancement(["claude", "-p"], {"PATH": str(tmp_path)}, windows=True)
    # Un `.cmd` qui n'est pas un shim lisible, ou dont le script a disparu, passerait par cmd.exe.
    lot = tmp_path / "outil.cmd"
    lot.write_text("@echo off\nnode autre-chose %*\n", encoding="utf-8")
    with pytest.raises(Introuvable, match="cmd.exe"):
        agents.lancement(["outil"], {}, windows=True, chercher=lambda nom: str(lot))
    orphelin, _ = _shim(tmp_path / "orphelin", avec_script=False)
    with pytest.raises(Introuvable, match="cmd.exe"):
        agents.lancement(["claude"], {}, windows=True, chercher={"claude": str(orphelin), "node": "node.exe"}.get)


def test_hors_de_windows_la_commande_part_telle_quelle():
    def jamais(nom):
        raise AssertionError("hors de Windows, rien n'est cherché")

    commande, env = ["claude", "-p"], {"PATH": "/usr/bin"}
    assert agents.lancement(commande, env, windows=False, chercher=jamais) == (commande, env)


# ------------------------------------------------------------- l'exécution
ECHO = """
    import sys
    consigne = sys.stdin.buffer.read()
    open("fait.txt", "wb").write(consigne)
    sys.stdout.buffer.write(b"recu : " + consigne)
"""
DORMEUR = """
    import sys, time
    sys.stdin.read()
    print("debut du travail", flush=True)
    time.sleep(30)
    print("jamais dit", flush=True)
"""


def _agent(dossier: Path, corps: str) -> list[str]:
    """Un « agent » : un script Python du dossier du test, lancé par l'interpréteur des tests."""
    script = dossier / "agent.py"
    script.write_text(textwrap.dedent(corps), encoding="utf-8")
    return [sys.executable, str(script)]


def test_l_agent_lit_sa_consigne_sur_l_entree_standard_et_sa_sortie_reste_dans_la_trace(tmp_path):
    chantier, trace = tmp_path / "chantier", tmp_path / "appels" / "S1.jsonl"
    chantier.mkdir()
    consigne = "Lève une armée à Biskra — été 1400."
    code, sortie, erreur = agents.executer(_agent(tmp_path, ECHO), chantier, dict(os.environ), 30, consigne, trace)
    assert (code, sortie, erreur) == (0, f"recu : {consigne}", "")
    assert trace.read_text(encoding="utf-8") == sortie
    assert (chantier / "fait.txt").read_text(encoding="utf-8") == consigne, "l'agent tourne dans son worktree"


def test_un_agent_plus_lent_que_son_delai_est_coupe_et_garde_ce_qu_il_avait_dit(tmp_path):
    """Le défaut : un appel coupé par son délai ne laissait ni sortie ni trace."""
    trace = tmp_path / "appels" / "S1.jsonl"
    debut = time.monotonic()
    code, sortie, erreur = agents.executer(_agent(tmp_path, DORMEUR), tmp_path, dict(os.environ), 2, "Dors.", trace)
    assert (code, erreur) == (agents.CODE_COUPE, "délai dépassé après 2 s")
    assert "debut du travail" in sortie and "jamais dit" not in sortie
    assert "debut du travail" in trace.read_text(encoding="utf-8")
    assert time.monotonic() - debut < 20, "l'agent coupé est tué : on n'attend pas la fin de son sommeil"


def test_un_binaire_absent_rend_127_sans_exception(tmp_path):
    commande = ["agent-de-forge-qui-n-existe-pas", "-p"]
    code, sortie, erreur = agents.executer(commande, tmp_path, dict(os.environ), 5, "Fais.", tmp_path / "trace.jsonl")
    assert (code, sortie) == (127, "") and "binaire introuvable : agent-de-forge-qui-n-existe-pas" in erreur


# ------------------------------------------------------ la garde des commandes
def test_la_suite_entiere_est_refusee_sous_toutes_ses_formes_un_lancement_borne_passe():
    for commande in ("python3 -m pytest jeu -q", "py -m pytest", "pytest", "python3 -m pytest -x --tb=short jeu/sim",
                     "cd jeu && py -m pytest sim/tests/ -q -n auto"):
        assert "la suite entière" in garde_commandes.refus(commande, 400, windows=False), commande
    for commande in ("python3 -m pytest jeu/sim/tests/test_lieux.py -q", "py -m pytest jeu -q -k ouverture",
                     "pytest jeu/sim/tests/lieux.py::test_ouverture", "python3 -m pytest atelier/tests -q",
                     "py -m pytest atelier\\tests -q"):
        assert garde_commandes.refus(commande, 400, windows=False) == "", commande


@pytest.mark.parametrize("commande", [
    "git push origin master", "git push origin HEAD:master", "git push origin HEAD:refs/heads/master",
    "cd x && git -C . push -u origin master", "git push origin :master",
    "git push --force origin direct/s1-x", "git push -f", "git push --force-with-lease origin direct/s1-x",
    "git push origin +direct/s1-x", "gh pr merge 12 --squash", "gh pr merge 12 --auto --squash --admin",
    "git add -A && git commit -m x && git push origin master",
])
def test_rien_n_entre_dans_master_sans_la_ci(commande):
    assert garde_commandes.refus(commande, 400)


@pytest.mark.parametrize("commande", [
    "git push -u origin direct/s1-la-regle", "git push", "git push origin direct/v2-mastering",
    "git fetch origin master && git merge origin/master && git push", "gh pr merge 12 --auto --squash",
    "git commit -m 'push sur master'", "git log origin/master",
])
def test_le_chemin_d_une_pr_passe(commande):
    assert garde_commandes.refus(commande, 400) == ""


def test_la_suite_rapide_passe_sur_le_pc_seulement():
    rapide = 'cd jeu && py -m pytest . -q -n 8 -m "not chronometre and not longue"'
    assert garde_commandes.refus(rapide, 400, windows=True) == ""
    assert garde_commandes.refus(rapide, 400, windows=False)
    assert garde_commandes.refus("py -m pytest jeu -q", 400, windows=True)


def test_une_simulation_plus_longue_que_la_borne_est_refusee():
    assert "3650 jours" in garde_commandes.refus("python3 -m forge --ticks 3650 --seed 0", 400)
    assert garde_commandes.refus("py -m forge --jours=401", 400) and garde_commandes.refus("py -m forge --days 500", 400)
    assert garde_commandes.refus("python3 -m forge --ticks 400 --seed 0", 400) == ""
    assert "(30 au plus)" in garde_commandes.refus("python3 -m forge --ticks 365", 30)


def test_une_commande_sans_rapport_passe():
    for commande in ("git log --oneline -5", "ls jeu/sim/tests", "python3 -m forge --seed 3650", ""):
        assert garde_commandes.refus(commande, 400) == "", commande


def test_citer_pytest_sans_le_lancer_n_est_pas_jouer_la_suite():
    assert garde_commandes.refus('grep -rn "pytest" docs/', 400) == ""
    assert garde_commandes.refus("cat pytest.ini", 400) == ""


def _entree_standard(monkeypatch, texte: str) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(texte))


def test_la_garde_sort_2_et_dit_pourquoi_quand_elle_refuse(monkeypatch, capsys):
    suite = json.dumps({"tool_name": "Bash", "tool_input": {"command": "python3 -m pytest jeu -q"}})
    _entree_standard(monkeypatch, suite)
    assert garde_commandes.main(["400"]) == 2
    assert capsys.readouterr().err.startswith("Commande refusée par la chaîne : la suite entière")
    annee = json.dumps({"tool_name": "PowerShell", "tool_input": {"command": "py -m forge --ticks 365"}})
    _entree_standard(monkeypatch, annee)
    assert garde_commandes.main(["30"]) == 2, "la borne vient de l'argument"
    _entree_standard(monkeypatch, annee)
    assert garde_commandes.main([]) == 0, "sans argument, 400 jours"


def test_la_garde_laisse_passer_ce_qu_elle_ne_refuse_pas_ou_ne_sait_pas_lire(monkeypatch, capsys):
    lisibles = [{"tool_input": {"command": "git status"}}, {"tool_input": {}}, {"tool_name": "Read"}, ["pas", "un", "objet"]]
    for entree in (*(json.dumps(e) for e in lisibles), "pytest jeu : pas du JSON", ""):
        _entree_standard(monkeypatch, entree)
        assert garde_commandes.main(["400"]) == 0, entree
    assert capsys.readouterr().err == ""


# ------------------------------------------------------------------ la sonde
