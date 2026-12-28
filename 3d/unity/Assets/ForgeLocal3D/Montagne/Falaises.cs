using System;
using System.Collections.Generic;
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Montagne
{
    // Les falaises, taillées dans la masse : promontoires et couloirs, vires d'herbe, bancs de calcaire inclinés, blocs que les joints
    // découpent. Le terrain n'est qu'une nappe, il ne surplombe jamais : là où il est raide, `ReliefDuSite` l'efface et dit quelle part
    // de roche s'y montre ; ici on taille cette roche. Elle plonge sous terre près d'une rue, d'un lot ou d'un mur. Toujours la même
    // pour un même terrain.
    public sealed class Falaises : MonoBehaviour
    {
        const float TUILE = 48;                                // le côté d'une tuile, en mètres
        static readonly float[] MAILLES = { 0.5f, 1.5f, 3 };   // la maille de chaque niveau de détail ; toutes divisent la tuile
        static readonly float[] SEUILS = { 0.55f, 0.16f, 0.005f };
        const float PART = 0.03f;                              // au-dessous, la roche reste enfouie : on ne la taille pas

        Material materiau; readonly List<Mesh> maillages = new List<Mesh>();
        public int Tuiles { get; private set; }
        public int Triangles { get; private set; }             // au plus fin
        public readonly List<float4> Vires = new List<float4>(); // les replats où un arbre ou une touffe peut tenir ; w, l'aplomb de la roche au-dessus du terrain

        // La roche, comme un nombre en tout point : de combien il est dehors.
        struct Masse
        {
            [ReadOnly] public NativeArray<float> hauteurs; [ReadOnly] public NativeArray<ReliefDuSite.Roc> roches; [ReadOnly] public NativeArray<float4> abords;
            public int n, m; public float2 coin; public float largeur, pas;

            public float net;           // ce qu'une maille garde du plus fin : une fente plus étroite qu'elle ferait des lames

            const float BANC = 3.6f, VIRE = 15.5f, BLOC = 3.6f; // l'épaisseur moyenne d'un banc ; d'une vire à l'autre ; le côté moyen d'un bloc

            // Ce qui ne change pas le long d'un aplomb.
            public struct Aplomb { public float2 p, q, bas; public float haut, part, garde, bord, ample, couloirs, banc, vire, saillie; }

            float3 Point(int k) { var r = roches[k]; return new float3(hauteurs[k] + r.Efface, r.Part, r.Libre); }
            // Le terrain d'avant l'effacement, la part de roche, la place libre.
            public float3 Lire(float2 p)
            {
                float2 g = math.clamp((p - coin) / largeur * n - 0.5f, 0, n - 1.001f), f = math.frac(g); int k = (int)g.y * n + (int)g.x;
                return math.lerp(math.lerp(Point(k), Point(k + 1), f.x), math.lerp(Point(k + n), Point(k + n + 1), f.x), f.y);
            }
            float2 VersLeBas(float2 p)
            {
                float2 g = math.clamp((p - coin) / pas, 0, m - 1.001f), f = math.frac(g); int k = (int)g.y * m + (int)g.x;
                return math.normalizesafe(math.lerp(math.lerp(abords[k].zw, abords[k + 1].zw, f.x), math.lerp(abords[k + m].zw, abords[k + m + 1].zw, f.x), f.y));
            }

            public Aplomb Dresser(float2 p)
            {
                float3 l = Lire(p); var c = new Aplomb { p = p, haut = l.x, part = l.y, garde = l.z }; if (c.part <= PART) return c;
                c.bas = VersLeBas(p); c.q = p + 2.4f * new float2(noise.snoise(p * 0.027f), noise.snoise(p * 0.027f + 19)); c.bord = 1.05f + 0.25f * noise.snoise(p * 0.31f);
                c.ample = noise.snoise(c.q * 0.019f); c.couloirs = math.smoothstep(-0.35f, 0.45f, noise.snoise(c.q * 0.012f + 7));
                c.banc = 0.15f * p.y - 0.07f * p.x + 1.7f * noise.snoise(p * 0.021f); c.vire = 5 * noise.snoise(c.q * 0.009f + 3);
                // Sur ce qui est plat, la roche perce par blocs : chacun a sa hauteur et penche à sa façon.
                float joint = Fendre(c.q * 0.6f, 977, out uint bloc, out float2 vers), sort = (bloc & 0xff) / 255f; math.sincos((bloc >> 8 & 0xff) * 0.0246f, out float si, out float co);
                c.saillie = net * math.smoothstep(-0.3f, 0.35f, noise.snoise(p * 0.028f + 41)) * math.smoothstep(0, 0.9f, joint) * math.max(0, 2.5f * sort - 1.15f + 0.45f * math.dot(vers, new float2(co, si))); return c;
            }

            static float Hasard(int k, uint sel) => (math.hash(new uint2((uint)k, sel)) & 0xffff) / 65535f;
            static float Joint(int k) => k + 0.36f * (Hasard(k, 3) * 2 - 1);
            // Les joints verticaux d'un banc : à quelle distance est le plus proche, quel bloc il découpe ici, et où l'on est dans ce bloc.
            static float Fendre(float2 q, int banc, out uint bloc, out float2 vers)
            {
                float2 g = q / BLOC + banc * new float2(0.37f, 0.71f); int2 i = (int2)math.floor(g); float d1 = 9, d2 = 9; bloc = 0; vers = 0;
                for (int y = -1; y <= 1; y++)
                    for (int x = -1; x <= 1; x++)
                    {
                        int2 c = i + new int2(x, y); uint h = math.hash(new int3(c, banc)); float2 o = g - c - new float2(h & 0xffff, h >> 16) / 65535f; float d = math.length(o);
                        if (d < d1) { d2 = d1; d1 = d; bloc = math.hash(new uint2(h, 5)); vers = o * BLOC; } else if (d < d2) d2 = d;
                    }
                return (d2 - d1) * BLOC / 2;
            }

            // De combien ce point est hors de la roche, en mètres environ ; négatif dedans. Elle avance ou recule à l'horizontale, du
            // côté où l'on descend : le dessus d'un contrefort reste plat, et un banc peut surplomber. `teinte` : le tirage de son bloc.
            public float Dehors(in Aplomb c, float y, out float teinte)
            {
                teinte = 0.5f; float force = math.smoothstep(0.2f, 0.75f, c.part), avance = 0, grain = 0;
                if (force > 0)
                {
                    float large = noise.snoise(new float3(c.q.x * 0.05f, y * 0.011f, c.q.y * 0.05f)), couloir = 1 - math.abs(large); couloir *= couloir; couloir *= couloir;
                    float s = y + c.banc; avance = 2.8f * c.ample + 1.4f * large - 3.6f * couloir * c.couloirs + 3.4f * (math.frac((s + c.vire) / VIRE) - 0.5f);
                    float t = s / BANC; int k = (int)math.floor(t); if (t < Joint(k)) k--; else if (t >= Joint(k + 1)) k++;
                    float pied = (t - Joint(k)) * BANC, tete = (Joint(k + 1) - t) * BANC;
                    avance += 1.15f * (Hasard(k, 1) * 2 - 1) + 0.8f * noise.snoise(c.q * 0.055f + k * 7.7f) - net * (0.8f * math.smoothstep(0.85f, 0.1f, pied) + 0.3f * math.smoothstep(0.55f, 0, tete));
                    // Chaque bloc a son avancée, et sa face son biais : c'est là qu'une arête accroche la lumière.
                    float joint = Fendre(c.q, k, out uint bloc, out float2 vers); float a = (bloc & 0x3ff) / 1023f, b = (bloc >> 10 & 0x3ff) / 1023f; teinte = (bloc >> 20 & 0x3ff) / 1023f; math.sincos(teinte * 40, out float si, out float co);
                    avance += net * (0.6f * (a * 2 - 1) - (b < 0.1f ? 1.2f : 0) + 0.42f * math.dot(vers, new float2(co, si)) + 0.22f * (pied - tete) * (math.frac(a * 7.3f) * 2 - 1) - 0.65f * math.smoothstep(0.5f, 0, joint));
                    float3 p = new float3(c.p.x, y, c.p.y); grain = force * math.smoothstep(0.9f, 3, c.garde) * (0.28f * noise.snoise(p * 0.29f) + 0.17f * net * noise.snoise(p * 0.73f));
                    // Elle ne lit jamais la hauteur de l'autre côté d'une rue ou d'un mur.
                    avance = math.clamp(avance * force, -math.min(0.9f * c.garde, ReliefDuSite.CREUX - 0.5f), 0.55f * c.garde);
                }
                float2 ou = c.p - c.bas * avance; float h = Lire(ou).x, raide = (Lire(ou - c.bas * 1.5f).x - Lire(ou + c.bas * 1.5f).x) / 3;
                float perce = -0.45f - c.saillie * force * math.smoothstep(1.3f, 0.5f, raide), pose = math.lerp(1.6f, math.lerp(0.12f, perce, math.smoothstep(0.2f, 1.5f, c.garde)), math.smoothstep(0.08f, 0.5f, c.part));
                // Sur ce qu'on garde, et tout contre, rien ne dépasse du sol.
                return math.max((y - h) / math.sqrt(1 + raide * raide) + pose - grain, math.min(c.bord - c.garde, y - c.haut + 0.1f));
            }
            public float Dehors(float3 p) => Dehors(Dresser(p.xz), p.y, out _);
        }

        // Taille une tuile : la surface où la roche cesse, un sommet par maille qu'elle traverse. Elle déborde d'une maille sur ses
        // voisines, qui peuvent être plus grosses qu'elle.
        [BurstCompile(FloatMode = FloatMode.Fast)]
        struct Tailler : IJob
        {
            public Masse masse; public float2 coin; public float maille; public bool fin;
            public NativeList<float3> points, normales; public NativeList<Color32> etats; public NativeList<int> triangles; public NativeList<float4> vires;

            public void Execute()
            {
                int cote = (int)math.round(TUILE / maille) + 3; var aplombs = new NativeArray<Masse.Aplomb>(cote * cote, Allocator.Temp); var bornes = new NativeArray<float2>(cote * cote, Allocator.Temp); float bas = float.MaxValue, haut = float.MinValue;
                for (int j = 0; j < cote; j++)
                    for (int i = 0; i < cote; i++)
                    {
                        var c = masse.Dresser(coin + (new float2(i, j) - 1) * maille); float h = masse.Lire(c.p).x; float2 b = h;
                        if (c.part > PART) for (int k = 0; k < 8; k++) { math.sincos(k * math.PI / 4, out float s, out float co); float q = masse.Lire(c.p + new float2(co, s) * 8.5f).x; b = new float2(math.min(b.x, q), math.max(b.y, q)); }
                        b += new float2(-4, 4.5f); aplombs[j * cote + i] = c; bornes[j * cote + i] = b; if (c.part > PART) { bas = math.min(bas, b.x); haut = math.max(haut, b.y); }
                    }
                if (bas > haut) return;
                bas = math.floor(bas / maille) * maille; int etage = math.min(420, (int)math.ceil((haut - bas) / maille) + 2), rang = cote * cote;
                var dehors = new NativeArray<float>(rang * etage, Allocator.Temp); var sommets = new NativeArray<int>(rang * etage, Allocator.Temp);
                for (int o = 0; o < rang; o++)
                {
                    var c = aplombs[o]; float2 b = bornes[o];
                    for (int k = 0; k < etage; k++) { float y = bas + k * maille; dehors[k * rang + o] = y > b.y ? 3 : y < b.x ? -3 : masse.Dehors(c, y, out _); }
                }
                var pas = new int3(1, rang, cote); // d'un point au suivant : en x, en y, en z
                for (int k = 0; k < etage; k++)
                    for (int j = 0; j < cote; j++)
                        for (int i = 0; i < cote; i++)
                        {
                            int o = k * rang + j * cote + i; sommets[o] = -1; if (i + 1 >= cote || j + 1 >= cote || k + 1 >= etage) continue;
                            int sol = j * cote + i; if (aplombs[sol].part <= PART && aplombs[sol + 1].part <= PART && aplombs[sol + cote].part <= PART && aplombs[sol + cote + 1].part <= PART) continue;
                            // Le milieu des points où la surface coupe les arêtes de la maille.
                            float3 somme = 0; int coupes = 0;
                            for (int a = 0; a < 3; a++)
                            {
                                int u = pas[(a + 1) % 3], v = pas[(a + 2) % 3]; float3 eu = 0, ev = 0, ea = 0; eu[(a + 1) % 3] = 1; ev[(a + 2) % 3] = 1; ea[a] = 1;
                                for (int q = 0; q < 4; q++)
                                {
                                    int d = o + (q & 1) * u + (q >> 1) * v; float d0 = dehors[d], d1 = dehors[d + pas[a]]; if (d0 < 0 == d1 < 0) continue;
                                    somme += (q & 1) * eu + (q >> 1) * ev + ea * (d0 / (d0 - d1)); coupes++;
                                }
                            }
                            if (coupes == 0) continue;
                            sommets[o] = points.Length; Poser(new float3(coin.x - maille, bas, coin.y - maille) + (new float3(i, k, j) + somme / coupes) * maille);
                        }
                // Autour de chaque arête que la surface coupe, les quatre mailles qui la touchent.
                for (int k = 1; k + 1 < etage; k++)
                    for (int j = 1; j + 1 < cote; j++)
                        for (int i = 1; i + 1 < cote; i++)
                        {
                            int o = k * rang + j * cote + i; bool dedans = dehors[o] < 0;
                            for (int a = 0; a < 3; a++)
                            {
                                if (dehors[o + pas[a]] < 0 == dedans) continue;
                                int u = pas[(a + 1) % 3], v = pas[(a + 2) % 3]; int s0 = sommets[o], s1 = sommets[o - u], s2 = sommets[o - u - v], s3 = sommets[o - v]; if (s0 < 0 || s1 < 0 || s2 < 0 || s3 < 0) continue;
                                if (!dedans) { int q = s1; s1 = s3; s3 = q; } // la face regarde dehors
                                // La plus courte diagonale : la surface se plie dans le bon sens.
                                if (math.distancesq(points[s0], points[s2]) < math.distancesq(points[s1], points[s3])) { Trois(s0, s1, s2); Trois(s0, s2, s3); } else { Trois(s0, s1, s3); Trois(s1, s2, s3); }
                            }
                        }
                Trier();
            }

            void Trois(int a, int b, int c) { triangles.Add(a); triangles.Add(b); triangles.Add(c); }

            // Un éclat que rien ne rattache flotterait en l'air. Au bord d'une tuile, un morceau peut tenir à la voisine : on le garde.
            void Trier()
            {
                var pere = new NativeArray<int>(points.Length, Allocator.Temp); var compte = new NativeArray<int>(points.Length, Allocator.Temp); for (int i = 0; i < pere.Length; i++) pere[i] = i;
                int Racine(NativeArray<int> p, int i) { while (p[i] != i) { p[i] = p[p[i]]; i = p[i]; } return i; }
                for (int i = 0; i < triangles.Length; i += 3) { int a = Racine(pere, triangles[i]); pere[Racine(pere, triangles[i + 1])] = a; pere[Racine(pere, triangles[i + 2])] = a; }
                for (int i = 0; i < pere.Length; i++) { float2 p = points[i].xz - coin; compte[Racine(pere, i)] += math.any(p < maille) || math.any(p > TUILE - maille) ? 1000 : 1; }
                int garde = 0; for (int i = 0; i < triangles.Length; i += 3) if (compte[Racine(pere, triangles[i])] > 220) { for (int k = 0; k < 3; k++) triangles[garde + k] = triangles[i + k]; garde += 3; }
                triangles.ResizeUninitialized(garde);
            }

            void Poser(float3 p)
            {
                float e = 0.28f + 0.3f * maille; float3 x = new float3(e, 0, 0), y = new float3(0, e, 0), z = new float3(0, 0, e); var c = masse.Dresser(p.xz);
                float3 g = new float3(masse.Dehors(p + x) - masse.Dehors(p - x), masse.Dehors(c, p.y + e, out _) - masse.Dehors(c, p.y - e, out _), masse.Dehors(p + z) - masse.Dehors(p - z)) / (2 * e);
                float d = masse.Dehors(c, p.y, out float teinte); p -= g * math.clamp(d / math.max(0.25f, math.lengthsq(g)), -0.35f * maille, 0.35f * maille); float3 n = math.normalizesafe(g, new float3(0, 1, 0));
                // L'ombre d'un creux, puis celle d'un surplomb.
                float creux = 0, abri = 0; for (int k = 0; k < 3; k++) { float l = k == 0 ? 0.8f : k == 1 ? 2.1f : 4.8f; creux += math.saturate(1 - masse.Dehors(p + n * l) / l) * (k == 0 ? 0.28f : 0.36f); if (masse.Dehors(c, p.y + l * 1.3f, out _) < 0) abri += 0.3f; }
                points.Add(p); normales.Add(n); float clair = math.saturate(1 - 0.8f * creux) * (1 - 0.35f * math.saturate(abri));
                etats.Add(new Color32((byte)(clair * 255), (byte)(math.saturate(c.part) * 255), (byte)(teinte * 255), 255));
                if (!fin || n.y < 0.86f || c.part < 0.5f || abri > 0 || (math.hash(math.asuint(p)) & 3) != 0) return;
                // Un replat : la roche porte encore à un pas de là, des quatre côtés ou presque.
                int tient = 0; for (int k = 0; k < 4; k++) { float2 q = p.xz + (k < 2 ? new float2(k * 2 - 1, 0) : new float2(0, k * 2 - 5)); var v = masse.Dresser(q); if (masse.Dehors(v, p.y + 0.5f, out _) > 0 && masse.Dehors(v, p.y - 0.8f, out _) < 0) tient++; }
                if (tient >= 3) vires.Add(new float4(p, p.y - masse.Lire(p.xz).x));
            }
        }

        public void Sculpter(ReglagesDeMontagne r, in ReliefDuSite.Sol sol)
        {
            materiau = new Material(r.shaderRoche) { name = "Falaise" }; r.sol.Remplir(materiau, "_SolCouches"); materiau.SetFloat("_Vire", 1);
            const int N = ReliefDuSite.COTE; float t = sol.largeur / N; int parCote = (int)math.ceil(sol.largeur / TUILE);
            var masse = new Masse { hauteurs = new NativeArray<float>(sol.hauteurs, Allocator.TempJob), roches = new NativeArray<ReliefDuSite.Roc>(sol.roches, Allocator.TempJob), abords = new NativeArray<float4>(sol.abords, Allocator.TempJob), n = N, m = (int)math.round(math.sqrt(sol.abords.Length)), coin = new float2(sol.coin.x, sol.coin.y), largeur = sol.largeur };
            masse.pas = sol.largeur / (masse.m - 1);
            var ici = new HashSet<int2>(); for (int j = 0; j < N; j += 2) for (int i = 0; i < N; i += 2) if (sol.roches[j * N + i].Part > PART) ici.Add((int2)math.floor((new float2(i, j) + 0.5f) * t / TUILE));
            var travaux = new List<(int2 tuile, int niveau, Tailler travail, JobHandle fini)>();
            foreach (var c in ici)
                for (int k = 0; k < MAILLES.Length; k++)
                {
                    if (math.any(c < 0) || math.any(c >= parCote)) continue;
                    masse.net = math.smoothstep(3, 0.9f, MAILLES[k]); var travail = new Tailler { masse = masse, coin = masse.coin + new float2(c) * TUILE, maille = MAILLES[k], fin = k == 0, points = new NativeList<float3>(4096, Allocator.TempJob), normales = new NativeList<float3>(4096, Allocator.TempJob), etats = new NativeList<Color32>(4096, Allocator.TempJob), triangles = new NativeList<int>(24576, Allocator.TempJob), vires = new NativeList<float4>(64, Allocator.TempJob) };
                    travaux.Add((c, k, travail, travail.Schedule()));
                }
            JobHandle.ScheduleBatchedJobs();
            foreach (var groupe in Grouper(travaux))
            {
                var mailles = new Mesh[MAILLES.Length]; bool plein = false;
                foreach (var (tuile, niveau, travail, fini) in groupe)
                {
                    fini.Complete(); var m = new Mesh { name = "Falaise " + tuile.x + "," + tuile.y + " " + niveau, indexFormat = travail.points.Length > 65000 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
                    if (travail.triangles.Length > 0) { m.SetVertices(travail.points.AsArray()); m.SetNormals(travail.normales.AsArray()); m.SetColors(travail.etats.AsArray()); m.SetIndices(travail.triangles.AsArray(), MeshTopology.Triangles, 0); m.UploadMeshData(true); plein = true; }
                    if (niveau == 0) { Triangles += travail.triangles.Length / 3; foreach (var v in travail.vires) Vires.Add(v); }
                    mailles[niveau] = m; maillages.Add(m); travail.points.Dispose(); travail.normales.Dispose(); travail.etats.Dispose(); travail.triangles.Dispose(); travail.vires.Dispose();
                }
                if (plein) Dresser(mailles);
            }
            masse.hauteurs.Dispose(); masse.roches.Dispose(); masse.abords.Dispose();
        }

        static IEnumerable<List<(int2 tuile, int niveau, Tailler travail, JobHandle fini)>> Grouper(List<(int2, int, Tailler, JobHandle)> travaux)
        {
            for (int i = 0; i < travaux.Count; i += MAILLES.Length) yield return travaux.GetRange(i, MAILLES.Length);
        }

        // Toutes les tuiles ont la même origine : le shader y lit la même image de roche, qui passe de l'une à l'autre sans couture.
        void Dresser(Mesh[] mailles)
        {
            var go = new GameObject(mailles[0].name); go.transform.SetParent(transform, false); var lods = new LOD[mailles.Length];
            for (int k = 0; k < lods.Length; k++)
            {
                var enfant = new GameObject("Niveau " + k); enfant.transform.SetParent(go.transform, false); enfant.AddComponent<MeshFilter>().sharedMesh = mailles[k];
                var m = enfant.AddComponent<MeshRenderer>(); m.sharedMaterial = materiau; m.lightProbeUsage = LightProbeUsage.Off; lods[k] = new LOD(SEUILS[k], new Renderer[] { m }) { fadeTransitionWidth = 0.1f };
            }
            var g = go.AddComponent<LODGroup>(); g.fadeMode = LODFadeMode.CrossFade; g.SetLODs(lods); g.RecalculateBounds(); Tuiles++;
        }

        void OnDestroy() { foreach (var m in maillages) Oter(m); Oter(materiau); }
        static void Oter(UnityEngine.Object o) { if (o == null) return; if (Application.isPlaying) Destroy(o); else DestroyImmediate(o); }
    }
}
