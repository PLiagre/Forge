"""Ce que l'IA fait des siens (MODELE.md, « La famille »), par les intentions du joueur et jamais pour la maison du joueur.

Chaque jour, elle répond aux demandes en mariage faites à ses maisons, et met le chef d'une maison à la tête de son armée
quand un fils lui succéderait. Au jour du mois de chaque maison suivie, elle
répond à la succession contestée de cette maison, puis fait un seul geste : quitter le partage quand son Droit le permet, à
défaut donner une charge vide au conseil, à défaut marier l'un des siens, à défaut confier un enfant à un meilleur maître
que le parent qui l'élève, à défaut remplacer un conseiller par un bien meilleur. En plus de ce geste, elle en fait au plus un
envers sa cour (`sim.cour_ia`).
"""
import math
from dataclasses import replace

import sim.constants as _constantes
from sim import complot as _complot
from sim import conseil as _conseil
from sim import cour as _cour
from sim import cour_ia as _cour_ia
from sim import evenements as _evenements
from sim import famille as _famille
from sim import famille_vie as _vie
from sim import foncier as _foncier
from sim import gages as _gages
from sim import gestes_de_la_famille as _gestes
from sim import heritage as _heritage
from sim import jauges as _jauges
from sim import succession as _succession
from sim.diplomatie import EN_ATTENTE
from sim import mariage as _mariage
from sim.capitales import cle_du_registre

REGLE_DU_MEILLEUR_MAITRE = "un_maitre_meilleur_que_le_parent"
REGLE_DE_LA_REPONSE = "ce_que_pese_la_demande"
REGLE_DU_MARIAGE = "un_parti_pour_les_siens"
REGLE_DU_PETIT_PARTI = "un_petit_parti"
REGLE_DE_LA_CHARGE_VIDE = "une_charge_vide"
REGLE_DU_MEILLEUR_CONSEILLER = "un_bien_meilleur_conseiller"
REGLE_DE_LA_TERRE_DONNEE = "assez_de_terres_pour_en_donner"
REGLE_DU_SILENCE = "de_quoi_payer_son_silence"
REGLE_DE_L_EXIL = "ni_terre_ni_florins"
REGLE_DE_LA_LOI = "un_partage_qu_elle_peut_finir"
REGLE_DU_CHEF_A_L_ARMEE = "un_bon_chef_et_un_fils_derriere_lui"
_HERITIERS_QUI_LAISSENT_PARTIR = ("fils", "petit_enfant")
_FILS_QUI_PARTAGENT = 2


def _somme(monde, individu) -> int:
    """Ce que vaut un maître : la somme de ses compétences."""
    return sum(_famille.competences(individu, monde.ticks_ecoules, _vie.regles_des_jauges()).values())


def _sans_tuteur(monde, enfant) -> float:
    """Ce que l'enfant gagnerait sans tuteur : la somme du parent qui l'élève ; élevé par personne, ses talents ne
    bougent pas, et ce sont eux qu'un maître doit dépasser."""
    parent = _vie.eleveur(_famille.famille_de(monde), enfant)
    return sum(enfant.talents) if parent is None else _somme(monde, parent)


def _proposition(monde, maison) -> tuple | None:
    """`(intention, raison)` pour l'enfant sans tuteur qui y gagne le plus, ou None."""
    tick, regles = monde.ticks_ecoules, _famille.regles_de_la_famille()
    confies = _gestes.tuteurs_deposes(monde)
    enfants = [p for p in _famille.vivants(monde, maison) if p.tuteur is None and p.id not in confies
               and regles["education"]["des"] <= _famille.age(p, tick) < regles["ages"]["majorite"]]
    if not enfants:
        return None
    maitres = _gestes.tuteurs_possibles(monde, maison, _vie.regles_des_jauges())
    meilleur = None
    for enfant in sorted(enfants, key=lambda p: (p.naissance, p.id)):
        maitre = next((p for p, _eleves in maitres if p.id != enfant.id), None)
        if maitre is None:
            continue
        parent = _sans_tuteur(monde, enfant)
        gain = _somme(monde, maitre) - parent
        if gain > 0 and (meilleur is None or gain > meilleur[0]):
            meilleur = gain, enfant, maitre, parent
    if meilleur is None:
        return None
    _gain, enfant, maitre, parent = meilleur
    return ({"type": _gestes.CONFIER_L_EDUCATION, "maison": maison, "personne": enfant.id, "tuteur": maitre.id},
            {"regle": REGLE_DU_MEILLEUR_MAITRE, "tuteur": _somme(monde, maitre), "parent": parent})


# ---------- La succession ----------

def reponse_a_la_succession(monde, maison, pris=0) -> tuple | None:
    """`(intention, raison)` pour la succession contestée qui attend la maison : une terre quand elle en tient assez, des
    florins quand son trésor le permet largement, sinon l'exil. `pris` : les pièces que ses autres gestes du jour prennent."""
    from sim import intentions

    attente = monde.evenements.get(maison)
    contestant = None if attente is None else _heritage.contestation_de(monde, maison)
    if (contestant is None or attente.get("personne") != contestant.id
            or any(isinstance(g, intentions.RepondreEvenement) and g.maison == maison for g in monde.intentions_en_attente)):
        return None
    definition = _evenements.charger_evenements()[attente["identifiant"]]
    if definition.cause != _evenements.CAUSE_SUCCESSION:
        return None
    choix = {c.pretendant: c.identifiant for c in definition.choix}
    chiffres = _heritage.regles()["pretendant"]
    lieux, prix = _heritage.lieux_detachables(monde, maison), _heritage.prix_du_silence(monde, maison)
    libres = intentions.pieces_libres(monde, maison) - pris

    def permis(action):
        return action in choix and intentions.verifier_reponse(monde, maison, choix[action])[0] is None

    if lieux >= chiffres["ia_terres"] and permis(_heritage.TERRE):
        retenu, regle = choix[_heritage.TERRE], REGLE_DE_LA_TERRE_DONNEE
    elif libres >= chiffres["ia_tresor"] * prix and permis(_heritage.SILENCE):
        retenu, regle = choix[_heritage.SILENCE], REGLE_DU_SILENCE
    else:
        retenu, regle = choix.get(_heritage.EXIL, definition.par_defaut), REGLE_DE_L_EXIL
    return ({"type": intentions.TYPE_REPONDRE_EVENEMENT, "maison": maison, "choix": retenu},
            {"regle": regle, "evenement": attente["identifiant"], "ouvert": attente["ouvert"], "pretendant": contestant.id,
             "lieux": lieux, "prix": prix, "tresor": libres})


def _loi(monde, maison, prises) -> tuple | None:
    """`(intention, raison)` pour quitter le partage : le Droit est assez haut et des fils se partageraient les terres.
    `prises` : réserve → les points que ses autres gestes du jour, décidés mais pas encore déposés, lui prendront."""
    from sim import intentions

    if _succession.loi(monde, maison) != _succession.PARTAGE:
        return None
    droit = _jauges.etat(monde, maison, _vie.regles_des_jauges())[_heritage.DROIT]
    if droit < _heritage.regles()["changer_la_loi"]["ia_droit"]:
        return None
    chef = _famille.chef_de(monde, maison)
    majorite = _famille.regles_de_la_famille()["ages"]["majorite"]
    fils = sum(p.sexe == _famille.HOMME and chef.id in (p.pere, p.mere) and _famille.BATARD not in p.traits
               and _famille.age(p, monde.ticks_ecoules) >= majorite for p in _famille.vivants(monde, maison))
    if fils < _FILS_QUI_PARTAGENT or _gestes.refus_de_changer_la_loi(monde, maison, _succession.MALES) is not None:
        return None
    if any(intentions.points_libres(monde, maison)[reserve] - prises.get(reserve, 0) < cout
           for reserve, cout in _gestes.points_de_la_loi().items()):
        return None
    return ({"type": _gestes.CHANGER_LA_LOI, "maison": maison, "loi": _succession.MALES},
            {"regle": REGLE_DE_LA_LOI, "droit": droit, "fils": fils})


# ---------- Le conseil ----------

def _attendent(monde, maison, quoi) -> list:
    """Ceux à qui la maison a promis cela, de la plus vieille promesse à la plus neuve."""
    cour = _cour.cour_de(monde)
    siennes = () if cour is None else ((p["depuis"], i) for i, p in cour.promesses.items()
                                       if p["maison"] == maison and p["quoi"] == quoi)
    return [i for _depuis, i in sorted(siennes)]


def _nomination(monde, maison, remplacer, recettes_de=_gages.recettes_du_mois) -> tuple | None:
    """`(intention, raison)` de la première charge vide qu'un candidat mérite, ou, avec `remplacer`, de la première dont le
    titulaire a un bien meilleur que lui ; None sinon. Elle ne regarde que ceux dont son trésor paie les gages d'avance.
    Une charge vide va d'abord à qui elle a été promise, s'il la mérite. `recettes_de` : ce qui lit les recettes d'un mois
    de la maison."""
    from sim.intentions import pieces_libres

    regles, jauges = _famille.regles_de_la_famille(), _vie.regles_des_jauges()
    seuils = regles["regles_du_conseil"]
    titulaires, disponibles = _conseil.titulaires(monde, maison), None
    for place, fiche in regles["conseil"].items():
        tenant = titulaires.get(place)
        if (tenant is not None) != remplacer or _conseil.reprise_dans_jours(monde, maison, place):
            continue
        if disponibles is None:
            disponibles, recettes = _conseil.libres(monde, maison), recettes_de(monde, maison)
            libres, d_avance = pieces_libres(monde, maison), _gages.charger_regles().ia.mois_d_avance
        domaine = jauges.points[fiche["reserve"]]["domaine"]

        def payables(lus) -> list:
            return [p for p in lus if d_avance * _gages.gages(monde, p, place, recettes) <= libres]

        promis = []
        if not remplacer:
            attendent = _attendent(monde, maison, _cour.UNE_CHARGE)
            promis = payables(p for p in _conseil.candidats(monde, maison, place, jauges,
                                                            [p for p in disponibles if p.id in attendent])
                              if _famille.competences(p, monde.ticks_ecoules, jauges)[domaine] >= seuils["ia_au_moins"])
        candidats = promis or payables(_conseil.candidats(monde, maison, place, jauges, disponibles))
        if not candidats:
            continue
        vaut = _famille.competences(candidats[0], monde.ticks_ecoules, jauges)[domaine]
        avant = None if tenant is None else _famille.competences(tenant, monde.ticks_ecoules, jauges)[domaine]
        if vaut >= (seuils["ia_au_moins"] if avant is None else avant + seuils["ia_ecart_pour_remplacer"]):
            return ({"type": _gestes.NOMMER_AU_CONSEIL, "maison": maison, "place": place, "personne": candidats[0].id},
                    {"regle": REGLE_DU_MEILLEUR_CONSEILLER if remplacer else REGLE_DE_LA_CHARGE_VIDE, "competence": vaut,
                     "avant": avant})
    return None


# ---------- Les mariages ----------

def _reponses(examen, joueur) -> list:
    """`(maison, intention, raison)` pour chaque demande d'un jour passé faite à une maison de l'IA."""
    monde = examen.monde
    deposees = {g.demande for g in monde.intentions_en_attente if isinstance(g, _gestes.RepondreAUnMariage)}
    reponses = []
    for demande in examen.famille.demandes:
        if (demande.etat != EN_ATTENTE or demande.a == joueur or demande.tick >= examen.tick
                or demande.identifiant in deposees):
            continue
        pesee = _mariage.peser(monde, examen.lecture, demande, examen)
        accepte = pesee["accepte"]
        if accepte:
            refus, florins, _kg = _mariage.verifier_reponse(monde, demande.a, demande.identifiant, True, examen)
            accepte = refus is None
            if accepte and florins:
                # Deux dots promises le même jour ne sortent pas des mêmes pièces.
                examen.prises[demande.a] = examen.prises.get(demande.a, 0) + florins
        reponses.append((demande.a, {"type": _gestes.REPONDRE_A_UN_MARIAGE, "maison": demande.a,
                                     "demande": demande.identifiant, "accepte": accepte},
                         {"regle": REGLE_DE_LA_REPONSE, "total": pesee["total"]}))
    return reponses


def _a_marier(examen, maison) -> list:
    """Les siens qu'elle veut marier, le plus pressé d'abord : ceux à qui elle a promis un mariage, le chef, son premier
    héritier majeur, ses filles et ses sœurs, puis les hommes du haut de l'ordre des héritiers."""
    monde, tick, regles = examen.monde, examen.tick, examen.regles
    mariage, majorite = regles["mariage"], regles["ages"]["majorite"]
    chef, membres = _famille.chef_de(monde, maison), _famille.vivants(monde, maison)
    siens = {p.id: p for p in membres}
    voulus = [siens[i] for i in _attendent(monde, maison, _cour.UN_MARIAGE) if i in siens]
    voulus += [chef] if _en_age_de_fonder(examen, chef) else []
    heritiers = [examen.famille.personnes[i] for i, _titre in examen.heritiers(maison)]
    voulus += [p for p in heritiers[:1] if _famille.age(p, tick) >= majorite]
    voulus += sorted((p for p in membres if p.sexe == _famille.FEMME and p.id != chef.id
                      and (chef.id in (p.pere, p.mere) or (chef.pere is not None and p.pere == chef.pere)
                           or (chef.mere is not None and p.mere == chef.mere))
                      and _famille.age(p, tick) >= mariage["ia_fille_des"]), key=lambda p: (p.naissance, p.id))
    voulus += [p for p in heritiers[:mariage["heritiers_a_marier"]] if p.sexe == _famille.HOMME]
    return [p for p in dict.fromkeys(voulus) if not p.conjoints and _mariage.refus(monde, maison, p) is None]


def _en_age_de_fonder(examen, individu) -> bool:
    """Un homme sous l'âge où l'on ne cherche plus femme, une femme tant qu'elle peut avoir des enfants."""
    regles = examen.regles
    limite = (regles["naissances"]["jusqu_a"][-1] if individu.sexe == _famille.FEMME
              else regles["mariage"]["chef_se_marie_avant"])
    return _famille.age(individu, examen.tick) < limite


def _le_joueur_peut_recevoir(examen, joueur) -> bool:
    """Jamais deux demandes en attente devant le joueur, et pas deux en moins de tant de jours."""
    entre = math.ceil(examen.regles["mariage"]["jours_entre_demandes"] / _constantes.TICK_DURATION_DAYS)
    if any(d.a == joueur and (d.etat == EN_ATTENTE or examen.tick - d.tick < entre) for d in examen.famille.demandes):
        return False
    personnes = examen.famille.personnes
    return not any(isinstance(g, _gestes.ProposerUnMariage) and g.parti in personnes and personnes[g.parti].maison == joueur
                   for g in examen.monde.intentions_en_attente)


def _une_terre_en_dot(examen, demande) -> tuple | None:
    """`(demande, pesée)` avec la moins peuplée des terres qui obtient le oui, ou None : seulement pour une maison qui tient
    assez de lieux détachables pour en donner un."""
    monde, maison = examen.monde, demande.de
    if _heritage.lieux_detachables(monde, maison) < _heritage.regles()["pretendant"]["ia_terres"]:
        return None
    fiche = examen.par_id[maison]
    terres = _mariage.terres_a_donner(examen, maison, demande.a)
    for cid in sorted(terres, key=lambda cid: (_foncier.habitants_du_lot(
            monde, cid, _foncier.lot_d_une_dot(monde, fiche, cid)), cid)):
        essai = replace(demande, dot={_mariage.TERRE: cid})
        pesee = _mariage.peser(monde, examen.lecture, essai, examen)
        if pesee["accepte"]:
            return essai, pesee
    return None


def _un_parti(examen, maison, individu, joueur, pris) -> tuple | None:
    """`(intention, raison)` : parmi les partis que l'autre maison accepterait, celui qui pèse le plus pour la sienne, avec
    la dot de coutume ; quand la maison de l'épouse n'en a pas à donner et que l'autre refuse sans dot, une terre. Les
    partis se trient d'abord par l'âge et le rang ; elle n'en pèse que quelques-uns."""
    monde, tick = examen.monde, examen.tick
    partis = _mariage.partis(monde, maison, individu, examen)
    if joueur is not None and not _le_joueur_peut_recevoir(examen, joueur):
        partis = [p for p in partis if p.maison != joueur]
    partis = [p for p in partis if p.id not in pris]
    if not partis:
        return None
    lecture, poids = examen.lecture, examen.regles["poids_du_mariage"]

    def attrait(parti):
        ecart = abs(_famille.age(individu, tick) - _famille.age(parti, tick))
        return poids["rang"] * lecture.ecart(parti.maison, maison) + poids["age"] * max(0, ecart - poids["ecart_libre"])

    partis.sort(key=lambda p: (-attrait(p), p.id))
    meilleur = None
    for parti in partis[:examen.regles["mariage"]["partis_peses_au_plus"]]:
        coutume = examen.coutume((individu if individu.sexe == _famille.FEMME else parti).maison)
        dot = None if coutume is None else {_mariage.FLORINS: coutume}
        demande = _famille.DemandeDeMariage(-1, maison, parti.maison, individu.id, parti.id, dot, tick)
        pour_eux = _mariage.peser(monde, lecture, demande, examen)
        # Sans dot d'abord ; la terre ne s'offre que par la maison de l'épouse, et quand elle change la réponse.
        if not pour_eux["accepte"] and dot is None and individu.sexe == _famille.FEMME:
            demande, pour_eux = _une_terre_en_dot(examen, demande) or (demande, pour_eux)
            dot = demande.dot
        if not pour_eux["accepte"]:
            continue
        miroir = _famille.DemandeDeMariage(-1, parti.maison, maison, parti.id, individu.id, dot, tick)
        pour_elle = _mariage.peser(monde, lecture, miroir, examen)["total"]
        if meilleur is not None and pour_elle <= meilleur[0]:
            continue
        if _mariage.verifier_proposition(monde, maison, individu.id, parti.id, dot, examen)[0] is None:
            meilleur = pour_elle, parti, dot, pour_eux["total"]
    if meilleur is None:
        return None
    pour_elle, parti, dot, pour_eux = meilleur
    return ({"type": _gestes.PROPOSER_UN_MARIAGE, "maison": maison, "personne": individu.id, "parti": parti.id, "dot": dot},
            {"regle": REGLE_DU_MARIAGE, "pour_elle": pour_elle, "pour_eux": pour_eux})


def _un_petit_parti(examen, maison, individu, pris) -> tuple | None:
    """Passé l'âge de l'attendre, le fils ou la fille d'un de ses vassaux."""
    age = _famille.age(individu, examen.tick)
    if age <= examen.regles["mariage"]["age_du_petit_parti"] or not _en_age_de_fonder(examen, individu):
        return None
    for petit in _mariage.petits_partis(examen, maison, individu):
        if petit.id not in pris and _mariage.verifier_proposition(
                examen.monde, maison, individu.id, petit.id, None, examen)[0] is None:
            return ({"type": _gestes.PROPOSER_UN_MARIAGE, "maison": maison, "personne": individu.id, "parti": petit.id,
                     "dot": None}, {"regle": REGLE_DU_PETIT_PARTI, "age": age})
    return None


def _mariage_de(examen, maison, joueur, pris) -> tuple | None:
    """Le mariage du mois d'une maison, ou None ; aucun tant qu'une de ses demandes attend."""
    if (_famille.chef_de(examen.monde, maison) is None
            or any(d.de == maison and d.etat == EN_ATTENTE for d in examen.famille.demandes)
            or any(isinstance(g, _gestes.ProposerUnMariage) and g.maison == maison
                   for g in examen.monde.intentions_en_attente)):
        return None
    for individu in _a_marier(examen, maison):
        if individu.id in pris:
            continue
        trouve = (_un_parti(examen, maison, individu, joueur, pris)
                  or _un_petit_parti(examen, maison, individu, pris))
        if trouve is not None:
            pris.update((individu.id, trouve[0]["parti"]))
            return trouve
    return None


# ---------- Le chef à l'armée ----------

def _a_la_tete(monde, maison) -> tuple | None:
    """`(intention, raison)` pour le chef qui mènerait la plus grosse armée de la maison qui est à son siège, ou None : un
    homme assez bon à la guerre, pas trop âgé, bien portant, sans contestation, dont le premier héritier descend de lui."""
    famille, chef = _famille.famille_de(monde), _famille.chef_de(monde, maison)
    if chef is None or maison in famille.contestations:
        return None
    seuils, tick = _famille.regles_de_la_famille()["a_l_armee"], monde.ticks_ecoules
    age = _famille.age(chef, tick)
    if chef.sexe != _famille.HOMME or age > seuils["ia_age"]:
        return None
    siege = _vie.index_du_registre(monde)[maison].cell_id
    jauges = _vie.regles_des_jauges()
    vaut = _famille.competences(chef, tick, jauges)["guerre"]
    if vaut < seuils["ia_guerre"]:
        return None
    armees = sorted((a for a in monde.armees if a.maison == maison and a.cell_id == siege),
                    key=lambda a: (-a.hommes, a.identifiant))
    armee = next((a for a in armees if _gestes.refus_de_mener(monde, maison, a.identifiant, True) is None), None)
    if armee is None:
        return None
    heritiers = _succession.ordre(monde, maison, jauges)
    if not heritiers or heritiers[0][1] not in _HERITIERS_QUI_LAISSENT_PARTIR:
        return None
    return ({"type": _gestes.MENER_L_ARMEE, "maison": maison, "armee": armee.identifiant, "mene": True},
            {"regle": REGLE_DU_CHEF_A_L_ARMEE, "guerre": vaut, "age": age, "heritier": heritiers[0][1]})


def _pieces_du_geste(examen, trouve) -> float:
    """Les pièces que le geste du mois prendra : la dot d'une fille que l'on propose."""
    if trouve is None or trouve[0]["type"] != _gestes.PROPOSER_UN_MARIAGE or trouve[0]["dot"] is None:
        return 0
    if examen.famille.personnes[trouve[0]["personne"]].sexe != _famille.FEMME:
        return 0
    return trouve[0]["dot"].get(_mariage.FLORINS, 0)


def decider(monde, maisons, joueur, pleine=True, lecture=None, propositions=()) -> list:
    """Les gestes de la maisonnée du jour. `maisons` : la vue des maisons de l'IA, qui donne la forme de leurs gestes au
    relevé ; `joueur` : la maison choisie ou None ; `pleine` : la fenêtre des flux est remplie, avant quoi elle ne fait que
    répondre ; `lecture` : la diplomatie du jour, à qui l'a déjà lue ; `propositions` : ce que l'IA a déjà décidé ce jour,
    dont les points et les pièces ne sont plus libres."""
    from sim.intentions import pieces_libres, pieces_prises, points_pris

    famille = _famille.famille_de(monde)
    armees = getattr(monde, "armees", ())
    if famille is None or not (pleine or famille.demandes or armees):
        return []
    fiches = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}
    trouves = []
    if pleine or famille.demandes:
        examen = _mariage.Examen(monde, lecture, pieces_prises(monde, propositions, lecture))
        trouves = _reponses(examen, joueur)
        recettes = _gages.recettes_d_un_jour(monde)
        du_jour = [fiche.id for fiche in _vie.fiches_du_jour(monde) if fiche.id != joueur and fiche.id in famille.suivies]
        silences = {}  # maison → les florins que ses réponses à un événement prendront
        # Déposés après les mariages : un don du jour n'ôte pas au trésor la dot qu'une autre maison vient de lui demander.
        envers_les_cours = []
        for maison in du_jour:
            reponse = reponse_a_la_succession(monde, maison, examen.prises.get(maison, 0))
            if reponse is not None:
                trouves.append((maison, *reponse))
                if reponse[1]["regle"] == REGLE_DU_SILENCE:
                    silences[maison] = reponse[1]["prix"]
            affaire = _cour_ia.reponse_a_l_affaire(
                monde, maison, pieces_libres(monde, maison) - examen.prises.get(maison, 0) - silences.get(maison, 0),
                recettes)
            if affaire is not None:
                envers_les_cours.append((maison, *affaire))
                if affaire[1]["regle"] == _cour_ia.REGLE_DU_COEUR:
                    prix = _complot.prix_pour_gagner(monde, maison, recettes(monde, maison))
                    silences[maison] = silences.get(maison, 0) + prix
        if pleine:
            pris, points = _mariage.attendus(monde), points_pris(monde, propositions)
            for maison in du_jour:
                trouve = (_loi(monde, maison, points.get(maison, {})) or _nomination(monde, maison, False, recettes)
                          or _mariage_de(examen, maison, joueur, pris) or _proposition(monde, maison)
                          or _nomination(monde, maison, True, recettes))
                if trouve is not None:
                    trouves.append((maison, *trouve))
                # En plus de son geste du mois, un geste envers sa cour, des pièces que l'autre ne prend pas.
                libres = (pieces_libres(monde, maison) - examen.prises.get(maison, 0) - silences.get(maison, 0)
                          - _pieces_du_geste(examen, trouve))
                envers_la_cour = _cour_ia.decider(monde, maison, libres, examen.index_des_enfants,
                                                  points.get(maison, {}).get("sceau", 0), recettes)
                if envers_la_cour is not None:
                    envers_les_cours.append((maison, *envers_la_cour))
        trouves += envers_les_cours
    # Chaque jour, hors du geste du mois ; sans armée, rien n'est lu.
    for maison in sorted({a.maison for a in armees} & set(famille.suivies) - {joueur}):
        trouve = _a_la_tete(monde, maison)
        if trouve is not None:
            trouves.append((maison, *trouve))
    par_id = _vie.index_du_registre(monde)
    return [{"maison": dict(fiches.get(maison) or {"sorte": par_id[maison].sorte, "id": maison}),
             "intention": intention, "raison": raison} for maison, intention, raison in trouves]
