using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Rang = Forge.Pont.BatisDeCarte.Rang;

namespace Forge.Pont {
    // Un bourg tel que la carte le dessine : ses maisons au bord de ses rues, son église ou sa mosquée, ses murs, son château, ses jardins et ses
    // chemins, et ce qui lui arrive. Le monde dit combien de maisons, quelle sorte de lieu, quel culte, s'il a un château et ce qui s'y
    // passe (`LieuDuPaysage`) ; ici, on ne dit que la place de chaque chose, toujours la même pour un même lieu. Un bourg se pose au sec et
    // sur du plat, au plus près de sa place servie ; ses maisons se rangent le long des rues qui partent de sa place, mitoyennes et
    // serrées dans ses murs en ville, espacées dans leurs jardins au village, et jamais dans l'eau. Un lieu qui perd des maisons garde
    // les autres où elles sont. Rien ici ne touche un objet d'Unity.
    public sealed class PlanDeBourg {
        // Un bâtiment : sa place autour du centre, en km, son angle, de combien il s'étire le long de sa façade, sa taille, le numéro de son lieu, et un
        // hasard à lui ; négatif, il a brûlé. `Garde` : vu de loin, un bourg montre moins de maisons, mais plus grosses ; celle-ci s'y voit tant que
        // chacune n'est pas grossie davantage. `TOUJOURS` : ce qui fait reconnaître le bourg, et qu'on voit à toute hauteur.
        public struct Piece { public float X, Z, Angle, Long, Taille, Numero, Graine, Garde; }
        public const float TOUJOURS = 100f;
        // Un bout de rue ou de chemin, en km autour du centre : ses deux bouts et le travers de chacun, sa demi-largeur et ce qu'on en voit à chaque bout, son
        // lieu, sa sorte, et la distance de chaque bout à son départ.
        public struct Troncon { public float Ax, Az, Bx, Bz, TravAx, TravAz, TravBx, TravBz, LargeA, LargeB, VoileA, VoileB, Numero, Sorte, DeA, DeB; }
        public const int DE_TERRE = 0, PAVEE = 1;
        // Un enclos posé au sol : son milieu, son angle, ses deux côtés en km, ce qu'il est.
        public struct Enclos { public float X, Z, Angle, Long, Large, Sorte, Numero, Graine; }
        public const int POTAGER = 0, VERGER = 1, VIGNE = 2, COUR = 3, PLACE = 4;
        // Un arbre planté par les hommes : sa place, sa sorte, sa taille en parts d'un arbre des bois.
        public struct Plant { public float X, Z, Sorte, Taille, Numero, Graine; }
        public const int FRUITIER = 0, D_OMBRAGE = 1, FIER = 2, BUISSON = 3;
        // Les façons de bâtir : sous un ciel sec, au midi, au nord, ailleurs.
        public const int TEMPERE = 0, MIDI = 1, NORD = 2, ARIDE = 3;
        private const double PLUIE_ARIDE_M = 0.36, CHALEUR_DU_MIDI_C = 12.6, FROID_DU_NORD_C = 7.0;
        // Un mètre d'un bâtiment, en km ; et le pas dont une rue avance.
        private const double M = BatisDeCarte.KM_PAR_METRE, PAS = 0.15;
        // Deux tours d'une enceinte, ou une tour et une porte, ne se serrent pas plus que cela, en km.
        private const double TOURS_AU_PLUS_PRES_KM = 1.05;
        // Un lieu de plus de maisons a des rues qui font le tour de sa place.
        private const int MAISONS_D_UN_HAMEAU = 14;
        // Ce que coûte, en mètres de hauteur, une place déjà bâtie : le château n'en prend une que s'il n'en reste aucune autre.
        private const double PLACE_PRISE = 1e5;
        // La plus large rivière qu'un pont passe, en km.
        private const double PONT_MAX_KM = 1.7;

        // Son centre dessiné, en km locaux, le rayon de ce qu'il couvre, et sa façon de bâtir.
        public float X { get; private set; }
        public float Z { get; private set; }
        public float Rayon { get; private set; }
        // Le plus petit cercle où tiennent ses murs, les maisons qu'ils gardent, son château et le camp qui l'assiège, en km depuis son centre : ce qu'une image de lui doit montrer.
        public (float est, float nord, float rayon) Motif { get; private set; }
        // Son château, s'il en a un : son milieu autour du centre et le rayon de la butte où il se dresse, en km ; un rayon nul sans lui.
        public (float est, float nord, float rayon) Butte { get; private set; }
        // Jusqu'où vont ses maisons et ses murs, en km depuis son centre : au-delà, ce ne sont plus que des granges, des moulins et des chemins.
        public float Coeur { get; private set; }
        // Jusqu'où il descend au sud de son centre, en km : son nom s'écrit juste dessous.
        public float Sud { get; private set; }
        public int Facon { get; private set; }
        public int Maisons { get; private set; }
        public IReadOnlyList<(int modele, Piece piece)> Pieces { get; private set; }
        public IReadOnlyList<Troncon> Chemins { get; private set; }
        public IReadOnlyList<Enclos> Jardins { get; private set; }
        public IReadOnlyList<Plant> Plants { get; private set; }
        // D'où monte de la fumée, en km autour du centre ; vrai pour un feu.
        public IReadOnlyList<(float x, float z, bool feu)> Fumees { get; private set; }
        public LieuDuPaysage Lieu { get; private set; }
        private int numero; private long cle; private uint etat; private double allonge, sens; private double[] murs; private double tourDesMurs; private BatisDeCarte batis; private Eau eau;

        // Ce qui sert à bâtir, et que tous les bourgs d'un même fil se passent : ses listes se vident sans rendre leur mémoire. À des milliers de bourgs bâtis sur
        // tous les fils, c'est réserver cette mémoire qui coûterait, chacun attendant son tour. Un bourg fini n'emporte que la copie juste de ce qu'il pose.
        private sealed class Etabli {
            public readonly List<(int, Piece)> Pieces = new List<(int, Piece)>(); public readonly List<Troncon> Chemins = new List<Troncon>(); public readonly List<Enclos> Jardins = new List<Enclos>(); public readonly List<Plant> Plants = new List<Plant>(); public readonly List<(float, float, bool)> Fumees = new List<(float, float, bool)>();
            public readonly Pile<Emprise> Prises = new Pile<Emprise>(), Ponts = new Pile<Emprise>(); public readonly Pile<Rond> Voies = new Pile<Rond>(), Fixes = new Pile<Rond>(), Places = new Pile<Rond>(); public readonly Pile<Lot> Debout = new Pile<Lot>(); public readonly List<Lot> Lots = new List<Lot>();
            public readonly List<Rue> Departs = new List<Rue>(); public readonly List<(Rue, double)> Traverses = new List<(Rue, double)>(); public List<int> Maisons = new List<int>(), Gardees = new List<int>(); private readonly List<Rue> rues = new List<Rue>(); private int ouvertes;
            public Rue Rue(double demi) { if (ouvertes == rues.Count) rues.Add(new Rue()); Rue r = rues[ouvertes++]; r.Points.Clear(); r.Demi = demi; return r; }
            public void Vider() { Pieces.Clear(); Chemins.Clear(); Jardins.Clear(); Plants.Clear(); Fumees.Clear(); Prises.Vider(); Ponts.Vider(); Voies.Vider(); Debout.Vider(); Lots.Clear(); Departs.Clear(); Traverses.Clear(); ouvertes = 0; }
        }
        // Des cases qui se lisent sur place : celles d'une liste se copient à chaque lecture.
        private sealed class Pile<T> where T : struct {
            public T[] Cases = new T[64]; public int Nombre; public void Vider() => Nombre = 0;
            public void Poser(in T t) { if (Nombre == Cases.Length) Array.Resize(ref Cases, 2 * Nombre); Cases[Nombre++] = t; }
        }
        // Un point et ce qu'il tient autour de lui, en km.
        private struct Rond { public double X, Z, R; }
        [ThreadStatic] private static Etabli duFil;
        private Etabli etabli; private List<(int, Piece)> pieces; private List<Troncon> chemins; private List<Enclos> jardins; private List<Plant> plants; private List<(float, float, bool)> fumees; private Pile<Emprise> prises, ponts; private Pile<Rond> voies;
        private void Prendre(Etabli t) { t.Vider(); etabli = t; pieces = t.Pieces; chemins = t.Chemins; jardins = t.Jardins; plants = t.Plants; fumees = t.Fumees; prises = t.Prises; ponts = t.Ponts; voies = t.Voies; }
        private void Rendre() {
            Pieces = pieces.ToArray(); Chemins = chemins.ToArray(); Jardins = jardins.ToArray(); Plants = plants.ToArray(); Fumees = fumees.ToArray();
            etabli = null; pieces = null; chemins = null; jardins = null; plants = null; fumees = null; prises = ponts = null; voies = null; murs = null; batis = null; eau = null;
        }

        // Ce que le plan demande au sol : la distance d'un point à l'eau en km, négative dedans, et l'altitude en m avec sa pente.
        public delegate double Eau(double x, double z);
        public delegate double Sol(double x, double z, out double pente);

        // Le hasard de chaque chose d'un bourg ne tient qu'à elle : une rue de plus, une maison de moins, et les autres restent où elles sont.
        private const int LE_LIEU = 0, UNE_RUE = 1, AU_BORD = 10, LES_FAUBOURGS = 20, UNE_TRAVERSE = 30, LES_MAISONS = 200, LA_PLACE = 201, LES_MURS = 202, LES_JARDINS = 203, LE_MOULIN = 204, LES_ARBRES = 210;
        private void Semer(int quoi) { etat = (uint)(((cle * 256 + quoi) * 2654435761L + 97) & 0x7FFFFFFF) | 1u; for (int k = 0; k < 4; k++) Tirer(); }
        private double Tirer() { etat ^= etat << 13; etat ^= etat >> 17; etat ^= etat << 5; return (etat & 0xFFFFFF) / 16777216.0; }
        private double Tirer(double bas, double haut) => bas + (haut - bas) * Tirer();
        private int Parmi(IReadOnlyList<int> modeles) => modeles[(int)(Tirer() * modeles.Count)];
        private void Ajouter(int modele, double x, double z, double angle, double taille = 1, double lng = 1, bool brulee = false) {
            float graine = (float)Tirer(0.001, 1); pieces.Add((modele, new Piece { X = (float)x, Z = (float)z, Angle = (float)angle, Long = (float)lng, Taille = (float)taille, Numero = numero, Graine = brulee ? -graine : graine, Garde = TOUJOURS }));
        }
        private void Planter(double x, double z, int sorte, double taille) => plants.Add(new Plant { X = (float)x, Z = (float)z, Sorte = sorte, Taille = (float)taille, Numero = numero, Graine = (float)Tirer() });
        public static int FaconDe(double pluieM, double moyenneC) => pluieM < PLUIE_ARIDE_M ? ARIDE : moyenneC >= CHALEUR_DU_MIDI_C ? MIDI : moyenneC < FROID_DU_NORD_C ? NORD : TEMPERE;

        // ---------- Ce qui tient au sol ----------
        // Le rectangle qu'un bâtiment ou un enclos occupe : son milieu, le sens de sa façade, ses deux demi-côtés.
        private readonly struct Emprise {
            public readonly double X, Z, C, S, L, P; public Emprise(double x, double z, double angle, double demiLong, double demiLarge) { X = x; Z = z; C = Math.Cos(angle); S = Math.Sin(angle); L = demiLong; P = demiLarge; }
            private bool Separe(in Emprise b, double ux, double uz) => Math.Abs((b.X - X) * ux + (b.Z - Z) * uz) >= L * Math.Abs(C * ux + S * uz) + P * Math.Abs(C * uz - S * ux) + b.L * Math.Abs(b.C * ux + b.S * uz) + b.P * Math.Abs(b.C * uz - b.S * ux);
            public bool Touche(in Emprise b) { double dx = b.X - X, dz = b.Z - Z, r = L + P + b.L + b.P; return dx * dx + dz * dz < r * r && !(Separe(b, C, S) || Separe(b, -S, C) || Separe(b, b.C, b.S) || Separe(b, -b.S, b.C)); }
            public bool Contient(double x, double z, double marge) { double dx = x - X, dz = z - Z; return Math.Abs(C * dx + S * dz) < L + marge && Math.Abs(C * dz - S * dx) < P + marge; }
            public double Loin => Math.Sqrt(X * X + Z * Z) + Math.Sqrt(L * L + P * P);
        }
        private bool Sec(double x, double z, double marge) => eau(X + x, Z + z) >= marge;
        private bool Libre(in Emprise e, double marge = 0) {
            if (!Sec(e.X, e.Z, 0.1 + 0.8 * Math.Max(e.L, e.P)) || Prise(e)) return false; for (int k = 0; k < ponts.Nombre; k++) if (ponts.Cases[k].Touche(e)) return false;
            Rond[] v = voies.Cases; int n = voies.Nombre; for (int k = 0; k < n; k++) if (e.Contient(v[k].X, v[k].Z, 0.7 * v[k].R + marge)) return false; return true;
        }

        private bool Prise(in Emprise e) { Emprise[] p = prises.Cases; int n = prises.Nombre; for (int k = 0; k < n; k++) if (p[k].Touche(e)) return true; return false; }

        // ---------- Les rues ----------
        private sealed class Rue { public readonly List<(double x, double z, double a)> Points = new List<(double, double, double)>(); public double Demi; }
        // Une rue qui part de la place et s'incurve ; elle passe une rivière étroite sur un pont, et s'arrête devant une large.
        private Rue Partir(double axe, double loin, double demi) {
            Rue r = etabli.Rue(demi); double x = 0, z = 0, a = axe, courbe = Tirer(-0.09, 0.09), onde = Tirer(0, 6.28);
            for (double t = 0; t <= loin; t += PAS) {
                if (t > 0.3 && !Sec(x, z, 0.12)) {
                    double w = PAS; while (w < PONT_MAX_KM && !Sec(x + w * Math.Cos(a), z + w * Math.Sin(a), 0.12)) w += PAS; if (w >= PONT_MAX_KM) break;
                    // Les deux culées sont sur les rives.
                    int pont = batis.De(PieceDeBourg.Pont, Facon, w < 0.75 ? Rang.Bourg : Rang.Village)[0]; BatisDeCarte.Modele m = batis.Modeles[pont]; double lng = w + 0.12, mx = x + (w / 2 - 0.06) * Math.Cos(a), mz = z + (w / 2 - 0.06) * Math.Sin(a);
                    Ajouter(pont, mx, mz, a, 1, lng / (m.Largeur * M)); ponts.Poser(new Emprise(mx, mz, a, lng / 2, m.Profondeur * M / 2)); for (double s = 0; s < w; s += PAS) { r.Points.Add((x, z, a)); x += PAS * Math.Cos(a); z += PAS * Math.Sin(a); t += PAS; }
                }
                r.Points.Add((x, z, a)); x += PAS * Math.Cos(a); z += PAS * Math.Sin(a); a += (courbe + 0.17 * Math.Sin(0.8 * t + onde)) * PAS;
            }
            return r;
        }
        // Une rue de traverse, d'une rue qui part de la place à la suivante : elle quitte l'une à `a` km de la place, rejoint l'autre à `b`, et bombe plus ou moins
        // vers le dehors. L'eau l'arrête.
        private Rue Traverser(Rue de, Rue vers, double a, double b, double demi) {
            Rue r = etabli.Rue(demi); double bombe = 2 * Tirer(0.30, 1.0), coude = Tirer(-0.22, 0.22); int i = (int)(a / PAS), j = (int)(b / PAS); if (i >= de.Points.Count || j >= vers.Points.Count) return r;
            var (px, pz, _) = de.Points[i]; var (qx, qz, _) = vers.Points[j]; double mx = 0.5 * (px + qx), mz = 0.5 * (pz + qz), milieu = Math.Max(Math.Sqrt(mx * mx + mz * mz), 1e-6), pousse = 1 + bombe * Math.Max(0, 0.5 * (a + b) - milieu) / milieu, cx = mx * pousse + coude * (qx - px), cz = mz * pousse + coude * (qz - pz);
            int n = Math.Max(1, (int)Math.Ceiling((Math.Sqrt((cx - px) * (cx - px) + (cz - pz) * (cz - pz)) + Math.Sqrt((qx - cx) * (qx - cx) + (qz - cz) * (qz - cz))) * 0.94 / PAS));
            for (int k = 0; k <= n; k++) {
                double t = (double)k / n, u = 1 - t, x = u * u * px + 2 * u * t * cx + t * t * qx, z = u * u * pz + 2 * u * t * cz + t * t * qz, sens_ = Math.Atan2(u * (cz - pz) + t * (qz - cz), u * (cx - px) + t * (qx - cx));
                if (Sec(x, z, 0.12)) r.Points.Add((x, z, sens_)); else if (r.Points.Count > 0) break;
            }
            return r;
        }
        private void Ouvrir(Rue r, int de = 0, int jusque = int.MaxValue) { for (int k = de; k < r.Points.Count && k < jusque; k++) voies.Poser(new Rond { X = r.Points[k].x, Z = r.Points[k].z, R = r.Demi }); }
        // La trace d'une rue sur le sol : jusqu'où on la voit entière, puis où elle se perd dans l'herbe, en km.
        private void Paver(Rue r, double entiere, double perdue, int sorte, double depuis = 0) {
            const int UN_SUR = 2; float Voile(double t) => (float)Math.Min(1, Math.Max(0, (perdue - t) / Math.Max(1e-6, perdue - entiere)));
            for (int k = (int)(depuis / PAS); k + 1 < r.Points.Count; k += UN_SUR) {
                int s = Math.Min(k + UN_SUR, r.Points.Count - 1); double ta = k * PAS, tb = s * PAS; if (ta >= perdue) break; var a = r.Points[k]; var b = r.Points[s];
                chemins.Add(new Troncon { Ax = (float)a.x, Az = (float)a.z, Bx = (float)b.x, Bz = (float)b.z, TravAx = (float)-Math.Sin(a.a), TravAz = (float)Math.Cos(a.a), TravBx = (float)-Math.Sin(b.a), TravBz = (float)Math.Cos(b.a), LargeA = (float)r.Demi, LargeB = (float)r.Demi, VoileA = Voile(ta), VoileB = Voile(tb), Numero = numero, Sorte = sorte, DeA = (float)ta, DeB = (float)tb });
            }
        }
        // Une ruelle de terre ne se voit que là où des maisons la bordent.
        private void Longer(Rue r, Pile<Lot> debout) {
            const double PRES = 0.85; Rue bout = etabli.Rue(r.Demi); Lot[] l = debout.Cases; int n = debout.Nombre;
            for (int k = 0; k <= r.Points.Count; k++) {
                bool bordee = false; if (k < r.Points.Count) { var (x, z, _) = r.Points[k]; for (int q = 0; q < n && !bordee; q++) bordee = (l[q].X - x) * (l[q].X - x) + (l[q].Z - z) * (l[q].Z - z) < PRES * PRES; }
                if (bordee) { bout.Points.Add(r.Points[k]); continue; } if (bout.Points.Count > 4) Paver(bout, 1e3, 1e4, DE_TERRE); bout.Points.Clear();
            }
        }
        // Une place à bâtir au bord d'une rue : ce qu'il en coûte de s'y mettre, la maison qui s'y dresse et où.
        private struct Lot { public double Cout, X, Z, Angle, Taille; public int Modele; public Emprise Emprise; }
        // Les places à bâtir des deux côtés d'une rue, de `de` à `vers` km de son départ. `ecart` : ce que deux maisons laissent entre elles ; `recul` : ce qu'une façade laisse à la rue ; `quoi` : son hasard, et le suivant pour
        // l'autre côté. Ce qui s'y bâtit et ce qu'il en coûte tiennent aux km depuis la place : `la` pour toute la rue, ou, négatif, ceux de la rue elle-même.
        private void Lotir(int quoi, List<Lot> lots, Rue rue, double de, double vers, Func<double, IReadOnlyList<int>> maisons, Func<double, double> cout, (double bas, double haut) ecart, double recul, double la = -1) {
            for (int cote = -1; cote <= 1; cote += 2) {
                Semer(cote < 0 ? quoi : quoi + 1); double t = de + Tirer(0, 0.2), fin = Math.Min(vers, (rue.Points.Count - 1) * PAS);
                while (true) {
                    int modele = Parmi(maisons(la < 0 ? t : la)); BatisDeCarte.Modele m = batis.Modeles[modele]; double taille = Tirer(0.94, 1.1), l = m.Largeur * M * taille, p = m.Profondeur * M * taille, milieu = t + l / 2; if (milieu + l / 2 > fin) break;
                    var q = rue.Points[(int)(milieu / PAS)]; double d = rue.Demi + recul + p / 2, reste = milieu - (int)(milieu / PAS) * PAS, x = q.x + reste * Math.Cos(q.a) - cote * d * Math.Sin(q.a), z = q.z + reste * Math.Sin(q.a) + cote * d * Math.Cos(q.a), angle = q.a + (cote > 0 ? 0 : Math.PI);
                    double biais = Math.Sin(Math.Atan2(z, x) - sens); lots.Add(new Lot { Cout = cout(la < 0 ? milieu : la) * (1 + allonge * biais * biais), X = x, Z = z, Angle = angle, Taille = taille, Modele = modele, Emprise = new Emprise(x, z, angle, 0.48 * l, 0.48 * p) }); t += l + Tirer(ecart.bas, ecart.haut);
                }
            }
        }
        // Bâtit les moins chers de ces lots, tant qu'il reste des maisons ; rend celles qui n'ont pas trouvé de place.
        private int Batir(List<Lot> lots, int reste, bool brule, Pile<Lot> debout) {
            lots.Sort((a, b) => a.Cout.CompareTo(b.Cout));
            foreach (Lot lot in lots) {
                if (reste <= 0) break; if (!Libre(lot.Emprise)) continue;
                Ajouter(lot.Modele, lot.X, lot.Z, lot.Angle + Tirer(-0.035, 0.035), lot.Taille, 1, brule && Tirer() < 0.3); prises.Poser(lot.Emprise); debout.Poser(lot); reste--; Maisons++;
            }
            return reste;
        }

        // ---------- Le bourg ----------
        // `numero` : celui du lieu, 1 pour le premier ; `cle` : ce qui le nomme pour toujours, d'où vient son hasard.
        public static PlanDeBourg Dresser(LieuDuPaysage lieu, string culte, int facon, int numero, long cle, double x, double z, Eau eau, Sol sol, BatisDeCarte batis) {
            var b = new PlanDeBourg { Lieu = lieu, Facon = facon, numero = numero, batis = batis, eau = eau, cle = cle }; b.Prendre(duFil ??= new Etabli()); b.Semer(LE_LIEU);
            b.Asseoir(lieu, x, z, sol); b.Batir(lieu, culte, sol); b.Rendre(); return b;
        }
        // Au sec et sur du plat, au plus près de la place servie : ce qu'il en coûte de s'en écarter, d'être au bord de l'eau, d'être en pente.
        private void Asseoir(LieuDuPaysage lieu, double x, double z, Sol sol) {
            double voulu = lieu.Maisons > 24 ? 1.7 : 1.1, meilleur = double.MaxValue, ici = x, la = z;
            for (int k = 0; k <= 48; k++) {
                double r = k == 0 ? 0 : 0.9 * (1 + (k - 1) / 12), a = k * 2.39996, px = x + r * Math.Cos(a), pz = z + r * Math.Sin(a), d = eau(px, pz); sol(px, pz, out double pente);
                double cout = 0.32 * r + 2.2 * Math.Max(0, voulu - d) + 5 * Math.Min(pente, 0.5); if (cout < meilleur) { meilleur = cout; ici = px; la = pz; }
            }
            X = (float)ici; Z = (float)la;
        }
        private void Batir(LieuDuPaysage lieu, string culte, Sol sol) {
            bool ville = lieu.Sorte == PaysageLu.VILLE, bourg = lieu.Sorte == PaysageLu.BOURG, brule = Arrive(lieu, PaysageLu.INCENDIE); Rang rang = ville ? Rang.Ville : bourg ? Rang.Bourg : Rang.Village;
            // Les rues partent de la place : trois au hameau, cinq en ville ; dès qu'un lieu grossit, des traverses vont de l'une à l'autre, rang après rang.
            double tour = Tirer(0, 2 * Math.PI), coeur = ville ? 1.0 : bourg ? 0.6 : 0.28, demi = ville ? 0.12 : 0.10; bool ceint = ville || bourg || lieu.Maisons > MAISONS_D_UN_HAMEAU; int rues = ville ? 5 : bourg || ceint ? 4 : 3;
            sens = Tirer(0, Math.PI); allonge = ville ? Tirer(0.05, 0.3) : Tirer(0.25, 1.3);
            // Jusqu'où l'on cherche où bâtir : assez pour qu'il reste toujours plus de places que de maisons, même dans un bourg tout en long.
            double loin = coeur + 1.7 + 0.42 * Math.Sqrt(lieu.Maisons * (1 + 0.7 * allonge)) * (ville ? 0.75 : bourg ? 1.05 : 1.35), sentier = ville ? 5.5 : bourg ? 4.5 : 3.6;
            var axes = new double[rues]; List<Rue> departs = etabli.Departs; for (int k = 0; k < rues; k++) { Semer(UNE_RUE + k); axes[k] = tour + 2 * Math.PI * (k + Tirer(-0.17, 0.17)) / rues; Rue r = Partir(axes[k], loin + sentier, demi); departs.Add(r); Ouvrir(r, 0, (int)((loin + 2) / PAS)); }
            double entre = tour + Math.PI / rues; Semer(LA_PLACE);
            if (culte != null) {
                // Au bord de la place, le chœur au levant ; une mosquée regarde vers La Mecque, au sud-est.
                PieceDeBourg sorte = culte == PaysageLu.MUSULMANE ? PieceDeBourg.Mosquee : culte == PaysageLu.ORTHODOXE ? PieceDeBourg.Coupole : PieceDeBourg.Eglise; int modele = batis.De(sorte, Facon, rang)[0]; BatisDeCarte.Modele m = batis.Modeles[modele];
                double l = m.Largeur * M, p = m.Profondeur * M, d = 0.35 * coeur + 0.5 * Math.Sqrt(l * l + p * p), angle = -Math.PI / 2 + (sorte == PieceDeBourg.Mosquee ? -0.35 : 0) + Tirer(-0.2, 0.2); Ajouter(modele, d * Math.Cos(entre), d * Math.Sin(entre), angle); prises.Poser(new Emprise(d * Math.Cos(entre), d * Math.Sin(entre), angle, l / 2 + 0.06, p / 2 + 0.06));
            }
            if (ville || bourg) { double a = entre + Math.PI + Tirer(-0.3, 0.3), d = 0.62 * coeur + 0.12, x = d * Math.Cos(a), z = d * Math.Sin(a); var e = new Emprise(x, z, a, 0.27, 0.36); if (Libre(e)) { Ajouter(batis.De(PieceDeBourg.Halle, Facon, rang)[0], x, z, a); prises.Poser(e); } }
            Pile<Lot> debout = etabli.Debout; List<Lot> lots = etabli.Lots; IReadOnlyList<int> deVille = batis.De(PieceDeBourg.Maison, Facon, Rang.Ville), duPays = batis.De(PieceDeBourg.Maison, Facon, Rang.Village);
            IReadOnlyList<int> Maison(double t) => Tirer() < (ville ? 0.94 - 0.10 * t : bourg ? 0.85 - 0.22 * t : 0) ? deVille : duPays; (double, double) serrees = ville ? (0.0, 0.035) : bourg ? (0.0, 0.14) : (0.05, 0.32);
            // On bâtit au plus près de la place : passé la première traverse, une maison au bord de la route attend que les rues du dedans soient pleines.
            double premiere = coeur + (ville ? 1.32 : 1.40), pas = ville ? 1.36 : 1.5; Func<double, IReadOnlyList<int>> maison = Maison;
            Func<double, double> auBord = t => t + 0.45 * Math.Max(0, t - premiere) + Tirer(0, ville ? 0.5 : bourg ? 0.8 : 1.1), enTraverse = la => la + (ville ? -0.1 : 0.25) + Tirer(0, ville ? 0.7 : 1.1);
            for (int k = 0; k < rues; k++) Lotir(AU_BORD + 2 * k, lots, departs[k], coeur * 0.8, loin, maison, auBord, serrees, ville ? 0.02 : bourg ? 0.05 : 0.14);
            List<(Rue rue, double rayon)> traverses = etabli.Traverses;
            // La traverse d'après les dernières maisons a déjà sa place : le jour où le lieu grossit, aucune maison ne l'encombre.
            if (ceint) for (int rang_ = 0; premiere + (rang_ - 1) * pas < loin; rang_++) for (int k = 0; k < rues; k++) {
                int quoi = UNE_TRAVERSE + 3 * (rang_ * rues + k); Semer(quoi); double ici = premiere + rang_ * pas; Rue t = Traverser(departs[k], departs[(k + 1) % rues], ici + Tirer(-0.3, 0.3), ici + Tirer(-0.3, 0.3), demi * 0.85); if (t.Points.Count < 4) continue; Ouvrir(t); if (ici >= loin) continue; traverses.Add((t, ici));
                Lotir(quoi + 1, lots, t, 0, 1e3, maison, enTraverse, serrees, ville ? 0.02 : 0.08, ici);
            }
            Semer(LES_MAISONS);
            int dehors = ville ? Math.Max(2, lieu.Maisons / 8) : 0, reste = Batir(lots, lieu.Maisons - dehors, brule, debout) + dehors; double rayon = coeur + 0.3; for (int k = 0; k < prises.Nombre; k++) rayon = Math.Max(rayon, prises.Cases[k].Loin);
            double habite = 0; for (int k = 0; k < debout.Nombre; k++) { ref readonly Lot lot = ref debout.Cases[k]; habite = Math.Max(habite, Math.Sqrt(lot.X * lot.X + lot.Z * lot.Z)); } double porte = habite + 0.8;
            foreach (var (rue, r) in traverses) if (r < habite + 0.3) { if (ville) Paver(rue, 1e3, 1e4, PAVEE); else Longer(rue, debout); }
            if (ville) {
                // Hors des murs, les faubourgs s'étirent le long des routes.
                Semer(LES_MURS); porte = Enceindre(departs, tour, ref rayon); lots.Clear(); foreach (Rue r in departs) { Lotir(LES_FAUBOURGS + 2 * departs.IndexOf(r), lots, r, porte + 0.5, porte + 3.2, _ => duPays, t => t - porte + Tirer(0, 1.2), (0.05, 0.4), 0.1); Ouvrir(r, (int)(loin / PAS), (int)((porte + 3.2) / PAS)); } Batir(lots, reste, brule, debout);
            }
            foreach (Rue r in departs) { if (ville) Paver(r, 1e3, porte + 0.2, PAVEE); Paver(r, porte + 0.9, porte + sentier - 0.6, DE_TERRE, ville ? porte - 0.1 : 0); }
            jardins.Add(new Enclos { Angle = (float)tour, Long = (float)(2 * coeur + 0.5), Large = (float)(2 * coeur + 0.5), Sorte = PLACE, Numero = numero, Graine = ville ? 1 : 0 });
            double motif = rayon, est = 0, nord = 0; Coeur = (float)(ville ? rayon : Math.Min(rayon, habite + 0.45));
            if (lieu.Chateau) {
                // Sur le point le plus haut du tour du bourg où rien n'est bâti, sa porte vers lui.
                bool plats = Facon == ARIDE || Facon == MIDI; int modele = batis.De(plats ? PieceDeBourg.Casbah : PieceDeBourg.Chateau, Facon, rang)[0]; BatisDeCarte.Modele m = batis.Modeles[modele]; double cote = M * Math.Max(m.Largeur, m.Profondeur), d = rayon + 0.55 * cote + (ville ? 0.1 : 0.35), meilleur = double.MinValue, ou = tour;
                for (int k = 0; k < 18; k++) { double a = tour + 2 * Math.PI * k / 18, px = d * Math.Cos(a), pz = d * Math.Sin(a); if (!Sec(px, pz, 0.75 * cote)) continue; double h = sol(X + px, Z + pz, out double pente) - 900 * pente; foreach (double axe in axes) h -= 60 * Math.Max(0, 1 - Math.Abs(Math.IEEERemainder(a - axe, 2 * Math.PI)) / 0.35); if (Prise(new Emprise(px, pz, a - Math.PI / 2, 0.62 * cote, 0.62 * cote))) h -= PLACE_PRISE; if (h > meilleur) { meilleur = h; ou = a; } }
                double x = d * Math.Cos(ou), z = d * Math.Sin(ou), angle = ou - Math.PI / 2; Ajouter(modele, x, z, angle); prises.Poser(new Emprise(x, z, angle, 0.62 * cote, 0.62 * cote)); Butte = ((float)x, (float)z, (float)(0.62 * cote));
                Rue montee = etabli.Rue(0.09); double longue = d - 0.5 * cote; for (double t = 0; t <= longue; t += PAS) montee.Points.Add((t * Math.Cos(ou), t * Math.Sin(ou), ou)); Paver(montee, 1e3, 1e4, DE_TERRE, Math.Max(0, habite - 0.6)); Ouvrir(montee);
                double bord = d + 0.62 * cote; est = (bord - rayon) / 2 * Math.Cos(ou); nord = (bord - rayon) / 2 * Math.Sin(ou); motif = (bord + rayon) / 2; rayon = bord;
            }
            Semer(LES_JARDINS); Cultiver(debout, departs, ville, bourg, porte, sol);
            for (int f = 0; f < lieu.Etats.Count; f++) {
                string fait = lieu.Etats[f]; if (fait == PaysageLu.INCENDIE) for (int k = 0; k < 3; k++) { double a = Tirer(0, 2 * Math.PI), r = habite * Tirer(0.2, 0.7); fumees.Add(((float)(r * Math.Cos(a)), (float)(r * Math.Sin(a)), true)); }
                else if (fait == PaysageLu.CHANTIER) {
                    for (int k = 0; k < 24; k++) { double a = axes[0] + 0.5 + k * 2.4, d = porte + 0.6 + 0.12 * k; var e = new Emprise(d * Math.Cos(a), d * Math.Sin(a), a, 0.45, 0.45); if (!Libre(e)) continue; Ajouter(batis.De(PieceDeBourg.Grue, Facon, rang)[0], e.X, e.Z, Tirer(-0.5, 0.5)); prises.Poser(e); rayon = Math.Max(rayon, e.Loin); break; }
                }
                else if (fait == PaysageLu.SIEGE) {
                    // Le camp de l'assiégeant : des tentes en deux rangs, et ses engins tournés vers le bourg, là où un faubourg ne tient pas déjà la place.
                    IReadOnlyList<int> tentes = batis.De(PieceDeBourg.Tente, Facon, rang), engins = batis.De(PieceDeBourg.Engin, Facon, rang); double r = motif + 1.3, e0 = est, n0 = nord; int n = Math.Max(14, (int)(2 * Math.PI * r / 0.95));
                    for (int k = 0; k < n; k++) {
                        double a = tour + 2 * Math.PI * k / n, rr = r + (k % 2 == 0 ? 0 : 0.75) + Tirer(-0.15, 0.15), px = e0 + rr * Math.Cos(a), pz = n0 + rr * Math.Sin(a); if (!Sec(px, pz, 0.35)) continue;
                        if (k % 6 == 2) { px = e0 + (r - 0.55) * Math.Cos(a); pz = n0 + (r - 0.55) * Math.Sin(a); } if (Prise(new Emprise(px, pz, a, 0.24, 0.24))) continue;
                        if (k % 6 == 2) Ajouter(engins[0], px, pz, a + Math.PI, 0.9); else Ajouter(Parmi(tentes), px, pz, a + Math.PI / 2, Tirer(0.9, 1.25));
                        if (k % 7 == 3) fumees.Add(((float)(e0 + 1.05 * rr * Math.Cos(a)), (float)(n0 + 1.05 * rr * Math.Sin(a)), false));
                    }
                    motif = r + 1.3; rayon = Math.Sqrt(e0 * e0 + n0 * n0) + motif;
                }
            }
            Choisir(); Rayon = (float)rayon; Motif = ((float)est, (float)nord, (float)motif); Sud = 0.4f; foreach (var (modele, p) in pieces) { BatisDeCarte.Modele m = batis.Modeles[modele]; Sud = Math.Max(Sud, 0.5f * BatisDeCarte.KM_PAR_METRE * Math.Max(m.Largeur * p.Long, m.Profondeur) - p.Z); }
        }
        // Jusqu'à quel grossissement chaque maison se montre : à chaque cran, on garde les premières bâties, celles du cœur, qui ne se touchent pas une fois
        // grossies ; ce qui se voit à un cran se voyait au cran d'avant.
        private static readonly float[] CRANS = { 1.2f, 1.45f, 1.75f, 2.1f, 2.5f, 3f };
        private void Choisir() {
            List<int> maisons = etabli.Maisons, gardees = etabli.Gardees; Pile<Rond> fixes = etabli.Fixes, places = etabli.Places; maisons.Clear(); fixes.Vider();
            for (int k = 0; k < pieces.Count; k++) {
                var (modele, p) = pieces[k]; BatisDeCarte.Modele m = batis.Modeles[modele]; if (m.Sorte == PieceDeBourg.Maison || m.Sorte == PieceDeBourg.Grange) { maisons.Add(k); p.Garde = 1f; pieces[k] = (modele, p); }
                else if (m.Sorte != PieceDeBourg.Mur) fixes.Poser(new Rond { X = p.X, Z = p.Z, R = 0.5 * M * Math.Min(m.Largeur, m.Profondeur) });
            }
            foreach (float gros in CRANS) {
                gardees.Clear(); places.Vider(); for (int k = 0; k < fixes.Nombre; k++) { Rond f = fixes.Cases[k]; f.R *= 1 + 0.5 * (gros - 1); places.Poser(f); }
                foreach (int k in maisons) {
                    var (modele, p) = pieces[k]; BatisDeCarte.Modele m = batis.Modeles[modele]; double r = 0.42 * M * gros * Math.Sqrt(m.Largeur * m.Profondeur) * p.Taille; bool prise = false;
                    double x = p.X, z = p.Z; Rond[] ronds = places.Cases; int n = places.Nombre; for (int q = 0; q < n && !prise; q++) prise = (ronds[q].X - x) * (ronds[q].X - x) + (ronds[q].Z - z) * (ronds[q].Z - z) < (r + ronds[q].R) * (r + ronds[q].R);
                    if (prise) continue; places.Poser(new Rond { X = x, Z = z, R = r }); gardees.Add(k); p.Garde = gros; pieces[k] = (modele, p);
                }
                (maisons, gardees) = (gardees, maisons);
            }
        }
        // Les murs d'une ville suivent ses maisons du dehors : à chaque tour, ce que le bourg y occupe, et une marge. Une porte là où une rue les passe. Rend la distance de la dernière porte.
        private double Enceindre(List<Rue> rues, double tour, ref double rayon) {
            int n = Math.Min(Math.Max((int)Math.Round(2 * Math.PI * rayon / 1.9), 9), 24); var m = new double[n]; var pris = new List<(double r, double a)>(); double A(int k) => tour + 2 * Math.PI * k / n;
            for (int q = 0; q < prises.Nombre; q++) for (int i = -1; i <= 1; i += 2) for (int j = -1; j <= 1; j += 2) { ref readonly Emprise e = ref prises.Cases[q]; double x = e.X + i * e.L * e.C - j * e.P * e.S, z = e.Z + i * e.L * e.S + j * e.P * e.C; pris.Add((Math.Sqrt(x * x + z * z), Math.Atan2(z, x))); }
            for (int k = 0; k < n; k++) { m[k] = 1.4; foreach (var (r, a) in pris) if (Math.Abs(Math.IEEERemainder(a - A(k), 2 * Math.PI)) < 1.25 * Math.PI / n) m[k] = Math.Max(m[k], r); }
            for (int passe = 0; passe < 3; passe++) { var lisse = new double[n]; for (int k = 0; k < n; k++) lisse[k] = Math.Max(m[k], 0.5 * (m[(k + 1) % n] + m[(k + n - 1) % n])); m = lisse; } for (int k = 0; k < n; k++) m[k] += 0.42; murs = m; tourDesMurs = tour; rayon = 0; for (int k = 0; k < n; k++) rayon = Math.Max(rayon, m[k] + 0.2);
            int laTour = Parmi(batis.De(PieceDeBourg.Tour, Facon, Rang.Ville)), leMur = batis.De(PieceDeBourg.Mur, Facon, Rang.Ville)[0], laPorte = batis.De(PieceDeBourg.Porte, Facon, Rang.Ville)[0]; double module = batis.Modeles[leMur].Largeur * M, large = batis.Modeles[laPorte].Largeur * M, loin = 0; var rives = new List<(double x, double z, double angle)>();
            void Courir(double ax, double az, double bx, double bz) {
                double l = Math.Sqrt((bx - ax) * (bx - ax) + (bz - az) * (bz - az)), a = Math.Atan2(bz - az, bx - ax); if (l < 0.12) return; int morceaux = Math.Max(1, (int)Math.Round(l / module)); bool avant = true;
                for (int q = 0; q < morceaux; q++) {
                    double t = (q + 0.5) / morceaux, x = ax + t * (bx - ax), z = az + t * (bz - az); bool sec = Sec(x, z, 0.1); if (sec) Ajouter(leMur, x, z, a, 1, l / morceaux / module);
                    if (sec != avant) { double b = (sec ? q + 0.12 : q - 0.12) / morceaux; rives.Add((ax + b * (bx - ax), az + b * (bz - az), a)); } avant = sec;
                }
            }
            var portes = new List<(double x, double z)>(); var coins = new List<(double x, double z, double angle)>();
            for (int k = 0; k < n; k++) {
                int s = (k + 1) % n; double ax = m[k] * Math.Cos(A(k)), az = m[k] * Math.Sin(A(k)), bx = m[s] * Math.Cos(A(s)), bz = m[s] * Math.Sin(A(s)), dx = bx - ax, dz = bz - az, l = Math.Sqrt(dx * dx + dz * dz), angle = Math.Atan2(dz, dx), ou = -1; coins.Add((ax, az, angle));
                foreach (Rue rue in rues) for (int q = 0; q + 1 < rue.Points.Count && ou < 0; q++) {
                    var (px, pz, _) = rue.Points[q]; var (qx, qz, _) = rue.Points[q + 1]; double ux = qx - px, uz = qz - pz, det = dx * uz - dz * ux; if (Math.Abs(det) < 1e-9) continue;
                    double t = ((px - ax) * uz - (pz - az) * ux) / det, u = ((px - ax) * dz - (pz - az) * dx) / det; if (t < 0 || t > 1 || u < 0 || u > 1) continue; ou = l > large + 0.3 ? Math.Min(Math.Max(t, (0.5 * large + 0.15) / l), 1 - (0.5 * large + 0.15) / l) : 0.5; loin = Math.Max(loin, (q + u) * PAS);
                }
                double cx = ax + ou * dx, cz = az + ou * dz; if (ou < 0 || !Sec(cx, cz, 0.15)) { Courir(ax, az, bx, bz); continue; }
                double g = 0.43 * large / l; Ajouter(laPorte, cx, cz, angle); portes.Add((cx, cz)); Courir(ax, az, ax + (ou - g) * dx, az + (ou - g) * dz); Courir(ax + (ou + g) * dx, az + (ou + g) * dz, bx, bz);
            }
            var tours = new List<(double x, double z)>(portes); foreach (var (x, z, angle) in rives) if (!tours.Exists(t => (t.x - x) * (t.x - x) + (t.z - z) * (t.z - z) < 0.36)) { Ajouter(laTour, x, z, angle); tours.Add((x, z)); }
            foreach (var (x, z, angle) in coins) { if (!Sec(x, z, 0.15) || tours.Exists(t => (t.x - x) * (t.x - x) + (t.z - z) * (t.z - z) < TOURS_AU_PLUS_PRES_KM * TOURS_AU_PLUS_PRES_KM)) continue; Ajouter(laTour, x, z, angle); tours.Add((x, z)); }
            return Math.Max(loin, 1);
        }
        // Cette place est-elle en deçà des murs, à cette marge près ?
        private bool DansLesMurs(double x, double z, double marge) {
            if (murs == null) return false; int n = murs.Length; double pas = 2 * Math.PI / n, t = (Math.Atan2(z, x) - tourDesMurs) / pas; t -= Math.Floor(t / n) * n; int k = Math.Min((int)t, n - 1), s = (k + 1) % n; double a = (t - k) * pas;
            return Math.Sqrt(x * x + z * z) + marge < murs[k] * murs[s] * Math.Sin(pas) / Math.Max(murs[k] * Math.Sin(a) + murs[s] * Math.Sin(pas - a), 1e-9);
        }
        // Entre les dernières maisons et les murs, une ville garde des jardins, des vergers et des vignes, rangés comme les maisons voisines.
        private void Jardiner(Pile<Lot> debout, double porte) {
            if (murs == null || debout.Nombre == 0) return; bool aride = Facon == ARIDE, midi = Facon == MIDI;
            for (int k = 0; k < 420; k++) {
                double a = Tirer(0, 2 * Math.PI), d = (porte + 0.6) * Math.Sqrt(Tirer()), x = d * Math.Cos(a), z = d * Math.Sin(a), pres = double.MaxValue, angle = 0; if (!DansLesMurs(x, z, 0.36)) continue;
                for (int q = 0; q < debout.Nombre; q++) { ref readonly Lot l = ref debout.Cases[q]; double e2 = (l.X - x) * (l.X - x) + (l.Z - z) * (l.Z - z); if (e2 < pres) { pres = e2; angle = l.Angle; } }
                double lng = Tirer(0.34, 0.74), large = Tirer(0.24, 0.46); var e = new Emprise(x, z, angle, lng / 2, large / 2); if (!Libre(e, 0.02)) continue; prises.Poser(e); double quoi = Tirer(); int sorte = quoi < 0.46 ? POTAGER : quoi < 0.82 || aride ? VERGER : midi || Tirer() < 0.4 ? VIGNE : POTAGER;
                jardins.Add(new Enclos { X = (float)x, Z = (float)z, Angle = (float)angle, Long = (float)lng, Large = (float)large, Sorte = sorte, Numero = numero, Graine = (float)Tirer() }); if (sorte == VERGER) Verger(e, aride);
            }
        }
        private void Verger(in Emprise e, bool aride) {
            int nx = Math.Max(1, (int)(2 * e.L / 0.27)), nz = Math.Max(1, (int)(2 * e.P / 0.27));
            for (int i = 0; i < nx; i++) for (int j = 0; j < nz; j++) { double u = ((i + 0.5) / nx - 0.5) * 2 * e.L + Tirer(-0.03, 0.03), v = ((j + 0.5) / nz - 0.5) * 2 * e.P + Tirer(-0.03, 0.03); if (Tirer() < 0.9) Planter(e.X + u * e.C - v * e.S, e.Z + u * e.S + v * e.C, aride ? FIER : FRUITIER, Tirer(0.42, 0.6)); }
        }
        // Ce que les hommes font pousser autour de leurs maisons : jardins, vergers et vignes clos, arbres d'ombrage, granges, meules et moulins.
        private void Cultiver(Pile<Lot> debout, List<Rue> rues, bool ville, bool bourg, double porte, Sol sol) {
            bool aride = Facon == ARIDE, midi = Facon == MIDI; int granges = 0;
            for (int n = 0; n < debout.Nombre; n++) {
                Lot lot = debout.Cases[n]; double d = Math.Sqrt(lot.X * lot.X + lot.Z * lot.Z); bool auxChamps = !ville || d > porte - 0.2; if (Tirer() < (auxChamps ? 0.22 : 0.10)) fumees.Add(((float)lot.X, (float)lot.Z, false)); if (!auxChamps || Tirer() > (bourg ? 0.7 : 0.85)) continue;
                // Derrière la maison, à l'opposé de sa rue.
                double fx = -lot.Emprise.S, fz = lot.Emprise.C, l = 2 * lot.Emprise.L * Tirer(1.0, 1.35), p = Tirer(0.45, 0.85), recul = lot.Emprise.P + p / 2 + 0.05, x = lot.X + recul * fx, z = lot.Z + recul * fz, quoi = Tirer(); var e = new Emprise(x, z, lot.Angle, l / 2, p / 2); if (!Libre(e)) continue;
                if (quoi < 0.16 && granges < 1 + debout.Nombre / 6 && !aride) { int g = batis.De(PieceDeBourg.Grange, Facon, Rang.Village)[0]; BatisDeCarte.Modele m = batis.Modeles[g]; var ge = new Emprise(x + 0.1 * fx, z + 0.1 * fz, lot.Angle, m.Largeur * M / 2, m.Profondeur * M / 2); if (Libre(ge)) { granges++; Ajouter(g, ge.X, ge.Z, lot.Angle + (Tirer() < 0.5 ? 0 : Math.PI)); prises.Poser(ge); continue; } }
                int sorte = quoi < 0.55 ? POTAGER : quoi < 0.84 ? VERGER : midi || !aride && Tirer() < 0.3 ? VIGNE : COUR; prises.Poser(e); jardins.Add(new Enclos { X = (float)x, Z = (float)z, Angle = (float)lot.Angle, Long = (float)l, Large = (float)p, Sorte = sorte, Numero = numero, Graine = (float)Tirer() });
                if (sorte == VERGER) Verger(e, aride);
                else if (sorte == COUR && Tirer() < 0.6 && !aride) Ajouter(batis.De(PieceDeBourg.Meule, Facon, Rang.Village)[0], x + Tirer(-0.1, 0.1), z + Tirer(-0.1, 0.1), Tirer(0, 6.28), Tirer(0.8, 1.15));
                else if (Tirer() < 0.35) Planter(x + (l / 2 - 0.05) * lot.Emprise.C, z + (l / 2 - 0.05) * lot.Emprise.S, D_OMBRAGE, Tirer(0.6, 0.95));
            }
            if (ville) Jardiner(debout, porte);
            // Un tilleul sur la place ; de loin en loin, des arbres au bord des chemins.
            Semer(LES_ARBRES); if (!ville || Tirer() < 0.5) { double a = rues[0].Points.Count > 0 ? rues[0].Points[0].a + 0.8 : 0; Planter(0.14 * Math.Cos(a), 0.14 * Math.Sin(a), D_OMBRAGE, Tirer(0.8, 1.05)); }
            foreach (Rue r in rues) {
                Semer(LES_ARBRES + 1 + rues.IndexOf(r)); bool alignee = Tirer() < 0.55; for (int k = (int)((porte + 0.3) / PAS); k < r.Points.Count - 6; k += alignee ? 3 : 5) for (int cote = -1; cote <= 1; cote += 2) { if (Tirer() < (alignee ? 0.25 : 0.72)) continue; var (x, z, a) = r.Points[k]; double d = r.Demi + 0.12; x -= cote * d * Math.Sin(a); z += cote * d * Math.Cos(a); if (Sec(x, z, 0.1) && Libre(new Emprise(x, z, a, 0.04, 0.04))) Planter(x, z, alignee ? FIER : Tirer() < 0.4 ? D_OMBRAGE : BUISSON, Tirer(0.65, 1)); }
            }
            // Un moulin : sur la rivière si elle est là, sinon au vent des plaines.
            Semer(LE_MOULIN); if (aride) return; double pres = eau(X, Z); bool moulin = bourg || ville || Tirer() < 0.4; if (!moulin) return;
            if (pres < 3.2) for (int k = 0; k < 60; k++) {
                const double E = 0.05; double a = Tirer(0, 2 * Math.PI), d = Tirer(0.8, 3.4), x = d * Math.Cos(a), z = d * Math.Sin(a), ici = eau(X + x, Z + z); if (ici < 0.33 || ici > 0.46) continue; double gx = eau(X + x + E, Z + z) - ici, gz = eau(X + x, Z + z + E) - ici, angle = Math.Atan2(gz, gx) - Math.PI / 2;
                var e = new Emprise(x, z, angle, 0.24, 0.24); if (Prise(e)) continue; Ajouter(batis.De(PieceDeBourg.Moulin, Facon, Rang.Bourg)[0], x, z, angle + Math.PI); prises.Poser(e); return;
            }
            sol(X, Z, out double pente); if (midi || pente > 0.05) return;
            for (int k = 0; k < 20; k++) { double a = Tirer(0, 2 * Math.PI), d = porte + Tirer(0.7, 1.8), x = d * Math.Cos(a), z = d * Math.Sin(a); var e = new Emprise(x, z, 0, 0.32, 0.32); if (!Libre(e, 0.1)) continue; Ajouter(batis.De(PieceDeBourg.Moulin, Facon, Rang.Village)[0], x, z, Tirer(0.2, 0.9)); prises.Poser(e); return; }
        }
        private static bool Arrive(LieuDuPaysage lieu, string fait) { for (int k = 0; k < lieu.Etats.Count; k++) if (lieu.Etats[k] == fait) return true; return false; }

        // Les plans de tous les lieux du terrain, dans son ordre. Un lieu dont rien de bâti n'a changé garde le sien ; refaits en pleine partie, ils laissent les cœurs au jeu.
        public static PlanDeBourg[] Dresser(TerrainDeCarte terrain, CarteLue carte, EauxDeCarte eaux, PaysageLu paysage, BatisDeCarte batis, PlanDeBourg[] avant = null) {
            var plans = new PlanDeBourg[terrain.NombreDeLieux];
            double Eau(double x, double z) { double cote = terrain.CoteEn((float)x, (float)z); return terrain.LieuEn((float)x, (float)z) == 0 ? -cote : Math.Min(cote, Math.Min(eaux.AuCours(terrain, x, z), eaux.AuLac(terrain, x, z))); }
            double Sol(double x, double z, out double pente) { double h = terrain.Relief.Altitude(terrain.Origine.X + x * 1000, terrain.Origine.Y + z * 1000, out float est, out float nord); pente = Math.Sqrt(est * est + nord * nord); return h; }
            // L'altitude des lieux de chaque cellule : le climat servi est celui de leur milieu, et un hameau plus haut bâtit comme au froid.
            var hauteurs = new double[carte.Cellules.Count]; var fils = new ParallelOptions { MaxDegreeOfParallelism = avant == null ? -1 : CarteDessinee.FILS_EN_JEU }; Parallel.For(0, hauteurs.Length, fils, r => { CelluleDuPaysage c = paysage.De(carte.Cellules[r].CellId); if (c != null) foreach (LieuDuPaysage lieu in c.Lieux) hauteurs[r] += terrain.Relief.Altitude(lieu.Place.X, lieu.Place.Y) / c.Lieux.Count; });
            Parallel.For(0, plans.Length, fils, l => {
                CelluleDuPaysage cellule = paysage.De(carte.Cellules[terrain.CelluleDuLieu(l)].CellId); int rang = terrain.RangDuLieu(l); if (cellule == null || rang >= cellule.Lieux.Count) return;
                LieuDuPaysage lieu = cellule.Lieux[rang]; if (avant != null && avant[l] != null && Pareil(avant[l].Lieu, lieu)) { plans[l] = avant[l]; return; }
                double x = (lieu.Place.X - terrain.Origine.X) / 1000, z = (lieu.Place.Y - terrain.Origine.Y) / 1000, h = Sol(x, z, out _);
                plans[l] = Dresser(lieu, cellule.Culte, FaconDe(cellule.PluieMm / 1000.0, cellule.TemperatureMoyenneC - ClimatDeCarte.DEGRES_PAR_METRE * Math.Max(0, h - hauteurs[terrain.CelluleDuLieu(l)])), l + 1, cellule.CellId * 64 + rang, x, z, Eau, Sol, batis);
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
