"""Le prix du grain, ce que les provinces se paient l'une à l'autre, et le grenier des princes au marché.

Une fois par mois, chaque terre a son prix : celui que fait son propre grain, selon les jours qu'elle en a, ou celui
d'une voisine, charroi compris, quand il est plus bas. Le grain que le commerce porte chaque jour d'une province à
l'autre se paie à ce prix ; il n'attend jamais les pièces. Le même mois, le prince vend ou achète au marché de son siège
selon l'ordre qu'il a donné à son grenier : le grain et les pièces changent de mains, rien ne naît.

Les chiffres vivent dans `data/marche.toml` (niveau 2).
"""
from dataclasses import dataclass, field
import functools
import heapq
import math
from pathlib import Path

import sim.constants as _constantes
from sim import monnaie as _monnaie
from sim.lecture_toml import lire_toml
from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

_CHEMIN = Path(__file__).parents[1] / "data" / "marche.toml"
KG_PAR_TONNE = 1000
# Le rang du jour du mois où les prix se font : loin des comptes, qui ouvrent le mois.
JOUR_DU_MARCHE = 15
VENDRE, ACHETER = 1, -1

_SECTIONS = {
    "prix": ("florins_par_tonne", "jours_ordinaires", "elasticite", "au_moins", "au_plus", "charroi_par_jour",
             "mer_par_jour"),
    "commerce": ("part_des_pieces_par_jour",),
    "grenier": ("par_defaut", "marge", "part_des_pieces", "part_du_tresor", "part_du_grain", "ordres"),
    "ia": ("cher", "mois_au_plus_bas"),
}
_PARTS = {"part_des_pieces_par_jour", "marge", "part_des_pieces", "part_du_tresor", "part_du_grain", "elasticite"}


class MarcheInvalide(ValueError):
    """Une donnée du marché que le monde refuse, avec le champ qu'elle nomme."""


@dataclass(frozen=True)
class Ordre:
    """Ce qu'un prince fait de son grenier : `sens` 1 vend, -1 achète, 0 garde ; `mois` de pain qu'il garde ou qu'il veut."""

    id: str
    nom: str
    sens: int
    mois: float


@dataclass(frozen=True)
class Regles:
    prix: dict
    commerce: dict
    grenier: dict
    ia: dict
    ordres: dict


@dataclass
class Marche:
    """`prix` : cell_id → florins d'une tonne de grain. `ordres` : maison → son ordre, seulement s'il diffère du défaut."""

    prix: dict = field(default_factory=dict)
    ordres: dict = field(default_factory=dict)

    def en_document(self) -> dict:
        return {"prix": {str(cid): prix for cid, prix in sorted(self.prix.items())},
                "ordres": dict(sorted(self.ordres.items()))}


def lire_regles(document) -> Regles:
    """Valide un document déjà lu : sections et champs exacts, parts entre 0 et 1, ordre par défaut présent."""
    if not isinstance(document, dict) or set(document) != set(_SECTIONS):
        raise MarcheInvalide(f"sections {sorted(_SECTIONS)} attendues")
    for section, champs in _SECTIONS.items():
        if not isinstance(document[section], dict) or set(document[section]) != set(champs):
            raise MarcheInvalide(f"{section} : champs {', '.join(champs)} attendus")
        for champ, valeur in document[section].items():
            if champ in ("par_defaut", "ordres"):
                continue
            borne = 1 if champ in _PARTS else math.inf
            if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not 0 <= valeur <= borne:
                raise MarcheInvalide(f"{section}.{champ} : nombre de 0 à {borne} attendu, reçu {valeur!r}")
    ordres = {}
    for brut in document["grenier"]["ordres"]:
        if not isinstance(brut, dict) or set(brut) != {"id", "nom", "sens", "mois"} or brut["id"] in ordres:
            raise MarcheInvalide(f"grenier.ordres : id, nom, sens et mois attendus, une fois chacun, reçu {brut!r}")
        if brut["sens"] not in (ACHETER, 0, VENDRE) or not brut["mois"] >= 0:
            raise MarcheInvalide(f"grenier.ordres.{brut['id']} : sens -1, 0 ou 1 et mois positifs attendus")
        ordres[brut["id"]] = Ordre(**brut)
    if document["grenier"]["par_defaut"] not in ordres:
        raise MarcheInvalide(f"grenier.par_defaut : un de {', '.join(ordres)} attendu")
    return Regles(**document, ordres=ordres)


@functools.lru_cache(maxsize=None)
def charger_regles() -> Regles:
    """`data/marche.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


def marche_de(monde) -> Marche | None:
    """Le marché du monde ; None pour un monde construit à la main, qui n'en a pas."""
    return getattr(monde, "marche", None)


# --- Le prix -----------------------------------------------------------------------------

def jours_de_grain(cellule) -> float | None:
    """Les jours que la terre mangerait sur ce que portent ses paniers ; None sans habitants."""
    ration = _constantes.consommation_kg_par_habitant_par_tick(_constantes.MARCHANDISE_NOURRITURE)
    if cellule.population <= 0:
        return None
    return max(0.0, lire_stock_marchandise(cellule, _constantes.MARCHANDISE_NOURRITURE)) / (cellule.population * ration)


def prix_du_grain_d_ici(cellule, regles) -> float:
    """Ce que vaudrait la tonne si la terre n'avait que son propre grain."""
    jours, prix = jours_de_grain(cellule), regles.prix
    if jours is None:
        return prix["florins_par_tonne"]
    rarete = prix["au_plus"] if jours <= 0 else (prix["jours_ordinaires"] / jours) ** prix["elasticite"]
    return prix["florins_par_tonne"] * max(prix["au_moins"], min(prix["au_plus"], rarete))


def etablir_les_prix(monde, regles=None) -> None:
    """Le prix de chaque terre : le sien, ou celui du grain d'une voisine rendu chez elle, le plus bas des deux. Rien
    n'entre dans une place assiégée ni n'en sort."""
    from sim import negoce
    from sim.guerre import places_assiegees
    regles = charger_regles() if regles is None else regles
    fermees, par_jour = places_assiegees(monde), (regles.prix["charroi_par_jour"], regles.prix["mer_par_jour"])
    prix = {cid: prix_du_grain_d_ici(cellule, regles) for cid, cellule in sorted(monde.cells.items())}
    reseau = negoce.reseau_des_routes(monde, negoce.charger_regles())
    file = [(florins, cid) for cid, florins in prix.items() if cid not in fermees]
    heapq.heapify(file)
    while file:
        florins, ici = heapq.heappop(file)
        if florins > prix[ici]:
            continue
        for voisine, _cout, jours, par_mer in reseau.get(ici, ()):
            rendu = florins + jours * par_jour[par_mer]
            if voisine not in fermees and rendu < prix[voisine]:
                prix[voisine] = rendu
                heapq.heappush(file, (rendu, voisine))
    marche_de(monde).prix = prix


def installer(monde) -> None:
    """Le marché du premier jour : ses prix, et aucun ordre donné."""
    monde.marche = Marche()
    etablir_les_prix(monde)


# --- Le commerce entre provinces --------------------------------------------------------------

def payer_le_grain(monde, transferts) -> None:
    """Chaque province paie à ses voisines le grain qui lui arrive, à mi-chemin des deux prix, sur une part de ses pièces."""
    marche, etat = marche_de(monde), _monnaie.monnaie_de(monde)
    if marche is None or etat is None or not transferts:
        return
    prix, factures = marche.prix, {}
    for source, receveur, kg, _arete in transferts:
        moitie = kg / KG_PAR_TONNE / (1 + 1)
        factures.setdefault(receveur, []).append((source, moitie * (prix[source] + prix[receveur])))
    part = charger_regles().commerce["part_des_pieces_par_jour"]
    for receveur, lignes in factures.items():
        bourses = etat.bourses[receveur]
        fortune, facture = math.fsum(bourses), math.fsum(pieces for _source, pieces in lignes)
        if fortune <= 0 or facture <= 0:
            continue
        permis = min(1.0, fortune * part / facture)
        garde = 1 - facture * permis / fortune
        etat.bourses[receveur] = [pieces * garde for pieces in bourses]
        for source, pieces in lignes:
            etat.bourses[source][0] += pieces * permis


# --- Le grenier du prince ----------------------------------------------------------------------

def ordre_du_grenier(monde, maison, regles) -> Ordre:
    marche = marche_de(monde)
    choisi = None if marche is None else marche.ordres.get(maison)
    return regles.ordres[regles.grenier["par_defaut"] if choisi is None else choisi]


def regler_le_grain(monde, maison, ordre, regles=None) -> None:
    """L'ordre vaut dès le prochain marché."""
    regles = charger_regles() if regles is None else regles
    ordres = {qui: choisi for qui, choisi in monde.marche.ordres.items() if qui != maison}
    if ordre != regles.grenier["par_defaut"]:
        ordres[maison] = ordre
    monde.marche.ordres = ordres


def pain_du_mois_kg(monde, maison) -> float:
    """Ce que mangent en un mois les gens des propres lieux de la maison."""
    routes = monde.routes_des_lieux
    if maison not in routes.noms:
        return 0.0
    gens = sum(monde.cells[cid].lieux[rang].population for cid, rang, _jours in
               routes.lieux_du_maitre(routes.noms.index(maison)))
    return (gens * _constantes.FENETRE_FLUX_TICKS
            * _constantes.consommation_kg_par_habitant_par_tick(_constantes.MARCHANDISE_NOURRITURE))


def refus_du_marche(monde, fiche) -> str | None:
    """Pourquoi le grenier de cette maison n'a pas de marché aujourd'hui."""
    from sim.guerre import places_assiegees
    if marche_de(monde) is None:
        return "ce monde n'a pas de marché"
    if fiche.cell_id is None or fiche.cell_id not in monde.cells or fiche.id not in monde.greniers:
        return "votre grenier est hors de la carte"
    if monde.cells[fiche.cell_id].lieux[fiche.rang].maitre != fiche.id:
        return "votre siège est aux mains d'un autre"
    if fiche.cell_id in places_assiegees(monde):
        return "votre siège est assiégé : rien n'entre ni ne sort"
    return None


def vente_du_mois(monde, fiche, ordre, regles, pieces_libres=None) -> tuple:
    """`(kg, florins)` que le prochain marché déplacerait sous cet ordre : positifs quand le prince vend, négatifs quand il
    achète ; `(0, 0)` quand il n'y a rien à faire."""
    from sim.intentions import grain_libre
    rien = (0.0, 0.0)
    if not ordre.sens or refus_du_marche(monde, fiche) is not None:
        return rien
    cid, grenier = fiche.cell_id, regles.grenier
    tonne = monde.marche.prix[cid]
    ecart = max(0.0, ordre.sens * (max(0.0, grain_libre(monde, fiche.id)) - ordre.mois * pain_du_mois_kg(monde, fiche.id)))
    if ordre.sens == VENDRE:
        florins_par_kg = tonne * (1 - grenier["marge"]) / KG_PAR_TONNE
        payeurs = grenier["part_des_pieces"] * math.fsum(monde.monnaie.bourses[cid])
        kg = min(ecart, payeurs / florins_par_kg)
        return kg, kg * florins_par_kg
    florins_par_kg = tonne * (1 + grenier["marge"]) / KG_PAR_TONNE
    if pieces_libres is None:
        pieces_libres = _monnaie.tresor_de(monde, fiche.id)
    au_marche = grenier["part_du_grain"] * max(0.0, lire_stock_marchandise(monde.cells[cid].lieux[fiche.rang],
                                                                          _constantes.MARCHANDISE_NOURRITURE))
    kg = min(ecart, au_marche, max(0.0, pieces_libres) * grenier["part_du_tresor"] / florins_par_kg)
    return -kg, -kg * florins_par_kg


def florins_du_mois(monde, maison) -> float:
    """Ce que le prochain marché rapporterait au trésor de la maison, ou lui coûterait."""
    marche = marche_de(monde)
    if marche is None or maison not in marche.ordres:
        return 0.0
    from sim.raisons import index_des_maisons
    regles = charger_regles()
    _kg, florins = vente_du_mois(monde, index_des_maisons(monde)[maison], ordre_du_grenier(monde, maison, regles), regles)
    return florins


def _au_marche(monde, fiche, ordre, regles) -> None:
    """Le grain passe du grenier au panier du siège, ou l'inverse, et les pièces vont à l'opposé."""
    kg, florins = vente_du_mois(monde, fiche, ordre, regles)
    if not kg:
        return
    nourriture, etat = _constantes.MARCHANDISE_NOURRITURE, monde.monnaie
    cellule = monde.cells[fiche.cell_id]
    for panier in (cellule, cellule.lieux[fiche.rang]):
        ecrire_stock_marchandise(panier, nourriture, lire_stock_marchandise(panier, nourriture) + kg)
    monde.greniers[fiche.id][nourriture] -= kg
    if kg > 0:
        bourses = etat.bourses[fiche.cell_id]
        garde = 1 - florins / math.fsum(bourses)
        etat.bourses[fiche.cell_id] = [pieces * garde for pieces in bourses]
        _monnaie.encaisser(etat, fiche.id, _monnaie.GRAIN, florins)
    else:
        _monnaie.payer(monde, fiche.id, -florins, _monnaie.GRAIN, fiche.cell_id, fiche.rang)


def avancer(monde) -> None:
    """Le jour du marché, les prix du mois se font, puis chaque prince vend ou achète selon son ordre."""
    marche = marche_de(monde)
    if marche is None or monde.ticks_ecoules % _constantes.FENETRE_FLUX_TICKS != JOUR_DU_MARCHE:
        return
    regles = charger_regles()
    etablir_les_prix(monde, regles)
    if marche.ordres:
        from sim.raisons import index_des_maisons
        par_id = index_des_maisons(monde)
        for maison in sorted(marche.ordres):
            if maison in par_id:
                _au_marche(monde, par_id[maison], ordre_du_grenier(monde, maison, regles), regles)
