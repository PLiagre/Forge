"""`python3 -m atelier <commande>` : les chaînes de Forge.

    passer simulation|ville|feuille   un passage (appelé par le réveil de la machine)
    etat                              où en est chaque chaîne de cette machine
    feuille                           les fonctionnalités du CAP.md de ce dossier ; échoue s'il est illisible
    sonde simulation|ville            le modèle répond-il ici, git et gh aussi ? n'écrit rien
    unity tests|capture|build         Unity sans écran, sur le PC
"""

from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import uuid

from . import agents, chaine, feuille

RACINE = Path(__file__).resolve().parents[1]
ETAT = Path(os.environ.get("FORGE_ETAT") or Path.home() / ".atelier" / "forge")


def _passage(args: argparse.Namespace) -> chaine.Passage:
    return chaine.Passage(chaine.charger(RACINE), args.chaine, Path(args.depot).resolve(), ETAT)


def _passer(args: argparse.Namespace) -> int:
    print(f"{datetime.now():%Y-%m-%d %H:%M} {args.chaine} : {_passage(args).passer()}", flush=True)
    return 0


def _etat(args: argparse.Namespace) -> int:
    fichiers = sorted(ETAT.glob("*.json"))
    for f in fichiers:
        print(f"--- {f.stem}\n{f.read_text(encoding='utf-8')}")
    if not fichiers:
        print(f"aucune chaîne n'a encore travaillé ici ({ETAT})")
    return 0


def _feuille(args: argparse.Namespace) -> int:
    for f in feuille.lire((Path.cwd() / "CAP.md").read_text(encoding="utf-8")):
        print(f"{f.cle:4} {f.etat:8} {f.titre}")
    return 0


def _sonde(args: argparse.Namespace) -> int:
    """Le chemin d'un appel, sans rien changer : l'interrupteur, le droit de
    pousser, puis chaque modèle de la chaîne."""
    p = _passage(args)
    print(f"heure : {p.maintenant():%H:%M}, la journée commence à {p.rythme['debut']}")
    print(f"interrupteur : {'en pause' if p.en_pause() else 'en marche'}")
    p._git("push", "--dry-run", "origin", f"origin/{p.base}:refs/heads/direct/sonde")
    print("poussée : permise")
    fautes = 0
    for modele in filter(None, (p.chaine["modele"], p.chaine.get("sous_agent"))):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dossier:
            appel = agents.Appel(modele=modele, effort="low", suite="", session=str(uuid.uuid4()),
                                 consigne="Avec ton outil de shell, lance `git --version`, puis réponds : OK")
            rendu = agents.invoquer(appel, Path(dossier), 300, Path(dossier) / "sonde.jsonl")
        bon = rendu.code == 0 and "OK" in rendu.texte and modele in rendu.mesure.get("modeles", [])
        fautes += not bon
        print(f"{'PASS' if bon else 'FAIL'} {modele} : {rendu.raison or rendu.texte.strip()[:200]}")
    return 1 if fautes else 0


def _unity(args: argparse.Namespace) -> int:
    from . import unity

    ici = Path.cwd()
    if args.quoi != "tests" and not args.sortie:
        print("--sortie est nécessaire : un dossier absolu, hors du dépôt")
        return 2
    if args.quoi == "tests":
        sortie = Path(args.sortie or tempfile.mkdtemp(prefix="unity-"))
        joues, echecs, dit = unity.jouer_les_tests(ici, sortie)
        print(f"{joues} tests joués, {echecs} en échec — {sortie / 'tests.xml'}\n{dit}")
        return 1 if echecs or not joues else 0
    if args.quoi == "capture":
        bon, images, dit = unity.compiler_et_photographier(ici, Path(args.sortie), scenario=args.scenario)
        print("\n".join(str(i) for i in images) + ("" if bon else f"\nÉCHEC\n{dit}"))
        return 0 if bon else 1
    bon, dit = unity.construire(ici, Path(args.sortie))
    print(f"build : {args.sortie}" if bon else f"ÉCHEC\n{dit}")
    return 0 if bon else 1


def main(argv: list[str] | None = None) -> int:
    # Une sortie redirigée sous Windows n'est pas en UTF-8 d'office.
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")
    analyse = argparse.ArgumentParser(prog="atelier", description=__doc__,
                                      formatter_class=argparse.RawDescriptionHelpFormatter)
    commandes = analyse.add_subparsers(dest="commande", required=True)
    for nom, fait in (("passer", _passer), ("sonde", _sonde)):
        c = commandes.add_parser(nom)
        c.add_argument("chaine", choices=("simulation", "ville", "feuille"))
        c.add_argument("--depot", default=str(RACINE), help="la copie principale du dépôt")
        c.set_defaults(fait=fait)
    commandes.add_parser("etat").set_defaults(fait=_etat)
    commandes.add_parser("feuille").set_defaults(fait=_feuille)
    c = commandes.add_parser("unity")
    c.add_argument("quoi", choices=("tests", "capture", "build"))
    c.add_argument("--scenario", default="")
    c.add_argument("--sortie", default="")
    c.set_defaults(fait=_unity)
    args = analyse.parse_args(argv)
    return args.fait(args)


if __name__ == "__main__":
    sys.exit(main())
