# 03 — Économie, finance, mines et commerce (1400 – 1800)

Ce volume recense les grandes ruptures économiques, monétaires, bancaires, minières, commerciales et industrielles de **1400 à 1800**. Conformément aux principes 2 et 3 de [VISION.md](../VISION.md), aucun bonus ne crée jamais de kilos ni de pièces hors du moteur : chaque impact règle les taux physiques (`commerce`, `impot`, `prelevement`, `recolte`, `cout_chantier`, `duree_chantier`, `departs`) ou les paramètres de [monnaie.toml](../../jeu/data/monnaie.toml).

---

## I. XVe siècle (1400 – 1499)

### 1401 — Fondation de la *Taula de Canvi* de Barcelone (`taula_canvi_barcelone`)
- **Date :** 20 janvier 1401 | **Zone :** Barcelone / Couronne d'Aragon | **Type :** Étincelle datée
- **Déclencheur :** 1401 à Barcelone (ou tout grand port méditerranéen à fort volume marchand).
- **Texte pour le jeu :** Le conseil municipal de Barcelone ouvre une banque publique de dépôt et de change garantie par la cité. Marchands et trésoriers peuvent désormais régler leurs créances par simple virement sur registre sans transporter de lourds coffres d'espèces, sécurisant le crédit catalan.
- **Impacts en jeu :**
  - **Option A — Garantir la banque par la cité :** Bonus `commerce +15 %` (cellule, 0 — permanent), `impot +10 %` (cellule, 3 650 j), `plume +15` ; Malus `concorde -1` si le souverain tente de ponctionner les dépôts.
  - **Option B — Laisser le change aux seuls banquiers privés :** Bonus `droit +5` ; pas de bonus commercial durable.

### 1407 — Fondation de la *Casa di San Giorgio* (`casa_san_giorgio`)
- **Date :** 23 avril 1407 | **Zone :** Gênes | **Type :** Étincelle datée
- **Déclencheur :** 1407 à Gênes (dette publique élevée après guerres maritimes).
- **Texte pour le jeu :** Pour sauver la République de la faillite, Gênes réunit tous ses créanciers au sein de la Maison de Saint-Georges, qui reçoit en gage les douanes et l'administration de plusieurs comptoirs. Cette banque publique quasi souveraine assure un crédit à bas taux qui fait l'envie de toute l'Europe.
- **Impacts en jeu :**
  - **Option A — Déléguer les douanes aux créanciers :** Bonus `commerce +20 %` (Gênes, permanent), `cout_chantier -10 %` (Gênes, 3 650 j), `sceau +20` ; Malus `impot -10 %` (part retenue par la banque, 3 650 j), `droit -10`.
  - **Option B — Imposer une taxe exceptionnelle directe :** Bonus `impot +15 %` (730 j) ; Malus `commerce -15 %` (730 j), `concorde -1`.

### 1420 – 1520 — Boom minier d'argent et de cuivre d'Europe centrale (`boom_minier_europe_centrale`)
- **Date :** Vers 1420 – 1520 | **Zone :** Tyrol (Schwaz), Saxe (Erzgebirge), Bohême, Slovaquie | **Type :** Étincelle datée
- **Déclencheur :** Diffusion des pompes de drainage et du procédé de séparation argent-cuivre (*liquation*).
- **Texte pour le jeu :** De nouvelles roues hydrauliques assèchent les galeries profondes du Tyrol et de Saxe, tandis que les fondeurs apprennent à extraire l'argent mêlé au cuivre par le plomb. La production européenne de métal blanc quintuple, mettant fin à la « famine monétaire » du Moyen Âge tardif.
- **Impacts en jeu :**
  - **Provinces minières :** Bonus `impot +25 %` (cellules minières, permanent), `commerce +15 %` (cellules, 3 650 j), `cout_chantier -10 %` (3 650 j) `[Moteur : monnaie — hausse du taux de frappe d'argent]` ; Malus `mort_ordinaire +5 %` local (accidents et poussières minières, 3 650 j).

### 1439 — Instauration de la taille permanente (`taille_permanente_1439`)
- **Date :** 2 novembre 1439 | **Zone :** France | **Type :** Événement conditionnel
- **Déclencheur :** Royaume engagé dans une guerre longue voulant financer une armée permanente.
- **Texte pour le jeu :** Aux États généraux d'Orléans, le roi obtient de lever la taille chaque année sans convoquer d'assemblée pour la renouveler, afin d'entretenir des compagnies soldées et d'interdire les levées privées des seigneurs. L'impôt permanent devient le socle financier de l'État moderne.
- **Impacts en jeu :**
  - **Option A — Instaurer l'impôt royal permanent :** Bonus `impot +20 %` (pays, permanent), `levee +10 %` (permanent), `plume +20` ; Malus `concorde -1`, `departs +10 %` (cellules rurales, 1 825 j).
  - **Option B — Maintenir le vote annuel des États :** Bonus `concorde +1`, `departs -5 %` ; Malus `impot -10 %` en temps de paix.

### 1461 – 1462 — Découverte des mines d'alun de Tolfa (`alun_tolfa`)
- **Date :** 1461 – 1462 | **Zone :** États de l'Église (Latium) / Flandre / Italie / Empire ottoman | **Type :** Étincelle datée
- **Déclencheur :** 1462 dans les monts de la Tolfa (Latium).
- **Texte pour le jeu :** Dans les collines au nord de Rome, des prospecteurs mettent au jour un gisement immense d'alun, minéral indispensable pour fixer les teintures sur tous les draps d'Europe. Jusqu'ici importé à prix d'or des terres ottomanes, l'alun devient une rente colossale pour la papauté et ses banquiers.
- **Impacts en jeu :**
  - **Maître de la province de Rome :** Bonus `commerce +25 %` et `impot +20 %` (cellule, permanent), `renom +15`.
  - **Provinces drapières d'Occident (Flandre, Florence) :** Bonus `commerce +10 %` (3 650 j).
  - **Empire ottoman (Phocée) :** Malus `commerce -10 %` (Anatolie occidentale, 3 650 j).

### 1463 — Privilèges des quatre foires de Lyon (`foires_lyon_1463`)
- **Date :** 8 mars 1463 | **Zone :** Lyon / France / Genève / Savoie | **Type :** Événement conditionnel
- **Déclencheur :** Volonté royale de capter les flux bancaires et textiles alpins au détriment d'une foire voisine.
- **Texte pour le jeu :** En accordant quatre grandes foires franches annuelles à Lyon et en interdisant aux marchands du royaume de fréquenter Genève, le roi fait de la cité rhodanienne la grande chambre de compensation des lettres de change entre l'Italie, la France et l'Allemagne.
- **Impacts en jeu :**
  - **France (Lyon) :** Bonus `commerce +25 %` et `impot +10 %` (cellule de Lyon, permanent), `departs -15 %` (cellule, 3 650 j) ; Malus `impot -5 %` sur les foires franches initiales (730 j).
  - **Savoie / Genève :** Malus `commerce -20 %` (cellule de Genève, 3 650 j).

### 1472 — Fondation du *Monte dei Paschi di Siena* (`monte_dei_paschi`)
- **Date :** 4 mars 1472 | **Zone :** Sienne / Italie | **Type :** Étincelle datée
- **Déclencheur :** Diffusion des *Monti di Pietà* en Italie (dès 1462 à Pérouse).
- **Texte pour le jeu :** La république de Sienne fonde un mont-de-piété public pour prêter à faible intérêt aux paysans et aux artisans, afin de les soustraire à l'usure lors des années de disette. Ce crédit de proximité soutient les semailles et stabilise la vie des campagnes.
- **Impacts en jeu :**
  - **Option A — Financer des monts-de-piété publics :** Bonus `recolte +5 %` et `departs -15 %` (cellules urbaines, permanent), `concorde +1` ; Malus `impot -5 %` (dotation initiale, 1 095 j).
  - **Option B — Laisser le crédit aux prêteurs privés :** Bonus `impot +5 %` (taxes sur les banques privées, 1 095 j) ; Malus `departs +5 %` en disette.

### 1490 — Création du réseau postal Thurn und Taxis (`poste_thurn_taxis`)
- **Date :** 1490 (élargi en 1516) | **Zone :** Innsbruck / Bruxelles / Saint-Empire / Pays-Bas | **Type :** Étincelle datée
- **Déclencheur :** 1490 entre les terres autrichiennes et les Pays-Bas bourguignons.
- **Texte pour le jeu :** La famille de Tassis organise des relais de chevaux frais espacés de quelques lieues entre Innsbruck, Bruxelles, l'Espagne et l'Italie. Une dépêche franchit désormais les Alpes en cinq jours au lieu de trois semaines : les princes gouvernent plus vite et les marchands connaissent les prix avant leurs rivaux.
- **Impacts en jeu :**
  - **Puissances raccordées au réseau :** Bonus `commerce +10 %` (pays, permanent), `plume +25`, `sceau +25` ; Malus `impot -5 %` (entretien des relais, 1 825 j).

### 1494 — Fermeture du comptoir hanséatique de Novgorod (`fermeture_peterhof_1494`)
- **Date :** Novembre 1494 | **Zone :** Novgorod / Moscovie / Hanse | **Type :** Événement conditionnel
- **Déclencheur :** Souverain contrôlant un port dominé par une ligue marchande étrangère.
- **Texte pour le jeu :** Le grand-prince Ivan III fait fermer le *Peterhof*, comptoir fortifié de la Hanse à Novgorod, confisque les fourrures et la cire et emprisonne les marchands allemands. L'État russe veut commercer directement avec l'Europe sans l'intermédiaire des cités baltes.
- **Impacts en jeu :**
  - **Option A — Fermer le comptoir étranger :** Bonus `impot +15 %` (saisie et douanes propres, 1 825 j), `droit +10` ; Malus `commerce -25 %` (Novgorod, 1 825 j), `renom -10`.
  - **Option B — Maintenir les privilèges hanséatiques :** Bonus `commerce +15 %` (Novgorod, 1 825 j) ; Malus `impot -10 %` (exemptions, 1 825 j).

### 1494 — Liquidation de la Banque des Médicis et traité de Luca Pacioli (`comptabilite_pacioli_1494`)
- **Date :** 1494 | **Zone :** Venise / Florence / Europe marchande | **Type :** Étincelle datée
- **Déclencheur :** 1494 en Italie du Nord (diffusion par l'imprimerie).
- **Texte pour le jeu :** L'année même où la puissante banque des Médicis s'effondre sous les créances royales impayées, le moine mathématicien Luca Pacioli publie à Venise le premier traité imprimé de comptabilité en partie double. Bientôt, chaque grand marchand d'Europe sait lire ses profits, ses dettes et ses stocks en temps réel.
- **Impacts en jeu :**
  - **Cités et royaumes adoptant la comptabilité moderne :** Bonus `commerce +10 %` (pays, permanent), `impot +5 %` (meilleur contrôle des comptes, permanent), `plume +20`.
  - **Florence (si faillite bancaire) :** Malus `commerce -20 %` (cellule, 1 095 j), `concorde -1`.

---

## II. XVIe siècle (1500 – 1600)

### 1503 — Création de la *Casa de la Contratación* à Séville (`casa_contratacion_1503`)
- **Date :** 20 janvier 1503 | **Zone :** Séville / Espagne | **Type :** Étincelle datée (si découverte américaine)
- **Déclencheur :** Commerce transatlantique régulier ouvert par la Castille.
- **Texte pour le jeu :** La couronne crée à Séville une maison royale chargée d'enregistrer chaque navire, chaque cargaison et chaque lingot venu des Indes, et d'y prélever le quint royal. Séville devient le port le plus riche d'Occident, mais ce monopole étroit nourrit aussi la contrebande et la course.
- **Impacts en jeu :**
  - **Option A — Imposer le monopole strict d'un seul port :** Bonus `impot +20 %` (pays, 3 650 j), `commerce +25 %` (cellule de Séville, permanent) `[À venir : hors-carte]` ; Malus `commerce -10 %` (autres ports du pays, 3 650 j).
  - **Option B — Ouvrir le commerce colonial à tous les ports du royaume :** Bonus `commerce +15 %` (pays, permanent), `cout_chantier -5 %` ; Malus `impot -10 %` (contrôle douanier plus lâche, 3 650 j).

### 1519 — Le grand emprunt Fugger et le *Joachimsthaler* (`fugger_et_thaler_1519`)
- **Date :** 1519 | **Zone :** Augsbourg / Bohême / Saint-Empire | **Type :** Étincelle datée
- **Déclencheur :** Exploitation des mines de Joachimsthal (Bohême) et essor de la haute banque d'Augsbourg.
- **Texte pour le jeu :** Dans la vallée de Joachimsthal, on frappe une lourde pièce d'argent fin si fiable — le *thaler* — qu'elle devient la monnaie de référence du commerce européen. Au même moment, les banquiers Fugger prêtent une fortune colossale pour décider l'élection impériale, gageant leur crédit sur les mines de cuivre et d'argent.
- **Impacts en jeu :**
  - **Bohême et Saint-Empire :** Bonus `commerce +15 %` (standard monétaire fiable, permanent), `impot +15 %` (cellules minières, 3 650 j) `[Moteur : monnaie]`.
  - **Emprunteur souverain (option A — Emprunter aux banquiers contre des mines) :** Bonus `sceau +30`, `droit +15` ; Malus `impot -15 %` (revenus miniers aliénés, 3 650 j).

### 1531 — Inauguration de la Bourse d'Anvers (`bourse_anvers_1531`)
- **Date :** 1531 | **Zone :** Anvers / Pays-Bas | **Type :** Étincelle datée
- **Déclencheur :** 1531 en Flandre-Brabant (carrefour des épices portugaises, draps anglais et argent allemand).
- **Texte pour le jeu :** Anvers inaugure un vaste bâtiment à arcades ouvert aux marchands de toutes nations : poivre de Lisbonne, draps d'Angleterre, blé de la Baltique et dettes des rois s'y négocient chaque jour à heure fixe. C'est la première véritable bourse permanente d'Europe.
- **Impacts en jeu :**
  - **Maître d'Anvers (tant que le port reste ouvert) :** Bonus `commerce +30 %` (cellule d'Anvers, permanent), `impot +20 %` (cellule, permanent), `departs -20 %` (attraction marchande, 3 650 j), `renom +20`.

### 1544 – 1551 — La Grande Dévaluation anglaise (*Great Debasement*) (`grande_devaluation_1544`)
- **Date :** Mai 1544 – 1551 (corrigée en 1560–1561 par Élisabeth Ière) | **Zone :** Angleterre | **Type :** Événement conditionnel (modèle de manipulation monétaire)
- **Déclencheur :** Trésor vidé par une guerre coûteuse, incitant le souverain à abaisser la teneur en argent des pièces.
- **Texte pour le jeu :** À court de florins pour payer ses armées, la couronne refond la monnaie en remplaçant la moitié de l'argent fin par du cuivre. Les caisses se remplissent l'espace d'un an, mais les prix flambent aussitôt, les marchands étrangers refusent les pièces rognées et les bonnes pièces disparaissent dans les coffres.
- **Impacts en jeu :**
  - **Option A — Dévaluer la monnaie :** Bonus `impot +30 %` à court terme (365 j) `[Moteur : monnaie — baisse de la teneur]` ; Malus durable `commerce -25 %` (1 825 j), `cout_chantier +25 %` (1 825 j), `concorde -2`, `renom -15`.
  - **Option B — Refondre et assainir la monnaie (modèle Élisabeth 1560) :** Malus `impot -15 %` (coût de refonte, 730 j) ; Bonus `commerce +20 %` (3 650 j), `concorde +1`, `renom +15`, `droit +10`.

### 1545 – 1554 — Les mines de Potosí, Zacatecas et le procédé du *patio* (`choc_argent_potosi`)
- **Date :** Avril 1545 (Potosí), 1546 (Zacatecas), 1554 (amalgamation au mercure) | **Zone :** Hors-carte (Andes/Mexique) → Espagne → Toute l'Europe | **Type :** Étincelle datée (choc monétaire majeur)
- **Déclencheur :** Conquête américaine + milieu du XVIe siècle.
- **Texte pour le jeu :** Une montagne entière de minerai d'argent a été découverte dans les Andes à Potosí, bientôt rejointe par Zacatecas et par le procédé d'amalgamation au mercure. Des flottes chargées de lingots arrivent chaque année à Séville : l'argent abonde, mais son abondance même fait tripler puis quadrupler les prix du pain et des terres dans toute l'Europe.
- **Impacts en jeu :**
  - **Puissance recevant les flottes d'argent (Espagne) :** Bonus `impot +30 %` (pays, 3 650 j) `[Moteur : monnaie — injection massive de métal]` ; Malus `cout_chantier +30 %` (inflation locale, 3 650 j), `commerce -10 %` (perte de compétitivité artisanale, 3 650 j).
  - **Reste de l'Europe (Révolution des prix) :** Malus `cout_chantier +15 %` (3 650 j), `concorde -1` là où les salaires ne suivent pas ; Bonus `commerce +15 %` (monétarisation rapide des échanges, 3 650 j).

### 1555 — Charte de la *Muscovy Company* (`muscovy_company_1555`)
- **Date :** 6 février 1555 | **Zone :** Angleterre / Mer Blanche / Russie | **Type :** Étincelle datée
- **Déclencheur :** Expédition maritime contournant le cap Nord vers la Russie.
- **Texte pour le jeu :** En cherchant un passage vers la Chine par le Nord, des marins anglais ont atteint la mer Blanche et la cour du tsar à Moscou. La reine octroie une charte à la première grande société par actions d'Angleterre : bois, chanvre, suif et fourrures russes arrivent à Londres sans payer les péages de la Baltique.
- **Impacts en jeu :**
  - **Angleterre et Russie :** Bonus `commerce +15 %` (ports anglais et nord-russes, 3 650 j), `cout_chantier -10 %` (bois et cordages navals, 3 650 j), `plume +15`.

### 1557, 1575 et 1596 — Les banqueroutes souveraines d'Espagne (`banqueroute_souveraine`)
- **Date :** Juin 1557, septembre 1575 et novembre 1596 | **Zone :** Espagne / Gênes / Anvers / Europe financière | **Type :** Événement conditionnel (modèle de défaut souverain)
- **Déclencheur :** Service de la dette et solde des armées dépassant durablement les recettes fiscales.
- **Texte pour le jeu :** Malgré les galions d'Amérique, les intérêts des emprunts dévorent plusieurs années d'impôts d'avance. La couronne suspend brusquement ses paiements et convertit de force ses dettes à court terme en rentes perpétuelles : les banquiers d'Augsbourg et d'Anvers vacillent et les armées impayées menacent de se mutiner.
- **Impacts en jeu :**
  - **Option A — Déclarer la banqueroute et restructurer la dette :** Bonus `impot +15 %` net après 2 ans (allègement des intérêts, 1 825 j) ; Malus immédiat `commerce -25 %` (1 095 j), `cout_chantier +25 %` (1 095 j), `renom -25`, `concorde -2`, risque de mutinerie militaire.
  - **Option B — Augmenter brutalement l'impôt pour honorer les créanciers :** Malus `departs +25 %` (1 095 j), `recolte -10 %` (1 095 j), `concorde -2` ; Bonus `renom +10`, crédit bancaire sauvé.

### 1571 — Ouverture du *Royal Exchange* de Londres (`royal_exchange_1571`)
- **Date :** 23 janvier 1571 | **Zone :** Londres / Angleterre | **Type :** Étincelle datée
- **Déclencheur :** 1571 à Londres (après les troubles aux Pays-Bas menaçant Anvers).
- **Texte pour le jeu :** La reine Élisabeth inaugure la Bourse royale bâtie par Thomas Gresham sur le modèle d'Anvers. Les marchands anglais disposent enfin de leur propre marché central des changes, des assurances maritimes et des emprunts, affranchissant Londres des places continentales.
- **Impacts en jeu :**
  - **Angleterre :** Bonus `commerce +20 %` (cellule de Londres, permanent), `impot +10 %` (Londres, permanent), `renom +15`.

### 1581 — Fondation de la *Levant Company* (`levant_company_1581`)
- **Date :** 11 septembre 1581 (fusionnée en 1592) | **Zone :** Angleterre / Empire ottoman / Méditerranée | **Type :** Étincelle datée
- **Déclencheur :** Ouverture de relations commerciales directes entre une puissance du Nord et Constantinople.
- **Texte pour le jeu :** Des marchands londoniens obtiennent du sultan des privilèges commerciaux directs en Méditerranée orientale. Leurs vaisseaux ronds bien armés échangent les draps légers anglais contre la soie brute, le coton et les raisins du Levant, rognant l'antique monopole de Venise.
- **Impacts en jeu :**
  - **Angleterre et Empire ottoman :** Bonus `commerce +15 %` (ports concernés, 3 650 j), `sceau +15`.
  - **Venise :** Malus `commerce -10 %` (3 650 j).

### 1585 — Fermeture de l'Escaut et bascule d'Anvers vers Amsterdam (`bascule_anvers_amsterdam`)
- **Date :** Août 1585 | **Zone :** Anvers / Amsterdam / Pays-Bas | **Type :** Événement conditionnel
- **Déclencheur :** Scission armée des Pays-Bas avec blocus maritime d'un grand port fluvial.
- **Texte pour le jeu :** Après la reddition d'Anvers aux troupes espagnoles, les navires des Provinces-Unies verrouillent les bouches de l'Escaut. Des dizaines de milliers d'artisans textiles, d'imprimeurs, de banquiers et d'armateurs quittent le Brabant pour la Hollande : Amsterdam hérite du rôle de capitale économique de l'Europe.
- **Impacts en jeu :**
  - **Amsterdam / Hollande :** Bonus `commerce +35 %` (cellule, permanent), `natalite +10 %` (afflux de foyers, 1 825 j), `cout_chantier -15 %` (3 650 j).
  - **Anvers / Brabant :** Malus `commerce -40 %` (cellule, 3 650 j), `departs +35 %` (730 j), `impot -20 %` (3 650 j).

### 1587 — Fondation du *Banco della Piazza di Rialto* (`banco_rialto_1587`)
- **Date :** Avril 1587 | **Zone :** Venise | **Type :** Étincelle datée
- **Déclencheur :** Faillites bancaires privées dans une grande cité marchande.
- **Texte pour le jeu :** Après l'effondrement en chaîne de plusieurs banques privées, le Sénat de Venise crée une banque publique de dépôt et de virement tenue de garder intégralement en caisse le métal confié. Ce modèle sûr inspire bientôt toute l'Europe du Nord.
- **Impacts en jeu :**
  - **Venise :** Bonus `commerce +15 %` (cellule, permanent), `concorde +1`, `plume +15`.

### 1598 — Fermeture du *Steelyard* et déclin de la Hanse (`fermeture_steelyard_1598`)
- **Date :** 4 août 1598 | **Zone :** Londres / Angleterre / Ligue hanséatique | **Type :** Événement conditionnel
- **Déclencheur :** Puissance maritime nationale voulant expulser les privilèges douaniers d'une ligue étrangère.
- **Texte pour le jeu :** Élisabeth Ière révoque les privilèges séculaires des marchands allemands et fait fermer le *Steelyard* de Londres. Incapable d'imposer ses monopoles face aux États-nations anglais, néerlandais et suédois, la Ligue hanséatique s'efface peu à peu des mers du Nord.
- **Impacts en jeu :**
  - **Angleterre :** Bonus `commerce +15 %` et `impot +10 %` (Londres, 3 650 j), `renom +10`.
  - **Villes hanséatiques (Lübeck, Hambourg) :** Malus `commerce -20 %` (3 650 j), `impot -10 %` (3 650 j).

---

## III. XVIIe siècle (1600 – 1700)

### 1600 & 1602 — Compagnie anglaise des Indes (EIC) et Compagnie néerlandaise (VOC) (`compagnies_indes_1600_1602`)
- **Date :** 31 décembre 1600 (EIC) et 20 mars 1602 (VOC) | **Zone :** Londres / Amsterdam / Océan Indien | **Type :** Étincelle datée
- **Déclencheur :** Premiers voyages directs d'Europe du Nord vers les îles aux épices.
- **Texte pour le jeu :** Londres puis les États généraux néerlandais fondent de puissantes compagnies à charte dotées d'un capital permanent divisé en actions négociables en bourse, et du droit de bâtir des forts et de traiter en Asie. Le capitalisme par actions vient de naître et brise pour de bon le monopole ibérique des épices.
- **Impacts en jeu :**
  - **Provinces-Unies et Angleterre :** Bonus `commerce +30 %` (ports capitaux, permanent), `impot +15 %` (pays, permanent), `renom +20` `[À venir : hors-carte]`.
  - **Portugal / Espagne :** Malus `commerce -15 %` (Lisbonne, 3 650 j).

### 1609 — Fondation de la Banque d'Amsterdam (`banque_amsterdam_1609`)
- **Date :** 31 janvier 1609 | **Zone :** Amsterdam / Provinces-Unies | **Type :** Étincelle datée
- **Déclencheur :** Afflux de centaines de monnaies disparates dans le premier port d'Europe.
- **Texte pour le jeu :** Pour mettre fin à la confusion de centaines de pièces rognées qui circulent sur ses quais, Amsterdam fonde une banque publique de change garantissant une unité de compte invariable, le florin de banque. Toute l'Europe y dépose son métal précieux : le crédit néerlandais devient le moins cher du monde.
- **Impacts en jeu :**
  - **Provinces-Unies :** Bonus `commerce +25 %` (pays, permanent), `cout_chantier -15 %` (crédit abondant, permanent), `impot +10 %` (permanent), `plume +25` `[Moteur : monnaie]`.

### 1609 – 1614 — Expulsion des Morisques d'Espagne (`expulsion_morisques_1609`)
- **Date :** 9 avril 1609 – 1614 | **Zone :** Valence / Aragon / Castille / Maghreb | **Type :** Événement conditionnel
- **Déclencheur :** Pression confessionnelle extrême dans un royaume comptant une importante minorité agricole convertie.
- **Texte pour le jeu :** Par décret royal, près de trois cent mille Morisques — paysans irrigateurs, artisans de la soie et jardiniers — sont chassés d'Espagne et embarqués vers le Maghreb. Des villages entiers du royaume de Valence se vident, ruinant les seigneurs locaux, tandis que Tunis et le Maroc accueillent leur savoir-faire agricole.
- **Impacts en jeu :**
  - **Option A — Appliquer l'expulsion :** Bonus `droit +10`, `concorde +1` confessionnelle ; Malus massif `recolte -25 %` et `impot -20 %` (Valence/Aragon/Andalousie, 3 650 j), `departs +40 %` (730 j).
  - **Option B — Refuser l'expulsion :** Bonus `recolte +10 %` et `commerce +10 %` (Valence/Grenade, 3 650 j) ; Malus `droit -15`, `concorde -1`.
  - **Terres d'accueil au Maghreb (Tunis, Alger, Maroc) :** Bonus `recolte +10 %` et `commerce +10 %` (3 650 j).

### 1619 – 1623 — La crise monétaire *Kipper und Wipper* (`crise_kipper_wipper`)
- **Date :** 1619 – 1623 | **Zone :** Saint-Empire | **Type :** Événement conditionnel
- **Déclencheur :** Guerre de Trente Ans + multiplication d'ateliers monétaires princiers frappant des pièces dégradées.
- **Texte pour le jeu :** Pour payer leurs régiments, des dizaines de princes allemands ouvrent des ateliers clandestins qui rognent et falsifient la petite monnaie de cuivre et d'argent. Les paysans refusent de livrer leur grain contre ces pièces sans valeur : les prix s'envolent et les émeutes de la faim éclatent dans les villes.
- **Impacts en jeu :**
  - **Provinces touchées :** Malus `commerce -30 %` (1 460 j), `recolte -10 %` (rétention des livraisons, 1 095 j), `cout_chantier +35 %` (1 460 j), `concorde -2` `[Moteur : monnaie]`.

### 1637 — La Tulipomanie (`tulipomanie_1637`)
- **Date :** Février 1637 | **Zone :** Provinces-Unies (Haarlem, Amsterdam) | **Type :** Événement conditionnel
- **Déclencheur :** Abondance de crédit et spéculation marchande intense dans une province très riche.
- **Texte pour le jeu :** Des bulbes de tulipes rares venus de l'Empire ottoman s'échangent à terme dans les tavernes de Hollande au prix d'une maison de maître. En février, les acheteurs manquent soudainement à Haarlem et les cours s'effondrent en quelques jours : la première grande bulle spéculative de l'histoire éclate.
- **Impacts en jeu :**
  - **Option A — Annuler les contrats spéculatifs à vil prix :** Malus `commerce -15 %` (Hollande, 365 j), `renom -5` ; Bonus `concorde +1` (évite les faillites en chaîne).
  - **Option B — Exiger l'exécution stricte des contrats :** Malus `concorde -1`, `commerce -20 %` (730 j), `departs +10 %` ; Bonus `droit +5`.

### 1651 — Les *Navigation Acts* anglais (`navigation_acts_1651`)
- **Date :** 9 octobre 1651 | **Zone :** Angleterre / Mer du Nord / Colonies | **Type :** Événement conditionnel
- **Déclencheur :** Puissance maritime décidée à briser le monopole de transport d'un voisin marchand.
- **Texte pour le jeu :** Le Parlement anglais interdit l'importation de marchandises en Angleterre et dans ses colonies sur d'autres navires que des vaisseaux anglais ou ceux du pays d'origine. Ce coup de force protectionniste vise droit au cœur de la flotte marchande néerlandaise et déclenche la guerre en mer du Nord.
- **Impacts en jeu :**
  - **Option A — Promulguer les Actes de Navigation :** Bonus `commerce +20 %` (Angleterre, permanent), `cout_chantier -10 %` (chantiers navals, 3 650 j), `impot +10 %` ; Malus `[Moteur : guerre/paix — tension armée avec les Provinces-Unies]`.
  - **Option B — Garder les ports ouverts au libre fret :** Bonus `commerce +5 %` immédiat, `sceau +15` ; la flotte étrangère garde le fret.

### 1664 – 1683 — Le Colbertisme et les manufactures royales (`colbertisme_1664`)
- **Date :** 1664 – 1683 (Canal du Midi inauguré en 1681) | **Zone :** France | **Type :** Événement conditionnel
- **Déclencheur :** Monarchie centralisée voulant réduire ses importations et bâtir une industrie nationale.
- **Texte pour le jeu :** Persuadé que la puissance d'un royaume se mesure à l'argent qu'il retient chez lui, Colbert érige des tarifs douaniers protecteurs, fonde des manufactures royales de draps, de glaces et d'armes, creuse le canal du Midi entre deux mers et lance la Compagnie des Indes orientales.
- **Impacts en jeu :**
  - **Option A — Appliquer le programme mercantiliste complet :** Bonus `commerce +15 %` (intérieur, permanent), `impot +15 %` (3 650 j), `cout_chantier -10 %` (3 650 j), `plume +25` ; Malus `recolte -5 %` (prix du blé maintenu bas pour les ateliers, 3 650 j), tensions douanières avec les voisins.
  - **Option B — Privilégier la liberté agricole :** Bonus `recolte +10 %` (3 650 j), `concorde +1` ; croissance manufacturière moindre.

### 1694 — Fondation de la Banque d'Angleterre (`banque_angleterre_1694`)
- **Date :** 27 juillet 1694 | **Zone :** Londres / Angleterre | **Type :** Étincelle datée
- **Déclencheur :** Monarchie parlementaire en guerre longue cherchant un crédit public stable à faible taux.
- **Texte pour le jeu :** Pour financer la flotte et la guerre sur le continent sans ruiner le royaume, le Parlement garantit une banque nationale privée qui prête à l'État et émet des billets convertibles en or. La dette publique britannique devient un placement sûr, donnant à Londres un levier financier sans égal en Europe.
- **Impacts en jeu :**
  - **Angleterre / Grande-Bretagne :** Bonus `impot +20 %` (capacité financière durable, permanent), `commerce +20 %` (permanent), `cout_chantier -15 %` (permanent), `plume +30`, `renom +15`.

---

## IV. XVIIIe siècle (1700 – 1800)

### 1709 — La fonte au coke d'Abraham Darby (`fonte_coke_darby_1709`)
- **Date :** 1709 | **Zone :** Angleterre (Coalbrookdale) | **Type :** Étincelle datée (étincelle industrielle)
- **Déclencheur :** 1709 dans une province riche en houille et en fer, lorsque les forêts reculent.
- **Texte pour le jeu :** Dans sa forge de Coalbrookdale, le maître de forges Abraham Darby parvient à fondre le minerai de fer avec du coke tiré du charbon de terre au lieu du charbon de bois. Libérée des limites de la forêt, la sidérurgie peut désormais produire en masse canons, outils agricoles et pièces de machines.
- **Impacts en jeu :**
  - **Provinces houillères et pays adoptants :** Bonus `cout_chantier -20 %` et `duree_chantier -15 %` (permanent), `commerce +15 %` (permanent), `epee +20` `[À venir : technique — entrée dans l'âge du charbon]`.

### 1720 — Le Système de Law et la bulle des Mers du Sud (`krach_1720_law_south_sea`)
- **Date :** Mai – novembre 1720 | **Zone :** France (Paris) et Grande-Bretagne (Londres) | **Type :** Événement conditionnel
- **Déclencheur :** Dette souveraine colossale après grande guerre + tentative de la convertir en actions coloniales et papier-monnaie.
- **Texte pour le jeu :** Pour effacer la dette laissée par les guerres, le financier John Law émet des billets garantis par les promesses de la Compagnie du Mississippi ; à Londres, la Compagnie des Mers du Sud enflamme le même vertige. Lorsque les porteurs réclament leurs espèces métalliques, les deux bulles éclatent dans une panique retentissante.
- **Impacts en jeu :**
  - **Option A — Tenter le papier-monnaie sans encaisse métallique suffisante :** Bonus `impot +25 %` la première année (365 j), puis krach : Malus `commerce -30 %` (1 460 j), `concorde -2`, `droit -15`, `renom -15` `[Moteur : monnaie]`.
  - **Option B — Amortir lentement la dette par l'impôt et l'encaisse réelle :** Malus `impot -10 %` net (1 825 j) ; Bonus `concorde +1`, stabilité financière préservée.

### 1730 – 1780 — Révolution agricole : assolement quadriennal et *Enclosures* (`revolution_agricole_1730`)
- **Date :** Années 1730 – 1790 | **Zone :** Grande-Bretagne / Pays-Bas → Europe du Nord-Ouest | **Type :** Étincelle datée + choix social
- **Déclencheur :** Diffusion des cultures fourragères (trèfle, navet) supprimant la jachère et clôture des communaux.
- **Texte pour le jeu :** En alternant blé, navets, orge et trèfle sans laisser de terre en jachère, les grands domaines nourrissent bien plus de bétail, fument mieux leurs champs et doublent leurs rendements. Mais la clôture des prés communaux chasse les petits paysans sans terre vers les villes et les ateliers.
- **Impacts en jeu :**
  - **Option A — Généraliser les clôtures (*Enclosure Acts*) :** Bonus `recolte +25 %` (pays, permanent), `impot +10 %` (permanent), `natalite +10 %` ; Malus `departs +25 %` (exode rural vers les bourgs, 3 650 j), `concorde -1`.
  - **Option B — Diffuser l'assolement sans supprimer les communaux :** Bonus `recolte +12 %` (permanent), `concorde +1` ; exode rural contenu (`departs -5 %`).

### 1764 – 1769 — Mécanisation textile (*Spinning Jenny*, *Water Frame*) et vapeur de Watt (`revolution_industrielle_1769`)
- **Date :** 1764 (Hargreaves), 1769 (Arkwright et brevet de James Watt) | **Zone :** Grande-Bretagne (Midlands, Lancashire, Écosse) | **Type :** Étincelle datée majeure
- **Déclencheur :** 1765–1775 dans un pays disposant de charbon, de capitaux bancaires et d'un fort marché textile.
- **Texte pour le jeu :** Des métiers à filer mécaniques multiplient la production d'un seul ouvrier, tandis que l'ingénieur James Watt perfectionne la machine à vapeur grâce à un condenseur séparé qui divise par trois sa consommation de charbon. L'usine mécanisée naît, affranchie des caprices de l'eau et du vent.
- **Impacts en jeu :**
  - **Foyer industriel et pays adoptants :** Bonus `commerce +35 %` (permanent), `cout_chantier -20 %` (permanent), `duree_chantier -20 %` (permanent), `impot +20 %` (permanent), `plume +30` ; Malus `mort_ordinaire +10 %` et `concorde -1` (entassement urbain et révoltes ouvrières brise-machines, 3 650 j).

### 1776 — *La Richesse des Nations* d'Adam Smith (`richesse_des_nations_1776`)
- **Date :** 9 mars 1776 | **Zone :** Écosse / Grande-Bretagne → Europe | **Type :** Étincelle datée
- **Déclencheur :** 1776 en Europe occidentale (diffusion par l'imprimerie).
- **Texte pour le jeu :** Le philosophe écossais Adam Smith publie une attaque méthodique contre les monopoles, les corporations et les barrières mercantilistes : la richesse d'un pays ne réside pas dans son stock d'or, mais dans le travail, la division des tâches et la liberté des échanges.
- **Impacts en jeu :**
  - **Option A — Alléger corporations et douanes intérieures :** Bonus `commerce +20 %` (pays, permanent), `cout_chantier -10 %` (permanent), `plume +20` ; Malus `concorde -1` (colère des guildes et métiers protégés, 1 095 j).
  - **Option B — Maintenir les guildes et monopoles :** Bonus `concorde +1`, `impot +5 %` (vente de maîtrises, 1 825 j) ; perte de dynamisme commercial.

### 1786 — Traité de commerce Eden-Rayneval (`traite_eden_1786`)
- **Date :** 26 septembre 1786 | **Zone :** Grande-Bretagne / France | **Type :** Événement conditionnel
- **Déclencheur :** Accord de libre-échange entre une puissance déjà mécanisée et un voisin encore artisanal.
- **Texte pour le jeu :** Paris et Londres abaissent réciproquement leurs droits de douane : les vins français entrent mieux en Angleterre, mais les cotonnades et faïences mécanisées britanniques inondent la France et mettent au chômage des dizaines de milliers d'ouvriers de Normandie et de Picardie.
- **Impacts en jeu :**
  - **Puissance industrialisée :** Bonus `commerce +20 %` (3 650 j), `impot +10 %` (3 650 j).
  - **Puissance encore artisanale :** Bonus `commerce +10 %` (provinces viticoles, 1 825 j) ; Malus `concorde -1`, `departs +15 %` (provinces textiles, 1 825 j).

### 1790 – 1796 — Les assignats et l'hyperinflation révolutionnaire (`crise_assignats_1790`)
- **Date :** Avril 1790 – février 1796 | **Zone :** France | **Type :** Événement conditionnel
- **Déclencheur :** Émission massive de papier-monnaie adossé à des biens confisqués pour financer une guerre générale.
- **Texte pour le jeu :** Pour éponger la dette et armer la République, l'Assemblée émet des billets — les assignats — gagés sur les biens confisqués du clergé. Imprimés sans mesure face à la guerre, ils perdent presque toute leur valeur : les paysans refusent de livrer leur blé et l'État doit instaurer le prix maximum et les réquisitions.
- **Impacts en jeu :**
  - **Option A — Imprimer davantage et décréter le Maximum :** Bonus `levee +20 %` et `prelevement +25 %` (réquisitions de guerre, 1 095 j) ; Malus `commerce -35 %` (1 460 j), `recolte -15 %` (1 095 j), `concorde -2` `[Moteur : monnaie]`.
  - **Option B — Revenir brutalement à la monnaie métallique :** Malus `impot -20 %` (730 j) ; Bonus `commerce +20 %` (1 825 j), `concorde +1`.

### 1800 — Fondation de la Banque de France (`banque_de_france_1800`)
- **Date :** 18 janvier 1800 | **Zone :** Paris / France | **Type :** Étincelle datée
- **Déclencheur :** Sortie d'une décennie d'inflation monétaire ; restauration du crédit métallique.
- **Texte pour le jeu :** Après la tourmente des assignats, le Consulat fonde la Banque de France pour escompter les effets de commerce et émettre des billets strictement garantis par des réserves d'or et d'argent. La confiance revient sur les marchés et l'État retrouve une assise financière solide.
- **Impacts en jeu :**
  - **France :** Bonus `commerce +20 %` (pays, permanent), `impot +15 %` (permanent), `cout_chantier -10 %` (3 650 j), `concorde +1`, `plume +20`.
