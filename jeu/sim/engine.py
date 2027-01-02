"""
Moteur de simulation : boucle de tick.

`tick(world, rng)` avance le monde d'un pas de temps. Les maillons, dans
cet ordre — l'ordre est la mécanique, pas une convention :

    _affecter_artisans → les ateliers achevés emploient les paysans restants
    _apply_fabrication → les matières premières deviennent de l'objet
    _apply_extraction  → les gisements rendent des kg dans le panier
    _apply_production  → la nourriture pousse, avec variabilité rng
    prelevement.prelever → la part récoltée voyage et arrive au grenier
    monnaie.avancer    → les coffres arrivés entrent au trésor
    _apply_commerce    → les marchandises circulent entre cellules voisines
    _apply_consumption → on mange ; ce qui manque devient une dette en kg
    _update_hunger     → la faim suit la pénurie du tick, pas le stock restant
    _apply_mortality   → on meurt de la dette, proportionnellement
    _apply_natalite    → on naît là où on est rassasié et sans dette
    _apply_migration   → les affamés rejoignent un surplus par terre ou par mer

Le commerce vient avant la consommation : on mange ce qui vient d'arriver.
Il est calculé sur un instantané immuable, pour qu'un transfert ne dépende
pas de l'ordre de parcours des cellules, et il ne touche jamais à la dette.

Aucun littéral numérique nu dans les fonctions de calcul : toutes les
constantes réglables vivent dans `sim/constants.py`.
"""

import math
import random
from collections import defaultdict

from sim import constants as _constantes
from sim import flux as _flux
from sim import modificateurs as _modificateurs
from sim import evenements as _evenements
from sim import batiments as _batiments
from sim import cite as _cite
from sim import livre as _livre
from sim import metiers as _metiers
from sim import monnaie as _monnaie
from sim import negoce as _negoce
from sim import marche as _marche
from sim import foncier as _foncier
from sim import quartiers as _quartiers
from sim import siege as _siege
from sim import peste as _peste
from sim import guerre as _guerre
from sim import diplomatie as _diplomatie
from sim import empire as _empire
from sim import intrigue as _intrigue
from sim import papes as _papes
from sim import requetes as _requetes
from sim import vassalite as _vassalite
from sim import paix as _paix
import sim.lieux as _lieux
from sim.lieux import lieux_de_cellule
import sim.foyers as foyers
from sim import prelevement, departs
import sim.routes_interieures as routes
from sim import plan as _plan
from sim.model import (
    Cell,
    autres_marchandises,
    cellule_vers_dict,
    contenus_des_paniers,
    copier_panier,
    ecrire_aux_paniers,
    ecrire_habitants_par_metier,
    ecrire_stock_marchandise,
    lire_habitants_par_metier,
    lire_ouvriers_des_lieux,
    lire_ouvriers_du_jour,
    lire_stock_marchandise,
    ne_porte_que,
    verser_aux_paniers,
)

# Carte lue pendant un tick sur un monde chargé ; None hors tick ou sans carte.
_carte_du_tick: dict | None = None


class ReliefInvalideError(ValueError):
    """Classe de relief absente ou inconnue sur une cellule du monde chargé."""


class ClimatInvalideError(ValueError):
    """Climat absent ou durée de solstice invalide sur une cellule du monde chargé."""


class PluieInvalideError(ValueError):
    """Pluie absente ou inexploitable sur une cellule du monde chargé."""


class CrueInvalideError(ValueError):
    """Crue absente ou inexploitable sur une cellule du monde chargé."""


class LongueurFrontiereInvalideError(ValueError):
    """Longueur de frontière non numérique ou NaN sur une arête."""


class LongueurFacadeMaritimeInvalideError(ValueError):
    """Longueur de façade maritime absente ou non numérique sur une arête."""


class NoeudsMerMultiplesError(ValueError):
    """Plus d'un nœud hors du monde sur les arêtes maritimes."""


class KindsMaritimesMultiplesError(ValueError):
    """Plus d'une valeur de kind sur les arêtes maritimes identifiées."""


class RichesseGisementInvalideError(ValueError):
    """Classe de richesse absente ou inconnue sur un gisement de la carte."""


class PartCultiveeInvalideError(ValueError):
    """Part cultivée absente ou hors de ]0, 1] sur une cellule du monde chargé."""

# Le moteur lit TOUTES ses constantes réglables par le module `_constantes`,
# jamais par `from sim.constants import ...`. Un nom importé par valeur est
# figé au chargement : le remplacer en mémoire ne change alors rien au moteur,
# et un test de régime mesure un moteur inchangé en croyant mesurer le régime.
# La règle est uniforme et vérifiée par sim/tests/test_write_coverage.py.

def _facteur_relief_pour_cellule(cell: Cell, carte: dict) -> float:
    """Lit world.carte[cell_id]["relief"] et refuse toute classe inconnue."""
    raw = carte.get(cell.cell_id)
    if raw is None:
        raise ReliefInvalideError(
            f"cell_id={cell.cell_id} relief=absent de world.carte"
        )
    relief = raw.get("relief")
    if relief is None:
        raise ReliefInvalideError(
            f"cell_id={cell.cell_id} relief=None"
        )
    facteurs = _constantes.facteurs_production_par_relief()
    if relief not in facteurs:
        raise ReliefInvalideError(
            f"cell_id={cell.cell_id} relief={relief!r}"
        )
    return facteurs[relief]


def _facteur_eau_pour_cellule(cell: Cell, carte: dict) -> float:
    """Lit la pluie et la crue annuelles et refuse toute valeur invalide."""
    raw = carte.get(cell.cell_id)
    if not isinstance(raw, dict):
        raise PluieInvalideError(
            f"cell_id={cell.cell_id} pluie_mm_par_an=absente de world.carte"
        )
    pluie = raw.get("pluie_mm_par_an")
    if (
        isinstance(pluie, bool)
        or not isinstance(pluie, (int, float))
        or not math.isfinite(pluie)
        or pluie < 0
    ):
        raise PluieInvalideError(
            f"cell_id={cell.cell_id} pluie_mm_par_an={pluie!r}"
        )
    crue = raw.get("crue_mm_par_an")
    if (
        isinstance(crue, bool)
        or not isinstance(crue, (int, float))
        or not math.isfinite(crue)
        or crue < 0
    ):
        raise CrueInvalideError(
            f"cell_id={cell.cell_id} crue_mm_par_an={crue!r}"
        )
    return _constantes.facteur_eau(float(pluie) + float(crue))


def _lire_solstices(cell: Cell, carte: dict) -> tuple[float, float]:
    """Lit les deux durées de solstice depuis world.carte[cell_id]["climat"]."""
    raw = carte.get(cell.cell_id)
    if raw is None:
        raise ClimatInvalideError(
            f"cell_id={cell.cell_id} climat=absent de world.carte"
        )
    climat = raw.get("climat")
    if climat is None:
        raise ClimatInvalideError(
            f"cell_id={cell.cell_id} climat=None"
        )
    cle_ete = "duree_jour_solstice_ete_h"
    cle_hiver = "duree_jour_solstice_hiver_h"
    ete_h = climat.get(cle_ete)
    hiver_h = climat.get(cle_hiver)
    if type(ete_h) is not float and (not isinstance(ete_h, (int, float)) or isinstance(ete_h, bool)):
        raise ClimatInvalideError(
            f"cell_id={cell.cell_id} {cle_ete}={ete_h!r}"
        )
    if type(hiver_h) is not float and (not isinstance(hiver_h, (int, float)) or isinstance(hiver_h, bool)):
        raise ClimatInvalideError(
            f"cell_id={cell.cell_id} {cle_hiver}={hiver_h!r}"
        )
    return float(ete_h), float(hiver_h)


def _facteur_saison_pour_cellule(cell: Cell, carte: dict, jour: int) -> float:
    """Facteur saisonnier dérivé du climat de la cellule et du jour de l'année."""
    ete_h, hiver_h = _lire_solstices(cell, carte)
    duree = _constantes.duree_jour_h(jour, ete_h, hiver_h)
    return _constantes.facteur_saison(duree)


def _gisements_de(cell: Cell, carte: dict):
    """Liste des gisements de la cellule, ou None si la carte n'en porte pas."""
    raw = carte.get(cell.cell_id)
    if raw is None:
        return None
    return raw.get("gisements")


def _part_cultivee_pour_cellule(cell: Cell, carte: dict) -> float:
    """Lit la part cultivée que `World.charger` pose dans l'enregistrement de la cellule.

    Une part absente, non numérique, non finie ou hors de ]0, 1] est refusée : la terre mise
    en culture d'une cellule ne se devine pas."""
    raw = carte.get(cell.cell_id)
    part = raw.get(_constantes.CLE_PART_CULTIVEE) if isinstance(raw, dict) else None
    if (
        isinstance(part, bool)
        or not isinstance(part, (int, float))
        or not math.isfinite(part)
        or not 0 < part <= 1
    ):
        raise PartCultiveeInvalideError(
            f"cell_id={cell.cell_id} {_constantes.CLE_PART_CULTIVEE}={part!r}"
        )
    return float(part)


def _facteur_agricole(cell: Cell, carte: dict) -> float:
    """Part de la cellule aux champs : sa part cultivée, moins ce que prennent ses mines."""
    cultivee = _part_cultivee_pour_cellule(cell, carte)
    gisements = _gisements_de(cell, carte)
    if not gisements:
        # Sans gisement, aucune mine ne prend de terre.
        return cultivee
    return cultivee * (1.0 - _constantes.part_miniere_de(
        gisements,
        _constantes.facteurs_richesse_extraction(),
    ))


def _production_base_kg(cell: Cell, yield_factor: float) -> float:
    """Noyau commun de l'unique formule de production alimentaire."""
    return (
        cell.area_km2
        * _constantes.FOOD_PRODUCTION_KG_PER_KM2_PER_TICK
        * yield_factor
    )


def production_du_tick_kg(
    cell: Cell,
    yield_factor: float,
    carte: dict,
    jour: int | None = None,
    facteurs_carte: tuple[float, float, float] | None = None,
) -> float:
    """
    Production alimentaire d'une cellule pendant un tick, avec relief, eau,
    saison et part minière lus depuis la carte passée en argument.

    `jour` facultatif : sans jour, relief et part minière seulement (appels
    historiques à trois arguments). Avec un jour explicite, le facteur saisonnier
    s'ajoute — premier jour de l'année via `jour_de_tick(None)`. `facteurs_carte` :
    relief, part agricole et eau déjà lus pour ce tick (`_facteurs_de_la_carte`).
    """
    base = _production_base_kg(cell, yield_factor)
    relief, agricole, eau = facteurs_carte or _facteurs_de_la_carte(cell, carte)
    produit = base * relief * agricole * eau
    if jour is None:
        return produit
    return produit * _facteur_saison_pour_cellule(cell, carte, jour)


def _facteurs_de_la_carte(cell: Cell, carte: dict) -> tuple[float, float, float]:
    """Relief, part agricole et eau de la cellule, lus et validés dans cet ordre."""
    relief = _facteur_relief_pour_cellule(cell, carte)
    agricole = _facteur_agricole(cell, carte)
    eau = _facteur_eau_pour_cellule(cell, carte)
    return relief, agricole, eau


def _production_du_tick_kg_saison_moyenne(
    cell: Cell, yield_factor: float, carte: dict
) -> float:
    """Même formule que le tick, avec le facteur saisonnier moyen sur l'année."""
    ete_h, hiver_h = _lire_solstices(cell, carte)
    saison_moyenne = _constantes.facteur_saison_moyen_annuel(ete_h, hiver_h)
    return production_du_tick_kg(cell, yield_factor, carte) * saison_moyenne


def production_kg(cell: Cell, yield_factor: float) -> float:
    """
    Ce qu'une cellule produit en un tick pour un rendement donné.

    UNE seule formule de production dans le moteur, deux lecteurs : le tick,
    qui lui passe un rendement tiré au sort, et `production_moyenne_kg_par_tick`,
    qui lui passe le rendement moyen. Le plafond physique de survie s'en déduit,
    donc il ne peut pas diverger de ce que le moteur produit vraiment.

    Sur un monde chargé (carte non vide), le relief de world.carte modère la
    production pendant le tick via `_carte_du_tick`. Sans carte, le chemin
    unitaire historique reste inchangé.
    """
    if _carte_du_tick:
        return production_du_tick_kg(cell, yield_factor, _carte_du_tick)
    return _production_base_kg(cell, yield_factor)


def population_soutenable_de(cell: Cell, carte: dict) -> float:
    """
    Combien d'habitants cette cellule nourrit durablement, au rendement moyen.

    DÉRIVÉE de l'unique formule de production du moteur, facteur saisonnier
    moyen compris : c'est exactement ce que le tick produira sur l'année. Le
    plafond ne peut donc pas diverger de ce que le monde produit, et il suivra
    tout seul le jour où le relief, l'eau, la saison ou la part minière
    changeront.

    Lue à l'amorçage (`sim.world`) ; le commerce lit la valeur relevée alors
    (`World.populations_soutenables`), jamais cette formule au tick. Une cellule qui ne produit rien nourrit zéro habitant —
    et c'est un zéro mesuré, pas une sentinelle.
    """
    rendement_moyen = _constantes.rendement_moyen_courant()
    produite_kg = _production_du_tick_kg_saison_moyenne(cell, rendement_moyen, carte)
    return produite_kg / _constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK


def production_moyenne_kg_par_tick(world) -> float:
    """
    Nourriture que le monde produit en un tick au rendement moyen.

    Sert de référence DÉRIVÉE au plafond physique de survie : une population
    ne peut pas manger durablement plus que ce que son monde produit
    (`sim/tests/test_survie.py`). Elle n'est jamais lue par le tick.
    """
    rendement_moyen = _constantes.rendement_moyen_courant()
    if not world.carte:
        return sum(
            production_kg(cell, rendement_moyen) for cell in world.cells.values()
        )
    return sum(
        _production_du_tick_kg_saison_moyenne(cell, rendement_moyen, world.carte)
        for cell in world.cells.values()
    )



def _extraction_du_tick_kg(cell: Cell, carte: dict) -> dict[str, float]:
    """
    Kilogrammes extraits ce tick, regroupés par ressource.

    Le débit porte sur la part minière de la population, pas sur la
    population entière. Ignore les enregistrements sans clé ressource ou
    richesse (sonde snapshot). Refuse une richesse présente mais hors des
    trois classes dérivées.
    """
    raw = carte.get(cell.cell_id)
    if raw is None:
        return {}
    gisements = raw.get("gisements")
    if not gisements:
        return {}

    facteurs = _constantes.facteurs_richesse_extraction()
    debit_unitaire = _constantes.extraction_kg_par_habitant_par_tick()
    part = _constantes.part_miniere_de(gisements, facteurs)

    valides = []
    for gisement in gisements:
        if not isinstance(gisement, dict):
            continue
        ressource = gisement.get("ressource")
        richesse = gisement.get("richesse")
        if ressource is None or richesse is None:
            continue
        if richesse not in facteurs:
            gisement_id = gisement.get("id", gisement.get("nom", "?"))
            raise RichesseGisementInvalideError(
                f"cell_id={cell.cell_id} gisement={gisement_id!r} richesse={richesse!r}"
            )
        valides.append(gisement)

    if not valides:
        return {}

    poids = []
    poids_total = 0.0
    for gisement in valides:
        p_g = _constantes.part_miniere_de([gisement], facteurs)
        poids.append((gisement.get("ressource"), p_g))
        poids_total += p_g

    par_ressource: dict[str, float] = {}
    if part == 0.0 or poids_total == 0.0:
        return {}
    mineurs = cell.population * part
    for ressource, p_g in poids:
        extraction = mineurs * debit_unitaire * (p_g / poids_total)
        par_ressource[ressource] = par_ressource.get(ressource, 0.0) + extraction

    return par_ressource


def _matieres_premieres_du_panier(cell: Cell) -> list[str]:
    """Noms des matières premières à façonner, ordre stable ; le minerai d'argent et d'or attend la frappe."""
    return sorted(autres_marchandises(cell, _constantes.MARCHANDISE_NOURRITURE, _constantes.MARCHANDISE_OBJET,
                                      *_constantes.MARCHANDISES_MONNAYEES))


def _apply_fabrication(cell: Cell) -> None:
    """
    Maillon 0 — Façonnage des matières premières en objet, sur le panier
    d'ouverture de tick (avant extraction du jour).
    """
    if ne_porte_que(cell, _constantes.MARCHANDISE_NOURRITURE):
        # Rien que de la nourriture : ni matière à façonner, ni objet à accorder.
        return
    objet = _constantes.MARCHANDISE_OBJET
    matieres = _matieres_premieres_du_panier(cell)
    if not matieres:
        # Sans matière première, ni façonnage ni budget artisanal n'ont rien à prendre.
        _lieux.accorder_fabrication(cell)
        return
    for marchandise in matieres:
        stock = lire_stock_marchandise(cell, marchandise)
        if stock <= 0:
            continue
        consomme, produit = _constantes.fabrication_kg(stock)
        ecrire_stock_marchandise(cell, marchandise, stock - consomme)
        objet_actuel = lire_stock_marchandise(cell, objet)
        base_objet = objet_actuel if objet_actuel >= 0 else 0.0
        ecrire_stock_marchandise(cell, objet, base_objet + produit)

    metiers = lire_habitants_par_metier(cell)
    budget = _constantes.budget_artisanal_kg(metiers.get(_constantes.METIER_ARTISANS, 0) if metiers != -1 else 0)
    if budget <= 0:
        _lieux.accorder_fabrication(cell)
        return
    for marchandise in matieres:
        stock = lire_stock_marchandise(cell, marchandise)
        if budget <= 0 or stock <= 0:
            continue
        consomme, produit = _constantes.faconnage_artisanal_kg(stock, budget)
        ecrire_stock_marchandise(cell, marchandise, stock - consomme)
        ecrire_stock_marchandise(cell, objet, max(0.0, lire_stock_marchandise(cell, objet)) + produit)
        budget -= consomme
    _lieux.accorder_fabrication(cell)

def _apply_extraction(cell: Cell, carte: dict) -> None:
    """Maillon 0 — Extraction minière depuis la carte vers le panier de la cellule."""
    for ressource, quantite in _extraction_du_tick_kg(cell, carte).items():
        actuel = lire_stock_marchandise(cell, ressource)
        base = actuel if actuel >= 0 else 0.0
        ecrire_stock_marchandise(cell, ressource, base + quantite)
        _lieux.accorder_marchandise(cell, ressource)


def _paysans_restes_au_lieu(cell, lieu, metiers, compter_ouvriers=True, ouvriers=None):
    """Retire du lieu ses ouvriers du jour ; le reliquat sans origine reste au bourg.

    `ouvriers` : les ouvriers du jour de chaque lieu de la cellule, déjà lus dans l'ordre de `cell.lieux`.
    """
    compte = lire_ouvriers_du_jour(lieu) if compter_ouvriers else 0
    if lieu.rang != 0:
        return max(0, lieu.population - compte)
    if not compter_ouvriers:
        localises = 0
    elif ouvriers is None:
        localises = sum(lire_ouvriers_du_jour(autre) for autre in cell.lieux)
    else:
        localises = sum(ouvriers)
    reliquat = metiers.get(_constantes.METIER_OUVRIERS, 0) - localises
    if reliquat < 0:
        reliquat = 0
    autres = sum(nombre for nom, nombre in metiers.items()
                 if nom != _constantes.METIER_PAYSANS and nom != _constantes.METIER_OUVRIERS)
    return max(0, lieu.population - autres - compte - reliquat)


def _metiers_bras_rendus(cell, metiers):
    """Métier où les ouvriers des chantiers du jour sont redevenus paysans."""
    if metiers == -1:
        return metiers
    localises = sum(lire_ouvriers_des_lieux(cell.lieux))
    if not localises:
        return metiers
    temoin = dict(metiers)
    ouvriers = _constantes.METIER_OUVRIERS
    compte = temoin.get(ouvriers, 0)
    rendus = compte if compte < localises else localises
    reste = compte - rendus
    if reste:
        temoin[ouvriers] = reste
    elif ouvriers in temoin:
        del temoin[ouvriers]
    paysans = _constantes.METIER_PAYSANS
    temoin[paysans] = temoin.get(paysans, 0) + rendus
    return temoin


def _calculer_parts(cell, recolte, carte, saison, compter_ouvriers=True, facteurs_carte=None):
    """Parts de récolte par lieu, sans écriture. Les bras rendus ne retirent rien.

    `facteurs_carte` : relief, part agricole et eau déjà lus pour ce tick (`_facteurs_de_la_carte`).
    """
    km2_cultives = cell.area_km2
    if carte:
        relief, agricole, eau = facteurs_carte or _facteurs_de_la_carte(cell, carte)
        km2_cultives *= relief
        km2_cultives *= eau
        km2_cultives *= agricole
    km2_cultives *= saison
    metiers = lire_habitants_par_metier(cell)
    if not compter_ouvriers:
        metiers = _metiers_bras_rendus(cell, metiers)
    parts = None
    if cell.lieux and metiers != -1 and km2_cultives > 0:
        surfaces = _lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
        cultives_par_km2 = km2_cultives / cell.area_km2
        besoin_par_km2 = foyers.besoin_bras(cultives_par_km2)
        # Les ouvriers du jour de chaque lieu, lus une fois pour les lieux et pour le bourg.
        ouvriers = (lire_ouvriers_des_lieux(cell.lieux) if compter_ouvriers
                    else [0] * len(cell.lieux))
        # Hors du bourg, `_decouper` rend une seule surface : le besoin de bras y est le même.
        besoin_aux_champs = surfaces[-1] * besoin_par_km2
        for lieu, compte in zip(cell.lieux, ouvriers):
            if lieu.rang:
                # Hors du bourg, `_paysans_restes_au_lieu` sans son appel : le lieu moins ses ouvriers.
                paysans = lieu.population - compte
                if paysans >= besoin_aux_champs:
                    continue
                if paysans < 0:
                    paysans = 0
            else:
                paysans = _paysans_restes_au_lieu(cell, lieu, metiers, compter_ouvriers, ouvriers)
            if paysans < surfaces[lieu.rang] * besoin_par_km2:
                locaux = dict(metiers) if lieu.rang == 0 else {}
                locaux[_constantes.METIER_PAYSANS] = paysans
                local = foyers.facteur_bras(locaux, surfaces[lieu.rang] * cultives_par_km2)
                if local < 1:
                    if parts is None:
                        parts = [recolte * surface / cell.area_km2 for surface in surfaces]
                    parts[lieu.rang] *= local
    if not cell.lieux:
        recolte *= foyers.facteur_bras(metiers, km2_cultives)
    return recolte, parts


def _kg_de_recolte(cell, recolte, parts):
    """Kilogrammes par rang, tels que le prélèvement les lit, sans les écrire."""
    if not cell.lieux:
        return []
    if parts is not None and len(cell.lieux) > 1:
        return list(parts)
    produite = recolte if parts is None else sum(parts)
    if len(cell.lieux) == 1:
        return [produite]
    surfaces = _lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
    kilogrammes = [0.0] * len(cell.lieux)
    for lieu in cell.lieux:
        kilogrammes[lieu.rang] = produite * surfaces[lieu.rang] / cell.area_km2
    return kilogrammes


def _ordre_de_chantier(cle):
    natures = ("rue", "parcelle", "batiment", "enceinte")
    nature = cle[1] if isinstance(cle[1], str) else natures[0]
    return (natures.index(nature), cle[-1])


def _repartir_la_perte(ecart, prises):
    """Prorata des bras ; le dernier chantier du lieu garde le reliquat flottant."""
    if ecart <= 0 or not prises:
        return {}
    cles = sorted(prises, key=_ordre_de_chantier)
    total = sum(prises[cle] for cle in cles)
    if not total:
        return {}
    parts = [ecart * prises[cle] / total for cle in cles]
    parts[-1] = ecart - math.fsum(parts[:-1])
    return {cle: part for cle, part in zip(cles, parts) if part > 0}


def _facteurs_de_recolte(monde, cell, touchees=None):
    """Le facteur de récolte de chaque lieu (registre des modificateurs), ou None s'ils valent tous 1.

    `touchees` : les cellules qu'un tel modificateur touche, si l'appelant les a déjà lues.
    """
    if touchees is not None and cell.cell_id not in touchees:
        return None
    par_lieu = getattr(monde, "facteurs_du_tick", None) if monde is not None else None
    par_lieu = par_lieu.get("recolte") if par_lieu else None
    if not par_lieu or not cell.lieux:
        return None
    facteurs = [par_lieu.get((cell.cell_id, lieu.rang), 1.0) for lieu in cell.lieux]
    return facteurs if any(f != 1.0 for f in facteurs) else None


def _parts_modifiees(cell, recolte, parts, facteurs):
    """Les parts de récolte par rang, chacune multipliée par le facteur de son lieu."""
    if parts is None:
        parts = [recolte * surface / cell.area_km2
                 for surface in _lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)]
    return [part * f for part, f in zip(parts, facteurs)]


def _noter_recolte_perdue(monde, cell, recolte, carte, saison):
    """Mesure, au rendement déjà tiré, la récolte perdue par chaque chantier."""
    origines = getattr(monde, "origines_des_chantiers", None)
    pertes = getattr(monde, "recolte_perdue_par_chantier", None)
    if not origines or pertes is None:
        return
    du_lieu = {cle: bras for cle, bras in origines.items() if cle[0] == cell.cell_id}
    if not du_lieu:
        return
    actuel = _kg_de_recolte(cell, *_calculer_parts(cell, recolte, carte, saison, True))
    temoin = _kg_de_recolte(cell, *_calculer_parts(cell, recolte, carte, saison, False))
    facteurs = _facteurs_de_recolte(monde, cell)
    if facteurs is not None:
        actuel = [kg * f for kg, f in zip(actuel, facteurs)]
        temoin = [kg * f for kg, f in zip(temoin, facteurs)]
    for rang, (kg_actuel, kg_temoin) in enumerate(zip(actuel, temoin)):
        prises = {cle: bras[rang] for cle, bras in du_lieu.items() if bras.get(rang, 0)}
        for cle, part in _repartir_la_perte(kg_temoin - kg_actuel, prises).items():
            pertes[cle] = pertes.get(cle, 0.0) + part


def _verser_recolte(cell, recolte, carte, saison, recoltes, facteurs=None, facteurs_carte=None):
    """Besoin commun, manque local ; le partage historique survit à bras suffisants.

    `facteurs` : le facteur de récolte de chaque lieu (registre des modificateurs) ;
    le grain en plus se récolte au lieu, puis voyage, se stocke et se mange.
    `facteurs_carte` : relief, part agricole et eau déjà lus pour ce tick.
    """
    recolte, parts = _calculer_parts(cell, recolte, carte, saison, facteurs_carte=facteurs_carte)
    if facteurs is not None:
        parts = _parts_modifiees(cell, recolte, parts, facteurs)
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    avant = max(0.0, lire_stock_marchandise(cell, nourriture))
    stocks = [max(0.0, lire_stock_marchandise(l, nourriture)) for l in cell.lieux] if parts is not None else None
    produite = recolte if parts is None else sum(parts)
    ecrire_stock_marchandise(cell, nourriture, avant + produite)
    if cell.lieux:
        if parts is not None and len(cell.lieux) > 1:
            # Verser chaque part directement : la déduire des grands totaux
            # voisins ferait perdre de la précision au petit stock du bourg.
            for lieu, stock in zip(cell.lieux, stocks):
                ecrire_stock_marchandise(lieu, nourriture, stock + parts[lieu.rang])
            if recoltes is not None:
                recoltes[cell.cell_id] = parts
        elif recoltes is None:
            _produire_sur_les_lieux(cell, produite)
        else:
            _produire_sur_les_lieux(cell, produite, recoltes)


def _produire_sur_les_lieux(cell: Cell, recolte: float, recoltes=None) -> None:
    """Partage à bras suffisants ; le manque local est appliqué par l’appelant."""
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    if len(cell.lieux) == 1:
        if recoltes is not None:
            recoltes[cell.cell_id] = [recolte]
        ecrire_stock_marchandise(cell.lieux[0], nourriture,
                                lire_stock_marchandise(cell, nourriture))
        return
    surfaces = _lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
    par_rang = _lieux.parts_par_surface(recolte, surfaces, cell.area_km2)
    verser_aux_paniers(cell.lieux, nourriture, [par_rang[lieu.rang] for lieu in cell.lieux])
    if recoltes is not None:
        recoltes[cell.cell_id] = par_rang


def _apply_production(
    cell: Cell,
    rng: random.Random,
    carte: dict | None = None,
    jour: int | None = None,
    recoltes=None,
    monde=None,
    touchees=None,
) -> None:
    """
    Maillon 1 — Production.
    Calcule la nourriture produite avec un facteur de rendement aléatoire
    tiré du rng (fluctuations climatiques/agronomiques) et l'ajoute au stock.
    Traite la sentinelle -1 comme un stock initial nul.
    """
    yield_factor = rng.uniform(_constantes.RNG_YIELD_LOW, _constantes.RNG_YIELD_HIGH)
    saison = _facteur_saison_pour_cellule(cell, carte, jour) if carte and jour is not None else 1.0
    facteurs_carte = None
    if carte:
        # Les facteurs de la carte se lisent une fois : la récolte et ses parts les partagent.
        facteurs_carte = _facteurs_de_la_carte(cell, carte)
        food_produced = production_du_tick_kg(cell, yield_factor, carte, facteurs_carte=facteurs_carte) * saison
    else:
        food_produced = production_kg(cell, yield_factor)
    _verser_recolte(cell, food_produced, carte, saison, recoltes, _facteurs_de_recolte(monde, cell, touchees),
                    facteurs_carte)
    if getattr(monde, "origines_des_chantiers", None):
        _noter_recolte_perdue(monde, cell, food_produced, carte, saison)


def _apply_production_saison_moyenne(
    cell: Cell, rng: random.Random, carte: dict, recoltes=None, monde=None,
) -> None:
    """
    Production avec le facteur saisonnier moyen annuel.

    Chemin des appelants historiques qui n'indiquent pas de numéro de tick
    (sonde des couches, test_survie) : la moyenne annuelle vaut 1 au niveau 2
    et reproduit l'ancien régime de production.
    """
    yield_factor = rng.uniform(_constantes.RNG_YIELD_LOW, _constantes.RNG_YIELD_HIGH)
    saison = _constantes.facteur_saison_moyen_annuel(*_lire_solstices(cell, carte))
    food_produced = production_du_tick_kg(cell, yield_factor, carte) * saison
    _verser_recolte(cell, food_produced, carte, saison, recoltes, _facteurs_de_recolte(monde, cell))
    _noter_recolte_perdue(monde, cell, food_produced, carte, saison)


def _cle_arête(a_id: int, b_id: int, *, raccourci=True) -> tuple[int, int]:
    """Clé non orientée d'une arête d'adjacence."""
    if raccourci:
        return (a_id, b_id) if a_id <= b_id else (b_id, a_id)
    return (min(a_id, b_id), max(a_id, b_id))


def _facteur_transport_pour_cellule(cell_id: int, carte: dict, facteurs: dict | None = None) -> float:
    """Lit world.carte[cell_id]["relief"] et refuse toute classe inconnue.

    `facteurs` : la table des classes, si l'appelant l'a déjà lue pour ses autres cellules.
    """
    raw = carte.get(cell_id)
    if raw is None:
        raise ReliefInvalideError(
            f"cell_id={cell_id} relief=absent de world.carte"
        )
    relief = raw.get("relief")
    if relief is None:
        raise ReliefInvalideError(
            f"cell_id={cell_id} relief=None"
        )
    if facteurs is None:
        facteurs = _constantes.facteurs_transport_par_relief()
    if relief not in facteurs:
        raise ReliefInvalideError(
            f"cell_id={cell_id} relief={relief!r}"
        )
    return facteurs[relief]


def _index_aretes(world) -> dict[tuple[int, int], dict]:
    """Index local au commerce du tick ; la première entrée fait foi."""
    index = {}
    for edge in world.adjacency:
        index.setdefault(_cle_arête(edge["a"], edge["b"]), edge)
    return index


def _topologie(world) -> dict:
    """
    Les arêtes terrestres de la carte, dans l'ordre de l'adjacence, et les voisines qu'elles donnent.

    Bâties une fois par liste d'adjacence et par ensemble de cellules (ni l'une
    ni l'autre ne changent entre deux ticks), et gardées sur le monde, hors
    sauvegarde ; une autre liste, une liste d'une autre longueur ou d'autres
    cellules les rebâtissent. Chaque arête terrestre y est le triplet
    (a, b, `_cle_arête`), doublons et boucles compris ; les voisines sont celles
    de `_voisines_terrestres`. Rien de ce qui dépend d'une longueur, d'une
    constante, d'un relief, d'une route ou d'un modificateur n'y est gardé. Les
    arêtes maritimes s'y ajoutent à leur première lecture valide
    (`_aretes_maritimes_gardees`).
    """
    adjacence = world.adjacency
    cellules = world.cells
    garde = getattr(world, "_topologie_de_la_carte", None)
    if (garde is not None and garde["adjacence"] is adjacence
            and garde["longueur"] == len(adjacence) and garde["cellules"] == cellules.keys()):
        return garde
    terrestres = []
    voisines = defaultdict(list)
    for edge in adjacence:
        a, b = edge["a"], edge["b"]
        if a in cellules and b in cellules:
            terrestres.append((a, b, _cle_arête(a, b)))
            voisines[a].append(b)
            if a != b:
                voisines[b].append(a)
    garde = {"adjacence": adjacence, "longueur": len(adjacence), "cellules": frozenset(cellules),
             "terrestres": terrestres, "voisines": dict(voisines), "maritimes": None}
    world._topologie_de_la_carte = garde
    return garde


def _arete_adjacence(world, a_id: int, b_id: int, index=None) -> dict | None:
    """Entrée d'adjacence appariée aux deux cell_id, sans recalcul."""
    if index is not None:
        return index.get(_cle_arête(a_id, b_id))
    for edge in world.adjacency:
        ea = edge["a"]
        eb = edge["b"]
        if (ea == a_id and eb == b_id) or (ea == b_id and eb == a_id):
            return edge
    return None


def _capacite_base_arete_kg(world, a_id: int, b_id: int, index=None, cle=None) -> float:
    """
    Capacité dérivée de shared_length_m sur l'arête, ou repli plat.

    Longueur absente : repli TRADE_CAPACITY_KG_PER_EDGE_PER_TICK.
    Longueur non numérique : erreur nommant les deux cell_id.
    Longueur nulle : zéro réel (frontière ponctuelle).
    """
    edge = _arete_adjacence(world, a_id, b_id, index) if cle is None else index.get(cle)
    if edge is None or "shared_length_m" not in edge:
        return _constantes.TRADE_CAPACITY_KG_PER_EDGE_PER_TICK
    raw = edge["shared_length_m"]
    if type(raw) is not float and (isinstance(raw, bool) or not isinstance(raw, (int, float))):
        raise LongueurFrontiereInvalideError(
            f"cell_id={a_id} cell_id={b_id} shared_length_m={raw!r}"
        )
    longueur_m = float(raw)
    if math.isnan(longueur_m):
        raise LongueurFrontiereInvalideError(
            f"cell_id={a_id} cell_id={b_id} shared_length_m={raw!r}"
        )
    if longueur_m == 0.0:
        return 0.0
    return (
        _constantes.DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK
        * (longueur_m / _constantes.metres_par_km())
    )


def _capacite_transport_arete_kg(world, a_id: int, b_id: int, index=None) -> float:
    """
    Capacité de transport d'une arête terrestre entre deux cellules du monde.

    Base dérivée de shared_length_m et routes achevées, puis goulot de relief.
    """
    base = _capacite_base_arete_kg(world, a_id, b_id, index)
    apport = _plan.apport_routes_arete_kg(world, a_id, b_id)
    if apport:
        base += apport
    if base == 0.0:
        return 0.0
    carte = getattr(world, "carte", None)
    if not carte:
        return _capacite_modifiee(world, a_id, b_id, base)
    try:
        fa = _facteur_transport_pour_cellule(a_id, carte)
        fb = _facteur_transport_pour_cellule(b_id, carte)
    except ReliefInvalideError as e:
        raise ReliefInvalideError(
            f"arête ({a_id},{b_id}) : {e}"
        ) from e
    facteur = min(fa, fb)
    return _capacite_modifiee(world, a_id, b_id, base * facteur)


def _capacite_modifiee(world, a_id, b_id, capacite):
    """Le commerce de chaque cellule (registre des modificateurs), lu à son bourg."""
    par_bourg = getattr(world, "facteurs_du_tick", None)
    par_bourg = par_bourg.get("commerce") if par_bourg else None
    if not par_bourg:
        return capacite
    return capacite * par_bourg.get((a_id, 0), 1.0) * par_bourg.get((b_id, 0), 1.0)


def _initialiser_capacite_aretes(world) -> dict[tuple[int, int], float]:
    """Capacité restante par arête au début du maillon commerce."""
    return _capacites_aretes(world, _index_aretes(world))


def _capacites_aretes(world, index=None) -> dict[tuple[int, int], float]:
    """Partage les facteurs de relief du tick ; sans index, chemin historique."""
    capacite: dict[tuple[int, int], float] = {}
    facteurs = {}
    table = _constantes.facteurs_transport_par_relief()
    carte = getattr(world, "carte", None)
    plans = getattr(world, "plans", {})
    avec_rues = {cid for cid, plan in plans.items() if plan.rues}
    marches = _modificateurs.cellules_touchees((getattr(world, "facteurs_du_tick", None) or {}).get("commerce"))
    for a_id, b_id, cle in _topologie(world)["terrestres"]:
        if index is None:
            capacite[cle] = _capacite_transport_arete_kg(world, a_id, b_id)
            continue
        if cle in capacite:
            continue
        base = _capacite_base_arete_kg(world, a_id, b_id, index, cle)
        if a_id in avec_rues or b_id in avec_rues:
            apport = _plan.apport_routes_arete_kg(world, a_id, b_id)
            if apport:
                base += apport
        if base == 0.0:
            base = 0.0
        elif carte:
            try:
                for cid in (a_id, b_id):
                    if cid not in facteurs:
                        facteurs[cid] = _facteur_transport_pour_cellule(cid, carte, table)
            except ReliefInvalideError as e:
                raise ReliefInvalideError(f"arête ({a_id},{b_id}) : {e}") from e
            base *= min(facteurs[a_id], facteurs[b_id])
        capacite[cle] = _capacite_modifiee(world, a_id, b_id, base) if a_id in marches or b_id in marches else base
    return capacite


def _aretes_maritimes_du_monde(world) -> list[tuple[int, int, dict]]:
    """
    Arêtes dont exactement un bout est une cellule du monde.

    Retourne (cell_id, noeud_mer, arête) pour chaque arête maritime.
    """
    cell_ids = set(world.cells.keys())
    maritimes: list[tuple[int, int, dict]] = []
    kinds: set[str] = set()
    noeuds_mer: set[int] = set()
    for edge in world.adjacency:
        a_id = edge["a"]
        b_id = edge["b"]
        a_in = a_id in cell_ids
        b_in = b_id in cell_ids
        if a_in == b_in:
            continue
        if a_in:
            cell_id, noeud = a_id, b_id
        else:
            cell_id, noeud = b_id, a_id
        maritimes.append((cell_id, noeud, edge))
        noeuds_mer.add(noeud)
        if "kind" in edge:
            kinds.add(edge["kind"])
    if len(noeuds_mer) > 1:
        ids_tries = sorted(noeuds_mer)
        raise NoeudsMerMultiplesError(
            f"noeuds_mer={ids_tries}"
        )
    if len(kinds) > 1:
        valeurs = sorted(kinds)
        raise KindsMaritimesMultiplesError(
            f"kinds_maritimes={valeurs!r}"
        )
    return maritimes


def _aretes_maritimes_gardees(world) -> list[tuple[int, int, dict]]:
    """
    `_aretes_maritimes_du_monde`, gardées avec la topologie de la carte.

    Un bassin refusé lève son erreur à chaque lecture, avant toute écriture sur
    le monde : rien n'est gardé sur un refus.
    """
    garde = getattr(world, "_topologie_de_la_carte", None)
    if (garde is not None and garde["maritimes"] is not None and garde["adjacence"] is world.adjacency
            and garde["longueur"] == len(world.adjacency) and garde["cellules"] == world.cells.keys()):
        return garde["maritimes"]
    maritimes = _aretes_maritimes_du_monde(world)
    _topologie(world)["maritimes"] = maritimes
    return maritimes


def _lire_longueur_facade_maritime_m(
    edge: dict, cell_id: int, noeud_mer: int,
) -> float:
    """Lit shared_length_m sur une arête maritime ; refuse l'absence."""
    if "shared_length_m" not in edge:
        raise LongueurFacadeMaritimeInvalideError(
            f"cell_id={cell_id} noeud_mer={noeud_mer} shared_length_m=absent"
        )
    raw = edge["shared_length_m"]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise LongueurFacadeMaritimeInvalideError(
            f"cell_id={cell_id} noeud_mer={noeud_mer} shared_length_m={raw!r}"
        )
    longueur_m = float(raw)
    if math.isnan(longueur_m):
        raise LongueurFacadeMaritimeInvalideError(
            f"cell_id={cell_id} noeud_mer={noeud_mer} shared_length_m={raw!r}"
        )
    return longueur_m


def _capacite_quai_cellule_kg(
    world,
    cell_id: int,
    aretes_cellule: list[tuple[int, int, dict]],
) -> float:
    """Capacité de quai dérivée des façades maritimes d'une cellule."""
    if not aretes_cellule:
        return 0.0
    carte = getattr(world, "carte", None)
    facteur = 1.0
    if carte:
        facteur = _facteur_transport_pour_cellule(cell_id, carte)
    total = 0.0
    debit = _constantes.debit_maritime_kg_par_km()
    km = _constantes.metres_par_km()
    for _, noeud, edge in aretes_cellule:
        longueur_m = _lire_longueur_facade_maritime_m(edge, cell_id, noeud)
        total += debit * (longueur_m / km) * facteur
    return total


def _initialiser_contexte_maritime(world, aretes=None) -> dict:
    """
    Contexte partagé entre toutes les marchandises d'un tick maritime.

    capacite_quai_restante est décrémentée au fil des marchandises ;
    bassin_au_debut est une copie immuable du panier mer au début du tick.
    """
    from sim.world import lire_stock_mer

    if aretes is None:
        aretes = _aretes_maritimes_du_monde(world)
    par_cellule: dict[int, list[tuple[int, int, dict]]] = defaultdict(list)
    for cell_id, noeud, edge in aretes:
        par_cellule[cell_id].append((cell_id, noeud, edge))
    capacite_quai: dict[int, float] = {}
    for cell_id, aretes_cellule in par_cellule.items():
        capacite_quai[cell_id] = _capacite_quai_cellule_kg(
            world, cell_id, aretes_cellule,
        )
    stocks_mer = world.stocks_mer
    bassin_au_debut = dict(stocks_mer)
    return {
        "aretes_par_cellule": par_cellule,
        "capacite_quai_restante": capacite_quai,
        "bassin_au_debut": bassin_au_debut,
        "cellules_cotieres": set(par_cellule.keys()),
    }


def _stock_bassin_au_debut(ctx_maritime: dict, marchandise: str) -> float:
    """Quantité de marchandise dans le bassin au début du tick."""
    raw = ctx_maritime["bassin_au_debut"].get(marchandise)
    if raw is None:
        return 0.0
    return max(0.0, float(raw))


def _planifier_debarquement(
    needs: dict[int, float],
    capacite_quai: dict[int, float],
    bassin_dispo: float,
    cellules_cotieres: set[int],
) -> dict[int, float]:
    """Débarquement depuis le bassin, proportionnel au besoin si insuffisant."""
    if bassin_dispo <= 0.0:
        return {}
    requests: list[tuple[int, float, float]] = []
    for cid in sorted(cellules_cotieres):
        besoin = needs.get(cid, 0.0)
        if besoin <= 0.0:
            continue
        cap = capacite_quai.get(cid, 0.0)
        demande = min(besoin, cap)
        if demande > 0.0:
            requests.append((cid, besoin, demande))
    if not requests:
        return {}
    total_demande = sum(d for _, _, d in requests)
    total_besoin = sum(b for _, b, _ in requests)
    debark: dict[int, float] = {}
    if total_demande <= bassin_dispo:
        for cid, _, demande in requests:
            debark[cid] = demande
    else:
        for cid, besoin, demande in requests:
            part = bassin_dispo * (besoin / total_besoin)
            debark[cid] = min(part, demande, besoin)
    return debark


def _cellules_declarant_gisements(carte: dict) -> set[int]:
    """Cellules dont la carte porte au moins un gisement (couche 1, extraction locale)."""
    return {
        int(cell_id)
        for cell_id, raw in carte.items()
        if isinstance(raw, dict) and (raw.get("gisements") or [])
    }


def _planifier_expedition(
    surplus_apres_terre: dict[int, float],
    capacite_quai: dict[int, float],
    cellules_cotieres: set[int],
    exclure_cellules: set[int] | None = None,
) -> dict[int, float]:
    """Expédition vers le bassin depuis les cellules côtières en surplus."""
    expedition: dict[int, float] = {}
    exclus = exclure_cellules or set()
    for cid in sorted(cellules_cotieres):
        if cid in exclus:
            continue
        surplus = surplus_apres_terre.get(cid, 0.0)
        if surplus <= 0.0:
            continue
        cap = capacite_quai.get(cid, 0.0)
        qty = min(surplus, cap)
        if qty > 0.0:
            expedition[cid] = qty
    return expedition


def _appliquer_flux_maritimes(
    world,
    marchandise: str,
    debark: dict[int, float],
    expedition: dict[int, float],
    capacite_quai: dict[int, float],
    total_transported: list,
    chemins: dict,
) -> None:
    """Applique débarquement et expédition ; met à jour le bassin et les quais."""
    from sim.world import ecrire_stock_mer, lire_stock_mer

    for cid, qty in debark.items():
        if qty <= 0.0:
            continue
        cell = world.cells[cid]
        stock = lire_stock_marchandise(cell, marchandise)
        eff = stock if stock >= 0 else 0.0
        ecrire_stock_marchandise(cell, marchandise, eff + qty)
        _entrer_au_bourg(cell, marchandise, qty)
        bassin = lire_stock_mer(world, marchandise)
        bassin_eff = bassin if bassin >= 0 else 0.0
        ecrire_stock_mer(world, marchandise, bassin_eff - qty)
        total_transported[0] += qty
        capacite_quai[cid] = max(0.0, capacite_quai.get(cid, 0.0) - qty)
    for cid, qty in expedition.items():
        if qty <= 0.0:
            continue
        cell = world.cells[cid]
        stock = lire_stock_marchandise(cell, marchandise)
        eff = stock if stock >= 0 else 0.0
        ecrire_stock_marchandise(cell, marchandise, eff - qty)
        _sortir_par_bourg(cell, marchandise, qty, chemins,
                          _constantes.consommation_kg_par_habitant_par_tick(marchandise))
        bassin = lire_stock_mer(world, marchandise)
        bassin_eff = bassin if bassin >= 0 else 0.0
        ecrire_stock_mer(world, marchandise, bassin_eff + qty)
        total_transported[0] += qty
        capacite_quai[cid] = max(0.0, capacite_quai.get(cid, 0.0) - qty)


def _entrer_au_bourg(cell: Cell, marchandise: str, quantite: float) -> None:
    """L'arrivée reste dans le panier du rang zéro."""
    if cell.lieux:
        bourg = next(lieu for lieu in cell.lieux if lieu.rang == 0)
        for lieu in cell.lieux:
            if lire_stock_marchandise(lieu, marchandise) < 0:
                ecrire_stock_marchandise(lieu, marchandise, 0.0)
        ecrire_stock_marchandise(bourg, marchandise,
                                max(0.0, lire_stock_marchandise(bourg, marchandise)) + quantite)
        _lieux.corriger_residu_au_bourg(cell, marchandise)


def _sortir_par_bourg(cell: Cell, marchandise: str, quantite: float,
                      chemins: dict, ration: float) -> None:
    """Ne remonte des champs que l'envoi effectif, après écrêtage."""
    if not cell.lieux:
        return
    lieux = sorted(cell.lieux, key=_lieux.par_rang)
    bourg = lieux[0]
    # `x if x > 0.0 else 0.0` rend `max(0.0, x)`, et la cascade de comparaisons `min(a, b, c)`,
    # ex æquo et NaN compris, sans un appel par lieu.
    # Les paniers se lisent une fois ; `stocks` suit chaque écriture jusqu'au solde du bourg.
    stocks = contenus_des_paniers(lieux, marchandise)
    local = stocks[0]
    if not local > 0.0:
        local = 0.0
    garde = local - bourg.population * ration
    manque = quantite - (garde if garde > 0.0 else 0.0)
    if not manque > 0.0:
        manque = 0.0
    chemins_de_la_cellule = chemins.get(cell.cell_id)
    if manque > 0 and chemins_de_la_cellule is not None:
        for position, lieu in enumerate(lieux):
            if manque <= 0:
                break
            if lieu is bourg:
                continue
            stock = stocks[position]
            if not stock > 0.0:
                stock = 0.0
            apport = manque
            disponible = stock - lieu.population * ration
            if not disponible > 0.0:
                disponible = 0.0
            if disponible < apport:
                apport = disponible
            rang = lieu.rang
            chemin = chemins_de_la_cellule[rang]
            if chemin < apport:
                apport = chemin
            stocks[position] = reste = stock - apport
            ecrire_stock_marchandise(lieu, marchandise, reste)
            chemins_de_la_cellule[rang] = chemin - apport
            manque -= apport
    # Le bourg tient le solde, comme `corriger_residu_au_bourg` : ce qui reste à la cellule, moins ses champs.
    ecrire_stock_marchandise(bourg, marchandise, lire_stock_marchandise(cell, marchandise) - sum(stocks[1:]))


def _marchandises_du_monde(world) -> list[str]:
    """Marchandises jouées : clés de panier présentes, plus la ration alimentaire."""
    noms: set[str] = set()
    for cell in world.cells.values():
        noms.update(copier_panier(cell))
    noms.add(_constantes.MARCHANDISE_NOURRITURE)
    return sorted(noms)


def _capacites_interieures(capacite, rangs, facteurs_cell) -> dict:
    """Capacité du chemin de chaque rang ; un facteur 1 laisse la valeur telle quelle."""
    capacites = {}
    for rang in rangs:
        if facteurs_cell:
            facteur = facteurs_cell.get(rang, 1)
            capacites[rang] = capacite if facteur == 1 else capacite * facteur
        else:
            capacites[rang] = capacite
    return capacites


def _remplir_chemins_interieurs(world, chemins, facteurs) -> None:
    """Pose, avant le commerce, la capacité déjà relevée des cellules routées."""
    carte = getattr(world, "carte", None)
    for cid, table in facteurs.items():
        cell = world.cells.get(cid)
        if cell is None or len(cell.lieux) <= 1:
            continue
        lieux = sorted(cell.lieux, key=_lieux.par_rang)
        facteur = _facteur_transport_pour_cellule(cid, carte) if carte else 1.0
        capacite = _constantes.capacite_chemins_interieurs_kg(1, facteur)
        chemins[cid] = _capacites_interieures(capacite, [lieu.rang for lieu in lieux[1:]], table)


def _aretes_par_cellule(world) -> dict[int, list[tuple[int, int]]]:
    """
    Index des arêtes d'adjacence par cellule, pour le rayon des villes affamées.

    Bâti une fois par liste d'adjacence (la carte ne change pas entre deux
    ticks) et gardé sur le monde, hors sauvegarde ; une autre liste, ou une
    liste d'une autre longueur, le rebâtit. Les clés sont celles de la capacité
    du tick (`_cle_arête`).
    """
    adjacence = world.adjacency
    garde = getattr(world, "_index_aretes_par_cellule", None)
    if garde is not None and garde["adjacence"] is adjacence and garde["longueur"] == len(adjacence):
        return garde["index"]
    index: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for edge in adjacence:
        cle = _cle_arête(edge["a"], edge["b"])
        index[edge["a"]].append(cle)
        index[edge["b"]].append(cle)
    index = dict(index)
    world._index_aretes_par_cellule = {"adjacence": adjacence, "longueur": len(adjacence), "index": index}
    return index


def _villes_affamees(world) -> list[int] | None:
    """
    Les cellules affamées, dans l'ordre du monde : population au-dessus de
    `World.populations_soutenables`. Sans relevé des champs, None (aucune).

    Une cellule absente d'un relevé qui existe lève l'erreur qui nomme son
    `cell_id`.
    """
    soutenables = getattr(world, "populations_soutenables", None)
    if soutenables is None:
        return None
    affamees = []
    for cid, cell in world.cells.items():
        if cid not in soutenables:
            raise ValueError(
                f"cellule {cid} : population soutenable absente de "
                "World.populations_soutenables, la réserve d'une ville affamée "
                "ne se devine pas"
            )
        if cell.population > soutenables[cid]:
            affamees.append(cid)
    return affamees


def _chemins_des_villes_affamees(world) -> dict[int, dict[int, int]]:
    """
    Le charroi des champs vers le bourg d'une ville affamée (niveau 2).

    Pour chaque cellule affamée qui a plusieurs lieux, le facteur
    R = `rayon_ville_affamee_jours` du chemin de chaque rang ≥ 1 vers le
    bourg : le rayon qui élargit ses arêtes élargit aussi ses chemins
    intérieurs, à la consommation seulement. Sans relevé des champs, sans
    ville affamée ou avec R = 1, la table est vide et la consommation reste
    celle d'avant au bit près.
    """
    affamees = _villes_affamees(world)
    if not affamees:
        return {}
    rayon = _constantes.rayon_ville_affamee_jours()
    if rayon == 1:
        return {}
    chemins = {}
    for cid in affamees:
        nombre = len(world.cells[cid].lieux)
        if nombre > 1:
            chemins[cid] = dict.fromkeys(range(1, nombre), rayon)
    return chemins


def _facteurs_de_la_consommation(facteurs_routes, chemins_affames) -> dict[int, dict[int, float]]:
    """
    Facteur du chemin de chaque rang à la consommation : la route achevée
    (`FACTEUR_ROUTE_INTERIEURE`) multipliée par le rayon d'une ville affamée.

    Sans ville affamée, la table des routes revient telle quelle.
    """
    if not chemins_affames:
        return facteurs_routes
    facteurs = dict(facteurs_routes)
    for cid, rangs in chemins_affames.items():
        route = facteurs_routes.get(cid) or {}
        facteurs[cid] = {rang: route.get(rang, 1) * rayon for rang, rayon in rangs.items()}
    return facteurs


def _elargir_aretes_des_villes_affamees(world, capacite_restante) -> None:
    """
    Le charroi et la batellerie d'un rayon de R jours (niveau 2).

    La capacité du tick de toute arête dont un bout est une cellule affamée
    (`_villes_affamees`) est multipliée par `rayon_ville_affamee_jours`. Sans
    relevé des champs, rien ne change. La formule de la capacité d'une arête
    n'est pas touchée : seule la capacité du tick l'est. Seules les arêtes des
    cellules affamées sont parcourues, par `_aretes_par_cellule`, non toute
    l'adjacence.
    """
    affamees = _villes_affamees(world)
    if not affamees:
        return
    rayon = _constantes.rayon_ville_affamee_jours()
    if rayon == 1:
        return
    index = _aretes_par_cellule(world)
    elargies = set()
    for cid in affamees:
        for cle in index.get(cid, ()):
            if cle in capacite_restante and cle not in elargies:  # une arête touchée des deux bouts ne compte qu'une fois
                capacite_restante[cle] = capacite_restante[cle] * rayon
                elargies.add(cle)


def _fermer_les_places(world, capacite_restante, ctx_maritime) -> None:
    """Une place assiégée ou une province fermée ne reçoit ni n'envoie rien : ses arêtes terrestres et son quai tombent à zéro."""
    fermees = _guerre.places_assiegees(world) | _peste.provinces_fermees(world)
    if not fermees:
        return
    index = _aretes_par_cellule(world)
    for cid in sorted(fermees):
        for cle in index.get(cid, ()):
            if cle in capacite_restante:
                capacite_restante[cle] = 0.0
        if ctx_maritime is not None and cid in ctx_maritime["capacite_quai_restante"]:
            ctx_maritime["capacite_quai_restante"][cid] = 0.0


def _apply_commerce(
    world,
    total_transported: list,
    marchandise: str | None = None,
    capacite_restante: dict[tuple[int, int], float] | None = None,
    ctx_maritime: dict | None = None,
    chemins: dict | None = None,
    facteurs: dict | None = None,
    limiter_offres_maritimes: bool = True,
) -> None:
    """
    Maillon 2 — Commerce inter-cellules.

    Transporte la marchandise passée en paramètre. Sans paramètre de marchandise,
    joue toutes les marchandises dérivées du monde dans un ordre stable, avec un
    plafond d'arête partagé entre elles pour le tick.

    Calcul en deux passes sur snapshot pour garantir le transport atomique
    (un kg ne traverse au plus qu'une arête par tick) et l'invariance à
    l'ordre des arêtes.

    Définition du besoin et du surplus (détaillée dans sim/MODELE.md) :
    - besoin d'une cellule = max(0, consommation_tick - stock_snapshot)
      (manque prévisible du tick courant)
    - surplus d'une cellule = max(0, stock_snapshot - garde)
      (excédent disponible après sa propre alimentation du tick) ; la garde
      est la consommation du tick, sauf pour une cellule affamée (population
      du snapshot au-dessus de `World.populations_soutenables`) qui garde
      `reserve_ville_affamee_jours` jours de ration (niveau 2,
      `jeu/data/commerce.toml`). Avec 1 jour, ou sans relevé des champs, la
      garde est la consommation du tick : le commerce d'avant, au bit près.
    - appel des villes affamées (niveau 2, `jeu/data/commerce.toml`) : une cellule affamée
      appelle chaque jour ce que ses champs ne nourrissent pas :
          ration(c) = population_c × consommation_unitaire
          appel(c)  = P × (population_c − soutenable_c) × consommation_unitaire
                      si c est affamée, 0 sinon
          besoin(c) = max(0, ration(c) − stock_c, appel(c))
      avec P = `appel_ville_affamee_part` ([0, 1], 1,0 dans le dépôt). Et la
      capacité du tick de toute arête qui touche une cellule affamée est
      multipliée par R = `rayon_ville_affamee_jours` (entier ≥ 1, 6 dans le
      dépôt), à l'appel extérieur seulement : le charroi et la batellerie
      d'un rayon de R jours. P = 0 et R = 1 redonnent le commerce d'avant, au
      bit près ; sans relevé des champs, aucune cellule n'est affamée. Le
      surplus, la garde, l'écrêtage, les quais et les chemins du commerce ne
      bougent pas : le rayon n'élargit les chemins intérieurs d'une ville
      affamée qu'à la consommation (`_chemins_des_villes_affamees`).

    Allocation déterministe (plusieurs demandeurs sur la même source) :
    - Les demandes sont triées par cell_id croissant (ordre stable).
    - Si la somme des demandes dépasse le surplus de la source, chaque
      receveur reçoit une part proportionnelle à son besoin.
    - Le transfert par arête est borné par la capacité restante de l'arête.

    Conservation stricte : seul le stock de la marchandise courante est modifié.
    food_deficit_kg n'est jamais touché par ce maillon.
    `total_transported` est une liste à un élément (accumulateur mutable).
    """
    if chemins is None:
        chemins = {}
    if marchandise is None:
        if capacite_restante is None:
            capacite_restante = _initialiser_capacite_aretes(world)
            _elargir_aretes_des_villes_affamees(world, capacite_restante)
        ctx = None
        if getattr(world, "stocks_mer", None) is not None:
            aretes = _aretes_maritimes_gardees(world)
            if aretes:
                ctx = _initialiser_contexte_maritime(world, aretes)
        _fermer_les_places(world, capacite_restante, ctx)
        options = {} if limiter_offres_maritimes else {"limiter_offres_maritimes": False}
        for nom in _marchandises_du_monde(world):
            _apply_commerce(
                world, total_transported, nom, capacite_restante, ctx, chemins, facteurs,
                **options,
            )
        return

    consommation_unitaire = _constantes.consommation_kg_par_habitant_par_tick(marchandise)
    # Sans consommation, aucun besoin ni flux maritime : inutile de parcourir
    # toutes les arêtes pour les minerais et objets qui restent dans leur panier.
    if consommation_unitaire == 0.0:
        return
    # Le commerce maritime ne porte que les marchandises consommées : les autres
    # n'ont ni besoin côté mer ni rôle d'expédition dans la couche 1.
    maritime_actif = (
        ctx_maritime is not None and consommation_unitaire > 0.0
    )

    # Passe 1a : snapshot immuable des stocks et populations
    snapshot_stock = {
        cid: max(0.0, lire_stock_marchandise(cell, marchandise))
        for cid, cell in world.cells.items()
    }
    snapshot_pop = {cid: cell.population for cid, cell in world.cells.items()}

    def _tick_consumption(cid: int) -> float:
        return snapshot_pop[cid] * consommation_unitaire

    # Une cellule affamée garde `reserve_ville_affamee_jours` jours
    # de ration. Sans relevé des champs (monde construit à la main), la garde
    # reste la ration du tick : c'est une absence déclarée, pas une devinette.
    soutenables = getattr(world, "populations_soutenables", None)
    reserve_jours = (_constantes.reserve_ville_affamee_jours()
                     if soutenables is not None else None)
    # La part qu'une ville affamée appelle de son manque.
    part_appelee = (_constantes.appel_ville_affamee_part()
                    if soutenables is not None else None)

    def _manque_des_champs(cid: int) -> float:
        """Habitants que les champs de la cellule ne nourrissent pas (0 si elle se nourrit)."""
        if cid not in soutenables:
            raise ValueError(
                f"cellule {cid} : population soutenable absente de "
                "World.populations_soutenables, la réserve d'une ville affamée "
                "ne se devine pas"
            )
        return max(0.0, snapshot_pop[cid] - soutenables[cid])

    def _garde(cid: int) -> float:
        ration = _tick_consumption(cid)
        if soutenables is None:
            return ration
        if _manque_des_champs(cid) <= 0.0:
            return ration
        return max(ration, _constantes.ticks_de_reserve_ville_affamee(reserve_jours) * ration)

    offres = {}

    def _surplus(cid: int) -> float:
        if cid not in offres:
            surplus = max(0.0, snapshot_stock[cid] - _garde(cid))
            cell = world.cells[cid]
            if surplus > 0 and cell.lieux:
                lieux = sorted(cell.lieux, key=_lieux.par_rang)
                # `reste if reste > 0.0 else 0.0` rend `max(0.0, reste)` sans un appel par lieu.
                locaux = [reste if (reste := stock - lieu.population * consommation_unitaire) > 0.0 else 0.0
                          for lieu, stock in zip(lieux, contenus_des_paniers(lieux, marchandise))]
                if len(lieux) > 1 and locaux[0] < surplus:
                    if cid not in chemins:
                        carte = getattr(world, "carte", None)
                        facteur = _facteur_transport_pour_cellule(cid, carte) if carte else 1.0
                        capacite = _constantes.capacite_chemins_interieurs_kg(1, facteur)
                        if facteurs:
                            chemins[cid] = _capacites_interieures(
                                capacite, [lieu.rang for lieu in lieux[1:]], facteurs.get(cid))
                        else:
                            chemins[cid] = {lieu.rang: capacite for lieu in lieux[1:]}
                    chemins_de_la_cellule = chemins[cid]
                    # `chemin if chemin < stock else stock` rend `min(stock, chemin)`.
                    surplus = min(surplus, locaux[0] + sum([
                        chemin if (chemin := chemins_de_la_cellule[lieu.rang]) < stock else stock
                        for lieu, stock in zip(lieux[1:], locaux[1:])]))
                else:
                    surplus = min(surplus, locaux[0])
            offres[cid] = surplus
        return offres[cid]

    snapshot_needs = {}
    for cid, population in snapshot_pop.items():
        manque = population * consommation_unitaire - snapshot_stock[cid]
        if not manque > 0.0:
            manque = 0.0
        # Une ville affamée appelle ce que ses champs ne lui donnent pas ; les autres n'ont que leur manque.
        if soutenables is not None and not (cid in soutenables and population <= soutenables[cid]):
            from sim.departs import S4
            if not (S4['appel'] and snapshot_stock[cid] > 365 * population * consommation_unitaire):
                manque = max(manque, part_appelee * _manque_des_champs(cid) * consommation_unitaire)
        snapshot_needs[cid] = manque

    # --- Flux maritime : débarquement planifié sur bassin_au_debut ---
    debark_brut: dict[int, float] = {}
    debark_final: dict[int, float] = {}
    if maritime_actif:
        bassin_dispo = _stock_bassin_au_debut(ctx_maritime, marchandise)
        debark_brut = _planifier_debarquement(
            snapshot_needs,
            ctx_maritime["capacite_quai_restante"],
            bassin_dispo,
            ctx_maritime["cellules_cotieres"],
        )

    # Passe 1b : collecter les demandes par source, triées par cell_id receveur
    by_source: dict[int, list[tuple[int, float, tuple[int, int]]]] = defaultdict(list)

    for a_id, b_id, cle in _topologie(world)["terrestres"]:
        if cle in capacite_restante:
            cap_arête = capacite_restante[cle]
        else:
            cap_arête = _capacite_transport_arete_kg(world, a_id, b_id)

        # Les besoins du snapshot sont déjà calculés, avant tous les transferts.
        need_a = snapshot_needs[a_id]
        need_b = snapshot_needs[b_id]

        # Une offre ne sert que si l'autre bout manque de cette marchandise.
        # Ne pas parcourir les lieux des sources sans demande terrestre ;
        # les expéditions maritimes liront leurs offres dans leur propre passe.
        if need_b > 0 and _surplus(a_id) > 0:
            demand = min(need_b, cap_arête)
            by_source[a_id].append((b_id, demand, cle))

        elif need_a > 0 and _surplus(b_id) > 0:
            demand = min(need_a, cap_arête)
            by_source[b_id].append((a_id, demand, cle))

    transfers: list[tuple[int, int, float, tuple[int, int]]] = []

    for source_id in sorted(by_source.keys()):
        requests = sorted(by_source[source_id], key=lambda r: r[0])
        avail = _surplus(source_id)
        total_req = sum(d for _, d, _ in requests)

        for receiver_id, demand, cle in requests:
            if total_req <= avail:
                transfer = demand
            else:
                transfer = avail * (demand / total_req)
                transfer = min(transfer, demand)
            if transfer > 0:
                transfers.append((source_id, receiver_id, transfer, cle))

    by_receiver: dict[int, list[tuple[int, float, tuple[int, int]]]] = defaultdict(list)
    for src, rcv, qty, cle in transfers:
        by_receiver[rcv].append((src, qty, cle))

    final_transfers: list[tuple[int, int, float, tuple[int, int]]] = []
    receveurs = set(by_receiver.keys())
    if maritime_actif:
        receveurs |= set(debark_brut.keys())

    for rcv_id in sorted(receveurs):
        incoming = by_receiver.get(rcv_id, [])
        terre_total = sum(qty for _, qty, _ in incoming)
        mer_total = debark_brut.get(rcv_id, 0.0)
        need_r = snapshot_needs[rcv_id]
        total_in = terre_total + mer_total
        if total_in > need_r and total_in > 0.0:
            scale = need_r / total_in
            for src_id, qty, cle in incoming:
                scaled = qty * scale
                if scaled > 0.0:
                    final_transfers.append((src_id, rcv_id, scaled, cle))
            if maritime_actif and mer_total > 0.0:
                debark_final[rcv_id] = mer_total * scale
        else:
            for src_id, qty, cle in incoming:
                final_transfers.append((src_id, rcv_id, qty, cle))
            if maritime_actif and mer_total > 0.0:
                debark_final[rcv_id] = mer_total

    # --- Flux maritime : expédition après allocation terrestre ---
    expedition_brute: dict[int, float] = {}
    if maritime_actif:
        outgoing_terre: dict[int, float] = defaultdict(float)
        for src_id, _, qty, _ in final_transfers:
            outgoing_terre[src_id] += qty
        surplus_apres: dict[int, float] = {}
        # Seuls les ports peuvent expédier ; les offres terrestres nécessaires
        # ont déjà été lues lors de la collecte des demandes.
        offrantes = ctx_maritime["cellules_cotieres"] if limiter_offres_maritimes else world.cells
        for cid in offrantes:
            surplus_apres[cid] = max(
                0.0, _surplus(cid) - outgoing_terre.get(cid, 0.0),
            )
        cap_apres_debark = dict(ctx_maritime["capacite_quai_restante"])
        for cid, qty in debark_final.items():
            cap_apres_debark[cid] = max(
                0.0, cap_apres_debark.get(cid, 0.0) - qty,
            )
        carte = getattr(world, "carte", None) or {}
        exclure = _cellules_declarant_gisements(carte)
        expedition_brute = _planifier_expedition(
            surplus_apres,
            cap_apres_debark,
            ctx_maritime["cellules_cotieres"],
            exclure_cellules=exclure,
        )

    consomme_par_arête: dict[tuple[int, int], float] = defaultdict(float)
    for source_id, receiver_id, transfer, cle in final_transfers:
        source_cell = world.cells[source_id]
        receiver_cell = world.cells[receiver_id]
        source_stock = lire_stock_marchandise(source_cell, marchandise)
        source_eff = source_stock if source_stock >= 0 else 0.0
        ecrire_stock_marchandise(
            source_cell, marchandise, source_eff - transfer
        )
        receiver_stock = lire_stock_marchandise(receiver_cell, marchandise)
        receiver_eff = receiver_stock if receiver_stock >= 0 else 0.0
        ecrire_stock_marchandise(
            receiver_cell, marchandise, receiver_eff + transfer
        )
        _sortir_par_bourg(source_cell, marchandise, transfer, chemins, consommation_unitaire)
        _entrer_au_bourg(receiver_cell, marchandise, transfer)
        total_transported[0] += transfer
        consomme_par_arête[cle] += transfer
    _flux.noter_commerce(world, final_transfers)
    _marche.payer_le_grain(world, final_transfers)

    for cle, qty in consomme_par_arête.items():
        if cle in capacite_restante:
            restant = capacite_restante[cle]
        else:
            restant = _capacite_transport_arete_kg(world, cle[0], cle[1])
        capacite_restante[cle] = max(0.0, restant - qty)

    if maritime_actif:
        _appliquer_flux_maritimes(
            world,
            marchandise,
            debark_final,
            expedition_brute,
            ctx_maritime["capacite_quai_restante"],
            total_transported,
            chemins,
        )


def _nourriture_accessible_au_rang0_kg(cell: Cell, carte: dict, stock: float) -> float:
    """Part locale du panier et apport possible des chemins vers le bourg."""
    lieux = lieux_de_cellule(cell.cell_id, cell.area_km2)
    if len(lieux) == 1:
        return stock
    local = stock * lieux[0].surface_km2 / cell.area_km2
    capacite = _constantes.capacite_chemins_interieurs_kg(
        len(lieux) - 1, _facteur_transport_pour_cellule(cell.cell_id, carte)
    )
    return min(stock, local + capacite)


def _porter_dette_et_faim_sur_les_lieux(cell, lieux, dette_avant, dettes, penurie, manques=None):
    """Porte les résultats locaux sans changer aucun calcul de la cellule. `dettes` ne se lit que si la cellule en a une."""
    if penurie > 0 and (manques is None or not any(manques)):
        # Un écart d'arrondi cellulaire revient au bourg, comme la fraction.
        manques = [penurie] + [0.0] * (len(lieux) - 1)
    nouvelle_dette = cell.food_deficit_kg
    if nouvelle_dette == 0 and not penurie > 0:
        # Ni dette ni faim, le jour ordinaire : tous les lieux repartent à zéro.
        for lieu in lieux:
            lieu.dette_alimentaire_kg = 0.0
            lieu.duree_faim_ticks = 0
        return
    if nouvelle_dette == 0:
        dettes = [0.0] * len(lieux)
    elif len(lieux) == 1:
        dettes = [nouvelle_dette]
    else:
        dettes = _lieux.partager_si_necessaire(cell, dette_avant, dettes)
        if penurie > 0:
            dettes = _lieux.partager(nouvelle_dette,
                                     [dette + manque for dette, manque in zip(dettes, manques)])
        else:
            dettes = _lieux.partager_si_necessaire(cell, nouvelle_dette, dettes)
    for rang, lieu in enumerate(lieux):
        lieu.dette_alimentaire_kg = dettes[rang]
        lieu.duree_faim_ticks = (lieu.duree_faim_ticks + 1
                                if penurie > 0 and manques[rang] > 0 else 0)


def _plafond_du_rang(rang, capacite, facteurs):
    """Capacité du chemin de ce rang ; sans facteur, la valeur commune."""
    if not facteurs:
        return capacite
    facteur = facteurs.get(rang)
    if facteur is None or facteur == 1:
        return capacite
    return capacite * facteur


def _apply_consumption(cell: Cell, carte: dict | None = None, facteurs: dict | None = None) -> float:
    """Chaque lieu mange localement ; les chemins passent par le bourg."""
    if carte is None or not cell.lieux:
        return _apply_consumption_cellule(cell, carte)
    lieux = cell.lieux if len(cell.lieux) == 1 else sorted(cell.lieux, key=_lieux.par_rang)
    dette_avant = max(0.0, cell.food_deficit_kg)
    if len(lieux) == 1:
        dettes = [lieux[0].dette_alimentaire_kg]
        penurie = _apply_consumption_cellule(cell)
        lieux[0].population = cell.population
        ecrire_stock_marchandise(lieux[0], _constantes.MARCHANDISE_NOURRITURE,
                                lire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE))
        _porter_dette_et_faim_sur_les_lieux(cell, lieux, dette_avant, dettes, penurie)
        return penurie
    actuelles = [lieu.population for lieu in lieux]
    populations = _lieux.partager_si_necessaire(cell, cell.population, actuelles)
    # Des parts déjà alignées reviennent telles quelles : rien à réécrire.
    if populations is not actuelles:
        for lieu, population in zip(lieux, populations):
            lieu.population = population
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    stocks = contenus_des_paniers(lieux, nourriture)
    if min(stocks) < 0:
        stocks = [stock if stock >= 0 else 0.0 for stock in stocks]
    total = max(0.0, lire_stock_marchandise(cell, nourriture))
    stocks = _lieux.partager_si_necessaire(cell, total, stocks)
    ration = _constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    restes = [stock - population * ration
              for population, stock in zip(populations, stocks)]
    penurie = 0.0
    manques = None
    if min(restes) < 0:
        # Les comparaisons rendent `max(0.0, -reste)` et `max(0.0, reste)`, sans un appel par lieu.
        manques = [-reste if reste < 0.0 else 0.0 for reste in restes]
        restes = [reste if reste > 0.0 else 0.0 for reste in restes]
        capacite = _constantes.capacite_chemins_interieurs_kg(
            1, _facteur_transport_pour_cellule(cell.cell_id, carte))
        if facteurs:
            plafonds = [0.0] + [_plafond_du_rang(rang, capacite, facteurs)
                                for rang in range(1, len(lieux))]
            demande = manques[0] + sum(min(manque, plafonds[rang])
                                      for rang, manque in enumerate(manques[1:], start=1))
            pot, restes[0] = restes[0], 0.0
            for rang in range(1, len(lieux)):
                if pot >= demande:
                    break
                envoi = min(restes[rang], plafonds[rang], max(0.0, demande - pot))
                restes[rang] -= envoi
                pot += envoi
            couverte, surplus = pot >= demande, max(0.0, pot - demande)
            for rang in range(len(lieux)):
                if manques[rang] == 0:
                    continue
                servi = min(manques[rang], manques[rang] if rang == 0 else plafonds[rang])
                if not couverte:
                    servi = min(servi, pot)
                manques[rang] -= servi
                pot = max(0.0, pot - servi)
        else:
            # Sans route, garder les boucles communes de capacité, sans appel par rang.
            demande = manques[0] + sum([capacite if capacite < manque else manque for manque in manques[1:]])
            pot, restes[0] = restes[0], 0.0
            for rang in range(1, len(lieux)):
                if pot >= demande:
                    break
                envoi = min(restes[rang], capacite, max(0.0, demande - pot))
                restes[rang] -= envoi
                pot += envoi
            couverte, surplus = pot >= demande, max(0.0, pot - demande)
            for rang in range(len(lieux)):
                if manques[rang] == 0:
                    continue
                servi = min(manques[rang], manques[rang] if rang == 0 else capacite)
                if not couverte:
                    servi = min(servi, pot)
                manques[rang] -= servi
                pot = max(0.0, pot - servi)
        restes[0] = surplus if couverte else pot
        penurie = sum(manques)
    total = sum(restes) if penurie > 0 else total
    if penurie > 0 and total > 0:
        cell.food_deficit_kg = max(0.0, cell.food_deficit_kg) + penurie
        ecrire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE, total)
    else:
        penurie = _apply_consumption_cellule(cell)
        total = lire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE)
    parts = _lieux.parts_sans_repartage(total, restes)
    if parts is None:
        poids = restes if any(restes) else _lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
        parts = _lieux.partager(total, poids)
    ecrire_aux_paniers(lieux, _constantes.MARCHANDISE_NOURRITURE, parts)
    # Rien n'a touché aux dettes des lieux depuis l'entrée : elles se lisent là où elles servent.
    dettes = [lieu.dette_alimentaire_kg for lieu in lieux] if cell.food_deficit_kg else None
    _porter_dette_et_faim_sur_les_lieux(cell, lieux, dette_avant, dettes, penurie, manques)
    return penurie


def _apply_consumption_cellule(cell: Cell, carte: dict | None = None) -> float:
    """
    Maillon 3 — Consommation.

    Lit le stock de nourriture (après commerce), soustrait la consommation, et retourne
    la pénurie du tick en kg (0.0 s'il n'y a pas eu de manque). Cette valeur
    de retour est le critère causal de la faim : c'est elle, et non un stock
    vide, qui dit qu'une cellule a MANQUÉ de nourriture ce tick.

    Si stock ≥ consommation (surplus ou égalité) :
        - le surplus disponible est `remaining`
        - la dette alimentaire est remboursée par des kilogrammes RÉELS :
          remboursement = min(dette, remaining × ratio) où le ratio nommé est
          DEFICIT_RECOVERY_RATE_PER_SURPLUS_KG (1 kg de dette par kg de surplus)
        - ces kilogrammes quittent le stock (ils sont mangés en sus du besoin
          d'entretien) : rien ne se téléporte (principe 3)
        - un surplus d'un nanogramme ne peut donc effacer qu'un nanogramme de
          dette, jamais 10 % d'une dette de 10 000 kg
        - aucun seuil de coupure : la soustraction atteint 0.0 exactement
          quand le surplus couvre, et tout résidu est une dette réelle

    Si stock < consommation (manque) :
        - stock = 0, le manque est ajouté à food_deficit_kg, et la pénurie
          du tick est retournée.

    Si le bourg manque alors que les champs gardent un surplus : seuls les
    kilos accessibles sont mangés au bourg, et aucune dette n'est remboursée.
    Dans tous les autres cas, le calcul ci-dessus reste inchangé.
    """
    tick_need = cell.population * _constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    stock = lire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE)
    stock_eff = stock if stock >= 0 else 0.0
    remaining = stock_eff - tick_need
    prev_deficit = cell.food_deficit_kg if cell.food_deficit_kg > 0 else 0.0

    if carte is not None:
        part = _constantes.part_miniere_de(
            _gisements_de(cell, carte), _constantes.facteurs_richesse_extraction()
        )
        if part > 0:
            besoin_bourg = cell.population * part * _constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
            accessible = _nourriture_accessible_au_rang0_kg(cell, carte, stock_eff)
            mange_bourg = min(besoin_bourg, accessible)
            manque_bourg = besoin_bourg - mange_bourg
            reste_champs = stock_eff - mange_bourg - (tick_need - besoin_bourg)
            if manque_bourg > 0 and reste_champs > 0:
                ecrire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE, reste_champs)
                cell.food_deficit_kg = prev_deficit + manque_bourg
                return manque_bourg

    if remaining >= 0.0:
        # Le ratio est borné à 1 kg de dette par kg de surplus : la réduction
        # du déficit ne peut jamais dépasser le surplus physique du tick,
        # quelle que soit la valeur donnée à la constante.
        ratio = min(1.0, _constantes.DEFICIT_RECOVERY_RATE_PER_SURPLUS_KG)
        remboursement = min(prev_deficit, max(0.0, remaining) * ratio)
        # Le remboursement est SOUSTRAIT : quand le surplus couvre la dette,
        # `min` rend la dette elle-même et la soustraction donne exactement
        # 0.0. Tout résidu est donc une dette réelle, jamais un artefact de
        # calcul flottant — et l'effacer serait faire disparaître des
        # kilogrammes sans contrepartie (principe 3).
        cell.food_deficit_kg = prev_deficit - remboursement
        ecrire_stock_marchandise(
            cell, _constantes.MARCHANDISE_NOURRITURE, remaining - remboursement
        )
        return 0.0

    shortage = -remaining
    cell.food_deficit_kg = prev_deficit + shortage
    ecrire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE, 0.0)
    return shortage


def _update_hunger(cell: Cell, penurie_kg: float) -> None:
    """
    Maillon 4 — Faim.

    `penurie_kg` est le manque du tick retourné par _apply_consumption.
    hunger_ticks progresse si et seulement si la cellule a manqué de
    nourriture CE tick.

    Une cellule ravitaillée exactement à son besoin par le commerce termine le
    tick avec un stock nul et un déficit nul : elle a mangé sa ration, elle
    n'est pas affamée. L'ancien critère testait le stock résiduel après
    consommation, ce qui confondait le garde-manger vide et la
    sous-alimentation (voir sim/MODELE.md).
    Traite la sentinelle -1 comme hunger_ticks = 0.
    """
    if penurie_kg > 0.0:
        prev = cell.hunger_ticks if cell.hunger_ticks >= 0 else 0
        cell.hunger_ticks = prev + 1
    else:
        cell.hunger_ticks = 0


def _retirer_par_les_foyers(cell: Cell, n: int) -> None:
    """Retire n habitants. Sans métiers calculés, seule la population bouge.

    Appelé par les maillons, jamais par tick() : l'ordre documenté ne le cite pas.
    """
    metiers = lire_habitants_par_metier(cell)
    if metiers == -1:
        cell.population = cell.population - n
        return
    if not n and sum(metiers.values()) == cell.population:
        # Un retrait nul rendrait les mêmes métiers et la même population.
        return
    ecrire_habitants_par_metier(cell, foyers.retirer(metiers, n))


def _ajouter_par_les_foyers(cell: Cell, n: int) -> None:
    """Ajoute n habitants. Sans métiers calculés, seule la population bouge.

    Appelé par les maillons, jamais par tick() : l'ordre documenté ne le cite pas.
    """
    metiers = lire_habitants_par_metier(cell)
    if metiers == -1:
        cell.population = cell.population + n
        return
    ecrire_habitants_par_metier(cell, foyers.ajouter(metiers, n))


def _apply_mortality(cell: Cell, facteurs=None, ordinaires=None) -> None:
    """
    Maillon 5 — Mortalité.

    Chaque lieu habité meurt chaque jour de mort ordinaire, faim ou non, et en plus de sa
    dette alimentaire ; il conserve son report local. Le total des décès quitte les métiers
    une fois, au prorata. Sans lieux, le repli cellulaire suit la même règle sur la cellule.

    Formule, sans plancher max(1, …) et avec report de la fraction :
        faim  = min(dette / population × HUNGER_DEATH_SCALE × facteur, MAX_DEATH_RATE_PER_TICK)
                (0 sans dette)
        taux  = morts_ordinaires_par_habitant_par_tick() × facteur ordinaire + faim
        brut  = population × taux + mortality_remainder
        morts = int(brut)
        mortality_remainder = brut - morts

    Le facteur des modificateurs (grandeur `mortalite`) ne porte que sur la faim, comme son
    nom le dit ; celui de la grandeur `mort_ordinaire` (`ordinaires`), que sur la mort
    ordinaire. Le plafond ne borne que la faim. Le report de la fraction supprime
    l'immortalité par arrondi : un lieu de 5 habitants meurt aussi, à son rythme. Un lieu
    vide ne meurt pas, et son report reste intact.
    """
    ordinaire = _constantes.morts_ordinaires_par_habitant_par_tick()
    if cell.lieux:
        retires = 0
        for lieu in cell.lieux:
            population = lieu.population
            if population > 0:
                taux = ordinaire if ordinaires is None else ordinaire * ordinaires.get((cell.cell_id, lieu.rang), 1.0)
                dette = lieu.dette_alimentaire_kg
                if dette > 0:
                    faim = dette / population * _constantes.HUNGER_DEATH_SCALE
                    if facteurs is not None:
                        faim *= facteurs.get((cell.cell_id, lieu.rang), 1.0)
                    taux += min(faim, _constantes.MAX_DEATH_RATE_PER_TICK)
                brut = population * taux + lieu.mortality_remainder
                morts = int(brut)
                lieu.mortality_remainder = brut - morts
                if morts:
                    # `min(population, morts)`, sans un appel par lieu.
                    if morts > population:
                        morts = population
                    lieu.population = population - morts
                    retires += morts
        # Transmettre aussi le zéro calculé, même si les fractions locales
        # n'ont pas encore produit de décès entier.
        _retirer_par_les_foyers(cell, retires)
        return

    remainder = cell.mortality_remainder if cell.mortality_remainder >= 0.0 else 0.0

    if cell.population > 0:
        faim = 0.0
        if cell.food_deficit_kg > 0:
            faim = cell.food_deficit_kg / cell.population * _constantes.HUNGER_DEATH_SCALE
            faim = min(faim, _constantes.MAX_DEATH_RATE_PER_TICK)
        raw = cell.population * (ordinaire + faim) + remainder
        deaths = int(raw)
        cell.mortality_remainder = raw - deaths
        retires = cell.population - max(0, cell.population - deaths)
        _retirer_par_les_foyers(cell, retires)
    else:
        # Aucun habitant : la fraction en attente est conservée telle
        # quelle (et la sentinelle -1 devient une mesure réelle : 0.0).
        cell.mortality_remainder = remainder


def _apply_natalite(cell: Cell, penurie_kg: float, facteurs=None) -> None:
    if cell.lieux:
        naissances = 0
        taux = _constantes.naissances_par_habitant_par_tick()
        for lieu in cell.lieux:
            population = lieu.population
            if population > 0 and lieu.duree_faim_ticks == 0 and lieu.dette_alimentaire_kg == 0:
                taux_du_lieu = taux if facteurs is None else taux * facteurs.get((cell.cell_id, lieu.rang), 1.0)
                brut = population * taux_du_lieu + lieu.natalite_remainder
                enfants = int(brut)
                lieu.natalite_remainder = brut - enfants
                if enfants:
                    lieu.population = population + enfants
                    naissances += enfants
        if naissances:
            _ajouter_par_les_foyers(cell, naissances)
        return

    remainder = cell.natalite_remainder if cell.natalite_remainder >= 0.0 else 0.0

    if penurie_kg == 0.0 and cell.food_deficit_kg == 0.0 and cell.population > 0:
        rate = _constantes.naissances_par_habitant_par_tick()
        raw = cell.population * rate + remainder
        births = int(raw)
        cell.natalite_remainder = raw - births
        _ajouter_par_les_foyers(cell, births)
    else:
        cell.natalite_remainder = remainder


def _surplus_nourriture_tick(population: int, stock: float) -> float:
    """Surplus alimentaire post-consommation sur un instantané migration."""
    stock_eff = stock if stock >= 0 else 0.0
    return max(0.0, stock_eff)


def _repartir_habitants_proportionnellement(
    total: int, poids: dict[int, float]
) -> dict[int, int]:
    """
    Parts entières proportionnelles aux poids ; reliquat par plus fort reste,
    égalité départagée par cell_id croissant.
    """
    if total <= 0 or not poids:
        return {}
    somme_poids = sum(poids.values())
    if somme_poids <= 0.0:
        return {cid: 0 for cid in poids}

    bruts = {cid: total * w / somme_poids for cid, w in poids.items()}
    parts = {cid: int(brut) for cid, brut in bruts.items()}
    reliquat = total - sum(parts.values())
    if reliquat > 0:
        candidats = sorted(
            poids,
            key=lambda cid: (-(bruts[cid] - parts[cid]), cid),
        )
        for cid in candidats[:reliquat]:
            parts[cid] += 1
    return parts


def _voisins_avec_surplus(
    world, source_id: int, surplus_par_cellule: dict[int, float], voisines=None
) -> dict[int, float]:
    """Voisines d'adjacence dont le surplus du tick est strictement positif."""
    destinations: dict[int, float] = {}
    if voisines is not None:
        for voisin in voisines.get(source_id, ()):
            surplus = surplus_par_cellule.get(voisin, 0.0)
            if surplus > 0.0:
                destinations[voisin] = surplus
        return destinations
    for edge in world.adjacency:
        a_id = edge["a"]
        b_id = edge["b"]
        if a_id not in world.cells or b_id not in world.cells:
            continue
        if a_id == source_id:
            voisin = b_id
        elif b_id == source_id:
            voisin = a_id
        else:
            continue
        surplus = surplus_par_cellule.get(voisin, 0.0)
        if surplus > 0.0:
            destinations[voisin] = surplus
    return destinations


def _voisines_terrestres(world):
    """Ordre des arêtes et doublons conservés, sur la table de `_topologie`.

    Une `defaultdict` neuve à chaque appel : une cellule sans voisine terrestre
    se lit vide sans rien écrire dans la table gardée.
    """
    return defaultdict(list, _topologie(world)["voisines"])


def _apply_migration(world, penuries: dict[int, float]) -> None:
    """
    Maillon 6 — Migration de famine.

    Seuls les lieux vivants affamés fournissent des partants ; sans lieux,
    la pénurie du tick reste la règle. Les partants se répartissent entre les voisines
    dont le surplus alimentaire du tick est positif, sur un instantané pris
    avant tout mouvement. Sans aucune voisine terrestre, une cellule côtière
    peut rejoindre un autre port en surplus du bassin commun.
    Report de fraction via migration_remainder.

    Atomique : une personne ne traverse qu'une arête ; une cellule qui reçoit
    des arrivants n'en envoie pas le même tick. Aucun kilogramme ne bouge.
    """
    # Valider le bassin avant même de modifier un report de fraction.
    cotieres = {cid for cid, _, _ in _aretes_maritimes_gardees(world)}
    voisines = _voisines_terrestres(world)

    # Le bourg d'une place assiégée ne part ni ne reçoit : les autres lieux de sa cellule restent ouverts.
    fermees = _guerre.places_assiegees(world)

    snapshot_pop = {cid: cell.population for cid, cell in world.cells.items()}
    snapshot_stock = {
        cid: lire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE)
        for cid, cell in world.cells.items()
    }
    surplus_par_cellule = {
        cid: _surplus_nourriture_tick(snapshot_pop[cid], snapshot_stock[cid])
        for cid in world.cells
    }
    # D'une province fermée contre la peste, personne ne sort, et personne n'y entre.
    closes = _peste.provinces_fermees(world)
    for cid in closes:
        surplus_par_cellule[cid] = 0.0
    for cid in fermees - closes:
        # Seul ce qui est hors du bourg assiégé attire.
        surplus_par_cellule[cid] = sum(max(0.0, lire_stock_marchandise(lieu, _constantes.MARCHANDISE_NOURRITURE))
                                       for lieu in world.cells[cid].lieux if lieu.rang)

    transfers: list[tuple[int, int, int]] = []

    for cid, cell in world.cells.items():
        if cid in closes:
            continue
        lieux = cell.lieux if cid not in fermees else [lieu for lieu in cell.lieux if lieu.rang]
        population_source = (sum([lieu.population for lieu in lieux
                                  if lieu.duree_faim_ticks > 0 and lieu.population > 0])
                             if cell.lieux else snapshot_pop[cid] if penuries.get(cid, 0.0) > 0 else 0)
        if population_source <= 0:
            continue

        remainder = cell.migration_remainder if cell.migration_remainder >= 0.0 else 0.0
        brut = (
            population_source * _constantes.FRACTION_MIGRANTE_PAR_TICK + remainder
        )
        partants = min(population_source, int(brut)) if cell.lieux else int(brut)
        cell.migration_remainder = brut - partants

        if partants <= 0:
            continue

        destinations = _voisins_avec_surplus(world, cid, surplus_par_cellule, voisines)
        if cid not in voisines and cid in cotieres:
            destinations = {
                voisin: surplus_par_cellule[voisin]
                for voisin in sorted(cotieres)
                if voisin != cid and surplus_par_cellule[voisin] > 0
            }
        if not destinations:
            continue

        repartition = _repartir_habitants_proportionnellement(partants, destinations)
        for dest_id, nb in repartition.items():
            if nb > 0:
                transfers.append((cid, dest_id, nb))

    receveuses = {dest for _, dest, _ in transfers}
    transfers = [(src, dest, nb) for src, dest, nb in transfers if src not in receveuses]

    sorties: dict[int, int] = defaultdict(int)
    entrees: dict[int, int] = defaultdict(int)
    for src, dest, nb in transfers:
        sorties[src] += nb
        entrees[dest] += nb

    partis, arrives = {}, {}
    for cid, cell in world.cells.items():
        delta = entrees.get(cid, 0) - sorties.get(cid, 0)
        if cell.lieux:
            from sim.departs import S4
            if delta > 0 and (cid in fermees or S4['refuges']):
                ouverts = [lieu for lieu in sorted(cell.lieux, key=_lieux.par_rang) if lieu.rang or cid not in fermees]
                parts = _lieux.partager(delta, [
                    max(0.0, lire_stock_marchandise(lieu, _constantes.MARCHANDISE_NOURRITURE)) for lieu in ouverts])
                for lieu, part in zip(ouverts, parts):
                    if part:
                        lieu.population += part
                        arrives[(cid, lieu.rang)] = part
            elif delta > 0:
                next(lieu for lieu in cell.lieux if lieu.rang == 0).population += delta
                arrives[(cid, 0)] = delta
            elif delta < 0:
                affames = {lieu.rang: lieu.population
                           for lieu in sorted(cell.lieux, key=_lieux.par_rang)
                           if lieu.population > 0 and lieu.duree_faim_ticks > 0
                           and (lieu.rang or cid not in fermees)}
                retraits = dict(zip(affames, _lieux.partager(-delta, affames.values())))
                for lieu in cell.lieux:
                    retrait = retraits.get(lieu.rang, 0)
                    lieu.population -= retrait
                    if retrait:
                        partis[(cid, lieu.rang)] = retrait
        if delta > 0:
            _ajouter_par_les_foyers(cell, delta)
        elif delta < 0:
            _retirer_par_les_foyers(cell, -delta)

    _flux.noter_personnes(world, partis, arrives)


def _valider_numero_tick(world, numero_tick: int | None) -> None:
    """Refuse un numéro incohérent ou un compteur invalide avant toute mutation."""
    from sim.world import World

    if not isinstance(world, World):
        return
    attendu = world.ticks_ecoules
    if isinstance(attendu, bool) or not isinstance(attendu, int) or attendu < 0:
        raise ValueError(
            f"ticks_ecoules invalide : reçu {attendu!r}, attendu un entier non négatif"
        )
    if numero_tick is None:
        return
    if isinstance(numero_tick, bool) or not isinstance(numero_tick, int):
        raise ValueError(
            f"numero_tick incohérent : reçu {numero_tick!r}, attendu {attendu}"
        )
    if numero_tick < 0:
        raise ValueError(
            f"numero_tick incohérent : reçu {numero_tick}, attendu {attendu}"
        )
    if numero_tick != attendu:
        raise ValueError(
            f"numero_tick incohérent : reçu {numero_tick}, attendu {attendu}"
        )


def _appliquer_intentions(world) -> None:
    """Applique les intentions dans l'ordre du dépôt, sans cellule ni aléa."""
    from sim.world import World

    if isinstance(world, World):
        for intention in world.intentions_en_attente:
            intention.appliquer(world)
        world.intentions_en_attente.clear()


def _appliquer_pertes_greniers(world) -> None:
    """Entame la nourriture des greniers, sans lire le registre."""
    from sim import greniers
    from sim.world import World

    if isinstance(world, World):
        greniers.appliquer_pertes_greniers(world)


def _avancer_chantiers(world) -> None:
    """Compte les journées de travail du monde avant sa récolte."""
    from sim import chantiers
    from sim.world import World

    if isinstance(world, World):
        chantiers.avancer_chantiers(world)


def _affecter_artisans(world) -> None:
    """Emploie les paysans restants après le travail des chantiers."""
    from sim import ateliers
    from sim.world import World
    if isinstance(world, World):
        ateliers.affecter_artisans(world)


def _avancer_compteur_ticks(world) -> None:
    from sim.world import World

    if isinstance(world, World):
        world.ticks_ecoules += 1


def _jour_assiege(world, cell, carte, mortalite, mort_ordinaire, natalite, regles) -> float:
    """Le repas, la faim, la mort et la naissance d'une cellule au bourg assiégé : les chemins des champs
    fermés dans les deux sens, la dette du bourg bornée, ses morts et ses naissances comptées au siège."""
    bourg = next((lieu for lieu in cell.lieux if lieu.rang == 0), None)
    dette_avant = 0.0 if bourg is None else bourg.dette_alimentaire_kg
    facteurs = {rang: 0.0 for rang in range(1, len(cell.lieux))}
    if facteurs:
        penurie_kg = _apply_consumption(cell, carte, facteurs)
    else:
        penurie_kg = _apply_consumption(cell, carte)
    # Sans carte, les lieux ne portent pas de dette : rien à borner.
    if carte is not None and bourg is not None:
        _guerre.borner_la_dette(cell, dette_avant, regles)
    _update_hunger(cell, penurie_kg)
    avant = 0 if bourg is None else bourg.population
    _apply_mortality(cell, mortalite, mort_ordinaire)
    survivants = 0 if bourg is None else bourg.population
    _apply_natalite(cell, penurie_kg, natalite)
    if bourg is not None:
        _guerre.compter_les_vies(world, cell.cell_id, avant - survivants, bourg.population - survivants)
    return penurie_kg


def tick(world, rng: random.Random, numero_tick: int | None = None) -> float:
    """
    Avance le monde d'un pas de temps.

    Ordre du tick :
        1. Validation  (_valider_numero_tick) — avant toute mutation
           Batailles   (rencontres.conclure) — au moteur nu seulement : le capitaine tranche et finit une
                       bataille restée ouverte ; le service, lui, ne joue pas le jour tant qu'elle l'est
        2. Intentions  (_appliquer_intentions) — intentions en attente, dans l'ordre du dépôt
        3. Greniers    (_appliquer_pertes_greniers) — perte alimentaire des réserves de maison
        4. Chantiers   (_avancer_chantiers) — retour aux champs puis journées de route puis de parcelle puis de bâtiment
           Ateliers    (_affecter_artisans) — emploi dans les scieries et fours achevés
           Bâtiments   (batiments.avancer) — les chantiers de province
           Cité        (cite.avancer) — les chantiers des villes dessinées, lot par lot
           Murs        (siege.relever_les_murs) — la réparation des autres villes assaillies
           Quartiers   (quartiers.avancer) — le feu et la fièvre que leur plan leur vaut
           Peste       (peste.avancer) — sa naissance, son passage de terre en terre, les provinces fermées
           Métiers     (metiers.avancer) — leurs ateliers, leur halle et leurs marchands
           Guerre      (guerre.avancer) — chute des places, marche, ration et morts des armées, rencontres,
                       assauts, travaux devant les places
           Paix        (paix.avancer) — propositions caduques, guerres finies par conquête ou épuisement
           Reprise     (repartir_sur_les_lieux) — seules écritures extérieures
        5. Fabrication (_apply_fabrication)  — pour chaque cellule
        6. Extraction  (_apply_extraction)   — pour chaque cellule (si carte)
        7. Production  (_apply_production)   — pour chaque cellule
           Siège       (guerre.prendre_la_recolte) — la récolte du bourg assiégé à l'assiégeant
        8. Prélèvement (prelevement.prelever) — perte, arrivée puis départ de la récolte
           Trésor      (monnaie.avancer) — les coffres arrivés, et la part du suzerain qui repart
           Négoce      (negoce.avancer) — les courants dont c'est le jour : leur route, leurs péages
           Terres      (foncier.avancer) — les gages dont le délai est passé
           Marché      (marche.avancer) — un jour par mois, le prix du grain et les greniers des princes
        9. Chemins intérieurs (_remplir_chemins_interieurs) — capacités avec les routes achevées
           Commerce    (_apply_commerce)     — sur le monde entier (snapshot)
        10. Consommation (_apply_consumption) — pour chaque cellule ; les chemins
            d'une ville affamée portent le rayon (_chemins_des_villes_affamees)
        11. Faim        (_update_hunger)      — pour chaque cellule
        12. Mortalité   (_apply_mortality)    — pour chaque cellule
        13. Natalité   (_apply_natalite)     — pour chaque cellule
            Fuite       (guerre.fuir_la_faim) — des habitants quittent les bourgs assiégés qui ont faim
            Famine      (evenements.poser_les_famines) — pose ou prolonge, sur les lieux qui ont faim
        14. Migration  (_apply_migration)    — sur le monde entier (snapshot)
        15. Départs    (departs.appliquer_departs) — mieux-vivre sur une nouvelle photo
        16. Compteur   (_avancer_compteur_ticks) — après tous les maillons

    rng : instance de random.Random initialisée par l'appelant —
          jamais d'aléa global non contrôlé.

    Retourne la quantité totale de nourriture transportée par le commerce
    pendant ce tick (kg).
    """
    _valider_numero_tick(world, numero_tick)
    # Une bataille ouverte se finit avant les intentions : un tick n'échoue jamais pour l'avoir attendue.
    if getattr(world, "batailles", None):
        from sim import rencontres
        rencontres.conclure(world)
    _modificateurs.expirer(world)
    # Le grain des villes dessinées se pèse entre les temps du tick, pour leur livre : des mesures, sans effet.
    pesee = _livre.Pesee(world)
    _appliquer_intentions(world)
    pesee.noter(_livre.GESTES)
    _appliquer_pertes_greniers(world)
    pesee.noter(_livre.PERTES)
    _avancer_chantiers(world)
    _affecter_artisans(world)
    # Les bâtiments de province, après les chantiers du plan : un bâtiment achevé
    # pose ses modificateurs avant la production du jour.
    _batiments.avancer(world)
    # La cité, de même : ses chantiers, puis les modificateurs de ce qui s'achève.
    _cite.avancer(world)
    # Les murs qu'un assaut a percés dans les autres villes, relevés par des paysans payés comme ceux d'un chantier.
    _siege.relever_les_murs(world)
    pesee.noter(_livre.SALAIRES)
    # Le feu et la fièvre des villes dessinées, avant les métiers : une maison brûlée n'ouvre pas, un malade ne travaille pas.
    _quartiers.avancer(world)
    # La peste, de même : ses morts et ses bras perdus valent dès aujourd'hui.
    _peste.avancer(world)
    pesee.noter(_livre.FEUX)
    # Les métiers, avec les bras que les chantiers laissent ; leurs effets valent dès la récolte du jour.
    _metiers.avancer(world)
    pesee.noter(_livre.METIERS)
    # La guerre, avant la production : la place affamée tombe, les armées marchent et mangent.
    _guerre.avancer(world)
    # La paix après la guerre : la place tombée du jour peut finir une guerre.
    _paix.avancer(world)
    # Les promesses en dernier : une guerre ou une paix du jour peut les défaire.
    _diplomatie.avancer(world)
    _vassalite.avancer(world)
    _requetes.avancer(world)
    _intrigue.avancer(world)
    _empire.avancer(world)
    _papes.avancer(world)
    pesee.noter(_livre.GUERRE)
    facteurs_du_tick = _modificateurs.facteurs_du_monde(world)
    # Un monde d'épreuve sans registre ne reçoit pas d'attribut qu'il n'a pas.
    if facteurs_du_tick or getattr(world, "facteurs_du_tick", None):
        world.facteurs_du_tick = facteurs_du_tick
    mortalite = facteurs_du_tick.get("mortalite")
    mort_ordinaire = facteurs_du_tick.get("mort_ordinaire")
    natalite = facteurs_du_tick.get("natalite")
    # Un modificateur ne coûte qu'aux cellules qu'il touche : les autres suivent le chemin sans facteur.
    moissons = _modificateurs.cellules_touchees(facteurs_du_tick.get("recolte"))
    deuils = _modificateurs.cellules_touchees(mortalite) | _modificateurs.cellules_touchees(mort_ordinaire)
    berceaux = _modificateurs.cellules_touchees(natalite)
    for cell in world.cells.values():
        _lieux.repartir_sur_les_lieux(cell)
    total_transported = [0.0]
    for cell in world.cells.values():
        _apply_fabrication(cell)
        _lieux.accorder_fabrication(cell)
    carte = world.carte if getattr(world, "carte", None) else None
    if carte is not None:
        for cell in world.cells.values():
            _apply_extraction(cell, carte)
    recoltes = {}
    if carte is None:
        for cell in world.cells.values():
            _apply_production(cell, rng, carte, None, recoltes, world)
    elif numero_tick is None:
        for cell in world.cells.values():
            _apply_production_saison_moyenne(cell, rng, carte, recoltes, world)
    else:
        jour = _constantes.jour_de_tick(numero_tick)
        for cell in world.cells.values():
            _apply_production(cell, rng, carte, jour=jour, recoltes=recoltes, monde=world, touchees=moissons)

    # Devant une place, la récolte du jour de son bourg va à l'assiégeant, avant le prélèvement.
    _guerre.prendre_la_recolte(world, recoltes)
    pesee.noter(_livre.RECOLTE)
    prelevement.prelever(world, recoltes)
    pesee.noter(_livre.LEVEES)
    # Les coffres du jour entrent au trésor, puis les marchands partent : des pièces, hors des paniers et du livre du grain.
    _monnaie.avancer(world)
    _negoce.avancer(world)
    _foncier.avancer(world)
    # Le grain qu'un prince vend ou achète change de panier : il se pèse avec le commerce.
    _marche.avancer(world)
    assiegees = _guerre.places_assiegees(world)
    facteurs_routes = routes.facteurs_des_routes(world)
    if facteurs_routes:
        chemins = {}
        _remplir_chemins_interieurs(world, chemins, facteurs_routes)
        _apply_commerce(world, total_transported, chemins=chemins, facteurs=facteurs_routes)
    else:
        _apply_commerce(world, total_transported)
    pesee.noter(_livre.COMMERCE)

    penuries: dict[int, float] = {}
    affames = set()
    # La natalité et la mort ordinaire se lisent une fois pour tout le tick.
    with _constantes.une_lecture_de_la_population():

        def recueillir_affames(cell, penurie_kg):
            # Seulement là où la pénurie est positive : ailleurs la faim locale est remise à zéro.
            if penurie_kg > 0:
                for lieu in cell.lieux:
                    if lieu.population > 0 and lieu.duree_faim_ticks > 0:
                        affames.add((cell.cell_id, lieu.rang))

        # Le bourg d'une ville affamée tire le grain de ses champs par des chemins élargis du rayon.
        chemins_affames = _chemins_des_villes_affamees(world)
        facteurs_consommation = _facteurs_de_la_consommation(facteurs_routes, chemins_affames)
        if facteurs_consommation or assiegees:
            regles_du_siege = _guerre.charger_regles() if assiegees else None
            for cell in world.cells.values():
                if cell.cell_id in assiegees:
                    penurie_kg = _jour_assiege(world, cell, carte, mortalite, mort_ordinaire, natalite,
                                               regles_du_siege)
                    penuries[cell.cell_id] = penurie_kg
                    recueillir_affames(cell, penurie_kg)
                    continue
                facteurs = facteurs_consommation.get(cell.cell_id)
                if facteurs:
                    penurie_kg = _apply_consumption(cell, carte, facteurs)
                else:
                    penurie_kg = _apply_consumption(cell, carte)
                penuries[cell.cell_id] = penurie_kg
                _update_hunger(cell, penurie_kg)
                if cell.cell_id in deuils:
                    _apply_mortality(cell, mortalite, mort_ordinaire)
                else:
                    _apply_mortality(cell)
                if cell.cell_id in berceaux:
                    _apply_natalite(cell, penurie_kg, natalite)
                else:
                    _apply_natalite(cell, penurie_kg)
                recueillir_affames(cell, penurie_kg)
        else:
            for cell in world.cells.values():
                penurie_kg = _apply_consumption(cell, carte)
                penuries[cell.cell_id] = penurie_kg
                _update_hunger(cell, penurie_kg)
                if cell.cell_id in deuils:
                    _apply_mortality(cell, mortalite, mort_ordinaire)
                else:
                    _apply_mortality(cell)
                if cell.cell_id in berceaux:
                    _apply_natalite(cell, penurie_kg, natalite)
                else:
                    _apply_natalite(cell, penurie_kg)
                recueillir_affames(cell, penurie_kg)

    pesee.noter(_livre.REPAS)

    # La fuite des bourgs assiégés qui ont faim, une fois tous les repas pris.
    if assiegees:
        _guerre.fuir_la_faim(world, regles_du_siege)

    # La famine se pose après la faim du tick, avant que le flux la note.
    _evenements.poser_les_famines(world, affames)
    _flux.noter_affames(world, affames)
    _apply_migration(world, penuries)

    departs.appliquer_departs(world)
    pesee.noter(_livre.DEPARTS)
    _avancer_compteur_ticks(world)
    return total_transported[0]
