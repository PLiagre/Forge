"""Les trois ordres d'un pays : ce que la noblesse, les villes et le clergé pensent de leur prince, et ce que cela change.

La loyauté d'un ordre est une somme de raisons nommées, relue sur le monde. Celle de la noblesse est l'humeur de ses
vassaux (`sim.vassalite`), chacun comptant pour ses habitants. Celle des villes et du clergé se lit sur ce que le prince
fait : son impôt, ses péages, ses foires, ses bâtiments, son Droit, ses guerres, son caractère. S'y ajoutent les privilèges
de l'ordre, les lois (`sim.lois`) et les souvenirs qu'il garde des gestes de son prince.

Au milieu de chaque mois, `juger` dit quels ordres sont fidèles, mécontents ou en colère. Leurs modificateurs se posent là
où ils vivent : « fiefs » pour la noblesse, « bourgs » pour les villes, « royaume » pour le clergé. Leurs jauges bougent au
premier du mois (`sim.jauges`). Le monde (`World.ordres`) ne garde que cet état, les privilèges accordés et les souvenirs.

Un privilège se donne et se reprend par une intention (`sim/gestes_d_etat.py`) que le joueur et l'IA (`sim/ordres_ia.py`)
déposent par le même chemin. Les chiffres vivent dans `data/ordres.toml` (niveau 2).

Les autres modules du moteur lisent celui-ci : ce qu'il leur prend s'importe dans ses fonctions.
"""
from collections import Counter
from dataclasses import dataclass, field
import functools
import math
from pathlib import Path
from types import SimpleNamespace

from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField
from sim.modificateurs import BOURGS, FIEFS, ROYAUME, Pose, remplacer_les_poses
from sim.vassalite import DUS, HOMMES, _annees, _borne, _caractere, _raison, _ticks

_CHEMIN = Path(__file__).parents[1] / "data" / "ordres.toml"
NOBLESSE, VILLES, CLERGE = "noblesse", "villes", "clerge"
ORDRES = (NOBLESSE, VILLES, CLERGE)
FIDELE, MECONTENT, COLERE = "fidele", "mecontent", "colere"
ETATS = (FIDELE, MECONTENT, COLERE)
# D'où viennent les poses d'un ordre et d'un privilège : « ordre:<ordre>:<maison> », « privilege:<privilège>:<maison> ».
SOURCE, SOURCE_D_UN_PRIVILEGE = "ordre", "privilege"
LOIS = "lois"
_FACTEURS = (DUS, HOMMES, LOIS)
_CENT = 100

IMPOT, PEAGES, FOIRES, BATIMENTS, CONCORDE = "impot", "peages", "foires", "batiments", "concorde"
FAMINE, MONNAIE, BANQUEROUTE, GUERRE, DROIT, EGLISE = "famine", "monnaie", "banqueroute", "guerre", "droit", "eglise"
SANS_PAPE, EXCOMMUNIE = "sans_pape", "excommunie"
_RAISONS = {
    VILLES: {IMPOT: ("niveaux",), PEAGES: ("niveaux",), FOIRES: ("points", "au_plus"), BATIMENTS: ("points", "au_plus", "batiments"),
             CONCORDE: ("points",), FAMINE: ("points",), MONNAIE: ("points",), BANQUEROUTE: ("points",), GUERRE: ("points", "au_plus")},
    CLERGE: {IMPOT: ("niveaux",), DROIT: ("points",), BATIMENTS: ("points", "au_plus", "batiments"), EGLISE: ("points", "maison"),
             SANS_PAPE: ("points",), EXCOMMUNIE: ("points",)}}
_SEUILS = ("fidele", "mecontent", "colere", "poids_pour_s_opposer")
_REGLES_DES_PRIVILEGES = ("jours_entre_deux", "annees_avant_de_reprendre", "repris_points", "repris_annees")
_IA = ("loyaute_a_gagner", "dur", "loyaute_pour_reprendre", "annees_entre_deux_lois", "part_qui_refuserait")


class OrdreInvalide(ValueError):
    """Une donnée des ordres que le monde refuse, avec le champ qu'elle nomme."""


# --- Les données --------------------------------------------------------------------

@dataclass(frozen=True)
class Effets:
    """Ce qu'un ordre, un privilège ou une loi change tant qu'il tient : `modificateurs`, portée → {grandeur: valeur} ;
    `jauges`, ce qu'une jauge gagne ou perd par mois."""

    modificateurs: dict
    jauges: dict


@dataclass(frozen=True)
class Ordre:
    identifiant: str
    nom: str
    dit: str
    portee: str
    pese: str
    oppose: str
    tranquille: str
    etats: dict


@dataclass(frozen=True)
class Privilege:
    identifiant: str
    ordre: str
    nom: str
    dit: str
    icone: str
    loyaute: dict
    effets: Effets
    facteurs: dict


def nombre(valeur, ou, minimum=-math.inf):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur) or valeur < minimum:
        raise OrdreInvalide(f"{ou} : nombre fini attendu{'' if minimum == -math.inf else f', au moins {minimum}'}, reçu {valeur!r}")
    return valeur


def mot(valeur, ou):
    if not isinstance(valeur, str) or not valeur.strip():
        raise OrdreInvalide(f"{ou} : un mot attendu, reçu {valeur!r}")
    return valeur


def table(brute, ou, champs, facultatifs=()) -> dict:
    """La table, ses champs exacts."""
    if not isinstance(brute, dict) or not set(champs) <= set(brute) <= {*champs, *facultatifs}:
        raise OrdreInvalide(f"{ou} : champs {', '.join(champs)} attendus"
                            + (f", et au besoin {', '.join(facultatifs)}" if facultatifs else ""))
    return brute


def lire_les_effets(brute, ou, portee=None) -> Effets:
    """`modificateurs` et `jauges` d'une table ; `portee` : celle de tous ses taux, None quand la table les range par portée."""
    from sim import jauges, modificateurs
    grandeurs, regles = modificateurs.charger_donnees().grandeurs, jauges.charger_regles()
    taux, derives = brute.get("modificateurs", {}), brute.get("jauges", {})
    taux = {portee: taux} if portee is not None and taux else taux
    for ou_se_pose, par_grandeur in table(taux, f"{ou}.modificateurs", (), modificateurs.PORTEES).items():
        if not isinstance(par_grandeur, dict) or not par_grandeur:
            raise OrdreInvalide(f"{ou}.modificateurs.{ou_se_pose} : au moins un taux attendu")
        for grandeur, valeur in par_grandeur.items():
            if grandeur not in grandeurs or not grandeurs[grandeur].lue:
                raise OrdreInvalide(f"{ou}.modificateurs.{ou_se_pose} : grandeur {grandeur!r} que le moteur ne lit pas")
            if nombre(valeur, f"{ou}.modificateurs.{ou_se_pose}.{grandeur}") <= -1 or valeur == 0:
                raise OrdreInvalide(f"{ou}.modificateurs.{ou_se_pose}.{grandeur} : un taux non nul au-dessus de −100 % attendu")
    for jauge, ecart in table(derives, f"{ou}.jauges", (), tuple(regles.jauges)).items():
        nombre(ecart, f"{ou}.jauges.{jauge}")
    return Effets({p: dict(sorted(t.items())) for p, t in sorted(taux.items())}, dict(sorted(derives.items())))


def lire_la_loyaute(brute, ou) -> dict:
    """ordre → ce qu'il pense de ce privilège ou de cette loi."""
    for ordre, points in table(brute, f"{ou}.loyaute", (), ORDRES).items():
        nombre(points, f"{ou}.loyaute.{ordre}")
    return {ordre: brute[ordre] for ordre in ORDRES if brute.get(ordre)}


def lire_les_facteurs(brute, ou, noms) -> dict:
    """Ce que deviennent une part due ou un prix : des facteurs positifs."""
    return {nom: nombre(brute[nom], f"{ou}.{nom}", 0) for nom in noms if nom in brute}


def _lire_un_ordre(identifiant, brute) -> Ordre:
    ou = f"ordres.{identifiant}"
    table(brute, ou, ("nom", "dit", "portee", "pese", "oppose", "tranquille", *ETATS))
    if brute["portee"] not in (ROYAUME, BOURGS, FIEFS):
        raise OrdreInvalide(f"{ou}.portee : {ROYAUME}, {BOURGS} ou {FIEFS} attendu, reçu {brute['portee']!r}")
    etats = {}
    for etat in ETATS:
        lue = table(brute[etat], f"{ou}.{etat}", ("nom",), ("modificateurs", "jauges"))
        etats[etat] = SimpleNamespace(nom=mot(lue["nom"], f"{ou}.{etat}.nom"),
                                      effets=lire_les_effets(lue, f"{ou}.{etat}", brute["portee"]))
    return Ordre(identifiant, mot(brute["nom"], f"{ou}.nom"), mot(brute["dit"], f"{ou}.dit"), brute["portee"],
                 mot(brute["pese"], f"{ou}.pese"), mot(brute["oppose"], f"{ou}.oppose"), mot(brute["tranquille"], f"{ou}.tranquille"), etats)


def _lire_les_raisons(document) -> dict:
    from sim import batiments, monnaie, negoce
    des_niveaux = {IMPOT: monnaie.charger_regles().niveaux, PEAGES: negoce.charger_regles().niveaux}
    natures, lues = batiments.charger_types(), {}
    for ordre, regles in _RAISONS.items():
        brutes = table(document[ordre], f"raisons.{ordre}", tuple(regles))
        for regle, champs in regles.items():
            ou = f"raisons.{ordre}.{regle}"
            brute = table(brutes[regle], ou, ("nom", *champs))
            mot(brute["nom"], f"{ou}.nom")
            for champ in ("points", "au_plus"):
                if champ in champs:
                    nombre(brute[champ], f"{ou}.{champ}")
            for niveau, points in table(brute.get("niveaux", {}), f"{ou}.niveaux", tuple(des_niveaux[regle]) if "niveaux" in champs else ()).items():
                nombre(points, f"{ou}.niveaux.{niveau}")
            if inconnus := set(brute.get("batiments", ())) - set(natures):
                raise OrdreInvalide(f"{ou}.batiments : {', '.join(sorted(inconnus))} absents de data/batiments.toml")
        lues[ordre] = {regle: SimpleNamespace(**brutes[regle]) for regle in regles}
    return lues


def _lire_un_privilege(identifiant, brute) -> Privilege:
    ou = f"privileges.{identifiant}"
    table(brute, ou, ("ordre", "nom", "dit", "icone", "loyaute"), ("modificateurs", "jauges", *_FACTEURS))
    if brute["ordre"] not in ORDRES:
        raise OrdreInvalide(f"{ou}.ordre : {', '.join(ORDRES)} attendu, reçu {brute['ordre']!r}")
    loyaute = lire_la_loyaute(brute["loyaute"], ou)
    if loyaute.get(brute["ordre"], 0) <= 0:
        raise OrdreInvalide(f"{ou}.loyaute : un privilège plaît à l'ordre qui le reçoit")
    return Privilege(identifiant, brute["ordre"], mot(brute["nom"], f"{ou}.nom"), mot(brute["dit"], f"{ou}.dit"),
                     mot(brute["icone"], f"{ou}.icone"), loyaute, lire_les_effets(brute, ou), lire_les_facteurs(brute, ou, _FACTEURS))


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : champs exacts, nombres finis, seuils rangés, mots non vides."""
    from sim.famille import regles_de_la_famille
    table(document, "ordres", ("seuils", "poids", "ordres", "raisons", "prince", "regles_des_privileges", "privileges", "ia"))
    seuils = table(document["seuils"], "seuils", _SEUILS)
    for champ in _SEUILS:
        nombre(seuils[champ], f"seuils.{champ}")
    if not seuils["colere"] < seuils["mecontent"] < seuils["fidele"]:
        raise OrdreInvalide("seuils : colere, mecontent, fidele attendus dans cet ordre")
    poids = table(document["poids"], "poids", (CLERGE,))
    nombre(poids[CLERGE], f"poids.{CLERGE}", 0)
    traits = regles_de_la_famille()["traits"]
    prince = table(document["prince"], "prince", (VILLES, CLERGE))
    for ordre, points_des_traits in prince.items():
        for trait, points in table(points_des_traits, f"prince.{ordre}", (), tuple(traits)).items():
            nombre(points, f"prince.{ordre}.{trait}")
    des_privileges = table(document["regles_des_privileges"], "regles_des_privileges", _REGLES_DES_PRIVILEGES)
    for champ in _REGLES_DES_PRIVILEGES:
        nombre(des_privileges[champ], f"regles_des_privileges.{champ}")
    ia = table(document["ia"], "ia", _IA)
    if ia["dur"] not in traits:
        raise OrdreInvalide(f"ia.dur : un trait de data/famille.toml attendu, reçu {ia['dur']!r}")
    for champ in _IA:
        if champ != "dur":
            nombre(ia[champ], f"ia.{champ}")
    if not 0 < ia["part_qui_refuserait"] <= 1:
        raise OrdreInvalide(f"ia.part_qui_refuserait : une part de 0 à 1 attendue, reçu {ia['part_qui_refuserait']!r}")
    ordres = {o: _lire_un_ordre(o, brute) for o, brute in table(document["ordres"], "ordres", ORDRES).items()}
    raisons = _lire_les_raisons(table(document["raisons"], "raisons", tuple(_RAISONS)))
    privileges = {p: _lire_un_privilege(p, brute) for p, brute in document["privileges"].items()}
    if {p.ordre for p in privileges.values()} != set(ORDRES):
        raise OrdreInvalide("privileges : au moins un par ordre attendu")
    return SimpleNamespace(seuils=seuils, poids=poids, ordres={o: ordres[o] for o in ORDRES}, raisons=raisons, prince=prince,
                           des_privileges=des_privileges, privileges=privileges, ia=ia)


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    return lire_regles(lire_toml(_CHEMIN))


@functools.lru_cache(maxsize=None)
def _regles_des_comptes() -> tuple:
    from sim import monnaie, negoce
    return monnaie.charger_regles(), negoce.charger_regles()


# --- Ce que le monde garde ----------------------------------------------------------

@dataclass(frozen=True)
class Memoire(_NoBadSpatialField):
    """Ce qu'un ordre retient d'un geste de son prince : `points` au tick `debut`, puis de moins en moins jusqu'à `fin`.
    `nom` : ce que le joueur en lit."""

    ordre: str
    regle: str
    nom: str
    points: float
    debut: int
    fin: int

    def reste(self, tick) -> float:
        return self.points * (self.fin - tick) / (self.fin - self.debut) if tick < self.fin else 0.0

    def en_document(self) -> dict:
        return {"ordre": self.ordre, "regle": self.regle, "nom": self.nom, "points": self.points, "debut": self.debut, "fin": self.fin}


@dataclass
class Ordres:
    """`privileges` : maison → {privilège: tick où elle l'a accordé} ; `regles` : quand elle en a accordé ou repris un ;
    `memoires` : maison → ce que ses ordres retiennent ; `etats` : maison → {ordre: (état, depuis)}, jugé au milieu du mois.
    Chaque dictionnaire se remplace quand il change, jamais ne se mute : `vassalite.facteurs` s'y fie."""

    privileges: dict = field(default_factory=dict)
    regles: dict = field(default_factory=dict)
    memoires: dict = field(default_factory=dict)
    etats: dict = field(default_factory=dict)

    def en_document(self) -> dict:
        """Ce qui s'est passé ; {} tant que chaque ordre est tranquille et que nul n'a de privilège."""
        document = {"privileges": {m: dict(sorted(p.items())) for m, p in sorted(self.privileges.items())},
                    "regles": dict(sorted(self.regles.items())),
                    "memoires": {m: [s.en_document() for s in lus] for m, lus in sorted(self.memoires.items())},
                    "etats": {m: {o: list(e) for o, e in lus.items()} for m, lus in sorted(self.etats.items())}}
        return {cle: valeur for cle, valeur in document.items() if valeur}


def installer(monde) -> None:
    monde.ordres = Ordres()


def ordres_de(monde) -> Ordres | None:
    """L'état des ordres ; None dans un monde construit à la main, où nul ordre ne dit rien."""
    return getattr(monde, "ordres", None)


def privileges_de(monde, maison) -> dict:
    """privilège → le tick où cette maison l'a accordé."""
    etat = ordres_de(monde)
    return {} if etat is None else etat.privileges.get(maison, {})


def facteur(monde, maison, cle) -> float:
    """Ce que ses privilèges font d'une part due (`DUS`, `HOMMES`) ou du prix d'une loi (`LOIS`)."""
    regles = charger_regles().privileges
    return math.prod(regles[p].facteurs.get(cle, 1) for p in privileges_de(monde, maison))


# --- La loyauté -------------------------------------------------------------------------

def poids(lecture, maison) -> dict:
    """ordre → la part du pays qu'il tient : les gens des vassaux pour la noblesse, l'argent des bourgs pour les villes, une
    part fixe pour le clergé. Un ordre que le pays n'a pas n'y est pas."""
    lus = {}
    if lecture.vassaux(maison):
        lus[NOBLESSE] = 1 - lecture.propres(maison) / max(1, lecture.habitants(maison))
    (dans_les_bourgs, en_tout), bourgs = lecture.argent(maison), lecture.bourgs(maison)
    if bourgs:
        lus[VILLES] = dans_les_bourgs / en_tout if en_tout > 0 else 0.0
    if lecture.cellules(maison):
        lus[CLERGE] = charger_regles().poids[CLERGE]
    return lus


def raisons_communes(lecture, maison, ordre) -> tuple:
    """Ce que tout un ordre pense des privilèges, des lois, du conseil et des gestes de ce prince."""
    from sim import gages, lois
    regles, etat = charger_regles(), ordres_de(lecture.monde)
    if etat is None:
        return ()
    lues = [_raison(f"{SOURCE_D_UN_PRIVILEGE}:{p}", regles.privileges[p].nom, regles.privileges[p].loyaute[ordre])
            for p in regles.privileges if p in privileges_de(lecture.monde, maison) and ordre in regles.privileges[p].loyaute]
    lues += lois.raisons(lecture.monde, maison, ordre)
    lues += gages.raisons(lecture.monde, maison, ordre)
    lues += [_raison(s.regle, s.nom, s.reste(lecture.tick), s.fin) for s in etat.memoires.get(maison, ()) if s.ordre == ordre]
    return tuple(r for r in lues if r["points"])


def _raisons_de_la_noblesse(lecture, maison) -> tuple:
    """L'humeur de ses vassaux, raison par raison : chacun compte pour ses habitants."""
    vassaux = {v: max(1, lecture.habitants(v)) for v in lecture.vassaux(maison)}
    total, lues = sum(vassaux.values()), {}
    for vassal, gens in vassaux.items():
        for raison in lecture.raisons_du_vassal(vassal):
            nom, parts = lues.setdefault(raison["regle"], (raison["nom"], []))
            parts.append(raison["points"] * gens)
    return tuple(_raison(regle, nom, math.fsum(parts) / total) for regle, (nom, parts) in lues.items())


def _annees_de_guerre(lecture, maison) -> int:
    return max((_annees(lecture.tick - max(0, g.debut)) for g in lecture.guerres(maison)), default=0)


def _part_affamee(lecture, maison) -> float:
    """La part des habitants de ses bourgs qui ont connu la famine dans l'année."""
    gens = [(lecture.monde.cells[cid].lieux[0].population, (cid, 0) in lecture.affames) for cid in lecture.bourgs(maison)]
    return sum(n for n, faim in gens if faim) / max(1, sum(n for n, _faim in gens))


def _raisons_des_villes(lecture, maison) -> tuple:
    from sim import dette, monnaie, negoce
    monde, regles, (comptes, du_negoce) = lecture.monde, charger_regles().raisons[VILLES], _regles_des_comptes()
    des_dettes, jauges = dette.charger_regles(), lecture.ecarts_des_jauges(maison)
    return ((IMPOT, regles[IMPOT].niveaux[monnaie.niveau_d_impot(monde, maison, comptes).id]),
            (PEAGES, regles[PEAGES].niveaux[negoce.niveau_du_peage(monde, maison, du_negoce).id]),
            (FOIRES, _borne(regles[FOIRES], len(negoce.foires_du_pays(lecture, maison, du_negoce)))),
            (BATIMENTS, _borne(regles[BATIMENTS], sum(lecture.batis[maison, nature] for nature in regles[BATIMENTS].batiments))),
            (CONCORDE, regles[CONCORDE].points * jauges["concorde"]),
            (FAMINE, regles[FAMINE].points * _part_affamee(lecture, maison)),
            (MONNAIE, regles[MONNAIE].points * dette.monnaie_affaiblie(monde, maison, des_dettes)),
            (BANQUEROUTE, regles[BANQUEROUTE].points * (dette.fin_de_la_banqueroute(monde, maison, des_dettes) is not None)),
            (GUERRE, _borne(regles[GUERRE], _annees_de_guerre(lecture, maison))))


def _raisons_du_clerge(lecture, maison) -> tuple:
    from sim import monnaie, papes
    monde, regles, (comptes, _du_negoce) = lecture.monde, charger_regles().raisons[CLERGE], _regles_des_comptes()
    return ((IMPOT, regles[IMPOT].niveaux[monnaie.niveau_d_impot(monde, maison, comptes).id]),
            (DROIT, regles[DROIT].points * lecture.ecarts_des_jauges(maison)["droit"]),
            (BATIMENTS, _borne(regles[BATIMENTS], sum(lecture.batis[maison, nature] for nature in regles[BATIMENTS].batiments))),
            (EGLISE, regles[EGLISE].points * (regles[EGLISE].maison in lecture.ennemis(maison))),
            (SANS_PAPE, regles[SANS_PAPE].points * (papes.obedience_de(monde, maison) == papes.NEUTRE)),
            (EXCOMMUNIE, regles[EXCOMMUNIE].points * papes.est_excommunie(monde, maison)))


def raisons(lecture, maison, ordre) -> tuple:
    """Ce que cet ordre pense de son prince, raison par raison : `{regle, nom, points, fin}`, comme `Lecture.raisons`. Leur
    somme est sa loyauté."""
    if ordre == NOBLESSE:
        return _raisons_de_la_noblesse(lecture, maison)
    regles = charger_regles()
    lues = _raisons_des_villes(lecture, maison) if ordre == VILLES else _raisons_du_clerge(lecture, maison)
    return (*(_raison(regle, regles.raisons[ordre][regle].nom, points) for regle, points in lues if points),
            *_caractere(lecture.monde, maison, "prince", "Votre caractère", regles.prince[ordre]),
            *raisons_communes(lecture, maison, ordre))


def etat_de(loyaute) -> str | None:
    """Ce que cette loyauté fait d'un ordre ; None quand il est tranquille, ou absent."""
    seuils = charger_regles().seuils
    if loyaute is None or seuils["mecontent"] < loyaute < seuils["fidele"]:
        return None
    return FIDELE if loyaute >= seuils["fidele"] else COLERE if loyaute <= seuils["colere"] else MECONTENT


def qui_s_oppose(lecture, maison, loyaute) -> str | None:
    """Le premier ordre qui empêche ce geste : il lui déplaît, il est mécontent, et il tient assez du pays."""
    seuils, tenus = charger_regles().seuils, lecture.poids_des_ordres(maison)
    return next((ordre for ordre in ORDRES if loyaute.get(ordre, 0) < 0 and tenus.get(ordre, 0) >= seuils["poids_pour_s_opposer"]
                 and lecture.loyaute(maison, ordre) <= seuils["mecontent"]), None)


# --- Le mois ----------------------------------------------------------------------------

def _poses(maison, etats) -> list:
    """Les poses que l'état de ses ordres donne à ce pays."""
    ordres = charger_regles().ordres
    return [Pose(f"ordre-{ordre}-{etat}", ordres[ordre].etats[etat].nom, grandeur, valeur, f"{SOURCE}:{ordre}:{maison}",
                 (portee, maison), depuis, None)
            for ordre, (etat, depuis) in etats.items()
            for portee, taux in ordres[ordre].etats[etat].effets.modificateurs.items() for grandeur, valeur in taux.items()]


def juger(lecture) -> None:
    """Au milieu du mois : l'état de chaque ordre de chaque pays, et les modificateurs qui en sortent."""
    monde, ordres = lecture.monde, ordres_de(lecture.monde)
    if ordres is None:
        return
    gardees = {m: restent for m, lues in ordres.memoires.items() if (restent := tuple(s for s in lues if s.fin > lecture.tick))}
    if gardees != ordres.memoires:
        ordres.memoires = gardees
    etats = {}
    for maison in lecture.pays:
        anciens, lus = ordres.etats.get(maison, {}), {}
        for ordre in lecture.poids_des_ordres(maison):
            etat = etat_de(lecture.loyaute(maison, ordre))
            if etat is not None:
                ancien = anciens.get(ordre)
                lus[ordre] = ancien if ancien is not None and ancien[0] == etat else (etat, lecture.tick)
        if lus:
            etats[maison] = lus
    if etats != ordres.etats:
        ordres.etats = etats
        remplacer_les_poses(monde, (f"{SOURCE}:",), [pose for maison, lus in etats.items() for pose in _poses(maison, lus)])


def derives_du_mois(monde, maison) -> dict:
    """jauge → ce que l'état de ses ordres et leurs privilèges y ajoutent chaque mois."""
    etat, regles = ordres_de(monde), charger_regles()
    if etat is None:
        return {}
    effets = [regles.ordres[ordre].etats[lu].effets for ordre, (lu, _depuis) in etat.etats.get(maison, {}).items()]
    effets += [regles.privileges[p].effets for p in privileges_de(monde, maison)]
    return sommer(e.jauges for e in effets)


def sommer(tables) -> dict:
    """clé → la somme de ce que chaque table en dit."""
    lues = {}
    for une in tables:
        for cle, valeur in une.items():
            lues.setdefault(cle, []).append(valeur)
    return {cle: math.fsum(valeurs) for cle, valeurs in sorted(lues.items())}


# --- Les souvenirs et les privilèges ------------------------------------------------------

def retenir(monde, maison, ordre, regle, nom, points, annees) -> None:
    """L'ordre se souviendra de ce geste ; le même geste refait s'ajoute à ce qui en restait."""
    from sim.constants import CALENDAR_DAYS_PER_YEAR
    etat, tick = ordres_de(monde), monde.ticks_ecoules
    lues = etat.memoires.get(maison, ())
    ancien = math.fsum(s.reste(tick) for s in lues if (s.ordre, s.regle) == (ordre, regle))
    neuf = Memoire(ordre, regle, nom, max(-_CENT, min(_CENT, points + ancien)), tick, tick + _ticks(annees * CALENDAR_DAYS_PER_YEAR))
    etat.memoires = {**etat.memoires, maison: (*(s for s in lues if (s.ordre, s.regle) != (ordre, regle)), neuf)}


def _refus_trop_tot(lecture, depuis, jours, pourquoi) -> str | None:
    from sim.constants import TICK_DURATION_DAYS
    from sim.diplomatie import _dans
    reste = 0 if depuis is None else (depuis + _ticks(jours) - lecture.tick) * TICK_DURATION_DAYS
    return f"trop tôt : {pourquoi}, encore {_dans(reste)}" if reste > 0 else None


def verifier_un_privilege(lecture, maison, privilege, accorde) -> str | None:
    """Pourquoi `maison` ne peut pas accorder ce privilège à un ordre de son pays, ou le lui reprendre, ou None."""
    from sim.constants import CALENDAR_DAYS_PER_YEAR
    from sim.negoce import refus_de_prince
    regles, etat, refus = charger_regles(), ordres_de(lecture.monde), refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if etat is None:
        return "ce monde n'a pas d'ordres"
    if not isinstance(privilege, str) or privilege not in regles.privileges:
        return f"privilège inconnu : {', '.join(regles.privileges)} attendu, reçu {privilege!r}"
    voulu, tenus = regles.privileges[privilege], privileges_de(lecture.monde, maison)
    if voulu.ordre not in lecture.poids_des_ordres(maison):
        return "vous n'avez pas de vassal" if voulu.ordre == NOBLESSE else "votre pays n'a pas de bourg"
    if accorde == (privilege in tenus):
        return "ce privilège est déjà accordé" if accorde else "ce privilège n'est pas accordé"
    if not accorde:
        annees = regles.des_privileges["annees_avant_de_reprendre"]
        refus = _refus_trop_tot(lecture, tenus[privilege], annees * CALENDAR_DAYS_PER_YEAR, "il se garde quelques années")
    return refus or _refus_trop_tot(lecture, etat.regles.get(maison), regles.des_privileges["jours_entre_deux"], "un seul par an")


def accorder(monde, maison, privilege, accorde) -> None:
    """Accorde ce privilège, et ses taux se posent ; ou le reprend, et l'ordre s'en souvient."""
    from sim.modificateurs import poses_d_un_choix, retirer
    regles, etat, tick = charger_regles(), ordres_de(monde), monde.ticks_ecoules
    voulu, source = regles.privileges[privilege], f"{SOURCE_D_UN_PRIVILEGE}:{privilege}:{maison}"
    tenus = {p: t for p, t in privileges_de(monde, maison).items() if p != privilege}
    if accorde:
        tenus[privilege] = tick
        poses_d_un_choix(monde, f"privilege-{privilege}", voulu.nom, source, maison, voulu.effets.modificateurs)
    else:
        retirer(monde, source)
        retenir(monde, maison, voulu.ordre, f"repris:{privilege}", f"Repris : {voulu.nom}",
                regles.des_privileges["repris_points"], regles.des_privileges["repris_annees"])
    autres = {m: lus for m, lus in etat.privileges.items() if m != maison}
    etat.privileges = {**autres, maison: tenus} if tenus else autres
    etat.regles = {**etat.regles, maison: tick}


def compter_les_batiments(monde, tenants) -> Counter:
    """`(pays, nature)` → les provinces du pays où ce bâtiment est achevé."""
    return Counter((tenants[b.cell_id], b.nature) for b in monde.batiments_de_province if not b.en_chantier and b.cell_id in tenants)
