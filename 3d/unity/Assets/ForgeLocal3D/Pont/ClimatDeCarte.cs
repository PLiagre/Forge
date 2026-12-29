using System;
using System.Collections.Generic;
using System.Threading.Tasks;

namespace Forge.Pont {
    // Le climat servi de chaque cellule, étendu à toute la carte : la température de chacun des jours servis de l'année, ramenée au niveau
    // de la mer par l'altitude des lieux qui la mesurent, sa moyenne, et la pluie d'une année. Une cellule passe dans la voisine sans
    // marche. Le dessin en tire la température d'un point à sa propre hauteur : la neige tient sur une crête et pas dans sa vallée.
    public sealed class ClimatDeCarte {
        // La température baisse de tant par mètre que l'on monte.
        public const double DEGRES_PAR_METRE = 0.0065;
        public const int TEXELS_PAR_CLIMAT = 8; private const int FLOU = 4, PASSES = 3;
        private const float LOIN_DE_TOUT = 1e-4f;
        // Une couche par jour servi, puis la moyenne de l'année, puis la pluie, en mètres, puis le plus chaud de ces jours ; du sud au nord, de l'ouest à l'est.
        public float[][] Couches { get; }
        public IReadOnlyList<int> Jours { get; }
        public int Largeur { get; }
        public int Hauteur { get; }
        public int Moyenne => Jours.Count;
        public int Pluie => Jours.Count + 1;
        public int Ete => Jours.Count + 2;
        private readonly double x0, z0, pas;

        private ClimatDeCarte(float[][] couches, IReadOnlyList<int> jours, int largeur, int hauteur, double x0, double z0, double pas) { Couches = couches; Jours = jours; Largeur = largeur; Hauteur = hauteur; this.x0 = x0; this.z0 = z0; this.pas = pas; }

        public static ClimatDeCarte Etendre(TerrainDeCarte terrain, CarteLue carte, PaysageLu paysage) {
            int l = terrain.Largeur / TEXELS_PAR_CLIMAT, h = terrain.Hauteur / TEXELS_PAR_CLIMAT, jours = paysage.Jours.Count, couches = jours + 3;
            var parRang = new float[carte.Cellules.Count][];
            for (int r = 0; r < parRang.Length; r++) {
                CelluleDuPaysage cellule = paysage.De(carte.Cellules[r].CellId) ?? throw new ArgumentException("cellule " + carte.Cellules[r].CellId + " : aucun paysage servi");
                double altitude = 0; foreach (LieuDuPaysage lieu in cellule.Lieux) altitude += terrain.Relief.Altitude(lieu.Place.X, lieu.Place.Y) / cellule.Lieux.Count;
                var valeurs = parRang[r] = new float[couches]; double alaMer = DEGRES_PAR_METRE * altitude;
                valeurs[jours + 2] = float.MinValue; for (int k = 0; k < jours; k++) { valeurs[k] = (float)(cellule.TemperaturesC[k] + alaMer); valeurs[jours + 2] = Math.Max(valeurs[jours + 2], valeurs[k]); }
                valeurs[jours] = (float)(cellule.TemperatureMoyenneC + alaMer); valeurs[jours + 1] = (float)(cellule.PluieMm / 1000.0);
            }
            // Le poids d'un texel : sa part de terre ; et ce que ses terres disent.
            var poids = new float[l * h]; var sommes = new float[couches][]; for (int c = 0; c < couches; c++) sommes[c] = new float[l * h];
            ushort[] lieux = terrain.TexelsDesLieux, cellules = terrain.CellulesDesNumeros;
            Parallel.For(0, h, j => {
                for (int i = 0; i < l; i++) for (int dj = 1; dj < TEXELS_PAR_CLIMAT; dj += 2) for (int di = 1; di < TEXELS_PAR_CLIMAT; di += 2) {
                    int rang = cellules[lieux[(j * TEXELS_PAR_CLIMAT + dj) * terrain.Largeur + i * TEXELS_PAR_CLIMAT + di]] - 1; if (rang < 0) continue;
                    int k = j * l + i; poids[k] += 1f; for (int c = 0; c < couches; c++) sommes[c][k] += parRang[rang][c];
                }
            });
            Etaler(poids, l, h); Parallel.For(0, couches, c => Etaler(sommes[c], l, h));
            // Loin de toute terre, la moyenne de la carte : rien ne s'y lit.
            var partout = new float[couches]; double total = 0; for (int k = 0; k < poids.Length; k++) total += poids[k];
            for (int c = 0; c < couches; c++) { double somme = 0; for (int k = 0; k < poids.Length; k++) somme += sommes[c][k]; partout[c] = (float)(somme / Math.Max(total, 1e-6)); }
            Parallel.For(0, couches, c => { for (int k = 0; k < poids.Length; k++) sommes[c][k] = poids[k] > LOIN_DE_TOUT ? sommes[c][k] / poids[k] : partout[c]; });
            return new ClimatDeCarte(sommes, paysage.Jours, l, h, terrain.Coin.x, terrain.Coin.y, terrain.Pas * TEXELS_PAR_CLIMAT);
        }
        private static void Etaler(float[] grille, int l, int h) { for (int p = 0; p < PASSES; p++) { Glisser(grille, l, h, 1, l); Glisser(grille, h, l, l, 1); } }
        private static void Glisser(float[] grille, int longueur, int lignes, int pasDeCase, int pasDeLigne) {
            var ligne = new float[longueur];
            for (int j = 0; j < lignes; j++) {
                int debut = j * pasDeLigne; double somme = 0; for (int i = -FLOU; i < FLOU; i++) somme += grille[debut + Math.Min(Math.Max(i, 0), longueur - 1) * pasDeCase];
                for (int i = 0; i < longueur; i++) { somme += grille[debut + Math.Min(i + FLOU, longueur - 1) * pasDeCase]; ligne[i] = (float)(somme / (2 * FLOU + 1)); somme -= grille[debut + Math.Max(i - FLOU, 0) * pasDeCase]; }
                for (int i = 0; i < longueur; i++) grille[debut + i * pasDeCase] = ligne[i];
            }
        }
        // Une couche sous un point en km locaux, entre quatre texels.
        public float En(int couche, double x, double z) {
            double u = Math.Min(Math.Max((x - x0) / pas - 0.5, 0), Largeur - 1), v = Math.Min(Math.Max((z - z0) / pas - 0.5, 0), Hauteur - 1); int i = (int)u, j = (int)v, i1 = Math.Min(i + 1, Largeur - 1), j1 = Math.Min(j + 1, Hauteur - 1);
            float s = (float)(u - i), t = (float)(v - j); float[] g = Couches[couche];
            return (g[j * Largeur + i] * (1 - s) + g[j * Largeur + i1] * s) * (1 - t) + (g[j1 * Largeur + i] * (1 - s) + g[j1 * Largeur + i1] * s) * t;
        }
        // Entre quels jours servis tombe un jour de l'année, et à quelle part du chemin de l'un à l'autre ; décembre donne la main à janvier.
        public static (int avant, int apres, float part) Entre(IReadOnlyList<int> jours, double jour) {
            const int AN = 365; int n = jours.Count; if (n == 1) return (0, 0, 0f);
            for (int k = 0; k < n; k++) {
                int de = jours[k], a = k + 1 < n ? jours[k + 1] : jours[0] + AN; double j = jour < de && k == n - 1 ? jour + AN : jour;
                if (j >= de && j < a) return (k, (k + 1) % n, (float)((j - de) / (a - de)));
            }
            return (n - 1, 0, (float)((jour + AN - jours[n - 1]) / (jours[0] + AN - jours[n - 1])));
        }
        // La température d'un point, à son altitude, ce jour de l'année.
        public double Temperature(double jour, double x, double z, double altitude) { var (a, b, part) = Entre(Jours, jour); return En(a, x, z) * (1 - part) + En(b, x, z) * part - DEGRES_PAR_METRE * altitude; }
    }
}
