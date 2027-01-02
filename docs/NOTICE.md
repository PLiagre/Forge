# Notice d'utilisation

> Tout ce qu'on peut lancer, dans l'ordre où on en a besoin. Les sorties citées
> sont des exemples. La chaîne d'agents (pilote, rôles, lots) est décrite dans
> [WORKFLOW.md](WORKFLOW.md) et [CLAUDE.md](../CLAUDE.md).

---

## 0. Ce dont on a besoin

| pour | il faut |
|---|---|
| le moteur | **Python 3.11+**, et rien d'autre |
| le tableau de bord, la chronique | Python seul ; Chromium et ffmpeg **seulement** pour la vidéo |
| la carte de statistique | `numpy`, `pillow` |
| le rendu 3D | en plus : `forge3d`, et un GPU |
| les tests | `pytest` |
| la ville | **Unity 6000.0.43f1** + URP 17.0.4, sur Windows |

Le moteur ne dépend de rien. C'est voulu, et c'est vérifié : `jeu/sim/` n'importe
que la bibliothèque standard, pour qu'il tourne sur une machine nue.

**Toutes les commandes du jeu se lancent depuis le dossier `jeu/`** (`cd jeu`),
où vivent `sim/`, `vues/`, `forge/`, `ville/` et `data/`. Les tests se lancent
aussi depuis la racine du dépôt, en préfixant leurs chemins par `jeu/`.

```bash
python3 -m pip install pytest numpy pillow       # tests, carte
python3 -m pip install forge3d                   # rendu 3D seulement
```

---

## 1. La commande qui fait tout

C'est la porte de la V1 : une simulation, trois vues.

```bash
python3 -m forge --ticks 365 --seed 0 --sortie sortie
```

Elle écrit cinq fichiers :

```
sortie/monde.json      la photographie — la seule source des trois vues
sortie/carte.png       la carte de 1400 — densités, frontières, villes, terre choisie et sa fiche ; capitales de l'IA, voisines et gestes (avec --ia)
sortie/tableau.svg     le tableau de bord, en preuve dessinée
sortie/planche.html    la chronique : la suite des instants
sortie/resume.json     ce que la commande a mesuré
```

Ce qu'elle imprime, mesuré sur une année complète :

```json
{"ticks": 365, "seed": 0, "cellules": 596,
 "population_depart": 36969739, "population_arrivee": 38330077,
 "part_survivante": 1.0368, "plafond_de_survie_a_l_amorcage": 1.2505,
 "secondes": 21.28}
```

Deux nombres à lire en premier :

- **`plafond_de_survie_a_l_amorcage`** doit être **≥ 1**. En dessous, le monde
  amorce plus de bouches que sa terre n'en nourrit, et ce qu'on affiche est un
  effondrement, pas une partie.
- **`part_survivante`** dit ce que l'année a fait de la population. Au-dessus
  de 1, le monde croît.

Options utiles :

```bash
--lecture faim          la grandeur des vues (par défaut : densité pour la carte, population pour le tableau)
--pas 15                un instant de chronique tous les N ticks
--sans-chronique        sauter la planche : elle rejoue le monde, donc le paie deux fois
--largeur 1400          finesse du raster de la carte
```

---

## 2. Le moteur seul

```bash
# le monde à t0, sans jouer un tick — le test de fumée
python3 -m sim --ticks 0 --json
```

```json
{"cellules": 596, "population_depart": 36969739, "population_arrivee": 36969739,
 "stock_kg_depart": 369697390.0, "ticks": 0, "seed": 0, "sans_unity": true}
```

```bash
python3 -m sim --ticks 365 --seed 0 --json      # une année, ~21 s
python3 -m sim --ticks 60 --seed 7 --json       # une autre graine, un autre monde
```

Même graine, même monde : le moteur est déterministe, et un test le protège.

Photographier sans afficher :

```bash
python3 -m sim --ticks 0 --seed 0 --snapshot-json monde.json
```

Une **photographie** est un document JSON déterministe : la carte figée, plus
l'état que le moteur a fait évoluer. C'est le seul objet que les vues lisent —
aucune vue ne parle au moteur.

---

## 3. Les trois vues

### 3a. La carte de statistique

Le monde colorié par une de ses grandeurs. Aucun GPU.

```bash
python3 -m vues.relief --snapshot monde.json --lecture population --carte carte.png
```

Six lectures :

| lecture | ce qu'elle montre | échelle |
|---|---|---|
| `population` | habitants par cellule | par rang |
| `densite` | densité en habitants au km², lue dans la photographie | par rang |
| `nourriture` | stock de nourriture, en kg | par rang |
| `faim` | ticks de faim consécutifs | linéaire |
| `dette` | dette alimentaire par habitant | logarithme |
| `bourg` | part des habitants du bourg | linéaire — **refuse** sans le champ `bourg` |

`bourg` refuse sur un snapshot qui ne porte pas la donnée : la lecture est
déclarée, et son refus est l'inventaire honnête de ce qui manque.

**Pourquoi l'échelle « par rang ».** Les populations vont de 5 à 269 000
habitants et se serrent près du haut. En linéaire, presque tout le continent
prend le pas le plus clair ; en logarithme, presque tout prend le plus foncé.
Les deux rendent une image d'une seule couleur. Le rang garantit que le dégradé
sert sur toute sa longueur. Ce qu'il coûte : la couleur ordonne, elle ne mesure
plus — les bornes chiffrées de la légende restent la seule source des
magnitudes.

### 3b. Le tableau de bord

```bash
python3 -m vues.tableau --snapshot monde.json --port 8000
# puis http://localhost:8000
```

```bash
python3 -m vues.tableau --snapshot monde.json --compare monde-an1.json
python3 -m vues.tableau --snapshot monde.json --proof-svg preuve.svg --layer population
```

### 3c. La chronique — la suite des instants

Le tableau montre **un** instant ; la chronique montre leur suite.

```bash
python3 -m vues.chronique --ticks 180 --pas 4 --html planche.html

# garder la chronique pour la redessiner sans resimuler
python3 -m vues.chronique --ticks 180 --pas 4 --json chronique.json
python3 -m vues.chronique --chronique chronique.json --html planche.html

# en faire une vidéo — demande Chromium et ffmpeg
python3 -m vues.chronique --chronique chronique.json --html p.html \
        --bobine monde.webm --bobine-lecture faim
```

Un instant précis se demande par l'adresse : `planche.html?image=12&lecture=faim`.

La chronique sépare le **décor** — géométrie, relief, climat, gisements, écrit
une fois — de l'**image**, ce qui bouge. Cinquante instants ne coûtent donc pas
cinquante fois deux mégaoctets.

### 3d. Le relief, en 3D

Demande `forge3d` et un GPU.

```bash
# la géographie
python3 -m vues.relief --snapshot monde.json --relief relief.png

# la statistique, élevée en relief
python3 -m vues.relief --snapshot monde.json --lecture population --statistique pop3d.png
```

Sans carte graphique, les deux **refusent proprement** avec le code 2 :

```
forge3d ne voit aucun adaptateur GPU (ni logiciel).
```

C'est voulu : la CI ne prétend pas rendre ce qu'elle ne peut pas rendre.

> **Une limite, nommée plutôt que contournée.** Dans la carte de statistique en
> 3D, c'est **la grandeur qui devient le terrain** — la population s'élève, les
> montagnes disparaissent. Colorier la vraie géographie par une grandeur
> indépendante demanderait un second canal de valeurs que `forge3d` n'expose
> pas : `OverlayLayer` ne se construit que depuis un dégradé appliqué au champ
> élevé.

---

## 4. Les tests

```bash
# tout, sauf ce qui demande un GPU
python3 -m pytest sim/tests/ vues/ forge/tests/ -q   # depuis jeu/

# par domaine
python3 -m pytest sim/tests/ -q          # le moteur
python3 -m pytest vues/relief/tests/ -q  # la carte de statistique
python3 -m pytest forge/tests/ -q        # la commande de bout en bout
```

Les tests du moteur sont longs sur un seul cœur :
`-n auto` les joue sur tous les cœurs (`pip install pytest-xdist`). La CI les
répartit en trois tranches, test par test, chacune sur les cœurs de son
runner ; une tranche se rejoue telle quelle en local.

Les **preuves longues** (une année du monde, dix ans) portent la marque
`longue` : la suite qu'une PR doit passer ne les joue pas, la nuit les joue
(`nuit.yml`). La marque se déduit des durées mesurées (`jeu/durees.json`,
`jeu/conftest.py`).

```bash
python3 -m pytest sim/tests/ -q -n auto -m "not chronometre"                 # tout, sur tous les cœurs
python3 -m pytest sim/tests/ -q -n auto -m "not chronometre and not longue"  # la suite rapide
FORGE_TRANCHE=2/3 python3 -m pytest sim/tests/ -q -n auto --dist worksteal -m "not chronometre and not longue"  # la tranche 2 de la CI
python3 -m pytest -m chronometre sim/tests/ -q                               # les tests qui chronomètrent, seuls
```

Quelques tests comparent un temps réel à un budget (un tick sous 100 ms, la
cadence de l'horloge) : sur tous les cœurs ils mesurent la charge de la
machine, pas le moteur. Ils portent `@pytest.mark.chronometre` ; la CI les joue
seuls, dans un travail à part, sans `-n`.

Le test qui garde la V1 :

```bash
python3 -m pytest sim/tests/test_survie.py -k amorce -q -s
# -> plafond derive a l'amorcage = 1.249107
```

Il rougit si le monde recommence à amorcer plus de bouches qu'il n'en nourrit.

---

## 5. La ville, sous Unity

Unity n'est pas sur une VM Linux. Tout ce qui touche au jeu en 3D passe par le
PC Windows (runner `pc-forge`).

```
Unity     : 6000.0.43f1
Pipeline  : URP 17.0.4
Projet    : 3d/unity (kit retenu : le désert)
Paquets   : 3d/unity/Packages/com.victoria.citymode.contracts, .presentation
Contrat   : jeu/ville/FORGEHISTORY_CITY_MODE_CONTRACT.md
Lanceurs  : pc\Ouvrir_Unity.cmd, pc\Ouvrir_Blender_Desert.cmd, pc\Ouvrir_Galerie_Desert.cmd
```

Les packs de l'Asset Store que le désert utilise vivent dans
`3d/unity/Assets/Vendor/`, ignoré par git : voir [3d/README.md](../3d/README.md).

---

## 6. Les pièges qu'on rencontre vraiment

| symptôme | cause | remède |
|---|---|---|
| `vues.relief` sort en code 2 | pas de GPU, ou `forge3d` absent | c'est un refus propre, pas un bug |
| la lecture `bourg` refuse | le snapshot lu ne porte pas le champ `bourg` | rephotographier le monde : `jeu/sim/snapshot_export.py` écrit le champ |
| la carte est d'une seule couleur | échelle mal choisie pour la distribution | `quantile` pour les grandeurs étalées |
| `--bobine` échoue | Chromium ou ffmpeg manquant | `--chrome` et `--ffmpeg` pointent un binaire |
| `--ticks` négatif | refusé | code 2, volontairement |

---

## Les sources de la ville de montagne

Les pièces et les arbres de Chambéry sont modelés ici, par script, dans Blender
([3d/local3d/montagne/](../3d/local3d/montagne/README.md)). Les photographies qui
les habillent, les rameaux des arbres et les ciels viennent de deux
bibliothèques, toutes sous **CC0 1.0** : domaine public, copie et modification
libres, sans mention obligatoire. Rien n'a été acheté, et rien ne vient de
l'Asset Store.

**[Poly Haven](https://polyhaven.com/license)**, CC0 1.0 :

| source | ce qu'elle habille |
|---|---|
| `broken_wall` | moellons |
| `brown_mud` | terre |
| `brown_mud_03` | boue |
| `castle_wall_slates` | rempart |
| `cobblestone_floor_001` | paves |
| `farm_soil` | labour |
| `forest_leaves_04` | feuilles |
| `forrest_ground_01` | sous_bois |
| `marble_cliff_05` | falaise |
| `plaster_stone_wall_02` | pierre_enduite |
| `plastered_wall_03` | enduit |
| `raw_plank_wall` | bois_clair |
| `reed_roof_04` | chaume |
| `rock_08` | pierre_taille |
| `rock_face_03` | roche |
| `rocks_ground_02` | gravier |
| `roof_slates_02` | bardeaux |
| `roof_slates_03` | ardoise |
| `rough_linen` | toile |
| `rough_plaster_broken` | torchis |
| `rough_wood` | poutre |
| `snow_02` | neige |
| `weathered_planks` | planches |
| `withered_grass` | herbe_seche |
| `wood_trunk_wall` | rondins |
| `pine_bark`, `bark_brown_01` | l'écorce des sapins et des feuillus |
| `fir_sapling_medium`, `tree_small_02`, `grass_medium_01` (modèles) | les rameaux et l'herbe de la planche des arbres |
| `namaqualand_boulder_03`, `namaqualand_boulder_04`, `boulder_01` (modèles) | la forme des blocs, le long de l'eau |
| `kloofendal_overcast_puresky`, `kloppenheim_06_puresky` (ciels) | le ciel d'hiver, le ciel d'automne |

**[ambientCG](https://docs.ambientcg.com/license/)**, CC0 1.0 :

| source | ce qu'elle habille |
|---|---|
| `Grass004` | pre |

**Le relief** du site de Chambéry et des montagnes autour vient des
[tuiles Terrain Tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)
(AWS Open Data, format terrarium), au zoom 12. En France, à ce zoom, elles
reprennent le **SRTM**, relevé par la NASA et diffusé par l'U.S. Geological
Survey : domaine public, source à citer. L'éperon du château, la rivière et les
rues sont dessinés ici par-dessus.

**Les adultes de Chambéry**, huit corps (`homme`, `ouvrier`, `femme`, `marchand`, `moine`,
`noble`, `dame` et `soldat`, sous `3d/unity/Assets/ForgeLocal3D/Montagne/`), ont été générés avec
[Meshy](https://www.meshy.ai/) et apportés par le propriétaire du jeu. Meshy
[laisse à qui paie un abonnement](https://help.meshy.ai/en/articles/9992001-can-i-use-my-generated-assets-for-commercial-projects)
les corps qu'il génère, et donne les autres sous
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.fr), qui demande cette mention : modèles
de Meshy, modifiés ici (allégés, leurs étoffes passées au gris pour être teintes, leurs os
ramenés à ceux du jeu). Leurs originaux restent hors de git.

**Les enfants** de Chambéry, **les soldats des batailles** et leurs chevaux, leurs habits, leurs
armes et ce qu'ils portent sont façonnés ici, par script
([3d/local3d/gens/](../3d/local3d/gens/README.md)), comme les gestes de tous : rien n'en est acheté,
numérisé ni tiré d'une personne. Leurs étoffes reprennent la trame de `rough_linen`, nommée
plus haut. Les engins de siège sont de la même main
([3d/local3d/montagne/siege.py](../3d/local3d/montagne/siege.py)).

**Peint ici, sans source :** la planche des étoffes, des denrées, des enseignes et de
la croix de Savoie (`couleurs.py`), le fer et le vitrage (`matieres.py`), la fumée et la
flamme (shaders).

Une source ajoutée sans sa ligne ici fait échouer un test Unity
(`VilleDeMontagneTests`).

## Les sources de la carte

Le relief et les eaux de la carte de 1400 viennent de deux sources publiques, lues une
fois et figées par [3d/local3d/carte/](../3d/local3d/carte/README.md). Leurs originaux
restent hors de git ; ce que le jeu en garde est `relief.bytes` et
`jeu/data/eaux-1400.json`.

| source | ce qu'elle donne | droits |
|---|---|---|
| [Terrain Tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) (AWS Open Data, format terrarium), au zoom 7 | l'altitude, un point par kilomètre, et le fond des vallées où l'eau descend | domaine public en Europe à ce zoom (GMTED2010, SRTM et ETOPO1, relevés de l'USGS, de la NASA et de la NOAA), sources à citer |
| [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) au 1:10 000 000 : `ne_10m_rivers_europe`, `ne_10m_rivers_lake_centerlines`, `ne_10m_lakes`, `ne_10m_lakes_europe` | le tracé des grands cours d'eau et des lacs | domaine public |

**Dessiné ici, sans source :** les arbres, les bâtiments, les meubles des écus, les
montagnes, les bois et les villages à la plume, les villes en miniature, les nefs et la
rose des vents, les soldats, les tentes et les engins. Les rameaux des arbres sont ceux
de la planche de Chambéry, les maisons, les murs et les châteaux ses pièces allégées, et
les matières du sol les siennes : leurs photographies sont nommées plus haut.
