"""Le plan compte : ce que la place de chaque maison fait à ceux qui y vivent.

Chaque maison d'une ville dessinée boit au point d'eau le plus proche et jette autour d'elle ; elle loge ses gens plus ou
moins au large ; son toit prend feu plus ou moins vite, et ceux de ses voisins avec ; ses gens marchent jusqu'à la porte
et portent leur eau. Rien de cela ne se garde : `relever` le relit sur le site (`sim.site1400`) et sur la cité
(`sim.cite`), telle qu'elle est ou telle qu'un chantier la ferait.

De ce relevé sortent deux faits du monde, l'incendie et la fièvre. Leur chance d'un jour est celle que le plan donne, et
le même tirage sert tous les plans : le jour où une ville bien tracée brûle, la même mal tracée aurait brûlé aussi. Une
maison brûlée quitte la cité avec ses biens et son grain, et ses gens se serrent ailleurs ; une fièvre couche une part de
ceux qui boivent au même point d'eau. Leurs morts et leurs bras perdus passent par des modificateurs qui nomment le
lieu. `World.quartiers` ne garde que ces faits.
"""
from dataclasses import dataclass, replace
import functools
import math
from pathlib import Path
import random
import tomllib
from types import MappingProxyType, SimpleNamespace

import sim.constants as _constantes
from sim import cite as _cite
from sim import metiers as _metiers
from sim import modificateurs as _modificateurs
from sim.foyers import ranger_en_foyers
from sim.model import _NoBadSpatialField
from sim.plan import aire_du_contour
from sim.site1400 import site_de, villes_dessinees

_CHEMIN = Path(__file__).parents[1] / "data" / "quartiers.toml"
EAU, FOULE, FIEVRE, FEU, CHEMINS = VUES = ("eau", "foule", "fievre", "feu", "chemins")
PUITS, FONTAINE, RIVIERE = SORTES = ("puits", "fontaine", "riviere")
# La sorte de source de chaque modificateur que ce module pose.
SOURCE_DU_FEU, SOURCE_DE_LA_FIEVRE, SOURCE_DU_PLAN = "incendie", "maladie", "plan"
MORT, RECOLTE = "mort_ordinaire", "recolte"
# La trigonométrie d'une distance ne rend pas le même dernier bit partout ; une chance d'un jour est bien plus petite.
_DECIMALES, _DECIMALES_D_UNE_CHANCE = 6, 12
_DECIMALES_D_UN_EFFET, _DECIMALES_D_UN_CHEMIN = 4, 3
# Le plus petit écart de souillure que le joueur lise : elle se dit en centièmes.
_UN_CENTIEME = 0.01
_CENT_M2 = 100
# Combien de plans on garde en mémoire : celui du jour, et ceux qu'un devis ou l'IA essaient.
_PLANS_GARDES = 1 << 6


class QuartiersInvalides(ValueError):
    """Une donnée des quartiers que le monde refuse, avec sa raison."""


# ---------- Les données ----------

def _nombre(table, cle, ou, au_plus=math.inf):
    valeur = table.get(cle)
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur) or not 0 < valeur <= au_plus:
        borne = "" if au_plus == math.inf else f", au plus {au_plus}"
        raise QuartiersInvalides(f"{ou}.{cle} : un nombre au-dessus de 0{borne}, attendu ; reçu {valeur!r}")
    return valeur


def lire_regles(document):
    """Valide un document déjà lu : des chiffres positifs, des parts entre 0 et 1, des usages que la cité connaît."""
    for cle in ("eau", "fievre", "feu", "chemins", "avis", "ia", "vues"):
        if not isinstance(document.get(cle), dict):
            raise QuartiersInvalides(f"quartiers.toml : table {cle} absente")
    eau, fievre, feu = document["eau"], document["fievre"], document["feu"]
    for table, ou, mesures, parts in (
            (eau, "eau", ("portee_m", "berge_m", "demi", "kg_par_habitant"), ()),
            (fievre, "fievre", ("par_an", "aise_m2", "jours", "repit_jours"), ("prend", "prend_par_souillure", "prend_au_plus", "tue")),
            (feu, "feu", ("depart_par_an", "portee_m", "eau_m"), ("arrete_sous", "eau_arrete", "tue")),
            (document["avis"], "avis", ("jours",), ()),
            (document["ia"], "ia", ("loin_m", "puits_pour_foyers", "jette_a_l_ecart", "brule_a_l_ecart", "toits_autour"), ()),
            (document["vues"], "vues", ("ans",), ())):
        for cle in mesures:
            _nombre(table, cle, ou)
        for cle in parts:
            _nombre(table, cle, ou, au_plus=1)
    if set(eau.get("recoit", ())) != set(SORTES):
        raise QuartiersInvalides(f"eau.recoit : {', '.join(SORTES)} attendus")
    for sorte in SORTES:
        _nombre(eau["recoit"], sorte, "eau.recoit", au_plus=1)
    for table, ou in ((eau.get("jette_de_plus", {}), "eau.jette_de_plus"), (feu.get("etincelles", {}), "feu.etincelles")):
        for usage in table:
            if usage not in _cite.usages() or usage == _cite.PUITS:
                raise QuartiersInvalides(f"{ou} : usage inconnu, {usage!r}")
            _nombre(table, usage, ou)
    prises = feu.get("prise")
    if not isinstance(prises, list) or len(prises) != len(_cite.charger_regles().niveaux):
        raise QuartiersInvalides(f"feu.prise : une part par niveau de maison attendue ; reçu {prises!r}")
    for rang in range(len(prises)):
        _nombre(dict(enumerate(prises)), rang, "feu.prise", au_plus=1)
    if prises != sorted(set(prises), reverse=True):
        raise QuartiersInvalides(f"feu.prise : un toit plus riche prend moins, attendu ; reçu {prises!r}")
    for table, ou in ((fievre, "fievre"), (feu, "feu"), (document["chemins"], "chemins"), *((document["vues"].get(vue), f"vues.{vue}") for vue in VUES)):
        if not isinstance(table, dict) or not isinstance(table.get("nom"), str) or not table["nom"]:
            raise QuartiersInvalides(f"{ou}.nom : un nom attendu")
    for vue in VUES:
        table = document["vues"][vue]
        seuils, mots = table.get("seuils"), table.get("mots")
        if not isinstance(table.get("dit"), str) or not isinstance(seuils, list) or not seuils or seuils != sorted(set(seuils)):
            raise QuartiersInvalides(f"vues.{vue} : ce qu'elle mesure, et des seuils croissants, attendus")
        if not isinstance(mots, list) or len(mots) != len(seuils) + 1:
            raise QuartiersInvalides(f"vues.{vue}.mots : un de plus que les seuils, attendus")
    return SimpleNamespace(**document)


@functools.lru_cache(maxsize=None)
def charger_regles():
    """Les chiffres du plan, lus et vérifiés une fois : le tick, les devis et l'IA partagent les mêmes."""
    with open(_CHEMIN, "rb") as fichier:
        return lire_regles(tomllib.load(fichier))


# ---------- L'état ----------

@dataclass(frozen=True)
class Incendie(_NoBadSpatialField):
    """Un feu passé : le jour, le lot d'où il est parti, tous ceux qu'il a pris, ceux qui y sont restés, et le grain perdu."""

    tick: int
    lot: int
    lots: tuple
    morts: int
    grain_kg: float

    def en_document(self) -> dict:
        return {"tick": self.tick, "lot": self.lot, "lots": list(self.lots), "morts": self.morts, "grain_kg": self.grain_kg}


@dataclass(frozen=True)
class Fievre(_NoBadSpatialField):
    """Une fièvre et le point d'eau d'où elle est partie. `place` : le nom du commun, le lot du puits bâti ou la rivière.

    `couches` : `(lot, personnes)` tant qu'elle dure, vide ensuite. `malades` et `morts` : son compte entier. `fin` : le
    premier tick sans elle.
    """

    tick: int
    fin: int
    place: object
    couches: tuple
    malades: int
    morts: int

    def en_document(self) -> dict:
        return {"tick": self.tick, "fin": self.fin, "place": self.place, "couches": [list(c) for c in self.couches],
                "malades": self.malades, "morts": self.morts}


@dataclass(frozen=True)
class Quartiers(_NoBadSpatialField):
    """Les incendies et les fièvres qu'une ville dessinée a connus, dans l'ordre des jours."""

    incendies: tuple = ()
    fievres: tuple = ()

    def en_document(self) -> dict:
        return {"incendies": [i.en_document() for i in self.incendies], "fievres": [f.en_document() for f in self.fievres]}


# ---------- Le terrain ----------

def _ecart(a, b):
    """Les mètres entre deux contours qui ne se croisent pas : d'un coin de l'un à un côté de l'autre."""
    return min(_metiers._au_segment(p, q, r) for un, autre in ((a, b), (b, a)) for p in un for q, r in zip(autre, (*autre[1:], autre[0])))


def _au_fil_de_l_eau(p, axe):
    """À combien de mètres passe la rivière, et à combien de mètres de sa source elle passe là. L'axe se lit d'amont en aval."""
    parcouru, passages = 0.0, []
    for a, b in zip(axe, axe[1:]):
        longueur, metres, depuis = math.dist(a, b), _metiers._au_segment(p, a, b), math.dist(p, a)
        passages.append((metres, parcouru + min(longueur, math.sqrt(max(0.0, depuis * depuis - metres * metres)))))
        parcouru += longueur
    metres, aval = min(passages)
    return round(metres, _DECIMALES), round(aval, _DECIMALES)


@functools.lru_cache(maxsize=None)
def _terrain(cell_id):
    """Ce que le site fixe pour chaque lot, bâti ou non.

    `voisins` : lot → les lots à portée de feu, de 0 au bord de la portée à 1 quand ils se touchent. `sols` : le sol que
    prend sa maison. `points` : les puits et les fontaines du site. `metres` : lot → ses mètres à chacun. `riviere` : lot →
    ses mètres à la rivière, et où elle passe là.
    """
    site, portee = site_de(cell_id), charger_regles().feu["portee_m"]
    emprises = {lot.rang: site.emprise(lot) for lot in site.lots}
    milieux = {rang: tuple(math.fsum(p[k] for p in coins) / len(coins) for k in (0, 1)) for rang, coins in emprises.items()}
    rayons = {rang: max(math.dist(milieux[rang], p) for p in coins) for rang, coins in emprises.items()}
    voisins, rangs, au_loin = {rang: {} for rang in emprises}, sorted(emprises, key=milieux.__getitem__), max(rayons.values()) + portee
    for i, a in enumerate(rangs):
        for b in rangs[i + 1:]:
            if milieux[b][0] - milieux[a][0] > au_loin + rayons[a]:
                break
            if math.dist(milieux[a], milieux[b]) < rayons[a] + rayons[b] + portee:
                metres = _ecart(emprises[a], emprises[b])
                if metres < portee:
                    voisins[a][b] = voisins[b][a] = round(1 - metres / portee, _DECIMALES)
    points = tuple(SimpleNamespace(place=c["nom"], nom=c["nom"], sorte=c["sorte"], ou=(c["x"], c["y"]))
                   for c in site.document["communs"] if c["sorte"] in (PUITS, FONTAINE))
    axe, facades = [tuple(p[:-1]) for p in site.document["eau"]["axe"]], {lot.rang: _metiers.facade(lot) for lot in site.lots}
    return SimpleNamespace(
        voisins={rang: dict(sorted(pres.items())) for rang, pres in voisins.items()},
        sols={rang: aire_du_contour(coins) for rang, coins in emprises.items()}, facades=facades, points=points,
        metres={rang: tuple(round(math.dist(ou, p.ou), _DECIMALES) for p in points) for rang, ou in facades.items()},
        riviere={rang: _au_fil_de_l_eau(ou, axe) for rang, ou in facades.items()})


def rue_de(site, lot):
    """Le nom de la rue où donne ce lot : la plus proche de sa façade."""
    ou = _metiers.facade(site.lots[lot])
    return min(site.document["rues"], key=lambda rue: _metiers._a_la_ligne(ou, [p[:-1] for p in rue["axe"]]))["nom"]


def _puits_bati(site, lot):
    return SimpleNamespace(place=lot, nom=f"{_cite.charger_regles().puits['nom']} neuf, {rue_de(site, lot)}", sorte=PUITS, ou=_metiers.facade(site.lots[lot]))


def _nom_du_point(site, place):
    """Le nom d'un point d'eau d'après ce que garde une fièvre : le nom d'un commun, le lot d'un puits bâti ou la rivière."""
    return _puits_bati(site, place).nom if isinstance(place, int) else site.document["eau"]["nom"] if place == RIVIERE else place


# ---------- Le relevé ----------

@functools.lru_cache(maxsize=_PLANS_GARDES)
def _bati(cell_id, premiers, neuves, ruines, enceinte):
    """Ce que les maisons debout se font l'une à l'autre, combien qu'on y vive : l'eau la plus proche, le feu, les chemins.

    `points` : les points d'eau de la ville, la rivière en dernier. `boit` : lot → le rang de son point d'eau et ses mètres.
    `autour` : par point d'eau, les maisons qui jettent dedans et la part qui y va. `vers_l_aval` : les lots, dans l'ordre
    où la rivière les passe. `departs` : la chance par an que le feu parte d'une maison. `passe` : lot → voisin → la chance
    qu'un feu aille de l'un à l'autre, si elle n'est pas nulle. `brule` : la chance par an qu'une maison brûle, d'où que le
    feu vienne. `chemins` : la part de la journée que ses gens passent à aller aux champs, à en revenir et à porter leur eau.
    """
    regles, site, terrain, lots = charger_regles(), site_de(cell_id), _terrain(cell_id), _cite.sur_les_lots(cell_id, premiers, neuves, ruines)
    maisons, neufs = lots.maisons, [_puits_bati(site, lot) for lot in lots.puits]
    riviere = SimpleNamespace(place=RIVIERE, nom=site.document["eau"]["nom"], sorte=RIVIERE, ou=None)
    points, boit, autour = (*terrain.points, *neufs, riviere), {}, [[] for _ in (*terrain.points, *neufs, riviere)]
    vers_l_aval = sorted(maisons, key=lambda lot: (terrain.riviere[lot][1], lot))
    for lot in vers_l_aval:
        metres = (*terrain.metres[lot], *(round(math.dist(terrain.facades[lot], p.ou), _DECIMALES) for p in neufs), terrain.riviere[lot][0])
        for rang, m in enumerate(metres):
            portee = regles.eau["portee_m" if rang + 1 < len(points) else "berge_m"]
            if m < portee:
                autour[rang].append((lot, 1 - m / portee))
        rang = min(range(len(metres)), key=metres.__getitem__)
        boit[lot] = (rang, metres[rang])

    feu = regles.feu
    prises = {lot: feu["prise"][m.niveau - 1] for lot, m in maisons.items()}
    voisins = {lot: {b: pres for b, pres in terrain.voisins[lot].items() if b in maisons} for lot in maisons}
    # Le feu quitte un toit et prend à l'autre : il faut que les deux soient prompts, proches, et loin de l'eau.
    prompt, seuil = {lot: prises[lot] * (1 - feu["eau_arrete"] * max(0.0, 1 - boit[lot][1] / feu["eau_m"])) for lot in maisons}, feu["arrete_sous"]
    passe = {lot: {b: round((pres * prompt[lot] * prompt[b] - seuil) / (1 - seuil), _DECIMALES_D_UNE_CHANCE) for b, pres in pres_de.items()
                   if pres * prompt[lot] * prompt[b] > seuil} for lot, pres_de in voisins.items()}
    departs = {lot: round(feu["depart_par_an"] * feu["etincelles"].get(maisons[lot].usage, 1)
                          * (prises[lot] + math.fsum(prises[b] * pres for b, pres in pres_de.items())), _DECIMALES_D_UNE_CHANCE)
               for lot, pres_de in voisins.items()}

    journee, detour = _metiers.charger_regles().journee, _cite.charger_regles().charroi["detour"] / _constantes.METRES_PAR_KM
    eau_kg, chemins = regles.eau["kg_par_habitant"] * _constantes.TAILLE_FOYER, {}
    for lot in maisons:
        porte = _metiers._metres(cell_id, enceinte, terrain.facades[lot]).porte * detour
        chemins[lot] = round((porte + porte) / journee["km_a_pied_par_jour"]
                             + eau_kg * boit[lot][1] * detour / journee["portage_kg_km"] / journee["bras_par_foyer"], _DECIMALES)
    return SimpleNamespace(maisons=maisons, points=points, boit=boit, autour=autour, vers_l_aval=vers_l_aval, departs=departs, passe=passe,
                           brule=_chances_de_bruler(departs, passe), chemins=chemins, feux_par_an=math.fsum(departs[lot] for lot in sorted(departs)))


def _chances_de_bruler(departs, passe) -> dict:
    """lot → la chance par an qu'il brûle, d'où que le feu parte.

    Un feu n'a qu'un vent, le même pour tous ses passages (`_courir`) : il va de `a` à `b` aussi souvent qu'il franchit le
    plus dur du meilleur chemin. Les maisons se rejoignent donc en groupes, du passage le plus facile au plus dur ; quand
    deux groupes se rejoignent, chacun reçoit les feux de l'autre, à la mesure de ce passage.
    """
    chance, au_dessus, recu, unions = dict(departs), {}, {}, []

    def sommet(quoi):
        while quoi in au_dessus:
            plus_haut = au_dessus[quoi]
            au_dessus[quoi] = au_dessus.get(plus_haut, plus_haut)  # le chemin se raccourcit à mesure qu'on le suit
            quoi = plus_haut
        return quoi

    for dur, a, b in sorted((-passage, a, b) for a, vers in passe.items() for b, passage in vers.items() if a < b):
        un, autre = sommet(a), sommet(b)
        if un != autre:
            groupe = (a, b)
            chance[groupe], recu[un], recu[autre] = chance[un] + chance[autre], -dur * chance[autre], -dur * chance[un]
            au_dessus[un] = au_dessus[autre] = groupe
            unions.append((groupe, un, autre))
    # Du plus grand groupe au plus petit, chacun ajoute à ce qu'il reçoit ce que reçoit celui qui le contient.
    for groupe, un, autre in reversed(unions):
        for partie in (un, autre):
            recu[partie] += recu.get(groupe, 0.0)
    return {lot: depart + recu.get(lot, 0.0) for lot, depart in departs.items()}


def _loger(bati, site, n_foyers):
    return _metiers.loger({lot: site.lots[lot].foyers for lot in bati.maisons}, n_foyers)


def _temps_perdu(bati, loges):
    """La part de la journée qu'un foyer du bourg passe en chemin, en moyenne."""
    foyers = sum(loges.values())
    return math.fsum(loges[lot] * bati.chemins[lot] for lot in sorted(loges)) / foyers if foyers else 0.0


@functools.lru_cache(maxsize=_PLANS_GARDES)
def _temps_perdu_en_1400(cell_id, premiers, enceinte, n_foyers):
    """Celle qu'il y passerait dans la ville du premier jour, à autant de foyers."""
    bati = _bati(cell_id, premiers, (), (), enceinte)
    return _temps_perdu(bati, _loger(bati, site_de(cell_id), n_foyers))


@functools.lru_cache(maxsize=_PLANS_GARDES)
def _relever(cell_id, premiers, neuves, ruines, enceinte, n_foyers):
    regles, site, terrain = charger_regles(), site_de(cell_id), _terrain(cell_id)
    bati, taille = _bati(cell_id, premiers, neuves, ruines, enceinte), _constantes.TAILLE_FOYER
    maisons, loges = bati.maisons, _loger(bati, site, n_foyers)

    # L'eau : ce que chacun jette, et ce que chaque point d'eau en reçoit.
    eau, demi, riviere = regles.eau, regles.eau["demi"], len(bati.points) - 1
    jette = {lot: loges[lot] + min(m.niveau, loges[lot]) * eau["jette_de_plus"].get(m.usage, 0) for lot, m in maisons.items()}
    recus = [eau["recoit"][point.sorte] * math.fsum(jette[lot] * part for lot, part in lots) for point, lots in zip(bati.points, bati.autour)]
    souillures = [recu / (recu + demi) for recu in recus]
    sales = {lot: souillures[rang] for lot, (rang, _m) in bati.boit.items()}
    # À la rivière, chacun boit ce qu'on a jeté en amont de chez lui.
    au_fil, bord = 0.0, dict(bati.autour[riviere])
    for lot in bati.vers_l_aval:
        if bati.boit[lot][0] == riviere:
            sales[lot] = au_fil / (au_fil + demi)
        au_fil += eau["recoit"][RIVIERE] * jette[lot] * bord.get(lot, 0)
    buveurs = [0] * len(bati.points)
    for lot, (rang, _m) in bati.boit.items():
        buveurs[rang] += loges[lot] * taille
    au_bord = [lot for lot in bati.vers_l_aval if bati.boit[lot][0] == riviere and loges[lot]]
    souillures[riviere] = math.fsum(loges[lot] * taille * sales[lot] for lot in au_bord) / buveurs[riviere] if au_bord else 0.0

    # La fièvre : ce que l'eau et la foule en font chez chacun.
    fievre = regles.fievre
    par_personne = {lot: terrain.sols[lot] * (1 + _cite.etages_de(site.lots[lot], maisons[lot].niveau)) / (loges[lot] * taille)
                    for lot in maisons if loges[lot]}
    prend = {lot: min(fievre["prend_au_plus"], (fievre["prend"] + fievre["prend_par_souillure"] * sales[lot]) * fievre["aise_m2"] / m2)
             for lot, m2 in par_personne.items()}
    fievres = [round(fievre["par_an"] * sale * sale, _DECIMALES_D_UNE_CHANCE) if gens else 0.0 for sale, gens in zip(souillures, buveurs)]
    # Une fièvre et son répit retardent la suivante au même point d'eau.
    attente = (fievre["jours"] + fievre["repit_jours"]) / _constantes.CALENDAR_DAYS_PER_YEAR
    attendues = [chance / (1 + chance * attente) for chance in fievres]
    malades = {lot: attendues[bati.boit[lot][0]] * part for lot, part in prend.items()}
    return SimpleNamespace(
        **vars(bati), loges=MappingProxyType(loges), jette=jette, sales=sales, souillures=souillures, buveurs=buveurs, par_personne=par_personne,
        prend=prend, fievres=fievres, attendues=attendues, malades_par_an=malades, temps_perdu=_temps_perdu(bati, loges),
        maisons_par_an=math.fsum(bati.brule[lot] for lot in sorted(bati.brule)),
        morts_par_an=math.fsum(loges[lot] * taille * (malades[lot] * fievre["tue"] + bati.brule[lot] * regles.feu["tue"]) for lot in sorted(malades)))


def relever(ville, n_foyers):
    """La ville maison par maison, telle que son plan la fait vivre à tant de foyers. À lire, jamais à écrire.

    Aux champs de `_bati` s'ajoutent ceux qui dépendent des gens : `loges`, les foyers de chaque maison ; `souillures`,
    `buveurs`, `fievres` et `attendues`, par point d'eau, ces deux-ci la chance d'une fièvre par an, sans et avec son
    répit ; `sales`, ce que boit chaque maison ; `par_personne`, le plancher de chacun ; `prend`, la part des siens qu'une
    fièvre coucherait ; `malades_par_an`, celle qu'elle en couche.
    """
    return _relever(ville.site.document["cell_id"], ville.foyers, ville.cite.maisons, ville.cite.ruines, ville.etapes[_cite.ENCEINTE], n_foyers)


# ---------- Le jour ----------

def _designer(chances, ciel):
    """Celui que ce ciel désigne parmi `chances` (quoi → chance), chacun à la mesure de la sienne ; None si toutes sont nulles.

    Chacun a son tirage à lui : changer la chance de l'un ne fait passer le sort que de lui à un autre, ou d'un autre à lui.
    """
    def attente(quoi):
        return round(-math.log(1 - random.Random(f"{ciel}:{quoi}").random()) / chances[quoi], _DECIMALES), str(quoi)

    return min((quoi for quoi, chance in chances.items() if chance > 0), key=attente, default=None)


def _courir(releve, depart, vent):
    """Les lots que prend un feu parti de là, de proche en proche. `vent`, de 0 à 1 : à 0, la tempête franchit tout passage
    qui n'est pas nul ; près de 1, le feu ne va que chez qui le prend à coup sûr."""
    pris, front = {depart}, [depart]
    for lot in front:  # le front s'allonge pendant qu'on le suit
        for voisin, chance in releve.passe[lot].items():
            if voisin not in pris and vent < chance:
                pris.add(voisin)
                front.append(voisin)
    return tuple(sorted(pris))


def _poser(monde, cell_id, sorte, nom, grandeur, valeur, ticks):
    """Un modificateur au bourg, qui expire seul : l'incendie d'un jour, la fièvre de quelques semaines."""
    tick, valeur = monde.ticks_ecoules, round(valeur, _DECIMALES_D_UN_EFFET)
    if valeur:
        pose = _modificateurs.Pose(f"{sorte}-{grandeur}", nom, grandeur, valeur, f"{sorte}:{cell_id}-{tick}", ("lieu", cell_id, 0), tick, tick + ticks)
        monde.modificateurs = sorted([*monde.modificateurs, pose], key=_modificateurs._ordre)


def _en_ticks(jours):
    return max(1, jours // _constantes.TICK_DURATION_DAYS)


def _en_morts_ordinaires(bourg, morts_par_tick):
    """Tant de morts de plus par tick, dits en part de ceux que le bourg enterre d'ordinaire."""
    return morts_par_tick / (bourg.population * _constantes.morts_ordinaires_par_habitant_par_tick())


def _allumer(monde, cell_id, ville, bourg, releve, depart, lots):
    """Le feu : les maisons prises deviennent des ruines, avec leurs chantiers, leurs biens et leur grain."""
    regles, tick = charger_regles().feu, monde.ticks_ecoules
    foyers = sum(releve.loges[lot] for lot in lots)
    morts = foyers * _constantes.TAILLE_FOYER * regles["tue"]
    monde.cites = {**monde.cites, cell_id: _cite.bruler(ville, lots, tick)}
    _cite.poser_les_effets(monde, cell_id)
    grain_kg = _metiers.bruler(monde, cell_id, foyers / max(1, sum(releve.loges.values())))
    _poser(monde, cell_id, SOURCE_DU_FEU, f"{regles['nom']}, {rue_de(ville.site, depart)}", MORT, _en_morts_ordinaires(bourg, morts), 1)
    return Incendie(tick, depart, lots, round(morts), grain_kg)


def _coucher(monde, cell_id, bourg, releve, rang):
    """La fièvre : une part des gens de chaque maison qui boit là, des morts en plus et des bras en moins tant qu'elle dure."""
    regles, tick, taille = charger_regles().fievre, monde.ticks_ecoules, _constantes.TAILLE_FOYER
    couches = tuple((lot, gens) for lot in sorted(releve.prend) if releve.boit[lot][0] == rang
                    for gens in [round(round(releve.loges[lot] * taille * releve.prend[lot], _DECIMALES))] if gens)
    malades, point, ticks = sum(gens for _lot, gens in couches), releve.points[rang], _en_ticks(regles["jours"])
    morts, nom = malades * regles["tue"], f"{regles['nom']}, {point.nom}"
    _poser(monde, cell_id, SOURCE_DE_LA_FIEVRE, nom, MORT, _en_morts_ordinaires(bourg, morts / ticks), ticks)
    _poser(monde, cell_id, SOURCE_DE_LA_FIEVRE, nom, RECOLTE, -malades / bourg.population, ticks)
    return Fievre(tick, tick + ticks, point.place, couches, malades, round(morts))


def _une_journee(monde, cell_id, graine):
    ville, bourg = _cite.lire_cite(monde, cell_id), next((l for l in monde.cells[cell_id].lieux if l.rang == 0), None)
    if ville is None or bourg is None or bourg.population <= 0:
        return
    tick, avant = monde.ticks_ecoules, monde.quartiers.get(cell_id, Quartiers())
    # Qui est guéri se lève ; le compte de la fièvre reste.
    etat = replace(avant, fievres=tuple(replace(f, couches=()) if f.couches and f.fin <= tick else f for f in avant.fievres))
    foyers = ranger_en_foyers(bourg.population).nombre
    releve, an = relever(ville, foyers), _constantes.CALENDAR_DAYS_PER_YEAR / _constantes.TICK_DURATION_DAYS
    ciel = f"{graine}:{cell_id}:{tick}"
    hasard = random.Random(ciel)
    # Toujours les mêmes tirages, quel que soit le plan.
    au_feu, a_la_fievre, vent = hasard.random() * an, hasard.random() * an, hasard.random()
    repit = _en_ticks(charger_regles().fievre["repit_jours"])
    en_repit = {f.place for f in etat.fievres if tick < f.fin + repit}
    chances = {point.place: chance for point, chance in zip(releve.points, releve.fievres) if chance and point.place not in en_repit}
    if a_la_fievre < math.fsum(chances.values()):
        place = _designer(chances, ciel)
        rang = next(k for k, point in enumerate(releve.points) if point.place == place)
        etat = replace(etat, fievres=(*etat.fievres, _coucher(monde, cell_id, bourg, releve, rang)))
    if au_feu < releve.feux_par_an:
        depart = _designer(releve.departs, ciel)
        etat = replace(etat, incendies=(*etat.incendies, _allumer(monde, cell_id, ville, bourg, releve, depart, _courir(releve, depart, vent))))
        ville = _cite.lire_cite(monde, cell_id)
    if etat != avant:
        monde.quartiers = {**monde.quartiers, cell_id: etat}
    _poser_les_chemins(monde, cell_id, ville, foyers)


def _poser_les_chemins(monde, cell_id, ville, foyers):
    """Ce que les gens gagnent ou perdent de leur journée depuis 1400, sur la récolte du bourg. Une ville qui n'a pas changé n'en dit rien."""
    source, valeur = f"{SOURCE_DU_PLAN}:{cell_id}-{CHEMINS}", 0.0
    ancien = next((p for p in monde.modificateurs if p.source == source), None)
    if ville.cite.maisons or ville.cite.ruines or ville.etapes != ville.premieres_etapes:
        en_1400 = _temps_perdu_en_1400(cell_id, ville.foyers, ville.premieres_etapes[_cite.ENCEINTE], foyers)
        valeur = round(en_1400 - relever(ville, foyers).temps_perdu, _DECIMALES_D_UN_CHEMIN)
    if valeur == (0.0 if ancien is None else ancien.valeur):
        return
    restent = [p for p in monde.modificateurs if p.source != source]
    neuf = [_modificateurs.Pose(f"{SOURCE_DU_PLAN}-{CHEMINS}", charger_regles().chemins["nom"], RECOLTE, valeur, source, ("lieu", cell_id, 0),
                                monde.ticks_ecoules if ancien is None else ancien.debut, None)] if valeur else []
    monde.modificateurs = sorted([*restent, *neuf], key=_modificateurs._ordre)


def avancer(monde):
    """Un jour de chaque ville dessinée : la fièvre, le feu, et ce que ses chemins coûtent.

    Le tirage du jour vient de la graine que le monde a tirée pour ses villes à son chargement : il ne décale aucun autre
    tirage, et ne dépend pas de ce qu'on a bâti. Un monde sans cette graine n'a ni feu ni fièvre.
    """
    graine = getattr(monde, "graine_des_villes", None)
    if graine is None:
        return
    for cell_id in sorted(villes_dessinees()):
        if cell_id in monde.cells:
            _une_journee(monde, cell_id, graine)


def incendier(monde, cell_id, lots):
    """Le feu qu'un assaut a mis à ces maisons d'une ville dessinée, dans l'ordre où elles ont brûlé : le même incendie que
    celui qui part tout seul, avec ses ruines, ses morts et son grain perdu."""
    ville, bourg = _cite.lire_cite(monde, cell_id), next(l for l in monde.cells[cell_id].lieux if l.rang == 0)
    debout = tuple(lot for lot in lots if lot in ville.maisons)
    if not debout or bourg.population <= 0:
        return
    releve, etat = relever(ville, ranger_en_foyers(bourg.population).nombre), monde.quartiers.get(cell_id, Quartiers())
    feu = _allumer(monde, cell_id, ville, bourg, releve, debout[0], debout)
    monde.quartiers = {**monde.quartiers, cell_id: replace(etat, incendies=(*etat.incendies, feu))}


def malades(monde, cell_id) -> tuple:
    """`(lot, personnes)` que la fièvre et la peste couchent aujourd'hui, par lot. Les maisons brûlées depuis n'y sont plus."""
    from sim.peste import foyer_actif
    etat, tick, peste = getattr(monde, "quartiers", {}).get(cell_id), monde.ticks_ecoules, foyer_actif(monde, cell_id)
    sommes = dict(peste.couches) if peste is not None else {}
    for fievre in etat.fievres if etat is not None else ():
        if tick < fievre.fin:
            for lot, gens in fievre.couches:
                sommes[lot] = sommes.get(lot, 0) + gens
    brules = {r.lot for r in monde.cites[cell_id].ruines} if sommes and cell_id in monde.cites else ()
    return tuple(sorted((lot, gens) for lot, gens in sommes.items() if lot not in brules))


# ---------- Où bâtir ----------

def a_l_ecart(ville, lots, usage) -> list:
    """Ceux de ces lots où cet atelier ne salirait aucun puits et ne menacerait guère ses voisins.

    Un atelier qui ne jette ni n'allume beaucoup plus qu'un logis se met partout.
    """
    regles, terrain = charger_regles(), _terrain(ville.site.document["cell_id"])
    prises, portee = regles.feu["prise"], regles.eau["portee_m"]
    if regles.eau["jette_de_plus"].get(usage, 0) >= regles.ia["jette_a_l_ecart"]:
        puits = [p.ou for p in terrain.points if p.sorte == PUITS] + [terrain.facades[lot] for lot in ville.puits]
        lots = [lot for lot in lots if all(math.dist(terrain.facades[lot.rang], ou) >= portee for ou in puits)]
    if regles.feu["etincelles"].get(usage, 0) >= regles.ia["brule_a_l_ecart"]:
        lots = [lot for lot in lots if regles.ia["toits_autour"] >= math.fsum(
            prises[ville.maisons[b].niveau - 1] * pres for b, pres in terrain.voisins[lot.rang].items() if b in ville.maisons)]
    return lots


def puits_voulu(ville, n_foyers):
    """Le lot nu où un puits rapprocherait l'eau du plus de foyers, `(lot, foyers)`, ou None s'ils sont trop peu.

    Il compte ceux qui l'ont à plus de `loin_m` et l'auraient à moins. À égalité, le moins souillé.
    """
    regles, terrain, releve = charger_regles(), _terrain(ville.site.document["cell_id"]), relever(ville, n_foyers)
    loin_m, portee = regles.ia["loin_m"], regles.eau["portee_m"]
    loin = [(terrain.facades[lot], releve.loges[lot]) for lot, (_rang, metres) in sorted(releve.boit.items()) if metres > loin_m]
    choix = []
    for lot in _cite.lots_nus(ville):
        ici = terrain.facades[lot]
        foyers = sum(f for ou, f in loin if math.dist(ou, ici) < loin_m)
        if foyers >= regles.ia["puits_pour_foyers"]:
            jete = math.fsum(releve.jette[autre] * max(0.0, 1 - math.dist(terrain.facades[autre], ici) / portee) for autre in sorted(releve.maisons))
            choix.append((-foyers, round(jete, _DECIMALES), lot))
    if not choix:
        return None
    foyers, _jete, lot = min(choix)
    return lot, -foyers


def la_plus_pauvre(ville, n_foyers):
    """La maison à améliorer d'abord : du plus bas niveau, et parmi elles la plus exposée au feu ; None si toutes sont au plus haut."""
    brule, niveaux = relever(ville, n_foyers).brule, len(_cite.charger_regles().niveaux)
    return min((m for m in ville.maisons.values() if m.niveau < niveaux),
               key=lambda m: (m.niveau, -round(brule[m.lot], _DECIMALES), m.lot), default=None)


# ---------- Ce qu'on en dit ----------

def _mesures(releve, lot) -> dict:
    """vue → ce que cette maison vaut dans chacune, un risque compté sur `vues.ans` années. Une maison vide n'a ni foule ni malades."""
    ans = charger_regles().vues["ans"]
    valeurs = {EAU: releve.sales[lot], FOULE: _CENT_M2 / releve.par_personne[lot] if lot in releve.par_personne else 0.0,
               FIEVRE: ans * releve.malades_par_an.get(lot, 0.0), FEU: 1 - (1 - releve.brule[lot]) ** ans, CHEMINS: releve.chemins[lot]}
    return {vue: round(valeur, _DECIMALES) for vue, valeur in valeurs.items()}


def _classe(vue, valeur) -> int:
    """Le rang du mot qui dit cette valeur, de 0, le meilleur, au dernier."""
    return sum(valeur >= seuil for seuil in charger_regles().vues[vue]["seuils"])


def _attendu(releve) -> dict:
    """Ce que ce plan peut attendre du feu et de la fièvre sur `vues.ans` années, si rien n'y change."""
    ans = charger_regles().vues["ans"]
    return {quoi: round(ans * par_an, _DECIMALES) for quoi, par_an in (
        ("incendies", releve.feux_par_an), ("maisons", releve.maisons_par_an), ("fievres", math.fsum(releve.attendues)), ("morts", releve.morts_par_an))}


def _point_servi(releve, rang) -> dict:
    """Un point d'eau : ceux qui y boivent, sa souillure et son mot, et ce qui le salit, usage par usage, du plus sale au moins."""
    point, sale, par_usage, mots = releve.points[rang], round(releve.souillures[rang], _DECIMALES), {}, _cite.usages()
    for lot, part in releve.autour[rang]:
        par_usage.setdefault(releve.maisons[lot].usage, []).append((round(-releve.jette[lot] * part, _DECIMALES), lot))
    jetes = {usage: -math.fsum(jete for jete, _lot in lots) for usage, lots in par_usage.items()}
    total, classe = math.fsum(jetes.values()), _classe(EAU, sale)
    return {"nom": point.nom, "sorte": point.sorte, "lot": point.place if isinstance(point.place, int) else None, "habitants": releve.buveurs[rang],
            "souillure": sale, "classe": classe, "mot": charger_regles().vues[EAU]["mots"][classe],
            "fievres": round(charger_regles().vues["ans"] * releve.attendues[rang], _DECIMALES),
            "souillent": [{"usage": usage, "nom": mots[usage]["nom"], "part": round(jetes[usage] / total, _DECIMALES), "lots": [lot for _jete, lot in sorted(par_usage[usage])]}
                          for usage in sorted(jetes, key=lambda usage: (-round(jetes[usage], _DECIMALES), usage)) if jetes[usage]]}


def _foyers_du_bourg(monde, cell_id) -> int:
    return ranger_en_foyers(next(l for l in monde.cells[cell_id].lieux if l.rang == 0).population).nombre


def endroit(monde, cell_id, ville, future, lot):
    """Ce que vaudrait ce lot une fois son chantier fini : ce qu'on y gagne, ce qu'on y risque, et ce qu'il change autour.

    `future` : la ville avec ce chantier fait. `eau` : où l'on y boirait et à combien de mètres ; `vues` : chaque mesure
    et son mot, avec la classe qu'elle a aujourd'hui, ou None sur un lot nu. Un puits n'a ni l'un ni l'autre. `points` : les
    points d'eau que le chantier creuse, ou dont il change la souillure d'un centième au moins, avec leur souillure et leurs
    buveurs d'aujourd'hui, None pour un puits neuf. `avant`, `apres` : ce que toute la ville peut attendre en `ans` années. Rien n'est écrit.
    """
    foyers, regles = _foyers_du_bourg(monde, cell_id), charger_regles()
    avant, apres = relever(ville, foyers), relever(future, foyers)
    vues, eau = [], None
    if lot in apres.maisons:
        rang, metres = apres.boit[lot]
        eau, deja = {"nom": apres.points[rang].nom, "sorte": apres.points[rang].sorte, "m": metres}, _mesures(avant, lot) if lot in avant.maisons else None
        for vue, valeur in _mesures(apres, lot).items():
            classe = _classe(vue, valeur)
            vues.append({"vue": vue, "nom": regles.vues[vue]["nom"], "valeur": valeur, "classe": classe, "mot": regles.vues[vue]["mots"][classe],
                         "classe_avant": None if deja is None else _classe(vue, deja[vue])})
    rangs, points = {point.place: rang for rang, point in enumerate(avant.points)}, []
    for rang, point in enumerate(apres.points):
        deja = rangs.get(point.place)
        sale = None if deja is None else round(avant.souillures[deja], _DECIMALES)
        if sale is None or round(abs(apres.souillures[rang] - sale), _DECIMALES) >= _UN_CENTIEME:
            points.append(_point_servi(apres, rang) | {"souillure_avant": sale, "habitants_avant": None if deja is None else avant.buveurs[deja]})
    return {"ans": regles.vues["ans"], "eau": eau, "vues": vues, "points": points, "avant": _attendu(avant), "apres": _attendu(apres)}


def avis(monde, cell_id) -> list:
    """Les feux et les fièvres des `avis.jours` derniers jours, le plus récent d'abord : ce que la ville dit à qui la regarde.

    `nom` : la rue d'où le feu est parti, ou le point d'eau de la fièvre. `lots` : les maisons que le feu a prises, ou le lot
    du puits bâti. `nombre` : ces maisons, ou les malades.
    """
    etat, site, tick = getattr(monde, "quartiers", {}).get(cell_id, Quartiers()), site_de(cell_id), monde.ticks_ecoules
    dits = [(i.tick, FEU, rue_de(site, i.lot), list(i.lots), len(i.lots)) for i in reversed(etat.incendies)]
    dits += [(f.tick, FIEVRE, _nom_du_point(site, f.place), [f.place] if isinstance(f.place, int) else [], f.malades) for f in reversed(etat.fievres)]
    return [{"sorte": sorte, "tick": jour, "il_y_a_jours": age, "nom": nom, "lots": lots, "nombre": nombre}
            for jour, sorte, nom, lots, nombre in sorted(dits, key=lambda dit: -dit[0])
            for age in [(tick - jour) * _constantes.TICK_DURATION_DAYS] if age < charger_regles().avis["jours"]]


def document_des_quartiers(monde, cell_id):
    """Ce que le plan vaut à chaque maison, à chaque point d'eau et à la ville entière ; None sans ville dessinée.

    `vues` : ce qu'on peut y lire et ses mots, du meilleur au pire. `maisons` : par lot, la classe et la mesure de chaque
    vue, dans leur ordre. `points` : les puits, les fontaines et la rivière, avec ce qui les salit. `attendu` : ce que ce
    plan promet en `ans` années. `incendies` et `fievres` : ce qui est arrivé, du plus récent au plus ancien.
    """
    ville = _cite.lire_cite(monde, cell_id)
    if ville is None:
        return None
    regles, releve, etat = charger_regles(), relever(ville, _foyers_du_bourg(monde, cell_id)), getattr(monde, "quartiers", {}).get(cell_id, Quartiers())
    tick, jours = monde.ticks_ecoules, _constantes.TICK_DURATION_DAYS
    ruines, maisons = {r.lot: r.tick for r in ville.cite.ruines}, []
    for lot in sorted(releve.maisons):
        mesures = _mesures(releve, lot)
        maisons.append({"lot": lot, "classes": [_classe(vue, mesures[vue]) for vue in VUES], "mesures": [mesures[vue] for vue in VUES]})
    return {
        "cell_id": cell_id, "nom": ville.site.document["nom"], "ans": regles.vues["ans"],
        "vues": [{"vue": vue, **{cle: regles.vues[vue][cle] for cle in ("nom", "dit", "seuils", "mots")}} for vue in VUES],
        "maisons": maisons, "points": [_point_servi(releve, rang) for rang in range(len(releve.points))], "attendu": _attendu(releve),
        "incendies": [{"tick": i.tick, "il_y_a_jours": (tick - i.tick) * jours, "lot": i.lot, "rue": rue_de(ville.site, i.lot), "lots": list(i.lots),
                       "en_ruine": sum(ruines.get(lot) == i.tick for lot in i.lots), "morts": i.morts, "grain_kg": i.grain_kg} for i in reversed(etat.incendies)],
        "fievres": [{"tick": f.tick, "il_y_a_jours": (tick - f.tick) * jours, "nom": _nom_du_point(ville.site, f.place),
                     "lot": f.place if isinstance(f.place, int) else None, "en_cours": tick < f.fin, "malades": f.malades, "morts": f.morts}
                    for f in reversed(etat.fievres)],
        "tick": tick, "date": monde.date_simulation}
