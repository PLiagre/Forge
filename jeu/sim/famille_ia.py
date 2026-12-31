"""Ce que l'IA fait des siens : une fois par mois, au jour de chaque maison suivie, confier un enfant à un meilleur maître
que le parent qui l'élève. Par les intentions du joueur, jamais pour la maison du joueur, un geste par maison au plus.
"""
from sim import famille as _famille
from sim import famille_vie as _vie
from sim import gestes_de_la_famille as _gestes
from sim.capitales import cle_du_registre

REGLE_DU_MEILLEUR_MAITRE = "un_maitre_meilleur_que_le_parent"


def _somme(monde, individu) -> int:
    """Ce que vaut un maître : la somme de ses compétences."""
    return sum(_famille.competences(individu, monde.ticks_ecoules, _vie.regles_des_jauges()).values())


def _sans_tuteur(monde, enfant) -> float:
    """Ce que l'enfant gagnerait sans tuteur : la somme du parent qui l'élève ; élevé par personne, ses talents ne
    bougent pas, et ce sont eux qu'un maître doit dépasser."""
    parent = _vie.eleveur(_famille.famille_de(monde), enfant)
    return sum(enfant.talents) if parent is None else _somme(monde, parent)


def _proposition(monde, maison) -> tuple | None:
    """`(intention, raison)` pour l'enfant sans tuteur qui y gagne le plus, ou None."""
    tick, regles = monde.ticks_ecoules, _famille.regles_de_la_famille()
    enfants = [p for p in _famille.vivants(monde, maison) if p.tuteur is None
               and regles["education"]["des"] <= _famille.age(p, tick) < regles["ages"]["majorite"]]
    if not enfants:
        return None
    maitres = _gestes.tuteurs_possibles(monde, maison, _vie.regles_des_jauges())
    meilleur = None
    for enfant in sorted(enfants, key=lambda p: (p.naissance, p.id)):
        maitre = next((p for p, _eleves in maitres if p.id != enfant.id), None)
        if maitre is None:
            continue
        parent = _sans_tuteur(monde, enfant)
        gain = _somme(monde, maitre) - parent
        if gain > 0 and (meilleur is None or gain > meilleur[0]):
            meilleur = gain, enfant, maitre, parent
    if meilleur is None:
        return None
    _gain, enfant, maitre, parent = meilleur
    return ({"type": _gestes.CONFIER_L_EDUCATION, "maison": maison, "personne": enfant.id, "tuteur": maitre.id},
            {"regle": REGLE_DU_MEILLEUR_MAITRE, "tuteur": _somme(monde, maitre), "parent": parent})


def decider(monde, maisons, joueur, pleine=True) -> list:
    """Les gestes de la maisonnée du jour. `maisons` : la vue des maisons de l'IA, qui donne la forme de leurs gestes au
    relevé ; `joueur` : la maison choisie ou None ; `pleine` : la fenêtre des flux est remplie, avant quoi rien ne se
    décide."""
    famille = _famille.famille_de(monde)
    if famille is None or not pleine:
        return []
    fiches = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}
    gestes = []
    for fiche in _vie.fiches_du_jour(monde):
        if fiche.id == joueur or fiche.id not in famille.suivies:
            continue
        trouve = _proposition(monde, fiche.id)
        if trouve is not None:
            intention, raison = trouve
            gestes.append({"maison": dict(fiches.get(fiche.id) or {"sorte": fiche.sorte, "id": fiche.id}),
                           "intention": intention, "raison": raison})
    return gestes
