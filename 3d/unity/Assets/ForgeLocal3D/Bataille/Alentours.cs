using System;
using System.Collections.Generic;
using Forge.Montagne;
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Ce qu'on voit autour d'un champ de bataille, jusqu'à l'horizon. Le monde ne sert que le champ ; au-delà, l'image des hauteurs que lit
    // `Lointain` se refait ici d'après le genre de relief : en montagne, un fond de vallée pris dans le vrai relief des Alpes, tourné ; ailleurs,
    // des ondulations. Un même lieu a toujours les mêmes alentours. Rien n'en revient au monde.
    public static class Alentours
    {
        public const int COTE = 2048; const float DEMI = Lointain.DEMI, PLAT = 1600; const int GROSSE = 128, CHOIX = 20;
        public static bool EnMontagne(string relief) => relief == "montagne" || relief == "haute_montagne";

        // `vrai` : le relief des Alpes, seize bits, au seizième de mètre. L'image rendue est à qui l'a demandée.
        public static Texture2D Image(string relief, int cellule, int rang, Texture2D vrai)
        {
            if (vrai.format != TextureFormat.R16 || !vrai.isReadable || vrai.width != COTE) throw new InvalidOperationException("relief lointain : une image lisible de seize bits et de " + COTE + " points attendue, reçu " + vrai.format + " " + vrai.width);
            uint graine = math.hash(new int3(cellule, rang, 1400)) | 1; var alea = new Unity.Mathematics.Random(graine);
            var image = new Texture2D(COTE, COTE, TextureFormat.R16, false, true) { name = "Alentours de la bataille", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear }; var vers = image.GetPixelData<ushort>(0);
            if (EnMontagne(relief))
            {
                var lu = vrai.GetPixelData<ushort>(0); float2 ici = Vallon(lu, (int)(graine % CHOIX), relief == "haute_montagne"); float angle = alea.NextFloat(0, 2 * math.PI);
                new Tourner { de = lu, vers = vers, ici = ici, x = new float2(math.cos(angle), math.sin(angle)), miroir = alea.NextBool() ? -1 : 1 }.Schedule(COTE, 16).Complete();
            }
            else
            {
                // Le pied, les ondulations de près et de loin, et les hauteurs qui ferment l'horizon.
                float4 formes = relief == "colline" ? new float4(340, 46, 20, 190) : relief == "marais" ? new float4(296, 2.5f, 1.2f, 70) : new float4(306, 11, 4.5f, 120);
                new Onduler { vers = vers, formes = formes, depuis = alea.NextFloat2(-9000, 9000) }.Schedule(COTE, 16).Complete();
            }
            image.Apply(false, false); return image;
        }

        // Le rang-ième des endroits les plus plats du relief, chacun à l'écart des autres : c'est là qu'une armée se range.
        static float2 Vallon(NativeArray<ushort> h, int rang, bool haut)
        {
            float maille = 2 * DEMI / GROSSE; int r = (int)math.ceil(PLAT / maille); var notes = new List<(float note, float2 ou)>(); var g = new float[GROSSE * GROSSE];
            for (int j = 0; j < GROSSE; j++) for (int i = 0; i < GROSSE; i++) g[j * GROSSE + i] = Lointain.Lire(h, COTE, (new float2(i, j) + 0.5f) * maille - DEMI);
            for (int j = 24; j < GROSSE - 24; j++)
                for (int i = 24; i < GROSSE - 24; i++)
                {
                    float somme = 0, carres = 0; int n = 0; for (int y = -r; y <= r; y++) for (int x = -r; x <= r; x++) { float v = g[(j + y) * GROSSE + i + x]; somme += v; carres += v * v; n++; }
                    float moyenne = somme / n, ecart = math.sqrt(math.max(0, carres / n - moyenne * moyenne)); if (moyenne < 236) continue; // un lac n'est pas un pré
                    notes.Add((ecart + (haut ? math.max(0, 720 - moyenne) * 0.12f : math.max(0, moyenne - 520) * 0.05f), (new float2(i, j) + 0.5f) * maille - DEMI));
                }
            notes.Sort((a, b) => a.note != b.note ? a.note.CompareTo(b.note) : a.ou.x != b.ou.x ? a.ou.x.CompareTo(b.ou.x) : a.ou.y.CompareTo(b.ou.y)); var pris = new List<float2>();
            foreach (var (_, ou) in notes) { bool libre = true; foreach (var p in pris) if (math.distance(p, ou) < 2 * PLAT) { libre = false; break; } if (!libre) continue; if (pris.Count == rang) return ou; pris.Add(ou); }
            return pris.Count > 0 ? pris[rang % pris.Count] : default;
        }

        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Tourner : IJobParallelFor
        {
            [ReadOnly] public NativeArray<ushort> de; [NativeDisableParallelForRestriction] public NativeArray<ushort> vers; public float2 ici, x; public float miroir;
            public void Execute(int j)
            {
                for (int i = 0; i < COTE; i++)
                {
                    float2 p = ((new float2(i, j) + 0.5f) / COTE * 2 - 1) * DEMI; p.x *= miroir; float2 q = ici + x * p.x + new float2(-x.y, x.x) * p.y;
                    // Au-delà de l'image, on revient sur ses pas : l'horizon ne finit pas en marche d'escalier.
                    float2 u = (q + DEMI) / (2 * DEMI); u -= 2 * math.floor(u / 2); q = (1 - math.abs(1 - u)) * 2 * DEMI - DEMI; vers[j * COTE + i] = (ushort)math.round(math.clamp(Lointain.Lire(de, COTE, q) * 16, 0, 65535));
                }
            }
        }

        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Onduler : IJobParallelFor
        {
            [NativeDisableParallelForRestriction] public NativeArray<ushort> vers; public float4 formes; public float2 depuis;
            public void Execute(int j)
            {
                for (int i = 0; i < COTE; i++)
                {
                    float2 p = ((new float2(i, j) + 0.5f) / COTE * 2 - 1) * DEMI, q = p + depuis; float loin = math.length(p);
                    float h = formes.x + formes.y * noise.snoise(q / 2300) + formes.z * noise.snoise(q / 760 + 5) + 0.25f * formes.z * noise.snoise(q / 240 + 9);
                    float crete = 0.55f + 0.45f * noise.snoise(q / 7400 + 3); h += formes.w * math.smoothstep(5000, 21000, loin) * crete * (0.8f + 0.2f * noise.snoise(q / 1500 + 17));
                    vers[j * COTE + i] = (ushort)math.round(math.clamp(h * 16, 0, 65535));
                }
            }
        }
    }
}
