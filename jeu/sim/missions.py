"""Les missions d'un pays : ce qu'elles demandent au monde, où il en est, et ce qu'elles donnent.

Un arbre écrit à la main par pays (`data/missions.toml`). Chaque mission mesure un état du monde ; ses buts atteints et
celles d'avant elle accomplies, la tête du pays la dépose (`accomplir_mission`), le joueur depuis sa page et l'IA par le
même chemin. Elle donne alors des points de jauge, des modificateurs datés sur des provinces et des droits sur des terres,
jamais une pièce, un kilo ni un homme. `World.missions` garde le jour de chacune ; un pays sans arbre n'en a pas.
"""
from dataclasses import dataclass
import functools
import math
from pathlib import Path

import sim.constants as _constantes
from sim import modificateurs as _modificateurs
from sim.lecture_toml import lire_toml
from sim.phrases import enumerer

_CHEMIN = Path(__file__).parents[1] / "data" / "missions.toml"
SOURCE = "mission"
# La page servie de l'arbre (sim.missions_servies).
PAGE = "missions"
ACCOMPLIE, PRETE, OUVERTE, FERMEE = "accomplie", "prete", "ouverte", "fermee"
# Les droits qu'une mission donne se lisent comme ceux de l'histoire : une revendication sur une terre.
_REVENDICATION = "revendication"
_POUR_CENT = 100

# Ce qu'un but nomme en plus de sa sorte : les champs obligatoires, puis les autres.
_BUTS = {
    "tenir": (("terres",), ("au_moins", "lieux")),
    "vassal": (("maison",), ("terre",)),
    "opinion": (("maison", "au_moins"), ()),
    "foire": (("terre",), ()),
    "sans_dette": ((), ()),
    "titre": (("titre",), ()),
    **{quoi: (("au_moins",), ()) for quoi in (
        "provinces", "habitants", "tresor", "peages", "foires", "allies", "fideles", "batiments", "specialites", "ameliorations",
        "lois", "renom", "concorde", "droit", "clerge", "estime_de_l_empereur")},
}


class MissionInvalide(ValueError):
    """Une donnée des missions que le monde refuse, avec ce qu'elle nomme."""


@dataclass(frozen=True)
class But:
    quoi: str
    maison: str | None = None
    terres: tuple = ()
    lieux: str | None = None
    au_moins: float | None = None
    titre: str | None = None


@dataclass(frozen=True)
class Mission:
    id: str
    nom: str
    dit: str
    icone: str
    colonne: int
    ligne: int
    apres: tuple
    buts: tuple
    jauges: dict
    points: dict
    modificateurs: tuple
    ou: tuple
    droits: tuple
    source: str | None = None


# --- Les données -----------------------------------------------------------------------------

def _refuser(ou, attendu, recu):
    raise MissionInvalide(f"missions.{ou} : {attendu} attendu ; reçu {recu!r}")


def _terres(brute, ou, vide=False) -> tuple:
    if not isinstance(brute, list) or (not brute and not vide) or any(type(cid) is not int for cid in brute):
        _refuser(ou, "une liste de cell_id", brute)
    return tuple(brute)


def _lire_but(brute, ou) -> But:
    if not isinstance(brute, dict) or brute.get("quoi") not in _BUTS:
        _refuser(ou, f"un but parmi {', '.join(sorted(_BUTS))}", brute)
    voulus, permis = _BUTS[brute["quoi"]]
    champs = set(brute) - {"quoi"}
    if not set(voulus) <= champs or champs - set(voulus) - set(permis):
        _refuser(ou, f"{brute['quoi']} avec {', '.join(voulus) or 'rien'}", brute)
    seuil = brute.get("au_moins")
    if seuil is not None and (isinstance(seuil, bool) or not isinstance(seuil, (int, float)) or not math.isfinite(seuil)):
        _refuser(ou, "un seuil", seuil)
    if brute.get("lieux") not in (None, "tous"):
        _refuser(ou, "lieux = \"tous\"", brute.get("lieux"))
    from sim.empire import DEMANDES
    if brute.get("titre") not in (None, *DEMANDES):
        _refuser(ou, f"un titre parmi {', '.join(DEMANDES)}", brute.get("titre"))
    terres = _terres(brute["terres"], ou) if "terres" in brute else (brute["terre"],) if "terre" in brute else ()
    return But(brute["quoi"], brute.get("maison"), terres, brute.get("lieux"), seuil, brute.get("titre"))


def _lire_mission(brute, regles, donnees) -> Mission:
    if not isinstance(brute, dict) or not isinstance(brute.get("id"), str) or not brute["id"]:
        _refuser("arbres.missions", "une mission et son id", brute)
    ou = brute["id"]
    inconnus = set(brute) - {"id", "nom", "dit", "icone", "colonne", "ligne", "apres", "buts", "recompense", "source"}
    if inconnus:
        _refuser(ou, "les champs d'une mission", sorted(inconnus))
    for champ in ("nom", "dit", "icone"):
        if not isinstance(brute.get(champ), str) or not brute[champ].strip():
            _refuser(f"{ou}.{champ}", "un texte", brute.get(champ))
    for champ in ("colonne", "ligne"):
        if type(brute.get(champ)) is not int or brute[champ] < 0:
            _refuser(f"{ou}.{champ}", "un entier d'au moins 0", brute.get(champ))
    buts = brute.get("buts")
    if not isinstance(buts, list) or not buts:
        _refuser(f"{ou}.buts", "au moins un but", buts)
    recompense = brute.get("recompense") or {}
    if not isinstance(recompense, dict) or set(recompense) - {"jauges", "points", "modificateurs", "ou", "droits"}:
        _refuser(f"{ou}.recompense", "jauges, points, modificateurs, ou, droits", recompense)
    donne = {}
    for champ, connus in (("jauges", regles.jauges), ("points", regles.points)):
        donne[champ] = recompense.get(champ) or {}
        if set(donne[champ]) - set(connus) or any(isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0 for v in donne[champ].values()):
            _refuser(f"{ou}.recompense.{champ}", f"des gains parmi {', '.join(connus)}", donne[champ])
    poses = recompense.get("modificateurs") or []
    for nom in poses:
        definition = donnees.definitions.get(nom)
        if definition is None or definition.portee != "cellule":
            _refuser(f"{ou}.recompense.modificateurs", "un modificateur de cellule", nom)
    ici = recompense.get("ou") or []
    if ici and not poses:
        _refuser(f"{ou}.recompense.ou", "un modificateur à y poser", ici)
    return Mission(ou, brute["nom"], brute["dit"], brute["icone"], brute["colonne"], brute["ligne"],
                   tuple(brute.get("apres") or ()), tuple(_lire_but(b, f"{ou}.buts") for b in buts), dict(donne["jauges"]), dict(donne["points"]), tuple(poses),
                   _terres(ici, f"{ou}.recompense.ou", vide=True), _terres(recompense.get("droits") or [], f"{ou}.recompense.droits", vide=True),
                   brute.get("source"))


def lire_arbres(document, regles=None, donnees=None) -> dict:
    """maison → id → `Mission`, dans l'ordre des données : chacune à sa place, sous toutes celles qu'elle attend, donc sans cercle."""
    from sim.jauges import charger_regles
    regles = charger_regles() if regles is None else regles
    donnees = _modificateurs.charger_donnees() if donnees is None else donnees
    arbres = {}
    for brut in document.get("arbres") or []:
        maison = brut.get("maison") if isinstance(brut, dict) else None
        if not isinstance(maison, str) or maison in arbres or not isinstance(brut.get("missions"), list) or not brut["missions"]:
            _refuser("arbres", "une maison, une fois, et ses missions", brut)
        missions, places = {}, set()
        for brute in brut["missions"]:
            mission = _lire_mission(brute, regles, donnees)
            if mission.id in missions or (mission.colonne, mission.ligne) in places:
                _refuser(mission.id, "un id et une place à elle", (mission.colonne, mission.ligne))
            missions[mission.id] = mission
            places.add((mission.colonne, mission.ligne))
        for mission in missions.values():
            if any(avant not in missions or missions[avant].ligne >= mission.ligne for avant in mission.apres):
                _refuser(f"{mission.id}.apres", "des missions de l'arbre, sur une ligne au-dessus", mission.apres)
            # Le trait d'une mission descend par sa colonne jusqu'à la ligne d'au-dessus de celle qui la suit.
            if any((missions[avant].colonne, ligne) in places for avant in mission.apres
                   for ligne in range(missions[avant].ligne + 1, mission.ligne)):
                _refuser(f"{mission.id}.apres", "des missions qu'aucune autre ne sépare d'elle", mission.apres)
        arbres[maison] = missions
    if not arbres:
        _refuser("arbres", "au moins un arbre", document)
    return arbres


@functools.lru_cache(maxsize=None)
def charger_arbres() -> dict:
    return lire_arbres(lire_toml(_CHEMIN))


def missions_de(maison) -> dict:
    """id → `Mission` du pays que mène cette maison ; vide quand il n'a pas d'arbre."""
    return charger_arbres().get(maison, {})


# --- Où en est le pays ----------------------------------------------------------------

def _au_pays(lecture, maison) -> list:
    return sorted(cid for cid, pays in lecture.tenants.items() if pays == maison and cid in lecture.monde.cells)


def mesurer(lecture, maison, but) -> tuple:
    """`(ce que le pays a, ce qu'il faut)` pour ce but ; atteint quand le premier rejoint le second."""
    from sim import jauges, monnaie, negoce
    monde, quoi = lecture.monde, but.quoi
    if quoi == "tenir":
        if but.lieux == "tous":
            lieux = [lieu for cid in but.terres if cid in monde.cells for lieu in monde.cells[cid].lieux]
            return sum(lieu.maitre is not None and lecture.tete(lieu.maitre) == maison for lieu in lieux), len(lieux)
        return sum(lecture.tenants.get(cid) == maison for cid in but.terres), len(but.terres) if but.au_moins is None else but.au_moins
    if quoi == "vassal":
        # Elle prête l'hommage à ce pays, de près ou de loin ; ou il n'y a plus d'hommage à demander, il tient sa terre.
        return int(but.maison in lecture.par_id and maison in lecture.chaine(but.maison)[1:]
                   or any(lecture.tenants.get(cid) == maison for cid in but.terres)), 1
    if quoi == "opinion":
        connue = but.maison in lecture.par_id
        return (lecture.opinion(but.maison, maison) if connue else 0), but.au_moins
    if quoi == "foire":
        return sum(cid in negoce.foires_du_pays(lecture, maison, negoce.charger_regles()) for cid in but.terres), 1
    if quoi == "sans_dette":
        from sim.dette import prets_de
        return int(not prets_de(monde, maison)), 1
    if quoi in ("renom", "concorde", "droit"):
        return jauges.etat(monde, maison, jauges.charger_regles())[quoi], but.au_moins
    if quoi == "tresor":
        return monnaie.tresor_de(monde, maison) if monnaie.monnaie_de(monde) is not None else 0, but.au_moins
    if quoi == "peages":
        return negoce.recettes_du_mois(monde, maison), but.au_moins
    if quoi == "foires":
        return len(negoce.foires_du_pays(lecture, maison, negoce.charger_regles())), but.au_moins
    if quoi == "allies":
        return len(lecture.allies(maison)), but.au_moins
    if quoi == "fideles":
        from sim.vassalite import part_des_fideles
        return _POUR_CENT * part_des_fideles(lecture, maison), but.au_moins
    if quoi == "lois":
        from sim.lois import donnees_par
        return len(donnees_par(monde, maison)), but.au_moins
    if quoi == "clerge":
        from sim.ordres import CLERGE
        return lecture.loyaute(maison, CLERGE), but.au_moins
    if quoi in ("titre", "estime_de_l_empereur"):
        from sim import empire
        if quoi == "titre":
            return int(empire.degre(monde, maison) >= empire.charger_regles().titres[but.titre].degre), 1
        # Un trône vide n'estime personne, et qui le tient n'a plus personne à gagner.
        empereur = empire.empereur_de(monde)
        return but.au_moins if empereur == maison else lecture.opinion(empereur, maison) if empereur in lecture.par_id else 0, but.au_moins
    if quoi == "habitants":
        return lecture.habitants(maison), but.au_moins
    provinces = _au_pays(lecture, maison)
    if quoi == "provinces":
        return len(provinces), but.au_moins
    if quoi == "ameliorations":
        return sum(jauges.niveau_de_province(monde, cid) for cid in provinces), but.au_moins
    from sim import batiments
    acheves = [b for b in getattr(monde, "batiments_de_province", ()) if not b.en_chantier and b.cell_id in set(provinces)]
    if quoi == "batiments":
        return len(acheves), but.au_moins
    types = batiments.charger_types()
    return sum(b.nature in types and types[b.nature].courant is not None for b in acheves), but.au_moins  # specialites


def _prises(monde, maison) -> dict:
    return getattr(monde, "missions", {}).get(maison, {})


def etat_de(lecture, maison, mission) -> str:
    """Prise, prête à prendre, ouverte, ou fermée tant que celles d'avant elle ne sont pas accomplies."""
    prises = _prises(lecture.monde, maison)
    if mission.id in prises:
        return ACCOMPLIE
    if not set(mission.apres) <= set(prises):
        return FERMEE
    return PRETE if all(a >= voulu for a, voulu in (mesurer(lecture, maison, b) for b in mission.buts)) else OUVERTE


def pretes(lecture, maison) -> list:
    """Les missions que cette maison peut prendre aujourd'hui, dans l'ordre de l'arbre."""
    prises = _prises(lecture.monde, maison)
    return [m for m in missions_de(maison).values() if m.id not in prises and etat_de(lecture, maison, m) == PRETE]


# --- Le geste ------------------------------------------------------------------------------

def verifier(lecture, maison, identifiant) -> str | None:
    """La raison du refus d'une mission déposée, ou None."""
    if not isinstance(maison, str) or maison not in lecture.par_id:
        return f"maison inconnue ou mal formée : {maison!r}"
    mission = missions_de(maison).get(identifiant) if isinstance(identifiant, str) else None
    if mission is None:
        return "votre pays n'a pas cette mission"
    if lecture.tete(maison) != maison:
        return "c'est le droit du prince du pays"
    etat = etat_de(lecture, maison, mission)
    if etat == ACCOMPLIE:
        return "cette mission est déjà accomplie"
    if etat == FERMEE:
        prises, missions = _prises(lecture.monde, maison), missions_de(maison)
        return "il faut d'abord " + enumerer([f"« {missions[avant].nom} »" for avant in mission.apres if avant not in prises])
    return None if etat == PRETE else "ses buts ne sont pas encore atteints"


def accomplir(monde, maison, identifiant) -> bool:
    """La mission est prise et donne ce qu'elle promet, si ses buts tiennent encore ce jour. Rend vrai si elle l'est."""
    from sim import jauges
    from sim.diplomatie import Lecture
    from sim.raisons import Raison, Revendication
    lecture = Lecture(monde)
    mission = missions_de(maison).get(identifiant)
    if mission is None or lecture.tete(maison) != maison or etat_de(lecture, maison, mission) != PRETE:
        return False
    monde.missions = {**monde.missions, maison: {**_prises(monde, maison), mission.id: monde.ticks_ecoules}}
    regles = jauges.charger_regles()
    if mission.points:
        jauges.recevoir_des_points(monde, maison, mission.points, regles)
    if mission.jauges:
        jauges.deplacer_les_jauges(monde, maison, mission.jauges, regles)
    for cid in mission.ou or _au_pays(lecture, maison):
        for nom in mission.modificateurs:
            _modificateurs.poser(monde, nom, f"{SOURCE}:{mission.id}-{cid}", {"cellule": cid})
    deja = {(r.maison, r.raison.cell_id) for r in monde.revendications}
    annee = _constantes.date_de_tick(monde.ticks_ecoules)["annee"]
    for cid in mission.droits:
        maitre = monde.cells[cid].lieux[0].maitre if cid in monde.cells else None
        cible = None if maitre is None else lecture.tete(maitre)
        if cible in (None, maison) or (maison, cid) in deja:
            continue
        raison = Raison(_REVENDICATION, f"{mission.nom} : le pays y a gagné un droit.", mission.nom, annee, SOURCE, cid)
        monde.revendications = (*monde.revendications, Revendication(maison, cible, raison))
    return True
