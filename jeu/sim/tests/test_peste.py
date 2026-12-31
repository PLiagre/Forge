"""La peste (`sim/peste.py`, `data/peste.toml`).

- Les données : un chiffre hors de ses bornes est refusé en le nommant.
- La vague : elle naît de la graine, passe de terre en terre, et s'éteint ; la même graine rend la même.
- Sa loi : ce que quarante vagues d'un même monde prennent et tuent, l'IA fermant ses capitales ou non.
- Ce qui la porte : une route, un marchand, un convoi, une armée, et rien d'autre.
- Ce qu'elle fait : des morts en plus par la mortalité du moteur, des bras en moins, puis plus rien.
- Le geste : une province fermée ne la prend pas là où, ouverte, elle la prend ; rien n'y passe, ses champs en souffrent, et
  elle se rouvre seule. Le joueur et l'IA le déposent par le même chemin.
- Dix ans du monde entier (preuve longue).
"""
import copy
from dataclasses import replace
import json
import random
from statistics import median
import tomllib

import pytest

import sim.constants as c
from sim import engine, guerre as G, ia, modificateurs as M, peste as P, province_servie as V, quartiers as Q
from sim.capitales import toutes_les_maisons_de_l_ia
from sim.flux import JourDeFlux
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.noms import noms_depuis_monde
from sim.tests.test_carte_servie import _service_local
from sim.world import World

SAVOIE, CHAMBERY = "grande-12", 10433
AN = 365
FERMER = {"type": "fermer_une_province", "maison": SAVOIE, "cell": CHAMBERY, "fermee": True}


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


def _voisine(monde, cell_id=CHAMBERY):
    return next(v for v in P._voisines(monde, cell_id) if monde.cells[v].population > 400)


def _malade(monde, *terres):
    """Une vague qui court aujourd'hui dans ces terres."""
    monde.peste = P.Peste(prochaine=monde.ticks_ecoules, vagues=1, debut=monde.ticks_ecoules)
    for cid in terres:
        P._coucher(monde, cid, None, None)
    return monde


def _jours(monde, n):
    """Tant de jours de peste seule : ni récolte, ni commerce, ni marche."""
    for _ in range(n):
        M.expirer(monde)
        P.avancer(monde)
        monde.ticks_ecoules += 1
    return monde


def _peste(monde):
    return json.dumps(monde.peste.en_document(), sort_keys=True)


# --- Les données ---------------------------------------------------------------------

@pytest.mark.parametrize("table, cle, valeur", [
    ("terre", "couche", 0.6), ("terre", "jours", 9), ("terre", "jours", 30.5), ("terre", "tue", -0.1), ("passage", "route", 1.5),
    ("passage", "vague_jours", True), ("fermeture", "recolte", None), ("retour", "premiere_ans", [5, 1]), ("retour", "premiere_ans", [1, 9]),
    ("retour", "suivante_ans", 5), ("retour", "manquee_terres", -1), ("ia", "reserve_jours", "60"), ("fermeture", "nom", " "),
])
def test_une_donnee_hors_de_ses_bornes_est_refusee_en_la_nommant(table, cle, valeur):
    with open(P._CHEMIN, "rb") as fichier:
        document = tomllib.load(fichier)
    P.lire_regles(copy.deepcopy(document))
    document[table][cle] = valeur
    with pytest.raises(P.PesteInvalide, match=rf"{table}\.{cle}"):
        P.lire_regles(document)


# --- La vague ------------------------------------------------------------------------

def test_sans_vague_rien_ne_change(monde):
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    P.avancer(monde)
    assert monde.peste.prochaine >= P.charger_regles().retour["premiere_ans"][0] * AN - 1
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant
    sans_graine = copy.deepcopy(monde)
    sans_graine.graine_des_villes, sans_graine.peste = None, None
    P.avancer(sans_graine)
    assert sans_graine.peste is None


def test_en_dix_ans_une_vague_voyage_par_les_routes_puis_s_eteint_et_la_meme_graine_la_rend(monde):
    """La peste seule, dix ans, pour cinq graines : le commerce et les armées n'y sont pas."""
    def jouer(graine):
        """Jusqu'au dernier malade de la première vague qui prend : son rang et ses foyers."""
        joue = copy.deepcopy(monde)
        joue.graine_des_villes = graine
        while joue.ticks_ecoules < 10 * AN:
            _jours(joue, 1)
            if not P.en_cours(joue) and len(joue.peste.foyers) >= regles.retour["manquee_terres"]:
                return joue
        raise AssertionError(f"graine {graine} : aucune vague n'a pris puis fini en dix ans")

    regles, departs = P.charger_regles(), set()
    for graine in range(5):
        joue = jouer(graine)
        assert _peste(joue) == _peste(jouer(graine))
        foyers = joue.peste.foyers.values()
        origines = [f for f in foyers if f.de is None]
        # Une naissance par vague ; les vagues manquées n'ont pas pris dix terres.
        assert len(origines) == joue.peste.vagues and all(f.voie is None for f in origines)
        departs.add((origines[0].cell_id, origines[0].debut))
        assert all(f.fin <= joue.ticks_ecoules for f in foyers)
        for foyer in foyers:
            if foyer.de is not None:
                source = joue.peste.foyers[foyer.de]
                assert foyer.voie in (P.ROUTE, P.CONVOI) and source.debut < foyer.debut
                assert foyer.voie == P.CONVOI or foyer.de in P._voisines(joue, foyer.cell_id)
    assert len(departs) == 5


# --- Sa loi --------------------------------------------------------------------------

VAGUES = 40


def _vague(depart, graine, maisons):
    """Les foyers de la vague de cette graine, seule dans ce monde, de sa naissance à son dernier malade. `maisons` : celles
    dont l'IA ferme la capitale comme en jeu, par leur clé ; aucune : personne ne ferme."""
    monde, regles = copy.copy(depart), P.charger_regles()
    monde.graine_des_villes, monde.peste = graine, P.Peste(prochaine=monde.ticks_ecoules)
    for _ in range(regles.passage["vague_jours"] + regles.terre["jours"] + 1):
        _jours(monde, 1)
        if not P.en_cours(monde):
            return list(monde.peste.foyers.values())
        for cle in sorted(ia._capitales_a_fermer(monde)) if maisons else ():
            proposition = ia._proposition_de_fermeture(monde, maisons[cle], cle)
            if proposition is not None:
                P.fermer(monde, proposition["intention"]["cell"])
    raise AssertionError(f"graine {graine} : la vague court encore")


def _juger_la_loi(monde):
    """Quarante vagues de ce monde, une fois où l'IA ferme ses capitales et une où nul ne ferme : une sur trois au moins
    prend ; celles qui prennent tuent en médiane plus de 0,7 % des gens du monde, plus de 2 % si nul ne ferme, et aucune
    plus de 12 % ; fermer en sauve."""
    habitants, medianes = sum(cellule.population for cellule in monde.cells.values()), []
    de_l_ia = {ia._cle_du_grenier(m): m for m in toutes_les_maisons_de_l_ia(monde)}
    for qui, maisons, au_moins in (("l'IA", de_l_ia, 0.007), ("personne", {}, 0.02)):
        vagues = [_vague(monde, graine, maisons) for graine in range(VAGUES)]
        prises = [v for v in vagues if len(v) >= P.charger_regles().retour["manquee_terres"]]
        parts = [sum(foyer.morts for foyer in v) / habitants for v in prises]
        print(f"{qui} ferme : {len(prises)} vagues sur {VAGUES} prennent, terres {sorted(map(len, prises))}, morts "
              f"{median(parts or [0]):.2%} en médiane, {max(parts, default=0):.2%} au plus", flush=True)
        assert len(prises) >= VAGUES / 3
        assert au_moins < median(parts) and max(parts) < 0.12, (qui, median(parts))
        medianes.append(median(parts))
    assert medianes[0] < medianes[1]


def test_quarante_vagues_disent_la_force_de_la_peste(monde):
    """Le monde du départ, la peste seule : ce que valent la contagion et la mort, sans tenir au tirage d'une vague."""
    _juger_la_loi(monde)


# --- Ce qui la porte -----------------------------------------------------------------

def test_elle_passe_par_la_route_le_convoi_le_marchand_et_l_armee(monde):
    vassale, (suzerain, jours) = next((m.cell_id, monde.dus_des_vassaux.routes[m.id]) for m in monde.maisons
                                      if m.id in monde.dus_des_vassaux.routes and 0 < monde.dus_des_vassaux.routes[m.id][1] <= 40
                                      and m.cell_id != {s.id: s.cell_id for s in monde.maisons}[monde.dus_des_vassaux.routes[m.id][0]]
                                      and {s.id: s.cell_id for s in monde.maisons}[monde.dus_des_vassaux.routes[m.id][0]] not in P._voisines(monde, m.cell_id))
    capitale = next(m.cell_id for m in monde.maisons if m.id == suzerain)
    _malade(monde, vassale)
    voies = lambda: {cid: {voie for _de, voie in par} for cid, par in P._contacts(monde).items()}
    # Par la route, dès le premier jour ; par le convoi, quand celui du premier jour arrive.
    assert set(voies()) == set(P._voisines(monde, vassale)) and all(v == {P.ROUTE} for v in voies().values())
    monde.ticks_ecoules = jours
    assert P.CONVOI in voies()[capitale]
    # Par le marchand de la veille, où qu'il aille, et seulement s'il vient de chez les malades.
    loin = max(monde.cells)
    monde.flux.jours[monde.ticks_ecoules - 1] = JourDeFlux(monde.ticks_ecoules - 1, commerce={(vassale, loin): 5.0, (loin, CHAMBERY): 5.0})
    assert voies()[loin] == {P.COMMERCE} and P.COMMERCE not in voies().get(CHAMBERY, ())
    # Par une armée qui a campé chez eux, pendant un temps ; une armée qui n'y est pas passée ne porte rien.
    armee = G.Armee(1, SAVOIE, vassale, 0, ((vassale, 0, 100),), 1e5, 0)
    monde.armees = [armee, replace(armee, identifiant=2, cell_id=CHAMBERY)]
    assert P.ARMEE not in voies().get(CHAMBERY, ())
    monde.armees = [replace(armee, cell_id=CHAMBERY)]
    assert P.ARMEE in voies()[CHAMBERY]
    monde.ticks_ecoules += P.charger_regles().passage["armee_jours"]
    assert P.ARMEE not in voies().get(CHAMBERY, ()) and monde.peste.porteuses == {}


def test_une_terre_epargnee_ne_la_reprend_pas_avant_des_annees(monde):
    _malade(monde, CHAMBERY)
    fin = monde.peste.foyers[CHAMBERY].fin
    for tick, prenable in ((fin, False), (fin + 7 * AN, False), (fin + 8 * AN, True)):
        monde.ticks_ecoules = tick
        assert P._prenable(monde, CHAMBERY) is prenable


# --- Ce qu'elle fait à une terre -----------------------------------------------------

def test_elle_couche_tue_et_s_en_va(monde):
    """Chambéry malade et la même saine, jour après jour, dans le moteur entier."""
    regles, sain = P.charger_regles(), copy.deepcopy(monde)
    sain.graine_des_villes = None
    monde.graine_des_villes = None  # Ni fièvre, ni feu, ni contagion : la peste de Chambéry seule.
    avant = monde.cells[CHAMBERY].population
    _malade(monde, CHAMBERY)
    foyer = monde.peste.foyers[CHAMBERY]
    assert foyer.malades == round(avant * regles.terre["couche"]) and foyer.morts == round(avant * regles.terre["couche"] * regles.terre["tue"])
    # Dans la ville dessinée, chaque maison a ses malades, et ils manquent aux ateliers.
    bourg = next(l for l in monde.cells[CHAMBERY].lieux if l.rang == 0)
    assert sum(gens for _lot, gens in Q.malades(monde, CHAMBERY)) == pytest.approx(bourg.population * regles.terre["couche"], rel=0.05)
    assert Q.malades(sain, CHAMBERY) == ()
    facteurs = M.facteurs_du_monde(monde)
    recolte = {m: 0.0 for m in ("malade", "sain")}
    for numero in range(foyer.fin):
        for nom, lequel in (("malade", monde), ("sain", sain)):
            engine.tick(lequel, random.Random(numero), numero)
            recolte[nom] += sum(lequel.flux.jours[numero].recoltes[CHAMBERY])
    morts = sain.cells[CHAMBERY].population - monde.cells[CHAMBERY].population
    assert morts == pytest.approx(foyer.morts, rel=0.1), (morts, foyer.morts)
    assert P.morts_a_ce_jour(monde, foyer) == foyer.morts and facteurs["recolte"][CHAMBERY, 1] < 1
    assert recolte["malade"] < 0.95 * recolte["sain"]
    # Chaque mort dit sa cause, et tout finit avec elle.
    assert {p.source.partition(":")[0] for p in monde.modificateurs if p.nom == regles.nom} == {P.SOURCE}
    engine.tick(monde, random.Random(0), foyer.fin)
    assert P.foyer_actif(monde, CHAMBERY) is None and Q.malades(monde, CHAMBERY) == ()
    assert not [p for p in monde.modificateurs if p.nom == regles.nom]


# --- Le geste ------------------------------------------------------------------------

def _assiegee_par_la_peste(monde):
    """Toutes les voisines de Chambéry malades : ouverte, elle ne tiendrait pas."""
    return _malade(monde, *P._voisines(monde, CHAMBERY))


def test_une_province_fermee_ne_la_prend_pas(monde):
    _assiegee_par_la_peste(monde)
    issues = {}
    for geste in (False, True):
        joue = copy.deepcopy(monde)
        if geste:
            recevoir_intention(joue, FERMER)
            engine._appliquer_intentions(joue)
        _jours(joue, P.charger_regles().terre["jours"])
        issues[geste] = CHAMBERY in joue.peste.foyers
    assert issues == {False: True, True: False}


def test_une_armee_malade_force_la_province_fermee(monde):
    _assiegee_par_la_peste(monde)
    P.fermer(monde, CHAMBERY)
    assert CHAMBERY not in P._contacts(monde)
    malade = P._voisines(monde, CHAMBERY)[0]
    monde.armees = [G.Armee(1, SAVOIE, malade, 0, ((malade, 0, 100),), 1e5, 0)]
    P._contacts(monde)
    monde.armees = [replace(monde.armees[0], cell_id=CHAMBERY)]
    assert set(P._contacts(monde)[CHAMBERY]) == {(malade, P.ARMEE)}


def test_fermer_coupe_le_commerce_et_les_departs_et_coute_des_bras(monde):
    """Les mêmes jours, la terre la plus marchande et celle que l'on quitte le plus : ouvertes, on y passe ; fermées, plus rien ni personne."""
    temoin = copy.deepcopy(monde)
    for numero in range(20):
        engine.tick(temoin, random.Random(numero), numero)
    echanges, soldes = {}, {}
    for jour in temoin.flux.jours.values():
        for signe, sens in ((1, jour.arrives), (-1, jour.partis)):
            for (cid, _rang), n in sens.items():
                soldes[cid] = soldes.get(cid, 0) + signe * n
        for cle, kg in jour.commerce.items():
            for cid in cle:
                echanges[cid] = echanges.get(cid, 0.0) + kg
    passante, quittee = max(sorted(echanges), key=echanges.get), min(sorted(soldes), key=soldes.get)

    def jouer(fermee):
        joue = copy.deepcopy(monde)
        _malade(joue, max(joue.cells))
        if fermee:
            P.fermer(joue, passante)
            P.fermer(joue, quittee)
        for numero in range(20):
            engine.tick(joue, random.Random(numero), numero)
        passe = sum(kg for jour in joue.flux.jours.values() for cle, kg in jour.commerce.items() if passante in cle)
        gens = [sum(n for jour in joue.flux.jours.values() for (cid, _rang), n in getattr(jour, sens).items() if cid == quittee)
                for sens in ("arrives", "partis")]
        return passe, gens, sum(sum(jour.recoltes[passante]) for jour in joue.flux.jours.values())

    (passe, gens, recolte), (coupe, enfermes, moindre) = jouer(False), jouer(True)
    assert passe > 0 and coupe == 0
    # Le solde des gens d'une province fermée est nul : on n'y change plus que de lieu.
    assert gens[0] < gens[1] and enfermes[0] == enfermes[1]
    assert moindre == pytest.approx(recolte * (1 - P.charger_regles().fermeture["recolte"]), rel=0.02)


def test_elle_se_rouvre_seule_quand_la_peste_s_en_va(monde):
    regles, voisine = P.charger_regles(), _voisine(monde)
    _malade(monde, voisine)
    P.fermer(monde, CHAMBERY)
    monde.graine_des_villes = 0
    fin = monde.peste.foyers[voisine].fin
    # Aucune autre voisine ne tombe malade : seule la première compte.
    monde.peste.foyers[voisine] = replace(monde.peste.foyers[voisine], liens=())
    _jours(monde, fin)
    assert CHAMBERY in P.provinces_fermees(monde)
    _jours(monde, regles.fermeture["jours"] - 1)
    assert CHAMBERY in P.provinces_fermees(monde)
    _jours(monde, 1)
    assert CHAMBERY not in P.provinces_fermees(monde)
    assert not [p for p in monde.modificateurs if p.nom == regles.fermeture["nom"]]


@pytest.mark.parametrize("change, raison", [
    ({"maison": "x"}, "maison inconnue"), ({"cell": 1}, "cellule absente"), ({"maison": "grande-3"}, "pas sur vos terres"),
    ({"fermee": 1}, "vrai ou faux"), ({"fermee": False}, "déjà ouverte"), ({"foyers": 3}, "champ inconnu : foyers"),
])
def test_un_geste_impossible_est_refuse_sans_rien_changer(monde, change, raison):
    _malade(monde, _voisine(monde))
    with pytest.raises(IntentionRefusee, match=raison):
        recevoir_intention(monde, FERMER | change)
    assert monde.intentions_en_attente == []


def test_le_geste_se_ferme_se_ravise_et_se_rouvre(monde):
    with pytest.raises(IntentionRefusee, match="aucune peste ne court"):
        recevoir_intention(monde, FERMER)
    _malade(monde, _voisine(monde))
    recevoir_intention(monde, FERMER)
    recevoir_intention(monde, FERMER)
    assert len(monde.intentions_en_attente) == 1
    engine._appliquer_intentions(monde)
    assert P.provinces_fermees(monde) == {CHAMBERY}
    assert monde.to_dict()["peste"]["fermees"] == [[CHAMBERY, monde.ticks_ecoules + P.charger_regles().fermeture["jours"]]]
    with pytest.raises(IntentionRefusee, match="déjà fermée"):
        recevoir_intention(monde, FERMER)
    recevoir_intention(monde, FERMER | {"fermee": False})
    engine._appliquer_intentions(monde)
    assert P.provinces_fermees(monde) == frozenset()


def test_la_province_servie_dit_la_peste_et_le_refus_du_depot(monde):
    noms = noms_depuis_monde(monde)
    lire = lambda cid=CHAMBERY, maison=SAVOIE: V.document_de_la_province(monde, cid, noms[cid], maison)["peste"]
    assert lire() is None
    voisine = _voisine(monde)
    _malade(monde, voisine)
    assert lire() == {"malades": 0, "morts": 0, "aux_portes": True, "fermee": False, "jours_avant_ouverture": None,
                      "commandee": None, "recolte": -0.05, "refus": None}
    assert lire(voisine)["malades"] > 0 and lire(voisine)["refus"] and "grande-" not in lire(voisine)["refus"] and lire(maison=None)["refus"] is None
    recevoir_intention(monde, FERMER)
    assert lire()["commandee"] is True
    engine._appliquer_intentions(monde)
    assert (lire()["fermee"], lire()["jours_avant_ouverture"], lire()["commandee"], lire()["refus"]) == (True, 40, None, None)


def test_le_service_ne_ferme_que_les_provinces_du_joueur():
    from sim.tests.test_monde import requete_service
    with _service_local() as (serveur, port):
        with serveur.verrou_tick:
            _malade(serveur.world, _voisine(serveur.world))
        deposer = lambda geste: requete_service(port, "/intention", "POST", json.dumps(geste).encode())
        statut, refus, _ = deposer(FERMER)
        assert statut == 400 and "départ non appliqué" in refus["erreur"]
        with serveur.verrou_tick:
            serveur.world.maison_du_joueur = SAVOIE
        statut, refus, _ = deposer(FERMER | {"maison": "grande-3"})
        assert statut == 400 and "maison interdite" in refus["erreur"]
        assert deposer(FERMER)[0] == 200


# --- L'IA ----------------------------------------------------------------------------

def test_l_ia_ferme_sa_capitale_quand_la_peste_est_a_ses_portes_et_qu_elle_a_du_grain(monde):
    lues = lambda: [p for p in ia.decider_intentions(monde, []) if p["intention"]["type"] == "fermer_une_province"]
    assert lues() == []
    _malade(monde, _voisine(monde))
    cellule = monde.cells[CHAMBERY]
    from sim.departs import ration_journaliere
    from sim.model import ecrire_stock_marchandise
    ecrire_stock_marchandise(cellule, c.MARCHANDISE_NOURRITURE, 100 * cellule.population * ration_journaliere())
    (geste,) = [p for p in lues() if p["intention"]["maison"] == SAVOIE]
    assert geste["intention"] == FERMER and geste["raison"]["regle"] == "peste aux portes"
    # Un vassal n'y pense pas ; une capitale affamée non plus ; et le joueur décide seul de la sienne.
    ecrire_stock_marchandise(cellule, c.MARCHANDISE_NOURRITURE, 10 * cellule.population * ration_journaliere())
    assert not [p for p in lues() if p["intention"]["maison"] == SAVOIE]
    ecrire_stock_marchandise(cellule, c.MARCHANDISE_NOURRITURE, 100 * cellule.population * ration_journaliere())
    par_id = {m.id: m for m in monde.maisons}
    assert all(par_id[p["intention"]["maison"]].suzerain is None for p in lues())
    monde.maison_du_joueur = SAVOIE
    assert not [p for p in lues() if p["intention"]["maison"] == SAVOIE]
    monde.maison_du_joueur = None
    releve = []
    ia.jouer_ia(monde, releve)
    assert not [r for r in releve if r["intention"]["type"] == "fermer_une_province" and "refus" in r]
    engine._appliquer_intentions(monde)
    assert CHAMBERY in P.provinces_fermees(monde)


# --- Dix ans -------------------------------------------------------------------------

@pytest.mark.longue
def test_en_dix_ans_une_peste_entre_voyage_tue_et_s_eteint(monde):
    """Le monde entier, avec l'IA : la première vague qui prend, de sa naissance à son dernier malade ; puis, dans ce monde
    vieilli, la loi des vagues : une seule, tirée au sort, ne dit pas la force de la peste."""
    regles, releve, nee, eteinte, terres = P.charger_regles(), [], None, None, {}
    for numero in range(10 * AN):
        ia.jouer_ia(monde, releve)
        engine.tick(monde, random.Random(numero), numero)
        if P.en_cours(monde):
            if nee != monde.peste.debut:
                nee, habitants = monde.peste.debut, sum(cellule.population for cellule in monde.cells.values())
        elif nee is not None:
            terres = {cid: foyer for cid, foyer in monde.peste.foyers.items() if foyer.debut >= nee}
            if len(terres) >= regles.retour["manquee_terres"]:
                eteinte = numero
                break
    assert eteinte is not None, f"aucune des {monde.peste.vagues} vagues n'a pris puis fini en dix ans"
    voies = {foyer.voie for foyer in terres.values()}
    assert P.ROUTE in voies and voies <= {None, *P.VOIES}
    # Une seule terre l'a vue naître ; chaque autre la tient d'une terre de la même vague, malade avant elle.
    (origine,) = [foyer for foyer in terres.values() if foyer.de is None]
    assert origine.debut == nee and all(terres[foyer.de].debut < foyer.debut for foyer in terres.values() if foyer is not origine)
    assert all(foyer.fin <= eteinte for foyer in terres.values())
    assert 0 < sum(foyer.morts for foyer in terres.values()) < 0.12 * habitants
    _juger_la_loi(monde)
