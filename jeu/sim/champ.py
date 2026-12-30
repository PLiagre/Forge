"""Le champ d'une bataille : le relief, les bois, l'eau, la saison et le sol d'un lieu.

Le même lieu a toujours le même relief, les mêmes bois et la même eau ; seuls la
saison et le sol suivent le jour. Tout dépend de la fiche de carte de la cellule
et des tables de `data/bataille.toml` (niveau 2). Aucune fonction
transcendante : le PC et le VPS rendent les mêmes bits.

Le champ d'un assaut porte la place qu'on assaille (`sim/place.py`) : il est carré, centré sur elle, et la ville y
est à plat, ou sur le relief de son site quand il est dessiné.

Repère local en mètres : x vers l'est, y vers le nord, (0, 0) au centre.
"""
from dataclasses import dataclass
import functools
import math
from pathlib import Path
import random
import tomllib

CHEMIN = Path(__file__).parents[1] / "data" / "bataille.toml"
RELIEFS = ("plaine", "colline", "montagne", "marais", "haute_montagne")
SAISONS = ("hiver", "printemps", "ete", "automne")
# Le dernier jour de chaque saison dans l'année, l'hiver reprenant après l'automne.
_FINS_DE_SAISON = ((59, "hiver"), (151, "printemps"), (243, "ete"), (334, "automne"))
# Les bits de la grille fine.
BOIS = 1
EAU = 2
_DEUX = 2.0
_BORNES = 2
_DECIMALES = 1
_POINTS_DU_RUISSEAU = 4
_PART_DU_BIAIS_GARDEE = 0.5
_TABLES_PAR_RELIEF = ("collines", "hauteur_m", "bois")
_PAIRES = ("colline_rayon_m", "bois_rayon_m", "ruisseau_largeur_m", "ruisseau_ecart_du_milieu_m")
_CHANCES = ("chance_de_boue_hiver", "chance_de_boue_printemps", "chance_de_boue_ete", "chance_de_boue_automne",
            "chance_de_neige", "chance_de_ruisseau_sec", "chance_de_ruisseau_mouille", "part_cultivee_sans_bois")
_POSITIFS = ("largeur_m", "profondeur_m", "pas_m", "pas_fin_m", "pluie_boue_mm_par_an", "latitude_neige_h",
             "crue_du_ruisseau_mm", "pluie_du_ruisseau_mm", "ruisseau_biais_m")


class BatailleInvalide(ValueError):
    """Une donnée ou une entrée de bataille qui ne tient pas."""


def table(valeur, ou, champs) -> dict:
    """Une table aux champs exactement nommés."""
    if not isinstance(valeur, dict):
        raise BatailleInvalide(f"{ou} : table attendue")
    if set(valeur) != set(champs):
        raise BatailleInvalide(f"{ou} : champs {sorted(champs)} attendus, reçu {sorted(valeur)}")
    return valeur


def nombre(valeur, ou, minimum=0, maximum=None, strict=True) -> float:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
        raise BatailleInvalide(f"{ou} : nombre fini attendu")
    if valeur < minimum or (strict and valeur == minimum) or (maximum is not None and valeur > maximum):
        borne = "]" if strict else "["
        raise BatailleInvalide(f"{ou} : nombre dans {borne}{minimum}, {maximum if maximum is not None else '∞'}] attendu")
    return float(valeur)


def entier(valeur, ou, minimum=1) -> int:
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < minimum:
        raise BatailleInvalide(f"{ou} : entier au moins égal à {minimum} attendu")
    return valeur


def liste(valeur, ou, taille) -> list:
    if not isinstance(valeur, list) or len(valeur) != taille:
        raise BatailleInvalide(f"{ou} : liste de {taille} valeurs attendue")
    return valeur


def _fourchette(valeur, ou, entiere=False) -> tuple:
    bas, haut = liste(valeur, ou, _BORNES)
    if entiere:
        bas, haut = entier(bas, ou, 0), entier(haut, ou, 0)
    else:
        bas, haut = nombre(bas, ou), nombre(haut, ou)
    if haut < bas:
        raise BatailleInvalide(f"{ou} : la borne haute est sous la borne basse")
    return bas, haut


def lire_regles_du_champ(section) -> dict:
    """La section `[champ]` validée."""
    table(section, "champ", (*_POSITIFS, *_CHANCES, *_PAIRES, *_TABLES_PAR_RELIEF))
    regles = {nom: nombre(section[nom], f"champ.{nom}") for nom in _POSITIFS}
    regles.update({nom: nombre(section[nom], f"champ.{nom}", 0, 1, strict=False) for nom in _CHANCES})
    regles.update({nom: _fourchette(section[nom], f"champ.{nom}") for nom in _PAIRES})
    for nom in _TABLES_PAR_RELIEF:
        brut = table(section[nom], f"champ.{nom}", RELIEFS)
        regles[nom] = {r: _fourchette(brut[r], f"champ.{nom}.{r}", nom != "hauteur_m") for r in RELIEFS}
    for pas in ("pas_m", "pas_fin_m"):
        if regles["largeur_m"] % regles[pas] or regles["profondeur_m"] % regles[pas]:
            raise BatailleInvalide(f"champ.{pas} : la largeur et la profondeur en sont des multiples")
    return regles


def charger_regles_du_champ(chemin=None) -> dict:
    with open(chemin if chemin is not None else CHEMIN, "rb") as fichier:
        return lire_regles_du_champ(tomllib.load(fichier).get("champ"))


@dataclass(frozen=True, slots=True)
class Champ:
    """Un champ prêt à servir.

    `collines` : `(x, y, rayon, hauteur)` ; `bois` : `(x, y, rayon)` ; `eau` : None ou
    `(largeur, ((x, y), …))`. `terrain` (bits `BOIS` et `EAU`) et `hauteurs` sont la
    grille fine, ligne par ligne depuis le coin sud-ouest, que le moteur lit au nœud le
    plus proche. Devant une ville, `place` la décrit, `degats` dit ce que ses murs et ses
    portes ont déjà souffert, `((genre, rang, ce qu'il en reste), …)`, et `maisons` les lots
    debout d'une ville dessinée.
    """

    largeur_m: float
    profondeur_m: float
    saison: str
    sol: str
    relief: str
    pas_m: float
    collines: tuple
    bois: tuple
    eau: tuple | None
    pas_fin_m: float
    colonnes_fines: int
    terrain: bytes
    hauteurs: tuple
    place: object | None = None
    degats: tuple = ()
    maisons: tuple = ()

    def altitude(self, x, y) -> float:
        total = 0.0
        for cx, cy, rayon, hauteur in self.collines:
            total += hauteur / (1.0 + ((x - cx) * (x - cx) + (y - cy) * (y - cy)) / (rayon * rayon))
        return total

    def noeud(self, x, y) -> int:
        """L'indice du nœud de la grille fine le plus proche d'un point du champ."""
        inverse = 1.0 / self.pas_fin_m
        return (int((y + self.profondeur_m / _DEUX) * inverse + 1 / _DEUX) * self.colonnes_fines
                + int((x + self.largeur_m / _DEUX) * inverse + 1 / _DEUX))

    def en_document(self) -> dict:
        colonnes = int(self.largeur_m / self.pas_m) + 1
        lignes = int(self.profondeur_m / self.pas_m) + 1
        ouest, sud = -self.largeur_m / _DEUX, -self.profondeur_m / _DEUX
        altitude = self.altitude if self.place is None else lambda x, y: self.hauteurs[self.noeud(x, y)]
        document = {
            "largeur_m": self.largeur_m, "profondeur_m": self.profondeur_m, "saison": self.saison,
            "sol": self.sol, "relief": self.relief, "pas_m": self.pas_m, "colonnes": colonnes, "lignes": lignes,
            "altitudes_m": [round(altitude(ouest + i * self.pas_m, sud + j * self.pas_m), _DECIMALES)
                            for j in range(lignes) for i in range(colonnes)],
            "collines": [{"x_m": x, "y_m": y, "rayon_m": r, "hauteur_m": h} for x, y, r, h in self.collines],
            "bois": [{"x_m": x, "y_m": y, "rayon_m": r} for x, y, r in self.bois],
            "eau": None if self.eau is None else {"largeur_m": self.eau[0],
                                                  "points": [list(p) for p in self.eau[1]]},
        }
        if self.place is not None:
            document["place"] = self.place.en_document(self.degats, self.maisons)
        return document


def _distance_au_segment_carree(x, y, a, b) -> float:
    abx, aby = b[0] - a[0], b[1] - a[1]
    norme = abx * abx + aby * aby
    t = 0.0 if not norme else max(0.0, min(1.0, ((x - a[0]) * abx + (y - a[1]) * aby) / norme))
    dx, dy = x - a[0] - t * abx, y - a[1] - t * aby
    return dx * dx + dy * dy


def faire_champ(*, collines=(), bois=(), eau=None, saison="ete", sol="sec", relief="plaine", regles=None) -> Champ:
    """Un champ d'après ses formes : la grille fine s'en déduit."""
    regles = charger_regles_du_champ() if regles is None else regles
    largeur, profondeur, pas = regles["largeur_m"], regles["profondeur_m"], regles["pas_fin_m"]
    colonnes, terrain, hauteurs = _grille_fine(largeur, profondeur, pas, collines, bois, eau)
    return Champ(largeur, profondeur, saison, sol, relief, regles["pas_m"], tuple(collines), tuple(bois), eau,
                 pas, colonnes, terrain, tuple(hauteurs))


def _grille_fine(largeur, profondeur, pas, collines, bois, eau) -> tuple:
    """`(colonnes, terrain, hauteurs)` : ce que les formes du champ valent à chaque nœud."""
    colonnes, lignes = int(largeur / pas) + 1, int(profondeur / pas) + 1
    ouest, sud = -largeur / _DEUX, -profondeur / _DEUX
    xs = [ouest + i * pas for i in range(colonnes)]
    ys = [sud + j * pas for j in range(lignes)]
    hauteurs = [0.0] * (colonnes * lignes)
    for cx, cy, rayon, hauteur in collines:
        inverse = 1.0 / (rayon * rayon)
        carres = [(x - cx) * (x - cx) * inverse for x in xs]
        n = 0
        for y in ys:
            base = 1.0 + (y - cy) * (y - cy) * inverse
            for carre in carres:
                hauteurs[n] += hauteur / (base + carre)
                n += 1
    terrain = bytearray(colonnes * lignes)
    for cx, cy, rayon in bois:
        for j, y in enumerate(ys):
            reste = rayon * rayon - (y - cy) * (y - cy)
            if reste < 0:
                continue
            demi = math.sqrt(reste)
            for i in range(max(0, int((cx - demi - ouest) / pas)), min(colonnes, int((cx + demi - ouest) / pas) + 1 + 1)):
                if (xs[i] - cx) * (xs[i] - cx) <= reste:
                    terrain[j * colonnes + i] |= BOIS
    if eau is not None:
        lit = max(eau[0], pas) / _DEUX
        for a, b in zip(eau[1], eau[1][1:]):
            for j in range(max(0, int((min(a[1], b[1]) - lit - sud) / pas)),
                           min(lignes, int((max(a[1], b[1]) + lit - sud) / pas) + 1 + 1)):
                for i in range(max(0, int((min(a[0], b[0]) - lit - ouest) / pas)),
                               min(colonnes, int((max(a[0], b[0]) + lit - ouest) / pas) + 1 + 1)):
                    if _distance_au_segment_carree(xs[i], ys[j], a, b) <= lit * lit:
                        terrain[j * colonnes + i] |= EAU
    return colonnes, bytes(terrain), hauteurs


# --- Le champ d'un assaut ---------------------------------------------------------------

# La maille du relief d'une ville, celle que le document en sert, et ce qui arrondit la taille du champ.
_PAS_D_UNE_PLACE_M, _PAS_SERVI_M, _MULTIPLE_M = 25.0, 50.0, 100.0
# Autour d'une ville sans site, la terre est à plat jusqu'au mur, puis prend son relief sur tant de mètres ; les bois
# s'arrêtent à tant de mètres du mur.
_RAMPE_M, _CLAIRIERE_M = 250.0, 60.0
_RELIEFS_GARDES = 8


@functools.lru_cache(maxsize=_RELIEFS_GARDES)
def _sol_d_un_site(cell_id, demi, pas) -> tuple:
    """`(eau, colonnes, terrain, hauteurs)` d'un site dessiné : ils ne changent pas d'un assaut à l'autre."""
    from sim.site1400 import site_de
    site = site_de(cell_id)
    cours = site.document["eau"]
    eau = (float(cours["largeur_m"]), tuple((float(p[0]), float(p[1])) for p in cours["axe"]))
    colonnes, terrain, _plat = _grille_fine(demi + demi, demi + demi, pas, (), (), eau)
    place = site.hauteur(0.0, 0.0)
    return eau, colonnes, terrain, tuple(
        site.hauteur(i * pas - demi, j * pas - demi) - place for j in range(colonnes) for i in range(colonnes))


def champ_d_une_place(place, fiche_de_carte, jour_de_l_annee, marge_m, degats=(), maisons=(), regles=None) -> Champ:
    """Le champ d'un assaut : la place au milieu, `marge_m` mètres de campagne autour. Le relief d'un site dessiné est
    le sien ; ailleurs c'est celui du lieu (`champ_du_lieu`), tenu hors de la ville, ses bois et son eau de même."""
    regles = charger_regles_du_champ() if regles is None else regles
    entree, pas = place.entree, _PAS_D_UNE_PLACE_M
    demi = math.ceil((place.rayon + marge_m) / _MULTIPLE_M) * _MULTIPLE_M
    lieu = _formes_du_lieu(fiche_de_carte, entree.cell_id, 0, jour_de_l_annee, regles)
    if entree.dessinee:
        collines, bois = (), ()
        eau, colonnes, terrain, hauteurs = _sol_d_un_site(entree.cell_id, demi, pas)
    else:
        rayon, collines, ruisseau = place.rayon, lieu["collines"], lieu["eau"]
        bois = tuple(b for b in (_ecarter(b, rayon) for b in lieu["bois"]) if max(abs(b[0]), abs(b[1])) <= demi)
        eau = None if ruisseau is None else (ruisseau[0], tuple(
            (round(x + (rayon if x > 0 else -rayon), _DECIMALES), round(y * demi / (regles["profondeur_m"] / _DEUX), _DECIMALES))
            for x, y in ruisseau[1]))
        colonnes, terrain, hauteurs = _grille_fine(demi + demi, demi + demi, pas, collines, bois, eau)
        for n, haut in enumerate(hauteurs):
            x, y = n % colonnes * pas - demi, n // colonnes * pas - demi
            part = max(0.0, min(1.0, (math.sqrt(x * x + y * y) - rayon) / _RAMPE_M))
            hauteurs[n] = haut * part
        hauteurs = tuple(hauteurs)
    return Champ(demi + demi, demi + demi, lieu["saison"], lieu["sol"], lieu["relief"], _PAS_SERVI_M, collines, bois,
                 eau, pas, colonnes, terrain, hauteurs, place, tuple(degats), tuple(maisons))


def _ecarter(bois, rayon) -> tuple:
    """Un bois repoussé hors de la clairière d'une ville."""
    x, y, large = bois
    loin = math.sqrt(x * x + y * y)
    voulu = rayon + large + _CLAIRIERE_M
    if loin >= voulu:
        return bois
    if not loin:
        return voulu, 0.0, large
    return round(x * voulu / loin, _DECIMALES), round(y * voulu / loin, _DECIMALES), large


def saison_du_jour(jour_de_l_annee) -> str:
    for fin, saison in _FINS_DE_SAISON:
        if jour_de_l_annee <= fin:
            return saison
    return SAISONS[0]


def _compte(rng, fourchette) -> int:
    bas, haut = fourchette
    return bas + min(haut - bas, int(rng.random() * (haut - bas + 1)))


def _tirer(rng, bas, haut) -> float:
    return round(rng.uniform(bas, haut), _DECIMALES)


def _sol(fiche, cell_id, rang, jour, saison, regles) -> str:
    rng = random.Random(f"sol:{cell_id}:{rang}:{jour}")
    nord = fiche["climat"]["duree_jour_solstice_ete_h"] >= regles["latitude_neige_h"]
    haut = fiche["relief"] in ("montagne", "haute_montagne")
    if saison == SAISONS[0] and (nord or haut) and rng.random() < regles["chance_de_neige"]:
        return "neige"
    chance = regles[f"chance_de_boue_{saison}"]
    mouille = fiche["pluie_mm_par_an"] >= regles["pluie_boue_mm_par_an"] or fiche["relief"] == "marais"
    return "boue" if rng.random() < (chance if mouille else chance / _DEUX) else "sec"


def champ_du_lieu(fiche_de_carte, cell_id, rang, jour_de_l_annee, regles=None) -> Champ:
    """Le champ du lieu `(cell_id, rang)` au jour donné, d'après la fiche de carte de sa cellule."""
    regles = charger_regles_du_champ() if regles is None else regles
    return faire_champ(**_formes_du_lieu(fiche_de_carte, cell_id, rang, jour_de_l_annee, regles), regles=regles)


def _formes_du_lieu(fiche_de_carte, cell_id, rang, jour_de_l_annee, regles) -> dict:
    """Les collines, les bois, l'eau et le temps d'un lieu : ce que `faire_champ` met en grille."""
    relief = fiche_de_carte["relief"]
    if relief not in RELIEFS:
        raise BatailleInvalide(f"relief inconnu : {relief!r}")
    rng = random.Random(f"champ:{cell_id}:{rang}")
    demi_l, demi_p = regles["largeur_m"] / _DEUX, regles["profondeur_m"] / _DEUX
    collines = tuple(
        (_tirer(rng, -demi_l, demi_l), _tirer(rng, -demi_p, demi_p), _tirer(rng, *regles["colline_rayon_m"]),
         _tirer(rng, *regles["hauteur_m"][relief]))
        for _ in range(_compte(rng, regles["collines"][relief])))
    nombre_de_bois = _compte(rng, regles["bois"][relief])
    if fiche_de_carte["part_cultivee"] >= regles["part_cultivee_sans_bois"]:
        nombre_de_bois = max(0, nombre_de_bois - 1)
    bois = tuple((_tirer(rng, -demi_l, demi_l), _tirer(rng, -demi_p, demi_p), _tirer(rng, *regles["bois_rayon_m"]))
                 for _ in range(nombre_de_bois))
    mouille = (fiche_de_carte["crue_mm_par_an"] >= regles["crue_du_ruisseau_mm"]
               or fiche_de_carte["pluie_mm_par_an"] >= regles["pluie_du_ruisseau_mm"])
    eau = None
    if rng.random() < regles["chance_de_ruisseau_mouille" if mouille else "chance_de_ruisseau_sec"]:
        eau = _ruisseau(rng, regles, demi_p)
    saison = saison_du_jour(jour_de_l_annee)
    sol = _sol(fiche_de_carte, cell_id, rang, jour_de_l_annee, saison, regles)
    return {"collines": collines, "bois": bois, "eau": eau, "saison": saison, "sol": sol, "relief": relief}


def _ruisseau(rng, regles, demi_p) -> tuple:
    """Un ruisseau du sud au nord ou de biais, d'un seul côté du milieu du champ."""
    cote = 1.0 if rng.random() < 1 / _DEUX else -1.0
    proche, loin = regles["ruisseau_ecart_du_milieu_m"]
    pied = rng.uniform(proche, loin)
    biais = rng.uniform(-regles["ruisseau_biais_m"], regles["ruisseau_biais_m"])
    largeur = _tirer(rng, *regles["ruisseau_largeur_m"])
    points = []
    for i in range(_POINTS_DU_RUISSEAU):
        part = i / (_POINTS_DU_RUISSEAU - 1)
        ecart = max(proche * _PART_DU_BIAIS_GARDEE, pied + biais * part + rng.uniform(-proche, proche) / _DEUX / _DEUX)
        points.append((round(cote * ecart, _DECIMALES), round(demi_p * (_DEUX * part - 1), _DECIMALES)))
    return largeur, tuple(points)
