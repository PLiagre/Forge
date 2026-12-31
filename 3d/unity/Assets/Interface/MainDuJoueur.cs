using System;
using System.Threading.Tasks;
using Forge.Pont;

namespace Forge.Interface
{
    // Le dépôt des ordres du joueur : un seul à la fois, hors du fil principal. Le reçu se dit en une phrase courte, `Dit`, et `Numero` change avec lui ;
    // une intention acceptée s'applique au jour suivant du monde.
    public sealed class Depot
    {
        readonly Func<string, RecuIntention> deposer; readonly Func<string> maison; Task<RecuIntention> vol; string nom; Action reussi, refuse; bool muet;
        public Depot(Func<string, RecuIntention> deposer, Func<string> maison) { this.deposer = deposer ?? throw new ArgumentNullException(nameof(deposer)); this.maison = maison ?? (() => null); }
        public static Depot Local(int port, Func<string> maison) => new Depot(json => { using (var c = new ClientIntention(port, TimeSpan.FromSeconds(10))) return c.Deposer(json); }, maison);

        public string Dit { get; private set; } public Ton Ton { get; private set; } public int Numero { get; private set; }
        // Le dernier ordre parti, tel qu'il est déposé au monde, et son reçu : nul tant qu'il n'est pas revenu.
        public string Envoye { get; private set; } public RecuIntention Recu { get; private set; }
        public bool EnVol => vol != null;
        // Appelé quand un ordre est accepté : le monde se relit tout de suite.
        public Action Accepte;

        // `nom` : ce que l'ordre fait, tel que le reçu le redira. `muet` : accepté, il ne se redit pas, parce que l'écran d'où il part en montre déjà la suite ; un refus se dit
        // toujours. `refuse` : appelé quand le monde n'en veut pas, ou ne répond pas. Rend faux si un ordre attend encore son reçu : le même clic répété n'en part pas deux.
        public bool Envoyer(string json, string nom, Action reussi = null, bool muet = false, Action refuse = null) { if (vol != null || json == null) return false; this.nom = nom; this.reussi = reussi; this.muet = muet; this.refuse = refuse; Envoye = json; Recu = null; vol = Task.Run(() => deposer(json)); return true; }

        // Ramasse le reçu, du fil principal.
        public void Pas()
        {
            if (vol == null || !vol.IsCompleted) return; var fini = vol; vol = null; var recu = Recu = fini.IsFaulted ? RecuIntention.Absente(fini.Exception.GetBaseException().Message) : fini.Result;
            Action suite = reussi, retour = refuse; reussi = refuse = null; if (recu.Acceptee) { if (!muet) Dire(nom + " : ordre donné.", Ton.Bon); suite?.Invoke(); Accepte?.Invoke(); return; }
            Dire(nom + " : " + (recu.Presente ? MotsDuPays.Raison(recu.Erreur, maison()) : "le monde n'a pas reçu l'ordre."), Ton.Mauvais); retour?.Invoke();
        }
        public void Dire(string phrase, Ton ton = Ton.Normal) { Dit = phrase; Ton = ton; Numero++; }
    }

    // Une décision à confirmer dans la petite fenêtre : ce qu'elle fait, ce qu'elle coûte, et ses gestes.
    public sealed class Demande
    {
        public string Titre, Icone, Texte; public Bulle Detail; public Geste[] Gestes; public string Cle;
        public Demande(string cle, string titre, string icone, string texte, params Geste[] gestes) { Cle = cle; Titre = titre; Icone = icone; Texte = texte; Gestes = gestes; }
        public Demande Avec(Bulle detail) { Detail = detail; return this; }
    }

    // Ouvre une page du volet, à cet onglet s'il est dit, à celui qu'elle montrait sinon.
    public delegate void OuvertureDePage(string page, string onglet = null);

    // Ce que les écrans du pays peuvent faire pour le joueur. Une page ne connaît que ces gestes : elle ne tient ni la caméra, ni le service, ni un autre
    // écran, et un test lui en donne de faux.
    public sealed class MainDuJoueur
    {
        public Depot Depot;
        public Action<long> Voir = _ => { };          // mène la carte sur une terre ; nul là où il n'y a pas de carte
        public Action<long> Garder = _ => { };        // y mène, et ouvre sa province
        public Action<long, long> Lieu = (_, __) => { }; // choisit un lieu de la province ouverte, terre et rang : la carte l'entoure
        public OuvertureDePage Ouvrir = (_, __) => { };
        public Action<string, string> Regarder = (_, __) => { }; // ouvre la page d'un autre pays, d'un vassal ou de quelqu'un : laquelle (`PageServie`), et qui elle regarde
        public Func<string, string, Lecture<PageServie>> Page = (_, __) => null; // une page que le monde écrit, par son nom et ce qu'elle regarde ; nulle tant qu'il n'a rien dit
        public Action<long> Armee = _ => { };         // choisit une de ses armées
        public Action<long> Siege;                    // mène au siège de cette terre : à sa province, ou dans la ville assiégée au camp de l'ennemi
        public Action<ChantierDuRegistre> Chantier;   // mène à un de ses chantiers : à sa terre, ou dans la ville à la maison qui monte
        public Action<Demande> Demander = _ => { };   // ouvre la petite fenêtre
        public Action Ville = () => { };              // descend dans la ville de la capitale
        public Func<string> RefusDeLaVille = () => null;
        public Action<long> Bourg = _ => { };         // ouvre le plan du bourg de cette terre
        public Action<string> Paix = _ => { };        // ouvre la paix qu'on peut proposer à cette maison
        public Action<string> Decider = _ => { };     // ouvre une décision du pays, par sa clé
        public Action<long> Bataille = _ => { };      // ouvre une bataille : ce qu'on peut en faire, ou ce qu'elle a coûté
        public Func<long, DevisDeChantier> Reparation = _ => null; // ce que coûte de relever les murs d'une de ses terres ; nul tant que le monde ne l'a pas dit
        public Action<int> Onglet = _ => { };         // montre un autre onglet de la page ouverte
        public Action Recrire = () => { };            // le joueur vient de régler quelque chose : la page se récrit

        public MainDuJoueur() { Chantier = c => Garder(c.CellId); Siege = c => Garder(c); }

        public void Pays(string maison) => Regarder(PageServie.PAYS, maison);
        // Une page que le monde écrit, là où le volet la montre ; un sujet dit qui elle regarde.
        public void Montrer(string page, string sujet) { if (sujet != null) { Regarder(page, sujet); return; } var (ou, onglet) = PagesDuPays.OuSeMontre(page); Ouvrir(ou, onglet); }

        // Un ordre simple part au clic. Pendant qu'un ordre attend son reçu, aucun autre ne part.
        public void Ordonner(string json, string nom, Action reussi = null) => Depot?.Envoyer(json, nom, reussi);
        // Un ordre qui engage se confirme.
        public void Confirmer(string cle, string titre, string icone, string texte, string json, string nom, Action reussi = null, Bulle detail = null) => Demander(new Demande(cle, titre, icone, texte,
            new Geste("Confirmer", "AlertesEtOrdres/coche", () => Ordonner(json, nom, reussi), titre + ".", "Entrée").Avec("Confirmer").Grave(), new Geste("Renoncer", "Cabinet/croix", () => { }, "Ferme sans rien envoyer.", "Échap").Avec("Renoncer")).Avec(detail));
    }
}
