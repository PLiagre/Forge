using System;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;

namespace Forge.Interface
{
    public sealed class LecturePartie
    {
        public Lecture<MondeAvecMaisonLu> Monde { get; private set; }
        public Lecture<MaisonLue> Maison { get; private set; }
        // Les comptes de la maison du joueur, lus au même passage que le monde ; leur tick dit s'ils sont du même jour.
        public Lecture<ComptesDeMaison> Comptes { get; private set; }
        // Le pays de la maison du joueur (ses jauges et ses points), lu au même passage ; son tick dit s'il est du même jour que le monde.
        public Lecture<PaysLu> Pays { get; private set; }
        // Le reste de `/pays` (lieux, vassaux, totaux, bâtiments), lu juste après le pays ; son tick dit s'il est du même jour que le monde.
        public Lecture<TerresDuPays> Terres { get; private set; }
        // Les gestes du pays de la maison du joueur (prix, effet, refus), lus juste après les terres ; leur tick dit s'ils sont du même jour que le monde.
        public Lecture<GestesDuPays> Gestes { get; private set; }
        // Le devis des ordres de guerre de la maison du joueur : les hommes qu'elle peut lever et ses armées, lus au même passage.
        public Lecture<OrdresDeGuerre> Ordres { get; private set; }
        // Ce qui réclame l'œil de la maison du joueur, et les nouvelles de son année.
        public Lecture<AlertesLues> Alertes { get; private set; }
        // La saison et le temps qu'il fait sur la terre de son siège ; nul sans maison, ou tant que son siège n'est pas lu.
        public Lecture<TempsLu> Temps { get; private set; }
        // Ses terres, ses vassaux et ses chantiers, une ligne chacun.
        public Lecture<RegistreLu> Registre { get; private set; }
        // Tout ce qu'elle doit trancher, le plus pressé d'abord.
        public Lecture<DecisionsLues> Decisions { get; private set; }
        // Les guerres, les sièges, les trêves et les paix proposées du monde.
        public Lecture<AffairesDeGuerre> Affaires { get; private set; }
        // Les armes des pays : une table, lue une fois ; une lecture manquée se relit au passage suivant.
        public Lecture<ArmesLues> Armes { get; private set; }
        // Ce que les écrans demandent au monde d'eux-mêmes : une page du pays, une bataille, des murs ; nul, ils s'en passent et les gestes qui en dépendent sont éteints.
        public ServiceDesEcrans Service { get; set; }
        // Un numéro de plus à chaque passage qui a lu autre chose : un écran ne se récrit que s'il a changé. Le service qui rend les mêmes octets rend les mêmes objets.
        public int Version { get; private set; }
        // Les maisons que le joueur peut prendre (`/jouables`). Sans maison du joueur, relues à chaque jour servi ; avec une maison,
        // lues une fois pour elle : sa fiche dit le pays pris et la ville de sa capitale. Une lecture manquée se relit au passage suivant.
        public Lecture<JouablesLus> Jouables { get; private set; }
        // La fiche servie de la maison du joueur, ou null : aucune maison, ou jouables non lus.
        public FicheJouable Jouable
        {
            get
            {
                string id = Monde != null && Monde.Presente ? Monde.Donnees.MaisonDuJoueur : null;
                return id == null || Jouables == null || !Jouables.Presente ? null : Jouables.Donnees.Fiches.FirstOrDefault(f => f.Id == id);
            }
        }
        public RecuIntention Recu { get; private set; }
        public bool Occupee { get; private set; }
        readonly Func<Lecture<MondeAvecMaisonLu>> lireMonde;
        readonly Func<string, Lecture<MaisonLue>> lireMaison;
        readonly Func<Lecture<JouablesLus>> lireJouables;
        readonly Func<string, RecuIntention> choisir;
        readonly Func<string, Lecture<ComptesDeMaison>> lireComptes;
        readonly Func<string, Lecture<PaysLu>> lirePays;
        readonly Func<string, Lecture<TerresDuPays>> lireTerres;
        readonly Func<string, Lecture<GestesDuPays>> lireGestes;
        readonly Func<string, Lecture<OrdresDeGuerre>> lireOrdres;
        readonly Func<string, Lecture<AlertesLues>> lireAlertes;
        readonly Func<long, Lecture<TempsLu>> lireTemps;
        readonly Func<string, Lecture<RegistreLu>> lireRegistre;
        readonly Func<string, Lecture<DecisionsLues>> lireDecisions;
        readonly Func<Lecture<AffairesDeGuerre>> lireAffaires;
        readonly Func<Lecture<ArmesLues>> lireArmes;
        // Ce pour quoi les jouables gardés ont été lus : la maison du joueur, ou, sans maison, le tick du monde lu.
        string jouablesPour;
        // La lecture ou l'envoi en vol ; `Occupee` tant qu'il dure.
        Task enVol = Task.CompletedTask; bool envoi;
        // Le monde attend un choix. Une lecture en vol ne l'empêche pas : le choix part quand elle finit.
        public bool PeutChoisir => !envoi && Monde != null && Monde.Presente
            && Monde.Donnees.MaisonDuJoueur == null && Jouables != null && Jouables.Presente && Recu?.Acceptee != true;

        public LecturePartie(Func<Lecture<MondeAvecMaisonLu>> monde, Func<string, Lecture<MaisonLue>> maison,
            Func<Lecture<JouablesLus>> jouables, Func<string, RecuIntention> choisir, Func<string, Lecture<ComptesDeMaison>> comptes = null,
            Func<string, Lecture<PaysLu>> pays = null, Func<string, Lecture<TerresDuPays>> terres = null, Func<string, Lecture<GestesDuPays>> gestes = null,
            Func<string, Lecture<OrdresDeGuerre>> ordres = null, Func<string, Lecture<AlertesLues>> alertes = null, Func<long, Lecture<TempsLu>> temps = null,
            Func<string, Lecture<RegistreLu>> registre = null, Func<string, Lecture<DecisionsLues>> decisions = null, Func<Lecture<AffairesDeGuerre>> affaires = null,
            Func<Lecture<ArmesLues>> armes = null)
        {
            lireMonde = monde; lireMaison = maison; lireJouables = jouables; this.choisir = choisir; lireComptes = comptes; lirePays = pays; lireTerres = terres; lireGestes = gestes; lireOrdres = ordres;
            lireAlertes = alertes; lireTemps = temps; lireRegistre = registre; lireDecisions = decisions; lireAffaires = affaires; lireArmes = armes;
        }

        // Le choix part par l'identifiant de la maison : le monde ramène lui-même une seigneurie de départ à son chemin.
        public static string IntentionDeChoix(string maison) =>
            "{\"type\":\"choisir_depart\",\"maison\":\"" + maison.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"}";

        public static LecturePartie Locale(int port) => new LecturePartie(
            () => { using var c = new ClientMonde(port, TimeSpan.FromSeconds(10)); return c.LireAvecMaison(); },
            id => { using var c = new ClientMaison(port, TimeSpan.FromSeconds(10)); return c.Lire(id); },
            () => { using var c = new ClientJouables(port, ClientJouables.DelaiMinimal); return c.Lire(); },
            id => { using var c = new ClientIntention(port, TimeSpan.FromSeconds(10)); return c.Deposer(IntentionDeChoix(id)); },
            id => { using var c = new ClientMaison(port, TimeSpan.FromSeconds(10)); return c.LireComptes(id); },
            id => { using var c = new ClientPays(port, TimeSpan.FromSeconds(10)); return c.Lire(id); },
            id => { using var c = new ClientPays(port, TimeSpan.FromSeconds(10)); return c.LireTerres(id); },
            id => { using var c = new ClientPays(port, TimeSpan.FromSeconds(10)); return c.LireGestes(id); },
            id => { using var c = new ClientGuerre(port, TimeSpan.FromSeconds(10)); return c.LireOrdres(id, null); },
            id => { using var c = new ClientAlertes(port, TimeSpan.FromSeconds(10)); return c.Lire(id); },
            cellule => { using var c = new ClientTemps(port, TimeSpan.FromSeconds(10)); return c.Lire(cellule); },
            id => { using var c = new ClientRegistre(port, TimeSpan.FromSeconds(10)); return c.Lire(id); },
            id => { using var c = new ClientPage(port, TimeSpan.FromSeconds(10)); return c.LireDecisions(id); },
            () => { using var c = new ClientAffaires(port, TimeSpan.FromSeconds(10)); return c.Lire(); },
            () => { using var c = new ClientArmes(port, TimeSpan.FromSeconds(10)); return c.Lire(); }) { Service = ServiceDesEcrans.Local(port) };

        public Task Actualiser() => Occupee ? Task.CompletedTask : enVol = Relire();
        async Task Relire()
        {
            Occupee = true; bool change = false;
            try
            {
                var gardes = Jouables; string pour = jouablesPour; var armesGardees = Armes;
                var lu = await Task.Run(() => {
                    var monde = lireMonde();
                    var id = monde.Presente ? monde.Donnees.MaisonDuJoueur : null;
                    var maison = id != null ? lireMaison(id) : null;
                    var comptes = id != null && lireComptes != null ? lireComptes(id) : null;
                    var pays = id != null && lirePays != null ? lirePays(id) : null;
                    var terres = id != null && lireTerres != null ? lireTerres(id) : null;
                    var gestes = id != null && lireGestes != null ? lireGestes(id) : null;
                    var ordres = id != null && lireOrdres != null ? lireOrdres(id) : null;
                    var alertes = id != null && lireAlertes != null ? lireAlertes(id) : null;
                    long? siege = maison != null && maison.Presente ? maison.Donnees.Siege.CellId : null;
                    var temps = siege != null && lireTemps != null ? lireTemps(siege.Value) : null;
                    var registre = id != null && lireRegistre != null ? lireRegistre(id) : null;
                    var decisions = id != null && lireDecisions != null ? lireDecisions(id) : null;
                    var affaires = id != null && lireAffaires != null ? lireAffaires() : null;
                    string cle = !monde.Presente ? null : id != null ? "maison " + id : "jour " + monde.Donnees.Monde.Tick;
                    var jouables = cle == null ? null : cle == pour && gardes != null && gardes.Presente ? gardes : lireJouables();
                    var armes = lireArmes == null || armesGardees != null && armesGardees.Presente || !monde.Presente ? armesGardees : lireArmes();
                    return (monde, maison, comptes, pays, terres, gestes, ordres, alertes, temps, registre, decisions, affaires, jouables, cle, armes);
                });
                Monde = Garder(Monde, lu.monde, ref change); Maison = Garder(Maison, lu.maison, ref change); Comptes = Garder(Comptes, lu.comptes, ref change); Pays = Garder(Pays, lu.pays, ref change); Terres = Garder(Terres, lu.terres, ref change);
                Gestes = Garder(Gestes, lu.gestes, ref change); Ordres = Garder(Ordres, lu.ordres, ref change); Alertes = Garder(Alertes, lu.alertes, ref change); Temps = Garder(Temps, lu.temps, ref change); Registre = Garder(Registre, lu.registre, ref change);
                Decisions = Garder(Decisions, lu.decisions, ref change); Affaires = Garder(Affaires, lu.affaires, ref change); Armes = Garder(Armes, lu.armes, ref change);
                Jouables = Garder(Jouables, lu.jouables, ref change); jouablesPour = lu.jouables != null && lu.jouables.Presente ? lu.cle : null;
            }
            catch (Exception e)
            {
                Monde = Lecture<MondeAvecMaisonLu>.Absent("Lecture impossible : " + e.GetBaseException().Message);
                Maison = null; Comptes = null; Pays = null; Terres = null; Gestes = null; Ordres = null; Jouables = null; jouablesPour = null;
                Alertes = null; Temps = null; Registre = null; Decisions = null; Affaires = null; change = true;
            }
            finally { Occupee = false; if (change) Version++; }
        }
        // La lecture d'avant si la neuve dit la même chose, sinon la neuve.
        static Lecture<T> Garder<T>(Lecture<T> avant, Lecture<T> lue, ref bool change) where T : class
        {
            if (ReferenceEquals(avant, lue) || avant != null && lue != null && ReferenceEquals(avant.Donnees, lue.Donnees) && avant.Absence == lue.Absence) return avant; change = true; return lue;
        }

        public async Task Choisir(string maison)
        {
            while (Occupee && !envoi) await enVol;
            if (!PeutChoisir || maison == null || !Jouables.Donnees.Fiches.Any(f => f.Id == maison)) return;
            await (enVol = Envoyer(maison));
        }
        async Task Envoyer(string maison)
        {
            Occupee = envoi = true;
            try { Recu = await Task.Run(() => choisir(maison)); }
            catch (Exception e) { Recu = RecuIntention.Absente("Envoi impossible : " + e.GetBaseException().Message); }
            finally { Occupee = envoi = false; Version++; }
        }
    }
}
