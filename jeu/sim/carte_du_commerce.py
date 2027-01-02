"""La carte du commerce : ce qui passe en un mois sur chaque terre et sur chaque route, tel que `GET /commerce` le sert.

Une vue dérivée du négoce (`sim/negoce.py`) et du marché du grain (`sim/marche.py`) : ce que valait ce que chaque province a
échangé avec chaque voisine à leur dernier marché, et par où la route passe. Rien n'est décidé ici, et le moteur n'en lit
rien. Les sommes se servent au florin près, et un prix au dixième.
"""
import math

import sim.constants as _constantes
from sim import marche as _marche
from sim import negoce as _negoce
from sim.projection import projeter_epsg3035
from sim.voies import charger_voies

DECIMALES_DU_PRIX = 1
# Les routes servies, les plus chargées du monde ; celles du pays qui demande s'y ajoutent toutes.
ROUTES_SERVIES = 300


def _point(x, y) -> dict:
    return {"x_m": round(x, _constantes.DECIMALES_POINT_METRES), "y_m": round(y, _constantes.DECIMALES_POINT_METRES)}


def _noeud(regles, places, cell_id) -> dict:
    """Où la route touche une terre : le lieu de la grande place qu'elle porte, sinon son bourg."""
    place, lieux = regles.par_terre.get(cell_id), places[cell_id]
    ici = lieux[place.rang if place is not None and place.rang < len(lieux) else 0]
    return _point(ici.x_m, ici.y_m)


def _en_mer(regles) -> dict:
    """(province, province) → par où passe la nef entre les deux, de la plus petite clé à la plus grande."""
    traces = {(ligne.de, ligne.a): [_point(x, y) for x, y in ligne.points] for ligne in charger_voies().mer}
    for ligne in regles.lignes_de_mer:
        au_large = [_point(*projeter_epsg3035(latitude, longitude)) for latitude, longitude in ligne.au_large]
        traces[min(ligne.de, ligne.a), max(ligne.de, ligne.a)] = au_large if ligne.de < ligne.a else au_large[::-1]
    return traces


def document_du_commerce(monde, places, date, maison=None) -> dict:
    """`terres` : ce que chacune a échangé avec ses voisines, dans l'ordre des `cell_id`, et combien de biens ; `foire` : où se
    tient la sienne, nul sans elle. `troncons` : les routes les plus chargées, les deux sens ensemble, et toutes celles des
    terres de `maison` ; `chez_vous` : l'un au moins de ses bouts est à elle. `places` vient de `places_du_monde`."""
    regles, etat = _negoce.charger_regles(), _negoce.negoce_de(monde)
    jour, passent, biens = _negoce.Jour(monde, regles), _negoce.places_passantes(monde), {}
    routes = []
    for lien in _negoce.liens_du_monde(monde, regles):
        trafic = etat.trafics.get((lien.de, lien.a))
        florins = 0.0 if trafic is None else math.fsum(trafic.florins)
        if florins <= 0:
            continue
        for cid in (lien.de, lien.a):
            biens.setdefault(cid, set()).update(k for k, kilos in trafic.kilos.items() if kilos)
        routes.append((florins, lien, trafic, maison is not None and maison in (jour.tenants[lien.de], jour.tenants[lien.a])))
    routes.sort(key=lambda route: (-route[0], route[1].de, route[1].a))
    traces, troncons = _en_mer(regles), []
    for rang, (florins, lien, trafic, chez_vous) in enumerate(routes):
        if rang >= ROUTES_SERVIES and not chez_vous:
            continue
        points, par_mer = [_noeud(regles, places, lien.de), _noeud(regles, places, lien.a)], not lien.aller.par_terre
        if par_mer:
            points[1:1] = traces[lien.de, lien.a]
        troncons.append({"de": lien.de, "a": lien.a, "mer": par_mer, "florins": round(florins),
                         "routes": sum(1 for kilos in trafic.kilos.values() if kilos), "chez_vous": chez_vous, "points": points})
    prix, foires = _marche.marche_de(monde).prix, set(etat.foires)
    terres = []
    for cid, pays in sorted(jour.tenants.items()):
        peage = _negoce.niveau_du_peage(monde, pays, regles)
        terres.append({"cell_id": cid, "florins": round(passent.get(cid, 0.0)), "routes": len(biens.get(cid, ())),
                       "foire": _noeud(regles, places, cid) if cid in foires else None,
                       "peage": {"nom": peage.nom, "part": peage.part},
                       "prix_du_grain": round(prix[cid], DECIMALES_DU_PRIX) if cid in prix else None})
    return {"tick": monde.ticks_ecoules, "date": date, "maison": maison, "terres": terres, "troncons": troncons}
