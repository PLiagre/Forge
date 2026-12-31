"""Qui tient quoi : le registre des maisons et les maîtres des lieux, lus une fois pour toutes les questions d'un jour.

La diplomatie, les ordres et les modificateurs demandent cent fois par jour quelles terres tient un pays, et il n'en change
que rarement. Le monde garde ces lectures, hors sauvegarde, avec ce dont elles sortent ; elles se refont quand cela change.
La liste des maisons se remplace, elle ne se retouche jamais : son identité suffit. Les maîtres s'écrivent lieu par lieu :
ils se comparent à chaque demande.

Ce que rend ce module est partagé par tous ceux qui le demandent : cela se lit et ne s'écrit jamais.
"""
from types import SimpleNamespace

from sim.raisons import index_des_maisons, lignee_du_registre, tete_du_pays
from sim.vassalite import est_vassal

PLAUSIBLE = "plausible"


def registre(monde) -> SimpleNamespace:
    """`par_id` : maison → sa fiche ; `tetes` : maison → la tête de son pays ; `lignees` : maison → elle, puis ses suzerains."""
    lu = vars(monde).get("_registre_lu")
    if lu is None or lu.maisons is not monde.maisons:
        par_id = index_des_maisons(monde)
        lu = vars(monde)["_registre_lu"] = SimpleNamespace(
            maisons=monde.maisons, par_id=par_id, tetes={maison: tete_du_pays(par_id, maison) for maison in par_id},
            lignees={maison: tuple(lignee_du_registre(par_id, maison)) for maison in par_id})
    return lu


def traite(lu, maison) -> bool:
    """Vrai pour la tête d'un pays que ce registre nomme."""
    fiche = lu.par_id.get(maison)
    return fiche is not None and fiche.sorte != PLAUSIBLE and lu.tetes[maison] == maison


def lieux_tenus(monde) -> dict:
    """maître → ses lieux, `(cell_id, rang)` ; le même objet tant que nul lieu ne change de main. Ne lit pas le registre."""
    maitres = [lieu.maitre for cellule in monde.cells.values() for lieu in cellule.lieux]
    vus, tenus = vars(monde).get("_maitres_lus") or (None, None)
    if vus != maitres:
        tenus = {}
        for cid, cellule in monde.cells.items():
            for lieu in cellule.lieux:
                if lieu.maitre is not None:
                    tenus.setdefault(lieu.maitre, []).append((cid, lieu.rang))
        vars(monde)["_maitres_lus"] = (maitres, tenus)
    return tenus


def terres(monde) -> SimpleNamespace:
    """`cellules` et `bourgs` : pays → les cellules où il tient un lieu, puis un bourg ; `presents` : cellule → les pays qui y
    tiennent un lieu ; `maitres` : cellule → le pays qui en tient le bourg ; `fiefs` : pays → les bourgs, puis les autres lieux,
    que tiennent ses vassaux. Cellules et pays s'y rangent dans l'ordre de la carte. Dans l'ordre du registre, `pays` : ceux
    qui traitent et tiennent encore un lieu ; `vassaux` : suzerain → ses vassaux directs qui en tiennent un. Et ce dont tout
    sort, `tenus` et `registre`."""
    tenus, lu, lues = lieux_tenus(monde), registre(monde), vars(monde).get("_terres_lues")
    if lues is None or lues.tenus is not tenus or lues.registre is not lu:
        tetes, cellules, bourgs, presents, maitres, vassaux, fiefs = lu.tetes, {}, {}, {}, {}, {}, {}
        for cid, cellule in monde.cells.items():
            ici = {}
            for lieu in cellule.lieux:
                if lieu.maitre is None:
                    continue
                tete = tetes.get(lieu.maitre, lieu.maitre)
                ici[tete] = None
                cellules.setdefault(tete, {})[cid] = None
                if lieu.rang == 0:
                    maitres[cid] = tete
                    bourgs.setdefault(tete, {})[cid] = None
            presents[cid] = tuple(ici)
        for maitre, lieux in tenus.items():
            tete = tetes.get(maitre, maitre)
            if tete != maitre:
                des_bourgs, des_autres = fiefs.setdefault(tete, ([], []))
                for cid, rang in lieux:
                    (des_autres if rang else des_bourgs).append((cid, rang))
        for fiche in monde.maisons:
            if est_vassal(fiche) and fiche.id in tenus:
                vassaux.setdefault(fiche.suzerain, []).append(fiche.id)
        lues = vars(monde)["_terres_lues"] = SimpleNamespace(
            tenus=tenus, registre=lu, cellules=cellules, bourgs=bourgs, presents=presents, maitres=maitres, fiefs=fiefs,
            pays=tuple(m.id for m in monde.maisons if m.id in cellules and traite(lu, m.id)),
            vassaux={suzerain: tuple(siens) for suzerain, siens in sorted(vassaux.items())})
    return lues
