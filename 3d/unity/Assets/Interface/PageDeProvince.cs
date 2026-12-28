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
                else if (fini.Result.cellule == Cellule && fini.Result.maison == pour) { var lue = fini.Result.lue; if (lue.Presente) { Montree = lue.Donnees; Absence = null; } else Absence = lue.Absence; change = true; }
            }
            if (Cellule is long c && vol == null && (relire || maintenant >= prochaine)) { relire = false; prochaine = maintenant + PERIODE_S; string id = pour; vol = Task.Run(() => (c, id, lire(c, id))); }
            return change;
        }
    }

    // La page de la province choisie : à qui elle est, ses gens et ce qu'ils ont à manger, ce qu'elle récolte face à ce qu'elle mange, ses bâtiments, ce qui la
    // modifie, et les gestes que le joueur peut y faire. Un geste impossible est éteint, et son infobulle dit pourquoi.
    public sealed class PageDeProvince
    {
        public const string NOM = "Province", AMELIORER = "Améliorer la province", LEVER = "Lever l'ost", DECLARER = "Déclarer la guerre", PAIX = "Proposer la paix", VILLE = "Entrer dans la ville", PLAN = "Plan du bourg", CENTRER = "Centrer la carte", FERMER = "Fermer la province", ROUVRIR = "Rouvrir la province";
        const double ANNEE = 365;
        readonly EtatDuPays e; readonly MainDuJoueur m; readonly LectureDeProvince lecture; readonly Func<long, string> relief; readonly Func<string, Color> couleur;
        public readonly Page Page;

        // `relief` : la classe de relief servie d'une terre ; `couleur` : celle que la carte donne à un pays.
        public PageDeProvince(EtatDuPays etat, MainDuJoueur main, LectureDeProvince lecture, Func<long, string> relief = null, Func<string, Color> couleur = null)
        {
            e = etat; m = main; this.lecture = lecture; this.relief = relief ?? (_ => null); this.couleur = couleur ?? (_ => SocleInterface.Couleur("papier"));
            Page = new Page(NOM, "Cabinet/bourg", null, new Onglet("La province", "Cabinet/bourg", Province), new Onglet("Ses lieux", "Cabinet/maisons", Lieux)) { Titre = () => P?.Nom ?? (lecture.Cellule is long c ? e.NomDuLieu(c) : NOM), Icone = () => P == null ? "Cabinet/bourg" : P.CellId == e.Siege ? "Cabinet/capitale" : P.Tenue == TenueDuBourg.Vassal ? "Cabinet/ecu" : "Cabinet/bourg" };
        }

        ProvinceLue P => lecture.Montree;
        bool Absente(Feuille f) { if (P != null) return false; f.Note(lecture.Absence == null ? MotsDuPays.EN_LECTURE : "Le monde ne dit rien de cette terre."); return true; }

        void Province(Feuille f)
        {
            if (Absente(f)) return; var p = P; string pays = e.Carte?.PaysDuLieu(p.CellId, 0); DuPays(f, p, pays); Alertes(f, p);
            f.Ligne("ModesDeCarte/population", "Habitants", TexteDuMonde.Nombre(p.Habitants), Ton.Normal, DesHabitants(p)); var jours = p.Grain.ReserveJours; var ton = e.Cas("famine", p.CellId) != null ? Ton.Mauvais : e.Cas("reserve", p.CellId) != null ? Ton.Attention : Ton.Normal;
            f.Jauge("ModesDeCarte/vivres", "Réserve", jours is double j ? (float)(j / ANNEE) : 0, MotsDuPays.Duree(jours), ton, new Bulle("Réserve des habitants").Ligne("Grain", MotsDuPays.Masse(p.Grain.ReserveKg)).Ligne("À manger pour", MotsDuPays.Duree(jours), ton), null, 62, 110);
            string classe = relief(p.CellId); f.Ligne("ModesDeCarte/relief", classe == null ? "Relief non servi" : MotsDuPays.Phrase(classe.Replace('_', ' ')).TrimEnd('.'), TexteDuMonde.Nombre((long)Math.Round(p.SurfaceKm2)) + " km²", Ton.Sourd);
            f.Gestes(Gestes(p, pays)); Grain(f, p.Grain);
            f.Section("Bâtiments"); f.Cartes(p.Batiments.Select(b => Batiment(p, b)).ToList()); f.Section("Modificateurs"); foreach (var s in p.Modificateurs) Modificateur(f, p, s); if (p.Modificateurs.Count == 0) f.Note("Aucun.");
        }

        void DuPays(Feuille f, ProvinceLue p, string pays)
        {
            string seigneur = MotsDuPays.Seigneur(p.Seigneur), nom = e.Carte?.NomDuPays(pays) ?? "Sans pays", suzerain = e.Carte?.SuzerainDe(pays);
            var b = new Bulle(nom); if (suzerain != null) b.Ligne("Vassal de", e.Carte.NomDuPays(suzerain) ?? "un pays sans nom"); if (e.Carte?.HabitantsDu(pays) is long n) b.Ligne("Habitants du pays", TexteDuMonde.Nombre(n)); b.Ligne("Seigneur du bourg", seigneur);
            f.Rangee("Pays", b, null, Case.Icone("Cabinet/ecu", Pieces.ICONE, pays == null ? (Color?)null : couleur(pays)), Case.Libelle(e.Carte == null ? MotsDuPays.EN_LECTURE : nom), Case.Valeur(seigneur, Ton.Sourd));
            string autres = DossierTerritoire.Autres(e.Carte, p.CellId, pays); if (autres != null) f.Ligne("Cabinet/terres", DossierTerritoire.PARTAGEE, autres, Ton.Normal, DuPartage(p, pays), () => m.Onglet(1));
        }
        // Les autres pays de la province, chacun avec les habitants des lieux qu'il y tient.
        Bulle DuPartage(ProvinceLue p, string pays)
        {
            var b = new Bulle(DossierTerritoire.PARTAGEE); foreach (var siens in p.Lieux.GroupBy(l => e.Carte.PaysDuLieu(p.CellId, l.Rang)).Where(g => g.Key != pays)) b.Ligne(e.Carte.NomDuPays(siens.Key) ?? DossierTerritoire.LIEUX_SANS_MAITRE, TexteDuMonde.Nombre(siens.Sum(l => l.Habitants)) + " habitants"); return b;
        }
        // Ce que le monde signale sur cette terre, du plus grave au moins grave, une ligne par sorte : plusieurs cas se comptent, et l'infobulle les nomme.
        void Alertes(Feuille f, ProvinceLue p)
        {
            if (e.Alertes != null) foreach (var a in e.Alertes.Alertes)
            {
                var ici = a.Cas.Where(c => c.CellId == p.CellId).ToList(); if (ici.Count == 0) continue; var b = ici.Count == 1 ? new Bulle(a.Nom, MotsDuPays.Phrase(ici[0].Dit)) : new Bulle(a.Nom); if (ici.Count > 1) foreach (var c in ici) b.Ligne(Court(c.Lieu, p.Nom), c.Mesure);
                f.Ligne(MotsDuPays.IconeDAlerte(a.Sorte), ici.Count == 1 ? Signalee(a, ici[0], p) : a.Nom, ici.Count == 1 ? ici[0].Mesure : TexteDuMonde.Nombre(ici.Count) + " cas", MotsDuPays.TonDe(a.Gravite), b);
            }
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
            var gestes = new List<Geste>(); long cellule = p.CellId; bool capitale = e.Maison != null && cellule == e.Siege; string tete = e.TeteDuPays(pays), adverse = e.MaisonDuPays(tete), nom = e.Carte?.NomDuPays(tete) ?? p.Nom;
            if (p.Amelioration != null) { var a = p.Amelioration; gestes.Add(new Geste(AMELIORER, "Cabinet/ameliorer", () => m.Ordonner(ClientProvince.Ameliorer(e.Maison, cellule), "Amélioration " + DossierTerritoire.De(p.Nom)), DeLAmelioration(a)).Si(MotsDuPays.Raison(a.Refus, e.Maison))); }
            if (capitale) { gestes.Add(new Geste(VILLE, "Cabinet/ville", () => m.Ville(), new Bulle(VILLE)).Si(m.RefusDeLaVille())); gestes.Add(new Geste(LEVER, "AlertesEtOrdres/camp", () => m.Ouvrir(PagesDuPays.ARMEES), new Bulle(LEVER, null, "F4"))); }
            if (p.Peste != null && p.Tenue == TenueDuBourg.Vous) gestes.Add(Barrieres(p.Peste, cellule, p.Nom));
            if (e.GuerreAvec(adverse) != null) gestes.Add(new Geste(PAIX, "AlertesEtOrdres/paix", () => m.Paix(adverse), new Bulle(PAIX).Ligne("À", nom)));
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
            return new Geste(titre, s.Fermee ? "Cabinet/chemins" : "AlertesEtOrdres/cadenas", () => m.Ordonner(ClientProvince.Fermer(e.Maison, cellule, !s.Fermee), (s.Fermee ? "Réouverture " : "Fermeture ") + DossierTerritoire.De(nom)), b).Si(s.Commandee == !s.Fermee ? "C'est ordonné pour demain." : MotsDuPays.Raison(s.Refus, e.Maison));
        }
        static Bulle DeLAmelioration(AmeliorationLue a)
        {
            var b = new Bulle(AMELIORER).Ligne(a.Effet.Grandeur, MotsDuPays.PourCent(a.Effet.Valeur), Ton.Bon).Ligne("Coûte", TexteDuMonde.Nombre((long)Math.Ceiling(a.Cout)) + " de " + a.Reserve.ToLowerInvariant()); if (a.Niveau > 0) b.Ligne("Déjà améliorée", TexteDuMonde.Nombre(a.Niveau) + " fois"); if (a.Commandees > 0) b.Ligne("Commandée pour demain", TexteDuMonde.Nombre(a.Commandees)); return b;
        }

        // --- Le grain ------------------------------------------------------------------------------------------------------------------------------

        // La récolte et ce qui se mange, à la même échelle : la plus longue des deux remplit sa jauge.
        static void Grain(Feuille f, GrainDeProvince g)
        {
            f.Section("Grain", "par jour"); double recolte = g.RecolteKg ?? 0, mange = g.MangeKg, max = Math.Max(recolte, mange); bool lue = g.RecolteKg != null; float Part(double kg) => max <= 0 ? 0 : (float)(kg / max);
            f.Jauge("BarreDuPays/grain", "Récolté", Part(recolte), lue ? MotsDuPays.Flux(recolte) : MotsDuPays.ABSENTE, Ton.Bon, null, null, 72, 110); f.Jauge("AlertesEtOrdres/famine", "Mangé", Part(mange), MotsDuPays.Flux(-mange), Ton.Normal, null, null, 72, 110); if (!lue) return;
            void Flux(string icone, string libelle, double kg) { if (Math.Round(kg) != 0) f.Ligne(icone, libelle, MotsDuPays.Flux(kg), MotsDuPays.TonDuFlux(kg)); }
            Flux("Cabinet/couronne", "Pris par ses seigneurs", -(g.PreleveKg ?? 0)); Flux("Cabinet/charrette", "Reçu des voisines", g.RecuKg ?? 0); Flux("Cabinet/chemins", "Envoyé aux voisines", -(g.EnvoyeKg ?? 0));
        }

        // --- Les bâtiments et les modificateurs ----------------------------------------------------------------------------------------------------

        Carte Batiment(ProvinceLue p, BatimentServi b)
        {
            bool absent = b.Etat == EtatDuBatiment.Absent, chantier = b.Etat == EtatDuBatiment.Chantier && b.TravailRequis > 0; string refus = !absent ? null : MotsDuPays.Raison(b.Refus, e.Maison) ?? (b.CoutKg == null ? MotsDuPays.NON_COMMENCE : null); string nature = b.Nature; long cellule = p.CellId;
            return new Carte { Geste = new Geste(b.Nom, MotsDuPays.IconeDuBatiment(nature), absent ? () => m.Ordonner(ClientProvince.Batir(e.Maison, cellule, nature), b.Nom + " à " + p.Nom) : (Action)null, DuBatiment(b)).Si(refus).Tenu(b.Etat == EtatDuBatiment.Bati),
                Etat = b.Etat == EtatDuBatiment.Bati ? "bâti" : b.Etat == EtatDuBatiment.Commande ? "commandé" : b.CoutKg is double kg ? MotsDuPays.Masse(kg) : "", Ton = b.Etat == EtatDuBatiment.Bati ? Ton.Bon : absent ? Ton.Sourd : Ton.Section, Part = chantier ? (float)b.TravailFourni.Value / b.TravailRequis.Value : (float?)null };
        }
        static Bulle DuBatiment(BatimentServi b)
        {
            var d = new Bulle(b.Nom, b.Effets.Count == 0 ? MotsDuPays.Phrase(b.Dit) : null); foreach (var x in b.Effets) d.Ligne(x.Grandeur, MotsDuPays.PourCent(x.Valeur), Ton.Bon);
            if (b.Etat == EtatDuBatiment.Chantier && b.TravailRequis > 0) d.Ligne("Fait", MotsDuPays.Part((double)b.TravailFourni.Value / b.TravailRequis.Value)); else if (b.Etat == EtatDuBatiment.Commande) d.Ligne("Chantier", "ouvre demain"); else if (b.Etat == EtatDuBatiment.Absent && b.CoutKg is double kg) d.Ligne("Coûte", MotsDuPays.Masse(kg) + " de grain").Ligne("Durée", TexteDuMonde.Jours(b.Jours ?? 0)); return d;
        }

        static void Modificateur(Feuille f, ProvinceLue p, ModificateurDeProvince s)
        {
            var b = new Bulle(s.Nom, MotsDuPays.Phrase(s.Source)); foreach (var x in s.Effets) { if (x.Bourg is double v) b.Ligne(x.Grandeur + " au bourg", MotsDuPays.PourCent(v), MotsDuPays.TonDuModificateur(x.Cle, v)); if (x.AilleursMin is double bas && x.AilleursMax is double haut) b.Ligne(x.Grandeur + " autour", bas == haut ? MotsDuPays.PourCent(bas) : MotsDuPays.PourCent(bas) + " à " + MotsDuPays.PourCent(haut), MotsDuPays.TonDuModificateur(x.Cle, haut)); }
            if (s.ResteJours is long reste) b.Ligne("Encore", TexteDuMonde.Jours(reste)); var bati = p.Batiments.FirstOrDefault(x => x.Nom == s.Nom); var premier = s.Effets.FirstOrDefault(); double Valeur(EffetDeProvince x) => x?.Bourg ?? x?.AilleursMax ?? 0;
            // Deux effets se lisent sur la ligne ; au-delà, leur nombre, et l'infobulle les dit tous.
            string dit = string.Join(", ", s.Effets.Take(2).Select(x => x.Grandeur + " " + MotsDuPays.PourCent(Valeur(x)))) + (s.Effets.Count > 2 ? " et " + (s.Effets.Count - 2) + " de plus" : "");
            f.Ligne(bati == null ? MotsDuPays.IconeDuModificateur(premier?.Cle) : MotsDuPays.IconeDuBatiment(bati.Nature), s.Nom, dit, premier == null ? Ton.Sourd : MotsDuPays.TonDuModificateur(premier.Cle, Valeur(premier)), b);
        }

        // Le nom d'une campagne répète celui de son bourg, que la page porte déjà en titre.
        static string Court(string nom, string bourg) { string s = MotsDuPays.Phrase(nom).TrimEnd('.'), debut = "Campagne de " + bourg; return s.StartsWith(debut, StringComparison.Ordinal) && s.Length > debut.Length ? "Campagne" + s.Substring(debut.Length) : s; }

        // --- Les lieux -----------------------------------------------------------------------------------------------------------------------------

        void Lieux(Feuille f)
        {
            if (Absente(f)) return; var p = P; string bourg = e.Carte?.PaysDuLieu(p.CellId, 0); f.Section("Lieux", "habitants · réserve"); foreach (var l in p.Lieux)
            {
                string pays = e.Carte?.PaysDuLieu(p.CellId, l.Rang); var b = new Bulle(l.Nom, e.Carte?.NomDuPays(pays)).Ligne("Habitants", TexteDuMonde.Nombre(l.Habitants)).Ligne("À manger pour", MotsDuPays.Duree(l.ReserveJours));
                f.Rangee(l.Nom, b, null, Case.Icone(l.Rang == 0 ? "Cabinet/bourg" : "Cabinet/maisons", Pieces.ICONE, pays == null || pays == bourg ? (Color?)null : couleur(pays)), Case.Libelle(Court(l.Nom, p.Nom)), Case.Valeur(TexteDuMonde.Nombre(l.Habitants), Ton.Sourd, 66), Case.Valeur(MotsDuPays.Duree(l.ReserveJours), Ton.Normal, 62));
            }
        }
    }
}
