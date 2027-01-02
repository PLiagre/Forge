# Vision — ce que Forge doit devenir

> Ce fichier dit **qui joue, à quoi, dans quel monde, et selon quels
> principes**. Il prime sur tout autre document en cas de conflit, et il est
> fait pour être corrigé : changer une phrase ici déplace les fonctionnalités de
> [CAP.md](../CAP.md), qui dit dans quel ordre on construit. Comment le monde
> fonctionne aujourd'hui, formule par formule :
> [jeu/sim/MODELE.md](../jeu/sim/MODELE.md).
>
> Les décisions du propriétaire sont numérotées en fin de fichier, par date.
> Les plus récentes priment sur celles qu'elles contredisent.

## En un paragraphe

On joue **une dynastie réelle de 1400**, de génération en génération, jusqu'en
1900. On partage son temps à égalité entre **la carte**, où l'on mène son pays
à la manière d'Europa Universalis IV, et **ses villes**, qu'on trace et qu'on
bâtit à la main à la manière de Manor Lords. Quand la guerre vient, on mène
soi-même **ses batailles en 3D**, à la manière de Total War, et l'ennemi
attaque les murs qu'on a dressés. La famille est faite de personnes, comme
dans Crusader Kings : des visages, des traits, des amours, des rivaux, des
enfants à élever et à marier, une succession qui peut tout défaire. Tout se
passe dans **un seul monde simulé**, qui tourne sans le joueur : chaque kilo
et chaque pièce ont une origine, chaque soldat est un habitant, et l'IA a
exactement les gestes du joueur. L'histoire allume ses étincelles à leur date
— l'imprimerie, la Réforme, les Grandes Découvertes, la vapeur —, mais qui en
profite, qui a faim et qui règne se décide dans le monde. On perd quand la
dynastie n'a plus de terre.

## Ce qu'on vient y chercher

Quatre plaisirs, et aucun n'est imposé (décision 68) :

- **conquérir** : sa couleur s'étend, on devient la puissance de sa région,
  puis de l'Europe ;
- **bâtir quelque chose de beau** : le bourg devient une cité, et on est fier
  de la regarder ;
- **survivre** : les famines, les sièges, les hivers et des voisins plus forts
  font de chaque année tenue une victoire ;
- **vivre une histoire** : des personnes, des retournements, qu'on raconte
  ensuite.

Une fonctionnalité vaut par ce qu'elle apporte à l'un des quatre. Les
meilleures en servent plusieurs : un rempart se dessine, se regarde, tient un
siège, et l'héritier y meurt.

## La première version : la Savoie complète

Un seul pays, mais tout y est (décision 74). C'est la première version qui se
joue une soirée entière :

- on prend la maison de Savoie en 1400 : un comte de seize ans, marié, sans
  enfant, entre la France, la Bourgogne et Milan ;
- on bâtit Chambéry, sous la neige comme à la moisson, et sa façon d'être
  tracée compte ;
- on mène le pays sur la carte, avec ses vrais voisins ;
- on remplit un trésor, on s'allie, on tient ses vassaux, et un arbre de
  missions propose où mener la maison (décisions 80 et 84) ;
- la famille naît, grandit, se marie, intrigue et meurt ;
- on fait une guerre qui a une raison, et qui finit par une paix ;
- on livre une bataille et un siège en 3D, devant ses propres murs ;
- on sauve, on quitte, on reprend le lendemain.

Le reste de l'Europe tourne autour, joué par l'IA. **On élargit ensuite** :
les autres villes de la Savoie, puis un autre pays, puis les siècles suivants.
Une idée qui ne sert pas la Savoie complète attend. La Savoie n'est complète
que si le propriétaire y a joué une soirée et veut recommencer : c'est lui qui
le dit.

## Ce qui n'existe nulle part ailleurs

Une carte, une ville et une bataille existent chacune dans un très bon jeu.
Aucun ne les fait tenir dans **un seul monde simulé** :

- le mur qu'on trace dans sa ville est celui que l'ennemi attaque ; le quartier
  brûlé pendant l'assaut est à rebâtir le lendemain ;
- l'homme qui tombe à la bataille a un foyer, et manque à la moisson ;
- le mariage d'une fille amène un allié, une dot, et peut-être un prétendant
  trente ans plus tard ;
- sous la carte, des gens : une famine vide une vallée parce que ses gens ont
  faim et partent ;
- sous les modificateurs, des kilos : un moulin à +10 % récolte vraiment 10 %
  de grain en plus, qui se transporte, se stocke et se mange ;
- la dette, la monnaie et les routes pèsent sur les prix du voisin, et
  inversement ;
- l'IA n'a aucun privilège : mêmes gestes, mêmes modificateurs, mêmes jauges,
  et le monde vit tout aussi bien quand personne ne joue.

| repère | ce qu'on lui prend | ce qu'on refuse |
|---|---|---|
| **Europa Universalis IV** — la carte | la carte plein écran, le temps continu avec pause et vitesses, la diplomatie, la guerre qui se conduit de lieu en lieu, le mode observateur ; les modificateurs et leur infobulle détaillée ; la stabilité, le prestige, la légitimité et les points de monarque, sous nos noms (Concorde, Renom, Droit, Plume, Sceau, Épée) ; les événements à choix ; les chiffres dans des fichiers de données | un modificateur qui crée un kilo ou une pièce ; des points tirés d'une note fixe plutôt que des personnes ; un événement qui impose une issue ; un bonus caché de l'IA |
| **Manor Lords** — la ville | tracer ses rues et voir les parcelles se découper, bâtir maison par maison, une ville dense qui vit à hauteur d'homme, les saisons | un geste de jeu qui n'existerait qu'en 3D ; l'obligation de tout bâtir à la main |
| **Crusader Kings** — la dynastie, et l'image de la carte | des personnes avec un visage et des traits, les mariages, les amours, les rivaux, les complots, l'éducation des enfants, la succession ; une carte qui montre la terre de près et les royaumes de loin | les mille petites actions sans portée, surtout en fin de partie |
| **Total War** — la bataille | mener ses troupes en 3D, le terrain, les charges, l'assaut d'une ville | une bataille calculée à part du monde ; la même bataille rejouée tour après tour |
| **Victoria** — l'économie | un prix né de l'offre et de la demande, des gens qui gagnent et achètent selon leur bourse, le bien trop cher qu'on remplace, des ateliers qui embauchent et ferment, l'investissement des particuliers, les douanes, le crédit et la faillite | un prix sans marchandise derrière ; une croissance donnée en pour cent ; dix ateliers à surveiller un par un |

## Le monde tourne seul

- **Il n'attend pas le joueur.** Dès le premier jour, chaque maison, chaque
  république et l'Église décident avec des raisons de monde — la faim de
  leurs gens, leur grenier, leurs chantiers, leurs voisins —, par les gestes
  du joueur. Le monde qu'on regarde est le même qu'on joue.
- **Le mode observateur.** On peut lancer la partie sans prendre de maison et
  laisser filer les années. C'est la preuve que le monde vit, et la meilleure
  façon de choisir où entrer.
- **Ce qui dit qu'il vit.** Un siècle sans joueur garde une Europe
  vraisemblable : les régions denses de 1400 restent denses, le désert reste
  vide, la population suit l'histoire dans les grandes lignes, aucune maison
  ne reste sans décider ; famines, chantiers, mariages et guerres arrivent par
  leurs causes. Ce n'est pas encore tenu : la soudure tient la première
  année, mais les grandes villes se vident ensuite, tant que l'arrière-pays
  ne les nourrit pas.
- **Le joueur entre dans ce monde-là.** Prendre une maison ne change aucune
  règle : seule change la main qui décide.

## Le joueur : une dynastie

- **Le départ.** N'importe quelle maison réelle de 1400 qui tient de la terre,
  du roi au petit seigneur, catholique, orthodoxe ou musulmane, choisie sur la
  carte. La Savoie est le premier départ conseillé, et le premier qui sera
  complet ; les six terres de départ la suivent, petites, pour vivre
  l'ascension depuis le bas. Les républiques et l'Église restent jouées par l'IA.
- **On joue une famille, et le pays qu'elle tient.** Le pays grandit, se
  divise ou se perd ; la famille est ce qui dure.
- **Des personnes.** Chaque membre de la dynastie a un visage, un âge, des
  traits, des compétences, une santé, des ambitions, et une opinion des
  autres. Il aime, jalouse, se fait des amis et des rivaux. Un cadet complote,
  un frère se révolte, un fils mal élevé gouverne mal. Tout cela a des causes
  dans le monde : un complot naît d'une ambition, d'une rancune et d'une
  occasion.
- **Leurs compétences font le pays.** Les points du pays viennent du
  souverain et de son conseil (« Les modificateurs et les jauges », plus bas) ;
  un bon capitaine tient mieux ses troupes ; un mauvais intendant laisse
  pourrir le grain.
- **Élever, marier, transmettre.** On choisit qui élève un enfant, avec qui on
  le marie et ce que coûte la dot, qui siège au conseil. À la mort du chef, on
  joue l'héritier que désigne la loi de succession (l'aîné, le partage entre
  les fils…). Un partage peut coûter des terres ; changer la loi est un geste
  de jeu.
- **En personne.** Le chef de la dynastie mène ses troupes et peut mourir à la
  bataille ; dans sa ville, on le croise dans ses rues.
- **Peu de gestes, tous lourds.** Les personnages sont une grande part du jeu
  sans devenir une liste de clics : un mariage, un tuteur, un pardon ou une
  arrestation engagent des années (principe 6).
- **La défaite** : la dynastie n'a plus de terre.
- **Le but.** Rien n'est imposé. Un **arbre de missions**, écrit à la main
  pour chaque pays et visible dès le premier jour, propose où le mener : du
  comté au duché pour la Savoie, puis les cols, l'Italie, une belle capitale
  (décision 84). Une mission dit ce qu'elle demande au monde et ce qu'elle
  donne ; l'accomplir s'écrit dans la chronique de la dynastie ; un score de
  dynastie (renom, terres, richesse, sur cinq siècles) permet de comparer deux
  parties. Qui veut jouer sans but le peut.

## Les trois piliers : la carte, la ville, la bataille

Trois façons de jouer **le même monde**. La carte et la ville se partagent le
temps du joueur à égalité (décision 66) ; la bataille en est le sommet
(décision 69). Chacune agit sur les deux autres, et c'est ce va-et-vient qui
fait le jeu : une ville nourrit une armée, une armée prend une terre, une terre
amène des bras et de la pierre à la ville.

### La carte

- On y mène le pays : les provinces et leurs lieux, les armées, les voisins,
  les flux. Le panneau du pays dit ce qu'il possède, ce qu'il récolte, ce
  qu'il doit et ce qui le menace.
- Tout geste de pays se fait depuis elle, et un bâtiment peut aussi s'y
  commander : le plan de la ville lui trouve sa parcelle.

### La ville

- **On la trace et on la bâtit.** Les rues, les parcelles, les murs, les
  maisons, le château. On la voit vivre : fumées, étals, passants, saisons. Ce
  qu'on y bâtit est une intention du monde, comme tout geste (principe 4).
- **Sa façon d'être tracée compte** (décision 73) :

  | ce que le plan change | comment |
  |---|---|
  | la défense | ses murs, ses portes, son château et ses rues sont le terrain du siège et de l'assaut |
  | l'économie | le marché, les ateliers, les greniers et les routes disent ce que la ville produit, garde et vend |
  | le rang de la dynastie | un palais, une cathédrale, une belle place attirent la cour, les alliances et les mariages |
  | la vie des gens | l'eau, le feu, la foule et la saleté : un mauvais plan amène l'épidémie, l'incendie et la révolte |

- **Toutes ses villes s'ouvrent** (décision 70). Une ville conquise, héritée
  ou reçue en dot se visite et se bâtit comme la première. Celle dont on ne
  s'occupe pas grandit seule, par ses habitants et sous les consignes du
  joueur : on bâtit parce qu'on en a envie, jamais parce qu'il le faut.
- **On passe vite de l'une à l'autre**, par la liste de ses villes ou depuis la
  carte. Une seule est dessinée à la fois ; les autres continuent de vivre dans
  la simulation.
- **Une très grande ville se montre à échelle réduite** (décision 71) : 2 000 à
  3 000 maisons au plus, où chacune compte pour plus de foyers. Paris garde la
  Seine, Notre-Dame, ses murs et ses 275 000 habitants ; ses chiffres restent
  vrais, et elle reste assez petite pour être bâtie à la main.
- **Son plan est une donnée du monde**, jamais d'Unity. Celui de Chambéry est
  dessiné à la main et donne l'exemple ; les autres naissent du relief, de
  l'eau, des routes et des habitants. Chaque région a sa façon de bâtir.

### La bataille

- **On la mène en 3D** : on range ses troupes, on tient un pont, on lance la
  charge, on voit une ligne céder. On peut aussi la confier à son capitaine ;
  elle se calcule alors de la même façon.
- **Le siège se joue dans la ville qu'on a bâtie** : ses murs, ses portes et
  ses rues sont le champ de bataille, en défense comme à l'assaut.
- **Elle se calcule dans le monde** (« La guerre », plus bas) : la 3D la
  montre et porte les ordres.

### Le temps

- **Une seule horloge.** Un tick est un jour. Sur la carte, le joueur met en
  pause ou choisit l'une des cinq vitesses ; la plus rapide est bornée par le budget du
  tick, 100 ms au plus avec l'IA. Les années y filent.
- **En ville, le temps ralentit** tout seul : un jour dure plusieurs secondes,
  et le monde continue.
- **Une bataille tient dans un jour** : ce jour finit quand elle finit.
- Hors de là, le monde ne s'arrête que quand le joueur le met en pause.
- **Une soirée traverse un règne** : vingt à trente ans en deux ou trois
  heures (décision 81). Les prix et les durées se règlent là-dessus : une dette
  se rembourse, une alliance mûrit et un héritier grandit dans la soirée.
- **Cinq siècles ne se jouent pas en une soirée** : une partie se sauve et se
  reprend.

### Le monde dit ce qui arrive

Un fil de nouvelles et des alertes — une famine, un grenier vide, un voisin qui
arme, un fils qui complote — mènent au lieu ou à la personne ; ce sont des
lectures du monde. Ce qui arrive pose aussi ses modificateurs, visibles dans
l'infobulle de chaque lieu touché. Et certaines causes du monde — une famine,
une révolte, une succession contestée, une querelle de famille — ouvrent un
**événement à choix** : deux ou trois réponses, chacune pose des modificateurs
ou dépense une jauge, aucune n'impose une issue ; l'IA y répond par le même
chemin (décision 41).

Le jeu n'arrête le joueur pour le faire trancher que **quatre à six fois par
an**, toutes causes comprises : une offre d'alliance, un vassal mécontent, une
dette, une affaire de famille (décision 82). Le reste passe en alertes qu'il
peut ignorer, et lui agit quand il veut.

## Les gestes du joueur

Le joueur ne clique pas sur chaque lieu : il décide pour sa maison, et le monde
fait le reste. Un geste coûte **ce que le monde porte** — du grain, des
pièces, des hommes, du temps, la fidélité de ses vassaux — et, selon le
geste, des points de ses jauges : la Plume pour administrer, le Sceau pour
traiter, l'Épée pour combattre, ou un peu de sa Concorde, de son Renom, de son
Droit. Ce qu'il bâtit, ce qu'il décrète et qui il nomme posent ensuite leurs
modificateurs.

| domaine | gestes |
|---|---|
| la ville | tracer une rue, une parcelle, un mur ; bâtir et améliorer une maison ; agrandir le château ; donner une consigne à une ville qu'on ne bâtit pas soi-même |
| la famille | marier, élever, nommer au conseil, pardonner, éloigner, arrêter ; changer la loi de succession |
| la terre et ses gens | fixer la part qu'on prend (l'impôt), ouvrir un grenier, poser un bâtiment dans une province, tracer une route |
| la guerre | revendiquer, lever, marcher, assiéger, livrer bataille, faire la paix |
| les voisins | envoyer un cadeau, s'allier, garantir un plus faible, appeler ses alliés ; avoir un homme dans une cour, se trouver un droit sur une terre, brouiller deux alliés, soutenir un vassal mécontent ou un prétendant |
| l'Empire et l'Église | demander un titre, se présenter à l'Empire ou soutenir un candidat, choisir son pape, faire pénitence, suivre un concile |
| la bataille | ranger ses troupes, les envoyer, charger, tirer, tenir, se replier |
| les jauges | dépenser la Plume, le Sceau ou l'Épée pour un geste ; répondre à un événement à choix |
| l'argent | régler l'impôt et les péages, frapper, emprunter, mettre en gage, dévaluer, acheter une terre |
| les marchandises | interdire la sortie d'un bien, le taxer, accorder un privilège, payer un grand ouvrage, signer ou rompre un traité de commerce, parier sur le commerce, les ateliers ou la terre |
| le gouvernement | inféoder, ménager ou presser un vassal, nommer des conseillers, accorder un privilège à un ordre, passer une loi, choisir une idée |
| les missions | choisir la branche qu'on poursuit, et recevoir ce qu'elle donne une fois tenue |

L'ordre dans lequel ils arrivent est celui de [CAP.md](../CAP.md). Chaque geste
existe aussi pour l'IA, par le même chemin, avec les mêmes modificateurs et les
mêmes jauges (principe 4).

## Les modificateurs et les jauges

Ce qui rend la simulation lisible et réglable, pour le joueur comme pour qui
écrit ses chiffres (décisions 34 à 38).

- **Un modificateur** a un nom, une source, une cible, une grandeur du moteur,
  une valeur et une durée : « Moulin de Saint-Denis : +10 % de grain récolté
  dans la province, tant que le moulin tient ». La **source** dit qui le pose :
  un bâtiment, une loi, une idée, un conseiller, un événement du monde
  (famine, guerre, révolte, épidémie) ou une jauge du pays ; un modificateur
  sans source n'existe pas. La **cible** est un pays, une province ou une
  cellule, ou un lieu. La **grandeur** est un taux que le moteur lit déjà : la
  récolte, le prélèvement, la natalité, la mortalité, les départs, le coût et
  la durée d'un chantier, la levée, le commerce. La **durée** est un nombre de
  jours, ou la vie de sa source.
- **Ils s'additionnent.** Les modificateurs d'une même grandeur qui touchent
  un lieu — le sien, ceux de sa cellule, de sa province et de son pays —
  s'ajoutent, dans un ordre fixé, et l'infobulle en donne le détail ligne par
  ligne, comme dans EU4 : « Récolte : +10 % moulin, −25 % famine ».
- **L'économie reste physique dessous.** Un modificateur change un taux ; il ne
  crée jamais un kilo ni une pièce hors du moteur. Le moulin à +10 % récolte
  10 % de grain en plus, qui entre au grenier, voyage en convoi et se mange ;
  rien ne s'ajoute à un stock sans passer par la récolte, le transport ou
  l'échange (principe 3).
- **Quatre jauges par pays, à notre façon.** La **Concorde** (de −3 à +3) dit
  si le pays tient ensemble ; le **Renom**, ce qu'on dit de lui ; le **Droit**,
  ce qui fonde son souverain ; trois réserves de points, la **Plume**
  (administrer), le **Sceau** (traiter) et l'**Épée** (combattre), se
  remplissent chaque mois des compétences du souverain et de son conseil — des
  personnes du monde, pas une note fixe. Les jauges bougent par des causes du
  monde (une famine fait baisser la Concorde, une victoire monte le Renom, une
  succession contestée entame le Droit) et par les gestes qui les dépensent ;
  chacune pose à son tour ses modificateurs (une Concorde basse fait partir
  plus de foyers).
- **Les chiffres vivent dans des fichiers de données**, sous `jeu/data/`,
  lisibles et modifiables sans toucher au code, comme les scripts d'EU4 :
  bâtiments, modificateurs, jauges, coûts. Le moteur et l'IA lisent les mêmes.
- **L'IA a les mêmes**, et rien de plus : aucun modificateur réservé, aucune
  jauge qui se remplisse plus vite pour elle.

## La terre

Sur la carte, tout tourne autour d'une question : **qui tient quel lieu**.

- **Le lieu** est l'unité de la terre. Une cellule du continent couvre
  environ 15 000 km² : elle se découpe en lieux (villages, bourgs, villes,
  avec leurs champs), et c'est le lieu qu'on possède, qu'on hérite, qu'on
  assiège. Un petit seigneur en tient quelques-uns ; un roi, des provinces
  entières. Le lieu a une identité dérivée de `cell_id` : ce n'est jamais une
  seconde clé spatiale.
- **La terre change de main** par la guerre et le siège, par l'héritage et le
  mariage, par l'achat, le gage et la dot, par la révolte et la sécession.
- **La pyramide évolue.** En 1400, on doit l'hommage à un suzerain et on peut
  avoir des vassaux. Au fil des siècles, certains rois centralisent, d'autres
  non : l'État moderne **émerge** de la pyramide, il n'est pas posé. La façon
  de tenir une terre change selon les cultures (le fief, le timar ottoman,
  l'iqta) ; c'est une donnée du monde, pas une exception du code.
- **Les républiques et l'Église** (Venise, Florence, Gênes, la Hanse, les
  évêques, les abbayes) tiennent de la terre sans être des dynasties. Ce sont
  des acteurs de l'IA, avec leurs propres règles (élection, oligarchie,
  succession d'Église). On ne les incarne pas.

## L'économie : des plans à long terme

- **Physique**, comme toujours : chaque kilo a une origine, un transport, un
  stockage, une destination.
- **La monnaie aussi.** L'argent et l'or s'extraient, se frappent,
  circulent, se thésaurisent et se prêtent ; un prince peut dévaluer. Les
  prix naissent lieu par lieu de l'offre et de la demande ; ils sont aussi le
  signal sur lequel l'IA décide.
- **Vingt marchandises** (décision 89), des champs, des bêtes, des bois, des
  mines, de la mer et des ateliers. Chaque province a un prix pour chacune ;
  les gens, les ateliers, la ville et les marchands achètent et vendent au
  même marché, et le prix y suit ce qu'on offre et ce qu'on demande.
- **Des gens qui gagnent et qui achètent.** Chacun a son revenu et son panier ;
  ce qui est trop cher se remplace ou manque, et un pays qui vit mal perd ses
  gens. Les ateliers embauchent, baissent leurs salaires ou ferment ; les
  bourgeois, les abbayes et les seigneurs en bâtissent avec leurs bénéfices.
- **Le joueur mène une politique**, pas des ateliers (décision 90) : il
  interdit, taxe, accorde un privilège, paie un grand ouvrage par province. Un
  voisin qui arrête son sel se sent jusque dans ses alpages, et l'infobulle dit
  pourquoi.
- **Ce qu'on veut y trouver** : de vrais choix de long terme. Parier sur le
  commerce, les ateliers ou la terre, pour des années, car les trois voies
  s'excluent (décision 94) ; s'endetter pour acheter une terre et rembourser
  pendant vingt ans ; payer une dévaluation en inflation ; reconstruire après
  une guerre. Une décision économique se sent sur des décennies.
- **Des crises rares, graves et annoncées** (décision 91), et une ruine dont on
  se relève en dix à vingt ans (décision 95).

## La guerre

- **Les soldats sont des habitants.** Ils quittent leur foyer, mangent en
  marchant, meurent ou reviennent ; leurs morts manquent ensuite aux champs.
- **Elle a une raison, et une fin.** Une revendication, une place perdue, une
  terre disputée, un héritage, une intrigue découverte, un prince excommunié ; puis
  une paix, avec ses termes.
- **On ne reste pas seul sans danger.** Les grands convoitent les petits ; un
  allié, un mariage ou un protecteur tient la menace à distance, et qui grandit
  trop vite ligue ses voisins contre lui (décision 83). Être de l'Empire n'en
  protège pas : la guerre entre ses membres est permise, et elle coûte.
- **Elle se conduit sur la carte.** Les armées marchent de lieu en lieu,
  mangent, se rencontrent. Le joueur choisit où marcher, quand livrer bataille
  et quand traiter.
- **Elle se tranche en 3D.** Deux armées qui se rencontrent se battent, et le
  joueur mène la sienne : le terrain est celui du lieu, les hommes sont ceux
  qu'il a levés, le chef est une personne de sa famille ou de son conseil.
- **Un seul moteur de bataille, dans `sim/`.** Il compte par troupes, par pas
  de quelques secondes, avec les hommes, leurs vivres, leur peur, leur chef et
  le terrain, et rend au monde ses morts, ses blessés et ses fuyards. Une
  bataille du joueur, une bataille confiée à son capitaine et une bataille
  entre deux maisons de l'IA passent par lui, avec les mêmes ordres. Unity
  montre chaque homme et porte les ordres du joueur ; il ne décide ni qui
  tombe, ni qui gagne. Il n'y a pas de second calcul à côté.
- **Ce qu'on voit à l'écran part de
  [Citadelle-Guerre](../3d/archives/citadelle-guerre/README.md)** : 10 000
  hommes animés, leurs formations, leurs tirs et leurs charges y tiennent déjà
  60 images par seconde.
- **Une bataille a un enjeu.** Elle est rare, et une grande bataille peut
  trancher une guerre et ouvrir une conquête. Le monde ne demande pas au
  joueur de rejouer la même dix fois.
- **Le siège affame, puis il donne l'assaut.** Les murs et le grenier décident
  du temps que la place tient ; l'assaillant pressé monte aux murs. Le siège
  de la ville qu'on a bâtie se joue dans ses rues.

## Le monde réel

| | |
|---|---|
| étendue | Europe et pourtour méditerranéen : d'Irlande à l'Anatolie, de Norvège à Alexandrie |
| maille | 596 cellules et 1 364 arêtes ; une cellule du continent couvre environ 15 000 km², et un tiers des cellules, des îles pour la plupart, n'ont aucun voisin terrestre |
| période | 1400 → 1900 ; un tick = un jour |
| carte | un fichier, `jeu/data/world-1400.json`, figé par version |

- **L'Europe réelle.** Au premier jour, le monde contient ce que l'histoire
  dit qu'il contient : les grandes maisons, les frontières, les villes, les
  populations de 1400. C'est vrai dans les grandes lignes : l'aridité, le Nil, les puissances, les grandes
  maisons et les villes de 1400 sont dans le monde, et le désert est vide.
  C'est vrai **au premier jour** ; que cela tienne quand le monde tourne seul
  reste à prouver.
- **Les rails de l'histoire.** L'histoire allume ses étincelles à leur date
  et à leur lieu : l'imprimerie à Mayence, les thèses de Luther, les voyages
  vers l'Amérique, les épidémies, la vapeur. Elle n'impose jamais une
  issue : si quelqu'un en a la force, Constantinople tient. Ce qu'une
  étincelle devient — où elle se diffuse, qui en profite — se décide dans le
  monde.
- **Le reste du monde** est hors carte aujourd'hui ; il sera jouable un jour.
  La carte est donc figée **par version** : le jour où elle s'étend, c'est
  une nouvelle carte, et `cell_id` reste la seule clé.

## Les principes

Ils ne se négocient pas. [AGENTS.md](../AGENTS.md) les donne en une ligne
chacun, dans le même ordre ; ici, leur raison.

1. **Une seule simulation.** Le monde entier tourne en permanence dans
   `jeu/sim/`. La carte, la ville, le tableau, la chronique ne sont que des
   façons de le regarder : ils n'ont aucune donnée à eux et ne décident
   jamais un nombre. Jamais deux bases, jamais une copie « pour
   l'affichage ». La bataille n'est pas une vue : c'est une couche de cette
   simulation, dans `sim/`, qui reçoit du monde ses hommes et son terrain,
   lui rend ses morts, ses blessés et ses fuyards, et ne garde rien pour
   elle ; la 3D la montre et porte les ordres du joueur.
2. **Des modificateurs partout, sur un monde qui reste physique.** Comme
   dans EU4, les bâtiments, les lois, les idées, les conseillers, les
   événements du monde et les jauges du pays posent des modificateurs : un
   nom, une source, une cible, une grandeur du moteur, une valeur, une durée.
   Ils s'additionnent dans un ordre fixé et l'infobulle en donne le détail.
   Un modificateur change un taux que le moteur lit ; il ne remplace jamais
   la cause qu'il nomme (une famine pose ses modificateurs, et ses gens ont
   toujours faim, cherchent et partent), et il ne crée jamais un kilo ni une
   pièce. Ses valeurs vivent dans les fichiers de données. Les personnages et
   l'IA décident sur le monde — la faim, le grenier, les voisins — et sur les
   modificateurs qu'ils y lisent. Test à chaque proposition : quelle source,
   quelle cible, quelle grandeur, et où va le kilo ? (Ce principe remplace,
   depuis le 6 novembre 2026, « le monde raisonne en monde », qui interdisait
   le « +20 % » : décision 34.)
3. **L'économie est physique.** Tout kilo et toute pièce ont une origine, un
   transport, un stockage, une destination. Rien ne se téléporte ; une
   rupture logistique produit seule ses conséquences. Un modificateur change
   un taux du moteur, jamais un stock : le grain qu'il ajoute se récolte
   (décision 35).
4. **L'IA a les outils du joueur.** Tout geste du joueur est une intention
   déposée dans le monde (dans `jeu/sim/`, ou dans la bataille pour un ordre
   de combat) ; l'IA dépose les mêmes, par le même chemin, avec les mêmes
   modificateurs et les mêmes jauges, sans bonus caché (décision 38).
   La 3D n'est que la façon humaine de formuler une intention : un geste de
   jeu qui n'existe qu'en 3D n'existe pas.
5. **Les rails posent un fait, jamais une issue.** Une étincelle historique
   arrive à sa date et à son lieu ; le monde décide de ce qu'elle devient.
6. **Chaque décision pèse.** Le nombre de gestes qu'on demande au joueur dans
   une année de jeu ne grandit pas avec son royaume : c'est leur portée qui
   grandit. Ce qui se répète se délègue (intendants, généraux, lois) ; ce qui
   reste au joueur change quelque chose de visible dans le monde. Un empereur
   ne clique pas plus qu'un seigneur : il fait d'autres gestes. Il en va de
   même de ses villes : il bâtit celles qu'il veut, les autres poussent seules
   sous ses consignes, et aucune ne se perd parce qu'il l'a laissée.
7. **Réel quand on sait, plausible sinon.**
   - Niveau 1, réel : ce que l'histoire dit clairement — côtes, relief,
     gisements, grandes maisons, frontières, villes, ordres de grandeur des
     populations. Obligatoire ; des sources publiques (atlas, encyclopédies)
     suffisent.
   - Niveau 2, plausible : ce que l'histoire ne dit pas — un petit seigneur
     sans source, le détail d'une ville, une constante de calibration. Généré
     vraisemblable ; une anomalie n'est pas un défaut.
   - Niveau 3 : pas simulé.

   Toute PR qui touche le monde dit son niveau.
8. **Une capacité n'existe que si sa preuve peut échouer.** Prouver le rouge
   d'abord ; un échantillon vide échoue. Un changement du monde met à jour
   les tests qu'il touche, dans la même PR, en disant pourquoi : un test juge
   le monde livré, jamais un « monde d'avant » gardé pour lui. Un test qui ne
   dit plus rien du monde livré se réécrit aussi strict, ou se retire en le
   disant. Les longues preuves (un an, dix ans) tournent la nuit et ne
   bloquent pas une fusion (décision 47).

## Les échelles

```
Monde → Royaume → Province → Cellule → Lieu → Quartier → Bâtiment → Foyer → Personne
```

Chaque niveau peut être simulé seul ; le moteur monte ou descend le détail
selon ce qu'on regarde, et **les agrégations sont conservatives** : cent
personnes agrégées puis désagrégées font cent personnes. La population se
compte par foyers ; les **personnages** — les dynasties, leurs cours, leurs
chefs de guerre — sont les seules personnes suivies une à une.

## La mesure du succès

Pas le nombre de fonctionnalités : l'envie de relancer la partie. D'abord une
soirée de Savoie dont on sort en voulant recommencer. Ensuite, les moments
qu'on veut vivre :

- voir le bourg de ses débuts devenir une cité, et s'arrêter pour la regarder ;
- défendre sur ses propres murs la ville qu'on a mis trente ans à bâtir ;
- une grande bataille qui tranche une guerre et ouvre une conquête ;
- un héritier qu'on aimait et qui meurt, un cadet qu'on avait négligé et qui
  prend sa place ;
- prendre un petit pays et le voir devenir grand — ou disparaître — par ses
  propres décisions ;
- un plan économique sur des décennies — inflation, dette à rembourser,
  commerce ou industrie — qui fait la fortune de la dynastie, ou sa ruine ;
- une famine qui vide une vallée, une route qui enrichit un col, une guerre
  qui dépeuple un comté et fait monter les salaires ailleurs ;
- laisser tourner le monde un siècle sans joueur, et y lire une histoire
  plausible qui n'était écrite nulle part.

Et ce qu'on ne veut jamais vivre : **une fin de partie répétitive**, faite de
mille petites actions sans portée, de dix villes à entretenir par devoir, ou de
la même bataille rejouée tour après tour.

## Ce qui reste à trancher

| question | ce qu'on sait déjà |
|---|---|
| la ville au fil des siècles | cinq siècles changent les maisons, les murs et les métiers ; la Savoie complète montre 1400 ; quand et comment une ville change d'époque reste à écrire |
| les visages | des portraits propres à chaque personne, libres de droits, rien à acheter ; leur façon (peints, modelés, composés) se choisit avec le premier écran de la famille |
| ce que l'ennemi peut détruire dans la ville | un mur, une porte et des maisons, au moins ; la destruction pierre à pierre de Citadelle-Guerre n'est pas prouvée |
| les styles de bâtiments | la montagne (Chambéry) d'abord ; le désert (Biskra) existe et attend ; les suivants avec le pays suivant |
| la machine de référence (« un PC de jeu courant ») | Citadelle-Guerre et Chambéry se mesurent sur un i7-13700K et une RTX 3070 Ti, en 1920 × 1080 |
| les batailles navales | la Méditerranée, la Manche et la Baltique en appellent ; rien n'est décidé |
| la religion et la technique | les rails en allument les étincelles ; leur diffusion reste à écrire |
| combien de lieux dans une cellule | un lieu pour 1 000 km² aujourd'hui (6 619 lieux) ; à revoir contre le budget du tick |
| la capitale peut-elle changer de ville | rien n'est décidé ; toutes ses villes s'ouvrent, elle n'est plus la seule à compter |
| un vassal joué peut-il refuser l'hommage dès le départ | tous ceux qui tiennent de la terre sont jouables, vassaux compris (décision 26) |
| quels événements à choix, et lesquels d'abord | ils naissent d'une cause du monde et posent des modificateurs ou dépensent une jauge (décision 41) ; seule la famine en ouvre un aujourd'hui ; ceux de la famille viennent avec elle |
| les valeurs des modificateurs et des bâtiments | niveau 2, dans `jeu/data/` ; un réel sourcé (un moulin de 1400, ce qu'il rendait) les remplace quand on le sait |
| les idées et les lois | des sources de modificateurs (décision 34) ; leur liste et leur prix s'écrivent avec les vassaux, les ordres et le conseil (décision 80) |
| les missions des autres pays | celles de la Savoie s'écrivent à la main (décision 84) ; ce qui guide un autre pays, et l'IA qui le mène, reste à écrire |

## Les décisions du 29 septembre 2026

Prises en entretien avec le propriétaire. Chacune déplace la roadmap si on la
change.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 1 | on joue une dynastie : plusieurs personnes au fil de la partie (**précisée** par la décision 67) | un seul personnage ; un État sans visage |
| 2 | on commence petit seigneur réel, n'importe où sur la carte, catholique, orthodoxe ou musulman | n'importe quel seigneur, du baron au roi ; une maison inventée ; les seuls Latins |
| 3 | l'héritier est celui que désigne la loi de succession | l'héritier choisi librement |
| 4 | les membres de la dynastie ont des personnalités (**précisée** par la décision 67) | une simple lignée |
| 5 | le joueur bâtit sa capitale et gouverne le reste (**remplacée** par la décision 70) | tout bâtir à la main ; ne rien bâtir |
| 6 | trois vues reliées (carte, ville, bataille), dont la vitesse suit la vue | un zoom continu ; une vitesse que le joueur règle seul |
| 7 | la 3D montre les terres du joueur (**remplacée** par la décision 70) | toute ville d'Europe ; la seule capitale |
| 8 | la terre change de main par la guerre, l'héritage, le mariage, l'argent et la révolte | — |
| 9 | une pyramide féodale qui évolue, d'où l'État émerge | une pyramide fixe ; des souverains à plat |
| 10 | républiques et Église : des acteurs de l'IA, avec leurs règles | les jouer ; les traiter en dynasties |
| 11 | l'IA a les mêmes outils que le joueur | une IA qui triche |
| 12 | l'Europe réelle : réel quand on sait, plausible sinon | une Europe plausible aux puissances inventées |
| 13 | les rails posent des étincelles, jamais une issue | une histoire sans rails ; des issues imposées |
| 14 | la monnaie est physique et les prix émergent | une monnaie de compte ; pas de monnaie |
| 15 | batailles tactiques obligatoires, jouées ou déléguées au même moteur (**reprise** par les décisions 69 et 75) | une résolution abstraite à part |
| 16 | le chef de la dynastie est en personne : en ville, à la guerre, et il peut y mourir | — |
| 17 | défaite : plus de terre ; pas de victoire imposée, des ambitions et un score de dynastie (**précisée** par les décisions 68 et 84) | une condition de victoire unique |
| 18 | le reste du monde sera jouable un jour | un jeu borné à l'Europe |
| 19 | pas de multijoueur pour l'instant | — |
| 20 | un projet personnel, sans date | une sortie à date |

## Les décisions du 7 octobre 2026

Prises par le propriétaire en relisant ce que les lots construisaient
vraiment (CAP.md, « Le constat qui commande »).

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 21 | une sixième terre de départ en pays de terre crue, l'émirat du Zab (Biskra, sous les Hafsides) : le kit du désert est sa capitale dès le jalon 4 ; les kits des autres terres suivent, Balkans et Morée d'abord, puis l'Ouest | un nouveau kit avant toute capitale ; un désert qui ne serait la terre de personne |
| 22 | la carte du joueur vit dans Unity, avec la ville et la bataille : les trois vues dans un seul jeu ; les vues de Python restent des outils et des captures du journal | une carte dans le navigateur ; une carte en image seulement |
| 23 | l'ordre des neuf jalons du 29 septembre est gardé ; la ville vivante entre au jalon 4, la bataille détaillée au jalon 7 (**remplacée** par la décision 43) | douze jalons (#344) ; une tranche verticale de chaque pilier |

## Les décisions du 28 octobre 2026

Prises par le propriétaire : « il faut commencer à penser gameplay ; la
simulation tourne seule, avec un monde vivant, et le joueur fait évoluer le
pays ; on vise Europa Universalis IV ». Elles priment sur les décisions
antérieures qu'elles nomment.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 24 | Europa Universalis IV est le modèle de jeu : la carte, le temps continu avec pause et vitesses, un pays qu'on fait évoluer, la diplomatie et la guerre sur la carte (**révisée** par la décision 66 : la ville pèse autant que la carte) | un jeu centré sur la capitale bâtie à la main |
| 25 | le monde tourne seul, et un mode observateur le montre : un siècle sans joueur reste vivant et vraisemblable, et sa preuve peut échouer | un monde qui attend le joueur ; un monde qui ne vit que là où il regarde |
| 26 | on prend la tête de n'importe quel pays réel de 1400 qui tient de la terre, du royaume au petit seigneur ; les six terres de départ restent les départs conseillés (remplace la décision 2 sur ce point) | le seul petit seigneur |
| 27 | la carte est le jeu ; la capitale en 3D est une vue où l'on peut bâtir à la main, jamais un passage obligé : tout geste de la 3D se commande aussi depuis la carte (précise la décision 5 ; **remplacée** par la décision 66 : la ville pèse autant que la carte) | la capitale comme cœur du jeu ; un geste qu'on ne ferait qu'en 3D |
| 28 | le joueur règle l'horloge sur la carte : pause et cinq vitesses ; la ville ralentit (remplace la décision 6 sur la vitesse) | une vitesse imposée par la vue |
| 29 | les batailles se calculent dans `sim/`, par un seul moteur, et se suivent sur la carte ; les mener en 3D et le siège grandeur nature passent à l'horizon (remplace la décision 15 ; « plus tard », décision 42 ; **révisée** par la décision 69 : la bataille en 3D n'attend plus ; le moteur unique reste) | une bataille tactique obligatoire avant le premier siècle ; deux moteurs de bataille |
| 30 | un geste coûte ce que le monde porte : grain, pièces, hommes, temps, fidélité (**remplacée** par les décisions 34 et 36) | les points de monarque ; les idées nationales en « +10 % » |
| 31 | le monde parle par un fil de nouvelles et des alertes qui mènent au lieu (**révisée** par les décisions 34 et 41 : le monde pose aussi des modificateurs, et certaines causes ouvrent un événement à choix) | les événements scriptés à choix, qui posent une issue ou un modificateur |
| 32 | les kits 3D des autres terres et la ville conquise en 3D passent à l'horizon (précise la décision 7 ; **révisée** par la décision 48 ; **remplacée** par les décisions 70 et 74) | toutes les terres de départ en 3D au premier siècle |
| 33 | les jalons gardent leurs numéros et changent de contenu : J5 le monde vivant, J6 le pays et sa dynastie, J7 la guerre sur la carte ; J8 et J9 restent (remplace la décision 23 pour la suite ; **remplacée** par la décision 43) | renuméroter les jalons et déplacer leurs issues |

## Les décisions du 6 novembre 2026

Prises par le propriétaire : « Forge se rapproche d'Europa Universalis IV. Le
monde tourne seul comme une simulation, mais c'est un jeu : le joueur a des
gestes, et ses gestes jouent sur des métriques paramétrables. » Elles priment
sur toutes les précédentes qu'elles contredisent. Les décisions 39 à 41 sont
ses réponses du 7 novembre.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 34 | des modificateurs partout, comme dans EU4 : bâtiments, lois, idées, conseillers, événements du monde (famine, guerre, révolte, épidémie) et jauges du pays posent des modificateurs ; chacun a un nom, une source, une cible (pays, province ou cellule, lieu), une grandeur du moteur (récolte, prélèvement, natalité, mortalité, départs, coût et durée d'un chantier, levée, commerce…), une valeur et une durée ; ceux d'une même cible s'additionnent dans un ordre déterministe, et l'infobulle en donne le détail (remplace le principe 2 et la décision 30, révise la décision 31) | « le monde raisonne en monde », qui interdisait le « +10 % » ; un monde qui ne se règle par aucun chiffre lisible |
| 35 | l'économie reste physique sous les modificateurs : un modificateur change un taux du moteur, il ne crée jamais un kilo ni une pièce hors du moteur ; un moulin à +10 % produit vraiment 10 % de grain en plus, qui se transporte, se stocke et se mange (le principe 3 tient) | un bonus qui s'ajoute au stock sans origine |
| 36 | quatre jauges de pays, à notre façon : l'équivalent de la stabilité, du prestige, de la légitimité et des points de monarque d'EU4, sous nos noms ; les points naissent des compétences du souverain et de son conseil, des personnes réelles du jalon 6 ; les jauges bougent par des causes du monde et par des gestes qui les dépensent, et chacune pose ses modificateurs | les noms et les règles d'EU4 recopiés ; des points d'une note fixe |
| 37 | les chiffres vivent dans des fichiers de données lisibles sous `jeu/data/` (bâtiments, modificateurs, jauges, coûts), qu'on modifie sans toucher au code, comme les scripts d'EU4 ; le moteur et l'IA lisent les mêmes ; le moteur reste sur la bibliothèque standard (`tomllib`) | des constantes du jeu dispersées dans le code |
| 38 | l'IA a les mêmes modificateurs et les mêmes jauges, sans bonus caché (le principe 4 tient) | une IA qui triche pour tenir |
| 39 | les jauges s'appellent la **Concorde** (de −3 à +3, la stabilité), le **Renom** (le prestige), le **Droit** (la légitimité), et trois réserves de points, la **Plume** (administrer), le **Sceau** (traiter) et l'**Épée** (combattre) ; les chefs de 1400 reçoivent tout de suite des compétences de gestion, de diplomatie et de guerre (de 0 à 10, niveau 2) pour que les points coulent dès 1400 ; #434 garde les traits, l'hérédité et l'éducation | des réserves vides jusqu'à la dynastie ; un pays sans réserves de points |
| 40 | le jalon 4 se clôt : le socle et la carte dans la langue du cabinet (#849, #850) passent au jalon 6 avec la barre et le panneau du pays, le jeu qui s'ouvre en pause (#860) au jalon 5 avec l'observateur ; la langue de la capitale (#851), le prix d'un chantier dans son panneau (#419), la preuve complète du jalon (#508), les 60 images par seconde (#962) et les maisons regroupées (#960) vont à la Réserve (**révisée** par les décisions 43 et 48 : la ville avance chaque semaine) | finir la capitale en 3D avant le pays |
| 41 | des événements à choix, nés d'une cause du monde (une famine, une révolte, une succession contestée) : deux ou trois choix, chacun pose des modificateurs ou dépense une jauge, aucun n'impose une issue ; l'IA choisit par le même chemin ; un lot, après les jauges | un monde qui ne propose jamais de choix ; des événements scriptés qui imposent l'histoire |

## Les décisions du 14 novembre 2026

Prises par le propriétaire en mettant la chaîne en pause : « le système est
devenu trop complexe, il livre de petits lots invisibles à l'écran, et je ne
suis plus ». Elles priment sur toutes les précédentes qu'elles contredisent,
et sur tout autre fichier du dépôt.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 42 | la vision à long terme reste : la carte à la manière d'Europa Universalis, la ville bâtie à la main à la manière de Manor Lords, la bataille à la manière de Total War plus tard (révise la décision 27 ; précise les décisions 24 et 29 ; **révisée** par les décisions 66 et 69) | une ville qui ne serait qu'une vue ; un jeu de carte seul |
| 43 | on avance par paliers jouables d'une semaine ; chaque palier fait une avancée majeure sur trois pistes : le monde (carte et simulation), la ville 3D, l'interface ; chaque samedi le propriétaire joue la démo et réoriente ; un palier est atteint quand il l'a joué et qu'il dit oui (remplace les jalons : décisions 23 et 33 ; **révisée** par les décisions 51 et 52) | neuf jalons longs ; un jalon atteint par une preuve seule |
| 44 | la chaîne d'agents reste : c'est elle qui fait le travail pendant la semaine ; le mode direct ne sert qu'à la refonte, puis aux réparations quand le propriétaire est là (**révisée** par la décision 58) | tout faire en mode direct ; une chaîne que le mode direct double |
| 45 | la chaîne se répartit par niveau de jugement, pas par étape, et celui qui conçoit un lot le construit : le CTO (Fable) tire les lots, tranche, débloque et répond de la démo ; le chef de lot (Opus) conçoit, code le difficile et tient la PR ; le développeur (Sonnet) fait les tâches bornées ; le relecteur (Opus, autre session) rend un verdict ; le lecteur (Haiku) résume et ne juge jamais ; changer un rôle de modèle reste une ligne de `atelier.toml` | un rôle par étape ; un brief écrit à froid par un agent pour un autre |
| 46 | plus de plafond de taille : un lot est l'avancée d'une piste pour un palier | les petits lots ; un lot qui code et un lot qui prouve |
| 47 | un changement du monde met à jour les tests qu'il touche, dans la même PR, en disant pourquoi ; les longues preuves (un an, dix ans) tournent la nuit et ne bloquent plus une fusion (réécrit le principe 8) | « un test existant ne s'assouplit jamais », qui faisait de chaque test touché une question au propriétaire |
| 48 | la ville avance d'abord sur le kit du désert ; le décor d'Occident se décidera plus tard (révise les décisions 32 et 40 ; **précisée** par la décision 54 ; **remplacée** par la décision 74) | attendre un kit d'Occident pour faire avancer la ville |
| 49 | plus aucun reliquat des anciens lots dans le dépôt : ni brief, ni rapport, ni commentaire qui raconte un lot ; les tests sont gardés comme filet | un dépôt qui porte son histoire dans ses fichiers |
| 50 | le quota de l'abonnement n'est plus le premier frein, mais il se mesure : chaque appel relève ce qu'il coûte, par rôle et par lot | une organisation dont on ne sait pas ce qu'elle consomme |

## Les décisions du 22 novembre 2026

Prises par le propriétaire après avoir joué le palier 1 : « c'est
incompréhensible, tout est brouillon ; on est très loin d'un Europa sur la
carte, visuellement, en interface et en cohérence historique, et très loin
d'un Manor Lords dans la ville ». Elles priment sur toutes les précédentes
qu'elles contredisent.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 51 | la qualité avant l'étendue, un front à la fois : la carte et son interface d'abord, puis une guerre crédible, puis la ville, entière ; aucune règle neuve (paix, argent, dynastie) tant que la carte et son interface ne sont pas au niveau (révise la décision 43) | une avancée sur trois pistes chaque semaine ; un geste de plus sur un écran qui n'est pas au niveau |
| 52 | une étape dure le temps qu'il faut et se juge à l'œil, une image du jeu à côté de la même vue d'Europa Universalis IV ou de Manor Lords ; elle n'est finie que si le propriétaire a joué seul, sans guide ni touche à connaître, et qu'il dit oui ; le samedi reste le jour où il joue et corrige la route (révise la décision 43 ; **révisée** par la décision 55 : plus de samedi, des jours) | un palier d'une semaine fait quand un parcours réussit par script |
| 53 | la carte dessine et nomme les pays réels de 1400, la maison en second, avec des frontières au grain du lieu ; `cell_id` reste la seule clé | une carte des dynasties ; des frontières au grain de la cellule |
| 54 | le décor de la ville (le désert, ou un village d'Occident) se décide à la fin de l'étape de l'interface (précise la décision 48 ; **remplacée** par la décision 74) | — |

## Les décisions du 22 novembre 2026, sur le rythme

Le propriétaire juge le rythme inacceptable : l'étape 0, quatre lots, ne
prend pas une semaine mais un jour, deux au plus, et toutes les étapes se
recalent de la même façon. La décision 55 est la sienne ; les décisions 56 à
58 sont la manière de la tenir, tirée de la mesure du palier 1 (six heures de
travail pour dix-neuf heures d'attente), et il les corrige s'il le veut. Les
décisions 51 à 54 restent : seules leurs durées changent.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 55 | les étapes se comptent en jours, l'étape 0 en un jour, deux au plus ; une étape s'enchaîne dès que la précédente est jouée, quel que soit le jour ; elle reste finie seulement quand le propriétaire l'a jouée seul et dit oui (révise les décisions 43 et 52) | des étapes d'une à dix semaines ; le samedi comme seul jour où la route se corrige |
| 56 | dès qu'une étape n'a plus de lot ouvert, son build est figé et sa note de démo posée, à toute heure, et le CTO propose aussitôt l'étape suivante, d'avance : un seul « oui » du propriétaire, quand il a joué, l'ouvre | un build figé le vendredi soir ; une étape suivante proposée seulement après la note du propriétaire ; une chaîne qui attend quatre jours à vide |
| 57 | tout lot prêt part : deux à la fois sur le VPS, deux lots Unity à la fois sur le PC, chacun dans son chantier ; un lot n'attend que ce dont il dépend vraiment, et ce qui touche les mêmes fichiers va dans le même lot | des lots mis à la file pour un seul Unity ; des dépendances posées pour ranger |
| 58 | le mode direct sert aussi aux retouches que le propriétaire voit en jouant : une retouche qui tient en une PR entre dans la journée ; un système complet reste un lot de la chaîne (révise la décision 44) | une retouche d'un bouton qui attend un lot, sa relecture et l'étape suivante |

## Les décisions du 23 novembre 2026

Le propriétaire veut que Forge fonctionne comme un studio de jeu vidéo : le
jeu sort jouable sans qu'il ait à le tester, et il n'est plus le premier à
jouer un build. « Théoriquement je ne sers à rien. » La décision 59 est la
sienne ; les décisions 60 et 61 sont la manière de la tenir, et il les corrige
s'il le veut.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 59 | un sixième rôle, le testeur : il joue le build figé de chaque étape par l'écran seul, comme un joueur averti qui le découvre, sans le code, le service ni les journaux ; il est exigeant (cinq essais sans trouver, c'est bloqué), juge les règles et les ordres de grandeur de 1400 autant que le chemin, et rend un récit prouvé par ses photos, que la chaîne recalcule en verdict (complète la décision 45) | un build que personne n'a joué avant le propriétaire ; une démo dite réussie par un script qui connaît le chemin |
| 60 | le verdict du testeur ouvre la suite : l'étape suivante s'il dit l'étape tenue, ce qui la corrige sinon, une fois seule ; le propriétaire joue quand il veut, et ce qu'il écrit sur l'issue de l'étape passe devant tout verdict (révise les décisions 52, 55 et 56) | une étape qui attend que le propriétaire ait joué |
| 61 | le goût reste au propriétaire : le testeur juge ce qu'un joueur trouve seul et ce qui est faux ou incohérent, pas si la carte est belle ; une ligne d'`atelier.toml` rend le « oui » du propriétaire de nouveau nécessaire à chaque étape | un testeur qui jugerait à la place du propriétaire ce qui se juge à l'œil |

## Les décisions du 22 décembre 2026

Le propriétaire veut deux chaînes qui avancent chaque jour, sans les frottements
des relectures et des verdicts. Ces décisions remplacent, pour la façon de
travailler, les décisions 43 à 46 et 51 à 61 ; l'exigence de qualité et le
modèle d'Europa Universalis et de Manor Lords restent.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 62 | deux chaînes en parallèle : la simulation sur le VPS (Opus 5.6 pilote, Sonnet 5.6 code), tout Unity sur le PC (Opus 5.6 seul) | une chaîne unique à sept rôles, qui partage ses lots entre les machines |
| 63 | une session mène une fonctionnalité au bout, en mode direct ; les tests de ce qu'elle touche et la CI rapide sont le seul contrôle | la relecture, la correction en allers-retours, le testeur, les étapes et leur verdict |
| 64 | la feuille de route décrit de grandes fonctionnalités, chacune avec le prompt qui la réalise ; une session la met à jour chaque semaine et l'applique sans attendre | des étapes proposées, ouvertes par un « oui » |
| 65 | la chaîne d'Unity alterne une fonctionnalité de ville et une de carte ou d'interface (**révisée** par la décision 78) | la carte et l'interface d'abord, la ville ensuite (décision 51) |

## Les décisions du 23 décembre 2026

Le propriétaire a relu ce qu'on construisait : « je pense que ce qu'on a fait
diffère de ce que j'avais en tête, sur l'objectif de jeu final ». Les
décisions 66 à 74 sont ses réponses, données en entretien ; elles priment sur
toutes celles qu'elles contredisent. Les décisions 75 à 78 sont la manière de
les tenir, et il les corrige s'il le veut.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 66 | la ville et la carte se partagent le temps du joueur à égalité, et chacune agit sur l'autre (remplace la décision 24 sur ce point et la décision 27) | la carte comme cœur du jeu ; la ville comme une vue où l'on descend de temps en temps |
| 67 | on joue une dynastie comme dans Crusader Kings : portraits, traits, amours, complots, rivaux, éducation des enfants ; les personnages sont une grande part du jeu (précise les décisions 1 et 4) | un pays dont les souverains passent ; une lignée réduite aux mariages et à la succession |
| 68 | quatre plaisirs à la fois : conquérir et grandir, bâtir quelque chose de beau, survivre et tenir, vivre une histoire (précise la décision 17) | un but unique |
| 69 | la bataille en 3D est un troisième pilier : on mène ses troupes comme dans Total War (remplace « plus tard » des décisions 29 et 42) | la guerre sur la carte seule ; une bataille qu'on ne fait que regarder |
| 70 | toutes les villes qu'on possède s'ouvrent et se bâtissent en 3D ; celles dont on ne s'occupe pas grandissent seules ; on passe vite de l'une à l'autre (remplace les décisions 5, 7 et 32) | la seule capitale ; quelques villes désignées |
| 71 | une très grande ville se montre à échelle réduite, 2 000 à 3 000 maisons au plus, avec ses vrais chiffres | les 13 700 maisons de Paris ; une ville jouée quartier par quartier |
| 72 | une partie va de 1400 à 1900 ; en ville le temps ralentit et le monde continue (confirme la décision 28) | un siècle ; une ou deux vies ; un monde en pause pendant qu'on bâtit |
| 73 | la façon dont la ville est tracée change la défense, l'économie, le rang de la dynastie et la vie des gens | une ville bâtie pour le seul plaisir des yeux |
| 74 | la première version est la Savoie complète : un seul pays où tout y est — Chambéry à bâtir, la carte, la famille, une guerre, un siège en 3D —, et l'on élargit ensuite (remplace les décisions 48 et 54) | toute l'Europe jouable d'abord ; la ville seule d'abord ; tous les fronts qui avancent ensemble |
| 75 | un seul moteur de bataille, dans `sim/`, au grain de la troupe ; Unity montre chaque homme et porte les ordres ; la même bataille se mène, se confie à un capitaine ou se joue entre IA, par les mêmes ordres, et tient dans un jour du monde (tient le principe 1 et la décision 29) | la mêlée physique de Citadelle-Guerre comme juge des batailles du joueur, à côté d'un autre calcul pour l'IA ; une bataille qui dure des jours |
| 76 | le plan d'une ville est une donnée du monde : dessiné à la main pour Chambéry, calculé pour les autres d'après le relief, l'eau, les routes et les habitants, avec une façon de bâtir par région | une ville dessinée à la main pour chaque nom de la carte |
| 77 | Biskra et le kit du désert restent jouables et justes, sans plus avancer jusqu'à la Savoie complète ; Bar-le-Duc attend le pays suivant | trois villes menées de front |
| 78 | la chaîne d'Unity alterne une fonctionnalité de ville et une de carte, d'interface ou de bataille (révise la décision 65) | un pilier qui n'avance plus pendant des semaines |

## Les décisions du 28 décembre 2026

Le propriétaire veut une carte plus belle et plus détaillée, « dans un style
Crusader Kings 3 », et une fenêtre de province qui se lise d'un coup d'œil.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 79 | l'image de la carte et la fenêtre d'une province prennent Crusader Kings III pour modèle : de près, on voit la terre et ce qui y vit ; de loin, on lit les royaumes. Ce qu'on y joue ne change pas : Europa Universalis IV reste le modèle du jeu sur la carte (précise la décision 24) | une province en aplat de la couleur de son pays, des villes en silhouettes, une fenêtre en liste ; une image, une icône, une police ou un son pris à Crusader Kings III |

## Les décisions du 30 décembre 2026

Le propriétaire trouve que le monde vit et évolue, et veut maintenant du jeu :
« un monde vivant qui vit, mais aussi du gameplay de développement », avec ce
que font Europa Universalis IV et Crusader Kings III, « sur le plan diplomatique,
mais aussi économique ». Quatre ans joués sans joueur montrent pourquoi : les
gens et le grain tiennent, mais les maisons qui agissent passent de 79 à moins
de 30, les guerres en cours de cinq à une, et les points de la Savoie
s'accumulent sans servir. Les décisions 80 à 85 sont ses réponses, données par
un questionnaire. Les décisions 86 à 88 sont la manière de les tenir, et il les
corrige s'il le veut.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 80 | la diplomatie et l'économie avancent ensemble, dès maintenant : d'abord un trésor et un budget, l'opinion entre pays et les alliances ; puis le commerce, les prix et la dette ; puis les missions et les provinces, les vassaux, les ordres, le conseil et les lois, les revendications et l'intrigue, l'empereur, le pape et les titres | la diplomatie seule, l'économie seule ou la famille d'abord |
| 81 | une soirée de deux à trois heures traverse vingt à trente ans, un règne ; les prix et les durées se règlent là-dessus | une dizaine d'années ; un demi-siècle et plus |
| 82 | le jeu arrête le joueur pour le faire trancher quatre à six fois par an, toutes causes comprises ; chaque choix engage des années, et le reste passe en alertes | une fenêtre par mois ; une ou deux par an |
| 83 | le monde est dangereux pour qui reste seul : Milan, la France et la Bourgogne convoitent les terres de la Savoie ; un allié ou un mariage tient la menace à distance ; s'isoler ou grandir trop vite se paie | un monde rude dès le départ ; des voisins paisibles |
| 84 | les buts que le jeu propose sont un arbre de missions écrit à la main, visible dès le premier jour ; la Savoie d'abord, et sa branche « du comté au duché » en premier, la plus fournie ; aucune mission n'est obligatoire (précise la décision 17) | trois ambitions proposées à chaque prince ; un arbre et des ambitions |
| 85 | tout se construit en direct, dans la session du propriétaire, le monde et son écran ensemble, pendant que la chaîne du serveur fait la famille ; il juge l'ensemble à la fin | tout confier aux chaînes ; arrêter la chaîne du serveur ; un essai après chaque version |
| 86 | la paix entre membres de l'Empire n'est plus une interdiction : l'agresseur y perd du Droit et l'estime de l'empereur et des autres membres | un Empire où Milan ne peut jamais menacer la Savoie |
| 87 | les ordres ne sont pas des jauges à part : la loyauté des nobles se lit sur les vassaux réels, celle des villes et du clergé sur leurs lieux et leurs évêques ; un privilège est un modificateur qui a sa source | trois compteurs sans lien avec le monde |
| 88 | une mission demande un état du monde, et donne ce qu'un modificateur, une jauge ou une revendication sait déjà donner ; elle ne crée ni kilo, ni pièce, ni issue ; l'IA qui mène la Savoie a le même arbre | des récompenses en argent sorti de nulle part |

## Les décisions du 2 janvier 2027

Le propriétaire veut « une vraie simulation » de l'économie : « la profondeur de
Victoria, jouée comme Europa Universalis, dans l'unique simulation du jeu, et
regardée d'abord depuis la Savoie de 1400 ». Un an joué ce jour-là montre d'où
l'on part : hors de Chambéry, seul le grain se consomme et a un prix. Les
décisions 89 à 96 sont ses réponses, données par un questionnaire. Les décisions
97 à 99 sont la manière de les tenir, tirée de sa demande, et il les corrige s'il
le veut.

| # | décision | ce qu'elle a écarté |
|---|---|---|
| 89 | vingt marchandises : à manger, le grain, le vin, la viande, les fromages, le poisson, l'huile et le sel ; des matières, le bois, la laine, le lin et le chanvre, les peaux, le fer, le cuivre et l'étain, l'alun et les teintures ; du travail des ateliers, les draps, les toiles, les cuirs, les outils et les armes ; du luxe, les soieries et les épices | douze, où la Savoie n'aurait pas ses fromages ; trente, qu'on ne lit plus |
| 90 | le joueur règle des politiques et de grands ouvrages : il interdit une sortie, fixe une taxe, accorde un privilège, paie une saline, un alpage ou une grande fabrique, un par province ; les bourgeois, les abbayes et les seigneurs font vivre les ateliers sans lui (précise le principe 6) | régler chaque atelier ; ne régler que les lois et les taxes |
| 91 | des crises rares, graves et annoncées : une tous les sept à dix ans, deux ou trois par soirée, des signes plusieurs mois avant ; elle coûte des années ; entre deux, les prix bougent sans arrêter le joueur (précise la décision 82) | des crises fréquentes et légères |
| 92 | il juge les six versions ensemble, à la fin | un essai à mi-chemin ; un essai après chaque version |
| 93 | la chaîne du serveur finit S4, puis s'arrête tant que l'économie se refait ; les prix se recalent sur le monde qu'elle laisse | la laisser coupée ; lui donner une suite |
| 94 | le commerce, les ateliers et la terre sont trois voies qui s'excluent : les franchises des marchands, les privilèges des métiers, les droits des seigneurs ; en changer coûte cinq à dix ans | les mener toutes les trois ; en changer sans frais |
| 95 | on se relève d'une ruine, lentement : une faillite ou une mévente coûte des terres engagées, des ordres en colère et dix à vingt ans ; à elle seule, elle ne finit pas la partie | une faillite qui finit la partie ; une faillite sans suite |
| 96 | la ville montre l'économie, après la carte : d'abord les prix et les pages, puis, avec les ateliers, Chambéry achète et vend au même marché, et l'on y voit des étals vides, des échoppes closes et des gens sans travail | la carte seule ; la ville d'abord |
| 97 | un seul marché, par province et au mois, chaque province à son jour : il donne un prix à chaque bien d'après ce qu'on y offre et ce qu'on y demande ; le grain et la faim restent au jour | un marché à part pour la ville ; un prix lu dans une table ; tout au jour, que le tick ne peut payer |
| 98 | un marchand ne part que pour un écart de prix, et le pain passe le premier sur la route | des courants écrits à la main ; une laine qui affame une ville |
| 99 | une façon de produire est une donnée : celles de 1400 s'écrivent dans `jeu/data/`, et les suivantes s'y ajouteront jusqu'en 1900 sans toucher au code | des métiers écrits dans le code |
