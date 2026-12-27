"""Preuves de lecture et de refus de la table des puissances de 1400, et de la puissance de chaque
cellule, que la table des frontières décide : les ancres sont des points, elles ne décident aucune cellule."""
import json
import math
import pathlib

import pytest
from sim.aggregation import charger_positions
from sim.puissances import PuissanceInvalide, charger_table

import dataclasses

from sim.aggregation import charger_latitude_moyenne, derive_appartenance
from sim.frontieres import charger_frontieres, decisions_des_frontieres, frontieres_du_monde, puissances_des_lieux
from sim.puissances import cellules_non_couvertes, puissance_de_cellule, puissances_depuis_monde
from sim.world import World

TABLE = pathlib.Path(__file__).parents[2] / "data" / "puissances-1400.json"
CAS_REFUS = [
    ("nature", "puissance 1", "nature"),
    ("religion", "puissance 1", "religion"),
    ("source_absente", "ancre 1", "source"),
    ("source_vide", "ancre 1", "source"),
    ("nom_vide", "ancre 1", "nom"),
    ("puissance_inconnue", "ancre 1", "puissance"),
    ("puissance_booleenne", "ancre 1", "puissance"),
    ("navarre_sans_ancre", "puissance {id_navarre}", "ancres"),
    ("id_puissance_duplique", "puissance 1", "id"),
    ("id_puissance_booleen", "puissance True", "id"),
    ("id_ancre_duplique", "ancre 1", "id"),
    ("id_ancre_booleen", "ancre False", "id"),
    ("lat_texte", "ancre 1", "lat"),
    ("lon_nan", "ancre 1", "lon"),
    ("lat_infinie", "ancre 1", "lat"),
    ("date", "champ date", "date"),
    ("ancres_vides", "champ ancres", "ancres"),
]
def _document():
    return json.loads(TABLE.read_text(encoding="utf-8"))
def _ecrire(tmp_path, document):
    chemin = tmp_path / "table.json"
    chemin.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return chemin
def test_lecture_de_toutes_les_lignes(tmp_path):
    brut, table = _document(), charger_table()
    puissances_lues, ancres_lues = len(table.puissances), len(table.ancres)
    visees = {ancre.puissance for ancre in table.ancres}
    puissances_sans_ancre = sum(p.id not in visees for p in table.puissances)
    print(f"puissances_lues={puissances_lues}, ancres_lues={ancres_lues}")
    print(f"puissances_sans_ancre={puissances_sans_ancre}")
    # Les six pays d'Irlande (Tír Eoghain, Tír Chonaill, Íochtar Connacht, Thomond, Ormond, Desmond) et les quatre
    # voisins de la Savoie (comté de Genève, évêché de Sion, Saluces, Montferrat), avec leurs ancres.
    assert 101 <= puissances_lues == len(brut["puissances"]) <= 102
    assert 135 <= ancres_lues == len(brut["ancres"]) <= 140
    assert puissances_sans_ancre == 0
    assert charger_table(_ecrire(tmp_path, brut)) == table
def _alterer(document, cas, id_navarre):
    puissance, ancre = document["puissances"][0], document["ancres"][0]
    if cas == "nature": puissance["nature"] = "duché"
    elif cas == "religion": puissance["religion"] = "protestante"
    elif cas == "source_absente": ancre.pop("source")
    elif cas == "source_vide": ancre["source"] = "   "
    elif cas == "nom_vide": ancre["nom"] = "  "
    elif cas == "puissance_inconnue": ancre["puissance"] = max(p["id"] for p in document["puissances"]) + 1
    elif cas == "puissance_booleenne": ancre["puissance"] = True
    elif cas == "navarre_sans_ancre": document["ancres"] = [a for a in document["ancres"] if a["puissance"] != id_navarre]
    elif cas == "id_puissance_duplique": document["puissances"][1]["id"] = puissance["id"]
    elif cas == "id_puissance_booleen": puissance["id"] = True
    elif cas == "id_ancre_duplique": document["ancres"][1]["id"] = ancre["id"]
    elif cas == "id_ancre_booleen": ancre["id"] = False
    elif cas == "lat_texte": ancre["lat"] = "51.51"
    elif cas == "lon_nan": ancre["lon"] = math.nan
    elif cas == "lat_infinie": ancre["lat"] = math.inf
    elif cas == "date": document["date"] = "1453-05-29"
    elif cas == "ancres_vides": document["ancres"] = []
def test_refus_d_une_alteration(tmp_path):
    refus_observes = 0
    for cas, ligne, champ in CAS_REFUS:
        document = _document()
        id_navarre = next(p["id"] for p in document["puissances"] if p["nom"] == "Navarre")
        _alterer(document, cas, id_navarre)
        with pytest.raises(PuissanceInvalide) as erreur:
            charger_table(_ecrire(tmp_path, document))
        message = str(erreur.value)
        assert ligne.format(id_navarre=id_navarre) in message and champ in message
        refus_observes += 1
    print(f"refus_observés={refus_observes}/{len(CAS_REFUS)}")
    assert refus_observes == len(CAS_REFUS)
    assert refus_observes > 0
def _connues(table):
    attendues = {"Angleterre", "Écosse", "France", "Portugal", "Castille", "Aragon", "Navarre", "Grenade", "Saint-Empire", "Bohême",
                 "Guyenne", "Irlande"}
    par_nom = {p.nom: p for p in table.puissances}
    if not attendues <= par_nom.keys():
        return False
    # Londres reste anglaise ; Bordeaux est à la Guyenne et Dublin à l'Irlande.
    tenues = {(a.nom, a.puissance) for a in table.ancres}
    return (par_nom["Grenade"].religion == "musulmane"
            and all(par_nom[n].religion == "catholique" for n in attendues - {"Grenade"})
            and any(p.nature == "Église" for p in table.puissances)
            and any(p.nature == "république" for p in table.puissances)
            and all((ville, par_nom[pays].id) in tenues
                    for ville, pays in (("Londres", "Angleterre"), ("Bordeaux", "Guyenne"), ("Dublin", "Irlande"))))
def test_puissances_connues(tmp_path):
    assert _connues(charger_table())
    document = _document()
    next(p for p in document["puissances"] if p["nom"] == "Grenade")["religion"] = "catholique"
    religion_fausse = _connues(charger_table(_ecrire(tmp_path, document)))
    document = _document()
    next(a for a in document["ancres"] if a["nom"] == "Bordeaux")["nom"] = "Libourne"
    bordeaux_absente = _connues(charger_table(_ecrire(tmp_path, document)))
    # Bordeaux passée à l'Angleterre : la Guyenne garde une ancre, mais plus Bordeaux.
    document = _document()
    ids = {p["nom"]: p["id"] for p in document["puissances"]}
    bordeaux = next(a for a in document["ancres"] if a["nom"] == "Bordeaux")
    bordeaux["puissance"] = ids["Angleterre"]
    document["ancres"].append({"id": max(a["id"] for a in document["ancres"]) + 1, "puissance": ids["Guyenne"],
                               "nom": "Libourne", "lat": 44.91, "lon": -0.24, "source": "contre-épreuve"})
    bordeaux_anglaise = _connues(charger_table(_ecrire(tmp_path, document)))
    print(f"vraie=1, religion_fausse={int(religion_fausse)}, bordeaux_absente={int(bordeaux_absente)}, "
          f"bordeaux_anglaise={int(bordeaux_anglaise)}")
    assert not religion_fausse and not bordeaux_absente and not bordeaux_anglaise
def _compter_ancrage(table):
    positions = charger_positions()
    lats, lons = zip(*positions.values())
    hors = sum(not (min(lats) <= a.lat <= max(lats) and min(lons) <= a.lon <= max(lons)) for a in table.ancres)
    exclues = ((50.95, 1.86), (43.95, 4.81))
    sur_exclue = sum(any(abs(a.lat - lat) < .2 and abs(a.lon - lon) < .2 for lat, lon in exclues) for a in table.ancres)
    return hors, sur_exclue

def test_ancrage_dans_la_carte(tmp_path):
    assert _compter_ancrage(charger_table()) == (0, 0)
    document = _document()
    document["ancres"].append({"id": max(a["id"] for a in document["ancres"]) + 1, "puissance": 1, "nom": "Calais", "lat": 50.95, "lon": 1.86, "source": "contre-épreuve"})
    calais = _compter_ancrage(charger_table(_ecrire(tmp_path, document)))
    document = _document()
    paris = next(a for a in document["ancres"] if a["nom"] == "Paris")
    paris["lat"], paris["lon"] = paris["lon"], paris["lat"]
    paris_inversee = _compter_ancrage(charger_table(_ecrire(tmp_path, document)))
    print(f"Calais={calais}, Paris_inversée={paris_inversee}")
    assert calais == (0, 1) and paris_inversee == (1, 0)


def _cellule_la_plus_proche(point, positions, latitude_moyenne):
    @dataclasses.dataclass(frozen=True)
    class Centroide:
        id: int
        lat: float
        lon: float

    centroides = (
        Centroide(cell_id, latitude, longitude)
        for cell_id, (latitude, longitude) in positions.items()
    )
    return derive_appartenance({0: point}, centroides, latitude_moyenne)[0]


def _cellule_du_point(monde, lat, lon):
    from sim.projection import projeter_epsg3035
    from sim.villes import point_dans_geometrie
    point = projeter_epsg3035(lat, lon)
    return next(c for c in sorted(monde.carte) if point_dans_geometrie(*point, monde.carte[c]["geometry"]))


def _sans_pays_de_la_table(monde):
    """Les cellules que la table des frontières laisse sans pays : ses lacunes, et ses cellules partagées
    dont le bourg est d'une ville sans pays."""
    frontieres = frontieres_du_monde(monde)
    lieux = puissances_des_lieux(monde, frontieres=frontieres)
    return tuple(sorted({c for c in frontieres.lacunes if c in monde.cells}
                        | {c for c in frontieres.partages if c in monde.cells and lieux[c, 0] is None}))


def test_geographie_des_puissances_et_des_non_couvertes():
    monde, table = World.charger(0), charger_table()
    points = {
        "Paris": (48.86, 2.35),
        "Londres": (51.51, -0.13),
        "Le Caire": (30.04, 31.24),
        "Constantinople": (41.01, 28.98),
    }
    cellules = {nom: _cellule_du_point(monde, *point) for nom, point in points.items()}
    assert len(set(cellules.values())) == len(cellules)
    vue = puissances_depuis_monde(monde)
    noms = {nom: puissance_de_cellule(cell_id, vue, table).nom for nom, cell_id in cellules.items()}
    assert noms == {"Paris": "France", "Londres": "Angleterre", "Le Caire": "Mamelouks",
                    "Constantinople": "Byzance"}

    # Les ancres ne décident aucune cellule : celles de la France et de l'Angleterre échangées, le pays
    # de chaque cellule reste le même.
    par_nom = {puissance.nom: puissance.id for puissance in table.puissances}
    france, angleterre = par_nom["France"], par_nom["Angleterre"]
    echange = {france: angleterre, angleterre: france}
    table_echangee = dataclasses.replace(table, ancres=tuple(
        dataclasses.replace(a, puissance=echange.get(a.puissance, a.puissance)) for a in table.ancres))
    assert puissances_depuis_monde(monde, table=table_echangee) == vue

    # Une cellule sans pays est une cellule que la table laisse sans pays, avec sa raison : sa lacune, ou
    # la ville sans pays du bourg de son partage.
    frontieres = frontieres_du_monde(monde)
    lieux = puissances_des_lieux(monde, frontieres=frontieres)
    sans_pays = _sans_pays_de_la_table(monde)
    assert sans_pays and cellules_non_couvertes(vue) == sans_pays
    for cid in sans_pays:
        raison = frontieres.lacunes.get(cid) or " ".join(
            v.raison for v in frontieres.partages.get(cid, ()) if v.pays is None and lieux[cid, 0] is None)
        assert raison.strip(), f"cellule {cid} sans pays et sans raison"
    print(f"cellules_de_référence_distinctes={len(set(cellules.values()))}, sans_pays={len(sans_pays)}")
    # Contre-épreuve : une cellule retirée de la table est refusée en la nommant.
    cid = cellules["Paris"]
    amputee = dataclasses.replace(frontieres, cellules={c: p for c, p in frontieres.cellules.items() if c != cid})
    with pytest.raises(PuissanceInvalide, match=f"cellule {cid}, champ cell_id"):
        puissances_depuis_monde(monde, table=table, frontieres=amputee)


def test_compte_de_toutes_les_cellules_et_de_toutes_les_puissances():
    monde = World.charger(0)
    table = charger_table()
    vue = puissances_depuis_monde(monde)
    non_couvertes = len(cellules_non_couvertes(vue))
    couvertes = sum(puissance_id is not None for puissance_id in vue.values())
    ids_puissances = {puissance.id for puissance in table.puissances}
    assert set(vue) == set(monde.cells)
    assert couvertes + non_couvertes == len(monde.cells)
    assert couvertes > 0 and non_couvertes > 0
    assert {valeur for valeur in vue.values() if valeur is not None} <= ids_puissances
    # Chaque puissance tient une cellule, ou au moins un lieu d'une cellule partagée, sauf le
    # Saint-Empire, rendu à ses princes. Venise tient des cellules outre-mer et des lieux du Trévisan. Le Brandebourg tient
    # la cellule de la Nouvelle-Marche, où Josse a sa capitale ; celle de Berlin a pour bourg Wittenberg,
    # capitale de la Saxe.
    lieux = puissances_des_lieux(monde)
    sans_cellule = [p.nom for p in table.puissances if p.id not in vue.values()]
    for puissance in table.puissances:
        if puissance.nom != "Saint-Empire":
            assert puissance.id in vue.values() or puissance.id in lieux.values(), puissance.nom
    empire = next(p.id for p in table.puissances if p.nom == "Saint-Empire")
    assert empire not in vue.values() and empire not in lieux.values()
    print(f"puissances_sans_cellule={sans_cellule}")
    # Le comté de Genève et l'évêché de Sion siègent hors du bourg : des lieux, aucune cellule entière ni bourg.
    assert sans_cellule == ["Saint-Empire", "Comté de Genève", "Évêché de Sion"]

    # La puissance de chaque cellule est celle que la table des frontières décide.
    assert vue == decisions_des_frontieres(monde, table, frontieres_du_monde(monde, table))
    print(f"couvertes={couvertes}, non_couvertes={non_couvertes}")


def test_vue_pure_que_le_tick_ne_lit_pas():
    monde = World.charger(0)
    avant = json.dumps(monde.to_dict(), sort_keys=True)
    attributs_avant = {cell_id: tuple(vars(cellule)) for cell_id, cellule in monde.cells.items()}
    premiere = puissances_depuis_monde(monde)
    seconde = puissances_depuis_monde(monde)
    apres = json.dumps(monde.to_dict(), sort_keys=True)
    attributs_apres = {cell_id: tuple(vars(cellule)) for cell_id, cellule in monde.cells.items()}
    print(f"vues_identiques={premiere == seconde}, monde_inchangé={avant == apres}")
    assert premiere and premiere == seconde
    assert avant == apres
    assert attributs_avant == attributs_apres


def test_lecture_des_douze_ajouts(tmp_path):
    attendues = {
        "Venise", "Milan", "Florence", "Gênes", "États de l'Église", "Naples",
        "Sicile", "Savoie", "Union de Kalmar", "Ordre teutonique",
        "Pologne", "Hongrie",
    }

    def compter(table):
        visees = {ancre.puissance for ancre in table.ancres}
        return sum(p.nom in attendues and p.id in visees for p in table.puissances)

    def verifier_bornes(table, document):
        assert 101 <= len(table.puissances) == len(document["puissances"]) <= 102
        assert 135 <= len(table.ancres) == len(document["ancres"]) <= 140

    table = charger_table()
    verifier_bornes(table, _document())
    ajouts_lus = compter(table)
    document = _document()
    hongrie = next(p for p in document["puissances"] if p["nom"] == "Hongrie")
    document["puissances"].remove(hongrie)
    document["ancres"] = [a for a in document["ancres"] if a["puissance"] != hongrie["id"]]
    table_reduite = charger_table(_ecrire(tmp_path, document))
    ajouts_reduits = compter(table_reduite)
    with pytest.raises(AssertionError):
        verifier_bornes(table_reduite, document)
    print(f"ajouts_lus={ajouts_lus}, ajouts_réduits={ajouts_reduits}, bornes_refusées=1")
    assert ajouts_lus == len(attendues) == 12
    assert ajouts_reduits == 11


@pytest.mark.parametrize("nom,champ,valeur", [
    ("Gênes", "ancres", None),
    ("Milan", "nature", "duché"),
    ("Savoie", "nature", "comté"),
    ("Hongrie", "religion", "protestante"),
])
def test_refus_des_nouveaux_cas(tmp_path, nom, champ, valeur):
    document = _document()
    puissance = next(p for p in document["puissances"] if p["nom"] == nom)
    if champ == "ancres":
        document["ancres"] = [a for a in document["ancres"] if a["puissance"] != puissance["id"]]
    else:
        puissance[champ] = valeur
    with pytest.raises(PuissanceInvalide) as erreur:
        charger_table(_ecrire(tmp_path, document))
    message = str(erreur.value)
    refus_observes = int(f"puissance {puissance['id']}" in message and champ in message)
    print(f"refus_observés={refus_observes}/1, cas={nom}, champ={champ}")
    assert refus_observes == 1
    assert next(p for p in charger_table().puissances if p.nom == "Milan").nature == "principauté"


def test_nouvelles_puissances_connues(tmp_path):
    attendues = {
        "Venise": "république", "Milan": "principauté", "Florence": "république",
        "Gênes": "république", "États de l'Église": "Église", "Naples": "royaume",
        "Sicile": "royaume", "Savoie": "principauté", "Union de Kalmar": "royaume",
        "Ordre teutonique": "ordre", "Pologne": "royaume", "Hongrie": "royaume",
    }

    def connues(table):
        par_nom = {p.nom: p for p in table.puissances}
        return (attendues.keys() <= par_nom.keys()
                and all(par_nom[nom].nature == nature and par_nom[nom].religion == "catholique"
                        for nom, nature in attendues.items()))

    vraie = connues(charger_table())
    document = _document()
    next(p for p in document["puissances"] if p["nom"] == "États de l'Église")["nature"] = "royaume"
    eglise_fausse = connues(charger_table(_ecrire(tmp_path, document)))
    document = _document()
    milan = next(p for p in document["puissances"] if p["nom"] == "Milan")
    document["puissances"].remove(milan)
    document["ancres"] = [a for a in document["ancres"] if a["puissance"] != milan["id"]]
    milan_absente = connues(charger_table(_ecrire(tmp_path, document)))
    print(f"connues={int(vraie)}, église_fausse={int(eglise_fausse)}, milan_absente={int(milan_absente)}")
    assert vraie and not eglise_fausse and not milan_absente


def test_geographie_et_compte_des_douze_nouvelles_puissances():
    monde = World.charger(0)
    positions = charger_positions()
    latitude = charger_latitude_moyenne()
    table = charger_table()
    points = {
        "Venise": (45.44, 12.33), "Milan": (45.46, 9.19),
        "Florence": (43.77, 11.26), "États de l'Église": (41.90, 12.50),
        "Gênes": (44.41, 8.93), "Naples": (40.85, 14.27),
        "Sicile": (38.12, 13.36), "Savoie": (45.57, 5.92),
        "Union de Kalmar": (55.68, 12.57), "Ordre teutonique": (54.04, 19.03),
        "Pologne": (50.06, 19.94), "Hongrie": (47.50, 19.04),
    }
    cellules = {nom: _cellule_la_plus_proche(point, positions, latitude)
                for nom, point in points.items()}
    vue = puissances_depuis_monde(monde)
    noms = {nom: puissance_de_cellule(cell_id, vue, table).nom
            for nom, cell_id in cellules.items()}
    couvertes = sum(p is not None for p in vue.values())
    non_couvertes = len(cellules_non_couvertes(vue))
    print(f"cellules_distinctes={len(set(cellules.values()))}, couvertes={couvertes}, non_couvertes={non_couvertes}")
    assert len(set(cellules.values())) == len(points) > 0
    # Le point de Venise tombe dans la cellule partagée du Véronais, dont le bourg est celui de Padoue, siège
    # des Carrara : Venise n'y tient que des lieux (Trévise).
    assert noms == {nom: ("Padoue" if nom == "Venise" else nom) for nom in points}
    lieux = puissances_des_lieux(monde)
    ids = {p.nom: p.id for p in table.puissances}
    venise, milan = ids["Venise"], ids["Milan"]
    assert cellules["Venise"] in charger_frontieres().partages
    assert sum(p == venise for (cid, _), p in lieux.items() if cid == cellules["Venise"]) > 0
    assert couvertes + non_couvertes == len(monde.cells)

    # Les ancres ne décident aucune cellule : celles de Venise et de Milan échangées, ou une ancre de Milan
    # ajoutée à Vérone, la vue reste la même.
    echangees = tuple(dataclasses.replace(a, puissance=milan if a.puissance == venise
                                           else venise if a.puissance == milan else a.puissance)
                      for a in table.ancres)
    assert puissances_depuis_monde(monde, table=dataclasses.replace(table, ancres=echangees)) == vue
    verone = dataclasses.replace(next(a for a in table.ancres if a.nom == "Milan"),
                                 id=max(a.id for a in table.ancres) + 1,
                                 nom="Vérone", lat=45.44, lon=10.99)
    assert puissances_depuis_monde(monde, table=dataclasses.replace(table, ancres=table.ancres + (verone,))) == vue
    # Dans le monde, la table ne laisse à Venise aucune cellule entière en Italie : seulement des lieux. Ses
    # cellules sont celles d'outre-mer que la table lui déclare (la Crète, Corfou, Négrepont…), et les
    # cellules partagées dont le bourg est vénitien (Athènes, Scutari).
    frontieres = charger_frontieres()
    outre_mer = ({c for c, p in frontieres.cellules.items() if p == venise}
                 | {c for c in frontieres.partages if lieux.get((c, 0)) == venise})
    assert outre_mer and {c for c, p in vue.items() if p == venise} == outre_mer
    assert cellules["Venise"] not in outre_mer


def test_ancrage_sans_piege():
    table = charger_table()
    # Les villes dont le point ne doit porter l'ancre d'aucune puissance : Bologne et Padoue ont quitté la
    # liste, devenues pays de la table avec leur propre ancre.
    pieges = {
        "Vérone": (45.44, 10.99), "Pise": (43.72, 10.40),
        "Sienne": (43.32, 11.33), "Pérouse": (43.11, 12.39),
        "Turin": (45.07, 7.69), "Visby": (57.64, 18.29),
        "Candie": (35.34, 25.14), "Corfou": (39.62, 19.92),
    }

    # Chivasso, siège des Paléologues de Montferrat, est à 0,12° de latitude et 0,2° de longitude de Turin : la seule
    # ancre admise près d'un piège, et à son point à elle.
    admise = ("Chivasso", "Turin", 45.19, 7.89)

    def proches(ancres):
        return sorted((a.nom, ville, a.lat, a.lon) for a in ancres for ville, (lat, lon) in pieges.items()
                      if abs(a.lat - lat) < .2 and abs(a.lon - lon) < .2)

    sur_piege = proches(table.ancres)
    florence = next(a for a in table.ancres if a.nom == "Florence")
    lat, lon = pieges["Pise"]
    pise = dataclasses.replace(florence, id=max(a.id for a in table.ancres) + 1,
                               nom="Pise", lat=lat, lon=lon)
    lat, lon = pieges["Turin"]
    turin = dataclasses.replace(pise, nom="Chivasso", lat=lat, lon=lon)
    print(f"ancres_près_d_un_piège={sur_piege}")
    assert sur_piege == [admise]
    assert proches(table.ancres + (pise,)) == sorted([admise, ("Pise", "Pise", *pieges["Pise"])])
    # Une ancre posée sur Turin même ne passe pas sous le nom de Chivasso.
    assert proches(table.ancres + (turin,)) == sorted([admise, ("Chivasso", "Turin", lat, lon)])


ORIENT_CONNU = {
    "Byzance": ("empire", "orthodoxe"), "Ottomans": ("sultanat", "musulmane"),
    "Serbie": ("principauté", "orthodoxe"), "Bosnie": ("royaume", "catholique"),
    "Valachie": ("principauté", "orthodoxe"), "Moldavie": ("principauté", "orthodoxe"),
    "Novgorod": ("république", "orthodoxe"), "Pskov": ("république", "orthodoxe"),
    "Horde d'Or": ("khanat", "musulmane"), "Mamelouks": ("sultanat", "musulmane"),
    "Hafsides": ("sultanat", "musulmane"), "Zayyanides": ("sultanat", "musulmane"),
    "Mérinides": ("sultanat", "musulmane"), "Chypre": ("royaume", "catholique"),
    "Hospitaliers": ("ordre", "catholique"),
}


def test_lecture_des_quinze_ajouts_orientaux(tmp_path):
    def compter(table):
        visees = {a.puissance for a in table.ancres}
        return sum(p.nom in ORIENT_CONNU and p.id in visees for p in table.puissances)

    table = charger_table()
    ajouts_lus = compter(table)
    print(f"ajouts_lus={ajouts_lus}")
    assert ajouts_lus == len(ORIENT_CONNU) == 15
    lituanie = next(p.id for p in table.puissances if p.nom == "Lituanie")
    assert {"Kiev", "Smolensk"} <= {a.nom for a in table.ancres if a.puissance == lituanie}
    document = _document()
    byzance = next(p for p in document["puissances"] if p["nom"] == "Byzance")
    document["puissances"].remove(byzance)
    document["ancres"] = [a for a in document["ancres"] if a["puissance"] != byzance["id"]]
    ajouts_reduits = compter(charger_table(_ecrire(tmp_path, document)))
    print(f"sans_Byzance={ajouts_reduits}")
    assert ajouts_reduits == 14
    with pytest.raises(AssertionError):
        assert ajouts_reduits == len(ORIENT_CONNU)


@pytest.mark.parametrize("nom,champ,valeur", [
    ("Byzance", "ancres", None), ("Ottomans", "nature", "beylik"),
    ("Horde d'Or", "nature", "horde"), ("Mamelouks", "religion", "copte"),
])
def test_refus_des_cas_orientaux(tmp_path, nom, champ, valeur):
    document = _document()
    puissance = next(p for p in document["puissances"] if p["nom"] == nom)
    if champ == "ancres":
        document["ancres"] = [a for a in document["ancres"] if a["puissance"] != puissance["id"]]
    else:
        puissance[champ] = valeur
    with pytest.raises(PuissanceInvalide) as erreur:
        charger_table(_ecrire(tmp_path, document))
    refus_observes = int(f"puissance {puissance['id']}" in str(erreur.value) and champ in str(erreur.value))
    print(f"refus_observés={refus_observes}/1, cas={nom}, champ={champ}")
    assert refus_observes == 1
    assert next(p for p in charger_table().puissances if p.nom == "Byzance").nature == "empire"


def test_puissances_orientales_connues(tmp_path):
    def connues(table):
        par_nom = {p.nom: (p.nature, p.religion) for p in table.puissances}
        return all(par_nom.get(nom) == traits for nom, traits in ORIENT_CONNU.items())

    vraie = connues(charger_table())
    print(f"connues={int(vraie)}, attendues={len(ORIENT_CONNU)}")
    assert vraie and len(ORIENT_CONNU) > 0
    document = _document()
    next(p for p in document["puissances"] if p["nom"] == "Byzance")["religion"] = "catholique"
    byzance_fausse = connues(charger_table(_ecrire(tmp_path, document)))
    document = _document()
    hospitaliers = next(p for p in document["puissances"] if p["nom"] == "Hospitaliers")
    document["puissances"].remove(hospitaliers)
    document["ancres"] = [a for a in document["ancres"] if a["puissance"] != hospitaliers["id"]]
    hospitaliers_absents = connues(charger_table(_ecrire(tmp_path, document)))
    print(f"Byzance_fausse={int(byzance_fausse)}, Hospitaliers_absents={int(hospitaliers_absents)}")
    assert not byzance_fausse and not hospitaliers_absents


def test_geographie_et_compte_des_puissances_orientales():
    monde, table = World.charger(0), charger_table()
    positions, latitude = charger_positions(), charger_latitude_moyenne()
    points = {
        "Mistra": (37.07, 22.37, "Byzance"), "Edirne": (41.68, 26.56, "Ottomans"),
        "Ankara": (39.93, 32.85, "Ottomans"), "Kruševac": (43.58, 21.33, "Serbie"),
        "Bobovac": (44.14, 18.22, "Bosnie"), "Târgoviște": (44.93, 25.46, "Valachie"),
        "Suceava": (47.65, 26.26, "Moldavie"), "Novgorod": (58.52, 31.27, "Novgorod"),
        "Pskov": (57.82, 28.33, "Pskov"), "Qırq Yer": (44.74, 33.88, "Horde d'Or"),
        "Tunis": (36.81, 10.18, "Hafsides"), "Tlemcen": (34.88, -1.32, "Zayyanides"),
        "Fès": (34.03, -5.00, "Mérinides"), "Nicosie": (35.17, 33.36, "Chypre"),
        "Rhodes": (36.43, 28.22, "Hospitaliers"), "Kiev": (50.45, 30.52, "Lituanie"),
    }
    cellules = {nom: _cellule_la_plus_proche((lat, lon), positions, latitude)
                for nom, (lat, lon, _) in points.items()}
    vue = puissances_depuis_monde(monde)
    couvertes, non_couvertes = sum(p is not None for p in vue.values()), len(cellules_non_couvertes(vue))
    print(f"cellules_distinctes={len(set(cellules.values()))}, couvertes={couvertes}, non_couvertes={non_couvertes}")
    assert len(set(cellules.values())) == len(points) > 0
    assert couvertes + non_couvertes == len(monde.cells)
    assert {nom: puissance_de_cellule(cellule, vue, table).nom for nom, cellule in cellules.items()} == {
        nom: puissance for nom, (_, _, puissance) in points.items()}

    # Les ancres ne décident aucune cellule : celles de Byzance et des Ottomans échangées, une ancre
    # ottomane ajoutée à Brousse ou celle de Nicosie retirée, la vue reste la même.
    constantinople = _cellule_du_point(monde, 41.01, 28.98)
    par_nom = {p.nom: p.id for p in table.puissances}
    byzance, ottomans = par_nom["Byzance"], par_nom["Ottomans"]
    echange = {byzance: ottomans, ottomans: byzance}
    table_echangee = dataclasses.replace(table, ancres=tuple(
        dataclasses.replace(a, puissance=echange.get(a.puissance, a.puissance)) for a in table.ancres))
    bursa = dataclasses.replace(next(a for a in table.ancres if a.puissance == ottomans),
                               id=max(a.id for a in table.ancres) + 1, nom="Bursa", lat=40.19, lon=29.06)
    table_bursa = dataclasses.replace(table, ancres=table.ancres + (bursa,))
    sans_nicosie = dataclasses.replace(table, ancres=tuple(a for a in table.ancres if a.nom != "Nicosie"))
    for alteree in (table_echangee, table_bursa, sans_nicosie):
        assert puissances_depuis_monde(monde, table=alteree) == vue
    assert puissance_de_cellule(constantinople, vue, table).nom == "Byzance"
    cellules_chypre = sum(p == par_nom["Chypre"] for p in vue.values())
    print(f"Constantinople=Byzance, Chypre={cellules_chypre}")
    assert cellules_chypre > 0


def test_ancrage_oriental_sans_piege():
    table = charger_table()
    pieges = {"Bursa": (40.19, 29.06), "Iznik": (40.43, 29.72), "Athènes": (37.98, 23.73)}

    def compter(ancres):
        return sum(any(abs(a.lat - lat) < .2 and abs(a.lon - lon) < .2
                       for lat, lon in pieges.values()) for a in ancres)

    ancres_sur_piege = compter(table.ancres)
    ottomans = next(p.id for p in table.puissances if p.nom == "Ottomans")
    bursa = dataclasses.replace(next(a for a in table.ancres if a.puissance == ottomans),
                               id=max(a.id for a in table.ancres) + 1, nom="Bursa", lat=40.19, lon=29.06)
    contre_epreuve = compter(table.ancres + (bursa,))
    print(f"ancres_sur_piege={ancres_sur_piege}, avec_Bursa={contre_epreuve}")
    assert ancres_sur_piege == 0 and contre_epreuve == 1


def test_projection_epsg3035_au_centimetre():
    from sim.projection import projeter_epsg3035

    villes = json.loads((TABLE.parent / "villes-1400.json").read_text(encoding="utf-8"))["villes"]
    sieges = json.loads((TABLE.parent / "seigneuries-1400.json").read_text(encoding="utf-8"))["seigneuries"]
    points = [(v["latitude"], v["longitude"], v["x_m"], v["y_m"]) for v in villes]
    points += [(s["siege"]["lat"], s["siege"]["lon"], s["siege"]["x_m"], s["siege"]["y_m"])
               for s in sieges]
    assert len(villes) == 58 and sieges and len(points) == len(villes) + len(sieges)
    ecarts = [abs(obtenu - attendu) for lat, lon, x, y in points
              for obtenu, attendu in zip(projeter_epsg3035(lat, lon), (x, y))]
    assert max(ecarts) <= 0.01
    for alteration in ({"longitude_origine": 9.0}, {"aplatissement": 0.0}):
        assert any(abs(obtenu - attendu) > 0.01 for lat, lon, x, y in points
                   for obtenu, attendu in zip(projeter_epsg3035(lat, lon, **alteration), (x, y)))
    print(f"points_comparés={len(points)}, écart_maximal_m={max(ecarts)}")


def test_les_ancres_sont_des_points_et_ne_decident_aucune_cellule():
    from collections import Counter
    from sim.projection import projeter_epsg3035
    from sim.villes import point_dans_geometrie

    monde, table = World.charger(0), charger_table()
    vue = puissances_depuis_monde(monde)
    ids = {p.nom: p.id for p in table.puissances}
    hors = {(a.id, a.nom) for a in table.ancres if not any(
        point_dans_geometrie(*projeter_epsg3035(a.lat, a.lon), cell["geometry"])
        for cell in monde.carte.values())}
    assert hors == {(25, "Venise"), (37, "Copenhague")}
    # Byzance est réduite à Constantinople, à la Morée et aux îles du nord de l'Égée ; les Ottomans
    # tiennent les deux côtés des Détroits. Les cellules sans pays sont les lacunes de la table et les
    # partages dont le bourg est d'une ville sans pays.
    comptes = Counter(vue.values())
    assert (comptes[ids["Byzance"]], comptes[ids["Ottomans"]]) == (10, 33)
    # Le Mayo des Burke et Achill, lacunes des Seigneuries d'Irlande, n'ont plus de pays.
    assert (sum(p is not None for p in vue.values()), comptes[None]) == (551, 45)
    grenade = [a for a in table.ancres if a.nom in {"Grenade", "Malaga"}]
    assert len(grenade) == 2 and all(point_dans_geometrie(
        *projeter_epsg3035(a.lat, a.lon), monde.carte[10209]["geometry"]) for a in grenade)
    assert vue[10209] == ids["Grenade"]
    # Contre-épreuve : l'ancre de Constantinople déplacée à Edirne, ou en Bithynie, ne change aucune cellule.
    edirne = next(a for a in table.ancres if a.nom == "Edirne")
    for lat, lon in ((edirne.lat, edirne.lon), (40.77, 29.92)):
        alteree = dataclasses.replace(table, ancres=tuple(
            dataclasses.replace(a, lat=lat, lon=lon) if a.nom == "Constantinople" else a for a in table.ancres))
        assert puissances_depuis_monde(monde, table=alteree) == vue
    print(f"Byzance={comptes[ids['Byzance']]}, Ottomans={comptes[ids['Ottomans']]}, hors_carte={hors}")


def _puissance_du_lieu_de(monde, places, vue, lieux, x, y):
    """La puissance du lieu dont la place est la plus proche du point (x, y), dans la cellule qui le contient :
    celle de sa ville de partage dans une cellule partagée, sinon celle de sa cellule."""
    from sim.villes import point_dans_geometrie
    cid = next(c for c in sorted(monde.carte) if point_dans_geometrie(x, y, monde.carte[c]["geometry"]))
    rang = min(range(len(places[cid])), key=lambda r: ((places[cid][r].x_m - x) ** 2 + (places[cid][r].y_m - y) ** 2, r))
    return lieux.get((cid, rang), vue[cid])


def test_le_lieu_de_constantinople_est_byzantin():
    """La cellule de Constantinople est partagée entre Byzance (Constantinople, Sélymbria) et les Ottomans (Çorlu,
    Kırk Kilise) : le lieu le plus proche de la ville est byzantin, au point de `villes-1400.json` comme à celui
    de la table des frontières."""
    from sim.places import places_du_monde
    from sim.projection import projeter_epsg3035
    from sim.villes import charger_villes
    monde, table = World.charger(0), charger_table()
    places, vue, lieux = places_du_monde(monde), puissances_depuis_monde(monde), puissances_des_lieux(monde)
    ids = {p.nom: p.id for p in table.puissances}
    ville = next(v for v in charger_villes() if v.nom == "Constantinople")
    partage = {v.nom: v for villes in charger_frontieres().partages.values() for v in villes}
    points = [(ville.x_m, ville.y_m), projeter_epsg3035(partage["Constantinople"].lat, partage["Constantinople"].lon)]
    assert points and all(_puissance_du_lieu_de(monde, places, vue, lieux, *p) == ids["Byzance"] for p in points)
    # Contre-épreuve : le même point posé à Çorlu ou à Kırk Kilise tombe chez les Ottomans.
    for nom in ("Çorlu", "Kırk Kilise"):
        point = projeter_epsg3035(partage[nom].lat, partage[nom].lon)
        assert _puissance_du_lieu_de(monde, places, vue, lieux, *point) == ids["Ottomans"]


def test_irlande_le_pale_et_non_l_ile_entiere():
    """La seigneurie d'Irlande tient Dublin, au cœur du Pale ; Sligo, des Ó Conchobhair Sligigh, et Armagh, au pays
    des Ó Néill, n'y sont plus : la puissance du lieu de chaque ville, au point de sa ville."""
    from sim.places import places_du_monde
    from sim.projection import projeter_epsg3035
    monde, table = World.charger(0), charger_table()
    places, vue, lieux = places_du_monde(monde), puissances_depuis_monde(monde), puissances_des_lieux(monde)
    irlande = next(p.id for p in table.puissances if p.nom == "Irlande")
    def puissance(lat, lon):
        return _puissance_du_lieu_de(monde, places, vue, lieux, *projeter_epsg3035(lat, lon))
    assert puissance(53.35, -6.26) == irlande
    assert puissance(54.27, -8.47) not in (irlande, None) and puissance(54.35, -6.65) not in (irlande, None)
    # Contre-épreuve : un point de Londres n'est pas à l'Irlande.
    assert puissance(51.51, -0.13) != irlande
