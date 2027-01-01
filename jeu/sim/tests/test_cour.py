"""La cour (`sim/cour.py`, `gestes_de_la_cour.py`, `cour_ia.py`).

- Ce que l'un pense de l'autre est une somme de causes nommées : des états du monde, et des souvenirs qui s'usent.
- Nommer, marier, naître, donner une terre ou acheter un silence laissent un souvenir ; une promesse se tient ou s'oublie.
- Les rencontres et les liens font des amitiés, des amours et des rivalités ; les époux en ont plus ou moins d'enfants.
- Le don et la promesse sont des intentions, du joueur comme de l'IA ; chaque refus dit sa raison.
"""
import copy
import json
import random
import tomllib
import zlib
from dataclasses import replace

import pytest

import sim.constants as c
from sim import conseil as CS, cour as C, engine, famille as F, famille_ia as IAF, famille_servie as S, famille_vie as V
from sim import gages as GA, gestes_de_la_cour as G, gestes_de_la_famille as GF, heritage as H, ia as IA
from sim import intentions as I, jauges as J, mariage as M, monnaie as MO, sauvegarde as SV
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_famille_vie import _changer, _conseil_complet, _mois, _ne, _personne, forcer, sains  # noqa: F401
from sim.tests.test_mariage import _jouer, _preparer, _proposer, _repondre
from sim.tests.test_monde import requete_service
from sim.world import World

SAVOIE, FRANCE, SANS_CHEF = "grande-12", "grande-3", "grande-21"
AMEDEE, MARIE = "personne-grande-12", "personne-marie-bourgogne"
AN = c.CALENDAR_DAYS_PER_YEAR
TRESORIER, CHANCELIER, MARECHAL = "tresorier", "chancelier", "marechal"


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


@pytest.fixture
def regler(monkeypatch):
    """Remplace une valeur des règles de la cour : `regler(("rencontres", "par_mois"), 1)`."""
    regles = copy.deepcopy(C.charger_regles())
    monkeypatch.setattr(C, "charger_regles", lambda: regles)

    def regler(chemin, valeur):
        table = getattr(regles, chemin[0])
        for cle in chemin[1:-1]:
            table = table[cle]
        table[chemin[-1]] = valeur

    return regler


@pytest.fixture
def calme(regler):
    """Aucune rencontre : seule l'épreuve pose des souvenirs."""
    regler(("rencontres", "par_mois"), 0)
    return regler


@pytest.fixture
def cour(monde):
    """La Savoie d'un chef de quarante ans, qui gouverne."""
    monde.ticks_ecoules = 30
    _changer(monde, AMEDEE, naissance=30 - 40 * AN, traits=())
    return monde


@pytest.fixture
def seuls(monde):
    """Une maison sans chef ni personne, suivie, pour n'y mettre que ceux de l'épreuve."""
    monde.ticks_ecoules = 30
    assert not F.vivants(monde, SANS_CHEF) and F.chef_de(monde, SANS_CHEF) is None
    monde.famille.suivies = tuple(sorted({*monde.famille.suivies, SANS_CHEF}))
    return monde


def _homme(monde, nom, age=30, maison=SANS_CHEF, **plus):
    return _ne(monde, f"personne-{nom}", age, maison=maison, prenom=nom.title(), nom=nom.title(), **plus).id


def _femme(monde, nom, age=30, maison=SANS_CHEF, **plus):
    return _homme(monde, nom, age, maison, sexe=F.FEMME, **plus)


def _epouser(monde, un, autre):
    _changer(monde, un, conjoints=(*_personne(monde, un).conjoints, autre))
    _changer(monde, autre, conjoints=(*_personne(monde, autre).conjoints, un))


def _lu(monde, de, vers, maison=SAVOIE) -> dict:
    """cause → points."""
    return {r["cause"]: r["points"] for r in C.Lecture(monde, maison).raisons(de, vers)}


def _nom(monde, de, vers, cause, maison=SAVOIE) -> str:
    return next(r["nom"] for r in C.Lecture(monde, maison).raisons(de, vers) if r["cause"] == cause)


def _causes(monde, de, vers) -> set:
    return {s.cause for s in monde.cour.souvenirs.get(de, {}).get(vers, ())}


def _penser(monde, de, vers, points):
    """Pose une opinion de tant de points, d'un seul souvenir."""
    cause = C.ENTENTE if points > 0 else C.QUERELLE
    monde.cour.souvenirs.setdefault(de, {})[vers] = (C.Souvenir(cause, points, monde.ticks_ecoules, monde.ticks_ecoules + AN),)


def _s_estimer(monde, un, autre, points, retour=None):
    _penser(monde, un, autre, points)
    _penser(monde, autre, un, points if retour is None else retour)


def _liens(monde) -> dict:
    return {paire: lien["sorte"] for paire, lien in monde.cour.liens.items()}


def _paire(un, autre) -> tuple:
    return tuple(sorted((un, autre)))


# ---------- Les causes lues sur le monde ----------

def test_le_sang_se_lit_par_le_pere_et_la_mere(seuls):
    monde = seuls
    aieul = _homme(monde, "aieul", 70)
    pere, mere = _homme(monde, "pere", 50, pere=aieul), _femme(monde, "mere", 48)
    fils = _homme(monde, "fils", 20, pere=pere, mere=mere)
    fille = _femme(monde, "fille", 19, mere=mere)
    assert _lu(monde, pere, fils, SANS_CHEF) == {C.ENFANT: 25}
    assert _nom(monde, pere, fils, C.ENFANT, SANS_CHEF) == "Son fils"
    assert _lu(monde, mere, fille, SANS_CHEF) == {C.ENFANT: 25}
    assert _nom(monde, mere, fille, C.ENFANT, SANS_CHEF) == "Sa fille"
    assert _lu(monde, fils, pere, SANS_CHEF) == {C.PARENT: 20} and _nom(monde, fils, mere, C.PARENT, SANS_CHEF) == "Sa mère"
    assert _lu(monde, fils, fille, SANS_CHEF) == {C.FRATRIE: 10} and _nom(monde, fils, fille, C.FRATRIE, SANS_CHEF) == "Sa sœur"
    assert _nom(monde, fille, fils, C.FRATRIE, SANS_CHEF) == "Son frère"
    # Ni les aïeux ni les petits-enfants.
    assert _lu(monde, fils, aieul, SANS_CHEF) == {} == _lu(monde, aieul, fils, SANS_CHEF)
    # Ni soi-même, ni un mort, ni un inconnu.
    assert _lu(monde, pere, pere, SANS_CHEF) == {} == _lu(monde, pere, "personne-personne", SANS_CHEF)
    _changer(monde, fils, mort=monde.ticks_ecoules)
    assert _lu(monde, pere, fils, SANS_CHEF) == {} == _lu(monde, fils, pere, SANS_CHEF)


@pytest.mark.parametrize("age, attendu", [(30, None), (32, None), (33, -1), (50, -18), (52, -20), (70, -20)])
def test_l_ecart_d_age_ne_pese_qu_entre_epoux_et_reste_borne(seuls, age, attendu):
    mari, femme = _homme(seuls, "mari", age), _femme(seuls, "femme", 20)
    assert _lu(seuls, femme, mari, SANS_CHEF) == {}
    _epouser(seuls, mari, femme)
    voulu = {C.CONJOINT: 10} | ({} if attendu is None else {C.ECART: attendu})
    assert _lu(seuls, femme, mari, SANS_CHEF) == voulu == _lu(seuls, mari, femme, SANS_CHEF)
    assert _nom(seuls, femme, mari, C.CONJOINT, SANS_CHEF) == "Son époux"
    assert _nom(seuls, mari, femme, C.CONJOINT, SANS_CHEF) == "Son épouse"


def test_les_caracteres_se_ressemblent_s_opposent_et_se_jugent(seuls):
    un = _homme(seuls, "un")
    autre = _femme(seuls, "autre")
    _changer(seuls, un, traits=("vaillant", "ambitieux", "lettre", "robuste"))
    _changer(seuls, autre, traits=("vaillant", "loyal", "brouillon", "chetif"))
    # Robuste et chétif sont des corps, non des caractères ; ambitieux et loyal, lettré et brouillon font deux paires.
    assert _lu(seuls, un, autre, SANS_CHEF) == {C.SEMBLABLE: 8, C.CONTRAIRE: -24, "vaillant": 5, "loyal": 6, "brouillon": -3}
    assert _nom(seuls, un, autre, "vaillant", SANS_CHEF) == "Vaillante"
    assert _nom(seuls, un, autre, "loyal", SANS_CHEF) == "Loyale"
    _changer(seuls, un, traits=("eloquent",))
    _changer(seuls, autre, traits=("cassant",))
    assert _lu(seuls, un, autre, SANS_CHEF) == {C.CONTRAIRE: -12, "cassant": -10}
    assert _lu(seuls, autre, un, SANS_CHEF) == {C.CONTRAIRE: -12, "eloquent": 8}


def test_qui_gouverne_doit_des_charges_a_ses_heritiers(cour):
    fils = [_homme(cour, f"fils{rang}", 30 - rang, SAVOIE, pere=AMEDEE) for rang in range(6)]
    mineur = _homme(cour, "enfant", 8, SAVOIE, pere=AMEDEE)
    for identifiant in fils[:5]:
        assert _lu(cour, identifiant, AMEDEE)[C.SANS_CHARGE] == -18
    assert _nom(cour, fils[0], AMEDEE, C.SANS_CHARGE) == "Il ne lui a rien confié"
    # Le sixième n'attend rien, ni une fille, ni un enfant, ni l'héritier envers un autre que qui gouverne.
    assert C.SANS_CHARGE not in _lu(cour, fils[5], AMEDEE)
    assert C.SANS_CHARGE not in _lu(cour, mineur, AMEDEE)
    assert C.SANS_CHARGE not in _lu(cour, fils[0], MARIE)
    cour.famille.conseils[SAVOIE] = {TRESORIER: {"personne": fils[0], "depuis": 0}}
    lu = _lu(cour, fils[0], AMEDEE)
    assert lu[C.CHARGE] == 15 and C.SANS_CHARGE not in lu
    assert _nom(cour, fils[0], AMEDEE, C.CHARGE) == "Il lui a confié une charge"


def test_un_ambitieux_en_veut_a_ceux_qui_passent_avant_lui(cour):
    aine, second, troisieme = (_homme(cour, nom, age, SAVOIE, pere=AMEDEE) for nom, age in (("a", 25), ("b", 22), ("d", 18)))
    assert C.PLACE not in _lu(cour, second, aine)
    _changer(cour, second, traits=("ambitieux",))
    assert _lu(cour, second, aine)[C.PLACE] == -15 == _lu(cour, second, AMEDEE)[C.PLACE]
    assert C.PLACE not in _lu(cour, second, troisieme) and C.PLACE not in _lu(cour, second, MARIE)
    assert _nom(cour, second, AMEDEE, C.PLACE) == "Il lui barre la place"


def test_un_droit_mince_se_reproche_au_chef_chez_ceux_de_son_sang(cour):
    fils = _homme(cour, "fils", 20, SAVOIE, pere=AMEDEE)
    regles = J.charger_regles()
    neutre = regles.jauges["droit"]["neutre"]
    J.deplacer_les_jauges(cour, SAVOIE, {"droit": neutre - J.etat(cour, SAVOIE, regles)["droit"]}, regles)
    assert C.DROIT not in _lu(cour, fils, AMEDEE)
    J.deplacer_les_jauges(cour, SAVOIE, {"droit": -10}, regles)
    assert _lu(cour, fils, AMEDEE)[C.DROIT] == pytest.approx(-4)
    assert C.DROIT not in _lu(cour, MARIE, AMEDEE) and C.DROIT not in _lu(cour, AMEDEE, fils)


# ---------- Les souvenirs ----------

@pytest.mark.parametrize("cause", C.SOUVENIRS)
def test_chaque_souvenir_donne_sa_ligne(seuls, cause):
    un, autre = _homme(seuls, "un"), _homme(seuls, "autre")
    regle = C.charger_regles().souvenirs[cause]
    C.retenir(seuls, un, autre, cause)
    tick = seuls.ticks_ecoules
    assert C.Lecture(seuls, SANS_CHEF).raisons(un, autre) == [
        {"cause": cause, "nom": regle["nom"], "points": regle["points"], "depuis": tick, "fin": tick + regle["annees"] * AN}]
    assert C.Lecture(seuls, SANS_CHEF).opinion(un, autre) == regle["points"] and _lu(seuls, autre, un, SANS_CHEF) == {}


def test_un_souvenir_s_use_jour_apres_jour(seuls):
    un, autre = _homme(seuls, "un"), _homme(seuls, "autre")
    C.retenir(seuls, un, autre, C.DON)
    duree = 4 * AN
    seuls.ticks_ecoules += 1
    assert _lu(seuls, un, autre, SANS_CHEF)[C.DON] == pytest.approx(25 * (duree - 1) / duree)
    seuls.ticks_ecoules += duree - 2
    assert _lu(seuls, un, autre, SANS_CHEF)[C.DON] == pytest.approx(25 / duree)
    seuls.ticks_ecoules += 1
    assert _lu(seuls, un, autre, SANS_CHEF) == {}
    C.un_mois(seuls, SANS_CHEF)
    assert un not in seuls.cour.souvenirs


def test_le_meme_souvenir_s_ajoute_a_ce_qui_reste_jusqu_a_la_borne(seuls):
    un, autre = _homme(seuls, "un"), _homme(seuls, "autre")
    C.retenir(seuls, un, autre, C.DON)
    seuls.ticks_ecoules += 2 * AN
    C.retenir(seuls, un, autre, C.DON)
    souvenir, = seuls.cour.souvenirs[un][autre]
    assert (souvenir.points, souvenir.debut, souvenir.fin) == (pytest.approx(37.5), 30 + 2 * AN, 30 + 6 * AN)
    C.retenir(seuls, un, autre, C.DON)
    assert seuls.cour.souvenirs[un][autre][0].points == 50
    for _ in range(3):
        C.retenir(seuls, un, autre, C.CHARGE_REPRISE)
    assert {s.cause: s.points for s in seuls.cour.souvenirs[un][autre]} == {C.CHARGE_REPRISE: -60, C.DON: 50}


def test_l_opinion_reste_dans_la_borne(seuls, regler):
    un, autre = _homme(seuls, "un"), _homme(seuls, "autre")
    regler(("regles", "borne"), 50)
    for cause in (C.TERRE_DONNEE, C.TITRE_DONNE):
        C.retenir(seuls, un, autre, cause)
    assert C.Lecture(seuls, SANS_CHEF).opinion(un, autre) == 50
    for cause in (C.INFIDELITE, C.PROMESSE_ROMPUE, C.CHARGE_REPRISE, C.QUERELLE, C.INFIDELITE):
        C.retenir(seuls, autre, un, cause)
    assert C.Lecture(seuls, SANS_CHEF).opinion(autre, un) == -50


def test_on_ne_retient_rien_d_un_mort_d_un_inconnu_ni_de_soi(seuls):
    un, autre = _homme(seuls, "un"), _homme(seuls, "autre")
    _changer(seuls, autre, mort=seuls.ticks_ecoules)
    for de, vers in ((un, autre), (autre, un), (un, "personne-personne"), (un, un)):
        C.retenir(seuls, de, vers, C.DON)
    assert seuls.cour.souvenirs == {}
    seuls.cour = None
    C.retenir(seuls, un, autre, C.DON)
    C.un_mois(seuls, SANS_CHEF)


# ---------- Ce qui laisse un souvenir ----------

def test_une_charge_donnee_se_sait_gre_une_charge_reprise_se_reproche(cour):
    un, autre = _homme(cour, "un", 30, SAVOIE), _homme(cour, "autre", 30, SAVOIE)
    CS.nommer(cour, SAVOIE, TRESORIER, un)
    assert _causes(cour, un, AMEDEE) == {C.TITRE_DONNE}
    donne = cour.cour.souvenirs[un][AMEDEE]
    cour.ticks_ecoules += AN + 1
    # Changer de place au même conseil ne donne ni l'un ni l'autre.
    CS.nommer(cour, SAVOIE, CHANCELIER, un)
    assert cour.cour.souvenirs[un][AMEDEE] == donne
    cour.ticks_ecoules += AN + 1
    CS.nommer(cour, SAVOIE, CHANCELIER, autre)
    assert _causes(cour, un, AMEDEE) == {C.TITRE_DONNE, C.CHARGE_REPRISE} and _causes(cour, autre, AMEDEE) == {C.TITRE_DONNE}
    cour.ticks_ecoules += AN + 1
    CS.nommer(cour, SAVOIE, CHANCELIER, None)
    assert _causes(cour, autre, AMEDEE) == {C.TITRE_DONNE, C.CHARGE_REPRISE}


def test_qui_est_marie_retient_ses_noces_et_qui_l_a_marie(depart):
    monde = _preparer(depart)
    chefs = {m: F.gouvernant(monde, m).id for m in (SAVOIE, FRANCE)}
    fille, fils = "personne-fille-savoie", "personne-fils-france"
    _jouer(monde, _proposer())
    _jouer(monde, _repondre(True))
    assert _personne(monde, fille).conjoints == (fils,)
    assert _causes(monde, fille, fils) == {C.NOCES} == _causes(monde, fils, fille)
    assert _causes(monde, fille, chefs[SAVOIE]) == {C.MARIAGE_ARRANGE} == _causes(monde, fils, chefs[FRANCE])


def test_un_petit_parti_est_une_mesalliance(depart):
    monde = _preparer(depart)
    gouvernant, fils = F.gouvernant(monde, SAVOIE).id, "personne-fils-savoie"
    petit = M.petits_partis(M.Examen(monde), SAVOIE, _personne(monde, fils))[0]
    _jouer(monde, _proposer(fils, petit.id))
    epouse, = _personne(monde, fils).conjoints
    assert _causes(monde, fils, epouse) == {C.NOCES} == _causes(monde, epouse, fils)
    assert _causes(monde, fils, gouvernant) == {C.MESALLIANCE}
    assert set(monde.cour.souvenirs[epouse]) == {fils}


def test_qui_gouverne_ne_se_reproche_pas_son_propre_mariage(depart):
    monde = _preparer(depart)
    gouvernant = F.gouvernant(monde, FRANCE).id
    _changer(monde, gouvernant, conjoints=(), sexe=F.HOMME)
    fille = "personne-fille-savoie"
    M.conclure(M.Examen(monde), _personne(monde, gouvernant), _personne(monde, fille), None)
    assert set(monde.cour.souvenirs[gouvernant]) == {fille} and _causes(monde, gouvernant, fille) == {C.NOCES}


@pytest.mark.parametrize("mort", [False, True])
def test_un_enfant_rapproche_ses_parents_quand_le_pere_vit(monde, sains, calme, mort):
    _changer(monde, MARIE, terme=1, pere_attendu=AMEDEE)
    if mort:
        V.mourir(monde, AMEDEE, "fievre")
    _mois(monde, SAVOIE)
    assert monde.famille.nes >= 1
    voulu = set() if mort else {C.NAISSANCE}
    assert _causes(monde, MARIE, AMEDEE) == voulu == _causes(monde, AMEDEE, MARIE)


def test_une_terre_recue_se_doit_a_qui_gouvernait(cour):
    cadet = _homme(cour, "cadet", 20, SAVOIE, pere=AMEDEE)
    terre = H.terres_possibles(cour, SAVOIE)[0]
    assert H.apanager(cour, SAVOIE, cadet, terre.cell_id)
    assert _causes(cour, cadet, AMEDEE) == {C.TERRE_DONNEE}


def test_un_silence_paye_se_doit_a_qui_gouverne(cour):
    frere = _homme(cour, "frere", 25, SAVOIE, pere=_personne(cour, AMEDEE).pere)
    cour.monnaie.tresors[SAVOIE] = 100_000.0
    cour.famille.contestations[SAVOIE] = {"pretendant": frere, "depuis": cour.ticks_ecoules}
    H.trancher(cour, SAVOIE, H.SILENCE)
    assert _causes(cour, frere, AMEDEE) == {C.SILENCE_PAYE}


# ---------- Les promesses ----------

def _promettre(monde, personne, quoi, maison=SAVOIE):
    _jouer(monde, {"type": G.PROMETTRE, "maison": maison, "personne": personne, "quoi": quoi})


def test_une_charge_promise_et_donnee_est_tenue(cour, calme):
    un = _homme(cour, "un", 30, SAVOIE)
    _promettre(cour, un, C.UNE_CHARGE)
    assert cour.cour.promesses == {un: {"de": AMEDEE, "maison": SAVOIE, "quoi": C.UNE_CHARGE, "depuis": 30}}
    assert _lu(cour, un, AMEDEE)[C.PROMESSE] == 15
    C.un_mois(cour, SAVOIE)
    assert un in cour.cour.promesses
    CS.nommer(cour, SAVOIE, TRESORIER, un)
    C.un_mois(cour, SAVOIE)
    assert cour.cour.promesses == {} and _causes(cour, un, AMEDEE) == {C.TITRE_DONNE, C.PROMESSE_TENUE}


def test_un_mariage_promis_et_fait_est_tenu(cour, calme):
    fille = _femme(cour, "fille", 20, SAVOIE)
    _promettre(cour, fille, C.UN_MARIAGE)
    _epouser(cour, fille, _homme(cour, "gendre", 25, FRANCE))
    # Partie au loin, elle a ce qu'on lui a promis.
    _changer(cour, fille, maison=FRANCE)
    C.un_mois(cour, SAVOIE)
    assert cour.cour.promesses == {} and _causes(cour, fille, AMEDEE) == {C.PROMESSE_TENUE}


def test_une_promesse_oubliee_ne_se_pardonne_pas(cour, calme):
    un = _homme(cour, "un", 30, SAVOIE)
    _promettre(cour, un, C.UNE_CHARGE)
    delai = C.charger_regles().promesse["jours"]
    cour.ticks_ecoules = 30 + delai - 1
    C.un_mois(cour, SAVOIE)
    assert un in cour.cour.promesses
    cour.ticks_ecoules += 1
    C.un_mois(cour, SAVOIE)
    assert cour.cour.promesses == {} and _causes(cour, un, AMEDEE) == {C.PROMESSE_ROMPUE}
    assert _lu(cour, un, AMEDEE)[C.PROMESSE_ROMPUE] == -40


def test_une_promesse_tombe_avec_qui_l_a_faite(cour, calme):
    un = _homme(cour, "un", 30, SAVOIE)
    _promettre(cour, un, C.UNE_CHARGE)
    autre = _homme(cour, "successeur", 45, SAVOIE)
    cour.chefs = {**cour.chefs, SAVOIE: {"personnage": autre, "lacune": None}}
    cour.ticks_ecoules += 1000
    C.un_mois(cour, SAVOIE)
    assert cour.cour.promesses == {}
    assert _causes(cour, un, AMEDEE) == set() and _causes(cour, un, autre) == set()


# ---------- Les rencontres ----------

@pytest.mark.parametrize("chance, cause, points", [(1, C.ENTENTE, 15), (0, C.QUERELLE, -20)])
def test_une_rencontre_va_dans_les_deux_sens(seuls, regler, chance, cause, points):
    un, autre = _homme(seuls, "un"), _femme(seuls, "autre")
    regler(("rencontres", "par_mois"), 1)
    regler(("rencontres", "au_moins"), chance)
    regler(("rencontres", "au_plus"), chance)
    C.un_mois(seuls, SANS_CHEF)
    ici, = seuls.cour.souvenirs[un][autre]
    la, = seuls.cour.souvenirs[autre][un]
    assert ici == la and (ici.cause, ici.points) == (cause, points)
    assert ici.scene in C.charger_regles().rencontres["scenes"][cause]
    assert _nom(seuls, un, autre, cause, SANS_CHEF) == ici.scene


def test_ni_rencontre_seul_ni_sans_la_chance(seuls, regler):
    regler(("rencontres", "par_mois"), 1)
    _homme(seuls, "un")
    C.un_mois(seuls, SANS_CHEF)
    assert seuls.cour.souvenirs == {}
    _homme(seuls, "autre")
    regler(("rencontres", "par_mois"), 0)
    C.un_mois(seuls, SANS_CHEF)
    assert seuls.cour.souvenirs == {}


def test_ce_qu_on_pense_deja_pese_sur_la_rencontre(seuls, regler):
    un, autre = _homme(seuls, "un"), _homme(seuls, "autre")
    regler(("rencontres", "par_mois"), 1)
    regler(("rencontres", "entente"), 0.5)
    regler(("rencontres", "par_point"), 1)
    regler(("rencontres", "au_moins"), 0)
    regler(("rencontres", "au_plus"), 1)
    for points, cause in ((30, C.ENTENTE), (-30, C.QUERELLE)):
        essai = copy.deepcopy(seuls)
        for de, vers in ((un, autre), (autre, un)):
            essai.cour.souvenirs.setdefault(de, {})[vers] = (C.Souvenir(C.DON, points, 30, 30 + AN),)
        C.un_mois(essai, SANS_CHEF)
        assert _causes(essai, un, autre) == {C.DON, cause}


# ---------- Les liens ----------

@pytest.mark.parametrize("sorte, points, retour, fin", [
    (C.AMITIE, 45, 44, 19), (C.AMOUR, 50, 49, 14), (C.RIVALITE, -35, -34, -9)])
def test_un_lien_nait_des_deux_cotes_et_finit(seuls, calme, sorte, points, retour, fin):
    un = _homme(seuls, "un")
    autre = _femme(seuls, "autre") if sorte == C.AMOUR else _homme(seuls, "autre")
    _s_estimer(seuls, un, autre, points, retour)
    C.un_mois(seuls, SANS_CHEF)
    assert _liens(seuls) == {}
    _s_estimer(seuls, un, autre, points)
    C.un_mois(seuls, SANS_CHEF)
    assert _liens(seuls) == {_paire(un, autre): sorte} and seuls.cour.liens[_paire(un, autre)]["depuis"] == 30
    # Il tient entre les deux seuils, et finit quand l'un passe celui de la fin.
    regle = C.charger_regles().liens[sorte]
    _s_estimer(seuls, un, autre, points, regle["fin"])
    C.un_mois(seuls, SANS_CHEF)
    assert _liens(seuls) == {_paire(un, autre): sorte}
    _s_estimer(seuls, un, autre, points, fin)
    C.un_mois(seuls, SANS_CHEF)
    assert _liens(seuls) == {}


def test_une_paire_qui_perd_son_lien_attend_le_mois_suivant(seuls, calme):
    un, autre = _homme(seuls, "un"), _homme(seuls, "autre")
    _s_estimer(seuls, un, autre, -40)
    C.un_mois(seuls, SANS_CHEF)
    _s_estimer(seuls, un, autre, 60)
    C.un_mois(seuls, SANS_CHEF)
    assert _liens(seuls) == {}
    C.un_mois(seuls, SANS_CHEF)
    assert _liens(seuls) == {_paire(un, autre): C.AMITIE}


def test_l_amour_est_d_un_homme_et_d_une_femme_epoux_ou_sans_proche_parente(seuls, calme):
    aieul = _homme(seuls, "aieul", 80)
    pere, oncle = _homme(seuls, "pere", 55, pere=aieul), _homme(seuls, "oncle", 53, pere=aieul)
    frere, soeur = _homme(seuls, "frere", pere=pere), _femme(seuls, "soeur", pere=pere)
    cousine, etrangere = _femme(seuls, "cousine", pere=oncle), _femme(seuls, "etrangere")
    epoux, epouse = _homme(seuls, "epoux", pere=pere), _femme(seuls, "epouse", pere=pere)
    _epouser(seuls, epoux, epouse)
    paires = [(frere, soeur), (frere, cousine), (frere, etrangere), (epoux, epouse)]
    for un, autre in paires:
        _s_estimer(seuls, un, autre, 60 - C.Lecture(seuls, SANS_CHEF).opinion(un, autre))
    C.un_mois(seuls, SANS_CHEF)
    lus = _liens(seuls)
    assert [lus.get(_paire(*p)) for p in paires] == [C.AMITIE, C.AMITIE, C.AMOUR, C.AMOUR]


def test_un_amour_hors_mariage_blesse_les_epoux(seuls, calme):
    amant, amante = _homme(seuls, "amant"), _femme(seuls, "amante")
    femme, mari = _femme(seuls, "femme"), _homme(seuls, "mari")
    _epouser(seuls, amant, femme)
    _epouser(seuls, mari, amante)
    _s_estimer(seuls, amant, amante, 60)
    C.un_mois(seuls, SANS_CHEF)
    assert _liens(seuls)[_paire(amant, amante)] == C.AMOUR
    for trompe in (femme, mari):
        assert _causes(seuls, trompe, amant) >= {C.INFIDELITE} and _causes(seuls, trompe, amante) >= {C.INFIDELITE}
    # Les amants ne se le reprochent pas.
    assert C.INFIDELITE not in _causes(seuls, amant, amante)


def test_chaque_lien_qui_nait_se_raconte(seuls, calme):
    amis = _femme(seuls, "alix"), _femme(seuls, "berthe")
    rivaux = _homme(seuls, "conon"), _homme(seuls, "durand")
    amants = _homme(seuls, "eudes"), _femme(seuls, "flore")
    _s_estimer(seuls, *amis, 60)
    _s_estimer(seuls, *rivaux, -60)
    _s_estimer(seuls, *amants, 60)
    C.un_mois(seuls, SANS_CHEF)
    faits = [f for f in seuls.famille.chronique if f["maison"] == SANS_CHEF]
    assert sorted(S.dire_le_fait(seuls.famille, f) for f in faits) == [
        "Alix et Berthe deviennent amies.", "Conon et Durand ne se pardonnent plus rien.", "Eudes et Flore s'aiment."]
    # Un petit seigneur sorti du monde garde son nom.
    del seuls.famille.personnes[rivaux[0]]
    assert "Conon et Durand ne se pardonnent plus rien." in [S.dire_le_fait(seuls.famille, f) for f in faits]


def test_un_lien_finit_quand_l_un_part_au_loin_ou_meurt(seuls, calme):
    un, autre = _homme(seuls, "un"), _femme(seuls, "autre")
    _s_estimer(seuls, un, autre, 60)
    C.un_mois(seuls, SANS_CHEF)
    assert _liens(seuls)
    loin, mort = copy.deepcopy(seuls), copy.deepcopy(seuls)
    _changer(loin, autre, maison=FRANCE)
    C.un_mois(loin, SANS_CHEF)
    assert _liens(loin) == {}
    V.mourir(mort, autre, "fievre")
    C.un_mois(mort, SANS_CHEF)
    assert _liens(mort) == {} and mort.cour.souvenirs.get(un, {}).get(autre) is None


def test_le_lien_d_un_conseiller_vassal_survit_au_mois_de_sa_maison(cour, calme):
    vassal = next(F.chef_de(cour, m.id) for m in V.vassaux_directs(cour, SAVOIE) if F.chef_de(cour, m.id) is not None)
    _changer(cour, vassal.id, naissance=cour.ticks_ecoules - 40 * AN, traits=())
    ami = _homme(cour, "ami", 30, SAVOIE)
    cour.famille.conseils[SAVOIE] = {TRESORIER: {"personne": vassal.id, "depuis": 0}}
    cour.cour.liens[_paire(vassal.id, ami)] = {"sorte": C.AMITIE, "depuis": 0}
    _s_estimer(cour, vassal.id, ami, 60)
    C.un_mois(cour, vassal.maison)
    C.un_mois(cour, SAVOIE)
    assert _liens(cour).get(_paire(vassal.id, ami)) == C.AMITIE
    cour.famille.conseils[SAVOIE] = {}
    C.un_mois(cour, vassal.maison)
    assert _paire(vassal.id, ami) not in _liens(cour)


# ---------- Les époux ----------

def test_les_epoux_qui_s_aiment_ont_plus_d_enfants_ceux_qui_se_detestent_moins(monde, sains, monkeypatch):
    sains(("naissances", "par_mois"), [0.5] * len(F.regles_de_la_famille()["naissances"]["jusqu_a"]))
    monde.ticks_ecoules = 4 * AN
    for identifiant in (AMEDEE, MARIE):
        _changer(monde, identifiant, traits=())
    tirage = {}
    monkeypatch.setattr(V, "_tirage", lambda monde, *cles: tirage["valeur"])

    def concoit(essai, valeur) -> bool:
        essai, tirage["valeur"] = copy.deepcopy(essai), valeur
        V._concevoir(essai, _personne(essai, MARIE), F.regles_de_la_famille())
        return _personne(essai, MARIE).terme is not None

    def facteur(essai):
        return C.facteur_des_epoux(essai, _personne(essai, MARIE), _personne(essai, AMEDEE))

    assert facteur(monde) == 1 and concoit(monde, 0.49) and not concoit(monde, 0.51)
    aimants = copy.deepcopy(monde)
    aimants.cour.liens[_paire(AMEDEE, MARIE)] = {"sorte": C.AMOUR, "depuis": 0}
    assert facteur(aimants) == 1.3 and concoit(aimants, 0.64) and not concoit(aimants, 0.66)
    brouilles = copy.deepcopy(monde)
    avant = C.Lecture(brouilles, SAVOIE).opinion(MARIE, AMEDEE)
    _penser(brouilles, MARIE, AMEDEE, -20 - avant)
    assert facteur(brouilles) == 0.4 and concoit(brouilles, 0.19) and not concoit(brouilles, 0.21)
    _penser(brouilles, MARIE, AMEDEE, -19 - avant)
    assert facteur(brouilles) == 1


# ---------- Les gestes ----------

def _don(personne, maison=SAVOIE):
    return {"type": G.FAIRE_UN_DON, "maison": maison, "personne": personne}


def _promesse(personne, quoi=C.UNE_CHARGE, maison=SAVOIE):
    return {"type": G.PROMETTRE, "maison": maison, "personne": personne, "quoi": quoi}


def _refus(monde, intention) -> str:
    avant = list(monde.intentions_en_attente)
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, intention)
    assert monde.intentions_en_attente == avant
    return str(refus.value)


def _riche(monde, maison=SAVOIE, recettes=1000.0, tresor=10_000.0):
    monde.monnaie.tresors[maison] = tresor
    monde.monnaie.comptes[maison] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: recettes}}


def test_un_don_deplace_ses_florins_du_tresor_a_la_bourse_du_siege(cour):
    un = _homme(cour, "un", 30, SAVOIE)
    cour.ticks_ecoules = c.FENETRE_FLUX_TICKS
    _riche(cour)
    prix = G.prix_d_un_don(cour, SAVOIE)
    assert prix == -(-GA.recettes_du_mois(cour, SAVOIE) // 10) and prix > 20
    siege = next(m for m in cour.maisons if m.id == SAVOIE)
    bourse, pieces = cour.monnaie.bourses[siege.cell_id][siege.rang], MO.total(cour.monnaie)
    I.recevoir_intention(cour, _don(un))
    assert I.pieces_libres(cour, SAVOIE) == 10_000.0 - prix and MO.tresor_de(cour, SAVOIE) == 10_000.0
    engine._appliquer_intentions(cour)
    assert MO.tresor_de(cour, SAVOIE) == 10_000.0 - prix
    assert cour.monnaie.bourses[siege.cell_id][siege.rang] == pytest.approx(bourse + prix)
    assert MO.total(cour.monnaie) == pytest.approx(pieces)
    assert cour.monnaie.comptes[SAVOIE][MO.EN_COURS][MO.DONS] == -prix
    assert _lu(cour, un, AMEDEE)[C.DON] == 25 and cour.cour.dons == {un: cour.ticks_ecoules}


def test_un_don_coute_au_moins_tant(cour, regler):
    regler(("don", "mois_de_recettes"), 0)
    assert G.prix_d_un_don(cour, SAVOIE) == 20


def test_un_geste_que_le_tresor_ne_porte_plus_ne_change_rien(cour):
    un = _homme(cour, "un", 30, SAVOIE)
    _riche(cour)
    I.recevoir_intention(cour, _don(un))
    cour.monnaie.tresors[SAVOIE] = 1.0
    engine._appliquer_intentions(cour)
    assert MO.tresor_de(cour, SAVOIE) == 1.0 and cour.cour.dons == {} and _causes(cour, un, AMEDEE) == set()


def test_chaque_refus_d_un_don_dit_sa_raison(cour, monkeypatch):
    un = _femme(cour, "alix", 30, SAVOIE)
    mort, loin = _homme(cour, "mort", 30, SAVOIE), _homme(cour, "loin", 30, FRANCE)
    _changer(cour, mort, mort=cour.ticks_ecoules)
    _riche(cour)
    assert _refus(cour, _don(un, "grande-9999")) == "maison inconnue ou mal formée : 'grande-9999'"
    assert _refus(cour, _don(un, SANS_CHEF)) == f"maison sans chef : {SANS_CHEF}"
    assert _refus(cour, _don("personne-personne")) == "cette personne n'est pas de votre cour"
    assert _refus(cour, _don(mort)) == "Mort n'est plus de ce monde"
    assert _refus(cour, _don(loin)) == "Loin n'est pas de votre cour"
    assert _refus(cour, _don(AMEDEE)).endswith("gouverne la maison : il ne se fait pas de don à lui-même")
    cour.cour.dons[un] = cour.ticks_ecoules - 359
    assert _refus(cour, _don(un)) == "Alix a déjà reçu un don : pas d'autre avant 1 jour"
    cour.cour.dons[un] = cour.ticks_ecoules - 100
    assert _refus(cour, _don(un)) == "Alix a déjà reçu un don : pas d'autre avant 260 jours"
    del cour.cour.dons[un]
    cour.monnaie.tresors[SAVOIE] = 3.0
    assert _refus(cour, _don(un)) == MO.refus_faute_de_pieces(G.prix_d_un_don(cour, SAVOIE), 3.0)
    cour.monnaie.tresors[SAVOIE] = 10_000.0
    with monkeypatch.context() as ailleurs:
        ailleurs.setattr(MO, "_lieu_de_depense", lambda monde, fiche: None)
        assert _refus(cour, _don(un)) == "votre siège est hors de la carte : aucune pièce ne peut lui être comptée"
    I.recevoir_intention(cour, _don(un))
    assert _refus(cour, _don(un)) == "un don pour Alix est déjà parti"


def test_chaque_refus_d_une_promesse_dit_sa_raison(cour):
    un, alix = _homme(cour, "un", 30, SAVOIE), _femme(cour, "alix", 30, SAVOIE)
    assert _refus(cour, _promesse(un, "une terre")) == "promesse inconnue : charge, mariage attendu, reçu 'une terre'"
    assert _refus(cour, _promesse("personne-personne")) == "cette personne n'est pas de votre cour"
    assert _refus(cour, _promesse(AMEDEE)).endswith("gouverne la maison : il n'a rien à se promettre")
    cour.famille.conseils[SAVOIE] = {TRESORIER: {"personne": un, "depuis": 0}}
    assert _refus(cour, _promesse(un)) == "Un a déjà une charge"
    _epouser(cour, alix, _homme(cour, "gendre", 30, SAVOIE))
    assert _refus(cour, _promesse(alix, C.UN_MARIAGE)) == "Alix est déjà mariée"
    hote = _homme(cour, "hote", 30, SAVOIE)
    _changer(cour, hote, nee=FRANCE)
    assert _refus(cour, _promesse(hote)) == "Hote ne peut pas siéger à votre conseil"
    vassal = next(F.chef_de(cour, m.id) for m in V.vassaux_directs(cour, SAVOIE) if F.chef_de(cour, m.id) is not None)
    _changer(cour, vassal.id, naissance=cour.ticks_ecoules - 40 * AN, conjoints=())
    cour.famille.conseils[SAVOIE][CHANCELIER] = {"personne": vassal.id, "depuis": 0}
    assert _refus(cour, _promesse(vassal.id, C.UN_MARIAGE)) == f"{vassal.nom} n'est pas de la maison"
    autre = _homme(cour, "autre", 30, SAVOIE)
    I.recevoir_intention(cour, _promesse(autre))
    assert _refus(cour, _promesse(autre, C.UN_MARIAGE)) == "votre promesse à Autre est déjà partie"
    engine._appliquer_intentions(cour)
    assert _refus(cour, _promesse(autre, C.UN_MARIAGE)) == "une promesse attend déjà pour Autre"


def test_le_service_ne_laisse_donner_que_la_maison_du_joueur(cour):
    un = _homme(cour, "un", 30, SAVOIE)
    _riche(cour)
    with _service_local() as (serveur, port):
        serveur.world.__dict__.update(copy.deepcopy(cour.__dict__))

        def donner(intention):
            return requete_service(port, "/intention", "POST", json.dumps(intention).encode())

        for intention in (_don(un), _promesse(un)):
            statut, refus, _ = donner(intention)
            assert statut >= 400 and "départ non appliqué" in refus["erreur"]
        serveur.world.maison_du_joueur = SAVOIE
        statut, refus, _ = donner(_don(un, FRANCE))
        assert statut >= 400 and "maison interdite" in refus["erreur"]
        statut, _lu_, _ = donner(_don(un))
        assert statut < 300 and any(isinstance(g, G.FaireUnDon) for g in serveur.world.intentions_en_attente)


# ---------- L'IA ----------

def _gronde(cour, traits=()):
    """Un fils sans charge qui en veut à son père, au jour du mois de la Savoie ; le conseil est vide."""
    jour = zlib.crc32(SAVOIE.encode("utf-8")) % c.FENETRE_FLUX_TICKS
    cour.ticks_ecoules = c.FENETRE_FLUX_TICKS + jour
    fils = _homme(cour, "fils", 25, SAVOIE, pere=AMEDEE)
    _changer(cour, AMEDEE, naissance=cour.ticks_ecoules - 45 * AN, traits=traits)
    _penser(cour, fils, AMEDEE, -60)
    _riche(cour)
    return fils


def _envers_la_cour(monde, joueur=None) -> list:
    return [g for g in IAF.decider(monde, [], joueur, True)
            if g["intention"]["maison"] == SAVOIE and g["intention"]["type"] in G.CHAMPS]


def test_l_ia_donne_a_qui_gronde_par_le_meme_chemin(cour):
    fils = _gronde(cour)
    geste, = _envers_la_cour(cour)
    assert geste["intention"] == _don(fils)
    assert geste["raison"]["regle"] == "un_don_a_qui_gronde" and geste["raison"]["opinion"] <= -10
    I.recevoir_intention(cour, geste["intention"])
    engine._appliquer_intentions(cour)
    assert _causes(cour, fils, AMEDEE) >= {C.DON}
    # Donner aux siens n'est pas agir pour son pays.
    releve = [{"tick": cour.ticks_ecoules, **geste}]
    assert IA.maisons_actives_30j(cour.ticks_ecoules + 1, releve) == 0
    # Jamais pour la maison du joueur.
    assert _envers_la_cour(cour, SAVOIE) == []


def test_l_ia_promet_quand_elle_ne_peut_pas_donner(cour):
    fils = _gronde(cour)
    cour.monnaie.tresors[SAVOIE] = 4 * G.prix_d_un_don(cour, SAVOIE)
    geste, = _envers_la_cour(cour)
    assert geste["intention"] == _promesse(fils) and geste["raison"]["regle"] == "une_promesse_a_qui_gronde"
    _conseil_complet(cour)
    geste, = _envers_la_cour(cour)
    assert geste["intention"] == _promesse(fils, C.UN_MARIAGE)
    cour.cour.promesses[fils] = {"de": AMEDEE, "maison": SAVOIE, "quoi": C.UN_MARIAGE, "depuis": 0}
    assert _envers_la_cour(cour) == []


@pytest.mark.parametrize("trait", ["cassant", "ambitieux"])
def test_un_chef_qui_neglige_sa_cour_ne_fait_rien(cour, trait):
    _gronde(cour, (trait,))
    assert _envers_la_cour(cour) == []


def test_l_ambitieux_passe_le_premier(cour):
    _gronde(cour)
    ambitieux = _homme(cour, "cadet", 20, SAVOIE, pere=AMEDEE)
    _changer(cour, ambitieux, traits=("ambitieux",))
    _penser(cour, ambitieux, AMEDEE, -30)
    geste, = _envers_la_cour(cour)
    assert geste["intention"]["personne"] == ambitieux


def test_l_ia_tient_sa_promesse_d_une_charge(cour):
    _riche(cour)
    fort = _homme(cour, "fort", 30, SAVOIE, talents=(9.0, 9.0, 9.0))
    faible = _homme(cour, "faible", 30, SAVOIE, talents=(2.0, 2.0, 2.0))
    geste, _raison = IAF._nomination(cour, SAVOIE, False)
    assert geste["personne"] != faible
    cour.cour.promesses[faible] = {"de": AMEDEE, "maison": SAVOIE, "quoi": C.UNE_CHARGE, "depuis": 0}
    geste, _raison = IAF._nomination(cour, SAVOIE, False)
    assert geste["personne"] == faible != fort


# ---------- La partie, la graine, le monde ----------

def _vivre(monde, de, a):
    for tick in range(de, a):
        monde.ticks_ecoules = tick
        V.avancer(monde)


def test_la_meme_graine_la_meme_cour(depart, regler):
    regler(("rencontres", "par_mois"), 1)

    def vivre(graine):
        monde = copy.deepcopy(depart)
        if graine is not None:
            monde.graine_de_la_famille = graine
        _vivre(monde, 1, AN)
        return monde.cour.en_document()

    premiere = vivre(None)
    assert premiere["souvenirs"] and premiere == vivre(None) != vivre(1)


def test_la_partie_sauvee_rend_la_meme_cour(depart, regler):
    regler(("rencontres", "par_mois"), 1)
    monde = copy.deepcopy(depart)
    assert "cour" not in monde.to_dict()
    _vivre(monde, 1, AN)
    assert monde.to_dict()["cour"] == monde.cour.en_document()
    octets = SV.emballer(SV.capturer(monde, {}), {})
    relu, _service = SV.relire(octets, socle=depart)
    assert relu.cour == monde.cour
    for essai in (monde, relu):
        _vivre(essai, AN, 2 * AN)
    assert relu.cour.en_document() == monde.cour.en_document()


def test_le_monde_ne_change_pas_parce_qu_on_s_aime(depart, regler):
    regler(("rencontres", "par_mois"), 1)
    avec, sans = copy.deepcopy(depart), copy.deepcopy(depart)
    sans.cour = None
    hasards = random.Random(0), random.Random(0)
    for numero in range(c.FENETRE_FLUX_TICKS + 10):
        for monde, hasard in zip((avec, sans), hasards):
            V.avancer(monde)
            engine.tick(monde, hasard, numero)
    assert avec.cour.souvenirs
    ici, la = avec.to_dict(), sans.to_dict()
    assert ici["cells"] == la["cells"] and ici.get("greniers") == la.get("greniers")


# ---------- Les données ----------

def _document():
    with open(C._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("regles", "borne"), "cent", "regles.borne"),
    (("regles", "rangs_qui_attendent"), 1.5, "regles.rangs_qui_attendent"),
    (("regles", "inconnu"), 1, "regles"),
    (("etats", "enfant", "points"), float("nan"), "etats.enfant.points"),
    (("etats", "enfant", "noms"), {"h": "Son fils"}, "etats.enfant.noms"),
    (("etats", "ami"), {}, "etats"),
    (("caracteres", "ruse"), 3, "caracteres"),
    (("souvenirs", "don", "annees"), 0, "souvenirs.don.annees"),
    (("souvenirs", "don", "borne"), -1, "souvenirs.don.borne"),
    (("souvenirs", "don", "nom"), " ", "souvenirs.don.nom"),
    (("rencontres", "par_mois"), 2, "rencontres.par_mois"),
    (("rencontres", "au_moins"), 0.95, "rencontres.au_moins"),
    (("rencontres", "traits", "ruse"), 0.1, "rencontres.traits"),
    (("rencontres", "scenes", "entente"), [], "rencontres.scenes.entente"),
    (("liens", "amitie", "fin"), 50, "liens.amitie.fin"),
    (("liens", "rivalite", "fin"), -40, "liens.rivalite.fin"),
    (("epoux", "fecondite_aime"), -1, "epoux.fecondite_aime"),
    (("don", "jours_entre"), 0, "don.jours_entre"),
    (("promesse", "quoi", "terre"), "Une terre", "promesse.quoi"),
    (("ia", "neglige"), ["ruse"], "ia.neglige"),
    (("ia", "amer"), "beaucoup", "ia.amer"),
])
def test_des_regles_mal_formees_sont_refusees(chemin, valeur, motif):
    document = _document()
    C.lire_regles(copy.deepcopy(document))
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(C.CourInvalide, match=motif):
        C.lire_regles(document)
    sans = _document()
    del sans[chemin[0]]
    with pytest.raises(C.CourInvalide, match="cour"):
        C.lire_regles(sans)


# ---------- Tenir parole, et ce qui survit à un petit seigneur ----------

def test_l_ia_marie_d_abord_a_qui_elle_l_a_promis(cour):
    _riche(cour)
    pere = _personne(cour, AMEDEE).pere
    # Le frère, premier héritier, passe d'ordinaire avant les sœurs.
    _homme(cour, "frere", 30, SAVOIE, pere=pere)
    soeur = _femme(cour, "cadette", 20, SAVOIE, pere=pere)
    examen = M.Examen(cour)
    assert IAF._a_marier(examen, SAVOIE)[0].id != soeur and soeur in [p.id for p in IAF._a_marier(examen, SAVOIE)]
    cour.cour.promesses[soeur] = {"de": AMEDEE, "maison": SAVOIE, "quoi": C.UN_MARIAGE, "depuis": 0}
    assert IAF._a_marier(M.Examen(cour), SAVOIE)[0].id == soeur
    # Une charge promise ne presse aucun mariage, et qui ne peut se marier ne passe pas devant.
    cour.cour.promesses[soeur]["quoi"] = C.UNE_CHARGE
    assert IAF._a_marier(M.Examen(cour), SAVOIE)[0].id != soeur
    cour.cour.promesses[soeur]["quoi"] = C.UN_MARIAGE
    _epouser(cour, soeur, _homme(cour, "gendre", 25, FRANCE))
    assert soeur not in [p.id for p in IAF._a_marier(M.Examen(cour), SAVOIE)]


def _petit_vassal(monde):
    """Un seigneur de village de la Savoie, que rien ne suit et que le monde ne nomme nulle part ailleurs."""
    libres = H._maisons_libres(monde, SAVOIE)
    assert libres
    return libres[0].id, F.chef_de(monde, libres[0].id).id


def test_un_lien_ne_retient_pas_un_petit_seigneur(cour):
    maison, seigneur = _petit_vassal(cour)
    V._noter(cour.famille, 30, C.AMITIE, SAVOIE, seigneur, AMEDEE, noms=["Untel", "Amédée"])
    assert maison in [m.id for m in H._maisons_libres(cour, SAVOIE)]
    # Un autre fait le retient toujours.
    V._noter(cour.famille, 30, V.MAJORITE, SAVOIE, seigneur)
    assert maison not in [m.id for m in H._maisons_libres(cour, SAVOIE)]


def test_un_conseiller_parti_puis_mort_garde_son_nom(cour, calme):
    maison, seigneur = _petit_vassal(cour)
    nom = _personne(cour, seigneur).nom
    _changer(cour, seigneur, naissance=cour.ticks_ecoules - 40 * AN)
    cour.famille.conseils[SAVOIE] = {TRESORIER: {"personne": seigneur, "depuis": 0}}
    cour.monnaie.tresors[SAVOIE] = 0.0
    GA.payer_les_conseils(cour, cour.monnaie, {})
    fait = next(f for f in cour.famille.chronique if f["sorte"] == GA.DEPART)
    V.mourir(cour, seigneur, "fievre")
    assert seigneur not in cour.famille.personnes and F.chef_de(cour, maison).id != seigneur
    assert S.dire_le_fait(cour.famille, fait) == f"{nom} quitte le conseil : ses gages ne sont plus payés."
