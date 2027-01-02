"""La page du commerce : ce que les péages rapportent, les foires, ce qui passe les frontières et le grain au marché.

Une vue dérivée (`sim/pages.py`) du négoce (`sim/negoce.py`), des marchandises (`sim/marchandises.py`) et du marché du grain
(`sim/marche.py`). Ce que donnerait un autre péage ou une foire de plus se calcule au plus une fois par mois et par choix du
pays, et ni le moteur ni l'IA ne lisent cette page. Rien n'est décidé ici.
"""
import math
from typing import NamedTuple

import sim.constants as _constantes
from sim import biens as _biens
from sim import marchandises as _marchandises
from sim import marche as _marche
from sim import monnaie as _monnaie
from sim import negoce as _negoce
from sim.gestes_d_economie import FIXER_PEAGE, REGLER_LE_GRAIN, TENIR_UNE_FOIRE, verifier
from sim.guerre import ecrire_nombre
from sim.pages import (BON, MESURE, SOURD, TITRE, UNE_TERRE, bulle, case, compte, geste, jauge, ligne, rangee,
                       section, signe, vers)
from sim.province_servie import ecrire_masse
from sim.tresor_servi import DECIMALES, reglage

COMMERCE = "commerce"
_POUR_CENT = 100
I_BALANCE, I_PEAGE, I_FOIRE, I_GRAIN, I_GENS = "Commerce/balance", "Commerce/peage", "Commerce/foire", "BarreDuPays/grain", "ModesDeCarte/population"
I_ENTRE, I_SORT = "Cabinet/recevoir", "Cabinet/ceder"
ICONES_DES_BIENS = {
    _biens.GRAIN: I_GRAIN, "vin": "Commerce/vin", "viande": "Commerce/betail", "fromages": "Commerce/fromage", "poisson": "Commerce/poisson",
    "huile": "Cabinet/eau", "sel": "Commerce/sel", "bois": "Matieres/bois", "laine": "Matieres/laine", "lin": "Matieres/fagots",
    "peaux": "Matieres/peaux", "fer": "Matieres/fer", "cuivre": "Matieres/fer", "teintures": "Cabinet/tannerie", "draps": "Matieres/drap",
    "toiles": "Cabinet/tissage", "cuirs": "Matieres/cuir", "outils": "Matieres/outils", "soieries": "Matieres/drap", "epices": "Commerce/epices"}
# Les bourgs où une foire se propose, du plus passant au moins peuplé.
_FOIRES_PROPOSEES = 4
# Les marchandises qu'une infobulle nomme dans chaque sens, et les voisins que la page range.
_BIENS_NOMMES, _VOISINS_RANGES = 5, 8


class _Previsions(NamedTuple):
    """`niveaux` : péage → `(florins du mois, valeur de ce qui entre)` ; `foires` : bourg → ce qu'une foire y donnerait."""

    niveaux: dict
    foires: dict


def _nombre(valeur) -> str:
    return ecrire_nombre(valeur, 0)


def _previsions(c, regles) -> _Previsions:
    """Ce que rapporteraient les autres choix du pays, gardé sur le monde hors de la partie sauvée : la réponse vaut pour le
    mois, tant que nul ne change un péage ni une foire."""
    etat, gardees = c.monde.negoce, vars(c.monde).setdefault("_previsions_du_negoce", {})
    cle = (c.tick // _constantes.FENETRE_FLUX_TICKS, tuple(sorted(etat.peages.items())), tuple(etat.foires))
    if gardees.get(c.maison, (None,))[0] != cle:
        prevision = _negoce.Prevision(c.monde, c.maison, regles, c.lecture)
        passants = _negoce.places_passantes(c.monde)
        bourgs = sorted((cid for cid in prevision.places if cid not in etat.foires),
                        key=lambda cid: (-passants.get(cid, 0.0), -c.monde.cells[cid].lieux[0].population, cid))
        gardees[c.maison] = cle, _Previsions(prevision.niveaux, {cid: prevision.foire(cid) for cid in bourgs[:_FOIRES_PROPOSEES]})
    return gardees[c.maison][1]


def _place(releve, cell_id) -> str:
    """Le nom que les marchands donnent à la place d'une province, sinon celui de son bourg."""
    place = _negoce.charger_regles().par_terre.get(cell_id)
    return releve.lieu(cell_id) if place is None else place.nom


def nommer_la_place(c, cell_id) -> str:
    return _place(c.releve, cell_id)


# --- La page -------------------------------------------------------------------------------

def _mesure(c, passes) -> dict:
    florins = _negoce.recettes_du_mois(c.monde, c.maison)
    entrent, sortent = (math.fsum(getattr(e, champ) for voisins in passes.values() for e in voisins.values())
                        for champ in ("florins_entres", "florins_sortis"))
    return rangee("peages", _nombre(florins), case("florins de péages et de droits par mois", SOURD), icone=I_BALANCE, ton=TITRE,
                  infobulle=bulle("Commerce", ligne("Péages et droits d'un mois", _nombre(florins), TITRE),
                                  ligne("Entre au pays, par mois", _monnaie.dire_florins(entrent)),
                                  ligne("En sort, par mois", _monnaie.dire_florins(sortent))))


def _peage(c, regles, previsions) -> dict:
    entrent = {id_: valeur for id_, (_florins, valeur) in previsions.niveaux.items()}

    def effets(niveau) -> tuple:
        cases = [jauge("concorde", niveau["concorde"], DECIMALES)] if niveau["concorde"] else []
        lignes = [compte("Concorde par mois", niveau["concorde"], decimales=DECIMALES)] if niveau["concorde"] else []
        return cases, [ligne("Prend au marchand", f"{ecrire_nombre(niveau['part'] * _POUR_CENT, 1)} %"),
                       ligne("Marchandises qui entrent", _monnaie.dire_florins(entrent[niveau["id"]])), *lignes]

    lu = {"choisi": _negoce.niveau_du_peage(c.monde, c.maison, regles).id,
          "choix": [{"id": n.id, "nom": n.nom, "part": n.part, "concorde": n.concorde, "florins": previsions.niveaux[n.id][0]}
                    for n in regles.niveaux.values()]}
    return reglage(c, "Péage", I_PEAGE, lu, FIXER_PEAGE, "niveau", effets)


def _foire(c, cid, ouvre, dit, icone, *lignes, libelle=None, engage=False) -> dict:
    intention = {"type": TENIR_UNE_FOIRE, "maison": c.maison, "cell": cid, "ouvre": ouvre}
    return geste(f"{dit} {nommer_la_place(c, cid)}", icone, intention, libelle=libelle, engage=engage,
                 refus=verifier(c.monde, intention, c.lecture)[0], infobulle=bulle(dit.removesuffix(" à"), *lignes))


def _foires(c, regles, previsions) -> dict:
    """Les foires qui se tiennent, ce que les marchands y laissent ; puis les bourgs où l'on pourrait en ouvrir une."""
    rangees, par_mois, achete = [], regles.foires["par_mois_florins"], _negoce.ventes_et_achats(c.monde)[-1]
    for cid in _negoce.foires_du_pays(c.lecture, c.maison, regles):
        vendu = achete.get(cid, 0.0) * regles.foires["ventes"]
        lignes = (compte("À ses halles, par mois", vendu), compte("Au trésor, par mois", -par_mois),
                  ligne("Marchandises par mois", _monnaie.dire_florins(achete.get(cid, 0.0))))
        rangees.append(rangee(f"foire:{cid}", nommer_la_place(c, cid), signe(vendu, I_GENS), signe(-par_mois), icone=I_FOIRE,
                              mene=vers(UNE_TERRE, cid), infobulle=bulle(f"Foire, {nommer_la_place(c, cid)}", *lignes),
                              gestes=[_foire(c, cid, False, "Fermer la foire à", "Cabinet/croix", *lignes, engage=True)]))
    prix = _negoce.prix_d_une_foire(c.lecture, c.maison, regles)
    for cid, (peages, au_bourg, gagnees) in previsions.foires.items():
        lignes = (compte("Péages, par mois", peages), compte("À ses halles, par mois", au_bourg), compte("Au trésor, par mois", -par_mois),
                  ligne("Marchandises gagnées", _monnaie.dire_florins(gagnees), BON if gagnees >= 1 else SOURD), ligne("Coûte", _monnaie.dire_florins(prix)))
        rangees.append(rangee(f"ouvrir:{cid}", nommer_la_place(c, cid), signe(au_bourg, I_GENS), signe(peages - par_mois), icone="Cabinet/bourg", ton=SOURD,
                              mene=vers(UNE_TERRE, cid), infobulle=bulle(f"Une foire, {nommer_la_place(c, cid)}", *lignes),
                              gestes=[_foire(c, cid, True, "Ouvrir une foire à", I_FOIRE, *lignes, libelle=_nombre(prix))]))
    return section("Foires", rangees, droite="florins par mois")


def _voisins(c, passes) -> dict:
    """Ce que le pays achète et vend à chaque voisin, le plus gros commerce d'abord ; l'infobulle nomme les marchandises."""
    biens, par_voisin = _biens.charger_regles().biens, {}
    for k, voisins in passes.items():
        for pays, echange in voisins.items():
            par_voisin.setdefault(pays, []).append((biens[k], echange))
    sommes = {pays: tuple(math.fsum(e[rang] for _bien, e in liste) for rang in (1, -1)) for pays, liste in par_voisin.items()}
    rangees = []
    for pays in sorted((p for p in sommes if p in c.releve.par_id), key=lambda p: (-sum(sommes[p]), p))[:_VOISINS_RANGES]:
        entre, sort = sommes[pays]
        lignes = [ligne("Vous achetez, par mois", _monnaie.dire_florins(entre), TITRE), *_les_biens(par_voisin[pays], "florins_entres", "kg_entres"),
                  ligne("Vous vendez, par mois", _monnaie.dire_florins(sort), TITRE), *_les_biens(par_voisin[pays], "florins_sortis", "kg_sortis")]
        rangees.append(c.pays(f"voisin:{pays}", pays, case(_nombre(entre), icone=I_ENTRE), case(_nombre(sort), icone=I_SORT),
                              mene=c.terre(pays), infobulle=bulle(f"Commerce avec {c.nom(pays)}", *lignes)))
    return section("Vos voisins", rangees, droite="florins par mois", vide="Aucune marchandise n'a encore passé vos frontières.")


def _les_biens(echanges, florins, kilos) -> list:
    """Une ligne par marchandise qui passe dans ce sens, la plus riche d'abord."""
    passent = sorted(((getattr(e, florins), bien, getattr(e, kilos)) for bien, e in echanges if getattr(e, florins) >= 1),
                     key=lambda p: (-p[0], p[1].id))
    return [ligne(bien.nom, ecrire_masse(poids)) for _valeur, bien, poids in passent[:_BIENS_NOMMES]]


def _grain(c) -> dict:
    """Ce que le prince fait de son grenier au marché de son siège."""
    fiche, regles = c.releve.par_id[c.maison], _marche.charger_regles()
    refus = _marche.refus_du_marche(c.monde, fiche)
    if refus is not None:
        return section("Grenier au marché", vide=f"{refus[:1].upper()}{refus[1:]}.")
    ventes = {o.id: _marche.vente_du_mois(c.monde, fiche, o, regles) for o in regles.ordres.values()}
    prix = ligne("Prix de la tonne", _monnaie.dire_florins(round(c.monde.marche.prix[fiche.cell_id])))

    def effets(ordre) -> tuple:
        kg, _florins = ventes[ordre["id"]]
        if not kg:
            return [], [prix]
        return [case(f"{'−' if kg > 0 else '+'}{ecrire_masse(abs(kg))}", SOURD, I_GRAIN)], [ligne("Grenier, par mois", f"{'−' if kg > 0 else '+'}{ecrire_masse(abs(kg))}"), prix]

    lu = {"choisi": _marche.ordre_du_grenier(c.monde, c.maison, regles).id,
          "choix": [{"id": o.id, "nom": o.nom, "florins": ventes[o.id][1]} for o in regles.ordres.values()]}
    return reglage(c, "Grenier au marché", I_GRAIN, lu, REGLER_LE_GRAIN, "ordre", effets)


def page_du_commerce(c) -> dict:
    entete = {"titre": "Commerce", "icone": I_BALANCE}
    if _negoce.negoce_de(c.monde) is None or _marche.marche_de(c.monde) is None:
        return entete | {"sections": [section(None, vide="Ce monde n'a pas de marchands.")]}
    regles, passes = _negoce.charger_regles(), _marchandises.Marchandises(c.monde, c.lecture).echanges(c.maison)
    if _negoce.refus_de_prince(c.lecture, c.maison) is not None:
        return entete | {"sections": [section(None, [_mesure(c, passes)], forme=MESURE), _grain(c)]}
    previsions = _previsions(c, regles)
    return entete | {"sections": [section(None, [_mesure(c, passes)], forme=MESURE), _peage(c, regles, previsions), _foires(c, regles, previsions),
                                  _voisins(c, passes), _grain(c)]}


PAGES = {COMMERCE: page_du_commerce}
