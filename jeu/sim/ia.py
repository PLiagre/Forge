"""Décisions pures et dépôts des maisons, hors du moteur et de son état."""
from collections import Counter
from copy import deepcopy
import math
import zlib

import sim.constants as _constantes
from sim import gestes_de_la_cour as _gestes_de_la_cour
from sim import gestes_de_la_famille as _gestes_de_la_famille
from sim.capitales import cle_du_registre, maisons_de_l_ia
from sim.chantiers import salaire_journee_kg
from sim.intentions import (
    BatirDansUneProvince, IntentionRefusee, LeverArmee, RepondreEvenement, TYPE_ACCOMPLIR_MISSION, TYPE_AGRANDIR_LA_VILLE,
    TYPE_AMELIORER_UNE_MAISON, TYPE_AMELIORER_UNE_PROVINCE, TYPE_AMENAGER_UNE_MAISON, TYPE_ASSIEGER, TYPE_BATIR_SUR_UN_LOT,
    TYPE_BATIR_DANS_UNE_PROVINCE, TYPE_DECLARER_GUERRE, TYPE_DEPENSER_JAUGE, TYPE_DONNER_L_ASSAUT, TYPE_DONNER_UNE_CONSIGNE,
    TYPE_FIXER_IMPOT, TYPE_FIXER_PART, TYPE_LEVER_ARMEE, TYPE_TENIR_LA_COUR,
    TYPE_MARCHER, TYPE_OUVRIR_GRENIER, TYPE_RENVOYER_ARMEE, TYPE_REPARER_LES_MURS, TYPE_REPONDRE_EVENEMENT,
    _lieux_de_la_maison, chantiers_deposes, grain_libre, maison_choisie, recevoir_intention,
)

# Les trois réponses que l'IA sait lire, par leur identifiant dans `data/evenements.toml`.
CHOIX_OUVRIR_LES_GRENIERS = 'ouvrir_les_greniers'
CHOIX_LEVER_UNE_TAXE = 'lever_une_taxe_de_disette'
CHOIX_LAISSER_FAIRE = 'laisser_faire'
# Pourquoi l'IA a une place à prendre.
REGLE_CAMPAGNE = 'campagne_contre_l_ennemi'
REGLE_GUERRE_NEUVE = 'guerre_pour_une_raison'
REGLE_SECOURS_D_UNE_PLACE = 'secours_d_une_place'
REGLE_ASSAUT = 'assaut_d_une_place'
REGLE_DU_CAMP_LEVE = 'assaut_repousse'
REGLE_D_UN_REBELLE = 'siege_d_un_vassal_revolte'


def _cle_du_grenier(maison):
    """Identifiant du registre d'une maison de l'IA, son grenier sous ce nom."""
    return cle_du_registre(maison)


def _fenetre_pleine(monde):
    """Les ticks t−30 … t−1 sont tous notés. Un monde posé à la main se tait."""
    jours = getattr(getattr(monde, 'flux', None), 'jours', None)
    if jours is None:
        return False
    t = monde.ticks_ecoules
    debut = t - _constantes.FENETRE_FLUX_TICKS
    return all(tick in jours for tick in range(debut, t))


_GESTES_DE_FAMILLE = (*_gestes_de_la_famille.CHAMPS, *_gestes_de_la_cour.CHAMPS)


def _jour_de_la_part(cle, t):
    """Jour du mois dérivé de l'identifiant, sans hash salé."""
    fenetre = _constantes.FENETRE_FLUX_TICKS
    return t % fenetre == zlib.crc32(cle.encode('utf-8')) % fenetre


def _reserve_voulue(monde, lieux):
    """Habitants, salaires dus et réserve, sans la fenêtre des flux."""
    habitants = 0
    bourgs = []
    for cid, rang, _jours in lieux:
        habitants += monde.cells[cid].lieux[rang].population
        if rang == 0 and cid not in bourgs:
            bourgs.append(cid)
    par_bourg = {}
    for cid in bourgs:
        plan = monde.plans[cid]
        for ouvrage in (*plan.rues, *plan.parcelles, *plan.batiments):
            if ouvrage.en_chantier:
                par_bourg[cid] = par_bourg.get(cid, 0) + ouvrage.travail_requis - ouvrage.travail_fourni
    if getattr(monde, 'modificateurs', None):
        # Le coût modifié du chantier, comme le paiera chaque bourg.
        salaires = sum(journees * salaire_journee_kg(monde, cid) for cid, journees in par_bourg.items())
    else:
        salaires = sum(par_bourg.values()) * _constantes.SALAIRE_JOURNEE_KG
    # Les bâtiments de province encore à payer par le maître de ces bourgs.
    if getattr(monde, 'batiments_de_province', None) and bourgs:
        from sim import batiments
        maitre = monde.cells[bourgs[0]].lieux[0].maitre
        salaires += sum(journees * salaire_journee_kg(monde, cid)
                        for cid, journees in batiments.journees_restantes(monde, maitre).items())
    # De même les chantiers de ses villes dessinées.
    if getattr(monde, 'cites', None) and bourgs:
        from sim import cite
        maitre = monde.cells[bourgs[0]].lieux[0].maitre
        salaires += sum(journees * salaire_journee_kg(monde, cid)
                        for cid, journees in cite.journees_restantes(monde, maitre).items())
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    reserve_gens = (
        _constantes.consommation_kg_par_habitant_par_tick(nourriture)
        * (_constantes.RESERVE_VOULUE_JOURS / _constantes.TICK_DURATION_DAYS)
        * habitants * _constantes.RESERVE_VOULUE_PART_DES_HABITANTS)
    return {
        'habitants': habitants,
        'reserve_gens_kg': reserve_gens,
        'salaires_a_venir_kg': salaires,
        'reserve_voulue_kg': reserve_gens + salaires,
    }


def _lire_part(monde, cle, lieux):
    """Habitants, mouvements et faim des lieux, en une passe par jour."""
    cles = [(cid, rang) for cid, rang, _jours in lieux]
    partis, arrives, affames = 0, 0, set()
    t = monde.ticks_ecoules
    for tick in range(t - _constantes.FENETRE_FLUX_TICKS, t):
        jour = monde.flux.jours[tick]
        for cle_lieu in cles:
            partis += jour.partis.get(cle_lieu, 0)
            arrives += jour.arrives.get(cle_lieu, 0)
            if cle_lieu in jour.affames:
                affames.add(cle_lieu)
    nourriture = _constantes.MARCHANDISE_NOURRITURE
    grenier = monde.greniers[cle].get(nourriture, 0)
    reserve = _reserve_voulue(monde, lieux)
    return {
        'habitants': reserve['habitants'], 'partis': partis, 'arrives': arrives,
        'lieux_affames': len(affames), 'grenier_nourriture_kg': grenier,
        'reserve_gens_kg': reserve['reserve_gens_kg'],
        'salaires_a_venir_kg': reserve['salaires_a_venir_kg'],
        'reserve_voulue_kg': reserve['reserve_voulue_kg'],
    }


def _proposition_de_secours(monde, maison, cle):
    """Ouvre le grenier pour les lieux affamés, sans descendre sous le plancher."""
    noms = getattr(getattr(monde, 'routes_des_lieux', None), 'noms', ())
    if not isinstance(cle, str) or cle not in noms:
        return None
    lieux = _lieux_de_la_maison(monde, cle)
    if not lieux:
        return None
    seuil = _constantes.FAIM_AVANT_SECOURS_JOURS
    duree = _constantes.TICK_DURATION_DAYS
    affames = []
    for cid, rang, _jours in lieux:
        lieu = monde.cells[cid].lieux[rang]
        if lieu.duree_faim_ticks * duree > seuil and lieu.dette_alimentaire_kg > 0:
            affames.append({
                'cell_id': cid,
                'rang': rang,
                'duree_faim_ticks': lieu.duree_faim_ticks,
                'dette_alimentaire_kg': lieu.dette_alimentaire_kg,
            })
    if not affames:
        return None
    affames.sort(key=lambda ligne: (ligne['cell_id'], ligne['rang']))
    panier = monde.greniers.get(cle)
    if panier is None:
        return None
    grenier = panier.get(_constantes.MARCHANDISE_NOURRITURE, 0)
    reserve = _reserve_voulue(monde, lieux)['reserve_voulue_kg']
    plancher = reserve * _constantes.PLANCHER_PART_DE_LA_RESERVE
    disponible = grenier - plancher
    if disponible <= 0:
        return None
    dette = 0
    for ligne in affames:
        dette += ligne['dette_alimentaire_kg']
    if dette <= 0:
        return None
    kg = min(disponible, dette)
    return {
        'maison': {'sorte': maison.sorte, 'id': maison.id},
        'intention': {'type': TYPE_OUVRIR_GRENIER, 'maison': cle, 'kg': kg},
        'raison': {
            'regle': 'secours_apres_faim',
            'lieux': affames,
            'grenier_nourriture_kg': grenier,
            'reserve_voulue_kg': reserve,
            'plancher_kg': plancher,
            'dette_affamee_kg': dette,
        },
    }


def _proposition_de_part(monde, maison, cle):
    """Monte ou baisse la part, ou se tait si la borne est déjà atteinte."""
    noms = getattr(getattr(monde, 'routes_des_lieux', None), 'noms', ())
    if cle not in noms:
        return None
    lieux = _lieux_de_la_maison(monde, cle)
    if not lieux:
        return None
    lecture = _lire_part(monde, cle, lieux)
    part = monde.parts[cle]
    perte = lecture['partis'] - lecture['arrives'] >= _constantes.TAILLE_FOYER
    if perte or lecture['lieux_affames'] > 0:
        nouvelle = max(0, round(part - _constantes.IA_PAS_DE_PART, _constantes.DECIMALES_PART))
    elif lecture['grenier_nourriture_kg'] < lecture['reserve_voulue_kg']:
        nouvelle = min(_constantes.PART_MAXIMALE, round(part + _constantes.IA_PAS_DE_PART, _constantes.DECIMALES_PART))
    else:
        return None
    if nouvelle == part:
        return None
    return {
        'maison': {'sorte': maison.sorte, 'id': maison.id},
        'intention': {'type': TYPE_FIXER_PART, 'maison': cle, 'part': nouvelle},
        'raison': {'regle': 'part_sur_projets_et_gens', 'part': part, **lecture},
    }


def _aisance(mois, regles, avant):
    """Ce que valent tant de mois de dépenses au trésor : −1 à court, 1 dans l'abondance, 0 entre les deux.

    `avant` : l'aisance d'hier ; on ne quitte la gêne ou l'abondance qu'en repassant par la réserve voulue."""
    if mois < regles['mois_a_court']:
        return -1
    if mois > regles['mois_d_abondance']:
        return 1
    if (avant < 0 and mois < regles['mois_de_reserve']) or (avant > 0 and mois > regles['mois_de_reserve']):
        return avant
    return 0


def _propositions_de_comptes(monde, maison, cle, regles_des_jauges, comptes):
    """Son impôt et le train de sa cour, selon les mois de dépenses que tient son trésor (data/monnaie.toml, [ia]).

    À court, elle réduit sa cour et alourdit l'impôt d'un cran au-dessus de la coutume, de deux avec une armée à
    payer, sauf quand sa Concorde est déjà basse. Dans l'abondance, elle tient une cour plus fastueuse. Sa réserve
    faite, elle allège l'impôt d'un cran si son pays n'est pas en paix avec lui-même. Une maison qui ne dépense rien
    garde ses réglages.
    """
    from sim import jauges, monnaie
    if monnaie.monnaie_de(monde) is None:
        return []
    depenses = monnaie.depenses_courantes(monde, cle, comptes)
    if depenses <= 0:
        return []
    niveaux, trains = list(comptes.niveaux), list(comptes.trains)
    niveau = monnaie.niveau_d_impot(monde, cle, comptes).id
    train = monnaie.train_de_la_cour(monde, cle, comptes).id
    coutume, tenue = niveaux.index(comptes.impot['par_defaut']), trains.index(comptes.cour['par_defaut'])
    tresor = monnaie.tresor_de(monde, cle)
    aisance = _aisance(tresor / depenses, comptes.ia, max(-1, min(1, trains.index(train) - tenue)))
    concorde = jauges.etat(monde, cle, regles_des_jauges)['concorde']
    crans = 0
    if aisance < 0 and concorde > comptes.ia['concorde_basse']:
        crans = 1 + any(a.maison == cle for a in monde.armees)
    elif tresor / depenses >= comptes.ia['mois_de_reserve'] and concorde < regles_des_jauges.jauges['concorde']['neutre']:
        crans = -1
    voulus = {'niveau': niveaux[max(0, min(len(niveaux) - 1, coutume + crans))],
              'train': trains[max(0, min(len(trains) - 1, tenue + aisance))]}
    raison = {'regle': ('comptes_a_court', 'comptes_en_ordre', 'comptes_abondants')[1 + aisance],
              'tresor_florins': tresor, 'depenses_florins': depenses, 'concorde': concorde}
    return [_proposition(maison, {'type': type_, 'maison': cle, champ: voulus[champ]}, {**raison, 'avant': present})
            for type_, champ, present in ((TYPE_FIXER_IMPOT, 'niveau', niveau), (TYPE_TENIR_LA_COUR, 'train', train))
            if voulus[champ] != present]


def _pieces_au_dela_de_la_reserve(monde, cle, comptes):
    """Les pièces libres de la maison au-delà des mois de dépenses qu'elle garde ; None dans un monde sans monnaie."""
    from sim import intentions, monnaie
    if monnaie.monnaie_de(monde) is None:
        return None
    reserve = comptes.ia['mois_de_reserve'] * monnaie.depenses_courantes(monde, cle, comptes)
    return intentions.pieces_libres(monde, cle) - reserve


def _payable(monde, cle, geste, regles):
    """Vrai si les points de la maison paient le geste et que sa jauge n'est pas à sa borne (le dépôt vérifie à son tour)."""
    from sim import jauges
    return jauges.verifier_geste(monde, cle, geste, regles) is None


def _proposition_de_jauge(monde, maison, cle, regles, lecture):
    """Au plus un geste de jauge par mois : la concorde d'abord, puis le droit (sim.jauges).

    « Affermir la concorde » quand elle est sous son neutre et que la Plume la paie ;
    sinon « Asseoir le droit » quand le droit est sous le seuil des données
    (`regles.ia['droit_bas']`) et que le Sceau le paie, ce qu'elle garde pour l'Empire ou un titre mis à part.
    """
    from sim import empire_ia, jauges
    valeurs = jauges.etat(monde, cle, regles)
    geste = 'affermir_la_concorde'
    if geste in regles.gestes and 'concorde' in regles.jauges:
        neutre = regles.jauges['concorde']['neutre']
        if valeurs['concorde'] < neutre and _payable(monde, cle, geste, regles):
            return {
                'maison': {'sorte': maison.sorte, 'id': maison.id},
                'intention': {'type': TYPE_DEPENSER_JAUGE, 'maison': cle, 'geste': geste},
                'raison': {'regle': 'concorde_sous_son_neutre', 'concorde': valeurs['concorde'], 'neutre': neutre,
                           'plume': valeurs['plume'], 'cout': dict(regles.gestes[geste]['cout'])},
            }
    geste = 'asseoir_le_droit'
    if geste in regles.gestes and 'droit' in regles.jauges:
        seuil = regles.ia['droit_bas']
        reste = valeurs['sceau'] - regles.gestes[geste]['cout'].get('sceau', 0)
        if valeurs['droit'] < seuil and _payable(monde, cle, geste, regles) and reste >= empire_ia.a_garder(lecture, cle):
            return {
                'maison': {'sorte': maison.sorte, 'id': maison.id},
                'intention': {'type': TYPE_DEPENSER_JAUGE, 'maison': cle, 'geste': geste},
                'raison': {'regle': 'droit_sous_son_seuil', 'droit': valeurs['droit'], 'seuil': seuil,
                           'sceau': valeurs['sceau'], 'cout': dict(regles.gestes[geste]['cout'])},
            }
    return None


def _proposition_d_amelioration(monde, maison, cle, regles, lecture):
    """Un niveau de plus à une de ses provinces, de la Plume qui dépasse le plus cher des gestes de jauge et ce qu'elle garde
    pour sa prochaine loi.

    D'abord là où il n'y a plus de place pour bâtir et où un niveau en ouvre une ; sinon la province la moins
    améliorée ; la plus peuplée à égalité. La tête d'un pays choisit dans tout son pays, un vassal révolté mis à
    part ; un seigneur, chez lui.
    """
    from sim import batiments, jauges, ordres_ia, raisons
    reserve = regles.amelioration['reserve']
    plume = jauges.etat(monde, cle, regles)[reserve]
    libre = plume - max((geste['cout'].get(reserve, 0) for geste in regles.gestes.values()), default=0)
    if libre < regles.amelioration['cout_premier_niveau']:
        return None
    libre -= ordres_ia.a_garder(lecture, cle, reserve)
    siennes = ([cid for cid, pays in lecture.tenants.items() if pays == cle] if lecture.tete(cle) == cle
               else [cid for cid, rang, _jours in _lieux_de_la_maison(monde, cle) if rang == 0])
    poses, places = Counter(b.cell_id for b in monde.batiments_de_province), batiments.charger_places()
    au_choix = []
    for cid in siennes:
        niveau = jauges.niveau_de_province(monde, cid)
        if cid in monde.cells and jauges.cout_du_niveau_suivant(monde, cid, regles) <= libre and raisons.gouverne(monde, cle, cid, lecture.par_id):
            ouvre = poses[cid] >= places.dans(niveau) < places.dans(niveau + 1)
            au_choix.append((not ouvre, niveau, -monde.cells[cid].population, cid))
    if not au_choix:
        return None
    sans_ouvrir, niveau, _population, cid = min(au_choix)
    return _proposition(maison, {'type': TYPE_AMELIORER_UNE_PROVINCE, 'maison': cle, 'cell': cid},
                        {'regle': 'plume_de_reste' if sans_ouvrir else 'place_a_ouvrir', 'cell': cid, 'niveau': niveau,
                         'plume': plume, 'cout': jauges.cout_du_niveau_suivant(monde, cid, regles)})


def _proposition_de_reponse(monde, maison, cle, regles):
    """Répond à l'événement à choix de la maison : le premier choix qui tient, avec sa raison.

    1. ouvrir les greniers si le grenier, une fois la part versée, couvre encore la réserve voulue ;
    2. sinon lever une taxe de disette si le grenier est sous la réserve et la Concorde au-dessus de son minimum ;
    3. sinon laisser faire.
    Une maison qui ne tient plus aucun lieu (une conquête les lui a pris) laisse faire d'abord :
    il n'y a plus de lieu où verser son grain.
    Se tait sans événement, ou si la réponse est déjà déposée. Le dépôt vérifie à son tour.
    """
    from sim import evenements, jauges
    attente = getattr(monde, 'evenements', {}).get(cle)
    noms = getattr(getattr(monde, 'routes_des_lieux', None), 'noms', ())
    deja = any(isinstance(i, RepondreEvenement) and i.maison == cle for i in monde.intentions_en_attente)
    if attente is None or cle not in noms or deja:
        return None
    definition = evenements.charger_evenements()[attente['identifiant']]
    # La succession a sa règle, avec celles de la maisonnée (`sim.famille_ia`).
    if definition.cause != evenements.CAUSE_FAMINE:
        return None
    ouvrir = definition.choix_de(CHOIX_OUVRIR_LES_GRENIERS)
    grenier = monde.greniers[cle].get(_constantes.MARCHANDISE_NOURRITURE, 0)
    lieux = _lieux_de_la_maison(monde, cle)
    reserve = _reserve_voulue(monde, lieux)['reserve_voulue_kg']
    concorde = regles.jauges['concorde']
    valeur = jauges.etat(monde, cle, regles)['concorde']
    raison = {'evenement': attente['identifiant'], 'ouvert': attente['ouvert'],
              'grenier_nourriture_kg': grenier, 'reserve_voulue_kg': reserve,
              'part_du_grenier': None if ouvrir is None else ouvrir.grenier}
    if not lieux and definition.choix_de(CHOIX_LAISSER_FAIRE) is not None:
        choix = CHOIX_LAISSER_FAIRE
        raison = {'regle': 'sans_lieu_a_secourir', **raison, 'concorde': valeur, 'minimum': concorde['minimum']}
    elif ouvrir is not None and ouvrir.grenier is not None and grenier > 0 and grenier * (1 - ouvrir.grenier) >= reserve:
        choix, raison = CHOIX_OUVRIR_LES_GRENIERS, {'regle': 'grenier_au_dessus_de_sa_reserve', **raison}
    elif (definition.choix_de(CHOIX_LEVER_UNE_TAXE) is not None and grenier < reserve
          and valeur > concorde['minimum']):
        choix = CHOIX_LEVER_UNE_TAXE
        raison = {'regle': 'grenier_sous_sa_reserve', **raison, 'concorde': valeur, 'minimum': concorde['minimum']}
    elif definition.choix_de(CHOIX_LAISSER_FAIRE) is not None:
        choix = CHOIX_LAISSER_FAIRE
        raison = {'regle': 'ni_grain_ni_concorde', **raison, 'concorde': valeur, 'minimum': concorde['minimum']}
    else:
        return None
    return {
        'maison': {'sorte': maison.sorte, 'id': maison.id},
        'intention': {'type': TYPE_REPONDRE_EVENEMENT, 'maison': cle, 'choix': choix},
        'raison': raison,
    }


def _partis_et_arrives_30j(monde, cell_id):
    """Les foyers partis et arrivés sur la fenêtre, sommés sur tous les lieux de la cellule."""
    from sim import flux
    partis = arrives = 0
    for lieu in sorted(monde.cells[cell_id].lieux, key=lambda lieu: lieu.rang):
        mesure = flux.flux_de_lieu(monde, cell_id, lieu.rang)
        partis += mesure['partis']
        arrives += mesure['arrives']
    return partis, arrives


def _commerce_30j_kg(monde, cell_id):
    """Les kilos envoyés et reçus par les frontières terrestres de la cellule, sur la fenêtre."""
    from sim import flux
    return sum(voisine['envoye_kg'] + voisine['recu_kg']
               for voisine in flux.commerce_par_voisine(monde, cell_id).values())


def _en_campagne(monde, cle, par_id):
    """Vrai si une guerre du monde engage la maison ou un de ses suzerains, en tête d'un camp ou à ses côtés."""
    from sim import raisons
    if not monde.guerres:
        return False
    chaine = set(raisons.chaine(monde, par_id, cle))
    return any(m in chaine for g in monde.guerres for cote in raisons.camps(g) for m in cote)


def _facteur_du_prince(monde, cle, regles):
    """Ce que le caractère de qui gouverne la maison multiplie à ses années de paix : les facteurs de ses traits,
    multipliés entre eux ; 1 sans famille."""
    from sim import famille
    prince = None if famille.famille_de(monde) is None else famille.gouvernant(monde, cle)
    if prince is None:
        return 1
    return math.prod(regles.ia_annees_de_paix_du_caractere.get(trait, 1) for trait in prince.traits)


def _paix_assez_longue(monde, cle, regles, par_id, annees=None):
    """La paix a assez duré `annees` années (`annees_de_paix` des règles de la guerre, sans elles) après la dernière
    guerre finie qui engageait la maison ou un de ses suzerains. Sans guerre finie au monde, à un jour dérivé de son
    identifiant, sans tirage, et d'autant plus tôt que `annees` est court : les maisons ne se réveillent pas toutes la
    même année. Le caractère de qui gouverne la maison allonge ou raccourcit ces années."""
    annees = (regles.ia_annees_de_paix if annees is None else annees) * _facteur_du_prince(monde, cle, regles)
    delai = annees * _constantes.CALENDAR_DAYS_PER_YEAR
    finies = []
    if getattr(monde, 'paix', None):
        from sim import raisons
        chaine = set(raisons.chaine(monde, par_id, cle))
        finies = [p['tick'] for p in monde.paix
                  if chaine & {p['guerre']['agresseur'], p['guerre']['defenseur'],
                               *(allie['maison'] for allie in p['guerre']['allies'])}]
    if finies:
        return (monde.ticks_ecoules - max(finies)) * _constantes.TICK_DURATION_DAYS >= delai
    jour = zlib.crc32(cle.encode('utf-8')) % (regles.ia_annees_de_paix * _constantes.CALENDAR_DAYS_PER_YEAR)
    jour = jour * annees // regles.ia_annees_de_paix
    return monde.ticks_ecoules * _constantes.TICK_DURATION_DAYS >= jour


class _Ennemies:
    """Ce qu'une maison voit des armées ennemies qui se tiennent à un bourg sans marche ordonnée, assiégeantes
    comprises, et la force que le capitaine leur compterait. Sans aucune, rien d'autre n'est lu."""

    def __init__(self, monde, cle, par_id, regles):
        from sim import guerre
        self.monde, self.regles_guerre, self.postees, self._forces = monde, regles, {}, {}
        for armee in sorted(getattr(monde, 'armees', ()), key=lambda a: a.identifiant):
            if (armee.rang == 0 and not armee.avance_km and armee.destination is None and armee.hommes
                    and guerre.en_guerre(monde, cle, armee.maison, par_id=par_id)):
                self.postees.setdefault(armee.cell_id, []).append(armee)
        if self.postees:
            from sim import bataille
            self.regles = bataille.charger_regles()

    def force(self, cell_id):
        if cell_id not in self._forces:
            from sim import rencontres
            self._forces[cell_id] = rencontres.force_des_armees(
                self.monde, self.postees[cell_id], self.regles, self.regles_guerre)
        return self._forces[cell_id]

    def assiegees(self):
        """Les cellules dont une de ces armées assiège le bourg."""
        return sorted({a.siege for armees in self.postees.values() for a in armees if a.siege is not None})

    def barrage(self, depart, notre_force):
        """`barree(route, jours)` : vrai si la route depuis `depart` passe par une de ces armées contre qui le
        capitaine ne livrerait pas bataille ; None sans armée. `notre_force(jours, marche)` est la nôtre."""
        if not self.postees:
            return None
        rapport = self.regles.rencontre['rapport_pour_livrer']

        def barree(route, jours):
            return any(cid in self.postees and notre_force(jours, cid != depart) < rapport * self.force(cid)
                       for cid in route)
        return barree


def _place_a_secourir(monde, cle, par_id, ennemies, capitale, depart, notre_force, seulement=None):
    """La plus proche place de son camp qu'une armée ennemie assiège et que sa force peut secourir, ou None :
    à elle, à une maison de sa chaîne, à un de ses vassaux ou à qui fait la guerre à ses côtés, à portée de marche
    de sa `capitale` comme de `depart`, les assiégeants réunis ne valant pas plus de
    `notre_force / rapport_pour_secourir`, la route libre.
    `seulement` : la seule cellule à considérer. La forme est celle de `_place_de_guerre`."""
    from sim import guerre, raisons
    assiegees = [cid for cid in ennemies.assiegees() if seulement is None or cid == seulement]
    if not assiegees:
        return None
    from sim import diplomatie
    siens, precedents, candidates = set(raisons.chaine(monde, par_id, cle)), {}, []
    a_secourir = {cle} | diplomatie.compagnons_d_armes(monde, siens)
    jours_de_marche = guerre.jours_de_marche(monde, depart, ennemies.regles_guerre, precedents)
    a_portee = (jours_de_marche if depart == capitale
                else guerre.jours_de_marche(monde, capitale, ennemies.regles_guerre))
    for cid in assiegees:
        bourg = guerre._bourg(monde.cells[cid])
        if cid in jours_de_marche and cid in a_portee and (
                bourg.maitre in siens or not a_secourir.isdisjoint(raisons.chaine(monde, par_id, bourg.maitre))):
            candidates.append((jours_de_marche[cid], bourg.population, cid, bourg.maitre))
    barree = ennemies.barrage(depart, notre_force)
    for jours, _population, cid, maitre in sorted(candidates):
        if (notre_force(jours, cid != depart) < ennemies.regles_guerre.ia_rapport_pour_secourir * ennemies.force(cid)
                or barree(guerre.route_depuis(precedents, depart, cid), jours)):
            continue
        assiegeant = next(a.maison for a in ennemies.postees[cid] if a.siege == cid)
        return {'regle': REGLE_SECOURS_D_UNE_PLACE, 'place': cid, 'jours': jours, 'maitre': maitre,
                'cible': raisons.tete_du_pays(par_id, assiegeant), 'raison': None}
    return None


def _capitales_a_fermer(monde):
    """Les grandes maisons sans suzerain dont la capitale est saine, ouverte, et a la peste à ses portes."""
    from sim import peste
    menacees = peste.a_fermer(monde)
    return {m.id for m in monde.maisons if m.cell_id in menacees and m.suzerain is None
            and m.sorte == 'grande maison'} if menacees else frozenset()


def _proposition_de_fermeture(monde, maison, cle):
    """Fermer sa capitale quand la peste est à ses portes, si ses habitants ont de quoi tenir sans le commerce.

    Les vassaux laissent leurs chemins ouverts : fermer coûte des bras et tout le commerce, et peu de seigneurs s'y risquent.
    """
    from sim import peste
    from sim.departs import ration_journaliere, reserve_en_jours
    from sim.model import lire_stock_marchandise
    cellule = monde.cells[maison.cell_id]
    # Deux maisons peuvent siéger dans la même province : seul le maître du bourg la ferme.
    if peste.verifier_fermeture(monde, cle, maison.cell_id, True) is not None or cellule.population <= 0:
        return None
    stock = max(0.0, lire_stock_marchandise(cellule, _constantes.MARCHANDISE_NOURRITURE))
    reserve = reserve_en_jours(cellule.population, stock, max(0.0, cellule.food_deficit_kg), ration_journaliere())
    voulue = peste.charger_regles().ia['reserve_jours']
    if reserve < voulue:
        return None
    foyer = peste.a_ses_portes(monde, maison.cell_id)[0]
    return _proposition(maison, {'type': 'fermer_une_province', 'maison': cle, 'cell': maison.cell_id, 'fermee': True},
                        {'regle': 'peste aux portes', 'terre_malade': foyer.cell_id, 'malades': foyer.malades,
                         'reserve_jours': reserve, 'reserve_voulue_jours': voulue})


def _place_de_guerre(monde, maison, cle, regles, par_id, lecture=None, barree=None):
    """La place à prendre et pourquoi, ou None : `regle`, `place`, `jours`, `maitre`, `cible` (la tête
    du pays du maître) et `raison` (la `Raison` d'une guerre neuve, None en campagne).

    En guerre, la plus proche place d'un ennemi. Sinon la plus proche place d'un pays à qui la guerre
    peut être déclarée et que rien ne la retient d'attaquer (`diplomatie_ia.retenues`) : la paix trop jeune la
    retient, sauf pour une revendication. Les rivaux ne se lisent que pour une maison qui pourrait être prête.
    `lecture` : le monde du jour lu pour la diplomatie. `barree` écarte les places au bout d'une route barrée.
    """
    from sim import diplomatie, diplomatie_ia, guerre, raisons
    if maison.cell_id is None:
        return None
    rivaux = None
    if _en_campagne(monde, cle, par_id):
        def vise(maitre):
            return guerre.en_guerre(monde, cle, maitre, par_id=par_id)
    else:
        lecture = diplomatie.Lecture(monde, par_id, regles_de_guerre=regles) if lecture is None else lecture
        au_plus_tot = min(regles.ia_annees_de_paix, lecture.regles.ia['annees_de_paix_d_une_proie'])
        if (not _paix_assez_longue(monde, cle, regles, par_id, au_plus_tot)
                and not any(r.maison == cle for r in monde.revendications)):
            return None
        rivaux = diplomatie_ia.rivaux_sans_retenue(lecture, cle, raisons.rivaux(monde, cle, par_id))
        if not rivaux:
            return None

        def vise(maitre):
            return raisons.tete_du_pays(par_id, maitre) in rivaux
    place = guerre.place_a_prendre(monde, cle, maison.cell_id, regles, vise, barree=barree)
    if place is None:
        return None
    cid, jours, maitre = place
    cible = raisons.tete_du_pays(par_id, maitre)
    return {'regle': REGLE_CAMPAGNE if rivaux is None else REGLE_GUERRE_NEUVE, 'place': cid, 'jours': jours,
            'maitre': maitre, 'cible': cible, 'raison': None if rivaux is None else rivaux[cible]}


def _place_d_un_rebelle(monde, maison, cle, regles, par_id, lecture=None, depart=None):
    """Le siège d'un vassal révolté qu'un prince dur va cerner, ou None ; la forme est celle de `_place_de_guerre`, avec les
    hommes du rebelle (`siens`) et ceux qu'on lève contre lui (`hommes`)."""
    from sim import diplomatie, vassalite_ia
    lecture = diplomatie.Lecture(monde, par_id, regles_de_guerre=regles) if lecture is None else lecture
    rebelle = vassalite_ia.rebelle_a_soumettre(lecture, cle, maison.cell_id if depart is None else depart, regles)
    if rebelle is None:
        return None
    return {'regle': REGLE_D_UN_REBELLE, 'place': rebelle['place'], 'jours': rebelle['jours'], 'maitre': rebelle['vassal'],
            'cible': rebelle['vassal'], 'raison': None, 'siens': rebelle['siens'], 'hommes': rebelle['hommes']}


def _batit_deja(monde, cle) -> bool:
    """Un chantier de province à la fois : elle en a un en cours, ou déposé pour demain."""
    return (any(b.en_chantier and b.maison == cle for b in getattr(monde, 'batiments_de_province', ()))
            or any(isinstance(i, BatirDansUneProvince) and i.maison == cle for i in monde.intentions_en_attente))


def _sans_caserne(monde, cle, cell_id, guerre_) -> bool:
    """Vrai pour la tête d'un pays qui n'a de caserne ni bâtie, ni en chantier, ni déposée dans `cell_id`, la cellule
    de sa capitale."""
    from sim import raisons
    if guerre_ is None:
        return False
    regles, par_id = guerre_[0], guerre_[1]
    if raisons.tete_du_pays(par_id, cle) != cle:
        return False
    nature = regles.batiment_de_levee
    return not (any(b.cell_id == cell_id and b.nature == nature for b in getattr(monde, 'batiments_de_province', ()))
                or any(isinstance(i, BatirDansUneProvince) and i.cell_id == cell_id and i.nature == nature
                       for i in monde.intentions_en_attente))


def _garde_la_place_de_la_caserne(monde, cle, cell_id, guerre_) -> bool:
    """Vrai si la dernière place libre de la province, les dépôts comptés, attend la caserne : aucun autre bâtiment
    ne la prend."""
    from sim import batiments
    if not _sans_caserne(monde, cle, cell_id, guerre_):
        return False
    deposes = [(i.cell_id, i.nature) for i in monde.intentions_en_attente if isinstance(i, BatirDansUneProvince)]
    pris, places = batiments.places_de_la_province(monde, cell_id, deposes)
    return pris >= places - 1


def _proposition_de_batiment(monde, maison, cle, types, guerre_=None):
    """Un bâtiment dans la cellule de sa capitale : le moulin, puis la caserne, la grange et le marché.

    Un chantier à la fois : rien tant que la maison en a un en cours ou déposé.
    Un bâtiment qui n'est ni bâti ni déposé, que le grenier et le trésor paient au-delà
    de la réserve voulue, se propose pour sa raison, la première qui tient, dans cet
    ordre (le grain nourrit tout le reste). La caserne se bâtit quand une place
    de guerre est à prendre ou un vassal révolté à cerner, et, pour la tête d'un pays, quand un pays la menace
    (`Lecture.menaces`) ; `guerre_` : les règles de la guerre, l'index du registre et la lecture du jour. La tête
    d'un pays sans caserne lui garde la dernière place libre de la province.
    Un bâtiment déjà déposé en attente arrête la maison : jamais un grenier payé
    deux fois.
    """
    from sim import batiments
    if maison.cell_id is None:
        return None
    if _batit_deja(monde, cle):
        return None
    grenier = monde.greniers[cle].get(_constantes.MARCHANDISE_NOURRITURE, 0)
    from sim import monnaie
    pieces = _pieces_au_dela_de_la_reserve(monde, cle, monnaie.charger_regles())
    reserve = None
    garde = _garde_la_place_de_la_caserne(monde, cle, maison.cell_id, guerre_)
    for nature, regle in (('moulin', 'moulin_quand_le_grenier_le_permet'),
                          ('caserne', 'caserne_pour_la_guerre'),
                          ('grange', 'grange_quand_les_gens_partent'),
                          ('marche', 'marche_quand_la_province_commerce')):
        if (nature not in types or (garde and nature != 'caserne')
                or batiments.verifier(monde, cle, maison.cell_id, nature, types) is not None):
            continue
        if pieces is not None and pieces < batiments.cout_pieces(monde, types[nature], maison.cell_id):
            continue
        if reserve is None:
            reserve = _reserve_voulue(monde, _lieux_de_la_maison(monde, cle))['reserve_voulue_kg']
        cout = batiments.cout_kg(monde, types[nature], maison.cell_id)
        if not grenier > reserve + cout:
            continue
        raison = {'regle': regle}
        if nature == 'caserne':
            place = None if guerre_ is None else (_place_d_un_rebelle(monde, maison, cle, *guerre_)
                                                  or _place_de_guerre(monde, maison, cle, *guerre_))
            if place is not None:
                raison |= {'place': place['place'], 'jours_de_marche': place['jours'],
                           'maitre_de_la_place': place['maitre'], 'cible': place['cible']}
            else:
                menaces = guerre_[-1].menaces(cle) if _sans_caserne(monde, cle, maison.cell_id, guerre_) else ()
                if menaces:
                    raison = {'regle': 'caserne_contre_une_menace', 'cible': menaces[0]}
                elif garde:
                    raison = {'regle': 'caserne_a_la_derniere_place'}
                else:
                    continue
        elif nature == 'grange':
            partis, arrives = _partis_et_arrives_30j(monde, maison.cell_id)
            if not partis > arrives:
                continue
            raison |= {'partis_30j': partis, 'arrives_30j': arrives}
        elif nature == 'marche':
            commerce = _commerce_30j_kg(monde, maison.cell_id)
            if not commerce > 0:
                continue
            raison |= {'commerce_30j_kg': commerce}
        raison |= {'grenier_nourriture_kg': grenier, 'reserve_voulue_kg': reserve, 'cout_kg': cout}
        return {
            'maison': {'sorte': maison.sorte, 'id': maison.id},
            'intention': {'type': TYPE_BATIR_DANS_UNE_PROVINCE, 'maison': cle, 'cell': maison.cell_id,
                          'nature': nature},
            'raison': raison,
        }
    return None


def _proposition_du_royaume(monde, maison, cle, types, guerre_):
    """Ce que la tête d'un pays bâtit au-delà de sa capitale, dans ses provinces et celles de ses vassaux, un chantier à la fois."""
    from sim import monnaie
    if maison.cell_id is None or _batit_deja(monde, cle):
        return None
    return _batiment_du_royaume(monde, maison, cle, types, guerre_, _pieces_au_dela_de_la_reserve(monde, cle, monnaie.charger_regles()),
                                monde.greniers[cle].get(_constantes.MARCHANDISE_NOURRITURE, 0), None)


# Ce qu'un prince bâtit dans les provinces de son pays, dans cet ordre, et pourquoi ; `None` : la spécialité qui se vend le mieux.
_BATIMENTS_DU_ROYAUME = ((None, 'specialite_pour_vendre_au_loin'), ('chatellenie', 'chatellenie_pour_l_impot'),
                         ('halle', 'halle_ou_partent_les_marchands'), ('moulin', 'moulin_dans_le_royaume'),
                         ('canal', 'canal_sur_les_pentes'), ('hospice', 'hospice_ou_passent_les_marchands'),
                         ('hotel_dieu', 'hotel_dieu_du_royaume'), ('marche', 'marche_du_royaume'),
                         ('arsenal', 'arsenal_du_royaume'), ('forteresse', 'forteresse_du_royaume'))
# Il garde au trésor autant qu'il dépense : un bâtiment de province n'est pas une urgence.
_FOIS_LE_PRIX = 2


def _batiment_du_royaume(monde, maison, cle, types, guerre_, pieces, grenier, reserve):
    """Le premier besoin de la liste qui a sa province, la plus peuplée d'abord. Un seigneur, et un monde sans monnaie,
    n'en décident pas."""
    from sim import batiments, negoce, raisons
    if pieces is None or guerre_ is None or negoce.negoce_de(monde) is None:
        return None
    _regles, par_id, lecture = guerre_
    if raisons.tete_du_pays(par_id, cle) != cle:
        return None
    provinces = sorted((cid for cid, pays in lecture.tenants.items() if pays == cle and cid in monde.cells),
                       key=lambda cid: (-monde.cells[cid].population, cid))
    if reserve is None:
        reserve = _reserve_voulue(monde, _lieux_de_la_maison(monde, cle))['reserve_voulue_kg']
    garde = _garde_la_place_de_la_caserne(monde, cle, maison.cell_id, guerre_)
    (vendent, _achetent), passent, seuils = negoce.ventes_et_achats(monde), negoce.places_passantes(monde), negoce.charger_regles().ia

    def payable(nature, cid):
        return (pieces >= _FOIS_LE_PRIX * batiments.cout_pieces(monde, types[nature], cid)
                and grenier > reserve + batiments.cout_kg(monde, types[nature], cid))

    def a_besoin(nature, cid):
        if nature == 'halle':
            return vendent.get(cid, 0.0) >= seuils['ventes_pour_une_halle']
        return nature != 'hospice' or passent.get(cid, 0.0) >= seuils['passage_pour_un_hospice']

    for nature, regle in _BATIMENTS_DU_ROYAUME:
        if nature is not None and nature not in types:
            continue
        for cid in provinces:
            if garde and cid == maison.cell_id:
                continue
            if nature is None:
                choisie = _specialite_a_ouvrir(monde, cle, cid, types, payable)
            else:
                choisie = (nature, {}) if (a_besoin(nature, cid) and payable(nature, cid)
                                           and batiments.verifier(monde, cle, cid, nature, types) is None) else None
            if choisie is None:
                continue
            nature_, plus = choisie
            return {'maison': {'sorte': maison.sorte, 'id': maison.id},
                    'intention': {'type': TYPE_BATIR_DANS_UNE_PROVINCE, 'maison': cle, 'cell': cid, 'nature': nature_},
                    'raison': {'regle': regle, 'cell': cid, **plus, 'grenier_nourriture_kg': grenier,
                               'reserve_voulue_kg': reserve, 'cout_kg': batiments.cout_kg(monde, types[nature_], cid)}}
    return None


def _specialite_a_ouvrir(monde, cle, cid, types, payable):
    """`(nature, raison)` de la spécialité qui rapporterait le plus à cette province aux prix du jour, ou None : elle en a
    une, sa terre n'en permet aucune ou le trésor ne la paie pas."""
    from sim import batiments, marchandises
    if batiments.specialite_de_la_province(monde, cid, types) is not None:
        return None
    marche, meilleure = None, None
    for nature, type_ in types.items():
        if not type_.produits or not payable(nature, cid) or batiments.verifier(monde, cle, cid, nature, types) is not None:
            continue
        marche = marchandises.marchandises_du_monde(monde) if marche is None else marche
        rapport = None if marche is None else marche.rapport(cid, type_)
        if rapport is not None and rapport.florins > 0 and (meilleure is None or rapport.florins > meilleure[1]):
            meilleure = nature, rapport.florins
    return None if meilleure is None else (meilleure[0], {'florins_par_an': meilleure[1]})


def _villes_tenues(monde, cle):
    """Les villes dessinées dont cette maison tient le bourg, par cellule."""
    from sim.site1400 import villes_dessinees
    return [cid for cid in sorted(villes_dessinees()) if cid in monde.cells
            and any(l.rang == 0 and l.maitre == cle for l in monde.cells[cid].lieux)]


def _a_des_ruines(monde, cell_id):
    cite = getattr(monde, 'cites', {}).get(cell_id)
    return cite is not None and bool(cite.ruines)


def _proposition_de_consigne(monde, maison, cle, cell_id):
    """Le métier que la ville sert d'abord : celui dont le bien manque le plus et à qui des bras suffisent."""
    from sim import consignes, metiers
    voulu, avant = metiers.metier_a_servir(monde, cell_id), consignes.lire(monde, cell_id).d_abord
    if voulu == avant:
        return None
    return _proposition(maison, {'type': TYPE_DONNER_UNE_CONSIGNE, 'maison': cle, 'cell': cell_id, 'consigne': consignes.D_ABORD,
                                 'valeur': voulu}, {'regle': 'metier_du_bien_qui_manque', 'avant': avant})


def _proposition_de_cite(monde, maison, cle, cell_id, confie):
    """Un chantier dans une ville dessinée qu'elle tient : un atelier, la forteresse, l'enceinte, un puits, une maison.

    `confie` : ce qu'on peut y faire, au sens de `sim.consignes`. Un chantier à la fois, sans compter les maisons qu'elle
    relève d'un feu (`_proposition_de_relever`), et payé au-delà de la réserve voulue et de celle de la consigne ; un
    grand ouvrage l'est `marge_d_un_ouvrage` fois. Un atelier s'ouvre à sa meilleure place quand ceux de son bien, tous
    ouverts, ne suffiraient pas à la ville ; il passe avant les grands ouvrages quand il est urgent (`urgente_a`,
    data/metiers.toml), après eux sinon. Un puits se creuse avant eux, là où assez de foyers ont l'eau trop loin. Une
    maison neuve se bâtit sur le premier lot nu du site, à l'usage qu'il dit, quand plus de gens arrivent qu'il n'en part ;
    sinon la plus pauvre maison de la ville s'améliore, la plus exposée au feu d'abord.
    """
    from sim import cite, consignes, metiers, quartiers
    from sim.foyers import ranger_en_foyers
    ville = cite.lire_cite(monde, cell_id)
    if ville is None:
        return None
    brules, regles, base = {r.lot for r in ville.cite.ruines}, cite.charger_regles(), {'maison': cle, 'cell': cell_id}
    if any(c.maison == cle and c.lot not in brules for c in ville.cite.chantiers):
        return None
    foyers = ranger_en_foyers(next(l for l in monde.cells[cell_id].lieux if l.rang == 0).population).nombre
    d_abord, ensuite = [], []
    voulu = metiers.atelier_voulu(monde, cell_id) if consignes.ATELIERS in confie else None
    if voulu is not None:
        usage, lot, part, amenager = voulu
        (d_abord if part < metiers.charger_regles().ia['urgente_a'] else ensuite).append((
            cite.MAISON, lot, usage, 1, 'atelier_du_bien_qui_manque',
            {'type': TYPE_AMENAGER_UNE_MAISON if amenager else TYPE_BATIR_SUR_UN_LOT, **base, 'lot': lot, 'usage': usage}, {'part_du_besoin_couverte': part}))
    if consignes.MAISONS in confie:
        partis, arrives = _partis_et_arrives_30j(monde, cell_id)
        puits, nu = quartiers.puits_voulu(ville, foyers), next((lot for lot in cite.lots_nus(ville) if lot not in brules), None)
        if puits is not None:
            d_abord.append(_sur_un_lot(base, puits[0], cite.PUITS, 'puits_ou_l_eau_est_loin', foyers_loin_de_l_eau=puits[1]))
        if nu is not None and arrives > partis:
            ensuite.append(_sur_un_lot(base, nu, ville.lots[nu].usage, 'maison_neuve_quand_les_gens_arrivent'))
        pauvre = quartiers.la_plus_pauvre(ville, foyers)
        if pauvre is not None:
            ensuite.append((cite.MAISON, pauvre.lot, None, 1, 'la_plus_pauvre_maison_s_ameliore',
                            {'type': TYPE_AMELIORER_UNE_MAISON, **base, 'lot': pauvre.lot}, {}))
    ouvrages = [(ouvrage, None, None, regles.ia['marge_d_un_ouvrage'], f'{ouvrage}_quand_le_grenier_deborde',
                 {'type': TYPE_AGRANDIR_LA_VILLE, **base, 'ouvrage': ouvrage}, {}) for ouvrage in cite.OUVRAGES if consignes.OUVRAGES in confie]
    return _premier_voeu(monde, maison, cle, cell_id, [*d_abord, *ouvrages, *ensuite])


def _proposition_de_relever(monde, maison, cle, cell_id):
    """Relever une maison brûlée de cette ville à l'usage qu'elle avait, `ruines_a_la_fois` au plus, sans attendre le jour du mois."""
    from sim import cite
    ville = cite.lire_cite(monde, cell_id)
    ouverts = {c.lot for c in ville.cite.chantiers if c.maison == cle}
    ruines = [r for r in sorted(ville.cite.ruines, key=lambda r: r.lot) if r.lot not in ouverts]
    if not ruines or len(ville.cite.ruines) - len(ruines) >= cite.charger_regles().ia['ruines_a_la_fois']:
        return None
    brulee = ruines[0]
    return _premier_voeu(monde, maison, cle, cell_id, [_sur_un_lot(
        {'maison': cle, 'cell': cell_id}, brulee.lot, brulee.usage, 'maison_brulee_se_releve', brulee_au_tick=brulee.tick)])


def _est_percee(monde, cell_id):
    """Vrai si les murs de cette ville dessinée ont été abîmés et que personne ne les répare encore."""
    from sim import cite
    if not getattr(monde, 'degats', {}).get(cell_id) or cite.site_de(cell_id) is None:
        return False
    return not any(c.ouvrage == cite.REPARATION for c in monde.cites.get(cell_id, cite.Cite()).chantiers)


def _proposition_de_reparer(monde, maison, cle, cell_id):
    """Réparer les murs qu'un assaut a percés dans cette ville, sans attendre le jour du mois."""
    from sim import cite
    return _premier_voeu(monde, maison, cle, cell_id, [(
        cite.REPARATION, None, None, 1, 'murs_perces_se_reparent',
        {'type': TYPE_REPARER_LES_MURS, 'maison': cle, 'cell': cell_id}, {'degats': len(monde.degats[cell_id])})])


def _sur_un_lot(base, lot, usage, regle, **lu):
    """Le vœu de bâtir sur un lot nu, tel que `_premier_voeu` l'examine."""
    from sim import cite
    return cite.MAISON, lot, usage, 1, regle, {'type': TYPE_BATIR_SUR_UN_LOT, **base, 'lot': lot, 'usage': usage}, lu


def _premier_voeu(monde, maison, cle, cell_id, voeux):
    """Le premier de ces chantiers que le dépôt accepterait et que le grenier paie au-delà de la réserve ; None sinon.

    Un vœu : `(ouvrage, lot, usage, combien de fois son coût, règle, intention, ce que la règle a lu)`. La maison n'en
    dépose qu'un par jour ; sa réserve est la plus grande de la sienne et de celle que la consigne met à part.
    """
    from sim import cite, consignes
    deposes, grenier = chantiers_deposes(monde), monde.greniers[cle].get(_constantes.MARCHANDISE_NOURRITURE, 0)
    if any(d.maison == cle for d in deposes):
        return None
    reserve = max(_reserve_voulue(monde, _lieux_de_la_maison(monde, cle))['reserve_voulue_kg'], consignes.reserve_kg(monde, cell_id))
    if not grenier > reserve:
        return None
    partis, arrives = _partis_et_arrives_30j(monde, cell_id)
    gestes = {TYPE_BATIR_SUR_UN_LOT: cite.BATIR, TYPE_AMENAGER_UNE_MAISON: cite.AMENAGER}
    for ouvrage, lot, usage, marge, regle, intention, lu in voeux:
        refus, projet = cite.juger(monde, cle, cell_id, ouvrage, lot, usage, gestes.get(intention['type'], cite.AMELIORER), deposes)
        cout = 0 if projet is None else projet.journees * salaire_journee_kg(monde, cell_id)
        if refus is not None or not grenier > reserve + marge * cout:
            continue
        return _proposition(maison, intention, {
            'regle': regle, **lu, 'partis_30j': partis, 'arrives_30j': arrives, 'grenier_nourriture_kg': grenier,
            'reserve_voulue_kg': reserve, 'cout_kg': cout})
    return None


def _propositions_des_syndics(monde, maison, cle, jour_du_mois):
    """Ce que les syndics font pour le maître absent, dans ses villes dessinées : ce qu'il leur a confié, et rien d'autre.

    Ils ouvrent le grenier le jour où la faim dure, réparent les murs percés, relèvent les maisons brûlées, et ouvrent un
    autre chantier par mois au plus, par les règles que l'IA suit pour elle-même. Chaque geste porte sa ville, pour que le maître le retrouve (`syndics`).
    """
    from sim import consignes
    propositions = []
    for cell_id in _villes_tenues(monde, cle):
        confie, secours, chantier = consignes.lire(monde, cell_id).syndics, None, None
        if consignes.SECOURS in confie:
            secours = _proposition_de_secours(monde, maison, cle)
        if secours is not None and any(ligne['cell_id'] == cell_id for ligne in secours['raison']['lieux']):
            propositions.append({**secours, 'syndics': cell_id})
            break  # le grenier ne paie pas deux projets le même jour
        if consignes.OUVRAGES in confie and _est_percee(monde, cell_id):
            chantier = _proposition_de_reparer(monde, maison, cle, cell_id)
        if chantier is None and jour_du_mois:
            chantier = _proposition_de_cite(monde, maison, cle, cell_id, confie)
        elif chantier is None and consignes.MAISONS in confie and _a_des_ruines(monde, cell_id):
            chantier = _proposition_de_relever(monde, maison, cle, cell_id)
        if chantier is not None:
            propositions.append({**chantier, 'syndics': cell_id})
            break
    return propositions


def _proposition(maison, intention, raison):
    return {'maison': {'sorte': maison.sorte, 'id': maison.id}, 'intention': intention, 'raison': raison}


def _propositions_de_guerre(monde, maison, cle, regles, par_id, lecture=None):
    """Lever l'armée qui secourra ou prendra une place, et d'abord déclarer la guerre si elle est neuve ; ou rien.

    La caserne achevée dans sa capitale tenue, sans armée en campagne ni levée déposée, la maison lève
    sur ses lieux de la cellule de sa capitale, chacun à sa part, autant d'hommes que son grenier en
    nourrit au-delà de sa réserve voulue, pour la marche et `ia_jours_de_siege_voulus` jours de siège, et
    que son trésor en paie `mois_de_solde` mois (data/monnaie.toml) ;
    jamais plus que son pays n'en tient, jamais moins que `ia_hommes_minimum`. La levée se vérifie par
    la règle du dépôt.

    Une place de son pays assiégée qu'elle peut secourir (`_place_a_secourir`) passe avant toute place à
    prendre, et le siège d'un vassal révolté après elle. Sa capitale assiégée et elle trop faible pour la secourir,
    elle ne lève pas : les murs valent mieux. Une place au bout d'une route barrée (`_Ennemies.barrage`) n'est pas à
    prendre.
    """
    from sim import guerre, intentions, monnaie, rencontres
    if any(a.maison == cle for a in monde.armees) or any(
            isinstance(i, LeverArmee) and i.maison == cle for i in monde.intentions_en_attente):
        return []
    if guerre.raison_levee_fermee(monde, cle, regles) is not None:
        return []
    # La caserne tient : la capitale est sur la carte et son bourg à elle.
    capitale = monde.cells[maison.cell_id]
    moyens = {}

    def lire_les_moyens():
        if not moyens:
            lieux = [(maison.cell_id, l.rang, guerre.levee_maximale(monde, maison.cell_id, l.rang, regles))
                     for l in sorted(capitale.lieux, key=lambda l: l.rang) if l.maitre == cle]
            moyens['lieux'] = [(c, r, n) for c, r, n in lieux if n > 0]
            # Aucun autre geste de la maison ne prend son grain ce jour : le grain libre est celui du grenier.
            moyens['grenier'] = monde.greniers[cle].get(_constantes.MARCHANDISE_NOURRITURE, 0)
            moyens['reserve'] = _reserve_voulue(monde, _lieux_de_la_maison(monde, cle))['reserve_voulue_kg']
            moyens['au_plus'] = min(sum(n for _c, _r, n in moyens['lieux']), guerre._paysans(capitale),
                                    guerre.hommes_du_pays_maximum(monde, cle, regles, par_id))
            if monnaie.monnaie_de(monde) is not None:
                comptes = monnaie.charger_regles()
                par_homme = monnaie.solde_d_un_homme(monde, cle, comptes) * comptes.ia['mois_de_solde']
                if par_homme:
                    moyens['au_plus'] = min(moyens['au_plus'],
                                            int(max(0.0, intentions.pieces_libres(monde, cle)) // par_homme))
        return moyens

    def par_homme(jours):
        return (regles.ration_kg_par_homme_par_jour * _constantes.TICK_DURATION_DAYS
                * (jours + regles.ia_jours_de_siege_voulus))

    def hommes_pour(jours):
        lus = lire_les_moyens()
        payes = int((lus['grenier'] - lus['reserve']) // par_homme(jours)) if lus['grenier'] > lus['reserve'] else 0
        return min(lus['au_plus'], payes)

    ennemies, un_homme = _Ennemies(monde, cle, par_id, regles), {}

    def notre_force(jours, marche):
        hommes = hommes_pour(jours)
        if hommes < regles.ia_hommes_minimum:
            return 0.0
        if marche not in un_homme:
            un_homme[marche] = rencontres.force_d_une_levee(monde, cle, 1, ennemies.regles, marche)
        return hommes * un_homme[marche]

    place = _place_a_secourir(monde, cle, par_id, ennemies, maison.cell_id, maison.cell_id, notre_force)
    if place is None:
        if maison.cell_id in ennemies.assiegees():
            return []
        place = (_place_d_un_rebelle(monde, maison, cle, regles, par_id, lecture)
                 or _place_de_guerre(monde, maison, cle, regles, par_id, lecture,
                                     ennemies.barrage(maison.cell_id, notre_force)))
    if place is None or grain_libre(monde, cle) != lire_les_moyens()['grenier']:
        return []
    cid_place, jours, maitre = place['place'], place['jours'], place['maitre']
    lus, hommes = lire_les_moyens(), hommes_pour(jours)
    if hommes < max(regles.ia_hommes_minimum, place.get('hommes', 0)):
        return []
    # Un rebelle ne demande que de quoi le cerner ; un ennemi, tout ce qu'elle peut tenir.
    hommes = max(regles.ia_hommes_minimum, place.get('hommes', hommes))
    levee, reste = [], hommes
    for c, r, n in lus['lieux']:
        if reste <= 0:
            break
        levee.append([c, r, min(n, reste)])
        reste -= min(n, reste)
    grenier, vivres = lus['grenier'], hommes * par_homme(jours)
    if guerre.verifier_levee(monde, cle, tuple(map(tuple, levee)), vivres, regles, grenier) is not None:
        return []
    raison = {'regle': place['regle'], 'cible': place['cible'], 'maitre_de_la_place': maitre, 'place': cid_place,
              'jours_de_marche': jours, 'habitants_de_la_place': monde.cells[cid_place].lieux[0].population,
              'hommes': hommes, 'grenier_nourriture_kg': grenier, 'reserve_voulue_kg': lus['reserve'],
              'vivres_kg': vivres}
    propositions = []
    if place['raison'] is not None:
        raison['raison_de_la_guerre'] = place['raison'].en_document()
        propositions.append(_proposition(
            maison, {'type': TYPE_DECLARER_GUERRE, 'maison': cle, 'cible': place['cible']}, raison))
    propositions.append(_proposition(maison, {'type': TYPE_LEVER_ARMEE, 'maison': cle, 'lieux': levee,
                                              'vivres_kg': vivres}, raison))
    return propositions


def _propositions_des_armees(monde, maison, cle, regles, par_id=None, _lecture=None):
    """Chaque jour, pour chaque armée de la maison, au plus un geste : rentrer, secourir, assiéger ou marcher.

    1. la place qu'elle a prise : elle s'y tient tant qu'une guerre l'engage, qu'il lui reste des vivres, qu'elle
       n'est pas battue et que nul n'assiège sa capitale ; ensuite elle rentre (`place_prise`) ;
    2. sans vivres et endettée : elle rentre (`armee_affamee`) ;
    3. vaincue ou dérobée à son dernier engagement : elle rentre (`armee_battue`) ;
    4. repoussée d'une place dont la garnison dépasse ceux qui restent devant : elle lève le camp et rentre
       (`assaut_repousse`) ;
    5. une place de son pays assiégée qu'elle peut secourir : elle y marche (`secours_d_une_place`), si elle
       n'y va ou n'y est pas déjà ; une armée qui assiège ne lâche son siège que pour sa capitale ;
    6. devant une place que son capitaine juge pouvoir enlever, ses échelles et ses béliers prêts : elle donne
       l'assaut (`assaut_d_une_place`), une seule fois par place ;
    7. devant une place, ou en marche par une route libre, tant qu'une guerre l'engage : elle continue ;
    8. en paix, un vassal révolté qu'elle peut cerner : elle marche à son siège et s'y tient jusqu'à ce qu'il se
       soumette (`siege_d_un_vassal_revolte`) ;
    9. au bourg d'un maître avec qui la maison est en guerre : elle l'assiège (`place_ennemie`) ;
    10. sinon elle marche vers la plus proche place d'un ennemi au bout d'une route libre
       (`marche_vers_la_place`), ou rentre s'il n'y en a plus à portée (`sans_place_a_prendre`), sa guerre
       finie comprise.
    """
    from sim import guerre, raisons, rencontres, siege
    par_id = raisons.index_des_maisons(monde) if par_id is None else par_id
    propositions, assaillies = [], set()
    ennemies = _Ennemies(monde, cle, par_id, regles)
    for armee in sorted((a for a in monde.armees if a.maison == cle), key=lambda a: a.identifiant):
        base = {'armee': armee.identifiant, 'cell_id': armee.cell_id, 'rang': armee.rang, 'hommes': armee.hommes,
                'vivres_kg': armee.vivres_kg, 'dette_kg': armee.dette_kg}
        renvoi = {'type': TYPE_RENVOYER_ARMEE, 'maison': cle, 'armee': armee.identifiant}
        prises = [p for p in monde.prises if p['armee'] == armee.identifiant]
        # Le vainqueur garde la place qu'il vient de prendre.
        if (prises and prises[-1]['cell_id'] == armee.cell_id and armee.vivres_kg > 0
                and _en_campagne(monde, cle, par_id) and not rencontres.battue(monde, armee.identifiant)
                and maison.cell_id not in ennemies.assiegees()):
            continue
        if prises:
            propositions.append(_proposition(maison, renvoi, {'regle': 'place_prise', **base,
                                                              'place': prises[-1]['cell_id']}))
            continue
        if armee.vivres_kg <= 0 and armee.dette_kg > 0:
            propositions.append(_proposition(maison, renvoi, {'regle': 'armee_affamee', **base}))
            continue
        if rencontres.battue(monde, armee.identifiant):
            propositions.append(_proposition(maison, renvoi, {'regle': 'armee_battue', **base}))
            continue
        if siege.camp_a_lever(monde, armee):
            propositions.append(_proposition(maison, renvoi, {'regle': REGLE_DU_CAMP_LEVE, **base, 'place': armee.siege,
                                                              'garnison': siege.garnison(monde, armee.siege)}))
            continue
        forces = {}

        def notre_force(_jours, marche, armee=armee, forces=forces):
            if marche not in forces:
                forces[marche] = rencontres.force_des_armees(monde, [armee], ennemies.regles, regles, marche)
            return forces[marche]

        secours = _place_a_secourir(monde, cle, par_id, ennemies, maison.cell_id, armee.cell_id, notre_force,
                                    None if armee.siege is None else maison.cell_id)
        if secours is not None:
            cid = secours['place']
            if armee.destination == (cid, 0) or (armee.destination is None and (armee.cell_id, armee.rang) == (cid, 0)):
                continue
            if guerre.verifier_marche(monde, cle, armee.identifiant, cid, 0) is None:
                propositions.append(_proposition(
                    maison, {'type': TYPE_MARCHER, 'maison': cle, 'armee': armee.identifiant, 'cell': cid, 'rang': 0},
                    {'regle': secours['regle'], **base, 'place': cid, 'jours_de_marche': secours['jours'],
                     'maitre_de_la_place': secours['maitre']}))
                continue
        if armee.siege is not None and armee.siege not in assaillies and guerre.verifier_assaut(monde, cle, armee.identifiant) is None:
            avis = siege.avis(monde, armee)
            if not avis['garnison'] or avis['pret'] and avis['rapport'] >= siege.charger_regles().avis['rapport_de_l_ia']:
                assaillies.add(armee.siege)
                propositions.append(_proposition(
                    maison, {'type': TYPE_DONNER_L_ASSAUT, 'maison': cle, 'armee': armee.identifiant},
                    {'regle': REGLE_ASSAUT, **base, 'place': armee.siege, 'garnison': avis['garnison'], 'rapport': avis['rapport'],
                     'maitre_de_la_place': monde.cells[armee.siege].lieux[0].maitre}))
                continue
        barree = ennemies.barrage(armee.cell_id, notre_force)
        if (armee.siege is not None or armee.destination is not None) and _en_campagne(monde, cle, par_id):
            # La route qui reste à faire : une ennemie plus forte venue s'y tenir la ferme.
            if armee.siege is not None or barree is None or not barree(armee.route, 0):
                continue
        rebelle = _place_d_un_rebelle(monde, maison, cle, regles, par_id, _lecture, armee.cell_id)
        if rebelle is not None and armee.hommes > rebelle['siens']:
            cid = rebelle['place']
            if armee.destination == (cid, 0) or (armee.destination is None and (armee.cell_id, armee.rang) == (cid, 0)):
                continue
            if guerre.verifier_marche(monde, cle, armee.identifiant, cid, 0) is None:
                propositions.append(_proposition(
                    maison, {'type': TYPE_MARCHER, 'maison': cle, 'armee': armee.identifiant, 'cell': cid, 'rang': 0},
                    {'regle': REGLE_D_UN_REBELLE, **base, 'place': cid, 'jours_de_marche': rebelle['jours'],
                     'maitre_de_la_place': rebelle['maitre']}))
                continue
        if guerre.verifier_siege(monde, cle, armee.identifiant) is None:
            maitre = monde.cells[armee.cell_id].lieux[0].maitre
            propositions.append(_proposition(
                maison, {'type': TYPE_ASSIEGER, 'maison': cle, 'armee': armee.identifiant},
                {'regle': 'place_ennemie', **base, 'maitre_de_la_place': maitre}))
            continue
        place = guerre.place_a_prendre(monde, cle, armee.cell_id, regles,
                                       lambda maitre: guerre.en_guerre(monde, cle, maitre, par_id=par_id),
                                       barree=barree)
        if place is None or guerre.verifier_marche(monde, cle, armee.identifiant, place[0], 0) is not None:
            propositions.append(_proposition(maison, renvoi, {'regle': 'sans_place_a_prendre', **base}))
            continue
        cid_place, jours, maitre = place
        propositions.append(_proposition(
            maison, {'type': TYPE_MARCHER, 'maison': cle, 'armee': armee.identifiant, 'cell': cid_place, 'rang': 0},
            {'regle': 'marche_vers_la_place', **base, 'place': cid_place, 'jours_de_marche': jours,
             'maitre_de_la_place': maitre}))
    return propositions


def decider_intentions(monde, releve, maisons=None):
    """Propose dans l'ordre des maisons, sans écrire ni tirer d'aléa.

    `maisons` : la liste que la boucle de jeu a calculée une fois
    (`capitales.toutes_les_maisons_de_l_ia`) ; sans elle, la vue est refaite.
    La maison du joueur, ou celle qu'il vient de choisir, est écartée ici : seigneurie ou grande maison. Seuls ses
    syndics y agissent, là où il le leur a confié (`_propositions_des_syndics`).
    """
    from sim import consignes, programme_ia
    choix = maison_choisie(monde)
    pleine = _fenetre_pleine(monde)
    t = monde.ticks_ecoules
    propositions = []
    regles = types = guerre_ = comptes = None

    def lire_la_guerre():
        """Les règles de la guerre, l'index du registre et le monde du jour lu pour la diplomatie."""
        from sim import diplomatie, guerre
        regles_de_guerre, par_id = guerre.charger_regles(), {m.id: m for m in monde.maisons}
        return regles_de_guerre, par_id, diplomatie.Lecture(monde, par_id, regles_de_guerre=regles_de_guerre)

    # Le maître de chaque ville dessinée qui a des ruines, ou des murs percés, et cette ville.
    brulees = {lieu.maitre: cell_id for cell_id in sorted(getattr(monde, 'cites', {})) if _a_des_ruines(monde, cell_id)
               for lieu in monde.cells[cell_id].lieux if lieu.rang == 0}
    percees = {lieu.maitre: cell_id for cell_id in sorted(getattr(monde, 'degats', {})) if _est_percee(monde, cell_id)
               for lieu in monde.cells[cell_id].lieux if lieu.rang == 0}
    a_fermer = _capitales_a_fermer(monde)
    maisons = maisons_de_l_ia(monde) if maisons is None else maisons
    for maison in maisons:
        if maison.hors_carte is not None:
            continue
        if choix is not None and _cle_du_grenier(maison) == choix:
            if isinstance(choix, str) and monde.maison_du_joueur is not None:
                propositions.extend(_propositions_des_syndics(monde, maison, choix, pleine and _jour_de_la_part(choix, t)))
            continue
        cellule, plan = monde.cells.get(maison.cell_id), monde.plans.get(maison.cell_id)
        bourg = next((l for l in cellule.lieux if l.rang == 0), None) if cellule is not None else None
        faim = getattr(bourg, 'duree_faim_ticks', None)
        donnee = ('cellule' if cellule is None else 'plan' if plan is None else 'bourg' if bourg is None
                  else 'faim' if isinstance(faim, bool) or not isinstance(faim, int) or faim < 0 else None)
        if donnee is not None:
            raise ValueError(f'maison {maison.sorte} {maison.id} ({maison.nom}) : {donnee} absente ou non calculée')
        cle = _cle_du_grenier(maison)
        route = programme_ia.proposer_route_vers_le_champ(monde, maison, releve)
        if route is not None:
            propositions.append(route)
        secours = _proposition_de_secours(monde, maison, cle)
        if secours is not None:
            propositions.append(secours)
        # La peste n'attend pas le jour du mois.
        if cle in a_fermer:
            fermeture = _proposition_de_fermeture(monde, maison, cle)
            if fermeture is not None:
                propositions.append(fermeture)
        if pleine and isinstance(cle, str) and _jour_de_la_part(cle, t):
            proposition = _proposition_de_part(monde, maison, cle)
            if proposition is not None:
                propositions.append(proposition)
            # Les jauges, le même jour du mois, par le même chemin que le joueur.
            if regles is None:
                from sim import jauges
                regles = jauges.charger_regles()
            guerre_ = lire_la_guerre() if guerre_ is None else guerre_
            jauge = _proposition_de_jauge(monde, maison, cle, regles, guerre_[-1])
            if jauge is not None:
                propositions.append(jauge)
            # Ses comptes : l'impôt en pièces et le train de sa cour.
            if comptes is None:
                from sim import monnaie
                comptes = monnaie.charger_regles()
            propositions.extend(_propositions_de_comptes(monde, maison, cle, regles, comptes))
            # La réponse à son événement à choix, après le geste de jauge du jour.
            reponse = _proposition_de_reponse(monde, maison, cle, regles)
            if reponse is not None:
                propositions.append(reponse)
            # Bâtir dans sa province, par le même chemin que le joueur.
            if types is None:
                from sim import batiments
                types = batiments.charger_types()
            # Un chantier à la fois : pas de bâtiment le jour où la maison trace une
            # route ou ouvre son grenier (le grenier ne paie pas deux projets).
            libre = route is None and secours is None
            # Un vassal révolté n'attend pas : ses hommes partent avant le chantier du mois.
            campagne = (_propositions_de_guerre(monde, maison, cle, *guerre_)
                        if libre and reponse is None and _place_d_un_rebelle(monde, maison, cle, *guerre_) else [])
            batiment = _proposition_de_batiment(monde, maison, cle, types, guerre_) if libre and not campagne else None
            # La guerre, par les gestes du joueur, un jour où le grenier ne paie rien d'autre ; elle passe avant ce que
            # la maison bâtirait dans ses autres provinces et dans ses villes.
            if libre and reponse is None and batiment is None and not campagne:
                campagne = _propositions_de_guerre(monde, maison, cle, *guerre_)
            if libre and batiment is None and not campagne:
                batiment = _proposition_du_royaume(monde, maison, cle, types, guerre_)
            if batiment is not None:
                propositions.append(batiment)
            amelioration = _proposition_d_amelioration(monde, maison, cle, regles, guerre_[-1])
            if amelioration is not None:
                propositions.append(amelioration)
            # Ses villes dessinées : le métier à servir d'abord, puis un chantier, quand la province ne lui coûte rien ce jour.
            cite = None
            for cell_id in _villes_tenues(monde, cle):
                consigne = _proposition_de_consigne(monde, maison, cle, cell_id)
                if consigne is not None:
                    propositions.append(consigne)
                if cite is None and libre and batiment is None and not campagne:
                    cite = _proposition_de_cite(monde, maison, cle, cell_id, consignes.CONFIES)
            if cite is not None:
                propositions.append(cite)
            propositions.extend(campagne)
        elif pleine and (cle in percees or cle in brulees) and route is None and secours is None:
            # Les autres jours, elle répare les murs de sa ville, puis relève ses maisons brûlées.
            relevee = _proposition_de_reparer(monde, maison, cle, percees[cle]) if cle in percees else None
            if relevee is None and cle in brulees:
                relevee = _proposition_de_relever(monde, maison, cle, brulees[cle])
            if relevee is not None:
                propositions.append(relevee)
        # Les armées en campagne, chaque jour.
        if isinstance(cle, str) and getattr(monde, 'armees', None) and any(a.maison == cle for a in monde.armees):
            guerre_ = lire_la_guerre() if guerre_ is None else guerre_
            propositions.extend(_propositions_des_armees(monde, maison, cle, *guerre_))
    # La paix, guerre par guerre : les pays hors carte ou hors de la vue de l'IA traitent aussi.
    if getattr(monde, 'guerres', None):
        from sim import paix_ia
        propositions.extend(paix_ia.decider(monde, maisons, choix, propositions))
    # La diplomatie de même. Un monde sans les liens de 1400 n'en a pas.
    if getattr(monde, 'liens_des_maisons', None) and (pleine or getattr(monde, 'demandes', None)):
        from sim import diplomatie_ia
        guerre_ = lire_la_guerre() if guerre_ is None else guerre_
        propositions.extend(diplomatie_ia.decider(guerre_[-1], maisons, choix, pleine, propositions))
        # L'économie des pays qui traitent, après leurs promesses.
        from sim import economie_ia
        propositions.extend(economie_ia.decider(guerre_[-1], maisons, choix, pleine, propositions))
        # Ses vassaux ensuite : ceux qu'il faut ménager, presser ou reprendre.
        from sim import vassalite_ia
        propositions.extend(vassalite_ia.decider(guerre_[-1], maisons, choix, pleine))
        # Ce que ses gens lui demandent, puis ses trois ordres et ses lois, qui se paient des mêmes points.
        from sim import requetes_ia
        propositions.extend(requetes_ia.decider(guerre_[-1], maisons, choix, pleine, propositions))
        from sim import ordres_ia
        propositions.extend(ordres_ia.decider(guerre_[-1], maisons, choix, pleine, propositions))
        # Ce qu'elle mène en secret, de ce qui lui reste de points et de pièces.
        from sim import intrigue_ia
        propositions.extend(intrigue_ia.decider(guerre_[-1], maisons, choix, pleine, propositions))
        # Son titre, la couronne de l'Empire et son pape, de ce qui lui en reste encore.
        from sim import empire_ia
        propositions.extend(empire_ia.decider(guerre_[-1], maisons, choix, pleine, propositions))
        # Les missions que son pays a accomplies, prises le jour de la part, par le même geste que le joueur.
        propositions.extend(_missions_accomplies(guerre_[-1], maisons, choix, pleine))
    # La maisonnée en dernier : les réponses aux demandes en mariage et le chef à la tête de son armée, chaque jour ; les
    # mariages et qui élève les enfants, une fois la fenêtre pleine. Un monde sans famille n'en a pas.
    famille = getattr(monde, 'famille', None)
    if famille is not None and (pleine or famille.demandes or getattr(monde, 'armees', None)):
        from sim import famille_ia
        propositions.extend(famille_ia.decider(monde, maisons, choix, pleine,
                                               None if guerre_ is None else guerre_[-1], propositions))
    return propositions


def _missions_accomplies(lecture, maisons, joueur, pleine) -> list:
    """Chaque pays de l'IA qui a un arbre prend ses missions prêtes, le jour de sa part."""
    from sim import missions
    if not pleine:
        return []
    fiches = {cle_du_registre(m): {'sorte': m.sorte, 'id': m.id} for m in maisons}
    propositions = []
    for maison in missions.charger_arbres():
        if maison == joueur or maison not in lecture.par_id or not _jour_de_la_part(maison, lecture.monde.ticks_ecoules):
            continue
        for mission in missions.pretes(lecture, maison):
            propositions.append({'maison': dict(fiches.get(maison) or {'sorte': lecture.par_id[maison].sorte, 'id': maison}),
                                 'intention': {'type': TYPE_ACCOMPLIR_MISSION, 'maison': maison, 'mission': mission.id},
                                 'raison': {'regle': 'mission_accomplie', 'mission': mission.id}})
    return propositions


def jouer_ia(monde, releve, maisons=None):
    """Décide tout avant le premier dépôt ; note l'acceptation ou le refus."""
    for proposition in decider_intentions(monde, releve, maisons):
        try:
            recevoir_intention(monde, proposition['intention'])
        except IntentionRefusee as refus:
            releve.append(deepcopy(dict(tick=monde.ticks_ecoules, refus=str(refus), **proposition)))
        else:
            releve.append(deepcopy(dict(tick=monde.ticks_ecoules, **proposition)))


def maisons_actives_30j(ticks_ecoules, releve):
    """Compte les couples distincts déposés pendant les trente derniers jours, refus, gestes de syndics et gestes de la
    maisonnée exclus : confier un enfant n'est pas agir pour son pays.

    Les gestes sont notés avant le tick, avec le tick écoulé : après T jours, la fenêtre
    couvre les ticks T − D à T − 1. À D jours, elle égale la première fenêtre."""
    duree = _constantes.IA_DUREE_MESURE_JOURS
    fin = ticks_ecoules * _constantes.TICK_DURATION_DAYS
    if fin < duree:
        return -1
    return len({(e['maison']['sorte'], e['maison']['id']) for e in releve
                if 'refus' not in e and 'syndics' not in e and e.get('intention', {}).get('type') not in _GESTES_DE_FAMILLE
                and fin - duree <= e['tick'] * _constantes.TICK_DURATION_DAYS < fin})
