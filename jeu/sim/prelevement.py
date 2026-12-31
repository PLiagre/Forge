"""La récolte du maître voyage vers son grenier ; aucun aléa supplémentaire."""

from array import array

import sim.constants as constantes
from sim import flux, modificateurs, vassalite
from sim.model import ecrire_stock_marchandise, lire_stock_marchandise, retirer_des_paniers


class GroupeArrivee:
    """Une charge dense par maison et un facteur de perte commun au groupe."""
    __slots__ = ("facteur", "total", "charges")

    def __init__(self, nombre):
        self.facteur = 1.0
        self.total = 0.0
        self.charges = [0.0] * nombre

    def __eq__(self, autre):
        """Deux groupes sont égaux si leurs charges et pertes sont identiques."""
        if not isinstance(autre, GroupeArrivee):
            return NotImplemented
        return (self.facteur == autre.facteur
                and self.total == autre.total
                and self.charges == autre.charges)


def charges_en_route(monde):
    """Charges courantes, triées par arrivée puis maison, sans arrondi."""
    noms = monde.routes_des_lieux.noms
    return [[nom, arrivee, kg * groupe.facteur]
            for arrivee, groupe in sorted(monde.convois.items())
            for nom, kg in sorted(zip(noms, groupe.charges)) if kg]


def _livrer_secours(monde, charges):
    """Le grain rejoint le lieu destinataire et sa cellule, quel que soit son maître."""
    nourriture = constantes.MARCHANDISE_NOURRITURE
    for (cid, rang), kg in charges.items():
        cellule = monde.cells[cid]
        lieu = cellule.lieux[rang]
        ecrire_stock_marchandise(lieu, nourriture,
                                lire_stock_marchandise(lieu, nourriture) + kg)
        ecrire_stock_marchandise(cellule, nourriture,
                                lire_stock_marchandise(cellule, nourriture) + kg)


def prelever(monde, recoltes) -> None:
    """Perd en route, livre les arrivées, puis retire la part de la récolte."""
    routes = getattr(monde, "routes_des_lieux", None)
    if not routes:
        return
    jour = flux.jour_courant(monde)
    perte = constantes.PERTE_CONVOI_PAR_JOUR
    garde = 1.0 - perte
    if jour is not None:
        charges_flux = monde.flux.en_route
        en_route = [charge * garde for charge in charges_flux]
        mange = list(jour.mange)
    # Accumulateur local : aucune garde ni écriture array dans la boucle des lieux.
    preleve = [0.0] * len(routes.noms)
    lire = lire_stock_marchandise
    ecrire = ecrire_stock_marchandise
    retirer = retirer_des_paniers
    nourriture = constantes.MARCHANDISE_NOURRITURE
    tick = monde.ticks_ecoules
    if monde.secours:
        for charges in monde.secours.values():
            for cle, kg in charges.items():
                reste = kg * garde
                monde.mange_convois_kg += kg - reste
                if jour is not None:
                    cid, rang = cle
                    indice = routes.par_cellule[cid][0][rang]
                    mange[indice] += kg - reste
                charges[cle] = reste
        arrives_secours = monde.secours.pop(tick, None)
        if arrives_secours and getattr(monde, "armees", None):
            # Le secours qui arrive au bourg d'une place assiégée attend le lendemain.
            from sim import guerre
            arrives_secours = guerre.retenir_les_secours(monde, arrives_secours)
        if arrives_secours:
            _livrer_secours(monde, arrives_secours)
    convois = monde.convois
    # Groupe d'arrivée : facteur commun, total courant, charges nominales par maître.
    for groupe in convois.values():
        total = groupe.total
        reste = total * garde
        monde.mange_convois_kg += total - reste
        groupe.facteur *= garde
        groupe.total = reste
    arrives = convois.pop(tick, None)
    if arrives:
        facteur = arrives.facteur
        dus = monde.dus_des_vassaux.par_indice
        part_due = constantes.PART_DUE_AU_SUZERAIN
        # Ce que chaque vassal rend de la coutume, d'après ce que son suzerain exige et ce qu'il lui refuse.
        rendus = vassalite.facteurs(monde, vassalite.DUS)
        for i, (nom, kg) in enumerate(zip(routes.noms, arrives.charges)):
            if kg:
                panier = monde.greniers[nom]
                entree = kg * facteur
                if jour is not None:
                    en_route[i] -= entree
                route_due = dus[i] if dus else None
                du = 0.0 if route_due is None else entree * part_due * rendus.get(nom, 1.0)
                if du:
                    indice, jours = route_due
                    entree -= du
                    arrivee = tick + jours
                    groupe = convois.get(arrivee)
                    if groupe is None:
                        groupe = convois[arrivee] = GroupeArrivee(len(routes.noms))
                    groupe.charges[indice] += du / groupe.facteur
                    groupe.total += du
                    if jour is not None:
                        jour.du[i] += du
                        en_route[indice] += du
                if jour is not None:
                    jour.recu[i] += entree
                panier[nourriture] = panier.get(nourriture, 0.0) + entree
    taux = [monde.parts[nom] for nom in routes.noms]
    # Le prélèvement de chaque lieu (registre des modificateurs) : la part de son
    # maître multipliée par son facteur, jamais plus que sa récolte.
    modifies = (getattr(monde, 'facteurs_du_tick', None) or {}).get('prelevement')
    touchees = modificateurs.cellules_touchees(modifies)
    groupes = [None] * (routes.jours_max + 1)
    charges = [None] * len(groupes)
    facteurs = [1.0] * len(groupes)
    ajouts = [0.0] * len(groupes)
    for cid, (indices, durees) in routes.par_cellule.items():
        recolte = recoltes.get(cid)
        if recolte is None:
            continue
        cellule = monde.cells[cid]
        lieux = cellule.lieux
        retire = 0.0
        # Les kilos retirés de chaque lieu, ôtés de leurs paniers en un appel après la boucle.
        # Un lieu sans route (indice négatif) ne donne rien.
        retraits = [taux[indice] * produit if indice >= 0 else 0.0 for indice, produit in zip(indices, recolte)]
        if cid in touchees:
            retraits = [min(produit, kg * modifies.get((cid, rang), 1.0)) if indices[rang] >= 0 else 0.0
                        for rang, (kg, produit) in enumerate(zip(retraits, recolte))]
        for indice, kg, jours in zip(indices, retraits, durees):
            if not kg:
                continue
            retire += kg
            preleve[indice] += kg
            charge = charges[jours]
            if charge is None:
                arrivee = tick + jours
                groupe = convois.get(arrivee)
                if groupe is None:
                    groupe = convois[arrivee] = GroupeArrivee(len(taux))
                groupes[jours] = groupe
                charge = charges[jours] = groupe.charges
                facteurs[jours] = groupe.facteur
            ajouts[jours] += kg
            # Une arrivée reçoit des départs d'âges différents : défaire son facteur.
            charge[indice] += kg / facteurs[jours]
        retirer(lieux, nourriture, retraits)
        if retire:
            ecrire(cellule, nourriture, lire(cellule, nourriture) - retire)
    # Un seul ajout au total de chaque groupe, plutôt qu'une écriture par lieu.
    for jours, groupe in enumerate(groupes):
        if groupe is not None:
            groupe.total += ajouts[jours]

    if jour is not None:
        # Une seule boucle par maison ; les listes évitent les écritures array par lieu.
        for i, kg in enumerate(preleve):
            preleve[i] += jour.preleve[i]
            en_route[i] += kg
            mange[i] += charges_flux[i] * perte
        jour.preleve = array('d', preleve)
        monde.flux.en_route = array('d', en_route)
        jour.mange = array('d', mange)
        jour.taux = taux
        jour.recoltes = recoltes
