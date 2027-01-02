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
| Chambéry se visite et se bâtit | la ville se dresse, se bâtit maison par maison, agrandit son château et vit de ses métiers, du grain au pain et du fer aux outils ; ses habitants vont au travail que le monde leur donne ; un livre dit ce qui y manque et pourquoi, trois consignes la font tourner sans nous, et elle prévient du feu et de la fièvre ; ses rues sont données d'avance | V14, V5 |
| le plan de la ville compte | l'eau, la foule, la fièvre, le feu et les chemins suivent le plan : en dix ans, un mauvais plan voit brûler des centaines de maisons et finit avec près de deux mille habitants de moins qu'un bon ; cinq vues le montrent, et chaque place dit ce qu'elle vaut avant qu'on y bâtisse ; une belle ville ne fait encore rien au rang de sa maison | V5, V15 |
| la carte se comprend | un écran de gestion en icônes : le jour, la saison et le ciel, des alertes qui mènent au lieu, un volet pour le pays, son grain, ses terres, ses armées, sa diplomatie, sa famille et son conseil, un panneau par province ; personne n'y a encore de visage | V11 |
| des voisins à sa taille | Genève, Sion, Saluces et le Montferrat sont là, avec trois vassaux qui ont un nom | S8 |
| un pays à gouverner | un trésor, un impôt, une cour, des péages, des foires, des prêts et des terres à vendre ; des voisins qui estiment ou craignent la Savoie, des alliances et des garanties ; un arbre de missions, du comté au royaume, et des provinces qui se bâtissent et se spécialisent ; des vassaux qui ont leur humeur, que l'on ménage ou que l'on presse, qui refusent leurs devoirs, se révoltent et cherchent un autre maître ; une noblesse, des villes et un clergé que l'on gagne par des privilèges, et qui aident ou bloquent ; quinze lois payées en Plume, en Sceau ou en Épée, et des requêtes à trancher ; un conseil de trois personnes, que l'on paie chaque mois ; des intrigues à mener en secret chez les autres, pour un droit sur une terre, une alliance à défaire, un vassal ou un prétendant à soutenir, et ce qu'il en coûte d'être découvert ; un titre de duc, puis de roi, à demander ; un empereur que ses électeurs choisissent, et que l'on peut devenir ; deux papes entre lesquels choisir, l'excommunication à craindre et des conciles à suivre ou non ; il y manque l'avis du propriétaire | S15, menée en direct |
| une économie qui vit | seul le grain se consomme, voyage et a un prix hors de Chambéry ; presque tous les habitants sont paysans, et les courants des marchands sont écrits à la main, en florins, sans un kilo | S16, menée en direct |
| une guerre qui commence et finit | dans le monde et à l'écran : la raison, la levée, la marche au clic droit, la bataille que l'on mène ou que l'on confie à son capitaine, le siège, la paix que l'on compose ou que l'on reçoit ; en quatre ans, une seule bataille se livre | S4 |
| la bataille et le siège en 3D | une armée se mène en rase campagne, troupe par troupe, et chaque homme se voit ; Chambéry voit l'ennemi camper dans sa vallée, se défend sur ses murs, à ses portes et dans ses rues, et garde ses plaies jusqu'à ce qu'on les répare ; une ville ennemie se prend par ses brèches, ses portes et ses échelles ; il y manque l'avis du propriétaire | la bataille, menée en direct |
| une famille qui vit | des personnes qui naissent, s'instruisent, se marient, gouvernent et meurent, avec leurs talents et leur caractère ; une page dit qui succédera, une autre où marier et par qui faire élever chacun ; le chef mène son armée et peut y mourir ; la cour n'aime, ne jalouse ni ne complote encore, et nul n'a de visage | S13, V11 |
| une partie qui se garde | rien : quitter, c'est tout perdre | S10, V6 |
| un monde qui tient la soirée | en quatre ans, les habitants se gardent et les grandes villes perdent de 3 à 19 % ; onze guerres finissent par un traité, dont deux cèdent une terre, et une seule bataille se livre | S4 |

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

**Elle finit S4, puis s'arrête.** S16, « Une économie vivante », se mène en direct et change le monde de fond en
comble (décision 93 de [docs/VISION.md](docs/VISION.md)) : tant qu'elle n'est pas livrée, la mise à jour du
dimanche n'ajoute aucune fonctionnalité ici.

### S14 — La nuit est verte, et le reste quand le monde change

État : livrée

C'est une réparation, à faire en un jour au plus : elle passe devant parce que chaque
fonctionnalité de cette feuille change le monde et que la nuit doit pouvoir la juger.

La nuit jouée sur master le 27 décembre (6fe4c290) est rouge de trois tests, tous dans
`jeu/sim/tests/test_prelevement.py` : `test_modele_calibration_de_la_part_coutumiere`, ses
deux cas, et `test_modele_calibration_active`. `MODELE.md` y cite des populations à l'habitant
près : il attend 65 062 046 habitants après un an, le monde en rend 65 063 650. La mesure date
sans doute d'avant que les batailles n'entrent. Les empreintes de la graine 42, rouges la nuit
d'avant, sont réparées (#1280).

Aucune règle du jeu n'est cassée : c'est la preuve qui est mal faite. Elle recopie un relevé
que tout changement du monde périme, deux de ses mondes ne se jouent plus
(`BRAS_AUX_CHAMPS_PAR_KM2` à 0,1 ; aucun départ), et la règle qu'elle garde ne tient qu'à
quelques centaines d'habitants.

Ce que le joueur a de plus : rien à l'écran ; un monde dont les longues preuves disent vrai.

À faire :

- retirer la référence historique et celle sans départs, dans le test comme dans
  `MODELE.md` ; la part coutumière se juge sur le monde livré, par une règle qui a de la
  marge et que sa contre-épreuve fait échouer ;
- relire les autres preuves qui rejouent les bras à 0,1 (`test_foyers.py`, `test_lieux.py`)
  et les calibrages mesurés sur le monde de `jeu/sim/tests/amorcage_d_avant.py` : les ramener
  au monde livré. Ce décor reste permis à qui a besoin d'une faim précoce, et aux réponses
  figées du pont ;
- un nombre mesuré que `MODELE.md` cite et qu'un test recherche au chiffre près devient une
  borne ou une direction, sauf s'il est une donnée. Les empreintes du monde restent : elles
  gardent le déterminisme.

Rien ne change dans le moteur ni dans `jeu/data/`. Les tests changés sont dits dans la PR,
aussi stricts qu'avant. La suite entière ne se joue pas sur le VPS : relance la nuit par
`gh workflow run nuit.yml --ref master` après ta fusion, elle dure un peu plus d'une heure.

**Fini quand** une nuit entière est verte sur master, fusion comprise ; qu'aucun test ne
remplace plus `BRAS_AUX_CHAMPS_PAR_KM2` pour rejouer un ancien monde ; et que la preuve de
la part coutumière échoue avec une part de 0,10 et passe quand la population du monde bouge
d'un millième.

### S8 — La Savoie de 1400 et ses voisins

État : livrée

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

État : livrée

Rien ne garde une partie : fermer le jeu, c'est la perdre. Une dynastie sur cinq
siècles ne se joue pas en une fois.

Ce que le joueur a de plus : il quitte quand il veut et retrouve le lendemain le
même monde, au même jour, avec sa ville, ses guerres et sa famille.

`World.to_dict()` (`jeu/sim/world.py`) écrit l'état mais rien ne le relit. Fais d'abord
l'inventaire de ce qui en est absent : aujourd'hui les intentions en attente, les flux, la
graine des villes, les revendications, les liens des maisons, les routes et les dus des
lieux, les ancres des bourgs, les populations d'amorçage, les stocks de mer et les restes de
chantier du jour. S'y ajoutent l'état du hasard (`rng`), le relevé que l'IA relit
(`releve`) et la vitesse, tenus par `jeu/sim/service.py`. Ce qui se recalcule à l'identique
depuis la carte ne se sauve pas, et tu le prouves. `to_dict()` nourrit les empreintes des
tests : la sauvegarde est un document à part, qui ne change pas ses octets. À livrer :
sauver, lister, reprendre et effacer par le service, une sauvegarde automatique
régulière qui ne retient pas le jeu, l'écriture d'un fichier entier ou rien si la
machine s'arrête, et des parties rangées dans le dossier du joueur, jamais dans le
dépôt. Un fichier porte sa version ; une version que le jeu ne sait plus lire est
refusée par une phrase claire, jamais lue de travers. L'écran est dans V6.

**Fini quand** un monde sauvé, relu et joué trente jours est identique, octet pour
octet, au même monde joué sans arrêt, avec l'IA, un chantier, un siège, une armée en
marche, une proposition de paix sans réponse, une maison brûlée et une bataille du
joueur ouverte ; qu'un champ d'état ajouté et oublié dans la sauvegarde fait échouer un
test ; qu'un fichier coupé en deux est refusé sans abîmer les autres ; et que sauver et
relire prennent chacun moins de cinq secondes.

### S6 — La dynastie vit

État : livrée

Les maisons ont des personnes et leurs liens de famille (`jeu/sim/personnages.py`,
`jeu/data/personnages-1400.json`), mais personne ne naît, ne vieillit ni ne meurt :
le comte Amédée VIII a seize ans pour toujours. Le tick ne les lit pas, et le service ne
les sert nulle part, sauf le chef d'un camp de bataille.

Ce que le joueur a de plus : ses enfants naissent, grandissent et tombent malades,
il les marie, choisit qui les élève, nomme son conseil ; quand le chef meurt, il
joue l'héritier, et une succession mal préparée peut lui coûter des terres.

S15 avance en direct au même moment, dans les mêmes fichiers (`jauges.py`, `raisons.py`,
`ia.py`, `intentions.py`, `service.py`) : regarde `gh pr list`, livre par petites PR et reprends
master souvent. L'argent, l'opinion entre pays, les alliances et les privilèges sont à elle. S'ils
sont déjà dans master, la dot se paie aussi en pièces et un mariage pose une cause d'opinion entre
les deux pays ; sinon, laisse-les-lui.

Lis d'abord ce qui existe, et ne refais rien. Livre dans ta première PR le contrat de la
famille : ce que le service sert d'une personne (nom, âge, sexe, parents, conjoint, enfants,
traits, compétences, santé, charge), d'une maison entière et des partis à marier, avec la
réponse figée de la Savoie à côté des autres
(`3d/unity/Assets/ForgeLocal3D/Pont/Tests/`) : la chaîne ville en fera l'écran (V11).
Puis, un pas jouable par PR :

- l'âge, la santé, la naissance et la mort, avec leur cause ; les personnes ont des
  traits et des compétences qui viennent de leurs parents et de leur éducation. Les
  compétences d'un chef sont aujourd'hui tirées de son identifiant
  (`jauges.competences`) : elles deviennent les siennes ;
- le mariage, intention entre deux maisons, avec sa dot en grain ou en terre et le lien
  qu'il crée ;
- le conseil, trois places tenues par des personnes du monde, dont les compétences
  remplissent la Plume, le Sceau et l'Épée (`jeu/sim/jauges.py`) ;
- la loi de succession, le partage, le prétendant qui devient une raison de guerre
  (`jeu/sim/raisons.py`), le Droit, que rien ne fait bouger de lui-même aujourd'hui. Une
  succession contestée ouvre un événement à choix (`jeu/sim/evenements.py`, qui ne connaît
  que la famine) ;
- le chef mène son armée s'il y est (`jeu/sim/rencontres.py`) : il peut être blessé ou tué
  à la bataille.

L'IA marie, nomme, élève et hérite par les mêmes intentions. Les personnes de 1400
et leurs dates sont de niveau 1 ; ce qui arrive après le premier jour naît du jeu,
de niveau 2, et aucune mort ni naissance de l'histoire n'est programmée. Les hasards de la
famille ont leur propre tirage, comme ceux des villes (`graine_des_villes`) : la récolte
d'un monde ne change pas parce qu'un enfant y naît. Les amours, les rivaux et les complots
sont dans S13.

**Fini quand** une preuve `longue` de vingt ans, jouée une seule fois pour toutes ses
questions, voit dans plusieurs maisons des naissances, des mariages, des morts, des
successions et au moins une terre passée par héritage, sans maison figée ni famille éteinte
partout à la fois ; que chaque geste est servi, et refusé avec sa raison ; que le joueur qui
perd son chef continue avec l'héritier ; que le jour du monde avec l'IA reste sous 100 ms
(`chronometre`) ; et que `jeu/sim/MODELE.md` le décrit.

### S13 — La cour aime, jalouse et complote

État : livrée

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
Niveau 2. Les traits et leurs effets sont dans `jeu/data/`. Aujourd'hui, un événement n'a
qu'une cause possible, la famine, et une maison n'en a qu'un en attente : ouvre-lui les
causes de la cour sans changer ce que la famine fait. Le service sert ce que chacun pense de
chacun, avec ses causes ligne par ligne, et une réponse figée pour l'écran (V11).

La mesure à garder : une décision de famille engage des années. Le jeu n'arrête le joueur que
quatre à six fois par an, toutes causes comprises (décision 82 de VISION) : la famille y prend
sa part, pas tout.

**Fini quand**, dans la preuve `longue` de vingt ans que S6 a posée, des complots naissent,
échouent et réussissent, chacun avec ses causes servies ; qu'une cour bien traitée en
voit nettement moins qu'une cour négligée ; que le joueur n'est pas sollicité plus de
six fois par an en moyenne, toutes causes comprises ; et que `jeu/sim/MODELE.md` le décrit.

### S4 — Le monde tient dix ans sans joueur

État : à faire

Une soirée de Savoie traverse des années. Quatre ans joués le 27 décembre, graine 0, avec
l'IA, disent où l'on en est. Tient : le monde garde ses habitants (+0,2 %), et les
grandes villes ne s'effondrent plus. Ne tient pas encore :

- onze des douze plus gros bourgs perdent de 3 à 19 % en quatre ans, sans s'arrêter, quand
  un seul, la cellule 10322, se multiplie par 2,6 ;
- vingt-quatre places tombent, mais une seule bataille se livre, contre quatre dérobades ; sur
  onze traités, neuf ne cèdent aucune terre ; les guerres en cours passent de huit à deux, et
  peu de neuves s'ouvrent ;
- le grenier de la Savoie que l'IA mène grossit sans fin, de 600 t à 3 900 t : elle n'en
  fait rien.

Ce que le joueur a de plus : les années filent et ses voisins vivent. Des guerres
s'ouvrent pour une raison, se tranchent, changent la carte ; les villes tiennent ; le grain
amassé sert.

Pars d'une mesure de dix ans, graines 0 et 1, avec l'IA, jouée sur GitHub, jamais sur le
VPS : chaque année, la population par région, les vingt plus gros bourgs, les famines, les
guerres et leur issue, les pays disparus, les maisons muettes, les greniers. Corrige les
causes dans le moteur, l'IA (`ia.py`, `paix_ia.py`) ou `jeu/data/`, une par PR, de la plus
visible depuis la Savoie à la moins visible. Ne pose jamais un plancher ni une guerre à
date fixe qui cacherait la cause. Niveau 1 pour l'ordre de grandeur des populations, niveau
2 pour le reste. L'argent, les alliances, les revendications et la paix d'Empire se mènent en
direct (S15) : mesure le monde qu'elle a laissé, et ne refais pas ce qu'elle a fait. Les marchandises,
les prix, les métiers et les marchands se refont en direct au même moment (S16) : ne touche ni à
`marche.py`, ni à `negoce.py`, ni à `paysage.py`, ni à `_apply_fabrication`, ni à `_apply_commerce`.

**Fini quand** une preuve `longue` de dix ans garde, pour les deux graines : la population de
chaque grande région à moins de 15 % de son départ hors famine nommée, neuf des dix plus
grandes villes encore parmi les vingt premières et aucune ville doublée sans cause nommée,
aucune maison muette pendant un an, entre deux et vingt guerres en cours à tout moment, au
moins une bataille livrée par an en moyenne, et un traité sur trois qui cède une terre ou
prête un hommage ; que le jour du monde avec l'IA reste sous 100 ms (`chronometre`) ; et
que `jeu/sim/MODELE.md` le dit.

## La chaîne ville

### V5 — Chambéry se trace à la souris

État : à faire

À Chambéry, on choisit une parcelle parmi celles qui sont dessinées d'avance, et le tracé
des murs est donné. Le plaisir de Manor Lords est de tracer soi-même. La ville a maintenant de
quoi répondre : l'eau, le feu, la fièvre et les chemins suivent la place de chaque maison
(#1280). Il ne manque que la main du joueur.

Ce que le joueur a de plus : il tire une rue qui se courbe sous la souris et suit la pente,
voit les parcelles se découper seules le long d'elle, y bâtit ses maisons, promène un
bâtiment en fantôme, le tourne et le pose, tire un mur et y perce une porte ; le prix, ce que
la place vaudra et le refus se disent sur place ; il annule un chantier qu'il regrette.

Pars des outils de Chambéry (`PlanDeConstruction`, `CibleDeLaCite`, et les pages Travaux, Parcelle et
Plan de `PagesDeLaVille`), de ceux du désert (`DesertRoadTool`, `TraceDeParcelle`,
`PoseDeBatiment`) et des intentions du monde : `tracer_route`, `decouper_parcelle`,
`poser_batiment`, `tracer_enceinte`, `batir_sur_un_lot`, `agrandir_la_ville`
(`jeu/sim/plan.py`, `jeu/sim/cite.py`). Aucune n'annule un chantier. Une rue courbe, un lot né
d'une rue, un mur libre sur un site en pente et l'annulation demandent des règles du monde :
écris-les dans `jeu/sim/`, l'IA bâtit par le même chemin. Aujourd'hui les lots, les rues et les
murs se lisent dans le dessin figé (`jeu/data/sites/chambery.json`, par `site1400.py`) : ceux
du joueur s'y ajoutent dans l'état du monde, et tout ce qui lit la ville les voit, les métiers,
le plan (`quartiers.py`), le livre, les passants et l'assaut (S11). Rien n'est dessiné comme
bâti avant que le monde l'ait accepté. Tout se fait à la souris, sans touche à connaître.
Niveau 2.

V14 avance en direct dans le même dossier `Montagne/` : regarde `gh pr list` avant de commencer,
et livre par petites PR. Si S10 est livrée, ce que le joueur trace entre dans la sauvegarde.

**Fini quand** un scénario trace une rue courbe en pente, y découpe des parcelles, bâtit
deux maisons, tire un mur avec une porte, annule un chantier, et voit le reste fini, contre
le vrai service ; qu'une rue neuve change ce que le plan promet aux maisons voisines ; que des
passants la prennent ; que chaque refus se voit à l'endroit du curseur ; que les kilos du
chantier annulé ont tous une destination ; que les tests Python et Unity sont verts ; et que les
captures tiennent la comparaison avec Manor Lords.

### V4 — Une guerre se mène depuis la carte, jusqu'à la paix

État : livrée

Le monde sait faire la guerre et la finir (S3, S9), l'écran non. Les ordres passent par un
feuillet de boutons où l'on vise la terre gardée sur la carte, la paix n'existe pas à l'écran,
et un geste de paix de l'IA s'y lit « Ordre non interprété par cette vue ».

Ce que le joueur a de plus : un panneau du pays par onglets (la cour, l'économie, l'armée,
la diplomatie) avec des chiffres mis en avant ; à droite, la liste de ses armées, sièges et
chantiers, qui mène au lieu d'un clic ; ses armées sélectionnées d'un clic, un clic droit
pour marcher, la route et les jours affichés avant de confirmer ; un siège qui montre son
avancement et ceux qui fuient ; un écran de paix où il compose et reçoit des termes, avec ce
que l'autre en pense, raison par raison.

Pars de `DossierPays`, `DossierMaison`, `DossierGuerre`, `CarteDeLaGuerre`, et de ce que V2 a
livré : le bandeau (`BarreDuPays`) et le panneau de province (`PanneauDeProvince`), dont tu
gardes la langue, les icônes et les gestes grisés. Tout est déjà servi : `/guerres` (raisons,
sièges, étapes des armées, propositions, traités, date où une guerre s'épuise),
`/guerres/ordres` (le devis d'un ordre), `/guerres/paix` (le refus, ce que la paix pèse pour
chacun, les terres cédables), et les intentions `proposer_paix`, `accepter_paix`,
`refuser_paix`. La rencontre de deux armées ouvre la bataille (V10). Un onglet dont le monde ne
sert encore rien ne s'affiche pas ; la cour attend S6. Le Saint-Empire et une trêve ferment
beaucoup de guerres : le refus se dit sur la carte, avec sa raison.

**Fini quand** un scénario joue la Savoie, déclare une guerre pour une raison servie, lève
une armée, la fait marcher au clic droit, assiège une place, reçoit une offre, en compose une
autre et signe une paix, à la souris seule et contre le vrai service ; que les anciens
feuillets que ces écrans remplacent ont disparu ; que les captures tiennent la comparaison
avec Europa ; et que les tests Unity sont verts.

### V6 — La partie se garde

État : à faire

Le monde prévient déjà : les alertes, la chronique et la fenêtre d'un événement à choix sont à
l'écran, sur la carte comme en ville. La partie, elle, ne se garde pas : quitter, c'est tout
perdre, et l'accueil ne connaît que les départs de 1400.

Ce que le joueur a de plus : un menu qui sauve, reprend et quitte ; un accueil qui propose
d'abord de reprendre la dernière partie ; les nouvelles de sa famille et de sa cour parmi les
autres alertes.

Pars du menu (`MenuDuJeu`), de l'accueil (`AccueilDuPays`), de la lecture d'une partie
(`LecturePartie`), des sauvegardes de S10, et des alertes que le monde sert
(`jeu/sim/alertes.py`, `jeu/data/alertes.toml`, `RangeeDAlertes`). Une naissance, un mariage, une
mort ou un complot y entre avec sa gravité, si S6 et S13 le servent. Une alerte ne coupe pas une
bataille (V10). Quitter ne perd jamais plus d'un mois de jeu.

**Fini quand** un scénario sauve, quitte, reprend et retrouve le même jour, la même ville et la
même vue ; que rien ne s'empile après un an de jeu ; et que captures et tests Unity sont bons.

### V15 — Une belle ville élève sa maison

État : à faire

La façon de tracer la ville doit changer quatre choses : la défense, l'économie, la vie des
gens et le rang de la dynastie (VISION, décision 73). Les trois premières ont leur place dans
le jeu ou dans cette feuille ; la quatrième n'existe nulle part. Le Renom monte d'un
point par ouvrage achevé, mais ne compte que ceux du vieux plan (`_ouvrages_acheves`, dans
`jauges.py`) : agrandir le château de Chambéry n'en donne aucun, et une ville superbe ne vaut
pas mieux qu'une ville laide.

Ce que le joueur a de plus : il bâtit un palais, élève une grande église étape par étape, ouvre
et pave une belle place, et sa maison y gagne : on le regarde, son Renom monte, un parti plus
haut accepte ses mariages. Il voit avant de bâtir ce qu'un lieu donnerait à l'ouvrage.

Pars de `agrandir_la_ville` et des ouvrages par étapes de `jeu/sim/cite.py` et
`jeu/data/cite.toml` (la forteresse, l'enceinte, la chapelle), du Renom de `jeu/sim/jauges.py`,
de la place, de l'église et du château que le site a déjà (`jeu/data/sites/chambery.json`), des
vues du plan (`quartiers.py`, la page Plan de `PagesDeLaVille`) et du kit de Blender (`3d/local3d/montagne/`).
La place compte par des faits du monde, écrits et servis : ce qu'on voit d'une porte à
l'ouvrage, le pavé, les façades de pierre autour, l'eau sale et les ruines qui le gâchent. Le
prix est physique : de la pierre, du bois, des journées, des années. L'effet passe par une cause
nommée du Renom et par ses modificateurs ; il ne crée rien. S'il y a des mariages (S6), le rang
pèse dans la réponse de l'autre maison. L'IA bâtit de même, quand son grenier le permet.
Niveau 1 pour ce qu'une ville de ce rang avait vers 1400, niveau 2 pour les effets.

**Fini quand**, contre le vrai service, un scénario choisit la place d'un palais, en voit le
prix et l'effet, le bâtit et regarde le Renom monter pour cette raison ; que le même ouvrage au
fond d'une ruelle sale donne nettement moins, dans une preuve ; que chaque étape se voit en
chantier puis finie, en hiver comme en été ; que les captures tiennent la comparaison avec Manor
Lords ; et que les tests Python et Unity sont verts.

### V11 — La famille a des visages

État : à faire

Les personnes du monde ne paraissent pas à l'écran.

Ce que le joueur a de plus : un écran de sa dynastie à la manière de Crusader Kings : le
visage de chacun, son âge, ses traits, sa santé, ce qu'il pense du chef ; un arbre de famille
qu'on parcourt ; un mariage qu'on compose en voyant le parti, la dot et ce qu'il change ; un
conseil dont on change les places ; une succession annoncée avant qu'elle arrive ; et, à la
mort du chef, un moment qui la raconte.

Pars de ce que S6 et S13 servent des personnes et de leurs réponses figées : avant elles, le
service ne montre personne, et cette fonctionnalité n'a rien à lire. Ce que le monde ne sert pas
encore ne s'affiche pas. L'écran est une page du volet, à côté
de celle du pays (`PagesDuPays`).

Le portrait se compose : un visage stable, propre à la personne, qui tient de ses parents,
vieillit et porte l'habit de son rang et de son pays. Les références sont dans
`docs/direction-artistique/03_personnages/`. Rien à acheter, rien sous droits, licences dans
`docs/NOTICE.md`. Essaie deux façons de faire les visages sur la famille de Savoie, garde la
meilleure et montre les deux dans la PR : le propriétaire juge à l'œil. Même langue visuelle
que V2.

**Fini quand** Amédée VIII, Marie de Bourgogne et trente autres personnes de 1400 ont un
visage qu'on distingue et qu'on reconnaît d'un écran à l'autre, à vingt ans comme à soixante ;
qu'un scénario marie un enfant, change un conseiller et passe une succession contre le vrai
service ; que les captures tiennent la comparaison avec Crusader Kings ; et que les tests
Unity sont verts.

## Menées en direct

Ce que le propriétaire a confié à une session qu'il ouvre lui-même : aucune chaîne ne le
prend. Rien ici ne porte donc de titre « ### », le seul que la feuille lise.

**S15 — Le pays se gouverne** (branches `direct/pays-…`) : de l'argent, des voisins qui ont une
opinion, des alliés, des vassaux à tenir, des lois et des missions, à la manière d'Europa
Universalis IV et de Crusader Kings III (décisions 80 à 88 de
[docs/VISION.md](docs/VISION.md)). Elle reprend S5 et S7. Le monde et son écran avancent
ensemble, et le propriétaire juge le tout à la fin. Six versions, chacune jouable :

1. un trésor et des voisins : les pièces des mines, de l'impôt et des péages, la solde, les
   chantiers et le bilan du mois ; ce que chaque pays pense des autres, raison par raison ; le
   cadeau, l'alliance, la garantie, l'appel aux armes, et la fin de la paix d'Empire obligée
   (**livrée**) ;
2. le commerce, les prix et la dette : les routes des marchands et leurs péages, un prix du
   grain par lieu, les foires, l'emprunt, le gage, l'achat d'une terre (**livrée**) ;
3. les missions et les provinces : l'arbre de la Savoie, du comté au duché d'abord ; plus de
   bâtiments, et des terres qui se spécialisent (**livrée**) ;
4. les vassaux, les ordres, le conseil et les lois ; le conseil prend les personnes de S6
   (**livrée**) ;
5. les revendications et l'intrigue : un homme à une cour, un droit sur une terre, deux alliés
   qu'on brouille, un vassal ou un prétendant qu'on soutient ; découvert, on le paie
   (**livrée**) ;
6. l'empereur, le pape et les titres : devenir duc puis roi, se présenter à l'Empire ou donner sa
   voix, choisir son pape, risquer l'excommunication, suivre un concile (**livrée**).

Les six sont livrées ; le propriétaire juge le tout.

**S16 — Une économie vivante** (branches `direct/eco-…`) : la profondeur de Victoria, jouée comme Europa
Universalis, dans l'unique simulation du jeu et regardée d'abord depuis la Savoie (décisions 89 à 99 de
[docs/VISION.md](docs/VISION.md)). La terre et les gens produisent ; chaque province a un prix pour chaque bien ;
les gens gagnent, puis achètent selon leur bourse ; un atelier embauche, baisse ses salaires ou ferme ; les
marchands portent là où c'est plus cher ; l'impôt suit la richesse ; le prince, les bourgeois et les abbayes
réinvestissent. Le monde et son écran avancent ensemble, et le propriétaire juge le tout à la fin. Six
versions, chacune jouable :

1. des marchandises et leurs prix : vingt biens en kilos, des champs, des bêtes, des bois, des mines et de la
   mer ; un prix par province et par bien ; des marchands qui suivent les écarts de prix ; la carte des prix, et le
   droit d'interdire la sortie d'un bien ;
2. des gens qui gagnent et qui achètent : six sortes de gens, chacune avec son revenu et son panier ; leur niveau
   de vie pèse sur les naissances, les départs et la loyauté des ordres, et se lit raison par raison ;
3. des ateliers partout : ils embauchent, ferment et changent de façon de produire ; bourgeois, abbayes et nobles
   en bâtissent ; le prince fait venir des maîtres, donne un privilège, paie une grande fabrique ; Chambéry passe au
   même marché, et cela s'y voit en 3D ;
4. le commerce comme un jeu : places, foires, cols et ports se disputent les routes ; le péage par marchandise, le
   monopole, l'embargo, le traité de commerce, une grande route à détourner par ses cols ;
5. l'État et l'argent : gabelle, aides, douanes, impôts affermés, banques des grandes places ; une monnaie
   affaiblie fait monter les prix ;
6. les crises et le long terme : pénuries, faillites, mévente et faits datés
   ([docs/histoire](docs/histoire/03_economie_finance_et_commerce.md)) ; trois voies pour s'enrichir, le commerce,
   les ateliers et la terre.

Elle est finie quand : le compte de chaque bien et de chaque florin tombe juste sur un an avec l'IA, et une preuve
casse pour un kilo ; entre deux provinces reliées, l'écart de prix ne dépasse pas ce que coûte la route tant
qu'elle a de la place, se creuse quand on la coupe et se referme quand on la rouvre ; sept au moins des dix grandes
routes de 1400, choisies avec leur source, ressortent seules ; la part des gens qui ne vivent pas des champs
retrouve l'ordre de grandeur de 1400, région par région ; en vingt ans avec l'IA, aucun bien ne disparaît, aucun
prix ne reste plus d'un an à sa borne sans cause nommée, et le marché ne crée aucune famine ; les trois voies
enrichissent chacune une Savoie bien menée, loin devant une Savoie qui ne fait rien ; le jeu arrête toujours le
joueur quatre à six fois par an, et le jour avec l'IA reste sous 100 ms ; un build est joué à la souris pendant
plusieurs années, et remis avec ce qui lui manque.

**V14 — Chambéry travaille et vit** (branches `direct/v14-…`) : la gestion, la
construction et l'économie de la ville, avec ses habitants à l'écran. Six étapes, une PR
chacune :

1. les métiers : des foyers d'artisans dans leurs échoppes, des chaînes complètes, de la
   matière à l'usage ; le moulin, le four et la halle servent (**livrée**) ;
2. les gens dans les rues, qui vont vraiment à ce travail-là (**livrée**) ;
3. gérer : le livre de la ville, les consignes, ce qu'un atelier rendra avant de le bâtir
   (**livrée**) ;
4. les corps des habitants : huit adultes, un par état, du paysan à la dame du Château, et un guet
   aux portes (**livrée**) ; l'enfant garde son mannequin ;
5. le plan compte : l'eau, le feu, la foule, la maladie, les distances (**livrée**) ;
6. la finition, en petites parties, une PR chacune : a) les retouches du plan (**livrée**) ; b) la
   nuit, et les étals selon les stocks ; c) les bêtes au fil des saisons (elles sont là, selon le
   quartier et l'étable, mais restent dehors tout l'hiver), et la roue d'un moulin bâti dans une
   maison ; d) les sons ; e) les captures de fin et la mesure des 60 images par seconde. La
   ville laissée seule dix ans est prouvée par l'étape 5.

Elle reprend V7 (« Chambéry vit ») et S12 (« La façon de tracer la ville compte »), sorties
des deux files ; leurs prompts se relisent par `git show a998e073:CAP.md`. Leur fin reste
due : une ville affamée se distingue d'une ville nourrie, un chantier a ses ouvriers,
personne ne traverse un mur ni ne marche sur la rivière, le clic sur une maison dit ses
habitants, et la ville tient 60 images par seconde avec ses passants (V7). De S12, tenu et
prouvé : deux plans aux mêmes maisons, l'un bon et l'autre mauvais, donnent en dix ans des
morts et des incendies nettement différents, le service dit ce qu'un endroit gagne et
risque, et une ville laissée seule dix ans ne se vide pas ; restent la place des greniers et
le rang d'une rue, que rien ne simule encore.

**Chambéry pour l'œil** (branches `direct/chambery-…`, **livrée**, #1295 à #1299, puis les
charrettes) : la falaise sculptée dans la roche, onze quartiers qui ont chacun leur classe, des
maisons qui ne se ressemblent plus, des jardins, des friches et des arbres, puis le marché, les
échoppes, la rivière et les gens qui y ont une raison d'être. Le jour, des charrettes attelées
mènent ce que le monde fait porter : la farine, le grain, le bois, les planches, les fagots, le
charbon et le fer, la pierre d'un chantier. Reste : aucune ne mène de foin, le monde n'en compte
pas.

**V16 — La carte de près** (branches `direct/v16-…`, **livrée**, #1306 à #1310 et #1312) :
l'image de la carte et la fenêtre d'une province prennent celles de Crusader Kings III pour
modèle, avec nos matières ; ce qu'on y joue ne change pas (décision 79 de
[docs/VISION.md](docs/VISION.md)). De près, la terre et ce qui y vit ; plus haut, les pays ; de
loin, une carte de papier où se lisent les royaumes. Une PR par étape :

1. un échantillon, de Lyon à Milan, que le propriétaire a vu et fait reprendre (**fait**, sans
   PR) ;
2. le vrai relief et les eaux de toute la carte (**livrée**) ;
3. ce qui couvre la terre de chaque lieu, et les saisons (**livrée**) ;
4. les lieux bâtis, chacun à sa place, de la taille de ses habitants (**livrée**) ;
5. la fenêtre de la province, et les armes des pays (**livrée**) ;
6. les trois hauteurs, avec les armes sur les capitales et la plaque des armées (**livrée**) ;
7. la vitesse, le chargement, et chaque vue avant et après (**livrée**).

**La bataille, l'assaut et le siège** (branches `direct/bataille…` et `direct/siege-3d`,
**livrée**) : deux armées se rangent, chargent et rompent en 3D, une ville se prend par ses
murs, et Chambéry se défend dans les siens. Elle reprend S11, V10 et V12, sorties des deux
files : leurs prompts se relisent par `git show c8068bca:CAP.md`. Trois étapes :

1. le calcul de l'assaut : l'assiégeant bâtit ses échelles, son bélier et ses machines, la garnison
   tient ses murs, et la ville garde ses plaies jusqu'à ce qu'on les répare (S11, **livrée**) ;
2. la bataille rangée à l'écran, de la carte à la carte (V10, **livrée**) ;
3. Chambéry défendue dans ses murs, puis une ville ennemie assaillie (V12, **livrée**).

## Ce qui attend

Dans cet ordre, dès qu'une place se libère. Leur clé leur reste.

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

Les prompts déjà écrits de V3 et V8, et ceux de S5 et S7 que S15 reprend, se relisent
par `git show c1a5e271:CAP.md`, à adapter à la vision d'aujourd'hui.

Livrées, clés à ne plus prendre : S1 (la nuit de 1400), S2 (l'Europe n'est pas toute en
guerre), S3 (la paix, #1269 à #1271), S9 (la bataille, #1274 à #1278), V1 (Biskra juste,
#1263 et #1265), V2 (la carte et le panneau de province, #1273 à #1283), et V9, le nom donné
hors de cette feuille à la cité de Chambéry (PR #1250 à #1254 et #1256). V7 et S12 sont
reprises par V14, S11, V10 et V12 par la bataille, menées en direct ; V16, la carte de près, l'a
été aussi (#1306 à #1310 et #1312). Une fonctionnalité neuve prend S17 ou V17, puis la suite.
