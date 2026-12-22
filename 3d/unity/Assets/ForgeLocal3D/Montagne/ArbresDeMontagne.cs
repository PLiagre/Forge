using System;
using UnityEngine;

namespace Forge.Montagne
{
    // Les arbres que Blender a faits (3d/local3d/montagne/arbres.py) : pour chacun, un maillage de près, un de plus loin, ses
    // bornes ; et la planche de rameaux qu'ils partagent tous. Rempli par `FabriqueDeMontagne`.
    public sealed class ArbresDeMontagne : ScriptableObject
    {
        [Serializable]
        public struct Essence
        {
            public string nom;          // « hetre_0 » : l'espèce, puis sa variante
            public Mesh proche, moyen;
            public Vector3 bas, haut;
            public string Espece => nom.Substring(0, nom.LastIndexOf('_'));
        }

        public const int ESSENCES_MAX = 32; // la taille des tableaux lus par les shaders (`Feuillage.hlsl`)

        public Essence[] essences = Array.Empty<Essence>();
        public Texture2D planche, relief;

        // Les rangs des variantes d'une espèce.
        public int[] Variantes(string espece)
        {
            var rangs = new System.Collections.Generic.List<int>();
            for (int i = 0; i < essences.Length; i++) if (essences[i].Espece == espece) rangs.Add(i);
            return rangs.Count > 0 ? rangs.ToArray() : throw new ArgumentException("espèce inconnue : " + espece, nameof(espece));
        }
    }
}
