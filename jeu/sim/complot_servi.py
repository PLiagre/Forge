"""Ce que la cour d'une maison a vu de ses complots, et la décision d'une affaire de cour (MODELE.md, « Les complots »).

Tout ce qui montre un complot au joueur lit `ce_qu_on_sait` : sans signe, rien ; au premier, les textes des signes ; à
`signes_du_soupcon`, qui et contre qui ; pris, tout. Des vues dérivées : rien ne s'écrit ni ne se décide ici.
"""
import copy
from types import SimpleNamespace

import sim.constants as _constantes
from sim import complot as _complot
from sim import cour as _cour
from sim import evenements as _evenements
from sim import famille as _famille
from sim import monnaie as _monnaie
from sim.constants import dire_date
from sim.diplomatie_servie import I_OPINION
from sim.famille_pages import ce_qu_il_pense_de_vous, sa_page, visage
from sim.pages import (MAUVAIS, SOURD, TITRE, bulle, case, compte, decision, dire_signe, geste, jauge, ligne, rangee, signe,
                       ton_du_signe)

SIGNE, SOUPCON = "signe", "soupcon"
_MOTIFS = ("ambitions", "rancune", "complices", "occasions")
I_BROUILLE, I_SIGNES, I_FLORINS = "Intrigue/brouille", "Cabinet/oeil", "BarreDuPays/tresor"
# Une décision nomme sur ses cases au plus tant de gens ; son infobulle les nomme tous.
_PENSEES_AU_PLUS = 3
_I_SANS_REPONSE = "AlertesEtOrdres/sablier"
_I_DES_CHOIX = {
    _complot.GAGNER: "Diplomatie/cadeau", _complot.ELOIGNER: "Cabinet/chemins", _complot.ARRETER: "AlertesEtOrdres/cadenas",
    _complot.RENDRE: I_FLORINS, _complot.RENVOYER: "AlertesEtOrdres/renvoyer", _complot.PARDONNER: "Diplomatie/garantie",
    _complot.RAISON: "Cabinet/plus", _complot.RAISON_A_L_AUTRE: "Cabinet/recevoir", _complot.LAISSER: _I_SANS_REPONSE}
_I_DES_CAUSES = {"complot": "Intrigue/demasque", "vol": "AlertesEtOrdres/sac_vide", "querelle": I_BROUILLE}


# --- Ce qui est su -----------------------------------------------------------------------------

def _nommer(monde, gardes, identifiants) -> dict:
    """identifiant → nom de ceux qu'on sait ; qui est sorti du monde garde le nom d'alors."""
    personnes = _famille.famille_de(monde).personnes
    return {i: personnes[i].nom if i in personnes else gardes[i] for i in identifiants if i is not None}


def _le_complot_qui_court(monde, complot) -> dict | None:
    if complot is None or not complot.signes:
        return None
    soupcon = len(complot.signes) >= _complot.charger_regles().regles["signes_du_soupcon"]
    meneur, cible = (complot.meneur, complot.cible) if soupcon else (None, None)
    return {"etat": SOUPCON if soupcon else SIGNE, "signes": complot.signes, "meneur": meneur, "cible": cible,
            "noms": _nommer(monde, complot.motifs["noms"], (meneur, cible))}


def _l_affaire(monde, affaire) -> dict | None:
    """Tout d'un complot pris ; d'une mort par le poison ou d'une place réclamée, ce qui s'est vu ; None pour ce que nul n'a
    su : un vol réussi, un complot qui s'est éteint ou défait."""
    complot, regles = affaire.complot, _complot.charger_regles()
    pris = affaire.issue in _complot.PRIS
    if not (pris or (affaire.issue == _complot.REUSSI and complot.sorte != _complot.VOLER)):
        return None
    # Qui réclame la place le fait au grand jour ; un empoisonneur n'a de nom que si le soupçon l'avait nommé.
    nomme = pris or complot.sorte == _complot.RECLAMER or len(complot.signes) >= regles.regles["signes_du_soupcon"]
    meneur = complot.meneur if nomme else None
    complices = list(complot.complices) if pris else None
    envers = complot.motifs["rancune"]["envers"] if pris else None
    return {"identifiant": complot.identifiant, "sorte": complot.sorte, "issue": affaire.issue, "tick": affaire.tick,
            "debut": complot.debut if pris else None, "meneur": meneur, "cible": complot.cible, "complices": complices,
            "noms": _nommer(monde, affaire.noms, (meneur, complot.cible, envers, *(complices or ()))),
            "motifs": copy.deepcopy({cle: complot.motifs[cle] for cle in _MOTIFS}) if pris else None,
            "chance": affaire.chance if pris else None, "raisons": affaire.raisons if pris else None,
            "signes": complot.signes, "florins": complot.florins if pris else None, "reponse": affaire.reponse}


def ce_qu_on_sait(monde, maison) -> SimpleNamespace:
    """`complot` : celui qui court, tel que la cour le connaît, ou None ; `affaires` : celles qu'on connaît, les dernières
    d'abord."""
    cour = _cour.cour_de(monde)
    if cour is None:
        return SimpleNamespace(complot=None, affaires=[])
    lues = (_l_affaire(monde, a) for a in cour.affaires if a.complot.maison == maison)
    return SimpleNamespace(complot=_le_complot_qui_court(monde, cour.complots.get(maison)),
                           affaires=sorted((a for a in lues if a is not None), key=lambda a: (-a["tick"], -a["identifiant"])))


def ecartes_de(monde, maison) -> list:
    """Ceux que la maison tient éloignés ou au cachot, les plus anciens d'abord ; `jours` : ce qui reste à un éloigné, None
    pour un prisonnier."""
    famille = _famille.famille_de(monde)
    exil = _complot.charger_regles().ecarter["eloigne_jours"]
    lus = []
    for identifiant, entree in sorted(_famille.ecartes(monde).items(), key=lambda lu: (lu[1]["depuis"], lu[0])):
        individu = famille.personnes.get(identifiant)
        if entree["maison"] != maison or individu is None or individu.mort is not None:
            continue
        passes = (monde.ticks_ecoules - entree["depuis"]) * _constantes.TICK_DURATION_DAYS
        lus.append({"individu": individu, "comment": entree["comment"], "depuis": entree["depuis"],
                    "jours": None if entree["comment"] == _complot.ARRETER else max(0, exil - passes)})
    return lus


def cle_de_l_attente(attente) -> str:
    """La clé de la décision d'un événement ouvert."""
    return f"evenement:{attente['identifiant']}:{attente['ouvert']}"


def a_trancher(monde, maison, su, de_la_cour) -> list:
    """`(affaire, clé de sa décision ou None)` des complots pris qui attendent : celle dont l'événement est ouvert, et celles
    dont la preuve permet encore de frapper quelqu'un de la cour. `su` : `ce_qu_on_sait` ; `de_la_cour` : ses gens."""
    cour = _cour.cour_de(monde)
    attente = None if cour is None else cour.evenements.get(maison)
    lus = []
    for affaire in su.affaires:
        if affaire["issue"] not in _complot.PRIS or affaire["reponse"] is not None:
            continue
        ouverte = attente is not None and attente["affaire"] == affaire["identifiant"]
        if ouverte or (affaire["meneur"] in de_la_cour and _complot.preuve(monde, maison, affaire["meneur"]) is not None):
            lus.append((affaire, cle_de_l_attente(attente) if ouverte else None))
    return lus


def signes_dates(signes) -> list:
    """Les lignes d'infobulle des signes vus, le dernier en bas."""
    return [ligne(dire_date(tick), texte) for tick, texte in signes]


# --- La décision d'une affaire de cour -----------------------------------------------------------

def _phrase(texte) -> str:
    """Une capitale devant, un point au bout."""
    return f"{texte[:1].upper()}{texte[1:]}{'' if texte.endswith('.') else '.'}"


def _causes(lecture, de, vers) -> list:
    """Ce que l'un pense de l'autre, la cause la plus lourde d'abord."""
    return [compte(r["nom"], r["points"])
            for r in sorted(lecture.raisons(de, vers), key=lambda r: (-abs(r["points"]), r["cause"]))]


def _quelqu_un(c, lecture, cle, identifiant, nom, role=None) -> dict:
    """Son visage, sa page et ce qu'il pense de vous ; « vous » pour qui gouverne."""
    individu, gouvernant = lecture.famille.personnes.get(identifiant), lecture.gouvernant.id
    cases, lignes = [] if role is None else [case(role, SOURD)], []
    if identifiant == gouvernant:
        cases.append(case("vous", TITRE))
    elif individu is not None and any(p.id == identifiant for p in lecture.gens):
        cases.append(signe(lecture.opinion(identifiant, gouvernant), I_OPINION))
        lignes = [ligne(ce_qu_il_pense_de_vous(individu), None, TITRE), *_causes(lecture, identifiant, gouvernant)]
    return rangee(cle, nom, *cases, icone="Famille/homme" if individu is None else visage(individu, c.tick),
                  mene=None if individu is None else sa_page(individu), infobulle=bulle(nom, *lignes))


def _les_motifs(c, lecture, affaire) -> list:
    """La sorte et son issue, ce qui le pousse, sa rancune cause par cause, ses complices, ses occasions, les signes vus et ce
    qu'un voleur a pris."""
    regles = _complot.charger_regles()
    sorte, motifs, noms = regles.sortes[affaire["sorte"]], affaire["motifs"], affaire["noms"]
    meneur = lecture.famille.personnes.get(affaire["meneur"])
    elle = meneur is not None and meneur.sexe == _famille.FEMME
    envers, total = motifs["rancune"]["envers"], motifs["rancune"]["total"]
    contre = "contre vous" if envers == lecture.gouvernant.id else f"contre {noms[envers]}"
    ambitions, occasions = ([lu["nom"] for lu in motifs[cle]] for cle in ("ambitions", "occasions"))
    complices = [lu["nom"] for lu in motifs["complices"]]
    rangees = [
        rangee("sorte", sorte.nom, case(regles.issues[affaire["issue"]], SOURD), icone=sorte.icone,
               infobulle=bulle(sorte.nom, phrase=_phrase(sorte.dit))),
        rangee("ambitions", f"Ce qui {'la' if elle else 'le'} pousse", case(" · ".join(ambitions)), icone="Cabinet/couronne",
               infobulle=bulle("Ses ambitions", *(ligne(nom) for nom in ambitions))),
        rangee("rancune", "Sa rancune", case(contre, SOURD), signe(total, I_OPINION), icone="AlertesEtOrdres/defi",
               infobulle=bulle(f"Sa rancune {contre}",
                               *(compte(r["nom"], r["points"]) for r in motifs["rancune"]["raisons"]))),
        rangee("complices", "Ses complices", case(", ".join(complices) or "aucun"), icone="Intrigue/homme",
               infobulle=bulle("Ses complices", *(ligne(nom) for nom in complices))),
        rangee("occasions", "Ses occasions", case(" · ".join(occasions)), icone=_I_SANS_REPONSE,
               infobulle=bulle("Ses occasions", *(ligne(nom) for nom in occasions)))]
    if affaire["signes"]:
        combien = len(affaire["signes"])
        rangees.append(rangee("signes", "Les signes vus", case(f"{combien} signe{'' if combien <= 1 else 's'}"), icone=I_SIGNES,
                              infobulle=bulle("Les signes vus", *signes_dates(affaire["signes"]))))
    if affaire["sorte"] == _complot.VOLER:
        pris = _monnaie.dire_florins(affaire["florins"])
        rangees.append(rangee("pris", "Pièces prises", case(pris, MAUVAIS), icone=I_FLORINS))
    return rangees


def _entre_eux(lecture, un, autre, noms) -> dict:
    """Ce que deux rivaux pensent l'un de l'autre, et depuis quand ils le sont."""
    lien = _cour.cour_de(lecture.monde).liens.get(tuple(sorted((un, autre))))
    lignes = [] if lien is None else [ligne("Rivaux depuis le", dire_date(lien["depuis"]))]
    for de, vers in ((un, autre), (autre, un)):
        lignes += [ligne(f"{noms[de]} envers {noms[vers]}", None, TITRE), *_causes(lecture, de, vers)]
    return rangee("entre_eux", "Entre eux", *(signe(lecture.opinion(de, vers), I_OPINION)
                                             for de, vers in ((un, autre), (autre, un))), icone=I_BROUILLE,
                  infobulle=bulle("Entre eux", *lignes))


def _ce_que_fait(c, lecture, attente, action, choix) -> SimpleNamespace:
    """Ce qu'un choix changerait aujourd'hui : `jauges` (cle → points), `florins` du trésor et `pensees`, personne → les
    points des souvenirs qu'il laisse."""
    effets = SimpleNamespace(jauges=dict(choix["jauges"]), florins=0, pensees={})
    cause = _evenements.CAUSE_QUERELLE if attente["affaire"] is None else _evenements.CAUSE_COMPLOT
    if not _complot.tient(c.monde, c.maison, cause, attente):
        return effets
    if action in _complot.COMMENT:
        droit = _complot.charger_regles().ecarter["droit_avec_preuve"][action]
        if droit:
            effets.jauges["droit"] = effets.jauges.get("droit", 0) + droit
    if choix["florins"] is not None:
        effets.florins = -choix["florins"]
    elif action == _complot.RENDRE:
        affaire = next((a for a in _cour.cour_de(c.monde).affaires if a.complot.identifiant == attente["affaire"]), None)
        effets.florins = _complot.rendu_par_le_voleur(c.monde, c.maison, affaire)
    for de, souvenir in _complot.souvenirs_d_un_choix(c.monde, c.maison, attente, action):
        points = _cour.apport(c.monde, de, lecture.gouvernant.id, souvenir)
        if points:
            effets.pensees[de] = effets.pensees.get(de, 0) + points
    return effets


def _un_choix(c, lecture, evenement, attente, action, choix) -> tuple:
    """`(geste, cases)` d'une réponse : les jauges, les florins et ce que chacun en pensera."""
    effets, personnes = _ce_que_fait(c, lecture, attente, action, choix), lecture.famille.personnes
    noms_des_jauges = c.lecture._regles_des_jauges
    cases, lignes = [], []
    for cle, points in effets.jauges.items():
        cases.append(jauge(cle, points))
        lignes.append(compte({**noms_des_jauges.jauges, **noms_des_jauges.points}[cle]["nom"], points))
    if effets.florins:
        dit = dire_signe(effets.florins)
        cases.append(case(dit, ton_du_signe(effets.florins), I_FLORINS))
        lignes.append(compte("Florins", effets.florins))
    pensees = list(effets.pensees.items())
    cases += [case(f"{personnes[de].prenom} {dire_signe(points)}", ton_du_signe(points), I_OPINION)
              for de, points in pensees[:_PENSEES_AU_PLUS]]
    if len(pensees) > _PENSEES_AU_PLUS:
        reste = len(pensees) - _PENSEES_AU_PLUS
        cases.append(case(f"et {reste} autre{'' if reste <= 1 else 's'}", SOURD))
    if pensees:
        lignes.append(ligne("Ce qu'on en pensera de vous", None, TITRE))
        lignes += [compte(personnes[de].nom, points) for de, points in pensees]
    icone = _I_SANS_REPONSE if choix["id"] == evenement["par_defaut"] else _I_DES_CHOIX[action]
    intention = {"type": "repondre_evenement", "maison": c.maison, "choix": choix["id"]}
    return geste(choix["nom"], icone, intention, libelle=choix["nom"], refus=choix["refus"],
                 infobulle=bulle(choix["nom"], *lignes, phrase=_phrase(choix["dit"]))), cases


def decision_de_cour(c, evenement) -> dict:
    """La décision d'une affaire de cour : qui est en cause, contre qui, ses motifs, et ce que chaque réponse change.
    `evenement` : celui que sert `/evenement`."""
    attente = _cour.cour_de(c.monde).evenements[c.maison]
    definition = _evenements.charger_evenements()[evenement["identifiant"]]
    lecture = _cour.Lecture(c.monde, c.maison)
    noms = _nommer(c.monde, attente["noms"], (attente["personne"], attente["autre"]))
    personne, autre = attente["personne"], attente["autre"]
    if attente["affaire"] is None:
        rangees = [_quelqu_un(c, lecture, "personne", personne, noms[personne]),
                   _quelqu_un(c, lecture, "autre", autre, noms[autre]), _entre_eux(lecture, personne, autre, noms)]
    else:
        affaire = next((a for a in ce_qu_on_sait(c.monde, c.maison).affaires
                        if a["identifiant"] == attente["affaire"]), None)
        vol = definition.cause == _evenements.CAUSE_VOL
        individu = lecture.famille.personnes.get(personne)
        elle = individu is not None and individu.sexe == _famille.FEMME
        role = ("la voleuse" if elle else "le voleur") if vol else ("la meneuse" if elle else "le meneur")
        vise = f"qu'{'elle' if elle else 'il'} {'volait' if vol else 'visait'}"
        rangees = [_quelqu_un(c, lecture, "personne", personne, noms[personne], role),
                   _quelqu_un(c, lecture, "autre", autre, noms[autre], vise),
                   *([] if affaire is None else _les_motifs(c, lecture, affaire))]
    defaut = next(x["nom"] for x in evenement["choix"] if x["id"] == evenement["par_defaut"])
    choix = [_un_choix(c, lecture, evenement, attente, definition.choix_de(x["id"]).cour, x) for x in evenement["choix"]]
    return decision(cle_de_l_attente(attente), evenement["nom"], _phrase(evenement["dit"]),
                    max(0, (evenement["ferme_au_tick"] - c.tick) * _constantes.TICK_DURATION_DAYS), rangees, choix,
                    icone=_I_DES_CAUSES[definition.cause], sinon=defaut)
