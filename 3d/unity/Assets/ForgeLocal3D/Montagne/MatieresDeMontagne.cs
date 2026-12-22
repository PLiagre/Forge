using System;
using UnityEngine;

namespace Forge.Montagne
{
    // Un tableau de matières prêt à dessiner : toutes les couches d'une famille (le bâti, le sol) dans deux tableaux de
    // textures. Un maillage entier se dessine ainsi en un seul appel : chaque sommet dit sa couche.
    //   couleur : la couleur, et la hauteur de la matière dans l'alpha ;
    //   relief  : la normale (rouge, vert), la rugosité (bleu), l'occlusion (alpha).
    // Fait par `ImporteurDeMatieres` à partir d'un fichier `.matieres`.
    public sealed class MatieresDeMontagne : ScriptableObject
    {
        [Serializable]
        public struct Couche
        {
            public string id;
            public float metres;    // la taille réelle du carreau
            public bool neutre;     // sa couleur est un gris moyen, que le jeu teinte
            public float neige;     // ce qu'elle retient de neige, 0 à 1
            public float brouiller; // la part d'un second tirage, plus large, qui casse sa répétition ; négative, il garde le sens des fibres
            public Color moyenne;   // la couleur moyenne, telle que l'image la porte
        }

        public const int COUCHES_MAX = 32; // la taille des tableaux lus par les shaders (`Montagne.hlsl`)

        public Couche[] couches = Array.Empty<Couche>();
        public Texture2DArray couleur, relief;

        public int Indice(string id)
        {
            for (int i = 0; i < couches.Length; i++) if (couches[i].id == id) return i;
            throw new ArgumentException("matière inconnue : " + id, nameof(id));
        }

        // Range les textures dans un matériau, et les réglages de chaque couche dans le tableau global `tableau` du shader.
        public void Remplir(Material materiau, string tableau)
        {
            var reglages = new Vector4[COUCHES_MAX];
            for (int i = 0; i < couches.Length && i < COUCHES_MAX; i++)
            {
                // Une couche neutre se divise par sa moyenne, en lumière linéaire : la teinte de la maison sort exacte. Les autres
                // gardent leur couleur, et leur teinte se lit autour de 0,5.
                float gain = couches[i].neutre ? 1 / Mathf.Max(0.02f, couches[i].moyenne.linear.grayscale) : 2;
                reglages[i] = new Vector4(1 / couches[i].metres, gain, couches[i].neige, couches[i].brouiller);
            }
            materiau.SetTexture("_Couleur", couleur);
            materiau.SetTexture("_Relief", relief);
            Shader.SetGlobalVectorArray(tableau, reglages);
        }
    }
}
