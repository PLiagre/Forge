using System.Collections.Generic;
using System.Linq;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Les traces que laissent les pieds hors des rues : de la porte d'un jardin, d'un puits ou d'une cour à la rue la plus proche, par
    // où l'on marche le mieux. Deux voisins prennent le même chemin, et plus on y passe, plus la terre y est nue.
    public sealed class Sentiers
    {
        // Un point d'une trace, et ce que les pieds y ont usé d'herbe, de 0 à 1.
        public struct Pas { public float2 ou; public float use; }

        public readonly List<Pas[]> Traces = new List<Pas[]>();

        const int DROIT = 5, BIAIS = 7, SEAUX = 64, LOIN = 1100; // la peine d'un pas droit et d'un pas de biais ; au-delà de la dernière, personne ne vient
        static readonly int2[] VOISINS = { new int2(1, 0), new int2(-1, 0), new int2(0, 1), new int2(0, -1), new int2(1, 1), new int2(-1, 1), new int2(1, -1), new int2(-1, -1) };

        // `portes` : d'où l'on part, et à quelle distance au plus chercher un sol où marcher.
        public Sentiers(SolLibre sol, IEnumerable<(float2 ou, float autour)> portes)
        {
            int2 cote = sol.Cote; int n = cote.x * cote.y; var loin = new int[n]; var vers = new int[n]; var peine = new byte[n]; for (int k = 0; k < n; k++) loin[k] = int.MaxValue;
            // Ce que coûte une case : l'herbe, plus ou moins selon un tirage lent qui fait serpenter la trace ; le double contre une clôture ou sur une pente.
            int Peine(int k)
            {
                if (peine[k] == 0) { float2 p = sol.Coin + new int2(k % cote.x, k / cote.x); int v = (int)math.round(9 + 4 * noise.snoise(p * 0.07f)); peine[k] = (byte)(sol.Case(k) == SolLibre.BORD ? v * 2 : v); }
                return peine[k];
            }
            // Les distances partent de toutes les rues à la fois : chaque case sait alors par où l'on y va.
            var seaux = new List<int>[SEAUX]; for (int q = 0; q < SEAUX; q++) seaux[q] = new List<int>(); int reste = 0;
            for (int k = 0; k < n; k++) if (sol.Case(k) == SolLibre.RUE) { loin[k] = 0; vers[k] = k; seaux[0].Add(k); reste++; }
            for (int d = 0; reste > 0 && d < LOIN; d++)
            {
                var seau = seaux[d % SEAUX];
                for (int q = 0; q < seau.Count; q++)
                {
                    int k = seau[q]; reste--; if (loin[k] != d) continue; int x = k % cote.x, y = k / cote.x, ici = d == 0 ? 6 : Peine(k);
                    for (int v = 0; v < 8; v++)
                    {
                        int i = x + VOISINS[v].x, j = y + VOISINS[v].y; if (i < 0 || j < 0 || i >= cote.x || j >= cote.y) continue; int l = j * cote.x + i; if (sol.Case(l) >= SolLibre.PLEIN) continue;
                        int neuf = d + math.max(1, (ici + Peine(l)) * (v < 4 ? DROIT : BIAIS) / 10); if (neuf >= loin[l]) continue; loin[l] = neuf; vers[l] = k; seaux[neuf % SEAUX].Add(l); reste++;
                    }
                }
                seau.Clear();
            }

            // Chaque porte suit la pente des distances. Les plus lointaines d'abord : les autres rejoignent leur trace.
            var departs = new List<(int k, float2 ou)>();
            foreach (var (ou, autour) in portes)
            {
                int2 c = (int2)math.floor(ou) - sol.Coin; int r = (int)math.ceil(autour), mieux = -1; float moins = float.MaxValue;
                for (int j = math.max(0, c.y - r); j <= math.min(cote.y - 1, c.y + r); j++) for (int i = math.max(0, c.x - r); i <= math.min(cote.x - 1, c.x + r); i++)
                    {
                        int k = j * cote.x + i; float ecart = math.distance(new float2(i, j), c); if (loin[k] == int.MaxValue || loin[k] == 0 || ecart > autour) continue; float vaut = ecart * 20 + loin[k]; if (vaut < moins) { moins = vaut; mieux = k; }
                    }
                if (mieux >= 0) departs.Add((mieux, ou));
            }
            var fois = new int[n]; foreach (var (k0, _) in departs) for (int k = k0; loin[k] > 0; k = vers[k]) fois[k]++;
            var faites = new HashSet<int>(); float2 Milieu(int k) => sol.Coin + new int2(k % cote.x, k / cote.x) + new float2(0.5f);
            foreach (var (k0, ou) in departs.OrderByDescending(p => loin[p.k]).ThenBy(p => p.k))
            {
                var points = new List<float3> { new float3(ou, 1) }; int k = k0; while (loin[k] > 0 && faites.Add(k)) { points.Add(new float3(Milieu(k), fois[k])); k = vers[k]; } points.Add(new float3(Milieu(k), math.max(1, fois[k]))); if (points.Count < 3) continue;
                // La grille donne des coudes ; des pieds arrondissent.
                for (int tour = 0; tour < 7; tour++) { float3 avant = points[0]; for (int i = 1; i + 1 < points.Count; i++) { float3 la = points[i]; points[i] = (avant + 2 * la + points[i + 1]) / 4; avant = la; } }
                Traces.Add(points.Where((_, i) => i % 2 == 0 || i == points.Count - 1).Select(p => new Pas { ou = p.xy, use = math.min(0.9f, 0.52f + 0.09f * (p.z - 1)) }).ToArray());
            }
        }
    }
}
