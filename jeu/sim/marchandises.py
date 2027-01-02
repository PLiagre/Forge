"""Ce qu'on lit des marchandises : ce qu'un bien vaut dans un pays, d'où il arrive, ce qui le retient, ce qu'on en échange.

Une vue dérivée du marché (`sim.biens`) et des marchands (`sim.negoce`), que les pages, les alertes, la carte et l'IA
partagent. Rien n'est décidé ici, et le calcul du jour ne la lit pas.
"""
import functools
import math
from typing import NamedTuple

import sim.constants as _constantes
from sim import batiments as _batiments
from sim import biens as _biens
from sim import negoce as _negoce
from sim import productions as _productions

# Ce qui retient un bien à une frontière.
INTERDITE, TAXEE, EN_GUERRE, FERMEE = "interdite", "taxee", "en_guerre", "fermee"


class Echange(NamedTuple):
    """Ce qu'un pays échange d'un bien avec un autre en un mois : les kilos et les florins qui entrent, puis qui sortent."""

    kg_entres: float
    florins_entres: float
    kg_sortis: float
    florins_sortis: float


class Frein(NamedTuple):
    """Ce qui retient un bien chez un voisin où il est bon marché : pourquoi, quel pays, et les florins du kilo que la route
    gagnerait sans lui. `ancien` : une sortie réglée depuis si longtemps que les gens se sont faits au prix qu'elle donne."""

    sorte: str
    pays: str
    florins: float
    ancien: bool = False


class Rapport(NamedTuple):
    """Ce qu'une spécialité donne en un an à sa province, au prix du jour : le rang du bien, ses kilos, les florins qu'ils
    laissent une fois payé ce qu'ils emploient, et la province où les marchands y gagnent le plus, elle-même comprise."""

    k: int
    kilos: float
    florins: float
    ou: int


class Marchandises:
    """Le marché lu le temps d'une page, d'une alerte ou d'un mois de l'IA. `k` est partout le rang d'un bien."""

    def __init__(self, monde, lecture=None):
        self.monde, self._lecture = monde, lecture
        self.regles, self.etat = _biens.charger_regles(), _biens.biens_de(monde)
        self.etals = self.etat.etals

    @functools.cached_property
    def lecture(self):
        from sim.diplomatie import Lecture
        return Lecture(self.monde) if self._lecture is None else self._lecture

    @functools.cached_property
    def jour(self):
        return _negoce.Jour(self.monde, _negoce.charger_regles(), self.lecture)

    @functools.cached_property
    def provinces(self) -> dict:
        """pays → ses provinces, celles dont il tient la place, dans l'ordre."""
        ranges = {}
        for cid, pays in sorted(self.jour.tenants.items()):
            ranges.setdefault(pays, []).append(cid)
        return ranges

    # --- Les prix ---------------------------------------------------------------------------

    def prix_du_pays(self, pays, k) -> tuple:
        """`(florins du kilo, d'habitude)` dans les provinces du pays, chacune selon ses gens."""
        cellules, provinces = self.monde.cells, self.provinces.get(pays, ())
        gens = math.fsum(cellules[cid].population for cid in provinces)
        if gens <= 0:
            return 0.0, 0.0
        return tuple(math.fsum(cellules[cid].population * getattr(self.etals[cid], champ)[k] for cid in provinces) / gens
                     for champ in ("prix", "habituels"))

    def cherte(self, pays, k) -> float:
        """Ce que le bien vaut aujourd'hui dans le pays, en fois ce qu'il y vaut d'habitude."""
        prix, habituel = self.prix_du_pays(pays, k)
        return prix / habituel if habituel > 0 else 1.0

    # --- Ce qui passe ------------------------------------------------------------------------

    @functools.cached_property
    def _recus(self) -> dict:
        """(cell_id, rang) → {province voisine → les kilos qu'elle y a envoyés au dernier marché}."""
        recus = {}
        for (de, a), trafic in self.monde.negoce.trafics.items():
            for k, kilos in trafic.kilos.items():
                if kilos:
                    depuis, vers = (de, a) if kilos > 0 else (a, de)
                    recus.setdefault((vers, k), {})[depuis] = abs(kilos)
        return recus

    def recus(self, cid, k) -> dict:
        """province voisine → les kilos du bien qu'elle a envoyés ici au dernier mois."""
        return self._recus.get((cid, k), {})

    def produits(self, cid, k) -> float:
        """Les kilos que la province a faits de ce bien à son dernier mois ; 0 avant son premier marché."""
        mois = self.etals[cid].mois
        return 0.0 if mois is None else mois.produits[k]

    def uses(self, cid, k) -> float:
        """Les kilos que ses gens et ses métiers en ont usés à son dernier mois."""
        mois = self.etals[cid].mois
        return 0.0 if mois is None else mois.manges[k] + mois.employes[k]

    def provenance(self, cid, k) -> list:
        """Les provinces que le bien traverse pour venir ici, de la première à celle-ci : on remonte vers la voisine qui en a
        le plus envoyé, jusqu'à celle qui en fait plus qu'elle n'en reçoit."""
        chemin = [cid]
        while True:
            recus = self.recus(chemin[-1], k)
            if not recus or self.produits(chemin[-1], k) >= math.fsum(recus.values()):
                break
            voisine = min(recus, key=lambda autre: (-recus[autre], autre))
            if voisine in chemin:
                break
            chemin.append(voisine)
        return chemin[::-1]

    def echanges(self, pays) -> dict:
        """rang du bien → {pays voisin → `Echange`} : ce qui a passé les frontières du pays au dernier marché de chacune. Le marché
        ne garde que la valeur de toute la charge : chaque bien y a part selon son poids et son prix."""
        tenants, passes = self.jour.tenants, {}
        for (de, a), trafic in self.monde.negoce.trafics.items():
            un, autre = tenants.get(de), tenants.get(a)
            if un == autre or pays not in (un, autre):
                continue
            voisin = un if autre == pays else autre
            for vend, entre, valeur, charge in (
                    (de, autre == pays, trafic.florins[0], {k: kilos for k, kilos in trafic.kilos.items() if kilos > 0}),
                    (a, un == pays, trafic.florins[-1], {k: -kilos for k, kilos in trafic.kilos.items() if kilos < 0})):
                prix = self.etals[vend].prix
                au_prix_du_jour = math.fsum(kilos * prix[k] for k, kilos in charge.items())
                for k, kilos in charge.items():
                    florins = valeur * kilos * prix[k] / au_prix_du_jour
                    passe = (kilos, florins, 0.0, 0.0) if entre else (0.0, 0.0, kilos, florins)
                    avant = passes.setdefault(k, {}).get(voisin, Echange(0.0, 0.0, 0.0, 0.0))
                    passes[k][voisin] = Echange(*(x + y for x, y in zip(avant, passe)))
        return passes

    # --- Ce qu'une spécialité rapporte ------------------------------------------------------------

    def debouche(self, cid, k) -> int:
        """La province où ce bien se vend le mieux en partant d'ici, route payée ; celle-ci quand nulle voisine n'en donne plus."""
        prix, mieux = self.etals[cid].prix[k], (0.0, cid)
        for voie in _negoce.reseau_des_routes(self.monde, self.jour.regles).get(cid, ()):
            if not self.jour.ouverte(cid, voie.vers):
                continue
            route, droit = self.jour.route(voie, cid), self.jour.droits(cid, voie.vers).get(k, 0.0)
            gagne = self.etals[voie.vers].prix[k] - prix * (1 + route.part + droit) - route.fret * self.regles.biens[k].encombrement
            if gagne > mieux[0]:
                mieux = gagne, voie.vers
        return mieux[-1]

    def rapport(self, cid, type_) -> Rapport | None:
        """Ce que ce bâtiment donne à cette province en un an, aux prix du jour ; None s'il ne fait aucun bien ici."""
        produit = _batiments.produit_ici(self.monde, type_, cid)
        if produit is None:
            return None
        regles, etal = _productions.charger_regles(), self.etals[cid]
        facon = regles.facons[regles.rang[produit.facon]]
        reste = etal.prix[facon.bien] - math.fsum(etal.prix[matiere] * kilos for matiere, kilos in facon.emploie)
        fait = _productions.part_faite(regles.offre, facon.sorte, reste / (facon.gain * etal.abondance))
        kilos = produit.kg_par_millier * self.monde.cells[cid].population / _productions.MILLIER * fait
        return Rapport(facon.bien, kilos, kilos * max(0.0, reste), self.debouche(cid, facon.bien))

    # --- Ce qui retient un bien -----------------------------------------------------------------

    def _frein(self, lien, de, a, k) -> Frein | None:
        """Ce qui empêche ce bien de venir de `de` à `a`, quand il y serait meilleur marché, route payée."""
        voie = lien.aller if lien.de == de else lien.retour
        route, la_bas, bien = self.jour.route(voie, de), self.etals[de].prix[k], self.regles.biens[k]
        gagne = self.etals[a].prix[k] - la_bas * (1 + route.part) - route.fret * bien.encombrement
        if gagne <= 0:
            return None
        pays = self.jour.tenants.get(de)
        if not self.jour.ouverte(de, a):
            fermees = self.jour.fermees
            return Frein(FERMEE if de in fermees or a in fermees else EN_GUERRE, pays, gagne)
        droit = self.jour.droits(de, a).get(k, 0.0)
        if not droit:
            return None
        ancien = self._reglee_de_longue_date(pays, self.jour.tenants.get(a), bien.id)
        return Frein(INTERDITE, pays, gagne, ancien) if math.isinf(droit) else Frein(TAXEE, pays, min(gagne, la_bas * droit), ancien)

    def _reglee_de_longue_date(self, quitte, entre, bien) -> bool:
        """La sortie de ce bien vers ce pays n'a pas bougé depuis que le prix d'habitude a rejoint celui du jour."""
        reglees = self.monde.negoce.sorties.get(quitte, {})
        quand = [reglees[bien, vers][1] for vers in (_negoce.POUR_TOUS, entre) if (bien, vers) in reglees]
        jours = _constantes.FENETRE_FLUX_TICKS / self.regles.prix["habitude_par_mois"]
        return all(le is None or self.monde.ticks_ecoules - le > jours for le in quand)

    def freins(self, pays, k) -> list:
        """Ce qui retient ce bien aux frontières du pays, une fois par voisin et par raison : le neuf d'abord, puis le plus coûteux."""
        tenants, pires = self.jour.tenants, {}
        for lien in _negoce.liens_du_monde(self.monde, self.jour.regles):
            un, autre = tenants.get(lien.de), tenants.get(lien.a)
            if un == autre or pays not in (un, autre):
                continue
            frein = self._frein(lien, lien.a, lien.de, k) if un == pays else self._frein(lien, lien.de, lien.a, k)
            if frein is None:
                continue
            cle = frein.sorte, frein.pays
            if cle not in pires or frein.florins > pires[cle].florins:
                pires[cle] = frein
        return sorted(pires.values(), key=lambda frein: (frein.ancien, -frein.florins, frein.sorte, str(frein.pays)))


def marchandises_du_monde(monde, lecture=None) -> Marchandises | None:
    """La lecture du marché ; None pour un monde construit à la main, qui n'en a pas."""
    if _biens.biens_de(monde) is None or _negoce.negoce_de(monde) is None:
        return None
    return Marchandises(monde, lecture)
