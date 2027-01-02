"""Le siège dans le monde (`sim/siege.py`, `data/siege.toml`) : ce que l'assiégeant bâtit devant les murs, l'assaut qu'il
donne, ce que la ville en garde, et ses murs relevés.

- Devant les murs : échelles, bélier, machines, chacun avec son bois et ses journées ; les machines ouvrent la brèche.
- L'assaut : ordonné par une intention, refusé avec sa raison, livré par le moteur des batailles, rendu au monde.
- Après : la brèche et les maisons brûlées restent, se voient dans la cité et se réparent.
- Le joueur retient le jour ; l'IA assaille par le même geste, quand son capitaine y croit.

Milan prend les armes contre la Savoie pour assiéger Chambéry, la ville dessinée ; elle est en guerre avec Florence dès
1400. Un jour est un vrai jour du monde.
"""
import copy
import json
import math
import random
import statistics
import time
import tomllib
from dataclasses import replace

import pytest

import sim.constants as c
from sim import bataille as B, cite as C, engine, guerre as G, ia, modificateurs as M, rencontres as R, siege as S, ville1400 as _ville1400
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.model import lire_stock_marchandise
from sim.place import PAN, PORTE, dresser
from sim.siege import Travaux
from sim.tests.assauts_a_la_main import cote, prises, ville
from sim.tests.test_guerre import _lire_armee, _maison_ia
from sim.tests.test_rencontres import (BELLIGERANTS, CAPITALE_DE_FLORENCE as FLORENCE, MILAN, NOURRITURE, _armee, _comptes, _geste,
                                       _lever, _par_lieu, _refus)
from sim.world import World

CHAMBERY, SAVOIE, ZAB, EMIR = 10433, "grande-12", 10103, "seigneurie-6"
# Une institution que l'IA ne mène pas.
ASSIEGEANT = BELLIGERANTS[0]
VIVRES = 2e6
REGLES = S.charger_regles()
LES_MAINS_VIDES = "vos hommes n'ont encore ni échelle ni bélier, et le mur est entier"


# --- Monter un siège -----------------------------------------------------------------------

@pytest.fixture(scope="module")
def depart():
    monde = World.charger(rng_seed=0)
    monde.guerres = [*monde.guerres, G.Guerre(90, MILAN, SAVOIE, 0)]
    for maison in (MILAN, SAVOIE):
        monde.greniers[maison][NOURRITURE] = 1e7
    return monde


def _jour(monde, jours=1):
    for _ in range(jours):
        engine.tick(monde, random.Random(monde.ticks_ecoules), monde.ticks_ecoules)


def _assieger(depart, hommes, jours=0, place=CHAMBERY):
    """Tant d'hommes de Milan devant la place depuis tant de jours : le monde et leur armée."""
    monde = copy.deepcopy(depart)
    armee = _lever(monde, MILAN, hommes, (place, 0), VIVRES)
    _geste(monde, "assieger", armee=armee)
    _jour(monde, jours)
    return monde, armee


@pytest.fixture(scope="module")
def murs_battus(depart):
    """2 500 hommes devant Chambéry depuis 25 jours : leurs machines ont ouvert deux brèches."""
    return _assieger(depart, 2500, 25)


@pytest.fixture(scope="module")
def repoussee(depart):
    """1 100 hommes montent à l'assaut par une brèche, brûlent des maisons et sont repoussés : le monde du lendemain."""
    monde, armee = _assieger(depart, 1100, 30)
    _geste(monde, "donner_l_assaut", armee=armee)
    _jour(monde)
    assert monde.batailles[-1].issue["vainqueur"] == 1
    return monde, armee


def _ordonner(monde, *armees):
    """L'assaut de ces armées, déposé et appliqué : la guerre du jour (`guerre.avancer`) le trouve ordonné."""
    for armee in armees:
        _geste(monde, "donner_l_assaut", armee=armee).appliquer(monde)
    monde.intentions_en_attente.clear()


def _etapes(monde, forteresse=1, enceinte=1):
    """Chambéry à cette étape de son château et de ses murs."""
    cite = monde.cites.get(CHAMBERY, C.Cite())
    monde.cites = {**monde.cites, CHAMBERY: replace(cite, forteresse=forteresse, enceinte=enceinte)}


def _travaux(monde, place=CHAMBERY):
    return monde.sieges[place].travaux


def _donner_ses_travaux(monde, travaux, place=CHAMBERY):
    monde.sieges[place] = replace(monde.sieges[place], travaux=travaux)


def _restes(monde, place=CHAMBERY):
    """(genre, rang) → ce qu'il en reste, de ce qui est abîmé."""
    return {(genre, rang): reste for genre, rang, reste in S.degats_de(monde, place, dresser(S.entree_de(monde, place)))}


def _bourg(monde, place=CHAMBERY):
    return monde.cells[place].lieux[0]


def _avis(monde, armee):
    return S.avis(monde, _armee(monde, armee))


# --- Devant les murs ----------------------------------------------------------------------

@pytest.mark.parametrize("hommes", [600, 2500])
def test_l_assiegeant_batit_ses_echelles_son_belier_puis_ses_machines(depart, hommes):
    monde, _a = _assieger(depart, hommes)
    r, prix = REGLES.travaux, REGLES.ouvrages
    voulus = {"echelles": hommes // r["hommes_par_echelle"], "beliers": max(1, hommes // r["hommes_par_belier"]),
              "machines": min(r["machines_au_plus"], max(1, hommes // r["hommes_par_machine"]))}
    bras = min(r["bras_au_plus"], math.ceil(hommes * r["part_des_hommes"]))
    _jour(monde)
    # Le jour où le camp se pose, on ne bâtit rien.
    assert _travaux(monde) is None
    promesses, faits, jour = [], dict.fromkeys(voulus, 0), 0
    while faits != voulus:
        jour, prevu = jour + 1, S.document_du_siege(monde, monde.sieges[CHAMBERY])["travaux"]
        assert prevu["bras"] == bras and prevu["jours_restants"] >= 1 and jour < 60
        promesses.append((jour - 1 + prevu["jours_restants"], f"{prevu['ouvrage']}s", faits[f"{prevu['ouvrage']}s"]))
        _jour(monde)
        travaux = _travaux(monde)
        faits = {nom: getattr(travaux, nom) for nom in voulus}
        # Ce qu'on a promis pour ce jour est là, et rien de ce qui est promis pour plus tard.
        assert all((faits[nom] > avant) == (quand <= jour) for quand, nom, avant in promesses)
        assert not travaux.beliers or travaux.echelles == voulus["echelles"]
        assert not travaux.machines or travaux.beliers == voulus["beliers"]
        assert travaux.bois_kg == sum(faits[f"{o}s"] * prix[o]["bois_kg"] for o in S.OUVRAGES)
        donnees = sum(faits[f"{o}s"] * prix[o]["journees"] for o in S.OUVRAGES) + travaux.faites
        assert donnees == jour * bras or faits == voulus and donnees <= jour * bras
    fini = _travaux(monde)
    _jour(monde)
    assert fini.faites == 0 and replace(_travaux(monde), x_m=None, y_m=None) == replace(fini, x_m=None, y_m=None)
    assert S.document_du_siege(monde, monde.sieges[CHAMBERY])["travaux"]["ouvrage"] is None


def test_le_bois_du_siege_sort_de_la_futaie_de_chambery_et_s_y_arrete(depart):
    monde, _a = _assieger(depart, 2500, 1)
    regles = C.charger_regles()
    def sur_pied():
        return C.bois_sur_pied_kg(regles, C.lire_cite(monde, CHAMBERY))
    avant = sur_pied()
    S.travailler(monde)
    coupe = _travaux(monde).bois_kg
    assert coupe > 0 and avant - sur_pied() == pytest.approx(coupe, abs=1e-6)
    # Il ne reste sur pied que le bois de trois échelles et demie : on en dresse trois, et l'on attend.
    prix, faites = REGLES.ouvrages["echelle"]["bois_kg"], _travaux(monde).echelles
    cite = monde.cites[CHAMBERY]
    monde.cites = {**monde.cites, CHAMBERY: replace(cite, bois_coupe_kg=cite.bois_coupe_kg + sur_pied() - 3.5 * prix)}
    for _ in range(3):
        S.travailler(monde)
    assert _travaux(monde).echelles == faites + 3 and sur_pied() == pytest.approx(prix / 2, abs=1e-6)


def test_devant_une_ville_ouverte_on_ne_batit_rien_et_l_on_entre(depart):
    muree = REGLES.place["habitants_d_une_ville_muree"]
    habitants, place = max((_bourg(depart, cid).population, cid) for cid, cellule in depart.cells.items()
                           if any(l.rang == 0 and l.maitre is not None for l in cellule.lieux) and _bourg(depart, cid).population < muree)
    monde = copy.deepcopy(depart)
    monde.guerres = [*monde.guerres, G.Guerre(91, MILAN, _bourg(monde, place).maitre, 0)]
    assert not S.entree_de(monde, place).muree
    monde, armee = _assieger(monde, 800, 4, place)
    assert _travaux(monde, place) is None and _avis(monde, armee)["pret"]
    servi = S.document_du_siege(monde, monde.sieges[place])
    assert (servi["muree"], servi["murs_m"], servi["travaux"]["ouvrage"], servi["travaux"]["bras"]) == (False, 0, None, 0)
    _geste(monde, "donner_l_assaut", armee=armee)
    _jour(monde)
    assert _bourg(monde, place).maitre == MILAN and habitants > 0
    # Contre-épreuve : la même ville, murée, demande des échelles.
    fermee = copy.deepcopy(depart)
    fermee.guerres = [*fermee.guerres, G.Guerre(91, MILAN, _bourg(fermee, place).maitre, 0)]
    fermee.populations_bourg_amorcage[place] = muree
    fermee, _a = _assieger(fermee, 800, 2, place)
    assert _travaux(fermee, place).echelles > 0


def test_les_machines_battent_un_pan_jusqu_a_la_breche_puis_le_suivant(depart):
    monde, _a = _assieger(depart, 2500, 1)
    machines = 2
    _donner_ses_travaux(monde, Travaux(125, 1, machines))
    place = dresser(S.entree_de(monde, CHAMBERY))
    par_jour = machines * REGLES.travaux["tirs_par_jour"] * B.charger_regles().assaut["machine_use"]
    battus, percees = [], REGLES.travaux["breches_au_plus"]
    for _ in range(math.ceil(1 / par_jour) * percees + 2):
        avant = _restes(monde)
        _jour(monde)
        apres = _restes(monde)
        baisses = {cle: avant.get(cle, 1.0) - reste for cle, reste in apres.items() if reste != avant.get(cle, 1.0)}
        if len([reste for reste in avant.values() if reste <= 0]) == percees:
            assert baisses == {}
            continue
        ((cle, baisse),) = baisses.items()
        assert cle[0] == PAN and baisse == pytest.approx(min(avant.get(cle, 1.0), par_jour))
        assert (_travaux(monde).x_m, _travaux(monde).y_m) == place.pans[cle[1]].milieu
        battus.append(cle[1])
    ouverts = list(dict.fromkeys(battus))
    assert sorted(_restes(monde).items()) == [((PAN, rang), 0.0) for rang in sorted(ouverts)] and len(ouverts) == percees
    # Le premier est celui devant lequel l'assaut se rangerait ; le suivant, son plus proche voisin.
    monde.sieges[CHAMBERY] = replace(monde.sieges[CHAMBERY], travaux=None)
    intacte = S.photographier(monde, CHAMBERY)
    champ = S.champ_de_l_assaut(monde, replace(intacte, degats=()), 1, B.charger_regles())
    from sim.assaut import cote_a_assaillir
    premier = cote_a_assaillir(place, champ, [1.0] * len(place.pans), [1.0] * len(place.portes), B.charger_regles().assaut)
    loin = {p.rang: math.dist(p.milieu, place.pans[premier].milieu) for p in place.pans if p.rang != premier}
    assert ouverts == [premier, min(loin, key=loin.get)]
    assert S.document_du_siege(monde, monde.sieges[CHAMBERY])["breches"] == percees


def test_la_cite_dit_qui_campe_devant_ses_murs_et_de_quel_cote(depart, murs_battus):
    def servi(monde):
        return C.document_de_la_cite(monde, CHAMBERY)["siege"]
    assert servi(depart) is None
    monde, _a = _assieger(depart, 2500, 2)
    place, batis = dresser(S.entree_de(monde, CHAMBERY)), _travaux(monde)
    camp = servi(monde)["camp"]
    garnison = S.document_du_siege(monde, monde.sieges[CHAMBERY])["garnison"]
    assert servi(monde) == {"maison": MILAN, "hommes": 2500, "garnison": garnison, "jours": 2, "camp": camp, "cote": camp, "battu": None,
                            "echelles": batis.echelles, "beliers": batis.beliers, "machines": 0} and batis.echelles > 0 < garnison
    # Ses machines dressées, on voit quel pan elles battent ; tombé, elles n'en battent plus aucun jusqu'au lendemain.
    _donner_ses_travaux(monde, Travaux(125, 1, 2))
    _jour(monde)
    (((_genre, battu), reste),) = _restes(monde).items()
    assert 0 < reste < 1 and (servi(monde)["battu"], servi(monde)["machines"]) == (battu, 2)
    S.noter_les_degats(monde, CHAMBERY, place, ((PAN, battu, 0.0),))
    assert servi(monde)["battu"] is None and servi(murs_battus[0])["battu"] is None
    # L'assaut suit les murs, une brèche à l'opposé l'y mène ; le camp reste où il est.
    loin = max((p for p in place.pans if p.abordable), key=lambda p: math.dist(p.milieu, place.pans[battu].milieu)).rang
    monde.degats = {}
    S.noter_les_degats(monde, CHAMBERY, place, ((PAN, loin, 0.0),))
    assert servi(monde)["cote"] != camp == servi(monde)["camp"]
    # Une seconde armée qui se joint au siège se compte avec la première.
    renfort = _lever(monde, MILAN, 700, (CHAMBERY, 0), VIVRES)
    _geste(monde, "assieger", armee=renfort)
    _jour(monde)
    assert servi(monde)["hommes"] == sum(a.hommes for a in monde.armees if a.siege == CHAMBERY) > 3000


# --- L'ordre et ses refus ------------------------------------------------------------------

def test_chaque_refus_de_l_assaut_dit_sa_raison(depart):
    monde, armee = _assieger(depart, 1500)
    au_repos = _lever(monde, MILAN, 300, (FLORENCE, 0))
    def refus(numero=armee):
        dit = _refus(monde, "donner_l_assaut", armee=numero)
        assert monde.assauts_ordonnes == [] and dit == S.refus_de_l_assaut(monde, _armee(monde, numero))
        # Ce que l'écran affiche d'avance est ce que le dépôt répond.
        assert next(o for o in G.devis_des_ordres(monde, MILAN)["armees"] if o["identifiant"] == numero)["assaut"]["refus"] == dit
        return dit
    assert refus(au_repos) == refus() == "l'armée n'assiège aucune place"
    _jour(monde)
    pose = monde.sieges[CHAMBERY]
    monde.sieges[CHAMBERY] = replace(pose, debut=monde.ticks_ecoules)
    assert refus() == "le siège se pose à peine : l'assaut se donne à partir de demain"
    monde.sieges[CHAMBERY] = pose
    assert refus() == LES_MAINS_VIDES
    # Une brèche ouvre la ville sans une échelle ; un pan entamé, non.
    place = dresser(S.entree_de(monde, CHAMBERY))
    entame = copy.deepcopy(monde)
    S.noter_les_degats(entame, CHAMBERY, place, ((PAN, 4, 0.1),))
    assert S.refus_de_l_assaut(entame, _armee(entame, armee)) == LES_MAINS_VIDES
    S.noter_les_degats(entame, CHAMBERY, place, ((PAN, 4, 0.0),))
    assert S.refus_de_l_assaut(entame, _armee(entame, armee)) is None
    repos = REGLES.assaut["repos_jours"]
    for jours in range(repos, 0, -1):
        _donner_ses_travaux(monde, Travaux(75, 1, dernier_assaut=monde.ticks_ecoules - (repos - jours)))
        assert refus() == f"vos hommes se relèvent du dernier assaut : encore {jours} jour{'s' if jours > 1 else ''}"
    _donner_ses_travaux(monde, Travaux(75, 1, dernier_assaut=monde.ticks_ecoules - repos))
    assert _geste(monde, "donner_l_assaut", armee=armee).armee == armee
    with pytest.raises(IntentionRefusee):
        recevoir_intention(monde, {"type": "donner_l_assaut", "maison": SAVOIE, "armee": armee})


def test_un_assaut_ordonne_que_rien_ne_permet_plus_ne_se_donne_pas(depart):
    monde, armee = _assieger(depart, 1500, 1)
    _donner_ses_travaux(monde, Travaux(75, 1))
    _geste(monde, "donner_l_assaut", armee=armee)
    _geste(monde, "marcher", armee=armee, cell=FLORENCE, rang=0)
    _jour(monde)
    assert monde.batailles == [] and monde.assauts_ordonnes == []


# --- La ville emportée, l'assaut repoussé -----------------------------------------------------

def _kilos(monde):
    """Tout le grain du monde : les greniers, les armées, ce qu'elles ont mangé, chaque lieu, et ce que le feu a pris."""
    feux = monde.quartiers[CHAMBERY].incendies if CHAMBERY in monde.quartiers else ()
    return math.fsum([_comptes(monde)[1], *(feu.grain_kg for feu in feux),
                      *(lire_stock_marchandise(lieu, NOURRITURE) for cellule in monde.cells.values() for lieu in cellule.lieux)])


def _verifier_les_gens(avant, apres):
    """Chaque lieu ne perd que ses morts : ceux de la garnison au bourg, ceux de l'armée là où elle a été levée. Les
    fuyards d'un siège fini rentrent."""
    (habitants, armes), (habitants_apres, armes_apres) = _par_lieu(avant), _par_lieu(apres)
    manques = {lieu: habitants[lieu] + armes[lieu] - habitants_apres[lieu] - armes_apres[lieu] for lieu in habitants}
    if CHAMBERY not in apres.sieges:
        # Le siège fini, neuf fuyards sur dix ont quitté leur refuge pour leur bourg.
        rentres = {(cid, rang): math.floor(n * G.charger_regles().retour_des_fuyards)
                   for cid, rang, n in avant.sieges[CHAMBERY].refuges}
        assert sum(rentres.values()) > 0
        for lieu, n in rentres.items():
            manques[lieu] -= n
        manques[CHAMBERY, 0] += sum(rentres.values())
    dehors, dedans = (camp["bilan"]["morts"] for camp in R.resume(apres.batailles[-1])["camps"])
    assert manques.pop((CHAMBERY, 0)) == dedans > 0
    assert sum(manques.values()) == dehors > 0 and all(0 <= manque <= armes[lieu] for lieu, manque in manques.items())
    assert apres.morts_des_armees - avant.morts_des_armees == dehors + dedans
    # Un fuyard qui change de terre y change de métier : le compte se fait sur tous les habitants.
    gens = [sum(cellule.population for cellule in monde.cells.values()) + sum(a.hommes for a in monde.armees)
            + monde.morts_des_armees for monde in (avant, apres)]
    assert gens[0] == gens[1]
    for cellule in apres.cells.values():
        assert cellule.population == sum(l.population for l in cellule.lieux)
    assert not any(a.maison == SAVOIE for a in apres.armees)


def test_la_ville_emportee_change_de_maitre_et_chacun_est_compte(murs_battus):
    monde, armee = copy.deepcopy(murs_battus)
    _ordonner(monde, armee)
    avant = copy.deepcopy(monde)
    G.avancer(monde)
    engagement = monde.batailles[-1]
    assert engagement.issue["vainqueur"] == 0 and engagement.etat == R.FINIE
    assert [(camp.maison, camp.role) for camp in engagement.camps] == [(MILAN, B.ROLES[0]), (SAVOIE, B.ROLES[1])]
    assert _bourg(monde).maitre == MILAN and CHAMBERY not in monde.sieges and _armee(monde, armee).siege is None
    assert (monde.prises[-1]["cell_id"], monde.prises[-1]["de"], monde.prises[-1]["a"]) == (CHAMBERY, SAVOIE, MILAN)
    _verifier_les_gens(avant, monde)
    # Le sac : une part du grain du bourg, qui passe dans les chariots de l'armée.
    reste, part, sac = lire_stock_marchandise(_bourg(monde), NOURRITURE), REGLES.assaut["part_du_sac"], engagement.dommages["sac_kg"]
    assert sac == pytest.approx((reste + sac) * part) and sac > 0
    assert _kilos(monde) == pytest.approx(_kilos(avant), abs=1e-3)
    assert _armee(monde, armee).vivres_kg == pytest.approx(
        _armee(avant, armee).vivres_kg + sac - monde.mange_par_les_armees_kg + avant.mange_par_les_armees_kg, abs=1e-3)
    # Ce que le bilan dit brûlé l'est dans la ville.
    neuves = len(C.lire_cite(monde, CHAMBERY).cite.ruines) - len(C.lire_cite(avant, CHAMBERY).cite.ruines)
    assert neuves == engagement.dommages["brulees"] > 0


def test_un_assaut_repousse_laisse_le_siege_ses_morts_et_son_repos(depart):
    monde, armee = _assieger(depart, 1500, 1)
    _donner_ses_travaux(monde, Travaux(75, 1, faites=40.0, bois_kg=8000.0))
    debut = monde.sieges[CHAMBERY].debut
    _ordonner(monde, armee)
    avant = copy.deepcopy(monde)
    G.avancer(monde)
    engagement = monde.batailles[-1]
    assert engagement.issue["vainqueur"] == 1 and engagement.dommages["sac_kg"] == 0
    assert _bourg(monde).maitre == SAVOIE and _armee(monde, armee).siege == CHAMBERY and monde.sieges[CHAMBERY].debut == debut
    _verifier_les_gens(avant, monde)
    assert _kilos(monde) == pytest.approx(_kilos(avant), abs=1e-3)
    # Les échelles dressées sont perdues, et l'armée se repose ; le lendemain, elle recommence à bâtir.
    travaux = _travaux(monde)
    assert travaux.echelles < 75 and travaux.dernier_assaut == monde.ticks_ecoules
    monde.ticks_ecoules += 1
    assert "se relèvent" in _refus(monde, "donner_l_assaut", armee=armee)


@pytest.mark.parametrize("hommes, travaux, vainqueur", [(1500, Travaux(75, 1), 1), (4000, Travaux(0, 2), 0)])
def test_la_porte_que_le_belier_a_frappee_l_est_encore_le_lendemain(depart, hommes, travaux, vainqueur):
    """Une porte entamée par un assaut repoussé, une autre brisée par celui qui prend la ville : le monde les garde telles."""
    monde, armee = _assieger(depart, hommes, 1)
    _donner_ses_travaux(monde, travaux)
    assert _restes(monde) == {}
    _geste(monde, "donner_l_assaut", armee=armee)
    _jour(monde)
    engagement = monde.batailles[-1]
    fini = R.document_de(monde, engagement.identifiant)["deroulement"][-1]["place"]["degats"]
    ((genre, rang, reste),) = fini
    assert genre == PORTE and engagement.issue["vainqueur"] == vainqueur
    assert (reste == 0) == (not vainqueur) and reste < 1 and engagement.dommages["portes"] == (0 if vainqueur else 1)
    assert _restes(monde) == {(PORTE, rang): pytest.approx(reste)}
    (servi,) = C.document_de_la_cite(monde, CHAMBERY)["degats"]
    porte = dresser(S.entree_de(monde, CHAMBERY)).portes[rang]
    assert (servi["nom"], servi["x_m"], servi["y_m"], servi["reste"]) == (porte.nom, porte.x, porte.y, pytest.approx(reste))


def test_la_garnison_est_du_bourg_moins_hardie_qu_une_armee_et_suit_sa_levee(depart):
    monde, regles = copy.deepcopy(depart), REGLES.garnison
    ordinaire, leve = S.garnison(monde, CHAMBERY), M.facteur(monde, G.GRANDEUR_LEVEE, CHAMBERY, 0)
    assert ordinaire == math.floor(regles["part_des_habitants"] * leve * _bourg(monde).population) > 0
    engagee, composition = S.armer_la_garnison(monde, CHAMBERY, 7, ordinaire)
    par_arme = engagee.effectifs_par_arme
    assert engagee.courage == regles["courage"] < 1 and engagee.fatigue == engagee.faim == 0
    assert par_arme[B.ARMES[B.TIREURS]] == math.floor(ordinaire * regles["part_des_tireurs"]) and sum(par_arme.values()) == ordinaire
    assert [origine for origine in composition if origine] == [((CHAMBERY, 0, n),) for n in par_arme.values() if n]
    # Ce qui rend une ville plus prompte à lever ses gens rend aussi ses murs mieux gardés.
    donnees = M.charger_donnees()
    definition = M.Definition("epreuve", "Épreuve", G.GRANDEUR_LEVEE, 0.5, "cellule", 0)
    M.poser(monde, "epreuve", "loi:levee", {"cellule": CHAMBERY},
            M.Donnees(donnees.sources, donnees.grandeurs, {**donnees.definitions, "epreuve": definition}))
    assert S.garnison(monde, CHAMBERY) == math.floor(regles["part_des_habitants"] * (leve + 0.5) * _bourg(monde).population) > ordinaire


def test_l_ennemi_de_l_assiegeant_ne_monte_pas_avec_lui(murs_battus):
    monde, armee = copy.deepcopy(murs_battus)
    ennemie = _lever(monde, ASSIEGEANT, 400, (CHAMBERY, 0), VIVRES)
    amie = _lever(monde, MILAN, 300, (CHAMBERY, 0), VIVRES)
    monde.armees = [replace(a, siege=CHAMBERY) if a.identifiant in (ennemie, amie) else a for a in monde.armees]
    assert [a.identifiant for a in S.assiegeantes(monde, CHAMBERY)] == sorted((armee, ennemie, amie))
    def montent():
        return [a.identifiant for a in R.assaillantes(monde, _armee(monde, armee))]
    assert montent() == [armee, ennemie, amie]
    monde.guerres = [*monde.guerres, G.Guerre(92, ASSIEGEANT, MILAN, 0)]
    assert montent() == [armee, amie]


def test_deux_armees_devant_la_place_montent_ensemble_et_une_seule_fois(murs_battus):
    monde, armee = copy.deepcopy(murs_battus)
    autre = _lever(monde, MILAN, 700, (CHAMBERY, 0), VIVRES)
    _geste(monde, "assieger", armee=autre)
    _jour(monde)
    for numero in (autre, armee):
        _geste(monde, "donner_l_assaut", armee=numero)
    _jour(monde)
    (engagement,) = monde.batailles
    assert engagement.camps[0].armees == (armee, autre)
    assert R.resume(engagement)["camps"][0]["hommes"] == 2500 + 700 and _bourg(monde).maitre == MILAN


def test_une_place_que_personne_ne_peut_garder_tombe_sans_combat(murs_battus, monkeypatch):
    monde, armee = copy.deepcopy(murs_battus)
    monkeypatch.setattr(S, "garnison", lambda *_a: 0)
    assert _avis(monde, armee)["rapport"] is None
    _geste(monde, "donner_l_assaut", armee=armee)
    _jour(monde)
    assert monde.batailles == [] and _bourg(monde).maitre == MILAN


# --- Ce qui reste le lendemain ------------------------------------------------------------------

def test_la_breche_et_les_maisons_brulees_restent_dans_la_cite(repoussee):
    monde, _a = repoussee
    engagement, place = monde.batailles[-1], dresser(S.entree_de(monde, CHAMBERY))
    fini = {(genre, rang): reste for genre, rang, reste in S.degats_de(monde, CHAMBERY, place)}
    breches = [rang for (genre, rang), reste in fini.items() if genre == PAN and reste <= 0]
    assert breches and engagement.dommages["brulees"] > 0
    ruines = {r.lot for r in monde.cites[CHAMBERY].ruines}
    for _ in range(3):
        _jour(monde)
    # Rien ne se relève tout seul, et le rejeu de l'assaut finit sur la ville que l'on voit.
    assert {cle for cle, reste in _restes(monde).items() if reste <= 0} == {(PAN, rang) for rang in breches}
    assert ruines <= {r.lot for r in monde.cites[CHAMBERY].ruines}
    deroulement = R.document_de(monde, engagement.identifiant)["deroulement"]
    dernier = deroulement[-1]["place"]
    brulees = {fait["cible"] for pas in deroulement for fait in pas["faits"] if fait["genre"] == "feu"}
    assert {(genre, rang) for genre, rang, reste in dernier["degats"] if reste <= 0} == {(PAN, rang) for rang in breches}
    assert brulees <= ruines and len(brulees) == dernier["brulees"] == engagement.dommages["brulees"]
    # La cité les sert à leur place.
    servis = C.document_de_la_cite(monde, CHAMBERY)["degats"]
    percees = [d for d in servis if d["genre"] == PAN and d["reste"] <= 0]
    assert [d["rang"] for d in percees] == breches
    for d in percees:
        pan = place.pans[d["rang"]]
        assert (d["a"], d["b"]) == (list(pan.a), list(pan.b)) and (d["x_m"], d["y_m"]) == pan.milieu
        assert d["il_y_a_jours"] == monde.ticks_ecoules - d["tick"] > 0
    json.dumps(servis, allow_nan=False)


def test_la_breche_se_releve_par_un_chantier_et_la_maison_par_le_geste_de_toujours(repoussee):
    monde, armee = copy.deepcopy(repoussee)
    def geste(type_, **champs):
        return recevoir_intention(monde, {"type": type_, "maison": SAVOIE, "cell": CHAMBERY, **champs})
    def reparation():
        return next((ch for ch in C.lire_cite(monde, CHAMBERY).cite.chantiers if ch.ouvrage == C.REPARATION), None)
    _geste(monde, "renvoyer_armee", armee=armee)
    _jour(monde)
    besoin, devis = S.besoin_de_la_reparation(monde, CHAMBERY), C.devis(monde, SAVOIE, CHAMBERY, C.REPARATION)
    assert devis["refus"] is None and devis["geste"] == C.REPARER and besoin["pose"] > 0 and besoin["bois"] > 0
    brulee = monde.cites[CHAMBERY].ruines[0]
    geste("reparer_les_murs")
    geste("batir_sur_un_lot", lot=brulee.lot, usage="logis")
    abimes, kilos = _restes(monde), _kilos(monde)
    _jour(monde)
    chantier = reparation()
    assert chantier.journees >= besoin["pose"] and _restes(monde) == abimes and kilos > 0
    with pytest.raises(IntentionRefusee):
        geste("reparer_les_murs")
    # Un pan touché pendant les travaux n'est pas de ceux que ce chantier relève.
    place, neuf = dresser(S.entree_de(monde, CHAMBERY)), 15
    assert (PAN, neuf) not in abimes
    S.noter_les_degats(monde, CHAMBERY, place, (*((*cle, reste) for cle, reste in sorted(abimes.items())), (PAN, neuf, 0.4)))
    jours = 0
    while reparation() is not None:
        assert set(_restes(monde)) == {*abimes, (PAN, neuf)} and jours < 60
        _jour(monde)
        jours += 1
    assert jours >= chantier.journees // REGLES.reparation["bras"] - 1 and _restes(monde) == {(PAN, neuf): 0.4}
    assert brulee.lot not in {r.lot for r in monde.cites[CHAMBERY].ruines}
    assert C.lire_cite(monde, CHAMBERY).maisons[brulee.lot].usage == "logis"
    # Réparé jusqu'au bout, il n'y a plus rien à demander, et la cité ne sert plus de dégât.
    S.reparer(monde, CHAMBERY, monde.ticks_ecoules)
    assert monde.degats == {} and C.document_de_la_cite(monde, CHAMBERY)["degats"] == []
    assert C.devis(monde, SAVOIE, CHAMBERY, C.REPARATION)["refus"] == "les murs et les portes tiennent : rien à réparer"


def test_ailleurs_le_bourg_releve_ses_murs_et_une_place_assiegee_attend(depart):
    monde = copy.deepcopy(depart)
    maitre, place = _bourg(monde, FLORENCE).maitre, dresser(S.entree_de(monde, FLORENCE))
    monde.greniers[maitre][NOURRITURE] = 1e7
    degats = ((PAN, 3, 0.0), (PAN, 4, 0.4), (PORTE, 1, 0.0))
    S.noter_les_degats(monde, FLORENCE, place, degats)
    besoin, bras = S.besoin_de_la_reparation(monde, FLORENCE)["pose"], REGLES.reparation["bras"]
    # Un pan et ce qui manque à l'autre se remontent en bonne part avec leurs propres pierres ; la porte veut du bois.
    cite, breche_m = C.charger_regles(), B.charger_regles().assaut["breche_m"]
    pierre, manque = cite.ouvrages["courtine"]["pierre_kg"] * breche_m, 1.0 + (1.0 - 0.4)
    assert S.besoin_de_la_reparation(monde, FLORENCE)["pierre"] == pytest.approx(manque * pierre * (1 - cite.pierre["ressert"]))
    assert 0 < cite.pierre["ressert"] < 1
    assert S.besoin_de_la_reparation(monde, FLORENCE)["bois"] == pytest.approx(
        REGLES.reparation["porte_bois_kg"] + manque * breche_m * cite.ouvrages["courtine"]["bois_kg"])
    # Assiégée, elle n'y touche pas.
    assiegee, _a = _assieger(monde, 600, 4, FLORENCE)
    assert _restes(assiegee, FLORENCE) == {(genre, rang): reste for genre, rang, reste in degats}
    grenier, jours, manques = monde.greniers[maitre][NOURRITURE], 0, [math.fsum(1 - reste for _g, _r, reste in degats)]
    S.relever_les_murs(monde)
    # Ses ouvriers sont payés : le grain passe du grenier du maître au bourg.
    assert monde.greniers[maitre][NOURRITURE] < grenier
    while _restes(monde, FLORENCE):
        _jour(monde)
        jours += 1
        manques.append(math.fsum(1 - reste for reste in _restes(monde, FLORENCE).values()))
        assert manques[-1] < manques[-2] and jours < 60
    assert jours + 1 == math.ceil(besoin / bras) and monde.degats == {}


def test_un_mur_abime_s_oublie_avec_le_mur_et_reste_ou_il_est(depart):
    monde = copy.deepcopy(depart)
    avant = dresser(S.entree_de(monde, CHAMBERY))
    S.noter_les_degats(monde, CHAMBERY, avant, tuple((PAN, p.rang, 0.0) for p in avant.pans))
    _etapes(monde, enceinte=2)
    apres = dresser(S.entree_de(monde, CHAMBERY))
    assert apres.longueur_des_murs > avant.longueur_des_murs
    restes = _restes(monde)
    # Les pans que la seconde enceinte garde sont percés au même endroit ; les neufs sont debout.
    assert 0 < len(restes) < len(avant.pans)
    points = {p.milieu for p in avant.pans}
    assert all(min(math.dist(apres.pans[rang].milieu, p) for p in points) <= 2 for _genre, rang in restes)
    # Le coup suivant garde la date du plus ancien, sauf là où il a frappé.
    monde.ticks_ecoules = 9
    S.noter_les_degats(monde, CHAMBERY, apres, tuple((genre, rang, reste) for (genre, rang), reste in sorted(restes.items())) + ((PORTE, 0, 0.5),))
    assert sorted(d.tick for d in monde.degats[CHAMBERY]) == [0] * len(restes) + [9]


def test_un_monde_sans_siege_n_en_porte_rien(depart, repoussee):
    paisible = json.loads(json.dumps(depart.to_dict()))
    assert not {"degats", "assauts_ordonnes"} & set(paisible)
    monde, _a = repoussee
    document = json.loads(json.dumps(monde.to_dict(), allow_nan=False))
    assert [d["genre"] for d in document["degats"][str(CHAMBERY)]] == [d.genre for d in monde.degats[CHAMBERY]]
    assert document["batailles"][-1]["place"]["nom"] == "Chambéry"


# --- Quels murs ---------------------------------------------------------------------------------

def test_le_mur_que_le_joueur_a_trace_est_celui_qu_on_assaille(depart, monkeypatch):
    monde = copy.deepcopy(depart)
    carre = [[-86, -86], [86, -86], [86, 86], [-86, 86]]
    vieux = S.entree_de(monde, ZAB)
    assert not vieux.muree and not vieux.dessinee
    for geste in ({"type": "tracer_route", "points": [[-66, 2.2], [-120, 2.2]], "largeur_m": 4},
                  {"type": "tracer_enceinte", "points": carre, "foyers": 2}):
        recevoir_intention(monde, {"maison": EMIR, "cell": ZAB, **geste})
    _jour(monde)
    # Tant qu'il est en chantier, il ne garde personne.
    plan = monde.plans[ZAB]
    assert plan.enceinte.en_chantier and S.entree_de(monde, ZAB) == vieux
    monde.plans[ZAB] = replace(plan, enceinte=replace(plan.enceinte, en_chantier=False, travail_fourni=plan.enceinte.travail_requis))
    entree = S.entree_de(monde, ZAB)
    assert entree.muree and not entree.tours and [list(p) for p in entree.contour] == carre
    # Une porte sans tour là où la route le traverse, nommée d'après son côté.
    assert [(x, y, tour) for x, y, _nom, tour in entree.portes].count((-86.0, 2.2, False)) == 1
    assert all(nom.startswith("Porte de") or nom.startswith("Porte du") for _x, _y, nom, _tour in entree.portes)
    place = dresser(entree)
    assert place.longueur_des_murs == pytest.approx(4 * 172) and not any(p.tours for p in place.pans)
    # Bâtir la ville de 1400 pour y lire ses rues est long : un siège la relit chaque jour sans la rebâtir ; une rue de
    # plus perce le mur, et la fait relire.
    vrai, lues = _ville1400.base_de_l_entree, []
    monkeypatch.setattr(_ville1400, "base_de_l_entree", lambda *premiere: lues.append(premiere) or vrai(*premiere))
    assert S.entree_de(monde, ZAB) == entree and not lues
    plan = monde.plans[ZAB]
    monde.plans[ZAB] = replace(plan, rues=[*plan.rues, replace(plan.rues[0], identifiant=plan.rues[0].identifiant + 1, points=[(10.0, 0.0), (10.0, 120.0)])])
    assert set(S.entree_de(monde, ZAB).portes) == {*entree.portes, (10.0, 86.0, "Porte du Nord", False)} and len(lues) == 1


def test_la_ville_dessinee_suit_ses_etapes_et_les_autres_leurs_habitants(depart):
    monde, r = copy.deepcopy(depart), REGLES.place
    def etapes(**voulues):
        _etapes(monde, **voulues)
        return S.entree_de(monde, CHAMBERY)
    ouverte, une, deux = (etapes(enceinte=etape) for etape in range(3))
    assert [e.muree for e in (ouverte, une, deux)] == [False, True, True] and une.contour != deux.contour
    assert all(tour for *_p, tour in une.portes) and une.tours and {nom for _x, _y, nom, _t in une.portes} == {
        "Porte du pont", "Porte de Montmélian", "Porte Reine"}
    assert [etapes(forteresse=etape).chateau for etape in range(6)] == [0, 0, 2, 3, 4, 5]
    assert r["forteresse_close"] == 2
    # Ailleurs, les habitants du premier jour : ceux d'aujourd'hui ne bâtissent ni n'abattent un mur.
    for habitants, muree, tours in ((r["habitants_d_une_ville_muree"] - 1, False, False), (r["habitants_d_une_ville_muree"], True, False),
                                    (r["habitants_d_une_ville_a_tours"] - 1, True, False), (r["habitants_d_une_ville_a_tours"], True, True)):
        monde.populations_bourg_amorcage[FLORENCE] = habitants
        entree = S.entree_de(monde, FLORENCE)
        assert (entree.muree, entree.tours, all(tour for *_p, tour in entree.portes)) == (muree, tours, tours)
    _bourg(monde, FLORENCE).population = 100
    assert S.entree_de(monde, FLORENCE) == entree
    # Une ville que rien ne dessine n'a pas de nom ici : le document le déclare nul au lieu de servir un nom vide.
    assert (dresser(entree).en_document((), ())["nom"], dresser(S.entree_de(monde, CHAMBERY)).en_document((), ())["nom"]) == (None, "Chambéry")


# --- Le joueur --------------------------------------------------------------------------------------

def test_le_joueur_qui_assiege_mene_son_assaut_ou_y_renonce(murs_battus):
    monde, armee = copy.deepcopy(murs_battus)
    monde.maison_du_joueur, monde.commande_ses_batailles = MILAN, True
    _ordonner(monde, armee)
    avant = copy.deepcopy(monde)
    G.avancer(monde)
    (ouvert,) = R.batailles_qui_retiennent(monde)
    servi = R.resume(ouvert)
    assert (servi["etat"], servi["se_derober"], servi["assaut"]["breches"]) == ("rencontre", {"refus": None}, 2)
    assert servi["assaut"] | {"dommages": None} == {"muree": True, "echelles": 125, "beliers": 1, "machines": 2, "breches": 2, "dommages": None}
    garnison = R.resume(ouvert)["camps"][1]["hommes"]
    assert _bourg(monde).population == _bourg(avant).population - garnison and garnison == S.garnison(avant, CHAMBERY)
    document = R.document_de(monde, ouvert.identifiant)
    assert document["champ"]["place"]["nom"] == "Chambéry" and document["deroulement"][0]["place"]["echelles"] == 125
    # Le camp et le côté de l'assaut sont ceux que la cité montrait la veille.
    veille = C.document_de_la_cite(avant, CHAMBERY)["siege"]
    assert (document["assaut"]["camp"], document["assaut"]["cote"]) == (veille["camp"], veille["cote"])
    # Il y renonce : chacun rentre chez soi, et le siège continue sans qu'on ait à se reposer.
    renonce = copy.deepcopy(monde)
    _geste(renonce, "se_derober", bataille=ouvert.identifiant)
    assert _par_lieu(renonce) == _par_lieu(avant) and not R.batailles_qui_retiennent(renonce)
    assert (renonce.batailles[-1].etat, renonce.batailles[-1].derobade) == (R.DEROBEE, 0)
    assert _armee(renonce, armee).siege == CHAMBERY and S.refus_de_l_assaut(renonce, _armee(renonce, armee)) is None
    assert not R.battue(renonce, armee) and R.document_de(renonce, ouvert.identifiant) is None
    # Il le mène : ses ordres passent, le reste est du même moteur, et la fin revient au monde.
    _geste(monde, "livrer_bataille", bataille=ouvert.identifiant)
    pietons = next(t["identifiant"] for t in document["troupes"] if t["camp"] == 0 and t["arme"] == "pietons")
    breche = next(rang for genre, rang, reste in document["deroulement"][0]["place"]["degats"] if genre == PAN and reste <= 0)
    refus = _refus(monde, "ordonner_aux_troupes", bataille=ouvert.identifiant, ordres=[{"troupe": pietons, "ordre": "escalader", "cible": breche}])
    assert "ce pan est percé : on passe par la brèche" in refus
    _geste(monde, "ordonner_aux_troupes", bataille=ouvert.identifiant, ordres=[{"troupe": pietons, "ordre": "tenir"}])
    _geste(monde, "confier_bataille", bataille=ouvert.identifiant, confiee=True)
    while R.batailles_qui_retiennent(monde):
        R.avancer(monde, ouvert.identifiant, 200)
    assert monde.batailles[-1].issue["vainqueur"] == 0 and _bourg(monde).maitre == MILAN
    _verifier_les_gens(avant, monde)


def test_le_joueur_assiege_defend_ses_murs_et_ne_s_en_derobe_pas(murs_battus):
    monde, armee = copy.deepcopy(murs_battus)
    monde.maison_du_joueur, monde.commande_ses_batailles = SAVOIE, True
    _ordonner(monde, armee)
    avant = copy.deepcopy(monde)
    G.avancer(monde)
    (ouvert,) = R.batailles_qui_retiennent(monde)
    assert R.resume(ouvert)["se_derober"] == {"refus": R.DANS_SES_MURS}
    assert _refus(monde, "se_derober", SAVOIE, bataille=ouvert.identifiant) == R.DANS_SES_MURS and R.batailles_qui_retiennent(monde)
    _geste(monde, "livrer_bataille", SAVOIE, bataille=ouvert.identifiant)
    document = R.document_de(monde, ouvert.identifiant)
    siens = [t["identifiant"] for t in document["troupes"] if t["camp"] == 1]
    _geste(monde, "ordonner_aux_troupes", SAVOIE, bataille=ouvert.identifiant, ordres=[{"troupe": siens[0], "ordre": "garnir", "cible": 5}])
    R.avancer(monde, ouvert.identifiant, 30)
    # Au moteur nu, un tick n'attend personne : le capitaine finit l'assaut.
    _jour(monde)
    assert not R.batailles_qui_retiennent(monde) and monde.batailles[-1].etat == R.FINIE
    assert any(ligne["de"] == "joueur" for ligne in monde.batailles[-1].journal) and _bourg(avant).maitre == SAVOIE


@pytest.mark.parametrize("commande", [True, False])
def test_le_jour_d_un_assaut_ses_machines_ne_battent_le_mur_que_pendant_l_assaut(depart, commande):
    """La place que le joueur visite avant de livrer l'assaut est celle où il se livrera, et ce que les machines y font est
    ce que le monde en garde, que le capitaine ou le joueur le mène."""
    monde, armee = _assieger(depart, 2500, 1)
    monde.maison_du_joueur, monde.commande_ses_batailles = SAVOIE, commande
    _donner_ses_travaux(monde, Travaux(125, 1, 2))
    _jour(monde)
    ((cle, hier),) = _restes(monde).items()
    assert cle[0] == PAN and 0 < hier < 1
    _ordonner(monde, armee)
    monde.ticks_ecoules += 1
    G.avancer(monde)
    engagement = monde.batailles[-1]
    trouve = {(genre, rang): reste for genre, rang, reste in engagement.assaut.degats}
    assert trouve == {cle: hier}
    if commande:
        assert engagement.etat == R.RENCONTRE and _restes(monde) == trouve
        _jour(monde)
        engagement = monde.batailles[-1]
    fini = {(genre, rang): reste for genre, rang, reste in R.document_de(monde, engagement.identifiant)["deroulement"][-1]["place"]["degats"]}
    assert engagement.etat == R.FINIE and fini[cle] < hier
    if not commande:
        assert _restes(monde) == {ou: pytest.approx(reste, abs=1e-3) for ou, reste in fini.items()}


def test_un_assaut_fini_se_rejoue_pareil_meme_quand_la_ville_a_change(repoussee):
    monde, _a = copy.deepcopy(repoussee)
    engagement = monde.batailles[-1]
    premier = R.document_de(monde, engagement.identifiant)
    assert premier["issue"] == engagement.issue
    morts = [camp["bilan"]["morts"] for camp in premier["camps"]]
    assert morts == [camp["morts"] for camp in engagement.bilan] and min(morts) > 0
    S.noter_les_degats(monde, CHAMBERY, dresser(S.entree_de(monde, CHAMBERY)), ((PAN, 0, 0.0),))
    _etapes(monde, 5, 2)
    assert R.document_de(monde, engagement.identifiant) == premier


# --- Ce que le capitaine en pense, et l'IA -----------------------------------------------------------

def test_l_avis_du_capitaine_suit_les_hommes_les_murs_et_ce_qu_on_a_bati(murs_battus):
    (monde, armee), mots = murs_battus, set()
    def rapport(change=lambda m: None):
        essai = copy.deepcopy(monde)
        change(essai)
        avis = _avis(essai, armee)
        # Le mot est celui du dernier seuil franchi.
        assert next(ligne for ligne in reversed(REGLES.avis["mots"]) if avis["rapport"] >= ligne[0])[1:] == (avis["cle"], avis["mot"])
        mots.add(avis["cle"])
        return avis["rapport"]
    def degats(*notes):
        return lambda m: S.noter_les_degats(m, CHAMBERY, dresser(S.entree_de(m, CHAMBERY)), notes)
    def murs_entiers(travaux):
        def change(m):
            degats()(m)
            _donner_ses_travaux(m, travaux)
        return change
    def forteresse(etape):
        def change(m):
            _etapes(m, etape)
            _donner_ses_travaux(m, Travaux(125, 0))
        return change
    def affamee(m):
        _bourg(m).dette_alimentaire_kg = 1e9
    def renforts(m):
        _geste(m, "assieger", armee=_lever(m, MILAN, 500, (CHAMBERY, 0)))
        _jour(m)
    deux, prets, sans_belier, sans_rien = (rapport(), rapport(murs_entiers(Travaux(125, 1))), rapport(murs_entiers(Travaux(125, 0))),
                                           rapport(murs_entiers(Travaux(0, 0))))
    une = rapport(degats((PAN, 9, 0.0)))
    assert deux > une > prets > sans_belier > sans_rien > 0
    # Une porte entamée aide ; un pan qui n'est qu'entamé ne change rien.
    entamee = lambda *d: (lambda m: (murs_entiers(Travaux(125, 1))(m), degats(*d)(m)))
    assert rapport(entamee((PORTE, 2, 0.5))) > prets == rapport(entamee((PAN, 9, 0.5)))
    assert rapport(affamee) > deux and rapport(renforts) > deux
    assert rapport(forteresse(2)) < rapport(forteresse(1))
    assert len(mots) >= 3
    avis = _avis(monde, armee)
    assert (avis["hommes"], avis["garnison"], avis["pret"]) == (2500, S.garnison(monde, CHAMBERY), True)
    pas_pret = copy.deepcopy(monde)
    _donner_ses_travaux(pas_pret, Travaux(124, 1))
    assert not _avis(pas_pret, armee)["pret"]


@pytest.mark.parametrize("cell_id, habitants, breches", [(1234, 5000, 0), (77, 9000, 0), (4021, 20000, 0), (77, 9000, 1), (2500, 3000, 1)])
def test_le_capitaine_dit_vrai(cell_id, habitants, breches):
    """Là où il se dit confiant, l'assaut passe presque toujours ; là où il le dit perdu d'avance, presque jamais."""
    entree = ville(cell_id, habitants, tours=habitants >= REGLES.place["habitants_d_une_ville_a_tours"])
    defenseurs = round(habitants * REGLES.garnison["part_des_habitants"])
    def essais(rapport):
        hommes = rapport * defenseurs
        for _ in range(4):
            travaux = Travaux(max(1, round(hommes) // REGLES.travaux["hommes_par_echelle"]), max(1, round(hommes) // REGLES.travaux["hommes_par_belier"]))
            degats = ((PAN, cote(entree, round(hommes), defenseurs).rang, 0.0),) * breches
            hommes = rapport * defenseurs * S.hommes_pour_un_defenseur(entree, degats, travaux, round(hommes), defenseurs, REGLES)
        return prises(6, entree, round(hommes), defenseurs, degats=degats)
    assert essais(REGLES.avis["rapport_de_l_ia"] * 1.25) >= 5 and essais(0.45) <= 2


def _donne_l_assaut(monde):
    """Les armées à qui l'IA de Milan commanderait aujourd'hui l'assaut, et leur raison ; elle ne leur commande rien d'autre."""
    gestes = ia._propositions_des_armees(monde, _maison_ia(monde, MILAN), MILAN, G.charger_regles())
    assert {p["intention"]["type"] for p in gestes} <= {"donner_l_assaut"}
    return [(p["intention"]["armee"], p["raison"]) for p in gestes]


def test_l_ia_assaille_quand_son_capitaine_y_croit_et_pas_avant(murs_battus):
    monde, armee = copy.deepcopy(murs_battus)
    ((numero, raison),) = _donne_l_assaut(monde)
    assert numero == armee and raison["regle"] == ia.REGLE_ASSAUT and raison["place"] == CHAMBERY
    assert raison["rapport"] == _avis(monde, armee)["rapport"] >= REGLES.avis["rapport_de_l_ia"]
    # Trop peu sûre, elle attend devant la place ; ses échelles pas toutes dressées aussi.
    incertaine = copy.deepcopy(monde)
    S.noter_les_degats(incertaine, CHAMBERY, dresser(S.entree_de(incertaine, CHAMBERY)), ())
    assert _avis(incertaine, armee)["pret"] and _avis(incertaine, armee)["rapport"] < REGLES.avis["rapport_de_l_ia"]
    pas_prete = copy.deepcopy(monde)
    _donner_ses_travaux(pas_prete, Travaux(124, 1))
    assert _avis(pas_prete, armee)["rapport"] >= REGLES.avis["rapport_de_l_ia"]
    assert _donne_l_assaut(incertaine) == _donne_l_assaut(pas_prete) == []
    # Deux armées devant la même place : un seul ordre.
    _geste(monde, "assieger", armee=_lever(monde, MILAN, 700, (CHAMBERY, 0), VIVRES))
    _jour(monde)
    assert len(_donne_l_assaut(monde)) == 1


def test_l_ia_repoussee_et_moins_nombreuse_que_la_garnison_leve_le_camp(repoussee):
    monde, armee = copy.deepcopy(repoussee)
    def gestes(ici):
        return ia._propositions_des_armees(ici, _maison_ia(ici, MILAN), MILAN, G.charger_regles())
    def avec(hommes, travaux=None):
        """Le même lendemain, avec tant d'hommes devant les murs."""
        ici = copy.deepcopy(monde)
        ((origine, rang, _hommes), *_autres) = _armee(ici, armee).effectifs
        G._remplacer(ici, replace(_armee(ici, armee), effectifs=((origine, rang, hommes),)))
        if travaux is not None:
            _donner_ses_travaux(ici, travaux)
        return ici
    garnison = S.garnison(monde, CHAMBERY)
    peu, assez = avec(garnison - 1), avec(garnison)
    (renvoi,) = gestes(peu)
    assert renvoi["intention"] == {"type": "renvoyer_armee", "maison": MILAN, "armee": armee}
    assert (renvoi["raison"]["regle"], renvoi["raison"]["place"], renvoi["raison"]["garnison"]) == (ia.REGLE_DU_CAMP_LEVE, CHAMBERY, garnison)
    # La preuve d'un an lit le même geste sur le monde, les années où une place repousse un assaut.
    assert _lire_armee(peu, MILAN, armee, G.charger_regles()) == ("renvoyer_armee", renvoi["raison"])
    # Aussi nombreuse qu'elle, ou aussi faible mais sans avoir donné l'assaut, elle reste et l'affame.
    assert gestes(assez) == gestes(avec(garnison - 1, replace(_travaux(peu), dernier_assaut=None))) == []
    # Le chantier des murs attendait : le camp levé, les maçons s'y mettent.
    def chantier():
        return next(ch for ch in C.lire_cite(peu, CHAMBERY).cite.chantiers if ch.ouvrage == C.REPARATION)
    recevoir_intention(peu, {"type": "reparer_les_murs", "maison": SAVOIE, "cell": CHAMBERY})
    _jour(peu)
    assert chantier().arret == "place_assiegee" and not chantier().bras
    recevoir_intention(peu, renvoi["intention"])
    _jour(peu)
    assert CHAMBERY not in peu.sieges and chantier().arret is None and chantier().bras > 0


def test_l_ia_repare_les_murs_de_sa_ville(repoussee):
    monde, armee = copy.deepcopy(repoussee)
    G._dissoudre(monde, _armee(monde, armee))
    G._clore_les_sieges_leves(monde)
    # N'importe quel jour du mois : elle ne l'attend pas.
    assert ia._est_percee(monde, CHAMBERY)
    proposition = ia._proposition_de_reparer(monde, _maison_ia(monde, SAVOIE), SAVOIE, CHAMBERY)
    assert proposition["intention"] == {"type": "reparer_les_murs", "maison": SAVOIE, "cell": CHAMBERY}
    recevoir_intention(monde, proposition["intention"])
    _jour(monde)
    # Le chantier ouvert, elle ne le redemande pas.
    assert any(ch.ouvrage == C.REPARATION for ch in monde.cites[CHAMBERY].chantiers) and not ia._est_percee(monde, CHAMBERY)


# --- Le service ------------------------------------------------------------------------------------

def test_le_service_sert_le_siege_l_assaut_et_ce_qui_en_reste():
    from sim.tests.test_monde import _service_epreuve, requete_service
    with _service_epreuve() as (serveur, port):
        def lire(chemin):
            statut, document, _octets = requete_service(port, chemin)
            assert statut == 200, document
            return document
        def poster(chemin, corps=None):
            statut, document, _octets = requete_service(port, chemin, "POST", None if corps is None else json.dumps(corps).encode())
            return statut, document
        def geste(type_, **champs):
            assert poster("/intention", {"type": type_, "maison": MILAN, **champs})[0] == 200
        geste("choisir_depart")
        poster("/tick?n=1")
        geste("commander_ses_batailles", valeur=True)
        with serveur.verrou_tick:
            monde = serveur.world
            monde.guerres = [*monde.guerres, G.Guerre(90, MILAN, SAVOIE, 0)]
            armee = _lever(monde, MILAN, 2500, (CHAMBERY, 0), VIVRES)
        geste("assieger", armee=armee)
        poster("/tick?n=2")
        (servi,) = lire("/guerres")["sieges"]
        assert (servi["muree"], servi["breches"], servi["garnison"]) == (True, 0, S.garnison(monde, CHAMBERY))
        assert servi["travaux"]["echelles"] > 0 and servi["travaux"]["ouvrage"] == "echelle" and servi["murs_m"] > 1000
        ordres = lire(f"/guerres/ordres?maison={MILAN}")["armees"][0]
        assert ordres["assaut"] == {"refus": None, "avis": _avis(monde, armee)} and not ordres["assaut"]["avis"]["pret"]
        # Ses machines ont fait leur œuvre : le test les a devancées.
        with serveur.verrou_tick:
            place = dresser(S.entree_de(monde, CHAMBERY))
            S.noter_les_degats(monde, CHAMBERY, place, ((PAN, 9, 0.0), (PAN, 8, 0.0)))
            _donner_ses_travaux(monde, Travaux(125, 1))
        geste("donner_l_assaut", armee=armee)
        statut, jour = poster("/tick?n=5")
        assert statut == 200 and (jour["tick"], jour["bataille"]) == (4, 0)
        (rencontre,) = lire("/guerres")["batailles"]
        assert rencontre["etat"] == "rencontre" and rencontre["assaut"]["breches"] == 2 and rencontre["cell_id"] == CHAMBERY
        geste("livrer_bataille", bataille=0)
        premier = lire("/bataille?id=0")
        assert premier["champ"]["place"]["degats"] == [["pan", 8, 0.0], ["pan", 9, 0.0]] and premier["deroulement"][0]["place"]["echelles"] == 125
        geste("ordonner_aux_troupes", bataille=0, ordres=[{"troupe": 0, "ordre": "escalader", "cible": 7}])
        geste("confier_bataille", bataille=0, confiee=True)
        statut, fin = poster("/bataille/avancer?id=0&pas=100000")
        assert statut == 200 and fin["etat"] == "finie" and fin["issue"]["vainqueur"] == 0
        # Le lendemain, la ville est à lui, ouverte où on l'a percée ; il la relève.
        poster("/tick?n=1")
        cite = lire(f"/cite?cell={CHAMBERY}")
        assert [d["rang"] for d in cite["degats"] if d["genre"] == PAN and d["reste"] <= 0] == [8, 9]
        brulees = {fait["cible"] for pas in fin["deroulement"] for fait in pas["faits"] if fait["genre"] == "feu"}
        assert brulees and brulees <= {ruine["lot"] for ruine in cite["ruines"]}
        with serveur.verrou_tick:
            monde.greniers[MILAN][NOURRITURE] = 1e7
        devis = lire(f"/cite/devis?maison={MILAN}&cell={CHAMBERY}&ouvrage=reparation")
        assert devis["refus"] is None and devis["geste"] == "reparer" and devis["bois_kg"] > 0
        geste("reparer_les_murs", cell=CHAMBERY)
        poster("/tick?n=1")
        assert [ch["ouvrage"] for ch in lire(f"/cite?cell={CHAMBERY}")["chantiers"]] == ["reparation"]


def _jours_d_assaut(assauts=True):
    """Les durées des jours entiers du service avec l'IA, après le rodage ; `assauts` : chaque jour, une institution que
    l'IA ne mène pas donne à Chambéry, que ses habitants défendent, un assaut tel que l'IA en donne."""
    import gc
    from sim import service
    from sim.tests.mesure_du_tick import MESURES, RODAGE
    durees, serveur = [], service.ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True)
    service.regler_le_ramasse_miettes()
    try:
        monde, armee = serveur.world, None
        for numero in range(RODAGE + MESURES):
            jour = monde.ticks_ecoules
            if assauts:
                # La ville revient à la Savoie, entière, et l'assiégeant de la veille s'en va.
                if armee is not None and _armee(monde, armee) is not None:
                    G._dissoudre(monde, _armee(monde, armee))
                G.transmettre(monde, CHAMBERY, _bourg(monde).maitre, SAVOIE)
                monde.degats, bourg = {}, _bourg(monde)
                bourg.population, monde.cells[CHAMBERY].population = 10925, monde.cells[CHAMBERY].population - bourg.population + 10925
                if all(g.identifiant != 91 for g in monde.guerres):
                    monde.guerres = [*monde.guerres, G.Guerre(91, ASSIEGEANT, SAVOIE, jour)]
                armee = _lever(monde, ASSIEGEANT, 5000, (CHAMBERY, 0), siege=CHAMBERY)
                monde.sieges[CHAMBERY] = G.Siege(CHAMBERY, ASSIEGEANT, SAVOIE, jour - 1, 10925, travaux=Travaux(250, 2))
                monde.assauts_ordonnes = [armee]
                avis = S.avis(monde, _armee(monde, armee))
                assert avis["pret"] and avis["rapport"] > REGLES.avis["rapport_de_l_ia"], avis
            serveur.jouer_un_tick()
            if assauts:
                assert any(e.tick == jour and e.etat == "finie" and e.assaut is not None for e in monde.batailles), f"aucun assaut au jour {jour}"
            if numero >= RODAGE:
                durees.append(serveur.etat_publie.duree_dernier_jour_ms)
    finally:
        serveur.server_close()
        gc.unfreeze()
    return durees


@pytest.mark.chronometre
def test_un_jour_d_assaut_tient_le_budget(monkeypatch):
    """Le jour entier du service, IA et publication comprises, avec un assaut de Chambéry, rapporté à la vitesse du PC."""
    from sim.service import BUDGET_TICK_MS
    from sim.tests.mesure_du_tick import rapport_au_pc
    avant = rapport_au_pc()
    # Le bruit de la machine ne fait qu'ajouter du temps : de deux séries, la plus courte est la plus juste.
    durees = min((_jours_d_assaut() for _ in range(2)), key=statistics.median)
    sans = _jours_d_assaut(False)
    lenteur = (avant + rapport_au_pc()) / 2

    def controler(durees):
        assert statistics.median(durees) / lenteur < BUDGET_TICK_MS

    for nom, valeurs in (("d'assaut", durees), ("sans assaut", sans)):
        mediane = statistics.median(valeurs)
        print(f"jour {nom} : médiane={mediane:.2f} ms, {mediane / lenteur:.2f} ms sur le PC "
              f"(machine {lenteur:.2f} fois plus lente), budget={BUDGET_TICK_MS} ms", flush=True)
    controler(durees)
    # Contre-épreuve : un budget entier de retard dans l'assaut, à la vitesse de la machine, ne passe pas.
    vrai = R.donner_les_assauts

    def lente(*args):
        time.sleep(BUDGET_TICK_MS * lenteur / 1000)
        return vrai(*args)

    monkeypatch.setattr(R, "donner_les_assauts", lente)
    with pytest.raises(AssertionError):
        controler(_jours_d_assaut())


# --- Les chiffres ------------------------------------------------------------------------------------

def _document():
    with open(S._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def test_chaque_chiffre_du_siege_est_verifie_et_nomme():
    assert S.lire_regles(_document()) == S.charger_regles()
    def refuse(change, mot):
        document = _document()
        change(document)
        with pytest.raises(S.BatailleInvalide, match=mot):
            S.lire_regles(document)
    for section in _document():
        refuse(lambda d: d.pop(section), section)
    refuse(lambda d: d["garnison"].update(part_des_habitants=1.2), "part_des_habitants")
    refuse(lambda d: d["travaux"].update(bras_au_plus=2.5), "bras_au_plus")
    refuse(lambda d: d["ouvrages"]["echelle"].pop("bois_kg"), "echelle")
    refuse(lambda d: d["reparation"].update(nom=""), "reparation.nom")
    refuse(lambda d: d["avis"].update(surprise=1), "avis")
    refuse(lambda d: d["avis"]["mots"].reverse(), "seuils croissants")
    refuse(lambda d: d["avis"].update(mots=[]), "au moins un mot")
