# Architecture — la carte du code

Ce que le jeu doit devenir : [VISION.md](../VISION.md). Les règles du monde,
formule par formule : [jeu/sim/MODELE.md](../../jeu/sim/MODELE.md). Ce
fichier dit où vit quoi, qui dépend de qui, et ce que la simulation et Unity
se promettent.

## Les quatre morceaux

```
 jeu/data/           la carte figée de 1400 et les chiffres du jeu
     │ lus par
     ▼
 jeu/sim/            LE MONDE : une seule simulation, un tick = un jour
     │
     ├─ photographie (snapshot_export) ──▶ jeu/vues/   tableau, chronique, relief
     │                                     jeu/forge/  la commande de bout en bout
     │
     └─ service local (service.py, HTTP sur 127.0.0.1) ──▶ 3d/unity/  la carte,
                                                            l'interface, la ville
 pc/                 les lanceurs Windows : le service, puis le jeu
 atelier/            les deux chaînes d'agents
```

Une vue lit ; elle ne décide jamais un nombre. Rien ne remonte d'Unity vers
le monde sinon des intentions, par le service.

## Le moteur : `jeu/sim/`

Bibliothèque standard seule. Par couches, du socle vers le haut ; un module
ne dépend que de couches plus basses, sauf les boucles dites plus bas.

| couche | modules | ce qu'ils font |
|---|---|---|
| le socle | `constants`, `projection`, `villes` | les constantes du moteur, la projection de la carte, les villes de 1400 ; ils ne dépendent de rien |
| le modèle | `model`, `foyers`, `plan`, `flux`, `modificateurs`, `lieux`, `aggregation` | ce qu'est une cellule, un lieu, un foyer, un plan de ville ; les flux d'un jour ; le registre des modificateurs ; les agrégations conservatives |
| l'Europe de 1400 | `puissances`, `maisons`, `seigneuries`, `capitales`, `places`, `noms`, `personnages`, `registre_maisons`, `maitres`, `jouables`, `pays_servis`, `villes_3d`, `pluie`, `fleuve` | qui tient quoi au premier jour, lu dans `jeu/data/` |
| les règles d'un jour | `engine`, avec `prelevement`, `greniers`, `ateliers`, `chantiers`, `batiments`, `routes_interieures`, `convois`, `departs`, `logement`, `portes`, `ville1400` | l'extraction, la récolte, le commerce, la faim, la mort, les naissances, la migration, les chantiers |
| le monde | `world` | l'état entier, construit depuis la carte, et sa sérialisation |
| les gestes | `intentions`, `jauges`, `evenements`, `pays` | ce que le joueur et l'IA déposent ; les jauges du pays ; les événements à choix |
| l'IA | `ia`, `programme_ia` | les décisions des autres maisons, par les mêmes intentions |
| les sorties | `snapshot_export`, `carte_servie`, `maisons_servies`, `sauvegarde`, `parties`, `service`, `__main__` | la photographie d'un tick, la partie en octets et ses fichiers dans le dossier du joueur, et le service local que lit Unity |

Ce qui pèse : `engine` (2 150 lignes, tout le jour), `service` (1 040),
`constants` (830, importé par 32 modules), `intentions` (675).

Les règles de dépendance qui tiennent aujourd'hui :

- `constants` n'importe aucun module du moteur ;
- rien n'importe `service` ni `__main__` : ce sont les deux entrées ;
- `engine` n'importe ni `ia`, ni `service`, ni `snapshot_export` : le monde
  tourne sans IA et sans personne qui le regarde ;
- l'IA ne touche le monde que par `intentions`.

Les boucles qui existent, à connaître avant de découper : `world` ↔ `engine`,
`engine` ↔ `departs`, `seigneuries` → `engine`, `intentions` ↔ `evenements`,
`ia` ↔ `programme_ia`. Deux lots du monde qui touchent `engine` se marchent
dessus : ils se font l'un après l'autre.

### Un jour (`engine.tick`)

1. les intentions déposées s'appliquent ;
2. les greniers perdent leur part, les chantiers avancent, les artisans
   s'affectent ;
3. les modificateurs du jour sont lus une fois ;
4. dans chaque cellule : l'extraction, la récolte ; puis le mois des provinces dont c'est le jour de marché, et leurs marchands ;
5. le commerce, par les routes et les chemins intérieurs ;
6. dans chaque cellule : la faim, la mort, les naissances ;
7. les famines posent leurs modificateurs, les gens migrent et partent ;
8. le compteur de jours avance.

Le service joue, avant le tick, le mois des jauges puis l'IA
(`ServeurMonde.jouer_un_tick`), et publie l'état après.

### Les données : `jeu/data/`

- **La carte et l'Europe de 1400** (`world-1400.json`, `puissances`,
  `seigneuries`, `capitales`, `villes`, `noms`, `personnages`,
  `province-centres`, `nil-cours`, `pluie-releves`, `reference-jalon2`) : des
  fichiers figés. Le hachage de `world-1400.json` entre dans chaque
  photographie, et les textes de `personnages-1400.json` dans des empreintes
  épinglées : on n'y change pas un octet sans recapturer ces empreintes.
- **Les chiffres du jeu** (`batiments.toml`, `modificateurs.toml`,
  `jauges.toml`, `evenements.toml`, `commerce.toml`) : lisibles et
  modifiables sans toucher au code. Le moteur et l'IA lisent les mêmes.

## Le contrat entre la simulation et Unity

Le service (`python3 -m sim.service`, ou `pc\jouer.py` qui le lance avec le
jeu) écoute sur `127.0.0.1`. Tout ce qu'Unity sait du monde vient de lui.

| route | sens | ce qu'elle rend ou reçoit | client Unity (`Forge.Pont`) |
|---|---|---|---|
| `GET /monde` | lit | le monde léger du tick : date, cellules, maison du joueur | `ClientMonde` |
| `GET /carte`, `GET /departs` | lit | la carte figée et les terres de départ | `ClientCarte`, `ClientDeparts` |
| `GET /lieu?cell=`, `GET /plan?cell=`, `GET /occupation?cell=` | lit | les lieux d'une cellule, le plan de sa ville, qui loge où | `ClientLieu`, `ClientPlan`, `ClientVieDuBourg` |
| `GET /site?cell=`, `GET /cite?cell=`, `GET /cite/devis?cell=&maison=&ouvrage=` | lit | le site d'une ville dessinée ; ce qui y a changé, ses chantiers, ses réserves, le feu et la fièvre qui viennent d'arriver ; ce que coûterait un chantier, son effet, ce qu'un atelier produirait là, ce que la place vaudrait, et le refus que rendrait le dépôt | `ClientSite`, `ClientCite` |
| `GET /cite/metiers?cell=`, `GET /cite/livre?cell=` | lit | qui travaille à quoi, atelier par atelier, et ce que mange le bourg ; le livre de la ville : bras, stocks, ce qui entre et sort en trente jours, ce qui manque et pourquoi, ses consignes | `ClientMetiers`, `ClientLivre` |
| `GET /cite/quartiers?cell=` | lit | ce que le plan fait à chaque maison : l'eau, la foule, la fièvre, le feu, les chemins ; les points d'eau, les incendies et les fièvres, et ce que ce plan promet en dix ans | `ClientQuartiers` |
| `GET /maison?id=` | lit | une maison | `ClientMaison` |
| `GET /pays?maison=` | lit | le pays et ses jauges | `ClientPays` |
| `GET /province?cell=&maison=` | lit | une province d'un seul tenant : qui la tient, son grain par jour, ses bâtiments, ce qui la modifie, et les gestes que la maison peut y faire, chacun avec son prix et son refus | `ClientProvince` |
| `GET /maisons`, `GET /ia`, `GET /modificateurs` | lit | toutes les maisons, le relevé des décisions de l'IA, les modificateurs et leur détail | lus par les écrans de `Forge.Interface` (dossiers du pays et des voisins, infobulle) |
| `GET /jouables`, `GET /evenement` | lit | les pays jouables, chacun avec son pays, ses règnes, son siège, son suzerain et sa ville en 3D ; l'événement en attente | pas encore de client |
| `GET /horloge` | lit | la vitesse, la pause, la durée du dernier tick | `ClientHorloge` |
| `GET /guerres`, `GET /guerres/ordres?maison=` | lit | les guerres, les armées, les sièges et les batailles du monde ; ce que chaque armée d'une maison peut faire, avec son refus ou l'avis de son capitaine | `ClientGuerre`, `ClientAffaires` |
| `GET /bataille?id=&depuis=` | lit | une bataille : ses camps, son champ, ses troupes, les ordres reçus, son déroulement pas à pas (depuis un pas donné) et son issue ; d'un assaut, la place et ce qu'il en reste | `ClientBataille` |
| `POST /bataille/avancer?id=&pas=` | écrit | joue des pas d'une bataille engagée | `ClientBataille` |
| `GET /parties` | lit | les parties du joueur, la plus récente d'abord, chacune avec sa fiche (nom, jour, maison, taille) ou son refus ; l'état de la sauvegarde automatique | pas encore de client |
| `POST /parties/sauver?nom=`, `POST /parties/reprendre?id=&jours_par_seconde=`, `POST /parties/effacer?id=` | écrit | sauver sous un nom (le même nom remplace) ; reprendre, qui rend la fiche et l'horloge ; effacer | pas encore de client |
| `POST /intention` | écrit | un geste du joueur ; rend un reçu : accepté, ou refusé avec sa raison | `ClientIntention` |
| `POST /vitesse?jours_par_seconde=` | écrit | la vitesse de l'horloge ; 0 est la pause | `ClientHorloge` |
| `POST /tick?n=` | écrit | pousse des jours à la main (les épreuves, les captures) | — |
| `POST /epreuve/…` | écrit | un monde d'épreuve jetable ; seulement avec `--epreuve` | — |

Ce que les deux côtés se promettent :

- **Un état publié est la photographie d'un tick.** Tout ce qu'on lit d'un
  même état date du même jour ; une lecture ne consulte jamais le monde en
  train de changer. Les octets d'un lieu, d'un plan ou d'une occupation
  naissent à leur première lecture, à partir de documents copiés à la
  publication.
- **Un geste est une intention.** Unity ne change rien au monde : il dépose
  une intention et lit le reçu. Les types d'intention sont ceux de
  `intentions.py` (choisir son départ, fixer la part, ouvrir le grenier,
  tracer une route, découper une parcelle, poser un bâtiment, tracer une
  enceinte, dépenser une jauge, bâtir ou améliorer dans une province,
  bâtir, améliorer et agrandir une ville dessinée, répondre à un événement,
  livrer une bataille, commander ses troupes, la confier à son capitaine).
  L'IA dépose les mêmes.
- **Une absence se dit.** Une cellule sans ville, une maison sans pays, un
  service qui ne répond pas : la réponse le dit, et l'écran l'affiche ; le
  client ne devine rien.
- **Changer une réponse se fait des deux côtés, dans la même PR** : la forme
  servie, les réponses figées des tests du service
  (`jeu/sim/tests/test_monde.py`), le client du pont et ses tests EditMode.
  Le contrat de la ville a ses schémas dans `jeu/ville/Schemas/`.
- **`cell_id` est la seule clé spatiale** dans toutes les routes.

## Unity : `3d/unity/`

Un seul projet. Ses assemblies, et le reste dans l'assembly par défaut :

```
 Forge.Bataille   (Assets/ForgeLocal3D/Bataille/) le champ de bataille : ses hommes, la main du joueur, son écran
        │ dépend de
        ▼
 Forge.Montagne   (Assets/ForgeLocal3D/Montagne/) la ville dessinée : son sol, ses maisons, ses gens, ses travaux
        │ dépend de
        ▼
 Forge.Interface  (Assets/Interface/)        les écrans de la carte : cabinet, barre du pays, dossiers
        │ dépend de
        ▼
 Forge.Pont       (Assets/ForgeLocal3D/Pont/) les clients du service, la carte dessinée, le panneau du
                                              lieu, le passage de la carte à la ville
 Forge.Interface.Tests, Forge.Pont.Tests      les tests EditMode
```

| dossier de `Assets/ForgeLocal3D/` | quoi |
|---|---|
| `Pont/` | ce qui lit le service et le montre ; aucune règle du monde |
| `Carte/` | la vue de la carte : parcours, survol, commandes du temps |
| `Montagne/` | Chambéry et les villes de montagne : le kit sorti de Blender, le terrain, les maisons, les murs, les habitants, les travaux |
| `Bataille/` | la bataille en 3D : le film rejoué d'après les pas servis (`Film`, `MiseEnScene`), la foule des soldats, les ordres à la souris, l'écran |
| `Desert/` | la ville du désert bâtie à la main : terrain, routes, parcelles, bâtiments, enceinte, caméra |
| `Editor/` | les constructeurs de scènes, le build (`Build.Nuit`), la capture (`Capture.Photographier`) et les épreuves jouées sans écran |
| `Editor/Captures/` | les scénarios de capture (`[ScenarioDeCapture("groupe", "nom")]`), joués par `-forgeScenario groupe`, et leurs aides (`GestesDeCapture`, `AttentesDeCapture`) |
| `Alpin/`, `Citadelle/` | les décors qui dorment |

`pc/` porte les lanceurs : `jouer.py` démarre le service puis le jeu, les
`epreuve_*.py` jouent une session Unity sans écran et la jugent contre un
service de référence.

## Les chaînes : `atelier/`

Elles lisent `atelier.toml` et `CAP.md`, et appellent une session par
fonctionnalité. Leur journée : [WORKFLOW.md](../WORKFLOW.md) ; leurs
règles : [atelier/CLAUDE.md](../../atelier/CLAUDE.md).
