"""Ce qu'un pays de l'IA fait de ses trois ordres et de ses lois, par les gestes du joueur. Ni écriture ni aléa.

Une fois par mois, au jour de sa part, il fait au plus un geste, le premier qui a une raison : accorder un privilège à un
ordre qui lui échappe, reprendre celui d'un ordre qui l'aime assez pour le supporter, donner la prochaine loi. Son chef y met
son caractère : un prince dur n'accorde rien, reprend, et choisit la loi qui sert son pouvoir ; un autre, celle qui fâche le
moins. Aucun ne donne celle qui jetterait contre lui un ordre ou trop de ses vassaux. Il garde de quoi payer la prochaine loi (`a_garder`, que lit ce que `sim/ia.py` dépense dans ses provinces). Les
seuils vivent dans `data/ordres.toml`, section `ia`.
"""
import math

import sim.constants as _constantes
from sim import famille as _famille
from sim import gestes_d_etat as _gestes
from sim import intentions as _intentions
from sim import jauges as _jauges
from sim import lois as _lois
from sim import ordres as _ordres
from sim import vassalite as _vassalite
from sim.capitales import cle_du_registre
from sim.ia import _jour_de_la_part


def est_dur(monde, maison) -> bool:
    """Vrai quand le chef de cette maison a le caractère qui n'accorde rien."""
    chef = _famille.chef_de(monde, maison)
    return chef is not None and _ordres.charger_regles().ia["dur"] in chef.traits


def _se_supporte(lecture, maison, loi) -> bool:
    """Vrai quand aucun ordre à qui la loi déplaît n'en deviendrait mécontent, et que presque tous les gens de ses vassaux
    garderaient un seigneur qui le sert."""
    regles = _ordres.charger_regles()
    if any(points < 0 and lecture.loyaute(maison, ordre) + points <= regles.seuils["mecontent"]
           for ordre, points in loi.loyaute.items() if ordre in lecture.poids_des_ordres(maison)):
        return False
    points, refuse = loi.loyaute.get(_ordres.NOBLESSE, 0), _vassalite.charger_regles().seuils["refuse"]
    if points >= 0:
        return True
    gens = {vassal: lecture.habitants(vassal) for vassal in lecture.vassaux(maison)}
    perdus = sum(n for vassal, n in gens.items() if lecture.humeur(vassal) + points < refuse)
    return perdus < regles.ia["part_qui_refuserait"] * sum(gens.values()) or not perdus


def prochaine_loi(lecture, maison, domaine) -> str | None:
    """La loi de ce domaine que ce prince donnera : la première des données pour un prince dur, sinon celle qui déplaît le
    moins aux ordres, chacun comptant pour ce qu'il tient du pays et tant qu'il n'est pas déjà fidèle. None quand il n'en
    reste pas, que ses ordres s'opposent à toutes, ou qu'il attend que son pays les supporte."""
    lois, donnees = _lois.charger_regles().lois, _lois.donnees_par(lecture.monde, maison)
    ouvertes = [loi for loi in lois.values() if loi.domaine == domaine and loi.identifiant not in donnees
                and loi.contre not in donnees and (loi.apres is None or loi.apres in donnees)
                and _ordres.qui_s_oppose(lecture, maison, loi.loyaute) is None and _se_supporte(lecture, maison, loi)]
    if not ouvertes:
        return None
    if est_dur(lecture.monde, maison):
        return ouvertes[0].identifiant
    seuil = _ordres.charger_regles().seuils["fidele"]
    a_menager = {ordre: poids for ordre, poids in lecture.poids_des_ordres(maison).items() if lecture.loyaute(maison, ordre) < seuil}
    return max(ouvertes, key=lambda loi: math.fsum(loi.loyaute.get(o, 0) * poids for o, poids in a_menager.items())).identifiant


def a_garder(lecture, maison, domaine) -> float:
    """Les points de cette réserve qu'il garde pour sa prochaine loi : tout son prix dès qu'il l'a, sinon d'autant plus que la
    dernière est loin, et tout au bout de `annees_entre_deux_lois`."""
    if _lois.lois_de(lecture.monde) is None or not lecture.traite(maison):
        return 0.0
    loi = prochaine_loi(lecture, maison, domaine)
    if loi is None:
        return 0.0
    lois, donnees, cout = _lois.charger_regles().lois, _lois.donnees_par(lecture.monde, maison), _lois.cout(lecture.monde, maison, loi)
    if _jauges.etat(lecture.monde, maison, lecture._regles_des_jauges)[domaine] >= cout:
        return cout
    derniere = max((tick for donnee, tick in donnees.items() if lois[donnee].domaine == domaine), default=0)
    delai = _ordres.charger_regles().ia["annees_entre_deux_lois"] * _constantes.CALENDAR_DAYS_PER_YEAR
    passes = (lecture.tick - derniere) * _constantes.TICK_DURATION_DAYS
    return cout * min(1.0, passes / delai)


def _voir(lecture, maison, sorte, **champs) -> dict | None:
    """L'intention si le dépôt l'accepterait aujourd'hui, sinon None."""
    intention = {"type": sorte, "maison": maison, **champs}
    return intention if _gestes.verifier(lecture.monde, intention, lecture)[0] is None else None


def _privilege(lecture, maison, choisir, accorde, regle):
    """Le premier geste permis sur un privilège des ordres que `choisir` retient, du moins loyal au plus loyal."""
    regles, tenus = _ordres.charger_regles(), _ordres.privileges_de(lecture.monde, maison)
    for loyaute, ordre in sorted((lecture.loyaute(maison, o), o) for o in lecture.poids_des_ordres(maison)):
        if not choisir(loyaute, regles.ia):
            continue
        for privilege in (p.identifiant for p in regles.privileges.values() if p.ordre == ordre and (p.identifiant in tenus) != accorde):
            intention = _voir(lecture, maison, _gestes.ACCORDER_A_UN_ORDRE, privilege=privilege, accorde=accorde)
            if intention is not None:
                return intention, {"regle": regle, "ordre": ordre, "loyaute": loyaute}
    return None


def _gagner(lecture, maison):
    """Un ordre lui échappe : elle lui accorde un privilège, avant qu'il ne se fâche."""
    if est_dur(lecture.monde, maison):
        return None
    return _privilege(lecture, maison, lambda loyaute, ia: loyaute <= ia["loyaute_a_gagner"], True, "elle_gagne_un_ordre")


def _reprendre(lecture, maison):
    """Un prince dur reprend le privilège d'un ordre qui l'aime assez pour le supporter."""
    if not est_dur(lecture.monde, maison):
        return None
    return _privilege(lecture, maison, lambda loyaute, ia: loyaute >= ia["loyaute_pour_reprendre"], False, "elle_reprend_un_privilege")


def _donner_une_loi(lecture, maison, prises):
    """La loi suivante d'un de ses domaines, dès que sa réserve la paie en plus de ce qu'y prennent ses autres gestes du jour."""
    for domaine in _lois.charger_regles().domaines:
        loi = prochaine_loi(lecture, maison, domaine)
        intention = loi and _voir(lecture, maison, _gestes.DONNER_UNE_LOI, loi=loi)
        if intention:
            cout = _lois.cout(lecture.monde, maison, loi)
            if _jauges.etat(lecture.monde, maison, lecture._regles_des_jauges)[domaine] - prises.get(domaine, 0) >= cout:
                return intention, {"regle": "elle_donne_une_loi", "cout": cout}
    return None


def decider(lecture, maisons, joueur, pleine, propositions=()) -> list:
    """`[{maison, intention, raison}]`, `maisons` étant celles que mène l'IA. `pleine` : la fenêtre des flux est pleine ;
    `propositions` : ce qu'elle a déjà décidé ce jour."""
    monde = lecture.monde
    if not pleine or _ordres.ordres_de(monde) is None or _lois.lois_de(monde) is None:
        return []
    fiches, decisions = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}, []
    pris = _intentions.points_pris(monde, propositions)
    for maison in lecture.pays:
        if maison == joueur or not _jour_de_la_part(maison, monde.ticks_ecoules):
            continue
        decision = (_gagner(lecture, maison) or _reprendre(lecture, maison)
                    or _donner_une_loi(lecture, maison, pris.get(maison, {})))
        if decision is not None:
            intention, raison = decision
            decisions.append({"maison": dict(fiches.get(maison) or {"sorte": lecture.par_id[maison].sorte, "id": maison}),
                              "intention": intention, "raison": raison})
    return decisions
