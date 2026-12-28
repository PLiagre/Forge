using System;
using System.Collections.Generic;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Ce qu'un choix pose au pays : la grandeur (`Cle`, celle du moteur) telle que le monde la nomme, sa valeur (0,25 = +25 %) et sa durée en jours (nulle : elle dure).
    public sealed class EffetDuChoix { public string Cle, Nom, Grandeur, Portee; public double Valeur; public long? Jours; }

    // Un choix offert : ce qu'il coûte au grenier (nul : rien), ce qu'il fait à chaque jauge, ce qu'il pose, et pourquoi le monde le refuserait.
    public sealed class ChoixOffert { public string Id, Nom, Dit, Refus; public double? GrenierKg; public Dictionary<string, double> Jauges = new Dictionary<string, double>(); public List<EffetDuChoix> Effets = new List<EffetDuChoix>(); }

    // L'événement qu'une maison doit trancher avant `FermeAuTick` ; passé ce jour, le monde prend `ParDefaut`.
    public sealed class EvenementOuvert
    {
        public string Id, Nom, Dit, ParDefaut; public long Ouvert, FermeAuTick; public DateDuMonde OuvertLe; public List<LieuDuPays> Lieux = new List<LieuDuPays>(); public List<ChoixOffert> Choix = new List<ChoixOffert>();
        // Change quand l'événement change ; elle dit au cabinet qu'un autre s'est ouvert.
        public string Cle => Id + ":" + Ouvert;
    }

    // La réponse entière : `Ouvert` nul, rien à trancher.
    public sealed class EvenementLu { public string Maison; public long Tick; public DateDuMonde Date; public EvenementOuvert Ouvert; }

    // Lit GET /evenement. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientEvenement : IDisposable
    {
        readonly ServiceLocal service;
        public ClientEvenement(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "événement : "); }
        public void Dispose() => service.Dispose();
        public Lecture<EvenementLu> Lire(string maison) => service.Demander(HttpMethod.Get, "/evenement?maison=" + Uri.EscapeDataString(maison), r => Evenement(r, maison));
        public static Lecture<EvenementLu> Relire(string json, string maison) => Champs.Relire(json, "événement : ", r => Evenement(r, maison));

        static EvenementLu Evenement(Dictionary<string, object> r, string maison)
        {
            var lu = new EvenementLu { Maison = Texte(r, "maison"), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r) };
            if (lu.Maison != maison) throw ServiceLocal.Refus("maison", "la maison demandée", lu.Maison);
            if (Nul(r, "evenement")) return lu;
            var o = Objet(r, "evenement"); const string E = "evenement"; var le = Objet(o, E + ".ouvert_date");
            var e = lu.Ouvert = new EvenementOuvert
            {
                Id = Texte(o, E + ".identifiant"), Nom = Texte(o, E + ".nom"), Dit = Texte(o, E + ".dit"), ParDefaut = Texte(o, E + ".par_defaut"), Ouvert = ServiceLocal.Entier(o, E + ".ouvert", 0), FermeAuTick = ServiceLocal.Entier(o, E + ".ferme_au_tick", 0),
                OuvertLe = new DateDuMonde(ServiceLocal.Entier(le, E + ".ouvert_date.annee", 1), ServiceLocal.Entier(le, E + ".ouvert_date.jour_de_l_annee", 1)),
            };
            foreach (object lieu in Liste(o, E + ".lieux"))
                e.Lieux.Add(lieu is List<object> paire && paire.Count == 2 && paire[0] is double cellule && paire[1] is double rang && cellule >= 0 && rang >= 0 ? new LieuDuPays((long)cellule, (long)rang) : throw ServiceLocal.Refus(E + ".lieux", "des paires [terre, rang]", lieu));
            foreach (var (x, c) in Objets(o, E + ".choix"))
            {
                var choix = new ChoixOffert { Id = Texte(x, c + ".id"), Nom = Texte(x, c + ".nom"), Dit = Texte(x, c + ".dit"), Refus = TexteOuNul(x, c + ".refus"), GrenierKg = Nul(x, c + ".grenier_kg") ? (double?)null : Kilos(x, c + ".grenier_kg") };
                foreach (var jauge in Objet(x, c + ".jauges")) choix.Jauges.Add(jauge.Key, ServiceLocal.Nombre(jauge.Value, c + ".jauges." + jauge.Key));
                foreach (var (m, p) in Objets(x, c + ".modificateurs"))
                    choix.Effets.Add(new EffetDuChoix { Cle = Texte(m, p + ".grandeur"), Nom = Texte(m, p + ".nom"), Grandeur = Texte(m, p + ".grandeur_nom"), Portee = Texte(m, p + ".portee"), Valeur = Nombre(m, p + ".valeur"), Jours = Nul(m, p + ".duree_jours") ? (long?)null : ServiceLocal.Entier(m, p + ".duree_jours", 1) });
                e.Choix.Add(choix);
            }
            if (e.Choix.Count == 0) throw ServiceLocal.Refus(E + ".choix", "au moins un choix", 0d);
            return lu;
        }
    }
}
