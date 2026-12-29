"""Les armes des pays vers 1400, vue dérivée : une table et sa lecture, qui n'agissent sur rien.

La table est `data/armes-1400.json` : une ligne par pays dont les armes sont connues, son blason en toutes lettres et
l'écu à dessiner. Un écu a une partition et ses émaux, puis des pièces posées l'une sur l'autre ; un écartelé porte deux
quartiers, le premier et le quatrième, puis le deuxième et le troisième. Un pays sans ligne n'a pas d'armes servies : la vue
lui laisse un écu uni.

Chaque ligne nomme son pays comme `/terres` le sert, et répète son nom, qui doit être celui de sa table. Un mot que la vue
ne saurait pas dessiner est refusé ici. Le document se lit une fois pour la partie ; le tick ne le lit pas.
"""

import json
from pathlib import Path

from sim.pays_servis import identifiant_de_puissance
from sim.puissances import charger_table
from sim.seigneuries import charger_seigneuries

_CHEMIN = Path(__file__).parents[1] / "data" / "armes-1400.json"
_DATE = "1400-01-01"
EMAUX = ("or", "argent", "gueules", "azur", "sable", "sinople")
ECARTELE = "ecartele"
# Combien d'émaux chaque partition et chaque pièce demandent, au moins et au plus.
_PARTITIONS = {"plein": (1, 1), "points_equipoles": (2, 2), "bande": (2, 2)}
_PIECES = {"croix": (1, 1), "chef": (1, 1), "bordure": (1, 2), "fleur_de_lis": (1, 1), "semis_de_fleurs_de_lis": (1, 1)}
_QUARTIERS = 2


class ArmesInvalides(ValueError):
    """Une ligne des armes que le monde refuse, avec le champ qu'elle nomme."""


def _texte(table, cle, ou) -> str:
    valeur = table.get(cle) if isinstance(table, dict) else None
    if not isinstance(valeur, str) or not valeur.strip():
        raise ArmesInvalides(f"{ou}, champ {cle} : texte absent ou vide")
    return valeur


def _emaux(brut, bornes, ou) -> list:
    emaux = brut.get("emaux")
    if not isinstance(emaux, list) or not bornes[0] <= len(emaux) <= bornes[1] or any(e not in EMAUX for e in emaux):
        raise ArmesInvalides(f"{ou}, champ emaux : de {bornes[0]} à {bornes[1]} émaux parmi {', '.join(EMAUX)} attendus ; reçu {emaux!r}")
    return emaux


def _compte(brut, ou) -> int:
    nombre = brut.get("nombre", 1)
    if type(nombre) is not int or nombre < 1:
        raise ArmesInvalides(f"{ou}, champ nombre : entier d'au moins 1 attendu ; reçu {nombre!r}")
    return nombre


def _piece(brut, ou) -> dict:
    nature = _texte(brut, "piece", ou)
    if nature not in _PIECES:
        raise ArmesInvalides(f"{ou}, champ piece : une pièce parmi {', '.join(_PIECES)} attendue ; reçu {nature!r}")
    return {"piece": nature, "emaux": _emaux(brut, _PIECES[nature], f"{ou}, {nature}"), "nombre": _compte(brut, ou)}


def _ecu(brut, ou) -> dict:
    """Un écu, complet : ce que la table laisse de côté y prend sa valeur ordinaire."""
    partition = _texte(brut, "partition", ou)
    if partition == ECARTELE:
        quartiers = brut.get("quartiers")
        if not isinstance(quartiers, list) or len(quartiers) != _QUARTIERS:
            raise ArmesInvalides(f"{ou}, champ quartiers : {_QUARTIERS} quartiers attendus")
        return {"partition": partition, "emaux": [], "nombre": 1, "pieces": [],
                "quartiers": [_ecu(q, f"{ou}, quartier {rang}") for rang, q in enumerate(quartiers, start=1)]}
    if partition not in _PARTITIONS:
        raise ArmesInvalides(f"{ou}, champ partition : {ECARTELE} ou une partition parmi {', '.join(_PARTITIONS)} attendue ; reçu {partition!r}")
    pieces = brut.get("pieces", [])
    if not isinstance(pieces, list):
        raise ArmesInvalides(f"{ou}, champ pieces : liste attendue")
    return {"partition": partition, "emaux": _emaux(brut, _PARTITIONS[partition], ou), "nombre": _compte(brut, ou),
            "pieces": [_piece(p, f"{ou}, pièce {rang}") for rang, p in enumerate(pieces, start=1)], "quartiers": []}


def _noms_des_pays() -> dict:
    """Le nom de chaque pays qui peut porter des armes, sous l'identifiant que `/terres` lui donne."""
    table = charger_table()
    noms = {identifiant_de_puissance(p.id): p.nom for p in table.puissances}
    noms.update((f"seigneurie-{s.id}", s.nom) for s in charger_seigneuries(table=table))
    return noms


def charger_armes(path=None) -> tuple:
    """Lit et valide la table : une fiche par pays, dans l'ordre du fichier."""
    document = json.loads(Path(path if path is not None else _CHEMIN).read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("date") != _DATE:
        raise ArmesInvalides(f"champ date : {_DATE!r} attendu")
    _texte(document, "fidelite", "armes")
    lignes = document.get("armes")
    if not isinstance(lignes, list) or not lignes:
        raise ArmesInvalides("champ armes : liste absente ou vide")
    noms, fiches, vus = _noms_des_pays(), [], set()
    for rang, brut in enumerate(lignes, start=1):
        pays = _texte(brut, "pays", f"armes n°{rang}")
        if pays not in noms or pays in vus:
            raise ArmesInvalides(f"armes n°{rang}, champ pays : {pays!r} {'en double' if pays in vus else 'inconnu'}")
        if _texte(brut, "nom", pays) != noms[pays]:
            raise ArmesInvalides(f"{pays}, champ nom : {noms[pays]!r} attendu ; reçu {brut['nom']!r}")
        _texte(brut, "reperes", pays)
        vus.add(pays)
        fiches.append({"pays": pays, "blason": _texte(brut, "blason", pays), "ecu": _ecu(brut.get("ecu"), pays)})
    return tuple(fiches)


def document_des_armes(path=None) -> dict:
    """`/armes` : les armes de chaque pays qui en a de connues."""
    return {"armes": list(charger_armes(path))}
