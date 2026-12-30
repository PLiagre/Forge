using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;

namespace Forge.Montagne
{
    // Une ligne d'une page de la ville : son icône, ce qu'elle nomme, une mesure par colonne, et ce que son infobulle ajoute : `Note`, ce qu'il faut en savoir ; `Faute`, ce qui ne va
    // pas ; `Phrase`, où mène un clic, vers ses `Lieux`. `Classe` : la teinte du plan qu'elle porte, -1 aucune. `Part` : ce qu'elle remplit, de 0 à 1 ; `Ton` : celui de ses
    // mesures. Un en-tête nomme les colonnes des lignes qui le suivent.
    public sealed class LigneDite
    {
        public string Cle, Icone, Libelle, Note, Faute, Phrase; public string[] Mesures = new string[0]; public bool EnTete; public Ton Ton = Ton.Normal; public int Classe = -1; public float? Part; public List<LieuDuLivre> Lieux = new List<LieuDuLivre>();
        public LigneDite Cause; // d'où vient ce qu'elle dit : un petit bouton de la même ligne, qui y mène
        // Tout ce qu'elle dit, pour qui la relit.
        public IEnumerable<string> Mots => new[] { Libelle, Note, Faute, Phrase }.Concat(Mesures).Where(m => m != null);
    }

    // Les mots du livre : ce que le monde sert de sa ville, dit au joueur, page par page. Chaque nombre en vient et porte son unité ; une ligne sans rien à dire de plus se tait.
    public static class MotsDuLivre
    {
        // ---------- Les métiers ----------

        // Trois colonnes : les lieux, les foyers, les bras.
        public static List<LigneDite> DesMetiers(LivreLu l)
        {
            var page = new List<LigneDite> { new LigneDite { Libelle = "Métiers", Mesures = new[] { "Lieux", "Foyers", "Bras" }, EnTete = true } };
            foreach (var b in l.Bras)
            {
                var ligne = new LigneDite { Cle = "metier:" + b.Metier, Icone = SignesDeLaVille.Metier(b.Metier, b.Usage), Libelle = b.Nom };
                if (b.Usage != null)
                {
                    ligne.Mesures = new[] { Compter(b.Ateliers, "lieu", "lieux"), Compter(b.Foyers, "foyer", "foyers"), Compter(b.Bras, "bras", "bras") }; long fermes = b.Ateliers - b.Ouverts;
                    if (b.Renfort > 0) ligne.Note = "La ville y prête " + Compter(b.Renfort, "foyer", "foyers") + " de paysans.";
                    if (fermes > 0 && b.Arret != null) ligne.Faute = "Hier, " + Compter(fermes, "lieu est resté fermé", "lieux sont restés fermés") + " : " + Faute(b.Arret, Nom(l, b.ArretMatiere), Nom(l, l.Biens.Find(q => q.Cause?.Usage == b.Usage)?.Bien)) + ".";
                }
                else if (b.Metier == "ouvriers") { ligne.Mesures = new[] { b.Lieux.Count > 0 ? Compter(b.Lieux.Count, "chantier", "chantiers") : null, null, Compter(b.Bras, "bras", "bras") }; ligne.Note = "Des paysans, payés en grain à la journée."; }
                else { ligne.Mesures = new[] { null, b.Foyers > 0 ? Compter(b.Foyers, "foyer", "foyers") : null, Compter(b.Personnes, "personne", "personnes") }; if (b.Metier == "malades") ligne.Note = "La fièvre les tient : ni atelier, ni chantier, ni champ."; }
                page.Add(Mener(ligne, b.Lieux));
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

        // Quatre colonnes : ce qui est en halle, ce qui est entré, ce qui est sorti, la part des habitants pourvus.
        public static List<LigneDite> DeLaHalle(LivreLu l)
        {
            var page = new List<LigneDite> { EnTete(l, "En halle", "Entré", "Sorti", "Pourvus") };
            foreach (var b in l.Biens)
                page.Add(Mener(new LigneDite
                {
                    Cle = "bien:" + b.Bien, Icone = SignesDeLaVille.Matiere(b.Bien), Libelle = b.Nom, Mesures = new[] { Peser(b.StockKg), Peser(b.EntreKg), Peser(b.SortKg), b.Couverture < 0 ? null : Centieme(b.Couverture) }, Part = b.Couverture < 0 ? (float?)null : (float)b.Couverture, Note = Phrase(b.Dit), Faute = b.Cause == null ? null : Manque(b.Cause, l),
                }, b.Cause != null && b.Cause.Lieux.Count > 0 ? b.Cause.Lieux : b.Lieux));
            return page;
        }

        // Trois colonnes : ce qui est en halle, ce qui est entré, ce qui est sorti.
        public static List<LigneDite> DesMatieres(LivreLu l)
        {
            var page = new List<LigneDite> { EnTete(l, "En halle", "Entré", "Sorti") };
            foreach (var m in l.Matieres)
                page.Add(Mener(new LigneDite
                {
                    Cle = "matiere:" + m.Matiere, Icone = SignesDeLaVille.Matiere(m.Matiere), Libelle = m.Nom, Mesures = new[] { Peser(m.StockKg), Peser(m.EntreKg), Peser(m.SortKg) }, Note = Phrase(m.Dit + (m.DonneKgParJour < 0 ? "" : " ; " + Peser(m.DonneKgParJour) + " par jour au plus")),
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

        // Le grain des habitants : ce qu'ils en ont et les jours qu'il leur fait, puis ses mouvements.
        public static List<LigneDite> DuPanier(LivreLu l)
        {
            var p = l.Panier; long jours = (long)Math.Floor(p.ReserveJours), dus = (long)Math.Ceiling(p.DetteJours - 0.05);
            var page = new List<LigneDite> { Mener(new LigneDite
            {
                Cle = "panier", Icone = SignesDeLaVille.GRAIN, Libelle = "Grain des habitants", Mesures = new[] { Peser(p.StockKg), !p.Habite ? null : jours > 0 ? TexteDuMonde.Jours(jours) + " de vivres" : "moins d'un jour de vivres" }, Note = !p.Habite ? null : jours > 0 ? "De quoi manger " + TexteDuMonde.Jours(jours) + "." : "Pas de quoi manger un jour.",
                Faute = p.FaimJours > 0 || dus > 0 ? "Tout le bourg a faim" + (p.FaimJours > 0 ? " depuis " + TexteDuMonde.Jours(p.FaimJours) : "") + (dus > 0 ? ", et il manque à chacun " + TexteDuMonde.Jours(dus) + " de grain." : ".") : null,
            }, p.Lieux), EnTete(l) };
            foreach (var m in p.Postes) page.Add(Mouvement("panier:", m, AU_PANIER)); return page;
        }
        // Le grain du maître : ce qu'il en a, ce que ses chantiers doivent en laisser, puis ses mouvements.
        public static List<LigneDite> DuGrenier(LivreLu l)
        {
            var g = l.Grenier; var page = new List<LigneDite> { Mener(new LigneDite
            {
                Cle = "grenier", Icone = SignesDeLaVille.GRENIER, Libelle = "Grenier du maître", Mesures = new[] { Peser(g.StockKg), g.ReserveKg > 0 ? "réserve de " + Peser(g.ReserveKg) : null }, Note = g.ReserveKg > 0 ? "Les chantiers en laissent " + Peser(g.ReserveKg) + " : sa réserve." : null,
                Faute = g.ReserveKg > g.StockKg ? "La réserve n'y est pas : les chantiers attendent." : null,
            }, g.Lieux), EnTete(l) };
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
        static LigneDite Mouvement(string stock, MouvementDuLivre m, Dictionary<string, string> mots) => Mener(new LigneDite { Cle = stock + m.Poste, Icone = SignesDeLaVille.Mouvement(m.Poste), Libelle = mots.TryGetValue(m.Poste, out string dit) ? dit : "Autre", Mesures = new[] { (m.Kg > 0 ? "+" : "") + Peser(m.Kg) }, Ton = m.Kg > 0 ? Ton.Bon : Ton.Mauvais }, m.Lieux);

        // ---------- Le plan ----------

        // Ce que ce plan promet, si rien n'y change.
        public static List<LigneDite> DesPromesses(AttenduLu a) => new List<LigneDite>
        {
            Promettre(SignesDeLaVille.RUINE, "Le feu y prendra", a.Incendies, "incendie", "incendies"), Promettre(SignesDeLaVille.LOGIS, "Il brûlera", a.Maisons, "maison", "maisons"), Promettre(SignesDeLaVille.FIEVRE, "La fièvre y viendra", a.Fievres, "fièvre", "fièvres"), Promettre(SignesDeLaVille.MORTS, "Feux et fièvres tueront", a.Morts, "habitant", "habitants"),
        };
        static LigneDite Promettre(string icone, string quoi, double n, string un, string plusieurs) => new LigneDite { Icone = icone, Libelle = quoi, Mesures = new[] { Compter((long)Math.Round(n), un, plusieurs) } };

        // Ses eaux, de la plus sale à la plus claire ; d'une eau sale, ce qui la salit d'abord.
        public static List<LigneDite> DesEaux(PlanDuLivre p) => p.Eaux.ConvertAll(e =>
        {
            var eau = Mener(new LigneDite { Cle = "eau:" + e.Nom, Icone = SignesDeLaVille.PASTILLE, Classe = e.Classe, Libelle = e.Nom, Mesures = new[] { e.Mot, Compter(e.Habitants, "habitant", "habitants") } }, e.Lieux); if (e.Classe < SALE || e.Souillent.Count == 0) return eau;
            var s = e.Souillent[0]; eau.Cause = Mener(new LigneDite { Cle = "rejet:" + e.Nom, Icone = SignesDeLaVille.Usage(s.Usage), Libelle = s.Nom, Note = "Première à la salir : " + Centieme(s.Part) + " de ses souillures, " + Compter(s.Maisons, "maison", "maisons") + "." }, s.Lieux); return eau;
        });
        const int SALE = 2; // le mot à partir duquel une eau vaut qu'on dise qui la salit

        // Les maisons les plus mal placées, vue par vue : le pire mot, et combien le portent.
        public static List<LigneDite> DesPires(PlanDuLivre p) => p.Vues.ConvertAll(v => { var pire = v.Mots[v.Pire]; return Mener(new LigneDite { Cle = "vue:" + v.Vue, Icone = SignesDeLaVille.PASTILLE, Classe = v.Pire, Libelle = v.Nom, Mesures = new[] { pire.mot, Compter(pire.maisons, "maison", "maisons") }, Note = Phrase(v.Dit) }, v.Lieux); });

        // Les feux et les fièvres passés, du plus récent au plus ancien.
        public static List<LigneDite> DesMalheurs(PlanDuLivre p)
        {
            var malheurs = new List<(long jours, LigneDite ligne)>();
            foreach (var i in p.Incendies) malheurs.Add((i.IlYAJours, Mener(new LigneDite { Cle = "feu:" + i.Tick, Icone = SignesDeLaVille.RUINE, Libelle = "Feu, " + i.Rue, Mesures = new[] { MotsDesTravaux.IlYA(i.IlYAJours), Compter(i.Lots.Count, "maison", "maisons") }, Note = Bilan(i.Morts, i.GrainKg > 0 ? Peser(i.GrainKg) + " de grain brûlé" : null, i.EnRuine > 0 ? Compter(i.EnRuine, "maison encore en ruine", "maisons encore en ruine") : null) }, i.Lieux)));
            foreach (var f in p.Fievres) malheurs.Add((f.IlYAJours, Mener(new LigneDite { Cle = "fievre:" + f.Tick + ":" + f.Nom, Icone = SignesDeLaVille.FIEVRE, Libelle = "Fièvre, " + f.Nom, Mesures = new[] { MotsDesTravaux.IlYA(f.IlYAJours), Compter(f.Malades, "malade", "malades") }, Note = Bilan(f.Morts, f.EnCours ? "elle court encore" : null) }, f.Lieux)));
            return malheurs.OrderBy(m => m.jours).Select(m => m.ligne).ToList();
        }
        static string Bilan(long morts, params string[] reste) => Phrase(string.Join(", ", new[] { morts > 0 ? Compter(morts, "mort", "morts") : "aucun mort" }.Concat(reste.Where(r => r != null))));

        // ---------- Ce que la ville a fait seule ----------

        // Du plus récent au plus ancien ; la mesure dit quand.
        public static List<LigneDite> DesGestes(LivreLu l, CiteLue c)
        {
            int rang = 0; return l.Gestes.ConvertAll(g => Mener(new LigneDite { Cle = "geste:" + g.Tick + ":" + rang++, Icone = Signe(g), Libelle = LeGeste(g, c), Mesures = new[] { MotsDesTravaux.IlYA(g.IlYAJours) }, Note = Raison(g.Regle), Faute = g.Refus == null ? null : TexteDuMonde.Refus("Refusé par le monde : " + g.Refus) }, g.Lieux));
        }
        // À qui ces gestes sont dus.
        public static string DeQui(CiteLue c) => c.Joueur != null && c.Joueur == c.Maitre ? "Ce que les syndics ont fait" : "Ce que son maître a fait";

        static string Signe(GesteDuLivre g)
        {
            switch (g.Geste)
            {
                case "ameliorer_une_maison": return "Cabinet/ameliorer"; case "agrandir_la_ville": return SignesDeLaVille.Ouvrage(g.Ouvrage, null); case "reparer_les_murs": return SignesDeLaVille.MURS; case "ouvrir_grenier": return SignesDeLaVille.GRENIER; case "donner_une_consigne": return SignesDeLaVille.CONSIGNE; default: return SignesDeLaVille.Usage(g.Usage);
            }
        }
        static string LeGeste(GesteDuLivre g, CiteLue c)
        {
            string usage = g.Usage != null && c.Usages.TryGetValue(g.Usage, out string nom) ? nom.ToLowerInvariant() : null;
            switch (g.Geste)
            {
                case "batir_sur_un_lot": return g.Usage == ClientCite.PUITS ? "Creuser un puits" : "Bâtir : " + (usage ?? "maison"); case "amenager_une_maison": return "Aménager : " + (usage ?? "maison"); case "ameliorer_une_maison": return "Améliorer une maison";
                case "agrandir_la_ville": return g.Ouvrage == ClientCite.FORTERESSE ? "Agrandir le château" : "Agrandir les murs"; case "reparer_les_murs": return "Réparer les murs"; case "ouvrir_grenier": return "Ouvrir le grenier" + (g.Kg > 0 ? " : " + Peser(g.Kg) : "");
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
                case "murs_perces_se_reparent": return "Un assaut les avait ouverts."; case "maison_brulee_se_releve": return "Elle avait brûlé."; case "puits_ou_l_eau_est_loin": return "Trop de foyers y allaient loin chercher l'eau."; default: return null;
            }
        }

        // ---------- Les tournures ----------

        static LigneDite EnTete(LivreLu l, params string[] colonnes) => new LigneDite { Libelle = l.Jours > 0 ? "Depuis " + TexteDuMonde.Jours(l.Jours) : "Depuis ce matin", Mesures = colonnes, EnTete = true };
        // Une ligne qui a des lieux dit au survol où mène un clic.
        public static LigneDite Mener(LigneDite l, List<LieuDuLivre> lieux)
        {
            l.Lieux = lieux; if (lieux.Count == 1) l.Phrase = lieux[0].Nom != null ? "Y mène : " + lieux[0].Nom + "." : lieux[0].Lot >= 0 ? "Mène à cette maison." : "Mène sur place."; else if (lieux.Count > 1) l.Phrase = "Mène au premier de ses " + Compter(lieux.Count, "lieu", "lieux") + " ; cliquez encore pour le suivant."; return l;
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
