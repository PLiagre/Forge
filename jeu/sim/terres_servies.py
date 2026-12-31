"""Le marché des terres à l'écran : ce qu'un pays vendrait, ce qu'il achèterait, et l'offre qui attend une réponse.

Une vue dérivée (`sim/pages.py`) de `sim/foncier.py` : le prix lu ici est celui du dépôt, et ce qui l'empêche aussi. Rien
n'est décidé ici.
"""
import math

from sim import foncier as _foncier
from sim import monnaie as _monnaie
from sim.gestes_d_economie import ACHETER_UNE_TERRE, VENDRE_UNE_TERRE, verifier
from sim.guerre import ecrire_nombre
from sim.intentions import TYPE_REPONDRE_A_UNE_DEMANDE, pieces_libres, verifier_diplomatie
from sim.negoce import charger_regles, rang_de_la_place
from sim.pages import (ATTENTION, BON, MAUVAIS, SOURD, TITRE, UNE_PAGE, UNE_TERRE, bulle, case, compte, decision, dire_signe, geste, ligne,
                       rangee, section, signe, vers)
from sim.phrases import accorde, sujet

I_TERRE, I_ACHETER, I_VENDRE, I_GAGE = "Cabinet/terres", "Cabinet/recevoir", "Cabinet/ceder", "Commerce/gage"
_I_FLORINS, _I_TRESOR, _I_NON, _I_PRET, _I_DISPUTE = ("BarreDuPays/tresor", "Cabinet/coffre", "Cabinet/croix", "Commerce/pret",
                                                      "AlertesEtOrdres/defi")
_POUR_CENT = 100
_LIEUX_NOMMES = 1


def _nombre(valeur) -> str:
    return ecrire_nombre(valeur, 0)


def lieux_du_lot(c, cell_id, rangs) -> list:
    """`(nom, habitants)` des lieux d'un lot : la grande place des marchands, le bourg, puis les autres."""
    lieux, place = c.monde.cells[cell_id].lieux, rang_de_la_place(charger_regles(), cell_id)
    return [(c.releve.lieu(cell_id, rang), lieux[rang].population) for rang in sorted(rangs, key=lambda r: (r != place, r))]


def nommer_les_lieux(c, cell_id, rangs) -> str:
    """« Genève et 2 lieux » : le premier, et combien d'autres."""
    noms = [nom for nom, _habitants in lieux_du_lot(c, cell_id, rangs)]
    if not noms:
        return c.releve.lieu(cell_id)
    autres = len(noms) - _LIEUX_NOMMES
    return next(iter(noms)) + (f" et {autres} lieu{'x' if autres > 1 else ''}" if autres > 0 else "")


def _raisons_du_prix(estimation) -> list:
    """Ce qui écarte le prix de l'ordinaire : ce qui le renchérit est mauvais pour qui achète."""
    return [ligne(nom, f"{dire_signe(part * _POUR_CENT)} %", SOURD) for nom, part in estimation.raisons]


def disputee_avec(c, vendeur, acheteur, cell_id, rangs) -> list:
    """Avec qui le joueur se disputerait la province, ces lieux vendus : la raison de guerre qu'il ouvre, des deux côtés."""
    ouvertes = _foncier.disputes_ouvertes(c.lecture, acheteur, cell_id, rangs)
    autres = ouvertes if c.maison == acheteur else (acheteur,) if vendeur in ouvertes else ()
    return [c.nom(autre) for autre in autres if autre in c.releve.par_id]


def _bulle_du_marche(c, titre, vendeur, acheteur, cell_id, rangs, estimation) -> dict:
    disputee = ", ".join(disputee_avec(c, vendeur, acheteur, cell_id, rangs))
    return bulle(titre, *(ligne(nom, _nombre(habitants)) for nom, habitants in lieux_du_lot(c, cell_id, rangs)),
                 ligne("Rapporte par an", _monnaie.dire_florins(estimation.revenu)), *_raisons_du_prix(estimation),
                 *([ligne("Terre disputée avec", disputee, MAUVAIS)] if disputee else ()),
                 ligne("Prix", _monnaie.dire_florins(estimation.florins), TITRE))


def _terre(c, eux, vendeur, cell_id, rangs, regles) -> dict:
    """Une terre de l'un des deux pays, son prix pour l'autre, et de quoi la vendre, l'acheter ou l'engager."""
    achete, lieux = vendeur == eux, nommer_les_lieux(c, cell_id, rangs)
    sorte, lire = (ACHETER_UNE_TERRE, _foncier.prix_demande) if achete else (VENDRE_UNE_TERRE, _foncier.prix_offert)
    gestes, bulles = [], []
    for rachat, dit, icone, libelle in (
            (False, "Acheter" if achete else "Vendre", I_ACHETER if achete else I_VENDRE, "Acheter" if achete else "Vendre"),
            (True, "Prendre en gage" if achete else "Mettre en gage", I_GAGE, None)):
        estimation = lire(c.lecture, eux, c.maison, cell_id, rachat, regles)
        intention = {"type": sorte, "maison": c.maison, "cible": eux, "cell": cell_id, "rachat": rachat}
        bulles.append((estimation, _bulle_du_marche(c, dit, vendeur, c.maison if achete else eux, cell_id, rangs, estimation)))
        gestes.append(geste(f"{dit} {lieux}", icone, intention, libelle=libelle, engage=True, infobulle=bulles[-1][1],
                            refus=verifier(c.monde, intention, c.lecture)[0]))
    prix, infobulle = bulles[0]
    return rangee(f"terre:{cell_id}:{vendeur}", lieux, case(_nombre(prix.florins), SOURD if prix.refus else TITRE), icone=I_TERRE, gestes=gestes,
                  mene=vers(UNE_TERRE, cell_id), infobulle=infobulle | {"titre": lieux})


def sections_des_terres(c, eux) -> list:
    """Sur la fiche d'un pays : celles de ses terres qui touchent les vôtres, et celles des vôtres qui touchent les siennes."""
    from sim.negoce import refus_de_prince
    if _foncier.foncier_de(c.monde) is None or _monnaie.monnaie_de(c.monde) is None or refus_de_prince(c.lecture, c.maison) is not None:
        return []
    regles, sections = _foncier.charger_regles(), []
    for titre, vendeur, acheteur in (("Terres à acheter", eux, c.maison), ("Terres à lui vendre", c.maison, eux)):
        fiche = c.releve.par_id[vendeur]
        lots = {cid: _foncier.lot_a_vendre(c.monde, fiche, cid, regles) for cid in sorted(c.lecture.cellules(vendeur))
                if acheteur in c.lecture.voisins(cid)}
        sections.append(section(titre, [_terre(c, eux, vendeur, cid, rangs, regles) for cid, rangs in lots.items() if rangs], droite="florins"))
    return sections


# --- L'offre qui attend ------------------------------------------------------------------------

def titre_du_marche(demande, envoyee=False) -> tuple:
    """`(titre, icône)` d'une demande de marché, reçue ou envoyée."""
    achat = demande.sorte == _foncier.ACHAT
    if demande.terre["rachat"]:
        return ("Gage demandé" if achat else "Gage offert"), I_GAGE
    if achat:
        return ("Achat d'une terre" if envoyee else "Offre d'achat"), I_ACHETER if envoyee else I_VENDRE
    return ("Vente d'une terre" if envoyee else "Terre à vendre"), I_VENDRE if envoyee else I_ACHETER


def lieux_du_marche(c, demande) -> str:
    """Les lieux dont parle une demande, tels qu'ils se vendraient aujourd'hui."""
    vendeur, _acheteur = _foncier.cotes(demande)
    cid, fiche = demande.terre["cell_id"], c.releve.par_id.get(vendeur)
    rangs = () if fiche is None else _foncier.lot_a_vendre(c.monde, fiche, cid, _foncier.charger_regles())
    return nommer_les_lieux(c, cid, rangs)


def _reponse(c, demande, accepte, dit, icone, *lignes, engage=False) -> dict:
    intention = {"type": TYPE_REPONDRE_A_UNE_DEMANDE, "maison": c.maison, "demande": demande.identifiant, "accepte": accepte}
    return geste(dit, icone, intention, libelle=dit, refus=verifier_diplomatie(c.monde, intention, c.lecture)[0], engage=engage,
                 infobulle=bulle(dit, *lignes))


def _dire_l_offre(c, demande, lieux, regles) -> str:
    nom, terre = c.nom(demande.de), demande.terre
    prix, annees = _monnaie.dire_florins(terre["florins"]), _nombre(regles.gage["annees"])
    if demande.sorte == _foncier.ACHAT:
        fait = accorde(nom, "veut", "veulent")
        return (f"{sujet(nom)} {fait} tenir en gage {lieux} contre {prix} : vous le reprenez au même prix, pendant {annees} ans." if terre["rachat"]
                else f"{sujet(nom)} {fait} vous acheter {lieux} pour {prix}.")
    if terre["rachat"]:
        return f"{sujet(nom)} vous {accorde(nom, 'engage', 'engagent')} {lieux} contre {prix}, et peut le reprendre au même prix pendant {annees} ans."
    fait = _foncier.sans_heritier(c.monde, demande.de, regles)
    return f"{sujet(nom)} vous {accorde(nom, 'propose', 'proposent')} {lieux} pour {prix}." if fait is None else f"{fait.motif} : {prix}."


def decision_du_marche(c, demande, jours) -> dict:
    """La terre, ce qu'elle rapporte et son prix ; le trésor à côté, et les banquiers quand il n'y suffit pas."""
    regles, terre, (vendeur, acheteur) = _foncier.charger_regles(), demande.terre, _foncier.cotes(demande)
    cid, prix, titre = terre["cell_id"], terre["florins"], titre_du_marche(demande)
    rangs = _foncier.lot_a_vendre(c.monde, c.releve.par_id[vendeur], cid, regles)
    lieux, revenu = nommer_les_lieux(c, cid, rangs), _foncier.revenu_annuel(c.monde, cid, rangs) if rangs else 0.0
    habitants = _foncier.habitants_du_lot(c.monde, cid, rangs)
    libres, j_achete = pieces_libres(c.monde, c.maison), acheteur == c.maison
    rangees = [
        rangee("terre", lieux, case(f"{_nombre(habitants)} habitants", SOURD), icone=I_TERRE, mene=vers(UNE_TERRE, cid),
               infobulle=bulle(lieux, *(ligne(nom, _nombre(gens)) for nom, gens in lieux_du_lot(c, cid, rangs)))),
        rangee("revenu", "Rapporte par an", case(_nombre(revenu)), icone=_I_FLORINS),
        rangee("prix", "Prix", case(f"{_nombre(prix / revenu)} ans de revenu" if revenu else None, SOURD), case(_nombre(prix), TITRE), icone=_I_FLORINS),
        rangee("tresor", "Votre trésor", case(_nombre(libres), MAUVAIS if j_achete and libres < prix else BON), icone=_I_TRESOR)]
    rangees += [rangee(f"disputee:{rang}", "Terre disputée avec", case(autre, MAUVAIS), icone=_I_DISPUTE)
                for rang, autre in enumerate(disputee_avec(c, vendeur, acheteur, cid, rangs))]
    choix = [(_reponse(c, demande, True, *(("Acheter", I_ACHETER) if j_achete else ("Vendre", I_VENDRE)),
                       compte("Trésor", -prix if j_achete else prix), compte("Impôt par an", revenu if j_achete else -revenu), engage=True),
              [signe(-prix if j_achete else prix, _I_FLORINS)])]
    if j_achete and libres < prix:
        reste = math.floor(c.lecture.credit(c.maison).reste)
        rangees.append(rangee("credit", "On vous prêterait", case(_nombre(reste), ATTENTION if reste else MAUVAIS), icone=_I_PRET,
                              mene=vers(UNE_PAGE, "dettes")))
        choix.append((geste("Trouver des pièces", _I_PRET, libelle="Emprunter", mene=vers(UNE_PAGE, "dettes"),
                            infobulle=bulle("Emprunter", ligne("Il vous manque", _monnaie.dire_florins(prix - math.floor(libres)), MAUVAIS))), []))
    choix.append((_reponse(c, demande, False, "Décliner", _I_NON), []))
    return decision(f"demande:{demande.identifiant}", next(iter(titre)), _dire_l_offre(c, demande, lieux, regles), jours, rangees, choix,
                    ecu=c.ecus.get(demande.de), icone=titre[1])

