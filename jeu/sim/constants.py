"""
Constantes nommées du moteur de simulation.

Une seule place pour tout ce qui se règle. Le corps d'une fonction du
moteur ne contient aucun littéral numérique en dehors de 0, 1 et -1 —
vérifié par `sim/tests/test_no_hardcoded.py`.

Toutes les valeurs sont documentées dans `sim/MODELE.md`, et toutes les
durées dérivent de TICK_DURATION_DAYS : jamais un second littéral de temps.
"""

import math
import tomllib
from contextlib import contextmanager
from pathlib import Path

from sim.lecture_toml import lire_toml

# Surface indicative d'un lieu autour de son bourg ; règle de découpage de niveau 2.
# Elle ne décrit ni les frontières ni la position réelle de ces lieux.
SURFACE_KM2_PAR_LIEU = 1000.0

# Niveau 2 : les premiers lieux du siège forment le domaine d'une seigneurie.
LIEUX_DE_LA_SEIGNEURIE = 4
# Niveau 2 : les autres lieux se regroupent sous des seigneurs plausibles.
LIEUX_PAR_SEIGNEUR_PLAUSIBLE = 3

# Niveau 2 : deux lieux d'une cellule restent écartés d'au moins cette
# fraction de la racine carrée de la surface d'un lieu (0,5 × √1000 km² ≈ 16 km).
ECART_MIN_ENTRE_LIEUX = 0.5
# Tirages au plus pour placer un lieu dans sa cellule ; au-delà, la cellule est
# refusée en se nommant, jamais tassée.
TIRAGES_MAX_PAR_LIEU = 10_000
# Lignes de balayage essayées pour trouver un point intérieur quand le centroïde
# d'une cellule tombe hors de son polygone (cellule en croissant, côte découpée).
BALAYAGES_INTERIEURS = 16
# Précision publiée d'un point : le millimètre en mètres EPSG:3035, le centimètre en degrés.
# Les derniers bits de la trigonométrie (projection, projection inverse) changent d'une
# plateforme à l'autre ; le point publié, lui, est le même partout.
DECIMALES_POINT_METRES = 3
DECIMALES_POINT_DEGRES = 7

# --- Les noms de l'atlas (sim/atlas.py) : des noms et des places de niveau 1, un contrôle de niveau 2 ---
# Un fleuve se trace d'au moins deux points, sa source et sa mer.
POINTS_MIN_FLEUVE = 2
# Un point servi à plat a deux nombres, x puis y ; un lac se ferme d'au moins trois points.
COORDONNEES_PAR_POINT = 2
POINTS_MIN_LAC = 3
# Pour juger qu'un bout de fleuve est à moins d'un pas de la côte, on cherche de la mer sur ce
# nombre de directions également réparties, à chacun des rayons d'une couronne divisée en
# ANNEAUX_DE_SONDE parts égales d'un pas. Une mer plus étroite que l'écart entre deux sondes
# peut passer inaperçue : le contrôle ne refuse qu'un bout franchement dans les terres.
DIRECTIONS_DE_SONDE = 16
ANNEAUX_DE_SONDE = 4

# --- La forme des lieux (sim/formes.py) : un dessin de niveau 2, jamais une grandeur du monde ---
# Arrondie au mètre, la carte figée laisse des sommets à moins de cette distance d'un côté
# qui passe par eux ; le dessin les pose sur ce côté. Un mètre et demi couvre l'arrondi
# des deux bouts du côté et du sommet.
ACCROCHE_SOMMET_M = 1.5
# Le bord entre deux cellules se brise dans un losange dont ce segment est la grande
# diagonale ; sa demi-largeur vaut cette fraction de la longueur du segment.
RAPPORT_LOSANGE = 0.2
# Le premier écart du milieu, en fraction de la longueur du segment ; chaque niveau de
# subdivision le multiplie par AMORTI_BRISURE. Au-dessus de 0,5, le trait se heurte plus
# finement qu'il ne se courbe, comme une frontière qui suit vallées et crêtes.
ECART_BRISURE = 0.35
AMORTI_BRISURE = 0.6
# La subdivision s'arrête quand un morceau du bord est plus court que ce pas, en mètres.
PAS_BRISURE_M = 1500.0
# Un losange qui touche un autre côté, une place ou un autre losange se rétrécit de moitié,
# au plus ce nombre de fois ; au-delà, le segment reste droit.
ESSAIS_LOSANGE = 6
# Un bord dont aucun sommet ne s'écarte de son segment de plus de cette distance, en
# mètres, compte pour droit.
ECART_MIN_BRISE_M = 100.0

# --- Marchandises ---

# Première marchandise du panier ; seule entrée réellement simulée pour l'instant.
MARCHANDISE_NOURRITURE = "nourriture"

# Marchandise générique issue de la façonnage des matières premières ; niveau 2.
MARCHANDISE_OBJET = "objet"

# Les minerais que la frappe attend : ils ne se façonnent pas en objet (sim/monnaie.py).
MARCHANDISES_MONNAYEES = ("argent", "or")

# Part du stock de matière première façonnée par tick ; niveau 2.
TAUX_FABRICATION_PAR_TICK = 0.05

# Kilogrammes d'objet produits par kilogramme de matière consommée ; niveau 2.
RENDEMENT_FABRICATION = 0.6

# Part du stock alimentaire d'un grenier perdue en un an, par rongeurs et moisissure.
# Niveau 2, plausible, jamais sourcé. La part d'un tick se relit dans greniers.py.
PERTE_GRENIER_PAR_AN = 0.25


def fabrication_kg(stock_brut_kg: float) -> tuple[float, float]:
    """
    Consommation et production d'un tick de façonnage pour un stock brut.

    Relit TAUX_FABRICATION_PAR_TICK et RENDEMENT_FABRICATION à chaque appel.
    """
    consomme = stock_brut_kg * TAUX_FABRICATION_PAR_TICK
    produit = consomme * RENDEMENT_FABRICATION
    return consomme, produit

# --- Base de temps unique ---

# Durée d'un tick en jours (proxy paramétrique, voir MODELE.md).
# Toutes les constantes temporelles ci-dessous sont dérivées de cette valeur.
TICK_DURATION_DAYS = 1

# Jours de l'année calendaire ; les grandeurs annuelles (rendement, natalité) s'en dérivent.
CALENDAR_DAYS_PER_YEAR = 365

# Fenêtre de lecture : trente jours à un jour par tick, pas une règle du monde.
FENETRE_FLUX_TICKS = 30

# --- Production alimentaire ---

# Rendement net d'un km² mis en culture : kilogrammes de grain par tick, semence et
# jachère déduites. Il ne vaut que pour la terre cultivée : la part cultivée de chaque
# cellule (`data/population-1400.json`) et ses facteurs de relief, d'eau et de saison
# disent combien de ses km² le portent (voir MODELE.md).
#
# Rendement brut des grains en Angleterre de 1250 à 1450 : 470 à 1 000 kg par hectare
# ensemencé (Broadberry, English Agricultural Output 1250–1450, 2008, cité par
# Wikipédia en anglais, Agriculture in the Middle Ages) ; le milieu de la fourchette.
RENDEMENT_BRUT_KG_PAR_HA_ENSEMENCE = 735.0
# Grains récoltés pour un grain semé, blé des domaines de Battle Abbey en Sussex, 1350–1399
# (Brandon, Economic History Review, 1972, même article) : un grain sur 4,34 retourne au champ.
GRAINS_RECOLTES_PAR_GRAIN_SEME = 4.34
# Assolement triennal : deux soles ensemencées sur trois, la troisième en jachère (niveau 2).
PART_ENSEMENCEE_DE_LA_TERRE_CULTIVEE = 2 / 3
HECTARES_PAR_KM2 = 100
# ≈ 103 kg/km²/jour.
FOOD_PRODUCTION_KG_PER_KM2_PER_TICK = (
    RENDEMENT_BRUT_KG_PAR_HA_ENSEMENCE * HECTARES_PAR_KM2
    * (1 - 1 / GRAINS_RECOLTES_PAR_GRAIN_SEME) * PART_ENSEMENCEE_DE_LA_TERRE_CULTIVEE
    / CALENDAR_DAYS_PER_YEAR * TICK_DURATION_DAYS
)

# Bras par km² cultivé, niveau 2 : calibrés sur le lieu médian au pic annuel
# de sa saison agricole (voir MODELE.md) ; le km² cultivé porte la part cultivée.
BRAS_AUX_CHAMPS_PAR_KM2 = 95.0


# --- Eau dans le rendement (fidélité niveau 2) ---

# En dessous de cette pluie annuelle, la culture pluviale est impossible ;
# ordre de grandeur plausible niveau 2, jamais sourcé.
PLUIE_SANS_CULTURE_MM = 250.0

# À partir de cette pluie annuelle, l'eau ne limite plus les champs ;
# ordre de grandeur plausible niveau 2, jamais sourcé.
PLUIE_PLEINE_CULTURE_MM = 400.0

# Eau laissée aux champs par la crue annuelle du Nil ; niveau 2, jamais sourcé.
CRUE_EQUIVALENT_PLUIE_MM = 600.0

# Part de nourriture tirée du parcours des troupeaux en terre sèche ;
# ordre de grandeur plausible niveau 2, jamais sourcé.
FACTEUR_EAU_PLANCHER = 0.05


def facteur_eau(pluie_mm_par_an: float) -> float:
    """Facteur agricole croissant de la pluie, relu des constantes."""
    seuil_bas = PLUIE_SANS_CULTURE_MM
    seuil_haut = PLUIE_PLEINE_CULTURE_MM
    plancher = FACTEUR_EAU_PLANCHER
    if pluie_mm_par_an <= seuil_bas:
        return plancher
    if pluie_mm_par_an >= seuil_haut:
        return 1.0
    progression = (pluie_mm_par_an - seuil_bas) / (seuil_haut - seuil_bas)
    return plancher + (1.0 - plancher) * progression


# --- Saison dans le rendement (fidélité niveau 2) ---

# Durée d'un jour d'équinoxe — niveau 1 (douze heures partout).
DUREE_JOUR_EQUINOXE_H = 12.0

# Sensibilité du rendement à l'écart de durée du jour par rapport à l'équinoxe ;
# ordre de grandeur plausible niveau 2, jamais sourcé.
SENSIBILITE_SAISON = 0.5

# Rang du solstice d'été dans l'année calendaire ; niveau 2.
JOUR_SOLSTICE_ETE = 172


def jour_de_tick(numero_tick: int | None) -> int:
    """
    Jour de l'année pour un numéro de tick ; absence = premier jour.

    Relit TICK_DURATION_DAYS et CALENDAR_DAYS_PER_YEAR à chaque appel.
    """
    if numero_tick is None:
        return 0
    return (numero_tick * TICK_DURATION_DAYS) % CALENDAR_DAYS_PER_YEAR


def jour_solstice_ete() -> int:
    """Rang du solstice d'été ; relu à chaque appel."""
    return JOUR_SOLSTICE_ETE


def jour_solstice_hiver() -> int:
    """Rang du solstice d'hiver, dérivé de la base de temps."""
    return (JOUR_SOLSTICE_ETE + CALENDAR_DAYS_PER_YEAR // FACTEUR_DEUX) % CALENDAR_DAYS_PER_YEAR


def duree_jour_h(jour: int, ete_h: float, hiver_h: float) -> float:
    """
    Durée du jour à une date, oscillant entre les deux solstices de la cellule.

    Relit JOUR_SOLSTICE_ETE et CALENDAR_DAYS_PER_YEAR à chaque appel.
    """
    moyenne_h = (ete_h + hiver_h) / FACTEUR_DEUX
    amplitude_h = (ete_h - hiver_h) / FACTEUR_DEUX
    annee = CALENDAR_DAYS_PER_YEAR
    solstice = JOUR_SOLSTICE_ETE
    return moyenne_h + amplitude_h * math.cos(math.tau * (jour - solstice) / annee)


def facteur_saison(duree_jour_h_val: float) -> float:
    """
    Modulation du rendement selon la durée du jour, par rapport à l'équinoxe.

    Relit SENSIBILITE_SAISON et DUREE_JOUR_EQUINOXE_H à chaque appel.
    Le plancher à zéro est un invariant physique : pas de production négative.
    """
    equinoxe = DUREE_JOUR_EQUINOXE_H
    sensibilite = SENSIBILITE_SAISON
    ecart = (duree_jour_h_val - equinoxe) / equinoxe
    plancher = 0.0
    return max(plancher, 1.0 + sensibilite * ecart)


# Moyennes annuelles déjà calculées. La clé porte TOUTES les constantes que
# le calcul relit : changer l'une d'elles change la clé, donc rate le cache et
# recalcule. Sans cela, un test qui remplace une constante en mémoire
# mesurerait une valeur figée en croyant mesurer le nouveau régime.
_moyennes_annuelles: dict[tuple, float] = {}


def facteur_saison_moyen_annuel(ete_h: float, hiver_h: float) -> float:
    """
    Moyenne du facteur saisonnier sur une année calendaire complète.

    Somme jour par jour, divisée par le nombre de jours dérivé des constantes
    de temps — pas la valeur 1 supposée.

    Le résultat ne dépend que de ses deux arguments et des constantes citées
    dans la clé ci-dessous ; il est donc gardé plutôt que refait à chaque
    appel. C'est une année entière de calcul par cellule et par tick.
    """
    cle = (
        ete_h,
        hiver_h,
        CALENDAR_DAYS_PER_YEAR,
        JOUR_SOLSTICE_ETE,
        DUREE_JOUR_EQUINOXE_H,
        SENSIBILITE_SAISON,
        FACTEUR_DEUX,
    )
    garde = _moyennes_annuelles.get(cle)
    if garde is not None:
        return garde

    annee = CALENDAR_DAYS_PER_YEAR
    total = 0.0
    jour = 0
    while jour < annee:
        duree = duree_jour_h(jour, ete_h, hiver_h)
        total += facteur_saison(duree)
        jour += 1
    moyenne = total / annee
    _moyennes_annuelles[cle] = moyenne
    return moyenne


# --- Extraction minière (fidélité niveau 2) ---

# Kilogrammes extraits par habitant et par tick sur un gisement notable ;
# ordre de grandeur plausible niveau 2, jamais sourcé.
EXTRACTION_KG_PAR_HABITANT_PAR_TICK = 0.02

# Facteurs de débit par classe de richesse du gisement ; niveau 2.
FACTEUR_RICHESSE_MAJEURE = 2.0
FACTEUR_RICHESSE_NOTABLE = 1.0
FACTEUR_RICHESSE_MINEURE = 0.4


def extraction_kg_par_habitant_par_tick() -> float:
    """Débit unitaire par habitant ; relu à chaque appel."""
    return EXTRACTION_KG_PAR_HABITANT_PAR_TICK


def facteurs_richesse_extraction() -> dict[str, float]:
    """
    Table des facteurs de débit par classe de richesse d'un gisement.

    Relue les constantes nommées à chaque appel : un test de régime qui
    remplace une constante en mémoire doit changer le moteur.
    """
    return {
        "majeure": FACTEUR_RICHESSE_MAJEURE,
        "notable": FACTEUR_RICHESSE_NOTABLE,
        "mineure": FACTEUR_RICHESSE_MINEURE,
    }


# Part de la population qu'un gisement notable occupe ; niveau 2.
PART_MINIERE_PAR_GISEMENT = 0.05

# Foyers par métier : ordre de grandeur plausible d'un ménage, niveau 2.
TAILLE_FOYER = 5
METIER_MINEURS = "mineurs"
METIER_PAYSANS = "paysans"
METIER_OUVRIERS = "ouvriers"
METIER_ARTISANS = "artisans"
METIER_AUTOCONSTRUCTEURS = "autoconstructeurs"
MAISONS_OUVERTES_PAR_JOUR = 1  # Par bourg, niveau 2.
SURFACE_M2_PAR_FOYER_LOGE = 40  # Logement des artisans, niveau 2.
SURFACE_M2_PAR_FOYER_ARTISAN = 40  # Emploi par emprise, niveau 2.
FABRICATION_KG_PAR_ARTISAN_PAR_TICK = 5  # Matière façonnée par personne, niveau 2.

SALAIRE_JOURNEE_KG = 3  # Niveau 2, plausible : grain par personne et journée de chantier.
# Déblai, nivellement et fossés d'une route en terre battue ; niveau 2.
TRAVAIL_ROUTE_JOURNEES_PAR_M2 = 0.5
DEBIT_ROUTE_KG_PAR_M_PAR_TICK = 5000.0 * TICK_DURATION_DAYS

# Arpentage, bornage, défrichage et clôture d’un lot à bâtir ; niveau 2.
TRAVAIL_PARCELLE_JOURNEES_PAR_M2 = 0.1

# Fondations, murs de pisé, charpente et couverture par m² d’emprise ; niveau 2.
TRAVAIL_BATIMENT_JOURNEES_PAR_M2 = 2

# Levée, fondation et parement d'une enceinte, par mètre de périmètre ; niveau 2.
TRAVAIL_ENCEINTE_JOURNEES_PAR_M = 30
ASSISE_ENCEINTE_M = 6  # Largeur totale au sol du mur, niveau 2, relue au contrôle.

# Plafond : une cellule ne devient jamais entièrement minière. Invariant,
# pas un réglage de confort — sans lui une cellule chargée de gisements
# majeurs verrait toute sa population descendre à la mine.
PART_MINIERE_MAXIMALE = 0.30


def part_miniere_de(gisements, facteurs_richesse) -> float:
    """
    Part de la population occupée par les gisements de la cellule.

    Relit PART_MINIERE_PAR_GISEMENT et PART_MINIERE_MAXIMALE à chaque appel.
    Un gisement incomplet (sans ressource ou sans richesse) est ignoré.
    Une richesse hors des trois classes ne compte pas : le moteur la refuse
    à l'extraction.
    """
    if not gisements:
        return 0.0
    total = 0.0
    part_par = PART_MINIERE_PAR_GISEMENT
    plafond = PART_MINIERE_MAXIMALE
    for gisement in gisements:
        if not isinstance(gisement, dict):
            continue
        if gisement.get("ressource") is None or gisement.get("richesse") is None:
            continue
        richesse = gisement.get("richesse")
        if richesse not in facteurs_richesse:
            continue
        total += part_par * facteurs_richesse[richesse]
    return min(plafond, total)


# --- Relief dans le rendement (fidélité niveau 2) ---

# Facteurs de production par classe de relief : ordres de grandeur plausibles
# niveau 2, jamais sourcés historiquement.
FACTEUR_RELIEF_PLAINE = 1.0
FACTEUR_RELIEF_COLLINE = 0.80
FACTEUR_RELIEF_MONTAGNE = 0.45
FACTEUR_RELIEF_HAUTE_MONTAGNE = 0.15
FACTEUR_RELIEF_MARAIS = 0.50


def facteurs_production_par_relief() -> dict[str, float]:
    """
    Table des facteurs de production par classe de relief.

    Relue les constantes nommées à chaque appel : un test de régime qui
    remplace une constante en mémoire doit changer le moteur.
    """
    return {
        "plaine": FACTEUR_RELIEF_PLAINE,
        "colline": FACTEUR_RELIEF_COLLINE,
        "montagne": FACTEUR_RELIEF_MONTAGNE,
        "haute_montagne": FACTEUR_RELIEF_HAUTE_MONTAGNE,
        "marais": FACTEUR_RELIEF_MARAIS,
    }


# --- Relief dans le transport (fidélité niveau 2) ---

# Facteurs de capacité de transport par classe de relief : ordres de grandeur
# plausibles niveau 2, jamais sourcés historiquement — échelle distincte de
# la production (un marais se traverse mal et produit mal, sans coïncidence
# garantie entre les deux tables).
FACTEUR_TRANSPORT_PLAINE = 1.00
FACTEUR_TRANSPORT_COLLINE = 0.70
FACTEUR_TRANSPORT_MARAIS = 0.40
FACTEUR_TRANSPORT_MONTAGNE = 0.30
FACTEUR_TRANSPORT_HAUTE_MONTAGNE = 0.10


def facteurs_transport_par_relief() -> dict[str, float]:
    """
    Table des facteurs de capacité de transport par classe de relief.

    Relue les constantes nommées à chaque appel : un test de régime qui
    remplace une constante en mémoire doit changer le moteur.
    """
    return {
        "plaine": FACTEUR_TRANSPORT_PLAINE,
        "colline": FACTEUR_TRANSPORT_COLLINE,
        "marais": FACTEUR_TRANSPORT_MARAIS,
        "montagne": FACTEUR_TRANSPORT_MONTAGNE,
        "haute_montagne": FACTEUR_TRANSPORT_HAUTE_MONTAGNE,
    }


# Nourriture amenée par chaque chemin des champs au bourg, freinée par le relief.
# Niveau 2 : cinq charrettes d'une demi-tonne par jour ; plausible, jamais sourcé.
CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK = 2500.0 * TICK_DURATION_DAYS


def capacite_chemins_interieurs_kg(nombre_chemins, facteur_transport) -> float:
    """Relit la capacité intérieure ; une capacité infinie est acceptée."""
    capacite = CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK
    if math.isnan(capacite) or capacite < 0:
        raise ValueError("CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK invalide")
    return capacite * nombre_chemins * facteur_transport


# Piste achevée du bourg vers un lieu de sa cellule, contre le chemin de terre.
# Niveau 2 : quatre fois plus de grain, dans un cône de 30° ; plausible, jamais sourcé.
FACTEUR_ROUTE_INTERIEURE = 4
ANGLE_ROUTE_INTERIEURE_DEGRES = 30


# --- Variabilité de rendement ---

# Le rendement de chaque cellule est multiplié par un facteur uniforme
# tiré du rng à chaque tick (fluctuations climatiques/agronomiques).
# Distribution : rng.uniform(RNG_YIELD_LOW, RNG_YIELD_HIGH)
# Documentée dans MODELE.md.
RNG_YIELD_LOW = 0.5
RNG_YIELD_HIGH = 1.5

# --- Consommation alimentaire ---

# Consommation alimentaire par personne et par tick, en kilogrammes de grain.
# Pain mangé par personne et par jour au XIVe siècle : 1 à 1,5 kg, d'une région à
# l'autre (Wikipédia en anglais, Medieval cuisine) ; le bas de la fourchette, pour une
# population qui compte ses enfants.
PAIN_KG_PAR_PERSONNE_PAR_JOUR = 1.0
# Grain par kilo de pain : le blutage retire le son, la pâte prend son eau (niveau 2).
GRAIN_KG_PAR_KG_DE_PAIN = 0.75
# 0,75 kg : une fraction exacte en binaire, la soudure reste un nombre entier de kilos.
FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK = (
    PAIN_KG_PAR_PERSONNE_PAR_JOUR * GRAIN_KG_PAR_KG_DE_PAIN * TICK_DURATION_DAYS
)


def consommation_kg_par_habitant_par_tick(marchandise: str) -> float:
    """
    Kilogrammes consommés par habitant et par tick pour une marchandise.

    Seul lieu du moteur qui distingue une marchandise d'une autre pour la
    consommation. Relit les constantes nommées à chaque appel.
    """
    if marchandise == MARCHANDISE_NOURRITURE:
        return FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
    return 0.0

# --- Commerce inter-cellules ---

# Débit par kilomètre de frontière partagée (niveau 2) : une arête de 1 000 m
# produit la même capacité que TRADE_CAPACITY_KG_PER_EDGE_PER_TICK.
DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK = 200.0 * TICK_DURATION_DAYS

# Conversion mètres → kilomètres ; relue via metres_par_km() pour ne pas figer
# une constante de conversion dans le balayage du monde d'épreuve.
METRES_PAR_KM = 1000.0


def metres_par_km() -> float:
    """Relit METRES_PAR_KM à chaque appel."""
    return METRES_PAR_KM


# Capacité de transport maximale par arête d'adjacence et par tick (kg).
# Proxy paramétrique : convoi à dos de mulet ≈ 200 kg/jour sur une
# liaison rurale (voir MODELE.md).
TRADE_CAPACITY_KG_PER_EDGE_PER_TICK = 200.0 * TICK_DURATION_DAYS

# Débit maritime par kilomètre de façade (niveau 2) : dix fois le débit
# terrestre au kilomètre — un navire porte sans commune mesure ce que porte
# un convoi de bêtes de somme.
DEBIT_KG_PAR_KM_DE_COTE_PAR_TICK = 2000.0 * TICK_DURATION_DAYS


def debit_maritime_kg_par_km() -> float:
    """Relit DEBIT_KG_PAR_KM_DE_COTE_PAR_TICK à chaque appel."""
    return DEBIT_KG_PAR_KM_DE_COTE_PAR_TICK

# Les réglages du commerce vivent dans `jeu/data/commerce.toml` (niveau 2).
_CHEMIN_COMMERCE = Path(__file__).parents[1] / "data" / "commerce.toml"
_CLE_RESERVE_VILLE_AFFAMEE = "reserve_ville_affamee_jours"
_CLE_APPEL_VILLE_AFFAMEE = "appel_ville_affamee_part"
_CLE_RAYON_VILLE_AFFAMEE = "rayon_ville_affamee_jours"


def reserve_ville_affamee_jours(chemin=None) -> int:
    """
    Jours de ration qu'une cellule affamée garde avant d'exporter le reste.

    Relit `jeu/data/commerce.toml` à chaque appel, comme les autres lecteurs
    de `jeu/data/`. Refuse, en nommant la clé et le fichier, un fichier ou une
    clé absents, un booléen, un nombre non entier ou une valeur sous 1.
    """
    chemin = Path(chemin) if chemin is not None else _CHEMIN_COMMERCE
    ou = f"{_CLE_RESERVE_VILLE_AFFAMEE} ({chemin.name})"
    try:
        donnees = lire_toml(chemin)
    except FileNotFoundError as erreur:
        raise ValueError(f"{ou} : fichier {chemin} absent") from erreur
    if _CLE_RESERVE_VILLE_AFFAMEE not in donnees:
        raise ValueError(f"{ou} : clé absente de {chemin}")
    valeur = donnees[_CLE_RESERVE_VILLE_AFFAMEE]
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise ValueError(f"{ou} : un nombre entier attendu, pas {valeur!r}")
    if valeur < 1:
        raise ValueError(f"{ou} : au moins 1 jour attendu, pas {valeur}")
    return valeur


def _lire_cle_commerce(cle, chemin):
    """La valeur brute de `cle` dans `commerce.toml`, ou une `ValueError` qui nomme la clé et le fichier."""
    chemin = Path(chemin) if chemin is not None else _CHEMIN_COMMERCE
    ou = f"{cle} ({chemin.name})"
    try:
        donnees = lire_toml(chemin)
    except FileNotFoundError as erreur:
        raise ValueError(f"{ou} : fichier {chemin} absent") from erreur
    if cle not in donnees:
        raise ValueError(f"{ou} : clé absente de {chemin}")
    return donnees[cle], ou


def appel_ville_affamee_part(chemin=None):
    """
    Part de ce que ses champs ne nourrissent pas qu'une ville affamée appelle chaque jour.

    Relit `jeu/data/commerce.toml` à chaque appel. Refuse, en nommant la clé et
    le fichier, un fichier ou une clé absents, un booléen, une chaîne et un
    nombre hors de [0, 1]. 0 redonne le commerce d'avant, 1 appelle tout le manque.
    """
    valeur, ou = _lire_cle_commerce(_CLE_APPEL_VILLE_AFFAMEE, chemin)
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f"{ou} : un nombre attendu, pas {valeur!r}")
    if not 0 <= valeur <= 1:
        raise ValueError(f"{ou} : un nombre dans [0, 1] attendu, pas {valeur}")
    return valeur


def rayon_ville_affamee_jours(chemin=None) -> int:
    """
    Jours de charroi et de batellerie que portent les arêtes d'une ville affamée.

    Relit `jeu/data/commerce.toml` à chaque appel. Refuse, en nommant la clé et
    le fichier, un fichier ou une clé absents, un booléen, un nombre non entier
    ou une valeur sous 1. 1 redonne la capacité d'avant.
    """
    valeur, ou = _lire_cle_commerce(_CLE_RAYON_VILLE_AFFAMEE, chemin)
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise ValueError(f"{ou} : un nombre entier attendu, pas {valeur!r}")
    if valeur < 1:
        raise ValueError(f"{ou} : au moins 1 jour attendu, pas {valeur}")
    return valeur


def ticks_de_reserve_ville_affamee(jours: int) -> float:
    """Une réserve de `jours` jours, en ticks de ration ; relit TICK_DURATION_DAYS à chaque appel."""
    return jours / TICK_DURATION_DAYS


# --- Mortalité par famine ---

# Facteur de mortalité : fraction de la population mourant par tick
# par kg de déficit alimentaire cumulé par habitant.
# Mortalité = population × min(per_capita_deficit × HUNGER_DEATH_SCALE,
#                              MAX_DEATH_RATE_PER_TICK)
# Il se dit par ration : un jour de ration en dette par tête tue un pour cent des
# habitants par tick, quelle que soit la ration. Proxy paramétrique — voir MODELE.md.
MORTALITE_PAR_RATION_DE_DETTE = 0.01
HUNGER_DEATH_SCALE = MORTALITE_PAR_RATION_DE_DETTE / FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK

# Taux de mortalité maximal par tick (plafond) — empêche l'effondrement
# instantané même avec un déficit extrême.
MAX_DEATH_RATE_PER_TICK = 0.10

# --- Natalité et mort ordinaire (fidélité niveau 2) ---

# Les taux annuels de la natalité et de la mort ordinaire vivent dans
# `jeu/data/population.toml` ; les taux du tick s'en dérivent.
_CHEMIN_POPULATION = Path(__file__).parents[1] / "data" / "population.toml"
_CLE_NATALITE_ANNUELLE = "natalite_annuelle"
_CLE_MORT_ORDINAIRE_ANNUELLE = "mort_ordinaire_annuelle"

# Le contenu de `population.toml` lu dans `une_lecture_de_la_population`, ou None hors de ce contexte.
_population_de_l_appel = None


@contextmanager
def une_lecture_de_la_population():
    """Le temps du bloc (un tick), les lecteurs du fichier par défaut l'ouvrent et l'analysent une
    seule fois. Un chemin explicite relit toujours son fichier ; à la sortie, la lecture suivante
    rouvre le fichier."""
    global _population_de_l_appel
    _population_de_l_appel = {}
    try:
        yield
    finally:
        _population_de_l_appel = None


def _taux_de_population_par_tick(cle, chemin):
    """Le taux annuel de `cle` dans `population.toml`, dans [0, 1], ramené au tick.

    Dans `une_lecture_de_la_population`, il se calcule une fois : le tick le demande pour chaque cellule.
    """
    lecture = _population_de_l_appel if chemin is None else None
    if lecture is not None and cle in lecture:
        return lecture[cle]
    annuel = _part_du_fichier(cle, Path(chemin) if chemin is not None else _CHEMIN_POPULATION, lecture)
    taux = annuel / CALENDAR_DAYS_PER_YEAR * TICK_DURATION_DAYS
    if lecture is not None:
        lecture[cle] = taux
    return taux


def naissances_par_habitant_par_tick(chemin=None) -> float:
    """
    Naissances par habitant et par tick d'un lieu nourri sans dette : la natalité annuelle
    de `jeu/data/population.toml`, ramenée au tick.

    Relit le fichier à chaque appel, une seule fois dans `une_lecture_de_la_population`.
    Refuse, en nommant la clé et le fichier, un fichier ou une clé absents, un booléen,
    une chaîne et un nombre hors de [0, 1].
    """
    return _taux_de_population_par_tick(_CLE_NATALITE_ANNUELLE, chemin)


def morts_ordinaires_par_habitant_par_tick(chemin=None) -> float:
    """
    Morts ordinaires par habitant et par tick, faim ou non : la mort ordinaire annuelle de
    `jeu/data/population.toml`, ramenée au tick. Mêmes lectures et mêmes refus que
    `naissances_par_habitant_par_tick` ; 0 coupe la mort ordinaire.
    """
    return _taux_de_population_par_tick(_CLE_MORT_ORDINAIRE_ANNUELLE, chemin)

# --- Amorçage initial ---

# Part du plafond physique de survie que le monde amorce.
#
# La population initiale d'une cellule n'est plus une densité plate : elle est
# DÉRIVÉE de ce que cette cellule produit, par la même formule que le tick
# emploie (`sim.engine.population_soutenable_de`). Cette constante dit
# seulement quelle part de ce plafond le monde porte au tick zéro.
#
# Pourquoi strictement moins de 1 : le rendement d'un tick est tiré autour de
# sa moyenne. Un monde amorcé EXACTEMENT à son plafond n'a aucune marge, et
# tout tick sous la moyenne creuse une dette que le suivant ne rembourse
# qu'en partie. La marge est ce qui laisse le monde respirer — et croître,
# puisque la natalité ne joue que sur les ticks sans dette.
#
# Ce que cette valeur a remplacé : INITIAL_POPULATION_PER_KM2 = 10.0 hab/km²,
# appliquée à toute cellule sans regarder ce qu'elle produit. Mesuré avant
# retrait : plafond dérivé 0,691 — le monde amorçait 1,45 bouche pour chaque
# bouche que sa terre nourrit, et perdait 86 % de ses habitants la première
# année simulée. Ce n'était pas une famine émergente, c'était l'amorçage.
PART_SOUTENABLE_AMORCEE = 0.8

# La clé de la part cultivée dans l'enregistrement d'une cellule de la carte en mémoire :
# `World.charger` la dérive de `data/population-1400.json`, comme la pluie et la crue,
# et ni `/carte` ni la sauvegarde ne la servent.
CLE_PART_CULTIVEE = "part_cultivee"

# Variation aléatoire autour de la densité nominale lors de l'amorçage.
SEED_POPULATION_VARIATION_LOW = 0.9
SEED_POPULATION_VARIATION_HIGH = 1.1

# --- La soudure : ce qui reste de la récolte de 1399 au 1er janvier 1400 ---

# Rang, dans l'année calendaire, du jour où la moisson est rentrée : le
# 1er août (rang 212), celle du blé en Europe du Nord et du Centre. Niveau 2,
# plausible, jamais sourcé : la Méditerranée moissonne en juin et l'Égypte en
# avril, une limite déclarée dans MODELE.md (« Stock alimentaire initial »).
# Au 1er janvier, les greniers des foyers portent de quoi manger jusque-là :
# 212 jours de ration, 58 % de ce que l'Europe mange en un an, soit l'ordre de
# grandeur (niveau 1) des sept douzièmes d'une récolte rentrée en août.
# Une réserve de cinq ticks, plus un mois du manque des villes, tombait en
# février : Paris était vide avant avril 1400.
JOUR_DE_LA_MOISSON = 212


def jours_de_soudure(jour: int) -> int:
    """
    Jours de vivres que portent les greniers des foyers au rang `jour` de
    l'année : ceux qui restent jusqu'à la moisson.

    Relit JOUR_DE_LA_MOISSON et CALENDAR_DAYS_PER_YEAR à chaque appel.
    """
    return (JOUR_DE_LA_MOISSON - jour) % CALENDAR_DAYS_PER_YEAR

# --- Récupération physique du déficit alimentaire ---

# Kilogrammes de dette alimentaire remboursés par kilogramme de surplus
# RÉELLEMENT consommé au-delà du besoin d'entretien. Ratio 1:1 : les kg
# remboursés quittent le stock. Une dette ne peut donc pas s'effacer sans
# contrepartie physique — l'économie est physique, rien ne se téléporte.
DEFICIT_RECOVERY_RATE_PER_SURPLUS_KG = 1.0

# --- Rendement moyen (seule grandeur dérivée que le moteur consulte) ---

# Le corps d'une fonction de sim/ ne peut pas contenir de littéral numérique
# autre que 0, 1 et -1 (sim/tests/test_no_hardcoded.py) : le diviseur d'une
# moyenne de deux bornes se nomme.
FACTEUR_DEUX = 2.0


def rendement_moyen_courant() -> float:
    """
    Rendement moyen du tirage uniforme de rendement agricole.

    Relit les globales du module à chaque appel : remplacer une borne de
    rendement en mémoire doit changer la moyenne, comme cela change le moteur.
    """
    return (RNG_YIELD_LOW + RNG_YIELD_HIGH) / FACTEUR_DEUX


# --- Ce qui a été retiré ici, et pourquoi ---
#
# Un modèle analytique de survie occupait 262 des 358 lignes de ce fichier :
# capacité de charge, densité stationnaire d'un oscillateur déficit/population,
# espérance du manque de production, probabilité de tick déficitaire, fraction
# de survie prédite, trois tolérances dérivées et un horizon de 1 000 ticks.
# Il prédisait la valeur ABSOLUE de la fraction de survivants, et deux tests
# comparaient la mesure à cette prédiction.
#
# Il est remplacé par trois propriétés mesurées sur le moteur lui-même
# (`sim/tests/test_survie.py`) : le monde ne meurt pas et ne nourrit pas plus
# de monde qu'il ne produit ; la survie répond aux constantes de mortalité ;
# la survie répond à la nourriture.
#
# La raison n'est pas le poids, c'est que la dérivation suppose UNE capacité
# de charge globale, `cap = F x rendement_moyen / C`. Dès que la production
# varie d'une cellule à l'autre — ce que fait le prochain pas du modèle, le
# relief — cette grandeur n'existe plus. Mesuré : avec le relief qui joue, la
# survie tombe à 0.447 contre une prédiction de 0.797 +/- 0.101, soit 3,5 fois
# la tolérance. Le test devient rouge sans qu'aucun défaut n'existe, et la
# seule issue commode est d'élargir la tolérance après avoir vu la mesure —
# exactement la calibration après mesure que ce fichier interdisait.
#
# La garde payée par un vrai défaut est conservée : le critère de survie ne
# doit pas être aveugle aux constantes qui gouvernent la mort. Elle est tenue
# par la DIRECTION de la réponse, mesurée sur le moteur, qui survit à tout
# changement du modèle de production.

# --- Borne de ticks pour qu'une fraction de mort devienne une mort entière ---
# N_BOUND_MORT = ceil(1 / MAX_DEATH_RATE_PER_TICK) : au plafond de mortalité,
# une cellule accumule au moins MAX_DEATH_RATE_PER_TICK mort par habitant et
# par tick ; le report de la fraction (mortality_remainder) garantit qu'une
# mort entière est appliquée en au plus ce nombre de ticks.
N_BOUND_MORT = math.ceil(1.0 / MAX_DEATH_RATE_PER_TICK)

# --- Migration de famine ---

# Part de la population d'une cellule affamée qui émigre en un tick.
# Niveau 2 : ordre de grandeur plausible, jamais sourcé (voir MODELE.md).
FRACTION_MIGRANTE_PAR_TICK = 0.01

# --- Départs vers un lieu mieux nourri ---
# Niveau 2 : écart strict de réserve et tranche du taux, en jours.
ECART_DE_DEPART_JOURS = 30

# Les taux annuels du mieux-vivre et sa réserve d'abondance vivent dans `jeu/data/departs.toml` (niveau 2).
_CHEMIN_DEPARTS = Path(__file__).parents[1] / "data" / "departs.toml"
_CLE_TAUX_ANNUEL_DE_DEPART = "taux_annuel_par_tranche"
_CLE_PLAFOND_ANNUEL_DE_DEPART = "plafond_annuel"
_CLE_ACCUEIL_ANNUEL_DE_DEPART = "accueil_annuel"
_CLE_ABONDANCE_JOURS = "abondance_jours"


# Le contenu de `departs.toml` lu dans `une_lecture_des_departs`, ou None hors de ce contexte.
_departs_de_l_appel = None


@contextmanager
def une_lecture_des_departs():
    """Le temps du bloc, les lecteurs du fichier par défaut l'ouvrent et l'analysent une seule fois.

    Un chemin explicite relit toujours son fichier ; à la sortie, la lecture suivante rouvre le fichier.
    """
    global _departs_de_l_appel
    _departs_de_l_appel = {}
    try:
        yield
    finally:
        _departs_de_l_appel = None


def _lire_cle_du_fichier(cle, chemin, lecture):
    """La valeur brute de `cle` dans le fichier TOML `chemin`, ou une `ValueError` qui nomme la
    clé et le fichier. `lecture` (un dictionnaire, ou None) garde le fichier déjà analysé."""
    ou = f"{cle} ({chemin.name})"
    if lecture:
        donnees = lecture["donnees"]
    else:
        try:
            with open(chemin, "rb") as fichier:
                donnees = tomllib.load(fichier)
        except FileNotFoundError as erreur:
            raise ValueError(f"{ou} : fichier {chemin} absent") from erreur
        if lecture is not None:
            lecture["donnees"] = donnees
    if cle not in donnees:
        raise ValueError(f"{ou} : clé absente de {chemin}")
    return donnees[cle], ou


def _part_du_fichier(cle, chemin, lecture):
    """La part de `cle` dans le fichier ; refuse un booléen, une chaîne et un nombre hors de [0, 1]."""
    valeur, ou = _lire_cle_du_fichier(cle, chemin, lecture)
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f"{ou} : un nombre attendu, pas {valeur!r}")
    if not 0 <= valeur <= 1:
        raise ValueError(f"{ou} : un nombre dans [0, 1] attendu, pas {valeur}")
    return valeur


def _part_de_departs(cle, chemin):
    """La part de `cle` dans `departs.toml`, lu une fois dans `une_lecture_des_departs`."""
    lecture = _departs_de_l_appel if chemin is None else None
    chemin = Path(chemin) if chemin is not None else _CHEMIN_DEPARTS
    return _part_du_fichier(cle, chemin, lecture)


def taux_annuel_de_depart(chemin=None):
    """
    Part des habitants d'un lieu qui part en un an, par tranche entière d'écart de réserve.

    Relit `jeu/data/departs.toml` à chaque appel, une seule fois dans
    `une_lecture_des_departs`. Refuse, en nommant la clé et
    le fichier, un fichier ou une clé absents, un booléen, une chaîne et un
    nombre hors de [0, 1]. 0 coupe le mieux-vivre.
    """
    return _part_de_departs(_CLE_TAUX_ANNUEL_DE_DEPART, chemin)


def plafond_annuel_de_depart(chemin=None):
    """
    Part maximale des habitants d'un lieu qui peut partir en un an, quel que soit l'écart.

    Relit `jeu/data/departs.toml` à chaque appel, une seule fois dans
    `une_lecture_des_departs`. Refuse, en nommant la clé et
    le fichier, un fichier ou une clé absents, un booléen, une chaîne et un
    nombre hors de [0, 1].
    """
    return _part_de_departs(_CLE_PLAFOND_ANNUEL_DE_DEPART, chemin)


def accueil_annuel_de_depart(chemin=None):
    """
    Part de ses habitants qu'un lieu peut accueillir en un an, de tous les lieux qui viennent à lui.

    Relit `jeu/data/departs.toml` à chaque appel, une seule fois dans
    `une_lecture_des_departs`. Refuse, en nommant la clé et
    le fichier, un fichier ou une clé absents, un booléen, une chaîne et un
    nombre hors de [0, 1]. 0 ferme tout accueil.
    """
    return _part_de_departs(_CLE_ACCUEIL_ANNUEL_DE_DEPART, chemin)


def abondance_jours(chemin=None):
    """
    La réserve, en jours, au-delà de laquelle plus de grain n'attire ni ne retient plus personne.

    Relit `jeu/data/departs.toml` à chaque appel, une seule fois dans
    `une_lecture_des_departs`. Refuse, en nommant la clé et
    le fichier, un fichier ou une clé absents, un booléen, une chaîne et un
    nombre qui n'est pas strictement positif.
    """
    lecture = _departs_de_l_appel if chemin is None else None
    chemin = Path(chemin) if chemin is not None else _CHEMIN_DEPARTS
    valeur, ou = _lire_cle_du_fichier(_CLE_ABONDANCE_JOURS, chemin, lecture)
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f"{ou} : un nombre attendu, pas {valeur!r}")
    if not valeur > 0:
        raise ValueError(f"{ou} : un nombre strictement positif attendu, pas {valeur}")
    return valeur

# --- Entrée en ligne de commande (python -m sim) ---
# Un an calendaire de ticks (CALENDAR_DAYS_PER_YEAR, défini avec la base de temps) :
# jamais un second littéral de durée. TICK_DURATION_DAYS vaut 1 aujourd'hui.

# Année de départ du calendrier simplifié (niveau 2) ; cadre produit 1400-1900.
ANNEE_INITIALE = 1400


def date_de_tick(ticks_ecoules: int) -> dict[str, int]:
    """
    Date calendaire dérivée du nombre de ticks terminés depuis l'amorçage.

    Relit TICK_DURATION_DAYS, CALENDAR_DAYS_PER_YEAR et ANNEE_INITIALE à chaque appel.
    """
    if isinstance(ticks_ecoules, bool) or not isinstance(ticks_ecoules, int):
        raise ValueError(
            f"ticks_ecoules invalide : reçu {ticks_ecoules!r}, attendu un entier non négatif"
        )
    if ticks_ecoules < 0:
        raise ValueError(
            f"ticks_ecoules invalide : reçu {ticks_ecoules}, attendu un entier non négatif"
        )
    jours_ecoules = ticks_ecoules * TICK_DURATION_DAYS
    annees_ecoulees, rang_jour = divmod(jours_ecoules, CALENDAR_DAYS_PER_YEAR)
    return {
        "annee": ANNEE_INITIALE + annees_ecoulees,
        "jour_de_l_annee": rang_jour + 1,
    }


_MOIS = (("janvier", 31), ("février", 28), ("mars", 31), ("avril", 30), ("mai", 31), ("juin", 30), ("juillet", 31),
         ("août", 31), ("septembre", 30), ("octobre", 31), ("novembre", 30), ("décembre", 31))


def dire_date(quand) -> str:
    """« 12 mars 1401 », d'un tick ou d'une date servie : le calendrier du monde n'a pas d'année bissextile."""
    date = quand if isinstance(quand, dict) else date_de_tick(quand)
    jour = date["jour_de_l_annee"]
    for mois, jours in _MOIS:
        if jour <= jours:
            return f"{jour}{'er' if jour == 1 else ''} {mois} {date['annee']}"
        jour -= jours
    raise ValueError(f"jour hors de l'année : {date}")


DEFAULT_CLI_TICKS = CALENDAR_DAYS_PER_YEAR * TICK_DURATION_DAYS
DEFAULT_CLI_SEED = 0

# Part du seigneur : niveau 2 ; après une année du monde livré, graine 0, elle laisse aux lieux au moins autant de
# jours de réserve qu'au départ, ce que le double ne fait pas (MODELE.md, « La part coutumière »).
PART_COUTUMIERE = 0.05
# Niveau 2, plausible : cette part de chaque arrivage repart au suzerain.
PART_DUE_AU_SUZERAIN = 0.10
# Niveau 2, plausible : charretiers et bêtes mangent cette part de la charge par jour.
PERTE_CONVOI_PAR_JOUR = 0.01
PART_MAXIMALE = 0.6

# Vitesse d'un char à bœufs chargé, sur chemin de terre.
# Niveau 2 : plausible, jamais sourcé.
VITESSE_CONVOI_KM_PAR_JOUR = 25.0

# Une traversée, chargement et attente du vent compris.
# Niveau 2 : plausible, jamais sourcé.
JOURS_DE_MER = 10

# IA : premier tracé local et fenêtre de mesure, plausibles de niveau 2.
IA_LONGUEUR_ROUTE_M = 40
IA_LARGEUR_ROUTE_M = 4
IA_FOYERS_ROUTE = 1
IA_DUREE_MESURE_JOURS = 30
# Niveau 2 : pas des écarts essayés autour de la direction du champ, sous ANGLE_ROUTE_INTERIEURE_DEGRES.
IA_PAS_ECART_ROUTE_DEGRES = 5
# Niveau 2 : pas dont une maison de l'IA rapproche ou éloigne sa part, une fois par mois.
IA_PAS_DE_PART = 0.05
# Niveau 2 : jours de nourriture visés au grenier, pour une part des habitants.
RESERVE_VOULUE_JOURS = 30
# Niveau 2 : part des habitants que cette réserve est censée couvrir.
RESERVE_VOULUE_PART_DES_HABITANTS = 0.1
# Niveau 2 : le secours quotidien s'arrête à cette part de la réserve voulue.
PLANCHER_PART_DE_LA_RESERVE = 0.5
# Niveau 2 : jours de faim strictement dépassés avant qu'une maison ouvre son grenier.
FAIM_AVANT_SECOURS_JOURS = 7
# Niveau 2 : neuvièmes, pour que l'addition binaire du pas reste la fraction dite.
DECIMALES_PART = 9

# --- Snapshot cellulaire ---
# Photographie cellulaire déterministe ; le suffixe numéroté permet une
# révision du contrat sans réutiliser le même nom.
# Le contrat existant de la sonde pluie exige cette version ; les champs
# de 1400 s'y ajoutent sans modifier ce test.
SNAPSHOT_SCHEMA_VERSION = "v0a-5"
# Plus fin serait du bruit, plus gros écraserait des centroïdes voisins.
SNAPSHOT_FLOAT_DECIMALS = 6

# --- Plan du bourg (mètres locaux, fidélité niveau 2) ---
POINTS_MIN_RUE = 2
POINTS_MIN_CONTOUR = 3
COORDONNEES_PAR_POINT = 2

# Distance de l’axe au bord de la chaussée : moitié géométrique de sa largeur.
DEMI_LARGEUR_PAR_LARGEUR = 0.5

# Géométrie : moitié de la somme des produits croisés dans la formule du lacet.
AIRE_PAR_PRODUIT_CROISE = 0.5

# Demi-côté de la place de 1400, niveau 2 : elle contient les gestes déjà
# éprouvés au centre du bourg, et aucune maison n'y entre.
DEMI_COTE_PLACE_1400_M = 50

# Chaussée d'une rue principale vers une voisine, niveau 2.
LARGEUR_RUE_1400_M = 6

# Écart des ruelles le long d'une rue principale, à partir du bord de la place, niveau 2.
ESPACEMENT_RUELLES_1400_M = 40

# Longueur d'une ruelle, de part et d'autre de la rue principale, niveau 2.
LONGUEUR_RUELLE_1400_M = 60

# Chaussée d'une ruelle, niveau 2.
LARGEUR_RUELLE_1400_M = 3

# Façade d'une maison de foyer le long de la voie, niveau 2.
FACADE_MAISON_1400_M = 5

# Jusqu'à ce nombre de foyers, les maisons restent individuelles, niveau 2.
FOYERS_SANS_ILOTS = 500

# Nombre maximal de foyers groupés dans un îlot de 1400, niveau 2.
MAISONS_PAR_ILOT_MAX = 20

# Façade limitée pour tenir entre deux ruelles sans allongement infini, niveau 2.
MAISONS_EN_FACADE_ILOT = 5

# Bourg de la ville d'épreuve, niveau 2 : épreuve de mesure ; jamais lue par le monde.
HABITANTS_BOURG_VILLE_DENSE = 800

# Maisons d'un foyer de la ville d'épreuve, niveau 2 : épreuve de mesure ;
# jamais lue par le monde.
MAISONS_VILLE_DENSE = 600

# Retrait du mur par rapport au bord de la chaussée, niveau 2.
RECUL_MAISON_1400_M = 1

# Recouvrement d'intérieurs encore tenu pour un simple contact, en mètres, niveau 2.
TOLERANCE_CHEVAUCHEMENT_M = 0.01

# Côté des cases qui cherchent les emprises voisines, niveau 2.
# Évite d'éprouver toutes les paires.
PAS_GRILLE_VILLE_1400_M = 40

# Rue sans foyer : elle quitte tout de même la place, pour garder un segment, niveau 2.
LONGUEUR_MIN_RUE_1400_M = 1

def budget_artisanal_kg(artisans):
    """Budget commun de matière consommable, relu à chaque appel."""
    return artisans * FABRICATION_KG_PAR_ARTISAN_PAR_TICK

def faconnage_artisanal_kg(stock, budget):
    """Consommation bornée et objet produit avec le rendement courant."""
    consomme = min(stock, budget)
    return consomme, consomme * RENDEMENT_FABRICATION
