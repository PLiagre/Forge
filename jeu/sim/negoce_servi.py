"""La page du commerce : ce que les péages rapportent, les foires, les routes des marchands et le grain au marché.

Une vue dérivée (`sim/pages.py`) du négoce (`sim/negoce.py`) et du marché (`sim/marche.py`). Ce que donnerait un autre
péage ou une foire de plus se calcule au plus une fois par mois et par choix du pays : c'est la part longue de la page, et
ni le moteur ni l'IA ne la lisent. Rien n'est décidé ici.
"""
import math
from typing import NamedTuple

import sim.constants as _constantes
from sim import batiments as _batiments
from sim import marche as _marche
from sim import monnaie as _monnaie
from sim import negoce as _negoce
from sim.gestes_d_economie import FIXER_PEAGE, REGLER_LE_GRAIN, TENIR_UNE_FOIRE, verifier
from sim.guerre import ecrire_nombre
from sim.phrases import de
from sim.pages import (BON, MESURE, SOURD, TITRE, UNE_TERRE, bulle, case, compte, dire_date, dire_jours, geste, jauge, ligne, rangee,
                       section, signe, vers)
from sim.province_servie import ecrire_masse
from sim.tresor_servi import DECIMALES, reglage

COMMERCE = "commerce"
_POUR_CENT = 100
I_BALANCE, I_PEAGE, I_FOIRE, I_GRAIN, I_GENS = "Commerce/balance", "Commerce/peage", "Commerce/foire", "BarreDuPays/grain", "ModesDeCarte/population"
_ICONES_DES_SORTES = {
    "draps": "Matieres/drap", "epices": "Commerce/epices", "laine": "Matieres/laine", "metaux": "Matieres/fer", "sel": "Commerce/sel",
    "cuirs": "Matieres/cuir", "vin": "Commerce/vin", "poisson": "Commerce/poisson", "bois": "Matieres/bois", "betail": "Commerce/betail",
    "fromages": "Commerce/fromage"}
# Les bourgs où une foire se propose, du plus passant au moins peuplé.
_FOIRES_PROPOSEES = 4
# Une route qui a quitté le pays, ou qui y est venue, se lit encore tant de jours.
_JOURS_D_UN_DEPART = 365


class _Previsions(NamedTuple):
    """`niveaux` : péage → `(florins du mois, routes qui passent)` ; `foires` : bourg → ce qu'une foire y donnerait."""

    niveaux: dict
    foires: dict


def _nombre(valeur) -> str:
    return ecrire_nombre(valeur, 0)


def _dire_routes(nombre) -> str:
    return f"{nombre} route{'s' if nombre > 1 else ''}"


def _previsions(c, regles) -> _Previsions:
    """Ce que rapporteraient les autres choix du pays, gardé sur le monde hors de la partie sauvée : la réponse vaut pour le
    mois, tant que nul ne change un péage ni une foire."""
    etat, gardees = c.monde.negoce, vars(c.monde).setdefault("_previsions_du_negoce", {})
    cle = (c.tick // _constantes.FENETRE_FLUX_TICKS, tuple(sorted(etat.peages.items())), tuple(etat.foires))
    if gardees.get(c.maison, (None,))[0] != cle:
        prevision = _negoce.Prevision(c.monde, c.maison, regles, c.lecture)
        passants = {cid for p in etat.passages.values() for cid in p.chemin}
        bourgs = sorted((cid for cid in prevision.places if cid not in etat.foires),
                        key=lambda cid: (cid not in passants, -c.monde.cells[cid].lieux[0].population, cid))
        gardees[c.maison] = cle, _Previsions(prevision.niveaux, {cid: prevision.foire(cid) for cid in bourgs[:_FOIRES_PROPOSEES]})
    return gardees[c.maison][1]


def routes_du_pays(monde, maison) -> list:
    """Les courants qui laissent un péage au pays, le plus payant d'abord : `(courant, passage)`."""
    regles = _negoce.charger_regles()
    siennes = [(courant, monde.negoce.passages[courant.id]) for courant in _negoce.courants_du_monde(monde, regles)
               if maison in monde.negoce.passages[courant.id].pays]
    return sorted(siennes, key=lambda r: (-r[1].peages.get(maison, 0.0), r[0].id))


def routes_deplacees(monde, maison, jours) -> tuple:
    """`(les routes venues au pays, celles qui l'ont quitté)` depuis tant de jours, la plus récente d'abord."""
    venues, parties = [], []
    for courant in _negoce.courants_du_monde(monde, _negoce.charger_regles()):
        passage = monde.negoce.passages[courant.id]
        ici, avant = maison in passage.pays, maison in passage.avant
        if ici != avant and passage.change_le >= 0 and (monde.ticks_ecoules - passage.change_le) * _constantes.TICK_DURATION_DAYS < jours:
            (venues if ici else parties).append((courant, passage))
    return tuple(sorted(routes, key=lambda r: (-r[1].change_le, r[0].id)) for routes in (venues, parties))


def _place(releve, cell_id) -> str:
    """Le nom que les marchands donnent à la place d'une province, sinon celui de son bourg."""
    place = _negoce.charger_regles().par_terre.get(cell_id)
    return releve.lieu(cell_id) if place is None else place.nom


def nommer_la_place(c, cell_id) -> str:
    return _place(c.releve, cell_id)


def dire_le_trajet(releve, courant) -> str:
    return f"{_place(releve, courant.de)} – {_place(releve, courant.a)}"


def nommer_le_courant(releve, courant) -> str:
    """« Draps de Flandre », ou « Vin de Chambéry » pour un bien qu'une province s'est mise à vendre."""
    return f"{courant.nom} {de(_place(releve, courant.de))}" if courant.id.startswith(_batiments.SOURCE) else courant.nom


def _passe_par(c, passage) -> str:
    """Les pays que la route traverse, dans l'ordre ; chacun une fois."""
    return ", ".join(c.nom(pays) for pays in dict.fromkeys(passage.pays) if pays in c.releve.par_id) or "aucun pays"


# --- La page -------------------------------------------------------------------------------

def _mesure(c, routes) -> dict:
    florins = _negoce.recettes_du_mois(c.monde, c.maison)
    portes = math.fsum(passage.florins for _courant, passage in routes)
    return rangee("peages", _nombre(florins), case(f"florins de péage par mois, {_dire_routes(len(routes))}", SOURD), icone=I_BALANCE,
                  ton=TITRE, infobulle=bulle("Commerce", ligne("Péages d'un mois", _nombre(florins), TITRE),
                                             ligne("Routes chez vous", _nombre(len(routes))),
                                             ligne("Marchandises par mois", _monnaie.dire_florins(portes))))


def _peage(c, regles, previsions) -> dict:
    passent = {id_: routes for id_, (_florins, routes) in previsions.niveaux.items()}

    def effets(niveau) -> tuple:
        cases = [jauge("concorde", niveau["concorde"], DECIMALES)] if niveau["concorde"] else []
        lignes = [compte("Concorde par mois", niveau["concorde"], decimales=DECIMALES)] if niveau["concorde"] else []
        return cases, [ligne("Prend au marchand", f"{ecrire_nombre(niveau['part'] * _POUR_CENT, 1)} %"),
                       ligne("Routes chez vous", _nombre(passent[niveau["id"]])), *lignes]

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
    rangees, par_mois = [], regles.foires["par_mois_florins"]
    for cid in _negoce.foires_du_pays(c.lecture, c.maison, regles):
        y_passent = [p for p in c.monde.negoce.passages.values() if cid in p.chemin]
        vendu = math.fsum(p.florins for p in y_passent) * regles.foires["ventes"]
        lignes = (compte("À ses gens, par mois", vendu), compte("Au trésor, par mois", -par_mois), ligne("Routes qui s'y arrêtent", _nombre(len(y_passent))))
        rangees.append(rangee(f"foire:{cid}", nommer_la_place(c, cid), signe(vendu, I_GENS), signe(-par_mois), icone=I_FOIRE,
                              mene=vers(UNE_TERRE, cid), infobulle=bulle(f"Foire, {nommer_la_place(c, cid)}", *lignes),
                              gestes=[_foire(c, cid, False, "Fermer la foire à", "Cabinet/croix", *lignes, engage=True)]))
    prix = _negoce.prix_d_une_foire(c.lecture, c.maison, regles)
    for cid, (peages, au_bourg, gagnees) in previsions.foires.items():
        lignes = (compte("Péages, par mois", peages), compte("À ses gens, par mois", au_bourg), compte("Au trésor, par mois", -par_mois),
                  ligne("Routes gagnées", _nombre(gagnees), BON if gagnees else SOURD), ligne("Coûte", _monnaie.dire_florins(prix)))
        rangees.append(rangee(f"ouvrir:{cid}", nommer_la_place(c, cid), signe(au_bourg, I_GENS), signe(peages - par_mois), icone="Cabinet/bourg", ton=SOURD,
                              mene=vers(UNE_TERRE, cid), infobulle=bulle(f"Une foire, {nommer_la_place(c, cid)}", *lignes),
                              gestes=[_foire(c, cid, True, "Ouvrir une foire à", I_FOIRE, *lignes, libelle=_nombre(prix))]))
    return section("Foires", rangees, droite="florins par mois")


def _entree(c, passage) -> dict | None:
    """Où mène une route : la première terre du pays qu'elle touche."""
    return next((vers(UNE_TERRE, cid) for cid in passage.chemin if c.lecture.tenants.get(cid) == c.maison), None)


def _rangee_d_une_route(c, cle, courant, passage, *cases, ton="normal", lignes=()) -> dict:
    nom = nommer_le_courant(c.releve, courant)
    infobulle = bulle(nom, ligne(dire_le_trajet(c.releve, courant), dire_jours(math.ceil(passage.jours))), *lignes,
                      ligne("Marchandises par mois", _monnaie.dire_florins(passage.florins)), ligne("Traverse", _passe_par(c, passage)))
    return rangee(cle, nom, *cases, icone=_ICONES_DES_SORTES[courant.sorte], infobulle=infobulle, mene=_entree(c, passage), ton=ton)


def _routes(c, routes) -> dict:
    venues = {courant.id for courant, _passage in routes_deplacees(c.monde, c.maison, _JOURS_D_UN_DEPART)[0]}
    rangees = []
    for courant, passage in routes:
        florins, neuve = passage.peages.get(c.maison, 0.0), courant.id in venues
        lignes = [ligne("Vous laisse par mois", _monnaie.dire_florins(florins), TITRE)]
        if neuve:
            lignes.append(ligne("Passe chez vous depuis", dire_date(passage.change_le), BON))
        rangees.append(_rangee_d_une_route(c, f"route:{courant.id}", courant, passage, case(dire_le_trajet(c.releve, courant), SOURD),
                                           case(_nombre(florins), BON if neuve else TITRE), lignes=lignes))
    return section("Les routes chez vous", rangees, droite="péage par mois", vide="Aucun marchand ne traverse vos terres.")


def _routes_parties(c) -> dict:
    rangees = [_rangee_d_une_route(c, f"partie:{courant.id}", courant, passage, case(dire_le_trajet(c.releve, courant), SOURD), ton=SOURD,
                                   lignes=[ligne("Vous évite depuis", dire_date(passage.change_le))])
               for courant, passage in routes_deplacees(c.monde, c.maison, _JOURS_D_UN_DEPART)[1]]
    return section("Celles qui vous évitent", rangees, droite="depuis un an")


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
    regles, routes = _negoce.charger_regles(), routes_du_pays(c.monde, c.maison)
    if _negoce.refus_de_prince(c.lecture, c.maison) is not None:
        return entete | {"sections": [section(None, [_mesure(c, routes)], forme=MESURE), _grain(c)]}
    previsions = _previsions(c, regles)
    return entete | {"sections": [section(None, [_mesure(c, routes)], forme=MESURE), _peage(c, regles, previsions), _foires(c, regles, previsions),
                                  _routes(c, routes), _routes_parties(c), _grain(c)]}


PAGES = {COMMERCE: page_du_commerce}
