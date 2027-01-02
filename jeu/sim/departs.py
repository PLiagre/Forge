"""Départs vers un lieu mieux nourri, sur une photo après la migration de famine du tick."""

from collections import defaultdict
from math import floor
from operator import itemgetter

import sim.constants as _constantes
from sim import engine as _engine
from sim import flux as _flux
from sim import guerre as _guerre
from sim import peste as _peste
from sim.model import ecrire_report_de_depart, lire_stocks_des_paniers

# Une entrée de la photo : (rang, lieu, population, réserve en jours).
_RANG = itemgetter(0)
_RESERVE = itemgetter(3)


S4 = {'bourg': False, 'borne': 0, 'perte': 0.0, 'appel': False, 'tous': False, 'casernes': False, 'cause': 0, 'vendre': 0, 'tire': False, 'refuges': False, 'institutions': False, 'au_champ': False, 'premiere': 0, 'garde': False, 'retour': 0.0, 'arrivee': False, 'accueil': 0.0, 'neuves': False, 'lassitude': 0, 'reclame': False, 'capitale': 0, 'traits': None, 'champs': False}


def _vue_du_dehors(world, cid, reserve, ration):
    if reserve is None:
        return None
    cellule = world.cells[cid]
    nette = cellule.stocks.get(_constantes.MARCHANDISE_NOURRITURE, 0.0) - max(0.0, cellule.food_deficit_kg)
    return min(reserve, nette / (cellule.population * ration))


def _le_meilleur(entrees):
    """Plus forte réserve, puis plus petit rang ; None sans entrée."""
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
    """La photo des lieux habités : leurs entrées par cellule, le meilleur lieu et le bourg habité de chacune.

    Les paniers d'une cellule se lisent en un appel, une lecture par lieu ; la réserve d'un
    lieu habité est celle de `reserve_en_jours`, calculée sur place par les mêmes opérations.
    Un lieu vide n'y entre pas et ne garde aucun départ en attente.
    """
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    lire = lire_stocks_des_paniers
    lieux_par_cellule, premiers, bourgs = {}, {}, {}
    for cid, cell in world.cells.items():
        lieux = cell.lieux
        entrees = [(lieu.rang, lieu, population,
                    ((0 if stock < 0 else stock) - lieu.dette_alimentaire_kg) / (population * ration))
                   for lieu, stock in zip(lieux, lire(lieux, nourriture)) if (population := lieu.population) > 0]
        if len(entrees) < len(lieux):
            for lieu in lieux:
                if lieu.population <= 0 and lieu.depart_remainder:
                    ecrire_report_de_depart(lieu, 0.0)
        if entrees and S4['borne']:
            entrees = [(*e[:3], min(e[3], S4['borne'])) for e in entrees]
        if entrees and S4['tire'] and entrees[0][0] == 0:
            entrees[0] = (*entrees[0][:3], _vue_du_dehors(world, cid, entrees[0][3], ration))
        if entrees:
            lieux_par_cellule[cid] = entrees
            premiers[cid] = _le_meilleur(entrees)
            bourg = entrees[0] if entrees[0][0] == 0 else next(
                (entree for entree in entrees if entree[0] == 0), None)
            if bourg is not None:
                bourgs[cid] = bourg
    return lieux_par_cellule, premiers, bourgs


def _fermer_le_bourg(cid, lieux_par_cellule, premiers, bourgs):
    """Retire de la photo le bourg d'une place assiégée : il ne part ni ne reçoit, et aucun départ n'y attend."""
    bourg = bourgs.pop(cid, None)
    if bourg is None:
        return
    if bourg[1].depart_remainder:
        ecrire_report_de_depart(bourg[1], 0.0)
    ouverts = [entree for entree in lieux_par_cellule[cid] if entree is not bourg]
    if ouverts:
        lieux_par_cellule[cid], premiers[cid] = ouverts, _le_meilleur(ouverts)
    else:
        del lieux_par_cellule[cid], premiers[cid]


def appliquer_departs(world) -> int:
    """Déplace des foyers entiers ; ni nourriture, ni dette, ni faim ne suivent.

    Le taux et le plafond sont annuels (`jeu/data/departs.toml`), lus une fois
    par appel et ramenés à la durée du tick ; la fraction de foyer non partie
    reste au report du lieu, qui ne s'écrit que s'il change.
    """
    ration = ration_journaliere()
    if S4['perte']:
        from sim.model import retirer_des_paniers
        nom = _constantes.MARCHANDISE_NOURRITURE
        for cell in world.cells.values():
            pertes = [max(0.0, l.stocks.get(nom, 0.0) - 365 * ration * l.population) * S4['perte'] / 365 for l in cell.lieux]
            if any(pertes):
                retirer_des_paniers(cell.lieux, nom, pertes)
                cell.stocks[nom] = sum(l.stocks.get(nom, 0.0) for l in cell.lieux)
    with _constantes.une_lecture_des_departs():
        taux_annuel = _constantes.taux_annuel_de_depart()
        plafond_annuel = _constantes.plafond_annuel_de_depart()
    annee_en_ticks = _constantes.CALENDAR_DAYS_PER_YEAR / _constantes.TICK_DURATION_DAYS
    foyer = _constantes.TAILLE_FOYER
    lieux_par_cellule, premiers, bourgs = _photographier(world, ration)
    for cid in _guerre.places_assiegees(world):
        _fermer_le_bourg(cid, lieux_par_cellule, premiers, bourgs)
    # Dans une province fermée contre la peste, on ne part que d'un lieu à l'autre de la province.
    closes = _peste.provinces_fermees(world)

    # Le bourg voisin le mieux nourri, puis le plus petit cell_id.
    voisins = {}
    reserves_voisins = {}
    reserves_des_bourgs = {cid: _RESERVE(bourg) for cid, bourg in bourgs.items()}
    for a, b, _ in _engine._topologie(world)['terrestres']:
        if closes and (a in closes or b in closes):
            continue
        for cid, voisin in ((a, b), (b, a)):
            reserve = reserves_des_bourgs.get(voisin) if not S4['tire'] else _vue_du_dehors(world, voisin, reserves_des_bourgs.get(voisin), ration)
            if reserve is None:
                continue
            actuelle = reserves_voisins.get(cid)
            if actuelle is None or reserve > actuelle or (
                    reserve == actuelle and voisin < voisins[cid]):
                voisins[cid] = voisin
                reserves_voisins[cid] = reserve

    hier, demande = getattr(world, '_s4_demande', {}), defaultdict(float)
    photo = {}
    deltas_lieux, deltas_cellules = defaultdict(int), defaultdict(int)
    total = 0
    # Les départs de chaque lieu (registre des modificateurs) : sa part, multipliée
    # par son facteur, jamais plus que tous ses habitants.
    modifies = (getattr(world, 'facteurs_du_tick', None) or {}).get('departs')
    partis, arrives = defaultdict(int), defaultdict(int)
    ecart_de_depart = _constantes.ECART_DE_DEPART_JOURS
    for cid, entrees in lieux_par_cellule.items():
        premier = premiers[cid]
        meilleure = reserve_du_premier = _RESERVE(premier)
        voisin = voisins.get(cid)
        if voisin is not None and reserves_voisins[cid] > meilleure:
            meilleure = reserves_voisins[cid]
        # Si même la meilleure destination ne dépasse pas le lieu le moins
        # nourri, aucun habitant de cette cellule ne peut partir sur cette photo.
        if not meilleure > min(map(_RESERVE, entrees)) + ecart_de_depart:
            # La raison de partir disparue, aucun départ n'attend.
            for entree in entrees:
                lieu = entree[1]
                if lieu.depart_remainder:
                    ecrire_report_de_depart(lieu, 0.0)
            continue
        bourg_voisin = bourgs.get(voisin)
        if S4['arrivee'] and bourg_voisin is not None:
            la_bas = lieux_par_cellule[voisin]
            bourg_voisin = max(la_bas, key=lambda e: (-1 if not e[1].population else max(0.0, e[1].stocks.get(_constantes.MARCHANDISE_NOURRITURE, 0.0)) / e[1].population, -e[0]))
        reserve_voisine = reserves_voisins.get(cid)
        # Les destinations et les effectifs restent ceux de la photo.
        for entree in entrees:
            rang, lieu, population, reserve = entree
            if S4['bourg'] and (rang == 0 or S4['tous'] or S4['champs']) and not lieu.duree_faim_ticks:
                cellule = world.cells[cid]
                nette = cellule.stocks.get(_constantes.MARCHANDISE_NOURRITURE, 0.0) - max(0.0, cellule.food_deficit_kg)
                commune = nette / (cellule.population * ration)
                if rang and S4['champs']:
                    au_bourg = next(l for l in cellule.lieux if l.rang == 0)
                    commune = min(commune, 0.0 if not au_bourg.population or cid in _guerre.places_assiegees(world) else
                                  au_bourg.stocks.get(_constantes.MARCHANDISE_NOURRITURE, 0.0) / (au_bourg.population * ration))
                reserve = max(reserve, min(S4['borne'], commune))
            seuil = reserve + ecart_de_depart
            # Aucun autre lieu de la cellule n'est mieux nourri que le premier : lui ne part qu'au-dehors.
            if reserve_du_premier > seuil:
                cible_id, cible = cid, premier
            elif bourg_voisin is not None and reserve_voisine > seuil:
                cible_id, cible = voisin, bourg_voisin
            else:
                if lieu.depart_remainder:
                    ecrire_report_de_depart(lieu, 0.0)
                continue
            rang_arrivee, lieu_arrivee, population_arrivee, reserve_arrivee = cible
            if cible_id != cid:
                reserve_arrivee = reserve_voisine
            ecart = reserve_arrivee - reserve
            tranches = floor(ecart / ecart_de_depart)
            part = min(taux_annuel * tranches, plafond_annuel) / annee_en_ticks
            if modifies:
                part = min(1.0, part * modifies.get((cid, rang), 1.0))
            if S4['accueil']:
                ou = (cible_id, rang_arrivee)
                demande[ou] += population * part
                place = population_arrivee * S4['accueil'] / annee_en_ticks
                if hier.get(ou, 0.0) > place:
                    part *= place / hier[ou]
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

    world._s4_demande = demande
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
