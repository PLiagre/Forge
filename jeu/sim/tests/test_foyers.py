"""Preuves et contre-épreuves des foyers par métier, niveau 2."""

import copy
import hashlib
import json
import math
import pathlib
import random
import statistics

import pytest

import sim.constants as _constantes
from sim import foyers, service
from sim.aggregation import bourg_depuis_monde
from sim.engine import tick
from sim.metiers import metiers_de_la_ville
from sim.model import Cell, cellule_vers_dict, lire_habitants_par_metier
from sim.world import World
import sim.engine as engine
from sim.model import (ecrire_habitants_par_metier, ecrire_stock_marchandise,
                       lire_stock_marchandise)


def _controler_somme(metiers, population):
    assert sum(metiers.values()) == population
    assert all(type(n) is int and n > 0 for n in metiers.values())


def test_aller_retour(monkeypatch):
    monde = World.charger(0)
    comptes = [0, 1, 4, 5, 100, 103] + [
        n for cell in monde.cells.values()
        for n in lire_habitants_par_metier(cell).values()
    ]

    def controler(desagreger):
        for n in comptes:
            assert desagreger(foyers.ranger_en_foyers(n)) == n

    with pytest.raises(AssertionError):
        controler(lambda f: f.complets * f.taille)
    controler(foyers.rendre_les_personnes)
    assert foyers.ranger_en_foyers(100) == foyers.Foyers(5, 20, 0)
    assert foyers.ranger_en_foyers(103) == foyers.Foyers(5, 20, 3)
    assert foyers.ranger_en_foyers(100).nombre == 20
    assert foyers.ranger_en_foyers(103).nombre == 21
    with pytest.raises(AttributeError):
        foyers.ranger_en_foyers(103).dernier = 0
    monkeypatch.setattr(_constantes, "TAILLE_FOYER", 10)
    assert foyers.ranger_en_foyers(103) == foyers.Foyers(10, 10, 3)
    print(f"allers_retours={len(comptes)}")
    assert len(comptes) > len(monde.cells) > 0


def test_amorcage(monkeypatch):
    monde = World.charger(0)
    bourgs = {b.cell_id: b.habitants_du_bourg for b in bourg_depuis_monde(monde)}
    avec = sans = 0
    for cid, cell in monde.cells.items():
        metiers = lire_habitants_par_metier(cell)
        _controler_somme(metiers, cell.population)
        part = _constantes.part_miniere_de(
            monde.carte[cid].get("gisements") or [],
            _constantes.facteurs_richesse_extraction(),
        )
        mineurs = int(cell.population * part)
        # Une ville dessinée a ses gens de métier, pris aux paysans de son bourg ; elle seule en a.
        de_metier = sum(n for metier, n in metiers.items() if metier in metiers_de_la_ville())
        assert (de_metier > 0) == (cid in monde.metiers)
        assert metiers.get(_constantes.METIER_MINEURS, 0) == mineurs == bourgs[cid] - de_metier
        assert metiers.get(_constantes.METIER_PAYSANS, 0) == cell.population - mineurs - de_metier
        assert set(metiers) <= {_constantes.METIER_MINEURS, _constantes.METIER_PAYSANS} | metiers_de_la_ville()
        avec += mineurs > 0
        sans += mineurs == 0
        if not mineurs:
            assert _constantes.METIER_MINEURS not in metiers
    assert avec > 0 and sans > 0 and monde.metiers

    def proportion(m):
        return sum(c.habitants_par_metier.get(_constantes.METIER_MINEURS, 0)
                   for c in m.cells.values()) / sum(c.population for c in m.cells.values())

    monkeypatch.setattr(_constantes, "PART_MINIERE_PAR_GISEMENT",
                        _constantes.PART_MINIERE_PAR_GISEMENT * 2)
    assert proportion(World.charger(0)) > proportion(monde)
    print(f"cellules_avec_mineurs={avec} cellules_sans_mineurs={sans} "
          f"cellules_contrôlées={len(monde.cells)}")
    assert avec + sans == len(monde.cells) > 0


def test_ecriture():
    monde = copy.deepcopy(World.charger(0))
    avec = min(cid for cid, c in monde.cells.items()
               if _constantes.METIER_MINEURS in c.habitants_par_metier)
    sans = min(cid for cid, c in monde.cells.items()
               if _constantes.METIER_MINEURS not in c.habitants_par_metier)
    verifications = 0
    for cid in (avec, sans):
        cell = monde.cells[cid]
        for n in (0, 1, 100):
            cell.population = n
            assert cell.population == n
            _controler_somme(cell.habitants_par_metier, n)
            verifications += 1
        cell.population += 1
        assert cell.population == 101
        _controler_somme(cell.habitants_par_metier, 101)
        cell.population += 1000
        assert cell.population == 1101
        _controler_somme(cell.habitants_par_metier, 1101)
        cell.population -= 1000
        assert cell.population == 101
        _controler_somme(cell.habitants_par_metier, 101)
        cell.population = int(cell.population) + 1
        assert cell.population == 102
        _controler_somme(cell.habitants_par_metier, 102)
        verifications += 4
        cell.population = 0
        assert cell.habitants_par_metier == {}
        cell.population = 7
        assert cell.habitants_par_metier == {_constantes.METIER_PAYSANS: 7}
        for n in (-1, 2.5, True):
            avant = cellule_vers_dict(cell)
            with pytest.raises(foyers.FoyersInvalides):
                cell.population = n
            assert cellule_vers_dict(cell) == avant
    metiers = {"mineurs": 100, "paysans": 900}
    assert foyers.repartir(metiers, 999) == {"mineurs": 99, "paysans": 900}
    assert metiers == {"mineurs": 100, "paysans": 900}
    assert foyers.repartir({"paysans": 1, "mineurs": 1}, 1) == {"mineurs": 1}
    assert foyers.repartir(metiers, 1000) == metiers
    cell = Cell(cell_id=avec, area_km2=10.0, population=1000,
                habitants_par_metier=metiers)
    cell.population = 999
    assert cell.population == 999 and cell.habitants_par_metier == {"mineurs": 99, "paysans": 900}
    grand = 10**30 + 1
    cell.population = grand
    _controler_somme(cell.habitants_par_metier, grand)
    with pytest.raises(AssertionError):
        _controler_somme({m: 999 * n // 1000 for m, n in metiers.items()}, 999)
    monde = World.charger(0)
    rng = random.Random(0)
    for _ in range(30):
        tick(monde, rng)
        for cell in monde.cells.values():
            _controler_somme(cell.habitants_par_metier, cell.population)
            verifications += 1
    print(f"vérifications={verifications}")
    assert verifications > len(monde.cells) > 0


def test_non_calcule(monkeypatch):
    # L'identifiant se lit du monde, même pour les cellules construites à la main.
    cid = min(World.charger(0).cells)

    def cellule(metiers=None):
        return Cell(cell_id=cid, area_km2=10.0, population=50,
                    habitants_par_metier=metiers)

    cell = cellule()
    assert lire_habitants_par_metier(cell) == cellule_vers_dict(cell)["foyers"] == -1
    cell.population = 60
    assert cell.population == 60 and lire_habitants_par_metier(cell) == -1
    coherent = cellule({"paysans": 50})
    copie = lire_habitants_par_metier(coherent)
    copie["paysans"] = 1
    assert lire_habitants_par_metier(coherent) == {"paysans": 50}
    refus = [lambda n=n: cellule({"paysans": n}) for n in (49, 0, -1, True, 2.5)]
    refus += [lambda: cellule({"": 50})]
    refus += [lambda n=n: foyers.ranger_en_foyers(n) for n in (-1, True, 2.5)]
    refus += [lambda args=args: foyers.Foyers(*args)
              for args in ((5, 1, 5), (5, -1, 0), (5, 0, -1), (0, 0, 0), (5, True, 0))]
    observes = 0
    for action in refus:
        with pytest.raises(foyers.FoyersInvalides, match=".+"):
            action()
        observes += 1
    for taille in (0, 2.5, True):
        monkeypatch.setattr(_constantes, "TAILLE_FOYER", taille)
        with pytest.raises(foyers.FoyersInvalides, match="taille"):
            foyers.ranger_en_foyers(100)
        observes += 1
    print(f"refus_observés={observes}")
    assert observes == len(refus) + 3 > 0


def test_serialisation():
    monde = World.charger(0)
    document = monde.to_dict()
    controles = 0
    for cid, cell in monde.cells.items():
        rangements = document["cells"][str(cid)]["foyers"]
        assert set(rangements) == set(cell.habitants_par_metier)
        for metier, n in cell.habitants_par_metier.items():
            f = foyers.ranger_en_foyers(n)
            assert rangements[metier] == {"personnes": n, "complets": f.complets,
                                         "dernier": f.dernier}
            assert f.complets * _constantes.TAILLE_FOYER + f.dernier == n
        assert "foyers" not in service._cellule_legere(cell)
        controles += 1

    def octets(m):
        return json.dumps(m.to_dict(), sort_keys=True).encode()

    assert octets(monde) == octets(World.charger(0))
    copie = copy.deepcopy(monde)
    cid = min(cid for cid, c in copie.cells.items()
              if c.habitants_par_metier.get(_constantes.METIER_PAYSANS, 0) > 1)
    cell = copie.cells[cid]
    cell.habitants_par_metier[_constantes.METIER_PAYSANS] -= 1
    cell.habitants_par_metier[_constantes.METIER_MINEURS] = (
        cell.habitants_par_metier.get(_constantes.METIER_MINEURS, 0) + 1)
    assert copie.to_dict()["cells"][str(cid)]["population"] == document["cells"][str(cid)]["population"]
    assert copie.to_dict() != document
    assert hashlib.sha256(octets(copie)).digest() != hashlib.sha256(octets(monde)).digest()
    print(f"cellules_sérialisées={controles}")
    assert controles == len(monde.cells) > 0


def test_gardes_et_documentation(monkeypatch):
    from sim.tests import test_monde, test_no_hardcoded

    lire = pathlib.Path.read_text
    contre_epreuves = (
        ("foyers.py", "\ndef sonde():\n    return 5\n",
         test_no_hardcoded.test_no_hardcoded_numeric_literals),
        ("world.py", "\ndef sonde():\n    return constantes.PART_MINIERE_MAXIMALE\n",
         test_monde.test_une_seule_definition_part_miniere),
    )
    for nom, ajout, controle in contre_epreuves:
        def source_alteree(path, *args, **kwargs):
            texte = lire(path, *args, **kwargs)
            return texte + ajout if path.name == nom else texte

        with monkeypatch.context() as contexte:
            contexte.setattr(pathlib.Path, "read_text", source_alteree)
            with pytest.raises(AssertionError):
                controle()
    dossier = pathlib.Path(__file__).parents[1]
    modele = (dossier / "MODELE.md").read_text(encoding="utf-8")
    section = modele.split("## Les foyers par métier\n", 1)[1].split("\n## ", 1)[0]
    for attendu in ("TAILLE_FOYER", "part_miniere_de", "paysans", "-1",
                    "le tick ne lit les métiers que pour la récolte"):
        assert attendu.lower() in section.lower()
    assert "sim/foyers.py" in (dossier / "README.md").read_text(encoding="utf-8")
    print(f"contre_épreuves_structurelles={len(contre_epreuves)} sections_contrôlées=1")
    assert len(contre_epreuves) > 0 and section


def _reference_prorata(n, metiers):
    """La règle, écrite ici : le test n'appelle pas sim.foyers pour se juger."""
    if n == 0:
        return {}
    somme = sum(metiers.values())
    if somme <= 0:
        raise AssertionError("prorata de référence sur des métiers vides")
    parts = {}
    for metier, compte in metiers.items():
        quotient = n * compte // somme
        if quotient > 0:
            parts[metier] = quotient
    restant = n - sum(parts.values())
    ordre = sorted(
        metiers,
        key=lambda metier: (-(n * metiers[metier] % somme), metier),
    )
    for metier in ordre[:restant]:
        parts[metier] = parts.get(metier, 0) + 1
    return parts


def _apres_reference(metiers, delta):
    if delta == 0:
        return dict(metiers)
    if delta < 0:
        parts = _reference_prorata(-delta, metiers)
        return {
            metier: compte - parts.get(metier, 0)
            for metier, compte in metiers.items()
            if compte > parts.get(metier, 0)
        }
    if not metiers:
        return {_constantes.METIER_PAYSANS: delta}
    resultat = dict(metiers)
    for metier, part in _reference_prorata(delta, metiers).items():
        resultat[metier] = resultat.get(metier, 0) + part
    return resultat


def _comparer_prorata(obtenu, metiers, n):
    assert obtenu == _reference_prorata(n, metiers)
    assert sum(obtenu.values()) == n


def test_prorata():
    assert foyers.au_prorata(1, {"mineurs": 50, "paysans": 950}) == {"paysans": 1}
    assert foyers.au_prorata(2, {"mineurs": 5, "paysans": 5}) == {"mineurs": 1, "paysans": 1}
    assert foyers.au_prorata(1, {"paysans": 5, "mineurs": 5}) == {"mineurs": 1}
    complet = {"mineurs": 1, "paysans": 9}
    assert foyers.retirer(complet, 10) == {}
    assert complet == {"mineurs": 1, "paysans": 9}
    assert foyers.ajouter({}, 3) == {_constantes.METIER_PAYSANS: 3}
    assert foyers.ajouter({}, 0) == {}

    rng = random.Random(0)
    noms = ("bateliers", "mineurs", "paysans", "tisserands")
    cas_comparés = 0
    while cas_comparés < 200:
        choisis = rng.sample(noms, rng.randrange(1, len(noms) + 1))
        metiers = {nom: rng.randrange(1, 300) for nom in choisis}
        n = rng.randrange(0, sum(metiers.values()) + 1)
        copie = dict(metiers)
        obtenu = foyers.au_prorata(n, metiers)
        _comparer_prorata(obtenu, metiers, n)
        assert metiers == copie
        cas_comparés += 1
    print(f"cas_comparés={cas_comparés}")
    assert cas_comparés > 0

    def reste_intact(appel):
        metiers = {"paysans": 3}
        with pytest.raises(foyers.FoyersInvalides):
            appel(metiers)
        assert metiers == {"paysans": 3}

    reste_intact(lambda metiers: foyers.retirer(metiers, 4))
    for mauvais in (-1, True, 2.5):
        reste_intact(lambda metiers, mauvais=mauvais: foyers.retirer(metiers, mauvais))
        reste_intact(lambda metiers, mauvais=mauvais: foyers.ajouter(metiers, mauvais))
        reste_intact(lambda metiers, mauvais=mauvais: foyers.au_prorata(mauvais, metiers))
    vide = {}
    with pytest.raises(foyers.FoyersInvalides):
        foyers.au_prorata(1, vide)
    assert vide == {}

    def parts_du_retrait_repartir(metiers):
        somme = sum(metiers.values())
        reste = foyers.repartir(dict(metiers), somme - 1)
        return {
            metier: compte - reste.get(metier, 0)
            for metier, compte in metiers.items()
            if compte > reste.get(metier, 0)
        }

    exemple = {"mineurs": 50, "paysans": 950}
    assert parts_du_retrait_repartir(exemple) == {"mineurs": 1}
    with pytest.raises(AssertionError):
        _comparer_prorata(parts_du_retrait_repartir(exemple), exemple, 1)


def _sans_gisement(monde, cid):
    raw = monde.carte.get(cid) or {}
    return not (raw.get("gisements") or [])


def _annee(n_ticks):
    """Joue n ticks et contrôle somme, gisement, puis la variation de chaque maillon."""
    import sim.engine as engine

    monde = World.charger(0)
    rng = random.Random(0)
    mineurs_au_depart = {
        cid for cid, cell in monde.cells.items()
        if _constantes.METIER_MINEURS in (cell.habitants_par_metier or {})
    }
    compteurs = {
        "vérifications": 0,
        "morts_contrôlées": 0,
        "naissances_contrôlées": 0,
        "départs_contrôlés": 0,
        "arrivées_contrôlées": 0,
        "mouvements_en_cellule_minière": 0,
        "cellules_sans_gisement_contrôlées": 0,
    }
    mouvements = []
    mortalite = engine._apply_mortality
    natalite = engine._apply_natalite
    migration = engine._apply_migration

    def photo(cell):
        return cell.population, lire_habitants_par_metier(cell)

    def voir_mortalite(cell, *facteurs):
        avant = photo(cell)
        mortalite(cell, *facteurs)
        mouvements.append(("mort", cell.cell_id, avant, photo(cell)))

    def voir_natalite(cell, penurie_kg, *facteurs):
        avant = photo(cell)
        natalite(cell, penurie_kg, *facteurs)
        mouvements.append(("naissance", cell.cell_id, avant, photo(cell)))

    def voir_migration(world, penuries):
        avant = {cid: photo(cell) for cid, cell in world.cells.items()}
        migration(world, penuries)
        for cid, cell in world.cells.items():
            mouvements.append(("migration", cid, avant[cid], photo(cell)))

    engine._apply_mortality = voir_mortalite
    engine._apply_natalite = voir_natalite
    engine._apply_migration = voir_migration
    try:
        for _ in range(n_ticks):
            tick(monde, rng)
            for cell in monde.cells.values():
                metiers = lire_habitants_par_metier(cell)
                if sum(metiers.values()) != cell.population:
                    raise AssertionError("somme des foyers ≠ population")
                if any(type(n) is not int or n < 1 for n in metiers.values()):
                    raise AssertionError("métier sans foyer")
                compteurs["vérifications"] += 1
                if (cell.cell_id not in mineurs_au_depart
                        and _sans_gisement(monde, cell.cell_id)):
                    if _constantes.METIER_MINEURS in metiers:
                        raise AssertionError("mineurs sans gisement")
                    compteurs["cellules_sans_gisement_contrôlées"] += 1
            for genre, cid, (pop0, met0), (pop1, met1) in mouvements:
                delta = pop1 - pop0
                if delta == 0:
                    continue
                if met1 != _apres_reference(met0, delta):
                    raise AssertionError("variation par métier")
                if genre == "mort":
                    compteurs["morts_contrôlées"] += 1
                elif genre == "naissance":
                    compteurs["naissances_contrôlées"] += 1
                elif delta < 0:
                    compteurs["départs_contrôlés"] += 1
                else:
                    compteurs["arrivées_contrôlées"] += 1
                if cid in mineurs_au_depart:
                    compteurs["mouvements_en_cellule_minière"] += 1
            mouvements.clear()
    finally:
        engine._apply_mortality = mortalite
        engine._apply_natalite = natalite
        engine._apply_migration = migration
    return compteurs


def test_un_an(monkeypatch):
    import sim.engine as engine

    compteurs = _annee(365)
    print(" ".join(f"{nom}={valeur}" for nom, valeur in compteurs.items()))
    assert all(valeur > 0 for valeur in compteurs.values())

    def retirer_direct(cell, n):
        cell.population = cell.population - n

    def ajouter_direct(cell, n):
        cell.population = cell.population + n

    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_retirer_par_les_foyers", retirer_direct)
        ctx.setattr(engine, "_ajouter_par_les_foyers", ajouter_direct)
        with pytest.raises(AssertionError, match="variation par métier"):
            _annee(30)

    def retirer_brut(cell, n):
        cell.__dict__["population"] = cell.population - n

    def ajouter_brut(cell, n):
        cell.__dict__["population"] = cell.population + n

    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_retirer_par_les_foyers", retirer_brut)
        ctx.setattr(engine, "_ajouter_par_les_foyers", ajouter_brut)
        with pytest.raises(AssertionError, match="somme des foyers"):
            _annee(30)

    def ajouter_mineurs(metiers, n):
        if n == 0:
            return dict(metiers)
        resultat = dict(metiers)
        cle = _constantes.METIER_MINEURS
        resultat[cle] = resultat.get(cle, 0) + n
        return resultat

    with monkeypatch.context() as ctx:
        ctx.setattr(foyers, "ajouter", ajouter_mineurs)
        with pytest.raises(AssertionError, match="gisement"):
            _annee(30)


def _octets_sans_foyers(monde):
    document = monde.to_dict()
    for cellule in document["cells"].values():
        del cellule["foyers"]
    return json.dumps(document, sort_keys=True).encode()


def _jouer(n_ticks):
    monde = World.charger(0)
    rng = random.Random(0)
    for _ in range(n_ticks):
        tick(monde, rng)
    return monde


def test_bit(monkeypatch):
    import sim.engine as engine

    # Isoler la réversibilité démographique : la récolte lit les métiers, donc les bras ne manquent jamais ici.
    monkeypatch.setattr(foyers, "facteur_bras", lambda metiers, km2: 1.0)

    def retirer_comme_avant(cell, n):
        cell.population = cell.population - n

    def ajouter_comme_avant(cell, n):
        cell.population = cell.population + n

    course_a = _jouer(365)
    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_retirer_par_les_foyers", retirer_comme_avant)
        ctx.setattr(engine, "_ajouter_par_les_foyers", ajouter_comme_avant)
        course_b = _jouer(365)
    octets_a = _octets_sans_foyers(course_a)
    octets_b = _octets_sans_foyers(course_b)
    print(
        f"sha256_a={hashlib.sha256(octets_a).hexdigest()} "
        f"sha256_b={hashlib.sha256(octets_b).hexdigest()}"
    )
    assert octets_a == octets_b
    comparees = 0
    for cid, cell_a in course_a.cells.items():
        cell_b = course_b.cells[cid]
        assert type(cell_a.population) is int and type(cell_b.population) is int
        assert cell_a.population == cell_b.population
        comparees += 1
    assert comparees == len(course_a.cells) > 0

    cid = min(course_a.cells)

    def en_famine():
        cell = Cell(
            cell_id=cid,
            area_km2=10.0,
            population=50,
            food_deficit_kg=100000.0,
            mortality_remainder=0.0,
        )
        engine._apply_mortality(cell)
        return cell

    brute = en_famine()
    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_retirer_par_les_foyers", retirer_comme_avant)
        ctx.setattr(engine, "_ajouter_par_les_foyers", ajouter_comme_avant)
        ancienne = en_famine()
    assert brute.population == ancienne.population < 50
    assert lire_habitants_par_metier(brute) == -1
    assert lire_habitants_par_metier(ancienne) == -1

    vrai_retirer = foyers.retirer

    def retirer_moins(metiers, n):
        if n > 0:
            return vrai_retirer(metiers, n - 1)
        return vrai_retirer(metiers, n)

    with monkeypatch.context() as ctx:
        ctx.setattr(foyers, "retirer", retirer_moins)
        derive = _jouer(30)
    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_retirer_par_les_foyers", retirer_comme_avant)
        ctx.setattr(engine, "_ajouter_par_les_foyers", ajouter_comme_avant)
        ancienne_30 = _jouer(30)
    assert _octets_sans_foyers(derive) != _octets_sans_foyers(ancienne_30)


def _controler_documentation(texte):
    foyers_section = texte.split("## Les foyers par métier\n", 1)[1].split("\n## ", 1)[0]
    mortalite = texte.split("### La mortalité\n", 1)[1].split("\n## ", 1)[0]
    natalite = texte.split("## La natalité\n", 1)[1].split("\n## ", 1)[0]
    migration = texte.split("## Les départs\n", 1)[1].split("\n## ", 1)[0]
    for attendu in ("plus forts restes", "nom de métier", "paysans",
                    "le tick ne lit les métiers que pour la récolte"):
        assert attendu in foyers_section.lower()
    for nom, section in (("mortalité", mortalite), ("natalité", natalite),
                         ("migration", migration)):
        assert "prorata" in section.lower(), nom
    assert foyers_section and mortalite and natalite and migration


def test_documentation():
    texte = (pathlib.Path(__file__).parents[1] / "MODELE.md").read_text(encoding="utf-8")
    _controler_documentation(texte)
    avant, reste = texte.split("## La natalité\n", 1)
    section, apres = reste.split("\n## ", 1)
    privee = section.replace("prorata", "écarté")
    with pytest.raises(AssertionError):
        _controler_documentation(avant + "## La natalité\n" + privee + "\n## " + apres)
    print("sections_contrôlées=4")
    assert texte


def _km2_cultives_reference(cell, carte):
    if not carte:
        return cell.area_km2
    raw = carte[cell.cell_id]
    relief = _constantes.facteurs_production_par_relief()[raw["relief"]]
    eau = _constantes.facteur_eau(raw["pluie_mm_par_an"] + raw["crue_mm_par_an"])
    # La terre aux champs : la part cultivée de la cellule, moins ce que prennent ses mines.
    agricole = raw[_constantes.CLE_PART_CULTIVEE] * (1 - _constantes.part_miniere_de(
        raw.get("gisements"), _constantes.facteurs_richesse_extraction()))
    return cell.area_km2 * relief * eau * agricole


def _recolter_reference(cell, carte, moyenne):
    rendement = random.Random(0).uniform(_constantes.RNG_YIELD_LOW, _constantes.RNG_YIELD_HIGH)
    ecrire_stock_marchandise(cell, "nourriture", 0.0)
    if moyenne:
        pleine = engine._production_du_tick_kg_saison_moyenne(cell, rendement, carte)
        engine._apply_production_saison_moyenne(cell, random.Random(0), carte)
    else:
        pleine = (engine.production_du_tick_kg(cell, rendement, carte, jour=0)
                  if carte else engine.production_kg(cell, rendement))
        engine._apply_production(cell, random.Random(0), carte, jour=0)
    return pleine, lire_stock_marchandise(cell, "nourriture")


@pytest.mark.parametrize("moyenne", [False, True])
def test_recolte_bras(monkeypatch, moyenne):
    from sim import lieux
    monde = World.charger(0)
    cell = max((c for c in monde.cells.values() if monde.carte[c.cell_id].get("gisements")),
               key=lambda c: _km2_cultives_reference(c, monde.carte))
    requis = _km2_cultives_reference(cell, monde.carte) * _constantes.BRAS_AUX_CHAMPS_PAR_KM2
    assert requis > 3
    surfaces = lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
    climat = monde.carte[cell.cell_id]["climat"]
    ete, hiver = (climat[n] for n in ("duree_jour_solstice_ete_h", "duree_jour_solstice_hiver_h"))
    saison = (_constantes.facteur_saison_moyen_annuel(ete, hiver) if moyenne else
              _constantes.facteur_saison(_constantes.duree_jour_h(0, ete, hiver)))
    besoins = [s / cell.area_km2 * requis * saison for s in surfaces]
    assert len(besoins) > 1 and min(besoins) > 3 and (moyenne or saison != 1)
    pleine, _ = _recolter_reference(cell, monde.carte, moyenne)

    def controler_manque():
        for manque_champs in (False, True):
            for bras in (0, 1, 2, math.ceil(max(besoins)), math.ceil(10 * max(besoins))):
                populations = [bras + math.ceil(max(besoins))] + [
                    bras if manque_champs else math.ceil(10 * besoin) for besoin in besoins[1:]]
                mineurs = math.ceil(max(besoins))
                ecrire_habitants_par_metier(cell, {"mineurs": mineurs} | (
                    {"paysans": sum(populations) - mineurs} if sum(populations) > mineurs else {}))
                anterieurs = [0.1 * (rang + 1) for rang in range(len(surfaces))]
                for lieu, population, stock in zip(cell.lieux, populations, anterieurs):
                    lieu.population = population
                    lieu.stocks = {"nourriture": stock, "minerai": 7.0}
                cell.stocks = {"nourriture": sum(anterieurs), "minerai": 7.0 * len(surfaces)}
                parts = [pleine * surface / cell.area_km2 * min(1, paysans / besoin)
                         for surface, paysans, besoin in zip(surfaces, [bras] + populations[1:], besoins)]
                total = pleine if all(n >= r for n, r in zip([bras] + populations[1:], besoins)) else sum(parts)
                parts[0] = total - sum(parts[1:])
                releve = {}
                if moyenne:
                    engine._apply_production_saison_moyenne(cell, random.Random(0), monde.carte, releve)
                else:
                    engine._apply_production(cell, random.Random(0), monde.carte, jour=0, recoltes=releve)
                assert cell.food_stock_kg == pytest.approx(sum(anterieurs) + total, rel=1e-12, abs=1e-9)
                assert releve[cell.cell_id] == pytest.approx(parts, rel=1e-12, abs=1e-9)
                for lieu, stock, part in zip(cell.lieux, anterieurs, parts):
                    assert lieu.stocks == pytest.approx({"nourriture": stock + part, "minerai": 7.0}, rel=1e-12, abs=1e-9)
                assert sum(l.stocks["nourriture"] for l in cell.lieux) == pytest.approx(cell.food_stock_kg, rel=1e-12, abs=1e-9)
    controler_manque()
    with monkeypatch.context() as ctx:
        ctx.setattr(foyers, "facteur_bras", lambda *a: 1.0)
        with pytest.raises(AssertionError):
            controler_manque()
    vrai = foyers.facteur_bras
    fautes = (lambda m, km2: vrai({"paysans": sum(m.values())}, km2),
                 lambda m, km2: vrai({"paysans": max(0, m.get("paysans", 0) - (0 if "mineurs" in m else math.ceil(max(besoins))))}, km2),
                 lambda m, km2: vrai(m, km2 / saison))
    for faux in fautes if not math.isclose(saison, 1) else fautes[:-1]:
        with monkeypatch.context() as ctx:
            ctx.setattr(foyers, "facteur_bras", faux)
            with pytest.raises(AssertionError):
                controler_manque()


@pytest.mark.parametrize("cartee,moyenne", [(False, False), (True, False), (True, True)])
def test_recolte_sans_metiers(monkeypatch, cartee, moyenne):
    monde = World.charger(0)
    origine = monde.cells[min(monde.cells)]
    cell = Cell(cell_id=origine.cell_id, area_km2=origine.area_km2, population=50)
    carte = monde.carte if cartee else None

    def controler_nue():
        assert lire_habitants_par_metier(cell) == -1
        pleine, produite = _recolter_reference(cell, carte, moyenne)
        assert produite == pleine > 0

    controler_nue()
    ecrire_habitants_par_metier(origine, {})
    assert origine.population == 0
    for lieu in origine.lieux:
        lieu.population = 0
    assert _recolter_reference(origine, carte, moyenne)[1] == 0.0
    ecrire_habitants_par_metier(origine, {"mineurs": 50})
    origine.lieux[0].population = 50
    assert _recolter_reference(origine, carte, moyenne)[1] == 0.0
    assert foyers.facteur_bras({}, 0.0) == 1.0
    vrai_facteur = foyers.facteur_bras
    with monkeypatch.context() as ctx:
        ctx.setattr(foyers, "facteur_bras", lambda metiers, km2:
                    vrai_facteur({} if metiers == -1 else metiers, km2))
        with pytest.raises(AssertionError):
            controler_nue()


@pytest.mark.parametrize("avec_lieu", [False, True])
def test_recolte_sans_metiers_limites(avec_lieu, monkeypatch):
    origine = next(c for c in World.charger(0).cells.values() if len(c.lieux) == 1)
    cell = Cell(origine.cell_id, origine.area_km2, 1, habitants_par_metier={"paysans": 1})
    cell.lieux = copy.deepcopy(origine.lieux) if avec_lieu else []
    if avec_lieu:
        cell.lieux[0].population = 1
    pleine, produite = _recolter_reference(cell, None, False)
    assert produite == pytest.approx(pleine * min(1, 1 / (cell.area_km2 * _constantes.BRAS_AUX_CHAMPS_PAR_KM2)))
    monkeypatch.setattr(_constantes, "BRAS_AUX_CHAMPS_PAR_KM2", 0.0)
    assert _recolter_reference(cell, None, False)[1] == pleine > 0


def test_calibrage_bras(monkeypatch):
    from sim import lieux

    monde = World.charger(0)
    rapports = []
    for cell in monde.cells.values():
        metiers = lire_habitants_par_metier(cell)
        if metiers == -1:
            continue
        raw = monde.carte[cell.cell_id]
        climat = raw["climat"]
        ete, hiver = (climat[n] for n in (
            "duree_jour_solstice_ete_h", "duree_jour_solstice_hiver_h"))
        maximum = max(_constantes.facteur_saison(_constantes.duree_jour_h(j, ete, hiver))
                      for j in range(365))
        relief = _constantes.facteurs_production_par_relief()[raw["relief"]]
        eau = _constantes.facteur_eau(raw["pluie_mm_par_an"] + raw["crue_mm_par_an"])
        agricole = raw[_constantes.CLE_PART_CULTIVEE] * (1 - _constantes.part_miniere_de(
            raw.get("gisements"), _constantes.facteurs_richesse_extraction()))
        surfaces = lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
        non_paysans = cell.population - metiers.get("paysans", 0)
        for lieu in cell.lieux:
            denominateur = surfaces[lieu.rang] * relief * eau * agricole * maximum
            if denominateur > 0:
                paysans = max(0, lieu.population - non_paysans) if lieu.rang == 0 else lieu.population
                rapports.append(paysans / denominateur)

    def controler(releve):
        assert releve, "relevé de calibrage vide"
        mediane = statistics.median(releve)
        assert abs(_constantes.BRAS_AUX_CHAMPS_PAR_KM2 / mediane - 1) < 0.01, "calibrage hors médiane"
        return mediane

    mediane = controler(rapports)
    print(f"médiane={mediane:.9f} lieux_cultivables={len(rapports)}")
    with pytest.raises(AssertionError, match="relevé de calibrage vide"):
        controler([])
    for ecart in (0.98, 1.02):
        with monkeypatch.context() as ctx:
            ctx.setattr(_constantes, "BRAS_AUX_CHAMPS_PAR_KM2",
                        _constantes.BRAS_AUX_CHAMPS_PAR_KM2 * ecart)
            with pytest.raises(AssertionError, match="calibrage hors médiane"):
                controler(rapports)


@pytest.mark.parametrize("numerote", [False, True])
def test_bras_suffisent_un_an(monkeypatch, numerote):
    borne_population, borne_recolte = 0.01, 0.03
    vrai_facteur, prelever = foyers.facteur_bras, engine.prelevement.prelever
    valeurs, rapports = [], []
    recolte = 0.0
    calculer_parts = engine._calculer_parts
    cellules_jugees = lieux_juges = 0

    def compter_juges(cell, *args, **kwargs):
        # Le moteur ne demande un facteur que pour les lieux à court de bras : les jugés se comptent ici.
        nonlocal cellules_jugees, lieux_juges
        cellules_jugees += 1
        lieux_juges += len(cell.lieux)
        return calculer_parts(cell, *args, **kwargs)

    def enregistrer(metiers, km2):
        facteur = vrai_facteur(metiers, km2)
        valeurs.append(facteur)
        requis = km2 * _constantes.BRAS_AUX_CHAMPS_PAR_KM2
        if metiers != -1 and requis > 0:
            rapports.append(metiers.get("paysans", 0) / requis)
        return facteur

    def compter_recolte(monde, recoltes):
        # Ajouts de production par lieu, avant prélèvement et consommation.
        nonlocal recolte
        recolte += sum(sum(parts) for parts in recoltes.values())
        return prelever(monde, recoltes)

    def jouer():
        nonlocal recolte
        valeurs.clear()
        rapports.clear()
        recolte = 0.0
        monde = World.charger(0)
        rng = random.Random(0)
        for i in range(365):
            tick(monde, rng, **({"numero_tick": i} if numerote else {}))
        return sum(c.population for c in monde.cells.values()), recolte

    monkeypatch.setattr(engine.prelevement, "prelever", compter_recolte)
    # Un seul témoin annuel par chemin : le même monde, où les bras ne manquent jamais.
    with monkeypatch.context() as ctx:
        ctx.setattr(foyers, "facteur_bras", lambda metiers, km2: 1.0)
        temoin = jouer()
    assert all(v > 0 for v in temoin)
    monkeypatch.setattr(foyers, "facteur_bras", enregistrer)
    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_calculer_parts", compter_juges)
        nominal = jouer()
    assert cellules_jugees >= max(596, len(World.charger(0).cells)) * 365
    assert len(rapports) == len(valeurs)

    def controler(facteurs, ratios):
        assert facteurs, "relevé de facteurs vide"
        assert facteurs == [min(1.0, r) for r in ratios]
        if numerote:
            # Des lieux manquent de bras, et d'autres en ont assez pour ne rien demander.
            assert any(v < 1.0 for v in facteurs) and len(facteurs) < lieux_juges

    def comparer(mesures):
        ecart_population, ecart_recolte = (abs(v / t - 1) for v, t in zip(mesures, temoin))
        assert ecart_population <= borne_population, "écart de population"
        assert ecart_recolte <= borne_recolte, "écart de récolte"

    controler(valeurs, rapports)
    with pytest.raises(AssertionError, match="relevé de facteurs vide"):
        controler([], [])
    with pytest.raises(AssertionError):
        controler([1.0] * len(valeurs), rapports)
    comparer(nominal)
    print(f"numéroté={numerote} appels={len(valeurs)} rapport_minimum={min(rapports):.6f} "
          f"écart_population={nominal[0] / temoin[0] - 1:.6%} "
          f"écart_récolte={nominal[1] / temoin[1] - 1:.6%}")
    if numerote:
        with monkeypatch.context() as ctx:
            ctx.setattr(_constantes, "BRAS_AUX_CHAMPS_PAR_KM2",
                        _constantes.BRAS_AUX_CHAMPS_PAR_KM2 * 100)
            altere = jouer()
            with pytest.raises(AssertionError, match="écart de (population|récolte)"):
                comparer(altere)
            print(f"besoins ×100 : écart_population={altere[0] / temoin[0] - 1:.6%} "
                  f"écart_récolte={altere[1] / temoin[1] - 1:.6%}")


# La valeur livrée des bras, telle que MODELE.md l'écrit (virgule décimale).
_BRAS_ECRITS = f"{_constantes.BRAS_AUX_CHAMPS_PAR_KM2:g}".replace(".", ",")


def test_documentation_bras(monkeypatch):
    lire = pathlib.Path.read_text
    chemin = pathlib.Path(__file__).parents[1] / "MODELE.md"

    def controler():
        texte = chemin.read_text(encoding="utf-8")
        section = texte.split("## Les foyers par métier\n", 1)[1].split("\n## ", 1)[0]
        for attendu in ("BRAS_AUX_CHAMPS_PAR_KM2", "km² cultivés", "niveau 2", "du lieu", "saison",
                        "Le tick ne lit les métiers que pour la récolte", _BRAS_ECRITS, "médiane", "maximum annuel",
                        "test_bras_suffisent_un_an", "ne manquent jamais"):
            assert attendu in section
        reste = texte.split("## Ce que le moteur ne fait pas encore\n", 1)[1].split("\n## ", 1)[0]
        assert "aucun nombre du tick ne les lit" not in " ".join(reste.split())
        travail = reste.split("**répartir le travail.**", 1)[1].split("\n- ", 1)[0]
        assert "moisson" in travail

    for ancien, nouveau in ((_BRAS_ECRITS, "valeur retirée"), ("saison", "période"), ("BRAS_AUX_CHAMPS_PAR_KM2", "constante retirée"),
                            ("Le tick ne lit les métiers que pour la récolte",
                             "Le tick ne lit pas les métiers"),
                            ("ne manquent jamais", "manquent parfois")):
        def texte_altere(path, *args, **kwargs):
            texte = lire(path, *args, **kwargs)
            avant, suite = texte.split("## Les foyers par métier\n", 1)
            section, apres = suite.split("\n## ", 1)
            return avant + "## Les foyers par métier\n" + section.replace(ancien, nouveau) + "\n## " + apres

        with monkeypatch.context() as ctx:
            ctx.setattr(pathlib.Path, "read_text", texte_altere)
            with pytest.raises(AssertionError):
                controler()
    controler()


def _plan_logement(surface=80):
    from sim.plan import Batiment, Parcelle, Plan
    contour = [(0, 0), (surface, 0), (surface, 1), (0, 1)]
    plan = Plan(parcelles=[Parcelle(i, contour) for i in range(5)], batiments=[
        Batiment(i, i, nature, contour, **kw) for i, nature, kw in [
            (1, "maison", {}), (0, "maison", {}),
            (2, "maison", {"en_chantier": True, "foyers": 1, "travail_requis": 1}),
            (3, "scierie", {}), (4, "four", {})]])
    plan.batiments.reverse()
    return plan


def _reference_logement(cell, plan):
    from sim.plan import aire_du_contour
    capacite = sum(max(1, int(aire_du_contour(b.emprise) // _constantes.SURFACE_M2_PAR_FOYER_LOGE))
                   for b in plan.batiments if b.nature == "maison" and not b.en_chantier)
    metiers = lire_habitants_par_metier(cell)
    if metiers == -1:
        return {"capacite": capacite, "loges": -1, "sans_logis": -1}
    n = metiers.get(_constantes.METIER_ARTISANS, 0)
    nombre = (n + _constantes.TAILLE_FOYER - 1) // _constantes.TAILLE_FOYER
    return {"capacite": capacite, "loges": min(nombre, capacite), "sans_logis": max(0, nombre - capacite)}


def _verifier_logement(cell, plan, fonction):
    avant = copy.deepcopy((cell, plan))
    resultat = fonction(cell, plan)
    assert resultat == _reference_logement(cell, plan)
    if lire_habitants_par_metier(cell) != -1:
        n = cell.habitants_par_metier.get(_constantes.METIER_ARTISANS, 0)
        assert resultat["loges"] + resultat["sans_logis"] == math.ceil(n / _constantes.TAILLE_FOYER)
    assert (cell, plan) == avant


@pytest.mark.parametrize("surface", [20, 40, 80])
def test_logement_compte(surface, monkeypatch):
    from sim import logement
    from sim.plan import Plan
    def controler():
        for n in (0, 1, 10 * _constantes.TAILLE_FOYER + 1):
            cell = Cell(0, 1, n + 30, habitants_par_metier={
                "paysans": 10, "mineurs": 10, "ouvriers": 10} | ({"artisans": n} if n else {}))
            plan = _plan_logement(surface)
            _verifier_logement(cell, plan, logement.logement_de)
            plan.batiments = [b for b in plan.batiments if b.identifiant >= 2]
            _verifier_logement(cell, plan, logement.logement_de)
        _verifier_logement(Cell(0, 1, 30), _plan_logement(surface), logement.logement_de)
        assert logement.logement_de(cell, Plan()) is None
    controler()
    lire, ranger = logement.lire_habitants_par_metier, logement.ranger_en_foyers
    for nom, faux in (
        ("ranger_en_foyers", lambda n: ranger(n - n % _constantes.TAILLE_FOYER)),
        ("lire_habitants_par_metier", lambda c: {"artisans": sum(lire(c).values())} if lire(c) != -1 else -1)):
        with monkeypatch.context() as ctx:
            ctx.setattr(logement, nom, faux)
            with pytest.raises(AssertionError):
                controler()
    vrai = logement.logement_de
    def chantier_loge(cell, plan):
        from dataclasses import replace
        plan = copy.deepcopy(plan)
        plan.batiments = [replace(b, en_chantier=False, travail_fourni=b.travail_requis) for b in plan.batiments]
        return vrai(cell, plan)
    with monkeypatch.context() as ctx:
        ctx.setattr(logement, "logement_de", chantier_loge)
        with pytest.raises(AssertionError):
            controler()


def test_logement_constantes(monkeypatch):
    from sim import logement
    cell = Cell(0, 1, 21, habitants_par_metier={"artisans": 21})
    plan = _plan_logement()
    nominal = logement.logement_de(cell, plan)
    from types import SimpleNamespace
    surface, taille = _constantes.SURFACE_M2_PAR_FOYER_LOGE, _constantes.TAILLE_FOYER
    for nom in ("SURFACE_M2_PAR_FOYER_LOGE", "TAILLE_FOYER"):
        with monkeypatch.context() as ctx:
            ctx.setattr(_constantes, nom, getattr(_constantes, nom) * 2)
            _verifier_logement(cell, plan, logement.logement_de)
            assert logement.logement_de(cell, plan) != nominal
            if nom == "SURFACE_M2_PAR_FOYER_LOGE":
                ctx.setattr(logement, "_constantes", SimpleNamespace(SURFACE_M2_PAR_FOYER_LOGE=surface, METIER_ARTISANS="artisans"))
            else:
                ctx.setattr(logement, "ranger_en_foyers", lambda n: foyers.Foyers(taille, n // taille, n % taille))
            with pytest.raises(AssertionError):
                _verifier_logement(cell, plan, logement.logement_de)


def test_logement_documentation():
    dossier = pathlib.Path(__file__).parents[1]
    texte = (dossier / "MODELE.md").read_text(encoding="utf-8")
    def controler(texte):
        section = texte.split("## Les foyers par métier\n", 1)[1].split("\n## ", 1)[0]
        assert section
        for mot in ("SURFACE_M2_PAR_FOYER_LOGE", "sans_logis", "logement", "seulement si"):
            assert mot in section
    controler(texte)
    avant, suite = texte.split("## Les foyers par métier\n", 1)
    section, apres = suite.split("\n## ", 1)
    with pytest.raises(AssertionError):
        controler(avant + "## Les foyers par métier\n" + section.replace("sans_logis", "absent") + "\n## " + apres)
    assert "La maison achevée reste sans effet" not in texte.split("## Le plan du bourg\n", 1)[1].split("\n## ", 1)[0]
    assert "sim/logement.py" in (dossier / "README.md").read_text(encoding="utf-8")


def test_juillet_manque_de_bras_janvier_non(monkeypatch):
    from sim import lieux

    monde = World.charger(0)
    cell = monde.cells[1274]
    surfaces = lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
    climat = monde.carte[cell.cell_id]["climat"]
    ete, hiver = (climat[n] for n in ("duree_jour_solstice_ete_h", "duree_jour_solstice_hiver_h"))
    saisons = {j: _constantes.facteur_saison(_constantes.duree_jour_h(j, ete, hiver))
               for j in (14, 195)}
    besoins = [s / cell.area_km2 * _km2_cultives_reference(cell, monde.carte)
               * _constantes.BRAS_AUX_CHAMPS_PAR_KM2 for s in surfaces]
    assert len(cell.lieux) == len(surfaces) == 2 and ete > hiver
    assert min(besoins) > 0 and saisons[14] < 1 < saisons[195]
    populations = [math.ceil(besoins[0] * (1 + saisons[195]) / 2),
                   math.ceil(10 * besoins[1] * saisons[195])]
    assert 1 < populations[0] / besoins[0] < saisons[195]
    assert populations[1] >= besoins[1] * max(saisons.values())
    ecrire_habitants_par_metier(cell, {"paysans": sum(populations)})
    for lieu, population in zip(cell.lieux, populations):
        lieu.population = population
    assert cell.population == sum(l.population for l in cell.lieux)
    assert cell.habitants_par_metier == {"paysans": cell.population}
    vrai_facteur = foyers.facteur_bras
    contexte_jour = {}

    def controler():
        for jour, saison in saisons.items():
            contexte_jour.clear()
            contexte_jour["saison"] = saison
            copie = copy.deepcopy(cell)
            anterieurs = [10.0 * (rang + 1) for rang in range(len(surfaces))]
            for lieu, stock in zip(copie.lieux, anterieurs):
                ecrire_stock_marchandise(lieu, "nourriture", stock)
            ecrire_stock_marchandise(copie, "nourriture", sum(anterieurs))
            rendement = random.Random(0).uniform(_constantes.RNG_YIELD_LOW, _constantes.RNG_YIELD_HIGH)
            pleine = engine.production_du_tick_kg(copie, rendement, monde.carte, jour=jour)
            pleines = [pleine * s / cell.area_km2 for s in surfaces]
            attendues = [part * min(1, n / (besoin * saison))
                         for part, n, besoin in zip(pleines, populations, besoins)]
            releve = {}
            engine._apply_production(copie, random.Random(0), monde.carte, jour, releve)
            parts = releve[cell.cell_id]
            assert parts == pytest.approx(attendues, rel=1e-12)
            for lieu, stock, part in zip(copie.lieux, anterieurs, attendues):
                assert lire_stock_marchandise(lieu, "nourriture") == pytest.approx(stock + part, rel=1e-12)
            assert copie.food_stock_kg == pytest.approx(sum(anterieurs) + sum(attendues), rel=1e-12)
            assert copie.food_stock_kg == pytest.approx(
                sum(lire_stock_marchandise(l, "nourriture") for l in copie.lieux), rel=1e-12)
            pertes = [part - produite for part, produite in zip(pleines, parts)]
            if jour == 14:
                assert pertes == [0.0, 0.0]
            else:
                assert pertes[0] > 0 and pertes[1] == 0

    def sans_saison(metiers, km2):
        return vrai_facteur(metiers, km2 / contexte_jour["saison"])

    with monkeypatch.context() as ctx:
        ctx.setattr(foyers, "facteur_bras", sans_saison)
        with pytest.raises(AssertionError):
            controler()

    calculer_parts = engine._calculer_parts

    def parts_cellulaires(*args, **kwargs):
        # Le manque du bourg pèse sur tous les lieux : la récolte n'est plus jugée lieu par lieu.
        recolte, parts = calculer_parts(*args, **kwargs)
        if parts is None:
            return recolte, None
        entieres = [recolte * s / cell.area_km2 for s in surfaces]
        return recolte, [part * parts[0] / entieres[0] for part in entieres]

    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_calculer_parts", parts_cellulaires)
        with pytest.raises(AssertionError):
            controler()
    controler()


def test_non_paysans_ne_vident_que_le_bourg(monkeypatch):
    from sim import lieux

    monde = World.charger(0)
    cell = monde.cells[10405]
    surfaces = lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
    climat = monde.carte[cell.cell_id]["climat"]
    ete, hiver = (climat[n] for n in ("duree_jour_solstice_ete_h", "duree_jour_solstice_hiver_h"))
    saison = _constantes.facteur_saison(_constantes.duree_jour_h(195, ete, hiver))
    besoins = [s / cell.area_km2 * _km2_cultives_reference(cell, monde.carte)
               * _constantes.BRAS_AUX_CHAMPS_PAR_KM2 * saison for s in surfaces]
    assert len(cell.lieux) == len(surfaces) >= 3 and min(besoins) > 2
    populations = [5, math.floor(besoins[1] / 2)] + [math.ceil(10 * b) for b in besoins[2:]]
    metiers_chantier = {"ouvriers": 7, "artisans": 5}
    non_paysans = sum(metiers_chantier.values())
    assert populations[0] < non_paysans and 0 < populations[1] <= besoins[1] / 2
    assert all(n >= 10 * b for n, b in zip(populations[2:], besoins[2:]))
    ecrire_habitants_par_metier(cell, metiers_chantier | {"paysans": sum(populations) - non_paysans})
    anterieurs = [10.0 * (rang + 1) for rang in range(len(surfaces))]
    for lieu, population, stock in zip(cell.lieux, populations, anterieurs):
        lieu.population = population
        ecrire_stock_marchandise(lieu, "nourriture", stock)
    ecrire_stock_marchandise(cell, "nourriture", sum(anterieurs))
    assert cell.population == sum(l.population for l in cell.lieux) == sum(cell.habitants_par_metier.values())
    rendement = random.Random(0).uniform(_constantes.RNG_YIELD_LOW, _constantes.RNG_YIELD_HIGH)
    pleine = engine.production_du_tick_kg(cell, rendement, monde.carte, jour=195)

    def controler():
        releves = []
        for chantier in (True, False):
            copie = copy.deepcopy(cell)
            if not chantier:
                ecrire_habitants_par_metier(copie, {"paysans": copie.population})
            paysans = [max(0, populations[0] - non_paysans) if chantier else populations[0]] + populations[1:]
            attendues = [pleine * s / cell.area_km2 * min(1, n / b)
                         for s, n, b in zip(surfaces, paysans, besoins)]
            releve = {}
            engine._apply_production(copie, random.Random(0), monde.carte, 195, releve)
            parts = releve[cell.cell_id]
            assert parts == pytest.approx(attendues, rel=1e-12, abs=1e-9)
            for lieu, stock, part in zip(copie.lieux, anterieurs, attendues):
                assert lire_stock_marchandise(lieu, "nourriture") == pytest.approx(stock + part, rel=1e-12)
            assert copie.food_stock_kg == pytest.approx(sum(anterieurs) + sum(attendues), rel=1e-12)
            if chantier:
                assert parts[0] == 0 and lire_stock_marchandise(copie.lieux[0], "nourriture") >= anterieurs[0]
            releves.append(parts)
        assert json.dumps(releves[0][1:]).encode() == json.dumps(releves[1][1:]).encode()

    def sans_plancher(premier, *autres):
        return autres[0] if premier == 0 else max(premier, *autres)

    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "max", sans_plancher, raising=False)
        with pytest.raises(AssertionError):
            controler()
    vrai_facteur = foyers.facteur_bras

    def ouvriers_partout(metiers, km2):
        if set(metiers) == {"paysans"}:
            metiers = {"paysans": metiers["paysans"] - non_paysans}
        return vrai_facteur(metiers, km2)

    with monkeypatch.context() as ctx:
        ctx.setattr(foyers, "facteur_bras", ouvriers_partout)
        with pytest.raises(AssertionError):
            controler()
    controler()


@pytest.mark.parametrize("avec_releve", [False, True])
def test_recolte_preserve_petit_stock_sans_bras(avec_releve):
    from sim import lieux

    monde = World.charger(0)
    cell = monde.cells[10405]
    surfaces = lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
    assert len(cell.lieux) == len(surfaces) > 1
    climat = monde.carte[cell.cell_id]["climat"]
    saison = _constantes.facteur_saison(_constantes.duree_jour_h(
        195, climat["duree_jour_solstice_ete_h"], climat["duree_jour_solstice_hiver_h"]))
    besoins = [s / cell.area_km2 * _km2_cultives_reference(cell, monde.carte)
               * _constantes.BRAS_AUX_CHAMPS_PAR_KM2 * saison for s in surfaces]
    populations = [5] + [math.ceil(10 * b) for b in besoins[1:]]
    stocks = [0.1] + [1e9] * (len(cell.lieux) - 1)
    ecrire_habitants_par_metier(cell, {"ouvriers": populations[0], "paysans": sum(populations[1:])})
    for lieu, population, stock in zip(cell.lieux, populations, stocks):
        lieu.population = population
        ecrire_stock_marchandise(lieu, "nourriture", stock)
    ecrire_stock_marchandise(cell, "nourriture", sum(stocks))
    releve = {} if avec_releve else None
    engine._apply_production(cell, random.Random(0), monde.carte, 195, releve)
    # Sans paysans au bourg, sa réserve reste intacte malgré les grands stocks voisins.
    assert lire_stock_marchandise(cell.lieux[0], "nourriture") == stocks[0]
    assert all(lire_stock_marchandise(l, "nourriture") > s for l, s in zip(cell.lieux[1:], stocks[1:]))
    assert cell.food_stock_kg == sum(lire_stock_marchandise(l, "nourriture") for l in cell.lieux)
    if avec_releve:
        assert releve[cell.cell_id][0] == 0.0


@pytest.mark.parametrize("jour", [0, 195, None], ids=["janvier", "juillet", "moyenne"])
@pytest.mark.parametrize("avec_releve", [False, True])
def test_ancien_partage_identique(monkeypatch, jour, avec_releve):
    from sim import lieux

    monde = World.charger(0)
    plusieurs = controles = 0
    # Le partage sans facteur de bras ne vaut que là où les bras suffisent : seules ces cellules sont comparées.
    retenus = set()
    for cell in monde.cells.values():
        surfaces = lieux.surfaces_des_lieux(cell.cell_id, cell.area_km2)
        climat = monde.carte[cell.cell_id]["climat"]
        ete, hiver = (climat[n] for n in ("duree_jour_solstice_ete_h", "duree_jour_solstice_hiver_h"))
        saison = (_constantes.facteur_saison_moyen_annuel(ete, hiver) if jour is None else
                  _constantes.facteur_saison(_constantes.duree_jour_h(jour, ete, hiver)))
        metiers = lire_habitants_par_metier(cell)
        assert metiers != -1 and len(cell.lieux) == len(surfaces) > 0
        non_paysans = cell.population - metiers.get("paysans", 0)
        km2 = cell.area_km2
        km2 *= engine._facteur_relief_pour_cellule(cell, monde.carte)
        km2 *= engine._facteur_eau_pour_cellule(cell, monde.carte)
        km2 *= engine._facteur_agricole(cell, monde.carte)
        km2 *= saison
        besoin_par_km2 = foyers.besoin_bras(km2 / cell.area_km2)
        pourvus = []
        for lieu, surface in zip(cell.lieux, surfaces):
            paysans = max(0, lieu.population - non_paysans) if lieu.rang == 0 else lieu.population
            besoin = surface / cell.area_km2 * _km2_cultives_reference(cell, monde.carte) * saison * _constantes.BRAS_AUX_CHAMPS_PAR_KM2
            if paysans < besoin or paysans < surfaces[lieu.rang] * besoin_par_km2:
                pourvus = None
                break
            pourvus.append((paysans, besoin))
        if pourvus is None:
            continue
        for paysans, besoin in pourvus:
            assert paysans >= besoin
            controles += 1
        retenus.add(cell.cell_id)
        plusieurs += len(cell.lieux) > 1
    assert retenus and controles >= len(monde.cells) > 0 and plusieurs > 0
    print(f"partage ancien, jour={jour} : {controles} lieux pourvus, "
          f"{len(retenus)} cellules, {plusieurs} à plusieurs lieux", flush=True)
    partager = engine._produire_sur_les_lieux

    # Corps de l'ancienne production, sans le facteur de bras (alors égal à 1).
    def ancienne_production(cell, rng, carte=None, jour=None, recoltes=None):
        yield_factor = rng.uniform(_constantes.RNG_YIELD_LOW, _constantes.RNG_YIELD_HIGH)
        if carte:
            food_produced = engine.production_du_tick_kg(cell, yield_factor, carte, jour=jour)
        else:
            food_produced = engine.production_kg(cell, yield_factor)
        current = lire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE)
        current = current if current >= 0 else 0.0
        ecrire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE, current + food_produced)
        if cell.lieux:
            if recoltes is None:
                partager(cell, food_produced)
            else:
                partager(cell, food_produced, recoltes)

    def ancienne_moyenne(cell, rng, carte, recoltes=None):
        yield_factor = rng.uniform(_constantes.RNG_YIELD_LOW, _constantes.RNG_YIELD_HIGH)
        food_produced = engine._production_du_tick_kg_saison_moyenne(cell, yield_factor, carte)
        current = lire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE)
        current = current if current >= 0 else 0.0
        ecrire_stock_marchandise(cell, _constantes.MARCHANDISE_NOURRITURE, current + food_produced)
        if cell.lieux:
            if recoltes is None:
                partager(cell, food_produced)
            else:
                partager(cell, food_produced, recoltes)

    def octets(objet):
        return json.dumps(objet, sort_keys=True).encode()

    def controler():
        actuel, ancien = copy.deepcopy(monde), copy.deepcopy(monde)
        rng_actuel, rng_ancien = random.Random(0), random.Random(0)
        releve_actuel, releve_ancien = ({} if avec_releve else None for _ in range(2))
        for cid, cell in actuel.cells.items():
            if cid not in retenus:
                continue
            if jour is None:
                engine._apply_production_saison_moyenne(cell, rng_actuel, actuel.carte, releve_actuel)
                ancienne_moyenne(ancien.cells[cid], rng_ancien, ancien.carte, releve_ancien)
            else:
                engine._apply_production(cell, rng_actuel, actuel.carte, jour, releve_actuel)
                ancienne_production(ancien.cells[cid], rng_ancien, ancien.carte, jour, releve_ancien)
            assert octets(cell.stocks) == octets(ancien.cells[cid].stocks)
            for lieu, reference in zip(cell.lieux, ancien.cells[cid].lieux):
                assert octets(lieu.stocks) == octets(reference.stocks)
        assert octets(releve_actuel) == octets(releve_ancien)
        assert octets(actuel.to_dict()) == octets(ancien.to_dict())
        assert rng_actuel.getstate() == rng_ancien.getstate()

    def un_kilo_de_plus(cell, recolte, recoltes=None):
        partager(cell, recolte, recoltes)
        if len(cell.lieux) > 1:
            hameau = cell.lieux[1]
            ecrire_stock_marchandise(hameau, "nourriture", lire_stock_marchandise(hameau, "nourriture") + 1)
            if recoltes is not None:
                recoltes[cell.cell_id][1] += 1

    with monkeypatch.context() as ctx:
        ctx.setattr(engine, "_produire_sur_les_lieux", un_kilo_de_plus)
        with pytest.raises(AssertionError):
            controler()
    controler()
