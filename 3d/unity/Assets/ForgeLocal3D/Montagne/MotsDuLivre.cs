using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;

namespace Forge.Montagne
{
    // Une ligne du livre telle qu'elle s'écrit, et les lieux où elle mène.
    public sealed class LigneDite { public LigneDeRegistre Ligne; public List<LieuDuLivre> Lieux; }

    // Les mots du livre : ce que le monde sert de sa ville, dit au joueur, page par page. Chaque nombre en vient et porte son unité ; une
    // ligne sans rien à dire de plus se tait.
    public static class MotsDuLivre
    {
        public static readonly float[] COLONNES_DES_METIERS = { 116, 130, 168 }, COLONNES_DE_LA_HALLE = { 108, 108, 108, 92 }, COLONNES_DU_GRAIN = { 130 }, COLONNES_DES_GESTES = { 146 }, COLONNES_DU_PLAN = { 196, 150 };
        static readonly List<LieuDuLivre> NULLE_PART = new List<LieuDuLivre>();

        // ---------- Les métiers ----------

        public static List<LigneDite> DesMetiers(LivreLu l)
        {
            var page = new List<LigneDite>();
            foreach (var b in l.Bras)
            {
                var ligne = new LigneDeRegistre { Cle = "metier:" + b.Metier, Libelle = b.Nom };
                if (b.Usage != null)
                {
                    ligne.Mesures = new[] { Compter(b.Ateliers, "lieu", "lieux"), Compter(b.Foyers, "foyer", "foyers"), Compter(b.Bras, "bras", "bras") }; long fermes = b.Ateliers - b.Ouverts;
                    if (b.Renfort > 0) ligne.Note = "La ville y prête " + Compter(b.Renfort, "foyer", "foyers") + " de paysans.";
                    if (fermes > 0 && b.Arret != null) ligne.Faute = "Hier, " + Compter(fermes, "lieu est resté fermé", "lieux sont restés fermés") + " : " + Faute(b.Arret, Nom(l, b.ArretMatiere), Nom(l, l.Biens.Find(q => q.Cause?.Usage == b.Usage)?.Bien)) + ".";
                }
                else if (b.Metier == "ouvriers") { ligne.Mesures = new[] { b.Lieux.Count > 0 ? Compter(b.Lieux.Count, "chantier", "chantiers") : null, null, Compter(b.Bras, "bras", "bras") }; ligne.Note = "Des paysans, payés en grain à la journée."; }
                else { ligne.Mesures = new[] { null, b.Foyers > 0 ? Compter(b.Foyers, "foyer", "foyers") : null, Compter(b.Personnes, "personne", "personnes") }; if (b.Metier == "malades") ligne.Note = "La fièvre les tient : ni atelier, ni chantier, ni champ."; }
                page.Add(Dire(ligne, b.Lieux));
            }
            return page;
        }

        // Pourquoi un atelier n'a pas ouvert ; `matiere` et `bien` : les noms de celle qu'il attendait et de ce qu'il fait, nuls s'ils ne se savent pas.
        public static string Faute(string arret, string matiere, string bien)
        {
            switch (arret)
            {
                case "halle_pleine": return bien == null ? "la halle est pleine" : "la halle a déjà assez " + De(bien);
                case "sans_matiere": return matiere == null ? "faute de matière" : "faute " + De(matiere);
                case "sans_bras": return "faute de bras";
                case "hors_les_murs": return "la place est assiégée";
                case "sans_chalands": return "trop peu de chalands";
                default: return "l'atelier est resté fermé";
            }
        }

        // ---------- La halle ----------

        public static List<LigneDite> DeLaHalle(LivreLu l)
        {
            var page = new List<LigneDite> { Rubrique("Ce que la ville fait"), EnTete(l, "En halle", "Entré", "Sorti", "Pourvus") };
            foreach (var b in l.Biens)
                page.Add(Dire(new LigneDeRegistre { Cle = "bien:" + b.Bien, Libelle = b.Nom, Mesures = new[] { Peser(b.StockKg), Peser(b.EntreKg), Peser(b.SortKg), b.Couverture < 0 ? null : Centieme(b.Couverture) }, Note = Phrase(b.Dit), Faute = b.Cause == null ? null : Manque(b.Cause, l) }, b.Cause != null && b.Cause.Lieux.Count > 0 ? b.Cause.Lieux : b.Lieux));
            page.Add(Rubrique("Ce que ses ateliers emploient")); page.Add(EnTete(l, "En halle", "Entré", "Sorti"));
            foreach (var m in l.Matieres)
                page.Add(Dire(new LigneDeRegistre
                {
                    Cle = "matiere:" + m.Matiere, Libelle = m.Nom, Mesures = new[] { Peser(m.StockKg), Peser(m.EntreKg), Peser(m.SortKg) }, Note = Phrase(m.Dit + (m.DonneKgParJour < 0 ? "" : " ; " + Peser(m.DonneKgParJour) + " par jour au plus")),
                    Faute = m.Manque ? m.Epuisee ? "Il n'y en a plus, et des ateliers l'attendent." : "Des ateliers en attendent encore." : m.Epuisee ? "Il n'y en a plus à prendre." : null,
                }, m.Lieux));
            return page;
        }

        // Pourquoi un bien manque : le maillon qui le retient, et les foyers qu'il y faudrait pour que personne n'en manque.
        public static string Manque(CauseDuLivre c, LivreLu l)
        {
            string atelier = l.Bras.Find(b => b.Usage == c.Usage)?.Atelier.ToLowerInvariant() ?? "atelier", matiere = Nom(l, c.Matiere);
            switch (c.Arret)
            {
                case "sans_atelier": return "Il en manque : pas de " + atelier + " dans la ville.";
                case "trop_peu": return "Il en manque : trop peu de " + atelier + "s. Il y faudrait " + Compter(c.FoyersDePlus, "foyer", "foyers") + " de plus.";
                case "en_route": return "Il en manquait hier ; de quoi y pourvoir attend à la halle.";
                case "sans_matiere": return "Il en manque : pas assez " + De(matiere ?? "matière") + " pour les " + atelier + "s.";
                case "sans_bras": return "Il en manque : pas assez de bras pour les " + atelier + "s.";
                case "hors_les_murs": return "Il en manque : la place est assiégée, et les " + atelier + "s sont hors les murs.";
                default: return "Il en manque.";
            }
        }

        // ---------- Le grain ----------

        public static List<LigneDite> DuGrain(LivreLu l)
        {
            var p = l.Panier; var g = l.Grenier; var page = new List<LigneDite> { Rubrique("Le grain des habitants") }; long jours = (long)Math.Floor(p.ReserveJours), dus = (long)Math.Ceiling(p.DetteJours - 0.05);
            page.Add(Dire(new LigneDeRegistre
            {
                Cle = "panier", Libelle = "Dans leurs greniers", Mesures = new[] { Peser(p.StockKg) }, Note = !p.Habite ? null : jours > 0 ? "De quoi manger " + TexteDuMonde.Jours(jours) + "." : "Pas de quoi manger un jour.",
                Faute = p.FaimJours > 0 || dus > 0 ? "Tout le bourg a faim" + (p.FaimJours > 0 ? " depuis " + TexteDuMonde.Jours(p.FaimJours) : "") + (dus > 0 ? ", et il manque à chacun " + TexteDuMonde.Jours(dus) + " de grain." : ".") : null,
            }, p.Lieux)); page.Add(EnTete(l));
            foreach (var m in p.Postes) page.Add(Mouvement("panier:", m, AU_PANIER));
            page.Add(Rubrique("Le grain du maître"));
            page.Add(Dire(new LigneDeRegistre { Cle = "grenier", Libelle = "Dans son grenier", Mesures = new[] { Peser(g.StockKg) }, Note = g.ReserveKg > 0 ? "Les chantiers en laissent " + Peser(g.ReserveKg) + " : sa réserve." : null, Faute = g.ReserveKg > g.StockKg ? "La réserve n'y est pas : les chantiers attendent." : null }, g.Lieux)); page.Add(EnTete(l));
            foreach (var m in g.Postes) page.Add(Mouvement("grenier:", m, AU_GRENIER)); return page;
        }

        static readonly Dictionary<string, string> AU_PANIER = new Dictionary<string, string>
        {
            { "recolte", "Récolté" }, { "villages", "Venu des villages" }, { "ventes", "Payé à la halle par les villages" }, { "salaires", "Journées payées aux chantiers" }, { "secours", "Secours du grenier" }, { "commerce", "Commerce" }, { "moulins", "Au moulin, pas encore en pain" },
            { "repas", "Mangé" }, { "levee", "Levé par le maître" }, { "droits", "Droits du moulin et du four" }, { "departs", "Emporté par ceux qui partent" }, { "guerre", "Pris par la guerre" }, { "gestes", "Dépensé par ordre" }, { "pertes", "Perdu" }, { "feux", "Brûlé" },
        };
        static readonly Dictionary<string, string> AU_GRENIER = new Dictionary<string, string>
        {
            { "levees", "Levé sur ses terres" }, { "droits", "Droits du moulin et du four" }, { "commerce", "Commerce" }, { "salaires", "Journées des chantiers" }, { "pertes", "Gâté" }, { "gestes", "Dépensé par ordre" }, { "guerre", "Pris par la guerre" }, { "repas", "Mangé par ses gens" }, { "departs", "Emporté" }, { "recolte", "Récolté" }, { "feux", "Brûlé" },
        };
        static LigneDite Mouvement(string stock, MouvementDuLivre m, Dictionary<string, string> mots) => Dire(new LigneDeRegistre { Cle = stock + m.Poste, Libelle = mots.TryGetValue(m.Poste, out string dit) ? dit : "Autre", Mesures = new[] { (m.Kg > 0 ? "+" : "") + Peser(m.Kg) } }, m.Lieux);

        // ---------- Le plan ----------

        // Ce que le plan promet ; ses eaux, de la plus sale à la plus claire, et qui les salit ; le pire mot de chaque vue et les maisons qui le
        // portent ; puis les feux et les fièvres passés, du plus récent au plus ancien.
        public static List<LigneDite> DuPlan(LivreLu l)
        {
            var p = l.Plan; var page = new List<LigneDite> { Rubrique("Si rien n'y change, en " + TexteDuMonde.Nombre(p.Ans) + " ans") }; void Promettre(string quoi, double n, string un, string plusieurs) => page.Add(Dire(new LigneDeRegistre { Libelle = quoi, Mesures = new[] { null, Compter((long)Math.Round(n), un, plusieurs) } }, NULLE_PART));
            Promettre("Le feu y prendra", p.Attendu.Incendies, "incendie", "incendies"); Promettre("Il brûlera", p.Attendu.Maisons, "maison", "maisons"); Promettre("La fièvre y viendra", p.Attendu.Fievres, "fièvre", "fièvres"); Promettre("Feux et fièvres tueront", p.Attendu.Morts, "habitant", "habitants");
            page.Add(Rubrique("Les eaux"));
            foreach (var e in p.Eaux)
            {
                page.Add(Dire(new LigneDeRegistre { Cle = "eau:" + e.Nom, Libelle = e.Nom, Mesures = new[] { e.Mot, Compter(e.Habitants, "habitant", "habitants") } }, e.Lieux));
                if (e.Classe >= SALE && e.Souillent.Count > 0) { var s = e.Souillent[0]; page.Add(Dire(new LigneDeRegistre { Cle = "rejet:" + e.Nom, Libelle = "Qui la salit d'abord : " + s.Nom.ToLowerInvariant(), Mesures = new[] { Centieme(s.Part), Compter(s.Maisons, "maison", "maisons") } }, s.Lieux)); }
            }
            page.Add(Rubrique("Les maisons les plus mal placées")); foreach (var v in p.Vues) { var pire = v.Mots[v.Pire]; page.Add(Dire(new LigneDeRegistre { Cle = "vue:" + v.Vue, Libelle = v.Nom, Mesures = new[] { pire.mot, Compter(pire.maisons, "maison", "maisons") }, Note = Phrase(v.Dit) }, v.Lieux)); }
            page.Add(Rubrique("Feux et fièvres")); var malheurs = new List<(long jours, LigneDite ligne)>();
            foreach (var i in p.Incendies) malheurs.Add((i.IlYAJours, Dire(new LigneDeRegistre { Cle = "feu:" + i.Tick, Libelle = "Feu, " + i.Rue, Mesures = new[] { FeuilletDesTravaux.IlYA(i.IlYAJours), Compter(i.Lots.Count, "maison", "maisons") }, Note = Bilan(i.Morts, i.GrainKg > 0 ? Peser(i.GrainKg) + " de grain brûlé" : null, i.EnRuine > 0 ? Compter(i.EnRuine, "maison encore en ruine", "maisons encore en ruine") : null) }, i.Lieux)));
            foreach (var f in p.Fievres) malheurs.Add((f.IlYAJours, Dire(new LigneDeRegistre { Cle = "fievre:" + f.Tick + ":" + f.Nom, Libelle = "Fièvre, " + f.Nom, Mesures = new[] { FeuilletDesTravaux.IlYA(f.IlYAJours), Compter(f.Malades, "malade", "malades") }, Note = Bilan(f.Morts, f.EnCours ? "elle court encore" : null) }, f.Lieux)));
            foreach (var m in malheurs.OrderBy(m => m.jours)) page.Add(m.ligne); if (malheurs.Count == 0) page.Add(Dire(new LigneDeRegistre { Libelle = "Ni feu ni fièvre encore." }, NULLE_PART)); return page;
        }
        const int SALE = 2; // le mot à partir duquel une eau vaut qu'on dise qui la salit
        static string Bilan(long morts, params string[] reste) => Phrase(string.Join(", ", new[] { morts > 0 ? Compter(morts, "mort", "morts") : "aucun mort" }.Concat(reste.Where(r => r != null))));

        // ---------- Ce que la ville a fait seule ----------

        public static List<LigneDite> DesGestes(LivreLu l, CiteLue c)
        {
            var page = new List<LigneDite> { Rubrique(c.Joueur != null && c.Joueur == c.Maitre ? "Ce que les syndics ont fait" : "Ce que son maître a fait") }; int rang = 0;
            foreach (var g in l.Gestes)
                page.Add(Dire(new LigneDeRegistre { Cle = "geste:" + g.Tick + ":" + rang++, Libelle = LeGeste(g, c), Mesures = new[] { FeuilletDesTravaux.IlYA(g.IlYAJours) }, Note = Raison(g.Regle), Faute = g.Refus == null ? null : TexteDuMonde.Refus("Refusé par le monde : " + g.Refus) }, g.Lieux));
            if (rang == 0) page.Add(Dire(new LigneDeRegistre { Libelle = "Rien encore." }, NULLE_PART)); return page;
        }

        static string LeGeste(GesteDuLivre g, CiteLue c)
        {
            string usage = g.Usage != null && c.Usages.TryGetValue(g.Usage, out string nom) ? nom.ToLowerInvariant() : null;
            switch (g.Geste)
            {
                case "batir_sur_un_lot": return g.Usage == ClientCite.PUITS ? "Creuser un puits" : "Bâtir : " + (usage ?? "maison"); case "amenager_une_maison": return "Aménager : " + (usage ?? "maison"); case "ameliorer_une_maison": return "Améliorer une maison";
                case "agrandir_la_ville": return g.Ouvrage == ClientCite.FORTERESSE ? "Agrandir le château" : "Agrandir les murs"; case "ouvrir_grenier": return "Ouvrir le grenier" + (g.Kg > 0 ? " : " + Peser(g.Kg) : "");
                case "donner_une_consigne":
                    if (g.Reserve >= 0) return g.Reserve == 0 ? "Consigne : aucune réserve" : "Consigne : garder " + TexteDuMonde.Jours(g.Reserve) + " de grain"; if (g.Confies != null) return "Consigne aux syndics";
                    return string.IsNullOrEmpty(g.DAbord) ? "Consigne : aucun métier d'abord" : "Consigne : " + (c.Usages.TryGetValue(g.DAbord, out string d) ? d.ToLowerInvariant() : "un atelier") + " d'abord";
                default: return "Un ordre";
            }
        }
        // Ce qui a décidé la ville, d'après la règle que le monde nomme.
        static string Raison(string regle)
        {
            switch (regle)
            {
                case "atelier_du_bien_qui_manque": case "metier_du_bien_qui_manque": return "Pour le bien qui manquait le plus."; case "forteresse_quand_le_grenier_deborde": case "enceinte_quand_le_grenier_deborde": return "Le grenier débordait.";
                case "maison_neuve_quand_les_gens_arrivent": return "Des gens arrivaient, sans logis."; case "la_plus_pauvre_maison_s_ameliore": return "C'était la plus pauvre."; case "secours_apres_faim": return "La ville avait faim.";
                case "maison_brulee_se_releve": return "Elle avait brûlé."; case "puits_ou_l_eau_est_loin": return "Trop de foyers y allaient loin chercher l'eau."; default: return null;
            }
        }

        // ---------- Les tournures ----------

        static LigneDite Rubrique(string titre) => new LigneDite { Ligne = new LigneDeRegistre { Libelle = titre, Rubrique = true }, Lieux = NULLE_PART };
        static LigneDite EnTete(LivreLu l, params string[] colonnes) => new LigneDite { Ligne = new LigneDeRegistre { Libelle = l.Jours > 0 ? "Depuis " + TexteDuMonde.Jours(l.Jours) : "Depuis ce matin", Mesures = colonnes, EnTete = true }, Lieux = NULLE_PART };
        // Une ligne qui a des lieux dit au survol où mène un clic.
        static LigneDite Dire(LigneDeRegistre l, List<LieuDuLivre> lieux)
        {
            if (lieux.Count == 1) l.Phrase = lieux[0].Nom != null ? "Y mène : " + lieux[0].Nom + "." : lieux[0].Lot >= 0 ? "Mène à cette maison." : "Mène sur place."; else if (lieux.Count > 1) l.Phrase = "Mène au premier de ses " + Compter(lieux.Count, "lieu", "lieux") + " ; cliquez encore pour le suivant.";
            return new LigneDite { Ligne = l, Lieux = lieux };
        }

        static string Nom(LivreLu l, string matiere) => matiere == null ? null : (l.Biens.Find(b => b.Bien == matiere)?.Nom ?? l.Matieres.Find(m => m.Matiere == matiere)?.Nom)?.ToLowerInvariant();
        public static string Phrase(string dit) => char.ToUpperInvariant(dit[0]) + dit.Substring(1) + ".";
        public static string De(string mot) => string.IsNullOrEmpty(mot) ? "" : ("aeiouyéèêh".IndexOf(mot[0]) >= 0 ? "d'" : "de ") + mot;
        public static string Compter(long n, string un, string plusieurs) => TexteDuMonde.Nombre(n) + " " + (n > 1 ? plusieurs : un);
        // Une masse au kilo près ; sous dix kilos, au dixième.
        public static string Peser(double kg) => TexteDuMonde.Masse(Math.Round(kg, Math.Abs(kg) < 10 ? 1 : Math.Abs(kg) < 1000 ? 0 : 3));
        public static string Centieme(double part) => Math.Floor(part * 100 + 1e-9).ToString("0") + "\u00A0%"; // tout le bourg n'est pourvu qu'à cent pour cent
    }
}
