"""
Chargement et représentation du monde simulé.

World.charger() lit la carte figée `data/world-1400.json` — un seul
fichier, produit une fois pour toutes par l'outil carte — et
amorce la population de chaque cellule avec un rng_seed déterministe.
"""

import dataclasses
import copy
import json
import pathlib
import random

import sim.constants as constantes
from sim.flux import Flux
from sim import famille, foyers
from sim.aggregation import PositionCelluleInconnue, charger_positions
from sim.constants import (
    MARCHANDISE_NOURRITURE,
    PART_SOUTENABLE_AMORCEE,
    SEED_POPULATION_VARIATION_HIGH,
    SEED_POPULATION_VARIATION_LOW,
    date_de_tick,
)
from sim.fleuve import (
    cellules_traversees,
    charger_latitude_moyenne_fleuve,
    charger_points,
)
from sim.model import Cell, cellule_vers_dict, ecrire_stock_marchandise, ecrire_maitre
from sim.lieux import amorcer_lieux
from sim.plan import Plan
from sim.pluie import (
    charger_latitude_moyenne_pluie,
    charger_releves,
    pluie_par_cellule,
)
from sim.registre_maisons import charger_registre_maisons
from sim.noms import aires_des_terres, sources_des_noms
from sim.personnages import construire_personnages
from sim.villes import attribuer_villes, charger_villes

# Racine du dépôt : deux niveaux au-dessus du paquet sim/
_REPO_ROOT = pathlib.Path(__file__).parent.parent

# La carte figée est la seule entrée géographique du jeu.
CARTE_RELATIVE = "data/world-1400.json"
# De quoi donner à chaque monde un ciel à lui.
BITS_DE_LA_GRAINE_DES_VILLES = 64
CARTE_PATH = _REPO_ROOT / "data" / "world-1400.json"


def _seed_population(soutenable: float, rng: random.Random) -> int:
    """
    Amorçage de la population d'une cellule, dérivé de ce qu'elle produit.

    `soutenable` vient de `sim.engine.population_soutenable_de` : le nombre
    d'habitants que la cellule nourrit au rendement moyen, saison comprise.
    Le monde en amorce une part (PART_SOUTENABLE_AMORCEE), pour garder la
    marge que les ticks sous la moyenne consomment.

    Ce que cette fonction ne fait plus : appliquer une densité plate au
    kilomètre carré sans regarder la terre. Voir sim/MODELE.md § « Population
    initiale par cellule ».
    """
    base = soutenable * PART_SOUTENABLE_AMORCEE
    variation = rng.uniform(SEED_POPULATION_VARIATION_LOW, SEED_POPULATION_VARIATION_HIGH)
    return max(0, int(base * variation))


def _seed_food_stock(population: int) -> float:
    """
    La soudure : ce qui reste de la récolte de 1399 dans les greniers des
    foyers au 1er janvier, de quoi manger jusqu'à la moisson.

    `population × ration d'un jour × jours_de_soudure(rang du premier jour)`,
    pour toute cellule, ville comprise : la ville a acheté son grain avant
    l'hiver. Les constantes se relisent par leur module à chaque appel. Voir
    sim/MODELE.md § « Stock alimentaire initial ».
    """
    ration_du_jour = (constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
                      / constantes.TICK_DURATION_DAYS)
    # Le monde s'amorce au 1er janvier 1400 : le rang 0 de l'année.
    jours = constantes.jours_de_soudure(0)
    return population * ration_du_jour * jours


def _porter_la_soudure_dans_chaque_lieu(cell: Cell) -> None:
    """
    Chaque lieu garde le grain de ses foyers : sa soudure suit ses habitants.

    `amorcer_lieux` partage les paniers par surface ; pour la soudure, ce
    partage donnait au bourg dense quelques semaines de vivres et à ses champs
    plus d'un an, et les foyers du bourg partaient vers le mieux-vivre dès le
    premier mois. Ici, chaque lieu reçoit la soudure de ses habitants ; la
    cellule porte la somme exacte (des kilos entiers, sans arrondi).
    """
    total = 0.0
    for lieu in cell.lieux:
        kg = _seed_food_stock(lieu.population)
        ecrire_stock_marchandise(lieu, MARCHANDISE_NOURRITURE, kg)
        total += kg
    if cell.lieux:
        ecrire_stock_marchandise(cell, MARCHANDISE_NOURRITURE, total)


def _poser_les_parts_cultivees(carte: dict) -> dict:
    """La carte, chaque enregistrement portant la part cultivée de sa cellule.

    La part se dérive une fois, au chargement, de la table des régions de 1400
    (`sim.regions.parts_cultivees`), comme la pluie et la crue se posent à la lecture de
    la carte ; le tick la lit dans l'enregistrement, jamais dans un fichier. Un
    enregistrement qui la porte déjà (une carte d'épreuve) la garde. Les enregistrements
    reçus ne sont pas modifiés : ceux qui changent sont des copies.
    """
    from sim.regions import parts_cultivees

    cle = constantes.CLE_PART_CULTIVEE
    sans_part = {cid: raw for cid, raw in carte.items() if cle not in raw}
    parts = parts_cultivees(sans_part) if sans_part else {}
    return {cid: ({**raw, cle: parts[cid]} if cid in parts else raw) for cid, raw in carte.items()}


def lire_stock_mer(world: "World", marchandise: str) -> float:
    """
    Lit le stock d'une marchandise dans le bassin maritime.

    Absent du bassin : sentinelle -1.0 (jamais confondu avec zéro réel).
    """
    stocks_mer = getattr(world, "stocks_mer", None)
    if stocks_mer is None or marchandise not in stocks_mer:
        return -1.0
    return stocks_mer[marchandise]


def ecrire_stock_mer(world: "World", marchandise: str, quantite_kg: float) -> None:
    """Écrit le stock d'une marchandise dans le bassin maritime."""
    world.stocks_mer[marchandise] = quantite_kg


class World:
    """
    Représentation complète du monde simulé à un instant donné.

    Attributs :
        cells      : dict cell_id → Cell (l'état que le moteur fait évoluer)
        adjacency  : liste des arêtes d'adjacence entre cellules
        carte      : dict cell_id → enregistrement de la carte lue
                     (géométrie, centroïde, relief, climat, gisements, pluie).
                     Donnée de terrain, en lecture seule : le moteur ne la
                     modifie jamais.
        carte_meta : l'en-tête de la carte (version, projection, versions
                     du pipeline qui l'a produite).
        stocks_mer : panier de marchandises du bassin maritime commun.
        attribution_villes : résultat initial des points historiques, y
                     compris ceux hors carte ; le tick ne le consulte pas.
        populations_bourg_amorcage : population du lieu de rang 0 juste après
                     l'amorçage, par cellule. Hors de to_dict, jamais lue par
                     le tick. None si le monde n'a pas été amorcé : la ville
                     de 1400 se déclare alors absente, elle ne se devine pas.
        populations_soutenables : cell_id → habitants que les champs de la cellule
                     nourrissent au rendement et à la saison moyens (`soutenable`
                     de l'amorçage). Hors de to_dict, de la photographie et de
                     l'empreinte ; lue par le commerce pour reconnaître une
                     cellule affamée. None si le monde est construit à la main :
                     la garde d'avant s'applique alors (absence déclarée).
        parts_cultivees : cell_id → part de la cellule mise en culture, posée au
                     chargement dans son enregistrement de carte (`part_cultivee`),
                     d'où le tick la lit. Hors de to_dict et de la photographie.
                     None si le monde est construit à la main.
        ancres_des_bourgs : cell_id → (siège du maître du bourg ou None,
                     ville du bourg ou None, sièges hors du bourg, autres
                     villes sourcées). Posé au chargement, hors de
                     to_dict. None si le monde est construit à la main :
                     une route intérieure se déclare alors sans ancre.
        plans      : dict cell_id → Plan du bourg (rang 0), chantiers lus au tick.
        intentions_en_attente : choix validés, invisibles avant le tick suivant.
        maison_du_joueur : identifiant de la maison du registre appliquée, ou None sans choix.
        maisons    : tuple initial de fiches gelées, jamais consulté au tick.
        famille    : les personnes vivantes, leurs maisons et leurs liens (`sim.famille.Famille`) ; None pour un monde
                     construit à la main, dans to_dict sous `famille` sinon.
        graine_de_la_famille : d'où sortira le hasard des naissances et des morts, tirée au chargement ; None à la
                     main, hors to_dict.
        greniers   : identifiant de maison → panier (marchandise → kg), vide au chargement.
        parts      : identifiant de maison → fraction commune à ses lieux.
        monnaie    : les pièces du monde, `sim.monnaie.Monnaie` ; None pour un monde construit à la main.
        terroirs   : cell_id → ce que la carte dit de ce qu'une province peut produire (`sim.productions.Terroir`) ; il ne
                     change pas, et n'est pas dans to_dict ; vide pour un monde construit à la main.
        biens      : les marchandises de chaque province, leurs prix et le compte de leurs kilos (`sim.biens.Biens`) ; None à
                     la main.
        negoce     : ce que les marchands ont porté à leur dernier marché (`sim.negoce.Negoce`), les péages qui diffèrent de
                     la coutume, les biens qui ne sortent pas librement, les foires ; None à la main.
        marche     : le prix du grain de chaque terre et l'ordre de chaque grenier (`sim.marche.Marche`) ; None à la main.
        dettes     : les prêts des princes, leurs banqueroutes et leurs monnaies affaiblies (`sim.dette.Dettes`) ; None à la main.
        foncier    : les gages et les ventes de terres (`sim.foncier.Foncier`) ; None à la main.
        vassalite  : ce que chaque prince demande à ses vassaux, ce qu'il leur a accordé et ceux qui lui refusent leurs devoirs
                     (`sim.vassalite.Vassalite`) ; None à la main ; dans to_dict quand il s'y est passé quelque chose.
        ordres     : les privilèges, l'état et les souvenirs des trois ordres de chaque pays (`sim.ordres.Ordres`), et
        lois       : celles que chaque prince a données (`sim.lois.Lois`) ; comme `vassalite`.
        requetes   : celle qui attend la réponse de chaque pays, et quand il a vu les autres (`sim.requetes.Requetes`) ;
                     comme `vassalite`.
        intrigues  : celle que chaque pays mène en secret, les hommes qu'il a dans d'autres cours, et celles qu'on a
                     découvertes (`sim.intrigue.Intrigues`) ; comme `vassalite`.
        cour       : les souvenirs des gens d'une cour, leurs amitiés, leurs amours et leurs rivalités, les promesses et
                     les dons du prince (`sim.cour.Cour`) ; None à la main ; dans to_dict sous `cour` s'il n'est pas vide.
        empire     : les titres des princes, l'empereur et son élection (`sim.empire.Empire`), et
        eglise     : le pape que chaque pays reconnaît, les excommuniés et le concile (`sim.papes.Eglise`) ; comme `vassalite`.
        pertes_kg  : cumul des kilogrammes retirés des greniers, 0 tant qu'aucune perte.
        routes_des_lieux : (cell_id, rang) → route jusqu'au siège du maître.
                     Calculée une fois au chargement, absente de to_dict,
                     lue par le prélèvement. {} pour un monde construit à la main.
        dus_des_vassaux : routes vers les suzerains, retenues hors carte et index dense,
                     calculés au chargement, hors de to_dict ; table vide en épreuve.
        convois : groupes d’arrivée, facteur commun et charges par maison.
        secours : arrivée → charges courantes par lieu (cell_id, rang).
        mange_convois_kg : kilos consommés en route, cumul sans arrondi.
        flux : mémoire des circulations sur trente jours, hors de to_dict et des règles.
        modificateurs : les poses du registre (`sim.modificateurs.Pose`), triées ;
                     vide au chargement ; dans to_dict seulement s'il en reste.
        facteurs_du_tick : grandeur → {(cell_id, rang) → facteur}, recalculé au début
                     de chaque tick depuis les poses ; hors de to_dict, {} sans pose.
        jauges     : identifiant de maison → état de ses jauges et de ses points
                     (`sim.jauges`), seulement s'il diffère du départ ; dans to_dict
                     sous `jauges` s'il en reste un.
        niveaux_de_province : cell_id → niveau de la province améliorée (entier ≥ 1,
                     `sim.jauges`) ; ne garde que les cellules améliorées, appartient à
                     la cellule et non à sa maison ; dans to_dict s'il n'est pas vide.
        cites      : cell_id → ce qui a changé dans sa ville dessinée depuis 1400 (sim.cite).
        metiers    : cell_id → les stocks de sa halle, les biens en service et les ateliers
                     ouverts de sa ville dessinée (sim.metiers) ; posé au chargement.
        quartiers  : cell_id → les incendies et les fièvres de sa ville dessinée (sim.quartiers) ;
                     dans to_dict dès le premier.
        peste      : la peste du monde (`sim.peste.Peste`) : ses vagues, ses foyers et les provinces
                     fermées ; None avant le premier jour, dans to_dict dès la première vague.
        graine_des_villes : d'où sort le tirage de chaque jour de sim.quartiers et de sim.peste, tirée au
                     chargement ; None pour un monde construit à la main, qui n'en connaît pas.
        batiments_de_province : chantiers et bâtiments de province
                     (`sim.batiments.BatimentDeProvince`), par identifiant ; dans
                     to_dict s'il y en a un.
        evenements : identifiant de maison → l'événement à choix qui l'attend
                     (`sim.evenements`) : {"identifiant", "ouvert", "lieux"}, et, pour une
                     succession, "personne" : le prétendant. Au plus
                     un par maison ; les entrées se remplacent, jamais ne se mutent.
                     Dans to_dict sous `evenements`, triés par maison, s'il en reste un.
        guerres    : les guerres (`sim.guerre.Guerre`), par identifiant : celles de 1400 posées
                     au chargement, puis les déclarées ; dans to_dict s'il y en a une.
        treves     : les trêves (`sim.raisons.Treve`), posées au chargement ; une trêve échue
                     reste dans la liste et ne lie plus ; dans to_dict s'il y en a une.
        revendications : les revendications de 1400 (`sim.raisons.Revendication`), dérivées de la table au
                     chargement, puis les droits que donnent les missions, les successions et un vassal perdu, que to_dict
                     écrit sous `droits_gagnes` ; () pour un monde construit à la main.
        missions   : maison → les missions que son pays a accomplies (`sim.missions`), chacune et son jour ;
                     dans to_dict s'il y en a une.
        liens_des_maisons : id de maison → `sim.raisons.Lien` (suzerain et ensembles que disent
                     ses puissances), dérivé au chargement, hors de to_dict ; {} à la main. Un
                     hommage y ajoute son suzerain.
        alliances  : ce que les pays se sont promis (`sim.diplomatie.Alliance`) : les alliances de 1400 posées
                     au chargement, puis celles qu'ils jurent et les garanties qu'ils donnent ; dans
                     to_dict s'il y en a une.
        alliances_finies : les promesses finies depuis moins d'un an : `{maisons, sorte, debut, fin, cause, par}` ;
                     dans to_dict s'il y en a une.
        souvenirs  : ce que chaque pays retient des actes d'un autre (`sim.diplomatie.Souvenir`), jusqu'à
                     ce qu'ils s'effacent ; dans to_dict s'il y en a un.
        demandes   : les alliances proposées et les appels aux armes (`sim.diplomatie.Demande`), avec leur
                     réponse ; dans to_dict s'il y en a une.
        demandes_deposees : le nombre de demandes faites depuis le départ, qui numérote la suivante ;
                     dans to_dict s'il n'est pas nul.
        propositions : les paix proposées des guerres ouvertes (`sim.paix.Proposition`), par
                     identifiant ; dans to_dict s'il y en a une.
        propositions_deposees : le nombre de propositions entrées depuis le départ, qui numérote
                     la suivante ; dans to_dict s'il n'est pas nul.
        paix       : les guerres finies, dans l'ordre : le document de chacune, son issue, sa
                     proposition, ses terres et sa trêve ; dans to_dict s'il y en a une.
        hommages   : les hommages prêtés par traité, `{vassal, suzerain, tick}` ; dans to_dict
                     s'il y en a un.
        batailles  : les engagements (`sim.rencontres.Engagement`), ouverts et finis, par
                     identifiant ; dans to_dict s'il y en a un.
        degats     : cell_id → les pans de mur et les portes que des assauts ont abîmés
                     (`sim.siege.Degat`), jusqu'à leur réparation ; dans to_dict s'il y en a un.
        assauts_ordonnes : les armées à qui l'on a donné l'ordre d'assaut, que `guerre.avancer`
                     sert le jour même ; toujours vide entre deux ticks.
        commande_ses_batailles : la maison du joueur mène ses batailles, qui retiennent alors
                     le jour ; faux au départ, dans to_dict s'il est vrai.
        graine     : la graine du chargement, dont se tire le hasard des batailles ; 0 pour un
                     monde construit à la main, dans to_dict s'il n'est pas nul.
        armees     : les armées en campagne (`sim.guerre.Armee`), par identifiant ; dans
                     to_dict s'il y en a une.
        armees_levees : le nombre d'armées levées depuis le départ, qui numérote la
                     suivante ; dans to_dict s'il n'est pas nul.
        prises     : les places tombées, dans l'ordre de leur chute ; dans to_dict s'il
                     y en a une.
        morts_des_armees : les hommes morts sous les armes, cumul ; dans to_dict s'il
                     n'est pas nul.
        mange_par_les_armees_kg : la nourriture mangée par les armées, vivres et prises,
                     cumul sans arrondi ; dans to_dict s'il n'est pas nul.
    """

    def __init__(self, cells: dict, adjacency: list,
                 carte: dict | None = None, carte_meta: dict | None = None,
                 attribution_villes=None):
        self.cells = cells
        self.plans = {cid: Plan() for cid in sorted(cells)}
        self.chantiers_du_jour = {}  # Observation renouvelée, hors sauvegarde et décisions.
        self.origines_des_chantiers = {}  # Bras pris par lieu, renouvelés, hors sauvegarde.
        self.recolte_perdue_par_chantier = {}  # Kilogrammes du jour, hors sauvegarde.
        self.adjacency = adjacency
        self.carte = carte or {}
        self.carte_meta = carte_meta or {}
        self.stocks_mer: dict[str, float] = {}
        self.attribution_villes = attribution_villes
        self.populations_bourg_amorcage = None
        self.populations_soutenables = None
        self.parts_cultivees = None
        self.ancres_des_bourgs = None
        self.ticks_ecoules = 0
        self.intentions_en_attente = []
        self.maison_du_joueur = None
        self.maisons = ()
        self.personnages = ()
        self.chefs = {}
        self.famille = None
        self.graine_de_la_famille = None  # Tirée au chargement, comme celle des villes.
        self.aires_des_terres = {}  # cell_id → aire de noms de chaque terre où siège une maison plausible (sim.noms)
        self.greniers = {}
        self.parts = {}
        self.monnaie = None
        self.terroirs = {}  # cell_id → ce que sa terre, sa côte et ses lieux peuvent donner (sim.productions)
        self.biens = None
        self.negoce = None
        self.marche = None
        self.dettes = None
        self.foncier = None
        self.vassalite = None
        self.ordres = None
        self.lois = None
        self.requetes = None
        self.intrigues = None
        self.cour = None
        self.empire = None
        self.eglise = None
        self.pertes_kg = 0.0
        self.routes_des_lieux = {}
        from sim.convois import TableDus
        self.dus_des_vassaux = TableDus()
        self.convois = {}
        self.secours = {}
        self.mange_convois_kg = 0.0
        self.flux = Flux()
        self.modificateurs = []
        self.facteurs_du_tick = {}
        self.jauges = {}
        self.niveaux_de_province = {}
        self.batiments_de_province = []
        self.cites = {}
        self.metiers = {}
        self.quartiers = {}
        self.peste = None
        self.graine_des_villes = None  # Tirée au chargement : elle se refait de la graine du monde, hors sauvegarde.
        self.consignes = {}
        self.evenements = {}
        self.guerres = []
        self.treves = []
        self.revendications = ()
        self.missions = {}
        self.liens_des_maisons = {}
        self.alliances = []
        self.alliances_finies = []
        self.souvenirs = []
        self.demandes = []
        self.demandes_deposees = 0
        self.armees = []
        self.armees_levees = 0
        self.prises = []
        self.morts_des_armees = 0
        self.mange_par_les_armees_kg = 0.0
        self.sieges = {}
        self.propositions = []
        self.propositions_deposees = 0
        self.paix = []
        self.hommages = []
        self.batailles = []
        self.degats = {}
        self.assauts_ordonnes = []
        self.commande_ses_batailles = False
        self.graine = 0

    @property
    def date_simulation(self) -> dict[str, int]:
        """Date dérivée du compteur ; une nouvelle valeur à chaque lecture."""
        return date_de_tick(self.ticks_ecoules)

    @classmethod
    def lire_carte(cls) -> dict:
        """La carte figée enrichie en mémoire de la pluie et de la crue."""
        if not CARTE_PATH.is_file():
            raise FileNotFoundError(
                f"Carte du monde introuvable : {CARTE_PATH}. "
                "Elle est versionnée : la récupérer avec "
                "`git checkout -- data/world-1400.json`."
            )
        document = json.loads(CARTE_PATH.read_text(encoding="utf-8"))
        positions = charger_positions()
        pluies = pluie_par_cellule(
            positions,
            charger_releves(),
            charger_latitude_moyenne_pluie(),
        )
        pluie_par_id = {pluie.cell_id: pluie.mm_par_an for pluie in pluies}
        traversees = {
            cellule.cell_id
            for cellule in cellules_traversees(
                charger_points(),
                positions,
                charger_latitude_moyenne_fleuve(),
            )
        }
        for enregistrement in document["cellules"]:
            cell_id = enregistrement["cell_id"]
            if cell_id not in pluie_par_id:
                raise PositionCelluleInconnue(
                    f"pluie absente pour cell_id={cell_id}"
                )
            enregistrement["pluie_mm_par_an"] = pluie_par_id[cell_id]
            enregistrement["crue_mm_par_an"] = (
                constantes.CRUE_EQUIVALENT_PLUIE_MM
                if cell_id in traversees
                else 0.0
            )
        return document

    @classmethod
    def charger(cls, rng_seed: int = 0, carte_doc: dict | None = None) -> "World":
        """
        Amorce le monde à partir de la carte figée.

        Le nombre de cellules est dérivé du fichier — jamais codé en dur.

        `carte_doc` permet d'amorcer depuis une carte déjà en mémoire au lieu
        du disque. Sert aux sondes qui demandent « le moteur lit-il cette
        couche ? » : altérer la carte APRÈS le chargement ne prouverait rien
        d'un moteur qui la lit AU chargement. Aucun appelant du jeu ne s'en
        sert ; le comportement par défaut est inchangé.
        """
        rng = random.Random(rng_seed)

        if carte_doc is None:
            carte_doc = cls.lire_carte()

        raw_cells = sorted(carte_doc["cellules"], key=lambda cellule: cellule["cell_id"])
        raw_adjacency = carte_doc["adjacence"]
        carte = _poser_les_parts_cultivees({int(raw["cell_id"]): raw for raw in raw_cells})
        carte_meta = {cle: valeur for cle, valeur in carte_doc.items()
                      if cle not in ("cellules", "adjacence")}
        attribution = attribuer_villes(carte_doc, charger_villes())
        populations_villes = {}
        for ville in attribution.entrees:
            cid = attribution.placees.get(ville.nom)
            if cid is not None:
                populations_villes[cid] = populations_villes.get(cid, 0) + ville.population

        # L'amorçage se fait en deux temps, et l'ordre porte : la population
        # d'une cellule se dérive de ce que cette cellule produit, et la
        # production se lit sur une cellule. On construit donc la cellule
        # vide, on lui demande ce qu'elle nourrit, puis on la peuple.
        from sim.engine import population_soutenable_de

        cells: dict = {}
        populations_bourg_amorcage = {}
        populations_soutenables = {}
        for raw in raw_cells:
            cid = raw["cell_id"]
            area = raw["area_km2"]
            cellule_vide = Cell(
                cell_id=cid, area_km2=area, population=0,
                stocks={}, hunger_ticks=0, food_deficit_kg=0.0,
                mortality_remainder=0.0, natalite_remainder=0.0,
                migration_remainder=0.0,
            )
            soutenable = population_soutenable_de(cellule_vide, carte)
            populations_soutenables[cid] = soutenable
            pop_rurale = _seed_population(soutenable, rng)
            pop = max(pop_rurale, populations_villes.get(cid, 0))
            metiers = foyers.metiers_d_amorcage(pop, raw.get("gisements") or [])
            stock = _seed_food_stock(pop)
            cell = Cell(
                cell_id=cid,
                area_km2=area,
                population=pop,
                habitants_par_metier=metiers,
                stocks={},
                hunger_ticks=0,
                food_deficit_kg=0.0,
                # Monde amorcé : aucune fraction de mort en attente.
                # La sentinelle -1.0 signifie « non calculé », jamais « nul ».
                mortality_remainder=0.0,
                # Monde amorcé : aucune fraction de naissance en attente.
                natalite_remainder=0.0,
                migration_remainder=0.0,
            )
            ecrire_stock_marchandise(cell, MARCHANDISE_NOURRITURE, stock)
            cell.lieux = amorcer_lieux(cell)
            _porter_la_soudure_dans_chaque_lieu(cell)
            bourg = cell.lieux[0]
            if bourg.rang != 0:
                raise ValueError(
                    f"cellule {cid} : le lieu de rang 0 manque après l'amorçage"
                )
            populations_bourg_amorcage[cid] = bourg.population
            cells[cid] = cell

        monde = cls(cells=cells, adjacency=raw_adjacency,
                   carte=carte, carte_meta=carte_meta,
                   attribution_villes=attribution)
        monde.graine = rng_seed
        monde.populations_bourg_amorcage = populations_bourg_amorcage
        monde.populations_soutenables = populations_soutenables
        monde.parts_cultivees = {cid: carte[cid][constantes.CLE_PART_CULTIVEE] for cid in sorted(carte)}
        monde.maisons = charger_registre_maisons(monde.carte)
        from sim.maitres import attribuer_maitres

        maitres, plausibles = attribuer_maitres(monde)
        for cid, cellule in monde.cells.items():
            for lieu in cellule.lieux:
                if (cid, lieu.rang) in maitres:
                    ecrire_maitre(lieu, maitres[cid, lieu.rang])
        monde.maisons = tuple(sorted(monde.maisons + plausibles, key=lambda m: m.id))
        # Les fiches plausibles doivent aussi respecter le registre chargé,
        # avant que les routes utilisent leurs références aux suzerains.
        maisons_connues = {maison.id for maison in monde.maisons}
        for maison in monde.maisons:
            if maison.suzerain is not None and maison.suzerain not in maisons_connues:
                raise AssertionError(
                    f"registre chargé : vassal {maison.id}, "
                    f"suzerain {maison.suzerain!r} inconnu"
                )
        # Les guerres, les trêves et les revendications de 1400 nomment des maisons du registre.
        from sim.raisons import poser_la_table_de_1400
        poser_la_table_de_1400(monde)
        # Une fois, après les maîtres : les noms des personnes et le prélèvement lisent ces places sans recalcul.
        from sim.convois import routes_des_lieux, dus_des_vassaux
        from sim.places import places_du_monde

        places = places_du_monde(monde)
        sources = sources_des_noms(monde)
        monde.personnages, monde.chefs = construire_personnages(monde, places, sources)
        monde.aires_des_terres = aires_des_terres(monde, sources)
        famille.installer(monde)
        monde.routes_des_lieux = routes_des_lieux(monde, places)
        monde.dus_des_vassaux = dus_des_vassaux(monde, places)
        monde.greniers = {maison.id: {} for maison in monde.maisons}
        monde.parts = {maison.id: constantes.PART_COUTUMIERE for maison in monde.maisons}
        from sim import monnaie

        monnaie.installer(monde)
        from sim import (biens, cour, dette, empire, foncier, intrigue, lois, marche, negoce, ordres, papes, productions,
                         requetes, vassalite)

        monde.terroirs = productions.terroirs_du_monde(monde)
        biens.installer(monde)
        negoce.installer(monde)
        marche.installer(monde)
        dette.installer(monde)
        foncier.installer(monde)
        vassalite.installer(monde)
        ordres.installer(monde)
        lois.installer(monde)
        requetes.installer(monde)
        intrigue.installer(monde)
        cour.installer(monde)
        empire.installer(monde)
        papes.installer(monde)
        # Le marché des terres est l'un des faits dont une promesse dépend : elles sont jugées avec lui.
        from sim.diplomatie import noter_les_promesses_jugees

        noter_les_promesses_jugees(monde)
        from sim.places import ancres_des_bourgs

        monde.ancres_des_bourgs = ancres_des_bourgs(monde)
        # Les villes dessinées ont leurs ateliers dès le premier jour.
        from sim import metiers

        metiers.installer(monde)
        # Les derniers tirages du chargement : le feu et la fièvre des villes dessinées (sim.quartiers), la peste
        # (sim.peste), puis la famille ne décalent rien d'autre.
        monde.graine_des_villes = rng.getrandbits(BITS_DE_LA_GRAINE_DES_VILLES)
        monde.graine_de_la_famille = rng.getrandbits(BITS_DE_LA_GRAINE_DES_VILLES)
        return monde

    def to_dict(self) -> dict:
        """
        Sérialisation canonique pour calcul d'empreinte SHA256.
        Les clés sont triées pour garantir le déterminisme.
        """
        document = {
            "cells": {
                str(cid): cellule_vers_dict(c)
                for cid, c in sorted(self.cells.items())
            },
            "plans": {
                str(cid): plan.to_dict()
                for cid, plan in sorted(self.plans.items())
            },
            "ticks_ecoules": self.ticks_ecoules,
            "maisons": [dataclasses.asdict(maison)
                        for maison in sorted(self.maisons, key=lambda m: m.id)],
            "personnages": copy.deepcopy(sorted(self.personnages, key=lambda p: p['id'])),
            "chefs": copy.deepcopy(dict(sorted(self.chefs.items()))),
        }
        if self.famille is not None:
            document["famille"] = self.famille.en_document()
        if self.maison_du_joueur is not None:
            document["maison_du_joueur"] = self.maison_du_joueur
        greniers = {
            identifiant: {nom: panier[nom] for nom in sorted(panier)}
            for identifiant, panier in sorted(self.greniers.items())
            if panier
        }
        if greniers:
            document["greniers"] = greniers
        if self.pertes_kg != 0.0:
            document["pertes_kg"] = self.pertes_kg
        parts = {i: p for i, p in sorted(self.parts.items()) if p != constantes.PART_COUTUMIERE}
        if parts:
            document["parts"] = parts
        if self.monnaie is not None:
            document["monnaie"] = self.monnaie.en_document()
        for nom, etat in (("biens", self.biens), ("negoce", self.negoce), ("marche", self.marche), ("dettes", self.dettes), ("foncier", self.foncier)):
            if etat is not None:
                document[nom] = etat.en_document()
        for nom, etat in (("vassalite", self.vassalite), ("ordres", self.ordres), ("lois", self.lois), ("requetes", self.requetes),
                          ("intrigues", self.intrigues), ("cour", self.cour), ("empire", self.empire),
                          ("eglise", self.eglise)):
            if etat is not None and (lu := etat.en_document()):
                document[nom] = lu
        if self.missions:
            document["missions"] = {maison: dict(sorted(prises.items())) for maison, prises in sorted(self.missions.items())}
        from sim.heritage import SOURCE as _famille_de_droit
        from sim.intrigue import SOURCE as _intrigue
        from sim.missions import SOURCE as _mission
        from sim.vassalite import SOURCE as _hommage
        gagnes = [r for r in self.revendications if r.raison.source in (_mission, _hommage, _famille_de_droit, _intrigue)]
        if gagnes:
            document["droits_gagnes"] = [{"maison": r.maison, "cible": r.cible, "raison": r.raison.en_document()} for r in gagnes]
        if self.convois:
            from sim import prelevement
            document["convois"] = prelevement.charges_en_route(self)
        if self.mange_convois_kg:
            document["mange_convois_kg"] = self.mange_convois_kg
        if self.secours:
            document["secours"] = sorted(
                [cid, rang, arrivee, kg]
                for arrivee, charges in self.secours.items()
                for (cid, rang), kg in charges.items()
            )
        if self.modificateurs:
            document["modificateurs"] = [pose.en_document() for pose in self.modificateurs]
        if self.jauges:
            document["jauges"] = {maison: dict(sorted(valeurs.items()))
                                  for maison, valeurs in sorted(self.jauges.items())}
        if self.niveaux_de_province:
            document["niveaux_de_province"] = dict(sorted(self.niveaux_de_province.items()))
        if self.batiments_de_province:
            document["batiments_de_province"] = [b.en_document() for b in self.batiments_de_province]
        if self.cites:
            document["cites"] = {str(cid): cite.en_document() for cid, cite in sorted(self.cites.items())}
        if self.metiers:
            document["metiers"] = {str(cid): etat.en_document() for cid, etat in sorted(self.metiers.items())}
        if self.quartiers:
            document["quartiers"] = {str(cid): etat.en_document() for cid, etat in sorted(self.quartiers.items())}
        if self.peste is not None and self.peste.vagues:
            document["peste"] = self.peste.en_document()
        if self.consignes:
            document["consignes"] = {str(cid): c.en_document() for cid, c in sorted(self.consignes.items())}
        if self.evenements:
            document["evenements"] = {maison: copy.deepcopy(evenement)
                                      for maison, evenement in sorted(self.evenements.items())}
        if self.guerres:
            document["guerres"] = [g.en_document() for g in self.guerres]
        if self.treves:
            document["treves"] = [t.en_document() for t in self.treves]
        if self.alliances:
            document["alliances"] = [a.en_document() for a in self.alliances]
        if self.alliances_finies:
            document["alliances_finies"] = [dict(finie) for finie in self.alliances_finies]
        if self.souvenirs:
            document["souvenirs"] = [s.en_document() for s in self.souvenirs]
        if self.demandes:
            document["demandes"] = [d.en_document() for d in self.demandes]
        if self.demandes_deposees:
            document["demandes_deposees"] = self.demandes_deposees
        if self.armees:
            document["armees"] = [a.en_document() for a in self.armees]
        if self.armees_levees:
            document["armees_levees"] = self.armees_levees
        if self.prises:
            document["prises"] = copy.deepcopy(self.prises)
        if self.morts_des_armees:
            document["morts_des_armees"] = self.morts_des_armees
        if self.mange_par_les_armees_kg:
            document["mange_par_les_armees_kg"] = self.mange_par_les_armees_kg
        if self.sieges:
            document["sieges"] = [siege.en_document() for _cid, siege in sorted(self.sieges.items())]
        if self.propositions:
            document["propositions"] = [p.en_document() for p in self.propositions]
        if self.propositions_deposees:
            document["propositions_deposees"] = self.propositions_deposees
        if self.paix:
            document["paix"] = copy.deepcopy(self.paix)
        if self.hommages:
            document["hommages"] = copy.deepcopy(self.hommages)
        if self.batailles:
            document["batailles"] = [e.en_document() for e in self.batailles]
        if self.degats:
            document["degats"] = {str(cid): [d.en_document() for d in degats] for cid, degats in sorted(self.degats.items())}
        if self.assauts_ordonnes:
            document["assauts_ordonnes"] = list(self.assauts_ordonnes)
        if self.commande_ses_batailles:
            document["commande_ses_batailles"] = True
        if self.graine:
            document["graine"] = self.graine
        return document
