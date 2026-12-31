"""Les papes : celui que chaque pays catholique reconnaît, qui l'excommunie et pourquoi, et les conciles qui veulent en finir avec
le Schisme.

Deux pays qui ne suivent pas le même pape s'en estiment moins. On en change pour du Sceau, et le clergé s'en souvient ; un pays
peut n'en reconnaître aucun et garder les taxes que le sien levait. Le pape qu'un prince reconnaît le frappe quand il attaque
l'Église ou un prince-évêque de son obédience, ou qu'il laisse trop longtemps son clergé en colère : ses vassaux, son clergé et
les autres princes le lui font sentir, et ceux qui suivent ce pape ont une raison de l'attaquer.

Un concile s'ouvre au jour de l'histoire ; ce qu'il change dépend de ceux qui le suivent. Le Schisme finit quand tous suivent
le même pape, si cela arrive.

Qui suivait qui en 1400 vit dans `data/chretiente-1400.json`, avec les sources ; les chiffres, dans `data/empire.toml` (niveau 2).
Ce que ce module prend au reste du moteur s'importe dans ses fonctions.
"""
from dataclasses import dataclass, field, replace
import functools
import math

import sim.constants as _constantes
from sim import famille as _famille
from sim.empire import charger_la_chretiente, charger_regles, noter, peser
from sim.model import _NoBadSpatialField
from sim.ordres import CLERGE
from sim.vassalite import _ticks

NEUTRE = "neutre"  # un pays qui ne reconnaît aucun pape
SOURCE = "eglise"  # la source de la taxe qu'il garde
SCEAU, RENOM, IMPOT, ROYAUME = "sceau", "renom", "impot", "royaume"
# Pourquoi un prince est excommunié.
GUERRE, COLERE = "guerre", "colere"
# Ce que le monde retient, pour les nouvelles.
OBEDIENCE, FRAPPE, ABSOUS, OUVERTURE, NOUVEAU_PAPE, SANS_EFFET = "obedience", "frappe", "absous", "ouverture", "nouveau_pape", "sans_effet"
_NATURE = "Église"
_JOUR_DU_MOIS = 16  # le lendemain du jour où les ordres se jugent


# --- Ce que le monde garde ------------------------------------------------------------------

@dataclass(frozen=True)
class Excommunication(_NoBadSpatialField):
    """`pape` : celui qui l'a prononcée ; `cause` : une guerre contre l'Église, ou un clergé en colère ; `personne` : le prince
    qu'elle frappe."""

    depuis: int
    pape: str
    cause: str
    personne: str | None


@dataclass(frozen=True)
class Concile(_NoBadSpatialField):
    """Un concile réuni. `clot` : le tick où il élit ou se sépare ; `reponses` : maison → vrai si elle le suit."""

    identifiant: str
    ouvert: int
    clot: int
    reponses: dict = field(default_factory=dict)


@dataclass
class Eglise:
    """`obediences` : pays catholique → le pape qu'il reconnaît, ou `neutre` ; `quittes` : pays sans pape → celui qu'il a quitté ;
    `changements` : maison → le tick du dernier ;
    `excommunies` : maison → son `Excommunication` ; `absous` : maison → le tick où elle a fait pénitence ; `concile` : celui qui
    siège ; `elus` : les conciles qui ont élu un pape ; `faits` : ce qui s'est passé, pour les nouvelles."""

    obediences: dict = field(default_factory=dict)
    quittes: dict = field(default_factory=dict)
    changements: dict = field(default_factory=dict)
    excommunies: dict = field(default_factory=dict)
    absous: dict = field(default_factory=dict)
    concile: Concile | None = None
    elus: list = field(default_factory=list)
    faits: list = field(default_factory=list)

    def en_document(self) -> dict:
        concile = self.concile
        document = {"obediences": dict(sorted(self.obediences.items())), "quittes": dict(sorted(self.quittes.items())),
                    "changements": dict(sorted(self.changements.items())),
                    "excommunies": {m: dict(vars(e)) for m, e in sorted(self.excommunies.items())}, "absous": dict(sorted(self.absous.items())),
                    "concile": None if concile is None else {**vars(concile), "reponses": dict(sorted(concile.reponses.items()))},
                    "elus": list(self.elus), "faits": [dict(fait) for fait in self.faits]}
        return {cle: valeur for cle, valeur in document.items() if valeur}


def installer(monde) -> None:
    """Le Schisme du premier jour, et la taxe que gardent les pays qui ont quitté leur pape."""
    connues, lue = {m.id for m in monde.maisons}, charger_la_chretiente()
    monde.eglise = Eglise(obediences={m: pape for m, pape in lue.obediences.items() if m in connues},
                          quittes={m: pape for m, (pape, _depuis) in lue.quittes.items() if m in connues},
                          changements={m: depuis for m, (_pape, depuis) in lue.quittes.items() if m in connues})
    for maison, pape in sorted(monde.eglise.obediences.items()):
        if pape == NEUTRE:
            _garder_les_taxes(monde, maison)


def eglise_de(monde) -> Eglise | None:
    """None dans un monde construit à la main, qui n'a pas de papes."""
    return getattr(monde, "eglise", None)


def est_catholique(monde, maison) -> bool:
    etat = eglise_de(monde)
    return etat is not None and maison in etat.obediences


def obedience_de(monde, maison) -> str | None:
    """Le pape du pays, ou `neutre` ; None quand sa foi n'en a pas."""
    etat = eglise_de(monde)
    return None if etat is None else etat.obediences.get(maison)


def pape_de(monde, maison) -> str | None:
    """Le pape que ce pays reconnaît, None s'il n'en reconnaît aucun."""
    pape = obedience_de(monde, maison)
    return None if pape == NEUTRE else pape


def par_id(monde) -> dict:
    """identifiant → `{id, nom, siege}` : les deux papes de 1400, puis ceux que les conciles ont élus."""
    lue, etat = charger_la_chretiente(), eglise_de(monde)
    return {p.id: p for p in (*lue.papes, *(c for c in lue.conciles if etat is not None and c.id in etat.elus))}


def dire(monde, pape) -> str:
    """« le pape de Rome », « le pape d'Avignon »."""
    from sim.phrases import de
    return f"le pape {de(par_id(monde)[pape].nom)}"


def suivis(lecture) -> dict:
    """pape → les pays qui le reconnaissent et tiennent encore une terre ; un pape que nul ne suit n'y est pas."""
    lus = {}
    for maison in lecture.pays:
        pape = pape_de(lecture.monde, maison)
        if pape is not None:
            lus.setdefault(pape, []).append(maison)
    return {pape: lus[pape] for pape in par_id(lecture.monde) if pape in lus}


def autre_obedience(monde, une, autre) -> bool:
    """Vrai quand les deux pays reconnaissent chacun un pape, et pas le même."""
    ici, la = pape_de(monde, une), pape_de(monde, autre)
    return ici is not None and la is not None and ici != la


def excommunication_de(monde, maison) -> Excommunication | None:
    etat = eglise_de(monde)
    return None if etat is None else etat.excommunies.get(maison)


def est_excommunie(monde, maison) -> bool:
    return excommunication_de(monde, maison) is not None


def doit_le_combattre(monde, maison, cible) -> bool:
    """Vrai quand `maison` suit le pape qui a excommunié le prince de ce pays : c'est une raison de guerre."""
    frappe = excommunication_de(monde, cible)
    return frappe is not None and pape_de(monde, maison) == frappe.pape


def a_combattre(monde, maison) -> set:
    """Les pays dont le prince est excommunié par le pape que `maison` suit."""
    etat = eglise_de(monde)
    return set() if etat is None else {cible for cible in etat.excommunies if doit_le_combattre(monde, maison, cible)}


# --- Reconnaître un pape ------------------------------------------------------------------------

def _garder_les_taxes(monde, maison) -> None:
    from sim.modificateurs import poses_d_un_choix
    poses_d_un_choix(monde, NEUTRE, "Sans pape", f"{SOURCE}:{maison}", maison, {ROYAUME: {IMPOT: charger_regles().obedience["sans_pape_impot"]}})


def tient_le_siege(lecture, maison) -> bool:
    """Vrai quand le siège du pape qu'elle reconnaît est sur ses terres."""
    pape = pape_de(lecture.monde, maison)
    return pape is not None and lecture.tenants.get(par_id(lecture.monde)[pape].siege) == maison


def refus_de_reconnaitre(lecture, maison, pape, sceau) -> str | None:
    """Pourquoi ce pays ne peut pas reconnaître ce pape, ou aucun (`neutre`) ; None s'il le peut. `sceau` : ses points libres."""
    from sim import diplomatie, jauges, negoce
    monde, regles = lecture.monde, charger_regles().obedience
    refus = negoce.refus_de_prince(lecture, maison)
    if refus is not None:
        return refus
    if not est_catholique(monde, maison):
        return "votre foi n'a pas de pape"
    if pape != NEUTRE and pape not in suivis(lecture):
        return "nul ne reconnaît ce pape"
    if pape == obedience_de(monde, maison):
        return "vous n'en reconnaissez déjà aucun" if pape == NEUTRE else "vous le reconnaissez déjà"
    if tient_le_siege(lecture, maison):
        return "le siège de votre pape est sur vos terres"
    dernier, attente = eglise_de(monde).changements.get(maison), _ticks(regles["jours_entre"])
    if dernier is not None and lecture.tick - dernier < attente:
        return f"vous venez d'en changer : {diplomatie._dans((dernier + attente - lecture.tick) * _constantes.TICK_DURATION_DAYS)} à attendre"
    voulu = regles["sceau"]
    return jauges.refus_faute_de_points(lecture._regles_des_jauges, SCEAU, voulu, sceau) if sceau < voulu else None


def reconnaitre(monde, maison, pape) -> None:
    """Le pays change de pape : son clergé s'en souvient, et l'excommunication de l'ancien ne l'atteint plus."""
    from sim import diplomatie, jauges, ordres
    lecture, regles = diplomatie.Lecture(monde), charger_regles().obedience
    sceau = jauges.etat(monde, maison, lecture._regles_des_jauges)[SCEAU]
    if refus_de_reconnaitre(lecture, maison, pape, sceau) is not None:
        return
    jauges.depenser(monde, maison, {SCEAU: regles["sceau"]}, lecture._regles_des_jauges)
    ordres.retenir(monde, maison, CLERGE, OBEDIENCE, "Vous avez changé de pape", regles["clerge"], regles["clerge_annees"])
    _suivre(monde, maison, pape)
    noter(eglise_de(monde), monde.ticks_ecoules, OBEDIENCE, maison, pape=pape)


def _suivre(monde, maison, pape) -> None:
    from sim.modificateurs import retirer
    etat, ancien = eglise_de(monde), pape_de(monde, maison)
    retirer(monde, f"{SOURCE}:{maison}")
    etat.obediences = {**etat.obediences, maison: pape}
    etat.quittes = {**{m: quitte for m, quitte in etat.quittes.items() if m != maison}, **({maison: ancien} if pape == NEUTRE else {})}
    etat.changements = {**etat.changements, maison: monde.ticks_ecoules}
    if pape == NEUTRE:
        _garder_les_taxes(monde, maison)
    frappe = etat.excommunies.get(maison)
    if frappe is not None and frappe.pape != pape:
        _lever(etat, maison)


# --- L'excommunication -----------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def maisons_d_eglise() -> frozenset:
    """Le pape et les princes-évêques : les pays que la table des puissances dit d'Église."""
    from sim.maisons import charger_maisons
    from sim.pays_servis import tete_de_puissance
    from sim.puissances import charger_table
    maisons = charger_maisons()
    return frozenset(tete_de_puissance(p.id, maisons) for p in charger_table().puissances if p.nature == _NATURE)


def qui_frapperait(monde, maison, cible) -> str | None:
    """Le pape qui excommunierait ce prince s'il attaquait ce pays : le sien, quand la cible est d'Église et le reconnaît aussi."""
    pape = pape_de(monde, maison)
    menace = pape is not None and cible in maisons_d_eglise() and pape_de(monde, cible) == pape and not est_excommunie(monde, maison)
    return pape if menace else None


def _excommunier(monde, maison, cause) -> None:
    etat, tick, pape = eglise_de(monde), monde.ticks_ecoules, pape_de(monde, maison)
    chef = _famille.chef_de(monde, maison)
    frappe = Excommunication(tick, pape, cause, None if chef is None else chef.id)
    etat.excommunies = {**etat.excommunies, maison: frappe}
    noter(etat, tick, FRAPPE, maison, personne=frappe.personne, pape=pape, cause=cause)


def _lever(etat, maison) -> None:
    etat.excommunies = {m: e for m, e in etat.excommunies.items() if m != maison}


def la_guerre_est_declaree(monde, guerre) -> None:
    """Le pape de l'agresseur le frappe quand il attaque l'Église."""
    if qui_frapperait(monde, guerre.agresseur, guerre.defenseur) is not None:
        _excommunier(monde, guerre.agresseur, GUERRE)


def florins_de_la_penitence(monde, maison) -> int:
    from sim import gages
    return math.ceil(charger_regles().excommunication["penitence_mois"] * gages.recettes_du_mois(monde, maison))


def refus_de_la_penitence(lecture, maison, pieces) -> str | None:
    """Pourquoi ce prince ne peut pas faire pénitence, ou None. `pieces` : ce que son trésor a de libre."""
    from sim import monnaie
    monde, frappe = lecture.monde, excommunication_de(lecture.monde, maison)
    if frappe is None:
        return "vous n'êtes pas excommunié"
    if any(g.agresseur == maison and g.defenseur in maisons_d_eglise() and pape_de(monde, g.defenseur) == frappe.pape for g in monde.guerres):
        return "vous faites encore la guerre à l'Église"
    voulues = florins_de_la_penitence(monde, maison)
    return monnaie.refus_faute_de_pieces(voulues, pieces) if pieces < voulues else None


def faire_penitence(monde, maison) -> None:
    """Le prince paie au siège du pape qui l'a frappé et perd du Renom ; son clergé lui pardonne."""
    from sim import diplomatie, jauges, monnaie, ordres
    lecture, regles, etat = diplomatie.Lecture(monde), charger_regles().excommunication, eglise_de(monde)
    if refus_de_la_penitence(lecture, maison, monnaie.tresor_de(monde, maison)) is not None:
        return
    frappe = etat.excommunies[maison]
    monnaie.payer(monde, maison, florins_de_la_penitence(monde, maison), monnaie.HONNEURS, par_id(monde)[frappe.pape].siege)
    jauges.deplacer_les_jauges(monde, maison, {RENOM: regles["penitence_renom"]}, lecture._regles_des_jauges)
    ordres.retenir(monde, maison, CLERGE, ABSOUS, "Votre pénitence", regles["penitence_clerge"], regles["penitence_clerge_annees"])
    etat.absous = {**etat.absous, maison: monde.ticks_ecoules}
    _lever(etat, maison)
    noter(etat, monde.ticks_ecoules, ABSOUS, maison, personne=frappe.personne, pape=frappe.pape)


def jours_avant_la_frappe(monde, maison) -> int | None:
    """Les jours que son pape laisse encore au prince dont le clergé est en colère ; None quand rien ne le menace. Une pénitence lui
    rend tout le délai."""
    from sim import ordres
    etat, des_ordres, tick = eglise_de(monde), ordres.ordres_de(monde), monde.ticks_ecoules
    if des_ordres is None or pape_de(monde, maison) is None or maison in etat.excommunies:
        return None
    lu, depuis = des_ordres.etats.get(maison, {}).get(CLERGE, (None, tick))
    passes = (tick - max(depuis, etat.absous.get(maison, 0))) * _constantes.TICK_DURATION_DAYS
    return max(0, charger_regles().excommunication["jours_de_colere"] - passes) if lu == ordres.COLERE else None


def _frapper_les_colereux(monde) -> None:
    """Un clergé trop longtemps en colère finit par se plaindre au pape."""
    from sim import ordres
    des_ordres = ordres.ordres_de(monde)
    for maison in () if des_ordres is None else sorted(des_ordres.etats):
        if jours_avant_la_frappe(monde, maison) == 0:
            _excommunier(monde, maison, COLERE)


# --- Les conciles ------------------------------------------------------------------------------------

def concile_de(monde) -> Concile | None:
    etat = eglise_de(monde)
    return None if etat is None else etat.concile


def concile_par_id(identifiant):
    return next(c for c in charger_la_chretiente().conciles if c.id == identifiant)


def jours_pour_repondre(monde) -> int:
    """Les jours qui restent pour répondre au concile ; 0 quand il est trop tard ou qu'aucun ne siège."""
    concile = concile_de(monde)
    if concile is None:
        return 0
    return max(0, charger_regles().concile["jours_pour_repondre"] - (monde.ticks_ecoules - concile.ouvert) * _constantes.TICK_DURATION_DAYS)


def refus_de_repondre_au_concile(monde, maison) -> str | None:
    concile = concile_de(monde)
    if concile is None or not jours_pour_repondre(monde):
        return "aucun concile n'attend votre réponse"
    if not est_catholique(monde, maison):
        return "votre foi n'a pas de concile"
    return "vous avez déjà répondu au concile" if maison in concile.reponses else None


def repondre_au_concile(monde, maison, suit) -> None:
    if refus_de_repondre_au_concile(monde, maison) is None:
        etat = eglise_de(monde)
        etat.concile = replace(etat.concile, reponses={**etat.concile.reponses, maison: suit})


def part_du_concile(lecture) -> float:
    """La part des habitants des pays catholiques dont le prince suit le concile."""
    concile, tous = concile_de(lecture.monde), [m for m in lecture.pays if est_catholique(lecture.monde, m)]
    habitants = sum(map(lecture.habitants, tous))
    return sum(lecture.habitants(m) for m in tous if concile.reponses.get(m)) / habitants if habitants else 0.0


def peser_le_concile(lecture, maison) -> dict:
    """Ce que pèse le concile pour ce pays."""
    from sim import empire
    monde, poids, concile = lecture.monde, charger_regles().poids_du_concile, concile_de(lecture.monde)
    prince, empereur = _famille.gouvernant(monde, maison), empire.empereur_de(monde)
    traits = () if prince is None else prince.traits
    suivent = sum(concile.reponses.get(allie) is True for allie in lecture.allies(maison))
    scrupule = (_famille.tirage(monde.graine_de_la_famille, concile.identifiant, "pour", maison)
                - _famille.tirage(monde.graine_de_la_famille, concile.identifiant, "contre", maison))
    return peser((
        ("lassitude", poids["lassitude"]), ("sans_pape", poids["sans_pape"] * (pape_de(monde, maison) is None)),
        ("son_siege", poids["son_siege"] * tient_le_siege(lecture, maison)),
        ("empereur", poids["empereur"] * (concile.reponses.get(empereur) is True and empire.est_de_l_empire(lecture, maison))),
        ("allies", min(poids["allies_au_plus"], poids["allies"] * suivent)),
        ("caractere", sum(poids["traits"].get(trait, 0) for trait in traits)), ("conscience", poids["conscience"] * scrupule)))


def _ouvrir_un_concile(monde, prevu) -> None:
    """Le concile s'ouvre au jour de l'histoire, si le Schisme dure encore."""
    from sim import diplomatie
    if len(suivis(diplomatie.Lecture(monde))) > 1:
        etat = eglise_de(monde)
        etat.concile = Concile(prevu.id, monde.ticks_ecoules, prevu.elit)
        noter(etat, monde.ticks_ecoules, OUVERTURE, None, concile=prevu.id)


def _clore_le_concile(monde) -> None:
    """Il élit un pape quand assez de monde le suit, et ceux-là seuls le reconnaissent."""
    from sim import diplomatie, ordres
    etat, regles, tick, lecture = eglise_de(monde), charger_regles().concile, monde.ticks_ecoules, diplomatie.Lecture(monde)
    concile, part = etat.concile, part_du_concile(lecture)
    etat.concile = None
    if part < regles["part_pour_elire"]:
        noter(etat, tick, SANS_EFFET, None, concile=concile.identifiant)
        return
    etat.elus = [*etat.elus, concile.identifiant]
    fideles = [m for m in lecture.pays if concile.reponses.get(m) and est_catholique(monde, m)]
    for maison in fideles:
        _suivre(monde, maison, concile.identifiant)
        ordres.retenir(monde, maison, CLERGE, NOUVEAU_PAPE, "Vous avez suivi le concile", regles["clerge"], regles["clerge_annees"])
    noter(etat, tick, NOUVEAU_PAPE, None, concile=concile.identifiant, pays=len(fideles))


# --- Le maillon de l'Église ------------------------------------------------------------------------------

def suivre_les_princes(monde) -> None:
    """Une excommunication s'éteint avec le prince qu'elle frappait. Joué avant le tick, juste après la vie des familles : le tick ne
    lit pas les personnes."""
    etat = eglise_de(monde)
    for maison, frappe in () if etat is None else list(etat.excommunies.items()):
        chef = _famille.chef_de(monde, maison)
        if (None if chef is None else chef.id) != frappe.personne:
            _lever(etat, maison)


def avancer(monde) -> None:
    """Un jour de l'Église : un concile s'ouvre ou se sépare ; une fois par mois, le pape écoute les clergés en colère."""
    etat = eglise_de(monde)
    if etat is None or not etat.obediences:
        return
    tick = monde.ticks_ecoules
    if etat.concile is not None and tick >= etat.concile.clot:
        _clore_le_concile(monde)
    for prevu in charger_la_chretiente().conciles:
        if tick == prevu.ouvre:
            _ouvrir_un_concile(monde, prevu)
    if tick % _constantes.FENETRE_FLUX_TICKS == _JOUR_DU_MOIS:
        _frapper_les_colereux(monde)
