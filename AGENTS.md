# AGENTS.md — les règles, en une page

Forge est un jeu de grande stratégie sur l'Europe de 1400 : on y joue une
dynastie à la manière de Crusader Kings, sur une carte à la manière d'Europa
Universalis, avec des villes bâties à la main à la manière de Manor Lords et des
batailles menées en 3D à la manière de Total War, dans **une seule simulation**
([docs/VISION.md](docs/VISION.md)). La première version est un seul pays où tout
y est, **la Savoie**. Deux chaînes font avancer le jeu chaque jour d'après la
feuille de route ([CAP.md](CAP.md)). Tout s'écrit en **français clair**.

## 1. Les deux chaînes

| chaîne | où | qui | quoi |
|---|---|---|---|
| **simulation** (S) | le VPS | Opus 5.6 pilote, Sonnet 5.6 code en sous-agent | le monde : `jeu/` |
| **ville** (V) | le PC | Opus 5.6 seul | tout Unity : `3d/`, la ville en alternance avec la carte, l'interface et la bataille |

- **Une fonctionnalité = une session = plusieurs petites PR.** La session prend
  la première fonctionnalité « à faire » de sa lettre et la mène jusqu'à son
  « Fini quand », sans relecteur, sans verdict et sans attendre personne.
- **Un seul contrôle** : jouer les tests de ce qu'on touche, puis la CI rapide,
  qui fusionne seule.
- **Chaque dimanche**, une session Opus 5.6 met `CAP.md` à jour et l'applique.
  Le propriétaire le corrige quand il veut.
- **Une chaîne ne touche jamais** `atelier/`, `.github/`, `atelier.toml`,
  `AGENTS.md`, `CLAUDE.md` ; dans `CAP.md`, elle ne change que la ligne d'état de
  sa fonctionnalité.
- **Une question se tranche seule** : le choix réversible, dit dans la PR.
  L'irréversible, l'argent et les droits ne se font pas sans le propriétaire.

Une journée, les arrêts, les interrupteurs :
[docs/WORKFLOW.md](docs/WORKFLOW.md). Les modèles et le rythme :
[`atelier.toml`](atelier.toml).

## 2. Le mode direct

Les chaînes, comme toute session que le propriétaire ouvre, travaillent ainsi :

1. une branche `direct/<sujet>` partie de `origin/master`, dans un worktree
   (`git worktree add .atelier/direct/<sujet> -b direct/<sujet> origin/master`) :
   la copie principale reste sur master, c'est de là que tournent les chaînes ;
2. une PR, puis `gh pr merge --auto --squash` : elle entre seule sur CI verte.

Une session ouverte par le propriétaire regarde d'abord les PR en cours
(`gh pr list`) et prévient si l'une touche les mêmes fichiers.

## 3. Les principes du jeu, non négociables

Leur raison est dans [docs/VISION.md](docs/VISION.md), dans le même ordre.

1. **Une seule simulation** : `jeu/sim/`. Les vues (carte, ville, tableau)
   lisent ; elles ne décident jamais un nombre. La bataille se calcule dans
   `sim/` avec les hommes et le terrain du monde, et lui rend ses pertes.
2. **Des modificateurs partout, sur un monde physique.** Un modificateur a
   un nom, une source, une cible, une grandeur du moteur, une valeur, une
   durée ; il change un taux, ne remplace pas la cause qu'il nomme et ne crée
   jamais un kilo ni une pièce. Ses chiffres vivent dans `jeu/data/`.
3. **L'économie est physique.** Tout kilo et toute pièce ont une origine, un
   transport, un stockage, une destination.
4. **L'IA a les outils du joueur.** Tout geste est une intention déposée dans
   `sim/` ; l'IA passe par le même chemin, sans bonus. Un geste de jeu qui
   n'existe qu'en 3D n'existe pas.
5. **Les rails posent un fait, jamais une issue.**
6. **Chaque décision pèse.** Les gestes demandés au joueur par année de jeu
   ne grandissent pas avec son royaume ; ce qui se répète se délègue.
7. **Réel quand on sait, plausible sinon.** Niveau 1 : juste dans les grandes
   lignes, obligatoire. Niveau 2 : plausible, jamais sourcé. Niveau 3 : pas
   simulé. Toute PR qui touche le monde dit son niveau.
8. **Une capacité n'existe que si sa preuve peut échouer.** Prouver le rouge
   d'abord ; un échantillon vide échoue. **Un changement du monde met à jour
   les tests qu'il touche, dans la même PR, en disant pourquoi** : un test
   juge le monde livré, jamais un « monde d'avant » gardé pour lui. Les
   longues preuves (un an, dix ans) tournent la nuit et ne bloquent pas une
   fusion. Un parcours réussi par script prouve que le chemin existe, pas
   qu'un joueur le trouve.

`cell_id` est la seule clé spatiale ; ce qui s'en dérive (province, bourg,
lieu) ne se stocke pas comme une seconde clé ([jeu/sim/MODELE.md](jeu/sim/MODELE.md)).

## 4. Les règles payées par un vrai défaut

- `py` sur Windows, `python3` sur Linux, jamais `python` nu.
- Un contrôle **dérive** sa référence des données ; `-1` veut dire « non
  calculé », `0` est une mesure. Une absence de donnée se **déclare**.
- **Jouer les tests de ce qu'on touche avant de rendre la main**, jamais la
  suite entière ni une simulation longue sur le VPS (deux processeurs).
- **Regarder les captures et jouer le build soi-même** : des suites vertes
  ont laissé passer des défauts visibles à l'œil.
- **Un commentaire dit ce que le code fait et la contrainte qu'il respecte**,
  jamais une date, un numéro de PR, une décision ou un auteur.
- Sous `bash -e` (la CI), un code de retour se lit par `cmd || code=$?`.
- **Jamais un pack de l'Asset Store dans git** (le dépôt est public) :
  `**/Assets/Vendor/` est ignoré.
- Jamais de force-push sur master ; jamais de secret affiché ni committé.

## 5. Où vit quoi

| chemin | quoi | ses règles |
|---|---|---|
| `jeu/` | le jeu en Python : `sim/` (le moteur), `data/` (la carte figée et les chiffres), `vues/`, `forge/` (la commande de bout en bout), `ville/` (le contrat avec Unity) | [jeu/sim/CLAUDE.md](jeu/sim/CLAUDE.md) |
| `3d/` | `unity/` (le projet unique : la carte, l'interface, Chambéry et la ville du désert), `local3d/` (Blender), `archives/` (les prototypes qui dorment) | [3d/unity/CLAUDE.md](3d/unity/CLAUDE.md) |
| `atelier/` | les deux chaînes : le passage, les consignes, le réveil du VPS | [atelier/CLAUDE.md](atelier/CLAUDE.md) |
| `pc/` | les lanceurs Windows | |
| `docs/` | la vision, le workflow, l'architecture, la direction artistique | |

Les commandes pour tester et lancer le jeu : [CLAUDE.md](CLAUDE.md).
