"""Vingt ans du monde entier, l'IA comprise, joués une seule fois pour toutes leurs questions.

La partie est celle d'un joueur qui ne fait rien : il a pris Bar, dont le duc a cinquante-cinq ans. Les questions de la
famille (`sim/famille.py`) d'abord, puis celles des intrigues (`sim/intrigue.py`) ; celles de la cour s'y ajouteront, sur
le même monde.
"""
import collections
import random

import pytest

import sim.constants as c
from sim import engine, famille as F, famille_ia, gestes_d_intrigue as GI, heritage as H, ia, intrigue as N, jauges, mariage as M
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.tests.test_vassalite import _ecart
from sim.world import World

ANNEES = 20
JOUEUR = "seigneurie-1"

pytestmark = pytest.mark.longue


class _Partie:
    """Le monde au bout de vingt ans, et ce qu'on en a noté en chemin."""

    def __init__(self):
        self.monde = World.charger(rng_seed=0)
        self.monde.maison_du_joueur = JOUEUR
        self.chefs_de_depart = {m: lien["personnage"] for m, lien in self.monde.chefs.items()}
        self.suivies = self.monde.famille.suivies
        self.vivants, self.gestes, self.refus, self.chefs_du_joueur = [], collections.Counter(), [], []
        # Les intrigues commencées par an et par sorte, comment elles ont fini, les réponses, et les guerres nées d'un droit forgé.
        self.intrigues, self.fins, self.reponses, self.guerres_de_droit = collections.Counter(), collections.Counter(), collections.Counter(), {}
        rng, maisons = random.Random(0), toutes_les_maisons_de_l_ia(self.monde)
        for jour in range(ANNEES * c.CALENDAR_DAYS_PER_YEAR):
            releve = []
            jauges.avant_le_tick(self.monde)
            ia.jouer_ia(self.monde, releve, maisons)
            engine.tick(self.monde, rng, self.monde.ticks_ecoules)
            for entree in releve:
                if entree["intention"]["type"] in ia._GESTES_DE_FAMILLE:
                    self.gestes[entree["intention"]["type"]] += 1
                    if "refus" in entree:
                        self.refus.append(entree)
                if entree["intention"]["type"] in GI.CHAMPS:
                    self._noter_une_intrigue(jour // c.CALENDAR_DAYS_PER_YEAR, entree)
            self.fins.update((f["sorte"], f["issue"]) for f in self.monde.intrigues.faits if f["tick"] == jour)
            self.guerres_de_droit |= {g.identifiant: (g.agresseur, g.defenseur, jour) for g in self.monde.guerres
                                      if g.debut == jour and g.raison is not None and g.raison.source == N.SOURCE}
            chef = self.monde.chefs[JOUEUR]["personnage"]
            if not self.chefs_du_joueur or self.chefs_du_joueur[-1] != chef:
                self.chefs_du_joueur.append(chef)
            if jour % c.CALENDAR_DAYS_PER_YEAR == 0:
                self.vivants.append({m: len(F.vivants(self.monde, m)) for m in self.suivies})

    def _noter_une_intrigue(self, annee, entree):
        quoi, _, laquelle = entree["raison"]["regle"].partition(":")
        if "refus" in entree:
            self.refus.append(entree)
        elif quoi == "elle_intrigue":
            self.intrigues[annee, laquelle] += 1
        else:
            self.reponses[laquelle] += 1

    def faits(self, *sortes):
        return [f for f in self.monde.famille.chronique if f["sorte"] in sortes]

    def maisons(self, *sortes):
        return {f["maison"] for f in self.faits(*sortes)}


@pytest.fixture(scope="module")
def partie():
    jouee = _Partie()
    compte = collections.Counter(f["sorte"] for f in jouee.monde.famille.chronique)
    print(f"\nfaits={dict(compte)}\ngestes={dict(jouee.gestes)} refusés={len(jouee.refus)}\n"
          f"vivants par an={[sum(v.values()) for v in jouee.vivants]}\nchefs du joueur={jouee.chefs_du_joueur}\n"
          f"droits={len(jouee.monde.famille.droits)} apanages={len(jouee.monde.famille.apanages)} "
          f"batailles={len(jouee.monde.batailles)}\n"
          f"intrigues par an={[sum(n for (an, _), n in jouee.intrigues.items() if an == a) for a in range(ANNEES)]}\n"
          f"intrigues={dict(sum((collections.Counter({s: n}) for (_, s), n in jouee.intrigues.items()), collections.Counter()))}\n"
          f"fins={dict(jouee.fins)}\nréponses={dict(jouee.reponses)}\nguerres d'un droit forgé={list(jouee.guerres_de_droit.values())}", flush=True)
    return jouee


def test_on_nait_on_se_marie_on_meurt_et_l_on_herite_dans_plusieurs_maisons(partie):
    beaucoup = len(partie.suivies) // 4
    for sorte in ("naissance", M.MARIAGE, "mort", "succession"):
        assert len(partie.maisons(sorte)) > beaucoup, sorte
    titres = collections.Counter(f["titre"] for f in partie.faits("succession"))
    assert titres["fils"] > titres["lointain"], titres


def test_une_terre_au_moins_passe_par_heritage(partie):
    """Un partage entre frères ou la part d'une fille ; qui l'a reçue était d'une autre maison que qui l'a laissée."""
    terres = partie.faits(H.HERITAGE, H.APANAGE)
    assert terres
    for fait in terres:
        assert fait["cell_id"] in partie.monde.cells


def test_aucune_maison_n_est_figee_et_les_familles_ne_s_eteignent_pas_ensemble(partie):
    monde = partie.monde
    vecues = {f["maison"] for f in monde.famille.chronique}
    assert set(partie.suivies) <= vecues, sorted(set(partie.suivies) - vecues)
    for maison, depart in partie.chefs_de_depart.items():
        chef = F.chef_de(monde, maison)
        assert (chef is not None and chef.mort is None and chef.maison == maison) if depart else chef is None or maison == JOUEUR
    # Nulle année où les familles se vident ensemble, ni ne débordent.
    depart = sum(partie.vivants[0].values())
    assert all(0.8 * depart < sum(an.values()) < 2.5 * depart for an in partie.vivants)
    assert sum(n == 1 for n in partie.vivants[-1].values()) < len(partie.suivies) // 4


def test_l_ia_fait_chaque_geste_de_famille_sans_refus(partie):
    assert not partie.refus, partie.refus[:3]
    assert {"confier_l_education", "proposer_un_mariage", "repondre_a_un_mariage", "nommer_au_conseil"} <= set(partie.gestes)


def test_le_joueur_qui_perd_son_chef_continue_avec_l_heritier(partie):
    """Le duc de Bar meurt dans ces vingt ans ; la maison reste au joueur, et l'héritier la gouverne."""
    monde = partie.monde
    assert monde.maison_du_joueur == JOUEUR and len(partie.chefs_du_joueur) > 1
    assert partie.chefs_du_joueur[0] == partie.chefs_de_depart[JOUEUR]
    successions = [f for f in partie.faits("succession") if f["maison"] == JOUEUR]
    assert [f["personne"] for f in successions] == partie.chefs_du_joueur[1:]
    regles = jauges.charger_regles()
    assert jauges.competences(monde, JOUEUR, regles) == F.competences(F.gouvernant(monde, JOUEUR), monde.ticks_ecoules, regles)


def test_les_princes_intriguent_aboutissent_et_se_font_surprendre(partie):
    """Chaque sorte d'intrigue est tentée, plus de la moitié aboutissent, quelques-unes sont découvertes et leur victime répond ;
    aucune pièce n'en naît ni ne s'y perd."""
    assert {sorte for _an, sorte in partie.intrigues} == set(N.SORTES)
    par_issue = collections.Counter()
    for (_sorte, issue), combien in partie.fins.items():
        par_issue[issue] += combien
    assert par_issue[N.REUSSIE] > par_issue[N.DECOUVERTE] > 0 and partie.reponses, partie.fins
    # Un pays intrigue une fois toutes les quelques années : jamais plus d'un sur deux la même année.
    pays = len(set(partie.suivies))
    assert max(sum(n for (an, _), n in partie.intrigues.items() if an == a) for a in range(ANNEES)) < pays / 2
    assert _ecart(partie.monde) == pytest.approx(0, abs=1)


def test_l_ia_ne_joue_pas_la_maison_du_joueur(partie):
    assert famille_ia.decider(partie.monde, [], JOUEUR) is not None
    assert not [g for g in famille_ia.decider(partie.monde, [], JOUEUR) if g["intention"]["maison"] == JOUEUR]
