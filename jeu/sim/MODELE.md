# sim/MODELE.md — comment le monde fonctionne

> Ce fichier dit **comment le monde fonctionne** — pas quoi faire pour un
> lot donné : ça, c'est le brief. C'est d'ici que les briefs sont découpés,
> et c'est pourquoi une affirmation fausse ici se propage à tous les lots
> suivants.
>
> Il est rangé par **mécanisme**, jamais par numéro de lot.
>
> **Une formule morte décrite au présent piège le lot suivant.** Quand un
> mécanisme change, ce document change dans le même mouvement — sinon la
> dette se paie au lot d'après.

## En une page

Le monde est une grille de cellules lues dans la carte figée
`data/world-1400.json` — leur nombre est celui du fichier, il n'est écrit nulle
part. À chaque tick, dans cet ordre :

1. **Validation du numéro de tick** (`_valider_numero_tick`) — lorsqu'un
   `numero_tick` est fourni, il doit être égal à `world.ticks_ecoules` ; le
   tick refuse tout écart avant la première mutation.
   **Batailles** (`rencontres.conclure`) — au moteur nu seulement : une bataille restée ouverte est tranchée
   et finie par le capitaine avant les intentions (« La rencontre »).
2. **Intentions** (`_appliquer_intentions`) — les intentions en attente
   s'appliquent dans l'ordre du dépôt : un choix de départ devient la maison
   du joueur, une route, une parcelle ou un bâtiment entre au plan en chantier,
   une guerre se déclare, une armée se lève, reçoit sa route, assiège, donne l'assaut ou rentre, une paix se
   propose, s'accepte ou se refuse ; une ville
   reçoit sa consigne ; sans cellule ni aléa. Les gestes d'une bataille n'attendent pas le tick : ils
   s'appliquent au dépôt.
3. **Greniers** (`_appliquer_pertes_greniers`) — chaque réserve de maison
   perd une part de sa nourriture ; les habitants n'y mangent pas.
4. **Chantiers** (`_avancer_chantiers`) — les ouvriers reviennent aux champs,
   puis les rues, les parcelles et enfin les bâtiments dont la parcelle est
   prête prennent leurs bras et comptent les journées fournies.
   **Ateliers** (`_affecter_artisans`) — les scieries et fours achevés prennent les paysans restants.
   **Bâtiments de province** (`batiments.avancer`) — leurs chantiers prennent bras et grain ; achevée, une
   spécialité ajoute à ce que sa province produit (« Ce que donne la terre, ce que font les métiers »).
   **Cité** (`cite.avancer`) — les chantiers des villes dessinées abattent leur bois, tirent leur
   pierre et montent, lot par lot (« La cité »).
   **Quartiers** (`quartiers.avancer`) — un feu ou une fièvre prend dans une ville dessinée, à la chance que son plan
   lui donne ; ce que ses chemins coûtent passe à la récolte (« Le plan compte »).
   **Métiers** (`metiers.avancer`) — les ateliers d'une ville dessinée prennent leurs gens aux champs et leur
   matière au pays, le métier que leur maître veut d'abord en premier ; la halle et les marchands écoulent leurs
   biens (« Les métiers », « Les consignes »).
   **Guerre** (`guerre.avancer`) — la place assiégée et affamée tombe, les armées
   marchent, mangent et meurent de faim (« La guerre »), puis les armées ennemies qui se rencontrent se
   battent ou se dérobent (« La rencontre »), et les assauts ordonnés se livrent (« Le siège et l'assaut »).
   **Paix** (`paix.avancer`) — les propositions sans réponse deviennent caduques, les
   guerres finies par conquête ou épuisement sortent du monde (« La paix »).
   **Promesses** (`diplomatie.avancer`) — une demande sans réponse se ferme, une promesse que le jour a rendue
   impossible finit (« L'opinion et les alliances »).
   **Vassaux** (`vassalite.avancer`) — un révolté offre son hommage ou se soumet ; au milieu du mois, chaque
   vassal refuse, se révolte ou se calme, et les terres qu'on reprend se paient (« Les vassaux ») ; le même jour,
   l'état des trois ordres se juge et les requêtes s'ouvrent (« Les trois ordres », « Les requêtes »).
   **Requêtes** (`requetes.avancer`) — celle qui est restée sans réponse reçoit celle par défaut.
   **Intrigues** (`intrigue.avancer`) — chacune vit son mois : elle paie, on la découvre, elle avance ou elle aboutit
   (« Les intrigues »).
   **Empire et Église** (`empire.avancer`, `papes.avancer`) — les électeurs déposent ou votent ; un pape excommunie, un
   concile s'ouvre ou élit (« L'Empire et l'Église »).
   **Reprise des écritures extérieures** (`repartir_sur_les_lieux`) — avant le
   premier maillon qui lit les lieux, aligne leurs totaux à proportion de leur
   contenu ; aucun partage général après migration.
5. **Extraction** (`_apply_extraction`) — chaque mine d'argent ou d'or sort
   des kilogrammes de son métal et les dépose dans le panier de la cellule, où la frappe les prend.
6. **Production** (`_apply_production`, `_apply_production_saison_moyenne`) —
   la cellule produit de la nourriture proportionnellement à sa surface
   cultivée (sa surface, moins ce que la région de la cellule ne met pas en
   culture), multipliée par un aléa de rendement du tick, par le facteur de sa classe de
   relief — une montagne ne produit pas comme une plaine —, par le
   `facteur_eau` de l'eau de la cellule — sa pluie plus la crue du fleuve — et
   par le facteur de saison du jour, tiré de la durée du jour de la cellule :
   on ne récolte pas en janvier comme en juin, ni sans eau comme sous une
   pluie suffisante. Devant une place assiégée, la récolte du jour de son
   bourg passe aux vivres de l'assiégeant (`guerre.prendre_la_recolte`).
7. **Prélèvement** (`prelevement.prelever`) — perte des charges en route,
   arrivée au grenier, puis départ de la part de la récolte fraîche.
   **Trésor** (`monnaie.avancer`) — les coffres de pièces arrivés du jour entrent au trésor de leur maison, et la
   part du suzerain en repart (« La monnaie et le trésor »).
   **Biens** (`biens.avancer`) — les provinces dont c'est le jour de marché font leur mois : elles produisent, usent,
   perdent ce qui se gâte et refont leurs prix (« Les marchandises »).
   **Négoce** (`negoce.avancer`) — les provinces que joint une route, et dont c'est le jour, échangent ce qui vaut plus
   cher chez l'une que chez l'autre, la route et les péages payés (« Le négoce »).
   **Terres** (`foncier.avancer`) — un gage à son terme s'éteint (« Le marché des terres »).
   **Marché du grain** (`marche.avancer`) — au quinzième jour du mois, chaque terre a son prix et chaque prince vend ou
   achète selon son ordre (« Le prix du grain »).
8. **Commerce** — prépare d'abord les **chemins intérieurs**
   (`_remplir_chemins_interieurs`) : seulement si une route achevée sans porte
   atteint un lieu, initialise les capacités par rang avec les facteurs des
   routes, pour le commerce du même tick. Le commerce (`_apply_commerce`) fait
   ensuite circuler les surplus vers les voisines en manque, sur les arêtes
   d'adjacence. Un kilogramme ne traverse
   qu'une arête par tick et ne nourrit qu'une fois. Le grain qui arrive d'une voisine lui est payé
   (`marche.payer_le_grain`). Une route achevée avec porte augmente
   le plafond de sa frontière dès ce tick. Arrivées et départs passent par le
   bourg (rang 0) ; les chemins des champs gardent leur ration et un plafond
   partagé entre destinataires et marchandises, de niveau 2.
9. **Consommation** — le bourg d'une ville affamée tire d'abord ses champs par des
   chemins élargis du rayon (`_chemins_des_villes_affamees`), multiplié aux
   facteurs des routes (`_facteurs_de_la_consommation`). Une cellule au bourg
   assiégé a son propre jour (`_jour_assiege`) : repas aux chemins fermés, dette
   bornée, faim, mort et naissance comptées au siège (« La guerre »). Puis
   (`_apply_consumption`) le bourg ne mange que ce qu'il
   atteint, par sa part locale du panier et les chemins venus des champs.
   Ce qui manque devient une **dette** (`food_deficit_kg`), pas un oubli. Si le
   bourg manque pendant que les champs débordent, aucune dette n'est remboursée.
   Sinon, un surplus rembourse la dette, jamais plus vite que le surplus lui-même.
10. **Faim** (`_update_hunger`) — une cellule qui a *manqué* ce tick voit
   `hunger_ticks` monter ; une cellule ravitaillée exactement à son besoin,
   non.
11. **Mortalité** (`_apply_mortality`) — chaque lieu habité meurt chaque jour
    d'une mort ordinaire, plus de sa propre dette,
    avec son report de fraction pour ne pas devenir immortel par arrondi ;
    sans lieux, le calcul reste cellulaire.
12. **Natalité** (`_apply_natalite`) — chaque lieu rassasié et sans dette gagne
    des habitants, avec son report local ; sans lieux, le calcul reste cellulaire.
    **Fuite** (`guerre.fuir_la_faim`) — des habitants quittent les bourgs assiégés
    qui ont faim.
13. **Migration** (`_apply_migration`) — seuls les habitants des lieux affamés
    partent vers les voisines dont il reste de la nourriture après consommation.
    Les arrivants se partagent entre les lieux de la cellule d'accueil à
    proportion de leur nourriture ; report migratoire cellulaire, métiers au
    prorata : niveau 2.
    Le bourg d'une place assiégée ne part ni ne reçoit.
    Personne n'emporte de kilogrammes ni d'états locaux (niveau 3).
14. **Départs** (`departs.appliquer_departs`) — mieux-vivre sur une photo après
    la migration de famine : on part quand ailleurs attire de plus de 30 jours
    au-delà de ce qui retient chez soi, le bourg et ses champs comptant sur le
    grain les uns des autres, et rien au-delà d'un an de pain ; au taux annuel
    ramené au jour, foyers entiers, la
    fraction au report du lieu, soldes simultanés, aucun bagage. Le bourg d'une
    place assiégée ne part ni ne reçoit.
15. **Avance du compteur** (`_avancer_compteur_ticks`) — une fois tous les
    maillons réussis, `ticks_ecoules` augmente de un et fait ainsi passer la
    date dérivée au jour suivant.

La **province** ne se stocke pas : elle se recalcule à chaque consultation
comme « le centre administratif le plus proche ». La **pluie** et la **crue**
ne sont pas stockées sur `Cell` : leurs vues se dérivent respectivement du
relevé le plus proche et du cours du fleuve, puis entrent dans la carte au
moment où le monde la lit. La **puissance** et la **maison** dont relève une
cellule sont pareillement des vues dérivées, jamais un second identifiant
spatial stocké. Le registre des maisons, distinct de cette tenure dérivée,
est désormais détenu par `World.maisons` : chargé une fois, il figure dans
`to_dict()` et n'est jamais lu au tick. Chaque maison a en outre son grenier
dans `World.greniers`, lu tel quel par le tick. Le nombre et les surfaces des **lieux**
se dérivent de la surface de la cellule ; ses lieux portent désormais leur population et leur
panier sur `Cell`. La **part cultivée** de chaque cellule se dérive de la table des régions et
entre dans la carte de la même façon. Le tick lit la pluie, la crue et la part
cultivée dans la carte, jamais dans leurs vues ; il ne consomme ni la vue des provinces, ni celle des puissances,
ni celle des maisons. Il lit les habitants et paniers des lieux pour
limiter la distribution intérieure ; chaque maillon tient ensuite ses
écritures locales et cellulaires, sans partage général en fin de tick.

L'ordre fait foi dans `sim/engine.py`, fonction `tick()`. Ce résumé le suit ;
en cas d'écart, c'est le code qui a raison et ce fichier qui a une dette.

## Ce que le moteur ne fait pas encore

La carte, telle que le monde la lit, porte quatre couches — relief, climat,
gisements, pluie. **Le tick les joue toutes les quatre.** Le snapshot le dit
lui-même, couche par couche.

Ce n'est pas une déclaration, c'est une **mesure**. Pour chaque couche, le
snapshot charge deux mondes identiques, en altère franchement la couche dans
l'un **avant l'amorçage**, joue trois ticks avec la même graine et compare
l'état obtenu. Différent : le moteur lit la couche. Identique au bit près :
il ne la lit pas.

Conséquence voulue, et déjà vérifiée trois fois : le jour où le tick a consommé
le relief, puis le climat, puis les gisements, `utilisee_par_le_moteur` est
passé à `true` tout seul. Personne n'a eu de constante à retourner, et personne
ne peut la retourner sans que le moteur ait changé.

**Ce que la sonde ne peut pas voir.** Elle altère les couches numériques en
**multipliant** leurs valeurs, sauf la pluie qu'elle **remplace par zéro**.
Elle est donc aveugle à toute lecture invariante sous l'altération choisie —
un rapport entre deux grandeurs multipliées ensemble, par exemple. C'est une
limite de l'instrument : un `false` signifie « la sonde n'a rien vu », pas
« le moteur ne lit rien ».

Ce que le monde ne sait toujours pas faire, et qu'aucun lot n'a encore ouvert :

- **répartir le travail.** Les habitants ont un métier : mineur, paysan, ouvrier ou artisan.
  Naissances, morts et départs suivent les métiers ; récolte, chantiers et ateliers les lisent. Les chantiers font passer les paysans à ouvriers, les ateliers à artisans
  et retour ; la part minière retire déjà des bras aux champs. La moisson demande les bras de chaque lieu,
  avec un besoin qui suit la saison agricole ; âge, sexe, outils et bêtes de trait restent non simulés.
- **naviguer.** Voir « La mer : la façade que le moteur ne lit pas ».
- **investir.** Une route se bâtit à la journée ; achevée avec porte, elle
  augmente la capacité de transport terrestre ; ponts et ports restent non simulés.
- **faire vivre les gens de ce qu'ils font.** Les biens se produisent, s'usent et se vendent d'une province à l'autre
  (« Les marchandises »), mais une province n'a qu'une bourse par lieu : ce que gagne le vigneron ou le tisserand y va
  avec le reste, personne ne change de métier parce que le sien rapporte, et les journées se paient en grain.
- **descendre sous les lieux pour les calculs.** Les lieux portent habitants
  et paniers ; à la consommation, les paniers, habitants et chemins déterminent
  ce que chaque lieu mange. Pas de mouvement propre aux lieux, de familles,
  de personnes ni de quartiers. Le plan peut porter des bâtiments, mais ils
  ne font rien une fois achevés ; un bâtiment posé se bâtit à la journée.
- **décrire un calendrier complet.** La date dérivée ne dit que l'année et le
  rang du jour dans cette année : elle ne porte ni mois, ni semaine, ni fête.
- **se marier ni se liguer.** Les pays s'estiment, s'allient et se défendent (« L'opinion et
  les alliances »), mais aucun mariage ne les lie et aucune ligue n'en réunit
  plusieurs contre un seul.
- **vivre le temps qu'il fait.** Le service dit la neige et l'orage (« La saison
  et le temps qu'il fait »), mais ils ne gâtent ni une récolte ni une marche, et
  le sol d'un champ de bataille se tire à part.
- **porter deux maladies à la fois.** La peste passe d'une terre à l'autre (« La
  peste ») et la fièvre d'une ville reste à son eau (« Le plan compte ») ; aucune
  autre maladie ne court, et la peste ne se soigne pas.

## Le mur qui sépare la couche 1 de la couche 2

Une ville est un endroit qui **ne produit pas ce qu'il mange**. Tant qu'aucun
endroit du monde ne peut être nourri par ce qu'on lui apporte, la couche 2
n'est pas atteignable et un lot qui définirait un bourg porterait sur un
phénomène que le moteur ne peut pas produire.

**Ce mur est baissé, il n'est pas levé.** La capacité d'une arête dérive de la
longueur de frontière partagée, et l'écart avec la consommation d'une cellule
médiane de plusieurs milliers de kilomètres carrés se compte en unités, plus
en milliers.

À rejouer plutôt qu'à croire :
**aucune cellule du monde ne peut couvrir sa consommation par ce que ses arêtes
laissent entrer**, et la mieux dotée n'en couvrirait qu'environ la moitié —
en supposant, ce qui est faux, que toutes ses voisines aient ce surplus à
donner. Sur une année jouée, le commerce déplace moins d'un centième de ce que
le monde mange.

La commande qui donne cet état. Elle ne porte aucune cible : c'est le rapport
lui-même qui se lit, et il vieillit à chaque lot de transport.

```bash
py -c "
import statistics
from collections import defaultdict
from sim.world import World
from sim.engine import _capacite_transport_arete_kg
from sim import constants as C
w = World.charger(0)
ration = C.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK
capa = defaultdict(float)
for e in w.adjacency:
    a, b = e.get('a'), e.get('b')
    if a in w.cells and b in w.cells:
        cap = _capacite_transport_arete_kg(w, a, b)
        capa[a] += cap; capa[b] += cap
ratios = [capa[cid] / (c.population * ration)
          for cid, c in w.cells.items() if c.population > 0]
print('cellules', len(w.cells))
print('nourrissables_par_import', sum(1 for r in ratios if r >= 1.0))
print('couverture_par_import_mediane', statistics.median(ratios))
print('couverture_par_import_maximale', max(ratios))
"
py -m sim --ticks 365 --seed 0 --json
```

**Ce que le mur produit, et qui se vérifie en jouant le moteur : rien ne
concentre la population.** Ni une natalité conditionnée à la satiété, ni une
migration qui fuit la famine ne font monter la densité d'une cellule au-dessus
de la densité médiane de départ. Le rapport entre la cellule la plus dense et
la médiane monte bien au fil d'une année — mais par le bas, parce que les
mauvaises cellules se vident, pas parce qu'une bonne se remplit. Chaque fois,
les arrivants dépassent ce que leur nouvelle cellule cultive, et rien ne peut
leur apporter la différence.

**Ce qui reste à faire pour lever le mur, dans l'ordre des données
disponibles :**

1. **La mer.** La carte porte une façade maritime pour trois cellules sur
   quatre, et le moteur ne la lit pas du tout. Voir la section suivante. C'est
   la plus grosse donnée de transport non lue du dépôt.
2. **Les routes.** La carte n'en porte aucune à l'amorçage. Le joueur peut
   désormais en bâtir : une route achevée vers une voisine concentre le commerce
   à cette frontière. Ponts, ports, entretien et monnaie restent non simulés.

## La mer : la façade que le moteur ne lit pas

L'adjacence de la carte figée porte deux sortes d'arêtes, distinguées par leur
champ `kind` :

- `land-land` — deux cellules du monde qui se touchent. Ce sont les seules que
  `sim/` lit aujourd'hui.
- `land-sea` — une cellule du monde et **la mer**. Elles portent, comme les
  autres, la longueur de frontière partagée `shared_length_m`, c'est-à-dire la
  longueur de façade maritime de la cellule.

Trois faits, à rejouer plutôt qu'à croire :

- la carte compte **plus de kilomètres de côte que de frontières terrestres** ;
- **trois cellules sur quatre** touchent la mer ;
- **plus d'une cellule sur trois n'a aucun voisin terrestre.** Elle ne touche
  que la mer. Dans le moteur d'aujourd'hui, elle ne peut donc ni recevoir un
  kilogramme, ni en donner, ni être quittée par un migrant : c'est une boîte
  fermée, et rien ne le signale.

```bash
py -c "
import collections, json
doc = json.load(open('data/world-1400.json', encoding='utf-8'))
ids = {c['cell_id'] for c in doc['cellules']}
adj = doc['adjacence']
print('kinds', collections.Counter(e['kind'] for e in adj))
deg = collections.Counter()
for e in adj:
    if e['a'] in ids and e['b'] in ids:
        deg[e['a']] += 1; deg[e['b']] += 1
print('cellules', len(ids))
print('sans_voisin_terrestre', sum(1 for c in ids if deg[c] == 0))
print('noeuds_hors_monde', {x for e in adj for x in (e['a'], e['b'])} - ids)
"
```

**Ce que la carte ne porte pas, et qu'il ne faut pas inventer.** Toutes les
arêtes maritimes touchent **un seul et même nœud** — un identifiant qui n'est
pas une cellule du monde. Il n'existe donc, dans la carte, **aucune liaison
d'un port à un autre port**, et aucune distance en mer. La carte dit « cette
cellule touche la mer, sur cette longueur », et rien de plus.

Conséquence de modélisation, à connaître avant d'écrire un lot maritime : la
seule topologie que la carte autorise est un **bassin commun** — on expédie
vers la mer, on puise depuis la mer — et non un réseau de routes maritimes.
Dans un bassin, Venise et Bruges sont à égale distance l'une de l'autre. C'est
une limite de la donnée, déclarée ici pour que personne ne la prenne pour une
décision de modèle ; le jour où la carte portera une adjacence
port-à-port, elle tombera sans que le reste bouge.

## Ce qu'est une ville, à l'échelle d'une cellule

Cette section tranche une question que le dépôt avait laissée ouverte. Elle est
écrite **avant** tout brief de couche 2, et c'est d'elle qu'ils découlent.

### Le problème d'échelle

`VISION.md` pose la hiérarchie Monde → Pays → Province → **Ville** → Quartier →
Bâtiment → Famille → Personne. Mais une cellule de ce monde couvre plusieurs
milliers de kilomètres carrés et compte des dizaines de milliers d'habitants :
c'est une **région**, pas une ville. Aucune ville médiévale ne fait cette
taille. « Une cellule est une ville » est donc faux à l'échelle, et « une ville
est un groupe de cellules » ferait de la ville quelque chose de plus grand
qu'une province.

Deux lectures étaient possibles, et le dépôt n'en avait retenu aucune :

- **A — la ville est une cellule qui importe sa nourriture.** C'est le cadrage
  de la couche de commerce. Il a l'avantage d'être physique : une ville est un endroit qui ne
  produit pas ce qu'il mange.
- **B — la ville est une concentration *dans* la cellule.** La campagne de la
  même cellule nourrit son bourg.

### La décision : B

**Le bourg d'une cellule est la part de ses habitants qui ne tire pas sa
nourriture de ses champs.** La campagne de la même cellule les nourrit.

Trois raisons, dans l'ordre où elles pèsent :

1. **A dépend des surplus et des infrastructures.** Voir « Le mur » : les
   routes commerciales choisies et bâties relèvent le plafond de transport,
   sans garantir les surplus nécessaires. A ne définit pas le bourg.
2. **B tient à l'échelle.** Une région de plusieurs milliers de kilomètres
   carrés contient évidemment un bourg et sa campagne. C'est la seule des deux
   lectures qui décrive quelque chose de vrai à la taille de la cellule.
3. **B ne crée aucune seconde clé spatiale.** Le bourg est une **vue dérivée**
   de la cellule, comme la province. Il n'est jamais un champ
   stocké, jamais un `ville_id`, jamais une entité que le tick fait évoluer.

### D'où vient la donnée

Des **foyers par métier** : le bourg compte tous les habitants dont le métier
n'est pas « paysans », et les champs comptent le reste. Des paysans seuls
donnent un bourg de zéro, même sur de riches gisements. La vue lit une copie
par `lire_habitants_par_metier` et ne modifie jamais la cellule.

Sans métiers calculés (lecture `-1`), la vue appelle `metiers_d_amorcage`,
dans `sim/foyers.py`, comme `World.charger`. Cet amorçage A donne aux mineurs
`int(population × part_miniere_de(gisements, facteurs_richesse_extraction()))`
et aux paysans le reste ; seuls les comptes strictement positifs sont rendus.

À l'amorçage, la vue et le moteur comptent les mêmes personnes. Ensuite, les
naissances, morts et migrations se répartissent au prorata des métiers,
tandis que le moteur relit la part minière : un **écart** apparaît. Mesuré
sur la graine 0, il touche 10 des 25 cellules minières après un tick
(une personne au plus), puis les 25 après 30 ticks (15 personnes au plus).
Aucune cellule sans part minière ne s'écarte. La distribution intérieure lit
désormais les habitants persistés au rang 0, sans relire les métiers.

Le nom « bourg » est délibérément plus large que le mécanisme qui le porte : la
vue compte tout métier hors des champs sans être réécrite. Dans une ville
dessinée, ce sont aussi les gens de métier (« Les métiers »).

### Ce qui se refuse plutôt que se devine

- **Villes historiques nommées.** `data/villes-1400.json` porte une table
  non exhaustive de niveau 1, avec point et population sourcés. À l'amorçage,
  `sim/villes.py` attribue chaque point à un polygone de cellule ; un point
  hors carte reste explicitement hors carte. Cette ville est distincte du
  bourg dérivé des métiers : elle ne crée aucun métier ni champ sur `Cell`.
- **Aucun `city_id`, `ville_id` ni `bourg_id`.** `cell_id` reste la seule clé
  spatiale (mode de défaillance n° 1).
- **Aucun seuil qui « fait » une ville.** Poser un drapeau au-dessus d'un
  nombre d'habitants serait une règle de gameplay, pas une règle de monde.
  Le bourg n'est pas déclaré : il est **compté**.
- **Un échantillon vide échoue**, il ne rend pas zéro bourg en silence.

### Le niveau de fidélité, et ce que la décision coûte

La part du bourg est de **niveau 2** : plausible, générée, jamais sourcée. Une
répartition locale surprenante n'est pas un défaut historique et n'ouvre ni
correctif, ni brief.

**La distribution coûte des chemins.** Chaque lieu mange dans son panier ;
les échanges passent par le bourg, selon « La distribution à
l'intérieur de la cellule ». Les pertes et le délai ne sont pas simulés.

### Ce que le moteur ne fait toujours pas

La vue du bourg compte les foyers par métier ; la consommation lit les lieux.
Le bourg ne donne ni quartiers, ni personnes, ni salaires, ni marchés,
ni prix, ni États. Son plan peut porter des rues et des bâtiments,
mais ils ne font rien. La vue du bourg ne décide
rien et le tick ne la consulte pas : il lit les habitants et paniers des
lieux pour appliquer « La distribution à l'intérieur de la cellule ».

## Déclaration explicite

Le peuplement rural amorcé par cellule reste un **proxy paramétrique** de
niveau 2. Les populations des villes nommées sont des estimations historiques
de niveau 1, datées, sourcées et incertaines. Aucun stock alimentaire initial
n'est attesté : la réserve ordinaire et le grenier urbain sont des proxies de
niveau 2, déclarés comme présents avant le début de la partie. Le défaut
d'eau du Nil demeure : placer Le Caire et Alexandrie ne crée pas de crue.

Les paramètres ci-dessous sont des valeurs d'ordre de grandeur plausibles pour
une simulation médiévale/proto-moderne (1400-1900). Ils peuvent être calibrés
à tout moment par un brief ultérieur disposant de données historiques réelles.

---

## La base de temps

### Constante centrale

```
TICK_DURATION_DAYS = 1
```

Un tick représente **1 jour calendaire**. Toutes les constantes temporelles
ci-dessous sont dérivées de cette valeur — aucune d'elles ne contient de
littéral de durée indépendant.

**Justification** : le jour est la plus petite unité de temps agronomique
pertinente (rotation des convois, consommation alimentaire quotidienne, cycle
de production journalier). Un tick-jour permet une calibration directe avec
les sources historiques (rations, rendements annuels ÷ 365).

### L'année calendaire et le rang du jour

```
CALENDAR_DAYS_PER_YEAR = 365
jour = (numero_tick × TICK_DURATION_DAYS) modulo CALENDAR_DAYS_PER_YEAR
```

Le monde porte `ticks_ecoules`, nul à l'amorçage, sérialisé et augmenté de un
à la fin de chaque tick réussi. Le rang du jour dans l'année et l'année se
**dérivent** de ce compteur par `date_de_tick`, depuis `ANNEE_INITIALE = 1400` ;
la date elle-même n'est pas stockée. Lorsqu'un `numero_tick` est fourni, le
tick refuse de jouer s'il diffère de `ticks_ecoules`. Le rang du jour détermine
le facteur de saison.

Conséquence à connaître avant d'écrire un lot : **un appelant qui ne compte pas
ses ticks n'a pas de date à donner au moteur.** Ce que le tick fait alors n'est
pas « le premier jour de l'année » — voir « Les trois régimes de production ».

---

## Population initiale par cellule

### Formule

```
population_rurale = max(0, int(population_soutenable_de(cellule)
                               × PART_SOUTENABLE_AMORCEE × variation))
population = max(population_rurale, somme_des_villes_contenues)
```

où `variation = rng.uniform(SEED_POPULATION_VARIATION_LOW, SEED_POPULATION_VARIATION_HIGH)`.
`population_soutenable_de` se dérive de l'unique formule de production, au
rendement et à la saison moyens, sur la terre que la cellule met en culture :
elle porte donc la part cultivée de la cellule (« La table des régions et la
part cultivée », plus bas). Le monde en relève la valeur une fois, à
l'amorçage (`World.populations_soutenables`) : le commerce la lit pour
reconnaître une cellule affamée (« Besoin, surplus et allocation »).

### Paramètres

| Constante | Valeur | Unité | Justification |
|---|---|---|---|
| `PART_SOUTENABLE_AMORCEE` | 0.8 | part | Marge sous le plafond physique pour absorber les ticks sous la moyenne |
| `SEED_POPULATION_VARIATION_LOW` | 0.9 | — | Variation minimale autour de la densité nominale (±10 %) |
| `SEED_POPULATION_VARIATION_HIGH` | 1.1 | — | Variation maximale autour de la densité nominale (±10 %) |

**Conséquence à connaître : le monde démarre selon ce qu'il nourrit.** La
population rurale initiale suit le relief, la saison moyenne, la part cultivée,
la part laissée à l'agriculture par les mines et le `facteur_eau`. Le désert s'amorce presque
vide ; la variation de plus ou moins dix pour cent ne remplace pas cette
géographie, elle s'y applique. Les villes historiques peuvent dépasser la
capacité nourricière locale ; leurs habitants ne s'ajoutent pas au proxy
rural, ce qui évite un double compte. Plusieurs villes dans une cellule se
cumulent. Leur plancher ne s'applique qu'une fois, à l'amorçage.

### La table des régions et la part cultivée

`data/population-1400.json` (lue par `sim/regions.py`) réunit les pays de 1400
en **13 grandes régions** : France, Îles Britanniques, Italie, Ibérie, Empire,
Pologne et Lituanie, Russie, Hongrie, Balkans, Anatolie, Maghreb, Égypte,
Scandinavie. Chaque région réunit des puissances de 1400 et des terres sans
État de la table des frontières ; chaque puissance et chaque terre sans État
est dans une région et une seule. Sa liste `cellules` fait passer une cellule
à la région qui la nomme, quel que soit son pays : les Ottomans d'Europe et les
îles vénitiennes et génoises de Grèce vont aux Balkans, la Corse et la Lorraine
et la Savoie à la France, la Sardaigne, le Piémont, Côme et le val d'Ossola à
l'Italie, la Flandre à l'Empire, le Gotland à la Scandinavie.
Une cellule n'est nommée que par une région, et la région qui en nomme une dit
sa raison.

**Niveau 1 pour le total de chaque région, à un tiers près.** Sa cible
d'habitants vers 1400 se dérive de sa composition en pays d'aujourd'hui :
HYDE 3.3 (Our World in Data), qui reprend McEvedy et Jones (1978) avant 1700 ;
l'Irlande vient d'Urlanis (1941), par l'article Medieval demography. Un pays
que la carte ne couvre qu'en partie compte à la surface couverte (Turquie,
Russie, Ukraine, Roumanie), l'Égypte aux deux tiers (le Caire et le Delta,
niveau 2). Les habitants d'une région tiennent dans la fourchette
[2/3, 4/3] de sa cible ; la Lituanie est moins de moitié aussi dense que la
France.

**Niveau 2 pour la part cultivée.** La table ne pose aucun habitant : elle
règle la `part_cultivee` de chaque région, la part de sa terre mise en culture,
calibrée pour que les habitants dérivés de la production tombent près de la
cible. Parts calibrées : Égypte 0,518 ; Italie 0,347 ; France 0,222 ;
Empire 0,199 ; Ibérie 0,164 ; Anatolie 0,149 ; Maghreb 0,139 ; Îles
Britanniques 0,111 ; Hongrie 0,083 ; Balkans 0,080 ; Pologne et Lituanie
0,052 ; Scandinavie 0,030 ; Russie 0,020.

Une cellule prend la part de sa région : la région qui la nomme, sinon celle de
son mélange, sinon celle de son pays (cellule déclarée), sinon celle de la terre
sans État de sa lacune ; une cellule partagée sans mélange prend la moyenne des
parts des régions de ses villes de partage, une par ville, dans l'ordre déclaré
(niveau 2). Une cellule de la carte sans région est refusée : sa part ne se
devine pas.

**Les mélanges** (`melanges` de la table) : la terre d'une cellule se cultive de
la même façon quel que soit le nombre de ses maîtres, et ses habitants ne
changent pas parce qu'elle en a plusieurs. Une cellule de mélange cite les
régions dont sa part fait la moyenne, dans l'ordre, une région pouvant se
répéter ; ses villes de partage n'y comptent pas. La 10445 (Berne, Fribourg,
Vaud) fait la moyenne de cinq fois l'Empire et une fois la France, la 10456
(Gênes, Alexandrie, Asti) de trois fois l'Italie et une fois la France. Une
cellule n'a qu'un mélange, et aucune région ne la nomme. Le pays et la région de
chaque lieu ne suivent pas le mélange : un lieu garde ceux de sa ville de
partage la plus proche.

`World.charger` dérive la part une fois et la pose dans une copie de
l'enregistrement de carte de la cellule (clé `part_cultivee`,
`constants.CLE_PART_CULTIVEE`), comme la pluie et la crue ; `World.parts_cultivees`
la garde. Ni `/carte`, ni la photographie, ni la sauvegarde ne la servent, et la
carte lue sur disque n'est pas touchée. Le moteur la lit dans l'enregistrement ;
une part absente, booléenne, non finie ou hors de ]0, 1] lève
`PartCultiveeInvalideError`.

Habitants des lieux sur `World.charger(0)`, par région (la cible entre
parenthèses) :

| Région | Habitants | Cible |
|---|---|---|
| France | 10 902 551 | 10 930 934 |
| Îles Britanniques | 3 617 579 | 3 603 873 |
| Italie | 8 043 990 | 8 014 110 |
| Ibérie | 6 323 129 | 6 327 465 |
| Empire | 11 887 264 | 11 869 396 |
| Pologne et Lituanie | 5 873 692 | 5 906 713 |
| Russie | 718 725 | 722 526 |
| Hongrie | 2 743 455 | 2 755 195 |
| Balkans | 4 185 973 | 4 206 708 |
| Anatolie | 2 653 299 | 2 648 329 |
| Maghreb | 4 456 594 | 4 470 000 |
| Égypte | 2 697 791 | 2 700 000 |
| Scandinavie | 1 113 469 | 1 133 788 |

Le total est de 65 217 511 habitants. `sim/tests/test_population_de_1400.py` le
prouve : chaque région tient dans sa fourchette, et la Lituanie est moins de
moitié aussi dense que la France.

### Déterminisme

Deux appels à `World.charger(rng_seed=K)` avec la même graine `K` produisent
des populations initiales byte-identiques, car `rng = random.Random(rng_seed)`
initialise un générateur pseudo-aléatoire isolé (jamais de source globale).

---

## Les foyers par métier

À l'amorçage A, une fois la population fixée, villes comprises, les mineurs
valent `int(population × part_miniere_de(gisements, facteurs_richesse_extraction()))`.
Les gisements viennent de la carte de la cellule ; les paysans sont le reste.
`Cell.habitants_par_metier` conserve seulement les métiers dont le compte
est strictement positif ; une cellule vide porte `{}`. Leur somme est
exactement la population. `cell_id` reste la seule clé spatiale.

`TAILLE_FOYER = 5` est une règle de **niveau 2**, plausible, jamais sourcée.
`sim/foyers.py` relit cette taille à chaque rangement et rend un `Foyers`
figé : taille, foyers complets, personnes du dernier foyer incomplet.
Cent personnes donnent vingt foyers complets ; cent trois ajoutent un
dernier foyer de trois personnes. La désagrégation rend le nombre exact.

Une écriture directe de la population, hors du tick, passe par `repartir` :
chaque métier reçoit `N × compte // somme`, puis le reste va au métier le
plus nombreux (nom le plus petit en cas d'égalité). Une population inchangée
garde ses comptes ; sans métier, les nouveaux habitants sont paysans. Les
comptes nuls disparaissent.

Une cellule construite sans métiers les déclare non calculés : la lecture
et la clé sérialisée `foyers` rendent `-1`, même après écriture de la population.
Sinon, la sérialisation porte par métier les personnes, les foyers complets
et le dernier foyer. Une somme initiale incohérente, un nom vide, un compte
nul, négatif, booléen ou non entier sont refusés par `FoyersInvalides`.
Sont aussi refusés une population écrite négative ou non entière sur une
cellule amorcée, un rangement négatif ou non entier, une taille non entière
ou inférieure à un et un foyer négatif ou dont le dernier atteint la taille.

Naissances, morts, départs et arrivées du tick se répartissent au prorata
des métiers, plus forts restes d'abord. Chaque métier reçoit d'abord
`n × compte // somme`, en calcul entier. Les personnes qui restent vont
une à une aux métiers dont le reste `n × compte % somme` est le plus fort.
À reste égal, le nom de métier le plus petit passe d'abord. Un mort parmi
50 mineurs et 950 paysans est un paysan ; deux morts parmi 5 et 5 font un
mineur et un paysan ; un seul mort parmi les mêmes est un mineur. Le
migrant ne garde pas son métier. Une cellule sans métier accueille des
paysans.

**Le tick ne lit les métiers que pour la récolte et pour le chantier**.
Ateliers lit aussi les métiers pour affecter les artisans ; Fabrication les lit pour leur budget de matière.
Une ville dessinée a en plus ses gens de métier — meuniers, boulangers, scieurs, forgerons, tanneurs, tisserands,
marchands : `sim/metiers.py` les range chaque jour, et ceux dont l'atelier reste fermé sont paysans (« Les métiers »).
Le métier `ouvriers` reçoit les paysans envoyés aux chantiers pour ce tick.
Les km² cultivés valent `area_km2 × facteur_relief × facteur_eau × part_cultivee × (1 − part minière)`
(sans carte : `area_km2`). Chaque surface du lieu demande
`km² cultivés du lieu × BRAS_AUX_CHAMPS_PAR_KM2 × facteur de saison` bras.
La saison est celle du jour explicite (jour 0 compris), la moyenne annuelle pour le chemin moyen,
et 1 sans carte ou sans saison dans la production. Le facteur de bras vaut
`min(1, paysans / bras_requis)` ; les mineurs ne comptent pas et la part
minière reste appliquée. Les paysans du lieu sont ses habitants ; au bourg seul, on retire les non-paysans cellulaires (mineurs, artisans, ouvriers, gens de métier), avec un plancher à zéro.
Sans lieux, besoin saisonnier et paysans se calculent sur la cellule. Sous le seuil, chaque paysan retiré enlève sa part
de récolte ; au-dessus, le facteur vaut exactement 1 et rien ne change.
Métiers non calculés (`-1`) ou bras requis nuls : facteur 1, récolte inchangée.
La règle est de **niveau 2**, plausible, jamais sourcée.
`BRAS_AUX_CHAMPS_PAR_KM2 = 95` est relue à chaque appel.
Calibrage reproductible sur `World.charger(0)` : pour chaque lieu aux métiers calculés,
on divise ses paysans par ses km² cultivés multipliés par le maximum annuel du facteur
de saison de sa cellule (jours 0 à 364). Les km² suivent l'ordre surface du lieu × relief × eau × part agricole.
Au bourg, on retire les non-paysans de la cellule à sa population, plancher zéro ;
ailleurs, tous les habitants sont paysans. On garde les dénominateurs strictement positifs.
La médiane mesurée est 94,957701623 sur 6 619 lieux cultivables ; elle ne se fige pas dans un test.
À 95, 3 352 lieux sur 6 619 manquent de bras au pic de leur saison, 1 en janvier,
et 58 sur le chemin à saison moyenne. Sans chantier, sur un an numéroté,
`test_foyers.py::test_bras_suffisent_un_an`, joué la nuit, borne à 1 % la perte de
population finale et à 3 % celle de la récolte annuelle, face au même monde où les bras ne manquent jamais. Sans emprunter
les bras voisins, le manque local change donc le monde annuel ; à bras suffisants,
les octets restent exacts.
En famine, les paysans morts ou partis peuvent réduire la récolte : la famine
peut s'aggraver d'elle-même.
L'extraction garde son calcul de part minière ; la vue du bourg compte les métiers.
L'amorçage A est partagé par le chargement et la vue dans `metiers_d_amorcage`.
Le logement des artisans est de niveau 2 : réponse A, seuls les artisans cherchent un logis ; paysans, mineurs et ouvriers gardent le leur.
`sim/logement.py` relit `SURFACE_M2_PAR_FOYER_LOGE = 40` et `TAILLE_FOYER` à chaque appel.
Une maison finie loge `max(1, int(aire_du_contour(emprise) // SURFACE_M2_PAR_FOYER_LOGE))` foyers ; les autres bâtiments et chantiers ne logent personne.
`capacite` somme ces places ; `loges = min(foyers d’artisans, capacite)` ; `sans_logis = foyers d’artisans − loges`, dernier foyer incomplet compris.
Métiers non calculés : capacité calculée, les deux autres champs à `-1`.
`/lieu` publie `logement` seulement si le plan porte un bâtiment, avec `foyers` et `lieux` au même tick.
Le logement ne lit les métiers que dans la photographie, sans stockage ni effet sur le tick.
`GET /occupation?cell=X` publie exactement `cell_id`, `rang` (0), `tick`, `date`, `base`, `batiments` et `logement` (copie de `/lieu`, ou `null` si absent).
`batiments` contient les seules maisons achevées, par `identifiant` croissant : `capacite` comme ci-dessus, `loges` au minimum de cette capacité et du total publié restant (0 pour une maison vide, -1 sans métiers calculés).
Ces comptes sont copiés dans `EtatPublie` à la publication, sans lecture du monde mutable à la requête ; le tri est une convention de présentation, sans attribution de familles dans le monde.
Âge, sexe, parenté, logement des autres métiers et sort des sans-logis (froid, départ, santé) restent de niveau 3, non simulés.

`GET /lieu?cell=X` porte `foyers` : par métier, trié par nom, ses
`personnes` et son nombre de `foyers`, dernier foyer incomplet compris
(10 974 mineurs font 2 195 foyers). Des métiers non calculés publient
`"foyers": -1`, jamais un dictionnaire deviné ; une cellule amorcée vide
publie `{}`. Ces documents sont copiés dans `EtatPublie` avec la
photographie du tick, dans le même appel que la population et les stocks ;
leurs octets naissent à la première lecture, puis restent : une lecture de
`/lieu` donne toute la cellule au même tick et ne consulte pas le monde
mutable. `/monde` ne les porte pas et reste léger ; le snapshot
de la CLI n'est pas touché.

## Le panier de marchandises

Le stock d'une cellule n'est pas un nombre : c'est un **panier**,
`Cell.stocks`, qui associe un nom de marchandise à des kilogrammes.

La nourriture y est une entrée comme une autre, sous la constante nommée
`MARCHANDISE_NOURRITURE` ; elle est seulement la seule que quelqu'un mange
(voir « Le commerce entre cellules »). L'argent et l'or des mines y attendent la frappe. Les dix-neuf
autres biens du monde n'y entrent pas : ils se comptent une fois par mois, par province (« Les marchandises »).

### Absence contre zéro

Deux états qu'il ne faut jamais confondre, et que le panier distingue :

| état du panier | ce que rend `lire_stock_marchandise` | ce que ça veut dire |
|---|---|---|
| la marchandise n'est pas une clé | `-1.0` | non calculé : cette cellule n'a jamais vu cette marchandise |
| la marchandise vaut `0.0` | `0.0` | **mesure réelle** : il y en a eu, il n'y en a plus |

C'est la règle 8 appliquée au stock : la sentinelle « non calculé » du projet
est `-1`, jamais `0`. Les deux seuls accès autorisés sont
`lire_stock_marchandise` et `ecrire_stock_marchandise`, définis dans
`sim/model.py` ; aucun autre module n'indexe `stocks` directement, et un
contrôle le vérifie.

`Cell.food_stock_kg` subsiste comme **propriété** déléguant à ces deux accès.
Ce n'est pas un champ : c'est le nom historique de l'entrée nourriture du
panier.

---

## Stock alimentaire initial

La **soudure** : au 1er janvier 1400, les greniers des foyers portent ce qui
reste de la récolte de 1399, de quoi manger jusqu'à la moisson.

### Formule

```
ration_du_jour = FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK / TICK_DURATION_DAYS
jours = jours_de_soudure(0)   # rang du 1er janvier ; (JOUR_DE_LA_MOISSON − 0) mod l'année = 212
food_stock_kg = population_finale × ration_du_jour × jours
```

La même formule vaut pour toute cellule, ville comprise : la ville a acheté
son grain avant l'hiver, et sa soudure est la ration de ses habitants, pas la
production de sa cellule. Chaque lieu garde le grain de ses foyers :
`amorcer_lieux` partage d'abord les habitants, puis
`_porter_la_soudure_dans_chaque_lieu` donne à chaque lieu la soudure de ses
habitants, et à la cellule leur somme exacte. Partagée par surface, comme les
autres paniers, la soudure donnait au bourg dense quelques semaines de vivres
et à ses champs plus d'un an : ses foyers partaient vers le mieux-vivre dès le
premier mois (le total au bout d'un an ne change
pas au point près, le chemin si). C'est un stock réel : il se mange, s'échange et se
transporte comme tout grain ; il n'est pas un plancher de survie, et rien ne
le renouvelle. La perte du grenier des foyers n'est pas simulée (niveau 3) :
la soudure n'en retire rien ; le jour où elle le sera, elle portera de quoi la
couvrir. La ration vaut 0,75 kg de grain par personne et par jour, une
fraction exacte en binaire : le stock vaut un nombre entier de kilogrammes
(habitants × 0,75 × 212, soit habitants × 159) ; stock lu et stock exporté
portent la même valeur, sans arrondi.

**Niveau 1, en ordre de grandeur** : 10,37 Mt pour l'Europe (65 217 511
habitants × 159 kg), 58 % de ce qu'elle mange en un an (17,85 Mt), les sept
douzièmes d'une récolte rentrée au 1er août.
**Niveau 2** : la date de la moisson, une seule pour toute la carte (le blé de
l'Europe du Nord et du Centre) — la Méditerranée moissonne en juin et
l'Égypte en avril, une limite déclarée ; la répartition entre cellules et
entre lieux, par habitants.

Invariant d'amorçage : toutes les cellules mangent sans faim ni dette au
premier tick ; celles sans ville restent en outre sous leur plafond local.
Après ce premier tick, aucune absence de famine n'est garantie.

**Ce que la soudure tient, et ce qu'elle ne tient pas** (graine 0, sans
joueur, IA active, 365 jours, `sim/tests/test_soudure.py`) : au 365e jour,
aucune cellule de la table de référence n'a perdu plus de la moitié de ses
habitants par la faim ; la pire, Pise, en perd 9,0 %. Paris n'en perd aucun par
la faim et garde 94,0 % de ses habitants, le reste partant ou mourant de mort
ordinaire ;
le monde passe de 65 217 511 à 64 299 993 habitants. À l'échelle de 1400, la
récolte du jour nourrit presque tout le monde, et la soudure ne porte que le reste :
au 90e jour, elle laisse mourir de faim 0,001 % des habitants de la table, quand la
réserve de cinq jours d'avant en tue 0,57 % (7,1 % à York), ce que la
contre-épreuve rejoue sur le même monde ; même avec cinq jours, aucune cellule ne
perd la moitié de ses habitants dans l'année (la pire, Étampes, en perd 14,7 %).
Le rayon d'une ville affamée (« La distribution à l'intérieur de la cellule ») ne
change aucun kilo de cette année : son épreuve est celle du tick.

C'est la **seule** marchandise présente au panier d'une cellule à l'amorçage.
Toutes les autres y entrent par l'extraction.

### Paramètres

| Constante | Valeur | Unité | Justification |
|---|---|---|---|
| `PAIN_KG_PAR_PERSONNE_PAR_JOUR` | 1.0 | kg de pain/personne/jour | Le bas de la fourchette de 1 à 1,5 kg de pain par personne et par jour au XIVe siècle (Wikipédia en anglais, Medieval cuisine) ; niveau 1 en ordre de grandeur |
| `GRAIN_KG_PAR_KG_DE_PAIN` | 0.75 | kg de grain/kg de pain | Le blutage retire le son, la pâte prend son eau ; niveau 2 |
| `FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK` | `PAIN_KG_PAR_PERSONNE_PAR_JOUR` × `GRAIN_KG_PAR_KG_DE_PAIN` × TICK_DURATION_DAYS = 0.75 | kg de grain/personne/tick | 1,0 × 0,75 kg de grain par jour ; 0,75 est exact en binaire, la soudure reste un nombre entier de kilos |
| `JOUR_DE_LA_MOISSON` | 212 | rang du jour dans l'année | Le 1er août : la moisson du blé rentrée en Europe du Nord et du Centre ; niveau 2. Remplace une réserve de cinq jours de ration plus un mois du manque des villes |

---

## Le rendement agricole et sa variabilité

### Formule (par tick)

```
yield_factor = rng.uniform(RNG_YIELD_LOW, RNG_YIELD_HIGH)
duree_jour   = duree_jour_h(jour, solstice_ete_h, solstice_hiver_h)  # de la cellule

food_produced = area_km2 × FOOD_PRODUCTION_KG_PER_KM2_PER_TICK × yield_factor
                × facteur_relief(classe de relief de la cellule)
                × facteur_eau(pluie_mm_par_an + crue_mm_par_an de la cellule)
                × facteur_saison(duree_jour)
                × facteur_agricole  # potentiel à bras suffisants
facteur_agricole = part_cultivee × (1 − part minière)
```

`FOOD_PRODUCTION_KG_PER_KM2_PER_TICK` est un rendement net par km² **cultivé** :
seule la part cultivée de la cellule le porte, et une plaine défrichée ne se
confond plus avec une forêt.

Le relief, l'eau, la saison, la part cultivée et la part minière sont lus dans
la carte. Une cellule dont la carte ne porte pas ces données ne se voit pas
attribuer une valeur par défaut — le moteur refuse, par `ReliefInvalideError`,
`PluieInvalideError`, `CrueInvalideError`, `ClimatInvalideError` ou
`PartCultiveeInvalideError` (règle 10 : l'absence ne s'invente pas en silence). Pour la pluie et la crue, il refuse
aussi `None`, les booléens, les valeurs non numériques, non finies ou
négatives ; zéro reste une mesure.

**Il n'y a qu'une seule formule de production alimentaire dans `sim/`.** Le
tick lui passe un rendement tiré au sort ; le plafond de survie lui passe le
rendement moyen. À bras suffisants, le plafond suit donc ce que le monde
produit vraiment, et c'est ce qui l'a fait suivre tout seul le
jour où le relief, puis la saison, ont modulé le rendement.

Le facteur de bras local multiplie chaque part de surface dans les deux maillons de production du
tick. Il suit la saison : la moisson manque de bras dans les lieux les plus sollicités.
Le plafond de survie et la production moyenne restent la récolte à bras
suffisants : le facteur ne peut que l'abaisser, donc le plafond reste une borne
supérieure. L'amorçage ne dépend pas des métiers et ne forme pas de cercle.

### Paramètres

| Constante | Valeur | Unité | Dérivation |
|---|---|---|---|
| `RENDEMENT_BRUT_KG_PAR_HA_ENSEMENCE` | 735.0 | kg/ha ensemencé | Le milieu des 470 à 1 000 kg/ha des grains en Angleterre de 1250 à 1450 (Broadberry 2008, cité par Wikipédia en anglais, Agriculture in the Middle Ages) |
| `HECTARES_PAR_KM2` | 100 | ha/km² | Conversion d'unité |
| `GRAINS_RECOLTES_PAR_GRAIN_SEME` | 4.34 | grains/grain | Blé de Battle Abbey en Sussex, 1350–1399 (Brandon 1972, même article) : un grain sur 4,34 retourne au champ comme semence |
| `PART_ENSEMENCEE_DE_LA_TERRE_CULTIVEE` | 2/3 | part | Assolement triennal : deux soles sur trois ensemencées, la troisième en jachère ; niveau 2 |
| `FOOD_PRODUCTION_KG_PER_KM2_PER_TICK` | 735 × 100 × (1 − 1/4,34) × 2/3 ÷ 365 × TICK_DURATION_DAYS ≈ 103,3 | kg/km² cultivé/tick | Rendement net par km² cultivé, semence et jachère déduites, ramené au jour. L'ancienne valeur (18 kg par km² de toute la terre, lue « 1 800 kg/ha à 36 % ») était fausse d'un facteur dix : 18 kg/km²/jour font 65 kg/ha/an, pas 1 800 |
| `RNG_YIELD_LOW` | 0.5 | — | Facteur multiplicatif minimum : mauvaise année (sécheresse, gel) à 50 % du rendement nominal |
| `RNG_YIELD_HIGH` | 1.5 | — | Facteur multiplicatif maximum : bonne année à 150 % du rendement nominal |

**Le facteur de relief** — fidélité niveau 2, ordres de grandeur plausibles,
jamais sourcés. La plaine vaut 1 : aucune classe ne produit plus que le
nominal.

| Constante | Valeur |
|---|---|
| `FACTEUR_RELIEF_PLAINE` | 1.0 |
| `FACTEUR_RELIEF_COLLINE` | 0.80 |
| `FACTEUR_RELIEF_MARAIS` | 0.50 |
| `FACTEUR_RELIEF_MONTAGNE` | 0.45 |
| `FACTEUR_RELIEF_HAUTE_MONTAGNE` | 0.15 |

**Le facteur d'eau** — fidélité niveau 2, plausible et jamais sourcée. Un
champ sans eau ne donne rien ; sous le seuil bas, la terre ne nourrit que le
parcours des troupeaux. Entre les seuils, le facteur monte en ligne droite ;
au seuil haut et au-delà, il vaut exactement 1 et ne punit pas l'excès d'eau.
Son plancher est strictement positif parce qu'un désert de 1400 n'est pas
inhabité. La crue annuelle du Nil vaut 600 mm équivalents : elle dépasse le
seuil haut afin qu'une cellule traversée ait un facteur d'eau exactement égal
à 1, quelle que soit sa pluie. Cette valeur est de niveau 2, plausible et
jamais sourcée. La crue est tout ou rien à l'échelle de la cellule : toute une
cellule traversée est arrosée, même au-delà de la vallée réelle ; cette
anomalie de niveau 2 est déclarée.

| Constante | Valeur | Sens |
|---|---|---|
| `PLUIE_SANS_CULTURE_MM` | 250.0 | À égalité ou dessous, pas de culture pluviale |
| `PLUIE_PLEINE_CULTURE_MM` | 400.0 | À égalité ou dessus, l'eau ne limite plus |
| `CRUE_EQUIVALENT_PLUIE_MM` | 600.0 | Eau laissée aux champs par la submersion annuelle du Nil |
| `FACTEUR_EAU_PLANCHER` | 0.05 | Nourriture tirée du parcours des troupeaux |

**Le facteur de saison** — fidélité niveau 2 également. Il compare la durée du
jour de la cellule à l'équinoxe :
`max(0, 1 + SENSIBILITE_SAISON × (duree_jour − DUREE_JOUR_EQUINOXE_H) / DUREE_JOUR_EQUINOXE_H)`.

| Constante | Valeur | Unité | Dérivation |
|---|---|---|---|
| `DUREE_JOUR_EQUINOXE_H` | 12.0 | h | Niveau 1 : douze heures partout, à l'équinoxe |
| `SENSIBILITE_SAISON` | 0.5 | — | Sensibilité du rendement à l'écart de durée du jour ; niveau 2 |
| `JOUR_SOLSTICE_ETE` | 172 | rang | Solstice d'été ; celui d'hiver s'en dérive par une demi-année |

Le plancher à zéro n'est pas un paramètre de calibration mais un **invariant
physique** : une cellule ne produit jamais une quantité négative.

### Les trois régimes de production

`tick(world, rng, numero_tick)` produit de trois façons, selon ce que
l'appelant lui donne. C'est à connaître avant d'écrire un lot qui appelle le
tick : deux de ces régimes ne jouent pas la saison du jour.

| ce que reçoit le tick | ce que joue la production |
|---|---|
| un monde sans carte | ni relief, ni eau, ni saison — le nominal seul |
| une carte, **pas** de `numero_tick` | le relief, l'eau et le facteur de saison **moyen sur l'année** |
| une carte **et** un `numero_tick` | le relief, l'eau et la saison du jour dérivé du numéro de tick |

Le deuxième régime est le piège : un appelant sans compteur n'obtient pas
« le premier jour de l'année », il obtient une année moyennée. C'est un choix
et non un défaut — une mesure qui ne compte pas les ticks ne doit pas hériter
d'un mois d'hiver arbitraire — mais un lot qui mesure la production doit dire
lequel des trois régimes il fait jouer.

### L'équilibre que ces valeurs produisent

Le monde amorce une part de la population que sa production moyenne peut
nourrir. Part cultivée, relief, eau et part minière abaissent ensemble ce plafond, sans
qu'aucune densité soit posée à part. La variabilité `[0.5, 1.5]` crée ensuite
des ticks de surplus qui alimentent le commerce et des ticks de manque qui
créent de la dette.

La saison, elle, ne creuse rien **sur l'année** : `facteur_saison_moyen_annuel`
vaut 1 pour une cellule dont les deux solstices sont symétriques autour des
douze heures d'équinoxe, ce que la carte figée donne aujourd'hui. Elle déplace
la récolte à l'intérieur de l'année — creux d'hiver, pic d'été — sans changer
le total annuel. Cette moyenne est **calculée jour par jour**, jamais supposée
égale à 1 : le jour où la carte porterait des durées dissymétriques, le moteur
suivrait sans qu'on y touche.

C'est voulu — un monde qui démarre à l'équilibre exact ne montre ni famine ni
commerce. Aucun chiffre mesuré n'est cité ici : voir « Ce qui dit que le monde
vit », plus bas, et `py -m sim --ticks 20 --json` pour l'état du jour.

---

## L'extraction minière

L'extraction sort des mines l'argent et l'or (`MARCHANDISES_MONNAYEES`), que la frappe prend chaque mois (« La monnaie et
le trésor »). Le fer, le sel, le cuivre, l'étain et l'alun se comptent au mois, avec les autres biens (« Ce que donne la
terre, ce que font les métiers »). Le plomb, le mercure et le charbon occupent leurs mineurs et ne donnent rien encore.

La carte porte, cellule par cellule, une liste de **gisements nommés** de 1400.
Leur emplacement et leur ressource sont de **niveau 1** — ils ont une source.
Ce que le moteur en tire est de **niveau 2**.

### Formule (par gisement, par tick)

```
extraction = population × EXTRACTION_KG_PAR_HABITANT_PAR_TICK × facteur_richesse(richesse)
```

Les extractions d'une même cellule se cumulent **par ressource** : deux
gisements de fer alimentent la même entrée du panier.

| Constante | Valeur | Unité | Ordre de grandeur |
|---|---|---|---|
| `EXTRACTION_KG_PAR_HABITANT_PAR_TICK` | 0.02 | kg/hab/tick | niveau 2, jamais sourcé |
| `FACTEUR_RICHESSE_MAJEURE` | 2.0 | — | niveau 2 |
| `FACTEUR_RICHESSE_NOTABLE` | 1.0 | — | niveau 2 |
| `FACTEUR_RICHESSE_MINEURE` | 0.4 | — | niveau 2 |

### Ce qui se refuse, et ce qui s'ignore

- une **richesse inconnue** — présente mais hors des trois classes dérivées —
  lève `RichesseGisementInvalideError` en nommant la cellule et le gisement ;
- un enregistrement **incomplet** — sans ressource ou sans richesse — est
  ignoré sans erreur. C'est la sonde du snapshot qui l'exige : elle injecte des
  enregistrements partiels, et le moteur ne doit pas les prendre pour des
  gisements ;
- une **ressource inconnue** est acceptée : elle occupe ses mineurs et n'entre pas au panier.

### La limite d'aujourd'hui

L'extraction est calculée sur la **population entière** : personne n'est
affecté à la mine, elle tourne en plus des champs. C'est exactement ce que la
division du travail doit défaire.

---

## Le déficit alimentaire et la mortalité

### Champ `food_deficit_kg`

La nourriture qui a manqué est une **dette**, pas un oubli. Sentinelle `-1.0`
= non encore calculé (règle 8 : zéro est une mesure réelle, jamais un aveu).

- Si `consommation > stock` après production et commerce :
  `food_deficit_kg += (consommation − stock)` et le stock de nourriture est
  mis à zéro.
- Si la cellule a un surplus, la dette est remboursée par des kilogrammes
  réels — voir « La récupération physique du déficit ».

### La mortalité

Après consommation et faim, chaque lieu habité meurt chaque jour d'une **mort
ordinaire**, faim ou non, plus de sa propre faim. La faim locale
(`duree_faim_ticks`) dit le manque du jour ; c'est la dette locale
(`dette_alimentaire_kg`) qui décide des décès par la faim. Son report local
`mortality_remainder`, flottant initialisé à `0.0`, conserve les fractions :

```
si population > 0 :
    faim  = min(dette_alimentaire_kg / population × HUNGER_DEATH_SCALE × facteur,
                MAX_DEATH_RATE_PER_TICK)                 (0 sans dette)
    taux  = morts_ordinaires_par_habitant_par_tick() × ordinaire + faim
    brut  = population × taux + mortality_remainder
    morts = int(brut)
    mortality_remainder = brut − morts
    population -= min(population, morts)
```

`facteur` et `ordinaire` viennent du registre des modificateurs (grandeurs `mortalite`
et `mort_ordinaire`) : le premier, comme le plafond, ne porte que sur la faim ; le
second, que sur la mort ordinaire. Un lieu vide
ne meurt pas et son report reste intact. Un décès ne rembourse aucune dette.
Les morts des lieux sont totalisés : une seule application cellulaire retire les
personnes des métiers au prorata, plus forts restes compris. La dette du bourg
d'une place assiégée est bornée avant ce maillon (« La guerre »). La population
cellulaire égale alors exactement la somme des lieux. Un métier tombé à zéro
disparaît ; les métiers ne décident pas des morts.

**Sans lieux**, le repli suit la même règle sur la cellule : `food_deficit_kg`
et la population cellulaire, avec le report `Cell.mortality_remainder` et sa
sentinelle `-1.0` lue comme zéro. Avec lieux, ce report cellulaire ne commande
plus les décès et n'est pas réinitialisé. Aucun nouvel aléa n'intervient.

**La mort ordinaire.** `mort_ordinaire_annuelle = 0,039` dans
`jeu/data/population.toml`, ramenée au tick (÷ `CALENDAR_DAYS_PER_YEAR` ×
`TICK_DURATION_DAYS`) par `morts_ordinaires_par_habitant_par_tick`. C'est une
règle de niveau 2, plausible, jamais sourcée, recalée sur un ordre de grandeur
de niveau 1 : vers 1400, une population qui mange à sa faim compte autour de
quarante morts pour mille habitants par an. Le fichier se lit une seule fois
par tick (`constants.une_lecture_de_la_population`) ; le lecteur refuse, en
nommant la clé et le fichier, un fichier ou une clé absents, un booléen, une
chaîne et une valeur hors de [0, 1] ; 0 coupe la mort ordinaire.

| Constante | Valeur | Unité | Ordre de grandeur |
|---|---|---|---|
| `MORTALITE_PAR_RATION_DE_DETTE` | 0.01 | part/tick | Un jour de ration en dette par tête tue 1 % des habitants par tick ; proxy paramétrique |
| `HUNGER_DEATH_SCALE` | `MORTALITE_PAR_RATION_DE_DETTE` / `FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK` = 0,01 / 0,75 ≈ 0,0133 | 1/(kg/personne) | Il se dit par ration : un jour de ration en dette par tête tue 1 % des habitants par tick, quelle que soit la ration (1 kg de dette par tête → 1,33 %). Une famine médiévale sévère est documentée à 10–30 % de mortalité annuelle sur les populations les plus touchées, soit 0,03–0,08 %/jour ; cette échelle permet à une dette de plusieurs rations par tête d'atteindre quelques pour cent par jour. |
| `MAX_DEATH_RATE_PER_TICK` | 0.10 | — | Plafond de 10 % par tick sur la faim : pas d'effondrement instantané, même à dette extrême. |
| `mort_ordinaire_annuelle` (`population.toml`) | 0.039 | part/an | Niveau 2, recalé sur environ quarante morts pour mille par an |

**Il n'y a pas de plancher `max(1, …)`.** Une famine légère ne tue plus au
moins une personne par lieu et par tick : le report de la fraction
(`mortality_remainder`, plus bas) fait ce travail correctement, sans inventer
de mort.

> Les formules antérieures — plancher de mortalité binaire, récupération de
> dette multiplicative `D × (1 − r)`, seuil de coupure `DEFICIT_ZERO_EPSILON` —
> ne sont plus décrites ici. Une formule morte décrite au présent piège le
> lot suivant. Elles sont dans l'historique git, avec les raisons de leur
> retrait dans les messages de commit.

---

## La natalité

Après la mortalité, chaque lieu vivant fait des enfants selon sa propre
abondance : sa faim locale `duree_faim_ticks` et sa dette locale
`dette_alimentaire_kg` doivent être nulles. Le report local
`natalite_remainder` est un flottant initialisé à `0.0`.

```
si duree_faim_ticks == 0 et dette_alimentaire_kg == 0 et population > 0 :
    brut       = population × naissances_par_habitant_par_tick() + natalite_remainder
    naissances = int(brut)
    natalite_remainder = brut − naissances
    population += naissances
```

La population utilisée est celle du lieu après mortalité. Un lieu vide ne
fait pas d'enfant. La faim ou la dette bloquent les naissances et conservent
son report : manger aujourd'hui ne suffit pas si la dette demeure. Ni faim
ni dette d'un autre lieu ne bloquent ses enfants. Un champ rassasié peut donc
grandir pendant que son bourg meurt ; couper les chemins peut augmenter la
population totale de la cellule. C'est une règle de niveau 2, plausible,
jamais sourcée.

Les naissances sont totalisées, puis ajoutées une fois aux métiers de la
cellule au prorata, plus forts restes compris. Les métiers ne décident pas
des naissances. Après ce maillon, la somme des lieux retrouve exactement la
population cellulaire.

**Le taux** vient de `jeu/data/population.toml` : `natalite_annuelle = 0,040`,
ramenée au tick (÷ `CALENDAR_DAYS_PER_YEAR` × `TICK_DURATION_DAYS`) par
`naissances_par_habitant_par_tick`. Il est de niveau 2, plausible, jamais
sourcé, recalé sur un ordre de grandeur de niveau 1 : vers quarante naissances
pour mille habitants par an, presque autant de morts. Les deux taux se lisent
dans le fichier une seule fois par tick (`constants.une_lecture_de_la_population`,
sur le modèle de `une_lecture_des_departs`) ; le lecteur refuse, en nommant la
clé et le fichier, un fichier ou une clé absents, un booléen, une chaîne et une
valeur hors de [0, 1] ; 0 coupe le taux.

**Conséquence à connaître** : un lieu nourri et sans dette gagne environ un
pour mille de ses habitants par an (0,040 − 0,039).
`test_lieux.py::test_mort_ordinaire_tient_un_lieu_nourri` le prouve : 6 000
habitants, 90 jours, moins de 0,3 % de variation ; sans mort ordinaire, la
hausse revient. Sur 90 jours de la graine 0 (chemin de `forge`, sans IA), le
monde passe de 65 217 511 à 65 232 997 habitants.

| Constante | Valeur | Unité | Ordre de grandeur |
|---|---|---|---|
| `natalite_annuelle` (`population.toml`) | 0.040 | part/an | niveau 2, recalé sur environ quarante naissances pour mille par an |

**Sans lieux**, le repli conserve les conditions cellulaires
`penurie_du_tick == 0` et `food_deficit_kg == 0`, la population après mortalité
et `Cell.natalite_remainder`, sentinelle `-1.0` lue comme zéro. Avec lieux,
ce report cellulaire ne commande plus les naissances et reste intact.
Le report empêche la stérilité des petits lieux par arrondi.
La migration qui suit prélève les seuls lieux affamés et accueille dans les
lieux de la cellule d'arrivée à proportion de leur nourriture (hors du bourg
d'une place assiégée), sans déplacer leurs reports locaux ; seuls son report et le prorata des métiers
restent cellulaires.

---

## Les départs

Deux étapes successives, chacune sur sa photo. **Aucun kilogramme ne bouge avec les partants.**

### La famine

Après mortalité et natalité, la migration de famine garde les règles ci-dessous.

#### Qui part

Après mortalité et natalité, seuls les lieux vivants dont `duree_faim_ticks > 0`
fournissent des partants. La population source est la somme de leurs habitants :
un champ rassasié reste chez lui, même si son bourg manque. Sans lieu affamé,
aucun départ ni consommation du report ; une dette seule ne suffit pas.
Sans lieux, la pénurie du tick strictement positive et la population cellulaire
conservent le calcul historique.

```
brut     = habitants_affamés × FRACTION_MIGRANTE_PAR_TICK + migration_remainder
partants = int(brut)
```

| Constante | Valeur | Unité | Ordre de grandeur |
|---|---|---|---|
| `FRACTION_MIGRANTE_PAR_TICK` | 0.01 | — | part des habitants des lieux affamés qui s'en va en un tick ; niveau 2 |

Les départs se prélèvent à proportion des habitants de ces seuls lieux,
en entiers par plus forts restes, égalités par rang croissant. Aucun lieu
ne perd plus que sa population. Le report migratoire reste cellulaire.

#### Où l'on va

Vers les cellules voisines d'adjacence **dont il reste de la nourriture après
consommation**, pondérées par ce reste.

Le poids d'une destination est son **stock de nourriture post-consommation**,
lu sur un instantané pris avant tout mouvement. Ce n'est pas un surplus
recalculé : le maillon consommation a déjà prélevé la ration et déjà remboursé
la dette, et ce qui subsiste dans le panier est exactement ce qui reste à
manger. Un surplus recalculé à partir de la population aurait compté deux fois
la ration du tick.

**Le poids ne dépend pas de la population de la destination.** Deux voisines
avec le même reste attirent autant, qu'elles soient grandes ou petites : ce qui
attire est ce qu'il y a à manger, pas le nombre de bouches déjà présentes.

La répartition entre destinations est proportionnelle aux poids, en parts
entières, le reliquat allant aux plus fortes fractions, les égalités départagées
par `cell_id` croissant. Personne ne se perd dans l'arrondi.

Dans la cellule d'accueil, les arrivants se partagent entre ses lieux, bourg
(rang 0) et champs, à proportion de leur nourriture (`partager`, rangs
croissants, même vides d'habitants) : des réfugiés vont où il y a à manger, et
non tous au bourg. Un panier vide n'en reçoit aucun. Si un reste d'arrondi
laisse de la nourriture à la cellule sans un grain dans ses lieux, le partage
se fait à parts égales.

#### La place assiégée

Le bourg d'une place assiégée (`guerre.places_assiegees`) ne fournit aucun
partant et ne reçoit personne. Les autres lieux de sa cellule restent ouverts :
leurs affamés partent, et la cellule attire du poids de leur seule nourriture,
le panier du bourg ne comptant pas ; ses arrivants se partagent entre ces seuls
lieux, à proportion de leur nourriture.

#### L'atomicité de la famine

Deux règles, qui font que la migration est un déplacement et non une diffusion :

- **une personne ne traverse qu'une arête par tick** ;
- **une cellule qui reçoit des arrivants n'en envoie pas le même tick.** Les
  départs d'une cellule receveuse sont annulés, pas différés. Ses habitants
  anciens restent aussi sur place ; les lieux ne sont modifiés qu'après cette annulation.

Le report de fraction (`migration_remainder`, sentinelle `-1.0`) empêche une
petite cellule affamée d'être immobile par arrondi.

Le solde de la cellule, entrées moins sorties, quitte ou rejoint ses métiers
au prorata. Les arrivants prennent les métiers de la cellule d'arrivée ;
dans une cellule sans métier, ils sont paysans. `_ajouter_par_les_foyers` ou
`_retirer_par_les_foyers` applique ce solde une seule fois.
Aucun kilo, dette, faim ni report de mortalité ou natalité ne voyage.
Départs et accueil sont de niveau 2, plausibles, jamais sourcés ; délais,
bagages et métiers propres aux lieux ne sont pas simulés (niveau 3).

### Le mieux-vivre

Après la famine, `departs.appliquer_departs` photographie les lieux habités.
La réserve nette en jours vaut (nourriture moins dette) / ration des habitants ;
la ration journalière dérive de la consommation et de `TICK_DURATION_DAYS`.
La réserve est la formule de `departs.reserve_en_jours`, que sert `GET /lieux` : un stock
négatif ou absent compte pour rien, et une dette plus lourde que le stock rend une réserve
négative. La photo (`departs._photographier`) la calcule sur place, avec une seule lecture
du panier par lieu, et la ration par `departs.ration_journaliere` ;
`test_lieux.py::test_lieux_servis_leurs_reserves_sont_celles_du_mieux_vivre` prouve,
bit pour bit, que chaque lieu habité y porte la réserve servie.

**Le bourg et ses champs comptent sur le même grain.** Le bourg mange son panier
puis tire sur ses champs : un panier de bourg vide à côté de champs pleins n'est
pas la faim, et le grain appelé au bourg est aussi celui qu'il rend à ses champs.
La réserve d'un lieu seul ne dit donc ni ce qui retient ni ce qui attire. Soit,
dans une cellule, `b` la réserve propre du bourg et `m` la réserve de la cellule
entière : la nourriture de ses lieux habités, moins leurs dettes, rapportée à la
ration de tous leurs habitants.

| lieu | ce qui y retient, sans faim (`duree_faim_ticks == 0`) | ce qui y retient s'il a faim | ce qui attire vers lui |
|---|---|---|---|
| le bourg | `max(b, m)` : ses champs le nourrissent | `b` | `min(b, m)` : son grain est aussi celui de ses champs |
| un champ | `max(sa réserve, min(m, b))` : ce que le bourg peut lui rendre | sa réserve | sa réserve |

Le bourg d'une place assiégée ne nourrit ni n'est nourri : chaque champ de sa
cellule garde sa réserve seule, comme dans une cellule sans bourg habité.
Tout se compte au plus à `abondance_jours = 365` (`jeu/data/departs.toml`, niveau 2) :
qui a devant soi un an de pain, jusqu'à la moisson suivante, ne déménage pas pour
en voir deux.
`GET /lieux`, le registre et les alertes servent toujours la réserve propre du lieu.

On part quand ce qui attire là-bas dépasse ce qui retient ici d'un écart
strictement supérieur à `ECART_DE_DEPART_JOURS = 30`.
Le taux et son plafond sont **annuels** et vivent dans `jeu/data/departs.toml`, relus
une fois par appel : le fichier s'y ouvre une seule fois (`constants.une_lecture_des_departs`).
Par tranche entière de 30 jours d'écart, `taux_annuel_par_tranche = 0.005`
donne la part des habitants qui part en un an, plafonnée par `plafond_annuel = 0.03` :

```
part_du_jour = min(taux_annuel_par_tranche × tranches, plafond_annuel)
               / (CALENDAR_DAYS_PER_YEAR / TICK_DURATION_DAYS)
brut         = depart_remainder + habitants × part_du_jour × facteur
partants     = floor(brut / TAILLE_FOYER) × TAILLE_FOYER
depart_remainder = brut − partants
```

Le facteur est celui du registre des modificateurs (grandeur `departs`), la part bornée à 1.
Seuls des foyers entiers partent ; la fraction attend au report du lieu (`depart_remainder`,
en personnes, toujours dans [0, `TAILLE_FOYER`)), qui la porte au jour suivant. Un lieu vide,
un lieu sans destination meilleure et tous les lieux d'une cellule où personne ne peut partir
retrouvent un report nul : la raison de partir disparue, rien n'attend. Un lieu ne fait jamais
partir plus de foyers qu'il n'en compte ; si cette garde mord, son report repart de zéro.
Hors famine, un lieu ne perd donc en `n` jours qu'au plus
`plafond_annuel × n / CALENDAR_DAYS_PER_YEAR` de ses habitants, à un foyer près : trois pour
cent par an. `test_distribution_interieure.py::test_mieux_vivre_ne_vide_pas_un_lieu_nourri`
le prouve sur 120 jours de la graine 0 ; l'ancien taux quotidien, plafonné à 1 % par jour,
y vidait le pire lieu nourri de 67 % de ses gens.
Le taux annuel garde aussi au bourg les gens d'une ville affamée : l'ancien taux vidait le
bourg de Paris ou de Gand vers ses champs et masquait sa disette. Gardés au bourg, ils ne
vont plus au grain : c'est le grain des champs qui monte vers eux, par les chemins
intérieurs qu'élargit le rayon d'une ville affamée (« La distribution à l'intérieur de la
cellule »). Ni le taux ni le plafond n'en dépendent.
**Un lieu n'accueille pas plus qu'il ne peut loger** (niveau 2 : il faut des maisons et de la
terre pour s'établir). Le mieux-vivre se fait en deux temps, sur la même photo. D'abord, chaque
lieu dont des gens partiraient prend sa destination et ses partants bruts du jour, `habitants ×
part_du_jour × facteur`, sans le report. Puis, par destination, quand leur somme dépasse ce
qu'elle accueille ce jour, chaque part est réduite dans le même rapport, avant le report et les
foyers entiers :

```
accueil_du_jour = habitants de la destination × accueil_annuel / (CALENDAR_DAYS_PER_YEAR / TICK_DURATION_DAYS)
part_du_jour    = part_du_jour × min(1, accueil_du_jour / somme des partants bruts vers elle)
```

`accueil_annuel = 0.03` (`jeu/data/departs.toml`, un nombre de 0 à 1) vaut pour toute
destination, voisine ou de la même cellule. Le mieux-vivre ne fait donc grandir un lieu que de
trois pour cent par an, jour après jour (3,05 % au plus composés, aux reports près), si
nombreux que soient ceux qu'il attire. La migration de famine n'est pas bornée.

Destination : le lieu de la cellule qui attire le plus, sinon le bourg habité voisin
qui attire le plus ; égalités par `(cell_id, rang)`. Le bourg d'une place assiégée sort de la photo :
il ne part ni ne reçoit, et son report de départ retombe à zéro. Les soldes s'appliquent simultanément,
avec métiers au prorata entre cellules. Un lieu peut envoyer et recevoir sur sa photo :
les interdictions de renvoi et de double traversée ci-dessus concernent seulement la famine.
Ni kilo, dette, faim ni report ne voyage ; aucun maître ni taux de prélèvement n'est lu.
Lieux vides et cellules sans lieux ne participent pas. Aucun aléa ni partage général
après les mouvements. Niveau 2 : plausible, jamais sourcé, mais recalé sur un ordre de
grandeur de niveau 1 : en temps normal, une population ne bouge que de quelques pour mille
par an. Délais, bagages et métiers propres aux lieux : niveau 3, non simulés.

**Preuve annuelle à Bar.** Deux copies du même `World.charger(0)`, graine 0,
avec `random.Random(0)`, jouent 365 ticks de 0 à 364 ; seule la part de
`seigneurie-1` diffère, les autres maisons gardent la coutume. Ses routes
fixent les mêmes quatre lieux initiaux de la cellule 10430, comptés en foyers
complets :
- part 0,15 : quelques dizaines de foyers quittent le domaine ;
- part 0,3 : plusieurs fois davantage.
Une part plus lourde fait partir davantage de foyers, et cette direction seule est prouvée. À la coutume,
l'écart de réserve avec les voisins ne franchit pas une tranche : aucun foyer ne part.
Bien au-delà de `PART_MAXIMALE`, la faim tue en masse et moins de foyers quittent le domaine.
Ce sont les sorties brutes effectivement appliquées par le mieux-vivre,
en habitants divisés par `TAILLE_FOYER`, observées dans la boucle livrée,
avec sources et destinations. Les mouvements internes restent séparés ;
les arrivées ne retranchent rien aux sorties d'un lieu qui envoie aussi.
À chaque étape, leur somme concorde avec le retour mondial et leurs deltas
avec les populations, sans faire voyager stocks, dette, faim ou reports.
Cette mesure est de niveau 2, plausible, jamais sourcée.

---

## Ce qui dit que le monde vit

Il n'y a **pas de prédiction analytique** de la fraction de survivants. Il y a
trois propriétés, mesurées sur le moteur, dans `sim/tests/test_survie.py`.

**1. Le monde ne s'éteint pas et ne nourrit pas plus de monde qu'il ne produit.**

```
plafond = production_moyenne_du_monde / (ration × population_de_départ)
0 < fraction_de_survivants ≤ plafond
```

Le plafond est **dérivé du moteur** : `production_moyenne_kg_par_tick()` appelle
la même et unique formule que le tick emploie, avec le rendement moyen au lieu
d'un tirage. Il ne peut donc pas diverger de ce que le monde produit — et il a
suivi tout seul le jour où le relief a modulé le rendement, sans qu'aucun test
de survie ait à changer.

Ce que son dépassement voudrait dire : la population survivante mange plus que
le monde ne produit, donc des kilogrammes apparaissent ailleurs que dans la
production. Un commerce qui duplique, une consommation qui ne prélève pas, une
dette effacée sans surplus pour la payer : tout cela se voit ici.

**2. La survie répond à la mortalité.** `s(HDS×0.5) > s(HDS) > s(HDS×2)`.

**3. La survie répond à la nourriture.** `s(production) > s(production÷2)`.

La démographie répond aussi à la natalité, par la même méthode : le taux
remplacé en mémoire change la population d'arrivée.

### Pourquoi la direction, et pas la valeur

Le modèle précédent prédisait la valeur **absolue** de la fraction de
survivants : capacité de charge, oscillateur déficit/population, espérance du
manque, trois tolérances dérivées, horizon de 1 000 ticks. Il occupait 262 des
358 lignes de `sim/constants.py`.

Sa dérivation suppose **une** capacité de charge globale, `cap = F × ȳ / C`.
Cette grandeur cesse d'exister dès que la production varie d'une cellule à
l'autre — c'est-à-dire dès que le relief joue. Mesuré, en
faisant jouer le relief : la survie tombe à **0,447** contre une prédiction de
**0,797 ± 0,101** — 3,5 fois la tolérance. Le test devient rouge sans qu'aucun
défaut n'existe, et la seule issue commode est d'élargir la tolérance après
avoir vu la mesure. C'est la calibration après mesure, que ce document
interdisait ailleurs.

La garde payée par un vrai défaut est conservée intacte : le critère de survie
ne doit pas être **aveugle aux constantes qui gouvernent la mort** — c'est ce
qu'on reprochait à un critère antérieur, où une famine deux fois plus
meurtrière passait le même contrôle. La propriété n° 2 la tient directement,
sur le moteur, et survit à tout changement du modèle de production. Rouge
prouvé : avec une mortalité qui ignore `HUNGER_DEATH_SCALE`, les trois régimes
rendent la même fraction et le test échoue.

### Sur les valeurs mesurées citées dans ce document

Elles sont datées et elles vieillissent. La règle 12 le dit pour les empreintes
de parité, et vaut ici : **un compteur se cite par son nom, pas par sa valeur.**
Une révision antérieure de ce document affirmait quatre compteurs qui étaient
tous faux, de deux à trente fois, parce qu'ils dataient d'un moteur deux
révisions plus vieux — et ce document est celui d'où les lots sont découpés.

Aucune valeur mesurée n'est donc citée comme une propriété du modèle. Pour
connaître l'état du monde : `py -m sim --ticks 20 --json`.

---

## Le commerce entre cellules

Le maillon commerce transporte **toute marchandise présente dans le monde**,
pas seulement la nourriture. La liste des marchandises jouées est **dérivée**
des paniers du monde à chaque tick, plus la ration alimentaire, dans un ordre
stable — jamais une liste écrite à la main.

### La capacité d'une arête

Elle se calcule à **un seul endroit** du moteur, en deux facteurs qui se
composent :

```
base    = DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK × (shared_length_m / METRES_PAR_KM)
goulot  = min(facteur_transport(relief de a), facteur_transport(relief de b))
apport  = DEBIT_ROUTE_KG_PAR_M_PAR_TICK × somme des largeurs achevées vers cette porte
capacité = (base + apport) × goulot
```

| Constante | Valeur | Unité | Ce que c'est |
|---|---|---|---|
| `DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK` | 200.0 × TICK_DURATION_DAYS | kg/km/tick | Niveau 2. Calibré pour qu'une frontière d'un kilomètre rende exactement l'ancienne capacité plate. |
| `METRES_PAR_KM` | 1000.0 | — | Conversion d'unité, pas un réglage. Lue par `metres_par_km()`. |
| `TRADE_CAPACITY_KG_PER_EDGE_PER_TICK` | 200.0 × TICK_DURATION_DAYS | kg/arête/tick | **Repli seul** : employé uniquement par une arête qui ne porte pas `shared_length_m`. Une arête qui la porte n'y touche jamais. |

**Ces débits sont des débits, pas des rations.** `DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK`
(200), `TRADE_CAPACITY_KG_PER_EDGE_PER_TICK` (200),
`DEBIT_KG_PAR_KM_DE_COTE_PAR_TICK` (2 000) et `DEBIT_ROUTE_KG_PAR_M_PAR_TICK`
(5 000) disent ce que porte un charroi ou une batellerie ; la ration n'y entre
pas, et ils sont gardés. Le monde porte plus d'habitants (×1,87) qui mangent
moins (0,75 kg au lieu de 2) : leurs besoins en kilos baissent, le produit
1,87 × 0,75 / 2 valant environ 0,70. Sur 90 jours de la graine 0 (chemin de
`forge`, sans IA), le monde compte 647 morts de faim pour 65 millions
d'habitants, dans 15 cellules : aucune capacité ne fait de famine, aucune n'est
relevée.

**Ce que cette forme dit du monde.** Une longue frontière commune laisse passer
plus de convois qu'un contact ponctuel : il y a plus de chemins, plus de gués,
plus de cols. Cette base décrit la perméabilité brute d'une frontière.
L'apport routier est de niveau 2 : `DEBIT_ROUTE_KG_PAR_M_PAR_TICK =
5000.0 * TICK_DURATION_DAYS`, relu à chaque appel. La somme des largeurs
achevées vers l'autre cellule, aux deux bouts et en ordre stable, sert le
même plafond dans les deux sens et pour toutes les marchandises : 4 m
ajoutent 20 000 kg en plaine, 6 000 kg en montagne. Sans carte, goulot = 1.
Sans apport, les opérations et retours restent exactement ceux de la base.

**Le facteur de transport du relief** — niveau 2, échelle distincte de celle de
la production : un marais se traverse mal et produit mal, sans coïncidence
garantie entre les deux tables.

| Constante | Valeur |
|---|---|
| `FACTEUR_TRANSPORT_PLAINE` | 1.00 |
| `FACTEUR_TRANSPORT_COLLINE` | 0.70 |
| `FACTEUR_TRANSPORT_MARAIS` | 0.40 |
| `FACTEUR_TRANSPORT_MONTAGNE` | 0.30 |
| `FACTEUR_TRANSPORT_HAUTE_MONTAGNE` | 0.10 |

C'est bien un **goulot**, un `min` et non un produit : franchir une chaîne
coûte le pire des deux bords, pas leur moyenne. Une longue frontière de haute
montagne reste une mauvaise frontière.

**Le refus de deviner.** Une longueur de frontière non numérique — chaîne,
booléen, `NaN` — lève `LongueurFrontiereInvalideError` en nommant les deux
`cell_id`. Une longueur **absente** n'est pas une invalide : elle active le
repli. Une longueur **nulle** est valide : base zéro mesurée, mais une route
achevée avec porte peut y ajouter son débit. Les données invalides restent refusées.

**Le plafond est partagé entre les marchandises** pour la durée du tick : ce
qu'une arête a laissé passer en blé n'est plus disponible pour le fer. Il n'y a
qu'un seul convoi.

**Le rayon d'une ville affamée** (niveau 2 : plausible, jamais
sourcé). La formule ci-dessus ne change pas. Ce qui change, c'est la capacité
du tick que `_apply_commerce` pose à l'appel extérieur : toute arête dont un
bout est une cellule affamée (voir « Besoin, surplus et allocation ») voit sa
capacité du tick multipliée par `R = rayon_ville_affamee_jours`, déclaré dans
`jeu/data/commerce.toml`. `R` vaut **6** : le charroi d'un rayon
de six jours se rassemble sur la frontière de la ville. C'est la batellerie et
le charroi qui montent vers une grande ville, pas une route de plus. Un
entier de 1 au moins ; avec `R = 1`, la capacité est celle d'avant, au bit
près. Sans relevé des champs (`populations_soutenables` vaut `None`), aucune
cellule n'est affamée et rien ne change. La population lue est celle du début
du maillon, et seules les arêtes des cellules affamées sont parcourues, par un
index des arêtes par cellule (`_aretes_par_cellule`), bâti une fois par liste
d'adjacence et gardé sur le monde, hors sauvegarde.

### Besoin, surplus et allocation

Le commerce précède la consommation. Le « besoin » d'une cellule n'est donc pas
sa dette cumulée, mais le **manque prévisible du tick courant** :

```
ration(c)  = population_c × consommation_unitaire(marchandise)
garde(c)   = ration(c)                                              si c n'est pas affamée
           = max(ration(c), N × ration(c) / TICK_DURATION_DAYS)     si c est affamée
appel(c)   = P × (population_c − soutenable_c) × consommation_unitaire   si c est affamée
           = 0                                                      sinon
besoin(c)  = max(0, ration(c) − stock_c, appel(c))
surplus(c) = max(0, stock_c − garde(c))
```

**La réserve d'une ville affamée** (niveau 2 : plausible, jamais
sourcé). Une cellule est *affamée* quand sa population du snapshot dépasse ce
que ses champs nourrissent au rendement et à la saison moyens
(`World.populations_soutenables[c]`, le `soutenable` de l'amorçage ; une
cellule absente du relevé lève une erreur qui nomme son `cell_id`). L'idée est
médiévale : une ville que son contado ne nourrit pas interdit la sortie de son
grain. Elle garde `N = reserve_ville_affamee_jours` jours de sa ration et
n'exporte, par terre comme par la mer, que ce qui dépasse. `N` vaut **21**,
déclaré dans `jeu/data/commerce.toml` ; la durée n'est pas
sourcée. 365 jours auraient interdit toute sortie, un tampon de quelques
semaines laisse sortir le reste. 21 jours, parce que la preuve de la première
année (`test_soudure.py`) borne la réserve : une ville affamée qui garde trop de
jours de grain cesse de nourrir sa voisine affamée, et la pire cellule dépasse
le seuil de 50 % de ses habitants morts de faim. Une ville
affamée qui garde son grain n'en donne pas à sa voisine affamée : la réserve a
un prix, et la durée la borne. Le besoin ne change pas : une ville
affamée qui manque reçoit toujours de ses voisines et du bassin. Aucun kilo n'est créé ni
détruit. L'état « affamée » se relit à chaque commerce, sur la population du
snapshot : une ville que la famine a fait passer sous ce que ses champs
nourrissent n'a plus que sa ration pour garde.

- Avec `N = 1`, ou sans relevé des champs (un monde construit à la main :
  `populations_soutenables` vaut `None`), la garde est la ration du tick : le
  commerce d'avant, au bit près. C'est la contre-épreuve.
- Avec la soudure (212 jours de ration au 1er janvier), aucune ville affamée
  n'est sous 21 jours en janvier : les deux règles y envoient les mêmes kilos.
  La réserve ne mord que lorsqu'une ville a mangé son grenier jusqu'à elle. Sur
  le monde livré, graine 0, la seule ville affamée, Paris, n'exporte rien : la
  réserve ne mord sur aucune ville de l'année. Ses cas se posent à la main
  (`test_reserve_ville_affamee_*`), et `test_conservation_ville_affamee_masse_et_paniers`
  rejoue l'année (IA active, 365 jours) pour la masse et les paniers.

La réserve de 21 jours et l'appel restent bornés par la preuve de la première
année (`test_soudure.py`), où la pire cellule de la table de référence, Pise,
perd 9,0 % de ses habitants par la faim. Une réserve plus longue ne change
qu'une ligne de `commerce.toml`, et cette preuve en fixe le plafond. Le rayon des
villes affamées s'applique aussi aux chemins intérieurs, de la cellule au bourg :
sans lui, les gens d'une ville affamée restent au bourg que ses champs ne nourrissent
plus. Les tables chiffrées d'avant l'échelle de 1400 (sorties des villes, Alexandrie
à 32,7 %) ne valent plus et sont retirées.

**L'appel d'une ville affamée** (niveau 2 : plausible, jamais
sourcé). L'idée est médiévale : une grande ville draine le grain de son contado
et de ses fleuves, bien au-delà d'une journée de route. Une cellule affamée ne
demande plus seulement le manque de son tick : elle appelle chaque jour ce que
ses champs ne lui donnent pas, avant d'avoir faim. `P = appel_ville_affamee_part`
est déclaré dans `jeu/data/commerce.toml` et vaut **1,0** :
elle appelle tout le manque. Ni cette part ni le rayon `R = rayon_ville_affamee_jours`
(voir « La capacité d'une arête ») ne sont sourcés. Au commerce, seul le besoin change : la
garde, le surplus, l'allocation, l'écrêtage côté receveur, les quais, le passage
par le bourg et les chemins intérieurs du commerce restent ceux d'avant. Le même
rayon élargit ensuite, à la consommation, les chemins des champs vers le bourg
d'une ville affamée (« La distribution à l'intérieur de la cellule ») : l'appel
fait venir le grain au bourg par ses frontières, le rayon y fait monter celui de
ses propres champs. L'appel nourrit les
deux passes qui lisent le besoin du snapshot : les voisines par terre l'envoient
sur l'arête, le bassin le débarque au quai d'une ville qui a un port, dans la
limite du quai. Une ville affamée dont le stock dépasse sa réserve peut le même
jour recevoir par une arête et donner par une autre ou par la mer ; les deux se
lisent sur le snapshot, et aucun kilo reçu n'est revendu dans le même tick.

- Avec `P = 0` et `R = 1`, ou sans relevé des champs, le commerce est celui
  d'avant, au bit près : `P = 0` rend `max(0, ration − stock)`, `R = 1` laisse la
  capacité des arêtes. Le décor d'avant (`sim/tests/amorcage_d_avant.py`,
  `couper_l_appel_des_villes`) rend 0 et 1.
- Aucun kilo n'est créé ni détruit, et `food_deficit_kg` n'est pas touché.
- Une ville qui, sous l'appel, n'a ni mort de faim ni perte nette au pas des
  départs n'est pas jugée sur ses habitants, seulement sur son grain et ses morts :
  ils ne bougent plus que par ses naissances, par les réfugiés de ses voisines et
  par les hommes que sa maison lève : l'IA lève autant d'hommes que son grenier
  en nourrit au-delà de sa réserve, et l'appel remplit ce grenier. Le test dérive
  l'exemption des comptes de la ville, jamais d'une liste.

`test_grain_monte_vers_les_villes_un_an` rejoue le commerce d'avant et l'appel
sur un an (graine 0, IA active, 365 jours) : après un an, chacune des villes
affamées de l'appel, dérivées du relevé des champs, a plus de grain et pas plus de
morts de faim qu'avec le commerce d'avant, et plus d'habitants si elle n'en est pas
exemptée comme ci-dessus ; si toutes le sont, elles se jugent quand même à leurs
habitants. Les morts de faim s'y comptent à part de la mort ordinaire. Sur le monde
livré, seule Paris est affamée : 42 640 t au 365e jour au lieu de 37 914, aucun mort
de faim sous les deux règles, 258 608 habitants au lieu de 246 181. L'appel fait venir le grain ; le rayon,
sur les arêtes et sur les chemins intérieurs, le porte. Les deux réglages
intermédiaires (le rayon seul, l'appel seul) ne sont pas rejoués : leurs mesures,
prises sur le monde d'avant l'échelle de 1400, ne valent plus.

Ces valeurs sont calculées sur un **snapshot immuable** pris avant tout
transfert. Une cellule qui vient de recevoir ne peut pas redistribuer le même
tick : le transport est atomique.

L'allocation est déterministe : demandes triées par `cell_id` receveur
croissant, sources parcourues par `cell_id` croissant, part proportionnelle au
besoin si la somme des demandes dépasse le surplus de la source, puis
**écrêtage côté receveur** — une cellule adjacente à deux sources ne reçoit
jamais plus que son besoin, et l'excédent reste aux sources. Rien n'est créé.

### Passage par le bourg

Les besoins et surplus restent ceux de la cellule. L'offre exportable est en
outre bornée par le surplus local du bourg, puis celui des champs par rang
croissant. Chaque champ garde `population × consommation_unitaire` et son
apport est borné par `capacite_chemins_interieurs_kg(1, facteur_transport)`.
Le plafond de chaque chemin est partagé entre destinataires et marchandises
pendant ce commerce : seuls les kilogrammes effectivement expédiés le consomment.
Une quantité inaccessible reste chez sa source et ne compte pas comme transportée.
Capacité nulle : seul le surplus du bourg peut sortir ; un lieu unique ne
calcule aucun chemin. Sans lieux, le calcul cellulaire reste inchangé.
Un chemin que le commerce n'a pas ouvert ce tick compte comme une capacité
nulle, et le résidu d'arrondi d'un envoi est pris au bourg.

Arrivées terrestres et débarquements vont au panier du bourg, au rang 0 ;
départs terrestres et expéditions le quittent. Le bassin maritime est lu sur
son instantané d'ouverture : une expédition ne finance aucun débarquement du
même tick. Arêtes, quais, écrêtage du besoin et atomicité gardent leurs plafonds.
Ni dette ni faim ne sont modifiées. Passage au bourg et chemins bornés sont de
niveau 2, plausibles, jamais sourcés ; délais et pertes sont de niveau 3.

`food_deficit_kg` n'est **jamais** modifié par ce maillon.

### Pourquoi le minerai ne bouge pas

`consommation_kg_par_habitant_par_tick(marchandise)` est le seul endroit du
moteur qui distingue une marchandise d'une autre. Il rend la ration pour la
nourriture, et **zéro pour tout le reste**.

Une marchandise que personne ne mange n'a **jamais de besoin**, donc jamais de
demandeur, donc elle ne traverse aucune arête : l'argent et l'or attendent la
frappe là où ils sont sortis. Les biens que les gens achètent passent d'une
province à l'autre par les marchands, qui ont la place que le grain laisse sur
la route (« Le négoce »).

### Le relevé par voisine

Le monde garde, pour chaque cellule, les kilos qu'elle a envoyés à chacune de
ses voisines terrestres et reçus d'elle pendant les trente derniers jours. C'est
une observation, comme les autres registres de « Les flux sur trente jours » :
elle ne décide rien et ne change aucun nombre du monde. Elle n'a pas de niveau
de fidélité à elle ; elle mesure exactement les kilos que le commerce, de niveau
2, a déjà déplacés.

`JourDeFlux.commerce` est un dictionnaire de clé `(source, receveur)`, deux
`cell_id`, et de valeur les kilos. `noter_commerce(monde, transferts)`, dans
`sim/flux.py`, l'accumule. `transferts` est la liste des envois que
`_apply_commerce` vient d'appliquer ; elle est notée une fois par marchandise,
après l'écriture des stocks. Seuls les kilos effectivement passés sont notés :
un envoi écrêté à zéro n'y figure pas. Toutes les marchandises s'additionnent
sous la même clé, comme le plafond d'arête qu'elles partagent. Un appel vide ne
crée aucun jour, et un monde sans registre ne note rien.

Les débarquements et expéditions par la mer ne sont pas relevés : ils passent
par le bassin, pas par une voisine.

`commerce_par_voisine(monde, cell_id)` relit le relevé. Une cellule inconnue
est refusée (`ValueError`). Les voisines sont dérivées de `monde.adjacency` :
l'autre bout de chaque arête dont les deux bouts sont des cellules du monde et
différents, donc sans le nœud de mer. Chacune n'apparaît qu'une fois, clés
triées par `cell_id`, et porte `envoye_kg` et `recu_kg`, sommes des jours de la
fenêtre `FENETRE_FLUX_TICKS` (la même que les autres lecteurs). Une voisine sans
échange rend deux zéros mesurés ; une cellule sans voisine rend `{}`. Les kilos
échangés avec une voisine sont `envoye_kg + recu_kg`. Le registre reste hors de
`to_dict`, ne se sauvegarde pas, et aucune règle du tick ne le lit.

---

## Le report de la fraction de mortalité

`int(population × death_rate)` arrondit à zéro dès que
`population × death_rate < 1`. Une cellule de 5 habitants en famine totale
produit `5 × 0.10 = 0.5` mort par tick : `int(0.5) = 0`, à chaque tick, pour
toujours. Cinq habitants deviennent immortels par arrondi, tandis que leurs
voisins de 5 000 habitants meurent normalement.

Chaque lieu conserve la fraction non appliquée dans son
`EtatDeLieu.mortality_remainder` (float, défaut `0.0`). Cinq habitants au
plafond produisent un mort après deux ticks ; leur voisin sans dette ne meurt que
de mort ordinaire, dont la fraction reste elle aussi dans son report. La formule est celle de « Le déficit alimentaire
et la mortalité ». Sans lieux seulement, `Cell.mortality_remainder` conserve
le repli et sa sentinelle `-1.0` lue comme zéro.

**Borne `N_BOUND_MORT`** : au plafond de mortalité, un lieu (ou une cellule
sans lieux) accumule au moins `MAX_DEATH_RATE_PER_TICK` mort par habitant et
par tick ; il faut donc au plus `ceil(1 / MAX_DEATH_RATE_PER_TICK) = 10` ticks
pour qu'une mort entière soit appliquée, quelle que soit sa taille.

Le même motif sert trois fois — mortalité, natalité, migration — avec un champ
de report par maillon : les deux premiers sont locaux quand il y a des lieux,
le troisième reste cellulaire. Ce ne sont pas trois règles : c'est une seule, appliquée
partout où un entier d'habitants sort d'un taux.

---

## Ce que veut dire « affamée »

L'ancien critère incrémentait `hunger_ticks` quand `food_stock_kg <= 0` après
consommation. Une cellule ravitaillée **exactement** à son besoin par le
commerce termine le tick avec un stock nul et un déficit nul : elle a mangé sa
ration. La compter comme affamée confond le garde-manger vide et la
sous-alimentation.

Critère causal : `_apply_consumption` retourne la pénurie du tick en kg
(`shortage = besoin − stock_avant_consommation`, nulle s'il n'y a pas de
manque) et `_update_hunger` n'incrémente que si cette pénurie est positive.
Propriété : `food_stock_kg == 0` et `food_deficit_kg == 0` après consommation
→ `hunger_ticks` non incrémenté.

Cette valeur de retour — la pénurie du tick — commande le départ des migrants
et la natalité du repli sans lieux. Avec lieux, chaque `duree_faim_ticks` suit
son manque local ; la natalité lit cette faim et la dette du même lieu.
Un lieu exactement nourri revient à zéro, même si son voisin manque.

---

## La récupération physique du déficit

`DEFICIT_RECOVERY_RATE_PER_TICK` est **supprimée**. Sa formule,
`food_deficit_kg × (1 − r)`, effaçait 10 % de la dette indépendamment du
surplus réel : un surplus d'un nanogramme effaçait 1 000 kg d'une dette de
10 000 kg. Des kilogrammes disparaissaient sans contrepartie physique
(principe 3 : rien ne se téléporte).

Successeur nommé : `DEFICIT_RECOVERY_RATE_PER_SURPLUS_KG = 1.0` — kilogrammes
de dette remboursés par kilogramme de surplus **réellement consommé** au-delà
du besoin d'entretien. Ratio 1:1.

```py
remboursement = min(food_deficit_kg, surplus_du_tick × ratio)
food_deficit_kg -= remboursement
food_stock_kg = surplus_du_tick − remboursement    # les kg quittent le stock
```

Le ratio est borné à 1.0 dans le moteur : la réduction de la dette ne peut
jamais dépasser le surplus physique du tick, quelle que soit la valeur donnée à
la constante.

**La coupure `DEFICIT_ZERO_EPSILON` est supprimée.** Elle n'avait plus de
travail. Le remboursement est une **soustraction** : `dette − min(dette,
surplus × ratio)`. Quand le surplus couvre, `min` rend la dette elle-même et
la soustraction donne **exactement `0.0`** en IEEE 754 — il n'y a pas d'asymptote
à nettoyer. Tout résidu est donc une dette réelle que le surplus n'a pas payée,
et l'effacer faisait disparaître des kilogrammes sans contrepartie : la même
faute de principe 3 que le seuil avait été écrit pour accompagner.

**Conséquence assumée** : la dette se rembourse vite dès qu'il y a un vrai
surplus, et pas du tout quand le surplus est infime.

---

## La province dérivée et ses centres

Cette section décrit d'où viennent les données de l'agrégation, comment elle
calcule, et ce qu'elle refuse de faire.

### Provenance : des données héritées du jeu, pas des frontières de 1400

Les centres administratifs sont lus dans `data/province-centres-1400.json`. Ce
sont des **données héritées du jeu**, reprises telles quelles et en lecture
seule.

Ce ne sont **pas** des frontières historiques de 1400. Rien ici ne prétend au
statut de source savante, de reconstitution d'époque, ni de découpage
administratif attesté. Le fichier lui-même se décrit comme des
« coordonnées approximatives, corrigeables à vue ». Ces centres sont un
**proxy** : un point de départ commode pour éprouver le mécanisme
d'agrégation, destiné à être remplacé par une source documentée quand le
projet en aura une. Leur nombre n'est pas recopié ici : il est celui du
tableau `coordinates` du fichier, lu à chaque exécution.

De même, le nombre de cellules du monde n'est écrit nulle part dans le code :
il est lu de `data/world-1400.json` et dérivé du chargement par
`World.charger()`.

### Projection : celle que le fichier documente lui-même

Le fichier de centres déclare sa propre projection sous la clé `projection` :
équirectangulaire, `x = lon × cos(mid_latitude)`, `y = −lat`. C'est cette
projection qu'emploie `sim/aggregation.py`, et son paramètre
`projection.mid_latitude` est **lu du fichier** par
`charger_latitude_moyenne()`. Aucune valeur de latitude moyenne n'apparaît
comme littéral dans un corps de fonction — `sim/tests/test_no_hardcoded.py`
parcourt récursivement les modules de `sim/` hors tests et refuse tout
littéral numérique autre que 0, 1 et −1.

Les distances sont comparées **au carré** : même ordre que la distance, sans
racine carrée. La conversion des degrés en radians passe par la bibliothèque
standard (`math.radians`), jamais par un facteur recopié à la main.

### Règle de départage des égalités

Une cellule relève du centre le plus proche d'elle. Si deux centres ou plus
sont à distance **exactement** égale, la cellule relève de celui dont l'`id`
est le **plus petit**.

Cette règle est stable : elle ne dépend pas de l'ordre dans lequel les centres
sont parcourus. La comparaison retenue est
`carré < meilleur` **ou** (`carré == meilleur` **et** `id < meilleur_id`). Un
simple « le premier rencontré gagne » donnerait le même résultat dans un ordre
de parcours et un autre résultat dans l'ordre inverse : le déterminisme serait
espéré, pas prouvé. `sim/tests/test_determinisme.py` monte le cas d'égalité
exacte et l'essaie dans les deux ordres.

### Refus de deviner

Si une cellule chargée par `World.charger()` n'a pas de position dans les
artefacts géographiques, le code lève `PositionCelluleInconnue` en **nommant
la cellule**. Il n'attribue pas de province par défaut et n'écarte pas la
cellule en silence : une couverture obtenue en jetant les cellules gênantes
n'est pas une couverture.

### Zéro mesuré contre sentinelle « non calculé »

Le compteur `cellules_sans_province` doit valoir **0**. Ce zéro est une
**mesure réelle** : le code a bien regardé chaque cellule chargée et n'en a
trouvé aucune sans province. La sentinelle « non calculé » du projet est
`-1`, jamais `0` ; un `0` rapporté ici affirme donc quelque chose, il n'avoue
pas une absence de mesure. La même distinction vaut pour
`cellules_position_absente`, `attributs_dynamiques_sur_cellules` et
`egalites_de_distance_monde_reel`.

### Provinces peuplées : un fait mesuré, pas un plancher

Toute cellule relève d'une province ; l'inverse n'est pas exigé. Un centre
peut n'attirer aucune cellule. Le nombre de provinces peuplées est donc
rapporté tel qu'il sort de la mesure, avec le nombre de centres lus pour
dénominateur. Aucun test n'impose de plancher, et l'algorithme n'est en aucun
cas ajusté pour peupler tous les centres.

### Ce que l'agrégation ne fait pas — et le motif que toute vue recopie

Elle ne modifie aucun objet reçu, n'écrit aucun fichier, et n'ajoute aucun
champ à `Cell`. La vue dérivée (`Regroupement`) vit dans `sim/aggregation.py`,
hors de `sim.model`, parce que `sim.model` contient les entités **persistées**
que le moteur fait évoluer : y déclarer la Province inviterait à la traiter
comme un état stockable, exactement ce que la clé spatiale unique interdit. Le pas de
temps (`tick`) ne consomme pas l'agrégation : la Province est une vue du
monde, pas un acteur économique.

**C'est le motif de toute vue dérivée du projet**, et le bourg le recopiera
sans en changer une ligne : elle vit hors de `sim.model`, elle est pure, elle
refuse de deviner, elle départage ses égalités par `cell_id` croissant, et le
tick ne la lit pas.

---

## La pluie de 1400, vue dérivée

La provenance de cette vue est `data/pluie-releves-1400.json`. Chaque ligne y
associe un point géographique, un cumul annuel moyen et une source publique
nommée. Ces relevés sont de **niveau 1** : ils doivent être justes dans les
grandes lignes et rendre notamment le contraste entre façade atlantique et
désert. Le fichier déclare leur limite essentielle : la pluie de 1400 n'a pas
été mesurée. Les normales climatiques modernes sont une **approximation** du
climat de 1400, pas une mesure historique que le projet prétendrait posséder.

À chaque consultation, `sim/pluie.py` attribue à une cellule le relevé le plus
proche selon la projection déclarée par le fichier. Il appelle la règle unique
de `sim/aggregation.py` : pas d'interpolation, pas de moyenne, pas de correction
par le relief. À égalité exacte, le plus petit identifiant de relevé gagne.
Cette attribution est de **niveau 2** : une cellule étendue ou montagneuse ne
reçoit qu'une valeur et une anomalie locale n'est pas un défaut.

La vue vit hors de `sim.model`, ne pose aucun champ sur `Cell` et se recalcule
sans modifier le monde. À la lecture de la carte figée, `World.lire_carte`
calcule cette vue et ajoute seulement en mémoire `pluie_mm_par_an` à chaque
enregistrement de cellule ; le fichier sur disque reste inchangé. Le moteur
lit ensuite cette valeur dans la carte. La vue refuse une table vide, une
provenance ou une déclaration d'approximation absente, une unité inattendue et
toute valeur inexploitable. Une cellule sans position connue est nommée dans
le refus au lieu d'être écartée ou complétée par défaut. Zéro millimètre reste
une mesure ; une cellule absente de la vue rend `None`, jamais un faux zéro.

Enfin, **la pluie n'est pas l'eau** : l'eau disponible est la pluie plus la
crue. Le delta du **Nil** reçoit presque la même pluie que le désert occidental,
mais le cours du fleuve lui apporte sa crue (voir « Le cours du Nil, vue
dérivée »). Le moteur lit la pluie de la carte, mais pour la vue elle-même, le
tick ne la lit pas.

---

## Le cours du Nil, vue dérivée

La provenance de cette vue est `data/nil-cours-1400.json`. Chaque ligne y
place un point du cours et nomme sa source publique. Ces points actuels sont de
**niveau 1**, justes dans les grandes lignes : le fichier déclare qu'ils ne
prétendent pas restituer les bras du delta en 1400. Leur attribution aux
cellules est de **niveau 2**.

À chaque consultation, `sim/fleuve.py` fait chercher à chaque point son
centroïde de cellule le plus proche avec la règle unique de
`sim/aggregation.py`. Ce sens est l'inverse de celui de la pluie : le point
cherche sa cellule. Il n'y a ni segment interpolé, ni largeur, ni bassin
versant. À égalité exacte, le plus petit identifiant de cellule gagne. La vue,
pure et hors de `sim.model`, refuse une table vide, une déclaration ou une
source absente, une coordonnée inexploitable et toute cellule du monde sans
position connue.

La vallée au sud du Caire est explicitement **hors de la carte**. Lui donner
un point ferait choisir le centroïde de Suez et affirmerait à tort que le Nil
traverse l'isthme. Le fichier déclare donc cette lacune au lieu de la masquer.

Enfin, **le tick ne la lit pas**. À la lecture de la carte,
`World.lire_carte` dérive de cette vue `crue_mm_par_an` pour chaque cellule :
la valeur équivalente de la crue si le Nil la traverse, zéro sinon. Le moteur
lit ensuite cette valeur dans la carte, sans consulter la vue du fleuve.

---

## Les puissances de 1400, vue dérivée

La provenance est `data/puissances-1400.json`. La table couvre l'Ouest,
l'Italie, l'Empire, le Nord, l'Est et l'Orient : Byzance, les Ottomans, les
Mamelouks, le Maghreb et la Russie de Novgorod. Ses 101 puissances et 135 ancres,
vérifiées contre des sources publiques, sont de **niveau 1** : elles doivent être
justes dans les grandes lignes au 1er janvier 1400. La nature `principauté`
désigne une puissance tenue par un duc, un comte ou un prince, comme Milan, la
Savoie, la Bourgogne, la Bretagne, la Guyenne, Orléans, l'Anjou, le Berry, le
Bourbonnais, Foix, l'Armagnac, le comté de Genève, les marquisats de Saluces et de Montferrat, la seigneurie d'Irlande, les comtés d'Ormond et de Desmond, le Bas-Connacht (Íochtar Connacht) des Ó Conchobhair Sligigh, les princes d'Empire
(Autriche, Bavière, Palatinat, Saxe, Misnie, Thuringe, Brandebourg, duché de
Luxembourg, Brabant, Hollande, Hainaut, Lorraine, Gueldre, Clèves, Hesse,
Brunswick, Mecklembourg, Poméranie, Holstein, burgraviat de Nuremberg), la
Lituanie et la Mazovie, et les maîtres que la table des frontières laissait en lacune
jusqu'à ce qu'ils y entrent : Padoue des Carrara, Rimini des Malatesta, la Zeta des Balšić,
l'Épire d'Ésaü Buondelmonti, Céphalonie et Zante des Tocco, le duché de l'Archipel des
Crispo et la Tripolitaine des Banou Thabit ; `royaume` désigne aussi les royaumes gaéliques de Tír Eoghain, de Tír Chonaill et de Thomond, et l'Arborée, le
judicat sarde de Marien V ; `république`, avec Venise, Florence et Gênes, la commune de
Bologne et Raguse ; `Église` désigne les États de l'Église, les archevêchés
de Trèves, Cologne, Mayence, Brême, Magdebourg et Salzbourg, les évêchés d'Utrecht,
de Münster, d'Osnabrück et de Sion, la principauté de Liège et le patriarcat d'Aquilée ;
`empire` désigne Byzance, `sultanat` les Ottomans, les Mamelouks et les trois
puissances du Maghreb, `khanat` la Horde d'Or.

Le Saint-Empire reste une puissance de la table, celle du roi des Romains,
Venceslas de Luxembourg, mais il ne tient aucune cellule ni aucun lieu : chacune va
au prince qui la tenait. Il garde une seule ancre, à Prague, au point même de celle
de la Bohême. La Pologne et la Lituanie sont deux pays, de Ladislas II Jagellon et
de Vytautas, chacun chef au 1er janvier 1400 ; la Bohême de Venceslas et la Hongrie
de Sigismond aussi.

Une puissance peut déclarer son `suzerain`, une puissance de la table, avec sa
`source_suzerain` ; un suzerain inconnu ou une chaîne qui boucle est refusé. Les
vassaux de la France (Bourgogne, Bretagne, Orléans, Anjou, Berry, Bourbonnais, Foix,
Armagnac, le marquisat de Saluces), Gênes, sous le roi de France depuis 1396, la Guyenne sous l'Angleterre, Ormond et Desmond, comtés de la pairie d'Irlande, sous la seigneurie d'Irlande,
Naples sous l'Église, la Lituanie et la Mazovie sous la Pologne, la Serbie de Stefan
Lazarević sous les Ottomans en déclarent un. Le
suzerain se sert dans la fiche du pays ; il n'entre pas dans le registre des
maisons : un pays vassal reste une racine, garde son nom et sa couleur, et
l'hommage reste de **niveau 3**. Une puissance peut aussi déclarer l'`ensemble`
dont elle est membre (« Saint-Empire »), un texte, avec sa `source_ensemble` ; un
texte vide, une source absente ou vide, une source sans ensemble sont refusés en
nommant la puissance et le champ. L'ensemble se sert dans la fiche du pays et
n'entre ni dans le registre, ni dans la vue des puissances ; il pèse dans l'opinion
de ses membres et dans la guerre qu'ils se font (« L'opinion et les alliances »). Les
princes d'Empire, la Bohême, Trèves, les cantons, Milan, la Savoie, le comté de Genève et l'évêché de
Sion le déclarent :
ce sont des racines sans suzerain, et l'élection du roi des Romains, la diète et le
lien d'Empire restent de **niveau 3**, pas simulés.

**Les ancres sont des points.** Chaque puissance a au moins une ancre : un point
sourcé, en EPSG:4326, projeté en **EPSG:3035** par `sim/projection.py` (Lambert
azimutale équivalente ellipsoïdale GRS80, latitude authalique de Snyder, origine
52° N et 10° E, fausse abscisse 4 321 000 m et fausse ordonnée 3 210 000 m ; vérifiée
au centimètre sur les 58 villes et les 5 sièges). Une ancre place le siège d'une
puissance sans maison (sa première) et sert de capitale à un pays dont le siège de
la maison n'est pas dans ses lieux ; elle ne décide le pays d'**aucune** cellule. L'ancre
d'une institution peut se déclarer `hors_bourg` (voir « Le siège hors du bourg »). Le
pays de chaque cellule est celui que la table des frontières décide (ci-dessous) :
`puissances_depuis_monde` rend `frontieres.decisions_des_frontieres`, et refuse en la
nommant une cellule du monde que la table ne décide pas. Échanger, déplacer, ajouter
ou retirer une ancre ne change aucune cellule. Venise (25) et Copenhague (37) sont les
deux ancres hors des polygones de la carte ; Grenade (16) et Malaga (17) sont dans la
même cellule, 10209, aux Nasrides.

**La table des frontières de 1400.** `data/frontieres-1400.json`, lue par
`sim/frontieres.py`, déclare le pays de chaque cellule de la carte, en sept régions :
`ouest` (la France et ses grands fiefs, les Îles, l'Ibérie et l'Italie), `empire`
(l'Allemagne, les Pays-Bas d'Empire, la Suisse, l'Autriche, la Bohême avec la
Moravie, la Silésie et les Lusaces), `nord` (l'Union de Kalmar, la Finlande, les
Shetland et les Féroé comprises), `est` (l'Ordre teutonique avec la Livonie et
Gotland, la Pologne, la Mazovie, la Lituanie jusqu'au Dniepr, la Hongrie avec la
Croatie, la Transylvanie et la Dalmatie et ses îles, Novgorod et Pskov), `balkans`
(Byzance réduite à Constantinople et Sélymbria, à la Morée de Mistra et aux îles du
nord de l'Égée ; les Ottomans des deux côtés des Détroits, de la Thrace à la
Thessalie et de la Bulgarie au Kosovo des Branković, et toute l'Anatolie de la carte,
Karaman compris ; la Serbie de Kruševac ; la Bosnie avec le Hum ; la Valachie ; la
Moldavie jusqu'à la mer), `orient` (Rhodes, Kos, Leros, Kalymnos, Tilos et Symi aux
Hospitaliers ; Chypre des Lusignan, Famagouste génoise ; les Mamelouks du delta, de
Suez, d'Alexandrie et du nord du Sinaï ; la Horde d'Or de la steppe pontique et de la
Crimée de Qırq Yer, Cembalo génoise ; Venise, pour la Crète, Karpathos et Kasos) et
`maghreb` (les Hafsides de Tunis, du Djérid, de Constantine et de Bougie, la cellule de
Biskra comprise ; les Zayyanides de Tlemcen, d'Oran, de Médéa et d'Alger ; les Mérinides
de Fès, de Ceuta et Tanger, de Taza, de Meknès, du Tadla, de l'Atlas et de Marrakech ;
Pantelleria sicilienne). L'Irlande de 1400 est de l'Ouest : la seigneurie d'Irlande ne tient plus entière
que la cellule de Dublin et du Pale (Drogheda, Trim, Kildare), et dans les cellules qu'elle partage les ports et
villes royales qui lui restent, Dundalk, Waterford, Wexford, Limerick, Cork et Kinsale (article Lordship of
Ireland). Les rois gaéliques et les comtes anglo-irlandais tiennent le reste, chacun là où la carte laisse un
bourg à son siège : Tír Eoghain des Ó Néill à Dungannon (Armagh comprise), Tír Chonaill des Ó Domhnaill à
Donegal (cellule entière ; Donegal n'est attestée comme capitale qu'au XVe siècle, **niveau 2** pour 1400), le
Bas-Connacht des Ó Conchobhair Sligigh à Sligo, le Thomond des Ó Briain à Ennis (Clonroad), Ormond des Butler à
Gowran, avec Kilkenny, et Desmond des FitzGerald à Tralee, avec Askeaton. Les seigneurs que la table ne porte pas
comme pays, faute d'une cellule libre ou d'un siège sourcé, sont des Seigneuries d'Irlande, terre sans État : les
Burke de Clanricarde (Loughrea, Athenry, dans la cellule du Thomond), les Ó Raghallaigh de Breifne (Cavan), le Mayo
des Burke de Mac William Íochtar et Achill des Ó Máille, ces deux-là en lacune. Le Leinster de Mac Murchadha n'y
est pas : aucune source lue ne fixe son siège en 1400. La soumission des rois gaéliques à Richard II (1395) reste
de **niveau 3**. La
Venise d'outre-mer (la Crète, Corfou, Cythère, Négrepont, Tinos et Mykonos, Karpathos et
Kasos, Coron, Argos et Nauplie, Athènes, Durazzo et Scutari), la Chios et la Samos
génoises et la Smyrne des Hospitaliers y sont déclarées avec elles, comme les dix pays
que l'histoire attestait sans qu'ils soient dans la table : dans l'Ouest, Bologne,
Padoue, l'Arborée et Rimini ; dans les Balkans, Raguse avec Lastovo et Mljet, la Zeta
d'Antivari, l'Épire de Ioannina, Céphalonie et Zante des Tocco avec Leucade, Ithaque et
Vonitsa ; dans l'Orient, les treize îles du duché de l'Archipel, de Naxos à Siphnos,
vassales comprises ; dans le Maghreb, la Tripolitaine, de Tripoli, de la Djeffara et de
Misrata. Chacun a sa source publique, sa capitale et son chef au 1er janvier 1400, ou la
lacune déclarée de son chef (la commune de Bologne et le recteur de Raguse, qui changent
de mois en mois ; le titulaire des Banou Thabit, que la source ne nomme pas). Ils sont de
**niveau 1**. Le reste de ce que l'histoire ne range pas dans un pays de la table est
une lacune ou une ville sans pays, chacune avec sa raison : l'Achaïe, Patras et Thèbes,
les seigneurs de Krujë et de Valona, Ferrare, Ravenne, Mantoue, Lucques et Urbino, Elbe,
Égine, Salamine et Hydra, Lesbos, Ténédos, Psara, Icarie, Ágios Efstrátios et Astypalée,
la Cyrénaïque et la Marmarique bédouines, le Hodna, les Champs sauvages, la Frise libre,
les évêchés de Livonie, les seigneurs d'Empire que la table ne porte pas, et les oasis et
steppes du désert (l'Oued Righ, le Souf, le Zab occidental, le Mzab, les steppes de
Laghouat et de Djelfa, le Djebel Amour, les monts des Ksour, la haute Moulouya, Figuig,
le Tafilalt, le Drâa, le Sous), des tribus et des oasis dont l'histoire ne nomme pas les
maîtres. Aucune cellule de la carte ne doit son pays à l'ancre la plus proche. La table
porte 446 cellules entières, rangées par pays avec une source publique par pays ; 107
cellules partagées ; 43 lacunes avec leur raison ; 26 pays plus petits que deux lieux,
déclarés avec leur raison (Calais, Genève, cité de son évêque, Andorre, Saint-Marin, Piombino, Tournai, Péra,
Théodoro, Lesbos des Gattilusi, une île d'un seul lieu, et les villes libres d'Empire,
dont Lübeck, Cologne, Francfort, Nuremberg et Metz, chacune avec le pays ou la terre sans
État qui reçoit son lieu) ; et 159 villes témoins, chacune avec son pays de 1400 et sa
source, que les preuves lisent, d'une région au moins. Une cellule partagée nomme au
moins une ville sourcée par pays, 409 en tout, jamais une ville libre ; une ville sans pays
(`pays: null`) dit sa raison, 27 en tout : Ferrare, Ravenne, Mantoue, Lucques et
Urbino ; Namur, Berg, Bade, Bamberg, Wurtzbourg, Verdun, Toul, Stuttgart (le Wurtemberg,
terre de départ, dont les terres hors du siège ne sont pas simulées) ; Groningue et
Emden de la Frise libre ; Riga, Kokenhusen, Dorpat et Hapsal en Livonie ; Thèbes des
Acciaioli, Clarentza d'Achaïe, Patras de l'archevêque latin, Krujë des Thopia et Valona ;
Loughrea et Athenry des Burke de Clanricarde, Cavan des Ó Raghallaigh.

**Les terres sans État.** Chaque lacune et chaque ville sans pays nomment leur terre
sans État (`terre`) dans `terres_sans_etat`, une liste de `{id, nom, raison}` : une
région nommée, de **niveau 2** déclaré, dont les seigneurs plausibles restent maîtres de
leurs lieux sans être servis comme des pays. La table en déclare treize : les Tribus du
désert (18 lacunes, 407 lieux), les Tribus du Sous, les Bédouins de Cyrénaïque, les
Champs sauvages, les Seigneuries d'Italie (Ferrare, Ravenne, Mantoue, Lucques, Urbino,
Elbe), les Îles du Sulcis, les Seigneuries d'Albanie (Krujë, Valona), les Seigneuries de
Grèce (Thèbes, Clarentza, Patras et les îles Saroniques), les Îles de l'Égée, les
Évêchés de Livonie, la Frise libre, les Seigneuries d'Empire et les Seigneuries d'Irlande. Le découpage suit la
carte : les bourgs de terre ferme d'une même terre sans État sont d'un seul tenant par
les arêtes `land-land`, et deux terres sans État ne se touchent pas (le Sous, qui ne
touche pas le désert par la terre, a la sienne). `frontieres.terres_des_lieux` rend la
terre de chacun des lieux sans pays, ceux d'une lacune et ceux d'une ville sans pays ;
elle se lit sur le même passage que la puissance des lieux partagés
(`frontieres.villes_des_lieux`). Le chargement refuse, en nommant la ligne et le champ,
une lacune ou une ville sans pays sans `terre`, une terre inconnue, une `terre` sur une
ville qui a son pays, une terre déclarée deux fois, sans nom ni raison, ou que rien ne
cite.

Par région, les cellules entières et partagées de ses pays : `ouest` 154 et 49,
`empire` 25 et 42, `nord` 91 et 1, `est` 65 et 25, `balkans` 55 et 14, `orient` 38
et 8, `maghreb` 28 et aucune. Une cellule de Venise compte dans l'Ouest et dans
l'Orient ; une cellule partagée compte dans chaque région de ses pays. Avec les 43
lacunes, la table décide les 596 cellules de la carte figée, et le chargement refuse,
en la nommant, une cellule de la carte qu'elle ne décide pas ; un monde d'épreuve qui
ne porte qu'une part de la carte refuse de même une de ses cellules non décidée.

**Un siège par cellule.** Le registre pose chaque maison au bourg de la cellule de
sa capitale ou de son siège, et chaque maison posée tient ce bourg : deux sièges au
bourg ne partagent jamais une cellule. Seule exception, déclarée, une maison qui siège
hors du bourg (« Le siège hors du bourg ») : Genève et Sion. Une principauté dont le siège partagerait la cellule
d'une autre capitale n'est pas une puissance de la table ; sa ville est sans pays,
avec cette raison (Bade à Heidelberg, Bamberg à Cadolzbourg, Wurtzbourg à
Aschaffenbourg), et elle entre dans la terre sans État de sa région. C'est le cas de
Ferrare des Este, dans la cellule de Bologne, plus peuplée (45 000 habitants contre
40 000), et de Mantoue des Gonzague, dans celle du Véronais, dont le bourg est au siège
des Carrara à Padoue : toutes deux restent des villes sans pays des Seigneuries d'Italie. Utrecht a pour premier siège Coevorden, la ville d'Utrecht
partageant la cellule de La Haye : ce choix est de **niveau 2**. Chaque prince d'Empire nommé
par la fiche du lot est le pays d'au moins une terre, dont il tient le bourg : il a
sa place sur la carte, et pas seulement des lieux dans la cellule d'un autre. Le
Brandebourg tient ainsi la cellule de la Nouvelle-Marche, où Josse a sa capitale,
Landsberg ; la cellule de Berlin a pour bourg Wittenberg, capitale de la Saxe. Chaque lieu de la cellule va au pays de la
ville la plus proche de sa place (`sim/places.py`), dans le plan EPSG:3035 ; à
égalité, la première déclarée. Le bourg est placé au siège de la maison qui le
prendra (`frontieres.maison_du_bourg`, dans l'ordre même de l'attribution des
maîtres), sinon à la ville sourcée ou au chef-lieu dont il porte le nom, sinon à la
plus grande ville placée : la place du bourg se connaît avant
ses maîtres, et c'est celle du chargement. La puissance de la cellule, pour tout ce
qui la lit déjà, est celle de son bourg ; `frontieres.puissances_des_lieux` rend
celle de chacun des 1 754 lieux partagés (102 sans pays). C'est ainsi que la Navarre
tient 13 lieux, moins que les 20 de la cellule de Pampelune, et Venise les 2 lieux
du Trévisan, sans aucune cellule entière en Italie ; une ancre de Trévise porte sa capitale,
son siège institutionnel étant hors carte. Le chargement refuse une cellule
inconnue ou déclarée deux fois, un pays inconnu, une source ou une raison vides,
une ville de partage hors de sa cellule et un partage à moins de deux pays ; un
monde d'épreuve qui ne porte qu'une part de la carte ignore les cellules déclarées
qu'il n'a pas (`frontieres_du_monde`). Le pays d'une cellule déclarée, et celui de
chaque ville témoin, sont de **niveau 1**, d'après des sources publiques citées
pays par pays ; le tracé à l'intérieur d'une cellule partagée est de **niveau 2**.
Sur la carte figée, 551 cellules ont une puissance et 45 n'en ont pas : les 43
lacunes de la table et les deux cellules partagées dont le bourg est sans pays (celle de
l'Achaïe et de Patras ; Stuttgart). Chacune dit sa raison et sa terre sans État dans la
table : sa lacune, ou la ville sans pays de son bourg.

La table des puissances ne déclare ni portée ni point de lacune : une cellule sans
pays a sa lacune, ou la ville sans pays du bourg de son partage, dans la table des
frontières, avec sa raison.

L'ancre la plus proche ne trace plus aucune frontière, et ses anomalies ont disparu :
les Hospitaliers ne tiennent plus les Cyclades orientales, l'est de la Crète et la
côte carienne, que l'ancre de Rhodes leur donnait, mais Rhodes et le Dodécanèse ;
Byzance ne tient plus l'Attique, les îles Ioniennes et l'ouest de la Crète, que l'ancre
de Mistra lui donnait, mais Constantinople, la Morée et les îles du nord de l'Égée ;
la Crète est vénitienne, Athènes aussi, de 1395 à 1402. Autour du Zab, les voisins de
Biskra sont les Hafsides, ses suzerains, et les Tribus du désert, terre sans État (voir « Les
seigneuries de départ »). Moscou, Tver, la Horde à Sarai, Kaffa, Sinop, Trébizonde et
Damas sont hors de la carte, sans ancre. Les beyliks libres, les suzerainetés non
déclarées et l'hommage, les tributs, le siège de Constantinople et l'Église de Bosnie
restent de **niveau 3**, pas simulés, sauf les seuls liens de départ du registre
ci-dessous.

La vue est pure, recalculée et vit hors de `sim.model`. Elle ne pose rien sur
`Cell`, refuse une cellule que la table ne décide pas en la nommant, et **le tick
ne la lit pas**, ni la table des frontières.

### La Savoie et ses voisins

Au 1er janvier 1400, qui tient quoi est de **niveau 1**, sourcé. La limite entre
deux lieux d'une cellule partagée est de **niveau 2**.

| Pays | Tête | Siège | Villes qu'il tient dans les cellules partagées |
|---|---|---|---|
| Savoie | Savoie | Chambéry | Chambéry, Bourg-en-Bresse, Belley, Gex, Bonneville, Aoste, Martigny, Saint-Maurice, Verrès, Moudon, Gruyères, Turin, Pignerol, Raconis, Ivrée, Suse, Nice, Puget-Théniers, Coni, Mondovì, Savillan |
| Comté de Genève | Humbert de Villars (Thoire-Villars) | Annecy, hors du bourg | Annecy, Genève, La Roche, Rumilly |
| Évêché de Sion | Guillaume Ier de Rarogne | Sion, hors du bourg | Sion, Loèche, Loèche-les-Bains, Brigue, Viège |
| Marquisat de Saluces, vassal de la France | Thomas III de Saluces | Saluces | Saluces, Dronero, Carmagnole, Revel |
| Marquisat de Montferrat | Théodore II Paléologue | Chivasso | Chivasso, Moncalvo, Acqui |

Les cellules partagées : 10433 (Savoie et France), 10434 (Genève et Savoie),
10444 (Sion et Savoie), 10445 (les cantons, l'Autriche, la Savoie et Sion), 10446
(Montferrat, Saluces et Savoie), 10447 (Saluces, Savoie et Gênes), 10454 (Milan
et Sion) et 10456 (Gênes, Milan, Orléans et Montferrat). La population de chaque cellule ne dépend pas du nombre
de ses maîtres (« La table des régions et la part cultivée »). Les lieux de ces
cellules suffisaient : aucun n'est ajouté.

La Savoie tient trois bourgs : Chambéry, et, par ses seigneurs, Bourg-en-Bresse et
Aoste. Le comte de Genève et l'évêque de Sion siègent hors du bourg, à Annecy et à
Sion (« Le siège hors du bourg »). Saluces et le Montferrat tiennent leur bourg : ce
sont eux qui se prennent.

- Le comté de Genève, l'évêque de Sion et la Savoie sont du même ensemble, le
  Saint-Empire : une guerre entre eux coûte du Droit et l'estime de l'empereur
  (« L'opinion et les alliances »).
- Le comté de Genève et l'évêché de Sion n'ont le bourg d'aucune terre : la carte
  ne sert aucune terre à leur pays, seulement des lieux (**niveau 3**).
- Saluces et le Montferrat sont des fiefs du royaume d'Italie. Comme Florence ou
  Padoue dans la table, ils ne déclarent pas d'ensemble.
- La Savoie revendique l'hommage de Saluces. Une trêve la lie au Montferrat
  jusqu'à la fin de 1402.
- La cité de Genève, à son évêque, et la seigneurie de Thoire-Villars sont plus
  petites que ce que la carte porte.
- La vente du comté de Genève à la Savoie, en 1401, n'est pas jouée (**niveau 3**).

### Les vassaux nommés

`data/vassaux-1400.json`, lue par `sim/vassaux.py`, donne un nom à trois vassaux de la
Savoie. Les autres gardent un nom plausible.

| Vassal | Chef | Siège | Ce qu'il tient |
|---|---|---|---|
| Savoie-Achaïe, branche cadette de la Savoie | Amédée de Savoie-Achaïe | Pignerol | le Piémont : Pignerol, Turin et leurs campagnes (10446), Mondovì et Savillan (10447) |
| Challant | Iblet de Challant | Verrès | Verrès (10444) |
| Gruyère | Rodolphe IV de Gruyère | Gruyères | Gruyères (10445) |

- **Niveau 1**, sourcé : le nom, le chef, le siège, la suzeraineté, la branche.
  **Niveau 2** : les lieux tenus.
- C'est une maison du registre, sorte `vassal`, `vassal-<n>`, sous la tête de sa
  puissance : même pays qu'elle, mêmes redevances, et ses hommes comptent dans les siens.
- Il siège hors du bourg, à un lieu posé au point de sa ville.
- Une ville de partage le nomme par son champ `vassal` : il tient les lieux dont elle est
  la plus proche, dans toute cellule, s'ils sont encore libres après les grandes maisons,
  les institutions et les seigneuries de départ. Une ville d'un autre pays que le sien,
  un vassal inconnu ou qu'aucune ville ne nomme sont refusés.
- `GET /maison` dit la maison dont il est une branche (`branche_de`). L'IA le mène comme
  un seigneur plausible. Rien ne règle encore son humeur (**niveau 3**).

---

## Les maisons de 1400, vue dérivée

La même table `data/puissances-1400.json` déclare 73 maisons, chacune avec
un `id`, un `nom` et une `source` publique qui atteste sa tenure au
1er janvier 1400 : Lancastre, Stuart, Valois, Aviz, Trastamare, Barcelone,
Évreux, Nasrides, Luxembourg, Visconti, Anjou-Durazzo, Savoie, Poméranie,
Jagellon, Paléologue, Osman, Lazarević, Kotromanić, Basarab, Mușat,
Djötchides, Barquq, Hafsides, Zayyanides, Mérinides, Lusignan,
Valois-Bourgogne, Montfort, Wittelsbach, Habsbourg, Lancastre-Aquitaine (le duc
d'Aquitaine, fils d'Henri IV), Valois-Orléans, Valois-Anjou, Valois-Berry, Bourbon,
Foix-Grailly, Armagnac, Wittelsbach-Bavière, Ascanie, Wettin, Wettin-Thuringe,
Luxembourg-Moravie, Louvain, Wittelsbach-Straubing, Lorraine, Juliers, La Marck,
Hesse, Welf, Mecklembourg, Poméranie-Stettin, Schauenbourg, Hohenzollern,
Gediminides, Piast de Mazovie, Luxembourg-Hongrie, Carrara, Doria-Bas (les juges
d'Arborée), Malatesta, Balšić, Buondelmonti, Tocco, Crispo, Banou Thabit, Ó Néill, Ó Domhnaill, Ó Conchobhair Sligigh,
Ó Briain, Butler, FitzGerald de Desmond, Thoire-Villars, Saluces et Paléologue de Montferrat. Les trois dernières
règnent sur des voisines de la Savoie (le comté de Genève, Saluces, le Montferrat) ; les six qui les précèdent
règnent chacune sur un pays d'Irlande (Tír Eoghain,
Tír Chonaill, Íochtar Connacht, Thomond, Ormond, Desmond) ; les huit d'avant
règnent chacune sur un pays neuf : Padoue, l'Arborée, Rimini, la Zeta,
l'Épire, Céphalonie et Zante, le duché de l'Archipel et la Tripolitaine. Lancastre-Aquitaine et les six
suivantes règnent sur les pays neufs de l'Ouest (Guyenne, Orléans, Anjou, Berry,
Bourbonnais, Foix, Armagnac) ; Valois-Bourgogne et Montfort sur la Bourgogne et la
Bretagne, Lancastre aussi sur l'Irlande. Dans l'Empire, Habsbourg règne sur
l'Autriche, Wittelsbach (l'électeur palatin) sur le Palatinat, Luxembourg (Venceslas)
sur le Saint-Empire et la Bohême, Luxembourg-Moravie (Josse) sur le Brandebourg et
le duché de Luxembourg, Wittelsbach-Straubing (Albert Ier) sur la Hollande et le
Hainaut ; chacune des autres maisons neuves règne sur un pays. Luxembourg-Hongrie
(Sigismond) règne sur la Hongrie, Gediminides (Vytautas) sur la Lituanie, Jagellon
sur la Pologne.

Chacune des 78 puissances de nature `royaume`, `principauté`, `empire`,
`sultanat` ou `khanat` désigne une maison connue. Les vingt-trois autres se
**déclarent sans maison**, par leur nature `république`, `Église` ou `ordre` :
Confédération des cantons suisses, Venise, Florence, Gênes, Bologne, Raguse, Novgorod
et Pskov ;
les États de l'Église et les douze Églises d'Empire (Trèves, Cologne, Mayence,
Brême, Magdebourg, Salzbourg, Utrecht, Liège, Münster, Osnabrück, Aquilée, Sion) ; l'Ordre
teutonique et les Hospitaliers. Leur ligne
ne porte pas de champ `maison` ; une absence de ce champ sur une autre
nature est refusée. Une maison qui ne tient aucune puissance est refusée.

Une ancre ne désigne pas de maison : elle est un point de sa puissance, et une
ancre qui porte un champ `maison` est refusée en nommant l'ancre et le champ.
Munich, Heidelberg et Vienne sont les ancres de la Bavière, du Palatinat et de
l'Autriche, comme Dijon, Bruges et Nantes celles de la Bourgogne et de la Bretagne :
chaque prince d'Empire est un pays, dont sa maison est la tête.

La maison tenante de chaque cellule est celle de son pays (`par_puissance`), que la
table des frontières décide ; une république, une Église, un ordre ou une lacune
n'en ont pas. `maisons_depuis_monde` ne lit aucune ancre : échanger ou déplacer une
ancre ne change la maison d'aucune cellule. La cellule du point de Constantinople,
10374, est à Paléologue, la Bithynie (10032) à Osman. Cette cellule est partagée : 4 de ses
18 lieux sont byzantins (Constantinople, Sélymbria et leurs campagnes, environ 3 200 km² de
formes servies) et les 14 autres ottomans (Çorlu, Kırk Kilise). Le lieu dont la place est la
plus proche de la ville, au point de `villes-1400.json` comme à celui de la capitale, est son
bourg, au siège des Paléologue, servi à Byzance, et sa forme servie contient la ville.
Sur les 596 cellules figées, **478** sont tenues par une maison, **73** sont
sans maison par déclaration de nature, et **45** sont sans pays (lacunes, et partages
dont le bourg est d'une ville sans pays), chacune d'une terre sans État.
Chacune des 73 maisons tient au moins une cellule, sauf Thoire-Villars, qui siège hors du bourg.

Les attributions aux puissances sont de **niveau 1**, vérifiées contre des
sources publiques. Leur étendue suit, sur toute la carte, la table des frontières,
de **niveau 1**. Les anomalies que l'ancre
donnait se sont corrigées par la table et ses témoins : Innsbruck et Linz sont à
l'Autriche, Besançon au comté de Bourgogne et Lille à la Bourgogne. Luxembourg tient
le Saint-Empire, mais aucune de ses cellules : chacune va au prince qui la tenait,
et Luxembourg ne tient plus que la Bohême, ses terres comprises. Sur la carte
servie, aucun pays ne porte le nom d'une maison : la tenante d'une cellule reste ce
qu'elle est ici, et Luxembourg règne sur deux pays servis, le Saint-Empire, sans
terre, et la Bohême (voir « La carte et les terres servies, vue dérivée »).

Le registre ajoute seulement les liens de départ décrits ci-dessous. Restent de **niveau 3**, pas simulés : les autres liens de suzeraineté et l'hommage,
les personnes et la succession des dynasties, Naples disputée, Édigu derrière le
khan, Marguerite derrière Éric, l'élection du roi des Romains, la diète et le lien
d'Empire, les villes libres et les seigneuries de moins de deux lieux, et les
familles des quarante-trois chefs neufs (grandes maisons 31 à 73).

La vue `sim/maisons.py` est pure, recalculée et vit hors de `sim.model`.
Elle lit la vue des puissances, refuse comme elle une cellule que la table des
frontières ne décide pas, et ne pose rien sur `Cell`. **Le tick ne la lit pas.**

---

## Les seigneuries de départ, vue dérivée

La table `data/seigneuries-1400.json`, datée du **1er janvier 1400**, déclare
six petites seigneuries : le **Duché de Bar** (maison Bar, Robert Ier,
Barrois mouvant relevant de la France), le **Comté de Wurtemberg** (maison
Wurtemberg, Eberhard III, Saint-Empire), le **Despotat de Morée** (maison
Paléologue, Théodore Ier, Byzance), la **Terre des Branković** (maison
Branković, Đurađ, Ottomans), l'**Uç d'Evrenos** (maison Evrenosoğulları,
Gazi Evrenos Bey, Ottomans) et l'**Émirat du Zab** (maison Banou Mozni,
Biskra, Hafsides). Bar et Wurtemberg sont catholiques ; Morée
et Branković sont orthodoxes ; Evrenos et le Zab sont musulmans. La source
du Zab déclare « Chef de la maison au 1er janvier 1400 : non sourcé » ;
cette mention reste visible dans la fiche, la photographie et `/departs`.
La reprise hafside en 1402 donne un contexte, sans imposer une conquête.
Bar désigne ici la
branche de Scarpone. Le projet hospitalier concernant Mistra est postérieur
au départ : la cession de Corinthe est datée de 1400 par la source publique.

Chaque ligne donne un `id`, un `nom`, une `religion` de `RELIGIONS`, le nom
de sa `maison`, l'identifiant de sa puissance `suzerain`, une `source`
publique et son `siege` : nom, latitude et longitude en EPSG:4326, coordonnées
`x_m`, `y_m` en EPSG:3035. Les sièges sont Bar-le-Duc, Stuttgart, Mistra,
Vučitrn, Giannitsa (Yenice-i Vardar) et Biskra. La cellule du siège est dérivée par
`point_dans_geometrie` de `sim/villes.py`, en parcourant les polygones de la
carte dans l'ordre des `cell_id` ; sur une frontière, le plus petit gagne.
Le centroïde le plus proche ne sert jamais à cette attribution. Un siège
hors carte est refusé en nommant la seigneurie et le champ `siege`.
La table refuse les listes absentes ou vides, les identifiants booléens ou
dupliqués, les noms dupliqués, les textes absents ou vides, les religions
et suzerains inconnus, les coordonnées non finies et une date ou projection
incompatible. Un identifiant de seigneurie absent, booléen ou non entier
lève `SeigneurieInconnue`, sous-classe de `LookupError`, avant tout calcul.

`fiche_de_seigneurie` de `sim/seigneuries.py` recalcule une fiche gelée :

- `cell_id` du siège et `habitants = monde.cells[cell_id].population` ;
- `production_kg_par_tick = population_soutenable_de(cellule, monde.carte)
  × constantes.FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK`, nourriture par tick
  au rendement moyen et sur la saison moyenne, issue de l'unique formule
  du moteur ;
- `suzerain`, la `Puissance`, et `maison`, sa `Maison` selon `par_puissance`,
  ou `None` pour une république, une Église ou un ordre ;
- `cellules_du_suzerain`, le nombre de cellules que `puissances_depuis_monde`
  attribue au suzerain, et `habitants_du_suzerain`, la somme de leurs populations.
  Le Wurtemberg relève du Saint-Empire, qui ne tient aucune cellule : sa fiche
  dit zéro cellule et zéro habitant au suzerain, et ses voisins sont des princes
  d'Empire. La cellule de Stuttgart est partagée ; la ville de Stuttgart y est sans
  pays, la terre de départ ne tenant que les quatre lieux de son siège, et la cellule
  est sans puissance ;
- `voisins`, cellules reliées au siège par une arête `land-land` de
  `monde.adjacency`, sans doublon et triées par `cell_id`, chacune avec sa
  puissance (ou `None`) et ses habitants actuels. Le Zab, à Biskra, a pour voisins
  les Hafsides de Bougie, de Constantine, du Djérid et de Tébessa, ses suzerains, et
  les terres sans pays du Souf, du Zab occidental et du Hodna, des Tribus du désert. La place d'un autre
  maître la plus proche, par le chemin terrestre que suit le geste `marcher`, est le
  bourg du Souf (cellule 10107), d'un seigneur plausible du désert, à 25 jours de
  marche ; la plus proche place d'un pays de la table est Alger, zayyanide, à 50 jours.
  Les deux sont au-delà des 20 jours de la portée de l'IA (`ia.jours_de_marche_max`) :
  c'est le relief du désert, qui ne doit rien aux frontières, et l'IA du Zab ne lève
  pas pour la guerre.

**Niveau 1** : maison, religion, suzerain et point du siège, vérifiés contre
des sources publiques ; seigneur quand il est sourcé, chef du Zab déclaré
non sourcé. **Niveau 2**, plausible et jamais sourcé : seigneurie
réduite à la cellule entière de son siège, habitants amorcés et production
de cette cellule, étendue du suzerain suivant la table des frontières. Les habitants de
la fiche mesurent la cellule actuelle, pas la ville historique. Les anomalies
de cette réduction ne sont pas des défauts. **Niveau 3**, pas simulé :
prélèvement et hommage, personnes, autres seigneuries.

La fiche est une **vue pure**, recalculée, hors de `sim.model` : elle ne pose
rien sur `Cell` et ne stocke aucune seconde clé spatiale. La table des
puissances, ses maisons, l'amorçage, la carte et le tick restent identiques.
**Le tick ne la lit pas.**

---

## Les maisons de l'IA et leurs capitales, vue dérivée

La table `data/capitales-1400.json`, datée du **1er janvier 1400**, déclare
une capitale par grande maison de la table des puissances, sans modifier
celle-ci : `maison` (id), `nom`, `lat`, `lon` en EPSG:4326 et `source`
publique du siège et de la tenure dynastique. Seul un point hors de tous
les polygones porte `hors_carte`, sa raison textuelle. Sur la carte figée,
**73** capitales sont déclarées : **72** placées, chacune dans une cellule
que `maisons_depuis_monde` donne à sa propre maison, sauf celle d'Annecy, hors du bourg, et **1** hors carte,
Saraï des Djötchides sur la basse Volga, avec `cell_id = None` et sa raison.
Deux capitales au bourg ne partagent jamais une cellule, chacune y prenant le bourg : Josse
a la sienne à Landsberg, ville principale de la Nouvelle-Marche, dans ses pays et non à Brno : la cellule de Berlin a pour bourg Wittenberg, capitale de la Saxe, et le Brandebourg prend ainsi la cellule de la Nouvelle-Marche ; Juliers représente la
Gueldre, Nimègue partageant la cellule de Clèves ; Celle, le Brunswick de Bernard
Ier, Wolfenbüttel partageant celle de Magdebourg. Les capitales des pays neufs sont Padoue,
Oristano, Rimini, Antivari, Ioannina, Agios Georgios (le château de Saint-Georges,
capitale de Céphalonie), Naxos et Tripoli ; le point de Naxos est pris dans le polygone de
l'île, à moins d'un kilomètre de la ville, la côte de la carte étant plus grossière
(**niveau 2**). Celles d'Irlande sont Dungannon, Donegal, Sligo, Ennis (le fort de Clonroad), Gowran (résidence
ordinaire du comte d'Ormond, qui achète Kilkenny en 1391) et Tralee ; le roi de Thomond au 1er janvier 1400, Brian
Sreamhach ou Conchobhar, que la source ne départage pas dans l'année, est une lacune d'identité déclarée. Celles des
voisines de la Savoie sont Annecy, Saluces et Chivasso ; Casale ne devient la capitale du Montferrat qu'au XVe siècle.

`cellule_de_capitale` projette le point par `projeter_epsg3035`, puis lit
`point_dans_geometrie` en parcourant les polygones par `cell_id` croissant ;
le plus petit gagne sur une frontière. Le centroïde le plus proche ne sert
jamais. Un point hors carte sans raison est refusé ; une raison hors carte
pour un point contenu est refusée en nommant sa cellule. Londres tombe en
10237, Constantinople en 10374, Le Caire en 8992 et Roskilde en 9892.
Perth est retenue pour les Stuart avant le transfert à Édimbourg au milieu
du XVe siècle ; Roskilde représente la maison Poméranie avant 1443.

Le chargement lève `PuissanceInvalide` en nommant la maison et le champ :
liste absente ou vide, date autre que `1400-01-01`, maison inconnue,
booléenne ou non entière, doublon, maison sans capitale, nom ou source
absents ou vides, coordonnée non finie ou booléenne, `hors_carte` présent
mais vide. Le placement refuse aussi une géométrie absente ; la vue passe
par `positions_du_monde` et refuse une position absente en nommant la cellule.

`toutes_les_maisons_de_l_ia(monde, …)` de `sim/capitales.py` recalcule un
tuple gelé : d'abord les grandes maisons triées par id, puis toutes les
seigneuries de départ triées par id, puis les institutions du registre
(républiques, évêchés et archevêchés, ordres) triées par identifiant, à leur
siège du registre. Elle ne dépend que des tables de 1400, de la carte et de ce
siège, jamais du tick ni du joueur. `maisons_de_l_ia(monde, …)` en écarte
la maison dont `cle_du_registre` (`grande-<id>`, `seigneurie-<n>` ou, pour une
institution, son identifiant `institution-<id>`) vaut
`monde.maison_du_joueur` — seigneurie ou grande maison — une fois le choix
appliqué au tick ; le dépôt en attente n'y change rien (`ia.decider_intentions`
écarte déjà, elle, la maison du choix en attente). Les ids des grandes maisons et des seigneuries sont des
entiers ; une institution garde son identifiant du registre, un texte. Chaque ligne porte
`sorte` (`grande maison`, `seigneurie` ou `institution`), `id`, `nom` de la maison,
`capitale` (ou siège), `cell_id`, `hors_carte` (raison ou `None`) et `source`.
Les sièges viennent de `cellule_du_siege`, leur source de la seigneurie ; ceux des institutions, du registre
(`sim/registre_maisons.py`).
Le compte se dérive des tables et du registre : sur la carte figée, sans choix, **102** maisons (73 grandes
maisons, 6 seigneuries, 23 institutions) ; après un choix appliqué au tick, **101**. Les maisons
neuves de l'Ouest, de l'Empire, de l'Est et des pays attestés qui remplacent des terres
sans pays jouent par l'IA comme les autres, sans bonus ; l'IA de 70 maisons, mesurée avant celles d'Irlande, coûte
4,9 ms par jour sur le VPS (médiane de `jouer_ia` sur trente jours), contre 3,5 pour 62
mesurées en même temps.
La branche Paléologue de Morée est distincte de celle de Constantinople :
sans choix, toutes deux sont à l'IA ; choisir la Morée laisse la grande
maison Paléologue à l'IA. La vue ne conserve rien entre deux appels,
hérite de `_NoBadSpatialField`, vit hors de `sim.model` et ne pose rien sur
`Cell`. `engine.py`, `world.py` et `model.py` ne lisent pas `capitales`.
**Le tick ne lit pas cette vue.**

Avec l'IA, la photographie ajoute les habitants actuels du **lieu de capitale**,
le bourg (rang 0), sauf siège hors du bourg : ni population historique de la ville, ni total des terres de la maison.
Une capitale hors carte conserve sa raison, `cell_id = null`, `population = null`
et `gestes = []`. Sur carte, zéro habitant est une mesure ; cellule ou bourg
attendu mais absent fait refuser l'export en nommant la maison et la donnée.
Ces habitants actuels sont de niveau 2, plausible et jamais sourcé.

**Niveau 1** : villes capitales et sources publiques, sièges des seigneuries
déjà sourcés. **Niveau 2**, plausible et jamais sourcé : une maison réduite
à une seule capitale, notamment Tolède pour la cour itinérante de Castille,
Landsberg pour Josse, La Haye pour Albert de Straubing (qui tient aussi le
Hainaut), Juliers pour la Gueldre, et la cellule donnée par le polygone. Heidelberg
et Munich sont les capitales de deux pays, le Palatinat et la Bavière. **Niveau 3**, pas simulé : autres décisions
et gestes de l'IA, liens entre branches dynastiques, personnes, succession,
capitales qui changent, autres seigneuries et vassaux sans ancre.
Républiques, Église et ordres n'ont pas de maison dynastique, mais jouent par l'IA comme les maisons (**niveau 2**),
avec les mêmes gestes et sans bonus.

### Le siège hors du bourg

Le siège d'une maison est le bourg (rang 0) de sa cellule. Une grande maison, par sa
capitale, ou une institution, par son ancre, peut déclarer `hors_bourg` avec sa
raison : le bourg de sa terre est à un autre pays. Ensemble avec `hors_carte`, le
champ est refusé. En 1400, deux maisons le déclarent : le comte de Genève, à Annecy,
et l'évêque de Sion. Les bourgs de leurs cellules, Bourg-en-Bresse et Aoste, restent
à la Savoie.

- Son rang vaut 1 plus son indice, par identifiant, parmi les maisons hors du bourg
  de la cellule.
- `places.places_de_cellule` pose son lieu au point sourcé de sa ville (origine
  `siege`), avant tout tirage. Un point hors du polygone, ou à moins de l'écart
  minimal du bourg ou d'un autre siège posé, est refusé en nommant la cellule. Sans
  siège posé ni ville sourcée, chaque place est celle du tirage seul, au bit près.
- Elle ne prend pas le bourg (`frontieres.maison_du_bourg` ne lit que les rangs 0).
  Elle ne prend que les lieux de son pays dans sa cellule partagée. L'attribution est
  refusée si son siège ne lui revient pas, ou si le bourg est de son pays.

Les vassaux nommés siègent de même hors du bourg, sans avoir à le déclarer.

Limite (**niveau 3**) : un siège hors du bourg ne lève pas d'armée et ne s'assiège pas.

---

## Les maisons du monde

`data/personnages-1400.json` prépare les personnages réels au 1er janvier 1400 (**niveau 1**) : une fiche par entrée historique des trois tables, sièges hors carte compris, sans les maisons plausibles. Les pages publiques citées ont été consultées ; chaque identité précise la fonction exercée au départ et chaque naissance sa précision attestée. Les vingt-neuf chefs des maisons et Églises de l'Empire, du Nord et de l'Est (grandes maisons 38 à 56, institutions 70 à 78 et 81) portent leur identité et leur fonction au départ, avec leur page ; leur naissance, que la page n'a pas été relue pour donner, est une lacune déclarée. Les chefs des huit grandes maisons des pays attestés qui remplacent des terres sans pays (grandes maisons 57 à 64) sont posés de même : François II de Carrare (Francesco Novello) à Padoue, Marien V d'Arborée sous la régence de son père Brancaleone Doria, Charles Ier Malatesta à Rimini, Đurađ II Balšić en Zeta, Ésaü Buondelmonti en Épire, Charles Ier Tocco à Céphalonie et Zante, Jacques Ier Crispo dans l'Archipel ; celui des Banou Thabit à Tripoli, que la page ne nomme pas au 1er janvier 1400, est une lacune d'identité déclarée. Bologne (institution 84), commune sans seigneur avant Giovanni Ier Bentivoglio en 1401, et Raguse (institution 88), dont le recteur change chaque mois, ont une direction collective déclarée en lacune. Les chefs des six maisons d'Irlande (grandes maisons 65 à 70) sont posés de même, sans famille : Niall Óg Ó Néill en Tír Eoghain, Toirdhealbhach an Fhíona Ó Domhnaill en Tír Chonaill, Muircheartach Bachach Ó Conchobhair Sligigh à Sligo, James Butler, 3e comte d'Ormond, et Thomas FitzGerald, 5e comte de Desmond ; celui du Thomond, dont le roi change en 1400 à une date que la page ne donne pas, est une lacune d'identité déclarée. Les chefs des trois maisons voisines de la Savoie (grandes maisons 71 à 73 : Humbert de Villars, Thomas III de Saluces, Théodore II de Montferrat) et l'évêque de Sion (institution 101, Guillaume Ier de Rarogne) sont posés de même, sans famille ; la naissance de Humbert de Villars est une lacune déclarée.
Chaque valeur présente possède sa source (`url`, `fait`) ; chaque valeur `null` possède exactement son motif dans `lacunes`. Une identité non établie interdit d’attribuer une naissance. Les approximations et intervalles gardent la formulation de la source ; aucune année ne devient un 1er janvier certain. Saraï et Tlemcen gardent leur succession indécidable au jour de départ ; le chef du Zab reste non sourcé.
Les institutions conservent leur identifiant et leur nature : titulaire attesté ou direction collective explicitée, sans dynastie héréditaire inventée. Constantinople et Mistra ont des chefs distincts ; Prague et Heidelberg suivent les branches représentées par leurs sièges ; la Bohême (Venceslas) et la Hongrie (Sigismond), la Pologne (Ladislas II) et la Lituanie (Vytautas) ont chacune leur chef.
`sim/personnages.py` lit et valide cette table au chargement du monde ; les personnes sont décrites ci-dessous.

`World.parts` conserve séparément la fraction commune aux lieux de chaque maison, institutions et plausibles comprises, sans changer les huit champs gelés. Après attribution, chaque identifiant reçoit la coutume ; sans registre, `{}`. `to_dict()` omet la coutume et publie les autres parts triées sans arrondi (zéro compris), dans un dictionnaire indépendant ; sans différence, il omet `parts`.

`sim/registre_maisons.py` charge les quatre tables `data/puissances-1400.json`, `data/capitales-1400.json`, `data/seigneuries-1400.json` et `data/vassaux-1400.json` avec la carte en argument ; des chemins alternatifs permettent les contre-épreuves. Le tuple stable de fiches gelées héritant de `_NoBadSpatialField` comprend toutes les maisons, y compris celle du joueur, sans fusionner les branches homonymes. Chaque fiche porte `id`, `nom`, `sorte`, `suzerain`, `siege` (nom), `cell_id`, `rang` et `hors_carte`.
Une grande maison a l'id `grande-<id maison>`, son nom et sa capitale ; une puissance sans maison devient `institution-<id puissance>`, nommée comme la puissance, siégeant à son ancre de plus petit id ; chaque départ devient `seigneurie-<id>`, nommé par son champ `maison`, à son siège déclaré ; chaque vassal nommé devient `vassal-<id>`.
La maison du joueur est cette fiche `seigneurie-<n>`, comme toute autre seigneurie du registre. `sim/seigneuries.py` définit seul le format par `identifiant_de_seigneurie(numero)` ; `numero_de_seigneurie` refuse toute valeur non canonique (préfixe exact, chiffres décimaux ASCII sans signe ni zéro de tête).
Les grandes maisons et institutions sont des racines sans suzerain ; les départs et les vassaux nommés relèvent de la grande maison de leur puissance, ou de son institution. Aucun lien supplémentaire ne rattache les grands vassaux des ancres.
La validation publique refuse une référence inconnue ou tout cycle, même sur soi, avec `PuissanceInvalide` nommant la maison ; elle accepte un registre altéré pour l'éprouver.
Les ancres sont projetées par `projeter_epsg3035` ; les sièges suivent les polygones, frontière au plus petit `cell_id`, jamais le centroïde le plus proche. Sur carte, le siège est le couple (`cell_id`, `rang`), sans seconde clé spatiale : `rang = 0`, le bourg, sauf siège hors du bourg.
Hors carte, `cell_id` et `rang` sont `None` : Saraï reprend la raison de sa capitale, Venise celle déclarée dans son ancre, sans déplacement ni bourg inventé. Toute raison absente ou vide hors carte, raison sur un point contenu ou géométrie absente est refusée.
**Niveau 1** : identités, capitales et sièges déjà sourcés. **Niveau 2**, plausible, jamais sourcé : racines sans suzerain, siège institutionnel choisi par id, rattachement au bourg de rang 0 (ou au lieu posé d'un siège hors du bourg). **Niveau 3**, pas simulé ici : hommage matériel, personnes et succession. Le grenier de chaque maison est conservé à part : voir « Le grenier d'une maison ».

**Le maître de chaque lieu.** `sim/maitres.py` dérive les couples de
`lieux_depuis_monde` et lit le registre `monde.maisons`, sans le recharger.
D'abord, les seigneuries placées tiennent les `LIEUX_DE_LA_SEIGNEURIE = 4`
premiers rangs de leur siège, bourg compris, ou tous s'il y en a moins.
Ensuite, les grandes maisons et institutions placées prennent les lieux
encore libres de leur capitale ou siège ; hors carte, elles ne tiennent rien.
Chaque étape passe les maisons par id : un lieu déjà tenu ne change jamais.
Enfin, dans l'ordre des cellules et des rangs, les rangs libres se découpent
par `LIEUX_PAR_SEIGNEUR_PLAUSIBLE = 3`, dernier groupe éventuellement incomplet.
Chaque groupe crée une fiche `plausible-<cell_id>-<premier rang>` : nom et
siège reprennent l'id, sorte `plausible`, rang initial, `hors_carte=None`.
Dans une cellule qui a un pays, son suzerain est la racine de la puissance de la
cellule (`grande-<par_puissance[p]>` ou `institution-<p>`), même si une autre
maison y tient des terres ; dans une lacune, son suzerain est `None` : c'est ainsi que
les maîtres des terres du désert que l'histoire ne nomme pas, autour du Zab, sont des
seigneurs sans suzerain, maîtres de leurs lieux dans la terre sans État de leur région,
que la carte sert comme leur pays (voir « La carte et les terres servies »). Le pays de
chaque cellule venant de la table des frontières sur toute la carte, les seigneurs
plausibles, et leurs personnes, suivent ses frontières : le monde compte 2 358 personnes.
Dans une cellule partagée par la table des frontières, le pays de chaque lieu est
le sien (`frontieres.puissances_des_lieux`) : une grande maison ou une institution
n'y prend que les lieux libres du pays sur lequel elle règne, et les rangs libres
se groupent par trois à l'intérieur d'un même pays (les pays dans l'ordre de leur
premier rang libre), chaque seigneur plausible relevant de la racine de ce pays, ou
de personne pour un lieu sans pays. Une seigneurie de départ garde ses quatre lieux.
Le bourg y revient à la maison qui le place (`frontieres.maison_du_bourg`) ; s'il
était d'un pays où elle ne règne pas, l'attribution est refusée en nommant le lieu.
Une maison hors du bourg n'y prend que les lieux de son pays, jamais le bourg
(« Le siège hors du bourg »).
Dans le duché de Bar, les seigneurs plausibles se groupent ainsi entre la France et
le Saint-Empire. Hors des cellules partagées, chaque lieu suit le pays de sa cellule.
Les constantes sont relues à chaque appel et exigent des entiers positifs.
`valider_attribution` refuse l'échantillon vide, les couples absents ou en trop,
les maîtres inconnus, les ids dupliqués et tout écart à la règle, couple nommé ;
`valider_registre_maisons` refuse les suzerains inconnus et cycles.
Niveau 2, plausible, jamais sourcé : les quatre lieux, groupes de trois,
maisons plausibles et suzerains. Le maître est stocké au chargement.
Niveau 3 : changement de maître. Les noms plausibles sont une vue de niveau 2 : « Seigneur de <lieu de son siège> », une désignation.
La photographie et `/lieu` portent le maître de chaque lieu ; `/monde` ne le
porte pas. Le tick ne lit ni les maîtres ni le registre et ne réattribue rien.

Le lecteur reste pur : il ne modifie ni tables, ni carte, ni monde.
`World.charger` l'appelle une fois avec sa carte, puis appelle `attribuer_maitres`
après l'amorçage des lieux et le registre historique. Les maîtres sont écrits
sur leurs lieux ; les fiches plausibles complètent une seule fois `World.maisons`,
en tuple trié par `id`, gelé et sans doublon, avant les greniers vides.
Un `World(...)` d'épreuve initialise
explicitement ce registre à `()`, sans lire les tables. `to_dict()` sérialise
toujours les fiches détenues dans une liste de dictionnaires indépendants triée
par `id`, sans rappeler le lecteur ou une vue. Aucun champ n'est ajouté à `Cell` ;
le siège reste (`cell_id`, `rang`). Le tick ne consulte jamais le registre :
sans geste, ses octets restent identiques pour toute graine et tout tick, tandis
que le monde évolue. Les anciennes vues et la sélection de l'IA gardent leur contrat.

## Les personnes

Après les maîtres et leurs références aux suzerains, `World.charger` construit `personnages` (tuple trié par identifiant) et `chefs` (un lien par maison). L'identifiant initial `personne-<maison>` appartient à la personne, jamais automatiquement à son successeur. Aucun emplacement n'est ajouté : le siège reste celui de la maison.
Les identités, naissances, précisions, sources et lacunes historiques restent de **niveau 1**, sans interprétation. Une identité absente garde un lien nul motivé ; un titulaire institutionnel ne crée aucune dynastie. Le chef d'une maison plausible se nomme « <prénom>, seigneur de … » (**niveau 2**) : le prénom de la vue existante, une virgule, puis le nom de sa maison (« Seigneur de <lieu de son siège> ») avec l'initiale en minuscule (« Jean, seigneur de Saint-Dizier »), sans naissance ni source inventées et sans tirage aléatoire.
Un monde manuel garde `personnages=()` et `chefs={}`. `to_dict()` copie toujours ces deux ajouts en profondeur, sans lecteur ni constructeur. `personnages` est la table des identités de 1400 et ne change pas ; `chefs` change quand un chef a un successeur (« La famille »). L'état vivant des mêmes personnes, leurs âges et leurs familles sont dans « La famille ». Le tick ne consulte pas ces tables : habitants, économie et générateur restent indépendants.

Le catalogue fermé conserve intégralement `chefs` et ajoute `familles` (cent quatre fiches), `liens` (compléments aux trente-deux chefs réutilisés) et `etats` (trente-quatre états, triés par maison ; Théodore Ier de Morée et le chef du Zab ont un état sans complément). **Niveau 1**, France (`grande-3`), Bretagne (`grande-28`) et Bohême (`grande-9`) : Isabeau de Bavière, Isabelle, Jeanne, Charles, Marie, Michelle, Louis et Jean de France. Les sept enfants ont pour parents Charles VI (`personne-grande-3`) et Isabeau ; Jeanne (`personne-jeanne`) reste une seule personne, épouse de Jean V (`personne-grande-28`). Sophie de Bavière (`personne-sophie-baviere`), née en 1376 (précision `annee`), épouse Venceslas depuis le 2 mai 1389. Les trois mariages sont réciproques ; aucun enfant de Jean V n'est né au départ (le premier naît en 1409).
Angleterre (`grande-1`) : Henri IV est veuf de Marie de Bohun (vers 1369/1370, morte le 4 juin 1394), mère référencée décédée sans conjoint actif. Leurs six enfants vivants sont Henri de Monmouth, Thomas, Jean et Humphrey de Lancastre, Blanche et Philippa d’Angleterre. Monmouth conserve exactement `1386 ou 1387`, précision `intervalle` ; les saisons et approximations des autres naissances restent déclarées. Jeanne de Navarre n’est pas épouse active avant le 7 février 1403 ; Edmund Leborde, né en 1401, est exclu du départ.
Écosse (`grande-2`) : Robert III et Annabella Drummond (vers 1350) sont conjoints réciproques. Marguerite, Élisabeth (vers 1372/1373, divergence sourcée), David, Marie et Jacques Stuart sont leurs enfants vivants ; Jean Stuart d’Ardgowan est fils hors mariage de Robert III, mère inconnue motivée. Robert Stuart (mort après ou vers 1393), Egidia (1417 ou « morte jeune », naissance inconnue) et Jacques de Kilbride (sans dates) restent exclus des vivants : présences indéterminées, contradictions et limites des notices conservées, sans nier leurs filiations ni affirmer une mort avant 1400. Les deux états déclarent les enfants documentés ; les conjoints des enfants non intégrés restent des lacunes, sans preuve de célibat.
Portugal (`grande-4`) : Jean Ier et Philippa de Lancastre (31 mars 1360) sont conjoints réciproques depuis le 2 février 1387. Leurs cinq enfants vivants sont Afonso (30 juillet 1390), Édouard (31 octobre 1391), Pierre (9 décembre 1392), Henri (4 mars 1394) et Isabelle (21 février 1397). Afonso vit encore : sa mort du 22 décembre 1400 ne sélectionne pas le départ. La notice portugaise diverge au 31 juillet dans son récit ; le 30 du tableau paternel et de l’infobox est retenu, divergence conservée dans la source.
Afonso de Bragance (10 août 1377) et Béatrice (vers 1380) sont les enfants hors mariage de Jean Ier et d’Inês Pires (vers 1350), jamais de Philippa. Inês reste mère référencée de présence `indeterminee`, sans conjoint actif : le tableau paternel donne « 1400 ? », son lien anglais manque de notice, la notice française dit seulement après 1390. Blanche, morte le 6 mars 1389, Jean, né le 13 janvier 1400, et Ferdinand, né en 1402, sont explicitement exclus.
Castille (`grande-5`) : Henri III et Catherine de Lancastre sont conjoints réciproques depuis 1388, sans enfant au départ (`absence_attestee`). Marie (1401), Catherine (1403) et Jean (1405) restent exclus, sans naissance programmée. Catherine conserve `1372-06-06 ou 1373-03-31`, précision `intervalle` : la note et l’infobox divergent, aucun jour choisi.
Aragon (`grande-6`) : Martin d’Aragon et Maria de Luna (vers 1358, approximation conservée malgré l’infobox) sont conjoints réciproques depuis le 13 juin 1372. Martin de Sicile, leur fils vivant, conserve `vers 1374/1376`, précision `vers` ; la notice individuelle donne l’approximation omise au tableau paternel. Jacques, Jean et Marguerite sont exclus : morts jeunes dans les notices des parents, Martin seul fils vivant dès 1391, sans jour de décès inventé. Marguerite de Prades n’est épouse active qu’en 1409. Les notices divergent sur 1390/1391 pour l’union sicilienne, non intégrée ; les conjoints des enfants et parents des conjoints restent des lacunes motivées, sans preuve de célibat.
Navarre (`grande-7`) : Charles III et Éléonore de Castille (vers 1363) restent mariés depuis 1375 malgré la séparation et le retour de 1395. Jeanne (Foix, 1382), Marie (1383 ou 1384), Blanche (1385 ou 1386), Béatrice (1386 ou 1392), Isabelle (1395 ou 1396) et Charles (1397) sont leurs six enfants établis vivants. Les jumelles de 1386 pourraient être Blanche et Béatrice : hypothèse, aucune troisième fille inventée. Lancelot (avril 1386, jour approximatif au BOE) est fils de María Miguel de Esparza ; Godofre (1384 ou 1394) est fils de Teresa. Ces deux mères restent de naissance inconnue et présence `indeterminee`, sans conjoint actif. Jeanne (Zúñiga, vers 1380) a une mère inconnue ; elle reste distincte de Jeanne (Foix), de Jeanne de France et de la future épouse d’Henri IV.
Louis (1399 ou 1402) et Marguerite (dates contradictoires autour du départ) sont exclus des vivants sans décès certain avant 1400. La jumelle non identifiée, Jeanne (Beaumont, future en 1419), Francés (cité en 1418, naissance inconnue) et Pascual (paiement à sa mère en 1395, survie inconnue) ont chacun une exclusion motivée avec les pages examinées, dont le BOE 438. Une mention postérieure ne prouve pas la vie au départ.
Grenade (`grande-8`) : Muhammad VII conserve `conjoints=lacune` et `enfants=lacune`, sources nulles. Sa notice et celle de Yusuf III (enfants évoqués après 1408) n’établissent ni identités ni naissances en 1400. Ces inconnues font partie de la couverture ; elles n’attestent ni célibat, ni veuvage, ni absence d’enfant.
Milan (`grande-10`) : Jean Galéas et Caterina Visconti (1361) sont conjoints réciproques depuis le 2 octobre 1380. Valentine (1371) est fille d’Isabelle de Valois (Vertus, 1er octobre 1348), mère référencée décédée en 1372 ou 1373 sans conjoint actif. Gian Maria (7 septembre 1388) et Filippo Maria (septembre 1392, jours 3/23 non départagés) ont pour mère Caterina ; Gabriele Maria (1385 ou 1386, contradiction entre année et âge narratif) est fils d’Agnese Mantegazza. Agnese reste de naissance inconnue, présence indéterminée et sans conjoint actif. Les trois fils morts d’Isabelle, la fille de Caterina morte le 9 juillet 1385 et Antonio (fils naturel mort enfant en 1391, distingué de ses homonymes) sont exclus. Navarre et Milan portent `union` et enfants `documentes` ; aucun mariage futur ou héritier imposé.
Naples (`grande-11`) : Ladislas reste sans conjoint actif. Costanza Chiaramonte est exclue après l’annulation établie (1392 dans la notice anglaise, 1393 chez Treccani) ; Marie de Lusignan est future (1403 contre arrivée et noces en 1402), comme Marie d’Enghien. Le projet avec la fille de Bayezid ne devient jamais une union. `conjoints=lacune` déclare la limite du schéma sans catégorie d’annulation, sans veuvage fictif. Rinaldo/Reynold et Marie de Durazzo, enfants hors mariage sans dates ni mères établies, sont exclus des vivants pour présence indéterminée ; `enfants=lacune`, sans confondre mariages sans enfant et descendance totale.
Savoie (`grande-12`) : une seule Marie de Bourgogne (`personne-marie-bourgogne`), née en 1386, précision `annee` ; septembre reste probable. Marie est la fille de Philippe le Hardi (`personne-grande-27`) et de Marguerite III de Flandre (`personne-marguerite-flandre`), sans doublon : la page de Marguerite la dit née en septembre 1380, la fiche garde 1386. Amédée VIII et Marie sont conjoints réciproques, état `union` : contrat de 1386, procuration du 30 octobre 1393, rencontre en 1401 et arrivée en 1403 restent distincts. Les décès divergents de Marie (1422/1428) prouvent sa présence au départ sans programmer sa mort. Les neuf enfants sont exclus individuellement comme futurs : Marguerite I (1405), Antoine I (1407), Antoine II (1408), Marie (1411), Amédée (1412), Louis (1413), Bonne (1415), Philippe (1417/1422), Marguerite II (1420). La notice française signale deux enfants supplémentaires chez FMG, inaccessible (403) : recherche non aboutie, aucune identité ni date inventée ; `enfants=lacune`, sans absence exhaustive attestée.
Kalmar (`grande-13`) : Éric garde `conjoints=lacune` par limite du schéma sans catégorie de célibat. Négociations de 1402, mariage avec Philippa le 26 octobre 1406 et union avec Cecilia après 1430 sont sourcés et exclus du départ. Philippa garde son identité anglaise et ses parents, sans nouveau conjoint. Le fils mort-né de la fin de sa vie est futur, jamais vivant en 1400 ; les notices n’excluent pas exhaustivement d’autres enfants antérieurs : `enfants=lacune`.
Pologne (`grande-14`) : Jagellon porte `veuvage` depuis la mort de Jadwiga le 17 juillet 1399 et `absence_attestee` d’enfant vivant : Élisabeth Bonifacia, née le 22 juin, est morte le 13 juillet 1399. Les deux exclusions conservent leur existence ; Anne de Cilli (1402), Élisabeth de Pilica (1417), Sophie de Holszany (1422) et les enfants Jadwiga (1408), Ladislas (1424), Casimir (1426), Casimir André (1427) sont futurs. Aucun événement imposé. Ces recherches n’ajoutent aucune filiation : bilan chronologique inchangé, trente-cinq vérifiés et quatre-vingt-un indéterminés. Parents des conjoints et relations non intégrées restent des lacunes de périmètre.
Constantinople (`grande-15`) : Manuel II et Hélène Dragaš (`personne-helena-dragas`, vers 1372) sont conjoints réciproques depuis le 10 février 1392, couronnement le lendemain ; l’état est `union`. Jean VIII (18 décembre 1392) et Théodore II (vers 1396) sont leurs enfants vivants, état `documentes`, dans l’ordre de Sphrantzès. Théodore II reste distinct de Théodore Ier (`seigneurie-3`), qui ne reçoit aucun lien et n’en perd aucun. Les parents de Manuel (Jean V, Hélène Cantacuzène), Constantin Dragaš, la mère non nommée d’Hélène et la fratrie restent des lacunes de périmètre, jamais des absences attestées. Neuf exclusions gardent l’existence et les divergences : Constantin l’aîné, Andronic et deux filles non nommées sont de présence indéterminée (morts seulement bornées entre 1400 et 1402, à Monemvasia pour l’aîné) ; la prétendue Zampia, fille de Manuel, est une filiation réfutée (Ganchou : fille naturelle non nommée de Jean V, demi-sœur de Manuel) ; Constantin XI (1404-02-08 contre 1405), Michel, Démétrios et Thomas sont futurs. Aucune présence `decedee` n’est déduite, aucun événement n’est programmé. Le bilan passe à trente-six vérifiés et quatre-vingt-six indéterminés : seule l’antériorité Manuel (1350-06-27) → Jean VIII (1392-12-18) est vérifiée ; Manuel → Théodore II et les quatre contrôles d’Hélène restent indéterminés.
Ottomans (`grande-16`) : Bayezid Ier a quatre compagnes vivantes et réciproques — Devletşah Hatun (`personne-devletsah-hatun`, vers 1365, morte en 1414 ; union en 1378 selon Uluçay, vers 1381 selon la notice Bayezid), Devlet Hatun (`personne-devlet-hatun`, naissance inconnue, morte en janvier 1414 ; convertie distincte de Devletşah, mère de Mehmed), Olivera Despina (`personne-olivera-despina`, vers 1372, vivante après 1444 ; union en 1390) et Hafsa Hatun (`personne-hafsa-hatun`, naissance inconnue, fille d’İsa Bey d’Aydın ; union en 1390, présence après 1403). Six fils vivants après le départ, tous de Bayezid : Süleyman, İsa (1380, mère Devletşah), Musa (mère Devletşah), Mehmed (1386 ou 1387, mère Devlet Hatun), Kasım et Mustafa (mères inconnues). Quatre filles vivantes : Hundi et Fatma (mères inconnues), Oruz et Paşa Melek (mère Olivera). Leur présence initiale est établie par le mariage de Hundi après Nicopolis (1396), la capture d’Oruz et de Paşa Melek avec Olivera (1402) et l’envoi de Fatma et Kasım à Constantinople (1403). Conjoints et descendants des enfants restent des lacunes. L’état est `union`, enfants `documentes`. Exclusions : Ertuğrul Çelebi (mort en 1400 sans jour, présence indéterminée), Erhondu Hatun (fille et mère attestées, aucune date), Yusuf, Hasan, Ömer, Korkud et İbrahim (listes tardives divergentes, absents des six fils survivants et du relevé TTK), la fille non nommée proposée à Ladislas (déjà dans `grande-11`, jamais fusionnée), Fülane, la fille non nommée de Jean V, Maria Fadrique, Angelina et Maria (aucune trace, confusion probable avec Olivera). Aucune mère n’est inventée. Le bilan passe à trente-six vérifiés et cent six indéterminés.
Serbie (`grande-17`) : Stefan Lazarević garde `personne-grande-17`, sans conjoint actif au départ. Son mariage avec Helena Gattilusio date du 12 septembre 1405 (exclusion future) ; le schéma n'a pas de catégorie de célibat, d'où `conjoints=lacune`, sans veuvage. Luttrell écrit qu'« apparemment » il n'y eut jamais d'enfant, et seulement après 1405 : `enfants=lacune`, jamais `absence_attestee`. Olivera Despina reste une seule fiche (`grande-16`), inchangée ; sa fratrie et les parents des chefs restent des lacunes de périmètre.
Bosnie (`grande-18`) : Étienne Ostoja et Kujava Radinović (`personne-kujava-radinovic`, naissance inconnue, vivante) sont conjoints réciproques depuis 1399, état `union`. La divergence est conservée : Kujava est dite reine par une charte du 5 février 1399, mais Ostoja appelle encore Vitača son épouse en février 1399, répudiée en septembre. Vitača (répudiée), Jelena Nelipčić (épouse future, 1416/1417), Stephen Ostojić (cité fin 1408) et Radivoj (né avant 1410) de présence indéterminée, et Thomas (vers 1411) sont exclus. On ignore si Vitača eut des enfants : `enfants=lacune`.
Valachie (`grande-19`) : Mircea l'Ancien et Maria Tolmay (`personne-maria-tolmay`, naissance inconnue, morte en 1420 ou 1427 ; le prénom Mara n'est qu'une reconstitution) sont conjoints réciproques, sans date d'union inventée. Mihail Ier, seul fils légitime, a pour parents Mircea et Maria ; Vlad II Dracul (vers 1395, « avant 1395 » dans le texte) et Alexandru Ier Aldea (1397) sont fils illégitimes de Mircea, mères inconnues motivées. État `union`, enfants `documentes` ; Doamna Anca, Radu II Praznaglava, Ana et Arina sont exclus (présences indéterminées).
Moldavie (`grande-20`) : Iuga n'a ni conjoint ni enfant dans sa notice, qui hésite sur son père (Roman Ier ou Georges Koriatovitch) : `conjoints=lacune`, `enfants=lacune`, ni célibat ni absence d'enfant, aucune exclusion. Ces cinq fiches, quatre compléments et quatre états achèvent la couverture de `grande-11` à `grande-20`.
Hafsides (`grande-23`) : Abu Faris Abd al-Aziz II garde `personne-grande-23` (né en 1361), vivant et en fonction depuis juin 1394. Son père Abu al-Abbas Ahmad II, mort le 3 juin 1394, n'a pas de fiche (lacune de périmètre) ; aucune épouse n'est nommée : `conjoints=lacune`, ni célibat ni veuvage. Al-Mansur, fils et héritier mort en 1430 sans naissance connue, est exclu (présence indéterminée) ; « un autre de ses fils » et des oncles dont al-Mu’tamid, sans dates ni filiation, ne sont pas inventés : `enfants=lacune`, aucune absence attestée.
Tlemcen (`grande-24`) : le chef est nommé (Abu Muhammad Ier, sultan de 1397 à 1400 ; la succession par Abu Abdallah Ier n'est pas datée), mais la maison reste sans famille. Elle n'a ni fiche familiale, ni complément, ni état : un état appartient à un chef résolu, et aucune personne de la maison ne porte `pere`, `mere`, `conjoints`, `presence` ni `etat_familial`.
Mérinides (`grande-25`) : Abu Said Uthman III garde `personne-grande-25` (né en 1383), sultan depuis le 19 mars 1398, vivant ; la notice le dit monté sur le trône « à seize ans », divergence conservée avec sa naissance. Parents, fratrie et épouse sont des lacunes (ni célibat ni veuvage). Abd al-Haqq II, né en 1419, est exclu comme futur ; `enfants=lacune`, car le fils d'un an de 1420 ne prouve rien pour 1400. Ces deux compléments et deux états n'ajoutent aucune fiche ni aucune filiation.
Mamelouks (`grande-22`) : Faraj garde `personne-grande-22` (né vers 1386), sultan depuis juin 1399, vivant ; il a treize ans environ. Son père Barquq (mort en juin 1399), sa mère Khawand Shirin et ses épouses sont des lacunes sans fiche : Khawand Fatima est « l'une de ses épouses », sans date d'union, ni célibat ni veuvage. Ses quatre enfants nommés (Ghars ad-Din Khalil, Khawand Asiya, Khawand Satita, Khawand Shakra) n'ont aucune naissance : `enfants=lacune`, aucune absence attestée. Sept exclusions : Khawand Fatima, deux concubines (le schéma n'a pas de concubinage) et les quatre enfants. Le frère est hors périmètre.
Chypre (`grande-26`) : Janus garde `personne-grande-26` (né en 1375), couronné le 11 novembre 1398, vivant ; son père Jacques Ier (mort le 9 septembre 1398) et sa mère Helvis sont des lacunes sans fiche. Il n'a ni épouse ni enfant au 1er janvier 1400 : le mariage avec Anglesia Visconti a lieu après janvier 1400, une alliance reste possible, `conjoints=lacune` et `enfants=lacune` (neuf enfants dans la notice, tous futurs, une fille hors mariage sans nom ni naissance). Cinq exclusions : Anglesia, Charlotte de Bourbon (1411), Jean II (1414), Aloysius (1408) et Guy (1410).
Autriche (`grande-30`) : Albert IV garde `personne-grande-30` (né le 19 septembre 1377), duc depuis 1395 ; père Albert III et mère Beatrix de Nuremberg sont des lacunes sans fiche. Jeanne-Sophie de Bavière (`personne-jeanne-sophie-baviere`, née vers 1373, vivante) est sa conjointe réciproque, mariage du 24 avril 1390 ou du 13 juin 1395 selon les pages (divergence conservée) ; elle reste distincte de Sophie et de Jeanne de Bavière. Marguerite (née le 26 juin 1395) et Albert V (août 1397, mois seul : le 16 ou le 10 août, aucun jour choisi) ont pour parents Albert IV et Jeanne-Sophie. État `union`, enfants `documentes`, sans exclusion.
Bourgogne (`grande-27`) : Philippe le Hardi (né en janvier 1342, jour non départagé) garde `personne-grande-27`, duc jusqu'à sa mort le 27 avril 1404, vivant au départ et marié depuis le 19 juin 1369 à Marguerite III de Flandre (`personne-marguerite-flandre`, née le 13 avril 1350, veuve de Philippe de Rouvres sans fiche pour cette union passée), conjointe réciproque. Ses parents (Jean II de France, Bonne de Luxembourg ou « de Bohême ») et ceux de Marguerite (Louis II de Flandre, Marguerite de Brabant) sont des lacunes de périmètre sans fiche. Six enfants vivants ont pour père Philippe et pour mère Marguerite : Jean sans Peur (28 mai 1371, fils aîné, héritier adulte), Marguerite (octobre 1374), Catherine (avril 1378, décès divergent le 24 ou le 26 janvier 1425), Antoine (août 1384), Marie (la fiche de `grande-12`, sans doublon) et Philippe de Nevers (octobre 1389). Les mariages de Jean (Marguerite de Bavière, 1385), de Marguerite (Guillaume de Bavière, 1385) et de Catherine (Léopold IV d'Autriche, 1393, jamais Albert IV) sont des lacunes de périmètre sans fiche ; Antoine et Philippe n'ont pas de conjoint au départ, leurs mariages futurs (1402, 1409, 1409, 1413) laissent une alliance possible, ni célibat ni veuvage. État `union`, enfants `documentes` (neuf enfants dont six vivants) ; sept exclusions sourcées : Charles, Louis et Bonne, morts avant 1400, et les quatre épouses futures. Aucun événement ni héritier n'est programmé.
Palatinat (`grande-29`) : Robert III (né le 5 mai 1352) garde `personne-grande-29`, électeur palatin jusqu'à sa mort le 18 mai 1410, vivant au départ et marié à Amberg depuis le 27 juin 1374 à Élisabeth de Nuremberg (`personne-elisabeth-nuremberg`, née le 13 décembre 1358, l'infobox ne donnant que 1358), conjointe réciproque ; son élection de roi des Romains, le 21 août 1400, vient après le départ et n'est pas programmée. Ses parents (Robert II, Béatrice de Sicile, « Beatrice of Aragon » dans le texte de la page) et ceux d'Élisabeth (Frédéric V de Nuremberg, Élisabeth de Misnie) sont des lacunes de périmètre sans fiche. Huit enfants vivants ont pour père Robert et pour mère Élisabeth : Marguerite (1376, mariée en 1393 à Charles II de Lorraine, lacune de périmètre), Frédéric (vers 1377, fils aîné vivant au départ, aucune épouse nommée, naissance sans bornes), Louis (23 janvier 1378, « troisième fils » pour sa page), Agnès (1379, mariée à Adolphe Ier de Clèves « peu avant mars 1400 » ou « peu avant l'année 1400 » : le monde ne tranche pas et ne lui donne aucun conjoint actif), Élisabeth (27 octobre 1381), Jean (1383), Étienne (23 juin 1385) et Otton (24 août 1390). Louis, Élisabeth, Jean, Étienne et Otton n'ont pas de conjoint au départ ; leurs mariages futurs (1402 et 1417, 1407, 1407, 1409 ou 1410, 1430) laissent une alliance possible, ni célibat ni veuvage. Blanche d'Angleterre garde sa seule fiche anglaise, sans conjoint, et n'est nommée que par une exclusion. État `union`, enfants `documentes` (neuf enfants dont huit vivants) ; sept exclusions sourcées : Robert Pipan, mort en 1397, et les six conjoints futurs. Aucun événement ni héritier n'est programmé. Avec le Palatinat, vingt-huit des trente grandes maisons ont leur état familial : la couverture des grandes maisons est achevée, sauf la Horde d'Or et Tlemcen, laissées sans famille pour leur motif.
Bar (`seigneurie-1`) : Robert Ier (né le 8 novembre 1344, fiche de chef inchangée) garde `personne-seigneurie-1`, duc de Bar jusqu'à sa mort le 12 avril 1411, vivant au départ et marié depuis le 5 octobre 1364, après dispense du pape Urbain V, à Marie de Valois (`personne-marie-valois`, née le 18 septembre 1344 à Saint-Germain-en-Laye, fille de Jean II le Bon), conjointe réciproque ; ses pages la titrent « Marie de France », mais le monde la distingue de `personne-marie`, la fille de Charles VI née en 1393, dont la fiche ne change pas, et ne crée aucun lien de fratrie vers la France ni vers la Bourgogne. Les parents de Robert (Henri IV de Bar, Yolande de Flandre, dite aussi de Dampierre) et ceux de Marie (Jean II le Bon, Bonne de Luxembourg ou « de Bohême ») sont des lacunes de périmètre sans fiche. La cession du duché à Édouard en 1401 vient après le départ et n'est pas programmée. Six enfants vivants ont pour père Robert et pour mère Marie : Yolande (vers 1365, reine douairière d'Aragon, veuve depuis 1396, sans conjoint actif ni lien vers `grande-6`), Louis (entre 1370 et 1375, cardinal, évêque de Langres), Édouard (juin 1377, marquis de Pont-à-Mousson, sans épouse), Yolande la Jeune (vers 1378 ; son union de 1400 avec Adolphe de Juliers n'a pas de jour : aucun conjoint actif), Jean (1380, seigneur de Puisaye) et Jeanne (sans naissance, marquise de Montferrat depuis 1393 : l'époux est hors périmètre et reste distinct de Théodore II Paléologue, `personne-theodore-ii`). Louis et Jean n'ont pas d'épouse nommée, ni célibat ni veuvage ; Édouard « never married » reste une lacune, sans absence attestée ; aucun héritier n'est désigné. État `union`, enfants `documentes` (onze enfants dont six vivants) ; six exclusions sourcées : Henri (mort en octobre 1397) et Charles (mort en 1392), morts avant 1400 ; Philippe, Marie (comtesse de Namur) et Bonne (comtesse de Saint-Pol), de présence indéterminée, ni vivants ni décédés par déduction (les pages se contredisent ou ne donnent pas de jour) ; Adolphe de Juliers, dont l'union n'est pas établie au départ. Bar est la première seigneurie de départ à recevoir son état familial : la couverture des seigneuries commence ; Wurtemberg, Morée, Branković, Evrenos et le Zab suivent ci-dessous ; seules la Horde d'Or et Tlemcen restent sans état. Aucun événement ni héritier n'est programmé.
Wurtemberg (`seigneurie-2`) : Eberhard III (né « nach 1362 », intervalle, fiche de chef inchangée) garde `personne-seigneurie-2`, comte de Wurtemberg jusqu'à sa mort le 16 mai 1417 à Göppingen, vivant au départ et marié à Urach depuis le 27 octobre 1380 (« 27.10.(?)1380 » ; dot de soixante-dix mille florins convenue à Milan le 1er juillet 1380) à Antonia Visconti (`personne-antonia-visconti`, née vers 1360, morte à Stuttgart en mars 1405, le 26 ou le 16 mars selon les pages), conjointe réciproque ; elle est la sœur de Caterina Visconti et la tante d'Isabeau, mais le monde ne crée aucun lien de fratrie vers Milan ni vers la France. Les parents d'Eberhard (Ulrich, tué à Döffingen le 23 août 1388, et Élisabeth de Bavière) et ceux d'Antonia (Bernabò Visconti, Beatrice Regina della Scala) sont des lacunes de périmètre sans fiche. Un seul fils vivant, Eberhard IV le Jeune (`personne-eberhard-iv-wurtemberg`, né vers 1388, le 23 août restant une divergence), a pour père Eberhard III et pour mère Antonia ; fiancé le 13 novembre 1397 à Henriette de Montbéliard, il n'a aucun conjoint actif (mariage « in 1407 at the latest », sans date), ni célibat ni veuvage. État `union`, enfants `documentes` (quatre enfants dont un vivant) ; cinq exclusions sourcées : Ulrich et Louis, fils d'Eberhard III, morts en bas âge sans date ni déduction ; Henriette de Montbéliard, fiancée ; Élisabeth de Nuremberg, fille de Jean III, seconde épouse future (contrat de mariage du 27 mars 1406), distincte de `personne-elisabeth-nuremberg` ; Élisabeth de Wurtemberg, née en 1412. Le mariage d'Eberhard le Jeune et le remariage de 1406 ne sont pas programmés ; aucun héritier n'est désigné.
Morée (`seigneurie-3`) : un état sans complément. Théodore Ier (né vers 1355, fiche de chef inchangée) ne reçoit aucun complément, aucune fiche ni aucun lien : sa personne garde ses seules clés de chef, plus `etat_familial`. `conjoints=veuvage` (Bartolomea Acciaioli, épousée en 1385, morte vers 1396, sans fiche : aucune union active) ; `enfants=lacune` (aucun enfant connu, mais une fille illégitime : ce n'est pas une absence attestée) ; une exclusion, Théodora, fille illégitime qui épousera Süleyman Çelebi en 1404, sans fiche ni lien vers lui ni vers son père. La Morée est la première maison qui a un état sans complément : un état appartient toujours à un chef résolu, et les preuves du monde repèrent le complément par ses champs familiaux, jamais par l'état seul. Théodore II lui succède en 1407, sans programmation ni lien. Avec Branković, Evrenos et le Zab ci-dessous, trente-quatre états pour trente-deux compléments : toutes les grandes maisons et toutes les seigneuries ont leur état familial, sauf la Horde d'Or et Tlemcen ; les dix institutions et les maisons plausibles n'ont pas de dynastie, donc pas d'état.
Branković (`seigneurie-4`) : Đurađ (né le 22 février 1377, fiche de chef inchangée) garde `personne-seigneurie-4`, vivant au départ à vingt-deux ans (despote de Serbie de 1427 à sa mort, le 24 décembre 1456) ; il tient les terres de son père Vuk, mort le 6 octobre 1397 (la page de Vuk le classe aussi dans « 1398 deaths » : divergence conservée), sans fiche. Sa mère, Mara Lazarević, fille du prince Lazar, mariée à Vuk en 1371 et morte le 12 avril 1426, vit au départ mais n'a pas de fiche ; elle est la sœur de Stefan Lazarević et d'Olivera Despina, sans aucun lien de fratrie dans le monde. Đurađ n'a aucune épouse connue au départ : Irène Cantacuzène l'épousera le 26 décembre 1414 (née vers 1400) et « according to some historians » sa première épouse aurait été Eleni de Trébizonde (1395–1410, « disputed », union non datée) ; ni célibat ni veuvage, aucune absence attestée. État `conjoints=lacune` et `enfants=lacune` (« at least six children » pour sa page, « five children » pour celle d'Irène, qui marque Todor d'un « (?) » : les deux listes divergent) ; huit exclusions sourcées : Eleni de Trébizonde, Irène Cantacuzène, Todor (« d. before 1429 », sans naissance : présence indéterminée) et cinq enfants futurs, Grgur (vers 1415), Stefan (vers 1417), Katarina (vers 1418), Mara (vers 1420) et Lazar (vers 1421), qui restent distincts de Stefan Lazarević, de Mara Lazarević et du prince Lazar. Le mariage de 1414 n'est pas programmé ; aucun héritier n'est désigné.
Evrenos (`seigneurie-5`) : Gazi Evrenos Bey (naissance inconnue, fiche de chef inchangée : l'âge de plus de cent ans évoqué par la TDV ne sert pas à calculer une naissance) garde `personne-seigneurie-5`, vivant au départ ; il meurt en 1417 (en novembre pour la TDV) à Yenice-i Vardar, après avoir servi Bayezid Ier, Süleyman Çelebi et Mehmed Ier. Son père Îsâ « Prangi » Bey, que « certaines sources » disent fils de Bozoklu Han, est une lacune de périmètre sans fiche ; sa mère et son épouse ne sont nommées par aucune page : aucune n'est inventée. État `conjoints=lacune` et `enfants=lacune` ; huit exclusions sourcées : sept fils (Ali, İsa, Hızırşah, Yakub, Beğce, Süleyman, Barak), sans naissance, de présence indéterminée au départ, et les filles, sans nom, dont l'une épouse Çandarlı Halil Pasha le Jeune ; Süleyman Bey reste distinct de Süleyman Çelebi, dont la fiche ne change pas. Sa mort de 1417 n'est pas programmée.
Zab (`seigneurie-6`) : un second état sans complément. « Abd al-Rahman ibn Mozni », nom plausible et déclaré, est un chef résolu : son état est permis, sa personne garde ses seules clés de chef, plus `etat_familial`, comme Théodore Ier. `conjoints=lacune` et `enfants=lacune` : la page ne nomme ni le titulaire, ni son épouse, ni ses enfants (les Banu Muzni à Biskra « from mid 14th century to 1402 ») ; ni célibat ni veuvage, aucune absence attestée, aucune exclusion, aucune fiche inventée. La conquête hafside de 1402 n'est pas programmée.
Horde d'Or (`grande-21`) : rien n'est ajouté. Le khan du 1er janvier 1400 n'est pas établi (Shadi Beg ou son prédécesseur) : ni fiche, ni complément, ni état, ni famille inventée ; la lacune d'identité est inchangée.
Les présences explicites sont `vivante`, `decedee` ou `indeterminee` ; seules les personnes vivantes ont des conjoints actifs. Une naissance familiale inconnue reste nulle, avec source nulle et lacune motivée.
Les états distinguent `union`, `veuvage`, `lacune`, et, pour les enfants, `documentes`, `absence_attestee`, `lacune`. France : enfants documentés ; Bretagne et Bohême : absence sourcée au départ. Jeanne de Bavière, morte le 31 décembre 1386, est explicitement exclue du mariage actif. Une table vide ne prouve rien ; une présence indéterminée précise les pages examinées et leur limite. Chaque état est copié en profondeur dans `etat_familial` du chef.
Chaque identité, naissance connue, état attesté, exclusion, parenté livrée et présence initiale porte une source `url`/`fait`. Les décès cités justifient la sélection de 1400, sans programmer de mort. Les relations non étudiées sont des lacunes motivées, jamais des absences attestées ; les autres chefs gardent leurs faits et lacunes.
Le même `valider_liens_familiaux` contrôle le catalogue résolu, la construction et `valider_personnages`, sans mutation ni hasard. **Niveau 2** : enfant strictement postérieur aux parents, mère de 15 à 45 ans révolus inclus. Isabeau reste née **vers 1370** : sept antériorités paternelles vérifiées, sept antériorités maternelles et sept âges maternels indéterminés, avec motif faute de bornes exploitables. Les filiations anglaises et écossaises ajoutent trente-quatre contrôles indéterminés, soit quarante-huit avec les quatorze français. Les filiations ibériques ajoutent six antériorités paternelles et dix contrôles maternels vérifiés, puis huit indéterminés (Béatrice, Inês et Martin de Sicile) : bilan avant Navarre et Milan de vingt-trois vérifiés et cinquante-six indéterminés ; aucune approximation ne donne de borne exploitable. Navarre et Milan ajoutent treize antériorités paternelles et vingt-quatre contrôles maternels : douze vérifiés et vingt-cinq indéterminés, soit trente-cinq vérifiés et quatre-vingt-un indéterminés avant Constantinople. Les six antériorités paternelles vérifiées concernent Jeanne (Foix), Charles, Lancelot, Valentine, Gian Maria et Filippo ; les six vérifications maternelles concernent Valentine, Gian Maria et Filippo. Aucun âge exact ni règle d'âge au mariage n'est ajouté. Les Ottomans ajoutent dix antériorités paternelles et dix contrôles maternels des cinq maternités établies, tous indéterminés faute de bornes exploitables : bilan de trente-six vérifiés et cent six indéterminés. Les Balkans ajoutent trois antériorités paternelles valaques et les deux contrôles de la maternité de Maria Tolmay, tous indéterminés (père `vers`, naissances inconnues) : trente-six vérifiés et cent onze indéterminés. Le Maghreb n'ajoute aucune filiation : le bilan reste à trente-six et cent onze. L'Autriche ajoute deux antériorités paternelles vérifiées (Albert IV, né le 19 septembre 1377, vers Marguerite et vers Albert V, août 1397) et quatre contrôles indéterminés de Jeanne-Sophie (`vers`, deux antériorités et deux âges maternels) : trente-huit vérifiés et cent quinze indéterminés. La Bourgogne ajoute dix-huit contrôles vérifiés (six antériorités de Philippe, né en janvier 1342, six antériorités et six âges maternels de Marguerite III, née le 13 avril 1350, de 21 ans pour Jean à 39 ans pour Philippe de Nevers) : cinquante-six vérifiés et cent quinze indéterminés. Le Palatinat ajoute vingt et un contrôles vérifiés (sept antériorités de Robert, né le 5 mai 1352, sept antériorités et sept âges maternels d'Élisabeth, née le 13 décembre 1358, de 17 ans pour Marguerite à 31 ans pour Otton) et trois indéterminés pour Frédéric (`vers`, sans bornes) : soixante-dix-sept vérifiés et cent dix-huit indéterminés. Bar ajoute dix-huit contrôles : six vérifiés (antériorités de Robert, né le 8 novembre 1344, et de Marie, née le 18 septembre 1344, et âges maternels de 32 ans pour Édouard, juin 1377, et de 35 ans pour Jean, 1380) et douze indéterminés pour Yolande (`vers`), Louis (`intervalle`), Yolande la Jeune (`vers`) et Jeanne (sans naissance) : quatre-vingt-trois vérifiés et cent trente indéterminés. Wurtemberg ajoute trois contrôles indéterminés pour Eberhard IV (`vers`) : l'antériorité d'Eberhard III (`intervalle`), celle d'Antonia (`vers`) et son âge maternel, faute de bornes exploitables : quatre-vingt-trois vérifiés et cent trente-trois indéterminés. La Morée n'ajoute aucune filiation. Branković, Evrenos et le Zab n'en ajoutent aucune non plus : le bilan reste à quatre-vingt-trois vérifiés et cent trente-trois indéterminés. Le catalogue ne simule ni génération, ni évolution familiale, ni succession, ni partage.

## La famille

`World.famille` (`sim.famille.Famille`) est l'état vivant des personnes. `World.charger` le pose après `construire_personnages` ; un monde construit à la main n'en a pas, et `to_dict()` le porte sous `famille` sinon. Les personnes tombent malades, meurent, naissent, grandissent et sont élevées, et un chef mort a son successeur (ci-dessous). Elles se marient d'une maison à l'autre (« Le mariage »), siègent au conseil (« Le conseil ») et pensent quelque chose les unes des autres (« La cour »). Le chef peut mener son armée et y laisser la vie (« Le chef à l'armée »). Une succession peut partager des terres et se contester (« Ce qu'une succession entraîne »). `World.graine_de_la_famille`, tirée au chargement après celle des villes et absente de `to_dict()`, est la graine de leur hasard.

**Niveau 1** : les identités, les dates et les liens sourcés (`data/personnages-1400.json`, complété sans le changer par `data/familles-1400.json`), et, dans les grandes lignes, la loi de succession de chaque maison. **Niveau 2**, plausible, jamais sourcé : les naissances que rien ne dit, les familles que les sources taisent, les talents, les traits, le nom que portent les enfants. Les chiffres sont dans `data/famille.toml`.

**Une personne** a un prénom, un nom, la maison où elle vit (`maison`), celle de son sang (`nee`, nulle si inconnue), son sexe, sa naissance (tick, négatif avant 1400) et sa précision (`estimee` quand rien ne la donne), son père, sa mère, ses conjoints vivants, son origine (`historique` ou `plausible`), ses traits et ses talents ; son tuteur, son mal, son terme et sa mort sont nuls au départ. Une femme mariée qui n'est pas chef vit dans la maison de son mari. `nee` est la maison de son père ; sans père connu, celle du catalogue, nulle pour une femme venue par union. Une personne `decedee` ou `indeterminee` au départ est morte avant 1400, à une date que les données ne disent pas (`mort = -1`) ; un complément daté, à sa date. Les personnes ne se mutent pas : `famille.ecrire` les remplace et tient les membres vivants de chaque maison.

**Tirages.** Tout ce que 1400 ne dit pas se tire des identifiants (`famille.tirage`, `blake2b`, graine fixe 1400) : le monde de départ est le même dans toutes les parties.

- **Naissance.** Un jour daté donne son tick (calendrier de 365 jours) ; un mois ou une année, leur milieu ; « vers » et « intervalle », la moyenne des années citées. Sans rien, une estimation qui respecte les dates déjà posées (un parent a au moins 15 ans de plus, une mère au plus 45) : un chef a de 25 à 60 ans, un parent de 20 à 35 ans de plus que son enfant.
- **Talents et traits.** Les talents se tirent de l'identifiant (`zlib.crc32`), dans l'ordre des domaines de `jauges.toml`. Un bâtard porte son trait ; un talent d'au moins 8 ou d'au plus 1 se lit dans un trait ; les autres traits se tirent à leur part, sans leur contraire. `qualite` dit si l'écran range un trait parmi les qualités ou parmi les défauts.
- **Familles plausibles.** Seules les maisons **suivies** (celles de `familles-1400.json` dont le chef est connu) en reçoivent, jamais une institution, une maison de `sans_famille` ni celle d'un chef femme. Un chef d'au moins 18 ans, sans conjoint connu et non veuf, a une épouse neuf fois sur dix. Des enfants n'y naissent que là où les sources se taisent (`enfants = lacune`, ou ni état ni enfant connu) : un tous les trois ans dès les 21 ans du père, cinq au plus, vivants six fois sur dix, d'une mère de 15 à 45 ans. Quand le chef est le seul membre connu de sa maison, il a un frère cadet une fois sur trois ; sans père connu, les deux reçoivent un père plausible, déjà mort.
- Les maisons plausibles hors des sources n'ont que leur chef.

**Une personne née en partie** a `origine = "jeu"` et pour identifiant `personne-<maison>-n<numéro>`, le numéro venant d'un compteur de `Famille`.

**Qui gouverne.** Le chef s'il a 16 ans, sinon son régent : sa mère si elle vit dans la maison, sinon le plus âgé des majeurs des siens, sinon lui-même. **Les siens** (`famille.des_siens`) sont le sang de la maison, qui lui est allié par un époux ou un enfant, et les veuves de la maison ; qui n'y vit que pour avoir suivi un exil (`Famille.exiles`) n'en est pas, ni régent ni conseiller, jusqu'à un mariage. L'enfant d'un exilé naît du sang de son père et reste un exilé. Les régences de 1400 n'en sont pas changées. Une compétence est le talent, réduit pour un mineur à la part de sa majorité (âge / 16) et, pour un malade, de la part que son mal lui ôte (`× (1 − affaiblit)`). `jauges.competences`, et par elle les points du mois et les batailles, lit celles de qui gouverne : un chef majeur de 1400 garde les siennes, la maison d'un mineur a celles de son régent.

**La succession** (`sim.succession`) ne retient que des vivants qui vivent dans la maison et sont de son sang (nés de la maison, ou descendant par les pères d'un aïeul du chef) ; jamais un bâtard ni sa descendance. La loi est celle que la maison s'est donnée (« Changer la loi »), sinon celle de `familles-1400.json`, sinon l'élection pour une institution et les mâles pour les autres ; une maison en apanage ou prise par un joueur suit les mâles.

| loi | ordre |
|---|---|
| `males`, `partage` | les fils par âge, chacun suivi de ses fils (ceux d'un fils mort prennent son rang), puis les frères et leurs fils, puis les parents par les pères, du plus proche au plus lointain |
| `ainesse` | de même pour les fils, puis les filles et leurs enfants, les frères, les sœurs, les neveux, les parents |
| `aptitude` | les majeurs par somme de compétences, puis les mineurs par âge |
| `election` | aucun héritier |

**Les partis** (`sim.mariage.partis`) : les vivants des autres maisons suivies, sans conjoint, de l'autre sexe, en âge (12 ans pour une fille, 14 pour un garçon), de même foi (un vassal sans foi déclarée prie comme son suzerain), sans aïeul commun à deux générations ou moins ; au plus trente, par écart d'âge. Une femme chef n'est un parti que pour un homme qui peut venir chez elle, et elle n'en trouve que parmi ceux-là. Une personne mariée n'en a pas, sauf un musulman de moins de quatre épouses. Une personne trop jeune les lit déjà : seul le refus dit qu'elle ne peut pas encore.

### La vie, mois par mois

`sim/famille_vie.py`, chiffres dans les tables `vie`, `maux`, `naissances`, `education` et `inconnus` de `data/famille.toml`. **Niveau 2** tout entier : aucune mort de l'histoire n'est programmée.

**Quand.** `famille_vie.avancer` est appelé chaque jour par `jauges.avant_le_tick`, avant le mois des jauges, donc hors du tick : le tick nu ne lit ni le registre ni les personnes. Il joue les maisons dont c'est le jour du mois (`crc32(maison) % 30 == tick % 30`, le jour de leur part), et dans chacune ses vivants par identifiant ; un nouveau-né ou un nouveau chef commencent le mois suivant. Une fois tous les vivants du jour passés, la cour de chaque maison suivie du jour vit son mois (« La cour »). `Famille.jour` garde le dernier tick joué : un jour rejoué (l'IA qui échoue après lui) ne compte pas deux fois. `python3 -m sim` rejoue les gestes du jour (`--gestes`) après lui et après le mois, comme l'IA les avait choisis. Rien au tick 0, rien dans un monde sans famille. Tout le hasard vient de `famille.tirage(graine_de_la_famille, mot, personne, tick)`, jamais du générateur du monde : une naissance ne change pas la récolte.

**Les maux.** Chaque mal a un nom, une phrase, un `poids` (0 : il ne vient que de sa cause), les âges qu'il prend, la part des malades qui guérit ou meurt en un mois et la part des compétences qu'il ôte. En un mois, un seul tirage partage un malade entre mort, guérison et rechute. Un bien portant tombe malade avec la chance `meurent_par_an(âge) / 12 × Π mortalite des traits / (Σ poids × mort / (mort + guerison) / Σ poids)`, sur les maux de son âge, bornée à 1 ; le mal se tire par poids. La mortalité obtenue suit la table à moins de 15 % jusqu'à 70 ans ; au-delà elle reste en dessous, parce qu'un malade ne retombe pas malade.

**La peste.** Quand un foyer est actif dans la cellule du siège, chaque membre a `peste_par_mois` de chances de la prendre ; elle remplace un autre mal.

**La mort** (`famille_vie.mourir(monde, personne, cause)`, pour un mal ou toute autre cause) pose `mort` et `cause`, retire les conjoints des deux côtés (seuls les vivants en ont), les places du conseil, les élèves et la tête d'une armée ; un chef mort a aussitôt son successeur. `cause` est la clé d'un mal, ou de la table `causes` (`bataille`, `poison`), dont le nom servi s'accorde avec le mort (« Tué à la bataille », « Empoisonnée »).

**Les naissances** (maisons suivies). Une femme mariée dont un époux d'au moins 14 ans vit dans la maison, de 16 à 45 ans et sans `terme`, conçoit, sauf s'il mène une armée, avec la chance de son âge (`naissances.par_mois`) × la `fecondite` des traits des deux × ce qu'ils pensent l'un de l'autre (« La cour ») ; `terme = tick + 270`, `pere_attendu` garde le père. Au premier jour de sa maison à partir du terme elle accouche, même veuve (enfant posthume), et prend la fièvre des couches avec `part_des_couches`. L'enfant est mort-né avec `mort_nes` ; sinon fille ou fils à parts égales. Son prénom est, une fois sur trois, celui d'un parent ou d'un aïeul du même sexe, sinon un de la culture de la maison, jamais celui d'un frère ou d'une sœur en vie ; son nom suit la règle des enfants de 1400, `nee` est la maison de son père. Chaque talent tient pour moitié de la moyenne des parents, pour moitié d'un tirage entre les bornes des jauges ; chaque trait à `part` se tire à sa part, plus `trait_par_parent` par parent qui l'a, jamais avec son contraire. Aucun trait de compétence avant la majorité.

**L'éducation.** De 6 ans à la majorité, chaque mois, chaque talent se rapproche de la compétence de qui élève l'enfant, de `par_mois` de l'écart : son `tuteur` s'il vit, sinon son père, sinon sa mère, s'ils vivent dans sa maison, sinon personne et le talent ne bouge pas. À la majorité, le tuteur s'efface et les traits de compétence se relisent des talents.

**La succession.** `famille_vie.succeder` prend le premier de `succession.ordre`, lu avant d'effacer le mort. À défaut : une institution élit un homme de 40 à 60 ans, nommé « <prénom>, <titre> » d'après la table `institutions` de `familles-1400.json` (titre `elu`) ; une maison des sources, ou prise par le joueur, reçoit un parent éloigné de 20 à 45 ans, de son sang et de son nom (`lointain`) ; une maison en apanage que le joueur n'a pas rend sa terre (« Le partage ») ; un petit seigneur a un fils de 18 à 35 ans (`fils`), au prénom de l'aire de sa terre (`World.aires_des_terres`, lue de la carte au chargement) et au même « , seigneur de … », sans père inscrit ni chronique : le mort sort de `Famille.personnes`, sauf si sa maison est suivie, s'il était tuteur ou qu'une demande en mariage le nomme encore. Le fils d'un petit parti, né « …, fils du seigneur de … », prend « , seigneur de … » en succédant. L'enfant posthume d'une veuve remariée naît chez elle, du sang et du nom de la maison de son père. Dans les autres maisons, un chef qui porte un prénom que sa maison a numéroté prend le numéro suivant (« Amédée IX de Savoie ») ; sans numéro connu, ou s'il en a déjà un, son nom ne change pas. `World.chefs[maison]` est remplacé, `Famille.regnes[maison] = {depuis, titre, avant}` le note. La Concorde ne change pas ; dans une maison suivie, le Droit et parfois les terres changent (ci-dessous). `succeder` peut être appelé hors du tick ou pendant lui : les gestes déjà déposés restent valides, et ceux que la succession rend impossibles ne font rien.

**La chronique** (`Famille.chronique`, maisons suivies) : `{tick, sorte, maison, personne, autre}` pour `naissance` (autre : la mère), `mort_ne` (sans personne), `mort` (avec `cause`), `succession` (autre : le chef mort ; avec `titre`), `majorite`, `mariage` (autre : le conjoint ; avec `dot`, `couple` : les deux époux, et `noms` : leurs noms aux noces), `apanage` et `retour` (avec `cell_id` et `terre`, « de … »), `heritage` (autre : le mort ; noté dans la maison qui donne et dans celle qui reçoit), `blessure` (le chef blessé à la bataille), `contestation`, `pretendant` (l'exil ; avec `hote`, le nom du pays), `loi` (avec `loi`), `depart` (un conseiller que nul ne paie ; avec `place` et `nom`), `amitie`, `amour`, `rivalite` (les liens d'une cour ; autre : le second, avec `noms`), `complot` (un complot pris ; autre : la cible ; avec `complot` : sa sorte, `issue` et `noms`), `eloignement`, `arrestation` et `rappel` (avec `noms`). Qui est sorti du monde garde dans `depart`, `mariage`, les liens et les faits de la cour le nom que le fait a retenu.

### Ce qu'une succession entraîne

`sim/heritage.py`, chiffres dans la table `succession` de `data/famille.toml`. **Niveau 2** tout entier. Seules les maisons suivies sont concernées. `heritage.plan` lit tout sans rien écrire, `executer` écrit le plan une fois le nouveau chef posé ; `prevoir` sert le même plan avant la mort.

**Le Droit.** L'héritier reçoit `droit[titre]` (fils 55, petit-enfant 52, frère 45, neveu 42, parent 35, cousin éloigné 25, élu 50), + `mineur` (−10), + `femme` (−5), + `part_du_droit_ancien` (0,4) × (Droit du mort − neutre), borné. Les modificateurs des jauges suivent aussitôt. Ensuite, chaque mois, un Droit sous son neutre se relève de `droit_par_mois` (0,25), sans le dépasser, quand le chef est majeur (« Le pays et ses jauges »).

**Les terres qu'une maison détache** (VISION.md : le lieu est l'unité de la terre), pour un apanage, un héritage, un prétendant ou une dot (`foncier.detachables`, `foncier.retenue`, `heritage._lots`) : hors de la cellule de son siège, tout ce qu'elle tient dans la cellule, d'un seul tenant ; dans celle de son siège, ses villages, un lieu à la fois. Le lieu de son siège et le bourg de sa cellule (rang 0) ne s'en détachent jamais. Une cellule assiégée ou où la maison a un gage, reçu ou donné, ne donne rien. En 1400, presque toute maison suivie n'a à détacher que des villages de la cellule de son siège (la Savoie : un seul). Un village qui part ne change le maître ni de la ville, ni de ses métiers, de ses consignes et des bâtiments de la province, qui suivent le bourg.

**Le partage** (loi `partage`). Les fils du mort, majeurs, vivant dans la maison, autres que le nouveau chef, au plus `freres_au_plus` (2), par âge, reçoivent chacun une terre en apanage. Il y faut une petite maison à prendre : une vassale directe `plausible` au registre, que rien ne suit, que le joueur n'a pas, où ne vit que son seigneur et que le monde ne nomme pas ailleurs (parent, époux, tuteur, conseiller, demande, chronique, les liens d'une cour exceptés) ; pour une terre, celle qui siège dans sa cellule, à défaut dans une voisine, à défaut n'importe laquelle, la plus petite par identifiant. Dans la cellule du siège, un cadet reçoit des villages, du moins peuplé au plus peuplé, tant qu'ils tiennent dans `part_d_une_terre` (0,34) des habitants que la maison tient elle-même, divisée par le nombre de cadets servis, au moins un. Parmi cet ensemble et les terres des autres cellules, il reçoit la plus peuplée qui ne dépasse pas `part_d_une_terre` de ces habitants, à défaut la plus petite.

`apanager(monde, maison, personne, cell_id)` (dans la cellule du siège, un village) : le cadet, ses épouses et ses enfants non mariés prennent la tête de la petite maison ; l'ancien seigneur sort du monde sans mort ni chronique ; le lot passe par `guerre.transmettre`. La maison devient suivie et `Famille.apanages[maison] = {tronc, cell_id, rangs, autres, nom, culture, terre, depuis}` la note ; elle porte le nom et la culture du tronc (`famille.fiche_de_famille`). Un prétendant qui tient déjà un apanage reçoit la terre chez lui (`autres`). Une maison suivie, petite, n'est plus proposée comme petit parti.

**Le retour.** Quand une maison apanagée n'a plus d'héritier à la mort de son chef, les lieux de l'apanage qu'elle tient encore reviennent au tronc (chronique `retour`), un petit seigneur la reprend et elle n'est plus suivie. La maison du joueur reçoit à la place un cousin éloigné.

**Les parts des femmes.** Quand le mort ne laisse ni fils ni petit-fils dans l'ordre des héritiers et qu'aucune femme n'hérite : ses filles puis ses sœurs, vivant par mariage dans une autre maison suivie, au plus `parts_des_femmes_au_plus` (2), par âge. La maison de l'époux reçoit la terre la moins peuplée (un village, dans la cellule du siège) que `mariage.refus_de_la_terre` accepte : elle touche ce que tient son pays, ou elle est à portée de marche de lui, car un héritage peut faire une enclave, ce qu'une dot ne peut pas (chronique `heritage`) ; et, si les têtes des deux pays traitent, sont différentes et sans lien d'hommage, celle de l'époux reçoit une revendication `heritage` sur l'autre, avec ou sans terre reçue.

**La contestation.** Après la succession (hors institution et hors cousin éloigné), les majeurs mâles du sang qui vivent dans la maison, autres que le nouveau chef, dans l'ordre de `succession.ordre` relu pour lui, tirent chacun leur chance : (`base` 0,10 + `par_point` 0,012 × les points de Droit sous le neutre + `mineur` 0,15 si le chef est mineur + `aptitude` 0,15 sous la loi d'aptitude) × 2 pour un ambitieux, × 0,3 pour un loyal, × 0,3 pour un conseiller de la maison, × 0,3 pour qui vient de recevoir un apanage, × (1 − ce qu'il pense du nouveau chef / 100, borné à [0,3 ; 2], sans ce qui tient aux charges, aux héritiers et au Droit), au plus 0,8. Un prisonnier ne conteste pas. Le premier qui l'emporte est le prétendant : `Famille.contestations[maison] = {pretendant, depuis}`, avec `appui` quand une intrigue l'y a poussé (« Les intrigues »). La contestation s'efface s'il meurt, quitte la maison et ses apanages ou devient chef, et à la succession suivante. La maison tranche par un événement à choix (« Les événements à choix »).

**Les revendications** nées des siens (`pretendant`, `heritage`) sont des `Revendication` de `World.revendications`, de source `famille`, écrites aussi sous `droits_gagnes` dans `to_dict()`. `Famille.droits = [{personne, maison, cible, regle, debut, fin, texte}]` les suit : chaque jour de vie, on retire celles dont la personne est morte ou dont le terme (`annees`, 15) est passé, et elles seules.

**Changer la loi.** `changer_la_loi` `{maison, loi}` : `males`, `ainesse`, `partage` ou `aptitude`. Il faut un chef majeur, qui règne depuis `annees_de_regne` (un règne d'avant 1400 se compte depuis le premier jour), une fois par règne, 60 points de Plume ; le Droit baisse de 10. Refus en clair : maison inconnue, sans chef ou non suivie, institution, loi inconnue ou déjà la sienne, chef mineur, règne trop court, loi déjà changée, Droit à son minimum, Plume insuffisante (les points engagés par les autres gestes comptent, dans les deux sens). Au tick suivant, `Famille.lois[maison] = {loi, chef, depuis}`.

**La maison du joueur.** Choisir une maison que rien ne suit (un petit seigneur, une maison sans chef connu) la fait suivre, à l'étape des intentions : un chef plausible s'il manque, une épouse et des enfants par les règles de `[familles_plausibles]`, la culture de sa terre, les enfants « <prénom> de <lieu> », la loi des mâles (`Famille.entrees` pour une maison que les sources taisent). Hors de la mort d'un chef à la bataille, c'est le seul moment où le tick lit le registre pour la famille.

**Mesure**, familles seules avec leurs mois de jauges et d'événements, vingt ans, graines 0 et 1 : 40 successions chacune, 5 et 3 partages, 2 et 3 héritages de terre, 1 et 0 dot en terre, 2 et 4 contestations (une terre donnée, un silence acheté, quatre exils), 8 et 10 revendications vivantes à la fin. Les dots en terre sont rares parce que, sans guerre ni dépense, les trésors ne se vident pas. Avec un `ia_droit` de 50, l'IA quittait le partage cinq à huit fois en vingt ans, et il ne restait presque rien à partager.

**La preuve longue** (`tests/test_vingt_ans.py`) joue vingt ans du monde entier avec l'IA, graine 0, une seule fois pour toutes ses questions, sous un joueur qui a pris Bar et ne fait rien. Mesuré : 322 naissances, 286 mariages (comptés dans chaque maison), 225 morts, 40 successions, 5 lois changées, trois terres passées par la part d'une femme et une en apanage, 2 contestations, deux chefs blessés à la bataille, aucun geste de famille refusé ; les maisons suivies passent de 333 à 470 personnes, et le vieux duc de Bar a laissé sa place à son fils.

### Le chef à l'armée

Chiffres dans les tables `a_l_armee`, `maux.blessure` et `causes` de `data/famille.toml`. **Niveau 2** tout entier : aucun chef de l'histoire n'est placé à une armée ni ne meurt à date dite.

**Le geste.** `mener_l_armee` `{maison, armee, mene}` (`sim/gestes_de_la_famille.py`) : `mene` vrai, le chef prend la tête de l'armée ; faux, il rentre, d'un jour à l'autre et d'où qu'il soit. `Famille.meneurs` : identifiant d'armée → le chef qui la mène, écrit dans `to_dict()` sous `meneurs: [{armee, personne}]` quand il y en a. Le geste s'applique à l'étape des intentions, avant la marche du jour. Redonné pour la même armée avant le tick, il remplace celui qui attend ; les gestes en attente comptent comme faits. Il est sans effet si, depuis le dépôt, le chef a changé ou le geste serait refusé. Refus en clair : maison inconnue ou sans chef ; armée disparue, à une autre maison ou aux prises dans une bataille ouverte ; pour en prendre la tête, chef mineur ou malade, qui la mène déjà ou en mène une autre, armée hors de la cellule du siège ; pour rentrer, une armée qu'il ne mène pas. Une levée du même jour n'est pas encore une armée. HTTP ne l'accepte que pour `maison_du_joueur`.

**Il n'en est plus le meneur** quand l'armée se dissout (`guerre._dissoudre`), quand il meurt, quand un autre devient chef, ou quand il quitte son apanage. À l'armée, il gouverne comme chez lui (les points ne changent pas), mais sa femme ne conçoit pas. Une maison dont le seigneur mène une armée ne se donne pas en apanage.

**Ce qu'il y donne et ce qu'il risque** : « La rencontre ».

**Servi.** Une personne de `/famille` porte `en_campagne: null | {armee, cell_id}`, et sa page dit où elle mène ses hommes. Chaque armée de `/guerres/ordres` porte `meneur: null | {personne, nom}`, `mener: {refus, bulle}` (le refus de `mene` vrai aujourd'hui) et `rentrer: {refus, bulle}`. `bulle` (`famille_pages.a_la_tete`, nulle sans chef) est ce que l'écran dit du geste : la compétence de guerre avec et sans lui, ce qu'il risque au moins à chaque bataille, battu ou vainqueur (`famille_vie.risques_a_la_bataille`, sans pertes ni assaut), et qui lui succéderait.

**L'IA** (`famille_ia`), chaque jour où l'une de ses maisons suivies, hors celle du joueur, a une armée : elle met son chef à la tête de la plus grosse de celles qui sont au siège, quand c'est un homme, majeur et bien portant, qui vaut au moins `ia_guerre` (5) à la guerre et n'a pas passé `ia_age` (60) ans, que rien ne conteste sa succession et que son premier héritier est un fils ou un petit-fils (raison `un_bon_chef_et_un_fils_derriere_lui` : `guerre`, `age`, `heritier`). Elle ne le rappelle pas : l'armée dissoute, il est rentré. Ce geste est hors du geste du mois.

### Confier un enfant

`confier_l_education` `{maison, personne, tuteur}` (`sim/gestes_de_la_famille.py`) ; `tuteur: null` rend l'enfant à ses parents. Le tuteur vit dans la maison ou est le chef d'un vassal direct du registre, il est majeur et élève moins de trois enfants. Refus en clair : maison inconnue ou sans chef, enfant pas de la maison ou déjà majeur, tuteur inconnu, mort, mineur, hors de portée, déjà à trois élèves ou déjà celui de l'enfant. Redonné pour le même enfant avant le tick, le geste remplace celui qui attend ; il s'applique au tick, sans effet si l'enfant ou le tuteur ne sont plus là. HTTP ne l'accepte que pour `maison_du_joueur`.

**L'IA** (`sim/famille_ia.py`), au jour du mois de chaque maison suivie, sauf celle du joueur, confie un enfant de 6 ans ou plus sans tuteur au maître le plus compétent à portée, s'il dépasse (somme des compétences) le parent qui l'élève, ou les talents de l'enfant que personne n'élève ; l'enfant qui y gagne le plus, un geste par maison et par mois (`un_maitre_meilleur_que_le_parent`). Comme les autres décisions, elle attend la fenêtre des flux pleine.

### Le conseil

`sim/conseil.py`, geste dans `sim/gestes_de_la_famille.py`, chiffres dans la table `regles_du_conseil` de `data/famille.toml`. **Niveau 2** tout entier : aucun conseiller de l'histoire n'est installé, les charges sont vides en 1400.

**Trois charges** (tables `conseil`), chacune pour une réserve de points : le trésorier la Plume, le chancelier le Sceau, le maréchal l'Épée. `Famille.conseils` : maison → {charge : {`personne`, `depuis` : le tick où elle l'a reçue}}. Ce que le conseiller rapporte chaque mois : `part` (0,4) × sa compétence dans le domaine de la réserve × le taux de la réserve, en plus de ce que donne qui gouverne (« Le pays et ses jauges »).

**Qui siège.** Un majeur vivant des siens (« Qui gouverne »), ni le chef ni le régent, ou le chef majeur d'un vassal direct du registre. Une personne ne tient qu'une charge. Qui meurt, quitte la maison par mariage, devient son chef ou son régent, ou dont la maison n'est plus vassale directe ne compte plus : les lectures l'ignorent aussitôt, et sa charge s'efface à sa mort, à ses noces, à la succession, sinon au jour du mois de la maison.

**Le geste.** `nommer_au_conseil` `{maison, place, personne}` ; `personne: null` reprend la charge. Redonné pour la même charge avant le tick, il remplace celui qui attend ; il s'applique au tick, sans effet si la personne ne peut plus siéger. Qui reçoit une charge quitte celle qu'elle tenait ; un seul geste change de titulaire. La donner ou la reprendre laisse un souvenir (« La cour »). Une charge donnée se garde `jours_avant_de_reprendre` (360) jours : avant, elle ne se reprend ni ne se redonne ; vidée par un départ, elle se redonne aussitôt. Refus en clair : maison inconnue ou sans chef, charge inconnue, charge déjà vide, charge donnée depuis trop peu (avec les jours restants), personne inconnue, morte, mineure, chef ou régent de la maison, hors de portée, siégeant déjà, un premier mois de gages que le trésor libre ne paie pas. HTTP ne l'accepte que pour `maison_du_joueur`.

**Ce qu'il coûte** (`sim/gages.py`, `data/conseil.toml`). Chaque mois (« La monnaie et le trésor »), le trésor paie chaque conseiller là où le prince tient sa cour, sur la ligne `conseil`, « Gages du conseil » :

```
gages = 0,05 × (compétence / 10)² × ce que rapporte un mois ordinaire × son caractère
```

Un mois ordinaire (`monnaie.recettes_prevues`), et non le dernier mois fini : il demande chaque mois ce qu'il demandait le jour où on l'a nommé. Loyal, il demande un quart de moins ; ambitieux, moitié plus. Celui que le trésor ne paie pas en entier, une fois gardé ce que les gestes déposés ont engagé, quitte le conseil sans rien prendre, et ne remplit plus de réserve dès ce mois-là ; la chronique le note (`depart`) et l'alerte `conseil` dit trente jours pourquoi la charge est vide.

**Ce que le pays en pense.** Ses qualités et ses défauts comptent dans la loyauté des ordres (« Les trois ordres »), sous la raison `conseil:<charge>` : lettré, clergé +5 ; bâtard, clergé −5 ; éloquent, villes +5 ; brouillon, villes −5 ; vaillant, noblesse +5 ; craintif, noblesse −5 ; cassant, noblesse et villes −5. Le vassal dont le chef siège au conseil de son suzerain l'estime de 15 points de plus (« Les vassaux », raison `conseil`).

**Les alertes et les nouvelles de la famille** (« Les alertes et les nouvelles ») : `sans_heritier`, le chef sans héritier (hors les institutions), avec qui régnerait à défaut ; `maladie`, le chef ou son premier héritier malade ; `mariage`, une demande qui attend la réponse de la maison ; `conseil`, une charge vide quand quelqu'un peut la prendre, et pourquoi le dernier est parti ; `deuil` et `naissance`, les morts et les naissances de la maison pendant dix jours, la mort du chef avec son successeur. Une succession contestée se signale comme un événement (`evenement`).

### La cour

`sim/cour.py`, gestes dans `sim/gestes_de_la_cour.py`, chiffres dans `data/cour.toml`. **Niveau 2** tout entier : plausible, jamais sourcé.

**Qui en est.** Les majeurs vivants d'une maison et ceux qui tiennent une charge à son conseil, chefs de vassaux compris, moins les écartés (« Les complots »). `World.cour` (`to_dict()["cour"]` quand il n'est pas vide) garde `souvenirs` (de → vers → `{cause, points, debut, fin, scene}`), `liens` (`(un, autre)` → `{sorte, depuis}`), `promesses` (personne → `{de, maison, quoi, depuis}`) et `dons` (personne → le jour du dernier) ; ce que les complots y gardent est dit plus bas.

**L'opinion** de l'un sur l'autre est la somme de causes nommées, bornée à ±100. `cour.Lecture` la lit sans rien écrire. Les unes se lisent sur le monde et durent autant que leur état :

| cause | quand | points |
|---|---|---|
| `enfant`, `parent` | son fils ou sa fille, son père ou sa mère (par `pere` et `mere`, jamais plus loin) | +25, +20 |
| `fratrie` | même père ou même mère | +10 |
| `conjoint` | son époux ou son épouse | +10 |
| `ecart_d_age` | entre époux, par année d'écart au-delà de 12, 20 au plus | −1 |
| `semblable`, `contraire` | par trait de `[caracteres]` que les deux ont ; par paire opposée (`contraire` de `famille.toml`, ou la qualité et le défaut d'un domaine), comptée une fois | +8, −12 |
| `charge` | envers qui gouverne, quand il tient une charge à son conseil | +15 |
| `sans_charge` | envers qui gouverne, un homme majeur parmi les 5 premiers héritiers qui n'a pas de charge | −18 |
| `place` | un ambitieux qui est dans l'ordre de succession, envers le chef et chacun de ceux qui passent avant lui | −15 |
| `droit` | envers le chef, chez ceux de son sang, par point de Droit sous le neutre | −0,4 |
| un trait de l'autre | éloquent +8, loyal +6, vaillant +5, lettré +3, brouillon −3, craintif −4, ambitieux −6, cassant −10 | |

Les autres sont des **souvenirs**, datés. Leurs points s'usent à parts égales : `points × (fin − jour) / (fin − debut)`. Le même, répété, s'ajoute à ce qui en reste, sans dépasser sa borne en valeur absolue, et repart pour toute sa durée. On ne retient rien d'un mort, d'un inconnu ni de soi.

| souvenir | points | années | borne | qui le garde, et quand |
|---|---|---|---|---|
| `titre_donne` | +25 | 8 | 40 | qui reçoit une charge qu'il n'avait pas à ce conseil, envers qui gouverne |
| `charge_reprise` | −35 | 10 | 60 | qui la perd par ce geste, reprise ou donnée à un autre, envers qui gouverne |
| `terre_donnee` | +35 | 15 | 50 | qui reçoit un apanage, envers qui gouverne à ce moment |
| `mariage_arrange` | +12 | 8 | 20 | qui est marié par un autre, envers qui gouverne sa maison |
| `mesalliance` | −18 | 10 | 30 | de même, quand on lui donne un petit parti |
| `noces` | +15 | 6 | 15 | les deux époux, l'un de l'autre |
| `naissance` | +12 | 6 | 30 | les deux parents d'un enfant vivant, si le père vit |
| `silence_paye` | +15 | 6 | 25 | le prétendant dont on achète le silence, envers qui gouverne |
| `don` | +25 | 4 | 50 | qui reçoit un don, envers qui gouverne |
| `promesse` | +15 | 2 | 15 | qui attend, envers qui a promis ; ôté quand la promesse se juge |
| `promesse_tenue` | +20 | 8 | 40 | de même, la promesse tenue |
| `promesse_rompue` | −40 | 10 | 60 | de même, la promesse oubliée |
| `entente` | +15 | 6 | 50 | les deux, après une bonne rencontre ; la scène le nomme |
| `querelle` | −20 | 6 | 60 | les deux, après une mauvaise ; la scène le nomme |
| `infidelite` | −40 | 12 | 60 | l'époux trompé, envers les deux amants |
| `grace` | +35 | 8 | 45 | qui est gagné, pardonné ou rappelé, envers qui gouverne |
| `trahison` | −50 | 15 | 70 | qui un complot pris visait (et, pour un vol, qui gouverne), envers le meneur |
| `eloignement` | −25 | 8 | 40 | qui est éloigné, envers qui gouverne |
| `arrestation` | −50 | 15 | 70 | qui est arrêté, envers qui gouverne |
| `proche_frappe` | −15 | 8 | 40 | son époux, ses parents, ses enfants, ses amis et ses amours restés à la cour, envers qui gouverne |
| `injustice` | −12 | 6 | 36 | tous ceux qui restent à la cour quand on écarte sans preuve, envers qui gouverne |
| `raison_donnee` | +15 | 6 | 25 | le rival à qui l'on donne raison, envers qui gouverne |
| `raison_refusee` | −20 | 8 | 40 | l'autre rival ; qui rend ce qu'il a volé ; qui était visé par celui qu'on gagne ou pardonne |

**Le mois** d'une maison suivie (`cour.un_mois`, appelé par `famille_vie.avancer`, donc hors du tick), dans l'ordre :

1. **L'oubli**, une fois par jour pour le monde entier : les souvenirs finis ou dont l'un est mort, les liens, les promesses et les dons des morts, les promesses d'une maison que rien ne suit plus.
2. **Les promesses** de la maison : tenue dès que la personne a une charge à son conseil, ou un conjoint ; oubliée au bout de 720 jours ; elle tombe sans rien quand qui l'a faite meurt ou ne gouverne plus.
3. **Une rencontre**, avec la chance `par_mois` (0,35) quand la cour a deux personnes au moins : une paire tirée au hasard s'entend avec la chance

```
0,55 + 0,006 × moyenne des deux opinions + traits des deux      bornée à [0,1 ; 0,9]
traits : éloquent +0,10 · loyal +0,05 · ambitieux −0,05 · cassant −0,15
```

   et garde `entente` ou `querelle`, dans les deux sens, avec la même scène.
4. **Les liens.** D'abord ceux qui finissent, puis ceux qui naissent ; une paire n'a qu'un lien, et celle qui perd le sien attend le mois suivant.
5. **Les complots** de la maison (« Les complots »).

| lien | naît quand chacun pense de l'autre | finit quand | entre qui |
|---|---|---|---|
| `amour` | au moins +50 | l'un tombe sous +15 | un homme et une femme, époux ou sans proche parenté (ni aïeul, ni parent ou grand-parent commun) |
| `amitie` | au moins +45 | l'un tombe sous +20 | les autres |
| `rivalite` | au plus −35 | l'un remonte au-dessus de −10 | tous |

Un lien finit aussi quand aucune cour ne réunit plus les deux : ni la même maison, ni une charge chez l'autre. Un amour hors mariage donne `infidelite` à l'époux de chacun. La naissance d'un lien s'écrit dans la chronique.

**Les époux.** La chance d'un enfant (« La vie, mois par mois ») est multipliée par 1,3 quand l'amour les unit, par 0,4 quand l'un pense de l'autre −20 ou moins. Les opinions ne se lisent que si le tirage en dépend.

**Le don et la promesse** sont des intentions, appliquées au tick suivant et sans effet si elles ne tiennent plus ; HTTP ne les accepte que de `maison_du_joueur`. Les siens les prennent pour eux seuls : ils ne comptent pas comme agir pour son pays.

- `faire_un_don` `{maison, personne}` : 0,1 mois de recettes ordinaires (`gages.recettes_du_mois`), 20 florins au moins, arrondi au-dessus, compté au dépôt, engagé jusqu'au tick, payé à la bourse du siège sur la ligne `dons`. Une fois par personne en 360 jours. Refus : maison inconnue ou sans chef, personne qui n'est pas de la cour ou n'est plus de ce monde, qui gouverne, don reçu depuis trop peu (avec les jours restants), don déjà parti, siège hors de la carte, trésor insuffisant.
- `promettre` `{maison, personne, quoi}` : `charge` ou `mariage`. Refus : promesse inconnue, maison inconnue ou sans chef, personne qui n'est pas de la cour, qui gouverne, une promesse qui attend ou déjà partie ; pour une charge, qui en a une ou ne peut pas siéger ; pour un mariage, qui est marié, n'est pas de la maison ou n'a pas l'âge. Ce qui ne se promet pas par nature (déjà une charge, déjà marié, ne peut pas l'avoir) ne s'offre pas à l'écran (`interdite_par_nature`).

**L'IA** (`sim/cour_ia.py`), au jour du mois d'une maison suivie, hors celle du joueur, fait au plus un geste envers sa cour, en plus de son geste du mois et des pièces qu'il ne prend pas. Un chef cassant ou ambitieux n'en fait aucun. Elle ménage qui pense de qui gouverne +5 ou moins, l'ambitieux d'abord, puis le mieux placé pour hériter, puis le plus amer : un don si ses pièces libres en valent 5, sinon la promesse d'une charge vide, sinon d'un mariage (`un_don_a_qui_gronde`, `une_promesse_a_qui_gronde`). Et elle tient parole autant qu'elle peut : une charge vide va d'abord à qui elle est promise, s'il vaut `ia_au_moins` et qu'elle paie ses gages ; qui a la promesse d'un mariage est le premier qu'elle marie.

**Servi.** `GET /famille/cour?maison=M` (`sim/cour_servie.py`), sous le verrou du tick : `{maison, nom, tick, date, gouvernant, personnes: [{id, nom, sexe, age, maison, charge}], regards: [{de, vers, total, raisons: [{cause, nom, points, depuis, fin}]}], liens: [{sorte, nom, personnes: [a, b], depuis}], promesses: [{personne, quoi, quoi_nom, jours}], gestes: [{personne, don: {florins, refus}, promesses: [{quoi, nom, refus}]}]}`. Un regard par couple ordonné de la cour ; `points` ne sont pas arrondis et `total` est leur somme dans la borne ; `depuis` et `fin` sont des dates, nulles pour un état du monde. Le `nom` d'un lien dit ce que `b` est à `a`. `jours` : ce qui reste pour tenir. Maison absente ou vide, 400 ; inconnue, 404. Les pages `personne`, `famille` et `conseil` montrent la même lecture (« Les pages servies et les décisions »).

**Coût**, sur le VPS : le jour de la famille passe d'environ 0,6 à 1,5 ms au départ ; au bout de vingt ans, les complots compris, environ 4 à 5 ms. La route et la page `famille` de la Savoie se lisent en moins de 30 ms.

**Ce qui n'est pas simulé.** Les enfants n'ont pas d'opinion : ils ne sont d'aucune cour avant leur majorité. Aucun bâtard ne naît d'un amour.

### Les complots

`sim/complot.py`, ce qui en est servi dans `sim/complot_servi.py`, gestes dans `sim/gestes_de_la_cour.py`, IA dans `sim/cour_ia.py`, chiffres dans `data/complot.toml`. **Niveau 2** tout entier : plausible, jamais sourcé. `World.cour` garde `complots` (maison → celui qui court), `affaires` (les finis, gardés 1 825 jours), `ecartes` (personne → `{comment, maison, depuis, par}`), `enquetes` (maison → le tick où elle finit), `evenements` (maison → l'affaire de cour qui attend), `derniers_evenements` et `complots_nes`. Le hasard vient de `famille.tirage(graine_de_la_famille, …)`.

**Quatre conditions**, et qu'une manque suffit à empêcher un complot. Le meneur est de la cour, n'est ni le chef ni qui gouverne, et n'est pas loyal. Qui pense de qui gouverne +20 ou mieux ne trouble pas sa cour : il ne complote contre personne et n'aide personne.

- **Une ambition**, selon la sorte (tableau).
- **Une rancune** : il pense de sa cible −15 ou moins. Envers un enfant, ou envers qui passe devant lui sans qu'il ait de grief contre sa personne, c'est la rancune envers le chef qui compte.
- **Des complices** : ceux de la cour qui pensent de lui au moins 20 de plus que de la cible, et d'elle au plus +10, jamais un loyal ; quatre au plus, les plus acquis d'abord.
- **Une occasion** du monde ce jour-là.

| sorte | meneur et cible | ambition | complices | talent | mois | signe par mois | chance | occasions, et ce qu'elles ajoutent |
|---|---|---|---|---|---|---|---|---|
| `voler` | un conseiller, contre qui gouverne ; la maison a une bourse à son siège | sa charge, son caractère | 0 | gestion | 18 | 0,10 | 0,90 | comptes mal tenus (gestion 3 ou moins), un enfant gouverne, le chef à l'armée +0,10 ; guerre +0,05 |
| `reclamer` | un homme majeur de la maison, dans la succession, ni fils ni petit-fils du chef, quand nul ne conteste ; contre le chef | ambitieux, ou parmi les 5 premiers héritiers | 1 au moins, +0,12 chacun | diplomatie | 9 | 0,18 | 0,25 | un enfant gouverne +0,25 ; Droit à 10 points sous son neutre +0,15 ; règne de moins de 3 ans, pas de fils, chef à l'armée, cible malade +0,10 ; chef de 50 ans, guerre +0,05 |
| `tuer` | contre le chef, qui passe devant lui ou qu'il hait (son rival, l'époux qu'il évite) | la place que cette mort rapproche, la haine | 1 au moins, +0,10 chacun | guerre | 7 | 0,20 | 0,15 | cible malade +0,25 ; chef à l'armée +0,15 ; un enfant gouverne +0,10 ; Droit mince, guerre +0,05 |

**La naissance.** Chaque mois, une maison qui n'en porte pas, et n'en a fini aucun depuis 360 jours, en voit naître un avec la chance 0,35 si l'un est possible : celui de la rancune la plus forte. Ses motifs (ambitions, rancune cause par cause, complices, occasions) sont notés à sa naissance et ne changent plus.

**Le mois d'un complot**, dans l'ordre :

1. Il **se défait** sans son meneur ou sa cible, sans la charge d'un voleur, quand un prétendant ne peut plus réclamer, quand le chef visé ou volé change, quand le meneur devient le chef ou gouverne.
2. Il **s'apaise** quand la rancune remonte au-dessus de −5, ou que le meneur pense de qui gouverne +20 ou mieux.
3. Les complices se relisent.
4. Le voleur prend 0,04 mois de recettes ordinaires, jamais sur les pièces que les gestes déposés ont engagées : du trésor à la bourse du siège, ligne `vols`, « Pièces introuvables ».
5. **Un signe**, tiré parmi les quatre de sa sorte qu'on n'a pas encore vus, avec la chance

```
signe × borne((1 + 0,15 × complices) × (1 + 0,08 × (garde − talent)) ; 0,4 ; 2,5)     × 2,5 pendant une enquête, au plus 1
```

`garde` : la diplomatie du meilleur de qui gouverne et du chancelier, hors ceux qui complotent. `talent` : la compétence du meneur pour sa sorte.

6. Au troisième signe il est **découvert**.
7. Le terme de ses mois atteint, avec une occasion, il **agit** avec la chance

```
borne(chance de la sorte + par complice + occasions du jour + 0,03 × (talent − garde) ; 0,05 ; 0,9)
```

Sans occasion, il attend 12 mois de plus puis renonce.

| issue | quand | ce qu'elle fait |
|---|---|---|
| `reussi` | le tirage passe | `voler` : rien de plus, les pièces sont parties ; `reclamer` : une contestation (« Ce qu'une succession entraîne ») ; `tuer` : la cible meurt, cause `poison`, « Empoisonné » |
| `echoue` | le tirage manque | pris : `trahison`, chronique `complot`, une preuve |
| `decouvert` | trois signes | pris, de même |
| `apaise`, `sans_occasion`, `dissous` | ci-dessus | rien, sinon l'attente avant le suivant |

**Écarter.** `ecarter_un_des_siens` `{maison, personne, comment}` : `eloigner` ou `arreter`. Une **preuve** est une affaire prise depuis moins de 720 jours, sans grâce depuis. La personne quitte le conseil et son armée, son complot se défait, elle garde `eloignement` ou `arrestation`, ses proches `proche_frappe` ; sans preuve, toute la cour garde `injustice` et le Droit perd 4 ou 10 points (rien avec une preuve). L'éloigné revient au bout de 1 800 jours, le prisonnier quand qui l'a fait arrêter ne gouverne plus ; qui meurt, quitte la maison ou en devient le chef est libre. Écarté, on n'est plus de la cour, on ne siège pas, on ne tient pas la régence, on ne conçoit pas ; au cachot, on ne se marie pas, on ne conteste pas et nul intrigant étranger ne vous soutient. Refus : sort ou maison inconnus, maison sans chef, personne qui n'est pas de la cour, qui gouverne, le chef d'un vassal, déjà écarté, ordre déjà parti, Droit à sa borne quand il n'y a pas de preuve.

**Rappeler.** `rappeler_un_des_siens` `{maison, personne}` : il revient avec `grace`, et les preuves d'avant ne valent plus rien. Refus : il n'est pas écarté de votre cour, ordre déjà parti.

**Enquêter.** `enqueter` `{maison}` : 15 points de Sceau, les signes 2,5 fois plus fréquents pendant 180 jours. Refus : une enquête court déjà, ordre déjà parti, points insuffisants. Le geste se fait qu'on complote ou non.

Les trois gestes sont des intentions appliquées au tick suivant, sans effet si elles ne tiennent plus ; HTTP ne les accepte que de `maison_du_joueur`, et ils ne comptent pas comme agir pour son pays.

**Les affaires à trancher** ont leur propre place (`World.cour.evenements`) : une maison peut en avoir une en même temps qu'une famine ou une succession (« Les événements à choix »). Au mois, s'ouvre la plus vieille affaire prise, sans réponse, dont la preuve vaut et dont le meneur est de la cour (`complot`, ou `vol`), une fois en 360 jours ; à défaut une rivalité née dans le mois entre deux personnes dont aucune ne gouverne (`querelle`), une fois en 1 440 jours. Trente jours pour répondre, puis le choix par défaut ; elle se ferme sans rien faire quand qui est en cause n'est plus de la cour. Une maison hors de la carte tranche aussitôt par le défaut. Écarter le meneur par le geste répond à son affaire.

| événement | choix | effet | par défaut |
|---|---|---|---|
| `complot` | `le_gagner` | max(60, 0,5 mois de recettes) florins à la bourse du siège (`dons`), Droit −3, `grace` ; la preuve s'efface ; qui il visait, si ce n'est pas qui gouverne, garde `raison_refusee` | |
| | `l_eloigner`, `l_arreter` | écarter avec preuve ; arrêter coûte 1 de Concorde | `l_eloigner` |
| `vol` | `lui_faire_rendre` | 0,6 de ce qu'il a pris revient de la bourse du siège, au plus ce qu'elle porte ; `raison_refusee` | |
| | `le_renvoyer` | il perd sa charge ; `charge_reprise` | `le_renvoyer` |
| | `fermer_les_yeux` | Droit −3, `grace` ; la preuve s'efface | |
| `querelle` | `raison_au_premier`, `raison_au_second` | `raison_donnee` à l'un, `raison_refusee` à l'autre | |
| | `les_laisser` | Concorde −1 | `les_laisser` |

Gagner sans en avoir les florins se refuse au dépôt ; s'ils manquent au tick, le choix par défaut s'applique.

**L'IA**, au jour du mois d'une maison suivie, hors celle du joueur, répond à l'affaire qui attend, puis fait au plus un geste. Devant un complot : un chef loyal ou éloquent gagne (s'il peut payer), un cassant, ambitieux ou vaillant arrête, les autres éloignent. Devant un vol : un craintif ou un brouillon ferme les yeux, un cassant ou un ambitieux renvoie, les autres font rendre. Devant une querelle : raison à celui dont qui gouverne pense le plus de bien, s'il y a 5 points d'écart, sinon aucun. Un chef qui néglige sa cour (cassant, ambitieux) ne fait aucun geste ; les autres enquêtent dès qu'un signe est vu, s'il leur reste 20 points de Sceau après (`un_signe_a_eclaircir`), sinon rappellent un éloigné de 1 080 jours (`il_a_assez_paye`), sinon ménagent qui gronde (« La cour »). D'un complot elle ne voit que les signes.

**Ce qui est servi**, et rien d'autre : `complot_servi.ce_qu_on_sait` est la seule lecture, et les pages, les alertes, les décisions et `/famille/cour` la suivent.

| stade | ce qu'on sait |
|---|---|
| aucun signe | rien : aucun document ne diffère d'un monde sans complot |
| un signe | qu'on complote : les textes des signes et leurs dates |
| deux signes | qui, et contre qui ; pas quoi |
| pris (`decouvert`, `echoue`) | tout : sorte, motifs, complices, chance et ses raisons, florins pris |
| empoisonnement réussi | la sorte et la victime (la cause de la mort) ; le meneur seulement si le soupçon l'avait nommé ; aucun motif |
| place réclamée par un complot réussi | le prétendant, qui se montre ; aucun motif |

Un vol réussi, un complot apaisé, défait ou resté sans jour ne se servent jamais ; le vol réussi ne se lit qu'aux comptes. `GET /famille/cour` porte `complot` (`null`, ou `{etat: "signe"|"soupcon", signes: [{texte, date}], meneur, cible, sorte, sorte_nom}`, nuls pour ce qu'on ignore), `affaires` (les connues, les dernières d'abord : `{identifiant, sorte, nom, dit, issue, issue_nom, debut, date, meneur, cible, complices, noms, motifs: {ambitions, rancune: {envers, total, raisons}, complices, occasions}, chance, raisons: [{nom, points}], signes, florins, reponse}`), `ecartes` (`{personne, nom, comment, comment_nom, depuis, jours}` ; `jours` nul pour un prisonnier), `enquete` (`{sceau, jours, facteur, refus, reste}`) et, sous `gestes`, `ecarter: [{comment, nom, droit, preuve, refus}]`. La page `famille` a « Ce qui se trame », toujours là dans un monde qui a une cour : le complot qu'on sent, les complots pris qui attendent, les écartés et « Faire enquêter » ; « Rien ne s'y dit. » sans rien. La page `personne` de quelqu'un de la cour de la maison offre « Éloigner » et « Arrêter » avec leur prix ; celle d'un écarté dit où il est et offre de le rappeler. L'alerte `complot` dure tant qu'un complot a un signe. La décision d'une affaire de cour montre qui est en cause, contre qui, ses motifs, les signes vus, les florins pris, et par réponse les jauges, les florins et les points des souvenirs qu'elle pose.

**Mesure**, familles et cours seules, vingt ans, graines 0 et 1 : 81 et 72 complots naissent dans quelque 85 maisons ; quatre sur dix réussissent, surtout des vols que nul ne saura, un cinquième sont découverts, un huitième échouent le jour venu, le reste s'apaise ou se défait. La cour d'un chef qui néglige les siens (cassant ou ambitieux) en voit 0,11 par an, une cour ménagée de 0,004 à 0,017. Le même monde joué huit ans deux fois, toutes les cours négligées puis toutes ménagées, en voit naître 33 puis 15. Dans le monde entier, IA comprise (`test_vingt_ans.py`), 67 complots finissent en vingt ans : 20 réussissent, 19 sont découverts, 4 échouent ; 0,10 par an dans une cour négligée, 0,01 dans une cour ménagée ; et le joueur tranche 3,8 fois par an, toutes causes comprises. Une maison a une affaire de cour à trancher tous les treize ans environ.

**Ce qui n'est pas simulé.** Les complices ne sont ni pris ni punis. Aucun complot ne passe d'une maison à l'autre (« Les intrigues »). Une maison n'en porte qu'un à la fois. Les enfants ne complotent pas, et une femme ne réclame pas la place.

### Le mariage

`sim/mariage.py`, gestes dans `sim/gestes_de_la_famille.py`, chiffres dans les tables `mariage` et `poids_du_mariage` de `data/famille.toml`. **Niveau 2**, sauf les mariages de 1400 (niveau 1). Le mariage est une intention entre deux maisons, avec sa dot.

**Qui part.** L'épouse rejoint la maison de l'époux. Quand elle est le chef de la sienne, c'est lui qui vient : il ne doit être ni chef, ni premier héritier, ni déjà marié. Un chef ne quitte jamais sa maison, et deux personnes d'une même maison ne se marient pas. Qui part laisse sa charge au conseil, ses élèves et son tuteur ; ses enfants d'avant restent, `nee` ne change pas.

**La demande** (`Famille.demandes`, `DemandeDeMariage(identifiant, de, a, personne, parti, dot, tick, etat, reponse)`, comptées par `Famille.demandes_deposees`). `personne` vit chez `de`, `parti` chez `a`. `etat` : `en_attente`, `acceptee`, `refusee`, `sans_reponse` (au bout de `jours_pour_repondre`, 30), `caduque` (une des deux personnes meurt ou se marie, ou les conditions ne tiennent plus quand le geste s'applique : rien d'autre ne s'écrit). `reponse` : `{tick, total, raisons}`. `mariage.avancer`, joué chaque jour par `famille_vie.avancer`, éteint les demandes et retire celles déposées depuis `demandes_gardees_jours` (360).

**La dot** est toujours donnée par la maison de l'épouse à celle de l'époux : `null`, ou un seul de `{"florins": n}` (ligne `dots` des comptes, voyage comme un cadeau), `{"grain_kg": n}` (un convoi, comme la rançon d'une paix, `paix.envoyer_le_grain`) ou `{"cell": cid}` (les lieux que la maison détache de la cellule, « Les terres qu'une maison détache », passent à l'époux avec leurs routes, `guerre.transmettre` ; dans la cellule de son siège, le seul village le moins peuplé, à égalité le plus petit rang). Une terre se refuse si la maison de l'épouse n'a rien à y détacher (« la terre du siège ne se donne pas » quand il n'y reste aucun village), si elle est assiégée ou tenue en gage, ou si elle ne touche rien de ce que tient le pays de l'époux ; le grain et la terre, si l'époux siège hors de la carte. `/famille` dit, sous la `dot` en terre d'une demande, les `rangs` et les noms des lieux, comme la décision, et le devis les porte sous `terres: [{cell_id, rangs, nom}]`. **La dot de coutume** (`mariage.dot_de_coutume`) : `dot_annees` × les recettes ordinaires d'un an (le mois clos ; la prévision avant le premier), au plus `dot_part_du_tresor` du trésor libre, arrondie vers le bas à deux chiffres ; rien quand il n'y a rien à donner. Sa valeur en florins : les pièces ; le grain à son prix au siège de qui le donne ; la terre à son revenu annuel × les années du prix ordinaire (« Le marché des terres »).

**Les deux gestes.** `proposer_un_mariage` `{maison, personne, parti, dot}` et `repondre_a_un_mariage` `{maison, demande, accepte}`, appliqués au tick suivant ; HTTP ne les accepte que de `maison_du_joueur`. Refus en clair : maison inconnue ou sans chef ; personne pas de la maison, morte, déjà mariée, trop jeune ; parti inconnu, mort, marié, trop jeune, de la même maison, d'une maison que rien ne suit, du même sexe, trop proche, d'une autre foi ; deux institutions ; les deux pays en guerre ; une demande qui attend pour l'une des deux personnes ; dot mal formée, nulle, négative, au-dessus des florins ou du grain libres de la maison de l'épouse. Pour répondre : demande disparue, adressée à un autre, close, déjà répondue ; un oui exige que tout tienne encore. Les florins et le grain d'une dot sont engagés jusqu'au tick quand la maison qui dépose est celle qui paie (`pieces_libres`, `grain_libre`).

**Ce que pèse une demande** (`mariage.peser`), pour la maison `a`, qui accepte à zéro ou plus :

| raison | points |
|---|---|
| `engagement` | −10 |
| `opinion` | 0,3 par point d'opinion du pays de `a` sur celui de `de` ; rien au sein d'un pays |
| `rang` | 25 × l'écart des hommes, ceux de `de` comptés contre ceux de `a` |
| `epoux_chef`, `epoux_heritier` | 20 si `personne` est le chef de `de`, 12 si elle en est le premier héritier |
| `age` | −1,5 par année d'écart au-delà de 10 |
| `dot_recue`, `dot_donnee` | 12 ou −8 × la dot en dots de coutume de qui la donne, jusqu'à 3 (3 quand il n'a rien à donner d'ordinaire) |
| `sans_dot` | −10 quand l'épouse vient chez `a` les mains vides |

**Les petits partis.** Une maison qui n'est pas une institution trouve, en plus des princes, au plus `petits_partis` (3) chez ses vassaux directs `plausible`, ou chez les autres vassaux de son suzerain quand elle n'en a pas, de sa foi : le fils ou la fille d'un petit seigneur, d'identifiant `petit:<maison>`, de 15 à 25 ans, nommé « <prénom>, fille (fils) du seigneur de … » d'après son père, déduit de la graine de la famille et de l'année : le même toute l'année. Ni dot ni demande : au tick qui suit le geste, la personne naît au monde (`personne-<maison>-a<année>-<sexe>`, `origine = "jeu"`, `nee` la maison du petit seigneur, talents et traits d'un adulte) et le mariage se fait ; la même ne se donne pas deux fois dans l'année. La règle de qui part vaut : une fille va chez lui, un garçon reçoit sa femme.

**Ce qui se sert en plus.** `/famille` porte `demandes`, celles qui attendent, reçues ou envoyées : `{identifiant, recue, de, de_nom, a, a_nom, personne, parti, dot: null | {… , donnee_par, dit}, date, jours}`. `GET /famille/devis?maison=M&personne=P&parti=Q[&florins=n|&grain_kg=n|&cell=c]` pèse exactement la proposition composée : `{maison, personne, parti, tick, date, refus, donnee_par, dot, accepterait, total, raisons, terres: [{cell_id, nom}], florins_au_plus, grain_kg_au_plus}` ; `terres` : celles que la maison de l'épouse pourrait donner. La décision `mariage:<id>` (`sim/famille_pages.py`) montre qui demande qui, l'époux proposé, qui part, la dot et l'opinion, et annonce ce que le oui change ; sans réponse, rien ne se fait.

**L'IA** (`sim/famille_ia.py`). Dès le lendemain, avant même la fenêtre des flux pleine, chaque maison de l'IA répond aux demandes qu'on lui fait, par `peser`. Au jour du mois d'une maison suivie, elle répond d'abord à sa succession contestée : une terre si elle peut détacher au moins `ia_terres` (3) lieux et que le choix n'est pas refusé, sinon le silence si son trésor libre vaut `ia_tresor` (2) fois le prix, sinon l'exil. Elle fait ensuite un seul geste : quitter le partage pour la loi des mâles quand son Droit atteint `ia_droit` (55), que sa Plume paie la loi une fois ôté ce que son pays dépense le même jour, et que deux fils majeurs du chef se partageraient ses terres ; à défaut le conseil et le mariage. Sans demande à elle en attente, elle marie l'un des siens, le premier qui trouve : ceux à qui elle a promis un mariage (« La cour »), de la plus vieille promesse à la plus neuve, le chef sans conjoint (un homme de moins de 65 ans, une femme en âge d'avoir des enfants), son premier héritier majeur, ses filles et sœurs de 14 ans et plus, puis les hommes des `heritiers_a_marier` (3) premiers rangs. Parmi les partis, triés par l'âge et le rang, elle n'en pèse que `partis_peses_au_plus` (8), avec la dot de coutume de la maison de l'épouse, et propose à celui qui accepterait et pèse le plus vu de chez elle. Elle donne des florins ; quand elle est la maison de l'épouse, n'en a pas à donner, que l'autre refuse sans dot et qu'elle peut détacher au moins `ia_terres` lieux, elle offre la terre la moins peuplée qui obtient le oui. Sans aucun, passé `age_du_petit_parti` (22 ans) et avant la limite d'âge du chef, un petit parti. Devant le joueur, jamais deux demandes en attente, ni deux déposées en moins de `jours_entre_demandes` (360). Une charge vide au conseil passe avant le mariage ; sans mariage à proposer, elle confie un enfant (« Confier un enfant »), et à défaut remplace un conseiller (« Les décisions et les gestes de l'IA »). Mesure, familles seules, graine 0, vingt ans : 152 mariages dont 40 petits partis, les vivants des maisons suivies passent de 333 à 476.

**Le service** lit sous le verrou du tick, sans rien écrire ; une personne est `{id, nom, maison, maison_nom, sexe, vivante, age, naissance: {valeur, precision, date}, mort: null | {date, cause, cause_nom}, pere, mere, conjoints, enfants, traits: [{id, nom, dit}], competences, sante: {etat, nom, dit, depuis_jours}, charge: null | {id, nom}, tuteur, enceinte, origine, source: null | {url, fait}}`. `valeur` est le texte de la source, nul sans elle ; une date est `{annee, jour_de_l_annee}`. Aucune mort à venir n'est servie ; une mort non datée sert `date` et `age` nuls.

- `GET /famille?maison=M` : `{maison, nom, tick, date, suivie, chef, regent, loi: {id, nom, dit}, heritiers: [{personne, titre, titre_nom}], conseil: [{place, nom, dit, reserve, reserve_nom, domaine, personne, depuis, par_mois, reprise_dans_jours, candidats}], competences, personnes, regne, chronique, tuteurs, demandes, absents, succession, lois, contestation, apanage}`. `succession` : ce que donnerait la mort du chef aujourd'hui, `{heritier, titre, titre_nom, droit, terres: [{personne, maison, cell_id, rangs, nom, habitants, pourquoi}], contestation: null | {personne, chance}}` (`heritier` nul : un inconnu ; `pourquoi` : `partage` ou `heritage` ; la contestation est la plus probable), `null` sans chef. `lois` : `[{id, nom, dit, cout: {plume}, droit, refus}]`, vide pour une institution. `contestation` : `null | {personne, depuis}`. `apanage` : `null | {tronc, tronc_nom}`. `personnes` : les vivants de la maison, leurs parents, leurs conjoints, leurs enfants et le chef d'avant, chacun une fois, triés par identifiant. Le conseil a ses trois charges : `personne` et `depuis` (date) nuls quand elle est vide, `par_mois` ce qu'elle rapporte aujourd'hui, `reprise_dans_jours` (0 quand elle peut changer) `gages` ce que son titulaire coûte par mois, et `candidats: [{personne: <la personne entière>, par_mois, gages, refus}]`, les `candidats_au_plus` (8) meilleurs dans son domaine parmi ceux que le geste accepterait, aucun tant qu'elle ne peut pas changer. `personnes` porte aussi les chefs de vassaux qui siègent. `regne` : `{depuis, titre, titre_nom, avant}`, `depuis` nul et titre `fondateur` pour un chef de 1400, `null` sans chef. `chronique` : les vingt derniers faits de la maison, du plus récent au plus ancien, chacun avec `date` et `dit`, une phrase sans identifiant. `tuteurs` : `[{personne, eleves, refus: null}]`, au plus huit parmi ceux que l'intention accepterait, les plus compétents d'abord.
- `GET /famille/partis?maison=M&personne=P` : `{maison, personne, tick, date, refus, partis: [{personne, dot, accepterait, total, raisons, refus}]}`. `dot` : la dot de coutume, `{donnee_par, florins}` (`florins` nul quand il n'y a rien à donner), nulle pour un petit parti ; `refus` : celui que la proposition recevrait. Les petits partis viennent à la fin, leur `maison_nom` celui du petit seigneur.
- `GET /famille/personne?id=P` : la personne, avec `tick` et `date`.

Un paramètre absent ou vide est refusé par 400, une maison ou une personne inconnue par 404. `/maison` sert le chef de la table de 1400 ; un chef qu'elle ne porte pas se lit dans la famille, sans source ; le nom servi est toujours celui que la personne porte aujourd'hui (son nom de règne).

## Le grenier d'une maison

Chaque fiche du registre, institutions et maison du joueur comprises, a un
panier dans `World.greniers` : identifiant de maison → marchandise → kilogrammes.
Il est vide au chargement, distinct de tous les autres paniers, et `{}` pour
un `World(...)` sans registre. L'emplacement reste le siège déjà déclaré
(`cell_id`, `rang`) ; un siège hors carte n'invente pas de lieu. Les fiches
gardent leurs huit champs.

Après la validation du numéro de tick et avant l'extraction,
`_appliquer_pertes_greniers` lit ces paniers sans consulter `World.maisons`,
les tables ni les vues. Les habitants n'y mangent pas. Production,
commerce et répartition ne les remplissent ni ne les déplacent. Un panier vide
reste vide, une nourriture à zéro reste à zéro, une marchandise absente n'est
pas ajoutée, et les autres marchandises gardent leur poids.

`PERTE_GRENIER_PAR_AN` vaut 0,25. La part d'un tick est
`p = PERTE_GRENIER_PAR_AN × TICK_DURATION_DAYS / CALENDAR_DAYS_PER_YEAR`.
Sur le stock alimentaire courant `S`, le maillon retire `S × p` une fois.
Après `n` ticks sans apport, le reste est `S × (1 − p)ⁿ`. Aucun retrait annuel
ne s'ajoute. Chaque kilogramme retiré s'ajoute à `World.pertes_kg`, sans
arrondi, et ne devient ni dette ni nourriture ailleurs.

`to_dict()` ajoute `greniers` seulement pour les paniers non vides, triés par
identifiant, en copies indépendantes, et `pertes_kg` seulement si le cumul
n'est pas nul. Greniers vides et cumul nul laissent les octets antérieurs.

**Niveau 2**, plausible, jamais sourcé : le taux de perte par rongeurs et
moisissure. **Niveau 3**, pas simulé : la capacité du grenier et la
dégradation des marchandises autres que la nourriture.

Chantiers débite aussi ce grenier après ses pertes : le maître actuel du bourg paie les journées en grain, versé dans le panier du bourg (voir « Le chantier et ses bras »).

**L'ouvrir.** `ouvrir_grenier` retire la quantité choisie à l'étape Intentions,
avant la perte des greniers. Les lieux tenus viennent de l'index des routes,
sans relire le registre ni leur maître. `sim.lieux.partager` répartit les kilos
par dette alimentaire, sinon par habitants lorsque toutes les dettes sont nulles.
Chaque part non nulle prend la même route vers son lieu. Niveau 2, plausible,
jamais sourcé : la règle de répartition ; aucune constante nouvelle.

## Le prélèvement

Au chargement, une fois les maîtres attribués et les fiches plausibles
rangées, `World.routes_des_lieux` donne pour chaque lieu tenu la route
jusqu'au grenier de son maître : le couple (`cell_id`, `rang`) mène à
`Route(maitre, siege, jours)`. `maitre` est l'identifiant de la maison,
`siege` le couple (`cell_id`, `rang`) de cette maison, `jours` un entier
au moins égal à 1. Un lieu sans maître n'entre pas dans la table. Un maître
absent de `World.maisons`, ou dont le siège est hors carte (`cell_id` is
None), lève `RouteInvalide` en nommant le couple du lieu. Un `World(...)`
d'épreuve porte `{}`. La table n'entre pas dans `to_dict` : les octets du
monde au chargement ne changent pas. Le moteur ne la recalcule pas ;
`sim/prelevement.py` lit son index par cellule et `OuvrirGrenier` ses entrées pendant le tick.

`jours = max(1, ceil(distance / VITESSE_CONVOI_KM_PAR_JOUR))`.
`VITESSE_CONVOI_KM_PAR_JOUR` est la vitesse d'un char à bœufs chargé sur
chemin de terre, niveau 2, plausible, jamais sourcé. Le lieu qui est le
siège de son maître est à 1 jour. Dans la même cellule, la distance est
celle des places ; le relief n'y freine pas, niveau 3, non simulé. Entre
deux cellules, une recherche par cellule de siège suit le plus court chemin
sur les arêtes terrestres de `World.adjacency` (les deux bouts dans
`World.cells` ; une arête vers le nœud de mer ne se prend jamais). La
longueur d'une arête est la distance des centroïdes divisée par le plus
petit des deux facteurs de `facteurs_transport_par_relief()`. Un relief
inconnu ou un centroïde absent sur une arête empruntée est une erreur qui
nomme la cellule, jamais un repli. Sans chemin terrestre,
`jours = JOURS_DE_MER` : une traversée, chargement et attente du vent
compris, niveau 2.

Temps mesuré du chargement sur srv1914711 (AMD EPYC 9354P) :
`places_du_monde` 0,35 s, la table 0,011 s, `World.charger` 1,93 s.

Après Production et avant Commerce, l'étape Prélèvement relit `World.parts`
(la coutume `PART_COUTUMIERE` vaut 0,05, niveau 2). Elle entame
chaque groupe en route de `PERTE_CONVOI_PAR_JOUR` (0,01, niveau 2), cumule
les kilos mangés par les charretiers et bêtes dans `mange_convois_kg`, puis
verse les arrivées du tick dans le grenier. Elle retire enfin la part de la
récolte fraîche de chaque lieu tenu, et la même somme de sa cellule, jamais
une part du stock ancien. La production recueille les récoltes par surface,
sans second calcul. Maître et jours viennent de la table, sans lire le
registre ni le maître du lieu ; la part se relit une fois par maison et tick.
Une part ou récolte nulle n'écrit rien, un monde sans routes ne prélève rien.

Les secours vivent dans `World.secours` : arrivée → charges par lieu
(`cell_id`, `rang`), vide au chargement et en épreuve. Un secours part au début
du tick `t`, avant Production. À Prélèvement, avant les arrivées, chaque charge
garde `1 − PERTE_CONVOI_PAR_JOUR` ; le mangé rejoint `mange_convois_kg`.
Il arrive au tick `t + jours − 1`, après exactement `jours` pertes, pour
`part × (1 − PERTE_CONVOI_PAR_JOUR)^jours`. Un lieu à un jour le mange dès le
tick de l'ouverture. L'arrivée ajoute la nourriture au lieu et à sa cellule,
par `lire/ecrire_stock_marchandise`, puis commerce et consommation la traitent
comme le reste du panier. Le grain suit le lieu même si son maître change.
Sans secours, aucun parcours supplémentaire. `to_dict()` publie seulement
les secours non vides : liste `[cell_id, rang, arrivee, kg]` triée, kilos courants
sans arrondi ; sans geste, les octets et les empreintes restent identiques.

**La part coutumière.** `PART_COUTUMIERE = 0,05` se juge sur le monde livré,
graine 0 : toutes les maisons prennent la même part `p`, par
`monde.parts = dict.fromkeys(monde.parts, p)`, et le monde joue 365 ticks numérotés
de 0 à 364 avec `random.Random(0)`, sans rien couper. La règle : après cette année,
les lieux ont au moins autant de jours de réserve qu'au départ. Les jours de réserve sont la nourriture
de tous les lieux divisée par la ration journalière de tous leurs habitants ;
d'un 1er janvier au suivant, la même saison se compare à elle-même. La coutume laisse
donc les villages plus à l'aise qu'elle ne les a trouvés, de plus d'une semaine de grain ;
le double, 0,10, entame leur réserve d'à peu près autant et la règle le refuse.
Plus la part est lourde, moins il reste de grain aux champs. La règle ne dit pas que
0,05 est la plus haute part tenable : la réserve cesse de grossir vers 0,07.
La première année ne départage pas les parts par leurs morts, parce que la soudure
nourrit tout le monde : la coutume y coûte moins d'un habitant sur cent.
`test_prelevement.py::test_la_part_coutumiere_ne_vide_pas_les_villages`, joué la nuit,
le prouve, et `test_la_part_coutumiere_tient_a_un_millieme_d_habitants` rejoue la règle et son refus
avec un millième d'habitants de plus ou de moins. Règle de niveau 2, plausible, jamais
sourcée : aucune part historique d'un seigneur de 1400 n'est mesurée.

`World.convois` regroupe les charges par tick d'arrivée, avec une liste dense
par maison et un facteur commun de perte : aucune allocation par lieu.
Un départ au tick t arrive à t + jours après exactement jours pertes :
le grenier reçoit `prélevé × (1 − PERTE_CONVOI_PAR_JOUR)^jours`.
La perte du grenier ne commence qu'au tick suivant son arrivée.
`to_dict()` publie seulement les charges en route, triées par arrivée puis
maison, et le cumul mangé non nul ; à part nulle, les octets restent ceux
d'avant. Minerai, objets, capacité et pillage des convois : niveau 3, non simulés.

**Le dû au suzerain.** `PART_DUE_AU_SUZERAIN = 0,10`, niveau 2,
plausible, jamais sourcé : la coutume fait repartir un dixième de chaque
arrivage de prélèvement vers le grenier du suzerain. Le vassal garde
l'entrée moins ce dû. Le dû part le même tick, dans `World.convois`, et
subit exactement `jours` pertes de `PERTE_CONVOI_PAR_JOUR`, ajoutées à
`mange_convois_kg`. Le suzerain lui-même vassal paie à son tour sa part.
`to_dict()` montre cette charge sous le nom du suzerain destinataire.
Les secours, les achats et les greniers remplis à la main ne paient pas de dû.
Le dû en pièces suit sa propre règle (« La monnaie et le trésor »). L'hommage en
hommes et en service : niveau 3, pas simulé.

`World.dus_des_vassaux` est calculée une fois, juste après les routes des
lieux, avec les mêmes places et le même calcul des jours : distance des
places dans une cellule, sinon plus court chemin terrestre depuis le siège
du suzerain, ou `JOURS_DE_MER` sans chemin, au moins un jour.
`routes` associe chaque vassal routé au suzerain et aux jours ; `retenus`
porte la raison `hors_carte` du suzerain hors carte : ce dû reste chez le
vassal, et `par_mer` nomme ce suzerain, que les pièces, elles, atteignent par la mer. `par_indice`, alignée sur les noms des routes des lieux, donne
l'indice du suzerain et les jours, ou `None`. Un suzerain inconnu, ou sur
carte mais absent des noms, lève `RouteInvalide` en nommant le vassal.
Un `World(...)` d'épreuve porte une table vide ; cette table reste hors de
`to_dict()`. Le prélèvement ne consulte que `par_indice` et la constante,
jamais le registre. Le dû passe entre greniers : lieux, cellules et
calibration restent identiques.

Temps de l'étape mesuré sur srv1914711 (AMD EPYC 9354P), graine 0,
20 ticks après 5 de chauffe, sans autre test en parallèle : médiane 4,79 ms,
moyenne 4,95 ms (avant correction des accès aux paniers : 3,71 ms et 3,96 ms ;
prototype : 3,3 ms).
Les quatre tests de budget (`BUDGET_TICK_MS`) chronomètrent le tick par
`chronometrer_les_jours` (`sim/tests/mesure_du_tick.py`), sur un monde chargé
par `World.charger(0)`, jamais une copie, figé hors du ramasse-miettes comme
`main()` le fait au lancement du service (`regler_le_ramasse_miettes`) : 5
jours de rodage, 20 chronométrés, puis le réglage est défait. Médiane du tick
du test du flux sur srv1914711 : 89 à 91 ms, sous 100 ms.
Deux autres mesurent le jour entier du service, IA et publication comprises, et le
rapportent à la vitesse du PC par le jour nu joué à côté (`rapport_au_pc`) : l'un
avec une bataille de mille contre mille chaque jour, 77 à 86 ms ; l'autre avec un
assaut de Chambéry par 5 000 hommes, 81 à 87 ms, dont une trentaine pour l'assaut,
le sac et le changement de maître.
Les départs ajoutent leur total une seule fois
par groupe. La production et le prélèvement lisent et écrivent les paniers
par les fonctions de `model.py` ;
le commerce réutilise les besoins du snapshot et ne parcourt pas
les arêtes pour une marchandise sans consommation, donc sans besoin ni flux.

## Les flux sur trente jours

Le monde garde une mémoire d'observation : aucune règle du tick ne la lit ;
seule la décision de part de l'IA, hors du tick, relit départs, arrivées et
lieux affamés, comme le joueur relit `/maison`. La
fenêtre `FENETRE_FLUX_TICKS` vaut trente jours, à un jour par tick ; elle
est relue à chaque appel. `World.flux` part vide au chargement, reste hors
de `to_dict` et ne se sauvegarde pas. Le registre n'ajoute aucune étape au tick.

Chaque jour porte cinq vecteurs par maison, alignés sur les noms de la table
des routes : le prélevé des lieux, le reçu au grenier après dû, le dû envoyé
au suzerain, le mangé en route (convois et secours), et le rendu : le grain
sorti du grenier quand la maison l'ouvre ou verse la rançon d'une paix. `en_route`
garde la charge courante vers chaque grenier : elle perd la consommation des
charretiers et les arrivées, reçoit les récoltes, le dû réexpédié et les
rançons. Le dû reçu par le suzerain est une arrivée
ordinaire, soumise à son propre dû s'il en a un. Les droits d'une ville
(« Les métiers ») entrent au grenier le jour même, sans voyager ni payer de dû :
`noter_droits` les compte ce jour-là au prélevé et au reçu de la maison, et le
prélevé du bourg les porte aussi.

`JourDeFlux.salaires` cumule par identifiant de maison le même montant qu'au débit
effectif de Chantiers, une seule fois, pour le maître actuel du bourg, même sans
registre des maisons ni route. Un changement de maître ne réattribue pas le passé ;
le tarif n'est jamais relu pour publier. Cette observation partage la même fenêtre.

Le jour garde les références des parts et récoltes lues par le prélèvement,
fraîches à chaque tick. Le prélevé d'un lieu se relit avec le même produit
part × récolte ; on n'alloue aucun tableau supplémentaire par lieu. Les
départs de famine et de mieux-vivre sont comptés en personnes brutes par
`(cell_id, rang)`, y compris à l'intérieur d'une cellule. Un lieu peut envoyer
et recevoir le même jour : les deux mouvements restent visibles. Les cellules
sans lieux, les naissances et les morts ne sont pas comptés ; le commerce
terrestre l'est, par voisine, comme le dit « Le relevé par voisine » de
« Le commerce entre cellules » (`commerce_par_voisine`).
`JourDeFlux.affames` garde les `(cell_id, rang)` dont la population et
`duree_faim_ticks` sont positives une fois la cellule passée par la
consommation, la faim, la mortalité et la natalité, et seulement si la
pénurie du tick est positive. `noter_affames` fait comme `noter_personnes` :
un appel vide ne crée aucun jour, un monde sans registre ne note rien.
`affames` reste hors de `to_dict`.

`flux_de_maison` et `flux_de_lieu` filtrent les jours de tick supérieur ou
égal à `ticks_ecoules − FENETRE_FLUX_TICKS`. Ainsi, après trente ticks, le
jour 0 compte encore ; après trente et un, il ne compte plus. À la création
d'un jour, les jours antérieurs à `ticks_ecoules + 1 − FENETRE_FLUX_TICKS`
sont retirés. Une maison connue sans route rend cinq zéros mesurés ; une
maison ou un lieu inconnu est refusé. Les lecteurs servent les preuves et
le service ; `flux_des_lieux` sert `/lieu` et la photographie par une vue lue
une fois sur le monde, dans le même ordre des jours que `flux_de_lieu`. La vue
copie les jours de la fenêtre à sa construction et ne suit plus le monde ; les
trente jours d'une cellule ne se somment qu'à sa première lecture. Aucun module
de règles ne les appelle.

Le prélèvement accumule les kilos dans une liste locale, sans garde ni
écriture `array` par lieu ; les vecteurs sont convertis une fois par appel.
Les fonctions d'accès au stock sont gardées en variables locales. Les
références des récoltes et des parts restent celles lues par le prélèvement.

Médianes sur srv1914711, graine 0, cinq ticks de chauffe puis ticks 5 à 24,
monde réel chargé puis copié :

| Comparaison | Tick | Prélèvement |
|---|---:|---:|
| Avant le registre, première comparaison en mémoire | 107,68 ms | 7,04 ms |
| Registre initial, même comparaison | 119,96 ms | 10,13 ms |
| Avant le registre, nouvelle comparaison en processus séparés | 110,21 ms | 7,42 ms |
| Registre avec variables locales et sans garde par lieu, même séance | 114,35 ms | 9,51 ms |

Chaque processus de la seconde comparaison importe ses propres fichiers,
puis joue seul les mêmes vingt ticks mesurés ; leurs `to_dict()` finaux
ont la même empreinte. Les médianes varient entre les passages.

## La monnaie et le trésor

`sim/monnaie.py` et `data/monnaie.toml`. **Niveau 2** en entier : plausible,
jamais sourcé, hors l'emplacement des mines (niveau 1, les gisements de la carte).
L'unité est le **florin** ; une monnaie d'argent se compte à sa valeur en florins.

**Une pièce est à un seul endroit** : la bourse des gens d'un lieu
(`World.monnaie.bourses`, `cell_id` → une bourse par rang), le trésor d'une maison
(`tresors`), ou un coffre en route vers un trésor (`en_route`, tick d'arrivée →
(maison, ligne) → pièces). Ce n'est pas une marchandise : elle n'entre dans aucun
panier et aucun convoi de grain ne la porte. À tout instant :

```
bourses + trésors + coffres en route = depart + frappe − perdu − en_orient
```

`depart` est ce que le monde portait le premier jour ; `frappe`, ce que les mines ont
donné depuis ; `perdu`, l'usure ; `en_orient`, ce que les marchands de l'Orient ont emporté de plus qu'ils n'ont
laissé (« Les marchandises »). `test_monnaie.py` le vérifie chaque jour de deux mois
joués avec l'IA, et vérifie que le trésor de chaque maison bouge exactement de la somme
de ses lignes. Un monde construit à la main (`World(…)`) porte `monnaie = None` : rien
ne s'y paie, rien ne s'y refuse faute de pièces.

**Le premier jour** (`installer`, sans aléa) : chaque villageois porte 0,75 florin, un
habitant d'un bourg trois fois plus. Un dixième de la bourse d'un lieu est au trésor de
son maître, un vingtième à celui de chaque suzerain au-dessus de lui. Le monde porte
alors 57,5 millions de florins, dont 7,9 dans les trésors.

**Les comptes du mois** (`au_mois`, appelé par `jauges.avant_le_tick`, hors du tick) se
font dans cet ordre, une seule fois par tick (`compte_le`), même quand un jour se rejoue
après une erreur :

1. **La frappe.** Le minerai d'argent et d'or des paniers devient des pièces : `kg ×
   teneur × 1000 / grammes par florin`. Un cinquième part au trésor du maître du bourg
   (ligne « Mines »), le reste paie les gens du bourg.
2. **L'usure et la circulation.** Deux pour cent des bourses se perdent par an. Puis les
   pièces vont où elles manquent : entre deux provinces voisines par la terre, `0,02 ×
   (le plus petit des deux poids) × (l'écart de ce que chacun y porte)` ; dans une
   province, un cinquième de l'écart entre ses lieux s'efface. Le poids d'un lieu est
   ses habitants, triplés au bourg. Entre deux maisons, rien ne circule tout seul.
3. **L'impôt.** Chaque lieu tenu donne à son maître la part de sa bourse que dit le
   niveau choisi, multipliée par la grandeur `impot` des modificateurs ; elle voyage aux
   jours de la route du lieu (`routes_des_lieux`). Un bourg assiégé ne donne rien.
4. **L'hôtel du prince.** Chaque maison dépense une part de ses recettes ordinaires du
   dernier mois fini et une part de son trésor, au lieu où elle siège ; Venise et la
   Horde d'Or, qui siègent hors de la carte, au plus peuplé des sièges de leurs vassaux. Passent
   avant elle les banquiers, l'intérêt de chaque prêt puis ceux qui viennent à terme (« La dette »), et les
   **gages du conseil** (« Le conseil »), payés au même endroit.
5. **La solde.** Deux florins par homme et par mois, que les lois du pays peuvent changer (« Les lois »), dépensés au
   lieu où l'armée se tient ; devant une place, aux champs. D'une armée que le trésor ne paie qu'en partie,
   le quart des hommes impayés rentre chez lui (`guerre.deserter`), sauf pendant une
   bataille ouverte.
6. **Les foires** : ce que chacune coûte au mois ; celle que le trésor ne paie pas ferme (« Le négoce »).

Ce que des gestes déposés prendront au trésor (`intentions.pieces_engagees`) leur est
gardé : ni la cour ni la solde n'y touchent.

**Le jour** (`avancer`, après le prélèvement). Les coffres du jour entrent au trésor.
D'une recette ordinaire (impôt, péages, vassaux, mines), un vassal fait aussitôt repartir le
quart vers son suzerain, aux jours de `dus_des_vassaux`, ou par la mer (`JOURS_DE_MER`)
quand il siège hors de la carte ; le suzerain, vassal à son tour, fait de même. Le butin
n'est pas ordinaire : il ne se partage pas.

**Un cadeau** (« L'opinion et les alliances ») quitte le trésor de qui l'envoie (ligne
« Cadeaux ») et voyage jusqu'au siège de qui le reçoit (`convois.jours_entre_sieges`). Il
n'est pas ordinaire non plus.

**Les dots** des mariages (« La famille ») vont d'un trésor à l'autre de la même façon, sur leur ligne (`dots`, « Dots »). **Les dons** d'un prince aux gens de sa cour (« La cour ») vont de son trésor à la bourse de son siège, sur la ligne `dons`, « Dons aux siens » ; gagner celui qu'on a pris s'y paie aussi. **Ce qu'un voleur prend** va du trésor à la bourse du siège, et ce qu'il rend en revient, sur la ligne `vols`, « Pièces introuvables » (« Les complots »).

**Ce qu'un prince paie ou reçoit en répondant à ses gens** (« Les requêtes ») passe de son trésor à une bourse ou à un
autre trésor, ou l'inverse, sur la ligne `requetes`.

**Les intrigues** paient leurs gens chaque mois sur la ligne `intrigues` (« Les intrigues ») : à la bourse du bourg où siège leur
cible, ou au trésor du vassal qu'elles soutiennent. Une réparation va du trésor de l'auteur à celui de la victime, sur la même ligne.
**Un titre ou une pénitence** (« L'Empire et l'Église ») se paie sur la ligne `honneurs` : au trésor du prince qui l'accorde, ou à la
bourse de la ville où siège le pape.
**Le silence d'un prétendant** (« La famille ») quitte le trésor pour la bourse du bourg du siège, sur la ligne `succession`, « Prétendants » : rien ne se perd.

**Une place prise** se pille : un quart de la bourse du bourg et, si le vaincu y siège,
la moitié de son trésor partent chez le vainqueur.

**Les choix d'une maison**, par `recevoir_intention`, du joueur ou de l'IA :

| geste | choix | ce qu'il change |
|---|---|---|
| `fixer_impot` (`maison`, `niveau`) | franchises, léger, coutumier, lourd, écrasant : 0 à 4 % des bourses par mois | les départs du pays (−10 % à +25 %, source `impot:<maison>`) et la Concorde (+0,05 à −0,12 par mois) |
| `tenir_la_cour` (`maison`, `train`) | modeste, tenue, fastueuse | la dépense du mois et le Renom (−0,5, 0 ou +1 par mois) |

Le dernier choix déposé remplace le précédent ; il vaut dès les prochains comptes.

**L'IA**, le jour de sa part, compte en mois de ses dépenses (cour et soldes) et dépose
au plus un choix d'impôt et un de cour : sous deux mois (`comptes_a_court`), un impôt
lourd, écrasant si elle a une armée, et une cour modeste, sans alourdir l'impôt d'un pays
dont la Concorde est à −1 ou plus bas ; revenue à six mois de réserve
(`comptes_en_ordre`), la coutume, ou un impôt léger si sa Concorde est sous son neutre ;
au-delà de vingt-quatre mois (`comptes_abondants`), une cour fastueuse. Elle ne bâtit
qu'avec ce qui dépasse sa réserve, et ne lève que les hommes que son trésor paie six
mois.

**Mesuré** sur le monde livré, avec l'IA, un an, graine 0 : les mines frappent 1,35 million de
florins, l'usure en prend 0,94, l'Orient en garde 0,10, et l'écart des pièces à leur compte reste sous
un dix-millionième de florin ; les trésors passent de 7,9 à 11,6 millions ; la France, la Bohême et les
Mamelouks sont les plus riches. La Savoie ouvre avec 15 500 florins et gagne environ 1 000 florins par
mois ; mille hommes sous les armes lui en coûtent 2 000.

`GET /tresor?maison=` sert le trésor, ce que des gestes déposés en laissent (`libres`),
ce qui est en route, le mois en cours et le dernier fini ligne par ligne, le mois à venir
si rien ne change (`prevu`, `solde_prevu`), et ce que chaque niveau d'impôt et chaque
train de cour y changeraient. `prevu` compte les bourses d'aujourd'hui : la circulation
du mois l'en écarte de quelques pour cent.

**Niveau 3**, pas simulé : les ateliers monétaires et leur seigneuriage ordinaire, le cours des
monnaies, les changeurs ; l'attaque d'un coffre en route ; les pièces qu'emporte un
partant.

## Les marchandises

`sim/biens.py` et `data/biens.toml`. **Niveau 1** pour l'ordre de grandeur des prix de 1400 ; **niveau 2** pour les
besoins, les réserves et ce qui se gâte, plausibles, jamais sourcés. Une lecture commune à l'écran et à l'IA est dans
`sim/marchandises.py`.

**Vingt biens** : le grain, qui se compte au jour dans les paniers et a son prix à part (« Le prix du grain »), et
dix-neuf autres, qui se comptent au mois. À manger, le vin, la viande, le fromage, le poisson salé, l'huile et le sel ;
les matières, le bois, la laine, le lin et le chanvre, les peaux, le fer, le cuivre et l'étain, l'alun et les teintures ;
les ouvrages, le drap, la toile, le cuir, les outils et les armes ; le luxe, les soieries et les épices.

**Le marché d'une province** (`Etal`) garde, pour chaque bien, ce qu'elle en a (`magasins`), la réserve qu'elle en tient
d'ordinaire, ce qu'elle en envoie par mois, son prix, et celui dont ses gens ont l'habitude.

```
prix = prix d'ordinaire × abondance des pièces × racine(réserve / magasins)
```

Une province qui a sa réserve vend au prix d'ordinaire ; quatre fois moins la renchérit deux fois ; jamais sous le quart
ni au-delà de quatre fois. L'**abondance** est la racine de ce que chacun porte de pièces, contre 0,88 florin, entre la
moitié et le double : où les pièces abondent, tout est plus cher. Elle n'y va que de 8 % de l'écart par mois. Les
exposants du monde sont des quarts, calculés en racines et en produits : le même prix sort de toutes les machines.

**Le mois d'une province** (`avancer`), chacune à son jour, son rang parmi les provinces modulo trente :

1. les prix du jour, d'après ce qu'elle a et ce que ses gens portent ;
2. elle **produit**, façon par façon (« Ce que donne la terre, ce que font les métiers ») ;
3. à une porte de l'**Orient**, les marchands livrent des épices, de la soie et de l'alun d'autant plus qu'ils s'y vendent
   cher, et remportent des draps, du cuivre et des armes ; les pièces qu'ils gagnent ou laissent de plus sortent du monde
   ou y entrent (`monnaie.solder_avec_l_orient`, compte `en_orient`) ;
4. ses gens **usent** : leur besoin, à la mesure de leurs goûts et de leurs pièces, moins à mesure que le bien renchérit
   (`elasticite` : le bois et le sel se paient quoi qu'ils coûtent, le vin et le drap s'attendent), jamais plus de 60 % de
   ce qu'elle a ; le reste se gâte un peu ;
5. sa **réserve** suit ce qu'elle use, emploie et envoie, à 30 % par mois, et ses prix se refont.

**Aucun kilo ne naît hors du compte** (`ecarts_du_compte`). Pour chaque bien :

```
magasins du monde = départ + produits + venus d'Orient − mangés − employés − gâtés − emportés en Orient
```

`test_biens.py` et `test_negoce.py` le vérifient, et un kilo ajouté à la main les fait échouer.

**Le premier jour** (`data/marches-1400.json`). Un marché qui s'ouvre sans passé met des années à trouver son assiette.
`premier_marche.py` joue le marché seul, sur le monde du 1er janvier 1400, et note ce que chaque province a, garde,
envoie, use et fait, et ce que chaque route a porté le mois d'avant : le jeu s'ouvre sur un marché qui vit. Il se rejoue
quand les biens, les façons, les terroirs ou les routes changent ; une preuve longue vérifie que le fichier en sort.

## Ce que donne la terre, ce que font les métiers

`sim/productions.py`, `data/productions.toml` et `data/terroirs.toml`. **Niveau 1** pour la place du sel, du fer, de la
laine, des pêches et des draperies, chaque lieu avec sa source ; **niveau 2** pour les rendements.

**Une façon** fait un bien avec d'autres : une façon neuve s'ajoute dans les données, sans toucher au code.

- **De la terre**, elle vient de ce qui couvre chaque lieu (champs, prés, bois, landes : « Le paysage »), dans les bornes
  du climat, du relief et du culte, et de ce que des bras peuvent en faire : vignes, bétail, laitages, oliviers, coupes
  de bois, moutons, lin et chanvre, peaux des bêtes ; de la côte ou des eaux, la pêche et les marais salants ; un peu
  partout, le fer.
- **Des métiers**, elle vient des gens qui la font chez eux (le drap de pays, la toile, le cuir, les outils) et des
  villes qui en vivent (les draperies, la soie).
- **Des lieux que l'histoire distingue** (`data/terroirs.toml`) ajoutent leurs tonnes ou multiplient les siennes : Salins,
  Lunebourg et la baie de Bourgneuf, la Scanie et Bergen, Bruges et Florence, Milan, les Cornouailles.
- **D'une spécialité bâtie** (« Les bâtiments de province »), elle vient de ses kilos par millier d'habitants.

**Ce qu'elle donne ce mois-ci** (`part_faite`) suit ce que le bien laisse une fois payé ce qu'il emploie, contre ce qu'il
laisse d'ordinaire. La terre donne déjà à bas prix (rien sous 30 %) et guère plus à haut prix (une fois et demie au
plus) ; un métier donne à la racine de son gain et ferme sous 15 %. Une façon n'emploie jamais plus de la moitié d'une
matière par mois : sans lin, pas de toile.

## Le négoce

`sim/negoce.py` et `data/negoce.toml`. **Niveau 2** : les places et les lignes de mer sont celles de 1400, leurs chiffres
sont plausibles, jamais sourcés. **Aucune route n'est écrite** : un bien va de proche en proche, jusqu'où il paie son
chemin.

**Le réseau** (`reseau_des_routes`). Deux provinces qui se touchent se joignent par la route, au pas du mulet que freine la
plus rude des deux terres ; par l'eau, quand un fleuve navigable va de l'une à l'autre (`data/voies-1400.json`) ; deux
ports, le long des côtes ou par une ligne de mer déclarée. Chaque sens prend la voie la moins chère :

| voie | par jour | fret d'une tonne et d'un jour | garde, gîte et assurance par jour | place de plus par jour |
|---|---|---|---|---|
| la route | 30 km | 0,80 florin | 0,30 % | ce que dit « La capacité d'une arête » |
| la descente d'un fleuve | 50 km | 0,35 | 0,30 % | 300 t |
| la remontée | 20 km | 0,60 | 0,30 % | 30 t |
| la mer | 110 km | 0,20 | 0,25 % | 400 t |

**Le marché de deux voisines** (`_Marches.echanger`), une fois par mois, chaque lien à son jour. Pour chaque bien, le
marchand compte ce que vaut la charge là-bas, moins ce qu'elle vaut ici et ce que coûte d'y aller :

- le **fret**, au poids (`encombrement` : le bétail marche, la laine prend de la place) ;
- la **journée**, en part de ce que vaut la charge, multipliée par la grandeur `voyage` des modificateurs de la terre où
  il entre ;
- le **péage**, quand le pays change : ce que le prince de la terre où l'on entre a choisi, 2 % à la coutume ;
- le **droit de sortie** du pays qu'il quitte, s'il en prend un sur ce bien ;
- la **crainte** : une armée étrangère qui campe (5 %), la peste (5 %), une monnaie affaiblie (1 %) ;
- une **foire** là où il entre lui rend 3 %. La grandeur `ventes` du bourg d'où il part (une halle) divise ce que la route
  lui coûte.

Il porte ce qu'il faut pour que l'écart des deux prix redevienne ce que coûte la route, pas plus (`ce_qui_part`). **Le
pain passe d'abord** : la place d'une route est ce que le grain en a laissé depuis son dernier marché
(`Negoce.grain`) ; s'il en manque, ce qui rapporte le plus au kilo part le premier. Une place assiégée, une province fermée contre la peste ou deux pays en guerre
n'échangent rien.

**Qui paie qui.** La province qui achète ne met pas plus de 35 % de ses pièces par mois au loin ; elle paie la charge à
celle qui vend, la route moitié aux voituriers de chaque bout, 1,5 % aux halles d'une foire, le péage au prince chez qui
l'on entre et le droit de sortie à celui qu'on quitte. Les deux derniers voyagent jusqu'au trésor (ligne « Péages »).

**Les choix d'un prince**, tête d'un pays :

| geste | choix | ce qu'il change |
|---|---|---|
| `fixer_peage` (`maison`, `niveau`) | franchise, léger, coutumier, lourd, écrasant : 0 à 5,5 % | la Concorde (+0,04 à −0,10 par mois), et le prix de chaque bien qui entre |
| `tenir_une_foire` (`maison`, `cell`, `ouvre`) | dans un bourg ou une place qu'il tient | 4 000 florins, doublés à chaque foire de plus ; 60 par mois, payés aux gens du lieu ; la fermer ne coûte rien |

**La sortie d'un bien** (`Negoce.sorties`) se règle bien par bien, vers tous les pays ou vers un seul : libre, taxée
(10 %), lourdement taxée (30 %), à la gabelle (ce qu'il vaut, une fois de plus), interdite. Le premier jour, le roi de
France, le comte de Provence et le pape tiennent la gabelle sur le sel de leurs marais.

**Ce que donnerait un autre choix** (`Prevision`). Chaque centième que la route prend de plus détourne 6 % de ce qui entre
au pays, et chaque centième de moins en ramène autant : la pente mesurée en changeant le péage et en jouant le marché.
L'écran et l'IA lisent la même prévision.

## Le prix du grain

`sim/marche.py` et `data/marche.toml`. **Niveau 2** : l'ordre de grandeur d'un setier de blé à Paris vers
1420. Le grain a ses propres règles, au jour : on meurt d'en manquer un mois. Les autres biens ont les leurs (« Les
marchandises »).

**Le prix** (`etablir_les_prix`, le quinzième jour du mois). Une terre qui a six mois de grain vend la tonne
10 florins ; quatre fois moins de grain le renchérit deux fois, jamais sous la moitié ni au-delà de quatre fois.
Le grain d'une voisine y vient au sien, fret compris, par la voie des marchands (0,8 florin la tonne et par jour de
route, 0,35 au fil d'un fleuve, 0,2 en mer : « Le négoce ») : le prix d'une terre est le plus bas des deux, de proche en proche. Rien n'entre dans une place assiégée.

**Ce que mange une voisine se paie** (`payer_le_grain`). Le grain que le commerce déplace est payé au bourg qui
le cède, à mi-chemin des deux prix, sur un centième des pièces de la province par jour : au-delà, il arrive
quand même, à crédit ou par charité. Le commerce des kilogrammes ne change pas.

**Le grenier d'un prince** (`regler_le_grain`, `maison`, `ordre`). Chaque maison choisit ce que son grenier
fait au marché de son siège : le garder, vendre au-delà de douze ou de quatre mois du pain de ses propres
terres, acheter jusqu'à douze mois. Le grain passe du grenier au panier du lieu, ou l'inverse ; les pièces
vont à l'opposé, à 5 % près pour les marchands. Une vente ne prend pas plus de 4 % des pièces de la province ; un
achat, pas plus d'un dixième du trésor ni de 3 % du grain du lieu. Assiégé, ou son siège perdu, le prince n'a
pas de marché.

## La dette

`sim/dette.py` et `data/dette.toml`. **Niveau 2**, jamais sourcé, hors les places où siègent les banquiers.

**Emprunter** (`emprunter`, `maison`, `cell`, `florins`). Dix-huit places prêtent. Les pièces quittent leur
bourse et gagnent le trésor par les routes, les rivières et les lignes de mer des marchands (`negoce.jours_de_route`, dans
le sens où elles voyagent) : trois jours de Genève à Chambéry, dix-huit de Paris, vingt-deux de Londres. La dette court
dès le premier jour, pour dix ans.

- Un prince doit au plus quinze mois de ses recettes ordinaires ; une place prête au plus 35 % de ses pièces,
  jamais moins de 500 florins, et rien à un pays en guerre avec le sien.
- L'intérêt d'un an est de 8 %, fixé le jour du prêt : jusqu'à 6 de plus à mesure que la dette monte, jusqu'à 10
  pour un Renom perdu, 4 pour une monnaie affaiblie.
- Chaque mois l'intérêt part à la place qui a prêté. Un mois de retard ferme le crédit ; six de suite font la
  **banqueroute** : les banquiers perdent leur principal, le prince vingt de Renom, l'estime des pays de ces
  places (le souvenir `banqueroute`) et tout crédit pendant douze ans.
- À l'échéance, le trésor rend le principal, ou garde l'argent trois ans de plus, à 2 % de plus et −4 de Renom.
- `rembourser` (`maison`, `pret`) rend un prêt entier avant son terme.

**Affaiblir la monnaie** (`affaiblir_la_monnaie`, `maison`). Refondre les pièces du pays, vassaux compris, avec
moins de métal : un vingtième de chaque bourse part au trésor, comme un impôt. Renom −6 ; pendant cinq ans,
−0,06 de Concorde par mois, les marchands craignent le pays et les banquiers lui prêtent plus cher. Une fois en
huit ans.

## Le marché des terres

`sim/foncier.py` et `data/foncier.toml`. **Niveau 2** pour les prix ; le fait de `[[sans_heritier]]` est de
**niveau 1** : le comté de Genève, vendu à la Savoie en 1401 par Odon de Thoire-Villars
([Dictionnaire historique de la Suisse](https://hls-dhs-dss.ch/fr/articles/019515/2010-02-11/)).

**Ce qui se vend** : les lieux qu'une maison, tête d'un pays, tient elle-même dans une province, son siège
excepté (`lot`), à un pays dont une terre la touche. Ni entre ennemis, ni sous un siège, ni la terre qu'on tient
en gage. Une ville ou une Église ne vend pas : elle engage.

**Le prix demandé** (`prix_demande`) se compte en années de ce que la terre rapporte à l'impôt de coutume :
douze, et tant de plus ou de moins :

| raison | part du prix |
|---|---|
| le bourg est du lot | +25 % |
| l'estime du vendeur pour l'acheteur | de −40 % à 100 d'opinion à +24 % à −60 ; plus bas, il ne vend pas |
| rien ne le presse : ni dette, ni trésor vide, ni fin de lignée | +60 % |
| la terre est d'Empire et l'acheteur n'en est pas : il faut l'investiture | +30 % |

**Ce qu'un acheteur en donne** (`prix_offert`) : dix ans, +20 % quand il y tient déjà des lieux ou la réclame,
son estime du vendeur (±20 %), −30 % s'il est étranger à l'Empire. Trop court de pièces, il offre ce qu'il peut
réunir, ses emprunts compris, si c'est au moins la moitié.

**Le marché.** `acheter_une_terre` et `vendre_une_terre` (`maison`, `cible`, `cell`, `rachat`) déposent une
demande (`World.demandes`, sortes `achat` et `vente`) ; l'autre pays a quatre-vingt-dix jours pour répondre, le
temps de réunir les pièces. L'accord fait, elles voyagent d'un trésor à l'autre, les lieux changent de maître
(`guerre.transmettre`), et les deux pays s'en estiment davantage (le souvenir `terre_vendue`). Aucun voisin ne
s'en inquiète : acheter est la manière paisible de grandir.

Qui garde un lieu dans la province où l'acheteur s'installe se la dispute désormais avec lui : chacun des deux tient
contre l'autre une raison de guerre (`terre_disputee`). `disputes_ouvertes` l'annonce avant le marché.

**Un gage** (`rachat`) : la terre passe contre 65 % de son prix, et `reprendre_une_terre` (`maison`, `gage`) la
rend au même prix, pendant vingt ans. Au terme, ou quand un autre la prend, le gage s'éteint et la terre reste.

**Un prince sans héritier** (`[[sans_heritier]]`) cherche un acheteur à partir de son année, et tant que sa succession
ne compte ni fils ni petit-fils (« La famille ») : il vend jusqu'à son
siège, au plus offrant de ses voisins. Le fait est posé, pas l'acheteur : la Savoie l'emporte si elle y met le
prix.

**L'IA** (`sim/economie_ia.py`) parcourt les pays qui traitent, sauf celui du joueur. Au jour de sa part, elle
règle son grenier : elle vend faute de pièces ou quand le grain vaut 1,6 fois son prix ordinaire, achète quand il
lui reste moins d'un mois de pain. Puis elle fait au plus un geste d'argent, le premier qui a une raison :

1. en guerre et à court : emprunter de quoi tenir huit mois ; quand nul ne prête, affaiblir sa monnaie ;
2. chercher un acheteur, sans héritier ; en guerre et à court, engager la moindre de ses terres ;
3. rendre son prêt le plus cher, s'il lui reste huit mois de dépenses ;
4. reprendre une terre engagée ;
5. une fois l'an, chacun son mois : le péage qui rapporte le plus sans fâcher ses gens, s'il rapporte un dixième
   de plus ; une foire, si ses péages la remboursent en quatre ans ; la terre d'un voisin mêlée aux siennes.

À la terre qu'on lui propose, elle répond quand elle a les pièces, et emprunte ce qui lui manque.

**Mesuré** (trois ans avec l'IA, graine 0, sans joueur) : l'écart des pièces est nul au premier jour de chaque année.
Dans la province médiane, la tonne de grain passe de 9,2 florins à 8,4 au bout d'un an et 6,7 au bout de trois, les
réserves montant ; 5,2 là où elle abonde, 40 là où aucune route n'arrive. La France achète Genève le 15 janvier 1401
pour 40 000 florins : la Savoie menée par l'IA a mis les siens dans une saline, une bergerie et une mine. Les foires
passent de 7 à 22. Chacun garde le péage de coutume, celui qui rapporte le plus sans fâcher ses gens.

## Les intentions du joueur

Les trois constructions exigent `maison`, identifiant texte de `World.maisons`.
Après les validations existantes, avant l'attente, la garde relit le maître actuel du rang 0 de `World.cells[cell].lieux`.
Maison mal formée/inconnue, cellule, bourg ou maître absent, maître inconnu : refus nommé sans mutation.
Une autre maison connue reçoit exactement « ce lieu n'est pas à toi : <maître> ».
Sous `verrou_tick`, HTTP exige un départ appliqué, copie le JSON et impose `maison_du_joueur` avant le dépôt journalisé ; refus 400 sans tick ni publication.
Le dépôt commun et `--gestes` exigent une maison explicite, même sans départ. Le tick ne revérifie pas le droit ; le plan ne stocke aucune propriété.

Les gestes de la maisonnée, `confier_l_education`, `nommer_au_conseil`, `proposer_un_mariage`, `repondre_a_un_mariage`, `changer_la_loi` `{maison, loi}`, `mener_l_armee` `{maison, armee, mene}`, `faire_un_don`, `promettre`, `ecarter_un_des_siens`, `rappeler_un_des_siens` et `enqueter` (« La famille »), ne s'acceptent en HTTP que pour `maison_du_joueur`, après un départ appliqué. Les florins et le grain d'une dot, les florins promis à un prétendant, ceux d'un don et la Plume d'une loi qui change comptent parmi ce que le tick a déjà engagé.

Les trois gestes de la paix (`proposer_paix`, `accepter_paix`, `refuser_paix`, « La paix ») et les cinq
gestes de la guerre (`declarer_guerre`, `lever_armee`, `marcher`, `assieger`, `renvoyer_armee`)
sont décrits dans « La guerre » ; HTTP ne les accepte que pour `maison_du_joueur`, après un départ appliqué. Les
cinq gestes d'une bataille (« La bataille ») suivent la même règle, mais s'appliquent au dépôt, sans entrer dans la
file du tick : le jour est arrêté.
`accomplir_mission` (« Les missions »), `fermer_une_province` (« La peste »), `fixer_impot` et `tenir_la_cour` (« La monnaie et le trésor »), les neuf gestes
d'économie (`gestes_d_economie.CHAMPS` : « Le négoce », « Le prix du grain », « La dette », « Le marché des terres »)
, les sept gestes de « L'opinion et les alliances », les cinq gestes de « Les vassaux »
(`gestes_d_etat.CHAMPS`), les quatre des « Intrigues » et les six de « L'Empire et l'Église » (`gestes_d_empire.CHAMPS`) suivent la même règle que la paix et la guerre. Un geste qui coûte des pièces les prend au tick, si le trésor les a encore :
d'ici là, `intentions.pieces_engagees` les garde de la cour, de la solde et des autres gestes.
Le grain libre d'une maison (`intentions.grain_libre`) retire de son grenier les ouvertures, les réponses
et les vivres des levées déjà déposés pour le tick : le grenier ne paie jamais deux fois.

`ouvrir_grenier` accepte exactement `{"type": "ouvrir_grenier", "maison": <id du registre>, "kg": <quantité>}`.
Tout champ manquant ou inconnu, y compris `foyers`, est refusé. Les refus
suivants lèvent `IntentionRefusee`, dans cet ordre, sans changer l'attente,
les greniers ni `to_dict()` :

- « maison inconnue ou mal formée : <repr> » si l'identifiant n'est pas une chaîne ou une fiche du registre ;
- « maison sans lieu : <id> » si elle est absente de `routes_des_lieux.noms` ;
- « kg invalide : <repr> » pour un booléen, une valeur non numérique, non finie ou ≤ 0 ;
- « grenier insuffisant : <kg> kg demandés, <reste> kg disponibles » : du panier alimentaire sont retirées une par une, dans l'ordre, les ouvertures déjà en attente de cette maison ;
- « lieux sans dette ni habitants : <id> » si tous les poids sont nuls.

Un `OuvrirGrenier(maison, kg)` gelé rejoint la fin de l'attente ; deux ouvertures
s'additionnent, sans remplacement. À l'application, le retrait garde la clé
alimentaire, à `0.0` si tout est parti, puis les parts non nulles sont mises en
route. Sous `verrou_tick`, le service exige le départ appliqué (« départ non
appliqué : choisir une terre avant d'ouvrir le grenier »), puis la maison du joueur
(« maison interdite : seule la maison du joueur peut ouvrir son grenier »).
Le dépôt commun et `--gestes` acceptent toute maison connue, chemin commun de l'IA.

`fixer_part` accepte exactement `{"type": "fixer_part", "maison": <id du registre>, "part": <fraction>}`.
Niveau 2, plausible : `PART_COUTUMIERE = 0.05`, `PART_MAXIMALE = 0.6` dans `constants.py`. Le dépôt refuse champs absents ou inconnus, maison inconnue ou mal formée, booléens, valeurs non numériques, non finies ou hors bornes, sans modifier l'attente.
Le geste copié et gelé remplace à sa position celui de la même maison après validation.
Après la garde du tick, il écrit seulement `World.parts`, sans lecture du registre ni prélèvement ; l'étape existante vide l'attente, dans le même ordre qu'avant.
Sous le verrou, le service exige un départ appliqué et la maison du joueur. Le dépôt commun accepte toute maison connue ; `--gestes` garde ce chemin et sa chronologie.

`recevoir_intention` de `sim/intentions.py` est l'entrée commune de
`POST /intention`, `python3 -m sim --gestes` et des routes déposées par l'IA.
La liste est fermée : `choisir_depart` appelle `deposer_intention`,
`tracer_route` dépose une route, `decouper_parcelle` une parcelle,
`poser_batiment` un bâtiment, `tracer_enceinte` une enceinte, `fixer_part` une part, `ouvrir_grenier` une ouverture ; tout autre type lève
`IntentionRefusee("type d'intention inconnu : <repr>")` sans effet.

Le joueur dépose `{"type": "choisir_depart", "seigneurie": <id>}` par
`POST /intention`, ou `{"type": "choisir_depart", "maison": <id du registre>}`
pour tout pays jouable (voir plus bas). `python3 -m forge --depart ID` continue d'appeler
directement `deposer_intention`, toujours avec le numéro entier de la terre.
La table se lit par `charger_seigneuries()` ; `cellule_du_siege` vérifie
que le siège est dans la carte. Le dépôt vérifie aussi que `identifiant_de_seigneurie(n)`
est une fiche de sorte `seigneurie` de `monde.maisons`, sinon refuse la seigneurie inconnue.
Aucune cellule ni aucun plan ne change.

Le dépôt refuse avant toute mise en attente, par `IntentionRefusee` :

- une valeur absente, booléenne, non entière ou inconnue :
  « seigneurie inconnue : <valeur reçue> » ; un siège hors carte est aussi refusé ;
- un choix déjà retenu ou en attente : « départ déjà choisi : seigneurie-<n> ».

**Tout pays jouable** (`sim/jouables.py`, pur, sans écriture ni aléa). Une maison
de `World.maisons` est jouable si elle n'est pas une institution et si au moins
un lieu du monde l'a pour maître actuel (`lieu.maitre`, relu sur les cellules).
Les institutions sont les puissances de nature `république`, `Église` ou `ordre`
(les ordres militaires sont refusés comme l'Église) ; leur nature se relit dans
la table des puissances. `raison_de_refus(monde, identifiant)` rend `None` ou la
raison, dans cet ordre : « maison inconnue ou mal formée : <repr> » (pas une
chaîne, ou pas une fiche du registre) ; « maison non jouable : <id> (<nom>), une
république élit ses magistrats » / « …, l'Église élit ses prélats » / « …, un
ordre élit son maître » (Venise, sans lieu, est refusée comme république) ;
« maison sans lieu : <id> ». `maisons_jouables(monde)` rend les jouables, chacun
avec `id`, `nom`, `sorte` et `lieux` (nombre de lieux tenus en propre) : les six
seigneuries de départ d'abord, par numéro, puis les grandes maisons, puis les
petits seigneurs (`plausible`), chacun par identifiant.

Avec le champ `maison`, `choisir_depart` refuse d'abord par cette raison, puis par
« départ déjà choisi : <id> » (409 dans le service) ; les deux champs `seigneurie`
et `maison` à la fois sont refusés : « choisir_depart : seigneurie ou maison, pas les
deux ». Une maison `seigneurie-<n>` passe par l'ancien chemin et dépose le même
`ChoixDepart(n)`. Toute autre maison jouable dépose un `ChoixDeMaison(maison)`
gelé, dont `appliquer` pose `maison_du_joueur = maison` au tick suivant, sans relire
le registre. `maison_choisie(monde)` rend la clé du registre du choix appliqué,
sinon de celui en attente, quel que soit son chemin. La liste fermée des
intentions ne change pas : aucun type neuf.

Le choix accepté par l'ancien chemin est un `ChoixDepart(identifiant)` gelé, placé dans
`World.intentions_en_attente` ; il garde le numéro entier. Il reste invisible dans `to_dict()` et les
vues. Au tick suivant, `_appliquer_intentions` vient après la validation du
numéro et avant l'extraction : elle appelle chaque intention par
`.appliquer(monde)` dans l'ordre du dépôt, puis vide la liste.
`ChoixDepart.appliquer` pose `maison_du_joueur = identifiant_de_seigneurie(self.identifiant)`
sans consulter le registre : la validation appartient au dépôt, jamais au tick.
Un numéro invalide laisse donc les intentions en attente.
Cette étape ignore les mondes sans attente et ne tire aucun aléa.
Le choix de départ ne lit ni n'écrit aucune cellule. Le reste du tick ne consulte pas la maison du joueur.

`maison_du_joueur` vaut `None` au chargement. Après application, `to_dict()`
et `/monde` portent cette clé et l'identifiant du registre (`seigneurie-<n>`, `grande-<id>` ou
`plausible-…`) ; sans choix, la clé est absente
et les octets comme l'empreinte restent ceux d'avant. Même graine et même
choix donnent le même monde ; un autre choix change son empreinte, sans
changer les cellules, les plans ou l'état du générateur aléatoire.

Une route se dépose avec les cinq champs obligatoires `{"type": "tracer_route", "maison": M, "cell": X,
"points": [[x, y], …], "largeur_m": L}` et les champs facultatifs `foyers` et `porte_cell_id`.
`foyers` vaut 1 par défaut : entier ≥ 1, sans booléen et sans borne haute.
Sinon `IntentionRefusee("foyers invalide : attendu un entier ≥ 1, reçu <repr>")`
est levée avant toute mise en attente. Tout autre champ ou champ obligatoire
absent est refusé. `cell` est un entier présent dans `World.plans`, sans booléen ;
le bourg doit être tenu par la maison déposante. La construction d'une `Rue` vérifie
points et largeur selon le contrat du plan ; un `PlanInvalide` devient
`IntentionRefusee("route invalide : <raison>")`. Le dépôt accepté est un
`TraceRoute(cell_id, points, largeur_m, foyers, porte_cell_id)` gelé, aux points copiés en tuples.
L'attente ne change ni les cellules, ni les plans, ni `to_dict()`.
`porte_cell_id`, absent ou `null`, laisse la route locale, sans apport commercial.
Sinon, entier ≥ 0 sans booléen, il nomme une voisine terrestre distincte : les
deux cellules doivent exister dans `world.cells` et être reliées par `world.adjacency`.
Le dépôt refuse toute porte invalide avant la file ; il ne déduit rien des points.
La porte copiée dans le geste gelé passe à la rue au tick suivant.

`TraceRoute.appliquer` reconstruit le plan avec une rue en chantier. Son
identifiant est le maximum des identifiants de rue, ou −1 si le plan est
vide, plus un. Les dépôts sur la même cellule se suivent donc sans collision.
L'écriture vit dans `sim/intentions.py` ; le moteur ne lit pas le plan.
Le dépôt et l'application de la route, de la parcelle ou du bâtiment n'écrivent
aucune cellule ; l'étape Chantiers écrit ensuite les métiers de sa seule
cellule, sans aléa. Mêmes
gestes et même graine donnent le même monde ; sans geste, les plans restent
vides et l'empreinte reste celle d'avant.

Une parcelle se dépose avec `{"type": "decouper_parcelle", "maison": M, "cell": X,
"rue": 0, "segment": 0, "debut_m": 5, "facade_m": 10, "profondeur_m": 20,
"cote": "gauche"}`. Ces neuf champs sont obligatoires ; un absent donne
« champ manquant : X », un champ supplémentaire « champ inconnu : X ».
Seul `foyers` est facultatif, avec la même validation que pour la route.
Les refus lèvent `IntentionRefusee`, avant toute attente et sans effet,
dans cet ordre :

- `cell`, entier sans booléen présent dans les plans : « cell inconnu : <repr> » ;
- `rue`, entier sans booléen, identifiant d'une rue déjà au plan de cette
  cellule, même en chantier : « rue absente du plan : <repr> ». Une route
  en attente ne convient pas ; il faut attendre son application au tick suivant ;
- `segment`, entier sans booléen entre 0 inclus et `len(rue.points) − 1`
  exclu : « segment hors de la rue : <repr> » ;
- `debut_m`, nombre fini sans booléen ≥ 0, puis `facade_m` et `profondeur_m`,
  nombres finis sans booléen > 0 : « <champ> invalide : <repr> » ;
- `debut_m + facade_m` supérieur à la longueur euclidienne du segment,
  sans tolérance : « façade dépasse le segment : <debut> + <facade> > <longueur> ».
  Ce contrôle refuse une façade sur un segment nul avant toute division ;
- `cote`, exactement `"gauche"` ou `"droite"` : « cote invalide : <repr> » ;
- le contour passe par `Parcelle(0, contour)` ; un `PlanInvalide`, notamment
  un point devenu infini, donne « parcelle invalide : <raison> ».

Pour le segment de `a` à `b`, `L = dist(a, b)` et `u = (b − a) / L`.
La normale gauche est `n = (−u_y, u_x)`, en regardant dans le sens du tracé,
x vers l'est et y vers le nord ; à droite, on prend son opposée.
`d = largeur_m × DEMI_LARGEUR_PAR_LARGEUR`, avec la constante géométrique
à 0,5. Le contour est ordonné : `c0 = a + u·debut_m + n·d`,
`c1 = a + u·(debut_m + facade_m) + n·d`, `c2 = c1 + n·profondeur_m`,
`c3 = c0 + n·profondeur_m`. La façade borde la chaussée ; le lot va vers
l'extérieur. Sur `[[0, 0], [40, 0], [40, 25]]`, largeur 4 m, début 5 m,
façade 10 m, profondeur 20 m, au segment 0 :
`[(5, 2), (15, 2), (15, 22), (5, 22)]` à gauche,
`[(5, −2), (15, −2), (15, −22), (5, −22)]` à droite.
Au segment 1, à gauche, début 0, façade 25, profondeur 10 :
`[(38, 0), (38, 25), (28, 25), (28, 0)]`.

Le dépôt accepté est un `DecoupeParcelle(cell_id, contour, facade_m,
profondeur_m, foyers)` gelé, au contour en tuples calculé au dépôt.
L'attente ne change ni les cellules, ni les plans, ni `to_dict()`.
`DecoupeParcelle.appliquer` reconstruit le plan avec une parcelle en chantier,
identifiant maximum des parcelles (ou −1) plus 1, `en_chantier=True`,
`foyers`, `travail_fourni=0`. Le requis se calcule à l'application par
`travail_requis_de_parcelle(facade_m, profondeur_m)`, en relisant la constante.
Rues et bâtiments sont repris tels quels. Sans geste, aucune parcelle
n'entre en chantier et le monde reste identique à l'octet près.

Un bâtiment se dépose avec `{"type": "poser_batiment", "maison": M, "cell": X,
"parcelle": 0, "nature": "maison"}` ; `foyers` vaut 1 par défaut.
Les champs obligatoires vivent dans un seul dictionnaire par type ; un absent
ou un champ inconnu donne « champ manquant : X » ou « champ inconnu : X ».
Sans `type`, le refus reste « type d'intention inconnu : None ».
Après ces contrôles, `IntentionRefusee` refuse, dans cet ordre :

- `cell` non entière, booléenne ou absente des plans : « cell inconnu : <repr> » ;
- `parcelle` non entière, booléenne ou absente du plan de cette cellule :
  « parcelle absente du plan : <repr> ». Une parcelle en chantier convient,
  mais une découpe encore en attente doit d'abord être appliquée ;
- une parcelle portant déjà un bâtiment : « parcelle déjà bâtie : <id> » ;
- une pose en attente sur la même cellule et parcelle : « parcelle déjà promise : <id> » ;
- `nature` autre que `maison`, `scierie` ou `four`, sans tolérer casse ou espace :
  « nature inconnue : <repr> » ;
- `foyers` invalide, par le contrôle partagé des routes et parcelles.

Le dépôt accepté, `PoseBatiment(cell_id, parcelle, nature, foyers)` gelé,
attend sans changer cellules, plans ni `to_dict()`. Au tick suivant,
`PoseBatiment.appliquer` relit la parcelle ; son contour copié en tuples de
tuples devient l'emprise. Le bâtiment prend le maximum des identifiants de
bâtiment (ou −1) plus un, la parcelle, la nature et les foyers du dépôt,
`en_chantier=True`, zéro journée fournie et le requis calculé à l'application
par `travail_requis_de_batiment(emprise)`. Le nouveau `Plan` reprend rues et
parcelles telles quelles, sans écrire de cellule.

`{"type": "tracer_enceinte", "maison": M, "cell": C, "points": [[x, y], …]}` gèle un `TracerEnceinte` ; `foyers` vaut 1. Refus : « enceinte : contour qui se croise », « enceinte : place de 1400 non entourée », « enceinte déjà tracée », « enceinte déjà promise ». `ASSISE_ENCEINTE_M` (6 m) est relue au contrôle, fermeture comprise. L'enceinte n'entre au plan qu'au tick suivant, en chantier, coût relu.

Le service dépose tout objet JSON sous `verrou_tick`. Il répond 200 avec
`{"acceptee": true, "appliquee_au_tick": <tick publié>}`, 400 pour une intention
inconnue ou mal formée, 409 pour un second choix. Tout refus, y compris un
corps illisible ou qui n'est pas un objet, rend
`{"acceptee": false, "erreur": "<raison>"}` sans avancer ni republier le monde.
Avec `--ia`, l'IA dépose par le même `recevoir_intention`, sous ce même verrou,
après les intentions du joueur déjà reçues et avant le tick.

`python3 -m sim --gestes FICHIER` lit une liste JSON d'entrées
`{"tick": t, "intention": {…}}` : les intentions du tick `t` se déposent dans
l'ordre du fichier juste avant ce tick, qui les applique, après la vie des familles
et le mois des jauges, comme ceux de l'IA. Les ticks doivent
être entiers, sans booléen, non négatifs, croissants ou égaux, et inférieurs
à `--ticks`. Sinon, ou si le fichier est illisible, n'est pas une liste,
manque un champ, ou contient une intention refusée, la commande rend 2 avec
la raison sur stderr (et le rang de l'entrée pour une intention refusée).
Elle n'écrit alors ni `--monde-json`, ni `--snapshot-json`.
`--monde-json FICHIER` écrit `World.to_dict()` final en JSON canonique : clés
triées, UTF-8, `ensure_ascii=False`, séparateurs compacts.

`--depart` est entier et répétable : chaque valeur se dépose dans l'ordre
avant le premier tick. Un refus rend le code 2 sur stderr, sans simulation
ni `resume.json`. Avec `--ticks 0`, la commande refuse : « l'intention
s'applique au tick suivant ». Le compte rendu écrit dans
`resume.json["simulation"]["maison_du_joueur"]` l'identifiant du registre seulement après un choix appliqué ; la
photographie porte `terre_choisie`, `null` sans choix, et `maisons_du_joueur`,
absente sans choix, avec les fiches du joueur et de son suzerain.

**Niveau 1 :** les six terres et leurs attributions héritées, sans changement.
**Niveau 2 :** aucun ajout. **Niveau 3, pas simulé ici :** les lieux du joueur,
la part qu'il prélève et les personnes. Le grenier existe
déjà, voir « Le grenier d'une maison » ; `ouvrir_grenier` le rend à ses lieux.
Changer de départ, sauvegarder et recharger ne sont pas simulés.


## La photographie de 1400, vue dérivée

La photographie lit les vues existantes sans modifier le monde. Chaque
cellule porte `puissance` et `maison` (`id`, `nom`), issues de
`puissances_depuis_monde` et `maisons_depuis_monde` : une cellule sans pays
porte deux `null` ; une république, une Église ou un ordre porte une puissance
et une maison `null`. `densite_hab_par_km2` lit population / surface par
`densite_de_cellule`, avec l'arrondi commun de la photographie. `villes`
porte les noms et populations de `charger_villes`, placés par
`attribuer_villes` et triés par nom ; sans ville documentée, la liste est vide.

À la racine, `villes_hors_carte` déclare les noms triés des villes non placées.
`terre_choisie` vaut `null` sans choix, ou pour un pays jouable qui n'est pas une
seigneurie de départ (la fiche de terre ne décrit que les six) ; sinon elle porte la fiche actuelle de
`fiche_de_seigneurie(numero_de_seigneurie(world.maison_du_joueur), …)`, dont l'id
reste entier, avec siège, source, cellule, habitants, production,
suzerain, sa maison (`null` si absente), ses cellules et habitants, et voisins
dans l'ordre de la fiche. Une institution ou une maison sans lieu posée à la main
lève `SnapshotExportError` avec la raison de `raison_de_refus` ; tout autre
identifiant (mal formé, entier, booléen, hors registre) lève `SnapshotExportError`
« seigneurie inconnue », sans modifier le monde. **Le tick ne la lit pas.**

Après `terre_choisie`, `maisons_du_joueur` porte `maison` et `suzerain` :
les deux fiches de `document_de_maison`, tirées d'une seule matière avec
les noms et places déjà calculés, sans arrondi, exactement comme `/maison`.
Une racine porte `suzerain: null`. Sans choix, la clé est absente et aucune
matière de maisons n'est calculée. Une maison absente du registre lève
`SnapshotExportError` « maison inconnue », avec son identifiant ; le refus
« seigneurie inconnue » reste prioritaire pour un choix mal formé.

`build_snapshot_document` et `export_snapshot` acceptent `releve_ia=None` :
aucun calcul de maisons IA ni nouvelle clé, mêmes octets et même version.
Une liste, même vide, ajoute seulement `ia = {maisons, maisons_actives_30j}`.
Les maisons suivent exactement `maisons_de_l_ia` au tick photographié, sans
la seigneurie choisie, puis viennent les vassaux nommés qui ont fait un geste, car ils élèvent les
leurs ; leurs sept champs sont complétés par `population` et `gestes`.
Les gestes copient l'entrée entière du relevé (donc `raison`, et `refus` s'il est noté), filtrent le couple (`sorte`, `id`),
gardent l'ordre du relevé, sans tri, déduplication ni arrondi, en copies profondes.
`simulation.ia` de `forge`, dans le résumé et le JSON affiché, reprend exactement
ce bloc construit une seule fois dans `snapshot_export.py` ; les cellules restent inchangées.

**Niveau 1 :** puissances, maisons, villes et terres avec leurs sources.
**Niveau 2, plausible :** étendue des puissances et maisons, terre réduite à
la cellule de son siège, population amorcée. **Niveau 3, pas simulé :**
frontières réelles, suzeraineté hors des seuls liens de départ du registre, et villes hors carte, déclarées sans placement.

## La carte et les terres servies, vue dérivée

`GET /carte` sert `crs` (`EPSG:3035`), `tolerance_m`, la `version` de la
carte, `cell_count`, `cells` triées par `cell_id` et `villes_hors_carte`.
Chaque cellule porte exactement `cell_id`, `contour` (toujours un
`MultiPolygon`), `relief`, `area_km2`, `puissance`, `maison` (`id`, `nom` ou `null`)
et `villes` (`nom`, `population`, `x_m`, `y_m`), triées par nom. `area_km2`
est l'aire de la carte figée, copiée sans arrondi ni recalcul : celle que tient
`Cell.area_km2` et que publie la photographie ; le mode Population de la carte
y divise les habitants servis par `/monde` pour montrer une densité. Les identités
et les villes viennent des mêmes vues que la photographie ; les villes
hors carte sont déclarées par leurs noms triés. Aucun tick, stock ou
population de cellule n'entre dans ce document : seule l'aire, qui ne change
pas de la partie, accompagne le contour.

Douglas-Peucker simplifie chaque anneau à `TOLERANCE_CONTOUR_M = 1000` mètres,
en gardant son premier sommet, puis arrondit ses coordonnées au mètre.
Une garde sur ce résultat exige `SOMMETS_MIN_ANNEAU = 4` points par anneau
(fermeture comprise) et conserve le point témoin. Celui-ci est le centroïde
de la carte s'il est intérieur ; certains contours concaves l'excluent déjà.
Dans ce cas, le témoin est le milieu du plus large intervalle intérieur sur
l'horizontale du centroïde, calculé par intersections selon la règle pair-impair.
Sans intervalle, la cellule est refusée explicitement. Si la simplification
perd un anneau ou le témoin, la cellule sert son contour d'origine arrondi ;
si ce repli perd encore le témoin, elle est refusée avec son `cell_id`.

Les octets de `/carte`, la vue des puissances et les tables des seigneuries,
puissances et maisons sont calculés à la première lecture de `/carte` ou
`/departs`, sous un verrou propre, puis figés pour la partie.
`GET /departs` recalcule à chaque requête `tick`, `date` et `departs` : les
fiches triées par `id`, exactement dans la forme de `terre_choisie` de la
photographie. `fiche_de_seigneurie` accepte `vue=None` : sans vue fournie,
elle recalcule les puissances ; avec la vue figée, seuls les contours et
les ancres de 1400 sont réutilisés. Les fiches dérivent des tables et du
monde sous le verrou du tick, sans cache des nombres du monde et sans
calcul supplémentaire à chaque tick. Une erreur de construction rend
`500` avec `erreur`, sans arrêter le service.

`GET /commerce[?maison=M]` (`sim/carte_du_commerce.py`) sert, au tick publié, ce que la carte montre du négoce :
`{tick, date, maison, terres, troncons}`. `terres`, triées par `cell_id`, porte pour chaque terre dont un pays lève le
péage : `florins` (ce qu'elle a échangé avec ses voisines en un mois), `routes` (de combien de biens), `foire` (le point où
se tient la sienne, ou `null`), `peage` (`nom`, `part`) et `prix_du_grain` (florins la tonne, ou `null`). `troncons` porte
les trois cents routes les plus chargées du monde et toutes celles des terres de `maison`, la plus chargée d'abord, une
fois quel que soit le sens : `de`, `a`, `mer`, `florins`, `routes` (de combien de biens), `chez_vous` (vrai quand l'un de
ses bouts est une terre de `maison`) et `points`, d'une place à l'autre, au large quand elle est de mer. Une maison
inconnue rend `404`. C'est une vue : le moteur ne lit rien de ce document.

`GET /terres` sert, au tick publié, `{tick, date, habitants_des_pays, terres, pays}`
(`carte_servie.terres_et_pays`). `terres` porte, pour chaque cellule triée,
`cell_id`, `maitre` (le maître de son bourg, ou `null`), `maison` et `pays`.
`maison` est la maison au sommet de la suzeraineté de ce maître
(`guerre.racine`), `null` sans maître : c'est ce que `pays` servait avant.
`autres_pays` liste, par rang, les lieux de la terre dont le pays n'est pas celui
du bourg : `{rang, maitre, pays}` (`pays_servis.pays_des_lieux`), vide quand tous
en sont. Le pays d'un lieu suit la même règle que celui d'une terre, sur le maître
du lieu et la puissance du lieu (`pays_servis.puissance_du_lieu`). Sur la graine 0,
au départ, 105 terres en portent, pour 775 lieux : les cellules partagées (les lieux
castillans de la cellule de Pampelune, les lieux de Trévise à Venise) et les terres de
départ, dont les autres lieux sont des seigneurs du pays suzerain. Une terre sans État
n'en porte aucun : tous ses lieux sont à elle.
`pays` est le pays de 1400 de la terre (`sim/pays_servis.py`, `pays_des_terres`),
qui ne se confond plus avec la maison : une maison peut régner sur plusieurs pays.

Le pays d'une terre suit quatre cas, dans cet ordre :

1. sans maître de bourg, `null` ;
2. la première terre de départ (`seigneurie-<n>`) sur la chaîne qui va du maître
   à la racine donne son pays : l'identifiant de la terre de départ ;
3. sinon `puissance-<id>`, la puissance de la cellule, quand la racine en est la
   tête : sa grande maison, ou son institution pour une république, une Église
   ou un ordre ;
4. sinon le pays d'origine de la racine (`pays_d_origine`) : la puissance du lieu
   de son siège, sinon celle sur laquelle elle règne (un siège hors carte : Saraï,
   Venise), sinon `sans-etat-<id>`, la terre sans État du lieu de son siège
   (`frontieres.terres_des_lieux`). Aucun seigneur n'est servi comme son propre
   pays : une maison qui n'a ni puissance ni terre sans État est refusée en la
   nommant (`PaysIntrouvable`).

Une place prise par une maison d'un autre pays passe donc au pays du preneur.
Une place prise par une terre de départ (Bar) entre dans le duché de Bar. Prise
par la maison qui règne sur le pays, elle change de maître, pas de pays. Sur la
graine 0, au départ, Luxembourg règne sur deux pays, le Saint-Empire, sans aucune
terre, et la Bohême (5 terres) ; Sigismond sur la Hongrie (27) ; la Navarre a pour
maison Évreux ; la France compte 28 terres, la Bourgogne 7 et la Bretagne 6,
l'Autriche 8, la Pologne 5 et la Lituanie 23 ; le duché de l'Archipel 13, Céphalonie et
Zante 4, Raguse et la Tripolitaine 3, Bologne, Padoue, l'Arborée, Rimini, la Zeta et
l'Épire 1 ; en Irlande, la seigneurie d'Irlande, Tír Eoghain, Tír Chonaill, Íochtar Connacht, le Thomond, Ormond
et Desmond 1 chacun ; les six départs sont leurs propres pays ; les 44 terres hors de toute
puissance ont pour pays leur terre sans État (18 aux Tribus du désert), et celle de
Stuttgart, sans puissance, est au Wurtemberg. Aucun pays servi n'est un seigneur
plausible.

`pays` liste `{id, nom, maison: {id, nom}, suzerain, ensemble}` de chaque pays présent et
de chaque suzerain cité, triés par identifiant (`fiches_des_pays`). Le nom d'une
puissance vient de la table, celui d'une terre de départ de
`seigneuries-1400.json`, celui d'une terre sans État de la table des frontières.
La fiche d'une terre sans État est `{id: "sans-etat-<id>", nom, maison: null,
suzerain: null, ensemble: null}` : elle n'a ni maison ni suzerain, et ses clés sont celles
de toute fiche. Un nom absent vaut `null`. Une terre de départ a pour suzerain `puissance-<suzerain>`, la
puissance dont elle relève ; une puissance a celui que la table déclare (la
Bourgogne, la Bretagne et les grands fiefs relèvent de la France, la Guyenne de
l'Angleterre, Naples de l'Église, la Lituanie et la Mazovie de la Pologne, Gênes de la
France), sans entrer dans le registre. La fiche du suzerain est servie avec celle
du vassal. Le pays dont la maison a prêté hommage par traité (« La paix ») a
pour suzerain le pays de la maison qui l'a reçu, à la place de celui que la
table déclare ; il garde ses lieux et son nom. Une puissance qui déclare un
`ensemble` (avec sa `source_ensemble`)
le porte dans sa fiche : un prince d'Empire dit « Saint-Empire » sans relever
d'aucun suzerain ; sans déclaration, et pour une terre de départ ou une terre
sans État, `ensemble` vaut `null`. Ni maître, ni pays, ni suzerain ne dépendent de
l'ensemble ; il ne pèse que dans l'opinion et la guerre (« L'opinion et les alliances »).
Une république, une Église ou un ordre a pour maison son institution.

`habitants_des_pays` donne, pour chaque pays de la liste `pays`, la somme des
habitants de ses lieux au tick publié (`carte_servie.habitants_des_pays`, sur le
pays de chaque lieu de `pays_des_lieux`) : un lieu sans maître n'est d'aucun pays,
un pays cité sans lieu (le Saint-Empire) compte 0, une mesure. C'est le nombre
du pays seul, jamais celui de sa maison : le Hainaut et la Hollande, d'une même
maison, ont chacun le leur, quand `/pays?maison=` additionne la maison et tous
ses vassaux. Les lieux castillans de la terre de Pampelune comptent pour la
Castille. La somme est exacte (**niveau 1**) et ne change aucune règle.

Les tables des puissances et des maisons, les seigneuries, la vue des
puissances, la puissance des lieux partagés et la terre sans État de chaque lieu sans
pays, avec les noms des terres, sont lues une fois par monde servi (`SourcesDesPays`),
sans jamais lire un maître. La publication copie le document des terres et des pays et ne le
refait que si le maître d'un bourg, un suzerain, un hommage ou les noms changent, avec la
date et le tick du jour : une prise ne refait que les pays, sous la même clé de
recalcul qu'avant. La table du pays de chaque lieu se garde avec ce document,
sous la même clé ; les habitants des pays, eux, sont du jour : ils se comptent
sur les habitants des lieux que la publication copie déjà pour `/lieu`. Les octets
naissent à la première lecture de `/terres` (`TerresDifferees`), puis restent ; ce
sont ceux du document entier aux clés triées. Le tick ne lit pas cette vue.

**Niveau 1 :** trait des contours de la carte figée, puissances et leurs noms,
maisons et villes avec leurs sources, pays de chaque cellule de la carte, que la
table des frontières décide, et suzerains déclarés. **Niveau 2, plausible :**
simplification à 1 km, approximation de dessin, tracé à l'intérieur d'une cellule
partagée, et la terre sans État d'une cellule ou d'un lieu sans pays, une région
nommée par sa raison, où les maîtres que l'histoire ne nomme pas (ceux du désert, des
Champs sauvages, des îles de l'Égée) restent des seigneurs plausibles sans être servis
comme des pays. **Niveau 3, pas simulé :** les effets de l'hommage hors de la guerre, et
les seigneurs plus petits que deux lieux, que la vue ne découpe pas, comme dans la
photographie.
Le dessin plus fin des cellules et de leurs lieux est servi à part : voir « La forme
des lieux, vue dérivée ». Les noms des fleuves, des mers, des régions et des sièges le
sont aussi : voir « Les noms de l'atlas, vue dérivée ».

## La forme des lieux, vue dérivée

`GET /formes` sert le contour de chaque cellule et celui de chacun de ses lieux :
`{crs, version, cells}`, avec `crs` = `EPSG:3035` et `version` celle de la carte
figée. `cells` est trié par `cell_id` ; chaque entrée porte exactement `cell_id`,
`contour` et `lieux`, et chaque lieu porte `rang` et `contour`, rangés par rang.
Un contour est toujours un `MultiPolygon` en mètres entiers, dont les anneaux
gardent le sens de la carte figée (extérieur horaire, trous trigonométriques).
Un contour se retrouve par (`cell_id`, `rang`) : aucune clé spatiale de plus n'est
créée, et rien ne se stocke dans le monde. Le calcul est dans `sim/formes.py`.

**Le bord entre deux cellules.** Les sommets de la carte figée sont arrondis au
mètre. Un sommet qui tombe à moins de `ACCROCHE_SOMMET_M` = 1,5 m d'un côté est
posé sur ce côté, chez toutes les cellules qui le portent ; une pointe de largeur
nulle née de cette accroche disparaît (78 sommets sur la graine 0, sans surface).
Un segment que deux cellules partagent est un segment terre-terre ; tout autre
segment est de la côte, ou le bord de la carte, et reste tel quel, sommet pour
sommet. Chaque segment terre-terre se brise en une ligne tirée par
`random.Random("bord-a-b-k")` (a < b, k le rang du segment entre elles), jamais par
l'aléa du monde : la même ligne sert aux deux cellules, à l'envers chez l'une. La
ligne est le graphe d'une fonction le long du segment, obtenue par subdivision
du milieu jusqu'à `PAS_BRISURE_M` = 1 500 m. Le premier écart vaut
`ECART_BRISURE` = 0,35 de la longueur, et chaque niveau le multiplie par
`AMORTI_BRISURE` = 0,6. La ligne reste dans un losange dont le segment est la
grande diagonale, de demi-largeur `RAPPORT_LOSANGE` = 0,2 de sa longueur.

**La sûreté.** Une ligne ne touche aucun autre côté de ses deux cellules (côte
comprise) ni aucune ligne déjà brisée, sauf en ses bouts. Elle ne fait passer de
l'autre côté ni une place de lieu ni un sommet : au droit d'un tel point, elle
s'en tient au plus à mi-chemin du segment. Sinon le losange se rétrécit de
moitié, au plus `ESSAIS_LOSANGE` = 6 fois ; au-delà, le segment reste droit. Un
bord dont aucun sommet ne s'écarte de son segment de plus de
`ECART_MIN_BRISE_M` = 100 m compte pour droit. Sur la graine 0, 17 segments sur
1 016 restent droits, tous de moins de 4 km. Un couple de cellules qui partage
un segment sans arête `land-land` dans l'adjacence (10383 et 10399, dont deux
sommets ne diffèrent que par les derniers bits) se brise comme les autres ; une
arête `land-land` sans segment commun est refusée en nommant ses deux cellules.

**Les lieux.** Dans le contour brisé de sa cellule, chaque lieu reçoit la terre
plus proche de sa place (`sim/places.py`) que de celle d'un autre lieu de la
cellule. Ce sont les régions des places, rognées par le contour : une île ou une
presqu'île sans place va au lieu dont la place est la plus proche, et un lieu peut
donc compter plusieurs morceaux. Les sommets des régions se calculent toujours de
la même façon (centre du cercle de trois places prises par rang, ou croisement
d'une médiatrice et d'un côté de la boîte), puis s'arrondissent au mètre. Le point
où un bord entre lieux coupe le contour est inséré dans le côté coupé, chez les
deux cellules qui le partagent : l'union des lieux est exactement le contour
servi, sans trou ni recouvrement. Les bords entre lieux se brisent comme ceux
entre cellules (graine `lieu-<cell_id>-<bouts>`, même sûreté), et le contour de
chaque lieu contient sa place. Un lieu qui se toucherait en un sommet se coupe en
anneaux simples.

**Quand et par qui.** Les contours suivent les places, qui suivent les ancres des
bourgs gardées au chargement : une conquête ne les change pas.
`formes_du_monde` les calcule une fois par processus pour la même carte et les
mêmes places. Le service lit les places sous le verrou du tick, puis calcule hors
de lui, à la première lecture de `/formes`, sous un verrou propre ; les octets
restent pour la partie. Le tick ne lit jamais cette vue. Une erreur de calcul
rend `500` avec `erreur`, sans arrêter le service. Le calcul n'emploie que
l'addition, la multiplication, la division, la racine et les tirages de
`random` : les mêmes octets sous Windows et sous Linux. Sur srv1914711, la carte
entière demande de 12 à 20 s selon la charge, et le document pèse 19 Mo.
`python3 -m forge` écrit le même document dans `formes.json`, et `carte.png` trace
ses frontières le long de ces contours.

**Ce que le contour n'est pas.** La surface d'un contour n'est pas une grandeur du
monde : le moteur donne à chaque lieu la surface de `lieux_de_cellule`, et le
contour n'en est que le dessin. Ni le tick, ni l'IA, ni une règle ne lisent un
contour.

**Niveau 1 :** la côte de la carte figée, que les contours suivent sans la bouger
(au mètre près, et à `ACCROCHE_SOMMET_M` près là où un sommet est accroché).
**Niveau 2, plausible, jamais sourcé :** le tracé de chaque bord brisé et le
contour de chaque lieu. **Niveau 3, pas simulé :** les fleuves, que les contours ne
suivent pas, faute de tracé dans le monde. Les noms et la place des fleuves sont
servis à part, sans que le monde les lise : voir « Les noms de l'atlas, vue dérivée ».

## Les noms de l'atlas, vue dérivée

`GET /atlas` sert `{crs, version, fleuves, mers, regions, sieges, sieges_en_ville,
cours, lacs}` : `crs` = `EPSG:3035`, `version` celle de la carte figée, et tous les
points en mètres entiers. La provenance des noms est `data/atlas-1400.json`, où
chaque ligne cite sa source publique (l'article et son URL) ; celle des eaux est
`data/eaux-1400.json`. Le calcul est dans `sim/atlas.py`.

**Un fleuve** est une ligne de points `{lat, lon}` en degrés, de sa source à sa
mer, d'au moins `POINTS_MIN_FLEUVE` = 2 points, chacun un lieu de ses rives. Il
est servi `{nom, lignes}`, une ligne de points `{x_m, y_m}` (deux pour le Nil).
L'atlas en nomme onze (Loire, Seine, Rhône, Rhin, Danube, Elbe, Pô, Èbre, Tage,
Vistule, Dniepr), de 7 à 13 points chacun. Le monde n'a le cours que d'un
fleuve, le Nil : il reste dans `nil-cours-1400.json`, seule source de son tracé.
L'entrée du Nil de l'atlas n'a aucune coordonnée ; elle renvoie à ce fichier
(`trace_dans`) et n'ajoute que l'ordre des points le long des deux bras du delta
(Rosette, Damiette), par leurs identifiants. Le Nil sert ses onze points, ni
plus ni moins, et son cours part du Caire : la vallée au sud reste hors de la
carte, comme dans « Le cours du Nil, vue dérivée ».

**Une mer** et **une région** sont chacune un nom et un point `{nom, x_m, y_m}` :
un point de lecture du nom, jamais une frontière ni une surface. L'atlas nomme
19 mers (Méditerranée, Atlantique, mer du Nord, Baltique, mer Noire, Adriatique,
mer Égée…) et 70 régions (Aquitaine, Lombardie, Bohême, Anatolie…). Le point de
chaque région est choisi dans la carte figée : une région dont le centre tombe
hors de la carte y est nommée par un lieu qui s'y trouve.

**Un siège** est servi `{nom, maison, x_m, y_m}` : le nom du siège de chaque
maison du registre (`charger_registre_maisons`) placée sur la carte, quand ce
nom n'est pas celui d'une ville de `villes-1400.json` ; la ville est déjà
nommée par la carte. Sur la graine 0, 78 sièges, dont Biskra, Bar-le-Duc,
Mistra, les capitales de quatre pays neufs de l'Ouest (Bourges, Moulins, Foix,
Lectoure ; Orléans, Angers et Bordeaux sont déjà des villes), et les capitales et
sièges des princes d'Empire, du Nord et de l'Est (Munich, Wittenberg, Meissen, La
Haye, Bonn, Aschaffenbourg, Cadolzbourg, Vilnius, Varsovie, Buda…), et ceux des pays
neufs d'Italie, de l'Adriatique, de l'Égée et de la Tripolitaine (Oristano, Rimini,
Raguse, Antivari, Ioannina, Agios Georgios, Naxos, Tripoli), d'Irlande (Dungannon, Donegal, Sligo, Ennis,
Gowran, Tralee), et des voisines de la Savoie (Annecy, Sion, Saluces, Chivasso) ; Bologne, Padoue, Prague,
Cologne et les autres villes de `villes-1400.json` sont déjà nommées. Leur position est celle de `sieges_des_maisons`. Une maison hors carte
(Saraï, Venise) et les maisons plausibles, dont le siège est un identifiant
synthétique, n'en servent aucun. Le fichier des villes ne bouge pas : y ajouter
Biskra déplacerait des bourgs et changerait des noms de lieux.

**Un siège en ville** est servi `{maison, ville, cell_id}`, trié par maison : le
siège placé d'une maison du registre qui est, lui, une ville de `villes-1400.json`
(Florence, Gênes, Liège, Bologne…). La ville n'est nommée qu'une fois ; cette ligne
dit seulement de qui elle est le siège, pour que la carte y pose ses armes. Chaque
maison placée est dans l'une des deux listes et une seule ; sur la graine 0, 25 le
sont en ville.

**Un cours d'eau** est servi `{nom ou null, points_m, largeurs_m}` : ses points à
plat (x puis y), de l'amont vers l'aval, et sa largeur dessinée à chacun. **Un lac**
que la carte figée ne découpe pas est servi `{nom ou null, niveau_m, points_m}`. Un
cours finit à la mer, dans un lac ou dans un autre cours, et ne maigrit que là où un
bras le quitte : un test le juge sur la carte entière. Le fichier est tiré une fois de
sources publiques par `3d/local3d/carte/fabriquer.py`, et `charger_eaux` refuse, en les
nommant, une date, une projection, un point, une largeur ou un niveau faux. Ce
sont des images de la carte : ni l'eau d'une terre, ni une route, ni un port ne les
lit, et l'eau du monde reste celle de « Le cours du Nil, vue dérivée » et des cellules.

**Les chefs-lieux.** `data/chefs-lieux-1400.json` donne le chef-lieu de chaque terre que ni un siège ni une ville de `villes-1400.json` ne nomme : `chefs_lieux`, une ligne `{cell_id, nom, lat, lon, source}` par cellule, en degrés WGS84, la source citant l'article et son URL ; et `sans_ville`, `{cell_id, region, raison}`, les terres où l'histoire ne nomme aucune ville en 1400 (ergs, steppes vides, îlots, le fond du Zuiderzee) ; `region` nomme la terre avec son article (« le Souf », « l'île de Jura »), elle est unique et n'est jamais le nom d'un chef-lieu. Là où les frontières nomment des villes (villes de partage, villes témoins), le chef-lieu est l'une d'elles, recopiée avec ses coordonnées et sa source, et dans une cellule partagée il est du pays du bourg. Sinon c'est la ville principale de la cellule en 1400 : capitale régionale, évêché, siège comtal, ville à charte, port. Le nom est le nom français d'usage quand il existe (Cracovie, Dantzig, Salonique), sinon celui qu'emploie un atlas de 1400 quand il diffère tout à fait de l'actuel (Königsberg, Smyrne), sinon le nom courant. `charger_chefs_lieux` lit le fichier une fois par chemin et rend une vue immuable ; il refuse, en nommant la cellule, une clé de trop ou absente, une date autre que le 1er janvier 1400, un texte vide, une source sans URL, une coordonnée non finie ou hors bornes, une cellule décidée deux fois (même à la fois nommée et sans ville), un nom présent deux fois, et une région vide, sans article, présente deux fois ou qui est le nom d'un chef-lieu. La règle du bourg refuse une ligne dont le point tombe hors du polygone de sa cellule, une ligne ou une déclaration pour une terre déjà nommée par un siège ou une ville, et une terre de la carte ni nommée ni déclarée ; un monde d'épreuve qui n'a qu'une part des terres laisse de côté les lignes des autres. La règle juge le fichier contre les sièges du registre et les villes de `villes-1400.json` placées sur la carte du monde (`noms.attribution_livree`), quel que soit le jeu de villes qui a amorcé ses populations : un monde d'épreuve amorcé sans villes, ou avec d'autres villes, se charge donc et ses terres portent les noms du monde livré ; le monde livré reprend sa propre attribution sans la recalculer. Le contrôle des polygones (9 ms sur srv1914711) se fait une fois pour la carte et le fichier d'une partie : une prise de bourg qui refait les noms ne le refait pas ; `noms_depuis_monde` entier prend 10 ms quand les noms des lieux sont gardés (voir « Les lieux d'une cellule, vue dérivée »). Le point d'une dizaine de villes côtières ou insulaires, qui tombait en mer sur le contour grossier de la carte, est déplacé de 1 à 4 km dans sa terre (**niveau 2**). Le fichier place le bourg qu'il nomme, au point du chef-lieu (« Les lieux d'une cellule, vue dérivée ») ; ni la population ni le tick ne lisent un chef-lieu, sinon par les distances entre les lieux, que suivent les convois. Les sièges servis par `/atlas` ne changent pas.

**Ce que la place doit tenir.** Le pas de la carte est le côté d'une cellule de
surface moyenne (105,8 km sur la graine 0). Chaque fleuve part d'une cellule de
terre et finit à moins d'un pas de la côte, jugé par une sonde (`DIRECTIONS_DE_SONDE`
= 16 directions sur `ANNEAUX_DE_SONDE` = 4 couronnes d'un pas) ; le point d'une mer
n'est dans aucune cellule mais dans le cadre de la carte (une mer dont le centre
tombe au-delà de ce que la carte montre, comme l'Atlantique ou la mer Noire, est
nommée par un point en mer qui s'y trouve), celui d'une région dans une cellule. Aucun nom n'est en
double, ni entre fleuves, mers, régions et sièges, ni à la casse près. Une table
vide, une source absente, une coordonnée hors bornes, une projection autre que
`EPSG:3035` et toute place fausse sont refusées en nommant la ligne
(`AtlasInvalide`) ; l'atlas ne devine rien.

**Quand et par qui.** Les octets de `/atlas` sont calculés à la première lecture,
sous un verrou propre, puis restent pour la partie. Ils ne lisent que les tables
de 1400 et la carte figée, jamais un maître, un stock ni un tick : une prise de
bourg ne les change pas, et le service ne prend pas le verrou du tick pour les
calculer. Le tick ne lit jamais cette vue. Une erreur de calcul rend `500` avec
`erreur`, sans arrêter le service. Rien ne se stocke dans le monde, et aucune règle,
ni l'IA, ne lit un nom de l'atlas. La carte d'Unity la lit une fois (`ClientAtlas`,
`AtlasDeCarte`) : elle dessine dans son sol les cours et les lacs servis, et écrit en italique
les noms des fleuves, des mers et des régions à leur place servie, sans rien en calculer.

**Niveau 1 :** les noms et les places, justes dans les grandes lignes, d'après les
coordonnées publiques des articles cités ; le Nil et ses sources ; le tracé des cours
d'eau et des lacs dessinés, celui d'aujourd'hui à un ou deux kilomètres près. **Niveau 2,
plausible :** la ligne d'un fleuve nommé joint des lieux de ses rives par des segments
droits, la largeur dessinée d'un cours suit un débit plausible, jamais mesuré, et le
point d'une mer ou d'une région est un point de lecture ; la sonde de la côte est un
contrôle, pas une mesure. **Niveau 3, pas simulé :** les frontières des régions, les
bras et les méandres de 1400, le débit des fleuves, le bassin versant.

## Le paysage, vue dérivée

`GET /paysage` sert ce qui couvre la terre de chaque lieu et ce qui y est bâti, au
tick publié : `{tick, date, couverts, jours_des_temperatures, cell_count, cells}`.
Le calcul est dans `sim/paysage.py`, ses chiffres dans `data/paysage.toml`. C'est
une image du monde : rien ne s'écrit sur lui, et ni la récolte, ni la marche, ni le
champ d'une bataille, ni l'IA ne relisent ces parts.

**Une cellule** porte `pluie_mm_par_an`, `temperatures_c` (la température ordinaire
de `normale_c` aux douze `jours_des_temperatures`, le milieu de douze parts égales
de l'année), leur moyenne et `culte`, la religion de la puissance qui la tient en
1400 : une conquête n'abat ni ses églises ni ses mosquées.

**Un lieu** porte `rang`, sa place `x_m, y_m`, `nom` (son vrai nom, ou `null` : une
désignation comme « campagne de… » n'en est pas un), `sorte`, `chateau`, `maisons`,
`couvert` et `etats`.

- **La sorte.** `ville` : une ville de `villes-1400.json` ou le siège d'une maison
  que l'histoire nomme ; `bourg` : un autre lieu qui a un vrai nom, ou le rang 0 de
  sa cellule ; `village` : le reste. `chateau` : une maison y a son siège.
- **Les maisons** que l'on en dessine suivent ses habitants, en ligne droite d'un
  point de `maisons.points` au suivant : 3 pour 60 habitants, 8 pour 500, 34 pour
  10 000, 120 au plus. Un lieu vidé de moitié en perd au moins une.
- **Le couvert** est la part de `champs`, `pres`, `bois`, `landes`, `marais` et
  `roche` dans sa terre, en millièmes entiers qui font mille (les plus forts restes
  reçoivent l'arrondi). La roche et le marais sont à la classe de relief servie.
  Les champs sont au plus ceux que la récolte compte (`_facteurs_de_la_carte` :
  relief, part cultivée, eau) ; ses gens en labourent `1 − (1 − part_labouree)^(d/n)`,
  où `d` est leur densité et `n` ceux que ces champs nourrissent : une terre que ses
  gens quittent perd toujours des champs. Les prés suivent les bêtes de ses habitants
  (`hectares_par_habitant`), tant que l'eau tient l'herbe ; le bois prend ce que la
  pluie et le froid lui laissent, moins ce que les gens ont abattu ; la lande est le
  reste.
- **Les états** (`siege`, `chantier`, `incendie`) se lisent au bourg de la cellule :
  un siège ouvert, un bâtiment de province, une ville dessinée ou un plan en
  chantier, un incendie de moins de `jours_d_un_incendie` jours.

Une cellule porte aussi `batis` : les natures de ses bâtiments de province achevés, dans
l'ordre des données (`batis_du_monde`). La carte y lit ce qu'elle dessine au pied du bourg.

**Quand et par qui.** La terre des cellules se lit une fois par monde, le bâti ne se
relit que si un nom ou un siège a changé ; le tick publié ne fait que copier les
habitants et les états, et le document se calcule à sa première lecture, hors du
verrou du tick. La carte d'Unity (`ClientPaysage`) peint le sol, sème les champs et les
bois, et bâtit chaque lieu d'après lui.

**Niveau 1 :** la place des lieux nommés, la pluie et la température, celles de la
carte figée. **Niveau 2, plausible :** les parts du couvert, le compte des maisons, la
sorte des lieux sans nom. **Niveau 3, pas simulé :** l'assolement, l'essence des bois,
le défrichement comme un geste.

## Les armes des pays, vue dérivée

`GET /armes` sert `{armes: [{pays, blason, ecu}]}` : les armes que portait vers 1400
la maison ou l'institution qui tient chaque pays, son blason en toutes lettres et
l'écu à dessiner. La table est `data/armes-1400.json`, sa lecture `sim/armes.py`. Un
pays dont les armes ou les émaux ne sont pas sûrs n'a pas de ligne : la vue lui laisse
un écu uni. 82 pays sur 107 en ont une.

**Un écu** est `{partition, emaux, nombre, pieces, quartiers, sur_le_tout}`. Une
partition de `PARTITIONS` (plein, fascé, bandé, fuselé, points équipolés) a ses émaux,
parmi les sept de `EMAUX`, puis ses pièces, de la première posée à la dernière : les
unes sont des formes de l'écu (`PIECES`), les autres des meubles (`MEUBLES`), avec leur
nombre, leur place (`PLACES`) et le côté qu'elles regardent (`contourne`). Une partition
de `A_QUARTIERS` (écartelé, écartelé en sautoir, parti, coupé) a les siens, dans l'ordre
du blason ; un écartelé qui n'en a que deux les répète. `sur_le_tout` est un petit écu
posé au cœur du grand, ou `null`.

Chaque ligne nomme son pays comme `/terres` le sert et répète son nom, qui doit être
celui de sa table ; `reperes` dit d'où elles viennent et ce qui en est laissé de côté.
Un mot que la vue ne saurait pas dessiner est refusé en nommant la ligne
(`ArmesInvalides`). Le document se lit une fois pour la partie ; ni le tick, ni l'IA, ni
une règle ne le lisent. La carte d'Unity (`ClientArmes`, `Blasons`) en peint l'écu des
capitales, du bandeau et des fenêtres, et la bannière des armées.

**Niveau 1 :** les armes, justes dans les grandes lignes. Les écus composés sont réduits à
leurs quartiers principaux.

## Les maisons servies, vue dérivée

`GET /jouables` donne `{"tick", "date", "jouables": maisons_jouables(monde)}` sous
`verrou_tick` : les maisons dont la ville est bâtie en 3D en tête, dans l'ordre de
leur donnée, puis les seigneuries de départ par numéro, les grandes maisons, les
vassaux nommés et les petits seigneurs ; ni institution, ni maison sans lieu.

Chaque entrée garde `id`, `nom`, `sorte` et `lieux`, et porte :

- `pays` `{id, nom}` : le pays de la maison, par la règle des terres, sur la chaîne
  de la maison et la puissance du lieu de son siège (`pays_des_maisons`) ; un seigneur
  plausible d'une terre sans État a pour pays cette terre, jamais lui-même ;
- `regne` : les pays où elle est la maison régnante (Luxembourg : Saint-Empire et
  Bohême ; Wittelsbach-Straubing : Hollande et Hainaut ; une terre de départ :
  elle-même ; Valois-Bourgogne et un seigneur d'une terre sans État : aucun) ;
- `siege` `{nom, lieu, cell_id}` : `nom` est celui du registre, sourcé (Pampelune,
  Dijon), `lieu` le nom servi du lieu ; un petit seigneur n'a que le nom servi ;
- `suzerain` `{id, nom, pays}`, ou `null` : `pays` est celui au titre duquel le
  suzerain la tient (Wurtemberg relève de Luxembourg au titre du Saint-Empire, un
  seigneur de Hongrie de Sigismond au titre de la Hongrie). Une maison racine qui règne sur un
  pays dont la table déclare un suzerain sert la tête de ce pays suzerain, sans
  entrer dans le registre (Valois-Bourgogne relève de Valois au titre de la France,
  Gediminides de Jagellon au titre de la Pologne). Un prince d'Empire n'a pas de
  suzerain : son `ensemble` se lit dans la fiche du pays de `/terres` ;
- `ville` `{batie, scene, raison}` : `batie` dit si la capitale a une ville bâtie
  en 3D, `scene` la scène Unity, `raison` pourquoi elle n'en a pas ; le siège d'un petit seigneur, quand il est
  une désignation, n'y est jamais appelé ville : il prend son article et son propre modèle (« le siège de ce
  seigneur, la campagne de Borgund, au nord-ouest, n'est pas encore bâti en 3D », `noms.avec_son_article`).

Le `nom` d'un petit seigneur vient des noms servis, non de son identifiant. La
liste des capitales bâties est `data/villes-3d.json` (`sim/villes_3d.py`) : les
maisons dont la ville existe en 3D, avec leur scène, et les deux modèles de la raison
donnée aux autres : `raison_sans_ville` pour un siège qui porte un nom de ville, `raison_sans_ville_designee`
pour un siège désigné ; un modèle absent, vide ou sans `{siege}` est refusé en nommant son champ. C'est un fait de la vue, pas une règle du monde : le moteur ne
vérifie pas que la scène existe, un test vérifie que les scènes existent et que
les maisons sont exactement celles de `TerresAvecKit.Scenes`. `grande-12` (la Savoie,
Chambéry) et `seigneurie-6` (Biskra) y figurent. Leur ordre est celui où le jeu les
conseille, et celui où la raison des autres les nomme : « seules Chambéry et Biskra le
sont » (`sieges_batis`). Le tick ne lit ni cette vue ni cette donnée.

`GET /maisons` donne le registre complet trié par identifiant : nom, sorte,
suzerain, siège (`cell_id`, `rang`, ou `null` hors carte) et nombre de lieux
tenus. `GET /maison?id=X` donne sa fiche : identité, siège nommé et point
identique à `/lieu`, couples des lieux tenus triés, part, panier du grenier,
`flux_30j`, `absents`, tick et date. Un identifiant inconnu reçoit `404` ;
un paramètre absent, vide ou répété reçoit `400`, sans modifier le monde.
La photographie réutilise `document_de_maison` pour le joueur et son suzerain.
Elle n'a ni les sources ni le chef : `avec_les_sources` les ajoute à la seule
réponse de `GET /maison`. `/maisons` ne les porte pas.

`GET /maison` dit d'où l'on sait ce qu'il sert :

- `source` : le texte de la maison dans sa table. Pour une grande maison, sa ligne
  de `puissances-1400.json`. Pour une institution, la source de son ancre de siège.
  Pour une seigneurie de départ, sa ligne de `seigneuries-1400.json`. Un seigneur
  plausible a `null` et sa raison dans `absents["source"]`.
- `chef` : `nom`, `naissance` (`valeur` et `precision`, ou `null`) et `source`
  (`url` et `fait`, ou `null`), lus dans les personnes du monde publié. Un chef
  plausible a un nom et pas de source. Sans chef connu, `chef` vaut `null` et
  `absents["chef"]` dit la lacune du catalogue.
- `branche_de` : `{id, nom}` de la grande maison dont un vassal nommé est une
  branche, `null` pour toute autre maison.
- chaque entrée de `lieux` porte `source` : d'où l'on sait à qui est le lieu. Au
  domaine d'une seigneurie de départ, sa source. Dans une cellule partagée, la source de sa ville de partage la plus proche. Ailleurs,
  celle du pays de sa cellule. Sur une terre sans État, la raison de cette terre.

La source d'un lieu est celle du 1er janvier 1400. Un lieu conquis depuis la garde :
elle ne dit rien de son maître nouveau. Les sources se lisent une fois par monde
servi, avec les tables des pays ; le tick ne les relit pas.

`MatiereMaisons`, dataclass gelée de `sim/maisons_servies.py`, copie les parts,
chaque panier et les sommes des flux à la publication dans `EtatPublie`.
Les cinq kilos sont accumulés sur les jours de la fenêtre, colonne par
colonne, dans le même ordre des jours que `flux_de_maison` et depuis le même
zéro entier, sans arrondi ni sommation compensée (`sum` et `math.fsum` ne
rendraient pas les mêmes octets). Sans route, les cinq
zéros sont une mesure. Les départs et arrivées somment les mouvements des
lieux actuellement tenus : `partis_personnes` et `arrives_personnes` comptent
des personnes, jamais des foyers. Aucun tick ne lit cette vue.
La même passe copie les salaires dans `MatiereMaisons.salaires` : la fiche ajoute
`flux_30j.salaires_payes_kg`, sans arrondi, seulement pour un payeur dans la fenêtre.
L'absence signifie aucun salaire enregistré depuis l'ouverture dans cette fenêtre,
sans prétendre mesurer avant le démarrage ; après expiration, le champ disparaît.

Les octets des fiches et de la liste sont produits à leur première lecture,
puis conservés dans `EtatPublie.octets_maisons`, initialement vide. Le verrou
propre `verrou_maisons` protège ce cache ; une lecture ne prend jamais le
verrou du tick. Une modification du monde vivant ne change donc pas une
fiche du tick déjà publié, même avant sa première lecture.

Les lieux, les plans, les occupations, les guerres et les terres suivent la même
règle : leurs documents sont copiés à la publication, dans le même appel à
`_construire_etat`, et leurs octets naissent à la première lecture
(`OctetsDifferes`, `DocumentDiffere` et `TerresDifferees`, qui ne gardent ni
serveur ni verrou), puis restent. Un tick ne sérialise que `/monde`, l'IA et
les modificateurs.

Un siège hors carte porte le nom du registre, des coordonnées nulles et sa
raison `hors_carte` dans `absents["siege"]`. Un nom plausible manquant, une
part ou un grenier absent valent `null`, avec une raison dans `absents` ;
celle du nom précise la cellule. Un panier vide et zéro lieu restent des
mesures. Les noms historiques viennent du registre (**niveau 1**) ; ceux
des maisons plausibles viennent du bloc de noms de leur cellule. L'existence
d'un petit seigneur est de **niveau 2** (plausible, jamais sourcée) ; son nom
est une désignation « Seigneur de <lieu de son siège> » qui ne prétend rien,
jamais un nom de maison inventé. Deux petits seigneurs ne portent jamais le même
nom, et `/maisons`, `/maison` et `/jouables` les servent avec leur sorte `plausible`.

Mesures sur srv1914711 au tick 35, graine 0, premier départ, part 0,25,
médianes de neuf appels en pause : matière non construite
(aucun coût), `_construire_etat` **103,22 ms** ; avec la matière,
`matiere_des_maisons` **33,31 ms**, `_construire_etat` **135,85 ms**.
`test_mesure_matiere_et_publication` (marque `chronometre`) reproduit ces mesures.

## Les lieux d'une cellule, vue dérivée

La surface `area_km2` d'une cellule de la carte se partage en lieux. Leur
nombre est `max(1, floor(area_km2 / SURFACE_KM2_PAR_LIEU))`, avec
`SURFACE_KM2_PAR_LIEU = 1000.0`. Chaque lieu a pour identité le couple
(`cell_id`, `rang`), des rangs 0 à `n − 1` ; **le rang 0 est le bourg**. Aucun
identifiant spatial supplémentaire n'est stocké.

Chaque rang supérieur à 0 reçoit `q = floor(area_km2 / n)` kilomètres carrés.
Le bourg reçoit le reste, `area_km2 − (n − 1) × q` : il est au moins aussi
grand que les autres. Ce reste est une soustraction exacte tant que la surface
de la carte est sous 2⁵³ km² ; les surfaces des lieux rendent ainsi celle de
la cellule au bit près, sans l'arrondi d'un partage égal par division.

La vue refuse une surface absente, booléenne, textuelle, non finie, nulle ou
négative en nommant sa cellule. Elle refuse aussi une constante non finie ou
inférieure à 1 km². Elle est pure, recalculée à chaque consultation hors de
`sim.model`. Le tick lit surfaces, habitants et paniers pour limiter la
distribution intérieure ; chaque maillon tient ses écritures locales.

Ce découpage est de **niveau 2** : le nombre de lieux et leur surface sont
plausibles, jamais sourcés. Le bourg est celui de « Ce qu'est une ville, à
l'échelle d'une cellule », vu ici par sa surface et sa part des habitants ; il
loge tous les non-paysans à l'amorçage. Les gens des villes nommées, paysans
à l'amorçage A, restent répartis selon les surfaces.
Les chemins limitent la distribution alimentaire intérieure décrite ci-dessous.
La place d'un lieu est une vue dérivée (`sim/places.py`), et sa forme une vue de
dessin (`sim/formes.py`, voir « La forme des lieux, vue dérivée ») : ni l'une ni
l'autre n'est une grandeur du monde. La surface d'un lieu reste celle de
`lieux_de_cellule`, jamais celle de son contour. Le lieu où siège
une maison hors du bourg est posé au point de sa ville (« Le siège hors du bourg »).
**Les villes sourcées** (`places.villes_posees`, **niveau 1**) se posent à leur point avant tout tirage, dans l'ordre où
elles nomment les lieux (ci-dessous). Un bourg qui n'a pas de siège va au point de la ville dont il porte le nom : la
ville sourcée (Aoste, Berne, Besançon), sinon le chef-lieu de `data/chefs-lieux-1400.json` (York, Messine, Varna). Les 430
bourgs que ce fichier nomme sont ainsi à leur point. Le nom passe avant la taille : la ville de Tolède tombe dans la terre
de Salamanque, et ne place pas son bourg. Seuls les bourgs des 50 terres déclarées sans ville gardent leur centroïde, ou un
point intérieur. Les autres villes prennent les rangs qui
suivent les sièges hors du bourg, puis le reste des lieux se tire, à l'écart minimal de tous. Une ville ne se pose pas,
et ne nomme alors aucun lieu, dans trois cas : son point est hors du polygone de sa cellule ; il est à moins de l'écart
minimal (`ECART_MIN_ENTRE_LIEUX`, environ 16 km) d'un lieu déjà posé, car deux lieux de mille kilomètres carrés ne se
superposent pas ; tous les lieux de la cellule sont pris. Une ville dont un bourg ou une ville d'avant porte déjà le nom ne
se pose pas non plus. Sur la graine 0, 292 villes se posent ainsi hors des bourgs et des sièges, et 22 cèdent à une voisine
trop proche (Nuremberg à Cadolzbourg, Pise à Lucques, Fribourg à Laupen, Rumilly à Annecy) ; aucune n'est hors de sa cellule
ni sans lieu libre. Fès, Gênes, Angers et Belgrade ont deux points sourcés, de 1,4 à 4,4 km l'un de l'autre, selon la table :
leur bourg est au premier. Rien n'est stocké : la vue se recalcule.
Les noms sont une vue pure `sim/noms.py` hors du tick. Le nom du bourg est celui de toute la terre, à l'infobulle comme à la fiche. **Niveau 1**, il est sourcé (`bourgs_historiques`) : le siège de la maison qui prend le bourg (`frontieres.maison_du_bourg` : la première seigneurie par identifiant, sinon la première grande maison ou institution) ; sinon la ville de `villes-1400.json` placée dans la cellule, de plus forte population historique, puis nom croissant, dont aucun siège ne nomme déjà une autre terre (Tolède, dont le siège et la ville tombent de part et d'autre d'un bord, ne nomme que la terre de son siège) ; sinon le chef-lieu de la cellule dans `data/chefs-lieux-1400.json` (voir « Les noms de l'atlas, vue dérivée »). La ville qui nomme une terre est toujours une ville de `villes-1400.json`, même dans un monde amorcé avec d'autres villes. Sur la graine 0 : 116 terres par un siège ou une ville, 430 par leur chef-lieu, 50 déclarées sans ville. Une terre déclarée sans ville porte sa région (`region` de `data/chefs-lieux-1400.json`), l'initiale en capitale : « Le Souf », « L'île de Jura ». Une région n'est pas un nom de ville : elle désigne la terre sans rien prétendre. Deux terres ne portent jamais le même nom, à la casse près.
Les autres lieux (rang 1 et plus) suivent `noms.noms_des_lieux`. **Niveau 1** : chaque ville sourcée, dans cet ordre, les sièges du registre (par identifiant), les villes de `villes-1400.json` (population historique décroissante, puis nom), les villes de partage de la table des frontières (par cellule, dans l'ordre déclaré) et ses villes témoins (par nom), nomme le lieu de sa cellule posé à son point ; une ville sans lieu à son point n'en nomme aucun. La cellule est celle du siège, celle où la ville est placée, celle que déclare le partage ou, pour un témoin, celle dont le polygone contient le point. Ce lieu prend le nom de la ville s'il n'est pas le bourg, s'il n'a pas déjà sa ville et si aucun lieu du monde ne porte ce nom, à la casse près. Les autres lieux se **désignent**, sans prendre de nom : « campagne de <province>, <position> ». La province est le nom de la terre, ou sa région, avec élision et contraction (« campagne d'Almería », « du Mans », « du Souf », « de l'île de Jura »). La position se voit depuis la place du bourg, et monte d'un degré pour les lieux qu'elle ne distingue pas encore : la direction en huit (« au nord-est ») ; puis la distance en kilomètres et la direction en huit (« à 14 km au nord-est ») ; puis en seize (« à 112 km au nord-nord-ouest ») ; puis la distance au dixième de kilomètre (« à 111,6 km au nord »). Deux lieux qu'aucun degré ne distingue sont refusés en nommant la cellule. Les directions se décident par comparaison de pentes, sur les tangentes des bornes des secteurs calculées par racines carrées, et la distance par une racine carrée : aucune trigonométrie, les mêmes octets sous Windows et sous Linux. Sur la graine 0, des 6 023 lieux hors des bourgs, 297 portent une ville, 647 se désignent par la direction, 5 059 par la distance et 20 au dixième de kilomètre. Aucun nom ne nomme deux lieux, à la casse près, et aucun n'est un nom des listes `lieux` de `data/noms-1400.json` : ces listes ne nomment plus aucun lieu, elles gardent les noms qu'on ne sert jamais (les captures d'Unity les guettent à l'écran) ; Altdorf, chef-lieu d'Uri et ville témoin, en est sortie.
Une maison plausible se nomme « Seigneur de <lieu de son siège> » (`noms.nom_de_seigneur`, « Seigneur » étant la constante `SEIGNEUR`), d'après le nom servi du lieu de sa cellule `cell_id` et de son rang `rang`, jamais d'après une liste : une ville passe par l'élision et la contraction de « de » (« Seigneur de Saint-Dizier », « d'Orléans », « du Mans »), une désignation prend « de la » (« Seigneur de la campagne de Bar-le-Duc, au nord-est »), et le bourg d'une terre déclarée sans ville prend sa région telle qu'écrite dans `data/chefs-lieux-1400.json`, article en minuscule (« Seigneur du Souf », « Seigneur de l'île de Jura »). Les listes `maisons` de `data/noms-1400.json` ne nomment donc plus rien : `charger_noms` les valide toujours, elles gardent les noms qu'on ne sert jamais. Seul le prénom du chef plausible vient encore de l'aire de langue de la cellule de son siège : la première règle applicable lit puissance, religion dans la table des puissances et position du centroïde ; sans puissance, les règles géographiques déclarent puissance et religion absentes. Une absence de règle est refusée.
Le bloc frère `noms = {"lieux": [{"rang": R, "nom": N}], "maisons": {IDENTIFIANT: {"nom": N, "prenom_chef": P, "sorte": S}}}` est identique dans la photographie et `/lieu`. Les maisons suivent leur fiche et leur rang initial, jamais le lieu consulté ; `sorte` est celle du registre ; les historiques gardent leur nom et un prénom `null`, absence déclarée.
Les noms des lieux ne lisent aucun maître : ils se gardent pour la partie (`noms._lieux_nommes`, jugés par identité de la carte, des villes, des places et des chefs-lieux, et par valeur des cellules et des sièges du registre), et une prise ne refait que les fiches des maisons ; `noms_depuis_monde` prend alors 10 ms sur srv1914711, 40 ms la première fois. Le chargement passe aux noms les places de ses lieux, et le service celles qu'il garde (`_places_des_lieux`). Seuls version des listes, règles ou chefs-lieux, données historiques, table des frontières, puissance/religion/position, places ou découpage changent les noms ; graine, tick, population, faim, maître consulté et ordre des dictionnaires sont sans effet à carte, tables et rangs identiques.

### Ce que porte un lieu

`EtatDeLieu`, dataclass mutable de `sim.model`, porte exactement `rang`,
`population`, `stocks`, `dette_alimentaire_kg` (flottant, défaut `0.0`),
`duree_faim_ticks` (entier, défaut `0`), `mortality_remainder` et
`natalite_remainder` (flottants, défaut `0.0`), puis `maitre` (identifiant de maison,
défaut `None`). Pour les états manuels, `None` déclare une donnée absente :
aucune maison n'est devinée. Dans `World.charger`, tout lieu chargé reçoit
un maître présent dans le registre complet, historique et plausible.
La liste `Cell.lieux` rattache ces états
à leur cellule : aucun `cell_id` recopié ni `lieu_id`. La surface reste celle de la
vue `lieux_de_cellule`, jamais une deuxième donnée stockée.

La règle unique `partager(total, poids)` utilise le **plus fort reste** : les
parts exactes sont mises au plancher, puis les unités entières restantes vont
aux plus grands restes, à égalité au plus petit rang. Les rangs supérieurs à
zéro gardent des entiers ; le bourg reçoit `total − somme(des autres parts)`.
Cette soustraction conserve la fraction de kilogramme, et la somme retrouve
le total de la cellule **au bit près**. Les totaux et poids négatifs, booléens
ou non finis et une somme de poids nulle sont refusés par `LieuxInvalides`.
Chaque jour, le grain qui reste après le repas se range sur les restes des lieux :
le total est alors, à un arrondi près, la somme de ses poids. Les parts se lisent
dans ce cas sur les poids eux-mêmes (`_parts_voisines`), tant que cet arrondi ne
peut pas changer l'ordre des restes ; sinon elles se calculent en entiers. Les
deux chemins rendent les mêmes parts.

À l'amorçage seulement, `amorcer_lieux`, appelée par `World.charger`, lit une
fois les métiers par `lire_habitants_par_metier` de `sim.model`. Le compte
`P` de `METIER_PAYSANS` vaut zéro si ce métier est absent ; tous les autres
habitants, `M = population − P`, sont non-paysans. Les paysans se partagent
entre tous les lieux, bourg compris : `parts = partager(P, surfaces)`.
Le bourg (rang 0) reçoit `parts[0] + M`, chaque autre rang reçoit `parts[r]` :
la somme retrouve exactement la population. Des métiers non calculés (`-1`,
cellule construite sans métiers) déclarent tout le monde paysan,
`P = population`. Chaque marchandise garde `partager(total, surfaces)`, sauf
la nourriture de l'amorçage dans le monde chargé : `World.charger` la remplace
aussitôt par la soudure de chaque lieu, à proportion de ses habitants
(« Stock alimentaire initial »).

Avant l'extraction, `repartir_sur_les_lieux` reprend les seules écritures
extérieures faites sur la cellule hors du tick. Elle ne lit jamais les métiers et compare chaque somme au total actuel de
la cellule : déjà d'accord, elle ne bouge pas ; sinon, le contenu actuel donne
les poids. Quand tous les lieux sont à zéro, les surfaces donnent les poids.
Une marchandise absente de la cellule disparaît de tous ses lieux : l'absence
n'est pas zéro. Une écriture sur la cellule hors du tick est suivie de même.
L'extraction accorde uniquement les métaux qu'elle a sortis,
à proportion du contenu actuel (surfaces si tout est nul). Production,
commerce, consommation et démographie tiennent leurs propres écritures locales.
Le résidu numérique est corrigé au bourg sans repondérer les lieux ; aucun
partage général après migration ne redistribue importations ou arrivants.

Une cellule construite à la main avec une liste vide reste sans lieux ; le
tick ne lui en invente pas. La dette et la faim partent à zéro dans chaque lieu,
comme dans sa cellule. Les reports de mortalité et natalité sont locaux ;
celui de migration reste cellulaire. Les deux reports locaux figurent dans
la sérialisation canonique de l'empreinte, sans ajout à la photographie ni à `/lieu`. Ce partage est de **niveau 2**, plausible, jamais sourcé ; délais et bagages des migrants
ne sont pas simulés (niveau 3).

Le service les publie. `GET /lieu?cell=X` porte `lieux`, rangés par rang,
chacun avec exactement `rang`, `surface_km2`, `population`, `stocks`, `maitre`,
`point`, `nom` et `flux_30j`.
`maitre` est l’identifiant de maison stocké, ou `None` déclaré pour un état
manuel, sans maison devinée. `nom` reprend l'entrée de même `rang` du bloc
`noms` déjà publié. `flux_30j` vient de `flux_des_lieux` : `preleve_kg` (toujours
un flottant), `partis_personnes` et `arrives_personnes`, sur trente jours,
sans arrondi. Sans noms ou flux fournis, ces champs déclarent `None` ; sans
registre, les flux fournis valent zéro. Ils sont lus par `lieux_en_photographie`, la
fonction même qui remplit les lieux de la photographie, **sans arrondi** : la somme de leurs paniers égale le
panier du monde au bit près, pas le panier arrondi en tête de la réponse.
Ce que ces documents lisent du monde est copié dans `EtatPublie`, avec la
photographie du tick, dans le même appel que la population, le panier et les
foyers ; les lieux d'une cellule se photographient, leurs flux se somment et
leurs octets naissent à sa première lecture, sur cette copie : le service ne
paie que les cellules lues, et un état lu après coup rend les octets de son
tick. Un lieu publié
ne porte aucun `cell_id` recopié ni `lieu_id` : son identité est le couple
(`cell_id` de la réponse, `rang`). Des lieux qui ne correspondent pas au
découpage lèvent `SnapshotExportError` dès la publication : le service ne
publie jamais une liste inventée. `/monde` reste léger et ne les porte pas.

`GET /lieu?cell=X&bourg=1` ajoute le bloc `bourg` : exactement `rang`,
`population`, `stocks`, `duree_faim_ticks` et `tick`. Il lit le rang 0,
quelle que soit sa position dans la liste, et conserve toutes ses marchandises
sans arrondi. Son tick est celui de la réponse. Sa faim locale mesure le manque
après consommation et transport intérieur ; ni le panier restant, ni la dette,
ni la faim cellulaire ne la remplacent. Une ration complète peut laisser un
panier alimentaire vide avec une faim mesurée à zéro.
Les deux variantes sont préparées dans le même appel à `_construire_etat`,
dans `EtatPublie` ; HTTP choisit leurs octets sans relire le monde mutable.
Un rang 0 absent ou dupliqué, ou une `duree_faim_ticks` absente, négative ou
non entière, lève `SnapshotExportError` avec la cellule et la cause.
Seule la valeur unique `bourg=1` active l'extension ; une valeur vide, répétée
ou différente rend HTTP 400 sans mutation. Sans paramètre, les octets restent
identiques. La faim locale devient ainsi accessible par cette extension du
service ; la photographie reste inchangée, sans ce bloc supplémentaire.

`GET /lieux` sert tous les lieux du monde en une lecture, pour les modes de la
carte : `{tick, date, cell_count, cells}`, `cells` trié par `cell_id`, chaque
cellule avec exactement `cell_id` et `lieux`, chaque lieu, rangé par rang, avec
exactement `rang`, `population`, `surface_km2` et `reserve_jours`. La surface est
celle de `lieux_de_cellule` ; la réserve est celle que lit le mieux-vivre
(`departs.reserve_en_jours`, sur la nourriture et la dette du lieu), sans arrondi
ni seuil, négative quand la dette dépasse le stock. Un lieu sans habitants n'a
pas de réserve, comme le mieux-vivre ne le lit pas : `reserve_jours` y vaut
`None`, une absence déclarée. Le document se fait des mêmes cellules copiées que
`/lieu`, avec leur dette, à sa première lecture : la publication ne calcule rien
de plus, et le tick ne lit jamais cette vue. Les habitants servis d'une cellule
font sa population de `/monde` ; une cellule aux lieux incohérents arrête la
publication, comme pour `/lieu`.

Depuis `jeu/`, `python3 -m sim.service --epreuve --port 0 --jours-par-seconde 0 --seed 0`
charge un monde jetable en mémoire, sans lecture ni écriture de partie sauvegardée ; l'option et l'argument `ServeurMonde(..., epreuve=True)` sont désactivés par défaut.
Seul ce mode accepte `POST /epreuve/vider-panier?cell=X` : horloge arrêtée, cellule connue, lieux valides et unique bourg habité ; sinon il refuse avant mutation.
Le montage retire artificiellement la nourriture de tous les lieux, champs compris, et du total cellulaire, en conservant autres marchandises et greniers.
Il applique la consommation puis la faim existantes et republie ensemble les routes servies.
Ni tick complet ni avance du temps ou de l'aléa : le tick désigne cet état préparé.
Ce geste d'épreuve n'est jamais une intention ; le panier se lit par `/lieu?cell=X&bourg=1`.
Le même mode accepte `POST /epreuve/vider-bourg?cell=X`, sous les mêmes verrous et avec les mêmes refus avant mutation, plus un refus (400) pour une cellule sans autre lieu que le bourg.
Les habitants du rang 0 se partagent entre les rangs 1 à n−1 par `partager` selon leurs surfaces (plus fort reste, reliquat au rang 1) ; le bourg passe à 0.
Rien d'autre ne bouge : population et métiers de la cellule, paniers, dettes, faims, greniers, plans, intentions, aléa et tick. Ce n'est pas une migration : les flux sur 30 jours ne comptent ni départ ni arrivée.
`EtatPublie` est republié, le tick désigne cet état préparé. Ce geste n'est jamais une intention ; il éprouve que les passants de la capitale suivent le monde.
Le mode accepte aussi `--travail-enceinte J`, qui remplace `TRAVAIL_ENCEINTE_JOURNEES_PAR_M` pour ce seul processus ; il est refusé sans `--epreuve`, ou si J n'est pas un nombre fini plus grand que 0.
Aucune règle ne change, ni salaires, ni bras, ni ordre de service : le carré de ±86 de Biskra demande 7 journées à J = 0,01 au lieu de 20 640, et s'achève au tick 4.

### L'identité d'un lieu, et ce qui la change

Un lieu se retrouve par son couple (`cell_id`, `rang`) avec `lieu_du_monde`,
qui ne découpe que la cellule demandée. Un couple mal formé — `cell_id` ou
`rang` booléen, textuel, flottant, ou absent — lève `LieuxInvalides`. Un
couple bien formé qui ne désigne aucun lieu lève `LieuInconnu` : cellule
absente du monde, rang négatif, ou rang au-delà du dernier lieu de la
cellule. Le rang négatif est refusé avant l'indexation. Rien n'est deviné,
rien n'est ramené dans l'intervalle.

Ce couple désigne le même lieu, de même surface, à tout tick, pour toute
graine, et dans tout ordre des cellules. Le découpage ne lit que `area_km2`
et `SURFACE_KM2_PAR_LIEU` ; le tick ne modifie pas la surface ; l'amorçage
la lit sur la carte figée, sans tirage ; la vue trie par `cell_id`.

Changer la surface d'une cellule sur la carte, ou `SURFACE_KM2_PAR_LIEU`,
renumérote les lieux de cette cellule. C'est un changement du monde : tout
ce qui s'accroche à un lieu devra le suivre. Il n'y a pas de numéro global
de lieu : un tel numéro suivrait l'ordre d'énumération des cellules, et
rien ne fixe cet ordre.

---

## La distribution à l'intérieur de la cellule

**Sans lieux, avec carte.** Le nombre d'habitants que le moteur compte au **rang 0** est
`population × part_miniere_de(gisements, facteurs_richesse_extraction())`.
Ce calcul ne lit ni la population ni les stocks persistés des lieux : il
utilise les totaux cellulaires et les surfaces. Les villes historiques
nommées ne sont pas comptées au bourg.

Ce nombre reste la part minière du moteur. Après des ticks, un écart avec le
bourg de la vue est possible : celle-ci compte les métiers non paysans,
dont les variations suivent le prorata des foyers. La distribution nourrit
le rang 0 selon la part minière, sans consulter la vue ni les métiers.

À chaque consommation sans lieux, le panier alimentaire se partage selon
les surfaces : pour un stock `S` (sentinelle −1 lue comme 0), une surface
cellulaire `A` et une surface de rang 0 `s0`, le bourg dispose localement de
`S × s0 / A`. Chacun des `n − 1` autres lieux a un chemin vers lui :
`capacite = CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK × (n − 1) × facteur_transport`.
Le facteur de relief est celui de `facteurs_transport_par_relief()`, comme pour
le commerce. Le bourg atteint `min(S, local + capacite)` ; s'il n'y a qu'un
lieu, il atteint tout le panier et aucune capacité n'est calculée.

`CAPACITE_CHEMIN_INTERIEUR_KG_PAR_TICK = 2500.0 × TICK_DURATION_DAYS` : cinq
charrettes d'une demi-tonne par jour, ordre de grandeur de **niveau 2**,
plausible, jamais sourcé. La fonction `capacite_chemins_interieurs_kg` relit
cette constante et refuse une valeur NaN ou négative ; l'infini est accepté.
Elle est un débit de charrette, pas une ration : le passage à une ration de
0,75 kg la laisse telle quelle, pour la même raison que les débits des arêtes.

Le besoin du bourg est `population × part × ration`, celui des champs est le
besoin total moins celui du bourg. Le bourg mange le minimum de son besoin et
de ce qu'il atteint ; les champs mangent ensuite sur le reste.

- **Le bourg a faim pendant que les champs débordent** si son manque est
  strictement positif et si `reste_champs = S − mange_bourg − besoin_champs`
  est strictement positif. Le panier garde ce reste ; la dette augmente du
  manque du bourg, sans remboursement de dette ancienne. Ce manque est la
  pénurie du tick, lue par la faim, la mortalité, la natalité et la migration.
- **Sinon, la consommation reste inchangée au bit près**, y compris son
  remboursement physique de la dette. Sans carte ou sans part minière,
  c'est aussi ce calcul qui s'applique.

Aucun kilo n'est créé : les kilos qui quittent le panier ont été mangés, le
besoin du tick n'est pas dépassé dans le cas de distribution limitée, et le
panier reste non négatif. Le remboursement de dette conserve ses kilos réels.
Restent de niveau 3, non simulés : délai, pertes en route, bras des porteurs,
tracé des chemins et intégration des villes nommées dans le bourg.

**Avec carte et lieux.** Chaque lieu reçoit `récolte × surface / area_km2 × facteur_bras_du_lieu` ; paniers, total cellulaire et relevé du prélèvement portent la récolte réelle.
Le résidu flottant revient au bourg sans redistribuer les parts ; à bras suffisants, écritures et total cellulaire historiques restent exacts. La reprise
des seules écritures extérieures précède l'extraction ; ses paniers se
répartissent à proportion du contenu actuel, ou par surface si tous sont vides.
Le commerce dépose la nourriture importée au bourg, sans partage préalable. Chaque lieu mange dans son panier
`min(nourriture, population × ration)`, sentinelle −1 lue comme zéro.
L'écart avec la part minière n'intervient plus : le bourg mange selon `lieux[0].population`.

Chaque champ a un chemin vers le bourg, de capacité `c = capacite_chemins_interieurs_kg(1, facteur_transport)`.
La demande est le manque du bourg plus la somme des `min(manque_champ, c)`.
Le pot prend le reste du bourg, puis les surplus des champs par rang croissant,
au plus `c` chacun, jusqu'à couvrir la demande. Le bourg est servi d'abord,
puis les champs par rang croissant, au plus `c` chacun ; le restant reste au bourg.

Si un lieu manque et qu'un autre garde de la nourriture, la pénurie est la somme
des manques : la dette augmente d'autant, sans remboursement ancien, et le panier
cellulaire devient la somme des restes. Sinon, le calcul cellulaire reste identique
au bit près, remboursement physique compris. Les paniers finaux sortent de
`partager(total, restes)`, ou des surfaces si les restes sont nuls : leur somme
retrouve exactement la cellule, en `Fraction` aussi. Un lieu unique ne calcule
aucune capacité ; des chemins infinis rendent le calcul gratuit au bit près.
Récolte par surface, étoile et ordre de
service sont de niveau 2, plausibles, jamais sourcés.

**Le bourg d'une ville affamée** (niveau 2 : plausible, jamais sourcé, recalé sur
un ordre de grandeur de niveau 1 : Paris ne perd pas la moitié de ses gens par la
faim en 1400). Une ville affamée draine le grain de son contado ; ses propres champs
d'abord. Pour une cellule affamée (population au-dessus de
`World.populations_soutenables`, la même table que l'appel et le rayon du commerce,
`engine._villes_affamees`) qui a plusieurs lieux, le chemin de chaque champ vers le
bourg vaut, à la consommation :

```
c_affamee(rang) = c × facteur_route(rang) × R      R = rayon_ville_affamee_jours (6)
```

`facteur_route` vaut `FACTEUR_ROUTE_INTERIEURE` vers le lieu qu'une route achevée
atteint, 1 sinon : la route garde son rapport de 4. Le rayon est celui qui élargit
déjà les arêtes de la ville (« La capacité d'une arête ») : le charroi d'un rayon de
R jours se rassemble aussi sur ses chemins intérieurs. Aucune clé de plus. Seule la
capacité change : chaque champ mange sa ration avant d'envoyer, l'étoile et l'ordre
de service sont ceux d'au-dessus, et aucun kilo n'est créé. Le commerce ne lit pas ce
rayon : ses chemins, et donc ce qu'une ville exporte de ses champs, restent ceux
d'avant. Une place assiégée garde ses chemins fermés. Hors ville affamée, sans
relevé des champs, ou avec `R = 1`, la table est vide et la consommation est celle
d'avant au bit près (`engine._chemins_des_villes_affamees`,
`test_distribution_interieure.py::test_ville_affamee_seule_change_au_tick`,
`test_avec_un_rayon_de_un_le_tick_est_celui_d_avant`). Le bourg de Paris vidé, au
premier jour, ses champs lui envoient 15 t chacun au lieu de 2,5 t, et sa pénurie
passe de 14,5 t à zéro. Sur la première année du monde livré (`test_soudure.py`), la
règle ne change aucun kilo : Paris est la seule ville affamée, et son bourg ne manque
jamais au point que ses chemins intérieurs le bornent.

**La route vers un lieu.** Une rue de `World.plans`, achevée (`en_chantier`
faux) et sans `porte_cell_id`, ne va pas chez le voisin : elle peut viser un
lieu de la cellule. L'extrémité qui sort du bourg est celui des deux bouts le
plus loin de l'origine du plan ; à distance égale, c'est le dernier point. Sa
direction est `atan2(y, x)`, x vers l'est, y vers le nord. Chaque lieu de
rang ≥ 1 a la direction `atan2(y_k − y_0, x_k − x_0)` de ses places. L'écart
`|atan2(sin(θ − φ), cos(θ − φ))|` est ramené dans un tour. Le lieu retenu est
le plus petit écart, au plus `ANGLE_ROUTE_INTERIEURE_DEGRES`, et le plus
petit rang à égalité. Sinon aucun lieu n'est retenu : « aucun lieu à moins de
30° (le plus proche, rang k, à X°) », « route sans direction », « un seul
lieu », ou « ancres des bourgs absentes ». La longueur de la route ne compte
pas (niveau 3).

Le lieu atteint voit la capacité de son chemin vers le bourg passer de
`c = capacite_chemins_interieurs_kg(1, facteur_transport)` à
`c × FACTEUR_ROUTE_INTERIEURE`. Deux routes vers le même lieu ne se cumulent
pas. Cette capacité sert à l'étoile (demande, envois par rang croissant,
service) et au dictionnaire `chemins` du commerce. Les facteurs se calculent
une fois par tick, après Chantiers, et seulement pour les cellules qui ont
une telle route. Sans elle, aucune place n'est calculée et le tick reste
identique au bit près. Le chemin sans lieux ne change pas.

`World.charger` garde, après l'attribution des maîtres, `ancres_des_bourgs` :
`cell_id → (siège du maître du bourg ou None, ville placée ou None, sièges hors
du bourg posés)`. Cet
attribut est posé comme `populations_bourg_amorcage` : hors de `to_dict` et
de l'empreinte. Un `World` construit à la main le porte à `None` : la route
est alors « ancres des bourgs absentes », sans effet. Le tick appelle
`places_de_cellule` avec ces ancres, pour les seules cellules routées. Il ne
lit ni le maître, ni le registre, ni `attribution_villes`. Un changement de
maître reste de niveau 3.

Niveau 2 : plausible, jamais sourcé. Mesure, graine 0, 30 ticks, VPS : la première cellule où le bourg a faim pendant qu'un champ
garde du grain est la 1241, champ de rang 1 à −124°. Sans route, 5 ticks de
faim du bourg et 14 375,3 kg de pénurie ; avec la route vers ce champ, 0 et
0. Sur cette machine (Linux 6.8.0-137-generic, x86_64, AMD EPYC 9354P), un
tick avec dix cellules routées vers un lieu, graine 0, a une médiane de
96,5 ms (sept ticks, après un tick d'échauffement).

Chaque lieu porte aussi sa dette et sa durée de faim, de niveau 2. Avant
consommation, si la somme des dettes locales diffère de la dette cellulaire
(`−1` lu comme zéro), `partager` les remet d'accord avec leurs dettes actuelles
comme poids, ou les surfaces si toutes sont nulles. Une dette finale nulle
met tous les lieux à zéro sans partage. En pénurie, `partager` répartit la
dette finale selon les dettes anciennes augmentées des manques finaux de
l'étoile ; sans pénurie, le remboursement se fait **à proportion des dettes**,
seulement si leur somme diffère du nouveau total. Un lieu unique porte toute
la dette. La somme retrouve la dette cellulaire au bit près, en `Fraction` aussi.

Sans pénurie cellulaire, aucun lieu ne manque. Si la cellule manque mais que
les manques locaux sont tous nuls par arrondi, le bourg porte toute la pénurie.
Chaque lieu qui manque incrémente `duree_faim_ticks`, les autres reviennent à
zéro. La cellule a faim si et seulement si un de ses lieux a faim ; aucune
durée locale ne dépasse la sienne. Ces données figurent dans l'empreinte,
mais pas dans la photographie ni `/lieu`. L'IA lit désormais la faim du bourg ;
panier, dette et faim cellulaires restent leurs totaux. Morts et naissances
suivent chaque lieu et ses reports locaux ; leurs totaux rejoignent les métiers
au prorata. La migration prélève les lieux affamés et accueille à proportion de
la nourriture des lieux, sans déplacer dette, faim ou reports locaux. Son report reste cellulaire ;
les métiers suivent une seule fois le solde au prorata, sans partage général final.

---

## Les décisions et les gestes de l'IA

`sim/ia.py` décide sans écrire ni aléa, dans l'ordre de `maisons_de_l_ia`. Hors carte ou départ choisi (même en attente) : aucun geste, sauf ceux que le joueur confie aux syndics d'une ville dessinée (« Les consignes »). Les contrôles passent avant tout : cellule, plan, bourg (rang 0) ou faim (`duree_faim_ticks`) absent ou non calculé lève `ValueError` avant tout dépôt.
La route vient du programme, `sim.programme_ia.proposer_route_vers_le_champ(monde, maison, releve)`, appelé par `decider_intentions`. Le JSON porte la maison qui décide (`grande-<id>`, `identifiant_de_seigneurie` ou `institution-<id>`). Elle doit tenir le bourg (`maitre_du_bourg`) : un bourg tenu par une autre maison connue ne produit aucune proposition et ne consomme aucun budget ; maître absent ou inconnu : refus nommé avant tout dépôt.
Budget mensuel, lu au relevé : une `tracer_route` de cette maison, acceptée ou refusée, de moins de `FENETRE_FLUX_TICKS` jours suffit à la faire taire. La fenêtre des flux doit être pleine. La faim est le nombre de jours, de t − 30 à t − 1, où le bourg est noté dans `flux.jours[…].affames` ; s'il est nul, rien. Le champ visé est le lieu de rang ≥ 1 qui porte le plus de nourriture, s'il en porte (le plus petit rang à égalité).
Le tracé fait `IA_LONGUEUR_ROUTE_M` (40 m), en `IA_LARGEUR_ROUTE_M` (4 m), avec `IA_FOYERS_ROUTE` foyer. Il part du bord de la place carrée (`DEMI_COTE_PLACE_1400_M`) vers la place du champ, avec un écart de 0, ± `IA_PAS_ECART_ROUTE_DEGRES`, ± 2 pas… strictement sous `ANGLE_ROUTE_INTERIEURE_DEGRES` ; on garde le premier écart dont `lieu_de_la_route` vise ce champ et que `verifier_base` accepte. Son coût est `travail_requis_de_route` × `SALAIRE_JOURNEE_KG` : le grenier doit dépasser strictement la réserve voulue (celle de la part et du secours) plus ce coût.
Toutes les propositions sont décidées avant le premier dépôt, route, puis secours du jour, puis part du mois, maison par maison.
Ce qu'un geste décidé prendra à sa maison n'est plus libre pour les suivants du même jour : ses points (`intentions.points_pris`) et ses pièces (`intentions.pieces_prises`), lus par le juge de son dépôt. Le chantier passe avant le cadeau, le cadeau avant la foire, la foire avant la réponse à une requête, et celle-ci avant une dot.
L'exclusion compare l'identifiant du registre : le numéro d'un `ChoixDepart` en attente est converti par `identifiant_de_seigneurie`, comme celui des lignes de seigneurie.
Paramètres relus dans `constants.py`. `jouer_ia` décide tout avant le premier dépôt et n'utilise que `recevoir_intention`, JSON du joueur intact. Chaque proposition porte une `raison` lue avant tout dépôt : `regle` (`route_vers_le_champ` pour une route) ; celle d'une route porte `grenier_nourriture_kg`, `reserve_voulue_kg`, `journees`, `cout_kg`, `faim_du_bourg_ticks`, `champs_nourriture_kg`, `champ_vise` et `ecart_degres`, sans arrondi. Une acceptation ajoute `{tick, maison, intention, raison}` ; `IntentionRefusee` ajoute la même entrée avec `refus` (le message), rien n'est déposé, la maison suivante joue. Une donnée absente reste levée avant tout dépôt. `python3 -m sim --ia` joue après les gestes scriptés,
avant chaque tick. Le relevé reste hors du monde ; seul ce mode ajoute `ia` : `releve` et `maisons_actives_30j`, couples distincts
déposés pendant les trente derniers jours, refus, gestes de syndics et gestes de la maisonnée (`confier_l_education`, `nommer_au_conseil`, `proposer_un_mariage`, `repondre_a_un_mariage`, `changer_la_loi`, `mener_l_armee`, `faire_un_don`, `promettre`, `ecarter_un_des_siens`, `rappeler_un_des_siens`, `enqueter` : les siens, pas le pays) ignorés, dérivés des ticks et de `TICK_DURATION_DAYS` : après `T` ticks, la fenêtre couvre les ticks `T − 30` à `T − 1`
(les gestes sont notés avant le tick, avec le tick écoulé). Avant trente jours, −1, même à zéro tick. À 30 ticks, la fenêtre égale l'ancienne (ticks 0 à 29).
Niveau 1 : maisons et capitales inchangées. Niveau 2 : faim du mois, budget mensuel, géométrie, coût en grain et bras retirés aux champs sans compensation.
Niveau 3 : efficacité alimentaire, richesse, autres gestes et personnes. La route ne lit pas les départs ; la part, elle, les compte. Tick économique inchangé ; sans option, aucune décision ni sortie IA, y compris dans le service.

Une fois par mois, une maison qui tient des lieux règle sa part. C'est de
niveau 2, plausible, jamais sourcé. Le jour est `crc32` de sa clé modulo
`FENETRE_FLUX_TICKS` ; la fenêtre des flux doit être pleine, sinon elle se
tait. Elle lit en une passe les départs, les arrivées et les lieux `affames`
de toute sa terre. Une perte nette d'au moins `TAILLE_FOYER` (départs moins
arrivées), ou un lieu affamé, baisse la part de `IA_PAS_DE_PART`. Sinon, si
le grenier est sous la réserve — `RESERVE_VOULUE_JOURS` et
`RESERVE_VOULUE_PART_DES_HABITANTS` pour une part des habitants, plus les
salaires encore dus sur les chantiers des bourgs qu'elle tient — elle la
monte d'autant, sans dépasser `PART_MAXIMALE`. La raison se nomme
`part_sur_projets_et_gens`. Le geste est `fixer_part`, déposé par
`recevoir_intention`, comme une route. Le budget des routes ne compte que
les `tracer_route` : une part déposée dans le mois ne bloque pas le tracé.
Mesure du prototype, graine 0 : environ 2 ms par maison qui décide.

La maisonnée (`sim/famille_ia.py`) décide en dernier. Chaque jour, une maison de
l'IA répond aux demandes en mariage (« Le mariage ») et, si elle a une armée au
siège, peut y mettre son chef (« Le chef à l'armée »). Au jour du mois d'une maison
suivie, la fenêtre des flux pleine, elle fait **un seul** geste, le premier qui
tient : (1) donner la première charge vide du conseil au meilleur candidat de son
domaine, s'il y vaut au moins `ia_au_moins` (1) et qu'elle a de quoi payer douze mois de ses gages (raison
`une_charge_vide`) ;
(2) marier l'un des siens ; (3) confier un enfant (« Confier un enfant ») ;
(4) remplacer le premier conseiller qu'un candidat dépasse d'au moins
`ia_ecart_pour_remplacer` (3) points, quand la charge peut changer et qu'elle paie douze mois de même (raison
`un_bien_meilleur_conseiller`). Les raisons du conseil portent `competence` (celle
du candidat) et `avant` (celle du titulaire, nulle pour une charge vide). Une charge vide va d'abord à qui elle est
promise, et un mariage promis passe avant les autres ; en plus de ce geste, elle en fait au plus un envers sa cour
(« La cour »). Niveau 2.

Chaque jour, sans attendre le mois ni une fenêtre de flux pleine, une maison
qui tient des lieux secourt ceux qui ont faim depuis strictement plus de
`FAIM_AVANT_SECOURS_JOURS` jours (`duree_faim_ticks` × `TICK_DURATION_DAYS`)
et qui portent une dette alimentaire. Le calcul partagé de la réserve voulue
est celui de la part : `RESERVE_VOULUE_JOURS` de nourriture pour
`RESERVE_VOULUE_PART_DES_HABITANTS` des habitants, plus les salaires encore
dus sur les chantiers des bourgs tenus. Le plancher en est la moitié
(`PLANCHER_PART_DE_LA_RESERVE`). Elle ouvre au plus l'excédent au-dessus du
plancher, et au plus la dette des seuls lieux à secourir. La raison se nomme
`secours_apres_faim` et porte, sans arrondi, la liste triée `lieux`
(`cell_id`, `rang`, `duree_faim_ticks`, `dette_alimentaire_kg`),
`grenier_nourriture_kg`, `reserve_voulue_kg`, `plancher_kg` et
`dette_affamee_kg`. Le geste est `ouvrir_grenier`, déposé par
`recevoir_intention`, après la route du jour et avant l'éventuelle part
mensuelle. À sept jours juste, à dette nulle, au plancher exact, sans lieu,
hors carte ou pour la maison du joueur, elle se tait. Aucun budget annuel ou
mensuel ne l'empêche de rouvrir le lendemain. Niveau 2, plausible, jamais
sourcé. Le réglage de la part, lui, reste mensuel.

**La peste.** Une grande maison sans suzerain dont la capitale est saine et
ouverte, avec un foyer à ses portes (« La peste »), la ferme si ses habitants ont
au moins `[ia] reserve_jours` jours de nourriture. La raison se nomme « peste
aux portes » et porte `terre_malade`, `malades`, `reserve_jours` et
`reserve_voulue_jours`. Le geste est `fermer_une_province`, celui du joueur. Elle
ne rouvre pas elle-même : la province se rouvre seule.

**La guerre**, par les cinq gestes du joueur (« La guerre »), niveau 2. Une
maison de l'IA n'a une place à prendre que dans deux cas (`ia._place_de_guerre`) :

- **en guerre**, quand une guerre du monde engage une maison de sa chaîne (elle
  ou un de ses suzerains) : le bourg le plus proche de sa capitale que tient un
  ennemi (`guerre.en_guerre`), sous la raison `campagne_contre_l_ennemi`. Tant
  qu'elle est en guerre, elle n'en déclare pas d'autre ;
- **en paix depuis assez longtemps** : le bourg le plus proche que tient le pays
  d'un de ses rivaux (`raisons.rivaux`, ceux à qui le dépôt laisserait déclarer
  la guerre, avec leur raison) que rien ne la retient d'attaquer
  (`diplomatie_ia.rivaux_sans_retenue`, « L'opinion et les alliances »), sous la
  raison `guerre_pour_une_raison`. Sa paix est mûre `ia.annees_de_paix` années
  après sa dernière guerre, `annees_de_paix_d_une_proie` au plus contre une proie
  que nul ne défendrait, le tout multiplié par les facteurs des traits de qui
  gouverne la maison (`famille.gouvernant`, `ia.annees_de_paix_du_caractere` ; un
  monde sans famille n'en a pas) : la dernière
  guerre finie de `World.paix` qui l'engageait, elle ou un de ses suzerains. Le
  monde de 1400 ne dit pas quand finit la dernière guerre d'une maison en paix à
  l'ouverture : sans guerre finie, le jour où sa paix est mûre est `crc32` de sa clé modulo ces années, compté du
  1er janvier 1400, sans tirage, et les maisons ne se réveillent pas toutes la
  même année. Une revendication de la table de 1400 n'attend pas ce jour.

Le plus proche se compte en jours de marche (`guerre.jours_de_marche`, au plus
`ia.jours_de_marche_max`) ; à égalité, le moins peuplé, puis le plus petit
`cell_id`. Une place à prendre fait bâtir la caserne après le moulin, comme une
menace pour la tête d'un pays (« Les bâtiments de province ») ; sans place, ni
levée, ni déclaration.

**L'IA lit les armées ennemies** (`ia._Ennemies`, niveau 2), et rien que ce
que le joueur voit (`/guerres` les sert) : les armées en guerre avec la maison
qui se tiennent à un bourg (`rang` 0, `avance_km` nulle, sans destination),
assiégeantes comprises. Celle qui marche, s'en va ou fuit ne s'y tient pas.
Elle compte une force comme le capitaine (« La rencontre » :
`rencontres.force_des_armees` pour une armée, `force_d_une_levee` pour des
hommes à lever), la fatigue de la marche comprise pour qui doit marcher.

- **Une route barrée.** Une place n'est pas à prendre, pour la levée comme pour
  la marche, quand la route qui y mène (`guerre.chemin`, départ et arrivée
  compris) passe par une de ces armées contre qui la maison ne livrerait pas
  bataille (sa force sous `rapport_pour_livrer` fois la leur). La suivante est
  à prendre, sinon rien. La route ne se lit que s'il y a une telle armée, d'un
  seul parcours des distances (`convois._plus_court`, `guerre.route_depuis`).
- **Secourir** (`secours_d_une_place`). Une place de son camp (à elle, à une
  maison de sa chaîne, à un de ses vassaux ou à qui fait la guerre à ses côtés)
  assiégée par une armée ennemie, à
  `ia.jours_de_marche_max` au plus de la capitale comme de là d'où l'on part (une
  armée en campagne ne court pas secourir au bout du monde), passe avant toute place
  à prendre quand la force de la maison vaut au moins `ia.rapport_pour_secourir`
  fois celle des armées ennemies qui s'y tiennent, et que la route est libre ; la
  plus proche d'abord (jours, habitants, `cell_id`). La levée part de la
  capitale ; une armée en campagne s'y détourne, sauf si elle y va ou y est
  déjà. Une armée qui assiège ne lâche son siège que pour sa capitale.
- **La capitale assiégée.** La levée y naît et sort contre l'assiégeant, avec la
  même exigence ; trop faible, la maison ne lève pas, les murs valent mieux.

Le
jour de sa part, si elle ne trace pas de route, n'ouvre pas son grenier, ne
répond pas à un événement et ne bâtit pas dans sa capitale, une maison dont la caserne est
achevée dans sa capitale tenue, sans armée en campagne ni levée déposée, lève,
pour secourir ou pour prendre, sur ses lieux de la cellule de sa capitale, chacun à sa part maximale, autant
d'hommes que son grenier en nourrit au-delà de sa réserve voulue pour la marche
et `ia.jours_de_siege_voulus` jours de siège, jamais plus que la borne de son
pays ni que ce que son trésor paie six mois, jamais moins que `ia.hommes_minimum`. Une maison qui bâtit dans sa
capitale, répond ou ouvre son grenier ce jour-là ne lève pas, fût-ce pour secourir. La guerre passe avant ce qu'elle
bâtirait dans ses autres provinces, puis dans ses villes dessinées : le jour où elle lève, elle n'y bâtit pas. Pour une guerre neuve elle dépose
`declarer_guerre` à la tête du pays, puis `lever_armee` ; en guerre,
`lever_armee` seul. La raison des deux porte `cible` (la tête du pays ennemi),
`maitre_de_la_place`, `place`, `jours_de_marche`, `habitants_de_la_place`,
`hommes`, `grenier_nourriture_kg`, `reserve_voulue_kg`, `vivres_kg` et, pour une
guerre neuve, `raison_de_la_guerre`. Chaque jour ensuite, chaque armée fait au
plus un geste, la première règle qui tient. **Le vainqueur garde la place** :
l'armée qui vient de prendre une place et s'y tient y reste, sans autre geste,
tant qu'une guerre l'engage, qu'il lui reste des vivres et qu'elle n'est pas
battue. Ensuite elle rentre si elle a pris une
place (`place_prise`), si, sans vivres, elle a une dette (`armee_affamee`), ou
si elle a été vaincue ou s'est dérobée à son dernier engagement
(`armee_battue`, `rencontres.battue`) : renvoyée dès le lendemain, elle ne se
relève pas tant que la même armée, plus forte, barre la route. Repoussée d'une
place, elle lève le camp (`assaut_repousse`) quand ceux qui restent devant, toutes
armées comptées, sont moins de `[avis] hommes_pour_rester` pour un défenseur ; plus
nombreux, ils continuent d'affamer la ville. Elle marche au
secours d'une place (`secours_d_une_place`) ; elle donne l'assaut à la place qu'elle
assiège (`assaut_d_une_place`), une armée par place, quand ses échelles et ses béliers sont
prêts et que son capitaine compte au moins `[avis] rapport_de_l_ia` fois ce qui donnerait une
chance sur deux (« Le siège et l'assaut ») ; elle ne fait rien quand elle
assiège, ou qu'elle marche par une route libre, tant qu'une guerre l'engage ; à
un bourg ennemi, elle
l'assiège (`place_ennemie`) ; sinon elle marche vers la plus proche place
d'un ennemi au bout d'une route libre (`marche_vers_la_place`), ou rentre
s'il n'y en a plus à portée (`sans_place_a_prendre`), sa guerre finie comprise.
Une armée victorieuse continue ce qu'elle faisait. Les vivres ne comptent pas
dans le choix : une armée détournée loin peut finir affamée.
Chaque raison porte
l'armée, son lieu, ses hommes, ses vivres et sa dette. Les vérifications sont
celles du dépôt (`verifier_levee`, `lire_declaration`, `verifier_siege`,
`verifier_marche`, `verifier_assaut`) : l'IA ne dépose pas un geste refusé. Un jour sans armée au
monde ne lit rien de plus. Mesuré sur la graine
0, sans joueur : au jour 243, six guerres, quatre des cinq de 1400, l'Angleterre
contre l'Écosse (jour 138, l'hommage réclamé) et la Poméranie contre l'Ordre
teutonique (jour 196, une terre disputée). Une armée qui prend sa place par
l'assaut tient la campagne une dizaine de jours, plus des mois entiers : sept
assauts sont donnés avant ce jour, par 2 400 hommes (la Valachie) à 17 500 (les
Ottomans), et il ne reste que deux armées levées.

**La paix** se fait par les trois gestes du joueur (« La paix », décision de
`sim/paix_ia.py`). Mesuré sur la graine 0, sans joueur, sur 900 jours : le
premier traité est du jour 211 : la Valachie, qui a pris deux places d'assaut, en
garde une et reçoit du grain des Ottomans. Au jour 257, la Poméranie garde la
terre disputée qui avait ouvert sa guerre à l'Ordre teutonique, et l'Angleterre et
l'Écosse, qui se sont repris la même place, traitent sans rien se céder. Neuf
traités s'étalent jusqu'au jour 748, quatorze assauts sont donnés, aucune bataille
rangée ; deux guerres courent au jour 900.

`python3 -m sim.service --ia` (ou `ServeurMonde(…, ia=True)`) active un relevé
neuf hors de `World`. Sous `verrou_tick`, `jouer_ia` précède chaque tick,
manuel ou cadencé ; les intentions du joueur déjà reçues précèdent les dépôts IA.
Une donnée absente remet file et relevé à leur longueur initiale, sans tick ni publication :
`POST /tick` rend 500 `{"erreur": "ia : <raison>"}` ; l'horloge passe sa vitesse
à zéro, écrit la raison sur stderr et reste vivante.
Un refus de dépôt (`IntentionRefusee`) n'arrête plus le tick : il est noté au relevé et la partie continue.
`GET /ia` rend au tick publié `{tick, date, releve, maisons_actives_30j}`, le relevé
copié à la publication et ses octets nés à la première lecture,
sans arrondi ; la mesure vient de `maisons_actives_30j` (trente derniers jours), −1 avant trente jours.
Sans option, cette route rend 404 et demande `--ia` ; les autres routes gardent leur forme.
La durée du tick inclut l'IA. Mesure sur la base, VPS, graine 0,
30 ticks : médianes IA ≈ 275 ms, tick ≈ 91 ms, soit environ 2,7 jours/s au plus.
`GET /horloge` (et la réponse de `POST /vitesse`) sert deux durées, en millisecondes de temps réel :
`duree_dernier_tick_ms`, le mois des jauges, l'IA et le tick, sans la publication ;
`duree_dernier_jour_ms`, `ServeurMonde.jouer_un_tick()` en entier, publication de l'état comprise,
mesurée depuis le même début et donc au moins égale à la première. Les deux valent −1 avant le premier jour ;
les montages d'épreuve qui republient l'état sans jouer de jour gardent les deux durées du dernier jour.

**La liste des maisons de l'IA, une fois.** Le placement des capitales par
polygone coûtait 170 ms des 218 de `jouer_ia` par tick (PC). Les trois boucles — le service,
`python3 -m sim --ia` et `python3 -m forge --ia` — calculent donc
`toutes_les_maisons_de_l_ia` une fois et la passent à `jouer_ia(monde, releve,
maisons)` ; le service la refait seulement si le monde servi change d'objet.
`decider_intentions` écarte à chaque tick la maison du joueur, ou celle qu'il
vient de choisir (`maison_choisie`), seigneurie ou grande maison : au tick du
choix, l'IA ne propose déjà plus rien pour elle (route, secours, part, jauge,
bâtiment, amélioration), et ne dépense plus ses jauges ni ses points. Restent les syndics
de ses villes dessinées, une fois son choix appliqué. Les petits
seigneurs (`plausible`) ne sont pas joués par l'IA. Sans liste, `jouer_ia` refait la vue, comme avant. Rien ne
se garde dans le monde ni dans un module. Même graine, mêmes gestes, même
monde octet pour octet (le test de la liste calculée une fois). Sur le
PC, ticks 30 à 89 avec IA : 213 ms → 67 ms de médiane (`jouer_ia` 169 → 24 ms,
le tick du monde 43 ms) ; les jours où une maison cherche sa route vers le
champ, `verifier_base` recalcule la ville de 1400 à chaque écart essayé et le
tick monte jusqu'à 235 ms.

Cette absence sans option vaut aussi pour `python3 -m forge`. Avec `--ia`,
son relevé neuf reste hors de `World` : après validation des départs déposés,
`jouer_ia` précède chaque tick, premier compris ; zéro tick ne dépose rien.
La photographie copie l'entrée entière du relevé, `raison` et `refus` compris. La mesure vient de `maisons_actives_30j` (trente derniers jours) et des ticks écoulés.
La planche rejoue séparément sans intentions ; avec `--ia`, son compte rendu
déclare `planche.ia = false`. `--sans-chronique` évite ce rejeu sans IA.

## Le plan du bourg

`/plan?cell=X` ajoute `chantiers_du_jour` seulement si la cellule a été observée au dernier jour joué.
La liste porte exactement `nature`, `identifiant`, `bras`, `grain_paye_kg`, `motif_arret`, triés rue/parcelle/bâtiment puis identifiant ; les kilos ne sont pas arrondis.
Le tick et la date désignent l'état après ce jour. Ces octets sont figés dans `EtatPublie`, lisibles pendant le tick ; ni `Plan.to_dict`, ni `base`, ni `/monde` ne portent ce relevé.
`/plan?cell=X` ajoute `recolte_perdue_par_chantier` seulement si au moins un coût est strictement positif. La liste, triée rue, parcelle, bâtiment puis identifiant, porte exactement `nature`, `identifiant` et `recolte_perdue_kg` : des kilogrammes, sans arrondi. Le champ est absent sinon, notamment pour une autoconstruction, un chantier sans bras ou un coût nul. L'écart de chaque lieu est partagé au prorata des bras pris dans ce lieu. Le relevé est celui du dernier jour, figé avec le tick et la date, et ne se recalcule pas à la lecture.

Chaque cellule possède un plan du lieu (`cell_id`, 0), le bourg, dans
`World.plans` : un dictionnaire `cell_id → Plan`. Aucun `bourg_id`, `ville_id`
ou numéro de plan n'est ajouté. Le bourg reste une vue dérivée de la
population ; seuls ses tracés sont stockés. Un monde chargé ou construit
directement reçoit un plan vide par cellule, sans tirage ni choix de capitale.

`sim/plan.py` contient trois listes triées par `identifiant`, entier non
négatif et unique dans sa liste, et au plus une enceinte :

- `rues` : `identifiant`, `points` (au moins `POINTS_MIN_RUE = 2`),
  `largeur_m` finie et strictement positive, `en_chantier` booléen (faux par
  défaut, vrai pour une route déposée ; tout autre type est refusé),
  `foyers`, `travail_requis`, `travail_fourni` : entiers ≥ 0, sans booléens,
  tous à 0 par défaut. Le fourni ne dépasse pas le requis ; `en_chantier`
  vaut exactement `travail_fourni < travail_requis`, avec au moins un foyer
  en chantier. Une rue ancienne (0, 0, 0, pas en chantier) reste valide.
  `porte_cell_id`, entier ≥ 0 sans booléen ou `None`, est le dernier champ ;
  `Plan.to_dict()` l'omet si `None`, préservant les octets locaux et anciens,
  sinon le publie dans `/plan` et l'empreinte, sans autre identifiant spatial ;
- `parcelles` : `identifiant`, `contour` (au moins `POINTS_MIN_CONTOUR = 3`),
  `en_chantier` booléen faux par défaut, `foyers`, `travail_requis`,
  `travail_fourni` entiers ≥ 0 sans booléens, à 0 par défaut. Comme pour une
  rue, fourni ≤ requis, `en_chantier == (travail_fourni < travail_requis)`
  et au moins un foyer en chantier. Une parcelle ancienne reste valide ;
- `batiments` : `identifiant`, `parcelle` (identifiant d'une parcelle du même
  plan), `nature` (texte libre non vide), `emprise` (au moins `POINTS_MIN_CONTOUR`),
  `en_chantier` booléen faux par défaut, `foyers`, `travail_requis`,
  `travail_fourni` entiers ≥ 0 sans booléens, à 0 par défaut. Le contrat
  partagé avec rue et parcelle impose fourni ≤ requis,
  `en_chantier == (travail_fourni < travail_requis)` et au moins un foyer
  en chantier. Un bâtiment ancien reste valide ; le geste `poser_batiment`
  n'accepte que maison, scierie ou four.

Une enceinte, ou aucune : jamais une liste ni un second identifiant spatial.
Son `contour` compte au moins `POINTS_MIN_CONTOUR` points locaux finis.
`en_chantier`, `foyers`, `travail_requis` et `travail_fourni` suivent le
contrat d'une rue. `Plan.to_dict()` omet la clé `enceinte` quand elle est
absente, et la publie sinon, contour en listes et champs de chantier.
Le travail requis vaut `max(1, ceil(périmètre bouclé ×
TRAVAIL_ENCEINTE_JOURNEES_PAR_M))`. `TRAVAIL_ENCEINTE_JOURNEES_PAR_M = 30`
est de niveau 2 et relue au calcul ; le périmètre referme le contour, du
dernier point au premier. Intentions et Chantiers reconstruisent le plan
en conservant cette enceinte, sans la recalculer.
`{"type": "tracer_enceinte", "maison": M, "cell": C, "points": [[x, y], …]}` n'écrit l'enceinte qu'au tick suivant. Refus : « enceinte : contour qui se croise », « enceinte : place de 1400 non entourée », « enceinte déjà tracée », « enceinte déjà promise ». Assise `ASSISE_ENCEINTE_M` = 6 m.

Chaque point est un couple `(x, y)` de nombres finis, sans booléen ni texte.
Le repère est local au bourg : x vers l'est, y vers le nord, en mètres,
origine au centre du bourg. `PlanInvalide` nomme la donnée manquante ou
invalide : point non fini, nombre de points insuffisant, largeur nulle ou
négative, identifiant invalide ou en double, parcelle absente, nature vide.
Aucune coordonnée n'est bornée : la position et la forme du bourg dans la
cellule ne sont pas simulées.

Le plan se sérialise dans `World.to_dict()["plans"]`, sous des clés de cellule
en chaîne, triées comme celles de `"cells"`. L'empreinte du monde voit donc
son plan ; Intentions, Chantiers, Ateliers et Commerce le lisent via leurs modules. Intentions
y ajoute une rue, une parcelle ou un bâtiment ; Chantiers compte le travail
des rues, parcelles et bâtiments et écrit les métiers de leur cellule. Sans geste, l'évolution reste identique au bit près.

Les lignes `chantiers_du_jour` et `recolte_perdue_par_chantier` de `/plan` suivent l'ordre rue/parcelle/bâtiment/enceinte, puis l'identifiant : la ligne `{"nature": "enceinte", "identifiant": 0, …}`, clé `(cell_id, "enceinte", 0)`, vient après les bâtiments.

`GET /plan?cell=X` sert `cell_id`, `rang: 0`, `tick`, `date`, `rues`,
`parcelles`, `batiments`, `enceinte` et ses `portes` si elle existe, et `base` (place, rues, maisons et foyers de 1400).
Il sert aussi `batiments_de_province`, la liste des bâtiments de province de la
cellule (« Les bâtiments de province ») triée par identifiant, chacun avec
exactement `identifiant`, `nature`, `parcelle` (ou `null`, posé depuis la
carte), `travail_requis`, `travail_fourni` et `en_chantier`. La clé est absente
quand la cellule n'en a aucun : le plan d'une cellule sans bâtiment de
province garde ses octets.

**Les parcelles prises.** Une seule lecture, `intentions.parcelles_prises`,
dit ce qu'une parcelle porte. Elle est **bâtie** si un bâtiment du plan ou un
bâtiment de province s'y tient, et **promise** si une pose (`poser_batiment`)
ou un bâtiment de province déposés pour le tick suivant la désignent. La pose
d'un bâtiment, celle d'un bâtiment de province et l'ouverture autonome des
maisons (« Le chantier et ses bras ») la lisent toutes : une parcelle prise
par l'une l'est pour les autres. Les documents des gestes sont copiés dans `EtatPublie` avec
la photographie du tick, et leurs octets naissent à la première lecture : une
lecture n'attend pas le calcul du tick et ne consulte pas le monde mutable. Un paramètre absent ou mal formé donne 400 ; une cellule
inconnue donne 404 en la nommant. Le plan ne s'ajoute ni à `/monde`, ni à
`/lieu`, ni au snapshot.

La forme du plan est de **niveau 2** : plausible, jamais sourcée. Son état
vide initial n'affirme rien. Une rue achevée sans `porte_cell_id`, dirigée
vers un lieu de la cellule, relève le chemin de ce lieu vers le bourg
(distribution intérieure, niveau 2). Restent de **niveau 3**, non simulés : position
et forme du bourg dans la cellule, les autres effets locaux des rues achevées, et ceux des maisons achevées sur le monde,
gestes de bâtiment autres que la pose (démolir, déplacer, agrandir),
et croisements des tracés. Le tracé d'une route est de niveau 2, plausible ;
son coût en journées, les bras pris aux champs et son achèvement sont de
niveau 2. Le droit de bâtir dépend du maître actuel du bourg, de niveau 2. La restriction à la seule capitale, les bornes et les doublons restent
de niveau 3, non simulés. Le découpage d'une parcelle, son coût et son
achèvement sont de niveau 2. Ses chevauchements avec d'autres parcelles,
une rue ou l'extérieur du bourg, sa propriété, son prix et son cadastre
restent de niveau 3. Aucun bâtiment ni flux ne découle encore de son achèvement.
La pose d'un bâtiment, son emprise égale au contour de sa parcelle, son coût
et son achèvement sont de niveau 2. Une emprise plus petite, plusieurs bâtiments par parcelle,
l'orientation, l'étage et les matériaux restent de niveau 3. La maison achevée loge des artisans, sans effet sur le tick ; scierie et four emploient des artisans, de niveau 2.
La forme de l'enceinte et son coût en journées sont de niveau 2. La position
des portes, croisements du contour avec les rues du plan et de la base, est de
niveau 2 ; passage, péage, matériaux, effet défensif et siège restent de niveau 3.

Les `portes` d'une enceinte sont ses croisements avec les rues, jamais stockées :
`sim/portes.py`, module pur, croise chaque côté du contour, côté de fermeture
compris, avec chaque segment de l'axe des rues du plan (en chantier ou achevées)
et de `base`. Deux segments qui se rencontrent en un point, extrémités comprises,
donnent une porte `{point, rue ("plan" ou "base"), identifiant, largeur_m}` ;
parallèles ou alignés, aucune ; un sommet posé sur le mur n'en double pas. Le point
est arrondi à `SNAPSHOT_FLOAT_DECIMALS`, l'identifiant est celui de la rue du plan
ou le rang dans `base.rues`. Tri : côté, distance au début du côté, `rue`,
identifiant. `controler_portes` lève `PorteSansRue`, en nommant la porte, si sa
source ou son identifiant est inconnu, ou son point à plus de
`TOLERANCE_CHEVAUCHEMENT_M` de son axe ou du contour. Seul le service les calcule
et les contrôle : `/plan` les publie à la clé `portes` à côté de `enceinte`, sans
clé pour un plan sans enceinte.

### Le plan de base

Règle de **niveau 2**, plausible, jamais sourcée. `World.charger` garde,
pour chaque cellule, la population du lieu de rang 0 juste après
`amorcer_lieux`, dans `populations_bourg_amorcage` : un dictionnaire
`cell_id → entier`. Cette population dépend de la graine, parce que
`_seed_population` tire sa variation au fil des cellules ; sans la garder,
rien ne se recalcule à l'identique. L'attribut est posé comme
`attribution_villes` : hors de `to_dict`, jamais lu par
Chantiers, Ateliers, le logement ou les empreintes. Intentions la lit pour le
refus des gestes, le service la sert dans `/plan`, et le siège y prend la taille
du vieux mur et les rues qui percent un mur tracé (`siege.entree_de`). Sans lire
le plan, une ville dessinée y compte ses foyers du premier jour (`cite.lire_cite`).
Un `World` construit à la main le porte à `None`. `base_de_cellule` lève
alors `BaseAbsente`, qui nomme la cause et la cellule : la base est
déclarée absente, jamais devinée. Dans ce monde sans amorçage, le dépôt
accepte les gestes sans contrôle des maisons de base. Toute autre absence
(cellule inconnue ou centroïde absent) devient un refus `IntentionRefusee`.

`sim/ville1400.py` est une vue pure. `base_de_cellule(monde, cell_id)` lit
cette population, les arêtes `land-land` et les centroïdes
(`centroid.x_m`, `centroid.y_m`, x vers l'est, y vers le nord). Une voisine
sans centroïde lève `BaseAbsente` : l'angle ne se devine pas.
`base_d_une_population(population, directions)` calcule sans monde.
`directions` est la liste des voisines `(cell_id ou None, angle en radians)`.

Rien ne se pose sur une maison de 1400 : route, parcelle et bâtiment sont
refusés avant toute mise en attente, en nommant son rang, ses foyers et la
cellule. Les voisines sont trouvées par grille ; un bord partagé ou un
recouvrement au plus égal à `TOLERANCE_CHEVAUCHEMENT_M` ne compte pas.
Un segment nul n'a pas de bande. La place libre reçoit les premiers gestes.
L'IA éprouve sa route par la même garde avant de proposer, sans écrire au
monde ni tirer d'aléa. Le dépôt ne garde aucun cache dans le monde.
Le service calcule et sérialise la base une fois par cellule à sa première
lecture, sous un verrou distinct du tick, puis assemble ses octets figés
avec ceux des gestes. Le tick ne sérialise aucune maison de base, et n'en calcule
que pour assiéger une ville au mur tracé, une fois par mur (`_portes_du_trace`).
Le même cache prépare `occupation.base` : `{rang, foyers}` dans l'ordre de `base.maisons`. Toutes les places initiales sont habitées dernier foyer incomplet compris, sans réaffectation selon la population courante ni changement du logement ou des sans-logis.
`/occupation` refuse un `cell` absent, vide, répété ou non entier (400), inconnu (404), et une base absente par `BaseAbsente`, avec cellule et cause (500). Une cellule valide sans habitants peut publier des listes vides et des zéros mesurés.
Restent de niveau 3 : découper le long d'une rue de base, démolir ou déplacer
une maison de 1400, y loger quelqu'un, croiser une rue de base.

Le repère est celui du plan : x vers l'est, y vers le nord, mètres, origine
au centre du bourg. Le nombre de foyers est `ranger_en_foyers(population).nombre`,
dernier foyer incomplet compris. La place est un carré aligné sur les axes,
centré sur l'origine, de demi-côté `DEMI_COTE_PLACE_1400_M`. Aucune maison
n'y entre. Une rue principale part vers chaque voisine distincte reliée par
une arête `land-land`, à l'angle `atan2` des centroïdes, triée par angle
ramené dans [0, 2π) puis par `cell_id`. C'est un segment de largeur
`LARGEUR_RUE_1400_M`, qui part du bord de la place — là où le rayon sort du
carré, demi-côté / max(|cos|, |sin|) — et s'allonge vers l'extérieur autant
qu'il faut pour loger les foyers. Elle porte `vers_cell_id`. Règle déclarée :
une cellule sans voisine par terre reçoit une seule rue, vers l'est (angle 0),
sans `vers_cell_id`. Les ruelles sont perpendiculaires, de part et d'autre
de chaque rue principale, tous les `ESPACEMENT_RUELLES_1400_M` à partir du
bord de la place, de longueur `LONGUEUR_RUELLE_1400_M` et de largeur
`LARGEUR_RUELLE_1400_M`. Une ruelle peut croiser une autre rue : ces
croisements restent de **niveau 3**, comme pour le plan.

Jusqu'à `FOYERS_SANS_ILOTS` foyers, chaque foyer a une maison :
façade `FACADE_MAISON_1400_M` le long de la voie,
profondeur `SURFACE_M2_PAR_FOYER_LOGE / FACADE_MAISON_1400_M`, en retrait de
`RECUL_MAISON_1400_M` du bord de la chaussée, des deux côtés. Les candidats
sont triés par la distance de leur centre à l'origine, puis par la rue, puis
par le rang, et posés du centre vers l'extérieur. Un candidat qui chevauche
la place, une rue, une ruelle ou une maison déjà posée est sauté. On s'arrête
au nombre de foyers ; s'il en manque, les rues s'allongent et le calcul
recommence. Zéro foyer : la place et les rues, aucune maison. Toute
coordonnée est arrondie à `SNAPSHOT_FLOAT_DECIMALS` avant d'être éprouvée.

Au-delà du seuil, les foyers se groupent en îlots d'au plus
`MAISONS_PAR_ILOT_MAX` (20). Pour `k` foyers, la façade vaut
`FACADE_MAISON_1400_M × min(k, MAISONS_EN_FACADE_ILOT)` et la profondeur
`k × SURFACE_M2_PAR_FOYER_LOGE / façade` : 40 m² par foyer, soit 25 m × 32 m
pour un îlot plein et 5 m × 8 m pour un seul foyer. La limite
`MAISONS_EN_FACADE_ILOT` (5) évite une façade de 100 m : elle ne tiendrait
ni entre deux ruelles (37 m), ni le long d'une ruelle (60 m), et
l'allongement ne finirait jamais. Les îlots pleins se posent d'abord,
puis l'îlot du reste sur les candidats de sa propre forme, avec le même
recul, le même tri et les mêmes contrôles de chevauchement. L'allongement
compte les objets, pas les foyers. Chaque îlot reste un élément de
`maisons`, avec une `emprise` de quatre points et `foyers: k` ; leur somme
reste exacte. Sous le seuil, la base reste identique à l'octet.

`se_chevauchent` est vrai si les intérieurs de deux polygones convexes se
recouvrent de plus de `TOLERANCE_CHEVAUCHEMENT_M` (axes séparateurs). Un
côté partagé, ou un recouvrement au plus égal à la tolérance, n'est pas un
chevauchement. `emprise_de_rue` rend le rectangle d'un segment. Les voisins
d'une emprise se cherchent par une grille de pas `PAS_GRILLE_VILLE_1400_M`,
jamais par toutes les paires. Le contrat de ces deux fonctions vaut pour
des polygones convexes.

Restent de **niveau 3**, non simulés : position et forme du bourg dans la
cellule, relief, rivière, côte, dessin d'enceinte de la base, église, marché, étages, densité
qui varie, rues courbes, maisons des hameaux (rangs > 0), rues vides qu'on
rognerait ; la forme intérieure d'un îlot (cour, maisons mitoyennes,
passages) et des îlots dans une ville de 500 foyers ou moins.

Mesures avant et après, sur la même machine, graine 0 : les
596 bases passent de 85,198 s à 7,462 s ; Paris (10322), de 0,820 s à
0,051 s. Aucun seuil de temps ne conditionne les tests.

Mesures, même machine, graine 0, avant → après (secondes, CPU partagé avec les tests ciblés) :
`jouer_ia`, moyenne sur 365 ticks : 0,278226 → 0,450941 ; tick du service : 0,171034 → 0,175798 (+2,8 %).
Démarrage jusqu'au premier `/monde` : 3,251089 → 4,205791 ; Paris, première lecture de `/plan` : 0,001157 → 0,057330 ; seconde : 0,001443 → 0,009289.
Dépôt de la route repliée de la preuve de récolte : 0,000093 → 0,003941. La première lecture paie le calcul et la sérialisation de la base ; le dépôt paie son contrôle ; aucun seuil dans les tests.
L'année donne 7 → 7 dépôts acceptés. Ces mesures ponctuelles ne séparent pas la charge des autres tests du coût de l'IA ; le tick ralentit de moins de 10 %.

**Ville d'épreuve (outil de mesure).** Aucune règle du monde ne change. `base_sans_ilots(n_maisons, directions)` pose `n_maisons` maisons d'un foyer par la règle des maisons sous le seuil (même forme, même recul, même tri, même grille, même allongement), sans îlots quel que soit `FOYERS_SANS_ILOTS` ; `base_dense_de_cellule(monde, cell_id, n_maisons)` lit les directions comme `base_de_cellule` (`BaseAbsente` si un centroïde manque) sans lire `populations_bourg_amorcage`. Avec `--epreuve` et l'horloge à l'arrêt, `POST /epreuve/ville-dense?cell=C` porte le bourg à `HABITANTS_BOURG_VILLE_DENSE` (800) habitants pris aux autres lieux (`partager` selon leur population, ni migration ni flux), puis sert au même tick, dans `/plan` et `/occupation` de C, une base de `MAISONS_VILLE_DENSE` (600) maisons d'un foyer sans îlots. Il refuse, sans rien écrire : horloge en marche (409), `cell` invalide (400) ou inconnue (404), montage incohérent, cellule de moins de 800 habitants, cellule à un seul lieu, bourg déjà au-dessus de 800 (l'épreuve agrandit un bourg, jamais ne le vide), centroïde absent (500). Un second appel ne change rien. Les dépôts et l'IA éprouvent toujours la base de 1400 : la ville d'épreuve sert la mesure seule, aucun geste n'y est joué, et ni `World`, ni `to_dict`, ni l'empreinte ne la portent. Hors épreuve, rien ne change.

### Le site d'une ville dessinée

Une cellule peut avoir son **site** : un lieu réel dessiné en entier, dans
`data/sites/`. Chambéry (cellule 10433) est le seul. Le château et la ville
existent en 1400 (**niveau 1**) ; le grand relief vient de mesures (SRTM), et le
tracé des rues, des murs, de l'éperon et des lots est plausible (**niveau 2**).
Le fichier est figé par `3d/local3d/montagne/site_de_chambery.py`, que le jeu ne
lance jamais. Toute autre cellule garde la ville abstraite décrite plus haut.

`sim/site1400.py` lit le site. C'est une vue pure : le monde ne le stocke pas,
le tick ne le lit pas. `base_de_cellule` rend alors la ville dessinée, au même
contrat : `place`, `rues` en segments, `maisons` avec leur `emprise` et leurs
`foyers`, plus le `lot` de chacune. `nom` dit la rue d'un segment. Une cellule
voisine a sa route, qui porte son `vers_cell_id`.

**Les maisons sont celles des foyers servis.** Le site range ses lots dans
l'ordre où la ville se bâtit, du centre vers les murs, par quartiers, et dit
combien de foyers chacun loge. Les lots se bâtissent dans cet ordre jusqu'au
dernier foyer du bourg. Si la ville a plus de foyers que ses lots n'en logent,
les maisons se serrent, un foyer de plus chacune à chaque tour. À la graine 0,
Chambéry loge ainsi ses 2 185 foyers dans plus de cinq cents maisons.

**Chaque quartier a sa classe.** `zones` découpe la ville en onze quartiers,
chacun avec son nom, sa classe et son contour ; la colonne `zone` d'un lot dit le
sien. Sept classes : nobles sous le château, marchands autour de la halle, clercs
aux Prêcheurs, artisans rue Basse, tanneurs à la rivière, petites gens contre le
mur du levant, paysans hors les murs. La classe dit la part de maisons riches et
de masures, les étages, les échoppes, les étables et combien on s'y serre ; dans
un quartier, les plus fortunés donnent sur la grande rue ou se touchent (**niveau
2**). Elle a servi à dessiner les lots ; le tick ne la lit pas.

**La taille décide des parties.** `seuils`, dans la donnée, dit à partir de
combien de foyers la ville a sa forteresse, ses murs, puis un village. Une
petite ville n'a que son bourg. Au premier jour, la forteresse est à sa première
étape (une tour, un logis, un mur), l'enceinte aussi.

**Le terrain juge.** Le relief est une grille de cinq mètres. Une case dont la
pente dépasse `pente_max` se refuse, comme l'eau et ses berges. La garde commune
des gestes (`verifier_base`) applique ce refus au joueur et à l'IA, après celui
des maisons de 1400, et dit l'endroit. L'IA qui trace une route part au-delà de
la dernière maison et des murs (`depart_hors_du_bourg`).

**La moitié du sol à bâtir reste libre au premier jour**, dont une part dans les
murs. `Site.libre` compte les cases bâtissables à moins de `rayon_a_batir_m` de
la place, et retire les cours des maisons, les rues, la place, les bâtiments
communs, les murs, la cour du château, les champs et les bois.

`GET /site?cell=X` sert la donnée du site, le terrain case par case (`0` pente,
`1` sol à bâtir, `2` eau) et `premier_jour` : foyers, parties, étapes et compte
du sol. Une cellule sans site reçoit 404 ; un `cell` absent, répété ou non
entier, 400. La réponse se calcule une fois.

**Ses matières.** `couvert` dit la densité des bois, case par case :
`Site.futaie` range les cases boisées de la plus proche de la place à la plus
lointaine, `Site.lisiere` rend celle qu'on coupe. `carriere` dit où est la pierre et
ce qu'il en reste à tirer. La cité s'en sert (« La cité »).

Restent de **niveau 3** : la crue, le gel de la rivière, la vie d'un champ du site.

## Le chantier et ses bras

Les maisons en `autoconstruction` sont bâties sans salaire : aucun débit du grenier ni versement aux paniers ; la consommation ordinaire continue.
Après le retour des bras, les foyers d'artisans sans logis, dernier incomplet compris, ouvrent au plus `MAISONS_OUVERTES_PAR_JOUR = 1` maison par bourg doté d'un maître, par identifiant de parcelle libre et déjà achevée. Libre veut dire non prise (`intentions.parcelles_prises`, « Le plan du bourg ») : aucune maison ne s'ouvre sous un bâtiment du plan ni sous un bâtiment de province, une caserne par exemple. Les places promises par toute maison en chantier se déduisent du besoin avant l'affectation ; seules les maisons achevées logent réellement.
Chaque maison autonome prend au plus une personne, artisan disponible, par jour restant. Le métier `autoconstructeurs` préserve son origine et empêche Ateliers de la réemployer ; seuls ses survivants présents reviennent aux artisans au début de Chantiers le lendemain, même après achèvement. Population et somme des métiers sont conservées. Le plan publie ce marqueur, conservé après travail, seulement pour ces maisons ; les poses manuelles gardent salaire et priorités.

`World.chantiers_du_jour`, vide à l'ouverture et absent des sauvegardes, observe sans décider : chaque appel remplace le relevé, aux mêmes clés que les envois.
Les bras sont comptés à l'affectation, les kilos au salaire effectivement débité. Un chantier achevé reste observé ce jour, puis disparaît ; plusieurs ticks ne gardent que le dernier.
À zéro bras, la cause suit cette priorité au passage : `parcelle_en_chantier`, `metiers_non_calcules`, `sans_bras`, `payeur_absent`, `sans_grain`. Avec du travail, elle vaut `null`.

Règle de **niveau 2**, plausible, jamais sourcée : le déblai, le nivellement
et les fossés d’une route en terre battue demandent
`TRAVAIL_ROUTE_JOURNEES_PAR_M2 = 0,5` journées par m². La longueur est la
somme euclidienne des segments en mètres ; le requis vaut
`max(1, ceil(longueur × largeur_m × TRAVAIL_ROUTE_JOURNEES_PAR_M2))`.
La préparation d'un lot à bâtir (arpentage, bornage, défrichage et clôture)
demande `TRAVAIL_PARCELLE_JOURNEES_PAR_M2 = 0,1` journées par m², de niveau 2.
Le requis vaut `max(1, ceil(facade_m × profondeur_m × TRAVAIL_PARCELLE_JOURNEES_PAR_M2))` :
la surface est le produit exact du rectangle, sans recalcul sur les points.
Ainsi, 10 m × 20 m demandent 20 journées. La fonction relit la constante à
chaque appel. Une journée est une personne pendant un tick, soit un jour.

Les fondations, murs de pisé, charpente et couverture d'un bâtiment simple
coûtent `TRAVAIL_BATIMENT_JOURNEES_PAR_M2 = 2` journées par m² d'emprise,
de niveau 2. Le requis vaut
`max(1, ceil(aire_du_contour(emprise) × TRAVAIL_BATIMENT_JOURNEES_PAR_M2))`.
L'aire suit la formule du lacet : valeur absolue de la somme bouclée des
produits croisés `x_i × y_{i+1} − x_{i+1} × y_i`, multipliée par
`AIRE_PAR_PRODUIT_CROISE = 0,5`, moitié géométrique. Les deux fonctions
relisent leur constante à chaque appel, quel que soit le sens du contour.
Ainsi, 10 m × 20 m demandent 400 journées ; un contour plat demande 1 journée.
Ateliers (`sim/ateliers.py`) rend les artisans aux champs, puis emploie par identifiant les paysans restants des scieries et fours achevés :
`min(paysans restants, max(1, int(surface // SURFACE_M2_PAR_FOYER_ARTISAN)) × TAILLE_FOYER)`, avec 40 m² par foyer et la surface issue de `aire_du_contour(emprise)`.
Les foyers du chantier ne fixent pas cet emploi ; mineurs et ouvriers restent en poste, les ouvriers du jour reviennent le lendemain. Sans atelier, retour aux champs ; métiers non calculés : zéro emploi. Ni aléa, ni emploi stocké sur le bâtiment, ni réécriture du plan. Scierie et four utilisent les matières disponibles pour le même objet générique, sans bois ni argile dans cette base.

`sim/chantiers.py` parcourt les cellules par `cell_id`. Tous leurs `ouvriers`
redeviennent d’abord `paysans`, puis les rues en chantier, par identifiant,
après elles les parcelles en chantier, puis les bâtiments en chantier, chacun
par identifiant, prennent le minimum des bras disponibles,
de `foyers × TAILLE_FOYER`, du travail restant et des journées payables. Ces paysans deviennent
ouvriers ; chaque personne envoyée ajoute exactement une journée fournie.
La rue, la parcelle ou le bâtiment s’achève au requis : `en_chantier` devient faux.
La porte survit aux reconstructions par `dataclasses.replace` ; le commerce,
placé après Chantiers, bénéficie de la route dès ce tick d'achèvement.
Le dernier jour n’envoie que les journées
manquantes : aucune journée ne se crée ni ne se perd. Les métiers gardent
leur somme et la population ; non calculés (`-1`), ils n’envoient personne.
Sans travail fourni le plan n’est pas reconstruit, et sans changement les
métiers ne sont pas écrits. Sans chantier ni ouvrier, rien n’est écrit.
Le retour compte chaque envoi : clé `(cell_id, identifiant)` pour une rue,
`(cell_id, "parcelle", identifiant)` pour une parcelle et
`(cell_id, "batiment", identifiant)` pour un bâtiment, même pour zéro bras
ou pour un bâtiment qui attend sa parcelle. Un chantier achevé n'a pas d'entrée.
Un bâtiment dont la parcelle est en chantier au début de l'étape attend :
l'état est lu dans le plan d'avant l'étape. Même achevée ce jour, la parcelle
ne laisse son bâtiment prendre des bras que le tick suivant. Cette attente
concerne sa parcelle, pas les autres bâtiments de la cellule.
Le plan est reconstruit par `Plan(rues=…, parcelles=…, batiments=…)`, en mots-clés,
seulement si une rue, une parcelle ou un bâtiment reçoit du travail ; sinon
il reste le même objet. Une ouverture autonome reconstruit aussi le plan ; sans candidat ni chantier, aucune écriture nouvelle.

L'enceinte tracée (niveau 2, aucune constante nouvelle) est servie en dernier, après les bâtiments, sur le même compte de journées payables : clé `(cell_id, "enceinte", 0)`, l'identifiant `0` n'étant qu'un nom d'observation, jamais stocké sur l'`Enceinte`. Elle prend le minimum des bras admissibles, de `foyers × TAILLE_FOYER`, du travail restant et des journées payables, au bourg puis aux autres lieux du même maître par rang croissant ; un lieu d'un autre maître ne donne rien. À zéro bras, le motif suit la priorité ci-dessus sans `parcelle_en_chantier`, l'entrée existe et l'enceinte reste le même objet. Au requis, `en_chantier` devient faux, l'entrée est observée ce jour puis disparaît, et les ouvriers reviennent aux champs le lendemain. Une enceinte seule en chantier rend le plan actif ; le plan est reconstruit, enceinte servie comprise, si une liste ou l'enceinte a reçu du travail. Matériaux, portes, hauteur, entretien, effet défensif et priorité choisie par le joueur restent de niveau 3, non simulés. Une ouverture autonome reconstruit aussi le plan ; sans candidat ni chantier, aucune écriture nouvelle.

Chaque journée coûte `SALAIRE_JOURNEE_KG = 3` kg de grain (niveau 2), relu à chaque appel : un salaire en grain, qui nourrit l'ouvrier et sa famille, pas une ration (il vaut quatre rations de `FOOD_CONSUMPTION_KG_PER_PERSON_PER_TICK`).
Le maître actuel du bourg (rang 0) paie depuis `World.greniers` : `floor(stock / salaire)` borne les bras avant tout travail.
Sans lieux, bourg, maître ou grenier déclaré, aucun salaire ; une nourriture absente vaut zéro. Les cellules se partagent la réserve courante dans leur ordre. Les journées réellement fournies débitent exactement leur salaire et le versent au seul panier du bourg et au total cellulaire, deux représentations du même stock ; la reprise intérieure conserve cette destination.
Les métiers restent ceux de la cellule ; rattacher collectivement ces ouvriers au bourg est une convention de niveau 2, sans déplacement individuel. Pertes du grenier avant paiement, récolte et consommation après ; le prélèvement arrivé ensuite finance les jours suivants. Aucun convoi ni perte de salaire ici ; matériaux et argent restent hors simulation.

La récolte du même tick lit les paysans restés aux champs. Les naissances,
morts et départs suivent le prorata des métiers, ouvriers compris ; le retour
du tick suivant remet tous les bras en commun. Le jour de l’achèvement, les
ouvriers ont travaillé ; ils reviennent le lendemain. Ils comptent dans le
bourg, dérivé des métiers non paysans. `/lieu` les publie dans `foyers` ;
`/monde` ne change pas. L’étape ne tire aucun aléa et n’a aucun état caché.

La constante `BRAS_AUX_CHAMPS_PAR_KM2 = 95` donne son poids à la moisson.
Les chantiers ordinaires prennent leurs paysans du bourg, puis des autres lieux du même maître, par rang croissant. Un lieu d'un autre maître ne fournit aucun bras. Chaque personne envoyée augmente le compte journalier `ouvriers_du_jour` de son lieu d'origine. Ce compte est remis à zéro au début de Chantiers, après le retour des ouvriers de la veille ; il n'est ni un métier ni une population, et il n'entre pas dans la sauvegarde. À la récolte du même tick, chaque lieu retranche ses ouvriers du jour de ses paysans avant le facteur de saison. Les mineurs et les artisans restent retranchés du seul bourg, ainsi que le reliquat d'ouvriers cellulaires sans origine journalière. La perte de récolte est celle du lieu qui a prêté ses bras. Âge et
sexe, nourriture propre, outils, matériaux et salaires différenciés restent de
niveau 3, comme les effets locaux des rues achevées autres que le chemin vers un lieu, les artisans
spécialisés et une priorité choisie par le joueur entre chantiers.

Pour chaque chantier ordinaire, le nombre de bras pris à chaque lieu reste une observation renouvelée, absente des sauvegardes et sans effet sur le travail, le salaire ou la récolte. À la production, sans nouveau tirage ni second tick, on mesure l'écart entre la récolte des bras restés aux champs et la même récolte au même rendement, avant prélèvement, si tous les bras des chantiers du jour étaient rendus à leur lieu. Cet écart est partagé au prorata des bras pris dans le lieu ; la somme des parts égale exactement l'écart mesuré, le dernier chantier du lieu recevant le reliquat flottant. Des bras encore excédentaires ne créent aucun coût. Le résultat publié est `recolte_perdue_par_chantier`, en kilogrammes (`recolte_perdue_kg`), sans arrondi. Une autoconstruction, un chantier sans bras ou un coût nul n'ajoute aucune ligne ; le champ est alors absent.
L'ordre des chantiers, pour ce prorata comme pour `/plan`, est rue/parcelle/bâtiment/enceinte, puis l'identifiant : `recolte_perdue_par_chantier` porte la ligne `enceinte` après les bâtiments.

---

## Les modificateurs

Le registre des modificateurs :
`sim/modificateurs.py` et `data/modificateurs.toml`. Un modificateur change un
**taux** que le moteur lit déjà ; il ne crée jamais un kilo ni une pièce.

**Les données.** `data/modificateurs.toml` déclare les sources admises
(`batiment`, `mission`, `ordre`, `privilege`, `loi`, `requete`, `eglise`, `idee`, `conseiller`, `evenement`, `jauge`,
`atelier`, `impot`…), les grandeurs
du moteur (chacune avec son nom et ce qu'elle dit ; `lue = false` et sa raison
pour une grandeur que le moteur ne lirait pas encore : aucune aujourd'hui) et les définitions : nom,
grandeur, valeur (une fraction : 0,10 vaut +10 %), portée (`pays`, `cellule`
— la province, à l'échelle d'EU4 — ou `lieu`) et durée en jours (0 : tant que
sa source tient). `lire_donnees` refuse une grandeur inconnue (« le moteur ne
lit que des taux »), tout autre champ (« jamais des kilos ou des pièces »),
une valeur non finie ou à −100 % et moins, une portée ou une durée hors de leur
ensemble. Le fichier se modifie sans toucher au code ; il se relit à chaque
`charger_donnees`.

**Viser un pays** se fait de quatre façons ; la tête d'un pays se lit sur le registre (`raisons.tete_du_pays`) :

| portée | ce qu'elle touche |
|---|---|
| `pays` | les lieux que la maison tient elle-même |
| `royaume` | tous ceux du pays dont elle est la tête, vassaux compris |
| `bourgs` | les bourgs de ce royaume |
| `fiefs` | les lieux de ses vassaux |

**Poser, retirer, expirer.** `poser(monde, identifiant, source, cible)` refuse
une source absente ou hors des sources admises (« sorte:identifiant »), une
grandeur que le moteur ne lit pas (`lue = false`), une cible
inconnue ou d'une autre portée que la définition. La cible garde la seule clé
spatiale : `("pays", identifiant de maison)` (de même `royaume`, `bourgs`, `fiefs`), `("cellule", cell_id)` ou
`("lieu", cell_id, rang)`. La pose recopie la définition (nom, grandeur,
valeur), sa source, sa cible, son tick de début et sa fin (début + durée, ou
aucune) ; `World.modificateurs` les garde triées, et `to_dict()` ne porte la
clé `modificateurs` que s'il en reste une. `retirer(monde, source)` ôte les
poses d'une source ; `expirer(monde)`, premier maillon du tick après la
validation, ôte celles dont la fin est atteinte.

**Additionner.** Un lieu est touché par les poses de son pays (la maison qui
le tient, lue sur le lieu, et la tête de cette maison pour un royaume), de sa cellule et de lui-même. Pour une grandeur,
son facteur vaut `1 + fsum(valeurs)`, dans l'ordre fixé grandeur, portée
(pays, cellule, lieu, royaume, bourgs, fiefs), cible, source, identifiant, début. Après les chantiers
et avant la production, le tick calcule une fois `World.facteurs_du_tick`
(grandeur → (cell_id, rang) → facteur), hors de `to_dict()`. L'impôt et le négoce
les relisent le même jour (`facteurs_du_monde`) : le monde les garde, hors
sauvegarde, tant que ni les poses, ni le maître d'un lieu, ni le registre ne changent. Un lieu sans pose
n'y est pas : son facteur vaut 1, et il calcule exactement comme si le registre
n'existait pas. Le tick lit une fois les cellules que chaque grandeur touche
(`cellules_touchees`) et n'y cherche de facteur que là : un modificateur posé sur une
ville ne coûte rien aux autres. Le monde de 1400 porte dès le premier jour les biens des ateliers de
Chambéry (« Les métiers »), posés sur ses seuls lieux : ses voisines ne changent que par ce
qui passe d'une cellule à l'autre, quelques départs et un peu de grain vendu
(`sim/tests/test_modificateurs.py`). Hors du tick (l'IA, une
intention), `facteur(monde, grandeur, cell_id, rang)` lit les poses
directement.

**Ce que chaque grandeur multiplie.**

| grandeur | où le moteur la lit | ce qui change |
|---|---|---|
| `recolte` | `engine._apply_production`, `_verser_recolte` | la part de récolte de chaque lieu ; le grain en plus entre aux paniers, se prélève, voyage et se mange ; la récolte perdue aux chantiers se mesure au même facteur |
| `prelevement` | `prelevement.prelever` | la part du maître sur la récolte du lieu, jamais plus que la récolte |
| `impot` | `monnaie._lever_l_impot`, aux comptes du mois | la part de la bourse du lieu que prend l'impôt en pièces, jamais plus que la bourse |
| `natalite` | `engine._apply_natalite` | le taux de naissances d'un lieu nourri |
| `mortalite` | `engine._apply_mortality` | le taux de morts de faim d'un lieu endetté, sous `MAX_DEATH_RATE_PER_TICK` |
| `mort_ordinaire` | `engine._apply_mortality` | le taux de morts d'un lieu, faim non comprise |
| `departs` | `departs.appliquer_departs` | la part des foyers qui partent, jamais plus que tous |
| `cout_chantier` | `chantiers.salaire_journee_kg`, lu au bourg | le grain d'une journée, pris au grenier du maître et versé au bourg ; l'IA le lit pour sa réserve et le coût de sa route |
| `duree_chantier` | `modificateurs.ajuster_journees`, lu au bourg quand l'intention s'applique | les journées requises, arrondies au-dessus, au moins une ; l'IA le lit pour sa route |
| `commerce` | `engine._capacite_transport_arete_kg`, `_capacites_aretes`, lu au bourg de chaque côté | la capacité d'une frontière terrestre, multipliée par le facteur de chaque cellule |
| `levee` | `guerre.levee_maximale`, au dépôt d'une levée | la part maximale des habitants d'un lieu sous les armes (« La guerre ») |
| `voyage` | `negoce.Jour.facteurs`, lu au bourg | ce que coûtent aux marchands les journées de route de la terre où ils entrent (« Le négoce ») |
| `ventes` | `negoce.Jour.ventes`, lu au bourg | divise ce que la route coûte aux marchands qui partent de ce bourg (« Le négoce ») |
| `siege` | `guerre.jours_de_faim_avant_la_chute`, lu au bourg | les jours de faim qu'une place assiégée endure avant de tomber, arrondis au-dessus |

**L'économie reste physique.** Aucune grandeur n'est un stock : un
modificateur ne peut qu'accélérer ou ralentir un flux que le moteur calcule
déjà. Mesuré au premier tick, graine 0 : un moulin (+10 % de récolte) posé sur
la cellule de Paris y verse exactement 10 % de grain en plus, et la nourriture
du monde (paniers, greniers, convois, mer, pertes) grandit de ces kilos-là, et
d'eux seuls ; dix pour cent ajoutés au panier sans passer par la récolte font
échouer ce bilan.

**Le détail.** `detail(monde, cell_id, rang)` rend, par grandeur, les lignes
de chaque pose qui touche le lieu, dans l'ordre fixé, avec leur total et le
facteur : l'infobulle d'EU4. `document_des_modificateurs(monde)` rend les
poses et le détail de chaque lieu touché ; le service le sert à
`GET /modificateurs` (au tick publié, avec sa date), sur les poses et les lieux
copiés à la publication, et ne le calcule qu'à sa première lecture ; la photographie le
porte sous `modificateurs` dès qu'une pose existe.

Le document ajoute à ce détail **des mots et un reste**, jamais une règle
(`detail()` et `Pose.en_document()` ne changent pas : `/pays` sert ce dernier) :
pour chaque grandeur d'un lieu, son `nom` (celui de `[grandeurs.<id>]`,
« Récolte ») ; pour chaque ligne, `source_dite`, le mot de la sorte de sa source
(« bâtiment », « jauge du pays »), lu dans la table `[mots_des_sources]` de
`data/modificateurs.toml` ; et `reste_jours`, `(fin − tick publié) × TICK_DURATION_DAYS`,
ou `null` sans fin ; et `fin_date`, la date de la fin (`date_de_tick(fin)`, `{annee, jour_de_l_annee}`), ou `null` sans fin. Chaque source admise a son mot ; une source sans mot, ou un
mot pour une source inconnue, est refusé par `ModificateurInvalide`
(`lire_mots_des_sources`, lu à part : `Donnees` ne le porte pas). L'infobulle de la
carte lit ces lignes telles quelles : elle n'additionne rien. Niveau 2 pour les mots.

### La famine, premier événement du monde

`sim/evenements.py`, `poser_les_famines(monde, affames, donnees=None)` : le
premier événement du monde qui pose dans le registre.

- **Quand.** `engine.tick` l'appelle au tick `t`, après la boucle des cellules
  (consommation, faim, mortalité, natalité) et avant `_flux.noter_affames`, avec
  l'ensemble `(cell_id, rang)` des lieux qui ont faim ce tick (population et
  pénurie positives, `duree_faim_ticks > 0`). Un tick sans faim ne lit aucun
  fichier et ne coûte rien.
- **Poser.** Un lieu qui n'a pas la famine la reçoit quand sa faim dépasse
  `FAIM_AVANT_SECOURS_JOURS` (le 8e jour de faim, au plus tôt, le même seuil que
  le secours de l'IA) : `modificateurs.poser("famine", "evenement:famine",
  lieu)`, de `t` à `t + 365 jours`. Un lieu qui a faim depuis ce seuil ou moins
  n'a rien.
- **Prolonger.** Chaque jour de faim d'un lieu qui la porte repousse sa fin à
  `t + 365 jours` ; son `debut` reste celui du premier jour, et un lieu ne porte
  jamais deux poses `famine`. La durée se compte donc depuis le **dernier** jour
  de faim.
- **Effacer.** Rien de neuf : `expirer`, premier maillon du tick, ôte la pose au
  début du tick `L + 365`, où `L` est le dernier tick de faim. Le facteur de
  natalité 0,5 touche le lieu aux ticks `L + 1` à `L + 364`.
- **Ce que la famine pèse.** Un lieu qui a faim ou qui rembourse sa dette n'a
  déjà aucune naissance (`_apply_natalite` ne fait naître que dans un lieu
  nourri, sans dette) : la famine n'agit qu'**après**, sur un lieu qui mange de
  nouveau, dont elle divise les naissances par deux pendant un an. Elle ne
  touche ni la mortalité (la faim tue par la dette, comme avant), ni un kilo, ni
  un stock. La Concorde du pays baisse déjà avec la faim
  (`sim/jauges.py`) : la famine n'y pose rien.
- **Les données.** `[modificateurs.famine]` dans `data/modificateurs.toml` :
  natalité, −0,5, portée lieu, 365 jours. Niveau 2 : plausible, jamais sourcé.
  La durée vit dans les données ; le seuil est celui du secours, sans constante neuve.
- **L'infobulle.** La ligne servie dit « Natalité : −50 % Famine · événement ·
  encore N jours » ; le document `/modificateurs` porte aussi sa `fin_date`.
- **Le monde d'avant.** `sim/tests/amorcage_d_avant.py` coupe la famine
  (`couper_la_famine`) ; la photographie de la graine 0 au 365e jour et les
  épreuves du décor d'avant la soudure gardent ainsi leurs octets.
- **La cause des épreuves.** Le monde de 1400 mange à sa faim : sur la graine 0
  sans IA, aucune famine ne se pose dans l'année ; avec l'IA, la première se pose
  au tick 154. Les épreuves de la famine et de ses événements posent leur cause par
  le décor de `sim/tests/disette.py` : le bourg de la cellule 10391 perd son grenier
  au chargement et sa récolte à chaque tick, les kilos retirés notés ; ni la règle,
  ni le commerce, ni les tirages ne changent. Sa faim dure du tick 0 au tick 13, et
  la famine s'y pose au tick 7.

### Les événements à choix

`sim/evenements.py`, `data/evenements.toml` (VISION.md, « Les gestes d'un pays » :
« répondre à un événement à choix »). Une cause du monde ouvre pour une maison un
événement à choix ; la maison répond par une intention, l'IA par le même chemin ;
chaque choix a son prix et ses effets, qui passent par des modificateurs, une
jauge ou le grain du grenier. Aucune réponse ne met fin à la famine : c'est le
monde qui la fait durer ou cesser.

- **Les données.** Cinq événements, un par cause que le code sait lire (la
  révolte n'est pas simulée) : la famine et la succession, qui viennent du monde,
  et `complot`, `vol`, `querelle`, les affaires de la cour (« Les complots »). Un
  choix d'une affaire de cour dit par `cour` ce qu'il fait des gens en cause, et
  ses textes nomment `{personne}` et `{autre}`. Les `id` des choix sont uniques à
  travers les cinq : la réponse d'une maison nomme son événement par son choix. `[evenements.famine]` : `nom`, `dit`, `cause =
  "famine"`, `delai_jours = 30`, `par_defaut =
  "laisser_faire"`, et trois `[[choix]]` dans l'ordre : `ouvrir_les_greniers`
  (`grenier = 0.25`, Concorde +1), `lever_une_taxe_de_disette` (le modificateur
  `taxe_de_disette`, Concorde −1), `laisser_faire` (Droit −5). `lire_evenements`
  lève `EvenementInvalide`, avec un motif qui nomme le champ, pour : une cause
  inconnue (ou déjà celle d'un autre événement) ; moins de deux ou plus de trois
  choix ; deux choix de même `id` ; un `par_defaut` qui n'est pas l'un des choix ;
  un `delai_jours` qui n'est pas un entier ≥ 1 ; un choix qui ne pose ni
  modificateur ni jauge ni `pretendant` ni `cour` ; un choix d'une succession sans
  `pretendant` valide, ou un `pretendant` sous une autre cause ; un modificateur absent de `modificateurs.toml`, d'une
  grandeur que le moteur ne lit pas, ou qui ne se pose pas sur un pays ; une jauge
  absente de `jauges.toml`, un écart nul ou non fini ; une part du grenier hors de
  ]0, 1] ; tout autre champ dans un choix. Un choix ne peut donc ni écrire un
  stock, ni tuer, ni finir une famine : aucun n'impose une issue (principe 5).
  `modificateurs.toml` reçoit la taxe : `taxe_de_disette`, prélèvement, +0,25,
  portée pays, 90 jours.
- **La succession contestée.** `[evenements.succession]` : `cause =
  "succession"`, 30 jours, `par_defaut = "le_chasser"`. Chaque choix dit par
  `pretendant` ce qu'on fait de lui, et peut n'avoir que cela :
  `lui_donner_une_terre` (`terre`, Droit +5), `acheter_son_silence` (`silence`,
  Renom −5), `le_chasser` (`exil`, Droit −8, Concorde −1). La cause est une
  maison de `Famille.contestations` ; `lieux` est son siège, et l'événement
  garde `personne`, le prétendant. Une maison hors de la carte ouvre et applique
  aussitôt le choix par défaut. La succession s'ouvre avant la famine : l'autre
  attend le mois suivant. Si le prétendant n'est plus là, l'événement se ferme
  sans rien faire, au mois ou à la réponse (le dépôt la refuse). *Terre* : la
  moins peuplée des terres à détacher (un village, dans la cellule du siège ; chez lui s'il tient déjà un apanage) ; refus « vous
  n'avez pas de terre à lui donner ». *Silence* : `max(florins_au_moins,
  mois_de_recettes × recettes ordinaires du mois)` (500 florins, 6 mois), en
  nombre rond, engagés au dépôt, payés à la bourse du bourg du siège (ligne
  `succession`) ; il perd le trait ambitieux. *Exil* : lui, ses épouses et ses
  enfants non mariés rejoignent le prince qui l'accueille (un pays qui traite, de
  même foi, voisin ou à portée, ni allié ni lié par l'hommage ni du même
  suzerain ; le plus bas dans l'opinion qu'il a de la maison, puis le plus
  d'hommes, puis l'identifiant ; le joueur compris), qui reçoit une
  revendication `pretendant` ; un seigneur d'apanage rend alors sa terre. Sans
  prince, il reste, et seules les jauges bougent. Un choix qui ne se peut plus
  au tick vaut l'exil. **L'IA** répond par sa règle de la famille
  (« Le mariage »), pour toute maison suivie. `GET /evenement` ajoute `personne`
  (`{id, nom, age, lien, competences, traits}`) et, par choix, `terre`
  (`{cell_id, rangs, nom}`), `florins` et `hote` (`{id, nom}`), nuls quand ils ne
  s'appliquent pas ; la décision les montre.
- **La cause de la famine.** `au_mois(monde, regles)` est appelée par `jauges.avant_le_tick`
  juste après `mettre_a_jour`, donc aux bornes de mois seulement : les trois
  boucles (le service, `python -m sim`, `python -m forge`) la jouent sans changer,
  IA ou non, rejeu compris. Une maison a la cause « famine » au tick `t` si l'un
  des lieux dont elle est le maître porte la pose `famine` et si son
  dernier jour de faim tombe dans le mois écoulé : `fin − 365 jours ≥ t − 30`. On
  lit le registre des modificateurs, jamais la faim brute : un lieu affamé depuis
  sept jours ou moins n'a pas de pose et ne fait pas la cause. Le monde d'avant la
  famine (`couper_la_famine`, `amorcer_comme_avant_la_soudure`) n'a donc aucun
  événement, et un monde sans événement ni famine ne lit aucun fichier.
- **L'événement.** `World.evenements` : identifiant de maison → `{"identifiant":
  "famine", "ouvert": t, "lieux": [[cell_id, rang], …]}`, `lieux` triés. Une
  maison a au plus un événement du monde en attente, et au plus une affaire de
  cour à côté (`World.cour.evenements`) : la réponse à l'une ne retient ni
  l'autre ni son choix par défaut. `to_dict()` ne porte la clé
  `evenements` que si la table n'est pas vide, triée par maison. Chaque mois,
  `au_mois` fait deux choses, dans cet ordre, maison par maison triée, pour
  **toutes** les maisons du registre (celles de l'IA, celle du joueur, celles que
  personne ne joue) : **fermer** un événement ouvert depuis au moins
  `delai_jours` et dont aucune réponse n'attend dans `intentions_en_attente`, par
  son choix `par_defaut` (la même fonction que la réponse déposée,
  `appliquer_choix`, avec les kilos de l'ouverture comptés à ce moment, ou zéro
  si la maison n'a pas de lieu à secourir : le défaut n'est jamais refusé) ; puis
  **ouvrir** pour une maison sans événement en attente qui a la cause. Un
  événement fermé peut donc être remplacé le même jour si la cause tient encore.
  Sur la graine 0 sans IA, sous la disette de 10391 et l'appel des villes coupé
  (le décor des épreuves), le premier s'ouvre au tick 30, pour `plausible-10391-0` :
  sa famine est posée au tick 7, et son dernier jour de faim, le 13, n'est plus
  dans le mois du tick 60, où aucun événement ne la remplace. Sans décor et avec
  l'IA, les premiers événements s'ouvrent au tick 180.
- **La réponse.** L'intention `repondre_evenement` (`maison`, `choix`) passe par
  `recevoir_intention`. Le dépôt n'écrit rien dans le monde ; il refuse, avec sa
  raison : `maison inconnue ou mal formée : …` ; `aucun événement en attente :
  <maison>` ; `choix inconnu : … (ids triés)` ; `réponse déjà déposée :
  <maison>` ; pour l'ouverture, `grenier vide : rien à ouvrir pour <maison>`
  (aussi quand la part est nulle une fois retirés les `ouvrir_grenier` et la
  réponse déjà déposées de la maison), `maison sans lieu`, `lieux sans dette ni
  habitants` (les refus de `ouvrir_grenier`) ; pour un choix qui fait baisser
  une jauge déjà à son minimum, le texte de `verifier_geste` (« Concorde déjà à
  sa borne : -3 points »). Le choix `par_defaut` n'est jamais refusé pour sa
  jauge : il est borné ; une hausse au-delà du maximum est bornée aussi.
  L'intention retenue, `RepondreEvenement(maison, choix, kg)`, garde les kilos de
  l'ouverture comptés au dépôt : `kg = part × (grain du grenier − grain déjà
  engagé)`. Le grain engagé compte les `OuvrirGrenier` et les
  `RepondreEvenement` en attente de la maison : le grenier ne paie jamais deux
  fois, dans les deux sens. `jauges.verifier_geste` reçoit un paramètre `effets`,
  les écarts de jauge des réponses en attente avec leur rang parmi les gestes
  déposés, joués dans l'ordre du dépôt : `_depenser_jauge` les lui passe, pour que
  l'étape des intentions ne lève jamais `JaugeInvalide` (avec une Concorde à 2,
  « ouvrir » déposé, « affermir la concorde » est refusé au dépôt : la Concorde
  est déjà à sa borne).
- **L'effet, au tick près.** À l'étape des intentions du tick où la réponse
  s'applique (celui du dépôt : les intentions précèdent le tick), `appliquer_choix`
  fait dans cet ordre : (1) elle ôte l'événement de `World.evenements` ; (2) elle
  déplace chaque jauge de son écart, borné, et repose les modificateurs des
  jauges ; (3) pour chaque modificateur du choix, elle retire la source
  `evenement:<modificateur>:<maison>` puis la repose sur `{"pays": maison}` : une
  seconde taxe renouvelle la première au lieu de s'y ajouter ; (4) si `kg > 0`,
  elle joue `OuvrirGrenier(maison, kg)` : le grain quitte le grenier et arrive aux
  lieux par le secours, partagé selon leur dette, ou selon leurs habitants si
  aucun n'a de dette. Comme les intentions précèdent le calcul des facteurs du
  tick, la taxe compte dès le tick `t` où la réponse s'applique jusqu'à `t + 89` ;
  `expirer` l'ôte au début du tick `t + 90`.
- **Les trois choix.** *Ouvrir les greniers* : le quart du grenier part vers les
  lieux affamés, la Concorde gagne un point. *Lever une taxe de disette* : 25 % de
  prélèvement en plus pendant 90 jours, la Concorde perd un point. *Laisser faire* :
  le Droit perd 5 points (puis −0,01 de prélèvement, la jauge posant son
  modificateur). Le choix est entre le grain, la tenue du pays et la légitimité.
  L'économie reste physique : la taxe multiplie un prélèvement que le
  moteur calculait déjà, jamais au-delà de la récolte ; l'ouverture déplace de vrais
  kilos ; aucun choix ne crée de kilo.
- **L'IA.** `_proposition_de_reponse` : le jour du mois où elle règle sa part
  (après son geste de jauge du jour, sans empêcher un autre geste), une maison de
  l'IA qui a un événement en attente dépose une réponse, le premier choix qui
  tient : (0) `laisser_faire` si elle ne tient plus aucun lieu (une conquête les lui
  a pris : son grain n'a plus où aller), raison `sans_lieu_a_secourir` (plus
  `concorde` et `minimum`) ; (1) `ouvrir_les_greniers` si `grenier × (1 − part) ≥ réserve voulue`
  (et un grenier non vide), raison `grenier_au_dessus_de_sa_reserve` ; (2) sinon
  `lever_une_taxe_de_disette` si `grenier < réserve voulue` et que sa Concorde est
  au-dessus du minimum de la jauge, raison `grenier_sous_sa_reserve` (plus
  `concorde` et `minimum`) ; (3) sinon `laisser_faire`, raison
  `ni_grain_ni_concorde` (plus `concorde` et `minimum`). La raison porte toujours
  `evenement`, `ouvert`, `grenier_nourriture_kg` (lu au moment de la décision),
  `reserve_voulue_kg` (`_reserve_voulue`) et `part_du_grenier`. Le joueur qui
  dépose la même intention obtient le même monde : mêmes refus,
  mêmes kilos, mêmes poses. Une maison que personne ne joue laisse faire au bout
  du délai, comme le joueur qui ne répond pas. Les réponses de l'IA arrivent dans
  `/ia` avec leur raison.
- **Le service.** `GET /evenement?maison=<id>`, lu sous le verrou du tick, au tick
  publié : `{"maison", "tick", "date", "evenement", "evenements"}`.
  `evenements` est tout ce qui attend, celui du monde d'abord, puis l'affaire de
  cour ; `evenement` en est le premier, ou `null`. Une affaire de cour nomme ses
  gens dans ses textes, porte `personne` et `autre` (`{id, nom, age, competences,
  traits}`, nul pour qui est sorti du monde) et, par choix, `florins` quand
  gagner en coûte. Chaque événement porte : `identifiant`, `nom`, `dit`, `ouvert`,
  `ouvert_date`, `ferme_au_tick` (le premier mois qui suit le délai), `par_defaut`,
  `lieux`, et `choix` dans l'ordre des données : `id`, `nom`, `dit`, son prix
  (`grenier_kg`, les kilos que le dépôt prendrait à ce tick, ou `null`), ses
  `jauges` (les écarts), ses `modificateurs` (`nom`, `grandeur`, `grandeur_nom`,
  `valeur`, `portee`, `duree_jours`) et son `refus` (la raison du dépôt, ou
  `null`). Un paramètre invalide reçoit 400, une maison inconnue 404.
  `POST /intention` avec `repondre_evenement` est réservé à la maison du joueur,
  comme `ouvrir_grenier` : « départ non appliqué : choisir une terre avant de
  répondre à un événement » sans joueur, « maison interdite : seule la maison du
  joueur répond à ses événements » pour une autre maison. Le mois se joue au début
  du tick : un événement ouvert au tick 30 est servi avec le tick publié 31. Si
  l'IA échoue, `jouer_un_tick` défait aussi `World.evenements`, en plus des jauges
  et des modificateurs.
- **Ce que l'événement ne fait pas.** La fenêtre de l'événement dans Unity, les autres causes et le fil des
  nouvelles. La photographie ne porte pas
  `evenements` : seuls le service et `to_dict()` les servent.

**Niveau 2**, plausible, jamais sourcé : chaque valeur des données (le moulin
à +10 %, et pour les événements : le délai de 30 jours, le quart du grenier, ±1
point de Concorde, −5 points de Droit, et la taxe de disette à +25 % pendant 90
jours). **Niveau 3**, pas simulé : ce qui pose un modificateur de soi-même.

## Le pays et ses jauges

Les jauges et les points sont tenus par maison du registre pour toutes les maisons
(`World.jauges`). Depuis que le joueur peut prendre tout pays jouable, l'IA ne
dépense plus ceux de la maison choisie, seigneurie ou grande maison (voir « Les
décisions et les gestes de l'IA ») ; le joueur les dépense par `depenser_jauge` avec sa maison.
Aucune règle des jauges ne change.

**Le pays d'un seul tenant** (`sim/pays.py`). Une vue
dérivée, rien de stocké : `pays(monde, maison)` lit les lieux de la maison
sur leur maître, ses vassaux à tous les degrés sur le registre (`suzerain`),
puis les lieux de ces vassaux ; ses totaux — lieux, habitants (et ceux qu'elle
tient elle-même), grain récolté sur ses lieux pendant la fenêtre des flux
(trente jours), son grenier et ceux de ses vassaux, les ouvrages en chantier
de ses bourgs — ; son suzerain. Un lieu n'appartient qu'au pays de son maître
et à ceux de ses suzerains : les pays sans suzerain se partagent tous les lieux
tenus du monde, chacun une fois. `GET /pays?maison=<id>` le sert, avec ses
jauges, lu sous le verrou du tick et gardé jusqu'au tick suivant. Ce document
sert aussi les mots que les données ont déjà : le `dit` de chaque jauge et de
chaque réserve (`data/jauges.toml`), et, sous `grandeurs`, le `nom` de chaque
grandeur sur laquelle une jauge pose (`data/modificateurs.toml` : « Départs »,
« Commerce », « Prélèvement »), toujours présent, même sans pose active.

**Les jauges** (`sim/jauges.py`, `data/jauges.toml`). Trois jauges — la **Concorde** (de −3 à +3, la stabilité), le
**Renom** (de −100 à 100, le prestige ; une parole rompue ou une banqueroute le font passer sous zéro), le **Droit** (de 0 à 100, la légitimité) —
et trois réserves de points — la **Plume** (administrer), le **Sceau**
(traiter), l'**Épée** (combattre). `World.jauges` garde l'état de chaque
maison, et seulement s'il diffère du départ ; `to_dict()` le porte sous
`jauges`.

- **Les compétences.** Qui gouverne la maison (le chef majeur, sinon son
  régent : « La famille ») a une compétence de gestion, de diplomatie et de
  guerre, de 0 à 10, tirée de l'identifiant de la personne, sans aléa du monde
  (niveau 2). Une maison dont le
  chef n'est pas connu n'a pas de compétence, et le dit (`absents`).
- **Le mois.** Avant le premier tick de chaque mois (`ticks_ecoules` multiple
  de `FENETRE_FLUX_TICKS`, le tout premier excepté), la boucle de jeu joue
  `avant_le_tick`, hors du tick, comme l'IA : le service, `python -m sim`
  (rejeu des gestes compris) et `python -m forge`, IA ou non. Le mois lit le
  registre des maisons, leurs chefs et les maîtres des lieux, que le tick ne
  lit jamais (« Les maisons du monde », « Les personnes ») ; si l'IA échoue
  après lui, le service le défait avec les intentions. `mettre_a_jour` : chaque réserve reçoit (la compétence de qui gouverne + 0,4 ×
  celle du conseiller qui en a la charge, « Le conseil ») fois son taux (0,5 point
  par point de compétence), jusqu'à son plafond, au millionième près pour que les
  flottants ne mangent pas un point ; `jauges.gains_du_mois` donne ce gain et la
  part du conseil, que `/pays` sert sous chaque réserve : `par_mois` (le total) et
  `du_conseil`, nuls sans chef connu ; un pays
  dont plus de 10 % des lieux ont eu faim dans le mois perd un point de
  Concorde ; son impôt et sa cour y ajoutent ou en ôtent (« La monnaie et le trésor ») ; chaque ouvrage achevé dans ses bourgs pendant le mois ajoute un
  point de Renom, qui s'efface de 2 % par mois ; ses lois versent des points à ses réserves, et l'état de ses ordres,
  ses privilèges et ses lois déplacent ses jauges (« Les trois ordres », « Les lois ») ; le titre d'un prince et la
  couronne de l'Empire y ajoutent du Renom et du Sceau (« L'Empire et l'Église »).
  Le Droit part de 50. Une succession pose celui de l'héritier (« Ce qu'une succession entraîne ») ; un événement, un geste, une loi
  de succession changée, le clergé, un privilège et les lois le déplacent ; et, sous 50, il se relève de 0,25 par mois dans
  une maison suivie dont le chef est majeur.
- **Les modificateurs.** Chaque jauge pose au pays, dans le registre des
  modificateurs, sous la source `jauge:<jauge>:<maison>`, une valeur par point
  d'écart à son neutre : Concorde → départs (−5 % par point : à −3, +15 % de
  départs), Renom → commerce (+0,1 % par point), Droit → prélèvement (+0,2 %
  par point au-dessus de 50). À son neutre, une jauge ne pose rien : avant le
  premier mois, le monde est celui d'avant les jauges.
- **Les gestes.** `depenser_jauge` (`maison`, `geste`) dépense les points d'un
  geste des données et déplace sa jauge : « Affermir la concorde » (50 de
  Plume, +1 Concorde), « Asseoir le droit » (30 de Sceau, +10 Droit). Le dépôt
  refuse, avec sa raison, une maison inconnue, un geste inconnu, des points
  insuffisants (en comptant les gestes déjà déposés pour le tick) ou une jauge
  déjà à sa borne. Le geste s'applique à l'étape des intentions — la maison,
  vérifiée au dépôt, n'y est pas relue dans le registre — et repose les
  modificateurs du pays au même tick. Les deux raisons de points disent leurs
  nombres en points, au dixième, avec une virgule, et accordent le participe
  (`point` et `demandé`, `disponible` sous 2, `points`, `demandés`,
  `disponibles` au-delà) : « pas assez de points de Plume : 50 points demandés,
  1,5 point disponible » ; « Concorde déjà à sa borne : 3 points ». Le panneau
  du pays (« Gestes des jauges ») dépose ce même geste par `POST /intention`, et
  `/pays` sert `refus` dans ces mêmes mots.
- **Améliorer une province.** `ameliorer_une_province` (`maison`, `cell`), du
  joueur (`POST /intention`) ou de l'IA (`jouer_ia`), par `recevoir_intention` :
  le geste qui ne s'épuise jamais. Pour une cellule au niveau `k` (0 si elle n'a
  jamais été améliorée), le niveau suivant coûte `cout_premier_niveau ×
  facteur_par_niveau ** k` points de Plume (`[amelioration_de_province]` des
  données) : 6, 9, 13,5, 20,25… sans arrondi ; les raisons l'écrivent au dixième.
  Un chef de gestion 1 gagne 0,5 point par mois : le premier niveau est payable
  en douze mois. Le niveau est `World.niveaux_de_province` (cell_id → entier ≥ 1,
  seules les cellules améliorées, dans `to_dict()` sous `niveaux_de_province`
  seulement s'il n'est pas vide) : il appartient à la cellule, pas à la maison,
  et reste à la cellule si son maître change. Le dépôt refuse, avec sa raison et
  sans rien écrire : une maison inconnue ou mal formée, un `cell` qui n'est pas
  un entier, une cellule inconnue, une cellule que la maison ne commande pas
  (`raisons.gouverne` : ni son bourg ni celui d'un vassal du pays dont elle est la
  tête ; « pas sur vos terres : le bourg de la cellule N est à 'x' », comme les
  bâtiments), une Plume insuffisante. Chaque niveau ouvre aussi une place de plus à
  bâtir (« Les bâtiments de province »). **La Plume engagée est commune** : la
  Plume disponible au dépôt est l'état de la maison moins le coût de tous ses
  gestes déjà déposés pour le tick, `depenser_jauge` et `ameliorer_une_province`
  ensemble (une cellule redéposée coûte le niveau d'après), et de tout autre geste qui coûte des points
  (`intentions.points_libres` : une alliance, une garantie, une loi, une réponse à une requête) ; `verifier_geste`
  compte aussi les améliorations déposées, pour que le tick ne lève jamais
  `JaugeInvalide`. À l'étape des intentions, la Plume est revérifiée sans relire
  le registre ni les maîtres, puis : la Plume baisse du coût, le niveau monte de
  1, `amelioration_de_province` (« Province améliorée », récolte +2 %, portée
  cellule) se pose sur la cellule sous la source `jauge:province:<cell_id>-<niveau>`.
  Chaque niveau a sa pose : au niveau 2, le facteur de récolte vaut 1,04. Comme
  les intentions précèdent le calcul des facteurs du tick, la pose agit dès le
  tick où le geste s'applique. Les retraits de `poser_les_modificateurs` se
  limitent aux sources `jauge:<nom>:` des jauges des règles : les poses de
  province survivent au mois et aux gestes, et `lire_regles` refuse une jauge
  nommée `province`. L'économie reste physique : le geste ne
  coûte et ne crée aucun kilo ; son modificateur multiplie une récolte que le
  moteur lisait déjà. `/pays` sert, sous `jauges.amelioration`, le `nom`, le
  `dit`, la `reserve`, le `modificateur` (nom, grandeur, nom de la grandeur,
  valeur par niveau) et les `provinces` dont la maison tient elle-même le bourg,
  triées par cell_id : `cell_id`, `niveau`, `cout` du suivant et `refus` (la
  raison du dépôt, ou `null`, sans compter les gestes déjà déposés).
  `jauges.gestes` (deux gestes, ceux du panneau), `grandeurs` et `modificateurs`
  ne changent pas. L'IA dépose la même intention, une par mois au plus
  (`ia._proposition_d_amelioration`), avec la Plume qui dépasse le plus cher de ses
  gestes de jauge : d'abord là où il n'y a plus de place pour bâtir et où un niveau
  en ouvre une (raison `place_a_ouvrir`), sinon à la province la moins améliorée
  (`plume_de_reste`), la plus peuplée à égalité.
- **L'IA.** Le jour du mois où elle règle sa part, une maison de l'IA dépose
  **au plus un** geste de jauge, le premier qui tient, par `recevoir_intention`
  et avec sa raison : (1) « Affermir la concorde » si sa Concorde est sous son
  neutre et que sa Plume paie le geste (raison `concorde_sous_son_neutre` :
  `concorde`, `neutre`, `plume`, `cout`) ; (2) sinon « Asseoir le droit » si son
  Droit est strictement sous le seuil des données (`[ia] droit_bas`, 70) et que
  son Sceau paie le geste (raison `droit_sous_son_seuil` : `droit` et `sceau`
  lus sur le monde à la décision, `seuil` lu dans les données, `cout` copié du
  geste). La Concorde passe d'abord : un pays qui se défait se recoud avant
  d'asseoir son souverain. Un seul geste par maison et par mois : Unity refuse
  deux ordres de même type, même maison, même jour. Le joueur qui dépose la
  même intention obtient le même monde : mêmes coûts (30 de Sceau
  pour +10 de Droit), mêmes refus. Le Droit ne baisse que par une succession,
  une réponse à un événement ou une loi changée : à 70, l'IA s'arrête ; aucun geste ne dépense l'Épée ; `/pays` ne sert pas
  le seuil de l'IA. `lire_regles` lit la table `[ia]` dans `Regles.ia` et refuse
  (`JaugeInvalide`, motif `ia.droit_bas`) une table absente, un `droit_bas` qui
  n'est pas un nombre fini (un booléen compris) ou hors de
  `minimum < droit_bas ≤ maximum` de la jauge `droit`.
  Elle répond aussi à l'événement à choix de sa maison, le même jour du mois, après
  son geste de jauge : une raison par règle, `sans_lieu_a_secourir`,
  `grenier_au_dessus_de_sa_reserve`, `grenier_sous_sa_reserve` ou `ni_grain_ni_concorde` (voir « Les événements à
  choix », dans « Les modificateurs »).

**Niveau 2**, plausible, jamais sourcé : toutes les valeurs de
`data/jauges.toml`, dont les trois de l'amélioration d'une province (6 points
pour le premier niveau, ×1,5 par niveau, +2 % de récolte par niveau) et le seuil
de Droit de l'IA (70, réglable). **Niveau 3**, pas simulé : les causes du Renom par la guerre.

## Les bâtiments de province

`sim/batiments.py` et `data/batiments.toml` (VISION.md, « Les gestes d'un
pays »). Un bâtiment de province se pose dans une
cellule — la province, à l'échelle d'EU4 — depuis la carte, sans descendre en
3D, ou depuis la ville, sur une parcelle du plan du bourg (« La parcelle »,
plus bas).

**Qui bâtit** (`raisons.gouverne`). Le maître du bourg, ou la tête du pays chez ses vassaux, à ses propres
frais : le prince prend le grain à son grenier et les pièces à son trésor, le bâtiment sert la province de
son vassal. Un pays n'a que quelques provinces dont le prince tient lui-même le bourg ; il gouverne toutes
les autres.

**Les places** (`[places]`). Une province porte cinq bâtiments, un de plus par niveau où on l'améliore, dix au
plus : il faut choisir. Un chantier commandé ou ouvert prend sa place. `places_de_la_province` rend les prises
et le total.

**Ce que la terre permet** (`exige`, `faute`). Une liste de conditions dont une au moins tient toute entière : un
relief, un gisement de la carte, une terre où l'histoire atteste la chose (les sources salées de Salins et les
mines des Hurtières en Savoie, celles de Cogne au val d'Aoste), un littoral, un ensoleillement, un bourg assez
peuplé, un bâtiment déjà bâti. Sans condition, toute terre convient. Le refus dit ce qui manque dans les mots des
données (« il faut une terre de montagne »).

**Les spécialités** (`groupe`, `produits`). Une province n'en a qu'une, qui prend une de ses places : vignoble,
alpage, bergerie, saline, mine ou draperie. Achevée, elle ne pose aucun modificateur : elle ajoute à ce que sa
province produit tant de kilos d'un bien par millier d'habitants (« Ce que donne la terre, ce que font les métiers »).
Ces kilos emploient leurs matières, entrent aux magasins de la province et se vendent là où ils valent plus. Une mine
donne du cuivre, de l'alun ou du fer selon ce que la terre porte (`produit_ici`).

**Les données.** Chaque bâtiment dit ses journées de travail (une personne,
un jour), ses bras par jour au plus, son prix en florins (`pieces`, et
`pieces_par_millier` d'habitants de la province), ses modificateurs et
s'il est seul de sa sorte dans une province. Un champ optionnel `genre`
(« m » par défaut, ou « f ») accorde le refus du doublon (« un seul moulin »,
« une seule grange »). `lire_types` refuse un champ inconnu, un `genre` qui
n'est ni « m » ni « f », un modificateur absent de `data/modificateurs.toml`
ou qui ne se pose pas sur une cellule, un prix négatif, une condition ou un bien
inconnus, et des conditions sans leur `faute`. Dix-sept natures, un
seul grenier et un seul trésor pour les payer (niveau 2, plausibles, non sourcés) :

| bâtiment | journées | bras par jour | coût au salaire de base | florins | ce qu'il fait |
|---|---|---|---|---|---|
| le moulin | 600 | 20 | 1 800 kg | 80, et 3 par millier d'habitants | `moulin` : récolte +0,10 |
| le marché | 900 | 30 | 2 700 kg | 150, et 7 | `marche` : commerce +0,20 |
| la grange | 400 | 20 | 1 200 kg | 50, et 2 | `grange` : départs −0,25 |
| la caserne | 800 | 25 | 2 400 kg | 100, et 5,5 | aucun modificateur : achevée dans la capitale, elle ouvre la levée (« La guerre ») |
| la halle aux marchands | 2 000 | 35 | 6 000 kg | 200, et 8 | `halle` : ventes +0,15 |
| la châtellenie | 1 500 | 25 | 4 500 kg | 250, et 6 | `chatellenie` : impôt +0,10 |
| la forteresse | 6 000 | 50 | 18 000 kg | 400, et 10 | `forteresse` : tenue d'un siège +0,30 |
| l'hôtel-Dieu | 1 800 | 25 | 5 400 kg | 150, et 5 | `hotel_dieu` : mort ordinaire −0,05 |
| l'arsenal | 1 800 | 30 | 5 400 kg | 200, et 5 | `arsenal` : levée +0,10 |
| le canal d'arrosage | 2 400 | 30 | 7 200 kg | 100, et 4 | `canal` : récolte +0,08 ; une terre de pente |
| l'hospice de col | 1 200 | 20 | 3 600 kg | 200, et 2 | `hospice` : journées des marchands −0,25 ; une montagne |
| le vignoble | 3 000 | 35 | 9 000 kg | 500, et 20 | 7 200 kg de vin par an et par millier d'habitants |
| l'alpage | 2 500 | 30 | 7 500 kg | 400, et 18 | 3 400 kg de fromages |
| la bergerie | 2 200 | 30 | 6 600 kg | 400, et 16 | 700 kg de laine |
| la saline | 3 500 | 35 | 10 500 kg | 500, et 20 | 12 500 kg de sel |
| la mine | 4 000 | 40 | 12 000 kg | 600, et 22 | 3 900 kg de fer, 920 de cuivre ou 2 200 d'alun |
| la draperie | 4 000 | 40 | 12 000 kg | 800, et 24 | 350 kg de draps ; une halle et un bourg de 10 000 habitants |

Ce qu'une spécialité produit ce mois-là suit le prix de son bien et de ce qu'elle emploie.

Les florins paient la pierre, le bois et les maîtres d'œuvre d'un bâtiment qui sert
toute la province : ils passent d'un coup, le jour où le chantier s'ouvre, du trésor à la
bourse du bourg (« La monnaie et le trésor »). Le grain paie les journées, au fil du
chantier. `cout_pieces` dit le prix du jour, arrondi au florin.

Le marché ne crée aucun kilo : il multiplie par 1,20 la capacité de chaque
arête terrestre qui touche sa cellule (`_capacite_modifiee`, lue au bourg) ;
ce qui passe en plus est du grain qui existait déjà. La grange multiplie par
0,75 la part des foyers qui partent de chacun des lieux de sa cellule
(`departs.appliquer_departs`) ; les partants restent des foyers entiers. Aucun
code du moteur ne change : les deux grandeurs étaient déjà lues. 3 000 kg au
grenier paient le moulin et la grange, pas le marché en plus : le refus dit
ses chiffres.

**Le geste.** `batir_dans_une_province` (`maison`, `cell`, `nature`), du joueur
ou de l'IA, se refuse avec sa raison : bâtiment ou maison inconnus, cellule
inconnue, province que la maison ne commande pas (« pas sur vos terres »), un second
bâtiment de la même sorte ou une seconde spécialité dans la province (déposés ou bâtis), une terre qui ne
s'y prête pas, une province sans place, un grenier qui ne paie pas toutes
ses journées au salaire du bourg (coût et durée modifiés compris, en comptant
les bâtiments déjà déposés pour le tick), un trésor qui n'a pas son prix (« le trésor ne
suffit pas », ce que les gestes déposés ont engagé ôté), ou moins de paysans dans la cellule
que ses bras d'un jour (« pas assez de bras »). À l'étape des intentions, `poser` ouvre le chantier
dans `World.batiments_de_province`, ses journées comptées par
`ajuster_journees`. Le service n'accepte ce geste du joueur que pour sa
maison, une fois son départ appliqué.

**La parcelle** (niveau 2, plausible, jamais sourcée). Le geste accepte un
champ facultatif `parcelle` : l'identifiant d'une parcelle du plan de la
cellule, où le bâtiment se tient. C'est ainsi que la ville pose la caserne
« sur une parcelle, comme une maison ». Absent ou `null`, le geste reste celui
de la carte. Après les refus ci-dessus, la parcelle se refuse avec sa raison :
pas un entier (« parcelle invalide »), absente du plan (« parcelle absente du
plan »), encore en chantier (« parcelle en chantier : 1 (5/20 journées) »),
ou prise (« parcelle déjà bâtie » ou « déjà promise », voir « Le plan du
bourg »). Le bâtiment garde sa parcelle dans `BatimentDeProvince.parcelle`, et
la garde quand une place tombe. `en_document` (donc `to_dict`, `/pays` et
l'empreinte) n'écrit la clé `parcelle` que si elle existe : un bâtiment posé
depuis la carte a les mêmes octets qu'avant. **Un seul chantier, un seul
prix** : la parcelle ne change ni les journées, ni les bras, ni le grain de
`data/batiments.toml`. Le bâtiment n'entre pas dans `plan.batiments`, et
`poser_batiment` garde ses trois natures. Les matériaux, l'emprise propre du
bâtiment (il prend toute sa parcelle, à la vue de la dessiner) et son
orientation restent de niveau 3.

**Le chantier.** Chaque jour, après les chantiers du plan et avant la
production, `avancer` prend pour chaque bâtiment en chantier au plus ses bras
d'un jour parmi les paysans de la cellule : ils deviennent ouvriers pour la
journée et comptent au bourg (`ouvriers_du_jour`), où ils manquent aux champs ;
leur salaire (`salaire_journee_kg`) quitte le grenier de la maison et entre au
panier du bourg et de la cellule, où ils le mangent. Le lendemain, les
chantiers du plan les rendent aux champs, comme leurs propres ouvriers. Sans
grain pour payer ou sans paysans, le chantier attend. La maison est vérifiée
au dépôt seulement : le tick ne relit jamais les maîtres.
Quand une place tombe, ses bâtiments et chantiers de province passent à
l'assiégeant, qui paie désormais les journées qui restent (`guerre.tomber`) ;
pendant le siège, aucun chantier de la cellule n'avance : le grain du payeur
n'y entre pas. Achevé, le bâtiment pose ses modificateurs sur sa cellule, sous la
source `batiment:<nature>-<identifiant>` : le moulin y récolte exactement 10 %
de grain en plus (mesuré au tick qui suit l'achèvement, contre le même monde
sans sa pose). La récolte perdue par ses ouvriers n'est pas encore comptée
dans `recolte_perdue_par_chantier` (niveau 3).

**L'IA.** Le jour du mois où elle règle sa part, une maison de l'IA pèse les
quatre bâtiments pour la cellule de sa capitale, en cinq règles :

1. elle n'a aucun bâtiment de province en chantier (ni déposé en attente) :
   un chantier à la fois ;
2. elle ne trace pas de route et n'ouvre pas son grenier ce jour-là ;
3. le bâtiment n'est pas encore bâti ni déposé, son grenier dépasse sa
   réserve voulue plus le coût de ce bâtiment, et son trésor sa réserve de pièces plus
   son prix (« La monnaie et le trésor ») ;
4. elle prend le premier dont la raison tient, dans cet ordre : le **moulin**
   (`moulin_quand_le_grenier_le_permet`, le grain nourrit tout le reste) ; la
   **caserne**, si une place est à prendre (`caserne_pour_la_guerre` : le bourg
   le plus proche d'un ennemi ou, la paix mûre, d'un rival, à portée de marche ;
   sa raison porte le pays `cible`, « Les décisions et les gestes de l'IA ») ou,
   pour la tête d'un pays sans caserne, si un pays la menace
   (`caserne_contre_une_menace` : `cible` est le plus fort des pays plus forts
   qu'elle, à portée de marche, qui lui font la guerre ou auraient une raison de
   la lui faire, ses alliés et ceux que l'hommage lie à elle exceptés,
   `Lecture.menaces`) ; la
   **grange**, si la province perd des gens
   (`grange_quand_les_gens_partent` : sur les trente derniers jours, la somme
   des `partis` des lieux de la cellule dépasse celle de leurs `arrives`,
   `flux.flux_de_lieu`) ; le **marché**, si la province commerce par ses
   frontières (`marche_quand_la_province_commerce` : la somme des `envoye_kg`
   et `recu_kg` de `flux.commerce_par_voisine` sur la cellule est positive) ;
5. elle dépose par `recevoir_intention`, avec sa raison (`place`,
   `jours_de_marche` et `maitre_de_la_place`, ou `partis_30j`,
   `arrives_30j`, ou `commerce_30j_kg`, ou `cible` seule contre une menace ;
   puis `grenier_nourriture_kg`, `reserve_voulue_kg`, `cout_kg`).

La tête d'un pays qui n'a de caserne ni bâtie, ni en chantier, ni déposée dans sa capitale **lui garde la dernière
place libre** de la province : aucun autre bâtiment ne la prend, ni ici ni au-delà de sa capitale. Une caserne est la
condition de toute levée et demande des semaines de travail : une province pleine d'autres bâtiments laisserait le pays
sans armée à lever quand la menace vient. Un vassal ne garde rien.

Sa réserve voulue compte les salaires qui restent à payer à ses bâtiments de
province. Le joueur qui dépose la même intention obtient le même monde. L'ordre
est fixé : l'IA ne compare pas des kilos à des foyers, chaque raison se lit sur
le monde.

**Au-delà de sa capitale** (`ia._batiment_du_royaume`). Le jour où elle n'y bâtit pas et ne fait pas la guerre, la
tête d'un pays cherche dans toutes ses provinces et celles de ses vassaux, la plus peuplée d'abord, le premier
besoin de cette liste qu'elle peut servir : la **spécialité** qui rapporterait le plus aux prix du jour
(`specialite_pour_vendre_au_loin`), la **châtellenie**, la **halle** là où l'on vend beaucoup au loin, le **moulin**, le
**canal**, l'**hospice** là où passent des marchands, l'**hôtel-Dieu**, le **marché**. Un bâtiment de province n'est
pas une urgence : il lui faut au trésor deux fois son prix au-delà de sa réserve, et le grain de ses journées
au-delà de celle du grenier. La place gardée pour la caserne n'est pas à prendre. Un seigneur n'en décide pas pour
le pays.

`GET /pays` sert les bâtiments et chantiers des cellules du pays ; `to_dict()`
les porte sous `batiments_de_province` dès qu'il y en a un. `GET /plan?cell=X`
sert ceux de sa cellule (« Le plan du bourg »).

## Les missions

`sim/missions.py` et `data/missions.toml`. Un arbre de missions écrit à la main pour un pays, celui de la
Savoie, dix-huit missions du comté à la couronne. Aucune n'est obligatoire ; un pays sans arbre n'en a pas.
Les faits d'histoire qu'elles nomment ont leur source ; leurs seuils et leurs récompenses sont de **niveau 2**.

**Une mission demande un état du monde**, jamais un geste. Chacun de ses `buts` se mesure sur le monde
(`mesurer` : ce que le pays a, ce qu'il faut) : des provinces tenues, une maison vassale, une foire, des péages,
des bâtiments, des spécialités, des habitants, un trésor, une dette éteinte, des alliés, l'opinion d'une maison,
la part des gens de ses vassaux dont le seigneur lui est fidèle, des lois données, la loyauté de son clergé, le titre que porte son
prince, l'estime de l'empereur du jour, le Renom, la Concorde, le Droit. Un pays qui l'a déjà le jour où elle s'ouvre peut la prendre
aussitôt.

**Son état** (`etat_de`) : `fermee` tant que celles d'avant elle (`apres`) ne sont pas accomplies, `ouverte`,
`prete` quand tous ses buts sont atteints, puis `accomplie`.

**La prendre** est un geste (`accomplir_mission`, `maison`, `mission`), de la seule tête du pays : le joueur
depuis sa page, l'IA le jour de sa part, sans rien de plus que lui. Au tick, ses buts se mesurent encore ; s'ils ne
tiennent plus, rien ne se passe et elle reste à prendre. `World.missions` garde, par maison, le jour de chacune ;
`to_dict()` le porte dès qu'il y en a une.

**Elle donne ce qu'un autre geste sait déjà donner** : des points de Plume, de Sceau ou d'Épée, du Renom ou du
Droit, un modificateur daté posé province par province sous la source `mission:<id>-<cell_id>`, et des **droits**
sur des terres. Jamais une pièce, un kilo, un homme ni une terre. Un droit est une revendication de plus
(`World.revendications`), datée de l'année où elle est gagnée : une raison de déclarer la guerre au pays qui tient
cette terre, comme celles de l'histoire. Il ne se gagne pas sur une terre déjà au pays.

**Lire l'arbre.** `lire_arbres` refuse une mission sans place à elle, une mission d'avant qui ne serait pas
au-dessus, un trait qu'une autre mission couperait, un but, une grandeur ou une terre mal nommés.

## La province servie, vue dérivée

`GET /province?cell=N[&maison=M]` sert en un document ce que lit le panneau
d'une province (`sim/province_servie.py`), au tick courant et sous le verrou du
tick. Rien ne s'y stocke ni ne s'y décide : c'est une lecture du monde.

- `nom`, `seigneur`, `habitants`, `surface_km2` et `lieux` (rang, nom,
  habitants, maître, réserve en jours). `tenue` dit à qui est le bourg pour la
  maison `M` : `vous`, `vassal` (à n'importe quel degré), `autre` ou `personne`.
- `grain` : la réserve, et ce que la province récolte, donne à ses maîtres,
  reçoit et envoie **par jour**, en moyenne des `jours` observés de la fenêtre
  des flux (« Les flux sur trente jours »). `mange_par_jour_kg` est le besoin de
  ses habitants d'aujourd'hui. Avant le premier jour joué, les moyennes valent
  `null`, jamais zéro.
- `modificateurs` : les poses qui touchent la province, regroupées par nom,
  source et durée ; chaque effet dit sa valeur au bourg et autour.
- `batiments` : les natures de `data/batiments.toml`, dans l'ordre du fichier, chacune `absent`,
  `commande` (déposé pour le jour suivant), `chantier` ou `bati`. Une nature
  absente porte son prix en grain et en `florins`, ses `jours` au mieux et son refus. Une spécialité
  dit son `groupe`, son `bien` et sa `vente` : le `marche` (la voisine qui en paierait le plus, route payée), les
  `florins_par_an` qui y partent et ce que l'impôt en porterait en un an au trésor de `M` (`au_tresor`), aux prix
  d'aujourd'hui ; `null` quand la province en a déjà une autre ou que sa terre ne s'y prête pas.
- `places` : `prises` et `toutes`, les chantiers et les commandes de `M` compris.
- `amelioration` : le niveau, celles déjà commandées, le prix de la suivante,
  son effet, les `places` qu'elle ouvre, son refus.
- `declaration` : la guerre au pays qui tient le bourg, son refus ou sa raison ;
  `null` dans le pays de `M`.
- `peste` : `null` quand aucune vague ne court et que rien n'est fermé ici ;
  sinon les `malades` et les `morts` de la terre, `aux_portes`, `fermee` et
  `jours_avant_ouverture`, ce qu'un geste déposé fera demain (`commandee`), ce
  que les gardes coûtent à la `recolte`, et le `refus` du geste.

Un refus est `null` exactement quand le dépôt accepterait le geste au même
instant : la vue appelle les vérifications du dépôt et ne fait que récrire leur
raison dans les mots du joueur, sans identifiant et avec les unités. Sans
`maison`, aucun geste n'a de prix ; une maison ou une cellule inconnue répond 404.

## La saison et le temps qu'il fait, vue dérivée

`GET /temps?cell=N` sert la saison d'une terre, le temps du jour et ses douze
mois (`sim/temps.py`, chiffres de `data/temps.toml`, **niveau 2**). **Le temps se
lit et n'agit sur rien** : ni la récolte, ni la marche, ni le sol d'un champ de
bataille ne le relisent. Il a son propre hasard, tiré de la graine du monde, de
la cellule et de l'épisode : le lire ne décale aucun tirage, et le même jour
rend toujours le même ciel.

- **La saison** est celle du calendrier (`champ.saison_du_jour`). `recolte` est
  le facteur de saison du moteur pour ce jour (« Le rendement agricole et sa
  variabilité ») : cela, oui, le monde le vit.
- **La température** suit la durée du jour de la terre avec trente jours de
  retard. Sa moyenne annuelle vient du plus long jour (du Caire à la Laponie),
  moins ce que le relief ôte ; son amplitude grandit loin de la mer.
- **Le ciel** se tire par épisodes de deux à six jours : mouillé avec la chance
  que donne la pluie annuelle de la terre et la saison, sec sinon. Il neige sous
  1 °C, il tonne parfois au-dessus de 17 °C ; un ciel clair est de gel ou de
  chaleur à ses extrêmes. Il se décide une fois, à la température du milieu de
  l'épisode.
- **`mois`** : premier et dernier jour, saison, température ordinaire et récolte
  de chaque mois, lus à son milieu.

La durée du jour passe par un cosinus : elle est arrondie avant tout ce qui en
dépend, pour que chaque machine serve le même degré.

## Les alertes et les nouvelles, vue dérivée

`GET /alertes?maison=M` sert ce qui réclame l'œil d'une maison et les faits de
son année (`sim/alertes.py`, seuils et noms de `data/alertes.toml`). Rien ne s'y
stocke : tout se lit sur l'état du monde au tick courant.

**Une alerte** dure tant que sa cause dure et se tait avec elle ; un fait d'un
jour (un feu, une place prise, une victoire) reste signalé quelques jours. Les
sortes vont de la plus grave à la moins grave :

| gravité | sortes |
|---|---|
| `danger` | `siege`, `attaque` (une armée ennemie marche sur un lieu ou s'y tient), `bataille`, `peste`, `famine`, `fievre`, `incendie`, `guerre`, `appel` (un allié attaqué, un protégé), `revolte` (d'un vassal), `perte`, `defaite` |
| `attention` | `evenement`, `complot` (on complote à la cour : dès le premier signe, et nommé au soupçon ; elle mène à la page `famille`), `mariage` (une demande attend la réponse de la maison), `maladie` (son chef ou son premier héritier), `sans_heritier`, `menace` (un pays qui convoite une terre et que rien ne retient plus), `agent` (un agent surpris attend la réponse de la maison), `excommunie` (son prince l'est, ou son clergé est sur le point de s'en plaindre au pape), `election` (le trône de l'Empire est à prendre, pour qui y a une voix ou pourrait s'y présenter), `vivres`, `grenier` (vide, ou trop bas pour les chantiers ouverts), `reserve`, `dette` (un intérêt impayé, un terme que le trésor ne paiera pas), `refus` (un vassal ne rend plus ses devoirs), `ordre` (la noblesse, les villes ou le clergé, mécontents), `chantier`, `cherte` (un bien renchérit d'une fois et demie dans une province du pays : lequel, où, et pourquoi), `rupture` (une promesse finie) |
| `information` | `offre` (une paix proposée), `pacte` (une alliance proposée), `hommage` (le vassal révolté d'un autre s'offre), `terre` (un marché proposé), `deuil` (un mort de la maison), `conseil` (une charge vide, et quelqu'un pour la prendre), `titre` (tout y est pour le demander, et celui qui l'accorde dirait oui), `empereur` (un empereur élu ou déposé), `concile` (il attend sa réponse, ou il a voté), `intrigue` (la sienne a abouti, ou s'est arrêtée) |
| `bonne` | `mission` (ses buts sont atteints, elle est à prendre), `alliance`, `cadeau`, `naissance`, `victoire`, `prise`, `acheve` |

Chaque sorte présente porte son nombre de cas et les cas eux-mêmes, le plus
pressant d'abord : la phrase entière (`dit`), la même chose en deux mots
(`lieu`, `mesure`), le lieu où elle mène et une `cle` qui ne change pas tant que
la cause dure. Un compte nul s'y dit en mots (« vide », « aujourd'hui »,
« dernier jour »), jamais « 0 jour ». La guerre, la peste et la famine se signalent aussi chez les vassaux
(`tenue`) ; le grain, les chantiers, les armées et les siens, chez la maison seule.
Les cas des siens mènent au siège de la maison, une demande en mariage à sa décision
(« La famille »).

Un cas qui mène ailleurs qu'à une terre porte `vers` : `{ou, quoi, sujet}`, la même
destination qu'une page servie (« Les pages servies »).

Une phrase donne à un pays son article (« la France déclare la guerre au
Portugal ») : celui de son premier mot dans `data/articles.toml`
(`sim/phrases.py`), où tous les pays de 1400 sont déclarés, même ceux qui n'en
prennent pas. Un titre y perd sa majuscule (« Comté de Genève » sur la carte, « le
comté de Genève » dans une phrase) : ces mots sont la liste `communs`.

**Une nouvelle** est un fait daté que le monde garde déjà : une guerre déclarée,
une place prise, une bataille, une paix, un hommage, une mission accomplie, où que ce soit ; un feu, une
fièvre, une famine, un chantier achevé, chez la maison. `chez_vous` dit si elle
ou un de ses vassaux y est mêlé. Elles tiennent un an.

**Les nouvelles de la cour** (`complot`) : un complot pris, une arrestation, un éloignement, un retour, chez la maison et ses
vassaux suivis.

**Les nouvelles des intrigues** (`intrigue`, `agent`) : la fin des siennes, l'agent surpris chez elle ou des siens surpris
ailleurs, le droit qu'un pays retrouve sur une terre et les agents que les autres dénoncent. Le reste ne se dit pas.

**Les nouvelles de l'Empire et de l'Église** (`empereur`, `titre`, `excommunie`, `concile`) disent tout ce que `World.empire.faits` et
`World.eglise.faits` gardent : les candidats, l'élu, un trône vide ou un vote sans élu, un titre accordé, un pays qui change de pape,
une excommunication et sa fin, un concile. L'empereur mort ou déposé y garde son nom.

**Les nouvelles des familles** viennent de la chronique (« La famille »), lue par
la fin jusqu'au premier fait d'un an : chez la maison et ses vassaux suivis, les
naissances et les morts (`naissance`, `deuil`), les mariages (`mariage`) et les
successions (`deuil`), les apanages, les héritages, les retours et le départ d'un
prétendant (`terre`) ; ailleurs, seulement la succession du chef d'une maison qui
règne, précédée du nom de son pays, et le mariage d'un chef (celui d'aujourd'hui ou
son prédécesseur). Un mariage ou un héritage noté dans les deux maisons ne fait qu'une nouvelle.
La phrase est celle de la chronique servie (`famille_servie.dire_le_fait`).

**La peste** compte un cas par terre malade de la maison ou d'un vassal, avec ses
malades ; une terre saine et ouverte de la maison qui a un foyer à ses portes en
est un aussi, tant qu'elle ne se ferme pas. Les provinces dont elle tient le bourg passent d'abord. Sa nouvelle dit d'où elle est venue,
ses malades et ses morts ; ailleurs, seule la naissance d'une vague s'annonce.
Une ville dessinée est la seule à avoir la fièvre et à brûler.

## Le registre d'un pays, vue dérivée

`GET /registre?maison=M` sert en une fois les listes que le joueur consulte
(`sim/registre.py`). Rien ne s'y stocke non plus.

- **`nom`** : le pays que la maison tient, tel que la carte l'écrit : sa terre de
  départ, ou la puissance où elle siège quand elle règne sur plusieurs
  (`pays_servis.noms_des_pays_tenus`). Les alertes nomment chacun de même.
- **`terres`** : une ligne par cellule où la maison ou un vassal tient un lieu.
  Ses habitants, sa réserve (en kilos et en jours), sa plus longue faim et sa
  récolte de trente jours ne comptent que ces lieux-là, jamais ceux d'un autre
  pays. `tenue` et `seigneur` disent à qui est le bourg. `reserve_jours` est nul
  d'une terre sans habitants, et 0 d'une terre plus endettée que garnie.
- **`vassaux`** : une ligne par vassal direct. Ses lieux et ses habitants
  comptent aussi ceux de ses propres vassaux ; `grenier_kg` est le sien seul,
  et `lieu` nomme son siège.
- **`chantiers`** : ceux qui sont ouverts, dans les villes dessinées puis dans
  les provinces : ce qui s'y bâtit (`ouvrage`, son code), la part faite, les
  jours qui restent avec tous leurs bras, et ce qui les a arrêtés au dernier
  jour. Les alertes lisent la même liste.

## Les pages servies et les décisions, vue dérivée

Une page du pays est écrite par le monde et dessinée par l'écran : la vue n'y décide ni un
nombre, ni un mot, ni un refus. `sim/pages.py` en tient le vocabulaire et la lecture ; chaque
matière a son module (`diplomatie_servie.py`, `tresor_servi.py`, `negoce_servi.py`, `dette_servie.py`, `terres_servies.py`,
`missions_servies.py`, `vassaux_servis.py`, `ordres_servis.py`, `requetes_servies.py`, `famille_pages.py`,
`maison_servie.py`, `intrigue_servie.py`, `empire_servi.py`, `decisions_servies.py`). Lire une page ne change rien au monde.

`GET /page?maison=M&nom=N[&sujet=S]` : `{maison, tick, date, page, sujet, titre, icone, ecu,
sections}`. Les pages : `affaires` (ce qui attend une réponse, les guerres et leurs camps, les
alliés qu'on peut appeler, qui convoite le pays et ce qui l'en retient, les promesses, les
trêves), `pays_du_monde`, `pays` (`sujet`, la maison lue : ce qu'elle pense de vous et pourquoi,
ses forces, ses liens, qui viendrait si l'un attaquait l'autre, les terres qu'il vendrait et celles qu'il
achèterait, avec leur prix), `tresor` (« La monnaie »), `commerce` (le péage, les foires, ce qu'on achète et
vend à chaque voisin, le grenier au marché), `dettes` (les prêts, les gages, qui prêterait, la
monnaie), `missions` (« Les missions »), `vassaux` (ce qu'on demande à tous, chacun avec son humeur, les pays qui
prêtent hommage), `vassal` (`sujet`, l'un d'eux : son humeur raison par raison, ses devoirs, ses privilèges, ses
terres), `ordres` (ce que chaque ordre pèse et pense, raison par raison, ce qu'il en fait, les privilèges à lui accorder),
`lois` (par domaine, ce qu'elle change, son prix, son refus), `conseil` (par charge, qui la tient et qui pourrait la tenir :
ce qu'il rapporterait, ses gages, ce que les ordres pensent de lui et, s'il est de la cour, ce qu'il pense de vous),
`famille` (qui gouverne ; à votre cour, les six au plus qui pensent le plus de mal de qui gouverne ; ce qui se trame (« Les
complots ») ; qui lui succéderait, les autres, ce que donnerait la mort du chef, la loi de succession), `personne` (`sujet`, quelqu'un du monde : ce qu'il est et
ce qu'il sait faire ; quelqu'un de la cour, ce qu'il pense de vous cause par cause avec le don et les promesses, ce qu'on peut en faire (l'éloigner, l'arrêter), puis ses
liens et, passé ±10, les deux qu'il aime le mieux et les deux qu'il aime le moins ; un des siens, qui l'élève et qui il
pourrait épouser, trois au plus de ceux qui diraient non), `intrigue` (la vôtre, ce qu'il en reste et ce qu'elle risque, vos hommes, vos droits et ceux
qu'on a contre vous, où l'on peut intriguer), `intriguer` (`sujet`, un pays : qui mènerait et qui garde sa cour, ce que votre homme y
voit, chaque intrigue avec ses mois, son prix et son risque), `empire` (votre titre et le suivant, condition par condition, avec ce
qu'en pense qui l'accorde ; le trône, ses candidats et les voix de chacun ce jour-là), `eglise` (votre pape et les autres, qui les
suit, ce que changer vous coûterait, votre excommunication, le concile), `bandeau` (une rangée par case du haut de l'écran). Une page inconnue, une maison ou un sujet inconnus
reçoivent 404 ; un paramètre de trop, double ou absent, 400.

- **Une section** : `titre`, `droite` (ce que sa dernière colonne compte), `vide` (ce qu'on y lit
  sans rangée), `forme` (`liste` ; `mesure`, un grand chiffre ; `reglage`, un choix parmi
  plusieurs ; `arbre`, des rangées placées et reliées), `rangees`, `gestes`.
- **Une rangée** : `cle` (elle ne change pas tant que la chose dure), `icone` ou `ecu`, `nom`,
  `ton`, `cases` (`{icone, texte, ton}`), `part` (une jauge, de 0 à 1), `bulle` (`{titre, phrase,
  lignes}`), `vers`, `agir` (le geste d'un clic sur la rangée), `gestes`, `choisie`, `place` (dans un arbre :
  `{colonne, ligne, apres}`, les clés des rangées dont un trait descend jusqu'à elle ; `null` ailleurs).
- **Un ton** dit ce qu'un chiffre veut dire, jamais une couleur : `normal`, `bon`, `mauvais`,
  `attention`, `sourd`, `titre`.
- **Un geste** : `nom`, `icone`, `libelle`, `bulle`, `refus`, `engage` (l'écran demande
  confirmation), et soit `intention`, le JSON à déposer tel quel, soit `vers`. Son `refus` vient
  des mêmes contrôles que le dépôt : ce que la page offre, le dépôt l'accepte.
- **Une destination** (`vers`) : `{ou, quoi, sujet}`, `ou` valant `page`, `terre` (un `cell_id`),
  `paix` (composer une paix avec cette maison), `decision` (sa clé) ou `volet` (`armees`,
  `diplomatie`, `gouvernement`).

`GET /decisions?maison=M` : tout ce que la maison doit trancher, le plus pressé d'abord, sous
une seule forme : un événement, une requête (« Les requêtes »), une paix proposée, une alliance proposée, un appel aux armes, un marché de
terre, un mariage proposé (« La famille »), une affaire de cour (« Les complots »), un agent démasqué (« Les intrigues »), un titre qu'on lui demande, l'élection de l'empereur,
un concile, son excommunication (« L'Empire et l'Église »), un vassal révolté, l'hommage de celui d'un autre, une guerre qu'on
vient de lui déclarer. Chacune porte `cle` (l'écran ne l'ouvre qu'une fois),
`titre`, `dit`, `jours` (ce qu'il reste pour répondre), `sinon` (ce qui se fait sans réponse),
ses `rangees`, et ses `choix`, `{geste, cases}`, les cases disant ce que la réponse change :
les effets annoncés sont ceux du dépôt.

## La cité

`sim/cite.py` et `data/cite.toml`. Une ville dessinée en entier (« Le site d'une ville
dessinée ») se bâtit lot par lot, depuis la ville elle-même. Chambéry est la seule ; toute
autre cellule refuse ces gestes. Le château et la ville existent en 1400 (**niveau 1**) ;
les coûts, les durées, les effets et la carrière sont plausibles (**niveau 2**).

**Cinq gestes**, du joueur ou de l'IA, par le même chemin :

| intention | champs | ce qu'elle fait |
|---|---|---|
| `batir_sur_un_lot` | `maison`, `cell`, `lot`, `usage` | une maison de niveau 1 sur un lot nu ou brûlé ; `usage` : `logis`, `echoppe`, `etable`, ou un atelier (`moulin`, `four`, `scierie`, `forge`, `tannerie`, `tissage`) ; ou un `puits`, sur un lot nu |
| `ameliorer_une_maison` | `maison`, `cell`, `lot` | un niveau de plus, sur le même lot, au même usage |
| `amenager_une_maison` | `maison`, `cell`, `lot`, `usage` | un autre usage pour une maison debout, au même niveau |
| `agrandir_la_ville` | `maison`, `cell`, `ouvrage` | l'étape suivante de la `forteresse` ou de l'`enceinte` |
| `reparer_les_murs` | `maison`, `cell` | relever tous les pans et toutes les portes qu'un assaut a abîmés (« Le siège et l'assaut ») |

`cite.juger` dit pourquoi un geste se refuse, dans cet ordre : maison inconnue, cellule sans
ville dessinée, bourg tenu par une autre maison, ouvrage, lot ou usage inconnu, chantier
déjà déposé ou ouvert à cet endroit, lot bâti (ou nu, pour améliorer ou aménager), usage que la
maison a déjà, place que l'atelier ne peut pas prendre (un moulin loin de la rivière), rue ou parcelle
tracée à la main sur le lot, dernier niveau ou dernière étape atteints, bois ou pierre qui
manquent, grenier qui ne paie pas l'avance, bras qui manquent. Le dépôt, le devis et l'IA
appellent la même fonction. En retour, une route ou une parcelle qui touche une maison
neuve, en chantier ou déposée, se refuse (`verifier_base`).

**L'état.** `World.cites` (cellule → `Cite`) ne garde que ce qui a changé depuis le premier
jour : maisons neuves ou améliorées, puits creusés, maisons brûlées, étapes, chantiers, bois coupé, pierre
tirée. Le reste se relit sur le site et la ville de base. Vide, il n'entre pas dans `to_dict()` : une ville qui
ne bâtit ni ne brûle n'y a que le bois que sa scierie a coupé.

**Une maison brûlée** (`Ruine`) garde son lot, l'usage et le niveau qu'elle avait, et le jour. Personne n'y vit ;
son effet s'en va avec elle. Son lot se rebâtit comme un lot nu : le bois est à apporter en entier, une part de la
pierre ressert.

**Une réparation** est un seul chantier pour tous les murs abîmés, en une étape, avec les bras que dit `data/siege.toml`. Elle se
refuse quand tout tient.

**Un puits** se creuse et se maçonne en un seul chantier (`[puits]`). On n'y loge pas et rien ne s'y bâtit plus. Ce
qu'il change se lit dans « Le plan compte ».

**Ce qu'un chantier demande.** Une maison se compte au mètre carré de plancher : l'emprise du lot,
au rez-de-chaussée et à chaque étage. Elle a les étages que son lot permet, dans la limite de son
niveau (`cite.etages_de`) : elle grandit en s'améliorant. Les maisons de 1400 suivent la même règle.

| niveau | étages au plus | bois | pierre | pose | poids |
|---|---|---|---|---|---|
| 1, bois et chaume | 1 | 90 kg/m² | 60 kg/m² | 0,7 journée/m² | 1,0 |
| 2, colombages | 2 | 130 kg/m² | 160 kg/m² | 1,2 journée/m² | 1,6 |
| 3, pierre et ardoise | 2 | 110 kg/m² | 900 kg/m² | 2,2 journées/m² | 2,4 |

Un ouvrage se compte à ses mètres de mur, ses niveaux ou ses travées
(`[ouvrages]`). L'étape `k` demande ce que le site y ajoute ; l'enceinte ne compte que ses
pans, tours et portes neufs. Ce qu'un chantier démonte ressert en partie (`ressert` : 40 % du
bois, 60 % de la pierre) : c'est autant de moins à apporter.

**Les planches.** Un chantier qui s'ouvre prend d'abord à la halle les planches de la scierie, toutes à
la fois, jusqu'à 60 % de son bois (`part_au_plus`) : les poutres se taillent sur place. Un kilo de
planches épargne les deux kilos de bois vert qu'il a pris, et 0,015 journée de sciage, retirée de la
pose des étapes qui ont du bois. Deux chantiers déposés le même jour ne comptent pas sur les mêmes
planches (`OuvrirUnChantier.planches_kg`).

**Les tâches.** À l'ouverture, le chantier fixe sa suite de tâches. Pour chacune des cinq étapes
(fondations, charpente, échafaudage, murs, toit) : apporter son bois, ses planches et sa pierre, puis
la monter. Une étape longue se découpe en tranches de cinq jours au plus, qui refont chacune ces
tâches : la pierre d'un château ne dort pas au pied du mur. Apporter `K` kilos à `d`
kilomètres demande

```
journées = K / kg_par_journee + K × d / kg_km_par_journee
```

arrondies au-dessus, durée du chantier modifiée comprise (`ajuster_journees`). `d` est la ligne
droite × `detour` : jusqu'à la lisière qu'on coupe ce jour-là, jusqu'à la halle ou jusqu'à la carrière. Les kilos
suivent les journées au prorata ; une étape prend les siens à mesure qu'elle monte. Rien ne se
monte avec un kilo qui n'est pas arrivé.

**Aménager.** Une maison debout change d'usage sans perdre son toit : un foyer de forge, une roue, des
cuves, des métiers à tisser. On y vit pendant les travaux, qui se font en une seule étape, et son niveau
ne bouge pas. Tout se compte en parts d'une maison neuve de ce niveau (`[amenager]` : 20 % du bois, 15 %
de la pierre, 30 % de la pose). L'atelier ouvre le lendemain, avec les foyers que la maison loge. À la
graine 0, une boutique de pierre devient une forge de trois foyers en 11 jours, pour 0,4 t de grain ; une
boutique de bois, une forge d'un foyer en 2 jours, pour 66 kg.

**D'où viennent les matières.** Le bois sort de la futaie du site, la plus proche de la place
d'abord : la lisière recule, le charroi s'allonge ; la scierie coupe à la même lisière. Ce qu'on a
coupé repousse de 2 % par an.
La pierre sort de la carrière, qui s'épuise. Elles vont droit au
chantier et y attendent, hors des paniers.
Chaume, clous, chaux et ardoise fine restent de **niveau 3**.

**Le jour.** Après les bâtiments de province, chaque chantier, par identifiant, embauche au plus
12 paysans (une maison) ou 120 (un ouvrage) par `batiments.embaucher` : ils deviennent ouvriers
pour la journée, leur grain quitte le grenier du maître et entre au panier du bourg. Sinon il
attend, et dit pourquoi : `sans_grain`, `reserve` (le grenier n'a plus que le grain que la consigne met à
part), `sans_bras`, `place_assiegee`, `payeur_absent`. Une place qui tombe passe ses chantiers à son
nouveau maître.

**L'avance.** Un chantier s'ouvre quand le grenier paie soixante jours de tous ses bras, ou tout le
chantier s'il est plus court. Les avances des chantiers ouverts et déposés sont déjà promises :
le grenier ne promet pas deux fois le même grain, et la réserve que le maître a demandée est mise à part
(« Les consignes »). Le reste se paie au jour le jour.

À la graine 0, au premier jour, la halle ayant 1,2 t de planches :

| chantier | bois | planches | pierre | journées | jours | grain |
|---|---|---|---|---|---|---|
| une maison neuve | 9,5 t | 1,2 t | 7,9 t | 110 | 10 | 0,3 t |
| la même, à colombages | 10,0 t | 1,2 t | 16,4 t | 189 | 16 | 0,6 t |
| la même, en pierre | 5,3 t | 1,2 t | 106 t | 440 | 37 | 1,3 t |
| « L'enceinte » du château | 49 t | 1,2 t | 6 340 t | 16 350 | 137 | 49 t |
| « Les faubourgs dans les murs » | 156 t | 1,2 t | 13 300 t | 45 500 | 380 | 137 t |

**Les effets.** Achevé, un chantier refait les modificateurs de la cité (sources
`batiment:cite-<cellule>-<usage ou ouvrage>`). Une maison pèse par la part des foyers du bourg de
1400 qu'elle loge et par le poids de son niveau, moins celui qu'elle avait au premier jour :

```
effet = par_part_des_foyers × Σ foyers du lot × (poids − poids de 1400) / foyers du bourg en 1400
```

| ce qui change | grandeur | où |
|---|---|---|
| les logis | `natalite` | au bourg |
| les échoppes | `commerce` | au bourg |
| les étables | `recolte` (× 0,5) | au bourg ; elles donnent aussi des peaux et de la laine |
| la forteresse, par étape gagnée | `levee` +0,10, `siege` +0,40 | toute la cellule |
| l'enceinte, par étape gagnée | `siege` +0,60, `commerce` +0,05 | toute la cellule |

Un atelier n'a pas d'effet à lui : ce sont ses biens qui en ont (« Les métiers »).
Une place qui tombait après trente jours de faim en tient quarante-deux derrière le premier mur
du château.

**L'IA.** Le jour du mois où elle règle sa part, une maison qui tient une ville dessinée y ouvre au
plus un chantier, si elle ne trace pas de route, n'ouvre pas son grenier et ne bâtit rien dans
la province. Elle prend le premier vœu que son grenier paie au-delà de sa réserve voulue, et de celle de
la consigne : l'atelier d'un bien qui manque beaucoup (« Les métiers ») ; un puits, là où il rapprocherait l'eau
d'assez de foyers (« Le plan compte ») ; la
forteresse puis l'enceinte, si le grain couvre une fois et demie tout l'ouvrage ; l'atelier d'un bien
qui manque un peu ; une maison
neuve sur le premier lot nu qui n'a pas brûlé, à l'usage que dit le site, si plus de gens arrivent qu'il n'en
part ; sinon la plus pauvre maison de la ville, et parmi elles la plus exposée au feu. Les autres jours, elle répare
ses murs percés (`murs_perces_se_reparent`), puis relève
ses maisons brûlées à l'usage qu'elles avaient, une par jour et quatre à la fois au plus (`[ia] ruines_a_la_fois`) :
ces chantiers-là ne comptent pas pour celui du mois. Sa réserve compte les salaires qui restent. Dans la ville du
joueur, ses syndics suivent les mêmes règles, pour ce qu'il leur a confié (« Les consignes »).

**Le service.** `GET /cite?cell=X` sert la ville d'aujourd'hui : maître, maison du joueur (ou
`null`), noms des niveaux et des usages, habitants du bourg,
maisons que le dessin du site ne montre plus telles qu'elles sont (neuves, améliorées, ou tenues par un atelier
de 1400) et leurs étages, étapes, chantiers (étape en cours, part faite de chacune, bras, raison d'un
arrêt, kilos livrés et sur place, jours et grain qui restent ; `amenagement`, et de chaque étape si elle est
`prevue`), chantiers déposés, grenier du
maître et ce qui en est promis, bois et pierre qui restent, effets, `puits` creusés et `ruines` (l'usage, les étages
qu'elles avaient, depuis combien de jours), `degats` (chaque pan et chaque porte qu'un assaut a abîmés, ce qui en tient encore), `siege` (qui campe devant ses murs, ou
`null`, « Le siège »), `avis` (le feu et la fièvre qui viennent d'arriver, « Le plan compte »).
`GET /cite/devis?cell=X&maison=M&ouvrage=O[&lot=L][&usage=U]` dit ce que
coûterait un chantier, ce qu'il changerait et le refus que rendrait le dépôt, ou `null`. `geste` dit
lequel c'est : `batir` sur un lot nu ; sur un lot bâti, `amenager` si l'usage demandé n'est pas le sien,
`ameliorer` sinon ; `reparer` pour les murs (`ouvrage=reparation`). Pour un atelier, `atelier` dit ce qu'il ferait à cette place (« Les métiers ») ; pour une
maison ou un puits, `endroit` dit ce que cette place vaut et ce que le chantier change autour de lui (« Le plan
compte »). Une cellule sans ville dessinée reçoit 404. Les deux se lisent sous le verrou du tick.

## Les métiers

`sim/metiers.py` et `data/metiers.toml`. Dans une ville dessinée, des foyers vivent de leur métier :
ils logent dans leur atelier, quittent les champs les jours où il ouvre, tirent leur matière du pays,
et leur bien sert aux habitants, puis s'use. Chambéry est la seule ; partout ailleurs, rien ne change.
Une ville de ce rang avait ces métiers en 1400 (**niveau 1**) ; leur nombre, leurs rendements et leurs
effets sont plausibles (**niveau 2**). Rien ne s'y paie en pièces : tout se compte en journées et en grain.

**Les chaînes.** Chacune part d'une matière et finit par un usage ; `lire_regles` refuse un bien que ni
un habitant ni un atelier n'emploie, une matière qui ne vient de nulle part, un effet que le moteur ne
lit pas.

| atelier | gens | pour un kilo | façon, par kilo | bien | ce qu'il change, tous pourvus |
|---|---|---|---|---|---|
| moulin | meuniers | 1 kg de grain | 0,001 journée | farine | rien sans le four |
| four | boulangers | 0,75 kg de farine, 0,6 kg de fagots | 0,004 | pain | `mort_ordinaire` −15 % |
| scierie | scieurs | 2 kg de bois d'œuvre | 0,015 | planches | `departs` −30 %, et les chantiers |
| forge | forgerons | 1,25 kg de fer, 3 kg de charbon | 1 | outils | `recolte` +15 % |
| tannerie | tanneurs | 2 kg de peaux, 250 kg d'eau | 1,2 | cuir | `levee` +15 %, `commerce` +15 % |
| tissage | tisserands | 1,8 kg de laine, 100 kg d'eau | 3 | drap | `mort_ordinaire` −15 % |

**D'où vient la matière.** Le grain sort du panier du bourg. Le bois d'œuvre sort de la futaie du site,
à la lisière que coupent aussi les chantiers. Le fer vient d'une mine de Maurienne, à 45 km, qui s'épuise
(30 000 t). Le reste vient du pays à mesure qu'il le donne : tant de kilos par an et par kilomètre carré
non labouré de la province (fagots 2 000, charbon 100, peaux 6, laine 6), et tant par foyer logé dans une
étable de la ville (peaux 40, laine 20).

**L'état.** `World.metiers` (cellule → `Metiers`) garde `halle` (bien ou matière → kilos qui attendent),
`en_service` (bien → kilos chez les habitants, un compte par lieu), `tires` (matière → kilos sortis de leur
source), `ouverts` (les ateliers au travail le dernier jour et leurs kilos) et `arrets` (pourquoi les autres
n'ont pas ouvert). Les ateliers eux-mêmes se relisent sur la cité. Aucun bien n'entre dans `Cell.stocks` :
seul le grain passe d'un panier à l'autre.

**La ville de 1400** (`usages_de_1400`). Les échoppes que dessine le site se partagent : 8 % sont des fours,
7 % des forges, 6 % des tanneries, 12 % des tissages, 1 % des scieries, le reste des boutiques. La rue des
Tanneurs garde ses tanneurs, et de même celles des forges, des tisserands et du four ; puis la forge et la
scierie cherchent la porte, la tannerie la rivière, le tissage les ruelles loin de la halle, et les fours se
sèment partout. Les communs travaillent aussi : le moulin (2 foyers) et le four banal (4). Chaque maison loge
un foyer, puis un deuxième, jusqu'à ses places (`loger`) ; un atelier emploie les foyers qu'il loge, dans la
limite de son niveau, moins la part des siens que la fièvre tient au lit (« Le plan compte »). Une boutique ouvre par quinze foyers en ville, la plus proche de la halle d'abord.

**La journée d'un atelier** (`_poste`). Un foyer met deux personnes à l'établi. Chacune va deux fois par jour
à la halle, à 30 km de marche par jour ; le reste de sa journée se partage entre chercher la matière, façonner
et porter. Les distances sont des lignes droites × `detour` ; `r` est la halle, `e` la rivière, `p` la porte :

```
utile        = 1 − 2 × 2 × km(r) / 30
façon        = façon du bien + km(r) / 800 + eau par kilo × km(e) / 800
chercher(m)  = 1 / kg_par_journee + (km de la source + km(p)) / 6000       le pays, la mine
             = 1 / 600 + km(lisière) / 6000                                le bois d'œuvre
             = km(r) / 6000                                                le grain, la farine
kg par jour  = foyers × 2 × utile / (façon + Σ kilos de m × chercher(m))
```

**Le jour.** Après la cité, pour chaque ville (`_une_journee`) :

1. **Ce qui sert s'use** : chaque kilo en service perd `1 / dure_jours` (pain 1 jour, cuir 548, drap 1 095,
   outils 1 825, planches 5 475).
2. **Les ateliers ouvrent**, dans l'ordre des chaînes, tant que la halle manque de leur bien, que la matière suit et
   que le bourg a des gens libres : ceux de la ville d'abord, car le ban amène au moulin et au four banal toute la
   pratique, puis le mieux placé. Les chantiers se servent avant eux. La halle garde
   au plus trente jours de ce que la ville et les villages usent, cinq de farine. La chaîne du métier que le maître
   veut d'abord passe devant, et la ville lui prête des bras (« Les consignes »). Un atelier façonne d'abord la
   matière de la halle, puis va en chercher avec le temps qui lui reste, jusqu'à sa réserve (`garde_jours`).
3. **Les boutiques ouvrent** avec les gens qui restent.
4. **Les étals** : un dixième de ce qui attend sort chaque jour, tout le pain ; 35 % est offert d'abord aux
   villages, le reste à ceux du bourg qui en manquent.
5. **Les gens** : les foyers des ateliers et des boutiques ouverts prennent leur métier pour la journée, les
   autres sont paysans. Personne n'apparaît : ils manquent aux champs.

Un atelier fermé, en tout ou en partie, dit pourquoi : `halle_pleine`, `sans_matiere` (et laquelle), `sans_bras`,
`hors_les_murs`, et `sans_chalands` pour une boutique. **Une place assiégée** n'a que sa halle : rien n'y entre,
rien ne se vend dehors, et l'atelier hors des murs — le moulin de la rivière — ferme.

**Les villages** voudraient 40 % de la dotation du bourg en outils, 30 % en cuir, 25 % en drap. Ils paient en
grain, avec ce qu'ils ont au-delà de soixante jours de ration, au juste prix : les journées que contient le bien,
matière comprise, à trois kilos l'une (outils 4,2 kg de grain le kilo, cuir 3,7, drap 9,2). Un foyer de marchands
leur porte au plus deux kilos par jour.

**Les droits du maître**, à son grenier : 1/16 du grain moulu, 4 % du grain du pain cuit, 5 % de ce que les
villages paient. Le reste du grain du pain revient au panier du bourg, où il se mange le jour même : un kilo de
pain nourrit comme 0,75 kg de grain, ni plus ni moins. Le pain ne crée donc pas de grain ; il fait vivre mieux.

**Les effets** (`poser_les_effets`). Un lieu porte chaque effet à la mesure de sa couverture, au centième :
`valeur × min(1, kilos en service / (kilos par habitant × habitants))`. Un habitant bien pourvu a 1 kg de pain
par jour, 60 kg de planches dans sa maison, 4 kg d'outils, 1,5 kg de cuir et 2 kg de drap. La source est
`atelier:<cellule>-<bien>` ; un lieu qui n'a plus de ce bien perd l'effet. Le commerce se lit au bourg seul.

À la graine 0, au premier jour, la ville est déjà à son rythme (`_au_rythme_de_1400`) :

| | ateliers | gens | par jour | besoin | le bourg pourvu à |
|---|---|---|---|---|---|
| farine | 1 | 10 | 2,6 t | 8,2 t | — |
| pain | 14, dont 6 ouverts faute de farine | 80 | 3,4 t | 10,9 t | 32 % |
| planches | 2, dont 1 ouvert : la halle est pleine | 15 | 120 kg | 120 kg | 100 % |
| outils | 11 | 100 | 28 kg | 100 kg | 75 % (villages 5 %) |
| cuir | 10 | 75 | 22 kg | 101 kg | 49 % (villages 3 %) |
| drap | 19 | 130 | 16 kg | 60 kg | 52 % (villages 4 %) |

Avec 715 marchands dans 69 boutiques sur 107, cela fait 1 125 habitants de la ville hors des champs. En trente jours
sans IA, la même ville sans ses métiers enterre plus de monde, récolte moins et remplit moins le grenier de son
maître (`test_metiers.py`).

**Avant de bâtir.** `prevoir(monde, cellule, lot, usage)` dit ce que l'atelier ferait là aujourd'hui : kilos par
jour, foyers, bras, part de la journée en chemin, à chercher la matière, à porter l'ouvrage à la halle, à porter
l'eau et à l'établi, mètres à la halle, à la porte et à la rivière. L'atelier bâti fait exactement cela, tant qu'il
a de quoi. Un moulin se refuse à plus de
50 m de la rivière. La prévision dit aussi ce que la ville en tirerait, ses autres ateliers travaillant à plein :

```
manque = besoin de la ville et des villages − ce que font les autres ateliers du même bien
reste  = ce que le pays, ou l'atelier d'amont, donne par jour − ce que les autres en prennent      par matière
utile  = min(kilos par jour, manque, reste / kilos de matière par kilo, pour chaque matière)
```

`frein` nomme ce qui le retient : `halle_pleine`, ou la matière qui ne suit pas. À la graine 0, un moulin de plus
sert en entier, une forge aussi ; un four n'ajoute rien tant que la farine manque, une scierie n'ajoute rien du tout.
Une matière que rien ne compte au jour (le grain, le bois du site, la mine) suffit tant qu'il y en a.

**L'IA** (`atelier_voulu`) cherche le bien dont les ateliers, tous ouverts, couvriraient la plus petite part du
besoin de la ville, sous 90 % ; les bras que la ville prête n'y comptent pas, car ils ne tiennent pas lieu d'atelier. Elle l'installe dans la meilleure des boutiques qui n'ont pas de chalands, qu'elle
aménage pour moins de grain qu'une maison neuve ; faute de boutique qui convienne, au lot nu où il ferait le plus. Elle
essaie d'abord les places d'où il ne salirait aucun puits et ne menacerait guère ses voisins (`quartiers.a_l_ecart`). Un
four n'est pas plus fort que ses moulins : elle bâtit le maillon le plus faible. Elle passe un bien dont la halle est pleine, dont le pays ne donne
plus la matière ou qui manque de bras. Sous 50 %, l'atelier passe avant la forteresse ; au-dessus, après l'enceinte.

**Le service.** `GET /cite/metiers?cell=X` rend, au soir du dernier jour, `metiers` (gens, bras, ateliers ouverts,
raison d'un arrêt), `ateliers` (chacun à son lot ou à son commun, ses foyers, dont ceux que la ville lui prête,
`renfort`, ce qu'il a fait et ce qu'il ferait à plein), `boutiques`, `logis` (lot → foyers qui y vivent, et
combien de leurs gens la fièvre tient au lit), `biens` (halle, besoin, part des habitants pourvue, effets),
`matieres`, `vivres` (la ration d'un habitant du bourg, les jours que couvre sa réserve, ceux qu'on lui doit, depuis
combien il n'a pas sa part ; rien à dire d'un bourg vide) et `flux_30j` : poste → bien → kilos des trente derniers jours
(`apporte`, `fait`, `employe`, `au_chantier`, `a_la_ville`, `vendu`, `use`, `brule`, `droits`, `paye`). Une cellule sans ville dessinée reçoit 404. Ces kilos
se retrouvent un par un, l'IA jouant : `test_metiers.py` refait le compte de chaque bien chaque jour, et casse pour
un kilo.

**Ce qui n'est pas simulé** (niveau 3) : la place dans la halle, l'apprentissage, la qualité d'un ouvrage, l'usure
d'un moulin, les saisons de la laine et des peaux, un prix qui bouge.

## Le plan compte

`sim/quartiers.py` et `data/quartiers.toml`. Dans une ville dessinée, la place d'une maison fait à ses gens l'eau
qu'ils boivent, la place qu'ils ont, le feu qu'ils craignent et le chemin qu'ils font. Rien de cela ne se garde :
`relever` le relit sur le site et sur la cité, telle qu'elle est ou telle qu'un chantier la ferait. Il en sort deux
faits du monde, l'incendie et la fièvre. Une ville de bois, serrée autour de ses puits, brûlait et tombait malade
ainsi (**niveau 1**) ; les distances, les chances et les parts sont plausibles (**niveau 2**). Chambéry est la seule ;
partout ailleurs, rien ne change.

**L'eau.** Chaque maison boit au plus près : un puits, une fontaine ou la rivière. Ce qu'elle jette va à tous les
points d'eau à sa portée, 60 m pour un puits ou une fontaine, 40 m pour la rivière, et d'autant plus qu'elle est près :

```
jette      = foyers + foyers à l'établi × ce que l'usage jette de plus        étable 3, tissage 3, tannerie 29
reçu       = part que la sorte en reçoit × Σ jette × (1 − mètres / portée)     puits 1, fontaine 0,25, rivière 0,15
souillure  = reçu / (reçu + 80)
```

Quatre-vingts foyers qui jetteraient tout contre un puits le saliraient à moitié. À la rivière, chacun boit ce qu'on a
jeté en amont de chez lui.

**La foule et la fièvre.** Une fièvre part d'un point d'eau et ne touche que ceux qui y boivent ; elle en couche
d'autant plus qu'ils vivent serrés :

```
fièvre     = 1,6 × souillure²                                        par an, à chaque point d'eau où l'on boit
plancher   = sol de la maison × (1 + étages) / habitants
malades    = min(0,9 ; (0,05 + 0,5 × souillure) × 8 m² / plancher)   la part des gens de chaque maison
```

Elle dure quarante jours, et son point d'eau n'en donne pas d'autre pendant les deux cents suivants. Un malade sur
vingt en meurt.

**Le feu** part d'un toit, et prend de l'un à l'autre :

```
départ     = 0,0003 × étincelles × (prise + Σ prise des voisins × proximité)          par an
prompt     = prise × (1 − 0,5 × max(0 ; 1 − mètres à l'eau / 100))
passage    = max(0 ; (proximité × prompt de l'un × prompt de l'autre − 0,1) / 0,9)
```

`prise` est celle du toit : 1 pour le chaume, 0,35 pour les colombages, 0,08 pour l'ardoise. `proximité` va de 1,
quand deux maisons se touchent, à 0 à dix mètres. Une forge et un four font trente fois les étincelles d'un logis, une
scierie trois, une étable une et demie. L'ardoise arrête donc le feu, une cour et un puits le ralentissent. Un feu a son
vent, tiré entre 0 et 1 : il gagne de proche en proche tout voisin dont le passage est au-dessus. Il va donc d'une maison
à une autre aussi souvent qu'il franchit le passage le plus dur du meilleur chemin, et la chance qu'une maison brûle dans
l'année se calcule exactement, sans tirage (`_chances_de_bruler`) : le devis ne promet que ce qui arrive.

**Les chemins.** Les gens vont aux champs par leur porte, en reviennent, et portent leur eau, 12 kg par personne :

```
part de la journée = 2 × km à la porte / 30 + 60 kg × km à l'eau / 800 / 2
```

**Le jour** (`avancer`), entre la cité et les métiers. Trois tirages, toujours les mêmes : le feu, la fièvre, le vent. Ils
viennent de `World.graine_des_villes`, que le monde tire en dernier à son chargement, de la cellule et du jour : bâtir ne
change pas le ciel. Le jour où une ville bien tracée brûle, la même, mal tracée, brûle aussi. Un monde monté à la main n'a
pas cette graine, ni feu ni fièvre.

- **Un feu** (`Incendie`) fait de chaque maison qu'il prend une ruine (« La cité »), avec le chantier qui s'y tenait.
  Ses gens se serrent ailleurs. La part des biens et du grain du bourg que logeaient ces maisons part en fumée : le poste
  `brule` des flux, le poste `feux` du livre. La halle ne brûle pas. Deux habitants sur cent y restent.
- **Une fièvre** (`Fievre`) couche ses malades quarante jours : ils ne travaillent ni aux champs ni à l'atelier.
- **Leurs morts** passent par `mort_ordinaire`, un jour pour le feu, quarante pour la fièvre ; les champs que les malades
  laissent, et les chemins gagnés ou perdus depuis 1400, par `recolte`. Les sources sont `incendie:<cellule>-<tick>`,
  `maladie:<cellule>-<tick>` et `plan:<cellule>-chemins`.

`World.quartiers` (cellule → `Quartiers`) garde ces feux et ces fièvres, et rien d'autre.

**Deux plans.** Les mêmes maisons, aux mêmes usages et aux mêmes niveaux, placées autrement (`tests/plans_de_ville.py`).
Le bon met les tanneries à la rivière et loin des puits, les étables hors de portée de l'eau, les forges et les fours à
l'écart, et coupe le chaume d'ardoise ; le mauvais fait l'inverse. Ce que `attendu` promet pour dix ans, à 2 185 foyers :

| | incendies | maisons brûlées | fièvres | morts |
|---|---|---|---|---|
| le bon plan | 4,8 | 7,7 | 7,3 | 305 |
| Chambéry en 1400 | 7,9 | 20,6 | 10,7 | 530 |
| le mauvais plan | 12,8 | 166 | 16,9 | 1 016 |

En 1400, le puits de la rue Basse est le plus sale : cinq tanneries lui jettent les quatre cinquièmes de ce qu'il reçoit,
et 3 295 habitants y boivent.

**Avant de bâtir.** `endroit`, dans le devis, dit ce que vaudra la place une fois le chantier fini : où l'on y boira et à
combien de mètres ; ses cinq mesures et leurs mots, avec ceux d'aujourd'hui ; les points d'eau qu'il creuse, ou dont il
change la souillure d'un centième au moins, le plus petit écart qui se lise ; et ce que toute la ville peut attendre en dix
ans, avant et après.

**Les avis.** `/cite` sert dans `avis` les feux et les fièvres des trente derniers jours (`[avis] jours`), le plus récent
d'abord : la sorte, la rue d'où le feu est parti ou le point d'eau de la fièvre, les lots, et combien de maisons ou de
malades. La ville les lit dans `World.quartiers`, qui n'en garde rien de plus.

**L'IA** creuse un puits là où il mettrait à moins de 120 m de l'eau le plus de foyers qui l'ont plus loin, tant qu'ils
sont quarante au moins (`puits_voulu`) : trois à la graine 0. Elle met tanneries, forges et fours à l'écart, relève ses
ruines, et couvre d'abord la maison la plus exposée (« La cité »).

**Le service.** `GET /cite/quartiers?cell=X` sert `vues` (l'eau, la foule, la fièvre, le feu, les chemins : ce que chacune
mesure, ses seuils, ses quatre mots), `maisons` (lot → la classe et la mesure de chaque vue), `points` (chaque point d'eau,
ses buveurs, sa souillure, ce qui le salit, usage par usage, et de quelles maisons), `attendu` (ce que ce plan promet en dix
ans), `incendies` et `fievres`, du plus récent au plus ancien. Une cellule sans ville dessinée reçoit 404.

**Ce qui n'est pas simulé** (niveau 3) : le guet et les seaux ; la nappe sous les puits ;
le rang d'une rue et ce qu'on y paie ; où l'on range le grain ; démolir une maison debout.

## La peste

Niveau 2 : plausible, jamais sourcé. `sim/peste.py`, chiffres et bornes dans
`data/peste.toml` ; une valeur hors bornes est refusée au chargement.
`peste.avancer(world)` passe chaque jour après les quartiers. L'état est
`World.peste` ; il n'entre dans `to_dict()` qu'à partir de la première vague.

**Une vague.** Son jour et sa terre se tirent de la graine du monde et du rang de
la vague : la première entre `premiere_ans`, les suivantes entre `suivante_ans`
après la fin de la précédente, ou entre `manquee_ans` si celle-ci n'a pas pris
`manquee_terres` terres. Elle est finie quand plus aucune terre n'est malade.
Entre deux vagues, elle ne coûte qu'une comparaison par jour.

**Une terre malade** le reste `[terre] jours`. La part `couche` de ses habitants
est au lit : ces bras manquent aux champs et, dans une ville dessinée, aux
métiers. La part `tue` de ceux-là meurt, étalée sur ces jours, par la mortalité
du moteur : c'est une pose sur `mort_ordinaire`, de source `maladie`, et les
morts se comptent avec les autres. La peste n'ôte donc personne elle-même.
La terre est ensuite épargnée pendant `epargne_ans`. Sous
`habitants_au_moins`, une terre ne tombe pas malade.

**Le passage** ne suit que ce qui circule, d'une terre malade à une terre saine :

| voie | ce qui la porte | chance par jour |
|---|---|---|
| `route` | l'arête entre deux terres, à la mesure de sa capacité | `route`, entière à `route_kg` par jour |
| `commerce` | ce que les marchands ont vraiment porté la veille, par terre ou par mer | `commerce` |
| `convoi` | les redevances d'un vassal à son suzerain, de siège à siège, en `convoi_jours` au plus | `convoi` chacune |
| `armee` | une armée qui a campé chez les malades depuis moins de `armee_jours` | `armee` |

La vague faiblit de jour en jour et ne passe plus après `vague_jours`. Chaque
terre a, pour chaque vague, une résistance tirée une fois ; chaque jour de
contact l'entame, et elle tombe malade quand il n'en reste rien. Son tirage ne
dépend ni des autres terres ni des gestes : fermer une province ne rebat pas les
cartes ailleurs.

**Le geste.** `{"type": "fermer_une_province", "maison": M, "cell": N, "fermee":
true ou false}`, le même pour le joueur et pour l'IA. Il se dépose sur une
province dont la maison tient le bourg, et prend effet au tick ; un second geste
sur la même province remplace celui qui attend. Fermée, elle ne reçoit ni
n'envoie marchand, convoi ou habitant, et la peste n'y entre plus par là. Son
prix : le commerce perdu, et la part `[fermeture] recolte` de la récolte, que les
gardes ne font plus (une pose de source `loi`). Une armée passe outre, et la
peste avec elle. La province se rouvre seule après `[fermeture] jours` sans
peste ni chez elle ni à ses portes.

**Sa force** se juge sur quarante vagues, jamais sur une : née dans une terre bien
reliée ou à l'écart, la même maladie prend cent terres ou une seule. Mesuré dans
le monde du départ, graines 0 à 39 : quand l'IA ferme ses capitales, 24 vagues
prennent et tuent 1,1 % des gens du monde en médiane, 1,9 % au plus ; quand nul
ne ferme, 30, 2,9 % et 4,2 %.

**Ce qui n'est pas simulé** (niveau 3) : les rats et les puces, la fuite devant
la peste, les soins, la peur, un mort de haut rang.

## Les consignes

`sim/consignes.py` et `data/consignes.toml`. Le maître d'une ville dessinée lui dit une fois ce qu'il veut quand il
n'y est pas. Le geste est `donner_une_consigne` (`maison`, `cell`, `consigne`, `valeur`), du joueur ou de l'IA, par
`recevoir_intention` : une consigne vaut au tick suivant et tient jusqu'à la suivante ; redonnée avant le tick, elle
remplace celle qui attend. Elle ne bâtit, ne paie ni ne nourrit personne. Tout est de **niveau 2**.

| consigne | valeur | ce qu'elle change | sans consigne |
|---|---|---|---|
| `d_abord` | un atelier, ou vide | sa chaîne est servie en bras avant les autres, et la ville lui en prête | vide |
| `reserve` | 0, 10, 30, 60, 90 ou 180 | tant de jours de la ration du bourg, au grenier du maître, qu'aucun chantier de la ville ne touche | 0 |
| `syndics` | parmi `ateliers`, `maisons`, `ouvrages`, `secours` | ce que les syndics font sans demander | tout, sauf les ouvrages |

**Le métier d'abord.** La chaîne est l'atelier et ceux dont il attend sa matière : le moulin et le four pour le pain.
Quand tous les ateliers d'un de ses maillons sont ouverts et n'y suffisent pas, chacun reçoit un foyer de plus
(`foyers_de_renfort`), le mieux placé d'abord, tant que le bourg a des gens libres. Ces bras quittent les champs, comme
les autres. Un maillon qui suffit, ou qui attend sa matière, n'en reçoit pas. À la graine 0, servir d'abord les
boulangers met un foyer de plus au moulin, et le pain passe de 32 à 47 % du bourg ; servir les forgerons ajoute onze
foyers aux forges.

**La réserve** se compare au grain du grenier, au dépôt d'un chantier (`cite.juger`) et chaque jour à la paie
(`batiments.embaucher`, arrêt `reserve`). Elle ne lie que les chantiers de la ville dessinée : ni le secours, ni la
guerre, ni la part, ni les bâtiments de province.

**Les syndics** gèrent la ville du joueur en son absence, par les règles que l'IA suit pour elle-même
(`ia._propositions_des_syndics`), dans ce qu'il leur a confié. Chaque jour, ils ouvrent le grenier si la faim dure, et
relèvent les maisons brûlées si on leur confie les maisons ; une fois par mois, ils ouvrent au plus un chantier. Les
puits vont avec les maisons. Leurs gestes sont ceux du maître : mêmes intentions, même juge, même
grenier. Au relevé de l'IA, chacun porte `syndics`, la cellule de la ville ; il ne compte pas dans
`maisons_actives_30j`. Un joueur qui ne leur confie rien décide de tout.

**L'état.** `World.consignes` (cellule → `Consignes`) ne garde que les villes dont un maître a parlé, avec le tick de
chaque consigne ; vide, il n'entre pas dans `to_dict()`. Une place qui tombe oublie celles de son ancien maître
(`guerre.tomber`) : le tick n'a jamais à relire à qui est la ville.

**L'IA** donne à ses villes le métier d'abord, une fois par mois et seulement quand il change (`metier_a_servir`) :
celui dont le bien manque le plus aux habitants, sous 90 %, si sa chaîne a un maillon où tous travaillent déjà, et aucun
que sa matière, la place ou les bras retiennent.

## Le livre d'une ville

`sim/livre.py`. `GET /cite/livre?cell=X` rend, au soir du dernier jour, tout ce qu'il faut pour gérer une ville
dessinée ; il lit, et ne change rien au monde. Chaque ligne porte `lieux`, les endroits dont elle parle : un lot, un
commun, une porte, un champ, le château, le pire des murs qu'on répare. Seuls les bras des champs n'en ont pas.

- `bras` : une ligne par métier, puis les chantiers, les malades au lit, et les champs. Leur somme est la population du
  bourg. `renfort` : les foyers que la ville prête à ses ateliers.
- `biens` et `matieres` : ce qui attend à la halle, ce qui y est entré (`apporte`, `fait`) et en est sorti (`employe`,
  `a_la_ville`, `vendu`, `au_chantier`) en trente jours, la part du bourg pourvue, et la **cause** d'un manque.
- `grain` : le panier du bourg et le grenier du maître, chacun avec ses mouvements de trente jours.
- `consignes` : celles d'aujourd'hui, ce qu'on peut demander, et `demain`, celle qui attend le tick suivant.
- `plan` : ce que la place des maisons promet en dix ans ; les points d'eau, du plus sale au plus clair, et ce qui les
  salit ; les cinq vues, chacune menant aux maisons de son pire mot ; les cinq derniers feux et les cinq dernières fièvres
  (« Le plan compte »).
- `gestes` : les huit derniers que l'IA ou les syndics ont faits pour cette ville, avec leur règle, refus compris.

`jours` dit combien de jours couvrent les comptes : moins de trente au début du monde.

**La cause d'un manque** (`_cause`). Le livre remonte de l'atelier à celui dont il attend la matière, jusqu'au maillon qui
retient tout. `arret` dit pourquoi : la raison qui ferme ses ateliers, `sans_atelier` quand la ville n'en a pas,
`trop_peu` quand tous travaillent, `en_route` quand ils sont assez et que leur bien se répand encore. `foyers_de_plus`
compte les foyers qu'il faudrait y loger, au rendement de ceux qui y sont, pour que le bourg entier soit pourvu. À la graine 0, le pain manque par les moulins, qui
demandent cinq foyers de plus ; en loger autant suffit, à un foyer près (`test_livre.py`).

**Le grain se pèse** (`Pesee`). Entre deux temps du tick, on pèse le panier du bourg et le grenier de son maître : la
différence est le poste de ce temps. Rien n'en change dans le monde. La somme des postes est donc exactement ce que
le stock a gagné ou perdu, et `test_livre.py` casse pour un kilo.

| poste | au panier du bourg | au grenier du maître |
|---|---|---|
| `recolte` | la récolte du jour | |
| `levee`, `levees` | la part de la récolte qui en part | celle qui arrive, de toutes ses terres |
| `secours` | ce que le grenier ouvert lui envoie | |
| `droits` | mouture, fournage et leyde | les mêmes, reçus |
| `ventes` | ce que paient les villages | |
| `moulins` | le grain pris, moins celui du pain rendu | |
| `salaires` | la paie des chantiers | la même, sortie |
| `feux` | le grain brûlé dans les maisons | |
| `repas` | la ration mangée, dette rendue comprise ; sous un siège, ce que le panier a perdu, ses chemins étant fermés et sa dette bornée | |
| `villages` | ce que les champs des villages ajoutent au repas, ou lui prennent | |
| `commerce`, `departs`, `guerre` | ce que ces temps changent | la guerre seule |
| `gestes`, `pertes` | | le grenier ouvert, ce qui se gâte |

## La guerre

`sim/guerre.py` et `data/guerre.toml`. Une maison lève des hommes dans ses
lieux, déclare la guerre à une maison, fait marcher son armée de lieu en lieu,
assiège une place et la prend quand elle tombe. Chaque geste est une
intention, du joueur ou de l'IA, par `recevoir_intention` ; le service n'accepte
les gestes du joueur que pour sa maison. Une guerre oppose deux pays, pour une
raison que le monde sert (`sim/raisons.py`). Deux armées ennemies qui se
rencontrent se battent, sauf si l'une se dérobe (« La rencontre »).

**Les données** (niveau 2, plausibles, jamais sourcées) :

| donnée | valeur | ce qu'elle règle |
|---|---|---|
| `levee.part_maximale` | 0,10 | la part des habitants d'un lieu sous les armes au plus, levés compris, multipliée par le facteur `levee` du lieu |
| `levee.batiment` | `caserne` | le bâtiment de province qui, achevé dans la capitale, ouvre la levée |
| `levee.part_du_pays` | 0,006 | la part des habitants de son pays qu'une maison tient sous les armes au plus |
| `levee.hommes_maximum` | 20 000 | les hommes qu'une maison tient sous les armes au plus, si grand que soit son pays |
| `marche.km_par_jour` | 20 | la marche d'une armée en plaine |
| `marche.relief` | plaine 1, colline 0,85, montagne 0,7, marais 0,6, haute montagne 0,5 | ce que le relief laisse de cette allure : une arête suit la plus rude de ses deux terres |
| `vivres.ration_kg_par_homme_par_jour` | 2,5 | ce qu'un homme sous les armes mange par jour |
| `vivres.part_prise_par_jour` | 0,05 | au plus cette part du stock du lieu, prise pour ce qui manque à la ration |
| `siege.jours_de_faim_avant_la_chute` | 30 | les jours de faim du bourg assiégé avant qu'il tombe |
| `siege.dette_maximale_rations` | 0,5 | la dette de faim du bourg assiégé au plus, en rations d'un jour par habitant : 0,5 % de morts par jour |
| `siege.fuite_a_l_arrivee` | 0,10 | la part des habitants du bourg qui fuit quand le siège se pose |
| `siege.fuite_par_jour_de_faim` | 0,005 | la part qui fuit chaque jour où le bourg assiégé a faim |
| `siege.retour_des_fuyards` | 0,9 | la part des fuyards qui rentre au bourg, le siège fini |
| `ia.jours_de_marche_max` | 25 | la portée de l'IA, en jours de marche depuis sa capitale |
| `ia.jours_de_siege_voulus` | 30 | les jours de siège dont l'IA emporte les vivres, en plus de la marche |
| `ia.hommes_minimum` | 200 | l'IA ne part pas avec moins d'hommes |
| `ia.annees_de_paix` | 3 | les années de paix de l'IA avant qu'elle cherche une guerre neuve |
| `ia.annees_de_paix_du_caractere` | ambitieux 0,5, vaillant 0,7, craintif 1,5 | ce que chaque trait de qui gouverne la maison multiplie à ces années |
| `ia.rapport_pour_secourir` | 0,8 | la part de la force des assiégeants que l'IA veut réunir pour secourir une place |

`lire_regles` refuse une section ou un champ inconnu, un taux hors de ses
bornes (les deux parts de fuite et celle du retour dans [0, 1], la dette maximale strictement
positive), un nombre de jours ou d'hommes qui n'est pas un entier positif, un
bâtiment absent de `data/batiments.toml`, un trait absent de `data/famille.toml`
et un facteur de caractère nul ou négatif.

**La table de 1400** (`data/guerres-1400.json`, niveau 1). Elle pose des faits,
jamais leur issue, entre les puissances de `data/puissances-1400.json`, chaque
ligne avec sa source : cinq guerres en cours (le blocus de Constantinople, Milan
contre Florence, la Sardaigne, la Castille et le Portugal, la Valachie), trois
trêves (la France et l'Angleterre, la Castille et Grenade, la Savoie et le
Montferrat), trois revendications (l'hommage de l'Écosse, la couronne de
Naples, l'hommage de Saluces) et sept alliances (« L'opinion et les alliances »). Les termes des trêves de Grenade et de Piémont ne
sont pas dans les sources : ils sont plausibles et le disent. Au
chargement (`raisons.poser_la_table_de_1400`), chaque puissance devient la maison
qui règne sur elle ; les guerres entrent dans `World.guerres` au tick 0, les
trêves dans `World.treves` avec le tick où elles finissent, les alliances dans
`World.alliances`, les revendications dans `World.revendications`, hors de
`to_dict()` comme les liens. Une puissance
inconnue est refusée en la nommant, une table sans guerre aussi. Une guerre de la
table se mène ensuite par les mêmes gestes que les autres, du joueur ou de l'IA.

**Les pays et leurs liens.** Le pays d'une maison est la première terre de départ
de sa suite de suzerains au registre, sinon la racine (`raisons.tete_du_pays`) :
viser la terre d'un petit seigneur, c'est faire la guerre à son pays. La
**chaîne** d'une maison (`raisons.chaine`) est elle-même, ses suzerains du
registre puis, à la racine, ceux que la table des puissances déclare
(`World.liens_des_maisons` : la Bourgogne tient de la France, la Lituanie de la
Pologne). **Les vassaux suivent leur suzerain** : deux maisons sont en guerre, ou
en trêve, quand une guerre ou une trêve oppose une maison de la chaîne de l'une à
une maison de la chaîne de l'autre ; la guerre d'un vassal n'engage pas son
suzerain. Une guerre peut porter des **alliés** (`Guerre.allies` : l'allié, la tête
qu'il aide, le tick de son entrée) : chacun combat le camp d'en face, vassaux compris,
et aucun de ceux de son côté (`raisons.camps`, `raisons.couples`).

**La raison d'une guerre** (`raisons.raison_de_guerre`), la première qui tient :

1. une revendication de la maison sur ce pays : celle de la table
   (`revendication`, niveau 1), d'une mission, retrouvée par une intrigue
   (« Les intrigues »), ou née des siens (`pretendant`, « … réclame … : … soutient
   son droit » ; `heritage`, « … avait sa part de … » ; niveau 2, « Ce qu'une
   succession entraîne »). Une intrigue découverte donne à sa victime `offense`,
   qui ne réclame aucune terre ;
2. `place_perdue` — une place prise à son pays est encore aux mains de ce pays
   (niveau 2) ;
3. `terre_disputee` — des lieux d'une même cellule obéissent aux deux pays
   (niveau 2) ;
4. `excommunie` — le pape que la maison reconnaît a excommunié leur prince
   (« L'Empire et l'Église », niveau 2).

Celles de la table portent `guerre_de_1400`. Une raison a sa `regle`, un `texte`
qui se lit tel quel par le joueur (sans identifiant ni nombre nu), et selon la
règle un `nom`, l'année `depuis`, une `source` ou la `cell_id` en cause. Elle est
lue à l'ouverture de la guerre et reste avec elle.

**La borne du pays** (`guerre.hommes_du_pays_maximum`) : une maison ne tient pas
sous les armes, toutes armées et levées déposées comptées, plus que
`⌊part_du_pays × (habitants de ses lieux et de ceux de ses vassaux du registre +
leurs hommes déjà levés)⌋`, ni plus que `hommes_maximum`. Les habitants d'un lieu y comptent multipliés par le
facteur `levee` de ce lieu, et ceux d'un vassal par ce qu'il doit d'hommes (« Les vassaux »). C'est l'échelle de
1400 : Bar 484 hommes, la Bourgogne 6 900, l'Angleterre 12 500, la France 20 000.

**Les gestes.** Chacun se refuse avec sa raison, sans rien écrire ; un
seul geste par armée et par jour, le dernier donné : déposé avant le tick, un
ordre remplace celui qui attendait pour la même armée et passe en fin de file,
pour qu'un siège suive la déclaration de guerre qui l'ouvre. Un refus d'un geste bien formé se lit tel
quel par le joueur : il ne nomme ni lieu ni maison par son identifiant (« ce
lieu n'est pas à vous », « vous êtes déjà en guerre avec cette maison »), et
chaque nombre porte son unité, écrit comme à l'écran (`guerre.ecrire_nombre` :
milliers séparés, virgule décimale, deux décimales au plus). Un refus de forme
(champ, type) garde ce qu'il a reçu.

- `declarer_guerre` (`maison`, `cible`) : refusée, dans cet ordre, pour une
  maison ou une cible inconnue ; un seigneur qui n'est pas la tête de son pays ;
  son propre pays ; un pays avec qui l'on est déjà en guerre (déclarée ou
  déposée, dans un sens ou dans l'autre) ; son suzerain, son vassal, une maison
  du même suzerain ; un allié, ou un pays qu'elle garantit ; un pays avec
  qui court une trêve, dont le refus dit le terme ; un pays qui ne tient aucun
  lieu, vassaux compris ; et sans raison de guerre. Une guerre (`World.guerres`)
  porte son agresseur, son défenseur (la tête du pays visé), son tick et sa
  raison ; elle finit comme le dit « La paix », et le numéro d'une guerre finie
  ne se reprend pas. Une déclaration qui ne tient plus quand elle
  s'applique (l'autre vient de la déclarer) n'ouvre rien.
- `lever_armee` (`maison`, `lieux` : `[[cell, rang, hommes], …]`, `vivres_kg`) :
  **la levée est fermée** sans caserne achevée dans la cellule de la capitale
  de la maison (son siège au registre), ou quand le bourg de cette capitale
  n'est plus à elle. Un siège hors du bourg la trouve fermée tant que la maison
  n'a pas le bourg : « la levée est fermée : votre siège n'est pas le bourg de sa
  terre », une caserne se bâtit au bourg. Un tel siège ne lève pas d'armée et ne
  s'assiège pas. Elle se refuse encore pour un lieu qui n'est pas à elle,
  plus d'hommes que la part du lieu (`floor(part × facteur × (habitants +
  levés)) − levés − promis`, les levées déposées étant encore des habitants),
  plus d'hommes que les paysans de la cellule, plus d'hommes que la borne du
  pays n'en laisse, ou des vivres au-delà du grain
  libre du grenier (qui compte les ouvertures, les réponses et les vivres déjà
  déposés). L'armée naît au bourg de la capitale.
- `marcher` (`maison`, `armee`, `cell`, `rang`) : refusée pour une armée
  inconnue ou d'une autre maison, un lieu inconnu, le lieu où elle est déjà,
  ou sans chemin terrestre. Elle pose la destination et la route, et lève le
  siège.
- `assieger` (`maison`, `armee`) : refusée pour une armée qui marche encore,
  hors d'un bourg (« pas une place »), devant sa propre place, qui assiège
  déjà, ou si la maison n'est pas en guerre avec le maître du bourg.
- `donner_l_assaut` (`maison`, `armee`) : l'armée qui assiège une place y monte
  au tick suivant (« Le siège et l'assaut »).
- `renvoyer_armee` (`maison`, `armee`) : les vivants rentrent dans leurs lieux
  d'origine, comme paysans, et les vivres restants au grenier.

**Les soldats sont des habitants.** La levée retire les hommes de leurs lieux
et autant de paysans de leur cellule (`ecrire_habitants_par_metier`) ; une
armée (`World.armees`) garde ses effectifs par lieu d'origine,
`((cell_id, rang, hommes), …)`, sans seconde clé spatiale. À tout jour :
habitants des lieux + effectifs des armées + `World.morts_des_armees` =
habitants d'avant, aux naissances et morts ordinaires près. Un lieu levé
manque de bras à la moisson comme sous un chantier : en juillet, il récolte
moins que son témoin. **Les vivres sont des kilos du grenier** : ils en
sortent à la levée, sont mangés (cumul `World.mange_par_les_armees_kg`) ou
rendus au renvoi ; une armée dont tous les hommes sont morts rend ses vivres.
Aucun kilo ni aucune personne ne se crée.

**Le maillon** (`guerre.avancer`), après les bâtiments de province et avant la
production, armée par armée, par identifiant ; sans armée, il ne lit ni
n'écrit rien :

1. **la chute** — une place dont le bourg a faim depuis
   `jours_de_faim_avant_la_chute` jours (`duree_faim_ticks` de la veille ; ses
   murs et sa forteresse agrandis en ajoutent, grandeur `siege`), ou
   s'est vidé, tombe (voir plus bas) ; le siège se lève de lui-même si l'armée
   a quitté la place ou n'est plus en guerre avec son maître, et le compte d'une
   place qu'aucune armée n'assiège plus s'efface en fin de maillon, même sans
   armée au monde ;
2. **la marche** — l'armée fait `km_par_jour`, tronçon par tronçon : de son
   lieu au bourg de sa cellule (distance des places), d'une cellule à la
   suivante (`guerre.longueur_de_marche` : l'arête, à l'allure que `marche.relief`
   laisse dans la plus rude des deux terres ; un convoi de charrettes, lui, suit les
   facteurs du transport), par le plus court chemin terrestre posé par
   `marcher`, égalités par `cell_id`, puis du bourg au lieu visé ; arrivée, sa
   destination s'efface. Les places sont celles du chargement
   (`World.ancres_des_bourgs`) : une conquête ne déplace pas un bourg, et
   `places_du_monde` les lit aussi ;
3. **la ration** — `hommes × ration` ; l'armée mange d'abord ses vivres, puis
   prend ce qui manque au lieu où elle est, au plus `part_prise_par_jour` de son
   stock (le panier du lieu et celui de sa cellule) ; devant une place, elle
   le prend au lieu le mieux garni de la cellule hors du bourg. Le reste
   devient sa dette, remboursée sur ses vivres quand elle est rassasiée ;
4. **les morts** — la dette tue avec la formule des lieux :
   `taux = min(dette / hommes × HUNGER_DEATH_SCALE, MAX_DEATH_RATE_PER_TICK)`,
   avec son report de fraction ; les morts se partagent entre les lieux
   d'origine par `partager` et s'ajoutent à `morts_des_armees`. Les morts ne
   rentrent pas.

Après la dernière armée, s'il en reste au moins deux, viennent les rencontres
(« La rencontre »), puis les comptes des sièges levés s'effacent. Viennent enfin les
assauts ordonnés et la journée de travail devant chaque place assiégée (« Le siège et
l'assaut »).

**Le siège ferme la place.** Tant qu'il tient, aucun grain n'entre dans la
cellule assiégée (`guerre.places_assiegees`) :

- la récolte du jour de son bourg passe aux vivres de l'assiégeant, avant le
  prélèvement (`guerre.prendre_la_recolte`) ;
- ses arêtes terrestres et son quai tombent à zéro au commerce
  (`engine._fermer_les_places`) : elle ne reçoit ni n'envoie rien ;
- les chemins entre ses champs et son bourg sont fermés à la consommation ;
- un secours qui arrive à son bourg attend le lendemain
  (`guerre.retenir_les_secours`, en perdant ce que perd un convoi) ;
- ses chantiers du plan (motif `payeur_absent`) et de province attendent : le
  grain du payeur n'y entre pas.

**La place est fermée aux personnes** comme au grain : ni la migration de famine
ni le mieux-vivre ne prennent son bourg pour départ ou pour destination (« Les
départs »). Les autres lieux de sa cellule restent ouverts.

**La place se rationne** (niveau 2) : elle mange ce que le monde ne compte pas,
bêtes, chevaux, herbes. Après le repas du jour, la dette du bourg assiégé vaut
`min(dette, max(plafond, dette avant le repas))`, où `plafond =
dette_maximale_rations × ration d'un jour × habitants du bourg`
(`guerre.borner_la_dette`), et `food_deficit_kg` de la cellule est la somme des
dettes de ses lieux. Une dette plus vieille que le siège ne s'efface pas. La
dette ne monte plus, mais ne redescend pas quand le bourg perd des habitants :
par tête, elle passe alors un peu le plafond. La durée de faim n'est pas
touchée. Bornée, la dette tue peu, pendant le siège comme après la chute, le
temps que le grain revienne.

**Des habitants fuient** (niveau 2). Quand le siège se pose (`assieger`, premier
assiégeant de la place), `fuite_a_l_arrivee` des habitants du bourg part ; puis,
chaque jour où le bourg assiégé a faim, après tous les repas,
`fuite_par_jour_de_faim` (`guerre.fuir_la_faim`). La fraction d'habitant attend
au compte du siège. Les refuges sont les autres lieux de la cellule et les
bourgs des cellules voisines terrestres que personne n'assiège ; les fuyards s'y
partagent à proportion de leur nourriture (`partager`, refuges triés par
`(cell_id, rang)`). Sans nourriture dans aucun refuge, personne ne fuit. Qui
change de cellule quitte les métiers de l'une et rejoint ceux de l'autre ; le
flux du jour note le mouvement ; aucun kilo ne bouge.

**Les réfugiés rentrent** (niveau 2). Quand le compte d'un siège s'achève, à la chute
(`guerre.tomber`, une fois le compte noté dans la prise) ou quand plus aucune armée
n'assiège la place (`guerre._clore_les_sieges_leves`, place par place), la part
`siege.retour_des_fuyards` des fuyards du compte rentre au bourg, refuge par refuge dans
leur ordre : `floor(part × personnes)`, au plus les habitants qui restent dans ce lieu. Un
refuge dont la cellule est elle-même assiégée garde les siens. Qui change de cellule quitte
les métiers de l'une et rejoint ceux de l'autre ; le flux du jour note le mouvement ;
aucun kilo ne bouge. Les autres restent où ils ont trouvé refuge.

**Le compte du siège** (`World.sieges`, `cell_id` → `guerre.Siege`) porte
`assiegeant` (le premier), `defenseur`, `debut`, `habitants` (ceux du bourg
avant la première fuite), `morts` et `naissances` du bourg, `leves` (ses hommes
partis sous les armes moins ceux rentrés pendant le siège), `refuges`
(`(cell_id, rang, personnes)`, cumulés) et `reste_fuite`. Chaque jour de siège,
exactement : `habitants + naissances − morts − leves − fuyards` = population du
bourg, `fuyards` étant la somme des refuges. Il s'efface quand plus aucune armée
n'assiège la place, et à la chute, et ses fuyards rentrent.

Le bourg mange ce qu'il garde, puis a faim. Mesuré sur la graine 0, sur la
voisine que Milan assiège, réduite à dix jours de ration : elle tombe vingt et un
jours après la pose du siège ; de ses 30 631 habitants, 5 660 ont fui, 2 950 sont
morts et 22 021 restent. La même place, ravitaillée chaque jour de ce qu'elle
mange, ne tombe pas. Avec la soudure de 1400, une place assiégée en hiver garde
ses vivres jusqu'à la moisson.

**La chute** (`guerre.tomber`) : les lieux de la cellule que tenait le maître
du bourg passent à l'assiégeant (`guerre.transmettre`, `ecrire_maitre`) ; leurs routes de
prélèvement vont désormais au grenier du nouveau maître
(`convois.changer_de_maitre`, qui réécrit seulement ces entrées) ; ses
bâtiments et chantiers de province de l'ancien maître dans la cellule passent
au nouveau ; la prise est notée dans `World.prises` (`tick`, `cell_id`, `de`,
`a`, `armee`, `rangs`, `siege`) et tous les sièges de la cellule s'achèvent.
`siege` est le document du compte, fermé, avec `restent`, les habitants du bourg
à la chute, avant le retour des réfugiés ; `null` si la place tombe sans compte. Une
capitale prise garde son siège au registre : la levée de son ancienne maison
se ferme.

**Le service et la photographie.** `GET /guerres` sert, au tick publié,
`{tick, date, guerres, treves, armees, prises, morts_des_armees, sieges,
propositions, paix, hommages, batailles}`
(`guerre.document_de_la_guerre`, sans arrondi ; `sieges` triés par `cell_id`,
chacun `{cell_id, assiegeant, defenseur, debut, habitants, morts, naissances,
leves, fuyards, refuges, reste_fuite, restent}`, `refuges` en
`[cell_id, rang, personnes]`) : chaque guerre porte
`{identifiant, agresseur, defenseur, debut, raison}`, sa raison étant
`{regle, texte, nom, depuis, source, cell_id}` ; chaque trêve qui court,
`{identifiant, maisons, fin, date_de_fin, raison}` ; chaque armée porte son lieu,
ses effectifs par lieu d'origine, son effectif total, ses vivres, sa route en
cellules, sa destination et la cellule qu'elle assiège ou `null`. Le document
est copié à la publication ; ses octets naissent à la première lecture de
`/guerres`, sans le verrou du tick, puis restent pour ce tick publié. Le service
seul ajoute à chaque armée `etapes`, les places qu'elle doit encore atteindre
dans l'ordre du maillon (avec une route : son bourg si elle part d'un autre
lieu, le bourg de chaque cellule de sa route, puis le lieu visé s'il n'est pas
un bourg ; sans route, le lieu visé dans sa cellule ; vide sans destination),
à chaque guerre `derniere_avancee` et `s_epuise_le` (« La paix »),
à chaque bataille le `point` de son lieu, à chaque siège sa garnison, ses murs et ses travaux (« Le siège et l'assaut »),
et `point` : la place de son lieu, avancée vers la première étape de la part
du tronçon déjà faite (`avance_km` sur la longueur de `_troncon_km`, au plus
toute). La carte la dessine où elle marche sans rien recalculer
(`guerre.document_servi_de_la_guerre`).

`GET /guerres/ordres?maison=X[&cell=C]` sert le devis des ordres de guerre de
la maison, lu sous le verrou du tick (`guerre.devis_des_ordres`) ; il n'écrit
rien. Chaque refus y est celui que le dépôt rendrait au même instant, par les
mêmes fonctions et les mêmes intentions déjà déposées. `levee` : son refus
(`raison_levee_fermee`), les lieux de la capitale tenus par la maison avec
`hommes_max` (leur part restante, au plus les paysans libres de la cellule et, tous
ensemble dans l'ordre servi, ce que le pays peut encore lever), `hommes_max_du_pays`,
`paysans`, `grain_libre_kg`, `ration_kg_par_homme_par_jour`, et `batiment` :
le devis du bâtiment de levée dans la capitale (`batiments.devis` : `nature`,
`nom`, `cell_id`, `journees` et `cout_kg` comptés comme au dépôt, durée et coût
modifiés compris, `bras_par_jour`, `manque_kg`, le grain qui manque au
grenier pour ce dépôt (le coût moins le grain disponible, le grenier moins les
bâtiments déjà déposés ; 0 s'il n'en manque pas), et `refus`, celui de
`batir_dans_une_province` sans parcelle, bâtiments déjà déposés compris), ou
`null` pour une capitale hors de la carte. La ville y lit le prix de la
caserne avant de la poser. `cible` (avec
`cell`) : le maître du bourg de C, le pays que la déclaration attaquerait
(`defenseur`), le refus de lui déclarer la guerre et, sans refus, la `raison`
qu'aurait la guerre.
`armees` : pour chaque armée de la maison, son lieu, ses hommes, ses vivres,
son siège et sa destination ; `ordre`, celui déposé aujourd'hui et pas encore
appliqué (`null`, ou son `type` et la `destination` d'une marche, `[cell_id,
rang]`) ; `arrivee`, pour une armée en marche, les `km` freinés qui lui restent
(`reste_a_marcher_km` : ses tronçons, moins le chemin déjà fait) et les `jours`
qu'ils prennent, exacts si aucune ennemie ne l'arrête, sinon `null` ; `marche`
vers le bourg de C (avec `cell` : son
refus, sa route, ses `etapes` (les places des bourgs qu'elle traverserait, celles
que `/guerres` sert une fois l'ordre donné ; vides avec un refus), ses `km` freinés
de son lieu au bourg de sa cellule puis d'arête en arête, et
`jours = max(1, ⌈km / km_par_jour⌉)`) ; `assieger` (son
refus) ; `assaut` (son refus, et l'avis du capitaine) ; `renvoyer` (son refus, les hommes et les vivres rendus) ; `meneur`,
`mener` et `rentrer` (« Le chef à l'armée »). Une maison
inconnue rend 404, une cellule inconnue 404, une cellule mal écrite 400.
**Niveau 2** : les jours de marche sont une estimation qui part du lieu de
l'armée, sans le chemin déjà fait vers sa prochaine étape.

La photographie porte `guerres`, `treves`, `armees`, `prises`, `sieges`,
`propositions`, `paix`, `hommages` et `batailles` seulement s'ils sont non vides,
et `commande_ses_batailles` seulement s'il est vrai ; `to_dict()`
porte de même `guerres`, `treves`, `armees`, `armees_levees`, `prises`,
`morts_des_armees`, `mange_par_les_armees_kg`, `sieges` (sans `restent`),
`propositions`, `propositions_deposees`, `paix`, `hommages`, `batailles` (chaque
résumé avec sa composition, son journal et, ouverte, son pas et ses ordres),
`degats` (les murs abîmés), `assauts_ordonnes`,
`commande_ses_batailles` s'il est vrai et `graine`, celle du chargement, si elle
n'est pas nulle. Un monde chargé porte dès le tick 0 les guerres et les trêves de 1400.

### La rencontre

`sim/rencontres.py` et la section `[rencontre]` de `data/bataille.toml`
(**niveau 2**). Elle vient à la fin du maillon de la guerre ; avec moins de deux
armées, ou dans un monde sans carte, rien n'est lu ni écrit.

**Qui se rencontre.** Deux armées en guerre (`guerre.en_guerre`), chacune avec
des hommes :

- au même lieu : même `cell_id`, même `rang`, `avance_km` nulle ;
- sur la même arête en sens contraire, entre deux bourgs, quand leurs avances
  font ensemble la longueur de l'arête. Le champ est au bourg le plus proche du
  point de rencontre.

Nul ne passe à travers : dans la marche, une armée qui arrive à un lieu où se
tient une ennemie s'y arrête pour ce jour en gardant sa destination ; sur une
arête, elle s'arrête au point où elle croise celle qui vient en face, et elle ne
part pas sur une arête par où une ennemie vient d'arriver. Qui ne fait que
quitter le lieu d'une ennemie n'est pas arrêté.

Une seule rencontre par lieu et par jour (les lieux d'abord, puis les arêtes),
et une armée n'est que dans une. Les camps sont le couple en guerre de plus
petits identifiants, puis toute autre armée en guerre avec l'un et pas avec
l'autre, qui rejoint cet autre. **L'assaillant** est le camp dont une armée est
arrivée ou a été levée ce jour quand aucune de l'autre ne l'a été ; sinon celui
dont le pays ne tient pas le bourg ; sinon le premier. La maison qui parle pour
un camp est celle de sa plus grosse armée (égalité : plus petit identifiant), ou
celle du joueur si elle y est.

**Qui commande un camp** (`rencontres._commandement`). Si une de ses armées est
menée par le chef de la maison qui parle (« Le chef à l'armée »), c'est lui, avec
sa compétence de guerre + `presence` (2), au plus le maximum des compétences.
Sinon, la meilleure de celle de qui gouverne la maison (`jauges.competences`, à
défaut `troupes.competence_moyenne`) et de celle de son maréchal
(`conseil.titulaires`). Le métier que les lois de la maison donnent à ses hommes
(`lois.metier`) s'y ajoute, quel que soit celui qui commande, sans passer ce
maximum. La même règle vaut pour la force que comptent les
capitaines, l'IA et les montages : d'une armée, d'une levée ou d'une garnison,
qui n'ont pas leur chef avec elles. Le `chef` servi d'un camp est qui commande :
le chef présent, sinon le maréchal s'il vaut mieux, sinon le chef de la maison ;
`nom` est celui qu'il porte ce jour-là, `presence` dit si le chef y est, `sort`
ce que la bataille a fait de lui (`tue`, `blesse` ou nul).

Chaque armée entre avec ses hommes par arme (`repartir_les_armes`, d'après le
relief de leurs lieux), sa **faim**
`min(1, dette_kg / (hommes × ration × jours_de_faim_pleine))` et sa **fatigue**,
`fatigue_de_la_marche` si elle a marché ce jour, sinon 0. La graine de la
bataille est `{graine du monde}:{tick}:{identifiant}` : rien n'est tiré au
générateur du monde, et les récoltes d'un monde ne changent pas parce qu'on s'y
bat.

| réglage | valeur | ce qu'il règle |
|---|---|---|
| `jours_de_faim_pleine` | 10 | les jours de rations manquées d'une armée affamée au plus |
| `fatigue_de_la_marche` | 0,15 | la fatigue d'une armée qui a marché |
| `force_perdue_par_faim`, `force_perdue_par_fatigue` | 0,35 et 0,3 | ce que le capitaine retire à la force d'une armée |
| `force_par_competence` | 0,05 | ce que vaut chaque point du chef au-dessus de la moyenne |
| `rapport_pour_livrer` | 0,7 | la part de la force adverse sous laquelle un capitaine se dérobe |
| `vivres_laisses` | 0,25 | la part de ses vivres qu'un camp laisse en se dérobant |
| `vivres_perdus` | 0,5 | la part de ses vivres que le vaincu perd |

**Livrer ou se dérober.** Un capitaine (l'IA, ou le joueur qui ne commande pas)
livre bataille si la force de son camp — `Σ hommes × (1 − 0,35 × faim) ×
(1 − 0,3 × fatigue)`, fois `1 + 0,05 × (compétence − 5)` — vaut au moins
`rapport_pour_livrer` fois l'adverse, ou si une de ses armées n'a pas de refuge.
Sinon il se dérobe ; si les deux le font, l'assaillant seul s'en va. Le camp qui
se dérobe lève ses sièges, laisse `vivres_laisses` de ses vivres à la plus grosse
armée d'en face et marche vers son refuge dès le lendemain. L'engagement finit
`derobee`, sans combat.

**Le refuge** d'une armée est le bourg le plus proche par les routes terrestres
(égalités par `cell_id`), hors du lieu de la rencontre, tenu par une maison de sa
chaîne, de son pays ou d'un pays qui combat à ses côtés, avec qui elle n'est pas en
guerre, que personne n'assiège
et où ne se tient aucune ennemie.

**Après la bataille**, pour chaque armée, par arme et à proportion de ce que
chaque lieu a donné (`partager`) : les morts quittent le monde
(`morts_des_armees`), les blessés et les fuyards rentrent dans leur lieu comme
paysans, les restants restent. Habitants, hommes sous les armes et
`morts_des_armees` font une somme constante à l'homme près. Le vaincu lève ses
sièges ; `vivres_perdus` de ses vivres (tous, pour une armée sans hommes) passent
à la plus grosse armée du vainqueur ; il marche vers son refuge, ou se disperse
s'il n'en a pas (ses hommes chez eux, ses vivres au grenier). Le vainqueur garde
sa route, son siège et sa place sur une arête.

**Ce qu'un chef risque** (`famille_vie.a_la_bataille`, table `a_l_armee`).
Après toute bataille jouée, assauts compris, chaque chef qui menait une des
armées engagées (celui de la maison qui parle comme celui d'un allié) tire une
fois sa vie puis, s'il la garde, sa santé, au hasard de la famille
(`famille.tirage`), jamais à celui du monde ni de la bataille :

`chance = (meurt_* ou blesse_* + par_part_des_pertes × part) × assaut × traits`

| réglage | valeur | ce qu'il règle |
|---|---|---|
| `meurt_vainqueur`, `meurt_vaincu` | 0,01 et 0,04 | la mort, selon l'issue |
| `blesse_vainqueur`, `blesse_vaincu` | 0,05 et 0,12 | la blessure, selon l'issue |
| `par_part_des_pertes` | 0,15 | fois la `part` des hommes de son armée morts ou blessés |
| `assaut` | 1,5 | le facteur d'un assaut |
| `vaillant`, `craintif` | 1,3 et 0,7 | le facteur de ces traits |

Tué, il meurt de `bataille` et sa succession s'ouvre le jour même, dans le tick,
une fois le champ rendu au monde. Blessé, il prend le mal `blessure`, quitte
l'armée et la chronique le note. Dans les deux cas l'armée continue. Une
dérobade, et un assaut auquel on renonce, ne risquent rien. Le `chef` d'un camp
porte `sort` : `null`, `tue` ou `blesse`, celui du chef présent.

**L'engagement** (`World.batailles`, jamais retiré) porte `identifiant`, `tick`,
`cell_id`, `rang`, `guerre` (la plus petite qui les oppose), `etat`, les deux
camps, `derobade`, `issue`, le bilan et les vivres passés. Menée par des
capitaines, une bataille finie ne garde que son entrée : la rejouer la rend
pareille. Celle du joueur garde aussi son journal d'ordres.

**La bataille du joueur.** Avec `commande_ses_batailles` (faux au départ), si une
armée de sa maison est d'un camp et que l'autre ne se dérobe pas, l'engagement
s'ouvre en `rencontre` et **retient le jour** ; plusieurs peuvent l'être. Le
joueur livre (`en_cours`) ou se dérobe ; la bataille finie rend aussitôt ses
pertes au monde. Une armée en bataille ouverte refuse `marcher`, `assieger` et
`renvoyer_armee`, au dépôt comme au devis. Au moteur nu (`engine.tick` appelé
avec une bataille ouverte), le capitaine tranche et la finit au tout début du
tick : un tick n'échoue jamais pour cela.

**Les preuves** (`sim/tests/test_rencontres.py`). Une preuve longue : deux
maisons de l'IA en guerre, chacune avec sa caserne et du grain, sans aucun geste
écrit ; l'une assiège la place d'un vassal de l'autre, qui lève, marche à son
secours et gagne la bataille ; le vaincu rentre, la guerre finit par un traité où
ses batailles perdues pèsent, et les hommes se conservent à chaque geste. Sans
les rencontres, la place tombe et la guerre dure. Une preuve `chronometre` :
`jouer_un_tick()` entier avec l'IA, une bataille de mille contre mille chaque
jour mesuré, sous `BUDGET_TICK_MS`. Sur le VPS, une bataille de cette taille
coûte environ 45 ms, dont 38 au pas de la bataille.

### Le siège et l'assaut

`sim/siege.py` et `data/siege.toml` (**niveau 2**). Un siège affame la place ; l'assiégeant peut aussi y monter.
Le combat est celui de « La bataille », dans la ville même (« L'assaut d'une place »).

**La place** (`siege.entree_de`, le seul endroit qui lise ses murs) est murée par, dans cet ordre : le mur que son
maître a tracé et achevé, nu, percé d'une porte où passe chaque rue ; dans une ville dessinée, l'étape où en est son
enceinte, une tour à chaque angle et à chaque porte ; ailleurs, le vieux mur de toute ville de
`habitants_d_une_ville_muree` habitants au premier jour, avec des tours à partir de
`habitants_d_une_ville_a_tours`. Les autres sont ouvertes. La forteresse d'une ville dessinée se ferme à partir de
son étape `forteresse_close`.

**La garnison** est faite de gens du bourg : `part_des_habitants` × habitants × le facteur `levee` du lieu, au plus
ses paysans ; `part_des_tireurs` tirent, les autres tiennent le mur, avec le courage `courage` et la faim du bourg
(sa dette, 1 au plafond d'un siège). Le jour de l'assaut, elle quitte le bourg et ses paysans pour une armée de son
maître (`lever_la_garnison`) ; l'assaut fini, les vivants rentrent chez eux. L'habitant perdu est l'homme tombé.

**Les travaux** (`Siege.travaux`). Depuis le lendemain de la pose du siège, `part_des_hommes` des assiégeants,
`bras_au_plus` au plus, bâtissent chaque jour devant une ville murée : une échelle pour `hommes_par_echelle`
hommes, puis un bélier pour `hommes_par_belier` (un au moins), puis une machine pour `hommes_par_machine` (une au
moins, `machines_au_plus` au plus). Chaque ouvrage demande son bois et ses journées (`[ouvrages]`) ; le bois d'une
ville dessinée sort de sa futaie, et s'y arrête. Une machine tire `tirs_par_jour` fois par jour sur le pan devant
lequel l'assaut se rangerait ; percé, elle passe au voisin, jusqu'à `breches_au_plus` brèches. Le jour d'un assaut,
tous y sont et les machines y tirent : la place ne change que par lui, même quand il attend encore le joueur.

| ouvrage | bois | journées |
|---|---|---|
| échelle | 60 kg | 4 |
| bélier | 3,5 t | 100 |
| machine | 14 t | 900 |

**Donner l'assaut** (`donner_l_assaut` : `maison`, `armee`). Se refuse à une armée qui n'assiège rien ; le jour où
le siège se pose ; `repos_jours` jours après un assaut repoussé ; sans échelle, ni bélier, ni brèche devant un mur
entier. L'assaut se livre dans le tick, après les rencontres (`rencontres.donner_les_assauts`), un par place :
toutes les armées qui l'assiègent sans être en guerre avec celle-là y montent. C'est un engagement
comme un autre (« La rencontre »), qui garde en plus la place telle qu'il l'a trouvée (`Engagement.assaut`) pour
qu'on le rejoue. Il retient le jour pour un joueur qui commande ses batailles, qu'il attaque ou qu'il défende ; un
défenseur ne se dérobe pas de ses murs, un assaillant peut renoncer. Une place que personne ne peut garder tombe
sans combat.

**L'avis du capitaine** (`siege.avis`) dit ce que vaudrait l'assaut avant de le donner : la force menée
(`rencontres.force_des_armees`), divisée par celle qui donnerait une chance sur deux,

```
besoin = force de la garnison × hommes pour un défenseur × max(1, (défenseurs / garnison_ordinaire) ^ ¼)
```

où les hommes pour un défenseur (`[avis]`) valent 0,6 devant une ville ouverte, 1,4 devant un mur entier, 0,65 et 0,4
devant une et deux brèches (une porte brisée en est une) ; les échelles ou le bélier qui manquent en demandent plus,
bien plus devant un château qui se ferme, une porte entamée moins. Ces chiffres sont tirés de 7 000 assauts joués sur
des villes de toutes tailles : au rapport 1, l'assaillant l'emporte une fois sur deux ; à 1,8, neuf fois sur dix.
Le mot va de « perdu d'avance » à « gagné d'avance ».

**Après l'assaut** (`siege.rendre_la_place`) :

- les pans et les portes abîmés restent dans le monde (`World.degats`, cellule → `Degat` : `genre`, le point,
  `reste` de 1 à 0, le tick) : un pan de mur percé, une porte brisée ;
- les maisons brûlées sont des ruines (« La cité »), avec le feu que les fléaux connaissent (« Le plan compte ») ;
- une place prise passe à l'assiégeant comme par la faim (**la chute**), et `part_du_sac` du grain de son bourg
  passe dans les chariots de sa plus grosse armée ;
- un assaut repoussé laisse le siège en place ; les échelles dressées et les béliers menés aux portes sont perdus.

**Réparer** (`reparer_les_murs` : `maison`, `cell`). Dans une ville dessinée, c'est un chantier de plus de « La
cité », l'ouvrage `reparation` : `breche_m` mètres de courtine par pan percé, `porte_bois_kg` et `porte_journees`
par porte brisée, à proportion de ce qui manque, la pierre tombée resservant (`ressert`). Un pan abîmé après
l'ouverture du chantier attend le suivant. Ailleurs, le bourg relève seul ses murs, `bras` paysans par jour payés au
grenier de son maître. Une place assiégée attend.

**Ce que `/guerres` en sert** : chaque siège porte en plus `garnison`, `muree`, `murs_m`, `breches` et `travaux`
(`echelles, beliers, machines, faites, bois_kg, x_m, y_m, dernier_assaut, ouvrage, bras, jours_restants`) ; un
engagement porte `assaut` (`muree, echelles, beliers, machines, breches`, puis `dommages` : `pans, portes, brulees,
sac_kg`). Dans `/guerres/ordres`, chaque armée porte `assaut: {refus, avis}`, `avis` valant `null` hors d'un siège ou
`{cle, mot, rapport, hommes, garnison, pret}`.

**Ce que `/cite` en sert** : `siege`, `null` quand personne n'assiège la ville, sinon `{maison, hommes, garnison, jours,
camp, cote, battu, echelles, beliers, machines}` : la maison de l'assiégeant, ses hommes sous les murs, ceux qui les
tiendraient contre lui (la `garnison` de `/guerres`), depuis combien de jours, le pan devant lequel il campe (celui que
des murs entiers lui font choisir : il n'en change pas), celui devant lequel il se rangerait aujourd'hui pour l'assaut,
celui que battent ses machines (`null` sans machine, ou le jour où il vient de tomber), et ce qu'il a bâti. L'écran y
dresse le camp et poste des guetteurs aux murs ; le camp de l'assaut est au même endroit.

### La paix

`sim/paix.py` et `data/paix.toml`. Seules les deux maisons qu'une guerre oppose
directement, son agresseur et son défenseur, traitent ; chacune pour son pays et
pour ses alliés, que la paix sort de la guerre avec elle.

**Les termes**, vus de la maison qui les dépose :
`{"donne": {"terres": [cell_id, …], "grain_kg": x, "hommage": bool}, "recoit": {…},
"treve_annees": n}`, tous les champs obligatoires. Une **terre** est faite des
lieux d'une cellule que tient le pays du cédant (`raisons.tete_du_pays(maître)`) ;
`cell_id` reste la seule clé. Ne rien donner ni recevoir est une paix blanche.

**Les trois gestes**, par `recevoir_intention`, appliqués au tick suivant ; le
service n'accepte ceux du joueur que pour sa maison. Une proposition
(`World.propositions`) porte `identifiant`, `guerre`, `de`, `a`, `termes`, `tick`,
`etat` (`en_attente`, `acceptee`, `refusee`, `caduque`) et `reponse` (`null` ou
`{tick, total, raisons}`). Les identifiants viennent d'un compteur du monde,
jamais réutilisés ; une proposition neuve remplace la précédente du même auteur
pour la même guerre. Sans réponse après `proposition_jours`, elle est caduque.

- `proposer_paix` (`maison`, `cible`, `termes`) : refusée, dans cet ordre, pour
  une maison ou une cible inconnue ; une maison qui n'est pas la tête de son
  pays ; aucune guerre entre elle et la cible ; une proposition déjà déposée ce
  jour pour cette guerre ; des termes mal formés ; une terre où le cédant ne
  tient rien ; la terre de la capitale du cédant (la cellule de son siège) ; une
  terre nommée deux fois ; une terre vers une maison sans siège sur la carte ;
  du grain dans les deux sens ; plus de grain que le payeur n'en a (le
  proposant : son grain libre ; l'autre : son grenier) ; une rançon d'une maison
  ou vers une maison sans siège sur la carte ; l'hommage dans les deux sens ;
  l'hommage d'une maison qui a déjà un suzerain, ou à une maison qui dépend
  d'elle ; une trêve hors des bornes. Une maison dont le suzerain vient de la table
  des puissances peut pourtant le quitter pour le pays qui a contre elle une
  revendication ouverte : le lien neuf remplace l'ancien. Ainsi la Savoie peut
  obtenir l'hommage de Saluces, que la France tient.
- `accepter_paix` et `refuser_paix` (`maison`, `proposition`) : refusées pour une
  proposition inconnue, adressée à une autre maison, qui n'attend plus de
  réponse, ou à qui une réponse est déjà déposée ce jour. `accepter_paix` se
  refuse encore quand les termes ne tiennent plus ; le payeur de la rançon y
  compte son grain libre, et le grain d'une acceptation déposée est engagé comme
  celui d'une levée.

À l'application, tout se revérifie : une proposition dont la guerre a fini
n'entre pas ; une acceptation dont les termes ne tiennent plus n'écrit rien et la
proposition reste en attente. La réponse garde le `total` et les `raisons` de la
maison qui répond, lus avant tout changement ; pour la maison du joueur, `total`
et `raisons` valent `null`. Un siège ordonné le jour où la paix se signe ne se
pose pas.

**La signature** (`paix.signer`) :

1. chaque terre cédée passe à la maison qui traite, comme à la chute d'une place
   (`guerre.transmettre`) : chaque maître du pays cédant dans la cellule transmet
   ses lieux, leurs routes et ses bâtiments de province ; la ville et ses
   consignes ne se remettent que si le bourg change de main. Rien ne s'ajoute à
   `World.prises` : un traité ne laisse pas de place perdue ;
2. la rançon quitte le grenier du payeur en convoi vers le siège de l'autre
   (`World.convois`, les jours de `convois._avec_jours`), perd en route comme
   tout convoi dès le jour même, et entre au grenier à l'arrivée, qui paie le dû
   au suzerain comme toute arrivée. Les flux la comptent au `rendu` du payeur et
   à la charge en route du bénéficiaire ;
3. l'hommage entre à `World.hommages` (`{vassal, suzerain, tick}`) et
   `World.liens_des_maisons[vassal]` prend ce suzerain, ensembles gardés. Le
   registre ne change pas : comme la Bourgogne envers la France, le vassal garde
   son pays, ne déclare plus la guerre à son suzerain et le suit dans les
   siennes ;
4. une trêve (`raisons.Treve`, règle `traite_de_paix`) lie chaque maison d'un camp à
   chacune de l'autre jusqu'à `tick + treve_annees × 365` jours ;
5. la guerre sort de `World.guerres` et ses propositions de `World.propositions` ;
   `World.paix` reçoit `{tick, issue: "traite", guerre, proposition, terres:
   [{cell_id, rangs, de, a}], treve}`. Les sièges entre les deux se lèvent au
   maillon de la guerre du même tick.

**Le maillon** (`paix.avancer`), juste après `guerre.avancer` ; sans guerre ni
proposition, il ne lit ni n'écrit rien :

- **la caducité** des propositions sans réponse ;
- **la conquête** : les jours où une place est tombée, une guerre dont un des deux
  côtés, vassaux compris (`raisons.chaine`), ne tient plus aucun lieu finit,
  issue `conquete`, sans trêve ni proposition ;
- **l'épuisement** : la dernière avancée d'une guerre est le plus tardif de son
  début, de la dernière place neuve prise entre les deux camps (la dernière fois
  qu'une place a changé de camp pour la première fois dans cette guerre : une place
  reprise encore et encore n'avance personne), du début d'un siège en
  cours entre eux et de leur dernière bataille livrée (une dérobade n'en est pas
  une). Un camp rassemble les maisons dont la chaîne contient
  l'agresseur, ou le défenseur. Après `jours_sans_avancer` jours, la guerre finit,
  issue `epuisement` : chacun garde ce qu'il tient, et une trêve de
  `epuisement.treve_annees` ans suit (règle `guerre_epuisee`).

**Ce que pèse une paix** (`paix.peser`, `{accepte, total, raisons: [{regle, texte,
valeur, points}]}` ; `/guerres/paix` y joint le `nom` de chaque raison, de
`data/paix.toml`), vu de la maison : elle accepte à partir de 0 point. Les
quatre premières raisons sont toujours dites, les autres quand elles pèsent.
`lire_la_balance` lit le monde une fois, `peser_les_termes` essaie ensuite autant
de termes qu'on veut.

| raison | points |
|---|---|
| `guerre_en_cours` | `guerre_en_cours` |
| `sans_avancer` | `sans_avancer_par_an` × jours depuis la dernière place neuve prise dans cette guerre, au sens de l'épuisement, ou son début (les sièges ne comptent pas) / 365 |
| `hommes` | `hommes` × (les leurs − les miens) / leur somme, sur ce que chaque camp, alliés compris, peut tenir sous les armes |
| `grenier` | `grenier` × max(0, 1 − grenier / réserve voulue), la réserve que l'IA garde |
| `places_perdues`, `places_prises` | `place_perdue` ou `place_prise` × min(places, `places_maximum`) : une place perdue presse, une place prise contente, moins, car le vainqueur en veut plus. Elle compte si une prise de cette guerre l'a fait changer de camp et que son bourg y est encore |
| `terres_recues` (+), `terres_cedees` (−) | `terre` × terres + `part_du_pays` × habitants de leurs lieux / habitants du pays de la maison |
| `capitale_perdue` | `capitale` : la capitale de la maison (la cellule de son siège) est assiégée par l'autre camp, ou, quand la maison siège au bourg (rang 0), ce bourg obéit à l'autre camp |
| `batailles_perdues`, `batailles_gagnees` | `bataille_perdue` ou `bataille_gagnee` × min(batailles, `batailles_maximum`) : une bataille perdue presse, une gagnée contente un peu. Comptent les batailles livrées (`finie`) en rase campagne entre les deux camps depuis le début de la guerre, jamais les dérobades ni les assauts, qui pèsent par la place qu'ils prennent ; elles ne remettent pas `sans_avancer` à zéro, qui parle de places |
| `places_rendues` (−) | ce que `places_prises` perd quand les termes rendent des places que la maison a prises dans cette guerre |
| `grain_recu` (+), `grain_verse` (−) | min(`grain` × kg / réserve voulue de la maison, `grain_maximum`) |
| `hommage_recu` (+), `hommage_rendu` (−) | `hommage` |
| `cause_obtenue` (+) | `cause`, pour l'agresseur seul : les termes lui donnent la terre en cause de la raison de la guerre (`raison.cell_id`) ou l'hommage de l'adversaire |

**Les données** (niveau 2, plausibles, jamais sourcées) :

| donnée | valeur |
|---|---|
| `traite.treve_annees_minimum`, `traite.treve_annees_maximum` | 1 et 20 |
| `traite.proposition_jours` | 30 |
| `epuisement.jours_sans_avancer`, `epuisement.treve_annees` | 1095 et 3 |
| `poids.guerre_en_cours` | −75 |
| `poids.sans_avancer_par_an` | 25 |
| `poids.place_perdue`, `poids.place_prise`, `poids.places_maximum` | 25, 10 et 3 |
| `poids.bataille_perdue`, `poids.bataille_gagnee`, `poids.batailles_maximum` | 20, 5 et 3 |
| `poids.hommes`, `poids.grenier` | 10 et 15 |
| `poids.terre`, `poids.part_du_pays` | 5 et 120 |
| `poids.grain`, `poids.grain_maximum` | 30 et 25 |
| `poids.hommage` | 35 |
| `poids.cause`, `poids.capitale` | 30 et 40 |
| `ia.treve_annees` | 3 |
| `ia.jours_entre_propositions` | 90 |
| `ia.parts_du_grenier` | 0,5, 0,25 et 0,1 |
| `ia.hommage_rapport_des_hommes` | 2 |

`paix.lire_regles` refuse une section ou un champ inconnu, une année, un jour ou
un nombre de places qui n'est pas un entier positif, un poids négatif (et un
`guerre_en_cours` positif), une trêve minimale au-delà de la maximale, une trêve
de l'IA hors de ces bornes, des parts du grenier vides, hors de ]0, 1] ou non
décroissantes, et un rapport des hommes sous 1.

**La décision de l'IA** (`sim/paix_ia.py`, niveau 2), pure et sans aléa, appelée
par `ia.decider_intentions` après les maisons ; sans guerre, elle ne lit rien.
Elle parcourt les guerres par identifiant, et non les maisons de l'IA : un
pays hors carte ou hors de leur vue (un seigneur sans suzerain) traite aussi,
sans quoi ses guerres ne finiraient jamais par un traité. La maison du joueur,
même en attente, n'y décide rien. Au relevé, `maison` a la forme des autres
gestes de la maison de l'IA, et hors de la vue la `sorte` et l'`id` de sa fiche
du registre. Une
maison ne dépose qu'un geste de paix de chaque sorte par jour ; le reste attend
le lendemain.

- **Répondre.** Dès le lendemain de son entrée, une proposition en attente reçoit
  `accepter_paix` si elle pèse au moins 0 (`paix.peser`) et que le dépôt
  l'accepterait, le grain engagé ce jour par les autres gestes compté, sinon
  `refuser_paix`. La raison : `{regle, cible, guerre, proposition, total,
  raisons}`, `regle` valant `la_paix_pese_assez`, `la_paix_ne_pese_pas_assez` ou
  `les_termes_ne_tiennent_plus`.
- **Proposer.** Au jour du mois de sa part, ou chaque jour quand sa capitale est
  assiégée, l'agresseur puis le défenseur d'une
  guerre sans proposition en attente ni déposée, et pas moins de
  `jours_entre_propositions` jours après sa dernière proposition refusée ou
  caduque de cette guerre. Elle essaie une liste fermée de termes, tous avec la
  trêve `ia.treve_annees`, dans cet ordre : la paix blanche ; ce qu'elle demande :
  une terre, l'hommage, du grain (chaque part de `parts_du_grenier` du grenier de
  l'autre), la terre et chaque part de grain, la terre et l'hommage ; ce qu'elle
  offre : chaque part de son grain libre, la dernière terre qu'elle a prise à
  l'adversaire dans cette guerre, l'hommage. La terre demandée est celle qu'une de
  ses armées assiège si l'adversaire y tient un lieu, sinon la terre en cause de
  la raison de guerre, sinon la place adverse la plus proche de sa capitale à
  `jours_de_marche_max` ; jamais celle de la capitale adverse. L'hommage ne se
  demande ni ne s'offre que si les hommes que peut tenir le suzerain valent au
  moins `hommage_rapport_des_hommes` fois ceux du vassal. Un agresseur dont la
  raison de guerre est une `revendication` sans terre (l'hommage de l'Écosse, la
  couronne de Naples) le demande dès qu'il peut tenir plus d'hommes que l'autre.
- Elle garde les termes que le dépôt accepterait et qui pèsent au moins 0 **pour
  les deux** (`lire_la_balance` une fois par côté), et propose ceux qui pèsent le
  plus pour elle, les premiers de la liste à égalité ; sans aucun, elle se tait.
  Contre le joueur, le même calcul estime ce qu'il accepterait, et c'est lui qui
  répond. La raison : `{regle, cible, guerre, total, raisons, avis: {total,
  raisons}}` ; `regle` vient de sa raison positive la plus lourde hors des
  termes : `places_perdues` donne `des_places_perdues`, `places_prises`
  `un_gain_a_garder`, `batailles_perdues` `d_une_bataille_perdue`,
  `batailles_gagnees` `d_un_gain`, `capitale_perdue` `une_capitale_en_peril`,
  toute autre `la_guerre_n_avance_plus`.

Mesuré sur le VPS, graine 0 : une proposition coûte environ 25 ms (85 au plus) à
la maison qui la cherche, une réponse 10 ms, un jour sans décision moins d'1 ms.

**Le service.** `GET /guerres` porte `propositions` (triées par identifiant),
`paix` et `hommages`, et chaque guerre `derniere_avancee` (tick) et
`s_epuise_le` (date). `GET /guerres/paix?maison=X&cible=Y[&termes=<JSON>]`, sous
le verrou du tick, n'écrit rien et sert `{tick, date, maison, cible, guerre,
termes, refus, avis, le_mien, terres_cedables, treve_permise, grain_libre_kg}` : `guerre` est
la guerre directe ou `null` ; `refus`, celui du dépôt au même instant ; `avis`,
la pesée pour la cible, et `le_mien`, pour la maison, `null` avec un refus ;
`terres_cedables: {maison, cible}`, chacune `[{cell_id, rangs, habitants}]` sans
la capitale ; `treve_permise: {minimum, maximum}`, en années ;
`grain_libre_kg: {maison, cible}`. Sans `termes`, une paix blanche
avec la trêve la plus courte. Une maison inconnue rend 404, un JSON illisible 400.

### L'IA et la guerre

**L'IA**, par les mêmes gestes (« Les décisions et les gestes de l'IA ») :
le jour de sa part, une maison dont la caserne est achevée lève pour secourir une
place de son camp ou contre un ennemi, tient le siège d'un vassal révolté quand son chef est cassant (« Les
vassaux »), ou, après des années de paix, déclare la
guerre à un pays contre qui elle a une raison et que rien ne la retient d'attaquer
(`diplomatie_ia.retenues`, « L'opinion et les alliances ») ; chaque jour, ses armées
secourent, marchent, assiègent ou rentrent, sans buter sur une armée plus forte,
et gardent la place qu'elles prennent ;
en guerre, elle propose la paix et y répond (« La paix »).

**Niveau 3, pas simulé** : le chemin du rassemblement à la levée et du retour
au renvoi (le jour même), le chemin des réfugiés qui rentrent après le siège (le jour même), ce qu'un allié
gagnerait à la paix, les conditions d'un traité autres que les terres, le grain, l'hommage et la trêve.
La solde, la désertion et le butin en pièces : « La monnaie et le trésor ».

## L'opinion et les alliances

`sim/diplomatie.py`, `sim/diplomatie_ia.py` et `data/diplomatie.toml` (niveau 2 : plausible, jamais
sourcé) ; les alliances de 1400 sont dans `data/guerres-1400.json` (niveau 1). Un monde sans
`liens_des_maisons`, construit à la main, n'a pas de diplomatie : rien n'y est lu ni écrit.

**Qui traite** (`Lecture.traite`) : la tête d'un pays que le registre nomme, tant que ce pays tient un
lieu ; 102 le premier jour. Un vassal du registre suit son suzerain, un seigneur plausible n'a pas de
chancellerie. Un vassal de la table des puissances (la Bourgogne) est un pays : il traite.

Un mariage (« La famille ») ne fait que la raison `mariage`, les mariages de 1400 comptant dès le premier jour : aucune alliance n'en naît d'elle-même.

**L'opinion** de A sur B est la somme, bornée à −100 et 100, de raisons qui ont chacune un nom, des
points et une cause (`Lecture.raisons`). Les unes durent autant que leur fait et se lisent sur le
monde, sans y être gardées :

| raison | points | tant que |
|---|---|---|
| `alliance` | 25 | A et B sont alliés |
| `mariage` | 15 | deux époux vivent, dont l'un habite une maison de l'un des pays et est né dans une maison de l'autre |
| `protection` | 15 | B garantit A |
| `vassalite` | 10 | l'hommage lie l'un à l'autre |
| `ami_d_un_proche` | 30 | B est l'allié d'un pays que l'hommage lie à A, son vassal ou son suzerain |
| `meme_ensemble` | 5 | A et B sont du même ensemble (le Saint-Empire) |
| `ennemi_commun` | 20 | A et B combattent un même pays |
| `renom` | 0,15 par point | le Renom de B, de −100 à 100 |
| `autre_foi` | −15 | leurs pays n'ont pas la même religion |
| `autre_obedience` | −10 | chacun reconnaît un pape, et pas le même |
| `excommunie` | −20 | le prince de B est excommunié, et A est catholique |
| `voisin_plus_fort` | −25 × l'écart | B borde A et peut tenir plus d'hommes que lui ; l'écart est la différence sur la somme |
| `terre_disputee` | −15 | A et B tiennent des lieux d'une même cellule |
| `revendication_faite`, `revendication_subie` | −10, −30 | A réclame quelque chose à B, B à A |
| `place_perdue` | −25 | B tient le bourg d'une place prise à A |
| `ami_de_l_ennemi` | −15 | un allié de B combat A |
| `guerre` | −60 | A et B se combattent |

Les autres sont des **souvenirs** (`World.souvenirs` : `de`, `vers`, `regle`, `points`, `debut`, `fin`),
qui s'effacent jour après jour : `points × (fin − tick) / (fin − debut)`. Le même acte répété s'ajoute à
ce qui en reste, jusqu'à sa borne, et repart pour toute sa durée.

| souvenir | points | années | borne | qui s'en souvient |
|---|---|---|---|---|
| `cadeau` | 20 | 5 | 50 | qui le reçoit, dès son départ |
| `appel_honore`, `appel_refuse` | 30, −40 | 20, 10 | 60 | le pays attaqué, de son allié |
| `appel_decline` | −15 | 5 | 30 | l'agresseur, de l'allié resté chez lui |
| `alliance_rompue`, `guerre_abandonnee` | −30 | 10 | 60 | l'allié quitté |
| `guerre_declaree` | −40 | 15 | 80 | le pays attaqué |
| `guerre_voisine` | −10 | 10 | 30 | ses voisins |
| `place_prise`, `terre_cedee` | −20, −15 | 25, 15 | 60, 45 | le pays qui la perd |
| `conquete_voisine` | −6 | 15 | 48 | les pays qui bordent la terre prise ou cédée |
| `conquete_de_droit` | −3 | 15 | 24 | les mêmes, quand le preneur réclamait cette terre par son nom |
| `paix_de_l_empire`, `paix_du_chef` | −10, −30 | 10 | 40, 60 | les autres membres de l'ensemble, et celui qui le mène |
| `terre_vendue` | 8 | 10 | 24 | les deux pays d'un marché de terre conclu |
| `banqueroute` | −25 | 12 | 50 | les pays des places qui avaient prêté |
| `hommage_detourne` | −30 | 10 | 60 | le pays dont un vassal révolté a prêté hommage à un autre |
| `intrigue_decouverte`, `agent_surpris` | −35, −15 | 10, 5 | 70, 30 | le pays chez qui on intriguait, de qui l'a fait |
| `intrigue_denoncee` | −8 | 5 | 24 | les voisins de celui qu'on dénonce |
| `brouille` | −40 | 6 | 60 | deux alliés qu'une intrigue a brouillés, l'un de l'autre |
| `titre_accorde`, `titre_refuse` | 20, −15 | 10, 5 | 40, 30 | le prince qui demandait un titre, de qui l'accordait |
| `titre_envie` | −8 | 10 | 16 | les voisins qu'un nouveau titre dépasse |
| `voix_donnee`, `voix_refusee` | 20, −10 | 10, 5 | 40, 20 | l'empereur élu, de ceux qui l'ont voulu ou en voulaient un autre |

Un voisin ne s'inquiète pas de ce que fait son allié, son suzerain ou son vassal, ni du sort d'un pays
qu'il combat.

**Ce que deux pays se promettent** (`World.alliances` : `a`, `b`, `sorte`, `debut`, `raison`). Une
**alliance** lie les deux : l'un attaqué, l'autre est appelé aux armes. Une **garantie** ne lie que celui
qui la donne. Le suzerain de la table doit la même aide à son vassal. Sept alliances courent en 1400 : la
France et l'Écosse, l'Angleterre et le Portugal, la France et la Castille, la Savoie et la Bourgogne,
Florence et Bologne, la Hongrie et la Valachie, l'Ordre teutonique et la Lituanie.

**Les gestes**, par `recevoir_intention` ; `verifier_diplomatie` dit le refus au dépôt et à l'écran :

| geste | ce qu'il coûte | ce qu'il fait |
|---|---|---|
| `envoyer_un_cadeau` (`maison`, `cible`) | `1,5 × √habitants` du pays qui le reçoit, 100 florins au moins | le souvenir `cadeau` ; un par an et par pays |
| `proposer_alliance` (`maison`, `cible`) | 20 de Sceau, quelle que soit la réponse | une demande (`World.demandes`) |
| `garantir` (`maison`, `cible`) | 15 de Sceau | la garantie, donnée à un pays qui ne peut pas tenir plus d'hommes que soi |
| `rompre_alliance` (`maison`, `cible`) | 10 de Renom | l'alliance ou la garantie finit ; un souvenir, et une trêve d'un an |
| `appeler_aux_armes` (`maison`, `cible`, `guerre`) | rien | une demande à un allié ; un appel par allié et par guerre |
| `se_retirer` (`maison`, `guerre`) | 10 de Renom | un allié quitte la guerre : son alliance finit, une trêve de cinq ans le lie à chaque ennemi |
| `repondre_a_une_demande` (`maison`, `demande`, `accepte`) | | la réponse, acceptée ou refusée |

Les points de Sceau et les florins d'un geste déposé sont gardés jusqu'au tick
(`intentions.sceau_libre`, `intentions.pieces_libres`). Une demande sans réponse après vingt jours,
vingt-cinq pour l'hommage d'un vassal révolté, quatre-vingt-dix pour un marché de terre, vaut un refus ; close,
elle reste un an.

**Une guerre déclarée** (`la_guerre_est_declaree`) :

1. laisse son souvenir au pays attaqué et l'inquiétude à ses voisins ;
2. entre deux membres d'un même ensemble, coûte 15 de Droit à l'agresseur et l'estime des autres membres,
   surtout de celui qui le mène (l'empereur) ;
3. appelle aussitôt les alliés, les garants et le suzerain du pays attaqué, sauf ceux qui ne peuvent pas
   venir : déjà dans cette guerre, liés à l'ennemi par l'hommage, par un même suzerain ou par une trêve, ou
   qu'aucune route n'y mène (la mer ne se passe pas).

L'allié qui accepte entre dans la guerre. Celui qui refuse, ou se tait, perd 10 de Renom et l'alliance.
**L'agresseur** appelle qui il veut de ses alliés : aucun n'a promis d'attaquer, et celui qui reste chez
lui ne perd qu'un peu d'estime. Une demande qui ne tient plus quand la réponse arrive se refuse sans rien
coûter.

**Une promesse finit d'elle-même** (`avancer`) quand la guerre oppose les deux pays, quand l'un prête
hommage à l'autre, quand l'un ne tient plus aucun lieu, ou quand un pays a promis aux deux camps d'une
guerre : il garde la promesse faite au camp attaqué. Tant qu'un appel attend sa réponse, il n'a pas choisi.
On ne s'allie pas à qui combat un pays qu'on a promis de défendre. `World.alliances_finies` garde un an
quand, pourquoi et par qui (`maisons`, `sorte`, `debut`, `fin`, `cause`, `par`).

**Ce que pèse une alliance** pour celui à qui on la propose (`peser_une_alliance`, `{accepte, total,
raisons}`) : il accepte à partir de 0.

| raison | points |
|---|---|
| `engagement` | −25 |
| `opinion` | 0,6 × ce qu'il pense de l'autre |
| `menace_commune` | 25 si un pays menace les deux, ou si l'autre combat une de ses menaces |
| `forces` | 15 × l'écart des hommes que chacun peut tenir |
| `eloignement` | −1,5 par jour de marche au-delà de dix, −45 au plus |
| `alliances` | −15 par allié qu'il a déjà, −8 par allié de l'autre |
| `guerres` | −30 par guerre que l'autre mène contre d'autres ennemis que les siens |
| `ennemi_d_un_proche` | −60 si l'autre combat son suzerain ou un de ses alliés |

**Ce que pèse un appel aux armes** (`peser_un_appel`) :

| raison | points |
|---|---|
| `parole_en_defense`, `parole_en_attaque` | 40 pour défendre, 10 pour attaquer |
| `opinion`, `opinion_de_l_ennemi` | 0,5 et −0,3 × ce qu'il pense de l'un et de l'autre |
| `forces` | 30 × l'écart des hommes des deux camps, lui compris |
| `eloignement` | −1 par jour de marche au-delà de quinze, −60 au plus : jusqu'à l'ennemi pour attaquer, jusqu'au plus proche de l'ami ou de l'ennemi pour défendre |
| `guerres` | −30 par autre guerre où il combat |
| `ami_de_l_ennemi` | −40 si l'ennemi est aussi son allié |
| `sans_pieces` | −20 si son trésor ne paie pas six mois deux cents hommes en plus de ses dépenses |

**Une menace** (`Lecture.menaces`) est un pays plus fort, à moins de 25 jours de marche, qui combat le sien
ou aurait une raison de l'attaquer, hors de ses alliés, de son suzerain et de ses vassaux.

**Ce qui retient l'IA d'attaquer** (`diplomatie_ia.retenues`). Un pays qui a une raison de guerre ne la
déclare que si aucune de ces réponses n'est oui ; l'écran lit la même liste, avec les noms de ceux qui
viendraient :

| retenue | oui quand |
|---|---|
| `alliance`, `treve`, `suzerain` | une promesse, une trêve ou l'hommage lie les deux pays |
| `guerre` | il fait déjà une guerre |
| `distance` | aucune place de l'autre n'est à moins de 25 jours de marche |
| `opinion` | il pense au moins 10 de l'autre |
| `forces` | ses hommes et ceux des alliés qui viendraient ne font pas 1,1 fois ceux de l'autre |
| `defenseurs` | ni 1,1 fois ceux de l'autre et de ceux qui viendraient le défendre |
| `droit` | tous deux sont du même ensemble, et son Droit est sous 50 |
| `paix` | sa dernière guerre est trop récente : `ia.annees_de_paix` (« La guerre »), `annees_de_paix_d_une_proie` au plus contre un pays que nul ne défendrait et deux fois plus faible, multiplié par le caractère de qui gouverne (`ia.annees_de_paix_du_caractere` : l'ambitieux et le vaillant attendent moins, le craintif plus) ; une revendication n'attend pas |

**L'IA** (`diplomatie_ia.decider`) parcourt les pays qui traitent, jamais celui du joueur. Le lendemain
d'une demande, un pays accepte ce qui pèse au moins 0. En guerre, il appelle un allié par jour, s'il
viendrait. Une fois par mois, au jour de sa part, il fait au plus un geste, le premier qui a une raison :
rompre avec un allié dont il pense moins de −25 ; quitter une guerre où l'appel ne pèserait plus que −40 ;
garantir un voisin plus faible que menace le même pays que lui ; proposer une alliance au plus fort de ceux
que tous deux voudraient (trois au plus) ; envoyer un cadeau, avec ce qui dépasse sa réserve, à celui dont
il ne manque que l'estime, pour une alliance ou pour la paix. Il ne propose rien au joueur moins de six
mois après sa dernière demande.

**Niveau 3**, pas simulé : les clauses secrètes, les otages, les ambassades en route (un cadeau fait plaisir
dès son départ), la part de butin d'un allié, l'arbitrage d'un tiers. Les mariages viennent avec la dynastie.

## Les vassaux

`sim/vassalite.py`, `sim/vassalite_ia.py` et `data/vassalite.toml` (niveau 2 : plausible, jamais sourcé). Un
vassal est une maison que le registre attache à un suzerain et qui tient encore un lieu. Une seigneurie de
départ est son propre pays et n'en est pas un ; l'hommage d'un pays à un autre (« La paix ») relève de la
diplomatie. La Savoie en a onze le premier jour.

**Ce qu'il doit.** Un quart de ses pièces (« La monnaie et le trésor »), un dixième de son grain (« Le
prélèvement »), et ses gens parmi ceux dont se tire l'armée du pays (« La guerre »). Le prince choisit ce qu'il
demande, à tous ou à l'un d'eux, une fois l'an :

| niveau | pièces et grain | hommes | humeur |
|---|---|---|---|
| `menages` | × 0,5 | × 0,5 | +15 |
| `coutume` | × 1 | × 1 | 0 |
| `presses` | × 1,5 | × 1,5 | −25 |

**Ce qu'on lui accorde** et qu'il garde, jusqu'à ce qu'on le lui reprenne (le souvenir `privilege_repris`) :

| privilège | ce qu'il change | humeur |
|---|---|---|
| `haute_justice` | pièces et grain × 0,75 | +15 |
| `fief_hereditaire` | ses terres ne se reprennent plus | +20 |
| `exemption_d_ost` | aucun homme | +10 |

Un privilège donné à toute la noblesse et la loi de l'hommage lige multiplient ce que tous doivent
(« Les trois ordres », « Les lois ») ; ce que la noblesse en pense s'ajoute à l'humeur de chacun.

**Son humeur** (`Lecture.humeur`) est la somme, bornée à −100 et 100, de raisons nommées, relues sur le monde :

| raison | points |
|---|---|
| `serment` | +15 |
| `justice` | 0,3 par point de Droit du prince au-dessus de 50, ou en dessous |
| `concorde`, `renom` | 4 par point de Concorde du prince, 0,15 par point de son Renom |
| `regence` | −10 tant que le prince n'a pas seize ans |
| `prince:<trait>` | −10 pour un prince cassant, +10 pour un prince éloquent |
| `caractere:<trait>` | le sien : ambitieux −15, loyal +15, craintif +5, vaillant −5 |
| `force` | −20 × ses habitants sur les siens et ceux des terres propres du prince |
| `eloignement` | −0,15 par jour de route au-delà de quinze, −10 au plus |
| `devoirs`, `privilege` | les tables ci-dessus |
| `lassitude` | −4 par année entière passée pressé, −20 au plus |
| `guerre` | −5 par année entière de la plus vieille guerre du prince, −15 au plus |
| `absorption` | −20 pendant qu'on reprend ses terres |
| `conseil` | +15 tant que son chef siège au conseil du prince |
| `titre` | +5 pour un duc, +10 pour un roi |
| `excommunie` | −10 tant que le prince est excommunié |

S'y ajoutent ses souvenirs, qui s'effacent comme ceux d'un pays : `accord` (+40, le prince lui a cédé),
`bati_chez_lui` (+8 par bâtiment du prince achevé chez lui, 24 au plus), `privilege_repris` (−25),
`vassal_absorbe` (−12, un autre vassal dépouillé), `revolte_matee` (−20), chacun pendant dix ans.

**Au milieu de chaque mois** (`avancer`), l'humeur décide :

- sous −25, il **refuse** : ni pièces, ni grain, ni hommes ; il se calme au-dessus de −15 ;
- à −50, ou après deux ans de refus, il se **révolte**. Son prince ne bâtit plus chez lui et n'y améliore rien.

**Un révolté** cherche un autre maître. Au soixantième jour, puis tous les trente jours, il offre son hommage à un
prince voisin de ses terres, plus fort que lui (`candidats` : les ennemis de son suzerain d'abord, puis ceux dont il
garde un bon souvenir, puis par Renom) ; une promesse, une trêve ou l'hommage qui lie ce prince au suzerain l'écarte. Le voisin a vingt-cinq
jours pour répondre (la demande `hommage`). S'il accepte (`changer_de_suzerain`), le vassal passe à lui avec ses
terres et ses privilèges ; l'ancien suzerain garde pendant vingt ans le droit de le réclamer, une raison de
guerre, et s'en souvient (`hommage_detourne`) ; les voisins s'inquiètent comme d'une conquête. Si nul ne veut de lui
en un an, il rentre chez lui et refuse encore.

**Ce que pèse un hommage** pour celui à qui on l'offre (`peser_un_hommage`) : il accepte à partir de 0. La terre +20,
−0,4 par point de ce qu'il pense de l'ancien suzerain, 50 × l'écart des hommes que chacun peut tenir, +30 s'il
le combat déjà, −20 par autre guerre.

**Le ramener.** `apaiser_un_vassal` lui cède : −5 de Renom, des devoirs ménagés et le souvenir `accord`. Ou bien une
armée du pays plus nombreuse que ses hommes se tient à son siège : au bout de trente jours il se soumet, et ne
refuse plus rien pendant cinq ans. Le laisser partir, c'est ne rien faire.

**Reprendre ses terres** (`absorber_un_vassal`). D'un vassal fidèle (25 d'humeur) et sans fief héréditaire, un à la
fois : un point de Sceau par millier d'habitants, trois au plus par mois. Le prix est fixé le jour où l'on commence ;
y renoncer ne rend rien. Une fois payé, ses lieux, son trésor, son grenier, ce qui était en route vers lui et ses
propres vassaux passent au prince.

**Les gestes**, par `recevoir_intention` ; `gestes_d_etat.verifier` dit le refus au dépôt, à l'écran et à l'IA. Seule
la tête d'un pays les fait :

| geste | ce qu'il fait |
|---|---|
| `regler_les_devoirs` (`maison`, `niveau`) | ce qu'on demande à tous |
| `regler_un_vassal` (`maison`, `vassal`, `niveau`) | à celui-ci seul ; `comme_les_autres` le ramène à la règle |
| `accorder_un_privilege` (`maison`, `vassal`, `privilege`, `accorde`) | l'accorder ou le reprendre |
| `absorber_un_vassal` (`maison`, `vassal`, `commence`) | commencer, ou renoncer |
| `apaiser_un_vassal` (`maison`, `vassal`) | céder à qui refuse ou se révolte |

La réponse à un hommage est `repondre_a_une_demande`. `World.vassalite` ne garde que ce qu'un geste a réglé et ce
qui a commencé ; `to_dict()` le porte dès qu'il y a quelque chose à garder. La maison du joueur, vassale d'un autre,
ne refuse ni ne se révolte d'elle-même.

**L'IA** fait au plus un geste par mois, au jour de sa part, le premier qui a une raison : céder à un révolté qui
tient au moins un cinquantième de ses gens ; ménager un vassal sous −10, puis lui laisser un privilège ; presser le
plus peuplé des fidèles quand une guerre vide son trésor ; revenir à la coutume ; reprendre les terres du plus petit,
en paix, avec soixante de Sceau, une fois en huit ans. **Un prince cassant** presse aussi en paix, ne ménage
personne et ne cède pas : il lève des hommes et les envoie au siège du révolté (« L'IA et la guerre »).

**Mesuré** (huit ans avec l'IA, graine 0) : de 0 à 16 refus par an en Europe. Les révoltes commencent la troisième
année : une par an, puis dix la sixième et la septième, deux la huitième. Des 1 877 vassaux, sept sont alors sous −25,
presque tous pressés par un prince cassant ; l'humeur va de −57 à 85, médiane 23. L'écart des pièces reste nul.

**Niveau 3**, pas simulé : le siège en règle d'un château de vassal, les ligues de vassaux, l'arrière-vassal qui se
plaint au roi, la succession contestée d'un fief.

## Les trois ordres

`sim/ordres.py`, `sim/ordres_ia.py` et `data/ordres.toml` (niveau 2 : plausible, jamais sourcé). La noblesse, les villes
et le clergé d'un pays ne sont pas des jauges de plus : ce qu'ils pensent de leur prince se relit sur ce que le monde a
déjà. `World.ordres` ne garde que les privilèges accordés, ce dont chaque ordre se souvient et l'état jugé au milieu du
mois ; `to_dict()` le porte dès qu'il y en a.

| ordre | qui | ce qu'il tient du pays (`poids`) | où il agit |
|---|---|---|---|
| `noblesse` | ses vassaux directs | la part des habitants qui vivent chez eux | `fiefs` |
| `villes` | les bourgs du pays | la part de l'argent des bourses qui s'y trouve | `bourgs` |
| `clerge` | partout où il y a des gens | un cinquième | `royaume` |

**La loyauté** (`Lecture.loyaute`), de −100 à 100, est une somme de raisons nommées :

- **la noblesse** : l'humeur de ses vassaux (« Les vassaux »), raison par raison, chacun comptant pour ses habitants ;
- **les villes** : l'impôt (de +20 à −30) et les péages (de +10 à −20) d'après leur niveau, chaque foire (+5, 15 au plus),
  chaque marché, halle ou draperie (+3, 12 au plus), 4 par point de Concorde, −25 × la part de leurs gens que la famine a
  touchés dans l'année, une monnaie affaiblie (−15), une banqueroute (−20), −5 par année de la plus vieille guerre (−15 au
  plus), un prince éloquent (+5) ou cassant (−5) ;
- **le clergé** : l'impôt (de +5 à −20), 0,3 par point de Droit au-dessus de 50 ou en dessous, chaque hôtel-Dieu et chaque
  hospice (+4, 16 au plus), une guerre contre l'Église (−40), un prince lettré (+10) ou brouillon (−5), un pays sans pape (−15), un
  prince excommunié (−30) ;
- **les trois** : les privilèges, les lois, le caractère de chaque conseiller du prince (« Le conseil »), et ce que chacun a
  retenu d'un geste, qui s'efface avec les années.

**Ce qu'il en fait.** Au milieu de chaque mois (`juger`), l'état de chaque ordre pose ses modificateurs sous la source
`ordre:<ordre>:<maison>` et déplace une jauge chaque mois ; entre −25 et 25, il est tranquille et ne change rien.

| ordre | fidèle, dès 25 | mécontent, dès −25 | en colère, dès −50 |
|---|---|---|---|
| noblesse | levée +20 % | levée −20 % | levée −40 %, Concorde −0,04 |
| villes | ventes +10 %, impôt +5 % | ventes −10 %, impôt −15 % | ventes −20 %, impôt −35 %, Concorde −0,04 |
| clergé | morts ordinaires −2 %, Droit +0,15 | Droit −0,15 | Droit −0,35, Concorde −0,04 |

**S'opposer** (`qui_s_oppose`). Un ordre mécontent qui tient au moins un cinquième du pays empêche une loi qui lui déplaît.

**Les privilèges** se donnent à tout un ordre, un par an, accordé ou repris (`accorder_a_un_ordre` : `maison`,
`privilege`, `accorde`). Un privilège se garde cinq ans ; le reprendre laisse −25 points, qui s'effacent en dix ans.

| privilège | ce qu'en pensent les ordres | ce qu'il change |
|---|---|---|
| `exemption_de_taille` | noblesse +12, villes −5 | les pièces et le grain des vassaux × 0,75 |
| `guerre_privee` | noblesse +12, villes −10 | les hommes des vassaux × 1,10 ; Droit −0,25 et Concorde −0,02 par mois |
| `assemblee` | noblesse +10 | le prix des lois × 1,25 |
| `franchises` | villes +20, noblesse −5 | aux bourgs, impôt −15 %, départs −10 % |
| `marches_francs` | villes +10 | aux bourgs, ventes +10 %, impôt −10 % |
| `milice` | villes +10 | aux bourgs, siège +15 %, levée −50 % |
| `juge_des_clercs` | clergé +15 | Droit −0,15 par mois |
| `dime_levee` | clergé +15, villes −5 | départs +8 % |
| `exempt_d_impot` | clergé +15, villes −5 | impôt −6 % |

**L'IA** (`ordres_ia.decider`) fait au plus un geste par mois, au jour de sa part : un privilège à l'ordre le moins loyal,
dès −15 ; sinon la prochaine loi. **Un prince cassant** n'accorde rien et reprend le privilège d'un ordre qui l'aime
(30) ; il choisit la loi qui sert son pouvoir, la première des données, les autres celle qui fâche le moins. Aucun ne donne
une loi que son pays ne supporterait pas (`ordres_ia._se_supporte`) : celle qui rendrait un ordre mécontent, ou après
laquelle un dixième des gens de ses vassaux aurait un seigneur sous −25, qui garde ses devoirs. Il attend, et ne met rien de
côté pour elle.

**Mesuré** (huit ans avec l'IA, graine 0, sans joueur) : de la première à la huitième année, la loyauté médiane passe de 17
à 20 pour la noblesse, de 5 à 30 pour les villes, de 6 à 18 pour le clergé. La huitième, 30 noblesses sur 75, 60 villes sur
90 et 29 clergés sur 97 sont fidèles ; onze privilèges tiennent, jamais plus d'une noblesse n'est mécontente, aucun ordre
n'est en colère.
Une Savoie menée durement (impôt et péages écrasants, vassaux pressés) a ses villes en colère et sa noblesse mécontente
avant la fin de la première année.

**Niveau 3**, pas simulé : les états réunis en assemblée, les évêques un à un, une ville qui se donne à un autre prince.

## Les lois

`sim/lois.py` et `data/lois.toml` (niveau 2 : plausible, jamais sourcé). Quinze lois, cinq par domaine, chacune payée par
sa réserve : la Plume pour l'administration, le Sceau pour la cour et la justice, l'Épée pour les armes. Une loi ne se
reprend pas. `World.lois` garde le jour de chacune ; `to_dict()` le porte dès qu'il y en a une.

| domaine | loi | prix | après | exclut | ce qu'elle change |
|---|---|---|---|---|---|
| Plume | `comptes` | 80 | | | impôt +5 % |
| | `chatelains` | 140 | `comptes` | `villes_franches` | impôt +10 %, levée +5 % |
| | `villes_franches` | 140 | `comptes` | `chatelains` | aux bourgs, ventes +15 %, départs −20 %, impôt −5 % |
| | `mesures` | 180 | `comptes` | | commerce +10 %, ventes des bourgs +5 % |
| | `feux` | 240 | `mesures` | | impôt +15 % |
| Sceau | `juges` | 40 | | | Droit +0,15 par mois |
| | `statuts` | 80 | `juges` | `coutumes` | Droit +0,20 et Concorde +0,02 par mois |
| | `coutumes` | 80 | `juges` | `statuts` | départs −8 % |
| | `chancellerie` | 100 | `juges` | | un demi-point de Sceau par mois |
| | `hommage_lige` | 130 | `chancellerie` | | ce que doivent les vassaux × 1,15 |
| Épée | `montres` | 80 | | | levée +5 % |
| | `milices` | 140 | `montres` | `compagnies` | levée +15 %, siège +10 % |
| | `compagnies` | 140 | `montres` | `milices` | métier +2 au combat, solde × 1,20, levée −10 % |
| | `places` | 180 | `montres` | | siège +20 %, coût des chantiers −10 % |
| | `arriere_ban` | 240 | `places` | | levée +15 %, départs +5 % |

**Ce que les ordres en pensent** (`loyaute`) pèse tout son poids le premier jour et plus rien quinze ans après.

**La donner** (`donner_une_loi` : `maison`, `loi`) : une par jour. Le dépôt refuse, dans cet ordre, une loi déjà donnée,
celle dont on a choisi le contraire, celle qui en demande une autre, celle à laquelle un ordre s'oppose, et des points
insuffisants. Son prix se fixe au dépôt. Ses taux se posent sous la source `loi:<loi>:<maison>`, pour toujours.

**L'IA** met de côté pour sa prochaine loi (`ordres_ia.a_garder`) : d'autant plus que la dernière du même domaine est
loin, tout son prix au bout de cinq ans. Ce qu'elle dépense dans ses provinces vient après.

**Mesuré** (les mêmes huit ans) : quatre pays ont donné une loi au bout d'un an ; au bout de huit, 87 sur 97, la moitié
sept ou plus, dix au plus.

## Les requêtes

`sim/requetes.py`, `sim/requetes_ia.py` et `data/requetes.toml` (niveau 2 : plausible, jamais sourcé). Ce que les gens d'un
pays viennent demander à leur prince. `World.requetes` garde celle qui attend dans chaque pays, une au plus, et le jour où
chacune y a été vue.

**S'ouvrir** (`ouvrir`), au milieu du mois. Un pays reçoit sa première au plus tôt entre le soixante-dixième et le cent
quarantième jour, puis une au plus tous les soixante-quinze jours : quatre par an. Une urgence passe devant ; sinon vient celle
qu'il a le moins vue, et rien ne se tire au sort. Le pays qui a déjà autre chose à trancher attend le mois suivant
(`deja_occupes`) : une famine, la demande d'un autre pays, un vassal révolté depuis moins de soixante jours, un agent pris chez
lui, une affaire de sa cour. En guerre, seules viennent les urgences. Une requête `catholique` ne vient qu'aux pays de la chrétienté latine. Chacune
naît d'un état du monde :

| cause | requêtes |
|---|---|
| un vassal qui n'a pas ce droit, ni trop fidèle ni trop fâché | la haute justice, un fief de père en fils |
| deux vassaux voisins | une lisière disputée, une chasse qui tourne mal |
| un ordre mécontent (urgente) | la ligue des seigneurs, les villes ne paient plus, la menace d'interdit |
| un ordre mécontent, sans urgence | un bailli trop avide |
| un ordre fidèle | le don des villes, prendre la croix, les os d'un saint |
| une guerre qui dure (urgente) | un capitaine et ses lances |
| la paix, et un trésor en avance | un tournoi attendu, un maître d'œuvre, un chroniqueur, une horloge au beffroi |
| un bourg que le prince tient lui-même | une charte de franchises, le moulin du prince, le ban du vin |
| un bourg où passent des marchands | des marchands détroussés, une tour sur la route ; le pont emporté, à la saison des crues |
| une foire, un marché, une halle ou une draperie | drapiers contre marchands, de faux poids |
| une grande ville | une table de change, un prêcheur, un maître et ses écoliers, un médecin de passage, qui marche devant |
| un bourg | le clerc meurtrier, un toit pour les lépreux |
| un bourg, à la saison | les loups, le bois du prince |
| une terre affamée ou trop imposée | des familles qui s'en vont |
| un chantier du prince | les maçons posent leurs outils |
| un pays voisin, ni ami ni ennemi | une querelle de frontière, des envoyés sur vos routes, des familles d'en face |
| un pape que le pays suit | le collecteur du pape ; deux abbés pour une abbaye, si un voisin suit l'autre |
| l'Empire, pour qui en est sans porter la couronne | l'empereur va à Rome |

**Répondre** (`repondre_a_une_requete` : `maison`, `choix`). Deux à quatre réponses, quarante jours. Sans réponse, celle par
défaut vaut : elle ne prend ni pièce ni point. Une affaire dont les gens ne sont plus là se ferme sans rien changer.

**Une réponse ne crée rien.** Ses florins se comptent en mois de recettes ordinaires, fixés à l'ouverture ; ils vont d'un
trésor à une bourse ou à un autre trésor, ou l'inverse, et qui paie le prince ne donne jamais plus du quart de ce qu'il a.
Le reste passe par ce que d'autres gestes font déjà : des points, une jauge, ce qu'un ordre retient pendant huit ans, une
faveur ou un refus pour un vassal ou un voisin, un privilège de vassal, un modificateur daté sous la source
`requete:<requête>:<maison>`.

**L'IA** (`requetes_ia.decider`), au jour de sa part, pèse chaque réponse que le dépôt accepterait (`data/requetes.toml`,
section `ia`) : les pièces en mois de recettes, d'autant plus chères que son trésor est maigre ; les points et les jauges ;
l'estime d'un ordre pour ce qu'il tient du pays ; un vassal ou un voisin pour ce qu'il a de gens ; un taux pour ceux qu'il
touche et le temps qu'il dure. Le caractère du chef y ajoute son penchant.

**Mesuré** (900 jours avec l'IA, graine 0) : 820 requêtes dans 102 pays, de 38 sortes sur 41, toutes répondues par l'IA ; neuf en
Savoie, une tous les trois mois ; aucune pièce créée ni perdue. La ligue, les villes fermées et l'interdit ne viennent qu'à un
prince dur : l'IA n'en a pas vu en vingt ans, la Savoie menée durement voit ses villes se fermer au 76e jour et la ligue au 256e.
Une Savoie qui ne répond à rien reçoit de 4,6 à 4,8 fenêtres par an, toutes causes comprises (douze ans, graines 0 et 1).

## Les intrigues

`sim/intrigue.py`, `sim/intrigue_ia.py` et `data/intrigue.toml` (niveau 2 : plausible, jamais sourcé). Ce qu'un pays mène en
secret à la cour d'un autre. Une intrigue est à un pays ; ce qui se trame dans une famille, entre personnes, n'en est pas une.

`World.intrigues` garde l'affaire que chaque pays mène (`affaires`, une au plus), les hommes qu'il a dans d'autres cours
(`hommes`), les découvertes (`decouvertes`), le jour de la dernière affaire de chacun (`dernieres`) et ce qui a fini depuis cinq
ans (`faits`). `to_dict()` le porte dès qu'il y a quelque chose. Seuls s'y mêlent les pays qui traitent (« L'opinion et les
alliances ») ; on n'intrigue pas contre un pays auquel l'hommage lie, mais on le peut contre un allié.

| intrigue | objet | jours | Sceau | florins par mois | risque par mois | ce qu'elle donne |
|---|---|---|---|---|---|---|
| `homme` | la cour | 180 | 10 | 2 % | 1 % | un homme à demeure |
| `droit` | une terre de la cible que le pays touche ou partage | 720 | 30 | 3 % | 1,5 % | une revendication sur cette terre |
| `brouille` | un allié de la cible | 360 | 25 | 3 % | 3 % | le souvenir `brouille`, de l'un envers l'autre et retour |
| `mecontent` | un vassal de la cible, pas encore révolté | 360 | 25 | 6 % | 2,5 % | les souvenirs `appui_etranger` envers son suzerain et `faveur` envers le pays |
| `pretendant` | un majeur du sang : ni un fils ni un petit-fils du chef, ni un loyal | 540 | 35 | 5 % | 3 % | il conteste la succession (« La famille ») |

Les trois dernières demandent un homme à cette cour. Les florins sont une part de ce que rapporte un mois ordinaire
(`gages.recettes_du_mois`).

**Le devis** (`devis`) se fixe au jour où elle commence, et l'écran le montre avant. Le meilleur en diplomatie de qui gouverne et
de son chancelier la mène ; le même, en face, garde sa cour ; une cour dont on ne connaît personne vaut 5.

```
mois   = jours / 30 × (1 − 0,05 × (meneur − 5)) × 0,75 si un homme est à cette cour, un au moins
risque = risque du mois × borné(1 + 0,12 × (garde − meneur) ; 0,25 ; 2) × 0,75 si un homme est à cette cour
risque en tout = 1 − (1 − risque)^mois
```

**Chaque mois**, à la date où elle a commencé (`avancer`) :

1. son objet n'est plus là (la terre a changé de main, l'alliance a fini, l'homme est mort) : elle se ferme sans effet ;
2. elle paie ses gens (« La monnaie et le trésor ») ; un mois que le trésor ne porte pas est à refaire, et la fin recule d'autant ;
3. un tirage de `graine_de_la_famille` dit si on la découvre ;
4. au dernier mois, elle aboutit.

**Un homme à demeure** (trois au plus) coûte 1 % d'un mois de recettes et risque 0,4 % par mois, selon les mêmes talents. Il
raccourcit et couvre les autres intrigues menées là ; l'écran montre ce qu'il voit de cette cour. Impayé, il s'en va.

**Un droit** est une revendication de source `intrigue`, écrite sous `droits_gagnes`. Elle suit sa terre : au premier jour du
mois, elle vise qui la tient ; elle s'éteint quand la terre est au pays qui la porte, ou au bout de vingt-cinq ans. Prendre une
terre qu'on réclamait par son nom inquiète deux fois moins ses voisins (`conquete_de_droit`).

**Un vassal soutenu** offre d'abord son hommage à qui l'a aidé, s'il se révolte (« Les vassaux »). **Un prétendant poussé** porte
`appui` dans `Famille.contestations` : éconduit, c'est chez ce pays qu'il part demander des armes.

**Découverte**, elle finit sans effet. Un homme surpris ne laisse qu'un souvenir (`agent_surpris`). Pour les autres, l'homme en
place est perdu, l'auteur perd 8 de Renom, sa victime garde le souvenir `intrigue_decouverte` et reçoit une **offense**, une raison
de guerre de cinq ans qui ne réclame aucune terre et ne compte pas parmi les revendications. Elle a quarante jours pour dire ce
qu'elle en fait :

| réponse | ce qu'elle change | quand elle se refuse |
|---|---|---|
| `denoncer` (sans réponse) | encore 10 de Renom en moins pour l'auteur, et le souvenir `intrigue_denoncee` chez ses voisins | |
| `reparation` | trois mois de recettes de l'auteur, un quart de son trésor au plus, vont au trésor de la victime ; l'offense s'efface | en guerre avec lui ; ou si la victime et ses alliés tiennent moins de sept hommes pour dix des siens ; ou s'il n'a rien |
| `retourner` | 10 de Sceau ; l'agent sert la victime à la cour de son maître pendant cinq ans, sans rien coûter ; l'offense s'efface | un homme y est déjà |

**Les gestes** (`sim/gestes_d_intrigue.py`), par `recevoir_intention` : `mener_une_intrigue` (`maison`, `sorte`, `cible`, `sujet` : un
`cell_id` pour un droit, sinon une maison ou une personne, `null` pour un homme), `cesser_une_intrigue` (`maison`),
`rappeler_un_homme` (`maison`, `cible`), `repondre_a_une_intrigue` (`maison`, `coupable`, `reponse`). Le dépôt demande le Sceau et
trois mois de florins d'avance.

**L'IA** (`intrigue_ia.decider`) y pense un mois par an, et laisse passer quatre ans entre deux intrigues, trois pour un cassant,
deux pour un ambitieux ; un loyal ou un craintif n'en mène pas. Elle prend la première qui lui servirait : un droit sur la proie que
seul ce droit manque à attaquer ; puis, là où elle a un homme, la brouille qui romprait une alliance, le vassal que son appui ferait
se dérober, l'homme du sang ; sinon un homme chez qui la menace ou qu'elle n'aime pas. Elle ne vise ni un allié ni un pays dont elle
pense du bien, garde 20 de Sceau et six mois de dépenses, et n'en commence pas qui serait découverte plus d'une fois sur deux. Un seul
pays à la fois vise le joueur, et aucun pendant deux ans après une découverte. Victime, elle répond le lendemain : une réparation si
on la craint, l'agent retourné par un ambitieux ou un éloquent, sinon elle dénonce ; elle ne demande jamais de pièces au joueur.

**Mesuré** (vingt ans avec l'IA, graine 0, sous un joueur qui ne fait rien) : 192 intrigues dans toute l'Europe, une dizaine par
an ; aucune la première année, faute de Sceau. 89 placent un homme, 64 soutiennent un vassal, 26 visent un droit, 9 un prétendant,
4 une brouille. 159 aboutissent. 55 sont découvertes, dont 37 hommes parfois en place depuis des années : quatorze réparations, trois
dénonciations, un agent retourné. Douze guerres sont nées d'un droit forgé (Castille et Portugal, Serbie et Raguse, l'empereur et ses
voisins). Aucun geste refusé.

**Niveau 3**, pas simulé : ce que l'homme écrit mot à mot, l'assassinat, le vol de lettres, l'agent double qui trompe son
nouveau maître.

## L'Empire et l'Église

`sim/empire.py`, `sim/papes.py`, `sim/empire_ia.py` et `data/empire.toml` (niveau 2 : plausible, jamais sourcé). Qui porte quel
titre, qui élit l'empereur et qui suit quel pape en 1400 est dans `data/chretiente-1400.json`, avec ses sources (niveau 1). Un
monde construit à la main n'a ni titres ni papes : rien n'y est lu ni écrit.

`World.empire` garde les titres (`titres`), le pays, la personne et le jour de l'empereur élu (`empereur`, `personne`, `depuis`), le
trône à prendre (`election`), le prince déposé (`depose`), la dernière demande de chacun (`demandes`) et les faits de cinq ans
(`faits`). `World.eglise` garde le pape de chaque pays catholique (`obediences`, `neutre` quand il n'en reconnaît aucun), celui qu'il
a quitté (`quittes`), le jour de son dernier changement (`changements`), les excommunications (`excommunies`), les pénitences
(`absous`), le concile qui siège (`concile`), les conciles qui ont élu un pape (`elus`) et ses faits. `to_dict()` les porte sous
`empire` et `eglise`.

### Les titres

Un titre a un degré : 0 pour un seigneur ; 1 pour un comte, un marquis, un prince ; 2 pour un duc ; 3 pour un roi, un sultan, un
empereur. Au degré 2, il donne 0,15 de Renom par mois ; au degré 3, 0,3. Les vassaux d'un duc ou d'un roi l'en estiment mieux (« Les
vassaux »). Une ville et un prélat n'en portent pas.

**Demander un titre** (`demander_un_titre`) : celui d'un duc, puis celui d'un roi.

| titre | Renom | Droit | habitants | provinces | ce qu'il coûte | ce qu'il donne le jour même |
|---|---|---|---|---|---|---|
| `duc` | 25 | 55 | 340 000 | 3 | 40 de Sceau, douze mois ordinaires de recettes | +15 de Renom, +5 de Droit |
| `roi` | 50 | 65 | 900 000 | 9 | 80 de Sceau, vingt-quatre mois | +25 de Renom, +10 de Droit |

**Qui l'accorde** (`qui_l_accorde`) : l'empereur, à un pays du Saint-Empire ; son suzerain, au vassal d'un roi, s'il est plus haut que
ce titre ; à tout autre pays catholique, le pape qu'il reconnaît. Un trône vide, un pays sans pape ou un prince excommunié n'ont
personne à qui le demander. Une demande par an.

- **Un prince** la pèse comme une autre (« L'opinion et les alliances », `World.demandes`, sorte `titre`, quarante jours) : −40 pour
  un duc, −70 pour un roi, puis son opinion, 0,25 par point de Renom, +15 pour les florins, −10 s'il est voisin, −40 si le demandeur est
  en guerre avec lui ou un de ses alliés. Il dit oui à 0 ou plus. Les florins vont alors d'un trésor à l'autre, sur la ligne
  `honneurs` ; sinon rien n'est payé que le Sceau, et le souvenir `titre_refuse` reste.
- **Un pape** élève le jour même celui dont le clergé pense au moins 25 ; les florins vont à la bourse de la ville où il siège.

Les voisins que le nouveau titre dépasse, s'ils ne sont pas des proches, l'envient (`titre_envie`). Un pays garde sur la carte son nom
de 1400 : le titre s'écrit avec celui du prince.

### L'élection de l'empereur

Le trône se vide quand l'empereur meurt ou n'est plus chef chez lui, le jour même : `suivre_les_princes` le lit hors du tick, juste
après la vie des familles, comme la fin d'une excommunication. Il se vide aussi quand son pays n'a plus de terre, ce que le tick
regarde une fois par mois. En 1400, trois jours viennent de l'histoire,
et rien de plus : les électeurs du Rhin convoquent Venceslas fin mai, le déposent le 20 août et votent le lendemain. Ensuite ils
votent après 90 jours de vacance.

**Se présenter** (`se_presenter`, 15 de Sceau) demande d'être duc ou roi, catholique, homme fait, et ni excommunié ni l'empereur
déposé. **Soutenir** un candidat (`soutenir_un_candidat`, 10 de Sceau) est ouvert à tout pays de l'Empire.

**Un électeur** donne sa voix au candidat qu'il a dit soutenir, sinon à celui qui pèse le plus pour lui, s'il pèse plus que rien
(`peser_un_candidat`) : 60 pour lui-même, son opinion, 0,25 par point de Renom, 4 par point de diplomatie au-dessus de 5, +10 à qui
porte une couronne, −40 à qui n'est pas de l'Empire, jusqu'à −20 à qui est bien plus fort que lui, et 3 par prince de l'Empire qui
le soutient, 15 au plus. Le joueur électeur ne vote que pour celui qu'il a choisi.

**Le vote.** Il faut la majorité des électeurs qui tiennent encore une terre. Sans elle, le trône reste vide, le dernier des candidats
se retire s'ils étaient plusieurs, et les électeurs se retrouvent 90 jours plus tard. L'élu reçoit chaque mois 0,4 de Renom et 2 de
Sceau, accorde les titres de l'Empire et tient sa paix ; il se souvient de qui l'a voulu (`voix_donnee`) et de qui en voulait un
autre (`voix_refusee`).

### Les papes et l'excommunication

Deux pays qui suivent deux papes s'en estiment moins (`autre_obedience`). **Changer de pape** (`reconnaitre_un_pape`) coûte 20 de
Sceau, une fois en trois ans, et 15 points de loyauté du clergé pendant cinq ans ; un pays qui tient le siège de son pape ne le quitte
pas. Un pays peut n'en reconnaître aucun : il garde les taxes que le sien levait (`impot` +5 % dans tout le royaume, source
`eglise:<maison>`), et son clergé lui en veut tant que cela dure (`sans_pape`, −15).

**Un pape excommunie** un prince de son obédience qui attaque l'Église ou un prince-évêque qui le reconnaît aussi, ou qui laisse son
clergé en colère 180 jours. Tous les pays catholiques l'en estiment moins (`excommunie`), son clergé et ses vassaux aussi ; ceux qui
suivent ce pape ont une raison de lui faire la guerre ; nul ne l'élève ni ne vote pour lui. L'excommunication s'éteint à la mort du
prince, s'il change de pape, ou par une **pénitence** (`faire_penitence`) : trois mois ordinaires de recettes à la ville du pape, −10
de Renom, et +20 de loyauté du clergé pendant cinq ans ; elle se refuse tant qu'il fait la guerre à l'Église.

### Les conciles

Celui de Pise s'ouvre le 25 mars 1409 et vote le 26 juin ; celui de Constance s'ouvre le 16 novembre 1414 et vote le 11 novembre 1417.
Ces jours sont ceux de l'histoire ; l'issue est au monde, et un concile ne s'ouvre que si le Schisme dure encore.

Chaque pays catholique a 90 jours pour dire s'il le suit (`repondre_au_concile`) ; se taire vaut non. Au jour du vote, le concile élit
un pape si ceux qui le suivent ont 40 % des habitants des pays catholiques, et eux seuls le reconnaissent, avec un clergé content
(+10 pendant cinq ans). Sinon il se sépare sans rien changer. Un pays de l'IA pèse la lassitude du Schisme (+10), un pays sans pape
(+25), le siège de son pape sur ses terres (−100), l'empereur et ses alliés qui le suivent, le caractère de son prince et sa conscience,
tirée entre −20 et 20 par `graine_de_la_famille`.

### Ce que fait l'IA

`empire_ia.decider`, le jour de sa part, un geste au plus, le premier qui lui sert : répondre au concile, une fois passé un mois ;
faire pénitence, ou changer de pape si son prince est cassant ; demander le titre qu'on lui accorderait ; se présenter à l'Empire quand
deux électeurs au moins voteraient pour lui ; soutenir le candidat dont il pense du bien, dans les 45 derniers jours ; passer au pape
de ses alliés, de ses voisins et de ceux qui le menacent quand il y gagne 60 points d'opinion ; sans pape, revenir à celui qu'il a
quitté quand son clergé lui en veut. Il garde son Sceau pour l'Empire ou le titre à sa portée (`a_garder`), et ses autres dépenses de
Sceau l'attendent.

**Mesuré** (vingt ans avec l'IA partout, graine 0) : aucun des 17 250 gestes de l'IA n'est refusé, et l'argent du monde tombe juste
chaque année.

- **Le trône.** Venceslas est déposé le 20 août 1400 et le comte palatin élu le lendemain, par cinq voix sur sept. Il meurt en
  octobre 1411 : un Wittelsbach de Hollande lui succède trois mois plus tard, puis un autre comte palatin en avril 1418.
- **Les papes.** La France revient à Avignon en août 1401, la Castille en mai 1403, la Bourgogne en janvier 1405. En 1409, 65 pays
  suivent le pape élu à Pise ; en 1417, 56 celui de Constance.
- **L'excommunication** frappe trois princes, chacun pour avoir attaqué un prince-évêque. Deux sont attaqués à leur tour pour cette
  raison ; les trois font pénitence, de deux à dix-sept mois après.
- **Les titres.** L'IA n'en demande aucun : nul prince n'a réuni les quatre conditions. Une Savoie menée par un script appliqué, qui
  ne fait que ce que les pages offrent, achète Genève au début de 1401 en empruntant et devient un duché au printemps 1404 (en avril
  ou en juin, graines 1 et 0).
- **Seul ou allié.** La même Savoie qui ne fait rien garde la paix dix ans au moins avec l'alliance de Bourgogne ; si elle la rompt au
  premier jour, la France l'attaque avant la fin de 1403 (graines 0 et 1).

**Niveau 3**, pas simulé : le couronnement, les diètes, les bulles, les légats, les évêchés que se disputent un prince et son pape, et
le détail des sessions d'un concile.

## La bataille

`sim/bataille.py`, `sim/champ.py` (le terrain), `sim/capitaine.py` (les ordres de
l'IA) et `data/bataille.toml`. Des modules purs : ils reçoivent deux camps, un
champ, une graine et les règles, et ne lisent ni n'écrivent le monde. Les armées
du monde s'y engagent et les pertes en reviennent par `sim/rencontres.py`
(« La rencontre »).

**Niveau 2** (plausible, jamais sourcé) : toutes les valeurs de
`data/bataille.toml`. Le fichier les donne ; ce qui suit dit ce qu'elles règlent.
`lire_regles` refuse une section ou un champ inconnu ou absent, une valeur hors
de ses bornes, une liste qui n'a pas une valeur par arme, plus de tireurs et de
cavaliers que d'hommes, et une durée qui n'est pas un multiple du pas.

**Même résultat partout.** Le moteur n'emploie que les quatre opérations et
`math.sqrt`, son hasard est un `random.Random` propre à la bataille, lu dans
l'ordre des troupes, et aucun parcours ne suit un `set`. Chaque pas se calcule
sur l'état de son début puis s'applique d'un coup : aucun camp n'agit le
premier.

### Le champ

`champ_du_lieu(fiche_de_carte, cell_id, rang, jour)` : 2 000 m d'ouest en est,
1 200 m du sud au nord, (0, 0) au centre. Le relief, les bois et le ruisseau
sont tirés de la graine `champ:{cell_id}:{rang}` : le même lieu les garde ; la
saison et le sol (sec, boue, neige) suivent le jour. Le relief de la cellule
règle le nombre et la hauteur des collines et le nombre des bois, sa pluie et sa
crue le ruisseau et la boue, sa latitude la neige, sa part cultivée ôte un bois.
L'altitude est la somme des `hauteur / (1 + (d / rayon)²)`. Le moteur lit une
grille fine de 50 m (bois, eau, altitude) ; le document sert l'altitude tous les
100 m.

### Les troupes

`repartir_les_armes` partage les hommes de chaque lieu d'origine entre piétons,
tireurs et cavaliers d'après le relief de sa cellule (`sim.lieux.partager` :
comptes entiers, somme exacte). Chaque armée se découpe par arme en troupes
d'environ 120 piétons, 80 tireurs ou 50 cavaliers, au plus 32 par camp (au-delà
elles grossissent). L'assaillant (camp 0) se déploie au sud, le défenseur au
nord, à 400 m : piétons au centre sur 7 rangs, un sur quatre en seconde ligne,
tireurs 30 m devant sur 3 rangs, cavaliers aux ailes sur 2 rangs ; une ligne
trop large pour le champ s'approfondit. Le courage d'une troupe est celui de son
arme × la valeur du chef × la faim de l'armée × un tirage de ±20 % par troupe et
± 20 % pour tout le camp, son humeur ce jour-là. À tout pas,
`hommes + morts + blesses + fuyards == hommes_au_depart`.

### Le pas (5 s)

1. **Les ordres** du pas ; toutes les 30 s, ceux des capitaines.
2. **Le contact** : deux rectangles orientés à 2 m près ; chacun note de quel
   côté il est pris (front, flanc, dos) et sur quelle longueur.
3. **La mêlée** : hommes qui frappent = longueur / espacement × rangs (piques
   2). Pertes = hommes × coups (table 3 × 3) × (1 − 0,5 × fatigue) × côté de
   celui qui reçoit (1, 2 ou 3) × pente (± 25 % au plus) × durée ; une troupe
   prise de flanc ou de dos ne rend que 0,35.
4. **La poussée**, de front à front : rangs (12 au plus) × masse × vigueur ; la
   plus faible, au-delà de 12 % d'écart, recule et prend peur, l'autre suit.
5. **La charge** : au premier contact, des cavaliers qui ont 60 m d'élan font un
   choc. Sur des piétons arrêtés et pris de front, ce sont eux qui tombent (0,3
   par cavalier au contact) et rompent. Sinon la troupe chargée perd 0,35 homme
   par cavalier, × 1,6 de flanc et × 2 de dos (tout le premier rang enveloppe
   alors), et prend grand peur. Les bois, l'eau et la boue cassent l'élan. Une
   charge à pied donne 25 % de coups en plus pendant 15 s.
6. **Le tir** : un tireur arrêté, hors du contact, face à sa cible à moins de
   200 m ; 0,09 trait par homme et par seconde, 24 traits. Précision de 0,014 à
   bout portant à 0,004 à portée, × pavois (0,55 sur des tireurs arrêtés pris
   de front), bois (0,45), hauteur (± 30 %), amis sur la ligne (0,6) et taille
   de la cible. Sans cible ordonnée, il vise la plus proche.
7. **Les touchés** : l'espérance × un tirage de 0,5 à 1,5 par troupe, les
   fractions gardées ; 30 % de morts (55 % chez des fuyards rattrapés), le
   reste blessés.
8. **La peur** monte avec la part des hommes perdus (un homme tombé sous les
   traits pèse le quart), le flanc et le dos pris, le recul, la mêlée qui dure
   et la déroute des amis proches ; la fatigue l'amplifie, le courage la divise ;
   loin de l'ennemi elle retombe. À 1, la **déroute** : la troupe fuit vers son
   bord, ne frappe plus, perd des fuyards chaque seconde et, rompue au contact,
   20 % de ses hommes d'un coup. Loin et calmée, elle se rallie, deux fois au
   plus. Au bord du champ, ceux qui restent sont des fuyards.
9. **La fatigue** monte en marchant, en courant, en montant et au contact,
   retombe au repos.
10. **La marche** : vitesse de l'arme × fatigue × bois, eau, boue ou neige ×
    montée. On pivote à vitesse finie, pas du tout pris de front ; on s'arrête au
    contact de l'ennemi ; deux amies qui se recouvrent s'écartent, sauf des
    tireurs qui traversent une ligne.

**La fin**, toujours avec un vainqueur : `deroute` ou `repli` quand un camp n'a
plus de troupe en ordre (la façon dont la dernière est partie), `nuit` à
5 400 s (la plus grande part d'hommes en ordre ; égalité, le défenseur). Les
troupes du vaincu encore en déroute deviennent des fuyards. Un camp dont toutes
les troupes en ordre se replient hors de portée de l'ennemi a quitté le combat :
elles sont retirées sans attendre leur bord. Une troupe retirée en ordre garde
ses hommes.

### Les ordres et le capitaine

`tenir`, `avancer` (un point, et à l'arrivée une face et un front), `charger`
une troupe ennemie, `tirer` (tireurs seuls), `se_replier`. `verifier_ordre` rend
le refus que le joueur lit ; `ordonner` met les ordres au prochain pas et les
inscrit au journal `{pas, camp, de, troupe, ordre, x_m, y_m, face, front_m,
cible}`. `rejouer` refait la bataille de son entrée et de son journal, sans
capitaine.

Le capitaine ne lit que ce qui est servi, ne tire aucun hasard et ne mène que
les troupes auxquelles le joueur n'a rien ordonné, dans les deux camps. Le camp
plus fort d'au moins 10 %, sinon l'assaillant, attaque ; l'autre tient et tire.
Les tireurs avancent à portée (à 70 % de leur portée pour qui attaque), visent les piétons et les cavaliers avant les
tireurs et leurs pavois, et se retirent derrière la ligne à 50 m ; les
piétons avancent en ligne et chargent à 60 m ; la seconde ligne suit la
première, prend de flanc le bout de la ligne engagée et charge ce qui perce
jusqu'à elle ; les cavaliers vont à la
cavalerie adverse, puis aux tireurs sans abri, aux flancs et aux fuyards, jamais
de front sur des piétons libres, et dans la boue seulement aux ennemis engagés.
Sous 70 % de la force adverse et 12 % de pertes, tout le camp se replie, et ne
revient pas sur ce repli.

### Le contrat servi

`document_de_la_bataille(bataille, depuis=0)`. Le `contexte` de l'appelant donne
`identifiant, tick, date, cell_id, rang, guerre`, et au besoin `etat` et `chef`
(le personnage de chaque camp).

| champ | contenu |
|---|---|
| `etat` | `rencontre`, `en_cours` ou `finie` |
| `pas_s`, `pas`, `duree_maximale_s` | le temps de la bataille |
| `champ` | `largeur_m, profondeur_m, saison, sol, relief, pas_m, colonnes, lignes, altitudes_m` (ligne par ligne depuis le sud-ouest), `collines, bois, eau` |
| `camps` | `camp, role, maison, commande, chef {personnage, guerre}, armees, hommes, pietons, tireurs, cavaliers, bilan {morts, blesses, fuyards, restent}` |
| `troupes` | `identifiant, camp, armee, arme, hommes_au_depart, files, espacement_m, ecart_des_rangs_m, portee_m` (0 pour qui ne tire pas) |
| `deroulement` | par pas : `troupes` (`troupe, x_m, y_m, face, front_m, profondeur_m, hommes, morts, blesses, fuyards, peur, fatigue, attitude, cible, traits`) et `faits` (`genre, troupe, cible, hommes`) |
| `ordres` | le journal entier |
| `issue` | `null`, ou `{vainqueur, regle, pas}` |

`traits` : ce qu'il en reste à chaque homme de la troupe, au dixième.
`attitude` : `immobile, marche, charge, tir, melee, deroute, partie` (sortie en
fuite), `retiree` (sortie par ordre). `genre` : `choc, piques, deroute,
ralliement, sortie, retrait`. Les mètres sont au décimètre, la peur et la fatigue
au centième, la face au millième ; l'état, lui, ne s'arrondit pas. Le pas 0 est
le déploiement ; `depuis=K` ne sert que les pas après K. Une bataille qui n'est
pas suivie ne sert que le premier et le dernier pas. `bilan(bataille)` détaille
les comptes par armée et par arme. La réponse figée
`3d/unity/Assets/ForgeLocal3D/Pont/Tests/bataille-graine0.json` est une bataille
entière à Chambéry.

### Ce que le service en fait

Le contrat des gestes et des routes, pour l'écran de la bataille.

| route | ce qu'elle rend |
|---|---|
| `GET /guerres` | en plus, `batailles` : le résumé de chaque bataille, ouverte ou finie |
| `GET /bataille?id=N[&depuis=K]` | le document ci-dessus, le `chef` de chaque camp avec `presence` et `sort` en plus ; 404 pour un numéro inconnu ou une dérobade |
| `POST /bataille/avancer?id=N&pas=K` | joue K pas au plus (K ≥ 1) et rend le document depuis le pas d'avant : le rythme est celui de l'écran, la pause aussi ; 409 hors d'une bataille en cours |

Un résumé (`rencontres.resume`) porte `identifiant, tick, date, cell_id, rang,
guerre, etat` (`rencontre`, `en_cours`, `finie` ou `derobee`), `retient`, `camps`
(`camp, role, maison, armees, commande, chef {personnage, guerre, presence,
sort}, hommes, pietons, tireurs, cavaliers, bilan` ou `null`), `derobade` (le camp parti, ou `null`), `issue`,
`vivres_kg` (les vivres passés d'un camp à l'autre) et, pour une `rencontre`,
`se_derober: {refus}`. Une bataille finie se rejoue à la demande, hors du tick.

Tant qu'une bataille retient le jour, aucun jour ne se joue : l'horloge attend,
`POST /tick?n=` s'arrête et répond 200 avec le tick atteint, et `/horloge` et
`/tick` portent `bataille`, son numéro, sinon `null`. Après un geste ou un pas
qui change un engagement, `/guerres` est republié ; quand un engagement se ferme,
l'état entier se reconstruit, au même tick et à la même vitesse. Le résumé ne
change pas d'un pas à l'autre : seul `/bataille` suit les pas.

| intention (`POST /intention`) | ce qu'elle fait |
|---|---|
| `commander_ses_batailles` (`maison`, `valeur`) | vrai : les batailles de la maison retiennent le jour et l'attendent ; faux, au départ : son capitaine les livre dans le tick |
| `livrer_bataille`, `se_derober` (`maison`, `bataille`) | la réponse à une rencontre |
| `ordonner_aux_troupes` (`maison`, `bataille`, `ordres`) | `ordres` : `[{troupe, ordre, x_m, y_m, face, front_m, cible}]`, appliqués au pas suivant ; tout ou rien, le refus dit lequel (« ordre 2 : … ») ; refusé tant que la bataille est confiée |
| `confier_bataille` (`maison`, `bataille`, `confiee`) | vrai : le capitaine reprend toutes les troupes, et les ordres qu'aucun pas n'a joués s'oublient ; faux : le joueur les reprend |

Avec `--epreuve`, horloge arrêtée, le service monte de quoi essayer un combat sans attendre une guerre
(`sim/montages.py`) ; la suite se joue au jour suivant par les règles du monde. Les hommes se lèvent parmi les
habitants, leurs vivres sortent du grenier de leur maison, et rien ne s'écrit quand le montage se refuse (400, et sa
raison) :

| route | ce qu'elle monte |
|---|---|
| `POST /epreuve/bataille?hommes=N&adversaires=M[&role=assaillant\|defenseur][&cell=C][&ennemie=H]` | une armée du joueur et une armée ennemie au même bourg |
| `POST /epreuve/siege?assaillants=N&jours=J[&role=…][&cell=C][&defenseurs=D][&ennemie=H]` | un siège vieux de `J` jours, avec ce qu'on y aurait bâti ; défenseur, le joueur reçoit l'assaut au jour suivant |

**Niveau 3, pas simulé** : l'homme seul et son arme, les chefs sur le champ (ce
qu'ils y risquent se tire après, « La rencontre »), les renforts, la poursuite au-delà du champ, les prisonniers, le
camp et les bagages, la météo qui change pendant la bataille, les munitions
qu'on va chercher.

## L'assaut d'une place

`sim/place.py` (la ville vue de l'assaillant), `sim/assaut.py` (ce qu'elle change au combat),
`sim/capitaine_d_assaut.py` (les ordres de l'IA) et les sections `[assaut]` et `[capitaine_d_assaut]` de
`data/bataille.toml` (**niveau 2**).

C'est la même bataille : mêmes troupes, mêmes coups, mêmes traits, même peur, même journal, même document. Un champ
qui porte une `place` en fait un assaut ; sans place, pas un pas ne diffère.

### La place

`place.dresser(Entree)` fait d'une ville ce qu'un assaut trouve devant lui :

- des **pans** de mur, d'un sommet du contour au suivant, avec leurs tours. On n'aborde pas un pan devant lequel le
  sol monte de plus de 35 % ;
- des **portes**, avec ou sans tour, et celle du château qui se ferme ;
- des **voies** : les rues du plan, le couloir au pied du mur, dedans, et l'anneau, dehors. Une rue qui finit près du
  mur rejoint le couloir ; aucun couloir ne traverse une maison.

Une ville dessinée donne son contour, ses portes, ses rues, ses maisons et son relief. Les autres prennent un tracé
simple, le même à chaque fois : 450 habitants par hectare, un sommet tous les 90 m, de deux à cinq portes, une rue de
la place à chacune, une ou deux rues en anneau, et des maisons qui les bordent sans mordre dessus ; deux voisines n'ont
en commun qu'un mur. Ces maisons ne servent qu'à l'écran.

Le champ est la ville et 450 m de campagne autour. Le relief, les bois et l'eau d'une ville sans site sont ceux de
son lieu (« Le champ »), tenus hors des murs.

### Où l'on se tient, par où l'on passe

Une troupe est `dehors`, où elle marche où elle veut sans traverser la ville ; `dedans`, en colonne large comme sa rue
et longue de 45 m au plus ; ou sur un `mur`, étendue sur son pan. On presse le pas (× 1,5).

- **L'échelle.** Une troupe au pied d'un pan en dresse une tous les 4 m. En haut de chacune, un homme fait face à deux
  défenseurs que le parapet triple et que chaque tour renforce encore ; ses coups valent 0,4. Pan vide, il passe
  0,2 homme par échelle et par seconde.
- **La porte** résiste à 36 000 secondes d'un homme au bélier, 40 y poussent ; à 30 % de cela sans tour ; quatre fois
  plus longtemps à la hache. Vingt défenseurs au plus la gardent du dessus.
- **Du dedans**, qui atteint une porte que nul ne garde l'ouvre aux siens en 20 s.
- **La brèche** s'ouvre d'un bloc quand le pan ne vaut plus rien. Les machines tirent aussi pendant l'assaut, une
  pierre toutes les cinq minutes : elle use le mur, tue et effraie sur le pan.
- **Les traits.** Les créneaux en arrêtent 70 %, chaque tour ajoute aux siens, et le mur (8 m) donne sa hauteur.
- **Le feu.** Une troupe libre brûle une maison toutes les 250 s, debout et à moins de 25 m d'elle.

### Quand la ville tombe

La garnison s'effraie, 2 % par seconde, quand l'ennemi tient la place depuis 60 s avec au moins un homme dans la ville
pour deux défenseurs ; quand il en a cinq pour un ; ou quand il ne reste en ordre que 40 % de ses hommes. Qui est
derrière la porte close du château ne s'effraie pas : il faut encore l'enfoncer, elle vaut une demi-porte de ville
par étape de la forteresse. La nuit sauve la place.

### Le capitaine devant une place

- **L'assaillant** se range devant le pan le plus abîmé, le plus près d'une porte faible, en terrain plat. Rien
  d'ouvert : le bélier à la porte la plus faible, 60 % de son infanterie aux échelles, en deux points qui obligent la
  garnison à se partager, ses tireurs en face, le reste hors de portée. Dès qu'un passage s'ouvre, il y entre ;
  dedans, il charge ce qu'il voit, ouvre une porte aux siens, prend la place, puis trois troupes vont à la porte du
  château et les autres tiennent la ville. Il renonce à 35 % de pertes si rien n'est ouvert, à 50 % s'il n'a plus le
  nombre.
- **Le défenseur** garnit les pans devant l'ennemi, laisse un guet sur le reste du tour (un homme pour 10 m de mur),
  garde un quart de ses piétons en réserve, une troupe au château qui se ferme. Il porte la réserve aux pans menacés,
  ferme les brèches et les portes à demi enfoncées, contre-attaque dans les rues, et gagne le château quand il y a dans
  la ville sept ennemis pour dix des siens. Il ne poursuit personne dans la campagne.

Trois ordres de plus, du joueur comme du capitaine : `garnir` un pan, `escalader` un pan, `enfoncer` une porte
(`cible` : son rang). `refus` dit pourquoi un ordre ne se peut pas.

### Ce que le document ajoute

| champ | contenu |
|---|---|
| `champ.place` | `nom` (nul d'une ville que rien ne dessine)`, dessinee, muree, habitants, contour, pans [{pan, a, b, tours, abordable}], portes [{porte, x_m, y_m, nom, tour, chateau, face}], voies [{voie, genre, largeur_m, points}], coeur, refuge, maisons`, et `degats` au départ, `[genre, rang, reste]` |
| `assaut` | `camp`, le pan devant lequel l'assiégeant campe ; `cote`, celui devant lequel il s'est rangé ; ce qu'il avait bâti : `echelles, beliers, machines` (par machine, le pan qu'elle bat) ; `machine_tire_tous_les_pas` : leurs pierres tombent toutes au même pas, un multiple de celui-là ; et `coeur_a_tenir_s` |
| `troupes[].origine` | l'arme dont viennent ses hommes : un cavalier met pied à terre |
| `deroulement[].place` | `degats` (au millième ; 0 veut dire tombé : ce qui tient encore n'est jamais arrondi jusque-là), `ouvertes` (les portes ouvertes du dedans), `echelles` qui restent, `brulees`, leur nombre, `coeur_tenu_s` |
| `deroulement[].troupes[]` | en plus, `lieu, voie, pan, echelles, franchis` |
| `faits` | en plus, `escalade, porte_brisee, breche, porte_ouverte, feu` |

**Ce que les murs valent**, sur 7 000 assauts : la part des prises selon le nombre d'assaillants pour un défenseur.

| devant | de 0,6 à 1 | de 1 à 1,5 | de 1,5 à 2 | de 2 à 3 | de 3 à 4 | de 4 à 6 | de 6 à 9 |
|---|---|---|---|---|---|---|---|
| un mur à tours | 5 % | 21 % | 52 % | 84 % | 96 % | 95 % | 100 % |
| un mur nu | 5 % | 29 % | 49 % | 90 % | 100 % | 98 % | 100 % |
| une brèche ouverte | 39 % | 76 % | 98 % | 98 % | 100 % | 100 % | 100 % |
| deux brèches | 82 % | 94 % | 100 % | 99 % | 100 % | 100 % | 100 % |
| Chambéry, les murs de 1400 | 26 % | 46 % | 64 % | 81 % | 92 % | 84 % | 87 % |
| Chambéry, les faubourgs murés | 0 % | 0 % | 20 % | 18 % | 46 % | 48 % | 80 % |

Le château compte : 3 300 hommes sans bélier, par une brèche ouverte, contre 1 311 défenseurs, prennent Chambéry à chaque
fois, en treize minutes si le château ne se ferme pas, en cinquante s'il se ferme (étape 2), et jamais quand il est achevé
(étape 5).

**Les preuves** : `sim/tests/test_place.py`, `sim/tests/test_assaut.py`, `sim/tests/test_siege.py`,
`sim/tests/test_montages.py`. Un jour d'assaut de Chambéry tient le budget du jour (`test_un_jour_d_assaut_tient_le_budget`).

**Niveau 3, pas simulé** : la mine et la sape, l'huile et la poix, la barbacane et le fossé, les sorties d'une
garnison pendant le siège, la tour roulante, le canon qui n'est qu'une machine, l'eau et les vivres du château, le
pillage maison par maison, les prisonniers, les femmes et les enfants pendant l'assaut, l'homme qui tombe de
l'échelle.

## Le moteur sans état caché

Les parts vivent dans `World.parts` : défaut relu par le module des constantes au chargement, plafond relu au dépôt ; l'application n'écrit que la part validée.

Deux règles d'architecture qui décident comment un lot s'écrit, et qui ont
chacune coûté un défaut.

**La carte est passée, jamais posée.** `tick(world, rng, numero_tick)` reçoit le
monde et lit `world.carte` ; il ne dépose la carte dans aucune variable de
module. Un module qui garderait la carte d'un tick sur l'autre ferait dépendre
un tick du précédent sans que rien ne le dise, et deux mesures jouées dans un
ordre différent ne rendraient pas la même chose. Un contrôle vérifie que le
tick ne pose rien dans le module, et il n'y a aucune instruction `global` dans
le moteur.

**Une constante se lit par son module, jamais par valeur.** Le moteur écrit
`_constantes.X`, jamais `from sim.constants import X`. Un nom importé par
valeur est figé au chargement : le remplacer en mémoire ne change alors rien au
moteur, et un test de régime croit mesurer un régime alors qu'il mesure un
moteur inchangé, sans qu'aucune erreur ne soit levée. Cinq constantes sur huit
étaient dans ce cas.

Corollaire pour les tables : une table de facteurs se relit par une **fonction**
(`facteurs_production_par_relief()`, `facteurs_transport_par_relief()`,
`facteurs_richesse_extraction()`) qui relit ses constantes nommées à chaque
appel, jamais par un dictionnaire construit au chargement du module.

---

## La partie sauvée

`sim/sauvegarde.py` met le monde en octets et le reprend. Il n'ouvre aucun
fichier et ne connaît aucun service.

**Ce qui se sauve.** Tout attribut de `World`, par défaut : un attribut ajouté
dans `World.__init__` se sauve sans qu'on touche à la sauvegarde. Avec lui,
dans le même pickle, ce que le service tient à côté du monde (le générateur, le
relevé) : les objets partagés le restent. Une bataille ouverte se sauve telle
quelle, ses troupes, sa place et son générateur compris. Un attribut posé sur le
monde sans être déclaré dans `__init__` est refusé à l'écriture.

**Ce qui se recalcule** (`DERIVES`, chacun avec sa raison) :

| attribut | d'où il revient |
|---|---|
| `adjacency`, `carte`, `carte_meta`, `attribution_villes`, `parts_cultivees`, `populations_soutenables`, `aires_des_terres` | d'un monde chargé de la même carte (le socle), quelle que soit sa graine : la carte et les tables les disent, et le jeu ne les écrit jamais |
| `_topologie_de_la_carte`, `_index_aretes_par_cellule`, `_registre_lu`, `_maitres_lus`, `_terres_lues`, `_jours_de_marche`, `_reseau_des_marchands`, `_previsions_du_negoce`, `_facteurs_des_poses`, `_devoirs_lus`, `_maisons_par_jour` | caches que le moteur et ses vues refont à la demande |

`populations_bourg_amorcage`, `maisons`, `personnages` ou `routes_des_lieux`
suivent la graine ou le jeu : ils se sauvent.

**Le format.** Trois parties :

1. `FORGE-PARTIE <version> <sha256 de l'en-tête>` ;
2. l'en-tête, un JSON canonique d'une ligne : `carte` (sha256 de la carte
   figée), `attributs`, `classes` (les champs de chaque classe nommée, dans
   l'ordre), `corps` (taille et sha256), `fiche` (le dictionnaire de l'appelant,
   porté sans être lu) ;
3. le corps : le pickle (protocole 5), compressé par zlib au niveau 1.

`lire_entete` ne lit que les deux premières lignes, vérifie la taille du fichier
et prononce déjà les refus de version et de carte : de quoi lister des parties
sans les charger. Un corps changé sans changer de taille ne se voit qu'à la
reprise.

**La version et les refus.** `relire` juge dans cet ordre : la version, la
carte, les attributs, les champs des classes, la taille et le sha256 du corps,
puis dépickle. Chaque refus est une `PartieIllisible` au texte montrable : pas
une partie de Forge ; écrite par une autre version du jeu ; écrite sur une autre
carte ; fichier abîmé ou incomplet. La version se juge avant tout : le reste
d'un format à venir n'est pas connu. Des attributs ou des champs qui changent se
refusent d'eux-mêmes ; `VERSION` se monte quand le sens d'une donnée change sans
que ses champs changent (le contenu d'un dictionnaire, une unité).

Un fichier de partie peut venir d'un autre joueur : le dépickle ne nomme que les
classes de l'en-tête, qui doivent être des dataclasses, des NamedTuple ou des
classes à `__slots__` d'un module du moteur, et `random.Random` et les tableaux
de `array`. Les attributs de ces classes sont comparés après la lecture : un
pickle qui écrit sur une classe est refusé, et la classe remise.

**Ce que garde la reprise.** L'identité au bit près : le monde repris, joué
comme celui qui a continué, garde le même état entier (générateurs, ordre des
dictionnaires, objets partagés) et publie les mêmes octets, dans le même
processus ou dans un autre.

**Ce que le service met dans la partie**, à côté du monde : le générateur
(`rng`), le relevé de l'IA, l'IA allumée ou non, la vitesse et l'identité de la
partie (`partie`, huit chiffres hexadécimaux tirés à l'ouverture, hors du monde
et de son hasard). La fiche de l'en-tête porte `id`, `nom`, `automatique`,
`partie`, `tick`, `date`, `maison`, `graine`, `ia`, `jours_par_seconde` et
`ecrite_le` (UTC) ; `GET /parties` la sert avec la taille du fichier et son
`refus`, sans lire aucun corps.

**Où vivent les parties** (`sim/parties.py`). Un fichier `<identifiant>.forge`
par partie, dans le dossier de `--parties`, sinon de `FORGE_PARTIES`, sinon du
joueur : `%LOCALAPPDATA%\Forge\parties` sous Windows,
`~/Library/Application Support/Forge/parties` sous macOS,
`$XDG_DATA_HOME/forge/parties` (ou `~/.local/share`) ailleurs. Jamais dans le
dépôt. L'identifiant vient du nom du joueur (1 à 60 caractères) : ses lettres
sans accents, puis une empreinte du nom exact. Un identifiant reçu n'est fait
que de `a-z`, `0-9` et `-` avant de devenir un chemin.

**Un fichier entier ou rien.** La partie s'écrit dans un temporaire du même
dossier, synchronisé sur le disque, qui prend ensuite la place du fichier d'un
coup, puis le dossier se synchronise. Un arrêt au milieu laisse l'ancienne
partie ; le temporaire ne se liste pas et s'ôte, vieux d'une heure, à une
écriture suivante.

**La sauvegarde automatique** (`--sauver-seul`) : tous les 30 jours
(`JOURS_ENTRE_DEUX_SAUVEGARDES`), comptés depuis l'ouverture, la reprise ou la
dernière, une fois la maison du joueur choisie. Le jour ne retient que la
capture ; la compression et l'écriture ont leur fil. Elle tourne sur trois
fichiers par partie, `auto-<partie>-1` à `-3` : celui qui manque, sinon le plus
ancien. Un échec n'arrête pas le temps : il se dit dans `GET /parties` et sur la
sortie d'erreur, et se réessaie 30 jours plus tard.

**Reprendre.** La partie se lit et se relit hors des verrous, sur la carte du
monde servi ; le remplacement et la publication se font sous le verrou du tick.
Le service oublie alors tout ce qu'il avait lu de l'ancien monde
(`_relire_le_monde` : noms, places, pays, terres, bâti, bases, sites et
occupations des villes, batailles rejouées). La carte et les contours figés se
gardent quand les ancres des bourgs sont les mêmes ; l'atlas, les armes et la
table des villes en 3D se gardent toujours. Une partie qui ne se lit pas, ou
dont le monde ne se publie pas, est refusée et la partie en cours reste ce
qu'elle était.

---

## Le monde d'épreuve, et pourquoi certaines constantes se cachent

`sim/tests/test_write_coverage.py` porte deux contrôles jumeaux qu'il faut
connaître **avant** de nommer une constante dans un brief :

- l'un dérive de l'arbre syntaxique de `sim/engine.py` la liste des constantes
  que le moteur consulte, remplace chacune en mémoire, et exige que le monde
  d'épreuve en sorte différent. La présence n'est pas la fonction (règle 7) ;
- l'autre prend pour dénominateur les constantes **déclarées** et exige que
  chacune soit lue quelque part — un test compte comme lecteur. C'est celui qui
  attrape la constante survivante à sa cause.

Le monde d'épreuve est minuscule : trois cellules, deux arêtes, ni carte, ni
relief, ni gisement, ni `shared_length_m`. Il répond à « le moteur voit-il cette
constante ? », pas à « le monde survit-il ? ».

**Conséquence, et c'est un motif de rédaction de brief, pas une astuce.** Une
constante qui ne peut rien changer sur ce monde-là — parce qu'elle gouverne une
donnée de carte que le monde d'épreuve n'a pas — sera déclarée inerte si le
moteur la lit **par son nom**. Le remède n'est jamais d'élargir le monde
d'épreuve après coup ni de relâcher l'assertion : c'est de faire lire la
constante par une **fonction** de `sim/constants.py`, comme les tables de
facteurs ci-dessus. Elle sort alors du dénominateur du premier contrôle, reste
dans celui du second, et le moteur la relit toujours à chaque appel.

**Le cas payé, et la seule réparation licite.** Lue **par son nom** dans
`sim/engine.py`, alors que le monde d'épreuve n'avait pas de `shared_length_m`
sur ses arêtes, `DEBIT_KG_PAR_KM_DE_FRONTIERE_PAR_TICK` y était inerte, et le
contrôle restait **rouge**.

La réparation n'a ni relâché l'assertion, ni retiré la constante du
dénominateur : elle donne au monde d'épreuve de quoi **exercer les deux
chemins** — une longueur de frontière sur une arête, pour le débit au
kilomètre ; aucune longueur sur l'autre, plus un vrai besoin de commerce au
bout, pour le repli plat. Une première tentative n'ajoutant que la longueur
avait laissé le contrôle rouge, cette fois sur le repli devenu inerte : la
preuve que le chemin doit être *emprunté*, pas seulement *présent* (règle 7).

Ce que cela dicte : une constante qui gouverne une donnée de
carte **absente** du monde d'épreuve ne se lit jamais par son nom dans
`sim/engine.py`. Elle se lit par une fonction de `sim/constants.py`. Élargir le
monde d'épreuve n'est licite que si la donnée y a un sens et si les deux
branches y travaillent vraiment ; relâcher l'assertion ne l'est jamais.

---

## Référence de code

La famille des maisons vit dans `sim/famille.py`, sa succession dans `sim/succession.py`, ses partis dans
`sim/mariage.py` et ce qu'en sert le service dans `sim/famille_servie.py`, d'après `data/famille.toml` et
`data/familles-1400.json`.

Les capitales déclarées dans `data/capitales-1400.json` et les maisons de
l’IA sont lues et recalculées dans `sim/capitales.py`.

La projection ellipsoïdale des ancres est définie dans `sim/projection.py` ;
leur sélection commune vit dans `sim/puissances.py` et sert `sim/maisons.py`.

Le pays de chaque terre, de chaque maison jouable et sa fiche se calculent dans
`sim/pays_servis.py` ; la donnée des capitales bâties en 3D est lue par
`sim/villes_3d.py`.

La table des 13 grandes régions de 1400, leur cible d'habitants et la part cultivée
de chaque cellule se lisent et se dérivent dans `sim/regions.py`, d'après
`data/population-1400.json`.

Les paramètres du tick sont définis comme constantes nommées dans
`sim/constants.py`. Aucun littéral numérique de ces valeurs n'apparaît dans
les fonctions de calcul de `sim/engine.py` ou `sim/world.py` (vérifiable
via `sim/tests/test_no_hardcoded.py`).

L'opinion, les promesses et leurs gestes se calculent dans `sim/diplomatie.py`,
ce qu'en fait l'IA dans `sim/diplomatie_ia.py`, d'après `data/diplomatie.toml`.

Les vingt biens et leurs prix sont dans `sim/biens.py`, d'après `data/biens.toml` ; ce que la terre et les métiers en font
dans `sim/productions.py`, d'après `data/productions.toml` et `data/terroirs.toml` ; ce que les pages et les alertes en
disent se compte dans `sim/marchandises.py`. Le marché du premier jour est `data/marches-1400.json`, écrit par
`premier_marche.py`.

Les marchands, le prix du grain, les dettes et les terres ont chacun leur module et leur fichier de données
(`sim/negoce.py`, `sim/marche.py`, `sim/dette.py`, `sim/foncier.py`) ; leurs neuf gestes se vérifient dans
`sim/gestes_d_economie.py`, et l'IA les choisit dans `sim/economie_ia.py`.

Les missions d'un pays se mesurent et se prennent dans `sim/missions.py`, d'après `data/missions.toml` ; leur
page se compose dans `sim/missions_servies.py`.

L'humeur, les devoirs et la révolte des vassaux sont dans `sim/vassalite.py`, d'après `data/vassalite.toml` ; les cinq
gestes de leur prince se vérifient dans `sim/gestes_d_etat.py`, l'IA les choisit dans `sim/vassalite_ia.py`, et leurs
pages se composent dans `sim/vassaux_servis.py`.

La loyauté des trois ordres et leurs privilèges sont dans `sim/ordres.py`, d'après `data/ordres.toml`, les lois dans
`sim/lois.py`, d'après `data/lois.toml` : leurs deux gestes passent aussi par `sim/gestes_d_etat.py`, l'IA les choisit dans
`sim/ordres_ia.py`, et leurs pages se composent dans `sim/ordres_servis.py`. Les requêtes vivent dans
`sim/requetes.py`, d'après `data/requetes.toml` ; l'IA y répond par `sim/requetes_ia.py`, et leur fenêtre se compose dans
`sim/requetes_servies.py`.

Les intrigues vivent dans `sim/intrigue.py`, d'après `data/intrigue.toml` ; leurs quatre gestes se vérifient dans
`sim/gestes_d_intrigue.py`, l'IA les choisit dans `sim/intrigue_ia.py`, et leurs pages se composent dans
`sim/intrigue_servie.py`.

Les titres et l'élection de l'empereur vivent dans `sim/empire.py`, les papes, l'excommunication et les conciles dans
`sim/papes.py`, d'après `data/empire.toml` et `data/chretiente-1400.json` ; leurs six gestes se vérifient dans
`sim/gestes_d_empire.py`, l'IA les choisit dans `sim/empire_ia.py`, et leurs pages se composent dans `sim/empire_servi.py`.
