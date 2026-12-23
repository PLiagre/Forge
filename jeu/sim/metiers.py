"""Les métiers d'une ville dessinée : des foyers logés dans leur atelier, leurs matières, leurs biens et leurs usages.

Chaque échoppe de la ville porte un métier : un atelier (moulin, four, scierie, forge, tannerie, tissage) ou une
boutique de marchands. Les communs du site, moulin et four banal, travaillent dès le premier jour, et la halle garde
tout ce qui attend. Chaque jour, un atelier ouvre s'il manque de son bien à la halle ; ses foyers quittent alors les
champs, et leur journée se partage entre chercher la matière, la façonner et porter le bien à la halle. Les distances
de la ville comptent donc : la halle, la porte, la rivière, le bois.

`World.metiers` garde, par ville, ce qui attend à la halle, ce que les habitants de chaque lieu ont en service, et ce
qu'on a tiré de chaque source. Les ateliers eux-mêmes se relisent sur la cité (`sim.cite`). Rien n'entre au panier de
la cellule, où la fabrication le façonnerait : seul le grain passe d'un panier à l'autre. Un bien fini par servir :
posé en modificateurs à la mesure de ce que les habitants en ont, il change un taux du moteur, puis il s'use.
"""
from dataclasses import dataclass, field, replace
import functools
import math
from pathlib import Path
import tomllib
from types import MappingProxyType, SimpleNamespace

import sim.constants as _constantes
from sim import modificateurs as _modificateurs
from sim.flux import jour_courant, noter_droits
from sim.foyers import ranger_en_foyers
from sim.model import (_NoBadSpatialField, contenus_des_paniers, ecrire_habitants_par_metier,
                       ecrire_stock_marchandise, lire_habitants_par_metier)
from sim.site1400 import site_de, villes_dessinees

_CHEMIN = Path(__file__).parents[1] / "data" / "metiers.toml"
SOURCE = "atelier"
GRAIN = "grain"                                     # la nourriture du panier, telle qu'un moulin la prend
FUTAIE, MINE, PAYS = "futaie", "mine", "pays"
SOURCES = (FUTAIE, MINE, PAYS)
SEMES, PORTE, RIVIERE, RUELLES = "semes", "porte", "riviere", "ruelles"
PLACES = (SEMES, PORTE, RIVIERE, RUELLES)
HALLE_PLEINE, SANS_MATIERE, SANS_BRAS, HORS_LES_MURS, SANS_CHALANDS = "halle_pleine", "sans_matiere", "sans_bras", "hors_les_murs", "sans_chalands"
# Ces grandeurs se lisent au bourg seul : les villages ne les portent pas.
_LUES_AU_BOURG = ("commerce",)
# La trigonométrie d'une distance ne rend pas le même dernier bit partout ; une couverture se dit au centième.
_DECIMALES, _DECIMALES_D_UNE_PART, _DECIMALES_D_UN_EFFET = 6, 2, 4
_MILIEU = 0.5
# Combien de places et de villes on garde en mémoire : la lisière du bois et le nombre des foyers les renouvellent.
_PLACES_GARDEES, _VILLES_GARDEES = 1 << 14, 1 << 6


class MetiersInvalides(ValueError):
    """Une donnée des métiers que le monde refuse, avec sa raison."""


# ---------- Les données ----------

def _positif(table, cle, ou, nul=False):
    valeur = table.get(cle)
    if (isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur)
            or valeur < 0 or (valeur == 0 and not nul)):
        raise MetiersInvalides(f"{ou}.{cle} : nombre fini et positif attendu, reçu {valeur!r}")
    return valeur


def _part(table, cle, ou):
    valeur = _positif(table, cle, ou, nul=True)
    if valeur > 1:
        raise MetiersInvalides(f"{ou}.{cle} : une part de 0 à 1 attendue, reçu {valeur!r}")
    return valeur


def lire_regles(document, grandeurs=None):
    """Valide un document déjà lu : chaque atelier a une matière qui existe et un bien qui sert, chaque effet une grandeur lue."""
    grandeurs = _modificateurs.charger_donnees().grandeurs if grandeurs is None else grandeurs
    for cle in ("journee", "halle", "droits", "matieres", "biens", "ateliers", "marchands", "depart", "ia"):
        if cle not in document:
            raise MetiersInvalides(f"metiers.toml : table {cle} absente")
    for cle in ("bras_par_foyer", "allers_a_la_halle", "km_a_pied_par_jour", "portage_kg_km"):
        _positif(document["journee"], cle, "journee")
    for cle in ("garde_jours", "vente_kg_par_foyer", "reserve_du_village_jours"):
        _positif(document["halle"], cle, "halle")
    for cle in ("ecoulement_par_jour", "part_a_vendre"):
        _part(document["halle"], cle, "halle")
    for cle in ("mouture", "fournage", "leyde"):
        _part(document["droits"], cle, "droits")
    if _part(document["ia"], "urgente_a", "ia") > _part(document["ia"], "pourvue_a", "ia"):
        raise MetiersInvalides("ia.urgente_a : au plus pourvue_a")
    _positif(document["marchands"], "foyers_servis", "marchands")
    matieres, biens, ateliers = document["matieres"], document["biens"], document["ateliers"]
    for nom, m in matieres.items():
        if m.get("source") not in SOURCES:
            raise MetiersInvalides(f"matieres.{nom}.source : {m.get('source')!r} inconnue ({', '.join(SOURCES)})")
        _positif(m, "garde_jours", f"matieres.{nom}")
        if m["source"] != FUTAIE:
            _positif(m, "kg_par_journee", f"matieres.{nom}")
            _positif(m, "km", f"matieres.{nom}", nul=True)
        if m["source"] == MINE:
            _positif(m, "gisement_kg", f"matieres.{nom}")
        if m["source"] == PAYS:
            _positif(m, "par_km2_et_par_an", f"matieres.{nom}")
    for nom, b in biens.items():
        if b.get("par_habitant_kg"):
            for cle in ("par_habitant_kg", "dure_jours"):
                _positif(b, cle, f"biens.{nom}")
            _part(b, "villages", f"biens.{nom}")
            if not b.get("effets") or not b.get("effet"):
                raise MetiersInvalides(f"biens.{nom} : aucun effet, un bien sans usage n'existe pas")
            for grandeur, valeur in b["effets"].items():
                if grandeur not in grandeurs or not grandeurs[grandeur].lue:
                    raise MetiersInvalides(f"biens.{nom}.effets : grandeur {grandeur!r} que le moteur ne lit pas")
                if not isinstance(valeur, (int, float)) or not -1 < valeur or not valeur:
                    raise MetiersInvalides(f"biens.{nom}.effets.{grandeur} : un taux non nul au-dessus de −1 attendu, reçu {valeur!r}")
        elif not any(nom in a["matieres"] for a in ateliers.values()):
            raise MetiersInvalides(f"biens.{nom} : ni habitant ni atelier ne s'en sert, un bien sans usage n'existe pas")
    for nom in matieres:
        if sum(nom in a["matieres"] for a in ateliers.values()) != 1:
            raise MetiersInvalides(f"matieres.{nom} : un atelier et un seul la travaille, attendu")
    faits, noms = [], [document["marchands"]["metier"]]
    for usage, a in ateliers.items():
        if a.get("produit") not in biens:
            raise MetiersInvalides(f"ateliers.{usage}.produit : bien {a.get('produit')!r} inconnu")
        _positif(a, "facon_journees_par_kg", f"ateliers.{usage}")
        if not a.get("matieres"):
            raise MetiersInvalides(f"ateliers.{usage}.matieres : aucune, un bien ne sort pas de rien")
        for m in a["matieres"]:
            _positif(a["matieres"], m, f"ateliers.{usage}.matieres")
            if m != GRAIN and m not in matieres and m not in faits:
                raise MetiersInvalides(f"ateliers.{usage}.matieres : {m!r} ne vient de nulle part, ou se fait plus tard dans la journée")
        faits.append(a["produit"])
        noms.append(a["metier"])
    if sorted(faits) != sorted(biens) or len(set(noms)) != len(noms):
        raise MetiersInvalides("ateliers : un atelier par bien, et un métier par atelier, attendus")
    for table in ("communs", "parts", "places", "rues"):
        for cle, usage in document["depart"][table].items():
            if (usage if table == "rues" else cle) not in ateliers:
                raise MetiersInvalides(f"depart.{table} : atelier inconnu, {cle!r} = {usage!r}")
    if math.fsum(_part(document["depart"]["parts"], u, "depart.parts") for u in document["depart"]["parts"]) > 1:
        raise MetiersInvalides("depart.parts : leur somme passe 1")
    if set(document["depart"]["places"]) != set(document["depart"]["parts"]) or set(document["depart"]["places"].values()) - set(PLACES):
        raise MetiersInvalides(f"depart.places : une place par part attendue, parmi {', '.join(PLACES)}")
    return SimpleNamespace(**document)


@functools.lru_cache(maxsize=None)
def charger_regles():
    """Les chiffres des métiers, lus et vérifiés une fois : le tick, les prévisions et l'IA partagent les mêmes."""
    with open(_CHEMIN, "rb") as fichier:
        return lire_regles(tomllib.load(fichier))


def usages() -> dict:
    """usage → les mots d'un atelier (`nom`, `dit`), pour ceux qui bâtissent la ville."""
    return {u: {"nom": a["nom"], "dit": a["dit"]} for u, a in charger_regles().ateliers.items()}


# ---------- L'état ----------

@dataclass(frozen=True)
class Metiers(_NoBadSpatialField):
    """Ce que les métiers d'une ville ont en main au soir du dernier jour.

    `halle` : bien ou matière → kilos qui attendent à la halle. `en_service` : bien → kilos chez les habitants, un
    compte par lieu de la cellule, dans l'ordre des rangs. `tires` : matière → kilos sortis de leur source depuis
    1400. `ouverts` : les ateliers au travail le dernier jour, `(usage, place, foyers, kilos faits)`. `arrets` :
    usage → pourquoi les autres n'ont pas ouvert, `(raison, matière ou None)`.
    """

    halle: dict
    en_service: dict
    tires: dict
    ouverts: tuple = ()
    arrets: dict = field(default_factory=dict)

    def en_document(self) -> dict:
        return {"halle": dict(sorted(self.halle.items())),
                "en_service": {b: list(kg) for b, kg in sorted(self.en_service.items())},
                "tires": dict(sorted(self.tires.items())), "ouverts": [list(o) for o in self.ouverts],
                "arrets": {u: list(a) for u, a in sorted(self.arrets.items())}}


@dataclass(frozen=True)
class Atelier:
    """Un atelier tel qu'il est aujourd'hui, à sa place. `place` : son lot, ou le nom du commun.

    `journees` : ce que ses bras travaillent en un jour, une fois ôtés leurs allers à la halle. `facon` : les journées
    d'un kilo fait et porté à la halle, eau comprise. `chercher` : matière → les journées d'un kilo de matière rendu là.
    """

    usage: str
    place: object
    foyers: int
    journees: float
    facon: float
    chercher: tuple
    par_kg: float
    dans_les_murs: bool

    @property
    def kg_par_jour(self) -> float:
        return self.journees / self.par_kg


# ---------- Les places de la ville ----------

def _au_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    carre = dx * dx + dy * dy
    t = min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / carre, 0), 1) if carre else 0
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def _a_la_ligne(p, ligne):
    return min(_au_segment(p, a, b) for a, b in zip(ligne, ligne[1:]))


def _dedans(p, contour):
    coupes = [a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
              for a, b in zip(contour, (*contour[1:], contour[0])) if (a[1] > p[1]) != (b[1] > p[1])]
    return sum(c > p[0] for c in coupes) & 1 == 1


def facade(lot):
    """Le milieu de la façade d'un lot : d'où partent les pas de ceux qui y vivent."""
    return (lot.ax + lot.bx) * _MILIEU, (lot.ay + lot.by) * _MILIEU


def commun(site, sorte):
    """Le premier commun de cette sorte sur le site (`halle`, `moulin`, `four`), ou None."""
    return next((c for c in site.document["communs"] if c["sorte"] == sorte), None)


@functools.lru_cache(maxsize=None)
def _metres(cell_id, enceinte, ou):
    """D'un point de la ville : les mètres à la halle, à la porte la plus proche et à la rivière, et s'il est dans les murs."""
    site = site_de(cell_id)
    halle = commun(site, "halle")
    halle = (halle["x"], halle["y"]) if halle else (0, 0)
    murs = site.document["enceintes"][enceinte - 1] if enceinte else None
    portes = [(p["x"], p["y"]) for p in murs["portes"]] if murs else [halle]
    return SimpleNamespace(halle=math.dist(ou, halle), porte=min(math.dist(ou, p) for p in portes),
                           riviere=_a_la_ligne(ou, site.document["eau"]["axe"]),
                           dans_les_murs=bool(murs) and _dedans(ou, murs["contour"]))


@functools.lru_cache(maxsize=_PLACES_GARDEES)
def _poste(cell_id, enceinte, usage, ou, lisiere):
    """Ce qu'une journée donne à cet atelier, à cet endroit : la part utile de la journée, et les journées d'un kilo."""
    from sim.cite import charger_regles as regles_de_la_cite
    regles, cite = charger_regles(), regles_de_la_cite()
    metres, atelier = _metres(cell_id, enceinte, ou), regles.ateliers[usage]

    def km(m):
        return round(m * cite.charroi["detour"] / _constantes.METRES_PAR_KM, _DECIMALES)

    portage, charroi = regles.journee["portage_kg_km"], cite.charroi["kg_km_par_journee"]
    utile = max(0.0, 1 - regles.journee["allers_a_la_halle"] * (km(metres.halle) + km(metres.halle)) / regles.journee["km_a_pied_par_jour"])
    facon = (atelier["facon_journees_par_kg"] + km(metres.halle) / portage
             + atelier.get("eau_kg_par_kg", 0) * km(metres.riviere) / portage)
    chercher = []
    for nom in atelier["matieres"]:
        matiere = regles.matieres.get(nom)
        if matiere is None:  # le grain des greniers et la farine attendent en ville
            chercher.append((nom, km(metres.halle) / charroi))
        elif matiere["source"] == FUTAIE:
            chercher.append((nom, 1 / cite.bois["kg_par_journee"] + km(math.dist(ou, lisiere)) / charroi))
        else:
            chercher.append((nom, 1 / matiere["kg_par_journee"] + (matiere["km"] + km(metres.porte)) / charroi))
    par_kg = facon + math.fsum(atelier["matieres"][nom] * journees for nom, journees in chercher)
    return SimpleNamespace(utile=utile, facon=facon, chercher=tuple(chercher), par_kg=par_kg, dans_les_murs=metres.dans_les_murs)


def _lisiere(ville):
    """La case de futaie qu'on coupe aujourd'hui."""
    from sim.cite import charger_regles as regles_de_la_cite
    return ville.site.lisiere(ville.cite.bois_coupe_kg / regles_de_la_cite().bois["kg_par_m2"])


def _a_sa_place(cell_id, enceinte, lisiere, usage, ou, place, foyers):
    """L'atelier de cet usage à ce point de la ville, derrière cette enceinte et loin de cette lisière, avec tant de foyers."""
    poste = _poste(cell_id, enceinte, usage, ou, lisiere)
    return Atelier(usage, place, foyers, foyers * charger_regles().journee["bras_par_foyer"] * poste.utile, poste.facon,
                   poste.chercher, poste.par_kg, poste.dans_les_murs)


def refus_de_la_place(cell_id, lot, usage):
    """Pourquoi cet atelier ne peut pas se tenir sur ce lot, ou None : un moulin veut le bord de l'eau."""
    limite = charger_regles().ateliers.get(usage, {}).get("au_bord_de_l_eau_m")
    if limite is None or _metres(cell_id, 0, facade(lot)).riviere <= limite:
        return None
    return f"trop loin de la rivière : une roue se pose à moins de {limite:.0f} m de l'eau"


# ---------- La ville du premier jour ----------

@functools.lru_cache(maxsize=None)
def usages_de_1400(cell_id, n_foyers):
    """lot → atelier, pour les échoppes de 1400 qui n'étaient pas des boutiques.

    La rue qui porte un nom de métier le garde ; puis chaque métier prend sa part des échoppes bâties, à la place
    qu'il cherche (`depart.places`), dans l'ordre des données.
    """
    depart, site = charger_regles().depart, site_de(cell_id)
    libres = [site.lots[m["lot"]] for m in site.base(n_foyers)["maisons"] if site.lots[m["lot"]].usage == charger_regles().marchands["usage"]]
    nombres = {usage: round(part * len(libres)) for usage, part in depart["parts"].items()}
    enceinte = 1 if "enceinte" in site.parties(n_foyers) else 0
    axes = [(rue["nom"], [p[:-1] for p in rue["axe"]]) for rue in site.document["rues"]]
    pris = {}

    def prendre(lot, usage):
        pris[lot.rang] = usage
        libres.remove(lot)

    for lot in list(libres):
        usage = depart["rues"].get(min(axes, key=lambda a: _a_la_ligne(facade(lot), a[1]))[0])
        if usage is not None and nombres.get(usage, 0) > sum(u == usage for u in pris.values()):
            prendre(lot, usage)
    for usage, place in depart["places"].items():
        reste = nombres[usage] - sum(u == usage for u in pris.values())
        if place == SEMES:
            choisis = [libres[(k + k + 1) * len(libres) // (reste + reste)] for k in range(reste)]
        else:
            metres = {lot.rang: _metres(cell_id, enceinte, facade(lot)) for lot in libres}
            cle = {PORTE: lambda l: metres[l.rang].porte, RIVIERE: lambda l: metres[l.rang].riviere,
                   RUELLES: lambda l: -metres[l.rang].halle}[place]
            choisis = sorted(libres, key=lambda l: (round(cle(l), _DECIMALES), l.rang))[:max(0, reste)]
        for lot in choisis:
            prendre(lot, usage)
    return pris


def metiers_de_la_ville() -> frozenset:
    """Les métiers que tiennent les ateliers et les boutiques ; leurs gens sont pris aux paysans du bourg."""
    regles = charger_regles()
    return frozenset([a["metier"] for a in regles.ateliers.values()] + [regles.marchands["metier"]])


def loger(places, n_foyers) -> dict:
    """lot → foyers qui y vivent, d'après les places de chaque maison debout (`places` : lot → foyers).

    Chaque maison loge un foyer, puis un deuxième, et ainsi de suite jusqu'à ses places ; quand toutes sont pleines,
    on se serre d'un foyer de plus chacune à chaque tour. À égalité, l'ordre où la ville se bâtit.
    """
    lots, reste, tour = sorted(places), n_foyers, 0
    loges = dict.fromkeys(lots, 0)
    while reste > 0 and lots:
        tour += 1
        ouverts = ([lot for lot in lots if places[lot] >= tour] or lots)[:reste]
        for lot in ouverts:
            loges[lot] += 1
        reste -= len(ouverts)
    return loges


def au_travail(ville, n_foyers):
    """La ville d'aujourd'hui vue de ses métiers, pour tant de foyers.

    `loges` : lot → foyers qui y vivent. `ateliers` : usage → ses ateliers habités, le mieux placé d'abord, car ils
    ouvrent dans cet ordre. `boutiques` : lot → foyers de marchands, la plus proche de la halle d'abord. `etables` :
    les foyers que leurs étables peuvent loger.
    """
    return _au_travail(ville.site.document["cell_id"], ville.foyers, ville.cite.maisons, ville.etapes["enceinte"], _lisiere(ville), n_foyers)


@functools.lru_cache(maxsize=_VILLES_GARDEES)
def _au_travail(cell_id, premiers, neuves, enceinte, lisiere, n_foyers):
    # Gardé en mémoire : d'un jour à l'autre, ni les maisons, ni les murs, ni la case du bois ne changent guère.
    from sim.cite import ville_de_1400
    regles, site = charger_regles(), site_de(cell_id)
    maisons = {**ville_de_1400(cell_id, premiers).maisons, **{m.lot: m for m in neuves}}
    loges = loger({lot: site.lots[lot].foyers for lot in maisons}, n_foyers)
    ateliers, boutiques, loin = {usage: [] for usage in regles.ateliers}, {}, {}
    for usage, table in regles.depart["communs"].items():
        ou = commun(site, usage)
        if ou is not None and loges:
            ateliers[usage].append(_a_sa_place(cell_id, enceinte, lisiere, usage, (ou["x"], ou["y"]), ou["nom"], table["foyers"]))
    for lot, maison in sorted(maisons.items()):
        foyers, ou = min(maison.niveau, loges[lot]), facade(site.lots[lot])
        if foyers and maison.usage in ateliers:
            ateliers[maison.usage].append(_a_sa_place(cell_id, enceinte, lisiere, maison.usage, ou, lot, foyers))
        elif foyers and maison.usage == regles.marchands["usage"]:
            boutiques[lot], loin[lot] = foyers, round(_metres(cell_id, enceinte, ou).halle, _DECIMALES)
    return SimpleNamespace(
        loges=MappingProxyType(loges),
        ateliers=MappingProxyType({usage: tuple(sorted((a for a in liste if a.journees > 0), key=lambda a: (a.par_kg, str(a.place))))
                                   for usage, liste in ateliers.items()}),
        boutiques=MappingProxyType({lot: boutiques[lot] for lot in sorted(boutiques, key=lambda l: (loin[l], l))}),
        etables=sum(site.lots[lot].foyers for lot, m in maisons.items() if m.usage == "etable"))


def boutiques_ouvertes(boutiques, n_foyers, libres) -> dict:
    """lot → foyers au comptoir : autant de boutiques que la ville a de chalands et de gens pour les tenir."""
    ouvertes, reste = {}, min(n_foyers / charger_regles().marchands["foyers_servis"], libres // _constantes.TAILLE_FOYER)
    for lot, foyers in boutiques.items():
        if foyers > reste:
            break
        ouvertes[lot] = foyers
        reste -= foyers
    return ouvertes


# ---------- Ce qu'il faut à la ville ----------

def _voulu_par_lieu(bien, populations):
    """Ce que chaque lieu voudrait avoir en service : toute la dotation au bourg, la part des villages ailleurs."""
    return [bien["par_habitant_kg"] * n * (bien["villages"] if rang else 1) for rang, n in enumerate(populations)]


def besoin_par_jour(regles, produit, populations):
    """Ce que la ville et les villages useraient de ce bien en un jour s'ils en étaient tous pourvus, ateliers compris."""
    bien = regles.biens[produit]
    if bien.get("par_habitant_kg"):
        return math.fsum(_voulu_par_lieu(bien, populations)) / bien["dure_jours"]
    return math.fsum(a["matieres"][produit] * besoin_par_jour(regles, a["produit"], populations)
                     for a in regles.ateliers.values() if produit in a["matieres"])


def _garde_kg(regles, produit, populations):
    """Ce que la halle garde au plus de ce bien : au-delà, ses ateliers s'arrêtent. Le pain se mange le jour même."""
    bien = regles.biens[produit]
    jours = bien.get("garde_jours", 1 if bien.get("grain_par_kg") else regles.halle["garde_jours"])
    return jours * besoin_par_jour(regles, produit, populations)


def couverture(regles, produit, en_service, populations, rang):
    """La part de ses habitants que ce lieu tient pourvus de ce bien, de 0 à 1."""
    plein = regles.biens[produit]["par_habitant_kg"] * populations[rang]
    return min(1.0, en_service[produit][rang] / plein) if plein > 0 else 0.0


@functools.lru_cache(maxsize=None)
def juste_prix_kg(produit):
    """Le grain que vaut un kilo de ce bien : les journées qu'il contient, matière comprise, au salaire d'un chantier."""
    regles = charger_regles()
    atelier = next(a for a in regles.ateliers.values() if a["produit"] == produit)
    from sim.cite import charger_regles as regles_de_la_cite
    cite, journees = regles_de_la_cite(), [atelier["facon_journees_par_kg"]]
    for nom, kg in atelier["matieres"].items():
        matiere = regles.matieres.get(nom)
        if nom in regles.biens:
            journees.append(kg * juste_prix_kg(nom) / _constantes.SALAIRE_JOURNEE_KG)
        elif matiere is not None:
            journees.append(kg / matiere.get("kg_par_journee", cite.bois["kg_par_journee"])
                            + kg * matiere.get("km", 0) / cite.charroi["kg_km_par_journee"])
    return math.fsum(journees) * _constantes.SALAIRE_JOURNEE_KG


# ---------- D'où vient la matière ----------

def _limite_du_jour(monde, cell_id, regles, ville, etables, tires, nom):
    """Ce que la source peut donner aujourd'hui : ce qui reste du bois ou de la mine, ou ce que le pays fait venir en un jour."""
    from sim.cite import bois_sur_pied_kg, charger_regles as regles_de_la_cite
    matiere = regles.matieres[nom]
    if matiere["source"] == FUTAIE:
        return max(0.0, bois_sur_pied_kg(regles_de_la_cite(), ville))
    if matiere["source"] == MINE:
        return max(0.0, matiere["gisement_kg"] - tires.get(nom, 0.0))
    km2 = monde.cells[cell_id].area_km2 * (1 - monde.parts_cultivees[cell_id])
    par_an = matiere["par_km2_et_par_an"] * km2 + matiere.get("par_foyer_d_etable_et_par_an", 0) * etables
    return par_an * _constantes.TICK_DURATION_DAYS / _constantes.CALENDAR_DAYS_PER_YEAR


# ---------- La journée des ateliers ----------

def _ouvrir(regles, usage, postes, halle, grain, limites, voulu, libres, assiegee):
    """Les ateliers de cet usage qui ouvrent aujourd'hui, ce qu'ils font, ce qu'ils vont chercher, et ce qui retient les autres.

    Rien n'est écrit. `grain` : ce que le moulin peut prendre au panier. `limites` : matière → ce que sa source peut
    donner aujourd'hui. `libres` : les habitants du bourg qui ne sont ni aux chantiers ni à un autre métier.
    """
    atelier, taille = regles.ateliers[usage], _constantes.TAILLE_FOYER
    rien = SimpleNamespace(ouverts=[], fait=0.0, apports={}, arret=None)
    if not postes:
        return rien
    presents = [a for a in postes if a.dans_les_murs or not assiegee]
    if not presents:
        return SimpleNamespace(**{**vars(rien), "arret": (HORS_LES_MURS, None)})
    if voulu <= 0:
        return SimpleNamespace(**{**vars(rien), "arret": (HALLE_PLEINE, None)})
    en_main = {m: (grain if m == GRAIN else halle.get(m, 0.0)) / kg for m, kg in atelier["matieres"].items()}
    a_venir = {m: limites[m] / kg for m, kg in atelier["matieres"].items() if m in limites}
    possible = {m: max(kg, a_venir.get(m, 0.0)) for m, kg in en_main.items()}
    rare = min(possible, key=lambda m: (possible[m], m))
    a_faire, ouverts, capacite, arret = min(voulu, possible[rare]), [], 0.0, None
    if a_faire <= 0:
        return SimpleNamespace(**{**vars(rien), "arret": (SANS_MATIERE, rare)})
    for a in presents:
        if capacite >= a_faire:
            arret = (HALLE_PLEINE, None) if a_faire >= voulu else (SANS_MATIERE, rare)
            break
        if a.foyers * taille > libres:
            arret = (SANS_BRAS, None)
            break
        ouverts.append(a)
        libres -= a.foyers * taille
        capacite += a.kg_par_jour
    if not ouverts:
        return SimpleNamespace(**{**vars(rien), "arret": arret})
    manque = min(en_main, key=lambda m: (en_main[m], m))
    fait = min(voulu, en_main[manque], capacite)
    part = fait / capacite
    # Le temps qui reste, une fois le bien fait et porté, va à la matière : d'abord ce qu'on vient d'employer.
    reste = math.fsum(a.journees - part * a.kg_par_jour * a.facon for a in ouverts)
    toute, demandes = math.fsum(a.kg_par_jour for a in postes), {}
    for m, kg in atelier["matieres"].items():
        if m in limites:
            demandes[m] = min(limites[m], max(0.0, regles.matieres[m]["garde_jours"] * kg * toute - halle.get(m, 0.0) + fait * kg))
        else:
            reste -= fait * kg * math.fsum(dict(a.chercher)[m] * a.kg_par_jour for a in ouverts) / capacite
    cout = {m: math.fsum(dict(a.chercher)[m] * a.kg_par_jour for a in ouverts) / capacite for m in demandes}
    total = math.fsum(kg * cout[m] for m, kg in demandes.items())
    ratio = min(1.0, max(0.0, reste) / total) if total > 0 else 0.0
    if fait < min(voulu, capacite) and arret is None:
        arret = (SANS_MATIERE, manque)
    return SimpleNamespace(ouverts=[(a, part * a.kg_par_jour) for a in ouverts], fait=fait,
                           apports={m: kg * ratio for m, kg in demandes.items() if kg * ratio > 0}, arret=arret)


def _verser(entites, kg):
    """Le même grain s'ajoute au panier du lieu et à celui de sa cellule."""
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    for entite in entites:
        ecrire_stock_marchandise(entite, nourriture, contenus_des_paniers((entite,), nourriture)[0] + kg)


def _maitre_du_bourg(monde, cell_id):
    """Qui tient le bourg, d'après la table des routes que le tick suit (`sim.convois`) ; None sans maître."""
    routes = getattr(monde, "routes_des_lieux", None)
    indices = routes.par_cellule.get(cell_id, ((-1,),))[0] if routes else (-1,)
    return routes.noms[indices[0]] if indices[0] >= 0 else None


def _au_grenier(monde, maitre, kg):
    """Le droit du maître, à son grenier ; un bourg sans maître n'en doit pas. Rend ce qui a été pris."""
    panier = monde.greniers.get(maitre) if maitre is not None else None
    if panier is None or kg <= 0:
        return 0.0
    panier[_constantes.MARCHANDISE_NOURRITURE] = panier.get(_constantes.MARCHANDISE_NOURRITURE, 0.0) + kg
    noter_droits(monde, maitre, kg)
    return kg


class _Registre:
    """Le compte du jour : poste → bien → kilos, pour les flux des trente derniers jours.

    Il suit ce que les chantiers ont déjà emporté le même jour ; un monde sans registre ne garde rien.
    """

    def __init__(self, monde, cell_id):
        jour = jour_courant(monde)
        self.postes = {} if jour is None else jour.metiers.setdefault(cell_id, {})

    def noter(self, poste, bien, kg):
        if kg:
            par_bien = self.postes.setdefault(poste, {})
            par_bien[bien] = par_bien.get(bien, 0.0) + kg


def _une_journee(monde, cell_id, etat, assiegee):
    """La journée des métiers d'une ville : l'usure, le travail, les étals, puis les gens et les effets."""
    from sim.cite import Cite, lire_cite
    regles, ville, cellule = charger_regles(), lire_cite(monde, cell_id), monde.cells[cell_id]
    bourg = next((l for l in cellule.lieux if l.rang == 0), None)
    gens = lire_habitants_par_metier(cellule)
    if ville is None or bourg is None or gens == -1:
        return etat
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    populations = [l.population for l in sorted(cellule.lieux, key=lambda l: l.rang)]
    foyers = ranger_en_foyers(bourg.population).nombre
    travail, registre, maitre = au_travail(ville, foyers), _Registre(monde, cell_id), _maitre_du_bourg(monde, cell_id)
    halle, tires = dict(etat.halle), dict(etat.tires)
    en_service = {b: list(kg) for b, kg in etat.en_service.items()}
    autres = {m: n for m, n in gens.items() if m not in metiers_de_la_ville() and m != _constantes.METIER_PAYSANS}
    libres = max(0, bourg.population - sum(autres.values()))

    # Ce qui sert s'use, avant que rien de neuf n'arrive.
    for nom, bien in regles.biens.items():
        if bien.get("par_habitant_kg"):
            for rang, kg in enumerate(en_service[nom]):
                use = kg / bien["dure_jours"]
                en_service[nom][rang] = kg - use
                registre.noter("use", nom, use)

    # Les ateliers, dans l'ordre des chaînes : le moulin avant le four.
    tenus, ouverts, arrets = {}, [], {}
    for usage, atelier in regles.ateliers.items():
        produit = atelier["produit"]
        # Rien n'entre dans une place assiégée : la matière est celle que la halle garde.
        limites = {m: 0.0 if assiegee else _limite_du_jour(monde, cell_id, regles, ville, travail.etables, tires, m)
                   for m in atelier["matieres"] if m in regles.matieres}
        voulu = _garde_kg(regles, produit, populations) - halle.get(produit, 0.0)
        grain = max(0.0, contenus_des_paniers((bourg,), nourriture)[0]) * (1 - regles.droits["mouture"])
        jour = _ouvrir(regles, usage, travail.ateliers[usage], halle, grain, limites, voulu, libres, assiegee)
        if jour.arret is not None:
            arrets[usage] = jour.arret
        personnes = sum(a.foyers for a, _kg in jour.ouverts) * _constantes.TAILLE_FOYER
        libres -= personnes
        if personnes:
            tenus[atelier["metier"]] = personnes
        ouverts += [(usage, a.place, a.foyers, kg) for a, kg in jour.ouverts]
        for m, kg in atelier["matieres"].items():
            employe = jour.fait * kg
            if m == GRAIN:
                # Le meunier prend le grain au panier du bourg, et garde pour le maître sa part de la mouture.
                moulu = employe / (1 - regles.droits["mouture"])
                _verser((bourg, cellule), -moulu)
                mouture = _au_grenier(monde, maitre, moulu - employe)
                if not mouture:
                    _verser((bourg, cellule), moulu - employe)
                registre.noter("employe", GRAIN, employe)
                registre.noter("droits", "mouture", mouture)
            else:
                halle[m] = halle.get(m, 0.0) - employe
                registre.noter("employe", m, employe)
        for m, kg in jour.apports.items():
            halle[m] = halle.get(m, 0.0) + kg
            tires[m] = tires.get(m, 0.0) + kg
            registre.noter("apporte", m, kg)
            if regles.matieres[m]["source"] == FUTAIE:
                cite = monde.cites.get(cell_id, Cite())
                monde.cites = {**monde.cites, cell_id: replace(cite, bois_coupe_kg=cite.bois_coupe_kg + kg)}
        halle[produit] = halle.get(produit, 0.0) + jour.fait
        registre.noter("fait", produit, jour.fait)

    # Les boutiques, tant qu'il reste des gens : leurs marchands tiennent l'étal et portent aux villages.
    marchands = sum(boutiques_ouvertes(travail.boutiques, foyers, libres).values())
    if marchands:
        tenus[regles.marchands["metier"]] = marchands * _constantes.TAILLE_FOYER
    a_porter = 0.0 if assiegee else marchands * regles.halle["vente_kg_par_foyer"]

    # Les étals : une part de ce qui attend sort chaque jour, vers la ville et vers les villages qui ont de quoi payer.
    lieux = sorted(cellule.lieux, key=lambda l: l.rang)
    for nom, bien in regles.biens.items():
        if not bien.get("par_habitant_kg"):
            continue
        sort = halle.get(nom, 0.0) * (1 if bien.get("grain_par_kg") else regles.halle["ecoulement_par_jour"])
        manques = [max(0.0, voulu - kg) for voulu, kg in zip(_voulu_par_lieu(bien, populations), en_service[nom])]
        achats = _achats_des_villages(regles, nom, lieux, manques, a_porter)
        demande = math.fsum(achats)
        vendu = min(sort * regles.halle["part_a_vendre"], demande)
        en_ville = min(sort - vendu, manques[0])
        vendu = min(sort - en_ville, demande)
        halle[nom] = halle.get(nom, 0.0) - en_ville - vendu
        en_service[nom][0] += en_ville
        registre.noter("a_la_ville", nom, en_ville)
        if bien.get("grain_par_kg"):
            # Le pain se mange dans la journée : son grain revient au panier, moins le fournage du maître.
            rendu = en_ville * bien["grain_par_kg"]
            fournage = _au_grenier(monde, maitre, rendu * regles.droits["fournage"])
            _verser((bourg, cellule), rendu - fournage)
            registre.noter("droits", "fournage", fournage)
        for rang, achat in enumerate(achats):
            kg = achat * vendu / demande if demande > 0 else 0.0
            if kg <= 0:
                continue
            en_service[nom][rang] += kg
            a_porter -= kg
            grain = kg * juste_prix_kg(nom)
            _verser((lieux[rang],), -grain)
            leyde = _au_grenier(monde, maitre, grain * regles.droits["leyde"])
            _verser((bourg,), grain - leyde)
            _verser((cellule,), -leyde)
            registre.noter("vendu", nom, kg)
            registre.noter("paye", nom, grain)
            registre.noter("droits", "leyde", leyde)

    paysans = sum(gens.values()) - sum(autres.values()) - sum(tenus.values())
    ecrire_habitants_par_metier(cellule, {m: n for m, n in {**autres, **tenus, _constantes.METIER_PAYSANS: paysans}.items() if n})
    neuf = Metiers(halle, {b: tuple(kg) for b, kg in en_service.items()}, tires, tuple(ouverts), arrets)
    poser_les_effets(monde, cell_id, neuf, populations)
    return neuf


def _achats_des_villages(regles, nom, lieux, manques, a_porter):
    """Ce que chaque lieu achèterait aujourd'hui, par rang : son manque, dans la limite de son grain et de ce que les marchands portent."""
    if a_porter <= 0:
        return [0.0] * len(lieux)
    nourriture, prix = _constantes.MARCHANDISE_NOURRITURE, juste_prix_kg(nom)
    ration = _constantes.consommation_kg_par_habitant_par_tick(nourriture) / _constantes.TICK_DURATION_DAYS
    achats = []
    for lieu, manque in zip(lieux, manques):
        bourse = contenus_des_paniers((lieu,), nourriture)[0] - regles.halle["reserve_du_village_jours"] * ration * lieu.population
        achats.append(min(manque, max(0.0, bourse) / prix) if lieu.rang else 0.0)
    total = math.fsum(achats)
    return [a * min(1.0, a_porter / total) for a in achats] if total > 0 else achats


def avancer(monde):
    """Un jour des métiers de chaque ville, par cellule : le grain change de panier, les gens de métier quittent les champs."""
    etats = getattr(monde, "metiers", None)
    if not etats:
        return
    from sim.guerre import places_assiegees
    assiegees = places_assiegees(monde)
    monde.metiers = {cell_id: _une_journee(monde, cell_id, etat, cell_id in assiegees) for cell_id, etat in sorted(etats.items())}


# ---------- Le premier jour ----------

def installer(monde):
    """Pose les métiers de 1400 dans chaque ville dessinée du monde qu'on vient d'amorcer.

    La ville est déjà à son rythme : la halle garde la matière de ses ateliers et dix jours de leurs biens, et les
    habitants ont en service ce que ces ateliers savent remplacer. Rien de tout cela n'a été tiré du monde du jeu :
    c'est le stock de départ, comme le grain des paniers.
    """
    from sim.cite import lire_cite
    for cell_id in villes_dessinees():
        ville = lire_cite(monde, cell_id) if cell_id in monde.cells else None
        if ville is not None:
            monde.metiers = {**monde.metiers, cell_id: _au_rythme_de_1400(monde, cell_id, ville)}
            cellule, etat = monde.cells[cell_id], monde.metiers[cell_id]
            poser_les_effets(monde, cell_id, etat, [l.population for l in sorted(cellule.lieux, key=lambda l: l.rang)])


def _au_rythme_de_1400(monde, cell_id, ville):
    regles, cellule = charger_regles(), monde.cells[cell_id]
    populations = [l.population for l in sorted(cellule.lieux, key=lambda l: l.rang)]
    foyers = ranger_en_foyers(populations[0]).nombre
    travail = au_travail(ville, foyers)
    postes, marchands = travail.ateliers, sum(boutiques_ouvertes(travail.boutiques, foyers, populations[0]).values())
    halle, en_service, faits, ouverts, arrets, gens = {}, {}, {}, [], {}, {}
    a_porter = marchands * regles.halle["vente_kg_par_foyer"]
    for usage, atelier in regles.ateliers.items():
        produit, bien = atelier["produit"], regles.biens[atelier["produit"]]
        capacite = math.fsum(a.kg_par_jour for a in postes[usage])
        bornes = [(besoin_par_jour(regles, produit, populations), HALLE_PLEINE, None)]
        for m, kg in atelier["matieres"].items():
            if m != GRAIN:
                bornes.append(((_limite_du_jour(monde, cell_id, regles, ville, travail.etables, {}, m) if m in regles.matieres else faits[m]) / kg, SANS_MATIERE, m))
        borne, *arret = min(bornes, key=lambda b: b[0])
        faits[produit] = fait = min(capacite, borne)
        for m, kg in atelier["matieres"].items():
            if m in regles.matieres:
                halle[m] = regles.matieres[m]["garde_jours"] * kg * capacite
        fini = 0.0
        for a in postes[usage]:
            if fini < fait:
                kg = min(a.kg_par_jour, fait - fini)
                ouverts.append((usage, a.place, a.foyers, kg))
                gens[atelier["metier"]] = gens.get(atelier["metier"], 0) + a.foyers * _constantes.TAILLE_FOYER
                fini += a.kg_par_jour
        if sum(u == usage for u, *_x in ouverts) < len(postes[usage]):
            arrets[usage] = tuple(arret)
        if not bien.get("par_habitant_kg"):
            halle[produit] = 0.0
            continue
        voulus = _voulu_par_lieu(bien, populations)
        villages = math.fsum(voulus[1:])
        vendu = min(fait * regles.halle["part_a_vendre"], villages / bien["dure_jours"], a_porter)
        a_porter -= vendu
        halle[produit] = 0.0 if bien.get("grain_par_kg") else min(fait / regles.halle["ecoulement_par_jour"], _garde_kg(regles, produit, populations))
        en_service[produit] = tuple(
            min(voulu, (fait - vendu if rang == 0 else vendu * voulu / villages if villages else 0.0) * bien["dure_jours"])
            for rang, voulu in enumerate(voulus))
    if marchands:
        gens[regles.marchands["metier"]] = marchands * _constantes.TAILLE_FOYER
    metiers = lire_habitants_par_metier(cellule)
    metiers[_constantes.METIER_PAYSANS] -= sum(gens.values())
    ecrire_habitants_par_metier(cellule, {**metiers, **gens})
    return Metiers(halle, en_service, {}, tuple(ouverts), arrets)


# ---------- Les effets ----------

def poser_les_effets(monde, cell_id, etat, populations):
    """Remplace les modificateurs des biens par ceux de ce que chaque lieu a en service, au centième près.

    Un effet posé garde son premier jour tant que le lieu a du bien ; un lieu qui n'en a plus perd l'effet.
    """
    regles, prefixe = charger_regles(), f"{SOURCE}:{cell_id}-"
    anciens = {(p.identifiant, p.cible): p for p in monde.modificateurs if p.source.startswith(prefixe)}
    neufs = []
    for nom, bien in regles.biens.items():
        for grandeur, valeur in bien.get("effets", {}).items():
            for rang in range(len(populations)):
                if rang and grandeur in _LUES_AU_BOURG:
                    continue
                part = round(couverture(regles, nom, etat.en_service, populations, rang), _DECIMALES_D_UNE_PART)
                if not part:
                    continue
                identifiant, cible = f"{nom}-{grandeur}", ("lieu", cell_id, rang)
                ancien = anciens.get((identifiant, cible))
                neufs.append(_modificateurs.Pose(identifiant, bien["effet"], grandeur, round(valeur * part, _DECIMALES_D_UN_EFFET), prefixe + nom, cible,
                                                 monde.ticks_ecoules if ancien is None else ancien.debut, None))
    if len(neufs) == len(anciens) and all(anciens.get((p.identifiant, p.cible)) == p for p in neufs):
        return
    restent = [p for p in monde.modificateurs if not p.source.startswith(prefixe)]
    monde.modificateurs = sorted([*restent, *neufs], key=_modificateurs._ordre)


# ---------- Les planches des chantiers ----------

def en_stock_kg(monde, cell_id, bien) -> float:
    """Ce que la halle de cette ville garde de ce bien ; 0 sans métiers."""
    etat = getattr(monde, "metiers", {}).get(cell_id)
    return 0.0 if etat is None else etat.halle.get(bien, 0.0)


def prendre_a_la_halle(monde, cell_id, bien, kg):
    """Un chantier emporte ces kilos : ils quittent la halle, et le registre du jour les suit."""
    if kg <= 0:
        return
    etat = monde.metiers[cell_id]
    monde.metiers = {**monde.metiers, cell_id: replace(etat, halle={**etat.halle, bien: etat.halle[bien] - kg})}
    _Registre(monde, cell_id).noter("au_chantier", bien, kg)


# ---------- Avant de bâtir ----------

def prevoir(monde, cell_id, lot, usage, niveau=1):
    """Ce qu'un atelier de cet usage ferait sur ce lot aujourd'hui, ou None pour une maison sans atelier.

    `kg_par_jour` : ce que ses bras font d'une journée entière. Les parts disent où passe la journée : aux allers à la
    halle, à l'eau, à chercher la matière, à façonner. Rien n'est écrit.
    """
    from sim.cite import lire_cite
    regles = charger_regles()
    if usage not in regles.ateliers:
        return None
    ville, atelier = lire_cite(monde, cell_id), regles.ateliers[usage]
    terrain = ville.site.lots[lot]
    ici = _a_sa_place(cell_id, ville.etapes["enceinte"], _lisiere(ville), usage, facade(terrain), lot, min(niveau, terrain.foyers))
    metres = _metres(cell_id, ville.etapes["enceinte"], facade(terrain))
    bras = ici.foyers * regles.journee["bras_par_foyer"]
    utile, matiere = ici.journees / bras, math.fsum(kg * dict(ici.chercher)[m] for m, kg in atelier["matieres"].items())
    return {
        "produit": atelier["produit"], "produit_dit": regles.biens[atelier["produit"]]["nom"], "foyers": ici.foyers, "bras": bras,
        "kg_par_jour": ici.kg_par_jour if utile > 0 else 0.0, "part_en_chemin": 1 - utile,
        "part_a_la_matiere": utile * matiere / ici.par_kg,
        "part_a_l_eau": utile * (ici.facon - atelier["facon_journees_par_kg"]) / ici.par_kg,
        "part_a_l_etabli": utile * atelier["facon_journees_par_kg"] / ici.par_kg,
        "halle_m": metres.halle, "porte_m": metres.porte, "riviere_m": metres.riviere, "dans_les_murs": metres.dans_les_murs}


def part_du_besoin(regles, usage, ateliers, populations):
    """La part du besoin de la ville que cette chaîne couvrirait, tous ses ateliers ouverts, et son maillon le plus faible.

    `ateliers` : usage → ses ateliers habités. Ce qui part aux villages n'est pas compté ; un four n'est pas plus
    fort que ses moulins.
    """
    atelier, bien = regles.ateliers[usage], regles.biens[regles.ateliers[usage]["produit"]]
    besoin = bien["par_habitant_kg"] * populations[0] / bien["dure_jours"]
    en_ville = 1 - (regles.halle["part_a_vendre"] if bien["villages"] else 0)
    parts = [(math.fsum(a.kg_par_jour for a in ateliers[usage]) * en_ville / besoin, usage)]
    for amont, a in regles.ateliers.items():
        if a["produit"] in atelier["matieres"]:
            parts.append((math.fsum(x.kg_par_jour for x in ateliers[amont]) / (atelier["matieres"][a["produit"]] * besoin), amont))
    return min(parts)


def atelier_voulu(monde, cell_id):
    """L'atelier qui manque le plus à la ville et le meilleur lot nu où le mettre, `(usage, lot, part du besoin)`, ou None.

    Un bien manque quand ses ateliers, tous ouverts, couvriraient moins de `pourvue_a` du besoin de la ville. Bâtir
    n'y change rien s'ils manquent de bras ou d'une matière du pays, ou si la halle a déjà de quoi.
    """
    from sim.cite import lire_cite
    regles, etat, ville = charger_regles(), getattr(monde, "metiers", {}).get(cell_id), lire_cite(monde, cell_id)
    if etat is None or ville is None:
        return None
    populations = [l.population for l in sorted(monde.cells[cell_id].lieux, key=lambda l: l.rang)]
    if not populations[0]:
        return None
    ateliers, manques = au_travail(ville, ranger_en_foyers(populations[0]).nombre).ateliers, []
    for usage, atelier in regles.ateliers.items():
        raison, matiere = etat.arrets.get(usage, (None, None))
        if (not regles.biens[atelier["produit"]].get("par_habitant_kg") or raison not in (None, SANS_MATIERE)
                or raison == SANS_MATIERE and matiere in regles.matieres):
            continue
        part, maillon = part_du_besoin(regles, usage, ateliers, populations)
        if part < regles.ia["pourvue_a"]:
            manques.append((part, maillon))
    enceinte, lisiere = ville.etapes["enceinte"], _lisiere(ville)
    nus = [lot for rang, lot in sorted(ville.lots.items()) if rang not in ville.maisons]
    for part, usage in sorted(manques):
        places = [_a_sa_place(cell_id, enceinte, lisiere, usage, facade(lot), lot.rang, 1)
                  for lot in nus if refus_de_la_place(cell_id, lot, usage) is None]
        if places:
            return usage, max(places, key=lambda a: (a.kg_par_jour, -a.place)).place, part
    return None


# ---------- Ce que le service donne ----------

def document_des_metiers(monde, cell_id):
    """Les métiers de la ville au soir du dernier jour, pour le livre et pour les rues ; None sans ville dessinée.

    `ateliers` : chacun à sa place, ouvert ou non, ce qu'il a fait et pourquoi il n'a pas ouvert. `biens` et
    `matieres` : ce qui attend à la halle, ce qu'il en faudrait, et la part des habitants du bourg qui en est pourvue.
    `vivres` : ce que mange un habitant du bourg, et ce qui lui en manque.
    """
    from sim.cite import lire_cite
    etat, ville = getattr(monde, "metiers", {}).get(cell_id), lire_cite(monde, cell_id)
    if etat is None or ville is None:
        return None
    regles, cellule = charger_regles(), monde.cells[cell_id]
    populations = [l.population for l in sorted(cellule.lieux, key=lambda l: l.rang)]
    foyers = ranger_en_foyers(populations[0]).nombre
    travail = au_travail(ville, foyers)
    gens, faits = lire_habitants_par_metier(cellule), {(u, p): (f, kg) for u, p, f, kg in etat.ouverts}
    ateliers, metiers = [], []
    for usage, atelier in regles.ateliers.items():
        raison, matiere = etat.arrets.get(usage, (None, None))
        for a in travail.ateliers[usage]:
            fait = faits.get((usage, a.place))
            ateliers.append({
                "usage": usage, "metier": atelier["metier"], "lot": a.place if isinstance(a.place, int) else None,
                "commun": None if isinstance(a.place, int) else a.place, "foyers": a.foyers,
                "bras": a.foyers * regles.journee["bras_par_foyer"], "ouvert": fait is not None, "fait_kg": 0.0 if fait is None else fait[1],
                "plein_kg": a.kg_par_jour, "arret": raison if fait is None else None})
        metiers.append(_metier_servi(regles, gens, atelier["metier"], atelier["metier_dit"], usage, atelier["nom"],
                                     len(travail.ateliers[usage]), sum(a.foyers for a in travail.ateliers[usage])) | {
            "ouverts": sum(1 for u, *_x in etat.ouverts if u == usage), "arret": raison, "arret_matiere": matiere,
            "produit": atelier["produit"]})
    echoppes, au_comptoir = travail.boutiques, 0 if gens == -1 else gens.get(regles.marchands["metier"], 0)
    comptoirs = boutiques_ouvertes(echoppes, foyers, au_comptoir)
    metiers.append(_metier_servi(regles, gens, regles.marchands["metier"], regles.marchands["metier_dit"], regles.marchands["usage"], "Boutique",
                                 len(echoppes), sum(echoppes.values())) | {
        "ouverts": len(comptoirs), "arret": None if len(comptoirs) == len(echoppes) else SANS_CHALANDS, "arret_matiere": None, "produit": None})
    biens = [{"bien": nom, "nom": b["nom"], "dit": b["dit"], "stock_kg": etat.halle.get(nom, 0.0),
              "garde_kg": _garde_kg(regles, nom, populations), "besoin_kg_par_jour": besoin_par_jour(regles, nom, populations),
              "couverture": couverture(regles, nom, etat.en_service, populations, 0) if b.get("par_habitant_kg") else None,
              "en_service_kg": list(etat.en_service[nom]) if b.get("par_habitant_kg") else None,
              "effets": [{"grandeur": g, "valeur": v} for g, v in b.get("effets", {}).items()]} for nom, b in regles.biens.items()]
    matieres = [{"matiere": nom, "nom": m["nom"], "dit": m["dit"], "stock_kg": etat.halle.get(nom, 0.0), "tire_kg": etat.tires.get(nom, 0.0)}
                for nom, m in regles.matieres.items()]
    return {
        "cell_id": cell_id, "nom": ville.site.document["nom"], "habitants": populations[0], "foyers": foyers,
        "metiers": metiers, "ateliers": ateliers,
        "boutiques": [{"lot": lot, "foyers": f, "ouverte": lot in comptoirs} for lot, f in echoppes.items()],
        "logis": [{"lot": lot, "foyers": f, "usage": ville.maisons[lot].usage, "niveau": ville.maisons[lot].niveau} for lot, f in travail.loges.items()],
        "biens": biens, "matieres": matieres, "vivres": _vivres(min(cellule.lieux, key=lambda l: l.rang)), "flux_30j": flux_du_mois(monde, cell_id),
        "tick": monde.ticks_ecoules, "date": monde.date_simulation}


def _vivres(bourg) -> dict:
    """La table d'un habitant du bourg : sa ration d'un jour, les jours que la réserve en couvre, dette comprise, les jours
    passés sans sa part, et ce qu'on lui doit, en jours de ration. Sans habitants, il n'y a ni réserve ni dette à dire."""
    from sim.departs import ration_journaliere, reserve_en_jours
    ration, gens, (stock,) = ration_journaliere(), bourg.population, contenus_des_paniers([bourg], _constantes.MARCHANDISE_NOURRITURE)
    return {"ration_kg": ration, "faim_jours": bourg.duree_faim_ticks,
            "reserve_jours": None if gens <= 0 else reserve_en_jours(gens, stock, bourg.dette_alimentaire_kg, ration),
            "dette_jours": None if gens <= 0 else bourg.dette_alimentaire_kg / (gens * ration)}


def _metier_servi(regles, gens, metier, dit, usage, atelier, ateliers, foyers):
    personnes = 0 if gens == -1 else gens.get(metier, 0)
    return {"metier": metier, "nom": dit, "usage": usage, "atelier": atelier, "ateliers": ateliers, "foyers": foyers, "personnes": personnes,
            "bras": personnes // _constantes.TAILLE_FOYER * regles.journee["bras_par_foyer"]}


def flux_du_mois(monde, cell_id) -> dict:
    """poste → bien → kilos des trente derniers jours : ce qui est apporté, fait, employé, vendu, usé, dû au maître."""
    from sim.flux import _jours_de_fenetre
    sommes = {}
    for jour in _jours_de_fenetre(monde):
        for poste, par_bien in jour.metiers.get(cell_id, {}).items():
            for bien, kg in par_bien.items():
                sommes.setdefault(poste, {}).setdefault(bien, []).append(kg)
    return {poste: {bien: math.fsum(kg) for bien, kg in sorted(par_bien.items())} for poste, par_bien in sorted(sommes.items())}
