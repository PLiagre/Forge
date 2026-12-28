using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Une terre du pays. Ses habitants, sa réserve, sa faim et sa récolte ne comptent que les lieux du pays ; `Tenue` et `Seigneur` disent à qui est
    // son bourg. `ReserveJours` nul : personne n'y vit.
    public sealed class TerreDuRegistre { public long CellId, Lieux, Habitants, FaimJours; public string Nom, Tenue, Seigneur; public double ReserveKg, Recolte30jKg; public double? ReserveJours; }

    // Un vassal direct, avec ce que tiennent les siens ; `Lieu` nomme son siège. `GrenierKg` nul : il n'a pas de grenier.
    public sealed class VassalDuRegistre { public string Maison, Nom, Lieu; public long CellId, Rang, Lieux, Habitants; public double? GrenierKg; }

    // Un chantier ouvert : la part faite, les jours qui restent avec tous ses bras, et ce qui l'a arrêté au dernier jour (nul : on y travaille).
    // `Lot` nul : un ouvrage, ou un bâtiment de province.
    public sealed class ChantierDuRegistre { public string Cle, Ouvrage, Nom, Lieu, Arret; public long CellId, Jours; public long? Lot; public double Part; }

    // Les listes d'une maison au jour servi (`sim/registre.py`) : ses terres, ses vassaux directs, ses chantiers ouverts.
    public sealed class RegistreLu
    {
        public string Maison, Nom; public long Tick; public DateDuMonde Date;
        public List<TerreDuRegistre> Terres = new List<TerreDuRegistre>(); public List<VassalDuRegistre> Vassaux = new List<VassalDuRegistre>(); public List<ChantierDuRegistre> Chantiers = new List<ChantierDuRegistre>();
        public TerreDuRegistre Terre(long cellule) => Terres.FirstOrDefault(t => t.CellId == cellule);
    }

    // Lit GET /registre. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientRegistre : IDisposable
    {
        static readonly string[] TENUES = { "vous", "vassal", "autre", "personne" };
        readonly ServiceLocal service;
        public ClientRegistre(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "registre : "); }
        public void Dispose() => service.Dispose();
        public Lecture<RegistreLu> Lire(string maison) => service.Demander(HttpMethod.Get, "/registre?maison=" + Uri.EscapeDataString(maison), r => Registre(r, maison));
        public static Lecture<RegistreLu> Relire(string json, string maison) => Champs.Relire(json, "registre : ", r => Registre(r, maison));

        static RegistreLu Registre(Dictionary<string, object> r, string maison)
        {
            var lu = new RegistreLu { Maison = Texte(r, "maison"), Nom = Texte(r, "nom"), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r) };
            if (lu.Maison != maison) throw ServiceLocal.Refus("maison", "la maison demandée", lu.Maison);
            foreach (var (o, c) in Objets(r, "terres"))
            {
                var t = new TerreDuRegistre
                {
                    CellId = ServiceLocal.Entier(o, c + ".cell_id", 0), Nom = Texte(o, c + ".nom"), Tenue = Texte(o, c + ".tenue"), Seigneur = TexteOuNul(o, c + ".seigneur"), Lieux = ServiceLocal.Entier(o, c + ".lieux", 1),
                    Habitants = ServiceLocal.Entier(o, c + ".habitants", 0), ReserveKg = Kilos(o, c + ".reserve_kg"), ReserveJours = KilosOuNul(o, c + ".reserve_jours"), FaimJours = ServiceLocal.Entier(o, c + ".faim_jours", 0), Recolte30jKg = Kilos(o, c + ".recolte_30j_kg"),
                };
                if (!TENUES.Contains(t.Tenue)) throw ServiceLocal.Refus(c + ".tenue", string.Join(", ", TENUES), t.Tenue);
                lu.Terres.Add(t);
            }
            foreach (var (o, c) in Objets(r, "vassaux"))
                lu.Vassaux.Add(new VassalDuRegistre
                {
                    Maison = Texte(o, c + ".maison"), Nom = Texte(o, c + ".nom"), Lieu = Texte(o, c + ".lieu"), CellId = ServiceLocal.Entier(o, c + ".cell_id", 0), Rang = ServiceLocal.Entier(o, c + ".rang", 0), Lieux = ServiceLocal.Entier(o, c + ".lieux", 0),
                    Habitants = ServiceLocal.Entier(o, c + ".habitants", 0), GrenierKg = KilosOuNul(o, c + ".grenier_kg"),
                });
            foreach (var (o, c) in Objets(r, "chantiers"))
                lu.Chantiers.Add(new ChantierDuRegistre
                {
                    Cle = Texte(o, c + ".cle"), Ouvrage = Texte(o, c + ".ouvrage"), Nom = Texte(o, c + ".nom"), Lieu = Texte(o, c + ".lieu"), CellId = ServiceLocal.Entier(o, c + ".cell_id", 0), Lot = Nul(o, c + ".lot") ? (long?)null : ServiceLocal.Entier(o, c + ".lot", 0),
                    Part = Part(o, c + ".part"), Jours = ServiceLocal.Entier(o, c + ".jours", 0), Arret = TexteOuNul(o, c + ".arret"),
                });
            return lu;
        }
        static double? KilosOuNul(Dictionary<string, object> o, string chemin) => Nul(o, chemin) ? (double?)null : Kilos(o, chemin);
    }
}
