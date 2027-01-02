"""Les chemins d'eau des marchands : de port en port par la mer, et les fleuves qui portent bateau, tirés une fois de la carte figée.

    py 3d/local3d/carte/voies.py                     écrit jeu/data/voies-1400.json
    py 3d/local3d/carte/voies.py --planche <image>   dessine en plus les lignes de mer

La mer : une province que l'eau touche est un port quand assez de gens y vivent. Chaque port tient l'eau la plus proche de
lui ; deux ports dont les eaux se touchent se suivent le long de la côte, et une nef va de l'un à l'autre par le plus court
chemin. Une île ou une côte moins peuplée n'a qu'une ligne, vers son port le plus proche.

Les fleuves : deux provinces voisines que le même fleuve traverse se suivent au fil de l'eau, dès qu'il y est assez large pour
porter bateau. `PORTENT` dit, cours par cours, à partir de quelle largeur dessinée (`jeu/data/eaux-1400.json`) les bateliers
de 1400 le descendaient ; un cours qui n'y est pas ne porte que du bois flotté.
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

DEPOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(DEPOT / "jeu"))
from sim.engine import _topologie  # noqa: E402
from sim.projection import deprojeter_epsg3035, projeter_epsg3035  # noqa: E402
from sim.world import World  # noqa: E402

CARTE = DEPOT / "jeu" / "data" / "world-1400.json"
EAUX = DEPOT / "jeu" / "data" / "eaux-1400.json"
VOIES = DEPOT / "jeu" / "data" / "voies-1400.json"

PAS_M, MARGE_M = 5000.0, 60_000.0
KM = 1000.0
LONGITUDE_DU_LARGE = -13.5          # au-delà, l'océan n'a plus de route
MER_MIN_KM2 = 9000                  # une eau plus petite est un lac, sauf celles-ci :
GOLFES = ((38.2, 22.5), (52.75, 5.3), (56.9, 8.98))   # le golfe de Corinthe, le Zuiderzee et le Limfjord (latitude, longitude)
HABITANTS_D_UN_PORT = 8000
SORTIE_DU_PORT_KM = 5
PAS_DU_FLEUVE_M = 1500.0

# Le cours → la largeur dessinée, en décamètres, à partir de laquelle il porte bateau.
PORTENT = {
    "Rhône": 60, "Saône": 60, "Isère": 50, "Loire": 40, "Allier": 39, "Seine": 37, "Marne": 26, "Yonne": 20, "Somme": 22, "Garonne": 48,
    "Dordogne": 46, "Lot": 44, "Tarn": 26, "Charente": 27, "Vilaine": 36, "Meuse": 30, "Moselle": 39, "Escaut": 18, "Rhin": 66, "Main": 55,
    "Neckar": 55, "Weser": 33, "Aller": 17, "Elbe": 37, "Saale": 44, "Vltava": 46, "Oder": 49, "Warta": 30, "Noteć": 28, "Ems": 27,
    "Vistule": 53, "Bug": 39, "Narew": 41, "San": 28, "Niémen": 80, "Néris": 36, "Daugava": 50, "Velikaïa": 42, "Volkhov": 80, "Msta": 53,
    "Neva": 80, "Volga": 23, "Danube": 51, "Inn": 45, "Isar": 37, "Traun": 24, "Drave": 43, "Save": 56, "Tisza": 65, "Mureș": 53, "Váh": 41,
    "Dniepr": 45, "Pripiat": 53, "Desna": 56, "Dniestr": 44, "Pô": 73, "Tessin": 56, "Adda": 50, "Mincio": 34, "Oglio": 32, "Adige": 33,
    "Arno": 23, "Tibre": 36, "Èbre": 66, "Guadalquivir": 40, "Tage": 55, "Douro": 64, "Guadiana": 52, "Mondego": 29, "Tamise": 28,
    "Severn": 25, "Trent": 15, "Great Ouse": 18, "Aire": 26, "Shannon": 41, "Maritsa": 54, "Nil": 60, "Damiette": 60, "Rosette": 60,
}

FIDELITE = ("Niveau 1 : quelles provinces se joignent par la mer, et les grands fleuves qui portaient bateau en 1400. Niveau 2 : la "
            "longueur d'une ligne, mesurée sur une grille de 5 km, et l'endroit où chaque fleuve commence à porter.")


def _polygones(fiche) -> list:
    forme = fiche["geometry"]
    return forme["coordinates"] if forme["type"] == "MultiPolygon" else [forme["coordinates"]]


class Grille:
    """La carte en cases de 5 km : la province de chaque case, et la mer."""

    def __init__(self, fiches):
        sommets = [point for fiche in fiches for polygone in _polygones(fiche) for point in polygone[0]]
        self.x0, self.y1 = min(x for x, _y in sommets) - MARGE_M, max(y for _x, y in sommets) + MARGE_M
        self.large = int((max(x for x, _y in sommets) + MARGE_M - self.x0) / PAS_M)
        self.haut = int((self.y1 - min(y for _x, y in sommets) + MARGE_M) / PAS_M)
        image = Image.new("I", (self.large, self.haut), 0)
        trait = ImageDraw.Draw(image)
        for fiche in fiches:
            for polygone in _polygones(fiche):
                trait.polygon([((x - self.x0) / PAS_M, (self.y1 - y) / PAS_M) for x, y in polygone[0]], fill=fiche["cell_id"] + 1)
        self.terre = np.array(image)
        self.mer = self._la_mer([deprojeter_epsg3035(x, y) for x, y in sommets[::4]])

    def _la_mer(self, sommets) -> np.ndarray:
        sud, nord, est = min(s[0] for s in sommets), max(s[0] for s in sommets), max(s[1] for s in sommets)
        eau = self.terre == 0
        for j, i in zip(*np.nonzero(eau)):
            latitude, longitude = deprojeter_epsg3035(*self.metres(j, i))
            eau[j, i] = sud <= latitude <= nord and LONGITUDE_DU_LARGE <= longitude <= est
        bassins, combien = ndimage.label(eau, structure=np.ones((3, 3)))
        surfaces = ndimage.sum(eau, bassins, range(1, combien + 1)) * (PAS_M / KM) ** 2
        gardes = {rang + 1 for rang, km2 in enumerate(surfaces) if km2 >= MER_MIN_KM2}
        gardes |= {int(bassins[self.case(*projeter_epsg3035(*golfe))]) for golfe in GOLFES} - {0}
        return np.isin(bassins, sorted(gardes))

    def metres(self, j, i) -> tuple:
        return self.x0 + (i + .5) * PAS_M, self.y1 - (j + .5) * PAS_M

    def case(self, x, y) -> tuple:
        return int((self.y1 - y) / PAS_M), int((x - self.x0) / PAS_M)

    def province(self, x, y) -> int | None:
        j, i = self.case(x, y)
        return int(self.terre[j, i]) - 1 if 0 <= j < self.haut and 0 <= i < self.large and self.terre[j, i] else None


def tendre(grille, cases) -> list:
    """Le même chemin tendu : d'une case à la plus lointaine que l'on rejoint tout droit sans quitter la mer."""

    def tout_droit(de, a) -> bool:
        pas = 2 * max(abs(a[0] - de[0]), abs(a[1] - de[1]))
        return all(grille.mer[round(de[0] + (a[0] - de[0]) * k / pas), round(de[1] + (a[1] - de[1]) * k / pas)] for k in range(1, pas))

    suite, rang = [cases[0]], 0
    while rang < len(cases) - 1:
        rang = next(k for k in range(len(cases) - 1, rang, -1) if k == rang + 1 or tout_droit(cases[rang], cases[k]))
        suite.append(cases[rang])
    return suite


VOISINES = [(dj, di, math.hypot(dj, di) * PAS_M / KM) for dj in (-1, 0, 1) for di in (-1, 0, 1) if dj or di]


def lignes_de_mer(grille, habitants) -> list:
    """`[une province, l'autre, kilomètres, [x, y, …] en kilomètres]` de chaque ligne, du plus petit `cell_id` au plus grand."""
    rives = {}
    for j, i in zip(*np.nonzero(grille.mer)):
        for dj, di, _km in VOISINES:
            a, b = j + dj, i + di
            if 0 <= a < grille.haut and 0 <= b < grille.large and grille.terre[a, b]:
                rives.setdefault(int(grille.terre[a, b]) - 1, set()).add((int(j), int(i)))
    ports = {cid for cid in rives if habitants[cid] >= HABITANTS_D_UN_PORT}
    loin, d_ou, a_qui, file = {}, {}, {}, []
    for cid in sorted(ports):
        for case in sorted(rives[cid]):
            if case not in loin:
                loin[case], d_ou[case], a_qui[case] = 0.0, None, cid
                file.append((0.0, cid, case))
    heapq.heapify(file)
    while file:
        km, cid, case = heapq.heappop(file)
        if km > loin[case] or a_qui[case] != cid:
            continue
        for dj, di, pas in VOISINES:
            a, b = case[0] + dj, case[1] + di
            if 0 <= a < grille.haut and 0 <= b < grille.large and grille.mer[a, b] and km + pas < loin.get((a, b), math.inf):
                loin[a, b], d_ou[a, b], a_qui[a, b] = km + pas, case, cid
                heapq.heappush(file, (km + pas, cid, (a, b)))
    meilleures = {}
    for (j, i), cid in a_qui.items():
        for dj, di, pas in VOISINES:
            autre = (j + dj, i + di)
            if autre in a_qui and cid < a_qui[autre]:
                km = loin[j, i] + loin[autre] + pas
                if km < meilleures.get((cid, a_qui[autre]), (math.inf,))[0]:
                    meilleures[cid, a_qui[autre]] = km, (j, i), autre

    def jusqu_au_port(case) -> list:
        suite = [case]
        while d_ou[suite[-1]] is not None:
            suite.append(d_ou[suite[-1]])
        return suite

    def ligne(une, autre, cases) -> list:
        points = [tuple(v / KM for v in grille.metres(j, i)) for j, i in tendre(grille, cases)]
        km = sum(math.hypot(x - xa, y - ya) for (xa, ya), (x, y) in zip(points, points[1:]))
        return [une, autre, round(km + SORTIE_DU_PORT_KM), [round(v) for point in points for v in point]]

    lignes = [ligne(une, autre, jusqu_au_port(ici)[::-1] + jusqu_au_port(la)) for (une, autre), (_km, ici, la) in meilleures.items()]
    for cid in sorted(set(rives) - ports):
        atteintes = [(loin[case], a_qui[case], case) for case in rives[cid] if case in a_qui]
        if atteintes:
            _km, port, case = min(atteintes)
            cases = jusqu_au_port(case)
            lignes.append(ligne(min(cid, port), max(cid, port), cases if cid < port else cases[::-1]))
    return sorted(lignes)


def fleuves(grille, voisines) -> list:
    """`[province d'amont, province d'aval, fleuve]` : les voisines que le même fleuve traverse là où il porte bateau."""
    passages = {}   # fleuve → province → les kilomètres depuis la source où il y passe
    larges, portees = {}, {}
    for cours in json.loads(EAUX.read_text(encoding="utf-8"))["cours"]:
        nom, seuil = cours.get("nom"), PORTENT.get(cours.get("nom"))
        if seuil is None:
            continue
        points = [(x * 10.0, y * 10.0) for x, y in zip(cours["points"][::2], cours["points"][1::2])]
        depuis, avant = portees.get(nom, 0.0), None
        for rang, (x, y) in enumerate(points[1:], start=1):
            xa, ya = points[rang - 1]
            longueur = math.hypot(x - xa, y - ya)
            pas = int(longueur // PAS_DU_FLEUVE_M) + 1
            for k in range(1, pas + 1):
                ici = grille.province(xa + (x - xa) * k / pas, ya + (y - ya) * k / pas)
                if ici is None:
                    continue
                passages.setdefault(nom, {}).setdefault(ici, []).append(depuis + longueur * k / pas)
                if avant is not None and ici != avant and ici in voisines.get(avant, ()):
                    cle = nom, min(ici, avant), max(ici, avant)
                    larges[cle] = max(larges.get(cle, 0), cours["largeurs"][min(rang, len(cours["largeurs"]) - 1)])
                avant = ici
            depuis += longueur
        portees[nom] = depuis
    suivent = {}
    for (nom, une, autre), large in sorted(larges.items()):
        if large < PORTENT[nom] or suivent.get((une, autre), (0,))[0] >= large:
            continue
        milieu = {cid: sum(passages[nom][cid]) / len(passages[nom][cid]) for cid in (une, autre)}
        suivent[une, autre] = large, [une, autre, nom] if milieu[une] <= milieu[autre] else [autre, une, nom]
    return [lien for _large, lien in sorted(suivent.values(), key=lambda s: s[1])]


def main() -> None:
    lecteur = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    lecteur.add_argument("--planche", type=Path)
    demande = lecteur.parse_args()
    fiches = json.loads(CARTE.read_text(encoding="utf-8"))["cellules"]
    monde = World.charger(0)
    grille = Grille(fiches)
    mer = lignes_de_mer(grille, {cid: cellule.population for cid, cellule in monde.cells.items()})
    eau = fleuves(grille, _topologie(monde)["voisines"])
    document = {
        "date": "1400-01-01", "projection": "EPSG:3035", "metres_par_unite": int(KM),
        "unite": "mer : une province, l'autre, kilomètres, puis les points de la ligne en kilomètres, à plat ; fleuves : l'amont, l'aval, le nom",
        "fidelite": FIDELITE, "sources": ["jeu/data/world-1400.json", "jeu/data/eaux-1400.json", "jeu/data/population-1400.json"],
        "produite_par": "3d/local3d/carte/voies.py", "mer": mer, "fleuves": eau}
    lignes = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    VOIES.write_text(lignes.replace('],[', '],\n[') + "\n", encoding="utf-8", newline="\n")
    print(f"{len(mer)} lignes de mer, {len(eau)} passages de fleuve, {VOIES.stat().st_size // 1000} ko")
    if demande.planche is not None:
        image = Image.fromarray(np.where(grille.mer, 210, np.where(grille.terre > 0, 245, 120)).astype(np.uint8)).convert("RGB")
        trait = ImageDraw.Draw(image)
        centres = {fiche["cell_id"]: fiche["centroid"] for fiche in fiches}
        for _a, _b, _km, points in mer:
            trait.line([((x * KM - grille.x0) / PAS_M, (grille.y1 - y * KM) / PAS_M) for x, y in zip(points[::2], points[1::2])], fill=(20, 60, 160))
        for amont, aval, _nom in eau:
            trait.line([((centres[c]["x_m"] - grille.x0) / PAS_M, (grille.y1 - centres[c]["y_m"]) / PAS_M) for c in (amont, aval)], fill=(170, 50, 30), width=2)
        image.save(demande.planche)


if __name__ == "__main__":
    main()
