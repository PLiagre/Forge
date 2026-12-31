"""Les pages des vassaux : ce qu'ils rendent, ce qu'ils pensent, et ce que le prince peut exiger, accorder ou reprendre.

Une vue dérivée (`sim/pages.py`) : elle lit `sim/vassalite.py` et n'écrit rien. Ce qu'un choix rapporterait se calcule par
la règle du moteur, un vassal qu'il ferait refuser ne rendant plus rien ; chaque refus est celui que le dépôt rendrait.
"""
from dataclasses import replace
import functools
import math

import sim.constants as _constantes
from sim import diplomatie as _diplomatie
from sim import famille as _famille
from sim import gestes_d_etat as _gestes
from sim import monnaie as _monnaie
from sim import vassalite as _vassalite
from sim.constants import dire_date
from sim.diplomatie_servie import I_HOMMES, I_NON, I_OPINION, I_SUZERAIN, dire_annees, dire_hommes, nombre
from sim.flux import _jours_de_fenetre
from sim.guerre import ecrire_nombre
from sim.pages import (ATTENTION, BON, MAUVAIS, MESURE, NORMAL, REGLAGE, SOURD, TITRE, UN_VOLET, UNE_PAGE, UNE_TERRE,
                       VOLET_DES_ARMEES, PageInconnue, bulle, case, compte, decision, dire_jours, dire_signe, geste, jauge, ligne,
                       rangee, section, signe, ton_du_signe, vers)
from sim.phrases import a, de, le, sujet
from sim.province_servie import ecrire_masse

VASSAUX, VASSAL = "vassaux", "vassal"
# Au plus tant de vassaux nommés dans la liste, et tant de mécontents dans une infobulle ; les autres se comptent.
_LIGNES_AU_PLUS, _NOMS_AU_PLUS = 40, 5
_POUR_CENT = 100
I_VASSAL, I_FLORINS, I_GRAIN, I_REFUS = "Cabinet/ecu", "BarreDuPays/tresor", "BarreDuPays/grain", "AlertesEtOrdres/cadenas"
I_REVOLTE, I_ABSORBE, I_CEDER, I_GENS = "AlertesEtOrdres/defi", "Cabinet/recevoir", "Cabinet/ceder", "ModesDeCarte/population"
I_CADEAU, I_SCEAU = "Diplomatie/cadeau", "BarreDuPays/sceau"
_ICONES_DES_NIVEAUX = {"menages": "Cabinet/moins", "coutume": "Cabinet/ecu", "presses": "Cabinet/plus"}
_ICONES_DES_PRIVILEGES = {"haute_justice": "BarreDuPays/droit", "fief_hereditaire": "Cabinet/chateau", "exemption_d_ost": I_HOMMES}
_SCELLE = "Cabinet/sceau_cire"
# Ce qui a fini : ce qu'on en dit, son icône et son ton pour qui était le suzerain.
_ISSUES = {_vassalite.ABSORBE: ("ses terres sont à vous", I_ABSORBE, BON), _vassalite.PARTI: ("a changé de suzerain", I_REVOLTE, MAUVAIS),
           _vassalite.SOUMIS: ("s'est soumis", "AlertesEtOrdres/coche", BON), _vassalite.RENTRE: ("est rentré chez lui", I_REFUS, ATTENTION)}


class _Devoirs:
    """Ce que chaque vassal du pays rend, et ce qu'il rendrait avec un autre niveau ou d'autres privilèges."""

    def __init__(self, c):
        self.c, self.lecture, self.monde, self.regles = c, c.lecture, c.monde, _vassalite.charger_regles()
        self.vassaux = self.lecture.vassaux(c.maison)

    @functools.cached_property
    def _coutume(self) -> dict:
        return {} if _monnaie.monnaie_de(self.monde) is None else _monnaie.coutume_des_vassaux(self.monde, self.c.maison)

    def lien(self, vassal):
        return _vassalite.vassal_de(self.monde, vassal)

    def niveau(self, vassal):
        return _vassalite.niveau_d_un_vassal(self.monde, vassal, self.c.maison, self.regles)[0]

    def humeur(self, vassal, niveau=None) -> float:
        """Ce qu'il penserait si ce niveau remplaçait le sien : la lassitude d'être pressé repart de rien."""
        lue = self.lecture.humeur(vassal)
        if niveau is None or niveau.id == self.niveau(vassal).id:
            return lue
        las = math.fsum(r["points"] for r in self.lecture.raisons_du_vassal(vassal) if r["regle"] == _vassalite.LASSITUDE)
        return lue - las - self.niveau(vassal).humeur + niveau.humeur

    def refuserait(self, vassal, humeur) -> bool:
        """Vrai si, à cette humeur, il ne rendrait rien au milieu du mois."""
        lien, seuils = self.lien(vassal), self.regles.seuils
        if lien.revolte is not None:
            return True
        tranquille = lien.soumis is not None and lien.soumis > self.c.tick
        return humeur <= seuils["calme"] if lien.refuse is not None else humeur < seuils["refuse"] and not tranquille

    def _part(self, vassal, sorte, niveau, privileges=None, refuse=False) -> float:
        lien = self.lien(vassal)
        libre = replace(lien, refuse=None, revolte=None, privileges=lien.privileges if privileges is None else privileges)
        return 0.0 if refuse else _vassalite.facteur(self.regles, libre, niveau, sorte)

    def florins(self, vassal, niveau=None, privileges=None, refuse=None) -> float:
        """Les pièces qu'il rend par mois ; avec un autre niveau ou d'autres privilèges, celles qu'il rendrait."""
        refuse = self.lien(vassal).refuse is not None or self.lien(vassal).revolte is not None if refuse is None else refuse
        return self._coutume.get(vassal, 0.0) * self._part(vassal, _vassalite.DUS, niveau or self.niveau(vassal), privileges, refuse)

    def ses_gens(self, vassal, niveau=None, privileges=None, refuse=None) -> float:
        """Ceux de ses gens qui comptent dans les hommes du prince."""
        refuse = self.lien(vassal).refuse is not None or self.lien(vassal).revolte is not None if refuse is None else refuse
        servent = self.lecture._terres.servent.get(vassal, 0.0)
        return servent * self._part(vassal, _vassalite.HOMMES, niveau or self.niveau(vassal), privileges, refuse)

    def hommes(self, gens_de_plus) -> int:
        """Les hommes que le pays tiendrait si tant de gens de plus servaient."""
        regles = self.lecture.regles_de_guerre
        gens = self.lecture._terres.servent.get(self.c.maison, 0) + gens_de_plus
        return max(0, min(regles.hommes_maximum, math.floor(regles.part_du_pays * gens)))

    def grain(self, vassal) -> float:
        """Les kilos de grain qu'il a envoyés à son suzerain pendant les jours observés."""
        noms = self.monde.routes_des_lieux.noms
        if vassal not in noms:
            return 0.0
        rang = noms.index(vassal)
        return math.fsum(jour.du[rang] for jour in _jours_de_fenetre(self.monde))


def page_du_vassal(vassal) -> dict:
    return vers(UNE_PAGE, VASSAL, vassal)


def _offert(c, nom, icone, intention, **plus) -> dict:
    """Le geste avec le refus que son dépôt aurait : les gestes du jour, déjà déposés, comptent."""
    return geste(nom, icone, intention, refus=_gestes.verifier(c.monde, intention, c.lecture)[0], **plus)


def _florins(pieces) -> str:
    return f"{ecrire_nombre(pieces, 0)} florin{'' if round(pieces) <= 1 else 's'}"


# --- Tous les vassaux -----------------------------------------------------------------------

def _mesure(c, devoirs) -> dict:
    pieces, combien = math.fsum(map(devoirs.florins, devoirs.vassaux)), len(devoirs.vassaux)
    grain = math.fsum(map(devoirs.grain, devoirs.vassaux))
    avec, sans = c.lecture.hommes(c.maison), devoirs.hommes(-math.fsum(map(devoirs.ses_gens, devoirs.vassaux)))
    return rangee("rendent", ecrire_nombre(pieces, 0), case(f"florins par mois, {combien} vassa{'l' if combien == 1 else 'ux'}", SOURD),
                  icone=I_VASSAL, ton=TITRE,
                  infobulle=bulle("Ce qu'ils vous rendent", ligne("Par mois", _florins(pieces), BON if pieces else SOURD),
                                  ligne("Grain en trente jours", ecrire_masse(grain)), ligne("Hommes de plus à tenir", dire_hommes(avec - sans))))


def _les_devoirs_de_tous(c, devoirs) -> dict:
    """Un niveau par rangée, avec ce qu'il rapporterait : qui refuserait ne rend plus rien."""
    choisi, _depuis = _vassalite.niveau_de_tous(c.monde, c.maison, devoirs.regles)
    concernes = [v for v in devoirs.vassaux if devoirs.lien(v).devoirs is None]
    rangees = []
    for niveau in devoirs.regles.niveaux.values():
        refusent = {v for v in concernes if devoirs.refuserait(v, devoirs.humeur(v, niveau))}
        pieces = math.fsum(devoirs.florins(v, niveau, refuse=v in refusent) if v in concernes else devoirs.florins(v) for v in devoirs.vassaux)
        gens = math.fsum(devoirs.ses_gens(v, niveau, refuse=v in refusent) - devoirs.ses_gens(v) for v in concernes)
        nommes = [ligne(c.nom(v), "refuserait", MAUVAIS) for v in sorted(refusent, key=devoirs.lecture.humeur)[:_NOMS_AU_PLUS]]
        if len(refusent) > _NOMS_AU_PLUS:
            nommes.append(ligne(f"et {len(refusent) - _NOMS_AU_PLUS} autres", "refuseraient", MAUVAIS))
        dit, ici = f"Devoirs de tous : {niveau.nom.lower()}", niveau.id == choisi.id
        intention = {"type": _gestes.REGLER_LES_DEVOIRS, "maison": c.maison, "niveau": niveau.id}
        icone = _ICONES_DES_NIVEAUX.get(niveau.id, _SCELLE)
        infobulle = bulle(dit, compte("Par mois", pieces, " florins"), ligne("Vos hommes", dire_hommes(devoirs.hommes(gens))),
                          *([compte("Leur humeur", niveau.humeur)] if niveau.humeur else []), *nommes)
        cases = [signe(niveau.humeur, I_OPINION)] if niveau.humeur else []
        if refusent:
            cases.append(case(f"{len(refusent)} refus", MAUVAIS, I_REFUS))
        rangees.append(rangee(niveau.id, niveau.nom, *cases, signe(pieces), choisie=ici, icone=icone, infobulle=infobulle,
                              agir=None if ici else _offert(c, dit, icone, intention, infobulle=infobulle)))
    return section("Ce que vous demandez à tous", rangees, droite="florins par mois", forme=REGLAGE)


def _ou_il_en_est(devoirs, vassal) -> tuple | None:
    """`(ce qu'il fait, icône, ton)` d'un vassal qui refuse, se révolte ou dont on reprend les terres."""
    lien = devoirs.lien(vassal)
    if lien.revolte is not None:
        return "révolté", I_REVOLTE, MAUVAIS
    if lien.refuse is not None:
        return "refuse", I_REFUS, MAUVAIS
    return ("repris", I_ABSORBE, BON) if lien.absorbe is not None else None


def _raisons(devoirs, vassal) -> list:
    return [compte(r["nom"], r["points"]) for r in devoirs.lecture.raisons_du_vassal(vassal)]


def _un_vassal(c, devoirs, vassal) -> dict:
    humeur, pieces, en_est, niveau = devoirs.lecture.humeur(vassal), devoirs.florins(vassal), _ou_il_en_est(devoirs, vassal), devoirs.lien(vassal).devoirs
    cases = [case(icone=_ICONES_DES_PRIVILEGES.get(p, _SCELLE)) for p in devoirs.lien(vassal).privileges]
    if niveau is not None:
        cases.append(case(icone=_ICONES_DES_NIVEAUX.get(niveau, _SCELLE)))
    if en_est is not None:
        cases.append(case(*en_est[:1], en_est[-1], en_est[1]))
    infobulle = bulle(c.nom(vassal), *_raisons(devoirs, vassal), compte("Son humeur", humeur), ligne("Rend par mois", _florins(pieces)))
    return c.pays(vassal, vassal, *cases, case(ecrire_nombre(pieces, 0), SOURD), signe(humeur), ton=NORMAL if en_est is None else en_est[-1],
                  infobulle=infobulle, mene=page_du_vassal(vassal))


def _la_liste(c, devoirs) -> dict:
    ranges = sorted(devoirs.vassaux, key=lambda v: (devoirs.lecture.humeur(v), v))
    rangees = [_un_vassal(c, devoirs, v) for v in ranges[:_LIGNES_AU_PLUS]]
    if len(ranges) > _LIGNES_AU_PLUS:
        reste = len(ranges) - _LIGNES_AU_PLUS
        rangees.append(rangee("autres", f"et {reste} autre{'s' if reste > 1 else ''}, plus fidèles", icone=I_VASSAL, ton=SOURD))
    return section("Vos vassaux", rangees, droite="florins · humeur", vide="Aucun vassal ne relève de vous.")


def _les_hommages(c) -> dict:
    """Les pays qui rendent hommage au vôtre : ils ne doivent rien que de ne pas vous combattre."""
    des_miens = [m for m in c.lecture.pays if m != c.maison and c.maison in c.lecture.chaine(m)]
    return section("Qui vous rend hommage", [
        c.pays(f"hommage:{m}", m, signe(c.lecture.opinion(m, c.maison)), mene=vers(UNE_PAGE, "pays", m)) for m in des_miens], droite="vous estime")


def _ce_qui_a_fini(c) -> dict:
    rangees = []
    for rang, fait in enumerate(reversed(_vassalite.vassalite_de(c.monde).finis)):
        if fait["suzerain"] != c.maison or fait["vassal"] not in c.releve.par_id:
            continue
        dit, icone, ton = _ISSUES[fait["issue"]]
        nouveau = [] if fait["nouveau"] is None else [ligne("Relève maintenant", de(c.nom(fait["nouveau"])), MAUVAIS)]
        rangees.append(rangee(f"fini:{rang}", c.nom(fait["vassal"]), case(dit, ton), icone=icone,
                              infobulle=bulle(c.nom(fait["vassal"]), ligne(dit, dire_date(fait["tick"])), *nouveau)))
    return section("Récemment", rangees)


def page_des_vassaux(c) -> dict:
    """Ce qu'ils rendent, ce qu'on demande à tous, puis chacun, du plus mécontent au plus fidèle."""
    entete, devoirs = {"titre": "Vos vassaux", "icone": I_VASSAL}, _Devoirs(c)
    if _vassalite.vassalite_de(c.monde) is None:
        return entete | {"sections": [section(None, vide="Ce monde n'a pas de vassaux.")]}
    if not devoirs.vassaux:
        return entete | {"sections": [_la_liste(c, devoirs), _les_hommages(c), _ce_qui_a_fini(c)]}
    return entete | {"sections": [section(None, [_mesure(c, devoirs)], forme=MESURE), _les_devoirs_de_tous(c, devoirs), _la_liste(c, devoirs),
                                  _les_hommages(c), _ce_qui_a_fini(c)]}


# --- Un vassal ----------------------------------------------------------------------------------

def ceder(c, vassal) -> dict:
    """Le geste qui apaise un vassal qui refuse ou se révolte, avec ce qu'il coûte et ce qu'il rend."""
    regles = _vassalite.charger_regles()
    doux = min(regles.niveaux.values(), key=lambda n: (n.dus, n.id))
    accord = c.lecture.regles.souvenirs[_diplomatie.ACCORD]
    return _offert(c, f"Accord avec {c.nom(vassal)}", I_CEDER, {"type": _gestes.APAISER_UN_VASSAL, "maison": c.maison, "vassal": vassal}, libelle="Céder",
                   infobulle=bulle("Lui céder", compte("Renom", regles.revolte["renom_pour_l_apaiser"]), ligne("Ses devoirs", doux.nom.lower()),
                                   compte("Son humeur", doux.humeur + accord.points), ligne("S'en souvient", dire_annees(accord.annees))))


def _reprendre(c, devoirs, vassal) -> dict:
    """Commencer à reprendre ses terres, ou y renoncer."""
    lien, sceau = devoirs.lien(vassal), _vassalite.cout_de_l_absorption(c.lecture, vassal)
    if lien.absorbe is not None:
        return _offert(c, f"Terres laissées {a(c.nom(vassal))}", I_NON, {"type": _gestes.ABSORBER_UN_VASSAL, "maison": c.maison, "vassal": vassal, "commence": False},
                       libelle="Y renoncer", engage=True, infobulle=bulle("Lui laisser ses terres", phrase="Le Sceau déjà dépensé est perdu."))
    par_mois, amer = devoirs.regles.absorption["sceau_par_mois"], c.lecture.regles.souvenirs[_diplomatie.VASSAL_ABSORBE]
    return _offert(c, f"Reprise des terres {de(c.nom(vassal))}", I_ABSORBE, {"type": _gestes.ABSORBER_UN_VASSAL, "maison": c.maison, "vassal": vassal, "commence": True},
                   libelle="Reprendre ses terres", engage=True,
                   infobulle=bulle("Reprendre ses terres", ligne("Coûte", f"{ecrire_nombre(sceau, 0)} de Sceau"),
                                   ligne("Au plus par mois", f"{ecrire_nombre(par_mois, 0)} de Sceau"), ligne("Dure au moins", f"{math.ceil(sceau / par_mois)} mois"),
                                   compte("Son humeur", devoirs.regles.raisons[_vassalite.ABSORPTION].points), compte("L'humeur des autres, à la fin", amer.points)))


def _cadeau(c, vassal) -> dict:
    from sim.diplomatie_servie import _cadeau as cadeau
    return cadeau(c, vassal)


def _ce_qu_il_fait(c, devoirs, vassal) -> dict:
    """Le refus, la révolte ou la reprise en cours, et ce qui vient ensuite."""
    lien, seuils, rangees = devoirs.lien(vassal), devoirs.regles.seuils, []
    if lien.absorbe is not None:
        cout = max(_vassalite.cout_de_l_absorption(c.lecture, vassal), lien.reste)
        rangees.append(rangee("repris", "Vous reprenez ses terres", case(f"encore {ecrire_nombre(math.ceil(lien.reste), 0)}", NORMAL, I_SCEAU), icone=I_ABSORBE, ton=BON,
                              part=1 - lien.reste / cout if cout else 1, infobulle=bulle("Vous reprenez ses terres", ligne("Depuis", dire_date(lien.absorbe)))))
    if lien.revolte is not None:
        offre = c.monde.demandes and next((d for d in reversed(c.monde.demandes) if d.sorte == _vassalite.HOMMAGE and d.de == vassal), None)
        lignes = [ligne("Depuis", dire_date(lien.revolte))]
        if offre is not None and offre.tick >= lien.revolte:
            lignes.append(ligne("Offre son hommage", a(c.nom(offre.a)), MAUVAIS))
        rangees.append(rangee("revolte", "Il cherche un autre maître", case(f"depuis {dire_jours(c.depuis(lien.revolte))}", SOURD), icone=I_REVOLTE, ton=MAUVAIS,
                              infobulle=bulle("Il cherche un autre maître", *lignes)))
        if lien.cerne is not None:
            reste = max(0, devoirs.regles.revolte["jours_pour_le_soumettre"] - c.depuis(lien.cerne))
            rangees.append(rangee("cerne", "Vos hommes tiennent son siège", case(f"se soumet dans {dire_jours(reste)}", BON), icone="AlertesEtOrdres/siege", ton=BON))
    elif lien.refuse is not None:
        patience = seuils["annees_avant_la_revolte"] * _constantes.CALENDAR_DAYS_PER_YEAR - c.depuis(lien.refuse)
        rangees.append(rangee("refuse", "Il refuse ses devoirs", case(f"révolte dans {dire_jours(max(0, patience))}", MAUVAIS), icone=I_REFUS, ton=MAUVAIS,
                              infobulle=bulle("Il refuse ses devoirs", ligne("Depuis", dire_date(lien.refuse)),
                                              ligne("Se calme au-dessus de", dire_signe(seuils["calme"])))))
    if lien.soumis is not None and lien.soumis > c.tick:
        rangees.append(rangee("soumis", "Il se tient tranquille", case(f"jusqu'au {dire_date(lien.soumis)}", SOURD), icone="AlertesEtOrdres/coche"))
    return section("Où il en est", rangees)


def _son_chef(c, vassal) -> list:
    chef = _famille.chef_de(c.monde, vassal)
    if chef is None:
        return []
    traits, ans = _famille.regles_de_la_famille()["traits"], _famille.age(chef, c.tick)
    dits = [traits[t] for t in chef.traits]
    return [rangee("chef", chef.nom, *([case(", ".join(t["noms"][chef.sexe].lower() for t in dits), SOURD)] if dits else []), case(f"{ans} ans", NORMAL), icone=I_SUZERAIN,
                   infobulle=bulle(chef.nom, *(ligne(t["noms"][chef.sexe], t["dit"]) for t in dits)))]


def _ce_qu_il_rend(c, devoirs, vassal) -> dict:
    fiche, lecture = c.releve.par_id[vassal], c.lecture
    gens, hommes = lecture.habitants(vassal), c.lecture.hommes(c.maison) - devoirs.hommes(-devoirs.ses_gens(vassal))
    lieux = [(cid, lieu.rang) for (cid, rang), lieu in sorted(c.releve.lieux.items()) if lieu.maitre == vassal]
    noms = [c.releve.lieu(cid, rang) for cid, rang in lieux]
    return section("Ce qu'il est, ce qu'il rend", [
        *_son_chef(c, vassal),
        rangee("terres", "Ses terres", case(f"{len(lieux)} lieu{'x' if len(lieux) > 1 else ''}", NORMAL), icone="Cabinet/terres",
               infobulle=bulle("Ses terres", *(ligne(nom, f"{nombre(c.monde.cells[cid].lieux[rang].population)} habitants") for nom, (cid, rang) in zip(noms, lieux))),
               mene=vers(UNE_TERRE, fiche.cell_id) if fiche.cell_id in c.monde.cells else None),
        rangee("habitants", "Habitants", case(nombre(gens)), icone=I_GENS),
        rangee("florins", "Florins par mois", case(ecrire_nombre(devoirs.florins(vassal), 0)), icone=I_FLORINS),
        rangee("grain", "Grain en trente jours", case(ecrire_masse(devoirs.grain(vassal))), icone=I_GRAIN),
        rangee("hommes", "Hommes que vous tenez par lui", case(nombre(hommes)), icone=I_HOMMES)])


def _ses_devoirs(c, devoirs, vassal) -> dict:
    """Comme les autres, ou un niveau à lui."""
    lien, tous, rangees = devoirs.lien(vassal), _vassalite.niveau_de_tous(c.monde, c.maison, devoirs.regles)[0], []
    a_lui = [(n.id, n, n.nom) for n in devoirs.regles.niveaux.values() if n.id != tous.id or lien.devoirs == n.id]
    for cle, niveau, nom in ((_vassalite.COMME_LES_AUTRES, tous, f"Comme les autres : {tous.nom.lower()}"), *a_lui):
        humeur = devoirs.humeur(vassal, niveau)
        refuse, ici = devoirs.refuserait(vassal, humeur), (lien.devoirs or _vassalite.COMME_LES_AUTRES) == cle
        pieces, dit, icone = devoirs.florins(vassal, niveau, refuse=refuse), f"Devoirs {de(c.nom(vassal))} : {nom.lower()}", _ICONES_DES_NIVEAUX.get(cle, I_VASSAL)
        infobulle = bulle(nom, compte("Par mois", pieces, " florins"), compte("Son humeur serait", humeur), *([ligne("Il refuserait", None, MAUVAIS)] if refuse else []))
        intention = {"type": _gestes.REGLER_UN_VASSAL, "maison": c.maison, "vassal": vassal, "niveau": cle}
        rangees.append(rangee(cle, nom, *([case(icone=I_REFUS)] if refuse else []), signe(humeur, I_OPINION), signe(pieces), choisie=ici, icone=icone, infobulle=infobulle,
                              agir=None if ici else _offert(c, dit, icone, intention, infobulle=infobulle)))
    return section("Ses devoirs", rangees, droite="son humeur · florins", forme=REGLAGE)


def _ses_privileges(c, devoirs, vassal) -> dict:
    """Ce qu'il tient de vous, et ce que vous pouvez lui accorder ; repris, un privilège laisse un souvenir amer."""
    tenus, rangees, amer = devoirs.lien(vassal).privileges, [], c.lecture.regles.souvenirs[_diplomatie.PRIVILEGE_REPRIS]
    for privilege in devoirs.regles.privileges.values():
        tenu, icone, cases, lignes = privilege.id in tenus, _ICONES_DES_PRIVILEGES.get(privilege.id, _SCELLE), [], []
        for part, nom, icone_ in ((privilege.dus, "Ses devoirs", I_FLORINS), (privilege.hommes, "Ses hommes", I_HOMMES)):
            if part != 1:
                texte = f"{dire_signe((part - 1) * _POUR_CENT)} %"
                cases.append(case(texte, MAUVAIS, icone_))
                lignes.append(ligne(nom, texte, MAUVAIS))
        if not privilege.absorbable:
            lignes.append(ligne("Ses terres", "ne se reprennent plus", MAUVAIS))
        points = -privilege.humeur + amer.points if tenu else privilege.humeur
        dit = f"{'Reprendre' if tenu else 'Accorder'} : {privilege.nom.lower()}"
        infobulle = bulle(privilege.nom, *lignes, compte("Son humeur s'il le perd" if tenu else "Son humeur", points), phrase=privilege.dit)
        intention = {"type": _gestes.ACCORDER_UN_PRIVILEGE, "maison": c.maison, "vassal": vassal, "privilege": privilege.id, "accorde": not tenu}
        rangees.append(rangee(f"privilege:{privilege.id}", privilege.nom, *cases, signe(privilege.humeur, I_OPINION), icone=icone, choisie=tenu, infobulle=infobulle,
                              agir=_offert(c, dit, icone, intention, infobulle=infobulle, engage=tenu)))
    return section("Ses privilèges", rangees)


def page_d_un_vassal(c) -> dict:
    """Un vassal vu de son suzerain : ce qu'il pense, où il en est, ce qu'il rend, et ce qu'on règle avec lui."""
    vassal, devoirs = c.sujet, _Devoirs(c)
    if not isinstance(vassal, str) or vassal not in devoirs.vassaux:
        raise PageInconnue(f"vassal inconnu : reçu {vassal!r}")
    humeur, lien, seuils = c.lecture.humeur(vassal), devoirs.lien(vassal), devoirs.regles.seuils
    mesure = rangee("humeur", dire_signe(humeur), case("ce qu'il pense de vous", SOURD), icone=I_OPINION, ton=ton_du_signe(humeur),
                    infobulle=bulle("Son humeur", ligne("Fidèle à partir de", dire_signe(seuils["fidele"]), BON), ligne("Refuse au-dessous de", dire_signe(seuils["refuse"]), MAUVAIS),
                                    ligne("Se révolte à partir de", dire_signe(seuils["revolte"]), MAUVAIS)))
    gestes = []
    if lien.refuse is not None or lien.revolte is not None:
        gestes.append(ceder(c, vassal))
        if lien.revolte is not None:
            gestes.append(geste("Vos armées", "AlertesEtOrdres/camp", libelle="Envoyer une armée", mene=vers(UN_VOLET, VOLET_DES_ARMEES)))
    else:
        gestes.append(_reprendre(c, devoirs, vassal))
    if _monnaie.monnaie_de(c.monde) is not None:
        gestes.append(_cadeau(c, vassal))
    raisons = [rangee(f"raison:{r['regle']}", r["nom"], *([] if r["fin"] is None else [case(f"jusqu'au {dire_date(r['fin'])}", SOURD)]), signe(r["points"]))
               for r in c.lecture.raisons_du_vassal(vassal)]
    return {"titre": c.nom(vassal), "icone": I_VASSAL, "sections": [
        section(None, [mesure], forme=MESURE, gestes=gestes), _ce_qu_il_fait(c, devoirs, vassal), section("Pourquoi", raisons, vide="Rien ne vous lie."),
        _ses_devoirs(c, devoirs, vassal), _ses_privileges(c, devoirs, vassal), _ce_qu_il_rend(c, devoirs, vassal)]}


# --- Ce qu'il faut trancher ----------------------------------------------------------------------------

def revolte_a_trancher(c, vassal) -> dict:
    """Un vassal cherche un autre maître : ce qu'on y perdrait, qui le prendrait, et les deux façons de le garder."""
    devoirs, regles, lecture, nom = _Devoirs(c), _vassalite.charger_regles(), c.lecture, c.nom(vassal)
    lien, coutume = devoirs.lien(vassal), _monnaie.coutume_des_vassaux(c.monde, c.maison).get(vassal, 0.0)
    preneurs = _vassalite.candidats(lecture, vassal)[:_NOMS_AU_PLUS]
    rangees = [rangee("humeur", "Son humeur", signe(lecture.humeur(vassal)), icone=I_OPINION, infobulle=bulle("Son humeur", *_raisons(devoirs, vassal)),
                      mene=page_du_vassal(vassal)),
               rangee("habitants", "Ses habitants", case(nombre(lecture.habitants(vassal))), icone=I_GENS),
               rangee("hommes", "Ses hommes", case(f"vous {nombre(lecture.hommes(c.maison))}", SOURD), case(nombre(_vassalite.ses_hommes(lecture, vassal)), TITRE), icone=I_HOMMES),
               rangee("florins", "Rendait par mois", case(_florins(coutume)), icone=I_FLORINS),
               *(c.pays(f"preneur:{m}", m, case("recevrait son hommage", ATTENTION)) for m in preneurs)]
    cede = ceder(c, vassal)
    return decision(f"revolte:{vassal}:{lien.revolte}", "Un vassal se révolte", f"{sujet(nom)} ne vous obéit plus et cherche un autre maître.",
                    max(0, regles.revolte["jours_avant_l_offre"] - c.depuis(lien.revolte)), rangees, [
                        (cede, [jauge("renom", regles.revolte["renom_pour_l_apaiser"]), case("devoirs ménagés", ATTENTION, I_FLORINS)]),
                        (geste("Vos armées", "AlertesEtOrdres/camp", libelle="Envoyer une armée", mene=vers(UN_VOLET, VOLET_DES_ARMEES)),
                         [case(f"{dire_jours(regles.revolte['jours_pour_le_soumettre'])} devant son siège", NORMAL, "AlertesEtOrdres/siege")])],
                    icone=I_REVOLTE, sinon="Il offrira son hommage à un voisin")


def hommage_a_trancher(c, demande, repondre, jours) -> dict:
    """Un vassal révolté d'un autre pays offre son hommage : ce qu'il apporte, et ce qu'en pensera celui qui le perd."""
    lecture, regles, vassal, nom = c.lecture, _vassalite.charger_regles(), demande.de, c.nom(demande.de)
    ancien = lecture.tete(lecture.par_id[vassal].suzerain)
    coutume = _monnaie.coutume_des_vassaux(c.monde, lecture.par_id[vassal].suzerain).get(vassal, 0.0)
    amer, droit = lecture.regles.souvenirs[_diplomatie.HOMMAGE_DETOURNE], regles.hommage["annees_du_droit"]
    lieux = _vassalite._lieux_de(c.monde, vassal)
    rangees = [rangee("terres", "Ses terres", case(", ".join(c.releve.lieu(cid, rang) for cid, rangs in sorted(lieux.items()) for rang in rangs[:1]), SOURD), icone="Cabinet/terres",
                      mene=vers(UNE_TERRE, next(iter(sorted(lieux)))) if lieux else None),
               rangee("habitants", "Ses habitants", case(nombre(lecture.habitants(vassal))), icone=I_GENS),
               rangee("florins", "Rendrait par mois", case(_florins(coutume), BON), icone=I_FLORINS),
               c.pays("ancien", ancien, case("son suzerain", SOURD), signe(lecture.opinion(ancien, c.maison), I_OPINION),
                      case(nombre(lecture.hommes(ancien)), NORMAL, I_HOMMES), mene=vers(UNE_PAGE, "pays", ancien))]
    recoit = [compte(f"Opinion {de(c.nom(ancien))}", amer.points), ligne("Il réclamera cet hommage", dire_annees(droit), MAUVAIS),
              ligne("Vos autres voisins", "s'en alarment", MAUVAIS)]
    return decision(f"demande:{demande.identifiant}", "Hommage offert", f"{sujet(nom)} s'est révolté contre {le(c.nom(ancien))} et vous offre son hommage.",
                    jours, rangees, [
                        (repondre(c, demande, True, "Recevoir son hommage", I_SUZERAIN, *recoit, engage=True), [signe(amer.points, I_OPINION), signe(coutume, I_FLORINS)]),
                        (repondre(c, demande, False, "Décliner", I_NON), [])], icone=I_SUZERAIN)


PAGES = {VASSAUX: page_des_vassaux, VASSAL: page_d_un_vassal}
