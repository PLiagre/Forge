using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Les pages du volet. Chacune écrit le pays en listes, et n'explique rien : ce qu'une ligne veut dire est à son icône et à son infobulle. Les unes prennent ce que l'état
    // tient ; les autres, le trésor et la diplomatie, sont écrites par le monde (`DessinServi`). Ce que le joueur règle avant d'ordonner (une part, des hommes) vit ici, et
    // s'oublie une fois l'ordre reçu.
    public sealed class PagesDuPays
    {
        public const string PAYS = "Pays", ECONOMIE = "Économie", TERRES = "Terres", ARMEES = "Armées", DIPLOMATIE = "Diplomatie", CHANTIERS = "Chantiers", CHRONIQUE = "Chronique", MISSIONS = "Missions";
        public const string GOUVERNEMENT = "Gouvernement", FAMILLE = "Famille", CONSEIL = "Conseil", ORDRES = "Ordres", LOIS = "Lois", TRESOR = "Trésor", COMMERCE = "Commerce", DETTES = "Dettes", RESERVES = "Grenier", AFFAIRES = "Vos affaires", LES_PAYS = "Les pays", INTRIGUES = "Vos intrigues", L_EMPIRE = "L'Empire", L_EGLISE = "L'Église", INTRIGUER = "Intriguer", UN_PAYS = "Un pays", VOS_TERRES = "Vos terres", VASSAUX = "Vos vassaux", UN_VASSAL = "Un vassal", QUELQU_UN = "Quelqu'un";
        public const string GRENIER = "Au grenier", PART = "Part prélevée", FIXER = "Fixer la part";
        // La plus forte part que le monde accepte (`PART_MAXIMALE`), en pour cent ; une réserve se jauge sur une année.
        const float PART_MAXIMALE = 60, ANNEE = 365;

        const int BATAILLES = 6;
        // Où se montre chaque page que le monde écrit : la page du volet, et son onglet.
        static readonly Dictionary<string, (string page, string onglet)> SERVIES = new Dictionary<string, (string, string)> { [PageServie.TRESOR] = (ECONOMIE, TRESOR), [PageServie.COMMERCE] = (ECONOMIE, COMMERCE), [PageServie.DETTES] = (ECONOMIE, DETTES), [PageServie.AFFAIRES] = (DIPLOMATIE, AFFAIRES), [PageServie.PAYS_DU_MONDE] = (DIPLOMATIE, LES_PAYS), [PageServie.INTRIGUE] = (DIPLOMATIE, INTRIGUES), [PageServie.EMPIRE] = (DIPLOMATIE, L_EMPIRE), [PageServie.EGLISE] = (DIPLOMATIE, L_EGLISE), [PageServie.MISSIONS] = (MISSIONS, MISSIONS), [PageServie.VASSAUX] = (TERRES, VASSAUX), [PageServie.FAMILLE] = (PAYS, FAMILLE), [PageServie.CONSEIL] = (PAYS, CONSEIL), [PageServie.ORDRES] = (PAYS, ORDRES), [PageServie.LOIS] = (PAYS, LOIS) };
        public static (string page, string onglet) OuSeMontre(string servie) => SERVIES.TryGetValue(servie, out var ou) ? ou : throw new ArgumentException("page sans place au volet : " + servie);

        readonly EtatDuPays e; readonly MainDuJoueur m; readonly DessinServi dessin; float? part, hommes, vivres; float ouvrir;
        // Celles du rail ; puis celles qui regardent un autre pays, ce qu'on tente contre lui, un vassal ou quelqu'un, que le rail ne porte pas, et qui chacune montre.
        public readonly IReadOnlyList<Page> Pages; readonly Dictionary<string, Page> desAutres; readonly Dictionary<string, string> regardes = new Dictionary<string, string>();

        public PagesDuPays(EtatDuPays etat, MainDuJoueur main)
        {
            e = etat; m = main; dessin = new DessinServi(etat, main); Pages = new[]
            {
                new Page(PAYS, "Cabinet/couronne", "F1", new Onglet(GOUVERNEMENT, "Cabinet/couronne", Pays), new Onglet(FAMILLE, "Famille/lignee", f => Servie(f, PageServie.FAMILLE)), new Onglet(CONSEIL, "Etat/conseil", f => Servie(f, PageServie.CONSEIL)), new Onglet(ORDRES, "Etat/noblesse", f => Servie(f, PageServie.ORDRES)), new Onglet(LOIS, "Etat/lois", f => Servie(f, PageServie.LOIS))), new Page(ECONOMIE, "BarreDuPays/tresor", "F2", new Onglet(TRESOR, "BarreDuPays/tresor", f => Servie(f, PageServie.TRESOR)), new Onglet(COMMERCE, "Commerce/balance", f => Servie(f, PageServie.COMMERCE)), new Onglet(DETTES, "Commerce/pret", f => Servie(f, PageServie.DETTES)), new Onglet(RESERVES, "BarreDuPays/grain", Economie)),
                new Page(TERRES, "Cabinet/terres", "F3", new Onglet(VOS_TERRES, "Cabinet/capitale", Terres), new Onglet(VASSAUX, "Cabinet/ecu", f => Servie(f, PageServie.VASSAUX))), new Page(ARMEES, "BarreDuPays/hommes", "F4", new Onglet("Armées", "BarreDuPays/hommes", Armees)),
                new Page(DIPLOMATIE, "Cabinet/diplomatie", "F5", new Onglet(AFFAIRES, "Cabinet/diplomatie", f => Servie(f, PageServie.AFFAIRES)), new Onglet(LES_PAYS, "Cabinet/ecu", f => Servie(f, PageServie.PAYS_DU_MONDE)), new Onglet(INTRIGUES, "Intrigue/homme", f => Servie(f, PageServie.INTRIGUE)), new Onglet(L_EMPIRE, "Missions/empereur", f => Servie(f, PageServie.EMPIRE)), new Onglet(L_EGLISE, "Missions/eglise", f => Servie(f, PageServie.EGLISE))), new Page(CHANTIERS, "AlertesEtOrdres/chantier", "F6", new Onglet("Chantiers", "AlertesEtOrdres/chantier", Chantiers)),
                new Page(CHRONIQUE, "Cabinet/livre", "F7", new Onglet("Chez vous", "Cabinet/couronne", f => Chronique(f, true)), new Onglet("Le monde", "Cabinet/terres", f => Chronique(f, false))), new Page(MISSIONS, "Missions/arbre", "F8", new Onglet(MISSIONS, "Missions/arbre", f => Servie(f, PageServie.MISSIONS))),
            };
            desAutres = new Dictionary<string, Page> { [PageServie.PAYS] = DUnAutre(UN_PAYS, PageServie.PAYS), [PageServie.INTRIGUER] = DUnAutre(INTRIGUER, PageServie.INTRIGUER, "Intrigue/homme"), [PageServie.VASSAL] = DUnAutre(UN_VASSAL, PageServie.VASSAL), [PageServie.PERSONNE] = DUnAutre(QUELQU_UN, PageServie.PERSONNE, "Famille/lignee") };
        }
        // Tant qu'elle n'est pas lue, la page d'une maison porte déjà son nom ; celle d'une personne attend que le monde le dise.
        Page DUnAutre(string nom, string servie, string icone = "Cabinet/ecu") => new Page(nom, icone, null, new Onglet(nom, icone, f => Servie(f, servie, Regarde(servie)))) { Titre = () => DeLAutre(servie)?.Titre ?? (servie == PageServie.PERSONNE ? null : e.NomDe(Regarde(servie))) ?? nom, Armes = () => DessinServi.Armes(e, DeLAutre(servie)?.Ecu) };
        // La page de cette maison, le pays qu'elle tient ou le vassal qu'elle est, ou de cette personne.
        public Page Regarder(string servie, string qui) { regardes[servie] = qui; return desAutres[servie]; }
        string Regarde(string servie) => regardes.TryGetValue(servie, out string qui) ? qui : null;
        PageServie DeLAutre(string servie) => Regarde(servie) is string qui && m.Page(servie, qui) is Lecture<PageServie> lue && lue.Presente ? lue.Donnees : null;

        // Une page que le monde écrit, telle qu'il la sert.
        void Servie(Feuille f, string nom, string sujet = null)
        {
            var lue = e.Panne != null || e.Maison == null ? null : m.Page(nom, sujet); if (lue != null && lue.Presente) { dessin.Ecrire(f, lue.Donnees); return; }
            f.Note(e.Panne != null ? BandeauDuMonde.PANNE + "." : e.Maison == null ? AccueilDuPays.SANS_PAYS + "." : lue != null ? TexteDuMonde.Absence(lue.Absence) : MotsDuPays.EN_LECTURE, lue != null ? Ton.Mauvais : Ton.Sourd);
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
            f.Ligne("Cabinet/diplomatie", "Suzerain", suzerain ?? "aucun", suzerain == null ? Ton.Sourd : Ton.Normal, Vers(suzerain ?? DIPLOMATIE), e.Suzerain?.Maison is string haut ? () => m.Pays(haut) : (Action)(() => m.Ouvrir(DIPLOMATIE)));
            // Le nom du chef s'écrit sans son titre, que l'infobulle garde.
            string chef = e.Comptes?.Maison.Chef; f.Ligne("Cabinet/couronne", "Chef", chef != null ? chef.Split(',')[0] : e.Comptes == null ? MotsDuPays.ABSENTE : "non connu", chef == null ? Ton.Sourd : Ton.Normal, chef == null ? null : new Bulle("Chef", chef), chef == null ? (Action)null : () => m.Ouvrir(PAYS, FAMILLE));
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
            f.Ligne("Cabinet/ecu", "Vassaux", TexteDuMonde.Nombre(t.Vassaux.Count), Ton.Normal, Vers(VASSAUX), () => m.Ouvrir(TERRES, VASSAUX)); f.Ligne("ModesDeCarte/vivres", "Récolte en trente jours", MotsDuPays.Masse(t.Recolte30jKg));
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

        // --- Les armées ----------------------------------------------------------------------------------------------------------------------------

        void Armees(Feuille f)
        {
            if (Absente(f, e.Ordres)) return; var o = e.Ordres; f.Section("Armées", TexteDuMonde.Nombre(o.Armees.Sum(a => a.Hommes)) + " sous les armes"); foreach (var a in o.Armees) { long id = a.Identifiant; var tete = a.Tete.Meneur == null ? new Case[0] : new[] { Case.Icone(MotsDeLaGuerre.CAPITAINE) }; f.Rangee(NomDArmee(e, a), DArmee(e, a), () => m.Armee(id), new[] { Case.Icone(IconeDArmee(a)), Case.Libelle(NomDArmee(e, a)) }.Concat(tete).Concat(new[] { Case.Valeur(TexteDuMonde.Nombre(a.Hommes), Ton.Titre, 52), Case.Valeur(Vivres(e, a), Ton.Sourd, 66) }).ToArray()); } if (o.Armees.Count == 0) f.Note("Aucune armée levée.");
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
            var (dit, ton) = Lien(e, a.Maison); return b.Ligne("Avec vous", dit, ton);
        }
        static string Vivres(EtatDuPays e, OrdresDUneArmee a) => MotsDuPays.Duree(JoursDeVivres(e, a));
        public static Bulle DArmee(EtatDuPays e, OrdresDUneArmee a)
        {
            var b = new Bulle(NomDArmee(e, a)); if (a.Tete.Meneur != null) b.Ligne("À sa tête", a.Tete.Meneur); return b.Ligne("Hommes", TexteDuMonde.Nombre(a.Hommes)).Ligne("Vivres", MotsDuPays.Masse(a.VivresKg)).Ligne("Pour", Vivres(e, a)).Ligne("Près de", e.NomDuLieu(a.CellId, a.Rang));
        }
        public static string Depuis(EtatDuPays e, SiegeLu s) => TexteDuMonde.Jours(Math.Max(0, e.Tick - s.Debut));
        public static Bulle DuSiege(EtatDuPays e, SiegeLu s)
        {
            var b = new Bulle("Siège " + DossierTerritoire.De(e.NomDuLieu(s.CellId))).Ligne("Assiégeant", e.NomDe(s.Assiegeant)).Ligne("Défenseur", s.Defenseur == null ? "aucun" : e.NomDe(s.Defenseur)).Ligne("Depuis", Depuis(e, s)).Ligne("Habitants restés", TexteDuMonde.Nombre(s.Restent) + " sur " + TexteDuMonde.Nombre(s.Habitants)).Ligne("Garnison", TexteDuMonde.Nombre(s.Garnison));
            if (s.Muree) b.Ligne("Brèches", TexteDuMonde.Nombre(s.Breches), s.Breches == 0 ? Ton.Normal : e.EstDesSiens(s.Defenseur) ? Ton.Mauvais : Ton.Bon); else b.Ligne("Murs", "aucun"); return s.Travaux.DernierAssaut is long t ? b.Ligne("Dernier assaut", MotsDeLaGuerre.IlYA(e.Tick - t)) : b;
        }

        // --- La diplomatie -------------------------------------------------------------------------------------------------------------------------

        // Ce qui lie une maison au joueur.
        public static (string dit, Ton ton) Lien(EtatDuPays e, string maison)
        {
            if (e.GuerreAvec(maison) != null) return ("guerre", Ton.Mauvais); if (e.Guerres.Any(g => g.Tete(maison) != null)) return ("allié de guerre", Ton.Bon);
            if (maison != null && maison == e.Suzerain?.Maison) return ("votre suzerain", Ton.Titre); if (e.EstDesSiens(maison)) return ("votre vassal", Ton.Bon);
            var treve = maison == null ? null : e.Treves.FirstOrDefault(t => t.Avec(e.Maison) == maison); return treve != null ? ("trêve jusqu'au " + MotsDuPays.Date(treve.Fin, true), Ton.Bon) : ("paix", Ton.Sourd);
        }
        void Guerre(Feuille f, GuerreEnCours g)
        {
            string adverse = g.Adversaire(e.Maison), nom = e.NomDe(adverse); var cases = new List<Case> { Case.Icone("ModesDeCarte/guerres"), Case.Libelle(nom), Case.Valeur(TexteDuMonde.Jours(Math.Max(0, e.Tick - g.Debut)), Ton.Sourd) };
            // La paix se fait entre ceux qui mènent la guerre : un allié ne la propose pas.
            if (g.Mene(e.Maison)) cases.Add(Case.Bouton(new Geste("Proposer la paix", "AlertesEtOrdres/paix", () => m.Paix(adverse), "Compose une paix et montre ce que l'autre en pense."))); f.Rangee(nom, DeLaGuerre(e, g), () => m.Pays(adverse), cases.ToArray());
        }
        public static Bulle DeLaGuerre(EtatDuPays e, GuerreEnCours g)
        {
            string tete = g.Tete(e.Maison), nom = e.NomDe(g.Adversaire(e.Maison)); var b = new Bulle("Guerre : " + nom, g.Texte == null ? null : MotsDuPays.Phrase(g.Texte)).Ligne("Déclarée par", g.Agresseur == e.Maison ? "vous" : e.NomDe(g.Agresseur));
            if (tete != e.Maison) b.Ligne("Vous aidez", e.NomDe(tete)); foreach (var a in g.Allies.Where(a => a.Maison != e.Maison)) b.Ligne(a.Tete == tete ? "Avec vous" : "Contre vous", e.NomDe(a.Maison), a.Tete == tete ? Ton.Bon : Ton.Mauvais);
            return b.Ligne("Depuis", TexteDuMonde.Jours(Math.Max(0, e.Tick - g.Debut))).Ligne("S'épuise le", MotsDuPays.Date(g.Epuisement, true));
        }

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
