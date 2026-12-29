"""Les armes des pays vers 1400, vue dérivée : une table et sa lecture, qui n'agissent sur rien.

La table est `data/armes-1400.json` : une ligne par pays dont les armes sont connues, son blason en toutes lettres et
l'écu à dessiner. Un écu a une partition et ses émaux, puis des pièces posées l'une sur l'autre : les unes sont des formes de
l'écu (croix, chef, bande), les autres des meubles (lion, aigle, château), qui se comptent et se placent. Une partition à
quartiers a les siens, chacun un écu ; un écartelé qui n'en a que deux les répète, le premier au quatrième, le deuxième au
troisième. Un petit écu peut se poser au cœur du grand, sur le tout. Un pays sans ligne n'a pas d'armes servies : la vue lui
laisse un écu uni.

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
EMAUX = ("or", "argent", "gueules", "azur", "sable", "sinople", "pourpre")
# Combien d'émaux chaque partition demande, et combien de quartiers celles qui en ont peuvent en porter.
PARTITIONS = {"plein": 1, "points_equipoles": 2, "fasce": 2, "bande": 2, "fusele": 2}
A_QUARTIERS = {"ecartele": (2, 4), "ecartele_en_sautoir": (2,), "parti": (2, 3), "coupe": (2,)}
# Combien d'émaux chaque pièce demande, au moins et au plus. Une bande ou une bordure de deux émaux est componée.
PIECES = {
    "croix": (1, 1), "sautoir": (1, 1), "chef": (1, 1), "chef_endente": (1, 1), "fasce": (1, 1), "pal": (1, 1), "bande": (1, 2),
    "bande_echiquetee": (2, 2), "cotice": (1, 1), "bordure": (1, 2), "bordure_engrelee": (1, 1), "lambel": (1, 1),
}
# Les meubles que la vue sait dessiner, et leurs émaux : le leur, puis celui de ce qui les arme, les couronne ou les charge.
MEUBLES = (
    "lion", "lion_couronne", "lion_a_queue_fourchue", "lion_burele", "lion_a_la_hache", "leopard_lionne", "leopard", "lion_de_saint_marc",
    "aigle", "aigle_couronnee", "aigle_bicephale", "alerion", "griffon", "guivre", "rencontre_de_buffle", "bars_adosses", "demi_ramure",
    "fleur_de_lis", "lis_epanoui", "feuille_d_ortie", "arbre_arrache", "coeur", "chateau", "clefs_en_sautoir", "couronne", "roue", "perron", "char",
    "croix_de_jerusalem", "quinas", "colonnes_de_gediminas", "moucheture", "croisette", "rais_d_escarboucle", "chaines_de_navarre",
    "croix_aux_betas", "crancelin", "trescheur",
)
_EMAUX_D_UN_MEUBLE = (1, 2)
# Où une pièce se pose : au milieu du champ (à trois, deux et un), l'une sur l'autre, semée, le long du bord, sur une bande, de part et d'autre
# d'elle, ou en chef.
PLACES = ("champ", "en_pal", "seme", "orle", "en_bande", "cotoyant", "chef")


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
    if nature not in PIECES and nature not in MEUBLES:
        raise ArmesInvalides(f"{ou}, champ piece : une pièce parmi {', '.join((*PIECES, *MEUBLES))} attendue ; reçu {nature!r}")
    place, contourne = brut.get("place", PLACES[0]), brut.get("contourne", False)
    if place not in PLACES:
        raise ArmesInvalides(f"{ou}, champ place : une place parmi {', '.join(PLACES)} attendue ; reçu {place!r}")
    if type(contourne) is not bool:
        raise ArmesInvalides(f"{ou}, champ contourne : vrai ou faux attendu ; reçu {contourne!r}")
    return {"piece": nature, "emaux": _emaux(brut, PIECES.get(nature, _EMAUX_D_UN_MEUBLE), f"{ou}, {nature}"),
            "nombre": _compte(brut, ou), "place": place, "contourne": contourne}


def _ecu(brut, ou) -> dict:
    """Un écu, complet : ce que la table laisse de côté y prend sa valeur ordinaire."""
    dessus = brut.get("sur_le_tout") if isinstance(brut, dict) else None
    return {**_champ(brut, ou), "sur_le_tout": None if dessus is None else _ecu(dessus, f"{ou}, sur le tout")}


def _champ(brut, ou) -> dict:
    """Le champ d'un écu : sa partition, ses pièces ou ses quartiers."""
    partition = _texte(brut, "partition", ou)
    if partition in A_QUARTIERS:
        quartiers, permis = brut.get("quartiers"), A_QUARTIERS[partition]
        if not isinstance(quartiers, list) or len(quartiers) not in permis:
            raise ArmesInvalides(f"{ou}, champ quartiers : {' ou '.join(map(str, permis))} quartiers attendus")
        return {"partition": partition, "emaux": [], "nombre": 1, "pieces": [],
                "quartiers": [_ecu(q, f"{ou}, quartier {rang}") for rang, q in enumerate(quartiers, start=1)]}
    if partition not in PARTITIONS:
        raise ArmesInvalides(f"{ou}, champ partition : une partition parmi {', '.join((*PARTITIONS, *A_QUARTIERS))} attendue ; reçu {partition!r}")
    pieces, emaux = brut.get("pieces", []), PARTITIONS[partition]
    if not isinstance(pieces, list):
        raise ArmesInvalides(f"{ou}, champ pieces : liste attendue")
    return {"partition": partition, "emaux": _emaux(brut, (emaux, emaux), ou), "nombre": _compte(brut, ou),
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
