"""Les gestes d'une intrigue : la commencer, l'abandonner, rappeler un homme, répondre à celle qu'on a découverte.

`verifier` juge une intention sans rien écrire : le dépôt, l'écran et l'IA la jugent à l'identique. Chaque geste s'applique au
tick suivant (`sim.intrigue`) ; celui qui ne tient plus ce jour-là ne change rien.
"""
from dataclasses import dataclass

from sim import intrigue as _intrigue

MENER_UNE_INTRIGUE, CESSER_UNE_INTRIGUE = "mener_une_intrigue", "cesser_une_intrigue"
RAPPELER_UN_HOMME, REPONDRE_A_UNE_INTRIGUE = "rappeler_un_homme", "repondre_a_une_intrigue"

CHAMPS = {
    # `sorte` : une sorte de `data/intrigue.toml` ; `sujet` : la cellule voulue, une maison, une personne, ou null pour
    # placer un homme.
    MENER_UNE_INTRIGUE: ("type", "maison", "sorte", "cible", "sujet"),
    CESSER_UNE_INTRIGUE: ("type", "maison"),
    RAPPELER_UN_HOMME: ("type", "maison", "cible"),
    # `reponse` : une réponse de `intrigue.REPONSES`.
    REPONDRE_A_UNE_INTRIGUE: ("type", "maison", "coupable", "reponse"),
}
_DEJA = "votre ordre est déjà parti"


@dataclass(frozen=True)
class MenerUneIntrigue:
    maison: str
    sorte: str
    cible: str
    sujet: int | str | None

    def points(self) -> dict:
        """réserve → les points qu'elle prendra."""
        return {"sceau": _intrigue.charger_regles().sortes[self.sorte].sceau}

    def appliquer(self, monde):
        _intrigue.commencer(monde, self.maison, self.sorte, self.cible, self.sujet)


@dataclass(frozen=True)
class CesserUneIntrigue:
    maison: str

    def appliquer(self, monde):
        _intrigue.abandonner(monde, self.maison)


@dataclass(frozen=True)
class RappelerUnHomme:
    maison: str
    cible: str

    def appliquer(self, monde):
        _intrigue.rappeler(monde, self.maison, self.cible)


@dataclass(frozen=True)
class RepondreAUneIntrigue:
    maison: str
    coupable: str
    reponse: str

    def points(self) -> dict:
        return points_d_une_reponse(self.reponse)

    def appliquer(self, monde):
        _intrigue.repondre(monde, self.maison, self.coupable, self.reponse)


# Les gestes qui prennent des points à une réserve, chacun disant lesquels (`points`).
QUI_COUTENT = (MenerUneIntrigue, RepondreAUneIntrigue)


def points_d_une_reponse(reponse) -> dict:
    return {"sceau": _intrigue.charger_regles().decouverte["retourne_sceau"]} if reponse == _intrigue.RETOURNER else {}


def points_demandes(intention) -> dict:
    """réserve → les points que prendra cette intention, avant son dépôt."""
    if intention["type"] == MENER_UNE_INTRIGUE:
        return {"sceau": _intrigue.charger_regles().sortes[intention["sorte"]].sceau}
    return points_d_une_reponse(intention["reponse"]) if intention["type"] == REPONDRE_A_UNE_INTRIGUE else {}


def _depose(monde, maison, classe) -> bool:
    return any(isinstance(i, classe) and i.maison == maison for i in monde.intentions_en_attente)


def _verifier_un_depart(monde, lecture, intention) -> tuple:
    from sim.intentions import pieces_libres, points_libres
    maison, sorte, sujet = intention["maison"], intention["sorte"], intention["sujet"]
    if not isinstance(sorte, str) or sorte not in _intrigue.SORTES:
        return f"intrigue inconnue : {', '.join(_intrigue.SORTES)} attendu, reçu {sorte!r}", None
    if sorte == _intrigue.HOMME and sujet is not None:
        return "un homme que l'on place n'a pas d'autre objet que cette cour", None
    empeche = _intrigue.refus_d_une_cible(lecture, maison, intention["cible"])
    if empeche is not None:
        return empeche, None
    if _depose(monde, maison, MenerUneIntrigue):
        return _DEJA, None
    refus = _intrigue.refus(lecture, maison, sorte, intention["cible"], sujet, points_libres(monde, maison)["sceau"],
                            pieces_libres(monde, maison))
    return (None, MenerUneIntrigue(maison, sorte, intention["cible"], sujet)) if refus is None else (refus, None)


def _verifier_une_reponse(monde, lecture, intention) -> tuple:
    from sim.intentions import points_libres
    maison, coupable, reponse = intention["maison"], intention["coupable"], intention["reponse"]
    trouvee = _intrigue.decouverte_a_trancher(monde, maison, coupable) if isinstance(coupable, str) else None
    if trouvee is None:
        return "nulle intrigue de ce pays n'attend votre réponse", None
    if reponse not in _intrigue.REPONSES:
        return f"réponse inconnue : {', '.join(_intrigue.REPONSES)} attendu, reçu {reponse!r}", None
    if _depose(monde, maison, RepondreAUneIntrigue):
        return _DEJA, None
    refus = _intrigue.refus_d_une_reponse(lecture, trouvee, reponse, points_libres(monde, maison)["sceau"])
    return (None, RepondreAUneIntrigue(maison, coupable, reponse)) if refus is None else (refus, None)


def verifier(monde, intention, lecture=None) -> tuple:
    """`(refus, geste)` d'une intention de ce module, ses champs déjà lus."""
    from sim.diplomatie import Lecture
    type_, maison = intention["type"], intention["maison"]
    if _intrigue.intrigues_de(monde) is None or not isinstance(maison, str):
        return "ce monde n'a pas d'intrigues", None
    lecture = Lecture(monde) if lecture is None else lecture
    if type_ == MENER_UNE_INTRIGUE:
        return _verifier_un_depart(monde, lecture, intention)
    if type_ == REPONDRE_A_UNE_INTRIGUE:
        return _verifier_une_reponse(monde, lecture, intention)
    if type_ == CESSER_UNE_INTRIGUE:
        if _intrigue.affaire_de(monde, maison) is None:
            return "vous ne menez aucune intrigue", None
        return (_DEJA, None) if _depose(monde, maison, CesserUneIntrigue) else (None, CesserUneIntrigue(maison))
    cible = intention["cible"]
    if not isinstance(cible, str) or cible not in _intrigue.hommes_de(monde, maison):
        return "vous n'avez pas d'homme à cette cour", None
    return None, RappelerUnHomme(maison, cible)


def deposer(monde, intention) -> tuple:
    """`(refus, geste)` : le geste jugé, puis mis en attente s'il n'est pas refusé."""
    refus, geste = verifier(monde, intention)
    if refus is None:
        monde.intentions_en_attente.append(geste)
    return refus, geste
