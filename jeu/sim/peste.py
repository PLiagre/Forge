"""La peste : une vague qui naît quelque part, passe de terre en terre par ce qui circule, tue, puis s'éteint.

Le jour et le lieu de sa naissance se tirent de la graine du monde ; entre deux vagues, elle ne coûte qu'une comparaison par
tick. Dans une terre, elle couche une part des habitants pendant un temps : ils ne travaillent pas, et une part d'entre eux
meurt, par la mortalité du moteur et sous un modificateur qui dit sa cause. Elle passe par les routes, à la mesure de ce
qu'elles portent, par les marchands de la veille, par les convois des vassaux et par les armées.

Chaque terre a, pour chaque vague, une résistance tirée une fois ; chaque jour passé au contact l'entame, et la terre tombe
malade quand il n'en reste rien. Le tirage d'une terre ne dépend donc ni des autres terres, ni des gestes.

`fermer_une_province` est le seul geste : rien n'entre dans une province fermée ni n'en sort, sauf une armée.
Les chiffres et leurs bornes : `data/peste.toml`. Les règles : MODELE.md, « La peste ».
"""
from dataclasses import dataclass, field, replace
import functools
import math
from pathlib import Path
import random
import tomllib
from types import SimpleNamespace

import sim.constants as _constantes
from sim import modificateurs as _modificateurs
from sim.model import _NoBadSpatialField

_CHEMIN = Path(__file__).parents[1] / "data" / "peste.toml"
ROUTE, COMMERCE, CONVOI, ARMEE = "route", "commerce", "convoi", "armee"
VOIES = (ROUTE, COMMERCE, CONVOI, ARMEE)
MORT, RECOLTE = "mort_ordinaire", "recolte"
SOURCE, SOURCE_DE_LA_FERMETURE = "maladie", "loi"
POSE_DE_LA_FERMETURE = "province-fermee"
_DECIMALES = 9
_DECIMALES_D_UN_EFFET = 6
# (table, clé) → (le moins, le plus, entier attendu).
_BORNES = {
    ("retour", "manquee_terres"): (0, 1000, True),
    ("terre", "jours"): (10, 365, True), ("terre", "couche"): (0, 0.5, False), ("terre", "tue"): (0, 1, False),
    ("terre", "epargne_ans"): (0, 60, False), ("terre", "habitants_au_moins"): (1, 100_000, True),
    ("passage", "route"): (0, 1, False), ("passage", "route_kg"): (1, 1e9, False), ("passage", "commerce"): (0, 1, False),
    ("passage", "convoi"): (0, 1, False), ("passage", "convoi_jours"): (0, 365, True), ("passage", "armee"): (0, 1, False),
    ("passage", "armee_jours"): (1, 365, True), ("passage", "vague_jours"): (30, 3650, True),
    ("fermeture", "jours"): (1, 365, True), ("fermeture", "recolte"): (0, 0.5, False), ("ia", "reserve_jours"): (0, 365, True),
}
_BORNES_DU_RETOUR = {"premiere_ans": (1, 6), "suivante_ans": (1, 60), "manquee_ans": (0.1, 6)}


class PesteInvalide(ValueError):
    """Une donnée de la peste que le monde refuse, avec le champ qu'elle nomme."""


def _dans_ses_bornes(valeur, ou, moins, plus, entier=False):
    if type(valeur) not in ((int,) if entier else (int, float)) or not moins <= valeur <= plus:
        raise PesteInvalide(f"{ou} : {'entier' if entier else 'nombre'} de {moins} à {plus} attendu ; reçu {valeur!r}")


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : chaque chiffre est là, et dans ses bornes."""
    for (table, cle), (moins, plus, entier) in _BORNES.items():
        _dans_ses_bornes(document.get(table, {}).get(cle), f"{table}.{cle}", moins, plus, entier)
    for cle, (moins, plus) in _BORNES_DU_RETOUR.items():
        ans = document.get("retour", {}).get(cle)
        if not isinstance(ans, list) or not ans or ans != [ans[0], ans[-1]]:
            raise PesteInvalide(f"retour.{cle} : deux nombres d'années attendus ; reçu {ans!r}")
        for valeur in ans:
            _dans_ses_bornes(valeur, f"retour.{cle}", moins, plus)
        if ans[0] > ans[-1]:
            raise PesteInvalide(f"retour.{cle} : le plus tôt avant le plus tard, attendu ; reçu {ans!r}")
    for nom, ou in ((document.get("nom"), "nom"), (document.get("fermeture", {}).get("nom"), "fermeture.nom")):
        if not isinstance(nom, str) or not nom.strip():
            raise PesteInvalide(f"{ou} : un nom attendu")
    return SimpleNamespace(**document)


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    with open(_CHEMIN, "rb") as fichier:
        return lire_regles(tomllib.load(fichier))


# ---------- L'état ----------

@dataclass(frozen=True)
class Foyer(_NoBadSpatialField):
    """La peste d'une terre : de quand à quand, ceux qu'elle couche et ceux qu'elle tue, d'où elle est venue et par où.

    `de` et `voie` valent None là où la vague est née. `liens` : ce qui part de la terre, `(cell_id, voie, chance par jour,
    jours de route)`, tel qu'au jour où elle est tombée malade. `couches` : dans une ville dessinée, `(lot, malades)`.
    """

    cell_id: int
    debut: int
    fin: int
    malades: int
    morts: int
    de: int | None
    voie: str | None
    liens: tuple = ()
    couches: tuple = ()

    def en_document(self) -> dict:
        return {"cell_id": self.cell_id, "debut": self.debut, "fin": self.fin, "malades": self.malades, "morts": self.morts,
                "de": self.de, "voie": self.voie, "liens": [list(l) for l in self.liens], "couches": [list(c) for c in self.couches]}


@dataclass
class Peste(_NoBadSpatialField):
    """La peste du monde. Hors d'une vague, seuls `vagues` et `prochaine` comptent, et les foyers éteints, qui épargnent leur terre."""

    prochaine: int                                  # Le tick où naît la vague suivante.
    vagues: int = 0                                 # Combien sont nées.
    debut: int | None = None                        # Le tick où est née celle qui court ; None entre deux vagues.
    foyers: dict = field(default_factory=dict)      # cell_id → son dernier foyer.
    restes: dict = field(default_factory=dict)      # cell_id → ce qui reste de sa résistance à cette vague.
    porteuses: dict = field(default_factory=dict)   # armée → (le tick où elle ne porte plus rien, la terre où elle l'a prise).
    fermees: dict = field(default_factory=dict)     # cell_id → le tick où la province se rouvre.

    def en_document(self) -> dict:
        return {"prochaine": self.prochaine, "vagues": self.vagues, "debut": self.debut,
                "foyers": [f.en_document() for _cid, f in sorted(self.foyers.items())],
                "restes": sorted([cid, reste] for cid, reste in self.restes.items()),
                "porteuses": sorted([armee, *porte] for armee, porte in self.porteuses.items()),
                "fermees": sorted([cid, fin] for cid, fin in self.fermees.items())}


def _en_ticks(jours) -> int:
    return max(1, round(jours / _constantes.TICK_DURATION_DAYS))


def en_cours(monde) -> bool:
    """Une vague court dans le monde."""
    peste = getattr(monde, "peste", None)
    return peste is not None and peste.debut is not None


def foyer_actif(monde, cell_id) -> Foyer | None:
    """La peste qui couche des gens de cette terre aujourd'hui, ou None."""
    peste = getattr(monde, "peste", None)
    foyer = peste.foyers.get(cell_id) if peste is not None else None
    return foyer if foyer is not None and foyer.debut <= monde.ticks_ecoules < foyer.fin else None


def morts_a_ce_jour(monde, foyer) -> int:
    """Ceux qu'elle a déjà tués dans cette terre : tous, une fois passée."""
    passes = min(monde.ticks_ecoules, foyer.fin) - foyer.debut
    return round(foyer.morts * max(0, passes) / (foyer.fin - foyer.debut))


def provinces_fermees(monde) -> frozenset:
    """Les provinces dont les chemins sont fermés aujourd'hui."""
    peste = getattr(monde, "peste", None)
    return frozenset(peste.fermees) if peste is not None and peste.fermees else frozenset()


def _voisines(monde, cell_id) -> list:
    from sim.engine import _voisines_terrestres
    return sorted(set(_voisines_terrestres(monde).get(cell_id, ())) - {cell_id})


def a_ses_portes(monde, cell_id) -> list:
    """Les foyers des terres voisines par la route, la plus malade d'abord."""
    if not en_cours(monde):
        return []
    foyers = [f for f in (foyer_actif(monde, voisine) for voisine in _voisines(monde, cell_id)) if f is not None]
    return sorted(foyers, key=lambda f: (-f.malades, f.cell_id))


# ---------- Ce qu'elle fait à une terre ----------

def _liens(monde, cell_id) -> tuple:
    """Ce qui part d'une terre et peut porter la peste : ses routes, et les convois que ses seigneurs doivent à leur suzerain."""
    from sim.engine import _capacite_transport_arete_kg, _index_aretes
    passage, liens, aretes = charger_regles().passage, [], _index_aretes(monde)
    for voisine in _voisines(monde, cell_id):
        kg = _capacite_transport_arete_kg(monde, cell_id, voisine, aretes)
        if kg > 0:
            liens.append((voisine, ROUTE, round(passage["route"] * min(1.0, kg / passage["route_kg"]), _DECIMALES), 0))
    routes = getattr(getattr(monde, "dus_des_vassaux", None), "routes", None) or {}
    if routes:
        sieges, par_jours = {m.id: m.cell_id for m in monde.maisons}, {}
        for vassal, (suzerain, jours) in routes.items():
            la_bas = sieges.get(suzerain)
            if sieges.get(vassal) == cell_id and la_bas not in (None, cell_id) and jours <= passage["convoi_jours"]:
                par_jours[la_bas, jours] = par_jours.get((la_bas, jours), 0) + 1
        liens.extend((la_bas, CONVOI, round(passage["convoi"] * convois, _DECIMALES), _en_ticks(jours))
                     for (la_bas, jours), convois in sorted(par_jours.items()))
    return tuple(liens)


def _couches(monde, cell_id) -> tuple:
    """Dans une ville dessinée, les malades de chaque maison, à la part de ses gens ; ailleurs, rien."""
    from sim import cite, quartiers
    from sim.foyers import ranger_en_foyers
    ville = cite.lire_cite(monde, cell_id)
    bourg = next((l for l in monde.cells[cell_id].lieux if l.rang == 0), None)
    if ville is None or bourg is None or bourg.population <= 0:
        return ()
    loges, couche = quartiers.relever(ville, ranger_en_foyers(bourg.population).nombre).loges, charger_regles().terre["couche"]
    malades = ((lot, round(foyers * _constantes.TAILLE_FOYER * couche)) for lot, foyers in sorted(loges.items()))
    return tuple((lot, gens) for lot, gens in malades if gens)


def _coucher(monde, cell_id, de, voie) -> None:
    """La terre tombe malade : ses morts et ses bras perdus sont deux modificateurs qui disent leur cause et passent avec elle."""
    regles, tick, peste = charger_regles(), monde.ticks_ecoules, monde.peste
    terre, population = regles.terre, monde.cells[cell_id].population
    ticks = _en_ticks(terre["jours"])
    part = terre["couche"] * terre["tue"]
    # Le taux de chaque tick qui, tenu jusqu'au bout, laisse cette part des habitants dans la tombe.
    par_tick = 1 - (1 - part) ** (1 / ticks)
    peste.foyers[cell_id] = Foyer(cell_id, tick, tick + ticks, round(population * terre["couche"]), round(population * part),
                                  de, voie, _liens(monde, cell_id), _couches(monde, cell_id))
    peste.restes.pop(cell_id, None)
    _poser(monde, cell_id, SOURCE, regles.nom, MORT, par_tick / _constantes.morts_ordinaires_par_habitant_par_tick(), tick + ticks)
    _poser(monde, cell_id, SOURCE, regles.nom, RECOLTE, -terre["couche"], tick + ticks)


def _poser(monde, cell_id, sorte, nom, grandeur, valeur, fin, identifiant=None) -> None:
    valeur = round(valeur, _DECIMALES_D_UN_EFFET)
    if valeur:
        tick = monde.ticks_ecoules
        pose = _modificateurs.Pose(identifiant or f"peste-{grandeur}", nom, grandeur, valeur, f"{sorte}:{cell_id}-peste",
                                   ("cellule", cell_id), tick, fin)
        monde.modificateurs = sorted([*monde.modificateurs, pose], key=_modificateurs._ordre)


# ---------- Le jour ----------

def _attendre(graine, vague, cle) -> int:
    """Les ticks avant la vague de ce rang : `cle` dit entre quelles années de `[retour]`."""
    ans = charger_regles().retour[cle]
    hasard = random.Random(f"{graine}:peste:{vague}")
    return _en_ticks(hasard.uniform(ans[0], ans[-1]) * _constantes.CALENDAR_DAYS_PER_YEAR)


def _prenable(monde, cell_id) -> bool:
    """Une terre assez peuplée, que rien n'épargne."""
    cellule, foyer, terre = monde.cells.get(cell_id), monde.peste.foyers.get(cell_id), charger_regles().terre
    if cellule is None or cellule.population < terre["habitants_au_moins"]:
        return False
    epargne = _en_ticks(terre["epargne_ans"] * _constantes.CALENDAR_DAYS_PER_YEAR) if terre["epargne_ans"] else 0
    return foyer is None or monde.ticks_ecoules >= foyer.fin + epargne


def _naitre(monde, graine) -> None:
    """La vague naît dans une terre qui a des routes, tirée à la mesure de ses habitants."""
    from sim.engine import _voisines_terrestres
    peste, voisines = monde.peste, _voisines_terrestres(monde)
    terres = [cid for cid in sorted(monde.cells) if voisines.get(cid) and _prenable(monde, cid)]
    if not terres:
        peste.prochaine = monde.ticks_ecoules + _attendre(graine, peste.vagues, "manquee_ans")
        return
    peste.vagues += 1
    peste.debut, peste.restes, peste.porteuses = monde.ticks_ecoules, {}, {}
    designe = random.Random(f"{graine}:peste:{peste.vagues}:foyer").randrange(sum(monde.cells[cid].population for cid in terres))
    for cid in terres:
        designe -= monde.cells[cid].population
        if designe < 0:
            _coucher(monde, cid, None, None)
            return


def _contacts(monde) -> dict:
    """terre saine → {(terre malade, voie) → chance du jour}, au plus fort de la vague."""
    peste, tick, passage, contacts = monde.peste, monde.ticks_ecoules, charger_regles().passage, {}
    fermees = peste.fermees

    def toucher(cell_id, de, voie, chance):
        if chance > 0 and cell_id != de:
            par_voie = contacts.setdefault(cell_id, {})
            par_voie[de, voie] = par_voie.get((de, voie), 0.0) + chance

    for cid, foyer in sorted(peste.foyers.items()):
        if foyer.debut < peste.debut or cid in fermees:
            continue
        for la_bas, voie, chance, ticks in foyer.liens:
            # Un convoi porte la peste du jour où il est parti.
            if foyer.debut + ticks <= tick < foyer.fin + ticks and la_bas not in fermees:
                toucher(la_bas, cid, voie, chance)
    hier = monde.flux.jours.get(tick - 1) if getattr(monde, "flux", None) else None
    for (de, a), kg in sorted(hier.commerce.items()) if hier is not None else ():
        if kg > 0 and de not in fermees and a not in fermees and foyer_actif(monde, de) is not None:
            toucher(a, de, COMMERCE, passage["commerce"])
    # Une armée la prend où elle campe et la porte où elle va, provinces fermées comprises.
    porteuses = {}
    for armee in sorted(getattr(monde, "armees", ()), key=lambda a: a.identifiant):
        porte = peste.porteuses.get(armee.identifiant)
        if foyer_actif(monde, armee.cell_id) is not None:
            porte = (tick + _en_ticks(passage["armee_jours"]), armee.cell_id)
        if porte is not None and tick < porte[0]:
            porteuses[armee.identifiant] = porte
            toucher(armee.cell_id, porte[-1], ARMEE, passage["armee"])
    peste.porteuses = porteuses
    return contacts


def _passer(monde, graine) -> None:
    """Chaque contact entame la résistance des terres saines ; celles qui n'en ont plus tombent malades."""
    peste = monde.peste
    force = 1 - (monde.ticks_ecoules - peste.debut) / _en_ticks(charger_regles().passage["vague_jours"])
    if force <= 0:
        return
    tombees = []
    for cid, par_voie in sorted(_contacts(monde).items()):
        reste = peste.restes.get(cid)
        if reste is None:
            if not _prenable(monde, cid):
                continue
            # Une résistance de loi exponentielle : la chance d'un jour est la même chaque jour, comme si l'on tirait à neuf.
            reste = -math.log(1 - random.Random(f"{graine}:peste:{peste.vagues}:{cid}").random())
        reste = round(reste - force * math.fsum(par_voie.values()), _DECIMALES)
        if reste > 0:
            peste.restes[cid] = reste
        else:
            tombees.append((cid, *max(par_voie, key=lambda cle: (par_voie[cle], cle))))
    for cid, de, voie in tombees:
        _coucher(monde, cid, de, voie)


def _garder_les_barrieres(monde) -> None:
    """Une province fermée le reste tant que la peste est chez elle ou à ses portes, puis se rouvre seule."""
    tick, garde = monde.ticks_ecoules, _en_ticks(charger_regles().fermeture["jours"])
    for cid, fin in sorted(monde.peste.fermees.items()):
        if foyer_actif(monde, cid) is not None or a_ses_portes(monde, cid):
            monde.peste.fermees[cid] = tick + garde
        elif tick >= fin:
            rouvrir(monde, cid)


def avancer(monde) -> None:
    """Un jour de peste. Hors d'une vague : une comparaison. Un monde bâti à la main, sans graine, n'en connaît pas."""
    graine = getattr(monde, "graine_des_villes", None)
    if graine is None:
        return
    if monde.peste is None:
        monde.peste = Peste(monde.ticks_ecoules + _attendre(graine, 0, "premiere_ans"))
    peste = monde.peste
    if peste.debut is None:
        if monde.ticks_ecoules >= peste.prochaine:
            _naitre(monde, graine)
    else:
        _passer(monde, graine)
        if all(foyer.fin <= monde.ticks_ecoules for foyer in peste.foyers.values()):
            prises = sum(foyer.debut >= peste.debut for foyer in peste.foyers.values())
            manquee = prises < charger_regles().retour["manquee_terres"]
            peste.debut, peste.restes, peste.porteuses = None, {}, {}
            peste.prochaine = monde.ticks_ecoules + _attendre(graine, peste.vagues, "manquee_ans" if manquee else "suivante_ans")
    if peste.fermees:
        _garder_les_barrieres(monde)


# ---------- Le geste ----------

def verifier_fermeture(monde, maison, cell_id, fermee) -> str | None:
    """Pourquoi la maison ne peut pas fermer ou rouvrir cette province aujourd'hui, ou None."""
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        return f"maison inconnue ou mal formée : {maison!r}"
    if type(fermee) is not bool:
        return f"fermee : vrai ou faux attendu, reçu {fermee!r}"
    if type(cell_id) is not int or cell_id not in monde.cells:
        return f"cellule absente : {cell_id!r}"
    bourg = next((l for l in monde.cells[cell_id].lieux if l.rang == 0), None)
    if getattr(bourg, "maitre", None) != maison:
        return f"ce lieu n'est pas à toi : {getattr(bourg, 'maitre', None)}"
    if cell_id in provinces_fermees(monde):
        return "la province est déjà fermée" if fermee else None
    if not fermee:
        return "la province est déjà ouverte"
    return None if en_cours(monde) else "aucune peste ne court"


def fermer(monde, cell_id) -> None:
    """Ferme les chemins de la province. Ceux qui les gardent manquent aux champs tant qu'elle est fermée."""
    if cell_id in provinces_fermees(monde) or not en_cours(monde):
        return
    regles = charger_regles().fermeture
    monde.peste.fermees[cell_id] = monde.ticks_ecoules + _en_ticks(regles["jours"])
    _poser(monde, cell_id, SOURCE_DE_LA_FERMETURE, regles["nom"], RECOLTE, -regles["recolte"], None, POSE_DE_LA_FERMETURE)


def rouvrir(monde, cell_id) -> None:
    if monde.peste is not None and monde.peste.fermees.pop(cell_id, None) is not None:
        monde.modificateurs = [p for p in monde.modificateurs
                               if (p.identifiant, p.cible) != (POSE_DE_LA_FERMETURE, ("cellule", cell_id))]


def a_fermer(monde) -> frozenset:
    """Les terres saines et ouvertes qui ont la peste à leurs portes : là où l'IA pèse le geste."""
    if not en_cours(monde):
        return frozenset()
    voisines = {v for cid in monde.peste.foyers if foyer_actif(monde, cid) is not None for v in _voisines(monde, cid)}
    return frozenset(v for v in voisines - provinces_fermees(monde) if _prenable(monde, v))
