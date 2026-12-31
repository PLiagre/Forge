"""Ce qu'un pays de l'IA fait de ses vassaux, par les gestes du joueur. Ni écriture ni aléa.

Une fois par mois, au jour de sa part, il fait au plus un geste, le premier qui a une raison : céder à un révolté qui compte,
ménager un mécontent, presser les fidèles quand la guerre vide son trésor, revenir à la coutume, reprendre les terres d'un
petit vassal. Son chef y met son caractère : un prince dur presse aussi en paix, ne ménage personne et ne cède pas ; il
envoie ses hommes au siège du révolté (`rebelle_a_soumettre`, que lisent la levée et la marche de `sim/ia.py`). Les seuils
vivent dans `data/vassalite.toml`, section `ia` ; la gêne, dans `monnaie.toml`.
"""
import math
import zlib

import sim.constants as _constantes
from sim import diplomatie as _diplomatie
from sim import famille as _famille
from sim import gestes_d_etat as _gestes
from sim import jauges as _jauges
from sim import monnaie as _monnaie
from sim import vassalite as _vassalite
from sim.capitales import cle_du_registre
from sim.economie_ia import _Bureau
from sim.ia import _jour_de_la_part


def est_dur(monde, maison) -> bool:
    """Vrai quand le chef de cette maison a le caractère qui ne cède pas."""
    chef = _famille.chef_de(monde, maison)
    return chef is not None and _vassalite.charger_regles().ia["dur"] in chef.traits


def rebelle_a_soumettre(lecture, maison, depart, regles) -> dict | None:
    """Le révolté dont le siège est le plus proche de `depart` en jours de marche : `{place, jours, vassal, siens, hommes}`,
    `siens` étant les hommes qu'il lèverait, et `hommes` ceux que son prince envoie. None pour un prince qui cède, qui fait
    la guerre ou à qui nul ne se refuse."""
    monde, etat = lecture.monde, _vassalite.vassalite_de(lecture.monde)
    sieges = {} if etat is None else {
        vassal: lecture.par_id[vassal].cell_id for vassal, lien in etat.vassaux.items()
        if lien.revolte is not None and vassal in lecture.par_id and lecture.par_id[vassal].suzerain == maison}
    if not sieges or lecture.guerres(maison) or not est_dur(monde, maison):
        return None
    from sim.guerre import jours_de_marche
    portee = jours_de_marche(monde, depart, regles)
    ouverts = sorted((portee[cid], vassal) for vassal, cid in sieges.items() if cid in portee)
    if not ouverts:
        return None
    jours, vassal = ouverts[0]
    siens = _vassalite.ses_hommes(lecture, vassal)
    return {"place": sieges[vassal], "jours": jours, "vassal": vassal, "siens": siens,
            "hommes": math.ceil(_vassalite.charger_regles().ia["fois_ses_hommes"] * (siens + 1))}


class _Prince:
    """Un prince et ses vassaux, du plus mécontent au plus content."""

    def __init__(self, lecture, maison, joueur, comptes):
        self.lecture, self.monde, self.maison, self.regles = lecture, lecture.monde, maison, _vassalite.charger_regles()
        self.bureau = _Bureau(lecture, maison, joueur, comptes)
        self.vassaux = sorted(lecture.vassaux(maison), key=lambda v: (lecture.humeur(v), v))
        self.dur = est_dur(self.monde, maison)

    def lien(self, vassal):
        return _vassalite.vassal_de(self.monde, vassal)

    def niveau(self, vassal) -> str:
        return _vassalite.niveau_d_un_vassal(self.monde, vassal, self.maison, self.regles)[0].id

    def voir(self, sorte, **champs):
        """L'intention si le dépôt l'accepterait aujourd'hui, sinon None."""
        intention = {"type": sorte, "maison": self.maison, **champs}
        return intention if _gestes.verifier(self.monde, intention, self.lecture)[0] is None else None


def _decision(prince, intention, regle, vassal):
    return intention and (intention, {"regle": regle, "vassal": vassal, "humeur": prince.lecture.humeur(vassal)})


def _ceder(p):
    """Elle apaise le révolté qui tient le plus de ses gens, s'il en tient assez ; elle laisse partir les autres."""
    if p.dur:
        return None
    gens = p.regles.ia["part_des_gens_a_garder"] * p.lecture.habitants(p.maison)
    revoltes = [v for v in p.vassaux if p.lien(v).revolte is not None and p.lecture.habitants(v) >= gens]
    vassal = max(revoltes, key=lambda v: (p.lecture.habitants(v), v), default=None)
    return vassal and _decision(p, p.voir(_gestes.APAISER_UN_VASSAL, vassal=vassal), "elle_cede_a_un_revolte", vassal)


def _menager(p):
    """Le plus mécontent, avant qu'il ne refuse : elle lui demande moins, puis lui laisse la haute justice."""
    for vassal in () if p.dur else p.vassaux:
        if p.lecture.humeur(vassal) >= p.regles.ia["humeur_a_menager"]:
            return None
        lien = p.lien(vassal)
        if lien.revolte is not None:
            continue
        doux = min(p.regles.niveaux.values(), key=lambda n: (n.dus, n.id)).id
        if p.niveau(vassal) != doux:
            intention = p.voir(_gestes.REGLER_UN_VASSAL, vassal=vassal, niveau=doux)
        else:
            libres = [i for i, privilege in p.regles.privileges.items() if privilege.absorbable and i not in lien.privileges]
            intention = p.voir(_gestes.ACCORDER_UN_PRIVILEGE, vassal=vassal, privilege=libres[0], accorde=True) if libres else None
        if intention is not None:
            return _decision(p, intention, "elle_menage_un_vassal", vassal)
    return None


def _presser(p):
    """Une guerre vide son trésor : elle demande plus au plus peuplé de ceux qui le supporteront. Un prince dur n'attend pas
    la guerre : il en presse un de plus, une fois en tant d'années."""
    if not (p.bureau.a_court and p.lecture.guerres(p.maison)) and not (p.dur and _y_pense(p, "annees_entre_pressions")):
        return None
    lourd = max(p.regles.niveaux.values(), key=lambda n: (n.dus, n.id)).id
    surs = [v for v in p.vassaux if p.lecture.humeur(v) >= p.regles.ia["humeur_a_presser"] and p.lien(v).refuse is None
            and p.niveau(v) != lourd]
    for vassal in sorted(surs, key=lambda v: (-p.lecture.habitants(v), v)):
        intention = p.voir(_gestes.REGLER_UN_VASSAL, vassal=vassal, niveau=lourd)
        if intention is not None:
            return _decision(p, intention, "elle_presse_un_vassal", vassal)
    return None


def _revenir_a_la_coutume(p):
    """La gêne passée, elle ne presse plus ; un vassal redevenu content rend de nouveau comme les autres."""
    lourd = max(p.regles.niveaux.values(), key=lambda n: (n.dus, n.id)).id
    for vassal in p.vassaux:
        lien = p.lien(vassal)
        if lien.devoirs is None or (lien.devoirs == lourd and (p.dur or p.bureau.a_court)):
            continue
        if lien.devoirs == lourd or p.lecture.humeur(vassal) >= p.regles.ia["humeur_pour_la_coutume"]:
            intention = p.voir(_gestes.REGLER_UN_VASSAL, vassal=vassal, niveau=_vassalite.COMME_LES_AUTRES)
            if intention is not None:
                return _decision(p, intention, "elle_revient_a_la_coutume", vassal)
    return None


def _y_pense(p, delai) -> bool:
    """Vrai un mois en tant d'années, le délai de ce nom, dérivé de son identifiant sans hash salé."""
    mois = p.regles.ia[delai] * _constantes.CALENDAR_DAYS_PER_YEAR // _constantes.FENETRE_FLUX_TICKS
    return p.monde.ticks_ecoules // _constantes.FENETRE_FLUX_TICKS % mois == zlib.crc32(f"vassaux:{p.maison}".encode("utf-8")) % mois


def _absorber(p):
    """En paix, avec du Sceau à dépenser, elle reprend les terres du plus petit de ceux qui le lui laissent faire."""
    sceau = _jauges.etat(p.monde, p.maison, p.lecture._regles_des_jauges)[_diplomatie.SCEAU]
    if not _y_pense(p, "annees_entre_absorptions") or p.lecture.guerres(p.maison) or sceau < p.regles.ia["sceau_pour_absorber"]:
        return None
    for vassal in sorted(p.vassaux, key=lambda v: (p.lecture.habitants(v), v)):
        intention = p.voir(_gestes.ABSORBER_UN_VASSAL, vassal=vassal, commence=True)
        if intention is not None:
            return _decision(p, intention, "elle_reprend_des_terres", vassal)
    return None


_GESTES_DU_MOIS = (_ceder, _menager, _presser, _revenir_a_la_coutume, _absorber)


def decider(lecture, maisons, joueur, pleine) -> list:
    """`[{maison, intention, raison}]`, `maisons` étant celles que mène l'IA. `pleine` : la fenêtre des flux est pleine."""
    monde = lecture.monde
    if not pleine or _vassalite.vassalite_de(monde) is None or _monnaie.monnaie_de(monde) is None:
        return []
    fiches = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}
    comptes, decisions = _monnaie.charger_regles(), []
    for maison in lecture.suzerains:
        if maison == joueur or not lecture.traite(maison) or not _jour_de_la_part(maison, monde.ticks_ecoules):
            continue
        prince = _Prince(lecture, maison, joueur, comptes)
        decision = next(filter(None, (geste(prince) for geste in _GESTES_DU_MOIS)), None)
        if decision is not None:
            intention, raison = decision
            decisions.append({"maison": dict(fiches.get(maison) or {"sorte": lecture.par_id[maison].sorte, "id": maison}),
                              "intention": intention, "raison": raison})
    return decisions
