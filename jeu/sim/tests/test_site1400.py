"""La ville dessinée de Chambéry : ce qu'elle doit aux habitants du monde, et ce que son terrain refuse."""

import copy
from http import HTTPStatus
import json
import math
import statistics

import pytest

import sim.constants as _constantes
from sim.foyers import ranger_en_foyers
from sim.intentions import IntentionRefusee, depart_hors_du_bourg, recevoir_intention, verifier_base
from sim.site1400 import EAU, PENTE, SOL, Site, SiteInvalide, _sites, document_du_site, site_de
from sim.tests.test_monde import lancer_service, requete_service
from sim.ville1400 import _Forme, _Grille, _recouvrent, base_de_cellule, emprise_de_rue
from sim.world import World

CHAMBERY, SAVOIE, BISKRA = 10433, "grande-12", 10103


@pytest.fixture(scope="module")
def monde():
    return World.charger(0)


@pytest.fixture(scope="module")
def site():
    return site_de(CHAMBERY)


@pytest.fixture(scope="module")
def foyers(monde):
    return ranger_en_foyers(monde.populations_bourg_amorcage[CHAMBERY]).nombre


def _dans(point, contour):
    x, y = point
    coupes = [a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
              for a, b in zip(contour, (*contour[1:], contour[0])) if (a[1] > y) != (b[1] > y)]
    return sum(c > x for c in coupes) % 2 == 1


def test_la_ville_loge_les_foyers_que_le_monde_compte(monde, site, foyers):
    base = base_de_cellule(monde, CHAMBERY)
    assert base["cell_id"] == CHAMBERY
    assert sum(m["foyers"] for m in base["maisons"]) == foyers > 1000
    assert len(base["maisons"]) > 400
    # Chaque maison tient sur son lot, et les lots se bâtissent dans leur ordre, sans en sauter.
    rangs = [m["lot"] for m in base["maisons"]]
    assert rangs == sorted(set(rangs)) == [lot.rang for lot in site.lots_ouverts(foyers)][:len(rangs)]
    assert all(m["emprise"][:2] == [[site.lots[m["lot"]].ax, site.lots[m["lot"]].ay], [site.lots[m["lot"]].bx, site.lots[m["lot"]].by]] for m in base["maisons"])
    # Une autre cellule garde la ville abstraite : des maisons sans lot.
    autre = base_de_cellule(monde, BISKRA)
    assert autre["maisons"] and all("lot" not in m for m in autre["maisons"])


def test_chaque_quartier_a_sa_classe_et_ses_maisons(site, foyers):
    """Un lot est du seul quartier qui contient sa maison, et la classe d'un quartier se lit dans ses maisons."""
    zones, classes = site.document["zones"], {}
    assert len({zone["nom"] for zone in zones}) == len(zones) >= 10
    for lot in site.lots:
        milieu = [statistics.fmean(point[k] for point in site.emprise(lot)) for k in range(2)]
        assert [rang for rang, zone in enumerate(zones) if _dans(milieu, zone["contour"])] == [lot.zone], lot.rang
        classes.setdefault(zones[lot.zone]["classe"], []).append(lot)
    assert set(classes) == {"nobles", "marchands", "clercs", "artisans", "tanneurs", "petites gens", "paysans"}
    assert min(len(lots) for lots in classes.values()) > 30, "un quartier presque vide"

    def moyenne(classe, quoi):
        return statistics.fmean(quoi(lot) for lot in classes[classe])

    fortunes = [moyenne(classe, lambda lot: lot.niveau) for classe in ("nobles", "marchands", "clercs", "artisans", "tanneurs", "petites gens")]
    assert fortunes == sorted(fortunes, reverse=True) and fortunes[0] - fortunes[-1] > 1
    assert moyenne("marchands", lambda lot: lot.etages) > 1.5 > 1 > moyenne("petites gens", lambda lot: lot.etages) > moyenne("paysans", lambda lot: lot.etages)
    echoppes = {classe: moyenne(classe, lambda lot: lot.usage == "echoppe") for classe in classes}
    assert min(echoppes[c] for c in ("marchands", "artisans", "tanneurs")) > 2 * max(echoppes[c] for c in ("nobles", "clercs", "petites gens")) and echoppes["paysans"] == 0
    # Les paysans vivent hors les murs, tous les autres dedans ; et chaque quartier a des maisons debout le premier jour.
    assert all((zones[lot.zone]["classe"] == "paysans") == (lot.quartier in ("village", "faubourg")) for lot in site.lots)
    assert {site.lots[m["lot"]].zone for m in site.base(foyers)["maisons"]} == set(range(len(zones)))


def test_une_ville_plus_peuplee_a_plus_de_maisons_puis_se_serre(site):
    tailles = [1, 40, 300, 900, 2185, 9000]
    comptes = []
    for n in tailles:
        maisons = site.base(n)["maisons"]
        assert sum(m["foyers"] for m in maisons) == n
        assert min(m["foyers"] for m in maisons) >= 1
        comptes.append(len(maisons))
    assert comptes[0] == 1 and comptes == sorted(comptes)
    assert comptes[-1] == len(site.lots) < tailles[-1], "au-delà de ses lots, la ville serre ses foyers sans bâtir hors du plan"
    assert site.base(0)["maisons"] == []


def test_les_parties_de_la_ville_suivent_sa_taille(site):
    """Une petite ville n'a que son bourg ; une grande, son village, ses murs et sa forteresse."""
    seuils = site.document["seuils"]
    assert site.parties(1) == ()
    assert set(site.parties(max(seuils.values()))) == set(seuils) == {"village", "enceinte", "forteresse"}
    for partie, seuil in seuils.items():
        assert partie in site.parties(seuil) and partie not in site.parties(seuil - 1)
    petite, grande = site.base(seuils["village"] - 1), site.base(seuils["village"])
    quartiers = [{site.lots[m["lot"]].quartier for m in base["maisons"]} for base in (petite, grande)]
    assert "village" not in quartiers[0] and "village" in quartiers[1]
    noms = [{rue["nom"] for rue in base["rues"]} for base in (petite, grande)]
    assert "Rue de Lémenc" not in noms[0] and "Rue de Lémenc" in noms[1]


def test_la_moitie_du_sol_a_batir_reste_libre(site, foyers):
    compte = site.libre(foyers)
    assert compte["a_batir_m2"] > 500_000 and compte["a_batir_dans_les_murs_m2"] > 100_000
    assert compte["libre_m2"] >= compte["a_batir_m2"] / 2
    assert compte["libre_dans_les_murs_m2"] >= compte["a_batir_dans_les_murs_m2"] / 4
    # Le compte suit la ville : plus peuplée, elle laisse moins de sol, et l'écart est au moins celui de ses maisons.
    pleine = site.libre(4 * foyers)
    neuves = len(site.base(4 * foyers)["maisons"]) - len(site.base(foyers)["maisons"])
    assert neuves > 50 and compte["libre_m2"] - pleine["libre_m2"] > neuves * 50


def test_aucune_maison_ne_mord_sur_une_autre_ni_sur_ce_qui_l_entoure(site):
    """Tous les lots, bâtis ou à bâtir : ni voisine, ni rue, ni place, ni mur, ni eau, ni pente sous une maison."""
    grille = _Grille(_constantes.PAS_GRILLE_VILLE_1400_M)
    formes = [_Forme(site.emprise(lot)) for lot in site.lots]
    assert len(formes) > 500
    croisements = 0
    for forme in formes:
        for autre in grille.proches(forme):
            assert not _recouvrent(forme, autre, _constantes.TOLERANCE_CHEVAUCHEMENT_M), (forme.points, autre.points)
            croisements += 1
        grille.ajouter(forme)
    assert croisements > 500, "échantillon vide"
    for rue in site.document["rues"]:
        for a, b in zip(rue["axe"], rue["axe"][1:]):
            chaussee = _Forme(emprise_de_rue([a[:2], b[:2]], rue["largeur_m"]))
            assert not [f.points for f in grille.proches(chaussee) if _recouvrent(chaussee, f, _constantes.TOLERANCE_CHEVAUCHEMENT_M)], rue["nom"]
    murs = site.document["enceintes"][0]["contour"]
    for a, b in zip(murs, murs[1:]):
        mur = _Forme(emprise_de_rue([a, b], 3.6))
        assert not [f.points for f in grille.proches(mur) if _recouvrent(mur, f, _constantes.TOLERANCE_CHEVAUCHEMENT_M)]
    place = _Forme(site.document["place"])
    assert not [f.points for f in grille.proches(place) if _recouvrent(place, f, _constantes.TOLERANCE_CHEVAUCHEMENT_M)]
    for lot in site.lots:
        assert site.refus_du_terrain(site.emprise(lot), True) is None, lot.rang
        dedans = [_dans(p, murs) for p in site.emprise(lot)]
        assert all(dedans) if lot.quartier in ("bourg", "terrasse") else not any(dedans), lot.rang


def test_le_terrain_refuse_la_falaise_et_la_riviere(monde, site):
    assert {SOL, PENTE, EAU} == set("".join(site.terrain))
    forteresse = site.document["forteresse"]
    assert site.hauteur(-250, -150) == pytest.approx(forteresse["niveau"], abs=0.2)
    assert site.hauteur(-250, -150) - site.hauteur(-60, -20) > 35, "l'éperon domine le bourg"
    assert site.pente(-60, -20) < 0.05 < site.document["pente_max"]
    eau = site.document["eau"]["axe"]
    assert all(a[2] >= b[2] for a, b in zip(eau, eau[1:])) or all(a[2] <= b[2] for a, b in zip(eau, eau[1:])), "la rivière ne remonte pas"
    def carre(x, y, c=6):
        return [[x, y], [x + c, y], [x + c, y + c], [x, y + c]]
    assert site.refus_du_terrain(carre(60, 195), True) is None
    assert "pente trop raide" in site.refus_du_terrain(carre(-190, -120), True)
    assert "dans l'eau" in site.refus_du_terrain(carre(60, 266), True)
    assert "hors du site" in site.refus_du_terrain(carre(990, 0, 40), True)
    # Le même refus passe par la garde des gestes : le joueur et l'IA l'entendent.
    with pytest.raises(IntentionRefusee, match="pente trop raide"):
        verifier_base(monde, CHAMBERY, contour=carre(-190, -120))
    with pytest.raises(IntentionRefusee, match="dans l'eau"):
        verifier_base(monde, CHAMBERY, points=[[60, 266], [70, 268]], largeur_m=4)
    verifier_base(monde, CHAMBERY, contour=carre(60, 195))
    with pytest.raises(IntentionRefusee, match="maison de 1400"):
        verifier_base(monde, CHAMBERY, contour=base_de_cellule(monde, CHAMBERY)["maisons"][0]["emprise"])


def test_une_route_neuve_part_du_bord_de_la_ville(monde, site, foyers):
    """L'IA et le joueur tracent leurs routes hors les murs : aucune direction ne bute sur une maison."""
    acceptees = 0
    for degres in range(0, 360, 10):
        (x, y), (ux, uy) = depart_hors_du_bourg(monde, CHAMBERY, math.radians(degres), _constantes.IA_LARGEUR_ROUTE_M)
        fin = [x + ux * _constantes.IA_LONGUEUR_ROUTE_M, y + uy * _constantes.IA_LONGUEUR_ROUTE_M]
        assert math.hypot(x, y) > 100 and math.hypot(*fin) > math.hypot(x, y)
        try:
            verifier_base(monde, CHAMBERY, points=[[x, y], fin], largeur_m=_constantes.IA_LARGEUR_ROUTE_M)
            acceptees += 1
        except IntentionRefusee as refus:
            assert "maison de 1400" not in str(refus), degres
    assert acceptees >= 20, "seuls l'éperon et la rivière refusent une route"
    assert depart_hors_du_bourg(monde, BISKRA, 0.0, 4) is None


def test_le_chateau_est_clos_des_son_enceinte(site):
    """À partir de la deuxième étape, chaque bout de mur touche un autre mur ou le flanc d'une porte."""
    ouvrages = site.document["forteresse"]["ouvrages"]
    for etape in range(2, len(site.document["forteresse"]["etapes"]) + 1):
        tenus = [o for o in ouvrages if o["etape"] <= etape <= o.get("jusqu_a", etape)]
        bouts = [tuple(p) for o in tenus if o["sorte"] == "courtine" for p in (o["points"][0], o["points"][-1])]
        portes = [(o["x"], o["y"]) for o in tenus if o["sorte"] == "porte"]
        assert len(bouts) >= 4 and portes
        for bout in bouts:
            aux_portes = [abs(abs(bout[0] - x) - 3.75) < 0.5 and abs(bout[1] - y) < 3 for x, y in portes]
            assert bouts.count(bout) > 1 or any(aux_portes), f"étape {etape} : un mur s'arrête dans le vide en {bout}"


def test_la_forteresse_commence_par_une_tour_un_logis_un_mur_et_grandit(site):
    forteresse = site.document["forteresse"]
    etapes = range(1, len(forteresse["etapes"]) + 1)
    assert len(etapes) >= 4
    def tient(ouvrage, etape):
        return ouvrage["etape"] <= etape and etape <= ouvrage.get("jusqu_a", etape)
    par_etape = [[o for o in forteresse["ouvrages"] if tient(o, e)] for e in etapes]
    assert {o["sorte"] for o in par_etape[0]} == {"tour_carree", "logis", "courtine", "pont"}
    for avant, apres in zip(par_etape, par_etape[1:]):
        assert len(apres) > len(avant) or {o["sorte"] for o in apres} != {o["sorte"] for o in avant}
        assert [o for o in apres if o not in avant], "une étape bâtit quelque chose"
    assert {"donjon", "chapelle", "porte", "tour_ronde", "grosse_tour"} <= {o["sorte"] for o in par_etape[-1]}
    # Tout tient dans la cour ou sur l'ouvrage qui y mène, au niveau du château.
    for ouvrage in forteresse["ouvrages"]:
        for x, y in ouvrage.get("points", [(ouvrage.get("x"), ouvrage.get("y"))]):
            assert abs(site.hauteur(x, y) - forteresse["niveau"]) < 14, ouvrage


def test_le_site_ne_change_ni_le_monde_ni_lui_meme(monde, site, foyers):
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    premiere, seconde = base_de_cellule(monde, CHAMBERY), base_de_cellule(monde, CHAMBERY)
    premiere["cell_id"] = -1
    assert seconde["cell_id"] == CHAMBERY and seconde["maisons"] == base_de_cellule(monde, CHAMBERY)["maisons"]
    assert document_du_site(CHAMBERY, foyers) == document_du_site(CHAMBERY, foyers)
    assert json.dumps(monde.to_dict(), sort_keys=True) == avant
    assert document_du_site(BISKRA, 71) is None and set(_sites()) == {CHAMBERY}


@pytest.mark.parametrize("alterer, attendu", [
    (lambda d: d.pop("pente_max"), "champ pente_max absent"),
    (lambda d: d["seuils"].pop("village"), "seuil village absent"),
    (lambda d: d["relief"]["lignes"].pop(), "relief de 401 points"),
    (lambda d: d["relief"]["lignes"][3].pop(), "relief de 401 points"),
    (lambda d: d["lots"].update(lignes=[]), "lots absents"),
    (lambda d: d["lots"]["lignes"][0].__setitem__(d["lots"]["champs"].index("foyers"), 0), "lot sans foyer"),
    (lambda d: d.pop("zones"), "champ zones absent"),
    (lambda d: d["zones"].pop(), "lot hors de toute zone"),
    (lambda d: d["lots"]["champs"].__setitem__(d["lots"]["champs"].index("zone"), "autre"), "lot hors de toute zone"),
])
def test_un_site_incomplet_se_refuse_en_disant_quoi(site, alterer, attendu):
    document = copy.deepcopy(site.document)
    alterer(document)
    with pytest.raises(SiteInvalide, match=attendu):
        Site(document, "essai")


def test_le_service_sert_le_site_et_ses_maisons(foyers):
    with lancer_service(0) as port:
        statut, document, octets = requete_service(port, f"/site?cell={CHAMBERY}")
        assert statut == HTTPStatus.OK and document["cell_id"] == CHAMBERY and document["nom"] == "Chambéry"
        jour = document["premier_jour"]
        assert jour["foyers"] == foyers and jour["forteresse"] == jour["enceinte"] == 1 and "village" in jour["parties"]
        assert jour["libre_m2"] * 2 >= jour["a_batir_m2"]
        assert len(document["terrain"]["lignes"]) == document["relief"]["cote"] - 1
        assert requete_service(port, f"/site?cell={CHAMBERY}")[2] == octets
        plan = requete_service(port, f"/plan?cell={CHAMBERY}")[1]
        assert sum(m["foyers"] for m in plan["base"]["maisons"]) == foyers
        assert all(0 <= m["lot"] < len(document["lots"]["lignes"]) for m in plan["base"]["maisons"])
        occupation = requete_service(port, f"/occupation?cell={CHAMBERY}")[1]
        assert len(occupation["base"]) == len(plan["base"]["maisons"])
        statut, erreur, _ = requete_service(port, f"/site?cell={BISKRA}")
        assert statut == HTTPStatus.NOT_FOUND and "sans site" in erreur["erreur"]
        for fautive in ("/site", "/site?cell=", "/site?cell=abc", "/site?cell=1&cell=2"):
            assert requete_service(port, fautive)[0] == HTTPStatus.BAD_REQUEST, fautive


def test_le_joueur_de_savoie_trace_hors_les_murs(monde):
    """Le chemin du joueur, de bout en bout : il choisit la Savoie, puis dépose une route que la ville et le terrain acceptent."""
    monde = copy.deepcopy(monde)
    recevoir_intention(monde, {"type": "choisir_depart", "maison": SAVOIE})
    geste = {"type": "tracer_route", "maison": SAVOIE, "cell": CHAMBERY, "largeur_m": 4}
    recevoir_intention(monde, {**geste, "points": [[380, -90], [440, -120]]})
    with pytest.raises(IntentionRefusee, match="maison de 1400"):
        recevoir_intention(monde, {**geste, "points": [[0, -30], [120, -30]]})
    with pytest.raises(IntentionRefusee, match="pente trop raide"):
        recevoir_intention(monde, {**geste, "points": [[-160, -20], [-240, -60]]})
