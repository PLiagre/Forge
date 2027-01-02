"""Service HTTP local donnant accès au monde simulé, sans le recopier."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass, replace
import gc
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import random
import sys
import threading
import time
from types import SimpleNamespace
from typing import NamedTuple
from urllib.parse import parse_qs, urlsplit

from sim.carte_du_commerce import document_du_commerce
from sim.carte_servie import document_carte, habitants_des_pays, terres_pays_et_lieux
from sim import constants as _constantes
from sim import engine
from sim.constants import DEFAULT_CLI_SEED
from sim.engine import tick
from sim.departs import ration_journaliere, reserve_en_jours
from sim.foyers import nombre_de_foyers
from sim.logement import logement_de
from sim.ia import jouer_ia, maisons_actives_30j
from sim.modificateurs import document_des_modificateurs
from sim.guerre import GuerreInvalide, devis_des_ordres, document_servi_de_la_guerre
from sim.paix import devis_de_la_paix
from sim import montages, rencontres
from sim.pays import PaysInconnu, pays
from sim.province_servie import document_de_la_province
from sim.jauges import avant_le_tick, document_des_jauges
from sim.evenements import document_de_l_evenement
from sim.alertes import document_des_alertes
from sim.registre import document_du_registre
from sim.famille_servie import (PersonneInconnue, document_d_une_personne, document_de_la_famille, document_des_partis,
                                document_du_devis)
from sim.temps import document_du_temps
from sim import paysage as _paysage
from sim.batiments import document_des_batiments, documents_des_plans
from sim.monnaie import document_du_tresor
from sim.pages import PageInconnue, document_de_la_page, document_des_decisions
from sim.cite import devis as devis_de_la_cite, document_de_la_cite
from sim.livre import document_du_livre
from sim.metiers import document_des_metiers
from sim.quartiers import document_des_quartiers
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.jouables import maisons_jouables
from sim.pays_servis import SourcesDesPays, noms_des_pays_tenus, pays_tenus, sources_des_pays
from sim.villes_3d import charger_villes_3d
from sim.cour_servie import document_de_la_cour
from sim.gestes_de_la_cour import CHAMPS as GESTES_DE_LA_COUR
from sim.gestes_de_la_famille import CHAMPS as GESTES_DE_LA_MAISONNEE
from sim.mariage import GRAIN, SORTES_DE_DOT
from sim.intentions import IntentionRefusee, TYPE_TRACER_ROUTE, TYPE_DECOUPER_PARCELLE, TYPE_POSER_BATIMENT, TYPE_TRACER_ENCEINTE, TYPE_BATIR_DANS_UNE_PROVINCE, TYPE_FIXER_PART, TYPE_OUVRIR_GRENIER, TYPE_FERMER_UNE_PROVINCE, TYPE_REPONDRE_EVENEMENT, TYPE_DECLARER_GUERRE, TYPE_LEVER_ARMEE, TYPE_MARCHER, TYPE_ASSIEGER, TYPE_RENVOYER_ARMEE, TYPE_PROPOSER_PAIX, TYPE_ACCEPTER_PAIX, TYPE_REFUSER_PAIX, TYPE_DONNER_UNE_CONSIGNE, TYPES_DE_BATAILLE, TYPES_DE_LA_CITE, recevoir_intention
from sim.maisons import charger_maisons
from sim.maisons_servies import (
    MaisonInconnue, MatiereMaisons, _nom_de_maison, avec_les_sources, document_de_maison, liste_des_maisons,
    matiere_des_maisons,
)
from sim.noms import noms_depuis_monde, sources_des_noms
from sim.armes import document_des_armes
from sim.atlas import document_de_l_atlas
from sim.flux import flux_des_lieux
from sim.formes import FormesInvalides, document_des_formes
from sim.model import copier_panier, lire_habitants_par_metier, lire_stock_marchandise, ecrire_stock_marchandise
from sim.lieux import partager, surfaces_des_lieux
from sim import sauvegarde
from sim.parties import (
    NomInvalide, PartieInconnue, Parties, dossier_du_joueur, est_une_marque, fiche_servie, identifiant_de, maintenant,
    marque_neuve, nom_valide,
)
from sim.puissances import PuissanceInvalide, charger_table
from sim.seigneuries import SeigneurieInconnue, charger_seigneuries, fiche_de_seigneurie
from sim.places import bourgs_et_maitres, origine_des_places, places_du_monde
from sim.plan import aire_du_contour
from sim.portes import controler_portes, portes_de_l_enceinte
from sim.snapshot_export import (
    SnapshotExportError, _fiche_document, _round_tree, lieux_en_photographie, surfaces_controlees,
)
from sim.world import World
from sim.site1400 import document_du_site, site_de
from sim.ville1400 import BaseAbsente, base_de_cellule, base_dense_de_cellule


DEFAULT_SERVICE_SEED = DEFAULT_CLI_SEED
DEFAULT_SERVICE_PORT = 8000
DEFAULT_JOURS_PAR_SECONDE = 1.0
BUDGET_TICK_MS = 100
MILLISECONDES_PAR_SECONDE = 1000
SERVICE_HOST = "127.0.0.1"
# Quitter ne perd jamais plus d'un mois.
JOURS_ENTRE_DEUX_SAUVEGARDES = 30
NOM_DES_AUTOMATIQUES = "Sauvegarde automatique"
# Ce qu'on attend, à la fermeture, d'une sauvegarde automatique en train de s'écrire.
DELAI_DE_LA_DERNIERE_ECRITURE_S = 5
_PARTIE_IMPOSSIBLE = "Cette partie ne se reprend pas : son monde ne se publie pas."
_PARTIE_ABIMEE = "Ce fichier de partie est abîmé ou incomplet."
# Ce que l'interpréteur tient déjà hors du ramasse-miettes avant qu'on y fige quoi que ce soit : pas toujours zéro.
_FIGES_D_ORIGINE = gc.get_freeze_count()
# Ce qu'une reprise remplace, outre ce que le service a lu du monde.
_REPRIS = ("world", "rng", "releve", "ia", "partie", "_epoque", "_carte_figee", "_formes_figees")

_CHAMPS_ETAT = ("population", "stocks", "hunger_ticks", "food_deficit_kg")


def _serialiser(document: dict) -> bytes:
    """Sérialise un document dans la forme canonique du service."""
    return json.dumps(
        document,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")


class OctetsDifferes(MutableMapping):
    """Octets par cellule, sérialisés à la première lecture des documents copiés à la publication.

    Ne garde ni le serveur, ni une méthode liée, ni un verrou : `copy.deepcopy` doit marcher, et une
    lecture ne prend jamais `verrou_tick`. Deux lecteurs du même lieu en même temps le sérialisent
    deux fois, avec les mêmes octets. Une écriture remplace les octets."""

    def __init__(self, documents: dict, fabriquer=None, contexte=None):
        self._documents = documents
        self._octets = {}
        self._fabriquer = _octets_du_document if fabriquer is None else fabriquer
        self._contexte = contexte

    def __getitem__(self, cell_id):
        octets = self._octets.get(cell_id)
        if octets is None:
            octets = self._octets[cell_id] = self._fabriquer(self._documents[cell_id], self._contexte, cell_id)
        return octets

    def __setitem__(self, cell_id, octets):
        self._documents.setdefault(cell_id, None)
        self._octets[cell_id] = octets

    def __delitem__(self, cell_id):
        del self._documents[cell_id]
        self._octets.pop(cell_id, None)

    def __iter__(self):
        return iter(self._documents)

    def __len__(self):
        return len(self._documents)

    def __contains__(self, cell_id):
        return cell_id in self._documents


def _octets_du_document(document, contexte, cell_id) -> bytes:
    return _serialiser(document)


class DocumentDiffere:
    """Octets d'un seul document copié à la publication, sérialisés à la première lecture, puis gardés.

    Comme `OctetsDifferes`, ne garde ni serveur ni verrou : une lecture ne prend jamais `verrou_tick`, et
    deux lecteurs en même temps le sérialisent deux fois, avec les mêmes octets. Avec `fabriquer`, une
    fonction du module, le document lui-même ne naît qu'à la première lecture, de ce qui a été copié."""

    def __init__(self, document, fabriquer=None):
        self._document = document
        self._fabriquer = fabriquer
        self._octets = None

    def octets(self) -> bytes:
        if self._octets is None:
            self._octets = _serialiser(self._document if self._fabriquer is None else self._fabriquer(self._document))
        return self._octets


class TerresDifferees:
    """Octets de `/terres` au tick publié, sérialisés à la première lecture, puis gardés.

    Le corps des terres et des pays est une `DocumentDiffere` partagée d'un tick à l'autre tant que
    leur clé ne change pas, avec la table du pays de chaque lieu et les identifiants des pays servis ;
    la date copiée, le tick et les habitants des pays sont propres au jour. Les habitants se comptent
    à la première lecture, sur les lieux copiés à la publication (`cellules` : cell_id → `LieuCopie`).
    Les octets sont ceux de `_serialiser` du document entier, clés triées : date, habitants_des_pays,
    pays, terres, tick. Comme `DocumentDiffere`, ne garde ni serveur ni verrou et ne lit jamais le
    monde vivant."""

    def __init__(self, corps: DocumentDiffere, des_lieux: dict, pays: tuple, cellules: dict, date: dict, tick: int):
        self._corps = corps
        self._des_lieux = des_lieux
        self._pays = pays
        self._cellules = cellules
        self._date = date
        self._tick = tick
        self._octets = None

    def octets(self) -> bytes:
        if self._octets is None:
            populations = {(cid, lieu.rang): lieu.population
                           for cid, lieux in self._cellules.items() for lieu in lieux}
            habitants = habitants_des_pays(self._pays, self._des_lieux, populations)
            # Le corps de l'objet, sans ses accolades, se glisse entre les habitants des pays et le tick.
            self._octets = (b'{"date":' + _serialiser(self._date) + b',"habitants_des_pays":' + _serialiser(habitants)
                            + b"," + self._corps.octets()[1:-1] + b',"tick":' + str(self._tick).encode() + b"}")
        return self._octets


def _octets_du_bourg(bourg, lieux, cell_id) -> bytes:
    """« bourg » est la première clé dans l'ordre canonique : on reprend les octets du lieu."""
    return b'{"bourg":' + _serialiser(bourg) + b"," + lieux[cell_id][1:]


class LieuCopie(NamedTuple):
    """Ce que la photographie lit d'un lieu, copié à la publication."""

    rang: int
    population: int
    stocks: dict
    maitre: str | None
    dette_alimentaire_kg: float


class CelluleCopiee(NamedTuple):
    """Ce que la photographie des lieux lit d'une cellule, copié à la publication."""

    area_km2: float
    lieux: list


def _cellule_a_photographier(cell_id, cellule, places) -> CelluleCopiee:
    """Copie la cellule pour sa photographie différée, après les refus que celle-ci prononcerait :
    une cellule incohérente arrête la publication, jamais une lecture."""
    surfaces_controlees(cell_id, cellule, places)
    return CelluleCopiee(cellule.area_km2, [
        LieuCopie(lieu.rang, lieu.population, copier_panier(lieu), lieu.maitre, lieu.dette_alimentaire_kg)
        for lieu in cellule.lieux])


def _document_des_poses(publies) -> dict:
    """`/modificateurs` : chaque pose, et le détail de chaque lieu touché, sur les cellules copiées à la publication et le
    registre de ce jour-là, qui dit les terres d'un royaume."""
    poses, copies, maisons, tick, date = publies
    return document_des_modificateurs(
        SimpleNamespace(modificateurs=poses, cells=copies, maisons=maisons, ticks_ecoules=tick)) | {"date": date}


def _document_de_l_ia(publies) -> dict:
    """`/ia` : ce que l'IA a décidé jusqu'au tick publié, et combien de maisons ont agi en trente jours."""
    tick, date, releve = publies
    return {"tick": tick, "date": date, "releve": releve, "maisons_actives_30j": maisons_actives_30j(tick, releve)}


def _document_des_lieux(publies) -> dict:
    """`/lieux` : les habitants, la surface et la réserve en jours de chaque lieu, sur les cellules
    copiées à la publication, par la lecture même du mieux-vivre (`reserve_en_jours`), sans arrondi.
    Un lieu sans habitants n'a pas de réserve : elle vaut `None`, comme le mieux-vivre ne le lit pas."""
    copies, tick, date = publies
    nourriture, ration = _constantes.MARCHANDISE_NOURRITURE, ration_journaliere()
    cellules = []
    for cell_id in sorted(copies):
        copie = copies[cell_id]
        surfaces = surfaces_des_lieux(cell_id, copie.area_km2)
        cellules.append({"cell_id": cell_id, "lieux": [
            {"rang": lieu.rang, "population": lieu.population, "surface_km2": surfaces[lieu.rang],
             "reserve_jours": reserve_en_jours(lieu.population, lire_stock_marchandise(lieu, nourriture),
                                               lieu.dette_alimentaire_kg, ration) if lieu.population > 0 else None}
            for lieu in sorted(copie.lieux, key=lambda lieu: lieu.rang)]})
    return {"tick": tick, "date": date, "cell_count": len(cellules), "cells": cellules}


def _document_du_paysage(publies) -> dict:
    """`/paysage` : le couvert et le bâti de chaque lieu, sur les cellules copiées à la publication."""
    terres, bati, copies, places, etats, tick, date, batis = publies
    lieux = {cell_id: (copie.area_km2, [(lieu.rang, lieu.population) for lieu in copie.lieux]) for cell_id, copie in copies.items()}
    return _paysage.document_du_paysage(_paysage.Publie(terres, lieux, places, bati, etats, tick, date, batis))


def _octets_du_lieu(document, flux, cell_id) -> bytes:
    """Les lieux se photographient à la première lecture, sur la cellule copiée à la publication,
    par la même fonction que la photographie ; leurs flux se somment alors pour cette seule cellule."""
    cellule, copie, places, noms = document
    return _serialiser(cellule | {"lieux": lieux_en_photographie(cell_id, copie, places, noms, flux[cell_id])})


def _octets_du_plan(document, contexte, cell_id) -> bytes:
    prefixe, plan = document
    return prefixe + _serialiser(plan)[1:]


def _cellule_legere(cellule) -> dict:
    """Extrait exactement l'état cellulaire partagé avec la photographie."""
    # Lire les seuls champs publiés évite de copier les lieux puis de les jeter.
    return _round_tree(
        {"cell_id": cellule.cell_id}
        | {champ: copier_panier(cellule) if champ == "stocks" else getattr(cellule, champ)
           for champ in _CHAMPS_ETAT}
    )


def _foyers_du_lieu(cellule) -> dict | int:
    """Publie, par métier trié, ses personnes et ses foyers ; -1 si non calculés."""
    metiers = lire_habitants_par_metier(cellule)
    if metiers == -1:
        return -1
    return {
        metier: {"personnes": personnes, "foyers": nombre_de_foyers(personnes)}
        for metier, personnes in sorted(metiers.items())
    }


def _bourg_du_lieu(cellule, numero_tick: int) -> dict:
    """Copie le rang 0 et sa faim mesurée, sans déduction ni arrondi."""
    bourgs = [lieu for lieu in cellule.lieux if lieu.rang == 0]
    if len(bourgs) != 1:
        cause = "absent" if not bourgs else "dupliqué"
        raise SnapshotExportError(f"cell_id={cellule.cell_id} : rang 0 {cause}")
    bourg = bourgs[0]
    faim = getattr(bourg, "duree_faim_ticks", None)
    if type(faim) is not int or faim < 0:
        raise SnapshotExportError(
            f"cell_id={cellule.cell_id} : duree_faim_ticks invalide : reçu {faim!r}, "
            "attendu un entier ≥ 0"
        )
    return {"rang": bourg.rang, "population": bourg.population,
            "stocks": copier_panier(bourg), "duree_faim_ticks": faim, "tick": numero_tick}


def _dot_de_la_requete(requete):
    """La dot d'un devis : aucune, ou un seul de `florins` et `cell` (entiers) ou de `grain_kg`."""
    donnees = {nom: requete[nom] for nom in SORTES_DE_DOT if nom in requete}
    if not donnees:
        return None
    if len(donnees) > 1 or len(next(iter(donnees.values()))) != 1:
        raise ValueError(f"dot invalide : un seul de {', '.join(SORTES_DE_DOT)} attendu")
    (nom, (recue,)), = donnees.items()
    try:
        valeur = float(recue) if nom == GRAIN else int(recue)
    except ValueError:
        raise ValueError(f"paramètre {nom} invalide : reçu {recue!r}, attendu un nombre") from None
    if nom == GRAIN and not math.isfinite(valeur):
        raise ValueError(f"paramètre {nom} invalide : reçu {recue!r}, attendu un nombre")
    return {nom: valeur}


def _parametre_entier(requete: str, nom: str, minimum: int | None = None) -> int:
    """Lit un entier obligatoire sans inventer une valeur absente ou invalide."""
    valeurs = parse_qs(requete, keep_blank_values=True).get(nom)
    recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
    try:
        valeur = int(recue)
    except (TypeError, ValueError):
        raise ValueError(f"paramètre {nom} invalide : reçu {recue!r}, attendu un entier")
    if minimum is not None and valeur < minimum:
        raise ValueError(
            f"paramètre {nom} invalide : reçu {recue!r}, attendu un entier ≥ {minimum}"
        )
    return valeur


def _valider_epreuve(cellule) -> None:
    """Refuse un montage incomplet avant le moindre retrait artificiel."""
    bourg = _bourg_du_lieu(cellule, 0)
    lieux = cellule.lieux
    nombre = len(surfaces_des_lieux(cellule.cell_id, cellule.area_km2))
    if (any(type(l.rang) is not int for l in lieux)
            or sorted(l.rang for l in lieux) != list(range(nombre))
            or type(bourg["population"]) is not int or bourg["population"] <= 0):
        raise ValueError("lieux invalides ou bourg inhabité")
    entites = [cellule, *lieux]
    nourriture = [lire_stock_marchandise(e, _constantes.MARCHANDISE_NOURRITURE) for e in entites]
    dettes = [cellule.food_deficit_kg, *(l.dette_alimentaire_kg for l in lieux)]
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in [*nourriture, *dettes]):
        raise ValueError("nourriture ou dette alimentaire absente ou invalide")
    if (any(type(e.population) is not int or e.population < 0 for e in entites)
            or sum(l.population for l in lieux) != cellule.population
            or sum(nourriture[1:]) != nourriture[0]
            or type(cellule.hunger_ticks) is not int or cellule.hunger_ticks < 0
            or any(type(l.duree_faim_ticks) is not int or l.duree_faim_ticks < 0 for l in lieux)):
        raise ValueError("population, réserves ou faim des lieux incohérentes")


def _lire_vitesse(recue) -> float:
    """Refuse toute vitesse absente, non numérique, infinie ou négative."""
    try:
        valeur = float(recue)
    except (TypeError, ValueError):
        raise ValueError(
            "paramètre jours_par_seconde invalide : "
            f"reçu {recue!r}, attendu un nombre fini ≥ 0"
        )
    if not math.isfinite(valeur) or valeur < 0:
        raise ValueError(
            "paramètre jours_par_seconde invalide : "
            f"reçu {recue!r}, attendu un nombre fini ≥ 0"
        )
    return valeur


def _vitesse_cli(recue: str) -> float:
    """Adapte le même refus explicite à argparse."""
    try:
        return _lire_vitesse(recue)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _travail_enceinte_cli(recue: str) -> float:
    """Refuse tout nombre de journées par mètre qui n'est pas fini et > 0."""
    try:
        valeur = float(recue)
    except ValueError:
        valeur = math.nan
    if not math.isfinite(valeur) or valeur <= 0:
        raise argparse.ArgumentTypeError(
            f"option travail-enceinte invalide : reçu {recue!r}, attendu un nombre fini > 0"
        )
    return valeur


@dataclass(frozen=True)
class EtatPublie:
    """Photographie du tick ; lieux, plans, occupations, maisons, guerres et terres se complètent à la première lecture."""

    monde: bytes
    lieux: Mapping[int, bytes]
    lieux_avec_bourg: Mapping[int, bytes]
    plans: Mapping[int, bytes]
    occupations: Mapping[int, bytes]
    tick: int
    date: dict[str, int]
    jours_par_seconde: float
    duree_dernier_tick_ms: float
    ia: DocumentDiffere | None
    maisons: MatiereMaisons
    octets_maisons: dict[str | None, bytes]
    # Les tables de 1400 du monde servi, lues une fois : les sources des fiches.
    sources: SourcesDesPays
    modificateurs: DocumentDiffere | None = None
    guerres: DocumentDiffere | None = None
    terres: TerresDifferees | None = None
    # `/lieux` : chaque lieu du monde, fait des cellules copiées pour `/lieu`, à la première lecture.
    lieux_du_monde: DocumentDiffere | None = None
    paysage: DocumentDiffere | None = None
    # `jouer_un_tick` en entier, publication comprise ; -1 tant qu'aucun jour n'a été joué.
    duree_dernier_jour_ms: float = -1
    # La bataille qui retient le jour, ou None.
    bataille: int | None = None
    # Le monde servi qui l'a publié : il change à la reprise d'une partie.
    epoque: int = 0


_TYPES_DE_GUERRE = (TYPE_DECLARER_GUERRE, TYPE_LEVER_ARMEE, TYPE_MARCHER, TYPE_ASSIEGER, TYPE_RENVOYER_ARMEE,
                    TYPE_PROPOSER_PAIX, TYPE_ACCEPTER_PAIX, TYPE_REFUSER_PAIX)


def prochaine_echeance(echeance: float, intervalle: float, maintenant: float) -> float:
    """L'instant du jour suivant : un intervalle après l'échéance du jour qui vient d'être joué.

    Un jour qui a pris plus que son intervalle est suivi tout de suite du suivant : l'horloge donne alors
    autant de jours que la machine en joue, sans y ajouter d'attente. Les jours manqués ne se rattrapent
    pas : l'échéance repart de maintenant, jamais du passé."""
    prochaine = echeance + intervalle
    return prochaine if prochaine > maintenant else maintenant


class ErreurIA(RuntimeError):
    """Refus de l'IA avant le tick, après retrait de ses dépôts."""


class ServeurMonde(ThreadingHTTPServer):
    """Serveur portant l'unique monde, son générateur et ses verrous."""

    daemon_threads = True

    def __init__(
        self,
        adresse: tuple[str, int],
        seed: int,
        jours_par_seconde: float,
        ia: bool = False,
        epreuve: bool = False,
        parties: Parties | None = None,
        sauver_seul: bool = False,
    ):
        super().__init__(adresse, RequetesMonde)
        self.world = World.charger(rng_seed=seed)
        self.rng = random.Random(seed)
        self.ia = ia
        self.epreuve = epreuve
        self.releve = []
        self.partie = marque_neuve()  # l'identité de la partie : sauvée et reprise, hors du monde et de son hasard
        self.parties = parties  # None : ce service ne garde aucune partie
        self.sauver_seul = sauver_seul
        self._epoque = 0  # monte à chaque reprise
        self._sauvee_au_tick = self.world.ticks_ecoules  # le jour d'où se comptent ceux de la sauvegarde automatique
        self._ecriture = None  # le fil de la sauvegarde automatique en cours d'écriture
        self._derniere_automatique = None  # son tick, quand elle est écrite
        self._erreur_automatique = None
        self._villes_3d = None  # la donnée des villes bâties en 3D, lue à la première lecture de `/jouables`
        self.verrou_tick = threading.Lock()
        self.verrou_carte = threading.Lock()
        self.verrou_formes = threading.Lock()
        self.verrou_atlas = threading.Lock()
        # Réentrant : une reprise le tient pendant qu'elle remplace le monde et publie, ce qui le reprend.
        self.verrou_base = threading.RLock()
        self.verrou_maisons = threading.Lock()
        # Figés à la première lecture, de la carte, des tables et des ancres des bourgs.
        self._carte_figee = None
        self._formes_figees = None  # les octets de `/formes`, calculés à la première lecture
        self._atlas_figee = None  # les octets de `/atlas`, calculés à la première lecture
        self._armes_figees = None  # les octets de `/armes`, lus à la première lecture
        self.condition_vitesse = threading.Condition()
        self._generation_vitesse = 0
        self._arret_horloge = False
        self._tick_en_cours = False
        self._signature_noms = lambda: (self.world.maisons, [(cid, c.area_km2, [(l.rang, l.maitre) for l in c.lieux]) for cid, c in sorted(self.world.cells.items())])
        avant = set(vars(self))
        self._relire_le_monde()
        self._lus_du_monde = tuple(sorted(set(vars(self)) - avant))
        self.etat_publie = self._construire_etat(jours_par_seconde, -1)
        self._fil_horloge = threading.Thread(
            target=self._faire_avancer_horloge,
            name="horloge-simulation",
            daemon=True,
        )
        self._fil_horloge.start()

    def _relire_le_monde(self) -> None:
        """Remet à neuf tout ce que le service a lu du monde servi, à l'ouverture et à la reprise d'une partie. Chaque
        valeur est un objet neuf : une reprise qui échoue remet les anciens."""
        # (monde, liste) : la liste des maisons de l'IA, calculée une fois par
        # monde servi ; refaite si le monde servi change d'objet.
        self._maisons_ia = None
        # (monde, listes de noms, table des puissances, puissance de chaque cellule) : ce que les noms
        # lisent hors des maîtres, lu une fois par monde servi.
        self._sources_noms = None
        # (monde, sources des pays) : les tables et la vue que les pays de `/terres` lisent, une fois par monde servi.
        self._sources_pays = None
        self._pays_du_tick = (None, {})
        self._rejouees = {}  # les dernières batailles finies rejouées, sous le verrou du tick
        self._bases = {}
        self._rues_de_base = {}
        self._sites = {}
        self._occupations_base = {}
        self._places = None  # (maîtres des bourgs, places des lieux) : relu tant que les maîtres ne changent pas
        self._terres = None  # (maîtres et suzerains, noms, document différé des terres et pays, pays des lieux, pays servis) : refait quand l'un change
        self._terres_du_paysage = None  # (monde, terre de chaque cellule) : lue une fois par monde servi
        self._bati = None  # ((noms, maisons), bâti de chaque lieu) : refait quand un nom ou un siège change
        self._empreinte_noms = self._signature_noms(); self._noms = noms_depuis_monde(self.world, *self._sources_des_noms(), places=self._places_des_lieux())

    def carte_figee(self):
        """Publie une seule fois la géométrie et les tables, à la première lecture."""
        figee = self._carte_figee
        if figee is None:
            with self.verrou_carte:
                figee = self._carte_figee
                if figee is None:
                    table = charger_table()
                    maisons = charger_maisons()
                    seigneuries = charger_seigneuries(table=table)
                    monde = self.world
                    document, vue = document_carte(monde, table=table, maisons=maisons)
                    figee = (_serialiser(document), vue, seigneuries, table, maisons)
                    # Une partie reprise pendant le calcul, d'autres ancres : il ne se garde pas.
                    if monde.ancres_des_bourgs == self.world.ancres_des_bourgs:
                        self._carte_figee = figee
        return figee

    def formes_figees(self) -> bytes:
        """Publie une seule fois les contours des cellules et des lieux, à la première lecture.

        Les places se lisent sous le verrou du tick, qui reste court ; le calcul, long, se fait
        hors de lui : le tick ne lit jamais les contours.
        """
        figees = self._formes_figees
        if figees is None:
            with self.verrou_formes:
                figees = self._formes_figees
                if figees is None:
                    with self.verrou_tick:
                        monde = self.world
                        places = places_du_monde(monde)
                    figees = _serialiser(document_des_formes(monde, places))
                    # Une partie reprise pendant le calcul, d'autres ancres : il ne se garde pas.
                    if monde.ancres_des_bourgs == self.world.ancres_des_bourgs:
                        self._formes_figees = figees
        return figees

    def atlas_figee(self) -> bytes:
        """Publie une seule fois les noms de l'atlas, à la première lecture, sous un verrou propre.

        L'atlas ne lit que les tables de 1400 et la carte figée, jamais un maître ni un tick :
        il ne demande pas le verrou du tick, et le tick ne le lit pas.
        """
        if self._atlas_figee is None:
            with self.verrou_atlas:
                if self._atlas_figee is None:
                    self._atlas_figee = _serialiser(document_de_l_atlas(self.world))
        return self._atlas_figee

    def armes_figees(self) -> bytes:
        """Publie une seule fois les armes des pays, à la première lecture : une table, sans rien du monde."""
        if self._armes_figees is None:
            with self.verrou_atlas:
                if self._armes_figees is None:
                    self._armes_figees = _serialiser(document_des_armes())
        return self._armes_figees

    def octets_plan(self, etat, cell_id):
        """Assemble les octets figés de la base et ceux du plan publié."""
        with self.verrou_base:
            etat = self._du_monde_servi(etat)
            self._preparer_base(cell_id)
            octets = etat.plans[cell_id]
            if not octets.startswith(b'{"base":'):
                octets = self._bases[cell_id] + octets[1:]
                etat.plans[cell_id] = octets
            return octets

    def _preparer_base(self, cell_id):
        """Prépare les deux lectures immuables sous verrou_base, sans doubler le calcul."""
        if cell_id not in self._bases:
            base = base_de_cellule(self.world, cell_id)
            occupation = [dict(rang=i, foyers=m["foyers"]) for i, m in enumerate(base["maisons"])]
            self._rues_de_base[cell_id] = base["rues"]
            self._bases[cell_id] = b'{"base":' + _serialiser(base) + b','
            self._occupations_base[cell_id] = b'{"base":' + _serialiser(occupation) + b','
        return self._rues_de_base[cell_id]

    def octets_site(self, cell_id):
        """Sérialise une fois le site de la cellule, ses lots et son terrain ; None quand elle n'en a pas."""
        with self.verrou_base:
            if site_de(cell_id) is None:
                return None
            if cell_id not in self._sites:
                foyers = sum(m["foyers"] for m in base_de_cellule(self.world, cell_id)["maisons"])
                self._sites[cell_id] = _serialiser(document_du_site(cell_id, foyers))
            return self._sites[cell_id]

    def octets_occupation(self, etat, cell_id):
        """Assemble la base immuable et les comptes copiés à la publication."""
        with self.verrou_base:
            etat = self._du_monde_servi(etat)
            self._preparer_base(cell_id)
            return self._occupations_base[cell_id] + etat.occupations[cell_id][1:]

    def _du_monde_servi(self, etat: EtatPublie) -> EtatPublie:
        """Sous verrou_base : une lecture commencée avant une reprise ne mêle pas son état à la base du monde neuf."""
        return etat if etat.epoque == self._epoque else self.etat_publie

    def document_departs(self):
        """Lit les fiches actuelles et leur date sous le même verrou que les intentions."""
        _, vue, seigneuries, table, maisons = self.carte_figee()
        with self.verrou_tick:
            return {
                "tick": self.world.ticks_ecoules,
                "date": self.world.date_simulation,
                "departs": [_round_tree(_fiche_document(fiche_de_seigneurie(
                    s.id, self.world, seigneuries, table, maisons, vue=vue,
                ))) for s in sorted(seigneuries, key=lambda s: s.id)],
            }

    def document_jouables(self):
        """Les pays que le joueur peut prendre, au tick courant et sous le verrou du tick. Les tables, la vue
        des puissances et les noms sont ceux déjà lus ; la donnée des villes en 3D est lue une fois."""
        with self.verrou_tick:
            if self._villes_3d is None:
                self._villes_3d = charger_villes_3d()
            return {
                "tick": self.world.ticks_ecoules,
                "date": self.world.date_simulation,
                "jouables": maisons_jouables(self.world, self._sources_des_pays(), self._noms, self._villes_3d),
            }

    def octets_de_maison(self, etat, identifiant=None):
        """Sérialise une fiche ou la liste une fois par état, sans attendre le tick."""
        with self.verrou_maisons:
            if identifiant not in etat.octets_maisons:
                document = (liste_des_maisons(etat.maisons) if identifiant is None
                            else avec_les_sources(document_de_maison(etat.maisons, identifiant),
                                                  etat.maisons, etat.sources))
                etat.octets_maisons[identifiant] = _serialiser(document)
            return etat.octets_maisons[identifiant]

    def _sources_des_noms(self) -> tuple:
        """Les listes de noms, la table des puissances et la puissance de chaque cellule : ce que les noms
        lisent des données et de la carte, jamais des maîtres. Lues une fois par monde servi ; quand un
        lieu change de maître, seuls les noms se refont."""
        if self._sources_noms is None or self._sources_noms[0] is not self.world:
            self._sources_noms = (self.world, *sources_des_noms(self.world))
        return self._sources_noms[1:]

    def _sources_des_pays(self):
        """Les tables et la vue des puissances que lisent les pays, reprises des noms et lues une fois
        par monde servi : une prise ne refait que les pays."""
        if self._sources_pays is None or self._sources_pays[0] is not self.world:
            _listes, table, vue = self._sources_des_noms()
            self._sources_pays = (self.world, sources_des_pays(self.world, table=table, vue=vue))
        return self._sources_pays[1]

    def _places_des_lieux(self) -> dict:
        """Les places des lieux, recalculées seulement quand ce qui les pose change. Un monde chargé les
        ancre au chargement (`World.ancres_des_bourgs`) : une conquête ne les déplace pas et ne les fait pas
        recalculer. Sans ancres, le maître de chaque bourg les pose. Une vue, pas un état : la clé dit d'où
        elles viennent."""
        cle = origine_des_places(self.world)
        if self._places is None or self._places[0] != cle:
            self._places = (cle, places_du_monde(self.world))
        return self._places[1]

    def _paysage_du_tick(self, noms, cellules: dict, places: dict, date: dict) -> DocumentDiffere:
        """`/paysage` au tick publié, copié sans être calculé. La terre des cellules se lit une fois par monde, le bâti ne se
        relit que si un nom ou un siège change ; le reste naît à la première lecture."""
        if self._terres_du_paysage is None or self._terres_du_paysage[0] is not self.world:
            _listes, table, vue = self._sources_des_noms()
            self._terres_du_paysage = (self.world, _paysage.terres_du_monde(self.world, table, vue))
        lus = (noms, self.world.maisons)
        if self._bati is None or any(garde is not lu for garde, lu in zip(self._bati[0], lus)):
            self._bati = (lus, _paysage.bati_des_lieux(self.world, noms))
        return DocumentDiffere((self._terres_du_paysage[1], self._bati[1], cellules, places,
                                _paysage.etats_du_monde(self.world), self.world.ticks_ecoules, date,
                                _paysage.batis_du_monde(self.world)), _document_du_paysage)

    def _terres_du_tick(self, matiere: MatiereMaisons, noms, cellules: dict) -> TerresDifferees:
        """`/terres` au tick publié, copié sans être sérialisé. Les terres, les pays et le pays de chaque
        lieu ne se refont que si le maître d'un bourg, un suzerain ou les noms changent ; sinon leur
        document, et ses octets s'ils ont déjà été lus, passent au jour suivant. La date, le tick et les
        lieux copiés du jour (`cellules`, dont se comptent les habitants des pays) sont propres au jour."""
        cle = (bourgs_et_maitres(self.world), tuple((m.id, m.suzerain) for m in self.world.maisons),
               tuple((h["vassal"], h["suzerain"]) for h in self.world.hommages))
        gardees = self._terres
        if gardees is None or gardees[0] != cle or gardees[1] is not noms:
            document, des_lieux = terres_pays_et_lieux(self.world, matiere, self._sources_des_pays())
            gardees = self._terres = (cle, noms, DocumentDiffere(document), des_lieux,
                                      tuple(p["id"] for p in document["pays"]))
        _cle, _noms, corps, des_lieux, pays = gardees
        return TerresDifferees(corps, des_lieux, pays, cellules, matiere.date, matiere.tick)

    def _construire_etat(
        self,
        jours_par_seconde: float,
        duree_dernier_tick_ms: float,
    ) -> EtatPublie:
        """Construit tous les octets d'une photographie avant sa substitution."""
        numero_tick = self.world.ticks_ecoules
        bourgs = {cid: _bourg_du_lieu(cellule, numero_tick)
                  for cid, cellule in sorted(self.world.cells.items())}
        cellules = [
            _cellule_legere(self.world.cells[cell_id])
            for cell_id in sorted(self.world.cells)
        ]
        signature = self._signature_noms()
        if signature != self._empreinte_noms: self._noms = noms_depuis_monde(self.world, *self._sources_des_noms(), places=self._places_des_lieux()); self._empreinte_noms = signature
        noms = self._noms
        flux = flux_des_lieux(self.world)
        date = self.world.date_simulation
        places = self._places_des_lieux()
        # Tout ce qui se lit sur le monde vivant est copié ici. Les lieux s'ajoutent après l'arrondi,
        # comme dans la photographie, par la même fonction, à la première lecture de la cellule.
        documents_lieux = {}
        for cellule in cellules:
            cell_id = cellule["cell_id"]
            vivante = self.world.cells[cell_id]
            logement = logement_de(vivante, self.world.plans[cell_id])
            documents_lieux[cell_id] = (
                cellule
                | ({"logement": logement} if logement is not None else {})
                | {"foyers": _foyers_du_lieu(vivante), "noms": noms[cell_id], "tick": numero_tick, "date": date},
                _cellule_a_photographier(cell_id, vivante, places[cell_id]), places[cell_id], noms[cell_id],
            )
        lieux = OctetsDifferes(documents_lieux, _octets_du_lieu, flux)
        lieux_avec_bourg = OctetsDifferes(bourgs, _octets_du_bourg, lieux)
        document = {
            "tick": numero_tick,
            "date": date,
            "cell_count": len(cellules),
            "cells": cellules,
        }
        if self.world.maison_du_joueur is not None:
            document["maison_du_joueur"] = self.world.maison_du_joueur
        monde = _serialiser(document)
        chantiers = {}
        pertes = {}
        natures = ("rue", "parcelle", "batiment", "enceinte")
        for cle, observation in self.world.chantiers_du_jour.items():
            cell_id, *categorie, identifiant = cle
            nature = categorie[0] if categorie else "rue"
            chantiers.setdefault(cell_id, []).append(
                {"nature": nature, "identifiant": identifiant, **observation})
        for cle, kg in self.world.recolte_perdue_par_chantier.items():
            if kg <= 0:
                continue
            cell_id, *categorie, identifiant = cle
            nature = categorie[0] if categorie else "rue"
            pertes.setdefault(cell_id, []).append(
                {"nature": nature, "identifiant": identifiant, "recolte_perdue_kg": kg})
        for observations in chantiers.values():
            observations.sort(key=lambda e: (natures.index(e["nature"]), e["identifiant"]))
        for lignes in pertes.values():
            lignes.sort(key=lambda e: (natures.index(e["nature"]), e["identifiant"]))
        with self.verrou_base:
            rues_de_base = {cid: self._preparer_base(cid) for cid, plan in sorted(self.world.plans.items())
                            if plan.enceinte is not None}
        portes = {}
        for cell_id, rues in rues_de_base.items():
            plan = self.world.plans[cell_id]
            portes[cell_id] = portes_de_l_enceinte(plan.enceinte.contour, plan.rues, rues)
            controler_portes(plan.enceinte.contour, portes[cell_id], plan.rues, rues)
        de_province = documents_des_plans(self.world)
        documents_plans = {
            cell_id: (
                plan.to_dict()
                | ({"portes": portes[cell_id]} if cell_id in portes else {})
                | ({"batiments_de_province": de_province[cell_id]} if cell_id in de_province else {})
                | {"cell_id": cell_id, "rang": 0, "tick": numero_tick, "date": date}
                | ({"chantiers_du_jour": chantiers[cell_id]} if cell_id in chantiers else {})
                | ({"recolte_perdue_par_chantier": pertes[cell_id]} if cell_id in pertes else {})
            )
            for cell_id, plan in sorted(self.world.plans.items())
        }
        # Le préfixe de base se lit ici, sous verrou_base, comme avant : seul le plan est sérialisé plus tard.
        with self.verrou_base:
            plans = OctetsDifferes({cid: (self._bases.get(cid, b"{"), document)
                                    for cid, document in documents_plans.items()}, _octets_du_plan)
        documents_occupations = {}
        for cid, plan in sorted(self.world.plans.items()):
            logement = documents_lieux[cid][0].get("logement")
            reste = logement["loges"] if logement is not None else 0
            batiments = []
            for b in sorted((b for b in plan.batiments if b.nature == "maison" and not b.en_chantier), key=lambda b: b.identifiant):
                capacite = max(1, int(aire_du_contour(b.emprise) // _constantes.SURFACE_M2_PAR_FOYER_LOGE))
                loges = -1 if reste == -1 else min(capacite, reste)
                batiments.append(dict(identifiant=b.identifiant, capacite=capacite, loges=loges))
                reste = -1 if reste == -1 else reste - loges
            documents_occupations[cid] = dict(cell_id=cid, rang=0, tick=numero_tick, date=date,
                batiments=batiments, logement=logement)
        occupations = OctetsDifferes(documents_occupations)
        matiere = matiere_des_maisons(self.world, noms, places)
        retiennent = rencontres.batailles_qui_retiennent(self.world)
        copies = {cid: document[1] for cid, document in documents_lieux.items()}
        return EtatPublie(
            epoque=self._epoque,
            bataille=retiennent[0].identifiant if retiennent else None,
            monde=monde,
            lieux=lieux,
            lieux_avec_bourg=lieux_avec_bourg,
            plans=plans,
            occupations=occupations,
            maisons=matiere,
            octets_maisons={},
            sources=self._sources_des_pays(),
            tick=numero_tick,
            date=date,
            jours_par_seconde=jours_par_seconde,
            duree_dernier_tick_ms=duree_dernier_tick_ms,
            ia=DocumentDiffere((numero_tick, date, tuple(self.releve)), _document_de_l_ia) if self.ia else None,
            modificateurs=DocumentDiffere(
                (tuple(self.world.modificateurs), copies, tuple(self.world.maisons), numero_tick, date), _document_des_poses),
            # `document_servi_de_la_guerre` rend des copies : le monde vivant peut changer avant la lecture.
            guerres=DocumentDiffere(document_servi_de_la_guerre(self.world, places)),
            terres=self._terres_du_tick(matiere, noms, {cid: copie.lieux for cid, copie in copies.items()}),
            lieux_du_monde=DocumentDiffere((copies, numero_tick, date), _document_des_lieux),
            paysage=self._paysage_du_tick(noms, copies, places, date),
        )

    def publier_la_bataille(self, avant) -> None:
        """Après un geste ou un pas de bataille, sous le verrou du tick ; `avant` : les engagements d'avant, qu'un
        changement remplace. `/guerres` seul est republié ; quand un engagement se ferme, les habitants et les
        armées ont changé, et l'état entier se reconstruit au même tick, à la même vitesse."""
        if self.world.batailles is avant:
            return
        retiennent = rencontres.batailles_qui_retiennent(self.world)
        fermee = len(retiennent) < sum(e.bataille is not None for e in avant)
        with self.condition_vitesse:
            etat = self.etat_publie
            if fermee:
                self._pays_du_tick = (None, {})
                nouvel_etat = replace(self._construire_etat(etat.jours_par_seconde, etat.duree_dernier_tick_ms),
                                      duree_dernier_jour_ms=etat.duree_dernier_jour_ms)
            else:
                guerres = document_servi_de_la_guerre(self.world, self._places_des_lieux())
                nouvel_etat = replace(etat, guerres=DocumentDiffere(guerres),
                                      bataille=retiennent[0].identifiant if retiennent else None)
            self.etat_publie = nouvel_etat
            # L'horloge attendait peut-être la fin de la bataille.
            self.condition_vitesse.notify_all()

    def octets_de_la_bataille(self, identifiant, depuis=0):
        """`/bataille` : le document de la bataille, rejouée si elle est finie, sous le verrou du tick ; None sans
        bataille de ce numéro."""
        with self.verrou_tick:
            document = rencontres.document_de(self.world, identifiant, depuis, self._rejouees)
        return None if document is None else _serialiser(document)

    def avancer_la_bataille(self, identifiant, pas):
        """`/bataille/avancer` : `(statut, octets ou refus)` après au plus `pas` pas de la bataille en cours."""
        with self.verrou_tick:
            ouvert = rencontres.engagement(self.world, identifiant)
            if ouvert is None:
                return HTTPStatus.NOT_FOUND, f"bataille inconnue : reçu {identifiant!r}"
            if ouvert.etat != rencontres.EN_COURS:
                return HTTPStatus.CONFLICT, "cette bataille n'est pas en cours"
            avant = self.world.batailles
            document = rencontres.avancer(self.world, identifiant, pas)
            self.publier_la_bataille(avant)
        return HTTPStatus.OK, _serialiser(document)

    def octets_des_ordres(self, maison_id, cell_id=None):
        """`/guerres/ordres` : le devis des ordres de guerre de la maison, sous le verrou du tick, au tick publié."""
        with self.verrou_tick:
            if not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            if cell_id is not None and cell_id not in self.world.cells:
                raise KeyError(cell_id)
            return _serialiser(devis_des_ordres(self.world, maison_id, cell_id))

    def octets_de_la_paix(self, maison_id, cible_id, termes=None):
        """`/guerres/paix` : ce que vaudrait cette paix et pourquoi elle serait refusée, sous le verrou du tick."""
        with self.verrou_tick:
            connues = {m.id for m in self.world.maisons}
            for identifiant in (maison_id, cible_id):
                if identifiant not in connues:
                    raise MaisonInconnue(identifiant)
            return _serialiser(devis_de_la_paix(self.world, maison_id, cible_id, termes))

    def octets_de_la_cite(self, cell_id):
        """`/cite` : la ville dessinée de la cellule au tick publié, chantiers déposés compris ; None sans ville dessinée."""
        with self.verrou_tick:
            document = document_de_la_cite(self.world, cell_id)
        return None if document is None else _serialiser(document)

    def octets_des_metiers(self, cell_id):
        """`/cite/metiers` : les ateliers, la halle et les gens de métier de la ville au tick publié ; None sans ville dessinée."""
        with self.verrou_tick:
            document = document_des_metiers(self.world, cell_id)
        return None if document is None else _serialiser(document)

    def octets_du_livre(self, cell_id):
        """`/cite/livre` : les bras, la halle, le grain, les consignes et les derniers gestes des syndics ; None sans ville dessinée."""
        with self.verrou_tick:
            document = document_du_livre(self.world, cell_id, self.releve)
        return None if document is None else _serialiser(document)

    def octets_des_quartiers(self, cell_id):
        """`/cite/quartiers` : l'eau, la foule, la fièvre, le feu et les chemins de chaque maison ; None sans ville dessinée."""
        with self.verrou_tick:
            document = document_des_quartiers(self.world, cell_id)
        return None if document is None else _serialiser(document)

    def octets_du_devis(self, maison_id, cell_id, ouvrage, lot, usage):
        """`/cite/devis` : ce que coûterait ce chantier aujourd'hui et pourquoi il serait refusé, sous le verrou du tick."""
        with self.verrou_tick:
            if not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            return _serialiser(devis_de_la_cite(self.world, maison_id, cell_id, ouvrage, lot, usage))

    def octets_du_pays(self, maison_id):
        """`/pays` : le pays et ses jauges au tick courant, gardés jusqu'au tick suivant ou au prochain geste déposé, qui
        engage des points."""
        with self.verrou_tick:
            lu = (self.world.ticks_ecoules, list(self.world.intentions_en_attente))
            if self._pays_du_tick[0] != lu:
                self._pays_du_tick = (lu, {})
            garde = self._pays_du_tick[1]
            if maison_id not in garde:
                document = pays(self.world, maison_id)
                document["jauges"] = document_des_jauges(self.world, maison_id)
                cellules = {l["cell_id"] for l in document["lieux"] + document["lieux_des_vassaux"]}
                document["batiments"] = document_des_batiments(self.world, cellules)
                document["date"] = self.world.date_simulation
                garde[maison_id] = _serialiser(document)
            return garde[maison_id]

    def octets_de_la_province(self, cell_id, maison_id=None):
        """`/province` : la province, son grain, ses bâtiments et les gestes de la maison, sous le verrou du tick."""
        with self.verrou_tick:
            if maison_id is not None and not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            if cell_id not in self.world.cells:
                raise KeyError(cell_id)
            return _serialiser(document_de_la_province(self.world, cell_id, self._noms[cell_id], maison_id, self._noms))

    def octets_de_l_evenement(self, maison_id):
        """`/evenement` : l'événement en attente de la maison, lu sous le verrou du tick, au tick publié."""
        with self.verrou_tick:
            if not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            return _serialiser(document_de_l_evenement(self.world, maison_id, self._noms))

    def octets_du_tresor(self, maison_id):
        """`/tresor` : les pièces de la maison, ses comptes et ses choix, lus sous le verrou du tick, au tick publié."""
        with self.verrou_tick:
            if not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            return _serialiser(document_du_tresor(self.world, maison_id))

    def _lus_des_pages(self) -> dict:
        """Ce qu'une page lit de plus que le monde : les noms des lieux, ceux des pays et leurs écus."""
        sources = self._sources_des_pays()
        return {"noms": self._noms, "pays": noms_des_pays_tenus(self.world, sources), "ecus": pays_tenus(self.world, sources)}

    def octets_de_la_page(self, maison_id, nom, sujet=None):
        """`/page` : une page du pays de la maison, sous le verrou du tick, au tick publié. Lève `PageInconnue`."""
        with self.verrou_tick:
            if not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            return _serialiser(document_de_la_page(self.world, maison_id, nom, sujet, **self._lus_des_pages()))

    def octets_du_commerce(self, maison_id=None):
        """`/commerce` : ce qui passe sur chaque terre et chaque route, sous le verrou du tick, au tick publié."""
        with self.verrou_tick:
            if maison_id is not None and not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            return _serialiser(document_du_commerce(self.world, self._places_des_lieux(), self.world.date_simulation, maison_id))

    def octets_des_decisions(self, maison_id):
        """`/decisions` : ce que la maison doit trancher, sous le verrou du tick, au tick publié."""
        with self.verrou_tick:
            if not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            return _serialiser(document_des_decisions(self.world, maison_id, **self._lus_des_pages()))

    def octets_des_alertes(self, maison_id):
        """`/alertes` : ce qui réclame l'œil de la maison et les nouvelles de son année, sous le verrou du tick."""
        with self.verrou_tick:
            if not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            return _serialiser(document_des_alertes(self.world, maison_id, self._noms,
                                                    noms_des_pays_tenus(self.world, self._sources_des_pays())))

    def octets_du_registre(self, maison_id):
        """`/registre` : les terres, les vassaux et les chantiers de la maison, sous le verrou du tick."""
        with self.verrou_tick:
            if not any(m.id == maison_id for m in self.world.maisons):
                raise MaisonInconnue(maison_id)
            return _serialiser(document_du_registre(self.world, maison_id, self._noms,
                                                    noms_des_pays_tenus(self.world, self._sources_des_pays())))

    def octets_de_la_famille(self, chemin, seule):
        """`/famille`, `/famille/cour`, `/famille/partis`, `/famille/devis` et `/famille/personne` : qui vit dans une maison,
        au tick publié, sous le verrou du tick. `seule` : les paramètres de la route, déjà contrôlés."""
        with self.verrou_tick:
            lus = (self._noms, noms_des_pays_tenus(self.world, self._sources_des_pays()))
            if chemin == "/famille":
                return _serialiser(document_de_la_famille(self.world, seule["maison"], *lus))
            if chemin == "/famille/cour":
                return _serialiser(document_de_la_cour(self.world, seule["maison"], *lus))
            if chemin == "/famille/partis":
                return _serialiser(document_des_partis(self.world, seule["maison"], seule["personne"], *lus))
            if chemin == "/famille/devis":
                return _serialiser(document_du_devis(self.world, seule["maison"], seule["personne"], seule["parti"],
                                                     seule["dot"], *lus))
            return _serialiser(document_d_une_personne(self.world, seule["id"], *lus))

    def octets_du_temps(self, cell_id):
        """`/temps` : la saison et le temps qu'il fait dans une terre, sous le verrou du tick."""
        with self.verrou_tick:
            if cell_id not in self.world.cells:
                raise KeyError(cell_id)
            return _serialiser(document_du_temps(self.world, cell_id))

    def maisons_de_l_ia(self):
        """La liste des maisons de l'IA du monde servi, calculée une fois."""
        if self._maisons_ia is None or self._maisons_ia[0] is not self.world:
            self._maisons_ia = (self.world, toutes_les_maisons_de_l_ia(self.world))
        return self._maisons_ia[1]

    def jouer_un_tick(
        self,
        generation_attendue: int | None = None,
    ) -> EtatPublie | None:
        """Joue puis publie un tick, sans jamais bloquer les lecteurs. Tant qu'une bataille retient le jour, ne
        joue rien et rend l'état publié."""
        with self.verrou_tick:
            with self.condition_vitesse:
                if (
                    generation_attendue is not None
                    and generation_attendue != self._generation_vitesse
                ):
                    return None
                if rencontres.batailles_qui_retiennent(self.world):
                    return self.etat_publie
                self._tick_en_cours = True
            debut = time.perf_counter()
            try:
                # Le mois des jauges, avant l'IA, IA ou non (sim.jauges.avant_le_tick) ;
                # défait avec les intentions si l'IA échoue, pour ne pas compter le mois deux fois.
                jauges_avant = dict(getattr(self.world, "jauges", {}))
                modificateurs_avant = list(getattr(self.world, "modificateurs", []))
                evenements_avant = dict(getattr(self.world, "evenements", {}))
                avant_le_tick(self.world)
                if self.ia:
                    file_avant = list(self.world.intentions_en_attente)
                    longueur_releve = len(self.releve)
                    try:
                        jouer_ia(self.world, self.releve, self.maisons_de_l_ia())
                    except Exception as exc:
                        self.world.intentions_en_attente[:] = file_avant
                        del self.releve[longueur_releve:]
                        if hasattr(self.world, "jauges"):
                            self.world.jauges = jauges_avant
                            self.world.modificateurs = modificateurs_avant
                            self.world.evenements = evenements_avant
                        raise ErreurIA(f"ia : {exc}") from exc
                tick(self.world, self.rng, self.world.ticks_ecoules)
                duree_ms = (
                    time.perf_counter() - debut
                ) * MILLISECONDES_PAR_SECONDE
                with self.condition_vitesse:
                    vitesse = self.etat_publie.jours_par_seconde
                    nouvel_etat = self._construire_etat(vitesse, duree_ms)
                    # Le jour se mesure depuis le même début que le tick : il vaut au moins le tick.
                    nouvel_etat = replace(nouvel_etat, duree_dernier_jour_ms=(
                        time.perf_counter() - debut
                    ) * MILLISECONDES_PAR_SECONDE)
                    self.etat_publie = nouvel_etat
                self._sauver_seule_apres_le_jour()
                return nouvel_etat
            finally:
                with self.condition_vitesse:
                    self._tick_en_cours = False
                    self.condition_vitesse.notify_all()

    def _prendre_la_partie(self, identifiant, nom, automatique) -> tuple:
        """Sous verrou_tick : l'état du monde et du service en un pickle, et sa fiche."""
        capture = sauvegarde.capturer(self.world, {
            "rng": self.rng, "releve": self.releve, "ia": self.ia,
            "jours_par_seconde": self.etat_publie.jours_par_seconde, "partie": self.partie,
        })
        joueur = self.world.maison_du_joueur
        maison = next((m for m in self.world.maisons if m.id == joueur), None)
        return capture, {
            "id": identifiant, "nom": nom, "automatique": automatique, "partie": self.partie,
            "tick": self.world.ticks_ecoules, "date": self.world.date_simulation,
            "maison": None if maison is None else {"id": joueur, "nom": _nom_de_maison(self.etat_publie.maisons, maison)},
            "graine": self.world.graine, "ia": self.ia, "jours_par_seconde": self.etat_publie.jours_par_seconde,
            "ecrite_le": maintenant(),
        }

    def sauver_la_partie(self, nom) -> dict:
        """Écrit la partie sous ce nom et rend sa fiche, le fichier durable. Le jour n'est retenu que le temps de la
        capture : la compression et l'écriture se font hors du verrou."""
        nom = nom_valide(nom)
        identifiant = identifiant_de(nom)
        with self.verrou_tick:
            capture, fiche = self._prendre_la_partie(identifiant, nom, False)
        octets = sauvegarde.emballer(capture, fiche)
        self.parties.ecrire(identifiant, octets)
        return fiche_servie(identifiant, fiche, len(octets))

    def reprendre_la_partie(self, identifiant, jours_par_seconde=None) -> tuple:
        """`(fiche, état publié)` d'une partie reprise, à sa vitesse sauvée sauf `jours_par_seconde`. Un refus laisse
        la partie en cours telle qu'elle était. La lecture et la relecture se font hors des verrous : la carte et ses
        dérivés viennent du monde servi."""
        octets = self.parties.lire(identifiant)
        monde, service = sauvegarde.relire(octets, socle=self.world)
        fiche = sauvegarde.lire_entete(io.BytesIO(octets), len(octets))["fiche"]
        try:
            rng, releve, ia, vitesse, partie = (
                service[nom] for nom in ("rng", "releve", "ia", "jours_par_seconde", "partie"))
            vitesse = _lire_vitesse(vitesse)
        except (KeyError, ValueError) as erreur:
            raise sauvegarde.PartieIllisible(_PARTIE_ABIMEE) from erreur
        if not (isinstance(rng, random.Random) and isinstance(releve, list) and isinstance(ia, bool)
                and est_une_marque(partie)):
            raise sauvegarde.PartieIllisible(_PARTIE_ABIMEE)
        with self.verrou_tick:
            with self.condition_vitesse, self.verrou_base:
                avant = {nom: getattr(self, nom) for nom in (*self._lus_du_monde, *_REPRIS)}
                try:
                    if monde.ancres_des_bourgs != self.world.ancres_des_bourgs:
                        self._carte_figee = self._formes_figees = None
                    self.world, self.rng, self.releve, self.ia, self.partie = monde, rng, releve, ia, partie
                    self._epoque += 1
                    self._relire_le_monde()
                    etat = self._construire_etat(vitesse if jours_par_seconde is None else jours_par_seconde, -1)
                except Exception as erreur:
                    for nom, valeur in avant.items():
                        setattr(self, nom, valeur)
                    raise sauvegarde.PartieIllisible(_PARTIE_IMPOSSIBLE) from erreur
                self.etat_publie = etat
                self._sauvee_au_tick = monde.ticks_ecoules
                self._generation_vitesse += 1
                self.condition_vitesse.notify_all()
        # L'ancien monde n'est plus tenu. Figé hors du ramasse-miettes, il ne se rendrait jamais, et le neuf, non
        # figé, ralentirait chaque passe.
        del avant
        if gc.get_freeze_count() > _FIGES_D_ORIGINE:
            gc.unfreeze()
            regler_le_ramasse_miettes()
        return fiche_servie(identifiant, fiche, len(octets)), etat

    def liste_des_parties(self) -> dict:
        return {
            "parties": self.parties.lister(),
            "automatique": {
                "active": self.sauver_seul, "tous_les_jours": JOURS_ENTRE_DEUX_SAUVEGARDES,
                "tick": self._derniere_automatique, "erreur": self._erreur_automatique,
            },
        }

    def _sauver_seule_apres_le_jour(self) -> None:
        """La sauvegarde automatique, sous verrou_tick, après la publication : seule la capture retient le jour,
        l'écriture a son fil. Rien ici n'arrête le temps ; un échec se réessaie un mois plus tard."""
        if (not self.sauver_seul or self.parties is None or self._arret_horloge
                or self.world.maison_du_joueur is None
                or self.world.ticks_ecoules - self._sauvee_au_tick < JOURS_ENTRE_DEUX_SAUVEGARDES
                # L'écriture d'avant n'est pas finie : au jour suivant.
                or (self._ecriture is not None and self._ecriture.is_alive())):
            return
        self._sauvee_au_tick = self.world.ticks_ecoules
        try:
            capture, fiche = self._prendre_la_partie(None, NOM_DES_AUTOMATIQUES, True)
            self._ecriture = threading.Thread(
                target=self._ecrire_automatique, args=(capture, fiche), name="sauvegarde-automatique", daemon=True)
            self._ecriture.start()
        except Exception as erreur:
            self._dire_l_echec(erreur)

    def _ecrire_automatique(self, capture, fiche) -> None:
        try:
            fiche["id"] = self.parties.prochaine_automatique(fiche["partie"])
            self.parties.ecrire(fiche["id"], sauvegarde.emballer(capture, fiche))
        except Exception as erreur:
            self._dire_l_echec(erreur)
        else:
            self._derniere_automatique = fiche["tick"]
            self._erreur_automatique = None

    def _dire_l_echec(self, erreur) -> None:
        cause = erreur.strerror if isinstance(erreur, OSError) and erreur.strerror else erreur
        self._erreur_automatique = f"La sauvegarde automatique n'a pas pu s'écrire : {cause}"
        print(self._erreur_automatique, file=sys.stderr, flush=True)

    def changer_vitesse(self, jours_par_seconde: float) -> EtatPublie:
        """Laisse finir le tick commencé, publie la vitesse et réveille l'horloge."""
        with self.condition_vitesse:
            self.etat_publie = replace(
                self.etat_publie,
                jours_par_seconde=jours_par_seconde,
            )
            self._generation_vitesse += 1
            self.condition_vitesse.notify_all()
            while self._tick_en_cours:
                self.condition_vitesse.wait()
            return self.etat_publie

    def _faire_avancer_horloge(self) -> None:
        """Cadence les ticks sur des échéances absolues, sans rafale de retard."""
        generation = -1
        echeance = time.monotonic()
        while True:
            with self.condition_vitesse:
                while True:
                    if self._arret_horloge:
                        return
                    vitesse = self.etat_publie.jours_par_seconde
                    if generation != self._generation_vitesse:
                        generation = self._generation_vitesse
                        echeance = time.monotonic()
                    # Une bataille qui retient le jour : `publier_la_bataille` réveille à sa fin.
                    if vitesse == 0 or self.etat_publie.bataille is not None:
                        self.condition_vitesse.wait()
                        continue
                    attente = echeance - time.monotonic()
                    if attente > 0:
                        self.condition_vitesse.wait(timeout=attente)
                        continue
                    break

            try:
                etat = self.jouer_un_tick(generation_attendue=generation)
            except ErreurIA as exc:
                self.changer_vitesse(0)
                print(str(exc), file=sys.stderr, flush=True)
                continue
            if etat is None:
                continue

            with self.condition_vitesse:
                if generation != self._generation_vitesse:
                    continue
                echeance = prochaine_echeance(echeance, 1 / vitesse, time.monotonic())

    def server_close(self) -> None:
        """Réveille le fil démon afin qu'il puisse finir proprement, et laisse finir une sauvegarde qui s'écrit."""
        with self.condition_vitesse:
            self._arret_horloge = True
            self.condition_vitesse.notify_all()
        # Le jour en cours lance peut-être la sienne : on le laisse finir avant de la chercher.
        if self.verrou_tick.acquire(timeout=DELAI_DE_LA_DERNIERE_ECRITURE_S):
            self.verrou_tick.release()
        if self._ecriture is not None and self._ecriture.is_alive():
            self._ecriture.join(DELAI_DE_LA_DERNIERE_ECRITURE_S)
        super().server_close()


class RequetesMonde(BaseHTTPRequestHandler):
    """Routes JSON du regard local sur la simulation."""

    server: ServeurMonde

    def log_message(self, format: str, *args) -> None:
        """Le protocole n'écrit rien sur stdout après sa ligne de disponibilité."""

    def _repondre_octets(self, statut: HTTPStatus, corps: bytes) -> None:
        self.send_response(statut)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def _repondre(self, statut: HTTPStatus, document: dict) -> None:
        self._repondre_octets(statut, _serialiser(document))

    def _refuser(self, statut: HTTPStatus, message: str) -> None:
        self._repondre(statut, {"erreur": message})

    def _document_horloge(self, etat: EtatPublie) -> dict:
        return {
            "tick": etat.tick,
            "date": etat.date,
            "jours_par_seconde": etat.jours_par_seconde,
            "duree_dernier_tick_ms": etat.duree_dernier_tick_ms,
            "duree_dernier_jour_ms": etat.duree_dernier_jour_ms,
            "budget_tick_ms": BUDGET_TICK_MS,
            "bataille": etat.bataille,
        }

    def _repondre_aux_parties(self, cible) -> None:
        """`/parties` : lister, sauver, reprendre et effacer les parties du joueur."""
        serveur = self.server
        if serveur.parties is None:
            self._refuser(HTTPStatus.NOT_FOUND, "ce service ne garde aucune partie : lancer le service du jeu")
            return
        requete = parse_qs(cible.query, keep_blank_values=True)
        seule = {cle: valeurs[0] for cle, valeurs in requete.items() if len(valeurs) == 1}
        voulu = {"/parties/sauver": "nom", "/parties/reprendre": "id", "/parties/effacer": "id"}.get(cible.path)
        if voulu is not None and voulu not in seule:
            self._refuser(HTTPStatus.BAD_REQUEST,
                          f"paramètre {voulu} invalide : reçu {requete.get(voulu)!r}, attendu une seule valeur")
            return
        try:
            if cible.path == "/parties":
                self._repondre(HTTPStatus.OK, serveur.liste_des_parties())
            elif cible.path == "/parties/sauver":
                self._repondre(HTTPStatus.OK, {"partie": serveur.sauver_la_partie(seule["nom"])})
            elif cible.path == "/parties/effacer":
                serveur.parties.effacer(seule["id"])
                self._repondre(HTTPStatus.OK, {"efface": seule["id"]})
            else:
                vitesse = None
                if "jours_par_seconde" in requete:
                    try:
                        vitesse = _lire_vitesse(seule.get("jours_par_seconde", requete["jours_par_seconde"]))
                    except ValueError as exc:
                        self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                        return
                fiche, etat = serveur.reprendre_la_partie(seule["id"], vitesse)
                self._repondre(HTTPStatus.OK, {"partie": fiche, "horloge": self._document_horloge(etat)})
        except NomInvalide as exc:
            self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
        except PartieInconnue:
            self._refuser(HTTPStatus.NOT_FOUND, f"partie inconnue : reçu {seule.get('id')!r}")
        except sauvegarde.PartieIllisible as exc:
            self._refuser(HTTPStatus.CONFLICT, str(exc))
        except sauvegarde.NonSauvable as exc:
            self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, f"la partie ne se sauve pas : {exc}")
        except OSError as exc:
            self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR,
                          f"le dossier des parties ne répond pas : {exc.strerror or exc}")

    def do_GET(self) -> None:
        cible = urlsplit(self.path)
        etat = self.server.etat_publie
        if cible.path == "/parties":
            self._repondre_aux_parties(cible)
            return
        if cible.path in ("/maisons", "/maison"):
            identifiant = None
            if cible.path == "/maison":
                valeurs = parse_qs(cible.query, keep_blank_values=True).get("id")
                recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
                if not isinstance(recue, str) or not recue:
                    self._refuser(HTTPStatus.BAD_REQUEST,
                                  f"paramètre id invalide : reçu {recue!r}, attendu un identifiant de maison")
                    return
                identifiant = recue
            try:
                corps = self.server.octets_de_maison(etat, identifiant)
            except MaisonInconnue:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {identifiant!r}")
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path in ("/carte", "/departs"):
            try:
                corps = (self.server.carte_figee()[0] if cible.path == "/carte"
                         else _serialiser(self.server.document_departs()))
            except (ValueError, SnapshotExportError, PuissanceInvalide, SeigneurieInconnue) as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/formes":
            # Les contours des cellules et des lieux, figés : calculés à la première lecture seulement.
            try:
                corps = self.server.formes_figees()
            except (FormesInvalides, ValueError) as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/atlas":
            # Les noms des fleuves, des mers, des régions et des sièges, figés : calculés à la première lecture.
            try:
                corps = self.server.atlas_figee()
            except (ValueError, OSError) as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/armes":
            # Les armes des pays, figées : lues à la première lecture.
            try:
                corps = self.server.armes_figees()
            except (ValueError, OSError) as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/jouables":
            self._repondre_octets(HTTPStatus.OK, _serialiser(self.server.document_jouables()))
            return
        if cible.path == "/pays":
            # Le pays d'un seul tenant et ses jauges, lus sur le monde sous le verrou du
            # tick : au tick publié, jamais pendant qu'il se joue.
            valeurs = parse_qs(cible.query, keep_blank_values=True).get("maison")
            recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
            if not isinstance(recue, str) or not recue:
                self._refuser(HTTPStatus.BAD_REQUEST,
                              f"paramètre maison invalide : reçu {recue!r}, attendu un identifiant de maison")
                return
            try:
                corps = self.server.octets_du_pays(recue)
            except PaysInconnu:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {recue!r}")
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/province":
            # La province d'un seul tenant, et ce que la maison peut y faire, au tick du monde.
            valeurs = parse_qs(cible.query, keep_blank_values=True).get("maison")
            recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
            if recue is not None and (not isinstance(recue, str) or not recue):
                self._refuser(HTTPStatus.BAD_REQUEST,
                              f"paramètre maison invalide : reçu {recue!r}, attendu un identifiant de maison")
                return
            try:
                cell_id = _parametre_entier(cible.query, "cell")
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            try:
                corps = self.server.octets_de_la_province(cell_id, recue)
            except MaisonInconnue:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {recue!r}")
                return
            except KeyError:
                self._refuser(HTTPStatus.NOT_FOUND, f"cell inconnu : reçu {cell_id!r}")
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/evenement":
            # L'événement à choix de la maison, ses prix et ses refus, au tick publié.
            valeurs = parse_qs(cible.query, keep_blank_values=True).get("maison")
            recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
            if not isinstance(recue, str) or not recue:
                self._refuser(HTTPStatus.BAD_REQUEST,
                              f"paramètre maison invalide : reçu {recue!r}, attendu un identifiant de maison")
                return
            try:
                corps = self.server.octets_de_l_evenement(recue)
            except MaisonInconnue:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {recue!r}")
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/page":
            # Une page du pays, telle que l'écran la dessine : `nom` la choisit, `sujet` dit de qui elle parle.
            requete = parse_qs(cible.query, keep_blank_values=True)
            seule = {cle: requete[cle][0] for cle in ("maison", "nom", "sujet") if len(requete.get(cle, ())) == 1 and requete[cle][0]}
            if not {"maison", "nom"} <= set(seule) or set(requete) - set(seule):
                self._refuser(HTTPStatus.BAD_REQUEST, f"paramètres invalides : reçu {requete!r}, attendu maison, nom et, "
                                                      "pour la page qui en a un, sujet, une fois chacun")
                return
            try:
                corps = self.server.octets_de_la_page(seule["maison"], seule["nom"], seule.get("sujet"))
            except MaisonInconnue:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {seule['maison']!r}")
                return
            except PageInconnue as exc:
                self._refuser(HTTPStatus.NOT_FOUND, str(exc))
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path in ("/alertes", "/registre", "/tresor", "/decisions"):
            # Ce qui réclame l'œil de la maison et les nouvelles de son année ; ses terres, ses vassaux et ses
            # chantiers ; ses pièces et ses comptes ; ou ce qu'elle doit trancher. Au tick du monde.
            valeurs = parse_qs(cible.query, keep_blank_values=True).get("maison")
            recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
            if not isinstance(recue, str) or not recue:
                self._refuser(HTTPStatus.BAD_REQUEST,
                              f"paramètre maison invalide : reçu {recue!r}, attendu un identifiant de maison")
                return
            try:
                corps = {"/alertes": self.server.octets_des_alertes, "/registre": self.server.octets_du_registre,
                         "/tresor": self.server.octets_du_tresor,
                         "/decisions": self.server.octets_des_decisions}[cible.path](recue)
            except MaisonInconnue:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {recue!r}")
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        voulus = {"/famille": ("maison",), "/famille/cour": ("maison",), "/famille/partis": ("maison", "personne"),
                  "/famille/personne": ("id",), "/famille/devis": ("maison", "personne", "parti")}
        if cible.path in voulus:
            requete = parse_qs(cible.query, keep_blank_values=True)
            seule = {}
            for nom in voulus[cible.path]:
                valeurs = requete.get(nom)
                recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
                if not isinstance(recue, str) or not recue:
                    attendu = "un identifiant de maison" if nom == "maison" else "un identifiant de personne"
                    self._refuser(HTTPStatus.BAD_REQUEST,
                                  f"paramètre {nom} invalide : reçu {recue!r}, attendu {attendu}")
                    return
                seule[nom] = recue
            if cible.path == "/famille/devis":
                try:
                    seule["dot"] = _dot_de_la_requete(requete)
                except ValueError as exc:
                    self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                    return
            try:
                corps = self.server.octets_de_la_famille(cible.path, seule)
            except MaisonInconnue:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {seule['maison']!r}")
                return
            except PersonneInconnue as exc:
                self._refuser(HTTPStatus.NOT_FOUND, f"personne inconnue : reçu {exc.args[0]!r}")
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/temps":
            # La saison, le temps du jour et les mois d'une terre, au tick du monde.
            try:
                cell_id = _parametre_entier(cible.query, "cell")
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            try:
                corps = self.server.octets_du_temps(cell_id)
            except KeyError:
                self._refuser(HTTPStatus.NOT_FOUND, f"cell inconnu : reçu {cell_id!r}")
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/commerce":
            # Les marchandises qui passent, terre par terre et route par route ; avec une maison, celles qui lui paient un péage.
            valeurs = parse_qs(cible.query, keep_blank_values=True).get("maison")
            recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
            if recue is not None and (not isinstance(recue, str) or not recue):
                self._refuser(HTTPStatus.BAD_REQUEST,
                              f"paramètre maison invalide : reçu {recue!r}, attendu un identifiant de maison")
                return
            try:
                corps = self.server.octets_du_commerce(recue)
            except MaisonInconnue:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {recue!r}")
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/modificateurs":
            # L'infobulle : chaque pose, et le détail de chaque lieu touché, au tick publié.
            self._repondre_octets(HTTPStatus.OK, etat.modificateurs.octets())
            return
        if cible.path == "/guerres":
            # Les guerres, les armées et les prises du tick publié ; leurs octets naissent à la première lecture.
            self._repondre_octets(HTTPStatus.OK, etat.guerres.octets())
            return
        if cible.path == "/bataille":
            # Le champ, les camps, les troupes et les pas d'une bataille ; `depuis=K` : les pas après K.
            try:
                identifiant = _parametre_entier(cible.query, "id", minimum=0)
                depuis = (_parametre_entier(cible.query, "depuis", minimum=0)
                          if "depuis" in parse_qs(cible.query, keep_blank_values=True) else 0)
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            corps = self.server.octets_de_la_bataille(identifiant, depuis)
            if corps is None:
                self._refuser(HTTPStatus.NOT_FOUND, f"aucune bataille livrée de ce numéro : reçu {identifiant!r}")
            else:
                self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/terres":
            # Le maître du bourg de chaque terre et son pays, au tick publié ; leurs octets naissent à la première lecture.
            self._repondre_octets(HTTPStatus.OK, etat.terres.octets())
            return
        if cible.path == "/lieux":
            # Les habitants, la surface et la réserve en jours de tous les lieux, au tick publié ; leurs octets naissent à la première lecture.
            self._repondre_octets(HTTPStatus.OK, etat.lieux_du_monde.octets())
            return
        if cible.path == "/paysage":
            # Ce qui couvre la terre de tous les lieux et ce qui y est bâti, au tick publié ; leurs octets naissent à la première lecture.
            self._repondre_octets(HTTPStatus.OK, etat.paysage.octets())
            return
        if cible.path == "/guerres/ordres":
            # Le devis des ordres de guerre de la maison : leur prix et leur refus d'avance, au tick du monde.
            requete = parse_qs(cible.query, keep_blank_values=True)
            valeurs = requete.get("maison")
            recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
            if not isinstance(recue, str) or not recue:
                self._refuser(HTTPStatus.BAD_REQUEST,
                              f"paramètre maison invalide : reçu {recue!r}, attendu un identifiant de maison")
                return
            cell_id = None
            if "cell" in requete:
                try:
                    cell_id = _parametre_entier(cible.query, "cell")
                except ValueError as exc:
                    self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                    return
            try:
                corps = self.server.octets_des_ordres(recue, cell_id)
            except MaisonInconnue:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {recue!r}")
                return
            except KeyError:
                self._refuser(HTTPStatus.NOT_FOUND, f"cell inconnu : reçu {cell_id!r}")
                return
            except GuerreInvalide as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/guerres/paix":
            # Une paix à l'essai : son refus et ce qu'elle pèse pour chacun, au tick du monde.
            requete = parse_qs(cible.query, keep_blank_values=True)
            recues = {}
            for nom in ("maison", "cible"):
                valeurs = requete.get(nom)
                recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
                if not isinstance(recue, str) or not recue:
                    self._refuser(HTTPStatus.BAD_REQUEST,
                                  f"paramètre {nom} invalide : reçu {recue!r}, attendu un identifiant de maison")
                    return
                recues[nom] = recue
            termes = None
            if "termes" in requete:
                try:
                    # Deux fois `termes` ne fait pas un JSON : la liste reçue se refuse comme lui.
                    (brut,) = requete["termes"]
                    termes = json.loads(brut)
                    if termes is None:
                        raise ValueError("termes nuls")
                except ValueError:
                    self._refuser(HTTPStatus.BAD_REQUEST,
                                  f"paramètre termes invalide : reçu {requete['termes']!r}, attendu un JSON")
                    return
            try:
                corps = self.server.octets_de_la_paix(recues["maison"], recues["cible"], termes)
            except MaisonInconnue as exc:
                self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {exc.args[0]!r}")
                return
            except GuerreInvalide as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path == "/ia":
            if etat.ia is None:
                self._refuser(HTTPStatus.NOT_FOUND, "ia désactivée : lancer le service avec --ia")
            else:
                self._repondre_octets(HTTPStatus.OK, etat.ia.octets())
            return
        if cible.path == "/site":
            try:
                cell_id = _parametre_entier(cible.query, "cell")
                corps = self.server.octets_site(cell_id)
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            except BaseAbsente as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            if corps is None:
                self._refuser(HTTPStatus.NOT_FOUND, f"cellule sans site dessiné : reçu {cell_id!r}")
            else:
                self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path in ("/cite", "/cite/metiers", "/cite/livre", "/cite/quartiers", "/cite/devis"):
            # La ville dessinée d'aujourd'hui, ses métiers, son livre, ce que vaut son plan, ou le devis d'un de ses chantiers.
            requete = parse_qs(cible.query, keep_blank_values=True)
            seule = {cle: valeurs[0] for cle, valeurs in requete.items() if len(valeurs) == 1}
            try:
                cell_id = _parametre_entier(cible.query, "cell")
                lot = _parametre_entier(cible.query, "lot") if "lot" in requete else None
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            if cible.path != "/cite/devis":
                corps = {"/cite": self.server.octets_de_la_cite, "/cite/metiers": self.server.octets_des_metiers,
                         "/cite/livre": self.server.octets_du_livre, "/cite/quartiers": self.server.octets_des_quartiers}[cible.path](cell_id)
                if corps is None:
                    self._refuser(HTTPStatus.NOT_FOUND, f"cellule sans site dessiné : reçu {cell_id!r}")
                    return
            else:
                manque = next((cle for cle in ("maison", "ouvrage") if not seule.get(cle)), None)
                if manque is not None:
                    self._refuser(HTTPStatus.BAD_REQUEST, f"paramètre {manque} invalide : reçu {requete.get(manque)!r}, attendu un seul mot")
                    return
                try:
                    corps = self.server.octets_du_devis(seule["maison"], cell_id, seule["ouvrage"], lot, seule.get("usage"))
                except MaisonInconnue:
                    self._refuser(HTTPStatus.NOT_FOUND, f"maison inconnue : reçu {seule['maison']!r}")
                    return
            self._repondre_octets(HTTPStatus.OK, corps)
            return
        if cible.path in ("/lieu", "/plan", "/occupation"):
            try:
                cell_id = _parametre_entier(cible.query, "cell")
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            documents = etat.lieux if cible.path == "/lieu" else etat.plans
            if cible.path == "/lieu":
                bourg = parse_qs(cible.query, keep_blank_values=True).get("bourg")
                if bourg is not None:
                    if bourg != ["1"]:
                        self._refuser(HTTPStatus.BAD_REQUEST,
                                      f"paramètre bourg invalide : reçu {bourg!r}, attendu une seule valeur 1")
                        return
                    documents = etat.lieux_avec_bourg
            lieu = documents.get(cell_id)
            if lieu is None:
                self._refuser(
                    HTTPStatus.NOT_FOUND,
                    f"cell inconnu : reçu {cell_id!r}",
                )
                return
            if cible.path in ("/plan", "/occupation"):
                try:
                    lecture = self.server.octets_plan if cible.path == "/plan" else self.server.octets_occupation
                    lieu = lecture(etat, cell_id)
                except BaseAbsente as exc:
                    self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                    return
            self._repondre_octets(HTTPStatus.OK, lieu)
            return
        if cible.path == "/monde":
            self._repondre_octets(HTTPStatus.OK, etat.monde)
            return
        if cible.path == "/horloge":
            self._repondre(HTTPStatus.OK, self._document_horloge(etat))
            return
        self._refuser(HTTPStatus.NOT_FOUND, f"chemin inconnu : reçu {cible.path!r}")

    def _monter_ville_dense(self, cible) -> None:
        """Porte le bourg à HABITANTS_BOURG_VILLE_DENSE et sert une base sans îlots (épreuve de mesure)."""
        serveur = self.server
        with serveur.verrou_tick, serveur.condition_vitesse:
            etat = serveur.etat_publie
            if etat.jours_par_seconde != 0:
                self._refuser(HTTPStatus.CONFLICT, "l'horloge doit être à l'arrêt")
                return
            habitants = _constantes.HABITANTS_BOURG_VILLE_DENSE
            try:
                cell_id = _parametre_entier(cible.query, "cell")
                cellule = serveur.world.cells.get(cell_id)
                if cellule is None:
                    self._refuser(HTTPStatus.NOT_FOUND, f"cell inconnue : {cell_id}")
                    return
                _valider_epreuve(cellule)
                if cellule.population < habitants:
                    raise ValueError(
                        f"cellule {cell_id} : {cellule.population} habitants, il en faut {habitants}")
                if len(cellule.lieux) == 1:
                    raise ValueError("cellule à un seul lieu : aucun autre lieu pour le bourg")
                lieux = sorted(cellule.lieux, key=lambda lieu: lieu.rang)
                if lieux[0].population > habitants:
                    raise ValueError(
                        f"cellule {cell_id} : le bourg compte {lieux[0].population} habitants, "
                        f"plus que {habitants}")
                manque = habitants - lieux[0].population
                autres = [lieu.population for lieu in lieux[1:]]
                parts = partager(manque, autres) if manque else [0] * len(autres)
            except (ValueError, SnapshotExportError) as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            except (TypeError, AttributeError, OverflowError):
                self._refuser(HTTPStatus.BAD_REQUEST, "données des lieux ou alimentaires absentes ou invalides")
                return
            # La base se calcule avant toute écriture : une absence se déclare sans rien changer.
            try:
                base = base_dense_de_cellule(serveur.world, cell_id, _constantes.MAISONS_VILLE_DENSE)
            except BaseAbsente as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            occupation = [dict(rang=i, foyers=m["foyers"]) for i, m in enumerate(base["maisons"])]
            # Ni migration ni flux : seules les populations des lieux changent.
            lieux[0].population = habitants
            for lieu, part in zip(lieux[1:], parts):
                lieu.population -= part
            with serveur.verrou_base:
                serveur._rues_de_base[cell_id] = base["rues"]
                serveur._bases[cell_id] = b'{"base":' + _serialiser(base) + b','
                serveur._occupations_base[cell_id] = b'{"base":' + _serialiser(occupation) + b','
            # L'ancien état porte dans ses plans les octets de la base de 1400 : il ne se sert plus.
            serveur.etat_publie = replace(serveur._construire_etat(
                etat.jours_par_seconde, etat.duree_dernier_tick_ms),
                duree_dernier_jour_ms=etat.duree_dernier_jour_ms)
            self._repondre(HTTPStatus.OK, dict(cell_id=cell_id, tick=serveur.etat_publie.tick))

    def _monter_la_guerre(self, cible) -> None:
        """Met deux armées face à face, ou pose un siège (`sim/montages.py`), et sert ce qui a été monté."""
        serveur = self.server
        with serveur.verrou_tick, serveur.condition_vitesse:
            etat = serveur.etat_publie
            if etat.jours_par_seconde != 0:
                self._refuser(HTTPStatus.CONFLICT, "l'horloge doit être à l'arrêt")
                return
            demande = parse_qs(cible.query)
            try:
                options = {"ennemie": demande["ennemie"][0] if "ennemie" in demande else None}
                if "cell" in demande:
                    options["cell_id"] = _parametre_entier(cible.query, "cell")
                if "role" in demande:
                    options["role"] = demande["role"][0]
                    if options["role"] not in montages.ROLES:
                        raise ValueError(f"role invalide : {options['role']!r}, attendu {' ou '.join(montages.ROLES)}")
                if cible.path == "/epreuve/bataille":
                    monter = montages.monter_une_bataille
                    combien = [_parametre_entier(cible.query, nom, 1) for nom in ("hommes", "adversaires")]
                else:
                    monter = montages.monter_un_siege
                    combien = [_parametre_entier(cible.query, nom, 1) for nom in ("assaillants", "jours")]
                    if "defenseurs" in demande:
                        options["defenseurs"] = _parametre_entier(cible.query, "defenseurs", 1)
                fait = monter(serveur.world, *combien, **options)
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            serveur.etat_publie = replace(serveur._construire_etat(
                etat.jours_par_seconde, etat.duree_dernier_tick_ms),
                duree_dernier_jour_ms=etat.duree_dernier_jour_ms)
            self._repondre(HTTPStatus.OK, dict(fait, tick=serveur.etat_publie.tick))

    def do_POST(self) -> None:
        cible = urlsplit(self.path)
        if cible.path in ("/parties/sauver", "/parties/reprendre", "/parties/effacer"):
            self._repondre_aux_parties(cible)
            return
        if cible.path in ("/epreuve/bataille", "/epreuve/siege") and self.server.epreuve:
            self._monter_la_guerre(cible)
            return
        if cible.path == "/epreuve/ville-dense" and self.server.epreuve:
            self._monter_ville_dense(cible)
            return
        if cible.path in ("/epreuve/vider-panier", "/epreuve/vider-bourg") and self.server.epreuve:
            vider_bourg = cible.path == "/epreuve/vider-bourg"
            with self.server.verrou_tick, self.server.condition_vitesse:
                etat = self.server.etat_publie
                if etat.jours_par_seconde != 0:
                    self._refuser(HTTPStatus.CONFLICT, "l'horloge doit être à l'arrêt")
                    return
                try:
                    cell_id = _parametre_entier(cible.query, "cell")
                    cellule = self.server.world.cells.get(cell_id)
                    if cellule is None:
                        self._refuser(HTTPStatus.NOT_FOUND, f"cell inconnue : {cell_id}")
                        return
                    _valider_epreuve(cellule)
                    if vider_bourg:
                        if len(cellule.lieux) == 1:
                            raise ValueError("cellule à un seul lieu : aucun autre lieu pour le bourg")
                        lieux = sorted(cellule.lieux, key=lambda lieu: lieu.rang)
                        parts = partager(lieux[0].population, surfaces_des_lieux(cell_id, cellule.area_km2)[1:])
                except (ValueError, SnapshotExportError) as exc:
                    self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                    return
                except (TypeError, AttributeError, OverflowError):
                    self._refuser(HTTPStatus.BAD_REQUEST, "données des lieux ou alimentaires absentes ou invalides")
                    return
                if vider_bourg:
                    # Ni migration ni flux : seules les populations des lieux changent.
                    lieux[0].population = 0
                    for lieu, part in zip(lieux[1:], parts):
                        lieu.population += part
                else:
                    # Montage jetable : vider aussi les champs empêche leur secours immédiat.
                    for entite in [cellule, *cellule.lieux]:
                        ecrire_stock_marchandise(entite, _constantes.MARCHANDISE_NOURRITURE, 0)
                    penurie = engine._apply_consumption(cellule, self.server.world.carte)
                    engine._update_hunger(cellule, penurie)
                self.server.etat_publie = replace(self.server._construire_etat(
                    etat.jours_par_seconde, etat.duree_dernier_tick_ms),
                    duree_dernier_jour_ms=etat.duree_dernier_jour_ms)
                self._repondre(HTTPStatus.OK, dict(cell_id=cell_id, tick=self.server.etat_publie.tick))
            return
        if cible.path == "/tick":
            try:
                nombre = _parametre_entier(cible.query, "n", minimum=1)
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            etat = self.server.etat_publie
            try:
                for _ in range(nombre):
                    etat = self.server.jouer_un_tick()
                    if etat.bataille is not None:
                        break
            except ErreurIA as exc:
                self._refuser(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
                return
            self._repondre(
                HTTPStatus.OK,
                {"tick": etat.tick, "date": etat.date, "bataille": etat.bataille},
            )
            return
        if cible.path == "/bataille/avancer":
            try:
                identifiant = _parametre_entier(cible.query, "id", minimum=0)
                pas = _parametre_entier(cible.query, "pas", minimum=1)
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            statut, corps = self.server.avancer_la_bataille(identifiant, pas)
            if statut == HTTPStatus.OK:
                self._repondre_octets(statut, corps)
            else:
                self._refuser(statut, corps)
            return
        if cible.path == "/vitesse":
            valeurs = parse_qs(cible.query, keep_blank_values=True).get(
                "jours_par_seconde"
            )
            recue = None if valeurs is None else valeurs if len(valeurs) != 1 else valeurs[0]
            try:
                vitesse = _lire_vitesse(recue)
            except ValueError as exc:
                self._refuser(HTTPStatus.BAD_REQUEST, str(exc))
                return
            etat = self.server.changer_vitesse(vitesse)
            self._repondre(HTTPStatus.OK, self._document_horloge(etat))
            return
        if cible.path == "/intention":
            def refuser(statut, raison):
                self._repondre(statut, {"acceptee": False, "erreur": raison})

            longueur_recue = self.headers.get("Content-Length")
            try:
                longueur = int(longueur_recue)
                if longueur < 0:
                    raise ValueError("longueur négative")
                corps = self.rfile.read(longueur)
                intention = json.loads(corps.decode("utf-8"))
            except (TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError):
                refuser(
                    HTTPStatus.BAD_REQUEST,
                    f"corps d'intention invalide : reçu {longueur_recue!r}",
                )
                return
            if not isinstance(intention, dict):
                refuser(
                    HTTPStatus.BAD_REQUEST,
                    f"corps d'intention invalide : reçu {intention!r}, attendu un objet JSON",
                )
                return
            try:
                with self.server.verrou_tick:
                    if intention.get("type") == TYPE_OUVRIR_GRENIER:
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant d'ouvrir le grenier")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur peut ouvrir son grenier")
                    if intention.get("type") == TYPE_REPONDRE_EVENEMENT:
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de répondre à un événement")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur répond à ses événements")
                    if intention.get("type") == TYPE_FIXER_PART:
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de fixer la part")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur peut fixer sa part")
                    if intention.get("type") in _TYPES_DE_GUERRE:
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de faire la guerre")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur fait ses guerres")
                    if intention.get("type") in TYPES_DE_BATAILLE:
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de livrer bataille")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur commande ses batailles")
                    if intention.get("type") in (TYPE_BATIR_DANS_UNE_PROVINCE, *TYPES_DE_LA_CITE):
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de bâtir")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur bâtit dans ses provinces")
                    if intention.get("type") == TYPE_FERMER_UNE_PROVINCE:
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de fermer une province")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur ferme ses provinces")
                    if intention.get("type") == TYPE_DONNER_UNE_CONSIGNE:
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de donner une consigne")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur donne des consignes à ses villes")
                    if intention.get("type") in (*GESTES_DE_LA_MAISONNEE, *GESTES_DE_LA_COUR):
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de mener sa maison")
                        if intention.get("maison") != joueur:
                            raise IntentionRefusee("maison interdite : seule la maison du joueur mène les siens")
                    if intention.get("type") in (TYPE_TRACER_ROUTE, TYPE_DECOUPER_PARCELLE, TYPE_POSER_BATIMENT, TYPE_TRACER_ENCEINTE):
                        joueur = self.server.world.maison_du_joueur
                        if joueur is None:
                            raise IntentionRefusee("départ non appliqué : choisir une terre avant de bâtir")
                        intention = dict(intention, maison=joueur)
                    avant = self.server.world.batailles
                    recevoir_intention(self.server.world, intention)
                    self.server.publier_la_bataille(avant)
                    etat = self.server.etat_publie
            except IntentionRefusee as exc:
                statut = (HTTPStatus.CONFLICT
                          if str(exc).startswith("départ déjà choisi :")
                          else HTTPStatus.BAD_REQUEST)
                refuser(statut, str(exc))
                return
            self._repondre(
                HTTPStatus.OK,
                {"acceptee": True, "appliquee_au_tick": etat.tick},
            )
            return
        self._refuser(HTTPStatus.NOT_FOUND, f"chemin inconnu : reçu {cible.path!r}")


def regler_le_ramasse_miettes() -> None:
    """Fige le monde chargé hors du ramasse-miettes : ses passes ne le reparcourent plus à chaque tick.

    Appelée par `main()` après avoir construit le serveur, jamais dans `ServeurMonde.__init__` : les tests
    construisent des centaines de serveurs, qui ne seraient plus jamais ramassés."""
    gc.collect()
    gc.freeze()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Service local du monde Forge")
    parser.add_argument("--seed", type=int, default=DEFAULT_SERVICE_SEED)
    parser.add_argument("--port", type=int, default=DEFAULT_SERVICE_PORT)
    parser.add_argument("--ia", action="store_true")
    parser.add_argument("--epreuve", action="store_true", help="monde d'épreuve jetable en mémoire")
    parser.add_argument(
        "--jours-par-seconde",
        type=_vitesse_cli,
        default=DEFAULT_JOURS_PAR_SECONDE,
    )
    parser.add_argument(
        "--travail-enceinte",
        type=_travail_enceinte_cli,
        default=None,
        metavar="J",
        help="journées par mètre d'enceinte, réservé à --epreuve",
    )
    parser.add_argument("--parties", metavar="DOSSIER", help="où garder les parties ; par défaut, le dossier du joueur")
    parser.add_argument("--sauver-seul", action="store_true",
                        help=f"sauvegarde automatique tous les {JOURS_ENTRE_DEUX_SAUVEGARDES} jours")
    brut = sys.argv[1:] if argv is None else list(argv)
    # argparse prendrait « -inf » pour une option : on colle la valeur à son option pour la nommer au refus.
    for i in range(len(brut) - 1):
        if brut[i] == "--travail-enceinte":
            brut[i] = f"--travail-enceinte={brut.pop(i + 1)}"
            break
    args = parser.parse_args(brut)
    if args.travail_enceinte is not None:
        if not args.epreuve:
            parser.error("--travail-enceinte n'existe qu'avec --epreuve")
        _constantes.TRAVAIL_ENCEINTE_JOURNEES_PAR_M = args.travail_enceinte
    serveur = ServeurMonde(
        (SERVICE_HOST, args.port),
        args.seed,
        args.jours_par_seconde,
        ia=args.ia,
        epreuve=args.epreuve,
        parties=Parties(args.parties or dossier_du_joueur()),
        sauver_seul=args.sauver_seul,
    )
    regler_le_ramasse_miettes()
    port_reel = serveur.server_address[1]
    print(f"service prêt sur {SERVICE_HOST}:{port_reel}", flush=True)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        serveur.server_close()


if __name__ == "__main__":
    main()
