"""La vie des personnes (`sim/famille_vie.py`, `gestes_de_la_famille.py`, `famille_ia.py`).

- On tombe malade, on meurt de son mal au rythme de la table, on naît, on est élevé ; un chef mort a son successeur.
- La vie des familles ne change rien à la récolte, rend la même suite pour la même graine et ne compte un jour qu'une fois.
- Confier un enfant est une intention, du joueur comme de l'IA ; chaque refus dit sa raison.
"""
import copy
import json
import random
import zlib
from dataclasses import replace
from types import SimpleNamespace

import pytest

import sim.constants as c
from sim import complot as K, cour as C, engine, famille as F, famille_ia as IAF, famille_servie as S, famille_vie as V, ia as IA
from sim import gestes_de_la_famille as G, intentions as I, jauges as J, sauvegarde as SV
from sim.flux import JourDeFlux
from sim.gestes_de_la_cour import CHAMPS as GESTES_DE_LA_COUR
from sim.maisons_servies import avec_les_sources, document_de_maison, matiere_des_maisons
from sim.noms import noms_depuis_monde
from sim.pays_servis import sources_des_pays
from sim.peste import Foyer
from sim.places import places_du_monde
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.world import World

SAVOIE, FRANCE, ROME, PLAUSIBLE_SEIGNEUR, SANS_CHEF = "grande-12", "grande-3", "institution-17", "plausible-10434-0", "grande-21"
AMEDEE, BONNE, MARIE, JEANNE = ("personne-grande-12", "personne-bonne-savoie", "personne-marie-bourgogne",
                                "personne-jeanne-savoie")
AGE_AU_PLUS = 110
VINGT_ANS = 20 * c.CALENDAR_DAYS_PER_YEAR
CONFIER = G.CONFIER_L_EDUCATION


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


@pytest.fixture
def forcer(monkeypatch):
    """Remplace des valeurs des règles de la famille : `forcer(("vie", "part_des_couches"), 1)`."""
    regles = F.charger_regles()
    monkeypatch.setattr(F, "regles_de_la_famille", lambda: regles)

    def forcer(chemin, valeur):
        # Une table neuve à chaque fois : la vie garde ses chances pour les règles qu'elle a lues.
        neuves = copy.deepcopy(regles)
        table = neuves
        for cle in chemin[:-1]:
            table = table[cle]
        table[chemin[-1]] = valeur
        regles.clear()
        regles.update(neuves)
        V._DERNIERES_CHANCES.clear()

    yield forcer
    V._DERNIERES_CHANCES.clear()


@pytest.fixture
def sains(forcer):
    """Personne ne tombe malade ni n'accouche d'un mort-né : une épreuve n'attend que ce qu'elle provoque."""
    forcer(("vie", "meurent_par_an"), [0] * len(F.regles_de_la_famille()["vie"]["jusqu_a"]))
    forcer(("naissances", "mort_nes"), 0)
    forcer(("vie", "part_des_couches"), 0)
    return forcer


def _changer(monde, identifiant, **champs):
    F.ecrire(monde.famille, replace(monde.famille.personnes[identifiant], **champs))


def _personne(monde, identifiant):
    return monde.famille.personnes[identifiant]


def _mois(monde, maison, fois=1):
    """Porte le monde au jour du mois de la maison, `fois` de suite, et y joue la vie du jour."""
    jour = zlib.crc32(maison.encode("utf-8")) % c.FENETRE_FLUX_TICKS
    for _ in range(fois):
        tick = monde.ticks_ecoules + 1
        monde.ticks_ecoules = tick + (jour - tick) % c.FENETRE_FLUX_TICKS
        V.avancer(monde)


def _ne(monde, identifiant, age, maison=SAVOIE, sexe=F.HOMME, talents=(5.0, 5.0, 5.0), pere=None, mere=None, prenom="Louis",
        nom=None):
    """Une personne de plus dans la maison, de cet âge au tick courant."""
    naissance = monde.ticks_ecoules - age * c.CALENDAR_DAYS_PER_YEAR
    F.ecrire(monde.famille, F.Personne(identifiant, prenom, nom or f"{prenom} de Savoie", maison, maison, sexe, naissance,
                                       "jour", pere, mere, (), V.DU_JEU, (), talents))
    return monde.famille.personnes[identifiant]


def _conseil_complet(monde, maison=SAVOIE, sexe=F.FEMME):
    """Trois parents sans talent, sans père ni mère connus, tiennent le conseil : aucune charge n'est à donner, et ils
    n'ajoutent aucun point au pays."""
    monde.famille.conseils[maison] = {
        place: {"personne": _ne(monde, f"personne-parent-{rang}", 30 + rang, maison=maison, sexe=sexe,
                                talents=(0.0, 0.0, 0.0), prenom=prenom, nom=f"{prenom} de Savoie").id, "depuis": 0}
        for rang, (place, prenom) in enumerate(zip(F.regles_de_la_famille()["conseil"], ("Aymon", "Humbert", "Pierre")))}


def _foyer(monde, maison):
    cid = next(m.cell_id for m in monde.maisons if m.id == maison)
    monde.peste = SimpleNamespace(foyers={cid: Foyer(cid, 0, 10 ** 7, 1, 1, None, None)})


# ---------- Le temps, le hasard ----------

def test_le_monde_ne_change_pas_parce_qu_un_enfant_nait(depart, sains):
    avec, sans = copy.deepcopy(depart), copy.deepcopy(depart)
    for monde in (avec, sans):
        _changer(monde, MARIE, terme=1, pere_attendu=AMEDEE)
    hasards = random.Random(0), random.Random(0)
    for numero in range(c.FENETRE_FLUX_TICKS + 1):
        V.avancer(avec)
        engine.tick(avec, hasards[0], numero)
        engine.tick(sans, hasards[1], numero)
    assert avec.famille.nes == 1 and sans.famille.nes == 0
    enfant = _personne(avec, f"personne-{SAVOIE}-n1")
    assert (enfant.pere, enfant.mere, enfant.origine) == (AMEDEE, MARIE, V.DU_JEU)

    def cellules(monde):
        return monde.to_dict()["cells"]

    assert cellules(avec) == cellules(sans)
    # Contre-épreuve : un tirage de plus au générateur du monde se voit dans les cellules.
    hasards[0].random()
    for numero in range(c.FENETRE_FLUX_TICKS + 1, c.FENETRE_FLUX_TICKS + 3):
        engine.tick(avec, hasards[0], numero)
        engine.tick(sans, hasards[1], numero)
    assert cellules(avec) != cellules(sans)


def test_la_meme_graine_la_meme_vie_et_un_jour_ne_compte_qu_une_fois(depart, forcer):
    def vivre(graine):
        monde = copy.deepcopy(depart)
        if graine is not None:
            monde.graine_de_la_famille = graine
        for tick in range(1, 2 * c.CALENDAR_DAYS_PER_YEAR):
            monde.ticks_ecoules = tick
            V.avancer(monde)
        return monde.famille.en_document()

    assert vivre(None) == vivre(None) != vivre(1)
    # Tout le monde tombe malade, tout malade guérit : un jour rejoué se verrait.
    forcer(("vie", "meurent_par_an"), [0] * len(F.regles_de_la_famille()["vie"]["jusqu_a"]))
    monde = copy.deepcopy(depart)
    for mal in F.regles_de_la_famille()["maux"]:
        forcer(("maux", mal, "guerison"), 1)
        forcer(("maux", mal, "mort"), 0)
    _changer(monde, AMEDEE, mal="fievre", mal_depuis=0)
    _mois(monde, SAVOIE)
    assert _personne(monde, AMEDEE).mal is None
    _changer(monde, AMEDEE, mal="fievre", mal_depuis=0)
    V.avancer(monde)
    assert _personne(monde, AMEDEE).mal == "fievre" and monde.famille.jour == monde.ticks_ecoules
    # Contre-épreuve : sans la garde du jour, il guérirait.
    monde.famille.jour = None
    V.avancer(monde)
    assert _personne(monde, AMEDEE).mal is None


def test_rien_au_tick_0_ni_dans_un_monde_sans_famille(monde):
    avant = monde.famille.en_document()
    V.avancer(monde)
    assert monde.famille.en_document() == avant
    vide = World({}, [])
    vide.ticks_ecoules = 30
    V.avancer(vide)
    assert vide.famille is None


def _incoherences(monde) -> list:
    famille, fautes = monde.famille, []
    majorite, conception = F.regles_de_la_famille()["ages"]["majorite"], F.regles_de_la_famille()["naissances"]
    for p in famille.personnes.values():
        for parent in (p.pere, p.mere):
            if parent is not None and not famille.personnes[parent].naissance < p.naissance:
                fautes.append((p.id, "parent", parent))
        if p.origine == V.DU_JEU and p.mere is not None:
            mere = famille.personnes[p.mere]
            age = F.annees_entre(mere.naissance, p.naissance)
            if not conception["des"] <= age <= conception["jusqu_a"][-1] or (mere.mort is not None and mere.mort < p.naissance):
                fautes.append((p.id, "mere", age))
        for conjoint in p.conjoints:
            autre = famille.personnes[conjoint]
            if p.id not in autre.conjoints or autre.mort is not None or p.mort is not None:
                fautes.append((p.id, "conjoint", conjoint))
        if p.mort is None and not 0 <= F.age(p, monde.ticks_ecoules) <= AGE_AU_PLUS:
            fautes.append((p.id, "age", F.age(p, monde.ticks_ecoules)))
        if (p.mort is None) != (p.id in famille.membres.get(p.maison, ())):
            fautes.append((p.id, "membres", p.maison))
        if p.tuteur is not None and famille.personnes[p.tuteur].mort is not None:
            fautes.append((p.id, "tuteur", p.tuteur))
        if p.mort is None and F.age(p, monde.ticks_ecoules) > majorite + 1 and p.tuteur is not None:
            fautes.append((p.id, "majeur sous tuteur", p.tuteur))
    return fautes


@pytest.fixture(scope="module")
def vingt_ans(depart):
    """Vingt ans de familles seules, sans le monde, mariages de l'IA compris ; avec eux, ceux qui sont morts et les
    successions, toutes maisons, et ceux qui élevaient un enfant à leur mort."""
    monde = copy.deepcopy(depart)
    morts, successions, maitres = [], [], set()
    with pytest.MonkeyPatch.context() as sonde:
        mourir, succeder = V.mourir, V.succeder

        def noter_la_mort(monde, identifiant, cause):
            morts.append((monde.famille.personnes[identifiant].maison, cause))
            if any(p.tuteur == identifiant for p in monde.famille.personnes.values()):
                maitres.add(identifiant)
            mourir(monde, identifiant, cause)

        def noter_la_succession(monde, maison):
            succeder(monde, maison)
            successions.append((maison, monde.famille.regnes[maison]["titre"]))

        sonde.setattr(V, "mourir", noter_la_mort)
        sonde.setattr(V, "succeder", noter_la_succession)
        for tick in range(1, VINGT_ANS + 1):
            monde.ticks_ecoules = tick
            V.avancer(monde)
            for geste in IAF.decider(monde, [], None):
                I.recevoir_intention(monde, geste["intention"])
            for geste in monde.intentions_en_attente:
                geste.appliquer(monde)
            monde.intentions_en_attente.clear()
    return monde, morts, successions, maitres


def test_vingt_ans_de_familles_se_tiennent(vingt_ans, depart):
    monde, morts, successions, maitres = vingt_ans
    famille = monde.famille
    naissances = sum(f["sorte"] == V.NAISSANCE for f in famille.chronique)
    vivants = {m: len(famille.membres.get(m, ())) for m in famille.suivies}
    titres = [titre for _maison, titre in successions]
    print(f"naissances={naissances} morts={len(morts)} successions={len(successions)} "
          f"dont lointaines={titres.count(V.LOINTAIN)} elus={titres.count(V.ELU)} "
          f"vivants des suivies={sum(vivants.values())} (au plus {max(vivants.values())}) "
          f"vivants={sum(map(len, famille.membres.values()))} personnes={len(famille.personnes)}")
    assert naissances > len(famille.suivies) and len(morts) > len(famille.suivies)
    assert len({m for m, titre in successions if m in famille.suivies}) > len(famille.suivies) // 4
    assert {V.LOINTAIN, V.FILS, V.ELU} <= set(titres)
    for maison, lien in monde.chefs.items():
        if lien["personnage"] is not None:
            chef = _personne(monde, lien["personnage"])
            assert chef.mort is None and chef.maison == maison, maison
    assert {m for m, lien in monde.chefs.items() if lien["personnage"]} == {
        m for m, lien in depart.chefs.items() if lien["personnage"]}
    assert max(vivants.values()) < 40 and min(vivants.values()) >= 1
    assert _incoherences(monde) == []
    assert len({p.id for p in famille.personnes.values()}) == len(famille.personnes)
    # Les petits seigneurs ne laissent ni mort dans la table, sauf les maîtres d'un enfant et ceux qu'un mariage a liés
    # à une maison suivie, ni chronique. Une petite maison passée en apanage a vécu
    # comme une maison suivie.
    apanages = {f["chez"] for f in famille.chronique if f["sorte"] == "apanage"}
    petits = {m.id for m in monde.maisons if m.sorte == "plausible"} - apanages
    maries = {i for f in famille.chronique if f["sorte"] == "mariage" for i in f["couple"]}
    assert not [p for p in famille.personnes.values()
                if p.maison in petits and p.mort is not None and p.id not in maries | maitres]
    assert not [f for f in famille.chronique if f["maison"] in petits]
    # Contre-épreuve : un enfant né avant son père se voit.
    faux = copy.deepcopy(monde)
    enfant = next(p for p in faux.famille.personnes.values() if p.origine == V.DU_JEU and p.pere is not None)
    _changer(faux, enfant.pere, naissance=enfant.naissance)
    assert (enfant.id, "parent", enfant.pere) in _incoherences(faux)


def test_la_table_de_mortalite_se_retrouve_dans_les_morts():
    """Des mois tirés en masse : un mort est aussitôt remplacé par un bien portant du même âge."""
    regles, hasard = F.regles_de_la_famille(), random.Random(0)
    tirer = lambda _mot: hasard.random()
    for age in (30, 65):
        mois, morts, mal = 1_200_000, 0, None
        for _ in range(mois):
            meurt, mal = V.mois_de_sante(mal, age, (), tirer, regles)
            if meurt:
                morts, mal = morts + 1, None
        par_an = morts * 12 / mois
        attendue = regles["vie"]["meurent_par_an"][V._tranche(regles["vie"]["jusqu_a"], age)]
        print(f"à {age} ans : {par_an:.4f} mort par an, la table dit {attendue}")
        assert par_an == pytest.approx(attendue, rel=0.15)
    robuste, chetif = (V.chance_de_mal(30, (t,), regles) for t in ("robuste", "chetif"))
    assert robuste < V.chance_de_mal(30, (), regles) < chetif


def test_le_mal_se_choisit_parmi_ceux_de_l_age():
    regles = F.regles_de_la_famille()
    for age in (0, 30, 80):
        tires = {V.tirer_le_mal(age, i / 1000, regles) for i in range(1000)}
        assert tires == {nom for nom, m in regles["maux"].items() if m["poids"] and m["ages"][0] <= age <= m["ages"][1]}


# ---------- La mort et la succession ----------

def _maison_servie(monde, maison):
    matiere = matiere_des_maisons(monde, noms_depuis_monde(monde), places_du_monde(monde))
    return avec_les_sources(document_de_maison(matiere, maison), matiere, sources_des_pays(monde))


def test_amedee_meurt_sans_fils_un_cousin_eloigne_prend_la_savoie(monde):
    monde.ticks_ecoules, monde.maison_du_joueur = 100, SAVOIE
    _changer(monde, JEANNE, tuteur=AMEDEE)
    V.mourir(monde, AMEDEE, "fievre")
    defunt, chef = _personne(monde, AMEDEE), F.chef_de(monde, SAVOIE)
    assert (defunt.mort, defunt.cause, defunt.conjoints) == (100, "fievre", ())
    assert _personne(monde, MARIE).conjoints == () and _personne(monde, JEANNE).tuteur is None
    assert AMEDEE not in monde.famille.membres[SAVOIE]
    assert chef.id != AMEDEE and (chef.sexe, chef.nee, chef.maison, chef.pere) == (F.HOMME, SAVOIE, SAVOIE, None)
    bas, haut = F.regles_de_la_famille()["inconnus"]["age_du_cousin"]
    assert bas <= F.age(chef, 100) <= haut and chef.nom.endswith("de Savoie") and chef.origine == V.DU_JEU
    assert monde.maison_du_joueur == SAVOIE and _incoherences(monde) == []
    lu = S.document_de_la_famille(monde, SAVOIE)
    assert (lu["chef"], lu["regne"]["titre"], lu["regne"]["avant"]) == (chef.id, V.LOINTAIN, AMEDEE)
    assert lu["regne"]["titre_nom"] == "Cousin éloigné" and lu["regne"]["depuis"] == F.date_de(100)
    assert [f["sorte"] for f in lu["chronique"]] == [V.SUCCESSION, V.MORT]
    assert lu["chronique"][1]["dit"] == "Amédée VIII de Savoie meurt : fièvre."
    assert lu["chronique"][0]["dit"] == f"{chef.nom} succède à Amédée VIII de Savoie."
    assert AMEDEE in {p["id"] for p in lu["personnes"]}
    mort = S.document_de_la_personne(monde, AMEDEE)["mort"]
    assert mort == {"date": F.date_de(100), "cause": "fievre", "cause_nom": "Fièvre"}
    # Un mort ne meurt pas deux fois.
    avant = monde.famille.en_document()
    V.mourir(monde, AMEDEE, "peste")
    assert monde.famille.en_document() == avant


def test_le_fils_nomme_amedee_regne_en_amedee_ix(monde):
    monde.maison_du_joueur = SAVOIE
    monde.ticks_ecoules = VINGT_ANS
    fils = _ne(monde, "personne-fils", 20, talents=(9.0, 8.0, 7.0), pere=AMEDEE, mere=MARIE, prenom="Amédée")
    V.mourir(monde, AMEDEE, "bataille")
    chef = F.chef_de(monde, SAVOIE)
    assert (chef.id, chef.nom) == (fils.id, "Amédée IX de Savoie")
    assert monde.famille.regnes[SAVOIE] == {"depuis": VINGT_ANS, "titre": "fils", "avant": AMEDEE}
    assert monde.maison_du_joueur == SAVOIE
    assert S.document_de_la_personne(monde, AMEDEE)["mort"]["cause_nom"] == "Tué à la bataille"
    regles = J.charger_regles()
    assert J.competences(monde, SAVOIE, regles) == F.competences(chef, VINGT_ANS, regles) == {
        "gestion": 9, "diplomatie": 8, "guerre": 7}
    J.mettre_a_jour(monde, regles)
    plume = regles.points["plume"]
    assert monde.jauges[SAVOIE]["plume"] == 9 * plume["par_point_de_competence_par_mois"]
    assert _maison_servie(monde, SAVOIE)["chef"]["nom"] == "Amédée IX de Savoie"
    # Le numéro se retient : le suivant du même prénom prend le dixième.
    autre = _ne(monde, "personne-petit-fils", 1, pere=fils.id, prenom="Amédée")
    V.mourir(monde, fils.id, "flux")
    assert (F.chef_de(monde, SAVOIE).id, F.chef_de(monde, SAVOIE).nom) == (autre.id, "Amédée X de Savoie")


def test_un_heritier_de_1400_porte_son_nom_de_regne_dans_sa_maison(monde):
    V.mourir(monde, "personne-grande-3", "fievre")
    assert F.chef_de(monde, FRANCE).id == "personne-charles"
    servi = _maison_servie(monde, FRANCE)["chef"]
    assert servi["nom"] == "Charles VII de France" and servi["source"] and servi["naissance"]


def test_le_petit_seigneur_a_un_fils_et_l_institution_un_elu(monde):
    monde.ticks_ecoules = 500
    defunt = F.chef_de(monde, PLAUSIBLE_SEIGNEUR)
    V.mourir(monde, defunt.id, "flux")
    fils = F.chef_de(monde, PLAUSIBLE_SEIGNEUR)
    assert fils.nom == f"{fils.prenom}, {defunt.nom.partition(', ')[2]}" and fils.prenom != defunt.prenom
    bas, haut = F.regles_de_la_famille()["inconnus"]["age_du_fils_d_un_petit_seigneur"]
    assert bas <= F.age(fils, 500) <= haut and defunt.id not in monde.famille.personnes
    assert monde.famille.regnes[PLAUSIBLE_SEIGNEUR] == {"depuis": 500, "titre": "fils", "avant": None}
    assert monde.famille.chronique == []
    # S'il élevait l'enfant d'un autre, il reste parmi les morts.
    _ne(monde, "personne-eleve", 8)
    _changer(monde, "personne-eleve", tuteur=fils.id)
    V.mourir(monde, fils.id, "flux")
    assert _personne(monde, fils.id).mort == 500 and _personne(monde, "personne-eleve").tuteur is None
    assert monde.famille.regnes[PLAUSIBLE_SEIGNEUR]["avant"] == fils.id

    pape = F.chef_de(monde, ROME)
    V.mourir(monde, pape.id, "goutte")
    elu = F.chef_de(monde, ROME)
    bas, haut = F.regles_de_la_famille()["inconnus"]["age_de_l_elu"]
    assert elu.nom.endswith(", pape") and bas <= F.age(elu, 500) <= haut
    assert monde.famille.regnes[ROME]["titre"] == V.ELU and _personne(monde, pape.id).mort == 500


def test_le_numero_de_regne():
    assert [V._romain(n) for n in (1, 4, 9, 14, 40)] == ["Ier", "IV", "IX", "XIV", "XL"]
    assert [V._valeur(n) for n in ("Ier", "I", "IV", "IX", "XIV", "XL")] == [1, 1, 4, 9, 14, 40]


# ---------- Les naissances ----------

def test_une_epouse_concoit_tant_que_son_mari_vit(monde, sains):
    sains(("naissances", "par_mois"), [1] * len(F.regles_de_la_famille()["naissances"]["jusqu_a"]))
    monde.ticks_ecoules = 4 * c.CALENDAR_DAYS_PER_YEAR
    veuve = copy.deepcopy(monde)
    _mois(monde, SAVOIE)
    marie = _personne(monde, MARIE)
    assert marie.terme == monde.ticks_ecoules + F.regles_de_la_famille()["naissances"]["jours"]
    assert marie.pere_attendu == AMEDEE
    assert S.document_de_la_personne(monde, MARIE)["enceinte"]
    V.mourir(veuve, AMEDEE, "fievre")
    _mois(veuve, SAVOIE)
    assert _personne(veuve, MARIE).terme is None


@pytest.mark.parametrize("mort_nes, attendu", [(0, V.NAISSANCE), (1, V.MORT_NE)])
def test_l_enfant_posthume(monde, sains, mort_nes, attendu):
    sains(("naissances", "mort_nes"), mort_nes)
    _changer(monde, MARIE, terme=200, pere_attendu=AMEDEE)
    V.mourir(monde, AMEDEE, "fievre")
    monde.ticks_ecoules = 100
    _mois(monde, SAVOIE, 4)
    fait = next(f for f in monde.famille.chronique if f["sorte"] == attendu)
    marie = _personne(monde, MARIE)
    assert (marie.terme, marie.pere_attendu) == (None, None) and fait["tick"] >= 200 and fait["autre"] == MARIE
    if attendu == V.MORT_NE:
        assert fait["personne"] is None and monde.famille.nes == 1  # le cousin qui a pris la maison
        return
    enfant = _personne(monde, fait["personne"])
    assert (enfant.pere, enfant.mere, enfant.maison, enfant.nee) == (AMEDEE, MARIE, SAVOIE, SAVOIE)
    assert enfant.nom == f"{enfant.prenom} de Savoie" and enfant.naissance == fait["tick"] and enfant.tuteur is None
    dit = next(f["dit"] for f in S.document_de_la_famille(monde, SAVOIE)["chronique"] if f["sorte"] == V.NAISSANCE)
    assert dit.startswith("Marie de Bourgogne met au monde un") and enfant.prenom in dit and "personne-" not in dit


def test_un_enfant_ne_porte_jamais_le_prenom_d_un_frere_en_vie(monde, forcer):
    forcer(("naissances", "part_des_prenoms_repris"), 1)
    amedee, marie = _personne(monde, AMEDEE), _personne(monde, MARIE)
    regles = F.regles_de_la_famille()
    # Repris d'un parent ou d'un aïeul : « Amédée » pour un fils d'Amédée.
    assert V._prenom_d_enfant(monde, "x", SAVOIE, F.HOMME, amedee, marie, regles) in {"Amédée", "Philippe"}
    for rang, prenom in enumerate(("Amédée", "Philippe")):
        _ne(monde, f"personne-aine-{rang}", 3, pere=AMEDEE, mere=MARIE, prenom=prenom)
    assert V._prenom_d_enfant(monde, "x", SAVOIE, F.HOMME, amedee, marie, regles) not in {"Amédée", "Philippe"}


def test_la_mere_morte_en_couches(monde, sains):
    sains(("vie", "part_des_couches"), 1)
    sains(("maux", "couches", "mort"), 1)
    sains(("maux", "couches", "guerison"), 0)
    _changer(monde, MARIE, terme=1, pere_attendu=AMEDEE)
    _mois(monde, SAVOIE)
    marie = _personne(monde, MARIE)
    assert marie.mal == "couches" and marie.mort is None
    servie = S.document_de_la_personne(monde, MARIE)
    assert servie["sante"] == {"etat": "malade", "nom": "Fièvre des couches",
                               "dit": F.regles_de_la_famille()["maux"]["couches"]["dit"], "depuis_jours": 0}
    _mois(monde, SAVOIE)
    marie = _personne(monde, MARIE)
    assert (marie.cause, marie.mort) == ("couches", monde.ticks_ecoules) and _personne(monde, AMEDEE).conjoints == ()
    assert "Marie de Bourgogne meurt : fièvre des couches." in [
        f["dit"] for f in S.document_de_la_famille(monde, SAVOIE)["chronique"]]


# ---------- La peste et les maux ----------

def test_la_peste_au_siege_prend_les_siens(monde, sains):
    sains(("vie", "peste_par_mois"), 1)
    sans_peste = copy.deepcopy(monde)
    _changer(monde, AMEDEE, mal="goutte", mal_depuis=0)
    competences = F.competences(_personne(monde, BONNE), 0, J.charger_regles())
    _foyer(monde, SAVOIE)
    for essai in (monde, sans_peste):
        _mois(essai, SAVOIE)
    assert {p.mal for p in F.vivants(monde, SAVOIE)} == {"peste"}
    assert {p.mal for p in F.vivants(sans_peste, SAVOIE)} == {None}
    assert {p.mal for p in F.vivants(monde, FRANCE)} == {None}
    # Le malade ne vaut plus que ce que son mal lui laisse.
    affaiblies = F.competences(_personne(monde, BONNE), 0, J.charger_regles())
    assert sum(affaiblies.values()) < sum(competences.values())


# ---------- L'éducation ----------

def _talents(monde, identifiant):
    return _personne(monde, identifiant).talents


def test_un_enfant_prend_de_qui_l_eleve(monde, sains):
    monde.ticks_ecoules = c.CALENDAR_DAYS_PER_YEAR
    _changer(monde, AMEDEE, talents=(2.0, 2.0, 2.0))
    _ne(monde, "personne-maitre", 40, talents=(10.0, 10.0, 10.0))
    _ne(monde, "personne-enfant", 8, talents=(5.0, 5.0, 5.0), pere=AMEDEE)
    _ne(monde, "personne-petit", 4, talents=(5.0, 5.0, 5.0), pere=AMEDEE)
    confie = copy.deepcopy(monde)
    _changer(confie, "personne-enfant", tuteur="personne-maitre")
    for essai in (monde, confie):
        _mois(essai, SAVOIE, 24)
    part = (1 - F.regles_de_la_famille()["education"]["par_mois"]) ** 24
    assert _talents(confie, "personne-enfant") == pytest.approx([10 - 5 * part] * 3)
    assert all(t < 5 for t in _talents(monde, "personne-enfant"))
    assert _talents(monde, "personne-petit") == (5.0, 5.0, 5.0)


def test_a_la_majorite_le_tuteur_s_efface_et_les_talents_se_lisent(monde, sains):
    monde.ticks_ecoules = c.CALENDAR_DAYS_PER_YEAR
    majorite = F.regles_de_la_famille()["ages"]["majorite"]
    _ne(monde, "personne-enfant", majorite - 1, talents=(9.0, 0.5, 5.0))
    _changer(monde, "personne-enfant", tuteur=AMEDEE, traits=("robuste",))
    _mois(monde, SAVOIE)
    assert _personne(monde, "personne-enfant").traits == ("robuste",)
    _changer(monde, "personne-enfant", talents=(9.0, 0.5, 5.0))
    _mois(monde, SAVOIE, 14)
    enfant = _personne(monde, "personne-enfant")
    assert enfant.tuteur is None and F.age(enfant, monde.ticks_ecoules) == majorite
    assert enfant.traits[-1] == "robuste" and "lettre" in enfant.traits
    # La cour de la maison raconte aussi ses liens et ses complots (`sim.cour`, `sim.complot`), au fil des mêmes mois.
    assert [f["sorte"] for f in monde.famille.chronique if f["sorte"] not in (*C.LIENS, *K.FAITS)] == [V.MAJORITE]


# ---------- Confier un enfant ----------

def _intention(enfant, tuteur, maison=SAVOIE):
    return {"type": CONFIER, "maison": maison, "personne": enfant, "tuteur": tuteur}


def _refus(monde, *arguments, **options) -> str:
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, _intention(*arguments, **options))
    return str(refus.value)


@pytest.fixture
def maisonnee(monde):
    """La Savoie avec un enfant de huit ans d'Amédée, un bon maître chez elle et un autre qui élève déjà trois enfants."""
    monde.ticks_ecoules = c.FENETRE_FLUX_TICKS
    _changer(monde, AMEDEE, talents=(1.0, 1.0, 1.0))
    _ne(monde, "personne-enfant", 8, pere=AMEDEE)
    # Des femmes, sans père ni mère connus : l'IA ne cherche à marier ni l'une ni l'autre avant de confier l'enfant.
    _ne(monde, "personne-maitre", 40, talents=(10.0, 10.0, 10.0), sexe=F.FEMME)
    _ne(monde, "personne-charge", 40, sexe=F.FEMME)
    for rang in range(3):
        _ne(monde, f"personne-autre-{rang}", 7)
        _changer(monde, f"personne-autre-{rang}", tuteur="personne-charge")
    return monde


def test_confier_un_enfant_et_le_reprendre(maisonnee):
    monde = maisonnee
    I.recevoir_intention(monde, _intention("personne-enfant", AMEDEE))
    # Redonné avant le tick, le geste remplace celui qui attend.
    I.recevoir_intention(monde, _intention("personne-enfant", "personne-maitre"))
    assert monde.intentions_en_attente == [G.ConfierLEducation(SAVOIE, "personne-enfant", "personne-maitre")]
    assert _personne(monde, "personne-enfant").tuteur is None
    engine.tick(monde, random.Random(0), monde.ticks_ecoules)
    assert _personne(monde, "personne-enfant").tuteur == "personne-maitre"
    assert "élève déjà" in _refus(monde, "personne-enfant", "personne-maitre")
    I.recevoir_intention(monde, _intention("personne-enfant", None))
    monde.intentions_en_attente.pop().appliquer(monde)
    assert _personne(monde, "personne-enfant").tuteur is None


def test_le_chef_d_un_vassal_direct_est_a_portee(maisonnee):
    vassal = next(m for m in maisonnee.maisons if m.suzerain == SAVOIE)
    chef = F.chef_de(maisonnee, vassal.id)
    I.recevoir_intention(maisonnee, _intention("personne-enfant", chef.id))
    maisonnee.intentions_en_attente.pop().appliquer(maisonnee)
    assert _personne(maisonnee, "personne-enfant").tuteur == chef.id


@pytest.mark.parametrize("enfant, tuteur, maison, raison", [
    ("personne-enfant", "personne-maitre", "maison-x", "maison inconnue"),
    ("personne-enfant", "personne-maitre", SANS_CHEF, "maison sans chef"),
    ("personne-charles", "personne-maitre", SAVOIE, "pas un enfant de la maison"),
    ("personne-inconnue", "personne-maitre", SAVOIE, "pas un enfant de la maison"),
    (AMEDEE, "personne-maitre", SAVOIE, "déjà sa majorité"),
    ("personne-enfant", "personne-inconnue", SAVOIE, "tuteur inconnu"),
    ("personne-enfant", "personne-amedee-vii", SAVOIE, "plus de ce monde"),
    ("personne-enfant", JEANNE, SAVOIE, "lui-même mineur"),
    ("personne-enfant", "personne-grande-3", SAVOIE, "pas à portée"),
    ("personne-enfant", "personne-charge", SAVOIE, "élève déjà 3 enfants"),
    ("personne-enfant", None, SAVOIE, "élevé par les siens"),
])
def test_chaque_refus_dit_sa_raison(maisonnee, enfant, tuteur, maison, raison):
    assert raison in _refus(maisonnee, enfant, tuteur, maison)
    assert maisonnee.intentions_en_attente == []


def test_un_geste_perime_ne_s_applique_pas(maisonnee):
    I.recevoir_intention(maisonnee, _intention("personne-enfant", "personne-maitre"))
    V.mourir(maisonnee, "personne-maitre", "fievre")
    maisonnee.intentions_en_attente.pop().appliquer(maisonnee)
    assert _personne(maisonnee, "personne-enfant").tuteur is None


def test_les_tuteurs_proposes(maisonnee):
    lu = S.document_de_la_famille(maisonnee, SAVOIE)
    proposes = [t["personne"]["id"] for t in lu["tuteurs"]]
    assert proposes[0] == "personne-maitre" and "personne-charge" not in proposes and JEANNE not in proposes
    assert len(proposes) <= F.regles_de_la_famille()["education"]["tuteurs_proposes"]
    assert all(t["refus"] is None and t["eleves"] == 0 for t in lu["tuteurs"][:1])
    sommes = [sum(t["personne"]["competences"].values()) for t in lu["tuteurs"]]
    assert sommes == sorted(sommes, reverse=True)
    for identifiant in proposes:
        assert G.verifier(maisonnee, _intention("personne-enfant", identifiant))[0] is None
    assert S.document_de_la_famille(maisonnee, SANS_CHEF)["tuteurs"] == []


def test_l_ia_confie_l_enfant_par_le_meme_chemin(maisonnee):
    monde = maisonnee
    # Marie et les sœurs d'Amédée ne sont élevées par personne : un maître ne leur sert que s'il dépasse leurs talents.
    for identifiant in (MARIE, BONNE, JEANNE):
        _changer(monde, identifiant, talents=(10.0, 10.0, 10.0))
    # Une charge vide passerait avant l'enfant.
    _conseil_complet(monde)
    jour = zlib.crc32(SAVOIE.encode("utf-8")) % c.FENETRE_FLUX_TICKS
    monde.ticks_ecoules = c.FENETRE_FLUX_TICKS + jour
    # Ses gestes envers sa cour viennent en plus (`test_cour.py`).
    geste, = [g for g in IAF.decider(monde, [], None, True)
              if g["intention"]["maison"] == SAVOIE and g["intention"]["type"] not in GESTES_DE_LA_COUR]
    assert geste["maison"] == {"sorte": "grande maison", "id": SAVOIE}
    assert geste["intention"] == _intention("personne-enfant", "personne-maitre")
    assert geste["raison"]["regle"] == IAF.REGLE_DU_MEILLEUR_MAITRE and geste["raison"]["tuteur"] > geste["raison"]["parent"]
    # La boucle de jeu passe par le même chemin, une fois la fenêtre des flux remplie.
    for tick in range(monde.ticks_ecoules - c.FENETRE_FLUX_TICKS, monde.ticks_ecoules):
        monde.flux.jours[tick] = JourDeFlux(tick)
    releve = []
    IA.jouer_ia(monde, releve)
    du_releve, = [e for e in releve if e["intention"]["type"] == CONFIER and e["intention"]["maison"] == SAVOIE]
    assert "refus" not in du_releve and du_releve["maison"] == {"sorte": "grande maison", "id": 12}
    assert G.ConfierLEducation(SAVOIE, "personne-enfant", "personne-maitre") in monde.intentions_en_attente
    # Confier un enfant n'est pas agir pour son pays.
    assert IA.maisons_actives_30j(monde.ticks_ecoules + 1, [du_releve]) == 0
    assert IA.maisons_actives_30j(monde.ticks_ecoules + 1,
                                  [du_releve | {"intention": {"type": "fixer_part"}}]) == 1
    # Ni la maison du joueur, ni un autre jour, ni avant la fenêtre pleine, ni quand le parent vaut mieux.
    assert not [g for g in IAF.decider(monde, [], SAVOIE, True) if g["intention"]["maison"] == SAVOIE]
    assert IAF.decider(monde, [], None, False) == []
    _changer(monde, AMEDEE, talents=(10.0, 10.0, 10.0))
    monde.intentions_en_attente = []
    _changer(monde, "personne-enfant", tuteur=None)
    assert not [g for g in IAF.decider(monde, [], None, True)
                if g["intention"]["maison"] == SAVOIE and g["intention"]["type"] not in GESTES_DE_LA_COUR]


def test_le_service_ne_laisse_confier_que_les_enfants_du_joueur(maisonnee):
    with _service_local() as (serveur, port):
        serveur.world.__dict__.update(copy.deepcopy(maisonnee.__dict__))

        def confier(maison=SAVOIE):
            return requete_service(port, "/intention", "POST",
                                   json.dumps(_intention("personne-enfant", "personne-maitre", maison)).encode())

        statut, refus, _ = confier()
        assert statut >= 400 and "départ non appliqué" in refus["erreur"]
        serveur.world.maison_du_joueur = SAVOIE
        statut, refus, _ = confier(FRANCE)
        assert statut >= 400 and "maison interdite" in refus["erreur"]
        statut, _lu, _ = confier()
        assert statut < 300
        assert G.ConfierLEducation(SAVOIE, "personne-enfant", "personne-maitre") in serveur.world.intentions_en_attente


# ---------- La partie sauvée, la lecture ----------

def test_la_partie_sauvee_rend_la_meme_suite(depart, monde):
    def vivre(essai, de, a):
        for tick in range(de, a):
            essai.ticks_ecoules = tick
            V.avancer(essai)

    vivre(monde, 1, 3 * c.CALENDAR_DAYS_PER_YEAR)
    octets = SV.emballer(SV.capturer(monde, {}), {})
    relu, _service = SV.relire(octets, socle=depart)
    assert relu.aires_des_terres == monde.aires_des_terres and relu.aires_des_terres
    for essai in (monde, relu):
        vivre(essai, 3 * c.CALENDAR_DAYS_PER_YEAR, 5 * c.CALENDAR_DAYS_PER_YEAR)
    assert relu.famille.en_document() == monde.famille.en_document() and relu.chefs == monde.chefs
    assert monde.famille.nes > 0


def test_la_chronique_est_bornee_et_sans_identifiant(vingt_ans):
    monde = vingt_ans[0]
    au_plus = F.regles_de_la_famille()["vie"]["chronique_au_plus"]
    noms = noms_depuis_monde(monde)
    pleines = 0
    for maison in monde.famille.suivies:
        lu = S.document_de_la_famille(monde, maison, noms)
        ticks = [f["tick"] for f in lu["chronique"]]
        assert ticks == sorted(ticks, reverse=True) and len(ticks) <= au_plus
        assert all(f["maison"] == maison and "personne-" not in f["dit"] and f["date"] for f in lu["chronique"])
        pleines += len(ticks) == au_plus
        assert lu["regne"]["titre_nom"]
    assert pleines


@pytest.mark.parametrize("champ, abimer", [
    ("titres_du_regne", lambda r: r["titres_du_regne"].pop("elu")),
    ("vie.meurent_par_an", lambda r: r["vie"]["meurent_par_an"].pop()),
    ("vie.jusqu_a", lambda r: r["vie"]["jusqu_a"].reverse()),
    ("vie.mal_de_la_peste", lambda r: r["vie"].update(mal_de_la_peste="absent")),
    ("maux.fievre.mort", lambda r: r["maux"]["fievre"].update(mort=0.9)),
    ("maux.fievre : ses clés", lambda r: r["maux"]["fievre"].pop("dit")),
    ("maux.ages", lambda r: [m.update(ages=[1, 200]) for m in r["maux"].values()]),
    ("naissances.jours", lambda r: r["naissances"].update(jours=0)),
    ("education.des", lambda r: r["education"].update(des=20)),
    ("inconnus.age_du_cousin", lambda r: r["inconnus"].update(age_du_cousin=[45, 20])),
    ("traits.robuste.mortalite", lambda r: r["traits"]["robuste"].update(mortalite=0)),
])
def test_des_regles_de_la_vie_mal_formees_sont_refusees(champ, abimer):
    regles = F.charger_regles()
    abimer(regles)
    with pytest.raises(F.FamilleInvalide, match=champ):
        F.lire_regles(regles)


@pytest.mark.parametrize("champ, abimer", [
    ("institutions : le registre", lambda d: d["institutions"].pop(ROME)),
    ("titre", lambda d: d["institutions"][ROME].update(titre="")),
    ("culture", lambda d: d["institutions"][ROME].update(culture="martienne")),
])
def test_les_institutions_disent_leur_titre(depart, champ, abimer):
    donnees = F.charger_donnees()
    abimer(donnees)
    with pytest.raises(F.FamilleInvalide, match=champ):
        F.valider_donnees(donnees, depart.personnages, depart.maisons, F.regles_de_la_famille())
