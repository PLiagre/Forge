"""Les quatre jauges du pays : la Concorde, le Renom, le Droit, et la Plume, le Sceau, l'Épée.

Les règles et les chiffres vivent dans
`data/jauges.toml`. L'état de chaque maison vit dans `World.jauges` (sa
valeur de départ n'y est pas écrite) ; il change une fois par mois, au début
du tick, par :

- les **points** : chaque réserve reçoit la compétence, dans son domaine, de
  qui gouverne la maison (`sim.famille.gouvernant` : le chef majeur, sinon son
  régent), plus une part de celle du conseiller qui tient la charge de cette
  réserve (`sim.conseil`), fois son taux, jusqu'à son plafond ; un pays sans
  chef connu n'en reçoit pas, et le dit ;
- les **causes du monde**, lues sur les lieux que le pays tient : un mois de
  famine (plus d'une part de ses lieux affamés) ôte un point de Concorde ;
  chaque ouvrage achevé dans ses bourgs ajoute du Renom, qui s'efface peu à
  peu ;
- la **succession** (`sim.heritage`) : elle pose le Droit de l'héritier, qui,
  sous son neutre, se relève chaque mois sous un chef majeur ;
- son **impôt et sa cour** (`sim.monnaie`) : un niveau lourd use la Concorde,
  un léger la raffermit ; une cour fastueuse ajoute du Renom, une modeste en ôte ;
- les **gestes** qui les dépensent (`depenser_jauge`), du joueur ou de l'IA,
  par le même chemin ;
- l'**amélioration d'une province** (`ameliorer_une_province`) : de la Plume
  contre un niveau de plus à la cellule, à un coût qui monte à chaque niveau.

Chaque jauge pose ensuite ses modificateurs au pays, dans le même registre
que les bâtiments (`sim.modificateurs`), sous la source « jauge:<nom>:<maison> » :
la valeur, par point d'écart à son neutre ; à son neutre, elle ne pose rien.
Les poses des provinces (« jauge:province:<cell_id>-<niveau> ») ne sont pas
celles d'une jauge : le mois et les gestes ne les effacent pas.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import math
from pathlib import Path

import sim.constants as _constantes
from sim import conseil as _conseil
from sim import famille as _famille
from sim import modificateurs as _modificateurs
from sim.flux import _jours_de_fenetre
from sim.lecture_toml import lire_toml

_CHEMIN = Path(__file__).parents[1] / "data" / "jauges.toml"
SOURCE = "jauge"
PROVINCE = "province"  # « jauge:province:<cell_id>-<niveau> » : la source d'un niveau de province, jamais le nom d'une jauge
DECIMALES_DE_L_ETAT = 2  # la valeur d'une jauge à côté de son nom, là où elle pose un modificateur
PLURIEL_A_PARTIR_DE = 2  # un point, 1,5 point, puis 2 points : le pluriel commence à deux, comme `TexteDuMonde.Points`


class JaugeInvalide(ValueError):
    """Une règle des jauges, ou un geste, que le monde refuse, avec sa raison."""


@dataclass(frozen=True)
class Regles:
    domaines: tuple
    competence_min: int
    competence_max: int
    jauges: dict
    points: dict
    causes: dict
    gestes: dict
    amelioration: dict
    ia: dict


def _nombre(valeur, ou):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
        raise JaugeInvalide(f"{ou} : nombre fini attendu")
    return valeur


def lire_regles(document, modificateurs=None) -> Regles:
    """Valide un document déjà lu ; chaque modificateur d'une jauge vise une grandeur lue du moteur."""
    donnees = modificateurs or _modificateurs.charger_donnees()
    grandeurs = donnees.grandeurs
    competences = document.get("competences") or {}
    domaines = tuple(competences.get("domaines") or ())
    if not domaines or not all(isinstance(d, str) and d for d in domaines):
        raise JaugeInvalide("competences.domaines : liste de noms attendue")
    cmin, cmax = (_nombre(competences.get(k), f"competences.{k}") for k in ("minimum", "maximum"))
    if not cmin < cmax:
        raise JaugeInvalide("competences : minimum < maximum attendu")
    jauges = {}
    for nom, brute in sorted((document.get("jauges") or {}).items()):
        if nom == PROVINCE:
            raise JaugeInvalide(f"jauges.{nom} : nom réservé, les poses « {SOURCE}:{PROVINCE}: » sont celles des provinces")
        minimum, maximum, depart, neutre = (_nombre(brute.get(k), f"jauges.{nom}.{k}")
                                            for k in ("minimum", "maximum", "depart", "neutre"))
        if not minimum <= depart <= maximum or not minimum <= neutre <= maximum:
            raise JaugeInvalide(f"jauges.{nom} : départ et neutre entre minimum et maximum attendus")
        for grandeur, par_point in sorted((brute.get("modificateurs") or {}).items()):
            _nombre(par_point, f"jauges.{nom}.modificateurs.{grandeur}")
            if grandeur not in grandeurs or not grandeurs[grandeur].lue:
                raise JaugeInvalide(f"jauges.{nom}.modificateurs : grandeur {grandeur!r} que le moteur ne lit pas")
        jauges[nom] = dict(brute)
    points = {}
    for nom, brute in sorted((document.get("points") or {}).items()):
        if brute.get("domaine") not in domaines:
            raise JaugeInvalide(f"points.{nom}.domaine : un des domaines des compétences attendu")
        for k in ("par_point_de_competence_par_mois", "plafond"):
            if _nombre(brute.get(k), f"points.{nom}.{k}") < 0:
                raise JaugeInvalide(f"points.{nom}.{k} : positif attendu")
        points[nom] = dict(brute)
    if set(jauges) & set(points) or len(jauges) + len(points) != len(set(jauges) | set(points)):
        raise JaugeInvalide("une jauge et une réserve de points portent le même nom")
    causes = dict(document.get("causes") or {})
    for k in ("famine_part_des_lieux", "famine_concorde", "renom_par_ouvrage", "renom_effacement_par_mois"):
        _nombre(causes.get(k), f"causes.{k}")
    for jauge in ("concorde", "renom"):
        if jauge not in jauges:
            raise JaugeInvalide(f"jauges.{jauge} : jauge que les causes du monde font bouger, absente")
    gestes = {}
    for nom, brute in sorted((document.get("gestes") or {}).items()):
        cout, effet = brute.get("cout") or {}, brute.get("effet") or {}
        if not cout or any(k not in points or _nombre(v, f"gestes.{nom}.cout.{k}") <= 0 for k, v in cout.items()):
            raise JaugeInvalide(f"gestes.{nom}.cout : des points de Plume, de Sceau ou d'Épée attendus")
        if not effet or any(k not in jauges or _nombre(v, f"gestes.{nom}.effet.{k}") == 0 for k, v in effet.items()):
            raise JaugeInvalide(f"gestes.{nom}.effet : une jauge et un écart non nul attendus")
        gestes[nom] = {"nom": brute.get("nom", nom), "cout": dict(cout), "effet": dict(effet)}
    return Regles(domaines, cmin, cmax, jauges, points, causes, gestes,
                  _lire_amelioration(document.get("amelioration_de_province"), points, donnees),
                  _lire_ia(document.get("ia"), jauges))


def _lire_ia(brute, jauges) -> dict:
    """La table `ia` : le seuil sous lequel une maison de l'IA juge son Droit bas, dans les bornes de la jauge."""
    if not isinstance(brute, dict):
        raise JaugeInvalide("ia.droit_bas : table [ia] attendue")
    seuil = _nombre(brute.get("droit_bas"), "ia.droit_bas")
    if "droit" not in jauges:
        raise JaugeInvalide("jauges.droit : jauge que le seuil de l'IA juge, absente")
    if not jauges["droit"]["minimum"] < seuil <= jauges["droit"]["maximum"]:
        raise JaugeInvalide("ia.droit_bas : strictement au-dessus du minimum du Droit et au plus à son maximum attendu")
    return {"droit_bas": seuil}


def _lire_amelioration(brute, points, donnees) -> dict:
    """La table `amelioration_de_province` : une réserve, un coût qui monte, un modificateur de cellule que le moteur lit."""
    ou = "amelioration_de_province"
    if not isinstance(brute, dict):
        raise JaugeInvalide(f"{ou} : table attendue")
    for k in ("nom", "dit"):
        if not isinstance(brute.get(k), str) or not brute[k].strip():
            raise JaugeInvalide(f"{ou}.{k} : texte non vide attendu")
    reserve = brute.get("reserve")
    if reserve not in points:
        raise JaugeInvalide(f"{ou}.reserve : une réserve de points attendue ({', '.join(sorted(points))})")
    if _nombre(brute.get("cout_premier_niveau"), f"{ou}.cout_premier_niveau") <= 0:
        raise JaugeInvalide(f"{ou}.cout_premier_niveau : strictement positif attendu")
    if _nombre(brute.get("facteur_par_niveau"), f"{ou}.facteur_par_niveau") <= 1:
        raise JaugeInvalide(f"{ou}.facteur_par_niveau : coût croissant attendu (au-dessus de 1)")
    identifiant = brute.get("modificateur")
    definition = donnees.definitions.get(identifiant)
    if definition is None:
        raise JaugeInvalide(f"{ou}.modificateur : {identifiant!r} absent des données des modificateurs")
    if definition.portee != "cellule":
        raise JaugeInvalide(f"{ou}.modificateur : {identifiant} se pose sur un {definition.portee}, une cellule attendue")
    if not donnees.grandeurs[definition.grandeur].lue:
        raise JaugeInvalide(f"{ou}.modificateur : grandeur {definition.grandeur!r} que le moteur ne lit pas")
    return dict(brute)


def charger_regles(chemin=None) -> Regles:
    return lire_regles(lire_toml(chemin if chemin is not None else _CHEMIN))


def competences(monde, maison_id, regles) -> dict | None:
    """Les compétences de qui gouverne la maison (niveau 2), ou None sans famille ou sans chef connu."""
    gouvernant = _famille.gouvernant(monde, maison_id)
    return None if gouvernant is None else _famille.competences(gouvernant, monde.ticks_ecoules, regles)


def gains_du_mois(monde, maison_id, regles) -> tuple:
    """`(compétences de qui gouverne, réserve → (gain du mois, dont la part du conseil))`, en points. Sans chef connu,
    `(None, {})` : aucun point."""
    comp = competences(monde, maison_id, regles)
    if comp is None:
        return None, {}
    apports = _conseil.apports(monde, maison_id, regles)
    gains = {}
    for nom, reserve in regles.points.items():
        du_conseil = apports.get(nom, 0.0)
        du_chef = comp[reserve["domaine"]] * reserve["par_point_de_competence_par_mois"]
        gains[nom] = (_conseil.arrondir_les_points(du_chef + du_conseil), du_conseil)
    return comp, gains


def etat_initial(regles) -> dict:
    return {**{nom: j["depart"] for nom, j in regles.jauges.items()},
            **{nom: 0.0 for nom in regles.points}, "ouvrages": 0}


def etat(monde, maison_id, regles) -> dict:
    """L'état courant d'une maison (une copie) : ce qu'en garde le monde, ou le départ."""
    garde = (getattr(monde, "jauges", None) or {}).get(maison_id)
    return dict(garde) if garde is not None else etat_initial(regles)


def _borner(regles, nom, valeur):
    jauge = regles.jauges[nom]
    return min(jauge["maximum"], max(jauge["minimum"], valeur))


def _ecrire(monde, maison_id, valeurs, regles):
    if valeurs == etat_initial(regles):
        monde.jauges.pop(maison_id, None)
    else:
        monde.jauges[maison_id] = valeurs


def _ouvrages_acheves(monde, bourgs):
    compte = 0
    for cid in bourgs:
        plan = monde.plans.get(cid)
        if plan is None:
            continue
        compte += sum(not o.en_chantier for o in (*plan.rues, *plan.parcelles, *plan.batiments))
        compte += int(plan.enceinte is not None and not plan.enceinte.en_chantier)
    return compte


def mois_ecoule(monde) -> bool:
    """Vrai avant le premier tick de chaque mois de jeu, le tout premier excepté.

    Ne lit que le compteur : un monde d'épreuve sans état des jauges n'a pas de mois.
    """
    if not hasattr(monde, "jauges"):
        return False
    t = monde.ticks_ecoules
    return t > 0 and t % _constantes.FENETRE_FLUX_TICKS == 0


def avant_le_tick(monde, regles=None):
    """Ce que la boucle de jeu joue avant chaque tick, comme l'IA : la vie des familles, puis le mois écoulé des jauges.

    La vie d'abord (`famille_vie.avancer`, chaque jour) : les points du mois sont ceux de qui gouverne ce jour-là. Un empereur
    mort laisse aussitôt son trône vide, et une excommunication s'éteint avec son prince.
    Hors du tick : la mise à jour lit le registre des maisons, leurs chefs et les
    maîtres des lieux, que le tick ne lit jamais (MODELE.md, « Les maisons du
    monde », « Les personnes »). Les trois boucles — le service, `python -m sim`
    et `python -m forge` — l'appellent avant `jouer_ia`, IA ou non, rejeu compris.
    Avant la mise à jour, les comptes du mois (`monnaie.au_mois`), qui ne se font qu'une fois par tick.
    Juste après la mise à jour, les événements à choix du mois (`evenements.au_mois`) :
    ils se ferment par défaut ou s'ouvrent sur la cause que le mois vient de lire.
    """
    from sim import empire, famille_vie, papes
    famille_vie.avancer(monde)
    empire.suivre_les_princes(monde)
    papes.suivre_les_princes(monde)
    if mois_ecoule(monde):
        from sim import evenements, monnaie
        regles = charger_regles() if regles is None else regles
        monnaie.au_mois(monde)
        mettre_a_jour(monde, regles)
        evenements.au_mois(monde, regles)


def mettre_a_jour(monde, regles=None, raisons=None):
    """Le mois écoulé : points, causes du monde, puis les modificateurs de chaque pays."""
    regles = charger_regles() if regles is None else regles
    tenus = {}
    for cid in sorted(monde.cells):
        for lieu in monde.cells[cid].lieux:
            if lieu.maitre is not None:
                tenus.setdefault(lieu.maitre, []).append((cid, lieu.rang))
    affames = set()
    for jour in _jours_de_fenetre(monde):
        affames |= jour.affames
    causes = regles.causes
    from sim import empire, heritage, lois, monnaie, ordres
    famille = _famille.famille_de(monde)
    suivies = set() if famille is None else set(famille.suivies)
    comptes = None if monnaie.monnaie_de(monde) is None else monnaie.charger_regles()
    for maison in sorted(monde.maisons, key=lambda m: m.id):
        valeurs = etat(monde, maison.id, regles)
        avant = dict(valeurs)
        comp, gains = gains_du_mois(monde, maison.id, regles)
        for nom, (gain, _du_conseil) in gains.items():
            valeurs[nom] = min(regles.points[nom]["plafond"], _conseil.arrondir_les_points(valeurs[nom] + gain))
        for verses in (lois.points_du_mois(monde, maison.id), empire.points_du_mois(monde, maison.id)):
            for nom, gain in verses.items():
                valeurs[nom] = min(regles.points[nom]["plafond"], _conseil.arrondir_les_points(valeurs[nom] + gain))
        lieux = tenus.get(maison.id, ())
        if lieux:
            part_affamee = sum(cle in affames for cle in lieux) / len(lieux)
            if part_affamee > causes["famine_part_des_lieux"]:
                valeurs["concorde"] = _borner(regles, "concorde", valeurs["concorde"] + causes["famine_concorde"])
        acheves = _ouvrages_acheves(monde, sorted({cid for cid, rang in lieux if rang == 0}))
        nouveaux = max(0, acheves - valeurs["ouvrages"])
        valeurs["ouvrages"] = acheves
        renom = valeurs["renom"] * (1 - causes["renom_effacement_par_mois"]) + nouveaux * causes["renom_par_ouvrage"]
        valeurs["renom"] = _borner(regles, "renom", renom)
        if maison.id in suivies:
            valeurs["droit"] = heritage.droit_releve(monde, maison.id, valeurs["droit"], regles)
        if comptes is not None:
            _deplacer(regles, valeurs, monnaie.derives_du_mois(monde, maison.id, comptes))
        for derives in (ordres.derives_du_mois(monde, maison.id), lois.derives_du_mois(monde, maison.id),
                        empire.derives_du_mois(monde, maison.id)):
            _deplacer(regles, valeurs, derives)
        _ecrire(monde, maison.id, valeurs, regles)
        if raisons is not None and valeurs != avant:
            raisons[maison.id] = {"avant": avant, "apres": valeurs, "competences": comp,
                                  "du_conseil": {nom: du_conseil for nom, (_gain, du_conseil) in gains.items()},
                                  "lieux": len(lieux), "affames": sum(cle in affames for cle in lieux)}
    poser_les_modificateurs(monde, regles)


def _ecrire_l_etat(valeur) -> str:
    """La valeur d'une jauge à côté de son nom, telle que le joueur la lit : « +52,5 », « −0,02 »."""
    from sim.guerre import ecrire_nombre
    return f"{'−' if valeur < 0 else '+'}{ecrire_nombre(abs(valeur), DECIMALES_DE_L_ETAT)}"


def modificateurs_de(maison_id, valeurs, regles, tick) -> list:
    """Les poses qu'un état de jauges donne à son pays : une par jauge et par grandeur, hors du neutre."""
    poses = []
    for nom, jauge in sorted(regles.jauges.items()):
        ecart = valeurs[nom] - jauge["neutre"]
        for grandeur, par_point in sorted((jauge.get("modificateurs") or {}).items()):
            valeur = ecart * par_point
            if valeur:
                poses.append(_modificateurs.Pose(
                    f"jauge-{nom}", f"{jauge['nom']} ({_ecrire_l_etat(valeurs[nom])})", grandeur, valeur,
                    f"{SOURCE}:{nom}:{maison_id}", ("pays", maison_id), tick, None))
    return poses


def poser_les_modificateurs(monde, regles):
    """Remplace en une fois toutes les poses des jauges par celles de l'état courant.

    Ne retire que les sources « jauge:<nom>: » des jauges des règles : les niveaux
    de province (« jauge:province:… ») restent posés.
    """
    prefixes = tuple(f"{SOURCE}:{nom}:" for nom in regles.jauges)
    autres = [p for p in monde.modificateurs if not p.source.startswith(prefixes)]
    neuves = [pose for maison_id in sorted(monde.jauges)
              for pose in modificateurs_de(maison_id, monde.jauges[maison_id], regles, monde.ticks_ecoules)]
    if neuves or len(autres) != len(monde.modificateurs):
        monde.modificateurs = sorted(autres + neuves, key=_modificateurs._ordre)


def _arrondi(valeur) -> Decimal:
    """La valeur au dixième, la moitié loin de zéro, jamais -0 (comme `TexteDuMonde.Points`)."""
    arrondi = Decimal(repr(float(valeur))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return Decimal("0.0") if arrondi == 0 else arrondi


def _accord(valeur, mot) -> str:
    """`mot` au singulier sous 2 points en valeur absolue (une fois arrondie), au pluriel au-delà."""
    return mot if abs(_arrondi(valeur)) < PLURIEL_A_PARTIR_DE else mot + "s"


def _points(valeur) -> str:
    """Des points comme le panneau du pays les écrit : « 35 points », « 1,5 point », « 0 point »."""
    texte = format(_arrondi(valeur), "f").removesuffix(".0").replace(".", ",")
    return f"{texte} {_accord(valeur, 'point')}"


def _deplacer(regles, valeurs, ecarts):
    """Déplace chaque jauge de `valeurs` de son écart, borné."""
    for nom, ecart in ecarts.items():
        valeurs[nom] = _borner(regles, nom, valeurs[nom] + ecart)


def refus_faute_de_points(regles, nom, voulus, libres) -> str:
    """Pourquoi un geste que la réserve ne paie pas est refusé, tel que le joueur le lit."""
    from sim.phrases import de
    return (f"pas assez de points {de(regles.points[nom]['nom'])} : {_points(voulus)} {_accord(voulus, 'demandé')}, "
            f"{_points(libres)} {_accord(libres, 'disponible')}")


def depenser(monde, maison_id, points, regles):
    """Ôte des points aux réserves d'une maison (`{réserve: points}`) pour un geste qui n'est pas une jauge ;
    l'appelant a vérifié qu'elle les a."""
    valeurs = etat(monde, maison_id, regles)
    for nom, cout in points.items():
        valeurs[nom] -= cout
    _ecrire(monde, maison_id, valeurs, regles)


def recevoir_des_points(monde, maison_id, points, regles):
    """Ajoute des points aux réserves d'une maison (`{réserve: points}`), chacune jusqu'à son plafond."""
    valeurs = etat(monde, maison_id, regles)
    for nom, gagnes in points.items():
        valeurs[nom] = min(regles.points[nom]["plafond"], valeurs[nom] + gagnes)
    _ecrire(monde, maison_id, valeurs, regles)


def verifier_geste(monde, maison_id, geste, regles, engages=None, registre=True, ameliorations=(), effets=(),
                   depenses=None):
    """La raison du refus d'un geste, ou None : maison connue, points suffisants, jauge pas à sa borne.

    `registre=False` : la maison a été vérifiée au dépôt ; au tick, le registre ne se lit pas.
    `ameliorations` : les cellules que la maison a déjà déposées à améliorer pour le tick ;
    leur Plume est engagée comme celle des `engages`.
    `effets` : les écarts de jauge des réponses à un événement déjà déposées pour le tick, chacun
    avec son rang `(rang, écarts)` : le nombre d'`engages` déposés avant elle. Ils se jouent dans
    l'ordre du dépôt, comme au tick, pour que l'étape des intentions ne lève jamais `JaugeInvalide`.
    `depenses` : les points, par réserve, qu'engagent les autres gestes déjà déposés.
    """
    if not isinstance(maison_id, str) or (registre and not any(m.id == maison_id for m in monde.maisons)):
        return f"maison inconnue ou mal formée : {maison_id!r}"
    if geste not in regles.gestes:
        return f"geste inconnu : {geste!r} ({', '.join(sorted(regles.gestes))})"
    valeurs = etat(monde, maison_id, regles)
    engages = list(engages or ())
    for rang in range(len(engages) + 1):
        for place, ecarts in effets:
            if place == rang:
                _deplacer(regles, valeurs, ecarts)
        if rang < len(engages):
            precedent = engages[rang]
            for nom, cout in regles.gestes[precedent]["cout"].items():
                valeurs[nom] -= cout
            _deplacer(regles, valeurs, regles.gestes[precedent]["effet"])
    valeurs[regles.amelioration["reserve"]] -= _cout_des_ameliorations(monde, regles, ameliorations)
    for nom, cout in (depenses or {}).items():
        valeurs[nom] -= cout
    for nom, cout in regles.gestes[geste]["cout"].items():
        if valeurs[nom] < cout:
            return refus_faute_de_points(regles, nom, cout, valeurs[nom])
    for nom, ecart in regles.gestes[geste]["effet"].items():
        if _borner(regles, nom, valeurs[nom] + ecart) == valeurs[nom]:
            return f"{regles.jauges[nom]['nom']} déjà à sa borne : {_points(valeurs[nom])}"
    return None


def verifier_baisses(monde, maison_id, ecarts, regles, engages=()):
    """La raison du refus d'un choix qui fait baisser une jauge déjà à son minimum, ou None.

    Le texte est celui de `verifier_geste`. Une hausse au-delà du maximum n'est pas refusée :
    elle est bornée. `engages` : les gestes de jauge déjà déposés pour le tick, joués d'abord.
    """
    valeurs = etat(monde, maison_id, regles)
    for precedent in engages:
        for nom, cout in regles.gestes[precedent]["cout"].items():
            valeurs[nom] -= cout
        _deplacer(regles, valeurs, regles.gestes[precedent]["effet"])
    for nom, ecart in sorted(ecarts.items()):
        if ecart < 0 and _borner(regles, nom, valeurs[nom] + ecart) == valeurs[nom]:
            return f"{regles.jauges[nom]['nom']} déjà à sa borne : {_points(valeurs[nom])}"
    return None


def deplacer_les_jauges(monde, maison_id, ecarts, regles):
    """Déplace les jauges d'une maison de leurs écarts, bornés, et repose les modificateurs des jauges."""
    valeurs = etat(monde, maison_id, regles)
    _deplacer(regles, valeurs, ecarts)
    _ecrire(monde, maison_id, valeurs, regles)
    poser_les_modificateurs(monde, regles)


def appliquer_geste(monde, maison_id, geste, regles=None):
    """Dépense les points du geste et déplace sa jauge ; ses modificateurs suivent au même tick."""
    regles = charger_regles() if regles is None else regles
    raison = verifier_geste(monde, maison_id, geste, regles, registre=False)
    if raison is not None:
        raise JaugeInvalide(raison)
    valeurs = etat(monde, maison_id, regles)
    for nom, cout in regles.gestes[geste]["cout"].items():
        valeurs[nom] -= cout
    for nom, ecart in regles.gestes[geste]["effet"].items():
        valeurs[nom] = _borner(regles, nom, valeurs[nom] + ecart)
    _ecrire(monde, maison_id, valeurs, regles)
    poser_les_modificateurs(monde, regles)


def niveau_de_province(monde, cell_id) -> int:
    """Le niveau d'une cellule : 0 si elle n'a jamais été améliorée."""
    return getattr(monde, "niveaux_de_province", {}).get(cell_id, 0)


def cout_du_niveau_suivant(monde, cell_id, regles, deja_deposees=0):
    """Les points du niveau d'après : `cout_premier_niveau × facteur_par_niveau ** niveau`, sans arrondi.

    `deja_deposees` : les améliorations de cette cellule déposées pour le tick, pas encore appliquées.
    """
    table = regles.amelioration
    return table["cout_premier_niveau"] * table["facteur_par_niveau"] ** (niveau_de_province(monde, cell_id) + deja_deposees)


def _cout_des_ameliorations(monde, regles, cellules) -> float:
    """La Plume que coûtent des améliorations déposées dans l'ordre : chaque cellule redéposée paie le niveau d'après."""
    vues, total = {}, 0.0
    for cell_id in cellules:
        total += cout_du_niveau_suivant(monde, cell_id, regles, vues.get(cell_id, 0))
        vues[cell_id] = vues.get(cell_id, 0) + 1
    return total


def verifier_amelioration(monde, maison_id, cell_id, regles, gestes=(), cellules=(), registre=True, depenses=None):
    """La raison du refus d'une amélioration de province, ou None : maison, cellule, terres, Plume.

    `gestes` et `cellules` : ce que la maison a déjà déposé pour le tick (ses `depenser_jauge`, ses
    améliorations) ; leur Plume est engagée, et une cellule redéposée coûte le niveau d'après.
    `depenses` : les points, par réserve, qu'engagent ses autres gestes déjà déposés.
    `registre=False` : la maison et ses terres ont été vérifiées au dépôt ; au tick, on ne les relit pas.
    `depenses` : les points, par réserve, qu'engagent les autres gestes déjà déposés.
    """
    if not isinstance(maison_id, str) or (registre and not any(m.id == maison_id for m in monde.maisons)):
        return f"maison inconnue ou mal formée : {maison_id!r}"
    if isinstance(cell_id, bool) or not isinstance(cell_id, int):
        return f"cell invalide : entier attendu, reçu {cell_id!r}"
    cellule = monde.cells.get(cell_id)
    if cellule is None:
        return f"cellule inconnue : {cell_id!r}"
    if registre:
        from sim.raisons import refus_de_gouverner
        refus = refus_de_gouverner(monde, maison_id, cell_id)
        if refus is not None:
            return refus
    reserve = regles.amelioration["reserve"]
    disponible = (etat(monde, maison_id, regles)[reserve]
                  - sum(regles.gestes[g]["cout"].get(reserve, 0) for g in gestes)
                  - _cout_des_ameliorations(monde, regles, cellules) - (depenses or {}).get(reserve, 0))
    cout = cout_du_niveau_suivant(monde, cell_id, regles, list(cellules).count(cell_id))
    if disponible < cout:
        return refus_faute_de_points(regles, reserve, cout, disponible)
    return None


def appliquer_amelioration(monde, maison_id, cell_id, regles=None):
    """Dépense la Plume, monte le niveau de la cellule et pose son modificateur sous sa propre source."""
    regles = charger_regles() if regles is None else regles
    raison = verifier_amelioration(monde, maison_id, cell_id, regles, registre=False)
    if raison is not None:
        raise JaugeInvalide(raison)
    table = regles.amelioration
    valeurs = etat(monde, maison_id, regles)
    valeurs[table["reserve"]] -= cout_du_niveau_suivant(monde, cell_id, regles)
    _ecrire(monde, maison_id, valeurs, regles)
    niveau = niveau_de_province(monde, cell_id) + 1
    monde.niveaux_de_province[cell_id] = niveau
    _modificateurs.poser(monde, table["modificateur"], f"{SOURCE}:{PROVINCE}:{cell_id}-{niveau}", {"cellule": cell_id})


def _document_de_l_amelioration(monde, maison_id, regles, donnees) -> dict:
    from sim.intentions import refus_d_une_amelioration
    table = regles.amelioration
    definition = donnees.definitions[table["modificateur"]]
    provinces = []
    for cell_id in sorted(monde.cells):
        bourg = next((lieu for lieu in monde.cells[cell_id].lieux if lieu.rang == 0), None)
        if bourg is not None and bourg.maitre == maison_id:
            provinces.append({"cell_id": cell_id, "niveau": niveau_de_province(monde, cell_id),
                              "cout": cout_du_niveau_suivant(monde, cell_id, regles),
                              "refus": refus_d_une_amelioration(monde, maison_id, cell_id, regles)})
    return {"nom": table["nom"], "dit": table["dit"], "reserve": table["reserve"],
            "modificateur": {"nom": definition.nom, "grandeur": definition.grandeur,
                             "grandeur_nom": donnees.grandeurs[definition.grandeur].nom, "valeur": definition.valeur},
            "provinces": provinces}


def document_des_jauges(monde, maison_id, regles=None) -> dict:
    """Pour le service et le panneau du pays : les valeurs, leurs bornes, les compétences, les poses, et les mots des données."""
    from sim.intentions import refus_d_une_depense
    regles = charger_regles() if regles is None else regles
    valeurs = etat(monde, maison_id, regles)
    comp, gains = gains_du_mois(monde, maison_id, regles)
    donnees = _modificateurs.charger_donnees()
    noms = donnees.grandeurs
    return {
        "jauges": {nom: {"nom": j["nom"], "dit": j["dit"], "valeur": valeurs[nom], "minimum": j["minimum"],
                         "maximum": j["maximum"], "neutre": j["neutre"]} for nom, j in sorted(regles.jauges.items())},
        "points": {nom: {"nom": p["nom"], "dit": p["dit"], "valeur": valeurs[nom], "plafond": p["plafond"], "domaine": p["domaine"],
                         "par_mois": None if comp is None else gains[nom][0],
                         "du_conseil": None if comp is None else gains[nom][1]}
                   for nom, p in sorted(regles.points.items())},
        "grandeurs": {g: noms[g].nom for g in sorted({g for j in regles.jauges.values() for g in (j.get("modificateurs") or {})})},
        "competences": comp,
        "absents": {} if comp is not None else {"competences": f"chef de la maison {maison_id} non connu : aucun point"},
        "gestes": {nom: {"nom": g["nom"], "cout": g["cout"], "effet": g["effet"],
                         "refus": refus_d_une_depense(monde, maison_id, nom, regles)} for nom, g in sorted(regles.gestes.items())},
        "modificateurs": [p.en_document() for p in modificateurs_de(maison_id, valeurs, regles, monde.ticks_ecoules)],
        "amelioration": _document_de_l_amelioration(monde, maison_id, regles, donnees),
    }
