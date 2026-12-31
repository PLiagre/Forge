"""Photographie déterministe du monde déjà simulé (schéma v0a-5).

Ce module ne recalcule aucune mécanique. Il joint ce que porte la carte
figée (géométrie, relief, climat, gisements) à la province dérivée et à
l'état que le moteur fait évoluer.

Une seule entrée géographique, `data/world-1400.json`, déjà
chargée par le monde. Les vues historiques apportent puissances, maisons,
villes et terre choisie. Ce module ne lit plus aucun artefact de pipeline.

Honnêteté des couches : `dans_la_carte` dit que la donnée est là ;
`utilisee_par_le_moteur` mesure si le moteur s'en sert.
"""

from __future__ import annotations

import copy
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from sim.aggregation import (
    PositionCelluleInconnue,
    agregat_depuis_monde,
    bourg_depuis_monde,
    identifiant_de_province_de_cellule,
    nom_de_province_de_cellule,
    repartition_bourg_de_cellule_consultation,
)
from sim import constants as _constants
from sim.capitales import MaisonDeLIA, cle_du_registre
from sim.constants import SNAPSHOT_FLOAT_DECIMALS, SNAPSHOT_SCHEMA_VERSION
from sim.model import cellule_vers_dict, copier_panier
from sim.noms import noms_depuis_monde
from sim.flux import flux_des_lieux
from sim.lieux import surfaces_des_lieux
from sim.places import places_du_monde
from sim.ia import maisons_de_l_ia, maisons_actives_30j
from sim.jouables import raison_de_refus
from sim.maisons import charger_maisons, maisons_depuis_monde
from sim.maisons_servies import MaisonInconnue, document_de_maison, matiere_des_maisons
from sim.puissances import PuissanceInvalide, charger_table, puissances_depuis_monde
from sim.seigneuries import SeigneurieInconnue, fiche_de_seigneurie, numero_de_seigneurie
from sim.villes import attribuer_villes, charger_villes
from sim.world import CARTE_PATH, CARTE_RELATIVE, World

_HASH_CHUNK_BYTES = 1024 * 1024

# Les couches que la carte lue apporte au-delà de la géométrie.
#
# Leur consommation par le tick n'est PAS déclarée ici : elle est MESURÉE
# (voir `_couche_consommee`). Ce dictionnaire n'était auparavant qu'un
# triplet de booléens écrits à la main, et le test se contentait de figer
# leur valeur courante — il ne vérifiait rien. Un moteur qui aurait cessé de
# lire une couche, ou qui aurait commencé à en lire une, l'aurait dit faux
# sans que rien ne rougisse. C'est le mode de défaillance n° 5 du dépôt :
# un compteur dérive des données, ou il n'existe pas.
_COUCHES = ("relief", "climat", "gisements", "pluie")

# Assez de ticks pour que production, commerce, consommation et mortalité
# aient tous joué au moins une fois : une couche qui n'agirait qu'au
# deuxième tick serait sinon déclarée inerte à tort.
_TICKS_SONDE_COUCHE = 3

# Valeurs de substitution, choisies pour être franchement différentes de
# tout ce que la carte porte. Elles ne prétendent à aucune vraisemblance :
# une sonde n'est pas une simulation, elle demande « le moteur regarde-t-il
# cette clé ? ».
_SONDE_RELIEF = "haute_montagne"
_SONDE_CLIMAT_FACTEUR = 7.0
_SONDE_GISEMENT = [{"nature": "sonde", "classe": "sonde"}]
_SONDE_PLUIE_MM = 0.0


class SnapshotExportError(RuntimeError):
    """Refus d'export : donnée manquante, jamais inventée."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_HASH_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _round_float(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, float):
        return round(value, SNAPSHOT_FLOAT_DECIMALS)
    return value


def _round_tree(value: Any) -> Any:
    genre = type(value)
    if genre is float:
        return round(value, SNAPSHOT_FLOAT_DECIMALS)
    if genre is int or genre is str:
        return value
    if isinstance(value, dict):
        return {key: _round_tree(value[key]) for key in value}
    if isinstance(value, list):
        return [_round_tree(item) for item in value]
    return _round_float(value)


def _empreinte_apres_ticks(world: World) -> str:
    """État du monde après quelques ticks, sous forme comparable."""
    import random

    from sim.engine import tick as _tick

    rng = random.Random(0)
    for _ in range(_TICKS_SONDE_COUCHE):
        _tick(world, rng)
    return json.dumps(world.to_dict(), sort_keys=True)


def _alterer(carte_doc: dict, couche: str) -> None:
    """
    Remplace franchement une couche dans une carte EN MÉMOIRE, avant que le
    monde ne soit amorcé. Altérer après le chargement ne prouverait rien
    d'un moteur qui lit la couche au chargement plutôt qu'à chaque tick.
    """
    for enregistrement in carte_doc["cellules"]:
        if couche == "relief":
            enregistrement["relief"] = _SONDE_RELIEF
        elif couche == "climat":
            climat = enregistrement.get("climat")
            if isinstance(climat, dict):
                enregistrement["climat"] = {
                    cle: (valeur * _SONDE_CLIMAT_FACTEUR
                          if isinstance(valeur, (int, float)) and not isinstance(valeur, bool)
                          else valeur)
                    for cle, valeur in climat.items()
                }
        elif couche == "gisements":
            enregistrement["gisements"] = list(_SONDE_GISEMENT)
        elif couche == "pluie":
            enregistrement["pluie_mm_par_an"] = _SONDE_PLUIE_MM


def _couche_consommee(couche: str) -> bool:
    """
    Le tick joue-t-il cette couche ? Mesuré, jamais déclaré.

    On charge deux mondes identiques, on altère franchement la couche dans
    l'un, on joue le même nombre de ticks avec la même graine, et on compare
    l'état obtenu. S'il diffère, le moteur a lu la couche ; s'il est
    identique au bit près, il ne l'a pas lue.

    C'est la même technique que `sim/tests/test_write_coverage.py` emploie
    pour les constantes : la présence n'est pas la fonction (règle 7). Et
    c'est une référence DÉRIVÉE — la mesure se compare à une autre mesure,
    jamais à un nombre écrit à la main (règle 2).

    Conséquence voulue : le jour où le tick consommera le relief, ce drapeau
    passera à `true` tout seul. Personne n'aura de constante à retourner, et
    personne ne pourra le retourner sans que le moteur ait changé.
    """
    carte = World.lire_carte()
    temoin = World.charger(rng_seed=0, carte_doc=copy.deepcopy(carte))
    _alterer(carte, couche)
    altere = World.charger(rng_seed=0, carte_doc=carte)
    return _empreinte_apres_ticks(temoin) != _empreinte_apres_ticks(altere)


def _couches(carte_meta: dict) -> dict:
    """L'état honnête de chaque couche portée par la carte."""
    return {
        nom: {
            "dans_la_carte": True,
            "utilisee_par_le_moteur": _couche_consommee(nom),
        }
        for nom in _COUCHES
    }


def densite_de_cellule(cell) -> float:
    """Lit la population et la surface, sans modifier la cellule."""
    return cell.population / cell.area_km2


def surfaces_controlees(cid, cell, places=None) -> tuple:
    """Les surfaces des lieux de la cellule ; refuse un nombre de lieux ou de places incohérent."""
    surfaces = surfaces_des_lieux(cid, cell.area_km2)
    if len(cell.lieux) != len(surfaces):
        raise SnapshotExportError(f"nombre de lieux incohérent pour cell_id={cid}")
    if places is not None and len(places) != len(surfaces):
        raise SnapshotExportError(f"nombre de places incohérent pour cell_id={cid}")
    return surfaces


def lieux_en_photographie(cid, cell, places=None, noms=None, flux=None) -> list[dict]:
    """Lit les lieux, leurs surfaces et leurs places, sans arrondir leur contenu.

    `places` vient de `places_du_monde` ; sans elles (un monde construit à la main, sans
    carte), chaque lieu déclare `point: None`, jamais un point deviné.
    Sans bloc de noms ou mesures de flux, `nom` ou `flux_30j` vaut `None`.
    """
    surfaces = surfaces_controlees(cid, cell, places)
    return [
        {"rang": lieu.rang, "surface_km2": surfaces[lieu.rang],
         "population": lieu.population, "stocks": copier_panier(lieu), "maitre": lieu.maitre,
         "point": places[lieu.rang].en_document() if places is not None else None,
         "nom": noms["lieux"][lieu.rang]["nom"] if noms is not None else None,
         "flux_30j": {"preleve_kg": flux[lieu.rang]["preleve_kg"],
                      "partis_personnes": flux[lieu.rang]["partis"],
                      "arrives_personnes": flux[lieu.rang]["arrives"]} if flux is not None else None}
        for lieu in sorted(cell.lieux, key=lambda lieu: lieu.rang)
    ]


def _identite(entite) -> dict | None:
    return None if entite is None else {"id": entite.id, "nom": entite.nom}


def _fiche_document(fiche) -> dict:
    """Sérialise la fiche dérivée, dans l'ordre de ses voisins."""
    terre = fiche.seigneurie
    return {
        "id": terre.id, "nom": terre.nom, "religion": terre.religion,
        "maison": terre.maison,
        "siege": {"nom": terre.siege.nom, "lat": terre.siege.lat, "lon": terre.siege.lon},
        "source": terre.source, "cell_id": fiche.cell_id, "habitants": fiche.habitants,
        "production_kg_par_tick": fiche.production_kg_par_tick,
        "suzerain": _identite(fiche.suzerain), "maison_du_suzerain": _identite(fiche.maison),
        "cellules_du_suzerain": fiche.cellules_du_suzerain,
        "habitants_du_suzerain": fiche.habitants_du_suzerain,
        "voisins": [{"cell_id": voisin.cell_id, "puissance": _identite(voisin.puissance),
                     "habitants": voisin.habitants} for voisin in fiche.voisins],
    }


def _photographie_ia(world: World, releve) -> dict:
    """Habitants actuels du lieu de capitale (le bourg, sauf siège hors du bourg) et dépôts dans leur ordre. Une institution
    traite sans bâtir, un vassal élève les siens : ils y paraissent dès qu'ils ont fait un geste."""
    maisons, gestes_par_maison = [], {}
    rangs = {m.id: m.rang for m in world.maisons if m.sorte != "plausible" and m.rang}
    for entree in releve:
        gestes_par_maison.setdefault((entree['maison']['sorte'], entree['maison']['id']), []).append(copy.deepcopy(entree))
    autres = [MaisonDeLIA(m.sorte, m.id, m.nom, m.siege, m.cell_id, m.hors_carte, "sim/registre_maisons.py") for m in world.maisons
              if m.sorte in ('institution', 'vassal') and (m.sorte, m.id) in gestes_par_maison]
    for maison in (*maisons_de_l_ia(world), *autres):
        population, gestes = None, gestes_par_maison.get((maison.sorte, maison.id), [])
        if maison.hors_carte is None:
            cellule = world.cells.get(maison.cell_id)
            rang = rangs.get(cle_du_registre(maison) or maison.id, 0)
            siege = next((l for l in cellule.lieux if l.rang == rang), None) if cellule is not None else None
            if cellule is None or siege is None:
                donnee = 'cellule' if cellule is None else 'bourg'
                raise SnapshotExportError(f'maison {maison.sorte} {maison.id} ({maison.nom}) : donnée absente : {donnee}')
            population = siege.population
        maisons.append(dict(asdict(maison), population=population, gestes=gestes))
    return {'maisons': maisons, 'maisons_actives_30j': maisons_actives_30j(world.ticks_ecoules, releve)}


def _terre_choisie(world, table, maisons):
    """La fiche de terre d'une seigneurie de départ ; `None` pour tout autre pays jouable.

    Un identifiant du registre que le joueur ne peut pas prendre (institution, maison sans
    lieu) est refusé avec sa raison ; tout autre identifiant suit l'ancien chemin."""
    choix = world.maison_du_joueur
    if choix is None:
        return None
    try:
        numero = numero_de_seigneurie(choix)
    except SeigneurieInconnue:
        if not isinstance(choix, str) or not any(m.id == choix for m in world.maisons):
            raise
        raison = raison_de_refus(world, choix)
        if raison is not None:
            raise ValueError(raison)
        return None
    return _fiche_document(fiche_de_seigneurie(numero, world, table=table, maisons=maisons))


def _maisons_du_joueur(world, noms, places):
    """Reprend les fiches exactes du joueur et de son suzerain, après son choix."""
    if world.maison_du_joueur is None:
        return None
    matiere = matiere_des_maisons(world, noms, places)
    try:
        maison = document_de_maison(matiere, world.maison_du_joueur)
        suzerain = maison['suzerain']
        return {'maison': maison, 'suzerain': None if suzerain is None else document_de_maison(matiere, suzerain)}
    except MaisonInconnue as exc:
        raise SnapshotExportError(f'maison inconnue : {exc.args[0]}') from exc


def build_snapshot_document(world: World, seed: int, tick: int, releve_ia=None) -> dict:
    if not world.carte:
        raise SnapshotExportError(
            "Le monde n'a pas été chargé depuis la carte figée ; "
            "aucune géométrie à photographier."
        )
    try:
        ia = None if releve_ia is None else _photographie_ia(world, releve_ia)
        regroupements = agregat_depuis_monde(world)
    except (PositionCelluleInconnue, SeigneurieInconnue, ValueError) as exc:
        raise SnapshotExportError(str(exc)) from exc

    repartitions_bourg = bourg_depuis_monde(world)

    cells_out = []
    for cell_id, cell in sorted(world.cells.items(), key=lambda item: int(item[0])):
        cid = int(cell_id)
        raw = world.carte.get(cid)
        if raw is None or "geometry" not in raw or "centroid" not in raw:
            raise SnapshotExportError(f"geometrie absente de la carte pour cell_id={cid}")
        centroid_src = raw["centroid"]
        try:
            centroid = {
                "lat": centroid_src["lat"],
                "lon": centroid_src["lon"],
                "x_m": centroid_src["x_m"],
                "y_m": centroid_src["y_m"],
            }
        except KeyError as exc:
            raise SnapshotExportError(
                f"centroide G3 incomplet pour cell_id={cid}"
            ) from exc
        province_id = identifiant_de_province_de_cellule(cid, regroupements)
        province_name = nom_de_province_de_cellule(cid, regroupements)
        if province_id is None or province_name is None:
            raise SnapshotExportError(f"province absente pour cell_id={cid}")
        repartition = repartition_bourg_de_cellule_consultation(cid, repartitions_bourg)
        cells_out.append(
            {
                "area_km2": cell.area_km2,
                "cell_id": cid,
                "centroid": centroid,
                "climat": raw.get("climat"),
                "food_deficit_kg": cell.food_deficit_kg,
                "geometry": raw["geometry"],
                "gisements": raw.get("gisements", []),
                "hunger_ticks": cell.hunger_ticks,
                "mortality_remainder": cell.mortality_remainder,
                "population": cell.population,
                "densite_hab_par_km2": densite_de_cellule(cell),
                "province": {"id": int(province_id), "name": province_name},
                "relief": raw.get("relief"),
                "stocks": cellule_vers_dict(cell)["stocks"],
                "lieux": None,
                "bourg": {
                    "habitants_du_bourg": repartition.habitants_du_bourg,
                    "habitants_des_champs": repartition.habitants_des_champs,
                },
            }
        )

    try:
        places = places_du_monde(world)
    except ValueError as exc:
        raise SnapshotExportError(str(exc)) from exc

    try:
        table = charger_table()
        maisons = charger_maisons()
        puissances_vue = puissances_depuis_monde(world, table=table)
        maisons_vue = maisons_depuis_monde(world, table=table, maisons=maisons)
        puissances_par_id = {p.id: _identite(p) for p in table.puissances}
        maisons_par_id = {m.id: _identite(m) for m in maisons.maisons}
        carte = {**world.carte_meta, "cellules": [world.carte[c] for c in sorted(world.carte)]}
        attribution = attribuer_villes(carte, charger_villes())
        villes_par_cellule = {cid: [] for cid in world.carte}
        for ville in sorted(attribution.entrees, key=lambda v: v.nom):
            cid = attribution.placees.get(ville.nom)
            if cid is not None:
                villes_par_cellule[cid].append({"nom": ville.nom, "population": ville.population})
        terre_choisie = _terre_choisie(world, table, maisons)
    except (PuissanceInvalide, SeigneurieInconnue, ValueError) as exc:
        raise SnapshotExportError(str(exc)) from exc

    noms = noms_depuis_monde(world, table=table, vue=puissances_vue, attribution=attribution, places=places)
    maisons_du_joueur = _maisons_du_joueur(world, noms, places)
    flux = flux_des_lieux(world)
    for cellule in cells_out:
        cid = cellule["cell_id"]
        cellule["lieux"] = lieux_en_photographie(cid, world.cells[cid], places[cid], noms[cid], flux[cid])
        cellule.update({
            "puissance": puissances_par_id.get(puissances_vue[cid]),
            "maison": maisons_par_id.get(maisons_vue[cid]),
            "villes": villes_par_cellule[cid],
            "noms": noms[cid],
        })

    document: dict[str, Any] = {
        "cell_count": len(cells_out),
        "cells": cells_out,
        "crs": "EPSG:3035",
        "carte": {
            "path": CARTE_RELATIVE,
            "sha256": _sha256_file(CARTE_PATH),
            "version": world.carte_meta.get("version"),
        },
        "couches": _couches(world.carte_meta),
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "seed": int(seed),
        "tick": int(tick),
        "terre_choisie": terre_choisie,
        "villes_hors_carte": sorted(attribution.hors_carte),
    }
    if hasattr(_constants, "jour_de_tick"):
        document["jour_de_tick"] = _constants.jour_de_tick(int(tick))
    photographie = _round_tree(document)
    # Les restes des lieux gardent leur précision de conservation.
    for cellule, source in zip(photographie["cells"], cells_out):
        cellule["lieux"] = source["lieux"]
    if ia is not None:
        photographie['ia'] = ia
    if maisons_du_joueur is not None:
        photographie['maisons_du_joueur'] = maisons_du_joueur
    if world.modificateurs:
        # Le détail de l'infobulle, sans arrondi : sans pose, la clé est absente
        # et la photographie garde ses octets.
        from sim.modificateurs import document_des_modificateurs
        photographie['modificateurs'] = document_des_modificateurs(world)
    # La guerre et la paix, sans arrondi : une liste vide n'a pas de clé.
    from sim.guerre import document_de_la_guerre
    guerre = document_de_la_guerre(world)
    for cle in ('guerres', 'treves', 'armees', 'prises', 'sieges', 'propositions', 'paix', 'hommages', 'batailles'):
        if guerre[cle]:
            photographie[cle] = guerre[cle]
    if world.commande_ses_batailles:
        photographie['commande_ses_batailles'] = True
    return photographie


def serialize_snapshot(document: dict) -> bytes:
    payload = json.dumps(
        document,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        allow_nan=False,
    )
    return (payload + "\n").encode("utf-8")


def export_snapshot(world: World, seed: int, tick: int, path: Path, releve_ia=None) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = serialize_snapshot(build_snapshot_document(world, seed, tick, releve_ia=releve_ia))
    existait = destination.exists()
    try:
        destination.write_bytes(payload)
    except OSError:
        if not existait: destination.unlink(missing_ok=True)
        raise
    return destination
