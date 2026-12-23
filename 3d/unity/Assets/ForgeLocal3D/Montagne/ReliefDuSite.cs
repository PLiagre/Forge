using System;
using System.Collections.Generic;
using Forge.Pont;
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Le terrain d'une cité, au mètre près, tiré du site servi. Le monde donne le relief tous les cinq mètres ; ici on le
    // resserre et on lui rend ce qu'une maille si large perd : l'arête d'une terrasse, la berge, le bord d'un chemin, les
    // ressauts d'une falaise. Rien de ce qui s'ajoute ne déplace un lot ni ne change ce qui se bâtit.
    public static class ReliefDuSite
    {
        public const int COTE = 2048;           // points de hauteur et de masques sur le côté du site
        const float CHEMIN = 0.5f;              // ce qu'un chemin de campagne a de foulé ; `Fouler`, dans SolDeMontagne.hlsl, le reconnaît à cette valeur
        const float RETRAIT_DE_TERRASSE = 0.7f; // la terre s'arrête un peu avant le bord, sous le chemin dallé : de loin, sa maille est large et passerait devant le mur
        const float RECUL_DE_TERRASSE = 9f;     // le sol d'en bas se lit à cette distance du mur, au-delà du talus du relief servi

        public struct Sol
        {
            public float[] hauteurs; public half4[] masques; public Color32[] cultures;
            public Vector2 coin; public float largeur;
        }

        // Un sol qu'on travaille : un rectangle foulé, autour d'un chantier. `entaille` : il est taillé dans la pente, au niveau `niveau`,
        // comme le carreau d'une carrière. `sens` : sa largeur ; le fond est à sa gauche.
        public struct Aire { public float2 coin, sens; public float largeur, fond, passage, niveau; public bool entaille; }

        // Un bout de rue ou de rivière : ses deux points, leurs altitudes, sa demi-largeur, ce qu'on y foule et ce qu'on y pave.
        struct Bout { public float2 a, b; public float za, zb, demi, passage, pave, chemin, montee; }
        // Une cour : son repère, sa façade, sa maison, son fond, la trace qu'on y laisse, le potager.
        struct Cour { public float2 o, u, v; public float largeur, maison, fond, passage, potager; }
        // Le bout d'un pont : le milieu de son tablier à ce bout, vers où il s'éloigne de l'eau, le niveau et la demi-largeur du tablier.
        struct Culee { public float2 ou, sens; public float niveau, demi; }
        struct Cote { public float2 a, b; public int polygone; }
        struct Polygone { public int debut, nombre; public float niveau, x, y; public int genre; public float2 bas, haut; }

        const int TERRASSE = 0, PLACE = 1, CHAMP = 2;

        // `batis` : les lots qui portent une maison ; eux seuls ont une cour qu'on foule.
        public static Sol Faire(SiteLu s, IReadOnlyList<LotDuSite> batis, IReadOnlyList<Aire> aires = null)
        {
            int n = COTE; var sol = new Sol { hauteurs = new float[n * n], masques = new half4[n * n], cultures = new Color32[n * n], coin = s.Coin, largeur = s.Pas * (s.Cote - 1) };
            Retoucher(ref sol, s, batis, aires, new RectInt(0, 0, n, n)); return sol;
        }

        // Les points de la grille que touche ce rectangle du monde, bord compris.
        public static RectInt Zone(in Sol sol, Vector2 bas, Vector2 haut)
        {
            float t = COTE / sol.largeur; int x0 = Mathf.Clamp((int)((bas.x - sol.coin.x) * t), 0, COTE - 1), y0 = Mathf.Clamp((int)((bas.y - sol.coin.y) * t), 0, COTE - 1);
            int x1 = Mathf.Clamp((int)((haut.x - sol.coin.x) * t) + 1, x0 + 1, COTE), y1 = Mathf.Clamp((int)((haut.y - sol.coin.y) * t) + 1, y0 + 1, COTE); return new RectInt(x0, y0, x1 - x0, y1 - y0);
        }

        // Refait ces points-là : une maison s'est ajoutée, un chantier s'est ouvert.
        public static void Retoucher(ref Sol sol, SiteLu s, IReadOnlyList<LotDuSite> batis, IReadOnlyList<Aire> aires, RectInt zone)
        {
            float largeur = sol.largeur; int n = COTE;
            var servi = new NativeArray<float>(s.Hauteurs, Allocator.TempJob);
            var rues = new NativeList<Bout>(1024, Allocator.TempJob); var eau = new NativeList<Bout>(128, Allocator.TempJob); var cours = new NativeList<Cour>(1024, Allocator.TempJob);
            var cotes = new NativeList<Cote>(256, Allocator.TempJob); var polygones = new NativeList<Polygone>(64, Allocator.TempJob);
            foreach (var r in s.Rues)
            {
                bool chaussee = r.Sorte == "principale" || r.Sorte == "montee";
                for (int i = 0; i + 1 < r.Axe.Length; i++) rues.Add(new Bout { a = P(r.Axe[i]), b = P(r.Axe[i + 1]), za = r.Axe[i].z, zb = r.Axe[i + 1].z, demi = r.LargeurM / 2, passage = 0.95f, chemin = r.Sorte == "chemin" || r.Sorte == "sentier" ? 1 : 0, montee = r.Sorte == "montee" ? 1 : 0, pave = r.Sorte == "montee" ? 0.95f : chaussee ? 0.8f : 0 });
            }
            for (int i = 0; i + 1 < s.Eau.Length; i++) eau.Add(new Bout { a = P(s.Eau[i]), b = P(s.Eau[i + 1]), za = s.Eau[i].z, zb = s.Eau[i + 1].z, demi = s.LargeurDeLEau / 2 });
            foreach (var l in batis)
            {
                uint h = math.hash(new uint2((uint)l.Rang, 77)); bool jardin = l.Fond - l.Profondeur > 7 && h % 100 < 58;
                cours.Add(new Cour { o = P(l.A), u = P(l.Vers), v = P(l.VersLeFond), largeur = l.Largeur, maison = l.Profondeur, fond = l.Fond, passage = l.Usage == "etable" ? 0.62f : 0.3f + 0.2f * (h % 7) / 7f, potager = jardin ? 1 : 0 });
            }
            void Contour(Vector2[] c, int genre, float niveau, float2 sens)
            {
                var g = new Polygone { debut = cotes.Length, nombre = c.Length, genre = genre, niveau = niveau, x = sens.x, y = sens.y, bas = float.MaxValue, haut = float.MinValue };
                for (int i = 0; i < c.Length; i++) { cotes.Add(new Cote { a = P(c[i]), b = P(c[(i + 1) % c.Length]), polygone = polygones.Length }); g.bas = math.min(g.bas, P(c[i])); g.haut = math.max(g.haut, P(c[i])); }
                polygones.Add(g);
            }
            foreach (var t in s.Terrasses) Contour(t.Contour, TERRASSE, t.Niveau, default);
            Contour(s.Place, PLACE, 0, default);
            foreach (var c in s.Champs)
            {
                float2 d = math.normalize(P(c.Contour[1]) - P(c.Contour[0]));
                Contour(c.Contour, CHAMP, c.Culture == "labour" ? 0 : c.Culture == "semis" ? 1 : 2, d);
            }
            var culees = new NativeArray<Culee>(s.Ponts.Count * 2, Allocator.TempJob); for (int i = 0; i < culees.Length; i++) { var pont = s.Ponts[i / 2]; math.sincos(math.radians(pont.Cap), out float si, out float co); float2 d = new float2(co, -si) * (i % 2 == 0 ? 1 : -1); culees[i] = new Culee { ou = P(pont.Milieu) + d * (pont.Arches * Ouvrages.ARCHE / 2), sens = d, niveau = pont.Milieu.z - 0.03f, demi = 2.4f }; }
            var couvert = new NativeArray<byte>(s.Couvert.Length * s.Couvert.Length, Allocator.TempJob);
            for (int j = 0; j < s.Couvert.Length; j++) for (int i = 0; i < s.Couvert.Length; i++) couvert[j * s.Couvert.Length + i] = (byte)(s.Couvert[j][i] - '0');

            int points = zone.width * zone.height; var travaillees = new NativeArray<Aire>(aires?.Count ?? 0, Allocator.TempJob); for (int i = 0; i < travaillees.Length; i++) travaillees[i] = aires[i];
            var hauteurs = new NativeArray<float>(points, Allocator.TempJob); var masques = new NativeArray<half4>(points, Allocator.TempJob); var cultures = new NativeArray<Color32>(points, Allocator.TempJob);
            new Rangee
            {
                n = n, i0 = zone.x, j0 = zone.y, l = zone.width, aires = travaillees, coin = P(s.Coin), largeur = largeur, servi = servi, m = s.Cote, pas = s.Pas, rues = rues.AsArray(), eau = eau.AsArray(), culees = culees, cours = cours.AsArray(), cotes = cotes.AsArray(), polygones = polygones.AsArray(),
                couvert = couvert, q = s.Couvert.Length, pasDuCouvert = s.PasDuCouvert, hauteurs = hauteurs, masques = masques, cultures = cultures,
            }.Schedule(zone.height, 16).Complete();
            for (int j = 0; j < zone.height; j++)
            {
                int de = j * zone.width, vers = (zone.y + j) * n + zone.x;
                NativeArray<float>.Copy(hauteurs, de, sol.hauteurs, vers, zone.width); NativeArray<half4>.Copy(masques, de, sol.masques, vers, zone.width); NativeArray<Color32>.Copy(cultures, de, sol.cultures, vers, zone.width);
            }
            travaillees.Dispose(); servi.Dispose(); rues.Dispose(); eau.Dispose(); culees.Dispose(); cours.Dispose(); cotes.Dispose(); polygones.Dispose(); couvert.Dispose(); hauteurs.Dispose(); masques.Dispose(); cultures.Dispose();
        }

        static float2 P(Vector2 v) => new float2(v.x, v.y);
        static float2 P(Vector3 v) => new float2(v.x, v.y);

        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Rangee : IJobParallelFor
        {
            public int n, m, q, i0, j0, l; public float2 coin; [ReadOnly] public NativeArray<Aire> aires; public float largeur, pas, pasDuCouvert;
            [ReadOnly] public NativeArray<float> servi; [ReadOnly] public NativeArray<Bout> rues, eau; [ReadOnly] public NativeArray<Culee> culees; [ReadOnly] public NativeArray<Cour> cours; [ReadOnly] public NativeArray<Cote> cotes; [ReadOnly] public NativeArray<Polygone> polygones; [ReadOnly] public NativeArray<byte> couvert;
            [NativeDisableParallelForRestriction] public NativeArray<float> hauteurs; [NativeDisableParallelForRestriction] public NativeArray<half4> masques; [NativeDisableParallelForRestriction] public NativeArray<Color32> cultures;

            float Point(int i, int j) => servi[math.clamp(j, 0, m - 1) * m + math.clamp(i, 0, m - 1)];
            static float Courbe(float a, float b, float c, float d, float t) => b + 0.5f * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)));
            // Le relief servi, entre ses points : une courbe qui passe par chacun d'eux.
            float Servi(float2 p)
            {
                float2 g = (p - coin) / pas, f = math.frac(g); int2 i = (int2)math.floor(g); float4 r = default;
                for (int k = 0; k < 4; k++) r[k] = Courbe(Point(i.x - 1, i.y - 1 + k), Point(i.x, i.y - 1 + k), Point(i.x + 1, i.y - 1 + k), Point(i.x + 2, i.y - 1 + k), f.x);
                return Courbe(r.x, r.y, r.z, r.w, f.y);
            }

            static float Vers(in Bout s, float2 p, out float t) { float2 d = s.b - s.a; t = math.saturate(math.dot(p - s.a, d) / math.max(1e-6f, math.lengthsq(d))); return math.distance(p, s.a + d * t); }
            static bool Pres(in Bout s, float2 p, float r) => math.all(p > math.min(s.a, s.b) - r) && math.all(p < math.max(s.a, s.b) + r);

            float Bois(int x, int y) => couvert[math.clamp(y, 0, q - 1) * q + math.clamp(x, 0, q - 1)] / 9f;

            // La distance au contour, négative dedans, et la direction du dehors.
            float Bord(in Polygone g, float2 p, out float2 dehors)
            {
                bool dedans = false; float d = 1e9f; float2 ou = default;
                for (int i = g.debut; i < g.debut + g.nombre; i++)
                {
                    float2 a = cotes[i].a, b = cotes[i].b, e = b - a, c = a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e))); float k = math.distance(p, c);
                    if (k < d) { d = k; ou = c; }
                    if (a.y > p.y != b.y > p.y && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x) dedans = !dedans;
                }
                dehors = math.normalizesafe(p - ou) * (dedans ? -1 : 1);
                return dedans ? -d : d;
            }

            public void Execute(int rangee)
            {
                float t1 = largeur / n; int j = j0 + rangee;
                for (int i = i0; i < i0 + l; i++)
                {
                    float2 p = coin + (new float2(i, j) + 0.5f) * t1;
                    float h = Servi(p), passage = 0, pave = 0, axe = 6, labour = 0, laniere = 0; float4 c = default; // chaume, semis, sous-bois, sens des sillons

                    // ---------- Les falaises : des bancs de roche, leurs replats et leurs parois ----------
                    float2 pente = new float2(Servi(p + new float2(2, 0)) - Servi(p - new float2(2, 0)), Servi(p + new float2(0, 2)) - Servi(p - new float2(0, 2))) / 4;
                    float raide = math.smoothstep(0.55f, 1.25f, math.length(pente));
                    if (raide > 0)
                    {
                        float banc = 5.2f + 1.6f * noise.snoise(p * 0.017f), base_ = h + 1.8f * noise.snoise(p * 0.045f) + 0.12f * p.x, k = base_ / banc, f = math.frac(k);
                        float marche = (math.floor(k) + math.smoothstep(0.34f, 0.92f, f)) * banc - base_;
                        h += raide * (marche * 0.72f + 0.9f * noise.snoise(p * 0.16f) + 0.45f * noise.snoise(p * 0.41f));
                    }
                    else h += 0.06f * noise.snoise(p * 0.11f);

                    // ---------- La rivière ----------
                    float rive = 1e9f, niveau = 0;
                    for (int k = 0; k < eau.Length; k++) if (Pres(eau[k], p, 40)) { float d = Vers(eau[k], p, out float t); if (d < rive) { rive = d; niveau = math.lerp(eau[k].za, eau[k].zb, t); } }
                    float demi = 1e9f;
                    if (rive < 40)
                    {
                        demi = eau[0].demi + 1.1f * noise.snoise(p * 0.03f) + 0.5f * noise.snoise(p * 0.13f);
                        float lit = niveau - 0.15f - 1.3f * math.smoothstep(demi, demi - 4.5f, rive) + 0.12f * noise.snoise(p * 0.5f), berge = niveau + 0.1f + 1.5f * math.smoothstep(demi - 0.2f, demi + 2.6f, rive);
                        h = rive < demi ? lit : math.lerp(math.min(berge, math.max(h, niveau + 0.3f)), h, math.smoothstep(demi + 2, demi + 10, rive));
                    }
                    float sec = rive < 40 ? math.smoothstep(demi + 3.5f, demi + 6.5f, rive) : 1; // un chemin s'arrête à la berge : le pont le prolonge

                    // ---------- Terrasses, place, champs ----------
                    for (int k = 0; k < polygones.Length; k++)
                    {
                        var g = polygones[k]; float portee = g.genre == TERRASSE ? RECUL_DE_TERRASSE : 3; if (math.any(p < g.bas - portee) || math.any(p > g.haut + portee)) continue;
                        float d = Bord(g, p, out float2 dehors);
                        if (g.genre == TERRASSE)
                        {
                            bool mur = d < RECUL_DE_TERRASSE && Servi(p + dehors * (RECUL_DE_TERRASSE - d)) < g.niveau - 0.5f;
                            if (d < (mur ? -RETRAIT_DE_TERRASSE : 0.4f)) { h = g.niveau + 0.05f * noise.snoise(p * 0.2f); passage = math.max(passage, 0.1f * math.smoothstep(0.1f, 0.6f, noise.snoise(p * 0.06f))); if (mur) pave = math.max(pave, math.smoothstep(-2.3f, -1.7f, d)); }
                            // Le mur retient la terre là où le sol est plus bas qu'elle ; du côté de la montagne, le talus reste.
                            else if (mur) h = Servi(p + dehors * (RECUL_DE_TERRASSE - d));
                        }
                        else if (g.genre == PLACE) { float dans = math.smoothstep(0.6f, -0.8f, d); pave = math.max(pave, dans); passage = math.max(passage, 0.7f * dans); }
                        else if (d < 1)
                        {
                            // Un quartier de labour est fait de lanières ; un ressaut d'herbe les sépare.
                            float2 u = new float2(g.x, g.y), v = new float2(-u.y, u.x); float w = math.dot(p, v) + 0.7f * noise.snoise(p * 0.02f), large = 11.5f, rang = math.floor(w / large), dans = math.min(w - rang * large, large - (w - rang * large));
                            float plein = math.smoothstep(0.35f, 1.1f, dans) * math.smoothstep(0.4f, -1.2f, d), sort = math.frac(math.sin(rang * 12.9898f + k * 4.1f) * 43758.5f);
                            float genre = sort < 0.16f ? math.fmod(g.niveau + 1, 3) : g.niveau, sens = math.atan2(u.y, u.x) / math.PI; sens -= math.floor(sens);
                            float force = plein * (0.75f + 0.25f * math.frac(sort * 7.3f));
                            if (genre < 0.5f) labour = force; else if (genre < 1.5f) { labour = 0.42f * force; c.y = force; } else { labour = 0.16f * force; c.x = force; }
                            c.w = sens; if (force > 0) laniere = 1.05f + 0.9f * math.frac(sort * 3.7f);
                        }
                    }

                    // ---------- Les sols qu'on travaille ----------
                    for (int k = 0; k < aires.Length; k++)
                    {
                        var g = aires[k]; float2 r = p - g.coin, x = new float2(math.dot(r, g.sens), math.dot(r, new float2(-g.sens.y, g.sens.x))); float2 e = math.max(-x, x - new float2(g.largeur, g.fond)); float d = math.max(e.x, e.y); if (d > 6) continue;
                        d += 0.9f * noise.snoise(p * 0.19f) + 0.4f * noise.snoise(p * 0.53f); passage = math.max(passage, g.passage * (0.85f + 0.2f * noise.snoise(p * 0.27f)) * math.smoothstep(1.4f, -0.8f, d));
                        // Le front de taille : le sol tombe d'un coup au niveau du carreau, par bancs.
                        if (g.entaille) { float front = g.niveau + 0.12f * noise.snoise(p * 0.6f); h = h > front ? math.lerp(h, front, math.smoothstep(0.7f, -0.5f, d)) : math.lerp(h, front, math.smoothstep(4.5f, -0.5f, d)); }
                    }

                    // ---------- Les cours ----------
                    for (int k = 0; k < cours.Length; k++)
                    {
                        var g = cours[k]; float2 l = new float2(math.dot(p - g.o, g.u), math.dot(p - g.o, g.v));
                        if (l.x < -4 || l.x > g.largeur + 4 || l.y < -4 || l.y > g.fond + 2) continue;
                        float2 e = math.max(math.max(new float2(0, 0) - l, l - new float2(g.largeur, g.maison)), 0); float tour = math.length(e);
                        passage = math.max(passage, (0.42f + 0.18f * noise.snoise(p * 0.21f)) * math.smoothstep(3.2f, 0.4f, tour));
                        float bord = math.min(math.min(l.x, g.largeur - l.x), math.min(l.y - g.maison, g.fond - l.y));
                        if (bord <= 0) continue;
                        passage = math.max(passage, g.passage * math.smoothstep(0, 0.8f, bord) * math.smoothstep(12, 3, l.y - g.maison) * (0.8f + 0.3f * noise.snoise(p * 0.3f)));
                        if (g.potager > 0 && l.y > g.maison + 4)
                        {
                            float planche = math.smoothstep(0.3f, 0.7f, bord) * math.smoothstep(g.maison + 4, g.maison + 4.6f, l.y);
                            labour = math.max(labour, 0.8f * planche); if (planche > 0.2f) { float sens = math.atan2(g.v.y, g.v.x) / math.PI; c.w = sens - math.floor(sens); }
                        }
                    }

                    // ---------- Les rues ----------
                    float vers = 1e9f, z = h, poids = 0;
                    for (int k = 0; k < rues.Length; k++)
                    {
                        var r = rues[k]; if (!Pres(r, p, r.demi + 7)) continue;
                        float d = Vers(r, p, out float t), e = d - r.demi; axe = math.min(axe, d);
                        // Une rue est foulée d'un mur à l'autre ; un chemin, à moitié : le shader y creuse deux traces de roues.
                        float foule = r.chemin > 0 ? CHEMIN * math.smoothstep(0.9f, -0.5f, e) : r.passage * math.smoothstep(0.75f, -0.9f, e);
                        passage = math.max(passage, foule * sec); pave = math.max(pave, r.pave * math.smoothstep(0.1f, -1.0f, e) * sec);
                        // La plus proche donne son niveau ; une montée garde le sien d'un bord à l'autre, même là où une ruelle vient buter contre elle.
                        float rang = r.montee > 0 && e < 0 ? e - 5 : e; if (rang < vers) { vers = rang; z = math.lerp(r.za, r.zb, t); poids = math.smoothstep(1.9f, 0.3f, e) * sec; }
                    }
                    h = math.lerp(h, z, poids); labour *= math.smoothstep(-0.2f, 0.8f, vers);

                    // ---------- Les rampes d'un pont ----------
                    // Le tablier passe au-dessus des berges : la terre monte jusqu'à lui, doucement vers les chemins, raide vers l'eau.
                    for (int k = 0; k < culees.Length; k++)
                    {
                        var g = culees[k]; float2 r = p - g.ou; float loin = math.dot(r, g.sens), cote = math.max(0, math.abs(math.dot(r, new float2(-g.sens.y, g.sens.x))) - g.demi); if (loin > 17 || loin < -5 || cote > 12) continue;
                        h = math.lerp(h, math.max(h, g.niveau), math.smoothstep(16, 0.6f, math.length(new float2(loin > 0 ? loin : -5 * loin, 1.5f * cote))));
                    }

                    // ---------- Le sous-bois ----------
                    float2 b = (p - coin) / pasDuCouvert - 0.5f + 0.35f * new float2(noise.snoise(p * 0.05f), noise.snoise(p * 0.05f + 31)), bf = math.frac(b); int2 bi = (int2)math.floor(b);
                    float bois = 0; for (int k = 0; k < 4; k++) bois += Bois(bi.x + (k & 1), bi.y + (k >> 1)) * ((k & 1) == 1 ? bf.x : 1 - bf.x) * ((k >> 1) == 1 ? bf.y : 1 - bf.y);
                    c.z = math.smoothstep(0.22f, 0.62f, bois) * (1 - math.saturate(passage * 1.5f));

                    // Dans un champ, où personne ne passe, la distance à la rue ne sert à rien : au-delà de 1, ce nombre dit alors la lanière.
                    int o = rangee * l + i - i0; hauteurs[o] = h;
                    masques[o] = new half4(math.half(math.saturate(passage)), math.half(math.saturate(pave)), math.half(laniere > 0 && passage < 0.05f ? laniere : math.saturate(axe / 6)), math.half(math.saturate(labour)));
                    cultures[o] = new Color32((byte)(math.saturate(c.x) * 255), (byte)(math.saturate(c.y) * 255), (byte)(math.saturate(c.z) * 255), (byte)(math.frac(c.w) * 255));
                }
            }
        }
    }
}
