# Les gens de Chambéry

Ce dossier fabrique ceux qu'on croise dans les rues : leur corps, leurs habits, leurs gestes,
et la façon dont ils tiennent un outil. L'enfant et les soldats des batailles sont façonnés par
script ; les huit adultes de la ville ont été modelés avec Meshy, et ce dossier les prépare. Tous
les gestes sont écrits ici. Unity lit le résultat sous `3d/unity/Assets/ForgeLocal3D/Montagne/`.

| fichier | ce qu'il dit |
|---|---|
| `corps.json` | la fiche de chacun (taille, carrure, habit) et la liste de ce qu'on peut tenir |
| `mannequin.py` | façonne un corps habillé, ses étoffes et son visage |
| `gestes.py` | le squelette, le même pour tous, et chaque geste, écrit une seule fois |
| `corps.py` | cuit le tout : trois niveaux de détail, les gestes en matrices, les images |
| `modeles.py` | prépare un corps modelé ailleurs : ses os, ses étoffes à teindre, ses trois niveaux, les mêmes gestes |

```powershell
blender -b --factory-startup -P corps.py                       # tous les corps, quelques minutes
blender -b --factory-startup -P corps.py -- --corps femme      # un seul
blender -b --factory-startup -P corps.py -- --planche C:\temp\gestes.png --gestes "marche:sac,scier:scie" --cap 35
```

Le squelette a vingt-deux os et porte les noms de Mixamo : un corps venu d'ailleurs sait donc
les mêmes gestes, s'il a ces os-là.

## Un corps modelé ailleurs

```powershell
blender -b --factory-startup -P modeles.py -- --depot <dossier>                     # tous
blender -b --factory-startup -P modeles.py -- --depot <dossier> --corps marchand    # un seul
blender -b --factory-startup -P modeles.py -- --depot <dossier> --corps marchand --planche C:\temp\marchand.png
```

Ses originaux restent hors de git, dans le dépôt qu'on lui donne : `<source>/<source>.fbx` et ses
images `_couleur`, `_normale`, `_rugosite`. Sa fiche est dans `corps.json`, sous `modeles`. Ses
`regles` disent à quelle couleur et à quelle hauteur se reconnaît chaque étoffe ; la première qui
accepte un point l'emporte. Une étoffe que le jeu teint devient grise et garde ses plis, le reste
garde sa couleur. `jupe` dit d'où pend une robe, pour qu'elle suive les cuisses sans se déchirer.
La planche montre ses gestes et ses étoffes : on la regarde avant de cuire.

Un corps aux jambes courtes fait des pas plus courts et plus vifs, et son pied ne glisse pas.

| corps | qui le porte |
|---|---|
| `homme`, `femme` | les petites gens et les paysans |
| `ouvrier` | les forgerons, tanneurs, boulangers, scieurs et meuniers, et les grands fils |
| `marchand` | les hommes des foyers marchands |
| `moine` | les frères, un foyer sans métier sur trois aux Prêcheurs |
| `noble`, `dame` | les foyers sans métier du quartier du Château |
| `soldat` | qui garde une porte : des habitants du voisinage, à tour de rôle |
| `enfant` | les enfants |

Qui part à un ouvrage de force, un chantier, un champ ou une charrette, n'y met ni robe longue ni
pourpoint : il y va en homme ou en ouvrier.

Dans `corps.json`, `visage` dit combien de fois la figure est plus grande que le reste dans l'atlas,
et lui garde des triangles quand le corps s'allège : une barbe s'y peint mèche à mèche, et les yeux
restent entiers. `niveaux`, les triangles des trois niveaux de détail, vaut pour tous ; un corps peut
avoir les siens, comme `homme`, dont la cape et le chaperon s'affaissent à 760 triangles.

## Du corps au passant

Un `.corps` se range dans Unity comme un modèle (`Montagne/Editor/ImporteurDeCorps.cs`). Son
en-tête porte l'empreinte des quatre images dont il est né : une image refaite sans lui fait
échouer un test (`GensDeLaCiteTests`).

| canal | ce qu'il porte |
|---|---|
| `_c.jpg` | la couleur ; une étoffe y est un gris moyen, que le jeu teint |
| `_n.jpg` | la normale |
| `_s.jpg` | la rugosité et l'occlusion |
| `_r.png` | les étoffes à teindre : chaperon, robe, chausses, et les cheveux |

Le jeu dessine tous ceux qui ont le même corps en un seul appel : le geste de chacun se lit
dans une texture, sa teinte et sa maigreur sont les siennes (`FouleDeMontagne.cs`,
`Shaders/Gens.shader`). Un pied posé recule à la vitesse de la marche : il ne glisse pas. Le fichier dit aussi, pour chaque
geste, où se tient la main droite : le jeu y tend la longe d'une bête qu'on mène.

## Ce qu'ils font

Le monde dit combien de foyers vivent dans chaque maison, leur métier, les ateliers ouverts
hier, les paysans que la ville leur prête, les bras d'un chantier et la faim du bourg
(`GET /cite/metiers`, `GET /cite`). L'heure et les pas sont de l'affichage : un jour du monde n'a
pas d'heures. Ceux que le monde ne compte pas, un farceur ou une lavandière, sont des gens de ses
foyers : chacun garde son logis et son métier.

| fichier de `Montagne/` | ce qu'il fait |
|---|---|
| `VoiesDeLaCite.cs` | où l'on peut marcher, et le chemin d'un point à un autre |
| `LieuxDeLaCite.cs` | où l'on se tient : puits, étals, établis, comptoirs, église, champs, et de part et d'autre d'une porte |
| `LieuxDeLaRue.cs` | où l'on se tient encore : au lavoir, sur les tréteaux et devant eux, au camp des marchands de passage, dans un jardin ou une cour, et la tâche qu'on y fait |
| `OuvriersDeLaCite.cs` | les places d'un chantier, et ce qu'on y fait à chaque étape |
| `PeupleDeLaCite.cs` | la journée de chacun, composée hors du fil d'affichage |
| `GensDeLaRue.cs` | le guet des portes, les dames et les frères, les maraîchères, les farceurs et leur public, les flâneurs, et qui travaille dans une cour |
| `CharroiDeLaCite.cs` | les charrettes d'un jour : ce qu'elles portent, à quelle heure, et la journée de leur meneur |
| `EcartsDesPassants.cs` | comment chacun s'écarte d'une charrette, ou la laisse passer |
| `HabitsDeLaCite.cs` | les couleurs d'un habit et sa boue, d'après le quartier, la bourse et le métier |
| `RuesDeLaCite.cs` | relit le monde, montre où en est chacun, répond à la souris |
| `PagesDeLaVille.cs` | ce que dit un clic sur un passant ou sur une maison |

Le chemin du joueur se rejoue à la souris, contre le vrai service :

```powershell
py -m atelier unity capture --scenario chambery-gens --sortie C:\temp\gens
```
