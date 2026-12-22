"""La garde des commandes d'un agent.

Claude Code appelle ce script avant chaque commande de shell d'un agent ou de
son sous-agent. Il lit sur son entrée standard ce que l'agent veut lancer, et
sort 2 avec la raison quand il le refuse : l'agent la lit et choisit une autre
commande.

Quatre refus, et rien d'autre :

- pousser sur master, forcer une poussée, ou fusionner sans attendre la CI :
  c'est le seul contrôle entre une session et le jeu ;
- la suite de tests entière du jeu sur le VPS : elle y prend des heures ;
- une simulation de plus de `jours_max` jours : les longues preuves tournent
  la nuit.

    python3 garde_commandes.py <jours_max>   # la commande arrive en JSON sur l'entrée standard
"""

from __future__ import annotations

import json
import re
import sys

WINDOWS = sys.platform.startswith("win")

# pytest lancé : `python3 -m pytest`, ou `pytest` en tête d'une commande. Le
# mot cité ailleurs (un `grep`, un nom de fichier) n'est pas un lancement.
_PYTEST = re.compile(r"-m\s+pytest\b|(?:^|[;&|(])\s*pytest\b")
# Ce qui borne un lancement de pytest : un fichier de test, un nom (`-k`),
# un test précis (`::`), ou la suite courte de la chaîne.
_BORNE = re.compile(r"[\w/\\.-]*test\w*\.py\b|(?:^|\s)-k[\s=]|::|atelier[/\\]tests")
_SUITE_RAPIDE = re.compile(r"not longue")
_JOURS = re.compile(r"--(?:ticks|jours|days)[\s=]+(\d+)")
# Une commande git ou gh, jusqu'à la fin de sa ligne ou au séparateur suivant.
_POUSSEE = re.compile(r"(?:^|[;&|(\n]|\s)git\b[^;&|\n]*?\spush\b([^;&|\n]*)")
_FUSION = re.compile(r"\bgh\s+pr\s+merge\b([^;&|\n]*)")
_FORCE = re.compile(r"(?:^|\s)(?:--force\S*|-[a-zA-Z]*f[a-zA-Z]*|\+\S+)(?=\s|$)")
_VERS_MASTER = re.compile(r"(?:^|[\s:/\"'])master(?=[\s\"']|$)")


def refus(commande: str, jours_max: int, windows: bool = WINDOWS) -> str:
    """Pourquoi cette commande est refusée ; vide si elle passe."""
    for suite in _POUSSEE.findall(commande):
        if _FORCE.search(suite):
            return "une poussée ne se force pas. Fusionne `origin/master` dans ta branche, ou ouvre une branche neuve."
        if _VERS_MASTER.search(suite):
            return "rien ne se pousse sur master : ouvre une PR, elle entre seule sur CI verte."
    for suite in _FUSION.findall(commande):
        if "--admin" in suite or "--auto" not in suite:
            return "une PR se fusionne par `gh pr merge <n> --auto --squash` : elle entre quand la CI est verte."
    if _PYTEST.search(commande) and not _BORNE.search(commande) \
            and not (windows and _SUITE_RAPIDE.search(commande)):
        return ("la suite entière ne se joue pas ici, la CI la joue après la poussée. Joue les tests de ce que tu "
                "touches : un fichier de test, ou un nom avec -k.")
    longues = [int(n) for n in _JOURS.findall(commande) if int(n) > jours_max]
    if longues:
        return (f"une simulation de {max(longues)} jours ne se joue pas ici ({jours_max} au plus) : les longues "
                "preuves tournent la nuit. Prouve sur une durée courte, ou sur un monde d'épreuve.")
    return ""


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    jours_max = int(argv[0]) if argv and argv[0].isdigit() else 400
    try:
        lu = json.load(sys.stdin)
    except ValueError:
        return 0
    entree = lu.get("tool_input") if isinstance(lu, dict) else None
    commande = entree.get("command") if isinstance(entree, dict) else ""
    raison = refus(commande or "", jours_max)
    if raison:
        print(f"Commande refusée par la chaîne : {raison}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
