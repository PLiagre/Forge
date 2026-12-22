# atelier — les deux chaînes

Ce qu'elles font, en une page : [docs/WORKFLOW.md](../docs/WORKFLOW.md). Ce
dossier ne se change que par une session que le propriétaire a ouverte, jamais
par une chaîne.

| fichier | ce qu'il fait |
|---|---|
| `chaine.py` | un passage : quoi mener, quelle session rappeler, quand s'arrêter |
| `feuille.py` | lire les fonctionnalités de `CAP.md` |
| `consignes.py` | ce que reçoit une session |
| `agents.py` | appeler Claude Code sans écran |
| `garde_commandes.py` | ce qu'un agent ne peut pas lancer |
| `unity.py` | Unity sans écran : tests, captures, build |
| `vps.sh` | le réveil du VPS ; celui du PC est `.github/workflows/chaine-pc.yml` |
| `fabrique/` | normaliser et contrôler les images de `assets/manifeste.json` |

## Les règles de la zone

- **Rester court.** Une étape de contrôle ne s'ajoute que pour un défaut
  mesuré, et se retire quand il a disparu. Pas de relecteur, pas de verdict.
- **Ce qui est fini se lit sur master**, dans la ligne d'état de `CAP.md`.
  L'état local (`~/.atelier/forge/<chaîne>.json`) ne sert qu'à reprendre une
  session : le perdre ne coûte qu'une session neuve.
- **Une attente n'est pas un échec** : quota, session expirée ou outil absent
  ne comptent ni comme un appel, ni comme un jour sans avancer.
- **Aucune clé d'API** dans l'environnement d'un agent : la facture
  basculerait de l'abonnement vers l'unité. Aucun secret dans l'argv ni dans un
  journal.
- **Le dépôt est public** : seul le compte du propriétaire commande.
- **Le VPS porte aussi la chaîne de Larsen** (`~/.atelier/config`,
  `~/.atelier/etat`, sa ligne de crontab) : ne jamais les toucher.

## Les pièges

- **Le PC travaille en service**, sous un jeton élevé : ses worktrees
  appartiennent aux Administrateurs, et git les refuse depuis une session
  normale (`git -c safe.directory='*' …` pour les lire).
- **Le `gh` du VPS est ancien** (2.45, sans `gh variable get`) : passer par
  `gh api` ou `--json`.
- **La chaîne ville garde le worktree `.atelier/chantiers/pc`** : sa `Library`
  Unity y est déjà importée. Le code de la chaîne tourne à part, depuis
  `.atelier/pilote-pc`.

## Regarder

```bash
python3 -m atelier etat                  # la session en cours, les appels du jour
tail ~/.atelier/forge/simulation.log     # sur le VPS, un passage par ligne
ls ~/.atelier/forge/appels/              # ce que chaque session a dit et fait
python3 -m pytest atelier/tests -q       # aucun agent appelé, aucun quota dépensé
```
