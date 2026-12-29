using System;
using System.Collections.Generic;
using System.Threading.Tasks;

namespace Forge.Pont {
    // Ce dont un bourg de la carte est fait. `Maison` a un toit à deux pans, `Terrasse` un toit plat ; `Coupole` est l'église d'un pays orthodoxe.
    public enum PieceDeBourg { Maison, Terrasse, Eglise, Coupole, Mosquee, Tour, TourPlate, Mur, Porte, Chateau, Casbah, Tente, Engin, Grue }

    // Un bourg tel que la carte le dessine : ses maisons, son église ou sa mosquée, ses murs, son château, et ce qui lui arrive. Le monde
    // dit combien de maisons, quelle sorte de lieu, quel culte, s'il a un château et ce qui s'y passe (`LieuDuPaysage`) ; ici,
    // on ne dit que la place de chaque pièce, toujours la même pour un même lieu. Un bourg se pose au sec et sur du plat, au plus près de sa
    // place servie ; ses maisons bordent les rues qui partent de sa place, une ville serrée dans ses murs, un village étiré le long de ses
    // chemins, et jamais dans l'eau. Rien ici ne touche un objet d'Unity.
    public sealed class PlanDeBourg {
        // Une pièce : sa place autour du centre, en km, son angle, ses trois dimensions en km, le numéro de son lieu, et un hasard à elle ;
        // négatif, elle a brûlé.
        public struct Piece { public float X, Z, Angle, Long, Large, Haut, Numero, Graine; }
        // Les façons de bâtir : sous un ciel sec, au midi, au nord, ailleurs.
        public const int TEMPERE = 0, MIDI = 1, NORD = 2, ARIDE = 3;
        private const double PLUIE_ARIDE_M = 0.36, CHALEUR_DU_MIDI_C = 12.6, FROID_DU_NORD_C = 7.0;
        // Une maison, en km : bien plus grande que nature, comme les arbres. Le long d'une rue, le pas des maisons ; en travers, la place du premier rang et
        // l'écart des suivants ; et ce que deux maisons gardent entre leurs milieux. Une rue avance d'un pas de `PAS` km.
        private const double MAISON = 0.9, ENTRE_MAISONS = 1.02, PREMIER_RANG = 0.60, ENTRE_RANGS = 0.92, ECART = 0.80, PAS = 0.25;
        private const int RANGS = 3;

        // Son centre dessiné, en km locaux, le rayon de ce qu'il couvre, et sa façon de bâtir.
        public float X { get; private set; }
        public float Z { get; private set; }
        public float Rayon { get; private set; }
        // Le plus petit cercle où tiennent ses maisons, ses murs, son château et le camp qui l'assiège, en km depuis son centre : ce qu'une image de lui doit montrer.
        public (float est, float nord, float rayon) Motif { get; private set; }
        // Jusqu'où il descend au sud de son centre, en km : son nom s'écrit juste dessous.
        public float Sud { get; private set; }
        public int Facon { get; private set; }
        public int Maisons { get; private set; }
        public IReadOnlyList<(PieceDeBourg sorte, Piece piece)> Pieces => pieces;
        // D'où monte de la fumée, en km autour du centre ; vrai pour un feu.
        public IReadOnlyList<(float x, float z, bool feu)> Fumees => fumees;
        public LieuDuPaysage Lieu { get; private set; }
        private readonly List<(PieceDeBourg, Piece)> pieces = new List<(PieceDeBourg, Piece)>(); private readonly List<(float, float, bool)> fumees = new List<(float, float, bool)>(); private int numero; private uint etat;

        // Ce que le plan demande au sol : la distance d'un point à l'eau en km, négative dedans, et l'altitude en m avec sa pente.
        public delegate double Eau(double x, double z);
        public delegate double Sol(double x, double z, out double pente);

        private double Tirer() { etat ^= etat << 13; etat ^= etat >> 17; etat ^= etat << 5; return (etat & 0xFFFFFF) / 16777216.0; }
        private double Tirer(double bas, double haut) => bas + (haut - bas) * Tirer();
        private void Ajouter(PieceDeBourg sorte, double x, double z, double angle, double lng, double large, double haut, bool brulee = false) {
            float graine = (float)Tirer(0.001, 1); pieces.Add((sorte, new Piece { X = (float)x, Z = (float)z, Angle = (float)angle, Long = (float)lng, Large = (float)large, Haut = (float)haut, Numero = numero, Graine = brulee ? -graine : graine }));
        }
        public static int FaconDe(double pluieM, double moyenneC) => pluieM < PLUIE_ARIDE_M ? ARIDE : moyenneC >= CHALEUR_DU_MIDI_C ? MIDI : moyenneC < FROID_DU_NORD_C ? NORD : TEMPERE;

        // `numero` : celui du lieu, 1 pour le premier ; `cle` : ce qui le nomme pour toujours, d'où vient son hasard.
        public static PlanDeBourg Dresser(LieuDuPaysage lieu, string culte, int facon, int numero, long cle, double x, double z, Eau eau, Sol sol) {
            var b = new PlanDeBourg { Lieu = lieu, Facon = facon, numero = numero, etat = (uint)((cle * 2654435761L + 97) & 0x7FFFFFFF) | 1u }; for (int k = 0; k < 4; k++) b.Tirer();
            b.Asseoir(lieu, x, z, eau, sol); b.Batir(lieu, culte, eau, sol); return b;
        }
        // Au sec et sur du plat, au plus près de la place servie : ce qu'il en coûte de s'en écarter, d'être au bord de l'eau, d'être en pente.
        private void Asseoir(LieuDuPaysage lieu, double x, double z, Eau eau, Sol sol) {
            double voulu = lieu.Maisons > 6 ? 1.7 : 1.1, meilleur = double.MaxValue, ici = x, la = z;
            for (int k = 0; k <= 48; k++) {
                double r = k == 0 ? 0 : 0.9 * (1 + (k - 1) / 12), a = k * 2.39996, px = x + r * Math.Cos(a), pz = z + r * Math.Sin(a), d = eau(px, pz); sol(px, pz, out double pente);
                double cout = 0.32 * r + 2.2 * Math.Max(0, voulu - d) + 5 * Math.Min(pente, 0.5); if (cout < meilleur) { meilleur = cout; ici = px; la = pz; }
            }
            X = (float)ici; Z = (float)la;
        }
        private void Batir(LieuDuPaysage lieu, string culte, Eau eau, Sol sol) {
            bool ville = lieu.Sorte == PaysageLu.VILLE, bourg = lieu.Sorte == PaysageLu.BOURG, brule = Array.IndexOf(Faits(lieu), PaysageLu.INCENDIE) >= 0; double tour = Tirer(0, 2 * Math.PI), rayon = 1.0;
            bool Sec(double px, double pz, double marge) => eau(X + px, Z + pz) >= marge;
            if (culte != null) {
                double cote = ville ? 2.6 : bourg ? 2.1 : 1.7; Ajouter(culte == PaysageLu.MUSULMANE ? PieceDeBourg.Mosquee : culte == PaysageLu.ORTHODOXE ? PieceDeBourg.Coupole : PieceDeBourg.Eglise, 0, 0, Tirer(-0.3, 0.3), cote, cote, cote);
            }
            // Les rues partent de la place et s'incurvent ; de part et d'autre, les places où bâtir, de la plus voulue à la moins voulue.
            int rues = ville ? 5 : bourg ? 4 : 3; var axes = new double[rues]; for (int k = 0; k < rues; k++) axes[k] = tour + 2 * Math.PI * (k + Tirer(-0.2, 0.2)) / rues;
            double loin = 3.5 + 0.9 * Math.Sqrt(lieu.Maisons), eglise = culte == null ? 0 : ville ? 1.15 : bourg ? 0.95 : 0.75; var places = new List<(double cout, double x, double z, double angle)>();
            foreach (double axe in axes) {
                double x = 0, z = 0, a = axe, courbe = Tirer(-0.13, 0.13), prochaine = 0.7;
                for (double t = 0; t < loin; t += PAS) {
                    x += PAS * Math.Cos(a); z += PAS * Math.Sin(a); a += courbe * PAS; if (t < prochaine) continue; prochaine += ENTRE_MAISONS + Tirer(-0.05, 0.12);
                    for (int rang = 0; rang < RANGS; rang++) foreach (int cote in new[] { -1, 1 }) {
                        double d = PREMIER_RANG + ENTRE_RANGS * rang + Tirer(-0.05, 0.08), px = x - cote * d * Math.Sin(a), pz = z + cote * d * Math.Cos(a);
                        places.Add((ville ? Math.Sqrt(px * px + pz * pz) + Tirer(0, 0.6) : 0.72 * t + 0.8 * d + Tirer(0, 0.9), px, pz, a + (cote > 0 ? Math.PI : 0) + Tirer(-0.09, 0.09)));
                    }
                }
            }
            places.Sort((p, q) => p.cout.CompareTo(q.cout)); int reste = lieu.Maisons; var debout = new List<(double x, double z)>();
            foreach (var (_, px, pz, angle) in places) {
                if (reste == 0) break; if (Math.Abs(px) < eglise + 0.45 && Math.Abs(pz) < 0.52 * eglise + 0.5 || !Sec(px, pz, 0.45)) continue;
                bool prise = false; foreach (var (hx, hz) in debout) if ((hx - px) * (hx - px) + (hz - pz) * (hz - pz) < ECART * ECART) { prise = true; break; } if (prise) continue;
                double haut = (ville ? 1.1 : 0.95) * Tirer(0.85, 1.2), grande = Tirer() < 0.14 ? 1.22 : 1; bool brulee = brule && Tirer() < 0.3; debout.Add((px, pz)); reste--; Maisons++; rayon = Math.Max(rayon, Math.Sqrt(px * px + pz * pz));
                if (Facon == ARIDE) Ajouter(PieceDeBourg.Terrasse, px, pz, angle, grande * MAISON * Tirer(0.78, 0.98), grande * MAISON * Tirer(0.66, 0.84), haut, brulee);
                else Ajouter(PieceDeBourg.Maison, px, pz, angle, grande * MAISON * Tirer(0.82, 1.06), grande * MAISON * Tirer(0.58, 0.70), grande * haut, brulee);
            }
            rayon += 0.55; bool plates = Facon == ARIDE || Facon == MIDI;
            if (ville) {
                // Le mur suit les maisons du dehors : à chaque tour, ce que le bourg y occupe, et une marge.
                int n = Math.Min(Math.Max((int)Math.Round(2 * Math.PI * rayon / 2.2), 8), 20); var m = new double[n]; var auSec = new bool[n]; double A(int k) => tour + 2 * Math.PI * k / n;
                for (int k = 0; k < n; k++) { m[k] = eglise + 0.6; foreach (var (hx, hz) in debout) { double r = Math.Sqrt(hx * hx + hz * hz), ecart = Math.Abs(Math.IEEERemainder(Math.Atan2(hz, hx) - A(k), 2 * Math.PI)); if (ecart < 1.5 * Math.PI / n) m[k] = Math.Max(m[k], r); } }
                var lisse = new double[n]; for (int k = 0; k < n; k++) lisse[k] = Math.Max(m[k], 0.5 * (m[(k + 1) % n] + m[(k + n - 1) % n])) + 1.0; m = lisse; rayon = 0;
                for (int k = 0; k < n; k++) { auSec[k] = Sec(m[k] * Math.Cos(A(k)), m[k] * Math.Sin(A(k)), 0.15); rayon = Math.Max(rayon, m[k] + 0.4); }
                for (int k = 0; k < n; k++) {
                    int s = (k + 1) % n; double ax = m[k] * Math.Cos(A(k)), az = m[k] * Math.Sin(A(k)), bx = m[s] * Math.Cos(A(s)), bz = m[s] * Math.Sin(A(s));
                    if (auSec[k]) Ajouter(plates ? PieceDeBourg.TourPlate : PieceDeBourg.Tour, ax, az, A(k), 0.62, 0.62, 0.95);
                    if (!auSec[k] || !auSec[s]) continue;
                    double angle = Math.Atan2(bz - az, bx - ax); Ajouter(PieceDeBourg.Mur, (ax + bx) / 2, (az + bz) / 2, angle, Math.Sqrt((bx - ax) * (bx - ax) + (bz - az) * (bz - az)), 0.24, 0.85);
                    double milieu = tour + 2 * Math.PI * (k + 0.5) / n; foreach (double axe in axes) if (Math.Abs(Math.IEEERemainder(milieu - axe, 2 * Math.PI)) <= Math.PI / n) { Ajouter(PieceDeBourg.Porte, (ax + bx) / 2, (az + bz) / 2, angle, 1.5, 1.5, 1.5); break; }
                }
            }
            double motif = rayon, est = 0, nord = 0;
            if (lieu.Chateau) {
                // Sur le point le plus haut du tour du bourg.
                double cote = ville ? 2.9 : bourg ? 2.6 : 2.3, d = rayon + 0.36 * cote, meilleur = double.MinValue, ou = tour;
                for (int k = 0; k < 14; k++) { double a = tour + 2 * Math.PI * k / 14, px = d * Math.Cos(a), pz = d * Math.Sin(a); if (!Sec(px, pz, 1.1)) continue; double h = sol(X + px, Z + pz, out double pente) - 900 * pente; if (h > meilleur) { meilleur = h; ou = a; } }
                Ajouter(plates ? PieceDeBourg.Casbah : PieceDeBourg.Chateau, d * Math.Cos(ou), d * Math.Sin(ou), ou + Math.PI / 2, cote, cote, cote); double bord = d + 0.45 * cote; est = (bord - rayon) / 2 * Math.Cos(ou); nord = (bord - rayon) / 2 * Math.Sin(ou); motif = (bord + rayon) / 2; rayon = bord;
            }
            foreach (string fait in Faits(lieu)) {
                if (fait == PaysageLu.INCENDIE) for (int k = 0; k < 3; k++) { double a = Tirer(0, 2 * Math.PI), r = rayon * Tirer(0.2, 0.6); fumees.Add(((float)(r * Math.Cos(a)), (float)(r * Math.Sin(a)), true)); }
                else if (fait == PaysageLu.CHANTIER) { double a = axes[0] + Math.PI / rues, r = rayon + 0.2; Ajouter(PieceDeBourg.Grue, r * Math.Cos(a), r * Math.Sin(a), a, 2.2, 2.2, 2.2); rayon += 1.1; }
                else if (fait == PaysageLu.SIEGE) {
                    // Le camp de l'assiégeant : des tentes en deux rangs, et ses engins tournés vers le bourg.
                    double r = rayon + 1.5; int n = Math.Max(12, (int)(2 * Math.PI * r / 1.25));
                    for (int k = 0; k < n; k++) {
                        double a = tour + 2 * Math.PI * k / n, rr = r + (k % 2 == 0 ? 0 : 0.85) + Tirer(-0.15, 0.15), px = rr * Math.Cos(a), pz = rr * Math.Sin(a); if (!Sec(px, pz, 0.4)) continue;
                        if (k % 5 == 2) Ajouter(PieceDeBourg.Engin, (r - 0.5) * Math.Cos(a), (r - 0.5) * Math.Sin(a), a + Math.PI, 1.3, 1.3, 1.3); else Ajouter(PieceDeBourg.Tente, px, pz, a, 0.72, 0.72, 0.72);
                        if (k % 7 == 3) fumees.Add(((float)(px * 1.06), (float)(pz * 1.06), false));
                    }
                    motif = rayon = r + 1.5; est = nord = 0;
                }
            }
            Rayon = (float)rayon; Motif = ((float)est, (float)nord, (float)motif); Sud = 0f; foreach (var (_, p) in pieces) Sud = Math.Max(Sud, 0.5f * Math.Max(p.Long, p.Large) - p.Z);
        }
        private static string[] Faits(LieuDuPaysage lieu) { var faits = new string[lieu.Etats.Count]; for (int k = 0; k < faits.Length; k++) faits[k] = lieu.Etats[k]; return faits; }

        // Les plans de tous les lieux du terrain, dans son ordre. Un lieu dont rien de bâti n'a changé garde le sien.
        public static PlanDeBourg[] Dresser(TerrainDeCarte terrain, CarteLue carte, EauxDeCarte eaux, PaysageLu paysage, PlanDeBourg[] avant = null) {
            var plans = new PlanDeBourg[terrain.NombreDeLieux];
            double Eau(double x, double z) { double cote = terrain.CoteEn((float)x, (float)z); return terrain.LieuEn((float)x, (float)z) == 0 ? -cote : Math.Min(cote, Math.Min(eaux.AuCours(terrain, x, z), eaux.AuLac(terrain, x, z))); }
            double Sol(double x, double z, out double pente) { double h = terrain.Relief.Altitude(terrain.Origine.X + x * 1000, terrain.Origine.Y + z * 1000, out float est, out float nord); pente = Math.Sqrt(est * est + nord * nord); return h; }
            // L'altitude des lieux de chaque cellule : le climat servi est celui de leur milieu, et un hameau plus haut bâtit comme au froid.
            var hauteurs = new double[carte.Cellules.Count]; Parallel.For(0, hauteurs.Length, r => { CelluleDuPaysage c = paysage.De(carte.Cellules[r].CellId); if (c != null) foreach (LieuDuPaysage lieu in c.Lieux) hauteurs[r] += terrain.Relief.Altitude(lieu.Place.X, lieu.Place.Y) / c.Lieux.Count; });
            Parallel.For(0, plans.Length, new ParallelOptions { MaxDegreeOfParallelism = avant == null ? -1 : 2 }, l => {
                CelluleDuPaysage cellule = paysage.De(carte.Cellules[terrain.CelluleDuLieu(l)].CellId); int rang = terrain.RangDuLieu(l); if (cellule == null || rang >= cellule.Lieux.Count) return;
                LieuDuPaysage lieu = cellule.Lieux[rang]; if (avant != null && avant[l] != null && Pareil(avant[l].Lieu, lieu)) { plans[l] = avant[l]; return; }
                double x = (lieu.Place.X - terrain.Origine.X) / 1000, z = (lieu.Place.Y - terrain.Origine.Y) / 1000, h = Sol(x, z, out _);
                plans[l] = Dresser(lieu, cellule.Culte, FaconDe(cellule.PluieMm / 1000.0, cellule.TemperatureMoyenneC - ClimatDeCarte.DEGRES_PAR_METRE * Math.Max(0, h - hauteurs[terrain.CelluleDuLieu(l)])), l + 1, cellule.CellId * 64 + rang, x, z, Eau, Sol);
            });
            return plans;
        }
        private static bool Pareil(LieuDuPaysage a, LieuDuPaysage b) {
            if (a.Maisons != b.Maisons || a.Sorte != b.Sorte || a.Chateau != b.Chateau || a.Etats.Count != b.Etats.Count) return false;
            for (int k = 0; k < a.Etats.Count; k++) if (a.Etats[k] != b.Etats[k]) return false;
            return true;
        }
    }
}
