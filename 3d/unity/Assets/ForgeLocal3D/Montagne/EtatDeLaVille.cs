using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;

namespace Forge.Montagne
{
    // Ce que l'écran de la ville sait du monde, et ce que le joueur y a choisi : les dernières lectures servies, la maison ou l'ouvrage visé, ce qu'il en ferait, le passant qu'il suit. Les
    // pages s'écrivent d'après lui seul ; il ne lit rien et n'ordonne rien.
    public sealed class EtatDeLaVille
    {
        // Les lectures ; nulles tant qu'elles ne sont pas servies. `Sans…` : pourquoi elles manquent.
        public CiteLue Cite; public SiteLu Site; public MetiersLus Metiers; public LivreLu Livre; public QuartiersLus Plan; public DevisDeChantier Devis; public string SansLivre, SansPlan, SansDevis;
        // Le temps du monde ne court pas ; un ordre est en chemin ; les parcelles se montrent sur le sol.
        public bool Suspendu, EnChemin, Construit;
        // La maison montrée du doigt pendant que le plan est ouvert, dont il dit le mot.
        public int? Jugee;
        // Ce que la cité dessinée sait d'un lot : la maison qui s'y tient, telle qu'elle est ; sa ruine ; s'il est libre ; ses foyers, par métier et par ouvrage ; ceux qu'il a dehors ; un passant, et ce qu'il fait.
        public Func<int, LotDuSite> MaisonSur = _ => null; public Func<int, RuineLue> RuineSur = _ => null; public Func<LotDuSite, bool> Libre = _ => false; public Func<int, IReadOnlyList<(string metier, int ouvrage, int foyers)>> Foyers = _ => null;
        public Func<int, IReadOnlyList<(Personne p, string dit)>> Dehors = _ => new (Personne, string)[0]; public Func<long, (Personne p, string dit)> Suivi = _ => default;

        public (string ouvrage, int lot)? Cible { get; private set; } // ce que le joueur a choisi ; `lot` : -1 du château, des murs et de leur réparation
        public string Usage { get; private set; }                    // ce qu'il ferait de cette maison ; le sien, il l'améliore telle qu'elle est
        public long? Passant { get; private set; }                   // la clé de celui qu'il suit
        public int Version { get; private set; }                     // change avec tout ce qui s'écrit
        public void Changer() => Version++;

        public bool Maitre => Cite?.Joueur != null && Cite.Joueur == Cite.Maitre;
        public string SansMain => Cite == null ? "Le monde fait le compte…" : Cite.Joueur == null ? "Choisissez d'abord une terre, depuis la carte." : !Maitre ? "Cette ville a un autre maître." : null; // pourquoi rien ne s'y ordonne
        public bool Maison => Cible != null && Cible.Value.ouvrage == ClientCite.MAISON;
        public ChantierLu Chantier => Cible == null || Cite == null ? null : Cite.Chantiers.FirstOrDefault(c => (c.Ouvrage, c.Lot) == Cible.Value);
        public bool Promis => Cible != null && Cite != null && Cite.Promis.Contains(Cible.Value); // l'ordre est déposé, le chantier s'ouvre au jour suivant
        public long Malades => Metiers == null ? 0 : Metiers.Logis.Sum(l => l.Malades);

        // Choisit une maison, une parcelle, le château ou les murs ; nul : plus rien. Ce qu'on ferait d'une maison, au départ, est ce qu'elle est.
        public void Viser((string ouvrage, int lot)? cible)
        {
            Passant = null; Cible = cible; debout = null; if (cible is (ClientCite.MAISON, int lot)) { var ruine = RuineSur(lot); var maison = MaisonSur(lot); debout = maison?.Usage; Usage = ruine != null ? ruine.Usage : (maison ?? Site.Lots[lot]).Usage; } else Usage = null; Changer();
        }
        string debout; // ce qu'était la maison quand on l'a choisie
        // La ville a changé sous ce que le joueur a choisi : une maison s'y est élevée, a brûlé, a changé de métier. Ce qu'il en ferait repart de là. Rend vrai si c'est le cas.
        public bool Rejoindre() { if (!Maison || MaisonSur(Cible.Value.lot)?.Usage == debout) return false; Viser(Cible); return true; }
        public void Suivre(long? passant) { Cible = null; Usage = null; Passant = passant; Changer(); }
        public void Choisir(string usage) { Usage = usage; Changer(); }

        // Ce que l'ordre ferait de la cible : l'agrandir, la réparer, y bâtir, l'améliorer telle qu'elle est, ou en changer le métier.
        public string Ordre { get { if (!Maison) return Cible?.ouvrage == ClientCite.REPARATION ? MotsDesTravaux.REPARER : MotsDesTravaux.AGRANDIR; var l = MaisonSur(Cible.Value.lot); return l == null ? MotsDesTravaux.BATIR : l.Usage == Usage ? MotsDesTravaux.AMELIORER : MotsDesTravaux.AMENAGER; } }
        // Le mot du bouton : un puits se creuse, une ruine se relève.
        public string NomDeLOrdre => Ordre != MotsDesTravaux.BATIR ? Ordre : Usage == ClientCite.PUITS ? MotsDesTravaux.CREUSER : RuineSur(Cible.Value.lot) != null ? MotsDesTravaux.RELEVER : MotsDesTravaux.BATIR;
        // Ce qu'il faut demander au monde pour chiffrer l'ordre ; nul s'il n'y a rien à chiffrer.
        public string Sujet => Cible == null || !Maitre || Chantier != null || Promis ? null : Cible.Value.ouvrage + " " + Cible.Value.lot + (Maison ? " " + Ordre + " " + Usage : "");
        public string UsageDuDevis => Maison && (Ordre == MotsDesTravaux.BATIR || Ordre == MotsDesTravaux.AMENAGER) ? Usage : null;
        // L'ordre lui-même, tel qu'il part au monde.
        public string Intention
        {
            get
            {
                var (ouvrage, lot) = Cible.Value; string maison = Cite.Joueur; long cellule = Cite.CellId;
                return Ordre == MotsDesTravaux.REPARER ? ClientCite.Reparer(maison, cellule) : Ordre == MotsDesTravaux.AGRANDIR ? ClientCite.Agrandir(maison, cellule, ouvrage) : Ordre == MotsDesTravaux.BATIR ? ClientCite.Batir(maison, cellule, lot, Usage) : Ordre == MotsDesTravaux.AMELIORER ? ClientCite.Ameliorer(maison, cellule, lot) : ClientCite.Amenager(maison, cellule, lot, Usage);
            }
        }
    }

    // Ce qu'il y a sous la souris dans la ville, une seule chose à la fois : un passant, par sa clé ; ce qu'un clic choisirait ; ou un bâtiment de tous, qui n'a que son nom.
    public struct Dessous
    {
        public long? Passant; public (string ouvrage, int lot)? Cible; public string Commun;
        public bool Rien => Passant == null && Cible == null && Commun == null;
    }

    // Ce que les pages de la ville peuvent faire pour le joueur. Une page ne connaît que ces gestes : elle ne tient ni la caméra, ni le service, et un test lui en donne de faux.
    public sealed class MainDansLaVille
    {
        public Action<string, List<LieuDuLivre>> Suivre = (cle, lieux) => { }; // mène la vue au premier lieu d'une ligne, puis au suivant à chaque clic de plus
        public Action<string, int> Viser = (ouvrage, lot) => { };             // choisit une maison ou un ouvrage, et y mène la vue
        public Action<long> Passant = _ => { };                               // suit un passant
        public Action<string> Choisir = _ => { };                             // ce qu'on ferait de la maison visée
        public Action Ordonner = () => { };                                   // dépose l'ordre que le devis chiffre
        public Action<string, string> Consigner = (json, nom) => { };         // donne une consigne à la ville
        public Action<string> Ouvrir = _ => { };                              // ouvre une page du volet
    }
}
