using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;

namespace Forge.Montagne
{
    // Les mots des habitants : un passant, ou ceux d'une maison. Leur métier, leur logis, leur atelier et leur table sont ceux que sert le monde ; ce que chacun fait à cette heure est ce que
    // la rue en montre. Personne n'y a de nom : le monde n'en donne pas.
    public static class MotsDesGens
    {
        // Un passant, par son état s'il en a un, sinon par son métier et sa place au foyer.
        public static string Nommer(Personne p, MetiersLus m)
        {
            switch (p.corps)
            {
                case PeupleDeLaCite.NOBLE: return p.role == "grand fils" ? "Jeune gentilhomme" : "Gentilhomme"; case PeupleDeLaCite.DAME: return p.role == "grande fille" ? "Demoiselle" : "Dame";
                case PeupleDeLaCite.MOINE: return "Frère cordelier"; case PeupleDeLaCite.SOLDAT: return "Homme du guet";
            }
            if (p.poste == PeupleDeLaCite.SERVICE) return "Servante";
            string un = DesMetiers(p.metier, m).ToLowerInvariant(), metier = un.TrimEnd('s'); if (p.poste == "aumône") return p.role == "ancienne" ? "Mendiante" : "Mendiant";
            switch (p.role)
            {
                case "homme": return char.ToUpperInvariant(metier[0]) + metier.Substring(1);
                case "femme": return "Femme " + MotsDuLivre.De(metier); case "grand fils": return "Fils " + MotsDuLivre.De(metier); case "grande fille": return "Fille " + MotsDuLivre.De(metier); case "enfant": return "Enfant " + MotsDuLivre.De(metier);
                default: return (p.role == "ancienne" ? "Mère " : "Père ") + MotsDuLivre.De(metier); // un nom tient dans le titre du volet, quel que soit le métier
            }
        }
        static string DesMetiers(string metier, MetiersLus m) => m.Metiers.Find(q => q.Metier == metier)?.Nom ?? "Paysans";
        public static string Signe(string metier, MetiersLus m) => SignesDeLaVille.Metier(metier, m.Metiers.Find(q => q.Metier == metier)?.Usage);

        // Ce qu'il fait, où il vit, où il travaille, ce qu'il mange.
        public static List<LigneDite> DUnPassant(Personne p, string fait, MetiersLus m, SiteLu s, CiteLue c)
        {
            var page = new List<LigneDite> { new LigneDite { Cle = "fait", Icone = "Cabinet/pas", Libelle = "À cette heure", Mesures = new[] { fait ?? "Au logis" } } }; var l = m.Logis.Find(q => q.Lot == p.lot);
            if (l != null) page.Add(MotsDuLivre.Mener(new LigneDite { Cle = "logis", Icone = SignesDeLaVille.Usage(l.Usage), Libelle = "Vit " + MotsDesTravaux.Quartier(s, s.Lots[p.lot]), Mesures = new[] { c.Niveaux[l.Niveau - 1] }, Note = l.Usage == "logis" ? null : MotsDesTravaux.Nommer(c, l.Niveau, l.Usage) + "." }, Lot(p.lot)));
            if (p.chantier != null) page.Add(new LigneDite { Cle = "travail", Icone = SignesDeLaVille.CHANTIER, Libelle = "Travaille au chantier", Mesures = new[] { p.chantier.ouvrage == ClientCite.FORTERESSE ? "du château" : p.chantier.ouvrage == ClientCite.ENCEINTE ? "des murs" : "d'une maison" }, Note = "Payé en grain à la journée.", Lieux = p.chantier.lot >= 0 ? Lot(p.chantier.lot) : new List<LieuDuLivre>(), Phrase = p.chantier.lot >= 0 ? "Mène à ce chantier." : null });
            else if (p.ouvrage >= 0) { var ouvrage = DeLOuvrage(p.ouvrage, m, c); if (p.metier == PeupleDeLaCite.PAYSANS) ouvrage.Note = (p.atelier >= 0 ? "Prête" : "Son foyer prête") + " ses bras à un métier que la ville sert d'abord.\n" + ouvrage.Note; page.Add(ouvrage); }
            else if (p.charrette != null) page.Add(new LigneDite { Cle = "travail", Icone = SignesDeLaVille.GRAIN, Libelle = "Travaille", Mesures = new[] { "au charroi" }, Note = "Sa charrette porte aujourd'hui " + string.Join(", puis ", p.charrette.Dites) + "." });
            else if (p.poste == "champ" || p.poste == "route") page.Add(new LigneDite { Cle = "travail", Icone = SignesDeLaVille.GRAIN, Libelle = "Travaille", Mesures = new[] { "la terre du bourg" } });
            else if (p.poste == PeupleDeLaCite.GUET) page.Add(new LigneDite { Cle = "travail", Icone = SignesDeLaVille.MURS, Libelle = "Travaille", Mesures = new[] { "au guet" }, Note = "Les habitants gardent leurs portes à tour de rôle." });
            page.AddRange(DeLaTable(m)); return page;
        }

        // Combien logent sous ce toit : les foyers, et les habitants qu'ils comptent en moyenne.
        public static (string foyers, string habitants) Compter(int tous, MetiersLus m) => (MotsDuLivre.Compter(tous, "foyer", "foyers"), MotsDuLivre.Compter((long)Math.Round(tous * (double)m.Habitants / Math.Max(1, m.Foyers)), "habitant", "habitants"));

        // Ceux qui logent dans une maison, métier par métier, et où ils travaillent ; puis ses malades, et leur table.
        public static List<LigneDite> DUneMaison(int lot, IReadOnlyList<(string metier, int ouvrage, int foyers)> foyers, MetiersLus m, CiteLue c)
        {
            var page = new List<LigneDite>(); int rang = 0;
            foreach (var (metier, ouvrage, n) in foyers)
            {
                var ligne = ouvrage < 0 ? new LigneDite() : DeLOuvrage(ouvrage, m, c); ligne.Cle = "metier:" + metier + ":" + rang++; ligne.Icone = Signe(metier, m); ligne.Libelle = DesMetiers(metier, m); ligne.Mesures = new[] { MotsDuLivre.Compter(n, "foyer", "foyers") };
                if (ouvrage >= 0 && metier == PeupleDeLaCite.PAYSANS) ligne.Note = (n > 1 ? "Prêtés" : "Prêté") + " à un atelier.\n" + ligne.Note; page.Add(ligne);
            }
            if (page.Count == 0) return page; long malades = m.Logis.Find(q => q.Lot == lot)?.Malades ?? 0;
            if (malades > 0) page.Add(new LigneDite { Cle = "malades", Icone = SignesDeLaVille.FIEVRE, Libelle = "Au lit, de fièvre", Mesures = new[] { MotsDuLivre.Compter(malades, "personne", "personnes") }, Faute = "La fièvre tient " + MotsDuLivre.Compter(malades, "personne", "personnes") + " au lit." }); page.AddRange(DeLaTable(m)); return page;
        }

        // L'atelier ou la boutique où un foyer travaille, par son rang dans la liste du monde, les boutiques après les ateliers : ce qu'il a fait hier, ou pourquoi il n'a pas ouvert. La
        // halle, le moulin et le four communs n'ont pas de lot : ils ne mènent nulle part.
        static LigneDite DeLOuvrage(int rang, MetiersLus m, CiteLue c)
        {
            if (rang >= m.Ateliers.Count) { var b = m.Boutiques[rang - m.Ateliers.Count]; return Mener(new LigneDite { Cle = "travail", Icone = SignesDeLaVille.Usage("echoppe"), Libelle = "Travaille", Mesures = new[] { "à la boutique" }, Note = b.Ouverte ? "La boutique était ouverte hier." : null, Faute = b.Ouverte ? null : "La boutique n'a pas ouvert hier : trop peu de chalands." }, b.Lot); }
            var a = m.Ateliers[rang]; string ou = a.Commun ?? c.Usages[a.Usage]; var ligne = new LigneDite { Cle = "travail", Icone = SignesDeLaVille.Usage(a.Usage), Libelle = "Travaille", Mesures = new[] { ou } };
            if (a.Ouvert) ligne.Note = ou + " : " + TexteDuMonde.Nombre(a.Bras) + " bras au travail hier, " + MotsDuLivre.Peser(a.FaitKg) + " " + MotsDuLivre.De(Produit(a, m).ToLowerInvariant()) + "."; // un tisserand fait moins d'un kilo de drap par jour
            else ligne.Faute = ou + " : " + Ferme(a, m);
            return Mener(ligne, a.Lot);
        }
        static MetierLu Du(AtelierLu a, MetiersLus m) => m.Metiers.Find(q => q.Metier == a.Metier);
        static string Produit(AtelierLu a, MetiersLus m) => m.Biens.Find(b => b.Bien == Du(a, m).Produit)?.Nom;
        // Pourquoi un atelier n'a rien fait hier.
        static string Ferme(AtelierLu a, MetiersLus m)
        {
            string manque = Du(a, m).ArretMatiere, matiere = m.Biens.Find(b => b.Bien == manque)?.Nom ?? m.Matieres.Find(q => q.Matiere == manque)?.Nom; return "pas d'ouvrage hier, " + MotsDuLivre.Faute(a.Arret, matiere?.ToLowerInvariant(), Produit(a, m)?.ToLowerInvariant()) + ".";
        }

        // Ajoute à une infobulle ce qu'ont fait hier les ateliers d'une maison, par son lot, ou d'un bâtiment de tous, par son nom ; et ce qui a tenu l'un d'eux ou sa boutique fermés.
        public static Bulle Hier(Bulle dit, int lot, string commun, MetiersLus m)
        {
            foreach (var a in m.Ateliers) if (commun != null ? a.Commun == commun : a.Commun == null && a.Lot == lot) { if (a.Ouvert) dit.Ligne("Au travail hier", TexteDuMonde.Nombre(a.Bras) + " bras").Ligne(Produit(a, m), MotsDuLivre.Peser(a.FaitKg)); else { string non = Ferme(a, m); dit.Non(char.ToUpperInvariant(non[0]) + non.Substring(1)); } }
            if (commun == null && m.Boutiques.Exists(b => b.Lot == lot && !b.Ouverte)) dit.Non("Fermée hier : trop peu de chalands."); return dit;
        }
        static LigneDite Mener(LigneDite l, int lot) => lot < 0 ? l : MotsDuLivre.Mener(l, Lot(lot));
        static List<LieuDuLivre> Lot(int lot) => new List<LieuDuLivre> { new LieuDuLivre { Lot = lot } };

        // Ce que mange chaque habitant du bourg, et ce qui lui en manque : la même part pour tous, le monde ne sert pas une maison avant une autre. Rien, si personne n'y habite.
        public static List<LigneDite> DeLaTable(MetiersLus m)
        {
            var v = m.Vivres; if (!v.Habite) return new List<LigneDite>(); long dus = (long)Math.Ceiling(v.DetteJours - 0.05); var ligne = new LigneDite { Cle = "table", Icone = SignesDeLaVille.PAIN, Libelle = "Sa table" };
            if (v.FaimJours > 0 || dus > 0) { ligne.Mesures = new[] { "la faim" }; ligne.Faute = "Tout le bourg a faim" + (v.FaimJours > 0 ? " depuis " + TexteDuMonde.Jours(v.FaimJours) : "") + (dus > 0 ? " : il manque à chacun " + TexteDuMonde.Jours(dus) + " de grain." : "."); return new List<LigneDite> { ligne }; }
            var pain = m.Biens.Find(b => b.Bien == PeupleDeLaCite.PAIN); double part = pain?.Couverture ?? 0; ligne.Mesures = new[] { part < 0.01 ? "de la bouillie" : part >= 1 ? "du pain" : "du pain ou de la bouillie" };
            ligne.Note = "On mange à sa faim : " + TexteDuMonde.Masse(v.RationKg) + " de grain par tête et par jour. " + (part < 0.01 ? "Point de pain au four : on mange de la bouillie." : part >= 1 ? "Tous ont du pain." : "Du pain pour " + MotsDuLivre.Centieme(part) + " des habitants, de la bouillie pour les autres."); return new List<LigneDite> { ligne };
        }
    }
}
