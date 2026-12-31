"""Le marché des terres : un pays achète, vend, met en gage et reprend des terres, à un prix que chacun lit.

Le prix se compte en années de ce que la terre rapporte. Une demande part ; l'autre pays y répond ; les pièces vont d'un
trésor à l'autre et les lieux changent de maître. Une terre engagée se reprend au même prix, tant que court le délai. Un
pays ne vend ni son siège ni un gage qu'il tient, sauf un prince sans héritier, que `data/foncier.toml` nomme.

Les chiffres vivent dans `data/foncier.toml` (niveau 2).
"""
from dataclasses import dataclass, field, replace
import functools
import math
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim import monnaie as _monnaie
from sim import succession as _succession
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField

_CHEMIN = Path(__file__).parents[1] / "data" / "foncier.toml"
# Les demandes d'un marché : `de` veut acheter à `a`, ou lui vendre.
ACHAT, VENTE = "achat", "vente"
_BORNE_DE_L_OPINION = 100
_HERITIERS_DIRECTS = ("fils", "petit_enfant")  # les titres de succession d'un prince qui a une descendance
_CHIFFRES_D_UN_PRIX = 2
_DIX = 10
# Le prix d'un marché déposé peut s'écarter de cette part de ce que la terre vaut le jour de la réponse.
_TOLERANCE = 0.1
_INSTITUTION = "institution"

_SECTIONS = {
    "prix": ("annees", "bourg", "estime", "rien_ne_presse", "empire", "au_moins", "au_plus", "opinion_minimale"),
    "offre": ("annees", "convoitise", "estime", "empire", "au_moins"),
    "marche": ("jours_pour_repondre",),
    "gage": ("part", "annees"),
    "ia": ("prix_au_plus", "mois_gardes", "jours_entre_offres"),
}
_SANS_HERITIER = ("maison", "annee", "motif", "source")
_NOMS = {"bourg": "Le bourg de la province", "estime": "Son opinion de vous", "rien_ne_presse": "Rien ne le presse",
         "convoitise": "Il la convoite", "empire": "Terre d'Empire, acheteur étranger"}


class FoncierInvalide(ValueError):
    """Une donnée du marché des terres que le monde refuse, avec le champ qu'elle nomme."""


@dataclass(frozen=True)
class Gage(_NoBadSpatialField):
    """Une terre engagée : `de` la reprend à `a` contre `florins`, jusqu'au tick `fin`."""

    identifiant: int
    cell_id: int
    rangs: tuple
    de: str
    a: str
    florins: int
    debut: int
    fin: int

    def en_document(self) -> dict:
        return {"identifiant": self.identifiant, "cell_id": self.cell_id, "rangs": list(self.rangs), "de": self.de,
                "a": self.a, "florins": self.florins, "debut": self.debut, "fin": self.fin}


@dataclass
class Foncier:
    """`ventes` : les marchés conclus, `{tick, cell_id, rangs, de, a, florins, gage}` ; la liste se remplace à chacun."""

    gages: list = field(default_factory=list)
    ventes: list = field(default_factory=list)

    def en_document(self) -> dict:
        return {"gages": [gage.en_document() for gage in self.gages], "ventes": [dict(vente) for vente in self.ventes]}


@dataclass(frozen=True)
class Estimation:
    """`florins` : le prix ; `revenu` : ce que la terre rapporte en un an ; `raisons` : `(nom, part)`, ce qui l'écarte du
    prix ordinaire ; `refus` : pourquoi le marché ne se fait pas, ou None."""

    florins: int
    revenu: float
    raisons: tuple
    refus: str | None


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : sections et champs exacts, nombres."""
    if not isinstance(document, dict) or set(document) != {*_SECTIONS, "sans_heritier"}:
        raise FoncierInvalide(f"sections {sorted(_SECTIONS)} et sans_heritier attendues")
    for section, champs in _SECTIONS.items():
        if not isinstance(document[section], dict) or set(document[section]) != set(champs):
            raise FoncierInvalide(f"{section} : champs {', '.join(champs)} attendus")
        for champ, valeur in document[section].items():
            if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
                raise FoncierInvalide(f"{section}.{champ} : nombre attendu, reçu {valeur!r}")
    sans = {}
    for brut in document["sans_heritier"]:
        if not isinstance(brut, dict) or set(brut) != set(_SANS_HERITIER):
            raise FoncierInvalide(f"sans_heritier : champs {', '.join(_SANS_HERITIER)} attendus")
        sans[brut["maison"]] = SimpleNamespace(**brut)
    return SimpleNamespace(**{**document, "sans_heritier": sans})


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    """`data/foncier.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


def foncier_de(monde) -> Foncier | None:
    """Le marché des terres ; None pour un monde construit à la main, qui n'en a pas."""
    return getattr(monde, "foncier", None)


def installer(monde) -> None:
    monde.foncier = Foncier()


def _ticks(jours) -> int:
    return math.ceil(jours / _constantes.TICK_DURATION_DAYS)


# --- Ce que vaut une terre --------------------------------------------------------------------

def lot(monde, fiche, cell_id, avec_le_siege=False) -> tuple:
    """Les rangs des lieux que la maison tient elle-même dans la province, son siège excepté."""
    cellule = monde.cells.get(cell_id)
    if cellule is None:
        return ()
    return tuple(lieu.rang for lieu in sorted(cellule.lieux, key=lambda l: l.rang) if lieu.maitre == fiche.id
                 and (avec_le_siege or (cell_id, lieu.rang) != (fiche.cell_id, fiche.rang)))


def detachables(monde, fiche, cell_id) -> tuple:
    """Les rangs que la maison peut détacher de cette cellule (en apanage, en héritage ou en dot) : hors celle de son
    siège, tout son lot ; dans celle de son siège, ses villages seuls, du moins peuplé au plus peuplé. Le lieu de son
    siège et le bourg de sa cellule ne s'en détachent jamais."""
    rangs = lot(monde, fiche, cell_id)
    if cell_id != fiche.cell_id:
        return rangs
    lieux = monde.cells[cell_id].lieux
    return tuple(sorted((rang for rang in rangs if rang), key=lambda rang: (lieux[rang].population, rang)))


def lot_d_une_dot(monde, fiche, cell_id) -> tuple:
    """Les rangs qu'une dot en terre désigne : le lot détachable de la cellule, et dans celle du siège un seul village, le
    moins peuplé."""
    rangs = detachables(monde, fiche, cell_id)
    return rangs[:1] if cell_id == fiche.cell_id else rangs


def retenue(monde, maison, cell_id) -> str | None:
    """Ce qui retient toutes les terres de la maison dans cette cellule, ou None."""
    from sim.guerre import places_assiegees

    if cell_id in places_assiegees(monde):
        return "la place est assiégée"
    etat = foncier_de(monde)
    if any(gage.cell_id == cell_id and maison in (gage.a, gage.de) for gage in (() if etat is None else etat.gages)):
        return "cette terre est tenue en gage : elle ne se donne pas"
    return None


def sans_heritier(monde, maison, regles) -> SimpleNamespace | None:
    """Le fait qui fait vendre ce prince : à partir de son année, et tant qu'il n'a ni fils ni petit-fils pour héritier."""
    fait = regles.sans_heritier.get(maison)
    if fait is None or _constantes.date_de_tick(monde.ticks_ecoules)["annee"] < fait.annee:
        return None
    directs = any(titre in _HERITIERS_DIRECTS for _personne, titre in _succession.ordre(monde, maison))
    return None if directs else fait


def lot_a_vendre(monde, fiche, cell_id, regles) -> tuple:
    return lot(monde, fiche, cell_id, avec_le_siege=sans_heritier(monde, fiche.id, regles) is not None)


def habitants_du_lot(monde, cell_id, rangs) -> int:
    lieux = monde.cells[cell_id].lieux
    return sum(lieux[rang].population for rang in rangs)


def revenu_annuel(monde, cell_id, rangs) -> float:
    """Ce que la terre rapporte en un an à l'impôt de coutume."""
    comptes = _monnaie.charger_regles()
    taux = comptes.niveaux[comptes.impot["par_defaut"]].par_mois
    bourses = monde.monnaie.bourses[cell_id]
    return math.fsum(bourses[rang] for rang in rangs) * taux / _monnaie.part_du_mois()


def _a_court(lecture, maison) -> bool:
    """Vrai pour un pays dont le trésor ne tient pas ses prochains mois, ou qui doit de l'argent."""
    from sim import dette
    monde, comptes = lecture.monde, _monnaie.charger_regles()
    if dette.du_par(monde, maison) > 0:
        return True
    depenses = _monnaie.depenses_courantes(monde, maison, comptes)
    return depenses > 0 and _monnaie.tresor_de(monde, maison) < comptes.ia["mois_a_court"] * depenses


def _refus_commun(lecture, vendeur, acheteur, cell_id, rangs) -> str | None:
    """Ce qui empêche tout marché entre ces deux pays sur cette terre."""
    from sim.guerre import places_assiegees
    monde = lecture.monde
    if foncier_de(monde) is None:
        return "ce monde n'a pas de marché des terres"
    if not rangs:
        return "il n'y a pas là de terre à vendre"
    if acheteur in lecture.ennemis(vendeur):
        return "vos pays sont en guerre"
    if cell_id in places_assiegees(monde):
        return "la place est assiégée"
    if acheteur not in lecture.voisins(cell_id):
        return "cette terre ne touche pas le pays qui l'achèterait"
    if any(gage.cell_id == cell_id and gage.a == vendeur and set(gage.rangs) & set(rangs)
           for gage in monde.foncier.gages):
        return "cette terre est tenue en gage : elle ne se vend pas"
    return None


def _pas_d_un_prix(florins) -> int:
    return _DIX ** max(0, len(str(int(florins))) - _CHIFFRES_D_UN_PRIX)


def _arrondi(florins) -> int:
    """Un prix rond, comme il se négocie : à deux chiffres près."""
    pas = _pas_d_un_prix(florins)
    return int(round(florins / pas) * pas)


def disputes_ouvertes(lecture, acheteur, cell_id, rangs) -> tuple:
    """Les pays qui garderaient un lieu de la province à côté de l'acheteur, quand il n'y tenait rien : ces lieux vendus, chacun
    des deux aurait contre l'autre la raison de guerre d'une terre disputée (`sim/raisons.py`)."""
    tetes = {lieu.rang: lecture.tete(lieu.maitre) for lieu in lecture.monde.cells[cell_id].lieux if lieu.maitre is not None}
    if acheteur in tetes.values():
        return ()
    return tuple(sorted({tete for rang, tete in tetes.items() if rang not in rangs}))


def _estimer(revenu, annees, parts, bornes, gage, refus) -> Estimation:
    facteur = 1 + math.fsum(part for _nom, part in parts)
    if bornes is not None:
        facteur = max(bornes[0], min(bornes[1], facteur))
    return Estimation(_arrondi(revenu * annees * max(0.0, facteur) * gage), revenu,
                      tuple((nom, part) for nom, part in parts if part), refus)


def _etranger(lecture, vendeur, acheteur) -> bool:
    """Vrai quand la terre relève d'un ensemble, le Saint-Empire, dont l'acheteur n'est pas : l'investiture lui manque."""
    return not lecture.ensembles(vendeur) <= lecture.ensembles(acheteur)


def prix_demande(lecture, vendeur, acheteur, cell_id, rachat=False, regles=None) -> Estimation:
    """Ce que `vendeur` demande de sa terre à `acheteur`."""
    regles = charger_regles() if regles is None else regles
    monde, prix = lecture.monde, regles.prix
    fiche, fait = lecture.par_id[vendeur], sans_heritier(monde, vendeur, regles)
    rangs = lot_a_vendre(monde, fiche, cell_id, regles)
    refus = _refus_commun(lecture, vendeur, acheteur, cell_id, rangs)
    if refus is None and fait is None:
        if lecture.opinion(vendeur, acheteur) < prix["opinion_minimale"]:
            refus = "il vous estime trop peu pour traiter"
        elif fiche.sorte == _INSTITUTION and not rachat:
            refus = "une ville ou une Église ne vend pas ses terres"
    estime = lecture.opinion(vendeur, acheteur) / _BORNE_DE_L_OPINION
    tranquille = fait is None and not _a_court(lecture, vendeur)
    parts = [(_NOMS["bourg"], prix["bourg"] * (0 in rangs)), (_NOMS["estime"], prix["estime"] * estime),
             (_NOMS["rien_ne_presse"], prix["rien_ne_presse"] * tranquille),
             (_NOMS["empire"], prix["empire"] * _etranger(lecture, vendeur, acheteur))]
    revenu = revenu_annuel(monde, cell_id, rangs) if rangs else 0.0
    return _estimer(revenu, prix["annees"], parts, (prix["au_moins"], prix["au_plus"]),
                    regles.gage["part"] if rachat else 1, refus)


def _convoite(lecture, acheteur, vendeur, cell_id) -> bool:
    """Vrai pour une terre où l'acheteur tient déjà des lieux, ou sur laquelle il a un droit."""
    return cell_id in lecture.cellules(acheteur) or (acheteur, vendeur) in lecture.revendications


def valeur_pour(lecture, acheteur, vendeur, cell_id, rachat=False, regles=None) -> Estimation:
    """Ce que la terre de `vendeur` vaut pour `acheteur`, qu'il ait les pièces ou non."""
    regles = charger_regles() if regles is None else regles
    monde, offre = lecture.monde, regles.offre
    rangs = lot_a_vendre(monde, lecture.par_id[vendeur], cell_id, regles)
    refus = _refus_commun(lecture, vendeur, acheteur, cell_id, rangs)
    estime = lecture.opinion(acheteur, vendeur) / _BORNE_DE_L_OPINION
    parts = [(_NOMS["convoitise"], offre["convoitise"] * _convoite(lecture, acheteur, vendeur, cell_id)),
             (_NOMS["estime"], offre["estime"] * estime),
             (_NOMS["empire"], offre["empire"] * _etranger(lecture, vendeur, acheteur))]
    revenu = revenu_annuel(monde, cell_id, rangs) if rangs else 0.0
    return _estimer(revenu, offre["annees"], parts, None, regles.gage["part"] if rachat else 1, refus)


def prix_offert(lecture, acheteur, vendeur, cell_id, rachat=False, regles=None) -> Estimation:
    """Ce que `acheteur` donne de la terre que `vendeur` lui propose : sa valeur, ou ce qu'il peut réunir quand c'en est une
    bonne part."""
    regles = charger_regles() if regles is None else regles
    valeur = valeur_pour(lecture, acheteur, vendeur, cell_id, rachat, regles)
    if valeur.refus is not None:
        return valeur
    pieces = pieces_a_placer(lecture, acheteur, regles, _convoite(lecture, acheteur, vendeur, cell_id))
    if pieces >= valeur.florins:
        return valeur
    pas = _pas_d_un_prix(pieces)
    reunies = int(pieces) // pas * pas
    refus = None if reunies >= regles.offre["au_moins"] * valeur.florins else "son trésor n'y suffit pas"
    return replace(valeur, florins=reunies if refus is None else valeur.florins, refus=refus)


def pieces_a_placer(lecture, maison, regles, convoite=False) -> float:
    """Les pièces qu'un pays mettrait dans une terre : son trésor et ce qu'on lui a déjà prêté, moins les mois de dépenses
    qu'il garde ; et pour celle qu'il convoite, ce que les banquiers lui prêteraient encore."""
    from sim import dette
    monde, comptes = lecture.monde, _monnaie.charger_regles()
    propres = max(0.0, _monnaie.tresor_de(monde, maison) + _monnaie.en_route_vers(monde, maison, _monnaie.EMPRUNTS)
                  - regles.ia["mois_gardes"] * _monnaie.depenses_courantes(monde, maison, comptes))
    return propres + (dette.empruntables(monde, lecture, maison) if convoite else 0.0)


# --- Le marché -------------------------------------------------------------------------------------

def _estimation_du_marche(lecture, sorte, de, a, cell_id, rachat, regles=None) -> Estimation:
    """Le prix que l'autre pays, celui à qui la demande s'adresse, accepterait."""
    if sorte == ACHAT:
        return prix_demande(lecture, a, de, cell_id, rachat, regles)
    return prix_offert(lecture, a, de, cell_id, rachat, regles)


def verifier_marche(lecture, sorte, maison, cible, cell_id, rachat, libres, attendues=()) -> tuple:
    """`(refus, estimation)` d'un achat, d'une vente ou d'une mise en gage proposés par `maison`. `attendues` : les terres
    dont un marché attend déjà."""
    from sim.negoce import refus_de_prince
    refus = refus_de_prince(lecture, maison)
    if refus is None and (cible not in lecture.par_id or cible == maison or not lecture.traite(cible)):
        refus = "ce pays ne traite pas"
    if refus is None and (isinstance(cell_id, bool) or cell_id not in lecture.monde.cells):
        refus = f"terre inconnue : {cell_id!r}"
    if refus is not None:
        return refus, None
    estimation = _estimation_du_marche(lecture, sorte, maison, cible, cell_id, rachat)
    if estimation.refus is not None:
        return estimation.refus, estimation
    if cell_id in attendues or any(d.sorte in (ACHAT, VENTE) and d.etat == "en_attente" and d.terre["cell_id"] == cell_id
                                   and maison in (d.de, d.a) for d in lecture.monde.demandes):
        return "un marché attend déjà pour cette terre", estimation
    if sorte == ACHAT and libres < estimation.florins:
        return _monnaie.refus_faute_de_pieces(estimation.florins, libres), estimation
    return None, estimation


def proposer(monde, sorte, maison, cible, cell_id, rachat, florins) -> None:
    from sim import diplomatie
    lecture = diplomatie.Lecture(monde)
    if verifier_marche(lecture, sorte, maison, cible, cell_id, rachat, _monnaie.tresor_de(monde, maison))[0] is None:
        diplomatie._demander(monde, sorte, maison, cible, terre={"cell_id": cell_id, "florins": florins, "rachat": rachat})


def cotes(demande) -> tuple:
    """`(vendeur, acheteur)` d'une demande de marché."""
    return (demande.a, demande.de) if demande.sorte == ACHAT else (demande.de, demande.a)


def refus_de_conclure(lecture, demande, avec_les_pieces=True) -> str | None:
    """Pourquoi le marché d'une demande ne peut plus se faire, quelle que soit la réponse."""
    monde, (vendeur, acheteur), terre = lecture.monde, cotes(demande), demande.terre
    if vendeur not in lecture.par_id or acheteur not in lecture.par_id:
        return "un des deux pays n'est plus"
    rangs = lot_a_vendre(monde, lecture.par_id[vendeur], terre["cell_id"], charger_regles())
    refus = _refus_commun(lecture, vendeur, acheteur, terre["cell_id"], rangs)
    if refus is None and avec_les_pieces and _monnaie.tresor_de(monde, acheteur) < terre["florins"]:
        refus = "l'acheteur n'a plus les pièces"
    return refus


def verifier_reponse(lecture, demande, libres) -> tuple:
    """`(refus, florins)` de celui à qui la demande s'adresse et qui l'accepterait : ce qu'il en paierait."""
    (_vendeur, acheteur), prix = cotes(demande), demande.terre["florins"]
    refus = refus_de_conclure(lecture, demande, avec_les_pieces=acheteur != demande.a)
    if refus is not None or acheteur != demande.a:
        return refus, 0
    return (None if libres >= prix else _monnaie.refus_faute_de_pieces(prix, libres)), prix


def peser_un_marche(lecture, demande) -> dict:
    """`{accepte, total, raisons}` : ce que l'IA pense du prix, en points de ce qu'elle en voulait."""
    terre, estimer = demande.terre, prix_demande if demande.sorte == ACHAT else valeur_pour
    voulu = estimer(lecture, demande.a, demande.de, terre["cell_id"], terre["rachat"])
    if voulu.refus is not None or not voulu.florins:
        return {"accepte": False, "total": float(-_BORNE_DE_L_OPINION), "raisons": []}
    ecart = (terre["florins"] - voulu.florins) / voulu.florins
    total = (ecart if demande.sorte == ACHAT else -ecart) * _BORNE_DE_L_OPINION
    return {"accepte": total >= -_TOLERANCE * _BORNE_DE_L_OPINION, "total": total,
            "raisons": [{"regle": "prix", "nom": "Prix", "points": total}]}


def conclure(monde, demande) -> None:
    """Les pièces partent vers le trésor du vendeur, la terre change de maître ; un gage garde le droit de la reprendre."""
    from sim import diplomatie, guerre, tenures
    regles, terre, (vendeur, acheteur) = charger_regles(), demande.terre, cotes(demande)
    par_id, cid = tenures.registre(monde).par_id, terre["cell_id"]
    rangs = lot_a_vendre(monde, par_id[vendeur], cid, regles)
    _monnaie.offrir(monde, acheteur, vendeur, terre["florins"], _monnaie.TERRES)
    guerre.transmettre(monde, cid, vendeur, acheteur, rangs)
    gage = None
    if terre["rachat"]:
        gage = demande.identifiant
        monde.foncier.gages = [*monde.foncier.gages, Gage(
            gage, cid, rangs, vendeur, acheteur, terre["florins"], monde.ticks_ecoules,
            monde.ticks_ecoules + _ticks(regles.gage["annees"] * _constantes.CALENDAR_DAYS_PER_YEAR))]
    _noter_la_vente(monde, cid, rangs, vendeur, acheteur, terre["florins"], gage)
    diplomatie._retenir(monde, [(vendeur, acheteur, diplomatie.TERRE_VENDUE), (acheteur, vendeur, diplomatie.TERRE_VENDUE)])


def _noter_la_vente(monde, cell_id, rangs, de, a, florins, gage) -> None:
    monde.foncier.ventes = [*monde.foncier.ventes, {
        "tick": monde.ticks_ecoules, "cell_id": cell_id, "rangs": list(rangs), "de": de, "a": a, "florins": florins,
        "gage": gage}]


# --- Le gage ------------------------------------------------------------------------------------------

def _tient_encore(monde, gage) -> bool:
    lieux = monde.cells[gage.cell_id].lieux
    return all(lieux[rang].maitre == gage.a for rang in gage.rangs)


def verifier_rachat(lecture, maison, identifiant, libres, rachetes=()) -> tuple:
    """`(refus, gage)` d'une terre engagée que `maison` reprend, au prix où elle l'a engagée."""
    monde = lecture.monde
    etat = foncier_de(monde)
    gages = () if etat is None else etat.gages
    gage = next((g for g in gages if g.identifiant == identifiant and g.de == maison), None)
    if gage is None:
        return "vous n'avez pas de terre en gage sous ce numéro", None
    if identifiant in rachetes:
        return "cette terre se reprend déjà", gage
    if gage.a in lecture.ennemis(maison):
        return "vos pays sont en guerre", gage
    if not _tient_encore(monde, gage):
        return "celui qui tenait votre gage l'a perdu", gage
    return (None if libres >= gage.florins else _monnaie.refus_faute_de_pieces(gage.florins, libres)), gage


def racheter(monde, maison, identifiant) -> None:
    from sim import diplomatie, guerre
    refus, gage = verifier_rachat(diplomatie.Lecture(monde), maison, identifiant, _monnaie.tresor_de(monde, maison))
    if refus is not None:
        return
    _monnaie.offrir(monde, maison, gage.a, gage.florins, _monnaie.TERRES)
    guerre.transmettre(monde, gage.cell_id, gage.a, maison, gage.rangs)
    monde.foncier.gages = [g for g in monde.foncier.gages if g.identifiant != identifiant]
    _noter_la_vente(monde, gage.cell_id, gage.rangs, gage.a, maison, gage.florins, None)


def avancer(monde) -> None:
    """Un gage dont le délai passe, ou que son preneur a perdu, s'éteint : la terre reste à qui la tient."""
    etat = foncier_de(monde)
    if etat is None or not etat.gages:
        return
    gardes = [g for g in etat.gages if monde.ticks_ecoules < g.fin and _tient_encore(monde, g)]
    if len(gardes) != len(etat.gages):
        etat.gages = gardes
