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


# ---------- Les bêtes, les feuilles, ce qui traîne ----------

def pelage(couleur, graine, tache=None, poils=5200):
    """Un poil court couché vers le bas ; `tache` y pose de grandes taches d'une autre robe."""
    a = np.asarray(_uni(couleur, graine, 0.16), np.float32)
    if tache is not None:
        dedans = np.clip((_nuages(graine + 9, (2, 5, 9)) - 0.5) * 22, 0, 1)[..., None]
        a = a * (1 - dedans) + np.asarray(_uni(tache, graine + 2, 0.14), np.float32) * dedans
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d, tirage = ImageDraw.Draw(im, "RGBA"), np.random.default_rng(graine)
    for x, y, l, s in zip(tirage.uniform(0, C, poils), tirage.uniform(0, C, poils), tirage.uniform(24, 60, poils), tirage.integers(0, 2, poils)):
        d.line([(x, y), (x + l * 0.2, y + l)], fill=(255, 240, 210, 26) if s else (20, 10, 0, 34), width=4)
    return im, _nuages(graine + 4, (20, 48, 90)) * 0.35


def toison(graine):
    """Des boucles serrées, plus sombres au creux."""
    im, tirage = _uni((168, 152, 120), graine, 0.1), np.random.default_rng(graine)
    d = ImageDraw.Draw(im)
    for x, y, r in zip(tirage.uniform(0, C, 1500), tirage.uniform(0, C, 1500), tirage.uniform(16, 34, 1500)):
        clair = tirage.uniform(0.92, 1.12)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(v * clair) for v in (190, 176, 144)))
        d.arc([x - r, y - r, x + r, y + r], 20, 200, fill=(134, 118, 90), width=6)
    im = im.filter(ImageFilter.GaussianBlur(3))
    return im, np.asarray(im.convert("L"), np.float32) / 255


def plumage(couleur, bord, graine):
    """Des rangs de plumes qui se couvrent, du haut vers le bas."""
    im, tirage = _uni(couleur, graine, 0.12), np.random.default_rng(graine)
    d = ImageDraw.Draw(im)
    for j in range(16, -2, -1):
        for k in range(-1, 14):
            x, y, clair = C * (k + (j % 2) / 2) / 13, C * j / 16, tirage.uniform(0.88, 1.1)
            d.ellipse([x - 48, y - 44, x + 48, y + 72], fill=tuple(int(v * clair) for v in couleur), outline=bord, width=5)
    return im.filter(ImageFilter.GaussianBlur(3)), _nuages(graine + 1, (13, 26)) * 0.4


def feuille(graine):
    """Une seule feuille : sa tige en bas, sa pointe en haut, ses nervures en biais."""
    im, h = degrade(((0, (70, 92, 40)), (0.6, (88, 114, 48)), (1, (116, 138, 62))), graine)
    d = ImageDraw.Draw(im)
    d.line([(C / 2, C), (C / 2, 0)], fill=(142, 158, 92), width=26)
    for k in range(9):
        y = C * (0.95 - k * 0.105)
        for s in (-1, 1):
            d.line([(C / 2, y), (C / 2 + s * C / 2, y - 190)], fill=(124, 144, 76), width=10)
    return im.filter(ImageFilter.GaussianBlur(4)), h


def feuillage(fond, verts, graine, taille=30, fleurs=()):
    """Un fouillis de petites feuilles vues de face, et quelques fleurs : une haie taillée, une treille, un parterre."""
    im, tirage = _uni(fond, graine, 0.2), np.random.default_rng(graine)
    d = ImageDraw.Draw(im)
    for k in range(3400):
        x, y, a, r = tirage.uniform(0, C), tirage.uniform(0, C), tirage.uniform(0, math.tau), taille * tirage.uniform(0.7, 1.35)
        vert = np.asarray(verts[tirage.integers(len(verts))]) * (0.62 + 0.5 * k / 3400) * tirage.uniform(0.88, 1.14)
        u, v = (math.cos(a) * r, math.sin(a) * r), (-math.sin(a) * r * 0.46, math.cos(a) * r * 0.46)
        d.polygon([(x - u[0], y - u[1]), (x + v[0], y + v[1]), (x + u[0], y + u[1]), (x - v[0], y - v[1])], fill=tuple(int(q) for q in vert))
    for k in range(260 if fleurs else 0):
        x, y, r, teinte = tirage.uniform(20, C - 20), tirage.uniform(20, C - 20), tirage.uniform(15, 26), fleurs[tirage.integers(len(fleurs))]
        for q in range(5):
            a = q * math.tau / 5 + k
            d.ellipse([x + math.cos(a) * r * 0.7 - r * 0.6, y + math.sin(a) * r * 0.7 - r * 0.6, x + math.cos(a) * r * 0.7 + r * 0.6, y + math.sin(a) * r * 0.7 + r * 0.6], fill=teinte)
        d.ellipse([x - r * 0.35, y - r * 0.35, x + r * 0.35, y + r * 0.35], fill=(196, 158, 62))
    return im, np.asarray(im.convert("L"), np.float32) / 255


def paille_souillee(graine):
    im, tirage = _uni((62, 44, 26), graine, 0.3), np.random.default_rng(graine)
    d = ImageDraw.Draw(im)
    for k in range(1700):
        x, y, a, l = tirage.uniform(0, C), tirage.uniform(0, C), tirage.uniform(-0.7, 0.7) + (math.pi / 2 if k % 3 == 0 else 0), tirage.uniform(30, 120)
        clair = tirage.uniform(0.45, 1.0)
        d.line([(x, y), (x + math.cos(a) * l, y + math.sin(a) * l)], fill=(int(168 * clair), int(130 * clair), int(70 * clair)), width=int(tirage.integers(4, 9)))
    return im.filter(ImageFilter.GaussianBlur(1.5)), np.asarray(im.convert("L"), np.float32) / 255


def viande(graine):
    im, h = degrade(((0, (120, 34, 28)), (0.5, (146, 48, 38)), (1, (128, 38, 32))), graine, 0.16)
    d, tirage = ImageDraw.Draw(im), np.random.default_rng(graine)
    for k in range(16):
        x = C * (k + tirage.uniform(0.2, 0.8)) / 16
        d.line([(x, 0), (x + tirage.uniform(-60, 60), C * 0.5), (x + tirage.uniform(-60, 60), C)], fill=(206, 176, 144), width=int(tirage.integers(6, 26)))
    return im.filter(ImageFilter.GaussianBlur(7)), h


def charbon(graine):
    im, tirage = _uni((24, 22, 21), graine, 0.3), np.random.default_rng(graine)
    d = ImageDraw.Draw(im)
    for _k in range(520):
        x, y, r, gris = tirage.uniform(0, C), tirage.uniform(0, C), tirage.uniform(22, 60), int(tirage.integers(16, 62))
        d.polygon([(x + math.cos(a) * r * tirage.uniform(0.6, 1), y + math.sin(a) * r * tirage.uniform(0.6, 1)) for a in (q * math.tau / 6 for q in range(6))], fill=(gris, gris, gris))
    return im, np.asarray(im.convert("L"), np.float32) / 90


def haillon(graine):
    """Une étoffe cent fois reprise : des pièces d'autres draps, cousues à gros points."""
    im, tirage = _uni((112, 98, 78), graine, 0.18), np.random.default_rng(graine)
    d = ImageDraw.Draw(im)
    for teinte in ((92, 78, 60), (134, 116, 86), (78, 84, 82), (120, 80, 56), (98, 98, 74), (146, 130, 102)):
        x, y, l, h = tirage.uniform(0, C * 0.7), tirage.uniform(0, C * 0.7), tirage.uniform(180, 400), tirage.uniform(160, 360)
        d.rectangle([x, y, x + l, y + h], fill=teinte)
        for a, b, c_, e in ((x, y, x + l, y), (x, y + h, x + l, y + h), (x, y, x, y + h), (x + l, y, x + l, y + h)):
            pas = int(max(abs(c_ - a), abs(e - b)) / 30)
            for k in range(pas):
                px, py = a + (c_ - a) * k / pas, b + (e - b) * k / pas
                d.line([(px - 9, py - 9), (px + 9, py + 9)], fill=(48, 40, 32), width=5)
    return _tisser(im, graine, 0.08, 0.3)


def livree(champ, meuble, dessin, graine):
    """Une bannière de maison : son champ, et un meuble simple qui se lit de loin."""
    im = _uni(champ, graine, 0.1)
    dessin(ImageDraw.Draw(im), meuble)
    return _tisser(im.filter(ImageFilter.GaussianBlur(2)), graine, 0.05, 0.07)


def _chevrons(d, c):
    for y in (0.28, 0.56, 0.84):
        d.polygon(P((0, y + 0.1), (0.5, y - 0.14), (1, y + 0.1), (1, y + 0.2), (0.5, y - 0.04), (0, y + 0.2)), fill=c)


def _bande(d, c):
    d.polygon(P((0, 0), (0.3, 0), (1, 0.7), (1, 1), (0.7, 1), (0, 0.3)), fill=c)


def _losanges(d, c):
    for x in (0.25, 0.75):
        for y in (0.17, 0.5, 0.83):
            d.polygon(P((x, y - 0.13), (x + 0.15, y), (x, y + 0.13), (x - 0.15, y)), fill=c)


def peau(graine):
    im, h = _uni((186, 158, 120), graine, 0.16), _nuages(graine + 1)
    bord = np.maximum(*np.abs(np.mgrid[0:C, 0:C].astype(np.float32) / C - 0.5)) * 2
    brun = np.clip((bord + 0.5 * (_nuages(graine + 2, (5, 9)) - 0.5) - 0.72) * 4, 0, 1)[..., None]
    a = np.asarray(im, np.float32) * (1 - brun) + np.float32([112, 70, 42]) * brun
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), h * 0.4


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
    "robe_rousse": lambda g: pelage((132, 76, 40), g), "robe_pie": lambda g: pelage((198, 186, 162), g, (116, 62, 34)), "robe_baie": lambda g: pelage((92, 54, 32), g), "robe_grise": lambda g: pelage((134, 126, 116), g, (108, 100, 92)),
    "laine": toison, "soies": lambda g: pelage((188, 142, 118), g, (150, 108, 88)), "plume_blanche": lambda g: plumage((206, 198, 182), (164, 154, 138), g), "plume_rousse": lambda g: plumage((142, 84, 42), (74, 40, 22), g),
    "feuille": feuille, "feuille_sombre": lambda g: feuillage((26, 38, 18), ((48, 70, 32), (60, 84, 38), (42, 60, 34)), g, 26), "feuille_vigne": lambda g: feuillage((50, 58, 22), ((112, 126, 46), (92, 112, 40), (138, 138, 56)), g, 52),
    "fleurs": lambda g: feuillage((40, 54, 24), ((78, 102, 44), (96, 118, 54), (64, 88, 40)), g, 28, ((176, 44, 48), (214, 204, 190), (198, 160, 58), (106, 90, 160))),
    "fumier": paille_souillee, "viande": viande, "charbon": charbon, "haillon": haillon, "raye_vert": lambda g: rayer((74, 96, 58), g),
    "livree_azur": lambda g: livree((44, 66, 112), (196, 152, 62), _chevrons, g), "livree_or": lambda g: livree((188, 146, 62), (44, 36, 32), _bande, g), "livree_gueules": lambda g: livree((130, 26, 28), (206, 198, 180), _losanges, g),
    "peau": peau,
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
        rugosite[y:y + c, x:x + c] = 0.12 if nom == "glace" else 0.45 if nom in ("pomme", "poisson", "oignon") else 0.6 if nom in ("terre_cuite", "navet", "chou", "feuille", "feuille_sombre", "charbon", "viande") else 0.9
    dx, dy = np.zeros_like(hauteur), np.zeros_like(hauteur)
    dx[:, 1:-1], dy[1:-1] = (hauteur[:, 2:] - hauteur[:, :-2]) * 3.5, (hauteur[2:] - hauteur[:-2]) * 3.5
    # Rien ne passe d'une case à l'autre.
    for q in range(0, taille, c):
        dx[:, q:q + 1] = dx[:, q + c - 1:q + c] = 0
        dy[q:q + 1] = dy[q + c - 1:q + c] = 0
    n = np.stack([-dx, dy, np.ones_like(dx)], -1)
    n = n / np.linalg.norm(n, axis=-1, keepdims=True) * 0.5 + 0.5
    return couleur, n, np.stack([rugosite, np.clip(0.75 + hauteur * 0.4, 0, 1), hauteur], -1)
