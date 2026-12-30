"""Le capitaine : les ordres que l'IA donne dans une bataille (`sim/bataille.py`).

Pur, déterministe, sans aléa, et il ne lit que ce que la bataille sert. Le camp
nettement le plus fort, sinon l'assaillant, attaque ; l'autre tient et tire. Les
tireurs s'avancent à portée puis se retirent derrière la ligne ; les piétons
avancent en ligne et chargent de près ; la seconde ligne prend de flanc un ennemi
engagé ; les cavaliers vont aux tireurs, aux flancs et aux fuyards, jamais sur des
piques arrêtées de front. Les seuils sont dans `[capitaine]` de `data/bataille.toml`.
Devant une place, c'est `sim/capitaine_d_assaut.py` qui décide.

Il ne mène que les troupes auxquelles le joueur n'a rien ordonné, et ne redonne
pas un ordre identique à l'ordre en cours.
"""
import math

from sim.bataille import (AVANCER, CAVALIERS, CHARGER, JOUEUR, PIETONS, ROLES, SE_REPLIER, TENIR, TIREURS, TIRER, Ordre)
from sim.capitaine_d_assaut import ordres_d_assaut

# Le capitaine vise à tant de mètres près : en deçà, son ordre ne change pas.
_MAILLE_M = 20.0
# La charge de flanc se prépare à tant de mètres du flanc de la cible, un peu en arrière de sa face.
_PRISE_DE_FLANC_M = 45.0
_EN_ARRIERE_M = 20.0
# Ce que vaut, pour le choix d'une cible, chaque mètre qui la rapproche d'un bout de sa ligne.
_BOUT_DE_LIGNE = 2.0
# La part de la portée où les tireurs s'arrêtent.
_PART_DE_PORTEE = 0.85
# Chaque troupe amie qui vise déjà un ennemi l'éloigne d'autant aux yeux des piétons.
_PAR_ASSAILLANT_M = 25.0
# Les proies des cavaliers, la première d'abord.
_LEUR_CAVALERIE, _UN_TIREUR_OU_UN_FLANC, _UN_FUYARD = range(len(("cavalerie", "tireur ou flanc", "fuyard")))
# Aux piétons, des tireurs comptent comme s'ils étaient de tant de mètres plus loin.
_DETOUR_DES_TIREURS_M = 80.0
# Une troupe qui n'est pas de front : le cosinus au-delà duquel on est devant elle.
_DEVANT = 0.5
_MOITIE = 0.5


def _distance(a, b) -> float:
    return math.sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y))


def _de_front(t, cible) -> bool:
    """Vrai si `t` est devant la cible : une charge y trouverait sa face."""
    dx, dy = t.x - cible.x, t.y - cible.y
    return dx * cible.fx + dy * cible.fy > _DEVANT * math.sqrt(dx * dx + dy * dy)


class _Plan:
    """Les ordres d'un camp en train de se décider."""

    def __init__(self, bataille, camp):
        self.bataille, self.camp = bataille, camp
        self.sens = -1.0 if camp else 1.0
        self.demi_l = bataille.champ.largeur_m * _MOITIE
        self.demi_p = bataille.champ.profondeur_m * _MOITIE
        self.ordres, self.ennemis, self.vises = [], [], {}

    def donner(self, t, ordre, x=None, y=None, cible=None):
        """Inscrit l'ordre s'il change quelque chose à ce que la troupe fait."""
        if x is not None:
            x = max(-self.demi_l, min(self.demi_l, round(x / _MAILLE_M) * _MAILLE_M))
            y = max(-self.demi_p, min(self.demi_p, round(y / _MAILLE_M) * _MAILLE_M))
        if t.ordre == ordre and t.ocible == cible and (x is None or (t.ox == x and t.oy == y)):
            return
        self.ordres.append(Ordre(t.identifiant, ordre, x, y, cible=cible))


def ordres_du_capitaine(bataille, camp) -> list:
    """Les ordres que le capitaine du camp `camp` (0 ou 1) donne à ses troupes à ce pas."""
    if bataille.assaut is not None:
        return ordres_d_assaut(bataille, camp)
    regles = bataille.regles.capitaine
    du_joueur = {ligne["troupe"] for ligne in bataille.ordres[bataille.lus:] if ligne["de"] == JOUEUR}
    siennes, adverses, ennemis = [], [], []
    force = force_adverse = depart = 0
    for t in bataille.troupes:
        if t.camp == camp:
            depart += t.hommes_au_depart
            if t.en_ordre:
                force += t.hommes
                siennes.append(t)
        elif t.en_champ and (t.melee or t.ordre != SE_REPLIER):
            # On ne poursuit pas qui se retire en ordre.
            adverses.append(t)
            if t.en_ordre:
                ennemis.append(t)
        if t.camp != camp and t.en_ordre:
            force_adverse += t.hommes
    miennes = [t for t in siennes if not t.du_joueur and t.identifiant not in du_joueur]
    if not miennes:
        return []
    plan = _Plan(bataille, camp)
    perdus = 1.0 - sum(t.hommes for t in bataille.troupes if t.camp == camp) / depart
    avantage = regles["avantage_pour_attaquer"]
    assaillant = bataille.camps[camp].role == ROLES[0]
    attaque = force >= avantage * force_adverse or (assaillant and force_adverse < avantage * force)
    # Le repli ordonné ne se reprend pas : une troupe ralliée suit les autres.
    if (any(t.ordre == SE_REPLIER for t in miennes)
            or force < regles["repli_sous_la_part"] * force_adverse and perdus > regles["repli_si_pertes_depuis"]):
        for t in miennes:
            plan.donner(t, SE_REPLIER)
        return plan.ordres
    plan.ennemis = ennemis
    for t in siennes:
        if t.ordre == CHARGER:
            plan.vises[t.ocible] = plan.vises.get(t.ocible, 0) + 1
    ligne = [t for t in siennes if t.arme == PIETONS and not t.reserve]
    front = sum(plan.sens * t.y for t in ligne) / len(ligne) if ligne else None
    if not ennemis:
        # Plus personne en ordre à joindre : la cavalerie court les fuyards, les autres s'arrêtent.
        for t in miennes:
            if t.arme == CAVALIERS:
                _cavaliers(plan, t, adverses, front, attaque, True)
            else:
                plan.donner(t, TENIR)
        return plan.ordres
    engages = [e for e in ennemis if e.melee]
    # La bataille est engagée : les deux lignes de piétons sont proches, ou la mêlée a commencé. Les deux
    # camps le jugent sur les mêmes couples.
    engagee = not ligne or bool(engages) or any(
        _distance(t, e) < regles["cavaliers_attendent_a_m"] for t in ligne for e in ennemis if e.arme == PIETONS)
    for t in miennes:
        proche = min(ennemis, key=lambda e: (_distance(t, e), e.identifiant))
        distance = _distance(t, proche)
        if t.melee:
            continue
        if t.arme == TIREURS:
            _tireurs(plan, t, proche, distance, front, attaque)
        elif t.arme == CAVALIERS:
            _cavaliers(plan, t, adverses, front, attaque, engagee)
        else:
            _pietons(plan, t, front, engages, attaque)
    return plan.ordres


def _tireurs(plan, t, proche, distance, front, attaque):
    regles = plan.bataille.regles
    r = regles.capitaine
    portee = regles.tir["portee_m"]
    contre = distance - t.demi_profondeur - proche.demi_profondeur
    if front is not None and (contre < r["tireurs_reculent_a_m"] or t.traits <= 0) and proche.arme != TIREURS:
        arriere = front - r["tireurs_derriere_m"]
        if plan.sens * t.y > arriere + _MAILLE_M:
            plan.donner(t, AVANCER, t.x, plan.sens * arriere)
        elif t.ordre != AVANCER and t.traits > 0:
            plan.donner(t, TIRER)
        return
    if t.traits <= 0:
        return
    # On vise d'abord qui n'est pas couvert par des pavois : les piétons et les cavaliers à portée.
    proies = [(_distance(t, e), e.identifiant) for e in plan.ennemis if e.arme != TIREURS]
    proie = min(proies, default=None)
    if proie is not None and proie[0] <= portee * (r["tireurs_attaquent_a"] if attaque else 1.0):
        plan.donner(t, TIRER, cible=proie[1])
    elif proie is not None and attaque and proie[0] <= portee:
        # Qui attaque s'approche avec sa ligne : de loin, ses traits ne valent pas ceux qu'il reçoit.
        visee = plan.bataille.troupes[proie[1]]
        plan.donner(t, AVANCER, visee.x, visee.y)
    elif attaque or distance <= portee * _PART_DE_PORTEE:
        plan.donner(t, TIRER)
    else:
        plan.donner(t, TENIR)


def _pietons(plan, t, front, engages, attaque):
    r = plan.bataille.regles.capitaine
    # L'ennemi d'en face : le plus proche, l'écart de travers compté deux fois, les tireurs en dernier.
    devant = [e for e in plan.ennemis if plan.sens * (e.y - t.y) > -_MAILLE_M] or plan.ennemis
    proche = min(devant, key=lambda e: (
        _distance(t, e) + abs(e.x - t.x) + (_DETOUR_DES_TIREURS_M if e.arme == TIREURS else 0.0)
        + _PAR_ASSAILLANT_M * (plan.vises.get(e.identifiant, 0) - (t.ocible == e.identifiant)), e.identifiant))
    distance = _distance(t, proche)
    contre = distance - t.demi_profondeur - proche.demi_profondeur
    if t.reserve and engages:
        # Le bout de la ligne engagée le plus proche : c'est là qu'un flanc s'offre.
        milieu = sum(e.x for e in plan.ennemis) / len(plan.ennemis)
        cible = min(engages, key=lambda e: (_distance(t, e) - _BOUT_DE_LIGNE * abs(e.x - milieu), e.identifiant))
        if _distance(t, cible) < r["reserve_a_m"]:
            _prendre_de_flanc(plan, t, cible, cible.x - milieu)
            return
    if any(e.arme == CAVALIERS and e.ordre == CHARGER and _de_front(e, t)
           and _distance(t, e) < r["cavaliers_attendent_a_m"] for e in plan.ennemis):
        plan.donner(t, TENIR)
        return
    seuil = r["ligne_de_charge_m"] if proche.arme == PIETONS else r["ligne_de_charge_m"] * _MOITIE
    if t.reserve:
        # La seconde ligne ne charge de face que ce qui a percé jusqu'à elle.
        seuil *= _MOITIE
    if contre <= seuil:
        if front is None or plan.sens * t.y - front <= r["rattrapage_de_la_ligne_m"] or contre < _MAILLE_M:
            if t.ocible != proche.identifiant:
                plan.vises[proche.identifiant] = plan.vises.get(proche.identifiant, 0) + 1
            plan.donner(t, CHARGER, cible=proche.identifiant)
        return
    if t.reserve:
        # La seconde ligne marche avec la première, à sa distance, sans la dépasser.
        ecart = plan.bataille.regles.troupes["seconde_ligne_m"]
        arriere = front - ecart if front is not None else plan.sens * t.y
        if arriere > plan.sens * t.y + _MAILLE_M:
            plan.donner(t, AVANCER, t.x, plan.sens * arriere)
        return
    if not attaque:
        plan.donner(t, TENIR)
        return
    if plan.sens * (proche.y - t.y) < seuil:
        # La ligne est à sa hauteur ou l'a dépassé : on va le chercher.
        plan.donner(t, CHARGER, cible=proche.identifiant)
        return
    # En avant, en se rapprochant de travers de l'ennemi à mesure qu'il approche.
    pas = r["ligne_de_charge_m"]
    # La ligne avance d'un pas devant sa moyenne : les retardataires rattrapent, personne n'attaque seul.
    but = min(front + pas, plan.sens * proche.y)
    if plan.sens * t.y > but + _MAILLE_M:
        plan.donner(t, TENIR)
        return
    # On ne se déporte que vers un ennemi que son front ne couvre pas.
    travers = proche.x - t.x
    travers = max(0.0, abs(travers) - t.demi_front - proche.demi_front) * (1.0 if travers > 0 else -1.0)
    plan.donner(t, AVANCER, t.x + travers * min(1.0, pas / distance), plan.sens * but)


def _prendre_de_flanc(plan, t, cible, dehors=None):
    """Charge la cible si l'on n'est plus devant elle, sinon gagne d'abord son flanc : celui du côté `dehors`
    (un écart en x vers le bout de la ligne), sinon le plus proche."""
    if not _de_front(t, cible):
        plan.donner(t, CHARGER, cible=cible.identifiant)
        return
    droite = (t.x - cible.x) * cible.fy - (t.y - cible.y) * cible.fx
    if dehors:
        droite = dehors * cible.fy
    ecart = (cible.demi_front + _PRISE_DE_FLANC_M) * (1.0 if droite >= 0 else -1.0)
    plan.donner(t, AVANCER, cible.x + cible.fy * ecart - cible.fx * _EN_ARRIERE_M,
                cible.y - cible.fx * ecart - cible.fy * _EN_ARRIERE_M)


def _cavaliers(plan, t, adverses, front, attaque, engagee):
    r = plan.bataille.regles.capitaine
    if t.ordre == CHARGER and t.ocible is not None:
        visee = plan.bataille.troupes[t.ocible]
        if visee.en_champ and not (visee.arme == PIETONS and not visee.en_deroute and not visee.melee
                                   and _de_front(t, visee)):
            return
    portee = r["charge_des_cavaliers_m"]
    # Dans la boue les chevaux n'ont pas d'élan : ils ne vont qu'aux fuyards et aux ennemis déjà engagés.
    boue = plan.bataille.champ.sol == "boue"
    choix = []
    for e in adverses:
        distance = _distance(t, e)
        if distance > portee:
            continue
        if e.en_deroute:
            if engagee:
                choix.append((_UN_FUYARD, distance, e.identifiant, e))
        elif e.arme == CAVALIERS:
            # La cavalerie adverse d'abord : la sienne garde les ailes et les tireurs.
            if (engagee or distance < r["cavaliers_attendent_a_m"]) and not boue:
                choix.append((_LEUR_CAVALERIE, distance, e.identifiant, e))
        elif not engagee or (boue and not e.melee):
            continue
        elif e.arme == TIREURS:
            # Des tireurs sous les piques des leurs ne sont pas une proie.
            if not any(p.arme == PIETONS and _distance(p, e) < r["abri_des_tireurs_m"] for p in plan.ennemis):
                choix.append((_UN_TIREUR_OU_UN_FLANC, distance, e.identifiant, e))
        elif e.melee or not _de_front(t, e):
            choix.append((_UN_TIREUR_OU_UN_FLANC, distance, e.identifiant, e))
    if choix:
        cible = min(choix)[-1]
        if cible.arme == PIETONS and cible.melee and _de_front(t, cible):
            _prendre_de_flanc(plan, t, cible)
        else:
            plan.donner(t, CHARGER, cible=cible.identifiant)
        return
    if attaque and front is not None:
        if front > plan.sens * t.y + _MAILLE_M:
            plan.donner(t, AVANCER, t.x, plan.sens * front)
            return
    # Sans proie ni ligne à suivre, ils attendent à l'aile.
    if t.ordre != TENIR:
        plan.donner(t, TENIR)
