# L'atelier de la ville de montagne

Ce dossier fabrique ce que la cité alpine montre : ses matières, les pièces de
ses maisons, ses arbres et ses ciels. Tout est écrit par des scripts ; aucun
fichier Blender ne se retouche à la main. Unity lit le résultat sous
`3d/unity/Assets/ForgeLocal3D/Montagne/`.

| script | ce qu'il fait | où il écrit |
|---|---|---|
| `py matieres.py` | télécharge les photographies nommées par `matieres.json`, les met à l'échelle, les redresse | `Matieres~/`, `Matieres/` |
| `py ciels.py` | prépare le ciel d'hiver et celui d'automne, et mesure leur lumière | `Textures/` |
| `blender -b -P fabriquer.py` | les pièces du kit, en trois niveaux de détail, avec leur occlusion | `Modeles/` |
| `blender -b -Y -P arbres.py` | la planche de rameaux, puis les arbres, en deux niveaux | `Textures/`, `Modeles/` |
| `blender -b -Y -P roches.py` | les parois et les blocs, tirés de vrais rochers numérisés, en trois niveaux | `Modeles/` |
| `py site_de_chambery.py` | le site : vrai relief, éperon, rivière, rues, lots, murs, forteresse ; et les montagnes autour | `jeu/data/sites/`, `Textures/` |

Puis, dans Unity, `Forge > Montagne > Tout refaire` range tout dans les assets
que le jeu lit :

```powershell
& $unity -batchmode -quit -projectPath 3d\unity -executeMethod Forge.Montagne.FabriqueDeMontagne.Tout -logFile $journal
```

## Dessiner une pièce

`kit.py` décrit les pièces d'une maison, `toitures.py` ses croupes, ses guettes et ses tourelles, `murets.py` les
clôtures de pierre des cours, `communs.py` ce qui la complète et les
bâtiments communs, `forteresse.py` l'enceinte, les tours, la chapelle, le pont et
les terrasses, `details.py` les étals, les outils, le linge, les torches et les
étendards, `chantier.py` l'échafaudage, les fermes, les tas et la grue, `ateliers.py` les établis et ce qu'on porte
à la main ou sur l'épaule, `feu.py` ce qu'un incendie laisse d'une maison, `jardins.py` les planches, les haies, les
treilles et les vignes, `rues.py` les étals de chaque métier, les cuves, les bannières et les barques, `betes.py` les
bêtes, `attelages.py` la charrette qui roule, en morceaux : sa caisse, sa roue, son cheval, sa longe et ses charges, `siege.py`
ce qu'une armée apporte et ce qu'elle laisse : les échelles, le bélier, le trébuchet, le camp, le mur percé, son éboulis et les vantaux du
fort, clos ou brisés. `geometrie.py` porte les gestes de base (une poutre, une pierre, un pan de mur), `sculpture.py` ceux d'un corps de
bête. `couleurs.py` peint la planche des étoffes, des denrées, des feuilles et des enseignes.

Une pièce se dessine face à la rue : x va vers la droite, y vers l'intérieur, z vers
le haut. La trame est de 1,5 m ; un rez-de-chaussée fait 3 m, un étage 2,7 m. Ces
cotes sont écrites dans `kit.json`, et un test vérifie que le jeu a les mêmes.

Pour voir une pièce sans ouvrir Unity :

```powershell
blender -b -P fabriquer.py -- --apercu "rdc_moellons_echoppe,puits" --sortie C:\temp\apercu.png
```

## Ce que porte un sommet

La couleur d'un sommet range quatre nombres : l'ombre cuite, un hasard propre à
chaque planche ou pierre, l'usure de l'arête, et la lumière de l'intérieur. Pour une
étoffe, ce dernier nombre dit de combien le vent l'écarte : rien à son attache, tout
à son bout libre. Pour une bête, il dit ce qui remue d'elle, la tête puis la queue, et une usure
qui n'est qu'aux bêtes dit à quel rythme (`vivre`, dans `betes.py`). Sa seconde coordonnée de texture dit sa matière, par son rang dans
`matieres.json`. Le jeu fond ainsi toute une maison en un seul maillage et un seul
matériau : une maison coûte un appel de dessin.

## Dessiner la cité

`plan_de_chambery.py` est le dessin à la main : rues, murs, château, bâtiments
communs, champs. `site_de_chambery.py` le pose sur le vrai relief, creuse la
rivière, dresse l'éperon, et range les lots le long des rues. Le résultat est une
donnée du monde : `jeu/sim/site1400.py` en tire la ville des foyers servis, et
Unity ne fait que la montrer. Pour voir le plan d'en haut :

```powershell
py site_de_chambery.py --plan C:\temp\plan.png
```

Un site refait change la ville du monde : jouer ensuite
`jeu/sim/tests/test_site1400.py`.

Chaque lot porte la classe de son quartier. Elle décide de ce qu'on voit d'une maison :
la teinte de ses enduits, ses bois peints, la part des toits de tuiles, des guettes et des
tourelles, et ce qui clôt sa cour (`GENRES` dans `Montagne/MaisonDeMontagne.cs`,
`Montagne/ClosDeLaCite.cs`).

## Meubler la cité

Rien ne se pose à la main. `Montagne/RangementDeLaCite.cs` met chaque objet là où son
usage le veut : du bois près d'une porte, des sacs au grenier et au moulin, des étals
sur la place, une meule dans la cour d'une étable, des torches aux portes de la ville. Une cour
montre le métier de sa maison (`DU_METIER`), puis le rang de ses gens (`DU_RANG`). Il refuse le
milieu d'une rue, un sentier, une maison ou un autre objet ; ses règles sont tenues par `CiteDeMontagneTests` et
`VieDeLaCiteTests`.

Trois fichiers le complètent, chacun avec son tirage :

- **Le marché** (`Montagne/MarcheDeLaCite.cs`) : chaque denrée a son bout de la place (`DENREES`), la viande et le poisson
  près de l'eau, le drap et les épices près de la halle ; au milieu, les tréteaux, les changeurs, le pilori, le mât, le parc
  des bêtes à vendre et ce qui se vend à même le sol.
- **Les façades et les portes** (`Montagne/ParuresDeLaCite.cs`) : ce qu'une classe montre (`PAVOIS` : tentures, bannières,
  niches), ce qu'elle tend en travers de sa rue (`CORDES` : guirlandes, linge), et ce qui attend à sa porte (`Attendre` : un
  cheval sellé chez le noble, des oies chez le paysan). Il reste trois mètres sous une corde.
- **Le bord de l'eau et des routes** (`Montagne/RivageDeLaCite.cs`) : les pontons et les barques, l'auge des puits, et hors les
  murs les calvaires et le camp des marchands de passage. On descend au lavoir et aux barques par un escalier dont la pièce et
  les pas suivent la même pente (`Descente`, dans `Montagne/ScenesDeLaCite.cs`).

Les terrains vides disent le quartier :

- **Les scènes** (`Montagne/ScenesDeLaCite.cs`) prennent le sol que rien ne retient (`Montagne/SolLibre.cs`) :
  le jardin d'un noble, le cimetière et les simples des clercs, les cuves des tanneurs, les rames des tisserands,
  les cabanes des pauvres au pied du mur, les vergers des faubourgs. `GOUTS` dit ce que chaque classe aime.
- **Les friches** (`Montagne/FrichesDeLaCite.cs`) occupent les parcelles libres en attendant une maison : un courtil,
  une chèvre, du linge, des ronces. Elles s'en vont dès que le monde bâtit ou promet la parcelle, et se retirent
  pendant qu'on choisit où bâtir : une parcelle libre se reconnaît toujours.
- **Les sentiers** (`Montagne/Sentiers.cs`) mènent de la porte d'un jardin, d'une cour ou d'un puits à la rue la plus
  proche. Ils usent l'herbe du sol, et les gens y marchent.

Pour ajouter une scène ou une friche, écrire sa fonction (`Atelier` pose les choses dans son cadre), la nommer dans
`GENRES` ou `USAGES`, et lui donner un poids chez les classes qui en veulent. Tout vient d'un tirage du site : la même
cité a toujours les mêmes.

## Peupler la cité

Les habitants ont leur dossier : [gens/](../gens/README.md).

## Faire rouler les charrettes

Le monde dit ce qui se porte : la farine du moulin et son grain, le bois et les planches des scieries, les fagots des fours,
le charbon et le fer des forges, la matière qu'un chantier attend (`Tournees`, dans `Montagne/CharroiDeLaCite.cs`). Huit
charrettes au plus viennent dans la journée ; moins quand la ville a faim, aucune sous un siège, et aucune la nuit.

| fichier de `Montagne/` | ce qu'il fait |
|---|---|
| `VoiesDesCharrettes.cs` | les mesures d'un attelage, par où il passe sans rien toucher, et ce que ses roues roulent |
| `LieuxDesCharrettes.cs` | où il s'arrête pour servir une porte sans barrer celle d'un autre |
| `CharroiDeLaCite.cs` | les tournées d'un jour, leur heure, et la journée du meneur |
| `EcartsDesPassants.cs` | comment un passant s'écarte, attend ou se hâte |
| `PromeneurDeMontagne.cs` | comment le joueur à pied lui laisse le passage |
| `MontageDesAttelages.cs` | la caisse, les roues et les charges posées sur la pente, et la longe, du mors à la main du meneur |
| `PasDuCheval.cs` | les os du cheval, son pas, et ce que chacun porte de sa peau |
| `AttelagesDeLaCite.cs` | ce que l'écran en montre |

Un attelage prend 2,2 m de large et n'avance que devant lui : une ruelle trop étroite, ou que les tas d'un chantier
prennent, reste servie à dos d'homme. Les cotes du cheval et de la caisse sont les mêmes dans `attelages.py` et dans
`Attelage` et `PasDuCheval` ; `CharrettesTests` le vérifie, et tient les règles : rien n'est touché, une roue ne glisse
pas, un sabot posé ne bouge plus.

## L'écran

La ville a l'écran de la carte (`Forge.Interface.EcranDuPays`) : le même bandeau, le même temps, les
mêmes alertes, et un second groupe d'icônes au rail pour les pages de la ville
(`Montagne/PagesDeLaVille.cs`). Ces pages s'écrivent d'après les dernières lectures servies et le choix du
joueur (`Montagne/EtatDeLaVille.cs`) ; `Montagne/PosteDeLaCite.cs` relit le service et tient la souris.
La langue de l'écran, ses mesures et ses icônes : [DA.md](../../../docs/interface/DA.md).

## Bâtir

Le joueur choisit à la souris une parcelle libre, une maison, le château ou les murs ; la page de ce qu'il
a choisi lit au service le devis et le refus, et dépose l'ordre. La ville relit `/cite` et rejoint ce que
le monde en dit (`Montagne/ChantiersDeLaCite.cs`). Unity ne décide d'aucun coût, d'aucune durée, d'aucune étape :
tout est dans [`jeu/data/cite.toml`](../../../jeu/data/cite.toml).

| étape servie | ce qu'on voit |
|---|---|
| fondations | des piquets et leur corde, la boue, les pierres livrées, le socle qui affleure |
| charpente | la vieille maison est à terre ; les poteaux, les pans de bois nus, les fermes |
| échafaudage | les perches et les planchers, devant la façade et côté cour |
| murs | le remplage des pans de bois, la pierre, les planches |
| toit | le chaume, les bardeaux ou l'ardoise, du bas vers le faîte |

Une maison en chantier est la maison finie, démontée en quatre maillages
(`CompositionDeMaison.Demonter`) que le shader découvre jusqu'à la hauteur servie. Un étage de
pierre se monte autour d'un portique de bois : aucune ferme ne flotte en attendant ses murs. Un
ouvrage du château ou des murs monte plein, dans l'échafaudage qui l'entoure, avec sa grue.
Les tas disent les kilos sur place ; le bois manque à la lisière d'où il vient. Une maison qu'on
aménage pour un métier reste debout : ses ouvriers travaillent autour d'elle.

Le chemin du joueur se rejoue à la souris, contre le vrai service. Trois sauts le finissent :
le monde avance sans que la ville le relise, et elle doit le rejoindre d'un coup.

```powershell
py -m atelier unity capture --scenario chambery-batir --sortie C:\temp\batir
```

## Gérer

Les pages Métiers, Grain et Consignes relisent `GET /cite/livre` chaque jour du monde : les bras de
chaque métier, les stocks, ce qui entre et sort en trente jours, ce qui manque et pourquoi.
`Montagne/MotsDuLivre.cs` en fait des lignes, dont la raison se lit en infobulle, et chaque ligne mène la
vue au lieu que le monde lui donne. Une consigne part par `POST /intention` ; la page ne la montre donnée
que quand le monde l'a prise. Ce qu'un atelier fera à un endroit vient du devis (`GET /cite/devis`).

```powershell
py -m atelier unity capture --scenario chambery-gerer --sortie C:\temp\gerer
```

## Le plan

L'eau, la foule, la fièvre, le feu et les chemins se jugent dans le monde, maison par maison
([`jeu/data/quartiers.toml`](../../../jeu/data/quartiers.toml)) ; Unity relit `GET /cite/quartiers` et les
montre.

- La page Plan : cinq vues. La ville pâlit comme une maquette et chaque maison prend la teinte de son mot ;
  la page les compte, et dit ce que ce plan promet en dix ans. Sur l'eau, une étiquette tient à chaque
  puits (`Montagne/ReperesDeLaVille.cs`), et s'écarte des panneaux et des autres étiquettes.
- Le feu qui prend et la fièvre qui part sont des alertes du monde (`GET /alertes`), en haut de l'écran comme
  sur la carte ; un clic y mène, un clic droit les range.
- La page d'une parcelle ou d'une maison dit, sous le devis, ce que l'endroit vaudrait une fois le chantier
  fini.
- `Montagne/FeuDansLaCite.cs` : la maison que le monde dit brûlée du jour flambe, s'effondre le lendemain,
  et sa ruine reste, grisonne et verdit jusqu'à ce qu'un chantier la déblaie. Quelle maison, et depuis
  quand : le monde le dit.
- `Montagne/PuitsDeLaCite.cs` : les puits creusés depuis 1400.

```powershell
py -m atelier unity capture --scenario chambery-plan --sortie C:\temp\plan
```

## Les saisons

Le décor suit la date du monde, relue au service (`Montagne/SaisonDeLaCite.cs`).
`Montagne/Saison.cs` dit l'état du décor à chaque jour de l'année : neige, feuilles,
blés, brume, lumière, fenêtres, fumées. Entre deux jours tout glisse, et les shaders
lisent ces nombres. L'hiver et l'automne ont chacun leur ciel ; le printemps et l'été
reprennent celui de l'automne, sur un décor reverdi.

| jours | ce qu'on voit |
|---|---|
| 1 à 52 | la neige, les glaçons, les fenêtres allumées |
| 78 | le redoux : des plaques de neige, de la boue |
| 105 à 172 | les feuilles, les blés verts, les fleurs des prés |
| 196 à 232 | les blés blonds, fauchés lanière par lanière ; les meules montent |
| 262 | les labours et les semailles |
| 288 à 302 | les hêtres roux, les feuilles au sol, la brume du matin |
| 342 | la première neige |

Un champ est fait de lanières : la carte des masques en porte le tirage, au-delà de 1,
là où elle dit ailleurs la distance à la rue. Un glaçon porte à chaque sommet sa
distance à l'égout : le shader le rentre quand la neige fond. Une feuille de vigne ou de
jardin porte l'usure `CADUQUE` (`details.py`) : elle jaunit et tombe avec celles des arbres.

## Entrer dans Chambéry

Depuis la carte, en prenant la Savoie, ou tout droit :

```powershell
py pc\jouer.py --cellule 10433 -- D:\Forge\builds\<nom>\Forge.exe
```

## Voir le kit entier

Une planche montre les mêmes cinq parcelles bâties pauvres, aisées puis riches,
les bâtiments communs, les clôtures, la forteresse à ses débuts et la citadelle :

```powershell
Forge.exe -forgeKit
```

## Voir la rue étalon

Quarante mètres de rue, dix maisons, une place et un puits fixent les matières,
la lumière et l'échelle du reste. Dans le jeu construit :

```powershell
Forge.exe -forgeRue                                   # y marcher ; T passe de l'hiver à l'automne
Forge.exe -forgeRue -forgeMesureMontagne C:\temp\rue   # huit photographies et leurs images par seconde
```

Le jeu construit a fait celles de [reference/](reference/) : c'est à elles que
la suite de la ville se compare.

Les licences des photographies et des modèles sont dans
[docs/NOTICE.md](../../../docs/NOTICE.md) : toutes sous CC0.
