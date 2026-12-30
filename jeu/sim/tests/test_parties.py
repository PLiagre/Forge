"""Les parties du joueur (`sim/parties.py` et les routes `/parties` du service) : sauver, lister, reprendre, effacer,
la sauvegarde automatique et l'écriture entière ou rien.

Tout s'écrit dans `tmp_path`. L'identité au bit près d'une partie relue est jugée par `test_sauvegarde.py` ; ici, c'est
ce que le service en fait : ce qu'il remplace, ce qu'il oublie, ce qu'il garde.
"""
from contextlib import contextmanager
from datetime import datetime
import errno
import gc
import hashlib
import io
import json
import os
import pathlib
import random
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote
import weakref

import pytest

from sim import parties as P, sauvegarde as S, service
from sim.parties import NomInvalide, PartieInconnue, Parties
from sim.tests.test_monde import requete_service
from sim.world import World

SAVOIE, FRANCE, CHAMBERY = "grande-12", "grande-3", 10433
JEU = pathlib.Path(__file__).resolve().parents[2]
JOURS_AVANT, JOURS_APRES = 5, 4
# Mesurée sur le VPS : 30 à 40 ms au premier jour, 70 à 180 ms une fois les trente jours de flux pleins.
BUDGET_DE_LA_PRISE_S = 0.4

ROUTES = (
    "/monde", "/modificateurs", "/guerres", "/terres", "/lieux", "/paysage", "/ia", "/maisons",
    f"/maison?id={SAVOIE}", f"/pays?maison={SAVOIE}", f"/province?cell={CHAMBERY}&maison={SAVOIE}",
    f"/guerres/ordres?maison={SAVOIE}&cell={CHAMBERY}", f"/guerres/paix?maison={SAVOIE}&cible={FRANCE}",
    f"/evenement?maison={SAVOIE}", f"/alertes?maison={SAVOIE}", f"/registre?maison={SAVOIE}", f"/temps?cell={CHAMBERY}",
    f"/lieu?cell={CHAMBERY}", f"/lieu?cell={CHAMBERY}&bourg=1", f"/plan?cell={CHAMBERY}", "/plan?cell=10103",
    "/lieu?cell=10103", f"/occupation?cell={CHAMBERY}", f"/site?cell={CHAMBERY}", f"/cite?cell={CHAMBERY}",
    f"/cite/metiers?cell={CHAMBERY}", f"/cite/livre?cell={CHAMBERY}", f"/cite/quartiers?cell={CHAMBERY}",
    f"/cite/devis?cell={CHAMBERY}&maison={SAVOIE}&ouvrage=logis", "/bataille?id=0",
    "/carte", "/departs", "/atlas", "/armes", "/jouables",
)


# --- Le service sous la main --------------------------------------------------------

@contextmanager
def _service(parties, seed=0, ia=True, sauver_seul=False):
    serveur = service.ServeurMonde(("127.0.0.1", 0), seed, 0, ia=ia, parties=parties, sauver_seul=sauver_seul)
    fil = threading.Thread(target=serveur.serve_forever, kwargs={"poll_interval": 0.05})
    fil.start()
    try:
        yield serveur, serveur.server_address[1]
    finally:
        serveur.shutdown()
        serveur.server_close()
        fil.join()


def _get(port, chemin):
    statut, document, _octets = requete_service(port, chemin)
    return statut, document


def _post(port, chemin):
    statut, document, _octets = requete_service(port, chemin, "POST")
    return statut, document


def _choisir(port):
    statut, document, _ = requete_service(
        port, "/intention", "POST", json.dumps({"type": "choisir_depart", "maison": SAVOIE}).encode())
    assert statut == 200, document


def _jouer(port, jours):
    statut, document = _post(port, f"/tick?n={jours}")
    assert statut == 200 and document["bataille"] is None, document
    return document["tick"]


def _sauver(port, nom):
    statut, document = _post(port, f"/parties/sauver?nom={quote(nom)}")
    assert statut == 200, document
    return document["partie"]


def _reprendre(port, identifiant, suite=""):
    statut, document = _post(port, f"/parties/reprendre?id={identifiant}{suite}")
    assert statut == 200, document
    return document


def _lire(port, routes=ROUTES) -> dict:
    return {route: requete_service(port, route)[0::2] for route in routes}


def _ecarts(voulu, lu) -> list:
    return [route for route in voulu if lu[route] != voulu[route]]


def _fichiers(dossier) -> dict:
    return {chemin.name: chemin.read_bytes() for chemin in sorted(pathlib.Path(dossier).iterdir())}


@pytest.fixture(scope="module")
def monte(tmp_path_factory):
    """Un service de la graine 0, la Savoie choisie, quelques jours joués, et cette partie en octets."""
    dossier = tmp_path_factory.mktemp("depart")
    with _service(Parties(dossier)) as (serveur, port):
        _choisir(port)
        _jouer(port, JOURS_AVANT)
        fiche = _sauver(port, "départ")
        yield serveur, port, (dossier / f"{fiche['id']}.forge").read_bytes()


@pytest.fixture
def servi(monte, tmp_path):
    """Le même service, revenu à la partie de départ, son dossier des parties neuf."""
    serveur, port, octets = monte
    serveur.parties = Parties(tmp_path / "parties")
    serveur.parties.ecrire("depart", octets)
    serveur.sauver_seul = False
    serveur._ecriture = serveur._derniere_automatique = serveur._erreur_automatique = None
    _reprendre(port, "depart")
    serveur.parties.effacer("depart")
    yield serveur, port


# --- 1. Sauver, reprendre, continuer ------------------------------------------------

def test_par_le_service_une_partie_sauvee_se_reprend_et_continue_pareil(tmp_path):
    dossier = tmp_path / "parties"
    with _service(Parties(dossier)) as (serveur, port), _service(Parties(dossier), seed=5, ia=False) as (autre, ailleurs):
        _choisir(port)
        tick = _jouer(port, JOURS_AVANT)
        assert _get(port, "/parties")[1]["parties"] == [] and not dossier.exists()
        fiche = _sauver(port, "Été à Chambéry")
        voulu = _lire(port)
        assert {voulu[route][0] for route in ("/monde", "/ia", f"/plan?cell={CHAMBERY}", f"/cite?cell={CHAMBERY}")} == {200}
        assert fiche["id"] == P.identifiant_de("Été à Chambéry") and fiche["nom"] == "Été à Chambéry"
        assert fiche["tick"] == tick and fiche["date"] == serveur.world.date_simulation and fiche["graine"] == 0
        assert fiche["maison"]["id"] == SAVOIE and fiche["maison"]["nom"] and fiche["partie"] == serveur.partie
        assert fiche["automatique"] is False and fiche["ia"] is True and fiche["jours_par_seconde"] == 0
        assert fiche["refus"] is None and fiche["octets"] == (dossier / f"{fiche['id']}.forge").stat().st_size
        assert datetime.fromisoformat(fiche["ecrite_le"]).utcoffset().total_seconds() == 0

        _jouer(port, JOURS_APRES)
        continuee = _lire(port)
        assert len(_ecarts(voulu, continuee)) > 5
        assert _get(port, "/parties")[1] == {
            "parties": [fiche],
            "automatique": {"active": False, "tous_les_jours": 30, "tick": None, "erreur": None},
        }
        reprise = _reprendre(port, fiche["id"])
        assert reprise["partie"] == fiche and reprise["horloge"] == _get(port, "/horloge")[1]
        assert reprise["horloge"]["tick"] == tick and reprise["horloge"]["duree_dernier_jour_ms"] == -1
        assert _ecarts(voulu, _lire(port)) == []
        _jouer(port, JOURS_APRES)
        assert _ecarts(continuee, _lire(port)) == []

        # Un autre service, d'une autre graine, sans IA, au même tick, toutes ses routes déjà lues : ses caches sont
        # pleins de son monde.
        _jouer(ailleurs, tick)
        avant = _lire(ailleurs)
        assert {f"/plan?cell={CHAMBERY}", f"/pays?maison={SAVOIE}", "/monde", "/ia"} <= set(_ecarts(voulu, avant))
        etat_d_avant = autre.etat_publie
        _reprendre(ailleurs, fiche["id"])
        assert _ecarts(voulu, _lire(ailleurs)) == []
        # Une lecture commencée avant la reprise ne mêle pas son plan à la base de l'autre monde.
        for lecture in (autre.octets_plan, autre.octets_occupation):
            assert lecture(etat_d_avant, CHAMBERY) == lecture(autre.etat_publie, CHAMBERY)
        assert autre.partie == fiche["partie"] and autre.ia is True
        _jouer(ailleurs, JOURS_APRES)
        assert _ecarts(continuee, _lire(ailleurs)) == []


def test_la_vitesse_se_reprend_ou_se_remplace(servi):
    serveur, port = servi
    assert _post(port, "/vitesse?jours_par_seconde=0.001")[0] == 200
    fiche = _sauver(port, "lente")
    assert fiche["jours_par_seconde"] == 0.001
    _post(port, "/vitesse?jours_par_seconde=0")
    assert _reprendre(port, fiche["id"])["horloge"]["jours_par_seconde"] == 0.001
    assert _reprendre(port, fiche["id"], "&jours_par_seconde=0")["horloge"]["jours_par_seconde"] == 0
    for suite in ("&jours_par_seconde=-1", "&jours_par_seconde=", "&jours_par_seconde=1&jours_par_seconde=2"):
        statut, document = _post(port, f"/parties/reprendre?id={fiche['id']}{suite}")
        assert statut == 400 and "jours_par_seconde invalide" in document["erreur"], suite


def test_la_carte_et_les_contours_figes_ne_se_refont_que_si_les_ancres_changent(servi):
    serveur, port = servi
    fiche = _sauver(port, "figées")
    carte, formes = serveur.carte_figee(), serveur._formes_figees
    atlas, armes = serveur.atlas_figee(), serveur.armes_figees()
    serveur._formes_figees = b"{}"
    try:
        _reprendre(port, fiche["id"])
        assert serveur._carte_figee is carte and serveur._formes_figees == b"{}"
        # Une partie d'autres tables : ses bourgs ne sont pas ancrés au même endroit.
        cellule = min(serveur.world.ancres_des_bourgs)
        serveur.world.ancres_des_bourgs = serveur.world.ancres_des_bourgs | {cellule: (None, None, (), ())}
        deplacee = _sauver(port, "ancres déplacées")
        _reprendre(port, fiche["id"])
        serveur._formes_figees = b"{}"
        _reprendre(port, deplacee["id"])
        assert serveur._carte_figee is None and serveur._formes_figees is None
        assert serveur._atlas_figee is atlas and serveur._armes_figees is armes
    finally:
        serveur._formes_figees = formes


# --- 2. Rien de ce que le service tient ne s'oublie ---------------------------------

SAUVES = {"world", "rng", "releve", "ia", "partie"}
LUS_DU_MONDE = {"_maisons_ia", "_sources_noms", "_sources_pays", "_pays_du_tick", "_rejouees", "_bases", "_rues_de_base",
                "_sites", "_occupations_base", "_places", "_terres", "_terres_du_paysage", "_bati", "_empreinte_noms",
                "_noms"}
# De la carte, des tables ou d'un fichier : leur calcul est long, et une reprise ne les change pas. La carte et les
# contours suivent aussi les ancres des bourgs, qu'une reprise compare.
FIGES = {"_carte_figee", "_formes_figees", "_atlas_figee", "_armes_figees", "_villes_3d"}
OUTILS = {"epreuve", "parties", "sauver_seul", "_epoque", "_sauvee_au_tick", "_ecriture", "_derniere_automatique",
          "_erreur_automatique", "verrou_tick", "verrou_carte", "verrou_formes", "verrou_atlas", "verrou_base",
          "verrou_maisons", "condition_vitesse", "_generation_vitesse", "_arret_horloge", "_tick_en_cours",
          "_signature_noms", "_lus_du_monde", "etat_publie", "_fil_horloge"}


def test_chaque_attribut_du_service_est_range(monte):
    serveur, _port, _octets = monte
    with ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as nu:
        # `_threads` : la liste que socketserver pose à la première requête.
        propres = set(vars(serveur)) - set(vars(nu)) - {"_threads"}
    ranges = SAUVES | LUS_DU_MONDE | FIGES | OUTILS
    assert propres == ranges, (
        f"attributs de ServeurMonde non rangés : {sorted(propres - ranges)} ; rangés et disparus : "
        f"{sorted(ranges - propres)}. Un état qui change le monde se sauve (`_prendre_la_partie`, "
        "`reprendre_la_partie`) ; un cache tiré du monde se remet à neuf dans `_relire_le_monde` ; le reste se range "
        "dans ce test.")
    assert set(serveur._lus_du_monde) == LUS_DU_MONDE, (
        "`_relire_le_monde` et ce test ne rangent pas les mêmes caches : un cache tiré du monde et posé ailleurs "
        "survivrait à une reprise.")


# --- 3. Les refus, sans rien abîmer -------------------------------------------------

def test_un_fichier_coupe_se_liste_avec_son_refus_et_n_abime_rien(servi):
    serveur, port = servi
    bonne = _sauver(port, "bonne")
    voulu = _lire(port)
    _jouer(port, 2)
    seconde = _sauver(port, "seconde")
    dossier = serveur.parties.dossier
    entiere = (dossier / f"{seconde['id']}.forge").read_bytes()
    (dossier / "coupee.forge").write_bytes(entiere[:len(entiere) // 2])
    # Le bon en-tête et la bonne taille, un corps changé : seule la reprise le voit.
    (dossier / "changee.forge").write_bytes(entiere[:-1] + bytes((entiere[-1] ^ 1,)))
    (dossier / "autre-chose.forge").write_bytes(b"une liste de courses\n")
    (dossier / "Nom Refuse.forge").write_bytes(entiere)
    avant, monde, etat, publie = _fichiers(dossier), serveur.world, serveur.etat_publie, _lire(port)

    fiches = {fiche["id"]: fiche for fiche in _get(port, "/parties")[1]["parties"]}
    assert set(fiches) == {bonne["id"], seconde["id"], "coupee", "changee", "autre-chose"}
    assert fiches["coupee"]["refus"] == "Ce fichier de partie est abîmé ou incomplet."
    assert fiches["autre-chose"]["refus"] == "Ce fichier n'est pas une partie de Forge."
    # L'en-tête a survécu à la coupe : la liste dit quelle partie c'était.
    assert fiches["coupee"]["nom"] == "seconde" and fiches["coupee"]["octets"] == len(entiere) // 2
    assert fiches["autre-chose"]["nom"] is None
    assert fiches[bonne["id"]] == bonne and fiches[seconde["id"]] == seconde
    for identifiant in ("coupee", "changee", "autre-chose"):
        statut, document = _post(port, f"/parties/reprendre?id={identifiant}")
        assert statut == 409 and ("abîmé" in document["erreur"] or "pas une partie" in document["erreur"]), document
        assert serveur.world is monde and serveur.etat_publie is etat
    assert _ecarts(publie, _lire(port)) == [] and _fichiers(dossier) == avant

    _reprendre(port, bonne["id"])
    assert _ecarts(voulu, _lire(port)) == [] and _fichiers(dossier) == avant
    assert _post(port, "/parties/effacer?id=coupee") == (200, {"efface": "coupee"})
    assert "coupee.forge" not in _fichiers(dossier)
    assert _post(port, "/parties/effacer?id=coupee")[0] == 404


def test_une_partie_d_une_autre_version_ou_d_une_autre_carte_se_liste_avec_son_nom_et_son_refus(servi, monkeypatch, tmp_path):
    """La liste la dit déjà : le joueur n'attend pas d'avoir cliqué pour l'apprendre."""
    serveur, port = servi
    fiche = _sauver(port, "ancienne")
    capture = S.capturer(serveur.world, {})
    autrement = capture._replace(classes=capture.classes | {"sim.model.Cell": ["cell_id"]})
    serveur.parties.ecrire("rangee-autrement", S.emballer(autrement, {"nom": "rangée autrement"}))
    par_id = {f["id"]: f for f in _get(port, "/parties")[1]["parties"]}
    assert par_id[fiche["id"]] == fiche
    assert par_id["rangee-autrement"]["nom"] == "rangée autrement" and "autre version" in par_id["rangee-autrement"]["refus"]
    carte = tmp_path / "carte.json"
    carte.write_bytes(b"{}")
    monkeypatch.setattr("sim.world.CARTE_PATH", carte)
    par_id = {f["id"]: f for f in _get(port, "/parties")[1]["parties"]}
    assert par_id[fiche["id"]]["nom"] == "ancienne" and "autre carte" in par_id[fiche["id"]]["refus"]


def test_des_fichiers_hostiles_se_listent_sans_rien_casser(servi):
    serveur, port = servi
    capture = S.capturer(serveur.world, {})
    serveur.parties.ecrire("sans-service", S.emballer(capture, {"nom": ["x"], "tick": 3, "octets": 0, "intrus": 1}))
    # Un en-tête juste dont la fiche porte une demi-paire : aucune réponse ne saurait l'écrire.
    premiere, entete, corps = S.emballer(capture, {"nom": "ZZZ"}).split(b"\n", 2)
    entete = entete.replace(b'"ZZZ"', b'"\\ud800"')
    premiere = premiere.rsplit(b" ", 1)[0] + b" " + hashlib.sha256(entete).hexdigest().encode()
    serveur.parties.ecrire("surrogat", b"\n".join((premiere, entete, corps)))
    fiches = {fiche["id"]: fiche for fiche in _get(port, "/parties")[1]["parties"]}
    assert fiches["surrogat"]["refus"] == "Ce fichier de partie est abîmé ou incomplet."
    assert set(fiches["sans-service"]) == {*P.CHAMPS_DE_LA_FICHE, "octets", "refus"}
    assert fiches["sans-service"]["tick"] == 3 and fiches["sans-service"]["id"] == "sans-service"
    monde = serveur.world
    statut, document = _post(port, "/parties/reprendre?id=sans-service")
    assert statut == 409 and "abîmé" in document["erreur"] and serveur.world is monde
    vrai = {"rng": serveur.rng, "releve": serveur.releve, "ia": True, "jours_par_seconde": 0, "partie": serveur.partie}
    for cle, faux in (("rng", 3), ("releve", {}), ("ia", 1), ("jours_par_seconde", -1), ("partie", "../x")):
        serveur.parties.ecrire("faux", S.emballer(S.capturer(serveur.world, vrai | {cle: faux}), {}))
        statut, document = _post(port, "/parties/reprendre?id=faux")
        assert statut == 409 and serveur.world is monde, (cle, document)


def test_une_reprise_dont_la_publication_echoue_garde_l_ancien_monde(servi, monkeypatch):
    serveur, port = servi
    bonne = _sauver(port, "bonne")
    _jouer(port, 2)
    temoin = _sauver(port, "témoin")
    publie = _lire(port)
    avant = {nom: getattr(serveur, nom) for nom in (*SAUVES, *LUS_DU_MONDE, "etat_publie", "_epoque",
                                                    "_generation_vitesse", "_sauvee_au_tick")}

    def echouer(*_arguments):
        raise RuntimeError("publication impossible")

    with monkeypatch.context() as contexte:
        contexte.setattr(service.ServeurMonde, "_construire_etat", echouer)
        statut, document = _post(port, f"/parties/reprendre?id={bonne['id']}")
    assert statut == 409 and document["erreur"] == "Cette partie ne se reprend pas : son monde ne se publie pas."
    assert [nom for nom, valeur in avant.items() if getattr(serveur, nom) is not valeur] == []
    assert _ecarts(publie, _lire(port)) == []
    _jouer(port, 2)
    continuee = _lire(port)
    _reprendre(port, temoin["id"])
    _jouer(port, 2)
    assert _ecarts(continuee, _lire(port)) == []


def test_les_demandes_refusees_disent_pourquoi(servi):
    serveur, port = servi
    for chemin in ("/parties/sauver", "/parties/sauver?nom=a&nom=b", "/parties/reprendre", "/parties/effacer"):
        statut, document = _post(port, chemin)
        assert statut == 400 and "attendu une seule valeur" in document["erreur"], chemin
    for nom, phrase in (("", "Donnez un nom"), ("%20%20", "Donnez un nom"), ("a%0Ab", "caractère de contrôle"),
                        ("a" * 61, "trop long")):
        statut, document = _post(port, f"/parties/sauver?nom={nom}")
        assert statut == 400 and phrase in document["erreur"], nom
    for identifiant in ("absente", "..%2Fx", "a%2Fb", "C%3A%5Cx", ""):
        for route in ("reprendre", "effacer"):
            statut, document = _post(port, f"/parties/{route}?id={identifiant}")
            assert statut == 404 and "partie inconnue" in document["erreur"], (route, identifiant)
    assert not serveur.parties.dossier.exists() or _fichiers(serveur.parties.dossier) == {}
    assert _get(port, "/parties/sauver?nom=x")[0] == 404

    parties, serveur.parties = serveur.parties, None
    try:
        for methode, chemin in (("GET", "/parties"), ("POST", "/parties/sauver?nom=x"),
                                ("POST", "/parties/reprendre?id=x"), ("POST", "/parties/effacer?id=x")):
            statut, document, _ = requete_service(port, chemin, methode)
            assert statut == 404 and "ne garde aucune partie" in document["erreur"], chemin
    finally:
        serveur.parties = parties


def test_un_disque_ou_un_monde_qui_refusent_se_disent(servi, monkeypatch):
    serveur, port = servi
    with monkeypatch.context() as contexte:
        contexte.setattr(os, "fsync", _disque_plein)
        statut, document = _post(port, "/parties/sauver?nom=plein")
    assert statut == 500 and "le dossier des parties ne répond pas" in document["erreur"]
    assert _fichiers(serveur.parties.dossier) == {}
    serveur.world.nouveau = 1
    try:
        statut, document = _post(port, "/parties/sauver?nom=intrus")
    finally:
        del serveur.world.nouveau
    assert statut == 500 and "nouveau" in document["erreur"]


# --- 4. Un fichier entier ou rien ---------------------------------------------------

def _disque_plein(*_arguments):
    raise OSError(errno.ENOSPC, "No space left on device")


@pytest.mark.parametrize("appel", ("replace", "fsync"))
def test_une_ecriture_qui_echoue_laisse_l_ancienne_partie(tmp_path, monkeypatch, appel):
    parties = Parties(tmp_path)
    parties.ecrire("p", b"l'ancienne")
    monkeypatch.setattr(os, appel, _disque_plein)
    with pytest.raises(OSError):
        parties.ecrire("p", b"la neuve, plus longue")
    assert _fichiers(tmp_path) == {"p.forge": b"l'ancienne"}


def test_un_fichier_tenu_un_instant_se_remplace_apres_quelques_essais(tmp_path, monkeypatch):
    vrai, essais = os.replace, []

    def tenu(source, cible):
        essais.append(cible)
        if len(essais) < 3:
            raise PermissionError("tenu par un antivirus")
        vrai(source, cible)

    parties = Parties(tmp_path)
    monkeypatch.setattr(os, "replace", tenu)
    parties.ecrire("p", b"neuve")
    assert len(essais) == 3 and _fichiers(tmp_path) == {"p.forge": b"neuve"}

    def tenu_toujours(*_arguments):
        essais.append(None)
        raise PermissionError("tenu")

    essais.clear()
    monkeypatch.setattr(os, "replace", tenu_toujours)
    with pytest.raises(PermissionError):
        parties.ecrire("p", b"refusee")
    assert 1 < len(essais) < 10 and _fichiers(tmp_path) == {"p.forge": b"neuve"}


def test_les_temporaires_ne_se_listent_pas_et_les_vieux_des_notres_s_otent(tmp_path):
    parties = Parties(tmp_path)
    vieux, recent, etranger = "p.0123456789abcdef.tmp", "p.fedcba9876543210.tmp", "rapport.tmp"
    for nom in (vieux, recent, etranger):
        (tmp_path / nom).write_bytes(b"moitie")
    for nom in (vieux, etranger):
        os.utime(tmp_path / nom, (0, 0))
    assert parties.lister() == []
    parties.ecrire("p", b"x")
    assert sorted(_fichiers(tmp_path)) == sorted(("p.forge", recent, etranger))


def _partie_entiere(taille) -> bytes:
    """Une partie dont le corps, incompressible, est long à écrire."""
    attributs = S.capturer(World({}, []), {}).attributs
    return S.emballer(S.Capture(os.urandom(taille), attributs, {}), {"nom": "lourde"})


def _est_entiere(octets) -> bool:
    flux = io.BytesIO(octets)
    entete = S.lire_entete(flux, len(octets))
    return hashlib.sha256(flux.read()).hexdigest() == entete["corps"]["sha256"]


ECRIVAIN = """
import os, pathlib, resource, signal, sys
from sim.parties import Parties
dossier, sources = sys.argv[1], sys.argv[2:]
octets = [pathlib.Path(source).read_bytes() for source in sources]
parties = Parties(dossier)
if os.environ.get("LIMITE"):
    # Le noyau tue le processus au milieu de l'écriture, à la taille dite.
    signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
    limite = int(os.environ["LIMITE"])
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (limite, limite))
    parties.ecrire("p", octets[0])
    sys.exit(0)
print("pret", flush=True)
while True:
    for contenu in octets:
        parties.ecrire("p", contenu)
"""


def _ecrivain(dossier, sources, **environnement):
    return subprocess.Popen([sys.executable, "-c", ECRIVAIN, str(dossier), *map(str, sources)], cwd=JEU,
                            env=os.environ | environnement, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


@pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_FSIZE et SIGXFSZ n'existent pas sous Windows")
def test_un_processus_tue_au_milieu_d_une_ecriture_laisse_l_ancienne_partie(tmp_path):
    dossier, neuve = tmp_path / "parties", _partie_entiere(1_000_000)
    ancienne = _partie_entiere(1000)
    Parties(dossier).ecrire("p", ancienne)
    (tmp_path / "neuve").write_bytes(neuve)
    fait = _ecrivain(dossier, [tmp_path / "neuve"], LIMITE=str(len(neuve) // 2))
    _sortie, erreurs = fait.communicate(timeout=60)
    assert fait.returncode == -signal.SIGXFSZ, erreurs
    assert Parties(dossier).lire("p") == ancienne
    fiches = Parties(dossier).lister()
    assert [(fiche["id"], fiche["refus"]) for fiche in fiches] == [("p", None)]
    # La moitié écrite est restée à côté, sous un nom de temporaire.
    assert sorted(chemin.suffix for chemin in dossier.iterdir()) == [".forge", ".tmp"]


@pytest.mark.skipif(sys.platform == "win32", reason="SIGKILL n'existe pas sous Windows")
def test_des_ecritures_repetees_tuees_net_laissent_toujours_une_partie_entiere(tmp_path):
    dossier = tmp_path / "parties"
    contenus = [_partie_entiere(2_000_000), _partie_entiere(3_000_000)]
    sources = []
    for rang, contenu in enumerate(contenus):
        sources.append(tmp_path / str(rang))
        sources[rang].write_bytes(contenu)
    Parties(dossier).ecrire("p", contenus[0])
    hasard = random.Random(7)
    for _ in range(8):
        fait = _ecrivain(dossier, sources)
        assert fait.stdout.readline() == b"pret\n"
        time.sleep(hasard.uniform(0.01, 0.15))
        fait.send_signal(signal.SIGKILL)
        fait.communicate(timeout=60)
        lu = Parties(dossier).lire("p")
        assert lu in contenus and _est_entiere(lu)


# --- 5. Les noms et les identifiants ------------------------------------------------

def test_deux_noms_differents_ne_tombent_pas_sur_le_meme_fichier():
    noms = ("Savoie", "savoie", "SAVOIE", "Savoié", "Sa voie", "Sa-voie", "Été", "Ete", "é", "e\u0301", "⚜", "♜",
            "a" * 60, "a" * 59 + "b", "auto 0123abcd 1", "con", "nul", "../x", "a/b", "C:\\x")
    identifiants = [P.identifiant_de(nom) for nom in noms]
    assert len({identifiant.casefold() for identifiant in identifiants}) == len(noms)
    for nom, identifiant in zip(noms, identifiants):
        assert P._IDENTIFIANT.fullmatch(identifiant) and identifiant not in P._PERIPHERIQUES, nom
        assert not identifiant.startswith("auto-") or len(identifiant.rsplit("-", 1)[1]) > 1, nom
    assert P.identifiant_de("Été à Chambéry").startswith("ete-a-chambery-")
    assert P.identifiant_de("  Savoie \t") == P.identifiant_de("Savoie")


@pytest.mark.parametrize("nom", ("", "   ", "a" * 61, "a\nb", "a\x00b", "a\x7f", "\ud800", None, 3))
def test_un_nom_vide_trop_long_ou_de_controle_se_refuse(nom):
    with pytest.raises(NomInvalide):
        P.identifiant_de(nom)


@pytest.mark.parametrize("identifiant", ("../x", "a/b", "a\\b", "C:\\x", "", "..", "x.forge", "A", "a\n", "a" * 65, "nul",
                                         "com1", None))
def test_un_identifiant_hostile_ne_touche_pas_au_disque(tmp_path, identifiant):
    dehors = tmp_path / "x.forge"
    dehors.write_bytes(b"ailleurs")
    parties = Parties(tmp_path / "parties")
    for action in (lambda: parties.lire(identifiant), lambda: parties.effacer(identifiant),
                   lambda: parties.ecrire(identifiant, b"x")):
        with pytest.raises(PartieInconnue):
            action()
    assert _fichiers(tmp_path) == {"x.forge": b"ailleurs"}


def test_la_liste_va_de_la_plus_recente_a_la_plus_ancienne(tmp_path):
    parties = Parties(tmp_path)
    capture = S.Capture(b"", (), {})
    for identifiant, instant in (("b", "2026-01-02"), ("c", "2026-01-03"), ("a", "2026-01-02"), ("d", "2026-01-01")):
        parties.ecrire(identifiant, S.emballer(capture, {"ecrite_le": f"{instant}T00:00:00.000+00:00"}))
    (tmp_path / "casse.forge").write_bytes(b"?")
    os.utime(tmp_path / "casse.forge", (0, 0))
    assert [fiche["id"] for fiche in parties.lister()] == ["c", "a", "b", "d", "casse"]
    assert all("rangement" not in fiche for fiche in parties.lister())


# --- 6. La sauvegarde automatique ---------------------------------------------------

def _automatiques(serveur) -> list:
    return [fiche for fiche in serveur.parties.lister() if fiche["automatique"]]


def _attendre_l_ecriture(serveur):
    if serveur._ecriture is not None:
        serveur._ecriture.join(30)
        assert not serveur._ecriture.is_alive()


def test_au_trentieme_jour_la_partie_se_sauve_seule(servi):
    serveur, port = servi
    serveur.sauver_seul = True
    assert service.JOURS_ENTRE_DEUX_SAUVEGARDES == 30
    _jouer(port, 29)
    assert serveur._ecriture is None and not serveur.parties.lister()
    tick = _jouer(port, 1)
    _attendre_l_ecriture(serveur)
    (fiche,) = _automatiques(serveur)
    assert fiche["id"] == f"auto-{serveur.partie}-1" and fiche["nom"] == "Sauvegarde automatique"
    assert fiche["tick"] == tick and fiche["maison"]["id"] == SAVOIE and fiche["refus"] is None
    assert _get(port, "/parties")[1]["automatique"] == {"active": True, "tous_les_jours": 30, "tick": tick, "erreur": None}
    voulu = _lire(port, ("/monde", "/ia", f"/plan?cell={CHAMBERY}", f"/pays?maison={SAVOIE}"))
    _jouer(port, 2)
    _reprendre(port, fiche["id"])
    assert _ecarts(voulu, _lire(port, tuple(voulu))) == []


def test_une_ecriture_lente_ne_retient_ni_les_jours_ni_les_lectures(servi, monkeypatch):
    serveur, port = servi
    serveur.sauver_seul = True
    monkeypatch.setattr(service, "JOURS_ENTRE_DEUX_SAUVEGARDES", 3)
    ouvre, appele, ecrire, appels = threading.Event(), threading.Event(), serveur.parties.ecrire, []

    def lente(identifiant, octets):
        appels.append(identifiant)
        appele.set()
        assert ouvre.wait(60)
        ecrire(identifiant, octets)

    monkeypatch.setattr(serveur.parties, "ecrire", lente)
    try:
        depart = _jouer(port, 3)
        assert appele.wait(30)
        # L'écriture d'avant n'est pas finie : les jours et les lectures passent, aucune autre ne part.
        assert _jouer(port, 5) == depart + 5
        assert _get(port, "/monde")[1]["tick"] == depart + 5
        assert _get(port, "/parties")[1]["parties"] == [] and len(appels) == 1
    finally:
        ouvre.set()
    _attendre_l_ecriture(serveur)
    assert [fiche["tick"] for fiche in _automatiques(serveur)] == [depart]
    # La suivante, due depuis des jours, part au jour qui suit.
    _jouer(port, 1)
    _attendre_l_ecriture(serveur)
    assert [fiche["tick"] for fiche in _automatiques(serveur)] == [depart + 6, depart]


def test_les_automatiques_tournent_sur_trois_fichiers(servi, monkeypatch):
    serveur, port = servi
    serveur.sauver_seul = True
    monkeypatch.setattr(service, "JOURS_ENTRE_DEUX_SAUVEGARDES", 2)
    _sauver(port, "à la main")
    ecrites = []
    for _ in range(5):
        ecrites.append(_jouer(port, 2))
        _attendre_l_ecriture(serveur)
    automatiques = _automatiques(serveur)
    assert [fiche["tick"] for fiche in automatiques] == ecrites[::-1][:3]
    assert sorted(fiche["id"] for fiche in automatiques) == [f"auto-{serveur.partie}-{rang}" for rang in (1, 2, 3)]
    assert [fiche["id"][-1] for fiche in automatiques] == ["2", "1", "3"]
    assert len(serveur.parties.lister()) == 4
    # Un des trois qui manque se récrit d'abord.
    serveur.parties.effacer(f"auto-{serveur.partie}-1")
    assert serveur.parties.prochaine_automatique(serveur.partie) == f"auto-{serveur.partie}-1"
    # Une autre partie a ses trois fichiers à elle.
    assert serveur.parties.prochaine_automatique("0" * 8) == "auto-00000000-1"


@pytest.mark.parametrize("sans", ("maison", "sauver_seul", "parties"))
def test_elle_ne_s_ecrit_pas(servi, monkeypatch, sans):
    serveur, port = servi
    monkeypatch.setattr(service, "JOURS_ENTRE_DEUX_SAUVEGARDES", 2)
    parties = serveur.parties
    serveur.sauver_seul = sans != "sauver_seul"
    if sans == "maison":
        serveur.world.maison_du_joueur = None
    elif sans == "parties":
        serveur.parties = None
    try:
        _jouer(port, 5)
        assert serveur._ecriture is None and serveur._erreur_automatique is None
    finally:
        serveur.parties = parties
    assert parties.lister() == []


def test_un_disque_plein_ne_coupe_pas_le_temps_et_se_dit(servi, monkeypatch, capsys):
    serveur, port = servi
    serveur.sauver_seul = True
    monkeypatch.setattr(service, "JOURS_ENTRE_DEUX_SAUVEGARDES", 3)
    with monkeypatch.context() as contexte:
        contexte.setattr(os, "fsync", _disque_plein)
        depart = _jouer(port, 3)
        _attendre_l_ecriture(serveur)
    erreur = _get(port, "/parties")[1]["automatique"]["erreur"]
    assert erreur == "La sauvegarde automatique n'a pas pu s'écrire : No space left on device"
    assert erreur in capsys.readouterr().err
    # Le nouvel essai attend un intervalle entier.
    assert _jouer(port, 2) == depart + 2 and serveur.parties.lister() == []
    _jouer(port, 1)
    _attendre_l_ecriture(serveur)
    assert _get(port, "/parties")[1]["automatique"] == {"active": True, "tous_les_jours": 3, "tick": depart + 3, "erreur": None}
    # Un monde qui ne se sauve pas : la prise échoue dans le fil du jour, qui continue.
    serveur.world.nouveau = 1
    try:
        assert _jouer(port, 4) == depart + 7
    finally:
        del serveur.world.nouveau
    assert "nouveau" in _get(port, "/parties")[1]["automatique"]["erreur"]


def test_la_fermeture_attend_l_ecriture_en_cours(tmp_path, monkeypatch, monte):
    monkeypatch.setattr(service, "JOURS_ENTRE_DEUX_SAUVEGARDES", 1)
    parties = Parties(tmp_path)
    parties.ecrire("depart", monte[2])
    serveur = service.ServeurMonde(("127.0.0.1", 0), 0, 0, parties=parties, sauver_seul=True)
    try:
        serveur.reprendre_la_partie("depart")
        parties.effacer("depart")
        ecrire = parties.ecrire
        monkeypatch.setattr(parties, "ecrire", lambda *a: (time.sleep(1), ecrire(*a)))
        serveur.jouer_un_tick()
        assert parties.lister() == []
    finally:
        serveur.server_close()
    assert [fiche["automatique"] for fiche in parties.lister()] == [True]


# --- 7. Le dossier du joueur --------------------------------------------------------

def test_le_dossier_du_joueur_suit_son_systeme(tmp_path, monkeypatch):
    maison = tmp_path / "chez-moi"
    monkeypatch.setenv("HOME", str(maison))
    monkeypatch.setenv("USERPROFILE", str(maison))
    for variable in ("FORGE_PARTIES", "LOCALAPPDATA", "XDG_DATA_HOME"):
        monkeypatch.delenv(variable, raising=False)
    attendus = {"win32": maison / "AppData" / "Local" / "Forge" / "parties",
                "darwin": maison / "Library" / "Application Support" / "Forge" / "parties",
                "linux": maison / ".local" / "share" / "forge" / "parties"}
    for systeme, attendu in attendus.items():
        monkeypatch.setattr(sys, "platform", systeme)
        assert P.dossier_du_joueur() == attendu, systeme
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "donnees"))
    for systeme, attendu in (("win32", tmp_path / "local" / "Forge" / "parties"),
                             ("linux", tmp_path / "donnees" / "forge" / "parties")):
        monkeypatch.setattr(sys, "platform", systeme)
        assert P.dossier_du_joueur() == attendu, systeme
    # Une valeur relative dépendrait du dossier courant.
    monkeypatch.setenv("XDG_DATA_HOME", "donnees")
    assert P.dossier_du_joueur() == attendus["linux"]
    monkeypatch.setenv("FORGE_PARTIES", str(tmp_path / "pose"))
    assert P.dossier_du_joueur() == tmp_path / "pose"
    assert list(tmp_path.iterdir()) == []


def test_le_dossier_par_defaut_n_est_pas_dans_le_depot(monkeypatch):
    monkeypatch.delenv("FORGE_PARTIES", raising=False)
    monkeypatch.chdir(JEU)
    dossier = P.dossier_du_joueur()
    assert dossier.is_absolute() and not dossier.resolve().is_relative_to(JEU.parent)


# --- 8. Le temps --------------------------------------------------------------------

@pytest.mark.chronometre
def test_sauver_et_reprendre_par_le_service_tiennent_en_quelques_secondes(servi):
    serveur, port = servi
    _jouer(port, 30)
    debut = time.perf_counter()
    fiche = _sauver(port, "chronomètre")
    sauvee = time.perf_counter()
    _reprendre(port, fiche["id"])
    reprise = time.perf_counter()
    prises = []
    for _ in range(5):
        with serveur.verrou_tick:
            avant = time.perf_counter()
            serveur._prendre_la_partie(None, "x", True)
            prises.append(time.perf_counter() - avant)
    print(f"sauver {sauvee - debut:.3f} s ; reprendre {reprise - sauvee:.3f} s ; prise sous le verrou "
          f"{min(prises) * 1000:.0f} à {max(prises) * 1000:.0f} ms ; {fiche['octets']} octets")
    assert sauvee - debut < 5 and reprise - sauvee < 5
    assert sorted(prises)[len(prises) // 2] < BUDGET_DE_LA_PRISE_S


# --- 9. Reprendre pendant que le temps passe ----------------------------------------

def test_une_reprise_attend_le_jour_en_cours_et_le_remplace(servi, monkeypatch):
    serveur, port = servi
    fiche = _sauver(port, "avant le jour")
    voulu = _lire(port, ("/monde", f"/pays?maison={SAVOIE}", f"/plan?cell={CHAMBERY}"))
    dans_le_jour, finir, vrai = threading.Event(), threading.Event(), service.tick

    def lent(*arguments):
        dans_le_jour.set()
        assert finir.wait(60)
        vrai(*arguments)

    monkeypatch.setattr(service, "tick", lent)
    ancien, reponses = serveur.world, []
    jour = threading.Thread(target=lambda: reponses.append(_post(port, "/tick?n=1")))
    reprise = threading.Thread(target=lambda: reponses.append(_reprendre(port, fiche["id"])))
    jour.start()
    try:
        assert dans_le_jour.wait(30)
        reprise.start()
        reprise.join(2)
        assert reprise.is_alive() and serveur.world is ancien, "la reprise n'a pas attendu la fin du jour"
    finally:
        finir.set()
    jour.join(30)
    reprise.join(30)
    assert not jour.is_alive() and not reprise.is_alive()
    assert serveur.world is not ancien and _get(port, "/horloge")[1]["tick"] == fiche["tick"]
    assert _ecarts(voulu, _lire(port, tuple(voulu))) == []


def test_une_reprise_pendant_que_l_horloge_court(servi):
    serveur, port = servi
    fiche = _sauver(port, "passé")
    loin = _jouer(port, 40)
    assert _post(port, "/vitesse?jours_par_seconde=1000")[0] == 200
    try:
        time.sleep(0.5)
        ancien = serveur.world
        horloge = _reprendre(port, fiche["id"], "&jours_par_seconde=1000")["horloge"]
        arrete = ancien.ticks_ecoules
        assert horloge["tick"] == fiche["tick"] < loin < arrete
        lus = []
        echeance = time.monotonic() + 30
        while len(set(lus)) < 4:
            assert time.monotonic() < echeance, lus
            lus.append(_get(port, "/horloge")[1]["tick"])
            time.sleep(0.05)
        assert lus == sorted(lus) and fiche["tick"] <= lus[0]
        assert ancien.ticks_ecoules == arrete
    finally:
        _post(port, "/vitesse?jours_par_seconde=0")
    assert _get(port, "/monde")[1]["tick"] == serveur.world.ticks_ecoules < arrete


def test_une_reprise_reveille_l_horloge_arretee(servi):
    serveur, port = servi
    fiche = _sauver(port, "réveil")
    try:
        _reprendre(port, fiche["id"], "&jours_par_seconde=50")
        echeance = time.monotonic() + 30
        while _get(port, "/horloge")[1]["tick"] == fiche["tick"]:
            assert time.monotonic() < echeance, "l'horloge dort encore"
            time.sleep(0.05)
    finally:
        _post(port, "/vitesse?jours_par_seconde=0")


class _Cycle:
    def __init__(self):
        self.moi = self


def test_apres_une_reprise_l_ancien_monde_se_rend_et_le_neuf_est_fige(servi):
    serveur, port = servi
    fiche = _sauver(port, "mémoire")
    # Un cycle tenu par le seul ancien monde : figé hors du ramasse-miettes, il ne se rendrait jamais.
    temoin = _Cycle()
    serveur.world.greniers["témoin"] = temoin
    perdu, ancien = weakref.ref(temoin), weakref.ref(serveur.world)
    del temoin
    service.regler_le_ramasse_miettes()
    try:
        _reprendre(port, fiche["id"])
        assert perdu() is None and ancien() is None
        assert gc.get_freeze_count() > 0 and not any(objet is serveur.world for objet in gc.get_objects())
    finally:
        gc.unfreeze()


def test_sans_rien_de_fige_une_reprise_ne_fige_rien(servi):
    serveur, port = servi
    fiche = _sauver(port, "libre")
    # L'interpréteur en tient déjà quelques centaines ; un objet figé qui meurt en sort.
    avant = gc.get_freeze_count()
    _reprendre(port, fiche["id"])
    assert gc.get_freeze_count() <= avant
