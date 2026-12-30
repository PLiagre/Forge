using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Ce dont un bourg de la carte est fait. `Coupole` est l'église d'un pays orthodoxe ; `Casbah`, le château d'un pays aux toits plats.
    public enum PieceDeBourg { Maison, Eglise, Coupole, Mosquee, Tour, Mur, Porte, Chateau, Casbah, Tente, Engin, Grue, Halle, Moulin, Pont, Grange, Meule }

    // Les bâtiments de la carte : ceux de la ville de Chambéry, composés de son kit et de ses matières puis fondus en maillages légers, et ceux
    // des pays qu'elle ne connaît pas. `FabriqueDesBatis` écrit le fichier, la carte le lit. Un modèle se dit en mètres, son milieu à
    // l'origine, sa façade vers le sud ; la carte le dessine à `KM_PAR_METRE`. Le catalogue se lit sans objet d'Unity : c'est de lui que
    // `PlanDeBourg` tire la place que prend chaque maison.
    public sealed class BatisDeCarte {
        public const string RESSOURCE = "Forge/batis-de-carte"; private const string SIGNE = "FBC1";
        // Tout ce qui est bâti a la même échelle : un mètre y fait soixante mètres de la carte.
        public const float KM_PAR_METRE = 0.06f;
        // De près, puis de loin.
        public const int NIVEAUX = 2, PARTOUT = -1;
        public enum Rang { Village, Bourg, Ville }

        public sealed class Modele {
            public string Nom; public PieceDeBourg Sorte; public int Facon; public Rang Rang;  // la façon de bâtir (`PlanDeBourg`), ou `PARTOUT` ; le plus petit lieu qui le porte
            public float Largeur, Profondeur, Hauteur;                                          // en mètres : le long de sa façade, derrière elle, et du sol au faîte
            internal readonly byte[][] Sommets = new byte[NIVEAUX][]; internal readonly ushort[][] Indices = new ushort[NIVEAUX][]; internal readonly Mesh[] Maillages = new Mesh[NIVEAUX];
        }
        // Un sommet, 24 octets : sa place en mètres, sa normale, la teinte de sa matière et le jour qui l'atteint, sa place sur la matière en mètres, puis le
        // rang de la matière (255, une couleur nue), sa variation, son usure, et 255 pour ce qui bouge au vent.
        [StructLayout(LayoutKind.Sequential)]
        public struct Sommet { public ushort X, Y, Z, W; public uint Normale; public Color32 Teinte; public ushort U, V; public Color32 Etat; }
        private static readonly VertexAttributeDescriptor[] DISPOSITION = {
            new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float16, 4), new VertexAttributeDescriptor(VertexAttribute.Normal, VertexAttributeFormat.SNorm8, 4), new VertexAttributeDescriptor(VertexAttribute.Color, VertexAttributeFormat.UNorm8, 4),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord0, VertexAttributeFormat.Float16, 2), new VertexAttributeDescriptor(VertexAttribute.TexCoord1, VertexAttributeFormat.UNorm8, 4),
        };
        private static readonly int TAILLE = Marshal.SizeOf<Sommet>();

        private readonly List<Modele> modeles = new List<Modele>();
        public IReadOnlyList<Modele> Modeles => modeles;

        // Les rangs des modèles de cette sorte, à cette façon de bâtir et pour un lieu de ce rang ; à défaut de la façon, ceux de partout.
        public IReadOnlyList<int> De(PieceDeBourg sorte, int facon, Rang rang) {
            // Plusieurs fils bâtissent à la fois : deux qui cherchent la même réponse trouvent la même.
            int cle = ((int)sorte * FACONS + facon - PARTOUT) * RANGS + (int)rang; List<int> deja = Volatile.Read(ref tables[cle]); if (deja != null) return deja;
            var trouves = new List<int>(); foreach (int f in new[] { facon, PARTOUT, 0 }) { for (int essai = 0; essai < 2 && trouves.Count == 0; essai++) for (int k = 0; k < modeles.Count; k++) if (modeles[k].Sorte == sorte && modeles[k].Facon == f && (essai == 0 ? modeles[k].Rang == rang : modeles[k].Rang <= rang)) trouves.Add(k); if (trouves.Count > 0) break; }
            if (trouves.Count == 0) for (int k = 0; k < modeles.Count; k++) if (modeles[k].Sorte == sorte) trouves.Add(k);
            Volatile.Write(ref tables[cle], trouves); return trouves;
        }
        // Les réponses déjà données, par sorte, puis par façon depuis `PARTOUT`, puis par rang.
        private const int FACONS = PlanDeBourg.ARIDE - PARTOUT + 1, RANGS = (int)Rang.Ville + 1; private readonly List<int>[] tables = new List<int>[((int)PieceDeBourg.Meule + 1) * FACONS * RANGS];

        // Le contenu du fichier ; nul s'il manque : la carte se dessine sans bourgs. À appeler du fil principal.
        public static byte[] Octets() { var fichier = Resources.Load<TextAsset>(RESSOURCE); if (fichier == null) return null; byte[] octets = fichier.bytes; Resources.UnloadAsset(fichier); return octets; }

        public static BatisDeCarte Lire(byte[] fichier) {
            var b = new BatisDeCarte(); using var flux = new MemoryStream(fichier); using var lecteur = new BinaryReader(flux, Encoding.UTF8);
            if (Encoding.ASCII.GetString(lecteur.ReadBytes(4)) != SIGNE) throw new InvalidDataException("bâtis de la carte : signe inconnu");
            int nombre = lecteur.ReadInt32(); var sommets = new int[nombre, NIVEAUX]; var indices = new int[nombre, NIVEAUX];
            for (int k = 0; k < nombre; k++) {
                b.modeles.Add(new Modele { Nom = lecteur.ReadString(), Sorte = (PieceDeBourg)lecteur.ReadByte(), Facon = lecteur.ReadSByte(), Rang = (Rang)lecteur.ReadByte(), Largeur = lecteur.ReadSingle(), Profondeur = lecteur.ReadSingle(), Hauteur = lecteur.ReadSingle() });
                for (int n = 0; n < NIVEAUX; n++) { sommets[k, n] = lecteur.ReadInt32(); indices[k, n] = lecteur.ReadInt32(); }
            }
            using var clair = new DeflateStream(flux, CompressionMode.Decompress); var plans = new byte[0];
            byte[] Prendre(int combien, int pas) {
                // Les octets de même rang se suivent dans le fichier : ils s'y serrent mieux.
                int n = combien * pas; if (plans.Length < n) plans = new byte[n]; for (int lu = 0; lu < n;) { int ici = clair.Read(plans, lu, n - lu); if (ici <= 0) throw new InvalidDataException("bâtis de la carte : fichier tronqué"); lu += ici; }
                var sortie = new byte[n]; for (int o = 0, q = 0; o < pas; o++) for (int s = 0; s < combien; s++, q++) sortie[s * pas + o] = plans[q]; return sortie;
            }
            for (int k = 0; k < nombre; k++) for (int n = 0; n < NIVEAUX; n++) {
                b.modeles[k].Sommets[n] = Prendre(sommets[k, n], TAILLE); byte[] deux = Prendre(indices[k, n], 2); var i = new ushort[indices[k, n]]; Buffer.BlockCopy(deux, 0, i, 0, deux.Length); b.modeles[k].Indices[n] = i;
            }
            return b;
        }
        public static byte[] Ecrire(IReadOnlyList<(Modele modele, Sommet[][] sommets, ushort[][] indices)> batis) {
            using var flux = new MemoryStream(); using (var plume = new BinaryWriter(flux, Encoding.UTF8, true)) {
                plume.Write(Encoding.ASCII.GetBytes(SIGNE)); plume.Write(batis.Count);
                foreach (var (m, sommets, indices) in batis) {
                    plume.Write(m.Nom); plume.Write((byte)m.Sorte); plume.Write((sbyte)m.Facon); plume.Write((byte)m.Rang); plume.Write(m.Largeur); plume.Write(m.Profondeur); plume.Write(m.Hauteur);
                    for (int n = 0; n < NIVEAUX; n++) { plume.Write(sommets[n].Length); plume.Write(indices[n].Length); }
                }
            }
            using (var serre = new DeflateStream(flux, System.IO.Compression.CompressionLevel.Optimal, true)) {
                void Ranger(byte[] octets, int pas) { int n = octets.Length / pas; var plans = new byte[octets.Length]; for (int o = 0, q = 0; o < pas; o++) for (int s = 0; s < n; s++, q++) plans[q] = octets[s * pas + o]; serre.Write(plans, 0, plans.Length); }
                foreach (var (_, sommets, indices) in batis) for (int n = 0; n < NIVEAUX; n++) { Ranger(MemoryMarshal.AsBytes(sommets[n].AsSpan()).ToArray(), TAILLE); Ranger(MemoryMarshal.AsBytes(indices[n].AsSpan()).ToArray(), 2); }
            }
            return flux.ToArray();
        }

        // Le maillage d'un modèle, monté à son premier dessin.
        public Mesh Maillage(int modele, int niveau) {
            Modele m = modeles[modele]; if (m.Maillages[niveau] != null) return m.Maillages[niveau];
            var maillage = new Mesh { name = m.Nom + (niveau == 0 ? "" : " de loin") }; int n = m.Sommets[niveau].Length / TAILLE; maillage.SetVertexBufferParams(n, DISPOSITION); maillage.SetVertexBufferData(m.Sommets[niveau], 0, 0, m.Sommets[niveau].Length);
            maillage.SetIndexBufferParams(m.Indices[niveau].Length, IndexFormat.UInt16); maillage.SetIndexBufferData(m.Indices[niveau], 0, 0, m.Indices[niveau].Length); maillage.SetSubMesh(0, new SubMeshDescriptor(0, m.Indices[niveau].Length), MeshUpdateFlags.DontRecalculateBounds);
            maillage.bounds = new Bounds(Vector3.zero, Vector3.one * 200f); maillage.UploadMeshData(true); return m.Maillages[niveau] = maillage;
        }
        public int Triangles(int modele, int niveau) => modeles[modele].Indices[niveau].Length / 3;
        public void Oublier() { foreach (Modele m in modeles) for (int n = 0; n < NIVEAUX; n++) { if (m.Maillages[n] == null) continue; if (Application.isPlaying) UnityEngine.Object.Destroy(m.Maillages[n]); else UnityEngine.Object.DestroyImmediate(m.Maillages[n]); m.Maillages[n] = null; } }
    }
}
