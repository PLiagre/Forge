"""La carte du commerce : ce qui passe en un mois sur chaque terre et sur chaque route, tel que `GET /commerce` le sert.

Une vue dérivée du négoce (`sim/negoce.py`) et du marché (`sim/marche.py`) : elle additionne ce que chaque courant a porté à
son dernier passage, et dit où passe sa route. Rien n'est décidé ici, et le moteur n'en lit rien. Les sommes se servent au
florin près, et un prix au dixième.
"""
import math

import sim.constants as _constantes
from sim import marche as _marche
from sim import negoce as _negoce
from sim.projection import projeter_epsg3035

DECIMALES_DU_PRIX = 1


def _point(x, y) -> dict:
    return {"x_m": round(x, _constantes.DECIMALES_POINT_METRES), "y_m": round(y, _constantes.DECIMALES_POINT_METRES)}


def _noeud(regles, places, cell_id) -> dict:
    """Où la route touche une terre : le lieu de la grande place qu'elle porte, sinon son bourg."""
    place, lieux = regles.par_terre.get(cell_id), places[cell_id]
    ici = lieux[place.rang if place is not None and place.rang < len(lieux) else 0]
    return _point(ici.x_m, ici.y_m)


def document_du_commerce(monde, places, date, maison=None) -> dict:
    """`terres` : ce qui traverse chacune, dans l'ordre des `cell_id` ; `foire` : où se tient la sienne, nul sans elle.
    `troncons` : chaque arête empruntée, une fois, les deux sens ensemble, la plus chargée d'abord ; `chez_vous` : l'une au
    moins de ses routes laisse un péage à `maison`. `places` vient de `places_du_monde`."""
    regles, etat = _negoce.charger_regles(), _negoce.negoce_de(monde)
    jour, par_terre, par_arete = _negoce.Jour(monde, regles), {}, {}
    for courant in _negoce.courants_du_monde(monde, regles):
        passage = etat.passages[courant.id]
        for cid in passage.chemin:
            par_terre.setdefault(cid, []).append(passage.florins)
        for de, a, _base, _jours, par_mer in jour.etapes(passage.chemin):
            florins, sien = par_arete.setdefault((min(de, a), max(de, a), par_mer), ([], []))
            florins.append(passage.florins)
            sien.append(maison is not None and maison in passage.pays)
    lignes = {(min(ligne.de, ligne.a), max(ligne.de, ligne.a)): ligne for ligne in regles.lignes_de_mer}
    troncons = []
    for (de, a, par_mer), (florins, sien) in par_arete.items():
        points = [_noeud(regles, places, de), _noeud(regles, places, a)]
        if par_mer:
            ligne = lignes[de, a]
            au_large = [_point(*projeter_epsg3035(latitude, longitude)) for latitude, longitude in ligne.au_large]
            points[1:1] = au_large if ligne.de == de else au_large[::-1]
        troncons.append({"de": de, "a": a, "mer": par_mer, "florins": round(math.fsum(florins)), "routes": len(florins),
                         "chez_vous": any(sien), "points": points})
    prix, foires = _marche.marche_de(monde).prix, set(etat.foires)
    terres = []
    for cid, pays in sorted(jour.tenants.items()):
        peage, passent = _negoce.niveau_du_peage(monde, pays, regles), par_terre.get(cid, ())
        terres.append({"cell_id": cid, "florins": round(math.fsum(passent)), "routes": len(passent),
                       "foire": _noeud(regles, places, cid) if cid in foires else None,
                       "peage": {"nom": peage.nom, "part": peage.part},
                       "prix_du_grain": round(prix[cid], DECIMALES_DU_PRIX) if cid in prix else None})
    return {"tick": monde.ticks_ecoules, "date": date, "maison": maison, "terres": terres,
            "troncons": sorted(troncons, key=lambda t: (-t["florins"], t["de"], t["a"], t["mer"]))}
