# CAP — la feuille de route

Ce que le jeu doit devenir : [docs/VISION.md](docs/VISION.md). Ce fichier dit
ce qu'on fait maintenant et dans quel ordre. Deux chaînes l'exécutent chaque
jour, en parallèle et en mode direct ([docs/WORKFLOW.md](docs/WORKFLOW.md)) :

- **la chaîne simulation** (S, sur le VPS) fait le monde, dans `jeu/` ;
- **la chaîne ville** (V, sur le PC) fait tout Unity, en alternant une
  fonctionnalité de ville et une de carte, d'interface ou de bataille.

Chacune prend sa première fonctionnalité « à faire », la mène jusqu'à son
« Fini quand », et change sa ligne d'état. Le dimanche, la feuille se met à
jour seule. **Pour changer le cap, change ce fichier** : l'ordre, un prompt,
une fonctionnalité de plus. Une chaîne lit la version de master à chaque
passage ; une session déjà ouverte garde le prompt qu'elle a reçu.

Une fonctionnalité s'écrit ainsi, et `python3 -m atelier feuille` dit si elle
se lit : un titre `### S1 — …`, une ligne `État : à faire` (ou `livrée`), puis
le prompt que reçoit la session.

## Le but : la Savoie complète

Un seul pays, mais tout y est : Chambéry à bâtir, la carte, la famille, une
guerre, une bataille et un siège en 3D
([VISION, « La première version »](docs/VISION.md#la-première-version--la-savoie-complète)).

| ce qu'il faut pour une soirée de Savoie | où on en est | qui l'apporte |
|---|---|---|
| Chambéry se visite et se bâtit | la ville se dresse, se bâtit maison par maison et agrandit son château ; on n'y voit personne, et ses rues sont données d'avance | V7, V5 |
| le plan de la ville compte | ses murs et ses maisons ont quelques effets ; l'eau, le feu et la foule n'en ont pas | S12 |
| la carte se comprend | une province n'a pas de vrai panneau | V2 |
| des voisins à sa taille | plusieurs manquent au monde, et la Savoie n'a de raison de guerre que contre la France | S8 |
| une guerre qui commence et finit | elle se déclare, on assiège, on prend ; il n'y a ni paix ni bataille | S3, S9, V4 |
| la bataille et le siège en 3D | rien dans le jeu ; un prototype à part, qui tient 10 000 hommes | S9, S11, V10, V12 |
| une famille qui vit | des personnes et leurs liens en 1400, figés | S6, S13, V11 |
| une partie qui se garde | rien : quitter, c'est tout perdre | S10, V6 |

**Elle est complète quand le propriétaire y a joué une soirée et veut
recommencer.** Aucun test ne le dit à sa place.

## Ce qui guide l'ordre

- **La Savoie d'abord.** Entre deux façons de faire, prends celle qui se voit en
  jouant la Savoie. Une règle du monde vaut pour toute l'Europe, mais c'est là
  qu'on la regarde. Ce qui ne la sert pas attend.
- **La qualité avant l'étendue.** Un écran se juge à l'œil contre Europa
  Universalis IV, la ville contre Manor Lords, la famille contre Crusader Kings,
  la bataille contre Total War.
- **Un seul calcul.** Ce que Unity montre, `jeu/sim/` l'a décidé, la bataille
  comprise.

## La chaîne simulation

### S3 — Une guerre se gagne, se perd et se termine

État : à faire

Une guerre déclarée ne finit aujourd'hui que par la prise des places : la paix
n'existe pas dans le moteur, et un siège peut vider un bourg de ses gens.

Ce que le joueur a de plus : il propose une paix et en reçoit, cède ou gagne une
terre, paie ou touche une rançon en grain, garde une trêve ; un bourg assiégé a
faim, se rend, et reste peuplé.

À faire : l'intention de proposer, d'accepter et de refuser une paix, la même
pour l'IA et le joueur ; ses termes (des lieux, du grain, l'hommage, une trêve
en années) ; ce qui décide l'IA, lu dans le monde (places perdues, grenier,
hommes, durée) et servi avec sa réponse ; une guerre qui s'épuise seule quand
personne n'avance ; un siège qui tue par la faim à un rythme plausible et laisse
fuir une partie des habitants, conservés dans les lieux voisins. Niveau 2.
Serre les guerres, les propositions et les trêves dans le service, pour que la
chaîne ville en fasse un écran.

**Fini quand** une guerre entre deux pays de l'IA se termine seule par une paix
dans une preuve `longue`, qu'une terre change de main par un traité, qu'aucun
bourg pris ne perd plus de la moitié de ses habitants sans qu'on sache où ils
sont, et que `jeu/sim/MODELE.md` le décrit.

### S9 — Une bataille se livre

État : à faire

Deux armées ennemies au même lieu ne se battent pas : seul le siège décide. La
bataille est pourtant un des trois piliers du jeu, et la chaîne ville la montrera
en 3D (V10). Elle se calcule ici, et nulle part ailleurs.

Ce que le joueur a de plus : son armée rencontre l'ennemi, il livre bataille ou
se dérobe, il commande ses troupes ou les confie à son capitaine, et il en lit les
morts, les blessés et les fuyards.

Livre d'abord le contrat, dans ta première PR, pour que l'autre chaîne puisse
commencer : ce que le service sert d'une bataille (le terrain, les troupes avec
leur place, leur front, leurs hommes, leur peur et leur fatigue, puis le
déroulement pas à pas), les ordres qu'il reçoit, et une bataille entière en
réponse figée, à côté des autres (`3d/unity/Assets/ForgeLocal3D/Pont/Tests/`).

Puis le moteur, `jeu/sim/bataille.py`, et ses chiffres dans `jeu/data/` :

- il compte par troupes d'une à quelques centaines d'hommes, par pas de quelques
  secondes, avec la graine du monde pour seul hasard ;
- les hommes sont ceux que l'armée a levés (`jeu/sim/guerre.py`), répartis entre
  piétons, tireurs et cavaliers par une règle écrite ;
- comptent le nombre, l'arme, le terrain du lieu, la fatigue, la faim, la peur, le
  flanc et la compétence de guerre du chef ;
- un ordre (tenir, avancer, charger, tirer, se replier) est une intention, du
  joueur ou de l'IA. Une bataille du joueur retient le jour du monde jusqu'à sa
  fin ; toutes les autres se jouent dans leur tick ;
- ses morts quittent leurs foyers, ses blessés et ses fuyards y rentrent.

Niveau 2. Les prototypes de `3d/archives/citadelle-guerre/` disent quels effets
comptent (profondeur d'une ligne, flanc, charge sur des piques, pavois) : leurs
essais sont de bons tests. Restent dehors l'assaut d'une ville (S11), la mort du
chef (S6) et la mer.

**Fini quand** une bataille rejouée avec la même graine et les mêmes ordres rend
le même résultat ; que l'habitant perdu par le monde est exactement l'homme tombé ;
que, preuves à l'appui, le nombre, le terrain et une charge de flanc changent
l'issue ; que, sur deux cents batailles à forces égales, aucun camp n'en gagne
plus de six sur dix ; qu'une guerre de l'IA se tranche par une bataille dans une
preuve `longue` ; que le jour du monde avec l'IA reste sous 100 ms
(`chronometre`) ; et que `jeu/sim/MODELE.md` le décrit.

### S8 — La Savoie de 1400 et ses voisins

État : à faire

La Savoie a 417 000 habitants et peut lever 2 500 hommes. Sa seule raison de
guerre aujourd'hui est contre la France, qui en lève 20 000. Autour d'elle, il
manque des voisins que l'histoire connaît.

Ce que le joueur a de plus : en prenant la Savoie, il trouve autour de lui des
voisins plus petits, égaux et plus grands que lui, des vassaux qui ont un nom, une
branche cadette à ménager, et deux ou trois ambitions à sa portée.

À vérifier dans les sources, puis à poser au grain du lieu : le comté de Genève,
l'évêque de Sion et le Valais, les marquis de Saluces et de Montferrat, la branche
de Savoie-Achaïe qui tient le Piémont. Pars de `jeu/data/puissances-1400.json`,
`frontieres-1400.json` (son champ `villes` partage une cellule entre plusieurs
pays), `seigneuries-1400.json`, `personnages-1400.json` et `guerres-1400.json`
(les revendications), lus par `jeu/sim/raisons.py`. Niveau 1 pour qui tient quoi au
1er janvier 1400, avec la source ; niveau 2 pour les limites entre deux lieux. Une
revendication pose un fait, jamais son issue. Si les lieux de Savoie sont trop peu
nombreux pour porter ces voisins, dis-le dans la PR et ajoute ceux qui manquent.

L'achat du comté de Genève, en 1401, reste dehors : il demande de l'argent. Les
habitants d'une cellule ne changent pas parce qu'elle a deux maîtres.

**Fini quand** le service sert ces maisons, leurs chefs et leurs terres, chacun avec
sa source ; que la Savoie a une raison de guerre servie contre un voisin qui ne la
dépasse pas en hommes ; qu'aucun lieu n'est sans maître ni à deux maîtres ; que la
population de chaque cellule est celle d'avant ; et que `jeu/sim/MODELE.md` le dit.

### S10 — Une partie se sauve et se reprend

État : à faire

Rien ne garde une partie : fermer le jeu, c'est la perdre. Une dynastie sur cinq
siècles ne se joue pas en une fois.

Ce que le joueur a de plus : il quitte quand il veut et retrouve le lendemain le
même monde, au même jour, avec sa ville, ses guerres et sa famille.

`World.to_dict()` (`jeu/sim/world.py`) écrit l'état mais rien ne le relit, et
plusieurs morceaux en sont absents exprès (les intentions en attente, la mémoire des
flux, les revendications, les liens des maisons…) : fais-en l'inventaire en premier. L'état du
hasard et celui du service (`jeu/sim/service.py`) en font partie. À livrer :
sauver, lister, reprendre et effacer par le service, une sauvegarde automatique
régulière qui ne retient pas le jeu, l'écriture d'un fichier entier ou rien si la
machine s'arrête, et des parties rangées dans le dossier du joueur, jamais dans le
dépôt. Un fichier porte sa version ; une version que le jeu ne sait plus lire est
refusée par une phrase claire, jamais lue de travers. L'écran est dans V6.

**Fini quand** un monde sauvé, relu et joué trente jours est identique, octet pour
octet, au même monde joué sans arrêt, avec l'IA, un chantier, un siège et une armée
en marche ; qu'un champ d'état ajouté et oublié dans la sauvegarde fait échouer un
test ; qu'un fichier coupé en deux est refusé sans abîmer les autres ; et que
sauver et relire prennent chacun moins de cinq secondes.

### S6 — La dynastie vit

État : à faire

Les maisons ont des personnes et leurs liens de famille (`jeu/sim/personnages.py`,
`jeu/data/personnages-1400.json`), mais personne ne naît, ne vieillit ni ne meurt :
le comte Amédée VIII a seize ans pour toujours.

Ce que le joueur a de plus : ses enfants naissent, grandissent et tombent malades,
il les marie, choisit qui les élève, nomme son conseil ; quand le chef meurt, il
joue l'héritier, et une succession mal préparée peut lui coûter des terres.

Lis d'abord ce qui existe, et ne refais rien. Puis, un pas jouable par PR :

- l'âge, la santé, la naissance et la mort, avec leur cause ; les personnes ont des
  traits et des compétences qui viennent de leurs parents et de leur éducation ;
- le mariage, intention entre deux maisons, avec sa dot et le lien qu'il crée ;
- le conseil, trois places tenues par des personnes du monde, dont les compétences
  remplissent la Plume, le Sceau et l'Épée (`jeu/sim/jauges.py`) ;
- la loi de succession, le partage, le prétendant qui devient une raison de guerre
  (`jeu/sim/raisons.py`), le Droit qui bouge.

L'IA marie, nomme, élève et hérite par les mêmes intentions. Les personnes de 1400
et leurs dates sont de niveau 1 ; ce qui arrive après le premier jour naît du jeu,
de niveau 2, et aucune mort ni naissance de l'histoire n'est programmée. Les amours,
les rivaux et les complots sont dans S13.

**Fini quand** une preuve `longue` de vingt ans voit, dans plusieurs maisons, des
naissances, des mariages, des morts, des successions et au moins une terre passée
par héritage, sans maison figée ni famille éteinte partout à la fois ; que chaque
geste est servi, et refusé avec sa raison ; que le joueur qui perd son chef
continue avec l'héritier ; et que `jeu/sim/MODELE.md` le décrit.

### S11 — Les murs qu'on a bâtis tiennent ou cèdent

État : à faire

Un siège ne sait qu'affamer. Les murs de Chambéry allongent le temps qu'il dure,
mais personne n'y monte, et leur tracé n'y change rien.

Ce que le joueur a de plus : il voit sa ville attaquée là où elle est faible, et il
regrette ou bénit la porte qu'il a percée ; assaillant, il choisit d'affamer, de
percer ou d'escalader.

Pars du moteur de bataille (S9), dont l'assaut est un terrain de plus, jamais un
second calcul ; du siège de `jeu/sim/guerre.py` ; et du plan de la ville, que le
monde tient déjà (`jeu/sim/site1400.py`, `jeu/sim/cite.py`, `jeu/sim/portes.py`,
servis par `/site`, `/plan` et `/cite`). Comptent : la longueur de mur à garder par
défenseur, les tours, les portes, la pente devant le mur, l'étape du château, les
rues derrière la brèche. L'assaillant a des échelles, un bélier et des machines
qu'il bâtit sur place avec du bois et des journées. Un assaut abîme ce qu'il touche :
un mur percé, une porte brisée, des maisons brûlées, à réparer ensuite comme un
chantier. Une ville sans plan dessiné prend un tracé simple, déduit de ses habitants
et de son enceinte. L'IA assaille et défend par les mêmes ordres. Niveau 2.

**Fini quand** la même armée prend une ville sans murs et échoue contre la même ville
murée ; qu'une porte de plus sans tour, ou un mur trop long pour sa garnison, change
l'issue dans une preuve ; qu'une brèche et des maisons brûlées restent dans le monde
le lendemain et se réparent ; que le service sert l'assaut comme une bataille, avec
une réponse figée de Chambéry ; et que `jeu/sim/MODELE.md` le décrit.

### S12 — La façon de tracer la ville compte

État : à faire

Bâtir à Chambéry change un peu les naissances et le commerce, quel que soit
l'endroit. Le propriétaire veut que le plan lui-même compte : l'économie, le rang de
la dynastie et la vie des gens.

Ce que le joueur a de plus : il éloigne la tannerie du puits, élargit une ruelle de
bois, place le marché près de la porte, et le monde lui répond.

À faire, sur le plan que le monde tient (`jeu/sim/site1400.py`, `jeu/sim/cite.py`),
un domaine par PR :

- **la vie des gens** : l'eau (un puits, une rivière, et ce qu'on y jette), la foule
  par maison, le feu qui passe d'un toit de chaume au voisin, la maladie qui suit
  l'eau sale et la foule ;
- **l'économie** : un marché, des ateliers et des greniers dont la place change ce
  qu'ils rendent (la distance à la porte, à la rivière, aux maisons) ;
- **le rang** : une église, un palais, une place qui font le Renom de la dynastie.

Chaque effet est un modificateur nommé, avec sa cause et l'endroit d'où il vient
(`jeu/data/modificateurs.toml`), ou un fait du monde (un incendie, une maladie) dont
la cause se lit. Rien ne tombe au hasard sur un bon plan aussi souvent que sur un
mauvais. Une ville dont personne ne s'occupe grandit seule, passablement, par les
gestes de l'IA. Niveau 2.

**Fini quand** deux plans de Chambéry avec les mêmes maisons, l'un bon et l'autre
mauvais, donnent en dix ans des morts, des incendies et des récoltes de marché
nettement différents, dans une preuve ; que le service dit, pour un endroit, ce qu'il
gagne et ce qu'il risque ; qu'une ville laissée seule dix ans ne se vide pas ; et que
`jeu/sim/MODELE.md` le décrit.

### S13 — La cour aime, jalouse et complote

État : à faire

Avec S6, la famille naît, se marie et meurt. Il lui manque ce qui fait raconter une
partie de Crusader Kings : des gens qui se veulent du bien ou du mal.

Ce que le joueur a de plus : un frère amer qui cherche des appuis, une épouse qu'on
aime ou qu'on évite, un conseiller qui vole, un rival qu'on peut gagner, éloigner ou
arrêter.

À faire : ce que chaque personne pense d'une autre, fait de causes nommées et datées
(un titre donné, une promesse, une humiliation, un mariage) qui s'usent ; l'amitié,
l'amour et la rivalité, qui en naissent avec les traits ; le complot, qui demande une
ambition, une rancune, des complices et une occasion, qui se découvre à des signes,
et qui échoue ou réussit par ce que le monde porte ; les réponses du joueur, comme
intentions ou comme événements à choix (`jeu/sim/evenements.py`,
`jeu/data/evenements.toml`), qu'aucune n'impose une issue. L'IA vit la même chose.
Niveau 2. Les traits et leurs effets sont dans `jeu/data/`.

La mesure à garder : une décision de famille engage des années. Au-delà de quatre
sollicitations par an en moyenne, c'est du bruit.

**Fini quand**, dans une preuve `longue` de vingt ans, des complots naissent,
échouent et réussissent, chacun avec ses causes servies ; qu'une cour bien traitée en
voit nettement moins qu'une cour négligée ; que le joueur n'est pas sollicité plus de
quatre fois par an en moyenne ; et que `jeu/sim/MODELE.md` le décrit.

## La chaîne ville

### V1 — Unity lit le monde de 1400, et Biskra est juste

État : à faire

Depuis « Les gens de 1400 » (PR #1229), Biskra a 352 habitants au bourg et 71
maisons au lieu de 33. Les tests C# et les épreuves de la ville jugent encore
l'ancienne : c'est la moitié de la nuit rouge.

Le travail est commencé : la PR #1241 (branche
`lot/1228-unity-lit-le-monde-de-1400-ses-tests-et-la-capit`) porte un plan
détaillé dont le premier pas est fait. Pars de cette branche, livre par tes
propres PR, puis ferme #1241. L'analyse de la suite est dans l'issue #1243,
familles 1 et « hors du rouge de la CI » : l'enceinte passe de ±80 à ±86 m, les
rapports de session Unity se rejouent par les `pc/epreuve_*.py` (enceinte,
passants, vie du bourg, ville 1400) et ne se retouchent jamais à la main, puis
leurs attendus suivent. Un test C# qui ne juge que la lecture tire sa référence
de la réponse figée, pour que le prochain changement du monde ne le casse plus.
Tu modifies les tests Python de `jeu/ville/tests/` et les `test_service_…` de
`jeu/sim/tests/test_monde.py` ; la chaîne simulation répare les autres.

**Fini quand** `py -m atelier unity tests` n'a aucun échec, que les tests de
`jeu/ville/tests/` et ces `test_service_…` sont verts, preuves longues comprises,
et que tu as regardé Biskra murée : le mur entoure les 71 maisons sans en toucher
une, la porte est sur la rue.

### V2 — La carte se joue d'un trait, et chaque province a son panneau

État : à faire

Le dernier joueur qui a découvert le jeu ne savait pas quoi faire d'une terre :
un clic redit l'infobulle, et des panneaux sont des pages de texte.

Ce que le joueur a de plus : il ouvre le jeu, choisit la Savoie, clique une province
et voit s'ouvrir un vrai panneau à la manière d'Europa Universalis IV : qui la tient,
ses habitants, ce qu'elle produit et mange, ses bâtiments, ses modificateurs, et des
boutons pour ce qu'il peut y faire. En haut, une barre : l'écu et le nom du pays,
grain, hommes, les jauges en icônes, la date, la pause et les vitesses. La province de
Chambéry a un bouton qui mène à la ville. Et la carte glisse de l'Irlande au Caire
sans bord noir ni terre cachée.

Pars de `3d/unity/Assets/Interface/` (`BarreDuPays`, `DossierTerritoire`,
`InfobulleDeTerre`, `SocleInterface`), des icônes inscrites dans
`assets/manifeste.json`, de `PassageALaCapitale` pour entrer en ville, et de
`docs/interface/DA.md` pour la langue visuelle. Un bouton impossible est grisé et dit
pourquoi au survol. Pas de texte qui explique les règles : le joueur découvre en
jouant. Les nombres viennent du service, arrondis comme on les lit.

**Fini quand** le parcours complet, joué par `ScenarioDUnTrait`, passe contre le vrai
service avec l'IA pour la Savoie, Byzance et un pays du Maghreb ; que les tests Unity
sont verts ; et que tes captures de la barre et du panneau, en 1920 × 1080, tiennent
la comparaison avec Europa : tout se lit d'un regard, rien ne se chevauche, aucun
panneau n'est une page de texte.

### V7 — Chambéry vit

État : à faire

Chambéry a ses maisons, ses rues, sa forêt et ses saisons, et l'on peut y bâtir. On n'y
voit personne : les chantiers montent seuls.

Ce que le joueur a de plus : des habitants qui vont de leur maison à leur travail,
portent, abattent, bâtissent, tiennent le marché ; des bêtes, des fumées, des étals
pleins ou vides selon le grenier, la nuit, le son d'une ville qui change avec la
distance ; un clic sur une maison dit qui y vit, son métier et ce qu'il mange.

Pars de `3d/unity/Assets/ForgeLocal3D/Montagne/` (`CiteDeMontagne`,
`ChantiersDeLaCite`, `CibleDeLaCite`) et de ce que Biskra sait déjà faire
(`PassantsDeLaVille`, `TrajetsDesMetiers`, `EtalDuBourg`, le civil animé de
`Desert/Civils/`). Les habits sont ceux de la montagne, et changent avec la saison.
Ce qu'on voit est une lecture du monde : une famine, un siège ou un chantier se voient
dans les rues sans règle ajoutée dans Unity. Le nombre de passants suit les habitants,
borné par les images par seconde. Sons et modèles libres de droits seulement, leur
licence notée dans `docs/NOTICE.md` ; rien à acheter.

**Fini quand** des captures à deux heures du jour et en deux saisons montrent des gens
à des activités différentes et plausibles ; qu'un chantier a ses ouvriers ; qu'une ville
affamée se distingue d'une ville nourrie ; que personne ne traverse un mur ni ne marche
sur la rivière ; que le clic sur une maison dit ses habitants ; que la ville tient 60
images par seconde au banc (`BancDuTempsDImage`) avec ses passants ; et que les tests
Unity sont verts.

### V10 — La bataille se mène en 3D

État : à faire

C'est le troisième pilier du jeu, et il n'existe qu'en prototype, dans un projet à part :
`3d/archives/citadelle-guerre/` (lis son `README.md` et sa `ROADMAP.md`). Dix mille
hommes animés y tiennent 60 images par seconde.

Ce que le joueur a de plus : quand son armée rencontre l'ennemi, il entre sur le champ de
bataille, range ses troupes d'un trait de souris, avance, tire, charge, voit une ligne
plier puis fuir, et retrouve sur la carte les hommes qui lui restent.

Le calcul est dans `jeu/sim/bataille.py` (S9), jamais dans Unity : le service dit où sont
les troupes, combien d'hommes elles ont, si elles ont peur, et reçoit les ordres. Unity
place chaque homme dans sa troupe, l'anime et fait tomber ceux que le monde a perdus,
sans saut entre deux lectures. Si S9 n'a livré que son contrat, travaille sur sa réponse
figée, et branche le vrai service avant de finir.

Reprends du prototype les soldats et le cavalier de Blender, leurs animations cuites, la
foule, la sélection, les tracés et la caméra, pas sa mêlée ni son moral. Ses paquets
Unity (`com.unity.entities`) ne sont pas dans `3d/unity` : ajoute-les, ou dessine la
foule comme la forêt de Chambéry, et dis pourquoi dans la PR. Le terrain est celui du
lieu : un relief, un bois, un cours d'eau, une saison. On entre et on sort par la carte,
et « Confier à mon capitaine » reste possible à tout moment.

**Fini quand** un scénario mène une bataille à la souris, de la carte à la carte, contre
le vrai service ; que les pertes affichées sont celles du monde ; que la même bataille
confiée au capitaine passe par le même calcul ; que 5 000 hommes tiennent 60 images par
seconde au banc ; que tes captures de haut, à mi-hauteur et au ras des rangs tiennent la
comparaison avec Total War ; et que les tests Unity sont verts.

### V5 — Chambéry se trace à la souris

État : à faire

À Chambéry, on choisit une parcelle parmi celles qui sont dessinées d'avance, et le tracé
des murs est donné. Le plaisir de Manor Lords est de tracer soi-même.

Ce que le joueur a de plus : il tire une rue qui se courbe sous la souris et suit la pente,
voit les parcelles se découper seules le long d'elle, y bâtit ses maisons, promène un
bâtiment en fantôme, le tourne et le pose, tire un mur et y perce une porte ; le prix et le
refus se disent sur place ; il annule un chantier qu'il regrette.

Pars des outils de Chambéry (`PlanDeConstruction`, `FeuilletDesTravaux`,
`CibleDeLaCite`), de ceux du désert (`DesertRoadTool`, `TraceDeParcelle`,
`PoseDeBatiment`) et des intentions du monde : `tracer_route`, `decouper_parcelle`,
`poser_batiment`, `tracer_enceinte`, `batir_sur_un_lot`, `agrandir_la_ville`
(`jeu/sim/plan.py`, `jeu/sim/cite.py`). Une rue courbe, un lot né d'une rue et un mur libre
sur un site en pente demandent des règles du monde : écris-les dans `jeu/sim/`, l'IA bâtit
par le même chemin. Un mur tracé doit pouvoir servir de rempart à l'assaut (S11). Rien
n'est dessiné comme bâti avant que le monde l'ait accepté. Tout se fait à la souris, sans
touche à connaître.

**Fini quand** un scénario trace une rue courbe en pente, y découpe des parcelles, bâtit
deux maisons, tire un mur avec une porte, annule un chantier, et voit le reste fini, contre
le vrai service ; que chaque refus se voit à l'endroit du curseur ; que les kilos du chantier
annulé ont tous une destination ; que les tests Python et Unity sont verts ; et que les
captures tiennent la comparaison avec Manor Lords.

### V4 — Une guerre se mène depuis la carte, jusqu'à la paix

État : à faire

Ce que le joueur a de plus : un panneau du pays par onglets (la cour, l'économie, l'armée,
la diplomatie) avec des chiffres mis en avant ; à droite, la liste de ses armées, sièges et
chantiers, qui mène au lieu d'un clic ; ses armées sélectionnées d'un clic, un clic droit
pour marcher, la route et les jours affichés avant de confirmer ; un siège qui montre son
avancement ; un écran de paix où il compose et reçoit des termes, avec ce que l'autre en
pense.

Pars de `DossierPays`, `DossierMaison`, `DossierGuerre`, `CarteDeLaGuerre` et des gestes
que le service accepte déjà ; ne refais pas ce qui marche. La raison des guerres est servie
par `/guerres`, la paix par ce que S3 a livré, la rencontre de deux armées par S9 : elle
ouvre la bataille (V10). Un onglet dont le monde ne sert encore rien ne s'affiche pas. Même
langue visuelle et mêmes règles que V2.

**Fini quand** un scénario joue la Savoie, déclare une guerre pour une raison servie, lève
une armée, la fait marcher, assiège une place et signe une paix, à la souris seule et contre
le vrai service ; que les captures tiennent la comparaison avec Europa ; et que les tests
Unity sont verts.

### V12 — Le siège de Chambéry se joue dans ses murs

État : à faire

C'est le moment qui réunit les trois piliers : l'ennemi attaque la ville que le joueur a
bâtie.

Ce que le joueur a de plus : il voit le camp ennemi s'installer dans sa vallée, place ses
hommes sur ses propres murs, défend une porte, une brèche, une rue ; le lendemain, il
retrouve sa ville avec ses plaies et la répare. À l'inverse, il donne l'assaut à une ville
ennemie.

Pars de la ville (`CiteDeMontagne`, avec ce que le joueur y a bâti et tracé), de la bataille
(V10) et du calcul de S11. Les hommes montent aux échelles, tiennent le chemin de ronde,
passent les portes et combattent dans les rues sans traverser une maison. Un mur percé, une
porte brisée et une maison brûlée se voient, pendant l'assaut puis dans la ville, tant que le
monde les dit abîmés. Le destin d'une pierre après l'autre reste dehors : un pan de mur tombe
en bloc. Les habitants se cachent ou fuient. L'hiver compte dans l'image comme dans le calcul.

**Fini quand** un scénario défend Chambéry à la souris contre un assaut du vrai service, puis
le perd avec un mur de moins ; que la brèche est au même endroit dans la bataille, dans la
ville du lendemain et dans `/cite` ; que l'assaut tient 60 images par seconde au banc avec
2 500 hommes de chaque côté ; que tes captures sont regardées une à une ; et que les tests
Unity sont verts.

### V11 — La famille a des visages

État : à faire

Les personnes du monde n'existent à l'écran que par leur nom.

Ce que le joueur a de plus : un écran de sa dynastie à la manière de Crusader Kings : le
visage de chacun, son âge, ses traits, sa santé, ce qu'il pense du chef ; un arbre de famille
qu'on parcourt ; un mariage qu'on compose en voyant le parti, la dot et ce qu'il change ; un
conseil dont on change les places ; une succession annoncée avant qu'elle arrive ; et, à la
mort du chef, un moment qui la raconte.

Pars de ce que servent `/maison` et `/maisons` et de ce que S6 et S13 ont livré ; ce que le
monde ne sert pas encore ne s'affiche pas. Le portrait se compose : un visage stable, propre
à la personne, qui tient de ses parents, vieillit et porte l'habit de son rang et de son
pays. Les références sont dans `docs/direction-artistique/03_personnages/`. Rien à acheter,
rien sous droits, licences dans `docs/NOTICE.md`. Essaie deux façons de faire les visages sur
la famille de Savoie, garde la meilleure et montre les deux dans la PR : le propriétaire
juge à l'œil. Même langue visuelle que V2.

**Fini quand** Amédée VIII, Marie de Bourgogne et trente autres personnes de 1400 ont un
visage qu'on distingue et qu'on reconnaît d'un écran à l'autre, à vingt ans comme à soixante ;
qu'un scénario marie un enfant, change un conseiller et passe une succession contre le vrai
service ; que les captures tiennent la comparaison avec Crusader Kings ; et que les tests
Unity sont verts.

### V6 — Le monde prévient, et la partie se garde

État : à faire

Ce que le joueur a de plus : des alertes en haut de l'écran (famine, grenier vide, siège,
guerre déclarée, offre de paix, naissance, complot) et un fil de nouvelles, qui mènent d'un
clic au lieu ou à la personne ; un écran d'événement avec ses deux ou trois choix et leurs
effets ; un menu qui sauve, reprend et quitte, et un accueil qui propose d'abord de reprendre
la dernière partie.

Pars de ce que le service sert déjà (`/evenement`, `/guerres`, `/modificateurs`) et des
sauvegardes de S10 ; écris toi-même dans `jeu/` les nouvelles qui manquent au service. Dix
alertes ne couvrent pas la carte : elles se rangent par gravité et se taisent quand leur
cause cesse. Elles se lisent aussi en ville et ne coupent pas une bataille. Quitter ne perd
jamais plus d'un mois de jeu.

**Fini quand** un scénario ouvre une alerte et arrive au bon lieu, répond à un événement,
sauve, quitte, reprend et retrouve le même jour, la même ville et la même vue ; que rien ne
s'empile après un an de jeu ; et que captures et tests Unity sont bons.

## Ce qui attend

Dans cet ordre, dès qu'une place se libère. Leur clé leur reste.

- **S4 — Le monde tient dix ans sans joueur.** La première à reprendre : une soirée
  de Savoie traverse des années, et les grandes villes se vident encore tant que leur
  arrière-pays ne les nourrit pas.
- **S5 — L'argent circule** : la monnaie, les prix, l'impôt, la solde, la dette.
- **S7 — Les alliés et les voisins comptent** : l'opinion entre pays, l'alliance, l'appel
  aux armes.
- **V13 — Une deuxième ville de Savoie** : son plan se calcule d'après le relief, l'eau, les
  routes et les habitants, et l'on passe d'une ville à l'autre sans revenir par la carte.
  C'est la preuve que « toutes mes villes » se tient.
- **V8 — Une ville d'Occident**, avec le pays qui suivra la Savoie. V9 en a déjà
  fait une bonne part, à reprendre et non à refaire. Le moteur lit tout site posé
  dans `jeu/data/sites/` (`site1400.py`) et y bâtit par les mêmes gestes
  (`cite.py`, `cite.toml`) ; les maisons à colombages, les murs, la rivière, les
  champs, les bois et les saisons sont dans
  `3d/unity/Assets/ForgeLocal3D/Montagne/`, leurs pièces et le dessin du site dans
  `3d/local3d/montagne/`. Reste le site de Bar-le-Duc, et ce qui est encore propre
  à Chambéry : l'altitude du sol et l'image des montagnes au loin.
- **V3 — Biskra en entier** : la ville du désert reste jouable et juste (V1), et n'avance
  plus d'ici là.

Les prompts déjà écrits de S4, S5, S7, V3 et V8 se relisent par
`git show c1a5e271:CAP.md`, à adapter à la vision d'aujourd'hui.

Livrées, clés à ne plus prendre : S1 (la nuit de 1400), S2 (l'Europe n'est pas toute en
guerre), et V9, le nom donné hors de cette feuille à la cité de Chambéry (PR #1250 à
#1254 et #1256). Une fonctionnalité neuve prend S14 ou V14, puis la suite.
