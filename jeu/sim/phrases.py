"""Un nom propre dans une phrase : l'article d'un pays, ses contractions, et l'accord du verbe.

La carte écrit « France » ; une phrase écrit « la France », « au Portugal », « des Ottomans ». L'article d'un nom est
celui de son premier mot dans `data/articles.toml` ; un nom qui n'y est pas n'en prend pas : une ville, ou une maison
qu'on ne connaît que par son nom. Un titre y perd sa majuscule : « Comté de Genève » sur la carte, « le comté de Genève »
dans une phrase.
"""
import functools
from pathlib import Path
import tomllib

from sim.noms import _de_la_province

_CHEMIN = Path(__file__).parents[1] / "data" / "articles.toml"
LA, LE, ELIDE, LES, AUCUN = "la", "le", "l'", "les", "aucun"
ARTICLES = (LA, LE, ELIDE, LES, AUCUN)
_COMMUNS = "communs"
_CONTRACTIONS = {"à": {LE: "au ", LES: "aux "}, "de": {LE: "du ", LES: "des "}}


class ArticlesInvalides(ValueError):
    """Une donnée des articles que le monde refuse, avec ce qu'elle nomme."""


def lire_articles(document) -> tuple:
    """Valide un document déjà lu et rend l'article de chaque premier mot, qui n'en a qu'un, puis les mots qui sont des titres."""
    if set(document) != {*ARTICLES, _COMMUNS}:
        raise ArticlesInvalides(f"articles attendus : {', '.join((*ARTICLES, _COMMUNS))} ; reçu {', '.join(sorted(document))}")
    lus = {}
    for article in ARTICLES:
        for mot in document[article]:
            if not isinstance(mot, str) or not mot or mot.split() != [mot]:
                raise ArticlesInvalides(f"{article} : un seul mot attendu ; reçu {mot!r}")
            if mot in lus:
                raise ArticlesInvalides(f"{mot} : deux articles, {lus[mot]} et {article}")
            lus[mot] = article
    sans_article = [mot for mot in document[_COMMUNS] if lus.get(mot, AUCUN) == AUCUN]
    if sans_article:
        raise ArticlesInvalides(f"{', '.join(sans_article)} : un titre a un article")
    return lus, frozenset(document[_COMMUNS])


@functools.lru_cache(maxsize=None)
def charger_articles() -> tuple:
    with open(_CHEMIN, "rb") as fichier:
        return lire_articles(tomllib.load(fichier))


def enumerer(mots, lien="et") -> str:
    """« Genève », « Genève et Nice », « Genève, Nice et Turin »."""
    *premiers, dernier = mots
    return f"{', '.join(premiers)} {lien} {dernier}" if premiers else dernier


def _premier_mot(nom) -> str:
    return next(iter(nom.split()), "")


def article(nom) -> str:
    """L'article de ce nom, ou `AUCUN`."""
    articles, _ = charger_articles()
    return articles.get(_premier_mot(nom), AUCUN)


def _dans_la_phrase(nom) -> str:
    """Le nom après son article : un titre y perd sa majuscule."""
    _, communs = charger_articles()
    initiale = next(iter(nom), "")
    return initiale.lower() + nom.removeprefix(initiale) if _premier_mot(nom) in communs else nom


def le(nom) -> str:
    """« la France », « l'Angleterre », « Milan »."""
    pris, dit = article(nom), _dans_la_phrase(nom)
    return nom if pris == AUCUN else pris + dit if pris == ELIDE else f"{pris} {dit}"


def a(nom) -> str:
    """« à la France », « au Portugal », « aux Ottomans », « à Milan », « au Puy »."""
    premier, contractions = _premier_mot(nom), _CONTRACTIONS["à"]
    if article(nom) == AUCUN and premier.lower() in contractions:  # une ville dont le nom porte son article
        return contractions[premier.lower()] + nom.removeprefix(premier).lstrip()
    contracte = contractions.get(article(nom))
    return f"à {le(nom)}" if contracte is None else contracte + _dans_la_phrase(nom)


def de(nom) -> str:
    """« de la France », « du Portugal », « des Ottomans », « d'Orléans »."""
    pris = article(nom)
    contracte = _CONTRACTIONS["de"].get(pris)
    return _de_la_province(nom) if pris == AUCUN else f"de {le(nom)}" if contracte is None else contracte + _dans_la_phrase(nom)


def sujet(nom) -> str:
    """Le nom en tête de phrase : « La France », « Les Ottomans », « Milan »."""
    ecrit = le(nom)
    return en_tete(ecrit)


def en_tete(texte) -> str:
    """Le même texte, une capitale devant."""
    premiere = next(iter(texte), "")
    return premiere.upper() + texte.removeprefix(premiere)


def accorde(nom, seul, plusieurs) -> str:
    """Le verbe accordé à son sujet : « la France déclare », « les Ottomans déclarent »."""
    return plusieurs if article(nom) == LES else seul
