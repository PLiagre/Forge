"""Les bâtiments de province : poser, payer, bâtir, puis poser leurs modificateurs.

Un bâtiment de province (`data/batiments.toml`) se pose dans une cellule — la
province — dont la maison tient le bourg, elle ou son vassal quand elle est à la
tête du pays : le prince bâtit chez les siens à ses frais, par l'intention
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

Une province ne porte qu'un nombre de bâtiments, qui grandit quand on l'améliore,
et qu'une spécialité : la vigne, l'alpage, la bergerie, la saline, la mine ou la
draperie. Achevée, la spécialité donne chaque mois à sa province des kilos de plus d'un
bien (`sim.productions`), que ses gens usent ou que les marchands emportent.
"""
from dataclasses import dataclass, replace
import functools
import math
from pathlib import Path

import sim.constants as _constantes
from sim import modificateurs as _modificateurs
from sim import monnaie as _monnaie
from sim.chantiers import salaire_journee_kg
from sim.lecture_toml import lire_toml
from sim.raisons import refus_de_gouverner
from sim.model import (contenus_des_paniers, ecrire_habitants_par_metier, ecrire_ouvriers_du_jour,
                       ecrire_stock_marchandise, lire_habitants_par_metier, lire_ouvriers_du_jour)

_CHEMIN = Path(__file__).parents[1] / "data" / "batiments.toml"
_CHAMPS = {"nom", "dit", "journees", "bras_par_jour", "pieces", "pieces_par_millier", "modificateurs",
           "un_par_cellule", "genre", "groupe", "exige", "faute", "produits"}
_CONDITIONS = {"relief", "gisements", "terres", "littoral", "insolation_min", "habitants_du_bourg", "batiment"}
_PLACES = ("de_base", "par_amelioration", "au_plus")
SOURCE = "batiment"
MILLIER = 1000


class BatimentInvalide(ValueError):
    """Une donnée ou un geste de bâtiment que le monde refuse, avec sa raison."""


@dataclass(frozen=True)
class Produit:
    """Ce qu'une spécialité achevée fait de plus dans sa province : une façon de produire (`data/productions.toml`), ses kilos
    par an et par millier d'habitants quand le bien se paie, et la condition de la terre qui la fait choisir (vide : toute
    terre)."""

    facon: str
    kg_par_millier: float
    si: tuple = ()


@dataclass(frozen=True)
class Places:
    """Combien de bâtiments une province porte, selon les niveaux où on l'a améliorée."""

    de_base: int
    par_amelioration: int
    au_plus: int

    def dans(self, niveau) -> int:
        return min(self.au_plus, self.de_base + self.par_amelioration * niveau)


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
    groupe: str | None = None
    exige: tuple = ()   # des conditions dont une au moins tient toute entière ; vide, toute terre convient
    faute: str = ""     # ce qui manque à une terre où aucune ne tient
    produits: tuple = ()  # les `Produit` d'une spécialité ; la province a le premier que sa terre permet
    rang: int = 0       # sa place dans le fichier, l'ordre où une page les range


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


def _lire_condition(brute, ou, natures) -> tuple:
    """Une condition d'une terre, triée : `((nom, valeur), …)`."""
    if not isinstance(brute, dict) or not brute or set(brute) - _CONDITIONS:
        raise BatimentInvalide(f"{ou} : une de {', '.join(sorted(_CONDITIONS))} attendue ; reçu {brute!r}")
    lues = {}
    for nom, valeur in brute.items():
        if nom in ("relief", "gisements", "terres"):
            attendu = int if nom == "terres" else str
            if not isinstance(valeur, list) or not valeur or any(type(v) is not attendu for v in valeur):
                raise BatimentInvalide(f"{ou}.{nom} : une liste non vide attendue ; reçu {valeur!r}")
            valeur = tuple(valeur)
        elif nom == "littoral":
            if not isinstance(valeur, bool):
                raise BatimentInvalide(f"{ou}.littoral : vrai ou faux attendu")
        elif nom == "batiment":
            if valeur not in natures:
                raise BatimentInvalide(f"{ou}.batiment : {valeur!r} inconnu des données")
        else:
            _positif(valeur, f"{ou}.{nom}")
        lues[nom] = valeur
    return tuple(sorted(lues.items()))


def _lire_produit(brute, ou, natures) -> Produit:
    from sim import productions
    if not isinstance(brute, dict) or set(brute) - {"facon", "kg_par_millier", "si"}:
        raise BatimentInvalide(f"{ou} : facon, kg_par_millier, si attendus ; reçu {brute!r}")
    connues = productions.charger_regles().rang
    if brute.get("facon") not in connues:
        raise BatimentInvalide(f"{ou}.facon : une de {', '.join(connues)} attendue ; reçu {brute.get('facon')!r}")
    return Produit(brute["facon"], _positif(brute.get("kg_par_millier"), f"{ou}.kg_par_millier"),
                   _lire_condition(brute["si"], f"{ou}.si", natures) if "si" in brute else ())


def lire_places(document) -> Places:
    """La table `[places]` : des entiers, la première au moins 1, le plafond au moins égal à elle."""
    brute = document.get("places")
    if not isinstance(brute, dict) or set(brute) != set(_PLACES):
        raise BatimentInvalide(f"places : {', '.join(_PLACES)} attendus ; reçu {brute!r}")
    places = Places(*(_entier(brute[nom], f"places.{nom}", 0) for nom in _PLACES))
    if places.de_base < 1 or places.au_plus < places.de_base:
        raise BatimentInvalide(f"places : au moins une place, et le plafond au-dessus ; reçu {brute!r}")
    return places


def lire_types(document, modificateurs=None) -> dict:
    """Valide un document déjà lu ; chaque modificateur nommé existe et se pose sur une cellule."""
    donnees = _modificateurs.charger_donnees() if modificateurs is None else modificateurs
    types, rangs = {}, {identifiant: rang for rang, identifiant in enumerate(document.get("batiments") or {})}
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
        groupe, faute = brute.get("groupe"), brute.get("faute", "")
        if groupe is not None and (not isinstance(groupe, str) or not groupe):
            raise BatimentInvalide(f"batiments.{identifiant}.groupe : texte non vide attendu")
        conditions = brute.get("exige", [])
        if not isinstance(conditions, list) or bool(conditions) != (isinstance(faute, str) and bool(faute)):
            raise BatimentInvalide(f"batiments.{identifiant} : `exige`, une liste, et sa `faute` vont ensemble")
        exige = tuple(_lire_condition(c, f"batiments.{identifiant}.exige", document["batiments"]) for c in conditions)
        types[identifiant] = TypeDeBatiment(
            identifiant, nom, str(brute.get("dit", "")),
            _entier(brute.get("journees"), f"batiments.{identifiant}.journees", 1),
            _entier(brute.get("bras_par_jour"), f"batiments.{identifiant}.bras_par_jour", 1),
            _entier(brute.get("pieces"), f"batiments.{identifiant}.pieces", 0),
            _positif(brute.get("pieces_par_millier"), f"batiments.{identifiant}.pieces_par_millier"),
            tuple(noms), un_par_cellule, genre, groupe, exige, faute,
            tuple(_lire_produit(produit, f"batiments.{identifiant}.produits", document["batiments"]) for produit in brute.get("produits", [])),
            rangs[identifiant])
    return types


@functools.lru_cache(maxsize=None)
def _du_jeu() -> tuple:
    """`data/batiments.toml`, lu une fois par processus : `(types, places)`."""
    document = lire_toml(_CHEMIN)
    return lire_types(document), lire_places(document)


def charger_types(chemin=None) -> dict:
    """nature → son type ; un dictionnaire neuf, que l'appelant peut changer."""
    return dict(_du_jeu()[0]) if chemin is None else lire_types(lire_toml(chemin))


def charger_places() -> Places:
    return _du_jeu()[1]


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


def _tient(monde, cell_id, nom, valeur) -> bool:
    """Une condition d'une terre tient-elle ? Sans la carte, une condition du terrain ne tient pas."""
    if nom == "habitants_du_bourg":
        return monde.cells[cell_id].lieux[0].population >= valeur
    if nom == "batiment":
        return any(b.cell_id == cell_id and b.nature == valeur and not b.en_chantier
                   for b in getattr(monde, "batiments_de_province", ()))
    if nom == "terres":
        return cell_id in valeur
    terrain = (getattr(monde, "carte", None) or {}).get(cell_id)
    if terrain is None:
        return False
    climat = terrain.get("climat") or {}
    if nom == "relief":
        return terrain.get("relief") in valeur
    if nom == "gisements":
        return any(g["ressource"] in valeur for g in terrain.get("gisements") or ())
    if nom == "littoral":
        return climat.get("littoral") is valeur
    return climat.get("insolation_annuelle_mj_m2", 0) >= valeur  # insolation_min


def manque_a_la_terre(monde, type_, cell_id) -> str | None:
    """Ce qui manque à la province pour ce bâtiment, ou None : une de ses conditions tient toute entière."""
    if not type_.exige or any(all(_tient(monde, cell_id, nom, valeur) for nom, valeur in condition)
                              for condition in type_.exige):
        return None
    return type_.faute


def places_de_la_province(monde, cell_id, engages=()) -> tuple:
    """`(bâtiments posés, commandés ou en chantier, places)` de cette province ; `engages` : les (cellule, nature) déposés."""
    from sim.jauges import niveau_de_province
    pris = (sum(b.cell_id == cell_id for b in getattr(monde, "batiments_de_province", ()))
            + sum(c == cell_id for c, _nature in engages))
    return pris, charger_places().dans(niveau_de_province(monde, cell_id))


def _dit_d_un_autre(monde, types, cell_id, groupe, engages) -> str | None:
    """« vignoble : déjà en place » : le bâtiment du même groupe déjà posé, commandé ou en chantier ici."""
    pose = next((b for b in getattr(monde, "batiments_de_province", ())
                 if b.cell_id == cell_id and b.nature in types and types[b.nature].groupe == groupe), None)
    if pose is None:
        commande = next((n for c, n in engages if c == cell_id and n in types and types[n].groupe == groupe), None)
        return None if commande is None else f"{types[commande].nom.lower()} : le chantier s'ouvre demain"
    return f"{types[pose.nature].nom.lower()} : {'le chantier est ouvert' if pose.en_chantier else 'déjà en place'}"


def bras_en_trop(monde, type_, cell_id) -> bool:
    """Vrai si la province n'a pas les paysans qu'un jour de ce chantier demande."""
    metiers = lire_habitants_par_metier(monde.cells[cell_id])
    paysans = monde.cells[cell_id].population if metiers == -1 else metiers.get(_constantes.METIER_PAYSANS, 0)
    return paysans < type_.bras_par_jour


# Ce qui manque quand un dépôt est refusé : la terre ou la place, le grain, les pièces, les bras, ou le droit de bâtir là.
LA_TERRE, LE_GRAIN, LES_PIECES, LES_BRAS, LE_DROIT = "terre", "grain", "pieces", "bras", "droit"


def verifier(monde, maison, cell_id, nature, types, engages=()) -> str | None:
    """La raison du refus, ou None. `engages` : les (cellule, nature) déjà déposés par cette maison."""
    refus = _examiner(monde, maison, cell_id, nature, types, engages)
    return None if refus is None else refus[1]


def _examiner(monde, maison, cell_id, nature, types, engages=()) -> tuple | None:
    """`(ce qui manque, la raison)` du refus d'un dépôt, ou None s'il serait reçu."""
    def non(quoi, raison):
        return quoi, raison
    type_ = types.get(nature)
    if type_ is None:
        return non(LE_DROIT, f"bâtiment inconnu : {nature!r} ({', '.join(sorted(types))})")
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        return non(LE_DROIT, f"maison inconnue ou mal formée : {maison!r}")
    cellule = monde.cells.get(cell_id) if not isinstance(cell_id, bool) else None
    if cellule is None:
        return non(LE_DROIT, f"cellule inconnue : {cell_id!r}")
    bourg = next((l for l in cellule.lieux if l.rang == 0), None)
    faute = refus_de_gouverner(monde, maison, cell_id)
    if faute is not None:
        return non(LE_DROIT, faute)
    if type_.un_par_cellule:
        deja = next((b for b in getattr(monde, "batiments_de_province", ())
                     if b.cell_id == cell_id and b.nature == nature), None)
        if deja is not None or (cell_id, nature) in engages:
            # Le joueur lit cette phrase telle quelle : ni identifiant, ni nombre nu.
            seul, il, e = ("une seule", "elle", "e") if type_.genre == "f" else ("un seul", "il", "")
            ou_en = (f"commandé{e}, le chantier s'ouvre demain" if deja is None
                     else "en chantier" if deja.en_chantier else f"bâti{e}")
            return non(LA_TERRE, f"{seul} {type_.nom.lower()} par province : {il} est déjà {ou_en}")
    if type_.groupe is not None:
        autre = _dit_d_un_autre(monde, types, cell_id, type_.groupe, engages)
        if autre is not None:
            return non(LA_TERRE, f"une seule spécialité par province ; {autre}")
    faute = manque_a_la_terre(monde, type_, cell_id)
    if faute is not None:
        return non(LA_TERRE, faute)
    pris, places = places_de_la_province(monde, cell_id, engages)
    if pris >= places:
        return non(LA_TERRE, "toutes les places de la province sont prises"
                   + (" : l'améliorer en ouvre d'autres" if places < charger_places().au_plus else ""))
    from sim.guerre import ecrire_nombre
    cout = cout_kg(monde, type_, cell_id)
    disponible = grain_disponible_kg(monde, maison, types, engages)
    if disponible < cout:
        return non(LE_GRAIN, f"grenier insuffisant : {ecrire_nombre(cout)} kg de grain demandés, {ecrire_nombre(disponible)} kg disponibles")
    prix, pieces = cout_pieces(monde, type_, cell_id), pieces_disponibles(monde, maison)
    if pieces is not None and pieces < prix:
        return non(LES_PIECES, _monnaie.refus_faute_de_pieces(prix, pieces))
    if bras_en_trop(monde, type_, cell_id):
        metiers = lire_habitants_par_metier(cellule)
        paysans = cellule.population if metiers == -1 else metiers.get(_constantes.METIER_PAYSANS, 0)
        return non(LES_BRAS, f"pas assez de bras : {type_.bras_par_jour} paysans par jour demandés, {paysans} paysans au pays")
    return None


def devis(monde, maison, cell_id, nature, types=None) -> dict:
    """Ce que coûterait ce bâtiment dans cette cellule aujourd'hui, et pourquoi le dépôt le refuserait (ou None).

    Les journées et le grain sont ceux que `poser` et `verifier` comptent (durée et coût modifiés compris) ; le
    refus est celui de `verifier` avec les bâtiments déjà déposés par la maison, sans parcelle ; `manque_kg` est le
    grain qui manque au grenier pour ce dépôt (0 s'il n'en manque pas), `florins` les pièces qu'il coûte le jour où
    il s'ouvre et `manque_florins` celles qui manquent au trésor ; `manque` dit ce que le refus nomme (`LA_TERRE`…).
    Rien n'est écrit.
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
            **dict(zip(("manque", "refus"), _examiner(monde, maison, cell_id, nature, types, engages) or (None, None)))}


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
            _s_en_souvenir(monde, batiment)
    monde.batiments_de_province = [nouveaux[i] for i in sorted(nouveaux)]


def _s_en_souvenir(monde, batiment) -> None:
    """Le vassal chez qui son prince a bâti lui en sait gré."""
    from sim import diplomatie
    from sim.vassalite import est_vassal
    bourg = next((l for l in monde.cells[batiment.cell_id].lieux if l.rang == 0), None)
    fiche = None if bourg is None else next((m for m in monde.maisons if m.id == bourg.maitre), None)
    if est_vassal(fiche) and fiche.id != batiment.maison and fiche.suzerain == batiment.maison:
        diplomatie._retenir(monde, [(fiche.id, batiment.maison, diplomatie.BATI_CHEZ_LUI)])


def specialite_de_la_province(monde, cell_id, types=None):
    """La spécialité achevée de cette province : son bâtiment, ou None."""
    types = charger_types() if types is None else types
    return next((b for b in getattr(monde, "batiments_de_province", ())
                 if b.cell_id == cell_id and not b.en_chantier and b.nature in types
                 and types[b.nature].produits), None)


def produit_ici(monde, type_, cell_id) -> Produit | None:
    """Ce que cette spécialité ferait dans cette province : le premier de ses produits que la terre permet."""
    return next((produit for produit in type_.produits if all(_tient(monde, cell_id, nom, valeur) for nom, valeur in produit.si)), None)


def produits_par_province(monde, types=None) -> dict:
    """cell_id → les produits de ses spécialités achevées."""
    types, produits = charger_types() if types is None else types, {}
    for batiment in getattr(monde, "batiments_de_province", ()):
        type_ = types.get(batiment.nature)
        if type_ is None or not type_.produits or batiment.en_chantier:
            continue
        produit = produit_ici(monde, type_, batiment.cell_id)
        if produit is not None:
            produits.setdefault(batiment.cell_id, []).append(produit)
    return produits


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
