using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Ce qu'une charrette fait d'un instant au suivant : elle roule d'un quai à l'autre, ou elle attend pendant qu'on la charge ou qu'on la vide.
    public struct Trait
    {
        public float debut;                                         // en secondes depuis le lever du jour
        public Roulage roule; public float3 ou; public float2 sens; // nul à l'arrêt ; où elle se tient alors
        public string charge; public int nombre; public bool monte; public float[] quand; // ce qu'elle porte en commençant ; si on la charge ou si on la vide, et l'instant de chaque prise
        public float gauche, droite, foulees;                       // ce qu'ont roulé ses roues et marché sa bête depuis le matin, quand il commence
        public int Porte(float t) { int n = 0; if (quand != null) while (n < quand.Length && quand[n] <= t) n++; return monte ? nombre + n : nombre - n; }
    }

    // Une charrette à un instant : où est son essieu, ce qu'elle porte ; le trajet qu'elle suit, et où elle en est.
    public struct Allant { public bool dehors; public float3 ou; public float2 sens; public Roulage roule; public float foulee, allure, gauche, droite, foulees, presence; public string charge; public int nombre; }

    // Une charrette d'un jour : elle vient d'une route, sert ses portes et s'en retourne. Le monde dit ce qui se porte et combien ; l'heure et
    // la rue sont de l'affichage.
    public sealed class Charrette
    {
        public const float PARAIT = 8; // en mètres : au bout d'une route, elle se dessine peu à peu
        public Personne meneur; public int robe; public Trait[] journee; public float fin; public uint empreinte;
        public readonly List<(AtelierLu atelier, ChantierVu chantier, Halte porte, string quoi, bool sort, int charges)> portees = new List<(AtelierLu, ChantierVu, Halte, string, bool, int)>(); // ce qu'on lui a pris ou laissé à chaque porte, en charges d'homme
        public IEnumerable<string> Dites => portees.Select(x => PeupleDeLaCite.Dire(x.quoi)).Distinct(); // ce qu'elle porte dans sa journée, en mots

        public Allant Voir(float t, ref int k)
        {
            if (t < journee[0].debut || t >= fin) return default; if (k >= journee.Length || journee[k].debut > t) k = 0; while (k + 1 < journee.Length && journee[k + 1].debut <= t) k++;
            var j = journee[k]; var a = new Allant { dehors = true, presence = 1, charge = j.charge, nombre = j.Porte(t), gauche = j.gauche, droite = j.droite, foulees = j.foulees }; if (j.roule == null) { a.ou = j.ou; a.sens = j.sens; return a; }
            var r = j.roule; int i = r.Rang(t - j.debut, out float u); a.roule = r; float2 ici = r.Essieu(i, u); a.ou = new float3(ici.x, math.lerp(r.ou[i].y, r.ou[i + 1].y, u), ici.y); a.sens = math.normalize(math.lerp(r.sens[i], r.sens[i + 1], u)); a.gauche += math.lerp(r.gauche[i], r.gauche[i + 1], u); a.droite += math.lerp(r.droite[i], r.droite[i + 1], u); a.foulee = math.lerp(r.foulees[i], r.foulees[i + 1], u); a.foulees += a.foulee;
            a.allure = math.sqrt(math.lerp(r.vitesse[i] * r.vitesse[i], r.vitesse[i + 1] * r.vitesse[i + 1], u)); float fait = r.Longueur * (i + u) / (r.ou.Length - 1); if (k == 0) a.presence = math.saturate(fait / PARAIT); if (k == journee.Length - 1) a.presence = math.min(a.presence, math.saturate((r.Longueur - fait) / PARAIT)); return a;
        }

        // La place qu'elle tient à cet instant, puis celle de chaque moment qui vient, d'un `MOMENT` à l'autre : de quoi lui laisser le passage à temps.
        public const float MOMENT = 0.4f;
        public void Tenir(float t, int k, Emprise[] places) { for (int n = 0; n < places.Length; n++) { var a = Voir(t + n * MOMENT, ref k); places[n] = a.dehors ? Attelage.Emprise(a.ou.xz, a.sens, -0.15f) : places[math.max(0, n - 1)]; } }
    }

    // Où une charrette s'arrête pour servir une porte, et ce qu'y marche son meneur : de la tête de la bête au cul de la charrette, puis de là
    // à la porte.
    public sealed class Place { public Quai quai; public float prix; public Halte porte; public Chemin recule, sert; }

    // Les charrettes : lesquelles viennent aujourd'hui, par où, et à quelle heure pour ne se gêner nulle part.
    public sealed partial class PeupleDeLaCite
    {
        public readonly List<Charrette> Charrettes = new List<Charrette>();
        public const int PLEINE = 8, ROULENT = 8;            // les charges d'homme que tient une charrette ; combien il en vient, quand la ville mange à sa faim
        const int MAIGRE = 3, DE_RESTE = 3; const float MATIN = 6.4f, SOIR = 19, ATTELLE = 18, DETELLE = 12; // on ne se dérange pas pour moins ; combien on en prépare de plus, pour celles qui ne trouvent pas leur heure ; entre quelles heures elles roulent ; ce qu'il faut, hors de vue, pour atteler et dételer
        const float A_LA_HALLE = 22, A_LA_PORTE = 14;        // à combien de mètres d'une porte on s'arrête ; de plus loin à la halle, aux forges, et devant un chantier, dont les tas prennent souvent la rue

        // Une porte où elle s'arrête : ce qu'elle y laisse, ce qu'elle y prend.
        sealed class Escale { public IReadOnlyList<Halte> portes; public float portee = A_LA_PORTE; public AtelierLu atelier; public ChantierVu chantier; public string vers, laisse, prend; public int laisses, prises; }
        sealed class Tournee { public int graine; public readonly List<Escale> escales = new List<Escale>(); public Halte vient, va; public Quai entree, sortie; public Roulage[] roules; public Place[] places; }

        // Ce que tient l'épaule d'un homme, pour chaque chose que porte une charrette, et comment il en parle.
        static readonly Dictionary<string, (string epaule, string dit)> MATIERES = new Dictionary<string, (string, string)>
        {
            { "farine", ("sac", "de la farine") }, { "grain", ("sac", "du grain") }, { "bois", ("fagot", "du bois") }, { "fagots", ("fagot", "des fagots") }, { "charbon", ("sac", "du charbon et du fer") }, { "pierre", ("sac", "de la pierre") }, { "planches", ("planches", "des planches") },
        };

        public static string Dire(string quoi) => MATIERES[quoi].dit;

        readonly Dictionary<AtelierLu, double> charries = new Dictionary<AtelierLu, double>(); // les kilos qu'une charrette porte pour un atelier à la halle : ses porteurs ne les portent pas deux fois

        double Coule(string poste, string bien) => monde.Flux.TryGetValue(poste, out var biens) && biens.TryGetValue(bien, out double kg) ? kg : 0;
        // Ce qu'un atelier a employé hier d'une matière : la part que la ville en met dans ce qu'il fait.
        double Employe(AtelierLu a, string matiere, string produit) { double fait = Coule("fait", produit); return fait > 0 ? a.FaitKg * Coule("employe", matiere) / fait : 0; }
        static int Charges(double kg) => (int)math.ceil(kg / CHARGE_KG - 1e-6);

        void Charrois()
        {
            if (lieux.Halle.Count == 0 || monde.Metiers.Any(m => m.Arret == "hors_les_murs")) return; // on nous assiège : rien n'entre
            int nombre = (int)math.round(ROULENT * (1 - 0.6f * Faim)); var tournees = Tournees().ToList(); Router(tournees); var prises = tournees.Where(t => t.vient != null).Take(nombre + DE_RESTE).ToList(); var passent = new bool[prises.Count];
            Parallel.For(0, prises.Count, new ParallelOptions { MaxDegreeOfParallelism = math.max(1, Environment.ProcessorCount / 2) }, k => passent[k] = Tracer(prises[k], 0, prises[k].entree));
            var placees = new List<float4[]>(); for (int k = 0; k < prises.Count && Charrettes.Count < nombre; k++) if (passent[k]) Placer(prises[k], placees);
        }

        // ---------- Ce qui se porte ----------

        // Une tournée de chaque sorte, puis une autre, tant que le monde a de quoi les charger.
        IEnumerable<Tournee> Tournees()
        {
            var halle = new Escale { portes = lieux.Halle, portee = A_LA_HALLE }; var sortes = new List<Queue<Tournee>>(); var ouverts = monde.Ateliers.Where(a => a.Ouvert && a.Bras > 0 && a.FaitKg > 0).OrderByDescending(a => a.FaitKg).ThenBy(a => a.Lot).ToList();
            Escale A(AtelierLu a, IReadOnlyList<Halte> portes, string vers) => new Escale { portes = portes, atelier = a, vers = vers }; Escale La(AtelierLu a) => new Escale { portes = halle.portes, portee = halle.portee, atelier = a, vers = "à la halle" }; Tournee Suite(int graine, params Escale[] e) { var t = new Tournee { graine = graine }; t.escales.AddRange(e); return t; }
            // Du moulin à la halle, la farine ; de la halle au moulin, le grain.
            var farines = new Queue<Tournee>(); var grains = new Queue<Tournee>(); foreach (var a in ouverts.Where(a => a.Usage == "moulin" && a.Commun != null && lieux.Communs.ContainsKey(a.Commun)))
            {
                var porte = lieux.Communs[a.Commun].Where(h => h.sorte == "porte").ToList(); if (porte.Count == 0) continue; int farine = Charges(a.FaitKg), grain = Charges(Employe(a, "grain", "farine"));
                for (int k = 0; k < 3; k++)
                {
                    if (farine >= MAIGRE) { var ici = A(a, porte, "au moulin"); var la = La(a); ici.prend = la.laisse = "farine"; ici.prises = la.laisses = math.min(PLEINE, farine); farine -= ici.prises; farines.Enqueue(Suite(1000 + k, ici, la)); }
                    if (grain >= MAIGRE) { var ici = La(a); var la = A(a, porte, "au moulin"); ici.prend = la.laisse = "grain"; ici.prises = la.laisses = math.min(PLEINE, grain); grain -= ici.prises; grains.Enqueue(Suite(2000 + k, ici, la)); }
                }
            }
            // Du dehors à la scierie, le bois ; de la scierie à la halle, ses planches.
            var scieries = new Queue<Tournee>(); foreach (var a in ouverts.Where(a => a.Usage == "scierie" && a.Commun == null && lieux.Portes.ContainsKey(a.Lot)))
            {
                int bois = Charges(Employe(a, "bois", "planches")), planches = Charges(a.FaitKg); var ici = A(a, new[] { lieux.Portes[a.Lot] }, "à la scierie"); if (bois > 0) { ici.laisse = "bois"; ici.laisses = math.min(PLEINE, bois); } ici.prend = "planches"; ici.prises = math.min(PLEINE, planches); var la = La(a); la.laisse = "planches"; la.laisses = ici.prises; scieries.Enqueue(Suite(a.Lot, ici, la));
            }
            // Du dehors au four, ses fagots ; aux forges d'un même coin, le charbon et le fer d'une journée.
            var fours = new Queue<Tournee>(); foreach (var a in ouverts.Where(a => a.Usage == "four" && a.Commun == null && lieux.Portes.ContainsKey(a.Lot))) { int n = math.min(PLEINE, Charges(Employe(a, "fagots", PAIN))); if (n < MAIGRE) continue; var ici = A(a, new[] { lieux.Portes[a.Lot] }, "au four"); ici.laisse = "fagots"; ici.laisses = n; fours.Enqueue(Suite(a.Lot, ici)); }
            var forges = new Queue<Tournee>(); var enclumes = ouverts.Where(a => a.Usage == "forge" && a.Commun == null && lieux.Portes.ContainsKey(a.Lot)).ToList();
            foreach (var a in enclumes.OrderByDescending(a => Voisines(enclumes, a).Count).ThenBy(a => a.Lot).Take(1)) { int n = math.min(PLEINE, Charges(Voisines(enclumes, a).Sum(b => Employe(b, "charbon", "outils") + Employe(b, "fer", "outils")))); if (n == 0) continue; var ici = A(a, Voisines(enclumes, a).Select(b => lieux.Portes[b.Lot]).ToList(), "aux forges"); ici.portee = A_LA_HALLE; ici.laisse = "charbon"; ici.laisses = n; forges.Enqueue(Suite(a.Lot, ici)); }
            // Aux chantiers, ce qu'ils attendent encore : la pierre et le bois du dehors, les planches de la halle.
            var chantiers = new Queue<Tournee>(); foreach (var c in lieux.Chantiers.Where(c => c.attend != null && Charges(c.attendKg) >= MAIGRE).OrderBy(c => c.identifiant))
            {
                var tas = c.tas.Concat(c.libres).Where(h => !h.dedans && !h.echelle).ToList(); if (tas.Count == 0) continue; var ici = new Escale { portes = tas, portee = A_LA_HALLE, chantier = c, vers = "au chantier", laisse = c.attend, laisses = math.min(PLEINE, Charges(c.attendKg)) }; int graine = 5000 + (int)(c.identifiant % 1000);
                if (c.attend != "planches") chantiers.Enqueue(Suite(graine, ici)); else { var la = La(null); la.chantier = c; la.prend = "planches"; la.prises = ici.laisses; chantiers.Enqueue(Suite(graine, la, ici)); }
            }
            sortes.AddRange(new[] { farines, scieries, chantiers, fours, forges, grains }); while (sortes.Any(s => s.Count > 0)) foreach (var s in sortes) if (s.Count > 0) yield return s.Dequeue();
        }
        List<AtelierLu> Voisines(List<AtelierLu> eux, AtelierLu a) => eux.Where(b => math.distance(lieux.Portes[a.Lot].abord, lieux.Portes[b.Lot].abord) < 60).ToList();

        // ---------- Par où ----------

        // Les routes par où chacune vient et s'en va : ce qui fait le moins de chemin, à elle et à qui la mène. On en change quand plusieurs
        // prennent déjà la même, et surtout quand elles y roulent à contresens : elles ne se croisent pas partout.
        void Router(List<Tournee> tournees)
        {
            const float SUIT = 60, CROISE = 200; var bouts = new List<(Halte route, Quai entre, Quai sort, Foyer f)>(); foreach (var h in lieux.Sorties) if (lieux.Bout(h, false, out var entre) && lieux.Bout(h, true, out var sort)) bouts.Add((h, entre, sort, Meneur(h))); int n = bouts.Count; var viennent = new int[n]; var vont = new int[n];
            float Loin(Escale e, Halte route) { var h = e.portes[0]; var c = h.lot >= 0 && h.sorte == "porte" ? chemins.Depuis(h.lot, route) : chemins.Entre(h, route); return c == null ? float.MaxValue : c.Longueur; }
            foreach (var t in tournees)
            {
                float mieux = float.MaxValue; int d = -1, a = -1; var loin = bouts.Select(x => (Loin(t.escales[0], x.route), Loin(t.escales[t.escales.Count - 1], x.route))).ToArray();
                for (int i = 0; i < n; i++) if (bouts[i].f != null) for (int j = 0; j < n; j++)
                {
                    var rentre = chemins.Depuis(bouts[i].f.lot, bouts[j].route); if (rentre == null) continue; float l = chemins.Depuis(bouts[i].f.lot, bouts[i].route).Longueur + rentre.Longueur + loin[i].Item1 + loin[j].Item2 + SUIT * (viennent[i] + vont[j]) + CROISE * (vont[i] + viennent[j] + (i == j ? 1 : 0)); if (l < mieux) { mieux = l; d = i; a = j; }
                }
                if (d < 0) continue; t.vient = bouts[d].route; t.entree = bouts[d].entre; t.va = bouts[a].route; t.sortie = bouts[a].sort; viennent[d]++; vont[a]++;
            }
        }

        // Qui irait chercher une charrette au bout de cette route : un paysan que rien n'occupe, et qui loge le plus près.
        Foyer Meneur(Halte route) => foyers.Where(x => !x.pris[0] && x.atelier < 0 && x.metier == PAYSANS && !x.Oisif).OrderBy(x => math.distance(x.porte, route.abord)).ThenBy(x => x.lot).ThenBy(x => x.rang).Take(6).FirstOrDefault(x => chemins.Depuis(x.lot, route) != null);

        // Ses trajets à partir de sa porte `k`, d'un quai à l'autre ; faux si elle ne passe pas. D'un quai d'où elle ne va pas plus loin, on
        // en essaie un autre.
        bool Tracer(Tournee t, int k, Quai ici)
        {
            const int ESSAIS = 3; int n = t.escales.Count; t.roules = t.roules ?? new Roulage[n + 1]; t.places = t.places ?? new Place[n]; if (k == n) { t.roules[n] = chemins.Sortir(ici, t.sortie); return t.roules[n] != null; }
            for (int essai = 0, sauf = 0; essai < ESSAIS; essai++) { t.roules[k] = chemins.Rouler(ici, k == 0, t.escales[k].portes, t.escales[k].portee, sauf, out t.places[k], out int rang); if (t.roules[k] == null) return false; if (Tracer(t, k + 1, t.places[k].quai)) return true; sauf |= 1 << rang; }
            return false;
        }

        // ---------- À quelle heure ----------

        const float INSTANT = 0.5f, ECART = 0.2f; // de deux regards ; ce que deux charrettes laissent chacune entre elles

        // Trouve à une tournée son meneur et son heure ; si le jour n'y suffit pas, elle porte moins ; si elle en gêne toujours une autre, elle ne vient pas.
        void Placer(Tournee t, List<float4[]> placees)
        {
            var f = Meneur(t.vient); if (f == null || chemins.Depuis(f.lot, t.va) == null) return;
            var p = Naitre(f, 0, null, true); p.poste = "charroi"; p.boue = 1; var r = new Random(Hash(t.graine, 0, 70)); float part = r.NextFloat(); int robe = r.NextInt(3); var releves = t.roules.Select(Relever).ToArray(); var sans = new float[t.escales.Count];
            // Une porte n'est pas prise plus de `TIENT` secondes pour ce qu'on y laisse, ni autant pour ce qu'on y prend : si elle est loin, on porte moins.
            const float TIENT = 210; int tient = t.places.Min(q => (int)(TIENT / (2 * q.sert.Longueur / 1.15f + PRISE + POSE_LA)));
            for (int plein = math.clamp(tient, MAIGRE, PLEINE); plein >= MAIGRE; plein -= plein > 6 ? 1 : 2)
            {
                var essai = Derouler(t, p, 0, sans, plein, out _, out float va, out float rentre); var arrets = new float[t.escales.Count]; for (int k = 0, e = -1; k < essai.journee.Length; k++) { if (essai.journee[k].roule != null) { e++; continue; } arrets[e] += (k + 1 < essai.journee.Length ? essai.journee[k + 1].debut : essai.fin) - essai.journee[k].debut; }
                float tot = math.max(A(MATIN), A(6.03f) + va + ATTELLE + r.NextFloat(0, 20)), tard = math.min(A(SOIR), JOUR - 12 - rentre - DETELLE); if (tot + essai.fin > tard) continue; if (!Caler(t, releves, arrets, placees, tot, tard, math.lerp(tot, tard - essai.fin, part), out float debut, out var attentes)) continue;
                var c = Derouler(t, p, debut, attentes, plein, out var j, out _, out _); c.robe = robe; c.empreinte = Signer(c); p.charrette = c; j.Clore(); Charrettes.Add(c); placees.Add(Relever(c, INSTANT)); foreach (var x in c.portees) if (x.atelier != null && x.sort && x.quoi != "grain") { charries.TryGetValue(x.atelier, out double deja); charries[x.atelier] = deja + math.min(x.charges * CHARGE_KG, x.atelier.FaitKg); }
                for (int k = 0, e = -1; k < c.journee.Length; k++) if (c.journee[k].roule != null) e++; else { float de = c.journee[k].debut - 4, a = c.journee[k + 1].debut + 4; Reserver(Attelage.Emprise(c.journee[k].ou.xz, c.journee[k].sens, 0.55f), de, a); Occuper(t.places[e].porte, de, a); } return;
            }
            f.pris[0] = false;
        }

        static float4[] Relever(Roulage r) { var p = new float4[(int)math.ceil(r.Duree / INSTANT) + 1]; for (int k = 0; k < p.Length; k++) { float2 ou = r.Ou(k * INSTANT, out var cap); p[k] = new float4(ou, cap); } return p; }
        static float4[] Relever(Charrette c, float pas) { var p = new float4[(int)(JOUR / pas) + 1]; int rang = 0; for (int k = 0; k < p.Length; k++) { var a = c.Voir(k * pas, ref rang); p[k] = a.dehors ? new float4(a.ou.xz, a.sens) : new float4(float.NaN); } return p; }
        static bool Gene(float4 p, int k, List<float4[]> placees)
        {
            const float LOIN = 8.8f; if (k < 0) return false; foreach (var q in placees) if (k < q.Length && math.distancesq(q[k].xy, p.xy) < LOIN * LOIN && Emprise.Touchent(Attelage.Emprise(p.xy, p.zw, ECART), Attelage.Emprise(q[k].xy, q[k].zw, ECART))) return true; return false;
        }

        // L'heure où elle paraît, au plus près de celle qu'on voudrait, et ce qu'elle attend à chaque quai pour laisser passer les autres.
        bool Caler(Tournee t, float4[][] roules, float[] arrets, List<float4[]> placees, float tot, float tard, float voulu, out float debut, out float[] attentes)
        {
            const float PAS = 14, ATTEND = 5, PATIENTE = 150; int n = arrets.Length; attentes = new float[n]; debut = voulu; float reste = tard - tot; for (int k = 0; k <= n; k++) reste -= t.roules[k].Duree + (k < n ? arrets[k] : 0);
            bool Passe(int k, float de) { int i = (int)math.round(de / INSTANT); for (int q = 0; q < roules[k].Length; q++) if (Gene(roules[k][q], i + q, placees)) return false; return true; }
            bool Tient(int k, float de, float a) { var p = t.places[k].quai; for (float s = de; s <= a; s += INSTANT) if (Gene(new float4(p.ou, p.sens), (int)math.round(s / INSTANT), placees)) return false; return true; }
            for (int essai = 0; essai < 2 * (int)math.ceil((reste + PAS) / PAS); essai++)
            {
                debut = voulu + ((essai & 1) == 0 ? 1 : -1) * ((essai + 1) / 2) * PAS; if (debut < tot || debut > tot + reste) continue; float ici = debut; bool bon = Passe(0, ici); ici += t.roules[0].Duree;
                for (int k = 0; k < n && bon; k++)
                {
                    float vient = ici; ici += arrets[k]; bon = Tient(k, vient, ici); attentes[k] = 0; while (bon && !Passe(k + 1, ici + attentes[k])) { attentes[k] += ATTEND; bon = attentes[k] <= PATIENTE && Tient(k, ici + attentes[k] - ATTEND, ici + attentes[k]); } ici += attentes[k] + t.roules[k + 1].Duree;
                }
                if (bon && ici <= tard) return true;
            }
            return false;
        }

        // Personne ne se tient là où elle attend : ni qui marchande, ni qui cause, ni qui dépose.
        Halte[] tenables;
        void Reserver(Emprise e, float a, float b)
        {
            tenables = tenables ?? new[] { lieux.Halle, lieux.Chalands, lieux.Causettes, lieux.Puits, lieux.Aumones, lieux.Jeux, lieux.Lavoirs }.SelectMany(l => l).Concat(lieux.Devantures.Values).Concat(lieux.Communs.Values.SelectMany(l => l)).Concat(lieux.Chantiers.SelectMany(c => c.postes.Concat(c.tas))).Where(h => !h.dedans).ToArray(); foreach (var h in tenables) if (e.Distance(h.ou.xz) < 0) Prendre(h, a, b);
        }

        // ---------- La journée d'un meneur et de sa charrette ----------

        public const string MENER = "mener";      // le geste de qui tient sa bête par la longe
        const float PRISE = 2.2f, POSE_LA = 2.4f; // en secondes : pour prendre une charge dans la charrette ou l'y mettre ; pour la poser

        // Il va la chercher au bout d'une route, la mène à chaque porte, la vide, la recharge, la remet au bout d'une autre et rentre chez lui.
        // `debut` : quand elle paraît ; `plein` : au plus ce qu'elle porte. `va`, `rentre` : ce qu'il met à venir de chez lui, et à y retourner.
        Charrette Derouler(Tournee t, Personne p, float debut, float[] attentes, int plein, out Journal j, out float va, out float rentre)
        {
            var c = new Charrette { meneur = p }; var suite = new List<Trait>(); j = new Journal(this, p); Chemin aller = chemins.Depuis(p.lot, t.vient), retour = chemins.Depuis(p.lot, t.va); va = j.Duree(aller, "marche"); rentre = j.Duree(retour, "marche"); int n = t.escales.Count; var marche = new Acte("marche", null, "Va chercher sa charrette");
            j.Attendre(debut - ATTELLE - va); j.Marcher(aller, false, marche, true, true); j.Rentrer("Hors de vue, à l'attelage"); j.t = debut; string charge = t.escales[0].laisse; int porte = math.min(plein, t.escales[0].laisses);
            for (int k = 0; k <= n; k++)
            {
                var r = t.roules[k]; string dit = porte == 0 ? "Mène sa charrette à vide" : "Mène " + MATIERES[charge].dit + (k < n ? " " + t.escales[k].vers : ""); suite.Add(new Trait { debut = j.t, roule = r, charge = porte > 0 ? charge : null, nombre = porte }); j.Mener(r, new Acte(MENER, null, dit), k == 0, k == n); if (k == n) break;
                var e = t.escales[k]; var la = t.places[k]; var q = la.quai; int fin = r.ou.Length - 1; Halte devant = new Halte { ou = r.meneur[fin], cap = LieuxDeLaCite.Cap(q.sens) }, derriere = new Halte { ou = la.recule.points[la.recule.points.Length - 1], cap = LieuxDeLaCite.Cap(q.sens) };
                var pas = new Acte("marche", null, e.laisses > 0 ? "Décharge sa charrette" : "Charge sa charrette"); suite.Add(new Trait { debut = j.t, ou = r.ou[fin], sens = q.sens, charge = porte > 0 ? charge : null, nombre = porte }); j.Tenir(devant, 1.6f, new Acte("debout", null, pas.dit)); j.Marcher(la.recule, false, pas);
                if (e.laisses > 0 && porte > 0) { c.portees.Add((e.atelier, e.chantier, la.porte, charge, false, porte)); var quand = new float[porte]; Vider(j, la, derriere, MATIERES[charge].epaule, quand); var x = suite[suite.Count - 1]; x.quand = quand; suite[suite.Count - 1] = x; porte = 0; }
                if (e.prises > 0)
                {
                    charge = e.prend; int prend = math.min(plein, e.prises); c.portees.Add((e.atelier, e.chantier, la.porte, charge, true, prend)); var quand = new float[prend]; if (porte == 0 && e.laisses > 0) suite.Add(new Trait { debut = j.t, ou = r.ou[fin], sens = q.sens }); Remplir(j, la, derriere, MATIERES[charge].epaule, quand); var x = suite[suite.Count - 1]; x.charge = charge; x.nombre = 0; x.monte = true; x.quand = quand; suite[suite.Count - 1] = x; porte = prend;
                }
                pas.dit = "Repart avec sa charrette"; j.Marcher(la.recule, true, pas); j.Tenir(devant, 1.4f + attentes[k], new Acte("debout", null, attentes[k] > 4 ? "Laisse passer une charrette" : pas.dit));
            }
            c.fin = j.t; j.Rentrer("Hors de vue, dételle sa bête"); j.t += DETELLE; j.Marcher(retour, true, RENTRE, true, true); j.Rentrer(); c.journee = suite.ToArray();
            for (int k = 1; k < suite.Count; k++) { var a = c.journee[k - 1]; float g = a.gauche, d = a.droite, f = a.foulees; if (a.roule != null) { int b = a.roule.ou.Length - 1; g += a.roule.gauche[b]; d += a.roule.droite[b]; f += a.roule.foulees[b]; } c.journee[k].gauche = g; c.journee[k].droite = d; c.journee[k].foulees = f; } return c;
        }
        // Une charge après l'autre, du cul de la charrette à la porte.
        static void Vider(Journal j, Place la, Halte derriere, string epaule, float[] quand)
        {
            for (int i = 0; i < quand.Length; i++) { j.Tenir(derriere, PRISE, new Acte("maconner", null, "Décharge sa charrette")); quand[i] = j.t - PRISE * 0.3f; j.Marcher(la.sert, false, new Acte("porter", epaule, "Décharge sa charrette"), false, la.porte.dedans); Poser(j, la, "Décharge sa charrette"); j.Marcher(la.sert, true, new Acte("marche", null, "Décharge sa charrette"), la.porte.dedans); }
        }
        static void Remplir(Journal j, Place la, Halte derriere, string epaule, float[] quand)
        {
            for (int i = 0; i < quand.Length; i++) { j.Marcher(la.sert, false, new Acte("marche", null, "Charge sa charrette"), false, la.porte.dedans); Poser(j, la, "Charge sa charrette"); j.Marcher(la.sert, true, new Acte("porter", epaule, "Charge sa charrette"), la.porte.dedans); j.Tenir(derriere, PRISE, new Acte("maconner", null, "Charge sa charrette")); quand[i] = j.t - PRISE * 0.6f; }
        }
        static void Poser(Journal j, Place la, string dit)
        {
            if (la.porte.dedans) { j.Rentrer(dit); j.t += POSE_LA; return; } var c = la.sert; j.Tenir(new Halte { ou = c.points[c.points.Length - 1], cap = LieuxDeLaCite.Cap(math.normalizesafe(c.Fin - c.points[c.points.Length - 2].xz, new float2(0, 1))) }, POSE_LA, new Acte("maconner", null, dit));
        }
        static uint Signer(Charrette c)
        {
            uint h = math.hash(new float3(c.robe, c.fin, c.meneur.Cle)); foreach (var a in c.journee) h = math.hash(new uint4(h, math.hash(new float4(a.debut, a.roule == null ? a.ou : a.roule.ou[a.roule.ou.Length - 1])), (uint)a.nombre * 7 + (uint)(a.quand?.Length ?? 0), (uint)(a.charge?.Length ?? 0) + (a.monte ? 100u : 0))); return h;
        }
    }
}
