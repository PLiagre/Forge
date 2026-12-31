using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading;
using Forge.Pont;

namespace Forge.Interface.Editor
{
    // Une partie entière telle que le vrai service la rend (`jeu/sim/tests/test_partie_servie.py` prouve que ces réponses sont les siennes), relue par les
    // clients et donnée aux écrans : la galerie les photographie, les tests les jugent, sans service. La Savoie y est en guerre, une place assiégée, huit
    // décisions à prendre (une guerre reçue, un appel aux armes, un mariage, une paix, une famine, une requête, une terre offerte, un vassal révolté), une dette et une terre en gage, deux chantiers ouverts dont un arrêté.
    public static class PartieFigee
    {
        // `MILAN` est le pays dont la page est figée, `MOUDON` le vassal, révolté, `BONNE` la sœur du comte, à marier.
        public const string SAVOIE = "grande-12", FRANCE = "grande-3", MILAN = "grande-10", MOUDON = "plausible-10445-5", BONNE = "personne-bonne-savoie"; public const long CHAMBERY = 10433;
        const string DOSSIER = "Assets/ForgeLocal3D/Pont/Tests/";
        public static Dictionary<string, object> Document(string fichier) => LecteurJson.LireObjet(File.ReadAllText(DOSSIER + fichier + ".json"));

        // Récrit ce que le lecteur a lu : un test change une clé, et la redonne au client.
        public static string Ecrire(object v) => v == null ? "null" : v is string s ? Citer(s) : v is bool b ? (b ? "true" : "false") : v is double d ? d.ToString("R", CultureInfo.InvariantCulture)
            : v is List<object> l ? "[" + string.Join(",", l.Select(Ecrire)) + "]" : "{" + string.Join(",", ((Dictionary<string, object>)v).Select(p => Citer(p.Key) + ":" + Ecrire(p.Value))) + "}";
        static string Citer(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\n", "\\n") + "\"";
        static T Lu<T>(Lecture<T> lecture) where T : class => lecture.Presente ? lecture.Donnees : throw new InvalidOperationException(lecture.Absence);

        // Une partie que personne n'a encore commencée : le monde est là, aucun pays n'est pris.
        public static LecturePartie SansPays()
        {
            var jour = Lu(ClientGuerre.RelireTerres(File.ReadAllText(DOSSIER + "terres-graine0-europe.json"))); return new LecturePartie(() => Forge.Pont.Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(jour.Tick, jour.Date, 1, new[] { new CelluleDuMonde(CHAMBERY, 12, -1, -1) }), null)),
                id => throw new InvalidOperationException("aucune maison à lire"), () => ClientJouables.Relire(File.ReadAllText(DOSSIER + "jouables-graine0-europe.json")), id => RecuIntention.AccepteeAu(jour.Tick), id => throw new InvalidOperationException("aucuns comptes à lire"));
        }
        // Les terres d'une maison avec ses vassaux, telles que l'accueil les demande.
        public static Lecture<TerresDuPays> Terres(string maison) => ClientPays.RelireTerres(Ecrire(Document("partie-savoie")["pays"]), maison);
        // Le plan d'un bourg, rendu à cette cellule.
        public static DocumentDuMonde Plan(long cellule) { var d = Document("plan-biskra-graine0-tick0"); d["cell_id"] = (double)cellule; ((Dictionary<string, object>)d["base"])["cell_id"] = (double)cellule; return new DocumentDuMonde(Ecrire(d)); }

        // La lecture de cette partie, prête à passer (`Lire`). `changer` retouche le document avant : une autre jauge, une alerte de moins.
        public static LecturePartie Lecture(Action<Dictionary<string, object>> changer = null, Dictionary<string, object> alertes = null, FluxDeMaison flux = null, Func<string, RecuIntention> choisir = null)
        {
            var d = Document("partie-savoie"); changer?.Invoke(d); string J(string cle) => Ecrire(d[cle]); var pays = Lu(ClientPays.RelireTerres(J("pays"), SAVOIE)); var comptes = Lu(ClientMaison.RelireComptes(J("maison"), SAVOIE));
            if (flux != null) comptes = new ComptesDeMaison(comptes.Maison, comptes.Suzerain, comptes.Part, comptes.Grenier.ToDictionary(p => p.Key, p => p.Value), flux, comptes.Tick);
            return new LecturePartie(() => Forge.Pont.Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(pays.Tick, pays.Date, 1, new[] { new CelluleDuMonde(CHAMBERY, 12, -1, -1) }), SAVOIE)), id => Forge.Pont.Lecture<MaisonLue>.De(comptes.Maison),
                () => ClientJouables.Relire(File.ReadAllText(DOSSIER + "jouables-graine0-europe.json")), choisir ?? (id => RecuIntention.AccepteeAu(pays.Tick)), id => Forge.Pont.Lecture<ComptesDeMaison>.De(comptes), id => ClientPays.Relire(J("pays"), id), id => ClientPays.RelireTerres(J("pays"), id), id => ClientPays.RelireGestes(J("pays"), id),
                id => ClientGuerre.RelireOrdres(J("ordres"), id), id => ClientAlertes.Relire(alertes == null ? J("alertes") : Ecrire(alertes), id), cellule => ClientTemps.Relire(J("temps")), id => ClientRegistre.Relire(J("registre"), id), id => ClientPage.RelireDecisions(J("decisions"), id), () => ClientAffaires.Relire(J("guerres")), Armes) { Service = Service((nom, sujet) => PageDe(d, nom, sujet)) };
        }
        // Ce que le service répond aux écrans qui l'interrogent : ses pages. Il accepte tout ordre, et n'a rien figé d'autre.
        public static ServiceDesEcrans Service(Func<string, string, Lecture<PageServie>> page)
        {
            const string RIEN = "rien de figé"; return new ServiceDesEcrans { Page = (_, nom, sujet) => page(nom, sujet), Deposer = _ => RecuIntention.AccepteeAu(0), Entrer = _ => true, Lieu = _ => Forge.Pont.Lecture<LieuDeBataille>.Absent(RIEN), Maison = _ => Forge.Pont.Lecture<MaisonLue>.Absent(RIEN), Achever = _ => Forge.Pont.Lecture<BatailleLue>.Absent(RIEN), Reparation = (_, __) => Forge.Pont.Lecture<DevisDeChantier>.Absent(RIEN) };
        }
        // Une page que le monde a écrite pour cette partie, par son nom et ce qu'elle regarde. Celles que personne n'a retouchées ne se relisent pas.
        public static Lecture<PageServie> PageDe(Dictionary<string, object> d, string nom, string sujet) => d.TryGetValue("page_" + nom, out var page) ? ClientPage.Relire(Ecrire(page), SAVOIE, nom, sujet) : Forge.Pont.Lecture<PageServie>.Absent(nom + " : rien de figé");
        static readonly Dictionary<(string, string), Lecture<PageServie>> pages = new Dictionary<(string, string), Lecture<PageServie>>();
        public static Lecture<PageServie> Page(string nom, string sujet = null) => pages.TryGetValue((nom, sujet), out var lue) ? lue : pages[(nom, sujet)] = PageDe(Document("partie-savoie"), nom, sujet);
        // Des gestes qui ne mènent nulle part, mais savent lire ces pages.
        public static MainDuJoueur Main() => new MainDuJoueur { Page = Page };

        // Fait passer la lecture tout de suite : sans jouer, aucun fil principal ne ramasse la suite d'une attente.
        public static LecturePartie Lire(LecturePartie partie)
        {
            var avant = SynchronizationContext.Current; SynchronizationContext.SetSynchronizationContext(null); try { partie.Actualiser().GetAwaiter().GetResult(); } finally { SynchronizationContext.SetSynchronizationContext(avant); } return partie;
        }

        public static TerresDeLaCarte Carte() => Lu(ClientGuerre.RelireTerres(File.ReadAllText(DOSSIER + "terres-graine0-europe.json")));
        public static GuerresLues Armees() => Lu(ClientGuerre.RelireGuerres(Ecrire(Document("partie-savoie")["guerres"])));
        public static Lecture<DevisDePaix> DevisDePaix() => ClientAffaires.RelireLaPaix(Ecrire(Document("partie-savoie")["paix"]));
        public static Lecture<OrdresDeGuerre> Ordres() => ClientGuerre.RelireOrdres(Ecrire(Document("partie-savoie")["ordres"]), SAVOIE);
        // Les armes des pays, telles que le service les rend.
        public static Lecture<ArmesLues> Armes() => ClientArmes.Relire(File.ReadAllText(DOSSIER + "armes.json"));
        // Une province figée : « chambery », « france » (Paris), « vassal » (Bourg-en-Bresse) ou « sans_maison ».
        public static Lecture<ProvinceLue> Province(string nom) { var d = (Dictionary<string, object>)Document("provinces-savoie")[nom]; return ClientProvince.Relire(Ecrire(d), (long)(double)d["cell_id"]); }
        // Les lieux qu'elle nomme et que le registre de la Savoie ne nomme pas.
        public static string NomDuLieu(long cellule, long rang) => cellule == 10322 ? "Paris" : cellule == 10434 ? "Bourg-en-Bresse" : cellule == BatailleFigee.LYON ? "Lyon" : cellule == CHAMBERY ? "Chambéry" : null;
        // Un écran lit hors du fil principal : attend qu'il ait ramassé sa lecture.
        public static void Attendre(Func<bool> pret) { for (int i = 0; i < 400; i++) { if (pret()) return; Thread.Sleep(5); } throw new TimeoutException("la lecture n'arrive pas"); }
        // Tout ce qui s'ouvre de soi-même s'ouvre, l'un après l'autre, et se remet à plus tard ; `afficher` : une image de cet écran. Rend ce qui s'est ouvert, dans l'ordre.
        public static List<string> Remettre(EcranDuPays ecran, Action afficher) { var ouvertes = new List<string>(); for (afficher(); ecran.Fenetre.Ouverte; afficher()) { ouvertes.Add(ecran.Fenetre.Cle); ecran.Fenetre.Fermer(); } return ouvertes; }
        // Des flux d'un mois de jeu : la partie figée, au jour où elle est prise, n'en a encore aucun.
        public static FluxDeMaison Flux => new FluxDeMaison(129400, 3100, 0, 1200, 0, 214, 96, 14800);

        public static EtatDuPays Etat(Action<Dictionary<string, object>> changer = null, Dictionary<string, object> alertes = null)
        {
            var etat = new EtatDuPays { LireLeNom = NomDuLieu }; etat.Lire(Lire(Lecture(changer, alertes, Flux)), Carte(), Armees()); return etat;
        }
    }
}
