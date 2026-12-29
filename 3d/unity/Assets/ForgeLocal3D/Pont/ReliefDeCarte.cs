using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Threading.Tasks;
using UnityEngine;

namespace Forge.Pont {
    // Le vrai relief de la carte : une altitude tous les kilomètres, de l'Islande au Nil, dans la projection des points servis
    // (EPSG:3035, en mètres). `3d/local3d/carte/fabriquer.py` l'écrit dans `Resources/Forge/relief.bytes`, le lit de l'altitude
    // de Terrain Tiles et y creuse le lit des cours d'eau. C'est une image : le monde ne connaît que la classe de relief de chaque
    // cellule, et aucune de ses règles ne lit ces altitudes.
    // Une altitude se lit entre seize voisines (une surface lisse, sans arête d'une case à l'autre), et le dessin lit la même
    // (`Terre.hlsl`) : ce qu'on pose sur la carte repose donc sur le sol dessiné. La mer vaut 0, toute terre au moins 1 m.
    // Rien ici ne touche un objet d'Unity, sauf `Octets` : le décodage part hors du fil principal.
    public sealed class ReliefDeCarte {
        public const string RESSOURCE = "Forge/relief";
        // Une altitude se garde en 14es de mètre : 7 cm au plus près, 4 681 m au plus haut.
        public const float UNITES_PAR_METRE = 14f, METRES_PLEINS = ushort.MaxValue / UNITES_PAR_METRE;
        private const string MARQUE = "FRG1"; private const int ENTETE = 28;
        private readonly ushort[] cotes; private readonly double x0, y0;

        public int Largeur { get; }
        public int Hauteur { get; }
        // Le côté d'une case, en mètres, et le coin sud-ouest de la première.
        public double Pas { get; }
        public double X0 => x0;
        public double Y0 => y0;
        internal ushort[] Cotes => cotes;

        private ReliefDeCarte(int largeur, int hauteur, double x0, double y0, double pas, ushort[] cotes) {
            if (largeur < 1 || hauteur < 1 || !(pas > 0) || cotes == null || cotes.Length != largeur * hauteur) throw new ArgumentException("relief : une altitude par case, et un pas, attendus");
            Largeur = largeur; Hauteur = hauteur; this.x0 = x0; this.y0 = y0; Pas = pas; this.cotes = cotes;
        }

        // Une terre sans aucune hauteur, partout la même : celle d'une carte dont le relief n'est pas donné.
        public static readonly ReliefDeCarte PLAT = new ReliefDeCarte(1, 1, 0, 0, 1000, new ushort[1]);
        // Des altitudes données en mètres, du sud au nord puis de l'ouest à l'est, la première case au coin (x0, y0).
        public static ReliefDeCarte Des(int largeur, int hauteur, double x0, double y0, double pas, float[] metres) {
            var cotes = new ushort[metres.Length]; for (int k = 0; k < metres.Length; k++) cotes[k] = Cote(metres[k]);
            return new ReliefDeCarte(largeur, hauteur, x0, y0, pas, cotes);
        }
        private static ushort Cote(double metres) => (ushort)Math.Min(Math.Max(Math.Round(metres * UNITES_PAR_METRE), 0), ushort.MaxValue);

        // Les octets du fichier livré ; nuls s'il manque. Sur le fil principal.
        public static byte[] Octets() { var fichier = Resources.Load<TextAsset>(RESSOURCE); if (fichier == null) return null; byte[] octets = fichier.bytes; Resources.UnloadAsset(fichier); return octets; }

        // Le fichier : sa marque, la largeur, la hauteur, le coin et le pas (en mètres), l'échelle des racines ; puis, serrés, les octets
        // bas et les octets hauts de l'écart de chaque case à ce que ses trois voisines annoncent. Une altitude y est écrite par sa racine.
        public static ReliefDeCarte Lire(byte[] fichier) {
            if (fichier == null || fichier.Length <= ENTETE || Encoding.ASCII.GetString(fichier, 0, 4) != MARQUE) throw new ArgumentException("relief : la marque « " + MARQUE + " » attendue en tête du fichier");
            int largeur = BitConverter.ToInt32(fichier, 4), hauteur = BitConverter.ToInt32(fichier, 8), nombre = largeur * hauteur; float racine = BitConverter.ToSingle(fichier, 24);
            if (largeur < 1 || hauteur < 1 || !(racine > 0f)) throw new ArgumentException("relief : une grille de " + largeur + " × " + hauteur + ", racine " + racine);
            var ecarts = new byte[2 * nombre]; int lus = 0;
            using (var flux = new DeflateStream(new MemoryStream(fichier, ENTETE, fichier.Length - ENTETE, false), CompressionMode.Decompress))
                while (lus < ecarts.Length) { int k = flux.Read(ecarts, lus, ecarts.Length - lus); if (k <= 0) throw new ArgumentException("relief : " + lus + " octets sur " + ecarts.Length); lus += k; }
            // Une case vaut celle du sud, plus la somme des écarts de sa ligne depuis l'ouest.
            var cotes = new ushort[nombre]; var table = new ushort[(int)Math.Ceiling(Math.Sqrt(METRES_PLEINS) * racine) + 2]; var sud = new int[largeur];
            for (int q = 0; q < table.Length; q++) table[q] = Cote((double)q / racine * q / racine);
            for (int j = 0, k = 0; j < hauteur; j++)
                for (int i = 0, somme = 0; i < largeur; i++, k++) {
                    int code = ecarts[k] | ecarts[nombre + k] << 8; somme += (code >> 1) ^ -(code & 1); int q = sud[i] += somme;
                    if ((uint)q >= (uint)table.Length) throw new ArgumentException("relief : une altitude hors d'échelle, case " + i + ", " + j);
                    cotes[k] = table[q];
                }
            return new ReliefDeCarte(largeur, hauteur, BitConverter.ToInt32(fichier, 12), BitConverter.ToInt32(fichier, 16), BitConverter.ToInt32(fichier, 20), cotes);
        }

        // L'altitude en mètres sous un point servi (x vers l'est, y vers le nord, en mètres). Hors de la grille, celle du bord.
        public float Altitude(double x, double y) {
            double u = (x - x0) / Pas - 0.5, v = (y - y0) / Pas - 0.5; int i = (int)Math.Floor(u), j = (int)Math.Floor(v);
            Poids(u - i, out double a0, out double a1, out double a2, out double a3); Poids(v - j, out double b0, out double b1, out double b2, out double b3);
            double Ligne(int l) => a0 * Case(i - 1, l) + a1 * Case(i, l) + a2 * Case(i + 1, l) + a3 * Case(i + 2, l);
            return (float)((b0 * Ligne(j - 1) + b1 * Ligne(j) + b2 * Ligne(j + 1) + b3 * Ligne(j + 2)) / UNITES_PAR_METRE);
        }
        // La même altitude, et sa pente vers l'est et vers le nord, en mètres par mètre.
        public float Altitude(double x, double y, out float versLEst, out float versLeNord) {
            double u = (x - x0) / Pas - 0.5, v = (y - y0) / Pas - 0.5; int i = (int)Math.Floor(u), j = (int)Math.Floor(v); double s = u - i, t = v - j;
            Poids(s, out double a0, out double a1, out double a2, out double a3); Poids(t, out double b0, out double b1, out double b2, out double b3);
            Pentes(s, out double p0, out double p1, out double p2, out double p3); Pentes(t, out double q0, out double q1, out double q2, out double q3);
            double h = 0, est = 0, nord = 0;
            for (int l = 0; l < 4; l++) {
                double c0 = Case(i - 1, j - 1 + l), c1 = Case(i, j - 1 + l), c2 = Case(i + 1, j - 1 + l), c3 = Case(i + 2, j - 1 + l), b = l == 0 ? b0 : l == 1 ? b1 : l == 2 ? b2 : b3, q = l == 0 ? q0 : l == 1 ? q1 : l == 2 ? q2 : q3;
                double ligne = a0 * c0 + a1 * c1 + a2 * c2 + a3 * c3; h += b * ligne; nord += q * ligne; est += b * (p0 * c0 + p1 * c1 + p2 * c2 + p3 * c3);
            }
            versLEst = (float)(est / UNITES_PAR_METRE / Pas); versLeNord = (float)(nord / UNITES_PAR_METRE / Pas); return (float)(h / UNITES_PAR_METRE);
        }
        // L'altitude de la case la plus proche, en mètres.
        public float Pres(double x, double y) => Case((int)Math.Floor((x - x0) / Pas), (int)Math.Floor((y - y0) / Pas)) / UNITES_PAR_METRE;
        private int Case(int i, int j) => cotes[(j < 0 ? 0 : j >= Hauteur ? Hauteur - 1 : j) * Largeur + (i < 0 ? 0 : i >= Largeur ? Largeur - 1 : i)];
        // Les poids des quatre voisines d'un axe, à `t` de la deuxième : la surface passe entre elles sans jamais casser sa pente.
        private static void Poids(double t, out double a, out double b, out double c, out double d) {
            double s = 1 - t; a = s * s * s / 6; b = (4 - 6 * t * t + 3 * t * t * t) / 6; c = (4 - 6 * s * s + 3 * s * s * s) / 6; d = t * t * t / 6;
        }
        private static void Pentes(double t, out double a, out double b, out double c, out double d) {
            double s = 1 - t; a = -s * s / 2; b = (3 * t * t - 4 * t) / 2; c = (4 * s - 3 * s * s) / 2; d = t * t / 2;
        }

        // Le relief vu de plus en plus loin : à chaque niveau, des cases deux fois plus larges qui font la moyenne de celles qu'elles
        // couvrent, jusqu'à une seule. Le premier niveau est le relief lui-même.
        public List<(int largeur, int hauteur, ushort[] cotes)> Niveaux() {
            var niveaux = new List<(int, int, ushort[])> { (Largeur, Hauteur, cotes) }; int l = Largeur, h = Hauteur; ushort[] avant = cotes;
            while (l > 1 || h > 1) {
                int ll = Math.Max(1, l / 2), hh = Math.Max(1, h / 2), large = l; double sx = l / (double)ll, sy = h / (double)hh; ushort[] source = avant; var neuf = new ushort[ll * hh]; int haut = h;
                Parallel.For(0, hh, j => {
                    double y0 = j * sy, y1 = y0 + sy;
                    for (int i = 0; i < ll; i++) {
                        double x0 = i * sx, x1 = x0 + sx, somme = 0;
                        for (int b = (int)y0; b < y1 && b < haut; b++) {
                            double py = Math.Min(y1, b + 1) - Math.Max(y0, b); if (py < 1e-9) continue;
                            for (int a = (int)x0; a < x1 && a < large; a++) somme += py * (Math.Min(x1, a + 1) - Math.Max(x0, a)) * source[b * large + a];
                        }
                        neuf[j * ll + i] = (ushort)(somme / (sx * sy) + 0.5);
                    }
                });
                niveaux.Add((ll, hh, neuf)); avant = neuf; l = ll; h = hh;
            }
            return niveaux;
        }

        // L'ombre que le relief porte sur lui-même sous une lumière du nord-ouest, à la moitié de la définition du relief : 255 en pleine
        // lumière, 0 au plus noir. `pente` est la montée de la lumière, en mètres par mètre de terrain. L'ombre s'adoucit avec la distance
        // de ce qui la porte.
        public byte[] Ombres(List<(int largeur, int hauteur, ushort[] cotes)> niveaux, double pente, out int largeur, out int hauteur) {
            var (l, h, c) = niveaux[Math.Min(1, niveaux.Count - 1)]; largeur = l; hauteur = h; var ombres = new byte[l * h]; double pas = Pas * Largeur / l, nord = OmbresDeCarte.LUMIERE.z / -OmbresDeCarte.LUMIERE.x, oblique = Math.Sqrt(1 + nord * nord);
            Parallel.For(0, h, j => {
                for (int i = 0; i < l; i++) {
                    double ici = c[j * l + i] / UNITES_PAR_METRE, lumiere = 1;
                    // Vers la lumière, d'une colonne vers l'ouest à la fois, puis de deux au loin.
                    for (int k = 1, d = 1; k <= PAS_DE_L_OMBRE; k++, d += k > PAS_DE_L_OMBRE / 2 ? 2 : 1) {
                        double y = j + d * nord; int a = i - d, b = (int)Math.Floor(y); if (a < 0 || b < 0 || b + 1 >= h) break;
                        double distance = d * pas * oblique, rayon = ici + pente * distance, dessus = (c[b * l + a] + (y - b) * (c[(b + 1) * l + a] - c[b * l + a])) / UNITES_PAR_METRE - rayon;
                        lumiere = Math.Min(lumiere, 0.5 - dessus / (2 * PENOMBRE * distance)); if (lumiere <= 0) { lumiere = 0; break; }
                    }
                    ombres[j * l + i] = (byte)(255 * Math.Min(lumiere, 1) + 0.5);
                }
            });
            return ombres;
        }
        private const int PAS_DE_L_OMBRE = 16; private const double PENOMBRE = 0.06;
    }
}
