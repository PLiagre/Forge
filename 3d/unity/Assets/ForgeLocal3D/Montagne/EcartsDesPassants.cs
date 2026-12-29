using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Ce que fait quelqu'un quand vient une charrette : il marche un temps à côté de son chemin ; il s'arrête, se range s'il le faut, la
    // laisse passer et presse ensuite le pas ; ou il se hâte devant elle. À la fin de son écart, il en est où il en serait sans elle.
    public struct Ecart
    {
        public const byte ATTEND = 1, DEVANCE = 2; const float VIF = 1.5f, REPART = 0.4f, LENT = 2.5f; // de combien il presse le pas ; en combien de secondes il s'y met ; ce qu'il lui faut de secondes pour en gagner une
        public float debut, fin; public byte sorte;
        public float2 cote; public float4 bords;     // de combien il s'écarte ; quand il part, quand il y est, quand il en revient, quand il est rendu
        public float4 horloge; public float avance;  // qui attend : quand il ralentit, s'arrête, repart, presse le pas ; qui se hâte : quand il commence, quand il a son avance, quand il la rend, quand il l'a rendue

        // La part d'un mouvement, de 0 à 1, et ce qu'elle gagne par seconde.
        static float Part(float4 q, float t, out float gagne)
        {
            gagne = 0; if (t <= q.x || t >= q.w) return 0; if (t >= q.y && t < q.z) return 1; bool vient = t < q.y; float d = math.max(1e-3f, vient ? q.y - q.x : q.w - q.z), x = math.saturate(vient ? (t - q.x) / d : (q.w - t) / d); gagne = (vient ? 6 : -6) * x * (1 - x) / d; return x * x * (3 - 2 * x);
        }
        public float Part(float t, out float gagne) => Part(bords, t, out gagne);
        // À quel instant de sa journée il en est, et à quelle allure elle passe : 1, comme si de rien n'était.
        public float Instant(float t, out float cours)
        {
            cours = 1; if (sorte == 0) return t; if (sorte == DEVANCE) { float p = Part(horloge, t, out float gagne); cours += avance * gagne; return t + avance * p; }
            float d = horloge.y - horloge.x, u = t - horloge.x, tenu = horloge.x + d / 2; if (u <= 0) return t; if (t < horloge.y) { cours = 1 - u / d; return t - u * u / (2 * d); } cours = 0; if (t < horloge.z) return tenu;
            float en = tenu + Lance(t - horloge.z, ref cours); if (t > horloge.w) { float vif = 0; en += (VIF - 1) * Lance(t - horloge.w, ref vif); cours += (VIF - 1) * vif; } return math.min(t, en);
        }
        static float Lance(float u, ref float cours) { cours = math.min(1, u / REPART); return u < REPART ? u * u / (2 * REPART) : u - REPART / 2; }

        public static Ecart Decaler(float2 cote, float4 bords) => new Ecart { cote = cote, bords = bords, debut = bords.x, fin = bords.w };
        // Il s'arrête en une demi-seconde autour de `ici`, repart à `part` et presse le pas à `presse`, jusqu'à ce qu'il ait rattrapé son temps.
        public static Ecart Attendre(float ici, float part, float presse) => new Ecart { sorte = ATTEND, horloge = new float4(ici - 0.25f, ici + 0.25f, part, presse), debut = ici - 0.25f, fin = presse + REPART / 2 + (part + REPART / 2 - ici) / (VIF - 1) };
        // Il se range en attendant, à `cote` de l'endroit où il s'arrête.
        public Ecart Ranger(float2 cote, float met) { var x = this; x.cote = cote; x.bords = new float4(horloge.y - met, horloge.y, horloge.z, horloge.z + met); x.debut = math.min(debut, x.bords.x); x.fin = math.max(fin, x.bords.w); return x; }
        // Il gagne ses secondes d'avance avant `des`, puis les rend après `lache`, sans jamais courir ni s'arrêter tout à fait.
        public static Ecart Devancer(float des, float lache, float avance) { var h = new float4(des - LENT * avance, des, lache, lache + LENT * avance); return new Ecart { sorte = DEVANCE, avance = avance, horloge = h, debut = h.x, fin = h.w }; }
    }

    // Les passants et les charrettes : tout est connu d'avance, on sait donc qui en croiserait une, et chacun s'écarte à temps.
    public sealed partial class PeupleDeLaCite
    {
        public const float FROLE = 0.3f, LONGE = 0.12f; // en mètres : ce que laisse au moins une charrette à qui elle croise ; et à qui la longe quand elle est arrêtée
        const float REGARD = 0.25f;                     // en secondes : d'un regard à l'autre
        public int Surpris { get; private set; }        // combien de sorties n'ont pas lieu, faute de place où laisser passer une charrette

        // Où en est quelqu'un à l'instant `t` du jour, charrettes comprises. `k` : le rang de son étape, que l'appelant garde d'une fois sur l'autre.
        public static Instant Voir(Personne p, float t, ref int k)
        {
            int e = -1; if (p.ecarts != null) for (int q = 0; q < p.ecarts.Length && p.ecarts[q].debut <= t; q++) if (t < p.ecarts[q].fin) e = q; if (e < 0) return Suivre(p, t, ref k);
            ref var x = ref p.ecarts[e]; var i = Suivre(p, x.Instant(t, out float cours), ref k); if (!i.dehors) return i; ref var j = ref p.journee[k]; bool marche = j.chemin != null; float part = x.Part(t, out float gagne);
            math.sincos(i.cap, out float s, out float c); float2 vite = (marche ? new float2(s, c) * (j.allure * cours) : 0) + x.cote * gagne; float v = math.length(vite), bouge = math.smoothstep(0.1f, 0.6f, v), pas = math.length(x.cote) * (gagne < 0 ? -part : part);
            if (part > 0) { float2 ou = i.ou.xz + x.cote * part; i.ou = new float3(ou.x, p.sol(ou), ou.y); } if (v > 0.1f) { float d = LieuxDeLaCite.Cap(vite) - i.cap; d -= 2 * math.PI * math.round(d / (2 * math.PI)); i.cap += d * bouge; }
            // Arrêté, il se tient comme on se tient ; ce qu'il marche de côté fait ses pas. Qui porte une charge s'arrête comme il est.
            if (i.charge != null || i.gesteAvant != null) return i; if (marche) { if (x.sorte == Ecart.ATTEND) i.temps += pas / j.foulee; if (bouge < 1) { i.gesteAvant = "debout"; i.tempsAvant = t + p.phase; i.neuf = bouge; } }
            else if (bouge > 0) { i.gesteAvant = i.geste; i.tempsAvant = i.temps; i.geste = "marche"; i.temps = pas / p.pas + p.phase; i.neuf = bouge; } return i;
        }

        void Ecarter()
        {
            if (Charrettes.Count == 0) return; var la = Charrettes.Select(c => Relever(c, REGARD)).ToArray(); var surpris = new int[Gens.Count]; Func<float2, float> sol = lieux.Altitude;
            // Ce que chacune veut de large, d'un regard à l'autre : on longe de plus près celle qui ne s'en va pas dans la seconde.
            var marges = la.Select(p => { var m = new float[p.Length]; for (int k = 0; k < m.Length; k++) m[k] = math.distance(p[k].xy, p[math.min(m.Length - 1, k + 4)].xy) > 0.02f || math.distance(p[k].xy, p[math.max(0, k - 2)].xy) > 0.02f ? FROLE : LONGE; return m; }).ToArray();
            var tenues = new Tenues(); foreach (var p in Gens) for (int k = 0; k < p.journee.Length; k++) { var e = p.journee[k]; if (e.dehors && e.chemin == null && e.mene == null) tenues.Ajouter(p, e.ou.xz, e.debut, k + 1 < p.journee.Length ? p.journee[k + 1].debut : JOUR); }
            void Passer(int k, Regard r)
            {
                var p = Gens[k]; p.ecarts = null; while (r.Chercher(p, p.charrette == null ? -1 : Charrettes.IndexOf(p.charrette)) is int s && s >= 0) if (Rester(p, s)) surpris[k]++; else break; if (r.faits.Count > 0) { p.ecarts = r.faits.ToArray(); p.sol = sol; p.pas = vitesses[p.corps]["marche"] * p.taille; }
            }
            Parallel.For(0, Gens.Count, new ParallelOptions { MaxDegreeOfParallelism = math.max(1, Environment.ProcessorCount / 2) }, () => new Regard(la, marges, lieux.Voies, tenues), (k, _, r) => { Passer(k, r); return r; }, _ => { });
            // Chacun a cherché sans voir où les autres se rangent : l'un après l'autre, qui prendrait la place d'un autre cherche encore.
            var seul = new Regard(la, marges, lieux.Voies, tenues); for (int k = 0; k < Gens.Count; k++) { var p = Gens[k]; if (p.ecarts == null) continue; if (Ranges(p).Any(x => tenues.Prise(p, x.ou, x.de, x.a))) Passer(k, seul); if (p.ecarts != null) foreach (var (ou, de, a) in Ranges(p).ToList()) tenues.Ajouter(p, ou, de, a); }
            Surpris = surpris.Sum();
        }

        // Où il se tient, et quand, pendant ceux de ses écarts où il ne marche pas.
        static IEnumerable<(float2 ou, float de, float a)> Ranges(Personne p)
        {
            foreach (var x in p.ecarts) { bool attend = x.sorte == Ecart.ATTEND; if (!attend && x.sorte != 0) continue; float de = attend ? x.horloge.y : x.bords.y, a = attend ? x.horloge.z : x.bords.z; int k = 0; foreach (float part in new[] { 0.5f, 0.01f, 0.99f }) { var i = Voir(p, math.lerp(de, a, part), ref k); if (i.dehors && (attend || p.journee[k].chemin == null)) { yield return (i.ou.xz, de, a); break; } } }
        }

        // Les places où quelqu'un se tient, rangées par case d'un mètre.
        sealed class Tenues
        {
            const float COUDES = 0.45f; readonly Dictionary<int2, List<(Personne p, float2 ou, float de, float a)>> cases = new Dictionary<int2, List<(Personne, float2, float, float)>>();
            public void Ajouter(Personne p, float2 ou, float de, float a) { var c = (int2)math.floor(ou); if (!cases.TryGetValue(c, out var l)) cases[c] = l = new List<(Personne, float2, float, float)>(); l.Add((p, ou, de, a)); }
            // Vrai si un autre que lui s'y tient entre ces deux instants.
            public bool Prise(Personne p, float2 ou, float de, float a) { var c = (int2)math.floor(ou); for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (cases.TryGetValue(c + new int2(x, y), out var l)) foreach (var q in l) if (q.p != p && q.de < a && q.a > de && math.distance(q.ou, ou) < COUDES) return true; return false; }
        }

        // Il ne sort pas : de l'étape `k`, celles d'avant et d'après, jusqu'où il est à l'abri. Faux pour qui mène une charrette.
        static bool Rester(Personne p, int k)
        {
            var j = p.journee; if (p.charrette != null) return false; int a = k, b = k; while (a > 0 && j[a - 1].dehors) a--; while (b + 1 < j.Length && j[b + 1].dehors) b++; for (; a <= b; a++) j[a] = new Etape { debut = j[a].debut, dit = AU_LOGIS }; p.empreinte = Signer(p); return true;
        }

        // Quelqu'un qui regarde venir les charrettes.
        sealed class Regard
        {
            const float VITE = 5, COURT = 3.4f; const int PATIENTE = 100, SEUIL = 240, LOIN_AVANT = 140, TREVE = 8; // en m/s, ce dont on se rapproche au plus, et ce qu'on court au plus ; en regards, combien on attend au plus, depuis quand l'on est sorti pour rester plutôt derrière sa porte, combien plus tôt on peut commencer, et ce qui sépare deux gênes
            static readonly int[] RECULS = { 1, 2, 3, 4, 6, 8, 11, 15, 20, 28 }, SUIT = { 0, 8, 20, 40, 80, 160, 320, 640 }, LARGES = { 0, -2, -4, 8, 18 }; // en regards : d'où il s'arrête avant elle, combien il la suit avant de presser le pas, de combien il s'écarte plus tôt et revient plus tard que quand elle le gêne
            const float BORD = 4.4f; static readonly float[] PLUS = { 0, 0.2f, 0.45f, 0.8f }, AVANCES = { 0.8f, 1.5f, 2.5f, 4, 6, 9, 13 }, LOINS = { 0.4f, 0.8f, 1.2f, 1.6f, 2.1f, 2.7f, 3.4f };
            readonly float4[][] charrettes; readonly float[][] marges; readonly VoiesDeLaCite voies; readonly Tenues tenues; readonly int fin; readonly int[] viennent; // le premier regard où chacune est là
            public readonly List<Ecart> faits = new List<Ecart>(); readonly List<int> depuis = new List<int>();
            // Sa journée sans elles, regard après regard depuis `base0` : où il est, s'il est dehors, s'il mène la sienne.
            readonly List<float2> ou = new List<float2>(); readonly List<bool> dehors = new List<bool>(), mene = new List<bool>(); int base0, rang; Personne p; int sienne;
            public Regard(float4[][] charrettes, float[][] marges, VoiesDeLaCite voies, Tenues tenues) { this.charrettes = charrettes; this.marges = marges; this.voies = voies; this.tenues = tenues; fin = charrettes[0].Length - 1; viennent = charrettes.Select(c => Array.FindIndex(c, a => !math.isnan(a.x))).ToArray(); }

            void Partir(int i) { base0 = i; ou.Clear(); dehors.Clear(); mene.Clear(); }
            void Jusque(int i) { for (int k = base0 + ou.Count; k <= i; k++) { var v = Suivre(p, k * REGARD, ref rang); ou.Add(v.ou.xz); dehors.Add(v.dehors); mene.Add(p.journee[rang].mene != null); } }
            // Où il en serait à l'instant `t` de sa journée ; faux s'il est à l'abri.
            bool Ou(float t, out float2 q) { float x = t / REGARD; int i = (int)x; if (i < base0 || i + 1 > fin) { q = default; return false; } Jusque(i + 1); int k = i - base0; q = dehors[k] && dehors[k + 1] ? math.lerp(ou[k], ou[k + 1], x - i) : dehors[k] ? ou[k] : ou[k + 1]; return dehors[k] || dehors[k + 1]; }

            // Ce qu'il y a de lui à la plus proche, sauf la sienne, au-delà de ce qu'elle veut de large ; négatif s'il la frôle.
            float Loin(float2 q, int i)
            {
                const float LONG = 4.1f; float d = 1e3f; if (i > fin) return d;
                for (int c = 0; c < charrettes.Length; c++) { if (c == sienne) continue; var a = charrettes[c][i]; float l = math.distance(a.xy, q) - marges[c][i]; if (l - LONG < d) d = math.min(d, l > 10 ? l - LONG : Attelage.Loin(a.xy, a.zw, q, marges[c][i] == FROLE) - marges[c][i]); } return d;
            }
            bool Frole(float2 q, int i) => Loin(q, i) < 0;
            bool Frole(float2 q, int i, int j) { for (; i <= j; i++) if (Frole(q, i)) return true; return false; }

            // Ses écarts d'un jour, dans `faits` ; rend l'étape où il n'en trouve pas, −1 s'il s'en tire toujours.
            public int Chercher(Personne p, int sienne)
            {
                this.p = p; this.sienne = sienne; faits.Clear(); depuis.Clear(); rang = 0; var j = p.journee; int k = 0, i = 0;
                while (i < fin)
                {
                    var v = Suivre(p, i * REGARD, ref k); if (!v.dehors) { int e = k + 1; while (e < j.Length && !j[e].dehors) e++; if (e == j.Length) return -1; i = math.max(i + 1, (int)math.ceil(j[e].debut / REGARD)); continue; }
                    float d = j[k].mene != null ? VITE : Loin(v.ou.xz, i); if (d >= 0) { int saut = math.max(1, (int)(d / (VITE * REGARD))); foreach (int e in viennent) if (e > i) saut = math.min(saut, e - i); i += saut; continue; } // il en paraît une au bout d'une route : on ne l'a pas vue venir
                    int c0 = i, n = faits.Count; bool ok = Resoudre(i, i, out var x, out int apres);
                    // Il sortait à peine d'un premier écart : un seul pour les deux.
                    if (!ok && n > 0 && faits[n - 1].fin > (c0 - 60) * REGARD) { var avant = faits[n - 1]; int d0 = depuis[n - 1]; faits.RemoveAt(n - 1); depuis.RemoveAt(n - 1); ok = Resoudre(d0, c0, out x, out int plusTard); if (ok) { c0 = d0; apres = plusTard; } else { faits.Add(avant); depuis.Add(d0); } }
                    if (ok) { faits.Add(x); depuis.Add(c0); } i = apres;
                    if (!ok && sienne < 0) return k;
                }
                return -1;
            }

            // Comment il laisse passer celles qui le gêneraient de l'instant `c0` à l'instant `jusque` au moins : ce qui lui coûte le moins. Faux
            // s'il ne trouve rien.
            bool Resoudre(int c0, int jusque, out Ecart mieux, out int apres)
            {
                int k = 0; Suivre(p, c0 * REGARD, ref k); bool marche = p.journee[k].chemin != null; while (k > 0 && p.journee[k - 1].dehors) k--; int sorti = (int)math.floor(p.journee[k].debut / REGARD) - 1, tot = faits.Count > 0 ? (int)math.ceil(faits[faits.Count - 1].fin / REGARD) : 0;
                Partir(math.max(0, math.min(c0, c0 - sorti < SEUIL ? sorti : c0) - LOIN_AVANT)); tot = math.max(tot, base0 + 1); Jusque(c0); int c1 = jusque; bool roule = false;
                for (int i = c0; i <= math.min(fin - 1, c1 + TREVE); i++) { Jusque(i); if (dehors[i - base0] && Frole(ou[i - base0], i)) { c1 = math.max(c1, i); if (!roule) for (int c = 0; c < charrettes.Length; c++) roule |= c != sienne && math.distance(charrettes[c][i].xy, ou[i - base0]) < 5 && math.distance(charrettes[c][i].xy, charrettes[c][math.min(fin, i + PATIENTE)].xy) > 0.02f; } }
                mieux = default; float prix = float.MaxValue; apres = c1 + 1;

                // Il marche à côté : d'un bord ou de l'autre, un peu devant ou un peu derrière, de ce qu'il faut pour qu'elle ne le touche pas.
                float2 sens = 0; for (int c = 0; c < charrettes.Length; c++) { var a = charrettes[c][c0]; if (c != sienne && !math.isnan(a.x) && Attelage.Loin(a.xy, a.zw, ou[c0 - base0], true) < FROLE) sens = a.zw; }
                if (math.any(sens != 0)) for (int vers = 0; vers < 8; vers++)
                {
                    math.sincos(vers * math.PI / 4, out float sn, out float cs); float2 cote = sens * cs + Attelage.Gauche(sens) * sn; float faut = 0; for (int i = c0; i <= c1; i++) while (faut < BORD && dehors[i - base0] && Frole(ou[i - base0] + cote * faut, i)) faut += 0.1f;
                    foreach (float plus in PLUS) { float l = faut + plus; if (l >= prix || l > BORD) break; if (Decaler(cote * l, c0, c1, tot, out var x)) { prix = l; mieux = x; break; } }
                }
                // Qui se tenait là se range où il peut.
                if (!marche) foreach (float l in LOINS) { if (l >= prix) break; for (int a = 0; a < 16 && l < prix; a++) if (Decaler(Vers(a) * l, c0, c1, tot, out var x)) { prix = l; mieux = x; } }

                if (roule)
                {
                    // Il attend qu'elle passe : derrière sa porte, au bord de son chemin, ou à côté si elle prend toute la rue.
                    if (sorti > tot && c0 - sorti < SEUIL) Attendre(sorti, 0.2f, c1, tot, ref prix, ref mieux);
                    foreach (int recul in RECULS) { if (c0 - recul <= tot || c0 - recul <= sorti + 2) break; Attendre(c0 - recul, 0.55f + 0.05f * recul, c1, tot, ref prix, ref mieux); }
                    // Elle le suit : il se hâte devant elle.
                    foreach (float avance in AVANCES) { float cout = 0.6f + 0.35f * avance + 0.01f * (c1 - c0); if (cout >= prix) break; var x = Ecart.Devancer((c0 - 1) * REGARD, (c1 + 1) * REGARD, avance); if (x.debut >= tot * REGARD && Vaut(x, x.debut)) { prix = cout; mieux = x; } }
                }
                if (prix == float.MaxValue) return false; apres = math.max(c0 + 1, (int)math.floor(mieux.fin / REGARD)); return true;
            }
            static float2 Vers(int a) { math.sincos(a * math.PI / 8, out float s, out float c); return new float2(c, s); }

            // Un pas de côté, tenu de `c0` à `c1` ; s'il ne suffit pas, il commence plus tôt et finit plus tard.
            bool Decaler(float2 cote, int c0, int c1, int tot, out Ecart x)
            {
                float met = math.clamp(math.length(cote) / 0.95f, 0.8f, 4); x = default; foreach (int large in LARGES)
                {
                    float mi = (c0 + c1) * REGARD / 2, la = (c0 - large - 0.5f) * REGARD, lache = (c1 + large + 0.5f) * REGARD; if (large < 0) { if (la > mi) continue; } float part = math.max(tot * REGARD, la - met); if (la - part < 0.3f) { if (large > 0) return false; la = part + 0.3f; } x = Ecart.Decaler(cote, new float4(part, la, lache, lache + met)); if (Vaut(x, part)) return !Serre(cote, (int)(la / REGARD), (int)(lache / REGARD));
                }
                return false;
            }
            // Vrai si, de ce pas de côté, il se tiendrait un moment à la place d'un autre.
            bool Serre(float2 cote, int de, int a) { for (int i = math.max(de, base0 + 1); i <= a; i++) { int k = i - base0; Jusque(i); if (dehors[k] && math.distance(ou[k], ou[k - 1]) < 0.01f && tenues.Prise(p, ou[k] + cote, i * REGARD, i * REGARD)) return true; } return false; }
            // Il s'arrête à l'instant `s`, le moins longtemps qu'il peut.
            void Attendre(int s, float cout, int c1, int tot, ref float prix, ref Ecart mieux)
            {
                bool la = Ou(s * REGARD, out var q); for (int i = s + 2; i < s + PATIENTE && i < fin; i += 2) foreach (int suit in SUIT)
                    {
                        float c = cout + 0.03f * (i - s) + 0.002f * suit; if (c >= prix) { if (suit == 0) return; break; } var x = Ecart.Attendre(s * REGARD, i * REGARD, (i + suit) * REGARD); if (x.fin < c1 * REGARD) continue; if (!Vaut(x, x.horloge.z)) { if (gene < x.horloge.w) break; continue; }
                        if ((!la || !Frole(q, s, i) && !tenues.Prise(p, q, s * REGARD, i * REGARD)) && Vaut(x, x.debut)) { prix = c; mieux = x; return; }
                        if (la) foreach (float l in LOINS) { if (c + 0.6f * l >= prix) break; float met = math.clamp(l / 0.95f, 0.8f, 2.6f); if (x.horloge.y - met < tot * REGARD) break; for (int a = 0; a < 16; a++) { float2 v = Vers(a) * l; if (!voies.Libre(q + v) || Frole(q + v, s, i) || tenues.Prise(p, q + v, s * REGARD, i * REGARD)) continue; var y = x.Ranger(v, met); if (Vaut(y, y.debut)) { prix = c + 0.6f * l; mieux = y; break; } } }
                        return;
                    }
            }

            float gene; // quand ce qu'on vient d'essayer n'allait plus
            // Vrai si, de l'instant `des` à la fin de cet écart, nulle charrette ne le frôle, le sol ne lui manque pas et il ne court pas plus qu'il ne
            // peut. Tant qu'il est dedans, rien ne le gêne ; tant qu'il mène la sienne, il ne la quitte pas.
            bool Vaut(in Ecart x, float des)
            {
                if (x.fin >= (fin - 1) * REGARD) return false; float2 avant = float.NaN; float loin = math.length(x.cote);
                for (int i = (int)math.ceil(des / REGARD); i <= (int)math.ceil(x.fin / REGARD); i++)
                {
                    float t = math.min(i * REGARD, x.fin), ici = x.Instant(t, out _); gene = t; if (!Ou(ici, out var q)) { avant = float.NaN; continue; } if (sienne >= 0 && (mene[(int)(ici / REGARD) - base0] || x.sorte != 0 && !math.isnan(charrettes[sienne][i].x))) return false; float part = x.Part(t, out _); float2 la = q + x.cote * part;
                    if (Frole(la, i) || math.distance(la, avant) > COURT * REGARD || part * loin > 0.12f && !voies.Libre(la)) return false; avant = la;
                }
                return true;
            }
        }
    }
}
