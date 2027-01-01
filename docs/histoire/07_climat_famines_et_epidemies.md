# 07 — Climat, famines, épidémies et catastrophes naturelles (1400 – 1800)

Ce volume réunit les **rails exogènes les plus purs** de Forge. Aucun roi ne décide un hiver polaire, un séisme ou une éruption volcanique : l'événement pose un **choc physique** (baisse de `recolte`, hausse de `mort_ordinaire`, vague dans [peste.toml](../../jeu/data/peste.toml)), et la simulation fait le reste — hausse des prix, faim, exode, ouvertures de greniers, émeutes ou commerce de secours.

---

## I. XVe siècle (1400 – 1499)

### 1437 – 1439 — La Grande Famine d'Europe occidentale (`grande_famine_1437`)
- **Date :** 1437 – 1439 | **Zone :** France, Pays-Bas, Saint-Empire, Angleterre, Écosse | **Type :** Étincelle datée (choc climatique — minimum de Spörer)
- **Déclencheur :** Automne 1437 en Europe du Nord-Ouest et centrale.
- **Texte pour le jeu :** Trois hivers glacials suivis d'étés noyés de pluie pourrissent les blés sur pied des Pyrénées à la mer du Nord. Le prix du pain quintuple, les loups entrent dans les faubourgs de Paris, les paysans abandonnent leurs villages pour les villes et les fièvres emportent les corps affaiblis.
- **Impacts en jeu :**
  - **Choc physique (cellules touchées, 730 j) :** Malus `recolte -35 %`, `mort_ordinaire +25 %`, `departs +25 %`, `natalite -25 %`.
  - **Choix d'État (en complément de `evenements.famine`) :**
    - *Option A — Ouvrir les greniers et importer du blé balte :* Bonus `mortalite -20 %` (365 j), `concorde +1` ; Malus `impot -15 %` (achats d'urgence, 365 j).
    - *Option B — Taxer la sortie des grains (embargo provincial) :* Bonus `departs -10 %` dans la capitale ; Malus `commerce -25 %` (730 j), `concorde -1` dans les provinces déficitaires.

### 1485, 1507, 1517, 1528 et 1551 — Les vagues de la Suette anglaise (`suette_anglaise`)
- **Date :** Août 1485, puis 1507–1508, 1517, 1528–1529 (continent) et 1551 | **Zone :** Angleterre, puis Allemagne, Pays-Bas, Suisse, Scandinavie (1528) | **Type :** Étincelle datée
- **Déclencheur :** Fin d'été humide en Angleterre (et en 1528 sur la mer du Nord).
- **Texte pour le jeu :** Une fièvre inconnue et foudroyante saisit les hommes au matin de sueurs glacées et les emporte parfois avant le soir, frappant aussi bien les grands de la cour que les artisans. Les conseils royaux fuient les capitales, les foires ferment et les ports mettent les navires en quarantaine.
- **Impacts en jeu :**
  - **Provinces touchées (180 j par vague) :** Malus `mort_ordinaire +40 %`, `commerce -25 %`, `levee -15 %`, `concorde -1`.
  - **Option A — Fermer foires et ports touchés :** Malus `commerce -35 %` (120 j) ; réduit la diffusion (`mort_ordinaire` ramenée à `+15 %`).
  - **Option B — Maintenir les marchés ouverts :** `commerce` préservé, mais contagion pleine et risque accru sur la cour et la dynastie `[À venir : dynastie]`.

### 1494 – 1495 — Éruption épidémique de la syphilis (`epidemie_syphilis_1494`)
- **Date :** Hiver 1494 – 1495 | **Zone :** Naples → France, Italie, puis toute l'Europe | **Type :** Étincelle datée
- **Déclencheur :** Campagnes militaires en Italie à la fin du XVe siècle (armée mercenaire internationale).
- **Texte pour le jeu :** Parmi les armées assemblées autour de Naples éclate un mal nouveau, foudroyant et couvert d'ulcères, que les Français nomment « mal de Naples » et les Italiens « mal français ». Ramenée au pays par les mercenaires licenciés, l'épidémie frappe toute l'Europe avant de devenir chronique.
- **Impacts en jeu :**
  - **Provinces et armées traversées (1 095 j) :** Malus `mort_ordinaire +15 %`, `natalite -10 %`, `levee -10 %`, `cout_chantier +5 %` (ouverture d'hôpitaux urbains).

---

## II. XVIe siècle (1500 – 1600)

### 1509 — Séisme de Constantinople (« Petite Apocalypse ») (`seisme_constantinople_1509`)
- **Date :** 14 septembre 1509 | **Zone :** Constantinople / Mer de Marmara / Empire ottoman | **Type :** Étincelle datée
- **Déclencheur :** Septembre 1509 sur la faille de Marmara.
- **Texte pour le jeu :** La terre tremble avec une violence inouïe autour de Constantinople : en moins d'une minute, plus de mille maisons, des centaines de mosquées, des pans entiers de murailles et les aqueducs s'effondrent, tandis qu'une vague balaye les quais. Le sultan mobilise des dizaines de milliers d'ouvriers de tout l'Empire pour relever sa capitale.
- **Impacts en jeu :**
  - **Cellule de Constantinople (730 j) :** Malus `mort_ordinaire +35 %` (180 j), `siege -35 %` (murs fissurés, 730 j), `commerce -30 %` (365 j), `cout_chantier +30 %` (730 j).
  - **Option A — Lancer une reconstruction impériale par levée de bâtisseurs :** Malus `impot +15 %` (taxe extraordinaire, 730 j), `concorde -1` ; Bonus `duree_chantier -25 %` (730 j), `renom +15` (capitale relevée).
  - **Option B — Reconstruire lentement sur les recettes ordinaires :** Pas de taxe extraordinaire, mais `siege -35 %` et `commerce -20 %` durent 1 825 j.

### 1529 – 1531 — Disettes, « Grande Rebeyne » et typhus (`disettes_1529_1531`)
- **Date :** 1529 – 1531 | **Zone :** France (Lyon), Italie, Saint-Empire | **Type :** Étincelle datée
- **Déclencheur :** Pluies incessantes et gelées tardives répétées sur trois saisons.
- **Texte pour le jeu :** Trois années de pluies torrentielles noient les semailles de la vallée du Rhône au Danube. À Lyon, la foule affamée pille les greniers des riches marchands lors de la « Grande Rebeyne », poussant les villes à créer les premières « Aumônes générales » permanentes pour secourir les pauvres.
- **Impacts en jeu :**
  - **Provinces touchées (730 j) :** Malus `recolte -25 %`, `mort_ordinaire +20 %`, `concorde -1`.
  - **Option A — Créer une Aumône générale permanente :** Malus `impot -5 %` (cellules urbaines, permanent) ; Bonus `mortalite -15 %` (permanent), `concorde +1`.
  - **Option B — Réprimer les émeutes frumentaires :** Bonus `droit +5` ; Malus `concorde -2`, `commerce -15 %` (365 j).

### 1531 — Séisme de Lisbonne (`seisme_lisbonne_1531`)
- **Date :** 26 janvier 1531 | **Zone :** Lisbonne / Bas-Tage / Portugal | **Type :** Étincelle datée
- **Déclencheur :** Janvier 1531 dans la vallée du Tage.
- **Texte pour le jeu :** Un violent tremblement de terre suivi d'un raz-de-marée sur le Tage frappe Lisbonne au sommet de son essor maritime. Un tiers des maisons, des entrepôts d'épices et plusieurs églises s'écroulent ; la cour campe sous des tentes pendant des mois tandis que les quais sont déblayés.
- **Impacts en jeu :**
  - **Cellule de Lisbonne (730 j) :** Malus `commerce -30 %` (365 j), `cout_chantier +25 %` (730 j), `mort_ordinaire +25 %` (180 j), `siege -20 %` (365 j).

### 1560 – 1570 — Intensification du Petit Âge glaciaire (« Années maudites ») (`pic_froid_1560_1570`)
- **Date :** 1560 – 1570 | **Zone :** Toute l'Europe (de la Scandinavie à la Méditerranée) | **Type :** Étincelle datée (tendance climatique décennale)
- **Déclencheur :** Refroidissement climatique brutal de la seconde moitié du XVIe siècle.
- **Texte pour le jeu :** Les hivers deviennent si longs et si durs que la Tamise, l'Escaut et le Rhône gèlent, les oliviers meurent en Provence et les glaciers des Alpes descendent jusque dans les villages. Les moissons mûrissent mal et tard : toute l'agriculture européenne entre dans un siècle difficile.
- **Impacts en jeu :**
  - **Europe (3 650 j) :** Malus `recolte -15 %` (zones nordiques et alpines), `recolte -10 %` (zones tempérées), `mort_ordinaire +10 %` (hivers rudes).
  - **Ports de la Baltique et Pays-Bas (commerce du seigle) :** Bonus `commerce +15 %` (forte demande de grain du Nord vers l'Ouest et le Sud, 3 650 j).

### 1563 — Grande peste de Londres (`peste_londres_1563`)
- **Date :** Juin – décembre 1563 | **Zone :** Londres / Angleterre | **Type :** Étincelle datée `[Moteur : peste]`
- **Déclencheur :** Retour de troupes malades depuis le continent (Le Havre) vers une capitale dense.
- **Texte pour le jeu :** Rapportée par la garnison revenue de Normandie, la peste bubonique frappe Londres avec une violence terrible : près d'un habitant sur cinq périt en six mois, la cour quitte la ville pour Windsor et les ateliers drapiers se ferment.
- **Impacts en jeu :**
  - **Cellule de Londres (365 j) :** Déclenche une vague majeure `[Moteur : peste]` ; Malus `mort_ordinaire +45 %` (180 j), `commerce -35 %` (365 j), `impot -20 %` (365 j).

### 1575 – 1577 — Grande peste de Venise et d'Italie du Nord (`peste_venise_1575`)
- **Date :** Été 1575 – juillet 1577 | **Zone :** Venise, Milan, Padoue, Lombardie, Trente | **Type :** Étincelle datée `[Moteur : peste]`
- **Déclencheur :** Contagion venue des routes alpines et adriatiques vers les cités marchandes densément peuplées.
- **Texte pour le jeu :** Malgré les lazarets et les quarantaines sanitaires les plus avancés d'Europe, la peste envahit Venise et Milan. En deux ans, la Sérénissime perd près d'un tiers de sa population — cinquante mille âmes, dont d'innombrables charpentiers de l'Arsenal et tisserands — et ne retrouvera jamais son élan démographique passé.
- **Impacts en jeu :**
  - **Venise et Lombardie (730 j) :** Déclenche vague `[Moteur : peste]` ; Malus `mort_ordinaire +50 %` (365 j), `commerce -35 %` (730 j), `cout_chantier +25 %` (pénurie d'artisans, 1 825 j), `natalite -20 %` (1 095 j).

### 1592 – 1597 — La Grande Famine européenne de la fin du XVIe siècle (`grande_famine_1595`)
- **Date :** 1592 – 1597 (pic en 1595) | **Zone :** France, Grande-Bretagne, Scandinavie, Baltique, Italie, Espagne | **Type :** Étincelle datée majeure
- **Déclencheur :** Suite d'étés froids et pluvieux de 1592 à 1597.
- **Texte pour le jeu :** Quatre récoltes de suite sont détruites par le froid et la pluie dans presque toute l'Europe. De la France aux pays baltes et jusqu'en Italie, les pauvres mangent des racines et de l'écorce ; des jacqueries comme celle des Croquants éclatent, et les navires hollandais chargés de blé polonais entrent pour la première fois en masse en Méditerranée.
- **Impacts en jeu :**
  - **Europe (1 460 j) :** Malus `recolte -30 %` (1 095 j), `mortalite +30 %` (1 095 j), `concorde -1`, `departs +25 %`.
  - **Provinces-Unies et Pologne (exportatrices de grain) :** Bonus `commerce +25 %` (Dantzig et Amsterdam, 1 460 j), `impot +15 %` (1 095 j).

### 1596 – 1602 — La Grande Peste atlantique de Castille (`peste_castille_1596`)
- **Date :** Décembre 1596 – 1602 | **Zone :** Castille / Espagne (de Santander à Séville) | **Type :** Étincelle datée `[Moteur : peste]`
- **Déclencheur :** Navire contaminé débarquant sur la côte cantabrique au sortir de la famine de 1595.
- **Texte pour le jeu :** Entrée par le port de Santander sur une population épuisée par les disettes et les impôts impériaux, la peste traverse toute la Castille jusqu'en Andalousie. Près d'un Castillan sur dix périt en six ans, brisant définitivement la vigueur démographique du cœur de l'Empire espagnol.
- **Impacts en jeu :**
  - **Castille (1 825 j) :** Déclenche vague `[Moteur : peste]` ; Malus `mort_ordinaire +40 %` (1 095 j), `impot -25 %` (3 650 j), `levee -20 %` (3 650 j), `commerce -25 %` (1 825 j).

---

## III. XVIIe siècle : Minimum de Maunder, famines et grandes pestes (1600 – 1700)

### 1600 – 1603 — Éruption du Huaynaputina et Grande Famine de Russie (`huaynaputina_famine_1601`)
- **Date :** 19 février 1600 (éruption au Pérou) ; 1601 – 1603 (famine en Russie et Europe du Nord) | **Zone :** Europe du Nord et Russie | **Type :** Étincelle datée (choc volcanique mondial)
- **Déclencheur :** Février 1600 (voile d'aérosols volcaniques refroidissant l'hémisphère Nord).
- **Texte pour le jeu :** Un voile blanchâtre ternit le soleil durant des mois après une gigantesque éruption volcanique dans les Andes. En Russie, les gelées d'août anéantissent trois récoltes d'affilée : près d'un tiers de la population périt de faim et de froid, précipitant le pays dans le Temps des Troubles.
- **Impacts en jeu :**
  - **Russie et Europe du Nord-Est (1 095 j) :** Malus `recolte -45 %`, `mortalite +45 %`, `mort_ordinaire +35 %`, `departs +35 %`, `concorde -2`.
  - **Europe tempérée (730 j) :** Malus `recolte -15 %`, `commerce -10 %`.

### 1629 – 1631 — Grande Peste de Milan et d'Italie du Nord (`peste_milan_1629`)
- **Date :** Octobre 1629 – 1631 | **Zone :** Lombardie, Piémont, Vénétie, Toscane, Savoie | **Type :** Étincelle datée `[Moteur : peste]`
- **Déclencheur :** Passage des troupes allemandes et françaises en Italie du Nord pendant la guerre de Mantoue.
- **Texte pour le jeu :** Amenée à travers les cols alpins par les armées mercenaires de la guerre de Trente Ans, la peste ravage Milan, Vérone, Venise et la Savoie. Près d'un million de personnes meurent dans le nord de la péninsule, accélérant le déclin industriel italien au profit de l'Europe du Nord.
- **Impacts en jeu :**
  - **Italie du Nord et Savoie (730 j) :** Déclenche vague `[Moteur : peste]` ; Malus `mort_ordinaire +45 %` (540 j), `commerce -35 %` (1 095 j), `impot -20 %` (1 825 j), `natalite -25 %` (1 095 j).

### 1645 – 1715 — Le Minimum de Maunder (paroxysme du Petit Âge glaciaire) (`minimum_maunder`)
- **Date :** 1645 – 1715 | **Zone :** Toute l'Europe | **Type :** Étincelle datée (cycle climatique long)
- **Déclencheur :** Milieu du XVIIe siècle (chute prolongée de l'activité solaire).
- **Texte pour le jeu :** Pendant soixante-dix ans, les taches solaires disparaissent presque du ciel et l'Europe traverse le cœur le plus froid du Petit Âge glaciaire. Les étés raccourcissent, la vigne recule vers le sud, la mer Baltique gèle certains hivers et les mauvaises récoltes fragilisent tous les royaumes d'Ancien Régime.
- **Impacts en jeu :**
  - **Europe (tendance de fond, 7 300 j) :** Malus `recolte -10 %` (Nord et montagnes) et `recolte -5 %` (zones tempérées), `mort_ordinaire +5 %` ; favorise les pays qui adoptent la pomme de terre, le maïs ou l'assolement sans jachère.

### 1665 – 1666 — Grande Peste puis Grand Incendie de Londres (`peste_incendie_londres_1665`)
- **Date :** Été 1665 (peste) et 2 – 6 septembre 1666 (incendie) | **Zone :** Londres / Angleterre | **Type :** Étincelle datée `[Moteur : peste]`
- **Déclencheur :** 1665–1666 dans une métropole en bois surpeuplée.
- **Texte pour le jeu :** Une dernière grande vague de peste emporte cent mille Londoniens en 1665 ; l'année suivante, un feu parti d'une boulangerie dévore en quatre jours treize mille maisons de bois et quatre-vingt-sept églises au cœur de la Cité. Londres renaît en brique et en pierre, mieux assainie et plus sûre contre le feu.
- **Impacts en jeu :**
  - **Choc (1665–1666) :** Malus `mort_ordinaire +45 %` (365 j), `commerce -35 %` (365 j), `cout_chantier +30 %` (730 j).
  - **Option A — Reconstruire en pierre et en brique avec rues élargies :** Malus `impot -15 %` (aides à la reconstruction, 1 095 j) ; Bonus permanent `mort_ordinaire -10 %`, `commerce +15 %` (cellule de Londres, permanent).
  - **Option B — Laisser rebâtir à l'identique en bois :** Reprise plus rapide (`duree_chantier -15 %`, 730 j), mais aucun bonus sanitaire durable.

### 1693 – 1697 — Grandes Famines de France (1693–1694) et du Nord (1695–1697) (`grandes_famines_1693_1697`)
- **Date :** 1693–1694 (France, Savoie, Italie du Nord) et 1695–1697 (Finlande, Estonie, Suède, Écosse) | **Zone :** Europe occidentale et nordique | **Type :** Étincelle datée majeure
- **Déclencheur :** Sommet froid du minimum de Maunder combiné aux guerres européennes (Ligue d'Augsbourg).
- **Texte pour le jeu :** Deux étés sans soleil noyés d'averses anéantissent les blés de France, où meurent plus d'un million trois cent mille personnes, puis frappent la Finlande, l'Estonie et l'Écosse, qui perdent jusqu'au tiers de leurs habitants durant les « années de la grande mort ». Les armées elles-mêmes manquent de pain.
- **Impacts en jeu :**
  - **France, Savoie, Italie du Nord (1693–1694, 730 j) :** Malus `recolte -40 %`, `mortalite +40 %`, `natalite -35 %`, `levee -20 %`, `concorde -2`.
  - **Finlande, Baltique, Écosse (1695–1697, 1 095 j) :** Malus `recolte -45 %`, `mortalite +50 %`, `mort_ordinaire +35 %`, `departs +30 %`.

---

## IV. XVIIIe siècle : Grand Hiver, dernières pestes et séismes (1700 – 1800)

### 1709 — Le « Grand Hiver » (`grand_hiver_1709`)
- **Date :** Janvier – mars 1709 | **Zone :** Toute l'Europe (de la France à l'Ukraine) | **Type :** Étincelle datée majeure
- **Déclencheur :** Janvier 1709 (vague de froid sibérien brutale sur l'ensemble du continent).
- **Texte pour le jeu :** Dans la nuit des Rois, un froid polaire saisit brutalement toute l'Europe : la lagune de Venise et le Rhône gèlent, le vin se fige en glace dans les tonneaux, les blés semés en automne meurent sous terre et les oliviers éclatent. En pleine guerre de Succession d'Espagne et Grande Guerre du Nord, l'Europe frôle la famine générale.
- **Impacts en jeu :**
  - **Toute l'Europe (540 j) :** Malus `recolte -45 %` (première année), `mort_ordinaire +30 %` (180 j), `mortalite +35 %` (365 j), `levee -20 %` (365 j), `commerce -25 %` (ports et fleuves pris par les glaces, 180 j).
  - **Option A — Re-semer d'urgence en orge et ouvrager les greniers royaux :** Malus `impot -15 %` (365 j) ; ramène le malus de `recolte` à `-20 %` et limite la perte de `concorde`.
  - **Option B — Maintenir la priorité aux armées en campagne :** Bonus `levee +10 %` maintenu, mais Malus `concorde -2`, `mortalite +45 %`.

### 1720 – 1722 — La Peste de Marseille (`peste_marseille_1720`)
- **Date :** Mai 1720 – 1722 | **Zone :** Marseille / Provence | **Type :** Étincelle datée `[Moteur : peste]`
- **Déclencheur :** Navire marchand contournant la quarantaine sanitaire au retour du Levant (*Grand-Saint-Antoine*).
- **Texte pour le jeu :** Pour ne pas manquer la foire de Beaucaire, des notables font décharger trop tôt les soieries d'un navire revenu du Levant. La peste s'abat aussitôt sur Marseille et la Provence, tuant près de cent mille personnes ; l'État érige un « mur de la peste » gardé par l'armée pour sauver le reste du royaume.
- **Impacts en jeu :**
  - **Provence (730 j) :** Déclenche vague `[Moteur : peste]` ; Malus `mort_ordinaire +50 %` (365 j), `commerce -45 %` (730 j).
  - **Option A — Ériger un cordon sanitaire armé (Mur de la peste) :** Malus `recolte -10 %` et `commerce -20 %` sur les provinces voisines (365 j) ; stoppe la contagion hors de Provence et confère `plume +15`.
  - **Option B — Refuser le blocus pour préserver les foires :** La peste se propage dans tout le royaume `[Moteur : peste]`.

### 1755 — Le tremblement de terre de Lisbonne (`seisme_lisbonne_1755`)
- **Date :** 1er novembre 1755 | **Zone :** Lisbonne / Algarve / côtes atlantiques du Maroc | **Type :** Étincelle datée majeure
- **Déclencheur :** 1er novembre 1755 (faille Açores–Gibraltar).
- **Texte pour le jeu :** Le matin de la Toussaint, un séisme gigantesque suivi d'un tsunami et de cinq jours d'incendies anéantit Lisbonne, tuant des dizaines de milliers d'habitants et détruisant le palais royal, l'opéra et les entrepôts coloniaux. Le marquis de Pombal saisit la tragédie pour rebâtir une capitale moderne antisismique et renforcer l'État.
- **Impacts en jeu :**
  - **Portugal (Lisbonne et Algarve) :** Malus `mort_ordinaire +45 %` (180 j), `commerce -45 %` (730 j), `cout_chantier +35 %` (1 095 j), `siege -30 %` (730 j).
  - **Option A — Plan de reconstruction moderne et centralisation (voie Pombal) :** Malus `impot -15 %` (3 ans de travaux, 1 095 j) ; Bonus durable `cout_chantier -10 %` (construction standardisée en cage de bois antisismique, permanent), `commerce +20 %` (Lisbonne rebâtie, permanent), `plume +30`, `droit +15`.
  - **Option B — Laisser la reconstruction aux initiatives privées :** Pas de dépense publique ; récupération lente (`commerce -20 %` pendant 3 650 j).

### 1770 – 1772 — Grande Famine de Bohême et Peste de Moscou (`famine_boheme_peste_moscou_1771`)
- **Date :** 1770–1772 (Europe centrale) et septembre 1771 (Moscou) | **Zone :** Bohême, Saxe, Silésie ; Moscou / Russie | **Type :** Étincelle datée `[Moteur : peste]`
- **Déclencheur :** Pluies froides en Europe centrale + retour d'armées de la guerre russo-turque vers Moscou.
- **Texte pour le jeu :** Deux récoltes ruinées frappent durement la Bohême et la Saxe — accélérant partout l'adoption forcée de la pomme de terre — tandis qu'à Moscou une terrible épidémie de peste venue du front ottoman déclenche une émeute sanglante contre les mesures de quarantaine.
- **Impacts en jeu :**
  - **Bohême / Saxe (730 j) :** Malus `recolte -30 %`, `mortalite +30 %`, `departs +20 %` ; Bonus ultérieur si diffusion imposée de la pomme de terre : `recolte +15 %` (permanent).
  - **Moscou (365 j) :** Déclenche vague `[Moteur : peste]` ; Malus `mort_ordinaire +45 %`, `concorde -2`, `commerce -30 %`.

### 1783 – 1785 — Éruption du Laki et crise climatique pré-révolutionnaire (`eruption_laki_1783`)
- **Date :** 8 juin 1783 – février 1784 (effets jusqu'en 1788) | **Zone :** Islande → toute l'Europe occidentale et du Nord | **Type :** Étincelle datée majeure
- **Déclencheur :** Juin 1783 (fissure volcanique du Laki en Islande).
- **Texte pour le jeu :** Pendant huit mois, les cratères du Laki en Islande crachent un immense nuage de soufre qui recouvre toute l'Europe d'un brouillard sec et rougeâtre. Les pluies acides brûlent les pâturages, des hivers terribles et des orages de grêle (comme en juillet 1788 en France) brisent les récoltes et allument les émeutes du pain qui mènent aux révolutions.
- **Impacts en jeu :**
  - **Europe occidentale et du Nord (1 095 j) :** Malus `recolte -30 %` (1 095 j), `mort_ordinaire +20 %` (brumes toxiques et hivers, 730 j), `concorde -2`, `departs +15 %`.
  - **Option A — Suspendre taxes sur les grains et subventionner le pain :** Malus `impot -20 %` (730 j) ; Bonus `concorde +1`, `mortalite -15 %` (730 j).
  - **Option B — Maintenir la fiscalité entière pour honorer la dette :** Bonus `impot +0 %`, mais Malus `concorde -2` supplémentaire (risque immédiat de crise révolutionnaire).
