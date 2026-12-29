using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Ce qui arrête un passant : un rectangle posé au sol, son coin, le sens de sa largeur, et ses bornes dans ce repère.
    public struct Emprise
    {
        public float2 origine, sens; public float4 bornes; // x0, z0, x1, z1 : x le long de `sens`, z à sa gauche
        public float2 Vers(float2 p) { float2 q = p - origine; return new float2(math.dot(q, sens), math.dot(q, new float2(-sens.y, sens.x))); }
        public float2 Ou(float x, float z) => origine + sens * x + new float2(-sens.y, sens.x) * z;
        // Où il est vu d'un point : négatif dedans, sa distance dehors.
        public float Distance(float2 p) { float2 q = Vers(p), c = (bornes.xy + bornes.zw) / 2, d = math.abs(q - c) - (bornes.zw - bornes.xy) / 2; return math.length(math.max(d, 0)) + math.min(math.cmax(d), 0); }
        // Le plus petit rectangle droit qui le contient.
        public void Bords(out float2 bas, out float2 haut) { float2 c = Ou((bornes.x + bornes.z) / 2, (bornes.y + bornes.w) / 2), d = (bornes.zw - bornes.xy) / 2, s = math.abs(sens), e = new float2(s.x * d.x + s.y * d.y, s.y * d.x + s.x * d.y); bas = c - e; haut = c + e; }
        // Vrai si deux rectangles se recouvrent : aucun de leurs quatre côtés ne passe entre eux.
        public static bool Touchent(in Emprise a, in Emprise b)
        {
            float2 d = b.Ou((b.bornes.x + b.bornes.z) / 2, (b.bornes.y + b.bornes.w) / 2) - a.Ou((a.bornes.x + a.bornes.z) / 2, (a.bornes.y + a.bornes.w) / 2), u = (a.bornes.zw - a.bornes.xy) / 2, v = (b.bornes.zw - b.bornes.xy) / 2, x = a.sens, y = b.sens;
            float c = math.abs(math.dot(x, y)), s = math.abs(x.x * y.y - x.y * y.x); return math.abs(math.dot(d, x)) < u.x + v.x * c + v.y * s && math.abs(x.x * d.y - x.y * d.x) < u.y + v.x * s + v.y * c && math.abs(math.dot(d, y)) < v.x + u.x * c + u.y * s && math.abs(y.x * d.y - y.y * d.x) < v.y + u.x * s + u.y * c;
        }
        // Un objet du décor, d'après les bornes de sa pièce et son lacet.
        public static Emprise De(float2 ou, float lacet, float2 bas, float2 haut) { math.sincos(math.radians(lacet), out float s, out float c); return new Emprise { origine = ou, sens = new float2(c, -s), bornes = new float4(bas, haut) }; }
    }

    // Un chemin tracé d'une porte à l'autre : ses points tous les `PAS` mètres, et la place qu'on a de part et d'autre.
    public sealed class Chemin
    {
        public const float PAS = 0.7f;
        public float3[] points; public float[] aise; public float Longueur;
        public float2 Debut => points[0].xz; public float2 Fin => points[points.Length - 1].xz;

        // Où l'on est après `s` mètres, `ecart` mètres à droite de sa marche si la place le permet. `retour` : on le remonte.
        public float3 Ou(float s, float ecart, bool retour, out float2 sens)
        {
            s = math.clamp(s, 0, Longueur); float bout = math.min(s, Longueur - s); if (retour) s = Longueur - s;
            float pas = Longueur / (points.Length - 1), t = s / pas; int i = math.clamp((int)t, 0, points.Length - 2); t -= i;
            float3 a = points[i], b = points[i + 1], p = math.lerp(a, b, t);
            // Le cap se lit un peu avant et un peu après : on tourne, on ne pivote pas.
            float3 avant = points[math.max(0, i - 1)], apres = points[math.min(points.Length - 1, i + 2)]; float2 d = math.normalizesafe(math.lerp(math.normalizesafe(b.xz - avant.xz), math.normalizesafe(apres.xz - a.xz), t), new float2(0, 1)); if (retour) d = -d; sens = d;
            float e = math.min(ecart, math.lerp(aise[i], aise[i + 1], t) - VoiesDeLaCite.EPAULE) * math.saturate(bout / 2.5f); if (e > 0) p.xz += new float2(d.y, -d.x) * e; return p;
        }
    }

    // Par où l'on marche dans la cité : une grille d'un demi-mètre. Une case s'ouvre sur une rue, sur la place, sur le pont, devant une
    // porte ; elle se ferme sous une maison, sous un étal, au pied d'un mur, dans la rivière. Tout chemin y reste : personne ne traverse
    // un mur ni ne marche sur l'eau. Rien ici ne vient d'un tirage : la même ville a les mêmes chemins.
    public sealed partial class VoiesDeLaCite
    {
        public const float PAS = 0.5f, EPAULE = 0.3f; // le côté d'une case ; la demi-largeur d'un passant
        const float PORTEE = 620, MARGE_DE_RUE = 0.45f, AISE_MAX = 3; const int LIGNE = 10; // l'unité des distances : un dixième de case
        const byte LIBRE = 1, MUR = 2; // une case où l'on marche ; une case que quelque chose occupe ; 0 : rien n'y mène

        readonly float2 coin; readonly int2 taille; readonly int[] rangs; readonly int[] cases; readonly int[] voisins; readonly int[] couts; readonly float[] aises;
        readonly Func<float2, float> altitude;
        static readonly int2[] AUTOUR = { new int2(1, 0), new int2(-1, 0), new int2(0, 1), new int2(0, -1), new int2(1, 1), new int2(-1, 1), new int2(1, -1), new int2(-1, -1) };

        public int Nombre => cases.Length;                       // les cases où l'on marche
        public readonly List<int> Perdues = new List<int>();     // les portes que rien ne relie à la place, par leur rang dans `portes`

        // `murs` : ce qui arrête. `portes` : d'où l'on sort, et vers où. `altitude` : le sol d'un point. `parvis` : ce qui s'ouvre devant un
        // bâtiment commun. `sentes` : de quoi quitter une rue pour un champ, d'un point à l'autre. `cour` : un sol qu'on traverse partout.
        public VoiesDeLaCite(SiteLu site, IEnumerable<Emprise> murs, IReadOnlyList<(float2 seuil, float2 dehors)> portes, Func<float2, float> altitude, IEnumerable<Emprise> parvis = null, IEnumerable<(float2 a, float2 b)> sentes = null, float2[] cour = null)
        {
            this.altitude = altitude; float2 bas = float.MaxValue, haut = float.MinValue;
            void Compter(float2 p) { if (math.cmax(math.abs(p)) > PORTEE) return; bas = math.min(bas, p); haut = math.max(haut, p); }
            foreach (var r in site.Rues) foreach (var p in r.Axe) Compter(new float2(p.x, p.y)); foreach (var p in site.Place) Compter(p); foreach (var (s, d) in portes) Compter(s); if (sentes != null) foreach (var (a, b) in sentes) Compter(b);
            coin = math.floor(bas) - 12; taille = (int2)math.ceil((haut + 12 - coin) / PAS); var etat = new byte[taille.x * taille.y];

            // Ce qui s'ouvre.
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) Trait(etat, LIBRE, P(r.Axe[i]), P(r.Axe[i + 1]), r.LargeurM / 2 - MARGE_DE_RUE);
            if (sentes != null) foreach (var (a, b) in sentes) Trait(etat, LIBRE, a, b, 0.8f);
            if (parvis != null) foreach (var m in parvis) Couvrir(m, 0, (k, p) => { if (m.Distance(p) <= 0) etat[k] = LIBRE; });
            var place = Array.ConvertAll(site.Place, p => new float2(p.x, p.y)); Polygone(etat, LIBRE, place, 0.4f); if (cour != null) Polygone(etat, LIBRE, cour, 0.4f);
            // Les ponts, puis la rivière, sauf là où l'un d'eux l'enjambe.
            var ponts = new List<Emprise>(); foreach (var p in LieuxDeLaCite.Ponts(site)) ponts.Add(Emprise.De(P(p.Milieu), p.Cap, new float2(-p.Arches * Ouvrages.ARCHE / 2 - 1, -1.75f), new float2(p.Arches * Ouvrages.ARCHE / 2 + 1, 1.75f)));
            bool SurUnPont(float2 p) { foreach (var e in ponts) if (e.Distance(p) <= 0) return true; return false; } foreach (var e in ponts) Couvrir(e, 0, (k, p) => { if (e.Distance(p) <= 0) etat[k] = LIBRE; });
            for (int i = 0; i + 1 < site.Eau.Length; i++) Trait(etat, MUR, P(site.Eau[i]), P(site.Eau[i + 1]), site.LargeurDeLEau / 2 + 0.8f, p => !SurUnPont(p));
            foreach (var m in murs) Boucher(etat, m); Escarper(etat);
            // Du seuil à la rue : un passage étroit, percé après le reste, jusqu'à la première case ouverte.
            foreach (var (s, d) in portes) Percer(etat, s, d);

            // On ne garde que ce qui se rejoint depuis la place.
            var nombre = new int[etat.Length]; for (int k = 0; k < nombre.Length; k++) nombre[k] = -1; var file = new List<int>(200000); float2 centre = default; foreach (var p in place) centre += p / math.max(1, place.Length);
            int depart = Proche(etat, centre, 30); if (depart < 0) throw new InvalidOperationException("la place de la cité n'a aucune case où marcher"); nombre[depart] = 0; file.Add(depart);
            for (int k = 0; k < file.Count; k++)
            {
                int2 c = new int2(file[k] % taille.x, file[k] / taille.x);
                for (int v = 0; v < 8; v++) { int n = Voisine(etat, c, v); if (n >= 0 && nombre[n] < 0) { nombre[n] = file.Count; file.Add(n); } }
            }
            rangs = nombre; cases = file.ToArray(); voisins = new int[cases.Length * 8]; aises = new float[cases.Length]; couts = new int[cases.Length]; var bord = new List<(int, int)>();
            for (int k = 0; k < cases.Length; k++)
            {
                int2 c = new int2(cases[k] % taille.x, cases[k] / taille.x); bool ferme = false; couts[k] = 1;
                for (int v = 0; v < 8; v++) { int n = Voisine(etat, c, v); voisins[k * 8 + v] = n < 0 ? -1 : nombre[n]; if (n < 0) ferme = true; }
                if (ferme) bord.Add((k, LIGNE / 2));
            }
            // La place qu'on a : la distance au bord. On marche volontiers au large, sans faire un détour pour cela.
            var prete = new Brouillon(cases.Length); Repandre(prete, bord, null); var loin = prete.d; for (int k = 0; k < cases.Length; k++) { aises[k] = math.min(AISE_MAX, loin[k] == int.MaxValue ? AISE_MAX : loin[k] * PAS / LIGNE); couts[k] = 10 + (int)math.round(14 * math.saturate(1 - aises[k] / 1.1f)); }
            brouillons.Add(prete); for (int k = 0; k < portes.Count; k++) if (Case(portes[k].seuil) < 0) Perdues.Add(k);
        }

        // Ce qui arrête un passant dans un bâtiment posé là : son emprise, ou seulement ses pleins s'il se traverse ; devant une façade, l'étal
        // d'une échoppe et les marches d'un perron. `etire` : son échelle le long de sa façade.
        public static IEnumerable<Emprise> Arrets(KitCharge kit, MaisonComposee m, float2 ou, float lacet, float etire = 1)
        {
            foreach (var q in m.pleins ?? new[] { m.emprise }) yield return Emprise.De(ou, lacet, new float2(q.x * etire, q.y), new float2(q.z * etire, q.w));
            foreach (var p in m.poses)
            {
                string nom = kit.Piece(p.piece).nom; if (p.ou.y > 0.5f || p.ou.z > 0.5f) continue;
                if (nom.StartsWith("rdc_", StringComparison.Ordinal) && nom.EndsWith("_echoppe", StringComparison.Ordinal)) yield return Emprise.De(ou, lacet, new float2(p.ou.x + 0.25f, -0.62f), new float2(p.ou.x + 2.75f, 0));
                else if (nom.StartsWith("perron_", StringComparison.Ordinal)) { int n = int.Parse(nom.Substring(7)); yield return Emprise.De(ou, lacet, new float2(p.ou.x - 0.75f - 0.07f * n, -PROFONDEUR_DU_SEUIL - MARCHE * n), new float2(p.ou.x + 0.75f + 0.07f * n, 0)); }
            }
        }
        public const float PROFONDEUR_DU_SEUIL = 0.2f, MARCHE = 0.31f; // d'un perron, comme `kit.py` : son palier, puis chaque marche

        static float2 P(UnityEngine.Vector3 v) => new float2(v.x, v.y);
        int2 Grille(float2 p) => (int2)math.floor((p - coin) / PAS);
        float2 Milieu(int c) => coin + (new float2(c % taille.x, c / taille.x) + 0.5f) * PAS;
        bool Dedans(int2 c) => c.x >= 0 && c.y >= 0 && c.x < taille.x && c.y < taille.y;
        // Le rang de la case d'un point ; −1 si l'on n'y marche pas.
        int Case(float2 p) => Case(p.x, p.y);
        // Écrit nombre à nombre, comme ce qui suit : un chemin y passe des milliers de fois.
        int Case(float x, float y)
        {
            x = (x - coin.x) / PAS; y = (y - coin.y) / PAS; if (x < 0 || y < 0) return -1; int i = (int)x, j = (int)y; return i < taille.x && j < taille.y ? rangs[j * taille.x + i] : -1;
        }
        public bool Libre(float2 p) => Case(p) >= 0;
        public float Aise(float2 p) { int c = Case(p); return c < 0 ? 0 : aises[c]; }
        // La case libre la plus proche d'un point, à `rayon` mètres au plus ; −1 s'il n'y en a pas.
        int Pres(float2 p, float rayon)
        {
            int c = Case(p); if (c >= 0) return c; int2 g = Grille(p); int n = (int)math.ceil(rayon / PAS), mieux = -1; float d = rayon;
            for (int j = -n; j <= n; j++) for (int i = -n; i <= n; i++) { int2 q = g + new int2(i, j); if (!Dedans(q)) continue; int r = rangs[q.y * taille.x + q.x]; if (r < 0) continue; float e = math.distance(p, Milieu(cases[r])); if (e < d) { d = e; mieux = r; } }
            return mieux;
        }
        public bool Approcher(float2 p, float rayon, out float2 ou) { int c = Pres(p, rayon); ou = c < 0 ? p : Libre(p) ? p : Milieu(cases[c]); return c >= 0; }

        // ---------- La grille ----------

        void Cases(float2 bas, float2 haut, Action<int, float2> faire)
        {
            int2 a = math.max(0, Grille(bas)), b = math.min(taille - 1, Grille(haut)); for (int y = a.y; y <= b.y; y++) for (int x = a.x; x <= b.x; x++) faire(y * taille.x + x, coin + (new float2(x, y) + 0.5f) * PAS);
        }
        void Trait(byte[] etat, byte valeur, float2 a, float2 b, float r, Func<float2, bool> si = null)
        {
            float2 e = b - a; float l = math.max(1e-6f, math.lengthsq(e)); Cases(math.min(a, b) - r, math.max(a, b) + r, (k, p) => { if (math.distance(p, a + e * math.saturate(math.dot(p - a, e) / l)) <= r && (si == null || si(p))) etat[k] = valeur; });
        }
        void Couvrir(Emprise m, float marge, Action<int, float2> faire)
        {
            m.Bords(out float2 bas, out float2 haut); Cases(bas - marge, haut + marge, faire);
        }
        const float MARGE = 0.3f; // ce qu'un passant laisse entre lui et un mur
        void Boucher(byte[] etat, Emprise m) => Couvrir(m, MARGE, (k, p) => { if (etat[k] != MUR && m.Distance(p) < MARGE) etat[k] = MUR; });
        // Un talus ne se monte pas droit : ses deux bords se ferment.
        void Escarper(byte[] etat)
        {
            const float RAIDE = 0.4f; var haut = new float[etat.Length]; for (int k = 0; k < etat.Length; k++) if (etat[k] == LIBRE) haut[k] = altitude(Milieu(k)); var bords = new List<int>();
            for (int k = 0; k < etat.Length; k++) if (etat[k] == LIBRE) foreach (int v in new[] { k % taille.x + 1 < taille.x ? k + 1 : k, k + taille.x < etat.Length ? k + taille.x : k }) if (etat[v] == LIBRE && math.abs(haut[v] - haut[k]) > RAIDE) { bords.Add(k); bords.Add(v); }
            foreach (int k in bords) etat[k] = MUR;
        }
        void Polygone(byte[] etat, byte valeur, float2[] c, float marge)
        {
            float2 bas = float.MaxValue, haut = float.MinValue; foreach (var p in c) { bas = math.min(bas, p); haut = math.max(haut, p); }
            Cases(bas, haut, (k, p) =>
            {
                bool d = false; float pres = float.MaxValue; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) { if (c[i].y > p.y != c[j].y > p.y && p.x < (c[j].x - c[i].x) * (p.y - c[i].y) / (c[j].y - c[i].y) + c[i].x) d = !d; float2 e = c[i] - c[j]; pres = math.min(pres, math.distance(p, c[j] + e * math.saturate(math.dot(p - c[j], e) / math.lengthsq(e)))); }
                if (d && pres > marge) etat[k] = valeur;
            });
        }
        void Percer(byte[] etat, float2 s, float2 d)
        {
            // Devant la porte, ses marches et l'étal voisin s'écartent ; plus loin, un mur arrête.
            const float LOIN = 16, DEVANT = 2.4f; int rue = -1; for (int k = 1; k * 0.25f < LOIN; k++) { int2 c = Grille(s + d * k * 0.25f); if (!Dedans(c)) return; byte ici = etat[c.y * taille.x + c.x]; if (ici == LIBRE) { rue = k; break; } if (ici == MUR && k * 0.25f > DEVANT) return; }
            if (rue < 0) return; int2 avant = Grille(s); for (int k = 0; k <= rue; k++) { int2 c = Grille(s + d * k * 0.25f); if (math.all(c != avant)) etat[avant.y * taille.x + c.x] = LIBRE; etat[c.y * taille.x + c.x] = LIBRE; avant = c; } // en biais, deux cases ne se touchent que par un coin
        }
        // La case ouverte voisine de `c` dans la direction `v` ; −1 s'il n'y en a pas. On ne coupe pas l'angle d'un mur.
        int Voisine(byte[] etat, int2 c, int v)
        {
            int2 q = c + AUTOUR[v]; if (!Dedans(q) || etat[q.y * taille.x + q.x] != LIBRE) return -1;
            if (v >= 4 && (etat[c.y * taille.x + q.x] != LIBRE || etat[q.y * taille.x + c.x] != LIBRE)) return -1; return q.y * taille.x + q.x;
        }
        int Proche(byte[] etat, float2 p, float rayon)
        {
            int mieux = -1; float d = rayon; Cases(p - rayon, p + rayon, (k, q) => { if (etat[k] != LIBRE) return; float e = math.distance(p, q); if (e < d) { d = e; mieux = k; } }); return mieux;
        }

        // ---------- Les distances ----------

        // Ce qu'un calcul emprunte et rend : plusieurs fils tracent en même temps.
        sealed class Brouillon { public int[] d; public byte[] vers; public readonly List<int>[] seaux = new List<int>[SEAUX]; public Brouillon(int n) { d = new int[n]; vers = new byte[n]; for (int k = 0; k < SEAUX; k++) seaux[k] = new List<int>(); } }
        const int SEAUX = 64; readonly ConcurrentBag<Brouillon> brouillons = new ConcurrentBag<Brouillon>();
        static readonly byte[] CONTRE = { 1, 0, 3, 2, 7, 6, 5, 4 }; // la direction opposée de chacune d'`AUTOUR`

        // De proche en proche depuis `sources` : la distance de chaque case, en dixièmes de case, pesée par ce qu'il en coûte d'y passer,
        // `poids`, de 10 à 44 ; à zéro, on n'y passe pas. `sources` : de la plus proche à la plus lointaine. `vers` reçoit la direction à
        // prendre pour revenir à la source ; au-delà de `borne`, on ne cherche plus.
        void Repandre(Brouillon b, List<(int c, int d)> sources, int[] poids, byte[] vers = null, int borne = int.MaxValue)
        {
            var d = b.d; var seaux = b.seaux; for (int k = 0; k < d.Length; k++) d[k] = int.MaxValue; foreach (var x in seaux) x.Clear(); int reste = 0;
            for (int t = 0, s = 0; (reste > 0 || s < sources.Count) && t <= borne; t++)
            {
                for (; s < sources.Count && sources[s].d <= t; s++) if (t < d[sources[s].c]) { d[sources[s].c] = t; seaux[t % SEAUX].Add(sources[s].c); reste++; }
                var ici = seaux[t % SEAUX]; for (int k = 0; k < ici.Count; k++)
                {
                    int c = ici[k]; if (d[c] != t) continue;
                    for (int v = 0; v < 8; v++)
                    {
                        int n = voisins[c * 8 + v]; if (n < 0) continue; int pas = v < 4 ? LIGNE : 14; if (poids != null) { if (poids[n] == 0) continue; pas = pas * (poids[c] + poids[n]) / 20; } int e = t + pas; if (e < d[n]) { d[n] = e; if (vers != null) vers[n] = CONTRE[v]; seaux[e % SEAUX].Add(n); reste++; }
                    }
                }
                reste -= ici.Count; ici.Clear();
            }
        }

        // Le champ d'un but : de chaque case, la direction à prendre pour y aller, deux cases par octet ; une ville en garde des centaines.
        public sealed class Champ
        {
            readonly byte[] paires; internal readonly int but; public readonly float2 ou;
            internal Champ(byte[] vers, int but, float2 ou) { this.but = but; this.ou = ou; paires = new byte[(vers.Length + 1) / 2]; for (int k = 0; k < vers.Length; k++) paires[k >> 1] |= (byte)(vers[k] << (k & 1) * 4); }
            internal int Vers(int c) => paires[c >> 1] >> (c & 1) * 4 & 15;
        }
        const byte NULLE = 15;
        // `portee` : jusqu'où, en mètres de marche, on viendra de ce but ; de plus loin, rien n'y mène. Nul si l'on n'y marche pas.
        public Champ Vers(float2 but, float portee = 0)
        {
            int c = Pres(but, 3); if (c < 0) return null; if (!brouillons.TryTake(out var b)) b = new Brouillon(cases.Length); for (int k = 0; k < b.vers.Length; k++) b.vers[k] = NULLE;
            Repandre(b, new List<(int, int)> { (c, 0) }, couts, b.vers, portee <= 0 ? int.MaxValue : (int)(portee / PAS * LIGNE * 1.5f)); var f = new Champ(b.vers, c, but); brouillons.Add(b); return f;
        }

        // Le chemin d'un point au but de ce champ ; nul si rien ne les relie. `avant`, `apres` : des points hors de la grille, du dedans d'une
        // maison au pied de ses marches, ou la place d'un vendeur derrière son étal.
        public Chemin Tracer(Champ but, float2 depart, IReadOnlyList<float3> avant = null, IReadOnlyList<float3> apres = null)
        {
            int c = Pres(depart, 3); if (but == null || c < 0) return null; var suite = new List<int>(256) { c };
            while (c != but.but) { int v = but.Vers(c); if (v == NULLE || suite.Count > cases.Length) return null; c = voisins[c * 8 + v]; suite.Add(c); }
            var p = Tendre(suite); if (Libre(depart)) p[0] = depart; if (Libre(but.ou)) p[p.Count - 1] = but.ou; if (p.Count < 2) p.Add(p[0] + new float2(0.05f, 0));
            p = Adoucir(Semer(p));
            var points = new List<float3>(p.Count + 6); if (avant != null) points.AddRange(avant); foreach (var q in p) points.Add(new float3(q.x, altitude(q), q.y)); if (apres != null) points.AddRange(apres);
            return Finir(points);
        }

        // Une ronde d'un point à l'autre, en ligne droite ; nulle si quelque chose les sépare.
        public Chemin Relier(IReadOnlyList<float2> tour)
        {
            for (int k = 1; k < tour.Count; k++) if (!EnVue(tour[k - 1], tour[k], 0.45f)) return null; if (tour.Count < 2) return null;
            var points = new List<float3>(); foreach (var q in Adoucir(Semer(new List<float2>(tour)))) points.Add(new float3(q.x, altitude(q), q.y)); return Finir(points);
        }

        // Deux points que rien ne sépare, à la largeur près que le chemin avait déjà.
        bool EnVue(float2 a, float2 b, float aise)
        {
            float dx = b.x - a.x, dy = b.y - a.y; int n = math.max(1, (int)math.ceil(math.sqrt(dx * dx + dy * dy) / 0.25f)); dx /= n; dy /= n; for (int k = 0; k <= n; k++) { int c = Case(a.x + dx * k, a.y + dy * k); if (c < 0 || aises[c] < aise) return false; } return true;
        }
        // Les plus longs segments droits qui suivent la même voie.
        List<float2> Tendre(List<int> suite)
        {
            const int LOIN = 28; var p = new List<float2> { Milieu(cases[suite[0]]) }; var serre = new float[LOIN + 1]; // la place qu'on a au plus étroit, d'ici à chaque pas
            for (int i = 0; i < suite.Count - 1;)
            {
                int j = math.min(LOIN, suite.Count - 1 - i); float2 a = Milieu(cases[suite[i]]); serre[0] = math.min(0.75f, aises[suite[i]]); for (int k = 1; k <= j; k++) serre[k] = math.min(serre[k - 1], aises[suite[i + k]]);
                while (j > 1 && !EnVue(a, Milieu(cases[suite[i + j]]), serre[j] - 0.01f)) j -= math.max(1, j / 5); i += j; p.Add(Milieu(cases[suite[i]]));
            }
            return p;
        }
        static List<float2> Semer(List<float2> p)
        {
            var r = new List<float2> { p[0] }; for (int i = 1; i < p.Count; i++) { int n = math.max(1, (int)math.round(math.distance(p[i - 1], p[i]) / Chemin.PAS)); for (int k = 1; k <= n; k++) r.Add(math.lerp(p[i - 1], p[i], k / (float)n)); } return r;
        }
        List<float2> Adoucir(List<float2> p)
        {
            int n = p.Count; var x = new float[n]; var y = new float[n]; for (int i = 0; i < n; i++) { x[i] = p[i].x; y[i] = p[i].y; }
            for (int passe = 0; passe < 6; passe++) for (int i = 1; i + 1 < n; i++)
            {
                float a = (x[i - 1] + 2 * x[i] + x[i + 1]) / 4, b = (y[i - 1] + 2 * y[i] + y[i + 1]) / 4; if (Case(a, b) >= 0 && Case((a + x[i - 1]) / 2, (b + y[i - 1]) / 2) >= 0 && Case((a + x[i + 1]) / 2, (b + y[i + 1]) / 2) >= 0) { x[i] = a; y[i] = b; }
            }
            for (int i = 0; i < n; i++) p[i] = new float2(x[i], y[i]); return p;
        }
        // Les points à pas égal, et la place qu'on a en chacun, resserrée d'avance pour qu'un passant se range avant un étranglement.
        Chemin Finir(List<float3> p)
        {
            var fait = new float[p.Count]; for (int i = 1; i < fait.Length; i++) { float dx = p[i].x - p[i - 1].x, dz = p[i].z - p[i - 1].z; fait[i] = fait[i - 1] + math.sqrt(dx * dx + dz * dz); }
            float l = fait[fait.Length - 1]; int n = math.max(1, (int)math.round(l / Chemin.PAS)), k = 1; var points = new float3[n + 1]; var large = new float[n + 1]; var serre = new float[n + 1];
            for (int i = 0; i <= n; i++) { float s = l * i / n; while (k + 1 < fait.Length && fait[k] < s) k++; points[i] = math.lerp(p[k - 1], p[k], math.saturate((s - fait[k - 1]) / math.max(1e-4f, fait[k] - fait[k - 1]))); int c = Case(points[i].x, points[i].z); large[i] = c < 0 ? 0 : aises[c]; }
            for (int passe = 0; passe < 2; passe++) { for (int i = 0; i <= n; i++) serre[i] = math.min(large[i], math.min(large[math.max(0, i - 1)], large[math.min(n, i + 1)])); (large, serre) = (serre, large); }
            for (int i = 0; i <= n; i++) serre[i] = math.min(large[i], (large[math.max(0, i - 1)] + 2 * large[i] + large[math.min(n, i + 1)]) / 4); return new Chemin { points = points, aise = serre, Longueur = l };
        }
    }
}
