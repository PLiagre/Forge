using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using UnityEngine;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Le livre d'une ville, tenu par `sim/livre.py` : qui y travaille à quoi, ce que sa halle a reçu et donné, ce qui manque et
    // pourquoi, son grain, ce que son maître lui demande et ce qu'elle a fait seule. `Jours` : ceux que couvrent ses comptes, trente au plus.
    public sealed class LivreLu
    {
        public long CellId, Habitants, Foyers, Tick, Jours; public string Nom; public DateDuMonde Date;
        public List<BrasDuLivre> Bras = new List<BrasDuLivre>(); public List<BienDuLivre> Biens = new List<BienDuLivre>(); public List<MatiereDuLivre> Matieres = new List<MatiereDuLivre>();
        public PanierDuLivre Panier; public GrenierDuLivre Grenier; public double PainParKg; // les kilos de grain dans un kilo de pain
        public DAbordLu DAbord; public ReserveLue Reserve; public SyndicsLus Syndics; public List<GesteDuLivre> Gestes = new List<GesteDuLivre>(); public PlanDuLivre Plan;
    }

    // Ce que montre une ligne du livre : un lot par son rang, un commun, une porte ou le château par son nom, ou un simple point du site.
    public sealed class LieuDuLivre { public int Lot; public string Nom; public Vector2 Ou; }
    public abstract class LigneDuLivre { public List<LieuDuLivre> Lieux; }

    // Un métier du bourg ; à la fin, ceux que paient les chantiers et ceux des champs, qui n'ont ni usage ni atelier. `Renfort` : les foyers
    // de paysans que la ville leur prête, en plus des leurs.
    public sealed class BrasDuLivre : LigneDuLivre { public string Metier, Nom, Usage, Atelier, Arret, ArretMatiere; public long Personnes, Foyers, Bras, Ateliers, Ouverts, Renfort; }

    // Ce qui est entré ou sorti d'un stock. À la halle, le poste dit le sens ; au grenier, le signe des kilos.
    public sealed class MouvementDuLivre : LigneDuLivre { public string Poste; public double Kg; }

    // Un bien ou une matière à la halle. `Couverture` : la part des habitants du bourg qui en est pourvue ; -1 si ce bien ne se partage pas.
    public sealed class BienDuLivre : LigneDuLivre { public string Bien, Nom, Dit; public double Couverture, StockKg, EntreKg, SortKg, BesoinKgParJour; public List<MouvementDuLivre> Postes; public CauseDuLivre Cause; }
    // Le maillon qui retient un bien : l'atelier, ce qui l'arrête, la matière qu'il attend, et les foyers qu'il faudrait y loger encore.
    public sealed class CauseDuLivre : LigneDuLivre { public string Usage, Arret, Matiere; public long FoyersDePlus; }
    // `DonneKgParJour` vaut -1 d'une matière que rien ne compte au jour : elle suffit tant qu'il y en a.
    public sealed class MatiereDuLivre : LigneDuLivre { public string Matiere, Nom, Dit; public double StockKg, EntreKg, SortKg, DonneKgParJour; public bool Epuisee, Manque; public List<string> Pour; public List<MouvementDuLivre> Postes; }

    // Le grain des habitants. `Habite` est faux d'un bourg vide, qui n'a ni réserve ni dette. Celui du maître : `ReserveKg`, ce que les
    // chantiers n'y prennent pas.
    public sealed class PanierDuLivre : LigneDuLivre { public double StockKg, RationKg, ReserveJours, DetteJours; public long FaimJours; public bool Habite; public List<MouvementDuLivre> Postes; }
    public sealed class GrenierDuLivre : LigneDuLivre { public double StockKg, ReserveKg; public string Maison; public List<MouvementDuLivre> Postes; }

    // Ce que le plan de la ville lui vaut : ses eaux de la plus sale à la plus claire, ses fièvres et ses feux récents, combien de maisons et de
    // foyers sont sous chaque mot, et ce qu'elle peut attendre en `Ans` années. `Pire` : le rang du pire mot qu'une de ses maisons porte.
    public sealed class PlanDuLivre { public long Ans; public AttenduLu Attendu; public List<PointDEau> Eaux = new List<PointDEau>(); public List<FievreLue> Fievres = new List<FievreLue>(); public List<IncendieLu> Incendies = new List<IncendieLu>(); public List<VueDuLivre> Vues = new List<VueDuLivre>(); }
    public sealed class VueDuLivre : LigneDuLivre { public string Vue, Nom, Dit; public int Pire; public List<(string mot, long maisons, long foyers)> Mots; }

    // Les trois consignes. `Demain` : celle qui est déposée et vaudra au jour suivant, nulle ou -1 s'il n'y en a pas ; `Voulu` : la dernière dite.
    public sealed class DAbordLu { public string Nom, Dit, Valeur, Demain; public List<(string valeur, string nom)> Choix = new List<(string, string)>(); public string Voulu => Demain ?? Valeur; }
    public sealed class ReserveLue { public string Nom, Dit; public long Valeur, Demain; public double Kg; public List<long> Choix = new List<long>(); public long Voulu => Demain < 0 ? Valeur : Demain; }
    public sealed class SyndicsLus { public List<string> Valeur, Demain; public List<(string valeur, string nom, string dit)> Choix = new List<(string, string, string)>(); public List<string> Voulu => Demain ?? Valeur; }

    // Un geste que la ville a fait sans le joueur : ses syndics, ou la maison qui la tient. `Refus` : ce que le monde a répondu, nul s'il
    // l'a accepté. `Kg` vaut -1 sans grain. Une consigne se lit dans `DAbord`, `Reserve` ou `Confies`, selon celle qu'elle dit.
    public sealed class GesteDuLivre : LigneDuLivre { public long Tick, IlYAJours; public string Geste, Regle, Ouvrage, Usage, Consigne, Refus, DAbord; public bool Syndics; public int Lot; public double Kg; public long Reserve; public List<string> Confies; }

    // Lit GET /cite/livre, et écrit les consignes. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientLivre : IDisposable
    {
        public const string D_ABORD = "d_abord", RESERVE = "reserve", SYNDICS = "syndics";
        readonly ServiceLocal service;
        public ClientLivre(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "livre : "); }
        public void Dispose() => service.Dispose();

        public Lecture<LivreLu> Lire(long cellule) => service.Demander(HttpMethod.Get, "/cite/livre?cell=" + cellule.ToString(CultureInfo.InvariantCulture), Livre);
        public static Lecture<LivreLu> Relire(string json) => Champs.Relire(json, "livre : ", Livre);

        // Les consignes, telles que `sim/intentions.py` les attend. Un usage vide : aucun métier d'abord.
        static string Consigne(string maison, long cellule, string consigne, string valeur) => ClientCite.Geste("donner_une_consigne", maison, cellule) + ",\"consigne\":" + ClientCite.Citer(consigne) + ",\"valeur\":" + valeur + "}";
        public static string ServirDAbord(string maison, long cellule, string usage) => Consigne(maison, cellule, D_ABORD, ClientCite.Citer(usage));
        public static string Garder(string maison, long cellule, long jours) => Consigne(maison, cellule, RESERVE, jours.ToString(CultureInfo.InvariantCulture));
        public static string Confier(string maison, long cellule, IEnumerable<string> syndics) => Consigne(maison, cellule, SYNDICS, "[" + string.Join(",", syndics.Select(ClientCite.Citer)) + "]");

        static LivreLu Livre(Dictionary<string, object> r)
        {
            var l = new LivreLu { CellId = Compte(r, "cell_id"), Nom = Texte(r, "nom"), Habitants = Compte(r, "habitants"), Foyers = Compte(r, "foyers"), Tick = Compte(r, "tick"), Jours = Compte(r, "jours"), Date = ServiceLocal.Date(r) };
            foreach (var (o, p) in Objets(r, "bras"))
                l.Bras.Add(new BrasDuLivre
                {
                    Metier = Texte(o, p + ".metier"), Nom = Texte(o, p + ".nom"), Usage = TexteOuNul(o, p + ".usage"), Atelier = TexteOuNul(o, p + ".atelier"), Arret = TexteOuNul(o, p + ".arret"), ArretMatiere = TexteOuNul(o, p + ".arret_matiere"),
                    Personnes = Compte(o, p + ".personnes"), Foyers = Compte(o, p + ".foyers"), Bras = Compte(o, p + ".bras"), Ateliers = Compte(o, p + ".ateliers"), Ouverts = Compte(o, p + ".ouverts"), Renfort = Compte(o, p + ".renfort"), Lieux = Lieux(o, p),
                });
            foreach (var (o, p) in Objets(r, "biens"))
            {
                var b = new BienDuLivre { Bien = Texte(o, p + ".bien"), Nom = Texte(o, p + ".nom"), Dit = Texte(o, p + ".dit"), Couverture = Nul(o, p + ".couverture") ? -1 : Part(o, p + ".couverture"), BesoinKgParJour = Kilos(o, p + ".besoin_kg_par_jour"), Lieux = Lieux(o, p) };
                (b.StockKg, b.EntreKg, b.SortKg, b.Postes) = ALaHalle(o, p);
                if (!Nul(o, p + ".cause")) { string q = p + ".cause"; var c = Objet(o, q); b.Cause = new CauseDuLivre { Usage = Texte(c, q + ".usage"), Arret = Texte(c, q + ".arret"), Matiere = TexteOuNul(c, q + ".matiere"), FoyersDePlus = Compte(c, q + ".foyers_de_plus"), Lieux = Lieux(c, q) }; }
                l.Biens.Add(b);
            }
            foreach (var (o, p) in Objets(r, "matieres"))
            {
                var m = new MatiereDuLivre { Matiere = Texte(o, p + ".matiere"), Nom = Texte(o, p + ".nom"), Dit = Texte(o, p + ".dit"), DonneKgParJour = Nul(o, p + ".donne_kg_par_jour") ? -1 : Kilos(o, p + ".donne_kg_par_jour"), Epuisee = Vrai(o, p + ".epuisee"), Manque = Vrai(o, p + ".manque"), Pour = Textes(o, p + ".pour"), Lieux = Lieux(o, p) };
                (m.StockKg, m.EntreKg, m.SortKg, m.Postes) = ALaHalle(o, p); l.Matieres.Add(m);
            }
            var grain = Objet(r, "grain"); l.PainParKg = Kilos(grain, "grain.pain_par_kg"); var pa = Objet(grain, "grain.panier"); var gr = Objet(grain, "grain.grenier"); bool habite = !Nul(pa, "grain.panier.reserve_jours");
            l.Panier = new PanierDuLivre { StockKg = Kilos(pa, "grain.panier.stock_kg"), RationKg = Kilos(pa, "grain.panier.ration_kg"), FaimJours = Compte(pa, "grain.panier.faim_jours"), Habite = habite, ReserveJours = habite ? Nombre(pa, "grain.panier.reserve_jours") : 0, DetteJours = habite ? Kilos(pa, "grain.panier.dette_jours") : 0, Postes = Mouvements(pa, "grain.panier", true), Lieux = Lieux(pa, "grain.panier") };
            l.Grenier = new GrenierDuLivre { StockKg = Kilos(gr, "grain.grenier.stock_kg"), ReserveKg = Kilos(gr, "grain.grenier.reserve_kg"), Maison = TexteOuNul(gr, "grain.grenier.maison"), Postes = Mouvements(gr, "grain.grenier", true), Lieux = Lieux(gr, "grain.grenier") };
            Consignes(Objet(r, "consignes"), l); foreach (var (o, p) in Objets(r, "gestes")) l.Gestes.Add(Geste(o, p)); l.Plan = Plan(Objet(r, "plan"), "plan"); return l;
        }

        static PlanDuLivre Plan(Dictionary<string, object> r, string racine)
        {
            var l = new PlanDuLivre { Ans = ServiceLocal.Entier(r, racine + ".ans", 1), Attendu = ClientQuartiers.Attendu(Objet(r, racine + ".attendu"), racine + ".attendu") };
            foreach (var (o, p) in Objets(r, racine + ".eaux")) { var e = ClientQuartiers.Point(o, p); e.Lieux = Lieux(o, p); foreach (var (s, q, rejet) in ClientQuartiers.Rejets(o, p, e)) { rejet.Maisons = Compte(s, q + ".maisons"); rejet.Lieux = Lieux(s, q); } l.Eaux.Add(e); }
            foreach (var (o, p) in Objets(r, racine + ".fievres")) { var f = ClientQuartiers.Fievre(o, p); f.Lieux = Lieux(o, p); l.Fievres.Add(f); }
            foreach (var (o, p) in Objets(r, racine + ".incendies")) { var i = ClientQuartiers.Incendie(o, p); i.Lieux = Lieux(o, p); l.Incendies.Add(i); }
            foreach (var (o, p) in Objets(r, racine + ".vues")) l.Vues.Add(new VueDuLivre { Vue = Texte(o, p + ".vue"), Nom = Texte(o, p + ".nom"), Dit = Texte(o, p + ".dit"), Pire = ClientQuartiers.Classe(o, p + ".pire"), Mots = Objets(o, p + ".mots").Select(m => (Texte(m.objet, m.chemin + ".mot"), Compte(m.objet, m.chemin + ".maisons"), Compte(m.objet, m.chemin + ".foyers"))).ToList(), Lieux = Lieux(o, p) });
            return l;
        }

        static void Consignes(Dictionary<string, object> r, LivreLu l)
        {
            const string A = "consignes.d_abord", R = "consignes.reserve", S = "consignes.syndics"; var a = Objet(r, A); var g = Objet(r, R); var s = Objet(r, S);
            l.DAbord = new DAbordLu { Nom = Texte(a, A + ".nom"), Dit = Texte(a, A + ".dit"), Valeur = Mot(a, A + ".valeur"), Demain = Nul(a, A + ".demain") ? null : Mot(a, A + ".demain") };
            foreach (var (o, p) in Objets(a, A + ".choix")) l.DAbord.Choix.Add((Mot(o, p + ".valeur"), Texte(o, p + ".nom")));
            l.Reserve = new ReserveLue { Nom = Texte(g, R + ".nom"), Dit = Texte(g, R + ".dit"), Valeur = Compte(g, R + ".valeur"), Demain = Nul(g, R + ".demain") ? -1 : Compte(g, R + ".demain"), Kg = Kilos(g, R + ".kg") };
            foreach (var (o, p) in Objets(g, R + ".choix")) l.Reserve.Choix.Add(Compte(o, p + ".valeur"));
            l.Syndics = new SyndicsLus { Valeur = Textes(s, S + ".valeur"), Demain = Nul(s, S + ".demain") ? null : Textes(s, S + ".demain") };
            foreach (var (o, p) in Objets(s, S + ".choix")) l.Syndics.Choix.Add((Texte(o, p + ".valeur"), Texte(o, p + ".nom"), Texte(o, p + ".dit")));
        }

        static GesteDuLivre Geste(Dictionary<string, object> o, string p)
        {
            var g = new GesteDuLivre
            {
                Tick = Compte(o, p + ".tick"), IlYAJours = Compte(o, p + ".il_y_a_jours"), Geste = Texte(o, p + ".geste"), Syndics = Vrai(o, p + ".syndics"), Regle = TexteOuNul(o, p + ".regle"), Lot = LotOuRien(o, p + ".lot"), Ouvrage = TexteOuNul(o, p + ".ouvrage"), Usage = TexteOuNul(o, p + ".usage"),
                Consigne = TexteOuNul(o, p + ".consigne"), Kg = Nul(o, p + ".kg") ? -1 : Kilos(o, p + ".kg"), Refus = TexteOuNul(o, p + ".refus"), Reserve = -1, Lieux = Lieux(o, p),
            };
            if (g.Consigne == D_ABORD) g.DAbord = Mot(o, p + ".valeur"); else if (g.Consigne == RESERVE) g.Reserve = Compte(o, p + ".valeur"); else if (g.Consigne == SYNDICS) g.Confies = Textes(o, p + ".valeur"); return g;
        }

        static (double stock, double entre, double sort, List<MouvementDuLivre> postes) ALaHalle(Dictionary<string, object> o, string p) => (Kilos(o, p + ".stock_kg"), Kilos(o, p + ".entre_kg"), Kilos(o, p + ".sort_kg"), Mouvements(o, p, false));
        static List<MouvementDuLivre> Mouvements(Dictionary<string, object> o, string chemin, bool situes) => Objets(o, chemin + ".postes").Select(m => new MouvementDuLivre { Poste = Texte(m.objet, m.chemin + ".poste"), Kg = Nombre(m.objet, m.chemin + ".kg"), Lieux = situes ? Lieux(m.objet, m.chemin) : new List<LieuDuLivre>() }).ToList();
        static List<LieuDuLivre> Lieux(Dictionary<string, object> o, string chemin) => Objets(o, chemin + ".lieux").Select(l => new LieuDuLivre { Lot = LotOuRien(l.objet, l.chemin + ".lot"), Nom = TexteOuNul(l.objet, l.chemin + ".nom"), Ou = new Vector2((float)Nombre(l.objet, l.chemin + ".x"), (float)Nombre(l.objet, l.chemin + ".y")) }).ToList();
        static long Compte(Dictionary<string, object> o, string chemin) => ServiceLocal.Entier(o, chemin, 0);
        static string Mot(Dictionary<string, object> o, string chemin) => ServiceLocal.Valeur(o, chemin) as string ?? throw ServiceLocal.Refus(chemin, "un texte", ServiceLocal.Valeur(o, chemin)); // vide compris : aucun métier d'abord
    }
}
