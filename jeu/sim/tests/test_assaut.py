"""L'assaut (`sim/assaut.py`, `sim/capitaine_d_assaut.py`) : la même bataille, devant une place.

Chaque effet a son témoin : le même assaut, à graines égales, sans la cause. Les montages à la main se jouent sans
capitaine ; les autres, avec le capitaine des deux côtés, comme quand personne ne commande.
"""
import copy
import json
import math
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from sim import bataille as B, place as P, siege as S
from sim.assaut import DEDANS, DEHORS, MUR, Moyens
from sim.capitaine_d_assaut import ordres_d_assaut
from sim.tests.assauts_a_la_main import (
    REGLES, chambery, cote, monter, moyens_d_une_armee, prises, sur_un_escarpement, ville)

FIGEE = Path(__file__).resolve().parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/assaut-chambery.json"
TRACEE = FIGEE.with_name("assaut-ville-tracee.json")
GRAINES = 8
R = REGLES.assaut


def sans_capitaine(*montage, **options):
    """Un assaut dont le test donne seul les ordres."""
    bataille = monter(*montage, suivie=True, **options)
    bataille.rejeu = True
    return bataille


def ordre(bataille, troupe, nom, **champs):
    refus = B.ordonner(bataille, troupe.camp, [B.Ordre(troupe.identifiant, nom, **champs)], "joueur")
    assert refus == [], refus


def refus(bataille, troupe, nom, **champs):
    motif, = B.ordonner(bataille, troupe.camp, [B.Ordre(troupe.identifiant, nom, **champs)], "joueur")
    return motif


def faits(bataille):
    return [(photo[0], *fait) for photo in bataille.deroulement for fait in photo[1]]


def dits_tombes(bataille):
    """Pas après pas, les pans et les portes dont le document ne laisse rien."""
    deroulement = B.document_de_la_bataille(bataille)["deroulement"]
    dits = {pas["pas"]: {(genre, rang) for genre, rang, reste in pas["place"]["degats"] if reste <= 0} for pas in deroulement}
    return {pas: tombes for pas, tombes in dits.items() if tombes}


def vider(bataille, pans):
    """Ôte la garnison de ces pans : ses troupes attendent sur la place."""
    for t in bataille.troupes:
        if t.lieu == MUR and t.pan in pans:
            bataille.assaut._au_noeud(t, bataille.assaut.place.coeur, 0)


def le_camp(bataille, camp, lieu=None):
    return [t for t in bataille.camp_de(camp) if t.en_champ and (lieu is None or t.lieu == lieu)]


# --- Ce que valent les murs ------------------------------------------------------------------

def test_la_meme_armee_prend_la_ville_ouverte_et_echoue_devant_ses_murs():
    hommes = (1000, 1080)
    assert prises(GRAINES, ville(77, 9000, muree=False, tours=False), *hommes) == GRAINES
    assert prises(GRAINES, ville(77, 9000), *hommes) == 0


def test_une_porte_de_plus_sans_tour_fait_tomber_la_ville_et_la_meme_a_tour_non():
    telle, hommes = ville(100, 6500), (1050, 780)
    x, y = (round(v, 1) for v in cote(telle, *hommes).milieu)
    nue, a_tour = (ville(100, 6500, portes_en_plus=((x, y, tour),)) for tour in (False, True))
    assert max(prises(GRAINES, telle, *hommes), prises(GRAINES, a_tour, *hommes)) <= GRAINES // 4
    assert prises(GRAINES, nue, *hommes) == GRAINES


def test_un_mur_trop_long_pour_sa_garnison_se_prend():
    court, long = ville(4021, 2000), ville(4021, 34000)
    assert P.dresser(long).longueur_des_murs > 4 * P.dresser(court).longueur_des_murs
    assert prises(GRAINES, court, 1200, 800) == 0
    assert prises(GRAINES, long, 1200, 800) == GRAINES


def test_une_breche_ouvre_la_ville():
    entree, hommes = ville(9, 7000), (1260, 840)
    breche = (("pan", cote(entree, *hommes).rang, 0.0),)
    assert prises(GRAINES, entree, *hommes) == 0
    assert prises(GRAINES, entree, *hommes, degats=breche) >= GRAINES - 1


def test_le_chateau_se_defend_quand_la_ville_est_prise_et_mieux_a_chaque_etape():
    """La même brèche, la même armée sans bélier : sans château la ville tombe, un petit retarde, un grand tient jusqu'à
    la nuit. Une troupe le garde du début à la fin, quoi qu'il arrive dans les rues."""
    issues, durees = {}, {}
    for forteresse in (0, 2, 5):
        entree = chambery(1, forteresse)
        breche = (("pan", cote(entree, 3300, 1311).rang, 0.0),)
        jouees = [B.jouer(monter(entree, 3300, 1311, graine, moyens_d_une_armee(3300, belier=False), breche)) for graine in range(GRAINES)]
        issues[forteresse] = sum(b.issue["vainqueur"] == 0 for b in jouees)
        durees[forteresse] = sum(b.pas for b in jouees)
    assert issues == {0: GRAINES, 2: GRAINES, 5: 0} and durees[0] < durees[2] < durees[5]


def test_nul_ne_se_range_ni_ne_dresse_d_echelles_devant_un_escarpement():
    entree, hommes = ville(77, 14000), (3000, 1400)
    def pans_escalades(bataille):
        """Les pans que le capitaine veut escalader, qu'on le lui accorde ou non."""
        voulus = set()
        while bataille.issue is None:
            voulus |= {o.cible for o in ordres_d_assaut(bataille, 0) if o.ordre == B.ESCALADER}
            B.jouer(bataille, REGLES.capitaine["toutes_les_s"] // REGLES.temps["pas_s"])
        return voulus
    plate = monter(entree, *hommes)
    devant = plate.assaut.cote
    assert monter(entree, *hommes, place=sur_un_escarpement(entree, {devant})).assaut.cote != devant
    # Un pan qu'il escaladait, raide maintenant ; le camp reste où il était.
    escarpes = ((pan, monter(entree, *hommes, place=sur_un_escarpement(entree, {pan}))) for pan in sorted(pans_escalades(plate) - {devant}))
    raide, sur_le_roc = next((pan, b) for pan, b in escarpes if b.assaut.cote == devant)
    escalades = pans_escalades(sur_le_roc)
    assert escalades and raide not in escalades


# --- Aux échelles, à la porte -------------------------------------------------------------------

def test_personne_en_haut_les_echelles_passent_la_troupe_et_un_defenseur_la_retient():
    entree = ville(1234, 5000)
    def escalade(garde):
        bataille = sans_capitaine(entree, 600, 300)
        troupe, pan = le_camp(bataille, 0)[0], bataille.assaut.cote
        if not garde:
            vider(bataille, {pan})
        ordre(bataille, troupe, B.ESCALADER, cible=pan)
        B.jouer(bataille, 120)
        return bataille, troupe
    libre, troupe = escalade(False)
    assert [f[1:4] for f in faits(libre) if f[1] == "escalade"] == [("escalade", troupe.identifiant, libre.assaut.cote)]
    assert troupe.lieu == DEDANS and not troupe.morts and libre.assaut.echelles < 600 // 20
    gardee, troupe = escalade(True)
    assert not [f for f in faits(gardee) if f[1] == "escalade"] and troupe.lieu == DEHORS and troupe.morts + troupe.blesses > 40


def test_en_haut_d_un_mur_l_avantage_est_au_defenseur_et_plus_encore_sous_les_tours():
    def pertes(tours):
        entree, total = ville(1234, 5000, tours=tours), Counter()
        for graine in range(3):
            bataille = sans_capitaine(entree, 600, 300, graine=graine)
            pan = bataille.assaut.cote
            for t in le_camp(bataille, 0)[:2]:
                ordre(bataille, t, B.ESCALADER, cible=pan)
            B.jouer(bataille, 80)
            for t in bataille.troupes:
                total[t.camp] += t.morts + t.blesses
        return total
    nus, tours = pertes(False), pertes(True)
    assert nus[0] > 2 * nus[1] > 0 and tours[0] / tours[1] > nus[0] / nus[1]


def test_sur_son_mur_on_est_plus_haut_que_le_sol_de_la_hauteur_du_mur_et_pas_davantage():
    """Au repos comme au combat, et d'un pas à l'autre : c'est ce que le tir et les coups lisent."""
    bataille = monter(chambery(), 2000, 1300)
    champ, sur_les_murs, dehors = bataille.champ, 0, 0
    while bataille.issue is None and bataille.pas < 200:
        B.jouer(bataille, 1)
        for t in bataille.troupes:
            if t.en_champ:
                mur = R["hauteur_du_mur_m"] if t.lieu == MUR else 0.0
                assert t.h == champ.hauteurs[champ.noeud(t.x, t.y)] + mur, (bataille.pas, t.identifiant, t.lieu)
                sur_les_murs += t.lieu == MUR
                dehors += t.lieu == DEHORS
    assert sur_les_murs > 1000 and dehors > 1000


def test_une_porte_cede_au_belier_plus_lentement_a_la_hache_et_plus_vite_sans_tour():
    def minutes(tours, beliers):
        bataille = sans_capitaine(ville(1234, 5000, tours=tours), 600, 300, moyens=Moyens(0, beliers))
        porte = min(bataille.assaut.portes_de_la_ville(), key=lambda p: math.dist(p.dehors, bataille.assaut.camp))
        vider(bataille, set(bataille.assaut.place.portes[porte.rang].pans))
        ordre(bataille, le_camp(bataille, 0)[0], B.ENFONCER, cible=porte.rang)
        while not bataille.assaut.passages and bataille.pas < 1000:
            B.jouer(bataille, 1)
        assert bataille.assaut.portes[porte.rang] == 0 and faits(bataille)[-1][1] == "porte_brisee"
        return bataille.pas
    a_tour, nue, a_la_hache = minutes(True, 1), minutes(False, 1), minutes(False, 0)
    assert nue < a_tour and nue < a_la_hache


def test_au_dessus_d_une_porte_il_n_y_a_de_place_que_pour_quelques_hommes():
    """Trois troupes de chaque côté d'une porte ne frappent pas plus de monde qu'une seule."""
    def pertes(gardes):
        bataille = sans_capitaine(ville(1234, 5000), 900, 600, moyens=Moyens(0, 1))
        assaut = bataille.assaut
        porte = min(assaut.portes_de_la_ville(), key=lambda p: math.dist(p.dehors, assaut.camp))
        pans = assaut.place.portes[porte.rang].pans
        vider(bataille, set(range(len(assaut.place.pans))))
        for i, t in enumerate([t for t in bataille.troupes if t.camp and t.arme == B.PIETONS][:gardes]):
            assaut._poster(bataille, t, pans[i % len(pans)])
        assaut._etendre_partout(bataille)
        troupe = le_camp(bataille, 0)[0]
        ordre(bataille, troupe, B.ENFONCER, cible=porte.rang)
        B.jouer(bataille, 90)
        return troupe.morts + troupe.blesses
    une, six = pertes(1), pertes(6)
    assert une > 5 and six < 1.5 * une


def test_les_machines_percent_leur_pan_pendant_l_assaut():
    entree = ville(1234, 5000)
    pan = cote(entree, 600, 300).rang
    machines = Moyens(0, 0, (pan,) * 4)
    bataille = sans_capitaine(entree, 600, 300, moyens=machines, degats=(("pan", pan, 0.02),))
    B.jouer(bataille, 1000)
    assert [f[1:4] for f in faits(bataille) if f[1] == "breche"] == [("breche", None, pan)]
    assert bataille.assaut.pans[pan] == 0 and [p.rang for p in bataille.assaut.passages] == [pan]
    assert bataille.assaut.degats() == (("pan", pan, 0.0),)
    # Qui se tenait dessus est descendu dans la ville.
    assert not [t for t in bataille.troupes if t.lieu == MUR and t.pan == pan]


@pytest.mark.parametrize("siege", ((1,) * 13, (1, 2, 2, 2, 2, 2, 2), (3, 3, 3, 3, 1), (5, 5, 3)))
def test_un_pan_tombe_au_coup_qui_l_acheve_et_n_est_dit_tombe_qu_alors(siege):
    """`siege` : combien de machines l'ont battu, jour après jour, avant l'assaut."""
    entree, rythme = ville(1234, 5000), R["machine_tire_tous_les_pas"]
    pan, reste = cote(entree, 600, 300).rang, 1.0
    for machines in siege:
        reste -= machines * S.charger_regles().travaux["tirs_par_jour"] * R["machine_use"]
    coups = round(reste / R["machine_use"])
    assert coups > 1
    bataille = sans_capitaine(entree, 600, 300, moyens=Moyens(0, 0, (pan,)), degats=(("pan", pan, reste),))
    B.jouer(bataille, rythme * (coups + 2))
    assert [f[0] for f in faits(bataille) if f[1] == "breche"] == [rythme * coups]
    assert dits_tombes(bataille) == {pas: {("pan", pan)} for pas in range(rythme * coups, bataille.pas + 1)}


def test_ni_mur_ni_porte_n_est_dit_tombe_avant_de_l_etre():
    """Le document arrondit ce qu'il en reste, jamais jusqu'à dire tombé ce qui tient encore."""
    vus = Counter()
    for graine in range(GRAINES):
        entree = ville(1234 + graine, 5000)
        pan = cote(entree, 2500, 900).rang
        entames = (("pan", pan, 0.0021), *(("porte", p.rang, 0.1) for p in P.dresser(entree).portes))
        bataille = B.jouer(monter(entree, 2500, 900, graine, moyens_d_une_armee(2500, machines=(pan,)), entames, suivie=True))
        tombes, dits = set(), dits_tombes(bataille)
        for pas, evenements, *_reste in bataille.deroulement:
            neufs = {({"breche": "pan", "porte_brisee": "porte"}[f[0]], f[2]) for f in evenements if f[0] in ("breche", "porte_brisee")}
            vus.update(genre for genre, _rang in neufs)
            tombes |= neufs
            assert dits.get(pas, set()) == tombes, (graine, pas)
    assert vus["pan"] and vus["porte"]


# --- Dans les rues ----------------------------------------------------------------------------------

def test_chacun_reste_dans_sa_rue_sur_son_mur_ou_dehors_et_nul_ne_passe_a_travers():
    """D'un bout à l'autre d'un assaut de Chambéry : dedans on est sur une voie, dehors jamais dans la ville, et l'on ne
    change de lieu qu'à une porte, à une brèche ou à une échelle."""
    entree = chambery(1, 3)
    pan = cote(entree, 3000, 1300).rang
    bataille = monter(entree, 3000, 1300, degats=(("pan", pan, 0.0),), suivie=True)
    place, avant, vus = bataille.assaut.place, {}, Counter()
    while bataille.issue is None and bataille.pas < 700:
        B.jouer(bataille, 1)
        portes = [(p.x, p.y) for p in bataille.assaut.passages_de(1)] + [p.milieu for p in place.pans]
        for t in bataille.troupes:
            if not t.en_champ:
                continue
            if t.lieu == DEDANS:
                # Au milieu de sa rue, ou entre elle et le mur qu'il vient de passer ou d'où il descend.
                carre, _s = place.voies[t.voie].abscisse(t.x, t.y)
                assert carre < 1 or place.pan_proche(t.x, t.y)[0] <= P.COULOIR_M + 1, (bataille.pas, t.identifiant)
            elif t.lieu == DEHORS:
                assert not P.contient(place.cloture, t.x, t.y) or min(math.dist((t.x, t.y), p) for p in portes) < 60
            if avant.get(t.identifiant, t.lieu) != t.lieu:
                vus[avant[t.identifiant], t.lieu] += 1
                assert min(math.dist((t.x, t.y), p) for p in portes) < 60, (bataille.pas, t.identifiant)
            avant[t.identifiant] = t.lieu
    assert vus[DEHORS, DEDANS] >= 3 and vus[MUR, DEDANS] >= 1


def test_nul_n_entre_par_une_porte_fermee():
    bataille = sans_capitaine(ville(1234, 5000), 600, 300)
    troupe, garde = le_camp(bataille, 0)[0], le_camp(bataille, 1, DEDANS)[0]
    motif = refus(bataille, troupe, B.AVANCER, x_m=0.0, y_m=0.0)
    assert motif == "aucun passage n'y mène : il faut une brèche, une porte ouverte ou des échelles"
    # Le défenseur, lui, ouvre ses portes : il sort et rentre quand il veut.
    loin = bataille.assaut.camp
    ordre(bataille, garde, B.AVANCER, x_m=-loin[0], y_m=-loin[1])
    B.jouer(bataille, 200)
    assert garde.lieu == DEHORS
    percee = sans_capitaine(ville(1234, 5000), 600, 300, degats=(("pan", 2, 0.0),))
    ordre(percee, le_camp(percee, 0)[0], B.AVANCER, x_m=0.0, y_m=0.0)


def test_qui_est_entre_ouvre_une_porte_du_dedans_quand_nul_ne_la_garde():
    entree = ville(1234, 5000)
    bataille = sans_capitaine(entree, 600, 300)
    assaut = bataille.assaut
    porte = assaut.portes_de_la_ville()[0]
    troupe = le_camp(bataille, 0)[0]
    assaut._au_noeud(troupe, porte.noeud, 0)
    B.jouer(bataille, 1 + R["ouvrir_une_porte_s"] // REGLES.temps["pas_s"])
    assert assaut.ouvertes[porte.rang] and [f[1:4] for f in faits(bataille)] == [("porte_ouverte", None, porte.rang)]
    assert porte.rang in [p.rang for p in assaut.passages] and assaut.portes[porte.rang] == 1.0


def test_les_maisons_brulent_une_fois_chacune_et_seulement_celles_qui_sont_debout():
    # Le château retient l'assaut : qui n'est pas à sa porte met le feu à la ville.
    entree = chambery(1, 2)
    debout = tuple(range(0, 544, 2))
    breche = (("pan", cote(entree, 4000, 1300).rang, 0.0),)
    bataille = B.jouer(monter(entree, 4000, 1300, degats=breche, maisons=debout, suivie=True))
    brulees = bataille.assaut.brulees
    assert len(brulees) >= 3 and len(set(brulees)) == len(brulees) and set(brulees) <= set(debout)
    assert [f[3] for f in faits(bataille) if f[1] == "feu"] == brulees
    sans = B.jouer(monter(entree, 4000, 1300, degats=breche, maisons=()))
    assert sans.assaut.brulees == [] and sans.issue == bataille.issue
    # Une troupe à l'arrêt brûle de proche en proche, sans revenir sur ce qui a brûlé.
    seule = sans_capitaine(entree, 600, 300, maisons=debout)
    for t in le_camp(seule, 1):
        t.en_champ, t.courage = t.lieu == MUR, 1e9
    seule.assaut._au_noeud(le_camp(seule, 0)[0], seule.assaut.place.coeur, 0)
    B.jouer(seule, math.ceil(3.5 / R["maisons_brulees_par_s"] / REGLES.temps["pas_s"]))
    assert len(seule.assaut.brulees) == len(set(seule.assaut.brulees)) == 3


def test_une_troupe_bouchee_par_les_siens_qui_se_battent_prend_une_autre_rue():
    bataille = sans_capitaine(ville(1234, 5000, muree=False, tours=False), 900, 400)
    assaut, place = bataille.assaut, bataille.assaut.place
    # Une rue mène à un croisement ; au-delà, vers la place, un des nôtres se bat contre qui barre la suivante. On en
    # prend une d'où un autre chemin n'est pas trop long.
    au_coeur, but = place.arbre(place.coeur), assaut._bout(place.coeur)[1:]
    def detour(voie, croisement):
        """Ce que le demi-tour allonge, depuis ce croisement."""
        autre, suivante = voie.i + voie.j - croisement, au_coeur[1][croisement]
        etapes = place.demi_tour(voie, 0.0 if voie.i == croisement else voie.longueur, autre, *but, frozenset({suivante}))
        points = [place.noeuds[croisement], *((x, y) for x, y, _v in etapes or ())]
        return sum(math.dist(a, b) for a, b in zip(points, points[1:])) / (au_coeur[0][croisement] + 45) if etapes else math.inf
    loin = 30.0
    premiere, croisement = min(((v, n) for v in place.voies for n in (v.i, v.j) if v.genre == P.RUE and v.longueur > 45
                                and au_coeur[1][n] not in (None, v.rang) and place.voies[au_coeur[1][n]].longueur > 50
                                and loin + au_coeur[0][n] < v.longueur - loin + au_coeur[0][v.i + v.j - n]),
                               key=lambda choix: (detour(*choix), choix[0].rang))
    seconde = place.voies[au_coeur[1][croisement]]
    eux, (devant, derriere) = le_camp(bataille, 1, DEDANS)[0], le_camp(bataille, 0)[:2]
    for t in bataille.troupes:
        t.en_champ = t in (eux, devant, derriere)
    def poser(t, voie, bout, metres, vers_le_bout=False):
        """À tant de mètres d'un bout de la voie, tourné vers l'autre, ou vers lui."""
        assaut._dans_la_voie(t, voie)
        a, b = (metres, metres + 1.0) if voie.i == bout else (voie.longueur - metres, voie.longueur - metres - 1.0)
        (t.x, t.y), (x2, y2) = voie.point(a), voie.point(b)
        sens = -1.0 if vers_le_bout else 1.0
        t.fx, t.fy, t.route = (x2 - t.x) * sens, (y2 - t.y) * sens, []
    poser(devant, seconde, croisement, devant.demi_profondeur)
    poser(eux, seconde, croisement, devant.profondeur + 8.0, True)
    poser(derriere, premiere, croisement, loin, True)
    eux.courage = devant.courage = 1e9
    ordre(bataille, devant, B.CHARGER, cible=eux.identifiant)
    ordre(bataille, derriere, B.AVANCER, x_m=0.0, y_m=0.0)
    B.jouer(bataille, 1)
    vues = {derriere.voie}
    while bataille.issue is None and bataille.pas < 120 and derriere.route != []:
        B.jouer(bataille, 1)
        vues.add(derriere.voie)
    assert devant.melee and derriere.lieu == DEDANS and math.dist((derriere.x, derriere.y), place.noeuds[place.coeur]) < 1
    assert seconde.rang not in vues and len(vues) >= 3 and bataille.pas * REGLES.temps["pas_s"] > R["attente_s"]


def test_une_charge_arrivee_trop_court_repart_vers_sa_cible():
    """Rendue là où sa cible se tenait, elle ne reste pas plantée à quelques pas d'elle."""
    bataille = sans_capitaine(ville(1234, 5000, muree=False, tours=False), 900, 400)
    assaut, place = bataille.assaut, bataille.assaut.place
    rue = max((v for v in place.voies if v.genre == P.RUE), key=lambda v: (v.longueur, v.rang))
    eux, nous = le_camp(bataille, 1, DEDANS)[0], le_camp(bataille, 0)[0]
    for t in bataille.troupes:
        t.en_champ = t in (eux, nous)
    for t, metres, sens in ((nous, 15.0, 1.0), (eux, 85.0, -1.0)):
        assaut._dans_la_voie(t, rue)
        (t.x, t.y), (x2, y2) = rue.point(metres), rue.point(metres + 1.0)
        t.fx, t.fy = (x2 - t.x) * sens, (y2 - t.y) * sens
    ordre(bataille, nous, B.CHARGER, cible=eux.identifiant)
    B.jouer(bataille, 1)
    nous.route = []
    assert not nous.melee
    B.jouer(bataille, 8)
    assert nous.melee and eux.melee


def test_une_colonne_reste_courte_dans_une_rue_si_nombreuse_soit_elle():
    bataille = monter(ville(555, 9000, muree=False, tours=False), 16000, 1080)
    assert max(t.hommes for t in le_camp(bataille, 0)) > 1000
    fonds = []
    while bataille.issue is None:
        B.jouer(bataille, 5)
        fonds += [t.profondeur for t in le_camp(bataille, 0, DEDANS)]
    assert fonds and max(fonds) <= R["colonne_au_plus_m"] < 60


# --- Le capitaine ----------------------------------------------------------------------------------------

def test_le_guet_garde_le_reste_du_tour_tant_que_nul_n_est_entre():
    bataille = monter(ville(4021, 34000), 1200, 800)
    assaut = bataille.assaut
    guet = [bataille.troupes[i] for i in sorted(assaut.guet)]
    assert len(guet) >= 2
    postes = {t.identifiant: t.pan for t in guet}
    loins = [math.dist(assaut.place.pans[pan].milieu, assaut.camp) for pan in postes.values()]
    assert min(loins) > R["guet_au_dela_m"]
    # Sa part de la garnison grandit avec le mur, jusqu'à en être la moitié.
    assert sum(t.hommes for t in guet) <= R["guet_au_plus"] * sum(t.hommes for t in le_camp(bataille, 1))
    while bataille.issue is None and not le_camp(bataille, 0, DEDANS) and not assaut.passages:
        assert all(t.pan == postes[t.identifiant] for t in guet if t.en_ordre)
        B.jouer(bataille, 1)
    assert bataille.pas > 20


def test_on_ne_sonne_pas_la_retraite_quand_les_siens_tiennent_un_bout_de_rempart():
    bataille = monter(ville(1234, 5000), 1500, 600)
    B.jouer(bataille, 30)
    montent = next(t for t in le_camp(bataille, 0) if t.ordre == B.ESCALADER)
    for t in le_camp(bataille, 0):
        morts = t.hommes // 2
        t.hommes, t.morts = t.hommes - morts, t.morts + morts
        if t is not montent:
            t.franchis = 0.0
    def se_replient():
        return {o.ordre for o in ordres_d_assaut(bataille, 0)} == {B.SE_REPLIER}
    montent.franchis = 0.0
    assert se_replient()
    montent.franchis = 12.0
    assert not se_replient()


def test_la_garnison_chasse_l_assaillant_de_ses_rues_et_ne_le_suit_pas_dans_la_campagne():
    """L'assaut repoussé : qui poursuivait rentre dans la ville, et l'assaut finit dès que l'assaillant est hors de portée."""
    sorties, replis = 0, 0
    for graine in range(6):
        bataille = monter(chambery(), 1500, 1300, graine=graine)
        loin, repli = 0.0, None
        while bataille.issue is None:
            B.jouer(bataille, 1)
            for t in le_camp(bataille, 1, DEHORS):
                sorties += 1
                loin = max(loin, bataille.assaut.place.pan_proche(t.x, t.y)[0])
            if repli is None and any(t.ordre == B.SE_REPLIER for t in le_camp(bataille, 0)):
                repli = bataille.pas
        # Un ordre court jusqu'au prochain tour du capitaine : c'est ce qu'une troupe peut faire de chemin entre-temps.
        assert loin < 60, (graine, loin)
        if repli is not None:
            replis += 1
            assert bataille.pas - repli < 200, (graine, repli, bataille.pas)
    assert sorties and replis


def test_une_armee_immense_prend_une_ville_ouverte_sans_se_boucher_dans_ses_rues():
    for hommes in (9000, 20000):
        bataille = B.jouer(monter(ville(555, 12000, muree=False, tours=False), hommes, 1400))
        assert bataille.issue["vainqueur"] == 0 and bataille.pas < 700, (hommes, bataille.pas)


def test_le_coeur_tenu_ou_le_nombre_fait_perdre_courage_a_qui_defend_encore():
    bataille = sans_capitaine(ville(1234, 5000, muree=False, tours=False), 2400, 300)
    assaut, place = bataille.assaut, bataille.assaut.place
    for t in le_camp(bataille, 1):
        assaut._au_noeud(t, place.portes[1].noeud, 0)
    gardienne = le_camp(bataille, 0)[0]
    assaut._au_noeud(gardienne, place.coeur, 0)
    B.jouer(bataille, R["coeur_a_tenir_s"] // REGLES.temps["pas_s"] - 1)
    assert not assaut.submerges and all(t.peur < 0.05 for t in le_camp(bataille, 1))
    B.jouer(bataille, 12)
    assert assaut.coeur_tenu_s > R["coeur_a_tenir_s"] and all(t.peur > 0.3 for t in le_camp(bataille, 1))


def test_une_poignee_d_hommes_sur_la_place_n_effraie_pas_une_garnison_entiere():
    bataille = sans_capitaine(ville(1234, 5000, muree=False, tours=False), 2400, 1300)
    assaut, place = bataille.assaut, bataille.assaut.place
    for t in le_camp(bataille, 1):
        assaut._au_noeud(t, place.portes[1].noeud, 0)
    entrees = le_camp(bataille, 0)[:3]
    assaut._au_noeud(entrees[0], place.coeur, 0)
    B.jouer(bataille, 2 * R["coeur_a_tenir_s"] // REGLES.temps["pas_s"])
    assert entrees[0].hommes < R["coeur_tenu_a"] * 1300 < sum(t.hommes for t in entrees)
    assert assaut.coeur_tenu_s == 0 and all(t.peur < 0.05 for t in le_camp(bataille, 1))
    # Les suivantes entrées, la place est prise.
    for t in entrees[1:]:
        assaut._au_noeud(t, place.coeur, 1)
    B.jouer(bataille, 4)
    assert assaut.coeur_tenu_s == 4 * REGLES.temps["pas_s"]


def test_une_garnison_reduite_a_peu_d_hommes_en_ordre_se_tient_pour_battue():
    bataille = sans_capitaine(ville(1234, 5000), 600, 1300)
    assaut = bataille.assaut
    assaut._au_noeud(le_camp(bataille, 0)[0], assaut.place.coeur, 0)
    vus = {}
    for part in (R["garnison_brisee_a"] + 0.05, R["garnison_brisee_a"] - 0.05):
        for t in le_camp(bataille, 1):
            t.hommes = int(t.hommes_au_depart * part)
        B.jouer(bataille, 1)
        vus[part > R["garnison_brisee_a"]] = assaut.submerges
    assert vus == {True: False, False: True}


def test_une_troupe_garde_le_chateau_qui_se_ferme_et_n_en_sort_pas():
    sans = monter(chambery(1, 0), 3300, 1311)
    assert sans.assaut.garde is None and not any(sans.assaut.au_chateau(t) for t in sans.troupes)
    bataille = monter(chambery(1, 3), 3300, 1311)
    assaut, garde = bataille.assaut, bataille.troupes[bataille.assaut.garde]
    pas = 0
    while bataille.issue is None and assaut.chateau_clos():
        assert garde.camp == 1 and assaut.au_chateau(garde) and garde.en_ordre, bataille.pas
        pas += bool(le_camp(bataille, 0, DEDANS))
        B.jouer(bataille, 1)
    assert pas > 100


def test_quelques_troupes_vont_a_la_porte_du_chateau_et_les_autres_tiennent_la_ville():
    entree = chambery(1, 5)
    breche = (("pan", cote(entree, 3300, 1311).rang, 0.0),)
    bataille, vues = monter(entree, 3300, 1311, 0, moyens_d_une_armee(3300, belier=False), breche), Counter()
    porte = bataille.assaut.place.porte_du_chateau.rang
    while bataille.issue is None:
        B.jouer(bataille, 1)
        vues[sum(t.ordre == B.ENFONCER and t.ocible == porte for t in le_camp(bataille, 0))] += 1
    assert max(vues) == vues.most_common(1)[0][0] == REGLES.capitaine_d_assaut["troupes_au_chateau"]


def test_sous_les_murs_et_dans_les_rues_on_presse_le_pas():
    def chemins(allure):
        regles = copy.deepcopy(REGLES)
        regles.assaut["allure_pressee"] = allure
        bataille = sans_capitaine(ville(77, 9000), 600, 300, regles=regles)
        assaut, (dehors, dedans) = bataille.assaut, le_camp(bataille, 0)[:2]
        assaut._au_noeud(dedans, assaut.place.portes[0].noeud, 0)
        for t in le_camp(bataille, 1):
            t.en_champ = False
        pan = assaut.place.pans[assaut.cote]
        ordre(bataille, dehors, B.AVANCER, x_m=assaut.camp[0] - 150 * pan.nx, y_m=assaut.camp[1] - 150 * pan.ny)
        coeur = assaut.place.noeuds[assaut.place.coeur]
        ordre(bataille, dedans, B.AVANCER, x_m=coeur[0], y_m=coeur[1])
        points = [(t.x, t.y) for t in (dehors, dedans)]
        B.jouer(bataille, 3)
        return [math.dist(point, (t.x, t.y)) for point, t in zip(points, (dehors, dedans))]
    lents, presses = chemins(1.0), chemins(1.5)
    assert all(lent > 5 and presse == pytest.approx(1.5 * lent, rel=0.1) for lent, presse in zip(lents, presses)), (lents, presses)


# --- Les ordres, du joueur comme du capitaine ----------------------------------------------------------------

def test_chaque_ordre_refuse_dit_pourquoi():
    bataille = sans_capitaine(chambery(1, 3), 600, 300, moyens=Moyens(0, 1), degats=(("pan", 3, 0.0), ("porte", 0, 0.0)))
    nous, eux = le_camp(bataille, 0)[0], le_camp(bataille, 1)[0]
    chateau, pans = bataille.assaut.place.porte_du_chateau.rang, len(bataille.assaut.place.pans)
    attendus = [
        (nous, B.GARNIR, 1, "seuls les défenseurs garnissent les murs"),
        (eux, B.ESCALADER, 1, "seul l'assaillant escalade les murs"),
        (nous, B.ESCALADER, pans, "ce pan de mur n'existe pas"),
        (nous, B.ESCALADER, 3, "ce pan est percé : on passe par la brèche"),
        (nous, B.ESCALADER, 1, "il ne reste plus d'échelles"),
        (eux, B.ENFONCER, 1, "seul l'assaillant enfonce les portes"),
        (nous, B.ENFONCER, 9, "cette porte n'existe pas"),
        (nous, B.ENFONCER, 0, "cette porte est déjà ouverte"),
        (nous, B.ENFONCER, chateau, "cette porte ne s'aborde pas de ce côté"),
    ]
    for troupe, nom, cible, motif in attendus:
        assert refus(bataille, troupe, nom, cible=cible) == motif
    entree = ville(1234, 5000)
    sur_le_roc = sans_capitaine(entree, 600, 300, place=sur_un_escarpement(entree, {2}))
    assert refus(sur_le_roc, le_camp(sur_le_roc, 0)[0], B.ESCALADER, cible=2) == "la pente est trop raide devant ce pan"
    ouverte = sans_capitaine(ville(1234, 5000, muree=False, tours=False), 600, 300)
    assert refus(ouverte, le_camp(ouverte, 0)[0], B.ESCALADER, cible=0) == "cette ville n'a pas de murs"
    entame = sans_capitaine(entree, 600, 300)
    entame.assaut._au_noeud(le_camp(entame, 0)[0], entame.assaut.place.coeur, 0)
    assert refus(entame, le_camp(entame, 0)[0], B.ESCALADER, cible=0) == "cette troupe est déjà dans la ville"


def test_le_joueur_defend_par_les_memes_ordres_et_le_capitaine_lui_laisse_ses_troupes():
    bataille = monter(ville(1234, 5000), 900, 400, commandes=("capitaine", "joueur"), suivie=True)
    reserve = next(t for t in le_camp(bataille, 1) if t.reserve)
    pan = bataille.assaut.par_distance(bataille.assaut.camp)[-1].rang
    ordre(bataille, reserve, B.GARNIR, cible=pan)
    B.jouer(bataille, 150)
    assert reserve.lieu == MUR and reserve.pan == pan
    assert {ligne["de"] for ligne in bataille.ordres if ligne["troupe"] == reserve.identifiant} == {"joueur"}


# --- Le même résultat, et la conservation ------------------------------------------------------------------------

def texte(bataille):
    return json.dumps(B.document_de_la_bataille(bataille), sort_keys=True, separators=(",", ":"))


def test_la_meme_graine_rend_le_meme_assaut_d_un_trait_pas_a_pas_ou_rejoue():
    entree, montage = chambery(1, 3), dict(degats=(("pan", 9, 0.3),), maisons=tuple(range(0, 544, 3)), suivie=True)
    entiere = B.jouer(monter(entree, 2500, 1200, 3, **montage))
    morceaux = monter(entree, 2500, 1200, 3, **montage)
    while morceaux.issue is None:
        B.jouer(morceaux, 7)
    assert texte(morceaux) == texte(entiere) == texte(B.rejouer(entiere))
    assert texte(B.jouer(monter(entree, 2500, 1200, 4, **montage))) != texte(entiere)


def test_nul_homme_ne_se_perd_et_le_document_dit_ou_est_chacun():
    entree = ville(1234, 5000)
    bataille = B.jouer(monter(entree, 1800, 600, suivie=True))
    for _pas, _faits, troupes, _place in bataille.deroulement:
        for photo, t in zip(troupes, bataille.troupes):
            hommes, morts, blesses, fuyards = photo[7:11]
            assert min(hommes, morts, blesses, fuyards) >= 0 and hommes + morts + blesses + fuyards == t.hommes_au_depart
    document = json.loads(texte(bataille))
    assert document["champ"]["place"]["pans"] and {t["origine"] for t in document["troupes"]} == set(B.ARMES)
    moyens = moyens_d_une_armee(1800)
    regles = bataille.regles.assaut
    assert document["assaut"] == {"camp": bataille.assaut.cote, "cote": bataille.assaut.cote, "echelles": moyens.echelles, "beliers": moyens.beliers, "machines": list(moyens.machines),
                                  "machine_tire_tous_les_pas": regles["machine_tire_tous_les_pas"], "coeur_a_tenir_s": regles["coeur_a_tenir_s"]}
    lieux = Counter()
    for pas in document["deroulement"]:
        assert set(pas["place"]) == {"degats", "ouvertes", "echelles", "brulees", "coeur_tenu_s"}
        for t in pas["troupes"]:
            lieux[t["lieu"]] += 1
            assert (t["voie"] is not None) == (t["lieu"] == DEDANS) and (t["pan"] is not None) >= (t["lieu"] == MUR)
    assert all(lieux[lieu] for lieu in (DEHORS, DEDANS, MUR))


def test_sans_place_le_document_ne_dit_rien_d_un_assaut():
    """Une bataille en rase campagne garde la forme que l'écran connaît."""
    from sim.tests.test_bataille import monter as en_campagne, texte as document
    lu = json.loads(document(B.jouer(en_campagne(2, suivie=True))))
    assert "place" not in lu["champ"] and "place" not in lu["deroulement"][0]
    assert not {"lieu", "voie", "pan", "echelles", "franchis"} & set(lu["deroulement"][0]["troupes"][0])
    assert "origine" not in lu["troupes"][0] and "assaut" not in lu


# --- Les réponses figées ---------------------------------------------------------------------

def reponse_figee():
    """Un assaut de Chambéry où tout arrive : le pan 9 près de tomber, la Porte Reine entamée, une maison sur deux debout.
    Le joueur place deux de ses troupes, puis rend la défense à son capitaine."""
    porte = next(p for p in P.dresser(chambery()).portes if p.nom == "Porte Reine")
    bataille = monter(chambery(), 2000, 900, 6, moyens_d_une_armee(2000, machines=(9, 9)), (("pan", 9, 0.0015), ("porte", porte.rang, 0.152)),
                      tuple(range(0, 544, 2)), ("capitaine", "joueur"), suivie=True)
    a_pied = [t for t in bataille.camp_de(1) if t.arme == B.PIETONS]
    ordre(bataille, a_pied[0], "garnir", cible=10)
    x, y = bataille.champ.place.noeuds[bataille.champ.place.coeur]
    ordre(bataille, a_pied[-1], "avancer", x_m=x, y_m=y)
    B.jouer(bataille, 30)
    bataille.camps = tuple(replace(camp, commande=B.CAPITAINE) for camp in bataille.camps)
    for t in bataille.camp_de(1):
        t.du_joueur = False
    return B.document_de_la_bataille(B.jouer(bataille))


def ville_tracee_figee():
    """Devant une ville que le jeu ne dessine pas, un assaut qui va commencer, un mur déjà par terre : tout ce que
    l'écran a pour la dresser."""
    return B.document_de_la_bataille(monter(replace(ville(77, 5000), nom=None), 1200, 700, degats=(("pan", 3, 0.0),)))


def _figer_en_texte(reponse=reponse_figee):
    return json.dumps(reponse(), ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"


def test_la_reponse_figee_est_celle_du_moteur():
    """Elle se refait par `python3 -c "from sim.tests.test_assaut import figer; figer()"`, depuis `jeu/`."""
    assert FIGEE.stat().st_size <= 1_000_000
    figee = json.loads(FIGEE.read_text(encoding="utf-8"))
    assert figee == json.loads(_figer_en_texte())
    assert figee["etat"] == "finie" and figee["issue"]["vainqueur"] == 0 and figee["champ"]["place"]["nom"] == "Chambéry"
    assert {f["genre"] for p in figee["deroulement"] for f in p["faits"]} >= {
        "escalade", "breche", "porte_brisee", "porte_ouverte", "feu", "deroute", "ralliement", "sortie"}
    assert {o["ordre"] for o in figee["ordres"]} >= {"garnir", "escalader", "enfoncer", "avancer"}
    assert {o["de"] for o in figee["ordres"]} == {"joueur", "capitaine"}


def test_la_ville_tracee_figee_est_celle_du_moteur():
    """Elle se refait avec l'autre. Elle a de tout ce qu'une telle ville peut avoir : des maisons, un ruisseau, une
    colline, un bois."""
    figee = json.loads(TRACEE.read_text(encoding="utf-8"))
    assert figee == json.loads(_figer_en_texte(ville_tracee_figee))
    champ = figee["champ"]
    place = champ["place"]
    assert place["nom"] is None and not place["dessinee"] and place["muree"] and len(place["maisons"]) > 100
    assert champ["eau"] and champ["collines"] and champ["bois"] and figee["etat"] == "rencontre"


def figer():
    FIGEE.write_text(_figer_en_texte(), encoding="utf-8", newline="\n")
    TRACEE.write_text(_figer_en_texte(ville_tracee_figee), encoding="utf-8", newline="\n")
