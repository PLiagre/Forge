"""La disette, décor des épreuves qui ont besoin d'une faim.

Le monde de 1400 mange à sa faim : sans IA, aucun lieu n'y a faim assez
longtemps pour que la famine se pose dans l'année. Les épreuves qui éprouvent
la faim et ses suites (la pose de la famine au huitième jour, ses événements,
la mortalité, les métiers, la guerre, les champs mobiles de la chronique)
posent donc leur cause, physiquement, dans les cellules qu'elles nomment :

- `poser_la_disette` : au chargement, le bourg de chaque cellule (son lieu de
  rang 0) perd son grenier, la nourriture de son panier est retirée et celle de
  la cellule d'autant ; puis il perd sa récolte ;
- `perdre_la_recolte` : à chaque tick, ou pendant les `jours` premiers jours du
  monde, le bourg (tous les lieux de la cellule avec `champs`) perd sa
  récolte : la production joue et tire son rendement comme ailleurs, puis ce
  qu'elle a versé au panier est retiré, et la récolte du lieu vaut zéro ce tick.

Sans `champs`, les champs de la cellule récoltent : la part de leur maître
remplit son grenier, et ce qu'ils envoient au bourg passe par ses chemins
intérieurs, qui ne suffisent pas toujours à le nourrir.

Rien d'autre ne change : ni la règle de la famine, ni le commerce, ni les
tirages du générateur. Les kilos retirés sont notés dans `KILOS_RETIRES`, au
chargement (`"grenier"`) puis tick après tick (`"recolte"`) ; seule
`poser_la_disette` vide ces listes. Cette aide ne vit que sous `sim/tests/`.
"""
import inspect

import sim.constants as _constantes
import sim.engine as _engine
import sim.world as _monde
from sim.model import ecrire_stock_marchandise, lire_stock_marchandise

# La cellule de la disette : plaine de sept lieux ; son bourg est à `plausible-10391-0`.
CELLULE_DE_LA_DISETTE = 10391

# Les kilos que le décor retire, par cause, dans l'ordre où il les retire.
KILOS_RETIRES = {"grenier": [], "recolte": []}

_NOURRITURE = _constantes.MARCHANDISE_NOURRITURE


def _bourg(cellule):
    assert cellule.lieux, "la cellule de la disette n'a aucun lieu"
    return next(lieu for lieu in cellule.lieux if lieu.rang == 0)


def _retirer_du_lieu(cellule, lieu, kg):
    """Retire `kg` du panier du lieu et de celui de sa cellule, qui porte la somme de ses lieux."""
    for porteur in (lieu, cellule):
        ecrire_stock_marchandise(porteur, _NOURRITURE, lire_stock_marchandise(porteur, _NOURRITURE) - kg)


def _vider_le_grenier(monde, cid):
    cellule = monde.cells[cid]
    bourg = _bourg(cellule)
    kg = lire_stock_marchandise(bourg, _NOURRITURE)
    assert kg > 0, f"le bourg de la disette ({cid}) part sans grenier : le décor ne retire rien"
    _retirer_du_lieu(cellule, bourg, kg)
    KILOS_RETIRES["grenier"].append(kg)


def _charger_avec_la_disette(charger, cellules):
    def charger_avec_la_disette(cls, *args, **kwargs):
        monde = charger.__func__(cls, *args, **kwargs)
        for cid in cellules:
            _vider_le_grenier(monde, cid)
        return monde

    return classmethod(charger_avec_la_disette)


def _sans_la_recolte(produire, cellules, jours, champs):
    """`produire` suivi du retrait de ce qu'il vient de verser aux lieux qui perdent leur récolte.

    Les deux productions du moteur n'ont pas les mêmes paramètres et la saison moyenne les reçoit
    par position : ils se lisent par leur nom dans la signature.
    """
    signature = inspect.signature(produire)

    def produire_sans_la_recolte(*args, **kwargs):
        donnes = signature.bind(*args, **kwargs).arguments
        cell = donnes["cell"]
        if cell.cell_id not in cellules or (jours is not None and donnes["monde"].ticks_ecoules >= jours):
            return produire(*args, **kwargs)
        perdants = list(cell.lieux) if champs else [_bourg(cell)]
        avant = [lire_stock_marchandise(lieu, _NOURRITURE) for lieu in perdants]
        produire(*args, **kwargs)
        recoltes = donnes.get("recoltes")
        for lieu, kg_avant in zip(perdants, avant):
            # Un stock non calculé (-1) devient, à la récolte, la récolte seule.
            kg = lire_stock_marchandise(lieu, _NOURRITURE) - max(0.0, kg_avant)
            _retirer_du_lieu(cell, lieu, kg)
            KILOS_RETIRES["recolte"].append(kg)
            if recoltes is not None and recoltes.get(cell.cell_id):
                recoltes[cell.cell_id][lieu.rang] = 0.0

    return produire_sans_la_recolte


def perdre_la_recolte(monkeypatch, cellules=(CELLULE_DE_LA_DISETTE,), jours=None, champs=False):
    """Pour la durée d'un test (ou d'un `MonkeyPatch.context()`) : la récolte de ces cellules est perdue.

    Le bourg seul la perd, ou tous les lieux avec `champs` ; à chaque tick, ou tant que le monde a
    joué moins de `jours` jours.
    """
    cellules = frozenset(cellules)
    for nom in ("_apply_production", "_apply_production_saison_moyenne"):
        monkeypatch.setattr(_engine, nom, _sans_la_recolte(getattr(_engine, nom), cellules, jours, champs))


def poser_la_disette(monkeypatch, cellules=(CELLULE_DE_LA_DISETTE,), jours=None):
    """Pour la durée d'un test : le bourg de ces cellules part sans grenier et perd sa récolte.

    Le grenier est retiré à tout monde chargé ; `jours` borne la seule perte de la récolte.
    """
    for liste in KILOS_RETIRES.values():
        liste.clear()
    cellules = tuple(cellules)
    monkeypatch.setattr(_monde.World, "charger",
                        _charger_avec_la_disette(_monde.World.__dict__["charger"], cellules))
    perdre_la_recolte(monkeypatch, cellules, jours)
