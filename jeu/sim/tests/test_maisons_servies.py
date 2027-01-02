"""Maisons servies : comparaison au monde réel et contre-épreuves des contrôles."""

import copy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
import json
import math
from pathlib import Path
import statistics
import time
from urllib.parse import urlencode

import pytest

from sim.flux import est_clos, flux_de_lieu, flux_de_maison, jour_courant
from sim.maisons_servies import (
    MaisonInconnue, avec_les_sources, document_de_maison, liste_des_maisons, matiere_des_maisons,
)
from sim.noms import CHEMIN_NOMS, charger_chefs_lieux, nom_de_seigneur, noms_depuis_monde
from sim.personnages import fiche_plausible
from sim.places import places_du_monde
from sim.projection import projeter_epsg3035
from sim.seigneuries import charger_seigneuries
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_monde import requete_service
from sim.tests.test_monde import lancer_service


CHAMPS_KG = ('preleve_kg', 'recu_kg', 'du_envoye_kg', 'mange_en_route_kg', 'rendu_kg')
CHAMPS_FICHE = {
    'id', 'nom', 'sorte', 'suzerain', 'siege', 'lieux', 'part', 'grenier',
    'flux_30j', 'absents', 'tick', 'date', 'source', 'chef', 'branche_de',
}
DONNEES = Path(__file__).parents[2] / 'data'


def _sans_sources(fiche):
    """La fiche servie privée de ce que seul le service ajoute : les champs de la photographie."""
    nue = {cle: v for cle, v in fiche.items() if cle not in ('source', 'chef', 'branche_de')}
    nue['lieux'] = [{cle: v for cle, v in lieu.items() if cle != 'source'} for lieu in fiche['lieux']]
    nue['absents'] = {cle: v for cle, v in fiche['absents'].items() if cle not in ('source', 'chef')}
    return nue


def _lire(port, chemin, methode='GET', intention=None):
    corps = None if intention is None else json.dumps(intention).encode('utf-8')
    statut, document, octets = requete_service(port, chemin, methode, corps)
    assert statut == 200, document
    return document, octets


def _route(identifiant):
    return '/maison?' + urlencode({'id': identifiant})


def _preparer(serveur, port, jours=35):
    _lire(port, '/intention', 'POST', {
        'type': 'choisir_depart', 'seigneurie': charger_seigneuries()[0].id,
    })
    _lire(port, '/tick?n=1', 'POST')
    _lire(port, '/intention', 'POST', {
        'type': 'fixer_part', 'maison': serveur.world.maison_du_joueur, 'part': 0.25,
    })
    _lire(port, f'/tick?n={jours}', 'POST')


@pytest.fixture(scope='module')
def service():
    with _service_local() as (serveur, port):
        _preparer(serveur, port)
        yield serveur, port


@pytest.fixture(scope='module')
def documents(service):
    serveur, port = service
    liste = _lire(port, '/maisons')[0]
    fiches = {m['id']: _lire(port, _route(m['id']))[0] for m in liste['maisons']}
    lieux = {cid: _lire(port, f'/lieu?cell={cid}')[0] for cid in serveur.world.cells}
    return liste, fiches, lieux


def _tenus(monde, identifiant):
    return sorted((cid, l.rang) for cid, c in monde.cells.items()
                  for l in c.lieux if l.maitre == identifiant)


def _verifier_liste(document, monde):
    registre = sorted(monde.maisons, key=lambda m: m.id)
    assert registre
    assert set(document) == {'tick', 'date', 'nombre', 'maisons'}
    assert document['tick'] == monde.ticks_ecoules
    assert document['date'] == monde.date_simulation
    assert document['nombre'] == len(document['maisons']) == len(registre)
    assert [m['id'] for m in document['maisons']] == [m.id for m in registre]
    for entree, maison in zip(document['maisons'], registre):
        assert set(entree) == {'id', 'nom', 'sorte', 'suzerain', 'siege', 'lieux'}
        assert entree['sorte'] == maison.sorte
        assert entree['suzerain'] == maison.suzerain
        assert entree['siege'] == (None if maison.cell_id is None else {
            'cell_id': maison.cell_id, 'rang': maison.rang,
        })
        assert entree['lieux'] == len(_tenus(monde, maison.id))


def test_liste_complete_et_contre_epreuves(service, documents):
    document = documents[0]
    _verifier_liste(document, service[0].world)
    ampute = copy.deepcopy(document)
    ampute['maisons'].pop()
    ampute['nombre'] -= 1
    change = copy.deepcopy(document)
    change['maisons'][0]['suzerain'] = 'autre-suzerain'
    for faux in (ampute, change):
        with pytest.raises(AssertionError):
            _verifier_liste(faux, service[0].world)


def _verifier_fiche(document, monde, lieux):
    identifiant = document['id']
    maison = next(m for m in monde.maisons if m.id == identifiant)
    assert set(document) == CHAMPS_FICHE
    assert document['sorte'] == maison.sorte
    assert document['suzerain'] == maison.suzerain
    assert document['tick'] == monde.ticks_ecoules
    assert document['date'] == monde.date_simulation
    assert document['part'] == monde.parts[identifiant]
    assert document['grenier'] == monde.greniers[identifiant]
    tenus = _tenus(monde, identifiant)
    assert _sans_sources(document)['lieux'] == [{'cell_id': cid, 'rang': rang} for cid, rang in tenus]
    assert all(set(lieu) == {'cell_id', 'rang', 'source'} and lieu['source'].strip() for lieu in document['lieux'])
    flux = document['flux_30j']
    assert set(flux) == set(CHAMPS_KG) | {'partis_personnes', 'arrives_personnes'}
    assert {cle: flux[cle] for cle in CHAMPS_KG} == flux_de_maison(monde, identifiant)
    for champ in ('partis', 'arrives'):
        assert flux[champ + '_personnes'] == sum(
            flux_de_lieu(monde, cid, rang)[champ] for cid, rang in tenus)
    siege = document['siege']
    assert set(siege) == {'cell_id', 'rang', 'nom', 'point'}
    assert (siege['cell_id'], siege['rang']) == (maison.cell_id, maison.rang)
    if siege['cell_id'] is not None:
        assert siege['point'] == next(l['point'] for l in lieux[siege['cell_id']]['lieux']
                                      if l['rang'] == siege['rang'])


def test_toutes_les_fiches_exactes_et_contre_epreuves(service, documents):
    serveur, port = service
    _, fiches, lieux = documents
    assert fiches and len(fiches) == len(serveur.world.maisons)
    assert _lire(port, '/monde')[0]['tick'] == serveur.world.ticks_ecoules
    for fiche in fiches.values():
        _verifier_fiche(fiche, serveur.world, lieux)
    for champ in ('preleve_kg', 'du_envoye_kg', 'mange_en_route_kg', 'partis_personnes'):
        assert any(f['flux_30j'][champ] > 0 for f in fiches.values())
    joueur = fiches[serveur.world.maison_du_joueur]
    assert joueur['part'] == 0.25 and joueur['flux_30j']['du_envoye_kg'] > 0
    assert _lire(port, _route(joueur['suzerain']))[0] == fiches[joueur['suzerain']]
    faux = copy.deepcopy(joueur)
    faux['flux_30j']['preleve_kg'] += 1e-9
    with pytest.raises(AssertionError):
        _verifier_fiche(faux, serveur.world, lieux)
    autre = next(f for f in fiches.values()
                 if f['id'] != joueur['id'] and f['flux_30j']['partis_personnes'] > 0)
    cid, rang = next((cid, rang) for cid, rang in _tenus(serveur.world, autre['id'])
                    if flux_de_lieu(serveur.world, cid, rang)['partis'] > 0)
    faux = copy.deepcopy(joueur)
    faux['flux_30j']['partis_personnes'] += flux_de_lieu(serveur.world, cid, rang)['partis']
    with pytest.raises(AssertionError):
        _verifier_fiche(faux, serveur.world, lieux)


def _verifier_noms(document, maison, noms, lieux):
    # Une plausible se nomme « Seigneur de <lieu de son siège> » d'après le nom servi de ce lieu ; elle ne prend ni son
    # identifiant ni un nom de liste.
    if maison.sorte == 'plausible':
        siege = next(l['nom'] for l in lieux[maison.cell_id]['noms']['lieux'] if l['rang'] == maison.rang)
        attendu = nom_de_seigneur(siege, charger_chefs_lieux().regions.get(maison.cell_id) if maison.rang == 0 else None)
        assert noms[maison.cell_id]['maisons'][maison.id]['nom'] == attendu
        assert noms[maison.cell_id]['maisons'][maison.id]['sorte'] == 'plausible'
    else:
        attendu = maison.nom
    assert document['nom'] == attendu
    if maison.sorte == 'plausible':
        assert document['nom'] != maison.id
    if maison.cell_id is not None:
        assert document['siege']['nom'] == next(
            l['nom'] for l in lieux[maison.cell_id]['noms']['lieux'] if l['rang'] == maison.rang)
    else:
        assert document['siege']['nom'] == maison.siege


def test_noms_du_monde_et_contre_epreuve(service, documents):
    noms = noms_depuis_monde(service[0].world)
    _, fiches, lieux = documents
    compteurs = {True: 0, False: 0}
    for maison in service[0].world.maisons:
        _verifier_noms(fiches[maison.id], maison, noms, lieux)
        compteurs[maison.sorte == 'plausible'] += 1
        assert next(m['nom'] for m in documents[0]['maisons'] if m['id'] == maison.id) == fiches[maison.id]['nom']
    assert all(compteurs.values())
    plausible = next(m for m in service[0].world.maisons if m.sorte == 'plausible')
    with pytest.raises(AssertionError):
        _verifier_noms(fiches[plausible.id] | {'nom': plausible.id}, plausible, noms, lieux)
    with pytest.raises(AssertionError):
        _verifier_noms(fiches[plausible.id] | {'nom': 'Maison inventée'}, plausible, noms, lieux)


def noms_des_listes():
    """Tous les noms des listes `maisons` de noms-1400.json, à la casse près."""
    document = json.loads(CHEMIN_NOMS.read_text(encoding='utf-8'))
    return {nom.casefold() for listes in document['aires'].values() for nom in listes['maisons']}


def fautes_des_plausibles(servis, plausibles, interdits):
    """Les fautes des maisons plausibles servies. `servis` : (origine, identifiant, fiche) ; `plausibles` : les
    identifiants des maisons plausibles du registre ; `interdits` : les noms qu'une liste porte. Une plausible
    est servie avec sa sorte, sans le nom d'une liste, et deux plausibles ne portent jamais le même nom."""
    retenus = [(origine, i, fiche) for origine, i, fiche in servis if i in plausibles]
    fautes = [] if retenus else ['échantillon vide : aucune maison plausible servie']
    porteurs = {}
    for origine, i, fiche in retenus:
        if fiche.get('sorte') != 'plausible':
            fautes.append(f"{origine}, {i} : sorte {fiche.get('sorte')!r} au lieu de 'plausible'")
        nom = fiche.get('nom')
        if not isinstance(nom, str) or not nom.strip():
            fautes.append(f'{origine}, {i} : nom absent')
            continue
        if nom.casefold() in interdits:
            fautes.append(f'{origine}, {i} : {nom!r} est un nom tiré d\'une liste')
        porteurs.setdefault(nom.casefold(), set()).add(i)
    fautes += [f'{nom!r} porté par {sorted(ids)}' for nom, ids in sorted(porteurs.items()) if len(ids) > 1]
    return fautes


def _plausibles_servies(monde, liste, lieux):
    """(origine, identifiant, fiche) des maisons plausibles du bloc `noms.maisons` de chaque /lieu et de /maisons."""
    servis = [(f'/lieu?cell={cid}', i, fiche) for cid, doc in sorted(lieux.items()) for i, fiche in doc['noms']['maisons'].items()]
    return servis + [('/maisons', entree['id'], entree) for entree in liste['maisons']]


def test_maisons_plausibles_servies_comme_telles_sans_nom_de_liste(service, documents):
    monde = service[0].world
    liste, _, lieux = documents
    plausibles = {m.id for m in monde.maisons if m.sorte == 'plausible'}
    interdits = noms_des_listes()
    assert plausibles and interdits
    servis = _plausibles_servies(monde, liste, lieux)
    assert not fautes_des_plausibles(servis, plausibles, interdits)
    assert sum(1 for origine, i, _ in servis if i in plausibles and origine != '/maisons') >= len(plausibles) // 2
    # Contre-épreuves : chaque faute est vue.
    origine, i, fiche = next(s for s in servis if s[1] in plausibles and s[0] != '/maisons')
    autre = next(s for s in servis if s[1] in plausibles and s[1] != i)
    liste_de_noms = sorted(interdits)[0]
    fiche_sans_sorte = {cle: v for cle, v in fiche.items() if cle != 'sorte'}
    for faux, attendu in (
            ([(origine, i, fiche | {'nom': liste_de_noms.upper()})], 'nom tiré d\'une liste'),
            ([(origine, i, fiche_sans_sorte)], 'sorte None'),
            ([(origine, i, fiche | {'sorte': 'historique'})], "sorte 'historique'"),
            ([(origine, i, fiche), (autre[0], autre[1], autre[2] | {'nom': fiche['nom']})], 'porté par'),
            ([(origine, i, fiche | {'nom': None})], 'nom absent'),
            ([], 'échantillon vide'),
            ([(origine, 'maison-inconnue', fiche)], 'échantillon vide')):
        fautes = fautes_des_plausibles(faux, plausibles, interdits)
        assert any(attendu in f for f in fautes), (attendu, fautes)


def _verifier_absents(document):
    nuls = {cle for cle in ('nom', 'part', 'grenier', 'source', 'chef') if document[cle] is None}
    if document['siege']['point'] is None:
        nuls.add('siege')
    assert set(document['absents']) == nuls
    assert all(document['absents'].values())


def test_absences_declarees_et_contre_epreuve(service, documents):
    for fiche in documents[1].values():
        _verifier_absents(fiche)
    hors_carte = [m for m in service[0].world.maisons if m.cell_id is None]
    assert hors_carte
    for maison in hors_carte:
        fiche = documents[1][maison.id]
        assert fiche['siege'] == {'cell_id': None, 'rang': None, 'nom': maison.siege, 'point': None}
        assert fiche['absents']['siege'] == maison.hors_carte
    fiche = next(f for f in documents[1].values() if not f['absents'])
    for champ in ('nom', 'chef', 'source'):
        with pytest.raises(AssertionError):
            _verifier_absents(fiche | {champ: None})


def test_matiere_pure_absences_et_mesures_vides(service):
    serveur, _ = service
    monde = serveur.world
    plausible = next(m for m in monde.maisons if m.sorte == 'plausible')
    noms = copy.deepcopy(serveur._noms)
    del noms[plausible.cell_id]['maisons'][plausible.id]
    parts, greniers = monde.parts.copy(), monde.greniers.copy()
    avant = monde.to_dict()
    try:
        del monde.parts[plausible.id]
        del monde.greniers[plausible.id]
        matiere = matiere_des_maisons(monde, noms, serveur._places_des_lieux())
        fiche = avec_les_sources(document_de_maison(matiere, plausible.id), matiere, serveur._sources_des_pays())
        _verifier_absents(fiche)
        assert fiche['nom'] is fiche['part'] is fiche['grenier'] is None
        assert str(plausible.cell_id) in fiche['absents']['nom']
        with pytest.raises(FrozenInstanceError):
            matiere.tick = -1
        with pytest.raises(MaisonInconnue, match='inconnue'):
            document_de_maison(matiere, 'inconnue')
    finally:
        monde.parts.update(parts)
        monde.greniers.update(greniers)
    assert monde.to_dict() == avant
    matiere = matiere_des_maisons(monde, serveur._noms, serveur._places_des_lieux())
    sans_routes = next(m for m in monde.maisons if m.id not in monde.routes_des_lieux.noms)
    fiche = document_de_maison(matiere, sans_routes.id)
    assert all(fiche['flux_30j'][champ] == 0 for champ in CHAMPS_KG)
    assert fiche['lieux'] == []
    vide = replace(matiere, greniers=matiere.greniers | {plausible.id: {}})
    fiche = document_de_maison(vide, plausible.id)
    assert fiche['grenier'] == {} and 'grenier' not in fiche['absents']
    assert liste_des_maisons(matiere)['nombre'] == len(monde.maisons)


def test_refus_sans_effet_et_tick_zero(service):
    _, port = service
    avant = _lire(port, '/monde')[1]
    statut, document, _ = requete_service(port, '/maison?id=maison-inconnue')
    assert statut == 404
    assert document == {'erreur': "maison inconnue : reçu 'maison-inconnue'"}
    for chemin, recu in (('/maison', None), ('/maison?id=', ''), ('/maison?id=a&id=b', ['a', 'b'])):
        statut, document, _ = requete_service(port, chemin)
        assert statut == 400
        assert document == {'erreur': f'paramètre id invalide : reçu {recu!r}, attendu un identifiant de maison'}
    assert _lire(port, '/monde')[1] == avant
    with _service_local() as (serveur, neuf):
        assert _lire(neuf, '/maisons')[0]['tick'] == 0
        assert _lire(neuf, _route(serveur.world.maisons[0].id))[0]['tick'] == 0


def _tables(nom):
    return json.loads((DONNEES / nom).read_text(encoding='utf-8'))


def _source_de_maison_attendue(identifiant, sorte):
    """Le texte de la table brute ; `None` pour un seigneur plausible."""
    if sorte == 'plausible':
        return None
    numero = int(identifiant.rsplit('-', 1)[1])
    if sorte == 'seigneurie':
        return next(s['source'] for s in _tables('seigneuries-1400.json')['seigneuries'] if s['id'] == numero)
    if sorte == 'vassal':
        return next(v['source'] for v in _tables('vassaux-1400.json')['vassaux'] if v['id'] == numero)
    puissances = _tables('puissances-1400.json')
    if sorte == 'grande maison':
        return next(m['source'] for m in puissances['maisons'] if m['id'] == numero)
    return min((a for a in puissances['ancres'] if a['puissance'] == numero), key=lambda a: a['id'])['source']


def _sources_des_lieux_attendues(monde):
    """(cell_id, rang) → (origine, texte), lus dans la table brute des frontières et les places du monde."""
    document, places = _tables('frontieres-1400.json'), places_du_monde(monde)
    partages = {p['cell_id']: p['villes'] for p in document['partages']}
    pays = {cid: ligne['source'] for ligne in document['pays'] for cid in ligne['cellules']}
    raisons = {t['id']: t['raison'] for t in document['terres_sans_etat']}
    terres = {l['cell_id']: raisons[l['terre']] for l in document['lacunes']}
    departs = {m.cell_id: _source_de_maison_attendue(m.id, m.sorte) for m in monde.maisons if m.sorte == 'seigneurie'}
    attendues = {}
    for cid, cellule in monde.cells.items():
        for lieu in cellule.lieux:
            if cid in departs and lieu.maitre.startswith('seigneurie-'):
                attendues[cid, lieu.rang] = ('départ', departs[cid])
            elif cid in partages:
                place = places[cid][lieu.rang]
                distances = []
                for indice, ville in enumerate(partages[cid]):
                    x, y = projeter_epsg3035(ville['lat'], ville['lon'])
                    distances.append(((place.x_m - x) ** 2 + (place.y_m - y) ** 2, indice))
                attendues[cid, lieu.rang] = ('partage', partages[cid][min(distances)[1]]['source'])
            elif cid in pays:
                attendues[cid, lieu.rang] = ('pays', pays[cid])
            else:
                attendues[cid, lieu.rang] = ('sans État', terres[cid])
    return attendues


def _chef_attendu(maison, noms):
    """(chef, lacune) d'après le catalogue brut ; un plausible prend le prénom de son bloc de noms."""
    if maison.sorte == 'plausible':
        fiche = fiche_plausible(maison.id, noms[maison.cell_id]['maisons'][maison.id])
    else:
        fiche = next(c for c in _tables('personnages-1400.json')['chefs'] if c['maison'] == maison.id)
    if fiche['nom'] is None:
        return None, fiche['lacunes']['identite']
    return {'nom': fiche['nom'], 'naissance': fiche['naissance'], 'source': fiche['sources']['identite']}, None


def _verifier_sources(fiche, maison, noms, lieux_attendus):
    source = _source_de_maison_attendue(maison.id, maison.sorte)
    assert fiche['source'] == source
    assert ('source' in fiche['absents']) == (source is None)
    chef, lacune = _chef_attendu(maison, noms)
    assert fiche['chef'] == chef
    assert fiche['absents'].get('chef') == lacune
    for lieu in fiche['lieux']:
        assert lieu['source'] == lieux_attendus[lieu['cell_id'], lieu['rang']][1], (maison.id, lieu)
    _verifier_absents(fiche)


@pytest.fixture(scope='module')
def attendus_des_sources(service):
    monde = service[0].world
    return noms_depuis_monde(monde), _sources_des_lieux_attendues(monde)


def test_chaque_fiche_dit_sa_source_son_chef_et_la_source_de_ses_lieux(service, documents, attendus_des_sources):
    monde = service[0].world
    noms, lieux = attendus_des_sources
    for maison in monde.maisons:
        _verifier_sources(documents[1][maison.id], maison, noms, lieux)
    # Chaque sorte de maison et chaque origine de la source d'un lieu a été jugée ; des maisons sans chef aussi.
    assert {m.sorte for m in monde.maisons} == {'grande maison', 'institution', 'seigneurie', 'vassal', 'plausible'}
    servis = {(l['cell_id'], l['rang']) for f in documents[1].values() for l in f['lieux']}
    assert {lieux[couple][0] for couple in servis} == {'départ', 'partage', 'pays', 'sans État'}
    assert any(f['chef'] is None for f in documents[1].values())
    liste = documents[0]
    assert all(not {'source', 'chef'} & set(entree) for entree in liste['maisons'])


@pytest.mark.parametrize('identifiant,chef', [
    ('grande-12', 'Amédée VIII de Savoie'), ('institution-101', 'Guillaume Ier de Rarogne'),
    ('seigneurie-1', 'Robert Ier de Bar'), ('vassal-1', 'Amédée de Savoie-Achaïe'), ('plausible', None),
])
def test_une_maison_de_chaque_sorte(service, documents, attendus_des_sources, identifiant, chef):
    monde = service[0].world
    noms, lieux = attendus_des_sources
    if identifiant == 'plausible':
        identifiant = next(m.id for m in monde.maisons if m.sorte == 'plausible')
    maison = next(m for m in monde.maisons if m.id == identifiant)
    fiche = documents[1][identifiant]
    _verifier_sources(fiche, maison, noms, lieux)
    if maison.sorte == 'plausible':
        assert fiche['source'] is None and fiche['chef']['source'] is None and fiche['chef']['naissance'] is None
        assert fiche['chef']['nom'].strip() and 'chef' not in fiche['absents'] and fiche['absents']['source']
    else:
        assert fiche['chef']['nom'] == chef and 'https://' in fiche['source']
        assert fiche['chef']['source']['url'].startswith('https://') and fiche['chef']['source']['fait']
    # Contre-épreuves : la source d'une autre maison, un chef anonyme ou retiré sans raison, la source
    # d'un lieu changée.
    autre = documents[1]['grande-3']
    premier, *reste = fiche['lieux']
    for faux in (fiche | {'source': autre['source']}, fiche | {'chef': fiche['chef'] | {'nom': ''}},
                 fiche | {'chef': None}, fiche | {'chef': fiche['chef'] | {'source': autre['chef']['source']}},
                 fiche | {'lieux': [premier | {'source': autre['lieux'][0]['source']}, *reste]}):
        with pytest.raises(AssertionError):
            _verifier_sources(faux, maison, noms, lieux)


def test_une_maison_sans_chef_connu_dit_la_lacune(service, documents, attendus_des_sources):
    maison = next(m for m in service[0].world.maisons if m.id == 'grande-21')
    noms, lieux = attendus_des_sources
    fiche = documents[1][maison.id]
    _verifier_sources(fiche, maison, noms, lieux)
    assert fiche['chef'] is None and fiche['absents']['chef']
    with pytest.raises(AssertionError):
        _verifier_sources(fiche | {'absents': {k: v for k, v in fiche['absents'].items() if k != 'chef'}},
                          maison, noms, lieux)


@pytest.mark.parametrize('origine', ['départ', 'partage', 'pays', 'sans État'])
def test_un_lieu_de_chaque_origine(documents, attendus_des_sources, origine):
    _, lieux = attendus_des_sources
    servis = {(l['cell_id'], l['rang']): l['source'] for f in documents[1].values() for l in f['lieux']}
    couple = min(c for c in servis if lieux[c][0] == origine)
    assert servis[couple] == lieux[couple][1]
    # Contre-épreuve : le texte d'une autre origine n'est pas le sien.
    ailleurs = min(c for c in servis if lieux[c][0] != origine and lieux[c][1] != lieux[couple][1])
    assert servis[couple] != lieux[ailleurs][1]


def test_un_lieu_pris_garde_sa_source_de_1400(service):
    serveur, _ = service
    monde, sources = serveur.world, serveur._sources_des_pays()

    def fiche_de(monde, identifiant):
        matiere = matiere_des_maisons(monde, serveur._noms, serveur._places_des_lieux())
        return avec_les_sources(document_de_maison(matiere, identifiant), matiere, sources)

    avant = fiche_de(monde, 'grande-12')['lieux'][0]
    copie = copy.deepcopy(monde)
    next(l for l in copie.cells[avant['cell_id']].lieux if l.rang == avant['rang']).maitre = 'grande-3'
    assert avant in fiche_de(copie, 'grande-3')['lieux']


def _verifier_publication(document, attendu):
    for champ in ('grenier', 'part', 'flux_30j', 'tick'):
        assert document[champ] == attendu[champ]


def test_publication_figee_et_cache_a_la_demande(monkeypatch):
    import sim.service as module

    with _service_local() as (serveur, port):
        _preparer(serveur, port)
        origine = module.matiere_des_maisons
        for copie_correcte in (True, False):
            with monkeypatch.context() as patch:
                if not copie_correcte:
                    def partager(monde, noms, places):
                        return replace(origine(monde, noms, places), greniers=monde.greniers)
                    patch.setattr(module, 'matiere_des_maisons', partager)
                _lire(port, '/tick?n=1', 'POST')
                etat = serveur.etat_publie
                assert etat.octets_maisons == {}
                monde = serveur.world
                identifiant = monde.maison_du_joueur
                attendu = {'part': monde.parts[identifiant], 'grenier': dict(monde.greniers[identifiant]),
                           'flux_30j': flux_de_maison(monde, identifiant), 'tick': monde.ticks_ecoules}
                tenus = _tenus(monde, identifiant)
                attendu['flux_30j'].update({champ + '_personnes': sum(
                    flux_de_lieu(monde, cid, rang)[champ] for cid, rang in tenus)
                    for champ in ('partis', 'arrives')})
                panier = monde.greniers[identifiant]
                marchandise = next(iter(panier))
                panier[marchandise] += 1000
                monde.parts[identifiant] = 0.9
                indice = monde.routes_des_lieux.noms.index(identifiant)
                # Les jours clos ne s'écrivent plus (test_flux) : le monde ouvre un jour neuf.
                jour_courant(monde).preleve[indice] += 1
                # Même avec le verrou du tick pris, la première lecture doit répondre.
                with ThreadPoolExecutor(max_workers=1) as lecteur:
                    with serveur.verrou_tick:
                        document, octets = lecteur.submit(_lire, port, _route(identifiant)).result(timeout=5)
                if copie_correcte:
                    _verifier_publication(document, attendu)
                else:
                    with pytest.raises(AssertionError):
                        _verifier_publication(document, attendu)
                assert _lire(port, _route(identifiant))[1] == octets
                assert len(etat.octets_maisons) == 1
                _lire(port, '/maisons')
                assert len(etat.octets_maisons) == 2
                assert _lire(port, '/maisons')[0]['tick'] == attendu['tick']
                _lire(port, '/tick?n=1', 'POST')
                assert _lire(port, _route(identifiant))[0]['tick'] == attendu['tick'] + 1


def test_serialisation_unique_et_concurrente(service, monkeypatch):
    import sim.service as module

    serveur, port = service
    appels = {'document_de_maison': 0, 'liste_des_maisons': 0}
    for nom in appels:
        fonction = getattr(module, nom)

        def compter(*args, _nom=nom, _fonction=fonction):
            assert serveur.verrou_maisons.locked()
            appels[_nom] += 1
            return _fonction(*args)

        monkeypatch.setattr(module, nom, compter)
    serveur.etat_publie = serveur._construire_etat(0, -1)
    assert not any(appels.values())
    assert serveur.etat_publie.octets_maisons == {}
    route = _route(serveur.world.maisons[0].id)
    with ThreadPoolExecutor(max_workers=4) as lecteurs:
        reponses = list(lecteurs.map(lambda chemin: _lire(port, chemin), [route, '/maisons'] * 2))
    assert reponses[0][1] == reponses[2][1]
    assert reponses[1][1] == reponses[3][1]
    assert all(nombre == 1 for nombre in appels.values())
    assert len(serveur.etat_publie.octets_maisons) == 2


def _verifier_modele(texte):
    section = texte.split('## Les maisons servies, vue dérivée')[1].split('\n## ')[0]
    assert all(mot in section for mot in (
        '/maisons', '/maison?id=', '404', 'absents', 'EtatPublie', 'personnes', 'première lecture',
        '`source`', '`chef`', '1er janvier 1400',
    ))


def test_modele_et_contre_epreuve():
    texte = (Path(__file__).parents[1] / 'MODELE.md').read_text(encoding='utf-8')
    _verifier_modele(texte)
    with pytest.raises(AssertionError):
        _verifier_modele(texte.replace('/maisons', ''))


def _verifier_photographie_documentee(texte):
    section = texte.split('## La photographie de 1400, vue dérivée')[1].split('\n## ')[0]
    assert '`maisons_du_joueur`' in section and '`document_de_maison`' in section
    assert "c'est sa seule différence" not in texte


def test_photographie_documentee():
    texte = (Path(__file__).parents[1] / 'MODELE.md').read_text(encoding='utf-8')
    _verifier_photographie_documentee(texte)
    with pytest.raises(AssertionError):
        _verifier_photographie_documentee(texte.replace('`maisons_du_joueur`', ''))


def test_maisons_du_joueur(monkeypatch):
    from sim import snapshot_export as module
    from sim.places import places_du_monde
    from sim.world import World

    monde = World.charger(0)
    noms, places = noms_depuis_monde(monde), places_du_monde(monde)
    appels = []
    def compter(*args):
        appels.append(args)
        return matiere_des_maisons(*args)
    monkeypatch.setattr(module, 'matiere_des_maisons', compter)
    assert module._maisons_du_joueur(monde, noms, places) is None
    assert not appels
    monde.maison_du_joueur = f'seigneurie-{charger_seigneuries()[0].id}'
    maison = next(m for m in monde.maisons if m.id == monde.maison_du_joueur)
    matiere = matiere_des_maisons(monde, noms, places)
    assert module._maisons_du_joueur(monde, noms, places) == {
        'maison': document_de_maison(matiere, maison.id),
        'suzerain': document_de_maison(matiere, maison.suzerain),
    }
    assert len(appels) == 1 and all(a is b for a, b in zip(appels[0], (monde, noms, places)))
    racine = next(m for m in monde.maisons if m.suzerain is None)
    monde.maison_du_joueur = racine.id
    assert module._maisons_du_joueur(monde, noms, places) == {
        'maison': document_de_maison(matiere, racine.id), 'suzerain': None,
    }
    inconnu = max(m.id for m in monde.maisons) + '-absent'
    monde.maison_du_joueur = maison.id
    monde.maisons = tuple(replace(m, suzerain=inconnu) if m.id == maison.id else m for m in monde.maisons)
    with pytest.raises(module.SnapshotExportError, match=f'maison inconnue : {inconnu}'):
        module._maisons_du_joueur(monde, noms, places)
    monde.maison_du_joueur = inconnu
    with pytest.raises(module.SnapshotExportError, match=f'maison inconnue : {inconnu}'):
        module._maisons_du_joueur(monde, noms, places)


def _verifier_egalite_photographie(document, fiches, octets):
    from sim.service import _serialiser
    assert document['tick'] == 35
    assert document['maisons_du_joueur'] == {cle: _sans_sources(fiche) for cle, fiche in fiches.items()}
    for cle, fiche in document['maisons_du_joueur'].items():
        assert _serialiser(fiche) == _serialiser(_sans_sources(json.loads(octets[cle])))


def _verifier_identite_photographie(document, joueur, suzerain):
    assert document['maisons_du_joueur']['maison']['id'] == joueur
    assert document['maisons_du_joueur']['suzerain']['id'] == suzerain


def _verifier_releve_photographie(document, releves):
    assert releves
    for fiche in document['maisons_du_joueur'].values():
        total = dict.fromkeys(CHAMPS_KG + ('partis_personnes', 'arrives_personnes'), 0)
        for kilos, partis, arrives in releves:
            for champ, nombre in zip(CHAMPS_KG, kilos[fiche['id']]):
                total[champ] += nombre
            for lieu in fiche['lieux']:
                cle = (lieu['cell_id'], lieu['rang'])
                total['partis_personnes'] += partis.get(cle, 0)
                total['arrives_personnes'] += arrives.get(cle, 0)
        for champ, nombre in total.items():
            assert fiche['flux_30j'][champ] == nombre, champ


def test_photographie_rejoue(tmp_path, monkeypatch):
    import subprocess
    import sys
    from sim import constants
    from sim.__main__ import _simulate
    from sim.snapshot_export import _round_tree, build_snapshot_document

    # Le Zab : en janvier, des gens arrivent déjà chez son suzerain, et la fiche en porte.
    terre = next(s for s in charger_seigneuries() if s.nom == 'Émirat du Zab')
    gestes, releves = [], []
    with _service_local() as (serveur, port):
        for t in range(35):
            intention = None
            if t == 0:
                intention = {'type': 'choisir_depart', 'seigneurie': terre.id}
            elif t == 1:
                joueur = serveur.world.maison_du_joueur
                assert joueur == f'seigneurie-{terre.id}'
                suzerain = next(m.suzerain for m in serveur.world.maisons if m.id == joueur)
                intention = {'type': 'fixer_part', 'maison': joueur, 'part': 0.25}
            elif t == 20:
                kg = int(serveur.world.greniers[joueur][constants.MARCHANDISE_NOURRITURE] // 2)
                assert kg > 0
                intention = {'type': 'ouvrir_grenier', 'maison': joueur, 'kg': kg}
            if intention is not None:
                gestes.append({'tick': t, 'intention': intention})
                _lire(port, '/intention', 'POST', intention)
            _lire(port, '/tick?n=1', 'POST')
            monde = serveur.world
            ids = (monde.maison_du_joueur, next(m.suzerain for m in monde.maisons if m.id == monde.maison_du_joueur))
            jour = monde.flux.jours[t]
            kilos = {identifiant: tuple(getattr(jour, champ)[monde.routes_des_lieux.noms.index(identifiant)]
                                       for champ in ('preleve', 'recu', 'du', 'mange', 'rendu')) for identifiant in ids}
            releves.append((kilos, dict(jour.partis), dict(jour.arrives)))
        servis = {cle: _lire(port, _route(identifiant)) for cle, identifiant in (('maison', joueur), ('suzerain', suzerain))}
        fiches, octets = ({cle: valeur[i] for cle, valeur in servis.items()} for i in (0, 1))
        assert all(fiches['maison']['flux_30j'][champ] > 0 for champ in CHAMPS_KG)
        assert fiches['maison']['flux_30j']['rendu_kg'] == kg
        assert fiches['maison']['part'] == 0.25
        assert fiches['maison']['grenier'] == monde.greniers[joueur]
        assert fiches['suzerain']['flux_30j']['recu_kg'] > 0
        assert sum(f['flux_30j'][c] for f in fiches.values() for c in ('partis_personnes', 'arrives_personnes')) > 0
        assert releves[4][0][joueur][0] > 0
    fichier, sortie = tmp_path / 'gestes.json', tmp_path / 'photographie.json'
    fichier.write_text(json.dumps(gestes), encoding='utf-8')
    resultat = subprocess.run([sys.executable, '-m', 'sim', '--ticks', '35', '--seed', '0',
                              '--gestes', str(fichier), '--snapshot-json', str(sortie)],
                              cwd=Path(__file__).parents[2], capture_output=True, text=True)
    assert resultat.returncode == 0, resultat.stderr
    document = json.loads(sortie.read_text(encoding='utf-8'))
    _verifier_egalite_photographie(document, fiches, octets)
    _verifier_identite_photographie(document, joueur, suzerain)
    _verifier_releve_photographie(document, releves[5:])
    faux = copy.deepcopy(document)
    faux['maisons_du_joueur']['maison']['flux_30j']['rendu_kg'] += 1
    arrondi = copy.deepcopy(document)
    arrondi['maisons_du_joueur'] = _round_tree({cle: _sans_sources(fiche) for cle, fiche in fiches.items()})
    assert arrondi != document
    for altere in (faux, arrondi):
        with pytest.raises(AssertionError):
            _verifier_egalite_photographie(altere, fiches, octets)
    inverse = document | {'maisons_du_joueur': {'maison': fiches['suzerain'], 'suzerain': fiches['maison']}}
    with pytest.raises(AssertionError):
        _verifier_identite_photographie(inverse, joueur, suzerain)
    with pytest.raises(AssertionError, match='preleve_kg'):
        _verifier_releve_photographie(document, releves[6:])
    with monkeypatch.context() as patch:
        patch.setattr(constants, 'FENETRE_FLUX_TICKS', 31)
        _, monde = _simulate(35, 0, gestes)
        trop_long = build_snapshot_document(monde, 0, 35)
    with pytest.raises(AssertionError, match='preleve_kg'):
        _verifier_releve_photographie(trop_long, releves[5:])


@pytest.mark.chronometre
def test_mesure_matiere_et_publication(capsys):
    with _service_local() as (serveur, port):
        _preparer(serveur, port, jours=34)
        assert serveur.world.ticks_ecoules == 35
        mesures = {}
        for nom, fonction in (
            ('matiere_des_maisons', lambda: matiere_des_maisons(serveur.world, serveur._noms, serveur._places_des_lieux())),
            ('_construire_etat', lambda: serveur._construire_etat(0, -1)),
        ):
            durees = []
            for _ in range(9):
                debut = time.perf_counter()
                fonction()
                durees.append((time.perf_counter() - debut) * 1000)
            mesures[nom] = statistics.median(durees)
        with capsys.disabled():
            print(f'Médianes au tick 35 (ms) : {mesures}')
        assert not serveur.etat_publie.octets_maisons


def test_maison_salaires(monkeypatch):
    from sim import chantiers, constants as c, snapshot_export
    from sim.tests.test_flux import _payer_et_mesurer, _epreuve_salaire, _verifier_salaires

    with _service_local() as (serveur, port):
        _preparer(serveur, port, jours=1)
        monde = serveur.world; joueur = monde.maison_du_joueur
        suzerain = next(m.suzerain for m in monde.maisons if m.id == joueur)
        assert 'salaires_payes_kg' not in _lire(port, _route(joueur))[0]['flux_30j']
        for maison in (joueur, suzerain):
            cid = next(cid for cid, cell in monde.cells.items() if any(l.rang == 0 and l.maitre == maison for l in cell.lieux))
            plan = _epreuve_salaire().plans[1]
            monde.plans[cid] = plan if maison == joueur else replace(plan, parcelles=[], batiments=[])
            monde.greniers[maison]['nourriture'] = 1000
        releves = {}
        def mesurer(m):
            releves[m.ticks_ecoules] = _payer_et_mesurer(m)
        monkeypatch.setattr(chantiers, 'avancer_chantiers', mesurer)
        monkeypatch.setattr(c, 'SALAIRE_JOURNEE_KG', 3.123456789)
        def verifier(fiche, maison, tick, date):
            attendu = sum(v.get(maison, 0) for t, v in releves.items() if t >= tick - c.FENETRE_FLUX_TICKS)
            assert fiche['id'] == maison and fiche['tick'] == tick and fiche['date'] == date
            _verifier_salaires({maison: fiche['flux_30j'].get('salaires_payes_kg')}, {maison: attendu})
        _lire(port, '/tick?n=1', 'POST')
        etat = serveur.etat_publie; tick, date = monde.ticks_ecoules, monde.date_simulation
        anciens_flux = copy.deepcopy(monde.flux)
        assert etat.octets_maisons == {}
        attendus = {m: document_de_maison(etat.maisons, m) for m in (joueur, suzerain)}
        assert snapshot_export._maisons_du_joueur(monde, serveur._noms, serveur._places_des_lieux()) == {
            'maison': attendus[joueur], 'suzerain': attendus[suzerain]}
        for jour in monde.flux.jours.values(): jour.salaires[joueur] = 9999
        monkeypatch.setattr(c, 'SALAIRE_JOURNEE_KG', 7)
        with ThreadPoolExecutor(max_workers=1) as lecteur:
            with serveur.verrou_tick:
                fiche = lecteur.submit(_lire, port, _route(joueur)).result(timeout=5)[0]
        verifier(fiche, joueur, tick, date)
        assert _sans_sources(fiche) == attendus[joueur]
        for maison in (joueur, suzerain):
            verifier(_lire(port, _route(maison))[0], maison, tick, date)
            assert {k: attendus[maison]['flux_30j'][k] for k in CHAMPS_KG} == flux_de_maison(monde, maison)
        faux_mutable = document_de_maison(matiere_des_maisons(monde, serveur._noms, serveur._places_des_lieux()), joueur)
        for salaire in (None, fiche['flux_30j']['salaires_payes_kg'] + 1,
                        attendus[suzerain]['flux_30j']['salaires_payes_kg']):
            faux = copy.deepcopy(fiche)
            if salaire is None: faux['flux_30j'].pop('salaires_payes_kg')
            else: faux['flux_30j']['salaires_payes_kg'] = salaire
            with pytest.raises(AssertionError): verifier(faux, joueur, tick, date)
        with pytest.raises(AssertionError): verifier(faux_mutable, joueur, tick, date)
        monde.flux = anciens_flux; monde.greniers[joueur]['nourriture'] = 0
        _lire(port, '/tick?n=1', 'POST')
        assert releves[monde.ticks_ecoules - 1] == {}
        verifier(_lire(port, _route(joueur))[0], joueur, monde.ticks_ecoules, monde.date_simulation)
        monde.greniers[joueur]['nourriture'] = 1000
        _lire(port, '/tick?n=2', 'POST')
        verifier(_lire(port, _route(joueur))[0], joueur, monde.ticks_ecoules, monde.date_simulation)
        assert document_de_maison(etat.maisons, joueur) == _sans_sources(fiche)
        _lire(port, '/tick?n=30', 'POST')
        assert 'salaires_payes_kg' not in _lire(port, _route(joueur))[0]['flux_30j']


def test_fiches_figees_du_pont():
    """Les fiches figées que relit l'aiguillage du pont sont celles du service, graine 0, tick 0."""
    dossier = Path(__file__).resolve().parents[3] / '3d/unity/Assets/ForgeLocal3D/Pont/Tests'
    ids = {s.nom: f'seigneurie-{s.id}' for s in charger_seigneuries()}
    figees = {ids[nom]: ((dossier / f'maison-{court}-graine0-tick0.json').read_bytes(), siege)
              for nom, court, siege in (('Émirat du Zab', 'zab', 10103), ('Duché de Bar', 'bar', 10430))}
    for identifiant, (octets, siege) in figees.items():
        assert json.loads(octets)['id'] == identifiant and json.loads(octets)['siege']['cell_id'] == siege
    with lancer_service(0) as port:
        for identifiant, (octets, _) in figees.items():
            assert requete_service(port, _route(identifiant))[::2] == (200, octets), identifiant
        assert requete_service(port, '/tick?n=1', 'POST')[0] == 200
        assert requete_service(port, _route(ids['Émirat du Zab']))[2] != figees[ids['Émirat du Zab']][0]


def _flux_sommes_d_un_coup(monde):
    """Les kilos de toutes les maisons, sommés par colonne sur toute la fenêtre : la façon d'avant."""
    from functools import reduce
    from itertools import zip_longest
    from operator import add
    from sim.flux import _jours_de_fenetre

    jours = list(_jours_de_fenetre(monde))
    noms = monde.routes_des_lieux.noms
    sommes = [[reduce(add, colonne, 0)
               for colonne in zip_longest(*(getattr(jour, champ) for jour in jours), fillvalue=0)]
              for champ in ('preleve', 'recu', 'du', 'mange', 'rendu')]
    sommes = [colonnes + [0] * (len(noms) - len(colonnes)) for colonnes in sommes]
    flux = dict.fromkeys((m.id for m in monde.maisons), (0, 0, 0, 0, 0))
    flux.update(zip(noms, zip(*sommes)))
    return flux


def test_les_sommes_attendent_la_premiere_fiche(service):
    serveur, _ = service
    monde = serveur.world
    matiere = matiere_des_maisons(monde, serveur._noms, serveur._places_des_lieux())
    # Ni la publication ni la liste ne somment les trente jours.
    assert liste_des_maisons(matiere)['nombre'] == len(monde.maisons)
    assert '_mouvements' not in vars(matiere) and '_indices' not in vars(matiere)
    attendus = _flux_sommes_d_un_coup(monde)
    # Un échantillon vide ne prouve rien : des maisons ont prélevé, reçu, dû, et l'une n'a pas de route.
    assert all(any(kilos[rang] > 0 for kilos in attendus.values()) for rang in range(3))
    assert any(m.id not in monde.routes_des_lieux.noms for m in monde.maisons)
    fiches = {m.id: document_de_maison(matiere, m.id) for m in monde.maisons}
    assert '_mouvements' in vars(matiere)
    for identifiant, fiche in fiches.items():
        lus = [fiche['flux_30j'][champ] for champ in CHAMPS_KG]
        # Les mêmes octets : mêmes valeurs, et le même 0 entier pour une maison sans route.
        assert json.dumps(lus) == json.dumps(list(attendus[identifiant])), identifiant
    # Contre-épreuve : une somme qui compense ses arrondis ne rend pas les mêmes octets partout.
    compensees = {m.id: [math.fsum(jour.vecteurs[rang][matiere._indices[m.id]] for jour in matiere.jours)
                         for rang in range(len(CHAMPS_KG))]
                  for m in monde.maisons if m.id in matiere._indices}
    assert any(json.dumps(kilos) != json.dumps(list(attendus[identifiant]))
               for identifiant, kilos in compensees.items())


def test_la_matiere_ne_suit_pas_les_jours_du_monde(service, monkeypatch):
    serveur, _ = service

    def matiere_de(monde):
        return matiere_des_maisons(monde, serveur._noms, serveur._places_des_lieux())

    def lire_apres_coup():
        """La fiche lue dès la publication, celle que rend la même matière une fois que le monde a écrit tout ce qu'il peut
        encore écrire, et celle d'une matière prise ensuite. Un jour clos ne s'écrit plus (test_flux) : le monde écrit
        son jour en cours, puis en ouvre un autre et oublie le plus ancien."""
        monde = copy.deepcopy(serveur.world)
        maison = next(nom for indice, nom in enumerate(monde.routes_des_lieux.noms)
                      if any(jour.preleve[indice] > 0 for jour in monde.flux.jours.values()))
        indice, lieu = monde.routes_des_lieux.noms.index(maison), _tenus(monde, maison)[0]
        jour = jour_courant(monde)
        assert not est_clos(monde, jour) and all(est_clos(monde, j) for j in monde.flux.jours.values() if j is not jour)
        jour.preleve[indice] += 1.0
        jour.partis[lieu] = 3
        attendu = flux_de_maison(monde, maison)
        aussitot, matiere = document_de_maison(matiere_de(monde), maison), matiere_de(monde)
        assert {champ: aussitot['flux_30j'][champ] for champ in CHAMPS_KG} == attendu
        assert aussitot['flux_30j']['partis_personnes'] >= 3 and 'salaires_payes_kg' not in aussitot['flux_30j']
        jour.preleve[indice] += 1000.0
        jour.partis.clear()
        jour.salaires[maison] = 9999
        monde.ticks_ecoules += 1
        jour_courant(monde).arrives[lieu] = 10_000
        return aussitot, document_de_maison(matiere, maison), document_de_maison(matiere_de(monde), maison)

    aussitot, plus_tard, ensuite = lire_apres_coup()
    assert plus_tard == aussitot
    # Contre-épreuve : une matière prise après le changement le voit.
    assert ensuite['flux_30j']['salaires_payes_kg'] == 9999
    assert ensuite['flux_30j']['arrives_personnes'] >= 10_000
    # Contre-épreuve : une matière qui partagerait le jour en cours comme un jour clos suivrait le monde.
    monkeypatch.setattr('sim.maisons_servies.est_clos', lambda monde, jour: jour.tick <= monde.ticks_ecoules)
    aussitot, plus_tard, _ = lire_apres_coup()
    for champ in ('preleve_kg', 'partis_personnes'):
        assert plus_tard['flux_30j'][champ] != aussitot['flux_30j'][champ]
    assert plus_tard['flux_30j']['salaires_payes_kg'] == 9999
