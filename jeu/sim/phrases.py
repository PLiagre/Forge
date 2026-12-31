"""Un nom propre dans une phrase : l'article d'un pays, ses contractions, et l'accord du verbe.

La carte écrit « France » ; une phrase écrit « la France », « au Portugal », « des Ottomans ». L'article d'un nom est
celui de son premier mot dans `data/articles.toml` ; un nom qui n'y est pas n'en prend pas : une ville, ou une maison
qu'on ne connaît que par son nom.
"""
import functools
from pathlib import Path
import tomllib

from sim.noms import _de_la_province

_CHEMIN = Path(__file__).parents[1] / "data" / "articles.toml"
LA, LE, ELIDE, LES, AUCUN = "la", "le", "l'", "les", "aucun"
ARTICLES = (LA, LE, ELIDE, LES, AUCUN)
_CONTRACTIONS = {"à": {LE: "au ", LES: "aux "}, "de": {LE: "du ", LES: "des "}}


class ArticlesInvalides(ValueError):
    """Une donnée des articles que le monde refuse, avec ce qu'elle nomme."""


def lire_articles(document) -> dict:
    """Valide un document déjà lu et rend l'article de chaque premier mot : chaque mot n'a qu'un article."""
    if set(document) != set(ARTICLES):
        raise ArticlesInvalides(f"articles attendus : {', '.join(ARTICLES)} ; reçu {', '.join(sorted(document))}")
    lus = {}
    for article in ARTICLES:
        for mot in document[article]:
            if not isinstance(mot, str) or not mot or mot.split() != [mot]:
                raise ArticlesInvalides(f"{article} : un seul mot attendu ; reçu {mot!r}")
            if mot in lus:
                raise ArticlesInvalides(f"{mot} : deux articles, {lus[mot]} et {article}")
            lus[mot] = article
    return lus


@functools.lru_cache(maxsize=None)
def charger_articles() -> dict:
    with open(_CHEMIN, "rb") as fichier:
        return lire_articles(tomllib.load(fichier))


def enumerer(mots, lien="et") -> str:
    """« Genève », « Genève et Nice », « Genève, Nice et Turin »."""
    *premiers, dernier = mots
    return f"{', '.join(premiers)} {lien} {dernier}" if premiers else dernier


def article(nom) -> str:
    """L'article de ce nom, ou `AUCUN`."""
    return charger_articles().get(next(iter(nom.split()), ""), AUCUN)


def le(nom) -> str:
    """« la France », « l'Angleterre », « Milan »."""
    pris = article(nom)
    return nom if pris == AUCUN else pris + nom if pris == ELIDE else f"{pris} {nom}"


def a(nom) -> str:
    """« à la France », « au Portugal », « aux Ottomans », « à Milan »."""
    contracte = _CONTRACTIONS["à"].get(article(nom))
    return f"à {le(nom)}" if contracte is None else contracte + nom


def de(nom) -> str:
    """« de la France », « du Portugal », « des Ottomans », « d'Orléans »."""
    pris = article(nom)
    contracte = _CONTRACTIONS["de"].get(pris)
    return _de_la_province(nom) if pris == AUCUN else f"de {le(nom)}" if contracte is None else contracte + nom


def sujet(nom) -> str:
    """Le nom en tête de phrase : « La France », « Les Ottomans », « Milan »."""
    ecrit = le(nom)
    return next(iter(ecrit), "").upper() + ecrit.removeprefix(next(iter(ecrit), ""))


def accorde(nom, seul, plusieurs) -> str:
    """Le verbe accordé à son sujet : « la France déclare », « les Ottomans déclarent »."""
    return plusieurs if article(nom) == LES else seul
