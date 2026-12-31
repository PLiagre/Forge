using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using System.Text;
using UnityEngine;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Les noms que le monde donne aux choses d'une bataille, dans l'ordre où ces listes les rangent.
    public enum ArmeDeTroupe { Pietons, Tireurs, Cavaliers }
    public enum Attitude { Immobile, Marche, Charge, Tir, Melee, Deroute, Partie, Retiree }
    // Devant une place : hors les murs, dans la ville, sur le chemin de ronde.
    public enum LieuDeTroupe { Dehors, Dedans, Mur }
    public enum GenreDeVoie { Rue, Couloir, Coeur, Montee }

    // Une butte ou un bois rond du champ ; `Hauteur` est nulle pour un bois.
    public readonly struct RondDuChamp { public readonly Vector2 Centre; public readonly float Rayon, Hauteur; public RondDuChamp(Vector2 centre, float rayon, float hauteur) { Centre = centre; Rayon = rayon; Hauteur = hauteur; } }

    public sealed class PanDePlace { public int Rang, Tours; public Vector2 A, B; public bool Abordable; }
    public sealed class PorteDePlace { public int Rang; public Vector2 Point, Face; public string Nom; public bool Tour, Chateau; }
    public sealed class VoieDePlace { public int Rang; public GenreDeVoie Genre; public float Largeur; public Vector2[] Points; }
    // Une maison d'une ville que le jeu ne dessine pas : son milieu, le sens de sa façade, sa façade et sa profondeur en mètres, ses étages.
    public readonly struct MaisonTracee { public readonly Vector2 Milieu, Sens; public readonly float Facade, Profondeur; public readonly int Etages; public MaisonTracee(Vector2 milieu, Vector2 sens, float facade, float profondeur, int etages) { Milieu = milieu; Sens = sens; Facade = facade; Profondeur = profondeur; Etages = etages; } }
    // Ce qu'il reste d'un pan ou d'une porte, de 1 à 0 : à 0, on y passe.
    public readonly struct DegatDePlace { public const string PAN = "pan", PORTE = "porte"; public readonly bool EstUnPan; public readonly int Rang; public readonly float Reste; public DegatDePlace(bool pan, int rang, float reste) { EstUnPan = pan; Rang = rang; Reste = reste; } }

    // La place assaillie : ses murs et ses rues. `Lots` : les maisons debout d'une ville dessinée ; `Maisons` : celles d'une ville qui ne l'est pas.
    public sealed class PlaceAssaillie
    {
        public string Nom; public bool Dessinee, Muree; public long Habitants; public Vector2[] Contour; public PanDePlace[] Pans; public PorteDePlace[] Portes; public VoieDePlace[] Voies; public Vector2 Coeur, Refuge;
        public int[] Lots = new int[0]; public MaisonTracee[] Maisons = new MaisonTracee[0]; public DegatDePlace[] Degats;
    }

    // Ce que l'assiégeant avait bâti en se rangeant : ses échelles, ses béliers et, par machine, le pan qu'elle bat ; leurs pierres tombent toutes au même
    // pas, un multiple de `TirTousLesPas` ; et les secondes qu'il lui faut tenir le cœur de la place.
    public sealed class MoyensDAssaut { public int Camp, Cote, Echelles, Beliers, TirTousLesPas; public int[] Machines; public float CoeurATenirS; }

    // Le champ, en mètres autour de son milieu : x vers l'est, y vers le nord, et une altitude tous les `PasM`, du sud-ouest au nord-est, rang par rang.
    public sealed class ChampDeCombat
    {
        public float Largeur, Profondeur, PasM; public int Colonnes, Lignes; public float[] Altitudes; public RondDuChamp[] Collines, Bois;
        // Le cours d'eau, s'il y en a un.
        public float LargeurDeLEau; public Vector2[] Eau; public string Saison, Sol, Relief;
        // Nulle en rase campagne.
        public PlaceAssaillie Place;
        public float Altitude(float x, float y)
        {
            float i = Mathf.Clamp((x + Largeur / 2) / PasM, 0, Colonnes - 1), j = Mathf.Clamp((y + Profondeur / 2) / PasM, 0, Lignes - 1); int i0 = Mathf.Min((int)i, Colonnes - 2), j0 = Mathf.Min((int)j, Lignes - 2); float u = i - i0, v = j - j0; int k = j0 * Colonnes + i0;
            return Mathf.Lerp(Mathf.Lerp(Altitudes[k], Altitudes[k + 1], u), Mathf.Lerp(Altitudes[k + Colonnes], Altitudes[k + Colonnes + 1], u), v);
        }
    }

    // Ce que la bataille a coûté à un camp jusqu'ici, et ceux qui lui restent.
    public sealed class BilanDeCamp { public int Morts, Blesses, Fuyards, Restent; }
    public sealed class CampDeBataille
    {
        public const string ASSAILLANT = "assaillant", DEFENSEUR = "defenseur", CAPITAINE = "capitaine", JOUEUR = "joueur";
        public int Numero, Hommes, Pietons, Tireurs, Cavaliers; public string Role, Maison, Commande; public double Guerre; public string Chef; public long[] Armees; public BilanDeCamp Bilan;
        public bool Assaillant => Role == ASSAILLANT; public bool DuJoueur => Commande == JOUEUR;
    }

    // Une troupe telle qu'elle est entrée en bataille. `Arme` : comme elle combat ; `Origine` : ce qu'étaient ses hommes (un cavalier descend de cheval devant un mur).
    public sealed class TroupeDeBataille { public int Identifiant, Camp, HommesAuDepart, Files; public long Armee; public ArmeDeTroupe Arme, Origine; public float Espacement, EcartDesRangs, Portee; }

    // Une troupe à un instant : son milieu, le sens de son front, ce qu'il en reste, les traits qui restent à chacun de ses hommes. Les comptes vont du début de la bataille à cet instant.
    public struct EtatDeTroupe
    {
        public const int RIEN = -1;
        public int Troupe, Hommes, Morts, Blesses, Fuyards, Cible; public Vector2 Place, Face; public float Front, Profondeur, Peur, Fatigue, Traits; public Attitude Attitude;
        // Devant une place : où elle est, la voie qu'elle suit, le pan qu'elle garde ou qu'elle attaque, ses échelles posées, ses hommes passés de l'autre côté.
        public LieuDeTroupe Lieu; public int Voie, Pan, Echelles, Franchis;
        public bool Perdue => Attitude == Attitude.Partie || Hommes <= 0;
        public bool EnFuite => Attitude == Attitude.Deroute;
    }

    // Ce qui vient d'arriver, à dire et à montrer.
    public readonly struct FaitDeBataille
    {
        public const string PIQUES = "piques", CHOC = "choc", RALLIEMENT = "ralliement", DEROUTE = "deroute", SORTIE = "sortie", RETRAIT = "retrait", ESCALADE = "escalade", PORTE_BRISEE = "porte_brisee", BRECHE = "breche", PORTE_OUVERTE = "porte_ouverte", FEU = "feu";
        public readonly string Genre; public readonly int Troupe, Cible, Hommes; public FaitDeBataille(string genre, int troupe, int cible, int hommes) { Genre = genre; Troupe = troupe; Cible = cible; Hommes = hommes; }
    }

    // Les murs à un instant : ce qui est abîmé, les portes ouvertes du dedans, les échelles qui restent à dresser, les maisons brûlées, et depuis quand l'assaillant tient la place.
    public sealed class EtatDePlace { public DegatDePlace[] Degats; public int[] Ouvertes; public int Echelles, Brulees; public float CoeurTenuS; }

    // Un pas de la bataille : la photographie de toutes ses troupes, et ce qui s'y est passé.
    public sealed class PasDeBataille { public int Pas; public EtatDeTroupe[] Troupes; public FaitDeBataille[] Faits; public EtatDePlace Place; }

    public sealed class OrdreInscrit { public int Pas, Camp, Troupe, Cible = EtatDeTroupe.RIEN; public bool DuJoueur; public string Ordre; public Vector2? Vers, Face; public float? Front; }
    // Comment la bataille a fini. `Vainqueur` : le numéro du camp ; -1 si personne n'a tenu le terrain.
    public sealed class IssueDeBataille { public const string DEROUTE = "deroute", REPLI = "repli", NUIT = "nuit"; public int Vainqueur, Pas; public string Regle; }

    // Une bataille telle que `/bataille` la sert. `Deroulement` commence au pas 0, ou après celui qu'on a demandé.
    public sealed class BatailleLue
    {
        public const string RENCONTRE = "rencontre", EN_COURS = "en_cours", FINIE = "finie";
        public long Identifiant, Tick, CellId, Rang, Guerre; public DateDuMonde Date; public string Etat; public float PasS, DureeMaximaleS; public int Pas;
        public ChampDeCombat Champ; public CampDeBataille[] Camps; public TroupeDeBataille[] Troupes; public List<PasDeBataille> Deroulement; public List<OrdreInscrit> Ordres; public IssueDeBataille Issue;
        public MoyensDAssaut Moyens;                        // nuls en rase campagne
        public CampDeBataille CampDe(string maison) => Camps.FirstOrDefault(c => c.Maison == maison);
    }

    // Ce qu'un montage d'épreuve a posé dans le monde.
    public sealed class MontageLu { public long CellId, Armee, Tick; public string Ennemie; }

    // Un ordre du joueur à une troupe, écrit comme `sim/bataille.py` l'attend.
    public sealed class OrdreDeTroupe
    {
        public const string TENIR = "tenir", AVANCER = "avancer", CHARGER = "charger", TIRER = "tirer", SE_REPLIER = "se_replier", GARNIR = "garnir", ESCALADER = "escalader", ENFONCER = "enfoncer";
        public int Troupe; public string Ordre; public Vector2? Vers, Face; public float? Front; public int? Cible;
        static string N(float v) => Math.Round(v, 1).ToString("0.0##", CultureInfo.InvariantCulture);
        public string EnJson
        {
            get
            {
                var s = new StringBuilder("{\"troupe\":").Append(Troupe.ToString(CultureInfo.InvariantCulture)).Append(",\"ordre\":\"").Append(Ordre).Append('"');
                if (Vers is Vector2 v) s.Append(",\"x_m\":").Append(N(v.x)).Append(",\"y_m\":").Append(N(v.y)); if (Face is Vector2 f) s.Append(",\"face\":[").Append(f.x.ToString("0.####", CultureInfo.InvariantCulture)).Append(',').Append(f.y.ToString("0.####", CultureInfo.InvariantCulture)).Append(']');
                if (Front is float l) s.Append(",\"front_m\":").Append(N(l)); if (Cible is int c) s.Append(",\"cible\":").Append(c.ToString(CultureInfo.InvariantCulture)); return s.Append('}').ToString();
            }
        }
    }

    // Lit une bataille (`GET /bataille`), la fait avancer (`POST /bataille/avancer`), et monte sous le drapeau d'épreuve deux armées face à face ou un siège. Le monde seul la calcule.
    // Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientBataille : IDisposable
    {
        static readonly string[] ARMES = { "pietons", "tireurs", "cavaliers" }, ATTITUDES = { "immobile", "marche", "charge", "tir", "melee", "deroute", "partie", "retiree" }, LIEUX = { "dehors", "dedans", "mur" }, VOIES = { "rue", "couloir", "coeur", "montee" };
        readonly ServiceLocal service;
        public ClientBataille(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "bataille : "); }
        public void Dispose() => service.Dispose();

        static string N(long n) => n.ToString(CultureInfo.InvariantCulture);
        // `depuis` : seuls les pas qui le suivent ; 0, toute la bataille.
        public Lecture<BatailleLue> Lire(long identifiant, int depuis = 0) => service.Demander(HttpMethod.Get, "/bataille?id=" + N(identifiant) + (depuis > 0 ? "&depuis=" + N(depuis) : ""), Bataille);
        // Joue au plus `pas` pas d'une bataille en cours, et rend ceux qui viennent d'être joués.
        public Lecture<BatailleLue> Avancer(long identifiant, int pas)
        {
            if (pas < 1) throw new ArgumentOutOfRangeException(nameof(pas), pas, "au moins un pas attendu"); return service.Demander(HttpMethod.Post, "/bataille/avancer?id=" + N(identifiant) + "&pas=" + N(pas), Bataille);
        }
        // `role` : celui du joueur, « assaillant » ou « defenseur » ; `cellule` : le bourg, sa capitale sinon.
        public Lecture<MontageLu> MonterUneBataille(int hommes, int adversaires, string role = null, long? cellule = null) => service.Demander(HttpMethod.Post, "/epreuve/bataille?hommes=" + N(hommes) + "&adversaires=" + N(adversaires) + Suite(role, cellule), Montage);
        public Lecture<MontageLu> MonterUnSiege(int assaillants, int jours, string role = null, long? cellule = null, int? defenseurs = null) => service.Demander(HttpMethod.Post, "/epreuve/siege?assaillants=" + N(assaillants) + "&jours=" + N(jours) + Suite(role, cellule) + (defenseurs is int d ? "&defenseurs=" + N(d) : ""), Montage);
        static string Suite(string role, long? cellule) => (role == null ? "" : "&role=" + Uri.EscapeDataString(role)) + (cellule is long c ? "&cell=" + N(c) : "");
        public static Lecture<BatailleLue> Relire(string json) => Champs.Relire(json, "bataille : ", Bataille);

        static MontageLu Montage(Dictionary<string, object> r) => new MontageLu { CellId = ServiceLocal.Entier(r, "cell_id", 0), Armee = ServiceLocal.Entier(r, "armee", 0), Tick = ServiceLocal.Entier(r, "tick", 0), Ennemie = Texte(r, "ennemie") };

        // --- Lire ----------------------------------------------------------------------------------------------------------------------------------

        static float F(Dictionary<string, object> o, string chemin) => (float)Nombre(o, chemin);
        static int E(Dictionary<string, object> o, string chemin, long min = 0) => (int)ServiceLocal.Entier(o, chemin, min);
        static int EntierOuRien(Dictionary<string, object> o, string chemin) => Nul(o, chemin) ? EtatDeTroupe.RIEN : E(o, chemin);
        static Vector2 Point(object v, string chemin) => v is List<object> l && l.Count == 2 && l[0] is double x && l[1] is double y ? new Vector2((float)x, (float)y) : throw ServiceLocal.Refus(chemin, "deux nombres [x, y]", v);
        static Vector2 Point(Dictionary<string, object> o, string chemin) => Point(ServiceLocal.Valeur(o, chemin), chemin);
        static Vector2? PointOuRien(Dictionary<string, object> o, string chemin) => Nul(o, chemin) ? (Vector2?)null : Point(o, chemin);
        static Vector2[] Points(Dictionary<string, object> o, string chemin) => Liste(o, chemin).Select(p => Point(p, chemin)).ToArray();
        static int Rang(Dictionary<string, object> o, string chemin, string[] noms) { string t = Texte(o, chemin); int i = Array.IndexOf(noms, t); return i >= 0 ? i : throw ServiceLocal.Refus(chemin, string.Join(", ", noms), t); }

        static BatailleLue Bataille(Dictionary<string, object> r)
        {
            var b = new BatailleLue
            {
                Identifiant = ServiceLocal.Entier(r, "identifiant", 0), Tick = ServiceLocal.Entier(r, "tick", 0), CellId = ServiceLocal.Entier(r, "cell_id", 0), Rang = ServiceLocal.Entier(r, "rang", 0), Guerre = ServiceLocal.Entier(r, "guerre", 0), Date = ServiceLocal.Date(r),
                Etat = Texte(r, "etat"), PasS = F(r, "pas_s"), DureeMaximaleS = F(r, "duree_maximale_s"), Pas = E(r, "pas"), Champ = Champ(Objet(r, "champ")),
                Camps = Objets(r, "camps").Select(c => Camp(c.objet, c.chemin)).ToArray(), Troupes = Objets(r, "troupes").Select(t => Troupe(t.objet, t.chemin)).ToArray(),
            };
            if (b.PasS <= 0) throw ServiceLocal.Refus("pas_s", "une durée > 0", b.PasS); if (b.Camps.Length != 2) throw ServiceLocal.Refus("camps", "deux camps", (double)b.Camps.Length);
            // Le rang d'une troupe dans la liste est son identifiant : les photographies la retrouvent sans la chercher.
            for (int i = 0; i < b.Troupes.Length; i++) if (b.Troupes[i].Identifiant != i || b.Troupes[i].Camp > 1) throw new ServiceLocal.Refusee("clé troupes[" + i + "] : la troupe " + i + " d'un des deux camps attendue");
            bool place = b.Champ.Place != null; if (place) { const string A = "assaut."; var a = Objet(r, "assaut"); b.Moyens = new MoyensDAssaut { Camp = E(a, A + "camp"), Cote = E(a, A + "cote"), Echelles = E(a, A + "echelles"), Beliers = E(a, A + "beliers"), CoeurATenirS = F(a, A + "coeur_a_tenir_s"), TirTousLesPas = E(a, A + "machine_tire_tous_les_pas", 1), Machines = Lots(a, A + "machines").ToArray() }; foreach (var (cle, pan) in new[] { ("assaut.camp", b.Moyens.Camp), ("assaut.cote", b.Moyens.Cote) }) if (pan >= b.Champ.Place.Pans.Length) throw ServiceLocal.Refus(cle, "le rang d'un pan", (double)pan); if (b.Moyens.Machines.Any(m => m >= b.Champ.Place.Pans.Length)) throw ServiceLocal.Refus("assaut.machines", "le rang d'un pan", (double)b.Moyens.Machines.Max()); }
            b.Deroulement = Objets(r, "deroulement").Select(p => Pas(p.objet, p.chemin, b.Troupes.Length, place)).ToList();
            b.Ordres = Objets(r, "ordres").Select(o => Ordre(o.objet, o.chemin)).ToList();
            if (!Nul(r, "issue")) { var i = Objet(r, "issue"); b.Issue = new IssueDeBataille { Vainqueur = EntierOuRien(i, "issue.vainqueur"), Regle = Texte(i, "issue.regle"), Pas = E(i, "issue.pas") }; } return b;
        }

        static ChampDeCombat Champ(Dictionary<string, object> r)
        {
            var c = new ChampDeCombat { Largeur = F(r, "champ.largeur_m"), Profondeur = F(r, "champ.profondeur_m"), PasM = F(r, "champ.pas_m"), Colonnes = E(r, "champ.colonnes", 2), Lignes = E(r, "champ.lignes", 2), Altitudes = Nombres(r, "champ.altitudes_m").Select(a => (float)a).ToArray(), Saison = Texte(r, "champ.saison"), Sol = Texte(r, "champ.sol"), Relief = Texte(r, "champ.relief") };
            if (c.Altitudes.Length != c.Colonnes * c.Lignes) throw ServiceLocal.Refus("champ.altitudes_m", c.Colonnes * c.Lignes + " altitudes", (double)c.Altitudes.Length);
            c.Collines = Objets(r, "champ.collines").Select(k => new RondDuChamp(new Vector2(F(k.objet, k.chemin + ".x_m"), F(k.objet, k.chemin + ".y_m")), F(k.objet, k.chemin + ".rayon_m"), F(k.objet, k.chemin + ".hauteur_m"))).ToArray();
            c.Bois = Objets(r, "champ.bois").Select(k => new RondDuChamp(new Vector2(F(k.objet, k.chemin + ".x_m"), F(k.objet, k.chemin + ".y_m")), F(k.objet, k.chemin + ".rayon_m"), 0)).ToArray();
            if (!Nul(r, "champ.eau")) { var eau = Objet(r, "champ.eau"); c.LargeurDeLEau = F(eau, "champ.eau.largeur_m"); c.Eau = Points(eau, "champ.eau.points"); }
            // Une bataille en rase campagne n'a pas de place : la clé n'y est pas.
            if (r.TryGetValue("place", out object v)) c.Place = Place(v as Dictionary<string, object> ?? throw ServiceLocal.Refus("champ.place", "un objet", v)); return c;
        }

        static PlaceAssaillie Place(Dictionary<string, object> r)
        {
            const string P = "champ.place."; var p = new PlaceAssaillie { Nom = TexteOuNul(r, P + "nom"), Dessinee = Vrai(r, P + "dessinee"), Muree = Vrai(r, P + "muree"), Habitants = ServiceLocal.Entier(r, P + "habitants", 0), Contour = Points(r, P + "contour"), Coeur = Point(r, P + "coeur"), Refuge = Point(r, P + "refuge") };
            p.Pans = Objets(r, P + "pans").Select(o => new PanDePlace { Rang = E(o.objet, o.chemin + ".pan"), A = Point(o.objet, o.chemin + ".a"), B = Point(o.objet, o.chemin + ".b"), Tours = E(o.objet, o.chemin + ".tours"), Abordable = Vrai(o.objet, o.chemin + ".abordable") }).ToArray();
            p.Portes = Objets(r, P + "portes").Select(o => new PorteDePlace { Rang = E(o.objet, o.chemin + ".porte"), Point = new Vector2(F(o.objet, o.chemin + ".x_m"), F(o.objet, o.chemin + ".y_m")), Face = Point(o.objet, o.chemin + ".face"), Nom = TexteOuNul(o.objet, o.chemin + ".nom"), Tour = Vrai(o.objet, o.chemin + ".tour"), Chateau = Vrai(o.objet, o.chemin + ".chateau") }).ToArray();
            p.Voies = Objets(r, P + "voies").Select(o => new VoieDePlace { Rang = E(o.objet, o.chemin + ".voie"), Genre = (GenreDeVoie)Rang(o.objet, o.chemin + ".genre", VOIES), Largeur = F(o.objet, o.chemin + ".largeur_m"), Points = Points(o.objet, o.chemin + ".points") }).ToArray();
            for (int i = 0; i < p.Pans.Length; i++) if (p.Pans[i].Rang != i) throw ServiceLocal.Refus(P + "pans[" + i + "].pan", i.ToString(), (double)p.Pans[i].Rang);
            for (int i = 0; i < p.Portes.Length; i++) if (p.Portes[i].Rang != i) throw ServiceLocal.Refus(P + "portes[" + i + "].porte", i.ToString(), (double)p.Portes[i].Rang);
            for (int i = 0; i < p.Voies.Length; i++) if (p.Voies[i].Rang != i) throw ServiceLocal.Refus(P + "voies[" + i + "].voie", i.ToString(), (double)p.Voies[i].Rang);
            if (p.Dessinee) p.Lots = Lots(r, P + "maisons").ToArray(); else p.Maisons = Liste(r, P + "maisons").Select(Maison).ToArray(); p.Degats = Degats(r, P + "degats"); return p;
        }
        static MaisonTracee Maison(object v)
        {
            if (!(v is List<object> l) || l.Count != 7 || l.Any(x => !(x is double))) throw ServiceLocal.Refus("champ.place.maisons", "[x, y, ux, uy, façade, profondeur, étages]", v); float D(int i) => (float)(double)l[i]; return new MaisonTracee(new Vector2(D(0), D(1)), new Vector2(D(2), D(3)), D(4), D(5), (int)D(6));
        }
        static DegatDePlace[] Degats(Dictionary<string, object> r, string chemin) => Liste(r, chemin).Select(v => v is List<object> l && l.Count == 3 && l[0] is string genre && (genre == DegatDePlace.PAN || genre == DegatDePlace.PORTE) && l[1] is double rang && l[2] is double reste ? new DegatDePlace(genre == DegatDePlace.PAN, (int)rang, (float)reste) : throw ServiceLocal.Refus(chemin, "[genre, rang, reste]", v)).ToArray();

        static CampDeBataille Camp(Dictionary<string, object> r, string c)
        {
            var chef = Objet(r, c + ".chef"); var b = Objet(r, c + ".bilan");
            return new CampDeBataille
            {
                Numero = E(r, c + ".camp"), Role = Texte(r, c + ".role"), Maison = Texte(r, c + ".maison"), Commande = Texte(r, c + ".commande"), Hommes = E(r, c + ".hommes"), Pietons = E(r, c + ".pietons"), Tireurs = E(r, c + ".tireurs"), Cavaliers = E(r, c + ".cavaliers"), Armees = Lots(r, c + ".armees").Select(a => (long)a).ToArray(),
                Guerre = Nombre(chef, c + ".chef.guerre"), Chef = TexteOuNul(chef, c + ".chef.personnage"), Bilan = new BilanDeCamp { Morts = E(b, c + ".bilan.morts"), Blesses = E(b, c + ".bilan.blesses"), Fuyards = E(b, c + ".bilan.fuyards"), Restent = E(b, c + ".bilan.restent") },
            };
        }

        static TroupeDeBataille Troupe(Dictionary<string, object> r, string c)
        {
            var arme = (ArmeDeTroupe)Rang(r, c + ".arme", ARMES); return new TroupeDeBataille { Identifiant = E(r, c + ".identifiant"), Camp = E(r, c + ".camp"), Armee = ServiceLocal.Entier(r, c + ".armee", -1), Arme = arme, Origine = r.ContainsKey("origine") ? (ArmeDeTroupe)Rang(r, c + ".origine", ARMES) : arme, HommesAuDepart = E(r, c + ".hommes_au_depart", 1), Files = E(r, c + ".files", 1), Espacement = F(r, c + ".espacement_m"), EcartDesRangs = F(r, c + ".ecart_des_rangs_m"), Portee = F(r, c + ".portee_m") };
        }

        static PasDeBataille Pas(Dictionary<string, object> r, string c, int troupes, bool place)
        {
            var p = new PasDeBataille { Pas = E(r, c + ".pas"), Troupes = Objets(r, c + ".troupes").Select(t => Etat(t.objet, t.chemin, place)).ToArray(), Faits = Objets(r, c + ".faits").Select(f => new FaitDeBataille(Texte(f.objet, f.chemin + ".genre"), EntierOuRien(f.objet, f.chemin + ".troupe"), EntierOuRien(f.objet, f.chemin + ".cible"), E(f.objet, f.chemin + ".hommes"))).ToArray() };
            if (p.Troupes.Length != troupes) throw ServiceLocal.Refus(c + ".troupes", troupes + " troupes", (double)p.Troupes.Length); for (int i = 0; i < troupes; i++) if (p.Troupes[i].Troupe != i) throw ServiceLocal.Refus(c + ".troupes[" + i + "].troupe", i.ToString(), (double)p.Troupes[i].Troupe);
            if (place) { var o = Objet(r, c + ".place"); p.Place = new EtatDePlace { Degats = Degats(o, c + ".place.degats"), Ouvertes = Lots(o, c + ".place.ouvertes").ToArray(), Echelles = E(o, c + ".place.echelles"), Brulees = E(o, c + ".place.brulees"), CoeurTenuS = F(o, c + ".place.coeur_tenu_s") }; } return p;
        }

        static EtatDeTroupe Etat(Dictionary<string, object> r, string c, bool place)
        {
            var e = new EtatDeTroupe
            {
                Troupe = E(r, c + ".troupe"), Place = new Vector2(F(r, c + ".x_m"), F(r, c + ".y_m")), Face = Point(r, c + ".face"), Front = F(r, c + ".front_m"), Profondeur = F(r, c + ".profondeur_m"), Hommes = E(r, c + ".hommes"), Morts = E(r, c + ".morts"), Blesses = E(r, c + ".blesses"), Fuyards = E(r, c + ".fuyards"),
                Peur = F(r, c + ".peur"), Fatigue = F(r, c + ".fatigue"), Traits = F(r, c + ".traits"), Attitude = (Attitude)Rang(r, c + ".attitude", ATTITUDES), Cible = EntierOuRien(r, c + ".cible"), Voie = EtatDeTroupe.RIEN, Pan = EtatDeTroupe.RIEN,
            };
            if (place) { e.Lieu = (LieuDeTroupe)Rang(r, c + ".lieu", LIEUX); e.Voie = EntierOuRien(r, c + ".voie"); e.Pan = EntierOuRien(r, c + ".pan"); e.Echelles = E(r, c + ".echelles"); e.Franchis = E(r, c + ".franchis"); } return e;
        }

        static OrdreInscrit Ordre(Dictionary<string, object> r, string c) => new OrdreInscrit
        {
            Pas = E(r, c + ".pas"), Camp = E(r, c + ".camp"), DuJoueur = Texte(r, c + ".de") == CampDeBataille.JOUEUR, Troupe = E(r, c + ".troupe"), Ordre = Texte(r, c + ".ordre"), Vers = Nul(r, c + ".x_m") || Nul(r, c + ".y_m") ? (Vector2?)null : new Vector2(F(r, c + ".x_m"), F(r, c + ".y_m")),
            Face = PointOuRien(r, c + ".face"), Front = Nul(r, c + ".front_m") ? (float?)null : F(r, c + ".front_m"), Cible = EntierOuRien(r, c + ".cible"),
        };
    }
}
