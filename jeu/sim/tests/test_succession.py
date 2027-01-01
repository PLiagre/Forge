"""Ce qu'une succession entraîne (`sim/heritage.py`).

- Le Droit se pose sur l'héritier et se relève seul sous un chef majeur.
- Le partage et les parts des femmes font passer des terres sans rien créer ni perdre ; un apanage qui s'éteint revient.
- Un des siens conteste : l'événement, ses trois choix et leurs refus, la revendication qui en naît et qui s'éteint.
- Changer la loi, la maison du joueur, ce qu'on annonce avant la mort, l'IA, la sauvegarde.

En 1400, presque toute maison suivie ne tient de lieux que dans la cellule de son siège : la Savoie y a Chambéry et un
village, qui seul se détache. Les épreuves qui veulent plus de terres commencent par une conquête (`_conquerir`).
"""
import collections
import copy
import json
import math
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

import sim.constants as c
from sim import diplomatie as D
from sim import engine, evenements as E, famille as F, famille_ia as IAF, famille_servie as S, famille_vie as V, foncier as FO
from sim import gestes_de_la_famille as G, heritage as H, intentions as I, jauges as J, mariage as M, monnaie as MO
from sim import raisons as R, sauvegarde as SV, succession as SU
from sim.noms import noms_depuis_monde
from sim.pages import document_des_decisions
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_famille_vie import _changer, _ne, _personne
from sim.tests.test_monde import requete_service
from sim.tests.test_pages import _controler
from sim.world import World

SAVOIE, FRANCE = "grande-12", "grande-3"
AMEDEE = "personne-grande-12"
CHAMBERY, VILLAGE = 10433, (4,)  # la cellule du siège de la Savoie et le seul lieu qu'elle peut en détacher en 1400
NOURRITURE = c.MARCHANDISE_NOURRITURE


@pytest.fixture(scope="module")
def depart():
    monde = World.charger(rng_seed=0)
    monde.ticks_ecoules = c.FENETRE_FLUX_TICKS
    for maison in (SAVOIE, FRANCE):
        monde.monnaie.tresors[maison] = 100_000.0
        monde.monnaie.comptes[maison] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: 1_000.0}}
    return monde


@pytest.fixture
def monde(depart):
    return copy.deepcopy(depart)


# ---------- Le décor ----------

def _fiche(monde, maison):
    return next(m for m in monde.maisons if m.id == maison)


def _droit(monde, maison):
    return J.etat(monde, maison, J.charger_regles())["droit"]


def _poser(monde, maison, **valeurs):
    etat = J.etat(monde, maison, J.charger_regles())
    monde.jauges[maison] = {**etat, **valeurs}


def _conquerir(monde, maison, terres=1) -> list:
    """La maison prend à d'autres des lieux de cellules où siège un de ses petits vassaux : `[(cell_id, rangs)]`."""
    from sim.guerre import transmettre

    prises = []
    for vassal in sorted(V.vassaux_directs(monde, maison), key=lambda m: m.id):
        cid = vassal.cell_id
        if len(prises) == terres:
            break
        if vassal.sorte != "plausible" or cid == _fiche(monde, maison).cell_id or cid in [p for p, _r in prises]:
            continue
        lieux = [l for l in monde.cells[cid].lieux if l.rang != vassal.rang and l.maitre not in (None, maison, vassal.id)]
        if not lieux:
            continue
        ancien = lieux[0].maitre
        prises.append((cid, transmettre(monde, cid, ancien, maison, [l.rang for l in lieux if l.maitre == ancien])))
    assert len(prises) == terres, "pas assez de terres à prendre"
    return prises


def _partage(monde, maison=SAVOIE, fils=2, terres=0):
    """La maison partage et son chef a de grands fils ; `terres` conquêtes en plus de ses villages :
    `(chef, [fils], prises)`."""
    chef = F.chef_de(monde, maison)
    monde.famille.lois[maison] = {"loi": "partage", "chef": "", "depuis": 0}
    for p in F.vivants(monde, maison):
        if chef.id in (p.pere, p.mere):
            F.ecrire(monde.famille, replace(p, mort=0))
    nes = [_ne(monde, f"personne-fils-{rang}", 30 - rang, maison=maison, pere=chef.id, prenom=prenom).id
           for rang, prenom in enumerate(("Aymon", "Humbert", "Pierre")[:fils])]
    return chef, nes, _conquerir(monde, maison, terres) if terres else []


def _habitants(monde):
    return sum(l.population for cellule in monde.cells.values() for l in cellule.lieux)


def _tenus(monde, maison):
    return {(cid, l.rang) for cid, cellule in monde.cells.items() for l in cellule.lieux if l.maitre == maison}


def _routes(monde, maison):
    noms = monde.routes_des_lieux.noms
    return {(cid, rang) for cid, rang, _j in monde.routes_des_lieux.lieux_du_maitre(noms.index(maison))}


def _faits(monde, sorte):
    return [f for f in monde.famille.chronique if f["sorte"] == sorte]


def _chances(monkeypatch, **valeurs):
    for cle, valeur in valeurs.items():
        monkeypatch.setitem(F.regles_de_la_famille()["succession"]["contestation"], cle, valeur)


def _contester(monde, monkeypatch, maison=SAVOIE, droit=50):
    """Le chef meurt, un fils hérite et son frère conteste à coup sûr : `(héritier, prétendant)`."""
    # Ce qu'un frère pense de l'aîné ne le retient pas ici.
    _chances(monkeypatch, base=1.0, au_plus=1.0, ambitieux=1.0, loyal=1.0, opinion_au_moins=1.0)
    chef = F.chef_de(monde, maison)
    for p in F.vivants(monde, maison):
        if p.id != chef.id:
            F.ecrire(monde.famille, replace(p, mort=0))
    _poser(monde, maison, droit=droit)
    aine = _ne(monde, "personne-aine", 30, maison=maison, pere=chef.id, prenom="Aymon")
    cadet = _ne(monde, "personne-cadet", 25, maison=maison, pere=chef.id, prenom="Humbert")
    _changer(monde, cadet.id, traits=("ambitieux",))
    V.mourir(monde, chef.id, "fievre")
    assert monde.famille.contestations[maison]["pretendant"] == cadet.id
    return aine.id, cadet.id


def _ouvrir(monde):
    monde.ticks_ecoules += c.FENETRE_FLUX_TICKS - monde.ticks_ecoules % c.FENETRE_FLUX_TICKS
    E.au_mois(monde)


def _repondre(monde, choix, maison=SAVOIE):
    I.recevoir_intention(monde, {"type": "repondre_evenement", "maison": maison, "choix": choix})
    engine._appliquer_intentions(monde)


def _refus(monde, intention) -> str:
    avant = list(monde.intentions_en_attente)
    with pytest.raises(I.IntentionRefusee) as refus:
        I.recevoir_intention(monde, intention)
    assert monde.intentions_en_attente == avant
    return str(refus.value)


TERRE, SILENCE, EXIL = "lui_donner_une_terre", "acheter_son_silence", "le_chasser"


# ---------- Le Droit ----------

@pytest.mark.parametrize("titre, age, sexe, avant, attendu", [
    ("fils", 30, F.HOMME, 50, 55), ("petit_enfant", 30, F.HOMME, 50, 52), ("frere", 30, F.HOMME, 50, 45),
    ("neveu", 30, F.HOMME, 50, 42), ("parent", 30, F.HOMME, 50, 35), ("fils", 8, F.HOMME, 50, 45),
    ("fils", 30, F.FEMME, 50, 50), ("fils", 30, F.HOMME, 100, 75), ("fils", 30, F.HOMME, 0, 35),
    ("lointain", 8, F.FEMME, 0, 0),
])
def test_le_droit_de_l_heritier(monde, titre, age, sexe, avant, attendu):
    _poser(monde, SAVOIE, droit=avant)
    heritier = _ne(monde, "personne-heritier", age, sexe=sexe)
    assert H.droit_a_la_succession(monde, SAVOIE, titre, heritier) == pytest.approx(attendu)


def test_la_succession_pose_le_droit_et_ses_modificateurs(monde):
    for p in F.vivants(monde, SAVOIE):
        if p.id != AMEDEE:
            F.ecrire(monde.famille, replace(p, mort=0))
    _ne(monde, "personne-aine", 30, pere=AMEDEE)
    _poser(monde, SAVOIE, droit=80)
    V.mourir(monde, AMEDEE, "fievre")
    assert _droit(monde, SAVOIE) == pytest.approx(55 + 0.4 * 30)
    assert any(p.source == f"jauge:droit:{SAVOIE}" for p in monde.modificateurs)


def test_une_maison_non_suivie_garde_son_droit(monde):
    petit = next(m.id for m in monde.maisons if m.sorte == "plausible")
    _poser(monde, petit, droit=80)
    V.mourir(monde, F.chef_de(monde, petit).id, "fievre")
    assert _droit(monde, petit) == 80


def test_le_droit_se_releve_sous_un_chef_majeur_et_jusqu_au_neutre(monde):
    petit = next(m.id for m in monde.maisons if m.sorte == "plausible")
    for maison, droit in ((SAVOIE, 30), (FRANCE, 49.9), ("grande-16", 70), (petit, 30)):
        _poser(monde, maison, droit=droit)
    J.mettre_a_jour(monde)
    assert [_droit(monde, m) for m in (SAVOIE, FRANCE, "grande-16", petit)] == [30.25, 50, 70, 30]
    _changer(monde, AMEDEE, naissance=monde.ticks_ecoules - 8 * c.CALENDAR_DAYS_PER_YEAR)
    J.mettre_a_jour(monde)
    assert _droit(monde, SAVOIE) == 30.25


# ---------- Le partage ----------

def test_le_partage_donne_un_village_de_chambery_au_cadet_sans_rien_creer(monde):
    from sim.batiments import BatimentDeProvince

    chef, (aine, cadet), _prises = _partage(monde)
    cid, rangs = CHAMBERY, VILLAGE
    halle = BatimentDeProvince(1, "moulin", cid, SAVOIE, 1, 1, False, 0, 0)
    monde.batiments_de_province, monde.consignes = [halle], {cid: "la consigne du prince"}
    metiers, cites = copy.deepcopy(monde.metiers[cid]), dict(monde.cites)
    epouse = _ne(monde, "personne-bru", 25, sexe=F.FEMME)
    _changer(monde, epouse.id, conjoints=(cadet,))
    _changer(monde, cadet, conjoints=(epouse.id,))
    _ne(monde, "personne-petit-fils", 3, pere=cadet, mere=epouse.id)
    habitants, pieces = _habitants(monde), MO.total(monde.monnaie)
    V.mourir(monde, chef.id, "fievre")
    (maison, apanage), = monde.famille.apanages.items()
    assert monde.chefs[SAVOIE]["personnage"] == aine and monde.chefs[maison]["personnage"] == cadet
    assert (apanage["tronc"], apanage["cell_id"], apanage["rangs"]) == (SAVOIE, cid, list(rangs))
    assert maison in monde.famille.suivies and list(monde.famille.suivies) == sorted(monde.famille.suivies)
    assert {_personne(monde, i).maison for i in (cadet, epouse.id, "personne-petit-fils")} == {maison}
    assert monde.famille.membres[maison] == tuple(sorted((cadet, epouse.id, "personne-petit-fils")))
    assert f"personne-{maison}" not in monde.famille.personnes
    lieux = {(cid, rang) for rang in rangs}
    assert lieux <= _tenus(monde, maison) and lieux <= _routes(monde, maison) and not lieux & _tenus(monde, SAVOIE)
    assert _habitants(monde) == habitants and MO.total(monde.monnaie) == pytest.approx(pieces)
    # La Savoie garde son siège, et la ville dessinée ne change pas de maître quand un village part.
    assert (cid, 0) in _tenus(monde, SAVOIE)
    assert monde.batiments_de_province == [halle] and monde.consignes == {cid: "la consigne du prince"}
    assert monde.metiers[cid] == metiers and monde.cites == cites
    fait, = _faits(monde, H.APANAGE)
    assert "apanage" in S.dire_le_fait(monde.famille, fait)
    # La maison du cadet suit les lois des mâles, sous le nom de son tronc.
    assert SU.loi(monde, maison) == SU.MALES
    assert F.fiche_de_famille(monde.famille, maison)["nom"] == F.fiche_de_famille(monde.famille, SAVOIE)["nom"]


def test_la_loi_des_males_ne_partage_pas(monde):
    chef, (_aine, cadet), _prises = _partage(monde)
    cid, rangs = CHAMBERY, VILLAGE
    del monde.famille.lois[SAVOIE]
    V.mourir(monde, chef.id, "fievre")
    assert not monde.famille.apanages and _personne(monde, cadet).maison == SAVOIE
    assert {(cid, rang) for rang in rangs} <= _tenus(monde, SAVOIE)


def _sans_village(monde):
    """La Savoie perd son village : il ne lui reste que Chambéry."""
    from sim.guerre import transmettre

    transmettre(monde, CHAMBERY, SAVOIE, "grande-1", VILLAGE)


def test_sans_village_a_donner_le_partage_ne_donne_rien(monde):
    chef, _fils, _prises = _partage(monde)
    _sans_village(monde)
    assert H.terres_possibles(monde, SAVOIE) == []
    V.mourir(monde, chef.id, "fievre")
    assert not monde.famille.apanages


@pytest.mark.parametrize("fils, attendu", [(2, [2]), (3, [1, 1])])
def test_les_villages_du_siege_se_partagent_a_hauteur_de_la_part(monde, fils, attendu):
    chef, _nes, _prises = _partage(monde, FRANCE, fils=fils)
    fiche = _fiche(monde, FRANCE)
    lieux = monde.cells[fiche.cell_id].lieux
    detachables = FO.detachables(monde, fiche, fiche.cell_id)
    part = F.regles_de_la_famille()["succession"]["part_d_une_terre"] * H.habitants_tenus(monde, FRANCE) / len(attendu)
    habitants = _habitants(monde)
    V.mourir(monde, chef.id, "fievre")
    recus = sorted((a["rangs"] for a in monde.famille.apanages.values()), key=lambda r: detachables.index(r[0]))
    assert [len(r) for r in recus] == attendu and _habitants(monde) == habitants
    # Du moins peuplé au plus peuplé, sans rien prendre deux fois, et chacun sous sa part.
    assert [rang for r in recus for rang in r] == list(detachables[:sum(attendu)])
    assert all(sum(lieux[rang].population for rang in r) <= part for r in recus)
    assert {lieux[0].maitre, lieux[fiche.rang].maitre} == {FRANCE}


def test_la_petite_maison_est_celle_de_la_terre_sinon_d_une_voisine(monde):
    from sim.engine import _topologie

    voisine = sorted(_topologie(monde)["voisines"][CHAMBERY])[0]
    ici, a_cote, loin = (SimpleNamespace(id=i, cell_id=cid)
                         for i, cid in (("c", CHAMBERY), ("b", voisine), ("a", -1)))
    assert H._la_maison(monde, [loin, a_cote, ici], CHAMBERY) == "c"
    assert H._la_maison(monde, [loin, a_cote], CHAMBERY) == "b"
    assert H._la_maison(monde, [loin, SimpleNamespace(id="0", cell_id=-1)], CHAMBERY) == "0"


def test_deux_cadets_au_plus_et_une_terre_chacun(monde):
    chef, _fils, _prises = _partage(monde, fils=3, terres=3)
    V.mourir(monde, chef.id, "fievre")
    assert len(monde.famille.apanages) == 2
    donnes = [(a["cell_id"], rang) for a in monde.famille.apanages.values() for rang in a["rangs"]]
    assert donnes and len(set(donnes)) == len(donnes)


def test_un_apanage_sans_heritier_revient_au_tronc(monde):
    chef, (_aine, cadet), _prises = _partage(monde)
    cid, rangs = CHAMBERY, VILLAGE
    V.mourir(monde, chef.id, "fievre")
    maison, = monde.famille.apanages
    V.mourir(monde, cadet, "fievre")
    lieux = {(cid, rang) for rang in rangs}
    assert lieux <= _tenus(monde, SAVOIE) and lieux <= _routes(monde, SAVOIE)
    assert maison not in monde.famille.suivies and maison not in monde.famille.apanages
    assert ", seigneur " in F.chef_de(monde, maison).nom and F.chef_de(monde, maison).mort is None
    # Le cadet mort reste nommé : la chronique et les siens le lisent.
    assert _personne(monde, cadet).mort == monde.ticks_ecoules
    fait, = _faits(monde, H.RETOUR)
    assert fait["maison"] == SAVOIE and "revient" in S.dire_le_fait(monde.famille, fait)


def test_l_apanage_du_joueur_passe_a_un_cousin(monde):
    chef, (_aine, cadet), _prises = _partage(monde)
    V.mourir(monde, chef.id, "fievre")
    maison, = monde.famille.apanages
    monde.maison_du_joueur = maison
    V.mourir(monde, cadet, "fievre")
    assert maison in monde.famille.apanages and monde.famille.regnes[maison]["titre"] == V.LOINTAIN
    assert not _faits(monde, H.RETOUR)


# ---------- Les parts des femmes ----------

def _fille_mariee(monde, fils_vivant=False):
    """La Savoie conquiert une terre qui touche un autre pays, où vit par mariage la fille d'Amédée : `(maison du mari,
    cell_id, rangs)`."""
    for p in F.vivants(monde, SAVOIE):
        if p.id != AMEDEE:
            F.ecrire(monde.famille, replace(p, mort=0))
    if fils_vivant:
        _ne(monde, "personne-fils", 20, pere=AMEDEE)
    _sans_village(monde)  # moins peuplé que la terre conquise, il partirait d'abord
    (cid, rangs), = _conquerir(monde, SAVOIE)
    examen = M.Examen(monde)
    lecture = examen.lecture
    chez = next(m for m in monde.famille.suivies
                if m != SAVOIE and M.refus_de_la_terre(examen, cid, SAVOIE, m) is None
                and lecture.traite(lecture.tete(m)) and not lecture.lies(lecture.tete(m), SAVOIE))
    mari = _ne(monde, "personne-gendre", 30, maison=chez, prenom="Raoul")
    fille = _ne(monde, "personne-fille", 25, maison=chez, sexe=F.FEMME, pere=AMEDEE, prenom="Alix")
    _changer(monde, fille.id, nee=SAVOIE, conjoints=(mari.id,))
    _changer(monde, mari.id, conjoints=(fille.id,))
    return chez, cid, rangs


def test_sans_fils_la_fille_mariee_apporte_sa_part_et_un_droit(monde):
    chez, cid, rangs = _fille_mariee(monde)
    habitants = _habitants(monde)
    V.mourir(monde, AMEDEE, "fievre")
    assert {(cid, rang) for rang in rangs} <= _tenus(monde, chez) and _habitants(monde) == habitants
    assert [f["maison"] for f in _faits(monde, H.HERITAGE)] == [SAVOIE, chez]
    lecture = D.Lecture(monde)
    ici = lecture.tete(chez)
    droit, = monde.famille.droits
    assert (droit["maison"], droit["cible"], droit["regle"]) == (ici, SAVOIE, R.REGLE_HERITAGE)
    revendication, = [r for r in monde.revendications if r.raison.source == H.SOURCE]
    assert "personne-" not in revendication.raison.texte and "grande-" not in revendication.raison.texte
    assert R.raison_de_guerre(monde, ici, SAVOIE) == revendication.raison
    assert monde.to_dict()["droits_gagnes"][0]["raison"]["regle"] == R.REGLE_HERITAGE


def test_un_heritage_peut_faire_une_enclave_pas_une_dot(monde):
    """Le Berry ne touche pas Chambéry, mais ses gens y marchent : il hérite de son village ; en dot, il ne l'aurait pas."""
    examen = M.Examen(monde)
    assert "ne touche rien" in M.refus_de_la_terre(examen, CHAMBERY, SAVOIE, "grande-34")
    assert M.refus_de_la_terre(examen, CHAMBERY, SAVOIE, "grande-34", enclave=True) is None
    # Contre-épreuve : hors de portée de marche, l'héritage non plus.
    loin = next(m for m in monde.famille.suivies if examen.par_id[m].cell_id is not None and M._a_un_grenier(monde, m)
                and not examen.lecture.a_portee(examen.lecture.tete(m), SAVOIE))
    assert "ne touche rien" in M.refus_de_la_terre(examen, CHAMBERY, SAVOIE, loin, enclave=True)


def test_un_fils_vivant_ne_laisse_pas_de_part_aux_filles(monde):
    chez, cid, rangs = _fille_mariee(monde, fils_vivant=True)
    V.mourir(monde, AMEDEE, "fievre")
    assert not _faits(monde, H.HERITAGE) and not monde.famille.droits
    assert {(cid, rang) for rang in rangs} <= _tenus(monde, SAVOIE)


# ---------- La contestation et ses choix ----------

def test_la_chance_de_contester(monde):
    chef = F.chef_de(monde, SAVOIE)
    for p in F.vivants(monde, SAVOIE):
        if p.id != chef.id:
            F.ecrire(monde.famille, replace(p, mort=0))
    aine = _ne(monde, "personne-aine", 30, pere=chef.id)
    cadet = _ne(monde, "personne-cadet", 25, pere=chef.id)

    def chance(traits, droit=50):
        _changer(monde, cadet.id, traits=traits)
        lus = dict(H._contestants(monde, SAVOIE, chef, aine.id, "fils", droit, set()))
        return lus[cadet.id]

    # Deux frères : le cadet pense +10 de l'aîné, et sa chance vaut 1 − 10 / 100 de ce qu'elle serait.
    frere = 0.9
    assert chance(()) == pytest.approx(0.10 * frere) and chance((), 30) == pytest.approx((0.10 + 0.012 * 20) * frere)
    assert chance(("ambitieux",)) == pytest.approx(0.20 * frere) and chance(("loyal",)) == pytest.approx(0.03 * frere)
    monde.famille.conseils[SAVOIE] = {"chancelier": {"personne": cadet.id, "depuis": 0}}
    assert chance(()) == pytest.approx(0.03 * frere)
    assert H._contestants(monde, SAVOIE, chef, aine.id, V.LOINTAIN, 0, set()) == []


def test_la_contestation_ouvre_un_evenement_qui_dit_qui_reclame(monde, monkeypatch):
    _aine, cadet = _contester(monde, monkeypatch)
    fait, = _faits(monde, H.CONTESTATION)
    assert "conteste" in S.dire_le_fait(monde.famille, fait)
    _ouvrir(monde)
    siege = _fiche(monde, SAVOIE)
    assert monde.evenements[SAVOIE] == {"identifiant": "succession", "ouvert": monde.ticks_ecoules,
                                        "lieux": [[siege.cell_id, siege.rang]], "personne": cadet}
    document = E.document_de_l_evenement(monde, SAVOIE)["evenement"]
    assert document["personne"]["id"] == cadet and document["personne"]["lien"] == "son frère"
    terre, silence, exil = document["choix"]
    assert terre["refus"] is None and (terre["terre"]["cell_id"], terre["terre"]["rangs"]) == (CHAMBERY, list(VILLAGE))
    assert terre["terre"]["nom"]
    assert silence["refus"] is None and silence["florins"] == 6_000 and exil["refus"] is None and exil["hote"]
    decision, = [d for d in document_des_decisions(monde, SAVOIE)["decisions"] if d["cle"].startswith("evenement:succession")]
    mots = _controler(monde, decision["rangees"], [x["geste"] for x in decision["choix"]], ())
    assert document["personne"]["nom"] in mots and not any(cadet in mot for mot in mots)
    assert decision["rangees"][0]["vers"] == {"ou": "page", "quoi": "personne", "sujet": cadet}


def test_sans_village_pas_de_terre_a_donner(monde, monkeypatch):
    _sans_village(monde)
    _contester(monde, monkeypatch)
    _ouvrir(monde)
    terre = E.document_de_l_evenement(monde, SAVOIE)["evenement"]["choix"][0]
    assert terre["refus"] == "vous n'avez pas de terre à lui donner" and terre["terre"] is None
    assert "pas de terre" in _refus(monde, {"type": "repondre_evenement", "maison": SAVOIE, "choix": TERRE})


def test_donner_une_terre(monde, monkeypatch):
    _aine, cadet = _contester(monde, monkeypatch)
    _ouvrir(monde)
    droit = _droit(monde, SAVOIE)
    assert E.document_de_l_evenement(monde, SAVOIE)["evenement"]["choix"][0]["terre"]["nom"]
    _repondre(monde, TERRE)
    maison, = monde.famille.apanages
    assert monde.chefs[maison]["personnage"] == cadet and not monde.famille.contestations and not monde.evenements
    assert _droit(monde, SAVOIE) == pytest.approx(droit + 5)


def test_acheter_son_silence(monde, monkeypatch):
    _aine, cadet = _contester(monde, monkeypatch)
    _ouvrir(monde)
    pieces, tresor = MO.total(monde.monnaie), MO.tresor_de(monde, SAVOIE)
    I.recevoir_intention(monde, {"type": "repondre_evenement", "maison": SAVOIE, "choix": SILENCE})
    assert I.pieces_libres(monde, SAVOIE) == tresor - 6_000
    engine._appliquer_intentions(monde)
    assert MO.tresor_de(monde, SAVOIE) == tresor - 6_000 and MO.total(monde.monnaie) == pytest.approx(pieces)
    assert monde.monnaie.comptes[SAVOIE][MO.EN_COURS][MO.SUCCESSION] == -6_000
    assert "ambitieux" not in _personne(monde, cadet).traits and _personne(monde, cadet).maison == SAVOIE
    assert not monde.famille.contestations


def test_sans_florins_pas_de_silence(monde, monkeypatch):
    _contester(monde, monkeypatch)
    _ouvrir(monde)
    monde.monnaie.tresors[SAVOIE] = 10.0
    refus = _refus(monde, {"type": "repondre_evenement", "maison": SAVOIE, "choix": SILENCE})
    assert "florins" in refus


def test_un_choix_qui_ne_tient_plus_vaut_l_exil(monde, monkeypatch):
    _aine, cadet = _contester(monde, monkeypatch)
    _ouvrir(monde)
    I.recevoir_intention(monde, {"type": "repondre_evenement", "maison": SAVOIE, "choix": SILENCE})
    monde.monnaie.tresors[SAVOIE] = 0.0
    engine._appliquer_intentions(monde)
    assert _personne(monde, cadet).maison != SAVOIE and monde.famille.droits


@pytest.mark.parametrize("par_defaut", [False, True])
def test_chasse_il_trouve_un_prince_qui_soutient_son_droit(monde, monkeypatch, par_defaut):
    _aine, cadet = _contester(monde, monkeypatch)
    _ouvrir(monde)
    lecture = D.Lecture(monde)
    hote = H.hote_du_pretendant(lecture, SAVOIE)
    assert hote and hote != SAVOIE and M.foi(monde, lecture.par_id, hote) == M.foi(monde, lecture.par_id, SAVOIE)
    if par_defaut:
        _ouvrir(monde)
    else:
        _repondre(monde, EXIL)
    assert _personne(monde, cadet).maison == hote and not monde.famille.contestations and not monde.evenements
    raison = R.raison_de_guerre(monde, hote, SAVOIE)
    assert R.rivaux(monde, hote).get(SAVOIE, raison) == raison
    assert raison.regle == R.REGLE_PRETENDANT and "soutient son droit" in raison.texte
    assert "personne-" not in raison.texte and "grande-" not in raison.texte
    fait, = _faits(monde, H.PRETENDANT)
    assert "armes" in S.dire_le_fait(monde.famille, fait)
    # La revendication s'éteint avec le prétendant, et les autres restent.
    autres = [r for r in monde.revendications if r.raison.source != H.SOURCE]
    V.mourir(monde, cadet, "fievre")
    monde.ticks_ecoules += 1
    V.avancer(monde)
    assert not monde.famille.droits and list(monde.revendications) == autres
    assert R.raison_de_guerre(monde, hote, SAVOIE) != raison


def test_un_exile_ne_gouverne_pas_chez_son_hote(monde, monkeypatch):
    from sim import conseil

    _aine, cadet = _contester(monde, monkeypatch)
    femme = _ne(monde, "personne-femme-exilee", 24, sexe=F.FEMME)
    _changer(monde, femme.id, nee=None, conjoints=(cadet,))
    _changer(monde, cadet, conjoints=(femme.id,))
    _ouvrir(monde)
    _repondre(monde, EXIL)
    hote = _personne(monde, cadet).maison
    assert set(monde.famille.exiles) == {cadet, femme.id}
    # Le chef de l'hôte est un enfant, seul avec eux et une veuve de sa maison, plus jeune.
    chef = F.chef_de(monde, hote)
    for p in F.vivants(monde, hote):
        if p.id not in (chef.id, cadet, femme.id):
            F.ecrire(monde.famille, replace(p, mort=0))
    _changer(monde, chef.id, naissance=monde.ticks_ecoules - 8 * c.CALENDAR_DAYS_PER_YEAR, pere=None, mere=None)
    assert F.gouvernant(monde, hote).id == chef.id
    veuve = _ne(monde, "personne-veuve", 20, maison=hote, sexe=F.FEMME)
    _changer(monde, veuve.id, nee=None)
    assert F.gouvernant(monde, hote).id == veuve.id
    _changer(monde, veuve.id, mort=0)
    cousin = _ne(monde, "personne-cousin", 18, maison=hote)
    for exile in (cadet, femme.id):
        assert not conseil.peut_sieger(monde, hote, _personne(monde, exile))
        assert "exilé" in conseil.refus(monde, hote, "chancelier", exile)
    assert F.gouvernant(monde, hote).id == cousin.id
    # Veuve, la femme de l'exilé reste une exilée ; l'enfant qu'elle a chez l'hôte naît du sang de son père.
    V.mourir(monde, cadet, "fievre")
    _changer(monde, cousin.id, mort=0)
    assert F.gouvernant(monde, hote).id == chef.id
    _changer(monde, femme.id, terme=monde.ticks_ecoules, pere_attendu=cadet)
    monkeypatch.setitem(F.regles_de_la_famille()["naissances"], "mort_nes", 0)
    V._accoucher(monde, _personne(monde, femme.id), F.regles_de_la_famille())
    ne = next(p for p in F.vivants(monde, hote) if p.mere == femme.id)
    assert ne.nee == SAVOIE and ne.id in monde.famille.exiles


def test_une_revendication_passe_son_terme(monde, monkeypatch):
    _contester(monde, monkeypatch)
    _ouvrir(monde)
    _repondre(monde, EXIL)
    monde.ticks_ecoules = monde.famille.droits[0]["fin"]
    H.avancer_les_droits(monde)
    assert not monde.famille.droits and all(r.raison.source != H.SOURCE for r in monde.revendications)


def test_le_pretendant_mort_l_affaire_se_clot(monde, monkeypatch):
    _aine, cadet = _contester(monde, monkeypatch)
    _ouvrir(monde)
    V.mourir(monde, cadet, "fievre")
    assert "n'est plus là" in _refus(monde, {"type": "repondre_evenement", "maison": SAVOIE, "choix": EXIL})
    droit = _droit(monde, SAVOIE)
    _ouvrir(monde)
    assert not monde.evenements and _droit(monde, SAVOIE) == droit and not monde.famille.droits


def test_une_maison_hors_de_la_carte_tranche_seule(monde, monkeypatch):
    _aine, cadet = _contester(monde, monkeypatch)
    monde.maisons = tuple(replace(m, cell_id=None, rang=None, hors_carte="ailleurs") if m.id == SAVOIE else m
                          for m in monde.maisons)
    droit = _droit(monde, SAVOIE)
    _ouvrir(monde)
    assert not monde.evenements and not monde.famille.contestations
    assert _droit(monde, SAVOIE) == pytest.approx(droit - 8)


def test_la_faim_et_la_succession_passent_l_une_apres_l_autre(monde, monkeypatch):
    from sim import modificateurs

    _contester(monde, monkeypatch)
    siege = _fiche(monde, SAVOIE)
    monde.ticks_ecoules += c.FENETRE_FLUX_TICKS - monde.ticks_ecoules % c.FENETRE_FLUX_TICKS
    lieu = [siege.cell_id, siege.rang]
    modificateurs.poser(monde, E.IDENTIFIANT_FAMINE, E.SOURCE_FAMINE, {"lieu": lieu})
    E.au_mois(monde)
    assert monde.evenements[SAVOIE]["identifiant"] == "succession"
    _repondre(monde, EXIL)
    E.au_mois(monde)
    assert monde.evenements[SAVOIE]["identifiant"] == "famine" and "personne" not in monde.evenements[SAVOIE]


@pytest.mark.parametrize("champ, valeur, motif", [
    ("pretendant", "duel", "pretendant"), ("pretendant", None, "pretendant"), ("tue", True, "champ inconnu"),
])
def test_un_choix_d_une_succession_mal_forme_est_refuse(champ, valeur, motif):
    import tomllib
    document = tomllib.loads(E._CHEMIN.read_text(encoding="utf-8"))
    document["evenements"]["succession"]["choix"][0][champ] = valeur
    with pytest.raises(E.EvenementInvalide, match=motif):
        E.lire_evenements(document)


@pytest.mark.parametrize("champ, abimer", [
    ("succession.mineur", lambda s: s.update(mineur="dix")),
    ("succession.freres_au_plus", lambda s: s.update(freres_au_plus=1.5)),
    ("succession.droit.fils", lambda s: s["droit"].update(fils=-1)),
    ("succession.contestation.au_plus", lambda s: s["contestation"].update(au_plus=2)),
    ("succession.pretendant.annees", lambda s: s["pretendant"].update(annees=0)),
    ("succession.changer_la_loi.droit", lambda s: s["changer_la_loi"].update(droit=5)),
    ("succession.intrus", lambda s: s.update(intrus=1)),
])
def test_des_regles_de_succession_mal_formees_sont_refusees(champ, abimer):
    regles = F.charger_regles()
    abimer(regles["succession"])
    with pytest.raises(F.FamilleInvalide, match=champ):
        F.lire_regles(regles)


# ---------- Changer la loi ----------

def _loi(loi, maison=SAVOIE):
    return {"type": "changer_la_loi", "maison": maison, "loi": loi}


def test_changer_la_loi_coute_de_la_plume_et_du_droit(monde):
    monde.ticks_ecoules = c.CALENDAR_DAYS_PER_YEAR
    _poser(monde, SAVOIE, plume=100.0)
    assert isinstance(I.recevoir_intention(monde, _loi("partage")), G.ChangerLaLoi)
    engine._appliquer_intentions(monde)
    etat = J.etat(monde, SAVOIE, J.charger_regles())
    assert (etat["plume"], etat["droit"], SU.loi(monde, SAVOIE)) == (40, 40, "partage")
    _poser(monde, SAVOIE, plume=100.0)
    assert "déjà changé sous ce règne" in _refus(monde, _loi("males"))
    assert "change la loi" in S.dire_le_fait(monde.famille, _faits(monde, H.LOI)[0])


def test_les_refus_de_la_loi(monde):
    _poser(monde, SAVOIE, plume=100.0)
    assert "règne depuis trop peu" in _refus(monde, _loi("partage"))
    monde.ticks_ecoules = c.CALENDAR_DAYS_PER_YEAR
    assert "inconnue" in _refus(monde, _loi("election"))
    assert "déjà la loi" in _refus(monde, _loi("males"))
    institution = next(m.id for m in monde.maisons if m.sorte == F.INSTITUTION and F.chef_de(monde, m.id))
    assert "institution" in _refus(monde, _loi("males", institution))
    _poser(monde, SAVOIE, plume=59.0)
    assert "Plume" in _refus(monde, _loi("partage"))
    _poser(monde, SAVOIE, plume=100.0, droit=0)
    assert "Droit" in _refus(monde, _loi("partage"))
    _poser(monde, SAVOIE, droit=50)
    _changer(monde, AMEDEE, naissance=monde.ticks_ecoules - 8 * c.CALENDAR_DAYS_PER_YEAR)
    assert "mineur" in _refus(monde, _loi("partage"))


def test_la_plume_de_la_loi_est_engagee_avec_les_autres(monde):
    monde.ticks_ecoules = c.CALENDAR_DAYS_PER_YEAR
    _poser(monde, SAVOIE, plume=100.0, concorde=0)
    geste = next(n for n, g in J.charger_regles().gestes.items() if "plume" in g["cout"])
    concorde = {"type": "depenser_jauge", "maison": SAVOIE, "geste": geste}
    I.recevoir_intention(monde, _loi("partage"))
    assert "Plume" in _refus(monde, concorde)
    assert "change déjà demain" in _refus(monde, _loi("ainesse"))
    monde.intentions_en_attente.clear()
    I.recevoir_intention(monde, concorde)
    assert "Plume" in _refus(monde, _loi("partage"))


# ---------- La maison du joueur ----------

def _choisir(monde, maison):
    I.recevoir_intention(monde, {"type": "choisir_depart", "maison": maison})
    engine._appliquer_intentions(monde)
    assert monde.maison_du_joueur == maison


def _un_petit_seigneur(monde):
    """Un petit seigneur majeur que le joueur peut prendre et dont la maison plausible a des enfants."""
    for fiche in sorted(monde.maisons, key=lambda m: m.id):
        if fiche.sorte == "plausible" and fiche.suzerain == SAVOIE and F.age(F.chef_de(monde, fiche.id), 0) >= 40:
            essai = copy.deepcopy(monde)
            F.suivre_la_maison(essai, fiche.id)
            if len(essai.famille.membres[fiche.id]) > 2:
                return fiche.id
    raise AssertionError("aucun petit seigneur avec une famille")


def test_un_petit_seigneur_choisi_a_une_famille(monde):
    monde.ticks_ecoules = 0
    maison = _un_petit_seigneur(monde)
    assert maison not in monde.famille.suivies and len(monde.famille.membres[maison]) == 1
    _choisir(monde, maison)
    chef = F.chef_de(monde, maison)
    terre = chef.nom.partition(", seigneur ")[2]
    enfants = [p for p in F.vivants(monde, maison) if p.pere == chef.id]
    assert maison in monde.famille.suivies and enfants and terre
    assert all(p.nom == f"{p.prenom} {terre}" for p in enfants) and SU.loi(monde, maison) == SU.MALES
    assert S.document_de_la_famille(monde, maison, noms_depuis_monde(monde))["suivie"]


def test_le_joueur_garde_sa_maison_et_continue_avec_l_heritier(monde):
    maison = _un_petit_seigneur(monde)
    _choisir(monde, maison)
    chef = F.chef_de(monde, maison)
    fils = _ne(monde, "personne-fils", 25, maison=maison, pere=chef.id).id
    for p in F.vivants(monde, maison):
        if p.id not in (chef.id, fils):
            F.ecrire(monde.famille, replace(p, mort=0))
    V.mourir(monde, chef.id, "fievre")
    assert monde.maison_du_joueur == maison and monde.chefs[maison]["personnage"] == fils
    V.mourir(monde, fils, "fievre")
    assert monde.famille.regnes[maison]["titre"] == V.LOINTAIN and F.chef_de(monde, maison).mort is None
    # Ses morts restent nommés.
    assert _personne(monde, chef.id).mort == monde.ticks_ecoules


def test_le_joueur_peut_perdre_une_terre(monde):
    monde.maison_du_joueur = SAVOIE
    chef, _fils, _prises = _partage(monde)
    V.mourir(monde, chef.id, "fievre")
    assert not {(CHAMBERY, rang) for rang in VILLAGE} & _tenus(monde, SAVOIE) and monde.maison_du_joueur == SAVOIE


def test_une_maison_sans_chef_connu_en_recoit_un_quand_le_joueur_la_prend(monde):
    monde.ticks_ecoules = 0
    maison = next(m.id for m in monde.maisons
                  if m.sorte != "plausible" and F.chef_de(monde, m.id) is None and _tenus(monde, m.id))
    _choisir(monde, maison)
    chef = F.chef_de(monde, maison)
    assert maison in monde.famille.suivies and chef.origine == F.PLAUSIBLE and F.age(chef, 0) >= 25
    V.mourir(monde, chef.id, "fievre")
    assert F.chef_de(monde, maison).mort is None


def test_le_service_ne_laisse_changer_que_sa_propre_loi(monde):
    with _service_local() as (serveur, port):
        serveur.world.__dict__.update(copy.deepcopy(monde.__dict__))

        def poster():
            return requete_service(port, "/intention", "POST", json.dumps(_loi("partage")).encode())

        statut, refus, _ = poster()
        assert statut >= 400 and "départ non appliqué" in refus["erreur"]
        serveur.world.maison_du_joueur = FRANCE
        statut, refus, _ = poster()
        assert statut >= 400 and "maison interdite" in refus["erreur"]


def test_une_seigneurie_de_depart_ne_change_rien_a_la_famille(monde):
    avant = monde.famille.en_document()
    I.recevoir_intention(monde, {"type": "choisir_depart", "seigneurie": 1})
    engine._appliquer_intentions(monde)
    assert monde.famille.en_document() == avant


# ---------- Ce qu'on annonce ----------

@pytest.mark.parametrize("cas", ["village", "partage", "heritage", "seul"])
def test_ce_qu_on_annonce_est_ce_qui_arrive(monde, cas):
    _poser(monde, SAVOIE, droit=30)
    if cas in ("village", "partage"):
        _partage(monde, fils=2, terres=2 if cas == "partage" else 0)
    elif cas == "heritage":
        _fille_mariee(monde)
    else:
        for p in F.vivants(monde, SAVOIE):
            if p.id != AMEDEE:
                F.ecrire(monde.famille, replace(p, mort=0))
    avant = monde.famille.en_document(), monde.to_dict()["cells"]
    annonce = S.document_de_la_famille(monde, SAVOIE, noms_depuis_monde(monde))["succession"]
    assert (monde.famille.en_document(), monde.to_dict()["cells"]) == avant
    V.mourir(monde, F.chef_de(monde, SAVOIE).id, "fievre")
    nouveau = monde.chefs[SAVOIE]["personnage"]
    assert monde.famille.regnes[SAVOIE]["titre"] == annonce["titre"]
    if cas in ("village", "partage"):
        assert nouveau == annonce["heritier"]
    else:
        assert annonce["heritier"] is None and annonce["titre"] == V.LOINTAIN
    assert _droit(monde, SAVOIE) == pytest.approx(annonce["droit"])
    assert bool(annonce["terres"]) == (cas != "seul")
    if cas == "village":
        assert [(t["cell_id"], t["rangs"]) for t in annonce["terres"]] == [(CHAMBERY, list(VILLAGE))]
    for terre in annonce["terres"]:
        lieux = monde.cells[terre["cell_id"]].lieux
        assert terre["nom"] and all(lieux[rang].maitre == terre["maison"] for rang in terre["rangs"])
        assert _personne(monde, terre["personne"]).maison == terre["maison"]
    assert annonce["contestation"] is None or 0 < annonce["contestation"]["chance"] <= 0.8


def test_le_nom_d_un_pays_est_celui_de_la_carte(monde):
    from sim.pays_servis import noms_des_pays_tenus

    noms = noms_des_pays_tenus(monde)
    assert noms and {m: H.nom_du_pays(monde, m) for m in noms} == noms


def test_la_famille_servie_dit_les_lois_la_contestation_et_l_apanage(monde, monkeypatch):
    noms = noms_depuis_monde(monde)
    _aine, cadet = _contester(monde, monkeypatch)
    document = S.document_de_la_famille(monde, SAVOIE, noms)
    assert document["contestation"]["personne"] == cadet and document["apanage"] is None
    assert [l["id"] for l in document["lois"]] == list(H.LOIS_A_CHOISIR)
    assert all(l["cout"] == {"plume": 60} and l["refus"] for l in document["lois"])
    _conquerir(monde, SAVOIE)
    H.trancher(monde, SAVOIE, H.TERRE)
    maison, = monde.famille.apanages
    assert S.document_de_la_famille(monde, maison, noms)["apanage"] == {"tronc": SAVOIE, "tronc_nom": "Savoie"}


# ---------- L'IA ----------

def _gestes_de(monde, maison):
    import zlib
    jour = zlib.crc32(maison.encode("utf-8")) % c.FENETRE_FLUX_TICKS
    monde.ticks_ecoules += (jour - monde.ticks_ecoules) % c.FENETRE_FLUX_TICKS
    return [g for g in IAF.decider(monde, [], None) if g["maison"]["id"] == maison]


@pytest.mark.parametrize("terres, tresor, choix, regle", [
    (3, 100_000.0, TERRE, IAF.REGLE_DE_LA_TERRE_DONNEE), (0, 100_000.0, SILENCE, IAF.REGLE_DU_SILENCE),
    (0, 7_000.0, EXIL, IAF.REGLE_DE_L_EXIL),
])
def test_l_ia_repond_a_la_succession_par_le_meme_chemin(monde, monkeypatch, terres, tresor, choix, regle):
    if terres:
        _conquerir(monde, SAVOIE, terres)
    _contester(monde, monkeypatch)
    _ouvrir(monde)
    monde.monnaie.tresors[SAVOIE] = tresor
    geste = next(g for g in _gestes_de(monde, SAVOIE) if g["intention"]["type"] == "repondre_evenement")
    assert (geste["intention"]["choix"], geste["raison"]["regle"]) == (choix, regle)
    I.recevoir_intention(monde, geste["intention"])
    assert not [g for g in _gestes_de(monde, SAVOIE) if g["intention"]["type"] == "repondre_evenement"]


def test_l_ia_quitte_le_partage_quand_son_droit_le_permet(monde):
    monde.ticks_ecoules = c.CALENDAR_DAYS_PER_YEAR
    _partage(monde)
    _poser(monde, SAVOIE, plume=100.0, droit=54)
    assert not [g for g in _gestes_de(monde, SAVOIE) if g["intention"]["type"] == "changer_la_loi"]
    _poser(monde, SAVOIE, droit=55)
    geste, = [g for g in _gestes_de(monde, SAVOIE) if g["intention"]["type"] == "changer_la_loi"]
    assert geste["intention"]["loi"] == "males" and geste["raison"]["regle"] == IAF.REGLE_DE_LA_LOI
    # Le jour où son pays dépense déjà sa Plume, la loi attend : la réserve ne paierait pas les deux.
    concorde = {"intention": {"type": "depenser_jauge", "maison": SAVOIE, "geste": "affermir_la_concorde"}}
    assert not [g for g in IAF.decider(monde, [], None, propositions=[concorde]) if g["intention"]["type"] == "changer_la_loi"]
    I.recevoir_intention(monde, geste["intention"])
    engine._appliquer_intentions(monde)
    assert SU.loi(monde, SAVOIE) == "males"


# ---------- La sauvegarde ----------

def test_la_partie_sauvee_garde_la_succession(depart, monde, monkeypatch):
    chef, _fils, _prises = _partage(monde)
    V.mourir(monde, chef.id, "fievre")
    del monde.famille.lois[SAVOIE]
    _contester(monde, monkeypatch)
    _ouvrir(monde)
    _repondre(monde, EXIL)
    assert monde.famille.apanages and monde.famille.droits and monde.famille.exiles
    assert (CHAMBERY, VILLAGE[0]) not in _tenus(monde, SAVOIE)
    relu, _service = SV.relire(SV.emballer(SV.capturer(monde, {}), {}), depart)
    assert relu.to_dict() == monde.to_dict()
    assert relu.famille == monde.famille and relu.revendications == monde.revendications


# ---------- Vingt ans ----------

def _vingt_ans(monde) -> tuple:
    """Les familles seules, avec leurs mois de jauges et d'événements, vingt ans durant : `(issues des contestations,
    jours de chaque appel à `famille_vie.avancer` qui a vu une succession, des autres)`, en secondes."""
    monde.ticks_ecoules = 0
    for maison in monde.famille.suivies:
        monde.monnaie.comptes[maison] = {MO.EN_COURS: {}, MO.CLOS: {MO.IMPOT: MO.recettes_prevues(monde, maison)}}
    issues, avec, sans = collections.Counter(), [], []
    for tick in range(1, 20 * c.CALENDAR_DAYS_PER_YEAR + 1):
        monde.ticks_ecoules = tick
        successeurs = dict(monde.chefs)
        debut = time.perf_counter()
        V.avancer(monde)
        duree = time.perf_counter() - debut
        changes = any(monde.chefs[m] != successeurs[m] and m in monde.famille.suivies for m in successeurs)
        (avec if changes else sans).append(duree)
        MO.avancer(monde)
        if J.mois_ecoule(monde):
            J.mettre_a_jour(monde)
            E.au_mois(monde)
        for geste in IAF.decider(monde, [], None, tick >= c.FENETRE_FLUX_TICKS):
            if geste["intention"]["type"] == "repondre_evenement":
                issues[geste["intention"]["choix"]] += 1
            I.recevoir_intention(monde, geste["intention"])
        engine._appliquer_intentions(monde)
    return issues, avec, sans


def _bilan(monde, issues) -> str:
    faits = collections.Counter(f["sorte"] for f in monde.famille.chronique)
    successions = [f for f in monde.famille.chronique if f["sorte"] == V.SUCCESSION]
    titres = collections.Counter(f["titre"] for f in successions)
    # Un héritage et un mariage se notent dans les deux maisons.
    dots = {tuple(f["couple"]) for f in monde.famille.chronique if f["sorte"] == M.MARIAGE and f["dot"] and M.TERRE in f["dot"]}
    return (f"successions={len(successions)} titres={dict(sorted(titres.items()))} partages={faits[H.APANAGE]} "
            f"héritages={faits[H.HERITAGE] // 2} dots en terre={len(dots)} retours={faits[H.RETOUR]} "
            f"contestations={faits[H.CONTESTATION]} issues={dict(sorted(issues.items()))} exils={faits[H.PRETENDANT]} "
            f"lois={faits[H.LOI]} revendications vivantes={len(monde.famille.droits)} "
            f"suivies={len(monde.famille.suivies)} "
            f"vivants={sum(len(monde.famille.membres.get(m, ())) for m in monde.famille.suivies)}")


def test_vingt_ans_de_successions(depart):
    """Les successions, les terres qui passent et ce que l'IA fait des prétendants."""
    monde = copy.deepcopy(depart)
    habitants = _habitants(monde)
    issues, _avec, _sans = _vingt_ans(monde)
    faits = collections.Counter(f["sorte"] for f in monde.famille.chronique)
    successions = [f for f in monde.famille.chronique if f["sorte"] == V.SUCCESSION]
    print(_bilan(monde, issues))
    assert successions and faits[H.CONTESTATION] and sum(issues.values())
    # Des terres passent, par partage et par héritage, sans qu'un habitant se perde.
    assert faits[H.APANAGE] and faits[H.HERITAGE] and _habitants(monde) == habitants
    assert 3 * faits[H.CONTESTATION] < len(successions)
    # Aucune maison sans chef, et personne de mort dans les membres.
    assert all(F.chef_de(monde, m).mort is None for m in monde.famille.suivies)
    assert all(monde.famille.personnes[i].mort is None for ids in monde.famille.membres.values() for i in ids)
    assert math.isfinite(sum(monde.jauges[m]["droit"] for m in monde.jauges))
