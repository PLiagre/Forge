# L'atelier de la carte

Ce dossier fabrique ce que la carte montre : son relief et ses eaux.
Tout est écrit par des scripts ; aucun fichier ne se retouche à la main. Unity lit le
résultat sous `3d/unity/Assets/ForgeLocal3D/Pont/Resources/Forge/`, et le monde lit
les eaux dans `jeu/data/`.

| script | ce qu'il fait | où il écrit |
|---|---|---|
| `py sources.py` | télécharge les tuiles d'altitude et les couches d'eau qui manquent au cache | `sorties/cache/`, hors de git |
| `py fabriquer.py` | le vrai relief, et les cours d'eau ramenés au fond de leur vallée, tissés en un réseau où l'eau va toujours à la mer ; `grille.py` et `reseau.py` sont ses outils | `relief.bytes`, `jeu/data/eaux-1400.json` |

## Voir avant d'écrire

```powershell
py 3d\local3d\carte\fabriquer.py --planche C:\temp\savoie.png
```

## Ce qui tient tout ensemble

- **Un hasard fixé.** Les scripts tirent leur hasard d'une graine écrite : les rejouer
  redonne le même fichier.
- **Rien n'est décidé ici.** Aucune règle du monde ne lit ce relief ni ces eaux : ces
  fichiers ne donnent que l'image.
- **Les sources** : seuls `sources.py` et `fabriquer.py` lisent des données publiques,
  nommées dans `docs/NOTICE.md`.
