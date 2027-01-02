"""Départs vers un lieu mieux nourri, sur une photo après la migration de famine du tick."""

from collections import defaultdict
from math import floor, fsum, inf
from operator import itemgetter, mul

import sim.constants as _constantes
from sim import engine as _engine
from sim import flux as _flux
from sim import guerre as _guerre
from sim import peste as _peste
from sim.model import ecrire_report_de_depart, lire_stocks_des_paniers

# Une entrée de la photo : (rang, lieu, population, réserve propre en jours). Une entrée pesée,
# destination d'un départ, porte au rang 3 ce qui attire vers elle.
_RANG = itemgetter(0)
_POPULATION = itemgetter(2)
_RESERVE = itemgetter(3)


def _le_meilleur(entrees):
    """La plus forte valeur au rang 3 de l'entrée, puis le plus petit rang ; None sans entrée."""
    if not entrees:
        return None
    if len(entrees) == 1:
        return entrees[0]
    # Les réserves se lisent sans boucle Python : la première plus forte est celle que rend `max`.
    reserves = list(map(_RESERVE, entrees))
    reserve = max(reserves)
    if reserves.count(reserve) == 1:
        return entrees[reserves.index(reserve)]
    return min((entree for entree in entrees if _RESERVE(entree) == reserve), key=_RANG)


def ration_journaliere() -> float:
    """La nourriture d'un habitant pour un jour, en kg."""
    return (_constantes.consommation_kg_par_habitant_par_tick(_constantes.MARCHANDISE_NOURRITURE)
            / _constantes.TICK_DURATION_DAYS)


def reserve_en_jours(population, nourriture_kg, dette_kg, ration_jour) -> float:
    """Les jours que la nourriture d'un lieu habité, moins sa dette, nourrit ses habitants.

    Un stock négatif ou absent (-1) compte pour rien ; une dette plus lourde que le stock rend
    une réserve négative. La même lecture sert au mieux-vivre et au service."""
    if nourriture_kg < 0:
        nourriture_kg = 0
    return (nourriture_kg - dette_kg) / (population * ration_jour)


def _photographier(world, ration):
    """La photo des lieux habités : leurs entrées par cellule, et le bourg habité de chacune.

    Les paniers d'une cellule se lisent en un appel, une lecture par lieu ; la réserve d'un
    lieu habité est celle de `reserve_en_jours`, calculée sur place par les mêmes opérations.
    Un lieu vide n'y entre pas et ne garde aucun départ en attente.
    """
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    lire = lire_stocks_des_paniers
    lieux_par_cellule, bourgs = {}, {}
    for cid, cell in world.cells.items():
        lieux = cell.lieux
        entrees = [(lieu.rang, lieu, population,
                    ((0 if stock < 0 else stock) - lieu.dette_alimentaire_kg) / (population * ration))
                   for lieu, stock in zip(lieux, lire(lieux, nourriture)) if (population := lieu.population) > 0]
        if len(entrees) < len(lieux):
            for lieu in lieux:
                if lieu.population <= 0 and lieu.depart_remainder:
                    ecrire_report_de_depart(lieu, 0.0)
        if entrees:
            lieux_par_cellule[cid] = entrees
            bourg = entrees[0] if entrees[0][0] == 0 else next(
                (entree for entree in entrees if entree[0] == 0), None)
            if bourg is not None:
                bourgs[cid] = bourg
    return lieux_par_cellule, bourgs


def _fermer_le_bourg(cid, lieux_par_cellule, bourgs):
    """Retire de la photo le bourg d'une place assiégée : il ne part ni ne reçoit, et aucun départ n'y attend."""
    bourg = bourgs.pop(cid, None)
    if bourg is None:
        return
    if bourg[1].depart_remainder:
        ecrire_report_de_depart(bourg[1], 0.0)
    ouverts = [entree for entree in lieux_par_cellule[cid] if entree is not bourg]
    if ouverts:
        lieux_par_cellule[cid] = ouverts
    else:
        del lieux_par_cellule[cid]


def _reserve_ensemble(entrees):
    """La réserve des lieux photographiés d'une cellule pris ensemble, dettes déduites, en jours.

    C'est leur nourriture moins leurs dettes, rapportée à la ration de leurs habitants : la
    moyenne de leurs réserves pondérée par les habitants.
    """
    habitants = list(map(_POPULATION, entrees))
    return sum(map(mul, habitants, map(_RESERVE, entrees))) / sum(habitants)


def _peser_le_bourg(bourg, entrees, abondance):
    """L'entrée du bourg comme destination : au rang 3, la plus petite de sa réserve et de celle de sa cellule.

    Son grain est aussi celui de ses champs. Rien ne compte au-delà de `abondance` jours.
    """
    rang, lieu, population, attrait = bourg
    # La cellule prise ensemble n'a jamais moins que son lieu le moins pourvu.
    if attrait > min(map(_RESERVE, entrees)):
        ensemble = _reserve_ensemble(entrees)
        if attrait > ensemble:
            attrait = ensemble
    return rang, lieu, population, abondance if attrait > abondance else attrait


def _le_premier(entrees, bourg_pese, abondance):
    """Le lieu de la cellule qui attire le plus : le bourg pour son attrait, un champ pour sa réserve."""
    if bourg_pese is not None:
        entrees = [bourg_pese if entree[0] == 0 else entree for entree in entrees]
    premier = _le_meilleur(entrees)
    if _RESERVE(premier) > abondance:
        # Au-delà de l'abondance, tous se valent : le plus petit rang l'emporte.
        rang, lieu, population, _ = min([entree for entree in entrees if _RESERVE(entree) >= abondance], key=_RANG)
        premier = (rang, lieu, population, abondance)
    return premier


def appliquer_departs(world) -> int:
    """Déplace des foyers entiers ; ni nourriture, ni dette, ni faim ne suivent.

    On part d'un lieu vers un lieu dont l'attrait dépasse de plus de `ECART_DE_DEPART_JOURS`
    ce qui retient chez soi : sa réserve, ou sans faim l'appui du grain de sa cellule
    (`_reserve_ensemble`). Ni l'un ni l'autre ne compte au-delà de l'abondance.
    Le taux, le plafond et l'accueil sont annuels (`jeu/data/departs.toml`), lus
    une fois par appel et ramenés à la durée du tick. Deux temps, sur la même
    photo : chaque lieu qui part choisit sa destination et sa part du jour ; puis,
    quand les départs vers une destination dépassent ce qu'elle accueille ce
    jour, ils sont tous réduits dans le même rapport. La fraction de foyer non
    partie reste au report du lieu, qui ne s'écrit que s'il change.
    """
    ration = ration_journaliere()
    with _constantes.une_lecture_des_departs():
        taux_annuel = _constantes.taux_annuel_de_depart()
        plafond_annuel = _constantes.plafond_annuel_de_depart()
        accueil_annuel = _constantes.accueil_annuel_de_depart()
        abondance = _constantes.abondance_jours()
    annee_en_ticks = _constantes.CALENDAR_DAYS_PER_YEAR / _constantes.TICK_DURATION_DAYS
    foyer = _constantes.TAILLE_FOYER
    lieux_par_cellule, bourgs = _photographier(world, ration)
    for cid in _guerre.places_assiegees(world):
        _fermer_le_bourg(cid, lieux_par_cellule, bourgs)
    peses = {cid: _peser_le_bourg(bourg, lieux_par_cellule[cid], abondance) for cid, bourg in bourgs.items()}
    # Dans une province fermée contre la peste, on ne part que d'un lieu à l'autre de la province.
    closes = _peste.provinces_fermees(world)

    # Le bourg voisin qui attire le plus, puis le plus petit cell_id.
    voisins = {}
    reserves_voisins = {}
    reserves_des_bourgs = {cid: _RESERVE(bourg) for cid, bourg in peses.items()}
    for a, b, _ in _engine._topologie(world)['terrestres']:
        if closes and (a in closes or b in closes):
            continue
        for cid, voisin in ((a, b), (b, a)):
            reserve = reserves_des_bourgs.get(voisin)
            if reserve is None:
                continue
            actuelle = reserves_voisins.get(cid)
            if actuelle is None or reserve > actuelle or (
                    reserve == actuelle and voisin < voisins[cid]):
                voisins[cid] = voisin
                reserves_voisins[cid] = reserve

    photo = {}
    deltas_lieux, deltas_cellules = defaultdict(int), defaultdict(int)
    total = 0
    # Les départs de chaque lieu (registre des modificateurs) : sa part, multipliée
    # par son facteur, jamais plus que tous ses habitants.
    modifies = (getattr(world, 'facteurs_du_tick', None) or {}).get('departs')
    partis, arrives = defaultdict(int), defaultdict(int)
    # Les lieux qui partiraient ce jour, et par destination : ses habitants, puis ce que chaque cellule
    # lui destine, sans les reports. La clé `id` du lieu d'arrivée ne sert qu'à les réunir.
    envies, demandes = [], {}
    ecart_de_depart = _constantes.ECART_DE_DEPART_JOURS
    for cid, entrees in lieux_par_cellule.items():
        # Rien ne retient moins que la plus petite réserve propre, rien n'attire plus que la
        # plus grande : si ni la cellule ni le bourg voisin ne la dépassent, personne ne part.
        reserves = list(map(_RESERVE, entrees))
        voisin = voisins.get(cid)
        reserve_voisine = reserves_voisins.get(cid)
        meilleure = max(reserves)
        if voisin is not None and reserve_voisine > meilleure:
            meilleure = reserve_voisine
        if not meilleure > min(reserves) + ecart_de_depart:
            # La raison de partir disparue, aucun départ n'attend.
            for entree in entrees:
                lieu = entree[1]
                if lieu.depart_remainder:
                    ecrire_report_de_depart(lieu, 0.0)
            continue
        premier = _le_premier(entrees, peses.get(cid), abondance)
        reserve_du_premier = meilleure = _RESERVE(premier)
        bourg_voisin = peses.get(voisin)
        if voisin is not None and reserve_voisine > meilleure:
            meilleure = reserve_voisine
        # Sans faim, le bourg compte sur la réserve de sa cellule, et un champ sur ce que le bourg
        # peut lui rendre : la plus petite de celle-ci et de la sienne. Sans bourg, aucun appui.
        moyenne = rendu = -inf
        bourg = bourgs.get(cid)
        if bourg is not None:
            moyenne = _reserve_ensemble(entrees)
            rendu = _RESERVE(bourg)
            if rendu > moyenne:
                rendu = moyenne
        vers_le_premier = vers_le_voisin = 0.0
        # Les destinations et les effectifs restent ceux de la photo.
        for entree in entrees:
            rang, lieu, population, reserve = entree
            seuil = reserve + ecart_de_depart
            # Un lieu que sa seule réserve retient déjà n'a pas d'appui à compter.
            if meilleure > seuil:
                appui = rendu if rang else moyenne
                retenue = appui if appui > reserve and not lieu.duree_faim_ticks > 0 else reserve
                if retenue > abondance:
                    retenue = abondance
                seuil = retenue + ecart_de_depart
            # Aucun lieu n'attire plus qu'il ne retient les siens : le premier de la cellule ne part qu'au-dehors.
            if reserve_du_premier > seuil:
                cible_id, cible = cid, premier
            elif bourg_voisin is not None and reserve_voisine > seuil:
                cible_id, cible = voisin, bourg_voisin
            else:
                if lieu.depart_remainder:
                    ecrire_report_de_depart(lieu, 0.0)
                continue
            attrait_arrivee = _RESERVE(cible)
            ecart = attrait_arrivee - retenue
            tranches = floor(ecart / ecart_de_depart)
            part = min(taux_annuel * tranches, plafond_annuel) / annee_en_ticks
            if modifies:
                part = min(1.0, part * modifies.get((cid, rang), 1.0))
            envies.append((entree, cid, part, cible_id, cible))
            if cible is premier:
                vers_le_premier += population * part
            else:
                vers_le_voisin += population * part
        for cible, voulus in ((premier, vers_le_premier), (bourg_voisin, vers_le_voisin)):
            if voulus:
                demandes.setdefault(id(cible[1]), [_POPULATION(cible)]).append(voulus)

    # Une destination plus demandée qu'elle ne peut loger réduit chacun de ses départs dans le même
    # rapport ; `fsum` rend la somme indépendante de l'ordre des lieux.
    reduits = {}
    for destination, (habitants, *voulus) in demandes.items():
        place = habitants * accueil_annuel / annee_en_ticks
        somme = fsum(voulus)
        if somme > place:
            reduits[destination] = place / somme

    for (rang, lieu, population, _), cid, part, cible_id, (rang_arrivee, lieu_arrivee, population_arrivee, _) in envies:
        if reduits:
            part *= reduits.get(id(lieu_arrivee), 1.0)
        # Les foyers entiers partent ; la fraction attend au report, sans
        # jamais faire partir plus de foyers que le lieu n'en compte.
        report = lieu.depart_remainder
        brut = report + population * part
        if brut < foyer:
            # Pas encore un foyer entier : tout attend.
            if brut != report:
                ecrire_report_de_depart(lieu, brut)
            continue
        partants = floor(brut / foyer) * foyer
        if partants > population:
            partants = population // foyer * foyer
            brut = float(partants)
        reste = brut - partants
        if reste != report:
            ecrire_report_de_depart(lieu, reste)
        if not partants:
            continue
        cle = (cid, rang)
        destination = (cible_id, rang_arrivee)
        partis[cle] += partants
        arrives[destination] += partants
        photo[cle] = (lieu, population)
        photo[destination] = (lieu_arrivee, population_arrivee)
        deltas_lieux[cle] -= partants
        deltas_lieux[destination] += partants
        if cible_id != cid:
            deltas_cellules[cid] -= partants
            deltas_cellules[cible_id] += partants
        total += partants

    for cle, delta in deltas_lieux.items():
        lieu, population = photo[cle]
        lieu.population = population + delta
    # Les métiers suivent le solde extérieur une seule fois par cellule.
    for cid in sorted(deltas_cellules):
        delta = deltas_cellules[cid]
        if delta > 0:
            _engine._ajouter_par_les_foyers(world.cells[cid], delta)
        elif delta < 0:
            _engine._retirer_par_les_foyers(world.cells[cid], -delta)
    _flux.noter_personnes(world, partis, arrives)
    return total
