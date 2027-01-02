"""La diplomatie de l'IA : ce qui la retient d'attaquer, ses réponses et ses promesses, par les gestes du joueur.
Ni écriture ni aléa.

`retenues` dit ce qui empêche un pays de faire la guerre à un autre : l'IA ne la déclare que si rien ne la retient
(`ia._place_de_guerre`), et l'écran montre au joueur la même liste.

`decider` parcourt les pays qui traitent, pas les maisons de l'IA : un pays hors carte ou hors de leur vue (un
seigneur sans suzerain) s'allie aussi. La maison du joueur n'y décide rien. Un pays répond le lendemain de la demande et appelle ses alliés dès que sa
guerre est ouverte, un par jour ; le reste, il le fait au plus une fois par mois, au jour de sa part. Il cherche des
alliés contre ce qui le menace, et n'offre que les pièces qui dépassent sa réserve. Le prix d'une terre se pèse avec ses
comptes (`sim/economie_ia.py`). Les chiffres vivent dans `data/diplomatie.toml`, section `ia`.
"""
import math
import zlib

import sim.constants as _constantes
from sim import diplomatie as _diplomatie
from sim import empire as _empire
from sim import jauges as _jauges
from sim import monnaie as _monnaie
from sim import vassalite as _vassalite
from sim.capitales import cle_du_registre
from sim.ia import _jour_de_la_part, _paix_assez_longue, _pieces_au_dela_de_la_reserve
from sim.intentions import (TYPE_APPELER_AUX_ARMES, TYPE_ENVOYER_UN_CADEAU, TYPE_GARANTIR, TYPE_PROPOSER_ALLIANCE,
                            TYPE_REPONDRE_A_UNE_DEMANDE, TYPE_ROMPRE_ALLIANCE, TYPE_SE_RETIRER, pieces_prises, points_d_une_intention,
                            points_libres, points_pris, verifier_diplomatie)
from sim.raisons import REGLE_REVENDICATION, camps, treve_entre


# --- Ce qui retient d'attaquer --------------------------------------------------------

class _Dossier:
    """Une guerre que `maison` pourrait déclarer à `cible` : ce qui la retiendrait, lu une question à la fois."""

    def __init__(self, lecture, maison, cible, raison):
        self.lecture, self.maison, self.cible, self.raison = lecture, maison, cible, raison
        self.seuils, self._hommes = lecture.regles.ia, {}

    def _viendraient(self, lire) -> list:
        """Ceux dont la parole pèserait assez pour qu'ils viennent (`diplomatie.defenseurs`, `compagnons_d_attaque`)."""
        if lire not in self._hommes:
            self._hommes[lire] = [m for m, pesee in lire(self.lecture, self.maison, self.cible) if pesee["accepte"]]
        return self._hommes[lire]

    def defenseurs(self) -> list:
        return self._viendraient(_diplomatie.defenseurs)

    def _rapport(self, defenseurs=()) -> float:
        """Les hommes de son camp pour un homme de l'autre."""
        miens = sum(map(self.lecture.hommes, (self.maison, *self._viendraient(_diplomatie.compagnons_d_attaque))))
        siens = sum(map(self.lecture.hommes, (self.cible, *defenseurs)))
        return miens / siens if siens else math.inf

    def alliance(self) -> bool:
        return self.cible in self.lecture.allies(self.maison) | self.lecture.proteges(self.maison)

    def treve(self) -> bool:
        return treve_entre(self.lecture.monde, self.maison, self.cible, self.lecture.par_id) is not None

    def suzerain(self) -> bool:
        return self.lecture.lies(self.maison, self.cible) or self.lecture.du_meme_suzerain(self.maison, self.cible)

    def guerre(self) -> bool:
        return bool(self.lecture.guerres(self.maison))

    def distance(self) -> bool:
        return not self.lecture.a_portee(self.maison, self.cible)

    def opinion(self) -> bool:
        return self.lecture.opinion(self.maison, self.cible) >= self.seuils["opinion_qui_retient"]

    def forces(self) -> bool:
        return self._rapport() < self.seuils["rapport_pour_attaquer"]

    def ses_defenseurs(self) -> bool:
        return not self.forces() and self._rapport(self.defenseurs()) < self.seuils["rapport_pour_attaquer"]

    def droit(self) -> bool:
        if _diplomatie.meme_empire(self.lecture, self.maison, self.cible) is None:
            return False
        droit = _jauges.etat(self.lecture.monde, self.maison, self.lecture._regles_des_jauges)[_diplomatie.DROIT]
        return droit < self.seuils["droit_pour_rompre_la_paix"]

    def paix(self) -> bool:
        """Sa dernière guerre est trop récente. Une revendication n'attend pas ; un pays seul et bien plus faible
        fait attendre moins longtemps."""
        if self.raison.regle == REGLE_REVENDICATION:
            return False
        regles, annees = self.lecture.regles_de_guerre, self.lecture.regles_de_guerre.ia_annees_de_paix
        if self._rapport() >= self.seuils["rapport_d_une_proie"] and not self.defenseurs():
            annees = min(annees, self.seuils["annees_de_paix_d_une_proie"])
        return not _paix_assez_longue(self.lecture.monde, self.maison, regles, self.lecture.par_id, annees)


# Une question par retenue des données, dans leur ordre.
_QUESTIONS = {"alliance": _Dossier.alliance, "treve": _Dossier.treve, "suzerain": _Dossier.suzerain,
              "guerre": _Dossier.guerre, "distance": _Dossier.distance, "opinion": _Dossier.opinion,
              "forces": _Dossier.forces, "defenseurs": _Dossier.ses_defenseurs, "droit": _Dossier.droit,
              "paix": _Dossier.paix}


def retenues(lecture, maison, cible, raison) -> list:
    """Ce qui retient `maison`, qui a cette `raison` de guerre contre `cible`, de la lui déclarer aujourd'hui :
    `{regle, nom, maisons}`, dans l'ordre des données ; `maisons` : ceux qui viendraient défendre `cible`. Vide, rien
    ne la retient."""
    dossier = _Dossier(lecture, maison, cible, raison)
    return [{"regle": regle, "nom": nom, "maisons": dossier.defenseurs() if regle == "defenseurs" else []}
            for regle, nom in lecture.regles.retenues.items() if _QUESTIONS[regle](dossier)]


def rivaux_sans_retenue(lecture, maison, rivaux) -> dict:
    """Parmi ces rivaux (`raisons.rivaux`), ceux que rien ne la retient d'attaquer."""
    libres = {}
    for pays, raison in rivaux.items():
        dossier = _Dossier(lecture, maison, pays, raison)
        if not any(_QUESTIONS[regle](dossier) for regle in lecture.regles.retenues):
            libres[pays] = raison
    return libres


def convoitises(lecture, maison) -> list:
    """`(pays, sa raison, ce qui le retient)` de ceux qui auraient une raison d'attaquer la maison et une armée à portée ;
    d'abord ceux que rien ne retient, puis les plus forts."""
    trouvees = []
    for pays in lecture.pays:
        if pays == maison or lecture.lies(pays, maison) or pays in lecture.ennemis(maison):
            continue
        raison = lecture.raison_de_guerre(pays, maison)
        if raison is not None and lecture.a_portee(pays, maison):
            trouvees.append((pays, raison, retenues(lecture, pays, maison, raison)))
    return sorted(trouvees, key=lambda t: (bool(t[-1]), -lecture.hommes(t[0]), t[0]))


# --- Les gestes d'un pays --------------------------------------------------------------

def _voir(lecture, geste, maison, **champs):
    """L'intention si le dépôt l'accepterait aujourd'hui, sinon None."""
    intention = {"type": geste, "maison": maison, **champs}
    return intention if verifier_diplomatie(lecture.monde, intention, lecture)[0] is None else None


def _repondre(lecture, demande):
    """`(intention, raison)` : elle accepte ce qui ne pèse pas contre elle."""
    guerre = next((g for g in lecture.monde.guerres if g.identifiant == demande.guerre), None)
    if ((demande.sorte == _diplomatie.APPEL and guerre is None)
            or (demande.sorte == _vassalite.HOMMAGE and _vassalite.refus_de_l_hommage(lecture, demande.de, demande.a) is not None)
            or (demande.sorte == _empire.TITRE and _empire.refus_de_l_accorder(lecture, demande) is not None)):
        avis = {"accepte": False, "total": 0, "raisons": []}
    else:
        avis = _diplomatie.peser_une_demande(lecture, demande, guerre)
    regles = {(_diplomatie.ALLIANCE, True): "l_alliance_pese_assez", (_diplomatie.ALLIANCE, False): "l_alliance_ne_pese_pas_assez",
              (_diplomatie.APPEL, True): "elle_tient_sa_parole", (_diplomatie.APPEL, False): "elle_ne_vient_pas",
              (_vassalite.HOMMAGE, True): "elle_recoit_un_hommage", (_vassalite.HOMMAGE, False): "elle_refuse_un_hommage",
              (_empire.TITRE, True): "elle_accorde_un_titre", (_empire.TITRE, False): "elle_refuse_un_titre"}
    return ({"type": TYPE_REPONDRE_A_UNE_DEMANDE, "maison": demande.a, "demande": demande.identifiant,
             "accepte": avis["accepte"]},
            {"regle": regles[demande.sorte, avis["accepte"]], "cible": demande.de, "guerre": demande.guerre,
             "total": avis["total"], "raisons": avis["raisons"]})


def _appeler(lecture, guerre, maison, joueur):
    """Le premier de ceux qui lui ont promis, qu'elle n'a pas encore appelé et qui viendrait ; le joueur, lui, est
    appelé sans qu'elle présume de sa réponse."""
    promis = lecture.allies(maison) if maison == guerre.agresseur else lecture.protecteurs(maison)
    appeles = {d.a for d in lecture.monde.demandes if d.de == maison and d.guerre == guerre.identifiant}
    presents = {m for cote in camps(guerre) for m in cote}
    for cible in sorted(set(promis) - appeles - presents):
        intention = _voir(lecture, TYPE_APPELER_AUX_ARMES, maison, cible=cible, guerre=guerre.identifiant)
        if intention is None:
            continue
        avis = _diplomatie.peser_un_appel(lecture, cible, maison, guerre)
        if avis["accepte"] or cible == joueur:
            return intention, {"regle": "elle_appelle_un_allie", "cible": cible, "guerre": guerre.identifiant,
                               "total": avis["total"], "raisons": avis["raisons"]}
    return None


def _rompre(lecture, maison, _joueur):
    """Elle rompt avec l'allié ou le protégé dont elle ne pense plus que du mal, le moins aimé d'abord."""
    seuil = lecture.regles.ia["opinion_pour_rompre"]
    lies = sorted(lecture.allies(maison) | lecture.proteges(maison), key=lambda m: (lecture.opinion(maison, m), m))
    for cible in lies:
        opinion = lecture.opinion(maison, cible)
        intention = _voir(lecture, TYPE_ROMPRE_ALLIANCE, maison, cible=cible) if opinion < seuil else None
        if intention is not None:
            return intention, {"regle": "elle_rompt_une_promesse", "cible": cible, "opinion": opinion}
    return None


def _quitter_une_guerre(lecture, maison, _joueur):
    """Elle quitte la guerre d'un allié où elle ne viendrait plus du tout si on l'y appelait aujourd'hui."""
    seuil = lecture.regles.ia["appel_pour_quitter"]
    for guerre in lecture.monde.guerres:
        tete = next((tete for allie, tete, _depuis in guerre.allies if allie == maison), None)
        if tete is None:
            continue
        avis = _diplomatie.peser_un_appel(lecture, maison, tete, guerre)
        if avis["total"] < seuil:
            intention = _voir(lecture, TYPE_SE_RETIRER, maison, guerre=guerre.identifiant)
            if intention is not None:
                return intention, {"regle": "elle_quitte_la_guerre", "cible": tete, "guerre": guerre.identifiant,
                                   "total": avis["total"], "raisons": avis["raisons"]}
    return None


def _joueur_a_deranger(lecture, joueur) -> bool:
    """Vrai si le joueur peut recevoir une proposition : aucune ne l'attend, et la dernière est assez ancienne."""
    recues = [d for d in lecture.monde.demandes if d.a == joueur]
    jours = lecture.regles.ia["jours_entre_demandes"]
    return not any(d.etat == _diplomatie.EN_ATTENTE for d in recues) and all(
        (lecture.tick - d.tick) * _constantes.TICK_DURATION_DAYS >= jours for d in recues)


@_diplomatie.une_fois
def _allies_possibles(lecture, maison) -> list:
    """`(pays, ce que son alliance pèse pour elle)` : ceux qui viendraient jusqu'à elle, dont elle ne pense pas de mal,
    et avec qui elle voudrait d'une alliance."""
    seuils, trouves = lecture.regles.ia, []
    for pays in lecture.pays:
        if (pays == maison or pays in lecture.allies(maison) or lecture.lies(maison, pays)
                or not lecture.a_portee(pays, maison)
                or lecture.opinion(maison, pays) < seuils["opinion_pour_proposer"]):
            continue
        avis = _diplomatie.peser_une_alliance(lecture, pays, maison)
        if avis["accepte"]:
            trouves.append((pays, avis))
    return trouves


def _proposer(lecture, maison, joueur):
    """Parmi ceux avec qui les deux voudraient s'allier, le pays qui a le plus d'hommes."""
    if len(lecture.allies(maison)) >= lecture.regles.ia["alliances_au_plus"]:
        return None
    for pays, avis in sorted(_allies_possibles(lecture, maison), key=lambda c: (-lecture.hommes(c[0]), c[0])):
        if pays == joueur:
            if not _joueur_a_deranger(lecture, joueur):
                continue
        elif not _diplomatie.peser_une_alliance(lecture, maison, pays)["accepte"]:
            continue
        intention = _voir(lecture, TYPE_PROPOSER_ALLIANCE, maison, cible=pays)
        if intention is not None:
            return intention, {"regle": "elle_cherche_un_allie", "cible": pays, "menaces": list(lecture.menaces(maison)),
                               "total": avis["total"], "raisons": avis["raisons"]}
    return None


def _garantir(lecture, maison, _joueur):
    """Elle garantit un pays plus faible, qu'elle aime et que menace un pays qui la menace ou qu'elle combat."""
    seuils = lecture.regles.ia
    if len(lecture.proteges(maison)) >= seuils["garanties_au_plus"]:
        return None
    craints = {*lecture.menaces(maison), *lecture.ennemis(maison)}
    if not craints:
        return None
    for pays in lecture.pays:
        if (pays == maison or lecture.hommes(pays) > lecture.hommes(maison) or not lecture.a_portee(maison, pays)
                or lecture.opinion(maison, pays) < seuils["opinion_pour_garantir"]
                or craints.isdisjoint(lecture.menaces(pays))):
            continue
        intention = _voir(lecture, TYPE_GARANTIR, maison, cible=pays)
        if intention is not None:
            return intention, {"regle": "elle_protege_un_voisin", "cible": pays, "opinion": lecture.opinion(maison, pays)}
    return None


def _offrir(lecture, maison, comptes, pris=0):
    """Un cadeau à qui il ferait changer d'avis : d'abord le pays dont l'alliance ne lui manque que d'estime, le plus
    fort, puis le pays qui la menace et qu'une meilleure opinion retiendrait, le plus fort. `pris` : les pièces que ses
    autres gestes du jour prennent."""
    seuils, cadeau = lecture.regles.ia, lecture.regles.souvenirs[_diplomatie.CADEAU]
    pieces = _pieces_au_dela_de_la_reserve(lecture.monde, maison, comptes)
    pieces = None if pieces is None else pieces - pris
    if pieces is None or pieces <= 0:
        return None

    def a_portee_de_cadeaux(pays, manque) -> bool:
        """Vrai si les cadeaux qui restent à faire, jusqu'à leur borne, comblent ce qui manque à son opinion."""
        deja = sum(r["points"] for r in lecture.raisons(pays, maison) if r["regle"] == _diplomatie.CADEAU)
        return 0 < manque <= cadeau.au_plus - deja

    voulus = []
    if len(lecture.allies(maison)) < seuils["alliances_au_plus"]:
        for pays, _avis in _allies_possibles(lecture, maison):
            manque = -_diplomatie.peser_une_alliance(lecture, maison, pays)["total"] / lecture.regles.alliance["opinion"]
            if a_portee_de_cadeaux(pays, manque):
                voulus.append((0, -lecture.hommes(pays), pays, "un_cadeau_pour_une_alliance", manque))
    for pays in lecture.menaces(maison):
        manque = seuils["opinion_qui_retient"] - lecture.opinion(pays, maison)
        if pays not in lecture.ennemis(maison) and a_portee_de_cadeaux(pays, manque):
            voulus.append((1, -lecture.hommes(pays), pays, "un_cadeau_pour_la_paix", manque))
    for _rang, _hommes, pays, regle, manque in sorted(voulus):
        florins = _diplomatie.prix_du_cadeau(lecture, pays)
        intention = _voir(lecture, TYPE_ENVOYER_UN_CADEAU, maison, cible=pays) if florins <= pieces else None
        if intention is not None:
            return intention, {"regle": regle, "cible": pays, "opinion_voulue_en_plus": manque, "florins": florins,
                               "florins_au_dela_de_la_reserve": pieces}
    return None


def _faire_un_present(lecture, maison, comptes, pris=0):
    """De loin en loin, un présent à qui lui est lié par l'hommage, à un allié, sinon au pays à sa portée qu'elle estime le plus,
    de ce qui dépasse sa réserve. `pris` : les pièces que ses autres gestes du jour prennent."""
    entre = lecture.regles.ia["mois_entre_presents"]
    mois = lecture.tick // _constantes.FENETRE_FLUX_TICKS
    if mois % entre != zlib.crc32(f"present:{maison}".encode("utf-8")) % entre:
        return None
    pieces = _pieces_au_dela_de_la_reserve(lecture.monde, maison, comptes)
    pieces = None if pieces is None else pieces - pris
    if pieces is None or pieces <= 0:
        return None
    allies, ennemis = lecture.allies(maison), lecture.ennemis(maison)
    amis = sorted((not lecture.lies(maison, pays), pays not in allies, -lecture.opinion(maison, pays), pays) for pays in lecture.pays
                  if pays != maison and pays not in ennemis
                  and (pays in allies or lecture.lies(maison, pays) or lecture.a_portee(maison, pays)))
    for _lie, _allie, moins_opinion, pays in amis:
        florins = _diplomatie.prix_du_cadeau(lecture, pays)
        intention = _voir(lecture, TYPE_ENVOYER_UN_CADEAU, maison, cible=pays) if florins <= pieces else None
        if intention is not None:
            return intention, {"regle": "un_present_a_un_ami", "cible": pays, "opinion": -moins_opinion, "florins": florins,
                               "florins_au_dela_de_la_reserve": pieces}
    return None


# Au plus un par mois, le premier qui a une raison ; à défaut, un cadeau.
_GESTES_DU_MOIS = (_rompre, _quitter_une_guerre, _garantir, _proposer)


def decider(lecture, maisons, joueur, pleine=True, propositions=()) -> list:
    """Les gestes de diplomatie du jour. `maisons` : la vue des maisons de l'IA, qui donne la forme de leurs gestes au
    relevé ; `joueur` : la maison choisie ou None ; `pleine` : la fenêtre des flux est remplie. Avant, un pays ne fait
    que répondre. `propositions` : ce que l'IA a déjà décidé ce jour."""
    monde, faits, gestes = lecture.monde, set(), []
    fiches = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}
    comptes = _monnaie.charger_regles()

    def noter(maison, trouve) -> None:
        """Un pays ne dépose qu'un geste de chaque sorte par jour ; le reste attend le lendemain."""
        if trouve is None or (maison, trouve[0]["type"]) in faits:
            return
        intention, raison = trouve
        faits.add((maison, intention["type"]))
        fiche = fiches.get(maison) or {"sorte": lecture.par_id[maison].sorte, "id": maison}
        gestes.append({"maison": dict(fiche), "intention": intention, "raison": raison})

    for demande in monde.demandes:
        if (demande.etat == _diplomatie.EN_ATTENTE and demande.a != joueur and demande.tick < monde.ticks_ecoules
                and demande.sorte not in _diplomatie.MARCHES):
            noter(demande.a, _repondre(lecture, demande))
    if not pleine:
        return gestes
    for guerre in monde.guerres:
        for maison in (guerre.agresseur, guerre.defenseur):
            if maison != joueur and lecture.traite(maison):
                noter(maison, _appeler(lecture, guerre, maison, joueur))
    prises, pris = pieces_prises(monde, propositions, lecture), points_pris(monde, propositions)

    def payable(maison, trouve) -> bool:
        """Ses points paient ce geste, une fois payé ce qu'elle a déjà décidé ce jour."""
        libres = points_libres(monde, maison)
        return all(points <= libres[reserve] - pris.get(maison, {}).get(reserve, 0)
                   for reserve, points in points_d_une_intention(monde, trouve[0]).items())

    for maison in (m.id for m in monde.maisons if _jour_de_la_part(m.id, monde.ticks_ecoules)):
        if maison != joueur and maison in lecture.pays:
            trouves = filter(None, (geste(lecture, maison, joueur) for geste in _GESTES_DU_MOIS))
            noter(maison, next((trouve for trouve in trouves if payable(maison, trouve)), None)
                  or _offrir(lecture, maison, comptes, prises.get(maison, 0))
                  or _faire_un_present(lecture, maison, comptes, prises.get(maison, 0)))
    return gestes
