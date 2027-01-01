"""Les gestes d'un prince envers les gens de sa cour : faire un don, promettre une charge ou un mariage, écarter quelqu'un ou le
rappeler, faire enquêter.

`verifier` juge une intention sans rien écrire : le dépôt, l'écran et l'IA la jugent à l'identique. Chaque geste s'applique au
tick suivant ; celui qui ne tient plus ce jour-là ne change rien. Les florins d'un don sont comptés au dépôt et engagés
jusqu'au tick.

`sim.intentions`, qui lit ce module, s'importe dans les fonctions.
"""
import math
from dataclasses import dataclass

import sim.constants as _constantes
from sim import complot as _complot
from sim import conseil as _conseil
from sim import cour as _cour
from sim import famille as _famille
from sim import gages as _gages
from sim import mariage as _mariage
from sim import monnaie as _monnaie

FAIRE_UN_DON, PROMETTRE = "faire_un_don", "promettre"
ECARTER, RAPPELER, ENQUETER = "ecarter_un_des_siens", "rappeler_un_des_siens", "enqueter"

CHAMPS = {
    FAIRE_UN_DON: ("type", "maison", "personne"),
    # `quoi` : une promesse de `data/cour.toml`, `promesse.quoi`.
    PROMETTRE: ("type", "maison", "personne", "quoi"),
    # `comment` : une de `complot.COMMENT`.
    ECARTER: ("type", "maison", "personne", "comment"),
    RAPPELER: ("type", "maison", "personne"),
    ENQUETER: ("type", "maison"),
}


def prix_d_un_don(monde, maison, recettes=None) -> int:
    """Les florins d'un don : une part de ce qu'un mois ordinaire rapporte, au moins tant. `recettes` :
    `gages.recettes_du_mois`, à qui les lit déjà."""
    regles = _cour.charger_regles().don
    recettes = _gages.recettes_du_mois(monde, maison) if recettes is None else recettes
    return max(regles["florins_au_moins"], math.ceil(regles["mois_de_recettes"] * recettes))


def _depose(monde, classe, personne) -> bool:
    return any(isinstance(g, classe) and g.personne == personne for g in monde.intentions_en_attente)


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
    if _complot.siege_de_la_maison(monde, maison) is None:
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
        _monnaie.payer(monde, self.maison, self.florins, _monnaie.DONS, *_complot.siege_de_la_maison(monde, self.maison))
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


def _refus_de_la_maison(monde, maison) -> str | None:
    """Pourquoi ce geste ne se fait pas pour cette maison, qui que ce soit qu'il vise."""
    from sim.famille_vie import index_du_registre

    if _famille.famille_de(monde) is None or _cour.cour_de(monde) is None:
        return "ce monde n'a pas de cour"
    if not isinstance(maison, str) or maison not in index_du_registre(monde):
        return f"maison inconnue ou mal formée : {maison!r}"
    return f"maison sans chef : {maison}" if _famille.chef_de(monde, maison) is None else None


def _ecarte_d_ici(monde, maison, identifiant):
    """La personne que cette maison tient écartée, ou None."""
    entree = _famille.ecartes(monde).get(identifiant) if isinstance(identifiant, str) else None
    return None if entree is None or entree["maison"] != maison else _famille.famille_de(monde).personnes.get(identifiant)


def refus_d_ecarter(monde, maison, identifiant, comment, en_attente=True) -> str | None:
    """Pourquoi la maison n'éloigne pas ou n'arrête pas cette personne, ou None. Sans preuve, le Droit paie : il ne doit pas
    être à sa borne."""
    if comment not in _complot.COMMENT:
        return f"sort inconnu : {', '.join(_complot.COMMENT)} attendu, reçu {comment!r}"
    refus = _refus_de_la_maison(monde, maison)
    if refus is not None:
        return refus
    ecarte = _ecarte_d_ici(monde, maison, identifiant)
    if ecarte is not None:
        return f"{ecarte.nom} est déjà écarté{'e' if ecarte.sexe == _famille.FEMME else ''}"
    refus, individu, gouvernant = _lire_la_personne(monde, maison, identifiant, None)
    if refus is not None:
        return refus
    elle = individu.sexe == _famille.FEMME
    if individu.id == gouvernant.id:
        return f"{individu.nom} gouverne la maison : on ne l'écarte pas"
    if individu.maison != maison:
        return f"{individu.nom} est le chef d'un de vos vassaux : on ne l'arrête pas ainsi"
    if en_attente and _depose(monde, EcarterUnDesSiens, individu.id):
        return f"votre ordre pour {individu.nom} est déjà parti"
    if _complot.preuve(monde, maison, individu.id) is not None:
        return None
    from sim import jauges
    from sim.intentions import DepenserJauge

    droit = _complot.charger_regles().ecarter["droit_sans_preuve"][comment]
    engages = [g.geste for g in monde.intentions_en_attente if isinstance(g, DepenserJauge) and g.maison == maison]
    return jauges.verifier_baisses(monde, maison, {"droit": droit}, jauges.charger_regles(), engages) if droit else None


def refus_de_rappeler(monde, maison, identifiant, en_attente=True) -> str | None:
    refus = _refus_de_la_maison(monde, maison)
    if refus is not None:
        return refus
    ecarte = _ecarte_d_ici(monde, maison, identifiant)
    if ecarte is None:
        connu = _famille.famille_de(monde).personnes.get(identifiant) if isinstance(identifiant, str) else None
        if connu is None:
            return "cette personne n'est pas écartée de votre cour"
        return f"{connu.nom} n'est pas écarté{'e' if connu.sexe == _famille.FEMME else ''} de votre cour"
    if en_attente and _depose(monde, RappelerUnDesSiens, identifiant):
        return f"votre ordre pour {ecarte.nom} est déjà parti"
    return None


def refus_d_enqueter(monde, maison, sceau=None, en_attente=True) -> str | None:
    """Pourquoi la maison ne fait pas enquêter, ou None. `sceau` : ses points libres, lus ici quand ils manquent."""
    refus = _refus_de_la_maison(monde, maison)
    if refus is not None:
        return refus
    if _cour.cour_de(monde).enquetes.get(maison, 0) > monde.ticks_ecoules:
        return "une enquête court déjà"
    if en_attente and any(isinstance(g, Enqueter) and g.maison == maison for g in monde.intentions_en_attente):
        return "votre ordre est déjà parti"
    from sim import jauges

    voulus = _complot.charger_regles().enquete["sceau"]
    if sceau is None:
        from sim.intentions import points_libres
        sceau = points_libres(monde, maison)["sceau"]
    return None if sceau >= voulus else jauges.refus_faute_de_points(jauges.charger_regles(), "sceau", voulus, sceau)


@dataclass(frozen=True)
class EcarterUnDesSiens:
    maison: str
    personne: str
    comment: str

    def appliquer(self, monde):
        if refus_d_ecarter(monde, self.maison, self.personne, self.comment, en_attente=False) is not None:
            return
        avec_preuve = _complot.preuve(monde, self.maison, self.personne) is not None
        _complot.ecarter(monde, self.maison, self.personne, self.comment, avec_preuve)


@dataclass(frozen=True)
class RappelerUnDesSiens:
    maison: str
    personne: str

    def appliquer(self, monde):
        if refus_de_rappeler(monde, self.maison, self.personne, en_attente=False) is None:
            _complot.rappeler(monde, self.maison, self.personne)


@dataclass(frozen=True)
class Enqueter:
    maison: str

    def points(self) -> dict:
        """réserve → les points qu'elle prendra."""
        return {"sceau": _complot.charger_regles().enquete["sceau"]}

    def appliquer(self, monde):
        _complot.enqueter(monde, self.maison)


# Les gestes qui prennent des points à une réserve, chacun disant lesquels (`points`).
QUI_COUTENT = (Enqueter,)


def points_demandes(intention) -> dict:
    """réserve → les points que prendra cette intention, avant son dépôt."""
    return {"sceau": _complot.charger_regles().enquete["sceau"]} if intention["type"] == ENQUETER else {}


def verifier(monde, intention, lecture=None) -> tuple:
    """`(refus, geste)` d'une intention de ce module, ses champs déjà lus."""
    type_, maison = intention["type"], intention["maison"]
    if type_ == ENQUETER:
        refus = refus_d_enqueter(monde, maison)
        return refus, None if refus is not None else Enqueter(maison)
    personne = intention["personne"]
    if type_ == ECARTER:
        refus = refus_d_ecarter(monde, maison, personne, intention["comment"])
        return refus, None if refus is not None else EcarterUnDesSiens(maison, personne, intention["comment"])
    if type_ == RAPPELER:
        refus = refus_de_rappeler(monde, maison, personne)
        return refus, None if refus is not None else RappelerUnDesSiens(maison, personne)
    if type_ == FAIRE_UN_DON:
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
