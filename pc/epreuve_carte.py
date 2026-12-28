"""L'épreuve de la carte dans Unity : la carte du joueur dit-elle le monde servi ?

    py pc\\epreuve_carte.py --sortie D [--seed S] [--ticks N] [--cellule C] [--decalage K]
                            [--retirer-une-cellule] [--sans-service] [--unity CHEMIN]

Le script lance le service de sim/ (graine S, en pause, poussé au tick N) et lit `/carte` et
`/monde` : c'est la référence. Avec `--decalage K`, il pousse ensuite le service de K ticks ;
avec `--sans-service`, il l'arrête. Puis Unity ouvre la scène de la carte en Play
(`ForgeLocal3D.EpreuveCarte.Jouer`) : la carte se pose, la cellule C est survolée, et un
rapport dit les cellules posées et servies et le texte de la fiche. Le script lit trois fois le
monde servi, avant tout décalage : `/carte`, `/monde` et `/lieu?cell=C` (le bourg est son lieu de
rang 0 ; un `/lieu` d'une autre terre rend l'épreuve impossible). Le verdict compare, écrit par écrit :
autant de cellules dessinées que `/carte` en sert ; la fiche, écrite en noms, égale `/carte` (villes,
puissance, maison), `/lieu` (bourg) et `/monde` (habitants, date, faim, dette).
`--retirer-une-cellule` fait retirer à Unity une cellule du dessin (contre-épreuve).
Sortie : 0 égalité, 1 écart, 2 épreuve impossible.
"""
from __future__ import annotations

import argparse
import collections
import decimal
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from decimal import Decimal

RACINE = Path(__file__).resolve().parents[1]


def _charger(nom: str, chemin: Path):
    spec = importlib.util.spec_from_file_location(nom, chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# pc/jouer.py met jeu/ sur le chemin d'import ; epreuve_jalon1.py sait trouver Unity et couper un service resté ouvert.
JOUER = _charger("jouer", RACINE / "pc" / "jouer.py")
JALON1 = _charger("epreuve_jalon1", RACINE / "pc" / "epreuve_jalon1.py")
from sim.service import DEFAULT_SERVICE_PORT, SERVICE_HOST  # noqa: E402

JEU = JOUER.JEU_PY
PROJET_UNITY = RACINE / "3d" / "unity"
METHODE = "ForgeLocal3D.EpreuveCarte.Jouer"
GRAINE_PAR_DEFAUT = 0
TICKS_PAR_DEFAUT = 30
DELAI_REQUETE_S = 60
DELAI_UNITY_S = 1800
EGALITE, ECART, IMPOSSIBLE = 0, 1, 2
# Les libellés de FicheDeCellule.Decrire, tels quels.
AUCUNE = "aucune, le monde n'en nomme pas"
NON_CALCULEE = "non calculée"
EN_LECTURE = "Bourg en lecture"
# Les mois du calendrier du monde, 365 jours, comme `TexteDuMonde.Mois`.
MOIS = (("janvier", 31), ("février", 28), ("mars", 31), ("avril", 30), ("mai", 31), ("juin", 30), ("juillet", 31),
        ("août", 31), ("septembre", 30), ("octobre", 31), ("novembre", 30), ("décembre", 31))
JOURS_PAR_AN = 365
_HABITANTS = re.compile(r"Habitants : (-?\d{1,3}(?:\u00a0\d{3})*) (habitants?) · (\d+(?:er)? \w+ \d+)")


def _illisible(texte: str, raison: str) -> ValueError:
    return ValueError(f"fiche illisible : {raison} ; texte : {texte!r}")


def lire_fiche(texte: str) -> dict:
    """Le texte de la fiche → ses écrits. Une absence (« Habitants et faim : … ») ou une ligne inconnue lève ValueError :
    une fiche qui ne dit pas le monde n'est jamais lue comme des zéros."""
    lignes = texte.split("\n")
    if len(lignes) != 6:
        raise _illisible(texte, f"{len(lignes)} ligne(s), il en faut 6")
    bourg_lu, separateur, reste = lignes[0].partition(" · ")
    if not bourg_lu or (separateur and not reste):
        raise _illisible(texte, f"première ligne {lignes[0]!r}")
    lu = {"bourg": None if bourg_lu == EN_LECTURE else bourg_lu, "villes": reste.split(", ") if reste else []}
    for ligne, champ in ((lignes[1], "puissance"), (lignes[2], "maison")):
        prefixe = f"{champ.capitalize()} : "
        if not ligne.startswith(prefixe):
            raise _illisible(texte, f"ligne {ligne!r} au lieu de {prefixe!r}")
        nom = ligne[len(prefixe):]
        lu[champ] = None if nom == AUCUNE else nom
    habitants = _HABITANTS.fullmatch(lignes[3])
    if not habitants:
        raise _illisible(texte, f"ligne des habitants {lignes[3]!r}")
    lu |= {"habitants": f"{habitants[1]} {habitants[2]}", "date": habitants[3]}
    for ligne, champ, prefixe in ((lignes[4], "faim", "Faim : "), (lignes[5], "dette", "Dette de nourriture : ")):
        if not ligne.startswith(prefixe):
            raise _illisible(texte, f"ligne {ligne!r} au lieu de {prefixe!r}")
        lu[champ] = ligne[len(prefixe):]
    return lu


# Les mots du monde, recopiés de `TexteDuMonde.cs` : le juge écrit à l'octet comme le Pont. Les milliers se
# séparent par U+00A0 posé à la main, jamais par la culture du système.
NBSP = "\u00a0"
MOINS = "\u2212"  # le signe moins, de la largeur du plus ; le trait d'union se lit comme un tiret
# Les arrondis se font sur la valeur exacte du flottant (`Decimal(x)`), moitié vers le haut : jamais `round()`, qui va au pair.
_CONTEXTE = decimal.Context(prec=400, rounding=decimal.ROUND_HALF_UP)


def _entier(n) -> int:
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"un entier est attendu, pas {n!r}")
    return n


def nombre(n: int) -> str:
    """`TexteDuMonde.Nombre` : groupes de trois chiffres séparés par NBSP, `MOINS` devant."""
    return f"{_entier(n):,}".replace(",", NBSP).replace("-", MOINS)


def jours(n: int) -> str:
    """`TexteDuMonde.Jours` : le nombre, puis « jour » jusqu'à 1 et « jours » au-delà."""
    if _entier(n) < 0:
        raise ValueError(f"durée négative : {n}")
    return f"{nombre(n)} {'jours' if n > 1 else 'jour'}"


def date(d: dict) -> str:
    """`TexteDuMonde.Date`, pour la date telle que le service la sert : « 1er mars 1400 », l'année sans séparateur."""
    try:
        annee, jour = d["annee"], d["jour_de_l_annee"]
    except (KeyError, TypeError):
        raise ValueError(f"date illisible : {d!r}") from None
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (annee, jour)):
        raise ValueError(f"date illisible : {d!r}")
    if not 1 <= jour <= JOURS_PAR_AN:
        raise ValueError(f"jour de l'année hors de 1…{JOURS_PAR_AN} : {jour}")
    if annee < 1:
        raise ValueError(f"année avant 1 : {annee}")
    for mois, duree in MOIS:
        if jour <= duree:
            return f"{jour}{'er' if jour == 1 else ''} {mois} {annee}"
        jour -= duree


def _arrondi(x: Decimal, chiffres: int) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-chiffres), rounding=decimal.ROUND_HALF_UP, context=_CONTEXTE)


def masse(kg: float) -> str:
    """`TexteDuMonde.Masse` : sous 1 000 kg (au centième) les kilos, au-delà des tonnes à trois chiffres utiles comptés après arrondi."""
    if kg != kg or kg in (float("inf"), float("-inf")):
        raise ValueError(f"masse non finie : {kg}")
    v = abs(kg)
    t = v / 1000  # en flottant d'abord, comme en C#
    kilos = _arrondi(Decimal(v), 2)
    if kilos < 1000:
        ecrit = format(kilos, "f")
        ecrit = (ecrit.rstrip("0").rstrip(".") if "." in ecrit else ecrit).replace(".", ",") + " kg"
    elif _arrondi(Decimal(t), 2) < 10:
        ecrit = format(_arrondi(Decimal(t), 2), "f").replace(".", ",") + " t"
    elif _arrondi(Decimal(t), 1) < 100:
        ecrit = format(_arrondi(Decimal(t), 1), "f").replace(".", ",") + " t"
    else:
        ecrit = nombre(int(_arrondi(Decimal(t), 0))) + " t"
    return MOINS + ecrit if kg < 0 and ecrit != "0 kg" else ecrit  # un reste négatif arrondi à zéro ne s'écrit pas « −0 kg »


def bourg(lieu: dict) -> str:
    """Le nom du bourg d'un `/lieu` servi, comme `ClientLieu` : le lieu de rang 0, où qu'il soit dans la liste, sans repli.
    Le bloc `noms` n'est pas lu."""
    lieux = lieu.get("lieux") if isinstance(lieu, dict) else None
    if not isinstance(lieux, list):
        raise ValueError(f"/lieu sans liste lieux, donc sans rang 0 : {lieux!r}")
    bourgs = [l for l in lieux if isinstance(l, dict) and isinstance(l.get("rang"), int) and not isinstance(l["rang"], bool) and l["rang"] == 0]
    if len(bourgs) != 1:
        raise ValueError(f"/lieu avec {len(bourgs)} lieu(x) de rang 0, il en faut un")
    nom = bourgs[0].get("nom")
    if not isinstance(nom, str) or not nom.strip():
        raise ValueError(f"/lieu : nom du rang 0 absent, nul ou blanc : {nom!r}")
    return nom


def references(carte: dict, monde: dict, lieu: dict, cellule: int) -> dict:
    """Ce que la fiche de `cellule` doit dire, écrit par le juge d'après `/carte`, `/monde` et `/lieu` tels que servis."""
    servie = next((c for c in carte["cells"] if c["cell_id"] == cellule), None)
    vivante = next((c for c in monde["cells"] if c["cell_id"] == cellule), None)
    if servie is None or vivante is None:
        raise ValueError(f"cell_id {cellule} absent de " + ("/carte" if servie is None else "/monde"))
    if lieu.get("cell_id") != cellule:
        raise ValueError(f"/lieu sert la terre {lieu.get('cell_id')!r}, l'épreuve juge la terre {cellule}")
    nom_du_bourg = bourg(lieu)
    nom = lambda identite: None if identite is None else identite["nom"]  # noqa: E731
    population, faim, dette = vivante["population"], vivante["hunger_ticks"], vivante["food_deficit_kg"]
    return {"bourg": nom_du_bourg, "villes": [v["nom"] for v in servie["villes"] if v["nom"] != nom_du_bourg],
            "puissance": nom(servie["puissance"]), "maison": nom(servie["maison"]),
            "habitants": nombre(population) + (" habitant" if population in (0, 1) else " habitants"),
            "date": date(monde["date"]), "faim": NON_CALCULEE if faim == -1 else jours(faim) + " de manque",
            "dette": NON_CALCULEE if dette < 0 else masse(dette)}


def juger(rapport: dict, carte: dict, monde: dict, lieu: dict, cellule: int) -> tuple[bool, list[str]]:
    """(égalité, lignes du verdict) : les cellules, puis la fiche, écrit par écrit, les deux valeurs citées."""
    servies = len(carte["cells"])
    lignes = [f"cellules dessinées : carte {rapport['cellules_posees']} · /carte {servies}",
              f"cellules servies selon la carte : {rapport['cellules_servies']} · /carte {servies}"]
    egal = rapport["cellules_posees"] == servies and rapport["cellules_servies"] == servies
    if rapport["cellules_servies"] < 0:
        return False, lignes + [f"la carte ne s'est pas posée : {rapport['carte']!r}"]
    if rapport.get("defaut"):
        return False, lignes + [f"défaut : {rapport['defaut']}"]
    if rapport["survolee"] != cellule:
        return False, lignes + [f"cellule survolée {rapport['survolee']}, il fallait {cellule}"]
    try:
        fiche = lire_fiche(rapport["fiche"])
    except ValueError as exc:
        return False, lignes + [str(exc)]
    attendu = references(carte, monde, lieu, cellule)
    for champ, valeur in attendu.items():
        vu = fiche[champ]
        egal &= vu == valeur
        lignes.append(f"{champ} : fiche {vu!r} · service {valeur!r} · {'égal' if vu == valeur else 'ÉCART'}")
    return egal, lignes


def _requete(methode: str, chemin: str) -> dict:
    demande = urllib.request.Request(f"http://{SERVICE_HOST}:{DEFAULT_SERVICE_PORT}{chemin}", method=methode,
                                     data=b"" if methode == "POST" else None)
    with urllib.request.urlopen(demande, timeout=DELAI_REQUETE_S) as reponse:
        return json.loads(reponse.read())


def _lancer_service(graine: int):
    stderr: collections.deque = collections.deque(maxlen=JOUER.LIGNES_STDERR_GARDEES)
    service = subprocess.Popen([sys.executable, "-m", "sim.service", "--seed", str(graine), "--port", str(DEFAULT_SERVICE_PORT),
                                "--jours-par-seconde", "0"], cwd=JEU, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, encoding="utf-8", errors="replace", env=os.environ | {"PYTHONIOENCODING": "utf-8"})
    import threading
    threading.Thread(target=JOUER._lire_flux, args=(service.stderr, stderr.append), daemon=True).start()
    JOUER._attendre_pret(service, f"service prêt sur {SERVICE_HOST}:{DEFAULT_SERVICE_PORT}", stderr)
    return service


def _arreter(service) -> None:
    if service is None or service.poll() is not None:
        return
    service.terminate()
    try:
        service.wait(timeout=JOUER.DELAI_ARRET_S)
    except subprocess.TimeoutExpired:
        service.kill()
        service.wait()


def _impossible(message: str) -> int:
    print(f"épreuve impossible : {message}", file=sys.stderr)
    return IMPOSSIBLE


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="La carte d'Unity dit-elle le monde servi ?")
    parser.add_argument("--sortie", type=Path, required=True)
    parser.add_argument("--seed", type=JALON1._entier_positif, default=GRAINE_PAR_DEFAUT)
    parser.add_argument("--ticks", type=JALON1._entier_positif, default=TICKS_PAR_DEFAUT)
    parser.add_argument("--cellule", type=JOUER._cellule)
    parser.add_argument("--decalage", type=JALON1._entier_positif, default=0)
    parser.add_argument("--retirer-une-cellule", action="store_true")
    parser.add_argument("--sans-service", action="store_true")
    parser.add_argument("--unity", type=Path)
    args = parser.parse_args(argv)
    sortie = args.sortie.resolve()
    cellule = JOUER._regle().charger_et_choisir() if args.cellule is None else args.cellule
    try:
        unity = args.unity or JALON1._unity_par_defaut()
    except (OSError, ValueError) as exc:
        return _impossible(f"version d'Unity illisible : {exc}")
    if not unity.is_file():
        return _impossible(f"Unity introuvable : {unity}")
    if JOUER._repond(DEFAULT_SERVICE_PORT):
        return _impossible(f"le port {SERVICE_HOST}:{DEFAULT_SERVICE_PORT} répond déjà")
    sortie.mkdir(parents=True, exist_ok=True)
    rapport, verdict, journal = sortie / "rapport.json", sortie / "verdict.txt", sortie / "unity.log"
    for ancien in (rapport, verdict):
        if ancien.is_file():
            ancien.unlink()

    service = None
    try:
        try:
            service = _lancer_service(args.seed)
            if args.ticks:
                _requete("POST", f"/tick?n={args.ticks}")
            carte, monde, lieu = _requete("GET", "/carte"), _requete("GET", "/monde"), _requete("GET", f"/lieu?cell={cellule}")
            references(carte, monde, lieu, cellule)
            if args.decalage:
                _requete("POST", f"/tick?n={args.decalage}")
        except (RuntimeError, OSError, ValueError, urllib.error.URLError) as exc:
            return _impossible(f"la référence n'a pas pu être lue au service : {exc}")
        if args.sans_service:
            _arreter(service)
        commande = [str(unity), "-batchmode", "-projectPath", str(PROJET_UNITY), "-executeMethod", METHODE,
                    "-logFile", str(journal), "-forgeEpreuve", str(rapport), "-forgeCell", str(cellule),
                    *(["-forgeEpreuveRetirer"] if args.retirer_une_cellule else [])]
        debut = time.time()
        try:
            code = JALON1._unity(commande)
        except OSError as exc:
            return _impossible(f"Unity n'a pas démarré : {exc}")
        if code != 0:
            fin = journal.read_text(encoding="utf-8", errors="replace").splitlines() if journal.is_file() else []
            return _impossible(f"Unity a rendu {code} ; fin du journal :\n" + "\n".join(fin[-JALON1.LIGNES_JOURNAL_CITEES:]))
        if not rapport.is_file() or rapport.stat().st_mtime + JALON1.MARGE_HORODATAGE_S < debut:
            return _impossible(f"rapport absent ou antérieur à cet essai : {rapport}")
        lu = json.loads(rapport.read_text(encoding="utf-8"))
    finally:
        _arreter(service)

    entete = [f"graine {args.seed}", f"ticks {args.ticks} (référence), {args.ticks + args.decalage} (service lu par Unity)",
              f"cellule {cellule}", f"décalage {args.decalage}", f"cellule retirée {lu.get('retiree', -1)}",
              f"service {'arrêté avant Unity' if args.sans_service else 'ouvert'}"]
    egal, corps = juger(lu, carte, monde, lieu, cellule)
    texte = ["ÉGALITÉ" if egal else "ÉCART", *entete, *corps]
    verdict.write_text("\n".join(texte) + "\n", encoding="utf-8")
    print("\n".join(texte))
    return EGALITE if egal else ECART


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
