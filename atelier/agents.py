"""Appeler Claude Code sans écran : la ligne de commande, la session, la mesure.

La consigne passe par l'entrée standard, jamais par l'argv. Aucune clé d'API
n'entre dans l'environnement : elle ferait basculer la facture de
l'abonnement vers l'unité.

- **la session** : un appel ouvre une session nommée ou la reprend ; une
  session introuvable repart avec la consigne entière ;
- **la trace** : la sortie s'écrit dans un fichier au fil de l'eau. Un appel
  coupé par son délai garde ce qu'il a dit ;
- **l'attente** : quota épuisé, session expirée, outil qui ne démarre pas. Ce
  n'est pas un échec, et le passage suivant réessaie.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from typing import Callable

WINDOWS = sys.platform.startswith("win")

# Les clés qu'on retire avant de lancer un agent : seul l'abonnement tourne.
CLES_API = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CURSOR_API_KEY",
            "GEMINI_API_KEY", "GOOGLE_API_KEY", "NANOBANANA_API_KEY")

# Le jeton longue durée de Claude Code (`claude setup-token`), rangé par le
# propriétaire dans un fichier en mode 600. Il est passé à l'enfant par
# l'environnement : il n'apparaît ni dans l'argv, ni dans un journal.
FICHIER_JETON_CLAUDE = Path(os.environ.get(
    "ATELIER_JETON_CLAUDE", str(Path.home() / ".atelier" / "claude.token")))

# La garde des commandes, appelée par Claude Code avant chaque commande de
# shell d'un agent ou de son sous-agent.
GARDE = Path(__file__).resolve().parent / "garde_commandes.py"

# Les signes d'un quota épuisé ou d'une session expirée, lus dans la fin de
# ce qu'a rendu un agent qui a échoué.
_QUOTA = re.compile(
    r"rate.?limit|usage limit|quota|too many requests|\b429\b|limit reached|"
    r"you'?ve hit your|out of credits|out of usage|credit balance|plan limit|overloaded", re.I)
_AUTH = re.compile(
    r"unauthori[sz]ed|\b401\b|not logged in|log ?in required|please (log|sign) ?in|"
    r"invalid (api )?key|token (has )?expired|session expired|oauth|setup-token|"
    r"authentication (failed|required|error)", re.I)
_SESSION_INCONNUE = re.compile(r"No conversation found with session ID", re.I)
_SESSION_PRISE = re.compile(r"Session ID \S+ is already in use", re.I)

# Un outil introuvable (127) ou refusé par le système (126) : une panne de la
# machine, pas un échec de l'agent.
CODES_INSTALLATION = (126, 127)
CODE_COUPE = 124
LIBELLES = {"quota": "quota épuisé", "auth": "session de l'abonnement expirée ou absente",
            "installation": "ne démarre pas"}
_SECRET = re.compile(r"\b(sk-[A-Za-z0-9_-]{8,}|[A-Za-z0-9_-]{40,})")


def cause_de_refus(code: int, texte: str) -> str | None:
    """`quota`, `auth`, `installation` ou None. Seule la fin de la sortie
    compte : c'est là que l'outil écrit son erreur, et le travail d'un agent
    peut citer ces mots sans que ce soit un refus."""
    if code == 0:
        return None
    if code in CODES_INSTALLATION:
        return "installation"
    fin = "\n".join(texte.strip().splitlines()[-25:])
    if _AUTH.search(fin):
        return "auth"
    if _QUOTA.search(fin):
        return "quota"
    return None


def derniere_ligne(texte: str, longueur: int = 160) -> str:
    """La dernière ligne non vide d'une sortie, sans rien qui ressemble à un
    jeton : c'est elle qui dit pourquoi un outil a refusé."""
    lignes = [l.strip() for l in texte.strip().splitlines() if l.strip()]
    return _SECRET.sub("…", lignes[-1])[:longueur] if lignes else ""


class Introuvable(RuntimeError):
    """L'outil n'a pas de lancement sûr sur cette machine."""


# Le .js qu'un shim npm (`<outil>.cmd`) fait lancer par node.
_SHIM_NPM = re.compile(r'"%dp0%\\([^"%]+\.js)"')


def lancement(commande: list[str], env: dict[str, str], *, windows: bool | None = None,
              chercher: Callable[[str], str | None] | None = None) -> tuple[list[str], dict[str, str]]:
    """L'argv et l'environnement qu'on donne à CreateProcess, sans cmd.exe.

    Sous Windows, CreateProcess n'ajoute que `.exe` : les shims npm
    (`<outil>.cmd`) sont introuvables. Et les appeler quand même ferait
    passer les arguments par cmd.exe, qui interprète `& | % ^` : une
    injection. On refait donc ici ce que fait le shim — lancer node.exe sur
    son .js —, résolu à chaque appel.
    """
    windows = WINDOWS if windows is None else windows
    if not windows or not commande:
        return commande, env
    # Le PATH de l'enfant : c'est lui qui lancera.
    chercher = chercher or (lambda nom: shutil.which(nom, path=env["PATH"]) if env.get("PATH") else None)
    binaire, reste = commande[0], commande[1:]
    trouve = chercher(binaire)
    chemin = Path(trouve) if trouve else None
    if chemin is not None and chemin.suffix.lower() in (".exe", ".com"):
        return [str(chemin), *reste], env
    if chemin is None:
        raise Introuvable(f"binaire introuvable : {binaire}")
    if chemin.suffix.lower() == ".cmd":
        m = _SHIM_NPM.search(chemin.read_text(encoding="utf-8", errors="replace"))
        if m:
            # Le shim écrit son chemin à la Windows : un segment à la fois.
            script = chemin.parent.joinpath(*m.group(1).split("\\"))
            node = chemin.parent / "node.exe"
            node = str(node) if node.is_file() else chercher("node")
            if node and script.is_file():
                return [node, str(script), *reste], env
    raise Introuvable(f"{chemin} n'a pas de lancement sûr : un script passerait les arguments par cmd.exe")


def environnement(modele_sous_agents: str = "") -> dict[str, str]:
    """L'environnement d'un agent : sans clé d'API, avec le jeton de
    l'abonnement, sans tâche de fond (la session rendrait la main avant leur
    résultat), et le temps d'attendre Unity ou la CI dans une commande.
    `modele_sous_agents` : le modèle de tout sous-agent, quel que soit son type."""
    env = {k: v for k, v in os.environ.items() if k not in CLES_API}
    if FICHIER_JETON_CLAUDE.is_file():
        jeton = FICHIER_JETON_CLAUDE.read_text(encoding="utf-8").strip()
        if jeton:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = jeton
    env["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] = "1"
    env["BASH_DEFAULT_TIMEOUT_MS"] = "1200000"
    env["BASH_MAX_TIMEOUT_MS"] = "3600000"
    if modele_sous_agents:
        env["CLAUDE_CODE_SUBAGENT_MODEL"] = modele_sous_agents
    return env


@dataclass(frozen=True)
class Appel:
    """Ce qu'on demande à un agent. `consigne` tient seule : c'est ce que
    reçoit une session neuve. `suite` est ce que reçoit une session reprise.
    `sous_agents` : ceux que la session peut appeler ; vide, elle n'en appelle
    aucun."""

    modele: str
    effort: str
    consigne: str
    suite: str
    session: str
    reprendre: bool = False
    sous_agents: dict = field(default_factory=dict)
    modele_sous_agents: str = ""
    jours_max: int = 400


def argv(appel: Appel, *, reprise: bool, windows: bool | None = None) -> list[str]:
    """L'argv exact, sans la consigne."""
    windows = WINDOWS if windows is None else windows
    garde = f'"{sys.executable}" "{GARDE}" {appel.jours_max}'
    reglages = {"hooks": {"PreToolUse": [{"matcher": "Bash|PowerShell",
                                          "hooks": [{"type": "command", "command": garde}]}]}}
    # En flux : chaque message s'écrit dès qu'il existe, un appel coupé garde sa trace.
    commande = ["claude", "-p", "--model", appel.modele, "--effort", appel.effort,
                "--output-format", "stream-json", "--verbose",
                "--resume" if reprise else "--session-id", appel.session,
                "--settings", json.dumps(reglages, ensure_ascii=False)]
    permis = "Read,Glob,Grep,Edit,Write,Bash,WebSearch,WebFetch" + (",PowerShell" if windows else "")
    if appel.sous_agents:
        commande += ["--agents", json.dumps(appel.sous_agents, ensure_ascii=False)]
        permis += ",Agent"
    else:
        commande += ["--disallowedTools", "Agent"]
    return commande + ["--permission-mode", "acceptEdits", "--allowedTools", permis]


def _evenements(sortie: str) -> list[dict]:
    lus = []
    for ligne in sortie.splitlines():
        if not ligne.lstrip().startswith("{"):
            continue
        try:
            lu = json.loads(ligne)
        except ValueError:
            continue
        if isinstance(lu, dict):
            lus.append(lu)
    return lus


@dataclass
class Lecture:
    """Ce qu'on lit dans la sortie en flux d'un appel."""

    texte: str = ""
    erreur: bool = False
    mesure: dict = field(default_factory=dict)


def lire_flux(sortie: str) -> Lecture:
    """Le dernier texte de l'agent, et ce que l'appel a coûté : durée, prix
    notionnel de l'API, modèles, part des limites de l'abonnement."""
    evenements = _evenements(sortie)
    lecture = Lecture()
    limites = [e["rate_limit_info"]["unifiedWindows"] for e in evenements
               if e.get("type") == "rate_limit_event" and isinstance(e.get("rate_limit_info"), dict)
               and isinstance(e["rate_limit_info"].get("unifiedWindows"), dict)]
    if limites:
        dites = {nom: f.get("utilization") for nom, f in limites[-1].items() if isinstance(f, dict)}
        lecture.mesure["limites"] = {"cinq_heures": dites.get("five_hour"), "semaine": dites.get("seven_day")}
    resultat = next((e for e in reversed(evenements) if e.get("type") == "result"), None)
    if resultat is None:
        textes = [b.get("text", "") for e in evenements
                  if e.get("type") == "assistant" and not e.get("parent_tool_use_id")
                  and isinstance(e.get("message"), dict)
                  for b in e["message"].get("content") or [] if isinstance(b, dict) and b.get("type") == "text"]
        lecture.texte = "\n".join(t for t in textes[-3:] if t.strip())
        return lecture
    lecture.texte = resultat.get("result") if isinstance(resultat.get("result"), str) else ""
    lecture.erreur = bool(resultat.get("is_error"))
    duree = resultat.get("duration_ms")
    lecture.mesure |= {"cout": resultat.get("total_cost_usd"),
                       "duree": round(duree / 1000) if isinstance(duree, (int, float)) else None,
                       "modeles": sorted(resultat.get("modelUsage") or {})}
    return lecture


@dataclass
class Resultat:
    """Ce qu'un appel a rendu. `attente` : personne n'a pu répondre, ce n'est
    pas un échec. Code 124 : le délai a coupé l'appel ; sa session reprend."""

    code: int
    texte: str = ""
    attente: bool = False
    raison: str = ""
    mesure: dict = field(default_factory=dict)


# (argv, dossier, environnement, délai, consigne, fichier de trace) → (code, sortie, erreur)
Executeur = Callable[[list[str], Path, dict[str, str], int, str, Path], tuple[int, str, str]]


def _tuer(processus: subprocess.Popen) -> None:
    """Arrête l'agent et tout ce qu'il a lancé : un test resté en route après
    son agent tiendrait un processeur pour rien."""
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(processus.pid)], capture_output=True, timeout=30)
        else:
            os.killpg(processus.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        processus.kill()


def executer(commande: list[str], cwd: Path, env: dict[str, str], delai: int, consigne: str,
             trace: Path) -> tuple[int, str, str]:
    """Lance l'agent, lui donne sa consigne, et écrit sa sortie dans `trace`
    au fil de l'eau. Coupé par son délai, l'appel rend 124 et ce qu'il avait
    déjà écrit."""
    try:
        commande, env = lancement(commande, env)
    except Introuvable as e:
        return 127, "", str(e)
    trace.parent.mkdir(parents=True, exist_ok=True)
    erreurs = trace.with_suffix(".err")
    with trace.open("wb") as sortie, erreurs.open("wb") as err:
        try:
            processus = subprocess.Popen(commande, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=sortie,
                                         stderr=err, start_new_session=not WINDOWS)
        except FileNotFoundError:
            return 127, "", f"binaire introuvable : {commande[0]}"
        except OSError as e:
            return 126, "", f"ne démarre pas : {commande[0]} ({e})"
        try:
            processus.stdin.write(consigne.encode("utf-8"))
            processus.stdin.close()
        except OSError:
            pass
        try:
            code, dit = processus.wait(timeout=delai), ""
        except subprocess.TimeoutExpired:
            _tuer(processus)
            processus.wait()
            code, dit = CODE_COUPE, f"délai dépassé après {delai} s"
    return (code, trace.read_text(encoding="utf-8", errors="replace"),
            dit or erreurs.read_text(encoding="utf-8", errors="replace"))


def invoquer(appel: Appel, cwd: Path, delai: int, trace: Path, *, executeur: Executeur = executer) -> Resultat:
    """Appelle l'agent. Si la session à reprendre a disparu, ou si celle à
    ouvrir existe déjà, il fait l'autre geste."""
    reprise = appel.reprendre
    env = environnement(appel.modele_sous_agents)
    for essai in (1, 2):
        code, brut, err = executeur(argv(appel, reprise=reprise), Path(cwd), env, delai,
                                    appel.suite if reprise else appel.consigne, trace)
        if essai == 1 and code not in (0, CODE_COUPE):
            if reprise and _SESSION_INCONNUE.search(f"{brut}\n{err}"):
                reprise = False
                continue
            if not reprise and _SESSION_PRISE.search(f"{brut}\n{err}"):
                reprise = True
                continue
        break
    lecture = lire_flux(brut)
    if lecture.erreur and code == 0:
        # Une erreur que le harnais dit dans son flux sans la rendre par son code.
        code = 1
    dit = f"{lecture.texte}\n{err}".strip()
    cause = cause_de_refus(code, dit) if code != CODE_COUPE else None
    if cause:
        return Resultat(code, attente=True, mesure=lecture.mesure,
                        raison=f"{appel.modele} : {LIBELLES[cause]} (« {derniere_ligne(dit)} »)")
    return Resultat(code, texte=lecture.texte, mesure=lecture.mesure,
                    raison=derniere_ligne(err or lecture.texte) if code else "")


def nom_de_trace(dossier: Path, quoi: str, quand: datetime | None = None) -> Path:
    """Le fichier où s'écrit la sortie d'un appel : `<quoi>-<instant>.jsonl`."""
    return dossier / f"{quoi}-{quand or datetime.now(timezone.utc):%Y%m%dT%H%M%S}.jsonl"
