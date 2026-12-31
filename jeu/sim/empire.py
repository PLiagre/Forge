"""Les titres et l'Empire : ce que porte chaque prince, qui peut l'élever et à quel prix ; qui est empereur, et comment les
électeurs en font un autre.

Un titre a un degré, qui vaut chaque mois du Renom et de l'estime chez les vassaux. On demande le suivant à l'empereur quand on
est de l'Empire, à son suzerain quand on en a un, sinon au pape qu'on reconnaît. Un prince pèse la demande comme il pèse une
alliance (`sim/diplomatie.py`) ; un pape regarde ce que le clergé du pays dit de lui.

L'empereur est une personne. Quand elle meurt, ne règne plus sur rien ou qu'on la dépose, le trône est vide et les électeurs
votent au jour dit : chacun pour le candidat qui pèse le plus pour lui. Il faut la majorité d'entre eux ; sans elle, celui qu'ils
veulent le moins se retire, et ils se retrouvent plus tard. Rien ne s'y tire au sort, et le joueur lit chaque voix avant le vote.

Qui portait quoi en 1400 vit dans `data/chretiente-1400.json`, avec les sources ; les chiffres, dans `data/empire.toml`
(niveau 2). Ce que ce module prend au reste du moteur s'importe dans ses fonctions.
"""
from dataclasses import dataclass, field, replace
import functools
import json
import math
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim import famille as _famille
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField
from sim.ordres import mot, nombre, table
from sim.vassalite import _ticks

_DATA = Path(__file__).parents[1] / "data"
_CHEMIN, _CHEMIN_DE_1400 = _DATA / "empire.toml", _DATA / "chretiente-1400.json"
TITRE = "titre"  # la sorte d'une demande de titre à un prince
DUC, ROI = "duc", "roi"
DEMANDES = (DUC, ROI)  # les titres qu'on demande, du plus bas au plus haut
RENOM, DROIT, HABITANTS, PROVINCES = "renom", "droit", "habitants", "provinces"
SCEAU = "sceau"
# Pourquoi le trône est vide.
MORT, DEPOSITION, SANS_TERRE = "mort", "deposition", "sans_terre"
# Ce que le monde retient, pour les nouvelles.
ELEVE, ELU, SANS_ELU, DEPOSE, VACANCE, CANDIDAT = "titre", "empereur", "sans_elu", "depose", "vacance", "candidat"
_ANNEES_GARDEES = 5
_LA_MOITIE = 2
_DOMAINE = "diplomatie"

_CHAMPS_D_UNE_DEMANDE = ("renom", "droit", "habitants", "provinces", "sceau", "mois", "renom_donne", "droit_donne", "engagement")
_REPONSE = ("jours_pour_repondre", "jours_entre_demandes", "opinion", "renom", "florins", "voisin", "ennemi_d_un_allie", "loyaute_du_clerge")
_ELECTION = ("jours_de_vacance", "jours_de_la_question", "degre", "sceau", "appui_sceau")
_VOIX = ("opinion", "renom", "talent", "talent_ordinaire", "lui_meme", "couronne", "etranger", "trop_fort", "appui", "appuis_au_plus")
_EMPEREUR = ("renom_par_mois", "sceau_par_mois")
_OBEDIENCE = ("sceau", "jours_entre", "clerge", "clerge_annees", "sans_pape_impot")
_EXCOMMUNICATION = ("jours_de_colere", "penitence_mois", "penitence_renom", "penitence_clerge", "penitence_clerge_annees", "jours_de_la_question")
_CONCILE = ("jours_pour_repondre", "jours_de_reflexion", "part_pour_elire", "clerge", "clerge_annees")
_POIDS_DU_CONCILE = ("lassitude", "sans_pape", "son_siege", "empereur", "allies", "allies_au_plus", "conscience")
_IA = ("sceau_garde", "voix_au_moins", "opinion_pour_soutenir", "opinion_gagnee", "clerge_sans_pape")
_NOMS = ("engagement", "opinion", "renom", "florins", "voisin", "ennemi_d_un_allie", "talent", "lui_meme", "couronne", "etranger", "trop_fort",
         "appui", "lassitude", "sans_pape", "son_siege", "empereur", "allies", "conscience", "caractere")


class EmpireInvalide(ValueError):
    """Une donnée des titres, de l'Empire ou de l'Église que le monde refuse, avec le champ qu'elle nomme."""


# --- Les chiffres ---------------------------------------------------------------------

@dataclass(frozen=True)
class Titre:
    """Un titre des données. `feminin` : celui d'une femme qui règne."""

    identifiant: str
    nom: str
    feminin: str
    degre: int


def _nombres(brute, ou, champs, extra=()) -> dict:
    lus = table(brute, ou, champs, extra)
    for champ in champs:
        nombre(lus[champ], f"{ou}.{champ}")
    return lus


def _lire_les_titres(brutes) -> dict:
    lus = {}
    for identifiant, brute in brutes.items():
        ou = f"titres.{identifiant}"
        table(brute, ou, ("nom", "feminin", "degre"))
        lus[identifiant] = Titre(identifiant, mot(brute["nom"], f"{ou}.nom"), mot(brute["feminin"], f"{ou}.feminin"), brute["degre"])
    if not set(DEMANDES) <= set(lus):
        raise EmpireInvalide(f"titres : {', '.join(DEMANDES)} attendus")
    return lus


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : champs exacts, nombres finis, traits connus, un Renom par degré."""
    table(document, "empire", ("titres", "degres", "demandes", "reponse", "election", "voix", "empereur", "obedience", "excommunication",
                               "concile", "poids_du_concile", "noms", "ia"))
    titres, demandes = _lire_les_titres(document["titres"]), table(document["demandes"], "demandes", DEMANDES)
    renoms = table(document["degres"], "degres", ("renom_par_mois",))["renom_par_mois"]
    if {t.degre for t in titres.values()} != set(range(len(renoms))):
        raise EmpireInvalide("degres.renom_par_mois : un nombre par degré attendu")
    poids = _nombres(document["poids_du_concile"], "poids_du_concile", _POIDS_DU_CONCILE, ("traits",))
    ia = _nombres(document["ia"], "ia", _IA, ("jamais_de_penitence",))
    inconnus = {*poids["traits"], *ia["jamais_de_penitence"]} - set(_famille.regles_de_la_famille()["traits"])
    if inconnus:
        raise EmpireInvalide(f"empire.toml : traits inconnus de data/famille.toml : {', '.join(sorted(inconnus))}")
    noms = table(document["noms"], "noms", _NOMS)
    for cle, nom in noms.items():
        mot(nom, f"noms.{cle}")
    return SimpleNamespace(
        titres=titres, renom_par_mois=tuple(nombre(n, "degres.renom_par_mois", 0) for n in renoms), noms=noms, ia=ia, poids_du_concile=poids,
        demandes={t: _nombres(demandes[t], f"demandes.{t}", _CHAMPS_D_UNE_DEMANDE) for t in DEMANDES},
        reponse=_nombres(document["reponse"], "reponse", _REPONSE), election=_nombres(document["election"], "election", _ELECTION),
        voix=_nombres(document["voix"], "voix", _VOIX), empereur=_nombres(document["empereur"], "empereur", _EMPEREUR),
        obedience=_nombres(document["obedience"], "obedience", _OBEDIENCE),
        excommunication=_nombres(document["excommunication"], "excommunication", _EXCOMMUNICATION),
        concile=_nombres(document["concile"], "concile", _CONCILE))


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    return lire_regles(lire_toml(_CHEMIN))


# --- La chrétienté de 1400 ---------------------------------------------------------------

def lire_la_chretiente(document) -> SimpleNamespace:
    """`titres` : maison → son titre, le plus haut de ceux que donnent sa ligne et la nature de ses pays ; `obediences` : maison → le
    pape qu'elle reconnaît ou `neutre` ; `quittes` : maison sans pape → celui qu'elle a quitté, et quand ; les dates, en ticks. Une
    maison nommée deux fois se refuse."""
    from sim.maisons import charger_maisons
    from sim.pays_servis import tete_de_puissance
    from sim.puissances import charger_table
    from sim.raisons import _tick_de_date
    connus, titres = charger_regles().titres, {}
    for titre, maisons in document["titres"].items():
        for maison in maisons:
            if titre not in connus or maison in titres:
                raise EmpireInvalide(f"titres.{titre} : titre inconnu, ou maison nommée deux fois : {maison}")
            titres[maison] = titre
    registre, par_nature = charger_maisons(), document["titres_par_nature"]
    for puissance in charger_table().puissances:
        titre, tete = par_nature.get(puissance.nature), tete_de_puissance(puissance.id, registre)
        if titre is not None and (tete not in titres or connus[titres[tete]].degre < connus[titre].degre):
            titres[tete] = titre
    obediences, quittes = {}, {}
    for groupe in document["obediences"]:
        for maison in groupe["maisons"]:
            if maison in obediences:
                raise EmpireInvalide(f"obediences : maison nommée deux fois : {maison}")
            obediences[maison] = groupe["pape"]
            if "quitte" in groupe:
                quittes[maison] = groupe["quitte"], _tick_de_date(groupe["depuis"], f"obediences.{maison}.depuis", avant=True)
    empire, deposition = document["empire"], document["deposition"]
    return SimpleNamespace(
        titres=titres, obediences=obediences, quittes=quittes, empire=empire["nom"], empereur=empire["empereur"], electeurs=tuple(empire["electeurs"]),
        deposition=SimpleNamespace(**{cle: _tick_de_date(deposition[cle], f"deposition.{cle}") for cle in ("convocation", "depose", "vote")}),
        papes=tuple(SimpleNamespace(id=p["id"], nom=p["nom"], siege=p["siege"]) for p in document["papes"]),
        conciles=tuple(SimpleNamespace(id=c["id"], nom=c["nom"], siege=c["siege"], ouvre=_tick_de_date(c["ouvre"], f"{c['id']}.ouvre"),
                                       elit=_tick_de_date(c["elit"], f"{c['id']}.elit")) for c in document["conciles"]))


@functools.lru_cache(maxsize=None)
def charger_la_chretiente() -> SimpleNamespace:
    return lire_la_chretiente(json.loads(_CHEMIN_DE_1400.read_text(encoding="utf-8")))


# --- Ce que le monde garde -----------------------------------------------------------------

@dataclass(frozen=True)
class Election(_NoBadSpatialField):
    """Une élection ouverte. `cause` : pourquoi le trône est vide, ou va l'être ; `vote` : le tick où les électeurs votent ;
    `candidats` : pays → le tick où son prince s'est présenté ; `appuis` : pays de l'Empire → le candidat qu'il soutient ;
    `ecartes` : ceux qui se sont retirés après un vote sans majorité."""

    depuis: int
    vote: int
    cause: str
    candidats: dict = field(default_factory=dict)
    appuis: dict = field(default_factory=dict)
    ecartes: tuple = ()

    def en_document(self) -> dict:
        return {"depuis": self.depuis, "vote": self.vote, "cause": self.cause, "candidats": dict(sorted(self.candidats.items())),
                "appuis": dict(sorted(self.appuis.items())), "ecartes": list(self.ecartes)}


@dataclass
class Empire:
    """`empereur` : le pays où règne l'empereur, None quand le trône est vide, et `personne` : celui qu'on a élu ; `election` : celle
    qui est ouverte ; `depose` : celui que les électeurs ont déposé ; `titres` : maison → son titre ; `demandes` : maison → le
    tick où elle a demandé son dernier ; `faits` : ce qui s'est passé, pour les nouvelles."""

    empereur: str | None = None
    personne: str | None = None
    depuis: int = 0
    election: Election | None = None
    depose: str | None = None
    titres: dict = field(default_factory=dict)
    demandes: dict = field(default_factory=dict)
    faits: list = field(default_factory=list)

    def en_document(self) -> dict:
        document = {"empereur": self.empereur, "personne": self.personne, "depuis": self.depuis,
                    "election": None if self.election is None else self.election.en_document(), "depose": self.depose,
                    "titres": dict(sorted(self.titres.items())), "demandes": dict(sorted(self.demandes.items())),
                    "faits": [dict(fait) for fait in self.faits]}
        return {cle: valeur for cle, valeur in document.items() if valeur}


def _chef(monde, maison) -> str | None:
    chef = None if maison is None else _famille.chef_de(monde, maison)
    return None if chef is None else chef.id


def installer(monde) -> None:
    """L'Empire du premier jour : les titres des maisons du registre, et l'empereur s'il en est."""
    lue, connues = charger_la_chretiente(), {m.id for m in monde.maisons}
    empereur = lue.empereur if lue.empereur in connues else None
    monde.empire = Empire(empereur=empereur, personne=_chef(monde, empereur),
                          titres={m: titre for m, titre in lue.titres.items() if m in connues})


def empire_de(monde) -> Empire | None:
    """None dans un monde construit à la main, qui n'a ni titres ni empereur."""
    return getattr(monde, "empire", None)


def titre_de(monde, maison) -> Titre | None:
    etat = empire_de(monde)
    porte = None if etat is None else etat.titres.get(maison)
    return None if porte is None else charger_regles().titres[porte]


def degre(monde, maison) -> int:
    porte = titre_de(monde, maison)
    return 0 if porte is None else porte.degre


def dire_le_titre(monde, maison, titre=None) -> str | None:
    """Le titre de qui règne sur ce pays, ou celui qu'il aurait, au féminin pour une femme ; None sans titre."""
    dit, chef = titre_de(monde, maison) if titre is None else charger_regles().titres[titre], _famille.chef_de(monde, maison)
    if dit is None:
        return None
    return dit.feminin if chef is not None and chef.sexe == _famille.FEMME else dit.nom


def empereur_de(monde) -> str | None:
    """Le pays où règne l'empereur, None quand le trône est vide."""
    etat = empire_de(monde)
    return None if etat is None else etat.empereur


def est_de_l_empire(lecture, maison) -> bool:
    return charger_la_chretiente().empire in lecture.ensembles(maison)


def derives_du_mois(monde, maison) -> dict:
    """jauge → ce que son titre, et la couronne de l'Empire, y ajoutent chaque mois."""
    if empire_de(monde) is None:
        return {}
    regles = charger_regles()
    gagne = regles.renom_par_mois[degre(monde, maison)] + regles.empereur["renom_par_mois"] * (empereur_de(monde) == maison)
    return {RENOM: gagne} if gagne else {}


def points_du_mois(monde, maison) -> dict:
    """réserve → ce que la couronne de l'Empire y verse chaque mois."""
    return {SCEAU: charger_regles().empereur["sceau_par_mois"]} if maison is not None and empereur_de(monde) == maison else {}


def noter(etat, tick, sorte, maison, **plus) -> None:
    """Un fait pour les nouvelles ; les trop vieux s'oublient."""
    garde = _ticks(_ANNEES_GARDEES * _constantes.CALENDAR_DAYS_PER_YEAR)
    etat.faits = [*(f for f in etat.faits if tick - f["tick"] < garde), {"tick": tick, "sorte": sorte, "maison": maison, **plus}]


def peser(pesees) -> dict:
    """`{accepte, total, raisons: [{regle, nom, points}]}` : ce qui ne pèse rien n'y est pas."""
    noms = charger_regles().noms
    raisons = [{"regle": regle, "nom": noms[regle], "points": points} for regle, points in pesees if points]
    total = math.fsum(r["points"] for r in raisons)
    return {"accepte": total >= 0, "total": total, "raisons": raisons}


# --- Demander un titre -------------------------------------------------------------------------

def titre_suivant(monde, maison) -> str | None:
    """Le titre qu'elle peut demander : celui d'un duc sous ce degré, puis celui d'un roi. None pour un roi, un prélat, une ville."""
    porte = titre_de(monde, maison)
    if porte is None:
        return None
    titres = charger_regles().titres
    return next((titre for titre in DEMANDES if titres[titre].degre > porte.degre), None)


def qui_l_accorde(lecture, maison, titre) -> tuple:
    """`(refus, qui)` : le pays de l'empereur, celui du suzerain, ou un pape (`sim.papes`)."""
    from sim import papes
    monde, voulu = lecture.monde, charger_regles().titres[titre].degre
    if not papes.est_catholique(monde, maison):
        return "votre foi ne connaît personne qui l'accorde", None
    empereur = empereur_de(monde)
    if est_de_l_empire(lecture, maison) and empereur != maison:
        return ("le trône de l'Empire est vide", None) if empereur is None else (None, empereur)
    suzerains = [lecture.tete(m) for m in lecture.chaine(maison) if lecture.tete(m) == m and m != maison]
    if suzerains:
        plus_haut = next((m for m in suzerains if degre(monde, m) > voulu), None)
        return ("votre suzerain ne ferait pas de vous son égal", None) if plus_haut is None else (None, plus_haut)
    pape = papes.pape_de(monde, maison)
    return ("vous ne reconnaissez aucun pape pour vous l'accorder", None) if pape is None else (None, papes.par_id(monde)[pape])


def florins_d_un_titre(monde, maison, titre) -> int:
    from sim import gages
    return math.ceil(charger_regles().demandes[titre]["mois"] * gages.recettes_du_mois(monde, maison))


def conditions(lecture, maison, titre) -> tuple:
    """`(clé, ce que le pays a, ce qu'il faut)`, dans l'ordre où le joueur les lit."""
    from sim import jauges
    voulus, valeurs = charger_regles().demandes[titre], jauges.etat(lecture.monde, maison, lecture._regles_des_jauges)
    tenues = sum(pays == maison for pays in lecture.tenants.values())
    lues = {RENOM: valeurs[RENOM], DROIT: valeurs[DROIT], HABITANTS: lecture.habitants(maison), PROVINCES: tenues}
    return tuple((cle, lues[cle], voulus[cle]) for cle in (RENOM, DROIT, HABITANTS, PROVINCES))


_MANQUES = {RENOM: "votre Renom n'y suffit pas", DROIT: "votre Droit n'y suffit pas", HABITANTS: "votre pays n'est pas assez peuplé",
            PROVINCES: "vous ne tenez pas assez de provinces"}


def refus_d_un_titre(lecture, maison, titre, sceau, pieces) -> str | None:
    """Pourquoi la maison ne peut pas demander ce titre, ou None. `sceau` et `pieces` : ce qu'elle a de libre."""
    from sim import diplomatie, jauges, monnaie, negoce, papes
    monde, regles = lecture.monde, charger_regles()
    refus = negoce.refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if titre != titre_suivant(monde, maison):
        return "ce titre n'est pas celui que vous pouvez demander"
    refus, qui = qui_l_accorde(lecture, maison, titre)
    if refus is not None:
        return refus
    if papes.est_excommunie(monde, maison):
        return "nul n'élève un excommunié"
    if any(d.sorte == TITRE and d.de == maison and d.etat == diplomatie.EN_ATTENTE for d in monde.demandes):
        return "votre demande attend sa réponse"
    derniere, attente = empire_de(monde).demandes.get(maison), _ticks(regles.reponse["jours_entre_demandes"])
    if derniere is not None and lecture.tick - derniere < attente:
        return f"on se souvient de votre dernière demande : {diplomatie._dans((derniere + attente - lecture.tick) * _constantes.TICK_DURATION_DAYS)} à attendre"
    manque = next((cle for cle, tenu, voulu in conditions(lecture, maison, titre) if tenu < voulu), None)
    if manque is not None:
        return _MANQUES[manque]
    if not isinstance(qui, str) and lecture.loyaute(maison, papes.CLERGE) < regles.reponse["loyaute_du_clerge"]:
        return "votre clergé ne dit pas assez de bien de vous au pape"
    if isinstance(qui, str) and qui in lecture.ennemis(maison):
        return "vous êtes en guerre avec qui l'accorde"
    if sceau < regles.demandes[titre]["sceau"]:
        return jauges.refus_faute_de_points(lecture._regles_des_jauges, SCEAU, regles.demandes[titre]["sceau"], sceau)
    voulues = florins_d_un_titre(monde, maison, titre)
    return monnaie.refus_faute_de_pieces(voulues, pieces) if pieces < voulues else None


def demander(monde, maison, titre) -> None:
    """La demande part vers qui l'accorde ; un pape élève le jour même. Celle qui ne tient plus ne coûte rien."""
    from sim import diplomatie, jauges, monnaie
    lecture, etat, regles = diplomatie.Lecture(monde), empire_de(monde), charger_regles().demandes[titre]
    sceau = jauges.etat(monde, maison, lecture._regles_des_jauges)[SCEAU]
    if refus_d_un_titre(lecture, maison, titre, sceau, monnaie.tresor_de(monde, maison)) is not None:
        return
    _refus, qui = qui_l_accorde(lecture, maison, titre)
    florins = florins_d_un_titre(monde, maison, titre)
    jauges.depenser(monde, maison, {SCEAU: regles["sceau"]}, lecture._regles_des_jauges)
    etat.demandes = {**etat.demandes, maison: monde.ticks_ecoules}
    if isinstance(qui, str):
        diplomatie._demander(monde, TITRE, maison, qui, titre={"titre": titre, "florins": florins})
    else:
        monnaie.payer(monde, maison, florins, monnaie.HONNEURS, qui.siege)
        elever(monde, maison, titre, qui.id)


def peser_un_titre(lecture, demande) -> dict:
    """Ce que pèse, pour l'empereur ou le roi qui la reçoit, la demande d'un titre."""
    regles, de, a = charger_regles(), demande.de, demande.a
    poids, ennemis = regles.reponse, lecture.ennemis(de)
    return peser((
        ("engagement", regles.demandes[demande.titre["titre"]]["engagement"]),
        ("opinion", poids["opinion"] * lecture.opinion(a, de)),
        ("renom", poids["renom"] * lecture.renom(de)),
        ("florins", poids["florins"]),
        ("voisin", poids["voisin"] * lecture.se_touchent(a, de)),
        ("ennemi_d_un_allie", poids["ennemi_d_un_allie"] * (a in ennemis or not lecture.allies(a).isdisjoint(ennemis)))))


def refus_de_l_accorder(lecture, demande) -> str | None:
    """Pourquoi ce titre ne peut plus s'accorder : le prince n'est plus celui qui l'accorde, ou le trésor ne suit plus."""
    from sim import monnaie
    monde, titre = lecture.monde, demande.titre["titre"]
    if demande.de not in lecture.pays or titre != titre_suivant(monde, demande.de):
        return "ce titre n'est plus à prendre"
    if qui_l_accorde(lecture, demande.de, titre) != (None, demande.a):
        return "ce n'est plus à vous de l'accorder"
    return "son trésor ne paie plus ce titre" if monnaie.tresor_de(monde, demande.de) < demande.titre["florins"] else None


def accorder(monde, demande) -> None:
    """Le titre se paie à qui l'accorde, et se porte le jour même."""
    from sim import monnaie
    monnaie.offrir(monde, demande.de, demande.a, demande.titre["florins"], monnaie.HONNEURS)
    elever(monde, demande.de, demande.titre["titre"], demande.a)


def elever(monde, maison, titre, par) -> None:
    """Le pays porte ce titre : du Renom, du Droit, la gratitude envers le prince qui l'a donné, et la jalousie des voisins qu'il
    dépasse. `par` : un pays, ou un pape."""
    from sim import diplomatie, jauges
    lecture, etat, regles = diplomatie.Lecture(monde), empire_de(monde), charger_regles()
    donnes, voulu = regles.demandes[titre], regles.titres[titre].degre
    etat.titres = {**etat.titres, maison: titre}
    jauges.deplacer_les_jauges(monde, maison, {RENOM: donnes["renom_donne"], DROIT: donnes["droit_donne"]}, lecture._regles_des_jauges)
    voisins = {m for cid in lecture.cellules(maison) for m in lecture.voisins(cid)} - {maison}
    jaloux = [m for m in sorted(voisins) if titre_de(monde, m) is not None and degre(monde, m) < voulu and not lecture.lies(m, maison)]
    merci = [(maison, par, diplomatie.TITRE_ACCORDE)] if par in lecture.par_id else []
    diplomatie._retenir(monde, [*merci, *((m, maison, diplomatie.TITRE_ENVIE) for m in jaloux)])
    noter(etat, monde.ticks_ecoules, ELEVE, maison, personne=_chef(monde, maison), titre=titre, par=par)


# --- L'élection de l'empereur ---------------------------------------------------------------------

def electeurs(lecture) -> list:
    """Les électeurs qui tiennent encore une terre, dans l'ordre des données."""
    return [m for m in charger_la_chretiente().electeurs if m in lecture.pays]


def voix_pour_elire(lecture) -> int:
    """La majorité des électeurs."""
    return len(electeurs(lecture)) // _LA_MOITIE + 1


def _refus_d_un_prince(lecture, maison) -> str | None:
    """Pourquoi les électeurs ne feraient pas de ce prince un empereur, ou None. Celui qu'ils déposent ne se succède pas."""
    from sim import papes
    monde, chef, etat = lecture.monde, _famille.chef_de(lecture.monde, maison), empire_de(lecture.monde)
    if degre(monde, maison) < charger_regles().election["degre"]:
        return "les électeurs ne veulent qu'un duc ou un roi"
    if not papes.est_catholique(monde, maison):
        return "les électeurs ne veulent qu'un prince catholique"
    if papes.est_excommunie(monde, maison):
        return "les électeurs n'écoutent pas un excommunié"
    if chef is None or chef.sexe != _famille.HOMME or _famille.age(chef, lecture.tick) < _famille.regles_de_la_famille()["ages"]["majorite"]:
        return "les électeurs ne veulent qu'un homme fait"
    return "les électeurs en veulent un autre que vous" if chef.id in (etat.personne, etat.depose) else None


def _election(monde) -> Election | None:
    etat = empire_de(monde)
    return None if etat is None else etat.election


def refus_de_se_presenter(lecture, maison, sceau) -> str | None:
    """Pourquoi le prince de ce pays ne peut pas se présenter, ou None. `sceau` : ses points libres."""
    from sim import jauges, negoce
    ouverte = _election(lecture.monde)
    refus = negoce.refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if ouverte is None:
        return "le trône de l'Empire n'est pas à prendre"
    if maison in ouverte.candidats:
        return "vous êtes déjà candidat"
    if maison in ouverte.ecartes:
        return "les électeurs vous ont déjà écarté"
    refus = _refus_d_un_prince(lecture, maison)
    if refus is not None:
        return refus
    voulu = charger_regles().election["sceau"]
    return jauges.refus_faute_de_points(lecture._regles_des_jauges, SCEAU, voulu, sceau) if sceau < voulu else None


def refus_de_soutenir(lecture, maison, candidat, sceau) -> str | None:
    """Pourquoi ce pays ne peut pas soutenir ce candidat, ou None."""
    from sim import jauges, negoce
    ouverte = _election(lecture.monde)
    refus = negoce.refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if ouverte is None:
        return "le trône de l'Empire n'est pas à prendre"
    if not est_de_l_empire(lecture, maison):
        return "votre pays n'est pas de l'Empire"
    if candidat not in ouverte.candidats:
        return "ce prince n'est pas candidat"
    if maison in ouverte.candidats:
        return "vous êtes vous-même candidat"
    if maison in ouverte.appuis:
        return "vous soutenez déjà un candidat"
    voulu = charger_regles().election["appui_sceau"]
    return jauges.refus_faute_de_points(lecture._regles_des_jauges, SCEAU, voulu, sceau) if sceau < voulu else None


def se_presenter(monde, maison) -> None:
    _s_engager(monde, maison, None)


def soutenir(monde, maison, candidat) -> None:
    _s_engager(monde, maison, candidat)


def _s_engager(monde, maison, candidat) -> None:
    """Le prince se présente (`candidat` : None) ou soutient un autre ; ce qui ne tient plus ne coûte rien."""
    from sim import diplomatie, jauges
    lecture, etat, regles = diplomatie.Lecture(monde), empire_de(monde), charger_regles().election
    sceau = jauges.etat(monde, maison, lecture._regles_des_jauges)[SCEAU]
    if candidat is None:
        if refus_de_se_presenter(lecture, maison, sceau) is not None:
            return
        cout, etat.election = regles["sceau"], replace(etat.election, candidats={**etat.election.candidats, maison: monde.ticks_ecoules})
        noter(etat, monde.ticks_ecoules, CANDIDAT, maison, personne=_chef(monde, maison))
    else:
        if refus_de_soutenir(lecture, maison, candidat, sceau) is not None:
            return
        cout, etat.election = regles["appui_sceau"], replace(etat.election, appuis={**etat.election.appuis, maison: candidat})
    jauges.depenser(monde, maison, {SCEAU: cout}, lecture._regles_des_jauges)


def peser_un_candidat(lecture, electeur, candidat) -> dict:
    """Ce que ce candidat pèse pour cet électeur."""
    from sim.famille_vie import regles_des_jauges
    monde, poids, lui = lecture.monde, charger_regles().voix, electeur == candidat
    chef, votants = _famille.chef_de(monde, candidat), charger_la_chretiente().electeurs
    talent = 0 if chef is None else _famille.competences(chef, lecture.tick, regles_des_jauges())[_DOMAINE] - poids["talent_ordinaire"]
    appuis = sum(soutenu == candidat for m, soutenu in _election(monde).appuis.items() if m not in votants)
    return peser((
        ("lui_meme", poids["lui_meme"] * lui),
        ("opinion", 0 if lui else poids["opinion"] * lecture.opinion(electeur, candidat)),
        ("renom", poids["renom"] * lecture.renom(candidat)),
        ("talent", poids["talent"] * talent),
        ("couronne", poids["couronne"] * (degre(monde, candidat) > charger_regles().election["degre"])),
        ("etranger", poids["etranger"] * (not est_de_l_empire(lecture, candidat))),
        ("trop_fort", 0 if lui else poids["trop_fort"] * max(0.0, lecture.ecart(candidat, electeur))),
        ("appui", min(poids["appuis_au_plus"], poids["appui"] * appuis))))


def candidats(lecture) -> list:
    """Ceux qui se sont présentés et que les électeurs accepteraient encore, dans l'ordre où ils sont venus."""
    ouverte = _election(lecture.monde)
    venus = () if ouverte is None else sorted(ouverte.candidats, key=lambda m: (ouverte.candidats[m], m))
    return [m for m in venus if m in lecture.pays and _refus_d_un_prince(lecture, m) is None]


def vote_de(lecture, electeur) -> str | None:
    """Le candidat de cet électeur aujourd'hui : celui qu'il a dit soutenir, sinon celui qui pèse le plus pour lui ; None quand
    aucun ne lui convient. Le joueur ne vote que pour qui il a choisi."""
    presents = candidats(lecture)
    choisi = _election(lecture.monde).appuis.get(electeur)
    if choisi in presents:
        return choisi
    if not presents or electeur == lecture.monde.maison_du_joueur and electeur not in presents:
        return None
    pese = {m: peser_un_candidat(lecture, electeur, m)["total"] for m in sorted(presents)}
    meilleur = max(pese, key=pese.get)
    return meilleur if pese[meilleur] > 0 else None


def depouiller(lecture) -> list:
    """`(candidat, ceux qui votent pour lui)`, celui qui l'emporterait aujourd'hui d'abord : le plus de voix, puis ce qu'il pèse
    pour tous."""
    votants = electeurs(lecture)
    votes = {electeur: vote_de(lecture, electeur) for electeur in votants}
    lus = [(m, [e for e in votants if votes[e] == m]) for m in candidats(lecture)]
    return sorted(lus, key=lambda c: (-len(c[1]), -math.fsum(peser_un_candidat(lecture, e, c[0])["total"] for e in votants), c[0]))


def _ouvrir(monde, cause, vote) -> None:
    etat = empire_de(monde)
    etat.election = Election(monde.ticks_ecoules, vote, cause)
    noter(etat, monde.ticks_ecoules, VACANCE, etat.empereur, personne=etat.personne, cause=cause)


def _liberer_le_trone(monde, cause) -> None:
    """L'empereur n'est plus : les électeurs voteront, au jour déjà dit s'il y en a un."""
    etat = empire_de(monde)
    if etat.election is None:
        _ouvrir(monde, cause, monde.ticks_ecoules + _ticks(charger_regles().election["jours_de_vacance"]))
    if cause == DEPOSITION:
        etat.depose = etat.personne
        noter(etat, monde.ticks_ecoules, DEPOSE, etat.empereur, personne=etat.personne)
    etat.empereur, etat.personne = None, None


def _voter(monde) -> None:
    """Les électeurs votent. Quand nul n'a la majorité, le trône reste vide : le dernier des candidats se retire, s'ils étaient
    plusieurs, et les électeurs se retrouvent plus tard."""
    from sim import diplomatie
    lecture, etat, tick, ouverte = diplomatie.Lecture(monde), empire_de(monde), monde.ticks_ecoules, empire_de(monde).election
    resultat, appuis = depouiller(lecture), ouverte.appuis
    elu, voix = resultat[0] if resultat else (None, [])
    if len(voix) < voix_pour_elire(lecture):
        dernier = resultat[-1][0] if len(resultat) > 1 else None
        etat.election = replace(ouverte, vote=tick + _ticks(charger_regles().election["jours_de_vacance"]),
                                candidats={m: venu for m, venu in ouverte.candidats.items() if m != dernier},
                                appuis={m: soutenu for m, soutenu in appuis.items() if soutenu != dernier},
                                ecartes=ouverte.ecartes if dernier is None else (*ouverte.ecartes, dernier))
        noter(etat, tick, SANS_ELU, dernier, personne=_chef(monde, dernier))
        return
    choix = {**appuis, **{electeur: candidat for candidat, siens in resultat for electeur in siens}}
    etat.empereur, etat.personne, etat.depuis, etat.election = elu, _chef(monde, elu), tick, None
    diplomatie._retenir(monde, [(elu, m, diplomatie.VOIX_DONNEE if voulu == elu else diplomatie.VOIX_REFUSEE)
                                for m, voulu in sorted(choix.items()) if m != elu])
    noter(etat, tick, ELU, elu, personne=etat.personne, voix=len(voix))


def suivre_les_princes(monde) -> None:
    """Le trône se vide quand l'empereur meurt ou n'est plus le chef de son pays. Joué avant le tick, juste après la vie des
    familles : le tick ne lit pas les personnes."""
    etat = empire_de(monde)
    if etat is not None and etat.empereur is not None and _chef(monde, etat.empereur) != etat.personne:
        _liberer_le_trone(monde, MORT)


def _n_a_plus_de_terre(monde, maison) -> bool:
    """Lu une fois par mois."""
    from sim import diplomatie
    return monde.ticks_ecoules % _constantes.FENETRE_FLUX_TICKS == 0 and maison not in diplomatie.Lecture(monde).pays


def avancer(monde) -> None:
    """Un jour de l'Empire : le trône se vide quand l'empereur n'a plus de terre ; en 1400 les électeurs du Rhin l'appellent, puis
    le déposent ; au jour dit, ils votent."""
    etat = empire_de(monde)
    if etat is None or (etat.empereur is None and etat.election is None) or not monde.liens_des_maisons:
        return
    tick, faits = monde.ticks_ecoules, charger_la_chretiente().deposition
    if etat.empereur is not None and tick > 0:
        if _n_a_plus_de_terre(monde, etat.empereur):
            _liberer_le_trone(monde, SANS_TERRE)
        elif tick == faits.convocation and not etat.depuis:
            _ouvrir(monde, DEPOSITION, faits.vote)
        elif etat.election is not None and tick >= faits.depose:
            _liberer_le_trone(monde, DEPOSITION)
    if etat.election is not None and tick >= etat.election.vote:
        _voter(monde)
