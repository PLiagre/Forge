"""La planche des étoffes, des denrées et des enseignes : une image de huit cases sur huit, peinte ici, sans source.

Une case fait un mètre de texture. Leur ordre est celui de `details.CASES`, de gauche à droite et de bas en haut. Une étoffe
s'y lit en entier, une denrée y est déroulée : son tour de gauche à droite, son pied en bas.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from details import CASES

C = 1024  # une case se peint quatre fois trop grande, puis se réduit
CREME, GUEULES, ARGENT = (206, 190, 156), (138, 20, 22), (214, 208, 196)


def _nuages(graine: int, mailles=(4, 8, 16)) -> np.ndarray:
    """Un bruit doux de 0 à 1, à la taille d'une case."""
    tirage, somme, poids = np.random.default_rng(graine), np.zeros((C, C), np.float32), 0.0
    for k, n in enumerate(mailles):
        g = Image.fromarray((tirage.random((n + 1, n + 1)) * 255).astype(np.uint8)).resize((C, C), Image.BICUBIC)
        somme += np.asarray(g, np.float32) / 255 * 0.6 ** k
        poids += 0.6 ** k
    return somme / poids


def _uni(couleur, graine, ecart=0.10) -> Image.Image:
    a = np.asarray(couleur, np.float32)[None, None] * (1 - ecart + 2 * ecart * _nuages(graine))[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _tisser(image: Image.Image, graine, force=0.07, passe=0.12) -> tuple[Image.Image, np.ndarray]:
    """Le grain d'un tissu, ses plis mous et ce que le soleil a mangé ; rend aussi sa hauteur."""
    y, x = np.mgrid[0:C, 0:C].astype(np.float32)
    trame = 0.5 + 0.25 * np.sin(x * 2 * math.pi / 8) + 0.25 * np.sin(y * 2 * math.pi / 8)
    a = np.asarray(image, np.float32) * (1 - force + 2 * force * trame)[..., None]
    usure = np.clip((_nuages(graine + 7, (3, 7, 13)) - 0.52) * 3, 0, 1)[..., None] * passe
    a = a * (1 - usure) + np.float32([190, 180, 160]) * usure
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), trame * 0.35 + _nuages(graine + 3, (5, 9)) * 0.3


def rayer(couleur, graine, bandes=8):
    im = _uni(CREME, graine)
    fond = _uni(couleur, graine + 1)
    masque = Image.new("L", (C, C), 0)
    d = ImageDraw.Draw(masque)
    for k in range(0, bandes, 2):
        d.rectangle([k * C / bandes + 6, 0, (k + 1) * C / bandes - 6, C], fill=255)
    im.paste(fond, mask=masque.filter(ImageFilter.GaussianBlur(3)))
    return _tisser(im, graine)


def drap(couleur, graine, coutures=False):
    im = _uni(couleur, graine, 0.14)
    if coutures:
        d = ImageDraw.Draw(im)
        for x in (24, C - 30):
            for y in range(0, C, 26):
                d.line([(x, y), (x, y + 14)], fill=tuple(int(c * 0.72) for c in couleur), width=4)
    return _tisser(im, graine)


def armes(montant, traverse, graine, frange=False):
    """De gueules à la croix d'argent : la Savoie. `montant` et `traverse` : début et fin de chaque bras, de 0 à 1."""
    im, d = _uni(GUEULES, graine, 0.12), None
    croix = _uni(ARGENT, graine + 1, 0.07)
    masque = Image.new("L", (C, C), 0)
    d = ImageDraw.Draw(masque)
    d.rectangle([montant[0] * C, 0, montant[1] * C, C], fill=255)
    d.rectangle([0, traverse[0] * C, C, traverse[1] * C], fill=255)
    im.paste(croix, mask=masque.filter(ImageFilter.GaussianBlur(2)))
    if frange:
        d = ImageDraw.Draw(im)
        for x0, x1 in ((0, 20), (C - 20, C)):
            d.rectangle([x0, 0, x1, C], fill=(168, 128, 52))
    return _tisser(im, graine, 0.05, 0.07)


def degrade(couleurs, graine, ecart=0.12):
    """Du pied (bas de l'image) au sommet : des couleurs à des hauteurs données."""
    v = 1 - (np.arange(C, dtype=np.float32) + 0.5) / C
    ondes = (_nuages(graine, (6, 12, 24)) - 0.5) * 0.16
    h = np.clip(v[:, None] + ondes, 0, 1)
    a = np.stack([np.interp(h, [p for p, _ in couleurs], [c[k] for _, c in couleurs]) for k in range(3)], -1)
    a *= (1 - ecart + 2 * ecart * _nuages(graine + 1, (12, 24, 48)))[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), _nuages(graine + 2, (12, 24, 48)) * 0.4


def pain(graine):
    im, h = degrade(((0, (92, 54, 28)), (0.3, (150, 92, 44)), (0.65, (186, 124, 62)), (1, (206, 158, 96))), graine)
    d = ImageDraw.Draw(im)
    for k in range(7):
        x = C * (k + 0.5) / 7
        d.line([(x - 50, C * 0.10), (x + 40, C * 0.42)], fill=(222, 190, 138), width=16)
        d.line([(x - 40, C * 0.10), (x + 50, C * 0.42)], fill=(120, 70, 34), width=6)
    return im.filter(ImageFilter.GaussianBlur(3)), h


def pomme(graine):
    n = np.clip((_nuages(graine, (5, 9, 17)) - 0.42) * 4, 0, 1)[..., None]
    y, x = np.mgrid[0:C, 0:C].astype(np.float32)
    raies = (0.5 + 0.5 * np.sin(x * 2 * math.pi / 46 + _nuages(graine + 4) * 9))[..., None]
    a = np.float32([176, 148, 52]) * (1 - n) + np.float32([142, 28, 24]) * n * (0.8 + 0.3 * raies)
    pied = np.clip((y / C - 0.92) * 14, 0, 1)[..., None]
    a = a * (1 - pied) + np.float32([88, 66, 34]) * pied
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), np.full((C, C), 0.4, np.float32)


def chou(graine):
    im, h = degrade(((0, (92, 118, 66)), (0.5, (112, 140, 80)), (1, (158, 176, 112))), graine)
    d = ImageDraw.Draw(im)
    for k in range(9):
        x = C * (k + 0.5) / 9
        d.line([(x, C), (x, 0)], fill=(176, 190, 138), width=12)
        for j in range(6):
            y = C * (0.9 - j * 0.15)
            for s in (-1, 1):
                d.line([(x, y), (x + s * 50, y - 80)], fill=(150, 172, 112), width=5)
    return im.filter(ImageFilter.GaussianBlur(4)), h


def oignon(graine):
    im, h = degrade(((0, (150, 88, 40)), (0.6, (178, 112, 54)), (1, (202, 160, 98))), graine)
    d = ImageDraw.Draw(im)
    for k in range(40):
        x = C * (k + 0.5) / 40
        d.line([(x, C), (x + 8, 0)], fill=(128, 74, 34), width=3)
    return im.filter(ImageFilter.GaussianBlur(2)), h


def poisson(graine):
    im, h = degrade(((0, (176, 178, 172)), (0.55, (140, 150, 154)), (1, (66, 80, 86))), graine)
    d = ImageDraw.Draw(im)
    for j in range(20):
        for k in range(20):
            x, y = C * (k + (j % 2) / 2) / 20, C * j / 20
            d.arc([x - 28, y - 28, x + 28, y + 28], 20, 160, fill=(96, 108, 112), width=4)
    return im, h


def osier(graine):
    """Un tressage : des brins couchés qui passent devant un montant, puis derrière le suivant."""
    y, x = np.mgrid[0:C, 0:C].astype(np.float32) / C
    rang, montant = np.floor(y * 14), np.floor(x * 12)
    fy, fx = y * 14 - rang, x * 12 - montant
    devant = ((rang + montant) % 2 == 0)
    brin = np.sin(fy * math.pi) * np.where(devant, 0.65 + 0.35 * np.sin(fx * math.pi), 0.35)
    tige = np.sin(np.clip((fx - 0.3) / 0.4, 0, 1) * math.pi) * 0.75
    h = np.where(devant, brin, np.maximum(brin, tige)).astype(np.float32)
    teinte = np.random.default_rng(graine).uniform(0.82, 1.12, (14, 12)).astype(np.float32)[rang.astype(int) % 14, montant.astype(int) % 12]
    a = np.float32([150, 112, 66])[None, None] * (0.35 + 0.85 * h)[..., None] * teinte[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), h


def terre_cuite(graine):
    im, h = degrade(((0, (150, 86, 56)), (0.6, (164, 92, 58)), (0.72, (112, 70, 38)), (1, (96, 62, 34))), graine, 0.1)
    return im, h


# ---------- Les enseignes ----------

def enseigne(fond, dessin, graine):
    im = _uni(fond, graine, 0.12)
    d = ImageDraw.Draw(im)
    d.rectangle([26, 26, C - 26, C - 26], outline=tuple(int(c * 0.5) for c in fond), width=18)
    dessin(d)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(2)), np.float32)
    # La peinture s'écaille : le bois gris reparaît par endroits, plus vers les bords.
    y, x = np.mgrid[0:C, 0:C].astype(np.float32) / C
    bord = np.maximum(np.abs(x - 0.5), np.abs(y - 0.5)) * 2
    ecaille = np.clip((_nuages(graine + 5, (9, 21, 47, 90)) + 0.16 * bord ** 3 - 0.68) * 9, 0, 1)[..., None]
    fil = (0.85 + 0.3 * _nuages(graine + 6, (3, 60)))[..., None]
    a = a * (1 - ecaille) + np.float32([98, 82, 66]) * fil * ecaille
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), 0.6 - 0.3 * ecaille[..., 0]


OR, NOIR, BLANC, ROUGE, BLEU = (196, 152, 62), (36, 30, 26), (208, 198, 174), (146, 36, 30), (62, 88, 122)
P = lambda *c: [(x * C, y * C) for x, y in c]


def _botte(d):
    d.polygon(P((0.36, 0.14), (0.62, 0.14), (0.62, 0.62), (0.80, 0.70), (0.84, 0.84), (0.34, 0.84), (0.36, 0.5)), fill=OR)
    d.rectangle([0.34 * C, 0.14 * C, 0.64 * C, 0.22 * C], fill=NOIR)


def _tonneau(d):
    d.polygon(P((0.34, 0.16), (0.66, 0.16), (0.76, 0.5), (0.66, 0.84), (0.34, 0.84), (0.24, 0.5)), fill=(150, 98, 48))
    for y, e in ((0.22, 0.36), (0.36, 0.45), (0.64, 0.45), (0.78, 0.36)):
        d.line(P((0.5 - e / 2 - 0.02, y), (0.5 + e / 2 + 0.02, y)), fill=NOIR, width=30)
    for x in (0.42, 0.5, 0.58):
        d.line(P((x, 0.17), (x, 0.83)), fill=(98, 62, 30), width=8)


def _poisson(d):
    d.ellipse([0.16 * C, 0.34 * C, 0.70 * C, 0.66 * C], fill=BLANC)
    d.polygon(P((0.64, 0.5), (0.86, 0.32), (0.80, 0.5), (0.86, 0.68)), fill=BLANC)
    d.ellipse([0.25 * C, 0.44 * C, 0.30 * C, 0.49 * C], fill=NOIR)
    d.arc([0.24 * C, 0.36 * C, 0.44 * C, 0.64 * C], -70, 70, fill=NOIR, width=12)


def _miche(d):
    d.ellipse([0.16 * C, 0.30 * C, 0.84 * C, 0.76 * C], fill=(198, 138, 66))
    for x in (0.34, 0.5, 0.66):
        d.line(P((x - 0.06, 0.38), (x + 0.04, 0.66)), fill=(240, 212, 156), width=26)


def _cle(d):
    d.ellipse([0.34 * C, 0.12 * C, 0.66 * C, 0.42 * C], outline=OR, width=52)
    d.rectangle([0.47 * C, 0.40 * C, 0.53 * C, 0.88 * C], fill=OR)
    d.rectangle([0.53 * C, 0.70 * C, 0.70 * C, 0.76 * C], fill=OR)
    d.rectangle([0.53 * C, 0.81 * C, 0.66 * C, 0.87 * C], fill=OR)


def _mouton(d):
    """De profil, la tête à gauche : une toison ronde et large, deux paires de pattes fines bien écartées."""
    for x in (0.38, 0.46, 0.68, 0.76):
        d.line(P((x, 0.60), (x, 0.85)), fill=NOIR, width=22)
    d.ellipse([0.32 * C, 0.34 * C, 0.82 * C, 0.68 * C], fill=BLANC)
    for k in range(14):
        a = k * math.tau / 14
        x, y = 0.57 + 0.24 * math.cos(a), 0.51 + 0.155 * math.sin(a)
        d.ellipse([(x - 0.062) * C, (y - 0.062) * C, (x + 0.062) * C, (y + 0.062) * C], fill=BLANC)
    d.polygon(P((0.34, 0.27), (0.24, 0.27), (0.12, 0.44), (0.15, 0.51), (0.22, 0.51), (0.36, 0.43)), fill=NOIR)
    d.polygon(P((0.30, 0.29), (0.42, 0.33), (0.40, 0.39), (0.30, 0.35)), fill=NOIR)


def _ciseaux(d):
    for s in (-1, 1):
        d.line(P((0.5 - s * 0.16, 0.14), (0.5 + s * 0.12, 0.62)), fill=(190, 192, 194), width=46)
        d.ellipse([(0.5 + s * 0.16 - 0.1) * C, 0.60 * C, (0.5 + s * 0.16 + 0.1) * C, 0.84 * C], outline=(190, 192, 194), width=34)


def _chandelle(d):
    d.rectangle([0.43 * C, 0.38 * C, 0.57 * C, 0.80 * C], fill=BLANC)
    d.polygon(P((0.5, 0.12), (0.57, 0.28), (0.5, 0.36), (0.43, 0.28)), fill=OR)
    d.polygon(P((0.28, 0.80), (0.72, 0.80), (0.64, 0.88), (0.36, 0.88)), fill=OR)


def _marteau(d):
    d.rectangle([0.46 * C, 0.30 * C, 0.55 * C, 0.88 * C], fill=(140, 92, 48))
    d.polygon(P((0.24, 0.16), (0.70, 0.16), (0.80, 0.26), (0.70, 0.36), (0.24, 0.36)), fill=(176, 178, 180))


def _pot(d):
    d.polygon(P((0.40, 0.14), (0.62, 0.14), (0.58, 0.28), (0.72, 0.52), (0.62, 0.84), (0.38, 0.84), (0.28, 0.52), (0.42, 0.28)), fill=OR)
    d.arc([0.60 * C, 0.24 * C, 0.84 * C, 0.62 * C], -90, 90, fill=OR, width=34)


PEINDRE = {
    # L'étendard fait un mètre sur deux : le bras couché de sa croix paraît plus mince sur la planche.
    "etendard": lambda g: armes((0.40, 0.60), (0.22, 0.315), g, True), "drapeau": lambda g: armes((0.30, 0.43), (0.40, 0.60), g),
    "raye_rouge": lambda g: rayer((132, 44, 34), g), "raye_ocre": lambda g: rayer((166, 116, 52), g), "raye_bleu": lambda g: rayer((72, 92, 116), g),
    "ecru": lambda g: drap((196, 182, 150), g, True), "drap_brun": lambda g: drap((98, 74, 52), g), "drap_vert": lambda g: drap((74, 90, 52), g),
    "garance": lambda g: drap((132, 38, 30), g), "guede": lambda g: drap((50, 72, 100), g), "gaude": lambda g: drap((176, 144, 58), g), "cuir": lambda g: drap((104, 66, 40), g),
    "pain": pain, "fromage": lambda g: degrade(((0, (150, 116, 60)), (0.4, (206, 172, 98)), (1, (218, 188, 118))), g), "pomme": pomme, "chou": chou,
    "navet": lambda g: degrade(((0, (190, 172, 140)), (0.45, (216, 206, 186)), (0.7, (176, 112, 140)), (1, (112, 58, 92))), g), "oignon": oignon, "poisson": poisson, "osier": osier,
    "terre_cuite": terre_cuite, "braise": lambda g: degrade(((0, (90, 20, 6)), (0.5, (220, 90, 20)), (1, (255, 190, 90))), g, 0.3),
    "botte": lambda g: enseigne(ROUGE, _botte, g), "tonneau": lambda g: enseigne((178, 152, 98), _tonneau, g), "poisson_peint": lambda g: enseigne(BLEU, _poisson, g),
    "miche": lambda g: enseigne((84, 92, 58), _miche, g), "cle": lambda g: enseigne((52, 60, 78), _cle, g), "mouton": lambda g: enseigne((94, 112, 72), _mouton, g),
    "ciseaux": lambda g: enseigne((112, 34, 32), _ciseaux, g), "chandelle": lambda g: enseigne((48, 56, 74), _chandelle, g), "marteau": lambda g: enseigne((168, 142, 92), _marteau, g),
    "pot": lambda g: enseigne((60, 78, 92), _pot, g),
    "glace": lambda g: degrade(((0, (226, 232, 236)), (0.5, (206, 217, 225)), (1, (232, 237, 240))), g, 0.12),
}


def generer(taille: int):
    """La couleur, la normale et la surface de la planche, comme les autres couches de `matieres.py`."""
    assert set(PEINDRE) == set(CASES), set(PEINDRE) ^ set(CASES)
    c = taille // 8
    couleur, hauteur, rugosite = np.full((taille, taille, 3), 0.4, np.float32), np.full((taille, taille), 0.5, np.float32), np.full((taille, taille), 0.85, np.float32)
    for k, nom in enumerate(CASES):
        image, h = PEINDRE[nom](k * 11 + 3)
        x, y = k % 8 * c, taille - (k // 8 + 1) * c
        couleur[y:y + c, x:x + c] = np.asarray(image.resize((c, c), Image.LANCZOS), np.float32) / 255
        hauteur[y:y + c, x:x + c] = np.asarray(Image.fromarray((np.clip(h, 0, 1) * 255).astype(np.uint8)).resize((c, c), Image.LANCZOS), np.float32) / 255
        rugosite[y:y + c, x:x + c] = 0.12 if nom == "glace" else 0.45 if nom in ("pomme", "poisson", "oignon") else 0.6 if nom in ("terre_cuite", "navet", "chou") else 0.9
    dx, dy = np.zeros_like(hauteur), np.zeros_like(hauteur)
    dx[:, 1:-1], dy[1:-1] = (hauteur[:, 2:] - hauteur[:, :-2]) * 3.5, (hauteur[2:] - hauteur[:-2]) * 3.5
    # Rien ne passe d'une case à l'autre.
    for q in range(0, taille, c):
        dx[:, q:q + 1] = dx[:, q + c - 1:q + c] = 0
        dy[q:q + 1] = dy[q + c - 1:q + c] = 0
    n = np.stack([-dx, dy, np.ones_like(dx)], -1)
    n = n / np.linalg.norm(n, axis=-1, keepdims=True) * 0.5 + 0.5
    return couleur, n, np.stack([rugosite, np.clip(0.75 + hauteur * 0.4, 0, 1), hauteur], -1)
