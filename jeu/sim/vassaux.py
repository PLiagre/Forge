"""Les vassaux nommés de 1400 : une maison qui a un nom, sous la tête de sa puissance. Une vue pure, hors du tick.

La table `data/vassaux-1400.json` déclare chacun : sa puissance, la grande maison dont il est une branche, et son
siège au point sourcé de sa ville. Les lieux qu'il tient se lisent sur les villes de partage qui le nomment
(`data/frontieres-1400.json`).
"""
from dataclasses import dataclass
import json
from pathlib import Path

from sim.maisons import charger_maisons
from sim.model import _NoBadSpatialField
from sim.projection import projeter_epsg3035
from sim.puissances import PuissanceInvalide, _nombre, _refuser_id, _texte, charger_table
from sim.villes import point_dans_geometrie

_CHEMIN = Path(__file__).parents[1] / "data" / "vassaux-1400.json"
_DATE = "1400-01-01"
_CLES = frozenset({"date", "fidelite", "vassaux"})
_CHAMPS = frozenset({"id", "nom", "puissance", "branche_de", "siege", "source"})
_CHAMPS_DU_SIEGE = frozenset({"nom", "lat", "lon"})


@dataclass(frozen=True)
class Vassal(_NoBadSpatialField):
    id: int
    nom: str
    puissance: int
    # La grande maison dont il est une branche, ou `None`.
    branche_de: int | None
    siege: str
    lat: float
    lon: float
    source: str


def identifiant_de_vassal(numero) -> str:
    """Nomme la maison d'un vassal dans le registre."""
    return f"vassal-{numero}"


def _champs(brute, attendus, identifiant, champ):
    if not isinstance(brute, dict) or set(brute) != attendus:
        raise PuissanceInvalide(f"vassal {identifiant!r}, champ {champ} : clés {sorted(attendus)} attendues")
    return brute


def charger_vassaux(path=None, table=None, maisons=None) -> tuple[Vassal, ...]:
    """Valide toute la table avant de rendre les vassaux triés par id."""
    document = json.loads(Path(path if path is not None else _CHEMIN).read_text(encoding="utf-8"))
    if not isinstance(document, dict) or set(document) != _CLES:
        raise PuissanceInvalide(f"vassaux : clés {sorted(_CLES)} attendues")
    if document["date"] != _DATE:
        raise PuissanceInvalide(f"vassaux, champ date : {_DATE!r} attendu")
    _texte(document["fidelite"], "vassaux", "table", "fidelite")
    brutes = document["vassaux"]
    if not isinstance(brutes, list) or not brutes:
        raise PuissanceInvalide("vassaux, champ vassaux : liste absente ou vide")
    puissances = {p.id for p in (charger_table() if table is None else table).puissances}
    connues = {m.id for m in (charger_maisons() if maisons is None else maisons).maisons}
    vassaux, ids = [], set()
    for brute in brutes:
        _champs(brute, _CHAMPS, brute.get("id") if isinstance(brute, dict) else None, "ligne")
        identifiant = _refuser_id(brute["id"], "vassal", ids)
        textes = {champ: _texte(brute[champ], "vassal", identifiant, champ) for champ in ("nom", "source")}
        puissance, branche = brute["puissance"], brute["branche_de"]
        if isinstance(puissance, bool) or not isinstance(puissance, int) or puissance not in puissances:
            raise PuissanceInvalide(f"vassal {identifiant}, champ puissance : puissance inconnue")
        if branche is not None and (isinstance(branche, bool) or not isinstance(branche, int)
                                    or branche not in connues):
            raise PuissanceInvalide(f"vassal {identifiant}, champ branche_de : maison inconnue")
        siege = _champs(brute["siege"], _CHAMPS_DU_SIEGE, identifiant, "siege")
        vassaux.append(Vassal(
            identifiant, textes["nom"], puissance, branche,
            _texte(siege["nom"], "vassal", identifiant, "siege.nom"),
            _nombre(siege["lat"], identifiant, "siege.lat", "vassal"),
            _nombre(siege["lon"], identifiant, "siege.lon", "vassal"), textes["source"]))
    return tuple(sorted(vassaux, key=lambda v: v.id))


def cellule_du_vassal(vassal, carte) -> int:
    """La cellule dont le polygone contient le siège ; sur une frontière, le plus petit cell_id gagne."""
    point = projeter_epsg3035(vassal.lat, vassal.lon)
    for cell_id in sorted(carte):
        if point_dans_geometrie(*point, carte[cell_id]["geometry"]):
            return cell_id
    raise PuissanceInvalide(f"vassal {vassal.id}, champ siege : hors carte")
