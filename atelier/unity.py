"""Unity sans écran, sur le PC : les tests, les captures, le build.

    py -m atelier unity tests                     les tests EditMode du projet
    py -m atelier unity capture --scenario <nom>  le projet compile-t-il, et que montre la scène ?
    py -m atelier unity build --sortie <dossier>  un build jouable de ce worktree

Ces commandes portent les pièges d'Unity (il pend après avoir fini, joue zéro
test sans le dire, résout les chemins relatifs depuis plusieurs dossiers) pour
que la chaîne ville n'ait pas à les redécouvrir.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

PROJET_UNITY = Path("3d") / "unity"
METHODE_CAPTURE = "ForgeLocal3D.Capture.Photographier"
# Les assemblies de tests EditMode du projet. La liste se sépare par « ; » :
# avec une virgule, Unity ne joue aucun cas et sort 0.
ASSEMBLIES_DE_TESTS = "Forge.Pont.Tests;Forge.Interface.Tests"


def unity_de(projet_unity: Path) -> Path:
    version = re.search(r"m_EditorVersion:\s*(\S+)",
                        (projet_unity / "ProjectSettings" / "ProjectVersion.txt").read_text(encoding="utf-8"))
    if not version:
        raise RuntimeError("version d'Unity illisible dans ProjectVersion.txt")
    return Path(r"C:\Program Files\Unity\Hub\Editor") / version.group(1) / "Editor" / "Unity.exe"


def lier_vendor(chantier: Path, source: Path) -> None:
    """Les packs de l'Asset Store, par jonction : ignorés par git, jamais copiés."""
    cible = chantier / PROJET_UNITY / "Assets" / "Vendor"
    if cible.exists() or not source.exists():
        return
    subprocess.run(["cmd", "/c", "mklink", "/J", str(cible), str(source)], check=True,
                   capture_output=True, text=True)
    meta = source.parent / "Vendor.meta"
    if meta.exists() and not (cible.parent / "Vendor.meta").exists():
        (cible.parent / "Vendor.meta").write_bytes(meta.read_bytes())


def _lancer_unity(argv: list[str], delai: int) -> int:
    """Unity, avec une borne : il peut pendre après avoir fini son travail. On
    l'arrête alors avec tout ce qu'il a lancé, et le résultat se lit dans ce
    qu'il a écrit, pas dans son code de sortie."""
    processus = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        return processus.wait(timeout=delai)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(processus.pid)], capture_output=True, timeout=60)
        processus.wait()
        return 124


def jouer_les_tests(chantier: Path, sortie: Path, *, delai: int = 1800) -> tuple[int, int, str]:
    """Les tests EditMode du projet : (cas joués, cas en échec, ce qui a
    échoué). Le compte se lit dans le XML : zéro cas joué est un échec, pas un
    succès."""
    projet = (chantier / PROJET_UNITY).resolve()
    sortie.mkdir(parents=True, exist_ok=True)
    resultats, journal = (sortie / "tests.xml").resolve(), (sortie / "tests.log").resolve()
    _lancer_unity([str(unity_de(projet)), "-batchmode", "-projectPath", str(projet), "-runTests",
                   "-testPlatform", "EditMode", "-assemblyNames", ASSEMBLIES_DE_TESTS,
                   "-testResults", str(resultats), "-logFile", str(journal)], delai)
    if not resultats.is_file():
        texte = journal.read_text(encoding="utf-8", errors="replace") if journal.is_file() else ""
        erreurs = [l for l in texte.splitlines() if re.search(r"error CS\d+", l)]
        return 0, 0, "\n".join((erreurs or texte.splitlines())[-20:]) or "Unity n'a pas écrit de résultats"
    racine = ET.parse(resultats).getroot()
    joues, echecs = int(racine.get("testcasecount") or 0), int(racine.get("failed") or 0)
    rates = [cas.get("fullname") or cas.get("name") or "?" for cas in racine.iter("test-case")
             if cas.get("result") == "Failed"]
    return joues, echecs, "\n".join(rates[:20])


def compiler_et_photographier(chantier: Path, sortie: Path, *, delai: int = 1800,
                              scenario: str = "") -> tuple[bool, list[Path], str]:
    """Unity sans écran : le projet compile-t-il, et que montre la scène ? Le
    plan fixe d'abord, puis une photo par scénario de capture du groupe
    `scenario`, s'il est nommé.

    Sans `-nographics` : une caméra doit rendre. Sans `-quit` : la capture
    entre en Play, et c'est elle qui rend la main."""
    projet = (chantier / PROJET_UNITY).resolve()
    sortie = sortie.resolve()
    journal = sortie / "unity.log"
    sortie.mkdir(parents=True, exist_ok=True)
    code = _lancer_unity([str(unity_de(projet)), "-batchmode", "-projectPath", str(projet),
                          "-executeMethod", METHODE_CAPTURE, "-logFile", str(journal), "-forgeCaptures", str(sortie),
                          *(["-forgeScenario", scenario] if scenario else [])], delai)
    texte = journal.read_text(encoding="utf-8", errors="replace") if journal.exists() else ""
    erreurs = [l for l in texte.splitlines() if re.search(r"error CS\d+", l)]
    rate = [l for l in texte.splitlines() if "CAPTURE : le scénario" in l and "a échoué" in l]
    images = sorted(sortie.glob("*.png"))
    fin = "\n".join((erreurs or rate or texte.splitlines())[-30:])
    return code in (0, 124) and not erreurs and not rate and bool(images), images, fin


def construire(chantier: Path, sortie: Path, *, delai: int = 3600) -> tuple[bool, str]:
    """Un build Windows de ce worktree, dans `sortie`."""
    projet = (chantier / PROJET_UNITY).resolve()
    sortie = sortie.resolve()
    sortie.mkdir(parents=True, exist_ok=True)
    journal = sortie.parent / f"{sortie.name}.log"
    code = _lancer_unity([str(unity_de(projet)), "-batchmode", "-quit", "-projectPath", str(projet), "-executeMethod",
                          "ForgeLocal3D.Build.Nuit", "-forgeSortie", str(sortie), "-logFile", str(journal)], delai)
    texte = journal.read_text(encoding="utf-8", errors="replace") if journal.exists() else ""
    return code in (0, 124) and (sortie / "Forge.exe").is_file(), "\n".join(texte.splitlines()[-30:])
