using System.Collections.Generic;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Bataille
{
    // Ce que les pas et les sabots lèvent : la poussière d'un sol sec, la neige poudreuse, presque rien d'un sol trempé.
    public sealed class PoussiereDesPas
    {
        readonly Poussiere poussiere; readonly float[] restes; readonly float leve, blanche; Random alea = new Random(41);

        // `sol` : ce que le monde en dit ; il décide de ce qui se lève.
        public PoussiereDesPas(Poussiere poussiere, string sol, int troupes) { this.poussiere = poussiere; restes = new float[troupes]; leve = sol == "sec" ? 1 : sol == "neige" ? 0.72f : 0.1f; blanche = sol == "neige" ? 1 : 0; }

        // Chaque troupe lève sa part : ce que ses hommes parcourent, et bien davantage au galop.
        public void Lever(MiseEnScene scene, in Relief relief, IReadOnlyList<TroupeDeBataille> troupes, double temps, float duree)
        {
            if (duree <= 0) return; var tous = scene.Hommes.Tous;
            for (int i = 0; i < troupes.Count; i++)
            {
                var t = scene.Hommes.Troupes[i]; if (t.debout == 0 || t.lieu != LieuDeTroupe.Dehors) continue; float vite = math.length(t.elan); bool melee = t.attitude == Attitude.Melee; float par = t.montee ? 0.012f * vite * vite : 0.011f * math.max(0, vite - 0.4f); if (melee) par += t.montee ? 0.12f : 0.035f;
                restes[i] += par * leve * t.debout * duree; int n = math.min(24, (int)restes[i]); restes[i] -= n; if (restes[i] > 4) restes[i] = 0;
                for (; n > 0; n--)
                {
                    int place = melee ? alea.NextInt(math.min(t.debout, t.files * 2)) : alea.NextInt(t.debout); var h = tous[scene.Hommes.Homme(i, place)]; float force = t.montee ? 1.5f : 0.85f; float2 p = h.ou + alea.NextFloat2(-0.6f, 0.6f);
                    poussiere.Souffler(new float3(p.x, relief.Lire(p).x + 0.12f, p.y), new float3(h.elan.x * 0.35f, alea.NextFloat(0.25f, 0.7f) * force, h.elan.y * 0.35f), alea.NextFloat(0.9f, 1.7f) * force, alea.NextFloat(5, 11) * (t.montee ? 1.25f : 1), math.saturate((t.montee ? 0.30f : 0.17f) * leve * alea.NextFloat(0.6f, 1.2f)), blanche, temps);
                }
            }
        }
    }
}
