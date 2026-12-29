# Les tests du jeu

## La règle d'admission

Un test existe s'il protège **l'une de ces trois choses**, et seulement :

1. un **invariant physique** — la masse se conserve, l'adjacence est
   symétrique, une dette ne se rembourse pas plus vite que le surplus ;
2. une **règle de jeu visible** — on ne mange pas deux fois, on a faim,
   puis on meurt ;
3. le **déterminisme** — même graine, même monde.

Un test qui protège une étape de processus, un compteur de coût, une
constante justifiée par un document, ou un mode d'automatisation n'a pas
sa place ici.

Corollaire : **ne pas ajouter un fichier de test par lot.** Un nouveau lot
ajoute ses cas dans le fichier qui porte déjà l'invariant concerné.

## Ce que porte chaque fichier

| fichier | ce qu'il protège |
|---|---|
| `test_survie.py` | faim, dette alimentaire, mortalité, direction du modèle de survie |
| `test_commerce.py` | conservation de la masse, un kg ne nourrit qu'une fois, pas de sur-livraison |
| `test_province.py` | la province est dérivée, jamais stockée |
| `test_determinisme.py` | même graine, même monde ; départage stable des égalités ; fige le monde avec prélèvement |
| `test_ville1400.py` | la ville de 1400 se dérive des foyers du bourg et reste la même après une année |
| `test_monde.py` | chargement de la carte, ligne de commande, schéma du snapshot ; le service local rend la photographie ; l'horloge avance à la vitesse choisie, une lecture n'attend pas un tick ; le juge relit la raison de la route vers le champ, sans sim/ia.py ; chaque raison de route est lue selon sa règle ; les quatre tests de la partie jouée sont aussi joués 100 jours avec le programme branché par le test |
| `test_no_hardcoded.py` | aucun nombre magique dans le moteur |
| `test_write_coverage.py` | tout champ du modèle est écrit quelque part et lu quelque part |
| `test_flux.py` | exactitude des flux sur trente jours, mouvements bruts, neutralité des empreintes et budget du tick, avec contre-épreuves |
| `test_maisons_servies.py` | liste et fiches HTTP de toutes les maisons, flux exacts, noms, absences, refus, publication figée et cache à la demande ; contre-épreuves et médianes de publication |
| `test_convois.py` | la table du dû au suzerain, ses retenues hors carte et la durée de route d'un lieu jusqu'au siège de son maître, calculée une fois et laissée hors du tick |
| `test_epreuve_enceinte.py` | la preuve de bout en bout de l'enceinte : gestes, salaires, achèvement, portes, même monde |
| `test_programme_ia.py` | le programme de l'IA : la route vers le champ, ses conditions et sa raison, pure, avec contre-épreuves |
| `test_intentions.py` | le dépôt, le refus et le service des intentions ; les tests du dépôt, du choix, des copies, de la raison, du refus compté et de la base de l'IA sont joués avec l'ancienne règle et avec le programme branché par le test |

```bash
py -m pytest sim/tests/ -q
```

`test_prelevement.py` protège le dû au suzerain, sa cascade et la conservation, les pertes et délais de convoi, les parts, le déterminisme à part nulle et la calibration de la part coutumière sur un an.

`mesure_du_tick.py` garantit que tout test de budget du tick chronomètre par `chronometrer_les_jours` : un monde chargé seul, figé hors du ramasse-miettes comme dans le service, et le ramasse-miettes rendu à la fin même en cas d'échec.

Les preuves `test_departs_tick_` exercent les départs actifs et leur conservation ;
`test_departs_budget_comparaison` mesure leur coût. Les références historiques
explicitement isolées par `taux_annuel_de_depart` remplacé par 0 décrivent le monde sans mieux-vivre ;
les autres preuves gardent les départs actifs.

Recensement des références lors du branchement des départs (ticks par course) :

| Épreuves | Invariant, durée et décision |
|---|---|
| `test_determinisme.py::test_tick_bit_pres_sur_une_annee`, `test_registre_bit_pres`, `test_grenier_bit_pres` | 365 ticks (puis 2 pour le grenier plein) : actif, les deux courses rejouent le tick courant ; les helpers anciens, le registre et le grenier vide doivent rester équivalents. |
| `test_determinisme.py::test_maitre_tick`, `test_noms_purete_et_tick` | 1 et 3 ticks : actif, aucune lecture de maître, registre ou noms ; aucune référence de peuplement. |
| `test_foyers.py::test_bit`, `test_un_an`, `test_bras_suffisent_un_an` | 365 ticks, contre-épreuves de 30 : actif, équivalence des foyers, sommes et bras suffisants restent des invariants du monde courant. |
| `test_prelevement.py::test_la_part_coutumiere_ne_vide_pas_les_villages`, `test_la_part_coutumiere_tient_a_un_millieme_d_habitants` | 365 ticks du monde livré par part (0, la coutume, 0,10), puis les deux dernières avec un millième d'habitants de plus ou de moins : actif ; après l'année, les lieux ont au moins autant de jours de réserve qu'au départ, et 0,10 échoue. |
| `test_prelevement.py::test_conservation_sur_un_an`, `test_charge_et_jours_de_bar`, `test_bar_paie_les_valois`, `test_deux_etages_et_pyramide_videe`, `test_le_suzerain_paie_a_son_tour` | 365 ticks, puis horizons dérivés des routes, 30 ticks et appels directs : actif, conservation et dû calculé sur les récoltes observées ; le dû ne change pas les populations. |
| `test_lieux.py::test_cellule_depend_du_contenu_des_lieux`, `test_tick_repartit_sur_une_annee_et_suit_les_ecritures`, `test_dette_et_faim_des_lieux`, `test_dette_a_un_effet_sur_le_monde`, `test_tick_sans_partage_general_apres_migration` | 30 puis 10, 365 puis 1, 60 puis 1, 60, et 1 tick : actif, conservation, effets locaux, dettes et absence de repartage restent exigés, montages modifiés compris. |
| `test_distribution_interieure.py::test_identique_quand_chemins_suffisent`, `test_monde_ressent_la_distribution`, `test_bourg_miniers_ont_faim`, `test_route_nourrit_le_bourg`, `test_route_vers_le_desert`, `test_sans_route`, `test_route_sans_maitre` | 30, 120, 60, puis courses de routes de 30 ticks et sondes de 1 : taux nul seulement pour `test_monde_ressent_la_distribution`, qui compare le peuplement ancien des bourgs (rouge avec départs actifs) ; les autres restent actifs, y compris consommation gratuite, capacité nulle et route neutre. |
| `test_distribution_interieure.py::test_ville_affamee_le_bourg_tire_le_grain_de_ses_champs_au_rayon`, `test_ville_affamee_seule_change_au_tick`, `test_avec_un_rayon_de_un_le_tick_est_celui_d_avant` | Un tick du monde de 1400, le bourg de Paris vidé : ses champs lui envoient jusqu'à R × c chacun, après leur ration, sans kilo créé ; hors des villes affamées la consommation est celle d'avant au bit près, et avec R = 1 tout le tick l'est ; actif. |
| `test_commerce.py::test_kg_transportes_augmente_avec_mer`, `test_cellule_sans_production_survit_avec_capacite_derivee`, `test_cellule_sans_production_depérit_avec_capacite_plate`, `test_index_aretes_premiere_entree_repli_et_tick_suivant` | Année CLI, borne dérivée de mortalité, puis 2 ticks : actif, transport, survie sans lieux et reconstruction des arêtes ; les autres montages commerciaux sans lieux jouent 1 tick et les migrations directes restent intactes. |
| `test_monde.py::test_cellules_minieres_produisent_moins_et_portent_moins_de_monde`, `test_ateliers_sans_geste`, `test_logement_monde_inchange`, `test_plan_service_base_constante_et_calculee_une_fois` | Réserve initiale + borne de mortalité, 10, 10 et 365 ticks : actif, production, neutralité des vues et base constante ; les empreintes embarquées du service à 3 et 4 ticks restent actives. |
| `test_determinisme.py::test_part_bit_pres`, `test_prelevement_bit_pres`, `test_du_au_suzerain_bit_pres` | Points 1, 3 et 20, graines 0 et 42 : actif, empreintes épinglées (l'appel des villes affamées change les points 1, 3 et 20), contre-épreuves inchangées ; les autres rejeux (200, 30, 25, 20, 12 ou 10 ticks) comparent le monde courant. |
| `test_commerce.py::test_reserve_ville_affamee_*`, `test_conservation_ville_affamee_*` | Réserve de 21 jours des villes affamées : cas posés à la main, donnée de `commerce.toml`, puis 365 jours du monde de 1400 joués deux fois (réserve du dépôt, puis N = 1) ; actif. Avec N = 1 ou sans relevé des champs, le monde est celui d'avant, au bit près. |
| `test_commerce.py::test_appel_ville_affamee_*`, `test_rayon_ville_affamee_*`, `test_grain_monte_vers_les_villes_un_an`, `test_conservation_appel_ville_affamee_*` | L'appel (P = 1,0) et le rayon (R = 6) des villes affamées, sur leurs arêtes et, à la consommation, sur leurs chemins intérieurs : cas posés à la main, données de `commerce.toml`, puis 365 jours du monde de 1400 joués deux fois (données du dépôt, puis sous `couper_l_appel_des_villes`) et 30 jours de conservation ; actif. Avec P = 0 et R = 1, ou sans relevé des champs, le monde est celui d'avant, au bit près. |
| `test_famine.py`, `test_evenements_a_choix.py`, et le décor de `sim/tests/disette.py` | 60 ticks pour la pose, 30, 60 et 90 pour les événements : le monde de 1400 mange à sa faim, la cause se pose par la disette du bourg de la cellule 10391, qui perd son grenier au chargement et sa récolte à chaque tick (kilos retirés notés) ; sa faim dure du tick 0 au tick 13, la famine se pose au tick 7 et l'événement de `plausible-10391-0` s'ouvre au tick 30. Ni la règle de la famine, ni le commerce, ni les tirages ne changent. Le décor prend les cellules (`cellules`, 10391 par défaut) et la durée de la perte (`jours`, toujours par défaut) ; `perdre_la_recolte` retire la seule récolte, et celle de tous les lieux avec `champs`. |
| `test_survie.py::test_grenier_formule_et_contre_epreuves`, `test_la_survie_repond_a_la_mortalite`, `test_lieux.py::test_metiers_lus_a_l_amorcage_bras_calibres`, `test_guerre.py` (`_campagne`), `vues/chronique/tests/test_chronique.py::test_les_champs_mobiles_sont_mesures_et_pas_declares` | La même disette, sur le commerce du monde : les villes déficitaires perdent la récolte de tous leurs lieux (1 tick ; avec leur grenier aucune n'a faim, sans lui la dette atteint au moins 1 kg) ; les bourgs de toutes les villes perdent grenier et récolte (200 ticks, trois régimes de mortalité, mortalité sourde en contre-épreuve) ; les villes de mineurs 10191 et 10262 pendant 6 jours (30 ticks, bras sourds aux métiers en contre-épreuve) ; la place assiégée perd sa récolte toute la campagne (sans disette, aucun mort sous les armes) ; la cellule 10391, photographiée pendant la faim (10 ticks) puis à 30. |
| `test_modificateurs.py::test_sans_modificateur_la_photographie_a_365_jours_est_celle_d_avant`, et les épreuves de `sim/tests/amorcage_d_avant.py` | 365 ticks et décor d'avant la soudure : `garder_le_commerce_d_avant` (N = 1, et `couper_l_appel_des_villes`, P = 0 et R = 1) les garde dans le monde d'avant la réserve et l'appel des villes affamées ; avec 21 jours, la réserve ne mord qu'à partir du 123e jour, les empreintes de moins de 100 ticks sur le monde de la soudure ne bougent donc pas. |

Les cas `ouverture` de `test_intentions.py` protègent les refus sans effet, la
réservation du grain, l'application sans registre et la garde du service. Ceux
de `test_prelevement.py` suivent la conservation des secours, leurs pertes et
délais, la baisse des dettes, la livraison au lieu et les octets déterministes.
Les contre-épreuves neutralisent le retrait ou l'arrivée, ignorent l'attente
ou relisent le maître : les assertions doivent alors échouer.
