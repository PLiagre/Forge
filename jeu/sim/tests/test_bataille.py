"""La bataille (`sim/bataille.py`, `sim/champ.py`, `sim/capitaine.py`, `data/bataille.toml`).

Chaque effet a son témoin : la même bataille, à graines égales, sans la cause.
Les montages à la main posent les troupes où le test les veut et se jouent sans
capitaine.
"""
import copy
import json
import tomllib
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pytest

import sim.constants as c
from sim import bataille as B, champ as C
from sim.world import World

FIGEE = Path(__file__).resolve().parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/bataille-graine0.json"
CHAMBERY, SAVOIE, VOISIN, COTE_DU_VOISIN = 10433, "grande-12", "plausible-10422-0", 10422
REGLES = B.charger_regles()
CONTEXTE = {"identifiant": 0, "tick": 40, "date": c.date_de_tick(40), "cell_id": CHAMBERY, "rang": 0, "guerre": 5}
PIETONS, TIREURS, CAVALIERS = B.PIETONS, B.TIREURS, B.CAVALIERS


@lru_cache(maxsize=None)
def monde():
    return World.charger(rng_seed=0)


def champ_a_la_main(**formes):
    return C.faire_champ(regles=REGLES.champ, **formes)


PLAT = champ_a_la_main()


def armee(identifiant=0, pietons=0, tireurs=0, cavaliers=0, faim=0.0, fatigue=0.0):
    return B.ArmeeEngagee(identifiant, {"pietons": pietons, "tireurs": tireurs, "cavaliers": cavaliers}, faim, fatigue)


def armee_de_plaine(identifiant, hommes, **etat):
    par_arme, _lieux = B.repartir_les_armes(((1, 0, hommes),), lambda _cell: "plaine", REGLES)
    return B.ArmeeEngagee(identifiant, par_arme, **etat)


def monter(graine=0, champ=PLAT, hommes=(1000, 1000), competences=(5, 5), commandes=("capitaine", "capitaine"),
           armees=None, suivie=False, **etat_de_l_assaillant):
    armees = armees or (armee_de_plaine(0, hommes[0], **etat_de_l_assaillant), armee_de_plaine(1, hommes[1]))
    camps = tuple(B.Camp(f"maison-{i}", B.ROLES[i], competences[i], (armees[i],), commandes[i]) for i in (0, 1))
    return B.preparer(CONTEXTE, camps, champ, graine, REGLES, suivie)


def victoires(camp, graines, **montage):
    return sum(B.jouer(monter(graine, **montage)).issue["vainqueur"] == camp for graine in range(graines))


def texte(bataille, depuis=0):
    return json.dumps(B.document_de_la_bataille(bataille, depuis), sort_keys=True, separators=(",", ":"))


def poser(troupe, x, y, fx, fy):
    troupe.x, troupe.y, troupe.fx, troupe.fy = float(x), float(y), float(fx), float(fy)
    troupe.former()


def montage(assaillant, defenseur, graine=0, champ=PLAT):
    """Une bataille sans capitaine, dont le test pose les troupes."""
    bataille = monter(graine, champ, armees=(armee(0, **assaillant), armee(1, **defenseur)), suivie=True)
    bataille.rejeu = True
    return bataille


def ordre(bataille, troupe, nom, **champs):
    refus = B.ordonner(bataille, troupe.camp, [B.Ordre(troupe.identifiant, nom, **champs)], "joueur")
    assert refus == [], refus


def faits(bataille):
    return Counter(f[0] for _pas, liste, _troupes in bataille.deroulement for f in liste)


# --- Le champ et les armes ----------------------------------------------------------

def test_le_meme_lieu_garde_son_relief_ses_bois_et_son_eau():
    fiche = monde().carte[CHAMBERY]
    jours = [C.champ_du_lieu(fiche, CHAMBERY, 0, jour) for jour in range(1, 366, 7)]
    assert len({(champ.collines, champ.bois, champ.eau) for champ in jours}) == 1 and jours[0].collines
    assert {champ.saison for champ in jours} == set(C.SAISONS) and len({champ.sol for champ in jours}) > 1
    autre = C.champ_du_lieu(fiche, CHAMBERY, 1, 1)
    assert autre.collines != jours[0].collines
    document = jours[0].en_document()
    assert len(document["altitudes_m"]) == document["colonnes"] * document["lignes"] == 21 * 13
    # Le ruisseau, quand il y en a, va du sud au nord sans passer au milieu.
    ruisseaux = [C.champ_du_lieu(monde().carte[cell], cell, 0, 100).eau for cell in sorted(monde().cells)[:80]]
    ruisseaux = [eau for eau in ruisseaux if eau is not None]
    assert ruisseaux
    for _largeur, points in ruisseaux:
        assert points[0][1] == -600 and points[-1][1] == 600 and all(abs(x) > 50 for x, _y in points)


def test_les_armes_se_repartissent_par_le_relief_du_lieu_sans_perdre_un_homme():
    reliefs = {1: "plaine", 2: "montagne"}
    par_arme, lieux = B.repartir_les_armes(((1, 0, 101), (2, 3, 99)), reliefs.get, REGLES)
    assert sum(par_arme.values()) == 200 and all(isinstance(n, int) for n in par_arme.values())
    assert par_arme == {"pietons": 64 + 60, "tireurs": 25 + 35, "cavaliers": 12 + 4}
    assert {arme: sum(h for _c, _r, h in valeurs) for arme, valeurs in lieux.items()} == par_arme
    assert lieux["cavaliers"] == ((1, 0, 12), (2, 3, 4))


@pytest.mark.parametrize("hommes", [(1, 1), (500, 450), (1000, 1000), (10000, 10000), (30000, 500)])
def test_le_deploiement_ne_chevauche_rien_et_ne_depasse_pas_le_champ(hommes):
    bataille = monter(hommes=hommes)
    troupes = bataille.troupes
    for camp in (0, 1):
        assert sum(t.hommes for t in bataille.camp_de(camp)) == hommes[camp]
        assert len(bataille.camp_de(camp)) <= REGLES.troupes["troupes_maximum"]
    for i, a in enumerate(troupes):
        assert a.hommes >= 1 and abs(a.x) + a.demi_front <= 1000 and abs(a.y) <= 600
        for b in troupes[i + 1:]:
            assert (abs(a.x - b.x) >= a.demi_front + b.demi_front - 1e-6
                    or abs(a.y - b.y) >= a.demi_profondeur + b.demi_profondeur - 1e-6), (a.identifiant, b.identifiant)


# --- Le même résultat, et la conservation ---------------------------------------------

def test_la_meme_graine_et_les_memes_ordres_rendent_le_meme_document():
    bataille = B.jouer(monter(3, suivie=True, commandes=("joueur", "capitaine")))
    assert texte(bataille) == texte(B.jouer(monter(3, suivie=True, commandes=("joueur", "capitaine"))))
    assert texte(B.rejouer(bataille)) == texte(bataille) and {o["de"] for o in bataille.ordres} == {"capitaine"}
    assert texte(B.jouer(monter(4, suivie=True, commandes=("joueur", "capitaine")))) != texte(bataille)


def test_pas_a_pas_ou_d_un_trait_et_copiee_au_milieu():
    entiere = B.jouer(monter(5, suivie=True))
    morceaux = monter(5, suivie=True)
    B.jouer(morceaux, 100)
    copie = copy.deepcopy(morceaux)
    while morceaux.issue is None:
        B.jouer(morceaux, 1)
    assert texte(morceaux) == texte(entiere) == texte(B.jouer(copie))
    # Un ordre du joueur en cours de route se rejoue.
    joueur = monter(5, suivie=True)
    B.jouer(joueur, 20)
    ordre(joueur, joueur.troupes[0], "tenir", face=(1, 1), front_m=30)
    B.jouer(joueur)
    assert texte(B.rejouer(joueur)) == texte(joueur) != texte(entiere)


def test_chaque_homme_est_compte_a_chaque_pas():
    bataille = monter(1)
    total = sum(t.hommes_au_depart for t in bataille.troupes)
    while bataille.issue is None:
        B.jouer(bataille, 1)
        for t in bataille.troupes:
            assert min(t.hommes, t.morts, t.blesses, t.fuyards) >= 0
            assert t.hommes + t.morts + t.blesses + t.fuyards == t.hommes_au_depart
    comptes = B.bilan(bataille)["camps"]
    assert sum(camp[n] for camp in comptes for n in ("morts", "blesses", "fuyards", "restent")) == total == 2000
    for camp in comptes:
        for armee_du_bilan in camp["armees"]:
            for nom in ("morts", "restent"):
                assert armee_du_bilan[nom] == camp[nom] == sum(a[nom] for a in armee_du_bilan["armes"].values())
    assert sum(camp["morts"] for camp in comptes) > 0


def test_le_document_sert_les_pas_demandes():
    suivie, muette = B.jouer(monter(2, suivie=True)), B.jouer(monter(2))
    document = B.document_de_la_bataille(suivie)
    assert [p["pas"] for p in document["deroulement"]] == list(range(suivie.pas + 1))
    assert [p["pas"] for p in B.document_de_la_bataille(suivie, suivie.pas - 3)["deroulement"]] == \
        [suivie.pas - 2, suivie.pas - 1, suivie.pas]
    courte = B.document_de_la_bataille(muette)
    assert [p["pas"] for p in courte["deroulement"]] == [0, muette.pas]
    assert courte["deroulement"][-1] == document["deroulement"][-1] and courte["issue"] == document["issue"]
    assert document["etat"] == "finie" and B.document_de_la_bataille(monter())["etat"] == "rencontre"
    assert document["camps"][0]["chef"] == {"personnage": None, "guerre": 5}


# --- Le calibrage ----------------------------------------------------------------

TAILLES = (300, 600, 1000, 1500, 2500)


def _forces_egales(graines):
    """Autant de batailles, de 300 à 2500 hommes par camp, sur des champs de vrais lieux, à tous les jours de l'année."""
    cellules = sorted(monde().cells)
    gagnees = Counter()
    for graine in range(graines):
        cell = cellules[graine * 3 % len(cellules)]
        champ = C.champ_du_lieu(monde().carte[cell], cell, 0, graine * 37 % 365 + 1)
        hommes = TAILLES[graine % len(TAILLES)]
        gagnees[B.jouer(monter(graine, champ, (hommes, hommes))).issue["vainqueur"]] += 1
    return gagnees


def test_a_forces_egales_aucun_camp_n_est_favori_sur_quarante_batailles():
    gagnees = _forces_egales(40)
    assert gagnees[0] + gagnees[1] == 40 and max(gagnees.values()) <= 28, gagnees


@pytest.mark.longue
def test_a_forces_egales_aucun_camp_n_en_gagne_plus_de_six_sur_dix():
    gagnees = _forces_egales(200)
    assert gagnees[0] + gagnees[1] == 200 and max(gagnees.values()) <= 120, gagnees


def test_le_hasard_seul_fait_gagner_tantot_l_un_tantot_l_autre():
    assert 0 < victoires(0, 20) < 20


@pytest.mark.parametrize("hommes, au_moins", [((1500, 1000), 32), ((1000, 1500), 32), ((2000, 1000), 38)])
def test_le_nombre_l_emporte(hommes, au_moins):
    assert victoires(0 if hommes[0] > hommes[1] else 1, 40, hommes=hommes) >= au_moins


def test_le_defenseur_en_haut_d_une_pente_gagne_nettement_plus():
    montagne = champ_a_la_main(collines=((0.0, 600.0, 450.0, 130.0),))
    assert montagne.altitude(0, 200) - montagne.altitude(0, -200) > 40
    plat, pente = victoires(1, 50), victoires(1, 50, champ=montagne)
    assert pente >= plat + 10, (plat, pente)


@pytest.mark.parametrize("obstacle", [
    {"bois": ((0.0, -30.0, 90.0),)},
    {"eau": (10.0, ((-300.0, -50.0), (300.0, -50.0)))},
    {"sol": "boue"},
])
def test_un_bois_un_ruisseau_ou_la_boue_brisent_une_charge(obstacle):
    def charge(champ):
        bataille = montage({"cavaliers": 50}, {"tireurs": 80}, champ=champ)
        cavaliers, tireurs = bataille.troupes
        tireurs.traits = 0
        poser(cavaliers, 0, -200, 0, 1)
        poser(tireurs, 0, 0, 0, -1)
        ordre(bataille, cavaliers, "charger", cible=tireurs.identifiant)
        B.jouer(bataille, 25)
        assert cavaliers.attitude in ("melee", "deroute") or tireurs.attitude == "deroute"
        return faits(bataille)

    assert charge(PLAT)["choc"] == 1
    assert charge(champ_a_la_main(**obstacle))["choc"] == 0


def _pas_avant_la_deroute(graine, de_flanc):
    bataille = montage({"pietons": 240}, {"pietons": 120}, graine)
    face_a_face, seconde, cible = bataille.troupes
    poser(cible, 0, 0, 0, -1)
    poser(face_a_face, 0, -cible.profondeur - 1, 0, 1)
    if de_flanc:
        poser(seconde, cible.demi_front + seconde.demi_profondeur + 1, 0, -1, 0)
    else:
        poser(seconde, 0, -60, 0, 1)
    while not cible.en_deroute and bataille.pas < 400:
        B.jouer(bataille, 1)
    return bataille.pas


def test_de_front_et_de_flanc_une_troupe_rompt_bien_plus_vite():
    de_flanc = sum(_pas_avant_la_deroute(g, True) for g in range(8))
    de_front = sum(_pas_avant_la_deroute(g, False) for g in range(8))
    assert de_flanc < 0.6 * de_front, (de_flanc, de_front)


def _avec_cavaliers_du_joueur(graine, de_flanc):
    """600 piétons contre 500 et 100 cavaliers du joueur, qui les tient ou les mène au flanc."""
    bataille = monter(graine, armees=(armee(0, pietons=600), armee(1, pietons=500, cavaliers=100)),
                      commandes=("capitaine", "joueur"))
    cavaliers = [t for t in bataille.camp_de(1) if t.arme == CAVALIERS]
    for t in cavaliers:
        ordre(bataille, t, "tenir")
    if de_flanc:
        while bataille.issue is None and not any(t.melee for t in bataille.troupes):
            B.jouer(bataille, 1)

        def bout(t):
            ennemis = [e for e in bataille.camp_de(0) if e.en_ordre]
            return (max if t.x > 0 else min)(ennemis, key=lambda e: e.x)

        for t in cavaliers:
            ordre(bataille, t, "avancer", x_m=bout(t).x + (90 if t.x > 0 else -90), y_m=bout(t).y - 30)
        B.jouer(bataille, 12)
        for t in cavaliers:
            if t.en_ordre and bataille.issue is None:
                ordre(bataille, t, "charger", cible=bout(t).identifiant)
    return B.jouer(bataille).issue["vainqueur"]


def test_une_charge_de_flanc_ordonnee_par_le_joueur_change_l_issue():
    tenus = [_avec_cavaliers_du_joueur(g, False) for g in range(10)]
    menes = [_avec_cavaliers_du_joueur(g, True) for g in range(10)]
    assert tenus.count(1) <= 2 and menes.count(1) >= 8, (tenus, menes)


def _poussee(hommes_du_sud, hommes_du_nord):
    """Le déplacement de la ligne de contact vers le nord après cinq minutes, à front égal."""
    bataille = montage({"pietons": 120}, {"pietons": 120})
    sud, nord = bataille.troupes
    for t, hommes in ((sud, hommes_du_sud), (nord, hommes_du_nord)):
        t.hommes = t.hommes_au_depart = hommes
        t.files, t.courage = 20, 1e9
    poser(sud, 0, 0, 0, 1)
    poser(nord, 0, 0, 0, -1)
    sud.y, nord.y = -sud.demi_profondeur - 0.5, nord.demi_profondeur + 0.5
    avant = (sud.y + sud.demi_profondeur + nord.y - nord.demi_profondeur) / 2
    B.jouer(bataille, 60)
    assert sud.melee and nord.melee
    return (sud.y + sud.demi_profondeur + nord.y - nord.demi_profondeur) / 2 - avant


def test_la_profondeur_fait_reculer_la_ligne():
    assert _poussee(200, 100) > 5
    assert _poussee(100, 200) < -5
    assert abs(_poussee(200, 200)) < 1.5


def _charge_sur(cible_arme, face):
    bataille = montage({"cavaliers": 50}, {cible_arme: 120 if cible_arme == "pietons" else 80})
    cavaliers, cible = bataille.troupes
    cible.traits = 0
    poser(cavaliers, 0, -200, 0, 1)
    poser(cible, 0, 0, *face)
    ordre(bataille, cible, "tenir", face=face)
    ordre(bataille, cavaliers, "charger", cible=cible.identifiant)
    B.jouer(bataille, 30)
    return bataille, cavaliers, cible


def test_une_charge_se_brise_sur_des_piques_arretees_de_front():
    bataille, cavaliers, piques = _charge_sur("pietons", (0, -1))
    assert faits(bataille)["piques"] == 1 and faits(bataille)["choc"] == 0
    assert cavaliers.fuyards > 0 and faits(bataille)["deroute"] == 1 and not piques.en_deroute
    assert cavaliers.morts + cavaliers.blesses > piques.morts + piques.blesses


@pytest.mark.parametrize("cible_arme, face", [("tireurs", (0, -1)), ("pietons", (1, 0))])
def test_une_charge_rompt_des_tireurs_ou_un_flanc(cible_arme, face):
    bataille, cavaliers, cible = _charge_sur(cible_arme, face)
    assert faits(bataille)["choc"] == 1 and cible.fuyards > 0 and not cavaliers.en_deroute
    assert cible.morts + cible.blesses > cavaliers.morts + cavaliers.blesses


def _touches_par_le_tir(maniere):
    total = 0
    for graine in range(30):
        bataille = montage({"tireurs": 80}, {"tireurs": 80}, graine)
        tireurs, cible = bataille.troupes
        cible.traits, cible.courage = 0, 1e9
        face = (1, 0) if maniere == "de flanc" else (0, -1)
        poser(tireurs, 0, 0, 0, 1)
        poser(cible, 0, 120, *face)
        if maniere == "en marche":
            ordre(bataille, cible, "avancer", x_m=400, y_m=120)
            cible.en_marche, cible.fx, cible.fy = True, 0.0, -1.0
        else:
            ordre(bataille, cible, "tenir", face=face)
        ordre(bataille, tireurs, "tirer", cible=cible.identifiant)
        B.jouer(bataille, 6)
        total += cible.morts + cible.blesses
    return total


def test_les_pavois_couvrent_des_tireurs_arretes_face_au_tir():
    arretes = _touches_par_le_tir("arretes")
    assert arretes > 0
    for temoin in ("en marche", "de flanc"):
        assert arretes <= 0.6 * _touches_par_le_tir(temoin), temoin


@pytest.mark.parametrize("handicap", [{"fatigue": 0.6}, {"faim": 0.8}, {"competences": (2, 5)}])
def test_la_fatigue_la_faim_et_un_mauvais_chef_font_perdre(handicap):
    temoin, diminue = victoires(0, 40), victoires(0, 40, **handicap)
    assert diminue <= temoin - 8, (temoin, diminue)


def test_les_pertes_et_la_duree_sont_plausibles():
    du_vainqueur, du_vaincu, minutes = [], [], []
    for graine in range(40):
        bataille = B.jouer(monter(graine))
        camps = B.bilan(bataille)["camps"]
        vainqueur = bataille.issue["vainqueur"]
        du_vainqueur.append((camps[vainqueur]["morts"] + camps[vainqueur]["blesses"]) / 1000)
        du_vaincu.append((camps[1 - vainqueur]["morts"] + camps[1 - vainqueur]["blesses"]) / 1000)
        assert camps[1 - vainqueur]["fuyards"] > 0
        minutes.append(bataille.pas * bataille.regles.temps["pas_s"] / 60)
    assert 0.05 <= sum(du_vainqueur) / 40 <= 0.15, sum(du_vainqueur) / 40
    assert 0.15 <= sum(du_vaincu) / 40 <= 0.35, sum(du_vaincu) / 40
    assert 12 <= sorted(minutes)[20] <= 60 and max(minutes) <= 90, sorted(minutes)


def test_le_capitaine_ne_redonne_pas_un_ordre_en_cours():
    bataille = monter(0)
    lus = 0
    while bataille.issue is None:
        en_cours = [(t.ordre, t.ox, t.oy, t.ocible) for t in bataille.troupes]
        B.jouer(bataille, 1)
        for ligne in bataille.ordres[lus:]:
            assert tuple(ligne[nom] for nom in ("ordre", "x_m", "y_m", "cible")) != en_cours[ligne["troupe"]], ligne
        lus = len(bataille.ordres)
    assert 0 < lus < 40 * len(bataille.troupes)


# --- Les refus ------------------------------------------------------------------

def test_chaque_ordre_refuse_dit_pourquoi_et_ne_va_pas_au_journal():
    bataille = monter(0)
    pietons, tireurs = (next(t for t in bataille.camp_de(0) if t.arme == arme) for arme in (PIETONS, TIREURS))
    ennemi = bataille.camp_de(1)[0]
    moi, lui = pietons.identifiant, ennemi.identifiant
    avancer = {"troupe": moi, "ordre": "avancer", "x_m": 0, "y_m": 0}
    cas = [
        ("tenir", "champs"),
        ({"troupe": moi, "ordre": "tenir", "solde": 1}, "champs"),
        ({"troupe": moi, "ordre": "fuir"}, "ordre inconnu : reçu 'fuir'"),
        ({"troupe": moi, "ordre": "tenir", "cible": lui}, "inattendus"),
        ({"troupe": "0", "ordre": "tenir"}, "troupe : entier attendu"),
        ({"troupe": 999, "ordre": "tenir"}, "cette troupe n'existe pas"),
        ({"troupe": lui, "ordre": "tenir"}, "cette troupe n'est pas à vous"),
        ({"troupe": moi, "ordre": "avancer"}, "x_m et y_m sont attendus"),
        ({**avancer, "x_m": "0"}, "x_m : nombre fini attendu"),
        ({**avancer, "x_m": 1001}, "ce point est hors du champ"),
        ({**avancer, "y_m": -601}, "ce point est hors du champ"),
        ({**avancer, "front_m": 0}, "plus large que rien"),
        ({**avancer, "face": [0, 0]}, "face : un vecteur"),
        ({"troupe": moi, "ordre": "charger"}, "charger : cible attendue"),
        ({"troupe": moi, "ordre": "charger", "cible": 999}, "troupe inconnue"),
        ({"troupe": moi, "ordre": "charger", "cible": tireurs.identifiant}, "qu'une troupe ennemie"),
        ({"troupe": moi, "ordre": "tirer"}, "seuls des tireurs tirent"),
    ]
    for brut, motif in cas:
        refus, rendu = B.verifier_ordre(bataille, 0, brut)
        assert rendu is None and motif in refus, (brut, refus)
    assert B.verifier_ordre(bataille, 0, avancer)[0] is None

    def refus_de(brut):
        return B.verifier_ordre(bataille, 0, brut)[0]

    ennemi.en_champ = False
    assert refus_de({"troupe": moi, "ordre": "charger", "cible": lui}) == "cette troupe ennemie n'est plus sur le champ"
    tireurs.traits = 0
    assert refus_de({"troupe": tireurs.identifiant, "ordre": "tirer"}) == "cette troupe n'a plus de traits"
    pietons.en_deroute = True
    assert refus_de(avancer) == "cette troupe est en déroute : elle n'écoute plus"
    pietons.en_champ = False
    assert refus_de(avancer) == "cette troupe a quitté le champ"
    assert B.ordonner(bataille, 0, [avancer], "joueur") == ["cette troupe a quitté le champ"] and bataille.ordres == []
    with pytest.raises(B.BatailleInvalide, match="ordre de qui"):
        B.ordonner(bataille, 0, [], "devin")
    assert B.jouer(bataille).issue and refus_de({"troupe": tireurs.identifiant, "ordre": "tenir"}) == "la bataille est finie"


@pytest.mark.parametrize("chemin, valeur, motif", [
    (("temps", "pas_s"), 0, "temps.pas_s"),
    (("temps", "duree_maximale_s"), 5401, "multiple du pas"),
    (("capitaine", "toutes_les_s"), 7, "multiple du pas"),
    (("troupes", "espacement_m"), [1, 1], "liste de 3"),
    (("melee", "coups"), [[1, 1, 1]], "liste de 3"),
    (("melee", "riposte_de_cote"), 2, "riposte_de_cote"),
    (("tir", "portee_m"), True, "nombre fini"),
    (("pertes", "alea"), [2, 1], "borne haute"),
    (("armes", "tireurs"), {"plaine": 0.5}, "armes.tireurs"),
    (("armes", "cavaliers"), dict.fromkeys(C.RELIEFS, 0.9), "plus de tireurs"),
    (("champ", "pas_m"), 300, "multiples"),
    (("champ", "bois"), dict.fromkeys(C.RELIEFS, [3, 1]), "borne haute"),
    (("peur", "courage"), 1, "champs"),
    (("solde", "pieces"), 3, "champs"),
])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    with open(C.CHEMIN, "rb") as fichier:
        document = tomllib.load(fichier)
    assert B.lire_regles(copy.deepcopy(document)) == REGLES
    document.setdefault(chemin[0], {})[chemin[1]] = valeur
    with pytest.raises(B.BatailleInvalide, match=motif):
        B.lire_regles(document)


@pytest.mark.parametrize("camps, motif", [
    ((B.Camp("a", "defenseur", 5, (armee(0, 10),)), B.Camp("b", "assaillant", 5, (armee(1, 10),))), "assaillant"),
    ((B.Camp("a", "assaillant", 11, (armee(0, 10),)), B.Camp("b", "defenseur", 5, (armee(1, 10),))), "competence"),
    ((B.Camp("a", "assaillant", 5, (armee(0),)), B.Camp("b", "defenseur", 5, (armee(1, 10),))), "au moins un homme"),
    ((B.Camp("a", "assaillant", 5, (armee(0, 10, faim=2),)), B.Camp("b", "defenseur", 5, (armee(1, 10),))), "faim"),
])
def test_une_entree_qui_ne_tient_pas_est_refusee(camps, motif):
    with pytest.raises(B.BatailleInvalide, match=motif):
        B.preparer(CONTEXTE, camps, PLAT, 0, REGLES)


# --- La réponse figée -----------------------------------------------------------

def reponse_figee():
    """Une bataille de Savoie contre un voisin à Chambéry : le joueur mène ses tireurs et ses cavaliers."""
    w = monde()
    armees = []
    for identifiant, cell, hommes in ((3, COTE_DU_VOISIN, 500), (4, CHAMBERY, 450)):
        lieux = w.cells[cell].lieux[:5]
        effectifs = tuple((cell, lieu.rang, hommes // len(lieux)) for lieu in lieux)
        par_arme, _lieux = B.repartir_les_armes(effectifs, lambda cid: w.carte[cid]["relief"], REGLES)
        armees.append(B.ArmeeEngagee(identifiant, par_arme))
    camps = (B.Camp(VOISIN, "assaillant", 5, (armees[0],)), B.Camp(SAVOIE, "defenseur", 6, (armees[1],), "joueur"))
    champ = C.champ_du_lieu(w.carte[CHAMBERY], CHAMBERY, 0, CONTEXTE["date"]["jour_de_l_annee"])
    bataille = B.preparer(CONTEXTE, camps, champ, 0, REGLES, suivie=True)
    tireurs = [t for t in bataille.camp_de(1) if t.arme == TIREURS]
    cavaliers = [t for t in bataille.camp_de(1) if t.arme == CAVALIERS]
    for t in tireurs:
        ordre(bataille, t, "tirer")
    for t in cavaliers:
        ordre(bataille, t, "tenir", face=(0, -1))
    B.jouer(bataille, 90)
    for t in cavaliers:
        ennemis = [e for e in bataille.camp_de(0) if e.en_ordre]
        if t.en_ordre and ennemis:
            ordre(bataille, t, "charger", cible=ennemis[0].identifiant)
    return B.document_de_la_bataille(B.jouer(bataille))


def _figer_en_texte():
    return json.dumps(reponse_figee(), ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"


def test_la_reponse_figee_est_celle_du_moteur():
    """Elle se refait par `python3 -c "from sim.tests.test_bataille import figer; figer()"`, depuis `jeu/`."""
    assert FIGEE.stat().st_size <= 1_000_000
    figee = json.loads(FIGEE.read_text(encoding="utf-8"))
    assert figee == json.loads(_figer_en_texte())
    assert figee["etat"] == "finie" and figee["issue"]["pas"] == figee["pas"] == len(figee["deroulement"]) - 1
    assert {o["de"] for o in figee["ordres"]} == {"joueur", "capitaine"}
    assert {"tir", "melee", "deroute"} <= {t["attitude"] for p in figee["deroulement"] for t in p["troupes"]}


def test_le_document_dit_la_portee_et_les_traits_qui_restent():
    figee = json.loads(FIGEE.read_text(encoding="utf-8"))
    tireurs = {t["identifiant"] for t in figee["troupes"] if t["arme"] == "tireurs"}
    assert tireurs and len(tireurs) < len(figee["troupes"])
    for t in figee["troupes"]:
        assert t["portee_m"] == (REGLES.tir["portee_m"] if t["identifiant"] in tireurs else 0)
    par_troupe = {i: [p["troupes"][i]["traits"] for p in figee["deroulement"]] for i in range(len(figee["troupes"]))}
    for i, restes in par_troupe.items():
        assert restes[0] == (REGLES.tir["traits"] if i in tireurs else 0)
        assert all(apres <= avant for avant, apres in zip(restes, restes[1:]))
        a_tire = any(p["troupes"][i]["attitude"] == "tir" for p in figee["deroulement"])
        assert (restes[-1] < restes[0]) == a_tire
    assert any(restes[-1] < restes[0] for restes in par_troupe.values())


def figer():
    FIGEE.write_text(_figer_en_texte(), encoding="utf-8", newline="\n")
