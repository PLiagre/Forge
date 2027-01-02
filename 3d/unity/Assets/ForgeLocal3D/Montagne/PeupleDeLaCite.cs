using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Ce que quelqu'un fait d'un instant au suivant : il marche, il se tient quelque part, ou la rue ne le voit pas.
    public struct Etape
    {
        public float debut;                                                     // en secondes depuis le lever du jour
        public bool dehors, parait, disparait;                                  // la rue le voit ; il passe une porte en commençant, en finissant
        public Chemin chemin; public bool retour; public float allure, foulee;  // en marche : son chemin, s'il le remonte, sa vitesse, et les mètres que son geste avance par seconde
        public Roulage mene;                                                    // la charrette qu'il mène : il marche à la tête de sa bête
        public float3 ou; public float cap;                                     // sur place : où, et vers où il regarde
        public string geste, charge, dit;
    }

    // Un habitant : la maison et le foyer où il vit, le métier que le monde donne à ce foyer, et sa journée.
    public sealed class Personne
    {
        public int lot, foyer, membre; public string metier, role;
        public int atelier = -1; public string poste;  // le rang de l'atelier ou de la boutique qui l'emploie ; où il travaille aujourd'hui, nul s'il ne travaille pas
        public ChantierVu chantier;                    // celui qui l'a embauché
        public Charrette charrette;                    // celle qu'il mène aujourd'hui
        public Ecart[] ecarts; public Func<float2, float> sol; public float pas; // comment il laisse passer celles qu'il croise, nul s'il n'en croise pas ; le sol où il s'écarte, et ce qu'il y marche, m/s
        public int ouvrage = -1;                       // celui où travaille son foyer, ouvert ou fermé, même s'il n'y va pas lui-même
        public int corps; public float taille, ecart, phase, maigreur, boue; public Color chaperon, robe, chausses, cheveux;
        public Etape[] journee; public uint empreinte; // la même d'une composition à l'autre tant que sa journée ne change pas ; sa maigreur n'en est pas
        public long Cle => (long)lot * 1000 + foyer * 10 + membre;
    }

    // Quelqu'un à un instant : où il est, vers où il regarde, son geste et celui qu'il quitte.
    public struct Instant { public bool dehors; public float3 ou; public float cap, presence, temps, tempsAvant, neuf; public string geste, charge, gesteAvant, dit; }

    // Les chemins d'une ville, gardés d'une composition à l'autre : une porte et un but donnent toujours le même.
    public sealed class Itineraires
    {
        const float A_COTE = 200; // un but de quartier : on n'y vient pas de plus loin
        public readonly LieuxDeLaCite Lieux;
        readonly Dictionary<float2, VoiesDeLaCite.Champ> champs = new Dictionary<float2, VoiesDeLaCite.Champ>(), proches = new Dictionary<float2, VoiesDeLaCite.Champ>();
        readonly Dictionary<(int, Halte), Chemin> depuis = new Dictionary<(int, Halte), Chemin>(); readonly Dictionary<(Halte, Halte), Chemin> entre = new Dictionary<(Halte, Halte), Chemin>();
        public int Nombre => depuis.Count + entre.Count;

        // Ce où l'on vient de toute la ville se garde ; les buts de quartier servent à une première composition, puis `Alleger` les rend.
        public Itineraires(LieuxDeLaCite lieux)
        {
            Lieux = lieux; Calculer(new[] { lieux.Puits, lieux.Lavoirs, lieux.Chalands, lieux.Etals, lieux.Etalages, lieux.Halle, lieux.Eglises, lieux.Sorties, lieux.Champs, lieux.Aumones }.Concat(lieux.Communs.Values).Concat(lieux.Chantiers.Select(c => c.postes)).Concat(lieux.Chantiers.Select(c => c.tas)).SelectMany(l => l), champs, 0);
            Calculer(new[] { lieux.Bancs, lieux.Causettes, lieux.Jeux, lieux.Besognes, lieux.Planches, lieux.Public }.SelectMany(l => l).Concat(lieux.Devantures.Values).Concat(lieux.Etablis.Values), proches, A_COTE);
            lieux.OuvrirAuxCharrettes(lieux.Chalands.Concat(lieux.Halle).Concat(lieux.Eglises).Select(h => champs[h.abord]).Distinct().ToList());
        }
        // Sur la moitié des processeurs : le jeu dessine pendant ce temps.
        void Calculer(IEnumerable<Halte> haltes, Dictionary<float2, VoiesDeLaCite.Champ> ou, float portee)
        {
            var buts = haltes.Select(h => h.abord).Distinct().Where(b => !champs.ContainsKey(b)).ToArray(); var faits = new VoiesDeLaCite.Champ[buts.Length];
            Parallel.For(0, buts.Length, new ParallelOptions { MaxDegreeOfParallelism = math.max(1, Environment.ProcessorCount / 2) }, k => faits[k] = Lieux.Voies.Vers(buts[k], portee)); for (int k = 0; k < buts.Length; k++) ou[buts[k]] = faits[k];
        }
        public void Alleger() => proches.Clear();

        VoiesDeLaCite.Champ Champ(Halte h)
        {
            if (champs.TryGetValue(h.abord, out var c) || proches.TryGetValue(h.abord, out c)) return c; return proches[h.abord] = Lieux.Voies.Vers(h.abord, A_COTE);
        }
        // De la porte d'une maison à une place ; nul si rien n'y mène.
        public Chemin Depuis(int lot, Halte h)
        {
            if (depuis.TryGetValue((lot, h), out var c)) return c; if (Lieux.Seuils.TryGetValue(lot, out var s)) c = Lieux.Voies.Tracer(Champ(h), s.pied, s.sortie, h.entree); depuis[(lot, h)] = c; return c;
        }
        // D'une place à une autre.
        public Chemin Entre(Halte a, Halte b)
        {
            if (entre.TryGetValue((a, b), out var c)) return c; c = Lieux.Voies.Tracer(Champ(b), a.abord, a.entree?.Reverse().ToArray(), b.entree); entre[(a, b)] = c; return c;
        }

        // Ce qu'une charrette roule, et où elle s'arrête : c'est long à chercher, et plusieurs se cherchent en même temps.
        readonly ConcurrentDictionary<(float2, int), Lazy<List<Place>>> places = new ConcurrentDictionary<(float2, int), Lazy<List<Place>>>(); readonly ConcurrentDictionary<(Quai, float2, int, int), Lazy<(Roulage roule, int rang)>> roules = new ConcurrentDictionary<(Quai, float2, int, int), Lazy<(Roulage, int)>>(); readonly ConcurrentDictionary<(Quai, Quai), Lazy<Roulage>> sorties = new ConcurrentDictionary<(Quai, Quai), Lazy<Roulage>>();
        // Où s'arrêter pour servir l'une de ces portes ; vide si nulle charrette n'en approche.
        public IReadOnlyList<Place> Places(IReadOnlyList<Halte> portes, float portee) => places.GetOrAdd((portes[0].abord, portes.Count), _ => new Lazy<List<Place>>(() => Lieux.Quais(portes, portee))).Value;
        // De là à l'une de ces portes, et l'arrêt qu'elle y trouve ; nul si elle ne passe pas. `lance` : elle roule déjà. `sauf` : les arrêts
        // dont on ne veut pas, un bit pour chacun.
        public Roulage Rouler(Quai de, bool lance, IReadOnlyList<Halte> portes, float portee, int sauf, out Place place, out int rang)
        {
            var ou = Places(portes, portee); var r = roules.GetOrAdd((de, portes[0].abord, portes.Count, sauf), _ => new Lazy<(Roulage, int)>(() =>
            {
                var reste = Enumerable.Range(0, ou.Count).Where(k => (sauf >> k & 1) == 0).ToList(); if (reste.Count == 0) return (null, -1); var fait = Lieux.Voies.Rouler(de, reste.Select(k => (ou[k].quai, ou[k].prix)).ToList(), out int choisi, lance); return (fait, fait == null ? -1 : reste[choisi]);
            })).Value; rang = r.rang; place = rang < 0 ? null : ou[rang]; return r.roule;
        }
        // De là au bout d'une route.
        public Roulage Sortir(Quai de, Quai bout) => sorties.GetOrAdd((de, bout), _ => new Lazy<Roulage>(() => Lieux.Voies.Rouler(de, new[] { (bout, 0f) }, out int rang, false, true))).Value;
    }

    // Les habitants que la rue voit passer, et leur journée. Le monde dit tout ce qui compte : combien de foyers par maison, leur métier, les
    // ateliers ouverts, les bras d'un chantier, la faim. L'heure et les pas sont de l'affichage : un jour du monde n'a pas d'heures. La même
    // ville donne la même journée, sauf à ceux que concerne ce qui a changé. Se compose hors du fil d'affichage.
    public sealed partial class PeupleDeLaCite
    {
        public const float JOUR = 2520, HEURE = 180, LEVER = 6;  // quatorze heures, de trois minutes chacune ; à ses deux bouts, chacun est chez soi
        public const string PAYSANS = "paysans", MARCHANDS = "marchands", PAIN = "pain", AU_LOGIS = "Au logis";
        public static readonly string[] CORPS = { "homme", "ouvrier", "femme", "enfant", "marchand", "moine", "noble", "dame", "soldat" };
        internal const int HOMME = 0, OUVRIER = 1, FEMME = 2, ENFANT = 3, MARCHAND = 4, MOINE = 5, NOBLE = 6, DAME = 7, SOLDAT = 8, MEMBRES = 5;
        public const float CHARGE_KG = 40;                       // ce qu'un porteur prend sur l'épaule
        const float VOISINAGE = 80, METIER = 190;                // jusqu'où l'on va s'asseoir, causer ou jouer ; jusqu'où l'on va à une cour de son métier, ou au camp des marchands

        public static float A(float heure) => (heure - LEVER) * HEURE;
        public static bool Froid(DateDuMonde d) => d.JourDeLAnnee < 75 || d.JourDeLAnnee > 310; // peu de monde aux champs, sur les bancs et aux jeux

        public readonly List<Personne> Gens = new List<Personne>();
        // Les foyers d'une maison, par métier et par atelier, les paysans en dernier ; vide si personne n'y loge.
        public List<(string metier, int ouvrage, int foyers)> Foyers(int lot) => maisons.TryGetValue(lot, out var l) ? l.GroupBy(f => (f.metier, f.atelier)).OrderBy(g => g.Key.metier == PAYSANS).ThenByDescending(g => g.Count()).Select(g => (g.Key.metier, g.Key.atelier, g.Count())).ToList() : new List<(string, int, int)>();
        public readonly float Faim;                              // de 0, chacun a sa part, à 1

        // Un foyer du monde : cinq personnes. 0 l'homme, 1 la femme, 2 le grand fils ou la grande fille, 3 l'enfant, 4 l'ancien ou le nourrisson.
        // `prete` : des paysans que la ville envoie à un atelier qui n'est pas le leur. `noble`, `freres` : sans métier au quartier des nobles ; à celui
        // des clercs, une maison de religieux.
        sealed class Foyer { public int lot, rang, niveau, atelier = -1; public bool prete, noble, freres; public bool Oisif => noble || freres; public string metier = PAYSANS, arret; public float2 porte; public readonly bool[] pris = new bool[MEMBRES]; }

        readonly Itineraires chemins; readonly LieuxDeLaCite lieux; readonly MetiersLus monde; readonly IReadOnlyList<IReadOnlyDictionary<string, float>> vitesses; readonly bool froid;
        readonly List<Foyer> foyers = new List<Foyer>(); readonly Dictionary<int, List<Foyer>> maisons = new Dictionary<int, List<Foyer>>(); readonly Dictionary<Halte, List<float2>> pris = new Dictionary<Halte, List<float2>>(); readonly Dictionary<int, float2> tenus = new Dictionary<int, float2>();

        // `vitesses` : par corps, dans l'ordre de `CORPS`, les mètres par seconde de chaque geste ; 0 pour celui qui reste sur place.
        public PeupleDeLaCite(Itineraires chemins, MetiersLus monde, IReadOnlyList<IReadOnlyDictionary<string, float>> vitesses)
        {
            this.chemins = chemins; lieux = chemins.Lieux; this.monde = monde; this.vitesses = vitesses; froid = Froid(monde.Date);
            Faim = math.max(math.saturate((float)monde.Vivres.DetteJours / 10), monde.Vivres.FaimJours > 0 ? 0.15f : 0);
            Loger(); Charrois(); Ateliers(); Boutiques(); Chantiers(); Malades(); Guet(); Maraichers(); Paysans(); Farceurs(); Besogneux(); Menages(); Dames(); Freres(); Flaneurs(); Enfants(); Anciens(); Causeurs(); Mendiants();
            foreach (var p in Gens) p.empreinte = Signer(p); Ecarter(); chemins.Alleger();
        }

        // ---------- Où en est chacun ----------

        const float PORTE = 0.7f, PARAIT = 0.6f, GESTE = 0.4f, TOUR = 0.5f; // en mètres ; en secondes : pour paraître, changer de geste, se tourner

        // Où il en serait sans les charrettes.
        static Instant Suivre(Personne p, float t, ref int k)
        {
            var j = p.journee; if (k >= j.Length || j[k].debut > t) k = 0; while (k + 1 < j.Length && j[k + 1].debut <= t) k++;
            if (!j[k].dehors) return default; float debut = j[k].debut, u = t - debut; var i = Poser(p, in j[k], u, (k + 1 < j.Length ? j[k + 1].debut : JOUR) - debut); if (k == 0 || u >= TOUR || !j[k - 1].dehors) return i;
            var avant = Poser(p, in j[k - 1], debut - j[k - 1].debut, debut - j[k - 1].debut); i.gesteAvant = avant.geste; i.tempsAvant = avant.temps; i.neuf = math.saturate(u / GESTE);
            float ecart = i.cap - avant.cap; ecart -= 2 * math.PI * math.round(ecart / (2 * math.PI)); i.cap = avant.cap + ecart * math.smoothstep(0, 1, u / TOUR); return i;
        }
        static Instant Poser(Personne p, in Etape e, float u, float duree)
        {
            var i = new Instant { dehors = true, geste = e.geste, charge = e.charge, dit = e.dit, presence = 1, neuf = 1 };
            if (e.mene != null) { i.ou = e.mene.Meneur(u, out var vers, out float fait); i.cap = LieuxDeLaCite.Cap(vers); i.temps = fait / e.foulee + p.phase; if (e.parait) i.presence = math.saturate(fait / Charrette.PARAIT); if (e.disparait) i.presence = math.min(i.presence, math.saturate((e.mene.marche[e.mene.marche.Length - 1] - fait) / Charrette.PARAIT)); return i; }
            if (e.chemin == null) { i.ou = e.ou; i.cap = e.cap; i.temps = u + p.phase; if (e.parait) i.presence = math.saturate(u / PARAIT); if (e.disparait) i.presence = math.min(i.presence, math.saturate((duree - u) / PARAIT)); return i; }
            float s = math.min(u * e.allure, e.chemin.Longueur); i.ou = e.chemin.Ou(s, p.ecart, e.retour, out var sens); i.cap = LieuxDeLaCite.Cap(sens); i.temps = s / e.foulee + p.phase; // le pied posé ne glisse pas
            if (e.parait) i.presence = math.saturate(s / PORTE); if (e.disparait) i.presence = math.min(i.presence, math.saturate((e.chemin.Longueur - s) / PORTE)); return i;
        }

        static uint Signer(Personne p)
        {
            uint h = math.hash(new float2(p.corps, p.taille)); foreach (var e in p.journee) h = math.hash(new uint4(h, math.hash(new float4(e.debut, e.ou)), e.mene != null ? math.hash(new float3(e.mene.Longueur, e.mene.ou[e.mene.ou.Length - 1].xz)) : e.chemin == null ? 0 : math.hash(new float3(e.chemin.Longueur, e.chemin.Fin)), (uint)((e.geste?.Length ?? 0) * 31 + (e.charge?.Length ?? 0)))); return h;
        }

        // ---------- Une journée, étape après étape ----------

        struct Acte { public string geste, charge, dit; public Acte(string geste, string charge, string dit) { this.geste = geste; this.charge = charge; this.dit = dit; } }

        sealed class Journal
        {
            readonly PeupleDeLaCite v; public readonly Personne p; readonly float vif; readonly List<Etape> suite = new List<Etape>(); public float t; public bool Sorti { get; private set; }
            public Journal(PeupleDeLaCite v, Personne p, string dit = AU_LOGIS) { this.v = v; this.p = p; vif = new Random(Hash(p.lot, p.foyer, p.membre + 40)).NextFloat(0.93f, 1.1f); Rentrer(dit); }
            float Foulee(string geste) => v.vitesses[p.corps][geste] * p.taille;
            public float Duree(Chemin c, string geste) => c.Longueur / (Foulee(geste) * vif);
            public void Attendre(float instant) => t = math.max(t, instant);
            // `duree` : celle qu'on lui impose, pour aller du même pas que d'autres ; la sienne sinon.
            public void Marcher(Chemin c, bool retour, Acte a, bool parait = false, bool disparait = false, float duree = 0)
            {
                if (duree <= 0) duree = Duree(c, a.geste); suite.Add(new Etape { debut = t, dehors = true, chemin = c, retour = retour, geste = a.geste, charge = a.charge, dit = a.dit, foulee = Foulee(a.geste), allure = c.Longueur / duree, parait = parait, disparait = disparait }); t += duree; Sorti = true;
            }
            public void Tenir(Halte h, float duree, Acte a, bool parait = false, bool disparait = false, float tourne = 0)
            {
                suite.Add(new Etape { debut = t, dehors = true, ou = h.ou, cap = h.cap + tourne, geste = a.geste, charge = a.charge, dit = a.dit, parait = parait, disparait = disparait }); t += duree; Sorti = true;
            }
            // Il mène une charrette d'un quai à l'autre, à son pas à elle.
            public void Mener(Roulage r, Acte a, bool parait, bool disparait) { suite.Add(new Etape { debut = t, dehors = true, mene = r, geste = a.geste, charge = a.charge, dit = a.dit, foulee = Foulee(a.geste), parait = parait, disparait = disparait }); t += r.Duree; Sorti = true; }
            public void Rentrer(string dit = AU_LOGIS) => suite.Add(new Etape { debut = t, dit = dit });
            // Il quitte sa place par une échelle : on ne le voit pas y passer.
            public void Quitter(string dit, float duree) { var e = suite[suite.Count - 1]; e.disparait = true; suite[suite.Count - 1] = e; Rentrer(dit); t += duree; }
            public void Clore() { p.journee = suite.ToArray(); v.Gens.Add(p); }
        }

        // Prend une place de `a` à `b` ; faux si quelqu'un y est.
        bool Prendre(Halte h, float a, float b)
        {
            if (h.dedans) return true; if (Tenue(h, a, b)) return false; Occuper(h, a, b); return true;
        }
        void Occuper(Halte h, float a, float b) { if (!pris.TryGetValue(h, out var l)) pris[h] = l = new List<float2>(); l.Add(new float2(a, b)); }
        bool Tenue(Halte h, float a, float b) { if (!h.dedans && pris.TryGetValue(h, out var l)) foreach (var q in l) if (a < q.y + 1.5f && b > q.x - 1.5f) return true; return false; }
        // Vrai si d'autres y sont déjà quand il y arriverait, même en partant un peu plus tard : on n'en cherche pas le chemin, qui coûte.
        bool Complete(Halte h, float arrive, float duree) { for (int essai = 0; essai < 5; essai++, arrive += 34) if (!Tenue(h, arrive, arrive + duree)) return false; return true; }

        // De sa porte à une place, ce qu'on y fait, et retour. Si la place est prise, il part un peu plus tard. Faux si rien n'y mène, ou si le
        // jour n'y suffit pas. `lot` : la porte d'où il part, s'il n'est pas chez lui, et `rentre` ce qu'il y fait ; `fin` : l'heure où il doit y être.
        bool Aller(Journal j, float depart, Halte h, float duree, Acte aller, Acte la, Acte retour, int lot = -1, string rentre = "Au logis", float fin = JOUR - 5)
        {
            var c = chemins.Depuis(lot < 0 ? j.p.lot : lot, h); if (c == null) return false; depart = math.max(depart, j.t); float va = j.Duree(c, aller.geste), revient = j.Duree(c, retour.geste);
            for (int essai = 0; essai < 5; essai++, depart += 34)
            {
                float arrive = depart + va; if (arrive + duree + revient > fin) return false; if (!Prendre(h, arrive, arrive + duree)) continue;
                j.Attendre(depart); j.Marcher(c, false, aller, true, h.dedans); if (h.dedans) j.Rentrer(la.dit); else j.Tenir(h, 0, la); j.Attendre(arrive + duree); j.Marcher(c, true, retour, h.dedans, true); j.Rentrer(rentre); return true;
            }
            return false;
        }

        // ---------- Qui vit où ----------

        static uint Hash(int a, int b, int c) => math.max(1u, math.hash(new int3(a, b, c)));
        static Random Tirage(Foyer f, int sel) => new Random(Hash(f.lot, f.rang, sel));
        // Un moment entre `a` et `b`, plutôt au milieu.
        static float Entre(ref Random r, float a, float b) => math.lerp(a, b, (r.NextFloat() + r.NextFloat()) / 2);

        // Les foyers de chaque maison : d'abord ceux de son atelier ou de sa boutique. Un four banal, un moulin n'ont pas de logis : leurs
        // foyers vivent dans les maisons d'à côté.
        void Loger()
        {
            foreach (var l in monde.Logis)
            {
                if (!lieux.Seuils.TryGetValue(l.Lot, out var s)) continue; var eux = maisons[l.Lot] = new List<Foyer>(); // une maison que le décor n'a pas encore dressée attend
                for (int k = 0; k < l.Foyers; k++) eux.Add(new Foyer { lot = l.Lot, rang = k, niveau = l.Niveau, porte = s.pied }); foyers.AddRange(eux);
            }
            for (int k = 0; k < monde.Ateliers.Count; k++)
            {
                var a = monde.Ateliers[k]; IEnumerable<Foyer> eux; if (a.Commun == null) { if (!maisons.TryGetValue(a.Lot, out var ici)) continue; eux = ici; }
                else { if (!lieux.Communs.TryGetValue(a.Commun, out var places) || places.Count == 0) continue; float2 ou = places[0].abord; var ateliers = new HashSet<int>(monde.Ateliers.Select(x => x.Lot).Concat(monde.Boutiques.Select(b => b.Lot))); eux = foyers.Where(f => f.atelier < 0 && !ateliers.Contains(f.lot)).OrderBy(f => math.distance(f.porte, ou)).ThenBy(f => f.lot).ThenBy(f => f.rang); }
                foreach (var f in eux.Take((int)(a.Foyers - a.Renfort)).ToList()) { f.metier = a.Metier; f.atelier = k; f.arret = a.Ouvert ? null : a.Arret ?? "ferme"; }
            }
            for (int k = 0; k < monde.Boutiques.Count; k++) if (maisons.TryGetValue(monde.Boutiques[k].Lot, out var ici)) foreach (var f in ici.Take((int)monde.Boutiques[k].Foyers)) { f.metier = MARCHANDS; f.atelier = monde.Ateliers.Count + k; f.arret = monde.Boutiques[k].Ouverte ? null : "sans_chalands"; }
            // Puis ceux que la ville prête : les paysans qui ont le moins de chemin à faire. Ils gardent leur logis et leur métier.
            for (int k = 0; k < monde.Ateliers.Count; k++) if (monde.Ateliers[k].Renfort > 0 && Entree(monde.Ateliers[k]) is Halte ou)
                foreach (var f in foyers.Where(f => f.atelier < 0).OrderBy(f => math.distance(f.porte, ou.abord)).ThenBy(f => f.lot).ThenBy(f => f.rang).Where(f => f.lot == ou.lot || chemins.Depuis(f.lot, ou) != null).Take((int)monde.Ateliers[k].Renfort).ToList()) { f.atelier = k; f.prete = true; }
            // Le site dit qui vit dans un quartier : ses foyers sans métier y sont de ce monde-là. Une maison de frères n'a ni femme ni enfant.
            foreach (var f in foyers) if (f.metier == PAYSANS && f.atelier < 0) { string classe = lieux.Classe(f.lot); f.noble = classe == "nobles"; f.freres = classe == "clercs" && Hash(f.lot, f.rang, 71) % 3 == 0; if (f.freres) f.pris[1] = f.pris[3] = true; }
        }
        // Par où l'on entre dans un atelier quand on n'y loge pas : sa porte, ou la place d'un four banal ; nulle si le décor ne le montre pas encore.
        Halte Entree(AtelierLu a)
        {
            if (a.Commun == null) return lieux.Portes.TryGetValue(a.Lot, out var h) ? h : null; return lieux.Communs.TryGetValue(a.Commun, out var places) ? places.Find(p => p.sorte == "porte") ?? places.Find(p => p.sorte == "fournée") : null;
        }

        static readonly HashSet<string> EN_TABLIER = new HashSet<string> { "forgerons", "tanneurs", "boulangers", "scieurs", "meuniers" };
        // Le corps que donnent l'âge, le métier et la maison. `peine` : il part à un ouvrage de force, où l'on ne met ni robe longue, ni pourpoint.
        static int Corps(Foyer f, int membre, bool elle, bool peine)
        {
            if (membre == 3) return ENFANT; if (!peine && f.noble) return elle ? DAME : NOBLE; if (!peine && f.freres) return MOINE; if (elle) return FEMME;
            return membre == 2 || EN_TABLIER.Contains(f.metier) && f.arret == null ? OUVRIER : f.metier == MARCHANDS && !peine ? MARCHAND : HOMME;
        }
        Personne Naitre(Foyer f, int membre, bool? fille = null, bool peine = false)
        {
            f.pris[membre] = true; var r = Tirage(f, 10 + membre); bool elle = membre == 1 || membre != 0 && r.NextBool(); elle = fille ?? elle && !f.freres;
            var p = new Personne { lot = f.lot, foyer = f.rang, membre = membre, metier = f.metier, ouvrage = f.atelier, ecart = r.NextFloat(0.12f, 1.15f), phase = r.NextFloat(0, 9) };
            p.role = membre == 0 ? "homme" : membre == 1 ? "femme" : membre == 2 ? elle ? "grande fille" : "grand fils" : membre == 3 ? "enfant" : elle ? "ancienne" : "ancien";
            p.corps = Corps(f, membre, elle, peine);
            p.taille = membre == 3 ? r.NextFloat(0.82f, 1.1f) : r.NextFloat(0.95f, 1.045f) * (membre == 2 ? 0.96f : membre == 4 ? 0.965f : 1); Vetir(p, f, ref r);
            p.maigreur = Faim * (f.metier == MARCHANDS ? 0.35f : r.NextFloat(0.65f, 1)); return p;
        }
        // Le grand fils ou la grande fille, la femme, l'homme : dans l'ordre où un atelier prend ses bras.
        static int[] Bras(string metier) => metier == "tisserands" ? new[] { 1, 0, 2, 4, 3 } : metier == "boulangers" || metier == MARCHANDS ? new[] { 0, 1, 2, 4, 3 } : new[] { 0, 2, 1, 4, 3 };

        // Ceux que la fièvre tient au lit : la rue ne les voit pas. Le monde a déjà ôté leurs bras aux ateliers et aux chantiers ; ce sont donc
        // d'autres que ceux qu'on y voit.
        void Malades()
        {
            foreach (var l in monde.Logis)
                if (l.Malades > 0 && maisons.TryGetValue(l.Lot, out var eux)) foreach (var (f, m) in eux.SelectMany(f => Enumerable.Range(0, MEMBRES).Select(m => (f, m))).Where(x => !x.f.pris[x.m]).OrderBy(x => Hash(x.f.lot, x.f.rang * MEMBRES + x.m, 60)).Take((int)l.Malades).ToList()) f.pris[m] = true;
        }

        // ---------- Ceux qui ont un métier ----------

        // Ce qu'un artisan fait devant sa porte, ce qu'il porte à la halle, ce qu'il en rapporte.
        struct Ouvrage { public Acte etabli, livre, rapporte; public string dedans, comptoir; }
        static readonly Dictionary<string, Ouvrage> OUVRAGES = new Dictionary<string, Ouvrage>
        {
            { "forge", new Ouvrage { etabli = new Acte("marteler", "forge", "À son enclume"), livre = new Acte("panier", "panier plein", "Porte des outils à la halle"), rapporte = new Acte("porter", "sac", "Rapporte du minerai"), dedans = "À la forge, au soufflet", comptoir = "Vend ses outils" } },
            { "tannerie", new Ouvrage { etabli = new Acte("gratter", "racloir", "Racle une peau"), livre = new Acte("porter", "cuirs", "Porte son cuir à la halle"), rapporte = new Acte("porter", "sac", "Rapporte de quoi tanner"), dedans = "Aux fosses de la tannerie", comptoir = "Vend son cuir" } },
            { "scierie", new Ouvrage { etabli = new Acte("scier", "scie", "Scie une bille de bois"), livre = new Acte("porter", "planches", "Porte ses planches à la halle"), rapporte = new Acte("porter", "fagot", "Rapporte du bois"), dedans = "À la scierie", comptoir = "Vend ses planches" } },
            { "four", new Ouvrage { etabli = new Acte("marteler", "hache", "Fend le bois de son four"), livre = new Acte("panier", "panier de pain", "Porte son pain à la halle"), rapporte = new Acte("porter", "sac", "Rapporte de la farine"), dedans = "Au four, à cuire", comptoir = "Vend son pain" } },
            { "tissage", new Ouvrage { etabli = new Acte("filer", "quenouille", "File la laine devant sa porte"), livre = new Acte("porter", "drap bleu", "Porte son drap à la halle"), rapporte = new Acte("porter", "sac", "Rapporte de la laine"), dedans = "Au métier à tisser", comptoir = "Vend son drap" } },
            { "moulin", new Ouvrage { livre = new Acte("porter", "sac", "Porte la farine à la halle"), rapporte = new Acte("porter", "sac", "Apporte du grain au moulin"), dedans = "Au moulin" } },
        };
        static readonly string[] DRAPS = { "drap bleu", "drap rouge", "drap jaune" };
        static readonly Acte MARCHE = new Acte("marche", null, "En chemin"), RENTRE = new Acte("marche", null, "Rentre chez soi"), POSE = new Acte("debout", null, "Souffle un instant");

        void Ateliers()
        {
            for (int k = 0; k < monde.Ateliers.Count; k++)
            {
                var a = monde.Ateliers[k]; if (!a.Ouvert || a.Bras == 0) continue; var o = OUVRAGES[a.Usage]; int pretes = (int)(a.Renfort * a.Bras / a.Foyers); if (a.Usage == "tissage") o.livre.charge = DRAPS[k % DRAPS.Length];
                List<Journal> Venir(bool prete, int n, int[] ordre)
                {
                    var eux = foyers.Where(f => f.atelier == k && f.prete == prete).ToList(); if (eux.Count == 0) return new List<Journal>();
                    return Enumerable.Range(0, n).Select(i => { var p = Naitre(eux[i % eux.Count], ordre[math.min(i / eux.Count, MEMBRES - 1)]); p.atelier = k; p.poste = prete ? "renfort" : "dedans"; return new Journal(this, p, prete ? "Au logis" : o.dedans); }).ToList();
                }
                var bras = Venir(false, (int)a.Bras - pretes, Bras(a.Metier)); var aides = Venir(true, pretes, Bras(PAYSANS));
                if (a.Commun != null) { if (bras.Count + aides.Count > 0) EnCommun(a, o, bras.Concat(aides).ToList()); }
                else { if (bras.Count > 0) ChezLui(a, o, bras, aides.Count); if (aides.Count > 0) Preter(a, o, aides, math.min(2, bras.Count)); }
                foreach (var j in bras.Concat(aides)) j.Clore();
            }
        }

        // Un atelier dans sa maison : un bras à l'ouvrage devant la porte, un au comptoir s'il vend, les autres dedans ou en route vers la halle.
        // `aides` : ceux qui viennent d'ailleurs y porter aussi.
        void ChezLui(AtelierLu a, Ouvrage o, List<Journal> bras, int aides)
        {
            var libres = new Queue<Journal>(bras); var r = new Random(Hash(a.Lot, 0, 20));
            if (lieux.Etablis.TryGetValue(a.Lot, out var h) && chemins.Depuis(a.Lot, h) is Chemin c)
            {
                var j = libres.Dequeue(); j.p.poste = "établi";
                foreach (var (de, fin) in new[] { (7f, 12f), (13f, 18.2f) })
                {
                    j.Attendre(A(de) + r.NextFloat(-20, 45)); float jusqu = A(fin) + r.NextFloat(-40, 30); j.Marcher(c, false, new Acte("marche", null, "Sort à l'ouvrage"), true);
                    while (j.t < jusqu) { j.Tenir(h, r.NextFloat(35, 85), o.etabli); j.Tenir(h, r.NextFloat(4, 11), POSE); }
                    j.Marcher(c, true, RENTRE, false, true); j.Rentrer(o.dedans);
                }
            }
            Journal vend = null; Halte comptoir = null; if (o.comptoir != null && libres.Count > 0 && lieux.Comptoirs.TryGetValue(a.Lot, out comptoir)) { vend = libres.Dequeue(); vend.p.poste = "comptoir"; }
            // Ses kilos du jour, une charge à la fois : deux porteurs au plus ; à défaut, celui du comptoir s'absente.
            var porteurs = libres.Take(2).ToList(); if (porteurs.Count == 0 && vend != null) porteurs.Add(vend);
            foreach (var j in porteurs)
            {
                int voyages = Voyages(a, porteurs.Count + aides, j == vend ? 2 : 7); if (j != vend && voyages > 0) j.p.poste = "halle";
                if (j == vend) Tenir(j, comptoir, 7.1f + r.NextFloat(0, 0.3f), 9.4f, o); for (int v = 0; v < voyages; v++) Livrer(j, A(j == vend ? 9.5f + v * 5.5f : 7.2f + (v + r.NextFloat(0, 0.6f)) * 10 / voyages), o, ref r, () => { if (j == vend) Tenir(j, comptoir, 0, v == 0 ? 14.8f : 18, o); });
                if (j == vend && voyages < 2) Tenir(j, comptoir, 13, 18, o);
            }
            if (vend != null && !porteurs.Contains(vend)) { Tenir(vend, comptoir, 7.1f + r.NextFloat(0, 0.3f), 12.1f, o); Tenir(vend, comptoir, 13, 18 + r.NextFloat(0, 0.3f), o); }
        }
        // Combien de fois l'un des `porteurs` va à la halle, pour que tout l'ouvrage du jour y passe : `au_plus` fois. Ce qu'une charrette y
        // mène ne s'y porte plus.
        int Voyages(AtelierLu a, int porteurs, int au_plus) { charries.TryGetValue(a, out double charrie); double kg = a.FaitKg - charrie; return math.clamp((int)math.ceil((float)kg / CHARGE_KG / porteurs), kg > 0.5 ? 1 : 0, au_plus); }

        // Ceux que la ville prête à un atelier : ils y viennent le matin, y portent ce qui entre et ce qui sort, et rentrent chez eux le soir.
        void Preter(AtelierLu a, Ouvrage o, List<Journal> aides, int porteurs)
        {
            var porte = lieux.Portes[a.Lot]; int voyages = Voyages(a, porteurs + aides.Count, 4);
            foreach (var j in aides)
            {
                var r = new Random(Hash(j.p.lot, j.p.foyer * MEMBRES + j.p.membre, 39)); var c = j.p.lot == a.Lot ? null : chemins.Depuis(j.p.lot, porte); float route = c == null ? 0 : j.Duree(c, "marche"), soir = math.min(A(17.4f) + r.NextFloat(0, 130), JOUR - 12 - route);
                j.Attendre(A(6.2f) + r.NextFloat(0, 120)); if (c != null) j.Marcher(c, false, new Acte("marche", null, "Va prêter la main"), true, true); j.Rentrer(o.dedans);
                for (int v = 0; v < voyages; v++) Livrer(j, A(7.4f + (v + r.NextFloat(0, 0.6f)) * 9 / voyages), o, ref r, null, a.Lot, soir); j.Attendre(soir); if (c != null) j.Marcher(c, true, RENTRE, true, true); j.Rentrer();
            }
        }
        static void Tenir(Journal j, Halte comptoir, float de, float a, Ouvrage o) { j.Attendre(math.max(A(de), j.Sorti ? j.t + 4 : 0)); if (j.t > A(a) - 20) return; j.Tenir(comptoir, A(a) - j.t, new Acte("vendre", null, o.comptoir), true, true); j.Rentrer(o.dedans); }

        // De la porte d'un atelier à la halle avec ce qu'on y dépose, et retour avec de quoi travailler.
        void Livrer(Journal j, float depart, Ouvrage o, ref Random r, Action apres = null, int lot = -1, float fin = JOUR - 5)
        {
            int de = r.NextInt(math.max(1, lieux.Halle.Count)); for (int k = 0; k < lieux.Halle.Count; k++) if (Aller(j, depart, lieux.Halle[(de + k) % lieux.Halle.Count], r.NextFloat(9, 17), o.livre, new Acte("debout", null, "À la halle, à la pesée"), o.rapporte, lot, o.dedans, fin)) break; apres?.Invoke();
        }

        // Le four banal et le moulin : on y vient le matin, on en repart le soir ; des porteurs vont et viennent jusqu'à la halle.
        void EnCommun(AtelierLu a, Ouvrage o, List<Journal> bras)
        {
            var places = lieux.Communs[a.Commun]; var porte = places.Find(h => h.sorte == "porte"); var fournee = places.Find(h => h.sorte == "fournée"); var appui = porte ?? fournee; if (appui == null || lieux.Halle.Count == 0) return; var r = new Random(Hash(-1, a.Commun.Length, 21));
            var quais = porte != null ? new List<Halte> { porte, porte } : places.Where(h => h.sorte == "attente").Skip(1).ToList(); foreach (var h in quais) Prendre(h, 0, JOUR); int premier = fournee != null ? 1 : 0; // le porteur `i` charge au quai `i − premier` ; la première attente reste à qui vient chercher son pain
            for (int i = 0; i < bras.Count; i++)
            {
                var j = bras[i]; var c = chemins.Depuis(j.p.lot, appui); if (c == null) continue; float soir = A(17.6f) + r.NextFloat(0, 90);
                if (i == 0 && fournee != null)
                {
                    j.p.poste = "four"; j.Attendre(A(6.2f)); j.Marcher(c, false, MARCHE, true); while (j.t < soir) { j.Tenir(fournee, r.NextFloat(40, 90), new Acte("enfourner", "pelle", "Enfourne au four banal")); j.Tenir(fournee, r.NextFloat(5, 12), POSE); }
                    j.Marcher(c, true, RENTRE, false, true); j.Rentrer(); continue;
                }
                if (i - premier >= quais.Count) { if (porte == null) continue; j.p.poste = "moulin"; j.Attendre(A(6.3f) + r.NextFloat(0, 60)); j.Marcher(c, false, MARCHE, true, true); j.Rentrer(o.dedans); j.Attendre(soir); j.Marcher(c, true, RENTRE, true, true); j.Rentrer(); continue; }
                // Un porteur : de l'atelier à la halle, puis de la halle à l'atelier, jusqu'au soir.
                j.p.poste = "halle"; var ici = quais[i - premier]; c = chemins.Depuis(j.p.lot, ici); if (c == null) continue; j.Attendre(A(6.4f) + i * 40 + r.NextFloat(0, 60)); j.Marcher(c, false, MARCHE, true, ici.dedans); if (ici.dedans) j.Rentrer(o.dedans);
                while (j.t < soir)
                {
                    var h = lieux.Halle[(i * 3 + r.NextInt(4)) % lieux.Halle.Count]; var va = chemins.Entre(ici, h); if (va == null || j.t + 45 + j.Duree(va, o.livre.geste) + j.Duree(va, o.rapporte.geste) + j.Duree(c, "marche") > JOUR - 10) break; float arrive = j.t + 12 + j.Duree(va, o.livre.geste), reste = r.NextFloat(9, 16); if (!Prendre(h, arrive, arrive + reste)) { j.t += 9; if (!ici.dedans) j.Tenir(ici, 0, POSE); continue; }
                    if (!ici.dedans) j.Tenir(ici, 12, new Acte("debout", null, "Charge au four banal")); else j.t += 12; j.Marcher(va, false, o.livre, ici.dedans); j.Tenir(h, reste, new Acte("debout", null, "À la halle, à la pesée")); j.Marcher(va, true, o.rapporte, false, ici.dedans); if (ici.dedans) j.Rentrer(o.dedans);
                }
                if (!ici.dedans) j.Tenir(ici, 2, POSE); j.Marcher(c, true, RENTRE, ici.dedans, true); j.Rentrer();
            }
        }

        // Une boutique ouverte : un bras au comptoir, un au marché tant qu'il y reste un étal, les autres dedans.
        void Boutiques()
        {
            var etals = new Queue<Halte>(lieux.Etals.OrderBy(h => Hash((int)(h.ou.x * 10), (int)(h.ou.z * 10), 22))); int place = (int)math.round(etals.Count * (1 - 0.6f * Faim)); var ordre = Bras(MARCHANDS);
            // La boutique qui tient étal est d'abord celle qui a le plus de bras.
            for (int k = 0; k < monde.Boutiques.Count; k++)
            {
                var b = monde.Boutiques[k]; if (!b.Ouverte) continue; var eux = foyers.Where(f => f.atelier == monde.Ateliers.Count + k).ToList(); var r = new Random(Hash(b.Lot, 0, 23));
                for (int i = 0; i < eux.Count * 2; i++)
                {
                    var p = Naitre(eux[i % eux.Count], ordre[i / eux.Count]); p.atelier = monde.Ateliers.Count + k; p.poste = "dedans"; var j = new Journal(this, p, "À la boutique");
                    if (i == 0 && lieux.Comptoirs.TryGetValue(b.Lot, out var h)) { p.poste = "comptoir"; foreach (var (de, a) in new[] { (7.2f, 12.1f), (12.9f, 18.3f) }) { j.Attendre(A(de + r.NextFloat(-0.15f, 0.3f))); j.Tenir(h, A(a) - j.t, new Acte("vendre", null, "Tient sa boutique"), true, true); j.Rentrer("À la boutique"); } }
                    else if (i == 1 && place > 0 && etals.Count > 0 && Etaler(j, etals.Peek(), ref r)) { etals.Dequeue(); place--; p.poste = "étal"; }
                    j.Clore();
                }
            }
        }
        bool Etaler(Journal j, Halte h, ref Random r)
        {
            var c = chemins.Depuis(j.p.lot, h); if (c == null) return false; float depart = A(6.4f) + r.NextFloat(0, 90), soir = A(16.3f) + r.NextFloat(0, 130), va = j.Duree(c, "panier"); if (soir + va > JOUR - 10) soir = JOUR - 10 - va; if (depart + va > soir - 60) return false;
            j.Attendre(depart); j.Marcher(c, false, new Acte("panier", "panier plein", "Porte sa marchandise"), true); tenus[h.lot] = new float2(j.t, soir); j.Tenir(h, 0, new Acte("vendre", null, h.sorte == "change" ? "Tient sa table de change" : h.sorte == "étalage" ? "Vend ses paniers au marché" : "Tient un étal au marché")); j.Attendre(soir); j.Marcher(c, true, new Acte("panier", "panier", "Rentre du marché"), false, true); j.Rentrer(); return true;
        }

        // ---------- Ceux qui bâtissent ----------

        const int EQUIPE = 12; const float PORTENT = 0.35f, AUTOUR = 36; // les bras d'une équipe, ceux qui y portent, jusqu'où elle travaille
        // Les ouvriers d'un chantier : autant que le monde y paie de bras, pris aux paysans du bourg. Un grand ouvrage a plusieurs équipes,
        // chacune à son bout ; dans une équipe, on change de place à la cloche.
        void Chantiers()
        {
            foreach (var c in lieux.Chantiers)
            {
                var postes = c.postes.Where(h => c.part >= h.du && c.part < h.au).ToList(); var tas = c.tas.ToList(); if (c.bras == 0 || postes.Count + tas.Count == 0) continue;
                int equipes = (c.bras + EQUIPE - 1) / EQUIPE; var places = postes.Count > 0 ? postes : tas; var centres = new List<float2> { places[0].abord };
                while (centres.Count < equipes) { float2 loin = centres[0]; float d = -1; foreach (var h in places) { float e = float.MaxValue; foreach (var q in centres) e = math.min(e, math.distancesq(q, h.abord)); if (e > d) { d = e; loin = h.abord; } } centres.Add(loin); }
                var eux = new Queue<Foyer>(foyers.Where(f => f.metier == PAYSANS || f.arret != null).OrderBy(f => f.Oisif).ThenBy(f => f.pris[0]).ThenBy(f => Hash(f.lot, f.rang, c.lot + 50)));
                for (int k = 0; k < equipes; k++)
                {
                    int bras = c.bras / equipes + (k < c.bras % equipes ? 1 : 0); var leurs = Prendre(tas, centres[k], (int)(bras * PORTENT)); var siens = Prendre(postes, centres[k], bras - leurs.Count); if (siens.Count + leurs.Count < bras) siens.AddRange(Prendre(postes, centres[k], bras - siens.Count - leurs.Count, true)); if (siens.Count + leurs.Count < bras) leurs.AddRange(Prendre(tas, centres[k], bras - siens.Count - leurs.Count, true));
                    // Parmi ceux qui viennent, l'équipe prend les plus proches de son ouvrage.
                    var viennent = new List<Foyer>(); while (viennent.Count < bras * 3 && eux.Count > 0) viennent.Add(eux.Dequeue()); viennent = viennent.OrderBy(f => math.distance(f.porte, centres[k])).ToList(); int i = 0;
                    foreach (float route in new[] { 700f, 700f, float.MaxValue, float.MaxValue }) foreach (var f in viennent) { if (i >= bras) break; if (Embaucher(c, f, i, bras, siens, leurs, route)) i++; } // d'un foyer, l'homme puis son grand fils
                    foreach (var f in viennent) if (!f.pris[0]) eux.Enqueue(f);
                }
            }
        }
        // Ôte d'une liste ses `nombre` premières places autour d'un point : l'ordre où elles sont données mêle les ouvrages.
        // `loin` : les plus proches, où qu'elles soient.
        static List<Halte> Prendre(List<Halte> places, float2 ou, int nombre, bool loin = false) { var l = (loin ? places.OrderBy(h => math.distancesq(h.abord, ou)) : places.Where(h => math.distance(h.abord, ou) < AUTOUR)).Take(nombre).ToList(); places.RemoveAll(l.Contains); return l; }

        // La journée du rang `i` d'une équipe. Faux s'il ne peut pas venir, ou s'il a plus de `route` mètres à faire : une porte de ville est loin.
        bool Embaucher(ChantierVu c, Foyer f, int i, int bras, List<Halte> postes, List<Halte> tas, float route)
        {
            const int TOURS = 5; int membre = !f.pris[0] ? 0 : !f.pris[2] ? 2 : -1, n = postes.Count, places = n + tas.Count; if (membre < 0) return false; var r = Tirage(f, 24); Halte Place(int tour) { if (i >= places) return null; int rang = (i + tour * 7) % math.min(bras, places); return rang < n ? postes[rang] : tas[rang - n]; }
            var depart = Place(0); var premier = depart == null ? null : chemins.Depuis(f.lot, depart); if (depart != null && (premier == null || premier.Longueur > route)) return false; bool pris = f.pris[membre];
            var p = Naitre(f, membre, false, true); p.poste = "chantier"; p.chantier = c; p.corps = OUVRIER; p.boue = 0.9f; var j = new Journal(this, p); Halte ici = null; bool haut = false, cache = false; float loin = 0; for (int tour = 0; tour < TOURS; tour++) if (Place(tour) is Halte q && chemins.Depuis(f.lot, q) is Chemin vers) loin = math.max(loin, j.Duree(vers, "marche"));
            float matin = A(6.05f) + r.NextFloat(0, 95), soir = math.min(A(17.6f), JOUR - 30 - loin); // il pose l'outil à temps pour être chez lui avant la nuit, d'où qu'il parte
            for (int tour = 0; tour < TOURS && premier != null && j.t < soir; tour++)
            {
                var h = Place(tour); float fin = math.min(soir, math.lerp(A(7), A(17.6f), (tour + 1f) / TOURS)); // tous partent à la même cloche : une place est vide avant que le suivant n'y vienne
                var va = ici == null ? chemins.Depuis(p.lot, h) : chemins.Entre(ici, h); if (va == null) continue; if (ici != null && j.t + j.Duree(va, "marche") > soir - 10) break; if (haut) j.Quitter("Descend de l'échafaudage", 4); haut = false;
                if (ici == null) { j.Attendre(matin); j.Marcher(va, false, new Acte("marche", null, "Va au chantier"), true, h.echelle || h.dedans); } else if (!ReferenceEquals(ici, h)) j.Marcher(va, false, new Acte("marche", null, "Change de place au chantier"), cache, h.echelle || h.dedans);
                ici = h; cache = h.echelle || h.dedans; if (h.dedans) { j.Rentrer(c.amenagement ? "Refait le dedans d'une maison" : "Dans la maison qui monte"); j.Attendre(fin); continue; }
                if (h.echelle) { j.Rentrer("Monte à l'échafaudage"); j.t += 4; }
                if (h.sorte == "tas") { Charrier(j, c, postes, h, fin, ref r); continue; }
                for (bool monte = haut = h.echelle; j.t < fin; monte = false) { j.Tenir(h, math.min(r.NextFloat(30, 80), fin - j.t), new Acte(h.geste, h.charge, "Au chantier"), monte); if (j.t < fin) j.Tenir(h, math.min(r.NextFloat(4, 10), fin - j.t), POSE); }
            }
            if (ici != null) { if (haut) j.Quitter("Descend de l'échafaudage", 4); var rentre = chemins.Depuis(p.lot, ici); if (rentre != null) j.Marcher(rentre, true, RENTRE, cache, true); j.Rentrer(); }
            // Plus de place ni de tas : il va chercher au bois ou à la carrière ce que le chantier attend.
            else foreach (var s in lieux.Sorties.OrderBy(s => math.distance(s.abord, f.porte))) if (Aller(j, matin, s, r.NextFloat(300, 900), MARCHE, new Acte(null, null, "Hors de vue, pour le chantier"), new Acte("porter", A_PORTER[c.etape], "Porte au chantier"))) break;
            if (!j.Sorti) { f.pris[membre] = pris; return false; } j.Clore(); return true;
        }
        static readonly Dictionary<string, string> A_PORTER = new Dictionary<string, string> { { "fondations", "sac" }, { "murs", "sac" }, { "charpente", "planches" }, { "echafaudage", "planches" }, { "toit", "planches" } };
        // D'un tas à l'ouvrage, jusqu'à la cloche : il charge, s'arrête à deux pas de celui qui travaille là, pose, et revient.
        void Charrier(Journal j, ChantierVu c, List<Halte> postes, Halte tas, float fin, ref Random r)
        {
            var porte = new Acte("porter", A_PORTER[c.etape], "Porte au chantier"); var vide = new Acte("marche", null, "Revient au tas");
            for (int essai = 0; j.t < fin - 1; essai++)
            {
                float charge = r.NextFloat(3, 6), pose = r.NextFloat(2, 5); Chemin court = null; if (postes.Count > 0 && essai < 200) { var va = chemins.Entre(tas, postes[r.NextInt(postes.Count)]); if (va != null && va.Longueur < 2 * AUTOUR && va.Longueur > 3) { court = Raccourcir(va, 1.4f); if (!Deposer(c, court, j.t + charge + j.Duree(court, porte.geste), pose)) continue; } }
                if (court == null || j.t + charge + pose + j.Duree(court, porte.geste) + j.Duree(court, vide.geste) > fin) { if (court == null && postes.Count > 0 && essai < 20) continue; j.Tenir(tas, fin - j.t, POSE); return; }
                j.Tenir(tas, charge, new Acte("maconner", null, "Charge au tas"), false, false, r.NextFloat(-0.4f, 0.4f)); j.Marcher(court, false, porte); float2 sens = math.normalizesafe(court.Fin - court.points[court.points.Length - 2].xz, new float2(0, 1));
                j.Tenir(new Halte { ou = court.points[court.points.Length - 1], cap = LieuxDeLaCite.Cap(sens) }, pose, new Acte("maconner", null, "Pose sa charge")); j.Marcher(court, true, vide);
            }
        }
        // Où il pose sa charge : ni à la place d'un autre, ni là où un autre pose la sienne.
        readonly Dictionary<Chemin, bool> degages = new Dictionary<Chemin, bool>(); readonly List<(float3 ou, float a, float b)> depots = new List<(float3, float, float)>();
        bool Deposer(ChantierVu c, Chemin court, float arrive, float pose)
        {
            const float SEUL = 0.7f; var ou = court.points[court.points.Length - 1]; if (!degages.TryGetValue(court, out bool libre)) degages[court] = libre = !c.postes.Concat(c.tas).Any(h => math.distance(h.ou, ou) < SEUL); if (!libre) return false;
            foreach (var d in depots) if (arrive < d.b + 1 && arrive + pose > d.a - 1 && math.distance(d.ou, ou) < SEUL) return false; depots.Add((ou, arrive, arrive + pose)); return true;
        }
        readonly Dictionary<Chemin, Chemin> courts = new Dictionary<Chemin, Chemin>();
        Chemin Raccourcir(Chemin c, float de)
        {
            if (courts.TryGetValue(c, out var fait)) return fait; int n = math.max(2, c.points.Length - (int)math.ceil(de / Chemin.PAS)); fait = new Chemin { points = c.points.Take(n).ToArray(), aise = c.aise.Take(n).ToArray(), Longueur = c.Longueur * (n - 1) / (c.points.Length - 1) }; courts[c] = fait; return fait;
        }

        // ---------- Ceux qui cultivent ----------

        static readonly Acte OUTIL = new Acte("outil", "houe à l'épaule", "En chemin vers les champs"), OUTIL_RETOUR = new Acte("outil", "houe à l'épaule", "Rentre des champs");
        // Les hommes des autres foyers : aux champs qu'on voit de la ville, à ceux qui sont trop loin pour qu'on les voie, ou chez eux.
        const float A_LA_JOURNEE = 900; // plus loin, l'aller et le retour mangent le jour : ce champ est à un voisin
        void Paysans()
        {
            var champs = new Queue<Halte>(lieux.Champs.OrderBy(h => Hash((int)h.ou.x, (int)h.ou.z, 25))); int places = (int)(champs.Count * (froid ? 0.35f : 0.75f)); int loin = foyers.Count / (froid ? 60 : 32);
            foreach (var f in foyers.Where(f => !f.pris[0] && (f.metier == PAYSANS || f.arret != null)).OrderBy(f => f.Oisif).ThenBy(f => Hash(f.lot, f.rang, 26)))
            {
                var r = Tirage(f, 27);
                if (places > 0 && champs.Count > 0)
                {
                    var h = champs.Dequeue(); var c = chemins.Depuis(f.lot, h); if (c == null) continue; if (c.Longueur > A_LA_JOURNEE) { champs.Enqueue(h); continue; } var p = Naitre(f, 0, null, true); p.poste = "champ"; p.boue = 1; var j = new Journal(this, p); float soir = math.min(A(17.2f) + r.NextFloat(-60, 130), JOUR - 10 - j.Duree(c, "outil"));
                    j.Attendre(A(6.05f) + r.NextFloat(0, 200)); j.Marcher(c, false, OUTIL, true); while (j.t < soir - 1) { j.Tenir(h, math.min(soir - j.t, r.NextFloat(28, 70)), new Acte("piocher", "houe", "Bêche un champ"), false, false, r.NextFloat(-0.2f, 0.2f)); if (j.t < soir - 1) j.Tenir(h, math.min(soir - j.t, r.NextFloat(5, 14)), POSE); } j.Marcher(c, true, OUTIL_RETOUR, false, true); j.Rentrer(); j.Clore(); places--;
                }
                else if (loin > 0 && lieux.Sorties.Count > 0)
                {
                    var h = lieux.Sorties[r.NextInt(lieux.Sorties.Count)]; var c = chemins.Depuis(f.lot, h); if (c == null) continue; bool bois = r.NextFloat() < 0.4f; var p = Naitre(f, 0, null, true); p.poste = "route"; p.boue = 1; var j = new Journal(this, p);
                    if (Aller(j, A(6.05f) + r.NextFloat(0, 620), h, r.NextFloat(150, 420), bois ? MARCHE : OUTIL, new Acte(null, null, bois ? "Au bois, hors de vue" : "Aux champs, hors de vue"), bois ? new Acte("porter", "fagot", "Rapporte du bois") : OUTIL_RETOUR)) { j.Clore(); loin--; } else f.pris[0] = false;
                }
                else break;
            }
        }

        // ---------- Les courses du ménage ----------

        Acte Pas(ref Random r, string dit) => new Acte(r.NextFloat() < Faim * 0.85f ? "trainer" : "marche", null, dit); // qui a faim traîne le pas

        readonly List<Halte> boutiques = new List<Halte>(); // devant celles qui sont ouvertes
        // Une femme par foyer, ou sa grande fille si elle travaille : l'eau, le marché, le pain, la messe, le pas de sa porte. Une maison noble y envoie sa servante.
        void Menages()
        {
            var boulangeries = new List<Halte>(); foreach (var a in monde.Ateliers) if (a.Ouvert && lieux.Devantures.TryGetValue(a.Lot, out var h)) (a.Usage == "four" ? boulangeries : boutiques).Add(h);
            foreach (var b in monde.Boutiques) if (b.Ouverte && lieux.Devantures.TryGetValue(b.Lot, out var h)) boutiques.Add(h); foreach (var a in monde.Ateliers) if (a.Ouvert && a.Usage == "four" && a.Commun != null && lieux.Communs.TryGetValue(a.Commun, out var c)) boulangeries.AddRange(c.Where(h => h.sorte == "attente"));
            float pain = 0; foreach (var b in monde.Biens) if (b.Bien == PAIN) pain = (float)math.max(0, b.Couverture);
            foreach (var f in foyers.OrderBy(f => Hash(f.lot, f.rang, 28)))
            {
                int membre = f.freres ? -1 : !f.pris[1] && !f.noble ? 1 : !f.pris[2] ? 2 : -1; if (membre < 0) continue; var r = Tirage(f, 29); var courses = new List<(float heure, int quoi)>(); float marche = 0.27f * (1 - 0.7f * Faim);
                if (r.NextFloat() < 0.36f) courses.Add((r.NextFloat() < 0.6f ? Entre(ref r, 6.1f, 11) : Entre(ref r, 13, 18.6f), 0)); if (r.NextFloat() < marche) courses.Add((Entre(ref r, 6.9f, 15.6f), 1)); if (r.NextFloat() < 0.5f * pain) courses.Add((Entre(ref r, 6.4f, 16), 2));
                if (r.NextFloat() < 0.10f * (1 - 0.5f * Faim)) courses.Add((Entre(ref r, 8, 17), 3)); if (r.NextFloat() < 0.09f) courses.Add((new[] { 6.1f, 11.3f, 16.9f }[r.NextInt(3)], 4)); if (r.NextFloat() < 0.10f) courses.Add((r.NextFloat() < 0.7f ? r.NextFloat(6.6f, 10) : r.NextFloat(14, 18), 5));
                if (lieux.Lavoirs.Count > 0 && math.distance(f.porte, lieux.Lavoirs[0].abord) < 420 && Tirage(f, 65).NextFloat() < (froid ? 0.09f : 0.16f)) courses.Add((Entre(ref r, 7.2f, 17), 6));
                if (courses.Count == 0) continue; courses.Sort((a, b) => a.heure.CompareTo(b.heure)); bool avant = f.pris[membre]; var p = Naitre(f, membre, true, true); if (f.noble) p.poste = SERVICE; var j = new Journal(this, p);
                foreach (var (heure, quoi) in courses)
                    switch (quoi)
                    {
                        case 0: Puiser(j, A(heure), f.porte, ref r); break;
                        case 1: Acheter(j, A(heure), ref r); break;
                        case 2: Proche(j, A(heure), boulangeries, f.porte, 8, r.NextFloat(18, 40), new Acte("panier", "panier", "Va chercher du pain"), new Acte("debout", "panier", "Attend son pain"), new Acte("panier", "panier de pain", "Rapporte du pain"), ref r); break;
                        case 3: Proche(j, A(heure), boutiques, f.porte, 9, r.NextFloat(25, 70), new Acte("panier", "panier", "Va à la boutique"), new Acte("parler", "panier", "Marchande à la boutique"), new Acte("panier", "panier plein", "Revient de la boutique"), ref r); break;
                        case 4: Prier(j, A(heure), f.porte, ref r); break;
                        case 5: Balayer(j, A(heure), ref r); break;
                        case 6: Proche(j, A(heure), lieux.Lavoirs, f.porte, 4, r.NextFloat(80, 190), new Acte("panier", "panier plein", "Va au lavoir"), new Acte("gratter", null, "Lave son linge au lavoir"), new Acte("panier", "panier plein", "Revient du lavoir"), ref r); break;
                    }
                if (j.Sorti) j.Clore(); else f.pris[membre] = avant;
            }
        }

        // La plus proche place d'une liste où l'on puisse aller ; `parmi` : combien on en regarde.
        bool Proche(Journal j, float depart, List<Halte> places, float2 porte, int parmi, float duree, Acte aller, Acte la, Acte retour, ref Random r)
        {
            uint sel = r.NextUInt(1, 1 << 30); foreach (var h in places.OrderBy(h => math.distance(h.abord, porte) * (1 + 0.5f * (math.hash(new uint2(sel, math.hash(h.abord))) % 1000) / 1000f)).Take(parmi)) if (math.distance(h.abord, porte) < 420 && !Complete(h, math.max(depart, j.t) + 1.2f * math.distance(h.abord, porte) / vitesses[j.p.corps][aller.geste], duree) && Aller(j, depart, h, duree, aller, la, retour)) return true; return false;
        }
        void Puiser(Journal j, float depart, float2 porte, ref Random r) => Proche(j, depart, lieux.Puits, porte, 10, r.NextFloat(24, 40), new Acte("seaux", "seaux", "Va chercher de l'eau"), new Acte("puiser", "corde", "Tire de l'eau"), new Acte("seaux", "seaux pleins", "Rapporte de l'eau"), ref r);
        // Au plus tôt une heure après avoir quitté sa porte, l'office est fini ; ceux qui en sortent ne passent pas tous le portail ensemble.
        void Prier(Journal j, float depart, float2 porte, ref Random r)
        {
            var h = lieux.Eglises.OrderBy(e => math.distance(e.abord, porte)).FirstOrDefault(); if (h == null || math.distance(h.abord, porte) > 420) return; var c = chemins.Depuis(j.p.lot, h); if (c == null) return; var va = Pas(ref r, "Va à la messe"); float cloche = depart + 170; // on part à l'avance, chacun selon sa route
            Aller(j, math.max(A(6.03f) + r.NextFloat(0, 25), cloche - j.Duree(c, va.geste) - r.NextFloat(0, 40)), h, 150 + r.NextFloat(0, 45), va, new Acte(null, null, "À la messe"), Pas(ref r, "Revient de la messe"));
        }
        // À côté de sa porte ; nul ne balaie au milieu d'un chantier.
        void Balayer(Journal j, float depart, ref Random r)
        {
            var s = lieux.Seuils[j.p.lot]; float2 dehors = math.normalizesafe(s.pied - s.sortie[0].xz), cote = new float2(-dehors.y, dehors.x) * (r.NextBool() ? 1 : -1);
            foreach (float d in new[] { 1.5f, -1.5f, 2.1f, -2.1f }) { float2 p = s.pied + cote * d + dehors * 0.25f; if (!lieux.Voies.Libre(p) || lieux.Chantiers.Any(c => c.aires.Any(a => a.Distance(p) < 0.5f))) continue; if (!pas.TryGetValue(j.p.lot, out var h)) pas[j.p.lot] = h = new Halte { sorte = "pas", abord = p, ou = new float3(p.x, lieux.Altitude(p), p.y), cap = LieuxDeLaCite.Cap(cote) }; var acte = new Acte("balayer", "balai", "Balaie devant sa porte"); Aller(j, depart, h, r.NextFloat(45, 110), new Acte("marche", null, "Sort de chez soi"), acte, RENTRE); return; }
        }
        readonly Dictionary<int, Halte> pas = new Dictionary<int, Halte>();

        // Un à trois étals, parmi ceux que tient un marchand à cette heure-là. `flane` : il y va les mains vides, et n'en revient pas toujours chargé.
        void Acheter(Journal j, float depart, ref Random r, bool flane = false)
        {
            string pas = flane ? "marche" : "panier", vide = flane ? null : "panier", plein = flane ? null : "panier plein"; Acte retour = !flane ? new Acte("panier", "panier plein", "Rapporte ses provisions") : r.NextFloat() < 0.4f && !maisons[j.p.lot][j.p.foyer].Oisif ? new Acte("porter", "sac", "Rapporte un sac du marché") : RENTRE;
            depart = math.max(depart, j.t); int etals = r.NextInt(1, 4), de = r.NextInt(math.max(1, lieux.Chalands.Count)); Halte ici = null; Chemin premier = null; float2 porte = lieux.Seuils[j.p.lot].pied;
            for (int e = 0; e < etals; e++)
            {
                bool trouve = false;
                for (int k = 0; k < lieux.Chalands.Count && !trouve; k++)
                {
                    var h = lieux.Chalands[(de + k * 7) % lieux.Chalands.Count]; if (ici != null && h.lot == ici.lot || !tenus.TryGetValue(h.lot, out var ouvert)) continue;
                    // À vol d'oiseau d'abord : un chemin ne se cherche que vers un étal encore ouvert où il y a de la place.
                    float duree = r.NextFloat(28, 65), part = ici == null ? depart : j.t, vole = math.distance(h.abord, ici == null ? porte : ici.abord) / vitesses[j.p.corps][pas]; if (part + 0.8f * vole + duree > ouvert.y || Tenue(h, part + 1.2f * vole, part + 1.2f * vole + duree)) continue;
                    var c = ici == null ? chemins.Depuis(j.p.lot, h) : chemins.Entre(ici, h); if (c == null) continue; float arrive = part + j.Duree(c, pas); if (arrive < ouvert.x || arrive + duree > ouvert.y || Tenue(h, arrive, arrive + duree)) continue; var rentre = chemins.Depuis(j.p.lot, h); if (rentre == null || arrive + duree + j.Duree(rentre, retour.geste) > JOUR - 5 || !Prendre(h, arrive, arrive + duree)) continue;
                    if (ici == null) j.Attendre(depart); j.Marcher(c, false, new Acte(pas, e == 0 ? vide : plein, e == 0 ? "Va au marché" : "Au marché"), ici == null); j.Tenir(h, duree, new Acte(r.NextFloat() < 0.6f ? "parler" : "debout", e == 0 ? vide : plein, h.sorte == "changeur" ? "Change sa monnaie" : "Marchande à un étal")); ici = h; premier = rentre; de += k * 7 + 1; trouve = true;
                }
                if (!trouve) break;
            }
            if (ici != null) { j.Marcher(premier, true, retour, false, true); j.Rentrer(); }
        }

        // ---------- Le voisinage ----------

        // Les foyers dont la porte est à portée d'une place, les plus proches d'abord, et dont ce membre est encore chez lui.
        IEnumerable<Foyer> Voisins(float2 ou, int membre, Func<Foyer, bool> si = null, float portee = VOISINAGE) => foyers.Where(f => !f.pris[membre] && math.distancesq(f.porte, ou) < portee * portee && (si == null || si(f))).OrderBy(f => math.distancesq(f.porte, ou) * (0.4f + (Hash(f.lot, f.rang, (int)(ou.x * 3) + 33) % 1000) / 1000f));
        static bool Ancien(Foyer f) => Hash(f.lot, f.rang, 34) % 100 < 45;   // les autres foyers ont un nourrisson

        // Deux ou trois enfants par ronde, matin et soir. Une ville qui a faim ne les entend plus : ils restent plantés là.
        void Enfants()
        {
            foreach (var ronde in lieux.Jeux.GroupBy(h => h.lot))
            {
                var places = ronde.ToList(); var r = new Random(Hash(ronde.Key, 0, 35));
                foreach (var (de, a) in new[] { (7.6f, 11.2f), (13.4f, 17.6f) })
                {
                    if (r.NextFloat() < (froid ? 0.35f : 0.12f)) continue; float debut = A(r.NextFloat(de, a - 1.6f)), fin = math.min(A(a), debut + r.NextFloat(280, 560)); int n = r.NextFloat() < 0.6f ? 3 : 2, k = 0; bool court = r.NextFloat() > Faim * 1.6f;
                    var eux = new List<(Journal j, Chemin c, Halte h)>(); foreach (var f in Voisins(places[0].abord, 3).Take(9)) { if (k == n) break; var c = chemins.Depuis(f.lot, places[k]); if (c == null) continue; eux.Add((new Journal(this, Naitre(f, 3)), c, places[k++])); }
                    if (eux.Count == 0) continue; float tous = eux.Max(e => debut + e.j.Duree(e.c, "marche")) + 3, tour = eux.Max(e => e.j.Duree(e.h.ronde, "course")); var reprises = new List<(int tours, float pause)>(); for (float t = tous; t < fin;) { int q = r.NextInt(1, 4); float pause = r.NextFloat(4, 11); reprises.Add((q, pause)); t += q * tour + pause; }
                    foreach (var (j, c, h) in eux)
                    {
                        j.p.poste = null; j.Attendre(debut); j.Marcher(c, false, new Acte("marche", null, "Va jouer"), true); j.Tenir(h, 0, new Acte("debout", null, "Joue dehors"));
                        if (!court) j.Attendre(fin); else { float depart = tous; foreach (var (tours, pause) in reprises) { j.Attendre(depart); for (int q = 0; q < tours; q++) j.Marcher(h.ronde, false, new Acte("course", null, "Joue à courir"), false, false, tour); depart += tours * tour + pause; j.Tenir(h, 0, new Acte(r.NextBool() ? "parler" : "debout", null, "Joue dehors")); } j.Attendre(depart); }
                        j.Marcher(c, true, new Acte("marche", null, "Rentre chez soi"), false, true); j.Rentrer(); j.Clore();
                    }
                }
            }
        }

        void Anciens()
        {
            foreach (var h in lieux.Bancs)
            {
                var r = new Random(Hash((int)(h.ou.x * 10), (int)(h.ou.z * 10), 36));
                foreach (var (de, a) in new[] { (8f, 11.5f), (13.2f, 17f) })
                {
                    if (r.NextFloat() < (froid ? 0.75f : 0.45f)) continue; foreach (var f in Voisins(h.abord, 4, Ancien).Take(4)) { var j = new Journal(this, Naitre(f, 4)); if (Aller(j, A(r.NextFloat(de, a - 1)), h, r.NextFloat(170, 420), Pas(ref r, "Va s'asseoir dehors"), new Acte("assis", null, "Assis au soleil"), Pas(ref r, "Rentre chez soi"))) { j.Clore(); break; } f.pris[4] = false; }
                }
            }
        }

        // Deux ou trois voisins s'arrêtent et causent. Le premier arrivé attend les autres.
        void Causeurs()
        {
            foreach (var groupe in lieux.Causettes.GroupBy(h => h.lot))
            {
                var places = groupe.ToList(); var r = new Random(Hash(groupe.Key, 0, 37)); if (r.NextFloat() < Faim) continue;
                for (int fois = 0; fois < 4; fois++)
                {
                    float debut = A(7 + fois * 2.9f) + r.NextFloat(0, 260), fin = debut + r.NextFloat(110, 260); if (fin > A(18.4f)) break; if (r.NextFloat() < 0.25f) continue; var eux = new List<(Journal j, Chemin c, Halte h)>();
                    foreach (var h in places)
                    {
                        int membre = r.NextFloat() < 0.6f ? 2 : 4; foreach (var f in Voisins(h.abord, membre, membre == 4 ? Ancien : (Func<Foyer, bool>)null).Take(4)) { var c = chemins.Depuis(f.lot, h); if (c == null) continue; var j = new Journal(this, Naitre(f, membre)); if (fin + j.Duree(c, "marche") > JOUR - 5) { f.pris[membre] = false; continue; } eux.Add((j, c, h)); break; }
                    }
                    if (eux.Count < 2) { foreach (var (j, _, _) in eux) maisons[j.p.lot][j.p.foyer].pris[j.p.membre] = false; continue; } float tous = eux.Max(e => debut + e.j.Duree(e.c, "marche"));
                    if (eux.Any(e => !Prendre(e.h, debut, fin + 2))) { foreach (var (j, _, _) in eux) maisons[j.p.lot][j.p.foyer].pris[j.p.membre] = false; continue; }
                    foreach (var (j, c, h) in eux) { j.Attendre(debut); j.Marcher(c, false, MARCHE, true); if (j.t < tous - 1) j.Tenir(h, tous - j.t, new Acte("debout", null, "Attend quelqu'un")); j.Tenir(h, 0, new Acte("parler", null, "Cause avec les voisins")); j.Attendre(math.max(fin, j.t + 30) + r.NextFloat(0, 4)); j.Marcher(c, true, RENTRE, false, true); j.Rentrer(); j.Clore(); }
                }
            }
        }

        // Quelques-uns tendent la main au portail de l'église ; beaucoup, partout où l'on passe, quand la ville a faim.
        void Mendiants()
        {
            int n = (int)math.round(math.lerp(3, 60, Faim)); var places = lieux.Aumones.Concat(Faim > 0 ? lieux.Causettes.GroupBy(h => h.lot).Select(g => g.First()) : Enumerable.Empty<Halte>()).ToList();
            foreach (var h in places)
            {
                if (n <= 0) break; var r = new Random(Hash((int)(h.ou.x * 10), (int)(h.ou.z * 10), 38)); float depart = A(6.5f) + r.NextFloat(0, 200);
                foreach (var f in foyers.Where(f => f.metier == PAYSANS && f.niveau == 1 && !f.Oisif && !f.pris[4] && Ancien(f)).OrderBy(f => math.distancesq(f.porte, h.abord)).Take(6))
                {
                    var p = Naitre(f, 4, null, true); p.robe = Un(BURES, ref r); p.chaperon = Un(BURES, ref r); p.boue = 1; p.maigreur = math.max(p.maigreur, 0.6f); p.poste = "aumône"; var j = new Journal(this, p); var c = chemins.Depuis(f.lot, h); if (c == null) { f.pris[4] = false; continue; }
                    float fin = JOUR - 40 - r.NextFloat(0, 300) - j.Duree(c, "trainer"); if (Aller(j, depart, h, math.max(60, fin - depart - j.Duree(c, "trainer")), new Acte("trainer", null, "Va demander l'aumône"), new Acte("mendier", "écuelle", "Demande l'aumône"), new Acte("trainer", null, "Rentre chez soi"))) { j.Clore(); n--; break; } f.pris[4] = false;
                }
            }
        }
    }
}
