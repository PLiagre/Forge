using System;
using System.Collections.Generic;
using Unity.Collections;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Le kit modulaire de la ville de montagne, tel que Blender l'a fait (3d/local3d/montagne/kit.py) : chaque pièce, ses
    // trois maillages et ses cotes. Rempli par `FabriqueDuKit` ; le jeu ne lit que cet asset.
    public sealed class KitDeMontagne : ScriptableObject
    {
        // Les cotes de la trame, en mètres : les mêmes que `kit.py`, et un test le vérifie.
        public const float TRAVEE = 1.5f, RDC = 3.0f, ETAGE = 2.7f, PLANCHER = 0.17f, SAILLIE = 0.42f;
        public const int NIVEAUX = 3;

        [Serializable]
        public struct Piece
        {
            public string nom;
            public int travees;
            public Mesh[] maillages; // du plus proche au plus lointain ; un maillage nul : rien à dessiner de si loin
            public Vector3 bas, haut; // ses bornes, dans le repère de l'assemblage
        }

        public Piece[] pieces = Array.Empty<Piece>();
        public MatieresDeMontagne bati;
    }

    // Les sommets de tout le kit, à plat, prêts pour les jobs de fusion. Le repère est celui de l'assemblage : x le long de
    // la façade, vers la droite pour qui la regarde de la rue ; y vers le haut ; z vers l'intérieur. L'export FBX tourne les
    // pièces d'un demi-tour autour de la verticale ; on l'annule ici, une fois.
    public sealed class KitCharge : IDisposable
    {
        public struct Tranche { public int sommet, sommets, triangle, indices; }

        public NativeArray<float3> positions, normales;
        public NativeArray<float2> uvs;
        public NativeArray<Color32> etats;    // occlusion, variation, usure, intérieur
        public NativeArray<byte> couches;
        public NativeArray<int> indices;
        public NativeArray<Tranche> tranches; // pièce × niveau
        public readonly MatieresDeMontagne Matieres;
        readonly Dictionary<string, int> parNom = new Dictionary<string, int>(StringComparer.Ordinal);
        readonly KitDeMontagne kit;

        public KitCharge(KitDeMontagne kit)
        {
            this.kit = kit != null ? kit : throw new ArgumentNullException(nameof(kit));
            Matieres = kit.bati != null ? kit.bati : throw new ArgumentException("kit sans matières du bâti", nameof(kit));
            int sommets = 0, triangles = 0;
            foreach (var piece in kit.pieces)
                foreach (var m in piece.maillages)
                    if (m != null) { sommets += m.vertexCount; triangles += (int)m.GetIndexCount(0); }
            positions = new NativeArray<float3>(sommets, Allocator.Persistent); normales = new NativeArray<float3>(sommets, Allocator.Persistent);
            uvs = new NativeArray<float2>(sommets, Allocator.Persistent); etats = new NativeArray<Color32>(sommets, Allocator.Persistent);
            couches = new NativeArray<byte>(sommets, Allocator.Persistent); indices = new NativeArray<int>(triangles, Allocator.Persistent);
            tranches = new NativeArray<Tranche>(kit.pieces.Length * KitDeMontagne.NIVEAUX, Allocator.Persistent);
            var p = new List<Vector3>(); var n = new List<Vector3>(); var uv = new List<Vector2>(); var rang = new List<Vector2>(); var c = new List<Color32>(); var t = new List<int>();
            int s0 = 0, t0 = 0;
            for (int i = 0; i < kit.pieces.Length; i++)
            {
                parNom.Add(kit.pieces[i].nom, i);
                for (int k = 0; k < KitDeMontagne.NIVEAUX; k++)
                {
                    var m = k < kit.pieces[i].maillages.Length ? kit.pieces[i].maillages[k] : null;
                    if (m == null) { tranches[i * KitDeMontagne.NIVEAUX + k] = new Tranche { sommet = s0, triangle = t0 }; continue; }
                    m.GetVertices(p); m.GetNormals(n); m.GetUVs(0, uv); m.GetUVs(1, rang); m.GetColors(c); m.GetTriangles(t, 0);
                    if (n.Count != p.Count || uv.Count != p.Count || rang.Count != p.Count || c.Count != p.Count)
                        throw new InvalidOperationException("pièce " + m.name + " : attributs incomplets, refaire le kit");
                    for (int v = 0; v < p.Count; v++)
                    {
                        positions[s0 + v] = new float3(-p[v].x, p[v].y, -p[v].z); normales[s0 + v] = new float3(-n[v].x, n[v].y, -n[v].z);
                        uvs[s0 + v] = uv[v]; etats[s0 + v] = c[v]; couches[s0 + v] = (byte)Mathf.RoundToInt(rang[v].x);
                    }
                    for (int q = 0; q < t.Count; q++) indices[t0 + q] = t[q];
                    tranches[i * KitDeMontagne.NIVEAUX + k] = new Tranche { sommet = s0, sommets = p.Count, triangle = t0, indices = t.Count };
                    s0 += p.Count; t0 += t.Count;
                }
            }
        }

        public bool Connait(string nom) => parNom.ContainsKey(nom);
        public int Rang(string nom) => parNom.TryGetValue(nom, out int i) ? i : throw new ArgumentException("pièce absente du kit : " + nom, nameof(nom));
        public KitDeMontagne.Piece Piece(int rang) => kit.pieces[rang];
        public Tranche Lire(int piece, int niveau) => tranches[piece * KitDeMontagne.NIVEAUX + niveau];

        public void Dispose()
        {
            if (!positions.IsCreated) return;
            positions.Dispose(); normales.Dispose(); uvs.Dispose(); etats.Dispose(); couches.Dispose(); indices.Dispose(); tranches.Dispose();
        }
    }
}
