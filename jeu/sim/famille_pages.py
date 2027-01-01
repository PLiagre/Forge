"""Ce que l'écran dit d'une personne, et les décisions de la famille (`sim/decisions_servies.py`) : le mariage qu'une autre
maison demande et ce que chaque réponse change, ce que le chef donne à l'armée qu'il mène et ce qu'il y risque. Une vue
dérivée : rien n'est décidé ici.
"""
import sim.constants as _constantes
from sim import empire as _empire
from sim import famille as _famille
from sim import famille_vie as _vie
from sim import foncier as _foncier
from sim import mariage as _mariage
from sim import monnaie as _monnaie
from sim import succession as _succession
from sim.diplomatie import EN_ATTENTE
from sim.diplomatie_servie import I_ALLIANCE, I_NON, I_OPINION
from sim.famille_servie import dire_la_dot
from sim.gestes_de_la_famille import REPONDRE_A_UN_MARIAGE
from sim.guerre import ecrire_nombre
from sim.intentions import pieces_libres
from sim.pages import BON, MAUVAIS, SOURD, TITRE, UNE_PAGE, bulle, case, compte, decision, geste, ligne, rangee, signe, ton_du_signe, vers
from sim.phrases import accorde, sujet

_I_AGE, _I_PLACE = "Grandeurs/berceau", "Cabinet/couronne"
# Ses qualités et ses défauts : la clé de la rangée, son nom, son icône, son ton.
_CARACTERE = {True: ("qualites", "Qualités", "Cabinet/plus", BON), False: ("defauts", "Défauts", "Cabinet/moins", MAUVAIS)}
_I_FLORINS, _I_GRAIN, _I_TERRE = "BarreDuPays/tresor", "BarreDuPays/grain", "Cabinet/terres"
PERSONNE = "personne"
# L'image de quelqu'un, d'après son sexe et selon qu'il a l'âge de gouverner.
_VISAGES = {(_famille.HOMME, True): "Famille/homme", (_famille.FEMME, True): "Famille/femme",
            (_famille.HOMME, False): "Famille/garcon", (_famille.FEMME, False): "Famille/fille"}
# Le chef à la tête de l'armée, ou de retour ; et ce qu'une bataille peut faire à celui qui y mène ses hommes.
_A_LA_TETE = {True: "Prendre la tête de l'armée", False: "Quitter l'armée"}
_SORTS = {_vie.TUE: {_famille.HOMME: "tué", _famille.FEMME: "tuée"}, _vie.BLESSE: {_famille.HOMME: "blessé", _famille.FEMME: "blessée"}}
_POUR_CENT = 100
_ICONES_DES_DOTS = {_mariage.FLORINS: _I_FLORINS, _mariage.GRAIN: _I_GRAIN, _mariage.TERRE: _I_TERRE}


def visage(individu, tick) -> str:
    return _VISAGES[individu.sexe, _famille.age(individu, tick) >= _famille.regles_de_la_famille()["ages"]["majorite"]]


def sa_page(individu) -> dict:
    return vers(UNE_PAGE, PERSONNE, individu.id)


def ce_qu_il_pense_de_vous(individu) -> str:
    return f"Ce qu'{'elle' if individu.sexe == _famille.FEMME else 'il'} pense de vous"


def competences(individu, tick) -> dict:
    """réserve → `(le nom de la compétence qui la remplit, sa valeur)`, dans l'ordre des charges du conseil : celui du bandeau."""
    jauges, regles = _vie.regles_des_jauges(), _famille.regles_de_la_famille()
    lues = _famille.competences(individu, tick, jauges)
    domaines = {charge["reserve"]: jauges.points[charge["reserve"]]["domaine"] for charge in regles["conseil"].values()}
    return {reserve: (regles["competences"]["noms"][domaine], lues[domaine]) for reserve, domaine in domaines.items()}


def ce_qu_il_vaut(individu, tick):
    """Une rangée par compétence, avec l'icône de la réserve qu'elle remplit, puis ses qualités et ses défauts."""
    for reserve, (nom, valeur) in competences(individu, tick).items():
        yield rangee(f"competence:{reserve}", nom, case(str(valeur)), icone=f"BarreDuPays/{reserve}")
    yield from caractere(individu)


def place_dans_sa_maison(c, individu) -> str:
    """Ce qu'il est dans sa maison : son chef et le titre qu'il porte, son premier héritier, son rang de parenté, ou simplement des siens."""
    regles = _famille.regles_de_la_famille()
    chef = _famille.chef_de(c.monde, individu.maison)
    if chef is not None and chef.id == individu.id:
        titre, charge = _empire.dire_le_titre(c.monde, individu.maison), regles["charges"]["chef"][individu.sexe]
        return charge if titre is None else f"{titre} · {charge.lower()}"
    ordre = _succession.ordre(c.monde, individu.maison)
    for rang, (identifiant, titre) in enumerate(ordre):
        if identifiant == individu.id:
            nom = regles["titres"][titre][individu.sexe]
            return f"Premier dans la succession · {nom}" if rang == 0 else f"{nom} · {rang + 1}e dans la succession"
    return "Hors de la succession"


def a_la_tete(monde, maison, mene) -> dict:
    """L'infobulle du geste qui met le chef à la tête d'une armée (`mene`), ou l'en retire : ce que ses hommes y gagnent, ce
    qu'il risque au moins à chaque bataille, et qui prendrait sa place."""
    from sim import bataille, rencontres

    chef, regles, heritiers = _famille.chef_de(monde, maison), bataille.charger_regles(), _succession.ordre(monde, maison)

    avec, sans = (rencontres.qui_commande(monde, maison, present, regles)[0] for present in (True, False))

    def risque(vaincu) -> str:
        return " · ".join(f"{_SORTS[sort][chef.sexe]} {ecrire_nombre(chance * _POUR_CENT, 0)} %"
                          for sort, chance in _vie.risques_a_la_bataille(chef, vaincu).items())

    return bulle(_A_LA_TETE[mene], ligne("Compétence de guerre", None, TITRE), ligne("Avec lui", ecrire_nombre(avec, 0), ton_du_signe(avec - sans)),
                 ligne("Sans lui", ecrire_nombre(sans, 0)),
                 ligne("À chaque bataille, au moins", None, TITRE), ligne("Battu", risque(True), MAUVAIS), ligne("Vainqueur", risque(False)),
                 ligne("Lui succéderait", _famille.famille_de(monde).personnes[heritiers[0][0]].nom) if heritiers
                 else ligne("Lui succéderait", "aucun des siens", MAUVAIS), phrase=f"{chef.nom}.")


def caractere(individu):
    """Une rangée pour ses qualités, une pour ses défauts, s'il en a ; ce que chacun veut dire se lit au survol."""
    traits = _famille.regles_de_la_famille()["traits"]
    for qualite, (cle, nom, icone, ton) in _CARACTERE.items():
        siens = [(traits[t]["noms"][individu.sexe], traits[t]["dit"]) for t in individu.traits if traits[t]["qualite"] == qualite]
        if siens:
            yield rangee(cle, nom, case(", ".join(dit.lower() for dit, _ in siens), ton), icone=icone,
                         infobulle=bulle(nom, *(ligne(dit, sens) for dit, sens in siens)))


def _dot(c, demande, donneur, recue) -> tuple:
    """`(rangée, cases, lignes)` de la dot : ce qu'un oui fait entrer ou sortir."""
    if demande.dot is None:
        return rangee("dot", "Dot", case("aucune", SOURD), icone=_I_FLORINS), [], []
    (sorte, valeur), = demande.dot.items()
    terre = "une terre"
    if sorte == _mariage.TERRE:
        rangs = _foncier.lot_d_une_dot(c.monde, c.releve.par_id[donneur], valeur)
        terre = c.releve.terres(valeur, rangs) if rangs else terre
    dit, ton = dire_la_dot(demande.dot, terre), BON if recue else MAUVAIS
    verbe = "Vous recevez" if recue else "Vous donnez"
    signee = f"{'+' if recue else '−'}{dit}"
    lignes = [ligne(verbe, dit, ton)]
    if sorte == _mariage.FLORINS:
        lignes.append(ligne("Votre trésor libre", _monnaie.dire_florins(max(0.0, pieces_libres(c.monde, c.maison)))))
    icone = _ICONES_DES_DOTS[sorte]
    return rangee("dot", "Dot", case(f"{verbe.lower()} {dit}", ton), icone=icone), [case(signee, ton, icone)], lignes


def _gain_d_opinion(c, hote, vient) -> float:
    """Ce que le mariage ajoute à l'opinion de l'autre pays : la raison « Mariage », s'il ne les lie pas déjà."""
    lecture = c.lecture
    ici = lecture.tete(c.maison)
    pays = {lecture.tete(hote.maison), lecture.tete(vient.nee)} if vient.nee is not None else set()
    autres = pays - {ici}
    if ici not in pays or not autres or (ici, next(iter(autres))) in lecture.parentes:
        return 0
    return lecture.regles.raisons["mariage"].points


def _mariage_propose(c, examen, demande) -> dict:
    """Qui demande qui, ce qu'est celui qu'on propose, la dot, et les deux réponses."""
    famille, regles = examen.famille, examen.regles
    eux, mien = famille.personnes[demande.personne], famille.personnes[demande.parti]
    nom = c.nom(demande.de)
    if eux.sexe == _famille.HOMME:
        dit = f"{sujet(nom)} {accorde(nom, 'demande', 'demandent')} la main de {mien.nom} pour {eux.nom}."
    else:
        dit = f"{sujet(nom)} vous {accorde(nom, 'propose', 'proposent')} {eux.nom} pour {mien.nom}."
    rangees = [
        rangee("epoux", eux.nom, case(f"pour {mien.nom}", TITRE), icone=visage(eux, c.tick), mene=sa_page(eux)),
        rangee("age", "Âge", case(f"{_famille.age(eux, c.tick)} ans"), case(f"contre {_famille.age(mien, c.tick)} ans", SOURD),
               icone=_I_AGE),
        *ce_qu_il_vaut(eux, c.tick),
        rangee("place", "Dans sa maison", case(place_dans_sa_maison(c, eux)), icone=_I_PLACE),
    ]
    epouse = eux if eux.sexe == _famille.FEMME else mien
    epoux = mien if epouse is eux else eux
    vient, hote = (epoux, epouse) if examen.est_chef(epouse) else (epouse, epoux)
    part = rangee("depart", "Qui part", case(vient.nom, SOURD), icone=_I_PLACE,
                  infobulle=bulle("Qui part", phrase=f"{vient.nom} rejoint la maison de {hote.nom}."))
    rangee_de_la_dot, cases_de_la_dot, lignes_de_la_dot = _dot(c, demande, epouse.maison, recue=epouse.maison != c.maison)
    rangees += [part, rangee_de_la_dot]
    la, ici = c.lecture.tete(demande.de), c.lecture.tete(c.maison)
    if la != ici:
        rangees.append(rangee("opinion", "Vous estime", signe(c.lecture.opinion(la, ici)), icone=I_OPINION))
    gain = _gain_d_opinion(c, hote, vient)
    cases = [signe(gain, I_OPINION)] if gain else []
    lignes = [compte("Son opinion de vous", gain)] if gain else []

    def reponse(accepte, dit_du_geste, libelle, icone, *lignes_du_geste, engage=False):
        intention = {"type": REPONDRE_A_UN_MARIAGE, "maison": c.maison, "demande": demande.identifiant, "accepte": accepte}
        return geste(dit_du_geste, icone, intention, libelle=libelle, engage=engage,
                     refus=_mariage.verifier_reponse(c.monde, c.maison, demande.identifiant, accepte, examen)[0],
                     infobulle=bulle(dit_du_geste, *lignes_du_geste, phrase=dit))

    jours = regles["mariage"]["jours_pour_repondre"] - (c.tick - demande.tick) * _constantes.TICK_DURATION_DAYS
    return decision(f"mariage:{demande.identifiant}", "Mariage proposé", dit, max(0, jours), rangees, [
        (reponse(True, "Consentir au mariage", "Consentir", I_ALLIANCE, *lignes, *lignes_de_la_dot, engage=True),
         [*cases, *cases_de_la_dot]),
        (reponse(False, "Refuser le mariage", "Refuser", I_NON, ligne("Rien ne change")), [])],
        ecu=c.ecus.get(demande.de), icone=I_ALLIANCE)


def mariages_proposes(c):
    """Les demandes en mariage que le pays n'a pas tranchées."""
    famille = _famille.famille_de(c.monde)
    if famille is None:
        return
    examen = _mariage.Examen(c.monde, c.lecture)
    for demande in famille.demandes:
        if demande.a == c.maison and demande.etat == EN_ATTENTE:
            yield _mariage_propose(c, examen, demande)
