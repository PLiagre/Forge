"""Des plans et des ciels d'épreuve pour Chambéry : ce que le plan seul fait à la ville, et les jours où elle est frappée.

`deux_plans` : deux villes aux mêmes maisons que 1400. Chaque maison garde son usage et son niveau : autant de forges,
autant d'étables, autant de toits de chaume. Seules leurs places s'échangent, entre les lots bâtis en 1400.

- `bon` : les tanneries à la rivière et loin des puits, les forges et les fours à l'écart, les étables hors de portée de
  l'eau, le chaume coupé d'ardoise.
- `mauvais` : les tanneries et les étables contre les puits, les forges, les fours et le chaume serrés au cœur de la ville.

`ciel` : une graine qui frappe la ville un jour donné. Le monde tire son ciel de sa graine ; une épreuve choisit le sien.

Cette aide ne vit que sous `sim/tests/`.
"""
import collections
import functools
import itertools
import math
import random

import sim.constants as c
from sim import cite, metiers, quartiers
from sim.model import ecrire_habitants_par_metier
from sim.site1400 import site_de

CHAMBERY = 10433
AU_FEU = ("forge", "four")


def _poser(maisons, ordre):
    """lot → (usage, niveau). `ordre` : (lesquelles, la place qu'elles préfèrent) ; chacune prend la meilleure encore libre."""
    reste, libres, plan = collections.Counter(maisons.values()), set(maisons), {}
    for lesquelles, place in ordre:
        for quoi in sorted(q for q in reste if lesquelles(*q)):
            for _ in range(reste.pop(quoi)):
                lot = min(libres, key=lambda lot: (place(lot, plan), lot))
                plan[lot] = quoi
                libres.discard(lot)
    assert not reste
    return plan


@functools.lru_cache(maxsize=None)
def deux_plans(foyers):
    """`{"bon": …, "mauvais": …}` : les maisons que chaque plan change à la ville de 1400, telles que `sim.cite` les garde."""
    premieres, terrain = cite.ville_de_1400(CHAMBERY, foyers).maisons, quartiers._terrain(CHAMBERY)
    portee, halle = quartiers.charger_regles().eau["portee_m"], metiers.commun(site_de(CHAMBERY), "halle")
    voisins = {lot: [(b, pres) for b, pres in terrain.voisins[lot].items() if b in premieres] for lot in premieres}
    a_la_halle = {lot: round(math.dist(terrain.facades[lot], (halle["x"], halle["y"])), 6) for lot in premieres}
    au_puits = {lot: min(terrain.metres[lot]) for lot in premieres}

    def autour(lot, plan, compte=lambda usage, niveau: 1):
        """Ce que pèsent ses voisins déjà posés, d'autant plus qu'ils sont proches."""
        return round(math.fsum(pres * compte(*plan[b]) for b, pres in voisins[lot] if b in plan), 6)

    serre = {lot: round(math.fsum(pres for _b, pres in voisins[lot]), 6) for lot in premieres}
    menace = lambda usage, niveau: (niveau == 1) + 3 * (usage in AU_FEU)
    pres_d_un_puits = lambda lot: au_puits[lot] < portee
    bon = [
        (lambda usage, niveau: usage == "tannerie", lambda lot, plan: (pres_d_un_puits(lot), terrain.riviere[lot][0])),
        (lambda usage, niveau: usage in AU_FEU, lambda lot, plan: (autour(lot, plan), serre[lot], a_la_halle[lot])),
        (lambda usage, niveau: usage in ("etable", "tissage"), lambda lot, plan: (pres_d_un_puits(lot), autour(lot, plan, menace), serre[lot])),
        (lambda usage, niveau: niveau == 1, lambda lot, plan: (autour(lot, plan, menace), a_la_halle[lot])),
        (lambda usage, niveau: niveau == 3, lambda lot, plan: (-autour(lot, plan), a_la_halle[lot])),
        (lambda usage, niveau: True, lambda lot, plan: a_la_halle[lot])]
    mauvais = [
        (lambda usage, niveau: usage == "tannerie", lambda lot, plan: au_puits[lot]),
        (lambda usage, niveau: usage == "etable", lambda lot, plan: au_puits[lot]),
        (lambda usage, niveau: usage in AU_FEU, lambda lot, plan: -serre[lot]),
        (lambda usage, niveau: niveau == 1, lambda lot, plan: (-autour(lot, plan), a_la_halle[lot])),
        (lambda usage, niveau: True, lambda lot, plan: a_la_halle[lot])]
    de_1400 = {lot: (m.usage, m.niveau) for lot, m in premieres.items()}
    return {nom: tuple(cite.MaisonDeLot(lot, *quoi) for lot, quoi in sorted(_poser(de_1400, ordre).items()) if quoi != de_1400[lot])
            for nom, ordre in (("bon", bon), ("mauvais", mauvais))}


def dresser(monde, maisons):
    """La ville d'un monde qu'on vient de charger, telle que ce plan l'aurait bâtie : les mêmes gens, les mêmes métiers, d'autres places."""
    cellule = monde.cells[CHAMBERY]
    monde.cites = {CHAMBERY: cite.Cite(maisons=maisons)}
    monde.metiers, monde.modificateurs = {}, [p for p in monde.modificateurs if not p.source.startswith(f"{metiers.SOURCE}:")]
    ecrire_habitants_par_metier(cellule, {c.METIER_PAYSANS: cellule.population})
    metiers.installer(monde)
    cite.poser_les_effets(monde, CHAMBERY)
    return monde


def _tirer(graine, jour):
    """Ce que cette graine donne ce jour-là à Chambéry : son nom, puis le feu, la fièvre et le vent."""
    du_jour = f"{graine}:{CHAMBERY}:{jour}"
    hasard = random.Random(du_jour)
    return du_jour, *(hasard.random() for _ in range(3))


def maisons_brulees(releve, graine, jour):
    """Les maisons que le feu de ce jour prendrait à cette ville, s'il s'y déclare ; `releve` est la ville telle que `sim.quartiers.relever` la lit."""
    du_jour, au_feu, _fievre, vent = _tirer(graine, jour)
    if au_feu * c.CALENDAR_DAYS_PER_YEAR >= releve.feux_par_an:
        return ()
    return quartiers._courir(releve, quartiers._designer(releve.departs, du_jour), vent)


def ciel(releve, jour, feu=False, fievre=False, maisons=1, apres=None):
    """La première graine, passé `apres`, qui donne ce jour-là à cette ville un feu d'au moins tant de maisons, ou une fièvre, et rien d'autre."""
    an, malades = c.CALENDAR_DAYS_PER_YEAR, math.fsum(releve.fievres)
    for graine in itertools.count(0 if apres is None else apres + 1):
        _nom, au_feu, a_la_fievre, _vent = _tirer(graine, jour)
        if (au_feu * an < releve.feux_par_an, a_la_fievre * an < malades) == (feu, fievre) and (not feu or len(maisons_brulees(releve, graine, jour)) >= maisons):
            return graine
