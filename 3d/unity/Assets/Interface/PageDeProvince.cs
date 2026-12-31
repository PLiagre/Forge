using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // La province choisie sur la carte, lue à part du pays et hors du fil principal : à son changement, à celui de la maison du joueur, après un geste, puis
    // à chaque période. Une lecture partie pour une autre terre ou une autre maison ne se montre pas : la bonne est déjà demandée.
    public sealed class LectureDeProvince
    {
        public const double PERIODE_S = 1;
        readonly Func<long, string, Lecture<ProvinceLue>> lire; Task<(long cellule, string maison, Lecture<ProvinceLue> lue)> vol; string pour; double prochaine; bool relire;
        public LectureDeProvince(Func<long, string, Lecture<ProvinceLue>> lire) { this.lire = lire ?? throw new ArgumentNullException(nameof(lire)); }
        public static LectureDeProvince Locale(int port) => new LectureDeProvince((cellule, maison) => { using (var c = new ClientProvince(port, TimeSpan.FromSeconds(10))) return c.Lire(cellule, maison); });

        public long? Cellule { get; private set; } public ProvinceLue Montree { get; private set; } public string Absence { get; private set; }
        public bool EnVol => vol != null && !vol.IsCompleted;
        public void Choisir(long? cellule) { if (Cellule == cellule) return; Cellule = cellule; Montree = null; Absence = null; relire = true; }
        public void Relire() => relire = true;

        // Rend vrai si ce qui se montre a changé.
        public bool Pas(string maison, double maintenant)
        {
            if (pour != maison) { pour = maison; relire = true; } bool change = false;
            if (vol != null && vol.IsCompleted)
            {
                var fini = vol; vol = null; if (fini.IsFaulted) { Absence = fini.Exception.GetBaseException().Message; change = true; }
                else if (fini.Result.cellule == Cellule && fini.Result.maison == pour) { var lue = fini.Result.lue; change = Absence != lue.Absence || lue.Presente && !ReferenceEquals(Montree, lue.Donnees); if (lue.Presente) Montree = lue.Donnees; Absence = lue.Absence; }
            }
            if (Cellule is long c && vol == null && (relire || maintenant >= prochaine)) { relire = false; prochaine = maintenant + PERIODE_S; string id = pour; vol = Task.Run(() => (c, id, lire(c, id))); }
            return change;
        }
    }

    // La page de la province choisie : la vue de son bourg avec les armes de son pays, ses gens et ce qu'ils ont à manger, les gestes que le joueur peut y faire, le siège qui la
    // tient, ses lieux,
    // ses bâtiments, son grain et ce qui la modifie. Un geste impossible est éteint, et son infobulle dit pourquoi. Un lieu que le monde ne nomme pas ne porte pas de nom :
    // sa place autour du bourg suffit.
    public sealed class PageDeProvince
    {
        public const string NOM = "Province", AMELIORER = "Améliorer la province", LEVER = "Lever l'ost", DECLARER = "Déclarer la guerre", PAIX = "Proposer la paix", VOISIN = "Voir ce pays", VILLE = "Entrer dans la ville", PLAN = "Plan du bourg", CENTRER = "Centrer la carte", FERMER = "Fermer la province", ROUVRIR = "Rouvrir la province", REPARER = "Réparer les murs", ASSIEGEANT = "Assiégeant", DEMAIN = "C'est ordonné pour demain.", SPECIALITE = "Spécialité", BATIMENTS = "Bâtiments", BATIR = "Bâtir", PLACE_LIBRE = "Place libre", RETOUR = "Retour à la province";
        readonly EtatDuPays e; readonly MainDuJoueur m; readonly LectureDeProvince lecture; readonly Func<long, string> relief; readonly Func<string, Color> couleur; readonly Func<long, CelluleDuPaysage> paysage; readonly PhotosDeProvince photos; PiecesDeProvince pieces; PiecesDeProvince.RangeeDeChiffres duSiege; (long cellule, long jour)? reparee; (long cellule, bool specialite)? liste;
        public readonly Page Page;
        // Le lieu dont la souris survole la carte, terre et rang ; nul sinon. La carte de la province l'entoure.
        public (long cellule, long rang)? Survole { get; private set; }

        // `relief` : la classe de relief servie d'une terre ; `couleur` : celle que la carte donne à un pays ; `paysage` : ce qui y est bâti ; `photos` : les images prises dans la carte.
        // Sans eux, la page garde ses places et ne montre pas ce qu'elle ignore.
        public PageDeProvince(EtatDuPays etat, MainDuJoueur main, LectureDeProvince lecture, Func<long, string> relief = null, Func<string, Color> couleur = null, Func<long, CelluleDuPaysage> paysage = null, PhotosDeProvince photos = null)
        {
            e = etat; m = main; this.lecture = lecture; this.relief = relief ?? (_ => null); this.couleur = couleur ?? (_ => SocleInterface.Couleur("papier")); this.paysage = paysage ?? (_ => null); this.photos = photos;
            Page = new Page(NOM, "Cabinet/bourg", null, new Onglet("La province", "Cabinet/bourg", Province)) { Titre = () => P?.Nom ?? (lecture.Cellule is long c ? e.NomDuLieu(c) : NOM), Icone = () => P == null ? "Cabinet/bourg" : P.CellId == e.Siege ? "Cabinet/capitale" : P.Tenue == TenueDuBourg.Vassal ? "Cabinet/ecu" : "Cabinet/bourg" };
        }

        ProvinceLue P => lecture.Montree;
        bool Absente(Feuille f) { if (P != null) return false; f.Note(lecture.Absence == null ? MotsDuPays.EN_LECTURE : "Le monde ne dit rien de cette terre."); return true; }

        void Province(Feuille f)
        {
            if (Absente(f)) return; var p = P; string pays = e.Carte?.PaysDuLieu(p.CellId, 0);
            if (duSiege == null || pieces.Parent != f.Cadre) duSiege = new PiecesDeProvince.RangeeDeChiffres(f.Cadre, f.Largeur); if (pieces == null || pieces.Parent != f.Cadre) pieces = new PiecesDeProvince(f.Cadre, f.Largeur, photos, rang => Survole = rang is int r && P != null ? (P.CellId, r) : ((long, long)?)null, rang => { if (P != null) m.Lieu(P.CellId, rang); });
            photos?.Montrer(p.CellId); Tete(p, pays); f.Piece(pieces.Vue.Cadre, PiecesDeProvince.VueDeProvince.HAUTEUR); Chiffres(p); f.Piece(pieces.Chiffres.Cadre, PiecesDeProvince.RangeeDeChiffres.HAUTEUR); Alertes(f, p); f.Gestes(Gestes(p, pays)); Siege(f, p);
            // Ce qui peut se bâtir s'ouvre sous les places et prend celle du reste de la page.
            if (liste?.cellule != p.CellId || !Sienne(p)) liste = null; if (liste is (_, bool specialite)) { Places(f, p); ABatir(f, p, specialite); return; }
            f.Section("Lieux", TexteDuMonde.Nombre(p.Lieux.Count)); f.Piece(pieces.Lieux.Cadre, pieces.Lieux.Ecrire(Lieux(p, pays))); Places(f, p); f.Section("Grain", "par jour"); Grain(p.Grain); f.Piece(pieces.Grain.Cadre, PiecesDeProvince.BarresDuGrain.HAUTEUR);
            f.Section("Modificateurs"); if (p.Modificateurs.Count == 0) f.Note("Aucun."); else f.Piece(pieces.Modificateurs.Cadre, pieces.Modificateurs.Ecrire(p.Modificateurs.Select(s => Modificateur(p, s)).ToList()));
        }
        // Le rang du lieu dont la carte est allumée comme choisie ; nul sans.
        public int? LieuAllume => pieces?.Lieux.Choisi;
        // Le lieu que la carte désigne et celui qu'elle a choisi, terre et rang : leurs cartes s'allument. À chaque image.
        public void Eclairer((long cellule, long rang)? designe, (long cellule, long rang)? choisi) { if (pieces == null || P == null) return; int? Ici((long cellule, long rang)? l) => l is (long c, long r) && c == P.CellId ? (int)r : (int?)null; pieces.Lieux.Eclairer(Ici(designe), Ici(choisi)); }

        // --- La tête : à qui est la province, et ses chiffres ----------------------------------------------------------------------------------------

        void Tete(ProvinceLue p, string pays)
        {
            string seigneur = MotsDuPays.Seigneur(p.Seigneur), suzerain = e.Carte?.SuzerainDe(pays); var b = DuPays(pays); if (suzerain != null) b.Ligne("Vassal de", e.Carte.NomDuPays(suzerain) ?? "un pays sans nom"); if (e.Carte?.HabitantsDu(pays) is long n) b.Ligne("Habitants du pays", TexteDuMonde.Nombre(n)); b.Ligne("Seigneur du bourg", seigneur);
            // Les autres pays de la province, chacun avec les lieux qu'il y tient et leurs habitants.
            var autres = new List<(Texture, Bulle)>(); if (e.Carte != null) foreach (var siens in p.Lieux.GroupBy(l => e.Carte.PaysDuLieu(p.CellId, l.Rang) ?? "").Where(g => g.Key != (pays ?? "")).OrderByDescending(g => g.Sum(l => l.Habitants)))
                autres.Add((Ecu(siens.Key), (siens.Key.Length == 0 ? new Bulle(MotsDuPays.Phrase(DossierTerritoire.LIEUX_SANS_MAITRE).TrimEnd('.')) : DuPays(siens.Key)).Ligne("Ses lieux ici", TexteDuMonde.Nombre(siens.Count())).Ligne("Leurs habitants", TexteDuMonde.Nombre(siens.Sum(l => l.Habitants)))));
            pieces.Vue.Ecrire(b.Titre, seigneur, pays == null ? null : Ecu(pays), b, autres);
        }
        // Le nom d'un pays et son blason.
        Bulle DuPays(string pays) => new Bulle(e.Carte == null ? DossierTerritoire.PAYS_EN_LECTURE : e.Carte.NomDuPays(pays) ?? DossierTerritoire.SANS_ETAT, e.Armes?.De(pays)?.Blason is string dit ? MotsDuPays.Phrase(dit) : null);
        Texture Ecu(string pays) => string.IsNullOrEmpty(pays) ? Blasons.Uni(SocleInterface.Couleur("metal")) : Blasons.De(e.Armes, pays, couleur(pays));

        void Chiffres(ProvinceLue p)
        {
            var jours = p.Grain.ReserveJours; var ton = e.Cas("famine", p.CellId) != null ? Ton.Mauvais : e.Cas("reserve", p.CellId) != null ? Ton.Attention : Ton.Titre; string classe = relief(p.CellId), dit = classe == null ? MotsDuPays.ABSENTE : MotsDuPays.Phrase(classe.Replace('_', ' ')).TrimEnd('.');
            var recolte = new Bulle("Récolte"); if (p.Grain.RecolteKg is double kg) recolte.Ligne("Par jour", MotsDuPays.Masse(kg)).Ligne("Moyenne de", TexteDuMonde.Jours(p.Grain.Jours)); else recolte.Non(MotsDuPays.NON_COMMENCE);
            pieces.Chiffres.Ecrire(("ModesDeCarte/population", TexteDuMonde.Nombre(p.Habitants), Ton.Titre, DesHabitants(p)), ("ModesDeCarte/vivres", MotsDuPays.Duree(jours), ton, new Bulle("Réserve des habitants").Ligne("Grain", MotsDuPays.Masse(p.Grain.ReserveKg)).Ligne("À manger pour", MotsDuPays.Duree(jours), ton)),
                ("BarreDuPays/grain", p.Grain.RecolteKg is double r ? MotsDuPays.Masse(r) : MotsDuPays.ABSENTE, Ton.Titre, recolte), ("ModesDeCarte/relief", dit, Ton.Titre, new Bulle("Relief").Ligne("Le plus présent", dit).Ligne("Surface", TexteDuMonde.Nombre((long)Math.Round(p.SurfaceKm2)) + " km²")));
        }
        // Ce que le monde signale sur cette terre, du plus grave au moins grave, une ligne par sorte : plusieurs cas se comptent, et l'infobulle les nomme. Un
        // siège a sa partie plus bas ; une bataille s'ouvre d'un clic.
        void Alertes(Feuille f, ProvinceLue p)
        {
            if (e.Alertes != null) foreach (var a in e.Alertes.Alertes)
            {
                if (a.Sorte == "siege" && e.SiegeDevant(p.CellId) != null) continue;
                var ici = a.Cas.Where(c => c.CellId == p.CellId).ToList(); if (ici.Count == 0) continue; var b = ici.Count == 1 ? new Bulle(a.Nom, MotsDuPays.Phrase(ici[0].Dit)) : new Bulle(a.Nom); if (ici.Count > 1) foreach (var c in ici) b.Ligne(Court(c.Lieu, p.Nom), c.Mesure);
                f.Ligne(MotsDuPays.IconeDAlerte(a.Sorte), ici.Count == 1 ? Signalee(a, ici[0], p) : a.Nom, ici.Count == 1 ? ici[0].Mesure : TexteDuMonde.Nombre(ici.Count) + " cas", MotsDuPays.TonDe(a.Gravite), b, ici[0].Bataille is long bataille && e.Bataille(bataille) != null ? () => m.Bataille(bataille) : (Action)null);
            }
        }
        // Un siège devant cette terre : qui l'assiège et avec combien d'hommes, ce qui la défend, et ce qu'on bâtit contre elle.
        void Siege(Feuille f, ProvinceLue p)
        {
            if (!(e.SiegeDevant(p.CellId) is SiegeLu s)) return; bool mienne = e.EstDesSiens(s.Defenseur); long? sienne = e.Ordres?.Armees.FirstOrDefault(a => a.Siege == p.CellId)?.Identifiant; var devant = e.Armees?.Armees.Where(a => a.Siege == p.CellId).ToList(); f.Section("Siège", "depuis " + PagesDuPays.Depuis(e, s));
            f.Rangee(ASSIEGEANT, 30, PagesDuPays.DuSiege(e, s), sienne is long armee ? () => m.Armee(armee) : (Action)null, false, Case.Ecu(Ecu(CarteDeLaGuerre.PaysDeLaMaison(e.Carte, s.Assiegeant)), 18), Case.Libelle(e.NomDe(s.Assiegeant)), Case.Icone("BarreDuPays/hommes"), Case.Valeur(devant == null ? MotsDuPays.ABSENTE : TexteDuMonde.Nombre(devant.Sum(a => a.Hommes)), mienne ? Ton.Mauvais : Ton.Titre));
            f.Piece(duSiege.Cadre, PiecesDeProvince.RangeeDeChiffres.HAUTEUR); duSiege.Ecrire(MotsDeLaGuerre.DuSiege(s, mienne)); if (MotsDeLaGuerre.Prochain(s.Travaux) is (string signe, string nom)) f.Ligne(signe, nom, MotsDeLaGuerre.Dans(s.Travaux.JoursRestants), Ton.Normal, MotsDeLaGuerre.DuProchain(s.Travaux));
        }
        // La faim et une réserve basse sont d'un seul lieu, quand le grain de la page est celui de toute la terre : la ligne nomme ce lieu.
        static readonly string[] D_UN_LIEU = { "famine", "reserve" };
        static string Signalee(AlerteLue a, CasDAlerte c, ProvinceLue p)
        {
            if (!D_UN_LIEU.Contains(a.Sorte) || c.Rang == null) return a.Nom; if (c.Rang == 0) return a.Nom + " au bourg"; string lieu = Court(c.Lieu, p.Nom); return a.Nom + ", " + (lieu.StartsWith("Campagne, ", StringComparison.Ordinal) ? lieu.Substring("Campagne, ".Length) : lieu);
        }
        Bulle DesHabitants(ProvinceLue p)
        {
            long bourg = p.Lieux.Where(l => l.Rang == 0).Sum(l => l.Habitants); return new Bulle("Habitants").Ligne("Au bourg", TexteDuMonde.Nombre(bourg)).Ligne("Aux campagnes", TexteDuMonde.Nombre(p.Habitants - bourg)).Ligne("Lieux", TexteDuMonde.Nombre(p.Lieux.Count));
        }

        // --- Les gestes ----------------------------------------------------------------------------------------------------------------------------

        Geste[] Gestes(ProvinceLue p, string pays)
        {
            var gestes = new List<Geste>(); long cellule = p.CellId; bool capitale = e.Maison != null && cellule == e.Siege; string tete = e.TeteDuPays(pays), adverse = e.MaisonDuPays(tete), nom = e.Carte?.NomDuPays(tete) ?? p.Nom, tenant = e.MaisonDuPays(pays);
            if (p.Amelioration != null) { var a = p.Amelioration; gestes.Add(new Geste(AMELIORER, "Cabinet/ameliorer", () => m.Ordonner(ClientProvince.Ameliorer(e.Maison, cellule), "Amélioration " + DossierTerritoire.De(p.Nom)), DeLAmelioration(a)).Si(MotsDuPays.Raison(a.Refus, e.Maison))); }
            if (capitale) { gestes.Add(new Geste(VILLE, "Cabinet/ville", () => m.Ville(), new Bulle(VILLE)).Si(m.RefusDeLaVille())); gestes.Add(new Geste(LEVER, "AlertesEtOrdres/camp", () => m.Ouvrir(PagesDuPays.ARMEES), new Bulle(LEVER, null, "F4"))); }
            if (p.Peste != null && p.Tenue == TenueDuBourg.Vous) gestes.Add(Barrieres(p.Peste, cellule, p.Nom)); if (p.Tenue == TenueDuBourg.Vous && m.Reparation(cellule) is DevisDeChantier murs && murs.Chiffre) gestes.Add(Reparer(murs, cellule));
            if (tenant != null && !e.EstDesSiens(tenant)) gestes.Add(new Geste(VOISIN, "Cabinet/diplomatie", () => m.Pays(tenant), new Bulle(e.Carte.NomDuPays(pays) ?? p.Nom, "Ce qu'il pense de vous, ses forces et ce qui vous lie.")));
            // La paix se fait entre ceux qui mènent la guerre : un allié ne la propose pas.
            if (e.GuerreAvec(adverse) is GuerreEnCours guerre) { if (guerre.Mene(e.Maison)) { string mene = guerre.Adversaire(e.Maison); gestes.Add(new Geste(PAIX, "AlertesEtOrdres/paix", () => m.Paix(mene), new Bulle(PAIX).Ligne("À", e.NomDe(mene)))); } }
            else if (p.Declaration != null && p.Seigneur != null)
            {
                var d = p.Declaration; string raison = d.Raison == null ? null : MotsDuPays.Phrase(d.Raison); var b = new Bulle(DECLARER, raison).Ligne("À", nom); if (e.Carte?.HabitantsDu(tete) is long n) b.Ligne("Ses habitants", TexteDuMonde.Nombre(n)); if (e.Terres != null) b.Ligne("Les vôtres", TexteDuMonde.Nombre(e.Terres.Habitants)); string seigneur = p.Seigneur.Id;
                gestes.Add(new Geste(DECLARER, "AlertesEtOrdres/defi", () => m.Confirmer("guerre " + adverse, DECLARER, "AlertesEtOrdres/defi", raison, IntentionsDeGuerre.Declarer(e.Maison, seigneur), "Guerre déclarée", null, b), b).Si(MotsDuPays.Raison(d.Refus, e.Maison)).Grave());
            }
            gestes.Add(new Geste(PLAN, "Cabinet/plan", () => m.Bourg(cellule), PLAN + ".")); gestes.Add(new Geste(CENTRER, "Cabinet/centrer", () => m.Voir(cellule), "Ramène la vue sur cette terre.")); return gestes.ToArray();
        }
        // Contre la peste : fermer les chemins de la province, ou les rouvrir. Un geste déjà déposé attend demain.
        Geste Barrieres(PesteLue s, long cellule, string nom)
        {
            string titre = s.Fermee ? ROUVRIR : FERMER; var b = new Bulle(titre).Ligne("Commerce", s.Fermee ? "reprend" : "arrêté", s.Fermee ? Ton.Bon : Ton.Mauvais).Ligne("Récolte", MotsDuPays.PourCent(s.Fermee ? -s.Recolte : s.Recolte), s.Fermee ? Ton.Bon : Ton.Mauvais); if (s.JoursAvantOuverture is long j) b.Ligne("Sinon, rouvre dans", TexteDuMonde.Jours(j));
            return new Geste(titre, s.Fermee ? "Cabinet/chemins" : "AlertesEtOrdres/cadenas", () => m.Ordonner(ClientProvince.Fermer(e.Maison, cellule, !s.Fermee), (s.Fermee ? "Réouverture " : "Fermeture ") + DossierTerritoire.De(nom)), b).Si(s.Commandee == !s.Fermee ? DEMAIN : MotsDuPays.Raison(s.Refus, e.Maison));
        }
        // Relever ce qu'un assaut a percé, au prix que le monde en dit. Il n'en dit un que d'une place abîmée où personne n'y travaille : ouvert, le chantier se lit parmi les autres.
        Geste Reparer(DevisDeChantier d, long cellule)
        {
            var b = new Bulle(REPARER, d.Dit).Ligne("Durée", TexteDuMonde.Jours(d.Jours)).Ligne("Ouvriers", TexteDuMonde.Nombre(d.BrasParJour) + " par jour").Ligne("Grain des journées", MotsDuPays.Masse(d.GrainKg)); if (d.PierreKg > 0) b.Ligne("Pierre", MotsDuPays.Masse(d.PierreKg)); if (d.BoisKg > 0) b.Ligne("Bois", MotsDuPays.Masse(d.BoisKg)); if (d.PlanchesKg > 0) b.Ligne("Planches", MotsDuPays.Masse(d.PlanchesKg));
            return new Geste(REPARER, MotsDeLaGuerre.RELEVER, () => m.Ordonner(ClientCite.Reparer(e.Maison, cellule), d.Nom, () => { reparee = (cellule, e.Tick); m.Recrire(); }), b).Si(reparee == (cellule, e.Tick) ? DEMAIN : MotsDuPays.Raison(d.Refus, e.Maison));
        }
        static Bulle DeLAmelioration(AmeliorationLue a)
        {
            var b = new Bulle(AMELIORER).Ligne(a.Effet.Grandeur, MotsDuPays.PourCent(a.Effet.Valeur), Ton.Bon).Ligne("Coûte", TexteDuMonde.Nombre((long)Math.Ceiling(a.Cout)) + " de " + a.Reserve.ToLowerInvariant()); if (a.Places > 0) b.Ligne("Places à bâtir", "+" + TexteDuMonde.Nombre(a.Places), Ton.Bon); if (a.Niveau > 0) b.Ligne("Déjà améliorée", TexteDuMonde.Nombre(a.Niveau) + " fois"); if (a.Commandees > 0) b.Ligne("Commandée pour demain", TexteDuMonde.Nombre(a.Commandees)); return b;
        }

        // --- Le grain ------------------------------------------------------------------------------------------------------------------------------

        // Ce qui entre et ce qui sort, à la même échelle. Avant le premier jour joué, seul ce que les habitants mangent est connu.
        void Grain(GrainDeProvince g)
        {
            bool lue = g.RecolteKg != null; double recolte = g.RecolteKg ?? 0, recu = g.RecuKg ?? 0, mange = g.MangeKg, pris = g.PreleveKg ?? 0, envoye = g.EnvoyeKg ?? 0, entre = recolte + recu, sort = mange + pris + envoye, echelle = Math.Max(entre, sort); string Dit(double kg) => lue ? MotsDuPays.Flux(kg) : MotsDuPays.ABSENTE;
            pieces.Grain.Ecrire(0, echelle, Dit(entre), Ton.Bon, new Bulle("Ce qui entre").Ligne("Récolté", Dit(recolte)).Ligne("Reçu des voisines", Dit(recu)), new PartDeBarre(recolte, "mousse"), new PartDeBarre(recu, "vert-de-gris"));
            pieces.Grain.Ecrire(1, echelle, MotsDuPays.Flux(-sort), sort > entre && lue ? Ton.Mauvais : Ton.Normal, new Bulle("Ce qui sort").Ligne("Mangé", MotsDuPays.Flux(-mange)).Ligne("Pris par ses seigneurs", Dit(-pris)).Ligne("Envoyé aux voisines", Dit(-envoye)), new PartDeBarre(mange, "or-clair"), new PartDeBarre(pris, "cuivre"), new PartDeBarre(envoye, "accent"));
        }

        // --- Les bâtiments et les modificateurs ----------------------------------------------------------------------------------------------------

        // Le joueur bâtit dans une province dont son pays tient le bourg, lui ou un de ses vassaux.
        static bool Sienne(ProvinceLue p) => p.Maison != null && (p.Tenue == TenueDuBourg.Vous || p.Tenue == TenueDuBourg.Vassal);
        static float? Avance(BatimentServi b) => b.Etat == EtatDuBatiment.Chantier && b.TravailRequis > 0 ? (float)b.TravailFourni.Value / b.TravailRequis.Value : (float?)null;

        // Ce que la province porte, la spécialité d'abord, puis ses places libres ; et la spécialité, ce qu'elle vend ou qu'elle est à choisir. Chez un autre, seul ce qui y est se montre.
        void Places(Feuille f, ProvinceLue p)
        {
            bool sienne = Sienne(p); f.Section(BATIMENTS, sienne ? TexteDuMonde.Nombre(p.Places.Prises) + " sur " + TexteDuMonde.Nombre(p.Places.Toutes) + " places" : null); var la = p.Batiments.Where(b => b.Etat != EtatDuBatiment.Absent).OrderBy(b => b.Specialite ? 0 : 1).ToList();
            var places = la.Select(b => new PlaceMontree { Nom = b.Nom, Icone = MotsDuPays.IconeDuBatiment(b.Nature), Bulle = DuBatiment(b), Part = Avance(b), Commandee = b.Etat == EtatDuBatiment.Commande, Specialite = b.Specialite }).ToList(); bool batir = liste == (p.CellId, false);
            for (long k = p.Places.Prises; sienne && k < p.Places.Toutes; k++) { bool premiere = k == p.Places.Prises; string nom = premiere ? BATIR : PLACE_LIBRE; places.Add(new PlaceMontree { Libre = new Geste(nom, "Cabinet/plus", () => Ouvrir(p.CellId, false), new Bulle(nom)).Tenu(batir && premiere) }); } if (places.Count == 0) { f.Note("Aucun."); return; } f.Piece(pieces.Places.Cadre, pieces.Places.Ecrire(places));
            var faite = la.FirstOrDefault(b => b.Specialite); if (faite == null) { if (sienne) f.Rangee(SPECIALITE, Pieces.LIGNE, new Bulle(SPECIALITE, "Ce que la province fait mieux que d'autres, et que ses marchands vendent au loin. Une seule par province."), () => Ouvrir(p.CellId, true), liste == (p.CellId, true), Case.Icone("Cabinet/terres"), Case.Libelle(SPECIALITE), Case.Valeur("à choisir", Ton.Attention)); return; }
            string icone = MotsDuPays.IconeDuBatiment(faite.Nature); if (Avance(faite) is float fait) f.Jauge(icone, faite.Nom, fait, MotsDuPays.Part(fait), Ton.Normal, DuBatiment(faite)); else if (faite.Etat == EtatDuBatiment.Commande) f.Ligne(icone, faite.Nom, "ouvre demain", Ton.Section, DuBatiment(faite)); else f.Ligne(icone, faite.Nom, faite.Vente == null ? "rien ne se vend" : sienne ? Gain(faite) + " par an" : faite.Vente.Marche, faite.Vente == null ? Ton.Attention : sienne ? Ton.Bon : Ton.Normal, DuBatiment(faite));
        }
        // Ouvre une liste, ou referme celle qui l'était.
        void Ouvrir(long cellule, bool specialite) { liste = liste == (cellule, specialite) ? ((long, bool)?)null : (cellule, specialite); m.Recrire(); }

        // Ce qui peut se bâtir ici, un par ligne : ce qu'il donne et ce qu'il coûte. Un clic l'ordonne ; éteint, son infobulle dit ce qui manque.
        void ABatir(Feuille f, ProvinceLue p, bool specialite)
        {
            var offerts = p.Batiments.Where(b => b.Specialite == specialite && b.Etat == EtatDuBatiment.Absent).ToList(); f.Section(specialite ? SPECIALITE : BATIR, specialite ? "florins, et gain par an" : "florins"); if (offerts.Count == 0) f.Note("Tout y est déjà."); float noms = 0, prix = 0, gain = 0;
            // Les noms, les prix et les gains prennent la place qu'il leur faut ; ce que chacun donne a tout le reste, et se lit entier.
            foreach (var b in offerts) { noms = Mathf.Max(noms, f.Mesurer(b.Nom)); prix = Mathf.Max(prix, f.Mesurer(Prix(b))); gain = Mathf.Max(gain, f.Mesurer(Rapport(b))); }
            foreach (var b in offerts)
            {
                string refus = MotsDuPays.Raison(b.Refus, e.Maison) ?? (b.CoutKg == null ? MotsDuPays.NON_COMMENCE : null), nature = b.Nature, nom = b.Nom; long cellule = p.CellId; Action batir = refus != null ? (Action)null : () => m.Ordonner(ClientProvince.Batir(e.Maison, cellule, nature), nom + " à " + p.Nom, () => { liste = null; m.Recrire(); }); var ton = refus == null ? Ton.Normal : Ton.Sourd;
                var cases = new List<Case> { Case.Icone(MotsDuPays.IconeDuBatiment(nature)).Eteindre(refus != null), Case.Libelle(nom, refus == null ? Ton.Titre : Ton.Sourd).Large(noms), Case.Libelle(specialite ? b.Vente?.Marche ?? "" : b.Effets.Count > 0 ? b.Effets[0].Grandeur + " " + MotsDuPays.PourCent(b.Effets[0].Valeur) : "", ton), Case.Valeur(Prix(b), ton, prix) };
                if (specialite) cases.Add(Case.Valeur(Rapport(b), refus == null ? Ton.Bon : Ton.Sourd, gain)); f.Rangee(nom, Pieces.LIGNE, DuBatiment(b).Non(refus), batir, false, cases.ToArray());
            }
            f.Rangee(RETOUR, Pieces.LIGNE, new Bulle(RETOUR), () => { liste = null; m.Recrire(); }, false, Case.Icone("Cabinet/croix"), Case.Libelle(RETOUR));
        }
        // Le prix, et ce que l'impôt en porte par an au trésor du prince : la liste dit une fois pour toutes que ce sont des florins.
        static string Prix(BatimentServi b) => b.Florins is double v ? Compte(v) : "";
        static string Rapport(BatimentServi b) => b.Vente == null ? "" : "+" + Compte(b.Vente.AuTresor);
        static string Gain(BatimentServi b) => b.Vente == null ? "" : "+" + Florins(b.Vente.AuTresor);
        static Bulle DuBatiment(BatimentServi b)
        {
            var d = new Bulle(b.Nom, MotsDuPays.Phrase(b.Dit)); foreach (var x in b.Effets) d.Ligne(x.Grandeur, MotsDuPays.PourCent(x.Valeur), MotsDuPays.TonDuModificateur(x.Cle, x.Valeur)); bool la = b.Etat == EtatDuBatiment.Bati; if (b.Vente != null) { d.Ligne(la ? "Se vend à" : "Se vendrait à", b.Vente.Marche).Ligne(la ? "Le bourg en vend" : "Le bourg en vendrait", Florins(b.Vente.FlorinsParAn) + " par an"); if (b.Vente.AuTresor > 0) d.Ligne(la ? "Votre impôt en prend" : "Votre impôt en prendrait", Florins(b.Vente.AuTresor) + " par an", Ton.Bon); }
            if (b.Etat == EtatDuBatiment.Chantier && b.TravailRequis > 0) d.Ligne("Fait", MotsDuPays.Part((double)b.TravailFourni.Value / b.TravailRequis.Value)); else if (b.Etat == EtatDuBatiment.Commande) d.Ligne("Chantier", "ouvre demain"); else if (b.Etat == EtatDuBatiment.Absent && b.CoutKg is double kg) { if (b.Florins is double prix) d.Ligne("Coûte", Florins(prix)); d.Ligne("Grain des journées", MotsDuPays.Masse(kg)).Ligne("Durée", TexteDuMonde.Jours(b.Jours ?? 0)); } return d;
        }
        static string Compte(double v) => TexteDuMonde.Nombre((long)Math.Round(v)); static string Florins(double v) => Compte(v) + " fl.";

        static (string icone, Ton ton, Bulle bulle) Modificateur(ProvinceLue p, ModificateurDeProvince s)
        {
            var b = new Bulle(s.Nom, MotsDuPays.Phrase(s.Source)); foreach (var x in s.Effets) { if (x.Bourg is double v) b.Ligne(x.Grandeur + " au bourg", MotsDuPays.PourCent(v), MotsDuPays.TonDuModificateur(x.Cle, v)); if (x.AilleursMin is double bas && x.AilleursMax is double haut) b.Ligne(x.Grandeur + " autour", bas == haut ? MotsDuPays.PourCent(bas) : MotsDuPays.PourCent(bas) + " à " + MotsDuPays.PourCent(haut), MotsDuPays.TonDuModificateur(x.Cle, haut)); }
            if (s.ResteJours is long reste) b.Ligne("Encore", TexteDuMonde.Jours(reste)); var bati = p.Batiments.FirstOrDefault(x => x.Nom == s.Nom); var premier = s.Effets.FirstOrDefault(); double Valeur(EffetDeProvince x) => x?.Bourg ?? x?.AilleursMax ?? 0;
            return (bati == null ? MotsDuPays.IconeDuModificateur(premier?.Cle) : MotsDuPays.IconeDuBatiment(bati.Nature), premier == null ? Ton.Sourd : MotsDuPays.TonDuModificateur(premier.Cle, Valeur(premier)), b);
        }

        // Le nom d'une campagne répète celui de son bourg, que la page porte déjà en titre.
        static string Court(string nom, string bourg) { string s = MotsDuPays.Phrase(nom).TrimEnd('.'), debut = "Campagne " + DossierTerritoire.De(bourg); return s.StartsWith(debut, StringComparison.OrdinalIgnoreCase) && s.Length > debut.Length ? "Campagne" + s.Substring(debut.Length) : s; }

        // --- Les lieux -----------------------------------------------------------------------------------------------------------------------------

        // Ce qui est bâti dans un lieu, par la sorte que sert le paysage.
        static (string icone, string mot) Bati(string sorte) => sorte == PaysageLu.VILLE ? ("Cabinet/murs", "Ville close") : sorte == PaysageLu.BOURG ? ("Cabinet/bourg", "Bourg") : ("Cabinet/maisons", "Village");

        List<LieuMontre> Lieux(ProvinceLue p, string duBourg)
        {
            var lieux = new List<LieuMontre>(p.Lieux.Count); var cellule = paysage(p.CellId);
            foreach (var l in p.Lieux)
            {
                var vu = cellule != null && l.Rang < cellule.Lieux.Count ? cellule.Lieux[(int)l.Rang] : null; string pays = e.Carte?.PaysDuLieu(p.CellId, l.Rang), place = MotsDuPays.PlaceAuPays(l.Nom); var (icone, mot) = Bati(vu != null ? vu.Sorte : l.Rang == 0 ? PaysageLu.BOURG : PaysageLu.VILLAGE); if (vu != null && vu.Chateau) mot += " et château";
                var b = place == null ? new Bulle(MotsDuPays.Phrase(l.Nom).TrimEnd('.'), mot + ".") : new Bulle(mot, MotsDuPays.Phrase(place)); if (e.Carte != null) b.Ligne("Pays", e.Carte.NomDuPays(pays) ?? DossierTerritoire.SANS_ETAT); b.Ligne("Habitants", TexteDuMonde.Nombre(l.Habitants)).Ligne("À manger pour", MotsDuPays.Duree(l.ReserveJours));
                var montre = new LieuMontre { Rang = (int)l.Rang, Nom = place == null ? b.Titre : MotsDuPays.PlaceCourte(place), Habitants = TexteDuMonde.Nombre(l.Habitants), Reserve = MotsDuPays.Duree(l.ReserveJours), Ton = Ton.Sourd, Ecu = e.Carte == null || pays == duBourg ? null : Ecu(pays), Bulle = b };
                montre.Signes.Add(icone); if (vu != null) { if (vu.Chateau) montre.Signes.Add("Cabinet/chateau"); foreach (string etat in vu.Etats) { montre.Faits.Add(MotsDuPays.IconeDAlerte(etat)); b.Ligne(MotsDuPays.EtatDuLieu(etat), null, etat == PaysageLu.CHANTIER ? Ton.Normal : Ton.Mauvais); } }
                lieux.Add(montre);
            }
            return lieux;
        }
    }
}
