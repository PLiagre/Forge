"""La province d'un seul tenant, pour son panneau : qui la tient, son grain, ses bâtiments, ce qui la modifie, et les gestes.

Une vue dérivée (MODELE.md, « La province servie ») : rien ne se stocke, rien ne s'écrit. Chaque prix et chaque
refus sont ceux que le dépôt rendrait au même instant, par les mêmes fonctions que lui ; seuls les mots du refus
changent, dits au joueur sans identifiant et avec leurs unités.
"""
import math

import sim.constants as _constantes
from sim import batiments as _batiments, biens as _biens, guerre as _guerre, jauges as _jauges, marchandises as _marchandises
from sim import modificateurs as _modificateurs, peste as _peste, productions as _productions
from sim.departs import ration_journaliere, reserve_en_jours
from sim.flux import _jours_de_fenetre, flux_de_lieu
from sim.model import lire_stock_marchandise
from sim import monnaie as _monnaie, negoce as _negoce
from sim.raisons import SON_SEIGNEUR_SE_REVOLTE, refus_de_gouverner

# Qui tient le bourg, pour la maison qui lit : elle-même, un vassal à n'importe quel degré, une autre maison, personne.
A_VOUS, A_UN_VASSAL, A_UN_AUTRE, A_PERSONNE = "vous", "vassal", "autre", "personne"
# Où en est un bâtiment dans la province.
ABSENT, COMMANDE, EN_CHANTIER, BATI = "absent", "commande", "chantier", "bati"
KG_PAR_TONNE = 1000

_REFUS_DE_LA_TENUE = {
    A_UN_VASSAL: "ce bourg est à un vassal : son prince seul y bâtit",
    A_UN_AUTRE: "ce bourg n'est pas à vous",
    A_PERSONNE: "personne ne tient ce bourg",
}


def ecrire_masse(kg) -> str:
    """Une masse comme on la lit : en kilos sous la tonne, en tonnes à une décimale au-delà."""
    if kg < KG_PAR_TONNE:
        return f"{_guerre.ecrire_nombre(kg, 0)} kg"
    return f"{_guerre.ecrire_nombre(kg / KG_PAR_TONNE, 1)} t"


def _bourg(cellule):
    return next((lieu for lieu in cellule.lieux if lieu.rang == 0), None)


def tenue_du_bourg(monde, maison, cell_id, par_id=None) -> str:
    """À qui est le bourg de la province, pour `maison` (`None` : personne ne lit, il est à un autre)."""
    maitre = getattr(_bourg(monde.cells[cell_id]), "maitre", None)
    if maitre is None:
        return A_PERSONNE
    par_id = _guerre.index_des_maisons(monde) if par_id is None else par_id
    vues, montee = set(), maitre
    while maison is not None and montee is not None and montee not in vues:
        if montee == maison:
            return A_VOUS if montee == maitre else A_UN_VASSAL
        vues.add(montee)
        montee = par_id[montee].suzerain if montee in par_id else None
    return A_UN_AUTRE


def _grain(monde, cellule) -> dict:
    """Ce que la province récolte, mange, donne et échange par jour, en moyenne des jours observés, et sa réserve.

    `mange_par_jour_kg` est le besoin de ses habitants d'aujourd'hui. Avant le premier jour joué, rien n'est
    mesuré : les moyennes valent `None`, jamais zéro."""
    jours = list(_jours_de_fenetre(monde))
    ration = ration_journaliere()
    stock = max(0.0, lire_stock_marchandise(cellule, _constantes.MARCHANDISE_NOURRITURE))
    grain = {
        "jours": len(jours), "recolte_par_jour_kg": None, "preleve_par_jour_kg": None,
        "recu_par_jour_kg": None, "envoye_par_jour_kg": None,
        "mange_par_jour_kg": cellule.population * ration, "reserve_kg": stock,
        "reserve_jours": (None if cellule.population <= 0
                          else reserve_en_jours(cellule.population, stock, max(0.0, cellule.food_deficit_kg), ration)),
    }
    if jours:
        cid, observes = cellule.cell_id, len(jours) * _constantes.TICK_DURATION_DAYS
        grain["recolte_par_jour_kg"] = sum(sum((jour.recoltes or {}).get(cid, ())) for jour in jours) / observes
        grain["preleve_par_jour_kg"] = sum(flux_de_lieu(monde, cid, lieu.rang)["preleve_kg"]
                                           for lieu in cellule.lieux) / observes
        grain["recu_par_jour_kg"] = sum(kg for jour in jours for (_de, a), kg in jour.commerce.items()
                                        if a == cid) / observes
        grain["envoye_par_jour_kg"] = sum(kg for jour in jours for (de, _a), kg in jour.commerce.items()
                                          if de == cid) / observes
    return grain


def _effet(donnees, definition) -> dict:
    return {"nom": definition.nom, "grandeur": definition.grandeur,
            "grandeur_nom": donnees.grandeurs[definition.grandeur].nom, "valeur": definition.valeur}


def _refus_de_commander(monde, maison, cell_id, tenue) -> str | None:
    """Pourquoi la maison ne commande pas ici, dans les mots du joueur, ou None."""
    refus = refus_de_gouverner(monde, maison, cell_id)
    return refus if refus in (None, SON_SEIGNEUR_SE_REVOLTE) else _REFUS_DE_LA_TENUE[tenue]


def _refus_du_batiment(droit, devis) -> str | None:
    """Le refus du dépôt dans les mots du joueur ; `None` quand le dépôt l'accepterait. `droit` : pourquoi la maison ne bâtit
    pas ici, ou None chez elle et chez son vassal."""
    if devis["refus"] is None:
        return None
    if droit is not None:
        return droit
    if devis["manque"] == _batiments.LE_GRAIN:
        return f"il manque {ecrire_masse(devis['manque_kg'])} de grain à votre grenier"
    if devis["manque"] == _batiments.LES_PIECES:
        return f"il manque {_monnaie.dire_florins(math.ceil(devis['manque_florins']))} à votre trésor"
    if devis["manque"] == _batiments.LES_BRAS:
        return "il n'y a pas assez de paysans pour ce chantier"
    return devis["refus"]


def _document_des_batiments(monde, maison, cell_id, tenue, donnees, bourgs) -> list:
    """Chaque bâtiment que le monde connaît, dans l'ordre de ses données : son état ici, et, s'il manque, son prix et son
    refus du jour.

    Sans `maison`, l'état et les effets seuls."""
    from sim.intentions import batiments_engages
    types = _batiments.charger_types()
    ici = {b.nature: b for b in getattr(monde, "batiments_de_province", ()) if b.cell_id == cell_id}
    commandes = {nature for cid, nature in batiments_engages(monde, maison) if cid == cell_id}
    droit = _refus_de_commander(monde, maison, cell_id, tenue)
    libre = not any(types[nature].produits for nature in {*ici, *commandes} if nature in types)
    marche = _marchandises.marchandises_du_monde(monde) if any(type_.produits for type_ in types.values()) else None
    documents = []
    for nature, type_ in sorted(types.items(), key=lambda paire: paire[1].rang):
        bati = ici.get(nature)
        if bati is not None:
            etat = EN_CHANTIER if bati.en_chantier else BATI
        else:
            etat = COMMANDE if nature in commandes else ABSENT
        document = {
            "nature": nature, "nom": type_.nom, "dit": type_.dit, "etat": etat,
            "effets": [_effet(donnees, donnees.definitions[nom]) for nom in type_.modificateurs],
            "travail_requis": None if bati is None else bati.travail_requis,
            "travail_fourni": None if bati is None else bati.travail_fourni,
            "cout_kg": None, "florins": None, "jours": None, "refus": None,
            "groupe": type_.groupe, "bien": _bien_fait_ici(monde, type_, cell_id),
            "vente": None if bati is None or bati.en_chantier else _vente(marche, maison, cell_id, type_, bourgs),
        }
        if etat == ABSENT and maison is not None:
            devis = _batiments.devis(monde, maison, cell_id, nature, types)
            # Au mieux : tous ses bras chaque jour, sans jour d'attente.
            document |= {"cout_kg": devis["cout_kg"], "florins": devis["florins"],
                         "jours": -(-devis["journees"] // devis["bras_par_jour"]),
                         "refus": _refus_du_batiment(droit, devis)}
            if type_.produits and droit is None and libre and _batiments.manque_a_la_terre(monde, type_, cell_id) is None:
                document["vente"] = _vente(marche, maison, cell_id, type_, bourgs)
        documents.append(document)
    return documents


def _bien_fait_ici(monde, type_, cell_id) -> str | None:
    """Le nom du bien qu'une spécialité fait, ou ferait, dans cette province ; celui qu'elle fait d'ordinaire là où la terre ne
    la permet pas ; None pour un autre bâtiment."""
    if not type_.produits:
        return None
    regles = _productions.charger_regles()
    produit = _batiments.produit_ici(monde, type_, cell_id) or type_.produits[-1]
    return _biens.charger_regles().biens[regles.facons[regles.rang[produit.facon]].bien].nom


def _vente(marche, maison, cell_id, type_, bourgs) -> dict | None:
    """Où le bien d'une spécialité se vend, ce qu'il laisse en un an aux gens de la province au prix du jour, et ce que l'impôt en
    porterait au trésor de la maison ; `None` quand elle ne fait aucun bien ici. `bourgs` : cell_id → les noms servis."""
    rapport = None if marche is None else marche.rapport(cell_id, type_)
    if rapport is None or rapport.florins <= 0:
        return None
    place = _negoce.charger_regles().par_terre.get(rapport.ou)
    bourg = next(entree["nom"] for entree in bourgs[rapport.ou]["lieux"] if entree["rang"] == 0) if place is None else place.nom
    return {"marche": bourg, "florins_par_an": rapport.florins,
            "au_tresor": _monnaie.impot_d_une_rente(marche.monde, maison, cell_id, 0, rapport.florins)}


def _amelioration(monde, maison, cell_id, tenue, donnees) -> dict:
    """L'amélioration de la province : son niveau, celles déjà commandées, le prix de la suivante, les places à bâtir
    qu'elle ouvre et son refus."""
    from sim.intentions import AmeliorerUneProvince, refus_d_une_amelioration
    regles = _jauges.charger_regles()
    table = regles.amelioration
    commandees = sum(isinstance(i, AmeliorerUneProvince) and (i.maison, i.cell_id) == (maison, cell_id) for i in monde.intentions_en_attente)
    niveau, places = _jauges.niveau_de_province(monde, cell_id), _batiments.charger_places()
    refus = refus_d_une_amelioration(monde, maison, cell_id, regles)
    return {"nom": table["nom"], "dit": table["dit"], "niveau": niveau,
            "places": places.dans(niveau + commandees + 1) - places.dans(niveau + commandees),
            "commandees": commandees, "reserve": table["reserve"],
            "reserve_nom": regles.points[table["reserve"]]["nom"],
            "cout": _jauges.cout_du_niveau_suivant(monde, cell_id, regles, commandees),
            "effet": _effet(donnees, donnees.definitions[table["modificateur"]]),
            "refus": None if refus is None else _refus_de_commander(monde, maison, cell_id, tenue) or refus}


def _modificateurs_de_la_province(monde, cellule, donnees) -> list:
    """Ce qui modifie la province, regroupé par nom, source et durée, dans l'ordre alphabétique des noms.

    Un même modificateur touche souvent chaque lieu, plus au bourg qu'autour : chaque effet dit la grandeur, ce
    qu'elle gagne au `bourg` et ce qu'elle gagne autour, de `ailleurs_min` à `ailleurs_max` ; `None` là où aucune
    pose ne touche. Deux poses du même nom sur un même lieu s'additionnent, comme le moteur les additionne."""
    mots = _modificateurs.charger_mots_des_sources()
    groupes = {}
    for pose in sorted(getattr(monde, "modificateurs", ()), key=_modificateurs._ordre):
        sorte, *cle = pose.cible
        if sorte == "pays":
            rangs = [lieu.rang for lieu in cellule.lieux if lieu.maitre == cle[0]]
        elif cle[0] != cellule.cell_id:
            rangs = []
        else:
            rangs = [cle[1]] if sorte == "lieu" else [lieu.rang for lieu in cellule.lieux]
        reste = None if pose.fin is None else (pose.fin - monde.ticks_ecoules) * _constantes.TICK_DURATION_DAYS
        for rang in rangs:
            effets = groupes.setdefault((pose.nom, mots[pose.source.partition(":")[0]], reste), {})
            par_rang = effets.setdefault(pose.grandeur, {})
            par_rang[rang] = par_rang.get(rang, 0) + pose.valeur
    documents = []
    for (nom, source_dite, reste), effets in groupes.items():
        lignes = []
        for grandeur, par_rang in effets.items():
            ailleurs = [valeur for rang, valeur in par_rang.items() if rang != 0]
            lignes.append({"grandeur": grandeur, "grandeur_nom": donnees.grandeurs[grandeur].nom,
                           "bourg": par_rang.get(0), "ailleurs_min": min(ailleurs, default=None),
                           "ailleurs_max": max(ailleurs, default=None)})
        documents.append({"nom": nom, "source_dite": source_dite, "reste_jours": reste, "effets": lignes})
    return sorted(documents, key=lambda d: (d["nom"], d["source_dite"], d["reste_jours"] or 0))


def _declaration(monde, maison, cell_id, tenue, par_id) -> dict | None:
    """La guerre à déclarer au pays qui tient le bourg : son refus, ou sa raison ; `None` dans le pays de `maison`."""
    from sim.intentions import declarations_en_attente
    if tenue in (A_VOUS, A_UN_VASSAL):
        return None
    if tenue == A_PERSONNE:
        return {"refus": _REFUS_DE_LA_TENUE[tenue], "raison": None}
    refus, raison = _guerre.lire_declaration(monde, maison, _bourg(monde.cells[cell_id]).maitre,
                                             declarations_en_attente(monde), par_id)
    return {"refus": refus, "raison": None if raison is None else raison.texte}


def _document_de_la_peste(monde, maison, cell_id, tenue) -> dict | None:
    """La peste vue de la province, et le geste qui l'en garde ; `None` quand aucune ne court et que rien n'est fermé.

    `jours_avant_ouverture` : une province fermée se rouvre seule après tant de jours sans peste chez elle ni à ses portes.
    `commandee` : le geste déposé pour demain (vrai, elle ferme ; faux, elle rouvre). `refus` : celui du geste qui la
    fermerait, ou qui la rouvrirait si elle l'est déjà."""
    from sim.intentions import fermeture_en_attente
    fermee, foyer = cell_id in _peste.provinces_fermees(monde), _peste.foyer_actif(monde, cell_id)
    if not fermee and not _peste.en_cours(monde):
        return None
    refus = None if maison is None else _peste.verifier_fermeture(monde, maison, cell_id, not fermee)
    return {"malades": 0 if foyer is None else foyer.malades, "morts": 0 if foyer is None else _peste.morts_a_ce_jour(monde, foyer),
            "aux_portes": bool(_peste.a_ses_portes(monde, cell_id)), "fermee": fermee,
            "jours_avant_ouverture": (monde.peste.fermees[cell_id] - monde.ticks_ecoules) * _constantes.TICK_DURATION_DAYS if fermee else None,
            "commandee": fermeture_en_attente(monde, cell_id), "recolte": -_peste.charger_regles().fermeture["recolte"],
            "refus": refus if refus is None or tenue == A_VOUS else _REFUS_DE_LA_TENUE[tenue]}


def _batiments_engages(monde, maison) -> tuple:
    from sim.intentions import batiments_engages
    return () if maison is None else batiments_engages(monde, maison)


def document_de_la_province(monde, cell_id, noms, maison=None, bourgs=None) -> dict:
    """`/province` : la province `cell_id` telle que `maison` la voit au tick courant.

    `noms` : les noms servis de ses lieux et de ses maisons (`sim.noms`) ; `bourgs` : ceux de toutes les terres, lus sur le
    monde quand ils ne sont pas donnés. Sans `maison`, la province se lit sans aucun geste : `amelioration` et
    `declaration` valent `None`, et aucun bâtiment n'a de prix."""
    from sim.noms import noms_depuis_monde
    cellule, donnees = monde.cells[cell_id], _modificateurs.charger_donnees()
    par_id = _guerre.index_des_maisons(monde)
    tenue = tenue_du_bourg(monde, maison, cell_id, par_id)
    des_lieux = {entree["rang"]: entree["nom"] for entree in noms["lieux"]}
    maitre = getattr(_bourg(cellule), "maitre", None)
    ration = ration_journaliere()
    lieux = []
    for lieu in sorted(cellule.lieux, key=lambda l: l.rang):
        stock = lire_stock_marchandise(lieu, _constantes.MARCHANDISE_NOURRITURE)
        lieux.append({"rang": lieu.rang, "nom": des_lieux[lieu.rang], "habitants": lieu.population,
                      "maitre": lieu.maitre,
                      "reserve_jours": (None if lieu.population <= 0 else reserve_en_jours(
                          lieu.population, stock, lieu.dette_alimentaire_kg, ration))})
    return {
        "cell_id": cell_id, "tick": monde.ticks_ecoules, "date": monde.date_simulation, "maison": maison,
        "nom": des_lieux.get(0), "tenue": tenue,
        "seigneur": None if maitre is None else {"id": maitre, **noms["maisons"][maitre]},
        "habitants": cellule.population, "surface_km2": cellule.area_km2, "lieux": lieux,
        "grain": _grain(monde, cellule),
        "modificateurs": _modificateurs_de_la_province(monde, cellule, donnees),
        "batiments": _document_des_batiments(monde, maison, cell_id, tenue, donnees, noms_depuis_monde(monde) if bourgs is None else bourgs),
        "places": dict(zip(("prises", "toutes"), _batiments.places_de_la_province(monde, cell_id, _batiments_engages(monde, maison)))),
        "amelioration": None if maison is None else _amelioration(monde, maison, cell_id, tenue, donnees),
        "peste": _document_de_la_peste(monde, maison, cell_id, tenue),
        "declaration": None if maison is None else _declaration(monde, maison, cell_id, tenue, par_id),
    }
