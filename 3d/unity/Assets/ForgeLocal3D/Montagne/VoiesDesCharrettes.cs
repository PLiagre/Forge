using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Une charrette attelée, vue du dessus : l'essieu à l'origine, la bête devant, le meneur à la tête de la bête, à sa gauche. Ces mesures
    // sont celles des pièces de la famille `attelages`.
    public static class Attelage
    {
        public const float ROUE = 0.62f, VOIE = 0.86f;                    // le rayon d'une roue ; de l'essieu à son plan
        public const float TIMON = 2.3f;                                  // de l'essieu au milieu de la bête
        public const float DERRIERE = 1.25f, DEVANT = 3.85f, DEMI = 1.1f; // ce qu'il lui faut de libre : 2,2 m de large
        public static readonly float2 MENEUR = new float2(2.95f, 0.70f);  // où marche le meneur : devant l'essieu, et à gauche
        public static float2 Gauche(float2 sens) => new float2(-sens.y, sens.x);
        public static Emprise Emprise(float2 ou, float2 sens, float marge = 0) => new Emprise { origine = ou, sens = sens, bornes = new float4(-DERRIERE - marge, -DEMI - marge, DEVANT + marge, DEMI + marge) };
        // Ce qu'il y a d'un passant à elle, négatif s'il est dessous : la charrette et ses roues, puis la bête entre ses brancards, bien plus
        // étroite, et l'homme à sa gauche quand il la mène.
        const float COL = 1.35f, BETE = 0.62f;
        public static float Loin(float2 ou, float2 sens, float2 p, bool mene)
        {
            float2 q = p - ou; float x = math.dot(q, sens), z = math.dot(q, Gauche(sens)); float2 a = new float2(math.abs(x - (COL - DERRIERE) / 2) - (COL + DERRIERE) / 2, math.abs(z) - DEMI), b = new float2(math.abs(x - (DEVANT + COL) / 2) - (DEVANT - COL) / 2, mene && z > 0 ? z - DEMI : math.abs(z) - BETE);
            return math.min(math.length(math.max(a, 0)) + math.min(math.cmax(a), 0), math.length(math.max(b, 0)) + math.min(math.cmax(b), 0));
        }
    }

    // Un arrêt : où se tient l'essieu, et le sens où l'attelage regarde.
    public struct Quai { public float2 ou, sens; }

    // Ce que roule une charrette d'un quai à l'autre : son essieu tous les `PAS` mètres environ, qui avance toujours dans le sens de la
    // caisse, et l'heure où il y passe. Ses roues ne glissent pas : l'une et l'autre roulent ce que la charrette avance de leur côté.
    public sealed class Roulage
    {
        public const float PAS = 0.25f, ALLURE = 1.25f, ELAN = 0.45f; // le pas des points ; ce que marche la bête, m/s ; ce qu'elle gagne ou perd par seconde
        public float3[] ou, meneur; public float2[] sens; public float[] gauche, droite, temps, vitesse, marche, foulees; // l'essieu, et la place du meneur ; le sens de la caisse ; ce qu'a roulé chaque roue ; à quelle seconde ; à quelle allure ; ce qu'a marché le meneur, en mètres, et la bête, en foulées
        public float Longueur, Duree;

        // Le rang du point d'où l'on vient après `t` secondes, et ce qu'on a fait du pas qui suit.
        public int Rang(float t, out float part)
        {
            t = math.clamp(t, 0, Duree); int a = 0, b = temps.Length - 1; while (b - a > 1) { int m = (a + b) / 2; if (temps[m] <= t) a = m; else b = m; }
            // Entre deux points l'allure change d'un trait : on part doucement et l'on s'arrête de même.
            float d = temps[a + 1] - temps[a], u = d <= 0 ? 0 : (t - temps[a]) / d, v0 = vitesse[a], v1 = vitesse[a + 1]; part = math.saturate(u * (2 * v0 + (v1 - v0) * u) / math.max(1e-4f, v0 + v1)); return a;
        }
        public float2 Ou(float t, out float2 cap) { int i = Rang(t, out float u); cap = math.normalize(math.lerp(sens[i], sens[i + 1], u)); return Essieu(i, u); }
        // L'essieu entre le point `i` et le suivant : il part dans le sens de la caisse et arrive dans le sien, sinon ses roues riperaient dans un tour.
        public float2 Essieu(int i, float u) { float2 a = ou[i].xz, b = ou[i + 1].xz; float v = 1 - u; return a * (v * v * (1 + 2 * u)) + b * (u * u * (3 - 2 * u)) + (sens[i] * (v * v * u) - sens[i + 1] * (u * u * v)) * math.distance(a, b); }
        // Le meneur : sa place, vers où il marche, et ce qu'il a marché. Dans un tour il fait le tour de la charrette, et va de côté plutôt que de
        // tourner le dos à sa bête ou de lui entrer dans l'encolure ; à l'arrêt il regarde devant lui.
        public float3 Meneur(float t, out float2 vers, out float fait)
        {
            int i = Rang(t, out float u); float2 Vers(int k) => PresDElle(math.normalizesafe(meneur[math.min(k + 3, meneur.Length - 1)].xz - meneur[math.max(k - 3, 0)].xz, sens[k]), sens[k]); vers = math.normalizesafe(math.lerp(Vers(i), Vers(i + 1), u), sens[i]); fait = math.lerp(marche[i], marche[i + 1], u); return math.lerp(meneur[i], meneur[i + 1], u);
        }
        const float ECARTE = 0.96f, TOURNE_VERS = 0.38f; // en radians, de combien il se détourne de sa bête, et de combien il se tourne vers elle
        static float2 PresDElle(float2 vers, float2 sens) { float2 g = Attelage.Gauche(sens); math.sincos(math.clamp(math.atan2(math.dot(vers, g), math.dot(vers, sens)), -TOURNE_VERS, ECARTE), out float s, out float c); return sens * c + g * s; }
        // Le corps de la bête quand elle en est à la foulée `f` : le milieu de son tronc, au sol, et son sens.
        public float2 Bete(float f, out float2 cap)
        {
            int a = 0, b = foulees.Length - 1; f = math.clamp(f, 0, foulees[b]); while (b - a > 1) { int m = (a + b) / 2; if (foulees[m] <= f) a = m; else b = m; } float u = math.saturate((f - foulees[a]) / math.max(1e-5f, foulees[a + 1] - foulees[a])); cap = math.normalize(math.lerp(sens[a], sens[a + 1], u)); return Essieu(a, u) + cap * Attelage.TIMON;
        }
    }

    // Par où passe une charrette. Elle est longue, elle n'avance que devant elle, et tourne au large : on cherche pour elle, dans la grille
    // des passants, une suite d'arcs où sa caisse, sa bête et son meneur ne touchent ni mur, ni étal, ni personne qui se tient là.
    public sealed partial class VoiesDeLaCite
    {
        const float ETROIT = 0.75f, FROLE = 0.05f, TOURNE = 0.11f; const int ESSAIS = 4, LOURD = 44; // la place qu'il faut à l'essieu ; ce qu'on garde de plus en cherchant ; de combien elle tourne d'un regard à l'autre
        // Les arcs qu'elle roule : l'inverse du rayon, à gauche puis à droite, et les mètres qu'elle y avance d'une traite. Au plus court elle
        // tourne presque sur sa roue de dedans, la bête faisant le tour ; plus un arc est court, plus il coûte.
        static readonly (float braque, float avance)[] ARCS = { (0f, 1.5f), (0.07f, 1.5f), (-0.07f, 1.5f), (0.16f, 1.5f), (-0.16f, 1.5f), (0.3f, 1.4f), (-0.3f, 1.4f), (0.6f, 1.2f), (-0.6f, 1.2f), (0.9f, 1.1f), (-0.9f, 1.1f) };
        const float MAILLE = 1, REGARD = 0.3f; const int CAPS = 24, BORNE = 60000; // deux endroits d'un même mètre de sol, tournés de même à un vingt-quatrième de tour près, n'en font qu'un ; tous les combien de mètres on regarde si elle tient ; après combien d'arcs on renonce
        const float PRESSE = 1.5f; // de combien l'on préfère ce qui rapproche du but
        LieuxDeLaCite.Carreaux arretent; int[] lourds, large; float[] loins; float2[] grandes; // de chaque case à ce qui arrête une charrette, au plus `VU` mètres ; le sens de la grande rue qui passe là, nul ailleurs

        // `murs` : ce qu'elle ne touche pas. `groupes` : où l'on s'arrête causer ; elle passe ailleurs quand elle le peut. `voies` : les
        // grandes rues, et le bout des routes : de là, on va partout.
        internal void OuvrirAuxCharrettes(List<Emprise> murs, IEnumerable<float2> groupes, IEnumerable<(float2 a, float2 b)> voies)
        {
            arretent = new LieuxDeLaCite.Carreaux(murs, 0); loins = new float[cases.Length]; for (int k = 0; k < loins.Length; k++) loins[k] = VU; foreach (var m in murs) { m.Bords(out float2 bas, out float2 haut); Cases(bas - VU, haut + VU, (k, p) => { int c = rangs[k]; if (c >= 0) loins[c] = math.min(loins[c], m.Distance(p)); }); }
            lourds = new int[cases.Length]; for (int k = 0; k < cases.Length; k++) lourds[k] = aises[k] < ETROIT ? 0 : 10 + (int)math.round(20 * math.saturate((1.35f - aises[k]) / 0.6f));
            foreach (var g in groupes) for (int j = -3; j <= 3; j++) for (int i = -3; i <= 3; i++) { int c = i * i + j * j > 10 ? -1 : Case(g + new float2(i, j) * PAS); if (c >= 0 && lourds[c] > 0) lourds[c] = math.min(LOURD, lourds[c] + 24); }
            grandes = new float2[cases.Length]; var sources = new List<(int, int)>(); foreach (var (a, b) in voies) { float2 d = math.normalizesafe(b - a); int n = math.max(1, (int)math.ceil(math.distance(a, b) / 0.4f)); for (int k = 0; k <= n; k++) { int c = Case(math.lerp(a, b, k / (float)n)); if (c >= 0 && lourds[c] > 0 && math.all(grandes[c] == 0)) { grandes[c] = d; sources.Add((c, 0)); } } }
            if (!brouillons.TryTake(out var br)) br = new Brouillon(cases.Length); Repandre(br, sources, lourds); large = (int[])br.d.Clone(); brouillons.Add(br);
        }

        // Les pas de la ville : ce qu'on marche sur chaque case en allant de chacune de ces portes à chacun de ces buts.
        int[] pas; int trajets;
        internal void Frequenter(IReadOnlyList<Champ> buts, IEnumerable<float2> portes)
        {
            var departs = portes.Select(p => Pres(p, 3)).Where(c => c >= 0).ToArray(); var tous = new int[cases.Length];
            Parallel.ForEach(buts.Where(b => b != null), new ParallelOptions { MaxDegreeOfParallelism = math.max(1, Environment.ProcessorCount / 2) }, () => new int[cases.Length], (but, _, la) =>
            {
                foreach (int d in departs) for (int c = d, n = 0; c != but.but && n < cases.Length; n++) { int w = but.Vers(c); if (w == NULLE) break; la[c]++; c = voisins[c * 8 + w]; } return la;
            }, la => { lock (tous) for (int k = 0; k < tous.Length; k++) tous[k] += la[k]; }); pas = tous; trajets = math.max(1, buts.Count * departs.Length);
        }
        // Ce que l'un de ces trajets marche dans une emprise, en moyenne et en mètres.
        internal float Foule(Emprise e) { long n = 0; e.Bords(out float2 bas, out float2 haut); Cases(bas, haut, (k, p) => { int c = rangs[k]; if (c >= 0 && e.Distance(p) <= 0) n += pas[c]; }); return n * PAS / trajets; }

        // Vrai si l'attelage tient là : ses roues, sa bête et son meneur ont du sol, et rien ne dépasse dans ce qu'il occupe. Trois ronds le
        // couvrent : quand rien n'en approche, on n'y regarde pas de plus près.
        const float VU = 2, ROND = 1.45f, COIN = 0.36f; static readonly float DEDANS = Attelage.DEMI - COIN;
        public bool Tient(float2 ou, float2 sens, float marge = 0)
        {
            float2 g = Attelage.Gauche(sens); int a = Case(ou); if (a < 0 || loins[a] < DEDANS || Case(ou + g * Attelage.VOIE) < 0 || Case(ou - g * Attelage.VOIE) < 0) return false; int c = Case(ou + sens * Attelage.TIMON); if (c < 0 || Case(ou + sens * Attelage.MENEUR.x + g * Attelage.MENEUR.y) < 0) return false;
            int d = Case(ou - sens * 0.4f), e = Case(ou + sens * 1.3f), f = Case(ou + sens * 3f); if (d >= 0 && e >= 0 && f >= 0 && math.min(loins[d], math.min(loins[e], loins[f])) > ROND + COIN + marge) return true;
            return !arretent.Touche(Attelage.Emprise(ou, sens, marge));
        }

        // Une file où l'on prend toujours le moins cher.
        sealed class Tas
        {
            float[] cle = new float[1024]; int[] rang = new int[1024]; public int Nombre;
            public void Mettre(float f, int r)
            {
                if (Nombre == cle.Length) { Array.Resize(ref cle, Nombre * 2); Array.Resize(ref rang, Nombre * 2); } int k = Nombre++;
                while (k > 0 && cle[(k - 1) / 2] > f) { cle[k] = cle[(k - 1) / 2]; rang[k] = rang[(k - 1) / 2]; k = (k - 1) / 2; } cle[k] = f; rang[k] = r;
            }
            public int Prendre()
            {
                int r = rang[0]; float f = cle[--Nombre]; int q = rang[Nombre], k = 0;
                while (true) { int e = 2 * k + 1; if (e >= Nombre) break; if (e + 1 < Nombre && cle[e + 1] < cle[e]) e++; if (cle[e] >= f) break; cle[k] = cle[e]; rang[k] = rang[e]; k = e; }
                if (Nombre > 0) { cle[k] = f; rang[k] = q; } return r;
            }
        }
        struct Arc { public float2 ou; public float cap, cout, braque, avance; public int pere; }
        static float2 Sens(float cap) { math.sincos(cap, out float s, out float c); return new float2(c, s); }
        long Etat(in Arc a) { float t = a.cap / (2 * math.PI); int2 c = (int2)math.floor((a.ou - coin) / MAILLE); return ((long)c.y * 8192 + c.x) * 64 + (int)((t - math.floor(t)) * CAPS) % CAPS; }
        static Arc Avancer(in Arc a, float braque, float avance) { float tour = braque * avance; return new Arc { ou = a.ou + Sens(a.cap + tour / 2) * (avance * (1 - tour * tour / 24)), cap = a.cap + tour, braque = braque, avance = avance }; }

        // Tout ce qu'elle peut rouler depuis `de`, du plus prometteur au moins bon d'après `reste`, la distance de chaque case à ce qu'on
        // cherche. `temps` : 1 en avant, −1 pour remonter d'où l'on vient. S'arrête au premier endroit que `la` reconnaît, dont elle rend le
        // rang dans `arcs` ; −1 si rien n'y mène.
        int Chercher(Quai de, int temps, int[] reste, List<Arc> arcs, Func<int, bool> la)
        {
            int c0 = Case(de.ou); if (c0 < 0 || reste[c0] == int.MaxValue) return -1; arcs.Clear(); arcs.Add(new Arc { ou = de.ou, cap = math.atan2(de.sens.y, de.sens.x), pere = -1 }); var clos = new HashSet<long>(); var tas = new Tas(); tas.Mettre(0, 0);
            while (tas.Nombre > 0 && arcs.Count < BORNE)
            {
                int k = tas.Prendre(); var a = arcs[k]; if (!clos.Add(Etat(a))) continue; if (la(k)) return k;
                foreach (var (braque, avance) in ARCS)
                {
                    var n = Avancer(a, braque, avance * temps); int c = Case(n.ou); if (c < 0 || lourds[c] == 0 || reste[c] == int.MaxValue || clos.Contains(Etat(n))) continue;
                    // Dans un tour, la tête de la bête balaie large : on y regarde de plus près.
                    bool libre = Tient(n.ou, Sens(n.cap), FROLE); int pas = (int)math.ceil(avance * math.max(1 / REGARD, math.abs(braque) / TOURNE)); for (int i = 1; i < pas && libre; i++) { var ici = Avancer(a, braque, avance * temps * i / pas); int d = Case(ici.ou); libre = d >= 0 && lourds[d] > 0 && Tient(ici.ou, Sens(ici.cap), FROLE); } if (!libre) continue;
                    float raide = math.abs(braque) / 0.3f; n.cout = a.cout + avance * lourds[c] / 10f * (1 + raide * raide) + 0.35f * math.abs(braque - a.braque) / 0.3f; n.pere = k; arcs.Add(n); tas.Mettre(n.cout + PRESSE * reste[c] * PAS / LIGNE, arcs.Count - 1);
                }
            }
            return -1;
        }

        // Vrai si l'on repart de là vers une grande rue, et si l'on y vient de même : une impasse, une allée entre deux étals la
        // retiendraient.
        public bool Passe(Quai q) => Gagne(q, 1) && Gagne(q, -1);
        bool Gagne(Quai q, int temps)
        {
            const float LOIN = 18; var arcs = new List<Arc>(2048); return Chercher(q, temps, large, arcs, k => { float2 d = grandes[Case(arcs[k].ou)]; return math.any(d != 0) && math.abs(math.dot(d, Sens(arcs[k].cap))) > 0.85f && math.distancesq(arcs[k].ou, q.ou) > LOIN * LOIN; }) >= 0;
        }

        // De quoi aller d'un quai à l'un de ceux-là, à bon compte : chacun a son prix, en mètres. `choisi` : le rang de celui où elle arrive,
        // −1 si aucune suite d'arcs ne mène à l'un d'eux. `lance` : elle roule déjà au départ ; `file` : elle passe à l'arrivée sans s'y
        // arrêter, à quelques pas près.
        public Roulage Rouler(Quai de, IReadOnlyList<(Quai quai, float prix)> vers, out int choisi, bool lance = false, bool file = false)
        {
            const float PRES = 10, PASSE = 3; choisi = -1; var sources = new List<(int, int)>(); for (int k = 0; k < vers.Count; k++) { int c = Case(vers[k].quai.ou); if (c >= 0 && lourds[c] > 0 && Tient(vers[k].quai.ou, vers[k].quai.sens)) sources.Add((c, (int)(vers[k].prix / PAS * LIGNE))); }
            sources.Sort((x, y) => x.Item2.CompareTo(y.Item2)); if (sources.Count == 0) return null; if (!brouillons.TryTake(out var b)) b = new Brouillon(cases.Length); Repandre(b, sources, lourds); var arcs = new List<Arc>(8192); Roulage trouve = null; int rang = -1, essais = 0;
            Chercher(de, 1, b.d, arcs, k =>
            {
                float2 ou = arcs[k].ou, sens = Sens(arcs[k].cap); if (file) { if (math.distancesq(ou, vers[0].quai.ou) > PASSE * PASSE || math.dot(sens, vers[0].quai.sens) < 0.94f) return false; essais++; trouve = Suivre(arcs, k, new List<(float2, float2)>(), lance, file); rang = 0; return trouve != null || essais >= ESSAIS; }
                for (int q = 0; q < vers.Count; q++) if (math.distancesq(ou, vers[q].quai.ou) < PRES * PRES && Accoster(ou, sens, vers[q].quai) is List<(float2, float2)> fin) { trouve = Suivre(arcs, k, fin, lance, file); if (trouve != null) { rang = q; return true; } if (++essais >= ESSAIS) return true; }
                return false;
            });
            brouillons.Add(b); choisi = rang; return trouve;
        }

        // La courbe qui finit exactement au quai, et son sens en chaque point ; nulle s'il est derrière, si elle tourne trop court ou si elle
        // touche quelque chose.
        List<(float2 ou, float2 sens)> Accoster(float2 ou, float2 sens, Quai q)
        {
            const float SERRE = 0.45f; float2 e = q.ou - ou; float l = math.length(e); if (l < 1.5f || math.dot(e, sens) < 0.5f * l || math.dot(e, q.sens) < 0.5f * l || math.dot(sens, q.sens) < 0) return null;
            int n = (int)math.ceil(l / Roulage.PAS); var p = new List<(float2, float2)>(n + 1);
            for (int k = 0; k <= n; k++) { float2 ici = Courbe(ou, sens * l, q.ou, q.sens * l, k / (float)n, out float2 vers, out float raide); if (raide > SERRE || !Tient(ici, vers, k == n ? 0 : FROLE)) return null; p.Add((ici, vers)); }
            return p;
        }
        // La courbe qui part de `a` dans l'axe de `u` et finit en `b` dans l'axe de `v` : par où elle passe à la part `t`, vers où, et de
        // combien elle tourne par mètre.
        static float2 Courbe(float2 a, float2 u, float2 b, float2 v, float t, out float2 vers, out float raide)
        {
            float t2 = t * t, t3 = t2 * t; float2 d = (a - b) * (6 * t2 - 6 * t) + u * (3 * t2 - 4 * t + 1) + v * (3 * t2 - 2 * t), c = (a - b) * (12 * t - 6) + u * (6 * t - 4) + v * (6 * t - 2); float m = math.max(1e-3f, math.length(d)); vers = d / m; raide = math.abs(d.x * c.y - d.y * c.x) / (m * m * m);
            return a * (2 * t3 - 3 * t2 + 1) + b * (3 * t2 - 2 * t3) + u * (t3 - 2 * t2 + t) + v * (t3 - t2);
        }

        // Des arcs trouvés au trajet qu'on roule : des points serrés, puis adoucis partout où la place le permet. Nul s'ils touchent quelque
        // chose entre deux des points où l'on a regardé.
        Roulage Suivre(List<Arc> arcs, int dernier, List<(float2 ou, float2 sens)> fin, bool lance, bool file)
        {
            var suite = new List<int>(); for (int k = dernier; k >= 0; k = arcs[k].pere) suite.Add(k); suite.Reverse(); var brut = new List<(float2 ou, float2 sens)> { (arcs[0].ou, Sens(arcs[0].cap)) };
            for (int i = 1; i < suite.Count; i++) { var a = arcs[suite[i]]; int n = (int)math.ceil(a.avance / Roulage.PAS); for (int k = 1; k <= n; k++) { var ici = Avancer(arcs[suite[i - 1]], a.braque, a.avance * k / n); brut.Add((ici.ou, Sens(ici.cap))); } } for (int k = 1; k < fin.Count; k++) brut.Add(fin[k]);
            Serrer(brut, Roulage.PAS, out var p, out var s); Lisser(ref p, ref s); for (int i = 0; i < p.Length; i++) if (!Tient(p[i], s[i])) return null; return Mesurer(p, s, lance, file);
        }

        // Les mêmes, à pas égaux.
        static void Serrer(List<(float2 ou, float2 sens)> p, float pas, out float2[] ou, out float2[] sens)
        {
            var fait = new float[p.Count]; for (int i = 1; i < p.Count; i++) fait[i] = fait[i - 1] + math.distance(p[i - 1].ou, p[i].ou); float l = fait[p.Count - 1]; int n = math.max(2, (int)math.round(l / pas)), k = 1; ou = new float2[n + 1]; sens = new float2[n + 1];
            for (int i = 0; i <= n; i++) { float d = l * i / n; while (k + 1 < p.Count && fait[k] < d) k++; float t = math.saturate((d - fait[k - 1]) / math.max(1e-5f, fait[k] - fait[k - 1])); ou[i] = math.lerp(p[k - 1].ou, p[k].ou, t); sens[i] = math.normalize(math.lerp(p[k - 1].sens, p[k].sens, t)); }
        }
        // Ce dont le trajet tourne en chacun de ses points, par mètre.
        static float[] Braques(float2[] p)
        {
            var r = new float[p.Length]; for (int i = 1; i + 1 < p.Length; i++) { float2 a = p[i] - p[i - 1], b = p[i + 1] - p[i]; r[i] = math.abs(math.atan2(a.x * b.y - a.y * b.x, math.dot(a, b))) * 2 / math.max(1e-4f, math.length(a) + math.length(b)); } return r;
        }
        // Chaque point va vers la moyenne de ses voisins, de plus en plus proches : une longue rue se roule tout droit, un angle serré garde
        // le tour qu'il lui faut. Ce qui toucherait quelque chose, ou tournerait plus court qu'avant, reste où il était.
        void Lisser(ref float2[] p, ref float2[] s)
        {
            int n = p.Length; var avant = Braques(p); var permis = new float[n]; for (int i = 0; i < n; i++) { float m = 0.12f; for (int j = math.max(0, i - 6); j <= math.min(n - 1, i + 6); j++) m = math.max(m, avant[j]); permis[i] = m * 1.05f; }
            foreach (float metres in new[] { 4.2f, 2.4f, 1.4f, 0.7f })
            {
                int w = math.max(1, (int)math.round(metres / Roulage.PAS)); var poids = new float[n]; for (int i = 0; i < n; i++) poids[i] = math.saturate(math.min(i, n - 1 - i) / (float)w); var m = Moyenne(Moyenne(p, w, s[0], s[n - 1]), w, s[0], s[n - 1]);
                for (int essai = 0; essai < 8; essai++)
                {
                    var q = new float2[n]; var t = (float2[])s.Clone(); for (int i = 0; i < n; i++) q[i] = math.lerp(p[i], m[i], poids[i]); for (int i = 1; i + 1 < n; i++) if (poids[i - 1] + poids[i] + poids[i + 1] > 0) t[i] = math.normalizesafe(math.lerp(s[i], math.normalizesafe(q[i + 1] - q[i - 1], s[i]), math.saturate(5 * poids[i])), s[i]);
                    var tourne = Braques(q); bool juste = true;
                    for (int i = 0; i < n; i++) if (poids[i] > 0 && (tourne[i] > permis[i] || !Tient(q[i], t[i]))) { juste = false; int r = (int)(w * (1 + 0.5f * essai)); for (int j = math.max(0, i - 2 * r); j <= math.min(n - 1, i + 2 * r); j++) poids[j] = essai > 5 && math.abs(j - i) <= r ? 0 : math.min(poids[j], math.smoothstep(0, 1, math.saturate((math.abs(j - i) - 1) / (2f * r)))); }
                    if (juste) { p = q; s = t; break; }
                }
            }
            // La caisse regarde où elle va : ses roues ne ripent pas.
            var droit = (float2[])s.Clone(); for (int i = 1; i + 1 < n; i++) { float2 d = math.normalizesafe(p[i + 1] - p[i - 1], s[i]); if (Tient(p[i], d)) droit[i] = d; } s = droit;
            // Au départ comme à l'arrivée, elle roule dans l'axe où elle se tient : ses premiers pas s'y courbent au lieu d'y biaiser.
            for (int bout = 0; bout < 2; bout++) foreach (int m in new[] { 8, 12, 16, 6, 4 }) if (m < n - 1 && Courber(p, s, bout == 1, m)) break;
            Redresser(p, s);
        }
        // Là où la place manque pour regarder où elle va, chaque pas de travers se partage entre ses deux bouts, et de proche en proche il se
        // perd le long de la rue.
        void Redresser(float2[] p, float2[] s)
        {
            const float BIAIS = 0.015f; int n = p.Length; for (int tour = 0; tour < 60; tour++)
            {
                bool juste = true; for (int i = 0; i + 1 < n; i++)
                {
                    float2 g = Attelage.Gauche(math.normalizesafe(s[i] + s[i + 1], s[i])); float e = math.dot(p[i + 1] - p[i], g); if (math.abs(e) < BIAIS * Roulage.PAS) continue; juste = false; float2 a = p[i] + g * (e / 2), b = p[i + 1] - g * (e / 2); if (i > 0 && Tient(a, s[i])) p[i] = a; if (i + 2 < n && Tient(b, s[i + 1])) p[i + 1] = b;
                    foreach (int k in new[] { i, i + 1 }) if (k > 0 && k + 1 < n) { float2 d = math.normalizesafe(s[k] + math.normalizesafe(p[k + 1] - p[k - 1], s[k]), s[k]); if (Tient(p[k], d)) s[k] = d; }
                }
                if (juste) break;
            }
        }
        // Ses `m` premiers pas, ou ses derniers, en une seule courbe ; faux, et rien ne change, si elle y tournait trop court ou touchait quelque chose.
        bool Courber(float2[] p, float2[] s, bool fin, int m)
        {
            const float COURT = 0.9f; int De(int i) => fin ? p.Length - 1 - i : i; float e = fin ? -1 : 1, l = 0; for (int i = 0; i < m; i++) l += math.distance(p[De(i)], p[De(i + 1)]); var ou = new float2[m]; var sens = new float2[m];
            for (int i = 1; i < m; i++) { ou[i] = Courbe(p[De(0)], s[De(0)] * (e * l), p[De(m)], s[De(m)] * (e * l), i / (float)m, out float2 vers, out float raide); sens[i] = vers * e; if (raide > COURT || !Tient(ou[i], sens[i])) return false; }
            for (int i = 1; i < m; i++) { p[De(i)] = ou[i]; s[De(i)] = sens[i]; } return true;
        }
        static float2[] Moyenne(float2[] p, int w, float2 debut, float2 fin)
        {
            int n = p.Length; var r = new float2[n]; float2 Voir(int i) => i < 0 ? p[0] + debut * i * Roulage.PAS : i >= n ? p[n - 1] + fin * (i - n + 1) * Roulage.PAS : p[i];
            float2 somme = default; for (int i = -w; i <= w; i++) somme += Voir(i); for (int i = 0; i < n; i++) { r[i] = somme / (2 * w + 1); somme += Voir(i + w + 1) - Voir(i - w); } return r;
        }

        Roulage Mesurer(float2[] p, float2[] s, bool lance, bool file)
        {
            int n = p.Length; var r = new Roulage { ou = new float3[n], meneur = new float3[n], sens = s, gauche = new float[n], droite = new float[n], temps = new float[n], vitesse = new float[n], marche = new float[n], foulees = new float[n] }; var pas = new float[n];
            for (int i = 0; i < n; i++)
            {
                float2 tete = p[i] + s[i] * Attelage.MENEUR.x + Attelage.Gauche(s[i]) * Attelage.MENEUR.y; r.ou[i] = new float3(p[i].x, altitude(p[i]), p[i].y); r.meneur[i] = new float3(tete.x, altitude(tete), tete.y); if (i == 0) continue; r.marche[i] = r.marche[i - 1] + math.distance(r.meneur[i - 1].xz, tete); pas[i] = math.distance(p[i - 1], p[i]); r.Longueur += pas[i];
                float2 d = math.normalizesafe(s[i - 1] + s[i], s[i]), g = Attelage.Gauche(s[i]) - Attelage.Gauche(s[i - 1]); float tourne = math.dot(g, d) * Attelage.VOIE; r.gauche[i] = r.gauche[i - 1] + pas[i] + tourne; r.droite[i] = r.droite[i - 1] + pas[i] - tourne;
            }
            // La bête garde son pas : dans un tour elle fait plus de chemin que l'essieu, qui ralentit d'autant.
            for (int i = 0; i < n; i++) { int a = math.max(0, i - 1), b = math.min(n - 1, i + 1); float l = 0; for (int k = a + 1; k <= b; k++) l += pas[k]; float braque = math.length(s[b] - s[a]) / math.max(1e-4f, l); r.vitesse[i] = Roulage.ALLURE / math.sqrt(1 + braque * braque * Attelage.TIMON * Attelage.TIMON); }
            if (!lance) r.vitesse[0] = 0; if (!file) r.vitesse[n - 1] = 0;
            for (int i = 1; i < n; i++) r.vitesse[i] = math.min(r.vitesse[i], math.sqrt(r.vitesse[i - 1] * r.vitesse[i - 1] + 2 * Roulage.ELAN * pas[i])); for (int i = n - 2; i >= 0; i--) r.vitesse[i] = math.min(r.vitesse[i], math.sqrt(r.vitesse[i + 1] * r.vitesse[i + 1] + 2 * Roulage.ELAN * pas[i + 1]));
            for (int i = 1; i < n; i++) r.temps[i] = r.temps[i - 1] + 2 * pas[i] / math.max(1e-3f, r.vitesse[i - 1] + r.vitesse[i]); r.Duree = r.temps[n - 1];
            // Ses foulées, plus courtes quand elle ralentit ; elle s'arrête sur ses quatre pieds : leur compte est rond.
            for (int i = 1; i < n; i++) { float fait = math.distance(p[i - 1] + s[i - 1] * Attelage.TIMON, p[i] + s[i] * Attelage.TIMON), temps = math.max(1e-3f, r.temps[i] - r.temps[i - 1]); r.foulees[i] = r.foulees[i - 1] + fait / PasDuCheval.Foulee(fait / temps); }
            float ronde = math.max(1, math.round(r.foulees[n - 1])) / r.foulees[n - 1]; for (int i = 1; i < n; i++) r.foulees[i] *= ronde; return r;
        }

        // ---------- À pied, autour d'elle ----------

        // Le chemin d'un point à la plus proche de ces places quand un attelage est arrêté là ; nul s'il ferme le passage, ou s'il y a plus de
        // `portee` mètres. `avant` : les premiers pas, hors de la grille.
        public Chemin Contourner(Quai q, float2 de, IReadOnlyList<Halte> vers, float portee, out Halte ou, IReadOnlyList<float3> avant = null)
        {
            const float FRAIS = 0.22f; ou = null; var corps = Attelage.Emprise(q.ou, q.sens); int c = Case(de); if (c < 0) return null; if (!brouillons.TryTake(out var b)) b = new Brouillon(cases.Length); var suite = new List<float2> { de };
            var poids = (int[])couts.Clone(); corps.Bords(out float2 bas, out float2 haut); Cases(bas - 1, haut + 1, (k, p) => { if (rangs[k] >= 0 && corps.Distance(p) < FRAIS) poids[rangs[k]] = 0; });
            var sources = new List<(int, int)>(); foreach (var h in vers) { int s = Case(h.abord); if (s >= 0) sources.Add((s, 0)); } Repandre(b, sources, poids, b.vers, (int)(portee / PAS * LIGNE * 1.6f));
            // D'où l'on part, la case peut mordre sur la charrette : on part alors d'une voisine.
            int d = c; for (int v = 0; v < 8 && b.d[d] == int.MaxValue; v++) { int n = voisins[c * 8 + v]; if (n >= 0 && b.d[n] < int.MaxValue) d = n; } bool va = b.d[d] < int.MaxValue; while (va && b.d[d] > 0) { suite.Add(Milieu(cases[d])); d = voisins[d * 8 + b.vers[d]]; } brouillons.Add(b); if (!va) return null; foreach (var h in vers) if (Case(h.abord) == d) { ou = h; break; } suite.Add(ou.abord);
            // Tout droit tant que rien ne sépare deux points, puis les coins s'arrondissent, sans frôler la charrette.
            var p = new List<float2> { suite[0] }; for (int i = 0; i < suite.Count - 1;) { int j = math.min(suite.Count - 1, i + 30); while (j > i + 1 && !Droit(suite[i], suite[j], corps)) j--; i = j; p.Add(suite[i]); }
            p = Semer(p); for (int passe = 0; passe < 5; passe++) for (int i = 1; i + 1 < p.Count; i++) { float2 m = (p[i - 1] + 2 * p[i] + p[i + 1]) / 4; if (Case(m) >= 0 && corps.Distance(m) > 0.3f) p[i] = m; }
            var pas = new List<float3>(); if (avant != null) pas.AddRange(avant); foreach (var x in p) pas.Add(new float3(x.x, altitude(x), x.y)); if (ou.entree != null) pas.AddRange(ou.entree); var fait = Finir(pas); fait.aise = new float[fait.aise.Length]; return fait.Longueur > portee ? null : fait;
        }
        bool Droit(float2 a, float2 b, Emprise corps)
        {
            int n = math.max(1, (int)math.ceil(math.distance(a, b) / 0.2f)); for (int k = 0; k <= n; k++) { float2 p = math.lerp(a, b, k / (float)n); if (Case(p) < 0 || corps.Distance(p) < 0.25f) return false; } return true;
        }
    }
}
