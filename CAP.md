# CAP — la feuille de route

Ce que le jeu doit devenir : [docs/VISION.md](docs/VISION.md). Ce fichier dit
ce qu'on fait maintenant et dans quel ordre. Deux chaînes l'exécutent chaque
jour, en parallèle et en mode direct ([docs/WORKFLOW.md](docs/WORKFLOW.md)) :

- **la chaîne simulation** (S, sur le VPS) fait le monde, dans `jeu/` ;
- **la chaîne ville** (V, sur le PC) fait tout Unity, en alternant une
  fonctionnalité de ville et une de carte ou d'interface.

Chacune prend sa première fonctionnalité « à faire », la mène jusqu'à son
« Fini quand », et change sa ligne d'état. Le dimanche, la feuille se met à
jour seule. **Pour changer le cap, change ce fichier** : l'ordre, un prompt,
une fonctionnalité de plus. Une chaîne lit la version de master à chaque
passage ; une session déjà ouverte garde le prompt qu'elle a reçu.

Une fonctionnalité s'écrit ainsi, et `python3 -m atelier feuille` dit si elle
se lit : un titre `### S1 — …`, une ligne `État : à faire` (ou `livrée`), puis
le prompt que reçoit la session.

## Ce qui guide l'ordre

- **La qualité avant l'étendue.** Un écran se juge à l'œil contre Europa
  Universalis IV, la ville contre Manor Lords.
- **Le jeu est aujourd'hui** une carte de 1400 qu'on parcourt, un pays qu'on
  choisit, un temps qu'on lance, une guerre qu'on déclare et un siège qu'on
  mène, et une seule ville qu'on ouvre, Biskra. Il lui manque la paix,
  l'argent, la dynastie, une interface d'Europa et une ville où l'on a envie de
  rester.

## La chaîne simulation

### S1 — Le monde de 1400 passe ses preuves de nuit

État : à faire

La nuit (`nuit.yml`) est rouge depuis que « Les gens de 1400 » (PR #1229) a
changé la ration, le rendement, les bras et la population. Des preuves longues
jugent encore le monde d'avant, où le premier mois avait faim. L'analyse
complète est dans l'issue #1243, famille 2 ; la chaîne ville répare la famille
de Biskra, n'y touche pas.

À réparer : `test_survie.py` (`test_grenier_formule_et_contre_epreuves`,
`test_la_survie_repond_a_la_mortalite`), `test_lieux.py`
(`test_metiers_lus_a_l_amorcage_bras_calibres`), `test_guerre.py`
(`test_les_habitants_se_conservent_de_la_levee_au_renvoi`) dans `jeu/sim/tests/`,
et `test_les_champs_mobiles_sont_mesures_et_pas_declares` dans
`jeu/vues/chronique/tests/`. Le monde mange désormais à sa faim : chaque preuve
retrouve sa cause en posant une disette (`jeu/sim/tests/disette.py`), aussi
stricte qu'avant. Aucun seuil baissé, aucune assertion retirée, aucun test
sauté, aucune règle du monde changée.

**Fini quand** ces cinq tests sont verts, chacun avec sa contre-épreuve vue
rouge, et qu'une nuit relancée à la main (`gh workflow run nuit.yml`) n'a plus
de rouge hors de `ville/` et des `test_service_…` de `test_monde.py`.

### S2 — L'Europe de 1400 n'est pas toute en guerre

État : à faire

Aujourd'hui, dès l'été 1400, presque toute l'Europe est en guerre : dans
`jeu/sim/ia.py`, `_propositions_de_guerre` n'a qu'une règle, attaquer la place
voisine dès qu'on a une caserne et un grenier plein, sans raison, sans trêve,
sans égard pour son suzerain.

Ce que le joueur a de plus : quand il laisse filer 1400, il voit les guerres que
l'histoire connaît (le blocus de Constantinople, Milan contre Florence), la
trêve entre la France et l'Angleterre, et une ou deux guerres nées du jeu. Un
clic sur une guerre en dit la raison.

À faire : une table sourcée des guerres et des trêves au 1er janvier 1400 dans
`jeu/data/` (niveau 1 ; elle pose un fait, jamais son issue) ; pour l'IA comme
pour le joueur, une guerre demande une raison que le monde sert dans
`/guerres`, jamais contre son suzerain, son vassal ou un membre du même
ensemble ; des années de paix entre deux guerres ; des armées à l'échelle de
1400 : quelques milliers d'hommes pour un duché, dix à vingt mille pour un grand
royaume (niveau 2, réglé dans `jeu/data/guerre.toml`). Mets à jour « La guerre »
et « Les décisions et les gestes de l'IA » de `jeu/sim/MODELE.md`.

**Fini quand**, graine 0, IA active et sans joueur, au jour 243 il y a au plus
une dizaine de guerres, chacune avec sa raison servie, aucune armée au-dessus de
la borne des données (une preuve `longue` le garde), et que l'issue #1221 n'a
plus rien d'ouvert.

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

### S4 — Le monde tient dix ans sans joueur

État : à faire

Ce que le joueur a de plus : il lance le jeu en observateur, laisse filer dix
ans, et lit une histoire plausible.

Pars d'une mesure : dix ans, graines 0 et 1, avec l'IA, sur GitHub (la nuit), pas
sur le VPS. Relève chaque année la population par région, les dix plus grandes
villes, les famines, les guerres et leur durée, les pays disparus, les maisons
qui ne décident plus rien. Corrige les causes dans le moteur ou dans
`jeu/data/`, une par PR, de la plus visible à la moins visible ; ne pose jamais
un plancher qui cacherait la cause. Attention connue : les grandes villes se
vident tant que leur arrière-pays ne les nourrit pas.

**Fini quand** une preuve `longue` de dix ans garde, pour les deux graines : la
population de chaque grande région à moins de 15 % de son départ hors famine
nommée, neuf des dix plus grandes villes encore parmi les vingt premières,
aucune maison muette pendant un an, entre deux et vingt guerres en cours à tout
moment ; et que le jour du monde avec l'IA reste sous 100 ms (`chronometre`).

### S5 — L'argent circule

État : à faire

Le moteur ne connaît que le grain et les marchandises. La vision veut une
monnaie physique : elle s'extrait, se frappe, circule, se prête.

Ce que le joueur a de plus : son pays a un trésor en pièces, des recettes et des
dépenses par mois, un impôt qu'il règle, une solde à payer, un emprunt possible ;
le prix du grain monte quand il manque.

À faire, dans cet ordre, un pas jouable par PR : l'argent des mines devient des
pièces, avec leur origine et leur place ; un prix du grain par lieu, né de
l'offre et de la demande, que l'IA lit aussi ; l'impôt en pièces à côté de la
part en grain ; la solde des armées et le coût des chantiers ; l'emprunt et la
dette. Aucune pièce ne naît ni ne disparaît hors d'une cause nommée : une preuve
de conservation le garde, comme pour les kilos. Chiffres dans `jeu/data/`,
niveau 1 pour l'ordre de grandeur des frappes et des prix de 1400, niveau 2 pour
le reste. L'IA fait les mêmes gestes que le joueur.

**Fini quand** la conservation des pièces tient sur un an avec l'IA, qu'un pays
trop endetté en subit les suites dans le monde, que le service sert le trésor, le
détail du mois et les prix, et que `jeu/sim/MODELE.md` a son chapitre.

### S6 — La dynastie vit

État : à faire

Les maisons ont des personnes (`jeu/sim/personnages.py`, les familles de 1400)
et une loi de succession, mais peu de gestes.

Ce que le joueur a de plus : il marie ses enfants, nomme son conseil, choisit
l'éducation d'un héritier, change sa loi de succession ; à la mort du souverain,
il joue l'héritier, et un partage ou une succession contestée peut lui coûter
des terres.

Commence par lire ce qui existe, et ne refais rien. Puis : le mariage comme
intention entre deux maisons, avec sa dot et le lien qu'il crée ; le conseil,
trois places tenues par des personnes du monde, dont les compétences remplissent
la Plume, le Sceau et l'Épée ; l'éducation et les traits qui changent ces
compétences ; la succession jouée jusqu'au bout, avec le Droit qui bouge et le
prétendant qui peut avoir une raison de guerre (S2). L'IA marie, nomme et hérite
par les mêmes intentions.

**Fini quand** une preuve `longue` de vingt ans voit des mariages, des morts, des
successions et au moins une terre passée par héritage, sans maison figée, que
chaque geste est servi et refusé avec sa raison, et que `jeu/sim/MODELE.md` le
décrit.

### S7 — Les alliés et les voisins comptent

État : à faire

Ce que le joueur a de plus : il voit ce que chaque pays pense de lui et
pourquoi, s'allie, appelle ses alliés à la guerre, réclame un hommage, insulte ou
apaise un voisin.

À faire : une opinion entre pays, faite de causes nommées et datées du monde
(guerre, mariage, hommage, terre prise, grain envoyé), qui s'usent ; l'alliance,
la garantie et l'appel aux armes comme intentions qui coûtent le Sceau ou le
Renom ; un allié qui refuse perd du Renom ; l'IA qui choisit ses alliés contre
ce qui la menace. Niveau 2, chiffres dans `jeu/data/`. L'opinion et ses causes
sont servies ligne par ligne, comme un modificateur.

**Fini quand** une guerre entraîne un allié dans une preuve avec l'IA, qu'aucun
pays n'est allié aux deux camps d'une même guerre, qu'aucune alliance ne réunit
toute l'Europe après dix ans, et que `jeu/sim/MODELE.md` le décrit.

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

Ce que le joueur a de plus : il glisse de l'Irlande au Caire sans bord noir ni
terre cachée, clique une province et voit s'ouvrir un vrai panneau à la manière
d'Europa Universalis IV : qui la tient, ses habitants, ce qu'elle produit et
mange, ses bâtiments, ses modificateurs, et des boutons pour ce qu'il peut y
faire. En haut, une barre : l'écu et le nom du pays, grain, hommes, les jauges en
icônes, la date, la pause et les vitesses.

Pars de `3d/unity/Assets/Interface/` (`BarreDuPays`, `DossierTerritoire`,
`InfobulleDeTerre`, `SocleInterface`), des icônes inscrites dans
`assets/manifeste.json`, et de `docs/interface/DA.md` pour la langue visuelle.
Un bouton impossible est grisé et dit pourquoi au survol. Pas de texte qui
explique les règles : le joueur découvre en jouant. Les nombres viennent du
service, arrondis comme on les lit. Reprends aussi ce que l'issue #1223
demandait : le parcours complet, joué par `ScenarioDUnTrait`, pour Bar, Byzance
et un pays du Maghreb.

**Fini quand** le scénario du parcours passe contre le vrai service avec l'IA,
que les tests Unity sont verts, et que tes captures de la barre et du panneau, en
1920 × 1080, tiennent la comparaison avec Europa : tout se lit d'un regard, rien
ne se chevauche, aucun panneau n'est une page de texte.

### V3 — La ville existe en entier

État : à faire

Biskra est aujourd'hui quelques maisons du kit sur des dunes, sans rue nette ni
vie. Le modèle est Manor Lords.

Ce que le joueur a de plus : il entre dans une vraie petite ville. Autant de
maisons que de foyers, le long de rues dessinées, des cours et des murets, un
marché, un puits, un grenier, des jardins et des champs autour, une palmeraie,
l'enceinte et ses portes ; une caméra libre qui descend au niveau de la rue et
remonte sans traverser les murs ; une lumière qui suit l'heure.

Le plan de la ville est une donnée du moteur (`jeu/sim/ville1400.py`, `/plan`) :
s'il lui manque un marché, des champs ou des jardins, ajoute-les là, puis
dessine-les. Dessine avec le kit du désert et ses packs (`Assets/Vendor/`, jamais
dans git), en regroupant ce qui se répète. Mesure les images par seconde
(`BancDuTempsDImage`).

**Fini quand** la ville a autant de maisons que le service le dit, que les
captures de haut, à mi-hauteur et dans la rue montrent une ville dense et lisible
sans objet flottant, coupé ou superposé, qu'elle tient 60 images par seconde en
1920 × 1080 sur ce PC, et que les tests Unity sont verts.

### V4 — Le pays et ses armées se mènent depuis la carte

État : à faire

Ce que le joueur a de plus : un panneau du pays par onglets (la cour,
l'économie, l'armée, la diplomatie) avec des chiffres mis en avant ; à droite, la
liste de ses armées, sièges et chantiers, qui mène au lieu d'un clic ; ses armées
sélectionnées d'un clic, un clic droit pour marcher, la route et les jours
affichés avant de confirmer ; un siège qui montre son avancement.

Pars de `DossierPays`, `DossierMaison`, `DossierGuerre`, `CarteDeLaGuerre` et des
gestes que le service accepte déjà ; ne refais pas ce qui marche. Un onglet dont
le monde ne sert encore rien ne s'affiche pas. Si la chaîne simulation a livré la
raison des guerres (S2) ou la paix (S3), montre-les ici. Même langue visuelle et
mêmes règles que V2.

**Fini quand** un scénario de capture lève une armée, la fait marcher et assiège
une place, à la souris seule, contre le vrai service, que les captures tiennent
la comparaison avec Europa, et que les tests Unity sont verts.

### V5 — La ville se bâtit à la souris

État : à faire

Ce que le joueur a de plus : il tire une rue qui se courbe sous la souris, voit
les parcelles se découper seules le long d'elle, choisit un bâtiment, le promène
en fantôme, le tourne, le pose ; le prix et le refus se disent sur place, et le
chantier monte étape par étape avec ses ouvriers.

Pars de `OutilsDeLaVille`, `DesertRoadTool`, `TraceDeParcelle`, `PoseDeBatiment`
et des intentions `tracer_route`, `decouper_parcelle`, `poser_batiment`,
`tracer_enceinte`. Une rue courbe demande une règle du monde : écris-la dans
`jeu/sim/`, l'IA bâtit par le même chemin. Rien n'est dessiné comme bâti avant
que le monde l'ait accepté. Tout se fait à la souris, sans touche à connaître, et
s'annule.

**Fini quand** un scénario trace une rue courbe, y découpe des parcelles, pose
une maison et un atelier et les voit finis, contre le vrai service, que chaque
refus se voit à l'endroit du curseur, que les tests Python et Unity sont verts,
et que les captures tiennent la comparaison avec Manor Lords.

### V6 — Le monde prévient, et la paix se signe

État : à faire

Ce que le joueur a de plus : des alertes en haut de l'écran (famine, grenier
vide, siège, guerre déclarée, offre de paix) et un fil de nouvelles, qui mènent au
lieu d'un clic ; un écran de paix où il compose et reçoit des termes ; un écran
d'événement avec ses deux ou trois choix et leurs effets.

Pars de ce que le service sert déjà (`/evenement`, `/guerres`, `/modificateurs`)
et de ce que S3 a livré ; si la paix n'est pas encore dans le moteur, livre les
alertes, les nouvelles et les événements, et écris toi-même dans `jeu/` les
nouvelles qui manquent au service. Dix alertes ne couvrent pas la carte : elles se
rangent par gravité et se taisent quand leur cause cesse.

**Fini quand** un scénario ouvre une alerte et arrive au bon lieu, répond à un
événement et, si S3 est livrée, signe une paix, que rien ne s'empile après un an
de jeu, et que captures et tests Unity sont bons.

### V7 — La ville vit

État : à faire

Ce que le joueur a de plus : des habitants qui vont de leur maison à leur
travail, portent, bâtissent, tiennent le marché ; des bêtes, des fumées, des
étals pleins ou vides selon le grenier, la nuit et les saisons, le son d'une ville
qui change avec la distance ; un clic sur une maison dit qui y vit, son métier et
ce qu'il mange.

Pars de `PassantsDeLaVille`, `TrajetsDesMetiers`, `VieDuBourg` et `EtalDuBourg`.
Ce qu'on voit est une lecture du monde : une famine se voit dans les rues sans
règle ajoutée dans Unity. Le nombre de passants suit les habitants, borné par
les images par seconde. Sons et modèles libres de droits seulement, leur licence
notée dans `docs/NOTICE.md` ; rien à acheter.

**Fini quand** deux captures à deux heures du jour montrent des gens à des
activités différentes et plausibles, qu'une ville affamée se distingue d'une ville
nourrie, que le clic sur une maison dit ses habitants, et que la ville tient
60 images par seconde avec ses passants.

### V8 — Une ville d'Occident

État : à faire

Une seule capitale se visite, au Sahara. Un joueur qui choisit la France, Bar ou
Florence n'a pas de ville. Le dépôt a pourtant 24 maisons à colombages, un
grenier, une forge et une porte fortifiée
(`3d/unity/Assets/ForgeLocal3D/Catalogue1400/`), jamais posés dans une ville.

Ce que le joueur a de plus : il choisit le duché de Bar, clique « Entrer dans la
ville », et découvre Bar-le-Duc : des rues de maisons à colombages mitoyennes,
une place, une église, des murs, une rivière, des champs et des bois. Tout ce
qu'il sait faire à Biskra, il le fait ici.

À faire : le plan d'une ville d'Occident dans `jeu/sim/ville1400.py`, déduit du
relief et des habitants comme celui de Biskra ; un kit d'Occident à côté de celui
du désert, choisi par la région du monde ; les modèles qui manquent, faits par
Blender (`3d/local3d/`) ; un sol, une végétation et une lumière d'Europe du Nord.
Bar d'abord, puis toute capitale de la même région dont le plan se génère sans
défaut.

**Fini quand** Bar-le-Duc se visite et se bâtit avec les outils de V5, que ses
captures tiennent la comparaison avec Manor Lords, que trois autres capitales
d'Occident s'ouvrent, que la ville tient 60 images par seconde, et que Biskra n'a
pas changé.
