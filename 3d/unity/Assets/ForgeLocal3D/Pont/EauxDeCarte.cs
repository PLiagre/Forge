using System;
using System.Collections.Generic;
using System.Threading.Tasks;

namespace Forge.Pont {
    // Les eaux de la terre, rangées sur la grille des lieux pour que le sol les peigne lui-même : aucun ruban ne flotte au-dessus d'une
    // vallée ni ne se perd sous elle. Un cours d'eau est une suite de points avec une largeur à chacun ; chaque texel dit le
    // point d'amont du morceau de cours le plus proche de son centre, et le dessin mesure sa distance exacte à ce morceau et à ses
    // deux voisins. Un lac se dit par la distance de chaque texel à sa rive, positive dedans. Un dernier octet dit combien le texel
    // est près d'une eau douce : les champs et les prés la suivent. Rien ici ne touche un objet d'Unity.
    public sealed class EauxDeCarte {
        // Au-delà, un texel ne connaît aucun cours ; la rive d'un lac se mesure à `PORTEE_DE_LA_RIVE_KM` de part et d'autre.
        public const double PORTEE_KM = 12, PORTEE_DE_LA_RIVE_KM = 3;
        private const int BANDE = 64;
        // Un point : x et z en km locaux, sa demi-largeur en km, et 1 si un morceau de cours en part, 0 au bout d'un cours.
        public struct Point { public float X, Z, Demi, Suit; }

        // Par texel : le numéro du point d'amont du morceau le plus proche, plus un ; 0 au loin.
        public ushort[] Proches { get; }
        // Deux octets par texel : la rive du plus proche lac (128 sur elle, 255 dedans à la portée, 0 dehors à la portée et au-delà), puis
        // la racine de la distance à la plus proche eau douce (255 à la portée).
        public byte[] Rives { get; }
        public Point[] Points { get; }
        // Un octet par texel du large : la part qu'en couvre une eau fermée, de 0 à 255. C'est un lac, ou une mer que la terre enferme : le Léman est découpé dans la
        // terre servie, comme une mer.
        public byte[] Fermees { get; }

        private EauxDeCarte(ushort[] proches, byte[] rives, Point[] points, byte[] fermees) { Proches = proches; Rives = rives; Points = points; Fermees = fermees; }

        // La distance à la plus proche eau douce que dit son octet, en km.
        public static double Distance(byte octet) => PORTEE_KM * (octet / 255.0) * (octet / 255.0);

        public static EauxDeCarte Ranger(TerrainDeCarte terrain, IReadOnlyList<CoursDeLAtlas> cours, IReadOnlyList<LacDeLAtlas> lacs) {
            var points = new List<Point>(); PointCarte o = terrain.Origine;
            foreach (CoursDeLAtlas c in cours)
                for (int k = 0; k < c.Points.Count; k++)
                    points.Add(new Point { X = (float)((c.Points[k].X - o.X) / 1000.0), Z = (float)((c.Points[k].Y - o.Y) / 1000.0), Demi = (float)(c.Largeurs[k] / 2000.0), Suit = k + 1 < c.Points.Count ? 1f : 0f });
            if (points.Count >= ushort.MaxValue) throw new ArgumentException("cours d'eau : " + points.Count + " points, au plus " + (ushort.MaxValue - 1));
            int largeur = terrain.Largeur, hauteur = terrain.Hauteur; double pas = terrain.Pas, x0 = terrain.Coin.x, z0 = terrain.Coin.y;
            var proches = new ushort[largeur * hauteur]; var rives = new byte[2 * largeur * hauteur];
            // Les contours des lacs en km locaux, et la bande de lignes que chaque eau atteint.
            var contours = new double[lacs.Count][]; int bandes = (hauteur + BANDE - 1) / BANDE; var morceaux = new List<int>[bandes]; var lacsDeBande = new List<int>[bandes];
            for (int b = 0; b < bandes; b++) { morceaux[b] = new List<int>(); lacsDeBande[b] = new List<int>(); }
            void Bandes(double bas, double haut, double portee, List<int>[] listes, int quoi) {
                int b0 = Math.Max(0, (int)Math.Floor((bas - portee - z0) / pas) / BANDE), b1 = Math.Min(bandes - 1, (int)Math.Floor((haut + portee - z0) / pas) / BANDE);
                for (int b = b0; b <= b1; b++) listes[b].Add(quoi);
            }
            for (int k = 0; k < points.Count; k++) if (points[k].Suit > 0f) Bandes(Math.Min(points[k].Z, points[k + 1].Z), Math.Max(points[k].Z, points[k + 1].Z), PORTEE_KM, morceaux, k);
            for (int l = 0; l < contours.Length; l++) {
                var c = lacs[l].Contour; var p = new double[2 * c.Count]; double bas = double.MaxValue, haut = double.MinValue;
                for (int k = 0; k < c.Count; k++) { p[2 * k] = (c[k].X - o.X) / 1000.0; p[2 * k + 1] = (c[k].Y - o.Y) / 1000.0; bas = Math.Min(bas, p[2 * k + 1]); haut = Math.Max(haut, p[2 * k + 1]); }
                contours[l] = p; Bandes(bas, haut, PORTEE_KM, lacsDeBande, l);
            }
            Point[] pts = points.ToArray();
            Parallel.For(0, bandes, b => {
                int j0 = b * BANDE, j1 = Math.Min(hauteur, j0 + BANDE); var loin = new float[(j1 - j0) * largeur]; for (int k = 0; k < loin.Length; k++) loin[k] = (float)PORTEE_KM;
                foreach (int k in morceaux[b]) {
                    double ax = pts[k].X, az = pts[k].Z, bx = pts[k + 1].X, bz = pts[k + 1].Z, dx = bx - ax, dz = bz - az, carre = Math.Max(dx * dx + dz * dz, 1e-12), wa = pts[k].Demi, wb = pts[k + 1].Demi;
                    Fenetre(Math.Min(ax, bx), Math.Max(ax, bx), PORTEE_KM, x0, pas, 0, largeur, out int i0, out int i1); Fenetre(Math.Min(az, bz), Math.Max(az, bz), PORTEE_KM, z0, pas, j0, j1, out int l0, out int l1);
                    for (int j = l0; j < l1; j++) {
                        double z = z0 + (j + 0.5) * pas - az;
                        for (int i = i0; i < i1; i++) {
                            double x = x0 + (i + 0.5) * pas - ax, t = Math.Min(Math.Max((x * dx + z * dz) / carre, 0), 1), ex = x - t * dx, ez = z - t * dz;
                            float d = (float)Math.Max(0, Math.Sqrt(ex * ex + ez * ez) - (wa + (wb - wa) * t)); int ici = (j - j0) * largeur + i;
                            if (d < loin[ici]) { loin[ici] = d; proches[j * largeur + i] = (ushort)(k + 1); }
                        }
                    }
                }
                foreach (int l in lacsDeBande[b]) {
                    double[] p = contours[l]; double gauche = double.MaxValue, droite = double.MinValue, bas = double.MaxValue, haut = double.MinValue;
                    for (int k = 0; k < p.Length; k += 2) { gauche = Math.Min(gauche, p[k]); droite = Math.Max(droite, p[k]); bas = Math.Min(bas, p[k + 1]); haut = Math.Max(haut, p[k + 1]); }
                    // Jusqu'à la portée de l'eau douce, plus large que celle de la rive : le sol suit un lac d'aussi loin qu'un cours d'eau.
                    Fenetre(gauche, droite, PORTEE_KM, x0, pas, 0, largeur, out int i0, out int i1); Fenetre(bas, haut, PORTEE_KM, z0, pas, j0, j1, out int l0, out int l1);
                    for (int j = l0; j < l1; j++) for (int i = i0; i < i1; i++) {
                        double d = Rive(p, x0 + (i + 0.5) * pas, z0 + (j + 0.5) * pas); int ici = j * largeur + i;
                        rives[2 * ici] = Math.Max(rives[2 * ici], (byte)Math.Round(Math.Min(Math.Max(128 + 127 * d / PORTEE_DE_LA_RIVE_KM, 0), 255)));
                        loin[ici - j0 * largeur] = Math.Min(loin[ici - j0 * largeur], (float)Math.Max(0, -d));
                    }
                }
                for (int k = 0; k < loin.Length; k++) rives[2 * (j0 * largeur + k) + 1] = (byte)Math.Round(255 * Math.Sqrt(Math.Min(loin[k] / PORTEE_KM, 1)));
            });
            return new EauxDeCarte(proches, rives, pts, Fermer(terrain, rives));
        }
        // Une mer est fermée quand aucune eau ne la relie au bord de la grille. Chaque rangée d'eau d'un seul tenant rejoint celles qu'elle touche à la ligne d'avant ; la rangée 0 est la mer du bord.
        private static byte[] Fermer(TerrainDeCarte terrain, byte[] rives) {
            const int COTE = TerrainDeCarte.TEXELS_PAR_LARGE; int largeur = terrain.Largeur, hauteur = terrain.Hauteur, l = terrain.LargeurDuLarge, h = terrain.HauteurDuLarge; ushort[] lieux = terrain.TexelsDesLieux;
            var lignes = new List<(int de, int a)>[hauteur];
            Parallel.For(0, hauteur, j => {
                var ici = lignes[j] = new List<(int, int)>(); int k = j * largeur;
                for (int i = 0; i < largeur; i++) { if (lieux[k + i] != 0) continue; int de = i; while (i < largeur && lieux[k + i] == 0) i++; ici.Add((de, i)); }
            });
            var premieres = new int[hauteur + 1]; premieres[0] = 1; for (int j = 0; j < hauteur; j++) premieres[j + 1] = premieres[j] + lignes[j].Count;
            var vers = new int[premieres[hauteur]]; for (int r = 0; r < vers.Length; r++) vers[r] = r;
            int Racine(int r) { while (vers[r] != r) r = vers[r] = vers[vers[r]]; return r; }
            void Unir(int r, int s) { r = Racine(r); s = Racine(s); vers[Math.Max(r, s)] = Math.Min(r, s); }
            for (int j = 0; j < hauteur; j++)
                for (int n = 0, p = 0; n < lignes[j].Count; n++) {
                    var (de, a) = lignes[j][n]; int r = premieres[j] + n; if (j == 0 || j == hauteur - 1 || de == 0 || a == largeur) Unir(r, 0); if (j == 0) continue;
                    var avant = lignes[j - 1]; while (p < avant.Count && avant[p].a <= de) p++; for (int q = p; q < avant.Count && avant[q].de < a; q++) Unir(r, premieres[j - 1] + q);
                }
            for (int r = 0; r < vers.Length; r++) vers[r] = vers[vers[r]]; // une rangée rejoint toujours une plus petite, déjà menée au bout
            var fermees = new byte[l * h];
            Parallel.For(0, h, v => {
                var comptes = new int[l + 1];
                for (int j = v * COTE; j < (v + 1) * COTE; j++) {
                    for (int n = 0; n < lignes[j].Count; n++) if (vers[premieres[j] + n] != 0) for (int i = lignes[j][n].de; i < lignes[j][n].a; i++) comptes[i / COTE]++;
                    for (int i = 0, k = j * largeur; i < largeur; i++, k++) if (rives[2 * k] >= 128 && lieux[k] != 0) comptes[i / COTE]++;
                }
                for (int u = 0; u < l; u++) fermees[v * l + u] = (byte)(255 * comptes[u] / (COTE * COTE));
            });
            return fermees;
        }
        // La distance en km d'un point au bord du plus proche cours d'eau, négative dedans ; au loin, la portée : ce que `Terre.hlsl` en mesure.
        public double AuCours(TerrainDeCarte terrain, double x, double z) {
            double u = (x - terrain.Coin.x) / terrain.Pas - 0.5, v = (z - terrain.Coin.y) / terrain.Pas - 0.5, proche = PORTEE_KM; int i0 = (int)Math.Floor(u), j0 = (int)Math.Floor(v), avant = 0;
            for (int k = 0; k < 4; k++) {
                int i = Math.Min(Math.Max(i0 + (k & 1), 0), terrain.Largeur - 1), j = Math.Min(Math.Max(j0 + (k >> 1), 0), terrain.Hauteur - 1), n = Proches[j * terrain.Largeur + i]; if (n == 0 || n == avant) continue; avant = n;
                for (int p = Math.Max(n - 2, 0); p <= n && p + 1 < Points.Length; p++) {
                    Point a = Points[p], b = Points[p + 1]; if (a.Suit < 0.5f) continue;
                    double dx = b.X - a.X, dz = b.Z - a.Z, rx = x - a.X, rz = z - a.Z, t = Math.Min(Math.Max((rx * dx + rz * dz) / Math.Max(dx * dx + dz * dz, 1e-9), 0), 1), ex = rx - t * dx, ez = rz - t * dz;
                    proche = Math.Min(proche, Math.Sqrt(ex * ex + ez * ez) - (a.Demi + (b.Demi - a.Demi) * t));
                }
            }
            return proche;
        }
        // La distance d'un point à la rive du plus proche lac, négative dans l'eau, à un texel près ; au loin, la portée de la rive.
        public double AuLac(TerrainDeCarte terrain, double x, double z) {
            int i = Math.Min(Math.Max((int)Math.Floor((x - terrain.Coin.x) / terrain.Pas), 0), terrain.Largeur - 1), j = Math.Min(Math.Max((int)Math.Floor((z - terrain.Coin.y) / terrain.Pas), 0), terrain.Hauteur - 1);
            return (128 - Rives[2 * (j * terrain.Largeur + i)]) / 127.0 * PORTEE_DE_LA_RIVE_KM;
        }
        // Les texels d'un axe, entre `de` et `a`, dont le centre est à moins de la portée d'un segment.
        private static void Fenetre(double bas, double haut, double portee, double coin, double pas, int de, int a, out int premier, out int apres) {
            premier = Math.Max(de, (int)Math.Ceiling((bas - portee - coin) / pas - 0.5)); apres = Math.Min(a, (int)Math.Floor((haut + portee - coin) / pas - 0.5) + 1);
        }
        // La distance d'un point au contour fermé `p` (x puis z), positive dedans (règle pair-impair).
        private static double Rive(double[] p, double x, double z) {
            double mini = double.MaxValue; bool dedans = false;
            for (int k = 0, avant = p.Length - 2; k < p.Length; avant = k, k += 2) {
                double ax = p[avant], az = p[avant + 1], bx = p[k], bz = p[k + 1], dx = bx - ax, dz = bz - az, t = Math.Min(Math.Max(((x - ax) * dx + (z - az) * dz) / Math.Max(dx * dx + dz * dz, 1e-12), 0), 1), ex = x - ax - t * dx, ez = z - az - t * dz;
                mini = Math.Min(mini, ex * ex + ez * ez); if (az > z != bz > z && x < ax + dx * (z - az) / dz) dedans = !dedans;
            }
            return dedans ? Math.Sqrt(mini) : -Math.Sqrt(mini);
        }
    }
}
