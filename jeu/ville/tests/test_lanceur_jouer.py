"""pc/jouer.py démarre le service, lance le jeu, puis arrête le service.

Le jeu est un faux jeu écrit ici : il lit `-forgeCell` s'il est reçu, interroge le service,
écrit ce qu'il a reçu dans un fichier, et sort avec le code demandé.
"""

import importlib.util
import inspect
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from pathlib import Path

import pytest

NIVEAUX_JUSQU_A_JEU = 2  # tests/ → ville/ → jeu/
JEU = Path(__file__).resolve().parents[NIVEAUX_JUSQU_A_JEU]
RACINE = JEU.parent
LANCEUR = RACINE / "pc" / "jouer.py"
PANNEAU = RACINE / "3d" / "unity" / "Assets" / "ForgeLocal3D" / "Pont" / "PanneauLieu.cs"
HOTE = "127.0.0.1"
CELLULE_DU_PANNEAU = 1175
CELLULE_ABSENTE = 99999999
CODE_DU_JEU_QUI_PLANTE = 3
DELAI_LANCEUR_S = 180
ECART_ENTRE_HORLOGES_S = 1.5
# Large : le premier jour d'une partie remplit les tables du moteur et coûte dix fois un autre. La durée d'un jour se
# juge dans la suite `chronometre`, pas ici.
DELAI_PREMIER_JOUR_S = 30
PAS_DE_SURVEILLANCE_S = 0.05
DELAI_COURT_S = 0.5
# Marge au-delà du délai court : assez large pour la CI, trop courte pour une boucle sans fin.
MARGE_ECHEANCE_S = 5

if str(JEU) not in sys.path:
    sys.path.insert(0, str(JEU))


def _charger(nom, chemin):
    spec = importlib.util.spec_from_file_location(nom, chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def port_refuse(port):
    """Vrai si aucune connexion TCP n'aboutit sur 127.0.0.1:port : rien n'y répond."""
    import socket

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return False
    except OSError:
        return True


# Le faux jeu embarque la même fonction `port_refuse`, recopiée par inspect :
# le contrôle d'arrêt est unique, et sa contre-épreuve tourne pendant le jeu.
FAUX_JEU = inspect.getsource(port_refuse) + f'''
ECART, PAS, DELAI_PREMIER_JOUR = {ECART_ENTRE_HORLOGES_S}, {PAS_DE_SURVEILLANCE_S}, {DELAI_PREMIER_JOUR_S}
LECTURES = {_charger("jouer", LANCEUR).LECTURES_DE_LA_CARTE}
''' + '''
import json, os, sys, time, urllib.error, urllib.request

_, sortie, code, port, *reste = sys.argv
code, port = int(code), int(port)
reprise = float(reste[0]) if reste and not reste[0].startswith("-") else None
cellule = sys.argv[sys.argv.index("-forgeCell") + 1] if "-forgeCell" in sys.argv else None
base = f"http://127.0.0.1:{port}"
lu = "/lieu" if cellule is not None else "/monde"
chemin = f"/lieu?cell={cellule}" if cellule is not None else lu
try:
    with urllib.request.urlopen(f"{base}{chemin}") as r:
        statut, lieu = r.status, json.loads(r.read())
except urllib.error.HTTPError as exc:
    statut, lieu = exc.code, {}
try:
    with urllib.request.urlopen(f"{base}/ia") as r:
        ia = r.status
except urllib.error.HTTPError as exc:
    ia = exc.code
try:
    # Sans ses nombres d'hommes, la demande est refusée ; sans le drapeau d'épreuve, la route n'existe pas.
    with urllib.request.urlopen(urllib.request.Request(f"{base}/epreuve/bataille", method="POST")) as r:
        epreuve = r.status
except urllib.error.HTTPError as exc:
    epreuve = exc.code
ticks = []
for attente in (0, ECART):
    time.sleep(attente)
    with urllib.request.urlopen(f"{base}/horloge") as r:
        ticks.append((horloge := json.loads(r.read()))["tick"])
with urllib.request.urlopen(f"{base}/parties") as r:
    sauve_seul = json.loads(r.read())["automatique"]["active"]
resultat = {"forgeCell": cellule, "statut": statut, "cell_id": lieu.get("cell_id"), "sauve_seul": sauve_seul,
            "lu": lu, "maison_du_joueur": lieu.get("maison_du_joueur"),
            "ticks": ticks, "refuse_pendant": port_refuse(port),
            "jours_par_seconde": horloge["jours_par_seconde"],
            "forgeCarte": "-forgeCarte" in sys.argv, "dossier": os.getcwd(), "ia": ia,
            "epreuve": epreuve, "arguments": sys.argv[1:]}
if reprise is not None:
    if "-forgeCarte" in sys.argv:
        # Comme la carte : elle a tout lu avant que le joueur puisse lancer le temps, et le service ne calcule plus rien d'elle.
        for lecture in LECTURES:
            with urllib.request.urlopen(base + lecture) as r:
                r.read()
    # Comme Unity à la reprise : la vitesse de la vue part au service, puis l'horloge se relit.
    requete = urllib.request.Request(f"{base}/vitesse?jours_par_seconde={reprise}", method="POST")
    with urllib.request.urlopen(requete):
        pass
    fin = time.monotonic() + DELAI_PREMIER_JOUR
    while horloge["tick"] == ticks[-1] and time.monotonic() < fin:
        time.sleep(PAS)
        with urllib.request.urlopen(f"{base}/horloge") as r:
            horloge = json.loads(r.read())
    ticks.append(horloge["tick"])
    resultat["jours_par_seconde_repris"] = horloge["jours_par_seconde"]
with open(sortie, "w", encoding="utf-8") as f:
    json.dump(resultat, f)
sys.exit(code)
'''


@pytest.fixture(autouse=True)
def parties_hors_de_chez_le_joueur(tmp_path, monkeypatch):
    """Le service du lanceur garde les parties dans le dossier du joueur : ici, un dossier de l'épreuve."""
    monkeypatch.setenv("FORGE_PARTIES", str(tmp_path / "parties"))


def _port_libre():
    with socket.socket() as s:
        s.bind((HOTE, 0))
        return s.getsockname()[1]


@pytest.fixture
def faux_jeu(tmp_path):
    chemin = tmp_path / "faux_jeu.py"
    chemin.write_text(FAUX_JEU, encoding="utf-8")
    return chemin


def _lancer(port, commande, *options):
    return subprocess.Popen(
        [sys.executable, str(LANCEUR), "--port", str(port), *options, "--", *commande],
        cwd=RACINE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=os.environ | {"PYTHONIOENCODING": "utf-8"},
    )


def _jouer(port, commande, *options):
    lanceur = _lancer(port, commande, *options)
    sortie, _ = lanceur.communicate(timeout=DELAI_LANCEUR_S)
    return lanceur.returncode, sortie


def _commande_du_faux_jeu(faux_jeu, sortie, code, port, reprise=None):
    commande = [sys.executable, str(faux_jeu), str(sortie), str(code), str(port)]
    return commande if reprise is None else [*commande, str(reprise)]


@pytest.mark.parametrize("options, statut", [((), HTTPStatus.OK), (("--sans-ia",), HTTPStatus.NOT_FOUND)])
def test_l_ia_joue_dans_le_monde_du_jeu_sauf_si_on_la_coupe(faux_jeu, tmp_path, options, statut):
    """Le service ne sert `/ia` que si l'IA joue : le jeu lancé la trouve, `--sans-ia` la coupe."""
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code, texte = _jouer(port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port), "--carte", *options)
    assert code == 0, texte
    assert json.loads(sortie.read_text(encoding="utf-8"))["ia"] == statut
    assert (_charger("jouer", LANCEUR).SANS_IA in texte) == bool(options)


def _unite(vitesse):
    """« jour » sous 2 jours par seconde, « jours » au-delà : l'accord de la date de la carte."""
    return "jours" if vitesse >= 2 else "jour"


@pytest.mark.parametrize("carte, ville", [(False, False), (True, False), (False, True), (True, True)])
def test_pause_a_l_ouverture_vitesse_de_la_vue_a_la_reprise(faux_jeu, tmp_path, carte, ville):
    jouer = _charger("jouer", LANCEUR)
    reglages = json.loads(jouer.REGLAGES.read_text(encoding="utf-8"))
    vue = "ville" if ville and not carte else "carte"
    vitesse = reglages[f"VITESSE_{vue.upper()}"]
    # Le premier « Reprendre » sur la carte part à la vitesse de départ ; en ville, à celle de la ville.
    reprise = reglages["VITESSE_DEPART"] if vue == "carte" else vitesse
    options = (["--cellule", str(CELLULE_DU_PANNEAU)] if ville else []) + (["--carte"] if carte else [])
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code, texte = _jouer(port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port, reprise), *options)
    assert port_refuse(port)
    assert code == 0, texte
    recu = json.loads(sortie.read_text(encoding="utf-8"))
    assert recu["jours_par_seconde"] == 0
    assert recu["ticks"][0] == recu["ticks"][1], f"le monde avance à l'ouverture : {recu['ticks']}"
    assert recu["jours_par_seconde_repris"] == reprise
    if vue == "carte":
        assert recu["ticks"][2] > recu["ticks"][1]
        assert 50 < 365 / vitesse < 70
    assert f"vitesse de la {vue} : {float(vitesse)} jours par seconde" in texte
    depart = reglages["VITESSE_DEPART"]
    assert f"premier « Reprendre » : {float(depart)} {_unite(depart)} par seconde" in texte
    assert jouer.OUVERTURE in texte


@pytest.mark.parametrize("ville", [False, True])
def test_vitesse_lue_dans_le_fichier_remplace(faux_jeu, tmp_path, monkeypatch, capsys, ville):
    jouer = _charger("jouer", LANCEUR)
    reglages = tmp_path / "reglages.json"
    valeurs = {"VITESSE_VILLE": 0.25, "VITESSE_CARTE": 4, "VITESSE_DEPART": 2}
    reglages.write_text(json.dumps(valeurs), encoding="utf-8")
    monkeypatch.setattr(jouer, "REGLAGES", reglages, raising=False)
    options = ["--cellule", str(CELLULE_DU_PANNEAU)] if ville else []
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code = jouer.main(["--port", str(port), *options, "--",
                       *_commande_du_faux_jeu(faux_jeu, sortie, 0, port)])
    assert port_refuse(port)
    assert code == 0
    recu = json.loads(sortie.read_text(encoding="utf-8"))
    assert recu["jours_par_seconde"] == 0
    vue, v = ("ville", valeurs["VITESSE_VILLE"]) if ville else ("carte", valeurs["VITESSE_CARTE"])
    sortie_du_lanceur = capsys.readouterr().out
    assert f"vitesse de la {vue} : {float(v)} jours par seconde" in sortie_du_lanceur
    assert "premier « Reprendre » : 2.0 jours par seconde" in sortie_du_lanceur


ABSENTE = object()
BASE_DES_REGLAGES = {"VITESSE_VILLE": "0.1", "VITESSE_CARTE": "6", "VITESSE_DEPART": "1"}


def _reglages_dont(cle, brut):
    """Un fichier de réglages dont seule `cle` est fausse (ou absente) : les deux autres sont valides."""
    valeurs = {**BASE_DES_REGLAGES, cle: brut}
    return "{" + ", ".join(f'"{k}": {v}' for k, v in valeurs.items() if v is not ABSENTE) + "}"


CONTENUS_FAUX = ['"6"', "true", "0", "-1", "NaN", "Infinity", "1e999", ABSENTE]


@pytest.mark.parametrize("contenu, ville, cle", [
    (None, False, "VITESSE_CARTE"), ('{"VITESSE_CARTE":', False, "VITESSE_CARTE"),
    ("{}", False, "VITESSE_CARTE"), ("[]", False, "VITESSE_CARTE"),
    *[(_reglages_dont("VITESSE_CARTE", brut), False, "VITESSE_CARTE") for brut in CONTENUS_FAUX],
    *[(_reglages_dont("VITESSE_VILLE", brut), True, "VITESSE_VILLE") for brut in CONTENUS_FAUX],
    *[(_reglages_dont("VITESSE_DEPART", brut), ville, "VITESSE_DEPART")
      for brut in CONTENUS_FAUX for ville in (False, True)],
])
def test_vitesse_invalide_ne_lance_rien(faux_jeu, tmp_path, monkeypatch, capsys, contenu, ville, cle):
    jouer = _charger("jouer", LANCEUR)
    reglages = tmp_path / "reglages.json"
    if contenu is not None:
        reglages.write_text(contenu, encoding="utf-8")
    monkeypatch.setattr(jouer, "REGLAGES", reglages, raising=False)
    options = ["--cellule", str(CELLULE_DU_PANNEAU)] if ville else []
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code = jouer.main(["--port", str(port), *options, "--",
                       *_commande_du_faux_jeu(faux_jeu, sortie, 0, port)])
    capture = capsys.readouterr()
    assert port_refuse(port)
    assert code == 1
    assert "le jeu n'est pas lancé" in capture.err
    assert str(reglages) in capture.err
    assert cle in capture.err
    assert "service prêt" not in capture.out
    assert "service arrêté" not in capture.out
    assert not sortie.exists()


def test_chemin_nominal(faux_jeu, tmp_path):
    port, sortie = _port_libre(), tmp_path / "recu.json"
    reglages = _charger("jouer", LANCEUR).REGLAGES
    reprise = json.loads(reglages.read_text(encoding="utf-8"))["VITESSE_CARTE"]
    code, texte = _jouer(port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port, reprise))
    assert code == 0, texte
    assert port_refuse(port), f"le service répond encore sur {port} après la sortie du lanceur"
    recu = json.loads(sortie.read_text(encoding="utf-8"))
    assert recu["forgeCell"] is None, f"-forgeCell reçu sans --cellule : {recu['forgeCell']!r}"
    # Le jeu démarre dans le projet Unity, d'où il lit les fichiers de la ville, d'où que parte le lanceur.
    assert Path(recu["dossier"]) == RACINE / "3d" / "unity" != Path(os.getcwd())
    assert recu["lu"] == "/monde"
    assert recu["statut"] == HTTPStatus.OK
    assert recu["maison_du_joueur"] is None
    # La partie du joueur se sauve d'elle-même.
    assert recu["sauve_seul"] is True
    premier, second, troisieme = recu["ticks"]
    assert premier == second, f"le monde tourne avant la reprise : {recu['ticks']}"
    assert troisieme > second, f"l'horloge ne tourne pas après la reprise : {recu['ticks']}"
    # Contre-épreuve : le même contrôle, appliqué pendant le jeu, dit « répond ».
    assert recu["refuse_pendant"] is False
    jouer = _charger("jouer", LANCEUR)
    for ligne in (jouer.AUCUNE_CELLULE, f"service prêt sur {HOTE}:{port}", "jeu fermé (code 0)", "service arrêté"):
        assert ligne in texte
    assert re.search(r"^cellule \d+$", texte, re.MULTILINE) is None


def test_carte_ouvre_le_jeu_sur_la_carte(faux_jeu, tmp_path):
    """`--carte` passe `-forgeCarte` au jeu, qui s'ouvre sur la carte ; sans lui, le jeu ne le reçoit pas."""
    for options, attendu in (((), False), (("--carte",), True)):
        port, sortie = _port_libre(), tmp_path / f"recu-{attendu}.json"
        code, texte = _jouer(port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port), *options)
        assert code == 0, texte
        recu = json.loads(sortie.read_text(encoding="utf-8"))
        assert recu["forgeCarte"] is attendu, f"options {options} : {recu}"
        assert recu["forgeCell"] is None
        assert recu["statut"] == HTTPStatus.OK
        assert port_refuse(port)


@pytest.mark.parametrize("options, essai", [((), {}), (("--bataille",), {"-forgeBataille": "1500,1400"}), (("--bataille", "900,2000,defenseur"), {"-forgeBataille": "900,2000,defenseur"}),
                                            (("--siege",), {"-forgeSiege": "2450,16,defenseur,2300"}), (("--siege", "3000,12,assaillant"), {"-forgeSiege": "3000,12,assaillant"})],
                         ids=["sans_option", "armees_par_defaut", "armees_choisies", "siege_par_defaut", "siege_choisi"])
def test_un_essai_ouvre_le_jeu_sur_sa_bataille(faux_jeu, tmp_path, options, essai):
    """`--bataille` et `--siege` donnent au jeu leurs armées, et au service le drapeau qui les met en campagne ; sans elles, ni l'un ni l'autre. Le jeu
    reçoit toujours le port du service qu'on lui a lancé."""
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code, texte = _jouer(port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port), "--sans-ia", *options)
    assert code == 0, texte
    recu = json.loads(sortie.read_text(encoding="utf-8"))
    assert recu["epreuve"] == (HTTPStatus.BAD_REQUEST if essai else HTTPStatus.NOT_FOUND)
    lus = dict(zip(recu["arguments"], recu["arguments"][1:]))
    assert {k: v for k, v in lus.items() if k in ("-forgeBataille", "-forgeSiege", "-forgePort")} == essai | {"-forgePort": str(port)}


def test_la_carte_se_prepare_pendant_que_le_jeu_demarre(monkeypatch):
    """Avec `--carte`, le service calcule ce que la carte lira sans attendre qu'elle le demande, et sans retenir le jeu."""
    import sim.service as service

    jouer, port = _charger("jouer", LANCEUR), _port_libre()
    commence, finir, services = threading.Event(), threading.Event(), []

    def formes(monde, places):
        commence.set()
        assert finir.wait(DELAI_LANCEUR_S)
        return {"cells": []}

    class ServiceDansLeTest:
        """Le service que `Popen` lancerait, dans ce processus : on y lit ce qu'il garde déjà."""

        def __init__(self, commande, **options):
            self.serveur = service.ServeurMonde((HOTE, port), 0, 0)
            self.stdout, self.stderr = [f"service prêt sur {HOTE}:{port}\n"], []
            threading.Thread(target=self.serveur.serve_forever, daemon=True).start()
            services.append(self)

        def terminate(self):
            self.serveur.shutdown()
            self.serveur.server_close()

        def wait(self, timeout=None):
            return 0

    def jeu(commande, cwd=None):
        serveur = services[0].serveur
        assert commence.wait(MARGE_ECHEANCE_S), "le jeu démarre, et rien ne prépare la carte"
        assert serveur._formes_figees is None, "le jeu a attendu la carte pour démarrer"
        finir.set()
        echeance = time.monotonic() + DELAI_LANCEUR_S
        gardees = ("_carte_figee", "_formes_figees", "_atlas_figee", "_armes_figees")
        while manque := [nom for nom in gardees if getattr(serveur, nom) is None]:
            assert time.monotonic() < echeance, f"jamais préparé : {manque}"
            time.sleep(PAS_DE_SURVEILLANCE_S)
        return CODE_DU_JEU_QUI_PLANTE

    monkeypatch.setattr(service, "document_des_formes", formes)
    monkeypatch.setattr(jouer.subprocess, "Popen", ServiceDansLeTest)
    monkeypatch.setattr(jouer.subprocess, "call", jeu)
    try:
        code = jouer.main(["--port", str(port), "--carte", "--", sys.executable])
    finally:
        finir.set()
    assert code == CODE_DU_JEU_QUI_PLANTE
    assert port_refuse(port)


def test_une_carte_qui_ne_se_prepare_pas_ne_dit_rien(capsys):
    """Le service parti, le lanceur n'invente pas de panne : le jeu redemande, et c'est lui qui la nomme."""
    _charger("jouer", LANCEUR)._demander_la_carte(_port_libre())
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("options, cellules", [((), []), (("--cellule", "1175"), [1175])],
                         ids=["sans_option", "cellule_demandee"])
def test_seule_la_cellule_demandee_est_verifiee(faux_jeu, tmp_path, monkeypatch, options, cellules):
    jouer = _charger("jouer", LANCEUR)
    appels_regle, verifiees = [], []
    verifier_lieu = jouer._verifier_lieu

    def regle_interdite():
        appels_regle.append(True)
        raise AssertionError("_regle appelée par le lanceur")

    def relever_lieu(port, cellule, stderr):
        verifiees.append(cellule)
        return verifier_lieu(port, cellule, stderr)

    monkeypatch.setattr(jouer, "_regle", regle_interdite)
    monkeypatch.setattr(jouer, "_verifier_lieu", relever_lieu)
    port, sortie = _port_libre(), tmp_path / "recu.json"
    try:
        code = jouer.main(["--port", str(port), *options, "--",
                           *_commande_du_faux_jeu(faux_jeu, sortie, 0, port)])
    finally:
        assert port_refuse(port)
    assert code == 0
    assert appels_regle == []
    assert verifiees == cellules
    recu = json.loads(sortie.read_text(encoding="utf-8"))
    assert recu["forgeCell"] == (str(cellules[0]) if cellules else None)


def test_le_jeu_plante(faux_jeu, tmp_path):
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code, texte = _jouer(port, _commande_du_faux_jeu(faux_jeu, sortie, CODE_DU_JEU_QUI_PLANTE, port))
    assert code == CODE_DU_JEU_QUI_PLANTE, texte
    assert port_refuse(port)


def test_cellule_choisie(faux_jeu, tmp_path):
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code, texte = _jouer(
        port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port), "--cellule", str(CELLULE_DU_PANNEAU)
    )
    assert code == 0, texte
    recu = json.loads(sortie.read_text(encoding="utf-8"))
    assert recu["forgeCell"] == str(CELLULE_DU_PANNEAU)
    assert recu["statut"] == HTTPStatus.OK
    assert recu["cell_id"] == CELLULE_DU_PANNEAU
    assert port_refuse(port)


def test_cellule_absente_de_la_carte(faux_jeu, tmp_path):
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code, texte = _jouer(
        port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port), "--cellule", str(CELLULE_ABSENTE)
    )
    assert code != 0
    assert str(CELLULE_ABSENTE) in texte and str(HTTPStatus.NOT_FOUND.value) in texte, texte
    assert not sortie.exists(), "le jeu a été lancé malgré le refus du service"
    assert port_refuse(port)


def test_pas_de_build(tmp_path):
    port, absent = _port_libre(), tmp_path / "Forge.exe"
    lanceur = _lancer(port, [str(absent)])
    reponses = []
    while lanceur.poll() is None:
        reponses.append(not port_refuse(port))
        time.sleep(PAS_DE_SURVEILLANCE_S)
    texte, _ = lanceur.communicate(timeout=DELAI_LANCEUR_S)
    assert lanceur.returncode != 0
    assert str(absent) in texte and "builds" in texte, texte
    assert not any(reponses), "un service a répondu alors que le build manquait"
    assert port_refuse(port)


def test_port_deja_pris(faux_jeu, tmp_path):
    sortie = tmp_path / "recu.json"
    with socket.socket() as occupant:
        occupant.bind((HOTE, 0))
        occupant.listen()
        port = occupant.getsockname()[1]
        acceptes = []
        threading.Thread(target=lambda: acceptes.append(occupant.accept()), daemon=True).start()
        code, texte = _jouer(port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port))
        for connexion, _ in acceptes:
            connexion.close()
    assert code != 0
    assert str(port) in texte, texte
    assert not sortie.exists(), "le faux jeu a tourné sur un port déjà pris"


def test_le_meme_port_partout():
    from sim.service import DEFAULT_SERVICE_PORT

    jouer = _charger("jouer", LANCEUR)
    assert jouer.analyseur().get_default("port") == DEFAULT_SERVICE_PORT
    assert PANNEAU.is_file(), f"fichier absent : {PANNEAU}"
    trouve = re.search(r"DEFAULT_SERVICE_PORT\s*=\s*(\d+)\s*;", PANNEAU.read_text(encoding="utf-8"))
    assert trouve, f"constante DEFAULT_SERVICE_PORT introuvable dans {PANNEAU}"
    assert int(trouve.group(1)) == DEFAULT_SERVICE_PORT


@pytest.mark.parametrize("valeur", ["abc", "-1"], ids=["non_entiere", "negative"])
def test_cellule_invalide_refusee(faux_jeu, tmp_path, valeur):
    port, sortie = _port_libre(), tmp_path / "recu.json"
    code, texte = _jouer(port, _commande_du_faux_jeu(faux_jeu, sortie, 0, port), "--cellule", valeur)
    assert code != 0
    assert "--cellule" in texte and repr(valeur) in texte, texte
    assert not sortie.exists(), "le jeu a été lancé malgré une cellule invalide"
    assert port_refuse(port)


def _processus(code_python):
    return subprocess.Popen(
        [sys.executable, "-c", code_python],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _fin_de_stderr(jouer, processus):
    stderr = jouer.collections.deque(maxlen=jouer.LIGNES_STDERR_GARDEES)
    lecteur = threading.Thread(target=jouer._lire_flux, args=(processus.stderr, stderr.append))
    lecteur.start()
    return stderr, lecteur


def test_service_mort_avant_d_etre_pret():
    jouer = _charger("jouer", LANCEUR)
    service = _processus("import sys; sys.stderr.write('panne du service\\n'); sys.exit(1)")
    stderr, lecteur = _fin_de_stderr(jouer, service)
    service.wait(timeout=DELAI_LANCEUR_S)
    lecteur.join(timeout=DELAI_LANCEUR_S)
    with pytest.raises(RuntimeError) as erreur:
        jouer._attendre_pret(service, "service prêt sur 127.0.0.1:0", stderr)
    assert "s'est arrêté" in str(erreur.value)
    assert "panne du service" in str(erreur.value)


def test_service_muet_depasse_le_delai(monkeypatch):
    jouer = _charger("jouer", LANCEUR)
    monkeypatch.setattr(jouer, "DELAI_SERVICE_PRET_S", DELAI_COURT_S)
    service = _processus(f"import time; time.sleep({DELAI_LANCEUR_S})")
    try:
        stderr, _ = _fin_de_stderr(jouer, service)
        with pytest.raises(RuntimeError) as erreur:
            jouer._attendre_pret(service, "service prêt sur 127.0.0.1:0", stderr)
        assert "n'a pas dit" in str(erreur.value)
        assert str(DELAI_COURT_S) in str(erreur.value)
    finally:
        service.kill()
        service.wait()


def test_service_bavard_ne_devient_jamais_pret(monkeypatch):
    # Contre-épreuve du service muet : des lignes arrivent sans cesse, aucune n'est
    # « prêt ». L'échéance doit tomber quand même ; la boucle ne suit pas le flux.
    jouer = _charger("jouer", LANCEUR)
    monkeypatch.setattr(jouer, "DELAI_SERVICE_PRET_S", DELAI_COURT_S)
    service = _processus(
        "import sys\n"
        "while True:\n"
        "    print('toujours pas', flush=True)\n"
    )
    erreur = []

    def attendre(stderr):
        try:
            jouer._attendre_pret(service, "service prêt sur 127.0.0.1:0", stderr)
        except RuntimeError as exc:
            erreur.append(exc)

    fil = None
    try:
        stderr, _ = _fin_de_stderr(jouer, service)
        fil = threading.Thread(target=attendre, args=(stderr,))
        debut = time.monotonic()
        fil.start()
        fil.join(timeout=DELAI_COURT_S + MARGE_ECHEANCE_S)
        duree = time.monotonic() - debut
        assert not fil.is_alive(), (
            "l'attente continue après l'échéance alors que des lignes arrivent"
        )
        assert len(erreur) == 1
        message = str(erreur[0])
        assert "n'a pas dit" in message, message
        assert str(DELAI_COURT_S) in message
        assert DELAI_COURT_S <= duree < DELAI_COURT_S + MARGE_ECHEANCE_S
    finally:
        service.kill()
        service.wait(timeout=DELAI_LANCEUR_S)
        if fil is not None:
            fil.join(timeout=DELAI_LANCEUR_S)


def test_service_mort_apres_s_etre_dit_pret():
    jouer = _charger("jouer", LANCEUR)
    port = _port_libre()
    stderr = jouer.collections.deque(["panne du service"])
    with pytest.raises(RuntimeError) as erreur:
        jouer._verifier_lieu(port, CELLULE_DU_PANNEAU, stderr)
    message = str(erreur.value)
    assert "sans réponse" in message and "URLError" in message, message
    assert f"{HOTE}:{port}" in message
    assert "panne du service" in message


def test_service_qui_ne_repond_pas_depasse_le_delai(monkeypatch):
    jouer = _charger("jouer", LANCEUR)
    monkeypatch.setattr(jouer, "DELAI_REQUETE_S", DELAI_COURT_S)
    stderr = jouer.collections.deque(["service bloqué"])
    with socket.socket() as muet:
        # Écoute sans jamais répondre : la connexion aboutit, la réponse ne vient pas.
        muet.bind((HOTE, 0))
        muet.listen()
        with pytest.raises(RuntimeError) as erreur:
            jouer._verifier_lieu(muet.getsockname()[1], CELLULE_DU_PANNEAU, stderr)
    message = str(erreur.value)
    assert "sans réponse" in message and "timed out" in message, message
    assert "service bloqué" in message
