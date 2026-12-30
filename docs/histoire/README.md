# Base historique de Forge (1400 – 1800)

Ce dossier rassemble la **base historique de référence du jeu** sur quatre siècles (**1400 à 1800**), destinée à être intégrée dans les données du moteur (`jeu/data/`) et dans les écrans d'événements. Chaque fiche fournit :

- une **date et une localisation vérifiées** (fidélité de **niveau 1**, d'après des sources publiques),
- un **texte explicatif rédigé pour le jeu** en français clair, prêt à être affiché dans une fenêtre d'événement ou dans le fil de nouvelles,
- des **impacts en jeu (bonus et malus)** exprimés dans les **grandeurs et jauges réelles** du moteur ([modificateurs.toml](../../jeu/data/modificateurs.toml), [jauges.toml](../../jeu/data/jauges.toml), [monnaie.toml](../../jeu/data/monnaie.toml), [peste.toml](../../jeu/data/peste.toml)), accompagnés de choix lorsque la situation appelle une décision du joueur et de l'IA.

## Principes d'intégration (rappel de [VISION.md](../VISION.md))

1. **Les rails posent un fait, jamais une issue (principe 5).** Une étincelle historique (imprimerie, gisement minier, vague climatique, route maritime) survient à sa date et à son lieu ; ce qu'elle devient dépend ensuite de l'état de la simulation. Les guerres, traités, réformes et révoltes ne forcent jamais une victoire ou une frontière : ils servent d'**événements conditionnels à choix** déclenchés quand le monde réunit leurs causes, ou de **repères de calibration** pour le mode observateur.
2. **Des modificateurs sur une économie physique (principes 2 et 3).** Un bonus ou un malus change toujours un **taux** du moteur ou déplace une **jauge** : aucun événement ne crée un kilo de grain ni une pièce d'argent hors du moteur. Un bonus de `+10 %` en `recolte` fait vraiment récolter 10 % de grain en plus ; un malus de `mort_ordinaire` augmente les décès calculés par le moteur ; une dépense de trésor passe par une intention ou un prélèvement.
3. **Même chemin pour le joueur et l'IA (principe 4).** Chaque événement à choix comporte deux ou trois options (avec une option par défaut), lues et choisies par l'IA sans bonus caché.
4. **Niveaux de fidélité (principe 7).** Les dates, lieux, acteurs et faits historiques sont de **niveau 1**. Les pourcentages, durées en jours et écarts de jauges sont de **niveau 2** (plausibles et réglables dans `jeu/data/` sans toucher au code).

---

## Les sept volumes du catalogue (1400 – 1800 : 239 événements)

| # | Fichier | Contenu | Événements | Période |
|---|---|---|---|---|
| 1 | [01_guerres_et_revoltes.md](01_guerres_et_revoltes.md) | Guerres majeures, batailles décisives, sièges, révoltes urbaines, paysannes et dynastiques | 64 | 1400 – 1800 |
| 2 | [02_alliances_traites_et_unions.md](02_alliances_traites_et_unions.md) | Traités de paix, coalitions, ligues, mariages stratégiques, unions personnelles et partages | 48 | 1400 – 1800 |
| 3 | [03_economie_finance_et_commerce.md](03_economie_finance_et_commerce.md) | Banques publiques, foires, bourses, mines, dévaluations, banqueroutes, compagnies et industrie | 38 | 1400 – 1800 |
| 4 | [04_decouvertes_et_mondialisation.md](04_decouvertes_et_mondialisation.md) | Voyages maritimes, comptoirs océaniques, flux des épices et des métaux, échange colombien | 23 | 1400 – 1800 |
| 5 | [05_religion_etat_et_institutions.md](05_religion_etat_et_institutions.md) | Conciles, Réforme, Contre-Réforme, lois fondamentales, fiscalité permanente, Lumières et révolutions | 25 | 1400 – 1800 |
| 6 | [06_militaire_sciences_et_techniques.md](06_militaire_sciences_et_techniques.md) | Armées permanentes, artillerie, fortifications bastionnées, imprimerie, navigation, sciences et vapeur | 20 | 1400 – 1800 |
| 7 | [07_climat_famines_et_epidemies.md](07_climat_famines_et_epidemies.md) | Chocs du Petit Âge glaciaire, éruptions volcaniques, grandes famines, pestes, suette, syphilis et séismes | 21 | 1400 – 1800 |

---

## Correspondance exacte avec le moteur Forge

### 1. Les 12 grandeurs de modificateurs déjà lues (`jeu/data/modificateurs.toml`)

Un modificateur multiplie le taux du moteur par `1 + somme(valeurs)`. Signe **positif = hausse de la grandeur** (ce qui est un **bonus** pour `recolte`, `commerce`, `levee`, `siege`, `natalite`, mais un **malus** pour `mortalite`, `mort_ordinaire`, `departs`, `cout_chantier`, `duree_chantier`).

| Clé moteur | Nom affiché | Effet physique | Bonus | Malus |
|---|---|---|---|---|
| `recolte` | Récolte | Grain récolté chaque jour sur le lieu | `+` (plus de grain) | `−` (moins de grain) |
| `prelevement` | Prélèvement | Part de la récolte prise par le maître | `+` (plus au grenier du maître) | `−` (moins au grenier) |
| `impot` | Impôt | Pièces prises chaque mois à la bourse du lieu | `+` (plus de recettes) | `−` (moins de recettes) |
| `natalite` | Natalité | Naissances d'un lieu nourri, sans dette | `+` (croissance) | `−` (déclin démographique) |
| `mortalite` | Mortalité | Morts de faim d'un lieu endetté | `−` (moins de morts) | `+` (famine plus meurtrière) |
| `mort_ordinaire` | Mort ordinaire | Morts de l'âge, du froid et de la maladie | `−` (meilleure santé) | `+` (froid, épidémie, ravages) |
| `departs` | Départs | Foyers quittant le lieu vers un lieu mieux nourri | `−` (foyers retenus) | `+` (exode, fuite) |
| `cout_chantier` | Coût d'un chantier | Grain payé au bourg par journée de chantier | `−` (chantiers moins chers) | `+` (chantiers plus chers) |
| `duree_chantier` | Durée d'un chantier | Journées demandées par un chantier | `−` (construction plus rapide) | `+` (construction plus lente) |
| `commerce` | Commerce | Volume que portent les frontières d'une cellule | `+` (échanges accrus) | `−` (routes coupées, blocus) |
| `levee` | Levée | Part des habitants mobilisables sous les armes | `+` (armées plus grandes) | `−` (recrutement réduit) |
| `siege` | Tenue d'un siège | Jours de faim endurés avant reddition | `+` (places plus résistantes) | `−` (places vulnérables) |

**Portées admises :** `lieu`, `cellule` (province), `pays`.
**Durées (`duree_jours`) :** `0` si permanent tant que la source tient (ex. institution, technique adoptée), ou nombre de jours (`90`, `180`, `365`, `730`, `1095`, `1825`, `3650`…).

### 2. Les 6 jauges du pays (`jeu/data/jauges.toml`)

| Clé moteur | Nom | Échelle | Rôle |
|---|---|---|---|
| `concorde` | Concorde | `−3` à `+3` | Stabilité intérieure (chaque point baisse `departs` de 5 %) |
| `renom` | Renom | `0` à `100` | Prestige de la maison (chaque point augmente `commerce` de 0,1 %) |
| `droit` | Droit | `0` à `100` | Légitimité du souverain (chaque point au-dessus de 50 augmente `prelevement` de 0,2 %) |
| `plume` | Plume | `0` à `999` | Points d'administration (lois, gestion, amélioration de province) |
| `sceau` | Sceau | `0` à `999` | Points de diplomatie (traités, alliances, mariages) |
| `epee` | Épée | `0` à `999` | Points militaires (guerre, réformes tactiques, levées) |

### 3. Accroches vers les briques existantes ou à venir

Lorsqu'un événement historique agit aussi sur une mécanique déjà livrée hors `modificateurs.toml` ou sur une brique prévue dans [CAP.md](../../CAP.md) et [VISION.md](../VISION.md), l'impact complémentaire est indiqué explicitement entre crochets :

- `[Moteur : peste]` — déclenche ou renforce une vague dans `jeu/sim/peste.py` (`jeu/data/peste.toml`).
- `[Moteur : monnaie]` — agit sur la frappe minière, la teneur métallique ou les flux de `jeu/data/monnaie.toml`.
- `[Moteur : guerre/paix]` — ouvre une revendication (`raisons.py`), une guerre ou une trêve (`paix.toml`).
- `[À venir : alliances]` — modifie les opinions entre puissances, garanties ou coalitions (S7).
- `[À venir : dynastie]` — affecte un mariage, un héritier ou une loi de succession (S6).
- `[À venir : religion]` — fait naître ou se diffuser un courant confessionnel.
- `[À venir : technique]` — débloque un palier technique ou une diffusion par routes commerciales.
- `[À venir : hors-carte]` — modifie les flux commerciaux ou métalliques venus d'outre-mer.

---

## Types d'événements et format de traduction vers `jeu/data/`

Chaque fiche du catalogue indique son **mode d'intégration** :

- **`Étincelle datée`** : fait exogène (climat, séisme, découverte technique, gisement, route océanique) qui s'allume autour de sa date historique à son lieu d'origine, puis se propage selon les règles du monde.
- **`Événement conditionnel`** : crise, réforme, coalition ou guerre civile qui ne se déclenche **que si les conditions du monde sont réunies** (famine, dette, impôt écrasant, voisin hégémonique, succession fragile, diffusion de l'imprimerie), dans la fenêtre d'époque correspondante ou dès que la cause existe.

### Exemple de traduction directe en TOML

Un événement documenté dans ce dossier se transpose directement dans `jeu/data/modificateurs.toml` et `jeu/data/evenements.toml` (ou un futur `jeu/data/rails.toml`) :

```toml
# Dans jeu/data/modificateurs.toml
[modificateurs.imprimerie_diffusee]
nom = "Ateliers d'imprimerie"
grandeur = "commerce"
valeur = 0.08
portee = "cellule"
duree_jours = 0

[modificateurs.censure_des_presses]
nom = "Censure des presses"
grandeur = "departs"
valeur = 0.05
portee = "pays"
duree_jours = 1825

# Dans jeu/data/evenements.toml (ou futur jeu/data/rails.toml)
[evenements.imprimerie_mayence]
nom = "Les presses à caractères mobiles"
dit = "Dans les ateliers du Rhin, on fond désormais des lettres de métal qui impriment en un jour ce que dix copistes écrivaient en un mois."
date_cible = "1450-01-01"
zone = "Saint-Empire (Mayence)"
nature = "etincelle_datee"
delai_jours = 60
par_defaut = "laisser_imprimer"

[[evenements.imprimerie_mayence.choix]]
id = "encourager_les_presses"
nom = "Accorder des privilèges aux imprimeurs"
dit = "les livres et feuilles de prix circulent vite ; les idées neuves aussi"
modificateurs = ["imprimerie_diffusee"]
jauges = { plume = 40, renom = 10, concorde = -1 }

[[evenements.imprimerie_mayence.choix]]
id = "surveiller_les_ateliers"
nom = "Soumettre les presses au contrôle royal"
dit = "la paix des esprits est préservée, au prix d'un essor plus lent"
modificateurs = ["censure_des_presses"]
jauges = { droit = 5, plume = -15 }
```

---

## Repères de calibration macroscopique (mode observateur 1400 → 1800)

Ces ordres de grandeur (niveau 1) servent à juger si une simulation sans joueur garde une Europe vraisemblable sur quatre siècles :

| Grandeur | 1400 | 1500 | 1600 | 1700 | 1800 |
|---|---|---|---|---|---|
| **Population européenne** | ~50–60 M | ~70–80 M | ~85–100 M | ~100–115 M | ~170–190 M |
| **Niveau des prix du grain (indice 100 en 1450)** | ~100–110 | ~100–120 | ~300–500 (Révolution des prix) | ~280–400 (stagnation du XVIIe s.) | ~450–650 (pression démographique) |
| **Armée de campagne d'un grand royaume** | 10 000 – 20 000 | 20 000 – 35 000 | 35 000 – 60 000 | 80 000 – 150 000 | 200 000 – 400 000 (levée en masse) |
| **Pôle commercial dominant** | Italie du Nord, Flandre, Hanse, Levant | Venise, Anvers, Lisbonne | Anvers → Amsterdam, Séville | Amsterdam, Londres | Londres, façade atlantique |
| **Climat dominant** | Frais variable | Relativement doux | Refroidissement fort (Petit Âge glaciaire) | Pic froid (minimum de Maunder, 1693, 1709) | Instable, crise volcanique (Laki 1783) |
