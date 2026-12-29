using System;
using UnityEngine;

namespace Forge.Pont {
    // Ce que la carte reprend de Chambéry, pour que la carte et la ville soient le même pays : les matières de son sol et les clichés de
    // ses arbres. Rempli par `FabriqueDuDecor`, à refaire quand les matières ou les arbres changent.
    public sealed class DecorDeCarte : ScriptableObject {
        public const string RESSOURCE = "Forge/DecorDeCarte";
        // Les matières que le sol emploie, dans l'ordre où `Terre.hlsl` les nomme.
        public static readonly string[] MATIERES = { "labour", "herbe_seche", "pre", "sous_bois", "falaise", "roche", "gravier", "boue", "neige" };
        // Les couches des matières de Chambéry, la couleur et la normale ; et pour chacune de `MATIERES`, l'inverse de sa couleur moyenne en lumière, puis sa couche.
        public Texture2DArray matieres, reliefs; public Vector4[] couches = Array.Empty<Vector4>();
        // Les clichés des arbres : une rangée par silhouette, une colonne par hauteur de vue ; la couleur et la découpe, puis la normale et la lumière.
        public Texture2D arbres, normales; public Silhouette[] silhouettes = Array.Empty<Silhouette>(); public float[] elevations = Array.Empty<float>();
        [Serializable]
        public struct Silhouette {
            public string essence; public int rangee; public bool nue; // sa rangée dans la planche ; sans ses feuilles
            public float milieu, demi;                                 // la hauteur du milieu du cliché et son demi-côté, en mètres
        }
    }
}
