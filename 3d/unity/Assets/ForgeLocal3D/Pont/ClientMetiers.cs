using System;
using System.Collections.Generic;
using System.Globalization;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Une ville au travail, au soir de son dernier jour, servie par `sim/metiers.py` : qui y exerce quoi, où, ce que chaque atelier a
    // fait, ce qui attend à la halle et ce que les habitants mangent.
    public sealed class MetiersLus
    {
        public long CellId, Habitants, Foyers, Tick; public string Nom; public DateDuMonde Date;
        public List<MetierLu> Metiers = new List<MetierLu>(); public List<AtelierLu> Ateliers = new List<AtelierLu>(); public List<BoutiqueLue> Boutiques = new List<BoutiqueLue>(); public List<LogisLu> Logis = new List<LogisLu>();
        public List<BienLu> Biens = new List<BienLu>(); public List<MatiereLue> Matieres = new List<MatiereLue>();
        public Dictionary<string, Dictionary<string, double>> Flux = new Dictionary<string, Dictionary<string, double>>(); // poste → bien → kilos des trente derniers jours
        public VivresLus Vivres;
    }

    // Un métier de la ville. `Arret` : ce qui a fermé des ateliers hier ; nul s'ils ont tous ouvert. `Produit` : nul pour les marchands.
    public sealed class MetierLu { public string Metier, Nom, Usage, Atelier, Arret, ArretMatiere, Produit; public long Ateliers, Foyers, Personnes, Bras, Ouverts; }

    // Un atelier, à son lot ou dans un commun du site : `Lot` vaut -1 et `Commun` dit son nom, ou l'inverse. `Foyers` : ceux qui y
    // travaillent, dont `Renfort` que la ville lui prête : des paysans, qui logent ailleurs et gardent leur métier.
    public sealed class AtelierLu { public string Usage, Metier, Commun, Arret; public int Lot; public long Foyers, Bras, Renfort; public bool Ouvert; public double FaitKg, PleinKg; }
    public sealed class BoutiqueLue { public int Lot; public long Foyers; public bool Ouverte; }
    public sealed class LogisLu { public int Lot, Niveau; public long Foyers, Malades; public string Usage; } // `Malades` : des personnes, au lit avec la fièvre

    // Un bien de la halle. `Couverture` : la part des habitants du bourg qui en est pourvue ; -1 si ce bien ne se partage pas.
    public sealed class BienLu { public string Bien, Nom, Dit; public double StockKg, GardeKg, BesoinKgParJour, Couverture; public List<(string grandeur, double valeur)> Effets = new List<(string, double)>(); }
    public sealed class MatiereLue { public string Matiere, Nom, Dit; public double StockKg, TireKg; }

    // Ce que mange un habitant du bourg : sa ration d'un jour ; les jours que sa réserve en couvre, dette comprise ; les jours passés sans
    // sa part ; ce qu'on lui doit, en jours de ration. `Habite` est faux d'un bourg vide, qui n'a ni réserve ni dette.
    public sealed class VivresLus { public double RationKg, ReserveJours, DetteJours; public long FaimJours; public bool Habite; }

    // Lit GET /cite/metiers. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientMetiers : IDisposable
    {
        readonly ServiceLocal service;
        public ClientMetiers(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "métiers : "); }
        public void Dispose() => service.Dispose();

        public Lecture<MetiersLus> Lire(long cellule) => service.Demander(HttpMethod.Get, "/cite/metiers?cell=" + cellule.ToString(CultureInfo.InvariantCulture), Metiers);

        // Le même contrat, d'un texte déjà lu.
        public static Lecture<MetiersLus> Relire(string json) => Champs.Relire(json, "métiers : ", Metiers);

        static MetiersLus Metiers(Dictionary<string, object> r)
        {
            var m = new MetiersLus { CellId = ServiceLocal.Entier(r, "cell_id", 0), Nom = Texte(r, "nom"), Habitants = ServiceLocal.Entier(r, "habitants", 0), Foyers = ServiceLocal.Entier(r, "foyers", 0), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r) };
            foreach (var (o, p) in Objets(r, "metiers"))
                m.Metiers.Add(new MetierLu
                {
                    Metier = Texte(o, p + ".metier"), Nom = Texte(o, p + ".nom"), Usage = Texte(o, p + ".usage"), Atelier = Texte(o, p + ".atelier"), Arret = TexteOuNul(o, p + ".arret"), ArretMatiere = TexteOuNul(o, p + ".arret_matiere"), Produit = TexteOuNul(o, p + ".produit"),
                    Ateliers = ServiceLocal.Entier(o, p + ".ateliers", 0), Foyers = ServiceLocal.Entier(o, p + ".foyers", 0), Personnes = ServiceLocal.Entier(o, p + ".personnes", 0), Bras = ServiceLocal.Entier(o, p + ".bras", 0), Ouverts = ServiceLocal.Entier(o, p + ".ouverts", 0),
                });
            foreach (var (o, p) in Objets(r, "ateliers"))
            {
                var a = new AtelierLu { Usage = Texte(o, p + ".usage"), Metier = Texte(o, p + ".metier"), Lot = LotOuRien(o, p + ".lot"), Commun = TexteOuNul(o, p + ".commun"), Foyers = ServiceLocal.Entier(o, p + ".foyers", 0), Bras = ServiceLocal.Entier(o, p + ".bras", 0), Renfort = ServiceLocal.Entier(o, p + ".renfort", 0), Ouvert = Vrai(o, p + ".ouvert"), FaitKg = Kilos(o, p + ".fait_kg"), PleinKg = Kilos(o, p + ".plein_kg"), Arret = TexteOuNul(o, p + ".arret") };
                if (a.Lot < 0 == (a.Commun == null)) throw new ServiceLocal.Refusee("clé " + p + " : un lot ou un commun attendu, l'un des deux"); if (a.Renfort > a.Foyers) throw ServiceLocal.Refus(p + ".renfort", "au plus ses " + a.Foyers.ToString(CultureInfo.InvariantCulture) + " foyers", (double)a.Renfort); m.Ateliers.Add(a);
            }
            foreach (var (o, p) in Objets(r, "boutiques")) m.Boutiques.Add(new BoutiqueLue { Lot = (int)ServiceLocal.Entier(o, p + ".lot", 0), Foyers = ServiceLocal.Entier(o, p + ".foyers", 0), Ouverte = Vrai(o, p + ".ouverte") });
            foreach (var (o, p) in Objets(r, "logis")) m.Logis.Add(new LogisLu { Lot = (int)ServiceLocal.Entier(o, p + ".lot", 0), Foyers = ServiceLocal.Entier(o, p + ".foyers", 0), Malades = ServiceLocal.Entier(o, p + ".malades", 0), Usage = Texte(o, p + ".usage"), Niveau = (int)ServiceLocal.Entier(o, p + ".niveau", 1) });
            foreach (var (o, p) in Objets(r, "biens"))
            {
                var b = new BienLu { Bien = Texte(o, p + ".bien"), Nom = Texte(o, p + ".nom"), Dit = Texte(o, p + ".dit"), StockKg = Kilos(o, p + ".stock_kg"), GardeKg = Kilos(o, p + ".garde_kg"), BesoinKgParJour = Kilos(o, p + ".besoin_kg_par_jour"), Couverture = Nul(o, p + ".couverture") ? -1 : Part(o, p + ".couverture") };
                foreach (var (e, q) in Objets(o, p + ".effets")) b.Effets.Add((Texte(e, q + ".grandeur"), Nombre(e, q + ".valeur"))); m.Biens.Add(b);
            }
            foreach (var (o, p) in Objets(r, "matieres")) m.Matieres.Add(new MatiereLue { Matiere = Texte(o, p + ".matiere"), Nom = Texte(o, p + ".nom"), Dit = Texte(o, p + ".dit"), StockKg = Kilos(o, p + ".stock_kg"), TireKg = Kilos(o, p + ".tire_kg") });
            foreach (var poste in Objet(r, "flux_30j")) { var biens = m.Flux[poste.Key] = new Dictionary<string, double>(); var o = poste.Value as Dictionary<string, object> ?? throw ServiceLocal.Refus("flux_30j." + poste.Key, "un objet", poste.Value); foreach (var bien in o) biens[bien.Key] = Kilos(o, "flux_30j." + poste.Key + "." + bien.Key); }
            var v = Objet(r, "vivres"); bool habite = !Nul(v, "vivres.reserve_jours");
            m.Vivres = new VivresLus { Habite = habite, RationKg = Kilos(v, "vivres.ration_kg"), FaimJours = ServiceLocal.Entier(v, "vivres.faim_jours", 0), ReserveJours = habite ? Nombre(v, "vivres.reserve_jours") : 0, DetteJours = habite ? Kilos(v, "vivres.dette_jours") : 0 };
            return m;
        }
    }
}
