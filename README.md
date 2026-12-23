# Forge

**Un jeu de grande stratégie sur l'Europe réelle, de 1400 à 1900, bâti sur une
seule simulation.**

On joue une dynastie réelle de 1400, du roi au petit seigneur, de génération en
génération. On mène son pays sur la carte comme dans Europa Universalis IV, on
trace et on bâtit ses villes à la main comme dans Manor Lords, on conduit ses
batailles en 3D comme dans Total War, et la famille aime, se marie et complote
comme dans Crusader Kings. La terre se gagne et se perd par la guerre,
l'héritage, le mariage, l'argent et la révolte, contre des dynasties que joue une
IA qui a exactement les mêmes outils. On perd quand la dynastie n'a plus de terre.

Ce qui n'existe nulle part ailleurs, c'est que tout cela tient dans **un seul
monde simulé**, qui tourne sans le joueur : le mur qu'on bâtit est celui que
l'ennemi attaque, le soldat qui tombe manque à la moisson, et sous les
modificateurs il y a des gens, des kilos et des causes — un moulin à +10 % récolte
vraiment 10 % de grain en plus, qui se transporte et se mange.

**C'est le jeu visé, et tout n'y est pas encore.** La première version est un seul
pays où tout y est, la Savoie ; [CAP.md](CAP.md) dit ce qui existe et ce qui
manque.

| pour savoir | lire |
|---|---|
| où on va, dans quel ordre (la feuille de route et ses prompts) | [CAP.md](CAP.md) |
| où on en est | l'issue **« Feuille de route du … »** de la semaine |
| ce que le jeu doit devenir | [docs/VISION.md](docs/VISION.md) |
| comment le monde fonctionne | [jeu/sim/MODELE.md](jeu/sim/MODELE.md) |
| les règles, en une page | [AGENTS.md](AGENTS.md) |
| les deux chaînes qui font avancer le jeu | [docs/WORKFLOW.md](docs/WORKFLOW.md) |
| tester et lancer le jeu | [CLAUDE.md](CLAUDE.md) |

## Essayer en une minute

```bash
cd jeu
python3 -m forge --ticks 365 --seed 0 --sortie sortie
```

Une année simulée et cinq fichiers : `monde.json` (la photographie, seule
source des vues), `carte.png`, `tableau.svg`, `planche.html`, `resume.json`.
Le moteur ne dépend de rien (bibliothèque standard) ; la carte demande `numpy`
et `pillow`.

Sur le PC Windows : `pc\Ouvrir_Unity.cmd` ouvre le projet Unity sur le ksar du
désert, `pc\Jouer.cmd` lance le dernier build de la nuit, `pc\Tests.cmd` joue
les tests du jeu et vérifie les lanceurs.

## Le dépôt

| dossier | ce qu'il contient |
|---|---|
| `jeu/` | le jeu en Python : `sim/` (le moteur, un tick = un jour), `vues/` (tableau, chronique, relief), `forge/` (la commande de bout en bout), `ville/` (le contrat avec Unity), `data/` (la carte figée de 596 cellules) |
| `3d/` | `unity/` (le projet Unity unique : la carte, l'interface, Chambéry et la ville du désert), `local3d/` (le pilotage de Blender), `archives/` (les prototypes qui dorment, intacts) |
| `atelier/` | les deux chaînes d'agents, une sur le VPS, une sur le PC |
| `pc/` | les lanceurs Windows |
| `docs/` | la vision, le workflow, la direction artistique |
| `CAP.md` · `AGENTS.md` · `CLAUDE.md` · `atelier.toml` | le cap, les règles, le réglage des chaînes |

```
            jeu/data/world-1400.json (la carte, figée)
                           │
                           ▼
                    ┌─────────────┐
                    │  jeu/sim/   │   le moteur : fabrication, extraction, production,
                    │  (Python)   │   commerce, consommation, faim, mort, naissances, migration
                    └──────┬──────┘
                           │  photographie, et service local
          ┌────────────────┼────────────────┬────────────────┐
          ▼                ▼                ▼                ▼
    jeu/vues/tableau  jeu/vues/chronique  jeu/vues/relief   3d/unity
    tableau de bord   suite d'instants    carte (forge3d)   le lieu en 3D
```

**Aucune vue ne décide rien.** Elles lisent ; le moteur tourne sans elles.

## Comment le travail avance

- **Deux chaînes** travaillent chaque jour, en parallèle : la simulation sur le
  VPS, Unity sur le PC. Chacune prend une fonctionnalité de [CAP.md](CAP.md) et
  la mène au bout dans une seule session, qui code, teste et livre par petites
  PR. La CI rapide est le seul contrôle avant la fusion. Chaque dimanche, la
  feuille de route se met à jour seule. Détail :
  [docs/WORKFLOW.md](docs/WORKFLOW.md).
- **Le propriétaire** change `CAP.md` quand il veut, et ouvre une session dans
  `D:\Forge` ou `~/Forge` pour réparer ou retoucher : une branche
  `direct/<sujet>`, une PR, fusion automatique sur CI verte. Voir
  [AGENTS.md](AGENTS.md).

## Le monde, en chiffres

| | |
|---|---|
| étendue | Irlande → Anatolie, Norvège → Alexandrie (EPSG:3035) |
| cellules | 596, 11 186 km² en moyenne ; 1 364 arêtes ; 50 provinces |
| relief | 322 plaines · 162 collines · 77 montagnes · 20 marais · 15 hautes montagnes |
| gisements | 27 |
| un tick du monde entier | 42 ms (sur le PC) ; une année en 15 s |

La carte est **figée** : un seul fichier, jamais régénéré. Fidélité déclarée :
niveau 1 (juste dans les grandes lignes) pour la côte, le relief et les
gisements ; niveau 2 (plausible, jamais sourcé) pour tout ce que le jeu en
déduit. La population initiale est un proxy dérivé de ce que la terre produit,
et le modèle le dit.
