"""La rencontre des armées du monde : qui se bat, qui se dérobe, et ce qui revient au monde.

`guerre.avancer` appelle `chercher` après la marche ; le combat est celui de `sim/bataille.py`, sur le
champ de `sim/champ.py`, et les réglages sont la section `[rencontre]` de `data/bataille.toml`
(niveau 2). Le hasard d'une bataille est à elle (graine du monde, tick, identifiant) : rien n'est tiré
au générateur du monde.

Les batailles de capitaines se jouent dans le tick. Celle que le joueur commande reste ouverte et
retient le jour : ses gestes s'appliquent aussitôt, et la bataille finie rend ses pertes au monde.

L'assaut d'une place est un engagement de plus, qui porte la place (`Engagement.assaut`). L'assiégeant l'ordonne ; les
habitants prennent les armes pour lui répondre et les rendent le soir. Le vainqueur prend la place ; repoussé,
l'assiégeant tient toujours son siège. Ce qui touche aux murs est dans `sim/siege.py`.
"""
from dataclasses import dataclass, replace
import functools
import heapq

from sim import bataille as _bataille
from sim import champ as _champ
from sim import conseil as _conseil
import sim.constants as _constantes
from sim import famille as _famille
from sim import guerre as _guerre
from sim import jauges as _jauges
from sim import lois as _lois
from sim import siege as _siege
from sim.lieux import partager
from sim.model import _NoBadSpatialField
from sim.place import PAN
from sim.raisons import chaine, couples, en_conflit, index_des_maisons, tete_du_pays

RENCONTRE, EN_COURS, FINIE, DEROBEE = "rencontre", "en_cours", "finie", "derobee"
AUCUN_REFUGE = "l'ennemi vous serre : aucun refuge n'est à portée"
DANS_SES_MURS = "vos gens défendent leur ville : on ne se dérobe pas de ses murs"
# Le domaine des compétences du chef qui mène une bataille.
_DOMAINE = "guerre"
_BOURG = 0
# Deux armées arrêtées au point où elles se croisent le sont au bit près : la marge couvre la soustraction.
_TOLERANCE_KM = 1e-6
# Les batailles finies rejouées que garde un cache : une vue, pas un état du monde.
_REJOUEES_GARDEES = 4


@dataclass(frozen=True)
class CampEngage(_NoBadSpatialField):
    """Un camp d'un engagement. `engagees` : une `ArmeeEngagee` par armée de `armees` ; `composition` : par
    armée, par arme de `bataille.ARMES`, les `(cell_id, rang, hommes)` qui la composent.

    `chef` et `nom_du_chef` : qui commande, et le nom qu'il porte ce jour-là ; `presence` : le chef de la maison, à la tête
    d'une de ces armées ; `sort` : ce que la bataille a fait de lui (`famille_vie.TUE`, `BLESSE`) ou None."""

    role: str
    maison: str
    armees: tuple
    chef: str | None
    competence: float
    commande: str
    engagees: tuple
    composition: tuple
    presence: bool = False
    sort: str | None = None
    nom_du_chef: str | None = None

    def hommes_par_arme(self) -> dict:
        return {nom: sum(e.effectifs_par_arme[nom] for e in self.engagees) for nom in _bataille.ARMES}


@dataclass(frozen=True)
class Engagement(_NoBadSpatialField):
    """Deux camps au même lieu, de la rencontre à sa fin.

    `bataille` n'est là que tant que l'engagement est ouvert. `journal` : les ordres d'une bataille que le
    joueur a commandée, pour la rejouer ; None quand les capitaines l'ont menée seuls. `assaut` : la place telle qu'elle
    était quand on l'a assaillie (`siege.Assaillie`), None en rase campagne ; `dommages` : ce qu'elle y a perdu.
    """

    identifiant: int
    tick: int
    cell_id: int
    rang: int
    guerre: int
    etat: str
    camps: tuple
    refus_de_se_derober: str | None = None
    derobade: int | None = None
    issue: dict | None = None
    bilan: tuple | None = None
    vivres_kg: float = 0.0
    journal: tuple | None = None
    bataille: object = None
    assaut: object = None
    dommages: dict | None = None

    def en_document(self) -> dict:
        """L'engagement entier, pour `to_dict` : son résumé, sa composition, ses ordres et sa place."""
        document = resume(self) | {
            "composition": [[[[list(lieu) for lieu in arme] for arme in armee] for armee in camp.composition]
                            for camp in self.camps],
            "engagees": [[{"identifiant": e.identifiant, "effectifs_par_arme": dict(e.effectifs_par_arme),
                           "faim": e.faim, "fatigue": e.fatigue} for e in camp.engagees] for camp in self.camps],
        }
        if self.assaut is not None:
            document["place"] = self.assaut.en_document()
            document["courages"] = [[e.courage for e in camp.engagees] for camp in self.camps]
        if self.journal is not None:
            document["journal"] = [dict(ligne) for ligne in self.journal]
        if self.bataille is not None:
            document["pas"] = self.bataille.pas
            document["ordres"] = [dict(ligne) for ligne in self.bataille.ordres]
        return document


# --- Lire -------------------------------------------------------------------------

def engagement(monde, identifiant) -> Engagement | None:
    """L'engagement de ce numéro, ou None."""
    if isinstance(identifiant, bool) or not isinstance(identifiant, int):
        return None
    return next((e for e in getattr(monde, "batailles", ()) if e.identifiant == identifiant), None)


def batailles_qui_retiennent(monde) -> list:
    """Les engagements ouverts : tant qu'il y en a un, le service ne joue pas le jour suivant."""
    return [e for e in getattr(monde, "batailles", ()) if e.bataille is not None]


def en_bataille(monde, armee) -> bool:
    return any(armee in camp.armees for e in batailles_qui_retiennent(monde) for camp in e.camps)


def _chef_servi(camp) -> dict:
    return {"personnage": camp.chef, "nom": camp.nom_du_chef, "guerre": camp.competence, "presence": camp.presence, "sort": camp.sort}


def resume(engagement) -> dict:
    """L'engagement tel que `/guerres` le sert. `assaut` n'y est que devant une place : ses murs, ce que l'assaillant a
    bâti, et, l'assaut fini, les pans et les portes percés, les maisons brûlées et le grain emporté."""
    camps = []
    for numero, camp in enumerate(engagement.camps):
        par_arme = camp.hommes_par_arme()
        camps.append({"camp": numero, "role": camp.role, "maison": camp.maison, "armees": list(camp.armees),
                      "commande": camp.commande, "chef": _chef_servi(camp),
                      "hommes": sum(par_arme.values()), **par_arme,
                      "bilan": None if engagement.bilan is None else dict(engagement.bilan[numero])})
    document = {"identifiant": engagement.identifiant, "tick": engagement.tick,
                "date": _constantes.date_de_tick(engagement.tick), "cell_id": engagement.cell_id,
                "rang": engagement.rang, "guerre": engagement.guerre, "etat": engagement.etat,
                "retient": engagement.bataille is not None, "camps": camps, "derobade": engagement.derobade,
                "issue": None if engagement.issue is None else dict(engagement.issue),
                "vivres_kg": engagement.vivres_kg}
    if engagement.etat == RENCONTRE:
        document["se_derober"] = {"refus": engagement.refus_de_se_derober}
    if engagement.assaut is not None:
        moyens = engagement.assaut.moyens
        document["assaut"] = {
            "muree": engagement.assaut.entree.muree, "echelles": moyens.echelles, "beliers": moyens.beliers,
            "machines": len(moyens.machines),
            "breches": sum(genre == PAN and reste <= 0 for genre, _rang, reste in engagement.assaut.degats),
            "dommages": None if engagement.dommages is None else dict(engagement.dommages)}
    return document


def _armee(monde, identifiant):
    return next((a for a in monde.armees if a.identifiant == identifiant), None)


def _noter(monde, engagement):
    monde.batailles = [engagement if e.identifiant == engagement.identifiant else e for e in monde.batailles]


# --- Qui se rencontre ----------------------------------------------------------------

def ennemies(monde, armee, par_id) -> list:
    """Les armées qui ont des hommes et sont en guerre avec `armee` : celles qui l'arrêtent en chemin."""
    return [a for a in monde.armees if a.identifiant != armee.identifiant and a.hommes
            and _guerre.en_guerre(monde, armee.maison, a.maison, par_id=par_id)]


def arret_sur_l_arete(armee, vers, longueur, adverses, arrivees) -> float | None:
    """Le point du tronçon vers le bourg de `vers` où `armee` croise une ennemie qui vient en face, ou None.

    Une ennemie déjà sur l'arête l'arrête au point où elle est ; une ennemie arrivée ce jour par cette arête
    (`arrivees` : armée → cellule d'où elle vient) la retient à son départ. Qui ne fait que quitter le lieu
    d'une ennemie n'est pas arrêté.
    """
    if armee.rang != _BOURG or not armee.route or vers == armee.cell_id:
        return None
    points = []
    for autre in adverses:
        if autre.rang != _BOURG:
            continue
        if autre.cell_id == vers and autre.avance_km > 0 and autre.route and autre.route[0] == armee.cell_id:
            points.append(max(armee.avance_km, longueur - autre.avance_km))
        elif (autre.cell_id == armee.cell_id and not autre.avance_km and not armee.avance_km
                and arrivees.get(autre.identifiant) == vers):
            points.append(0.0)
    return min(points, default=None)


def _sur_une_arete(armee) -> bool:
    return armee.rang == _BOURG and armee.avance_km > 0 and bool(armee.route)


def _se_croisent(monde, a, b) -> bool:
    """Vrai si `a` et `b`, sur la même arête en sens contraire, sont allées l'une jusqu'à l'autre."""
    return (a.cell_id == b.route[0] and b.cell_id == a.route[0]
            and a.avance_km + b.avance_km >= _guerre.longueur_de_marche(monde, a.cell_id, b.cell_id) - _TOLERANCE_KM)


def _former_les_camps(armees, hostiles, se_joignent) -> tuple | None:
    """`(un camp, l'autre)` : le couple en guerre de plus petits identifiants, puis toute autre armée en guerre
    avec l'un et pas avec l'autre rejoint cet autre. `armees` sont triées par identifiant."""
    couple = next(((a, b) for i, a in enumerate(armees) for b in armees[i + 1:]
                   if hostiles(a, b) and se_joignent(a, b)), None)
    if couple is None:
        return None
    camps = ([couple[0]], [couple[1]])
    for autre in armees:
        if autre in couple:
            continue
        contre = [hostiles(autre, tete) for tete in couple]
        if contre[0] != contre[1]:
            adversaire = couple[0] if contre[0] else couple[1]
            if se_joignent(autre, adversaire):
                camps[1 if contre[0] else 0].append(autre)
    return tuple(sorted(camp, key=lambda a: a.identifiant) for camp in camps)


def _rencontres_du_jour(monde, par_id) -> list:
    """Les `(cell_id, rang, camps)` du jour, une seule rencontre par lieu : d'abord aux lieux, puis sur les
    arêtes, au bourg le plus proche du point de rencontre."""
    presentes = sorted((a for a in monde.armees if a.hommes), key=lambda a: a.identifiant)

    def hostiles(a, b):
        return _guerre.en_guerre(monde, a.maison, b.maison, par_id=par_id)

    lieux, aretes = {}, {}
    for armee in presentes:
        if not armee.avance_km:
            lieux.setdefault((armee.cell_id, armee.rang), []).append(armee)
        elif _sur_une_arete(armee):
            aretes.setdefault(tuple(sorted((armee.cell_id, armee.route[0]))), []).append(armee)
    rencontres, pris = [], set()
    for (cell_id, rang), sur_place in sorted(lieux.items()):
        camps = _former_les_camps(sur_place, hostiles, lambda a, b: True)
        if camps is not None:
            rencontres.append((cell_id, rang, camps))
            pris.add((cell_id, rang))
    for (bas, haut), sur_l_arete in sorted(aretes.items()):
        camps = _former_les_camps(sur_l_arete, hostiles, lambda a, b: _se_croisent(monde, a, b))
        if camps is None:
            continue
        longueur = _guerre.longueur_de_marche(monde, bas, haut)
        depuis_le_bas = [camp[0].avance_km if camp[0].cell_id == bas else longueur - camp[0].avance_km
                         for camp in camps]
        lieu = (bas if sum(depuis_le_bas) <= longueur else haut, _BOURG)
        if lieu not in pris:
            rencontres.append((*lieu, camps))
            pris.add(lieu)
    return rencontres


def _qui_parle(monde, camp) -> str:
    """La maison du joueur si une de ses armées y est, sinon celle de la plus grosse armée."""
    joueur = monde.maison_du_joueur
    if any(a.maison == joueur for a in camp):
        return joueur
    return _la_plus_grosse(camp).maison


def _la_plus_grosse(armees):
    return max(armees, key=lambda a: (a.hommes, -a.identifiant))


def _assaillant(monde, camps, cell_id, par_id, arrivees) -> int:
    """Le camp dont une armée est arrivée ou a été levée ce jour et pas l'autre ; sinon celui dont le pays ne
    tient pas le bourg ; sinon le premier."""
    venus = [any(a.identifiant in arrivees or a.debut == monde.ticks_ecoules for a in camp) for camp in camps]
    if venus[0] != venus[1]:
        return 0 if venus[0] else 1
    bourg = _guerre._bourg(monde.cells[cell_id])
    maitre = None if bourg is None else bourg.maitre
    tient = [maitre is not None and tete_du_pays(par_id, _qui_parle(monde, camp)) == tete_du_pays(par_id, maitre)
             for camp in camps]
    return 1 if tient[0] and not tient[1] else 0


def _faim(armee, regles, regles_guerre) -> float:
    """La part de ses rations de `jours_de_faim_pleine` jours que sa dette fait manquer à l'armée, 1 au plus."""
    pleine = (armee.hommes * regles_guerre.ration_kg_par_homme_par_jour
              * regles.rencontre["jours_de_faim_pleine"])
    return min(1.0, max(0.0, armee.dette_kg) / pleine)


@functools.lru_cache(maxsize=None)
def _regles_des_competences():
    """Les bornes des compétences (data/jauges.toml), lues une fois : les relire coûte plus que le reste d'une
    rencontre hors la bataille."""
    return _jauges.charger_regles()


def _competence(monde, maison, regles) -> float:
    """La compétence de guerre du chef de la maison, ou la moyenne s'il n'est pas connu."""
    competences = _jauges.competences(monde, maison, _regles_des_competences())
    return regles.troupes["competence_moyenne"] if competences is None else competences[_DOMAINE]


def _commandement(monde, maison, armees, regles) -> tuple:
    """`(compétence de guerre, qui commande, présent)` d'un camp de ces `armees` où `maison` parle : `present` quand son
    chef en mène une."""
    chef, famille = _famille.chef_de(monde, maison), _famille.famille_de(monde)
    present = chef is not None and any(famille.meneurs.get(a.identifiant) == chef.id for a in armees)
    return *qui_commande(monde, maison, present, regles), present


def qui_commande(monde, maison, present, regles) -> tuple:
    """`(compétence de guerre, qui commande)` des hommes d'une maison : son chef quand il est avec eux (`present`), et ce
    que sa présence ajoute ; sinon le meilleur de qui la gouverne et de son maréchal. Le métier que ses lois donnent à ses
    hommes s'y ajoute, quel que soit celui qui commande."""
    jauges = _regles_des_competences()
    if present:
        chef = _famille.chef_de(monde, maison)
        presence = _famille.regles_de_la_famille()["a_l_armee"]["presence"]
        competence, personnage = _famille.competences(chef, monde.ticks_ecoules, jauges)[_DOMAINE] + presence, chef.id
    else:
        lien = monde.chefs.get(maison)
        personnage = lien.get("personnage") if isinstance(lien, dict) else None
        competence = _competence(monde, maison, regles)
        for place, individu in _conseil.titulaires(monde, maison).items():
            if jauges.points[_famille.regles_de_la_famille()["conseil"][place]["reserve"]]["domaine"] != _DOMAINE:
                continue
            marechal = _famille.competences(individu, monde.ticks_ecoules, jauges)[_DOMAINE]
            if marechal > competence:
                competence, personnage = marechal, individu.id
    return min(jauges.competence_max, competence + _lois.metier(monde, maison)), personnage


def _engager(monde, armee, regles, regles_guerre, marcheuses):
    """`(ArmeeEngagee, composition)` de l'armée : ses hommes par arme d'après le relief de leurs lieux, sa faim
    et la fatigue de la marche du jour."""
    par_arme, lieux = _bataille.repartir_les_armes(armee.effectifs, lambda cid: monde.carte[cid]["relief"], regles)
    fatigue = regles.rencontre["fatigue_de_la_marche"] if armee.identifiant in marcheuses else 0.0
    engagee = _bataille.ArmeeEngagee(armee.identifiant, par_arme, _faim(armee, regles, regles_guerre), fatigue)
    return engagee, tuple(lieux[nom] for nom in _bataille.ARMES)


def _camp_engage(monde, camp, role, commande, regles, regles_guerre, marcheuses) -> CampEngage:
    maison = _qui_parle(monde, camp)
    competence, chef, presence = _commandement(monde, maison, camp, regles)
    engagees, composition = zip(*(_engager(monde, a, regles, regles_guerre, marcheuses) for a in camp))
    famille = _famille.famille_de(monde)
    commandant = None if famille is None else famille.personnes.get(chef)
    return CampEngage(role, maison, tuple(a.identifiant for a in camp), chef, competence, commande,
                      engagees, composition, presence, nom_du_chef=None if commandant is None else commandant.nom)


def _commande(monde, camp) -> str:
    """Qui mène ce camp : le joueur, s'il commande ses batailles et que sa maison y parle ; sinon le capitaine."""
    joueur = monde.maison_du_joueur
    return (_bataille.JOUEUR if monde.commande_ses_batailles and joueur is not None and _qui_parle(monde, camp) == joueur
            else _bataille.CAPITAINE)


def _guerre_entre(monde, par_id, une, autre) -> int:
    """Le numéro de la guerre qui oppose ces deux maisons, la plus ancienne s'il y en a plusieurs."""
    return min(g.identifiant for g in monde.guerres if en_conflit(
        couples((g,)), set(chaine(monde, par_id, une)), set(chaine(monde, par_id, autre))))


def chercher(monde, regles_guerre, par_id, arrivees, marcheuses) -> None:
    """Les rencontres du jour, après la marche. `arrivees` : armée → cellule d'où elle est arrivée ce jour ;
    `marcheuses` : les armées qui ont marché. Un monde sans carte n'a pas de champ : on ne s'y bat pas."""
    if not monde.carte:
        return
    rencontres = _rencontres_du_jour(monde, par_id)
    if not rencontres:
        return
    regles = _bataille.charger_regles()
    for cell_id, rang, camps in rencontres:
        premier = _assaillant(monde, camps, cell_id, par_id, arrivees)
        camps = (camps[premier], camps[1 - premier])
        commandes = [_commande(monde, camp) for camp in camps]
        oppose = _guerre_entre(monde, par_id, camps[0][0].maison, camps[1][0].maison)
        engages = tuple(_camp_engage(monde, camp, role, commande, regles, regles_guerre, marcheuses)
                        for camp, role, commande in zip(camps, _bataille.ROLES, commandes))
        nouveau = Engagement(len(monde.batailles), monde.ticks_ecoules, cell_id, rang, oppose, RENCONTRE, engages)
        monde.batailles = [*monde.batailles, nouveau]
        # L'assaillant d'abord : si les deux camps se dérobent, lui seul s'en va.
        derobe = next((n for n, camp in enumerate(engages) if camp.commande == _bataille.CAPITAINE
                       and not _livre(monde, nouveau, n, regles, par_id)), None)
        if derobe is not None:
            _derober(monde, nouveau, derobe, regles, par_id)
        elif _bataille.JOUEUR in commandes:
            numero = commandes.index(_bataille.JOUEUR)
            serre = None in _refuges(monde, nouveau, numero, par_id).values()
            _noter(monde, replace(nouveau, refus_de_se_derober=AUCUN_REFUGE if serre else None,
                                  bataille=_preparer(monde, nouveau, regles, True)))
        else:
            _terminer(monde, replace(nouveau, bataille=_preparer(monde, nouveau, regles, False)), regles, False)


# --- L'assaut ---------------------------------------------------------------------------

def donner_les_assauts(monde, regles_guerre, ordonnes) -> None:
    """Les assauts du jour, après les rencontres : un par place, pour les armées de `ordonnes` à qui rien ne l'interdit
    plus. Toutes celles qui assiègent la place avec elles y montent."""
    for identifiant in ordonnes:
        armee = _armee(monde, identifiant)
        if armee is not None and not en_bataille(monde, identifiant) and _siege.refus_de_l_assaut(monde, armee) is None:
            _assaillir(monde, armee, regles_guerre)


def assaillantes(monde, armee, par_id=None) -> list:
    """Les armées qui monteraient à l'assaut avec celle-ci : toutes celles qui assiègent la même place sans être en
    guerre avec elle."""
    par_id = index_des_maisons(monde) if par_id is None else par_id
    return [a for a in _siege.assiegeantes(monde, armee.siege) if not _guerre.en_guerre(monde, a.maison, armee.maison, par_id=par_id)]


def _assaillir(monde, armee, regles_guerre):
    """Ouvre l'assaut de la place que `armee` assiège : les habitants prennent les armes, et le combat se livre ou attend
    le joueur. Une place que personne ne peut garder tombe aussitôt."""
    cell_id, regles, par_id = armee.siege, _bataille.charger_regles(), index_des_maisons(monde)
    montent = assaillantes(monde, armee, par_id)
    assaut, garnison = _siege.photographier(monde, cell_id), _siege.lever_la_garnison(monde, cell_id)
    if garnison is None:
        _guerre.tomber(monde, armee)
        return
    assaillant = _camp_engage(monde, montent, _bataille.ROLES[0], _commande(monde, montent), regles, regles_guerre, ())
    engagee, composition = _siege.armer_la_garnison(monde, cell_id, garnison.identifiant, garnison.hommes)
    defenseur = replace(_camp_engage(monde, [garnison], _bataille.ROLES[1], _commande(monde, [garnison]), regles, regles_guerre, ()),
                        engagees=(engagee,), composition=(composition,))
    nouveau = Engagement(len(monde.batailles), monde.ticks_ecoules, cell_id, _BOURG,
                         _guerre_entre(monde, par_id, armee.maison, garnison.maison), RENCONTRE, (assaillant, defenseur), assaut=assaut)
    monde.batailles = [*monde.batailles, nouveau]
    if _bataille.JOUEUR in (assaillant.commande, defenseur.commande):
        _noter(monde, replace(nouveau, refus_de_se_derober=DANS_SES_MURS if defenseur.commande == _bataille.JOUEUR else None,
                              bataille=_preparer(monde, nouveau, regles, True)))
    else:
        _terminer(monde, replace(nouveau, bataille=_preparer(monde, nouveau, regles, False)), regles, False)


def _renoncer(monde, engagement):
    """L'assaillant ne monte pas : les habitants rendent leurs armes, et le siège continue."""
    (garnison,) = engagement.camps[1].armees
    _guerre._dissoudre(monde, _armee(monde, garnison))
    _noter(monde, replace(engagement, etat=DEROBEE, derobade=0, refus_de_se_derober=None, bataille=None))


def _finir_l_assaut(monde, engagement, bataille) -> tuple:
    """Congédie la garnison et rend la place au monde : `(kilos emportés, dommages)`. Le vainqueur la prend ; repoussé,
    l'assiégeant garde son siège."""
    (garnison,) = engagement.camps[1].armees
    _guerre._dissoudre(monde, _armee(monde, garnison))
    vivantes = [a for a in (_armee(monde, i) for i in engagement.camps[0].armees) if a.hommes]
    prise = vivantes and not bataille.issue["vainqueur"]
    dommages = _siege.rendre_la_place(monde, engagement, bataille.assaut, _la_plus_grosse(vivantes) if prise else None)
    for identifiant in engagement.camps[0].armees:
        if not _armee(monde, identifiant).hommes:
            _guerre._dissoudre(monde, _armee(monde, identifiant))
    return dommages["sac_kg"], dommages


# --- Livrer ou se dérober ---------------------------------------------------------------

def _compter(troupes, competence, regles) -> float:
    """La force de `troupes`, des `(hommes, faim, fatigue)`, sous un chef de cette compétence."""
    r = regles.rencontre
    hommes = sum(n * (1.0 - r["force_perdue_par_faim"] * faim) * (1.0 - r["force_perdue_par_fatigue"] * fatigue)
                 for n, faim, fatigue in troupes)
    return hommes * (1.0 + r["force_par_competence"] * (competence - regles.troupes["competence_moyenne"]))


def _force(camp, regles) -> float:
    """Ce que le capitaine compte d'un camp : ses hommes, moins la faim et la fatigue, plus ou moins son chef."""
    return _compter(((sum(e.effectifs_par_arme.values()), e.faim, e.fatigue) for e in camp.engagees),
                    camp.competence, regles)


def force_des_armees(monde, armees, regles, regles_guerre, marche=False) -> float:
    """La force que le capitaine compterait à ces armées réunies en un camp, telles qu'on les voit : leurs hommes
    et leur faim, la fatigue si elles ont marché (`marche`), et qui commanderait pour la maison qui parle pour elles."""
    fatigue = regles.rencontre["fatigue_de_la_marche"] if marche else 0.0
    return _compter(((a.hommes, _faim(a, regles, regles_guerre), fatigue) for a in armees),
                    _commandement(monde, _qui_parle(monde, armees), armees, regles)[0], regles)


def force_d_une_levee(monde, maison, hommes, regles, marche=False) -> float:
    """La même force pour les `hommes` que `maison` lèverait : sans faim, et sans son chef à leur tête."""
    fatigue = regles.rencontre["fatigue_de_la_marche"] if marche else 0.0
    return _compter(((hommes, 0.0, fatigue),), _commandement(monde, maison, (), regles)[0], regles)


def force_d_une_garnison(monde, maitre, hommes, faim, regles) -> float:
    """La même force pour les habitants qui gardent leur ville, affamés de `faim`, sous qui commande pour leur maître."""
    return _compter(((hommes, faim, 0.0),), _commandement(monde, maitre, (), regles)[0], regles)


def battue(monde, identifiant) -> bool:
    """Vrai si l'armée a perdu son dernier engagement clos en rase campagne : vaincue, ou dérobée. Un assaut repoussé
    laisse l'assiégeant devant la place : il n'est pas battu."""
    for engagement in reversed(getattr(monde, "batailles", ())):
        camp = next((n for n, c in enumerate(engagement.camps) if identifiant in c.armees), None)
        if camp is None or engagement.assaut is not None or engagement.etat not in (FINIE, DEROBEE):
            continue
        return camp == (engagement.derobade if engagement.etat == DEROBEE else 1 - engagement.issue["vainqueur"])
    return False


def _livre(monde, engagement, numero, regles, par_id) -> bool:
    """Le capitaine livre bataille s'il est assez fort, ou si une de ses armées n'a pas de refuge."""
    camp, adverse = engagement.camps[numero], engagement.camps[1 - numero]
    return (_force(camp, regles) >= regles.rencontre["rapport_pour_livrer"] * _force(adverse, regles)
            or None in _refuges(monde, engagement, numero, par_id).values())


def refuge(monde, armee, lieu, par_id) -> int | None:
    """La cellule du bourg le plus proche par les routes terrestres (égalités par `cell_id`) où `armee` peut se
    retirer, ou None : hors du `lieu` `(cell_id, rang)` de la rencontre, tenu par sa chaîne, son pays ou un pays
    qui fait la guerre à ses côtés, sans être en guerre avec elle, ni assiégé, ni occupé par une ennemie."""
    from sim.convois import _voisins_terrestres
    from sim.diplomatie import compagnons_d_armes
    siennes = set(chaine(monde, par_id, armee.maison))
    amis = {tete_du_pays(par_id, armee.maison)} | compagnons_d_armes(monde, siennes)
    fermees = _guerre.places_assiegees(monde) | {
        a.cell_id for a in ennemies(monde, armee, par_id) if a.rang == _BOURG and not a.avance_km}
    voisins = _voisins_terrestres(monde)
    dist, file = {armee.cell_id: 0.0}, [(0.0, armee.cell_id)]
    # Le parcours de `convois._plus_court`, arrêté au premier bourg qui convient.
    while file:
        cout, cid = heapq.heappop(file)
        if cout > dist[cid]:
            continue
        bourg = _guerre._bourg(monde.cells[cid])
        maitre = None if bourg is None else bourg.maitre
        if (maitre is not None and (cid, _BOURG) != lieu and cid not in fermees
                and (maitre in siennes or tete_du_pays(par_id, maitre) in amis)
                and not _guerre.en_guerre(monde, armee.maison, maitre, par_id=par_id)):
            return cid
        for voisin in voisins.get(cid, ()):
            nouveau = cout + _guerre.longueur_de_marche(monde, cid, voisin)
            if voisin not in dist or nouveau < dist[voisin]:
                dist[voisin] = nouveau
                heapq.heappush(file, (nouveau, voisin))
    return None


def _refuges(monde, engagement, numero, par_id) -> dict:
    """Armée du camp → la cellule de son refuge, ou None."""
    lieu = (engagement.cell_id, engagement.rang)
    return {a: refuge(monde, _armee(monde, a), lieu, par_id) for a in engagement.camps[numero].armees}


def _passer_les_vivres(monde, donneuses, preneuses, part) -> float:
    """Cette part des vivres des `donneuses` (tous ceux d'une armée sans hommes) à la plus grosse armée des
    `preneuses` ; rend les kilos passés, sans en créer ni en perdre."""
    preneuse = _la_plus_grosse([_armee(monde, a) for a in preneuses]).identifiant
    passes = 0.0
    for identifiant in donneuses:
        armee = _armee(monde, identifiant)
        garde = armee.vivres_kg * (1.0 - part) if armee.hommes else 0.0
        passes += armee.vivres_kg - garde
        _guerre._remplacer(monde, replace(armee, vivres_kg=garde))
    armee = _armee(monde, preneuse)
    _guerre._remplacer(monde, replace(armee, vivres_kg=armee.vivres_kg + passes))
    return passes


def _lever_les_sieges(monde, armees):
    for identifiant in armees:
        _guerre._remplacer(monde, replace(_armee(monde, identifiant), siege=None))


def _derober(monde, engagement, numero, regles, par_id):
    """Le camp s'en va sans combattre : sièges levés, une part de ses vivres laissée, en marche vers ses refuges
    dès le lendemain."""
    camp, autre = engagement.camps[numero], engagement.camps[1 - numero]
    refuges = _refuges(monde, engagement, numero, par_id)
    _lever_les_sieges(monde, camp.armees)
    passes = _passer_les_vivres(monde, camp.armees, autre.armees, regles.rencontre["vivres_laisses"])
    for identifiant in camp.armees:
        _guerre.marcher(monde, identifiant, refuges[identifiant], _BOURG)
    _guerre._clore_les_sieges_leves(monde)
    _noter(monde, replace(engagement, etat=DEROBEE, derobade=numero, vivres_kg=passes,
                          refus_de_se_derober=None, bataille=None))


# --- Après la bataille ------------------------------------------------------------------

def _repartir(hommes, capacites) -> list:
    return partager(hommes, capacites) if hommes else [0] * len(capacites)


def _rendre_les_hommes(monde, identifiant, composition, comptes):
    """Les morts de l'armée quittent le monde, ses blessés et ses fuyards rentrent dans leur lieu d'origine comme
    paysans, les restants restent ; par arme, à proportion, jamais plus que ce que chaque lieu a donné."""
    restent, rentrent, morts = {}, {}, 0
    for nom, lieux in zip(_bataille.ARMES, composition):
        if not lieux:
            continue
        sous_les_armes = [hommes for _cid, _rang, hommes in lieux]
        parts = {}
        for sort in ("morts", "blesses", "fuyards"):
            parts[sort] = _repartir(comptes[nom][sort], sous_les_armes)
            sous_les_armes = [avant - pris for avant, pris in zip(sous_les_armes, parts[sort])]
        morts += sum(parts["morts"])
        for (cid, rang, _), blesses, fuyards, reste in zip(lieux, parts["blesses"], parts["fuyards"],
                                                           sous_les_armes):
            rentrent[cid, rang] = rentrent.get((cid, rang), 0) + blesses + fuyards
            restent[cid, rang] = restent.get((cid, rang), 0) + reste
    for (cid, rang), hommes in sorted(rentrent.items()):
        if not hommes:
            continue
        cellule = monde.cells[cid]
        cellule.lieux[rang].population += hommes
        _guerre._changer_paysans(cellule, hommes)
        _guerre._compter_les_leves(monde, cid, rang, -hommes)
    monde.morts_des_armees += morts
    effectifs = tuple((cid, rang, hommes) for (cid, rang), hommes in sorted(restent.items()) if hommes)
    _guerre._remplacer(monde, replace(_armee(monde, identifiant), effectifs=effectifs))


def _chefs_a_la_bataille(monde, engagement, comptes) -> list:
    """`(camp, chef, part de ses hommes morts ou blessés)` de chaque armée engagée que son chef mène."""
    famille = _famille.famille_de(monde)
    if famille is None or not famille.meneurs:
        return []
    menes = []
    for numero, du_camp in enumerate(comptes):
        for armee in du_camp["armees"]:
            chef = famille.meneurs.get(armee["armee"])
            if chef is None:
                continue
            perdus = armee["morts"] + armee["blesses"]
            hommes = perdus + armee["fuyards"] + armee["restent"]
            menes.append((numero, chef, perdus / hommes if hommes else 0))
    return menes


def _terminer(monde, engagement, regles, commandee):
    """Joue ce qui reste de la bataille et la rend au monde : les hommes, puis ce que perd le vaincu (`_retirer`), ou la
    place après un assaut (`_finir_l_assaut`). `commandee` : le journal se garde.
    """
    bataille = _bataille.jouer(engagement.bataille)
    comptes = _bataille.bilan(bataille)["camps"]
    # Lu avant qu'une armée se disperse et que son chef la quitte.
    meneurs = _chefs_a_la_bataille(monde, engagement, comptes)
    for camp, du_camp in zip(engagement.camps, comptes):
        for identifiant, composition, armee in zip(camp.armees, camp.composition, du_camp["armees"]):
            _rendre_les_hommes(monde, identifiant, composition, armee["armes"])
    if engagement.assaut is None:
        passes, dommages = _retirer(monde, engagement, bataille.issue["vainqueur"], regles), None
    else:
        passes, dommages = _finir_l_assaut(monde, engagement, bataille)
    _guerre._clore_les_sieges_leves(monde)
    # Après que le champ est rendu au monde : une mort ouvre aussitôt la succession, qui peut partager des terres.
    from sim.famille_vie import a_la_bataille

    sorts = {chef: a_la_bataille(monde, chef, engagement.identifiant, numero != bataille.issue["vainqueur"], part,
                                 engagement.assaut is not None) for numero, chef, part in meneurs}
    camps = tuple(replace(c, sort=sorts.get(c.chef)) if c.presence else c for c in engagement.camps)
    bilan = tuple({sort: du_camp[sort] for sort in ("morts", "blesses", "fuyards", "restent")}
                  for du_camp in comptes)
    _noter(monde, replace(
        engagement, camps=camps, etat=FINIE, issue=dict(bataille.issue), bilan=bilan, vivres_kg=passes,
        refus_de_se_derober=None,
        journal=tuple(dict(ligne) for ligne in bataille.ordres) if commandee else None, bataille=None, dommages=dommages))


def _retirer(monde, engagement, vainqueur, regles) -> float:
    """Le vaincu lève ses sièges, laisse une part de ses vivres et marche vers ses refuges ; rend les kilos passés.

    Le vainqueur garde sa route, son siège et sa place sur une arête.
    """
    gagnantes, vaincues = engagement.camps[vainqueur].armees, engagement.camps[1 - vainqueur].armees
    _lever_les_sieges(monde, vaincues)
    passes = 0.0
    if any(_armee(monde, a).hommes for a in gagnantes):
        passes = _passer_les_vivres(monde, vaincues, gagnantes, regles.rencontre["vivres_perdus"])
    par_id = index_des_maisons(monde)
    for identifiant in vaincues:
        armee = _armee(monde, identifiant)
        cid = refuge(monde, armee, (engagement.cell_id, engagement.rang), par_id) if armee.hommes else None
        if cid is None:
            _guerre._dissoudre(monde, armee)
        else:
            _guerre.marcher(monde, identifiant, cid, _BOURG)
    for identifiant in gagnantes:
        if not _armee(monde, identifiant).hommes:
            _guerre._dissoudre(monde, _armee(monde, identifiant))
    return passes


# --- La bataille du joueur --------------------------------------------------------------
#
# Chaque geste vise un engagement ouvert que l'appelant a vérifié (`sim.intentions`).

def _preparer(monde, engagement, regles, suivie):
    """La bataille au pas 0, de l'entrée gardée par l'engagement : la même à chaque appel."""
    cid, rang, assaut = engagement.cell_id, engagement.rang, engagement.assaut
    date = _constantes.date_de_tick(engagement.tick)
    champ = (_champ.champ_du_lieu(monde.carte[cid], cid, rang, date["jour_de_l_annee"], regles.champ) if assaut is None
             else _siege.champ_de_l_assaut(monde, assaut, date["jour_de_l_annee"], regles))
    contexte = {"identifiant": engagement.identifiant, "tick": engagement.tick, "date": date, "cell_id": cid,
                "rang": rang, "guerre": engagement.guerre, "etat": engagement.etat,
                "chef": tuple(camp.chef for camp in engagement.camps)}
    moyens = (None if assaut is None else assaut.moyens, None)
    camps = tuple(_bataille.Camp(c.maison, c.role, c.competence, c.engagees, c.commande, m) for c, m in zip(engagement.camps, moyens))
    graine = f"{monde.graine}:{engagement.tick}:{engagement.identifiant}"
    return _bataille.preparer(contexte, camps, champ, graine, regles, suivie)


def livrer(monde, engagement):
    engagement.bataille.contexte["etat"] = EN_COURS
    _noter(monde, replace(engagement, etat=EN_COURS, refus_de_se_derober=None))


def se_derober(monde, engagement, camp) -> str | None:
    """Le camp `camp` s'en va ; rend le refus, sans rien écrire, si une de ses armées n'a pas de refuge. Devant une place,
    l'assaillant renonce à l'assaut ; ses défenseurs ne la quittent pas."""
    if engagement.assaut is not None:
        if camp:
            return DANS_SES_MURS
        _renoncer(monde, engagement)
        return None
    par_id = index_des_maisons(monde)
    if None in _refuges(monde, engagement, camp, par_id).values():
        return AUCUN_REFUGE
    _derober(monde, engagement, camp, _bataille.charger_regles(), par_id)
    return None


def confier(monde, engagement, camp, confiee):
    """Remet le camp à son capitaine, ou le reprend.

    Confié, toutes ses troupes l'écoutent de nouveau, et les ordres du joueur qu'aucun pas n'a encore joués
    s'oublient.
    """
    commande = _bataille.CAPITAINE if confiee else _bataille.JOUEUR

    def change(camps):
        return tuple(replace(c, commande=commande) if n == camp else c for n, c in enumerate(camps))

    bataille = engagement.bataille
    bataille.camps = change(bataille.camps)
    if confiee:
        for troupe in bataille.camp_de(camp):
            troupe.du_joueur = False
        bataille.ordres[bataille.lus:] = [ligne for ligne in bataille.ordres[bataille.lus:]
                                          if ligne["camp"] != camp or ligne["de"] != _bataille.JOUEUR]
    _noter(monde, replace(engagement, camps=change(engagement.camps)))


def avancer(monde, identifiant, pas) -> dict:
    """Joue au plus `pas` pas de la bataille en cours, la rend au monde si elle finit, et sert son document
    depuis le pas d'avant."""
    ouvert = engagement(monde, identifiant)
    bataille = ouvert.bataille
    depuis = bataille.pas
    _bataille.jouer(bataille, pas)
    document = _bataille.document_de_la_bataille(bataille, depuis)
    if bataille.issue is not None:
        _terminer(monde, ouvert, bataille.regles, True)
    return _dire_les_chefs(document, engagement(monde, identifiant))


def conclure(monde) -> None:
    """Au moteur nu, le capitaine tranche et finit toute bataille ouverte : un tick ne l'attend pas."""
    for ouvert in batailles_qui_retiennent(monde):
        regles = ouvert.bataille.regles
        for numero, camp in enumerate(ouvert.camps):
            if camp.commande == _bataille.JOUEUR:
                confier(monde, engagement(monde, ouvert.identifiant), numero, True)
        ouvert = engagement(monde, ouvert.identifiant)
        par_id = index_des_maisons(monde)
        derobe = None if ouvert.etat != RENCONTRE or ouvert.assaut is not None else next(
            (n for n in range(len(ouvert.camps)) if not _livre(monde, ouvert, n, regles, par_id)), None)
        if derobe is None:
            _terminer(monde, ouvert, regles, True)
        else:
            _derober(monde, ouvert, derobe, regles, par_id)


def _dire_les_chefs(document, engagement) -> dict:
    """Le document d'une bataille, chaque camp disant de son chef ce que `resume` en dit."""
    for camp, servi in zip(engagement.camps, document["camps"]):
        servi["chef"] = _chef_servi(camp)
    return document


def document_de(monde, identifiant, depuis=0, cache=None) -> dict | None:
    """Le document entier d'une bataille livrée, ouverte ou finie, ou le pas 0 d'une rencontre ; None pour un
    numéro inconnu ou une dérobade, qui n'a pas eu de champ.

    Une bataille finie se rejoue, suivie, de son entrée. `cache` : un dictionnaire de l'appelant qui garde les
    dernières rejouées ; il n'est pas de l'état du monde.
    """
    trouve = engagement(monde, identifiant)
    if trouve is None or trouve.etat == DEROBEE:
        return None
    bataille = trouve.bataille
    if bataille is None:
        garde = None if cache is None else cache.get(identifiant)
        if garde is None or garde[0] is not trouve:
            bataille = _preparer(monde, trouve, _bataille.charger_regles(), True)
            if trouve.journal is not None:
                bataille.rejeu = True
                bataille.ordres = [dict(ligne) for ligne in trouve.journal]
            garde = (trouve, _bataille.jouer(bataille))
            if cache is not None:
                if len(cache) >= _REJOUEES_GARDEES:
                    del cache[next(iter(cache))]
                cache[identifiant] = garde
        bataille = garde[1]
    return _dire_les_chefs(_bataille.document_de_la_bataille(bataille, depuis), trouve)
