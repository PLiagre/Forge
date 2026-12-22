"""Aucun test n'appelle un vrai agent, ne parle au vrai GitHub ni n'écrit dans
le vrai `~/.atelier`."""

from __future__ import annotations

from pathlib import Path
import sys

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))
