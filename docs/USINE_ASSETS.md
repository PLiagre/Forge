# Les images du jeu : normaliser et contrôler

`atelier/fabrique/` découpe, détoure et contrôle les icônes, blasons, textures
et illustrations du jeu, sans appeler aucun service. Les images elles-mêmes
viennent du propriétaire ou de Blender (`3d/local3d/`) : aucune chaîne n'en
génère.

## Le procédé par type d'asset

| Type | Procédé retenu | Commande locale (`atelier.fabrique`) |
|---|---|---|
| `planche_icones` | 1 appel `generate_image` en grille `3×3` ou `4×4` sur fond uni contrasté (9 à 16 icônes) | `python3 -m atelier.fabrique decouper-planche <planche> --grille 3x3 --noms … --sortie <dir> --taille 128` |
| `icone` / `blason` | 1 image centrée sur fond uni contrasté, références `docs/interface/DA.md` | `python3 -m atelier.fabrique detourer <brut> <cible> --taille 128` |
| `texture_pbr` | 1 albedo orthographique sans ombre portée + synthèse locale (0 API) des 5 cartes `albedo/height/normal/roughness/ao` | `python3 -m atelier.fabrique pbr <brut> <dir> --nom <id> --taille 1024 --raccorder` |
| `illustration` | 1 image cohérente avec `docs/direction-artistique/README.md` | Enregistrement direct dans `assets/manifeste.json` |
| `prop_3d` | Vue 3/4 neutre puis maillage + 3 LOD + export FBX dans `3d/local3d/` (Blender 5.2 sur le PC) | Enregistrement et contrôle dans `assets/manifeste.json` |

## Contrôle automatique en CI

Chaque asset livré est inscrit dans `assets/manifeste.json` et contrôlé par :
```bash
python3 -m atelier.fabrique controler --strict
```
La CI (`.github/workflows/tests.yml`) échoue si un fichier manque, si les
dimensions divergent, si un asset transparent a un cœur translucide
(`alpha max < 255`), si un jeu PBR est incomplet ou si une texture raccordable
présente une couture visible.
