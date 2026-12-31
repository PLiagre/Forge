"""Le registre d'un pays : ses terres, ses vassaux et ses chantiers, une ligne chacun.

Une vue dérivée, lue sur l'état du monde au tick courant : rien ne se stocke. `Releve` est la lecture que les alertes
(`sim/alertes.py`) partagent avec lui : les lieux d'une maison et de ses vassaux, et comment chacun s'appelle. Un
chantier et ce qui l'arrête se lisent ici pour les deux, afin qu'une liste et une alerte ne se contredisent jamais.
"""
import math
from typing import NamedTuple

import sim.constants as _constantes
from sim import batiments as _batiments, cite as _cite, guerre as _guerre, quartiers as _quartiers, siege as _siege
from sim.chantiers import salaire_journee_kg
from sim.departs import ration_journaliere, reserve_en_jours
from sim.model import lire_stock_marchandise
from sim.noms import nom_de_seigneur
from sim.pays import _recoltes_30j
from sim.pays_servis import noms_des_pays_tenus
from sim.phrases import enumerer
from sim.province_servie import A_UN_VASSAL, A_VOUS, tenue_du_bourg
from sim.raisons import chaine, index_des_maisons, lignee_du_registre

# Pourquoi personne n'a travaillé à un chantier, dans les mots du joueur.
ARRETS = {"sans_grain": "sans grain", "sans_bras": "sans bras", "reserve": "grain gardé en réserve",
          "place_assiegee": "place assiégée", "payeur_absent": "sans grenier", "metiers_non_calcules": "en attente"}


def nom_ecrit(par_id, noms, pays, maison) -> str:
    """Le nom que la carte écrit pour une maison : celui de son pays si elle en tient un, celui de son siège si elle
    est plausible. Les noms servis oublient un seigneur qui n'y tient plus rien : son siège le nomme encore."""
    fiche = par_id.get(maison)
    if maison in pays or fiche is None:
        return pays.get(maison, maison)
    if fiche.sorte != "plausible":
        return fiche.nom
    servie = noms[fiche.cell_id]["maisons"].get(maison)
    if servie is not None:
        return servie["nom"]
    return nom_de_seigneur(next(l["nom"] for l in noms[fiche.cell_id]["lieux"] if l["rang"] == fiche.rang))


class Releve:
    """Une lecture du monde pour une maison : ses lieux et ceux de ses vassaux, et comment chacun s'appelle."""

    def __init__(self, monde, maison, noms, pays):
        self.monde, self.maison, self.noms, self.pays = monde, maison, noms, pays
        self.tick, self.par_id = monde.ticks_ecoules, index_des_maisons(monde)
        self._des_miens = {}
        self.chaine = set(chaine(monde, self.par_id, maison))
        self.lieux = {(cid, lieu.rang): lieu for cid, cellule in monde.cells.items() for lieu in cellule.lieux
                      if lieu.maitre is not None and self.est_des_miens(lieu.maitre)}

    def est_des_miens(self, maison) -> bool:
        """La maison elle-même, ou un de ses vassaux à n'importe quel degré."""
        if maison not in self._des_miens:
            self._des_miens[maison] = self.maison in lignee_du_registre(self.par_id, maison)
        return self._des_miens[maison]

    def tenue(self, lieu) -> str:
        return A_VOUS if lieu.maitre == self.maison else A_UN_VASSAL

    def a_moi(self) -> list:
        return [(cle, lieu) for cle, lieu in sorted(self.lieux.items()) if lieu.maitre == self.maison]

    def lieu(self, cell_id, rang=0) -> str:
        return next(l["nom"] for l in self.noms[cell_id]["lieux"] if l["rang"] == rang)

    def terres(self, cell_id, rangs) -> str:
        """Les noms de ces lieux d'une cellule : « Aix, Ruffieux et Albens »."""
        return enumerer([self.lieu(cell_id, rang) for rang in rangs])

    def nom(self, maison) -> str:
        """`nom_ecrit`, avec les lectures du relevé."""
        return nom_ecrit(self.par_id, self.noms, self.pays, maison)

    def il_y_a(self, tick) -> int:
        return (self.tick - tick) * _constantes.TICK_DURATION_DAYS


# ---------- Les chantiers ----------

class ChantierOuvert(NamedTuple):
    """Un chantier de la maison : ce qui s'y bâtit et où, la part faite, les jours qui restent avec tous ses bras, et ce
    qui l'a arrêté au dernier jour (`None` : on y travaille). `ouvrage` : l'usage d'une maison, le château ou les murs
    d'une ville dessinée ou leur réparation, la nature d'un bâtiment de province. `lot` : la parcelle d'une ville dessinée."""

    cle: str
    identifiant: int
    ouvrage: str
    nom: str
    cell_id: int
    lieu: str
    lot: int | None
    part: float
    jours: int
    arret: str | None

    def en_document(self) -> dict:
        return {cle: valeur for cle, valeur in self._asdict().items() if cle != "identifiant"}


def _ce_qui_se_batit(site, chantier) -> str:
    """Une maison par son usage, des murs par leur nom, un château par le sien et celui de l'étape qui monte ; des murs qu'on répare, par ce mot."""
    if chantier.ouvrage == _cite.MAISON:
        return _cite.usages()[chantier.usage]["nom"]
    if chantier.ouvrage == _cite.REPARATION:
        return _siege.charger_regles().reparation["nom"]
    etape = _cite._nom_de_l_etape(site, chantier.ouvrage, chantier.vers)
    if chantier.ouvrage != _cite.FORTERESSE:
        return etape
    return f"{site.document['forteresse']['nom']} : {etape[0].lower()}{etape[1:]}"


def chantiers(releve):
    """Les chantiers ouverts de la maison : ceux de ses villes dessinées, puis ceux de ses provinces."""
    monde, maison = releve.monde, releve.maison
    for cid, cite in sorted(getattr(monde, "cites", {}).items()):
        siens = [c for c in cite.chantiers if c.maison == maison]
        site = _quartiers.site_de(cid) if siens else None
        for c in siens:
            yield ChantierOuvert(f"{cid}:{c.identifiant}", c.identifiant, c.usage if c.ouvrage == _cite.MAISON else c.ouvrage, _ce_qui_se_batit(site, c),
                                 cid, releve.lieu(cid), c.lot, c.fourni / c.journees,
                                 math.ceil((c.journees - c.fourni) / _cite._bras_de(c.ouvrage)), ARRETS[c.arret] if c.arret else None)
    ouverts = [b for b in getattr(monde, "batiments_de_province", ()) if b.en_chantier and b.maison == maison]
    if not ouverts:
        return
    assiegees, types = _guerre.places_assiegees(monde), _batiments.charger_types()
    kg = _batiments.grain_du_grenier_kg(monde, maison) or 0
    for b in sorted(ouverts, key=lambda b: b.identifiant):
        arret = "place_assiegee" if b.cell_id in assiegees else "sans_grain" if kg < salaire_journee_kg(monde, b.cell_id) else None
        yield ChantierOuvert(f"{b.cell_id}:p{b.identifiant}", b.identifiant, b.nature, types[b.nature].nom, b.cell_id, releve.lieu(b.cell_id), None,
                             b.travail_fourni / b.travail_requis, math.ceil((b.travail_requis - b.travail_fourni) / types[b.nature].bras_par_jour),
                             ARRETS[arret] if arret else None)


# ---------- Les terres et les vassaux ----------

def _terres(releve) -> list:
    """Une ligne par cellule où la maison ou un vassal tient un lieu : les siens seuls y comptent, jamais ceux d'un autre pays."""
    monde, ration, par_terre = releve.monde, ration_journaliere(), {}
    for (cid, rang), lieu in sorted(releve.lieux.items()):
        par_terre.setdefault(cid, []).append((rang, lieu))
    lignes = []
    for cid, siens in par_terre.items():
        habitants = sum(lieu.population for _rang, lieu in siens)
        stock = math.fsum(max(0.0, lire_stock_marchandise(lieu, _constantes.MARCHANDISE_NOURRITURE)) for _rang, lieu in siens)
        dette = math.fsum(lieu.dette_alimentaire_kg for _rang, lieu in siens)
        maitre = next((lieu.maitre for lieu in monde.cells[cid].lieux if lieu.rang == 0), None)
        lignes.append({
            "cell_id": cid, "nom": releve.lieu(cid), "tenue": tenue_du_bourg(monde, releve.maison, cid, releve.par_id),
            "seigneur": None if maitre is None else releve.nom(maitre), "lieux": len(siens), "habitants": habitants,
            "reserve_kg": stock, "reserve_jours": None if habitants <= 0 else max(0.0, reserve_en_jours(habitants, stock, dette, ration)),
            "faim_jours": max(lieu.duree_faim_ticks for _rang, lieu in siens) * _constantes.TICK_DURATION_DAYS,
            "recolte_30j_kg": _recoltes_30j(monde, [(cid, rang) for rang, _lieu in siens]),
        })
    return lignes


def _vassaux(releve) -> list:
    """Une ligne par vassal direct, avec ce que tiennent les siens ; `grenier_kg` est le sien propre, `None` s'il n'en a pas."""
    monde, par_id = releve.monde, releve.par_id
    directs = {m.id: [0, 0] for m in monde.maisons if m.suzerain == releve.maison}

    def direct(maitre):
        while maitre not in directs:
            maitre = par_id[maitre].suzerain
        return maitre

    for lieu in releve.lieux.values():
        if lieu.maitre != releve.maison:
            compte = directs[direct(lieu.maitre)]
            compte[0] += 1
            compte[1] += lieu.population
    return [{"maison": vassal, "nom": releve.nom(vassal), "cell_id": par_id[vassal].cell_id, "rang": par_id[vassal].rang,
             "lieu": releve.lieu(par_id[vassal].cell_id, par_id[vassal].rang),
             "lieux": lieux, "habitants": habitants, "grenier_kg": monde.greniers.get(vassal, {}).get(_constantes.MARCHANDISE_NOURRITURE)}
            for vassal, (lieux, habitants) in sorted(directs.items())]


def document_du_registre(monde, maison, noms, pays=None) -> dict:
    """`GET /registre?maison=M` : les terres, les vassaux directs et les chantiers ouverts de la maison, au tick courant.

    `noms` et `pays` : comme pour les alertes (`sim.alertes.document_des_alertes`).
    """
    releve = Releve(monde, maison, noms, noms_des_pays_tenus(monde) if pays is None else pays)
    return {"maison": maison, "nom": releve.nom(maison), "tick": monde.ticks_ecoules, "date": monde.date_simulation,
            "terres": _terres(releve), "vassaux": _vassaux(releve), "chantiers": [c.en_document() for c in chantiers(releve)]}
