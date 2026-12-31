"""La partie sauvée (`sim/sauvegarde.py`) : le monde en octets et retour.

La preuve : un monde servi où tout arrive à la fois se sauve, se relit avec le socle d'une autre graine, et les deux
joués pareil restent les mêmes au bit près, dans tout leur état et dans ce qu'ils publient.
"""
import array
import copy
import dataclasses
import hashlib
import io
import json
import os
import pathlib
import pickle
import random
import subprocess
import sys
import time

import pytest

from sim import (cite as C, diplomatie, engine, guerre as G, montages as M, negoce, pages, paix, quartiers as Q, rencontres as R,
                 sauvegarde as S)
from sim import bataille as B
from sim import famille_vie
from sim import flux as F
from sim.intentions import recevoir_intention
from sim.model import EtatDeLieu, MARCHANDISE_NOURRITURE as NOURRITURE
from sim.raisons import index_des_maisons, tete_du_pays
from sim.service import ServeurMonde
from sim.world import World

SAVOIE, CHALLANT, CHAMBERY = "grande-12", "vassal-2", 10433
JOURS = 30
JOURS_AILLEURS = 3
# Les classes dont la partie sauvée doit porter au moins une instance, pour que la preuve ne soit pas creuse.
ATTENDUES = {"sim.bataille.Troupe", "sim.bataille.Bataille", "sim.champ.Champ", "sim.assaut.Assaut", "sim.cite.Chantier",
             "sim.quartiers.Incendie", "sim.guerre.Armee", "sim.guerre.Siege", "sim.paix.Proposition", "sim.peste.Foyer",
             "sim.intentions.FixerPart", "sim.flux.JourDeFlux", "sim.prelevement.GroupeArrivee", "sim.model.EtatDeLieu",
             "sim.vassalite.Vassalite", "sim.vassalite.Vassal"}
# Le seul attribut qu'une instance de l'état porte sans le déclarer.
HORS_DES_CHAMPS = {EtatDeLieu: {"ouvriers_du_jour"}}


# --- L'état entier ------------------------------------------------------------------

def _attributs(objet) -> dict:
    lus = dict(getattr(objet, "__dict__", {}))
    for classe in type(objet).__mro__:
        for nom in vars(classe).get("__slots__", ()):
            if nom not in ("__dict__", "__weakref__") and hasattr(objet, nom):
                lus[nom] = getattr(objet, nom)
    return lus


def _difference(a, b, partage=False) -> str | None:
    """Le chemin de la première différence entre deux états, ou None. Descend dans tout, sans boucler. `partage` :
    deux objets qu'on modifie sont aussi les mêmes, ou différents, des deux côtés."""
    vus, images, sources = set(), {}, {}
    pile = [(a, b, "état")]
    while pile:
        a, b, ou = pile.pop()
        if type(a) is not type(b):
            return f"{ou} : {type(a).__name__} / {type(b).__name__}"
        if a is None or isinstance(a, (bool, int, str, bytes)):
            if a != b:
                return f"{ou} : {a!r} / {b!r}"
            continue
        if isinstance(a, float):
            if repr(a) != repr(b):
                return f"{ou} : {a!r} / {b!r}"
            continue
        if partage and not isinstance(a, (tuple, frozenset)):
            if images.setdefault(id(a), id(b)) != id(b) or sources.setdefault(id(b), id(a)) != id(a):
                return f"{ou} : les objets partagés ne sont plus les mêmes"
        if (id(a), id(b)) in vus:
            continue
        vus.add((id(a), id(b)))
        if isinstance(a, dict):
            if len(a) != len(b):
                return f"{ou} : {len(a)} / {len(b)} clés"
            # L'ordre d'un dictionnaire décide d'un parcours : il se compare aussi.
            for rang, ((cle_a, val_a), (cle_b, val_b)) in enumerate(zip(a.items(), b.items())):
                pile.append((cle_a, cle_b, f"{ou}, clé {rang}"))
                pile.append((val_a, val_b, f"{ou}[{cle_a!r}]"))
        elif isinstance(a, (list, tuple)):
            if len(a) != len(b):
                return f"{ou} : {len(a)} / {len(b)} éléments"
            pile.extend((x, y, f"{ou}[{rang}]") for rang, (x, y) in enumerate(zip(a, b)))
        elif isinstance(a, (set, frozenset)):
            assert all(isinstance(x, (int, str, tuple)) for x in a), ou
            if a != b:
                return f"{ou} : ensembles différents"
        elif isinstance(a, (array.array, bytearray)):
            if bytes(a) != bytes(b) or getattr(a, "typecode", None) != getattr(b, "typecode", None):
                return f"{ou} : tableaux différents"
        elif isinstance(a, random.Random):
            if a.getstate() != b.getstate():
                return f"{ou} : générateurs différents"
        else:
            lus_a, lus_b = _attributs(a), _attributs(b)
            assert lus_a or type(a).__module__.startswith("sim."), f"{ou} : {type(a)} ne se compare pas"
            if set(lus_a) != set(lus_b):
                return f"{ou} : attributs {sorted(set(lus_a) ^ set(lus_b))}"
            pile.extend((lus_a[nom], lus_b[nom], f"{ou}.{nom}") for nom in lus_a)
    return None


def _instances(racine):
    """Chaque instance du moteur que l'état atteint."""
    vus, pile = set(), [racine]
    while pile:
        objet = pile.pop()
        if objet is None or isinstance(objet, (bool, int, float, str, bytes, array.array, random.Random)) or id(objet) in vus:
            continue
        vus.add(id(objet))
        if isinstance(objet, dict):
            pile.extend(objet.keys())
            pile.extend(objet.values())
        elif isinstance(objet, (list, tuple, set, frozenset)):
            pile.extend(objet)
        if type(objet).__module__.startswith("sim."):
            yield objet
            pile.extend(_attributs(objet).values())


def _etat(monde, rng, releve) -> dict:
    """L'état entier. Les caches se posent à la demande : l'ordre des attributs du monde ne décide de rien."""
    return {"monde": dict(sorted(vars(monde).items())), "rng": rng, "releve": releve}


def _sauve(monde, rng, releve) -> dict:
    """Ce qui se sauve seul : le partage des objets ne se juge que là."""
    return {"monde": {nom: valeur for nom, valeur in vars(monde).items() if nom not in S.DERIVES},
            "rng": rng, "releve": releve}


# --- Le monde servi -----------------------------------------------------------------

def _serveur():
    return ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True)


def _geste(serveur, **intention):
    avant = serveur.world.batailles
    recevoir_intention(serveur.world, intention)
    serveur.publier_la_bataille(avant)


def _jour(serveur):
    avant = serveur.world.ticks_ecoules
    etat = serveur.jouer_un_tick()
    assert serveur.world.ticks_ecoules == avant + 1, etat.bataille


def _finir_les_batailles(serveur):
    while retiennent := R.batailles_qui_retiennent(serveur.world):
        ouvert = retiennent[0]
        if ouvert.etat == R.RENCONTRE:
            _geste(serveur, type="livrer_bataille", maison=SAVOIE, bataille=ouvert.identifiant)
        statut, corps = serveur.avancer_la_bataille(ouvert.identifiant, 200)
        assert statut == 200, corps


def _poser(serveur, monde, rng, releve):
    serveur.world, serveur.rng, serveur.releve = monde, rng, releve
    serveur.etat_publie = serveur._construire_etat(0, -1)
    return serveur


def _suite(serveur, jours):
    """La même suite des deux côtés : la bataille jusqu'au bout, puis des jours."""
    _finir_les_batailles(serveur)
    for _ in range(jours):
        _jour(serveur)
        _finir_les_batailles(serveur)


def _publie(serveur) -> dict:
    etat = serveur.etat_publie
    return {
        "monde": etat.monde, "ia": etat.ia and etat.ia.octets(), "modificateurs": etat.modificateurs.octets(), "guerres": etat.guerres.octets(),
        "terres": etat.terres.octets(), "lieux": etat.lieux_du_monde.octets(), "paysage": etat.paysage.octets(),
        "lieu": etat.lieux[CHAMBERY], "bourg": etat.lieux_avec_bourg[CHAMBERY],
        "plan": serveur.octets_plan(etat, CHAMBERY), "occupation": serveur.octets_occupation(etat, CHAMBERY),
        "maisons": serveur.octets_de_maison(etat), "maison": serveur.octets_de_maison(etat, SAVOIE),
        "pays": serveur.octets_du_pays(SAVOIE), "cite": serveur.octets_de_la_cite(CHAMBERY),
        "livre": serveur.octets_du_livre(CHAMBERY), "bataille": serveur.octets_de_la_bataille(0),
    }


def _empreinte(monde) -> str:
    return hashlib.sha256(json.dumps(monde.to_dict(), sort_keys=True).encode()).hexdigest()


def _tout_a_la_fois(serveur):
    """Monte la partie où tout arrive à la fois, chaque présence vérifiée à la fin."""
    monde = serveur.world
    _geste(serveur, type="choisir_depart", maison=SAVOIE)
    _geste(serveur, type="regler_les_devoirs", maison=SAVOIE, niveau="presses")
    _geste(serveur, type="regler_un_vassal", maison=SAVOIE, vassal=CHALLANT, niveau="menages")
    _jour(serveur)
    _geste(serveur, type="commander_ses_batailles", maison=SAVOIE, valeur=True)
    monde.greniers[SAVOIE][NOURRITURE] = 1e7
    # La première vague de peste attendrait des années : elle naît demain.
    monde.peste.prochaine = monde.ticks_ecoules
    lot = C.lots_nus(C.lire_cite(monde, CHAMBERY))[0]
    _geste(serveur, type="batir_sur_un_lot", maison=SAVOIE, cell=CHAMBERY, lot=lot, usage="logis")
    _jour(serveur)
    Q.incendier(monde, CHAMBERY, tuple(sorted(C.lire_cite(monde, CHAMBERY).maisons))[:2])
    siege = M.monter_un_siege(monde, 2000, 8, M.ASSAILLANT)
    lieux, _donnes = M._hommes_a_lever(monde, SAVOIE, 300)
    en_marche = G.lever(monde, SAVOIE, lieux, 18000.0)
    G.marcher(monde, en_marche.identifiant, siege["cell_id"], 0)
    _jour(serveur)
    _jour(serveur)
    montee = M.monter_une_bataille(monde, 1200, 1100)
    _jour(serveur)
    (ouvert,) = R.batailles_qui_retiennent(monde)
    _geste(serveur, type="livrer_bataille", maison=SAVOIE, bataille=ouvert.identifiant)
    camp = next(n for n, c in enumerate(ouvert.camps) if c.maison == SAVOIE)
    troupe = R.engagement(monde, ouvert.identifiant).bataille.camp_de(camp)[0]
    _geste(serveur, type="ordonner_aux_troupes", maison=SAVOIE, bataille=ouvert.identifiant,
           ordres=[{"troupe": troupe.identifiant, "ordre": "avancer", "x_m": 0, "y_m": 0}])
    for _ in range(5):
        assert serveur.avancer_la_bataille(ouvert.identifiant, 20)[0] == 200
    ennemie = tete_du_pays(index_des_maisons(monde), montee["ennemie"])
    rien = paix.Part((), 0, False)
    assert paix.deposer(monde, ennemie, SAVOIE, paix.Termes(rien, rien, 5)) is not None
    _geste(serveur, type="fixer_part", maison=SAVOIE, part=0.2)

    assert serveur.releve, "l'IA n'a rien joué"
    assert C.lire_cite(monde, CHAMBERY).cite.chantiers, "aucun chantier ouvert"
    assert siege["cell_id"] in monde.sieges
    assert any(a.destination is not None for a in monde.armees), "aucune armée en marche"
    assert any(p.a == SAVOIE and p.etat == paix.EN_ATTENTE for p in monde.propositions)
    assert monde.quartiers[CHAMBERY].incendies
    bataille = R.engagement(monde, ouvert.identifiant)
    assert bataille.etat == R.EN_COURS and bataille.bataille.pas == 100
    assert sum(t.morts for t in bataille.bataille.troupes) > 0 and bataille.bataille.lus > 0
    assert [type(i).__name__ for i in monde.intentions_en_attente] == ["FixerPart"]
    assert monde.peste.foyers and monde.flux.jours and monde.convois
    assert monde.vassalite.niveaux == {SAVOIE: "presses"} and monde.vassalite.vassaux[CHALLANT].devoirs == "menages"


@dataclasses.dataclass
class Grande:
    serveur: ServeurMonde
    octets: bytes
    capture: S.Capture
    temoin: tuple


@pytest.fixture(scope="module")
def grande():
    """La partie sauvée, le serveur qui l'a montée, et une copie de son état prise à la sauvegarde, jamais picklée."""
    serveur = _serveur()
    try:
        _tout_a_la_fois(serveur)
        capture = S.capturer(serveur.world, {"rng": serveur.rng, "releve": serveur.releve})
        octets = S.emballer(capture, {"nom": "Savoie", "date": serveur.world.date_simulation})
        temoin = copy.deepcopy((serveur.world, serveur.rng, serveur.releve))
        yield Grande(serveur, octets, capture, temoin)
    finally:
        serveur.server_close()


@pytest.fixture(scope="module")
def autre_socle():
    return World.charger(rng_seed=5)


@pytest.fixture(scope="module")
def jouee(grande):
    """La partie d'origine, jamais passée par un fichier, jouée quelques jours."""
    serveur = _serveur()
    try:
        _poser(serveur, *copy.deepcopy(grande.temoin))
        _suite(serveur, JOURS_AILLEURS)
        yield serveur.world
    finally:
        serveur.server_close()


# --- La reprise ---------------------------------------------------------------------

def test_la_partie_reprise_vit_au_bit_pres_comme_celle_qui_a_continue(grande, autre_socle):
    original = grande.serveur
    monde, service = S.relire(grande.octets, autre_socle)
    assert ATTENDUES - {"sim.assaut.Assaut"} <= set(grande.capture.classes)
    assert type(monde) is World and monde is not original.world and monde.cells is not original.world.cells
    assert _difference(_sauve(original.world, original.rng, original.releve),
                       _sauve(monde, service["rng"], service["releve"]), partage=True) is None
    repris = _serveur()
    try:
        _poser(repris, monde, service["rng"], service["releve"])
        # Les derniers gestes du montage n'ont pas été publiés : l'original republie au même tick.
        _poser(original, original.world, original.rng, original.releve)
        voulus, publies = _publie(original), _publie(repris)
        assert [route for route in voulus if publies[route] != voulus[route]] == []
        depart, releve = original.world.ticks_ecoules, len(original.releve)
        _suite(original, JOURS)
        _suite(repris, JOURS)
        assert original.world.ticks_ecoules == depart + JOURS and len(original.releve) > releve
        assert original.world.batailles[0].etat == R.FINIE and not original.world.intentions_en_attente
        assert json.dumps(repris.world.to_dict()).encode() == json.dumps(original.world.to_dict()).encode()
        assert _difference(_etat(original.world, original.rng, original.releve),
                           _etat(repris.world, repris.rng, repris.releve)) is None
        publies, voulus = _publie(repris), _publie(original)
        assert [route for route in voulus if publies[route] != voulus[route]] == []
    finally:
        repris.server_close()


def test_un_assaut_ouvert_reprend_au_meme_point(autre_socle):
    """L'assaut porte sa place, ses passages et ses arbres de chemins : ils se reprennent tels quels."""
    monde = World.charger(0)
    monde.ticks_ecoules = 1
    monde.maison_du_joueur, monde.commande_ses_batailles = SAVOIE, True
    M.monter_un_siege(monde, 2500, 8, defenseurs=2500)
    G.avancer(monde)
    (ouvert,) = R.batailles_qui_retiennent(monde)
    R.livrer(monde, ouvert)
    R.avancer(monde, ouvert.identifiant, 150)
    assert R.engagement(monde, ouvert.identifiant).bataille.assaut is not None
    capture = S.capturer(monde, {})
    assert {"sim.assaut.Assaut", "sim.place.Place", "sim.place.Voie"} <= set(capture.classes)
    repris, _service = S.relire(S.emballer(capture, {}), autre_socle)
    assert _difference(_sauve(monde, None, None), _sauve(repris, None, None), partage=True) is None
    for _ in range(4):
        assert R.avancer(monde, ouvert.identifiant, 100) == R.avancer(repris, ouvert.identifiant, 100)
        if not R.batailles_qui_retiennent(monde):
            break
    assert _difference(_sauve(monde, None, None), _sauve(repris, None, None)) is None


def jouer_ailleurs(chemin):
    """Dans un processus neuf : relit la partie du fichier, la joue et dit l'empreinte de son monde."""
    serveur = _serveur()
    try:
        monde, service = S.relire(pathlib.Path(chemin).read_bytes())
        _poser(serveur, monde, service["rng"], service["releve"])
        _suite(serveur, JOURS_AILLEURS)
        print(_empreinte(serveur.world))
    finally:
        serveur.server_close()


def test_un_autre_processus_reprend_la_meme_partie(grande, jouee, tmp_path):
    chemin = tmp_path / "partie"
    chemin.write_bytes(grande.octets)
    graine = "4321" if os.environ.get("PYTHONHASHSEED") != "4321" else "1234"
    fait = subprocess.run(
        [sys.executable, "-c", "import sys; from sim.tests.test_sauvegarde import jouer_ailleurs; "
                               "jouer_ailleurs(sys.argv[1])", str(chemin)],
        cwd=pathlib.Path(__file__).parents[2], env=os.environ | {"PYTHONHASHSEED": graine},
        capture_output=True, text=True, timeout=600)
    assert fait.returncode == 0, fait.stderr
    assert fait.stdout.split() == [_empreinte(jouee)]


# --- Ce qui ne se sauve pas ---------------------------------------------------------

def test_ce_qui_ne_se_sauve_pas_se_recalcule(jouee, autre_socle):
    neuf = copy.copy(autre_socle)
    caches = {nom for nom, raison in S.DERIVES.items() if nom not in vars(World({}, []))}
    # Les promesses jugées, les prévisions du négoce, les facteurs des poses, les devoirs des vassaux et qui tient chaque lieu sont
    # l'état de la partie, sans pareil dans un monde neuf : la partie relue les refait.
    jugees = {"_promesses_jugees", "_previsions_du_negoce", "_facteurs_des_poses", "_devoirs_lus", "_maitres_lus", "_terres_lues"}
    assert caches == {"_topologie_de_la_carte", "_index_aretes_par_cellule", "_jours_de_marche", "_registre_lu", "_reseau_des_marchands",
                      "_maisons_par_jour"} | jugees
    diplomatie.Lecture(jouee).menaces("grande-12")
    pages.document_de_la_page(jouee, "grande-12", "commerce")
    assert caches <= set(vars(jouee)) and jouee._jours_de_marche
    for nom in S.DERIVES.keys() - caches:
        assert getattr(jouee, nom), nom
        assert _difference(getattr(jouee, nom), getattr(neuf, nom)) is None, nom
    engine._topologie(neuf)
    engine._aretes_maritimes_gardees(neuf)
    engine._aretes_par_cellule(neuf)
    diplomatie.Lecture(neuf).tete("grande-12")
    negoce.reseau_des_routes(neuf, negoce.charger_regles())
    famille_vie.fiches_du_jour(neuf)
    for depart in jouee._jours_de_marche:
        diplomatie._jours_depuis(neuf, depart)
    for nom in sorted(caches - jugees):
        assert _difference(getattr(jouee, nom), getattr(neuf, nom)) is None, nom
    # La contre-épreuve : ce qui suit la graine ne passe pas la même comparaison.
    assert _difference(jouee.populations_bourg_amorcage, neuf.populations_bourg_amorcage) is not None


# --- L'oubli se voit ----------------------------------------------------------------

def _petit(service=None) -> tuple:
    """Une partie d'un monde vide, vite écrite et vite relue : `(octets, capture, socle)`."""
    monde = World({}, [])
    capture = S.capturer(monde, {"rng": random.Random(3), "releve": []} if service is None else service)
    return S.emballer(capture, {"nom": "petite"}), capture, World({}, [])


def test_un_attribut_non_declare_ne_se_sauve_pas():
    monde = World({}, [])
    monde.nouveau = 1
    with pytest.raises(S.NonSauvable, match="nouveau"):
        S.capturer(monde, {})
    del monde.nouveau
    del monde.greniers
    with pytest.raises(S.NonSauvable, match="greniers"):
        S.capturer(monde, {})


@pytest.mark.parametrize("objet, nom", (
    (lambda: print, "builtins.print"),
    (lambda: lambda: None, "<lambda>"),
    (lambda: S.PartieIllisible("x"), "PartieIllisible"),
    (lambda: ServeurMonde, "sim.service.ServeurMonde"),
    (lambda: pathlib.PurePosixPath("x"), "PurePosixPath"),
    (lambda: io.BytesIO().write, "BytesIO.write"),
))
def test_ce_que_la_relecture_refuserait_ne_s_ecrit_pas(objet, nom):
    with pytest.raises(S.NonSauvable, match=nom):
        S.capturer(World({}, []), {"releve": [objet()]})


def test_un_attribut_ajoute_au_monde_se_sauve_de_lui_meme(monkeypatch):
    vrai = World.__init__

    def avec_un_ajout(monde, *args, **options):
        vrai(monde, *args, **options)
        monde.ajout = []

    monkeypatch.setattr(World, "__init__", avec_un_ajout)
    monde = World({}, [])
    monde.ajout = [1, 2]
    repris, _service = S.relire(S.emballer(S.capturer(monde, {}), {}), World({}, []))
    assert repris.ajout == [1, 2] and _difference(vars(monde), vars(repris)) is None
    # Le même, pris à tort pour un dérivé : l'état entier ne se retrouve pas.
    monkeypatch.setitem(S.DERIVES, "ajout", "une erreur")
    repris, _service = S.relire(S.emballer(S.capturer(monde, {}), {}), World({}, []))
    assert "ajout" in _difference(vars(monde), vars(repris))


def test_un_attribut_qui_nait_apres_la_sauvegarde_la_refuse(monkeypatch):
    octets, _capture, socle = _petit()
    vrai = World.__init__

    def avec_un_ajout(monde, *args, **options):
        vrai(monde, *args, **options)
        monde.ajout = []

    monkeypatch.setattr(World, "__init__", avec_un_ajout)
    with pytest.raises(S.PartieIllisible, match="autre version"):
        S.relire(octets, socle)


def test_un_champ_ajoute_a_une_classe_de_l_etat_refuse_la_partie(monkeypatch, grande, autre_socle):
    octets, _capture, socle = _petit()
    S.relire(octets, socle)
    neuve = dataclasses.make_dataclass("Flux", [("jours", dict), ("en_route", object), ("neuf", int, 0)], module="sim.flux")
    with monkeypatch.context() as contexte:
        contexte.setattr(F, "Flux", neuve)
        with pytest.raises(S.PartieIllisible, match="autre version"):
            S.relire(octets, socle)
    monkeypatch.setattr(B.Troupe, "__slots__", (*B.Troupe.__slots__, "neuf"))
    with pytest.raises(S.PartieIllisible, match="autre version"):
        S.relire(grande.octets, autre_socle)


def test_les_instances_de_l_etat_ne_portent_que_leurs_champs(grande, jouee):
    vues = set()
    for monde in (grande.temoin[0], jouee):
        for objet in _instances(vars(monde)):
            vues.add(f"{type(objet).__module__}.{type(objet).__name__}")
            if dataclasses.is_dataclass(objet) and hasattr(objet, "__dict__"):
                declares = {champ.name for champ in dataclasses.fields(objet)} | HORS_DES_CHAMPS.get(type(objet), set())
                assert set(vars(objet)) <= declares, (type(objet), set(vars(objet)) - declares)
            elif not isinstance(objet, tuple):
                assert not hasattr(objet, "__dict__"), type(objet)
    assert ATTENDUES - {"sim.assaut.Assaut"} <= vues


# --- Les refus ----------------------------------------------------------------------

def _refus(octets, socle) -> str:
    with pytest.raises(S.PartieIllisible) as refus:
        S.relire(octets, socle)
    return str(refus.value)


def test_une_partie_coupee_ou_changee_est_abimee():
    octets, _capture, socle = _petit()
    premiere = octets.index(b"\n") + 1
    seconde = octets.index(b"\n", premiere) + 1
    S.relire(octets, socle)
    coupes = (0, 3, len(b"FORGE-PARTIE"), len(b"FORGE-PARTIE 1 ab"), premiere - 1, premiere, premiere + 20, seconde - 1,
              seconde, seconde + 1, (seconde + len(octets)) // 2, len(octets) - 1)
    for coupe in coupes:
        assert "abîmé ou incomplet" in _refus(octets[:coupe], socle), coupe
    assert "abîmé ou incomplet" in _refus(octets + b"x", socle)
    for rang in (premiere - 2, premiere + 10, seconde - 3, seconde, seconde + 5, len(octets) - 1):
        change = octets[:rang] + bytes((octets[rang] ^ 1,)) + octets[rang + 1:]
        assert "abîmé ou incomplet" in _refus(change, socle), rang


def test_la_version_la_carte_et_le_reste_ont_chacun_leur_phrase(monkeypatch, tmp_path):
    octets, _capture, socle = _petit()
    for texte in (b"bonjour\n", b"une liste de courses, sans fin de ligne", b"\x00" * 1000, b"{}\n{}\n"):
        assert _refus(texte, socle) == "Ce fichier n'est pas une partie de Forge."
    # Le reste d'un format à venir n'est pas connu : la version se juge d'abord.
    for futur in (b"FORGE-PARTIE 2" + octets[len(b"FORGE-PARTIE 1"):], b"FORGE-PARTIE 2\nautre chose"):
        assert _refus(futur, socle) == (
            "Cette partie a été écrite par une autre version du jeu (format 2, ce jeu lit le format 1).")
    carte = tmp_path / "carte.json"
    carte.write_bytes(b"{}")
    monkeypatch.setattr("sim.world.CARTE_PATH", carte)
    assert _refus(octets, socle) == "Cette partie a été écrite sur une autre carte que celle de ce jeu."


def test_l_en_tete_se_lit_sans_le_corps():
    octets, capture, _socle = _petit()
    flux = io.BytesIO(octets)
    entete = S.lire_entete(flux, len(octets))
    assert entete["fiche"] == {"nom": "petite"} and entete["attributs"] == list(capture.attributs)
    assert flux.tell() == len(octets) - entete["corps"]["octets"]
    for taille in (len(octets) - 1, len(octets) + 1):
        with pytest.raises(S.PartieIllisible, match="abîmé"):
            S.lire_entete(io.BytesIO(octets), taille)


def _hostile(pickle_brut, classes=None) -> bytes:
    """Un pickle écrit à la main, emballé comme une vraie partie."""
    _octets, capture, _socle = _petit()
    return S.emballer(S.Capture(pickle_brut, capture.attributs, capture.classes if classes is None else classes), {})


def test_un_pickle_hostile_est_refuse_sans_rien_executer(tmp_path):
    temoin = tmp_path / "execute"
    commande = f"cos\nsystem\n(S'touch {temoin}'\ntR.".encode()
    socle = World({}, [])
    for brut in (commande, pickle.dumps(ServeurMonde), pickle.dumps(subprocess.run), pickle.dumps(print),
                 b"cbuiltins\neval\n(S'1'\ntR.", b"csim.sauvegarde\nrelire\n."):
        assert "abîmé" in _refus(_hostile(brut), socle), brut
    # Un pickle sans rien de défendu, mais qui ne rend pas un état.
    _octets, capture, _socle = _petit()
    for faux in ((list(capture.attributs), {}), (dict.fromkeys(capture.attributs), []), ({}, {}), 3):
        assert "abîmé" in _refus(_hostile(pickle.dumps(faux)), socle), faux
    assert not temoin.exists()
    # L'en-tête ne fait pas entrer une classe qui n'est pas de l'état, ni n'importe un module hors du moteur.
    for nom in ("sim.service.ServeurMonde", "sim.__main__.main", "os.system", "sim.tests.test_monde.requete_service"):
        assert "autre version" in _refus(_hostile(commande, {nom: []}), socle), nom
    assert not temoin.exists()


def test_un_pickle_hostile_n_ecrit_pas_sur_une_classe_permise():
    """L'opération BUILD, visant une classe, lui poserait des attributs qui resteraient au processus."""
    # GLOBAL sim.flux Flux ; état (None, {"neuf": 1}) ; BUILD.
    brut = b"\x80\x02csim.flux\nFlux\nN}X\x04\x00\x00\x00neufK\x01s\x86b."
    avant = dict(vars(F.Flux))
    assert "abîmé" in _refus(_hostile(brut), World({}, []))
    assert dict(vars(F.Flux)) == avant


# --- Le temps, et le monde qu'on capture --------------------------------------------

@pytest.mark.chronometre
def test_sauver_et_reprendre_tiennent_en_quelques_secondes(grande):
    monde, rng, releve = grande.temoin
    debut = time.perf_counter()
    capture = S.capturer(monde, {"rng": rng, "releve": releve})
    prise = time.perf_counter()
    octets = S.emballer(capture, {})
    emballee = time.perf_counter()
    S.relire(octets)
    relue = time.perf_counter()
    print(f"capturer {prise - debut:.3f} s ; emballer {emballee - prise:.3f} s ; relire, socle compris, "
          f"{relue - emballee:.3f} s ; {len(capture.octets)} octets bruts, {len(octets)} emballés")
    assert emballee - debut < 5 and relue - emballee < 5


def test_capturer_ne_change_pas_le_monde(grande):
    monde, rng, releve = copy.deepcopy(grande.temoin)
    avant, generateur = json.dumps(monde.to_dict()), rng.getstate()
    S.capturer(monde, {"rng": rng, "releve": releve})
    assert json.dumps(monde.to_dict()) == avant and rng.getstate() == generateur
