"""Les verrous des chaînes : un passage à la fois par chaîne, un `git fetch` à
la fois sur un dépôt. Le système rend un verrou seul quand le processus meurt.
"""

from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import time
from typing import IO, Iterator


class VerrouOccupe(RuntimeError):
    """Un verrou attendu trop longtemps : un passage bloqué le tient."""


def _verrouiller(f: IO) -> bool:
    """Prend le fichier sans attendre. Le système rend le verrou seul quand
    le processus meurt, sous Linux (flock) comme sous Windows (msvcrt)."""
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _deverrouiller(f: IO) -> None:
    if os.name == "nt":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_UN)


class Verrous:
    """Des verrous dans un dossier. Un passage tient un verrou par le
    fichier qu'il a ouvert ; un autre processus, ou une autre instance, ne
    peut pas le prendre tant qu'il n'est pas lâché."""

    ATTENTE_ENTRE_ESSAIS = 0.2

    def __init__(self, dossier: Path | str):
        self.dossier = Path(dossier)
        self._tenus: dict[str, IO] = {}

    def _fichier(self, nom: str) -> Path:
        return self.dossier / f"atelier-{nom}.lock"

    def prendre(self, nom: str) -> bool:
        """Sans attendre : vrai si ce passage tient `nom` (déjà, ou désormais)."""
        if nom in self._tenus:
            return True
        self.dossier.mkdir(parents=True, exist_ok=True)
        f = open(self._fichier(nom), "a+")
        if not _verrouiller(f):
            f.close()
            return False
        self._tenus[nom] = f
        return True

    def lacher(self, nom: str) -> None:
        f = self._tenus.pop(nom, None)
        if f is not None:
            _deverrouiller(f)
            f.close()

    @contextmanager
    def tenir(self, nom: str, attente: float = 600) -> Iterator[None]:
        """Attend son tour, `attente` secondes au plus, et lâche à la sortie.
        Déjà tenu par ce passage : rien de plus, et rien n'est lâché."""
        if nom in self._tenus:
            yield
            return
        debut = time.monotonic()
        while not self.prendre(nom):
            if time.monotonic() - debut > attente:
                raise VerrouOccupe(f"verrou « {nom} » tenu depuis plus de {attente:.0f} s par un autre passage")
            time.sleep(self.ATTENTE_ENTRE_ESSAIS)
        try:
            yield
        finally:
            self.lacher(nom)
