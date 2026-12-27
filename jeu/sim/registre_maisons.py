"""Registre pur des maisons du monde, dérivé des quatre tables de 1400.

Le siège d'une maison est le bourg (rang 0) de sa cellule. Une grande maison ou une institution déclarée
`hors_bourg`, et chaque vassal nommé, siègent à un lieu de rang 1 ou plus : 1 plus son indice, par id, parmi les
maisons hors du bourg de la cellule."""
from dataclasses import dataclass, replace
import json
from pathlib import Path

from sim.capitales import Capitale, charger_capitales, cellule_de_capitale, lire_les_raisons_du_siege
from sim.maisons import charger_maisons
from sim.model import _NoBadSpatialField
from sim.puissances import _CHEMIN_TABLE, PuissanceInvalide, charger_table
from sim.seigneuries import charger_seigneuries, cellule_du_siege, identifiant_de_seigneurie
from sim.vassaux import cellule_du_vassal, charger_vassaux, identifiant_de_vassal

@dataclass(frozen=True)
class MaisonDuMonde(_NoBadSpatialField):
    id: str
    nom: str
    sorte: str
    suzerain: str | None
    siege: str
    cell_id: int | None
    rang: int | None
    hors_carte: str | None

def valider_registre_maisons(registre):
    """Refuse les références inconnues et les cycles, même sur un registre altéré."""
    par_id = {m.id: m for m in registre}
    for maison in registre:
        courant, vus = maison, set()
        while courant.suzerain is not None:
            if courant.id in vus or courant.suzerain not in par_id:
                raise PuissanceInvalide(f"maison {maison.id} ({maison.nom}), champ suzerain : inconnu ou cycle")
            vus.add(courant.id)
            courant = par_id[courant.suzerain]

def charger_registre_maisons(carte, puissances_path=None, capitales_path=None, seigneuries_path=None,
                             vassaux_path=None):
    """Charge aussi la maison du joueur ; les chemins permettent les contre-épreuves."""
    puissances_path = Path(puissances_path) if puissances_path is not None else _CHEMIN_TABLE
    capitales_path = Path(capitales_path) if capitales_path is not None else _CHEMIN_TABLE.with_name("capitales-1400.json")
    seigneuries_path = Path(seigneuries_path) if seigneuries_path is not None else _CHEMIN_TABLE.with_name("seigneuries-1400.json")
    try:
        table, maisons = charger_table(puissances_path), charger_maisons(puissances_path)
        capitales = charger_capitales(capitales_path, maisons)
        seigneuries = charger_seigneuries(seigneuries_path, table)
        vassaux = charger_vassaux(vassaux_path, table, maisons)
        ancres_brutes = {a["id"]: a for a in json.loads(puissances_path.read_text(encoding="utf-8"))["ancres"]}
    except (OSError, json.JSONDecodeError) as erreur:
        raise PuissanceInvalide(f"table source absente ou illisible : {erreur}") from erreur
    for cid in sorted(carte):
        if carte[cid].get("geometry") is None:
            raise PuissanceInvalide(f"cellule {cid}, champ geometry : géométrie absente")
    racines = {p: f"grande-{m}" if m is not None else f"institution-{p}" for p, m in maisons.par_puissance.items()}
    noms = {m.id: m.nom for m in maisons.maisons}
    registre, hors_bourg = [], set()
    def ajouter(identifiant, nom, sorte, suzerain, siege, cid, raison=None):
        registre.append(MaisonDuMonde(identifiant, nom, sorte, suzerain, siege, cid, 0 if cid is not None else None, raison))
    for c in capitales:
        ajouter(f"grande-{c.maison}", noms[c.maison], "grande maison", None,
                c.nom, cellule_de_capitale(c, carte), c.hors_carte)
        if c.hors_bourg is not None:
            hors_bourg.add(f"grande-{c.maison}")
    for p in table.puissances:
        if maisons.par_puissance[p.id] is None:
            ancre = min((a for a in table.ancres if a.puissance == p.id), key=lambda a: a.id)
            raisons = lire_les_raisons_du_siege(ancres_brutes[ancre.id], "institution", p.id)
            c = Capitale(p.id, ancre.nom, ancre.lat, ancre.lon, ancre.source, **raisons)
            ajouter(racines[p.id], p.nom, "institution", None,
                    c.nom, cellule_de_capitale(c, carte), c.hors_carte)
            if c.hors_bourg is not None:
                hors_bourg.add(racines[p.id])
    for s in seigneuries:
        ajouter(identifiant_de_seigneurie(s.id), s.maison, "seigneurie", racines[s.suzerain],
                s.siege.nom, cellule_du_siege(s, carte))
    for v in vassaux:
        ajouter(identifiant_de_vassal(v.id), v.nom, "vassal", racines[v.puissance], v.siege, cellule_du_vassal(v, carte))
        hors_bourg.add(identifiant_de_vassal(v.id))
    rangs = {}
    resultat = []
    for maison in sorted(registre, key=lambda m: m.id):
        if maison.id in hors_bourg:
            rangs[maison.cell_id] = rang = rangs.get(maison.cell_id, 0) + 1
            maison = replace(maison, rang=rang)
        resultat.append(maison)
    resultat = tuple(resultat)
    valider_registre_maisons(resultat)
    return resultat
