"""Le site d'une ville de 1400 dessinée en entier : relief, eau, rues, lots, murs, forteresse.

Vue pure, comme `ville1400` : le site est figé dans `data/sites/`, le monde ne le stocke pas et le tick
ne le lit pas. Une cellule sans site garde la ville abstraite de `ville1400`. Le site dit ce qui
pourrait se bâtir et dans quel ordre ; les foyers servis par le monde disent ce qui l'est.
"""

import bisect
import functools
import itertools
import json
import math
import pathlib
from types import SimpleNamespace

import sim.constants as _constantes

_DOSSIER = pathlib.Path(__file__).parent.parent / "data" / "sites"
_PARTIES = ("village", "enceinte", "forteresse")
_DECIMETRES = 10
_MILIEU = 0.5
_DENSITE_PLEINE = 9  # le chiffre d'une case toute couverte d'arbres
# Ce que dit une case du terrain : une pente qu'on ne bâtit pas, un sol à bâtir, l'eau et ses berges.
PENTE, SOL, EAU = "012"


class SiteInvalide(ValueError):
    """La donnée d'un site manque ou se contredit : la ville ne se devine pas."""


class Site:
    """Un site lu et vérifié. `document` est la donnée telle quelle ; le reste s'en déduit."""

    def __init__(self, document, nom):
        self.document = document
        self.nom = nom
        self._bases = {}
        for cle in ("cell_id", "seuils", "pente_max", "relief", "couvert", "carriere", "eau", "place", "rues", "enceintes", "forteresse", "zones", "lots"):
            if cle not in document:
                raise SiteInvalide(f"site {nom} : champ {cle} absent")
        for partie in _PARTIES:
            if partie not in document["seuils"]:
                raise SiteInvalide(f"site {nom} : seuil {partie} absent")
        relief = document["relief"]
        self.pas, self.cote, (self.x0, self.y0) = relief["pas"], relief["cote"], relief["coin"]
        self.hauteurs = [[v + relief["bas_dm"] for v in itertools.accumulate(ligne)] for ligne in relief["lignes"]]
        if len(self.hauteurs) != self.cote or any(len(ligne) != self.cote for ligne in self.hauteurs):
            raise SiteInvalide(f"site {nom} : relief de {self.cote} points de côté attendu")
        champs = document["lots"]["champs"]
        self.lots = tuple(SimpleNamespace(rang=rang, **dict(zip(champs, ligne)))
                          for rang, ligne in enumerate(document["lots"]["lignes"]))
        if not self.lots or any(lot.foyers < 1 for lot in self.lots):
            raise SiteInvalide(f"site {nom} : lots absents, ou lot sans foyer")
        if any(not 0 <= getattr(lot, "zone", -1) < len(document["zones"]) for lot in self.lots):
            raise SiteInvalide(f"site {nom} : lot hors de toute zone")

    # ---------- Le terrain ----------

    def hauteur(self, x, y):
        """L'altitude en mètres, entre les quatre points voisins ; au-delà du site, celle de son bord."""
        dernier = self.cote - 1
        u = min(max((x - self.x0) / self.pas, 0), dernier)
        v = min(max((y - self.y0) / self.pas, 0), dernier)
        i, j = min(int(u), dernier - 1), min(int(v), dernier - 1)
        fu, fv = u - i, v - j
        bas, haut = self.hauteurs[j], self.hauteurs[j + 1]
        return ((bas[i] * (1 - fu) + bas[i + 1] * fu) * (1 - fv) + (haut[i] * (1 - fu) + haut[i + 1] * fu) * fv) / _DECIMETRES

    def pente(self, x, y):
        """La pente du terrain : mètres montés par mètre parcouru, dans le sens le plus raide."""
        p = self.pas * _MILIEU
        return math.hypot(self.hauteur(x + p, y) - self.hauteur(x - p, y), self.hauteur(x, y + p) - self.hauteur(x, y - p)) / self.pas

    @functools.cached_property
    def terrain(self):
        """Une ligne de texte par rangée de cases, du sud au nord : `PENTE`, `SOL` ou `EAU`."""
        cases, limite = [], self.document["pente_max"] * _DECIMETRES * self.pas / _MILIEU
        for bas, haut in zip(self.hauteurs, self.hauteurs[1:]):
            # Les quatre coins d'une case donnent sa pente : deux fois la montée moyenne, dans chaque sens.
            cases.append([SOL if math.hypot(b - a + d - c, c - a + d - b) <= limite else PENTE
                          for a, b, c, d in zip(bas, bas[1:], haut, haut[1:])])
        for i, j in self._le_long(self.document["eau"]["axe"], self.document["eau"]["largeur_m"] * _MILIEU + self.document["eau"]["berge_m"]):
            cases[j][i] = EAU
        return tuple("".join(ligne) for ligne in cases)

    def _case(self, x, y):
        return math.floor((x - self.x0) / self.pas), math.floor((y - self.y0) / self.pas)

    def _dans(self, i, j):
        return 0 <= i < self.cote - 1 and 0 <= j < self.cote - 1

    def _le_long(self, points, rayon):
        """Les cases dont le milieu est à moins de `rayon` d'une ligne brisée, ou d'un point seul."""
        vues = set()
        for a, b in zip(points, points[1:] or points):
            (i0, j0), (i1, j1) = self._case(min(a[0], b[0]) - rayon, min(a[1], b[1]) - rayon), self._case(max(a[0], b[0]) + rayon, max(a[1], b[1]) + rayon)
            dx, dy = b[0] - a[0], b[1] - a[1]
            carre = dx * dx + dy * dy
            for j in range(j0, j1 + 1):
                y = self.y0 + (j + _MILIEU) * self.pas - a[1]
                for i in range(i0, i1 + 1):
                    x = self.x0 + (i + _MILIEU) * self.pas - a[0]
                    t = min(max((x * dx + y * dy) / carre, 0), 1) if carre else 0
                    if self._dans(i, j) and math.hypot(x - t * dx, y - t * dy) <= rayon:
                        vues.add((i, j))
        return vues

    def _dedans(self, contour):
        """Les cases dont le milieu est dans le contour."""
        xs, ys = [p[0] for p in contour], [p[1] for p in contour]
        (i0, j0), (i1, j1) = self._case(min(xs), min(ys)), self._case(max(xs), max(ys))
        cotes = tuple(zip(contour, (*contour[1:], contour[0])))
        for j in range(j0, j1 + 1):
            y = self.y0 + (j + _MILIEU) * self.pas
            coupes = [a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in cotes if (a[1] > y) != (b[1] > y)]
            for i in range(i0, i1 + 1):
                x = self.x0 + (i + _MILIEU) * self.pas
                if self._dans(i, j) and sum(c > x for c in coupes) & 1:
                    yield i, j

    def refus_du_terrain(self, points, contour):
        """Pourquoi le terrain refuse ce contour, ou cette ligne ; None s'il l'accepte."""
        for a, b in zip(points, (*points[1:], points[0]) if contour else points[1:]):
            n = max(1, math.ceil(math.dist(a, b) / self.pas))
            for k in range(n + 1):
                x, y = a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n
                i, j = self._case(x, y)
                if not self._dans(i, j):
                    return f"hors du site, en ({x:.0f}, {y:.0f})"
                if self.terrain[j][i] == EAU:
                    return f"dans l'eau, en ({x:.0f}, {y:.0f})"
                if self.terrain[j][i] == PENTE:
                    return f"pente trop raide, en ({x:.0f}, {y:.0f})"
        return None

    # ---------- Les bois ----------

    @functools.cached_property
    def futaie(self):
        """Les cases boisées, de la plus proche de la place à la plus lointaine : leur milieu, et les m² de futaie pleine qu'elles portent."""
        bois, cases = self.document["couvert"], []
        for j, ligne in enumerate(bois["lignes"]):
            for i, densite in enumerate(ligne):
                if int(densite) >= bois["bois_des"]:
                    x, y = bois["coin"][0] + (i + _MILIEU) * bois["pas"], bois["coin"][1] + (j + _MILIEU) * bois["pas"]
                    cases.append((x * x + y * y, x, y, int(densite) * bois["pas"] * bois["pas"] / _DENSITE_PLEINE))
        return tuple((x, y, m2) for _loin, x, y, m2 in sorted(cases))

    @functools.cached_property
    def futaie_m2(self):
        """Le cumul des m² de futaie pleine, dans le même ordre ; le dernier est tout le bois du site."""
        return tuple(itertools.accumulate(m2 for _x, _y, m2 in self.futaie))

    def lisiere(self, coupe_m2):
        """La case qu'on coupe quand `coupe_m2` le sont déjà : la première encore debout, sinon la dernière."""
        return self.futaie[min(bisect.bisect_right(self.futaie_m2, coupe_m2), len(self.futaie) - 1)][:-1]

    # ---------- La ville des foyers servis ----------

    def parties(self, n_foyers):
        """Ce que cette ville a au premier jour : le bourg toujours, le reste au-dessus de son seuil."""
        return tuple(p for p in _PARTIES if n_foyers >= self.document["seuils"][p])

    @staticmethod
    def rectangle(lot, profondeur, serre_a=0, serre_b=0):
        """Les quatre coins du lot sur cette profondeur, depuis sa façade, vue de la rue de gauche à droite.

        `serre_a` et `serre_b` rapprochent les deux coins du fond : le long d'une rue courbe, deux mitoyennes
        partagent un mur de biais."""
        dx, dy = lot.bx - lot.ax, lot.by - lot.ay
        longueur = math.hypot(dx, dy)
        ux, uy = dx / longueur, dy / longueur
        nx, ny = -uy * profondeur, ux * profondeur
        n = _constantes.SNAPSHOT_FLOAT_DECIMALS
        return [[round(x, n), round(y, n)] for x, y in
                ((lot.ax, lot.ay), (lot.bx, lot.by), (lot.bx + nx - ux * serre_b, lot.by + ny - uy * serre_b), (lot.ax + nx + ux * serre_a, lot.ay + ny + uy * serre_a))]

    def emprise(self, lot):
        """Le sol que prend la maison du lot, mur mitoyen compris."""
        return self.rectangle(lot, lot.profondeur_m, lot.serre_a, lot.serre_b)

    def lots_ouverts(self, n_foyers):
        """Les lots de cette ville, bâtis ou non, dans l'ordre où elle se bâtit."""
        parties = self.parties(n_foyers)
        return [lot for lot in self.lots if lot.quartier not in _PARTIES or lot.quartier in parties]

    def base(self, n_foyers):
        """La ville au premier jour, au contrat de `ville1400` : place, rues en segments, maisons et leurs foyers.

        Les lots se bâtissent dans leur ordre jusqu'au dernier foyer. S'il en reste, les maisons se serrent, un
        foyer de plus chacune à chaque tour. Le site ne change pas : une ville déjà rangée se rend telle quelle."""
        if n_foyers not in self._bases:
            self._bases[n_foyers] = {"place": self.document["place"], "rues": self._segments(n_foyers), "maisons": self._maisons(n_foyers)}
        return dict(self._bases[n_foyers])

    def _maisons(self, n_foyers):
        maisons, reste = [], n_foyers
        for lot in self.lots_ouverts(n_foyers):
            if reste == 0:
                break
            foyers = min(lot.foyers, reste)
            maisons.append({"emprise": self.emprise(lot), "foyers": foyers, "lot": lot.rang})
            reste -= foyers
        tours, plus_un = divmod(reste, len(maisons)) if maisons else (0, 0)
        for rang, maison in enumerate(maisons):
            maison["foyers"] += tours + (1 if rang < plus_un else 0)
        return maisons

    def _segments(self, n_foyers):
        """Les rues, bout par bout : tout ce qui n'est pas une ruelle est une rue principale, qui dit la voisine où elle mène."""
        parties, rues = self.parties(n_foyers), []
        for rue in self.document["rues"]:
            if rue["quartier"] in _PARTIES and rue["quartier"] not in parties:
                continue
            genre = {"sorte": "ruelle"} if rue["sorte"] == "ruelle" else {"sorte": "principale", "vers_cell_id": rue["vers"][0] if rue["vers"] else None}
            rues += [{"points": [[a[0], a[1]], [b[0], b[1]]], "largeur_m": rue["largeur_m"], "nom": rue["nom"], **genre} for a, b in zip(rue["axe"], rue["axe"][1:])]
        return rues

    def libre(self, n_foyers):
        """Ce qui reste à bâtir au premier jour, en mètres carrés : tout le terrain autour de la ville, puis dans ses murs."""
        doc, pris = self.document, set()
        parties, rayon = self.parties(n_foyers), doc["rayon_a_batir_m"]
        for maison in self.base(n_foyers)["maisons"]:
            lot = self.lots[maison["lot"]]
            pris.update(self._dedans(self.rectangle(lot, lot.fond_m)))
        for contour in (doc["place"], *(c["contour"] for c in doc["champs"])):
            pris.update(self._dedans(contour))
        for rue in doc["rues"]:
            pris.update(self._le_long(rue["axe"], max(rue["largeur_m"], self.pas) * _MILIEU))
        for commun in doc["communs"]:
            pris.update(self._le_long([(commun["x"], commun["y"])], commun["rayon_m"]))
        if "forteresse" in parties:
            pris.update(self._dedans(doc["forteresse"]["cour"]))
        murs = doc["enceintes"][0]["contour"]
        if "enceinte" in parties:
            pris.update(self._le_long(murs, self.pas))
        bois = doc["couvert"]
        for j, ligne in enumerate(bois["lignes"]):
            for i, densite in enumerate(ligne):
                if int(densite) >= bois["bois_des"]:
                    x, y = bois["coin"][0] + i * bois["pas"], bois["coin"][1] + j * bois["pas"]
                    pris.update(self._dedans([(x, y), (x + bois["pas"], y), (x + bois["pas"], y + bois["pas"]), (x, y + bois["pas"])]))
        dans_les_murs = set(self._dedans(murs))
        compte = dict.fromkeys(("a_batir_m2", "libre_m2", "a_batir_dans_les_murs_m2", "libre_dans_les_murs_m2"), 0)
        for j, ligne in enumerate(self.terrain):
            for i, case in enumerate(ligne):
                if case != SOL or math.hypot(self.x0 + (i + _MILIEU) * self.pas, self.y0 + (j + _MILIEU) * self.pas) > rayon:
                    continue
                for cle, compter in (("a_batir_m2", True), ("libre_m2", (i, j) not in pris), ("a_batir_dans_les_murs_m2", (i, j) in dans_les_murs),
                                     ("libre_dans_les_murs_m2", (i, j) in dans_les_murs and (i, j) not in pris)):
                    compte[cle] += self.pas * self.pas if compter else 0
        return compte

    def sortie(self, base, angle, largeur_m):
        """D'où une route neuve quitte la ville dans cette direction : au-delà de la dernière maison et du dernier mur."""
        ux, uy, loin = math.cos(angle), math.sin(angle), 0
        for maison in base["maisons"]:
            for x, y in maison["emprise"]:
                le_long, ecart = x * ux + y * uy, abs(y * ux - x * uy)
                if ecart <= largeur_m + self.pas and le_long > loin:
                    loin = le_long
        contour = self.document["enceintes"][0]["contour"]
        for a, b in zip(contour, contour[1:]):
            ea, eb = a[1] * ux - a[0] * uy, b[1] * ux - b[0] * uy
            if (ea > 0) != (eb > 0):
                t = ea / (ea - eb)
                loin = max(loin, (a[0] + (b[0] - a[0]) * t) * ux + (a[1] + (b[1] - a[1]) * t) * uy)
        loin += self.pas
        return (loin * ux, loin * uy), (ux, uy)


@functools.lru_cache(maxsize=None)
def _sites():
    """Les sites livrés, par cellule. Deux sites pour une cellule se refusent."""
    sites = {}
    for chemin in sorted(_DOSSIER.glob("*.json")):
        site = Site(json.loads(chemin.read_text(encoding="utf-8")), chemin.stem)
        cell_id = site.document["cell_id"]
        if cell_id in sites:
            raise SiteInvalide(f"site {site.nom} : la cellule {cell_id} a déjà le site {sites[cell_id].nom}")
        sites[cell_id] = site
    return sites


def villes_dessinees():
    """Les cellules qui ont une ville dessinée en entier, triées."""
    return tuple(sorted(_sites()))


def site_de(cell_id):
    """Le site de la cellule, ou None quand elle garde la ville abstraite."""
    return _sites().get(cell_id)


def document_du_site(cell_id, n_foyers):
    """Ce que le service donne à Unity : la donnée du site, le terrain à bâtir et ce que cette ville a au premier jour."""
    site = site_de(cell_id)
    if site is None:
        return None
    parties = site.parties(n_foyers)
    return {**site.document,
            "terrain": {"coin": [site.x0, site.y0], "pas": site.pas, "lignes": list(site.terrain)},
            "premier_jour": {"foyers": n_foyers, "parties": list(parties), "forteresse": 1 if "forteresse" in parties else 0,
                             "enceinte": 1 if "enceinte" in parties else 0, **site.libre(n_foyers)}}
