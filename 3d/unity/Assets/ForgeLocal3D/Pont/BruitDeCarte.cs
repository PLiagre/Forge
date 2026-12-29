using System;
using System.Threading.Tasks;

namespace Forge.Pont {
    // Le hasard du sol de la carte : quatre bruits sans rapport entre eux, qui se répètent sans couture tous les `COTE` texels, et dont
    // chaque valeur de 0 à 1 est aussi fréquente qu'une autre. Toujours les mêmes : la même terre se dessine pareil à chaque partie.
    // Le dessin (`Terre.hlsl`) et le partage de la terre d'un lieu (`CouvertDeCarte`) les lisent de la même façon, entre quatre texels.
    public static class BruitDeCarte {
        public const int COTE = 512, CANAUX = 4;
        private const int ONDES = 4, OCTAVES = 6; private const uint GRAINE = 1400;
        private static byte[] octets; private static readonly object verrou = new object();

        // Un octet par canal et par texel. Faits une fois, sur n'importe quel fil.
        public static byte[] Octets { get { lock (verrou) return octets ??= Faire(); } }

        private static byte[] Faire() {
            var tous = new byte[COTE * COTE * CANAUX];
            Parallel.For(0, CANAUX, c => {
                var brut = new float[COTE * COTE]; float bas = float.MaxValue, haut = float.MinValue;
                for (int j = 0; j < COTE; j++) for (int i = 0; i < COTE; i++) {
                    double somme = 0, force = 1;
                    for (int o = 0; o < OCTAVES; o++, force *= 0.5) { int ondes = ONDES << o; somme += force * Onde(i * (double)ondes / COTE, j * (double)ondes / COTE, ondes, GRAINE + (uint)(c * 31 + o)); }
                    float v = (float)somme; brut[j * COTE + i] = v; bas = Math.Min(bas, v); haut = Math.Max(haut, v);
                }
                // Chaque valeur prend son rang parmi toutes : autant de texels sous 0,3 que 30 %.
                const int CASES = 4096; var compte = new int[CASES + 1]; var rangs = new int[brut.Length];
                for (int k = 0; k < brut.Length; k++) { rangs[k] = Math.Min(CASES - 1, (int)((brut[k] - bas) / (haut - bas) * CASES)); compte[rangs[k] + 1]++; }
                for (int r = 0; r < CASES; r++) compte[r + 1] += compte[r];
                for (int k = 0; k < brut.Length; k++) tous[k * CANAUX + c] = (byte)Math.Min(255, 256L * (compte[rangs[k]] + compte[rangs[k] + 1]) / 2 / brut.Length);
            });
            return tous;
        }
        // Une onde lisse de pentes tirées au sort, une par nœud d'une grille de `tour` nœuds qui se referme sur elle-même.
        private static double Onde(double x, double y, int tour, uint graine) {
            int i = (int)Math.Floor(x), j = (int)Math.Floor(y); double u = x - i, v = y - j;
            double Noeud(int di, int dj) {
                uint h = Hasard((uint)((i + di) % tour), (uint)((j + dj) % tour), graine); double angle = h / (double)uint.MaxValue * 2 * Math.PI;
                return Math.Cos(angle) * (u - di) + Math.Sin(angle) * (v - dj);
            }
            double a = u * u * u * (u * (u * 6 - 15) + 10), b = v * v * v * (v * (v * 6 - 15) + 10);
            double sud = Noeud(0, 0) * (1 - a) + Noeud(1, 0) * a, nord = Noeud(0, 1) * (1 - a) + Noeud(1, 1) * a; return sud * (1 - b) + nord * b;
        }
        private static uint Hasard(uint a, uint b, uint c) {
            uint h = a * 0x9E3779B1u ^ b * 0x85EBCA77u ^ c * 0xC2B2AE3Du; h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12; h *= 0x297A2D39u; return h ^ h >> 15;
        }

        // La valeur de 0 à 1 d'un canal en un point, le côté de la planche valant `tour` : ce que lit le dessin de près.
        public static float En(byte[] planche, int canal, double x, double y, double tour) {
            double u = x / tour, v = y / tour; u = (u - Math.Floor(u)) * COTE - 0.5; v = (v - Math.Floor(v)) * COTE - 0.5;
            int i = (int)Math.Floor(u), j = (int)Math.Floor(v); float s = (float)(u - i), t = (float)(v - j); int i1 = (i + 1) & (COTE - 1), j1 = (j + 1) & (COTE - 1); i &= COTE - 1; j &= COTE - 1;
            float sud = planche[(j * COTE + i) * CANAUX + canal] * (1 - s) + planche[(j * COTE + i1) * CANAUX + canal] * s, nord = planche[(j1 * COTE + i) * CANAUX + canal] * (1 - s) + planche[(j1 * COTE + i1) * CANAUX + canal] * s;
            return (sud * (1 - t) + nord * t) / 255f;
        }
    }
}
