# L'atelier de la carte

Ce dossier fabrique ce que la carte montre : son relief, ses eaux, ses arbres, ses
dessins à la plume, ses villes en miniature, les meubles de ses écus et ses soldats.
Tout est écrit par des scripts ; aucun fichier ne se retouche à la main. Unity lit le
résultat sous `3d/unity/Assets/ForgeLocal3D/Pont/Resources/Forge/`, et le monde lit
les eaux dans `jeu/data/`.

| script | ce qu'il fait | où il écrit |
|---|---|---|
| `py sources.py` | télécharge les tuiles d'altitude et les couches d'eau qui manquent au cache | `sorties/cache/`, hors de git |
| `py fabriquer.py` | le vrai relief, et les cours d'eau ramenés au fond de leur vallée, tissés en un réseau où l'eau va toujours à la mer ; `grille.py` et `reseau.py` sont ses outils | `relief.bytes`, `jeu/data/eaux-1400.json` |
| `py voies.py` | les lignes de mer de port en port et les fleuves qui portent bateau, tirés de la carte et des eaux | `jeu/data/voies-1400.json` |
| `blender -b -Y -P silhouettes.py` | les arbres : chaque essence sous quatre hauteurs de vue | `arbres-de-carte*.png`, `Montagne/Modeles/arbres-de-carte.json` |
| `py encres.py` | les montagnes, les bois, en feuilles et nus, les champs et les villages à la plume, les villes en miniature, ce que les provinces ont bâti, les nefs et la rose des vents | `encres-de-carte.png`, `villes-de-carte.png`, `terroirs-de-carte.png`, `ornements-de-carte.png`, `Montagne/Modeles/encres-de-carte.json` |
| `py blasons.py` | les meubles des écus : lions, aigles, châteaux, clefs… | `meubles-de-blason.bytes` |
| `blender -b -Y -P armees.py` | les soldats, les tentes et les engins, puis leurs dessins à la plume | `armees-de-carte.bytes`, `armees-de-carte.png` |

Les bâtiments ne viennent pas d'ici : ce sont ceux de Chambéry, allégés dans Unity par
`Forge.Montagne.FabriqueDesBatis.Tout` (`batis-de-carte.bytes`). Après `silhouettes.py`
ou `encres.py`, `Forge.Montagne.FabriqueDuDecor.Tout` range leurs planches et leurs
fiches dans `DecorDeCarte.asset`, que la carte lit.

## Voir avant d'écrire

Chaque script dit dans son en-tête comment sortir un aperçu sans rien écrire dans Unity :

```powershell
py 3d\local3d\carte\fabriquer.py --planche C:\temp\savoie.png
py 3d\local3d\carte\voies.py --planche C:\temp\voies.png
py 3d\local3d\carte\encres.py --seulement villes --sec --apercu C:\temp\villes
blender -b -Y -P 3d\local3d\carte\armees.py -- --sec --apercu C:\temp\armees
```

## Ce qui tient tout ensemble

- **Une seule lumière.** Le soleil de la carte vient toujours du même côté
  (`OmbresDeCarte.LUMIERE`) : les arbres, les encres et les miniatures sont dessinés sous
  lui d'avance. Le changer demande de refaire toutes les planches.
- **Un hasard fixé.** Les scripts tirent leur hasard d'une graine écrite : les rejouer
  redonne le même fichier.
- **Rien n'est décidé ici.** Où se pose un arbre, une maison ou une armée vient de ce que
  le monde sert ; ces fichiers ne donnent que l'image.
- **Les sources** : seuls `sources.py` et `fabriquer.py` lisent des données publiques,
  nommées dans `docs/NOTICE.md`. Les rameaux des arbres sont ceux de la planche de
  Chambéry ; tout le reste se trace dans le code.
