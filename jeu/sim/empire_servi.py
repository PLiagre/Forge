"""Les pages de l'Empire et de l'Église : le titre du pays et ce qui manque au suivant, l'empereur et ses électeurs ; le pape du pays,
le concile et l'excommunication. Et les fenêtres d'une élection, d'un concile, d'une excommunication et d'un titre qu'on lui demande.

Une vue dérivée (`sim/pages.py`) : ce qui manque à un titre, la voix de chaque électeur et chaque refus sont ceux du dépôt
(`sim/empire.py`, `sim/papes.py`, `sim/gestes_d_empire.py`). Rien n'est décidé ici.
"""
import math

import sim.constants as _constantes
from sim import diplomatie as _diplomatie
from sim import empire as _empire
from sim import empire_ia as _empire_ia
from sim import famille as _famille
from sim import gestes_d_empire as _gestes
from sim import monnaie as _monnaie
from sim import ordres as _ordres
from sim import papes as _papes
from sim import vassalite as _vassalite
from sim.diplomatie_servie import I_ALLIANCE, I_DEFI, I_NON, I_OPINION, I_RENOM, dire_annees, la_page_de, nombre, pesee
from sim.pages import (ATTENTION, BON, MAUVAIS, MESURE, NORMAL, REGLAGE, SOURD, TITRE, bulle, case, compte, decision, dire_date, dire_jours,
                       dire_signe, geste, jauge, ligne, pour_cent, rangee, section, signe)
from sim.phrases import a, accorde, de, en_tete, le, sujet

EMPIRE, EGLISE = "empire", "eglise"
I_COURONNE, I_EMPEREUR, I_VOIX = "Cabinet/couronne", "Missions/empereur", "Empire/voix"
I_EGLISE, I_PAPE, I_CIERGE = "Missions/eglise", "Empire/tiare", "Empire/cierge"
I_FLORINS, I_SCEAU, I_DROIT, I_CLERGE = "BarreDuPays/tresor", "BarreDuPays/sceau", "BarreDuPays/droit", "Etat/clerge"
_POUR_CENT = 100
# Le Renom d'un titre se compte en centièmes de point par mois.
_CENTIEMES = 2
# Une page tient dans le volet, une fenêtre aussi : au plus tant de candidats et d'alliés, et les voisins prennent les lignes qui
# restent, jamais moins de quelques-uns.
_CANDIDATS_AU_PLUS, _ALLIES_AU_PLUS, _VOISINS_AU_MOINS, _LIGNES = 3, 3, 4, 21
# Ce qu'un titre demande : son nom, son icône.
_CONDITIONS = {_empire.RENOM: ("Renom", I_RENOM), _empire.DROIT: ("Droit", I_DROIT), _empire.HABITANTS: ("Habitants", "ModesDeCarte/population"),
               _empire.PROVINCES: ("Provinces", "Cabinet/terres")}
_CAUSES = {_papes.GUERRE: "Vous avez attaqué l'Église", _papes.COLERE: "Votre clergé s'est plaint de vous"}


def _offert(c, nom, icone, intention, **plus) -> dict:
    return geste(nom, icone, {**intention, "maison": c.maison}, refus=_gestes.verifier(c.monde, {**intention, "maison": c.maison}, c.lecture)[0], **plus)


def _le_pape(c, pape) -> str:
    return en_tete(_papes.dire(c.monde, pape))


def _son_pape(c, maison) -> str:
    """« Rome », « Avignon », « aucun »."""
    pape = _papes.pape_de(c.monde, maison)
    return "aucun" if pape is None else _papes.par_id(c.monde)[pape].nom


def _personne(monde, identifiant):
    famille = _famille.famille_de(monde)
    return None if famille is None else famille.personnes.get(identifiant)


# --- Ce qu'on en apprend (`sim/alertes.py`) -----------------------------------------------------------------

def dire_un_fait(releve, fait) -> str:
    """Un titre donné, une élection, un pape, un concile : la phrase d'une nouvelle."""
    monde, sorte, maison = releve.monde, fait["sorte"], fait["maison"]
    nom, prince = None if maison is None else releve.nom(maison), _personne(monde, fait.get("personne"))
    qui = "son prince" if prince is None else prince.nom
    if sorte == _empire.ELEVE:
        return f"{sujet(nom)} : {qui} devient {_empire.dire_le_titre(monde, maison, fait['titre']).lower()}"
    if sorte == _empire.CANDIDAT:
        return f"{sujet(nom)} : {qui} se présente à l'Empire"
    if sorte == _empire.ELU:
        return f"{sujet(nom)} : {qui} est élu empereur"
    if sorte == _empire.SANS_ELU:
        return "Les électeurs se séparent sans empereur" + ("" if maison is None else f" ; {qui} se retire")
    if sorte == _empire.DEPOSE:
        return f"Les électeurs déposent l'empereur, prince {de(nom)}" if prince is None else f"Les électeurs déposent l'empereur {qui}"
    if sorte == _empire.VACANCE:
        return "Les électeurs du Rhin veulent un autre empereur" if fait["cause"] == _empire.DEPOSITION else "Le trône de l'Empire est vide"
    if sorte == _papes.FRAPPE:
        return f"{sujet(nom)} : {_papes.dire(monde, fait['pape'])} excommunie {qui}"
    if sorte == _papes.OBEDIENCE:
        if fait["pape"] == _papes.NEUTRE:
            return f"{sujet(nom)} ne {accorde(nom, 'reconnaît', 'reconnaissent')} plus aucun pape"
        return f"{sujet(nom)} {accorde(nom, 'reconnaît', 'reconnaissent')} {_papes.dire(monde, fait['pape'])}"
    if sorte == _papes.ABSOUS:
        return f"{sujet(nom)} : {_papes.dire(monde, fait['pape'])} absout {qui}"
    ville = _papes.concile_par_id(fait["concile"]).nom
    return {_papes.OUVERTURE: f"Un concile s'ouvre {a(ville)} pour finir le Schisme", _papes.NOUVEAU_PAPE: f"Le concile {de(ville)} élit un pape",
            _papes.SANS_EFFET: f"Le concile {de(ville)} se sépare sans pape"}[sorte]


# --- Le titre du pays --------------------------------------------------------------------------------------

def _votre_titre(c) -> dict:
    porte, renom = _empire.dire_le_titre(c.monde, c.maison), _empire.derives_du_mois(c.monde, c.maison).get(_empire.RENOM, 0)
    degre = _empire.degre(c.monde, c.maison)
    estime = _vassalite.charger_regles().raisons["titre"].points * max(0, degre - 1)
    mesure = rangee("titre", porte or "Sans titre", case("votre titre", SOURD), icone=I_COURONNE, ton=TITRE, infobulle=bulle(
        porte or "Sans titre", compte("Renom par mois", renom, decimales=_CENTIEMES), compte("Vos vassaux vous estiment", estime)))
    return section(None, [mesure], forme=MESURE)


def _une_condition(cle, tenu, voulu) -> dict:
    nom, icone = _CONDITIONS[cle]
    ton = BON if tenu >= voulu else MAUVAIS
    # On lit ce qu'on a vraiment : 24,9 points ne s'écrivent pas 25.
    a_ce_jour = nombre(math.floor(tenu))
    return rangee(cle, nom, case(a_ce_jour, ton), case(f"sur {nombre(voulu)}", SOURD), icone=icone, part=min(1.0, max(0.0, tenu / voulu)),
                  infobulle=bulle(nom, ligne("Vous avez", a_ce_jour, ton), ligne("Il faut", nombre(voulu))))


def _qui_l_accorde(c, titre) -> dict:
    """L'empereur, un roi ou un pape, et ce qu'il répondrait aujourd'hui ; ou pourquoi personne ne l'accorde."""
    refus, qui = _empire.qui_l_accorde(c.lecture, c.maison, titre)
    if refus is not None:
        return rangee("accorde", en_tete(refus), icone=I_NON, ton=MAUVAIS)
    if isinstance(qui, str):
        avis = _empire.peser_un_titre(c.lecture, _diplomatie.Demande(0, _empire.TITRE, c.maison, qui, c.tick, titre={"titre": titre, "florins": 0}))
        return c.pays("accorde", qui, case("l'accorde", SOURD), case("accepterait" if avis["accepte"] else "refuserait", BON if avis["accepte"] else MAUVAIS),
                      infobulle=bulle(f"L'accord {de(c.nom(qui))}", *pesee(avis)), mene=la_page_de(qui))
    loyaute, voulue = c.lecture.loyaute(c.maison, _papes.CLERGE), _empire.charger_regles().reponse["loyaute_du_clerge"]
    return rangee("accorde", _le_pape(c, qui.id), case("l'accorde", SOURD), case("accepterait" if loyaute >= voulue else "refuserait", BON if loyaute >= voulue else MAUVAIS),
                  icone=I_PAPE, infobulle=bulle(_le_pape(c, qui.id), compte("Votre clergé vous estime", loyaute), ligne("Il faut", dire_signe(voulue))))


def _le_suivant(c) -> dict:
    """Ce que demande le titre suivant, ce que le pays en a déjà, et qui l'accorde."""
    titre = _empire.titre_suivant(c.monde, c.maison)
    if titre is None:
        return section("Un plus haut titre")
    regles, dit = _empire.charger_regles().demandes[titre], _empire.dire_le_titre(c.monde, c.maison, titre).lower()
    florins = _empire.florins_d_un_titre(c.monde, c.maison, titre)
    demande = _offert(c, f"Titre de {dit} demandé", I_COURONNE, {"type": _gestes.DEMANDER_UN_TITRE, "titre": titre}, libelle=f"Devenir {dit}", engage=True, infobulle=bulle(
        f"Devenir {dit}", ligne("Coûte", f"{nombre(regles['sceau'])} points de Sceau"), ligne("À qui l'accorde", _monnaie.dire_florins(florins)),
        compte("Renom", regles["renom_donne"]), compte("Droit", regles["droit_donne"]),
        compte("Renom par mois", _empire.charger_regles().renom_par_mois[_empire.charger_regles().titres[titre].degre], decimales=_CENTIEMES),
        compte("Opinion des voisins dépassés", c.lecture.regles.souvenirs[_diplomatie.TITRE_ENVIE].points)))
    prix = rangee("prix", "Il en coûte", signe(-florins, I_FLORINS), signe(-regles["sceau"], I_SCEAU), icone="Cabinet/ceder")
    return section(f"Devenir {dit}", [*(_une_condition(*lue) for lue in _empire.conditions(c.lecture, c.maison, titre)), prix, _qui_l_accorde(c, titre)], gestes=[demande])


def titre_a_demander(lecture, maison) -> str | None:
    """Le titre que le pays peut demander aujourd'hui, et qu'on lui accorderait ; None sinon."""
    titre = _empire.titre_suivant(lecture.monde, maison)
    if titre is None or _gestes.verifier(lecture.monde, {"type": _gestes.DEMANDER_UN_TITRE, "maison": maison, "titre": titre}, lecture)[0] is not None:
        return None
    return _empire_ia.titre_en_vue(lecture, maison)[0]


# --- L'empereur et les électeurs --------------------------------------------------------------------------------

def _l_empereur(c) -> dict:
    etat, regles = _empire.empire_de(c.monde), _empire.charger_regles().empereur
    if etat.empereur is None:
        return section("L'empereur", [rangee("vide", "Le trône est vide", icone=I_EMPEREUR, ton=ATTENTION)])
    lui = _personne(c.monde, etat.personne)
    if etat.empereur == c.maison:
        return section("L'empereur", [rangee("vous", "Vous êtes l'empereur", jauge(_empire.RENOM, regles["renom_par_mois"], 1), jauge(_empire.SCEAU, regles["sceau_par_mois"]),
                                             icone=I_EMPEREUR, ton=TITRE)], droite="par mois")
    opinion = c.lecture.opinion(etat.empereur, c.maison)
    return section("L'empereur", [c.pays("empereur", etat.empereur, *([] if lui is None else [case(lui.prenom, SOURD)]), signe(opinion), mene=la_page_de(etat.empereur),
                                         infobulle=bulle(c.nom(etat.empereur), *([] if lui is None else [ligne("L'empereur", lui.nom)]), compte("Vous estime", opinion)))],
                   droite="vous estime")


def _dire_les_voix(voix) -> str:
    return f"{voix} voix"


def _soutenir(c, candidat, **plus) -> dict:
    nom, regles = c.nom(candidat), _empire.charger_regles().election
    souvenir = c.lecture.regles.souvenirs[_diplomatie.VOIX_DONNEE]
    return _offert(c, f"Soutien {a(nom)}", I_VOIX, {"type": _gestes.SOUTENIR_UN_CANDIDAT, "candidat": candidat}, infobulle=bulle(
        f"Soutenir {le(nom)}", ligne("Coûte", f"{nombre(regles['appui_sceau'])} points de Sceau"), compte("Pèse chez les électeurs", _empire.charger_regles().voix["appui"]),
        compte("S'il est élu, son opinion de vous", souvenir.points)), **plus)


def _se_presenter(c) -> dict:
    regles, siens = _empire.charger_regles(), None
    if _empire.refus_de_se_presenter(c.lecture, c.maison, math.inf) is None:
        presents = _empire.candidats(c.lecture)
        siens = sum(_prefere(c, electeur, presents) for electeur in _empire.electeurs(c.lecture))
    return _offert(c, "Vous vous présentez à l'Empire", I_EMPEREUR, {"type": _gestes.SE_PRESENTER}, libelle="Vous présenter", engage=True, infobulle=bulle(
        "Vous présenter à l'Empire", ligne("Coûte", f"{nombre(regles.election['sceau'])} points de Sceau"),
        *([] if siens is None else [ligne("Voix que vous auriez", nombre(siens), BON if siens >= _empire.voix_pour_elire(c.lecture) else MAUVAIS)]),
        ligne("Il en faut", nombre(_empire.voix_pour_elire(c.lecture))),
        compte("Élu, votre Renom par mois", regles.empereur["renom_par_mois"], decimales=1), compte("Élu, votre Sceau par mois", regles.empereur["sceau_par_mois"])))


def _prefere(c, electeur, presents) -> bool:
    """Cet électeur voterait pour le pays plutôt que pour ceux qui se sont présentés."""
    if electeur == c.maison:
        return True
    pese = {m: _empire.peser_un_candidat(c.lecture, electeur, m)["total"] for m in (c.maison, *presents)}
    return pese[c.maison] > max((0.0, *(pese[m] for m in presents)))


def _en_lice(c) -> list:
    """`[(candidat, ses voix du jour)]`, celui qui l'emporterait d'abord ; les autres y perdent leur place, jamais le pays ni celui
    qu'il soutient."""
    resultat, ouverte = _empire.depouiller(c.lecture), _empire.empire_de(c.monde).election
    garde = (c.maison, ouverte.appuis.get(c.maison))
    return [(m, siens) for n, (m, siens) in enumerate(resultat) if n < _CANDIDATS_AU_PLUS or m in garde]


def _l_election(c) -> dict:
    """Les candidats et leurs voix du jour ; rien quand le trône est tenu."""
    ouverte, lecture = _empire.empire_de(c.monde).election, c.lecture
    if ouverte is None:
        return section("L'élection")
    il_en_faut, rangees = _empire.voix_pour_elire(lecture), []
    for candidat, siens in _en_lice(c):
        opinion = lecture.opinion(candidat, c.maison)
        soutenu = ouverte.appuis.get(c.maison) == candidat
        rangees.append(c.pays(f"candidat:{candidat}", candidat, case(_dire_les_voix(len(siens)), BON if len(siens) >= il_en_faut else NORMAL, I_VOIX), choisie=soutenu,
                              gestes=[] if c.maison == candidat or soutenu else [_soutenir(c, candidat)], mene=None if candidat == c.maison else la_page_de(candidat),
                              infobulle=bulle(c.nom(candidat), *(ligne("Voteraient pour lui", c.nom(e)) for e in siens), ligne("Il en faut", nombre(il_en_faut)),
                                              *([] if candidat == c.maison else [compte("Vous estime", opinion)]))))
    return section("L'élection", rangees, droite=f"vote le {dire_date(ouverte.vote)}", vide="Nul ne s'est présenté.",
                   gestes=[] if c.maison in ouverte.candidats else [_se_presenter(c)])


def _les_electeurs(c) -> dict:
    """Les sept, ce qu'ils pensent du pays et, quand on vote, pour qui et pourquoi."""
    lecture, ouverte = c.lecture, _empire.empire_de(c.monde).election
    presents, rangees = [] if ouverte is None else _empire.candidats(lecture), []
    for electeur in _empire.electeurs(lecture):
        if electeur == c.maison:
            rangees.append(c.pays(f"electeur:{electeur}", electeur, case("vous", SOURD)))
            continue
        opinion, choix = lecture.opinion(electeur, c.maison), _empire.vote_de(lecture, electeur) if presents else None
        raisons = pesee(_empire.peser_un_candidat(lecture, electeur, c.maison)) if c.maison in presents else [
            compte(c.nom(m), _empire.peser_un_candidat(lecture, electeur, m)["total"]) for m in presents]
        rangees.append(c.pays(f"electeur:{electeur}", electeur, *([case("personne" if choix is None else c.nom(choix), SOURD, I_VOIX)] if presents else []), signe(opinion),
                              mene=la_page_de(electeur), infobulle=bulle(c.nom(electeur), *([ligne("Ce que vous pesez pour lui" if c.maison in presents else "Ce que chacun pèse pour lui", None, TITRE)]
                                                                                            if presents else []), *raisons, compte("Vous estime", opinion))))
    return section("Les électeurs", rangees, droite="vous estime")


def page_de_l_empire(c) -> dict:
    entete = {"titre": "L'Empire", "icone": I_EMPEREUR}
    if _empire.empire_de(c.monde) is None:
        return entete | {"sections": [section(None, vide="Ce monde n'a ni titres ni empereur.")]}
    return entete | {"sections": [_votre_titre(c), _le_suivant(c), _l_empereur(c), _l_election(c), _les_electeurs(c)]}


# --- Le pape du pays ------------------------------------------------------------------------------------------------

def _ceux_qui_comptent(c) -> list:
    """Les pays catholiques dont l'avis compte : ses alliés, ceux qui le menacent, ses voisins ; les alliés d'abord, puis les plus forts."""
    lecture = c.lecture
    allies, menaces = lecture.allies(c.maison), set(lecture.menaces(c.maison))
    comptent = [m for m in lecture.pays if m != c.maison and _papes.est_catholique(c.monde, m)
                and (m in allies or m in menaces or lecture.se_touchent(c.maison, m))]
    return sorted(comptent, key=lambda m: (m not in allies, -lecture.hommes(m), m))


def _ce_qu_on_y_gagne(c, pape) -> int:
    """Les points d'opinion que ce pape ferait gagner auprès de ceux qui comptent, ou perdre."""
    monde, points = c.monde, c.lecture.regles.raisons["autre_obedience"].points
    ici, voulu = _papes.pape_de(monde, c.maison), None if pape == _papes.NEUTRE else pape
    leurs = [_papes.pape_de(monde, m) for m in _ceux_qui_comptent(c)]
    fache = lambda mien: sum(mien is not None and autre is not None and autre != mien for autre in leurs)  # noqa: E731
    return points * (fache(voulu) - fache(ici))


def _reconnaitre(c, pape, **plus) -> dict:
    regles = _empire.charger_regles().obedience
    nom = "Aucun pape" if pape == _papes.NEUTRE else _le_pape(c, pape)
    lignes = [ligne("Coûte", f"{nombre(regles['sceau'])} points de Sceau"), compte("Votre clergé", regles["clerge"]), ligne("S'efface en", dire_annees(regles["clerge_annees"])),
              compte("Opinion des alliés et des voisins", _ce_qu_on_y_gagne(c, pape))]
    if pape == _papes.NEUTRE:
        lignes += [ligne("Impôt", *pour_cent("impot", regles["sans_pape_impot"])),
                   compte("Votre clergé, tant que cela dure", _ordres.charger_regles().raisons[_papes.CLERGE][_ordres.SANS_PAPE].points)]
    if _papes.est_excommunie(c.monde, c.maison):
        lignes.append(ligne("Votre excommunication", "est levée", BON))
    return _offert(c, "Vous quittez votre pape" if pape == _papes.NEUTRE else f"{nom} reconnu", I_PAPE, {"type": _gestes.RECONNAITRE_UN_PAPE, "pape": pape}, engage=True,
                   infobulle=bulle(nom, *lignes), **plus)


def _votre_pape(c) -> dict:
    """Un pape par rangée, avec les pays qui le suivent, puis aucun ; un clic en change."""
    suivis, actuel = _papes.suivis(c.lecture), _papes.obedience_de(c.monde, c.maison)
    combien = {pape: len(pays) for pape, pays in suivis.items()}
    combien[_papes.NEUTRE] = sum(_papes.obedience_de(c.monde, m) == _papes.NEUTRE for m in c.lecture.pays)
    rangees = []
    for pape, pays in combien.items():
        ici, change = pape == actuel, None if pape == actuel else _reconnaitre(c, pape)
        nom = "Aucun pape" if pape == _papes.NEUTRE else _le_pape(c, pape)
        rangees.append(rangee(pape, nom, *([] if ici else [signe(_ce_qu_on_y_gagne(c, pape), I_OPINION)]), case(f"{pays} pays", SOURD), choisie=ici, agir=change,
                              icone=I_NON if pape == _papes.NEUTRE else I_PAPE,
                              infobulle=bulle(nom, ligne("Pays qui le suivent" if pape != _papes.NEUTRE else "Pays sans pape", nombre(pays))) if ici else change["bulle"]))
    return section("Votre pape", rangees, droite="pays qui le suivent", forme=REGLAGE)


# --- L'excommunication ------------------------------------------------------------------------------------------------

def _ce_qu_elle_change(c) -> list:
    """Ce qu'une excommunication pèse auprès des autres princes, des vassaux et du clergé."""
    return [("princes", "Les autres princes", I_OPINION, c.lecture.regles.raisons["excommunie"].points),
            ("vassaux", "Vos vassaux", "Cabinet/sceau_cire", _vassalite.charger_regles().raisons["excommunie"].points),
            ("clerge", "Votre clergé", I_CLERGE, _ordres.charger_regles().raisons[_papes.CLERGE][_ordres.EXCOMMUNIE].points)]


def _penitence(c) -> dict:
    regles, florins = _empire.charger_regles().excommunication, _papes.florins_de_la_penitence(c.monde, c.maison)
    return _offert(c, "Votre pénitence", I_CIERGE, {"type": _gestes.FAIRE_PENITENCE}, libelle="Faire pénitence", engage=True, infobulle=bulle(
        "Faire pénitence", ligne("Au siège du pape", _monnaie.dire_florins(florins)), compte("Votre Renom", regles["penitence_renom"]),
        compte("Votre clergé", regles["penitence_clerge"]), ligne("Votre excommunication", "est levée", BON)))


def _l_excommunication(c) -> dict:
    """Qui a frappé le prince, pourquoi et ce que cela change ; avant cela, le temps qu'il reste quand son clergé est en colère."""
    monde, regles = c.monde, _empire.charger_regles().excommunication
    frappe = _papes.excommunication_de(monde, c.maison)
    if frappe is not None:
        combattent = sum(_papes.doit_le_combattre(monde, m, c.maison) for m in c.lecture.pays if m != c.maison)
        rangees = [rangee("cause", _CAUSES[frappe.cause], icone=I_CIERGE, ton=MAUVAIS),
                   *(rangee(cle, nom, signe(points), icone=icone) for cle, nom, icone, points in _ce_qu_elle_change(c)),
                   rangee("raison", "Ont une raison de vous attaquer", case(f"{combattent} pays", MAUVAIS), icone=I_DEFI)]
        return section("Excommunication", rangees, droite=f"depuis le {dire_date(frappe.depuis)}", gestes=[_penitence(c)])
    reste = _papes.jours_avant_la_frappe(monde, c.maison)
    if reste is None:
        return section("Votre clergé")
    return section("Votre clergé", [rangee("colere", "Se plaint de vous au pape", case(f"frappe dans {dire_jours(reste)}", MAUVAIS), icone=I_CIERGE, ton=ATTENTION, infobulle=bulle(
        "Votre clergé est en colère", ligne("Le pape vous frappe après", dire_jours(regles["jours_de_colere"])),
        *(compte(nom, points) for _cle, nom, _icone, points in _ce_qu_elle_change(c))))])


# --- Le concile ---------------------------------------------------------------------------------------------------------

def _sa_reponse(concile, maison) -> tuple:
    suit = concile.reponses.get(maison)
    return ("n'a rien dit", SOURD) if suit is None else ("le suit", BON) if suit else ("garde son pape", MAUVAIS)


def _qui_le_suit(c, concile) -> list:
    """La part des habitants qui le suit, puis ce qu'ont dit l'empereur et les alliés du pays."""
    regles, part = _empire.charger_regles().concile, _papes.part_du_concile(c.lecture)
    seuil, empereur = regles["part_pour_elire"], _empire.empereur_de(c.monde)
    allies = sorted(m for m in c.lecture.allies(c.maison) if _papes.est_catholique(c.monde, m))[:_ALLIES_AU_PLUS]
    ton = BON if part >= seuil else NORMAL
    rangees = [rangee("part", "Habitants qui le suivent", case(f"{nombre(math.floor(part * _POUR_CENT))} %", ton), case(f"sur {nombre(seuil * _POUR_CENT)} %", SOURD), icone=I_EGLISE,
                      part=min(1.0, part / seuil))]
    dits = [("empereur", empereur, I_EMPEREUR)] if empereur not in (None, c.maison, *allies) else []
    dits += [(f"allie:{m}", m, I_ALLIANCE) for m in allies]
    return rangees + [c.pays(cle, m, case(*_sa_reponse(concile, m), icone), mene=la_page_de(m)) for cle, m, icone in dits]


def _repondre_au_concile(c, suit) -> dict:
    nom, regles = ("Suivre le concile" if suit else "Garder votre pape"), _empire.charger_regles().concile
    lignes = [compte("S'il élit, votre clergé", regles["clerge"]), ligne("S'il élit, votre pape", "est le sien")] if suit else [ligne("Votre pape", "ne change pas")]
    return _offert(c, nom, I_EGLISE if suit else I_PAPE, {"type": _gestes.REPONDRE_AU_CONCILE, "suit": suit}, libelle=nom, infobulle=bulle(nom, *lignes))


def _le_concile(c) -> dict:
    concile = _papes.concile_de(c.monde)
    if concile is None:
        return section("Le concile")
    votre = concile.reponses.get(c.maison)
    rangees = [*_qui_le_suit(c, concile), *([] if votre is None else [rangee("vous", "Vous", case("vous le suivez" if votre else "vous gardez votre pape"), icone=I_EGLISE)])]
    return section(f"Le concile {de(_papes.concile_par_id(concile.identifiant).nom)}", rangees, droite=f"jusqu'au {dire_date(concile.clot)}",
                   gestes=[_repondre_au_concile(c, True), _repondre_au_concile(c, False)] if votre is None and _papes.jours_pour_repondre(c.monde) else [])


# --- Les autres -----------------------------------------------------------------------------------------------------------

def _le_pape_des_autres(c, au_plus) -> dict:
    """Le pape de ses alliés, de ceux qui le menacent et de ses voisins, et ce que cela pèse dans leur opinion."""
    points, rangees = c.lecture.regles.raisons["autre_obedience"].points, []
    for m in _ceux_qui_comptent(c)[:au_plus]:
        pese = points * _papes.autre_obedience(c.monde, c.maison, m)
        rangees.append(c.pays(f"eux:{m}", m, *([case(icone=I_ALLIANCE)] if m in c.lecture.allies(c.maison) else []), case(_son_pape(c, m), SOURD), signe(pese),
                              mene=la_page_de(m), infobulle=bulle(c.nom(m), ligne("Son pape", _son_pape(c, m)), compte("Dans son opinion de vous", pese))))
    return section("Vos alliés et vos voisins", rangees, droite="leur pape · leur opinion")


def page_de_l_eglise(c) -> dict:
    entete = {"titre": "L'Église", "icone": I_EGLISE}
    if not _papes.est_catholique(c.monde, c.maison):
        return entete | {"sections": [section(None, vide="Votre foi n'a pas de pape.")]}
    siennes = [_l_excommunication(c), _le_concile(c), _votre_pape(c)]
    # Une section prend une ligne par rangée, une pour son titre et une pour ses boutons ; vide, elle ne se dessine pas.
    prises = sum(1 + len(s["rangees"]) + bool(s["gestes"]) for s in siennes if s["rangees"])
    return entete | {"sections": [*siennes, _le_pape_des_autres(c, max(_VOISINS_AU_MOINS, _LIGNES - prises))]}


PAGES = {EMPIRE: page_de_l_empire, EGLISE: page_de_l_eglise}


# --- Ce que le pays tranche -------------------------------------------------------------------------------------------------

def _jours(ticks) -> int:
    return max(0, ticks * _constantes.TICK_DURATION_DAYS)


def cle_d_une_election(ouverte) -> str:
    return f"election:{ouverte.vote}"


def election_ouverte(lecture, maison):
    """L'élection où ce pays a son mot à dire et n'a encore rien dit, à la veille du vote ; None sinon."""
    etat = _empire.empire_de(lecture.monde)
    ouverte = None if etat is None else etat.election
    if (ouverte is None or not _empire.est_de_l_empire(lecture, maison) or maison in ouverte.candidats or maison in ouverte.appuis
            or _jours(ouverte.vote - lecture.tick) > _empire.charger_regles().election["jours_de_la_question"]):
        return None
    presentable = _empire.refus_de_se_presenter(lecture, maison, math.inf) is None
    return ouverte if presentable or _empire.candidats(lecture) else None


def election_a_trancher(c):
    """Qui se présente, avec combien de voix ; le pays soutient l'un d'eux, se présente, ou ne dit rien."""
    ouverte = election_ouverte(c.lecture, c.maison)
    if ouverte is None:
        return
    lecture, regles, il_en_faut = c.lecture, _empire.charger_regles().election, _empire.voix_pour_elire(c.lecture)
    en_lice, choix = _en_lice(c), []
    rangees = [c.pays(f"candidat:{m}", m, signe(lecture.opinion(m, c.maison), I_OPINION), case(_dire_les_voix(len(siens)), BON if len(siens) >= il_en_faut else NORMAL, I_VOIX),
                      mene=la_page_de(m)) for m, siens in en_lice]
    rangees.append(rangee("majorite", "Pour être élu", case(_dire_les_voix(il_en_faut)), icone=I_EMPEREUR))
    for candidat, _siens in en_lice:
        soutien = _soutenir(c, candidat, libelle=f"Soutenir {le(c.nom(candidat))}")
        choix.append((soutien, [signe(-regles["appui_sceau"], I_SCEAU)]))
    if _empire.refus_de_se_presenter(lecture, c.maison, math.inf) is None:
        choix.append((_se_presenter(c), [signe(-regles["sceau"], I_SCEAU)]))
    yield decision(cle_d_une_election(ouverte), "L'élection de l'empereur", f"Les électeurs de l'Empire votent le {dire_date(ouverte.vote)}.", _jours(ouverte.vote - c.tick),
                   rangees, choix, icone=I_EMPEREUR, sinon="Vous ne soutenez personne")


def cle_d_un_concile(concile) -> str:
    return f"concile:{concile.identifiant}"


def concile_a_trancher(c):
    concile = _papes.concile_de(c.monde)
    if concile is None or _papes.refus_de_repondre_au_concile(c.monde, c.maison) is not None:
        return
    regles, ville = _empire.charger_regles().concile, _papes.concile_par_id(concile.identifiant).nom
    yield decision(cle_d_un_concile(concile), f"Le concile {de(ville)}", f"Cardinaux et évêques se réunissent {a(ville)} pour finir le Schisme. Ils vous demandent de les suivre.",
                   _papes.jours_pour_repondre(c.monde), _qui_le_suit(c, concile), [
                       (_repondre_au_concile(c, True), [signe(regles["clerge"], I_CLERGE)]), (_repondre_au_concile(c, False), [])],
                   icone=I_EGLISE, sinon="Garder votre pape")


def cle_d_une_excommunication(frappe) -> str:
    return f"excommunie:{frappe.depuis}"


def jours_pour_plier(monde, frappe) -> int:
    """Les jours où la question se pose encore ; ensuite, la page de l'Église et l'alerte suffisent."""
    return _empire.charger_regles().excommunication["jours_de_la_question"] - _jours(monde.ticks_ecoules - frappe.depuis)


def excommunication_a_trancher(c):
    """Faire pénitence, changer de pape, ou tenir bon."""
    frappe = _papes.excommunication_de(c.monde, c.maison)
    if frappe is None or jours_pour_plier(c.monde, frappe) <= 0:
        return
    regles, florins = _empire.charger_regles(), _papes.florins_de_la_penitence(c.monde, c.maison)
    rangees = [rangee(cle, nom, signe(points), icone=icone) for cle, nom, icone, points in _ce_qu_elle_change(c)]
    autres = [pape for pape in _papes.suivis(c.lecture) if pape != frappe.pape]
    choix = [(_penitence(c), [signe(-florins, I_FLORINS), jauge(_empire.RENOM, regles.excommunication["penitence_renom"]), signe(regles.excommunication["penitence_clerge"], I_CLERGE)])]
    choix += [(_reconnaitre(c, pape, libelle=f"Reconnaître {_papes.dire(c.monde, pape)}"), [signe(-regles.obedience["sceau"], I_SCEAU), signe(regles.obedience["clerge"], I_CLERGE)])
              for pape in autres]
    yield decision(cle_d_une_excommunication(frappe), "Excommunication", f"{_CAUSES[frappe.cause]}. {_le_pape(c, frappe.pape)} vous excommunie.",
                   jours_pour_plier(c.monde, frappe), rangees, choix, icone=I_CIERGE, sinon="Vous tenez bon")


def titre_a_trancher(c, demande, repondre, jours) -> dict:
    """Un prince demande un titre au pays : ce qu'il verse, ce qu'il pèse, et ce qu'il pensera de la réponse."""
    lecture, eux, nom, florins = c.lecture, demande.de, c.nom(demande.de), demande.titre["florins"]
    dit, souvenirs = _empire.dire_le_titre(c.monde, eux, demande.titre["titre"]).lower(), lecture.regles.souvenirs
    merci, amer = souvenirs[_diplomatie.TITRE_ACCORDE].points, souvenirs[_diplomatie.TITRE_REFUSE].points
    rangees = [rangee("opinion", "Vous estime", signe(lecture.opinion(eux, c.maison)), icone=I_OPINION),
               rangee("hommes", "Ses hommes", case(f"vous {nombre(lecture.hommes(c.maison))}", SOURD), case(nombre(lecture.hommes(eux)), TITRE), icone="BarreDuPays/hommes"),
               rangee("habitants", "Ses habitants", case(nombre(lecture.habitants(eux))), icone="ModesDeCarte/population")]
    return decision(f"demande:{demande.identifiant}", "Titre demandé", f"{sujet(nom)} vous {accorde(nom, 'demande', 'demandent')} le titre de {dit}, contre {_monnaie.dire_florins(florins)}.",
                    jours, rangees, [
                        (repondre(c, demande, True, f"En faire un {dit}", I_COURONNE, ligne("Vous recevez", _monnaie.dire_florins(florins), BON), compte("Son opinion de vous", merci)),
                         [signe(florins, I_FLORINS), signe(merci, I_OPINION)]),
                        (repondre(c, demande, False, "Refuser", I_NON, compte("Son opinion de vous", amer)), [signe(amer, I_OPINION)])], ecu=c.ecus.get(eux), icone=I_COURONNE)
