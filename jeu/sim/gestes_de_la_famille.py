"""Les gestes d'une maison envers les siens : confier l'éducation d'un enfant.

`verifier` juge une intention sans rien écrire : le dépôt, l'écran et l'IA la jugent à l'identique. Un geste redonné pour
le même enfant avant le tick remplace celui qui attend. Il s'applique au tick suivant, sans lire le registre.
"""
from dataclasses import dataclass, replace

from sim import famille as _famille
from sim.raisons import index_des_maisons

CONFIER_L_EDUCATION = "confier_l_education"

CHAMPS = {
    # `tuteur` : la personne qui élèvera l'enfant, ou null pour le rendre à ses parents.
    CONFIER_L_EDUCATION: ("type", "maison", "personne", "tuteur"),
}


@dataclass(frozen=True)
class ConfierLEducation:
    maison: str
    personne: str
    tuteur: str | None

    def appliquer(self, monde):
        """Sans effet si, depuis le dépôt, l'enfant ou le tuteur est mort ou l'enfant devenu majeur."""
        famille, majorite = _famille.famille_de(monde), _famille.regles_de_la_famille()["ages"]["majorite"]
        enfant, tuteur = famille.personnes.get(self.personne), famille.personnes.get(self.tuteur)
        if (enfant is None or enfant.mort is not None or _famille.age(enfant, monde.ticks_ecoules) >= majorite
                or (self.tuteur is not None and (tuteur is None or tuteur.mort is not None))):
            return
        _famille.ecrire(famille, replace(enfant, tuteur=self.tuteur))


def _deposes(monde) -> dict:
    """enfant → le tuteur que les gestes en attente lui donneront."""
    return {i.personne: i.tuteur for i in monde.intentions_en_attente if isinstance(i, ConfierLEducation)}


def _confies(monde) -> dict:
    """enfant vivant → son tuteur, les gestes en attente compris."""
    famille = _famille.famille_de(monde)
    confies = {p.id: p.tuteur for ids in famille.membres.values() for p in (famille.personnes[i] for i in ids)
               if p.tuteur is not None}
    return confies | _deposes(monde)


def _a_portee(monde, maison) -> dict:
    """id → personne qui peut élever un enfant de la maison : ses majeurs, et les chefs majeurs de ses vassaux directs."""
    tick, majorite = monde.ticks_ecoules, _famille.regles_de_la_famille()["ages"]["majorite"]
    chefs = (_famille.chef_de(monde, m.id) for m in monde.maisons if m.suzerain == maison)
    return {p.id: p for p in (*_famille.vivants(monde, maison), *(c for c in chefs if c is not None))
            if p.mort is None and _famille.age(p, tick) >= majorite}


def tuteurs_possibles(monde, maison, regles_jauges) -> list:
    """`[(personne, élèves)]` de ceux à qui la maison peut confier un enfant de plus, les plus compétents d'abord."""
    if _famille.chef_de(monde, maison) is None:
        return []
    au_plus = _famille.regles_de_la_famille()["education"]["eleves_au_plus"]
    eleves = list(_confies(monde).values())
    libres = [p for p in _a_portee(monde, maison).values() if eleves.count(p.id) < au_plus]
    libres.sort(key=lambda p: (-sum(_famille.competences(p, monde.ticks_ecoules, regles_jauges).values()), p.naissance, p.id))
    return [(p, eleves.count(p.id)) for p in libres]


def _refus(monde, maison, identifiant, choisi) -> str | None:
    famille = _famille.famille_de(monde)
    if not isinstance(maison, str) or maison not in index_des_maisons(monde):
        return f"maison inconnue ou mal formée : {maison!r}"
    if famille is None or _famille.chef_de(monde, maison) is None:
        return f"maison sans chef : {maison}"
    regles, tick = _famille.regles_de_la_famille(), monde.ticks_ecoules
    majorite = regles["ages"]["majorite"]
    enfant = famille.personnes.get(identifiant) if isinstance(identifiant, str) else None
    if enfant is None or enfant.maison != maison or enfant.mort is not None:
        return "cette personne n'est pas un enfant de la maison"
    if _famille.age(enfant, tick) >= majorite:
        return f"{enfant.nom} a déjà sa majorité"
    confies = _confies(monde)
    if choisi is None:
        return f"{enfant.nom} est déjà élevé par les siens" if confies.get(identifiant) is None else None
    tuteur = famille.personnes.get(choisi) if isinstance(choisi, str) else None
    if tuteur is None:
        return f"tuteur inconnu : {choisi!r}"
    if tuteur.mort is not None:
        return f"{tuteur.nom} n'est plus de ce monde"
    if _famille.age(tuteur, tick) < majorite:
        return f"{tuteur.nom} est lui-même mineur"
    if tuteur.id not in _a_portee(monde, maison):
        return f"{tuteur.nom} n'est pas à portée : ni de la maison, ni chef d'un de ses vassaux"
    if confies.get(identifiant) == tuteur.id:
        return f"{tuteur.nom} élève déjà {enfant.nom}"
    au_plus = regles["education"]["eleves_au_plus"]
    if sum(t == tuteur.id for enfant_confie, t in confies.items() if enfant_confie != identifiant) >= au_plus:
        return f"{tuteur.nom} élève déjà {au_plus} enfants"
    return None


def verifier(monde, intention) -> tuple:
    """`(refus, geste)` d'une intention de la maisonnée, ses champs déjà lus."""
    maison, personne, tuteur = intention["maison"], intention["personne"], intention["tuteur"]
    refus = _refus(monde, maison, personne, tuteur)
    return refus, None if refus is not None else ConfierLEducation(maison, personne, tuteur)


def deposer(monde, intention) -> tuple:
    """`(refus, geste)` : le geste jugé, puis mis en attente s'il n'est pas refusé."""
    refus, geste = verifier(monde, intention)
    if refus is not None:
        return refus, None
    for rang, precedent in enumerate(monde.intentions_en_attente):
        if isinstance(precedent, ConfierLEducation) and precedent.personne == geste.personne:
            monde.intentions_en_attente[rang] = geste
            return None, geste
    monde.intentions_en_attente.append(geste)
    return None, geste
