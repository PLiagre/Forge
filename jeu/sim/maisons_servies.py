"""Maisons servies : matière du tick et documents dérivés, sans écriture du monde."""

from dataclasses import dataclass
from functools import cached_property, reduce
from operator import add

from sim import constants as constantes
from sim.famille import date_iso, famille_de
from sim.flux import _jours_de_fenetre, est_clos
from sim.vassaux import identifiant_de_vassal


_CHAMPS_FLUX = ('preleve_kg', 'recu_kg', 'du_envoye_kg', 'mange_en_route_kg', 'rendu_kg')
_VECTEURS_FLUX = ('preleve', 'recu', 'du', 'mange', 'rendu')


class MaisonInconnue(KeyError):
    """Identifiant absent du registre publié."""


@dataclass(frozen=True)
class JourDesMaisons:
    """Ce qu'un jour de la fenêtre dit des maisons : partagé s'il est clos, copié à la publication s'il court encore."""

    vecteurs: tuple
    salaires: dict
    partis: dict
    arrives: dict


@dataclass(frozen=True)
class MatiereMaisons:
    """Données nécessaires aux fiches, détachées des nombres du monde vivant.

    Les sommes des trente jours se font à la lecture, sur les jours copiés à la publication : une
    publication que personne ne lit, ou dont on ne lit que la liste, ne les paie pas. Les personnes
    et les salaires se somment pour toutes les maisons à la première fiche et se gardent avec la
    matière ; les kilos se somment pour la seule maison lue."""

    tick: int
    date: dict
    registre: tuple
    noms: dict
    places: dict
    tenus: dict
    parts: dict
    greniers: dict
    jours: tuple
    maitres: dict
    routes: tuple
    chefs: dict
    personnages: tuple
    vivantes: dict  # id → `sim.famille.Personne`, pour un chef que la table de 1400 ne porte pas

    @cached_property
    def personnes_par_id(self) -> dict:
        return {personne['id']: personne for personne in self.personnages}

    @cached_property
    def _indices(self) -> dict:
        return {nom: indice for indice, nom in enumerate(self.routes)}

    def flux_de(self, identifiant) -> tuple:
        """Les kilos d'une maison sur la fenêtre, dans l'ordre de `_CHAMPS_FLUX` ; zéro sans route.

        Chaque vecteur se somme dans l'ordre des jours et depuis le même 0 entier : ni `sum` ni `fsum`
        (ils compensent leurs arrondis et ne rendent plus les mêmes octets). Un jour dont le vecteur
        est trop court pour la maison compte pour 0."""
        indice = self._indices.get(identifiant)
        if indice is None:
            return tuple(0 for _ in _CHAMPS_FLUX)
        return tuple(
            reduce(add, (jour.vecteurs[rang][indice] if indice < len(jour.vecteurs[rang]) else 0
                         for jour in self.jours), 0)
            for rang in range(len(_VECTEURS_FLUX))
        )

    @cached_property
    def _mouvements(self) -> tuple:
        personnes = {m.id: [0, 0] for m in self.registre}
        salaires = {}
        for jour in self.jours:
            for identifiant, kilos in jour.salaires.items():
                salaires[identifiant] = salaires.get(identifiant, 0) + kilos
            for mouvements, colonne in ((jour.partis, 0), (jour.arrives, 1)):
                for cle, nombre in mouvements.items():
                    maitre = self.maitres.get(cle)
                    if maitre is not None:
                        personnes[maitre][colonne] += nombre
        return {identifiant: tuple(nombres) for identifiant, nombres in personnes.items()}, salaires

    @property
    def personnes(self) -> dict:
        """Par maison : les personnes parties de ses lieux et arrivées chez elle sur la fenêtre."""
        return self._mouvements[0]

    @property
    def salaires(self) -> dict:
        """Par maison qui en a payé : les kilos de salaires sur la fenêtre."""
        return self._mouvements[1]


def _jour_des_maisons(monde, jour) -> JourDesMaisons:
    vecteurs, tables = tuple(getattr(jour, champ) for champ in _VECTEURS_FLUX), (jour.salaires, jour.partis, jour.arrives)
    if not est_clos(monde, jour):
        vecteurs, tables = tuple(v[:] for v in vecteurs), tuple(dict(t) for t in tables)
    return JourDesMaisons(vecteurs, *tables)


def matiere_des_maisons(monde, noms, places) -> MatiereMaisons:
    """Copie ce que les fiches liront ; les sommes des trente jours attendent la première fiche."""
    registre = monde.maisons
    tenus = {m.id: [] for m in registre}
    maitres = {}
    for cid, cellule in monde.cells.items():
        for lieu in cellule.lieux:
            if lieu.maitre in tenus:
                cle = (cid, lieu.rang)
                tenus[lieu.maitre].append(cle)
                maitres[cle] = lieu.maitre
    routes = getattr(monde, 'routes_des_lieux', None)
    famille = famille_de(monde)
    return MatiereMaisons(
        tick=monde.ticks_ecoules, date=monde.date_simulation, registre=registre,
        noms=noms, places=places,
        tenus={identifiant: tuple(sorted(lieux)) for identifiant, lieux in tenus.items()},
        parts=dict(monde.parts),
        greniers={identifiant: dict(panier) for identifiant, panier in monde.greniers.items()},
        jours=tuple(_jour_des_maisons(monde, jour) for jour in _jours_de_fenetre(monde)),
        maitres=maitres, routes=tuple(getattr(routes, 'noms', ())),
        chefs=dict(monde.chefs), personnages=monde.personnages,
        # Les personnes se remplacent sans jamais se muter : la table seule se copie.
        vivantes={} if famille is None else dict(famille.personnes),
    )


def _nom_de_maison(matiere, maison):
    """Un nom plausible vient du bloc de sa cellule, jamais de son identifiant."""
    if maison.sorte != 'plausible':
        return maison.nom
    return matiere.noms.get(maison.cell_id, {}).get('maisons', {}).get(maison.id, {}).get('nom')


def document_de_maison(matiere, identifiant) -> dict:
    """Assemble la fiche exacte d'une maison, en déclarant les champs absents."""
    maison = next((m for m in matiere.registre if m.id == identifiant), None)
    if maison is None:
        raise MaisonInconnue(identifiant)
    absents = {}
    nom = _nom_de_maison(matiere, maison)
    if nom is None:
        absents['nom'] = f'nom de maison absent pour la cellule {maison.cell_id}'
    if maison.cell_id is None:
        siege = {'cell_id': None, 'rang': None, 'nom': maison.siege, 'point': None}
        absents['siege'] = maison.hors_carte
    else:
        nom_lieu = next(l['nom'] for l in matiere.noms[maison.cell_id]['lieux'] if l['rang'] == maison.rang)
        siege = {'cell_id': maison.cell_id, 'rang': maison.rang, 'nom': nom_lieu,
                 'point': matiere.places[maison.cell_id][maison.rang].en_document()}
    for champ, valeurs in (('part', matiere.parts), ('grenier', matiere.greniers)):
        if identifiant not in valeurs:
            absents[champ] = f'{champ} absent pour la maison {identifiant}'
    partis, arrives = matiere.personnes[identifiant]
    grenier = matiere.greniers.get(identifiant)
    return {
        'id': identifiant, 'nom': nom, 'sorte': maison.sorte, 'suzerain': maison.suzerain,
        'siege': siege,
        'lieux': [{'cell_id': cid, 'rang': rang} for cid, rang in matiere.tenus[identifiant]],
        'part': matiere.parts.get(identifiant), 'grenier': None if grenier is None else dict(grenier),
        'flux_30j': dict(zip(_CHAMPS_FLUX, matiere.flux_de(identifiant))) | {
            'partis_personnes': partis, 'arrives_personnes': arrives,
        } | ({'salaires_payes_kg': matiere.salaires[identifiant]} if identifiant in matiere.salaires else {}),
        'absents': absents, 'tick': matiere.tick, 'date': dict(matiere.date),
    }


def _vassal_nomme(maison, sources):
    """La ligne d'un vassal nommé dans sa table, ou `None`."""
    return next((v for v in sources.vassaux if identifiant_de_vassal(v.id) == maison.id), None)


def _branche_de(maison, matiere, sources):
    """`{id, nom}` de la grande maison dont le vassal est une branche, ou `None`."""
    vassal = _vassal_nomme(maison, sources)
    if vassal is None or vassal.branche_de is None:
        return None
    tronc = next(m for m in matiere.registre if m.id == f'grande-{vassal.branche_de}')
    return {'id': tronc.id, 'nom': tronc.nom}


def _source_de_maison(maison, sources):
    """La source de la maison dans sa table ; `None` pour un seigneur plausible, qu'aucune ne porte.

    Une institution n'a pas de ligne de maison : la sienne est celle de son ancre de siège, la première
    de sa puissance, comme au registre."""
    if maison.sorte == 'seigneurie':
        return next(s.source for s in sources.seigneuries if f'seigneurie-{s.id}' == maison.id)
    if maison.sorte == 'grande maison':
        return next(m.source for m in sources.maisons.maisons if f'grande-{m.id}' == maison.id)
    vassal = _vassal_nomme(maison, sources)
    if vassal is not None:
        return vassal.source
    if maison.sorte == 'institution':
        return min((a for a in sources.table.ancres if f'institution-{a.puissance}' == maison.id),
                   key=lambda a: a.id).source
    return None


def _source_du_lieu(cell_id, rang, matiere, sources) -> str:
    """D'où l'on sait à qui est le lieu au 1er janvier 1400 : la source de la terre de départ dont il est du
    domaine, sinon celle de sa ville de partage, sinon celle du pays de sa cellule, sinon la raison de sa terre
    sans État. Une prise ne la change pas."""
    if rang < constantes.LIEUX_DE_LA_SEIGNEURIE:
        depart = next((m for m in matiere.registre if m.sorte == 'seigneurie' and m.cell_id == cell_id), None)
        if depart is not None:
            return _source_de_maison(depart, sources)
    ville = sources.partages.get((cell_id, rang))
    if ville is not None:
        return ville.source
    frontieres = sources.frontieres
    if cell_id in frontieres.cellules:
        return frontieres.sources[frontieres.cellules[cell_id]]
    return frontieres.terres_sans_etat[frontieres.terres_des_lacunes[cell_id]].raison


def avec_les_sources(document, matiere, sources) -> dict:
    """La fiche que le service sert : celle de `document_de_maison`, plus la source de la maison, son chef,
    la maison dont elle est une branche et la source de chaque lieu. `sources`
    (`pays_servis.sources_des_pays`) ne se lit qu'une fois par monde."""
    identifiant = document['id']
    maison = next(m for m in matiere.registre if m.id == identifiant)
    absents = dict(document['absents'])
    source = _source_de_maison(maison, sources)
    if source is None:
        absents['source'] = "seigneur plausible : aucune source ne l'atteste"
    lien = matiere.chefs.get(identifiant, {})
    personne = matiere.personnes_par_id.get(lien.get('personnage'))
    vivante = matiere.vivantes.get(lien.get('personnage'))
    chef = None
    if personne is None and vivante is not None:
        chef = {'nom': vivante.nom,
                'naissance': {'valeur': date_iso(vivante.naissance), 'precision': vivante.precision}, 'source': None}
    elif personne is None:
        absents['chef'] = lien.get('lacune') or 'aucun chef connu pour cette maison'
    else:
        naissance, identite = personne['naissance'], personne['sources']['identite']
        # La personne vivante porte le nom de règne qu'elle a pris depuis 1400.
        chef = {'nom': personne['nom'] if vivante is None else vivante.nom,
                'naissance': None if naissance is None else dict(naissance),
                'source': None if identite is None else dict(identite)}
    lieux = [lieu | {'source': _source_du_lieu(lieu['cell_id'], lieu['rang'], matiere, sources)}
             for lieu in document['lieux']]
    return document | {'source': source, 'chef': chef, 'branche_de': _branche_de(maison, matiere, sources),
                       'lieux': lieux, 'absents': absents}


def liste_des_maisons(matiere) -> dict:
    """Liste légère et triée du registre, sans assembler les fiches complètes."""
    return {
        'tick': matiere.tick, 'date': dict(matiere.date), 'nombre': len(matiere.registre),
        'maisons': [{
            'id': m.id, 'nom': _nom_de_maison(matiere, m), 'sorte': m.sorte, 'suzerain': m.suzerain,
            'siege': None if m.cell_id is None else {'cell_id': m.cell_id, 'rang': m.rang},
            'lieux': len(matiere.tenus[m.id]),
        } for m in sorted(matiere.registre, key=lambda m: m.id)],
    }
