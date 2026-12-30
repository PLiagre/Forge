"""Des villes et des assauts montés à la main, pour les épreuves de `sim/place.py`, `sim/assaut.py` et `sim/siege.py`.

Une ville sans site se trace d'après sa cellule et ses habitants, comme celles du monde ; Chambéry est la sienne, à
l'étape de murs et de château que le test choisit. Un assaut se monte avec des camps au même mélange d'armes.
"""
import copy
from dataclasses import replace

from sim import bataille as B, champ as C, place as P
from sim.assaut import Moyens
from sim.constants import date_de_tick
from sim.site1400 import site_de

CHAMBERY = 10433
REGLES = B.charger_regles()
CONTEXTE = {"identifiant": 7, "tick": 200, "date": date_de_tick(200), "cell_id": 0, "rang": 0, "guerre": 1}
# La fiche d'une plaine : ce que `sim/champ.py` lit d'une cellule.
PLAINE = {"relief": "plaine", "climat": {"duree_jour_solstice_ete_h": 15.5}, "pluie_mm_par_an": 600, "crue_mm_par_an": 10,
          "part_cultivee": 0.4}
DEHORS, DEDANS = (0.63, 0.25, 0.12), (0.65, 0.35, 0.0)
HOMMES_PAR_ECHELLE, HOMMES_PAR_BELIER = 20, 2000


def ville(cell_id, habitants, muree=True, tours=True, portes_en_plus=()):
    """Une ville tracée. `portes_en_plus` : `((x, y, avec une tour), …)` percées en plus dans son mur."""
    contour, portes = P.tracer_une_ville(cell_id, habitants)
    portes = tuple((x, y, f"Porte {i + 1}", tours) for i, (x, y) in enumerate(portes))
    portes += tuple((x, y, "Poterne", tour) for x, y, tour in portes_en_plus)
    return P.Entree(cell_id, "", False, habitants, muree, contour, True, tours, portes)


def chambery(enceinte=1, forteresse=0):
    """Chambéry à une étape de son enceinte et de son château, 0 quand il ne se ferme pas."""
    document = site_de(CHAMBERY).document
    mur = document["enceintes"][enceinte - 1]
    return P.Entree(CHAMBERY, document["nom"], True, 10925, True, tuple(tuple(p) for p in mur["contour"]), False, True,
                    tuple((p["x"], p["y"], p["nom"], True) for p in mur["portes"]), forteresse)


def _armee(identifiant, hommes, parts, courage=1.0):
    comptes = [int(hommes * part) for part in parts]
    comptes[0] += hommes - sum(comptes)
    return B.ArmeeEngagee(identifiant, dict(zip(B.ARMES, comptes)), courage=courage)


def moyens_d_une_armee(hommes, echelles=True, belier=True, machines=()):
    """Ce qu'une armée de cette taille a bâti quand elle a eu le temps de tout bâtir."""
    return Moyens(hommes // HOMMES_PAR_ECHELLE if echelles else 0, 1 + hommes // HOMMES_PAR_BELIER if belier else 0, machines)


def sur_un_escarpement(entree, rangs):
    """La même place, ces pans-là au-dessus d'un escarpement où nulle échelle ne se dresse."""
    place = copy.copy(P.dresser(entree))
    place.pans = tuple(replace(p, abordable=p.rang not in rangs) for p in place.pans)
    return place


def monter(entree, assaillants, defenseurs, graine=0, moyens=None, degats=(), maisons=(), commandes=("capitaine", "capitaine"),
           suivie=False, regles=REGLES, place=None):
    champ = C.champ_d_une_place(place or P.dresser(entree), PLAINE, 200, regles.assaut["marge_du_champ_m"], degats, maisons, regles.champ)
    camps = (B.Camp("grande-1", B.ROLES[0], 5, (_armee(1, assaillants, DEHORS),), commandes[0],
                    moyens_d_une_armee(assaillants) if moyens is None else moyens),
             B.Camp("grande-2", B.ROLES[1], 5, (_armee(2, defenseurs, DEDANS, 0.8),), commandes[1]))
    return B.preparer({**CONTEXTE, "cell_id": entree.cell_id}, camps, champ, f"assaut:{graine}", regles, suivie)


def cote(entree, assaillants, defenseurs):
    """Le pan devant lequel l'assaillant se range."""
    return P.dresser(entree).pans[monter(entree, assaillants, defenseurs).assaut.cote]


def prises(graines, *montage, **options):
    """Combien de fois l'assaillant prend la ville, sur tant de graines."""
    return sum(B.jouer(monter(*montage, graine=graine, **options)).issue["vainqueur"] == 0 for graine in range(graines))
