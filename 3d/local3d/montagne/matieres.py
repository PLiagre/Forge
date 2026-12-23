"""Prépare les matières de la ville de montagne pour Unity.

    py 3d/local3d/montagne/matieres.py            tout le catalogue
    py 3d/local3d/montagne/matieres.py ardoise    une couche

`matieres.json` nomme les sources, de Poly Haven ou d'ambientCG, toutes sous CC0. Chaque carte se télécharge une fois
dans `sorties/cache/` (ignoré par git), empreinte vérifiée. Une couche devient trois images légères dans le projet Unity,
sous `Montagne/Matieres~/` — le tilde les cache à l'importeur d'images, seul `ImporteurDeMatieres` les lit :

    <id>_c.jpg   la couleur
    <id>_n.jpg   la normale, y vers le haut
    <id>_s.jpg   rugosité, occlusion, hauteur (rouge, vert, bleu)

Le fichier `<tableau>.matieres` liste les couches dans l'ordre du tableau de textures, avec l'empreinte de chaque
image : une image changée relance l'import.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import sys
import urllib.request
import zipfile

import numpy as np
from PIL import Image, ImageFile, ImageFilter

import couleurs

ICI = Path(__file__).resolve().parent
CACHE = ICI / "sorties" / "cache" / "matieres"
UNITY = ICI.parents[1] / "unity" / "Assets" / "ForgeLocal3D" / "Montagne"
CARTES = {"couleur": "Diffuse", "normale": "nor_gl", "surface": "arm", "hauteur": "Displacement"}
NAVIGATEUR = {"User-Agent": "Forge/1.0 (jeu libre, github.com/PLiagre/Forge)"}
ImageFile.MAXBLOCK = 1 << 24  # une image très détaillée dépasse le tampon par défaut de l'écriture JPEG
GRIS_MOYEN = 0.5  # la luminance moyenne d'une couche neutre, en valeurs d'écran


def _lire(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=NAVIGATEUR), timeout=180) as reponse:
        return reponse.read()


def telecharger(couche: dict) -> dict[str, Path]:
    """Les quatre cartes 2K de la source ; un fichier déjà là n'est pas redemandé."""
    source = couche["source"]
    chemins = {nom: CACHE / source.replace(":", "_") / f"{cle}.jpg" for nom, cle in CARTES.items()}
    if all(c.exists() for c in chemins.values()):
        return chemins
    if source.startswith("ambientcg:"):
        nom = source.split(":")[1]
        octets = _lire(f"https://ambientcg.com/get?file={nom}_2K-JPG.zip")
        if hashlib.sha256(octets).hexdigest() != couche["sha256"]:
            raise RuntimeError(f"{source} : l'archive n'a pas l'empreinte notée dans matieres.json")
        with zipfile.ZipFile(io.BytesIO(octets)) as archive:
            carte = lambda suffixe: Image.open(io.BytesIO(archive.read(f"{nom}_2K-JPG_{suffixe}.jpg")))
            chemins["couleur"].parent.mkdir(parents=True, exist_ok=True)
            for cle, suffixe in (("couleur", "Color"), ("normale", "NormalGL"), ("hauteur", "Displacement")):
                carte(suffixe).convert("L" if cle == "hauteur" else "RGB").save(chemins[cle], quality=95)
            # La même disposition que Poly Haven : occlusion, rugosité, métal.
            ao, rugosite = carte("AmbientOcclusion").convert("L"), carte("Roughness").convert("L")
            Image.merge("RGB", (ao, rugosite, Image.new("L", ao.size))).save(chemins["surface"], quality=95)
        return chemins
    fiche = json.loads(_lire(f"https://api.polyhaven.com/files/{source}"))
    for nom, cle in CARTES.items():
        entree = fiche[cle]["2k"]["jpg"]
        octets = _lire(entree["url"])
        if hashlib.md5(octets).hexdigest() != entree["md5"]:
            raise RuntimeError(f"{source}, carte {cle} : md5 différent de celui du catalogue")
        chemins[nom].parent.mkdir(parents=True, exist_ok=True)
        chemins[nom].write_bytes(octets)
    return chemins


def _image(chemin: Path, mode: str) -> np.ndarray:
    return np.asarray(Image.open(chemin).convert(mode), np.float32) / 255


def _tailler(a: np.ndarray, taille: int) -> np.ndarray:
    canaux = a[..., None] if a.ndim == 2 else a
    sortie = np.stack([np.asarray(Image.fromarray(canaux[..., k]).resize((taille, taille), Image.LANCZOS))
                       for k in range(canaux.shape[-1])], -1)
    return np.clip(sortie[..., 0] if a.ndim == 2 else sortie, 0, 1)


def _raccorder(a: np.ndarray, bande: float = 0.18) -> np.ndarray:
    """Rend l'image raccordable en hauteur : sa bande basse se fond dans ce qui précède son bord haut."""
    n = a.shape[0]
    b = int(n * bande)
    poids = np.linspace(0, 1, b, dtype=np.float32)
    poids = (poids * poids * (3 - 2 * poids))[(slice(None),) + (None,) * (a.ndim - 1)]
    sortie = a[: n - b].copy()
    sortie[:b] = a[n - b:] * (1 - poids) + a[:b] * poids
    return sortie


def _neutraliser(c: np.ndarray) -> np.ndarray:
    """Garde le dessin de la couleur, retire sa teinte moyenne et la ramène au gris moyen."""
    moyenne = c.reshape(-1, 3).mean(0)
    return np.clip(c / np.maximum(moyenne, 1e-3) * GRIS_MOYEN, 0, 1)


def _egaliser(c: np.ndarray, part: float) -> np.ndarray:
    """Divise l'image par sa clarté locale, à la taille d'une pierre : le grain et les joints restent, une pierre trop
    claire rentre dans le rang."""
    n = c.shape[0]
    clarte = Image.fromarray((np.pad(c.mean(-1), 96, mode="wrap") * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(n / 34))
    clarte = np.asarray(clarte, np.float32)[96:-96, 96:-96, None] / 255
    return np.clip(c * (float(clarte.mean()) / np.maximum(clarte, 0.05)) ** part, 0, 1)


def _retoucher(c: np.ndarray, pierres) -> np.ndarray:
    """Ramène une pierre trop claire ou trop vive à la couleur de ce qui l'entoure : (x, y, rayon), en part de l'image."""
    n = c.shape[0]
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    for px, py, r in pierres:
        d = np.hypot((x - px + 0.5) % 1 - 0.5, (y - py + 0.5) % 1 - 0.5) / r
        dedans, autour = np.clip((1.25 - d) * 4, 0, 1)[..., None], (d > 1.3) & (d < 2.6)
        c = c * (1 - dedans + dedans * c[autour].mean(0) / c[d < 0.9].mean(0))
    return np.clip(c, 0, 1)


def _etaler(h: np.ndarray) -> np.ndarray:
    bas, haut = np.percentile(h, (1, 99))
    return np.clip((h - bas) / max(haut - bas, 1e-3), 0, 1)


def _redresser(n: np.ndarray) -> np.ndarray:
    """Une matière plate regarde droit devant elle : retire la pente moyenne qu'une prise de vue laisse à sa normale."""
    v = n * 2 - 1
    v[..., :2] -= v[..., :2].reshape(-1, 2).mean(0)
    v[..., 2] = np.sqrt(np.clip(1 - (v[..., :2] ** 2).sum(-1), 0.02, 1))
    return v / np.linalg.norm(v, axis=-1, keepdims=True) * 0.5 + 0.5


def _occlusion(ao: np.ndarray, h: np.ndarray) -> np.ndarray:
    """L'occlusion, étalée jusqu'à la pleine lumière. Une source sans carte utile la reçoit de sa hauteur : un creux est
    plus bas que la moyenne de ce qui l'entoure."""
    if np.percentile(ao, 95) < 0.25:
        ao = np.ones_like(h)
        image = Image.fromarray((np.pad(h, 64, mode="wrap") * 255).astype(np.uint8))
        for rayon, force in ((3, 1.1), (9, 0.9), (24, 0.7)):
            autour = np.asarray(image.filter(ImageFilter.GaussianBlur(rayon)), np.float32)[64:-64, 64:-64] / 255
            ao *= np.clip(1 - np.clip(autour - h, 0, 1) * force * 2, 0.25, 1)
    return np.clip(ao / max(float(np.percentile(ao, 92)), 0.05), 0, 1)


def _bruit(taille: int, octaves: tuple[int, ...], graine: int) -> np.ndarray:
    """Bruit raccordable, de 0 à 1 : des grilles aléatoires périodiques agrandies puis sommées."""
    tirage = np.random.default_rng(graine)
    somme = np.zeros((taille, taille), np.float32)
    for rang, n in enumerate(octaves):
        g = np.pad(tirage.random((n, n)).astype(np.float32), 2, mode="wrap")
        pas = taille // n
        grand = np.asarray(Image.fromarray(g).resize((g.shape[1] * pas, g.shape[0] * pas), Image.BICUBIC))
        somme += grand[2 * pas: 2 * pas + taille, 2 * pas: 2 * pas + taille] * 0.5 ** rang
    return _etaler(somme)


def _normale(h: np.ndarray, force: float) -> np.ndarray:
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * force
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * force
    n = np.stack([-dx, dy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * 0.5 + 0.5


def generer_fer(taille: int):
    """Fer forgé : presque noir, martelé, piqué de rouille."""
    martele, piqure = _bruit(taille, (16, 32), 3), _bruit(taille, (32, 64, 128, 256), 4)
    rouille = np.clip((piqure - 0.62) * 5, 0, 1)[..., None]
    couleur = np.array([0.17, 0.165, 0.16], np.float32) * (0.8 + 0.4 * martele[..., None])
    couleur = couleur * (1 - rouille) + np.array([0.30, 0.17, 0.10], np.float32) * rouille
    surface = np.stack([0.48 + 0.38 * rouille[..., 0], np.ones_like(martele), martele], -1)
    return couleur, _normale(martele * 0.7 + piqure * 0.3, 10), surface


def generer_verre(taille: int):
    """Vitrage au plomb : quatre losanges par côté du carreau, chacun à peine incliné et teinté à sa façon."""
    y, x = np.mgrid[0:taille, 0:taille].astype(np.float32) / taille * 4
    a, b = x + y, x - y
    ia, ib = np.floor(a).astype(int) % 8, np.floor(b).astype(int) % 8
    fa, fb = np.abs(a - np.floor(a) - 0.5) * 2, np.abs(b - np.floor(b) - 0.5) * 2
    plomb = np.clip((np.maximum(fa, fb) - 0.86) / 0.05, 0, 1)
    tirage = np.random.default_rng(11)
    clair = tirage.uniform(0.75, 1.15, (8, 8)).astype(np.float32)
    penche = tirage.uniform(-0.16, 0.16, (8, 8, 2)).astype(np.float32)
    onde = _bruit(taille, (8, 16, 32), 12)
    verre = np.array([0.26, 0.30, 0.27], np.float32) * clair[ia, ib][..., None] * (0.9 + 0.2 * onde[..., None])
    couleur = verre * (1 - plomb[..., None]) + np.array([0.13, 0.13, 0.135], np.float32) * plomb[..., None]
    n = _normale(np.sqrt(np.clip(plomb, 0, 1)), 6) * 2 - 1
    n[..., :2] += (penche[ia, ib] + (_normale(onde, 5)[..., :2] * 2 - 1) * 0.5) * (1 - plomb[..., None])
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    # La hauteur dit où passe la lumière de la pièce : 1 dans le verre, 0 sous le plomb.
    surface = np.stack([0.12 + 0.5 * plomb, 1 - 0.3 * plomb, 1 - plomb], -1)
    return couleur, n * 0.5 + 0.5, surface


GENERES = {"fer": generer_fer, "verre": generer_verre, "couleurs": couleurs.generer}


def composer(couche: dict, taille: int):
    if "genere" in couche:
        return GENERES[couche["genere"]](taille)
    chemins = telecharger(couche)
    c, n = _image(chemins["couleur"], "RGB"), _image(chemins["normale"], "RGB")
    s, h = _image(chemins["surface"], "RGB"), _image(chemins["hauteur"], "L")
    cartes = [c, n, s, h]
    if "rogner" in couche:
        haut, bas = couche["rogner"]
        cartes = [a[haut:bas] for a in cartes]
    if couche.get("raccorder"):
        cartes = [_raccorder(a) for a in cartes]
    c, n, s, h = (_tailler(a, taille) for a in cartes)
    if couche.get("egaliser"):
        c = _egaliser(c, couche["egaliser"])
    if couche.get("retoucher"):
        c = _retoucher(c, couche["retoucher"])
    if couche.get("neutre"):
        c = _neutraliser(c)
    h = _etaler(h)
    # La carte « arm » de la source range occlusion, rugosité, métal.
    return c, _redresser(n), np.stack([s[..., 1], _occlusion(s[..., 0], h), h], -1)


def _ecrire(chemin: Path, a: np.ndarray, qualite: int, fin: bool) -> str:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(
        chemin, quality=qualite, subsampling=0 if fin else 2, optimize=True)
    return hashlib.md5(chemin.read_bytes()).hexdigest()


def preparer(seulement: set[str] | None = None) -> None:
    catalogue = json.loads((ICI / "matieres.json").read_text(encoding="utf-8"))
    taille, dossier = catalogue["taille"], UNITY / "Matieres~"
    for tableau, couches in catalogue["tableaux"].items():
        fiche = UNITY / "Matieres" / f"{tableau}.matieres"
        connues = {}
        if fiche.exists():
            connues = {c["id"]: c for c in json.loads(fiche.read_text(encoding="utf-8"))["couches"]}
        lignes = []
        for couche in couches:
            nom = couche["id"]
            if seulement and nom not in seulement and nom in connues:
                empreinte, moyenne = connues[nom]["empreinte"], connues[nom]["moyenne"]
            else:
                c, n, s = composer(couche, taille)
                empreinte = "".join((_ecrire(dossier / f"{nom}_c.jpg", c, 90, False)[:12],
                                     _ecrire(dossier / f"{nom}_n.jpg", n, 90, True)[:12],
                                     _ecrire(dossier / f"{nom}_s.jpg", s, 86, True)[:12]))
                moyenne = [round(float(v), 4) for v in c.reshape(-1, 3).mean(0)]
                print(f"{tableau}/{nom} : {couche.get('source', 'générée')}")
            lignes.append({"id": nom, "metres": couche["metres"], "neutre": bool(couche.get("neutre")),
                           "neige": couche.get("neige", 1.0), "brouiller": couche.get("brouiller", 0.0), "moyenne": moyenne,
                           "empreinte": empreinte})
        fiche.parent.mkdir(parents=True, exist_ok=True)
        fiche.write_text(json.dumps({"taille": taille, "couches": lignes}, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8", newline="\n")


if __name__ == "__main__":
    preparer(set(sys.argv[1:]) or None)
