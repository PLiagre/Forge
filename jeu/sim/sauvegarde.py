"""La partie sauvée : le monde en octets, et retour. Aucun fichier, aucun service.

Ce qui se sauve : tout attribut du monde, par défaut, et ce que le service tient à côté de lui (`service` : le
générateur, le relevé), dans le même pickle, pour que les objets partagés le restent. Une bataille ouverte se
sauve telle quelle, son générateur compris.

Ce qui ne se sauve pas est dans `DERIVES`, chacun avec sa raison : ce qui se lit de la carte et des tables,
indépendant de la graine et jamais écrit par le jeu, revient d'un monde chargé de la même carte (`socle`) ; les
caches posés à la demande se refont.

Un fichier de partie peut venir d'un autre joueur : la relecture ne laisse nommer au pickle que les classes de
l'état que dit l'en-tête, et `random.Random` et les tableaux de `array`.

Le format : `FORGE-PARTIE <version> <sha256 de l'en-tête>`, puis l'en-tête (un JSON d'une ligne : la carte, les
attributs, les champs de chaque classe, la taille et le sha256 du corps, la fiche de l'appelant), puis le pickle
compressé par zlib.

Des attributs ou des champs de classe qui changent sont refusés d'eux-mêmes. `VERSION` se monte quand le sens
d'une donnée change sans que ses champs changent : le contenu d'un dictionnaire, une unité, une valeur admise.
"""
import array
import copyreg
import dataclasses
import functools
import hashlib
import importlib
import io
import json
import pathlib
import pickle
import random
import sys
import types
import zlib
from typing import NamedTuple

from sim import world as _world

VERSION = 1

# Les attributs du monde qui ne se sauvent pas, et pourquoi.
_DE_LA_CARTE = "lu de la carte et des tables, sans la graine, et jamais écrit par le jeu : repris d'un monde chargé"
_CACHE = "cache que le moteur ou une page pose à la demande sur la liste d'adjacence, le registre, les maîtres, les poses ou le mois : il se refait"
DERIVES = {
    "adjacency": _DE_LA_CARTE,
    "carte": _DE_LA_CARTE,
    "carte_meta": _DE_LA_CARTE,
    "attribution_villes": _DE_LA_CARTE,
    "parts_cultivees": _DE_LA_CARTE,
    "populations_soutenables": _DE_LA_CARTE,
    "aires_des_terres": _DE_LA_CARTE,
    "terroirs": _DE_LA_CARTE,
    "_topologie_de_la_carte": _CACHE,
    "_index_aretes_par_cellule": _CACHE,
    "_jours_de_marche": _CACHE,
    "_registre_lu": _CACHE,
    "_maitres_lus": _CACHE,
    "_terres_lues": _CACHE,
    "_promesses_jugees": _CACHE,
    "_reseau_des_marchands": _CACHE,
    "_previsions_du_negoce": _CACHE,
    "_facteurs_des_poses": _CACHE,
    "_maisons_par_jour": _CACHE,
    "_devoirs_lus": _CACHE,
}

_MARQUE = b"FORGE-PARTIE"
_PROTOCOLE = 5
_NIVEAU_DE_COMPRESSION = 1
# Une première ligne, puis un en-tête, plus longs que cela ne sont pas les nôtres : ils ne se lisent pas entiers.
_LIGNE_1_AU_PLUS = 256
_ENTETE_AU_PLUS = 1 << 22
_PARTIES_DE_LA_LIGNE_1 = 3
_PARTIES_D_UN_MODULE = 2
_PAQUET = "sim"
_PAQUET_DES_EPREUVES = "tests"
_CHAMPS_DE_L_ENTETE = {"carte": str, "attributs": list, "classes": dict, "corps": dict, "fiche": dict}
# Ce que le pickle peut nommer hors du moteur.
_HORS_DU_MOTEUR = {
    ("random", "Random"): random.Random,
    ("array", "array"): array.array,
    ("array", "_array_reconstructor"): array._array_reconstructor,
}

_PAS_UNE_PARTIE = "Ce fichier n'est pas une partie de Forge."
_AUTRE_VERSION = "Cette partie a été écrite par une autre version du jeu"
_AUTRE_CARTE = "Cette partie a été écrite sur une autre carte que celle de ce jeu."
_ABIMEE = "Ce fichier de partie est abîmé ou incomplet."


class PartieIllisible(ValueError):
    """Des octets qui ne se reprennent pas ; le texte, montrable au joueur, dit pourquoi. `fiche` : celle de la partie
    quand son en-tête se lit, pour la nommer au joueur."""

    fiche = None


class NonSauvable(TypeError):
    """Un monde qui porte ce que la relecture refuserait."""


class Capture(NamedTuple):
    """L'état pris sous le verrou du tick : le pickle brut, les attributs sauvés et les champs de chaque classe."""

    octets: bytes
    attributs: tuple
    classes: dict


# --- Ce qui fait l'état -------------------------------------------------------------

def _attributs_du_monde(monde) -> list:
    return [nom for nom in vars(monde) if nom not in DERIVES]


def _attributs_d_un_monde_neuf() -> set:
    return set(_attributs_du_monde(_world.World({}, [])))


def _est_un_module_du_moteur(module) -> bool:
    """Un module `sim.<nom>`, hors des épreuves et de la ligne de commande."""
    parties = module.split(".")
    return (len(parties) == _PARTIES_D_UN_MODULE and parties[0] == _PAQUET and parties[-1].isidentifier()
            and parties[-1] != _PAQUET_DES_EPREUVES and not parties[-1].startswith("__"))


def _champs_de(classe) -> list | None:
    """Les champs déclarés par la classe elle-même, dans l'ordre ; None quand elle n'est ni une dataclass, ni un
    NamedTuple, ni une classe à `__slots__` : ses attributs ne se compareraient pas."""
    propres = vars(classe)
    if "__dataclass_fields__" in propres:
        return [champ.name for champ in dataclasses.fields(classe)]
    if issubclass(classe, tuple):
        return list(classe._fields) if "_fields" in propres else None
    if "__slots__" not in propres:
        return None
    champs = []
    for ancetre in reversed(classe.__mro__):
        slots = vars(ancetre).get("__slots__", ())
        champs.extend((slots,) if isinstance(slots, str) else slots)
    return champs


@functools.lru_cache(maxsize=None)
def _empreinte_d_un_fichier(chemin) -> str:
    return hashlib.sha256(pathlib.Path(chemin).read_bytes()).hexdigest()


def _empreinte_de_la_carte() -> str:
    return _empreinte_d_un_fichier(_world.CARTE_PATH)


# --- Écrire -------------------------------------------------------------------------

class _Ecrivain(pickle.Pickler):
    """Note chaque classe que le pickle nomme, et refuse celles que la relecture refuserait."""

    def __init__(self, sortie):
        super().__init__(sortie, protocol=_PROTOCOLE)
        self.classes = {}

    def reducer_override(self, objet):
        if isinstance(objet, (type, types.FunctionType, types.BuiltinFunctionType)):
            self._noter(objet)
        return NotImplemented

    def _noter(self, objet):
        module, nom = getattr(objet, "__module__", None), getattr(objet, "__qualname__", None)
        if _HORS_DU_MOTEUR.get((module, nom)) is objet:
            return
        champs = None
        if (isinstance(objet, type) and isinstance(module, str) and _est_un_module_du_moteur(module)
                and getattr(sys.modules.get(module), nom, None) is objet):
            champs = _champs_de(objet)
        if champs is None:
            qui = nom if module is None else f"{module}.{nom}"
            raise NonSauvable(f"{qui} ne se sauve pas : seuls se sauvent les dataclasses, les NamedTuple et les "
                              "classes à __slots__ d'un module du moteur")
        self.classes[f"{module}.{nom}"] = champs


def capturer(monde, service) -> Capture:
    """Prend l'état du monde et `service` en un seul pickle. À appeler sous le verrou du tick."""
    attributs = _attributs_du_monde(monde)
    neufs = _attributs_d_un_monde_neuf()
    if set(attributs) != neufs:
        en_trop, manquants = sorted(set(attributs) - neufs), sorted(neufs - set(attributs))
        raise NonSauvable(f"attributs du monde que World.__init__ ne déclare pas : {en_trop} ; "
                          f"attributs déclarés qu'il n'a plus : {manquants}")
    sortie = io.BytesIO()
    ecrivain = _Ecrivain(sortie)
    try:
        ecrivain.dump(({nom: getattr(monde, nom) for nom in attributs}, service))
    except NonSauvable:
        raise
    except Exception as erreur:
        raise NonSauvable(f"l'état du monde ne se sauve pas : {erreur}") from erreur
    return Capture(sortie.getvalue(), tuple(sorted(attributs)), ecrivain.classes)


def emballer(capture, fiche) -> bytes:
    """Les octets d'une partie. `fiche` : un dictionnaire JSON de l'appelant, porté sans être lu."""
    if not isinstance(fiche, dict):
        raise TypeError("la fiche d'une partie est un dictionnaire")
    corps = zlib.compress(capture.octets, _NIVEAU_DE_COMPRESSION)
    entete = {"carte": _empreinte_de_la_carte(), "attributs": list(capture.attributs), "classes": capture.classes,
              "corps": {"octets": len(corps), "sha256": hashlib.sha256(corps).hexdigest()}, "fiche": fiche}
    ligne = json.dumps(entete, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(ligne) >= _ENTETE_AU_PLUS:
        raise ValueError("en-tête trop long : la fiche d'une partie reste courte")
    premiere = b" ".join((_MARQUE, str(VERSION).encode(), hashlib.sha256(ligne).hexdigest().encode()))
    return b"".join((premiere, b"\n", ligne, b"\n", corps))


# --- Lire ---------------------------------------------------------------------------

def _lire_les_lignes(flux) -> tuple:
    """`(en-tête, octets lus)` des deux premières lignes du flux. La version se juge avant tout le reste : le
    reste d'un format à venir n'est pas connu."""
    premiere = flux.readline(_LIGNE_1_AU_PLUS)
    if not premiere.endswith(b"\n"):
        coupee = len(premiere) < _LIGNE_1_AU_PLUS and (_MARQUE.startswith(premiere) or premiere.startswith(_MARQUE))
        raise PartieIllisible(_ABIMEE if coupee else _PAS_UNE_PARTIE)
    parties = premiere[:-1].split(b" ")
    if parties[0] != _MARQUE:
        raise PartieIllisible(_PAS_UNE_PARTIE)
    if len(parties) == 1 or not parties[1].isdigit():
        raise PartieIllisible(_ABIMEE)
    if int(parties[1]) != VERSION:
        raise PartieIllisible(f"{_AUTRE_VERSION} (format {int(parties[1])}, ce jeu lit le format {VERSION}).")
    ligne = flux.readline(_ENTETE_AU_PLUS)
    if (len(parties) != _PARTIES_DE_LA_LIGNE_1 or not ligne.endswith(b"\n")
            or hashlib.sha256(ligne[:-1]).hexdigest().encode() != parties[-1]):
        raise PartieIllisible(_ABIMEE)
    try:
        entete = json.loads(ligne.decode("utf-8"))
        bien_forme = (
            set(entete) == set(_CHAMPS_DE_L_ENTETE)
            and all(isinstance(entete[nom], forme) for nom, forme in _CHAMPS_DE_L_ENTETE.items())
            and isinstance(entete["corps"]["octets"], int) and isinstance(entete["corps"]["sha256"], str))
    except Exception as erreur:
        raise PartieIllisible(_ABIMEE) from erreur
    if not bien_forme:
        raise PartieIllisible(_ABIMEE)
    return entete, len(premiere) + len(ligne)


def lire_entete(flux, taille) -> dict:
    """L'en-tête d'une partie que ce jeu sait reprendre, sans lire son corps. `flux` : un flux binaire au début de la
    partie, dont seules les deux premières lignes sont lues ; `taille` : celle de la partie entière, qui doit être
    celle annoncée. Un corps changé sans changer de taille ne se voit qu'à la relecture."""
    entete, lus = _lire_les_lignes(flux)
    try:
        if lus + entete["corps"]["octets"] != taille:
            raise PartieIllisible(_ABIMEE)
        _juger(entete)
    except PartieIllisible as refus:
        refus.fiche = entete["fiche"]
        raise
    return entete


def _juger(entete) -> dict:
    """Refuse une autre carte et un état rangé autrement ; rend les classes que le corps peut nommer."""
    if entete["carte"] != _empreinte_de_la_carte():
        raise PartieIllisible(_AUTRE_CARTE)
    if entete["attributs"] != sorted(_attributs_d_un_monde_neuf()):
        raise PartieIllisible(f"{_AUTRE_VERSION}.")
    return _classes_permises(entete)


def _classes_permises(entete) -> dict:
    """`(module, nom)` → classe, pour les classes de l'en-tête, dont les champs sont ceux d'aujourd'hui."""
    permises = dict(_HORS_DU_MOTEUR)
    for complet, champs in entete["classes"].items():
        module, _point, nom = complet.rpartition(".")
        classe = None
        # Le nom vient du fichier : seul un module du moteur s'importe.
        if _est_un_module_du_moteur(module):
            try:
                classe = vars(importlib.import_module(module)).get(nom)
            except ImportError:
                classe = None
        if not isinstance(classe, type) or classe.__module__ != module or _champs_de(classe) != champs:
            raise PartieIllisible(f"{_AUTRE_VERSION}.")
        permises[module, nom] = classe
    return permises


class _Lecteur(pickle.Unpickler):
    """Ne nomme que ce qu'on lui permet."""

    def __init__(self, flux, permises):
        super().__init__(flux)
        self._permises = permises

    def find_class(self, module, nom):
        if (module, nom) not in self._permises:
            raise pickle.UnpicklingError(f"{module}.{nom} n'est pas de l'état du monde")
        return self._permises[module, nom]


def _remettre(classes) -> bool:
    """Rend à chaque classe ses attributs d'avant ; vrai si l'un avait changé."""
    change = False
    for classe, avant in classes:
        apres = dict(vars(classe))
        for nom in apres.keys() - avant.keys():
            delattr(classe, nom)
            change = True
        for nom, valeur in avant.items():
            if nom not in apres or apres[nom] is not valeur:
                setattr(classe, nom, valeur)
                change = True
    return change


def _depickler(corps, permises):
    """Un pickle écrit à la main peut écrire sur une classe qu'on lui permet de nommer (l'opération BUILD) : les
    attributs de ces classes sont comparés après la lecture, et remis s'ils ont changé."""
    classes = [classe for classe in permises.values() if isinstance(classe, type)]
    for classe in classes:
        # Posé à la première copie d'un objet : le poser avant la comparaison, qu'un autre fil ne la trompe pas.
        copyreg._slotnames(classe)
    avant = [(classe, dict(vars(classe))) for classe in classes]
    try:
        lu = _Lecteur(io.BytesIO(zlib.decompress(corps)), permises).load()
    finally:
        change = _remettre(avant)
    if change:
        raise PartieIllisible(_ABIMEE)
    return lu


def _refaire(objet):
    """Le même objet, ses attributs posés un à un comme le fait son constructeur. La relecture de pickle remplit d'un
    coup le dictionnaire d'une instance, qui se lit alors plus lentement : le tick, qui ne lit que cela, y perdrait un
    dixième de son temps."""
    neuf = object.__new__(type(objet))
    for nom, valeur in vars(objet).items():
        object.__setattr__(neuf, nom, valeur)
    return neuf


def relire(octets, socle=None) -> tuple:
    """`(monde, service)` d'une partie. `socle` : un `World` chargé de la même carte, quelle que soit sa graine,
    d'où viennent les attributs dérivés, qu'il partage avec le monde rendu ; None : `World.charger()`."""
    flux = io.BytesIO(octets)
    entete, lus = _lire_les_lignes(flux)
    permises = _juger(entete)
    corps = memoryview(octets)[lus:]
    if len(corps) != entete["corps"]["octets"] or hashlib.sha256(corps).hexdigest() != entete["corps"]["sha256"]:
        raise PartieIllisible(_ABIMEE)
    try:
        etat, service = _depickler(corps, permises)
        complet = isinstance(etat, dict) and sorted(etat) == entete["attributs"] and isinstance(service, dict)
    except PartieIllisible:
        raise
    except Exception as erreur:
        raise PartieIllisible(_ABIMEE) from erreur
    if not complet:
        raise PartieIllisible(_ABIMEE)
    if socle is None:
        socle = _world.World.charger()
    monde = _world.World({}, [])
    for nom in vars(monde).keys() & DERIVES.keys():
        setattr(monde, nom, getattr(socle, nom))
    for nom, valeur in etat.items():
        setattr(monde, nom, valeur)
    # Une cellule n'est tenue que par `cells`, un lieu que par sa cellule : les refaire ne dédouble rien.
    for cid, cellule in monde.cells.items():
        monde.cells[cid] = cellule = _refaire(cellule)
        cellule.lieux = [_refaire(lieu) for lieu in cellule.lieux]
    return monde, service
