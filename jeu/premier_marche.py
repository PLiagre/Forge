#!/usr/bin/env python3
"""Calcule les marchés du 1er janvier 1400 et les écrit dans `data/marches-1400.json`.

    cd jeu && PYTHONUTF8=1 py premier_marche.py

Un marché qui s'ouvre sans passé met des années à trouver son assiette : les stocks se font, les routes se dessinent. Ce
calcul les joue d'avance, le marché seul, avec les gens et les bourses du premier jour, puis écrit ce que chaque province
porte alors et ce que chaque route a vu passer le dernier mois. À rejouer après tout changement de `biens.toml`, de
`productions.toml`, de `terroirs.toml` ou de `negoce.toml` : `sim/tests/test_biens.py` refuse un premier jour qui n'est plus
l'assiette de ses règles.
"""
import json
import pathlib
import sys

from sim import biens, negoce
from sim import constants as constantes
from sim.world import World

# Huit ans, en mois entiers : le jour où la partie commence, chaque marché s'est tenu depuis un mois juste.
MOIS = 97


def jouer_le_marche_seul(monde, mois=MOIS) -> None:
    """Les jours du marché, sans rien d'autre du monde : à chaque mois, les bourses redeviennent celles du premier jour."""
    etat = monde.monnaie
    bourses = {cid: list(pieces) for cid, pieces in etat.bourses.items()}
    premier, jours = monde.ticks_ecoules, constantes.FENETRE_FLUX_TICKS
    for jour in range(mois * jours):
        if jour % jours == 0:
            etat.bourses = {cid: list(pieces) for cid, pieces in bourses.items()}
            etat.en_route = {}
        biens.avancer(monde)
        negoce.avancer(monde)
        monde.ticks_ecoules += 1
    monde.ticks_ecoules, etat.bourses, etat.en_route = premier, bourses, {}
    etat.en_orient = 0.0


def monde_sans_passe(graine=0) -> World:
    """Un monde chargé dont les marchés n'ont encore rien vécu."""
    du_fichier = biens.installer, negoce.installer
    biens.installer, negoce.installer = biens.installer_a_neuf, negoce.installer_a_neuf
    try:
        return World.charger(graine)
    finally:
        biens.installer, negoce.installer = du_fichier


def calculer() -> dict:
    """Le document du premier jour, d'après les données d'aujourd'hui."""
    monde = monde_sans_passe()
    jouer_le_marche_seul(monde)
    return {**biens.document_du_premier_jour(monde), "routes": negoce.document_des_trafics(monde)}


def ecrire(chemin=biens.CHEMIN_DU_PREMIER_JOUR) -> pathlib.Path:
    chemin.write_text(json.dumps(calculer(), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    return chemin


if __name__ == "__main__":
    if sys.argv[1:]:
        raise SystemExit(__doc__)
    print(ecrire())
