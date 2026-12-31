"""Les gestes de l'Empire et de l'Église : demander un titre, se présenter à l'Empire ou soutenir un candidat, changer de pape,
faire pénitence, répondre à un concile.

`verifier` juge une intention sans rien écrire : le dépôt, l'écran et l'IA la jugent à l'identique. Chaque geste s'applique au
tick suivant (`sim.empire`, `sim.papes`) ; celui qui ne tient plus ce jour-là ne change rien.
"""
from dataclasses import dataclass

from sim import empire as _empire
from sim import papes as _papes

DEMANDER_UN_TITRE, SE_PRESENTER, SOUTENIR_UN_CANDIDAT = "demander_un_titre", "se_presenter", "soutenir_un_candidat"
RECONNAITRE_UN_PAPE, FAIRE_PENITENCE, REPONDRE_AU_CONCILE = "reconnaitre_un_pape", "faire_penitence", "repondre_au_concile"

CHAMPS = {
    # `titre` : un titre de `empire.DEMANDES`.
    DEMANDER_UN_TITRE: ("type", "maison", "titre"),
    SE_PRESENTER: ("type", "maison"),
    # `candidat` : un pays dont le prince s'est présenté.
    SOUTENIR_UN_CANDIDAT: ("type", "maison", "candidat"),
    # `pape` : un pape de `papes.par_id`, ou `papes.NEUTRE` pour n'en reconnaître aucun.
    RECONNAITRE_UN_PAPE: ("type", "maison", "pape"),
    FAIRE_PENITENCE: ("type", "maison"),
    # `suit` : vrai pour suivre le concile qui siège, faux pour rester avec son pape.
    REPONDRE_AU_CONCILE: ("type", "maison", "suit"),
}
_DEJA = "votre ordre est déjà parti"


@dataclass(frozen=True)
class DemanderUnTitre:
    """`florins` : ce que le trésor doit à qui l'accorde."""

    maison: str
    titre: str
    florins: int

    def points(self) -> dict:
        """réserve → les points qu'il prendra."""
        return _sceau(_empire.charger_regles().demandes[self.titre]["sceau"])

    def appliquer(self, monde):
        _empire.demander(monde, self.maison, self.titre)


@dataclass(frozen=True)
class SePresenter:
    maison: str

    def points(self) -> dict:
        return _sceau(_empire.charger_regles().election["sceau"])

    def appliquer(self, monde):
        _empire.se_presenter(monde, self.maison)


@dataclass(frozen=True)
class SoutenirUnCandidat:
    maison: str
    candidat: str

    def points(self) -> dict:
        return _sceau(_empire.charger_regles().election["appui_sceau"])

    def appliquer(self, monde):
        _empire.soutenir(monde, self.maison, self.candidat)


@dataclass(frozen=True)
class ReconnaitreUnPape:
    maison: str
    pape: str

    def points(self) -> dict:
        return _sceau(_empire.charger_regles().obedience["sceau"])

    def appliquer(self, monde):
        _papes.reconnaitre(monde, self.maison, self.pape)


@dataclass(frozen=True)
class FairePenitence:
    maison: str
    florins: int

    def appliquer(self, monde):
        _papes.faire_penitence(monde, self.maison)


@dataclass(frozen=True)
class RepondreAuConcile:
    maison: str
    suit: bool

    def appliquer(self, monde):
        _papes.repondre_au_concile(monde, self.maison, self.suit)


# Les gestes qui prennent des points à une réserve (`points`), puis ceux qui prennent des pièces au trésor (`florins`).
QUI_COUTENT = (DemanderUnTitre, SePresenter, SoutenirUnCandidat, ReconnaitreUnPape)
QUI_PAIENT = (DemanderUnTitre, FairePenitence)


def _sceau(points) -> dict:
    return {_empire.SCEAU: points}


def points_demandes(intention) -> dict:
    """réserve → les points que prendra cette intention, avant son dépôt."""
    regles, sorte = _empire.charger_regles(), intention["type"]
    if sorte == DEMANDER_UN_TITRE:
        return _sceau(regles.demandes[intention["titre"]]["sceau"])
    couts = {SE_PRESENTER: regles.election["sceau"], SOUTENIR_UN_CANDIDAT: regles.election["appui_sceau"],
             RECONNAITRE_UN_PAPE: regles.obedience["sceau"]}
    return _sceau(couts[sorte]) if sorte in couts else {}


def _depose(monde, maison, classe) -> bool:
    return any(isinstance(i, classe) and i.maison == maison for i in monde.intentions_en_attente)


def _juger(monde, lecture, intention) -> tuple:
    """`(refus, geste)`."""
    from sim.intentions import pieces_libres, points_libres
    type_, maison = intention["type"], intention["maison"]
    sceau = points_libres(monde, maison)[_empire.SCEAU]
    if type_ == DEMANDER_UN_TITRE:
        titre = intention["titre"]
        if titre not in _empire.DEMANDES:
            return f"titre inconnu : {', '.join(_empire.DEMANDES)} attendu, reçu {titre!r}", None
        refus = _empire.refus_d_un_titre(lecture, maison, titre, sceau, pieces_libres(monde, maison))
        return refus, DemanderUnTitre(maison, titre, _empire.florins_d_un_titre(monde, maison, titre))
    if type_ == SE_PRESENTER:
        return _empire.refus_de_se_presenter(lecture, maison, sceau), SePresenter(maison)
    if type_ == SOUTENIR_UN_CANDIDAT:
        candidat = intention["candidat"]
        if not isinstance(candidat, str):
            return f"candidat inconnu : {candidat!r}", None
        return _empire.refus_de_soutenir(lecture, maison, candidat, sceau), SoutenirUnCandidat(maison, candidat)
    if type_ == RECONNAITRE_UN_PAPE:
        pape = intention["pape"]
        if pape != _papes.NEUTRE and pape not in _papes.par_id(monde):
            return f"pape inconnu : {pape!r}", None
        return _papes.refus_de_reconnaitre(lecture, maison, pape, sceau), ReconnaitreUnPape(maison, pape)
    if type_ == FAIRE_PENITENCE:
        refus = _papes.refus_de_la_penitence(lecture, maison, pieces_libres(monde, maison))
        return refus, FairePenitence(maison, _papes.florins_de_la_penitence(monde, maison))
    if not isinstance(intention["suit"], bool):
        return f"réponse invalide : vrai ou faux attendu, reçu {intention['suit']!r}", None
    return _papes.refus_de_repondre_au_concile(monde, maison), RepondreAuConcile(maison, intention["suit"])


def verifier(monde, intention, lecture=None) -> tuple:
    """`(refus, geste)` d'une intention de ce module, ses champs déjà lus."""
    from sim import negoce
    from sim.diplomatie import Lecture
    if _empire.empire_de(monde) is None or _papes.eglise_de(monde) is None or monde.monnaie is None:
        return "ce monde n'a ni empereur ni pape", None
    lecture = Lecture(monde) if lecture is None else lecture
    refus = negoce.refus_de_prince(lecture, intention["maison"])
    if refus is not None:
        return refus, None
    refus, geste = _juger(monde, lecture, intention)
    if refus is None and _depose(monde, intention["maison"], type(geste)):
        refus = _DEJA
    return (None, geste) if refus is None else (refus, None)


def deposer(monde, intention) -> tuple:
    """`(refus, geste)` : le geste jugé, puis mis en attente s'il n'est pas refusé."""
    refus, geste = verifier(monde, intention)
    if refus is None:
        monde.intentions_en_attente.append(geste)
    return refus, geste
