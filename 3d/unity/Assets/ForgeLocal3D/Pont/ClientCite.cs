using System;
using System.Collections.Generic;
using System.Globalization;
using System.Net.Http;

namespace Forge.Pont
{
    // Une ville dessinée telle qu'elle est aujourd'hui, servie par `sim/cite.py` : ce qui a changé depuis son premier jour, ses
    // chantiers, ce qui lui reste de bois, de pierre et de grain.
    public sealed class CiteLue
    {
        public long CellId, Habitants, Foyers, Tick; public string Nom, Maitre, Joueur; public DateDuMonde Date; // `Joueur` : la maison que tient le joueur ; nul s'il n'a pas encore choisi
        public List<string> Niveaux = new List<string>(); public Dictionary<string, string> Usages = new Dictionary<string, string>(); // le nom d'une maison de chaque niveau, et de ce qu'on y fait
        public int Forteresse, Enceinte;                                        // l'étape debout de chacune ; 0, il n'y en a pas
        public List<MaisonDeLot> Maisons = new List<MaisonDeLot>();             // celles que le site ne dessine pas telles qu'elles sont : neuves, améliorées, ou tenues par un atelier
        public List<ChantierLu> Chantiers = new List<ChantierLu>();
        public List<(string ouvrage, int lot)> Promis = new List<(string, int)>(); // déposés, ils s'ouvrent au jour suivant
        public double GrenierKg, PromisKg, BoisSurPiedKg, CoupeM2, PierreEnPlaceKg;
        public List<EffetDeLaCite> Effets = new List<EffetDeLaCite>();
    }

    public sealed class MaisonDeLot { public int Lot, Niveau, Etages, Foyers; public string Usage; } // ses étages se comptent au-dessus du rez-de-chaussée
    public sealed class EffetDeLaCite { public string Nom, Source, Grandeur, GrandeurDite; public double Valeur; }

    // L'étape d'un chantier : la part de ses journées déjà faite, et la part qui s'en voit.
    public sealed class EtapeDeChantier { public string Nom, Dite; public double Part, Monte; }

    // Un chantier ouvert. `Lot` vaut -1 pour la forteresse et l'enceinte. `Arret` : pourquoi personne n'y a travaillé hier ; nul si
    // des bras y étaient.
    public sealed class ChantierLu
    {
        public long Identifiant, Journees, JourneesFaites, JoursRestants, Bras; public string Ouvrage, Usage, Maison, Etape, EtapeDite, Travail, Arret; public int Lot, Vers, Etages; public double Part;
        public List<EtapeDeChantier> Etapes = new List<EtapeDeChantier>();
        public double BoisKg, PlanchesKg, PierreKg, BoisLivreKg, PlanchesLivreesKg, PierreLivreeKg, BoisSurPlaceKg, PlanchesSurPlaceKg, PierreSurPlaceKg, GrainRestantKg; // les planches viennent de la halle
    }

    // Ce qu'un atelier ferait à cette place : ses bras, ses kilos d'une journée entière, et où passe la journée — les quatre parts font 1.
    public sealed class AtelierPrevu { public string Produit, ProduitDit; public long Foyers, Bras; public double KgParJour, EnChemin, ALaMatiere, ALEau, ALEtabli, HalleM, PorteM, RiviereM; public bool DansLesMurs; }

    // Ce que coûterait un chantier aujourd'hui, et ce qu'il changerait. `Refus` : ce que le dépôt répondrait ; nul s'il l'accepterait.
    // `Chiffre` est faux quand la place elle-même est refusée : il n'y a alors rien à compter.
    public sealed class DevisDeChantier
    {
        public string Ouvrage, Refus, Nom, Dit, Usage; public int Lot, De, Vers; public bool Chiffre;
        public long Journees, BrasParJour, Jours; public double GrainKg, AvanceKg, BoisKg, PlanchesKg, PierreKg; public List<EffetDeLaCite> Effets = new List<EffetDeLaCite>();
        public AtelierPrevu Atelier; // nul si ce n'est pas un atelier
    }

    // Lit GET /cite et GET /cite/devis. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientCite : IDisposable
    {
        public const string MAISON = "maison", FORTERESSE = "forteresse", ENCEINTE = "enceinte";
        readonly ServiceLocal service;
        public ClientCite(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "cité : "); }
        public void Dispose() => service.Dispose();

        public Lecture<CiteLue> Lire(long cellule) => service.Demander(HttpMethod.Get, "/cite?cell=" + cellule.ToString(CultureInfo.InvariantCulture), Cite);

        // `lot` vaut -1 pour un ouvrage ; `usage` est nul pour améliorer ce qui est debout.
        public Lecture<DevisDeChantier> Deviser(long cellule, string maison, string ouvrage, int lot = -1, string usage = null)
        {
            string cible = "/cite/devis?cell=" + cellule.ToString(CultureInfo.InvariantCulture) + "&maison=" + Uri.EscapeDataString(maison) + "&ouvrage=" + Uri.EscapeDataString(ouvrage);
            if (lot >= 0) cible += "&lot=" + lot.ToString(CultureInfo.InvariantCulture);
            if (usage != null) cible += "&usage=" + Uri.EscapeDataString(usage);
            return service.Demander(HttpMethod.Get, cible, Devis);
        }

        // Le même contrat, d'un texte déjà lu.
        public static Lecture<CiteLue> Relire(string json) => Relire(json, Cite);
        public static Lecture<DevisDeChantier> RelireUnDevis(string json) => Relire(json, Devis);
        static Lecture<T> Relire<T>(string json, Func<Dictionary<string, object>, T> lire) where T : class
        {
            try { return Lecture<T>.De(lire(LecteurJson.LireObjet(json))); }
            catch (ErreurJson erreur) { return Lecture<T>.Absent("cité : " + erreur.Message); }
            catch (ServiceLocal.Refusee refus) { return Lecture<T>.Absent("cité : " + refus.Message); }
        }

        // Les intentions du monde, telles que `sim/intentions.py` les attend.
        static string Citer(string texte) => "\"" + texte.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";
        static string Geste(string type, string maison, long cellule) => "{\"type\":" + Citer(type) + ",\"maison\":" + Citer(maison) + ",\"cell\":" + cellule.ToString(CultureInfo.InvariantCulture);
        public static string Batir(string maison, long cellule, int lot, string usage) => Geste("batir_sur_un_lot", maison, cellule) + ",\"lot\":" + lot.ToString(CultureInfo.InvariantCulture) + ",\"usage\":" + Citer(usage) + "}";
        public static string Ameliorer(string maison, long cellule, int lot) => Geste("ameliorer_une_maison", maison, cellule) + ",\"lot\":" + lot.ToString(CultureInfo.InvariantCulture) + "}";
        public static string Agrandir(string maison, long cellule, string ouvrage) => Geste("agrandir_la_ville", maison, cellule) + ",\"ouvrage\":" + Citer(ouvrage) + "}";

        static CiteLue Cite(Dictionary<string, object> r)
        {
            var c = new CiteLue
            {
                CellId = ServiceLocal.Entier(r, "cell_id", 0), Nom = Texte(r, "nom"), Maitre = TexteOuNul(r, "maitre"), Joueur = TexteOuNul(r, "maison_du_joueur"), Habitants = ServiceLocal.Entier(r, "habitants", 0), Foyers = ServiceLocal.Entier(r, "foyers", 0),
                Forteresse = (int)ServiceLocal.Entier(r, "forteresse", 0), Enceinte = (int)ServiceLocal.Entier(r, "enceinte", 0), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r),
                GrenierKg = Kilos(r, "grenier_kg"), PromisKg = Kilos(r, "promis_kg"), BoisSurPiedKg = Kilos(r, "bois_sur_pied_kg"), CoupeM2 = Kilos(r, "coupe_m2"), PierreEnPlaceKg = Kilos(r, "pierre_en_place_kg"),
            };
            object niveaux = ServiceLocal.Valeur(r, "niveaux"), usages = ServiceLocal.Valeur(r, "usages");
            foreach (object n in niveaux as List<object> ?? throw ServiceLocal.Refus("niveaux", "un tableau", niveaux)) c.Niveaux.Add(n as string ?? throw ServiceLocal.Refus("niveaux", "des textes", n));
            foreach (var u in usages as Dictionary<string, object> ?? throw ServiceLocal.Refus("usages", "un objet", usages)) c.Usages.Add(u.Key, u.Value as string ?? throw ServiceLocal.Refus("usages." + u.Key, "un texte", u.Value));
            foreach (var (o, p) in Objets(r, "maisons")) c.Maisons.Add(new MaisonDeLot { Lot = (int)ServiceLocal.Entier(o, p + ".lot", 0), Usage = Texte(o, p + ".usage"), Niveau = (int)ServiceLocal.Entier(o, p + ".niveau", 1), Etages = (int)ServiceLocal.Entier(o, p + ".etages", 0), Foyers = (int)ServiceLocal.Entier(o, p + ".foyers", 1) });
            foreach (var (o, p) in Objets(r, "chantiers")) c.Chantiers.Add(Chantier(o, p));
            foreach (var (o, p) in Objets(r, "promis")) c.Promis.Add((Texte(o, p + ".ouvrage"), LotOuRien(o, p + ".lot")));
            Effets(r, c.Effets); return c;
        }

        static ChantierLu Chantier(Dictionary<string, object> o, string p)
        {
            var c = new ChantierLu
            {
                Identifiant = ServiceLocal.Entier(o, p + ".identifiant", 0), Ouvrage = Texte(o, p + ".ouvrage"), Lot = LotOuRien(o, p + ".lot"), Usage = TexteOuNul(o, p + ".usage"), Vers = (int)ServiceLocal.Entier(o, p + ".vers", 1), Maison = Texte(o, p + ".maison"),
                Etape = Texte(o, p + ".etape"), EtapeDite = Texte(o, p + ".etape_dite"), Travail = Texte(o, p + ".travail"), Part = Part(o, p + ".part"), Arret = TexteOuNul(o, p + ".arret"),
                Journees = ServiceLocal.Entier(o, p + ".journees", 1), JourneesFaites = ServiceLocal.Entier(o, p + ".journees_faites", 0), JoursRestants = ServiceLocal.Entier(o, p + ".jours_restants", 0), Bras = ServiceLocal.Entier(o, p + ".bras", 0),
                BoisKg = Kilos(o, p + ".bois_kg"), PlanchesKg = Kilos(o, p + ".planches_kg"), PierreKg = Kilos(o, p + ".pierre_kg"), BoisLivreKg = Kilos(o, p + ".bois_livre_kg"), PlanchesLivreesKg = Kilos(o, p + ".planches_livre_kg"), PierreLivreeKg = Kilos(o, p + ".pierre_livre_kg"),
                BoisSurPlaceKg = Kilos(o, p + ".bois_sur_place_kg"), PlanchesSurPlaceKg = Kilos(o, p + ".planches_sur_place_kg"), PierreSurPlaceKg = Kilos(o, p + ".pierre_sur_place_kg"), GrainRestantKg = Kilos(o, p + ".grain_restant_kg"),
            };
            if (c.Lot >= 0) c.Etages = (int)ServiceLocal.Entier(o, p + ".etages", 0);
            foreach (var (e, q) in Objets(o, p + ".etapes")) c.Etapes.Add(new EtapeDeChantier { Nom = Texte(e, q + ".etape"), Dite = Texte(e, q + ".dite"), Part = Part(e, q + ".part"), Monte = Part(e, q + ".monte") });
            if (c.Etapes.Count == 0) throw new ServiceLocal.Refusee("clé " + p + ".etapes : au moins une étape attendue");
            return c;
        }

        static DevisDeChantier Devis(Dictionary<string, object> r)
        {
            var d = new DevisDeChantier { Ouvrage = Texte(r, "ouvrage"), Lot = LotOuRien(r, "lot"), Refus = TexteOuNul(r, "refus"), Chiffre = r.ContainsKey("journees") };
            if (!d.Chiffre) { if (d.Refus == null) throw new ServiceLocal.Refusee("clé absente : journees"); return d; }
            d.Usage = TexteOuNul(r, "usage"); d.De = (int)ServiceLocal.Entier(r, "de", 0); d.Vers = (int)ServiceLocal.Entier(r, "vers", 1); d.Nom = Texte(r, "nom"); d.Dit = Texte(r, "dit");
            d.Journees = ServiceLocal.Entier(r, "journees", 1); d.BrasParJour = ServiceLocal.Entier(r, "bras_par_jour", 1); d.Jours = ServiceLocal.Entier(r, "jours", 1);
            d.GrainKg = Kilos(r, "grain_kg"); d.AvanceKg = Kilos(r, "avance_kg"); d.BoisKg = Kilos(r, "bois_kg"); d.PlanchesKg = Kilos(r, "planches_kg"); d.PierreKg = Kilos(r, "pierre_kg"); Effets(r, d.Effets);
            object atelier = ServiceLocal.Valeur(r, "atelier"); if (atelier != null) d.Atelier = Atelier(atelier as Dictionary<string, object> ?? throw ServiceLocal.Refus("atelier", "un objet ou rien", atelier), "atelier"); return d;
        }

        static AtelierPrevu Atelier(Dictionary<string, object> o, string p)
        {
            object murs = ServiceLocal.Valeur(o, p + ".dans_les_murs");
            return new AtelierPrevu
            {
                Produit = Texte(o, p + ".produit"), ProduitDit = Texte(o, p + ".produit_dit"), Foyers = ServiceLocal.Entier(o, p + ".foyers", 1), Bras = ServiceLocal.Entier(o, p + ".bras", 1), KgParJour = Kilos(o, p + ".kg_par_jour"),
                EnChemin = Part(o, p + ".part_en_chemin"), ALaMatiere = Part(o, p + ".part_a_la_matiere"), ALEau = Part(o, p + ".part_a_l_eau"), ALEtabli = Part(o, p + ".part_a_l_etabli"),
                HalleM = Kilos(o, p + ".halle_m"), PorteM = Kilos(o, p + ".porte_m"), RiviereM = Kilos(o, p + ".riviere_m"), DansLesMurs = murs is bool b ? b : throw ServiceLocal.Refus(p + ".dans_les_murs", "vrai ou faux", murs),
            };
        }

        static void Effets(Dictionary<string, object> r, List<EffetDeLaCite> liste)
        {
            foreach (var (o, p) in Objets(r, "effets"))
                liste.Add(new EffetDeLaCite { Nom = Texte(o, p + ".nom"), Source = o.ContainsKey("source") ? Texte(o, p + ".source") : null, Grandeur = Texte(o, p + ".grandeur"), GrandeurDite = Texte(o, p + ".grandeur_dite"), Valeur = ServiceLocal.Nombre(ServiceLocal.Valeur(o, p + ".valeur"), p + ".valeur") });
        }

        static double Kilos(Dictionary<string, object> o, string chemin)
        {
            double v = ServiceLocal.Nombre(ServiceLocal.Valeur(o, chemin), chemin);
            return v > -1e-3 ? Math.Max(0, v) : throw ServiceLocal.Refus(chemin, "un nombre ≥ 0", v); // un reste de soustraction n'est pas une dette
        }
        static double Part(Dictionary<string, object> o, string chemin) { double v = ServiceLocal.Nombre(ServiceLocal.Valeur(o, chemin), chemin); return v >= 0 && v <= 1 ? v : throw ServiceLocal.Refus(chemin, "une part de 0 à 1", v); }
        static int LotOuRien(Dictionary<string, object> o, string chemin) => ServiceLocal.Valeur(o, chemin) == null ? -1 : (int)ServiceLocal.Entier(o, chemin, 0);
        static string Texte(Dictionary<string, object> o, string chemin) { object v = ServiceLocal.Valeur(o, chemin); return v is string t && t.Length > 0 ? t : throw ServiceLocal.Refus(chemin, "un texte non vide", v); }
        static string TexteOuNul(Dictionary<string, object> o, string chemin) => ServiceLocal.Valeur(o, chemin) == null ? null : Texte(o, chemin);
        static IEnumerable<(Dictionary<string, object> objet, string chemin)> Objets(Dictionary<string, object> o, string chemin)
        {
            object v = ServiceLocal.Valeur(o, chemin); var l = v as List<object> ?? throw ServiceLocal.Refus(chemin, "un tableau", v);
            for (int i = 0; i < l.Count; i++) { string p = chemin + "[" + i.ToString(CultureInfo.InvariantCulture) + "]"; yield return (l[i] as Dictionary<string, object> ?? throw ServiceLocal.Refus(p, "un objet", l[i]), p); }
        }
    }
}
