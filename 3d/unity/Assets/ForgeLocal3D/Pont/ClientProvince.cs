using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // À qui est le bourg d'une province, pour la maison qui lit ; et où en est un bâtiment dans la province.
    public enum TenueDuBourg { Vous, Vassal, Autre, Personne }
    public enum EtatDuBatiment { Absent, Commande, Chantier, Bati }

    // Une province d'un seul tenant (`sim/province_servie.py`) : qui la tient, son grain, ses bâtiments, ce qui la modifie, et les gestes que
    // la maison du joueur peut y faire, chacun avec son prix et le refus que rendrait le dépôt. Rien n'est calculé ici.
    public sealed class ProvinceLue
    {
        public long CellId, Tick, Habitants; public DateDuMonde Date; public string Nom, Maison; public TenueDuBourg Tenue; public double SurfaceKm2;
        public SeigneurLu Seigneur; public GrainDeProvince Grain; public AmeliorationLue Amelioration; public DeclarationLue Declaration; public PesteLue Peste; public PlacesABatir Places;
        public List<LieuDeProvince> Lieux = new List<LieuDeProvince>(); public List<ModificateurDeProvince> Modificateurs = new List<ModificateurDeProvince>(); public List<BatimentServi> Batiments = new List<BatimentServi>();
    }
    public sealed class SeigneurLu { public string Id, Nom, Sorte; }
    // `ReserveJours` est nul d'un lieu sans habitants.
    public sealed class LieuDeProvince { public long Rang, Habitants; public string Nom, Maitre; public double? ReserveJours; }
    // Des moyennes par jour sur les `Jours` observés, nulles avant le premier jour joué ; `Mange` est le besoin des habitants d'aujourd'hui.
    public sealed class GrainDeProvince { public long Jours; public double MangeKg, ReserveKg; public double? RecolteKg, PreleveKg, RecuKg, EnvoyeKg, ReserveJours; }
    // Un effet du monde sur une grandeur, tel qu'une donnée le déclare.
    public sealed class EffetServi { public string Nom, Cle, Grandeur; public double Valeur; }
    // Ce qu'un modificateur fait à une grandeur, au bourg et autour de lui ; nul là où il ne touche pas.
    public sealed class EffetDeProvince { public string Cle, Grandeur; public double? Bourg, AilleursMin, AilleursMax; }
    public sealed class ModificateurDeProvince { public string Nom, Source; public long? ResteJours; public List<EffetDeProvince> Effets = new List<EffetDeProvince>(); }
    // Ce que la province peut porter de bâtiments, et ce qu'elle en porte déjà.
    public sealed class PlacesABatir { public long Prises, Toutes; }
    // Où part ce que fait une spécialité, et ce que ses marchands en vendent.
    public sealed class VenteLue { public string Marche; public double FlorinsParAn, AuTresor; }
    // `CoutKg`, `Florins` et `Jours` ne sont servis que d'un bâtiment absent, à la maison du joueur ; le travail, que d'un chantier ou d'un bâtiment bâti. `Groupe` : nul d'un bâtiment
    // ordinaire ; `Bien` : ce que fait une spécialité ; `Vente` : nulle tant que rien ne s'en vendrait.
    public sealed class BatimentServi
    {
        public const string SPECIALITE = "specialite";
        public string Nature, Nom, Dit, Refus, Groupe, Bien; public EtatDuBatiment Etat; public List<EffetServi> Effets = new List<EffetServi>(); public long? TravailRequis, TravailFourni, Jours; public double? CoutKg, Florins; public VenteLue Vente;
        public bool Specialite => Groupe == SPECIALITE;
    }
    // `Places` : celles à bâtir que l'amélioration suivante ouvre.
    public sealed class AmeliorationLue { public string Nom, Dit, Reserve, Refus; public long Niveau, Commandees, Places; public double Cout; public EffetServi Effet; }
    // La guerre au pays qui tient le bourg : son refus, ou sa raison.
    public sealed class DeclarationLue { public string Refus, Raison; }

    // La peste vue de la province ; nulle quand aucune ne court et que rien n'est fermé. `Commandee` : ce que le geste déposé fera demain, fermer ou
    // rouvrir ; `Refus` : celui du geste qui la fermerait, ou qui la rouvrirait ; `Recolte` : ce que les gardes d'une province fermée lui coûtent.
    public sealed class PesteLue { public long Malades, Morts; public bool AuxPortes, Fermee; public bool? Commandee; public long? JoursAvantOuverture; public double Recolte; public string Refus; }

    // Lit GET /province et écrit les gestes d'une province. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientProvince : IDisposable
    {
        readonly ServiceLocal service;
        public ClientProvince(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "province : "); }
        public void Dispose() => service.Dispose();

        // `maison` nulle : la province se lit sans aucun geste.
        public Lecture<ProvinceLue> Lire(long cellule, string maison) => service.Demander(HttpMethod.Get, "/province?cell=" + cellule.ToString(CultureInfo.InvariantCulture)
            + (maison == null ? "" : "&maison=" + Uri.EscapeDataString(maison)), r => Province(r, cellule));
        public static Lecture<ProvinceLue> Relire(string json, long cellule) => Champs.Relire(json, "province : ", r => Province(r, cellule));

        // Les intentions telles que `sim/intentions.py` les attend.
        public static string Batir(string maison, long cellule, string nature) => ClientCite.Geste("batir_dans_une_province", maison, cellule) + ",\"nature\":" + ClientCite.Citer(nature) + "}";
        public static string Ameliorer(string maison, long cellule) => ClientCite.Geste("ameliorer_une_province", maison, cellule) + "}";

        public static string Fermer(string maison, long cellule, bool fermee) => ClientCite.Geste("fermer_une_province", maison, cellule) + ",\"fermee\":" + (fermee ? "true" : "false") + "}";

        static ProvinceLue Province(Dictionary<string, object> r, long cellule)
        {
            var p = new ProvinceLue
            {
                CellId = Compte(r, "cell_id"), Tick = Compte(r, "tick"), Date = ServiceLocal.Date(r), Nom = Texte(r, "nom"), Maison = TexteOuNul(r, "maison"), Habitants = Compte(r, "habitants"), SurfaceKm2 = Kilos(r, "surface_km2"),
                Tenue = Choix(r, "tenue", ("vous", TenueDuBourg.Vous), ("vassal", TenueDuBourg.Vassal), ("autre", TenueDuBourg.Autre), ("personne", TenueDuBourg.Personne)),
            };
            if (p.CellId != cellule) throw ServiceLocal.Refus("cell_id", "la province demandée, " + cellule.ToString(CultureInfo.InvariantCulture) + ",", (double)p.CellId);
            if (!Nul(r, "seigneur")) { var s = Objet(r, "seigneur"); p.Seigneur = new SeigneurLu { Id = Texte(s, "seigneur.id"), Nom = TexteOuNul(s, "seigneur.nom"), Sorte = Texte(s, "seigneur.sorte") }; }
            foreach (var (o, c) in Objets(r, "lieux")) p.Lieux.Add(new LieuDeProvince { Rang = Compte(o, c + ".rang"), Nom = Texte(o, c + ".nom"), Habitants = Compte(o, c + ".habitants"), Maitre = TexteOuNul(o, c + ".maitre"), ReserveJours = NombreOuNul(o, c + ".reserve_jours") });
            if (p.Lieux.Count == 0) throw ServiceLocal.Refus("lieux", "un lieu au moins", null);
            var g = Objet(r, "grain");
            p.Grain = new GrainDeProvince
            {
                Jours = Compte(g, "grain.jours"), MangeKg = Kilos(g, "grain.mange_par_jour_kg"), ReserveKg = Kilos(g, "grain.reserve_kg"), ReserveJours = NombreOuNul(g, "grain.reserve_jours"), RecolteKg = NombreOuNul(g, "grain.recolte_par_jour_kg"),
                PreleveKg = NombreOuNul(g, "grain.preleve_par_jour_kg"), RecuKg = NombreOuNul(g, "grain.recu_par_jour_kg"), EnvoyeKg = NombreOuNul(g, "grain.envoye_par_jour_kg"),
            };
            foreach (var (o, c) in Objets(r, "modificateurs"))
                p.Modificateurs.Add(new ModificateurDeProvince { Nom = Texte(o, c + ".nom"), Source = Texte(o, c + ".source_dite"), ResteJours = CompteOuNul(o, c + ".reste_jours"), Effets = Objets(o, c + ".effets").Select(e => new EffetDeProvince
                    { Cle = Texte(e.objet, e.chemin + ".grandeur"), Grandeur = Texte(e.objet, e.chemin + ".grandeur_nom"), Bourg = NombreOuNul(e.objet, e.chemin + ".bourg"), AilleursMin = NombreOuNul(e.objet, e.chemin + ".ailleurs_min"), AilleursMax = NombreOuNul(e.objet, e.chemin + ".ailleurs_max") }).ToList() });
            var places = Objet(r, "places"); p.Places = new PlacesABatir { Prises = Compte(places, "places.prises"), Toutes = Compte(places, "places.toutes") };
            foreach (var (o, c) in Objets(r, "batiments"))
                p.Batiments.Add(new BatimentServi
                {
                    Nature = Texte(o, c + ".nature"), Nom = Texte(o, c + ".nom"), Dit = Texte(o, c + ".dit"), Refus = TexteOuNul(o, c + ".refus"), Effets = Objets(o, c + ".effets").Select(e => Effet(e.objet, e.chemin)).ToList(),
                    Etat = Choix(o, c + ".etat", ("absent", EtatDuBatiment.Absent), ("commande", EtatDuBatiment.Commande), ("chantier", EtatDuBatiment.Chantier), ("bati", EtatDuBatiment.Bati)),
                    TravailRequis = CompteOuNul(o, c + ".travail_requis"), TravailFourni = CompteOuNul(o, c + ".travail_fourni"), Jours = CompteOuNul(o, c + ".jours"), CoutKg = NombreOuNul(o, c + ".cout_kg"), Florins = NombreOuNul(o, c + ".florins"),
                    Groupe = TexteOuNul(o, c + ".groupe"), Bien = TexteOuNul(o, c + ".bien"), Vente = Nul(o, c + ".vente") ? null : Vente(Objet(o, c + ".vente"), c + ".vente"),
                });
            if (!Nul(r, "amelioration"))
            {
                const string A = "amelioration"; var a = Objet(r, A);
                p.Amelioration = new AmeliorationLue { Nom = Texte(a, A + ".nom"), Dit = Texte(a, A + ".dit"), Reserve = Texte(a, A + ".reserve_nom"), Refus = TexteOuNul(a, A + ".refus"), Niveau = Compte(a, A + ".niveau"), Commandees = Compte(a, A + ".commandees"), Places = Compte(a, A + ".places"),
                    Cout = Kilos(a, A + ".cout"), Effet = Effet(Objet(a, A + ".effet"), A + ".effet") };
            }
            if (!Nul(r, "declaration")) { var d = Objet(r, "declaration"); p.Declaration = new DeclarationLue { Refus = TexteOuNul(d, "declaration.refus"), Raison = TexteOuNul(d, "declaration.raison") }; }
            if (!Nul(r, "peste"))
            {
                const string S = "peste"; var s = Objet(r, S);
                p.Peste = new PesteLue { Malades = Compte(s, S + ".malades"), Morts = Compte(s, S + ".morts"), AuxPortes = Vrai(s, S + ".aux_portes"), Fermee = Vrai(s, S + ".fermee"), Commandee = Nul(s, S + ".commandee") ? (bool?)null : Vrai(s, S + ".commandee"),
                    JoursAvantOuverture = CompteOuNul(s, S + ".jours_avant_ouverture"), Recolte = Nombre(s, S + ".recolte"), Refus = TexteOuNul(s, S + ".refus") };
            }
            return p;
        }

        static VenteLue Vente(Dictionary<string, object> o, string c) => new VenteLue { Marche = Texte(o, c + ".marche"), FlorinsParAn = Kilos(o, c + ".florins_par_an"), AuTresor = Kilos(o, c + ".au_tresor") };
        static EffetServi Effet(Dictionary<string, object> o, string c) => new EffetServi { Nom = Texte(o, c + ".nom"), Cle = Texte(o, c + ".grandeur"), Grandeur = Texte(o, c + ".grandeur_nom"), Valeur = Nombre(o, c + ".valeur") };
        static long Compte(Dictionary<string, object> o, string chemin) => ServiceLocal.Entier(o, chemin, 0);
        static long? CompteOuNul(Dictionary<string, object> o, string chemin) => Nul(o, chemin) ? (long?)null : Compte(o, chemin);
        static double? NombreOuNul(Dictionary<string, object> o, string chemin) => Nul(o, chemin) ? (double?)null : Nombre(o, chemin);
        static T Choix<T>(Dictionary<string, object> o, string chemin, params (string mot, T valeur)[] choix)
        {
            string lu = Texte(o, chemin); foreach (var (mot, valeur) in choix) if (mot == lu) return valeur;
            throw ServiceLocal.Refus(chemin, "un mot parmi " + string.Join(", ", choix.Select(c => c.mot)), lu);
        }
    }
}
