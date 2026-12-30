"""La cité : bâtir sur un lot, améliorer ou aménager une maison, agrandir la forteresse et l'enceinte.

Une ville dessinée en entier (`sim.site1400`) se bâtit lot par lot, par les intentions
`batir_sur_un_lot`, `ameliorer_une_maison`, `amenager_une_maison` et `agrandir_la_ville`, du joueur
ou de l'IA, par le même chemin. `World.cites` ne garde que ce qui a changé depuis 1400 : les maisons neuves ou
améliorées, les puits creusés, les ruines qu'un feu a laissées (`sim.quartiers`), l'étape des deux ouvrages, les chantiers,
le bois coupé et la pierre tirée. Le reste se relit sur le site et sur la ville du premier jour ; `cell_id` reste la seule
clé spatiale.

Un chantier est une suite de tâches fixée à son ouverture : pour chaque étape, par tranches de
quelques jours, abattre et charrier son bois, tirer et charrier sa pierre, puis monter ce qui est là.
Une tâche compte ses journées ; les kilos la suivent au prorata. Le bois vient de la futaie du site, la plus proche de la place d'abord ; il
repousse. La pierre vient de sa carrière. Les planches que la halle garde remplacent une part du bois et le
sciage qu'il demande. Rien n'entre au panier de la cellule, où la fabrication la façonnerait : les matières
attendent sur le chantier. Chaque jour, des paysans du bourg y travaillent,
payés en grain au grenier du maître (`batiments.embaucher`), sans toucher à la réserve qu'il a demandée
(`sim.consignes`). Achevé, le chantier change la maison ou
l'étape, et pose ses modificateurs.
"""
from dataclasses import dataclass, replace
import functools
import math
from pathlib import Path
import tomllib
from types import MappingProxyType, SimpleNamespace

import sim.constants as _constantes
from sim import consignes as _consignes
from sim import metiers as _metiers
from sim import modificateurs as _modificateurs
from sim.chantiers import salaire_journee_kg
from sim.flux import jour_courant
from sim.foyers import ranger_en_foyers
from sim.model import _NoBadSpatialField, lire_habitants_par_metier
from sim.plan import aire_du_contour
from sim.site1400 import site_de

_CHEMIN = Path(__file__).parents[1] / "data" / "cite.toml"
MAISON, FORTERESSE, ENCEINTE = "maison", "forteresse", "enceinte"
OUVRAGES = (FORTERESSE, ENCEINTE)
# Remettre debout, d'un seul chantier, tous les pans et les portes que des assauts ont abîmés (`sim.siege`).
REPARATION, REPARER = "reparation", "reparer"
# Ce qu'on fait d'un lot : une maison neuve, son niveau suivant, ou un autre usage.
BATIR, AMELIORER, AMENAGER = "batir", "ameliorer", "amenager"
MATIERES = ("bois", "planches", "pierre")
PLANCHES = "planches"
POSE = "pose"
# Ce qu'on creuse sur un lot nu, par le geste qui y bâtirait une maison.
PUITS = "puits"
SOURCE = "batiment"
# Un compte de journées ou de kilos s'arrondit avant son plafond : la trigonométrie du site ne rend pas
# le même dernier bit sur toutes les machines.
_DECIMALES = 6
_TOLERANCE_DES_PARTS = 1e-9
# Combien de villes on garde en mémoire : celle du jour, et celles qu'un devis ou l'IA essaient.
_VILLES_GARDEES = 1 << 6
_MESURES = {
    "metres": lambda o: sum(math.dist(a, b) for a, b in zip(o["points"], o["points"][1:])),
    "niveaux": lambda o: o["niveaux"] * (1 + bool(o.get("flanquee"))),
    "travees": lambda o: o["travees"],
    "travees_et_niveaux": lambda o: o["travees"] * o["niveaux"],
    "arches": lambda o: o["arches"],
}


class CiteInvalide(ValueError):
    """Une donnée de la cité que le monde refuse, avec sa raison."""


# ---------- Les données ----------

def _positifs(brute, ou):
    """Chaque nombre de la table est fini et positif ; une liste de parts a un nombre par étape et fait 1."""
    for cle, valeur in sorted(brute.items()):
        if isinstance(valeur, dict):
            _positifs(valeur, f"{ou}.{cle}")
        elif isinstance(valeur, bool) or (isinstance(valeur, (int, float)) and not (math.isfinite(valeur) and valeur > 0)):
            raise CiteInvalide(f"{ou}.{cle} : nombre fini et positif attendu, reçu {valeur!r}")


def _parts(table, etapes, ou):
    for cle in ("bois", "pierre", POSE):
        parts = table.get(cle)
        if (not isinstance(parts, list) or len(parts) != len(etapes) or any(p < 0 for p in parts)
                or abs(math.fsum(parts) - 1) > _TOLERANCE_DES_PARTS):
            raise CiteInvalide(f"{ou}.{cle} : une part par étape, de somme 1, attendue ; reçu {parts!r}")


def lire_regles(document, grandeurs=None):
    """Valide un document déjà lu ; chaque effet nomme une grandeur que le moteur lit."""
    grandeurs = _modificateurs.charger_donnees().grandeurs if grandeurs is None else grandeurs
    for cle in ("etapes", "mots_des_etapes", "bois", "planches", "pierre", "charroi", "chantiers", "niveaux", "usages",
                "ouvrages", "parts_d_un_ouvrage", "agrandir", "amenager", "puits", "ia"):
        if cle not in document:
            raise CiteInvalide(f"cite.toml : table {cle} absente")
    etapes = document["etapes"]
    if set(document["mots_des_etapes"]) != set(etapes) or len(set(etapes)) != len(etapes) or not etapes:
        raise CiteInvalide("mots_des_etapes : un mot par étape, et seulement elles")
    for cle, table in document.items():
        if isinstance(table, dict):
            _positifs(table, cle)
    for rang, niveau in enumerate(document["niveaux"]):
        _positifs(niveau, f"niveaux[{rang}]")
        _parts(niveau, etapes, f"niveaux[{rang}]")
    if any(not 0 < document["amenager"].get(cle, 0) <= 1 for cle in ("bois", "pierre", POSE)):
        raise CiteInvalide(f"amenager : une part d'une maison neuve par matière et pour la pose attendue, reçu {document['amenager']!r}")
    poids = [n["poids"] for n in document["niveaux"]]
    if not poids or poids != sorted(set(poids)):
        raise CiteInvalide(f"niveaux.poids : des poids croissants attendus, reçu {poids}")
    _parts(document["parts_d_un_ouvrage"], etapes, "parts_d_un_ouvrage")
    for sorte, ouvrage in document["ouvrages"].items():
        if ouvrage.get("mesure") not in _MESURES:
            raise CiteInvalide(f"ouvrages.{sorte}.mesure : {ouvrage.get('mesure')!r} inconnue ({', '.join(sorted(_MESURES))})")
    if any(not document["puits"].get(cle) for cle in ("nom", "dit", "etape", "bois_kg", "pierre_kg", "pose_journees")):
        raise CiteInvalide(f"puits : ses mots, ses kilos et ses journées attendus, reçu {document['puits']!r}")
    for usage, table in document["usages"].items():
        if any(not isinstance(table.get(mot), str) or not table[mot] for mot in ("nom", "dit", "effet", "effet_perdu")):
            raise CiteInvalide(f"usages.{usage} : un nom, des mots, et l'effet gagné ou perdu attendus")
    if set(document["agrandir"]) != set(OUVRAGES):
        raise CiteInvalide(f"agrandir : {', '.join(OUVRAGES)} attendus")
    lues = [(f"usages.{u}", d["grandeur"]) for u, d in document["usages"].items()]
    lues += [(f"agrandir.{o}", g) for o, d in document["agrandir"].items() for g in d["par_etape"]]
    for ou, grandeur in lues:
        if grandeur not in grandeurs or not grandeurs[grandeur].lue:
            raise CiteInvalide(f"{ou} : grandeur {grandeur!r} que le moteur ne lit pas")
    return SimpleNamespace(**document)


@functools.lru_cache(maxsize=None)
def charger_regles():
    """Les chiffres de la cité, lus et vérifiés une fois : le tick, les devis et l'IA partagent les mêmes."""
    with open(_CHEMIN, "rb") as fichier:
        return lire_regles(tomllib.load(fichier))


def usages() -> dict:
    """usage → ses mots (`nom`, `dit`) : ce qu'on fait d'un lot de la ville, métiers et puits compris, dans l'ordre des données."""
    regles = charger_regles()
    return {**{u: {"nom": d["nom"], "dit": d["dit"]} for u, d in regles.usages.items()}, **_metiers.usages(),
            PUITS: {"nom": regles.puits["nom"], "dit": regles.puits["dit"]}}


# ---------- L'état ----------

@dataclass(frozen=True)
class MaisonDeLot(_NoBadSpatialField):
    """La maison d'un lot : ce qu'on y fait, et son niveau, de 1 au dernier des données."""

    lot: int
    usage: str
    niveau: int

    def en_document(self) -> dict:
        return {"lot": self.lot, "usage": self.usage, "niveau": self.niveau}


@dataclass(frozen=True)
class Ruine(_NoBadSpatialField):
    """Ce qu'un feu a laissé sur un lot : la maison qui s'y tenait, et le jour où elle a brûlé."""

    lot: int
    usage: str
    niveau: int
    tick: int

    def en_document(self) -> dict:
        return {"lot": self.lot, "usage": self.usage, "niveau": self.niveau, "tick": self.tick}


@dataclass(frozen=True)
class Tache:
    """Une tâche d'un chantier : apporter une matière d'une étape, ou monter l'étape (`pose`, sans kilo)."""

    etape: str
    travail: str
    journees: int
    kg: float


@dataclass(frozen=True)
class Chantier(_NoBadSpatialField):
    """Un chantier ouvert. `vers` : le niveau de la maison, ou l'étape de l'ouvrage, une fois achevé ; 1 pour une réparation.

    `fourni` : les journées déjà faites, dans l'ordre des tâches ; tout le reste s'en déduit. `bras` et
    `arret` : combien y ont travaillé le dernier jour, et sinon pourquoi personne.
    """

    identifiant: int
    ouvrage: str
    lot: int | None
    usage: str | None
    vers: int
    maison: str
    debut: int
    taches: tuple
    fourni: int = 0
    bras: int = 0
    arret: str | None = None

    @property
    def journees(self) -> int:
        return sum(t.journees for t in self.taches)

    def en_document(self) -> dict:
        return {"identifiant": self.identifiant, "ouvrage": self.ouvrage, "lot": self.lot, "usage": self.usage,
                "vers": self.vers, "maison": self.maison, "debut": self.debut,
                "taches": [[t.etape, t.travail, t.journees, t.kg] for t in self.taches],
                "fourni": self.fourni, "bras": self.bras, "arret": self.arret}


@dataclass(frozen=True)
class Cite(_NoBadSpatialField):
    """Ce qui a changé dans une ville dessinée depuis son premier jour. `forteresse`, `enceinte` : None, comme en 1400.

    `maisons` : les lots bâtis ou changés depuis, puits compris. `ruines` : les maisons brûlées qu'on n'a pas rebâties,
    celles de 1400 et les autres.
    """

    maisons: tuple = ()
    forteresse: int | None = None
    enceinte: int | None = None
    chantiers: tuple = ()
    ouverts: int = 0
    bois_coupe_kg: float = 0.0
    pierre_tiree_kg: float = 0.0
    ruines: tuple = ()

    def en_document(self) -> dict:
        document = {"maisons": [m.en_document() for m in self.maisons], "forteresse": self.forteresse,
                    "enceinte": self.enceinte, "chantiers": [c.en_document() for c in self.chantiers],
                    "ouverts": self.ouverts, "bois_coupe_kg": self.bois_coupe_kg, "pierre_tiree_kg": self.pierre_tiree_kg}
        return document | ({"ruines": [r.en_document() for r in self.ruines]} if self.ruines else {})


def avancement(chantier):
    """Où en est un chantier : l'étape en cours, son travail, la part faite de l'étape, et les kilos.

    `livre` : ce qui est arrivé de chaque matière ; `monte` : ce que les étapes en ont déjà pris. Une étape
    prend ses matières à mesure qu'elle monte. `par_etape` : (part des journées faites, part montée).
    """
    reste, livre, monte = chantier.fourni, dict.fromkeys(MATIERES, 0.0), dict.fromkeys(MATIERES, 0.0)
    courante, apporte = None, {}
    par_etape, poses = {}, {}
    for tache in chantier.taches:
        fait = min(reste, tache.journees)
        reste -= fait
        faites, toutes = par_etape.get(tache.etape, (0, 0))
        par_etape[tache.etape] = (faites + fait, toutes + tache.journees)
        part = fait / tache.journees
        if tache.travail == POSE:
            faites, toutes = poses.get(tache.etape, (0, 0))
            poses[tache.etape] = (faites + fait, toutes + tache.journees)
            for matiere, kg in apporte.items():
                monte[matiere] += kg * part
            apporte = {}
        else:
            livre[tache.travail] += tache.kg * part
            apporte[tache.travail] = tache.kg
        if courante is None and fait < tache.journees:
            courante = tache
    derniere = courante or chantier.taches[-1]
    faites, toutes = par_etape[derniere.etape]
    return SimpleNamespace(etape=derniere.etape, travail=derniere.travail, part=faites / toutes, livre=livre, monte=monte,
                           par_etape={e: (f / t, poses[e][0] / poses[e][1]) for e, (f, t) in par_etape.items()})


# ---------- La ville d'aujourd'hui ----------

@functools.lru_cache(maxsize=None)
def ville_de_1400(cell_id, foyers):
    """Les maisons du premier jour (lot → maison, à son métier) et les lots de cette ville : à lire, jamais à écrire."""
    site, ateliers = site_de(cell_id), _metiers.usages_de_1400(cell_id, foyers)
    lots = [site.lots[maison["lot"]] for maison in site.base(foyers)["maisons"]]
    return SimpleNamespace(
        maisons=MappingProxyType({lot.rang: MaisonDeLot(lot.rang, ateliers.get(lot.rang, lot.usage), lot.niveau) for lot in lots}),
        lots=MappingProxyType({lot.rang: lot for lot in site.lots_ouverts(foyers)}))


@functools.lru_cache(maxsize=_VILLES_GARDEES)
def sur_les_lots(cell_id, foyers, neuves, ruines):
    """Ce qui se tient sur les lots : `maisons`, lot → maison, et `puits`, les lots où l'on en a creusé un. À lire, jamais à écrire."""
    brules = {r.lot for r in ruines}
    toutes = {**{lot: m for lot, m in ville_de_1400(cell_id, foyers).maisons.items() if lot not in brules}, **{m.lot: m for m in neuves}}
    return SimpleNamespace(maisons=MappingProxyType({lot: m for lot, m in toutes.items() if m.usage != PUITS}),
                           puits=tuple(sorted(lot for lot, m in toutes.items() if m.usage == PUITS)))


def lire_cite(monde, cell_id):
    """La ville dessinée de la cellule telle qu'elle est aujourd'hui, ou None : le premier jour, et ce qui a changé."""
    populations = getattr(monde, "populations_bourg_amorcage", None)
    site = site_de(cell_id) if isinstance(cell_id, int) and not isinstance(cell_id, bool) else None
    if site is None or populations is None or cell_id not in populations:
        return None
    foyers = ranger_en_foyers(populations[cell_id]).nombre
    cite, parties, premiere = monde.cites.get(cell_id, Cite()), site.parties(foyers), ville_de_1400(cell_id, foyers)
    etapes = {o: 1 if o in parties else 0 for o in OUVRAGES}
    return SimpleNamespace(
        site=site, cite=cite, foyers=foyers, **vars(sur_les_lots(cell_id, foyers, cite.maisons, cite.ruines)),
        premieres=premiere.maisons, premieres_etapes=etapes, lots=premiere.lots,
        etapes={o: etapes[o] if getattr(cite, o) is None else getattr(cite, o) for o in OUVRAGES})


def lots_nus(ville) -> list:
    """Les lots sans maison ni puits, brûlés compris, dans l'ordre où la ville se bâtit."""
    return [lot for lot in ville.lots if lot not in ville.maisons and lot not in ville.puits]


def bruler(ville, lots, tick):
    """La cité quand ces maisons ont brûlé : chacune laisse sa ruine, et le chantier qui s'y tenait brûle avec elle."""
    cite, pris = ville.cite, set(lots)
    ruines = [r for r in cite.ruines if r.lot not in pris] + [Ruine(lot, ville.maisons[lot].usage, ville.maisons[lot].niveau, tick) for lot in pris]
    return replace(cite, maisons=tuple(m for m in cite.maisons if m.lot not in pris), ruines=tuple(sorted(ruines, key=lambda r: (r.tick, r.lot))),
                   chantiers=tuple(c for c in cite.chantiers if c.ouvrage != MAISON or c.lot not in pris))


def _derniere_etape(site, ouvrage):
    return len(site.document["forteresse"]["etapes"] if ouvrage == FORTERESSE else site.document["enceintes"])


def _nom_de_l_etape(site, ouvrage, etape):
    return site.document["forteresse"]["etapes"][etape - 1] if ouvrage == FORTERESSE else site.document["enceintes"][etape - 1]["nom"]


# ---------- Ce qu'un chantier demande ----------

def _murs(site, regles, etape):
    """L'enceinte à cette étape, ouvrage par ouvrage : ses pans, ses tours aux angles, ses portes."""
    if etape == 0:
        return []
    enceinte, chiffres = site.document["enceintes"][etape - 1], regles.agrandir[ENCEINTE]
    contour = [tuple(p) for p in enceinte["contour"]]
    portes = [(p["x"], p["y"]) for p in enceinte["portes"]]
    ouvrages = [{"sorte": "courtine", "points": [a, b]} for a, b in zip(contour, contour[1:])]
    for point in dict.fromkeys(contour):
        porte = any(math.dist(point, p) < 1 for p in portes)
        ouvrages.append({"sorte": "porte" if porte else "tour_ronde", "ou": point,
                         "niveaux": chiffres["niveaux_d_une_porte" if porte else "niveaux_d_une_tour"]})
    return ouvrages


def _neufs_et_otes(site, regles, ouvrage, vers):
    """Les ouvrages que l'étape `vers` ajoute à la précédente, et ceux qu'elle démonte."""
    if ouvrage == FORTERESSE:
        tous = site.document["forteresse"]["ouvrages"]
        return [o for o in tous if o["etape"] == vers], [o for o in tous if o.get("jusqu_a") == vers - 1]
    avant, apres = _murs(site, regles, vers - 1), _murs(site, regles, vers)
    return [o for o in apres if o not in avant], [o for o in avant if o not in apres]


def _besoin_des_ouvrages(regles, ouvrages):
    besoin = dict.fromkeys(("bois", "pierre", POSE), 0.0)
    for ouvrage in ouvrages:
        chiffres = regles.ouvrages[ouvrage["sorte"]]
        unites = _MESURES[chiffres["mesure"]](ouvrage)
        for matiere in ("bois", "pierre"):
            besoin[matiere] += chiffres[f"{matiere}_kg"] * unites
        besoin[POSE] += chiffres["pose_journees"] * unites
    return besoin


def etages_de(terrain, niveau):
    """Les étages d'une maison de ce niveau sur ce lot, au-dessus du rez-de-chaussée."""
    return min(terrain.etages, charger_regles().niveaux[niveau - 1]["etages_au_plus"])


def _besoin_d_une_maison(regles, site, terrain, niveau):
    if niveau == 0:
        return dict.fromkeys(("bois", "pierre", POSE), 0.0)
    plancher = aire_du_contour(site.emprise(terrain)) * (1 + etages_de(terrain, niveau))
    chiffres = regles.niveaux[niveau - 1]
    return {**{m: chiffres[f"{m}_kg_par_m2"] * plancher for m in ("bois", "pierre")}, POSE: chiffres["pose_journees_par_m2"] * plancher}


def _net(regles, besoin, demonte):
    """Les kilos à apporter : ce que l'ouvrage démonté rend de réemployable n'est ni abattu ni tiré."""
    return {**besoin, **{m: max(0.0, besoin[m] - getattr(regles, m)["ressert"] * demonte[m]) for m in ("bois", "pierre")}}


def _avec_les_planches(regles, besoin, en_stock_kg):
    """Le besoin quand la halle a des planches : chacune épargne le bois vert qu'elle a pris.

    Un chantier n'en prend pas plus que `part_au_plus` de son bois : le reste se taille sur place.
    """
    par_kg = regles.planches["bois_vert_par_kg"]
    kg = math.floor(min(en_stock_kg, regles.planches["part_au_plus"] * besoin["bois"] / par_kg))
    return {**besoin, "bois": besoin["bois"] - kg * par_kg, PLANCHES: float(kg)}


def _poses(regles, besoin, parts):
    """Les journées de pose de chaque étape. Le sciage que les planches épargnent se retire là où il y a du bois."""
    poses = [besoin[POSE] * part for part in parts[POSE]]
    en_bois = math.fsum(pose for pose, bois in zip(poses, parts["bois"]) if bois)
    epargne = min(1.0, besoin[PLANCHES] * regles.planches["sciage_journees_par_kg"] / en_bois) if en_bois else 0.0
    return [pose * (1 - epargne) if bois else pose for pose, bois in zip(poses, parts["bois"])]


def _km(regles, a, b):
    return math.dist(a, b) * regles.charroi["detour"] / _constantes.METRES_PAR_KM


def bois_sur_pied_kg(regles, ville):
    return ville.site.futaie_m2[-1] * regles.bois["kg_par_m2"] - ville.cite.bois_coupe_kg


def pierre_en_place_kg(ville):
    return ville.site.document["carriere"]["pierre_kg"] - ville.cite.pierre_tiree_kg


def distances_km(regles, ville, lieu):
    """Du chantier au bois qu'on coupe aujourd'hui, le plus proche de la place encore debout, à la halle et à la carrière."""
    carriere, halle = ville.site.document["carriere"], _metiers.commun(ville.site, "halle")
    bois = ville.site.lisiere(ville.cite.bois_coupe_kg / regles.bois["kg_par_m2"])
    return {"bois": _km(regles, lieu, bois), PLANCHES: _km(regles, lieu, (halle["x"], halle["y"])) if halle else 0.0,
            "pierre": _km(regles, lieu, (carriere["x"], carriere["y"]))}


def _journees(monde, cell_id, journees):
    return _modificateurs.ajuster_journees(monde, cell_id, max(1, math.ceil(round(journees, _DECIMALES))))


def _part_de_l_etape(kg, parts, rang):
    """Les kilos entiers de cette étape : la différence de deux cumuls arrondis, pour que la somme des étapes fasse le tout."""
    return float(round(kg * math.fsum(parts[:rang + 1])) - round(kg * math.fsum(parts[:rang])))


def _taches(monde, regles, cell_id, besoin, parts, km, bras):
    """Les tâches de chaque étape, dans l'ordre : ses matières puis sa pose, en autant de tranches qu'il faut pour qu'aucune
    ne dépasse `tranche_jours` de tous les bras. Chaque étape des `parts` se monte, même sans matière."""
    taches, poses = [], _poses(regles, besoin, parts)
    for rang, etape in enumerate(regles.etapes[:len(poses)]):
        travaux = []
        for matiere in MATIERES:
            kg = _part_de_l_etape(besoin[matiere], parts["bois" if matiere == PLANCHES else matiere], rang)
            if kg > 0:
                travaux.append((matiere, kg, kg / getattr(regles, matiere)["kg_par_journee"]
                                + kg * km[matiere] / regles.charroi["kg_km_par_journee"]))
        travaux.append((POSE, 0.0, poses[rang]))
        jours = math.fsum(journees for *_x, journees in travaux) / bras
        tranches = max(1, math.ceil(round(jours / regles.chantiers["tranche_jours"], _DECIMALES)))
        for _ in range(tranches):
            taches += [Tache(etape, travail, _journees(monde, cell_id, journees / tranches), kg / tranches)
                       for travail, kg, journees in travaux]
    return tuple(taches)


def projeter(monde, ville, cell_id, ouvrage, lot=None, usage=None, planches_promises_kg=0, geste=AMELIORER):
    """Ce que serait le chantier ouvert aujourd'hui : d'où il part, où il mène, ses tâches et ses bras.

    La place est vérifiée avant (`_refus_de_la_place`) : ici le lot est ouvert, et l'étape suivante existe.
    `planches_promises_kg` : ce que les chantiers déposés avant lui prendront à la halle.
    """
    regles = charger_regles()
    if ouvrage == MAISON:
        terrain, debout = ville.lots[lot], ville.maisons.get(lot)
        de = 0 if debout is None else debout.niveau
        actuelle = _besoin_d_une_maison(regles, ville.site, terrain, de)
        if usage == PUITS and debout is None:
            vers, besoin = 1, {"bois": regles.puits["bois_kg"], "pierre": regles.puits["pierre_kg"], POSE: regles.puits["pose_journees"]}
            parts = dict.fromkeys(besoin, [1.0])
        elif geste == AMENAGER:
            # La maison reste debout : elle garde son niveau, et tout tient dans la première étape.
            vers, besoin = de, {m: regles.amenager[m] * actuelle[m] for m in actuelle}
            parts = dict.fromkeys(actuelle, [1.0])
        else:
            ruine = next((r for r in ville.cite.ruines if r.lot == lot), None)
            if ruine is not None:
                # D'une maison brûlée, seule la pierre ressert.
                actuelle = _besoin_d_une_maison(regles, ville.site, terrain, ruine.niveau) | {"bois": 0.0}
            vers, besoin = de + 1, _net(regles, _besoin_d_une_maison(regles, ville.site, terrain, de + 1), actuelle)
            parts, usage = regles.niveaux[de], usage if debout is None else debout.usage
        nom = regles.puits["nom"] if usage == PUITS else regles.niveaux[vers - 1]["nom"]
        lieu, bras = (terrain.ax, terrain.ay), regles.chantiers["bras_d_une_maison"]
    elif ouvrage == REPARATION:
        from sim import siege
        de, vers, besoin = 0, 1, siege.besoin_de_la_reparation(monde, cell_id)
        parts, nom, bras = dict.fromkeys(besoin, [1.0]), siege.charger_regles().reparation["nom"], _bras_de(ouvrage)
        lieu = siege.lieu_des_degats(monde, cell_id)
        lot = usage = None
    else:
        de = ville.etapes[ouvrage]
        vers = de + 1
        neufs, otes = _neufs_et_otes(ville.site, regles, ouvrage, de + 1)
        besoin = _net(regles, _besoin_des_ouvrages(regles, neufs), _besoin_des_ouvrages(regles, otes))
        parts, nom, bras = regles.parts_d_un_ouvrage, _nom_de_l_etape(ville.site, ouvrage, de + 1), regles.chantiers["bras_d_un_ouvrage"]
        points = ville.site.document["forteresse"]["cour"] if ouvrage == FORTERESSE else ville.site.document["place"]
        lieu = tuple(math.fsum(p[k] for p in points) / len(points) for k in (0, 1))
        lot = usage = None
    besoin = _avec_les_planches(regles, besoin, max(0.0, _metiers.en_stock_kg(monde, cell_id, PLANCHES) - planches_promises_kg))
    taches = _taches(monde, regles, cell_id, besoin, parts, distances_km(regles, ville, lieu), bras)
    return SimpleNamespace(ouvrage=ouvrage, lot=lot, usage=usage, de=de, vers=vers, nom=nom, bras=bras, taches=taches,
                           journees=sum(t.journees for t in taches),
                           kg={m: math.fsum(t.kg for t in taches if t.travail == m) for m in MATIERES})


# ---------- Le dépôt ----------

def _refus_de_la_place(monde, regles, ville, cell_id, ouvrage, lot, usage, promis, geste):
    """Pourquoi ce lot ou cet ouvrage ne peut pas s'ouvrir, avant tout compte ; None s'il le peut.

    `promis` : les (ouvrage, lot) déposés pour le tick suivant. `geste` : ce qu'on veut faire d'un lot.
    """
    if ouvrage not in (MAISON, *OUVRAGES, REPARATION):
        return f"ouvrage inconnu : {ouvrage!r} ({', '.join((MAISON, *OUVRAGES, REPARATION))})"
    if ouvrage == MAISON and (isinstance(lot, bool) or not isinstance(lot, int) or lot not in ville.lots):
        return f"lot inconnu de cette ville : {lot!r}"
    if (ouvrage, lot) in promis:
        return "un chantier y commence demain"
    if any((c.ouvrage, c.lot) == (ouvrage, lot) for c in ville.cite.chantiers):
        return "un chantier y est déjà ouvert"
    if ouvrage in OUVRAGES:
        if ville.etapes[ouvrage] >= _derniere_etape(ville.site, ouvrage):
            return f"{regles.agrandir[ouvrage]['nom']} est achevée : elle ne s'agrandit plus"
        return None
    if ouvrage == REPARATION:
        from sim.siege import besoin_de_la_reparation
        return None if besoin_de_la_reparation(monde, cell_id) is not None else "les murs et les portes tiennent : rien à réparer"
    if lot in ville.puits:
        return "ce lot porte un puits"
    debout = ville.maisons.get(lot)
    if geste == AMELIORER:
        if debout is None:
            return "aucune maison à améliorer sur ce lot"
        return None if debout.niveau < len(regles.niveaux) else "cette maison est déjà au plus haut niveau"
    if usage not in usages():
        return f"usage inconnu : {usage!r} ({', '.join(sorted(usages()))})"
    if geste == BATIR and debout is not None:
        return "ce lot porte déjà une maison"
    if geste == AMENAGER and debout is None:
        return "aucune maison à aménager sur ce lot"
    if geste == AMENAGER and debout.usage == usage:
        return "cette maison sert déjà à cela"
    if geste == AMENAGER and usage == PUITS:
        return "un puits se creuse sur un lot nu"
    refus = _metiers.refus_de_la_place(cell_id, ville.lots[lot], usage)
    if refus is not None or geste == AMENAGER:
        return refus
    from sim.intentions import le_plan_touche
    return "une rue ou une parcelle tracée passe sur ce lot" if le_plan_touche(monde, cell_id, ville.site.emprise(ville.lots[lot])) else None


def salaires_promis_kg(monde, maison, engages=()):
    """Le grain que cette maison doit d'avance à ses chantiers ouverts et à ceux qu'elle vient de déposer."""
    jours, promis = charger_regles().chantiers["avance_jours"], []
    for cell_id, cite in sorted(monde.cites.items()):
        for c in cite.chantiers:
            if c.maison == maison:
                promis.append(min(c.journees - c.fourni, jours * _bras_de(c.ouvrage)) * salaire_journee_kg(monde, cell_id))
    return math.fsum((*promis, *engages))


def _bras_de(ouvrage):
    """Les hommes qu'un chantier de cet ouvrage emploie au plus chaque jour."""
    if ouvrage == REPARATION:
        from sim import siege
        return siege.charger_regles().reparation["bras"]
    return charger_regles().chantiers["bras_d_une_maison" if ouvrage == MAISON else "bras_d_un_ouvrage"]


def avance_kg(monde, cell_id, projet):
    """Le grain qu'il faut au grenier pour ouvrir : `avance_jours` de tous ses bras, ou tout le chantier s'il est plus court."""
    jours = charger_regles().chantiers["avance_jours"]
    return min(projet.journees, jours * projet.bras) * salaire_journee_kg(monde, cell_id)


def juger(monde, maison, cell_id, ouvrage, lot=None, usage=None, geste=BATIR, deposes=()):
    """`(refus, projet)` : la raison du refus, ou None, et le chantier projeté dès que la place le permet.

    `deposes` : les chantiers déjà déposés pour le tick suivant ; ni leur grain ni leurs planches ne se promettent deux fois.
    Rien n'est écrit : le dépôt, le devis et l'IA jugent à l'identique.
    """
    from sim.batiments import grain_du_grenier_kg
    regles = charger_regles()
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        return f"maison inconnue ou mal formée : {maison!r}", None
    ville = lire_cite(monde, cell_id)
    if ville is None:
        return f"aucune ville dessinée dans la cellule {cell_id!r} : elle ne se bâtit pas lot par lot", None
    bourg = next((l for l in monde.cells[cell_id].lieux if l.rang == 0), None)
    if bourg is None or bourg.maitre != maison:
        return f"pas sur vos terres : le bourg de la cellule {cell_id} est à {getattr(bourg, 'maitre', None)!r}", None
    ici = [d for d in deposes if d.cell_id == cell_id]
    refus = _refus_de_la_place(monde, regles, ville, cell_id, ouvrage, lot, usage, {(d.ouvrage, d.lot) for d in ici}, geste)
    if refus is not None:
        return refus, None
    projet = projeter(monde, ville, cell_id, ouvrage, lot, usage, math.fsum(d.planches_kg for d in ici), geste)
    restes = {"bois": bois_sur_pied_kg(regles, ville), "pierre": pierre_en_place_kg(ville)}
    for matiere in restes:
        if projet.kg[matiere] > restes[matiere]:
            return f"pas assez de {matiere} : {_kg(projet.kg[matiere])} demandés, {_kg(restes[matiere])} à portée", projet
    avance, garde = avance_kg(monde, cell_id, projet), _consignes.reserve_kg(monde, cell_id)
    libre = grain_du_grenier_kg(monde, maison) - salaires_promis_kg(monde, maison, [d.avance_kg for d in deposes if d.maison == maison]) - garde
    if libre < avance:
        reserve = f", la réserve de {_consignes.lire(monde, cell_id).reserve} jours mise à part" if garde else ""
        return f"grenier insuffisant : {_kg(avance)} de grain d'avance demandés, {_kg(max(0.0, libre))} disponibles{reserve}", projet
    metiers = lire_habitants_par_metier(monde.cells[cell_id])
    paysans = monde.cells[cell_id].population if metiers == -1 else metiers.get(_constantes.METIER_PAYSANS, 0)
    if paysans < projet.bras:
        return f"pas assez de bras : {projet.bras} paysans par jour demandés, {paysans} paysans au pays", projet
    return None, projet


def _kg(kilos):
    from sim.guerre import ecrire_nombre
    return f"{ecrire_nombre(kilos, 0)} kg"


def ouvrir(monde, maison, cell_id, ouvrage, lot, usage, geste=BATIR):
    """Ouvre le chantier jugé au dépôt : ses tâches se comptent aujourd'hui, durée modifiée comprise ; ses planches quittent la halle."""
    ville = lire_cite(monde, cell_id)
    projet = projeter(monde, ville, cell_id, ouvrage, lot, usage, geste=geste)
    _metiers.prendre_a_la_halle(monde, cell_id, PLANCHES, projet.kg[PLANCHES])
    chantier = Chantier(ville.cite.ouverts, ouvrage, projet.lot, projet.usage, projet.vers, maison, monde.ticks_ecoules, projet.taches)
    monde.cites = {**monde.cites, cell_id: replace(ville.cite, chantiers=(*ville.cite.chantiers, chantier),
                                                   ouverts=ville.cite.ouverts + 1)}
    return chantier


# ---------- Le jour ----------

def avancer(monde):
    """Un jour de chantier dans chaque cité, par identifiant ; ce qu'on a coupé repousse."""
    cites = getattr(monde, "cites", None)
    if not cites:
        return
    from sim.guerre import places_assiegees
    from sim.siege import reparer
    regles, assiegees = charger_regles(), places_assiegees(monde)
    nouvelles = {}
    for cell_id, cite in sorted(cites.items()):
        pousse = regles.bois["repousse_par_an"] * _constantes.TICK_DURATION_DAYS / _constantes.CALENDAR_DAYS_PER_YEAR
        cite = replace(cite, bois_coupe_kg=cite.bois_coupe_kg * (1 - pousse))
        acheves = []
        for chantier in cite.chantiers:
            suite = _travailler(monde, cell_id, chantier, cell_id in assiegees)
            avant, apres = avancement(chantier).livre, avancement(suite).livre
            cite = replace(cite, chantiers=tuple(suite if c.identifiant == suite.identifiant else c for c in cite.chantiers),
                           bois_coupe_kg=cite.bois_coupe_kg + apres["bois"] - avant["bois"],
                           pierre_tiree_kg=cite.pierre_tiree_kg + apres["pierre"] - avant["pierre"])
            if suite.fourni >= suite.journees:
                acheves.append(suite)
        for chantier in acheves:
            cite = _achever(cite, chantier)
            if chantier.ouvrage == REPARATION:
                reparer(monde, cell_id, chantier.debut)
        nouvelles[cell_id] = cite
        if acheves:
            monde.cites = {**cites, **nouvelles}
            poser_les_effets(monde, cell_id)
    monde.cites = {**cites, **nouvelles}


def _travailler(monde, cell_id, chantier, assiegee):
    """Le chantier après la journée : ses bras, payés, ou la raison qui les a retenus."""
    from sim.batiments import embaucher
    if assiegee:
        return replace(chantier, bras=0, arret="place_assiegee")
    voulus = min(_bras_de(chantier.ouvrage), chantier.journees - chantier.fourni)
    personnes, arret = embaucher(monde, cell_id, chantier.maison, voulus, _consignes.reserve_kg(monde, cell_id))
    jour = jour_courant(monde)
    if personnes and jour is not None:
        jour.salaires[chantier.maison] = jour.salaires.get(chantier.maison, 0) + personnes * salaire_journee_kg(monde, cell_id)
    return replace(chantier, fourni=chantier.fourni + personnes, bras=personnes, arret=arret)


def _achever(cite, chantier):
    restants = tuple(c for c in cite.chantiers if c.identifiant != chantier.identifiant)
    if chantier.ouvrage == REPARATION:
        return replace(cite, chantiers=restants)
    if chantier.ouvrage != MAISON:
        return replace(cite, chantiers=restants, **{chantier.ouvrage: chantier.vers})
    maisons = {m.lot: m for m in cite.maisons}
    maisons[chantier.lot] = MaisonDeLot(chantier.lot, chantier.usage, chantier.vers)
    return replace(cite, chantiers=restants, maisons=tuple(maisons[lot] for lot in sorted(maisons)),
                   ruines=tuple(r for r in cite.ruines if r.lot != chantier.lot))


def changer_de_maitre(monde, cell_id, de, vers):
    """La place est prise : ses chantiers passent au nouveau maître, qui les paiera."""
    cite = getattr(monde, "cites", {}).get(cell_id)
    if cite is not None:
        monde.cites = {**monde.cites, cell_id: replace(cite, chantiers=tuple(
            replace(c, maison=vers) if c.maison == de else c for c in cite.chantiers))}


# ---------- Les effets ----------

def effets(ville):
    """`(nom, source, grandeur, valeur)` de tout ce qui a changé depuis 1400, dans un ordre fixé.

    Une maison pèse par la part des foyers du bourg de 1400 qu'elle loge et par le poids de son niveau, moins
    celui qu'elle avait au premier jour ; une ruine ne pèse plus rien. Un ouvrage pèse par étape gagnée.
    """
    regles, sommes = charger_regles(), {}

    def peser(usage, lot, niveau):
        avant = ville.premieres.get(lot)
        poids = (regles.niveaux[niveau - 1]["poids"] if niveau else 0) - (0 if avant is None else regles.niveaux[avant.niveau - 1]["poids"])
        sommes.setdefault(usage, []).append(poids * ville.site.lots[lot].foyers / ville.foyers)

    for maison in ville.cite.maisons:
        peser(maison.usage, maison.lot, maison.niveau)
    for ruine in ville.cite.ruines:
        if ruine.lot in ville.premieres:
            peser(ville.premieres[ruine.lot].usage, ruine.lot, 0)
    lignes = []
    for usage, parts in sorted(sommes.items()):
        if usage not in regles.usages:
            continue  # un atelier n'a pas d'effet à lui : ce sont ses biens qui en ont (`sim.metiers`) ; un puits non plus
        chiffres, part = regles.usages[usage], math.fsum(parts)
        lignes.append((chiffres["effet" if part > 0 else "effet_perdu"], usage, chiffres["grandeur"], chiffres["par_part_des_foyers"] * part))
    for ouvrage in OUVRAGES:
        gagnees, chiffres = ville.etapes[ouvrage] - ville.premieres_etapes[ouvrage], regles.agrandir[ouvrage]
        lignes += [(chiffres["effet"], ouvrage, grandeur, gagnees * valeur)
                   for grandeur, valeur in sorted(chiffres["par_etape"].items())]
    return [ligne for ligne in lignes if ligne[-1]]


def poser_les_effets(monde, cell_id):
    """Remplace les modificateurs de la cité par ceux de son état : un par source et par grandeur.

    Ceux des maisons se posent au bourg : ses habitants y naissent, ses champs s'y labourent. Ceux d'un
    ouvrage couvrent la cellule entière.
    """
    prefixe = f"{SOURCE}:cite-{cell_id}-"
    restent = [p for p in monde.modificateurs if not p.source.startswith(prefixe)]
    neufs = [_modificateurs.Pose(f"cite-{quoi}-{grandeur}", nom, grandeur, valeur, prefixe + quoi,
                                 ("cellule", cell_id) if quoi in OUVRAGES else ("lieu", cell_id, 0), monde.ticks_ecoules, None)
             for nom, quoi, grandeur, valeur in effets(lire_cite(monde, cell_id))]
    monde.modificateurs = sorted([*restent, *neufs], key=_modificateurs._ordre)


# ---------- Ce que le service donne ----------

def _chantier_servi(regles, site, chantier):
    """Le chantier et ses étapes, toutes nommées. `amenagement` : la maison reste debout, et seule la première étape est prévue,
    comme d'un puits ou d'une réparation."""
    from sim.siege import charger_regles as regles_du_siege
    etat, puits, reparation = avancement(chantier), chantier.usage == PUITS, chantier.ouvrage == REPARATION
    reste, d_un_coup = chantier.journees - chantier.fourni, len(etat.par_etape) < len(regles.etapes)
    amenagement = d_un_coup and not puits and not reparation
    seule = regles.puits["etape"] if puits else regles_du_siege().reparation["nom"] if reparation else regles.amenager["nom"]
    mots = {**regles.mots_des_etapes, **({etat.etape: seule} if d_un_coup else {})}
    return {
        "identifiant": chantier.identifiant, "ouvrage": chantier.ouvrage, "lot": chantier.lot, "usage": chantier.usage,
        "vers": chantier.vers, "etages": None if chantier.lot is None else 0 if puits else etages_de(site.lots[chantier.lot], chantier.vers),
        "maison": chantier.maison, "etape": etat.etape, "etape_dite": mots[etat.etape],
        "travail": etat.travail, "part": etat.part, "amenagement": amenagement,
        "etapes": [{"etape": e, "dite": mots[e], "prevue": e in etat.par_etape, "part": part, "monte": monte}
                   for e in regles.etapes for part, monte in [etat.par_etape.get(e, (0.0, 0.0))]],
        "journees": chantier.journees, "journees_faites": chantier.fourni,
        "jours_restants": math.ceil(reste / _bras_de(chantier.ouvrage)), "bras": chantier.bras, "arret": chantier.arret,
        **{f"{m}_kg": math.fsum(t.kg for t in chantier.taches if t.travail == m) for m in MATIERES},
        **{f"{m}_livre_kg": etat.livre[m] for m in MATIERES}, **{f"{m}_sur_place_kg": etat.livre[m] - etat.monte[m] for m in MATIERES}}


def document_de_la_cite(monde, cell_id):
    """La ville dessinée de la cellule telle que Unity la dresse par-dessus son premier jour ; None sans ville dessinée.

    `maisons` : celles que le dessin du site ne montre plus telles qu'elles sont : neuves, améliorées, ou tenues par un
    atelier de 1400. `ruines` : celles qui ont brûlé, telles qu'elles étaient ; le dessin ne les montre plus. `puits` : les
    lots où l'on en a creusé un. `promis` : les chantiers déposés, qui s'ouvrent au tick suivant.
    `niveaux` et `usages` : comment une maison se nomme, du plus pauvre niveau au plus riche. `avis` : le feu et la fièvre
    qui viennent d'arriver (`sim.quartiers`). `degats` : les pans et les portes qu'un assaut a abîmés ; `siege` : qui
    campe devant ses murs, ou None (`sim.siege`).
    """
    from sim import quartiers, siege
    from sim.batiments import grain_du_grenier_kg
    from sim.intentions import chantiers_deposes
    regles, ville, deposes = charger_regles(), lire_cite(monde, cell_id), chantiers_deposes(monde)
    if ville is None:
        return None
    bourg = next(l for l in monde.cells[cell_id].lieux if l.rang == 0)
    salaire, noms = salaire_journee_kg(monde, cell_id), _modificateurs.charger_donnees().grandeurs
    changees = {m.lot for m in ville.cite.maisons}
    return {
        "cell_id": cell_id, "nom": ville.site.document["nom"], "maitre": bourg.maitre,
        "maison_du_joueur": monde.maison_du_joueur, "habitants": bourg.population,
        "niveaux": [n["nom"] for n in regles.niveaux], "usages": {u: d["nom"] for u, d in usages().items()},
        "foyers": ranger_en_foyers(bourg.population).nombre,
        "maisons": [m.en_document() | {"foyers": ville.site.lots[m.lot].foyers, "etages": etages_de(ville.site.lots[m.lot], m.niveau)}
                    for lot, m in sorted(ville.maisons.items()) if lot in changees or m.usage != ville.site.lots[lot].usage],
        "ruines": [r.en_document() | {"etages": etages_de(ville.site.lots[r.lot], r.niveau),
                                      "il_y_a_jours": (monde.ticks_ecoules - r.tick) * _constantes.TICK_DURATION_DAYS} for r in ville.cite.ruines],
        "puits": list(ville.puits), "degats": siege.document_des_degats(monde, cell_id),
        "siege": siege.document_de_l_assiegeant(monde, cell_id),
        **{o: ville.etapes[o] for o in OUVRAGES},
        "chantiers": [_chantier_servi(regles, ville.site, c) | {"grain_restant_kg": salaire * (c.journees - c.fourni)} for c in ville.cite.chantiers],
        "promis": [{"ouvrage": d.ouvrage, "lot": d.lot} for d in deposes if d.cell_id == cell_id],
        # Le grenier du maître, et ce que ses chantiers ouverts et déposés en ont déjà promis.
        "grenier_kg": grain_du_grenier_kg(monde, bourg.maitre),
        "promis_kg": salaires_promis_kg(monde, bourg.maitre, [d.avance_kg for d in deposes if d.maison == bourg.maitre]),
        "bois_sur_pied_kg": bois_sur_pied_kg(regles, ville), "bois_coupe_kg": ville.cite.bois_coupe_kg,
        "coupe_m2": ville.cite.bois_coupe_kg / regles.bois["kg_par_m2"], "pierre_en_place_kg": pierre_en_place_kg(ville),
        "effets": [{"nom": nom, "source": quoi, "grandeur": grandeur, "grandeur_dite": noms[grandeur].nom, "valeur": valeur}
                   for nom, quoi, grandeur, valeur in effets(ville)],
        "avis": quartiers.avis(monde, cell_id),
        "tick": monde.ticks_ecoules, "date": monde.date_simulation,
    }


def devis(monde, maison, cell_id, ouvrage, lot=None, usage=None):
    """Ce que coûterait ce chantier aujourd'hui, ce qu'il changerait, et pourquoi le dépôt le refuserait (ou None).

    Sur un lot nu, `usage` dit ce qu'on y bâtit ; sur un lot bâti, un autre usage que le sien l'aménage, et sans usage,
    ou avec le sien, elle s'améliore ; les murs se réparent. `geste` dit lequel. `atelier` : ce qu'il ferait à cette place, pour un
    usage de métier. `endroit` : ce que la place y gagne et y risque, et ce qu'elle change autour (`sim.quartiers`). Rien n'est écrit.
    """
    from sim import quartiers, siege
    from sim.intentions import chantiers_deposes
    regles, ville = charger_regles(), lire_cite(monde, cell_id)
    debout = None if ouvrage != MAISON or ville is None else ville.maisons.get(lot)
    geste = REPARER if ouvrage == REPARATION else AMELIORER if ouvrage != MAISON else BATIR if debout is None else AMELIORER if usage in (None, debout.usage) else AMENAGER
    refus, projet = juger(monde, maison, cell_id, ouvrage, lot, usage, geste, chantiers_deposes(monde))
    document = {"cell_id": cell_id, "ouvrage": ouvrage, "lot": lot, "geste": geste, "refus": refus}
    if projet is None:
        return document
    chiffres = (usages()[projet.usage] if ouvrage == MAISON else siege.charger_regles().reparation if ouvrage == REPARATION
                else regles.agrandir[ouvrage])
    apres = _achever(ville.cite, Chantier(-1, ouvrage, projet.lot, projet.usage, projet.vers, maison, 0, projet.taches))
    etapes = {o: ville.etapes[o] if getattr(apres, o) is None else getattr(apres, o) for o in OUVRAGES}
    deja = {(quoi, grandeur): valeur for _n, quoi, grandeur, valeur in effets(ville)}
    noms, future = _modificateurs.charger_donnees().grandeurs, SimpleNamespace(**{**vars(ville), "cite": apres, "etapes": etapes})
    gains = [{"nom": nom, "source": q, "grandeur": g, "grandeur_dite": noms[g].nom, "valeur": v - deja.get((q, g), 0)}
             for nom, q, g, v in effets(future) if v != deja.get((q, g), 0)]
    return document | {
        "usage": projet.usage, "de": projet.de, "vers": projet.vers, "nom": projet.nom, "dit": chiffres["dit"],
        "journees": projet.journees, "bras_par_jour": projet.bras, "jours": math.ceil(projet.journees / projet.bras),
        "grain_kg": projet.journees * salaire_journee_kg(monde, cell_id), "avance_kg": avance_kg(monde, cell_id, projet),
        **{f"{m}_kg": projet.kg[m] for m in MATIERES}, "effets": gains,
        "atelier": None if ouvrage != MAISON else _metiers.prevoir(monde, cell_id, lot, projet.usage, projet.vers),
        "endroit": None if ouvrage != MAISON else quartiers.endroit(monde, cell_id, ville, future, lot)}


def journees_restantes(monde, maison) -> dict:
    """cell_id → journées encore à payer par cette maison dans ses cités (l'IA les compte dans sa réserve)."""
    restantes = {}
    for cell_id, cite in sorted(getattr(monde, "cites", {}).items()):
        dues = sum(c.journees - c.fourni for c in cite.chantiers if c.maison == maison)
        if dues:
            restantes[cell_id] = dues
    return restantes


def lots_pris(monde, cell_id, deposes=()) -> dict:
    """lot → emprise de sa maison, pour celles qui sont bâties, en ruine, en chantier ou déposées depuis 1400."""
    cite, site = getattr(monde, "cites", {}).get(cell_id, Cite()), site_de(cell_id)
    lots = {m.lot for m in (*cite.maisons, *cite.ruines)} | {c.lot for c in cite.chantiers if c.ouvrage == MAISON}
    lots |= {d.lot for d in deposes if (d.cell_id, d.ouvrage) == (cell_id, MAISON)}
    return {lot: site.emprise(site.lots[lot]) for lot in sorted(lots)}
