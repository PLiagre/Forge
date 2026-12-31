using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Ce qu'un chiffre veut dire, tel que le monde le dit : la couleur est à l'écran.
    public enum TonServi { Normal, Bon, Mauvais, Attention, Sourd, Titre }
    // Ce qu'une section aligne : des lignes, le grand chiffre d'une page, un réglage dont une seule rangée vaut, ou un arbre où chaque rangée a sa place.
    public enum FormeServie { Liste, Mesure, Reglage, Arbre }

    // Où mène un clic : une autre page servie (`Quoi`, et son `Sujet`), une terre (son `cell_id`), la paix à composer avec une maison, une décision (sa clé), un volet du cabinet.
    public sealed class Destination
    {
        public const string PAGE = "page", TERRE = "terre", PAIX = "paix", DECISION = "decision", VOLET = "volet", ARMEES = "armees", DIPLOMATIE = "diplomatie", GOUVERNEMENT = "gouvernement";
        public string Ou, Quoi, Sujet;
    }
    // Une ligne d'une infobulle ; sans valeur, elle est un intertitre.
    public sealed class LigneServie { public string Libelle, Valeur; public TonServi Ton; }
    public sealed class BulleServie { public string Titre, Phrase; public List<LigneServie> Lignes = new List<LigneServie>(); }
    // Une case d'une rangée : une icône, un texte, ou les deux.
    public sealed class CaseServie { public string Icone, Texte; public TonServi Ton; }
    // Un geste offert : l'intention à déposer telle quelle, ou l'endroit où il mène. `Nom` : ce que redit le reçu ; `Libelle` : ce qui s'écrit sur le bouton, nul quand l'icône est
    // seule ; `Refus` : ce qui l'empêche ; `Engage` : il se confirme.
    public sealed class GesteServi { public string Nom, Icone, Libelle, Refus, Intention; public bool Engage; public Destination Vers; public BulleServie Bulle; }
    // Où se pose une rangée dans un arbre, et les clés de celles dont elle descend, toutes sur une ligne au-dessus.
    public sealed class PlaceServie { public int Colonne, Ligne; public List<string> Apres = new List<string>(); }
    // Une rangée. `Cle` ne change pas tant que la chose dure ; `Ecu` : la clé du pays dont elle porte les armes ; `Part` : ce qui est rempli de sa jauge ; `Agir` : ce que fait un clic.
    public sealed class RangeeServie
    {
        public string Cle, Icone, Ecu, Nom; public TonServi Ton; public double? Part; public bool Choisie; public BulleServie Bulle; public Destination Vers; public GesteServi Agir; public PlaceServie Place;
        public List<CaseServie> Cases = new List<CaseServie>(); public List<GesteServi> Gestes = new List<GesteServi>();
    }
    // Une section. `Droite` : ce que ses valeurs mesurent ; `Vide` : ce qu'elle dit sans rangée.
    public sealed class SectionServie { public string Titre, Droite, Vide; public FormeServie Forme; public List<RangeeServie> Rangees = new List<RangeeServie>(); public List<GesteServi> Gestes = new List<GesteServi>(); }

    // Une page du pays, écrite par le monde (`sim/pages.py`) : l'écran la dessine sans décider un nombre, un ton ni un refus. `PAYS` et `INTRIGUER` regardent un autre pays, `VASSAL` un vassal du joueur, `PERSONNE` quelqu'un ; les autres, sa maison à lui.
    // `Ecu` : le pays dont elle porte les armes, nul quand elle ne regarde personne.
    public sealed class PageServie
    {
        public const string AFFAIRES = "affaires", BANDEAU = "bandeau", COMMERCE = "commerce", CONSEIL = "conseil", DETTES = "dettes", EGLISE = "eglise", EMPIRE = "empire", FAMILLE = "famille", INTRIGUE = "intrigue", INTRIGUER = "intriguer", LOIS = "lois", MISSIONS = "missions", ORDRES = "ordres", PAYS = "pays", PAYS_DU_MONDE = "pays_du_monde", PERSONNE = "personne", TRESOR = "tresor", VASSAL = "vassal", VASSAUX = "vassaux";
        public string Maison, Nom, Sujet, Titre, Icone, Ecu; public long Tick; public DateDuMonde Date; public List<SectionServie> Sections = new List<SectionServie>();
        // La rangée de cette clé ; nulle si la page n'en a pas.
        public RangeeServie Rangee(string cle) => Sections.SelectMany(s => s.Rangees).FirstOrDefault(r => r.Cle == cle);
    }

    // Une réponse offerte, et ce qu'elle change.
    public sealed class ChoixServi { public GesteServi Geste; public List<CaseServie> Cases = new List<CaseServie>(); }
    // Ce que le pays doit trancher. `Cle` ne change pas tant que la question se pose ; `Jours` : ce qui reste pour répondre ; `Sinon` : ce qui se fait sans réponse, nul quand rien ne se fait.
    public sealed class DecisionServie { public string Cle, Titre, Icone, Ecu, Dit, Sinon; public long Jours; public List<RangeeServie> Rangees = new List<RangeeServie>(); public List<ChoixServi> Choix = new List<ChoixServi>(); }
    // Toutes les décisions d'une maison, la plus pressée d'abord.
    public sealed class DecisionsLues { public string Maison; public long Tick; public DateDuMonde Date; public List<DecisionServie> Decisions = new List<DecisionServie>(); public DecisionServie De(string cle) => Decisions.FirstOrDefault(d => d.Cle == cle); }

    // Lit GET /page et GET /decisions. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientPage : IDisposable
    {
        static readonly Dictionary<string, TonServi> TONS = new Dictionary<string, TonServi> { ["normal"] = TonServi.Normal, ["bon"] = TonServi.Bon, ["mauvais"] = TonServi.Mauvais, ["attention"] = TonServi.Attention, ["sourd"] = TonServi.Sourd, ["titre"] = TonServi.Titre };
        static readonly Dictionary<string, FormeServie> FORMES = new Dictionary<string, FormeServie> { ["liste"] = FormeServie.Liste, ["mesure"] = FormeServie.Mesure, ["reglage"] = FormeServie.Reglage, ["arbre"] = FormeServie.Arbre };
        static readonly HashSet<string> OU = new HashSet<string> { Destination.PAGE, Destination.TERRE, Destination.PAIX, Destination.DECISION, Destination.VOLET }, VOLETS = new HashSet<string> { Destination.ARMEES, Destination.DIPLOMATIE, Destination.GOUVERNEMENT };
        const string PAGES = "page : ", DECISIONS = "décisions : ";
        readonly ServiceLocal pages, decisions;
        public ClientPage(int port, TimeSpan delai) { pages = new ServiceLocal(port, delai, PAGES); decisions = new ServiceLocal(port, delai, DECISIONS); }
        public void Dispose() { pages.Dispose(); decisions.Dispose(); }

        // `sujet` : ce que la page regarde, quand elle en regarde un (`pays` lit la maison d'un autre pays).
        public Lecture<PageServie> Lire(string maison, string nom, string sujet = null) => pages.Demander(HttpMethod.Get, "/page?maison=" + Uri.EscapeDataString(maison) + "&nom=" + Uri.EscapeDataString(nom) + (sujet == null ? "" : "&sujet=" + Uri.EscapeDataString(sujet)), r => Page(r, maison, nom, sujet));
        public Lecture<DecisionsLues> LireDecisions(string maison) => decisions.Demander(HttpMethod.Get, "/decisions?maison=" + Uri.EscapeDataString(maison), r => Decisions(r, maison));
        public static Lecture<PageServie> Relire(string json, string maison, string nom, string sujet = null) => Champs.Relire(json, PAGES, r => Page(r, maison, nom, sujet));
        public static Lecture<DecisionsLues> RelireDecisions(string json, string maison) => Champs.Relire(json, DECISIONS, r => Decisions(r, maison));

        static PageServie Page(Dictionary<string, object> r, string maison, string nom, string sujet)
        {
            var p = new PageServie { Maison = Texte(r, "maison"), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r), Nom = Texte(r, "page"), Sujet = TexteOuNul(r, "sujet"), Titre = Texte(r, "titre"), Icone = Texte(r, "icone"), Ecu = TexteOuNul(r, "ecu") };
            if (p.Maison != maison) throw ServiceLocal.Refus("maison", "la maison demandée", p.Maison); if (p.Nom != nom) throw ServiceLocal.Refus("page", "la page demandée", p.Nom); if (p.Sujet != sujet) throw ServiceLocal.Refus("sujet", "le sujet demandé", p.Sujet);
            foreach (var (o, c) in Objets(r, "sections"))
            {
                var s = new SectionServie { Titre = TexteOuNul(o, c + ".titre"), Droite = TexteOuNul(o, c + ".droite"), Vide = TexteOuNul(o, c + ".vide"), Forme = Un(FORMES, o, c + ".forme"), Rangees = Rangees(o, c + ".rangees"), Gestes = Gestes(o, c + ".gestes") };
                if (s.Rangees.Count == 0 && s.Vide == null && s.Gestes.Count == 0) throw ServiceLocal.Refus(c + ".vide", "ce que dit une section sans rangée", null); if (s.Forme == FormeServie.Arbre) Planter(s, c); p.Sections.Add(s);
            }
            return p;
        }

        // Dans un arbre, chaque rangée a une place à elle, sous toutes celles dont elle descend.
        static void Planter(SectionServie s, string chemin)
        {
            var places = new HashSet<(int, int)>(); for (int i = 0; i < s.Rangees.Count; i++)
            {
                var r = s.Rangees[i]; string c = chemin + ".rangees[" + i + "].place"; if (r.Place == null) throw ServiceLocal.Refus(c, "une place dans l'arbre", null); if (!places.Add((r.Place.Colonne, r.Place.Ligne))) throw ServiceLocal.Refus(c, "une place à elle", r.Cle);
                foreach (string avant in r.Place.Apres) if (!(s.Rangees.FirstOrDefault(x => x.Cle == avant)?.Place is PlaceServie p) || p.Ligne >= r.Place.Ligne) throw ServiceLocal.Refus(c + ".apres", "des rangées de l'arbre, sur une ligne au-dessus", avant);
            }
        }

        static DecisionsLues Decisions(Dictionary<string, object> r, string maison)
        {
            var lues = new DecisionsLues { Maison = Texte(r, "maison"), Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r) }; if (lues.Maison != maison) throw ServiceLocal.Refus("maison", "la maison demandée", lues.Maison);
            foreach (var (o, c) in Objets(r, "decisions"))
            {
                var d = new DecisionServie { Cle = Texte(o, c + ".cle"), Titre = Texte(o, c + ".titre"), Icone = Texte(o, c + ".icone"), Ecu = TexteOuNul(o, c + ".ecu"), Dit = Texte(o, c + ".dit"), Jours = ServiceLocal.Entier(o, c + ".jours", 0), Sinon = TexteOuNul(o, c + ".sinon"), Rangees = Rangees(o, c + ".rangees") };
                foreach (var (x, p) in Objets(o, c + ".choix")) d.Choix.Add(new ChoixServi { Geste = Geste(Objet(x, p + ".geste"), p + ".geste"), Cases = Cases(x, p + ".cases") });
                if (d.Choix.Count == 0) throw ServiceLocal.Refus(c + ".choix", "au moins un choix", 0d); lues.Decisions.Add(d);
            }
            return lues;
        }

        // --- Les pièces ----------------------------------------------------------------------------------------------------------------------------

        static List<RangeeServie> Rangees(Dictionary<string, object> r, string chemin)
        {
            var toutes = new List<RangeeServie>(); foreach (var (o, c) in Objets(r, chemin))
                toutes.Add(new RangeeServie
                {
                    Cle = Texte(o, c + ".cle"), Icone = TexteOuNul(o, c + ".icone"), Ecu = TexteOuNul(o, c + ".ecu"), Nom = Texte(o, c + ".nom"), Ton = Un(TONS, o, c + ".ton"), Part = Nul(o, c + ".part") ? (double?)null : Part(o, c + ".part"), Choisie = Vrai(o, c + ".choisie"), Bulle = Bulle(o, c + ".bulle"),
                    Vers = Vers(o, c + ".vers"), Agir = Nul(o, c + ".agir") ? null : Geste(Objet(o, c + ".agir"), c + ".agir"), Cases = Cases(o, c + ".cases"), Gestes = Gestes(o, c + ".gestes"), Place = Nul(o, c + ".place") ? null : Place(Objet(o, c + ".place"), c + ".place"),
                });
            return toutes;
        }
        static PlaceServie Place(Dictionary<string, object> o, string c) => new PlaceServie { Colonne = (int)ServiceLocal.Entier(o, c + ".colonne", 0), Ligne = (int)ServiceLocal.Entier(o, c + ".ligne", 0), Apres = Textes(o, c + ".apres") };
        static List<CaseServie> Cases(Dictionary<string, object> r, string chemin)
        {
            var toutes = new List<CaseServie>(); foreach (var (o, c) in Objets(r, chemin)) { var x = new CaseServie { Icone = TexteOuNul(o, c + ".icone"), Texte = TexteOuNul(o, c + ".texte"), Ton = Un(TONS, o, c + ".ton") }; if (x.Icone == null && x.Texte == null) throw ServiceLocal.Refus(c + ".texte", "une icône ou un texte", null); toutes.Add(x); } return toutes;
        }
        static List<GesteServi> Gestes(Dictionary<string, object> r, string chemin) => Objets(r, chemin).Select(g => Geste(g.objet, g.chemin)).ToList();
        static GesteServi Geste(Dictionary<string, object> o, string c)
        {
            var g = new GesteServi { Nom = Texte(o, c + ".nom"), Icone = Texte(o, c + ".icone"), Libelle = TexteOuNul(o, c + ".libelle"), Refus = TexteOuNul(o, c + ".refus"), Engage = Vrai(o, c + ".engage"), Intention = TexteOuNul(o, c + ".intention"), Vers = Vers(o, c + ".vers"), Bulle = Bulle(o, c + ".bulle") };
            return (g.Intention == null) != (g.Vers == null) ? g : throw ServiceLocal.Refus(c + ".intention", "une intention ou une destination", g.Intention);
        }
        internal static BulleServie Bulle(Dictionary<string, object> r, string chemin)
        {
            var o = Objet(r, chemin); var b = new BulleServie { Titre = Texte(o, chemin + ".titre"), Phrase = TexteOuNul(o, chemin + ".phrase") }; foreach (var (l, c) in Objets(o, chemin + ".lignes")) b.Lignes.Add(new LigneServie { Libelle = Texte(l, c + ".libelle"), Valeur = TexteOuNul(l, c + ".valeur"), Ton = Un(TONS, l, c + ".ton") }); return b;
        }
        // Nulle quand rien ne mène ailleurs.
        internal static Destination Vers(Dictionary<string, object> r, string chemin)
        {
            if (Nul(r, chemin)) return null; var o = Objet(r, chemin); var v = new Destination { Ou = Texte(o, chemin + ".ou"), Quoi = Texte(o, chemin + ".quoi"), Sujet = TexteOuNul(o, chemin + ".sujet") };
            if (!OU.Contains(v.Ou)) throw ServiceLocal.Refus(chemin + ".ou", string.Join(", ", OU), v.Ou); if (v.Ou == Destination.TERRE && !long.TryParse(v.Quoi, out _)) throw ServiceLocal.Refus(chemin + ".quoi", "un cell_id", v.Quoi);
            return v.Ou != Destination.VOLET || VOLETS.Contains(v.Quoi) ? v : throw ServiceLocal.Refus(chemin + ".quoi", string.Join(", ", VOLETS), v.Quoi);
        }
        static T Un<T>(Dictionary<string, T> connus, Dictionary<string, object> o, string chemin) { string s = Texte(o, chemin); return connus.TryGetValue(s, out var v) ? v : throw ServiceLocal.Refus(chemin, string.Join(", ", connus.Keys), s); }
    }
}
