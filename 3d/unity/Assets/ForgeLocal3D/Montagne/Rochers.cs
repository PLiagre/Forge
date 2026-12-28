using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Les pierres tombées : au pied d'une falaise et sur ses replats, des éclats que la chute a semés, les gros plus loin que les
    // petits ; le long de l'eau, des galets. Toujours les mêmes pour un même terrain.
    public sealed class Rochers : MonoBehaviour
    {
        static readonly float[] SEUILS = { 0.16f, 0.045f, 0.009f };
        Material materiau; RochesDeMontagne.Roche[] eclats, galets;
        public int Nombre { get; private set; }

        public void Preparer(ReglagesDeMontagne r)
        {
            RochesDeMontagne.Roche[] Du(bool eclat) => r.roches == null ? Array.Empty<RochesDeMontagne.Roche>() : Array.FindAll(r.roches.roches, q => q.eclat == eclat);
            eclats = Du(true); galets = Du(false); if (eclats.Length == 0 || galets.Length == 0) throw new InvalidOperationException("ville de montagne sans rochers : refaire les réglages");
            materiau = new Material(r.shaderRoche) { name = "Roche", enableInstancing = true }; r.sol.Remplir(materiau, "_SolCouches");
        }

        // `gene` : ce qu'une pierre ne doit pas toucher, un chemin ou un mur, à la distance donnée. `replats` : ceux des falaises.
        public void Ebouler(in ReliefDuSite.Sol sol, Func<float, float, float> hauteur, Func<float2, float, bool> gene, IReadOnlyList<float4> replats, uint graine)
        {
            var r = new Random(graine); const float PAS = 2.6f; float2 coin = new float2(sol.coin.x, sol.coin.y);
            for (float z = 40; z < sol.largeur - 40; z += PAS)
                for (float x = 40; x < sol.largeur - 40; x += PAS)
                {
                    float2 p = coin + new float2(x, z) + r.NextFloat2(-PAS / 2, PAS / 2); float4 abord = sol.Abord(p); if (abord.x < 0.12f || sol.Roche(p).Part > 0.2f) continue;
                    // En remontant la pente, à combien est la paroi d'où elles tombent ?
                    float loin = 0; for (float d = 2; d < 34 && loin == 0; d += 2) if (sol.Roche(p - abord.zw * d).Part > 0.6f) loin = d; if (loin == 0 || r.NextFloat() > 0.42f * math.exp(-loin / 10)) continue;
                    float e = 0.16f + (0.7f + loin * 0.05f) * math.pow(r.NextFloat(), 3.2f); if (gene(p, 0.7f + e)) continue;
                    Tomber(ref r, eclats, p, hauteur(p.x, p.y), e);
                    // Un gros bloc se brise en arrivant.
                    if (e > 0.75f) for (int k = r.NextInt(2, 6); k > 0; k--) { math.sincos(r.NextFloat(math.PI * 2), out float s, out float c); float2 q = p + new float2(c, s) * e * r.NextFloat(1.1f, 2.4f); if (!gene(q, 0.8f)) Tomber(ref r, eclats, q, hauteur(q.x, q.y), e * r.NextFloat(0.12f, 0.4f)); }
                }
            // Sur un replat, une pierre tient si la roche y passe au-dessus du terrain, et loin d'un chemin.
            foreach (var v in replats) if (r.NextFloat() < 0.03f && v.w > 0.3f && !gene(v.xz, 0.9f)) Tomber(ref r, eclats, v.xz, v.y, 0.18f + 0.5f * math.pow(r.NextFloat(), 3));
        }

        // Des galets le long de l'eau : les deux tiers au sec, le reste dans le lit.
        public void Border(IReadOnlyList<float2> rive, Func<float, float, float> sol, Func<float2, float, bool> gene, uint graine)
        {
            var r = new Random(graine);
            foreach (var q in rive) { float2 p = q + r.NextFloat2(-1.6f, 1.6f); if (!gene(p, 1.2f)) Tomber(ref r, galets, p, sol(p.x, p.y), 0.25f + 0.8f * math.pow(r.NextFloat(), 2.5f)); }
        }

        // Une pierre est à demi enterrée : le quart de sa hauteur, ou un peu plus.
        void Tomber(ref Random r, RochesDeMontagne.Roche[] parmi, float2 ou, float y, float e)
        {
            var roche = parmi[r.NextInt(parmi.Length)]; float penche = parmi == eclats ? 32 : 14; var go = new GameObject(roche.nom); go.transform.SetParent(transform, false);
            go.transform.SetPositionAndRotation(new Vector3(ou.x, y - roche.taille.y * e * r.NextFloat(0.24f, 0.45f), ou.y), Quaternion.Euler(r.NextFloat(-penche, penche), r.NextFloat(0, 360), r.NextFloat(-penche, penche))); go.transform.localScale = new Vector3(e, e * r.NextFloat(0.75f, 1.1f), e);
            var lods = new LOD[roche.maillages.Length];
            for (int k = 0; k < lods.Length; k++)
            {
                var enfant = new GameObject("Niveau " + k); enfant.transform.SetParent(go.transform, false); enfant.AddComponent<MeshFilter>().sharedMesh = roche.maillages[k];
                var m = enfant.AddComponent<MeshRenderer>(); m.sharedMaterial = materiau; m.lightProbeUsage = LightProbeUsage.Off; lods[k] = new LOD(SEUILS[k], new Renderer[] { m }) { fadeTransitionWidth = 0.12f };
            }
            var g = go.AddComponent<LODGroup>(); g.fadeMode = LODFadeMode.CrossFade; g.SetLODs(lods); g.RecalculateBounds(); Nombre++;
        }

        void OnDestroy() { if (materiau != null) Destroy(materiau); }
    }
}
