"""Lire la feuille de route : les fonctionnalités de CAP.md et leur état.

Une fonctionnalité est un titre `### S3 — …`, une ligne `État : à faire` ou
`État : livrée`, puis son prompt, jusqu'au titre suivant. Sa lettre dit la
chaîne qui la mène, sa place dans le fichier dit quand.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

A_FAIRE, LIVREE = "à faire", "livrée"
_TITRE = re.compile(r"^### ([A-Z]\d+) — (.+?)\s*$", re.M)
_ETAT = re.compile(r"\A\s*État : (.+?)\s*$", re.M)
_FIN = re.compile(r"^#{1,3} ", re.M)
# En dessous, un prompt ne dit pas à une session ce qu'elle doit livrer.
PROMPT_MIN = 200


class FeuilleIllisible(ValueError):
    """CAP.md ne dit pas clairement quoi faire : aucune chaîne ne devine."""


@dataclass(frozen=True)
class Fonctionnalite:
    cle: str
    titre: str
    etat: str
    prompt: str


def lire(texte: str) -> list[Fonctionnalite]:
    """Les fonctionnalités, dans l'ordre du fichier."""
    lues: list[Fonctionnalite] = []
    for m in _TITRE.finditer(texte):
        cle, reste = m.group(1), texte[m.end():]
        fin = _FIN.search(reste)
        corps = reste[:fin.start()] if fin else reste
        etat = _ETAT.search(corps)
        if not etat or etat.group(1) not in (A_FAIRE, LIVREE):
            raise FeuilleIllisible(f"{cle} : il manque la ligne « État : {A_FAIRE} » ou « État : {LIVREE} »")
        prompt = corps[etat.end():].strip()
        if etat.group(1) == A_FAIRE and len(prompt) < PROMPT_MIN:
            raise FeuilleIllisible(f"{cle} : son prompt est absent ou trop court")
        if cle in {f.cle for f in lues}:
            raise FeuilleIllisible(f"{cle} est écrite deux fois")
        lues.append(Fonctionnalite(cle, m.group(2), etat.group(1), prompt))
    if not lues:
        raise FeuilleIllisible("aucune fonctionnalité (« ### S1 — … »)")
    return lues


def suivante(fonctionnalites: list[Fonctionnalite], lettre: str, sauf: set[str] = frozenset(),
             en_cours: str = "") -> Fonctionnalite | None:
    """Celle que la chaîne mène : celle en cours tant qu'elle n'est pas
    livrée, sinon la première à faire."""
    libres = [f for f in fonctionnalites if f.cle[0] == lettre and f.etat == A_FAIRE and f.cle not in sauf]
    return next((f for f in libres if f.cle == en_cours), libres[0] if libres else None)
