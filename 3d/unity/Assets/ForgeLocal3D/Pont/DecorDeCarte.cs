using System;
using UnityEngine;

namespace Forge.Pont {
    // Ce que la carte reprend de Chambéry, pour que la carte et la ville soient le même pays : les matières de son sol et de ses murs, et
    // les arbres faits de ses rameaux. Rempli par `FabriqueDuDecor` et `FabriqueDesBatis`, à refaire quand les matières ou les arbres changent.
    public sealed class DecorDeCarte : ScriptableObject {
        // Ce décor, et la planche des ornements de la mer, qui se lit aussi seule.
        public const string RESSOURCE = "Forge/DecorDeCarte", ORNEMENTS = "Forge/ornements-de-carte";
        // Les matières que le sol emploie, dans l'ordre où `Terre.hlsl` les nomme.
        public static readonly string[] MATIERES = { "labour", "herbe_seche", "pre", "sous_bois", "falaise", "roche", "gravier", "boue", "neige" };
        // Les couches des matières de Chambéry, la couleur et la normale ; et pour chacune de `MATIERES`, l'inverse de sa couleur moyenne en lumière, puis sa couche.
        public Texture2DArray matieres, reliefs; public Vector4[] couches = Array.Empty<Vector4>();
        // Sa flore (`3d/local3d/carte/silhouettes.py`) : une case par silhouette et par hauteur de vue ; la couleur et la découpe, puis ce que chaque place reçoit du
        // soleil et du ciel, si elle est feuille, et ce que la neige y tient. `soleil` et `ciel` : ce que vaut un texel plein.
        public Texture2D arbres, lumieres; public Silhouette[] silhouettes = Array.Empty<Silhouette>(); public float[] elevations = Array.Empty<float>(); public int colonnes = 1, rangees = 1; public float soleil = 1f, ciel = 1f;
        // Les couches des matières de ses maisons ; et pour chacune, l'inverse du côté de son carreau en mètres, son gain, ce que la neige y tient, et de combien
        // elle se brouille. Remplies par `FabriqueDesBatis`.
        public Texture2DArray bati; public Vector4[] couchesDuBati = Array.Empty<Vector4>();
        // Ce que la plume dessine de loin (`3d/local3d/carte/encres.py`) : les montagnes, les bois et les dunes, l'encre en rouge, l'ombre en vert, le clair en
        // bleu et ce que le dessin cache en alpha ; les villes en miniature, une rangée par façon de bâtir, `variantes` cases par taille ; la rose des vents,
        // les nefs et les bêtes de la mer. `pied` : la hauteur du pied d'un dessin dans sa case, en part de son côté.
        public Texture2D encres, villes, ornements; public Sorte[] sortes = Array.Empty<Sorte>(); public int colonnesDesEncres = 1, rangeesDesEncres = 1, colonnesDesVilles = 1, rangeesDesVilles = 1, variantes = 1; public float pied; public string[] facons = Array.Empty<string>();
        [Serializable] public struct Sorte { public string nom; public int premiere, nombre; } // ses cases dans la planche, comptées depuis le haut
        [Serializable]
        public struct Silhouette {
            public string essence; public int premiere; public bool nue; // sa première case dans la planche, comptée depuis le bas ; sans ses feuilles
            public float milieu, demi;                                  // la hauteur du milieu de l'image et son demi-côté, en mètres
        }
    }
}
