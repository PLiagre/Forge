using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // De la plus grave à la moins grave.
    public enum Gravite { Danger, Attention, Information, Bonne }

    // Un cas d'une alerte. `Cle` ne change pas tant que sa cause dure ; `Dit` est la phrase entière, `Lieu` et `Mesure` la même chose en deux mots.
    // `Tenue` : à qui est le lieu, nul quand le cas n'en vise aucun des siens. `CellId` et `Rang` : où il mène, nuls d'un fait sans lieu. `Depuis` : le jour du monde où il a
    // commencé, négatif s'il a précédé le premier. `Vers` : où l'on y répond, quand ce n'est pas une terre.
    public sealed class CasDAlerte { public string Cle, Dit, Lieu, Mesure, Tenue; public long? CellId, Rang, Depuis, Armee, Bataille, Guerre, Lot; public Destination Vers; }

    // Une sorte d'alerte et ses cas, du plus au moins pressant. `Nombre` les compte tous, même ceux que la réponse ne porte pas.
    public sealed class AlerteLue { public string Sorte, Nom; public Gravite Gravite; public long Nombre; public List<CasDAlerte> Cas = new List<CasDAlerte>(); }

    // Un fait daté du monde. `ChezVous` : la maison qui lit, ou un de ses vassaux, y est mêlée.
    public sealed class NouvelleLue { public string Cle, Sorte, Nom, Dit; public Gravite Gravite; public long? CellId, Rang; public long Tick; public DateDuMonde Date; public bool ChezVous; }

    // Ce qui réclame l'œil d'une maison au jour servi, et les nouvelles de son année (`sim/alertes.py`). Rien n'est calculé ici.
    public sealed class AlertesLues
    {
        public string Maison; public long Tick; public DateDuMonde Date;
        public List<AlerteLue> Alertes = new List<AlerteLue>(); public List<NouvelleLue> Nouvelles = new List<NouvelleLue>();
    }

    // Lit GET /alertes. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientAlertes : IDisposable
    {
        // Les sortes servies : chacune a son icône dans le cabinet.
        public static readonly IReadOnlyList<string> SORTES = new[] { "siege", "attaque", "bataille", "peste", "famine", "fievre", "incendie", "guerre", "appel", "revolte", "ordre", "refus", "perte", "defaite", "evenement", "complot", "menace", "agent", "vivres", "grenier", "reserve", "chantier", "dette", "route_perdue",
            "pacte", "offre", "rupture", "paix", "hommage", "mission", "terre", "alliance", "cadeau", "victoire", "prise", "acheve", "route_gagnee", "sans_heritier", "mariage", "maladie", "conseil", "intrigue", "excommunie", "election", "titre", "empereur", "concile", "deuil", "naissance" };
        readonly ServiceLocal service;
        public ClientAlertes(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "alertes : "); }
        public void Dispose() => service.Dispose();
        public Lecture<AlertesLues> Lire(string maison) => service.Demander(HttpMethod.Get, "/alertes?maison=" + Uri.EscapeDataString(maison), r => Alertes(r, maison));
        public static Lecture<AlertesLues> Relire(string json, string maison) => Champs.Relire(json, "alertes : ", r => Alertes(r, maison));

        static AlertesLues Alertes(Dictionary<string, object> r, string maison)
        {
            var lues = new AlertesLues { Maison = Texte(r, "maison"), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r) };
            if (lues.Maison != maison) throw ServiceLocal.Refus("maison", "la maison demandée", lues.Maison);
            foreach (var (o, c) in Objets(r, "alertes"))
            {
                var a = new AlerteLue { Sorte = Sorte(o, c), Nom = Texte(o, c + ".nom"), Gravite = Grave(o, c), Nombre = ServiceLocal.Entier(o, c + ".nombre", 1) };
                foreach (var (x, p) in Objets(o, c + ".cas"))
                    a.Cas.Add(new CasDAlerte
                    {
                        Cle = Texte(x, p + ".cle"), Dit = Texte(x, p + ".dit"), Lieu = Texte(x, p + ".lieu"), Mesure = Texte(x, p + ".mesure"), CellId = CompteOuNul(x, p + ".cell_id"), Rang = CompteOuNul(x, p + ".rang"), Depuis = Nul(x, p + ".depuis") ? (long?)null : ServiceLocal.Entier(x, p + ".depuis", long.MinValue),
                        Tenue = x.ContainsKey("tenue") ? TexteOuNul(x, p + ".tenue") : null, Armee = Visee(x, p, "armee"), Bataille = Visee(x, p, "bataille"), Guerre = Visee(x, p, "guerre"), Lot = Visee(x, p, "lot"), Vers = x.ContainsKey("vers") ? ClientPage.Vers(x, p + ".vers") : null,
                    });
                if (a.Cas.Count == 0 || a.Cas.Count > a.Nombre) throw ServiceLocal.Refus(c + ".cas", "de un à " + a.Nombre + " cas", (double)a.Cas.Count);
                lues.Alertes.Add(a);
            }
            foreach (var (o, c) in Objets(r, "nouvelles"))
                lues.Nouvelles.Add(new NouvelleLue
                {
                    Cle = Texte(o, c + ".cle"), Sorte = Sorte(o, c), Nom = Texte(o, c + ".nom"), Dit = Texte(o, c + ".dit"), Gravite = Grave(o, c), CellId = CompteOuNul(o, c + ".cell_id"), Rang = CompteOuNul(o, c + ".rang"),
                    Tick = ServiceLocal.Entier(o, c + ".tick", 0), Date = ServiceLocal.Date(o), ChezVous = Vrai(o, c + ".chez_vous"),
                });
            return lues;
        }

        static string Sorte(Dictionary<string, object> o, string c) { string s = Texte(o, c + ".sorte"); return SORTES.Contains(s) ? s : throw ServiceLocal.Refus(c + ".sorte", "une sorte parmi " + string.Join(", ", SORTES), s); }
        static Gravite Grave(Dictionary<string, object> o, string c)
        {
            string lu = Texte(o, c + ".gravite");
            return lu == "danger" ? Gravite.Danger : lu == "attention" ? Gravite.Attention : lu == "information" ? Gravite.Information : lu == "bonne" ? Gravite.Bonne : throw ServiceLocal.Refus(c + ".gravite", "danger, attention, information ou bonne", lu);
        }
        static long? CompteOuNul(Dictionary<string, object> o, string chemin) => Nul(o, chemin) ? (long?)null : ServiceLocal.Entier(o, chemin, 0);
        static long? Visee(Dictionary<string, object> o, string c, string cle) => o.ContainsKey(cle) ? CompteOuNul(o, c + "." + cle) : null;
    }
}
