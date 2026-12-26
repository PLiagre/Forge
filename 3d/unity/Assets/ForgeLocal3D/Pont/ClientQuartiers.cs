using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Ce que vaut le plan d'une ville, compté par `sim/quartiers.py` : pour chaque maison, l'eau qu'elle boit, la foule, la fièvre, le feu et
    // les chemins ; les points d'eau et ce qui les salit ; les feux et les fièvres passés, du plus récent au plus ancien ; et ce que ce
    // plan promet en `Ans` années.
    public sealed class QuartiersLus
    {
        public long CellId, Tick, Ans; public string Nom; public DateDuMonde Date; public AttenduLu Attendu; public List<VueDuPlan> Vues; public List<PointDEau> Points;
        public Dictionary<int, MaisonJugee> Maisons = new Dictionary<int, MaisonJugee>(); public List<FievreLue> Fievres; public List<IncendieLu> Incendies;
    }

    // Une question qu'on pose au plan : ce qu'elle mesure, ses mots du meilleur au pire, et les mesures où l'on passe de l'un à l'autre.
    public sealed class VueDuPlan { public string Vue, Nom, Dit; public List<string> Mots; public List<double> Seuils; }
    // Ce que chaque vue dit d'une maison, dans l'ordre des vues : le rang du mot, et la mesure.
    public sealed class MaisonJugee { public int Lot; public int[] Classes; public double[] Mesures; }
    // Ce qu'on peut attendre d'un plan : des fièvres, des incendies, les maisons qu'ils prennent et les morts des deux.
    public sealed class AttenduLu { public double Fievres, Incendies, Maisons, Morts; }

    // Un puits, une fontaine ou la rivière. `Lot` : celui d'un puits qu'on a creusé, -1 d'un commun et de la rivière. `Souillure` : ce que
    // son eau porte, de 0 à 1. Dans un devis, `SouillureAvant` et `HabitantsAvant` disent aujourd'hui ; -1 ailleurs, et d'un puits à creuser.
    public sealed class PointDEau : LigneDuLivre
    {
        public string Nom, Sorte, Mot; public int Lot = -1, Classe; public long Habitants, HabitantsAvant = -1; public double Fievres, Souillure, SouillureAvant = -1;
        public List<RejetLu> Souillent = new List<RejetLu>();
    }
    // Ce que les maisons d'un usage jettent autour d'un point d'eau : la part qui vient d'elles, et lesquelles.
    public sealed class RejetLu : LigneDuLivre { public string Usage, Nom; public double Part; public long Maisons; public List<int> Lots; }

    // Une fièvre, partie d'un point d'eau ; un incendie, parti d'une maison. `EnRuine` : combien de celles qu'il a prises le sont encore.
    public sealed class FievreLue : LigneDuLivre { public string Nom; public int Lot; public long Tick, IlYAJours, Malades, Morts; public bool EnCours; }
    public sealed class IncendieLu : LigneDuLivre { public string Rue; public int Lot; public List<int> Lots; public long Tick, IlYAJours, Morts, EnRuine; public double GrainKg; }

    // Lit GET /cite/quartiers. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientQuartiers : IDisposable
    {
        public const string EAU = "eau", FOULE = "foule", FIEVRE = "fievre", FEU = "feu", CHEMINS = "chemins", RIVIERE = "riviere", FONTAINE = "fontaine";
        public const int VUES = 5; // autant que l'écran en montre d'une place
        public const int MOTS = 4; // ceux d'une vue, du meilleur au pire : l'écran leur donne quatre teintes
        readonly ServiceLocal service;
        public ClientQuartiers(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "plan : "); }
        public void Dispose() => service.Dispose();

        public Lecture<QuartiersLus> Lire(long cellule) => service.Demander(HttpMethod.Get, "/cite/quartiers?cell=" + cellule.ToString(CultureInfo.InvariantCulture), Quartiers);

        // Le même contrat, d'un texte déjà lu.
        public static Lecture<QuartiersLus> Relire(string json) => Champs.Relire(json, "plan : ", Quartiers);

        static QuartiersLus Quartiers(Dictionary<string, object> r)
        {
            var q = new QuartiersLus { CellId = ServiceLocal.Entier(r, "cell_id", 0), Nom = Texte(r, "nom"), Ans = ServiceLocal.Entier(r, "ans", 1), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r), Attendu = Attendu(Objet(r, "attendu"), "attendu") };
            q.Vues = Objets(r, "vues").Select(v => Vue(v.objet, v.chemin)).ToList(); if (q.Vues.Count == 0) throw new ServiceLocal.Refusee("clé vues : au moins une vue attendue");
            foreach (var (o, p) in Objets(r, "maisons"))
            {
                var m = new MaisonJugee { Lot = (int)ServiceLocal.Entier(o, p + ".lot", 0), Classes = Liste(o, p + ".classes").Select(c => Rang(c, p + ".classes")).ToArray(), Mesures = Nombres(o, p + ".mesures").ToArray() };
                if (m.Classes.Length != q.Vues.Count || m.Mesures.Length != q.Vues.Count) throw ServiceLocal.Refus(p, "un mot et une mesure pour chaque vue", (double)m.Classes.Length); q.Maisons.Add(m.Lot, m);
            }
            q.Points = Objets(r, "points").Select(x => { var point = Point(x.objet, x.chemin); point.Lot = LotOuRien(x.objet, x.chemin + ".lot"); foreach (var (o, p, rejet) in Rejets(x.objet, x.chemin, point)) rejet.Maisons = (rejet.Lots = Lots(o, p + ".lots")).Count; return point; }).ToList();
            q.Fievres = Objets(r, "fievres").Select(f => Fievre(f.objet, f.chemin)).ToList(); q.Incendies = Objets(r, "incendies").Select(i => Incendie(i.objet, i.chemin)).ToList(); return q;
        }

        static VueDuPlan Vue(Dictionary<string, object> o, string p)
        {
            var v = new VueDuPlan { Vue = Texte(o, p + ".vue"), Nom = Texte(o, p + ".nom"), Dit = Texte(o, p + ".dit"), Mots = Textes(o, p + ".mots"), Seuils = Nombres(o, p + ".seuils") };
            if (v.Mots.Count != MOTS || v.Seuils.Count != MOTS - 1) throw ServiceLocal.Refus(p, MOTS.ToString(CultureInfo.InvariantCulture) + " mots, et un seuil entre deux", (double)v.Mots.Count); return v;
        }

        // ---------- Ce que le devis et le livre disent du plan, dans les mêmes mots ----------

        internal static AttenduLu Attendu(Dictionary<string, object> o, string p) => new AttenduLu { Fievres = Kilos(o, p + ".fievres"), Incendies = Kilos(o, p + ".incendies"), Maisons = Kilos(o, p + ".maisons"), Morts = Kilos(o, p + ".morts") };
        internal static int Classe(Dictionary<string, object> o, string chemin) => Rang(ServiceLocal.Valeur(o, chemin), chemin);
        static int Rang(object v, string chemin) => v is double d && d >= 0 && d < MOTS && d == Math.Floor(d) ? (int)d : throw ServiceLocal.Refus(chemin, "le rang d'un des " + MOTS.ToString(CultureInfo.InvariantCulture) + " mots", v);

        internal static PointDEau Point(Dictionary<string, object> o, string p)
        {
            var e = new PointDEau { Nom = Texte(o, p + ".nom"), Sorte = Texte(o, p + ".sorte"), Mot = Texte(o, p + ".mot"), Classe = Classe(o, p + ".classe"), Habitants = ServiceLocal.Entier(o, p + ".habitants", 0), Fievres = Kilos(o, p + ".fievres"), Souillure = Part(o, p + ".souillure") };
            if (e.Sorte != ClientCite.PUITS && e.Sorte != FONTAINE && e.Sorte != RIVIERE) throw ServiceLocal.Refus(p + ".sorte", ClientCite.PUITS + ", " + FONTAINE + " ou " + RIVIERE, e.Sorte); return e;
        }

        // Ce qui salit ce point, ajouté à mesure : le livre y lit des lieux, le plan et les devis des lots.
        internal static IEnumerable<(Dictionary<string, object> objet, string chemin, RejetLu rejet)> Rejets(Dictionary<string, object> o, string chemin, PointDEau point)
        {
            foreach (var (s, p) in Objets(o, chemin + ".souillent")) { var rejet = new RejetLu { Usage = Texte(s, p + ".usage"), Nom = Texte(s, p + ".nom"), Part = Part(s, p + ".part") }; point.Souillent.Add(rejet); yield return (s, p, rejet); }
        }

        internal static FievreLue Fievre(Dictionary<string, object> o, string p) => new FievreLue { Nom = Texte(o, p + ".nom"), Lot = LotOuRien(o, p + ".lot"), Tick = ServiceLocal.Entier(o, p + ".tick", 0), IlYAJours = ServiceLocal.Entier(o, p + ".il_y_a_jours", 0), Malades = ServiceLocal.Entier(o, p + ".malades", 0), Morts = ServiceLocal.Entier(o, p + ".morts", 0), EnCours = Vrai(o, p + ".en_cours") };
        internal static IncendieLu Incendie(Dictionary<string, object> o, string p)
        {
            var i = new IncendieLu { Rue = Texte(o, p + ".rue"), Lot = (int)ServiceLocal.Entier(o, p + ".lot", 0), Lots = Lots(o, p + ".lots"), Tick = ServiceLocal.Entier(o, p + ".tick", 0), IlYAJours = ServiceLocal.Entier(o, p + ".il_y_a_jours", 0), Morts = ServiceLocal.Entier(o, p + ".morts", 0), EnRuine = ServiceLocal.Entier(o, p + ".en_ruine", 0), GrainKg = Kilos(o, p + ".grain_kg") };
            if (!i.Lots.Contains(i.Lot)) throw ServiceLocal.Refus(p + ".lots", "la maison d'où il est parti parmi elles", (double)i.Lot); return i;
        }
    }
}
