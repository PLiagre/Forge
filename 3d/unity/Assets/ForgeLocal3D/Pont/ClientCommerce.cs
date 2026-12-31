using System;
using System.Collections.Generic;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Ce qui traverse une terre en un mois : ses marchandises, en florins, et ses routes ; le péage de celui qui la tient, le prix de son grain, et où se tient sa foire.
    public sealed class TerreDuCommerce
    {
        public long CellId, Routes; public double Florins, PartDuPeage; public string Peage;
        // Les florins que vaut une tonne de grain sur son marché ; nuls où il n'y a pas de marché.
        public double? PrixDuGrain; public PointCarte? Foire;
    }
    // Un tronçon de route entre deux terres voisines, ou deux ports : ce qui y passe en un mois, les deux sens ensemble, et par où. `ChezVous` : il porte une marchandise
    // qui laisse un péage à la maison qui lit.
    public sealed class TronconDuCommerce { public long De, A, Routes; public bool Mer, ChezVous; public double Florins; public List<PointCarte> Points = new List<PointCarte>(); }

    public sealed class CommerceLu
    {
        public long Tick; public DateDuMonde Date; public string Maison;
        public List<TerreDuCommerce> Terres = new List<TerreDuCommerce>(); public List<TronconDuCommerce> Troncons = new List<TronconDuCommerce>();
        readonly Dictionary<long, TerreDuCommerce> parTerre = new Dictionary<long, TerreDuCommerce>();
        internal void Ajouter(TerreDuCommerce t, string chemin) { if (!parTerre.TryAdd(t.CellId, t)) throw ServiceLocal.Refus(chemin, "une terre servie une seule fois", t.CellId); Terres.Add(t); }
        // Nulle si le monde ne la sert pas.
        public TerreDuCommerce Terre(long cellId) => parTerre.TryGetValue(cellId, out var t) ? t : null;
    }

    // Lit GET /commerce : la carte des marchands. `maison` : celle dont les péages se marquent ; nulle, aucune. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientCommerce : IDisposable
    {
        const string COMMERCE = "commerce : ";
        readonly ServiceLocal service;
        public ClientCommerce(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, COMMERCE); }
        public void Dispose() => service.Dispose();
        public Lecture<CommerceLu> Lire(string maison) => service.Demander(HttpMethod.Get, "/commerce" + (maison == null ? "" : "?maison=" + Uri.EscapeDataString(maison)), r => Commerce(r, maison));
        public static Lecture<CommerceLu> Relire(string json, string maison) => Champs.Relire(json, COMMERCE, r => Commerce(r, maison));

        static CommerceLu Commerce(Dictionary<string, object> r, string maison)
        {
            var lu = new CommerceLu { Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r), Maison = TexteOuNul(r, "maison") };
            if (lu.Maison != maison) throw ServiceLocal.Refus("maison", "la maison demandée", lu.Maison);
            foreach (var (o, c) in Objets(r, "terres"))
            {
                var peage = Objet(o, c + ".peage");
                lu.Ajouter(new TerreDuCommerce
                {
                    CellId = ServiceLocal.Entier(o, c + ".cell_id", 0), Florins = Positif(o, c + ".florins"), Routes = ServiceLocal.Entier(o, c + ".routes", 0), Peage = Texte(peage, c + ".peage.nom"), PartDuPeage = Part(peage, c + ".peage.part"),
                    PrixDuGrain = Nul(o, c + ".prix_du_grain") ? (double?)null : Positif(o, c + ".prix_du_grain"), Foire = Nul(o, c + ".foire") ? (PointCarte?)null : Point(Objet(o, c + ".foire"), c + ".foire"),
                }, c + ".cell_id");
            }
            if (lu.Terres.Count == 0) throw ServiceLocal.Refus("terres", "un tableau non vide", null);
            foreach (var (o, c) in Objets(r, "troncons"))
            {
                var t = new TronconDuCommerce { De = ServiceLocal.Entier(o, c + ".de", 0), A = ServiceLocal.Entier(o, c + ".a", 0), Mer = Vrai(o, c + ".mer"), ChezVous = Vrai(o, c + ".chez_vous"), Florins = Positif(o, c + ".florins"), Routes = ServiceLocal.Entier(o, c + ".routes", 1) };
                foreach (var (p, cp) in Objets(o, c + ".points")) t.Points.Add(Point(p, cp)); if (t.Points.Count < 2) throw ServiceLocal.Refus(c + ".points", "deux points au moins", t.Points.Count);
                lu.Troncons.Add(t);
            }
            return lu;
        }
        static double Positif(Dictionary<string, object> o, string chemin) { double v = Nombre(o, chemin); return v >= 0 ? v : throw ServiceLocal.Refus(chemin, "un nombre ≥ 0", v); }
        static PointCarte Point(Dictionary<string, object> o, string chemin) => new PointCarte(Nombre(o, chemin + ".x_m"), Nombre(o, chemin + ".y_m"));
    }
}
