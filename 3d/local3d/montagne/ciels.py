"""Prépare les ciels de la ville de montagne : des panoramas de Poly Haven, sous CC0.

    py 3d/local3d/montagne/ciels.py

Chaque ciel devient `Montagne/Textures/ciel_<nom>.jpg`, de 6° sous l'horizon au zénith, sa lumière ramenée à une moyenne
de 1 et rangée en c / (1 + c) : huit bits gardent sa dynamique. `ciels.json` donne au jeu la lumière qui en tombe, en
quartiers de 30 × 15 degrés, et l'endroit du soleil dans l'image.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import urllib.request

import numpy as np
from PIL import Image

ICI = Path(__file__).resolve().parent
CACHE = ICI / "sorties" / "cache" / "ciels"
SORTIE = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D" / "Montagne" / "Textures"
NAVIGATEUR = {"User-Agent": "Forge/1.0 (jeu libre, github.com/PLiagre/Forge)"}
# Le nom du jeu, la source, et l'azimut de la lueur du soleil dans l'image, en degrés depuis son bord gauche : relevé
# dans l'image pour un ciel couvert, dont le point le plus clair n'est pas le soleil.
CIELS = {"hiver": ("kloofendal_overcast_puresky", None), "automne": ("kloppenheim_06_puresky", 219.0)}
BAS = -6.0
LUMINANCE = np.array([0.2126, 0.7152, 0.0722], np.float32)


def _lire(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=NAVIGATEUR), timeout=600) as reponse:
        return reponse.read()


def telecharger(source: str) -> bytes:
    chemin = CACHE / f"{source}_4k.hdr"
    if not chemin.exists():
        entree = json.loads(_lire(f"https://api.polyhaven.com/files/{source}"))["hdri"]["4k"]["hdr"]
        octets = _lire(entree["url"])
        if hashlib.md5(octets).hexdigest() != entree["md5"]:
            raise RuntimeError(f"{source} : md5 différent de celui du catalogue")
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(octets)
    return chemin.read_bytes()


def lire_hdr(octets: bytes) -> np.ndarray:
    """Un fichier Radiance (.hdr), rangées compressées par plages, en lumière linéaire."""
    debut = octets.index(b"\n\n") + 2
    fin = octets.index(b"\n", debut)
    _, hauteur, _, largeur = octets[debut:fin].split()
    h, l, p, a = int(hauteur), int(largeur), fin + 1, np.frombuffer(octets, np.uint8)
    lignes = np.zeros((h, 4, l), np.uint8)
    for y in range(h):
        if not (a[p] == 2 and a[p + 1] == 2):
            raise ValueError("rangée .hdr d'un format non lu")
        p += 4
        for canal in range(4):
            x = 0
            while x < l:
                n = int(a[p])
                if n > 128:
                    lignes[y, canal, x:x + n - 128] = a[p + 1]
                    x, p = x + n - 128, p + 2
                else:
                    lignes[y, canal, x:x + n] = a[p + 1:p + 1 + n]
                    x, p = x + n, p + 1 + n
    exposant = lignes[:, 3].astype(int)
    echelle = np.where(exposant > 0, np.ldexp(1.0, exposant - 136), 0).astype(np.float32)
    return np.moveaxis(lignes[:, :3], 1, 2).astype(np.float32) * echelle[..., None]


def srgb(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055)


def preparer() -> None:
    fiches = {}
    SORTIE.mkdir(parents=True, exist_ok=True)
    for nom, (source, azimut) in CIELS.items():
        c = lire_hdr(telecharger(source))
        h, l = c.shape[:2]
        elevation = 90 - (np.arange(h) + 0.5) / h * 180
        poids = np.clip(np.cos(np.radians(elevation)), 0, None) * (elevation > 0)
        # Le disque du soleil n'est pas du ciel : le jeu a sa propre lumière pour lui.
        plafond = np.percentile((c @ LUMINANCE)[elevation > 0], 99.7) * 1.6
        lum = c @ LUMINANCE
        c = c * np.minimum(1, plafond / np.maximum(lum, 1e-6))[..., None]
        moyenne = float(((c @ LUMINANCE).mean(1) * poids).sum() / poids.sum())
        c /= moyenne
        flou = np.asarray(Image.fromarray(np.minimum(c @ LUMINANCE, 40)).resize((l // 32, h // 32), Image.BOX))
        y, x = np.unravel_index(flou[: flou.shape[0] // 2].argmax(), flou.shape)
        lueur = azimut if azimut is not None else (x + 0.5) / flou.shape[1] * 360
        # La lumière qui tombe, par quartiers : douze en azimut, six en élévation, de l'horizon au zénith.
        quartiers = []
        for j in range(6):
            bande = (elevation > j * 15) & (elevation <= (j + 1) * 15)
            for i in range(12):
                q = c[bande][:, i * l // 12: (i + 1) * l // 12]
                w = np.cos(np.radians(elevation[bande]))[:, None, None]
                quartiers.append([round(float(v), 4) for v in (q * w).sum((0, 1)) / (w.sum() * q.shape[1])])
        garde = elevation >= BAS
        image = srgb(np.clip(c[garde] / (1 + c[garde]), 0, 1))
        haut = round(l * (90 - BAS) / 360)
        Image.fromarray((image * 255 + 0.5).astype(np.uint8)).resize((l, haut), Image.LANCZOS).save(
            SORTIE / f"ciel_{nom}.jpg", quality=92, subsampling=0)
        fiches[nom] = {"source": source, "lueur": round(float(lueur), 1), "elevation": round(float(90 - (y + 0.5) / flou.shape[0] * 180), 1),
                       "quartiers": quartiers}
        print(nom, source, "lueur", fiches[nom]["lueur"], "élévation", fiches[nom]["elevation"], f"{(SORTIE / f'ciel_{nom}.jpg').stat().st_size // 1024} Ko")
    # Un format que JsonUtility lit : une liste plate, jamais un tableau de tableaux.
    document = {"ciels": [{"nom": n, **{k: v for k, v in f.items() if k != "quartiers"}, "quartiers": [x for q in f["quartiers"] for x in q]}
                          for n, f in fiches.items()]}
    (SORTIE / "ciels.json").write_text(json.dumps(document, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    preparer()
