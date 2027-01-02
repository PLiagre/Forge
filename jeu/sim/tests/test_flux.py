"""Les mesures des circulations restent exactes et sans effet sur le monde."""
import copy
import dataclasses
import json
import random
import statistics
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from sim import constants as c, engine, prelevement, departs, vassalite
from sim.flux import Flux, jour_courant, noter_personnes, flux_de_maison, flux_de_lieu
from sim import flux
from sim.convois import TableRoutes
from sim.intentions import recevoir_intention, IntentionRefusee
from sim.tests.test_commerce import _cellule_bourg
from sim.tests.test_commerce import _NOEUD_MER
from sim.model import lire_stock_marchandise, ecrire_stock_marchandise
from sim.constants import MARCHANDISE_NOURRITURE
from sim.world import World
from sim.chantiers import avancer_chantiers
from sim.maisons_servies import matiere_des_maisons
from sim.tests.test_chantiers import _epreuve_salaire


@pytest.fixture(scope='module')
def monde():
    return World.charger(0)


def _jouer(monde, nombre):
    rng = random.Random(0)
    for _ in range(nombre):
        engine.tick(monde, rng)


def _petit(populations=(5000, 2500), stocks=(350000., 0.)):
    m = World({1: _cellule_bourg(1, list(populations), list(stocks))}, [])
    m.maisons = (SimpleNamespace(id='a'),)
    m.routes_des_lieux = TableRoutes([(1, r, 'a', 1, 0, 1) for r in range(2)])
    m.parts, m.greniers = {'a': .5}, {'a': {}}
    return m


def _controler_preleve(m):
    noms = m.routes_des_lieux.noms
    lieux = {nom: [] for nom in noms}
    for cid, (indices, _) in m.routes_des_lieux.par_cellule.items():
        for rang, indice in enumerate(indices):
            if indice >= 0:
                lieux[noms[indice]].append(flux_de_lieu(m, cid, rang)['preleve_kg'])
    assert any(flux_de_maison(m, nom)['preleve_kg'] > 0 for nom in noms)
    for nom in noms:
        assert sum(lieux[nom]) == pytest.approx(flux_de_maison(m, nom)['preleve_kg'], rel=1e-12)


@pytest.fixture(scope='module')
def course(monde):
    m, rng, hausses = copy.deepcopy(monde), random.Random(0), {}
    noms = m.routes_des_lieux.noms
    with pytest.MonkeyPatch.context() as ctx:
        ctx.setattr(c, 'PERTE_GRENIER_PAR_AN', 0)
        for tick in range(35):
            stocks = [m.greniers[n].get(c.MARCHANDISE_NOURRITURE, 0) for n in noms]
            charge = sum(kg for _, _, kg in prelevement.charges_en_route(m))
            mange = m.mange_convois_kg
            engine.tick(m, rng)
            jour, rendus = m.flux.jours[tick], vassalite.facteurs(m, vassalite.DUS)
            hausses[tick] = [m.greniers[n].get(c.MARCHANDISE_NOURRITURE, 0) - s
                             for n, s in zip(noms, stocks)]
            assert sum(jour.mange) == pytest.approx(m.mange_convois_kg - mange, rel=1e-9)
            assert sum(jour.preleve) == pytest.approx(
                sum(kg for _, _, kg in prelevement.charges_en_route(m)) - charge
                + sum(jour.recu) + m.mange_convois_kg - mange, rel=1e-9)
            for i, route in enumerate(m.dus_des_vassaux.par_indice):
                if route is not None:
                    # Un vassal mécontent garde son dû, un vassal pressé ou ménagé rend plus ou moins que la coutume.
                    rendu = c.PART_DUE_AU_SUZERAIN * rendus.get(noms[i], 1.0)
                    assert jour.du[i] == pytest.approx(rendu / (1 - rendu) * jour.recu[i], rel=1e-9)
    assert any(jour.du[i] > 0 for jour in m.flux.jours.values() for i in range(len(noms)))
    return m, hausses


def test_preleve_des_lieux_et_contre_epreuve(course):
    m, _ = course
    _controler_preleve(m)
    faux = copy.deepcopy(m)
    next(iter(faux.flux.jours.values())).preleve[0] += 1
    with pytest.raises(AssertionError):
        _controler_preleve(faux)


def test_un_jour_clos_ne_s_ecrit_plus():
    """La publication partage les jours clos sans les copier : aucun écrivain, gestes du joueur et de l'IA compris, n'en touche un."""
    from sim.service import ServeurMonde
    clos, remplis, jours = {}, set(), c.FENETRE_FLUX_TICKS + 10

    def controler(m):
        for numero, jour in m.flux.jours.items():
            if not flux.est_clos(m, jour):
                continue
            if numero not in clos:
                clos[numero] = copy.deepcopy(jour)
                remplis.update(champ for champ, valeur in vars(jour).items() if champ != 'tick' and any(valeur or ()))
            assert jour == clos[numero], f'jour {numero} écrit après coup, vu au tick {m.ticks_ecoules}'

    with ServeurMonde(('127.0.0.1', 0), 0, 0, ia=True) as serveur:
        m = serveur.world
        recevoir_intention(m, {'type': 'choisir_depart', 'seigneurie': 1})
        for numero in range(jours):
            if numero == c.FENETRE_FLUX_TICKS:
                recevoir_intention(m, {'type': 'ouvrir_grenier', 'maison': m.maison_du_joueur, 'kg': 1})
            serveur.jouer_un_tick()
            controler(m)
        # Un échantillon vide ne prouverait rien : le premier jour est sorti de la fenêtre, et chaque champ d'un jour a servi.
        assert set(clos) == set(range(jours)) and 0 not in m.flux.jours
        assert remplis == {champ.name for champ in dataclasses.fields(flux.JourDeFlux)} - {'tick'}
        # Contre-épreuve : un écrivain en retard se voit, au plus vieux jour de la fenêtre comme au dernier.
        for numero in (min(m.flux.jours), max(clos)):
            m.flux.jours[numero].partis[(0, 0)] = 1
            with pytest.raises(AssertionError, match=f'jour {numero} écrit après coup'):
                controler(m)
            del m.flux.jours[numero].partis[(0, 0)]
        controler(m)


def _controler_en_route(m):
    charges = dict.fromkeys(m.routes_des_lieux.noms, 0.)
    for nom, _, kg in prelevement.charges_en_route(m):
        charges[nom] += kg
    assert list(m.flux.en_route) == pytest.approx(list(charges.values()), rel=1e-9)


def test_compteurs_mesures_independantes_et_du(course):
    m, hausses = course
    debut = m.ticks_ecoules - c.FENETRE_FLUX_TICKS
    for i, nom in enumerate(m.routes_des_lieux.noms):
        assert flux_de_maison(m, nom)['recu_kg'] == pytest.approx(
            sum(h[i] for tick, h in hausses.items() if tick >= debut), rel=1e-9)
    assert sum(flux_de_maison(m, n)['du_envoye_kg'] for n in m.routes_des_lieux.noms) > 0
    _controler_en_route(m)
    faux = copy.deepcopy(m)
    indice, kg = next((route[0], jour.du[i] * (1-c.PERTE_CONVOI_PAR_JOUR) **
                       (m.ticks_ecoules - 1 - jour.tick))
                      for jour in m.flux.jours.values()
                      for i, route in enumerate(m.dus_des_vassaux.par_indice)
                      if route is not None and jour.du[i] > 0
                      and jour.tick + route[1] >= m.ticks_ecoules)
    faux.flux.en_route[indice] -= kg
    with pytest.raises(AssertionError):
        _controler_en_route(faux)


# Une tranche de 30 jours d'écart fait partir taux_annuel / 365 des habitants par jour : sur
# 3 650 100 personnes, 50,001, soit dix foyers entiers dès le premier appel. Sur 5 000 ou
# 2 500 personnes, la fraction attendrait au report et rien ne partirait ce jour-là.
_POPULATION_DEPARTS = 3_650_100


def _reserve_en_kg(population, jours):
    """Le stock qui nourrit `population` habitants pendant `jours` jours."""
    return population * departs.ration_journaliere() * jours


def test_fenetre_trentieme_et_trente_et_unieme_jour(monkeypatch, monde):
    # Le bourg (1, 0) n'a rien et a faim, le champ (1, 1), aussi peuplé, a 35 jours de réserve et de quoi loger qui
    # vient : une tranche d'écart, cinquante partants.
    m = _petit((_POPULATION_DEPARTS, _POPULATION_DEPARTS), (0., _reserve_en_kg(_POPULATION_DEPARTS, 35)))
    m.cells[1].lieux[0].duree_faim_ticks = 1
    recoltes = {1: [10., 20.]}
    prelevement.prelever(m, recoltes)
    assert m.flux.jours[0].taux == [.5]
    assert m.flux.jours[0].recoltes is recoltes
    assert departs.appliquer_departs(m) == 50
    m.parts['a'] = 0
    m.ticks_ecoules = 1
    prelevement.prelever(m, {1: [0., 0.]})
    m.ticks_ecoules = 30
    assert flux_de_maison(m, 'a')['preleve_kg'] == 15
    assert flux_de_lieu(m, 1, 0)['partis'] == 50
    assert flux_de_lieu(m, 1, 1)['arrives'] == 50
    m.ticks_ecoules = 31
    def controler():
        assert flux_de_maison(m, 'a')['preleve_kg'] == 0
        assert flux_de_lieu(m, 1, 1) == {'preleve_kg': 0, 'partis': 0, 'arrives': 0}
        assert flux_de_lieu(m, 1, 0) == {'preleve_kg': 0, 'partis': 0, 'arrives': 0}
    controler()
    with monkeypatch.context() as ctx:
        ctx.setattr(c, 'FENETRE_FLUX_TICKS', 31)
        with pytest.raises(AssertionError): controler()
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, '_jours_de_fenetre', lambda monde: monde.flux.jours.values())
        with pytest.raises(AssertionError): controler()
    reel = copy.deepcopy(monde)
    _jouer(reel, 40)
    assert len(reel.flux.jours) <= c.FENETRE_FLUX_TICKS


def test_departs_bruts_et_solde_contre_epreuve():
    # Le bourg (1, 0) n'a rien et a faim, le champ (1, 1) a 35 jours de réserve, le bourg voisin
    # 70 : chaque écart vaut une tranche, soit 50,001 personnes par jour sur 3 650 100 habitants et
    # 25,0007 sur 1 825 050. Les foyers entiers partent : cinquante et vingt-cinq.
    grand, moyen = _POPULATION_DEPARTS, _POPULATION_DEPARTS // 2
    m = World({1: _cellule_bourg(1, [grand, moyen], [0., _reserve_en_kg(moyen, 35)], (0,)),
               2: _cellule_bourg(2, [moyen], [_reserve_en_kg(moyen, 70)])}, [{'a': 1, 'b': 2}])
    avant = {(cid, l.rang): l.population for cid, cell in m.cells.items() for l in cell.lieux}
    total = departs.appliquer_departs(m)
    def controler():
        assert total == 75
        assert flux_de_lieu(m, 1, 1)['partis'] == 25
        assert flux_de_lieu(m, 1, 0)['partis'] == 50
        assert flux_de_lieu(m, 1, 1)['arrives'] == 50
        assert flux_de_lieu(m, 2, 0)['arrives'] == 25
        assert sum(flux_de_lieu(m, *cle)['partis'] for cle in avant) == total
        for (cid, rang), population in avant.items():
            f = flux_de_lieu(m, cid, rang)
            assert f['arrives'] - f['partis'] == m.cells[cid].lieux[rang].population - population
        assert [m.cells[cid].lieux[rang].population for cid, rang in [(1, 1), (1, 0), (2, 0)]] == [
            moyen + 25, grand - 50, moyen + 25]
    controler()
    m.flux.jours[0].partis[(1, 0)] = 5
    m.flux.jours[0].arrives[(1, 0)] = 0
    with pytest.raises(AssertionError): controler()


def test_migration_famine_et_absence_de_depart():
    m = World({1: _cellule_bourg(1, [150, 250, 100], [0., 20., 0.], (0, 1)),
               2: _cellule_bourg(2, [10, 20], [100., 0.])}, [{'a': 1, 'b': 2}])
    avant = copy.deepcopy(m)
    engine._apply_migration(m, {1: 1.})
    assert m.cells[2].population > avant.cells[2].population
    for cid, cell in m.cells.items():
        for l in cell.lieux:
            f = flux_de_lieu(m, cid, l.rang)
            delta = l.population - avant.cells[cid].lieux[l.rang].population
            assert f['arrives'] == max(0, delta)
            assert f['partis'] == max(0, -delta)
    sans_lieux = World({1: _cellule_bourg(1, [1000], [0.]),
                        2: _cellule_bourg(2, [10], [1000.])}, [{'a': 1, 'b': 2}])
    for cell in sans_lieux.cells.values():
        cell.lieux = []
    engine._apply_migration(sans_lieux, {1: 1.})
    assert sans_lieux.cells[1].population < 1000
    assert not sans_lieux.flux.jours
    vide = World({1: _cellule_bourg(1, [10], [0.])}, [])
    assert departs.appliquer_departs(vide) == 0
    engine._apply_migration(vide, {})
    noter_personnes(vide, {}, {})
    assert not vide.flux.jours
    fortune = SimpleNamespace()
    assert jour_courant(fortune) is None
    noter_personnes(fortune, {(1, 0): 5}, {})


def test_ouverture_secours_refus_et_maisons_absentes(monde):
    m = copy.deepcopy(monde)
    m.greniers['seigneurie-1'][c.MARCHANDISE_NOURRITURE] = 1000.
    sans = copy.deepcopy(m)
    with pytest.raises(IntentionRefusee):
        recevoir_intention(m, {'type': 'ouvrir_grenier', 'maison': 'seigneurie-1', 'kg': 1001})
    assert m.flux == sans.flux == Flux()
    recevoir_intention(m, {'type': 'ouvrir_grenier', 'maison': 'seigneurie-1', 'kg': 400})
    rng, rng_sans = random.Random(0), random.Random(0)
    engine.tick(m, rng); engine.tick(sans, rng_sans)
    assert flux_de_maison(m, 'seigneurie-1')['rendu_kg'] == 400
    limite = max(m.secours, default=0)
    while m.ticks_ecoules <= limite:
        engine.tick(m, rng); engine.tick(sans, rng_sans)
    assert not m.secours
    assert flux_de_maison(m, 'seigneurie-1')['mange_en_route_kg'] > flux_de_maison(sans, 'seigneurie-1')['mange_en_route_kg']
    absent = next(maison.id for maison in m.maisons if maison.id not in m.routes_des_lieux.noms)
    assert list(flux_de_maison(m, absent).values()) == [0] * 5
    with pytest.raises(ValueError, match='inconnue'):
        flux_de_maison(m, 'inconnue')
    with pytest.raises(ValueError): flux_de_lieu(m, -1, 0)
    with pytest.raises(ValueError): flux_de_lieu(m, next(iter(m.cells)), -1)


def test_egalite_vecteurs_extension_et_lecture_sans_route():
    m = _petit()
    jour = jour_courant(m)
    assert jour_courant(m) is jour
    assert m.flux == copy.deepcopy(m.flux)
    noter_personnes(m, {(1, 0): 5}, {(1, 1): 5})
    noter_personnes(m, {(1, 0): 5}, {})
    assert flux_de_lieu(m, 1, 0)['partis'] == 10
    m.routes_des_lieux.noms.append('b')
    assert jour_courant(m) is jour
    assert all(len(getattr(jour, n)) == 2 for n in ('preleve', 'recu', 'du', 'mange', 'rendu'))
    assert list(m.flux.en_route) == [0., 0.]
    m.routes_des_lieux = {}
    assert flux_de_lieu(m, 1, 0)['preleve_kg'] == 0


def _controler_neutralite(base):
    a, b = copy.deepcopy(base), copy.deepcopy(base)
    ra, rb = random.Random(0), random.Random(0)
    for _ in range(40):
        engine.tick(a, ra); engine.tick(b, rb)
        b.flux = Flux()
    octets = lambda m: json.dumps(m.to_dict(), sort_keys=True).encode()
    assert octets(a) == octets(b)
    assert 'flux' not in octets(a).decode()


def test_neutralite_empreintes_et_contre_epreuve(monde, monkeypatch):
    _controler_neutralite(monde)
    ancien = prelevement.prelever
    def mauvais(m, recoltes):
        if any(any(j.preleve) for j in m.flux.jours.values()):
            m.parts = {n: part * 2 for n, part in m.parts.items()}
        ancien(m, recoltes)
    with monkeypatch.context() as ctx:
        ctx.setattr(prelevement, 'prelever', mauvais)
        with pytest.raises(AssertionError): _controler_neutralite(monde)


def _mesurer():
    from sim.tests.mesure_du_tick import chronometrer_les_jours
    etapes = []
    ancien = prelevement.prelever
    def observer(*args):
        debut = time.perf_counter(); ancien(*args)
        etapes.append((time.perf_counter() - debut) * 1000)
    with pytest.MonkeyPatch.context() as ctx:
        ctx.setattr(prelevement, 'prelever', observer)
        m, durees = chronometrer_les_jours()
    assert len(durees) == 20 and len(m.flux.jours) >= 20
    assert any(any(j.preleve) for j in m.flux.jours.values())
    assert any(any(j.mange) for j in m.flux.jours.values())
    mediane = statistics.median(durees)
    print(f'flux : médiane tick={mediane:.3f} ms ; prélèvement={statistics.median(etapes[5:]):.3f} ms')
    from sim.service import BUDGET_TICK_MS
    assert mediane < BUDGET_TICK_MS


@pytest.mark.chronometre
def test_budget_flux_et_contre_epreuve(monkeypatch):
    from sim.service import BUDGET_TICK_MS
    _mesurer()
    ancien, ralentis = flux.jour_courant, set()
    def lent(m):
        # Un jour en retard d'un budget entier, une seule fois : le tick lit le jour courant des dizaines de fois.
        if m.ticks_ecoules not in ralentis:
            ralentis.add(m.ticks_ecoules)
            time.sleep(BUDGET_TICK_MS / 1000)
        return ancien(m)
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, 'jour_courant', lent)
        with pytest.raises(AssertionError): _mesurer()


def test_mesure_rend_le_ramasse_miettes():
    import gc
    from sim.tests.mesure_du_tick import chronometrer_les_jours, MESURES
    # L'interpréteur fige déjà quelques objets au démarrage : le réglage se voit à ce qu'il en fige davantage.
    figes, avant = [], gc.get_freeze_count()
    def jouer(m, rng, numero):
        figes.append(gc.get_freeze_count())
        if numero == 2: raise RuntimeError('jour en échec')
    with pytest.raises(RuntimeError, match='jour en échec'):
        chronometrer_les_jours(charger=SimpleNamespace, jouer=jouer)
    assert len(figes) == 3 and all(n > avant for n in figes)
    assert gc.get_freeze_count() == 0
    figes.clear()
    _, durees = chronometrer_les_jours(charger=SimpleNamespace, jouer=lambda m, rng, numero: figes.append(gc.get_freeze_count()))
    assert len(durees) == MESURES and all(n > 0 for n in figes)
    assert gc.get_freeze_count() == 0


def test_documentation_et_contre_epreuve():
    texte = (Path(__file__).parents[1] / 'MODELE.md').read_text(encoding='utf-8')
    titre = '## Les flux sur trente jours'
    def controler(document):
        section = document.split(titre)[1].split('\n## ')[0]
        assert all(mot in section for mot in ('FENETRE_FLUX_TICKS', 'to_dict', 'aucune règle', 'en_route', 'ms'))
    controler(texte)
    avant, apres = texte.split(titre)
    prive = avant + '\n## ' + apres.split('\n## ', 1)[1]
    with pytest.raises((AssertionError, IndexError)): controler(prive)


def test_ouverture_cherche_indice_une_seule_fois():
    from sim.intentions import OuvrirGrenier

    class NomsComptes(list):
        recherches = 0

        def index(self, nom):
            self.recherches += 1
            return super().index(nom)

    m = _petit()
    m.routes_des_lieux.noms = NomsComptes(m.routes_des_lieux.noms)
    m.greniers['a'][c.MARCHANDISE_NOURRITURE] = 1000.
    OuvrirGrenier('a', 400).appliquer(m)
    assert m.routes_des_lieux.noms.recherches == 1
    assert flux_de_maison(m, 'a')['rendu_kg'] == 400
    assert sum(sum(charges.values()) for charges in m.secours.values()) == 400



def test_flux_des_lieux_mesures_et_contre_epreuves(monde, monkeypatch):
    m, releves, rng = copy.deepcopy(monde), {}, random.Random(0)
    noter = flux.noter_personnes
    def observer(m, partis, arrives):
        jour = releves.setdefault(m.ticks_ecoules, ({}, {}))
        for source, cible in zip((partis, arrives), jour):
            for cle, nombre in source.items(): cible[cle] = cible.get(cle, 0) + nombre
        noter(m, partis, arrives)
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, 'noter_personnes', observer)
        for _ in range(35): engine.tick(m, rng)
    debut = m.ticks_ecoules - c.FENETRE_FLUX_TICKS
    attendus = ({}, {})
    for tick, mouvements in releves.items():
        if tick >= debut:
            for source, cible in zip(mouvements, attendus):
                for cle, nombre in source.items(): cible[cle] = cible.get(cle, 0) + nombre
    assert 0 not in m.flux.jours and attendus[0] and attendus[1]
    def verifier(monde, egalite=True):
        vue = flux.flux_des_lieux(monde)
        assert set(vue) == set(monde.cells)
        sommes = dict.fromkeys(monde.routes_des_lieux.noms, 0.)
        nombre = 0
        for cid, cellule in monde.cells.items():
            assert len(vue[cid]) == len(cellule.lieux)
            for lieu in cellule.lieux:
                f = vue[cid][lieu.rang]; nombre += 1
                assert type(f['preleve_kg']) is float
                if egalite: assert f == flux_de_lieu(monde, cid, lieu.rang)
                assert [f['partis'], f['arrives']] == [a.get((cid, lieu.rang), 0) for a in attendus]
                indices = monde.routes_des_lieux.par_cellule.get(cid)
                if indices and indices[0][lieu.rang] >= 0:
                    sommes[monde.routes_des_lieux.noms[indices[0][lieu.rang]]] += f['preleve_kg']
        assert nombre == sum(len(cell.lieux) for cell in monde.cells.values()) > 0
        assert any(sommes.values())
        for nom, kg in sommes.items(): assert kg == pytest.approx(flux_de_maison(monde, nom)['preleve_kg'], rel=1e-12)
    verifier(m)
    with monkeypatch.context() as ctx:
        ctx.setattr(c, 'FENETRE_FLUX_TICKS', 29)
        with pytest.raises(AssertionError): verifier(m)
    faux = copy.deepcopy(m)
    jour = next(j for j in faux.flux.jours.values() if any(j.preleve))
    indice = next(i for i, kg in enumerate(jour.preleve) if kg > 0)
    jour.taux[indice] *= 2
    with pytest.raises(AssertionError): verifier(faux)
    jours = flux._jours_de_fenetre
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, '_jours_de_fenetre', lambda m: [j for j in jours(m) for _ in range(2)])
        with pytest.raises(AssertionError): verifier(m, egalite=False)
    fortune = SimpleNamespace(cells=m.cells, ticks_ecoules=0)
    assert all(f == {'preleve_kg': 0., 'partis': 0, 'arrives': 0} and type(f['preleve_kg']) is float
               for lignes in flux.flux_des_lieux(fortune).values() for f in lignes)


def test_flux_des_lieux_documentation():
    texte = (Path(__file__).parents[1] / 'MODELE.md').read_text()
    section = texte.split('## Les flux sur trente jours')[1].split('\n## ')[0]
    assert 'flux_des_lieux' in section


def _payer_et_mesurer(monde):
    """Isole le débit de Chantiers et le recoupe avec travail et versement."""
    avant = copy.deepcopy(monde.to_dict())
    envois = avancer_chantiers(monde)
    apres = monde.to_dict()
    sommes = {}
    for cid, cell in sorted(monde.cells.items()):
        jours = sum(n for cle, n in envois.items() if cle[0] == cid)
        travaux = lambda p: sum(e['travail_fourni'] for nom in ('rues', 'parcelles', 'batiments') for e in p[nom])
        assert jours == travaux(apres['plans'][str(cid)]) - travaux(avant['plans'][str(cid)])
        if not jours:
            continue
        bourg = next(l for l in cell.lieux if l.rang == 0)
        montant = jours * c.SALAIRE_JOURNEE_KG
        stock = next(l['stocks']['nourriture'] for l in avant['cells'][str(cid)]['lieux'] if l['rang'] == 0)
        assert bourg.stocks['nourriture'] - stock == pytest.approx(montant)
        sommes[bourg.maitre] = sommes.get(bourg.maitre, 0) + montant
    for payeur, montant in sommes.items():
        assert avant['greniers'][payeur]['nourriture'] - monde.greniers[payeur]['nourriture'] == pytest.approx(montant)
    return sommes


def _salaires(monde):
    return matiere_des_maisons(monde, {}, {}).salaires


def _verifier_salaires(observe, attendu):
    assert any(kg > 0 for kg in attendu.values())
    assert observe == attendu


def test_salaires_comptes(monkeypatch):
    monkeypatch.setattr(c, 'SALAIRE_JOURNEE_KG', 3.123456789)
    monde = _epreuve_salaire(1000)
    monde.cells[3] = copy.deepcopy(monde.cells[2]); monde.cells[3].cell_id = 3
    monde.cells[3].lieux[1].maitre = 'autre'
    for cid in (2, 3): monde.plans[cid] = copy.deepcopy(monde.plans[1])
    assert not monde.maisons and not monde.routes_des_lieux
    premier = _payer_et_mesurer(monde)
    _verifier_salaires(_salaires(monde), premier)
    monde.ticks_ecoules = 1
    monde.cells[1].lieux[1].maitre = 'autre'
    second = _payer_et_mesurer(monde)
    assert all(0 < second[m] < premier[m] for m in premier)
    attendu = {m: premier[m] + second[m] for m in premier}
    _verifier_salaires(_salaires(monde), attendu)
    for faux in ({'autre': sum(attendu.values())}, {m: 2 * n for m, n in attendu.items()},
                 {m: n / c.SALAIRE_JOURNEE_KG for m, n in attendu.items()}, {}):
        with pytest.raises(AssertionError): _verifier_salaires(faux, attendu)
    with pytest.raises(AssertionError): _verifier_salaires({}, {})
    sans = _epreuve_salaire(); sans.flux = None
    reference = _epreuve_salaire()
    assert avancer_chantiers(sans) == avancer_chantiers(reference)
    assert sans.to_dict() == reference.to_dict()


def test_salaires_fenetre(monkeypatch):
    monde = _epreuve_salaire(1000)
    premier = _payer_et_mesurer(monde)
    monde.ticks_ecoules = 1; monde.greniers['payeur']['nourriture'] = 0
    assert _payer_et_mesurer(monde) == {}
    monkeypatch.setattr(c, 'SALAIRE_JOURNEE_KG', 3.123456789)
    monde.ticks_ecoules = 2; monde.greniers['payeur']['nourriture'] = 1000
    second = _payer_et_mesurer(monde)
    total = {'payeur': premier['payeur'] + second['payeur']}
    monkeypatch.setattr(c, 'SALAIRE_JOURNEE_KG', 7)
    monde.ticks_ecoules = 3
    assert _payer_et_mesurer(monde) == {}  # Le dernier jour incomplet a achevé le bâtiment.
    monde.ticks_ecoules = 30
    _verifier_salaires(_salaires(monde), total)
    with pytest.raises(AssertionError): _verifier_salaires(second, total)
    travail = sum(e.travail_fourni for p in monde.plans.values() for nom in ('rues', 'parcelles', 'batiments') for e in getattr(p, nom))
    with pytest.raises(AssertionError): _verifier_salaires({'payeur': travail * c.SALAIRE_JOURNEE_KG}, total)
    monde.ticks_ecoules = 31
    _verifier_salaires(_salaires(monde), second)
    with pytest.raises(AssertionError): _verifier_salaires(total, second)
    with monkeypatch.context() as patch:
        patch.setattr(c, 'FENETRE_FLUX_TICKS', 31)
        _verifier_salaires(_salaires(monde), total)
    monde.ticks_ecoules = 32
    _verifier_salaires(_salaires(monde), second)
    monde.ticks_ecoules = 33
    assert _salaires(monde) == {}


def _comparer_mondes_salaires(a, b, ra, rb):
    assert a.to_dict() == b.to_dict()
    assert a.stocks_mer == b.stocks_mer
    assert ra.getstate() == rb.getstate()


def test_salaires_neutralite():
    a = _epreuve_salaire(1000); a.stocks_mer = {'fer': 7}
    for cell in a.cells.values():
        cell.lieux = [next(l for l in cell.lieux if l.rang == 0)]
        cell.lieux[0].population = cell.population; cell.lieux[0].stocks = dict(cell.stocks)
    b = copy.deepcopy(a); ra, rb = random.Random(0), random.Random(0)
    for numero in range(5):
        assert engine.tick(a, ra) == engine.tick(b, rb)
        _comparer_mondes_salaires(a, b, ra, rb)
        assert _salaires(a)['payeur'] > 0
        avant, alea, memoire = copy.deepcopy(a.to_dict()), ra.getstate(), copy.deepcopy(a.flux)
        matiere_des_maisons(a, {}, {})
        assert (a.to_dict(), ra.getstate(), a.flux) == (avant, alea, memoire)
        assert 'salaires' not in json.dumps(a.to_dict()) and 'flux' not in a.to_dict()
        for jour in b.flux.jours.values(): jour.salaires.clear()
        if numero % 2: jour_courant(b).salaires['payeur'] = 1e9
    from dataclasses import replace
    for alteration in ('grain', 'travail', 'mer'):
        faux = copy.deepcopy(b)
        if alteration == 'grain': faux.greniers['payeur']['nourriture'] += 1
        if alteration == 'mer': faux.stocks_mer['fer'] += 1
        if alteration == 'travail':
            plan = faux.plans[1]; rue = plan.rues[0]
            faux.plans[1] = replace(plan, rues=[replace(rue, travail_fourni=rue.travail_fourni - 1, en_chantier=True)])
        with pytest.raises(AssertionError): _comparer_mondes_salaires(a, faux, ra, rb)


def test_flux_affames_notes(monde, monkeypatch):
    petit = _petit()
    assert not petit.flux.jours
    flux.noter_affames(petit, set())
    assert not petit.flux.jours
    fortune = SimpleNamespace()
    flux.noter_affames(fortune, {(1, 0)})
    assert getattr(fortune, 'flux', None) is None
    m, rng = copy.deepcopy(monde), random.Random(0)

    def attendu(monde):
        return {(cid, lieu.rang) for cid, cell in monde.cells.items() for lieu in cell.lieux
                if lieu.population > 0 and lieu.duree_faim_ticks > 0}

    def controler(monde):
        t = monde.ticks_ecoules - 1
        assert monde.flux.jours[t].affames == attendu(monde)

    vu = False
    while not vu:
        engine.tick(m, rng, m.ticks_ecoules)
        controler(m)
        vu = bool(attendu(m))
    assert vu and 'affames' not in json.dumps(m.to_dict())
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, 'noter_affames', lambda *args: None)
        engine.tick(m, rng, m.ticks_ecoules)
        with pytest.raises(AssertionError):
            controler(m)


def _monde_commerce(autonome=False):
    """Quatre cellules : 1 en surplus, 2 et 3 en manque, 4 voisine de 3 seulement.

    Le surplus de 1 couvre juste le manque de 2 et de 3 : la mer n'a rien à expédier.
    Autonome, chaque cellule a exactement sa ration : rien ne passe nulle part.
    """
    populations = {1: 0, 2: 50, 3: 80, 4: 0}
    ration = c.consommation_kg_par_habitant_par_tick(MARCHANDISE_NOURRITURE)
    stocks = {cid: population * ration for cid, population in populations.items()}
    if not autonome:
        stocks = {**dict.fromkeys(populations, 0.), 1: sum(stocks.values())}
    cellules = {cid: _cellule_bourg(cid, [populations[cid], 0], [stocks[cid], 0.])
                for cid in populations}
    aretes = [{'a': 1, 'b': 2}, {'a': 1, 'b': 3}, {'a': 3, 'b': 4},
              {'a': 1, 'b': _NOEUD_MER, 'kind': 'land-sea', 'shared_length_m': 1000.0}]
    return World(cellules, aretes)


def _stocks(monde):
    return {cid: lire_stock_marchandise(cell, MARCHANDISE_NOURRITURE)
            for cid, cell in monde.cells.items()}


def _controler_petit_monde(monde, avant, total):
    apres = _stocks(monde)
    hausse = {cid: apres[cid] - avant[cid] for cid in (2, 3)}
    assert all(h > 0 for h in hausse.values())
    vers_1 = flux.commerce_par_voisine(monde, 1)
    assert list(vers_1) == [2, 3]
    for cid in (2, 3):
        assert vers_1[cid]['envoye_kg'] == pytest.approx(hausse[cid], rel=1e-12)
        assert flux.commerce_par_voisine(monde, cid)[1]['recu_kg'] == vers_1[cid]['envoye_kg']
    assert vers_1[2]['envoye_kg'] == flux.commerce_par_voisine(monde, 2)[1]['recu_kg']
    assert total[0] > 0
    envoye = sum(v['envoye_kg'] for cid in monde.cells
                 for v in flux.commerce_par_voisine(monde, cid).values())
    assert envoye == pytest.approx(total[0], rel=1e-12)
    assert flux.commerce_par_voisine(monde, 4) == {3: {'envoye_kg': 0.0, 'recu_kg': 0.0}}
    assert all(_NOEUD_MER not in flux.commerce_par_voisine(monde, cid) for cid in monde.cells)
    with pytest.raises(ValueError):
        flux.commerce_par_voisine(monde, 999)


def test_commerce_par_voisine_petit_monde(monkeypatch):
    def jouer():
        monde = _monde_commerce()
        avant, total = _stocks(monde), [0.]
        engine._apply_commerce(monde, total)
        return monde, avant, total

    monde, avant, total = jouer()
    _controler_petit_monde(monde, avant, total)
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, 'noter_commerce', lambda *args: None)
        muet = jouer()
        with pytest.raises(AssertionError):
            _controler_petit_monde(*muet)
    monde, avant, total = jouer()
    jour = monde.flux.jours[monde.ticks_ecoules]
    jour.commerce = {(b, a): kilos for (a, b), kilos in jour.commerce.items()}
    with pytest.raises(AssertionError):
        _controler_petit_monde(monde, avant, total)


def test_commerce_absent_aucun_jour(monkeypatch):
    monde = _monde_commerce(autonome=True)
    avant = copy.deepcopy(monde.to_dict())
    total = [0.]
    engine._apply_commerce(monde, total)

    def controler(m):
        assert total[0] == 0
        assert not m.flux.jours
        assert m.to_dict() == avant
    controler(monde)
    flux.noter_commerce(monde, [])
    controler(monde)
    fortune = SimpleNamespace()
    flux.noter_commerce(fortune, [(1, 2, 3.0, (1, 2))])
    assert not hasattr(fortune, 'flux')

    def trop_tot(m, transferts):
        flux.jour_courant(m)
        if not transferts:
            return
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, 'noter_commerce', trop_tot)
        flux.noter_commerce(monde, [])
        with pytest.raises(AssertionError):
            controler(monde)


def _jouer_mesurant_la_mer(monde, nombre, muet):
    """Rend, par tick, (commerce terrestre rendu par tick, jour de flux) ; monde et rng avancent."""
    rng, mesures = random.Random(0), []
    ancien = engine._appliquer_flux_maritimes
    part = [0.]

    def enveloppe(world, marchandise, debark, expedition, quai, total, chemins):
        avant = total[0]
        ancien(world, marchandise, debark, expedition, quai, total, chemins)
        part[0] += total[0] - avant

    with pytest.MonkeyPatch.context() as ctx:
        ctx.setattr(engine, '_appliquer_flux_maritimes', enveloppe)
        if muet:
            ctx.setattr(flux, 'noter_commerce', lambda *args: None)
        for _ in range(nombre):
            part[0] = 0.
            t = monde.ticks_ecoules
            rendu = engine.tick(monde, rng)
            jour = monde.flux.jours.get(t)
            mesures.append((rendu - part[0], copy.deepcopy(jour)))
    return rng, mesures


def test_commerce_par_voisine_monde_reel(monde, monkeypatch):
    reel, muet = copy.deepcopy(monde), copy.deepcopy(monde)
    rng_a, vus = _jouer_mesurant_la_mer(reel, 31, False)
    rng_b, muets = _jouer_mesurant_la_mer(muet, 31, True)
    cellules = set(reel.cells)
    aretes = {(e['a'], e['b']) for e in reel.adjacency}
    aretes |= {(b, a) for a, b in aretes}
    sans_commerce = 0
    for (terrestre, jour), (_, jour_muet) in zip(vus, muets):
        commerce = jour.commerce if jour is not None else {}
        assert sum(commerce.values()) == pytest.approx(terrestre, rel=1e-9, abs=1e-9)
        for a, b in commerce:
            assert a in cellules and b in cellules and (a, b) in aretes
        if terrestre == 0:
            sans_commerce += 1
            assert commerce == {}
            assert jour == jour_muet
    print(f'ticks sans commerce terrestre : {sans_commerce}')
    assert sans_commerce < len(vus)
    assert any(terrestre > 0 for terrestre, _ in vus)
    assert reel.to_dict() == muet.to_dict()
    assert rng_a.getstate() == rng_b.getstate()
    relevé = sum(v['envoye_kg'] for cid in reel.cells
                 for v in flux.commerce_par_voisine(reel, cid).values())
    assert relevé == pytest.approx(sum(t for t, _ in vus[1:]), rel=1e-9)

    def bruit(m, transferts):
        # La plus petite quantité que la photographie porte (10^-6 kg), écrite au
        # bourg de la cellule qui envoie et à sa cellule. Avec la soudure, les
        # stocks font des millions de kilos et le premier mois ne voit presque plus
        # de commerce : le seul receveur est affamé, il mange tout ce qu'il reçoit,
        # et 1e-9 kg écrit chez lui se perdait dans sa dette arrondie.
        for source, _, _, _ in transferts:
            for porteur in (m.cells[source], m.cells[source].lieux[0]):
                ecrire_stock_marchandise(porteur, MARCHANDISE_NOURRITURE,
                                         lire_stock_marchandise(porteur, MARCHANDISE_NOURRITURE)
                                         + 10.0 ** -c.SNAPSHOT_FLOAT_DECIMALS)
    faux = copy.deepcopy(monde)
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, 'noter_commerce', bruit)
        _jouer_mesurant_la_mer(faux, 31, False)
    assert faux.to_dict() != reel.to_dict()
    sans = sum(sum(j.commerce.values()) for _, j in muets if j is not None)
    assert sans == 0 and sum(t for t, _ in muets) > 0


def test_commerce_par_voisine_fenetre(monkeypatch):
    m = _monde_commerce()
    t = 7
    m.flux = Flux()
    m.flux.jours[t] = flux.JourDeFlux(t, commerce={(1, 2): 5.0})
    m.ticks_ecoules = t + c.FENETRE_FLUX_TICKS
    assert flux.commerce_par_voisine(m, 1)[2]['envoye_kg'] == 5.0
    m.ticks_ecoules = t + c.FENETRE_FLUX_TICKS + 1
    assert flux.commerce_par_voisine(m, 1)[2]['envoye_kg'] == 0.0
    with monkeypatch.context() as ctx:
        ctx.setattr(flux, '_jours_de_fenetre', lambda monde: list(monde.flux.jours.values()))
        assert flux.commerce_par_voisine(m, 1)[2]['envoye_kg'] == 5.0


def test_commerce_par_voisine_documentation():
    texte = (Path(__file__).parents[1] / 'MODELE.md').read_text(encoding='utf-8')
    titre, sous = '## Le commerce entre cellules', '### Le relevé par voisine'

    def controler(document):
        section = document.split(titre)[1].split('\n## ')[0]
        soustexte = section.split(sous)[1].split('\n### ')[0]
        assert all(mot in soustexte for mot in (
            'commerce_par_voisine', 'noter_commerce', 'FENETRE_FLUX_TICKS', 'to_dict',
            'envoye_kg', 'recu_kg', 'mer'))
        flux_section = document.split('## Les flux sur trente jours')[1].split('\n## ')[0]
        assert 'et le commerce ne sont pas comptés' not in flux_section
        assert 'commerce_par_voisine' in flux_section
    controler(texte)
    prive = texte.replace(sous, '### Autre sous-section')
    with pytest.raises((AssertionError, IndexError)):
        controler(prive)
    readme = (Path(__file__).parents[1] / 'README.md').read_text(encoding='utf-8')
    assert 'voisine' in readme
