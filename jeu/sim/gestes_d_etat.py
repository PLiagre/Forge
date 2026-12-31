"""Les gestes d'un prince envers ceux qui relèvent de lui : ce qu'il exige de ses vassaux, ce qu'il leur accorde, les terres
qu'il reprend, le révolté à qui il cède, le privilège d'un ordre, une loi.

`verifier` juge une intention sans rien écrire : le dépôt, l'écran et l'IA la jugent à l'identique. Un réglage redonné avant
le tick remplace celui qui attend. Chaque geste s'applique au tick suivant (`sim.vassalite`, `sim.ordres`, `sim.lois`).
"""
from dataclasses import dataclass

from sim import lois as _lois
from sim import ordres as _ordres
from sim import vassalite as _vassalite

REGLER_LES_DEVOIRS, REGLER_UN_VASSAL = "regler_les_devoirs", "regler_un_vassal"
ACCORDER_UN_PRIVILEGE, ABSORBER_UN_VASSAL, APAISER_UN_VASSAL = "accorder_un_privilege", "absorber_un_vassal", "apaiser_un_vassal"
ACCORDER_A_UN_ORDRE, DONNER_UNE_LOI = "accorder_a_un_ordre", "donner_une_loi"

CHAMPS = {
    REGLER_LES_DEVOIRS: ("type", "maison", "niveau"),
    # `niveau` : un niveau de `data/vassalite.toml`, ou `vassalite.COMME_LES_AUTRES`.
    REGLER_UN_VASSAL: ("type", "maison", "vassal", "niveau"),
    # `accorde` : faux pour le reprendre.
    ACCORDER_UN_PRIVILEGE: ("type", "maison", "vassal", "privilege", "accorde"),
    # `commence` : faux pour y renoncer.
    ABSORBER_UN_VASSAL: ("type", "maison", "vassal", "commence"),
    APAISER_UN_VASSAL: ("type", "maison", "vassal"),
    # `privilege` : un privilège de `data/ordres.toml` ; `accorde` : faux pour le reprendre.
    ACCORDER_A_UN_ORDRE: ("type", "maison", "privilege", "accorde"),
    DONNER_UNE_LOI: ("type", "maison", "loi"),
}


@dataclass(frozen=True)
class ReglerLesDevoirs:
    maison: str
    niveau: str

    def appliquer(self, monde):
        _vassalite.regler_les_devoirs(monde, self.maison, self.niveau)


@dataclass(frozen=True)
class ReglerUnVassal:
    maison: str
    vassal: str
    niveau: str

    def appliquer(self, monde):
        _vassalite.regler_un_vassal(monde, self.maison, self.vassal, self.niveau)


@dataclass(frozen=True)
class AccorderUnPrivilege:
    maison: str
    vassal: str
    privilege: str
    accorde: bool

    def appliquer(self, monde):
        _vassalite.accorder_un_privilege(monde, self.maison, self.vassal, self.privilege, self.accorde)


@dataclass(frozen=True)
class AbsorberUnVassal:
    maison: str
    vassal: str
    commence: bool

    def appliquer(self, monde):
        _vassalite.absorber_un_vassal(monde, self.maison, self.vassal, self.commence)


@dataclass(frozen=True)
class ApaiserUnVassal:
    maison: str
    vassal: str

    def appliquer(self, monde):
        _vassalite.apaiser_un_vassal(monde, self.maison, self.vassal)


@dataclass(frozen=True)
class AccorderAUnOrdre:
    maison: str
    privilege: str
    accorde: bool

    def appliquer(self, monde):
        _ordres.accorder(monde, self.maison, self.privilege, self.accorde)


@dataclass(frozen=True)
class DonnerUneLoi:
    maison: str
    loi: str
    cout: float  # les points dits au dépôt : un privilège accordé le même jour ne la rend pas plus chère

    def points(self) -> dict:
        """réserve → les points qu'elle prendra."""
        return {_lois.charger_regles().lois[self.loi].domaine: self.cout}

    def appliquer(self, monde):
        _lois.donner(monde, self.maison, self.loi, self.cout)


# Les gestes qui prennent des points à une réserve, chacun disant lesquels (`points`).
QUI_COUTENT = (DonnerUneLoi,)
# Un réglage tient jusqu'au suivant : redonné avant le tick, il remplace celui qui attend pour le même vassal.
REGLAGES = (ReglerLesDevoirs, ReglerUnVassal)
_DEJA = "votre parole est déjà partie"


def points_demandes(monde, intention) -> dict:
    """réserve → les points que prendra cette loi, avant son dépôt."""
    loi = intention["loi"]
    return {_lois.charger_regles().lois[loi].domaine: _lois.cout(monde, intention["maison"], loi)}


def deposes(monde, maison, classe) -> list:
    """Les gestes de cette sorte que la maison a déposés pour le tick."""
    return [i for i in monde.intentions_en_attente if isinstance(i, classe) and i.maison == maison]


def _refus_d_un_booleen(intention, champ) -> str | None:
    return None if isinstance(intention[champ], bool) else f"{champ} : vrai ou faux attendu, reçu {intention[champ]!r}"


def verifier(monde, intention, lecture=None) -> tuple:
    """`(refus, geste)` d'une intention de ce module, ses champs déjà lus."""
    from sim.diplomatie import Lecture
    lecture = Lecture(monde) if lecture is None else lecture
    type_, maison = intention["type"], intention["maison"]
    if type_ == REGLER_LES_DEVOIRS:
        return _vassalite.verifier_les_devoirs(lecture, maison, intention["niveau"]), ReglerLesDevoirs(maison, intention["niveau"])
    if type_ == ACCORDER_A_UN_ORDRE:
        geste = AccorderAUnOrdre(maison, intention["privilege"], intention["accorde"])
        refus = _refus_d_un_booleen(intention, "accorde") or _ordres.verifier_un_privilege(lecture, maison, geste.privilege, geste.accorde)
        return refus or (_DEJA if deposes(monde, maison, AccorderAUnOrdre) else None), geste
    if type_ == DONNER_UNE_LOI:
        from sim.intentions import points_libres
        loi, attendent = intention["loi"], deposes(monde, maison, DonnerUneLoi)
        refus = _DEJA if attendent else _lois.verifier(lecture, maison, loi, lambda: points_libres(monde, maison))
        return refus, None if refus else DonnerUneLoi(maison, loi, _lois.cout(monde, maison, loi))
    vassal = intention["vassal"]
    if type_ == REGLER_UN_VASSAL:
        return (_vassalite.verifier_un_vassal(lecture, maison, vassal, intention["niveau"]),
                ReglerUnVassal(maison, vassal, intention["niveau"]))
    if type_ == ACCORDER_UN_PRIVILEGE:
        geste = AccorderUnPrivilege(maison, vassal, intention["privilege"], intention["accorde"])
        refus = _refus_d_un_booleen(intention, "accorde") or _vassalite.verifier_un_privilege(
            lecture, maison, vassal, geste.privilege, geste.accorde)
        return refus or (_DEJA if geste in deposes(monde, maison, AccorderUnPrivilege) else None), geste
    if type_ == ABSORBER_UN_VASSAL:
        geste, attendent = AbsorberUnVassal(maison, vassal, intention["commence"]), deposes(monde, maison, AbsorberUnVassal)
        refus = _refus_d_un_booleen(intention, "commence") or _vassalite.verifier_une_absorption(
            lecture, maison, vassal, geste.commence, [i.vassal for i in attendent if i.commence])
        return refus or (_DEJA if geste in attendent else None), geste
    geste = ApaiserUnVassal(maison, vassal)
    return (_vassalite.verifier_un_apaisement(lecture, maison, vassal)
            or (_DEJA if geste in deposes(monde, maison, ApaiserUnVassal) else None)), geste


def _sujet(geste) -> tuple:
    return type(geste), geste.maison, getattr(geste, "vassal", None)


def deposer(monde, intention) -> tuple:
    """`(refus, geste)` : le geste jugé, puis mis en attente s'il n'est pas refusé."""
    refus, geste = verifier(monde, intention)
    if refus is not None:
        return refus, None
    if isinstance(geste, REGLAGES):
        for rang, precedent in enumerate(monde.intentions_en_attente):
            if isinstance(precedent, REGLAGES) and _sujet(precedent) == _sujet(geste):
                monde.intentions_en_attente[rang] = geste
                return None, geste
    monde.intentions_en_attente.append(geste)
    return None, geste
