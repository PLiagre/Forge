using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Les pages du volet. Chacune écrit le pays tel que l'état le tient, en listes, et n'explique rien : ce qu'une ligne veut dire est à son icône
    // et à son infobulle. Ce que le joueur règle avant d'ordonner (une part, des hommes) vit ici, et s'oublie une fois l'ordre reçu.
    public sealed class PagesDuPays
    {
        public const string PAYS = "Pays", ECONOMIE = "Économie", TERRES = "Terres", ARMEES = "Armées", DIPLOMATIE = "Diplomatie", CHANTIERS = "Chantiers", CHRONIQUE = "Chronique";
        public const string GRENIER = "Au grenier", PART = "Part prélevée", FIXER = "Fixer la part";
        // La plus forte part que le monde accepte (`PART_MAXIMALE`), en pour cent ; une réserve se jauge sur une année.
        const float PART_MAXIMALE = 60, ANNEE = 365;

        const int PAYS_AU_PLUS = 40, BATAILLES = 6;

        readonly EtatDuPays e; readonly MainDuJoueur m; readonly Func<string, Color> couleur; float? part, hommes, vivres; float ouvrir;
        public readonly IReadOnlyList<Page> Pages;

        // `couleur` : celle que la carte donne à un pays.
        public PagesDuPays(EtatDuPays etat, MainDuJoueur main, Func<string, Color> couleur = null)
        {
            e = etat; m = main; this.couleur = couleur ?? (_ => SocleInterface.Couleur("papier")); Pages = new[]
            {
                new Page(PAYS, "Cabinet/couronne", "F1", new Onglet("Gouvernement", "Cabinet/couronne", Pays)), new Page(ECONOMIE, "BarreDuPays/tresor", "F2", new Onglet("Grenier", "BarreDuPays/grain", Economie)),
                new Page(TERRES, "Cabinet/terres", "F3", new Onglet("Vos terres", "Cabinet/capitale", Terres), new Onglet("Vos vassaux", "Cabinet/diplomatie", Vassaux)), new Page(ARMEES, "BarreDuPays/hommes", "F4", new Onglet("Armées", "BarreDuPays/hommes", Armees)),
                new Page(DIPLOMATIE, "Cabinet/diplomatie", "F5", new Onglet("Vos affaires", "Cabinet/diplomatie", Diplomatie), new Onglet("Les pays", "Cabinet/ecu", AutresPays)), new Page(CHANTIERS, "AlertesEtOrdres/chantier", "F6", new Onglet("Chantiers", "AlertesEtOrdres/chantier", Chantiers)),
                new Page(CHRONIQUE, "Cabinet/livre", "F7", new Onglet("Chez vous", "Cabinet/couronne", f => Chronique(f, true)), new Onglet("Le monde", "Cabinet/terres", f => Chronique(f, false))),
            };
        }

        // Ce que dit une ligne qui ouvre une autre page.
        public static Bulle Vers(string page) => new Bulle(page, "Ouvre cette page.");
        // Une page dont rien n'est encore lu le dit d'un mot, et dit pourquoi quand le monde n'a pas su répondre.
        bool Absente<T>(Feuille f, T lue) where T : class
        {
            if (lue != null) return false; string manque = e.Panne == null && e.Maison != null ? e.Manque<T>() : null;
            f.Note(e.Panne != null ? BandeauDuMonde.PANNE + "." : e.Maison == null ? AccueilDuPays.SANS_PAYS + "." : manque != null ? TexteDuMonde.Absence(manque) : MotsDuPays.EN_LECTURE, manque != null ? Ton.Mauvais : Ton.Sourd); return true;
        }

        // --- Le pays -------------------------------------------------------------------------------------------------------------------------------

        void Pays(Feuille f)
        {
            if (Absente(f, e.Pays)) return; var p = e.Pays; f.Section("Gouvernement"); string suzerain = e.Suzerain?.Nom;
            f.Ligne("Cabinet/diplomatie", "Suzerain", suzerain ?? "aucun", suzerain == null ? Ton.Sourd : Ton.Normal, Vers(DIPLOMATIE), () => m.Ouvrir(DIPLOMATIE));
            // Le nom du chef s'écrit sans son titre, que l'infobulle garde.
            string chef = e.Comptes?.Maison.Chef; f.Ligne("Cabinet/couronne", "Chef", chef != null ? chef.Split(',')[0] : e.Comptes == null ? MotsDuPays.ABSENTE : "non connu", chef == null ? Ton.Sourd : Ton.Normal, chef == null ? null : new Bulle("Chef", chef));
            if (p.Competences != null)
            {
                var cases = new List<Case> { Case.Icone("Cabinet/oeil"), Case.Libelle("Compétences") }; var dit = new Bulle("Compétences du chef"); foreach (var x in Rangees(p.Points, MotsDuPays.POINTS)) if (p.Competences.TryGetValue(x.Value.Domaine, out long n)) { cases.Add(Case.Icone(MotsDuPays.IconeDeGrandeur(x.Key))); cases.Add(Case.Valeur(TexteDuMonde.Nombre(n), Ton.Titre)); dit.Ligne(MotsDuPays.Phrase(x.Value.Domaine).TrimEnd('.'), TexteDuMonde.Nombre(n)); }
                f.Rangee("Compétences", dit, null, cases.ToArray());
            }
            f.Section("Jauges"); foreach (var j in Rangees(p.Jauges, MotsDuPays.JAUGES))
            {
                var cases = new List<Case> { Case.Icone(MotsDuPays.IconeDeGrandeur(j.Key)), Case.Libelle(j.Value.Nom), Case.Jauge((float)((j.Value.Valeur - j.Value.Minimum) / (j.Value.Maximum - j.Value.Minimum)), 130), Case.Valeur(MotsDuPays.Entier(j.Value.Valeur), Ton.Titre, 34) };
                var siens = e.Gestes?.Gestes.Where(g => g.Effet.ContainsKey(j.Key)).ToList(); if (siens == null || siens.Count == 0) cases.Add(Case.Valeur("", Ton.Normal, 26)); else foreach (var g in siens) cases.Add(Case.Bouton(Depenser(g))); f.Rangee(j.Value.Nom, BandeauDuMonde.DeLaJauge(e, j.Key), null, cases.ToArray());
            }
            f.Section("Réserves", "par mois"); foreach (var x in Rangees(p.Points, MotsDuPays.POINTS)) f.Rangee(x.Value.Nom, BandeauDuMonde.DesPoints(e, x.Key), null, Case.Icone(MotsDuPays.IconeDeGrandeur(x.Key)), Case.Libelle(x.Value.Nom), Case.Valeur(MotsDuPays.Entier(x.Value.Valeur), Ton.Titre, 34), Case.Valeur(x.Value.ParMois is double mois ? MotsDuPays.Signe(mois) : MotsDuPays.ABSENTE, Ton.Sourd, 34));
            if (p.Poses.Count > 0) { f.Section("Modificateurs"); foreach (var pose in p.Poses) f.Ligne(MotsDuPays.IconeDuModificateur(pose.Grandeur), pose.NomDeLaGrandeur, MotsDuPays.PourCent(pose.Valeur), MotsDuPays.TonDuModificateur(pose.Grandeur, pose.Valeur), new Bulle(pose.NomDeLaGrandeur).Ligne(p.Jauges.TryGetValue(pose.Jauge, out var source) ? source.Nom : pose.Jauge, MotsDuPays.PourCent(pose.Valeur))); }
            if (e.Terres == null) return; var t = e.Terres; f.Section("Pays"); f.Ligne("ModesDeCarte/population", "Habitants", TexteDuMonde.Nombre(t.Habitants), Ton.Normal, Vers(TERRES), () => m.Ouvrir(TERRES)); f.Ligne("Cabinet/maisons", "Lieux", TexteDuMonde.Nombre(t.NombreDeLieux), Ton.Normal, Vers(TERRES), () => m.Ouvrir(TERRES));
            f.Ligne("Cabinet/ecu", "Vassaux", TexteDuMonde.Nombre(t.Vassaux.Count), Ton.Normal, Vers(TERRES), () => m.Ouvrir(TERRES)); f.Ligne("ModesDeCarte/vivres", "Récolte en trente jours", MotsDuPays.Masse(t.Recolte30jKg));
        }
        // Les clés que le monde sert, dans l'ordre du bandeau ; une clé neuve se range à la suite.
        static IEnumerable<KeyValuePair<string, T>> Rangees<T>(IReadOnlyDictionary<string, T> servies, string[] ordre) => servies.OrderBy(x => { int i = Array.IndexOf(ordre, x.Key); return i < 0 ? ordre.Length : i; });

        Geste Depenser(GesteLu g)
        {
            var b = new Bulle(g.Nom); foreach (var c in g.Cout) b.Ligne("Coûte", MotsDuPays.Entier(c.Value) + " de " + (e.Pays.Points.TryGetValue(c.Key, out var p) ? p.Nom.ToLowerInvariant() : c.Key)); foreach (var x in g.Effet) b.Ligne(e.Pays.Jauges.TryGetValue(x.Key, out var j) ? j.Nom : x.Key, MotsDuPays.Signe(x.Value), Ton.Bon);
            return new Geste(g.Nom, "Cabinet/plus", () => m.Ordonner(IntentionsDuPays.Depenser(e.Maison, g.Id), g.Nom), b).Si(MotsDuPays.Raison(g.Refus, e.Maison));
        }

        // --- L'économie ----------------------------------------------------------------------------------------------------------------------------

        void Economie(Feuille f)
        {
            if (Absente(f, e.Comptes)) return; var x = e.Comptes.Flux; f.Section("Grenier", "30 jours"); double reste = BandeauDuMonde.Reste(x);
            f.Mesure(GRENIER, "AlertesEtOrdres/grenier", e.Grenier is double kg ? MotsDuPays.Masse(kg) : MotsDuPays.ABSENTE, Math.Round(reste) == 0 ? null : MotsDuPays.Flux(reste), MotsDuPays.TonDuFlux(reste), null, BandeauDuMonde.DuGrain(e));
            void Flux(string icone, string libelle, double masse) => f.Ligne(icone, libelle, MotsDuPays.Flux(masse), MotsDuPays.TonDuFlux(masse));
            Flux("BarreDuPays/grain", "Prélevé sur vos terres", x.PreleveKg); Flux("Cabinet/charrette", "Reçu des vassaux", x.RecuKg); Flux("Cabinet/couronne", "Dû au suzerain", -x.DuEnvoyeKg); Flux("Cabinet/chemins", "Mangé en route", -x.MangeEnRouteKg); Flux("Cabinet/maisons", "Rendu aux terres", -x.RenduKg); Flux("AlertesEtOrdres/chantier", "Salaires", -(x.SalairesPayesKg ?? 0));

            f.Section("Prélèvement", "part de la récolte"); float servie = e.Comptes.Part is double lue ? Mathf.Round((float)lue * 100) : 0, voulue = part ?? servie;
            f.Quantite(PART, "BarreDuPays/tresor", voulue, PART_MAXIMALE, v => TexteDuMonde.Nombre((long)v) + " %", v => { part = v; m.Recrire(); }, new Bulle(PART, "Ce que le pays garde de chaque récolte.").Ligne("Aujourd'hui", e.Comptes.Part is double p ? MotsDuPays.Part(p) : MotsDuPays.ABSENTE), e.Comptes.Part != null);
            if (Mathf.RoundToInt(voulue) != Mathf.RoundToInt(servie)) { int fixee = Mathf.RoundToInt(voulue); string pourcent = TexteDuMonde.Nombre(fixee); f.Gestes(new Geste(FIXER, "AlertesEtOrdres/coche", () => m.Ordonner(IntentionsDuPays.FixerLaPart(e.Maison, fixee), "Part de " + pourcent + " %", () => part = null), "Vos terres donnent cette part dès demain.").Avec("Fixer à " + pourcent + " %"), new Geste("Annuler", "Cabinet/croix", () => { part = null; m.Recrire(); }, "Revient à la part d'aujourd'hui.")); }

            f.Section("Ouvrir le grenier"); float libre = Mathf.Floor((float)Math.Max(0, e.Ordres?.Levee.GrainLibreKg ?? e.Grenier ?? 0)); ouvrir = Mathf.Min(ouvrir, libre);
            f.Quantite("Grain à rendre", "AlertesEtOrdres/grenier", ouvrir, libre, v => MotsDuPays.Masse(v), v => { ouvrir = Feuille.Pas(v, libre); m.Recrire(); }, new Bulle("Grain à rendre", "Partagé entre vos lieux, d'abord ceux qui ont faim.").Ligne("Libre", MotsDuPays.Masse(libre)));
            if (ouvrir >= 1) { long k = (long)ouvrir; f.Gestes(new Geste("Ouvrir le grenier", "Cabinet/charrette", () => m.Ordonner(IntentionsDuPays.OuvrirLeGrenier(e.Maison, k), "Grenier ouvert", () => ouvrir = 0), "Rend ce grain à vos lieux dès demain.").Avec("Rendre " + MotsDuPays.Masse(k)), new Geste("Annuler", "Cabinet/croix", () => { ouvrir = 0; m.Recrire(); }, "Garde le grain.")); }

            if (e.Registre == null) return; f.Section("Réserves de vos terres", "à manger pour"); foreach (var t in e.Registre.Terres) Reserve(f, t, false);
        }

        // Une terre du pays : à qui est son bourg, ses habitants, et ce que ses gens ont à manger. Le monde dit laquelle est en danger.
        void Reserve(Feuille f, TerreDuRegistre t, bool habitants)
        {
            var faim = e.Cas("famine", t.CellId); var courte = e.Cas("reserve", t.CellId); var ton = faim != null ? Ton.Mauvais : courte != null ? Ton.Attention : Ton.Normal; string qui = t.Seigneur;
            var b = new Bulle(t.Nom, t.Tenue == "vous" ? "Chez vous" : t.Tenue == "vassal" ? "Bourg d'un de vos vassaux" : t.Tenue == "personne" ? "Bourg sans seigneur" : "Bourg d'un autre pays").Ligne("Seigneur", qui ?? "aucun").Ligne("Habitants", TexteDuMonde.Nombre(t.Habitants)).Ligne("Lieux du pays", TexteDuMonde.Nombre(t.Lieux)).Ligne("Réserve", MotsDuPays.Masse(t.ReserveKg)).Ligne("À manger pour", MotsDuPays.Duree(t.ReserveJours), ton).Ligne("Récolte en trente jours", MotsDuPays.Masse(t.Recolte30jKg));
            if (faim != null) b.Ligne("Famine", faim.Mesure, Ton.Mauvais); string icone = faim != null ? "AlertesEtOrdres/famine" : t.CellId == e.Siege ? "Cabinet/capitale" : t.Tenue == "vous" ? "Cabinet/bourg" : t.Tenue == "vassal" ? "Cabinet/ecu" : "Cabinet/maisons"; float pleine = t.ReserveJours is double jours ? (float)(jours / ANNEE) : 0; void Clic() => m.Garder(t.CellId);
            if (habitants) f.Rangee(t.Nom, b, Clic, Case.Icone(icone), Case.Libelle(t.Nom), Case.Valeur(TexteDuMonde.Nombre(t.Habitants), Ton.Sourd, 66), Case.Jauge(pleine, 66, ton), Case.Valeur(MotsDuPays.Duree(t.ReserveJours), ton, 62)); else f.Jauge(icone, t.Nom, pleine, MotsDuPays.Duree(t.ReserveJours), ton, b, Clic, 62);
        }

        // --- Les terres ----------------------------------------------------------------------------------------------------------------------------

        void Terres(Feuille f)
        {
            if (Absente(f, e.Registre)) return; if (e.Terres != null) { f.Section("Habitants"); f.Ligne("ModesDeCarte/population", "Chez vous", TexteDuMonde.Nombre(e.Terres.HabitantsPropres)); f.Ligne("Cabinet/ecu", "Chez vos vassaux", TexteDuMonde.Nombre(e.Terres.Habitants - e.Terres.HabitantsPropres)); if (e.Comptes != null) { f.Ligne("Cabinet/pas", "Arrivés en trente jours", TexteDuMonde.Nombre(e.Comptes.Flux.ArrivesPersonnes)); f.Ligne("Grandeurs/baluchon", "Partis en trente jours", TexteDuMonde.Nombre(e.Comptes.Flux.PartisPersonnes)); } }
            f.Section("Terres", "habitants · réserve"); foreach (var t in e.Registre.Terres) Reserve(f, t, true); if (e.Registre.Terres.Count == 0) f.Note("Aucune terre.");
        }
        void Vassaux(Feuille f)
        {
            if (Absente(f, e.Registre)) return; f.Section("Vassaux", "habitants · grenier"); foreach (var v in e.Registre.Vassaux)
            {
                var b = new Bulle(v.Nom).Ligne("Lieux", TexteDuMonde.Nombre(v.Lieux)).Ligne("Habitants", TexteDuMonde.Nombre(v.Habitants)).Ligne("Grenier", v.GrenierKg is double kg ? MotsDuPays.Masse(kg) : "aucun"); long cellule = v.CellId;
                f.Rangee(v.Nom, b, () => m.Garder(cellule), Case.Icone(MotsDuPays.EnCampagne(v.Lieu) ? "Cabinet/maisons" : "Cabinet/bourg"), Case.Libelle(MotsDuPays.LieuCourt(v.Lieu)), Case.Valeur(TexteDuMonde.Nombre(v.Habitants), Ton.Sourd, 66), Case.Valeur(v.GrenierKg is double g ? MotsDuPays.Masse(g) : MotsDuPays.ABSENTE, Ton.Normal, 66));
            }
            if (e.Registre.Vassaux.Count == 0) f.Note("Aucun vassal.");
        }

        // --- Les armées ----------------------------------------------------------------------------------------------------------------------------

        void Armees(Feuille f)
        {
            if (Absente(f, e.Ordres)) return; var o = e.Ordres; f.Section("Armées", TexteDuMonde.Nombre(o.Armees.Sum(a => a.Hommes)) + " sous les armes"); foreach (var a in o.Armees) { long id = a.Identifiant; f.Rangee(NomDArmee(e, a), DArmee(e, a), () => m.Armee(id), Case.Icone(IconeDArmee(a)), Case.Libelle(NomDArmee(e, a)), Case.Valeur(TexteDuMonde.Nombre(a.Hommes), Ton.Titre, 52), Case.Valeur(Vivres(e, a), Ton.Sourd, 66)); } if (o.Armees.Count == 0) f.Note("Aucune armée levée.");
            Lever(f, o.Levee); Batailles(f); var guerres = e.Guerres.ToList(); if (guerres.Count > 0) { f.Section("Guerres"); foreach (var g in guerres) Guerre(f, g); }
            var sieges = e.Sieges.ToList(); if (sieges.Count > 0) { f.Section("Sièges", "habitants restés"); foreach (var s in sieges) f.Jauge("AlertesEtOrdres/siege", e.NomDuLieu(s.CellId), s.Habitants > 0 ? (float)s.Restent / s.Habitants : 0, TexteDuMonde.Nombre(s.Restent), e.EstDesSiens(s.Defenseur) ? Ton.Mauvais : Ton.Normal, DuSiege(e, s), () => m.Garder(s.CellId), 62); }
        }

        // Celle qui attend, puis les dernières livrées : un clic la rouvre, ou en rouvre le bilan.
        void Batailles(Feuille f)
        {
            var livrees = e.Batailles.Where(b => b.Retient || b.Issue != null).OrderByDescending(b => b.Retient).ThenByDescending(b => b.Tick).ThenByDescending(b => b.Identifiant).Take(BATAILLES).ToList(); if (livrees.Count == 0) return; f.Section("Batailles");
            foreach (var b in livrees) { long id = b.Identifiant; string nom = MotsDeLaGuerre.Titre(e, b); f.Ligne(MotsDeLaGuerre.Signe(MotsDeLaGuerre.Issue(e, b)), nom, b.Retient ? "à livrer" : MotsDuPays.Date(b.Date, true), b.Retient ? Ton.Mauvais : Ton.Sourd, MotsDeLaGuerre.DeLaBataille(e, b), () => m.Bataille(id)); }
        }

        void Lever(Feuille f, LeveeLue l)
        {
            float libres = IntentionsDeGuerre.Maximum(l); f.Section("Levée", TexteDuMonde.Nombre((long)libres) + " à lever"); string refus = MotsDuPays.Raison(l.Refus, e.Maison) ?? (libres < 1 ? "Personne à lever." : null); float h = Mathf.Min(hommes ?? libres, libres);
            // Sans caserne, rien ne se lève : la page offre de la bâtir.
            if (l.Refus != null && l.Batiment != null) { var b = l.Batiment; f.Gestes(new Geste("Bâtir la " + b.Nom.ToLowerInvariant(), MotsDuPays.IconeDuBatiment(b.Nature), () => m.Ordonner(ClientProvince.Batir(e.Maison, b.CellId, b.Nature), b.Nom), new Bulle(b.Nom, "Ouvre la levée.").Ligne("Coûte", MotsDuPays.Masse(b.CoutKg)).Ligne("Durée", TexteDuMonde.Jours((b.Journees + b.BrasParJour - 1) / Math.Max(1, b.BrasParJour)))).Avec("Bâtir la " + b.Nom.ToLowerInvariant()).Si(MotsDuPays.Raison(b.Refus, e.Maison))); f.Note(refus); return; }
            f.Quantite("Hommes", "BarreDuPays/hommes", h, libres, v => MotsDuPays.Hommes((long)v), v => { hommes = v; m.Recrire(); }, new Bulle("Hommes", "Pris aux champs de votre capitale.").Ligne("Paysans libres", TexteDuMonde.Nombre(l.Paysans)), l.Refus == null);
            float jour = h * (float)l.RationKgParHommeParJour, jours = jour > 0 ? Mathf.Floor((float)l.GrainLibreKg / jour) : 0, voulus = Mathf.Min(vivres ?? 60, Mathf.Min(jours, ANNEE)); long kg = (long)Math.Ceiling(voulus * jour);
            f.Quantite("Vivres", "ModesDeCarte/vivres", voulus, Mathf.Min(jours, ANNEE), v => TexteDuMonde.Jours((long)v), v => { vivres = v; m.Recrire(); }, new Bulle("Vivres emportés").Ligne("Pris au grenier", MotsDuPays.Masse(kg)).Ligne("Ration d'un homme", l.RationKgParHommeParJour.ToString("0.0", System.Globalization.CultureInfo.GetCultureInfo("fr-FR")) + " kg par jour"), l.Refus == null);
            f.Gestes(new Geste("Lever l'ost", "AlertesEtOrdres/camp", () => m.Ordonner(IntentionsDeGuerre.Lever(e.Maison, IntentionsDeGuerre.Repartir(l, (long)h), kg), "Levée de " + MotsDuPays.Hommes((long)h), () => { hommes = null; vivres = null; }), new Bulle("Lever l'ost").Ligne("Hommes", TexteDuMonde.Nombre((long)h)).Ligne("Vivres", MotsDuPays.Masse(kg))).Avec("Lever " + MotsDuPays.Hommes((long)h)).Si(refus ?? (h < 1 ? "Choisissez combien d'hommes." : null)));
        }

        public static string NomDArmee(EtatDuPays e, OrdresDUneArmee a) => a.Siege is long s ? "Ost devant " + e.NomDuLieu(s) : a.Destination != null ? "Ost vers " + e.NomDuLieu(a.Destination.CellId) : "Ost à " + e.NomDuLieu(a.CellId, a.Rang);
        public static string IconeDArmee(OrdresDUneArmee a) => a.Siege != null ? "AlertesEtOrdres/siege" : a.Destination != null ? "AlertesEtOrdres/marche" : "AlertesEtOrdres/camp";
        // Les jours que ses vivres tiennent, à la ration du monde.
        public static double? JoursDeVivres(EtatDuPays e, OrdresDUneArmee a) => JoursDeVivres(e, a.Hommes, a.VivresKg);
        public static double? JoursDeVivres(EtatDuPays e, long hommes, double kg) { double jour = hommes * (e.Ordres?.Levee.RationKgParHommeParJour ?? 0); return jour > 0 ? kg / jour : (double?)null; }
        // Une armée de la carte, la sienne ou une autre : à qui elle est, ce qu'elle fait, ses hommes, les jours de ses vivres, et ce qui lie son maître au joueur.
        public static Bulle DeLArmee(EtatDuPays e, ArmeeLue a)
        {
            var b = new Bulle("Armée " + DossierTerritoire.De(e.NomDe(a.Maison)), a.Siege is long s ? "Assiège " + e.NomDuLieu(s) + "." : a.Destination != null ? "En marche vers " + e.NomDuLieu(a.Destination.CellId) + "." : "Au camp, " + e.NomDuLieu(a.CellId, a.Rang) + ".");
            b.Ligne("Hommes", TexteDuMonde.Nombre(a.Hommes)).Ligne("Vivres pour", MotsDuPays.Duree(JoursDeVivres(e, a.Hommes, a.VivresKg))); if (e.Maison == null || a.Maison == e.Maison) return b;
            var (_, dit, ton) = Lien(e, a.Maison); return b.Ligne("Avec vous", dit, ton);
        }
        static string Vivres(EtatDuPays e, OrdresDUneArmee a) => MotsDuPays.Duree(JoursDeVivres(e, a));
        public static Bulle DArmee(EtatDuPays e, OrdresDUneArmee a) => new Bulle(NomDArmee(e, a)).Ligne("Hommes", TexteDuMonde.Nombre(a.Hommes)).Ligne("Vivres", MotsDuPays.Masse(a.VivresKg)).Ligne("Pour", Vivres(e, a)).Ligne("Près de", e.NomDuLieu(a.CellId, a.Rang));
        public static string Depuis(EtatDuPays e, SiegeLu s) => TexteDuMonde.Jours(Math.Max(0, e.Tick - s.Debut));
        public static Bulle DuSiege(EtatDuPays e, SiegeLu s)
        {
            var b = new Bulle("Siège " + DossierTerritoire.De(e.NomDuLieu(s.CellId))).Ligne("Assiégeant", e.NomDe(s.Assiegeant)).Ligne("Défenseur", s.Defenseur == null ? "aucun" : e.NomDe(s.Defenseur)).Ligne("Depuis", Depuis(e, s)).Ligne("Habitants restés", TexteDuMonde.Nombre(s.Restent) + " sur " + TexteDuMonde.Nombre(s.Habitants)).Ligne("Garnison", TexteDuMonde.Nombre(s.Garnison));
            if (s.Muree) b.Ligne("Brèches", TexteDuMonde.Nombre(s.Breches), s.Breches == 0 ? Ton.Normal : e.EstDesSiens(s.Defenseur) ? Ton.Mauvais : Ton.Bon); else b.Ligne("Murs", "aucun"); return s.Travaux.DernierAssaut is long t ? b.Ligne("Dernier assaut", MotsDeLaGuerre.IlYA(e.Tick - t)) : b;
        }

        // --- La diplomatie -------------------------------------------------------------------------------------------------------------------------

        void Diplomatie(Feuille f)
        {
            if (Absente(f, e.Affaires)) return; var offres = e.Offres.ToList(); if (offres.Count > 0) { f.Section("Paix proposées"); foreach (var o in offres) { bool recue = o.A == e.Maison; string autre = e.NomDe(recue ? o.De : o.A); f.Rangee(autre, DeLOffre(e, o), () => m.Offre(o), Case.Icone("AlertesEtOrdres/paix"), Case.Libelle(autre), Case.Valeur(recue ? "à répondre" : "envoyée", recue ? Ton.Attention : Ton.Sourd)); } }
            f.Section("Guerres"); var guerres = e.Guerres.ToList(); foreach (var g in guerres) Guerre(f, g); if (guerres.Count == 0) f.Note("Aucune guerre.");
            var treves = e.Treves.ToList(); if (treves.Count > 0) { f.Section("Trêves", "jusqu'au"); foreach (var t in treves) f.Ligne("AlertesEtOrdres/paix", e.NomDe(t.Avec(e.Maison)), MotsDuPays.Date(t.Fin, true), Ton.Normal, t.Cause == null ? null : new Bulle("Trêve", MotsDuPays.Phrase(t.Cause))); }
            f.Section("Hommages"); string suzerain = e.Suzerain?.Nom; f.Ligne("Cabinet/couronne", "Suzerain", suzerain ?? "aucun", suzerain == null ? Ton.Sourd : Ton.Normal);
            if (e.Terres != null) { f.Ligne("Cabinet/ecu", "Vassaux", TexteDuMonde.Nombre(e.Terres.Vassaux.Count), Ton.Normal, Vers(TERRES), () => m.Ouvrir(TERRES)); f.Ligne("AlertesEtOrdres/grenier", "Leurs greniers", MotsDuPays.Masse(e.Terres.GreniersDesVassauxKg)); }
        }
        // Les pays qui n'ont pas de suzerain, du plus peuplé au moins peuplé ; ceux que quelque chose lie au joueur passent devant. Un clic mène à leur capitale.
        void AutresPays(Feuille f)
        {
            if (Absente(f, e.Carte)) return; f.Section("Pays", "habitants"); var tous = e.Carte.Pays.Where(p => p.Nom != null && (p.Suzerain == null || Lien(p.Maison?.Id).icone != null) && (p.Maison == null || p.Maison.Id != e.Maison)).ToList();
            foreach (var p in tous.OrderBy(p => Lien(p.Maison?.Id).icone == null).ThenByDescending(p => e.Carte.HabitantsDu(p.Id) ?? 0).ThenBy(p => p.Nom, StringComparer.Ordinal).Take(PAYS_AU_PLUS))
            {
                var (icone, dit, ton) = Lien(p.Maison?.Id); var b = new Bulle(p.Nom); if (p.Maison?.Nom != null) b.Ligne("Maison", p.Maison.Nom); if (p.Suzerain != null) b.Ligne("Suzerain", e.Carte.NomDuPays(p.Suzerain) ?? "un pays sans nom"); if (p.Ensemble != null) b.Ligne("Ensemble", p.Ensemble); b.Ligne("Avec vous", dit, ton);
                var cases = new List<Case> { Case.Icone("Cabinet/ecu", Pieces.ICONE, couleur(p.Id)), Case.Libelle(p.Nom) }; if (icone != null) cases.Add(Case.Icone(icone)); cases.Add(Case.Valeur(e.Carte.HabitantsDu(p.Id) is long n ? TexteDuMonde.Nombre(n) : MotsDuPays.ABSENTE, Ton.Sourd, 80));
                f.Rangee(p.Nom, b, e.SiegeDe(p.Maison?.Id) is long siege ? () => m.Garder(siege) : (Action)null, cases.ToArray());
            }
        }
        (string icone, string dit, Ton ton) Lien(string maison) => Lien(e, maison);
        // Ce qui lie une maison au joueur ; sans icône, rien d'autre que la paix.
        public static (string icone, string dit, Ton ton) Lien(EtatDuPays e, string maison)
        {
            if (e.GuerreAvec(maison) != null) return ("ModesDeCarte/guerres", "guerre", Ton.Mauvais); if (maison != null && maison == e.Suzerain?.Maison) return ("Cabinet/couronne", "votre suzerain", Ton.Titre); if (maison != null && e.EstDesSiens(maison)) return ("Cabinet/diplomatie", "votre vassal", Ton.Bon);
            var treve = maison == null ? null : e.Treves.FirstOrDefault(t => t.Avec(e.Maison) == maison); return treve != null ? ("AlertesEtOrdres/paix", "trêve jusqu'au " + MotsDuPays.Date(treve.Fin, true), Ton.Bon) : (null, "paix", Ton.Sourd);
        }
        void Guerre(Feuille f, GuerreEnCours g)
        {
            string adverse = g.Adversaire(e.Maison), nom = e.NomDe(adverse); var b = DeLaGuerre(e, g);
            f.Rangee(nom, b, null, Case.Icone("ModesDeCarte/guerres"), Case.Libelle(nom), Case.Valeur(TexteDuMonde.Jours(Math.Max(0, e.Tick - g.Debut)), Ton.Sourd), Case.Bouton(new Geste("Proposer la paix", "AlertesEtOrdres/paix", () => m.Paix(adverse), "Compose une paix et montre ce que l'autre en pense.")));
        }
        public static Bulle DeLaGuerre(EtatDuPays e, GuerreEnCours g)
        {
            string nom = e.NomDe(g.Adversaire(e.Maison)); return new Bulle("Guerre : " + nom, g.Texte == null ? null : MotsDuPays.Phrase(g.Texte)).Ligne("Déclarée par", g.Agresseur == e.Maison ? "vous" : nom).Ligne("Depuis", TexteDuMonde.Jours(Math.Max(0, e.Tick - g.Debut))).Ligne("S'épuise le", MotsDuPays.Date(g.Epuisement, true));
        }
        public static Bulle DeLOffre(EtatDuPays e, PropositionLue o) { bool recue = o.A == e.Maison; string nom = e.NomDe(recue ? o.De : o.A); return new Bulle("Paix proposée").Ligne(recue ? "Par" : "À", nom).Ligne("Vous recevez", MotsDuPays.Cede(e, recue ? o.Donne : o.Recoit, recue ? o.De : o.A), Ton.Bon).Ligne("Vous cédez", MotsDuPays.Cede(e, recue ? o.Recoit : o.Donne, e.Maison), Ton.Mauvais).Ligne("Trêve", o.TreveAnnees + (o.TreveAnnees > 1 ? " ans" : " an")); }

        // --- Les chantiers et la chronique ---------------------------------------------------------------------------------------------------------

        void Chantiers(Feuille f)
        {
            if (Absente(f, e.Registre)) return; f.Section("Ouverts", "reste"); foreach (var c in e.Registre.Chantiers) f.Jauge(IconeDeChantier(c), c.Nom, (float)c.Part, c.Arret == null ? TexteDuMonde.Jours(c.Jours) : "arrêté", c.Arret == null ? Ton.Normal : Ton.Mauvais, DuChantier(c), () => m.Chantier(c), 72); if (e.Registre.Chantiers.Count == 0) f.Note("Aucun chantier ouvert.");
            var batis = e.Terres?.Batiments.Where(b => !b.EnChantier).ToList(); if (batis == null || batis.Count == 0) return; f.Section("Bâtis"); foreach (var b in batis) { long cellule = b.CellId; string lieu = e.NomDuLieu(cellule); f.Ligne(MotsDuPays.IconeDuBatiment(b.Nature), b.Nom, lieu, Ton.Sourd, new Bulle(b.Nom).Ligne("À", lieu), () => m.Garder(cellule)); }
        }
        // Par ce qui s'y bâtit : le château, les murs, une maison par son usage, un bâtiment de province par sa nature.
        public static string IconeDeChantier(ChantierDuRegistre c) => c.Ouvrage == ClientCite.FORTERESSE ? "Cabinet/chateau" : c.Ouvrage == ClientCite.ENCEINTE ? "Cabinet/murs" : c.Ouvrage == ClientCite.REPARATION ? MotsDeLaGuerre.RELEVER : c.Lot != null ? "Cabinet/" + c.Ouvrage : MotsDuPays.IconeDuBatiment(c.Ouvrage);
        public static Bulle DuChantier(ChantierDuRegistre c) => new Bulle(c.Nom).Ligne("À", c.Lieu).Ligne("Fait", MotsDuPays.Part(c.Part)).Ligne("Reste", TexteDuMonde.Jours(c.Jours)).Non(c.Arret == null ? null : "Arrêté : " + c.Arret + ".");

        void Chronique(Feuille f, bool chezVous)
        {
            if (Absente(f, e.Alertes)) return; var nouvelles = e.Alertes.Nouvelles.Where(n => n.ChezVous == chezVous).ToList(); int annee = -1; foreach (var n in nouvelles)
            {
                if ((int)n.Date.Annee != annee) { annee = (int)n.Date.Annee; f.Section(annee.ToString(System.Globalization.CultureInfo.InvariantCulture)); } var ou = n.CellId; f.Nouvelle(n.Cle, MotsDuPays.IconeDAlerte(n.Sorte), n.Dit, MotsDuPays.Date(n.Date), new Bulle(n.Nom, n.Dit + "."), ou == null || m.Voir == null ? (Action)null : () => m.Voir(ou.Value));
            }
            if (nouvelles.Count == 0) f.Note("Rien à signaler.");
        }
    }
}
