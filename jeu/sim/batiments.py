"""Les bâtiments de province : poser, payer, bâtir, puis poser leurs modificateurs.

Un bâtiment de province (`data/batiments.toml`) se pose dans une cellule — la
province — dont la maison tient le bourg, par l'intention
`batir_dans_une_province`, du joueur depuis la carte ou de l'IA, par le même
chemin. `World.batiments_de_province` garde ses chantiers et ses
bâtiments ; la cible reste `cell_id`, la seule clé spatiale.

Chaque jour, après les chantiers du plan, un bâtiment en chantier prend au
plus `bras_par_jour` paysans de sa cellule, qui deviennent ouvriers pour la
journée (ils manquent aux champs du bourg), et paie leur journée au grenier de
la maison : le grain quitte le grenier et entre au panier du bourg, où ces
gens le mangent (économie physique). Sans grain pour payer ni
bras, le chantier attend. La pierre, le bois et les maîtres d'œuvre se paient
en pièces, d'un coup, le jour où il s'ouvre : elles passent du trésor de la
maison à la bourse du bourg. Achevé, il pose ses modificateurs sur sa cellule :
le moulin récolte vraiment 10 % de grain en plus.
"""
from dataclasses import dataclass, replace
import math
from pathlib import Path

import sim.constants as _constantes
from sim import modificateurs as _modificateurs
from sim import monnaie as _monnaie
from sim.chantiers import salaire_journee_kg
from sim.lecture_toml import lire_toml
from sim.model import (contenus_des_paniers, ecrire_habitants_par_metier, ecrire_ouvriers_du_jour,
                       ecrire_stock_marchandise, lire_habitants_par_metier, lire_ouvriers_du_jour)

_CHEMIN = Path(__file__).parents[1] / "data" / "batiments.toml"
_CHAMPS = {"nom", "dit", "journees", "bras_par_jour", "pieces", "pieces_par_millier", "modificateurs",
           "un_par_cellule", "genre"}
SOURCE = "batiment"
MILLIER = 1000


class BatimentInvalide(ValueError):
    """Une donnée ou un geste de bâtiment que le monde refuse, avec sa raison."""


@dataclass(frozen=True)
class TypeDeBatiment:
    identifiant: str
    nom: str
    dit: str
    journees: int
    bras_par_jour: int
    pieces: int
    pieces_par_millier: float
    modificateurs: tuple
    un_par_cellule: bool
    genre: str = "m"


@dataclass(frozen=True)
class BatimentDeProvince:
    identifiant: int
    nature: str
    cell_id: int
    maison: str
    travail_requis: int
    travail_fourni: int
    en_chantier: bool
    debut: int
    fin: int | None = None
    # La parcelle du plan de sa cellule qu'il occupe, posé depuis la ville ; None, posé depuis la carte.
    parcelle: int | None = None

    @property
    def source(self) -> str:
        return f"{SOURCE}:{self.nature}-{self.identifiant}"

    def en_document(self) -> dict:
        document = {"identifiant": self.identifiant, "nature": self.nature, "cell_id": self.cell_id,
                    "maison": self.maison, "travail_requis": self.travail_requis,
                    "travail_fourni": self.travail_fourni, "en_chantier": self.en_chantier,
                    "debut": self.debut, "fin": self.fin}
        # Sans parcelle, la clé manque : les octets et les empreintes d'un bâtiment posé depuis la carte restent.
        if self.parcelle is not None:
            document["parcelle"] = self.parcelle
        return document


def _entier(valeur, ou, minimum):
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < minimum:
        raise BatimentInvalide(f"{ou} : entier au moins égal à {minimum} attendu")
    return valeur


def _positif(valeur, ou):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not 0 <= valeur < math.inf:
        raise BatimentInvalide(f"{ou} : nombre positif attendu")
    return valeur


def lire_types(document, modificateurs=None) -> dict:
    """Valide un document déjà lu ; chaque modificateur nommé existe et se pose sur une cellule."""
    donnees = _modificateurs.charger_donnees() if modificateurs is None else modificateurs
    types = {}
    for identifiant, brute in sorted((document.get("batiments") or {}).items()):
        if not isinstance(brute, dict) or set(brute) - _CHAMPS:
            raise BatimentInvalide(f"batiments.{identifiant} : champs inconnus {sorted(set(brute) - _CHAMPS)}")
        nom = brute.get("nom")
        if not isinstance(nom, str) or not nom.strip():
            raise BatimentInvalide(f"batiments.{identifiant}.nom : texte non vide attendu")
        noms = brute.get("modificateurs") or []
        for nom_mod in noms:
            definition = donnees.definitions.get(nom_mod)
            if definition is None:
                raise BatimentInvalide(f"batiments.{identifiant}.modificateurs : {nom_mod!r} inconnu des données")
            if definition.portee != "cellule":
                raise BatimentInvalide(f"batiments.{identifiant}.modificateurs : {nom_mod!r} ne se pose pas "
                                       "sur une cellule")
        un_par_cellule = brute.get("un_par_cellule", False)
        if not isinstance(un_par_cellule, bool):
            raise BatimentInvalide(f"batiments.{identifiant}.un_par_cellule : vrai ou faux attendu")
        genre = brute.get("genre", "m")
        if genre not in ("m", "f"):
            raise BatimentInvalide(f"batiments.{identifiant}.genre : « m » ou « f » attendu")
        types[identifiant] = TypeDeBatiment(
            identifiant, nom, str(brute.get("dit", "")),
            _entier(brute.get("journees"), f"batiments.{identifiant}.journees", 1),
            _entier(brute.get("bras_par_jour"), f"batiments.{identifiant}.bras_par_jour", 1),
            _entier(brute.get("pieces"), f"batiments.{identifiant}.pieces", 0),
            _positif(brute.get("pieces_par_millier"), f"batiments.{identifiant}.pieces_par_millier"),
            tuple(noms), un_par_cellule, genre)
    return types


def charger_types(chemin=None) -> dict:
    return lire_types(lire_toml(chemin if chemin is not None else _CHEMIN))


def journees(monde, type_, cell_id) -> int:
    """Les journées que demande ce bâtiment dans cette cellule, durée modifiée comprise."""
    return _modificateurs.ajuster_journees(monde, cell_id, type_.journees)


def cout_kg(monde, type_, cell_id) -> float:
    """Le grain qu'il coûte : ses journées, payées au salaire du bourg (coût modifié compris)."""
    return journees(monde, type_, cell_id) * salaire_journee_kg(monde, cell_id)


def cout_pieces(monde, type_, cell_id) -> int:
    """Les florins qu'il coûte le jour où il s'ouvre : un prix de base, et un prix par millier d'habitants servis."""
    return round(type_.pieces + type_.pieces_par_millier * monde.cells[cell_id].population / MILLIER)


def grain_du_grenier_kg(monde, maison):
    return (monde.greniers.get(maison) or {}).get(_constantes.MARCHANDISE_NOURRITURE, 0.0)


def grain_disponible_kg(monde, maison, types, engages=()) -> float:
    """Le grain du grenier de la maison, moins le coût des bâtiments qu'elle a déjà déposés (`engages`)."""
    deja = sum(cout_kg(monde, types[n], c) for c, n in engages if n in types)
    return grain_du_grenier_kg(monde, maison) - deja


def pieces_disponibles(monde, maison) -> float | None:
    """Les pièces libres au trésor de la maison ; None dans un monde sans monnaie, où rien ne se paie en pièces."""
    from sim.intentions import pieces_libres
    return None if _monnaie.monnaie_de(monde) is None else pieces_libres(monde, maison)


def verifier(monde, maison, cell_id, nature, types, engages=()) -> str | None:
    """La raison du refus, ou None. `engages` : les (cellule, nature) déjà déposés par cette maison."""
    type_ = types.get(nature)
    if type_ is None:
        return f"bâtiment inconnu : {nature!r} ({', '.join(sorted(types))})"
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        return f"maison inconnue ou mal formée : {maison!r}"
    cellule = monde.cells.get(cell_id) if not isinstance(cell_id, bool) else None
    if cellule is None:
        return f"cellule inconnue : {cell_id!r}"
    bourg = next((l for l in cellule.lieux if l.rang == 0), None)
    if bourg is None or bourg.maitre != maison:
        return f"pas sur vos terres : le bourg de la cellule {cell_id} est à {getattr(bourg, 'maitre', None)!r}"
    if type_.un_par_cellule:
        deja = next((b for b in getattr(monde, "batiments_de_province", ())
                     if b.cell_id == cell_id and b.nature == nature), None)
        if deja is not None or (cell_id, nature) in engages:
            # Le joueur lit cette phrase telle quelle : ni identifiant, ni nombre nu.
            seul, il, e = ("une seule", "elle", "e") if type_.genre == "f" else ("un seul", "il", "")
            ou_en = (f"commandé{e}, le chantier s'ouvre demain" if deja is None
                     else "en chantier" if deja.en_chantier else f"bâti{e}")
            return f"{seul} {type_.nom.lower()} par province : {il} est déjà {ou_en}"
    cout = cout_kg(monde, type_, cell_id)
    disponible = grain_disponible_kg(monde, maison, types, engages)
    if disponible < cout:
        return f"grenier insuffisant : {cout:g} kg de grain demandés, {disponible:g} kg disponibles"
    prix, pieces = cout_pieces(monde, type_, cell_id), pieces_disponibles(monde, maison)
    if pieces is not None and pieces < prix:
        return _monnaie.refus_faute_de_pieces(prix, pieces)
    metiers = lire_habitants_par_metier(cellule)
    paysans = cellule.population if metiers == -1 else metiers.get(_constantes.METIER_PAYSANS, 0)
    if paysans < type_.bras_par_jour:
        return f"pas assez de bras : {type_.bras_par_jour} paysans par jour demandés, {paysans} dans la cellule"
    return None


def devis(monde, maison, cell_id, nature, types=None) -> dict:
    """Ce que coûterait ce bâtiment dans cette cellule aujourd'hui, et pourquoi le dépôt le refuserait (ou None).

    Les journées et le grain sont ceux que `poser` et `verifier` comptent (durée et coût modifiés compris) ; le
    refus est celui de `verifier` avec les bâtiments déjà déposés par la maison, sans parcelle ; `manque_kg` est le
    grain qui manque au grenier pour ce dépôt (0 s'il n'en manque pas), `florins` les pièces qu'il coûte le jour où
    il s'ouvre et `manque_florins` celles qui manquent au trésor. Rien n'est écrit.
    """
    from sim.intentions import batiments_engages
    types = charger_types() if types is None else types
    type_ = types[nature]
    engages = batiments_engages(monde, maison)
    cout, prix = cout_kg(monde, type_, cell_id), cout_pieces(monde, type_, cell_id)
    pieces = pieces_disponibles(monde, maison)
    return {"nature": nature, "nom": type_.nom, "cell_id": cell_id, "journees": journees(monde, type_, cell_id),
            "bras_par_jour": type_.bras_par_jour, "cout_kg": cout,
            "manque_kg": max(0.0, cout - grain_disponible_kg(monde, maison, types, engages)),
            "florins": prix, "manque_florins": 0.0 if pieces is None else max(0.0, prix - pieces),
            "refus": verifier(monde, maison, cell_id, nature, types, engages)}


def poser(monde, maison, cell_id, nature, types=None, parcelle=None) -> BatimentDeProvince:
    """Ouvre le chantier (l'intention s'applique) : ses pièces payées, ses journées comptées avec la durée modifiée.

    La parcelle, s'il y en a une, ne change ni ses journées ni ses bras : elle dit seulement où il se tient.
    """
    types = charger_types() if types is None else types
    type_ = types[nature]
    identifiant = max((b.identifiant for b in monde.batiments_de_province), default=-1) + 1
    batiment = BatimentDeProvince(identifiant, nature, cell_id, maison, journees(monde, type_, cell_id), 0, True,
                                  monde.ticks_ecoules, parcelle=parcelle)
    monde.batiments_de_province = [*monde.batiments_de_province, batiment]
    _monnaie.payer(monde, maison, cout_pieces(monde, type_, cell_id), _monnaie.CHANTIERS, cell_id)
    return batiment


def embaucher(monde, cell_id, maison, voulus, garde_kg=0.0):
    """Au plus `voulus` paysans de la cellule deviennent ouvriers pour la journée, payés au grenier de `maison`.

    Leur grain quitte le grenier et entre au panier du bourg, où ils le mangent. `garde_kg` : le grain auquel leur
    paie ne touche pas. Rend leur nombre, et pourquoi personne n'est venu quand il est nul. Le maître a été vérifié
    au dépôt ; le tick ne relit jamais les maîtres (MODELE.md, « Les personnes »).
    """
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    paysans_nom, ouvriers_nom = _constantes.METIER_PAYSANS, _constantes.METIER_OUVRIERS
    cellule = monde.cells[cell_id]
    bourg = next((l for l in cellule.lieux if l.rang == 0), None)
    metiers = lire_habitants_par_metier(cellule)
    panier = monde.greniers.get(maison)
    if bourg is None or metiers == -1:
        return 0, "metiers_non_calcules"  # rien n'est mesuré : le chantier attend
    if panier is None:
        return 0, "payeur_absent"
    salaire = salaire_journee_kg(monde, cell_id)
    payables = math.floor(max(0.0, panier.get(nourriture, 0.0) - garde_kg) / salaire)
    personnes = min(voulus, payables, metiers.get(paysans_nom, 0))
    if personnes <= 0:
        if payables > 0:
            return 0, "sans_bras"
        return 0, "sans_grain" if panier.get(nourriture, 0.0) < salaire else "reserve"
    metiers = dict(metiers)
    metiers[paysans_nom] -= personnes
    if not metiers[paysans_nom]:
        del metiers[paysans_nom]
    metiers[ouvriers_nom] = metiers.get(ouvriers_nom, 0) + personnes
    ecrire_habitants_par_metier(cellule, metiers)
    ecrire_ouvriers_du_jour(bourg, lire_ouvriers_du_jour(bourg) + personnes)
    montant = personnes * salaire
    panier[nourriture] = panier.get(nourriture, 0.0) - montant
    for entite in (bourg, cellule):
        ecrire_stock_marchandise(entite, nourriture, contenus_des_paniers((entite,), nourriture)[0] + montant)
    return personnes, None


def avancer(monde, types=None):
    """Un jour de chantier pour chaque bâtiment, par identifiant ; achevé, il pose ses modificateurs."""
    chantiers = [b for b in getattr(monde, "batiments_de_province", ()) if b.en_chantier]
    if not chantiers:
        return
    types = charger_types() if types is None else types
    donnees = _modificateurs.charger_donnees()
    nouveaux = {b.identifiant: b for b in monde.batiments_de_province}
    from sim.guerre import places_assiegees
    assiegees = places_assiegees(monde)
    for batiment in sorted(chantiers, key=lambda b: b.identifiant):
        if batiment.cell_id in assiegees:
            continue  # le grain du grenier n'entre pas dans une place assiégée : le chantier attend
        restant = batiment.travail_requis - batiment.travail_fourni
        personnes, _arret = embaucher(monde, batiment.cell_id, batiment.maison,
                                      min(types[batiment.nature].bras_par_jour, restant))
        if personnes <= 0:
            continue
        fourni = batiment.travail_fourni + personnes
        acheve = fourni >= batiment.travail_requis
        nouveaux[batiment.identifiant] = replace(batiment, travail_fourni=fourni, en_chantier=not acheve,
                                                 fin=monde.ticks_ecoules if acheve else None)
        if acheve:
            for identifiant in types[batiment.nature].modificateurs:
                _modificateurs.poser(monde, identifiant, nouveaux[batiment.identifiant].source,
                                     {"cellule": batiment.cell_id}, donnees)
    monde.batiments_de_province = [nouveaux[i] for i in sorted(nouveaux)]


def journees_restantes(monde, maison) -> dict:
    """cell_id → journées encore à payer par cette maison (l'IA les compte dans sa réserve)."""
    restantes = {}
    for b in getattr(monde, "batiments_de_province", ()):
        if b.en_chantier and b.maison == maison:
            restantes[b.cell_id] = restantes.get(b.cell_id, 0) + b.travail_requis - b.travail_fourni
    return restantes


def documents_des_plans(monde) -> dict:
    """cell_id → ses bâtiments de province, pour `/plan` : où ils se tiennent et où en est leur chantier.

    Une cellule sans bâtiment de province n'a pas d'entrée ; chaque liste est triée par identifiant.
    """
    documents = {}
    for b in sorted(getattr(monde, "batiments_de_province", ()), key=lambda b: b.identifiant):
        documents.setdefault(b.cell_id, []).append(
            {"identifiant": b.identifiant, "nature": b.nature, "parcelle": b.parcelle,
             "travail_requis": b.travail_requis, "travail_fourni": b.travail_fourni, "en_chantier": b.en_chantier})
    return documents


def document_des_batiments(monde, cellules=None, types=None) -> list:
    """Les bâtiments (et chantiers) des cellules données, ou de toutes, pour le service et la photographie."""
    types = charger_types() if types is None else types
    return [b.en_document() | {"nom": types[b.nature].nom if b.nature in types else b.nature}
            for b in getattr(monde, "batiments_de_province", ())
            if cellules is None or b.cell_id in cellules]
