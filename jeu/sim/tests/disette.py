"""La disette d'une cellule, décor des épreuves de la famine et de ses événements.

Le monde de 1400 mange à sa faim : sans IA, aucun lieu n'y a faim assez
longtemps pour que la famine se pose dans l'année. Les épreuves qui éprouvent
la réaction à la faim (la pose au huitième jour, l'événement à la borne du
mois, ses choix) posent donc leur cause, physiquement, dans une cellule :

- au chargement, le bourg de la cellule (son lieu de rang 0) perd son grenier :
  la nourriture de son panier est retirée, et celle de la cellule d'autant ;
- à chaque tick, le bourg perd sa récolte : la production joue et tire son
  rendement comme ailleurs, puis ce qu'elle a versé au panier du bourg est
  retiré, et la récolte du bourg vaut zéro ce tick.

Les champs de la cellule récoltent : la part de leur maître remplit son
grenier, et ce qu'ils envoient au bourg passe par ses chemins intérieurs, trop
étroits pour le nourrir.

Rien d'autre ne change : ni la règle de la famine, ni le commerce, ni les
tirages du générateur. Les kilos retirés sont notés dans `KILOS_RETIRES`, au
chargement (`"grenier"`) puis tick après tick (`"recolte"`). Cette aide ne
vit que sous `sim/tests/`.
"""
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
    return next(i for i, lieu in enumerate(cellule.lieux) if lieu.rang == 0)


def _retirer_du_bourg(cellule, kg):
    """Retire `kg` du panier du bourg et de celui de la cellule, qui porte la somme de ses lieux."""
    bourg = cellule.lieux[_bourg(cellule)]
    ecrire_stock_marchandise(bourg, _NOURRITURE, lire_stock_marchandise(bourg, _NOURRITURE) - kg)
    ecrire_stock_marchandise(cellule, _NOURRITURE, lire_stock_marchandise(cellule, _NOURRITURE) - kg)


def _vider_le_grenier(monde):
    cellule = monde.cells[CELLULE_DE_LA_DISETTE]
    kg = lire_stock_marchandise(cellule.lieux[_bourg(cellule)], _NOURRITURE)
    assert kg > 0, "le bourg de la disette part sans grenier : le décor ne retire rien"
    _retirer_du_bourg(cellule, kg)
    KILOS_RETIRES["grenier"].append(kg)


def _charger_avec_la_disette(charger):
    def charger_avec_la_disette(cls, *args, **kwargs):
        monde = charger.__func__(cls, *args, **kwargs)
        _vider_le_grenier(monde)
        return monde

    return classmethod(charger_avec_la_disette)


def _perdre_la_recolte(produire):
    def produire_sans_la_recolte_du_bourg(cell, *args, **kwargs):
        if cell.cell_id != CELLULE_DE_LA_DISETTE:
            return produire(cell, *args, **kwargs)
        rang_zero = _bourg(cell)
        avant = lire_stock_marchandise(cell.lieux[rang_zero], _NOURRITURE)
        produire(cell, *args, **kwargs)
        kg = lire_stock_marchandise(cell.lieux[rang_zero], _NOURRITURE) - avant
        _retirer_du_bourg(cell, kg)
        KILOS_RETIRES["recolte"].append(kg)
        recoltes = kwargs.get("recoltes")
        if recoltes is not None and recoltes.get(cell.cell_id):
            recoltes[cell.cell_id][rang_zero] = 0.0

    return produire_sans_la_recolte_du_bourg


def poser_la_disette(monkeypatch):
    """Pour la durée d'un test (ou d'un `MonkeyPatch.context()`) : le bourg de la disette perd grenier et récolte."""
    for liste in KILOS_RETIRES.values():
        liste.clear()
    monkeypatch.setattr(_monde.World, "charger", _charger_avec_la_disette(_monde.World.__dict__["charger"]))
    monkeypatch.setattr(_engine, "_apply_production", _perdre_la_recolte(_engine._apply_production))
