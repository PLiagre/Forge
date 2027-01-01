"""Les gestes d'un prince envers les gens de sa cour : faire un don, promettre une charge ou un mariage.

`verifier` juge une intention sans rien écrire : le dépôt, l'écran et l'IA la jugent à l'identique. Chaque geste s'applique au
tick suivant ; celui qui ne tient plus ce jour-là ne change rien. Les florins d'un don sont comptés au dépôt et engagés
jusqu'au tick.

`sim.intentions`, qui lit ce module, s'importe dans les fonctions.
"""
import math
from dataclasses import dataclass

import sim.constants as _constantes
from sim import conseil as _conseil
from sim import cour as _cour
from sim import famille as _famille
from sim import gages as _gages
from sim import mariage as _mariage
from sim import monnaie as _monnaie

FAIRE_UN_DON, PROMETTRE = "faire_un_don", "promettre"

CHAMPS = {
    FAIRE_UN_DON: ("type", "maison", "personne"),
    # `quoi` : une promesse de `data/cour.toml`, `promesse.quoi`.
    PROMETTRE: ("type", "maison", "personne", "quoi"),
}


def prix_d_un_don(monde, maison) -> int:
    """Les florins d'un don : une part de ce qu'un mois ordinaire rapporte, au moins tant."""
    regles = _cour.charger_regles().don
    return max(regles["florins_au_moins"], math.ceil(regles["mois_de_recettes"] * _gages.recettes_du_mois(monde, maison)))


def _depose(monde, classe, personne) -> bool:
    return any(isinstance(g, classe) and g.personne == personne for g in monde.intentions_en_attente)


def _siege(monde, maison) -> tuple | None:
    """`(cellule, rang)` où la maison dépense ; None quand elle n'y a aucune bourse."""
    from sim.famille_vie import index_du_registre

    if _monnaie.monnaie_de(monde) is None:
        return None
    lieu = _monnaie._lieu_de_depense(monde, index_du_registre(monde)[maison])
    return lieu if lieu is not None and lieu[0] in monde.cells else None


def _lire_la_personne(monde, maison, identifiant, lecture) -> tuple:
    """`(refus, la personne de la cour, qui gouverne)` : les deux dernières None avec un refus. `lecture` : la cour de la
    maison, à qui l'a déjà lue."""
    from sim.famille_vie import index_du_registre

    famille = _famille.famille_de(monde)
    if famille is None or _cour.cour_de(monde) is None:
        return "ce monde n'a pas de cour", None, None
    if not isinstance(maison, str) or maison not in index_du_registre(monde):
        return f"maison inconnue ou mal formée : {maison!r}", None, None
    if _famille.chef_de(monde, maison) is None:
        return f"maison sans chef : {maison}", None, None
    lecture = _cour.Lecture(monde, maison) if lecture is None else lecture
    individu = next((p for p in lecture.gens if p.id == identifiant), None)
    if individu is None:
        connu = famille.personnes.get(identifiant) if isinstance(identifiant, str) else None
        if connu is None:
            return "cette personne n'est pas de votre cour", None, None
        if connu.mort is not None:
            return f"{connu.nom} n'est plus de ce monde", None, None
        return f"{connu.nom} n'est pas de votre cour", None, None
    return None, individu, lecture.gouvernant


def refus_du_don(monde, maison, identifiant, libres=None, prix=None, en_attente=True, lecture=None) -> str | None:
    """Pourquoi la maison ne fait pas un don à cette personne, ou None. `libres` et `prix` : les pièces qu'elle peut dépenser
    et ce que le don coûte, lus ici quand ils ne sont pas donnés ; `en_attente` : juger aussi ce qui est déjà déposé."""
    refus, individu, gouvernant = _lire_la_personne(monde, maison, identifiant, lecture)
    if refus is not None:
        return refus
    if individu.id == gouvernant.id:
        elle = individu.sexe == _famille.FEMME
        return (f"{individu.nom} gouverne la maison : {'elle' if elle else 'il'} ne se fait pas de don à "
                f"{'elle' if elle else 'lui'}-même")
    regles, dernier = _cour.charger_regles().don, _cour.cour_de(monde).dons.get(individu.id)
    if dernier is not None:
        jours = regles["jours_entre"] - (monde.ticks_ecoules - dernier) * _constantes.TICK_DURATION_DAYS
        if jours > 0:
            return f"{individu.nom} a déjà reçu un don : pas d'autre avant {jours} jour{'' if jours <= 1 else 's'}"
    if en_attente and _depose(monde, FaireUnDon, individu.id):
        return f"un don pour {individu.nom} est déjà parti"
    if _siege(monde, maison) is None:
        return "votre siège est hors de la carte : aucune pièce ne peut lui être comptée"
    if libres is None:
        from sim.intentions import pieces_libres
        libres = pieces_libres(monde, maison)
    prix = prix_d_un_don(monde, maison) if prix is None else prix
    return None if libres >= prix else _monnaie.refus_faute_de_pieces(prix, libres)


def interdite_par_nature(monde, maison, individu, quoi) -> str | None:
    """Pourquoi on ne saurait promettre cela à cette personne de la cour, quoi qu'on ait déjà promis : elle l'a déjà, ou ne
    peut pas l'avoir. L'écran n'offre pas ces promesses-là."""
    elle = individu.sexe == _famille.FEMME
    if quoi == _cour.UNE_CHARGE:
        if any(p.id == individu.id for p in _conseil.titulaires(monde, maison).values()):
            return f"{individu.nom} a déjà une charge"
        if not _conseil.peut_sieger(monde, maison, individu):
            return f"{individu.nom} ne peut pas siéger à votre conseil"
        return None
    if individu.conjoints:
        return f"{individu.nom} est déjà marié{'e' if elle else ''}"
    return _mariage.refus_du_sujet(monde, maison, individu)


def refus_de_promettre(monde, maison, identifiant, quoi, en_attente=True, lecture=None) -> str | None:
    """Pourquoi la maison ne promet pas cela à cette personne, ou None."""
    promesses = _cour.charger_regles().promesse["quoi"]
    if not isinstance(quoi, str) or quoi not in promesses:
        return f"promesse inconnue : {', '.join(promesses)} attendu, reçu {quoi!r}"
    refus, individu, gouvernant = _lire_la_personne(monde, maison, identifiant, lecture)
    if refus is not None:
        return refus
    if individu.id == gouvernant.id:
        elle = individu.sexe == _famille.FEMME
        return f"{individu.nom} gouverne la maison : {'elle' if elle else 'il'} n'a rien à se promettre"
    if individu.id in _cour.cour_de(monde).promesses:
        return f"une promesse attend déjà pour {individu.nom}"
    if en_attente and _depose(monde, Promettre, individu.id):
        return f"votre promesse à {individu.nom} est déjà partie"
    nature = interdite_par_nature(monde, maison, individu, quoi)
    if nature is None and quoi == _cour.UN_MARIAGE:
        return _mariage.refus_d_age(individu, monde.ticks_ecoules)
    return nature


@dataclass(frozen=True)
class FaireUnDon:
    """`florins` : ce que le don coûte, compté au dépôt."""

    maison: str
    personne: str
    florins: int

    def appliquer(self, monde):
        libres = _monnaie.tresor_de(monde, self.maison)
        if refus_du_don(monde, self.maison, self.personne, libres, self.florins, en_attente=False) is not None:
            return
        _monnaie.payer(monde, self.maison, self.florins, _monnaie.DONS, *_siege(monde, self.maison))
        _cour.retenir(monde, self.personne, _famille.gouvernant(monde, self.maison).id, _cour.DON)
        _cour.cour_de(monde).dons[self.personne] = monde.ticks_ecoules


@dataclass(frozen=True)
class Promettre:
    maison: str
    personne: str
    quoi: str

    def appliquer(self, monde):
        if refus_de_promettre(monde, self.maison, self.personne, self.quoi, en_attente=False) is not None:
            return
        de = _famille.gouvernant(monde, self.maison).id
        _cour.cour_de(monde).promesses[self.personne] = {"de": de, "maison": self.maison, "quoi": self.quoi,
                                                         "depuis": monde.ticks_ecoules}
        _cour.retenir(monde, self.personne, de, _cour.PROMESSE)


def verifier(monde, intention, lecture=None) -> tuple:
    """`(refus, geste)` d'une intention de ce module, ses champs déjà lus."""
    maison, personne = intention["maison"], intention["personne"]
    if intention["type"] == FAIRE_UN_DON:
        refus = refus_du_don(monde, maison, personne, lecture=lecture)
        return refus, None if refus is not None else FaireUnDon(maison, personne, prix_d_un_don(monde, maison))
    quoi = intention["quoi"]
    refus = refus_de_promettre(monde, maison, personne, quoi, lecture=lecture)
    return refus, None if refus is not None else Promettre(maison, personne, quoi)


def deposer(monde, intention) -> tuple:
    """`(refus, geste)` : le geste jugé, puis mis en attente s'il n'est pas refusé."""
    refus, geste = verifier(monde, intention)
    if refus is None:
        monde.intentions_en_attente.append(geste)
    return refus, geste
