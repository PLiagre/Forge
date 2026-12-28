"""La lecture des fichiers TOML de `jeu/data/` : le fichier s'ouvre à chaque appel, ses octets ne s'analysent qu'une fois."""

import functools
import pickle
import tomllib

# Les textes dont l'analyse se garde, bien au-dessus du nombre de fichiers du moteur.
_ANALYSES_GARDEES = 64


@functools.lru_cache(maxsize=_ANALYSES_GARDEES)
def _analyser(octets: bytes) -> bytes:
    """Le document de ces octets, sérialisé ; un texte refusé lève son erreur à chaque appel."""
    return pickle.dumps(tomllib.loads(octets.decode()), pickle.HIGHEST_PROTOCOL)


def lire_toml(chemin) -> dict:
    """Le document du fichier, tel que `tomllib.load` le rend.

    Le fichier se relit à chaque appel : un fichier changé se voit aussitôt. Chaque appel reçoit un
    document neuf, que l'appelant peut changer sans toucher celui des autres.
    """
    with open(chemin, "rb") as fichier:
        return pickle.loads(_analyser(fichier.read()))
