"""Ce que l'IA fait de sa cour, par les intentions du joueur et selon le caractère de qui gouverne (`data/cour.toml`, `ia` ;
`data/complot.toml`, `ia`).

Au jour du mois d'une maison, elle répond à l'affaire de cour qui attend, puis fait au plus un geste : enquêter dès qu'un
signe est vu, rappeler un éloigné, ou ménager qui gronde. Un chef qui néglige sa cour ne fait aucun geste. D'un complot elle
ne voit que ce que le joueur en verrait : les signes.

`sim.famille_ia` l'appelle, autour du geste du mois de la maison.
"""
import sim.constants as _constantes
from sim import complot as _complot
from sim import cour as _cour
from sim import famille as _famille
from sim import gages as _gages
from sim import gestes_de_la_cour as _gestes

REGLE_DU_DON = "un_don_a_qui_gronde"
REGLE_DE_LA_PROMESSE = "une_promesse_a_qui_gronde"
REGLE_DE_L_ENQUETE = "un_signe_a_eclaircir"
REGLE_DU_RAPPEL = "il_a_assez_paye"
REGLE_DU_COEUR, REGLE_DE_LA_MAIN, REGLE_DE_L_ELOIGNEMENT = "un_coeur_a_gagner", "une_main_de_fer", "loin_de_la_cour"
REGLE_DU_REMBOURSEMENT, REGLE_DU_RENVOI, REGLE_DES_YEUX_FERMES = "il_rendra", "il_part", "elle_ferme_les_yeux"
REGLE_DU_PLUS_CHER, REGLE_DES_DEUX = "le_plus_cher_des_deux", "ni_l_un_ni_l_autre"
# En deçà, qui gouverne ne préfère aucun des deux rivaux.
ECART_QUI_TRANCHE = 5


def _neglige(gouvernant) -> bool:
    return not set(gouvernant.traits).isdisjoint(_cour.charger_regles().ia["neglige"])


def _voulu(monde, maison, cause, attente) -> tuple:
    """`(ce qu'elle voudrait faire, la règle, à défaut)` d'une affaire de cour, chacun `(action, règle)`."""
    regles = _complot.charger_regles().ia
    gouvernant = _famille.gouvernant(monde, maison)
    traits = set(gouvernant.traits)
    if cause == _complot.EVENEMENT_COMPLOT:
        a_defaut = _complot.ELOIGNER, REGLE_DE_L_ELOIGNEMENT
        if not traits.isdisjoint(regles["gagne"]):
            return (_complot.GAGNER, REGLE_DU_COEUR), a_defaut
        return ((_complot.ARRETER, REGLE_DE_LA_MAIN) if not traits.isdisjoint(regles["arrete"]) else a_defaut), a_defaut
    if cause == _complot.EVENEMENT_VOL:
        a_defaut = _complot.RENVOYER, REGLE_DU_RENVOI
        if not traits.isdisjoint(regles["ferme_les_yeux"]):
            return (_complot.PARDONNER, REGLE_DES_YEUX_FERMES), a_defaut
        voulu = a_defaut if not traits.isdisjoint(regles["renvoie"]) else (_complot.RENDRE, REGLE_DU_REMBOURSEMENT)
        return voulu, a_defaut
    lecture = _cour.Lecture(monde, maison)
    premier, second = (lecture.opinion(gouvernant.id, attente[qui]) for qui in ("personne", "autre"))
    a_defaut = _complot.LAISSER, REGLE_DES_DEUX
    if abs(premier - second) < ECART_QUI_TRANCHE:
        return a_defaut, a_defaut
    return ((_complot.RAISON if premier > second else _complot.RAISON_A_L_AUTRE), REGLE_DU_PLUS_CHER), a_defaut


def reponse_a_l_affaire(monde, maison, libres, recettes=_gages.recettes_du_mois) -> tuple | None:
    """`(intention, raison)` pour l'affaire de cour qui attend la maison, ou None. `libres` : les pièces que ses autres
    gestes du jour ne prennent pas ; `recettes` : ce qui lit `gages.recettes_du_mois`, gardé pour la journée à qui l'a."""
    from sim import evenements, intentions

    cour = _cour.cour_de(monde)
    attente = None if cour is None else cour.evenements.get(maison)
    if attente is None or _famille.gouvernant(monde, maison) is None:
        return None
    definition = evenements.charger_evenements()[attente["identifiant"]]
    choix = {c.cour: c.identifiant for c in definition.choix}
    for action, regle in _voulu(monde, maison, definition.cause, attente):
        if action == _complot.GAGNER and libres < _complot.prix_pour_gagner(monde, maison, recettes(monde, maison)):
            continue
        if action in choix and intentions.verifier_reponse(monde, maison, choix[action])[0] is None:
            return ({"type": intentions.TYPE_REPONDRE_EVENEMENT, "maison": maison, "choix": choix[action]},
                    {"regle": regle, "evenement": attente["identifiant"], "ouvert": attente["ouvert"]})
    return None


def _amers(lecture) -> list:
    """`[(personne, opinion)]` de ceux qui pensent trop de mal de qui gouverne : l'ambitieux d'abord, puis le mieux placé
    pour hériter, puis le plus amer."""
    chef, seuil = lecture.gouvernant, lecture.regles.ia["amer"]
    lus = [(p, lecture.opinion(p.id, chef.id)) for p in lecture.gens if p.id != chef.id]
    lus = [(p, opinion) for p, opinion in lus if opinion <= seuil]
    if not lus:
        return []
    rangs = {identifiant: rang for rang, identifiant in enumerate(lecture.ordre)}
    return sorted(lus, key=lambda lu: (_cour.AMBITIEUX not in lu[0].traits, rangs.get(lu[0].id, len(rangs)), lu[1], lu[0].id))


def _enquete(monde, maison, sceau_pris) -> tuple | None:
    """Un signe vu, et le Sceau qui reste après l'enquête suffit à ce qu'elle garde."""
    from sim import intentions

    cour = _cour.cour_de(monde)
    complot = cour.complots.get(maison)
    if complot is None or not complot.signes or cour.enquetes.get(maison, 0) > monde.ticks_ecoules:
        return None
    regles = _complot.charger_regles()
    libres = intentions.points_libres(monde, maison)["sceau"] - sceau_pris
    if libres - regles.enquete["sceau"] < regles.ia["sceau_garde"]:
        return None
    return {"type": _gestes.ENQUETER, "maison": maison}, {"regle": REGLE_DE_L_ENQUETE, "signes": len(complot.signes)}


def _rappel(monde, maison) -> tuple | None:
    """Le plus ancien éloigné de la maison, quand il a passé assez de temps loin."""
    attendre = _complot.charger_regles().ia["rappel_jours"]
    loin = sorted((entree["depuis"], personne) for personne, entree in _famille.ecartes(monde).items()
                  if entree["maison"] == maison and entree["comment"] == _complot.ELOIGNER
                  and (monde.ticks_ecoules - entree["depuis"]) * _constantes.TICK_DURATION_DAYS >= attendre)
    if not loin:
        return None
    return {"type": _gestes.RAPPELER, "maison": maison, "personne": loin[0][1]}, {"regle": REGLE_DU_RAPPEL}


def _menagement(monde, maison, libres, lecture, recettes) -> tuple | None:
    """Un don, sinon une promesse, à qui gronde."""
    regles, amers = lecture.regles.ia, _amers(lecture)
    if not amers:
        return None
    prix = _gestes.prix_d_un_don(monde, maison, recettes(monde, maison))
    for individu, opinion in amers:
        if (libres >= regles["dons_au_tresor"] * prix
                and _gestes.refus_du_don(monde, maison, individu.id, prix=prix, lecture=lecture) is None):
            return ({"type": _gestes.FAIRE_UN_DON, "maison": maison, "personne": individu.id},
                    {"regle": REGLE_DU_DON, "opinion": opinion})
        charge_vide = any(place not in lecture.conseil for place in _famille.regles_de_la_famille()["conseil"])
        for quoi in (_cour.UNE_CHARGE, _cour.UN_MARIAGE) if charge_vide else (_cour.UN_MARIAGE,):
            if _gestes.refus_de_promettre(monde, maison, individu.id, quoi, lecture=lecture) is None:
                return ({"type": _gestes.PROMETTRE, "maison": maison, "personne": individu.id, "quoi": quoi},
                        {"regle": REGLE_DE_LA_PROMESSE, "opinion": opinion})
    return None


def decider(monde, maison, libres, index=None, sceau_pris=0, recettes=_gages.recettes_du_mois) -> tuple | None:
    """`(intention, raison)` du geste de la maison envers sa cour, ou None. `libres` et `sceau_pris` : les pièces que ses
    autres gestes du jour ne prennent pas, et le Sceau qu'ils prennent ; `index` : `famille.index_des_enfants`, à qui le lit
    déjà ; `recettes` : comme pour `reponse_a_l_affaire`."""
    if _cour.cour_de(monde) is None or _famille.chef_de(monde, maison) is None:
        return None
    lecture = _cour.Lecture(monde, maison, index)
    if _neglige(lecture.gouvernant):
        return None
    for trouve in (_enquete(monde, maison, sceau_pris), _rappel(monde, maison)):
        if trouve is not None and _gestes.verifier(monde, trouve[0])[0] is None:
            return trouve
    return _menagement(monde, maison, libres, lecture, recettes)
