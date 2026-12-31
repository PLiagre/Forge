using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Globalization;
using System.Net.Http;

namespace Forge.Pont {
    // Un lieu du paysage : son rang, sa place, son vrai nom (nul si le monde ne le nomme pas), ce qu'il est, s'il a un château, combien de
    // maisons on en dessine, les parts de sa terre en millièmes, dans l'ordre de `PaysageLu.COUVERTS`, et ce qui y arrive ce jour.
    public sealed class LieuDuPaysage {
        public int Rang { get; internal set; }
        public PointCarte Place { get; internal set; }
        public string Nom { get; internal set; }
        public string Sorte { get; internal set; }
        public bool Chateau { get; internal set; }
        public int Maisons { get; internal set; }
        public IReadOnlyList<int> Couvert { get; internal set; }
        public IReadOnlyList<string> Etats { get; internal set; }
    }
    // Le climat d'une cellule, son culte (nul là où le monde n'en connaît pas), les bâtiments achevés de sa province, et ses lieux par rang : 0, 1, … sans trou.
    public sealed class CelluleDuPaysage {
        public long CellId { get; internal set; }
        public double PluieMm { get; internal set; }
        public double TemperatureMoyenneC { get; internal set; }
        public string Culte { get; internal set; }
        public IReadOnlyList<string> Batis { get; internal set; }
        // La température ordinaire de chacun des `PaysageLu.Jours` de l'année.
        public IReadOnlyList<double> TemperaturesC { get; internal set; }
        public IReadOnlyList<LieuDuPaysage> Lieux { get; internal set; }
    }
    public sealed class PaysageLu {
        public const string CHAMPS = "champs", PRES = "pres", BOIS = "bois", LANDES = "landes", MARAIS = "marais", ROCHE = "roche";
        // Les parts de la terre d'un lieu, dans l'ordre servi ; elles font mille.
        public static readonly IReadOnlyList<string> COUVERTS = Array.AsReadOnly(new[] { CHAMPS, PRES, BOIS, LANDES, MARAIS, ROCHE });
        public const string VILLAGE = "village", BOURG = "bourg", VILLE = "ville";
        public static readonly IReadOnlyList<string> SORTES = Array.AsReadOnly(new[] { VILLAGE, BOURG, VILLE });
        public const string SIEGE = "siege", CHANTIER = "chantier", INCENDIE = "incendie";
        public static readonly IReadOnlyList<string> ETATS = Array.AsReadOnly(new[] { SIEGE, CHANTIER, INCENDIE });
        public const string CATHOLIQUE = "catholique", ORTHODOXE = "orthodoxe", MUSULMANE = "musulmane";
        public static readonly IReadOnlyList<string> CULTES = Array.AsReadOnly(new[] { CATHOLIQUE, ORTHODOXE, MUSULMANE });
        public const int MILLIEMES = 1000;
        public long Tick { get; internal set; }
        public DateDuMonde Date { get; internal set; }
        // Les jours de l'année des températures servies, croissants.
        public IReadOnlyList<int> Jours { get; internal set; }
        public IReadOnlyList<CelluleDuPaysage> Cellules { get; internal set; }
        private Dictionary<long, CelluleDuPaysage> parCellule;
        // Nulle si le service ne sert pas cette cellule.
        public CelluleDuPaysage De(long cellId) {
            if (parCellule == null) { var table = new Dictionary<long, CelluleDuPaysage>(); foreach (CelluleDuPaysage c in Cellules) table[c.CellId] = c; parCellule = table; }
            return parCellule.TryGetValue(cellId, out CelluleDuPaysage cellule) ? cellule : null;
        }
    }

    // GET /paysage : ce qui couvre la terre de chaque lieu et ce qui y est bâti. Une clé fautive refuse toute la réponse en la nommant ;
    // rien n'est deviné, et une part absente ne devient jamais un zéro.
    public sealed class ClientPaysage : IDisposable {
        public static readonly TimeSpan DelaiMinimal = TimeSpan.FromSeconds(10);
        private readonly ServiceLocal service;
        public ClientPaysage(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "paysage : "); }
        public void Dispose() => service.Dispose();
        public Lecture<PaysageLu> Lire() => service.Demander(HttpMethod.Get, "/paysage", Paysage);
        public static Lecture<PaysageLu> Relire(string json) => Champs.Relire(json, "paysage : ", Paysage);

        private static PaysageLu Paysage(Dictionary<string, object> r) {
            List<object> couverts = Tableau(r, "couverts"); bool pareil = couverts.Count == PaysageLu.COUVERTS.Count;
            for (int k = 0; pareil && k < couverts.Count; k++) pareil = couverts[k] is string mot && mot == PaysageLu.COUVERTS[k];
            if (!pareil) throw new ServiceLocal.Refusee("clé couverts : " + string.Join(", ", PaysageLu.COUVERTS) + " attendus, dans cet ordre");
            List<object> bruts = Tableau(r, "jours_des_temperatures"); var jours = new int[bruts.Count];
            for (int k = 0; k < jours.Length; k++) { double jour = ServiceLocal.Nombre(bruts[k], "jours_des_temperatures[" + k + "]"); jours[k] = (int)jour; if (jour != jours[k] || jour < 1 || k > 0 && jours[k] <= jours[k - 1]) throw ServiceLocal.Refus("jours_des_temperatures[" + k + "]", "un jour de l'année, après le précédent", jour); }
            if (jours.Length == 0) throw new ServiceLocal.Refusee("clé jours_des_temperatures : au moins un jour attendu");
            var cellules = new List<CelluleDuPaysage>(); var vues = new HashSet<long>(); int i = 0;
            foreach (object brut in Tableau(r, "cells")) {
                string c = "cells[" + (i++).ToString(CultureInfo.InvariantCulture) + "]"; var o = brut as Dictionary<string, object> ?? throw ServiceLocal.Refus(c, "un objet", brut);
                long id = ServiceLocal.Entier(o, c + ".cell_id", 0); if (!vues.Add(id)) throw new ServiceLocal.Refusee("clé " + c + ".cell_id : " + id + " déjà lu");
                List<object> degres = Tableau(o, c + ".temperatures_c"); if (degres.Count != jours.Length) throw new ServiceLocal.Refusee("clé " + c + ".temperatures_c : une température par jour servi attendue, " + jours.Length + ", reçu " + degres.Count);
                var temperatures = new double[degres.Count]; for (int k = 0; k < temperatures.Length; k++) temperatures[k] = ServiceLocal.Nombre(degres[k], c + ".temperatures_c[" + k + "]");
                List<object> places = Tableau(o, c + ".lieux"); if (places.Count == 0) throw new ServiceLocal.Refusee("clé " + c + ".lieux : au moins un lieu attendu");
                var lieux = new LieuDuPaysage[places.Count]; for (int k = 0; k < lieux.Length; k++) lieux[k] = Lieu(places[k], c + ".lieux[" + k.ToString(CultureInfo.InvariantCulture) + "]", k);
                object culte = ServiceLocal.Valeur(o, c + ".culte"); List<object> natures = Tableau(o, c + ".batis"); var batis = new string[natures.Count];
                for (int k = 0; k < batis.Length; k++) batis[k] = natures[k] is string nature && nature.Length > 0 && Array.IndexOf(batis, nature) < 0 ? nature : throw ServiceLocal.Refus(c + ".batis[" + k + "]", "un bâtiment, une seule fois", natures[k]);
                cellules.Add(new CelluleDuPaysage { CellId = id, Culte = culte == null ? null : Parmi(culte, c + ".culte", PaysageLu.CULTES), Batis = batis, PluieMm = ServiceLocal.Nombre(ServiceLocal.Valeur(o, c + ".pluie_mm_par_an"), c + ".pluie_mm_par_an"), TemperatureMoyenneC = ServiceLocal.Nombre(ServiceLocal.Valeur(o, c + ".temperature_moyenne_c"), c + ".temperature_moyenne_c"), TemperaturesC = temperatures, Lieux = lieux });
            }
            long annonce = ServiceLocal.Entier(r, "cell_count", 0); if (annonce != cellules.Count) throw new ServiceLocal.Refusee("clé cell_count : " + cellules.Count + " cellules lues, " + annonce + " annoncées");
            return new PaysageLu { Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r), Jours = jours, Cellules = new ReadOnlyCollection<CelluleDuPaysage>(cellules) };
        }
        private static LieuDuPaysage Lieu(object brut, string c, int position) {
            var o = brut as Dictionary<string, object> ?? throw ServiceLocal.Refus(c, "un objet", brut);
            long rang = ServiceLocal.Entier(o, c + ".rang", 0); if (rang != position) throw new ServiceLocal.Refusee("clé " + c + ".rang : rang " + position + " attendu, reçu " + rang);
            List<object> parts = Tableau(o, c + ".couvert"); if (parts.Count != PaysageLu.COUVERTS.Count) throw new ServiceLocal.Refusee("clé " + c + ".couvert : " + PaysageLu.COUVERTS.Count + " parts attendues, reçu " + parts.Count);
            var couvert = new int[parts.Count]; int somme = 0;
            for (int k = 0; k < couvert.Length; k++) { double part = ServiceLocal.Nombre(parts[k], c + ".couvert[" + k + "]"); if (part < 0 || part != Math.Floor(part) || part > PaysageLu.MILLIEMES) throw ServiceLocal.Refus(c + ".couvert[" + k + "]", "des millièmes entiers", part); somme += couvert[k] = (int)part; }
            if (somme != PaysageLu.MILLIEMES) throw new ServiceLocal.Refusee("clé " + c + ".couvert : des parts qui font " + PaysageLu.MILLIEMES + " attendues, reçu " + somme);
            List<object> faits = Tableau(o, c + ".etats"); var etats = new string[faits.Count];
            for (int k = 0; k < etats.Length; k++) etats[k] = Parmi(faits[k], c + ".etats[" + k + "]", PaysageLu.ETATS);
            object nom = ServiceLocal.Valeur(o, c + ".nom"); if (nom != null && !(nom is string texte && !string.IsNullOrWhiteSpace(texte))) throw ServiceLocal.Refus(c + ".nom", "un texte non vide ou null", nom);
            object chateau = ServiceLocal.Valeur(o, c + ".chateau"); if (!(chateau is bool)) throw ServiceLocal.Refus(c + ".chateau", "vrai ou faux", chateau);
            return new LieuDuPaysage {
                Rang = position, Nom = (string)nom, Sorte = Parmi(ServiceLocal.Valeur(o, c + ".sorte"), c + ".sorte", PaysageLu.SORTES), Chateau = (bool)chateau, Maisons = (int)ServiceLocal.Entier(o, c + ".maisons", 0), Couvert = couvert, Etats = etats,
                Place = new PointCarte(ServiceLocal.Nombre(ServiceLocal.Valeur(o, c + ".x_m"), c + ".x_m"), ServiceLocal.Nombre(ServiceLocal.Valeur(o, c + ".y_m"), c + ".y_m")),
            };
        }
        private static List<object> Tableau(Dictionary<string, object> o, string chemin) { object brut = ServiceLocal.Valeur(o, chemin); return brut as List<object> ?? throw ServiceLocal.Refus(chemin, "un tableau", brut); }
        private static string Parmi(object brut, string chemin, IReadOnlyList<string> mots) {
            if (brut is string mot) foreach (string attendu in mots) if (mot == attendu) return attendu;
            throw ServiceLocal.Refus(chemin, "un mot parmi " + string.Join(", ", mots), brut);
        }
    }
}
