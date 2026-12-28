using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Un mois de l'année d'une terre : ses jours, sa saison, sa température ordinaire, et ce que la saison fait à la récolte (1 : l'année moyenne).
    public sealed class MoisDeLAnnee { public int Premier, Dernier; public string Saison; public double TemperatureC, Recolte; }

    // La saison d'une terre et le temps qu'il y fait (`sim/temps.py`) : le ciel et la température du jour, puis les douze mois. Le ciel se lit, il
    // n'agit sur rien ; `Recolte` est le facteur de saison du monde.
    public sealed class TempsLu
    {
        public static readonly IReadOnlyList<string> SAISONS = new[] { "hiver", "printemps", "ete", "automne" };
        public static readonly IReadOnlyList<string> CIELS = new[] { "soleil", "eclaircies", "couvert", "brouillard", "vent", "pluie", "orage", "neige", "gel", "chaleur" };
        public long CellId, Tick; public DateDuMonde Date; public string Saison, NomDeLaSaison, Ciel, NomDuCiel; public double TemperatureC, HeuresDeJour, Recolte;
        public List<MoisDeLAnnee> Mois = new List<MoisDeLAnnee>();
        public MoisDeLAnnee MoisDu(long jourDeLAnnee) => Mois.FirstOrDefault(m => jourDeLAnnee >= m.Premier && jourDeLAnnee <= m.Dernier);
    }

    // Lit GET /temps. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientTemps : IDisposable
    {
        const int MOIS_PAR_AN = 12;
        readonly ServiceLocal service;
        public ClientTemps(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "temps : "); }
        public void Dispose() => service.Dispose();
        public Lecture<TempsLu> Lire(long cellule) => service.Demander(HttpMethod.Get, "/temps?cell=" + cellule.ToString(CultureInfo.InvariantCulture), Temps);
        public static Lecture<TempsLu> Relire(string json) => Champs.Relire(json, "temps : ", Temps);

        static TempsLu Temps(Dictionary<string, object> r)
        {
            var t = new TempsLu
            {
                CellId = ServiceLocal.Entier(r, "cell_id", 0), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r), Saison = Parmi(r, "saison", TempsLu.SAISONS), NomDeLaSaison = Texte(r, "saison_nom"),
                Ciel = Parmi(r, "ciel", TempsLu.CIELS), NomDuCiel = Texte(r, "ciel_nom"), TemperatureC = Nombre(r, "temperature_c"), HeuresDeJour = Kilos(r, "jour_h"), Recolte = Kilos(r, "recolte"),
            };
            int attendu = 1;
            foreach (var (o, c) in Objets(r, "mois"))
            {
                var m = new MoisDeLAnnee { Premier = (int)ServiceLocal.Entier(o, c + ".premier_jour", 1), Dernier = (int)ServiceLocal.Entier(o, c + ".dernier_jour", 1), Saison = Parmi(o, c + ".saison", TempsLu.SAISONS), TemperatureC = Nombre(o, c + ".temperature_c"), Recolte = Kilos(o, c + ".recolte") };
                if (m.Premier != attendu || m.Dernier < m.Premier) throw ServiceLocal.Refus(c + ".premier_jour", "le lendemain du mois d'avant, " + attendu + ",", (double)m.Premier);
                attendu = m.Dernier + 1; t.Mois.Add(m);
            }
            if (t.Mois.Count != MOIS_PAR_AN) throw ServiceLocal.Refus("mois", MOIS_PAR_AN + " mois", (double)t.Mois.Count);
            return t;
        }

        static string Parmi(Dictionary<string, object> o, string chemin, IReadOnlyList<string> mots)
        {
            string lu = Texte(o, chemin); return mots.Contains(lu) ? lu : throw ServiceLocal.Refus(chemin, "un mot parmi " + string.Join(", ", mots), lu);
        }
    }
}
