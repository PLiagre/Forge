"""Les chemins d'eau : les lignes de mer entre deux provinces et les fleuves qui portent bateau, lus de la carte figée.

`data/voies-1400.json` vient de `3d/local3d/carte/voies.py` : rien n'y dépend de la partie. Une ligne de mer se prend dans les
deux sens ; un passage de fleuve joint deux provinces voisines, et sait laquelle est en amont.
"""
import functools
import json
import math
from pathlib import Path
from typing import NamedTuple

_CHEMIN = Path(__file__).parents[1] / "data" / "voies-1400.json"
# Les points se lisent par couples, et une ligne en a au moins deux.
_COORDONNEES, _POINTS_AU_MOINS = 2, 2


class VoiesInvalides(ValueError):
    """Une voie d'eau que le monde refuse, avec ce qu'elle a de faux."""


class LigneDeMer(NamedTuple):
    """De port à port : les deux provinces, la plus petite clé d'abord, la longueur en kilomètres, et le tracé en mètres
    EPSG:3035, de la première à la seconde."""

    de: int
    a: int
    km: int
    points: tuple


class Voies(NamedTuple):
    """`mer` : les lignes. `aval` : (province d'amont, province d'aval) → le fleuve qui va de l'une à l'autre."""

    mer: tuple
    aval: dict


def _refuser(ou, attendu, recu):
    raise VoiesInvalides(f"{ou} : {attendu} attendu, reçu {recu!r}")


def _est_un_entier(valeur) -> bool:
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def lire_voies(document) -> Voies:
    """Valide un document déjà lu : des clés entières, des lignes uniques qui ont une longueur et un tracé, des fleuves qui ne
    coulent que dans un sens."""
    metres = document.get("metres_par_unite")
    if not _est_un_entier(metres) or metres <= 0:
        _refuser("metres_par_unite", "un entier positif", metres)
    mer, vues = [], set()
    for brut in document["mer"]:
        de, a, km, points = brut
        if not all(map(_est_un_entier, (de, a, km, *points))) or not 0 <= de < a or km <= 0:
            _refuser("mer", "deux provinces dans l'ordre et des kilomètres", brut)
        if len(points) % _COORDONNEES or len(points) < _COORDONNEES:
            _refuser(f"mer {de}-{a}", "des points", points)
        if (de, a) in vues:
            _refuser(f"mer {de}-{a}", "une seule ligne entre deux provinces", brut)
        vues.add((de, a))
        trace = tuple((x * metres, y * metres) for x, y in zip(points[::_COORDONNEES], points[1::_COORDONNEES]))
        mer.append(LigneDeMer(de, a, km, trace if len(trace) >= _POINTS_AU_MOINS else trace * _POINTS_AU_MOINS))
    aval = {}
    for brut in document["fleuves"]:
        amont, bas, nom = brut
        if not _est_un_entier(amont) or not _est_un_entier(bas) or amont == bas or not isinstance(nom, str) or not nom.strip():
            _refuser("fleuves", "l'amont, l'aval et le nom du fleuve", brut)
        if (amont, bas) in aval or (bas, amont) in aval:
            _refuser(f"fleuves {amont}-{bas}", "un seul fleuve, dans un seul sens", brut)
        aval[amont, bas] = nom
    return Voies(tuple(mer), aval)


@functools.lru_cache(maxsize=None)
def charger_voies() -> Voies:
    """`data/voies-1400.json`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_voies(json.loads(_CHEMIN.read_text(encoding="utf-8")))


def longueur_m(points) -> float:
    """La longueur d'un tracé, en mètres."""
    return math.fsum(math.dist(un, autre) for un, autre in zip(points, points[1:]))
