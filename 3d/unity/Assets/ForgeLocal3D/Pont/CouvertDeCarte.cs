using System;
using System.Collections.Generic;
using System.Threading.Tasks;

namespace Forge.Pont {
    // Où se posent, dans la terre d'un lieu, les champs, les prés, les bois, les landes, les marais et la roche que le monde y sert. Le
    // monde dit combien ; ici, on ne dit que la place. Chaque point a quatre notes, tirées du vrai relief, des eaux, des bourgs et d'un
    // hasard toujours le même : combien il est sec, combien il est à l'écart, combien il convient à l'herbe plutôt qu'au blé, combien il
    // est haut, raide et froid en été. Dans chaque lieu, des seuils partagent ces notes à la mesure des parts servies : le marais prend les
    // points les moins secs, les champs et les prés les moins à l'écart, et ainsi de suite. Un lieu qui perd des champs perd donc les plus
    // écartés. Les seuils passent d'un lieu à l'autre sans marche. Le dessin (`Terre.hlsl`) note et partage de la même façon ;
    // les nombres de `Noter` sont les siens. Rien ici ne touche un objet d'Unity.
    public sealed class CouvertDeCarte {
        public const int CHAMPS = 0, PRES = 1, BOIS = 2, LANDES = 3, MARAIS = 4, ROCHE = 5, PARTS = 6;
        // Les deux tours du hasard, en km : il se répète au-delà, l'un et l'autre ensemble jamais sur la carte.
        public const double TOUR_LONG_KM = 97, TOUR_COURT_KM = 23;
        // Au-delà, un point est aussi loin d'un bourg qu'il peut l'être.
        public const double PORTEE_DU_BOURG_KM = 24;
        // Les seuils : un texel pour tant de texels des lieux ; ce qu'un octet double en dit va de `SEUIL_BAS` à `SEUIL_BAS + SEUILS_PLEINS`.
        public const int TEXELS_PAR_SEUIL = 4, SEUILS = 5; public const float SEUIL_BAS = -0.5f, SEUILS_PLEINS = 3f;
        private const int SEC = 0, ECART = 1, HERBE = 2, NU = 3, NOTES = 4, POINTS_PAR_LIEU = 220, FLOU = 2, PASSES = 2; private const float MARGE = 0.35f;

        private readonly TerrainDeCarte terrain; private readonly EauxDeCarte eaux; private readonly ClimatDeCarte climat; private readonly byte[] hasard;
        // Les notes des points de chaque lieu, bout à bout, et où commence chacun.
        private readonly float[] notes; private readonly int[] debuts;
        private readonly int[][] parts; // les parts de chaque lieu, au dernier partage
        private readonly float[] parLieu; // les seuils de chaque lieu
        private float[] poids; private float[][] grilles; // ce qui sert à les étaler, gardé d'un partage à l'autre
        // La distance au plus proche bourg, un octet par texel du large, de 0 sur lui à 255 à la portée.
        internal byte[] VersLeBourg { get; }
        // Les seuils sur leur grille : (sec, écart, herbe, bois) puis (landes), un octet double chacun.
        internal ushort[] Quatre { get; private set; }
        internal ushort[] Cinquieme { get; private set; }
        public int Largeur { get; }
        public int Hauteur { get; }

        private CouvertDeCarte(TerrainDeCarte terrain, EauxDeCarte eaux, ClimatDeCarte climat, PaysageLu paysage, CarteLue carte) {
            this.terrain = terrain; this.eaux = eaux; this.climat = climat; hasard = BruitDeCarte.Octets; Largeur = terrain.Largeur / TEXELS_PAR_SEUIL; Hauteur = terrain.Hauteur / TEXELS_PAR_SEUIL;
            VersLeBourg = Eloigner(terrain, paysage);
            int n = terrain.NombreDeLieux; debuts = new int[n + 1]; parts = new int[n][]; parLieu = new float[n * SEUILS]; var points = new float[n][];
            Parallel.For(0, n, l => points[l] = Relever(l)); for (int l = 0; l < n; l++) debuts[l + 1] = debuts[l] + points[l].Length;
            notes = new float[debuts[n]]; for (int l = 0; l < n; l++) Array.Copy(points[l], 0, notes, debuts[l], points[l].Length);
            Partager(paysage, carte);
        }
        public static CouvertDeCarte Couvrir(TerrainDeCarte terrain, CarteLue carte, EauxDeCarte eaux, ClimatDeCarte climat, PaysageLu paysage) => new CouvertDeCarte(terrain, eaux, climat, paysage, carte);

        private static byte[] Eloigner(TerrainDeCarte t, PaysageLu paysage) {
            int l = t.LargeurDuLarge, h = t.HauteurDuLarge; double pas = t.PasDuLarge, x0 = t.Coin.x, z0 = t.Coin.y; var grille = new byte[l * h]; for (int k = 0; k < grille.Length; k++) grille[k] = 255;
            foreach (CelluleDuPaysage cellule in paysage.Cellules) foreach (LieuDuPaysage lieu in cellule.Lieux) {
                double x = ((lieu.Place.X - t.Origine.X) / 1000.0 - x0) / pas - 0.5, z = ((lieu.Place.Y - t.Origine.Y) / 1000.0 - z0) / pas - 0.5, r = PORTEE_DU_BOURG_KM / pas;
                for (int j = Math.Max(0, (int)Math.Ceiling(z - r)); j <= Math.Min(h - 1, (int)Math.Floor(z + r)); j++) for (int i = Math.Max(0, (int)Math.Ceiling(x - r)); i <= Math.Min(l - 1, (int)Math.Floor(x + r)); i++) {
                    double d = Math.Sqrt((i - x) * (i - x) + (j - z) * (j - z)) / r; if (d < 1) grille[j * l + i] = Math.Min(grille[j * l + i], (byte)(255 * d + 0.5));
                }
            }
            return grille;
        }
        // Un octet de la grille du large sous un point, entre quatre texels, de 0 à 1.
        private float Bourg(double x, double z) {
            int l = terrain.LargeurDuLarge, h = terrain.HauteurDuLarge; double u = Math.Min(Math.Max((x - terrain.Coin.x) / terrain.PasDuLarge - 0.5, 0), l - 1), v = Math.Min(Math.Max((z - terrain.Coin.y) / terrain.PasDuLarge - 0.5, 0), h - 1);
            int i = (int)u, j = (int)v, i1 = Math.Min(i + 1, l - 1), j1 = Math.Min(j + 1, h - 1); float s = (float)(u - i), t = (float)(v - j);
            return ((VersLeBourg[j * l + i] * (1 - s) + VersLeBourg[j * l + i1] * s) * (1 - t) + (VersLeBourg[j1 * l + i] * (1 - s) + VersLeBourg[j1 * l + i1] * s) * t) / 255f;
        }

        // Les notes de points semés dans tout le lieu, au plus `POINTS_PAR_LIEU` ou presque : quatre par point.
        private float[] Relever(int lieu) {
            var zone = terrain.ZoneDuLieu(lieu); ushort[] lieux = terrain.TexelsDesLieux; int large = terrain.Largeur, saut = Math.Max(1, (int)Math.Ceiling(Math.Sqrt(terrain.TexelsDuLieu(lieu) / (double)POINTS_PAR_LIEU)));
            var liste = new List<float>(4 * POINTS_PAR_LIEU);
            for (; liste.Count == 0 && saut >= 1; saut--)
                for (int j = zone.yMin + saut / 2; j < zone.yMax; j += saut) for (int i = zone.xMin + saut / 2; i < zone.xMax; i += saut) {
                    int k = j * large + i; if (lieux[k] != lieu + 1) continue;
                    Noter(terrain.Coin.x + (i + 0.5) * terrain.Pas, terrain.Coin.y + (j + 0.5) * terrain.Pas, eaux.Rives[2 * k + 1], out float sec, out float ecart, out float herbe, out float nu);
                    liste.Add(sec); liste.Add(ecart); liste.Add(herbe); liste.Add(nu);
                }
            return liste.ToArray();
        }
        private static double Part(double v) => v < 0 ? 0 : v > 1 ? 1 : v;
        // Les quatre notes d'un point, en km locaux, dont l'octet dit la distance à la plus proche eau douce.
        private void Noter(double x, double z, byte eau, out float sec, out float ecart, out float herbe, out float nu) {
            double h = terrain.Relief.Altitude(terrain.Origine.X + x * 1000, terrain.Origine.Y + z * 1000, out float est, out float nord), pente = Math.Sqrt(est * est + nord * nord), bourg = PORTEE_DU_BOURG_KM * Bourg(x, z), rive = EauxDeCarte.Distance(eau), aride = 1 - Part((climat.En(climat.Pluie, x, z) - 0.15) / 0.35), ete = climat.En(climat.Ete, x, z) - ClimatDeCarte.DEGRES_PAR_METRE * h;
            double Hasard(int canal, double part) => part * BruitDeCarte.En(hasard, canal, x, z, TOUR_LONG_KM) + (1 - part) * BruitDeCarte.En(hasard, canal, x, z, TOUR_COURT_KM);
            sec = (float)(0.5 * Part(pente / 0.02) + 0.3 * Part(rive / 5) + 0.15 * Part(h / 200) + 0.45 * Hasard(3, 0.5));
            ecart = (float)(0.42 * Part(pente / 0.25) + 0.22 * Part(h / 2200) + 0.16 * Part(bourg / 18) + (0.08 + 0.82 * aride) * Part(rive / 6) + 0.3 * Hasard(0, 0.55));
            herbe = (float)(0.35 * Part(pente / 0.15) + 0.25 * Part(bourg / 14) + 0.25 * (1 - Part(rive / 2.5)) + 0.45 * Hasard(1, 0.35));
            nu = (float)(0.7 * Part(h / 3000) + 0.3 * Part(pente / 0.7) + 0.6 * Part((10.5 - ete) / 4) + 0.2 * Hasard(2, 0.5));
        }

        // Partage de nouveau la terre des lieux dont les parts servies ont changé. Faux si aucune n'a changé.
        public bool Partager(PaysageLu paysage, CarteLue carte) {
            var changes = new List<int>();
            for (int l = 0; l < parts.Length; l++) {
                CelluleDeCarte cellule = carte.Cellules[terrain.CelluleDuLieu(l)]; CelluleDuPaysage servie = paysage.De(cellule.CellId); int rang = terrain.RangDuLieu(l);
                if (servie == null || rang >= servie.Lieux.Count) throw new ArgumentException("cellule " + cellule.CellId + ", lieu " + rang + " : aucun paysage servi");
                IReadOnlyList<int> neuves = servie.Lieux[rang].Couvert; bool pareil = parts[l] != null; for (int p = 0; pareil && p < PARTS; p++) pareil = parts[l][p] == neuves[p];
                if (pareil) continue;
                var copie = new int[PARTS]; for (int p = 0; p < PARTS; p++) copie[p] = neuves[p]; parts[l] = copie; changes.Add(l);
            }
            if (changes.Count == 0) return false;
            var fils = new ParallelOptions { MaxDegreeOfParallelism = changes.Count > parts.Length / 2 ? -1 : CarteDessinee.FILS_EN_JEU }; Parallel.ForEach(changes, fils, Seuiller); Etaler(fils); return true;
        }
        private void Seuiller(int lieu) {
            int n = (debuts[lieu + 1] - debuts[lieu]) / NOTES, debut = debuts[lieu]; int[] p = parts[lieu]; double tout = PaysageLu.MILLIEMES;
            float Note(int k, int note) => notes[debut + k * NOTES + note];
            var ici = new List<int>(n); for (int k = 0; k < n; k++) ici.Add(k);
            float Seuil(List<int> points, int note, double part) {
                if (points.Count == 0) points = ici; if (points.Count == 0) return SEUIL_BAS;
                var v = new float[points.Count]; for (int k = 0; k < v.Length; k++) v[k] = Note(points[k], note); Array.Sort(v);
                if (part <= 0) return v[0] - MARGE; if (part >= 1) return v[v.Length - 1] + MARGE;
                double rang = part * v.Length - 0.5; int bas = (int)Math.Floor(rang); if (bas < 0) return v[0]; if (bas >= v.Length - 1) return v[v.Length - 1];
                return (float)(v[bas] + (v[bas + 1] - v[bas]) * (rang - bas));
            }
            double ouvert = p[CHAMPS] + p[PRES], sauvage = p[BOIS] + p[LANDES] + p[ROCHE];
            float tSec = Seuil(ici, SEC, p[MARAIS] / tout); List<int> secs = ici.FindAll(k => Note(k, SEC) >= tSec);
            float tEcart = Seuil(secs, ECART, ouvert / Math.Max(ouvert + sauvage, 1)); List<int> ouverts = secs.FindAll(k => Note(k, ECART) < tEcart), sauvages = secs.FindAll(k => Note(k, ECART) >= tEcart);
            int o = lieu * SEUILS; parLieu[o] = tSec; parLieu[o + 1] = tEcart; parLieu[o + 2] = Seuil(ouverts, HERBE, p[CHAMPS] / Math.Max(ouvert, 1));
            parLieu[o + 3] = Seuil(sauvages, NU, p[BOIS] / Math.Max(sauvage, 1)); parLieu[o + 4] = Seuil(sauvages, NU, (p[BOIS] + p[LANDES]) / Math.Max(sauvage, 1));
        }
        // Les seuils de chaque lieu, posés sur leur grille et étalés d'un lieu à l'autre, un peu au large des côtes.
        private void Etaler(ParallelOptions fils) {
            int l = Largeur, h = Hauteur; ushort[] lieux = terrain.TexelsDesLieux; if (poids == null) { poids = new float[l * h]; grilles = new float[SEUILS][]; for (int s = 0; s < SEUILS; s++) grilles[s] = new float[l * h]; }
            else { Array.Clear(poids, 0, poids.Length); foreach (float[] g in grilles) Array.Clear(g, 0, g.Length); }
            for (int j = 0; j < h; j++) for (int i = 0; i < l; i++) for (int dj = 1; dj < TEXELS_PAR_SEUIL; dj += 2) for (int di = 1; di < TEXELS_PAR_SEUIL; di += 2) {
                int lieu = lieux[(j * TEXELS_PAR_SEUIL + dj) * terrain.Largeur + i * TEXELS_PAR_SEUIL + di] - 1; if (lieu < 0) continue;
                poids[j * l + i] += 1f; for (int s = 0; s < SEUILS; s++) grilles[s][j * l + i] += parLieu[lieu * SEUILS + s];
            }
            void Flouter(float[] g) { for (int p = 0; p < PASSES; p++) { Glisser(g, l, h, 1, l); Glisser(g, h, l, l, 1); } }
            Flouter(poids); Parallel.For(0, SEUILS, fils, s => Flouter(grilles[s]));
            var quatre = new ushort[l * h * 4]; var cinquieme = new ushort[l * h];
            for (int k = 0; k < poids.Length; k++) {
                if (poids[k] < 1e-3f) continue;
                for (int s = 0; s < SEUILS; s++) { var code = (ushort)(Part((grilles[s][k] / poids[k] - SEUIL_BAS) / SEUILS_PLEINS) * ushort.MaxValue + 0.5); if (s < 4) quatre[4 * k + s] = code; else cinquieme[k] = code; }
            }
            Quatre = quatre; Cinquieme = cinquieme;
        }
        private static void Glisser(float[] grille, int longueur, int lignes, int pasDeCase, int pasDeLigne) {
            var ligne = new float[longueur];
            for (int j = 0; j < lignes; j++) {
                int debut = j * pasDeLigne; double somme = 0; for (int i = -FLOU; i < FLOU; i++) somme += grille[debut + Math.Min(Math.Max(i, 0), longueur - 1) * pasDeCase];
                for (int i = 0; i < longueur; i++) { somme += grille[debut + Math.Min(i + FLOU, longueur - 1) * pasDeCase]; ligne[i] = (float)(somme / (2 * FLOU + 1)); somme -= grille[debut + Math.Max(i - FLOU, 0) * pasDeCase]; }
                for (int i = 0; i < longueur; i++) grille[debut + i * pasDeCase] = ligne[i];
            }
        }

        private float Seuil(int s, double x, double z) {
            double pas = terrain.Pas * TEXELS_PAR_SEUIL, u = Math.Min(Math.Max((x - terrain.Coin.x) / pas - 0.5, 0), Largeur - 1), v = Math.Min(Math.Max((z - terrain.Coin.y) / pas - 0.5, 0), Hauteur - 1); int i = (int)u, j = (int)v, i1 = Math.Min(i + 1, Largeur - 1), j1 = Math.Min(j + 1, Hauteur - 1);
            float Lu(int a, int b) => (s < 4 ? Quatre[4 * (b * Largeur + a) + s] : Cinquieme[b * Largeur + a]) / (float)ushort.MaxValue * SEUILS_PLEINS + SEUIL_BAS;
            float f = (float)(u - i), t = (float)(v - j); return (Lu(i, j) * (1 - f) + Lu(i1, j) * f) * (1 - t) + (Lu(i, j1) * (1 - f) + Lu(i1, j1) * f) * t;
        }
        // Ce qui couvre la terre sous un point en km locaux : l'une des six parts ; -1 en mer ou hors du rectangle.
        public int En(double x, double z) {
            if (terrain.LieuEn((float)x, (float)z) == 0) return -1;
            int i = (int)Math.Floor((x - terrain.Coin.x) / terrain.Pas), j = (int)Math.Floor((z - terrain.Coin.y) / terrain.Pas);
            Noter(x, z, eaux.Rives[2 * (j * terrain.Largeur + i) + 1], out float sec, out float ecart, out float herbe, out float nu);
            if (sec < Seuil(0, x, z)) return MARAIS;
            if (ecart < Seuil(1, x, z)) return herbe < Seuil(2, x, z) ? CHAMPS : PRES;
            return nu < Seuil(3, x, z) ? BOIS : nu < Seuil(4, x, z) ? LANDES : ROCHE;
        }
    }
}
