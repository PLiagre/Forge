using System;
using System.Collections.Generic;
using System.Globalization;
using System.Net.Http;
using static Forge.Pont.Champs;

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
        public List<RuineLue> Ruines = new List<RuineLue>(); public List<int> Puits = new List<int>(); // les maisons brûlées qu'on n'a pas relevées, et les lots où l'on a creusé un puits : le site les dessine encore debout, ou nus
        public List<DegatLu> Degats = new List<DegatLu>();                      // les pans et les portes qu'un assaut a abîmés, tant qu'on ne les a pas réparés
        public SiegeDeLaCite Siege;                                             // qui campe devant ses murs ; nul quand personne ne l'assiège
        public List<ChantierLu> Chantiers = new List<ChantierLu>();
        public List<(string ouvrage, int lot)> Promis = new List<(string, int)>(); // déposés, ils s'ouvrent au jour suivant
        public double GrenierKg, PromisKg, BoisSurPiedKg, CoupeM2, PierreEnPlaceKg;
        public List<EffetDeLaCite> Effets = new List<EffetDeLaCite>();
        public List<AvisLu> Avis = new List<AvisLu>();                          // le feu et la fièvre qui viennent d'arriver, le plus récent d'abord
    }

    public sealed class MaisonDeLot { public int Lot, Niveau, Etages, Foyers; public string Usage; } // ses étages se comptent au-dessus du rez-de-chaussée
    public sealed class RuineLue { public int Lot, Niveau, Etages; public string Usage; public long Tick, IlYAJours; } // ce qu'était la maison, et depuis quand elle a brûlé
    // Un pan de mur ou une porte qu'un assaut a abîmé, `ClientCite.PAN` ou `PORTE`. `Reste` : ce qui en tient encore, 0 quand il est percé ou brisée. `Rang` : le
    // sien dans l'enceinte debout. (`X`, `Y`) : le milieu du pan ou celui de la porte ; `A`, `B` : les bouts du pan, nuls d'une porte ; `Nom` : celui de la porte.
    public sealed class DegatLu { public string Genre, Nom; public int Rang; public double X, Y, Reste; public (double x, double y)? A, B; public long Tick, IlYAJours; }
    // L'assiégeant devant ses murs, et ce qu'il a bâti. `Camp` : le rang du pan devant lequel il campe ; `Cote` : celui devant lequel il se rangerait aujourd'hui
    // pour l'assaut ; `Battu` : celui que battent ses machines, -1 quand elles n'en battent aucun. `Garnison` : les habitants qui tiendraient les murs contre lui.
    public sealed class SiegeDeLaCite { public string Maison; public long Hommes, Garnison, Jours; public int Camp, Cote, Battu, Echelles, Beliers, Machines; }
    // Un feu ou une fièvre, `ClientQuartiers.FEU` ou `FIEVRE`. `Nom` : la rue où il a pris, ou le point d'eau d'où elle est partie. `Lots` : les
    // maisons brûlées, ou le lot du puits qu'on avait creusé. `Nombre` : ces maisons, ou les malades.
    public sealed class AvisLu { public string Sorte, Nom; public long Tick, IlYAJours, Nombre; public List<int> Lots; }
    public sealed class EffetDeLaCite { public string Nom, Source, Grandeur, GrandeurDite; public double Valeur; }

    // L'étape d'un chantier : la part de ses journées déjà faite, et la part qui s'en voit. `Prevue` est faux d'une étape qu'il saute.
    public sealed class EtapeDeChantier { public string Nom, Dite; public double Part, Monte; public bool Prevue; }

    // Un chantier ouvert. `Lot` vaut -1 pour la forteresse, l'enceinte et la réparation des murs. `Arret` : pourquoi personne n'y a travaillé hier ; nul si
    // des bras y étaient. `Amenagement` : la maison reste debout, on ne refait que son dedans.
    public sealed class ChantierLu
    {
        public long Identifiant, Journees, JourneesFaites, JoursRestants, Bras; public string Ouvrage, Usage, Maison, Etape, EtapeDite, Travail, Arret; public int Lot, Vers, Etages; public double Part; public bool Amenagement;
        public List<EtapeDeChantier> Etapes = new List<EtapeDeChantier>();
        public double BoisKg, PlanchesKg, PierreKg, BoisLivreKg, PlanchesLivreesKg, PierreLivreeKg, BoisSurPlaceKg, PlanchesSurPlaceKg, PierreSurPlaceKg, GrainRestantKg; // les planches viennent de la halle
    }

    // Ce qu'un atelier ferait à cette place : ses bras, ses kilos d'une journée entière, et où passe la journée — les quatre parts font 1.
    // `UtileKgParJour` : ce que la ville en tirerait de plus, quand ses autres ateliers travaillent ; `Frein` : la matière qui le retient,
    // `HALLE_PLEINE` si le bien ne manque pas, nul si tout ce qu'il ferait sert.
    public sealed class AtelierPrevu
    {
        public const string HALLE_PLEINE = "halle_pleine";
        public string Produit, ProduitDit, Frein; public long Foyers, Bras; public double KgParJour, EnChemin, ALaMatiere, ALaHalle, ALEau, ALEtabli, HalleM, PorteM, RiviereM, ManqueKgParJour, UtileKgParJour; public bool DansLesMurs;
        public List<MatierePrevue> Matieres = new List<MatierePrevue>();
    }
    // Ce qu'il lui faudrait d'une matière par jour, et ce que les autres en laissent ; -1 si rien ne la compte au jour.
    public sealed class MatierePrevue { public string Matiere, Nom, Dit; public double KgParJour, ResteKgParJour; }

    // Ce que vaut une place pour qui y vivra, et ce que son chantier change autour. `Eau` : où l'on y boirait, à combien de mètres ; `Vues` : les
    // mots de chaque question, et le rang de celui d'aujourd'hui, -1 d'un lot nu ; un puits n'a ni l'un ni l'autre. `Points` : ceux que le
    // chantier salit, soulage ou creuse. `Avant`, `Apres` : ce que toute la ville peut attendre en `Ans` années.
    public sealed class EndroitLu { public long Ans; public AttenduLu Avant, Apres; public EauDeLEndroit Eau; public List<VueDeLEndroit> Vues = new List<VueDeLEndroit>(); public List<PointDEau> Points = new List<PointDEau>(); }
    public sealed class EauDeLEndroit { public string Nom, Sorte; public double M; }
    public sealed class VueDeLEndroit { public string Vue, Nom, Mot; public double Valeur; public int Classe, ClasseAvant; }

    // Ce que coûterait un chantier aujourd'hui, et ce qu'il changerait. `Refus` : ce que le dépôt répondrait ; nul s'il l'accepterait.
    // `Chiffre` est faux quand la place elle-même est refusée : il n'y a alors rien à compter. `Geste` : bâtir, améliorer, aménager ou réparer.
    public sealed class DevisDeChantier
    {
        public string Geste, Ouvrage, Refus, Nom, Dit, Usage; public int Lot, De, Vers; public bool Chiffre;
        public long Journees, BrasParJour, Jours; public double GrainKg, AvanceKg, BoisKg, PlanchesKg, PierreKg; public List<EffetDeLaCite> Effets = new List<EffetDeLaCite>();
        public AtelierPrevu Atelier; // nul si ce n'est pas un atelier
        public EndroitLu Endroit;    // nul d'un ouvrage : il ne loge personne
    }

    // Lit GET /cite et GET /cite/devis. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientCite : IDisposable
    {
        public const string MAISON = "maison", FORTERESSE = "forteresse", ENCEINTE = "enceinte", REPARATION = "reparation", PUITS = "puits", BATIR = "batir", AMELIORER = "ameliorer", AMENAGER = "amenager", REPARER = "reparer", PAN = "pan", PORTE = "porte";
        readonly ServiceLocal service;
        public ClientCite(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "cité : "); }
        public void Dispose() => service.Dispose();

        public Lecture<CiteLue> Lire(long cellule) => service.Demander(HttpMethod.Get, "/cite?cell=" + cellule.ToString(CultureInfo.InvariantCulture), Cite);

        // `lot` vaut -1 pour un ouvrage ; `usage` est nul pour améliorer ce qui est debout, et dit ce qu'on y ferait pour bâtir ou aménager.
        public Lecture<DevisDeChantier> Deviser(long cellule, string maison, string ouvrage, int lot = -1, string usage = null)
        {
            string cible = "/cite/devis?cell=" + cellule.ToString(CultureInfo.InvariantCulture) + "&maison=" + Uri.EscapeDataString(maison) + "&ouvrage=" + Uri.EscapeDataString(ouvrage);
            if (lot >= 0) cible += "&lot=" + lot.ToString(CultureInfo.InvariantCulture);
            if (usage != null) cible += "&usage=" + Uri.EscapeDataString(usage);
            return service.Demander(HttpMethod.Get, cible, Devis);
        }

        // Le même contrat, d'un texte déjà lu.
        public static Lecture<CiteLue> Relire(string json) => Champs.Relire(json, "cité : ", Cite);
        public static Lecture<DevisDeChantier> RelireUnDevis(string json) => Champs.Relire(json, "cité : ", Devis);

        // Les intentions du monde, telles que `sim/intentions.py` les attend.
        internal static string Citer(string texte) => "\"" + texte.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";
        internal static string Geste(string type, string maison, long cellule) => "{\"type\":" + Citer(type) + ",\"maison\":" + Citer(maison) + ",\"cell\":" + cellule.ToString(CultureInfo.InvariantCulture);
        public static string Batir(string maison, long cellule, int lot, string usage) => Geste("batir_sur_un_lot", maison, cellule) + ",\"lot\":" + lot.ToString(CultureInfo.InvariantCulture) + ",\"usage\":" + Citer(usage) + "}";
        public static string Ameliorer(string maison, long cellule, int lot) => Geste("ameliorer_une_maison", maison, cellule) + ",\"lot\":" + lot.ToString(CultureInfo.InvariantCulture) + "}";
        public static string Amenager(string maison, long cellule, int lot, string usage) => Geste("amenager_une_maison", maison, cellule) + ",\"lot\":" + lot.ToString(CultureInfo.InvariantCulture) + ",\"usage\":" + Citer(usage) + "}";
        public static string Agrandir(string maison, long cellule, string ouvrage) => Geste("agrandir_la_ville", maison, cellule) + ",\"ouvrage\":" + Citer(ouvrage) + "}";

        public static string Reparer(string maison, long cellule) => Geste("reparer_les_murs", maison, cellule) + "}";

        static CiteLue Cite(Dictionary<string, object> r)
        {
            var c = new CiteLue
            {
                CellId = ServiceLocal.Entier(r, "cell_id", 0), Nom = Texte(r, "nom"), Maitre = TexteOuNul(r, "maitre"), Joueur = TexteOuNul(r, "maison_du_joueur"), Habitants = ServiceLocal.Entier(r, "habitants", 0), Foyers = ServiceLocal.Entier(r, "foyers", 0),
                Forteresse = (int)ServiceLocal.Entier(r, "forteresse", 0), Enceinte = (int)ServiceLocal.Entier(r, "enceinte", 0), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r),
                GrenierKg = Kilos(r, "grenier_kg"), PromisKg = Kilos(r, "promis_kg"), BoisSurPiedKg = Kilos(r, "bois_sur_pied_kg"), CoupeM2 = Kilos(r, "coupe_m2"), PierreEnPlaceKg = Kilos(r, "pierre_en_place_kg"),
            };
            c.Niveaux.AddRange(Textes(r, "niveaux")); var usages = Objet(r, "usages"); foreach (string u in usages.Keys) c.Usages.Add(u, Texte(usages, "usages." + u));
            foreach (var (o, p) in Objets(r, "maisons")) c.Maisons.Add(new MaisonDeLot { Lot = (int)ServiceLocal.Entier(o, p + ".lot", 0), Usage = Texte(o, p + ".usage"), Niveau = (int)ServiceLocal.Entier(o, p + ".niveau", 1), Etages = (int)ServiceLocal.Entier(o, p + ".etages", 0), Foyers = (int)ServiceLocal.Entier(o, p + ".foyers", 1) });
            foreach (var (o, p) in Objets(r, "ruines")) c.Ruines.Add(new RuineLue { Lot = (int)ServiceLocal.Entier(o, p + ".lot", 0), Usage = Texte(o, p + ".usage"), Niveau = (int)ServiceLocal.Entier(o, p + ".niveau", 1), Etages = (int)ServiceLocal.Entier(o, p + ".etages", 0), Tick = ServiceLocal.Entier(o, p + ".tick", 0), IlYAJours = ServiceLocal.Entier(o, p + ".il_y_a_jours", 0) });
            foreach (var (o, p) in Objets(r, "degats")) c.Degats.Add(Degat(o, p));
            if (!Nul(r, "siege")) c.Siege = Siege(Objet(r, "siege"), "siege");
            c.Puits = Lots(r, "puits"); foreach (var (o, p) in Objets(r, "chantiers")) c.Chantiers.Add(Chantier(o, p));
            foreach (var (o, p) in Objets(r, "promis")) c.Promis.Add((Texte(o, p + ".ouvrage"), LotOuRien(o, p + ".lot")));
            foreach (var (o, p) in Objets(r, "avis"))
            {
                var a = new AvisLu { Sorte = Texte(o, p + ".sorte"), Nom = Texte(o, p + ".nom"), Tick = ServiceLocal.Entier(o, p + ".tick", 0), IlYAJours = ServiceLocal.Entier(o, p + ".il_y_a_jours", 0), Nombre = ServiceLocal.Entier(o, p + ".nombre", 0), Lots = Lots(o, p + ".lots") };
                if (a.Sorte != ClientQuartiers.FEU && a.Sorte != ClientQuartiers.FIEVRE) throw new ServiceLocal.Refusee("clé " + p + ".sorte : un feu ou une fièvre attendu"); c.Avis.Add(a);
            }
            Effets(r, c.Effets); return c;
        }

        static SiegeDeLaCite Siege(Dictionary<string, object> o, string p) => new SiegeDeLaCite
        {
            Maison = Texte(o, p + ".maison"), Hommes = ServiceLocal.Entier(o, p + ".hommes", 0), Garnison = ServiceLocal.Entier(o, p + ".garnison", 0), Jours = ServiceLocal.Entier(o, p + ".jours", 0), Camp = (int)ServiceLocal.Entier(o, p + ".camp", 0), Cote = (int)ServiceLocal.Entier(o, p + ".cote", 0), Battu = LotOuRien(o, p + ".battu"),
            Echelles = (int)ServiceLocal.Entier(o, p + ".echelles", 0), Beliers = (int)ServiceLocal.Entier(o, p + ".beliers", 0), Machines = (int)ServiceLocal.Entier(o, p + ".machines", 0),
        };
        static DegatLu Degat(Dictionary<string, object> o, string p)
        {
            var d = new DegatLu { Genre = Texte(o, p + ".genre"), Rang = (int)ServiceLocal.Entier(o, p + ".rang", 0), X = Nombre(o, p + ".x_m"), Y = Nombre(o, p + ".y_m"), Reste = Part(o, p + ".reste"), Nom = TexteOuNul(o, p + ".nom"), Tick = ServiceLocal.Entier(o, p + ".tick", 0), IlYAJours = ServiceLocal.Entier(o, p + ".il_y_a_jours", 0) };
            if (d.Genre != PAN && d.Genre != PORTE) throw new ServiceLocal.Refusee("clé " + p + ".genre : un pan ou une porte attendu"); if (d.Genre == PAN) { d.A = Bout(o, p + ".a"); d.B = Bout(o, p + ".b"); } return d;
        }
        static (double, double) Bout(Dictionary<string, object> o, string p) { var c = Nombres(o, p); if (c.Count != 2) throw new ServiceLocal.Refusee("clé " + p + " : deux mètres attendus"); return (c[0], c[1]); }

        static ChantierLu Chantier(Dictionary<string, object> o, string p)
        {
            var c = new ChantierLu
            {
                Identifiant = ServiceLocal.Entier(o, p + ".identifiant", 0), Ouvrage = Texte(o, p + ".ouvrage"), Lot = LotOuRien(o, p + ".lot"), Usage = TexteOuNul(o, p + ".usage"), Vers = (int)ServiceLocal.Entier(o, p + ".vers", 1), Maison = Texte(o, p + ".maison"),
                Etape = Texte(o, p + ".etape"), EtapeDite = Texte(o, p + ".etape_dite"), Travail = Texte(o, p + ".travail"), Part = Part(o, p + ".part"), Arret = TexteOuNul(o, p + ".arret"), Amenagement = Vrai(o, p + ".amenagement"),
                Journees = ServiceLocal.Entier(o, p + ".journees", 1), JourneesFaites = ServiceLocal.Entier(o, p + ".journees_faites", 0), JoursRestants = ServiceLocal.Entier(o, p + ".jours_restants", 0), Bras = ServiceLocal.Entier(o, p + ".bras", 0),
                BoisKg = Kilos(o, p + ".bois_kg"), PlanchesKg = Kilos(o, p + ".planches_kg"), PierreKg = Kilos(o, p + ".pierre_kg"), BoisLivreKg = Kilos(o, p + ".bois_livre_kg"), PlanchesLivreesKg = Kilos(o, p + ".planches_livre_kg"), PierreLivreeKg = Kilos(o, p + ".pierre_livre_kg"),
                BoisSurPlaceKg = Kilos(o, p + ".bois_sur_place_kg"), PlanchesSurPlaceKg = Kilos(o, p + ".planches_sur_place_kg"), PierreSurPlaceKg = Kilos(o, p + ".pierre_sur_place_kg"), GrainRestantKg = Kilos(o, p + ".grain_restant_kg"),
            };
            if (c.Lot >= 0) c.Etages = (int)ServiceLocal.Entier(o, p + ".etages", 0);
            foreach (var (e, q) in Objets(o, p + ".etapes")) c.Etapes.Add(new EtapeDeChantier { Nom = Texte(e, q + ".etape"), Dite = Texte(e, q + ".dite"), Part = Part(e, q + ".part"), Monte = Part(e, q + ".monte"), Prevue = Vrai(e, q + ".prevue") });
            if (!c.Etapes.Exists(e => e.Prevue)) throw new ServiceLocal.Refusee("clé " + p + ".etapes : au moins une étape prévue attendue");
            return c;
        }

        static DevisDeChantier Devis(Dictionary<string, object> r)
        {
            var d = new DevisDeChantier { Geste = Texte(r, "geste"), Ouvrage = Texte(r, "ouvrage"), Lot = LotOuRien(r, "lot"), Refus = TexteOuNul(r, "refus"), Chiffre = r.ContainsKey("journees") };
            if (!d.Chiffre) { if (d.Refus == null) throw new ServiceLocal.Refusee("clé absente : journees"); return d; }
            d.Usage = TexteOuNul(r, "usage"); d.De = (int)ServiceLocal.Entier(r, "de", 0); d.Vers = (int)ServiceLocal.Entier(r, "vers", 1); d.Nom = Texte(r, "nom"); d.Dit = Texte(r, "dit");
            d.Journees = ServiceLocal.Entier(r, "journees", 1); d.BrasParJour = ServiceLocal.Entier(r, "bras_par_jour", 1); d.Jours = ServiceLocal.Entier(r, "jours", 1);
            d.GrainKg = Kilos(r, "grain_kg"); d.AvanceKg = Kilos(r, "avance_kg"); d.BoisKg = Kilos(r, "bois_kg"); d.PlanchesKg = Kilos(r, "planches_kg"); d.PierreKg = Kilos(r, "pierre_kg"); Effets(r, d.Effets);
            if (!Nul(r, "atelier")) d.Atelier = Atelier(Objet(r, "atelier"), "atelier"); if (!Nul(r, "endroit")) d.Endroit = Endroit(Objet(r, "endroit"), "endroit"); return d;
        }

        static EndroitLu Endroit(Dictionary<string, object> o, string p)
        {
            var e = new EndroitLu { Ans = ServiceLocal.Entier(o, p + ".ans", 1), Avant = ClientQuartiers.Attendu(Objet(o, p + ".avant"), p + ".avant"), Apres = ClientQuartiers.Attendu(Objet(o, p + ".apres"), p + ".apres") };
            if (!Nul(o, p + ".eau")) { string q = p + ".eau"; var eau = Objet(o, q); e.Eau = new EauDeLEndroit { Nom = Texte(eau, q + ".nom"), Sorte = Texte(eau, q + ".sorte"), M = Kilos(eau, q + ".m") }; }
            foreach (var (v, q) in Objets(o, p + ".vues")) e.Vues.Add(new VueDeLEndroit { Vue = Texte(v, q + ".vue"), Nom = Texte(v, q + ".nom"), Mot = Texte(v, q + ".mot"), Valeur = Kilos(v, q + ".valeur"), Classe = ClientQuartiers.Classe(v, q + ".classe"), ClasseAvant = Nul(v, q + ".classe_avant") ? -1 : ClientQuartiers.Classe(v, q + ".classe_avant") });
            foreach (var (x, q) in Objets(o, p + ".points"))
            {
                var point = ClientQuartiers.Point(x, q); point.Lot = LotOuRien(x, q + ".lot"); if (!Nul(x, q + ".souillure_avant")) { point.SouillureAvant = Part(x, q + ".souillure_avant"); point.HabitantsAvant = ServiceLocal.Entier(x, q + ".habitants_avant", 0); }
                foreach (var (s, k, rejet) in ClientQuartiers.Rejets(x, q, point)) rejet.Maisons = (rejet.Lots = Lots(s, k + ".lots")).Count; e.Points.Add(point);
            }
            return e;
        }

        static AtelierPrevu Atelier(Dictionary<string, object> o, string p)
        {
            var a = new AtelierPrevu
            {
                Produit = Texte(o, p + ".produit"), ProduitDit = Texte(o, p + ".produit_dit"), Foyers = ServiceLocal.Entier(o, p + ".foyers", 1), Bras = ServiceLocal.Entier(o, p + ".bras", 1), KgParJour = Kilos(o, p + ".kg_par_jour"),
                EnChemin = Part(o, p + ".part_en_chemin"), ALaMatiere = Part(o, p + ".part_a_la_matiere"), ALaHalle = Part(o, p + ".part_a_la_halle"), ALEau = Part(o, p + ".part_a_l_eau"), ALEtabli = Part(o, p + ".part_a_l_etabli"),
                HalleM = Kilos(o, p + ".halle_m"), PorteM = Kilos(o, p + ".porte_m"), RiviereM = Kilos(o, p + ".riviere_m"), DansLesMurs = Vrai(o, p + ".dans_les_murs"),
                ManqueKgParJour = Kilos(o, p + ".manque_kg_par_jour"), UtileKgParJour = Kilos(o, p + ".utile_kg_par_jour"), Frein = TexteOuNul(o, p + ".frein"),
            };
            foreach (var (m, q) in Objets(o, p + ".matieres")) a.Matieres.Add(new MatierePrevue { Matiere = Texte(m, q + ".matiere"), Nom = Texte(m, q + ".nom"), Dit = Texte(m, q + ".dit"), KgParJour = Kilos(m, q + ".kg_par_jour"), ResteKgParJour = Nul(m, q + ".reste_kg_par_jour") ? -1 : Kilos(m, q + ".reste_kg_par_jour") });
            if (a.Frein != null && a.Frein != AtelierPrevu.HALLE_PLEINE && !a.Matieres.Exists(m => m.Matiere == a.Frein)) throw ServiceLocal.Refus(p + ".frein", "une de ses matières, ou " + AtelierPrevu.HALLE_PLEINE, a.Frein); return a;
        }

        static void Effets(Dictionary<string, object> r, List<EffetDeLaCite> liste)
        {
            foreach (var (o, p) in Objets(r, "effets"))
                liste.Add(new EffetDeLaCite { Nom = Texte(o, p + ".nom"), Source = o.ContainsKey("source") ? Texte(o, p + ".source") : null, Grandeur = Texte(o, p + ".grandeur"), GrandeurDite = Texte(o, p + ".grandeur_dite"), Valeur = Nombre(o, p + ".valeur") });
        }
    }
}
