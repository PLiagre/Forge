"""La page des missions d'un pays : son arbre, ce que chacune demande et donne, et le geste qui la prend.

Une vue dérivée (`sim.pages`) : elle lit `sim.missions` et n'écrit rien. Chaque mission est une rangée placée dans un
arbre ; son infobulle dit où en est chaque but et ce qu'elle rapporte.
"""
import math

import sim.constants as _constantes
from sim import empire as _empire
from sim import jauges as _jauges
from sim import missions as _missions
from sim import modificateurs as _modificateurs
from sim.guerre import ecrire_nombre
from sim.pages import (ARBRE, ATTENTION, BON, MAUVAIS, MESURE, NORMAL, SOURD, TITRE, UN_VOLET, UNE_PAGE, UNE_TERRE,
                       VOLET_DU_GOUVERNEMENT, bulle, case, dire_signe, geste, ligne, place_dans_l_arbre, pour_cent, rangee, section, vers)
from sim.phrases import de, enumerer


I_ARBRE, I_PRENDRE = "Missions/arbre", "AlertesEtOrdres/coche"
_TONS = {_missions.ACCOMPLIE: BON, _missions.PRETE: ATTENTION, _missions.OUVERTE: NORMAL, _missions.FERMEE: SOURD}
_POUR_CENT = 100
# Le mot de chaque but mesuré, sa grandeur et son unité.
_MOTS = {
    "provinces": ("Provinces", ""), "habitants": ("Habitants", ""), "tresor": ("Trésor", " florins"),
    "peages": ("Péages par mois", " florins"), "foires": ("Foires", ""), "allies": ("Alliés", ""),
    "batiments": ("Bâtiments de province", ""), "specialites": ("Provinces spécialisées", ""),
    "ameliorations": ("Niveaux d'amélioration", ""), "fideles": ("Gens de vassaux fidèles", " %"),
    "lois": ("Lois données", ""), "clerge": ("Loyauté du clergé", ""), "estime_de_l_empereur": ("Estime de l'empereur", ""),
}
# La page où se joue un but qui n'est ni sur une terre ni auprès d'un pays.
_PAGES_DES_BUTS = {"peages": "commerce", "foires": "commerce", "tresor": "tresor", "sans_dette": "dettes", "allies": "pays_du_monde",
                   "fideles": "vassaux", "lois": "lois", "clerge": "ordres", "titre": "empire", "estime_de_l_empereur": "empire"}
_CHEZ_SOI = ("provinces", "habitants", "batiments", "specialites", "ameliorations")


def _nombre(valeur) -> str:
    entier = math.floor(valeur)
    return dire_signe(entier) if entier < 0 else ecrire_nombre(entier, 0)


def _mot_du_but(c, but) -> tuple:
    """`(ce qu'il demande, l'unité de sa mesure)`."""
    from sim.negoce_servi import nommer_la_place
    if but.quoi == "tenir":
        if but.lieux == "tous":
            return f"Tenir {enumerer([nommer_la_place(c, cid) for cid in but.terres])}", " lieux"
        return f"Tenir {enumerer([c.releve.lieu(cid) for cid in but.terres], 'ou')}", ""
    if but.quoi == "vassal":
        return f"{c.nom(but.maison)}, votre vassal" + (" ou votre terre" if but.terres else ""), ""
    if but.quoi == "opinion":
        return f"Opinion {_de(c, but.maison)}", ""
    if but.quoi == "foire":
        return f"Une foire à {nommer_la_place(c, next(iter(but.terres)))}", ""
    if but.quoi == "sans_dette":
        return "Aucun prêt en cours", ""
    if but.quoi == "titre":
        return f"Porter le titre de {_empire.dire_le_titre(c.monde, c.maison, but.titre).lower()}", ""
    if but.quoi in _MOTS:
        return _MOTS[but.quoi]
    return _jauges.charger_regles().jauges[but.quoi]["nom"], ""


def _de(c, maison) -> str:
    return de(c.nom(maison)) if maison in c.releve.par_id else "d'une maison éteinte"


def _ou_se_joue(c, mesures) -> dict:
    """Où mène une mission ouverte : là où se joue le premier de ses buts qui manque."""
    but = next(but for but, (a, voulu) in mesures if a < voulu)
    if but.quoi in ("tenir", "foire"):
        terres = [cid for cid in but.terres if cid in c.monde.cells]
        return vers(UNE_TERRE, next((cid for cid in terres if c.lecture.tenants.get(cid) != c.maison), terres[0]))
    if but.quoi in ("vassal", "opinion") and but.maison in c.lecture.pays:
        return vers(UNE_PAGE, "pays", but.maison)
    if but.quoi == "estime_de_l_empereur" and _empire.empereur_de(c.monde) in c.lecture.pays:
        return vers(UNE_PAGE, "pays", _empire.empereur_de(c.monde))
    if but.quoi in _PAGES_DES_BUTS:
        return vers(UNE_PAGE, _PAGES_DES_BUTS[but.quoi])
    if but.quoi in _CHEZ_SOI:
        return vers(UNE_TERRE, c.lecture.par_id[c.maison].cell_id)
    return vers(UN_VOLET, VOLET_DU_GOUVERNEMENT)


def _part(mesures) -> float:
    """Où en est la mission, de 0 à 1 : la moyenne de ses buts, chacun plein quand il est atteint."""
    parts = [min(1.0, max(0.0, a / voulu)) if voulu else float(a >= voulu) for a, voulu in mesures]
    return math.fsum(parts) / len(parts)


def _ligne_du_but(c, but, mesure) -> dict:
    a, voulu = mesure
    nom, unite = _mot_du_but(c, but)
    if but.quoi in ("vassal", "foire", "sans_dette", "titre"):
        return ligne(nom, "oui" if a >= voulu else "non", BON if a >= voulu else MAUVAIS)
    return ligne(nom, f"{_nombre(a)} sur {_nombre(voulu)}{unite}", BON if a >= voulu else MAUVAIS)


def _lignes_de_la_recompense(c, mission) -> list:
    regles, donnees = _jauges.charger_regles(), _modificateurs.charger_donnees()
    lignes = [ligne(table[nom]["nom"], dire_signe(points), BON)
              for table, gains in ((regles.jauges, mission.jauges), (regles.points, mission.points)) for nom, points in gains.items()]
    for nom in mission.modificateurs:
        definition = donnees.definitions[nom]
        texte, ton = pour_cent(definition.grandeur, definition.valeur)
        ans = definition.duree_jours // _constantes.CALENDAR_DAYS_PER_YEAR
        duree = "" if not ans else f" pendant {ans} ans"
        lignes.append(ligne(definition.nom, f"{donnees.grandeurs[definition.grandeur].nom} {texte}{duree}", ton))
    return lignes + [ligne("Un droit sur", c.releve.lieu(cid), BON) for cid in mission.droits if cid in c.monde.cells]


def _rangee_de_la_mission(c, mission) -> dict:
    etat = _missions.etat_de(c.lecture, c.maison, mission)
    mesures = [(but, _missions.mesurer(c.lecture, c.maison, but)) for but in mission.buts]
    lignes = [_ligne_du_but(c, but, mesure) for but, mesure in mesures]
    lignes += [ligne("Récompense", None, TITRE), *_lignes_de_la_recompense(c, mission)]
    # Prête, un clic la prend ; ouverte, il mène là où elle se joue ; fermée, il dit laquelle vient d'abord.
    prendre = geste(f"Prendre « {mission.nom} »", I_PRENDRE, {"type": "accomplir_mission", "maison": c.maison, "mission": mission.id},
                    refus=_missions.verifier(c.lecture, c.maison, mission.id),
                    infobulle=bulle(mission.nom, *lignes, phrase=mission.dit)) if etat in (_missions.PRETE, _missions.FERMEE) else None
    return rangee(mission.id, mission.nom, *((case("À prendre", ATTENTION),) if etat == _missions.PRETE else ()), icone=mission.icone,
                  ton=_TONS[etat], part=None if etat == _missions.ACCOMPLIE else _part([m for _b, m in mesures]),
                  infobulle=bulle(mission.nom, *lignes, phrase=mission.dit), agir=prendre, choisie=etat == _missions.ACCOMPLIE,
                  mene=_ou_se_joue(c, mesures) if etat == _missions.OUVERTE else None,
                  place=place_dans_l_arbre(mission.colonne, mission.ligne, mission.apres))


def page_des_missions(c) -> dict:
    missions = _missions.missions_de(c.maison)
    if not missions:
        return {"titre": "Missions", "icone": I_ARBRE, "sections": [
            section("Missions", vide=f"{c.nom(c.maison)} n'a pas encore d'arbre de missions")]}
    prises = _missions._prises(c.monde, c.maison)
    rangees = [_rangee_de_la_mission(c, mission) for mission in missions.values()]
    pretes = sum(r["ton"] == ATTENTION for r in rangees)
    droite = f"{pretes} à prendre" if pretes else None
    mesure = rangee("avancee", f"{len(prises)} sur {len(missions)}", case("missions accomplies", SOURD), icone=I_ARBRE, ton=TITRE,
                    part=len(prises) / len(missions), infobulle=bulle("Missions", ligne("Accomplies", _nombre(len(prises))),
                                                                      ligne("À prendre", _nombre(pretes), ATTENTION if pretes else NORMAL)))
    return {"titre": "Missions", "icone": I_ARBRE,
            "sections": [section("Où en est votre pays", [mesure], forme=MESURE),
                         section("L'arbre", rangees, droite=droite, forme=ARBRE)]}


PAGES = {_missions.PAGE: page_des_missions}
