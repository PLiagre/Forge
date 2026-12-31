"""Ce qu'un pays de l'IA répond à ses gens, par l'intention du joueur. Ni écriture ni aléa.

Une fois par mois, au jour de sa part, il pèse chaque réponse que le dépôt accepterait, et dépose la plus lourde ; à égalité,
celle qui vaut sans réponse. Une réponse pèse ce que le monde en ressentira : les pièces en mois de recettes, d'autant plus
chères que le trésor est maigre ; les points et les jauges ; l'estime d'un ordre, pour ce qu'il tient du pays ; un vassal ou un
voisin, pour ce qu'il a de gens ; un taux, pour les gens qu'il touche et le temps qu'il dure. L'estime de qui est déjà fidèle
compte moins, celle d'un mécontent davantage. Le caractère du chef y met son penchant. Les poids vivent dans
`data/requetes.toml`, section `ia`.
"""
import math

from sim import famille as _famille
from sim import intentions as _intentions
from sim import monnaie as _monnaie
from sim import ordres as _ordres
from sim import requetes as _requetes
from sim.capitales import cle_du_registre
from sim.ia import _jour_de_la_part


class _Prince:
    """Un pays devant sa requête, le jour où il y répond. `pris` et `florins` : les points et les pièces que ses autres
    gestes du jour prennent."""

    def __init__(self, lecture, maison, pris, florins=0):
        self.lecture, self.monde, self.maison = lecture, lecture.monde, maison
        self.requete = _requetes.requete_de(self.monde, maison)
        self.regles = _requetes.charger_regles().ia
        self.seuils = _ordres.charger_regles().seuils
        self.gens = max(1, lecture.habitants(maison))
        self.mois = (_intentions.pieces_libres(self.monde, maison) - florins) / self.requete.mois
        chef = _famille.chef_de(self.monde, maison)
        self.traits = frozenset() if chef is None else chef.traits
        self._pris = pris

    def permet(self, choix) -> bool:
        """Vrai si le dépôt accepterait cette réponse, ses autres gestes du jour et ce qu'il garde au trésor déduits."""
        garde = self.regles["mois_a_garder"] * self.requete.mois
        libres = _intentions.points_libres(self.monde, self.maison)
        return _requetes.refus_du_choix(
            self.lecture, self.maison, self.requete, choix, lambda: self.mois * self.requete.mois - garde,
            lambda: {reserve: points - self._pris.get(reserve, 0) for reserve, points in libres.items()}) is None

    def _besoin(self, estime) -> float:
        """Ce que vaut encore l'estime de qui pense déjà cela."""
        return self.regles["deja_fidele"] if estime >= self.seuils["fidele"] else self.regles["mecontent"] if estime <= self.seuils["mecontent"] else 1.0

    def _florins(self, choix) -> float:
        mois = _requetes.florins_de(self.lecture, self.maison, self.requete, choix) / self.requete.mois
        aise = min(1.0, self.regles["mois_a_l_aise"] / max(1.0, self.mois)) if mois < 0 else 1.0
        return mois * aise * self.regles["mois_de_recettes"]

    def _faveur(self, acteur) -> float:
        """Ce que vaut une faveur à cette maison, pour ce qu'elle a de gens et ce qu'elle a déjà d'amitié."""
        maison = getattr(self.requete, acteur)
        if acteur == _requetes.VOISIN:
            poids, estime = self.regles["voisin"], self.lecture.opinion(maison, self.maison)
        else:
            poids, estime = self.regles["vassal"], self.lecture.humeur(maison)
        return min(1.0, self.lecture.habitants(maison) / self.gens) * self._besoin(estime) * poids

    def _touches(self, portee) -> float:
        """La part des gens du pays que touche un taux de cette portée."""
        if portee == "royaume":
            return 1.0
        cellules = self.monde.cells
        if portee == "bourgs":
            gens = math.fsum(next(iter(cellules[cid].lieux)).population for cid in self.lecture.bourgs(self.maison))
        elif portee == "fiefs":
            gens = self.gens - self.lecture.propres(self.maison)
        elif portee == "cellule":
            gens = cellules[self.requete.cell_id].population
        else:
            gens = cellules[self.requete.cell_id].lieux[self.requete.rang].population
        return min(1.0, gens / self.gens)

    def _taux(self, choix) -> float:
        poids, annees = self.regles["grandeurs"], min(choix.annees, self.regles["annees_au_plus"])
        return math.fsum(poids.get(grandeur, 0) * valeur * self._touches(portee) * annees
                         for portee, taux in choix.modificateurs.items() for grandeur, valeur in taux.items())

    def poids(self, choix) -> float:
        """Ce que vaut cette réponse à ses yeux ; négatif, ce qu'elle lui coûte."""
        regles, poids_des_ordres = self.regles, self.lecture.poids_des_ordres(self.maison)
        gens = [self._faveur(acteur) * (1 if geste == _requetes.FAVEUR else -regles["refus"]) for acteur, geste in choix.gens.items()]
        if choix.privilege is not None:
            gens.append(self._faveur(_requetes.VASSAL))
        return math.fsum((
            self._florins(choix), self._taux(choix), *gens,
            *(points * regles["point"] for points in choix.points.values()),
            *(points * regles["jauges"][jauge] for jauge, points in choix.jauges.items()),
            *(points * poids_des_ordres[ordre] * self._besoin(self.lecture.loyaute(self.maison, ordre))
              for ordre, points in choix.ordres.items() if ordre in poids_des_ordres),
            *(points for trait, points in choix.penchant.items() if trait in self.traits)))


def reponse(lecture, maison, pris, florins=0) -> tuple:
    """`(choix, poids)` : la réponse la plus lourde de celles que ce pays peut donner ; celle par défaut l'emporte à égalité."""
    prince = _Prince(lecture, maison, pris, florins)
    sorte = _requetes.charger_regles().requetes[prince.requete.identifiant]
    permis = {i: prince.poids(choix) for i, choix in sorte.choix.items() if i == sorte.par_defaut or prince.permet(choix)}
    choisi = max(permis, key=lambda i: (permis[i], i == sorte.par_defaut, i))
    return choisi, permis[choisi]


def decider(lecture, maisons, joueur, pleine, propositions=()) -> list:
    """`[{maison, intention, raison}]`, `maisons` étant celles que mène l'IA. `pleine` : la fenêtre des flux est pleine ;
    `propositions` : ce qu'elle a déjà décidé ce jour."""
    monde, etat = lecture.monde, _requetes.requetes_de(lecture.monde)
    if not pleine or etat is None or not etat.ouvertes or _monnaie.monnaie_de(monde) is None:
        return []
    fiches, decisions = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}, []
    pris, florins = _intentions.points_pris(monde, propositions), _intentions.pieces_prises(monde, propositions, lecture)
    for maison, requete in sorted(etat.ouvertes.items()):
        if maison == joueur or not _jour_de_la_part(maison, monde.ticks_ecoules) or not _requetes.tient(lecture, maison, requete):
            continue
        choix, poids = reponse(lecture, maison, pris.get(maison, {}), florins.get(maison, 0))
        decisions.append({"maison": dict(fiches.get(maison) or {"sorte": lecture.par_id[maison].sorte, "id": maison}),
                          "intention": {"type": _requetes.REPONDRE, "maison": maison, "choix": choix},
                          "raison": {"regle": "elle_repond_a_ses_gens", "requete": requete.identifiant, "poids": poids}})
    return decisions
