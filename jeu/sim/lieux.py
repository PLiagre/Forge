"""Découpage de la surface cellulaire en lieux, recalculé à la demande."""

import dataclasses
import math
import sys
from itertools import repeat
from operator import attrgetter, itemgetter, sub

import sim.constants as _constantes
from sim.model import (
    _NoBadSpatialField, autres_marchandises, contenus_des_paniers, copier_panier,
    creer_etat_de_lieu, lire_habitants_par_metier, ne_porte_que, remplacer_panier,
    lire_stock_marchandise, ecrire_stock_marchandise,
    lieux_deja_accordes,
)


# Clé de tri des lieux d'une cellule, sans appel Python par lieu.
par_rang = attrgetter("rang")

# Les lectures de `partager`, sans appel Python par poids.
_QUOTIENT = itemgetter(0)
_RESTE = itemgetter(1)
_FLOTTANT_SEUL = frozenset({float})


class LieuxInvalides(ValueError):
    """Une surface ou la règle de découpage empêche de former les lieux."""


class LieuInconnu(LieuxInvalides):
    """Un couple bien formé ne désigne aucun lieu du monde."""


@dataclasses.dataclass(frozen=True)
class Lieu(_NoBadSpatialField):
    cell_id: int
    rang: int
    surface_km2: float

    @property
    def est_bourg(self) -> bool:
        """Le premier lieu est le bourg de la cellule."""
        return self.rang == 0


def surfaces_des_lieux(cell_id, surface_km2) -> tuple:
    """Découpe une surface sans perdre de kilomètres carrés.

    Le découpage ne dépend que de la surface et de `SURFACE_KM2_PAR_LIEU`, relue
    à chaque appel : un découpage valide se garde avec eux pour clé, à leur type
    près ; un refus se refait et se lève à chaque appel.
    """
    surface_par_lieu = _constantes.SURFACE_KM2_PAR_LIEU
    if (type(cell_id) is int and type(surface_km2) in (int, float)
            and type(surface_par_lieu) in (int, float)):
        cle = (cell_id, type(surface_km2), surface_km2, type(surface_par_lieu), surface_par_lieu)
        surfaces = _DECOUPAGES.get(cle)
        if surfaces is None:
            surfaces = _decouper(cell_id, surface_km2, surface_par_lieu)
            if len(_DECOUPAGES) >= _DECOUPAGES_GARDES:
                _DECOUPAGES.clear()
            _DECOUPAGES[cle] = surfaces
        return surfaces
    return _decouper(cell_id, surface_km2, surface_par_lieu)


# Les découpages déjà faits, bornés : au-delà, la table repart de zéro.
_DECOUPAGES: dict = {}
_DECOUPAGES_GARDES = 1 << 14


def _decouper(cell_id, surface_km2, surface_par_lieu) -> tuple:
    """Le découpage, ou le refus qui nomme la cellule."""
    if (
        isinstance(surface_par_lieu, bool)
        or not isinstance(surface_par_lieu, (int, float))
        or not math.isfinite(surface_par_lieu)
        or surface_par_lieu < 1
    ):
        raise LieuxInvalides(f"cell_id {cell_id} : SURFACE_KM2_PAR_LIEU invalide")
    if (
        isinstance(surface_km2, bool)
        or not isinstance(surface_km2, (int, float))
        or not math.isfinite(surface_km2)
        or surface_km2 <= 0
    ):
        raise LieuxInvalides(f"cell_id {cell_id} : surface_km2 absente ou invalide")

    nombre = max(1, math.floor(surface_km2 / surface_par_lieu))
    surface_autres = math.floor(surface_km2 / nombre)
    surface_bourg = surface_km2 - (nombre - 1) * surface_autres
    return (surface_bourg,) + (surface_autres,) * (nombre - 1)


def parts_par_surface(quantite, surfaces, surface_km2) -> list:
    """`quantite × surface / surface_km2` de chaque rang : hors du bourg, `_decouper` rend une seule surface."""
    parts = [quantite * surfaces[0] / surface_km2]
    if len(surfaces) > 1:
        parts += [quantite * surfaces[1] / surface_km2] * (len(surfaces) - 1)
    return parts


def lieux_de_cellule(cell_id, surface_km2) -> tuple:
    """Construit la vue des lieux depuis leurs surfaces dérivées."""
    return tuple(Lieu(cell_id, rang, surface)
                 for rang, surface in enumerate(surfaces_des_lieux(cell_id, surface_km2)))


def lieux_par_cellule(surfaces) -> dict:
    """Rend les lieux de chaque cellule, dans l'ordre de leur clé."""
    return {cell_id: lieux_de_cellule(cell_id, surfaces[cell_id]) for cell_id in sorted(surfaces)}


def lieux_depuis_monde(world) -> dict:
    """Lit seulement la surface des cellules du monde."""
    return lieux_par_cellule({
        cell_id: getattr(cellule, "area_km2", None)
        for cell_id, cellule in world.cells.items()
    })


# L'exposant du plus grand multiplicateur flottant des poids : au-delà, ou si un produit déborde,
# le calcul repasse par les rapports d'entiers.
_EXPOSANT_D_ECHELLE_MAX = sys.float_info.max_exp - sys.float_info.mant_dig


# Combien de fois l'écart entre un total et la somme de ses poids tient entre deux fractions de poids,
# pour que leur ordre soit celui des restes exacts : chaque part se déplace au plus d'un écart, il en faut deux.
_MARGE_D_ECART = 4.0


def _parts_voisines(total, poids):
    """Les parts du plus fort reste d'un total qui est, à un arrondi près, la somme de ses poids ; None s'il faut les calculer.

    C'est le partage de chaque jour : ce qui reste d'un panier après le repas se range sur les restes de ses lieux.
    L'écart entre le total et la somme exacte des poids (`math.fsum` en rend le signe et la grandeur) déplace la part
    exacte de chaque poids d'au plus cet écart. Quand les fractions des poids sont séparées entre elles, et de 0 et
    de 1, par plus que cela, la part entière et l'ordre des restes se lisent sur les poids eux-mêmes. À fraction
    égale, le plus lourd a le plus grand reste si le total dépasse la somme, le plus léger s'il lui manque, et le
    rang départage deux poids égaux. Un poids entier passe alors juste sous son entier : son reste est voisin de 1.
    """
    if not any(poids):
        return None
    ecart = -math.fsum([*poids, -total])
    marge = _MARGE_D_ECART * abs(ecart)
    if marge >= 1.0:
        # Deux fractions ne sont jamais si loin l'une de l'autre.
        return None
    parts = list(map(int, poids))
    fractions = list(map(sub, poids, parts))
    if ecart:
        bornes = sorted({0.0, 1.0, *fractions})
        if not min(map(sub, bornes[1:], bornes)) > marge:
            return None
        if ecart < 0:
            for rang, fraction in enumerate(fractions):
                if not fraction and parts[rang]:
                    parts[rang] -= 1
                    fractions[rang] = 1.0
    unités = max(0, min(len(parts), int(total) - sum(parts)))
    if unités:
        ordre = range(len(parts))
        if ecart:
            ordre = sorted(ordre, key=poids.__getitem__, reverse=ecart > 0)
        for rang in sorted(ordre, key=fractions.__getitem__, reverse=True)[:unités]:
            parts[rang] += 1
    return parts


def _poids_exacts_flottants(poids):
    """Les poids flottants en entiers sur un dénominateur commun ; None s'il déborde.

    Un flottant non nul d'exposant e (`math.frexp`) est un multiple de 2^(e - mant_dig) : multiplié
    par 2^(mant_dig - e_min), où e_min est l'exposant du plus petit poids non nul, chaque poids
    devient un flottant exact et entier tant qu'il ne déborde pas. Ce dénominateur commun est un
    multiple, puissance de deux, de celui des rapports d'entiers : tous les entiers en sont
    multipliés par la même puissance de deux, ce qui laisse les parts et l'ordre des restes de
    `partager` inchangés. Les boucles restent dans `map`, sans appel Python par poids.
    """
    plus_petit = min(filter(None, poids), default=0.0)
    if not plus_petit:
        return list(map(int, poids))
    exposant = sys.float_info.mant_dig - math.frexp(plus_petit)[1]
    if exposant > _EXPOSANT_D_ECHELLE_MAX:
        return None
    echelle = math.ldexp(1.0, exposant)
    produits = list(map(echelle.__mul__, poids))
    if not all(map(math.isfinite, produits)):
        return None
    return list(map(int, produits))


def _parts_exactes(total, poids, raccourci, poids_exacts=None):
    """Les parts entières du plus fort reste, par l'arithmétique exacte des rapports d'entiers.

    `poids_exacts` : les poids déjà portés en entiers sur un dénominateur commun (`_poids_exacts_flottants`).
    """
    if poids_exacts is None:
        # Les flottants sont des rapports d'entiers à dénominateur puissance
        # de deux : un dénominateur commun rend les restes exacts, sans arrondi.
        rapports = [poids.as_integer_ratio() for poids in poids]
        dénominateur = max([rapport[1] for rapport in rapports], default=1)
        poids_exacts = [numérateur * (dénominateur // diviseur) for numérateur, diviseur in rapports]
    somme = sum(poids_exacts)
    if somme <= 0:
        raise LieuxInvalides("somme des poids nulle")
    numérateur_total, diviseur_total = total.as_integer_ratio()
    diviseur = diviseur_total * somme
    divisions = list(map(divmod, map(numérateur_total.__mul__, poids_exacts), repeat(diviseur)))
    parts = list(map(_QUOTIENT, divisions))
    unités = max(0, min(len(parts), math.floor(total) - sum(parts)))
    if unités:
        if raccourci:
            # Le tri stable conserve le rang croissant en cas de reste égal.
            restes = list(map(_RESTE, divisions))
            ordre = sorted(range(len(parts)), key=restes.__getitem__, reverse=True)
        else:
            ordre = sorted(range(len(parts)), key=lambda rang: (-divisions[rang][1], rang))
        for rang in ordre[:unités]:
            parts[rang] += 1
    return parts


def _refuser_les_poids(total, poids):
    """Refuse un total ou un poids absent, négatif, booléen ou non fini."""
    for valeur in [total, *poids]:
        if isinstance(valeur, float):
            invalide = not math.isfinite(valeur) or valeur < 0
        else:
            invalide = isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 0
        if invalide:
            raise LieuxInvalides("total ou poids absent, négatif, booléen ou non fini")


# Les sortes de poids mêlées, et le plus grand entier que tout flottant porte exactement, avec ceux d'avant.
_FLOTTANTS_ET_ENTIERS = {float, int}
_ENTIER_EXACT_MAX = 1 << sys.float_info.mant_dig


def partager(total, poids, *, raccourci=True) -> list:
    """Plus fort reste ; les fractions de kilogramme restent au rang zéro.

    Un total et des poids tous flottants (le type exact, ou des entiers qui s'y portent exactement) se jugent et se portent sur un
    dénominateur commun sans boucle Python (`_poids_exacts_flottants`), ou se lisent sur les
    poids quand leur somme est déjà le total (`_parts_voisines`) : les parts sont celles du
    chemin général, au bit près. `raccourci=False` ne prend que le chemin général.
    """
    poids = list(poids)
    exacts = parts = None
    sortes = set(map(type, poids))
    if type(total) is float and sortes == _FLOTTANTS_ET_ENTIERS and max(poids) <= _ENTIER_EXACT_MAX:
        # Les parts des champs sont entières, celle du bourg ne l'est pas : un entier se porte exactement en flottant.
        poids, sortes = list(map(float, poids)), _FLOTTANT_SEUL
    if type(total) is float and sortes <= _FLOTTANT_SEUL:
        if (not 0.0 <= total < math.inf or not all(map(math.isfinite, poids))
                or (poids and min(poids) < 0.0)):
            raise LieuxInvalides("total ou poids absent, négatif, booléen ou non fini")
        if raccourci:
            parts = _parts_voisines(total, poids)
            if parts is None:
                exacts = _poids_exacts_flottants(poids)
    else:
        _refuser_les_poids(total, poids)
    if parts is None:
        parts = _parts_exactes(total, poids, raccourci, exacts)
    parts[0] = total - sum(parts[1:])
    if parts[0] < 0:
        raise LieuxInvalides("reste négatif au rang zéro")
    return parts


def parts_sans_repartage(total, parts) -> list | None:
    """Reconnaît le résultat de partager quand les champs ont des parts entières, sans refaire ses divisions entières.

    Le bourg tient alors le reste. Il le tient encore si le total manque la somme des parts d'un arrondi, tant
    que la fraction du bourg est loin de 0 et de 1 : c'est la garde de `_parts_voisines`.
    """
    entiers = []
    for part in parts[1:]:
        entier = int(part)
        if entier != part:
            return None
        entiers.append(entier)
    autres = sum(entiers)
    ecart = math.fsum((parts[0], autres, -total))
    if ecart:
        fraction = parts[0] % 1
        if not min(fraction, 1 - fraction) > _MARGE_D_ECART * abs(ecart):
            return None
    return [total - autres, *entiers]


def partager_si_necessaire(cellule, total, contenus):
    """Conserve les parts alignées ; ne recalcule que les sommes différentes."""
    if sum(contenus) == total:
        return contenus
    if type(total) is float and type(contenus[0]) is float:
        parts = parts_sans_repartage(total, contenus)
        if parts is not None:
            return parts
    poids = contenus if any(contenus) else surfaces_des_lieux(cellule.cell_id, cellule.area_km2)
    return partager(total, poids)


def amorcer_lieux(cellule) -> list:
    """Loge les non-paysans au bourg ; partage paysans et paniers par surface."""
    surfaces = surfaces_des_lieux(cellule.cell_id, cellule.area_km2)
    metiers = lire_habitants_par_metier(cellule)
    paysans = cellule.population if metiers == -1 else metiers.get(_constantes.METIER_PAYSANS, 0)
    populations = partager(paysans, surfaces)
    populations[0] += cellule.population - paysans
    paniers = {nom: partager(total, surfaces) for nom, total in copier_panier(cellule).items()}
    return [creer_etat_de_lieu(rang, population, {nom: parts[rang] for nom, parts in paniers.items()})
            for rang, population in enumerate(populations)]


def repartir_sur_les_lieux(cellule, *, raccourci=True) -> None:
    """Aligne habitants et paniers à proportion de leur contenu actuel."""
    if not cellule.lieux:
        return
    if len(cellule.lieux) == 1:
        cellule.lieux[0].population = cellule.population
        remplacer_panier(cellule.lieux[0], copier_panier(cellule))
        return
    lieux = sorted(cellule.lieux, key=par_rang)
    if raccourci and lieux_deja_accordes(cellule, lieux):
        return
    populations = partager_si_necessaire(cellule, cellule.population, [lieu.population for lieu in lieux])
    paniers = {nom: partager_si_necessaire(cellule, total, contenus_des_paniers(lieux, nom))
               for nom, total in copier_panier(cellule).items()}
    for rang, lieu in enumerate(lieux):
        lieu.population = populations[rang]
        remplacer_panier(lieu, {nom: parts[rang] for nom, parts in paniers.items()})

def lieu_du_monde(world, cell_id, rang) -> Lieu:
    """Retrouve un lieu par son couple, en ne découpant que sa cellule.

    Pure et en lecture seule. La forme est jugée avant la recherche : un
    booléen n'est jamais pris pour un numéro. Un rang négatif est refusé
    avant l'indexation.
    """
    if (
        isinstance(cell_id, bool)
        or not isinstance(cell_id, int)
        or isinstance(rang, bool)
        or not isinstance(rang, int)
    ):
        raise LieuxInvalides(
            f"couple mal formé : cell_id={cell_id!r}, rang={rang!r}"
        )
    if cell_id not in world.cells:
        raise LieuInconnu(
            f"lieu inconnu : cell_id={cell_id!r}, rang={rang!r}"
        )
    cellule = world.cells[cell_id]
    lieux = lieux_de_cellule(cell_id, getattr(cellule, "area_km2", None))
    if rang < 0 or rang >= len(lieux):
        raise LieuInconnu(
            f"lieu inconnu : cell_id={cell_id!r}, rang={rang!r}"
        )
    return lieux[rang]


def accorder_marchandise(cellule, marchandise) -> None:
    """Fabrication et extraction : accord ciblé à proportion du contenu."""
    total = lire_stock_marchandise(cellule, marchandise)
    if not cellule.lieux or total < 0:
        return
    lieux = sorted(cellule.lieux, key=par_rang)
    parts = partager_si_necessaire(cellule, total, contenus_des_paniers(lieux, marchandise))
    for lieu, part in zip(lieux, parts):
        ecrire_stock_marchandise(lieu, marchandise, part)


def corriger_residu_au_bourg(cellule, marchandise) -> None:
    """Corrige la soustraction flottante sans repondérer les lieux."""
    lieux = sorted(cellule.lieux, key=par_rang)
    total = lire_stock_marchandise(cellule, marchandise)
    autres = sum(contenus_des_paniers(lieux[1:], marchandise))
    ecrire_stock_marchandise(lieux[0], marchandise, total - autres)


def accorder_fabrication(cellule) -> None:
    """Clôt le maillon de fabrication sans redistribuer la nourriture."""
    if not cellule.lieux or ne_porte_que(cellule, _constantes.MARCHANDISE_NOURRITURE):
        return
    for nom in autres_marchandises(cellule, _constantes.MARCHANDISE_NOURRITURE):
        accorder_marchandise(cellule, nom)
