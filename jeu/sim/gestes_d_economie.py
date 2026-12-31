"""Les gestes d'économie d'un prince : le péage, les foires, l'ordre donné au grenier, les prêts, la monnaie, les terres.

`verifier` juge une intention sans rien écrire : le dépôt, l'écran et l'IA la jugent à l'identique. Un réglage redonné
avant le tick remplace celui qui attend ; les pièces d'un geste déposé sont comptées (`florins_engages`), et le trésor ne
paie jamais deux fois. Chaque geste s'applique au tick suivant.
"""
from dataclasses import dataclass

from sim import dette as _dette
from sim import foncier as _foncier
from sim import marche as _marche
from sim import negoce as _negoce

FIXER_PEAGE, TENIR_UNE_FOIRE, REGLER_LE_GRAIN = "fixer_peage", "tenir_une_foire", "regler_le_grain"
EMPRUNTER, REMBOURSER, AFFAIBLIR_LA_MONNAIE = "emprunter", "rembourser", "affaiblir_la_monnaie"
ACHETER_UNE_TERRE, VENDRE_UNE_TERRE, REPRENDRE_UNE_TERRE = "acheter_une_terre", "vendre_une_terre", "reprendre_une_terre"

CHAMPS = {
    FIXER_PEAGE: ("type", "maison", "niveau"),
    TENIR_UNE_FOIRE: ("type", "maison", "cell", "ouvre"),
    REGLER_LE_GRAIN: ("type", "maison", "ordre"),
    EMPRUNTER: ("type", "maison", "cell", "florins"),
    REMBOURSER: ("type", "maison", "pret"),
    AFFAIBLIR_LA_MONNAIE: ("type", "maison"),
    # `rachat` : le vendeur garde le droit de reprendre la terre au même prix ; elle est engagée, pas vendue.
    ACHETER_UNE_TERRE: ("type", "maison", "cible", "cell", "rachat"),
    VENDRE_UNE_TERRE: ("type", "maison", "cible", "cell", "rachat"),
    REPRENDRE_UNE_TERRE: ("type", "maison", "gage"),
}


@dataclass(frozen=True)
class FixerPeage:
    maison: str
    niveau: str

    def appliquer(self, monde):
        _negoce.fixer_peage(monde, self.maison, self.niveau)


@dataclass(frozen=True)
class ReglerLeGrain:
    maison: str
    ordre: str

    def appliquer(self, monde):
        _marche.regler_le_grain(monde, self.maison, self.ordre)


@dataclass(frozen=True)
class TenirUneFoire:
    maison: str
    cell_id: int
    ouvre: bool
    florins: int  # ce que son ouverture coûte, compté au dépôt ; 0 pour une foire qui ferme

    def appliquer(self, monde):
        if self.ouvre:
            _negoce.ouvrir_une_foire(monde, self.maison, self.cell_id, self.florins)
        else:
            _negoce.fermer_une_foire(monde, self.maison, self.cell_id)


@dataclass(frozen=True)
class Emprunter:
    maison: str
    cell_id: int
    emprunt: int

    def appliquer(self, monde):
        _dette.emprunter(monde, self.maison, self.cell_id, self.emprunt)


@dataclass(frozen=True)
class Rembourser:
    maison: str
    pret: int
    florins: float

    def appliquer(self, monde):
        _dette.rembourser(monde, self.maison, self.pret)


@dataclass(frozen=True)
class AffaiblirLaMonnaie:
    maison: str

    def appliquer(self, monde):
        _dette.affaiblir_la_monnaie(monde, self.maison)


@dataclass(frozen=True)
class ProposerUnMarche:
    """Acheter une terre à un pays, lui vendre ou lui engager une des siennes, au prix lu au dépôt."""
    maison: str
    sorte: str
    cible: str
    cell_id: int
    rachat: bool
    prix: int

    @property
    def florins(self) -> int:
        """Ce que le trésor de la maison en paiera si l'autre accepte."""
        return self.prix if self.sorte == _foncier.ACHAT else 0

    def appliquer(self, monde):
        _foncier.proposer(monde, self.sorte, self.maison, self.cible, self.cell_id, self.rachat, self.prix)


@dataclass(frozen=True)
class ReprendreUneTerre:
    maison: str
    gage: int
    florins: int

    def appliquer(self, monde):
        _foncier.racheter(monde, self.maison, self.gage)


# Un réglage tient jusqu'au suivant : redonné avant le tick, il remplace celui qui attend.
REGLAGES = (FixerPeage, ReglerLeGrain)
_PAYES = (TenirUneFoire, Rembourser, ProposerUnMarche, ReprendreUneTerre)


def florins_engages(geste) -> float:
    """Les pièces que ce geste déposé prendra au trésor de sa maison."""
    return geste.florins if isinstance(geste, _PAYES) else 0


def deposes(monde, maison, classe) -> list:
    """Les gestes de cette sorte que la maison a déposés pour le tick."""
    return [i for i in monde.intentions_en_attente if isinstance(i, classe) and i.maison == maison]


def _refus_d_un_reglage(lecture, intention, champ, choix, etat, manque) -> str | None:
    refus = _negoce.refus_de_prince(lecture, intention["maison"])
    if refus is None and etat is None:
        return manque
    voulu = intention[champ]
    if refus is None and (not isinstance(voulu, str) or voulu not in choix):
        return f"{champ} invalide : {', '.join(choix)} attendu, reçu {voulu!r}"
    return refus


def _booleen(intention, champ) -> str | None:
    return None if isinstance(intention[champ], bool) else f"{champ} : vrai ou faux attendu, reçu {intention[champ]!r}"


def verifier(monde, intention, lecture=None, libres=None) -> tuple:
    """`(refus, geste)` d'une intention d'économie, ses champs déjà lus. `libres` : les pièces que rien n'engage au trésor
    de la maison, lues ici quand elles ne sont pas données."""
    from sim.diplomatie import Lecture
    from sim.intentions import pieces_libres
    lecture = Lecture(monde) if lecture is None else lecture
    type_, maison = intention["type"], intention["maison"]
    refus = _negoce.refus_de_prince(lecture, maison)
    if refus is not None:
        return refus, None
    libres = pieces_libres(monde, maison) if libres is None else libres
    if type_ == FIXER_PEAGE:
        return (_refus_d_un_reglage(lecture, intention, "niveau", _negoce.charger_regles().niveaux, _negoce.negoce_de(monde),
                                    "ce monde n'a pas de négoce"), FixerPeage(maison, intention["niveau"]))
    if type_ == REGLER_LE_GRAIN:
        return (_refus_d_un_reglage(lecture, intention, "ordre", _marche.charger_regles().ordres, _marche.marche_de(monde),
                                    "ce monde n'a pas de marché"), ReglerLeGrain(maison, intention["ordre"]))
    if type_ == TENIR_UNE_FOIRE:
        refus = _booleen(intention, "ouvre")
        if refus is not None:
            return refus, None
        refus, florins = _negoce.verifier_foire(lecture, maison, intention["cell"], intention["ouvre"], libres,
                                                [i.cell_id for i in deposes(monde, maison, TenirUneFoire)])
        return refus, TenirUneFoire(maison, intention["cell"], intention["ouvre"], florins)
    if type_ == EMPRUNTER:
        refus = _dette.verifier_emprunt(monde, lecture, maison, intention["cell"], intention["florins"],
                                        [i.emprunt for i in deposes(monde, maison, Emprunter)])
        return refus, Emprunter(maison, intention["cell"], intention["florins"])
    if type_ == REMBOURSER:
        refus, pret = _dette.verifier_remboursement(monde, maison, intention["pret"], libres,
                                                    [i.pret for i in deposes(monde, maison, Rembourser)])
        return refus, None if pret is None else Rembourser(maison, pret.identifiant, pret.principal)
    if type_ == AFFAIBLIR_LA_MONNAIE:
        return (_dette.verifier_affaiblissement(monde, lecture, maison, deposes(monde, maison, AffaiblirLaMonnaie)),
                AffaiblirLaMonnaie(maison))
    if type_ == REPRENDRE_UNE_TERRE:
        refus, gage = _foncier.verifier_rachat(lecture, maison, intention["gage"], libres,
                                               [i.gage for i in deposes(monde, maison, ReprendreUneTerre)])
        return refus, None if gage is None else ReprendreUneTerre(maison, gage.identifiant, gage.florins)
    refus = _booleen(intention, "rachat")
    if refus is not None:
        return refus, None
    sorte = _foncier.ACHAT if type_ == ACHETER_UNE_TERRE else _foncier.VENTE
    refus, estimation = _foncier.verifier_marche(lecture, sorte, maison, intention["cible"], intention["cell"], intention["rachat"],
                                                 libres, [i.cell_id for i in deposes(monde, maison, ProposerUnMarche)])
    return refus, None if estimation is None else ProposerUnMarche(maison, sorte, intention["cible"], intention["cell"],
                                                                   intention["rachat"], estimation.florins)


def deposer(monde, intention) -> tuple:
    """`(refus, geste)` : le geste jugé, puis mis en attente s'il n'est pas refusé."""
    refus, geste = verifier(monde, intention)
    if refus is not None:
        return refus, None
    if isinstance(geste, REGLAGES):
        for rang, precedent in enumerate(monde.intentions_en_attente):
            if type(precedent) is type(geste) and precedent.maison == geste.maison:
                monde.intentions_en_attente[rang] = geste
                return None, geste
    monde.intentions_en_attente.append(geste)
    return None, geste
