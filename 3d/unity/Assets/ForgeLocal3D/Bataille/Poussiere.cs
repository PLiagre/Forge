using System.Collections.Generic;
using System.Runtime.InteropServices;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using Random = Unity.Mathematics.Random;

namespace Forge.Bataille
{
    // Ce que les pas et les sabots lèvent : la poussière d'un sol sec, la neige poudreuse, presque rien d'un sol trempé. Des bouffées que le
    // vent emporte, rangées dans un anneau ; leur vie est au shader.
    public sealed class Poussiere : DessinDeBataille
    {
        [StructLayout(LayoutKind.Sequential)] struct Bouffee { public float4 ou, elan, sorte; } // où et quand elle naît ; sa course et sa grosseur ; ce qu'elle dure, son épaisseur, sa blancheur, un hasard
        const int TOUTES = 6144; static readonly int LISTE = Shader.PropertyToID("_BouffeesLevees"), INSTANT = Shader.PropertyToID("_InstantDesBouffees");
        Material materiau; GraphicsBuffer tampon; MaterialPropertyBlock bloc; readonly Bouffee[] liste = new Bouffee[TOUTES]; int suivant, premierNeuf, neufs, nombre; Random alea = new Random(41); float instant, leve, blanche; float[] restes;

        // `sol` : ce que le monde en dit ; il décide de ce qui se lève.
        public void Preparer(Shader shader, string sol, int troupes)
        {
            Rendre(); materiau = Matiere(shader, "Poussière"); tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, TOUTES, Marshal.SizeOf<Bouffee>()); bloc = new MaterialPropertyBlock(); restes = new float[troupes]; suivant = neufs = nombre = premierNeuf = 0; leve = sol == "sec" ? 1 : sol == "neige" ? 0.72f : 0.1f; blanche = sol == "neige" ? 1 : 0;
        }

        // Chaque troupe lève sa part : ce que ses hommes parcourent, et bien davantage au galop.
        public void Lever(MiseEnScene scene, in Relief relief, IReadOnlyList<TroupeDeBataille> troupes, double temps, float duree)
        {
            instant = (float)temps; if (duree <= 0) return; var tous = scene.Hommes.Tous;
            for (int i = 0; i < troupes.Count; i++)
            {
                var t = scene.Hommes.Troupes[i]; if (t.debout == 0 || t.lieu != LieuDeTroupe.Dehors) continue; float vite = math.length(t.elan); bool melee = t.attitude == Attitude.Melee; float par = t.montee ? 0.012f * vite * vite : 0.011f * math.max(0, vite - 0.4f); if (melee) par += t.montee ? 0.12f : 0.035f;
                restes[i] += par * leve * t.debout * duree; int n = math.min(24, (int)restes[i]); restes[i] -= n; if (restes[i] > 4) restes[i] = 0;
                for (; n > 0; n--)
                {
                    int place = melee ? alea.NextInt(math.min(t.debout, t.files * 2)) : alea.NextInt(t.debout); var h = tous[scene.Hommes.Homme(i, place)]; float force = t.montee ? 1.5f : 0.85f; float2 p = h.ou + alea.NextFloat2(-0.6f, 0.6f);
                    Ranger(new Bouffee { ou = new float4(p.x, relief.Lire(p).x + 0.12f, p.y, instant), elan = new float4(h.elan.x * 0.35f, alea.NextFloat(0.25f, 0.7f) * force, h.elan.y * 0.35f, alea.NextFloat(0.9f, 1.7f) * force), sorte = new float4(alea.NextFloat(5, 11) * (t.montee ? 1.25f : 1), math.saturate((t.montee ? 0.30f : 0.17f) * leve * alea.NextFloat(0.6f, 1.2f)), blanche, alea.NextFloat()) });
                }
            }
        }
        // Une bouffée que rien de ce qui marche n'a levée : une pierre tombe, un bélier frappe. `blancheur` : 0, de la terre ; 1, de la neige ; entre les deux, du mortier.
        public void Souffler(float3 ou, float3 elan, float taille, float vie, float epaisseur, float blancheur, double temps) => Ranger(new Bouffee { ou = new float4(ou, (float)temps), elan = new float4(elan, taille), sorte = new float4(vie, epaisseur, blancheur, alea.NextFloat()) });
        void Ranger(in Bouffee b) { liste[suivant] = b; if (neufs == 0) premierNeuf = suivant; suivant = (suivant + 1) % TOUTES; neufs = math.min(neufs + 1, TOUTES); nombre = math.min(nombre + 1, TOUTES); }
        public void Oublier() { suivant = neufs = nombre = premierNeuf = 0; }

        protected override void Dessiner(Camera camera)
        {
            if (nombre == 0 || materiau == null) return;
            if (neufs > 0) { int bout = math.min(neufs, TOUTES - premierNeuf); tampon.SetData(liste, premierNeuf, premierNeuf, bout); if (bout < neufs) tampon.SetData(liste, 0, 0, neufs - bout); neufs = 0; }
            bloc.SetBuffer(LISTE, tampon); bloc.SetFloat(INSTANT, instant); Graphics.RenderPrimitives(new RenderParams(materiau) { worldBounds = PARTOUT, matProps = bloc, camera = camera, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false, layer = gameObject.layer }, MeshTopology.Triangles, 6, nombre);
        }
        void Rendre() { tampon?.Dispose(); tampon = null; if (materiau != null) Destroy(materiau); }
        void OnDestroy() => Rendre();
    }
}
