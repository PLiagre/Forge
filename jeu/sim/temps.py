"""La saison d'une terre et le temps qu'il y fait, tels qu'on les lit : une vue dérivée, qui n'agit sur rien.

La saison est celle du calendrier (`champ.saison_du_jour`), et ce qu'elle fait à la récolte est le facteur du moteur
(`constants.facteur_saison`). La température suit la durée du jour de la terre avec quelques semaines de retard. Le
ciel se tire par épisodes de quelques jours, d'un hasard à lui (la graine du monde, la cellule, l'épisode) : lire le
temps ne décale aucun tirage du monde, et le même jour rend toujours le même ciel.

Les chiffres sont ceux de `data/temps.toml` (niveau 2).
"""
import calendar
from dataclasses import dataclass
import functools
import math
from pathlib import Path
import random
import tomllib
from types import SimpleNamespace

import sim.constants as _constantes
from sim.champ import RELIEFS, SAISONS, saison_du_jour

_CHEMIN = Path(__file__).parents[1] / "data" / "temps.toml"
SOLEIL, ECLAIRCIES, COUVERT, BROUILLARD, VENT = "soleil", "eclaircies", "couvert", "brouillard", "vent"
PLUIE, ORAGE, NEIGE, GEL, CHALEUR = "pluie", "orage", "neige", "gel", "chaleur"
# Les ciels d'un épisode sec, dans l'ordre où le tirage les parcourt.
SECS = (SOLEIL, ECLAIRCIES, COUVERT, BROUILLARD, VENT)
CIELS = (*SECS, PLUIE, ORAGE, NEIGE, GEL, CHALEUR)
_CLAIRS = (SOLEIL, ECLAIRCIES)
_VOILES = (COUVERT, BROUILLARD)
_M_PAR_KM = 1000.0
_DEUX = 2
# La durée du jour passe par un cosinus : on l'arrondit, puis tout ce qu'on en tire, pour que chaque machine lise le même degré.
_DECIMALES_DU_CALCUL = 6
_DECIMALES_DE_LA_RECOLTE = 3
_DECIMALES_DU_JOUR = 1


class TempsInvalide(ValueError):
    """Une donnée du temps qu'il fait que le monde refuse, avec le champ qu'elle nomme."""


@dataclass(frozen=True)
class Temps:
    """Le temps d'un jour : la saison, le ciel de l'épisode et la température du jour, en degrés entiers."""

    saison: str
    ciel: str
    temperature_c: int


# ---------- Les données ----------

def _nombre(table, cle, ou, bas=-math.inf, haut=math.inf):
    valeur = table.get(cle) if isinstance(table, dict) else None
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur) or not bas <= valeur <= haut:
        raise TempsInvalide(f"{ou}.{cle} : un nombre de {bas} à {haut} attendu ; reçu {valeur!r}")
    return valeur


def _noms(table, cles, ou):
    if not isinstance(table, dict) or set(table) != set(cles):
        raise TempsInvalide(f"{ou} : {', '.join(cles)} attendus")
    for cle in cles:
        if not isinstance(table[cle], str) or not table[cle].strip():
            raise TempsInvalide(f"{ou}.{cle} : un nom attendu")


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : tout ciel et toute saison ont un nom, tout relief sa correction, et un épisode au moins un jour."""
    for cle in ("saisons", "ciels", "episodes", "temperature", "pluie", "sec"):
        if not isinstance(document.get(cle), dict):
            raise TempsInvalide(f"temps.toml : table {cle} absente")
    _noms(document["saisons"], SAISONS, "saisons")
    _noms(document["ciels"], CIELS, "ciels")
    episodes, temperature, pluie, sec = document["episodes"], document["temperature"], document["pluie"], document["sec"]
    coupe = episodes.get("coupe_jours")
    if not isinstance(coupe, list) or len(coupe) != _DEUX or not all(type(j) is int for j in (*coupe, episodes.get("bloc_jours"))) \
            or not 1 <= coupe[0] <= coupe[1] < episodes["bloc_jours"]:
        raise TempsInvalide(f"episodes : 1 ≤ coupe_jours[0] ≤ coupe_jours[1] < bloc_jours, en jours entiers, attendu ; reçu {episodes!r}")
    if type(temperature.get("retard_jours")) is not int or not 0 <= temperature["retard_jours"] < _constantes.CALENDAR_DAYS_PER_YEAR:
        raise TempsInvalide(f"temperature.retard_jours : des jours entiers dans l'année attendus ; reçu {temperature.get('retard_jours')!r}")
    points = temperature.get("moyenne")
    if not isinstance(points, list) or len(points) < _DEUX or any(len(point) != _DEUX for point in points) \
            or [h for h, _c in points] != sorted({h for h, _c in points}):
        raise TempsInvalide(f"temperature.moyenne : des couples (heures, degrés) aux heures croissantes attendus ; reçu {points!r}")
    for cle in ("amplitude_mer", "amplitude_terre", "ecart"):
        _nombre(temperature, cle, "temperature", bas=0)
    if _nombre(temperature, "loin_de_la_mer_km", "temperature", bas=0) == 0:
        raise TempsInvalide("temperature.loin_de_la_mer_km : une distance au-dessus de 0 attendue")
    for relief in RELIEFS:
        _nombre(temperature.get("relief"), relief, "temperature.relief")
    if _nombre(pluie, "mm_par_jour", "pluie", bas=0) == 0 or _nombre(sec, "mm_d_un_ciel_couvert", "sec", bas=0) == 0:
        raise TempsInvalide("pluie.mm_par_jour et sec.mm_d_un_ciel_couvert : au-dessus de 0 attendus")
    for cle in ("part_au_plus", "chance_d_orage"):
        _nombre(pluie, cle, "pluie", bas=0, haut=1)
    if not _nombre(pluie, "neige_sous", "pluie") < _nombre(pluie, "orage_des", "pluie"):
        raise TempsInvalide("pluie : neige_sous sous orage_des, attendu")
    if not _nombre(sec, "gel_sous", "sec") < _nombre(sec, "chaleur_des", "sec"):
        raise TempsInvalide("sec : gel_sous sous chaleur_des, attendu")
    for saison in SAISONS:
        _nombre(pluie.get("saisons"), saison, "pluie.saisons", bas=0)
        if math.fsum(_nombre(sec.get(saison), ciel, f"sec.{saison}", bas=0) for ciel in _CLAIRS) == 0:
            raise TempsInvalide(f"sec.{saison} : un ciel clair au moins attendu, une terre sans pluie n'en a pas d'autre")
        for ciel in SECS:
            _nombre(sec[saison], ciel, f"sec.{saison}", bas=0)
    return SimpleNamespace(**document)


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    with open(_CHEMIN, "rb") as fichier:
        return lire_regles(tomllib.load(fichier))


# ---------- La température ----------

def _solstices(fiche):
    climat = fiche.get("climat") or {}
    return climat["duree_jour_solstice_ete_h"], climat["duree_jour_solstice_hiver_h"]


def _duree_du_jour(fiche, jour) -> float:
    return round(_constantes.duree_jour_h(jour, *_solstices(fiche)), _DECIMALES_DU_CALCUL)


def _moyenne(points, heures) -> float:
    """La température moyenne d'une année en plaine pour ce plus long jour, droite d'un point donné au suivant."""
    if heures <= points[0][0]:
        return points[0][1]
    for (h, c), (h_suivant, c_suivant) in zip(points, points[1:]):
        if heures <= h_suivant:
            return c + (c_suivant - c) * (heures - h) / (h_suivant - h)
    return points[-1][1]


def normale_c(fiche, jour, regles=None) -> float:
    """La température ordinaire d'une terre un jour de l'année, sans l'écart de l'épisode."""
    regles = charger_regles() if regles is None else regles
    chiffres, (ete_h, hiver_h) = regles.temperature, _solstices(fiche)
    moyenne = _moyenne(chiffres["moyenne"], ete_h) + chiffres["relief"][fiche["relief"]]
    loin = min(1.0, fiche["climat"]["distance_mer_centroide_m"] / _M_PAR_KM / chiffres["loin_de_la_mer_km"])
    amplitude = chiffres["amplitude_mer"] + loin * chiffres["amplitude_terre"]
    # De −1 au plus court jour à 1 au plus long, lu avec le retard ; zéro où tous les jours se valent.
    ecart_h = ete_h - hiver_h
    course = 0.0 if ecart_h <= 0 else (_DEUX * _duree_du_jour(fiche, jour - chiffres["retard_jours"]) - ete_h - hiver_h) / ecart_h
    return round(moyenne + amplitude * course, _DECIMALES_DU_CALCUL)


# ---------- Le ciel ----------

def _choisir(poids, tirage):
    """Le ciel sur lequel tombe `tirage`, de 0 à 1, chacun à la mesure de son poids."""
    reste, dernier = tirage * math.fsum(poids.values()), None
    for ciel, valeur in poids.items():
        if valeur > 0:
            dernier = ciel
            reste -= valeur
            if reste < 0:
                break
    return dernier


def _episode(graine, cell_id, jour_absolu, regles):
    """Le nom de l'épisode de ce jour et son milieu, en jours depuis le départ. Les blocs d'une terre ne tombent pas
    aux mêmes jours que ceux d'une autre."""
    bloc_jours, (tot, tard) = regles.episodes["bloc_jours"], regles.episodes["coupe_jours"]
    decalage = random.Random(f"temps:{graine}:{cell_id}").randrange(bloc_jours)
    bloc, dans_le_bloc = divmod(jour_absolu + decalage, bloc_jours)
    coupe = random.Random(f"temps:{graine}:{cell_id}:{bloc}").randint(tot, tard)
    premier, dernier = (0, coupe) if dans_le_bloc < coupe else (coupe, bloc_jours)
    debut = bloc * bloc_jours - decalage
    return f"temps:{graine}:{cell_id}:{bloc}:{premier}", debut + (premier + dernier) // _DEUX


def temps_du_jour(fiche, cell_id, tick, graine=0, regles=None) -> Temps:
    """Le temps qu'il fait dans la terre `cell_id`, de fiche de carte `fiche`, au tick donné.

    Le ciel se décide une fois pour l'épisode, à la température de son milieu : il ne change pas en route, et la neige
    n'y tombe que s'il gèle assez.
    """
    regles = charger_regles() if regles is None else regles
    an = _constantes.CALENDAR_DAYS_PER_YEAR
    jour_absolu = tick * _constantes.TICK_DURATION_DAYS
    nom, milieu = _episode(graine, cell_id, jour_absolu, regles)
    tirage = random.Random(nom)
    # Toujours les mêmes tirages, quel que soit le ciel.
    ecart = tirage.uniform(-regles.temperature["ecart"], regles.temperature["ecart"])
    mouille, orage, lequel = tirage.random(), tirage.random(), tirage.random()
    jour_du_milieu = milieu % an + 1
    saison, degres = saison_du_jour(jour_du_milieu), normale_c(fiche, jour_du_milieu, regles) + ecart
    pluie, sec, mm = regles.pluie, regles.sec, fiche["pluie_mm_par_an"]
    if mouille < min(pluie["part_au_plus"], mm / pluie["mm_par_jour"] / an * pluie["saisons"][saison]):
        ciel = NEIGE if degres < pluie["neige_sous"] else ORAGE if degres >= pluie["orage_des"] and orage < pluie["chance_d_orage"] else PLUIE
    else:
        voile = min(1.0, mm / sec["mm_d_un_ciel_couvert"])
        ciel = _choisir({c: sec[saison][c] * (voile if c in _VOILES else 1.0) for c in SECS}, lequel)
        if ciel in _CLAIRS:
            ciel = GEL if degres < sec["gel_sous"] else CHALEUR if degres >= sec["chaleur_des"] else ciel
    jour = jour_absolu % an + 1
    return Temps(saison_du_jour(jour), ciel, round(normale_c(fiche, jour, regles) + ecart))


# ---------- Ce que le service donne ----------

def _recolte(fiche, jour) -> float:
    """Ce que la saison fait à la récolte de ce jour : le facteur du moteur, 1 aux équinoxes."""
    return round(_constantes.facteur_saison(_duree_du_jour(fiche, jour)), _DECIMALES_DE_LA_RECOLTE)


def _mois_de_l_annee(fiche, regles) -> list:
    """Les mois du calendrier de 365 jours, chacun lu à son milieu : sa saison, sa température ordinaire et sa récolte."""
    mois, premier = [], 1
    for jours in calendar.mdays[1:]:
        milieu = premier + jours // _DEUX
        mois.append({"premier_jour": premier, "dernier_jour": premier + jours - 1, "saison": saison_du_jour(milieu),
                     "temperature_c": round(normale_c(fiche, milieu, regles)), "recolte": _recolte(fiche, milieu)})
        premier += jours
    return mois


def document_du_temps(monde, cell_id) -> dict:
    """`GET /temps?cell=N` : la saison, le temps du jour et les douze mois d'une terre, au tick courant."""
    fiche, regles, tick = monde.carte[cell_id], charger_regles(), monde.ticks_ecoules
    temps, jour = temps_du_jour(fiche, cell_id, tick, monde.graine, regles), monde.date_simulation["jour_de_l_annee"]
    return {
        "cell_id": cell_id, "tick": tick, "date": monde.date_simulation,
        "saison": temps.saison, "saison_nom": regles.saisons[temps.saison],
        "ciel": temps.ciel, "ciel_nom": regles.ciels[temps.ciel], "temperature_c": temps.temperature_c,
        "jour_h": round(_duree_du_jour(fiche, jour), _DECIMALES_DU_JOUR), "recolte": _recolte(fiche, jour),
        "mois": _mois_de_l_annee(fiche, regles),
    }
