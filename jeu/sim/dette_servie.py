"""La page des dettes : ce que le pays doit, qui lui prêterait, ses terres en gage, et sa monnaie qu'il peut affaiblir.

Une vue dérivée (`sim/pages.py`) de `sim/dette.py` et de `sim/foncier.py` : le crédit, l'intérêt et chaque refus sont
ceux du dépôt. Rien n'est décidé ici.
"""
import math

import sim.constants as _constantes
from sim import dette as _dette
from sim import foncier as _foncier
from sim import monnaie as _monnaie
from sim.gestes_d_economie import AFFAIBLIR_LA_MONNAIE, EMPRUNTER, REMBOURSER, REPRENDRE_UNE_TERRE, verifier
from sim.guerre import ecrire_nombre
from sim.pages import (ATTENTION, MAUVAIS, MESURE, NORMAL, SOURD, TITRE, UNE_TERRE, bulle, case, compte, dire_date, dire_jours, geste, jauge, ligne,
                       rangee, section, signe, vers)
from sim.negoce_servi import nommer_la_place
from sim.terres_servies import nommer_les_lieux
from sim.tresor_servi import DECIMALES, I_FLORINS

DETTES = "dettes"
I_PRET, I_GAGE, I_REFONTE, I_RENDRE = "Commerce/pret", "Commerce/gage", "Commerce/refonte", "AlertesEtOrdres/coche"
_POUR_CENT = 100
# Les places qu'on lit, la plus riche d'abord, et les sommes que chacune propose : tout ce qu'elle prêterait, puis la moitié.
_BANQUIERS_AU_PLUS = 6
_PARTS_D_UNE_OFFRE = (1, 2)
_CHIFFRES_D_UNE_SOMME = 2
_DIX = 10


def _nombre(valeur) -> str:
    return ecrire_nombre(valeur, 0)


def dire_taux(taux) -> str:
    return f"{ecrire_nombre(taux * _POUR_CENT, 1)} %"


def _somme_ronde(florins) -> int:
    """La somme la plus proche qui se dit en deux chiffres, sans dépasser."""
    pas = _DIX ** max(0, len(str(int(florins))) - _CHIFFRES_D_UNE_SOMME)
    return int(florins) // pas * pas


def _mesure(c, credit) -> dict:
    interets = _dette.interets_du_mois(c.monde, c.maison)
    dit = f"florins dus, {_nombre(interets)} d'intérêt par mois" if credit.du else "florins dus"
    return rangee("du", _nombre(credit.du), case(dit, MAUVAIS if credit.du else SOURD), icone=I_PRET, ton=TITRE,
                  infobulle=bulle("Dettes", ligne("Vous devez", _monnaie.dire_florins(credit.du), TITRE),
                                  ligne("On vous prêterait encore", _monnaie.dire_florins(math.floor(credit.reste))),
                                  ligne("Intérêt d'un prêt, par an", dire_taux(credit.taux)), phrase=credit.refus))


def _prets(c) -> dict:
    rangees, delai = [], _dette.charger_regles()["pret"]["mois_avant_la_banqueroute"]
    for pret in sorted(_dette.prets_de(c.monde, c.maison), key=lambda p: (p.echeance, p.identifiant)):
        intention = {"type": REMBOURSER, "maison": c.maison, "pret": pret.identifiant}
        lignes = [ligne("Emprunté", dire_date(pret.debut)), ligne("À rendre", dire_date(pret.echeance)),
                  ligne("Intérêt, par an", dire_taux(pret.taux)), compte("Par mois", -_dette.interet_du_mois(pret))]
        if pret.retard:
            lignes.append(ligne("Mois impayés", f"{pret.retard} sur {delai} avant la banqueroute", MAUVAIS))
        proche = pret.echeance - c.tick < _constantes.CALENDAR_DAYS_PER_YEAR
        quand = case("intérêts impayés", MAUVAIS) if pret.retard else case(dire_date(pret.echeance), ATTENTION if proche else SOURD)
        lieu = nommer_la_place(c, pret.cell_id)
        rangees.append(rangee(f"pret:{pret.identifiant}", lieu, quand, case(_nombre(pret.principal), TITRE), icone=I_PRET, mene=vers(UNE_TERRE, pret.cell_id),
                              infobulle=bulle(f"Prêt, {lieu}", *lignes),
                              gestes=[geste(f"Dette rendue, {lieu}", I_RENDRE, intention, refus=verifier(c.monde, intention, c.lecture)[0],
                                            infobulle=bulle("Rendre", ligne("Coûte", _monnaie.dire_florins(pret.principal)),
                                                            compte("Épargne, par mois", _dette.interet_du_mois(pret))))]))
    return section("Vos dettes", rangees, droite="à rendre · florins")


def _banquiers(c, credit) -> dict:
    if credit.refus is not None:
        return section("Qui vous prêterait", vide=f"{credit.refus[:1].upper()}{credit.refus[1:]}.")
    rangees, annees = [], _dette.charger_regles()["pret"]["annees"]
    for cid, offerts in _dette.offres(c.monde, c.lecture, c.maison)[:_BANQUIERS_AU_PLUS]:
        lieu, gestes = nommer_la_place(c, cid), []
        en_route = dire_jours(_dette.jours_jusqu_au_siege(c.monde, cid, c.releve.par_id[c.maison]))
        for florins in sorted({_somme_ronde(offerts / part) for part in _PARTS_D_UNE_OFFRE} - {0}):
            intention = {"type": EMPRUNTER, "maison": c.maison, "cell": cid, "florins": florins}
            gestes.append(geste(f"Emprunt, {lieu}", I_PRET, intention, libelle=_nombre(florins), refus=verifier(c.monde, intention, c.lecture)[0],
                                infobulle=bulle("Emprunter", compte("Trésor", florins),
                                                compte("Par mois", -round(florins * credit.taux * _monnaie.part_du_mois())),
                                                ligne("À rendre dans", f"{_nombre(annees)} ans"))))
        rangees.append(rangee(f"banquier:{cid}", lieu, case(en_route, SOURD), icone="Cabinet/coffre", mene=vers(UNE_TERRE, cid), gestes=gestes,
                              infobulle=bulle(f"Banquiers, {lieu}", ligne("Prêtent au plus", _monnaie.dire_florins(offerts)),
                                              ligne("Intérêt, par an", dire_taux(credit.taux)), ligne("Les pièces arrivent en", en_route))))
    return section("Qui vous prêterait", rangees, droite=f"à {dire_taux(credit.taux)} par an", vide="Aucune place ne vous prête aujourd'hui.")


def _gages(c) -> list:
    """Les terres que le pays a engagées et peut reprendre, et celles qu'il tient en gage : deux sections, et chaque rangée porte
    les armes de l'autre."""
    siennes, tenues = [], []
    for gage in sorted(c.monde.foncier.gages, key=lambda g: (g.fin, g.identifiant)):
        if c.maison not in (gage.de, gage.a):
            continue
        sienne, lieux = gage.de == c.maison, nommer_les_lieux(c, gage.cell_id, gage.rangs)
        eux = gage.a if sienne else gage.de
        ecu = c.ecus.get(eux)
        lignes = [ligne("En gage chez" if sienne else "Engagée par", c.nom(eux)), ligne("Prêté dessus", _monnaie.dire_florins(gage.florins)), ligne("Jusqu'au", dire_date(gage.fin))]
        gestes = []
        if sienne:
            intention = {"type": REPRENDRE_UNE_TERRE, "maison": c.maison, "gage": gage.identifiant}
            gestes.append(geste(f"Gage repris, {lieux}", "Cabinet/recevoir", intention, libelle=_nombre(gage.florins),
                                refus=verifier(c.monde, intention, c.lecture)[0], infobulle=bulle("Reprendre la terre", *lignes)))
        (siennes if sienne else tenues).append(rangee(
            f"gage:{gage.identifiant}", lieux, case(dire_date(gage.fin), NORMAL), icone=I_GAGE if ecu is None else None, ecu=ecu,
            mene=vers(UNE_TERRE, gage.cell_id), infobulle=bulle(lieux, *lignes), gestes=gestes))
    return [section(titre, rangees, droite="jusqu'au") for titre, rangees in (("Vos terres en gage", siennes), ("Gages que vous tenez", tenues)) if rangees]


def _monnaie_du_pays(c) -> dict:
    regles = _dette.charger_regles()
    donnees, refondue = regles["monnaie"], c.monde.dettes.affaiblies.get(c.maison)
    gain = _dette.gain_de_l_affaiblissement(c.monde, c.lecture, c.maison, regles)
    intention = {"type": AFFAIBLIR_LA_MONNAIE, "maison": c.maison}
    infobulle = bulle("Affaiblir la monnaie", compte("Trésor", math.floor(gain)), compte("Renom", donnees["renom"]),
                      compte("Concorde par mois", donnees["concorde"], decimales=DECIMALES),
                      ligne("Les marchands s'en méfient", f"{_nombre(donnees['annees'])} ans", MAUVAIS),
                      ligne("Intérêt d'un prêt, par an", f"+{dire_taux(regles['credit']['interet_de_la_monnaie'])}", MAUVAIS))
    refondre = geste("Monnaie affaiblie", I_REFONTE, intention, engage=True, refus=verifier(c.monde, intention, c.lecture)[0], infobulle=infobulle)
    rangees = [rangee("refonte", "L'affaiblir", signe(math.floor(gain), I_FLORINS), icone=I_REFONTE, infobulle=infobulle, gestes=[refondre]),
               rangee("prix_de_la_refonte", "Ce qu'elle vous coûte", jauge("renom", donnees["renom"]),
                      jauge("concorde", donnees["concorde"], DECIMALES), icone="Diplomatie/menace", infobulle=infobulle)]
    if refondue is not None and _dette.monnaie_affaiblie(c.monde, c.maison, regles):
        fin = refondue + donnees["annees"] * _constantes.CALENDAR_DAYS_PER_YEAR // _constantes.TICK_DURATION_DAYS
        rangees.insert(0, rangee("affaiblie", "Votre monnaie est faible", case(f"jusqu'au {dire_date(fin)}", MAUVAIS), icone="Diplomatie/menace"))
    return section("Monnaie", rangees)


def page_des_dettes(c) -> dict:
    entete = {"titre": "Dettes", "icone": I_PRET}
    if None in (_dette.dettes_de(c.monde), _foncier.foncier_de(c.monde), _monnaie.monnaie_de(c.monde)):
        return entete | {"sections": [section(None, vide="Ce monde n'a pas de banquiers.")]}
    credit = c.lecture.credit(c.maison)
    return entete | {"sections": [section(None, [_mesure(c, credit)], forme=MESURE), _prets(c), *_gages(c), _banquiers(c, credit), _monnaie_du_pays(c)]}


PAGES = {DETTES: page_des_dettes}
