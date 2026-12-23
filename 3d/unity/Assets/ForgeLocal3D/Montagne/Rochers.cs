using System;
using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Habille les falaises et les rives. Le terrain n'est qu'une nappe : il ne sait faire ni surplomb ni bloc. On plaque donc sur
    // chaque pente raide de vraies parois, les plus grandes d'abord, qui se chevauchent sans se répéter ; des blocs roulent à
    // leur pied. Toujours les mêmes pour un même terrain.
    public sealed class Rochers : MonoBehaviour
    {
        static readonly float[] SEUILS_DE_PAROI = { 0.42f, 0.11f, 0.008f }, SEUILS_DE_BLOC = { 0.16f, 0.045f, 0.009f };
        const float AVANCEE = 0.1f; // de combien, en part de son épaisseur, une paroi sort de la pente
        Material materiau; ReglagesDeMontagne reglages; readonly List<float4> poses = new List<float4>();
        public int Nombre => poses.Count;

        public void Preparer(ReglagesDeMontagne r)
        {
            reglages = r; if (r.roches == null || r.roches.roches.Length == 0) throw new InvalidOperationException("ville de montagne sans rochers : refaire les réglages");
            materiau = new Material(r.shaderRoche) { name = "Roche", enableInstancing = true }; r.sol.Remplir(materiau, "_SolCouches");
        }

        // Le bout de la jupe d'une paroi, dans son repère : les sommets que `roches.py` a tirés de son bord ouvert vers la pente. Un
        // tel sommet a son jumeau sur le bord, en avant et au-dessus de lui, toujours du même écart.
        public static Vector3[] Jupe(in RochesDeMontagne.Roche roche)
        {
            const float TIRE = 0.6f, BAISSE = 0.25f, SERRE = 0.86f, JEU = 0.02f; float p = roche.taille.z * TIRE / (1 + TIRE); // la taille compte la jupe
            var s = roche.maillages[roche.maillages.Length - 1].vertices; var bout = new List<Vector3>();
            foreach (var v in s) foreach (var w in s) if (math.abs(v.z - w.z + p) < JEU && math.abs(v.y - w.y + p * BAISSE) < JEU && math.abs(v.x - w.x * SERRE) < JEU) { bout.Add(v); break; }
            if (bout.Count < 12) throw new InvalidOperationException("paroi sans jupe : " + roche.nom); return bout.ToArray();
        }

        struct Pente { public float2 ou, bas; public float raide, y; }

        // `sol` : la hauteur du terrain. `gene` : ce qu'un rocher ne doit pas toucher, un chemin ou un mur, à la distance donnée.
        public void Plaquer(Func<float, float, float> sol, Func<float2, float, bool> gene, float2 coin, float largeur, uint graine)
        {
            var pentes = new List<Pente>(); var r = new Random(graine); const float PAS = 3;
            for (float z = coin.y + 60; z < coin.y + largeur - 60; z += PAS)
                for (float x = coin.x + 60; x < coin.x + largeur - 60; x += PAS)
                {
                    float2 g = new float2(sol(x + PAS, z) - sol(x - PAS, z), sol(x, z + PAS) - sol(x, z - PAS)) / (2 * PAS); float raide = math.length(g); if (raide < 0.36f) continue;
                    pentes.Add(new Pente { ou = new float2(x, z), bas = -g / raide, raide = raide, y = sol(x, z) });
                }
            // Un ordre au hasard, toujours le même : les rochers ne s'alignent pas sur la grille.
            for (int i = pentes.Count - 1; i > 0; i--) { int j = r.NextInt(i + 1); (pentes[i], pentes[j]) = (pentes[j], pentes[i]); }
            foreach (var (nom, plusPetit, plusGrand, ecart, raide) in new[] { ("paroi_1", 1.3f, 1.8f, 14f, 1.0f), ("paroi_2", 2.0f, 2.9f, 10f, 0.95f), ("paroi_3", 1.9f, 2.7f, 9f, 0.9f), ("paroi_1", 0.75f, 1.1f, 7.5f, 0.9f), ("paroi_4", 1.7f, 2.6f, 6.5f, 0.8f), ("paroi_0", 0.9f, 1.3f, 6f, 0.85f), ("paroi_2", 0.9f, 1.4f, 4.5f, 0.75f) })
            {
                int k = Array.FindIndex(reglages.roches.roches, q => q.nom == nom); if (k < 0) throw new InvalidOperationException("rocher absent du kit : " + nom);
                var roche = reglages.roches.roches[k]; var jupe = Jupe(roche);
                foreach (var p in pentes)
                {
                    if (p.raide < raide || !Libre(new float3(p.ou.x, p.y, p.ou.y), ecart)) continue;
                    float e = r.NextFloat(plusPetit, plusGrand); Vector3 t = roche.taille * e; float2 long_ = new float2(-p.bas.y, p.bas.x);
                    // Le haut d'une paroi ne dépasse pas la terre qu'elle retient ; son pied descend sous celle qu'elle domine.
                    float haut = math.min(sol(p.ou.x - p.bas.x * 5, p.ou.y - p.bas.y * 5), math.min(sol(p.ou.x - p.bas.x * 5 + long_.x * t.x * 0.35f, p.ou.y - p.bas.y * 5 + long_.y * t.x * 0.35f), sol(p.ou.x - p.bas.x * 5 - long_.x * t.x * 0.35f, p.ou.y - p.bas.y * 5 - long_.y * t.x * 0.35f)));
                    float y = math.min(p.y - t.y * 0.45f, haut + 0.35f - t.y * 0.93f); if (y < p.y - t.y * 0.9f) continue;
                    if (gene(p.ou + p.bas * t.z * 0.3f, 2.6f) || gene(p.ou + p.bas * t.z * 0.3f + long_ * t.x * 0.4f, 2.2f) || gene(p.ou + p.bas * t.z * 0.3f - long_ * t.x * 0.4f, 2.2f)) continue;
                    float couche = math.clamp(math.degrees(math.PI / 2 - math.atan(p.raide)) * 0.55f, 0, 26), lacet = math.degrees(math.atan2(p.bas.x, p.bas.y)) + r.NextFloat(-16, 16);
                    float2 ou = p.ou + p.bas * t.z * AVANCEE; var tour = Quaternion.Euler(0, lacet, 0) * Quaternion.Euler(-couche, 0, r.NextFloat(-5, 5)); var echelle = new Vector3(r.NextBool() ? -e : e, e * r.NextFloat(0.88f, 1.12f), e);
                    // Le bout de la jupe reste dans la terre. Une paroi s'enfonce un peu pour cela ; sur une crête trop mince, elle n'a pas sa place.
                    float sort = float.MinValue; foreach (var v in jupe) { Vector3 q = new Vector3(ou.x, y, ou.y) + tour * Vector3.Scale(echelle, v); sort = math.max(sort, q.y - sol(q.x, q.z)); }
                    if (sort > -0.1f) { y -= sort + 0.1f; if (sort > t.y * 0.15f || y < p.y - t.y * 0.9f) continue; }
                    Poser(roche, new Vector3(ou.x, y, ou.y), tour, echelle, SEUILS_DE_PAROI);
                    poses.Add(new float4(p.ou.x, p.y, p.ou.y, ecart));
                }
            }
            // Les blocs tombés, au pied des parois et sur l'éboulis.
            int blocs = 0;
            foreach (var p in pentes)
            {
                if (p.raide > 0.95f || blocs > 420) continue;
                float dessus = (sol(p.ou.x - p.bas.x * 14, p.ou.y - p.bas.y * 14) - p.y) / 14; if (dessus < 0.75f && r.NextFloat() > 0.02f || r.NextFloat() > 0.4f) continue;
                float2 ou = p.ou + r.NextFloat2(-1.5f, 1.5f); if (gene(ou, 1.8f)) continue;
                Bloc(ref r, ou, sol(ou.x, ou.y), 0.45f + 1.7f * math.pow(r.NextFloat(), 3)); blocs++;
            }
        }

        // Des galets et des blocs le long de l'eau : les deux tiers au sec, le reste dans le lit.
        public void Border(IReadOnlyList<float2> rive, Func<float, float, float> sol, Func<float2, float, bool> gene, uint graine)
        {
            var r = new Random(graine);
            foreach (var q in rive) { float2 p = q + r.NextFloat2(-1.6f, 1.6f); if (!gene(p, 1.2f)) Bloc(ref r, p, sol(p.x, p.y), 0.25f + 0.8f * math.pow(r.NextFloat(), 2.5f)); }
        }

        void Bloc(ref Random r, float2 ou, float y, float e)
        {
            var blocs = Array.FindAll(reglages.roches.roches, q => !q.paroi); var b = blocs[r.NextInt(blocs.Length)];
            Poser(b, new Vector3(ou.x, y - b.taille.y * e * r.NextFloat(0.28f, 0.45f), ou.y), Quaternion.Euler(r.NextFloat(-14, 14), r.NextFloat(0, 360), r.NextFloat(-14, 14)), new Vector3(e, e * r.NextFloat(0.75f, 1.1f), e), SEUILS_DE_BLOC);
        }

        bool Libre(float3 p, float ecart)
        {
            foreach (var q in poses) if (math.distance(p, q.xyz) < (ecart + q.w) * 0.5f) return false;
            return true;
        }

        void Poser(in RochesDeMontagne.Roche roche, Vector3 ou, Quaternion tour, Vector3 echelle, float[] seuils)
        {
            var go = new GameObject(roche.nom); go.transform.SetParent(transform, false); go.transform.SetPositionAndRotation(ou, tour); go.transform.localScale = echelle;
            var lods = new LOD[roche.maillages.Length];
            for (int k = 0; k < lods.Length; k++)
            {
                var enfant = new GameObject("Niveau " + k); enfant.transform.SetParent(go.transform, false); enfant.AddComponent<MeshFilter>().sharedMesh = roche.maillages[k];
                var m = enfant.AddComponent<MeshRenderer>(); m.sharedMaterial = materiau; m.lightProbeUsage = LightProbeUsage.Off; lods[k] = new LOD(seuils[k], new Renderer[] { m }) { fadeTransitionWidth = 0.12f };
            }
            var g = go.AddComponent<LODGroup>(); g.fadeMode = LODFadeMode.CrossFade; g.SetLODs(lods); g.RecalculateBounds();
        }

        void OnDestroy() { if (materiau != null) Destroy(materiau); }
    }
}
