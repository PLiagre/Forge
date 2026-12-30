using System.Collections.Generic;
using System.Runtime.InteropServices;
using Unity.Burst;
using Unity.Collections;
using Unity.Collections.LowLevel.Unsafe;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Une pièce du kit posée dans un bâtiment. Repère du bâtiment : x le long de la façade sur rue, y vers le haut depuis
    // le seuil, z vers le fond. Une échelle négative en x retourne la pièce.
    public struct Pose
    {
        public int piece;
        public float3 ou;
        public float angle;      // autour de la verticale, en radians, au sens de Unity
        public float3 echelle;
        public float2 glisse;    // ce qu'on ajoute aux coordonnées de texture : deux travées voisines ne se répètent pas
        public byte recul;       // niveaux de détail en moins : un mur qu'on ne voit jamais de près
        public byte mural;       // 1, pendu à un mur : la terre du sol ne le salit pas
        public float pente;      // mètres de montée par mètre le long de son x : un muret suit la rue, ses pierres restent d'aplomb
    }

    // Comment un bâtiment a vieilli : son faîte ploie, ses murs penchent et ondulent. Rien ne bouge au pied des murs.
    public struct Gauchissement
    {
        public float2 penche;        // mètres de dévers par mètre de hauteur, en x et en z
        public float creux;          // flèche du faîte au milieu, en mètres
        public float mur, sommet;    // hauteur du mur, hauteur du faîte
        public float2 faite;         // début et fin du faîte le long de son axe
        public bool faiteEnZ;
        public float3 phases;
        public float onde;           // amplitude de l'ondulation, en mètres

        public float3 Tordre(float3 p)
        {
            float k = math.saturate((p.y - 0.25f) / 2.2f);
            float3 q = p;
            q.xz += penche * math.max(0, p.y - 0.25f);
            q += onde * k * new float3(math.sin(p.y * 1.7f + p.z * 0.9f + phases.x), 0.7f * math.sin(p.x * 1.1f + p.z * 0.8f + phases.y), math.sin(p.x * 0.9f + p.y * 1.3f + phases.z));
            float t = math.saturate(((faiteEnZ ? p.z : p.x) - faite.x) / math.max(0.1f, faite.y - faite.x));
            q.y -= creux * math.sin(math.PI * t) * math.saturate((p.y - mur) / math.max(0.1f, sommet - mur));
            return q;
        }
    }

    // Un sommet du bâti fusionné, 36 octets. Les shaders lisent cette disposition (`Bati.shader`).
    [StructLayout(LayoutKind.Sequential)]
    public struct SommetDuBati
    {
        public float3 position;
        public uint normale;     // quatre octets signés
        public Color32 teinte;   // la teinte de la matière dans cette maison ; l'occlusion dans l'alpha
        public float2 uv;        // en mètres
        public Color32 etat;     // rang de la matière, variation, usure, intérieur
        public Color32 lieu;     // hauteur au-dessus du sol sur 10 m, hasard de la maison, 0, 0

        public static readonly VertexAttributeDescriptor[] Disposition =
        {
            new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float32, 3),
            new VertexAttributeDescriptor(VertexAttribute.Normal, VertexAttributeFormat.SNorm8, 4),
            new VertexAttributeDescriptor(VertexAttribute.Color, VertexAttributeFormat.UNorm8, 4),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord0, VertexAttributeFormat.Float32, 2),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord1, VertexAttributeFormat.UNorm8, 4),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord2, VertexAttributeFormat.UNorm8, 4),
        };
    }

    // Fond les pièces d'un bâtiment en un maillage par niveau de détail : un bâtiment se dessine alors en un appel.
    public static class Assemblage
    {
        public const float HAUTEUR_NOTEE = 10f; // ce que code `lieu.r`

        // Les matières dont la texture peut glisser d'une travée à l'autre. Une pierre sculptée ou un rang de toit, non :
        // leur relief est taillé sur l'image.
        static readonly string[] FIXES = { "moellons", "rempart", "pierre_enduite", "ardoise", "bardeaux", "chaume", "verre", "couleurs" };

        public static uint MasqueDesGlissantes(MatieresDeMontagne m)
        {
            uint masque = 0;
            for (int i = 0; i < m.couches.Length; i++) if (System.Array.IndexOf(FIXES, m.couches[i].id) < 0) masque |= 1u << i;
            return masque;
        }

        // Une fusion en cours, sur un fil de travail. `Achever` attend sa fin et rend le maillage ; il se joue sur le fil principal.
        public sealed class Fusion
        {
            internal NativeArray<Pose> poses; internal NativeArray<Color32> teintes; internal NativeArray<float3> bornes; internal Mesh.MeshDataArray sorties; internal JobHandle travail; internal int indices; internal string nom;
            public bool Prete => travail.IsCompleted;
            public Mesh Achever()
            {
                travail.Complete(); const MeshUpdateFlags SANS = MeshUpdateFlags.DontRecalculateBounds | MeshUpdateFlags.DontValidateIndices;
                var data = sorties[0]; data.subMeshCount = 1; data.SetSubMesh(0, new SubMeshDescriptor(0, indices), SANS);
                var maillage = new Mesh { name = nom, indexFormat = IndexFormat.UInt32 };
                Mesh.ApplyAndDisposeWritableMeshData(sorties, maillage, SANS);
                // De loin, un objet peut ne plus rien avoir à montrer : ses bornes sont alors nulles, et non une boîte à l'envers.
                var boite = new Bounds(); if (indices > 0) boite.SetMinMax(bornes[0], bornes[1]); maillage.bounds = boite;
                poses.Dispose(); teintes.Dispose(); bornes.Dispose();
                return maillage;
            }
        }

        // `sol` : la hauteur du terrain aux quatre coins (x0 z0, x1 z0, x0 z1, x1 z1) du rectangle `emprise` (x0, z0, x1, z1),
        // comptée depuis le seuil. `teintes` : une par matière, dans l'ordre du kit. `chacunSonSol` : des objets épars, chacun le pied
        // au sol.
        public static Fusion Commencer(KitCharge kit, List<Pose> poses, int niveau, Color32[] teintes, in Gauchissement g, float4 sol, float4 emprise, byte hasard, string nom, bool chacunSonSol = false)
        {
            var f = new Fusion { nom = nom, poses = new NativeArray<Pose>(poses.Count, Allocator.Persistent, NativeArrayOptions.UninitializedMemory), teintes = new NativeArray<Color32>(teintes, Allocator.Persistent), bornes = new NativeArray<float3>(2, Allocator.Persistent) };
            int sommets = 0, indices = 0;
            for (int i = 0; i < poses.Count; i++)
            {
                f.poses[i] = poses[i];
                var t = kit.Lire(poses[i].piece, math.min(niveau + poses[i].recul, KitDeMontagne.NIVEAUX - 1));
                sommets += t.sommets; indices += t.indices;
            }
            f.indices = indices; f.sorties = Mesh.AllocateWritableMeshData(1);
            var data = f.sorties[0];
            data.SetVertexBufferParams(sommets, SommetDuBati.Disposition);
            data.SetIndexBufferParams(indices, IndexFormat.UInt32);
            f.travail = new Travail
            {
                positions = kit.positions, normales = kit.normales, uvs = kit.uvs, etats = kit.etats, couches = kit.couches, indices = kit.indices, tranches = kit.tranches,
                poses = f.poses, teintes = f.teintes, niveau = niveau, glissantes = MasqueDesGlissantes(kit.Matieres), g = g, sol = sol, emprise = emprise, hasard = hasard, chacunSonSol = chacunSonSol,
                sortie = data.GetVertexData<SommetDuBati>(), triangles = data.GetIndexData<uint>(), bornes = f.bornes,
            }.Schedule();
            return f;
        }

        public static Mesh Fondre(KitCharge kit, List<Pose> poses, int niveau, Color32[] teintes, in Gauchissement g, float4 sol, float4 emprise, byte hasard, string nom) =>
            Commencer(kit, poses, niveau, teintes, g, sol, emprise, hasard, nom).Achever();

        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Travail : IJob
        {
            [ReadOnly] public NativeArray<float3> positions, normales;
            [ReadOnly] public NativeArray<float2> uvs;
            [ReadOnly] public NativeArray<Color32> etats, teintes;
            [ReadOnly] public NativeArray<byte> couches;
            [ReadOnly] public NativeArray<int> indices;
            [ReadOnly] public NativeArray<KitCharge.Tranche> tranches;
            [ReadOnly] public NativeArray<Pose> poses;
            public int niveau; public uint glissantes; public Gauchissement g; public float4 sol, emprise; public byte hasard; public bool chacunSonSol;
            [NativeDisableContainerSafetyRestriction] public NativeArray<SommetDuBati> sortie;
            [NativeDisableContainerSafetyRestriction] public NativeArray<uint> triangles;
            public NativeArray<float3> bornes;

            public void Execute()
            {
                int s = 0, q = 0;
                float3 bas = float.MaxValue, haut = float.MinValue;
                for (int i = 0; i < poses.Length; i++)
                {
                    Pose p = poses[i];
                    var t = tranches[p.piece * KitDeMontagne.NIVEAUX + math.min(niveau + p.recul, KitDeMontagne.NIVEAUX - 1)];
                    math.sincos(p.angle, out float si, out float co);
                    bool miroir = p.echelle.x * p.echelle.y * p.echelle.z < 0;
                    float3 inverse = 1 / p.echelle;
                    for (int v = 0; v < t.sommets; v++)
                    {
                        int k = t.sommet + v;
                        float3 a = positions[k] * p.echelle, n = normales[k] * inverse; float pied = a.y; a.y += a.x * p.pente; n.x -= n.y * p.pente;
                        a = new float3(a.x * co + a.z * si, a.y, -a.x * si + a.z * co) + p.ou;
                        n = math.normalizesafe(new float3(n.x * co + n.z * si, n.y, -n.x * si + n.z * co), new float3(0, 1, 0));
                        float2 e = math.saturate((a.xz - emprise.xy) / math.max(0.01f, emprise.zw - emprise.xy));
                        float terrain = math.lerp(math.lerp(sol.x, sol.y, e.x), math.lerp(sol.z, sol.w, e.x), e.y);
                        float hauteur = p.mural != 0 ? 1 : math.saturate((chacunSonSol ? pied : a.y - terrain) / HAUTEUR_NOTEE);
                        a = g.Tordre(a);
                        bas = math.min(bas, a); haut = math.max(haut, a);
                        byte couche = couches[k];
                        Color32 etat = etats[k], teinte = teintes[couche];
                        teinte.a = etat.r;
                        int3 nn = (int3)math.round(n * 127);
                        sortie[s + v] = new SommetDuBati
                        {
                            position = a,
                            normale = (uint)(nn.x & 255) | (uint)(nn.y & 255) << 8 | (uint)(nn.z & 255) << 16,
                            teinte = teinte,
                            uv = uvs[k] + ((glissantes >> couche & 1) != 0 ? p.glisse : 0),
                            etat = new Color32(couche, etat.g, etat.b, etat.a),
                            lieu = new Color32((byte)math.round(hauteur * 255), hasard, 0, 0),
                        };
                    }
                    for (int v = 0; v < t.indices; v += 3)
                    {
                        int k = t.triangle + v;
                        triangles[q + v] = (uint)(indices[k] + s);
                        triangles[q + v + 1] = (uint)(indices[miroir ? k + 2 : k + 1] + s);
                        triangles[q + v + 2] = (uint)(indices[miroir ? k + 1 : k + 2] + s);
                    }
                    s += t.sommets; q += t.indices;
                }
                bornes[0] = bas; bornes[1] = haut;
            }
        }
    }
}
