"""Les consignes d'une ville dessinée : ce que son maître veut quand il n'y est pas.

Trois réponses données une fois, par un geste que l'IA fait aussi : quel métier passe d'abord, combien de jours de
grain aucun chantier ne touche, et ce que les syndics font sans demander. `World.consignes` ne garde que celles qu'un
maître a données ; une ville sans consigne suit celles des données, et une ville prise oublie celles de l'ancien
maître : le tick n'a jamais à relire à qui elle est.

Une consigne ne bâtit, ne paie ni ne nourrit personne : les métiers lisent quels ateliers embauchent (`sim.metiers`),
les chantiers lisent la réserve (`sim.cite`), et les syndics déposent les gestes du maître, jugés comme les siens
(`sim.ia`).
"""
from dataclasses import dataclass, replace
import functools
from pathlib import Path
import tomllib
from types import SimpleNamespace

import sim.constants as _constantes
from sim.model import _NoBadSpatialField

_CHEMIN = Path(__file__).parents[1] / "data" / "consignes.toml"
D_ABORD, RESERVE, SYNDICS = "d_abord", "reserve", "syndics"
CONSIGNES = (D_ABORD, RESERVE, SYNDICS)
ATELIERS, MAISONS, OUVRAGES, SECOURS = "ateliers", "maisons", "ouvrages", "secours"
CONFIES = (ATELIERS, MAISONS, OUVRAGES, SECOURS)


class ConsignesInvalides(ValueError):
    """Une donnée des consignes que le monde refuse, avec sa raison."""


# ---------- Les données ----------

def _entier(valeur, nul=False):
    return isinstance(valeur, int) and not isinstance(valeur, bool) and (valeur > 0 or nul and valeur == 0)


def lire_regles(document):
    """Valide un document déjà lu : chaque consigne a ses mots et ses choix, et le défaut en fait partie."""
    for cle in (*CONSIGNES, "livre", "defaut"):
        if not isinstance(document.get(cle), dict):
            raise ConsignesInvalides(f"consignes.toml : table {cle} absente")
    if set(document[SYNDICS]) != set(CONFIES):
        raise ConsignesInvalides(f"syndics : {', '.join(CONFIES)} attendus, reçu {', '.join(sorted(document[SYNDICS]))}")
    for ou, table in ((D_ABORD, document[D_ABORD]), (RESERVE, document[RESERVE]), *((f"{SYNDICS}.{q}", document[SYNDICS][q]) for q in CONFIES)):
        for mot in ("nom", "dit"):
            if not isinstance(table.get(mot), str) or not table[mot]:
                raise ConsignesInvalides(f"{ou}.{mot} : des mots attendus, reçu {table.get(mot)!r}")
    if not _entier(document[D_ABORD].get("foyers_de_renfort")):
        raise ConsignesInvalides(f"d_abord.foyers_de_renfort : un nombre de foyers attendu, reçu {document[D_ABORD].get('foyers_de_renfort')!r}")
    for cle in ("gestes", "malheurs"):
        if not _entier(document["livre"].get(cle)):
            raise ConsignesInvalides(f"livre.{cle} : un nombre de lignes attendu, reçu {document['livre'].get(cle)!r}")
    jours = document[RESERVE].get("jours")
    if not isinstance(jours, list) or not jours or jours[0] != 0 or not all(_entier(j, nul=True) for j in jours) or jours != sorted(set(jours)):
        raise ConsignesInvalides(f"reserve.jours : des jours croissants à partir de 0 attendus, reçu {jours!r}")
    regles, defaut = SimpleNamespace(**document), document["defaut"]
    for consigne in CONSIGNES:
        raison = _refus_de_la_valeur(regles, consigne, defaut.get(consigne))
        if raison is not None:
            raise ConsignesInvalides(f"defaut.{consigne} : {raison}")
    return regles


@functools.lru_cache(maxsize=None)
def charger_regles():
    """Les consignes possibles, lues et vérifiées une fois."""
    with open(_CHEMIN, "rb") as fichier:
        return lire_regles(tomllib.load(fichier))


# ---------- L'état ----------

@dataclass(frozen=True)
class Consignes(_NoBadSpatialField):
    """Ce qu'un maître a demandé à sa ville. `d_abord` : l'usage de l'atelier servi d'abord, ou vide.

    `reserve` : en jours de la ration du bourg. `syndics` : ce qu'ils font seuls, dans l'ordre des données.
    `depuis` : consigne → le tick où elle a été donnée ; celles qu'il n'a pas données suivent les données.
    """

    d_abord: str
    reserve: int
    syndics: tuple
    depuis: tuple = ()

    def en_document(self) -> dict:
        return {D_ABORD: self.d_abord, RESERVE: self.reserve, SYNDICS: list(self.syndics), "depuis": dict(self.depuis)}


def _bourg(monde, cell_id):
    cellule = monde.cells.get(cell_id)
    return None if cellule is None else next((l for l in cellule.lieux if l.rang == 0), None)


def lire(monde, cell_id):
    """Les consignes que suit cette ville : celles que son maître a données, sinon celles des données."""
    defaut = charger_regles().defaut
    return getattr(monde, "consignes", {}).get(cell_id) or Consignes(
        defaut[D_ABORD], defaut[RESERVE], tuple(q for q in CONFIES if q in defaut[SYNDICS]))


def reserve_kg(monde, cell_id) -> float:
    """Le grain auquel les chantiers de cette ville ne touchent pas : tant de jours de la ration du bourg."""
    bourg, jours = _bourg(monde, cell_id), lire(monde, cell_id).reserve
    if bourg is None or not jours:
        return 0.0
    ration = _constantes.consommation_kg_par_habitant_par_tick(_constantes.MARCHANDISE_NOURRITURE) / _constantes.TICK_DURATION_DAYS
    return jours * ration * bourg.population


# ---------- Le geste ----------

def _refus_de_la_valeur(regles, consigne, valeur):
    from sim.metiers import charger_regles as regles_des_metiers
    if consigne == D_ABORD:
        ateliers = regles_des_metiers().ateliers
        if not isinstance(valeur, str) or valeur and valeur not in ateliers:
            return f"métier inconnu : {valeur!r} (vide, {', '.join(ateliers)})"
    elif consigne == RESERVE:
        if not _entier(valeur, nul=True) or valeur not in regles.reserve["jours"]:
            return f"réserve inconnue : {valeur!r} ({', '.join(str(j) for j in regles.reserve['jours'])} jours)"
    elif not isinstance(valeur, (list, tuple)) or not all(isinstance(q, str) and q in CONFIES for q in valeur) or len(set(valeur)) != len(valeur):
        return f"syndics : une liste parmi {', '.join(CONFIES)} attendue, reçu {valeur!r}"
    return None


def verifier(monde, maison, cell_id, consigne, valeur):
    """Pourquoi ce maître ne peut pas donner cette consigne à cette ville, ou None. Rien n'est écrit."""
    from sim.cite import lire_cite
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        return f"maison inconnue ou mal formée : {maison!r}"
    if lire_cite(monde, cell_id) is None:
        return f"aucune ville dessinée dans la cellule {cell_id!r} : elle ne suit pas de consigne"
    if _bourg(monde, cell_id).maitre != maison:
        return f"pas sur vos terres : le bourg de la cellule {cell_id} est à {_bourg(monde, cell_id).maitre!r}"
    if consigne not in CONSIGNES:
        return f"consigne inconnue : {consigne!r} ({', '.join(CONSIGNES)})"
    return _refus_de_la_valeur(charger_regles(), consigne, valeur)


def donner(monde, cell_id, consigne, valeur):
    """Écrit la consigne, jugée au dépôt : celles que le maître n'a jamais données restent celles des données."""
    avant = lire(monde, cell_id)
    valeur = tuple(q for q in CONFIES if q in valeur) if consigne == SYNDICS else valeur
    depuis = tuple(sorted({**dict(avant.depuis), consigne: monde.ticks_ecoules}.items()))
    monde.consignes = {**getattr(monde, "consignes", {}), cell_id: replace(avant, depuis=depuis, **{consigne: valeur})}


def oublier(monde, cell_id):
    """La place est prise : la ville ne suit plus les consignes de son ancien maître."""
    if cell_id in getattr(monde, "consignes", {}):
        monde.consignes = {cid: c for cid, c in monde.consignes.items() if cid != cell_id}


# ---------- Ce que le service donne ----------

def document_des_consignes(monde, cell_id) -> dict:
    """Les consignes d'aujourd'hui, leurs mots et leurs choix, celles déposées pour le tick suivant comprises.

    `depuis` : le tick où le maître l'a donnée, ou None s'il ne l'a jamais fait. `demain` : ce qu'elle sera au tick
    suivant, quand un dépôt l'attend, sinon None.
    """
    from sim.intentions import DonnerUneConsigne
    from sim.metiers import charger_regles as regles_des_metiers
    regles, ici, metiers = charger_regles(), lire(monde, cell_id), regles_des_metiers()
    demain = {i.consigne: i.valeur for i in monde.intentions_en_attente if isinstance(i, DonnerUneConsigne) and i.cell_id == cell_id}
    depuis = dict(ici.depuis)

    def fiche(consigne, valeur, choix):
        attendue = demain.get(consigne)
        return {"consigne": consigne, "valeur": valeur, "demain": list(attendue) if isinstance(attendue, tuple) else attendue,
                "depuis": depuis.get(consigne), "choix": choix}

    return {
        D_ABORD: fiche(D_ABORD, ici.d_abord, [{"valeur": "", "nom": "Aucun"}] + [{"valeur": u, "nom": a["metier_dit"]} for u, a in metiers.ateliers.items()])
        | {"nom": regles.d_abord["nom"], "dit": regles.d_abord["dit"]},
        RESERVE: fiche(RESERVE, ici.reserve, [{"valeur": j} for j in regles.reserve["jours"]])
        | {"nom": regles.reserve["nom"], "dit": regles.reserve["dit"], "kg": reserve_kg(monde, cell_id)},
        SYNDICS: fiche(SYNDICS, list(ici.syndics), [{"valeur": q, "nom": regles.syndics[q]["nom"], "dit": regles.syndics[q]["dit"]} for q in CONFIES])}
