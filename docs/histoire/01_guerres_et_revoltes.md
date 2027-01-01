# 01 — Guerres, batailles et révoltes (1400 – 1800)

Chaque entrée de ce volume fournit un **fait historique (niveau 1)**, son **texte explicatif prêt à afficher en jeu**, et ses **impacts (bonus et malus, niveau 2)** calibrés sur [modificateurs.toml](../../jeu/data/modificateurs.toml) et [jauges.toml](../../jeu/data/jauges.toml). Conformément au principe 5 de [VISION.md](../VISION.md), aucun événement n'impose l'issue d'une guerre : il déclenche un conflit, une révolte, un siège ou un arbitrage dont le monde calcule seul le résultat.

---

## I. XVe siècle (1400 – 1494)

### 1400 — Soulèvement d'Owain Glyndŵr (`revolte_glyndwr`)
- **Date :** 16 septembre 1400 – 1415 | **Zone :** Pays de Galles / Angleterre | **Type :** Événement conditionnel
- **Déclencheur :** Couronne anglaise récemment contestée (`droit < 65`) ou impôt lourd sur les provinces galloises.
- **Texte pour le jeu :** Des seigneurs gallois se sont rassemblés autour d'Owain Glyndŵr et l'ont proclamé prince de Galles. Les garnisons anglaises des marches sont harcelées dans les vallées, les impôts ne rentrent plus et des émissaires cherchent déjà l'appui de la France et de l'Écosse.
- **Impacts en jeu :**
  - **Option A — Lancer une campagne de répression :** Malus `impot -30 %` (cellules galloises, 1 095 j), `commerce -20 %` (cellules galloises, 730 j), `concorde -1` ; Bonus `epee +20`, `droit +5` `[Moteur : guerre/paix — soulèvement armé]`.
  - **Option B — Négocier des franchises locales :** Malus `prelevement -20 %` et `impot -25 %` (cellules galloises, 1 825 j), `renom -8` ; Bonus `departs -10 %`, `concorde +1`.

### 1402 — Le choc d'Ankara et l'Interrègne ottoman (`choc_ankara`)
- **Date :** 28 juillet 1402 | **Zone :** Anatolie / Empire ottoman / Balkans | **Type :** Étincelle datée (choc venu de l'Est)
- **Déclencheur :** 1402 en Anatolie orientale (incursion timouride venue du hors-carte oriental).
- **Texte pour le jeu :** Une immense armée venue d'Asie centrale sous la bannière de Tamerlan a déferlé sur l'Anatolie et écrasé l'ost du sultan près d'Ankara. Les émirs soumis relèvent la tête, les fils du sultan se disputent les provinces et les places chrétiennes des Balkans reprennent souffle pour quelques années.
- **Impacts en jeu :**
  - **Pour le sultanat ottoman :** Malus `levee -30 %` (pays, 1 825 j), `impot -25 %` (pays, 1 460 j), `recolte -15 %` (Anatolie, 730 j), `concorde -2`, `droit -25` `[À venir : dynastie — guerre civile de succession]`.
  - **Pour Byzance et les principautés balkaniques :** Bonus `siege +20 %` (pays, 1 095 j), `sceau +25`, `renom +10`.

### 1407 — Assassinat de Louis d'Orléans : Armagnacs contre Bourguignons (`guerre_armagnacs_bourguignons`)
- **Date :** 23 novembre 1407 | **Zone :** France / Bourgogne / Orléans | **Type :** Événement conditionnel
- **Déclencheur :** Souverain affaibli (`droit < 55`) avec au moins deux grands vassaux rivaux.
- **Texte pour le jeu :** Le frère du roi a été abattu en pleine rue de Paris sur l'ordre d'un duc rival. La cour se scinde en deux factions irréconciliables qui lèvent leurs hommes, bloquent les routes du royaume et n'hésitent plus à négocier avec l'étranger pour s'emparer du conseil royal.
- **Impacts en jeu :**
  - **Option A — Soutenir la faction loyaliste :** Malus `concorde -2`, `commerce -15 %` (pays, 1 460 j), `departs +10 %` (cellules frontalières, 1 095 j) ; Bonus `levee +15 %` (pays, 730 j), `droit +10`.
  - **Option B — Acheter une trêve entre princes :** Malus `impot -20 %` (pays, 1 095 j), `droit -10` ; Bonus `concorde +1`, `sceau +20`.

### 1410 — Bataille de Grunwald (Tannenberg) (`choc_grunwald`)
- **Date :** 15 juillet 1410 | **Zone :** Prusse / Pologne / Lituanie / Ordre teutonique | **Type :** Événement conditionnel
- **Déclencheur :** Guerre entre Pologne-Lituanie et Ordre teutonique ; bataille majeure perdue par l'Ordre.
- **Texte pour le jeu :** Sur les champs de Grunwald, la chevalerie de l'Ordre teutonique a été brisée par les armées unies de Pologne et de Lituanie. Les forteresses de Prusse tiennent encore derrière leurs murs de brique, mais les caisses de l'Ordre sont vides et ses villes marchandes supportent mal les nouvelles taxes de guerre.
- **Impacts en jeu :**
  - **Camp vainqueur :** Bonus `renom +20`, `epee +30`, `commerce +10 %` (cellules frontalières, 1 825 j).
  - **Camp vaincu :** Malus `levee -25 %` (pays, 1 825 j), `impot +15 %` mais `concorde -1`, `droit -15`, `renom -20`.

### 1415 — Bataille d'Azincourt et reprise de la guerre de Cent Ans (`campagne_azincourt`)
- **Date :** 25 octobre 1415 | **Zone :** Normandie / Picardie / France / Angleterre | **Type :** Événement conditionnel
- **Déclencheur :** Rupture de la trêve franco-anglaise alors que la France est divisée (`concorde <= 0`).
- **Texte pour le jeu :** Profitant des querelles de la cour de France, le roi d'Angleterre a débarqué en Normandie avec des archers aguerris et une artillerie de siège. Sur un champ détrempé par la pluie, la fleur de la chevalerie française a été fauchée, rouvrant une guerre d'occupation sur tout le nord du royaume.
- **Impacts en jeu :**
  - **Pour l'envahisseur :** Bonus `levee +10 %` (pays, 1 095 j), `renom +15`, `epee +25` `[Moteur : guerre/paix — revendications en Normandie]`.
  - **Pour le royaume envahi :** Malus `levee -20 %` (pays, 1 095 j), `recolte -10 %` (cellules occupées, 730 j), `concorde -1`, `droit -10` ; Bonus en réaction défensive `siege +15 %` (places non prises, 730 j).

### 1419 — Les guerres hussites en Bohême (`guerres_hussites`)
- **Date :** 30 juillet 1419 – 1434 | **Zone :** Bohême / Saint-Empire / Hongrie | **Type :** Événement conditionnel
- **Déclencheur :** Après la condamnation de Jan Hus (1415) ; soulèvement à Prague.
- **Texte pour le jeu :** Après le bûcher de Jan Hus à Constance, Prague s'est soulevée et a jeté les conseillers royaux par les fenêtres de l'hôtel de ville. Des armées de paysans, d'artisans et de petits nobles retranchés derrière des forteresses de chariots et des canons légers repoussent les croisades impériales.
- **Impacts en jeu :**
  - **Bohême (option A — Défendre les articles de Prague) :** Bonus `levee +30 %` (pays, 1 825 j), `siege +20 %` (pays, 1 825 j), `epee +30` ; Malus `commerce -25 %` (pays, 1 825 j), `recolte -10 %` (zones de guerre, 1 095 j) `[À venir : religion]`.
  - **Bohême (option B — Chercher un compromis avec l'Empereur) :** Bonus `commerce +10 %`, `sceau +25` ; Malus `concorde -2`, `droit -15`.

### 1429 — Levée du siège d'Orléans (`sursaut_orleans`)
- **Date :** 8 mai 1429 | **Zone :** Orléanais / France | **Type :** Événement conditionnel
- **Déclencheur :** Royaume en guerre défensive avec au moins un tiers de ses provinces occupées et un siège en cours sur une place majeure.
- **Texte pour le jeu :** Une jeune paysanne venue des marches de Lorraine a galvanisé les capitaines et rompu le blocus d'Orléans en quelques jours d'assauts furieux. Le peuple des villes et des campagnes reprend espoir ; la route du sacre se rouvre et les garnisons ennemies doutent de leur prise.
- **Impacts en jeu :**
  - **Option A — Pousser vers le sacre et l'offensive :** Bonus `levee +20 %` (pays, 1 095 j), `siege +15 %` (pays, 1 095 j), `droit +20`, `renom +15`, `concorde +1` ; Malus `prelevement +10 %` temporaire sur les terres fidèles (coût de campagne, 365 j).
  - **Option B — Consolider la Loire et traiter :** Bonus `recolte +5 %` (cellules épargnées, 730 j), `sceau +20` ; Malus `renom -10`.

### 1442 — Conquête de Naples par Alphonse V d'Aragon (`conquete_naples_aragon`)
- **Date :** 2 juin 1442 | **Zone :** Naples / Sicile / Aragon / Anjou | **Type :** Événement conditionnel
- **Déclencheur :** Rivalité dynastique Aragon–Anjou sur le royaume de Naples.
- **Texte pour le jeu :** Après des années de guerre navale et de sièges, le roi d'Aragon est entré dans Naples par un aqueduc souterrain et y transporte sa cour. Un vaste ensemble aragonais contrôle désormais la Méditerranée occidentale, attisant la rivalité de la France et l'inquiétude des cités italiennes.
- **Impacts en jeu :**
  - **Aragon / Naples :** Bonus `commerce +15 %` (Naples et Sicile, 1 825 j), `renom +15`, `sceau +20` ; Malus `impot -10 %` en Aragon (absentéisme de la cour, 1 095 j) `[Moteur : guerre/paix — revendications angevines/françaises]`.

### 1443 — La résistance de Skanderbeg en Albanie (`resistance_skanderbeg`)
- **Date :** Novembre 1443 – 1468 | **Zone :** Albanie / Balkans / Ottomans | **Type :** Événement conditionnel
- **Déclencheur :** Pression ottomane dans les Balkans occidentaux.
- **Texte pour le jeu :** Georges Castriote, dit Skanderbeg, a quitté l'armée du sultan, repris la forteresse de Krujë et uni les clans albanais dans la Ligue de Lezhë. Dans ces montagnes escarpées, une petite armée mobile brise chaque été les colonnes d'invasion venues d'Andrinople.
- **Impacts en jeu :**
  - **Albanie / défenseurs des montagnes :** Bonus `siege +35 %` (cellules albanaises, 3 650 j), `levee +25 %` (cellules albanaises, 3 650 j), `renom +15`, `epee +25` ; Malus `recolte -15 %` (terres brûlées par la guerre, 1 825 j).
  - **Empire ottoman :** Malus `duree_chantier +10 %` et ponction militaire en Roumélie (`levee -5 %`, 1 095 j).

### 1444 — Croisade et bataille de Varna (`croisade_varna`)
- **Date :** 10 novembre 1444 | **Zone :** Bulgarie / Mer Noire / Hongrie / Pologne / Ottomans | **Type :** Événement conditionnel
- **Déclencheur :** Coalition chrétienne contre l'Empire ottoman dans les Balkans.
- **Texte pour le jeu :** Une grande croisade regroupant Hongrois, Polonais, Valaques et croisés d'Occident a rompu la trêve pour rejeter les Ottomans hors d'Europe, mais le sultan Mourad II a repassé les détroits et écrasé l'armée chrétienne à Varna. Les Balkans restent durablement sous le croissant.
- **Impacts en jeu :**
  - **Ottomans :** Bonus `renom +20`, `droit +10`, `siege +10 %` (Balkans, 1 825 j), `epee +25`.
  - **Coalition vaincue :** Malus `concorde -1`, `droit -15`, `levee -15 %` (pays, 1 095 j).

### 1453 — Chute de Constantinople (`chute_constantinople`)
- **Date :** 29 mai 1453 | **Zone :** Constantinople / Détroits / Méditerranée orientale | **Type :** Événement conditionnel (étincelle majeure si la ville tombe)
- **Déclencheur :** Prise de Constantinople par une puissance musulmane, ou siège prolongé au milieu du XVe siècle.
- **Texte pour le jeu :** Après cinquante-trois jours de bombardement par des canons géants, la muraille de Théodose a cédé. L'Empire romain d'Orient s'éteint, la ville devient la nouvelle capitale impériale ottomane sur les deux rives du Bosphore, tandis que savants grecs et marchands latins fuient vers l'Italie.
- **Impacts en jeu :**
  - **Pour le conquérant :** Bonus `commerce +25 %` (cellule de Constantinople, 0 — permanent), `impot +15 %` (cellule, 1 825 j), `renom +30`, `droit +15`, `epee +30` ; Malus `cout_chantier +15 %` temporaire (reconstruction, 730 j).
  - **Pour l'Italie (afflux d'érudits) :** Bonus `plume +25`, `renom +10` `[À venir : technique — essor humaniste]`.
  - **Pour Venise et Gênes :** Malus `commerce -15 %` (mer Noire et Levant, 1 825 j).

### 1453 — Bataille de Castillon et fin de la guerre de Cent Ans (`fin_guerre_cent_ans`)
- **Date :** 17 juillet 1453 | **Zone :** Guyenne / France / Angleterre | **Type :** Événement conditionnel
- **Déclencheur :** Reconquête de la Guyenne ; artillerie de campagne active.
- **Texte pour le jeu :** Devant le camp retranché de Castillon, trois cents bouches à feu françaises ont brisé la charge des troupes anglo-gasconnes. Après plus d'un siècle de chevauchées et de trêves, la couronne d'Angleterre perd ses derniers grands fiefs du continent et se replie sur son île.
- **Impacts en jeu :**
  - **France :** Bonus `recolte +10 %` (reconstruction des campagnes, 1 825 j), `natalite +10 %` (pays, 1 825 j), `concorde +1`, `renom +20`.
  - **Angleterre :** Malus `concorde -2`, `droit -20`, `renom -15` (ouvre le risque de guerre civile dynastique).

### 1454 — Guerre de Treize Ans et révolte des villes prussiennes (`guerre_treize_ans`)
- **Date :** 1454 – 1466 | **Zone :** Prusse / Dantzig / Pologne / Ordre teutonique | **Type :** Événement conditionnel
- **Déclencheur :** Impôt élevé sur des bourgs marchands prussiens tenus par l'Ordre teutonique.
- **Texte pour le jeu :** Excédées par les taxes et l'autoritarisme des chevaliers teutoniques, les riches cités de la Confédération prussienne — Dantzig, Thorn, Elbing — se sont soulevées et ont offert leur hommage au roi de Pologne. Une longue guerre de sièges et de mercenaires s'engage pour l'embouchure de la Vistule.
- **Impacts en jeu :**
  - **Option A (Ordre) — Écraser la ligue urbaine :** Malus `commerce -25 %` (Prusse, 1 825 j), `impot -20 %` (Prusse, 1 825 j), `concorde -1` ; Bonus `levee +15 %` (pays, 1 095 j).
  - **Option B (Pologne) — Soutenir les villes prussiennes :** Bonus `commerce +20 %` (cellules côtières obtenues, 3 650 j), `sceau +20` ; Malus `impot -10 %` temporaire (privilèges accordés aux villes, 1 825 j).

### 1455 — Guerre des Deux-Roses (`guerre_deux_roses`)
- **Date :** 22 mai 1455 – 22 août 1485 | **Zone :** Angleterre | **Type :** Événement conditionnel
- **Déclencheur :** Angleterre affaiblie après défaite extérieure ou souverain de faible légitimité (`droit < 45`).
- **Texte pour le jeu :** Les maisons rivales d'York et de Lancastre se disputent la couronne d'Angleterre à coups de batailles sanglantes et d'exécutions politiques. La haute noblesse s'entre-déchire sur les champs de Towton, Barnet et Bosworth, mais les campagnes et le commerce lainier résistent mieux que les barons.
- **Impacts en jeu :**
  - **Pendant la crise (1 825 j) :** Malus `concorde -2`, `droit -20`, `levee -15 %` (saignée nobiliaire), `prelevement -15 %` (pays).
  - **À l'issue (avènement d'une dynastie unificatrice, modèle Tudor 1485) :** Bonus `concorde +2`, `impot +15 %` (centralisation sur une noblesse affaiblie, 3 650 j), `droit +20`.

### 1456 — Siège de Belgrade (`siege_belgrade_1456`)
- **Date :** 4 – 22 juillet 1456 | **Zone :** Belgrade / Danube / Hongrie / Ottomans | **Type :** Événement conditionnel
- **Déclencheur :** Offensive ottomane sur la frontière du Danube.
- **Texte pour le jeu :** Mehmed le Conquérant a amené sa flotte fluviale et ses grands canons devant Belgrade, clé de la plaine hongroise. Malgré la disproportion des forces, Jean Hunyadi et des milliers de volontaires brisent le blocus sur le Danube et repoussent l'assaut turc dans une mêlée furieuse.
- **Impacts en jeu :**
  - **Défenseur victorieux (Hongrie) :** Bonus `siege +25 %` (cellules frontalières, 3 650 j), `renom +20`, `droit +10`, `epee +25`.
  - **Assiégeant repoussé :** Malus `renom -10`, `mort_ordinaire +15 %` (épidémie dans le camp de siège, 180 j).

### 1465 — La Ligue du Bien public (`ligue_bien_public`)
- **Date :** Mars – octobre 1465 | **Zone :** France / Bourgogne / Bretagne / Berry | **Type :** Événement conditionnel
- **Déclencheur :** Centralisation fiscale rapide d'un royaume féodal comportant plusieurs grands vassaux puissants.
- **Texte pour le jeu :** Sous le prétexte de défendre le « bien public » et de soulager le peuple des impôts, les plus grands princes du royaume se sont ligués contre la couronne. Ils réclament le maintien de leurs apanages, de leurs justices et de leurs pensions.
- **Impacts en jeu :**
  - **Option A — Combattre la coalition princière :** Malus `concorde -1`, `recolte -10 %` (Île-de-France et zones de passage, 365 j) ; Bonus `droit +15`, `impot +10 %` (pays, 1 825 j si tenue).
  - **Option B — Céder des pensions pour diviser les princes :** Malus `impot -15 %` (pays, 1 095 j), `renom -10` ; Bonus `concorde +1`, `sceau +25`.

### 1475 — Bataille de Vaslui (`bataille_vaslui`)
- **Date :** 10 janvier 1475 | **Zone :** Moldavie / Balkans / Ottomans | **Type :** Événement conditionnel
- **Déclencheur :** Invasion d'une petite principauté danubienne qui applique la terre brûlée.
- **Texte pour le jeu :** Le prince de Moldavie Étienne le Grand a vidé ses villages, incendié les réserves sur la route de l'envahisseur et attiré l'armée ottomane dans une vallée marécageuse noyée de brouillard. Ses paysans-soldats et quelques canons y infligent au sultan une défaite retentissante.
- **Impacts en jeu :**
  - **Option A (Défenseur) — Pratiquer la terre brûlée :** Malus `recolte -25 %` (cellules frontalières, 365 j), `departs +15 %` (365 j) ; Bonus `siege +25 %`, `levee +20 %` (730 j), `renom +20`, `epee +25`.
  - **Option B — Livrer bataille en plaine :** Aucune destruction agricole préalable, mais perte de l'avantage défensif (`siege +0 %`).

### 1476 – 1477 — Guerres de Bourgogne : Grandson, Morat et Nancy (`chute_bourgogne`)
- **Date :** 2 mars 1476, 22 juin 1476 et 5 janvier 1477 | **Zone :** Bourgogne / Suisse / Lorraine / Pays-Bas | **Type :** Événement conditionnel
- **Déclencheur :** Expansion rapide d'un État bourguignon entre France et Saint-Empire contre les cantons suisses et la Lorraine.
- **Texte pour le jeu :** En voulant joindre ses terres de Bourgogne à ses riches provinces des Pays-Bas, Charles le Téméraire s'est heurté aux carrés de piquiers suisses. Écrasé à Grandson puis à Morat, il tombe devant Nancy dans la neige de janvier. Son État, sans fils pour l'hériter, devient la proie de la France et des Habsbourg.
- **Impacts en jeu :**
  - **Cantons suisses :** Bonus `levee +20 %` (pays, 3 650 j), `renom +25`, `epee +30` (réputation mercenaire européenne).
  - **État bourguignon (si chute du duc sans héritier mâle) :** Malus `concorde -2`, `droit -30`, `levee -25 %` (1 825 j) `[À venir : dynastie — partage successoral]`.

### 1478 — Conjuration des Pazzi (`conjuration_pazzi`)
- **Date :** 26 avril 1478 | **Zone :** Florence / États de l'Église | **Type :** Événement conditionnel
- **Déclencheur :** Cité marchande dominée par une famille bancaire rivale d'une puissance voisine.
- **Texte pour le jeu :** En pleine messe à la cathédrale de Florence, des conjurés soutenus par une banque rivale et par Rome ont frappé les frères Médicis à coups de poignard. Le peuple de la cité prend les armes contre les assassins, mais une guerre ouverte menace aussitôt la Toscane.
- **Impacts en jeu :**
  - **Option A — Répression sévère des conjurés :** Bonus `droit +15`, `impot +10 %` (cellule, 730 j) ; Malus `commerce -15 %` (rupture avec Rome/Naples, 730 j), `concorde -1`.
  - **Option B — Apaisement diplomatique :** Bonus `sceau +25`, `commerce +5 %` (730 j) ; Malus `droit -10`, `renom -5`.

### 1480 — Grande halte sur l'Ougra (`fin_tribut_horde`)
- **Date :** Octobre – novembre 1480 | **Zone :** Moscovie / Horde d'Or | **Type :** Événement conditionnel
- **Déclencheur :** Principauté vassale devenue assez forte pour refuser le tribut annuel à son suzerain steppique.
- **Texte pour le jeu :** Le grand-prince de Moscou a déchiré la charte de soumission et refusé de payer le tribut au khan. Face à face sur les deux rives de la rivière Ougra, les cavaliers tatars n'osent pas forcer le passage devant les couleuvrines russes et se retirent aux premières gelées.
- **Impacts en jeu :**
  - **Moscovie :** Bonus `impot +15 %` (pays, 0 — fin du tribut), `renom +20`, `droit +20`, `plume +20`.
  - **Horde d'Or :** Malus `impot -20 %` (pays, 1 825 j), `renom -20`, `concorde -1`.

### 1492 — Chute de Grenade et fin de la Reconquista (`chute_grenade`)
- **Date :** 2 janvier 1492 | **Zone :** Grenade / Castille / Aragon | **Type :** Événement conditionnel
- **Déclencheur :** Siège final du dernier bastion musulman de la péninsule Ibérique.
- **Texte pour le jeu :** Après dix ans de sièges méthodiques à l'artillerie, l'émir Boabdil a remis les clés de l'Alhambra aux Rois catholiques. Huit siècles de présence politique musulmane en Ibérie s'achèvent ; la couronne de Castille se retrouve libre de tourner ses forces vers l'Atlantique et la Méditerranée.
- **Impacts en jeu :**
  - **Option A — Respecter les capitulations de Grenade :** Bonus `recolte +10 %` et `commerce +10 %` (cellule de Grenade, 3 650 j), `concorde +1`, `renom +25`.
  - **Option B — Imposer la conversion et la fiscalité castillane :** Bonus `impot +15 %` (Grenade, 1 825 j), `droit +10` ; Malus `departs +25 %` (Grenade, 1 825 j), `recolte -15 %` (1 825 j), `concorde -1`.

---

## II. XVIe siècle (1494 – 1600)

### 1494 — Ouverture des Guerres d'Italie (`debut_guerres_italie`)
- **Date :** Septembre 1494 – 1559 | **Zone :** Italie / France / Espagne / Saint-Empire | **Type :** Événement conditionnel
- **Déclencheur :** Grande monarchie occidentale en paix intérieure revendiquant Naples ou Milan alors que la Ligue italique est fissurée.
- **Texte pour le jeu :** Une armée royale dotée de canons de bronze mobiles sur affûts à roues a franchi les Alpes pour faire valoir ses droits sur Naples. Les forteresses médiévales italiennes tombent en quelques heures, rompant quarante ans d'équilibre et ouvrant un demi-siècle de guerres européennes en Italie.
- **Impacts en jeu :**
  - **Puissance intervenante :** Bonus `siege -20 %` chez les places sans fortifications modernes `[Moteur : guerre/paix]`, `epee +25`, `renom +15` ; Malus `impot -10 %` (drain de campagne lointaine, 1 095 j).
  - **Cités italiennes :** Malus `recolte -10 %` et `commerce -15 %` (zones traversées, 1 095 j), `cout_chantier +15 %` (urgence de fortifier, 1 825 j).

### 1499 — Guerre de Souabe (`guerre_souabe`)
- **Date :** Janvier – septembre 1499 | **Zone :** Confédération suisse / Souabe / Saint-Empire | **Type :** Événement conditionnel
- **Déclencheur :** Tentative d'imposer l'impôt et la justice impériale (`Reichsreform`) aux cantons suisses.
- **Texte pour le jeu :** Les cantons suisses ont refusé de payer le nouvel impôt de l'Empire et de se soumettre au tribunal impérial. Des Alpes au Rhin, la guerre éclate entre les milices confédérées et les lansquenets de la Ligue de Souabe ; la victoire suisse à Dornach consacre leur autonomie de fait.
- **Impacts en jeu :**
  - **Confédération suisse :** Bonus `impot +10 %` (exemption impériale, permanent), `levee +15 %` (pays, 1 825 j), `renom +15`, `concorde +1`.
  - **Saint-Empire :** Malus `renom -10`, `droit -5`.

### 1509 — Bataille navale de Diu (`bataille_diu`)
- **Date :** 2 – 3 février 1509 | **Zone :** Hors-carte (Océan Indien) → Portugal / Mamelouks / Venise | **Type :** Étincelle datée (si route du Cap ouverte)
- **Déclencheur :** Expansion portugaise dans l'océan Indien au début du XVIe siècle.
- **Texte pour le jeu :** Au large des côtes de l'Inde, les caraques lourdement artillées du Portugal ont détruit la flotte coalisée des Mamelouks et des princes de l'océan Indien. Les vaisseaux européens imposent désormais des sauf-conduits armés sur la mer d'Oman, asphyxiant les ports de la mer Rouge et les comptoirs d'Alexandrie.
- **Impacts en jeu :**
  - **Portugal (et puissances tenant la route du Cap) :** Bonus `commerce +25 %` (Lisbonne, 3 650 j), `impot +15 %` (pays, 1 825 j), `renom +20` `[À venir : hors-carte]`.
  - **Mamelouks et Venise :** Malus `commerce -20 %` (Alexandrie et Venise, 3 650 j), `impot -15 %` (Mamelouks, 1 825 j).

### 1513 — Bataille de Flodden Field (`bataille_flodden`)
- **Date :** 9 septembre 1513 | **Zone :** Écosse / Angleterre | **Type :** Événement conditionnel
- **Déclencheur :** Activation de la Vieille Alliance franco-écossaise lors d'une guerre anglo-française.
- **Texte pour le jeu :** Tandis que le roi d'Angleterre combat en France, l'armée écossaise franchit la frontière pour honorer la Vieille Alliance. Sur les collines de Flodden, les hallebardes anglaises disloquent les longues piques écossaises : le roi Jacques IV et la fleur de la noblesse d'Écosse restent sur le terrain.
- **Impacts en jeu :**
  - **Écosse (en cas de défaite majeure) :** Malus `levee -30 %` (pays, 1 825 j), `droit -20`, `concorde -1`.
  - **Angleterre :** Bonus `renom +15`, `epee +20`, `siege +10 %` (frontière nord, 1 095 j).

### 1516 – 1517 — Conquête ottomane du Sultanat mamelouk (`chute_mamelouks`)
- **Date :** 24 août 1516 (Marj Dabiq) et 22 janvier 1517 (Ridaniya) | **Zone :** Syrie / Égypte / Ottomans / Mamelouks | **Type :** Événement conditionnel
- **Déclencheur :** Confrontation armée entre un Empire ottoman doté d'arquebuses/artillerie et un sultanat mamelouk affaibli financièrement.
- **Texte pour le jeu :** En quelques mois foudroyants, les arquebusiers janissaires et l'artillerie de campagne du sultan Sélim Ier ont balayé la cavalerie mamelouke en Syrie puis devant Le Caire. L'Égypte, grenier à blé du Nil, et les routes de la mer Rouge basculent dans l'orbite de Constantinople.
- **Impacts en jeu :**
  - **Empire ottoman :** Bonus `recolte +10 %` (accès au grain du Nil via convois, 3 650 j), `commerce +20 %` (Méditerranée orientale, 3 650 j), `droit +25`, `renom +25`.
  - **Mamelouks :** Malus `droit -30`, `levee -30 %` (pays, 1 825 j), `concorde -2`.

### 1520 — Révolte des Comuneros de Castille (`revolte_comuneros`)
- **Date :** Mai 1520 – avril 1521 | **Zone :** Castille (Tolède, Ségovie, Valladolid) | **Type :** Événement conditionnel
- **Déclencheur :** Impôt lourd levé pour une guerre ou une élection extérieure, avec un souverain étranger ou absent (`concorde <= 0`).
- **Texte pour le jeu :** Les grandes villes drapières de Castille refusent de financer les ambitions impériales d'un souverain entouré de conseillers étrangers. Elles forment une sainte junte, chassent les collecteurs royaux et réclament que les impôts soient votés par les *Cortes* et dépensés dans le royaume.
- **Impacts en jeu :**
  - **Option A — Écraser les villes par la noblesse (Villalar) :** Bonus `impot +15 %` (pays, 3 650 j), `droit +15` ; Malus `commerce -20 %` (Castille, 1 825 j), `concorde -1`, `departs +10 %` (730 j).
  - **Option B — Reconnaître les franchises des Cortes :** Bonus `concorde +2`, `commerce +10 %` (Castille, 1 825 j) ; Malus `impot -15 %` (pays, 3 650 j), `droit -10`.

### 1520 – 1523 — Bain de sang de Stockholm et libération de la Suède (`liberation_suede`)
- **Date :** 8 novembre 1520 – 6 juin 1523 | **Zone :** Suède / Danemark / Union de Kalmar | **Type :** Événement conditionnel
- **Déclencheur :** Répression violente de la noblesse d'un royaume en union personnelle.
- **Texte pour le jeu :** Après le couronnement de Stockholm, des dizaines de nobles et de bourgeois suédois ont été exécutés en place publique sur ordre du roi de l'Union. L'indignation embrase la Dalécarlie autour de Gustave Vasa : soutenue par les navires de Lübeck, la Suède brise définitivement l'Union de Kalmar.
- **Impacts en jeu :**
  - **Suède :** Bonus `levee +25 %` (pays, 1 825 j), `droit +25`, `concorde +1` ; Malus `commerce -10 %` temporaire (privilèges concédés à la Hanse, 1 825 j).
  - **Danemark :** Malus `renom -20`, `impot -15 %` (perte des revenus suédois, 1 825 j), `concorde -1`.

### 1524 – 1526 — La Guerre des Paysans allemands (`guerre_paysans_allemands`)
- **Date :** Juin 1524 – 1526 | **Zone :** Saint-Empire (Souabe, Franconie, Thuringe, Alsace) | **Type :** Événement conditionnel
- **Déclencheur :** Diffusion de la Réforme + prélèvement ou impôt lourd sur les campagnes.
- **Texte pour le jeu :** Des dizaines de milliers de paysans se sont rassemblés derrière leurs Douze Articles : ils exigent la fin du servage, le libre accès aux forêts et la baisse des dîmes. Châteaux et abbayes brûlent de l'Alsace à la Thuringe ; les princes lèvent des armées de mercenaires pour étouffer l'incendie.
- **Impacts en jeu :**
  - **Option A — Répression armée sans concession :** Malus `recolte -25 %` (cellules révoltées, 1 095 j), `mort_ordinaire +35 %` (cellules, 365 j), `natalite -15 %` (1 095 j) ; Bonus `prelevement +15 %` (3 650 j), `droit +10`.
  - **Option B — Réduire les corvées et les prélèvements :** Malus `prelevement -20 %` (pays, 3 650 j), `droit -10` ; Bonus `concorde +2`, `recolte +10 %` (pays, 1 825 j), `departs -15 %`.

### 1526 — Bataille de Mohács et partition de la Hongrie (`bataille_mohacs`)
- **Date :** 29 août 1526 | **Zone :** Hongrie / Autriche / Empire ottoman | **Type :** Événement conditionnel
- **Déclencheur :** Offensive ottomane majeure dans la plaine danubienne.
- **Texte pour le jeu :** En moins de deux heures, l'artillerie et les janissaires de Soliman le Magnifique ont anéanti l'armée hongroise dans la plaine marécageuse de Mohács. Le jeune roi périt dans la retraite, laissant le royaume sans héritier et partagé pour un siècle et demi entre Habsbourg, Ottomans et Transylvanie.
- **Impacts en jeu :**
  - **Ottomans :** Bonus `renom +25`, `epee +30`, `levee +10 %` (Balkans, 1 825 j).
  - **Hongrie / frontière autrichienne :** Malus `droit -30`, `concorde -2`, `recolte -15 %` et `departs +20 %` (plaines frontalières, 1 825 j) ; Bonus en réaction défensive `siege +20 %` (Autriche, 3 650 j).

### 1527 — Le Sac de Rome (`sac_de_rome`)
- **Date :** 6 mai 1527 | **Zone :** Rome / États de l'Église / Saint-Empire | **Type :** Événement conditionnel (modèle de mutinerie pour solde impayée)
- **Déclencheur :** Armée en campagne dont le souverain ne paie plus la solde depuis plusieurs mois `[Moteur : monnaie]`.
- **Texte pour le jeu :** Sans solde depuis des mois, des milliers de lansquenets et de soldats mutinés ont échappé à leurs chefs et pris Rome d'assaut. Pendant des semaines, palais, églises et comptoirs sont livrés au pillage et à la peste, sidérant toute la chrétienté.
- **Impacts en jeu :**
  - **Ville pillée :** Malus `commerce -35 %` (cellule, 1 825 j), `departs +35 %` (cellule, 730 j), `mort_ordinaire +30 %` (cellule, 365 j), `cout_chantier +25 %` (1 095 j).
  - **Souverain dont l'armée s'est mutinée :** Malus `renom -25`, `droit -10`, `concorde -1`.

### 1529 — Premier siège de Vienne (`siege_vienne_1529`)
- **Date :** 27 septembre – 15 octobre 1529 | **Zone :** Vienne / Autriche / Empire ottoman | **Type :** Événement conditionnel
- **Déclencheur :** Armée ottomane atteignant l'Autriche en fin de saison de campagne.
- **Texte pour le jeu :** Les tentes du sultan encerclent Vienne jusqu'à l'horizon, mais les pluies d'automne ont embourbé les gros canons de siège et allongé les convois venus de Constantinople. Derrière des remparts renforcés à la hâte, la garnison repousse les mines et les assauts jusqu'aux premières neiges.
- **Impacts en jeu :**
  - **Assiégé (Autriche) :** Bonus `siege +30 %` (Vienne, 1 825 j), `renom +20`, `concorde +1`.
  - **Assiégeant (limites logistiques) :** Malus `mort_ordinaire +20 %` (armée en campagne d'hiver, 180 j), `levee -10 %` (pays, 730 j).

### 1534 – 1535 — La commune anabaptiste de Münster (`commune_munster`)
- **Date :** Février 1534 – juin 1535 | **Zone :** Westphalie (Münster) / Saint-Empire | **Type :** Événement conditionnel
- **Déclencheur :** Ville épiscopale agitée par une crise religieuse radicale et une cherté des vivres.
- **Texte pour le jeu :** Des prédicateurs radicaux se sont emparés de la cité épiscopale de Münster, y abolissent la propriété privée et la monnaie, et proclament le règne millénaire des saints. Effrayés par la contagion, princes catholiques et princes protestants s'unissent pour affamer et reprendre la ville.
- **Impacts en jeu :**
  - **Option A — Rejoindre le blocus commun des princes :** Malus `cout_chantier +10 %` (frais de siège, 365 j) ; Bonus `concorde +1`, `droit +10`, `sceau +15`.
  - **Option B — Laisser la ville s'isoler :** Malus `concorde -2` (agitation sociale dans les provinces voisines), `commerce -15 %` (cellules voisines, 730 j).

### 1558 – 1583 — La Guerre de Livonie (`guerre_livonie`)
- **Date :** 1558 – 1583 | **Zone :** Livonie / Baltique / Russie / Pologne-Lituanie / Suède / Danemark | **Type :** Événement conditionnel
- **Déclencheur :** Poussée russe vers les ports de la Baltique face à un ordre livonien affaibli.
- **Texte pour le jeu :** Pour ouvrir à la Moscovie une fenêtre directe sur la mer Baltique, le tsar Ivan IV envahit les terres de l'Ordre livonien. Aussitôt, la Pologne-Lituanie, la Suède et le Danemark interviennent pour se partager les ports baltes, transformant la région en champ de bataille pendant vingt-cinq ans.
- **Impacts en jeu :**
  - **Ports de Livonie disputés :** Malus `recolte -20 %` et `commerce -25 %` (cellules livoniennes, 1 825 j), `departs +20 %` (1 825 j).
  - **Puissance prenant un port balte libre de glaces :** Bonus `commerce +20 %` (pays, 3 650 j), `impot +10 %` (droits de douane, 3 650 j), `renom +15`.

### 1562 – 1598 — Guerres de Religion en France (`guerres_religion_france`)
- **Date :** 1er mars 1562 – 13 avril 1598 (Saint-Barthélemy : 24 août 1572) | **Zone :** France | **Type :** Événement conditionnel
- **Déclencheur :** Royaume divisé entre deux confessions organisées + minorité royale ou faible légitimité (`droit < 55`).
- **Texte pour le jeu :** Le royaume se déchire entre ligues catholiques et places de sûreté huguenotes. Les armées confessionnelles pillent les campagnes, des souverains étrangers financent chaque camp et les massacres brisent la confiance dans la couronne. L'État ne survit qu'au prix d'une paix civile négociée.
- **Impacts en jeu :**
  - **Option A — Tenter d'imposer l'unité par les armes :** Malus `concorde -2`, `recolte -15 %` (pays, 1 825 j), `commerce -20 %` (pays, 1 825 j), `departs +15 %` ; Bonus `droit +10` auprès du camp majoritaire, `levee +15 %` (730 j).
  - **Option B — Promulguer un édit de pacification (modèle Édit de Nantes) :** Bonus `concorde +2`, `commerce +15 %` (pays, 3 650 j), `recolte +10 %` (1 825 j), `plume +25` ; Malus `droit -10` temporaire, `siege -10 %` (places cédées en sûreté, 1 825 j).

### 1565 — Le Grand Siège de Malte (`grand_siege_malte`)
- **Date :** 18 mai – 11 septembre 1565 | **Zone :** Malte / Méditerranée centrale / Ottomans / Hospitaliers | **Type :** Événement conditionnel
- **Déclencheur :** Offensive navale ottomane contre la base corsaire chrétienne de Méditerranée centrale.
- **Texte pour le jeu :** Une flotte ottomane de près de deux cents navires a débarqué trente mille hommes sur les rochers de Malte. Sous un soleil de plomb, les chevaliers de Saint-Jean et la milice maltaise tiennent quatre mois dans des forts bastionnés en ruine avant l'arrivée d'une flotte de secours venue de Sicile.
- **Impacts en jeu :**
  - **Défenseur victorieux :** Bonus `siege +35 %` (Malte, 3 650 j), `renom +25`, `commerce +10 %` (Méditerranée centrale chrétienne, 1 825 j).
  - **Assaillant repoussé :** Malus `levee -10 %` (pays, 730 j), `renom -15`.

### 1568 – 1570 — Révolte des Alpujarras (`revolte_alpujarras`)
- **Date :** Décembre 1568 – 1570 | **Zone :** Grenade / Espagne | **Type :** Événement conditionnel
- **Déclencheur :** Décrets d'assimilation culturelle et religieuse forcée sur une population minoritaire concentrée.
- **Texte pour le jeu :** Interdits de parler leur langue, de porter leurs habits et de pratiquer leurs coutumes, les Morisques des montagnes de Grenade ont pris les armes. La guerre de montagne est impitoyable ; la déportation des vaincus laisse derrière elle des vallées irriguées et des mûriers à l'abandon.
- **Impacts en jeu :**
  - **Option A — Déporter les populations rebelles :** Bonus `concorde +1` à long terme, `droit +10` ; Malus `recolte -30 %` et `commerce -25 %` (cellule de Grenade, 3 650 j), `departs +40 %` (cellule, 365 j).
  - **Option B — Suspendre les édits répressifs :** Bonus `recolte +10 %` et `impot +10 %` (Grenade, 1 825 j) ; Malus `droit -10`, `renom -5`.

### 1568 – 1648 — Guerre de Quatre-Vingts Ans (Révolte des Pays-Bas) (`revolte_pays_bas`)
- **Date :** 1568 – 1648 (Sac d'Anvers : 1576 ; Chute d'Anvers : août 1585) | **Zone :** Pays-Bas / Espagne | **Type :** Événement conditionnel
- **Déclencheur :** Fiscalité écrasante (`impot` élevé) + répression confessionnelle dans des provinces urbaines riches éloignées de la capitale.
- **Texte pour le jeu :** Les villes des Pays-Bas refusent les nouveaux impôts sur les ventes et les tribunaux d'exception envoyés de Madrid. Les Gueux de mer s'emparent des ports, les digues sont rompues pour noyer les assiégeants et le Nord calviniste s'organise en république marchande indomptable.
- **Impacts en jeu :**
  - **Provinces insurgées :** Bonus `siege +25 %` (inondations défensives, 3 650 j), `commerce +20 %` (Hollande/Zélande après 1585, permanent), `levee +15 %` (pays, 1 825 j) ; Malus `recolte -15 %` (polders inondés, 730 j).
  - **Souverain réprimant :** Malus `impot -20 %` (coût de l'armée de Flandre, 3 650 j), `commerce -25 %` (Anvers bloquée, 3 650 j).

### 1571 — Bataille navale de Lépante (`bataille_lepante`)
- **Date :** 7 octobre 1571 | **Zone :** Golfe de Patras / Méditerranée / Sainte-Ligue / Ottomans | **Type :** Événement conditionnel
- **Déclencheur :** Coalition navale chrétienne formée après la conquête ottomane de Chypre (1570).
- **Texte pour le jeu :** Plus de quatre cents galères se sont affrontées dans le golfe de Lépante sous un nuage de poudre. Grâce aux galéasses vénitiennes chargées de canons et aux arquebusiers embarqués, la Sainte-Ligue détruit la flotte ottomane ; Constantinople rebâtit ses navires dès l'hiver, mais ne domine plus seule la Méditerranée occidentale.
- **Impacts en jeu :**
  - **Sainte-Ligue :** Bonus `renom +25`, `commerce +15 %` (ports méditerranéens chrétiens, 1 825 j), `epee +25`.
  - **Empire ottoman :** Malus `cout_chantier +20 %` et `duree_chantier +15 %` (effort massif des arsenaux, 730 j), `renom -15`.

### 1578 — Bataille des Trois Rois à Alcácer Quibir (`bataille_trois_rois`)
- **Date :** 4 août 1578 | **Zone :** Maroc saadien / Portugal | **Type :** Événement conditionnel
- **Déclencheur :** Expédition militaire d'un jeune souverain sans héritier direct en terre étrangère.
- **Texte pour le jeu :** Parti en croisade au Maroc contre l'avis de ses conseillers, le jeune roi Sébastien de Portugal a vu son armée encerclée et détruite sous la chaleur d'août par le sultan saadien. Trois rois périssent dans la journée ; le Maroc s'enrichit des rançons, tandis que le Portugal sans héritier tombe dans une crise successorale fatale.
- **Impacts en jeu :**
  - **Maroc saadien :** Bonus `renom +25`, `impot +20 %` (rançons, 1 095 j), `droit +20`.
  - **Portugal :** Malus `droit -35`, `levee -30 %` (1 825 j), `concorde -2` `[À venir : dynastie — ouverture de l'Union ibérique]`.

### 1588 — L'Invincible Armada (`invincible_armada`)
- **Date :** Juillet – août 1588 | **Zone :** Manche / Espagne / Angleterre | **Type :** Événement conditionnel
- **Déclencheur :** Guerre maritime entre l'Espagne et l'Angleterre après l'aide anglaise aux Pays-Bas.
- **Texte pour le jeu :** Cent trente vaisseaux espagnols ont remonté la Manche pour couvrir le débarquement de l'armée de Flandre en Angleterre. Harcelée par des galions anglais plus maniables, dispersée par des brûlots devant Calais puis fracassée par les tempêtes d'Irlande, l'Armada ne revient qu'à demi détruite.
- **Impacts en jeu :**
  - **Angleterre :** Bonus `renom +25`, `commerce +15 %` (ports anglais, 3 650 j), `droit +15`, `epee +20`.
  - **Espagne :** Malus `impot -15 %` (perte de la flotte et dette, 1 825 j), `renom -20`.

### 1591 — Bataille de Tondibi (`bataille_tondibi`)
- **Date :** 13 mars 1591 | **Zone :** Maroc saadien / Sahara (hors-carte sud) | **Type :** Étincelle datée (si Maroc souverain et doté d'arquebuses)
- **Déclencheur :** Expédition transsaharienne du Maroc saadien.
- **Texte pour le jeu :** Quatre mille arquebusiers et canons légers envoyés par le sultan du Maroc ont traversé le désert et renversé l'Empire songhaï sur le Niger. L'or du Soudan afflue de nouveau vers Marrakech, mais maintenir des garnisons au-delà du Sahara épuise peu à peu les hommes et le trésor.
- **Impacts en jeu :**
  - **Option A — Occuper durablement la boucle du Niger :** Bonus `commerce +20 %` et `impot +15 %` (Maroc, 1 825 j), `renom +20` `[Moteur : monnaie — afflux d'or]` ; Malus `levee -10 %` (garnisons lointaines, 1 825 j).
  - **Option B — Se borner à un tribut léger :** Bonus `commerce +10 %` (1 825 j), `sceau +15` ; aucun malus de levée.

### 1594 — Guerre de Neuf Ans en Irlande (révolte de Tyrone) (`revolte_tyrone`)
- **Date :** 1594 – 1603 | **Zone :** Irlande (Ulster) / Angleterre / Espagne | **Type :** Événement conditionnel
- **Déclencheur :** Politique de colonisation (*Plantations*) et pression confessionnelle en Irlande.
- **Texte pour le jeu :** Les grands seigneurs gaéliques d'Ulster, menés par Hugh O'Neill, ont modernisé leurs troupes à l'arquebuse et soulevé presque toute l'Irlande contre les garnisons anglaises et les colons. Soutenue par des navires espagnols, la guerre engloutit le trésor de Londres avant de se conclure par une famine terrible en Ulster.
- **Impacts en jeu :**
  - **Angleterre :** Malus `impot -15 %` (coût d'occupation, 1 825 j), `levee -10 %` (1 095 j).
  - **Provinces irlandaises insurgées :** Bonus `levee +25 %` (1 460 j), `siege +15 %` ; Malus `recolte -25 %` et `mortalite +25 %` (si politique de terre brûlée, 730 j).

---

## III. XVIIe siècle (1600 – 1700)

### 1598 – 1613 — Le Temps des Troubles en Russie (`temps_des_troubles`)
- **Date :** 1598 – 1613 | **Zone :** Russie / Pologne-Lituanie / Suède | **Type :** Événement conditionnel
- **Déclencheur :** Extinction d'une dynastie tsariste conjuguée à une grande famine (`famine` active sur >20 % des terres).
- **Texte pour le jeu :** La mort du dernier tsar de la lignée riourikide, aggravée par trois années de récoltes gelées, précipite la Russie dans le chaos. Faux prétendants, révoltes cosaques et armées polonaises ou suédoises se disputent Moscou jusqu'au sursaut national qui porte un jeune Romanov sur le trône.
- **Impacts en jeu :**
  - **Pendant la crise (1 825 j) :** Malus `concorde -3`, `droit -35`, `recolte -20 %`, `commerce -30 %`, `departs +25 %`.
  - **À l'élection d'une nouvelle dynastie (1613) :** Bonus `concorde +2`, `droit +25`, `levee +15 %` (1 825 j).

### 1618 – 1648 — Défenestration de Prague et Guerre de Trente Ans (`guerre_trente_ans`)
- **Date :** 23 mai 1618 – 24 octobre 1648 | **Zone :** Bohême / Saint-Empire / Espagne / Suède / France / Danemark | **Type :** Événement conditionnel
- **Déclencheur :** Ligues confessionnelles rivales formées dans le Saint-Empire + crise politique en Bohême.
- **Texte pour le jeu :** En précipitant les gouverneurs impériaux par la fenêtre du château de Prague, les états protestants de Bohême allument un brasier qui embrase bientôt toute l'Europe. Pendant trente ans, des armées de mercenaires vivent sur le pays, pillent les greniers, brûlent les bourgs et répandent la peste dans tout l'espace germanique.
- **Impacts en jeu :**
  - **Provinces du Saint-Empire traversées par la guerre :** Malus `recolte -25 %` (3 650 j), `commerce -30 %` (3 650 j), `mort_ordinaire +35 %` (1 825 j), `natalite -30 %` (3 650 j), `departs +30 %` (1 825 j) `[Moteur : peste — foyers aggravés par les armées]`.
  - **Puissances belligérantes :** Bonus `levee +20 %` et `epee +30`, mais Malus `impot -15 %` ou endettement massif.

### 1627 – 1628 — Siège de La Rochelle (`siege_la_rochelle`)
- **Date :** Août 1627 – 28 octobre 1628 | **Zone :** Aunis / France / Angleterre | **Type :** Événement conditionnel
- **Déclencheur :** Place portuaire disposant de privilèges militaires autonomes cherchant un appui maritime étranger.
- **Texte pour le jeu :** Pour briser l'autonomie militaire des places de sûreté protestantes, le pouvoir royal ferme le port de La Rochelle par une immense digue de pierre longue de quinze cents mètres. Coupée des flottes anglaises, la ville affamée perd les deux tiers de ses habitants avant de capituler.
- **Impacts en jeu :**
  - **Option A — Réduire la place par blocus complet :** Bonus `droit +15`, `impot +10 %` (centralisation, 3 650 j), `renom +15` ; Malus `cout_chantier +20 %` (digue, 365 j), `commerce -30 %` et `mortalite +40 %` dans la cellule assiégée (730 j).
  - **Option B — Maintenir les franchises de la ville :** Bonus `commerce +15 %` (cellule, 1 825 j), `concorde +1` ; Malus `droit -10`.

### 1640 — Soulèvement de la Catalogne et Restauration portugaise (`crise_1640_iberie`)
- **Date :** Juin 1640 (Catalogne) et 1er décembre 1640 (Lisbonne) | **Zone :** Catalogne / Portugal / Espagne | **Type :** Événement conditionnel
- **Déclencheur :** Effort de guerre prolongé + tentative d'unifier l'impôt et la levée sur des royaumes unis (*Union d'Armes*).
- **Texte pour le jeu :** Pressés de fournir hommes et argent pour les guerres lointaines de Madrid, les faucheurs catalans se soulèvent à Barcelone et, six mois plus tard, la noblesse portugaise renverse la vice-reine à Lisbonne pour couronner Jean IV de Bragance. L'Union ibérique éclate sur deux fronts à la fois.
- **Impacts en jeu :**
  - **Espagne (option A — Combattre sur les deux fronts) :** Malus `concorde -2`, `impot -20 %` (1 825 j), `levee -15 %` (1 825 j).
  - **Espagne (option B — Reconnaître les fors catalans pour tenir le Portugal) :** Malus `prelevement -15 %` (Catalogne, 3 650 j) ; Bonus `concorde +1`, `levee +10 %` disponible.
  - **Portugal :** Bonus `droit +25`, `commerce +15 %` (reprise en main des routes, 1 825 j), `concorde +1`.

### 1642 – 1651 — Guerre civile anglaise (`guerre_civile_anglaise`)
- **Date :** Août 1642 – septembre 1651 (exécution de Charles Ier : 30 janvier 1649) | **Zone :** Angleterre / Écosse / Irlande | **Type :** Événement conditionnel
- **Déclencheur :** Conflit prolongé entre un roi levant des taxes sans consentement et un Parlement influent (`concorde <= -1`).
- **Texte pour le jeu :** Le roi et le Parlement ne s'entendent plus ni sur l'impôt ni sur l'Église ; chacun lève son armée. La discipline de fer de la *New Model Army* d'Oliver Cromwell l'emporte sur les cavaliers royalistes, mène le monarque à l'échafaud et bouleverse les institutions des trois royaumes.
- **Impacts en jeu :**
  - **Option A — Soutenir le Parlement (voie républicaine) :** Bonus `levee +20 %` et `impot +15 %` (modernisation fiscale et militaire, 3 650 j), `epee +30` ; Malus `droit -35`, `concorde -2` (instabilité jusqu'à la Restauration).
  - **Option B — Défendre la prérogative royale :** Bonus `droit +20`, `renom +10` ; Malus `impot -15 %` (refus parlementaire, 1 825 j), `concorde -2`.

### 1645 – 1669 — La Guerre de Candie (`guerre_candie`)
- **Date :** 1645 – septembre 1669 | **Zone :** Crète / Mer Égée / Venise / Empire ottoman | **Type :** Événement conditionnel
- **Déclencheur :** Volonté ottomane de verrouiller la mer Égée contre la dernière grande île vénitienne.
- **Texte pour le jeu :** Pendant vingt-quatre ans — dont vingt et un ans de siège autour de la seule forteresse de Candie — Venise et l'Empire ottoman jettent leurs flottes, leurs mineurs et leurs trésors dans la bataille de Crète. La ville finit par se rendre avec les honneurs, laissant les deux puissances financièrement exsangues.
- **Impacts en jeu :**
  - **Venise et Ottomans (guerre longue) :** Malus `impot -15 %` (effort continu, 3 650 j), `commerce -15 %` (mer Égée, 3 650 j) ; Bonus `siege +30 %` (Candie, 3 650 j).

### 1648 – 1660 — Révolte cosaque de Khmelnytsky et « Déluge » polonais (`deluge_polonais`)
- **Date :** 1648 – 1660 | **Zone :** Ukraine / Pologne-Lituanie / Suède / Russie | **Type :** Événement conditionnel
- **Déclencheur :** Pression seigneuriale et religieuse sur les Cosaques d'Ukraine + voisins suédois et russes ambitieux.
- **Texte pour le jeu :** L'insurrection des Cosaques du Dniepr ouvre une brèche mortelle dans la République des Deux Nations. Bientôt la Russie intervient à l'est et la Suède envahit le cœur de la Pologne : c'est le « Déluge », qui ravage les villes, vide les greniers et détruit près d'un tiers de la population du pays.
- **Impacts en jeu :**
  - **Pologne-Lituanie :** Malus `recolte -25 %`, `commerce -30 %`, `mort_ordinaire +30 %`, `departs +25 %` (cellules touchées, 1 825 j), `concorde -2`, `renom -20`.
  - **Suède et Russie :** Bonus `renom +15`, `epee +25` `[Moteur : guerre/paix — revendications en Ukraine et Baltique]`.

### 1648 – 1653 — La Fronde (`la_fronde`)
- **Date :** Août 1648 – 1653 | **Zone :** France | **Type :** Événement conditionnel
- **Déclencheur :** Régence royale pendant une guerre extérieure longue et des impôts lourds.
- **Texte pour le jeu :** À bout de souffle après des années d'impôts de guerre, le Parlement de Paris, puis les grands princes du sang, se soulèvent contre le ministère de la Régence. Barricades urbaines et chevauchées princières paralysent le royaume pendant cinq ans, marquant à jamais la mémoire du jeune roi.
- **Impacts en jeu :**
  - **Option A — Tenir bon pour l'autorité royale :** Malus `concorde -2`, `impot -25 %` (pays, 1 095 j), `recolte -10 %` (Île-de-France/Guyenne, 730 j) ; Bonus après crise `droit +25`, `impot +15 %` (centralisation durable, 3 650 j).
  - **Option B — Concéder un droit de contrôle fiscal au Parlement :** Bonus `concorde +2`, `commerce +10 %` (1 825 j) ; Malus `impot -15 %` (3 650 j), `droit -15`.

### 1652 – 1674 — Guerres anglo-néerlandaises (`guerres_anglo_neerlandaises`)
- **Date :** 1652–1654, 1665–1667, 1672–1674 | **Zone :** Mer du Nord / Manche / Angleterre / Provinces-Unies | **Type :** Événement conditionnel
- **Déclencheur :** Promulgation de lois maritimes protectionnistes (*Navigation Acts*) entre deux puissances commerciales voisines.
- **Texte pour le jeu :** Pour briser le monopole de roulage maritime des Provinces-Unies, l'Angleterre réserve son commerce aux seuls navires anglais. Trois guerres navales acharnées se succèdent en mer du Nord, à coups de lignes de bataille d'artillerie et de raids jusque dans la Tamise.
- **Impacts en jeu :**
  - **Belligérants :** Malus `commerce -20 %` (ports de la mer du Nord, 730 j par guerre) ; Bonus `epee +20`, `renom +15` pour le vainqueur maritime, `commerce +15 %` durable sur les routes gagnées.

### 1672 — L'« Année désastreuse » (*Rampjaar*) et la Guerre de Hollande (`guerre_hollande_1672`)
- **Date :** Avril 1672 – 1678 | **Zone :** Provinces-Unies / France / Angleterre / Saint-Empire | **Type :** Événement conditionnel
- **Déclencheur :** Offensive coordonnée contre une république marchande sans grande armée terrestre.
- **Texte pour le jeu :** Attaquées à la fois par terre par les armées de Louis XIV et par mer par la flotte anglaise, les Provinces-Unies semblent perdues. Dans un sursaut désespéré, elles ouvrent leurs écluses pour créer une ligne d'eau infranchissable devant Amsterdam et portent Guillaume d'Orange à la tête de la défense.
- **Impacts en jeu :**
  - **Provinces-Unies (option A — Ouvrir les digues) :** Malus `recolte -35 %` (Hollande/Utrecht, 730 j), `concorde -1` ; Bonus `siege +45 %` (cellules inondées, 1 095 j), `droit +15`.
  - **France :** Bonus `renom +15`, `epee +20` ; Malus `[À venir : alliances — formation d'une grande coalition européenne]`.

### 1683 — Second siège et bataille de Vienne (`bataille_vienne_1683`)
- **Date :** 14 juillet – 12 septembre 1683 | **Zone :** Vienne / Autriche / Pologne / Empire ottoman | **Type :** Événement conditionnel
- **Déclencheur :** Grande offensive ottomane vers l'Autriche déclenchant une coalition de secours chrétienne.
- **Texte pour le jeu :** Pour la seconde fois, une immense armée ottomane assiège Vienne et pousse ses sapes jusqu'aux bastions. Au moment où la ville vacille, les hussards ailés du roi de Pologne Jean III Sobieski et l'armée impériale dévalent les hauteurs du Kahlenberg et mettent le camp du grand vizir en déroute, ouvrant le reflux ottoman hors de Hongrie.
- **Impacts en jeu :**
  - **Coalition victorieuse (Autriche / Pologne) :** Bonus `renom +30`, `droit +15`, `epee +30`, `levee +10 %` (1 825 j) `[Moteur : guerre/paix — reconquête de la plaine hongroise]`.
  - **Empire ottoman :** Malus `concorde -2`, `droit -15`, `levee -20 %` (1 825 j), `renom -25`.

### 1688 — La Glorieuse Révolution et la bataille de la Boyne (1690) (`glorieuse_revolution`)
- **Date :** Novembre 1688 – juillet 1690 | **Zone :** Angleterre / Irlande / Provinces-Unies | **Type :** Événement conditionnel
- **Déclencheur :** Conflit confessionnel et constitutionnel entre un roi absolutiste et un Parlement majoritairement opposé.
- **Texte pour le jeu :** Appelé par les notables anglais inquiets du retour au catholicisme et à l'absolutisme, le stathouder néerlandais Guillaume d'Orange débarque en Angleterre avec une flotte sans presque livrer combat. Le roi déchu tente de reconquérir son trône depuis l'Irlande mais est battu sur la Boyne, scellant la monarchie parlementaire britannique.
- **Impacts en jeu :**
  - **Angleterre (acceptation du *Bill of Rights*) :** Bonus `concorde +2`, `commerce +15 %` (pays, 3 650 j), `impot +10 %` (confiance dans le crédit parlementaire, 3 650 j), `plume +25` ; Malus `droit -10` initial (changement dynastique).
  - **Irlande (après la Boyne) :** Malus `concorde -2`, `departs +15 %` (exil des *Oies sauvages*, 1 825 j).

---

## IV. XVIIIe siècle (1700 – 1800)

### 1700 – 1721 — La Grande Guerre du Nord (`grande_guerre_du_nord`)
- **Date :** 1700 – 10 septembre 1721 (Poltava : 8 juillet 1709) | **Zone :** Baltique / Suède / Russie / Pologne-Saxe / Danemark | **Type :** Événement conditionnel
- **Déclencheur :** Coalition nordique contre l'hégémonie suédoise en mer Baltique.
- **Texte pour le jeu :** Convaincus de profiter de la jeunesse du roi Charles XII de Suède, la Russie, le Danemark et la Saxe-Pologne attaquent ensemble l'empire balte suédois. Après des victoires foudroyantes comme Narva, l'armée suédoise s'enfonce dans les plaines d'Ukraine, gèle durant le Grand Hiver de 1709 et succombe à Poltava devant l'armée modernisée de Pierre le Grand.
- **Impacts en jeu :**
  - **Russie :** Bonus `commerce +25 %` (ouverture balte / Saint-Pétersbourg, permanent), `renom +30`, `epee +30`, `levee +15 %` (3 650 j).
  - **Suède :** Malus `levee -30 %` (saignée démographique, 3 650 j), `impot -20 %` (perte des provinces baltes, 3 650 j), `renom -25`.

### 1701 – 1714 — Guerre de Succession d'Espagne (`guerre_succession_espagne`)
- **Date :** 1701 – 1714 (Gibraltar : 1704 ; Malplaquet : 1709) | **Zone :** Europe occidentale / Espagne / Italie / Pays-Bas | **Type :** Événement conditionnel
- **Déclencheur :** Extinction d'une grande dynastie ouvrant une union possible entre deux superpuissances voisines.
- **Texte pour le jeu :** La mort sans enfant du dernier Habsbourg d'Espagne lègue un empire mondial au petit-fils du roi de France. Refusant qu'une même maison règne de Paris à Madrid et aux Andes, l'Angleterre, les Provinces-Unies et l'Empereur forment une Grande Alliance qui ensanglante l'Europe pendant treize ans.
- **Impacts en jeu :**
  - **Belligérants majeurs :** Malus `impot -20 %` (dette de guerre colossale, 1 825 j), `levee -15 %` (1 825 j), `recolte -10 %` (zones de campagne, 1 095 j).
  - **Puissance prenant un verrou maritime (ex. Gibraltar) :** Bonus `commerce +15 %` (Méditerranée, 3 650 j), `renom +15`.

### 1740 – 1748 — Guerre de Succession d'Autriche et conquête de la Silésie (`guerre_succession_autriche`)
- **Date :** Décembre 1740 – 18 octobre 1748 | **Zone :** Silésie / Autriche / Prusse / France / Grande-Bretagne | **Type :** Événement conditionnel
- **Déclencheur :** Avènement d'une héritière contestée sur un grand ensemble composite face à un voisin militarisé.
- **Texte pour le jeu :** À peine Marie-Thérèse monte-t-elle sur le trône des Habsbourg que le jeune roi Frédéric II de Prusse lance sans sommation son armée disciplinée sur la riche Silésie. La France, la Bavière et l'Espagne entrent dans la mêlée ; la Prusse conserve la Silésie et s'impose comme seconde puissance allemande.
- **Impacts en jeu :**
  - **Prusse (si maintien de la Silésie) :** Bonus `impot +20 %` et `commerce +15 %` (province industrielle et minière, permanent), `renom +25`, `epee +30`.
  - **Autriche (sursaut administratif de Marie-Thérèse) :** Bonus `plume +30`, `impot +10 %` (réformes fiscales de survie, 3 650 j) ; Malus `renom -15` initial.

### 1745 – 1746 — Dernière rébellion jacobite et bataille de Culloden (`rebellion_jacobite_1745`)
- **Date :** Juillet 1745 – 16 avril 1746 | **Zone :** Écosse (Highlands) / Grande-Bretagne | **Type :** Événement conditionnel
- **Déclencheur :** Prétendant dynastique soutenu par une puissance rivale en temps de guerre.
- **Texte pour le jeu :** Le prétendant Charles Édouard Stuart débarque dans les Highlands et rassemble les clans écossais dans une ultime tentative pour reprendre le trône britannique. Sur la lande de Culloden, la charge à l'épée des clans est brisée par l'artillerie et les salves de mousquets ; le système clanique est démantelé par la force.
- **Impacts en jeu :**
  - **Option A — Démanteler l'autonomie des clans :** Bonus `droit +15`, `impot +10 %` (Écosse, 3 650 j) ; Malus `departs +25 %` (Highlands, 3 650 j), `concorde -1` temporaire.
  - **Option B — Amnistie et intégration des chefs :** Bonus `concorde +1`, `levee +10 %` (régiments des Highlands, 3 650 j) ; Malus `droit -5`.

### 1756 – 1763 — La Guerre de Sept Ans (`guerre_sept_ans`)
- **Date :** 1756 – 10 février 1763 | **Zone :** Europe centrale / Atlantique / Indes / Amérique du Nord | **Type :** Événement conditionnel
- **Déclencheur :** Renversement des alliances européennes couplé à une rivalité coloniale maritime.
- **Texte pour le jeu :** Première véritable guerre mondiale, le conflit oppose simultanément la Prusse et la Grande-Bretagne à une coalition réunissant la France, l'Autriche et la Russie, des plaines de Saxe jusqu'au Québec et au Bengale. La Prusse survit par miracle sur le continent, tandis que la Grande-Bretagne conquiert l'empire des mers.
- **Impacts en jeu :**
  - **Puissance maritime victorieuse (Grande-Bretagne) :** Bonus `commerce +25 %` (pays, 3 650 j), `renom +30`, `sceau +25` `[À venir : hors-carte]` ; Malus `impot -10 %` (dette impériale provoquant des tensions coloniales, 1 825 j).
  - **Puissance coloniale défaite (France) :** Malus `commerce -15 %` (ports atlantiques, 1 825 j), `renom -20`, `concorde -1`.

### 1773 – 1775 — Révolte de Pougatchev (`revolte_pougatchev`)
- **Date :** Septembre 1773 – janvier 1775 | **Zone :** Volga / Oural / Russie | **Type :** Événement conditionnel
- **Déclencheur :** Servage durci + guerre extérieure longue mobilisant l'armée loin des provinces orientales.
- **Texte pour le jeu :** Un cosaque du Don, Emelian Pougatchev, se fait passer pour le tsar assassiné Pierre III et promet l'abolition du servage et des impôts. Des centaines de milliers de serfs, de mineurs et de peuples de la Volga brûlent les domaines nobles jusqu'à Kazan avant que l'armée revenue du front ottoman n'écrase le soulèvement.
- **Impacts en jeu :**
  - **Option A — Répression totale et renforcement du contrôle noble :** Malus `recolte -20 %` (Volga, 1 095 j), `mort_ordinaire +25 %` (365 j), `concorde -2` ; Bonus `prelevement +15 %` (3 650 j), `droit +10`.
  - **Option B — Limiter les corvées et les abus seigneuriaux :** Malus `prelevement -15 %` (pays, 3 650 j), `droit -10` ; Bonus `concorde +2`, `recolte +10 %` (pays, 1 825 j).

### 1789 – 1799 — La Révolution française et les guerres de Coalition (`guerres_revolution_francaise`)
- **Date :** 14 juillet 1789 – 9 novembre 1799 (Valmy : 20 sept. 1792 ; Levée en masse : 23 août 1793) | **Zone :** France → Toute l'Europe | **Type :** Événement conditionnel (choc continental)
- **Déclencheur :** Crise financière souveraine + mauvaise récolte (`famine`) + diffusion des idées des Lumières (`concorde <= -2`).
- **Texte pour le jeu :** À Paris, la prise de la Bastille et l'abolition des privilèges féodaux renversent l'Ancien Régime. Alarmées par la contagion républicaine, les monarchies d'Europe se coalisent contre la France ; la République répond par la levée en masse, lançant sur le continent des armées citoyennes d'une taille jamais vue.
- **Impacts en jeu :**
  - **France révolutionnaire :** Bonus `levee +50 %` (levée en masse, 3 650 j), `impot +15 %` (fin des exemptions fiscales, 3 650 j), `epee +40`, `renom +25` ; Malus `concorde -2`, `departs +15 %` (émigration, 1 825 j), `commerce -20 %` (blocus et guerre civile, 1 825 j).
  - **Monarchies européennes voisines :** Malus `concorde -1` (fermentation politique), mais Bonus `levee +15 %` (mobilisation de coalition, 1 825 j).

### 1794 — Insurrection de Kościuszko (`insurrection_kosciuszko`)
- **Date :** Mars – novembre 1794 | **Zone :** Pologne-Lituanie / Russie / Prusse | **Type :** Événement conditionnel
- **Déclencheur :** Amputation territoriale majeure (partage) subie par un État menacé de disparition.
- **Texte pour le jeu :** Pour sauver ce qui reste de la République polonaise après le deuxième partage, le général Tadeusz Kościuszko lève une armée mêlant nobles, bourgeois et paysans armés de faux, et promet de réduire le servage. Malgré des victoires initiales, l'écrasement numérique russe et prussien mène au troisième partage.
- **Impacts en jeu :**
  - **Pologne :** Bonus `levee +35 %` (pays, 730 j), `concorde +1`, `renom +15` ; Malus `recolte -20 %` (campagnes vidées par la levée, 730 j).

### 1798 — Expédition d'Égypte (`expedition_egypte`)
- **Date :** Mai 1798 – 1801 (Pyramides : 21 juil. 1798 ; Aboukir : 1er août 1798) | **Zone :** Égypte / Méditerranée orientale / France / Grande-Bretagne / Ottomans | **Type :** Événement conditionnel
- **Déclencheur :** Rivalité franco-britannique pour la route des Indes + affaiblissement du contrôle ottoman sur l'Égypte.
- **Texte pour le jeu :** Pour couper à la Grande-Bretagne la route des Indes, une armée et une commission de savants débarquent à Alexandrie et écrasent les cavaliers mamelouks au pied des Pyramides. Mais la destruction de la flotte française en rade d'Aboukir enferme le corps expéditionnaire sur le Nil et réveille la rivalité européenne en Orient.
- **Impacts en jeu :**
  - **Puissance expéditionnaire :** Bonus `plume +25` (savants, cartographie), `renom +15` ; Malus `levee -10 %` (troupes immobilisées outre-mer, 1 095 j).
  - **Puissance maîtresse des mers (Grande-Bretagne) :** Bonus `commerce +15 %` (Méditerranée, 1 825 j), `renom +20`, `epee +20`.
