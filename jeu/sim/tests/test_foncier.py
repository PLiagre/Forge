"""Le marché des terres (`sim/foncier.py`, `data/foncier.toml`) : acheter, vendre, engager, reprendre.

- Le prix : des années de ce que la terre rapporte, que l'estime, l'argent, l'Empire et la fin d'une lignée déplacent.
- Le marché : une demande, une réponse, des pièces d'un trésor à l'autre et des lieux qui changent de maître.
- Le gage : la terre se reprend au même prix, tant que court le délai.
"""
import copy
import math
import tomllib
from dataclasses import replace
from types import SimpleNamespace

import pytest

import sim.constants as c
from sim import dette as DE, diplomatie as D, famille as FA, foncier as F, guerre as G, intentions as I, jauges as J, monnaie as MO, raisons as R
from sim.world import World

SAVOIE, FRANCE, BOURGOGNE, GENEVE, MILAN, MONTFERRAT = "grande-12", "grande-3", "grande-27", "grande-71", "grande-10", "grande-73"
CHAMBERY, TERRE_DE_GENEVE = 10433, 10434
EN_1401 = 380


@pytest.fixture(scope="module")
def depart():
    return World.charger(rng_seed=0)


@pytest.fixture(scope="module")
def regles():
    return F.charger_regles()


@pytest.fixture
def monde(depart):
    monde = copy.deepcopy(depart)
    monde.ticks_ecoules = 60
    J.avant_le_tick(monde)
    return monde


def _document():
    with open(F._CHEMIN, "rb") as fichier:
        return tomllib.load(fichier)


def _ecart(monde):
    etat = monde.monnaie
    return MO.total(etat) - (etat.depart + etat.frappe - etat.perdu - etat.en_orient)


def _donner(monde, maison, florins):
    """Un trésor de tant de florins, que le compte du premier jour porte."""
    monde.monnaie.depart += florins - MO.tresor_de(monde, maison)
    monde.monnaie.tresors[maison] = float(florins)


def _aimer(monde, de, vers, points):
    """Un souvenir qui porte à peu près l'opinion de `de` sur `vers` à tant de points."""
    monde.souvenirs = [s for s in monde.souvenirs if (s.de, s.vers) != (de, vers)]
    manque = points - D.Lecture(monde).opinion(de, vers)
    regle = D.CADEAU if manque > 0 else D.BANQUEROUTE
    monde.souvenirs = [*monde.souvenirs, D.Souvenir(de, vers, regle, manque, monde.ticks_ecoules, monde.ticks_ecoules + 10**6)]


def _marche(monde, sorte, maison, cible, cid=TERRE_DE_GENEVE, rachat=False):
    """Dépose l'intention et l'applique ; rend la demande qui attend."""
    I.recevoir_intention(monde, {"type": sorte, "maison": maison, "cible": cible, "cell": cid, "rachat": rachat})
    monde.intentions_en_attente.pop().appliquer(monde)
    demande = monde.demandes[-1]
    assert demande.etat == D.EN_ATTENTE and (demande.de, demande.a) == (maison, cible)
    return demande


def _repondre(monde, demande, accepte=True):
    monde.ticks_ecoules += 1
    I.recevoir_intention(monde, {"type": "repondre_a_une_demande", "maison": demande.a, "demande": demande.identifiant, "accepte": accepte})
    monde.intentions_en_attente.pop().appliquer(monde)


def _refus(monde, **intention) -> str:
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, intention)
    return str(refus.value)


def _maitres(monde, cid=TERRE_DE_GENEVE):
    return {lieu.rang: lieu.maitre for lieu in monde.cells[cid].lieux}


# --- Les données ----------------------------------------------------------------------------

@pytest.mark.parametrize("chemin, valeur, motif", [
    (("prix", "annees"), "douze", "prix.annees"), (("offre", "convoitise"), True, "offre.convoitise"),
    (("gage",), {"part": 0.5}, "gage"), (("sans_heritier", 0), {"maison": GENEVE}, "sans_heritier"), (("cadastre",), {}, "sections")])
def test_une_donnee_qui_ne_tient_pas_est_refusee(chemin, valeur, motif):
    document = _document()
    F.lire_regles(document)
    table = document
    for cle in chemin[:-1]:
        table = table[cle]
    table[chemin[-1]] = valeur
    with pytest.raises(F.FoncierInvalide, match=motif):
        F.lire_regles(document)


def test_un_prince_sans_heritier_est_du_registre_et_dit_sa_source(depart, regles):
    connues = {m.id for m in depart.maisons}
    assert regles.sans_heritier and set(regles.sans_heritier) <= connues
    for fait in regles.sans_heritier.values():
        assert fait.source.startswith("https://") and fait.annee >= 1400 and fait.motif


def test_un_monde_construit_a_la_main_n_a_pas_de_marche_des_terres():
    monde = World(cells={}, adjacency=[])
    assert monde.foncier is None and "foncier" not in monde.to_dict()
    F.avancer(monde)


# --- Le prix ------------------------------------------------------------------------------------

def test_le_prix_est_des_annees_de_ce_que_la_terre_rapporte(monde, regles):
    lecture = D.Lecture(monde)
    demande = F.prix_demande(lecture, GENEVE, SAVOIE, TERRE_DE_GENEVE)
    rangs = F.lot(monde, lecture.par_id[GENEVE], TERRE_DE_GENEVE)
    comptes = MO.charger_regles()
    impot = comptes.niveaux[comptes.impot["par_defaut"]].par_mois
    revenu = math.fsum(monde.monnaie.bourses[TERRE_DE_GENEVE][rang] for rang in rangs) * impot * c.CALENDAR_DAYS_PER_YEAR / c.FENETRE_FLUX_TICKS
    assert demande.refus is None and demande.revenu == pytest.approx(revenu, rel=0.02)
    facteur = 1 + math.fsum(part for _nom, part in demande.raisons)
    assert demande.florins == pytest.approx(revenu * regles.prix["annees"] * facteur, rel=0.06)
    # Un prix rond : deux chiffres, puis des zéros.
    assert str(demande.florins).rstrip("0") in {str(demande.florins)[:1], str(demande.florins)[:2]}


def test_ce_qui_change_le_prix_demande(monde, regles):
    ordinaire = F.prix_demande(D.Lecture(monde), GENEVE, SAVOIE, TERRE_DE_GENEVE)
    aime, hait, endette = (copy.deepcopy(monde) for _ in range(3))
    _aimer(aime, GENEVE, SAVOIE, 60)
    _aimer(hait, GENEVE, SAVOIE, -50)
    endette.dettes.prets = [DE.Pret(0, GENEVE, 10424, 1000.0, 0.08, 0, 4000)]
    chers = [F.prix_demande(D.Lecture(m), GENEVE, SAVOIE, TERRE_DE_GENEVE).florins for m in (hait, monde, aime)]
    assert chers == sorted(chers, reverse=True) and chers[0] > chers[-1]
    assert F.prix_demande(D.Lecture(endette), GENEVE, SAVOIE, TERRE_DE_GENEVE).florins < ordinaire.florins
    # Hors de l'Empire, il faut l'investiture : la France paie plus cher que la Savoie, à estime égale.
    lecture = D.Lecture(monde)
    raisons = dict(F.prix_demande(lecture, GENEVE, FRANCE, TERRE_DE_GENEVE).raisons)
    assert raisons[F._NOMS["empire"]] == regles.prix["empire"] and F._NOMS["empire"] not in dict(ordinaire.raisons)
    assert dict(F.valeur_pour(lecture, FRANCE, GENEVE, TERRE_DE_GENEVE).raisons)[F._NOMS["empire"]] == regles.offre["empire"]
    # Son estime tombée trop bas, il ne vend plus à aucun prix.
    _aimer(hait, GENEVE, SAVOIE, regles.prix["opinion_minimale"] - 10)
    assert "trop peu" in F.prix_demande(D.Lecture(hait), GENEVE, SAVOIE, TERRE_DE_GENEVE).refus


def test_un_acheteur_offre_ce_qu_il_peut_reunir_jusqu_a_un_plancher(monde, regles):
    lecture = D.Lecture(monde)
    valeur = F.valeur_pour(lecture, SAVOIE, GENEVE, TERRE_DE_GENEVE)
    assert dict(valeur.raisons)[F._NOMS["convoitise"]] == regles.offre["convoitise"]
    _donner(monde, SAVOIE, 10 * valeur.florins)
    assert F.prix_offert(D.Lecture(monde), SAVOIE, GENEVE, TERRE_DE_GENEVE) == F.valeur_pour(D.Lecture(monde), SAVOIE, GENEVE, TERRE_DE_GENEVE)
    essais = {}
    for part in (0.9, 0.05):
        essai = copy.deepcopy(monde)
        reste = DE.empruntables(essai, D.Lecture(essai), SAVOIE)
        gardes = regles.ia["mois_gardes"] * MO.depenses_courantes(essai, SAVOIE, MO.charger_regles())
        _donner(essai, SAVOIE, max(0, valeur.florins * part - reste + gardes))
        essais[part] = F.prix_offert(D.Lecture(essai), SAVOIE, GENEVE, TERRE_DE_GENEVE)
    assert essais[0.9].refus is None and valeur.florins * regles.offre["au_moins"] <= essais[0.9].florins < valeur.florins
    if DE.empruntables(monde, D.Lecture(monde), SAVOIE) < regles.offre["au_moins"] * valeur.florins:
        assert "n'y suffit pas" in essais[0.05].refus


def test_un_siege_ne_se_vend_pas_sauf_celui_d_un_prince_sans_heritier(monde, regles):
    lecture = D.Lecture(monde)
    fiche = lecture.par_id[GENEVE]
    assert fiche.cell_id == TERRE_DE_GENEVE and fiche.rang not in F.lot_a_vendre(monde, fiche, TERRE_DE_GENEVE, regles)
    assert F.sans_heritier(monde, GENEVE, regles) is None
    monde.ticks_ecoules = EN_1401
    assert fiche.rang in F.lot_a_vendre(monde, fiche, TERRE_DE_GENEVE, regles) and F.sans_heritier(monde, GENEVE, regles) is not None
    raisons = dict(F.prix_demande(D.Lecture(monde), GENEVE, SAVOIE, TERRE_DE_GENEVE).raisons)
    assert F._NOMS["rien_ne_presse"] not in raisons
    # Contre-épreuve : un fils lui naît, il a un héritier direct et ne vend plus son siège.
    comte = FA.chef_de(monde, GENEVE)
    FA.ecrire(monde.famille, replace(comte, id="personne-fils-du-comte", naissance=monde.ticks_ecoules - 1, pere=comte.id,
                                     mere=None, conjoints=()))
    assert F.sans_heritier(monde, GENEVE, regles) is None
    assert fiche.rang not in F.lot_a_vendre(monde, fiche, TERRE_DE_GENEVE, regles)


# --- Ce qui empêche un marché -----------------------------------------------------------------------

def _en_guerre(monde, _monkeypatch):
    monde.guerres = [G.Guerre(1, GENEVE, SAVOIE, 10)]


def _assiegee(_monde, monkeypatch):
    monkeypatch.setattr(G, "places_assiegees", lambda _m: {TERRE_DE_GENEVE})


def _tenue_en_gage(monde, _monkeypatch):
    rangs = F.lot(monde, D.Lecture(monde).par_id[GENEVE], TERRE_DE_GENEVE)
    monde.foncier.gages = [F.Gage(1, TERRE_DE_GENEVE, rangs, BOURGOGNE, GENEVE, 100, 0, 9000)]


@pytest.mark.parametrize("cause, motif", [(_en_guerre, "en guerre"), (_assiegee, "assiégée"), (_tenue_en_gage, "en gage")])
def test_ce_qui_empeche_un_marche(monde, monkeypatch, cause, motif):
    _donner(monde, SAVOIE, 500_000)
    assert I.recevoir_intention(monde, {"type": "acheter_une_terre", "maison": SAVOIE, "cible": GENEVE, "cell": TERRE_DE_GENEVE, "rachat": False})
    monde.intentions_en_attente = []
    cause(monde, monkeypatch)
    assert motif in _refus(monde, type="acheter_une_terre", maison=SAVOIE, cible=GENEVE, cell=TERRE_DE_GENEVE, rachat=False)


@pytest.mark.parametrize("champs, motif", [
    ({"cible": SAVOIE}, "ne traite pas"), ({"cible": "grande-999"}, "ne traite pas"), ({"cell": 1}, "terre inconnue"),
    ({"cell": True}, "terre inconnue"), ({"cell": 10322, "cible": FRANCE}, "ne touche pas"),
    ({"rachat": 1}, "vrai ou faux"), ({}, "le trésor ne suffit pas")])
def test_un_achat_mal_demande_est_refuse(monde, champs, motif):
    _donner(monde, SAVOIE, 100)
    intention = {"type": "acheter_une_terre", "maison": SAVOIE, "cible": GENEVE, "cell": TERRE_DE_GENEVE, "rachat": False, **champs}
    assert motif in _refus(monde, **intention)


def test_une_ville_ne_vend_pas_mais_engage(monde):
    institution, cid = "institution-101", 10444
    lecture = D.Lecture(monde)
    terres = [t for t in lecture.cellules(institution) if SAVOIE in lecture.voisins(t) and F.lot(monde, lecture.par_id[institution], t)]
    if not terres:
        terre = next(t for t in lecture.cellules(SAVOIE) if institution in lecture.voisins(t))
        monde.cells[terre].lieux[-1].maitre = institution
        terres = [terre]
    lecture = D.Lecture(monde)
    _aimer(monde, institution, SAVOIE, 50)
    vente, gage = (F.prix_demande(D.Lecture(monde), institution, SAVOIE, terres[0], rachat) for rachat in (False, True))
    assert "ne vend pas" in vente.refus and gage.refus is None and cid


# --- Le marché ------------------------------------------------------------------------------------------

def test_un_achat_attend_sa_reponse_puis_pieces_et_terre_changent_de_mains(monde, regles):
    _donner(monde, SAVOIE, 200_000)
    lecture = D.Lecture(monde)
    rangs, avant = F.lot(monde, lecture.par_id[GENEVE], TERRE_DE_GENEVE), _maitres(monde)
    estimes = {(a, b): D.Lecture(monde).opinion(a, b) for a, b in ((GENEVE, SAVOIE), (SAVOIE, GENEVE))}
    demande = _marche(monde, "acheter_une_terre", SAVOIE, GENEVE)
    assert "attend déjà" in _refus(monde, type="acheter_une_terre", maison=SAVOIE, cible=GENEVE, cell=TERRE_DE_GENEVE, rachat=False)
    assert _maitres(monde) == avant and MO.tresor_de(monde, SAVOIE) == 200_000
    tresors = {m: MO.tresor_de(monde, m) for m in (SAVOIE, GENEVE)}
    _repondre(monde, demande)
    prix = demande.terre["florins"]
    assert {rang: maitre for rang, maitre in _maitres(monde).items() if avant[rang] != maitre} == {rang: SAVOIE for rang in rangs}
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(tresors[SAVOIE] - prix)
    assert MO.en_route_vers(monde, GENEVE, MO.TERRES) == prix and abs(_ecart(monde)) < 1e-3
    vente, = monde.foncier.ventes
    assert (vente["de"], vente["a"], vente["florins"], vente["rangs"], vente["gage"]) == (GENEVE, SAVOIE, prix, list(rangs), None)
    for (de, vers), estime in estimes.items():
        assert D.TERRE_VENDUE in {r["regle"] for r in D.Lecture(monde).raisons(de, vers)} and estime is not None


def test_une_terre_achetee_n_inquiete_pas_les_voisins(monde):
    _donner(monde, SAVOIE, 200_000)
    avant = {pays: D.Lecture(monde).opinion(pays, SAVOIE) for pays in (FRANCE, BOURGOGNE, "institution-12")}
    _repondre(monde, _marche(monde, "acheter_une_terre", SAVOIE, GENEVE))
    apres = {pays: D.Lecture(monde).opinion(pays, SAVOIE) for pays in avant}
    assert apres == pytest.approx(avant, abs=1)


def test_un_refus_ne_deplace_rien(monde):
    _donner(monde, SAVOIE, 200_000)
    avant, demande = _maitres(monde), _marche(monde, "acheter_une_terre", SAVOIE, GENEVE)
    _repondre(monde, demande, accepte=False)
    assert _maitres(monde) == avant and MO.tresor_de(monde, SAVOIE) == 200_000 and not monde.foncier.ventes


def test_un_marche_dont_l_acheteur_n_a_plus_les_pieces_ne_se_conclut_pas(monde):
    _donner(monde, SAVOIE, 200_000)
    avant, demande = _maitres(monde), _marche(monde, "acheter_une_terre", SAVOIE, GENEVE)
    _donner(monde, SAVOIE, 10)
    assert "n'a plus les pièces" in F.refus_de_conclure(D.Lecture(monde), demande)
    monde.ticks_ecoules += 1
    with pytest.raises(I.IntentionRefusee, match="n'a plus les pièces"):
        I.recevoir_intention(monde, {"type": "repondre_a_une_demande", "maison": GENEVE, "demande": demande.identifiant, "accepte": True})
    assert _maitres(monde) == avant


def test_une_terre_proposee_se_paie_par_celui_qui_l_accepte(monde):
    """Le geste du vendeur : l'acheteur répond, et son trésor est lu ce jour-là."""
    monde.ticks_ecoules = EN_1401
    _donner(monde, SAVOIE, 200_000)
    demande = _marche(monde, "vendre_une_terre", GENEVE, SAVOIE)
    prix = demande.terre["florins"]
    assert F.verifier_reponse(D.Lecture(monde), demande, prix) == (None, prix)
    assert "le trésor ne suffit pas" in F.verifier_reponse(D.Lecture(monde), demande, prix - 1)[0]
    _repondre(monde, demande)
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(200_000 - prix) and GENEVE not in _maitres(monde).values()
    assert abs(_ecart(monde)) < 1e-3


def test_une_demande_de_marche_attend_plus_longtemps_qu_une_alliance(monde, regles):
    _donner(monde, SAVOIE, 200_000)
    demande = _marche(monde, "acheter_une_terre", SAVOIE, GENEVE)
    depose = monde.ticks_ecoules
    monde.ticks_ecoules = depose + regles.marche["jours_pour_repondre"] - 1
    D.avancer(monde)
    assert next(d for d in monde.demandes if d.identifiant == demande.identifiant).etat == D.EN_ATTENTE
    monde.ticks_ecoules += 2
    D.avancer(monde)
    assert next(d for d in monde.demandes if d.identifiant == demande.identifiant).etat != D.EN_ATTENTE and not monde.foncier.ventes


# --- Le gage -----------------------------------------------------------------------------------------------

def _engager(monde):
    """La Savoie engage une terre au pays voisin qui la paie."""
    lecture = D.Lecture(monde)
    for cid in sorted(lecture.cellules(SAVOIE)):
        if F.lot(monde, lecture.par_id[SAVOIE], cid):
            for pays in sorted(lecture.voisins(cid)):
                if pays != SAVOIE and lecture.traite(pays) and pays not in lecture.ennemis(SAVOIE):
                    _donner(monde, pays, 500_000)
                    if F.prix_offert(D.Lecture(monde), pays, SAVOIE, cid, True).refus is None:
                        demande = _marche(monde, "vendre_une_terre", SAVOIE, pays, cid, rachat=True)
                        _repondre(monde, demande)
                        return pays, cid, demande
    pytest.fail("aucune terre de Savoie ne s'engage : échantillon vide")


def test_une_terre_engagee_se_reprend_au_meme_prix(monde, regles):
    pays, cid, demande = _engager(monde)
    gage, = monde.foncier.gages
    plein = F.valeur_pour(D.Lecture(monde), pays, SAVOIE, cid)
    assert (gage.de, gage.a, gage.cell_id, gage.florins) == (SAVOIE, pays, cid, demande.terre["florins"]) and plein is not None
    assert {_maitres(monde, cid)[rang] for rang in gage.rangs} == {pays}
    # Celui qui tient un gage ne le vend pas.
    assert "en gage" in F.prix_demande(D.Lecture(monde), pays, SAVOIE, cid).refus
    _donner(monde, SAVOIE, gage.florins - 1)
    assert "le trésor ne suffit pas" in _refus(monde, type="reprendre_une_terre", maison=SAVOIE, gage=gage.identifiant)
    _donner(monde, SAVOIE, gage.florins + 50)
    I.recevoir_intention(monde, {"type": "reprendre_une_terre", "maison": SAVOIE, "gage": gage.identifiant})
    assert "déjà" in _refus(monde, type="reprendre_une_terre", maison=SAVOIE, gage=gage.identifiant)
    monde.intentions_en_attente.pop().appliquer(monde)
    assert {_maitres(monde, cid)[rang] for rang in gage.rangs} == {SAVOIE} and not monde.foncier.gages
    assert MO.tresor_de(monde, SAVOIE) == pytest.approx(50) and abs(_ecart(monde)) < 1e-3
    assert "pas de terre en gage" in _refus(monde, type="reprendre_une_terre", maison=SAVOIE, gage=gage.identifiant)


def test_un_gage_s_eteint_au_terme_ou_quand_la_terre_est_prise(monde, regles):
    pays, cid, _demande = _engager(monde)
    gage, = monde.foncier.gages
    pris = copy.deepcopy(monde)
    G.transmettre(pris, cid, pays, MILAN if pays != MILAN else MONTFERRAT, gage.rangs[:1])
    F.avancer(pris)
    assert pris.foncier.gages == []
    monde.ticks_ecoules = gage.fin - 1
    F.avancer(monde)
    assert monde.foncier.gages == [gage]
    monde.ticks_ecoules = gage.fin
    F.avancer(monde)
    assert monde.foncier.gages == [] and {_maitres(monde, cid)[rang] for rang in gage.rangs} == {pays}
    assert gage.fin - gage.debut == math.ceil(regles.gage["annees"] * c.CALENDAR_DAYS_PER_YEAR)


@pytest.mark.parametrize("vendeur, acheteur, cid, en_ouvre", [
    (SAVOIE, MILAN, CHAMBERY, True), (GENEVE, FRANCE, TERRE_DE_GENEVE, True), (GENEVE, SAVOIE, TERRE_DE_GENEVE, False)])
def test_un_marche_annonce_la_dispute_qu_il_ouvre(monde, regles, vendeur, acheteur, cid, en_ouvre):
    """Qui garde un lieu à côté de l'acheteur aura contre lui une raison de guerre, et lui aussi : c'est ce que le moteur des raisons
    lit une fois la terre passée. Acheter ce qui restait d'une province où l'on est déjà n'en ouvre aucune."""
    fiche = next(m for m in monde.maisons if m.id == vendeur)
    rangs = F.lot_a_vendre(monde, fiche, cid, regles)
    ici = SimpleNamespace(cells={cid: monde.cells[cid]})
    disputees = lambda: set(R._lire_les_terres(ici, R.index_des_maisons(monde), acheteur)[0])
    avant = disputees()
    annoncees = F.disputes_ouvertes(D.Lecture(monde), acheteur, cid, rangs)
    G.transmettre(monde, cid, vendeur, acheteur, rangs)
    assert rangs and disputees() - avant == set(annoncees) and (vendeur in annoncees) == en_ouvre == bool(annoncees)
    for pays in annoncees:
        assert R.raison_de_guerre(monde, pays, acheteur).regle == R.raison_de_guerre(monde, acheteur, pays).regle == R.REGLE_TERRE_DISPUTEE


# --- Ce que l'autre en pense ---------------------------------------------------------------------------------

def test_l_autre_pays_pese_le_prix_et_rien_d_autre(monde):
    _donner(monde, SAVOIE, 200_000)
    demande = _marche(monde, "acheter_une_terre", SAVOIE, GENEVE)
    avis = F.peser_un_marche(D.Lecture(monde), demande)
    assert avis["accepte"] and avis["total"] == pytest.approx(0, abs=1e-6)
    prix = demande.terre["florins"]
    demande.terre["florins"] = int(prix * 0.8)
    avis = F.peser_un_marche(D.Lecture(monde), demande)
    assert not avis["accepte"] and avis["total"] == pytest.approx(-20, abs=0.1)
    demande.terre["florins"] = int(prix * 0.95)
    assert F.peser_un_marche(D.Lecture(monde), demande)["accepte"]
