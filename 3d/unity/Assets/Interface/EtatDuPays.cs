using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;

namespace Forge.Interface
{
    // Ce que les écrans du pays montrent : les dernières lectures servies pour la maison du joueur, gardées ensemble. Une lecture en cours ne vide rien,
    // pour que rien ne clignote quand le temps file ; une lecture refusée s'efface ; une autre maison efface tout. Un écran lit cet état et se récrit
    // quand `Version` change. Rien n'est calculé ici, seulement retrouvé et nommé.
    public sealed class EtatDuPays
    {
        public const string SEIGNEUR_SANS_NOM = "Seigneur local", TERRE_SANS_NOM = "Terre";

        // Change à chaque lecture neuve.
        public int Version { get; private set; }
        // Pourquoi le monde ne répond pas ; nul tant qu'il répond, ou qu'il n'a pas encore été demandé.
        public string Panne { get; private set; }
        public string Maison { get; private set; }
        public DateDuMonde? Date { get; private set; }
        public long Tick { get; private set; }
        public MaisonLue Fiche { get; private set; }
        public ComptesDeMaison Comptes { get; private set; }
        public PaysLu Pays { get; private set; }
        public TerresDuPays Terres { get; private set; }
        public GestesDuPays Gestes { get; private set; }
        public OrdresDeGuerre Ordres { get; private set; }
        public AlertesLues Alertes { get; private set; }
        public TempsLu Temps { get; private set; }
        public RegistreLu Registre { get; private set; }
        public EvenementOuvert Evenement { get; private set; }
        public AffairesDeGuerre Affaires { get; private set; }
        // Les armes des pays, les mêmes pour toute maison ; nulles tant qu'elles ne sont pas lues.
        public ArmesLues Armes { get; private set; }
        // Ce que le monde n'a pas su dire à la dernière lecture, et pourquoi : une page qui en dépend l'écrit, au lieu d'attendre toujours.
        public IEnumerable<string> Manques => manques.Values;
        public string Manque<T>() => manques.TryGetValue(typeof(T), out string raison) ? raison : null;
        readonly Dictionary<Type, string> manques = new Dictionary<Type, string>();
        // Les pays et les armées de la carte, qu'elle lit de son côté.
        public TerresDeLaCarte Carte { get; private set; }
        public GuerresLues Armees { get; private set; }
        // Le nom d'un lieu que le registre ne nomme pas ; nul tant qu'il n'est pas lu.
        public Func<long, long, string> LireLeNom;
        // Le nom d'une maison que ni la carte ni le registre ne nomment ; nul tant qu'il n'est pas lu.
        public Func<string, string> LireLeSeigneur;

        public string Nom => Registre?.Nom ?? NomDe(Maison) ?? Fiche?.Nom;
        // La clé du pays du joueur, celle de ses armes et de sa couleur sur la carte ; nulle tant qu'il n'en a pas pris. Sa fiche la dit ; une maison sans un lieu à elle n'en a plus, et la carte la dit.
        public string Couronne { get; private set; }
        public long? Siege => Fiche?.Siege.CellId;
        public double? Grenier => Comptes?.Grenier == null ? null : Comptes.Grenier.TryGetValue("nourriture", out double kg) ? kg : Comptes.Grenier.Count == 0 ? 0 : (double?)null;
        public IEnumerable<GuerreEnCours> Guerres => Affaires == null || Maison == null ? Enumerable.Empty<GuerreEnCours>() : Affaires.Guerres.Where(g => g.Adversaire(Maison) != null);
        public IEnumerable<TreveLue> Treves => Affaires == null || Maison == null ? Enumerable.Empty<TreveLue>() : Affaires.Treves.Where(t => t.Avec(Maison) != null);
        public IEnumerable<PropositionLue> Offres => Affaires == null || Maison == null ? Enumerable.Empty<PropositionLue>() : Affaires.Propositions.Where(p => p.EnAttente && (p.A == Maison || p.De == Maison));
        // Les sièges qui la regardent : elle ou un des siens assiège, ou est assiégé.
        public IEnumerable<SiegeLu> Sieges => Affaires == null || Maison == null ? Enumerable.Empty<SiegeLu>() : Affaires.Sieges.Where(s => EstDesSiens(s.Assiegeant) || EstDesSiens(s.Defenseur));
        public SiegeLu SiegeDevant(long cellule) => Affaires?.Sieges.FirstOrDefault(s => s.CellId == cellule);
        // Les batailles où elle ou un des siens se bat, ou s'est battu ; celle qui arrête les jours du monde, la première s'il y en a plusieurs ; et son camp : celui de sa maison, sinon
        // celui d'un des siens, nul quand les deux lui sont étrangers.
        public IEnumerable<EngagementLu> Batailles => Affaires == null || Maison == null ? Enumerable.Empty<EngagementLu>() : Affaires.Batailles.Where(b => MonCamp(b) != null);
        public EngagementLu Bataille(long identifiant) => Affaires?.Batailles.FirstOrDefault(b => b.Identifiant == identifiant);
        public EngagementLu QuiAttend => Affaires?.Batailles.FirstOrDefault(b => b.Retient);
        public CampEngage MonCamp(EngagementLu b) => b.CampDe(Maison) ?? b.Camps.FirstOrDefault(c => EstDesSiens(c.Maison));
        // Le pays dont un camp porte les armes : celui de ses terres ; à qui n'en a plus aucune, celui pour qui il fait cette guerre.
        public string PaysDuCamp(EngagementLu b, CampEngage c)
        {
            string sien = CarteDeLaGuerre.PaysConnu(Carte, c.Maison); if (sien != null) return sien; if (MonCamp(b) == c) return Couronne ?? c.Maison;
            return CarteDeLaGuerre.PaysDeLaMaison(Carte, Guerres.FirstOrDefault(g => g.Identifiant == b.Guerre)?.Adversaire(Maison) ?? c.Maison);
        }
        public bool EstDesSiens(string maison) => maison != null && (maison == Maison || Terres != null && Terres.VassauxTous.Contains(maison));

        int vue = -1; LecturePartie lue; readonly Dictionary<string, string> noms = new Dictionary<string, string>(); readonly Dictionary<string, long> sieges = new Dictionary<string, long>(); JouablesLus jouables;

        // Reprend ce qui vient d'être lu. Rend vrai si quelque chose a pu changer.
        public bool Lire(LecturePartie partie, TerresDeLaCarte carte = null, GuerresLues armees = null)
        {
            if (partie == null || ReferenceEquals(partie, lue) && partie.Version == vue && ReferenceEquals(carte, Carte) && ReferenceEquals(armees, Armees)) return false;
            if (partie.Armes != null && partie.Armes.Presente && !ReferenceEquals(Armes, partie.Armes.Donnees)) { Armes = partie.Armes.Donnees; Blasons.Preparer(Armes); }
            lue = partie; vue = partie.Version; if (!ReferenceEquals(carte, Carte)) { Carte = carte; Nommer(); }
            Armees = armees; Version++; var monde = partie.Monde; Panne = monde == null || monde.Presente ? null : monde.Absence; Couronne = partie.Jouable?.Pays.Id; if (monde == null || !monde.Presente) return true;
            if (partie.Jouables != null && partie.Jouables.Presente && !ReferenceEquals(jouables, partie.Jouables.Donnees)) { jouables = partie.Jouables.Donnees; sieges.Clear(); foreach (var f in jouables.Fiches) if (f.Siege.CellId is long c) sieges[f.Id] = c; }
            Date = monde.Donnees.Monde.Date; Tick = monde.Donnees.Monde.Tick; string id = monde.Donnees.MaisonDuJoueur;
            if (id != Maison) { Maison = id; Fiche = null; Comptes = null; Pays = null; Terres = null; Gestes = null; Ordres = null; Alertes = null; Temps = null; Registre = null; Evenement = null; Affaires = null; manques.Clear(); }
            if (id == null) return true; Couronne ??= CarteDeLaGuerre.PaysConnu(carte, id);
            Fiche = Reprendre(partie.Maison, Fiche, m => m.Id == id); Comptes = Reprendre(partie.Comptes, Comptes, c => c.Maison.Id == id); Pays = Reprendre(partie.Pays, Pays, p => p.MaisonId == id); Terres = Reprendre(partie.Terres, Terres, t => t.MaisonId == id);
            Gestes = Reprendre(partie.Gestes, Gestes, g => g.MaisonId == id); Ordres = Reprendre(partie.Ordres, Ordres, o => o.MaisonId == id); Alertes = Reprendre(partie.Alertes, Alertes, a => a.Maison == id); Temps = Reprendre(partie.Temps, Temps, t => true);
            Registre = Reprendre(partie.Registre, Registre, r => r.Maison == id); Affaires = Reprendre(partie.Affaires, Affaires, a => true); if (partie.Evenement != null) Evenement = Reprendre(partie.Evenement, null, x => x.Maison == id)?.Ouvert;
            Nommer(); return true;
        }

        // Un nom que l'état attendait vient d'être lu, ou la toile a changé d'échelle : les écrans se récrivent.
        public void Recrire() => Version++;

        // Une lecture d'une autre maison ne se montre pas ; une absence efface la valeur d'avant, une lecture en cours non.
        T Reprendre<T>(Lecture<T> lue, T avant, Func<T, bool> sienne) where T : class
        {
            if (lue == null) return avant; if (!lue.Presente) { manques[typeof(T)] = lue.Absence; return null; } manques.Remove(typeof(T)); return sienne(lue.Donnees) ? lue.Donnees : avant;
        }

        // Une maison se nomme par le pays qu'elle tient sur la carte, celui où elle siège quand elle en tient plusieurs ; un vassal, par sa terre, telle que le registre la dit.
        void Nommer()
        {
            noms.Clear(); if (Registre != null) foreach (var v in Registre.Vassaux) noms[v.Maison] = v.Nom;
            if (jouables != null) foreach (var f in jouables.Fiches) if (f.Pays.Nom != null && MaisonDuPays(f.Pays.Id) == f.Id && !noms.ContainsKey(f.Id)) noms[f.Id] = f.Pays.Nom;
            if (Carte != null) foreach (var p in Carte.Pays) if (p.Maison != null && p.Nom != null && !noms.ContainsKey(p.Maison.Id)) noms[p.Maison.Id] = p.Nom;
            if (Registre != null) noms[Registre.Maison] = Registre.Nom;
        }
        public string NomDe(string maison) => maison == null ? null : noms.TryGetValue(maison, out var nom) ? nom : LireLeSeigneur?.Invoke(maison) ?? SEIGNEUR_SANS_NOM;
        public string NomDuLieu(long cellule, long rang = 0) => (rang == 0 ? Registre?.Terre(cellule)?.Nom : null) ?? LireLeNom?.Invoke(cellule, rang) ?? TERRE_SANS_NOM;

        // Où se livre une bataille : le lieu tel que l'alerte du monde le nomme, sinon son nom sur la carte.
        public string NomDuLieu(EngagementLu b) => Alertes?.Alertes.SelectMany(a => a.Cas).FirstOrDefault(c => c.Bataille == b.Identifiant && c.Lieu != null)?.Lieu ?? NomDuLieu(b.CellId, b.Rang);

        // Ce qu'une maison tient dans une terre, nommé : la terre elle-même si son bourg est de son pays, ses campagnes sinon.
        public string NomDeLaPart(long cellule, string maison) { string nom = NomDuLieu(cellule); return Carte == null || MaisonDuPays(Carte.PaysDuLieu(cellule, 0)) == maison ? nom : "Campagnes " + DossierTerritoire.De(nom); }

        // Le pays qui répond pour un autre : son suzerain, celui de son suzerain, jusqu'à celui qui n'en a pas.
        public string TeteDuPays(string pays) { for (int i = 0; i < 16 && pays != null; i++) { string suzerain = Carte?.SuzerainDe(pays); if (suzerain == null || suzerain == pays) break; pays = suzerain; } return pays; }
        // Le suzerain du joueur : la maison à qui la sienne doit une part de son grain, ou celle dont son pays relève sur la carte. Un hommage prêté par un traité lie les
        // pays sans rien devoir : seule la carte le dit.
        public (string Maison, string Nom)? Suzerain
        {
            get
            {
                if (Maison == null) return null; if (Comptes?.Suzerain is string du) return (du, NomDe(du)); string haut = Carte?.Pays.FirstOrDefault(p => p.Maison?.Id == Maison && p.Nom == Nom)?.Suzerain;
                return haut == null ? ((string, string)?)null : (MaisonDuPays(haut), Carte.NomDuPays(haut) ?? SEIGNEUR_SANS_NOM);
            }
        }
        // La maison qui tient ce pays, et la guerre qui l'oppose à celle du joueur.
        public string MaisonDuPays(string pays) => pays == null ? null : Carte?.MaisonDuPays(pays)?.Id;
        public GuerreEnCours GuerreAvec(string maison) => maison == null ? null : Guerres.FirstOrDefault(g => g.Adversaire(Maison) == maison);
        // La terre du siège d'une maison que le joueur pourrait prendre ; nulle si le monde ne la sert pas.
        public long? SiegeDe(string maison) => maison != null && sieges.TryGetValue(maison, out long c) ? c : (long?)null;

        // Les cas d'une alerte de cette sorte qui visent cette terre : c'est le monde qui dit ce qui est grave, pas l'écran.
        public CasDAlerte Cas(string sorte, long cellule) => Alertes?.Alertes.Where(a => a.Sorte == sorte).SelectMany(a => a.Cas).FirstOrDefault(c => c.CellId == cellule);
    }
}
