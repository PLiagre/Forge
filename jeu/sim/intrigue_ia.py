"""Ce qu'un pays de l'IA mène en secret, et ce qu'il fait d'une intrigue découverte chez lui, par les gestes du joueur. Ni
écriture ni aléa.

Il répond le lendemain d'une découverte. Il ne pense à intriguer qu'un mois par an, le sien, et laisse passer des années entre
deux intrigues, plus ou moins selon le caractère de qui gouverne ; un prince loyal ou craintif n'en mène pas. Il prend la première
qui lui servirait : un droit sur une proie que seul ce droit le retient d'attaquer ; puis, là où il a un homme, la brouille qui
romprait une alliance, le vassal que son appui ferait se dérober, l'homme du sang qui réclamerait la place ; sinon, il place un
homme chez un pays qui le menace ou qu'il n'aime pas. Il ne la commence que si ses points, ses pièces au-delà de sa réserve
et le risque le permettent. Les seuils vivent dans `data/intrigue.toml`, section `ia`.
"""
import zlib

import sim.constants as _constantes
from sim import empire_ia as _empire_ia
from sim import famille as _famille
from sim import gestes_d_intrigue as _gestes
from sim import intentions as _intentions
from sim import intrigue as _intrigue
from sim import monnaie as _monnaie
from sim import vassalite as _vassalite
from sim.capitales import cle_du_registre
from sim.ia import _jour_de_la_part
from sim.raisons import REGLE_REVENDICATION, Raison
from sim.vassalite import _ticks

_MOIS_DE_L_ANNEE = 12


def _traits(monde, maison) -> frozenset:
    """Le caractère de qui gouverne la maison."""
    personne = _famille.gouvernant(monde, maison)
    return frozenset() if personne is None else frozenset(personne.traits)


def _dechiffrer(maison, mot, borne) -> int:
    """Un entier de 0 à `borne` exclu, tiré de l'identifiant de la maison sans hash salé."""
    return zlib.crc32(f"{mot}:{maison}".encode("utf-8")) % borne


# --- Répondre à une intrigue découverte --------------------------------------------------------------

def _repondre(lecture, trouvee, joueur, pris) -> tuple:
    """Se faire payer de qui la craint, sinon retourner l'agent quand c'est dans son caractère et qu'elle a du Sceau de
    reste, sinon dénoncer. Elle ne demande jamais de pièces au joueur."""
    monde, regles = lecture.monde, _intrigue.charger_regles()
    sceau = _intentions.points_libres(monde, trouvee.victime)["sceau"] - pris.get("sceau", 0)

    def permise(reponse, points) -> bool:
        return _intrigue.refus_d_une_reponse(lecture, trouvee, reponse, points) is None

    if trouvee.coupable != joueur and permise(_intrigue.REPARATION, sceau):
        choix = _intrigue.REPARATION
    elif _traits(monde, trouvee.victime) & set(regles.ia["retourne"]) and permise(_intrigue.RETOURNER, sceau - regles.ia["sceau_garde"]):
        choix = _intrigue.RETOURNER
    else:
        choix = _intrigue.DENONCER
    return ({"type": _gestes.REPONDRE_A_UNE_INTRIGUE, "maison": trouvee.victime, "coupable": trouvee.coupable, "reponse": choix},
            {"regle": f"elle_repond:{choix}", "cible": trouvee.coupable, "intrigue": trouvee.sorte})


# --- En mener une ----------------------------------------------------------------------------------------

class _Prince:
    """Un pays qui pense à intriguer ce mois-ci : ce qu'il a de libre, et ceux contre qui il peut."""

    def __init__(self, lecture, maison, joueur, sceau, florins):
        self.lecture, self.monde, self.maison, self.joueur = lecture, lecture.monde, maison, joueur
        self.sceau, self.florins, self.regles = sceau, florins, _intrigue.charger_regles()
        self.hommes = _intrigue.hommes_de(self.monde, maison)

    def vise(self, cible) -> bool:
        """Vrai pour un pays contre qui il intriguerait : ni ami, ni lié ; le joueur, une fois de temps en temps."""
        return (cible not in self.lecture.allies(self.maison) and self.lecture.opinion(self.maison, cible) <= self.regles.ia["opinion_au_plus"]
                and _intrigue.refus_d_une_cible(self.lecture, self.maison, cible) is None
                and (cible != self.joueur or _joueur_a_viser(self.monde, self.maison, self.joueur, self.regles.ia)))

    def mener(self, sorte, cible, objet=None) -> tuple | None:
        """Le geste, si le dépôt l'accepte, que ses moyens le portent jusqu'au bout et que le risque lui convient."""
        lu = _intrigue.devis(self.lecture, self.maison, sorte, cible)
        mois = _ticks(lu.jours) / _constantes.FENETRE_FLUX_TICKS
        if lu.risque > self.regles.ia["risque_au_plus"] or lu.florins * mois > self.florins:
            return None
        if _intrigue.refus(self.lecture, self.maison, sorte, cible, objet, self.sceau, self.florins) is not None:
            return None
        return ({"type": _gestes.MENER_UNE_INTRIGUE, "maison": self.maison, "sorte": sorte, "cible": cible, "sujet": objet},
                {"regle": f"elle_intrigue:{sorte}", "cible": cible, "risque": lu.risque})


def _joueur_a_viser(monde, maison, joueur, ia) -> bool:
    """Vrai si nul n'intrigue déjà contre le joueur, qu'aucun autre n'a d'homme à sa cour, et que la dernière découverte est
    assez ancienne : un seul prince à la fois lui veut du mal en secret."""
    etat, garde = _intrigue.intrigues_de(monde), _ticks(ia["annees_apres_une_decouverte"] * _constantes.CALENDAR_DAYS_PER_YEAR)
    return (all(a.cible != joueur for a in etat.affaires.values())
            and all(joueur not in siens for m, siens in etat.hommes.items() if m != maison)
            and all(d.victime != joueur or monde.ticks_ecoules - d.tick >= garde for d in etat.decouvertes))


def _un_droit(p):
    """La terre la plus peuplée d'une proie que rien ne la retiendrait d'attaquer si elle y avait un droit."""
    from sim.diplomatie_ia import retenues
    lecture, trouvees = p.lecture, []
    fictive = Raison(REGLE_REVENDICATION, "")
    for cible in lecture.pays:
        if cible == p.maison or not lecture.se_touchent(p.maison, cible) or (p.maison, cible) in lecture.revendications or not p.vise(cible):
            continue
        reelle = lecture.raison_de_guerre(p.maison, cible)
        if (reelle is not None and not retenues(lecture, p.maison, cible, reelle)) or retenues(lecture, p.maison, cible, fictive):
            continue
        trouvees += [(p.monde.cells[cid].population, -cid, cible) for cid in _intrigue.terres_a_reclamer(lecture, p.maison, cible)[:1]]
    for _habitants, cid, cible in sorted(trouvees, reverse=True):
        geste = p.mener(_intrigue.DROIT, cible, -cid)
        if geste is not None:
            return geste
    return None


def _une_brouille(p):
    """Là où elle a un homme, l'allié le plus fort que la brouille ferait rompre."""
    points = p.lecture.regles.souvenirs["brouille"].points
    seuil = p.lecture.regles.ia["opinion_pour_rompre"]
    for cible in filter(p.vise, sorted(p.hommes)):
        for allie in _intrigue.allies_a_brouiller(p.lecture, p.maison, cible):
            if min(p.lecture.opinion(cible, allie), p.lecture.opinion(allie, cible)) + points < seuil:
                return p.mener(_intrigue.BROUILLE, cible, allie)
    return None


def _un_mecontent(p):
    """Là où elle a un homme, le vassal le plus peuplé qui refuserait ses devoirs si elle l'appuyait."""
    points, seuil = p.lecture.regles.souvenirs["appui_etranger"].points, _vassalite.charger_regles().seuils["refuse"]
    for cible in filter(p.vise, sorted(p.hommes)):
        prets = [v for v in _intrigue.vassaux_a_soutenir(p.lecture, p.maison, cible) if seuil < p.lecture.humeur(v) and p.lecture.humeur(v) + points <= seuil]
        if prets:
            return p.mener(_intrigue.MECONTENT, cible, min(prets, key=lambda v: (-p.lecture.habitants(v), v)))
    return None


def _un_pretendant(p):
    """Là où elle a un homme, le premier du sang qui réclamerait la place."""
    for cible in filter(p.vise, sorted(p.hommes)):
        for personne in _intrigue.pretendants_a_soutenir(p.lecture, p.maison, cible)[:1]:
            return p.mener(_intrigue.PRETENDANT, cible, personne)
    return None


def _un_homme(p):
    """Un homme chez celui qui la menace, ou chez un voisin qu'elle n'aime pas, le moins aimé d'abord ; un seul lui suffit."""
    seuil, lecture = p.regles.ia["opinion_pour_un_homme"], p.lecture
    if p.hommes:
        return None
    menaces = set(lecture.menaces(p.maison))
    voulus = [m for m in lecture.pays if m != p.maison and (m in menaces or lecture.se_touchent(p.maison, m)
                                                            and lecture.opinion(p.maison, m) <= seuil) and p.vise(m)]
    return p.mener(_intrigue.HOMME, min(voulus, key=lambda m: (lecture.opinion(p.maison, m), m))) if voulus else None


_INTRIGUES = (_un_droit, _une_brouille, _un_mecontent, _un_pretendant, _un_homme)


def _y_pense(monde, maison, ia) -> bool:
    """Vrai le mois de l'année où elle y pense, assez longtemps après sa dernière intrigue. Celui qui n'en a pas encore mené
    fait comme si la sienne datait d'avant 1400, chacun d'un autre jour."""
    tick, traits = monde.ticks_ecoules, _traits(monde, maison)
    if tick // _constantes.FENETRE_FLUX_TICKS % _MOIS_DE_L_ANNEE != _dechiffrer(maison, _intrigue.SOURCE, _MOIS_DE_L_ANNEE) or traits & set(ia["jamais"]):
        return False
    annees = min((ia["caracteres"][trait] for trait in traits if trait in ia["caracteres"]), default=ia["annees_entre"])
    attente = _ticks(annees * _constantes.CALENDAR_DAYS_PER_YEAR)
    derniere = _intrigue.intrigues_de(monde).dernieres.get(maison, -_dechiffrer(maison, "derniere", attente))
    return tick - derniere >= attente


def _une_intrigue(lecture, maison, joueur, comptes, points, pieces) -> tuple | None:
    monde, regles = lecture.monde, _intrigue.charger_regles()
    if _intrigue.affaire_de(monde, maison) is not None or not _y_pense(monde, maison, regles.ia):
        return None
    garde = max(regles.ia["sceau_garde"], _empire_ia.a_garder(lecture, maison))
    sceau = _intentions.points_libres(monde, maison)["sceau"] - points.get("sceau", 0) - garde
    reserve = comptes.ia["mois_de_reserve"] * _monnaie.depenses_courantes(monde, maison, comptes)
    florins = _intentions.pieces_libres(monde, maison) - pieces - reserve
    if sceau < min(sorte.sceau for sorte in regles.sortes.values()) or florins <= 0:
        return None
    prince = _Prince(lecture, maison, joueur, sceau, florins)
    return next(filter(None, (chercher(prince) for chercher in _INTRIGUES)), None)


def decider(lecture, maisons, joueur, pleine, propositions=()) -> list:
    """`[{maison, intention, raison}]`, `maisons` étant celles que mène l'IA. `pleine` : la fenêtre des flux est pleine ;
    `propositions` : ce qu'elle a déjà décidé ce jour."""
    monde, tick = lecture.monde, lecture.tick
    etat = _intrigue.intrigues_de(monde)
    if not pleine or etat is None or _monnaie.monnaie_de(monde) is None:
        return []
    attendues = {}
    for trouvee in etat.decouvertes:
        if trouvee.reponse is None and trouvee.victime != joueur and trouvee.tick < tick:
            attendues.setdefault(trouvee.victime, trouvee)
    leur_jour = [m for m in lecture.pays if m != joueur and _jour_de_la_part(m, tick)]
    if not attendues and not leur_jour:
        return []
    fiches, decisions, comptes = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}, [], _monnaie.charger_regles()
    pris, pieces = _intentions.points_pris(monde, propositions), _intentions.pieces_prises(monde, propositions, lecture)

    def noter(maison, decision) -> None:
        if decision is not None:
            intention, raison = decision
            decisions.append({"maison": dict(fiches.get(maison) or {"sorte": lecture.par_id[maison].sorte, "id": maison}),
                              "intention": intention, "raison": raison})

    for victime, trouvee in sorted(attendues.items()):
        noter(victime, _repondre(lecture, trouvee, joueur, pris.get(victime, {})))
    for maison in leur_jour:
        if maison not in attendues:
            noter(maison, _une_intrigue(lecture, maison, joueur, comptes, pris.get(maison, {}), pieces.get(maison, 0)))
    return decisions
