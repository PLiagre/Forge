# L'atelier de la carte

Ce dossier fabrique ce que la carte montre : son relief, ses eaux, ses arbres et les
meubles de ses écus.
Tout est écrit par des scripts ; aucun fichier ne se retouche à la main. Unity lit le
résultat sous `3d/unity/Assets/ForgeLocal3D/Pont/Resources/Forge/`, et le monde lit
les eaux dans `jeu/data/`.

| script | ce qu'il fait | où il écrit |
|---|---|---|
| `py sources.py` | télécharge les tuiles d'altitude et les couches d'eau qui manquent au cache | `sorties/cache/`, hors de git |
| `py fabriquer.py` | le vrai relief, et les cours d'eau ramenés au fond de leur vallée, tissés en un réseau où l'eau va toujours à la mer ; `grille.py` et `reseau.py` sont ses outils | `relief.bytes`, `jeu/data/eaux-1400.json` |
| `blender -b -Y -P silhouettes.py` | les arbres : chaque essence sous quatre hauteurs de vue | `arbres-de-carte*.png`, `Montagne/Modeles/arbres-de-carte.json` |
| `py blasons.py` | les meubles des écus : lions, aigles, châteaux, clefs… | `meubles-de-blason.bytes` |

Après `silhouettes.py`, `Forge.Montagne.FabriqueDuDecor.Tout` range les planches et leur
fiche dans `DecorDeCarte.asset`, que la carte lit, avec les matières du sol de Chambéry.
Les bâtiments ne viennent pas d'ici : ce sont ceux de Chambéry, allégés dans Unity par
`Forge.Montagne.FabriqueDesBatis.Tout` (`batis-de-carte.bytes`).

## Voir avant d'écrire

```powershell
py 3d\local3d\carte\fabriquer.py --planche C:\temp\savoie.png
```

## Ce qui tient tout ensemble

- **Une seule lumière.** Le soleil de la carte vient toujours du même côté
  (`OmbresDeCarte.LUMIERE`) : les arbres sont dessinés sous lui d'avance. Le changer
  demande de refaire leurs planches.
- **Un hasard fixé.** Les scripts tirent leur hasard d'une graine écrite : les rejouer
  redonne le même fichier.
- **Rien n'est décidé ici.** Où se pose un arbre ou une maison vient de ce que le monde
  sert ; ces fichiers ne donnent que l'image.
- **Les sources** : seuls `sources.py` et `fabriquer.py` lisent des données publiques,
  nommées dans `docs/NOTICE.md`. Les rameaux des arbres sont ceux de la planche de
  Chambéry ; tout le reste se trace dans le code.
