using System;
using UnityEngine;

namespace Forge.Montagne
{
    // Un corps prêt à dessiner : trois niveaux de détail, ses images, ses gestes cuits dans une texture que le shader lit, et ce qu'il peut tenir. Fait par
    // `ImporteurDeCorps` à partir d'un fichier `.corps` (3d/local3d/gens/corps.py).
    //   gestes  : une ligne par image ; trois points par os, les trois lignes de sa matrice ;
    //   couleur : la couleur ; une étoffe y est un gris moyen, que chaque passant teint ;
    //   relief  : la normale (rouge, vert), la rugosité (bleu), l'occlusion (alpha) ;
    //   etoffes : chaperon, robe, chausses (rouge, vert, bleu), cheveux (alpha).
    public sealed class CorpsDeMontagne : ScriptableObject
    {
        public const int NIVEAUX = 3, ETOFFES = 4;

        [Serializable]
        public struct Geste
        {
            public string nom;
            public int debut, images;   // ses lignes dans la texture
            public float cadence;       // ses images par seconde
            public float vitesse;       // en m/s : celle où le pied posé ne glisse pas ; 0, il reste sur place
            public Vector3 main;        // où se tient sa main droite, en moyenne : depuis le sol entre ses pieds, le corps tourné vers +z
            public float Duree => images / cadence;
        }

        // Un objet qu'il tient : la pièce du kit, l'os qui l'emmène, et de la pièce au corps au repos, trois lignes. Deux prises du même
        // nom vont ensemble : un seau à chaque main.
        [Serializable]
        public struct Prise { public string nom, piece; public int os; public Vector4 a, b, c; }

        public string id;
        public float taille;            // en mètres
        public Mesh[] niveaux = Array.Empty<Mesh>();
        public Texture2D couleur, relief, etoffes, gestes;
        public Geste[] liste = Array.Empty<Geste>();
        public Prise[] prises = Array.Empty<Prise>();

        public Geste Trouver(string nom)
        {
            foreach (var g in liste) if (g.nom == nom) return g;
            throw new ArgumentException("geste inconnu de « " + id + " » : " + nom, nameof(nom));
        }

        // Range le corps dans un matériau du shader `Forge/Montagne/Gens`.
        public void Remplir(Material m)
        {
            m.SetTexture("_Couleur", couleur); m.SetTexture("_Relief", relief); m.SetTexture("_Etoffes", etoffes); m.SetTexture("_Gestes", gestes);
        }
    }
}
