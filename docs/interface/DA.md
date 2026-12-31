# Direction artistique de l’interface

Une interface de gestion **dense, rangée et sombre** : la carte au centre, les commandes en icônes sur les bords, et une infobulle pour chacune. Elle prend ses habitudes à Europa Universalis V et à Total War: Warhammer III (un bandeau, un rail, des onglets, des alertes en fanions) ; elle ne leur prend ni logo, ni signe, ni lettrage, ni fichier.

## Six principes

1. **La carte reste le sujet.** L’interface tient les bords. Au repos, elle laisse libre le milieu de l’écran ; ouvert, un volet prend moins du quart de la largeur, et la vue se recentre sur ce qui reste.
2. **Chaque chose a une place, et une seule.** Un joueur qui cherche ses hommes, sa date ou ses alertes les trouve toujours au même endroit, sur la carte comme en ville. Rien ne se recouvre.
3. **Une icône par commande, une infobulle par icône.** Une commande sans icône ou sans infobulle est refusée par le code (`BoutonIcone`, `EcranDuPays.CommandesMuettes`). Un libellé ne s’ajoute que pour une décision qui engage : « Commencer », « Déclarer la guerre ».
4. **L’écran n’explique pas le jeu.** Ni mode d’emploi, ni phrase de règle, ni conseil posé sur un panneau. L’infobulle dit ce que fait le geste, ce qu’il coûte, ce qu’il change, et ce qui l’empêche.
5. **Beaucoup, mais en lignes.** Une chose par ligne : son icône, son nom, sa valeur à droite, en chiffres alignés. Les lignes se rangent sous des titres de section, les sections sous des onglets.
6. **Rien de faux.** Tout nombre vient du monde, avec son unité. Une donnée absente s’écrit « — », jamais zéro ; un ordre dit s’il est reçu ou refusé, avec la raison servie.

## L’organisation de l’écran

Les mesures sont en points d’une toile de 1920 × 1080, qui s’étire avec l’écran ; le menu la grossit de 80 à 140 %.

| Pièce | Place | Ce qu’elle porte |
|---|---|---|
| Bandeau (`BandeauDuMonde`) | en haut, 44 de haut | l’écu et le nom du pays, puis le trésor, le grain, les hommes, les habitants, la concorde, le renom et les points, chacun avec sa tendance |
| Bloc du temps (`BlocDuTemps`) | en haut à droite, 536 × 80 | la date, la saison, le temps qu’il fait, la température ; la pause et les vitesses ; la frise de l’année, ses douze mois, le jour courant et les échéances |
| Alertes (`RangeeDAlertes`) | sous le bandeau, au milieu | un fanion par sorte de danger, de la plus grave à la moins grave, avec son compte ; dessous, quelques secondes, ce qui vient d’arriver |
| Rail (`Volet`) | bord gauche, 46 de large | une icône par page : pays, économie, terres, armées, diplomatie, chantiers, chronique, missions (F1 à F8) |
| Volet (`Volet`) | à côté du rail, 420 de large | la page ouverte, la province choisie ou un autre pays ; ses onglets sous son titre |
| Affaires en cours (`ListeDesAffaires`) | à droite, 278 de large | armées, sièges, chantiers et guerres en cours, une ligne chacun, leur avancement au pied |
| Armée choisie (`FicheDArmee`) | en bas au milieu, 560 de large | ses hommes, ses vivres, ses ordres, la route visée et ses jours |
| Modes et légende (`LegendeDeCarte`) | en bas à droite | les six modes de la carte, l’échelle du mode montré, l’entrée de la ville |
| Petite fenêtre (`FenetreAChoix`) | au centre, 460 de large | une décision du pays (un événement, une paix proposée, un allié qui appelle, une guerre qu’on lui déclare) ou un geste à confirmer ; une à la fois |
| Bataille (`FenetreDeBataille`) | au centre, 760 de large | une bataille qui attend le joueur : les deux camps face à face, leurs hommes par arme, le lieu, la saison et le sol ; mener, confier, se dérober ; puis son bilan |
| Plaque d’une armée (`PlaqueDArmee`) | sur la carte, au-dessus d’elle | les armes de son pays, le signe de ce qu’elle fait, ses hommes |

Sur la carte, la route d’une armée en marche garde la couleur de son pays ; celle que le joueur vise se trace à l’or, une pointe au bout, et sa terre s’éclaire. Une route se dit en jours : les km du monde sont freinés par le relief, et ne se lisent pas sur la carte.

**Sous la souris**, rien n’attend un clic pour se nommer. Sur la carte, la terre s’éclaircit et l’infobulle dit le lieu, son pays et l’armée qui s’y tient ; la terre gardée est cernée d’ivoire, car l’or y dit le liseré du Saint-Empire. En ville, la maison, le chantier ou l’ouvrage s’entoure d’un trait d’or bordé d’encre, lisible sur la neige comme sur le pavé, et se nomme quand la souris s’arrête. Le clic choisit ce qui est éclairé, jamais ce qui est caché derrière ; le clic droit envoie l’armée tenue là où l’on pointe.

**Une province** tient dans le volet sur une seule page, sans onglet, et sans défiler à 1920 × 1080 quand on y joue. En tête, une vue de son bourg prise dans la carte elle-même, à la saison du jour, avec ses armes et la maison qui la tient. Puis ses chiffres en une rangée d’icônes, ses lieux en petites cartes (ce qui y est bâti, son nom, ses habitants, sa réserve, les armes de son maître s’il est d’un autre pays), ses bâtiments en cases, une par place qu’elle a, son grain en deux barres, ce qui la modifie en petites icônes. La première place libre s’appelle « Bâtir » : ce qu’on peut y mettre prend alors le bas de la page, une ligne par bâtiment avec ce qu’il coûte, et les spécialités à part, avec le marché où elles iraient et ce qu’elles rapporteraient au trésor. Un lieu survolé ou choisi dans le volet s’entoure sur la carte, et l’inverse.

**Les missions** tiennent dans le volet en un seul arbre, à lire de haut en bas : une icône par mission, un trait vers celles qui la suivent, un petit rail qui dit où elle en est. Accomplie, elle est cernée d’or ; prête, un clic la prend ; fermée, elle s’éteint. Son infobulle dit chaque but avec sa mesure, puis ce qu’elle donne. Une mission prête se signale par un fanion de bonne nouvelle, jamais par une fenêtre.

**Un autre pays** s’ouvre dans le même volet, sous ses armes : ce qu’il pense du joueur et pourquoi, ce qu’on peut lui demander ou lui faire, ses forces, ses liens. Son nom y mène partout où il est écrit. **Une décision** dit d’une ligne ce qui se passe, combien de jours il reste, puis chaque réponse avec ce qu’elle change en icônes et en nombres ; aucune n’est choisie d’avance, et une réponse impossible reste là, éteinte, avec sa raison.

**En ville**, l’écran est le même : bandeau, temps, alertes, affaires et menu ne bougent pas, et une alerte de la carte se lit où elle se lisait. Le rail porte un second groupe de pages, celui de la ville (la ville, métiers, grain, consignes, plan, travaux ; 1 à 4, V et B). En bas à droite, à la place des modes de la carte (`BarreDeLaCite`) : la ville où l’on est, le retour à la carte, bâtir, le plan, descendre dans la rue. Une maison, une parcelle, un passant ou un ouvrage du château s’ouvre dans le même volet qu’une province. Ce qui se bâtit part d’une carte à icône, sans fenêtre de confirmation : le devis est sous les yeux.

**Sur le champ de bataille**, l’écran est à la bataille seule, et il tient les mêmes bords ([references/bataille/](references/bataille/)).

| Pièce | Place | Ce qu’elle porte |
|---|---|---|
| Forces (`BalanceDesForces`) | en haut au milieu, 700 de large | les deux pays et leurs armes, leurs hommes debout, leurs morts, la barre qui penche vers le plus fort, le temps qui reste avant la nuit |
| Temps (`TempsDeBataille`) | en haut à droite | la pause et quatre allures, le retour à la carte, le menu |
| Avis (`AvisDeBataille`) | en haut à gauche, quelques secondes | ce qui vient d’arriver, d’une ligne : en rouge ce qui coûte, en vert ce qui sert |
| Troupes (`CartesDesTroupes`) | en bas au milieu | une carte par troupe : son arme, ses hommes, son courage et ses traits en deux jauges, un petit signe pour ce qu’elle fait ; éteinte quand elle a quitté le champ |
| Ordres (`BarreDesOrdres`) | au-dessus des troupes | ce qu’on commande aux troupes choisies, et « Confier au capitaine », offert à tout moment |
| Fanion (`FanionsDeBataille`) | au-dessus de chaque troupe | la couleur de son pays, son arme, ses hommes ; il pâlit de près, où l’on voit les hommes eux-mêmes |
| Repères (`ReperesDeLaPlace`), dans un assaut | au-dessus des portes, des murs entamés, des brèches et de la grand-place | ce qu’il en reste, et si l’on y passe ; un clic y mène, un clic droit y envoie les troupes ; de près, ils s’effacent |
| Fin (`FinDeBataille`) | au centre, 520 de large | ce qui a décidé, et de chaque camp les debout, les morts, les blessés, les fuyards |

La main y est celle de la carte : le clic choisit, le clic droit envoie. Un ennemi visé s’attaque ; un trait tiré au clic droit range les troupes sur ce front, et l’herbe montre d’avance la place de chaque homme. Un ordre donné se trace à l’or jusqu’à ce qu’il soit suivi. Les hommes portent les couleurs et les armes de leur pays : on reconnaît son camp sans lire un seul mot.

**Devant une ville**, un mur et une porte se visent comme un ennemi : le défenseur les garnit, l’assaillant y dresse ses échelles ou y pousse son bélier. Le repère de l’ouvrage visé se dore, et l’herbe, le chemin de ronde ou le passage montrent où chaque homme se tiendra. Dans la ville assiégée, l’alerte mène derrière le camp de l’ennemi, d’où se voient ensemble ses tentes et les murs qu’il bat.

Échap ferme ce qui est devant, une chose à la fois, puis ouvre le menu. Rien ne s’ouvre de soi-même, sauf une décision que le joueur doit prendre et une bataille qui l’attend. L’une et l’autre arrêtent le temps et ne s’ouvrent seules qu’une fois, la plus pressée d’abord ; remises à plus tard, elles attendent parmi les alertes.

**Mesures.** Corps 14, petit 12, valeur 16, titre 18, grand titre 21, annonce 28, pour la feuille d’attente seule ; ligne de 24, icône de 20 dans une ligne et de 24 à 28 dans une commande, bouton de 34, marge de 10. Titres en Noto Serif, texte et chiffres en Noto Sans ([TYPOGRAPHIE.md](TYPOGRAPHIE.md)). Aucune lettre brisée.

**Une ligne trop longue** se coupe d’un « … » et se lit en entier dans son infobulle ; elle ne passe jamais sur sa voisine.

## Les matières

Pierre sombre, bois brûlé, métal patiné, laiton et cuivre, rouge profond, or vieilli. Elles naissent dans le dépôt, sans hasard ([MATIERES.md](MATIERES.md)) : un panneau a son ombre, un filet de laiton et une équerre à chaque coin ; un en-tête et un bandeau ont un filet dessous ; une commande a un filet et des coins abattus. L’or et le rouge restent rares : l’or dit ce qui est choisi, le rouge ce qui engage ou menace.

### Jetons

Un écran n’a ni couleur, ni police, ni matière à lui : il les reçoit du socle (`SocleInterface`, `MatieresCabinet`, `Pieces`). Seuils, vérifiés par le contrôle du socle : **4,5:1** pour tout texte, **3:1** pour un trait ou un signe qui porte un état.

Les fonds, du plus creux au plus en vue :

| Jeton | Hex | Rôle | Contraste mesuré |
|---|---|---|---|
| creux | `#141210` | Fond d’une jauge, d’une carte, d’un compte | `titre` dessus : 15,1:1 |
| panneau | `#25211C` | Fond d’un panneau | `papier` dessus : 11,9:1 |
| entete | `#3A3025` | En-tête d’un panneau | `titre` dessus : 10,4:1 |
| bouton | `#40382D` | Commande au repos | `titre` dessus : 9,3:1 |
| choisi | `#63502A` | Commande tenue, onglet ouvert | `titre` dessus : 6,3:1 |
| engagement | `#8B3128` | Commande qui engage | `titre` dessus : 6,6:1 |
| pierre | `#1C1B19` | Cadre de la carte | `papier` dessus : 12,8:1 |
| bois-brule | `#2B211B` | Tranche d’un feuillet de papier | `papier` dessus : 11,7:1 |
| metal | `#3E3B33` | Ferrures, commande inactive d’un feuillet | `papier` dessus : 8,3:1 |
| fond | `#211E1A` | Ombre des documents | |
| mer | `#384A4D` | La mer de la carte | |

Les traits :

| Jeton | Hex | Rôle | Contraste mesuré |
|---|---|---|---|
| trait | `#4A4235` | Séparateur muet, bord d’une jauge | |
| laiton | `#8D7848` | Filet d’un en-tête, d’un bandeau | sur `panneau` : 3,7:1 |
| or-clair | `#D2B062` | Bord de ce qui est choisi ou survolé | sur `bouton` : 5,6:1 |
| cuivre | `#A8683C` | Bord de l’infobulle ; jamais un texte | sur `creux` : 4,2:1 |
| or-vieilli | `#B49A61` | Liseré d’un ensemble de pays sur la carte | sur `pierre` : 6,3:1 |
| or | `#B49A61` | Éclat d’un pays conseillé sur la carte | |

Les écritures :

| Jeton | Hex | Rôle | Contraste mesuré |
|---|---|---|---|
| titre | `#F1E6CF` | Titres, valeurs qui comptent ; le tour de ce qui est choisi sur la carte | sur le liseré du Saint-Empire : 1,75:1 |
| papier | `#E8DDC9` | Texte courant ; papier des feuillets et de la carte | |
| section | `#D8BE82` | Titre d’une section | sur `panneau` : 8,8:1 |
| sourd | `#A99C86` | Ce qui accompagne : une unité, une date, une absence | sur `panneau` : 5,9:1 |
| mousse | `#9DBF8B` | Bon : une hausse voulue, un ordre reçu | sur `panneau` : 7,8:1 |
| braise | `#E58A6C` | Mauvais : une perte, un refus, un danger | sur `panneau` : 6,2:1 |
| ambre | `#DDAE52` | À surveiller | sur `panneau` : 7,8:1 |
| encre | `#302820` | Texte sur papier, trait de la carte | |
| secondaire | `#625548` | Légende sur papier | |
| accent | `#345261` | Liens sur papier | |
| alerte | `#8B342E` | Urgence sur papier | |
| accord | `#405444` | Confirmation sur papier | |
| sang | `#7A1E19` | Lieu en alerte sur la carte, cire d’un sceau | sur `papier` : 7,7:1 |
| vert-de-gris | `#5E8C7A` | Confirmation sur pierre | sur `pierre` : 4,5:1 |

Les saisons de la frise :

| Jeton | Hex | Rôle |
|---|---|---|
| hiver | `#6E8794` | Les mois d’hiver |
| printemps | `#7C9468` | Les mois de printemps |
| ete | `#C2A04C` | Les mois d’été |
| automne | `#A8683C` | Les mois d’automne |

Les couleurs des pays et des calques sont des données servies : le thème garde leur teinte et ne les remplace jamais par un jeton.

**Le pigment d’atlas** ([ATLAS.md](ATLAS.md)) : sur la carte, la couleur servie d’une maison garde sa teinte à moins de 15° près ; sa saturation passe à 38 %, sa valeur entre 0,53 et 0,61, puis 16 % de `papier` la patine. Une seule fonction le fait, `SocleInterface.Pigment`, et son test échoue si un pigment change de teinte.

## La carte

La carte prend celle de Crusader Kings III pour modèle, avec nos matières et sans rien d’elle (décision 79 de [VISION.md](../VISION.md)). De près, on voit la terre et ce qui y vit ; de loin, on lit les royaumes. Ses vues, avant et après, sont dans [references/carte-de-pres/](references/carte-de-pres/). Elle a trois hauteurs :

| Hauteur | Ce qu’on voit | Ce qui se lit |
|---|---|---|
| la terre, jusqu’à 88 km de demi-hauteur | le vrai relief, l’eau, les champs, les bois, chaque lieu bâti ; la couleur du pays tient en bande le long de sa frontière | les noms des lieux |
| les pays, dès 112 km | une feuille de papier : lavis à la couleur du pays, montagnes, bois et villages à la plume, villes en miniature | les noms courbes des pays, leurs armes sur la capitale |
| les royaumes, au-delà de 800 km | la même feuille, une seule teinte par suzerain et ses vassaux, la mer ornée | les seuls souverains |

- **On passe de la terre au papier d’un seul geste** : la molette glisse, et ne laisse jamais la vue entre les deux.
- **Le relief est le vrai.** Il se dresse deux fois et demie plus haut qu’il n’est large, et s’aplatit de loin. De près, la vue se penche pour qu’une montagne se lise debout ; de loin, elle regarde d’aplomb, le nord en haut.
- **Une seule lumière**, toujours du même côté : de l’ouest, un peu du sud. Un versant est au soleil ou à l’ombre, jamais cerné d’un trait.
- **L’eau est dans le sol.** Un fleuve descend au fond de sa vallée, aussi large que son eau, et rejoint un autre cours, un lac ou la mer : jamais un trait posé par-dessus la carte.
- **De près, on voit la terre.** Les champs, les prés, les bois, la lande, le marais et la roche y tiennent la part que le monde leur sert, et chaque arbre a l’essence de son climat.
- **Chaque lieu est bâti à sa place** : autant de maisons que le monde lui en sert, autour de son église ou de sa mosquée, avec ses rues, ses murs et son château s’il en a. On bâtit selon son ciel : pans de bois, toits bas du Midi, planches du Nord, terrasses des pays secs. Un siège, un chantier, un incendie se voient sur place.
- **Un bourg reste un bourg.** Plus la vue monte, moins il montre de maisons, mais chacune est plus grosse : on n’y voit jamais une poussière de toits. Son nom s’écrit dessous ; un lieu que le monde ne nomme pas n’en a pas.
- **La saison se voit** d’après le jour et la température servis : la neige descend des hauteurs, les blés dorent, les feuillages roussissent, les branches se dénudent.
- **Le papier est à l’encre.** Un dessin a un trait franc et un lavis d’ombre, jamais un aplat gris ; il laisse la place aux noms et aux villes. Un trait sombre posé sur le papier est opaque : à demi transparent, il devient gris.
- **Ce que le joueur choisit passe par-dessus le dessin.** Le contour de la terre choisie, le cercle d’un lieu, la bande du pays désigné et la clarté du survol couvrent les montagnes et les bois de la feuille ; une frontière s’y devine, sans les rayer.
- **Rien n’y est un signe abstrait.** Une ville est une ville en miniature, dessinée à la façon de son pays ; une armée est faite de soldats qui marchent, campent ou assiègent, sous la bannière de leur pays. Ce qu’une province a de particulier se dessine au pied de son bourg, à l’est de la ville : sa vigne, ses fromages, ses moutons, son sel, sa mine ou ses draps, puis sa forteresse. Le dessin s’efface plutôt que de couvrir un nom ou une ville.
- **Les cinq autres modes** (relief, population, vivres, commerce, guerres) posent leur teinte sur la même terre et le même papier. Le mode du commerce y trace les routes des marchands, d’autant plus larges qu’elles portent plus, à l’or quand elles passent chez le joueur, et une tente là où se tient une foire ; les noms s’écrivent par-dessus.
- **Avant la carte, une feuille.** Le temps que la carte se lise, l’écran montre une feuille de parchemin, ses rhumbs, une rose des vents qui cherche le nord et une ligne qui dit ce qu’on attend, jamais un fond nu ; elle s’efface quand la terre est coloriée. Au retour de la ville, la carte se rouvre là où le joueur l’avait laissée.

**Les émaux des écus** (`MatieresCabinet.Email`) sont les mêmes partout où un écu se montre : or `#D9AE4A`, argent `#E6DFD0`, gueules `#96281F`, azur `#2F5486`, sable `#26221F`, sinople `#3D6B40`, pourpre `#6E3557` ; le cerne est `#0D0B09`. Un pays dont les armes ne sont pas connues porte un écu uni, à sa couleur : on n’en invente pas.

## Les états

| État | Matière | Ce qui le dit sans couleur |
|---|---|---|
| repos | `bouton`, filet mat | — |
| survol | plus clair, filet `or-clair` | l’infobulle |
| pressé | plus sombre | — |
| choisi | `choisi`, filet d’or double | la page ou le mode ouvert porte son nom en titre |
| foyer du clavier | cerne `titre` autour de la commande | le cerne, visible au clavier seulement |
| inactif | éteint, icône pâlie | la raison, dans l’infobulle |
| engage | `engagement` | la petite fenêtre qui le confirme |
| alerte | un fanion : danger en rouge, à surveiller en ambre, information en gris, bonne nouvelle en vert | la forme du fanion, son icône et son compte ; il ne clignote pas |

## L’infobulle

Un petit feuillet sombre au filet de cuivre, qui se pose près de la souris et jamais sur ce qu’il décrit : un titre, une phrase courte s’il en faut une, puis des lignes « libellé : valeur », la raison d’un refus, et la touche. Elle reste entière dans l’écran, se tait hors du survol, et ne porte aucun nombre que le monde n’ait servi.

## Les icônes

Dessinées pour le jeu, une par idée : une silhouette pleine, éclairée d’en haut à gauche, reconnaissable à 20 points, sur fond transparent. Elles vivent dans `3d/unity/Assets/Interface/Resources/Forge/Icones/` et sont inscrites au manifeste (`assets/manifeste.json`). La même icône dit partout la même chose : le sac est le grain, au bandeau comme dans une province.

## Interdits

Tableur à cellules vides, fenêtres génériques empilées, mode d’emploi à l’écran, néon, dorure partout, texture sous un petit texte, couleur seule pour distinguer un état, portrait fictif présenté comme historique, nombre remplacé par zéro quand la donnée manque. Crânes, aigles bicéphales, comètes, marteaux ou épées en emblème, lettrages qui imitent le logo d’une licence ; pointes, chaînes et rivets autour de chaque commande ; noir pur ; rouge à tout faire ; sang, flammes ou fumées animées ; tout fichier, police ou motif d’une licence tierce.

## Juger un écran

- **La galerie** (`GalerieDuCabinet.Photographier`) photographie les pièces et les volets sur un fond de carte, sans service : elle montre une matière, un état, un texte trop long.
- **La relecture** (`RelectureDuMonde.Relire`) relit et dessine ce qu’un monde qui a vécu répond, jour après jour, et compte ce qui n’y tient pas : une réponse que l’écran refuse, un texte coupé, une raison tue au joueur. Ses réponses viennent de `jeu/joueur_au_hasard.py --reponses`, un joueur qui fait au hasard ce que les pages offrent. Une page neuve passe par là avant d’être livrée : les réponses figées des tests ne disent que ce qu’on y a mis.
- **Le build joué** a le dernier mot : un texte y est un peu plus large que sur une capture, et un clic y répond ou non.

## Références du corpus

Les 108 PNG de `docs/direction-artistique/` sont lus dans les douze planches réduites ci-dessous. Concepts de niveau 2, sans valeur de source historique ni de capture du jeu. Ceux qui servent le plus à l’interface : `06_production/forge_1450.png` (un seul foyer chaud dans la pierre et le fer), `08_institutions/justice_1420.png` (le rouge du pouvoir, les bannières), `08_institutions/traite_1700.png` (les sceaux d’un engagement), `07_transports/grenier_1500.png` (le bois sombre), `05_chateaux/chateau_1450.png` et `10_batailles/siege_1450.png` (la masse de pierre, la gravité sans ornement).

## Lecture image par image

Les noms sont relatifs à `docs/direction-artistique/`. Chaque catégorie renvoie à sa planche conservée dans `references/`. Aucune image n’est une maquette d’interface. Les notes portent sur matière, palette, cadrage, densité, hiérarchie ou ornements visibles ; elles ne prétendent pas authentifier l’époque.

| Image | Ce qui frappe et ce qu’on en retient |
|---|---|
| [01_scenes](references/01_scenes.jpg) / chantier_route_1750.png | Pierre claire, travail au premier plan, pont en diagonale : le chemin explique le territoire. |
| 01_scenes/etat_industriel_1900.png | Panorama dense, cuivre du couchant, fleuve conducteur : garder des axes de lecture malgré la complexité. |
| 01_scenes/hiver_disette_1690.png | Bois sombre, neige froide derrière les visages, ration au centre : l’urgence reste humaine. |
| 01_scenes/marche_1520.png | Étoffes rouges, étals proches, arcades et profondeur : richesse matérielle sans cadre surchargé. |
| 01_scenes/moisson_1450.png | Or des gerbes, gestes proches, château éloigné : la richesse vient du travail visible. |
| 01_scenes/oasis_1400.png | Terre ocre, palmes et eau, marché étagé : identité du Zab sans décor occidental. |
| 01_scenes/quartier_industriel_1840.png | Brique sombre, pavés humides, silhouettes au premier plan : densité grave, lumière parcimonieuse. |
| 01_scenes/seigneurie_1400.png | Vallée ouverte, rivière et château hiérarchisés : modèle de respiration pour la carte. |
| 01_scenes/ville_portuaire_1600.png | Bleu du port, terrasses ocre, quai très actif : relier l’économie à ses accès. |
| [02_territoires](references/02_territoires.jpg) / bassin_houiller_1880.png | Terrils noirs, champs verts, rail diagonal : plusieurs usages du sol restent discernables. |
| 02_territoires/bocage_1400.png | Haies, chemin boueux, ciel ample : frontières discrètes, territoire continu. |
| 02_territoires/crue_1780.png | Eau grise et charrette proche : montrer l’obstacle par son effet sur un trajet. |
| 02_territoires/foret_nordique_1500.png | Troncs verticaux, lac froid, bois coupé : la ressource garde une origine visible. |
| 02_territoires/littoral_1650.png | Eau turquoise, pierre pâle, crique en retrait : accents frais localisés. |
| 02_territoires/marais_1500.png | Roseaux sourds, eau calme, pêcheur isolé : lecture par silhouette, peu d’ornement. |
| 02_territoires/oliveraie_1550.png | Murs et terrasses, verts gris, paniers : relier récolte et passage. |
| 02_territoires/steppe_1600.png | Grand ciel d’orage, herbes dorées, convoi diagonal : ampleur et vulnérabilité du déplacement. |
| 02_territoires/vallee_alpine_1450.png | Roches froides, pont étroit, pente forte : le relief rend les passages évidents. |
| [03_personnages](references/03_personnages.jpg) / agronome_1760.png | Portrait entier, épi tenu, rouge discret sur bleu : une fonction par un geste. |
| 03_personnages/artisane_1500.png | Lin clair, tissu bleu, regard latéral : présence quotidienne, texture sans apparat. |
| 03_personnages/diplomate_1650.png | Noir, col clair, lettre et carte en retrait : visage d’abord, fonction ensuite. |
| 03_personnages/ingenieur_1870.png | Costume sombre, plan roulé, pont derrière : portrait contextualisé sans texte ajouté. |
| 03_personnages/institutrice_1900.png | Noir et blanc, livre, lumière de fenêtre : silhouette calme, lecture verticale. |
| 03_personnages/intendant_1420.png | Laine brune, bâton, sacs : l’autorité s’ancre dans les réserves. |
| 03_personnages/marchand_1550.png | Bleu, lin, balance et produits : identité régionale et activité visibles ensemble. |
| 03_personnages/ouvriere_1840.png | Visage fatigué, châle rouge éteint, machines : gravité sans portrait héroïque. |
| 03_personnages/seigneuresse_1400.png | Velours rouge, voile clair, fenêtre : modèle du portrait de maison, or limité. |
| [04_habitations](references/04_habitations.jpg) / chaumiere_1400.png | Chaume, bois irrégulier, potager proche : matière simple, seuil habité. |
| 04_habitations/corons_1850.png | Brique répétée, rue humide, pompe centrale : rythme collectif lisible. |
| 04_habitations/immeuble_1750.png | Enduit clair, volets, rue commerçante : niveaux de lecture du seuil à la façade. |
| 04_habitations/immeuble_bourgeois_1880_v2.png | Pierre sculptée, vitrines et rouge ponctuel : richesse concentrée aux accès. |
| 04_habitations/maison_marchand_1550.png | Pignon de brique, colombage et ballots : fonction économique dans la silhouette. |
| 04_habitations/maison_nordique_1450.png | Rondins, toit végétal, lac froid : autre vocabulaire matériel, même lisibilité. |
| 04_habitations/maison_oasis_1400.png | Pisé mat, ouverture ombragée, jarres : modèle des surfaces chaudes du Zab. |
| 04_habitations/maison_ottomane_1650.png | Étage de bois en saillie, mur clair, végétation : contraste structure/remplissage. |
| 04_habitations/quartier_mixte_1900.png | Tramway, brique et colombage mêlés : l’ancien demeure dans le monde qui change. |
| [05_chateaux](references/05_chateaux.jpg) / chateau_1450.png | Masse de pierre dominant la vallée : pouvoir identifiable sans embellir chaque bord. |
| 05_chateaux/citadelle_ottomane_1550.png | Tours claires, mer bleue, artillerie proche : défense liée au passage maritime. |
| 05_chateaux/fort_1890.png | Ouvrage bas, fossé profond, herbe : la fonction prime la hauteur spectaculaire. |
| 05_chateaux/fort_bastionne_1650.png | Étoile vue de haut, terre et pierre : géométrie explicative à l’échelle stratégique. |
| 05_chateaux/fort_cotier_1850.png | Roche, embrasures, vagues : contrainte du site directement lisible. |
| 05_chateaux/kasbah_1450.png | Tours ocre, relief et palmeraie : autorité par la masse, motifs contenus. |
| 05_chateaux/manoir_1400.png | Tour modeste, cour productive, ruisseau : départ d’une petite maison, pas d’un empire. |
| 05_chateaux/porte_urbaine_1500.png | Arche, herse, bannières verticales : un seuil clairement annoncé. |
| 05_chateaux/residence_1750.png | Façade claire, jardin ordonné, vieille tour : continuité plutôt que remplacement décoratif. |
| [06_production](references/06_production.jpg) / acierie_1880.png | Orange incandescent dans le métal gris : un seul foyer attire le regard. |
| 06_production/centrale_1900.png | Cuivre et acier, lumière haute, machines massives : précision matérielle sans néon. |
| 06_production/chantier_naval_1650.png | Coque de bois dominant les ouvriers : forme finale et effort deviennent compréhensibles. |
| 06_production/filature_1830.png | Machines répétées, fibre claire, fenêtres : densité ordonnée par les travées. |
| 06_production/forge_1450.png | Enclume, bras, petit feu : contraste chaud localisé, travail au centre. |
| 06_production/irrigation_1500.png | Eau en axe, outil et cultures : une infrastructure relie cause et résultat. |
| 06_production/manufacture_1750.png | Bois des métiers, laine et tissus rouges : stocks et transformation cohabitent. |
| 06_production/mine_1550.png | Entrée noire, bois brut, paniers : chaîne de travail lisible depuis la source. |
| 06_production/moulin_1400.png | Roue sombre, eau, sacs et charrette : miniature naturelle d’un flux physique. |
| [07_transports](references/07_transports.jpg) / canal_1830_v2.png | Porte d’écluse proche, chargement sombre : capacité et passage matérialisés. |
| 07_transports/caravane_1450.png | Contre-jour cuivre, ballots, file de bêtes : rythme du trajet sans flèches envahissantes. |
| 07_transports/charrette_1400.png | Bœufs et sacs au premier plan : transport lourd, tangible et lent. |
| 07_transports/grenier_1500.png | Bois mat, grain doré, lumière de porte : référence centrale du dossier économique. |
| 07_transports/peniche_1600.png | Halage, berge et bateau chargé : l’effort de déplacement reste visible. |
| 07_transports/port_1700.png | Grue, tonneaux et cordes, cadrage dense : fonction repérable par les outils. |
| 07_transports/relais_1780_v2.png | Cour, chevaux relayés, voiture : réseau raconté par une halte. |
| 07_transports/train_1870.png | Longue horizontale noire, pont métallique : infrastructure comme ligne directrice. |
| 07_transports/vapeur_1900.png | Coque sombre et quai chargé : conserver l’échelle humaine dans les grands transports. |
| [08_institutions](references/08_institutions.jpg) / assemblee_1790.png | Gradins courbes, lumière haute, rouge sourd : hiérarchie du regard vers la parole. |
| 08_institutions/cloitre_1500.png | Pierre chaude, livres, jardin calme : lecture intime et respiration. |
| 08_institutions/conseil_1500.png | Table commune, étoffes et coffrets : référence des dossiers de gouvernement. |
| 08_institutions/dispensaire_1860.png | Linge clair, bois, geste précis : gravité des conséquences humaines. |
| 08_institutions/ecole_1900.png | Pupitres rangés, lumière latérale : lisibilité par rythme et espace libre. |
| 08_institutions/imprimerie_1600.png | Papier crème et presse noire : référence de l’encre et des documents mats. |
| 08_institutions/justice_1420.png | Estrade, rouge et bannières : pouvoir situé, audience peuplée. |
| 08_institutions/mosquee_1550.png | Pierre claire, cour ombragée, fontaine : dignité lumineuse sans code occidental imposé. |
| 08_institutions/traite_1700.png | Table, documents et sceaux rouges : engagement matérialisé, ornements en périphérie. |
| [09_armees](references/09_armees.jpg) / artillerie_1870.png | Canon en diagonale, fumée claire : action et équipe avant spectacle. |
| 09_armees/cavalier_1500.png | Silhouette isolée, rouge et cuir : unité identifiable sans halo artificiel. |
| 09_armees/convoi_1810.png | Chariots dans l’eau, tonneaux et fatigue : l’armée dépend de son ravitaillement. |
| 09_armees/homme_armes_1450.png | Acier brillant, posture entière, cour habitée : individu militaire dans un lieu civil. |
| 09_armees/infanterie_1750.png | Bleu et blanc, rang de fusils : rythme collectif et officier distinct. |
| 09_armees/infanterie_1900.png | Bleus sombres, jumelles, pierre : regard sur le terrain, commandes discrètes. |
| 09_armees/levee_1400.png | Équipements hétérogènes, cuir et laine : hommes prélevés dans une population concrète. |
| 09_armees/mousquetaires_1650.png | Préparation proche, fumée et bois : gestes différenciés, rouge mesuré. |
| 09_armees/piquiers_1550.png | Verticales répétées, rouge et acier : bannière et silhouette pour identifier. |
| [10_batailles](references/10_batailles.jpg) / bataille_1650.png | Panorama de formations, camp proche : terrain continu derrière l’action. |
| 10_batailles/escarmouche_1550.png | Talus et feuillage encadrent les tireurs : couverture et ligne de vue lisibles. |
| 10_batailles/garde_pont_1420.png | Pont oblique, pieux, eau sombre : enjeu spatial unique et clair. |
| 10_batailles/hopital_1850_v2.png | Toile, couvertures, lumière de grange : pertes racontées par leurs conséquences. |
| 10_batailles/ligne_1810.png | Ligne en pente, fumée blanche : profondeur tactique malgré la densité. |
| 10_batailles/rail_mobilisation_1870.png | Wagons, rampes, chevaux : continuité logistique entre guerre et économie. |
| 10_batailles/retour_1900.png | Étreinte au seuil, champs derrière : le retour appartient au même monde. |
| 10_batailles/siege_1450.png | Camp chargé devant château fumant : distinguer préparation, terrain et objectif. |
| 10_batailles/siege_bastion_1700.png | Tranchées et paniers en diagonale : le siège transforme un lieu réel. |
| [11_blasons](references/11_blasons.jpg) / bois_clair_1450.png | Arbre blanc sur vert, bord de métal usé : silhouette végétale nette. |
| 11_blasons/col_des_vents_1600.png | Pont bleu et étoile rouge sur crème : deux signes hiérarchisés. |
| 11_blasons/cuivre_1650.png | Marteaux d’or sur vert sombre : outils simples, contraste matériel. |
| 11_blasons/palmeraie_1600.png | Médaillon bleu et or, palmier : format distinct ; marque fictive, pas preuve historique. |
| 11_blasons/port_ambre_1550.png | Ancre claire, rouge, étoile d’or : lecture verticale, fond franc. |
| 11_blasons/roche_haute_1450.png | Sommets blancs sur rouge : motif géométrique massif et reconnaissable. |
| 11_blasons/trois_epis_1500.png | Épis d’or sur bleu : répétition calme, finesse à simplifier aux petites tailles. |
| 11_blasons/union_forges_1880.png | Engrenage argenté, gerbe d’or, rouge : vocabulaire industriel hors du premier siècle. |
| 11_blasons/val_rive_1450.png | Roue d’or et rivière blanche sur bleu : deux niveaux, espace négatif généreux. |
| [12_drapeaux](references/12_drapeaux.jpg) / bois_clair_1450.png | Bannière verte en pointe, arbre clair : même identité, support textile. |
| 12_drapeaux/col_des_vents_1600.png | Tissu crème horizontal, pont bleu : plis doux sans perdre le motif. |
| 12_drapeaux/cuivre_1650.png | Vert sombre, marteaux dorés, large champ : signes lisibles à distance. |
| 12_drapeaux/palmeraie_1600.png | Bleu, palmier et vagues : le motif sort du médaillon sans changer d’identité. |
| 12_drapeaux/port_ambre_1550.png | Rouge vif, ancre blanche, plis : accent réservé à l’identité, pas aux alertes. |
| 12_drapeaux/roche_haute_1450.png | Bannière découpée, montagne blanche : contour distinct de l’écu. |
| 12_drapeaux/trois_epis_1500.png | Bleu profond, trois épis espacés : composition stable sur tissu mouvant. |
| 12_drapeaux/union_forges_1880.png | Rouge, cercle denté, gerbe : symbole tardif à exclure des maisons de 1400. |
| 12_drapeaux/val_rive_1450.png | Bannière bleue verticale, onde claire : vocabulaire cohérent entre les supports. |
