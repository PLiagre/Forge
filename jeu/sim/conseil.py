"""Le conseil d'une maison : des charges tenues par des personnes du monde, dont les compétences ajoutent aux points de qui
gouverne (MODELE.md, « La famille »).

`World.famille.conseils` : maison → {place: {"personne": id, "depuis": tick}}. Les places et leurs réserves sont les tables
`conseil` de `data/famille.toml`, les chiffres sa table `regles_du_conseil`. Qui ne peut plus siéger ne compte plus : les
lectures passent par `titulaires`, et `verifier_les_sieges` efface sa charge.

La vie et les gestes des siens (`sim.famille_vie`, `sim.gestes_de_la_famille`) se lisent dans les fonctions : ils lisent ce
module, comme les jauges.
"""
import sim.constants as _constantes
from sim import famille as _famille

_DECIMALES_DES_POINTS = 6  # assez pour ôter le bruit des flottants : 50 points réunis en paient 50


def arrondir_les_points(valeur) -> float:
    return round(valeur, _DECIMALES_DES_POINTS)


def peut_sieger(monde, maison, individu) -> bool:
    """Un majeur vivant des siens (`famille.des_siens`), ni son chef ni son régent, ou le chef majeur d'un de ses vassaux
    directs."""
    from sim.famille_vie import index_du_registre

    if individu is None or individu.mort is not None or individu.id in _famille.ecartes(monde):
        return False
    chef, majorite = _famille.chef_de(monde, maison), _famille.regles_de_la_famille()["ages"]["majorite"]
    if chef is None or _famille.age(individu, monde.ticks_ecoules) < majorite:
        return False
    if individu.maison == maison:
        return (individu.id not in (chef.id, _famille.gouvernant(monde, maison).id)
                and _famille.des_siens(_famille.famille_de(monde), maison, chef, individu))
    sien, fiche = _famille.chef_de(monde, individu.maison), index_du_registre(monde).get(individu.maison)
    return sien is not None and sien.id == individu.id and fiche is not None and fiche.suzerain == maison


def titulaires(monde, maison) -> dict:
    """place → la personne qui la tient aujourd'hui, dans l'ordre des données."""
    famille = _famille.famille_de(monde)
    places = None if famille is None else famille.conseils.get(maison)
    if not places:
        return {}
    tenues = ((place, famille.personnes.get(places[place]["personne"]))
              for place in _famille.regles_de_la_famille()["conseil"] if place in places)
    return {place: individu for place, individu in tenues if peut_sieger(monde, maison, individu)}


def reprise_dans_jours(monde, maison, place) -> int:
    """Les jours avant que la charge puisse se reprendre ou se redonner ; 0 quand elle le peut."""
    if place not in titulaires(monde, maison):
        return 0
    delai = _famille.regles_de_la_famille()["regles_du_conseil"]["jours_avant_de_reprendre"]
    depuis = _famille.famille_de(monde).conseils[maison][place]["depuis"]
    return max(0, delai - (monde.ticks_ecoules - depuis) * _constantes.TICK_DURATION_DAYS)


# ---------- Ce qu'un conseiller rapporte ----------

def rapporte(monde, individu, place, regles_jauges) -> float:
    """Les points qu'un conseiller ajoute chaque mois à la réserve de sa charge."""
    regles = _famille.regles_de_la_famille()
    reserve = regles_jauges.points[regles["conseil"][place]["reserve"]]
    competence = _famille.competences(individu, monde.ticks_ecoules, regles_jauges)[reserve["domaine"]]
    return arrondir_les_points(regles["regles_du_conseil"]["part"] * competence * reserve["par_point_de_competence_par_mois"])


def apports(monde, maison, regles_jauges) -> dict:
    """réserve → les points que le conseil lui ajoute chaque mois."""
    lus, fiches = {}, _famille.regles_de_la_famille()["conseil"]
    for place, individu in titulaires(monde, maison).items():
        reserve = fiches[place]["reserve"]
        lus[reserve] = lus.get(reserve, 0) + rapporte(monde, individu, place, regles_jauges)
    return lus


# ---------- Qui peut recevoir une charge ----------

def _occupees(monde, maisons=None) -> dict:
    """(maison, place) → l'identifiant de qui la tient, les nominations en attente comprises. `maisons` : les conseils à
    lire, tous par défaut."""
    from sim.gestes_de_la_famille import nominations_deposees

    maisons = _famille.famille_de(monde).conseils if maisons is None else maisons
    occupees = {(maison, place): individu.id for maison in maisons for place, individu in titulaires(monde, maison).items()}
    occupees.update(nominations_deposees(monde))
    return {charge: identifiant for charge, identifiant in occupees.items() if identifiant is not None}


def libres(monde, maison) -> list:
    """Ceux à qui la maison peut donner une charge : à portée, et assis nulle part."""
    from sim.gestes_de_la_famille import a_portee

    if _famille.chef_de(monde, maison) is None:
        return []
    # Qui peut siéger ici ne peut siéger nulle part ailleurs : le conseil de la maison suffit, les attentes comprises.
    assis = set(_occupees(monde, (maison,)).values())
    return [p for i, p in a_portee(monde, maison).items() if i not in assis and peut_sieger(monde, maison, p)]


def candidats(monde, maison, place, regles_jauges, disponibles=None) -> list:
    """Les meilleurs dans le domaine de la charge parmi ceux que le geste accepterait ; aucun tant qu'elle ne peut pas
    changer. `disponibles` : `libres`, à qui le lit déjà."""
    if reprise_dans_jours(monde, maison, place):
        return []
    regles = _famille.regles_de_la_famille()
    domaine = regles_jauges.points[regles["conseil"][place]["reserve"]]["domaine"]
    disponibles = libres(monde, maison) if disponibles is None else disponibles
    tries = sorted(disponibles, key=lambda p: (-_famille.competences(p, monde.ticks_ecoules, regles_jauges)[domaine],
                                               p.naissance, p.id))
    return tries[:regles["regles_du_conseil"]["candidats_au_plus"]]


# ---------- Le geste ----------

def refus(monde, maison, place, choisi) -> str | None:
    """Pourquoi la maison ne peut pas donner la charge à `choisi` (None : la reprendre), ou None."""
    from sim.famille_vie import index_du_registre

    famille = _famille.famille_de(monde)
    if not isinstance(maison, str) or maison not in index_du_registre(monde):
        return f"maison inconnue ou mal formée : {maison!r}"
    if famille is None or _famille.chef_de(monde, maison) is None:
        return f"maison sans chef : {maison}"
    regles = _famille.regles_de_la_famille()
    if not isinstance(place, str) or place not in regles["conseil"]:
        return f"place au conseil inconnue : {place!r} ({', '.join(regles['conseil'])})"
    charge = regles["conseil"][place]["nom"].lower()
    if choisi is None and (maison, place) not in _occupees(monde):
        return f"la charge de {charge} est déjà vide"
    jours = reprise_dans_jours(monde, maison, place)
    if jours:
        return f"la charge de {charge} ne se reprend ni ne se redonne que dans {jours} jour{'' if jours <= 1 else 's'}"
    if choisi is None:
        return None
    individu = famille.personnes.get(choisi) if isinstance(choisi, str) else None
    if individu is None:
        return f"personne inconnue : {choisi!r}"
    if individu.mort is not None:
        return f"{individu.nom} n'est plus de ce monde"
    if individu.id in _famille.ecartes(monde):
        ou = "est au cachot" if _famille.prisonnier(monde, individu.id) else "vit loin de la cour"
        return f"{individu.nom} {ou} : qui est écarté ne siège pas"
    if individu.id == _famille.chef_de(monde, maison).id:
        return f"{individu.nom} est le chef de la maison : il ne siège pas à son conseil"
    if _famille.age(individu, monde.ticks_ecoules) < regles["ages"]["majorite"]:
        return f"{individu.nom} n'a pas sa majorité"
    if individu.id == _famille.gouvernant(monde, maison).id:
        return f"{individu.nom} tient la régence : qui gouverne ne siège pas"
    if individu.id in _occupees(monde).values():
        return f"{individu.nom} siège déjà à un conseil"
    if individu.maison == maison and not _famille.des_siens(famille, maison, _famille.chef_de(monde, maison), individu):
        return f"{individu.nom} n'est ni du sang ni de l'alliance de la maison : un exilé ne siège pas chez son hôte"
    if not peut_sieger(monde, maison, individu):
        return f"{individu.nom} n'est pas à portée : ni de la maison, ni chef d'un de ses vassaux"
    from sim import gages
    return gages.refus_faute_de_gages(monde, maison, individu, place)


def nommer(monde, maison, place, choisi) -> None:
    """Au tick : sans effet si la charge ne peut plus changer ou si la personne ne peut plus siéger. Qui reçoit une charge
    quitte celle qu'elle tenait."""
    famille = _famille.famille_de(monde)
    if reprise_dans_jours(monde, maison, place):
        return
    avant = {p: individu.id for p, individu in titulaires(monde, maison).items()}
    if choisi is not None:
        if not peut_sieger(monde, maison, famille.personnes.get(choisi)):
            return
        quitter(famille, choisi)
    places = {p: tenue for p, tenue in famille.conseils.get(maison, {}).items() if p != place}
    if choisi is not None:
        places[place] = {"personne": choisi, "depuis": monde.ticks_ecoules}
    famille.conseils[maison] = places
    _s_en_souvenir(monde, maison, avant, place, choisi)


def _s_en_souvenir(monde, maison, avant, place, choisi) -> None:
    """Qui entre au conseil sait gré à qui gouverne de sa charge ; qui la perd par ce geste lui en veut. Changer de place
    au même conseil ne donne ni l'un ni l'autre."""
    from sim import cour

    gouvernant = _famille.gouvernant(monde, maison)
    if gouvernant is None:
        return
    if choisi is not None and choisi not in avant.values():
        cour.retenir(monde, choisi, gouvernant.id, cour.TITRE_DONNE)
    if avant.get(place) not in (None, choisi):
        cour.retenir(monde, avant[place], gouvernant.id, cour.CHARGE_REPRISE)


def quitter(famille, identifiant) -> None:
    """La personne laisse toute charge au conseil."""
    for maison, places in list(famille.conseils.items()):
        famille.conseils[maison] = {p: tenue for p, tenue in places.items() if tenue["personne"] != identifiant}


def verifier_les_sieges(monde, maison) -> None:
    """Efface les charges de qui ne peut plus siéger : devenu chef ou régent, parti, ou d'une maison qui n'est plus
    vassale."""
    famille = _famille.famille_de(monde)
    places = famille.conseils.get(maison)
    if places:
        famille.conseils[maison] = {p: tenue for p, tenue in places.items()
                                    if peut_sieger(monde, maison, famille.personnes.get(tenue["personne"]))}
