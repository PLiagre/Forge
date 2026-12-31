"""Les montages d'épreuve de la guerre : deux armées face à face, ou un siège dont l'assaut peut se donner.

Le service ne les sert que sous `--epreuve`, à qui mesure, photographie ou veut essayer une bataille sans attendre une
guerre. Rien ne s'y crée ni ne s'y perd : les hommes se lèvent parmi les habitants, leurs vivres sortent du grenier de
leur maison, et la suite se joue le lendemain par les règles du monde. Un montage vérifie tout avant d'écrire.
"""
from dataclasses import replace
import math

from sim import bataille as _bataille, guerre as _guerre, rencontres as _rencontres, siege as _siege
from sim.bataille import ROLES
from sim.convois import _plus_court
from sim.lieux import partager
from sim.raisons import chaine, index_des_maisons, pays_du_registre, tete_du_pays

ASSAILLANT, DEFENSEUR = ROLES
# Un lieu ne donne pas plus que cette part de ses habitants, et l'armée part avec tant de jours de vivres.
_PART_D_UN_LIEU = 0.05
_JOURS_DE_VIVRES = 60


class MontageImpossible(ValueError):
    """Ce montage ne se fait pas dans ce monde ; le texte dit pourquoi. Rien n'a été écrit."""


def _hommes_a_lever(monde, maison, hommes) -> tuple:
    """`(((cell_id, rang, hommes), …), combien)` : tant d'hommes pris aux lieux les plus peuplés de son pays, vassaux
    compris, ou ceux qu'il peut donner s'il n'y suffit pas."""
    pays = pays_du_registre(index_des_maisons(monde), maison)
    lieux = sorted((-lieu.population, cid, lieu.rang) for cid, cellule in monde.cells.items()
                   for lieu in cellule.lieux if lieu.maitre in pays)
    pris, reste, paysans = [], hommes, {}
    for moins_habitants, cid, rang in lieux:
        libres = paysans.setdefault(cid, _guerre._paysans(monde.cells[cid]))
        ici = min(reste, math.floor(-moins_habitants * _PART_D_UN_LIEU), libres)
        if ici > 0:
            pris.append((cid, rang, ici))
            paysans[cid] -= ici
            reste -= ici
    return tuple(sorted(pris)), hommes - reste


def _lever_ou_refuser(monde, maison, hommes) -> tuple:
    if hommes < 1:
        raise MontageImpossible("il faut au moins un homme dans chaque camp")
    lieux, donnes = _hommes_a_lever(monde, maison, hommes)
    if donnes < hommes:
        raise MontageImpossible(f"{maison} ne peut donner que {donnes} hommes sur {hommes}")
    return lieux


def _joueur(monde) -> str:
    if not monde.maison_du_joueur:
        raise MontageImpossible("choisissez d'abord une maison")
    return monde.maison_du_joueur


def _ennemie(monde, joueur, hommes, voulue) -> str:
    """La maison d'en face : celle qu'on demande, sinon la plus proche de la capitale du joueur, hors de son pays, qui
    peut donner ces hommes."""
    par_id = index_des_maisons(monde)
    siens = set(chaine(monde, par_id, joueur))
    if voulue is not None:
        if voulue not in par_id or siens & set(chaine(monde, par_id, voulue)):
            raise MontageImpossible(f"{voulue} n'est pas une maison d'un autre pays")
        return voulue
    vues = set()
    for _cid, maitre in _bourgs_de_proche_en_proche(monde, joueur):
        if maitre in vues or maitre not in par_id or maitre not in monde.greniers:
            continue
        vues.add(maitre)
        if not siens & set(chaine(monde, par_id, maitre)) and _hommes_a_lever(monde, maitre, hommes)[-1] == hommes:
            return maitre
    raise MontageImpossible(f"aucune maison ne peut donner {hommes} hommes")


def _armee_d_en_face(monde, joueur, hommes, voulue) -> tuple:
    """`(maison, lieux)` de l'armée qui vient au-devant du joueur : les hommes de la maison qu'on demande, sinon ceux du
    seigneur le plus proche sous la bannière de la tête de son pays. L'IA ne joue pas tous les seigneurs : l'armée de l'un
    d'eux resterait, la bataille finie, là où on l'a posée."""
    leveur = _ennemie(monde, joueur, hommes, voulue)
    maison = leveur if voulue is not None else tete_du_pays(index_des_maisons(monde), leveur)
    return maison, _lever_ou_refuser(monde, leveur, hommes)


def _bourgs_de_proche_en_proche(monde, joueur) -> list:
    """`(cellule, maître du bourg)`, par les routes de terre depuis la capitale du joueur."""
    km = _plus_court(monde, _capitale(monde, joueur), facteur=_guerre._allure)
    bourgs = ((cid, _guerre._bourg(monde.cells[cid])) for cid in sorted(km, key=lambda cid: (km[cid], cid)))
    return [(cid, bourg.maitre) for cid, bourg in bourgs if bourg is not None and bourg.maitre is not None]


def _capitale(monde, maison) -> int:
    fiche = _guerre._maison(monde, maison)
    if fiche is None or fiche.cell_id not in monde.cells:
        raise MontageImpossible(f"la capitale de {maison} est hors de la carte")
    return fiche.cell_id


def _ouvrir_la_guerre(monde, agresseur, cible):
    """La guerre qui les oppose déjà, sinon une neuve, sans raison du monde."""
    par_id = index_des_maisons(monde)
    if _guerre.en_guerre(monde, agresseur, cible, par_id=par_id):
        return
    numeros = [g.identifiant for g in monde.guerres] + [p["guerre"]["identifiant"] for p in getattr(monde, "paix", ())]
    guerre = _guerre.Guerre(max(numeros, default=-1) + 1, tete_du_pays(par_id, agresseur),
                            tete_du_pays(par_id, cible), monde.ticks_ecoules)
    monde.guerres = [*monde.guerres, guerre]


def _mettre_en_campagne(monde, maison, lieux, cell_id, **champs):
    """Lève ces hommes avec leurs vivres, et les pose au bourg de cette cellule."""
    hommes = sum(n for _cid, _rang, n in lieux)
    vivres = hommes * _guerre.charger_regles().ration_kg_par_homme_par_jour * _JOURS_DE_VIVRES
    armee = _guerre.lever(monde, maison, lieux, vivres)
    armee = replace(armee, cell_id=cell_id, rang=0, **champs)
    _guerre._remplacer(monde, armee)
    return armee


def _cellule(monde, cell_id, defaut) -> int:
    cell_id = defaut if cell_id is None else cell_id
    if cell_id not in monde.cells or _guerre._bourg(monde.cells[cell_id]) is None:
        raise MontageImpossible(f"cellule sans bourg : {cell_id}")
    return cell_id


def monter_une_bataille(monde, hommes, adversaires, role=ASSAILLANT, cell_id=None, ennemie=None) -> dict:
    """Met une armée du joueur et une armée ennemie au même bourg : elles se rencontrent au jour suivant. `role` : celui
    du joueur dans la bataille ; `cell_id` : le bourg, celui de sa capitale par défaut."""
    joueur = _joueur(monde)
    lieu = _cellule(monde, cell_id, _capitale(monde, joueur))
    ennemie, leurs = _armee_d_en_face(monde, joueur, adversaires, ennemie)
    siens = _lever_ou_refuser(monde, joueur, hommes)
    regles = _bataille.charger_regles()
    if (_rencontres.force_d_une_levee(monde, ennemie, adversaires, regles)
            < regles.rencontre["rapport_pour_livrer"] * _rencontres.force_d_une_levee(monde, joueur, hommes, regles)):
        raise MontageImpossible(f"à {adversaires} contre {hommes}, le capitaine ennemi se déroberait : donnez-lui plus d'hommes")
    attaque, defend = (joueur, ennemie) if role == ASSAILLANT else (ennemie, joueur)
    _ouvrir_la_guerre(monde, attaque, defend)
    # Qui vient d'être levé attaque qui l'était déjà.
    aujourd_hui, hier = monde.ticks_ecoules, monde.ticks_ecoules - 1
    armee = _mettre_en_campagne(monde, joueur, siens, lieu, debut=aujourd_hui if attaque == joueur else hier)
    adverse = _mettre_en_campagne(monde, ennemie, leurs, lieu, debut=aujourd_hui if attaque == ennemie else hier)
    return {"cell_id": lieu, "armee": armee.identifiant, "adverse": adverse.identifiant, "ennemie": ennemie}


def _remplir_le_bourg(monde, cell_id, defenseurs) -> tuple:
    """`(habitants à faire venir, ce que chaque autre lieu en donne)` pour que le bourg arme tant de défenseurs."""
    cellule = monde.cells[cell_id]
    bourg = _guerre._bourg(cellule)
    par_habitant = _siege.garnison(monde, cell_id) / bourg.population
    if not par_habitant:
        raise MontageImpossible("ce bourg n'arme personne")
    manque = max(0, math.ceil(defenseurs / par_habitant) - bourg.population)
    autres = [lieu.population for lieu in cellule.lieux if lieu.rang]
    if manque > sum(autres):
        raise MontageImpossible(f"la terre n'a pas les habitants qu'il faut au bourg pour armer {defenseurs} défenseurs")
    return manque, partager(manque, autres) if manque else [0] * len(autres)


def monter_un_siege(monde, assaillants, jours, role=DEFENSEUR, cell_id=None, defenseurs=None, ennemie=None) -> dict:
    """Pose un siège vieux de `jours` jours, avec ce que l'assiégeant y aurait bâti. `role` : celui du joueur. Défenseur,
    il reçoit l'assaut au jour suivant, sur sa capitale par défaut ; assaillant, il assiège la place ennemie la plus
    proche et donne l'assaut quand il veut. `defenseurs` : des gens des hameaux viennent au bourg jusqu'à ce qu'il en arme
    autant."""
    joueur = _joueur(monde)
    if jours < 1:
        raise MontageImpossible("un siège a au moins un jour")
    if role == DEFENSEUR:
        ennemie, hommes = _armee_d_en_face(monde, joueur, assaillants, ennemie)
    else:
        ennemie, hommes = _ennemie(monde, joueur, 1, ennemie), _lever_ou_refuser(monde, joueur, assaillants)
    assiegeant, assiege = (ennemie, joueur) if role == DEFENSEUR else (joueur, ennemie)
    if cell_id is None and role == ASSAILLANT:
        cell_id = next((cid for cid, maitre in _bourgs_de_proche_en_proche(monde, joueur) if maitre == ennemie), None)
    lieu = _cellule(monde, cell_id, _capitale(monde, joueur))
    bourg = _guerre._bourg(monde.cells[lieu])
    if bourg.maitre != assiege:
        raise MontageImpossible(f"le bourg de la cellule {lieu} n'est pas à {assiege}")
    if lieu in monde.sieges:
        raise MontageImpossible("cette place est déjà assiégée")
    viennent, donnent = (0, ()) if defenseurs is None else _remplir_le_bourg(monde, lieu, defenseurs)
    bourg.population += viennent
    for hameau, part in zip((l for l in monde.cells[lieu].lieux if l.rang), donnent):
        hameau.population -= part
    _ouvrir_la_guerre(monde, assiegeant, assiege)
    armee = _mettre_en_campagne(monde, assiegeant, hommes, lieu, debut=monde.ticks_ecoules - jours, siege=lieu)
    monde.sieges[lieu] = _guerre.Siege(lieu, assiegeant, assiege, monde.ticks_ecoules - jours, bourg.population)
    for _jour in range(jours):
        _siege.travailler_devant(monde, lieu)
    if role == DEFENSEUR:
        monde.assauts_ordonnes = [*monde.assauts_ordonnes, armee.identifiant]
    return {"cell_id": lieu, "armee": armee.identifiant, "ennemie": ennemie, "garnison": _siege.garnison(monde, lieu)}
