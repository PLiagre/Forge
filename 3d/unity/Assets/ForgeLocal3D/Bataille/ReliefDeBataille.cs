using System;
using System.Collections.Generic;
using Forge.Montagne;
using Forge.Pont;
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Le terrain d'une bataille en rase campagne, au mètre et demi près, tiré du champ servi : ses collines, ses bois, son ruisseau. Il y ajoute ce que
    // le monde ne dit pas et qui ne pèse sur rien : les bosses d'un pré, les berges, un chemin, des champs au-delà du champ. Autour, il
    // rejoint les alentours sans une marche.
    public static class ReliefDeBataille
    {
        public const int COTE = 2048; public const float LARGEUR = 3072, DEMI = LARGEUR / 2;
        const float LISIERE = 60;               // au-delà du champ, tant de mètres gardent encore tout son relief
        const float CHEMIN = 0.5f;              // ce qu'un chemin de campagne a de foulé ; `Fouler`, dans SolDeMontagne.hlsl, le reconnaît à cette valeur
        const float PAS_DU_FIL = 6;             // entre deux points d'un ruisseau ou d'un chemin
        const float LANIERE = 11.5f;            // la largeur d'une lanière de champ

        // Le terrain fait : ce que `SolDeMontagne` pose, l'eau, et de quoi planter.
        public sealed class Terre
        {
            public float[] hauteurs; public half4[] masques; public Color32[] cultures; public Vector2 coin; public float altitude, demiDeLEau; public Vector3[] eau; public float2[] chemin; public ChampDeCombat champ; public uint graine;
            public float3 hameau;     // quelques maisons au bord du chemin, hors du champ : leur milieu, et jusqu'où elles vont ; un rayon nul, il n'y en a pas
            public float Hauteur(float2 p)
            {
                float2 g = math.clamp((p - (float2)coin) / LARGEUR * COTE - 0.5f, 0, COTE - 1.001f), f = math.frac(g); int k = (int)g.y * COTE + (int)g.x; return math.lerp(math.lerp(hauteurs[k], hauteurs[k + 1], f.x), math.lerp(hauteurs[k + COTE], hauteurs[k + COTE + 1], f.x), f.y);
            }
            // Personne n'y passe, l'eau n'y coule pas.
            public bool Libre(float2 p, float marge)
            {
                if (math.cmax(math.abs(p)) > DEMI - 2) return true; if (hameau.z > 0 && math.distance(p, hameau.xy) < hameau.z + marge + 6) return false; int2 i = math.clamp((int2)((p - (float2)coin) / LARGEUR * COTE), 0, COTE - 1); var m = masques[i.y * COTE + i.x]; return m.x < 0.1f && m.w < 0.08f && !(m.z > 1.01f) && (eau.Length == 0 || LoinDuFil(eau, p) > demiDeLEau + marge) && LoinDuFil(chemin, p) > 2.4f + marge;
            }
        }

        // La distance d'un point à un fil qui va du sud au nord. On ne regarde que ses bouts les plus proches de cette hauteur : au-delà de
        // quelques dizaines de mètres, elle n'est plus qu'une minoration grossière, et cela suffit à qui veut s'en écarter.
        static float LoinDuFil(Func<int, float2> fil, int nombre, float2 p)
        {
            const int AUTOUR = 14; if (nombre < 2) return 1e9f; int a = 0, b = nombre - 1; while (b - a > 1) { int m = (a + b) / 2; if (fil(m).y <= p.y) a = m; else b = m; }
            float d = 1e9f; for (int i = math.max(0, a - AUTOUR); i < math.min(nombre - 1, a + AUTOUR); i++) d = math.min(d, AuBout(fil(i), fil(i + 1), p, out _)); return d;
        }
        public static float LoinDuFil(Vector3[] fil, float2 p) => LoinDuFil(i => new float2(fil[i].x, fil[i].y), fil.Length, p);
        public static float LoinDuFil(float2[] fil, float2 p) => LoinDuFil(i => fil[i], fil.Length, p);
        // De combien ce point est hors d'un bois du monde. Le monde compte un rond ; sa lisière avance et recule autour de lui, sans l'agrandir.
        public static float HorsDuBois(float3 bois, float2 p) { float2 d = p - bois.xy; float ample = math.min(20, 0.17f * bois.z); return math.length(d) - bois.z + ample * noise.snoise(p / 52) + 0.4f * ample * noise.snoise(p / 19 + 8) + 1.8f * noise.snoise(p * 0.13f); }
        static float AuBout(float2 a, float2 b, float2 p, out float t) { float2 e = b - a; t = math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e))); return math.distance(p, a + e * t); }

        // Ce que la terre serait sans eau ni chemin : les collines du monde dans le champ, les alentours au-delà.
        struct Nature
        {
            [ReadOnly] public NativeArray<float4> collines; [ReadOnly] public NativeArray<ushort> loin; public float2 demi; public float altitude;
            public float Part(float2 p) { float2 t = (math.abs(p) - demi - LISIERE) / (DEMI - demi - LISIERE); return 1 - math.smoothstep(0, 1, math.saturate(math.cmax(t))); }
            public float Hauteur(float2 p)
            {
                float h = 0; for (int k = 0; k < collines.Length; k++) { var c = collines[k]; h += c.w / (1 + math.lengthsq(p - c.xy) / (c.z * c.z)); }
                float part = Part(p), l = part < 1 ? Lointain.Lire(loin, Alentours.COTE, p) - altitude : 0; h = altitude + math.lerp(l, h, part);
                return h + part * (0.9f * noise.snoise(p * 0.0105f + 40) + 0.38f * noise.snoise(p * 0.031f + 4) + 0.16f * noise.snoise(p * 0.083f + 7)) + 0.07f * noise.snoise(p * 0.21f + 3);
            }
        }

        // `alentours` : l'image de `Alentours.Image`, que le lointain montrera. Le milieu du champ y prend son altitude.
        public static Terre Faire(ChampDeCombat champ, Texture2D alentours, uint graine)
        {
            if (champ.Place != null) throw new ArgumentException("le terrain d'une place assaillie n'est pas celui d'une rase campagne", nameof(champ));
            var loin = alentours.GetPixelData<ushort>(0); float2 demi = new float2(champ.Largeur, champ.Profondeur) / 2; if (math.cmax(demi) + LISIERE > DEMI - 100) throw new ArgumentException("champ de " + champ.Largeur + " m : le terrain n'en fait que " + LARGEUR);
            float somme = 0; for (int j = -4; j <= 4; j++) for (int i = -4; i <= 4; i++) somme += Lointain.Lire(loin, Alentours.COTE, new float2(i, j) / 4 * demi);
            var collines = new NativeArray<float4>(champ.Collines.Length, Allocator.TempJob); float milieu = 0; for (int k = 0; k < collines.Length; k++) { var c = champ.Collines[k]; collines[k] = new float4(c.Centre.x, c.Centre.y, c.Rayon, c.Hauteur); }
            foreach (float a in champ.Altitudes) milieu += a / champ.Altitudes.Length;
            var nature = new Nature { collines = collines, loin = loin, demi = demi, altitude = somme / 81 - milieu };
            var terre = new Terre { coin = new Vector2(-DEMI, -DEMI), altitude = somme / 81, champ = champ, graine = graine, demiDeLEau = champ.LargeurDeLEau / 2, eau = Couler(champ.Eau, nature.Hauteur, DEMI, graine), hauteurs = new float[COTE * COTE], masques = new half4[COTE * COTE], cultures = new Color32[COTE * COTE] };
            terre.chemin = Cheminer(champ, terre.eau, graine); terre.hameau = Loger(terre, nature, graine);

            var eau = new NativeArray<float3>(terre.eau.Length, Allocator.TempJob); for (int i = 0; i < eau.Length; i++) eau[i] = terre.eau[i]; var chemin = new NativeArray<float2>(terre.chemin, Allocator.TempJob);
            var bois = new NativeArray<float3>(champ.Bois.Length, Allocator.TempJob); for (int k = 0; k < bois.Length; k++) bois[k] = new float3(champ.Bois[k].Centre.x, champ.Bois[k].Centre.y, champ.Bois[k].Rayon);
            var hauteurs = new NativeArray<float>(COTE * COTE, Allocator.TempJob, NativeArrayOptions.UninitializedMemory); var masques = new NativeArray<half4>(COTE * COTE, Allocator.TempJob, NativeArrayOptions.UninitializedMemory); var cultures = new NativeArray<Color32>(COTE * COTE, Allocator.TempJob, NativeArrayOptions.UninitializedMemory);
            new Rangee { nature = nature, eau = eau, chemin = chemin, bois = bois, demiDeLEau = terre.demiDeLEau, graine = graine, hameau = terre.hameau, hauteurs = hauteurs, masques = masques, cultures = cultures }.Schedule(COTE, 8).Complete();
            hauteurs.CopyTo(terre.hauteurs); masques.CopyTo(terre.masques); cultures.CopyTo(terre.cultures);
            collines.Dispose(); eau.Dispose(); chemin.Dispose(); bois.Dispose(); hauteurs.Dispose(); masques.Dispose(); cultures.Dispose(); return terre;
        }

        // Une courbe qui passe par ces points, prolongée tout droit jusqu'au bord d'un terrain de `demi` mètres de part et d'autre.
        static List<float2> Filer(IReadOnlyList<float2> points, float demi = DEMI)
        {
            var p = new List<float2>(points); float2 Bord(float2 de, float2 sens) { float2 t = (demi + 40 - de * math.sign(sens)) / math.max(math.abs(sens), 1e-4f); return de + sens * math.max(1, math.cmin(t)); }
            p.Insert(0, Bord(p[0], math.normalizesafe(p[0] - p[1], new float2(0, -1)))); p.Add(Bord(p[p.Count - 1], math.normalizesafe(p[p.Count - 1] - p[p.Count - 2], new float2(0, 1)))); var fil = new List<float2>();
            for (int i = 0; i + 1 < p.Count; i++)
            {
                float2 a = p[math.max(0, i - 1)], b = p[i], c = p[i + 1], d = p[math.min(p.Count - 1, i + 2)]; int n = math.max(1, (int)(math.distance(b, c) / PAS_DU_FIL));
                for (int k = 0; k < n; k++) { float t = k / (float)n; fil.Add(b + 0.5f * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))); }
            }
            fil.Add(p[p.Count - 1]); return fil;
        }

        // Le ruisseau : son cours est celui du monde, à ses méandres près. Il descend d'un bout à l'autre, du côté où il creuse le moins ; là où une
        // colline lui barre la route, il s'y est fait un vallon. x, y et l'altitude de l'eau. `nature` : le sol qu'il n'a pas creusé.
        public static Vector3[] Couler(Vector2[] cours, Func<float2, float> nature, float demi, uint graine)
        {
            if (cours == null || cours.Length < 2) return new Vector3[0]; var points = new List<float2>(); foreach (var v in cours) points.Add(v); var fil = Filer(points, demi); int n = fil.Count; float2 de = new float2(graine % 977, graine % 613);
            for (int i = 1; i + 1 < n; i++) { float2 s = math.normalizesafe(fil[i + 1] - fil[i - 1]); float l = i * PAS_DU_FIL; fil[i] += new float2(-s.y, s.x) * (2.6f * noise.snoise(new float2(l * 0.012f, de.x)) + 1.3f * noise.snoise(new float2(l * 0.034f, de.y))); }
            var terrain = new float[n]; for (int i = 0; i < n; i++) terrain[i] = nature(fil[i]) - 1.25f;
            float[] Descendre(bool versLaFin)
            {
                var e = new float[n]; float bas = 1e9f; for (int k = 0; k < n; k++) { int i = versLaFin ? k : n - 1 - k; bas = math.min(bas, terrain[i]); e[i] = bas; }
                // L'eau descend par longs biefs, sans marche : on lisse, sans jamais repasser au-dessus du terrain ni remonter.
                var lisse = new float[n]; for (int i = 0; i < n; i++) { float s = 0; int c = 0; for (int d = -9; d <= 9; d++) { int q = math.clamp(i + d, 0, n - 1); s += e[q]; c++; } lisse[i] = s / c; }
                bas = 1e9f; for (int k = 0; k < n; k++) { int i = versLaFin ? k : n - 1 - k; bas = math.min(bas, math.min(lisse[i], terrain[i])); lisse[i] = bas; } return lisse;
            }
            var a = Descendre(true); var b = Descendre(false); float ca = 0, cb = 0; for (int i = 0; i < n; i++) { ca += terrain[i] - a[i]; cb += terrain[i] - b[i]; } var niveau = ca <= cb ? a : b;
            var eau = new Vector3[n]; for (int i = 0; i < n; i++) eau[i] = new Vector3(fil[i].x, fil[i].y, niveau[i]); return eau;
        }

        // Le chemin par où les armées sont venues : du sud au nord, de l'autre côté du ruisseau, jamais droit.
        static float2[] Cheminer(ChampDeCombat champ, Vector3[] eau, uint graine)
        {
            var r = new Unity.Mathematics.Random(math.hash(new uint2(graine, 3)) | 1); float cote = eau.Length > 0 ? -math.sign(eau[eau.Length / 2].x) : r.NextBool() ? 1 : -1; var points = new List<float2>(); float demi = champ.Profondeur / 2;
            for (int k = 0; k < 5; k++) points.Add(new float2(cote * (70 + 45 * k % 90) + r.NextFloat(-38, 38), math.lerp(-demi, demi, k / 4f) + r.NextFloat(-40, 40))); return Filer(points).ToArray();
        }

        // Un hameau tient au bord du chemin, passé le bout du champ, là où c'est plat, au sec et sans bois. Nul s'il n'y a pas de place.
        const float HAMEAU = 74;
        static float3 Loger(Terre terre, in Nature nature, uint graine)
        {
            float demi = terre.champ.Profondeur / 2; int sens = (graine & 2) == 0 ? 1 : -1; float3 mieux = default; float note = 0.085f;
            foreach (int cote in new[] { sens, -sens })
                for (float loin = 250; loin < 640; loin += 65)
                {
                    float y = cote * (demi + loin); int k = 0; while (k + 1 < terre.chemin.Length && terre.chemin[k + 1].y < y) k++; float2 p = terre.chemin[k]; if (math.abs(p.x) > DEMI - 260 || terre.eau.Length > 0 && LoinDuFil(terre.eau, p) < HAMEAU + 40) continue;
                    bool bois = false; foreach (var b in terre.champ.Bois) bois |= math.distance(p, b.Centre) < b.Rayon + HAMEAU + 20; if (bois) continue;
                    float raide = 0, h = nature.Hauteur(p); for (int a = 0; a < 8; a++) { math.sincos(a * math.PI / 4, out float s, out float c); raide = math.max(raide, math.abs(nature.Hauteur(p + new float2(c, s) * 60) - h) / 60); } if (raide + loin * 0.00002f < note) { note = raide + loin * 0.00002f; mieux = new float3(p, HAMEAU); }
                }
            return mieux;
        }

        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Rangee : IJobParallelFor
        {
            public float3 hameau;
            [ReadOnly] public Nature nature; [ReadOnly] public NativeArray<float3> eau, bois; [ReadOnly] public NativeArray<float2> chemin; public float demiDeLEau; public uint graine;
            [NativeDisableParallelForRestriction] public NativeArray<float> hauteurs; [NativeDisableParallelForRestriction] public NativeArray<half4> masques; [NativeDisableParallelForRestriction] public NativeArray<Color32> cultures;

            // Un fil va du sud au nord : à la hauteur `y`, seuls comptent ses bouts qui passent à moins de `portee`, du premier au dernier.
            static int2 Bouts(NativeArray<float3> fil, float y, float portee) { int2 b = new int2(fil.Length, -1); for (int i = 0; i + 1 < fil.Length; i++) if (math.max(fil[i].y, fil[i + 1].y) >= y - portee && math.min(fil[i].y, fil[i + 1].y) <= y + portee) b = new int2(math.min(b.x, i), i); return b; }
            static int2 Bouts(NativeArray<float2> fil, float y, float portee) { int2 b = new int2(fil.Length, -1); for (int i = 0; i + 1 < fil.Length; i++) if (math.max(fil[i].y, fil[i + 1].y) >= y - portee && math.min(fil[i].y, fil[i + 1].y) <= y + portee) b = new int2(math.min(b.x, i), i); return b; }
            // La distance de ce point au fil, `portee` au plus, et l'altitude de l'eau au plus près.
            static float Pres(NativeArray<float3> fil, int2 bouts, float2 p, float portee, out float niveau)
            {
                float d = portee; niveau = 0; for (int i = bouts.x; i <= bouts.y; i++) { float3 a = fil[i], b = fil[i + 1]; if (math.max(a.x, b.x) < p.x - d || math.min(a.x, b.x) > p.x + d) continue; float l = AuBout(a.xy, b.xy, p, out float t); if (l < d) { d = l; niveau = math.lerp(a.z, b.z, t); } }
                return d;
            }
            // De même, et de quel côté du fil on se tient : 1 à sa gauche, -1 à sa droite.
            static float Pres(NativeArray<float2> fil, int2 bouts, float2 p, float portee, out float cote)
            {
                float d = portee; cote = 1; for (int i = bouts.x; i <= bouts.y; i++) { float2 a = fil[i], b = fil[i + 1]; if (math.max(a.x, b.x) < p.x - d || math.min(a.x, b.x) > p.x + d) continue; float l = AuBout(a, b, p, out _); if (l < d) { d = l; cote = (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x) < 0 ? -1 : 1; } }
                return d;
            }
            // Le plus bas des deux, sans arête là où ils se croisent.
            static float Rogner(float a, float b, float k) { float t = math.saturate(0.5f + 0.5f * (b - a) / k); return math.lerp(b, a, t) - k * t * (1 - t); }

            public void Execute(int j)
            {
                const float T = LARGEUR / COTE, VALLON = 170, BORD = 9; float ici = -DEMI + (j + 0.5f) * T; int2 parLEau = Bouts(eau, ici, VALLON), parLeChemin = Bouts(chemin, ici, BORD);
                for (int i = 0; i < COTE; i++)
                {
                    float2 p = new float2(-DEMI, -DEMI) + (new float2(i, j) + 0.5f) * T; float h = nature.Hauteur(p), passage = 0, axe = 6, labour = 0, laniere = 0; float4 c = default; // chaume, semis, sous-bois, sens des sillons

                    // ---------- Le ruisseau ----------
                    float rive = 1e9f, sec = 1, foule = 0;
                    if (eau.Length > 0)
                    {
                        rive = Pres(eau, parLEau, p, VALLON, out float niveau);
                        if (rive < VALLON)
                        {
                            float demi = demiDeLEau + 0.7f * noise.snoise(p * 0.05f) + 0.35f * noise.snoise(p * 0.17f), hors = rive - demi;
                            // Le vallon : une berge d'une coudée ou deux, puis un versant qui s'adoucit d'autant moins qu'il est haut.
                            float versant = niveau + 1.5f + 0.24f * math.max(0, hors - 3) + 0.0016f * math.max(0, hors - 3) * math.max(0, hors - 3) + 0.35f * noise.snoise(p * 0.06f + 21);
                            h = Rogner(h, versant, 2.4f); h = math.max(h, niveau + 0.55f - 0.2f * math.max(0, hors - 3));
                            float berge = niveau + 0.1f + 1.4f * math.smoothstep(-0.2f, 2.8f, hors), lit = niveau - 0.1f - (0.22f + 0.035f * demi) * math.smoothstep(0, -2.6f, hors) + 0.1f * noise.snoise(p * 0.5f);
                            h = hors < 0 ? lit : math.lerp(math.min(berge, math.max(h, niveau + 0.25f)), h, math.smoothstep(1.5f, 7, hors)); sec = math.smoothstep(0.5f, 3, hors);
                        }
                    }

                    // ---------- Les vieux labours : le champ de bataille est une terre au repos, que l'herbe a reprise ----------
                    float2 hors2 = math.abs(p) - nature.demi - 24; float dehors = math.cmax(hors2);
                    float couvert = Couvrir(bois, p);
                    if (dehors < 0 && couvert < 0.3f && rive > demiDeLEau + 12)
                    {
                        // Chaque quartier a le sens de ses lanières ; la charrue les a bombées, année après année.
                        float2 tordu = p + 26 * new float2(noise.snoise(p / 210 + 3), noise.snoise(p / 210 + 71)); int2 q = (int2)math.floor(tordu / new float2(330, 250) + new float2(0.37f, 0.61f)); uint hasard = math.hash(new int3(q, (int)(graine & 0xffff) + 5)); float V(int r) => (math.hash(new uint2(hasard, (uint)r)) >> 8) / 16777216f;
                        math.sincos(V(1) * 1.2f - 0.6f + (V(2) < 0.45f ? math.PI / 2 : 0), out float si, out float co); float2 dans2 = math.frac(tordu / new float2(330, 250) + new float2(0.37f, 0.61f)); float bord = math.cmin(math.min(dans2, 1 - dans2) * new float2(330, 250)), w = math.dot(p, new float2(-si, co)) + 1.1f * noise.snoise(p * 0.012f), rang = math.floor(w / LANIERE), sort = math.frac(math.sin(rang * 12.9898f + (hasard % 97) * 4.1f) * 43758.5f);
                        float raide = math.length(new float2(nature.Hauteur(p + new float2(12, 0)) - nature.Hauteur(p - new float2(12, 0)), nature.Hauteur(p + new float2(0, 12)) - nature.Hauteur(p - new float2(0, 12)))) / 24;
                        float force = V(3) < 0.7f ? math.smoothstep(2, 9, bord) * math.smoothstep(0.2f, 0.12f, raide) * (1 - couvert * 3) : 0; force = math.saturate(force) * math.smoothstep(demiDeLEau + 12, demiDeLEau + 30, rive);
                        if (force > 0)
                        {
                            float dos = 0.5f + 0.5f * math.cos((w / LANIERE - rang - 0.5f) * 2 * math.PI), usure = math.saturate(0.78f + 0.5f * noise.snoise(p * 0.008f + 9) + 0.3f * noise.snoise(p * 0.05f)) * math.smoothstep(0, 1.3f, math.min(w - rang * LANIERE, LANIERE - (w - rang * LANIERE))); h += force * (0.34f * dos - 0.17f);
                            // Une lanière sur quatre garde de la terre à nu, une autre sur quatre un reste de vieille paille ; l'herbe a repris le reste. Rien n'y est debout.
                            labour = force * (sort < 0.25f ? 0.4f * usure : 0.05f * (1 - dos)); if (sort >= 0.25f && sort < 0.5f) c.x = force * 0.2f * usure; float sens = math.atan2(si, co) / math.PI; c.w = sens - math.floor(sens);
                        }
                    }

                    // ---------- Les champs, au-delà du champ de bataille ----------
                    float auHameau = hameau.z > 0 ? math.distance(p, hameau.xy) - hameau.z : 1e6f;
                    if (dehors > 0 && couvert < 0.2f && rive > demiDeLEau + 14 && auHameau > 4)
                    {
                        const float PAS = 260; float2 q = p / PAS; int2 k0 = (int2)math.floor(q);
                        for (int y = -1; y <= 1; y++)
                            for (int x = -1; x <= 1; x++)
                            {
                                int2 k = k0 + new int2(x, y); uint hasard = math.hash(new int3(k, (int)(graine & 0xffff))); float U(int r) => (math.hash(new uint2(hasard, (uint)r)) >> 8) / 16777216f; if (U(0) > 0.74f) continue;
                                float2 milieu = ((float2)k + 0.5f + (new float2(U(1), U(2)) - 0.5f) * 0.24f) * PAS; float2 m = math.abs(milieu) - nature.demi - 130; if (math.cmax(m) < 0) continue;
                                math.sincos(U(3) * 1.1f - 0.55f + (U(4) < 0.4f ? math.PI / 2 : 0), out float si, out float co); float2 u = new float2(co, si), r2 = p - milieu, l = new float2(math.dot(r2, u), math.dot(r2, new float2(-u.y, u.x))), large = new float2(92 + 34 * U(5), 62 + 44 * U(6));
                                float bord = math.cmin(large - math.abs(l)) + 1.4f * noise.snoise(p * 0.05f); if (bord < 0) continue;
                                // Trop raide, on ne laboure pas.
                                float raide = math.length(new float2(nature.Hauteur(milieu + new float2(40, 0)) - nature.Hauteur(milieu - new float2(40, 0)), nature.Hauteur(milieu + new float2(0, 40)) - nature.Hauteur(milieu - new float2(0, 40)))) / 80; if (raide > 0.13f) continue;
                                float w = l.y + 0.7f * noise.snoise(p * 0.02f), rang = math.floor(w / LANIERE), dans = math.min(w - rang * LANIERE, LANIERE - (w - rang * LANIERE)), sort = math.frac(math.sin(rang * 12.9898f + (hasard % 97) * 4.1f) * 43758.5f), plein = math.smoothstep(0.35f, 1.4f, dans) * math.smoothstep(0, 2, bord);
                                // Une lanière sur quatre n'est pas de la sole de ses voisines, une sur dix est en herbe.
                                float genre = sort < 0.25f ? math.fmod(math.floor(U(7) * 3) + 1, 3) : math.floor(U(7) * 3), sens = math.atan2(u.y, u.x) / math.PI, force = plein * (0.62f + 0.3f * math.frac(sort * 7.3f)); if (sort > 0.9f) force = 0;
                                if (genre < 0.5f) labour = 0.8f * force; else if (genre < 1.5f) { labour = 0.36f * force; c.y = force; } else { labour = 0.16f * force; c.x = force; }
                                c.w = sens - math.floor(sens); if (force > 0) laniere = 1.05f + 0.9f * math.frac(sort * 3.7f);
                            }
                    }

                    // ---------- Le chemin ----------
                    float d = Pres(chemin, parLeChemin, p, BORD, out float cote); if (d < BORD) { if (d < math.abs(axe)) axe = cote * d; float e = d - 1.7f; passage = CHEMIN * math.smoothstep(5, 4, d) * sec; foule = math.smoothstep(0.9f, -0.5f, e) * sec; labour *= math.smoothstep(0, 2, e); c.xy *= math.smoothstep(0, 2, e); if (d < 6) laniere = 0; }
                    if (auHameau < 0) passage = math.max(passage, 0.34f * math.smoothstep(0, -22, auHameau + 9 * noise.snoise(p * 0.07f)) * math.saturate(0.75f + 0.6f * noise.snoise(p * 0.11f + 30)));

                    c.z = math.smoothstep(0.7f, 1, couvert) * (1 - foule); // les feuilles mortes restent sous les arbres : à l'orée, l'herbe va jusqu'aux troncs
                    int o = j * COTE + i; hauteurs[o] = h;
                    masques[o] = new half4(math.half(math.saturate(passage)), default, math.half(laniere > 0 && passage < 0.05f ? laniere : math.clamp(axe / 6, -1, 1)), math.half(math.saturate(labour)));
                    cultures[o] = new Color32((byte)(math.saturate(c.x) * 255), (byte)(math.saturate(c.y) * 255), (byte)(math.saturate(c.z) * 255), (byte)(math.frac(c.w) * 255));
                }
            }

            // Le sous-bois : les bois du monde, le bord mangé par l'herbe.
            static float Couvrir(NativeArray<float3> bois, float2 p)
            {
                float b = 0; for (int k = 0; k < bois.Length; k++) if (math.distance(p, bois[k].xy) < bois[k].z + 34) b = math.max(b, math.smoothstep(6, -9, HorsDuBois(bois[k], p))); return b;
            }
        }
    }
}
