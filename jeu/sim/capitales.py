"""Capitales de 1400 et maisons de l'IA : une vue pure, hors du tick."""

from dataclasses import dataclass
import json
from pathlib import Path

from sim.aggregation import charger_positions, positions_du_monde
from sim.maisons import charger_maisons
from sim.model import _NoBadSpatialField
from sim.projection import projeter_epsg3035
from sim.puissances import PuissanceInvalide, _nombre, _texte, geometries_du_monde
from sim.seigneuries import charger_seigneuries, cellule_du_siege, identifiant_de_seigneurie
from sim.villes import point_dans_geometrie

_CHEMIN = Path(__file__).parents[1] / "data" / "capitales-1400.json"
_DATE = "1400-01-01"


@dataclass(frozen=True)
class Capitale(_NoBadSpatialField):
    maison: int
    nom: str
    lat: float
    lon: float
    source: str
    hors_carte: str | None = None
    # Pourquoi la maison siège hors du bourg de sa cellule ; `None` : son siège est le bourg.
    hors_bourg: str | None = None


@dataclass(frozen=True)
class MaisonDeLIA(_NoBadSpatialField):
    sorte: str
    id: int | str  # une institution garde son identifiant du registre
    nom: str
    capitale: str
    cell_id: int | None
    hors_carte: str | None
    source: str


def charger_capitales(path=None, maisons=None) -> tuple[Capitale, ...]:
    """Valide une capitale par maison connue, sans stocker sa cellule."""
    document = json.loads(Path(path if path is not None else _CHEMIN).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise PuissanceInvalide("maison inconnue, champ capitales : document attendu")
    if document.get("date") != _DATE:
        raise PuissanceInvalide(f"maison inconnue, champ date : {_DATE!r} attendu")
    brutes = document.get("capitales")
    if not isinstance(brutes, list) or not brutes:
        raise PuissanceInvalide("maison inconnue, champ capitales : liste absente ou vide")
    if maisons is None:
        maisons = charger_maisons()
    connues = {m.id for m in maisons.maisons}
    capitales, vues = [], set()
    for brute in brutes:
        if not isinstance(brute, dict):
            raise PuissanceInvalide("maison inconnue, champ maison : ligne attendue")
        identifiant = brute.get("maison")
        if isinstance(identifiant, bool) or not isinstance(identifiant, int) or identifiant not in connues:
            raise PuissanceInvalide(f"maison {identifiant!r}, champ maison : entier connu attendu")
        if identifiant in vues:
            raise PuissanceInvalide(f"maison {identifiant}, champ maison : capitale dupliquée")
        vues.add(identifiant)
        textes = {champ: _texte(brute.get(champ), "maison", identifiant, champ)
                  for champ in ("nom", "source")}
        coordonnees = {champ: _nombre(brute.get(champ), identifiant, champ, "maison")
                       for champ in ("lat", "lon")}
        raisons = lire_les_raisons_du_siege(brute, "maison", identifiant)
        capitales.append(Capitale(identifiant, **textes, **coordonnees, **raisons))
    for identifiant in sorted(connues - vues):
        raise PuissanceInvalide(f"maison {identifiant}, champ maison : capitale absente")
    return tuple(sorted(capitales, key=lambda c: c.maison))


def lire_les_raisons_du_siege(brute, sorte, identifiant) -> dict:
    """`hors_carte` et `hors_bourg` d'un siège, chacun une raison écrite ou `None`. Un siège hors carte n'a pas
    de cellule, donc pas de bourg : les deux ensemble sont refusés."""
    raisons = {champ: _texte(brute[champ], sorte, identifiant, champ) if champ in brute else None
               for champ in ("hors_carte", "hors_bourg")}
    if None not in raisons.values():
        raise PuissanceInvalide(f"{sorte} {identifiant}, champ hors_bourg : exclut hors_carte")
    return raisons


def cellule_de_capitale(capitale, carte) -> int | None:
    """Place par polygone et refuse une déclaration hors carte contradictoire."""
    point = projeter_epsg3035(capitale.lat, capitale.lon)
    for cell_id in sorted(carte):
        geometrie = carte[cell_id].get("geometry")
        if geometrie is None:
            raise PuissanceInvalide(f"cellule {cell_id}, champ geometry : géométrie absente")
        if point_dans_geometrie(*point, geometrie):
            if capitale.hors_carte is not None:
                raise PuissanceInvalide(
                    f"maison {capitale.maison}, champ hors_carte : point dans la cellule {cell_id}"
                )
            return cell_id
    if capitale.hors_carte is None:
        raise PuissanceInvalide(f"maison {capitale.maison}, champ hors_carte : hors carte sans raison")
    return None


def cle_du_registre(maison):
    """Identifiant du registre : grande-<id>, celui d'une seigneurie, ou celui que porte déjà une institution."""
    if maison.sorte == "grande maison":
        return f"grande-{maison.id}"
    if maison.sorte == "seigneurie":
        return identifiant_de_seigneurie(maison.id)
    if maison.sorte == "institution":
        return maison.id
    return None


def maisons_de_l_ia(
    monde, capitales=None, maisons=None, seigneuries=None, positions=None,
) -> tuple[MaisonDeLIA, ...]:
    """Recalcule les grandes maisons, les départs, puis les institutions, sans la maison du joueur.

    Seul le choix appliqué écarte une maison : le dépôt attend le tick ici
    (`ia.decider_intentions` écarte déjà celle du choix en attente).
    """
    choix = monde.maison_du_joueur
    return tuple(m for m in toutes_les_maisons_de_l_ia(monde, capitales, maisons, seigneuries, positions)
                 if choix is None or cle_du_registre(m) != choix)


def toutes_les_maisons_de_l_ia(
    monde, capitales=None, maisons=None, seigneuries=None, positions=None,
) -> tuple[MaisonDeLIA, ...]:
    """
    Les grandes maisons, tous les départs, celui du joueur compris, puis les institutions du registre.

    Ne dépend que des tables de 1400, de la carte et du siège des institutions au registre, jamais du tick ni
    du joueur : une boucle de jeu la calcule une fois et la donne à `jouer_ia`,
    qui écarte la maison du joueur à chaque tick. La recalculer à chaque tick
    coûtait 170 ms sur 218.
    """
    if positions is None:
        positions = charger_positions()
    positions_du_monde(monde, positions)
    carte = {cid: {"geometry": geo} for cid, geo in geometries_du_monde(monde).items()}
    if maisons is None:
        maisons = charger_maisons()
    if capitales is None:
        capitales = charger_capitales(maisons=maisons)
    if seigneuries is None:
        seigneuries = charger_seigneuries()
    noms = {m.id: m.nom for m in maisons.maisons}
    grandes = tuple(MaisonDeLIA(
        "grande maison", c.maison, noms[c.maison], c.nom,
        cellule_de_capitale(c, carte), c.hors_carte, c.source,
    ) for c in sorted(capitales, key=lambda c: c.maison))
    departs = tuple(MaisonDeLIA(
        "seigneurie", s.id, s.maison, s.siege.nom,
        cellule_du_siege(s, carte), None, s.source,
    ) for s in sorted(seigneuries, key=lambda s: s.id))
    institutions = tuple(MaisonDeLIA(
        "institution", m.id, m.nom, m.siege, m.cell_id, m.hors_carte, "sim/registre_maisons.py",
    ) for m in sorted(monde.maisons, key=lambda m: m.id) if m.sorte == "institution")
    return grandes + departs + institutions
