"""Ce qu'un pays de l'IA fait de l'Empire et de l'Église, par les gestes du joueur. Ni écriture ni aléa.

Le jour de sa part, il fait un geste au plus, le premier qui lui sert : dire s'il suit le concile, se faire absoudre, demander un
titre qu'on lui accorderait, se présenter à l'Empire quand assez d'électeurs voteraient pour lui, soutenir le candidat qu'il
préfère, changer de pape pour celui de ses alliés et de ses voisins ; sans pape, il revient à celui qu'il a quitté quand son clergé
lui en veut. Un prince cassant ne fait pas pénitence : il change de pape. Il garde ses pièces au-delà de sa réserve, et son Sceau
pour l'Empire ou le titre qu'il attend (`a_garder`, que lisent les autres modules de l'IA). Les seuils vivent dans
`data/empire.toml`, section `ia`.
"""
import math

from sim import diplomatie as _diplomatie
from sim import empire as _empire
from sim import famille as _famille
from sim import gestes_d_empire as _gestes
from sim import intentions as _intentions
from sim import monnaie as _monnaie
from sim import papes as _papes
from sim.capitales import cle_du_registre
from sim.ia import _jour_de_la_part
from sim.vassalite import _ticks

_AMBITIEUX = "ambitieux"


def _traits(monde, maison) -> frozenset:
    personne = _famille.gouvernant(monde, maison)
    return frozenset() if personne is None else frozenset(personne.traits)


def ses_voix(lecture, maison) -> int:
    """Les électeurs, elle exceptée, qui voteraient pour elle plutôt que pour ceux qui se sont présentés ; 0 quand elle ne peut pas
    se présenter, ses points mis à part, ou n'y pense pas : hors de l'Empire, seul un ambitieux y pense."""
    if (_empire.empire_de(lecture.monde).election is None
            or not (_empire.est_de_l_empire(lecture, maison) or _AMBITIEUX in _traits(lecture.monde, maison))
            or _empire.refus_de_se_presenter(lecture, maison, math.inf) is not None):
        return 0
    presents = _empire.candidats(lecture)

    def pese(electeur, candidat) -> float:
        return _empire.peser_un_candidat(lecture, electeur, candidat)["total"]

    return sum(pese(e, maison) > max((0.0, *(pese(e, m) for m in presents))) for e in _empire.electeurs(lecture) if e != maison)


def titre_en_vue(lecture, maison, sceau=math.inf, florins=math.inf) -> tuple:
    """`(titre, qui l'accorde)` : le titre suivant quand tout y est et que celui qui l'accorde dirait oui ; `(None, None)` sinon.
    `sceau` et `florins` : ce que la maison a de libre, sans compte par défaut."""
    titre = _empire.titre_suivant(lecture.monde, maison)
    if titre is None or _empire.refus_d_un_titre(lecture, maison, titre, sceau, florins) is not None:
        return None, None
    _refus, qui = _empire.qui_l_accorde(lecture, maison, titre)
    if isinstance(qui, str):
        demande = _diplomatie.Demande(0, _empire.TITRE, maison, qui, lecture.tick, titre={"titre": titre, "florins": 0})
        if not _empire.peser_un_titre(lecture, demande)["accepte"]:
            return None, None
    return titre, qui


def a_garder(lecture, maison) -> float:
    """Le Sceau que ce prince garde : de quoi se présenter à l'Empire quand assez d'électeurs le voudraient, sinon le prix du titre
    qu'on lui accorderait."""
    if _empire.empire_de(lecture.monde) is None or not lecture.traite(maison):
        return 0
    regles = _empire.charger_regles()
    if ses_voix(lecture, maison) >= regles.ia["voix_au_moins"]:
        return regles.election["sceau"]
    titre, _qui = titre_en_vue(lecture, maison)
    return 0 if titre is None else regles.demandes[titre]["sceau"]


class _Prince:
    """Un pays le jour de sa part : le caractère de qui gouverne, et ce qu'il a de libre ; `aise` : son Sceau au-delà de ce qu'il
    garde toujours."""

    def __init__(self, lecture, maison, joueur, sceau, florins):
        self.lecture, self.monde, self.maison, self.joueur = lecture, lecture.monde, maison, joueur
        self.regles, self.sceau, self.florins = _empire.charger_regles(), sceau, florins
        self.aise, self.traits = sceau - self.regles.ia["sceau_garde"], _traits(self.monde, maison)

    def geste(self, type_, regle, **champs) -> tuple:
        cible = next(iter(champs.values()), None)
        return {"type": type_, "maison": self.maison, **champs}, {"regle": regle, "cible": cible}


def _au_concile(p):
    """Elle laisse passer un mois, le temps d'entendre ses alliés, puis dit si elle suit le concile."""
    concile = _papes.concile_de(p.monde)
    if (concile is None or p.lecture.tick - concile.ouvert < _ticks(p.regles.concile["jours_de_reflexion"])
            or _papes.refus_de_repondre_au_concile(p.monde, p.maison) is not None):
        return None
    avis = _papes.peser_le_concile(p.lecture, p.maison)
    intention, raison = p.geste(_gestes.REPONDRE_AU_CONCILE, "elle_suit_le_concile" if avis["accepte"] else "elle_garde_son_pape", suit=avis["accepte"])
    return intention, {**raison, "cible": concile.identifiant, "total": avis["total"], "raisons": avis["raisons"]}


def _opinion_gagnee(p, pape) -> float:
    """Ce que reconnaître ce pape lui rendrait d'opinion chez ceux qui comptent, moins ce qu'il lui en coûterait."""
    lecture, points = p.lecture, -p.lecture.regles.raisons["autre_obedience"].points
    comptent = {*lecture.allies(p.maison), *lecture.menaces(p.maison), *(m for m in lecture.pays if lecture.se_touchent(p.maison, m))} - {p.maison}
    leurs = [sien for sien in (_papes.pape_de(p.monde, m) for m in comptent) if sien is not None]
    ici = _papes.pape_de(p.monde, p.maison)
    fache = 0 if ici is None else sum(sien != ici for sien in leurs)
    return points * (fache - sum(sien != pape for sien in leurs))


def _un_autre_pape(p, seuil=None):
    """Le pape qui lui rendrait le plus d'opinion ; `seuil` : ce qu'il faut y gagner, None pour un excommunié, qui prend le meilleur."""
    voulus = [(_opinion_gagnee(p, pape), pape) for pape in _papes.suivis(p.lecture)
              if _papes.refus_de_reconnaitre(p.lecture, p.maison, pape, p.aise) is None]
    if not voulus:
        return None
    gagne, pape = max(voulus, key=lambda v: v[0])
    if seuil is not None and gagne < seuil:
        return None
    intention, raison = p.geste(_gestes.RECONNAITRE_UN_PAPE, "elle_change_de_pape", pape=pape)
    return intention, {**raison, "opinion": gagne}


def _absoudre(p):
    """Excommuniée, elle paie sa pénitence quand sa réserve le permet, ou change de pape si son prince ne plie jamais."""
    if not _papes.est_excommunie(p.monde, p.maison):
        return None
    if p.traits & set(p.regles.ia["jamais_de_penitence"]):
        return _un_autre_pape(p)
    if _papes.refus_de_la_penitence(p.lecture, p.maison, p.florins) is not None:
        return None
    return p.geste(_gestes.FAIRE_PENITENCE, "elle_fait_penitence")


def _un_titre(p):
    """Le titre suivant, quand tout y est et que celui qui l'accorde dirait oui."""
    titre, qui = titre_en_vue(p.lecture, p.maison, p.sceau, p.florins)
    if titre is None:
        return None
    if qui == p.joueur:
        from sim.diplomatie_ia import _joueur_a_deranger
        if not _joueur_a_deranger(p.lecture, p.joueur):
            return None
    return p.geste(_gestes.DEMANDER_UN_TITRE, "elle_demande_un_titre", titre=titre)


def _a_l_empire(p):
    """Elle se présente quand assez d'électeurs la voudraient ; à la fin elle soutient le candidat qu'elle préfère. Un électeur a déjà
    sa voix."""
    ouverte, regles = _empire.empire_de(p.monde).election, p.regles
    if ouverte is None:
        return None
    voix = ses_voix(p.lecture, p.maison)
    if voix >= regles.ia["voix_au_moins"] and _empire.refus_de_se_presenter(p.lecture, p.maison, p.sceau) is None:
        intention, raison = p.geste(_gestes.SE_PRESENTER, "elle_se_presente_a_l_empire")
        return intention, {**raison, "voix": voix}
    if (not _empire.est_de_l_empire(p.lecture, p.maison) or p.maison in _empire.electeurs(p.lecture)
            or ouverte.vote - p.lecture.tick > _ticks(regles.election["jours_de_la_question"])):
        return None
    aimes = [(p.lecture.opinion(p.maison, m), m) for m in _empire.candidats(p.lecture)]
    opinion, prefere = max(aimes, key=lambda a: a[0], default=(0, None))
    if (opinion < regles.ia["opinion_pour_soutenir"] or prefere is None
            or _empire.refus_de_soutenir(p.lecture, p.maison, prefere, p.aise) is not None):
        return None
    return p.geste(_gestes.SOUTENIR_UN_CANDIDAT, "elle_soutient_un_candidat", candidat=prefere)


def _de_leur_cote(p):
    """Le pape de ceux qui comptent pour elle. Sans pape, celui qu'elle a quitté, quand son clergé pense trop peu de bien d'elle."""
    if not _papes.est_catholique(p.monde, p.maison):
        return None
    if _papes.pape_de(p.monde, p.maison) is not None:
        return _un_autre_pape(p, p.regles.ia["opinion_gagnee"])
    if p.lecture.loyaute(p.maison, _papes.CLERGE) >= p.regles.ia["clerge_sans_pape"]:
        return None
    quitte = _papes.eglise_de(p.monde).quittes.get(p.maison)
    if quitte is None or _papes.refus_de_reconnaitre(p.lecture, p.maison, quitte, p.aise) is not None:
        return _un_autre_pape(p)
    return p.geste(_gestes.RECONNAITRE_UN_PAPE, "elle_revient_a_son_pape", pape=quitte)


_GESTES = (_au_concile, _absoudre, _un_titre, _a_l_empire, _de_leur_cote)


def decider(lecture, maisons, joueur, pleine, propositions=()) -> list:
    """`[{maison, intention, raison}]`, `maisons` étant celles que mène l'IA. `pleine` : la fenêtre des flux est pleine ;
    `propositions` : ce qu'elle a déjà décidé ce jour."""
    monde, tick = lecture.monde, lecture.tick
    if not pleine or _empire.empire_de(monde) is None or _papes.eglise_de(monde) is None or _monnaie.monnaie_de(monde) is None:
        return []
    leur_jour = [m for m in lecture.pays if m != joueur and _jour_de_la_part(m, tick)]
    if not leur_jour:
        return []
    fiches, comptes = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}, _monnaie.charger_regles()
    pris, pieces, decisions = _intentions.points_pris(monde, propositions), _intentions.pieces_prises(monde, propositions, lecture), []
    for maison in leur_jour:
        sceau = _intentions.points_libres(monde, maison)[_empire.SCEAU] - pris.get(maison, {}).get(_empire.SCEAU, 0)
        reserve = comptes.ia["mois_de_reserve"] * _monnaie.depenses_courantes(monde, maison, comptes)
        prince = _Prince(lecture, maison, joueur, sceau, _intentions.pieces_libres(monde, maison) - pieces.get(maison, 0) - reserve)
        decision = next(filter(None, (geste(prince) for geste in _GESTES)), None)
        if decision is not None:
            intention, raison = decision
            decisions.append({"maison": dict(fiches.get(maison) or {"sorte": lecture.par_id[maison].sorte, "id": maison}),
                              "intention": intention, "raison": raison})
    return decisions
