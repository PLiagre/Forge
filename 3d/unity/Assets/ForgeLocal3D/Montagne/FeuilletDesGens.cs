using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne
{
    // Le feuillet des habitants : le passant, ou la maison, que le joueur a montré du doigt. Leur métier, leur logis, leur atelier et leur
    // table sont ceux que sert le monde ; ce que chacun fait à cette heure est ce que la rue en montre. Personne n'y a de nom : le monde
    // n'en donne pas. Un sceau suit celui qu'on a choisi.
    public sealed class FeuilletDesGens : MonoBehaviour
    {
        public const string TITRE = "Les habitants";
        const float LARGEUR = 560, MARGE = 24, HAUT = 88, SITUATION = 58, ECART = 16, SCEAU = 26, RYTHME = 0.25f; // le texte se relit quatre fois par seconde
        const int DEHORS = 4; // d'une maison, ceux dont on dit ce qu'ils font, si le feuillet en a la place

        public long? Passant { get; private set; } // la clé de celui qu'on suit
        public int? Maison { get; private set; }   // ou le lot de la maison
        public bool Ouvert => Passant != null || Maison != null;
        public string Texte => tete.text + "\n" + texte.text;

        CiteDeMontagne cite; VilleDeMontagne ville; RectTransform feuillet, dessus, dessous, toile; Text tete, texte; Image sceau; float prochaine;

        // `dessus` : le feuillet sous lequel celui-ci se range ; `dessous` : la barre qu'il ne couvre pas.
        public void Preparer(CiteDeMontagne cite, VilleDeMontagne ville, Canvas toile, RectTransform dessus, RectTransform dessous)
        {
            this.cite = cite; this.ville = ville; this.dessus = dessus; this.dessous = dessous; this.toile = (RectTransform)toile.transform; feuillet = SocleInterface.Panneau(toile.transform, TITRE, MARGE, 0, LARGEUR, 200);
            tete = SocleInterface.Texte(feuillet, "", MARGE, HAUT, LARGEUR - 2 * MARGE); tete.name = "Qui on a choisi"; texte = SocleInterface.Texte(feuillet, "", MARGE, HAUT + SITUATION, LARGEUR - 2 * MARGE); texte.name = "Texte des habitants";
            SocleInterface.Croix(feuillet, Fermer, "Ferme ce feuillet."); foreach (var t in feuillet.GetComponentsInChildren<Text>(true)) t.supportRichText = false;
            sceau = SocleInterface.Sceau(toile.transform, 0, 0); sceau.name = "Celui qu'on suit"; var r = sceau.rectTransform; r.anchorMin = r.anchorMax = new Vector2(0.5f, 0.5f); r.pivot = new Vector2(0.5f, 0); r.sizeDelta = new Vector2(SCEAU, SCEAU); r.SetAsFirstSibling(); // sous les feuillets
            sceau.gameObject.SetActive(false); feuillet.gameObject.SetActive(false);
        }

        public void Suivre(Personne p) { Passant = p.Cle; Maison = null; prochaine = 0; }
        public void Ouvrir(int lot) { Maison = lot; Passant = null; prochaine = 0; }
        public void Fermer() { Passant = null; Maison = null; }

        // Après les rues : le sceau tombe où elles viennent de mettre celui qu'il suit.
        void LateUpdate()
        {
            if (cite == null) return; var rues = cite.Rues; bool montre = Ouvert && rues != null && rues.Peuple != null; Personne p = null; Instant i = default; string fait = null;
            if (montre && Passant != null && !rues.Suivre(Passant.Value, out p, out i, out fait)) { Fermer(); montre = false; } // la ville ne le connaît plus
            if (feuillet.gameObject.activeSelf != montre) feuillet.gameObject.SetActive(montre); Sceller(montre && i.dehors, i.ou, p); if (!montre) return;
            feuillet.anchoredPosition = new Vector2(MARGE, Mathf.Round(dessus.anchoredPosition.y - dessus.rect.height - ECART)); if (Time.realtimeSinceStartup < prochaine) return; prochaine = Time.realtimeSinceStartup + RYTHME;
            // D'une maison pleine, on dit autant de ceux qui sont dehors que la place le permet.
            var (ici, dit) = p != null ? DireUnPassant(p, fait, rues.Metiers, cite.Site, cite.Etat) : default; float libre = toile.rect.height + feuillet.anchoredPosition.y - dessous.anchoredPosition.y - dessous.rect.height - ECART - HAUT - SITUATION - MARGE;
            if (p == null) { var foyers = rues.Peuple.Foyers(Maison.Value); var dehors = rues.DehorsDe(Maison.Value).ToList(); for (int n = Math.Min(DEHORS, dehors.Count); n >= 0; n--) { (ici, dit) = DireUneMaison(cite.MaisonSur(Maison.Value), foyers, dehors, n, rues.Metiers, cite.Etat); if (Hauteur(dit) <= libre) break; } }
            if (tete.text == ici && texte.text == dit) return; tete.text = ici; texte.text = dit; float haut = Hauteur(dit); texte.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, haut); feuillet.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, HAUT + SITUATION + haut + MARGE);
        }

        float Hauteur(string dit) => Mathf.Ceil(texte.cachedTextGeneratorForLayout.GetPreferredHeight(dit, texte.GetGenerationSettings(new Vector2(texte.rectTransform.rect.width, 0))) / texte.pixelsPerUnit * 1.1f) + 2;

        void Sceller(bool la, Vector3 pieds, Personne p)
        {
            if (la) { var ici = ville.vue.WorldToViewportPoint(pieds + Vector3.up * (cite.Rues.Taille(p) + 0.12f)); la = ici.z > 0; sceau.rectTransform.anchoredPosition = new Vector2((ici.x - 0.5f) * toile.rect.width, (ici.y - 0.5f) * toile.rect.height); }
            if (sceau.gameObject.activeSelf != la) sceau.gameObject.SetActive(la);
        }

        // ---------- Les mots ----------

        // Qui il est et ce qu'il fait ; puis où il vit, où il travaille, ce qu'il mange.
        public static (string tete, string texte) DireUnPassant(Personne p, string fait, MetiersLus m, SiteLu s, CiteLue c)
        {
            var t = new StringBuilder(); var l = m.Logis.Find(q => q.Lot == p.lot); if (l != null) t.Append("Vit ").Append(FeuilletDesTravaux.Quartier(s.Lots[p.lot].Quartier)).Append(" : ").Append(EnMinuscules(FeuilletDesTravaux.Nommer(c, l.Niveau, l.Usage))).Append(".\n");
            if (p.chantier != null) t.Append("Payé en grain au chantier ").Append(p.chantier.ouvrage == ClientCite.FORTERESSE ? "du château" : p.chantier.ouvrage == ClientCite.ENCEINTE ? "des murs" : "d'une maison").Append(".\n");
            else if (p.ouvrage >= 0) t.Append(DireLOuvrage(p.ouvrage, m, c)); else if (p.poste == "champ" || p.poste == "route") t.Append("Travaille la terre du bourg.\n");
            return (Nommer(p, m) + "\n" + (fait ?? "Au logis"), t.Append('\n').Append(DireLaTable(m)).ToString().Trim('\n'));
        }

        // La maison et ceux qui y logent, métier par métier ; puis ce que font `combien` de ceux qu'elle a dehors, et leur table.
        public static (string tete, string texte) DireUneMaison(LotDuSite l, IReadOnlyList<(string metier, int ouvrage, int foyers)> foyers, IReadOnlyList<(Personne p, string dit)> dehors, int combien, MetiersLus m, CiteLue c)
        {
            if (l == null) return ("Une maison qui monte", "Personne n'y loge encore."); int tous = foyers.Sum(f => f.foyers); string ici = FeuilletDesTravaux.Nommer(c, l.Niveau, l.Usage) + ", " + FeuilletDesTravaux.Quartier(l.Quartier);
            if (tous == 0) return (ici, "Personne n'y loge encore."); var t = new StringBuilder();
            foreach (var (metier, ouvrage, n) in foyers) t.Append(DesMetiers(metier, m)).Append(" : ").Append(Compter(n, "foyer", "foyers")).Append('.').Append(ouvrage < 0 ? "\n" : " " + DireLOuvrage(ouvrage, m, c));
            if (combien > 0) { t.Append("\nDehors à cette heure :\n"); foreach (var (p, dit) in dehors.Take(combien)) t.Append(Nommer(p, m)).Append(" : ").Append(EnMinuscules(dit)).Append(".\n"); if (dehors.Count > combien) t.Append("Et ").Append(Compter(dehors.Count - combien, "personne de plus", "personnes de plus")).Append(".\n"); }
            return (ici + "\n" + Compter(tous, "foyer", "foyers") + ", " + Compter((long)Math.Round(tous * (double)m.Habitants / Math.Max(1, m.Foyers)), "habitant", "habitants"), t.Append('\n').Append(DireLaTable(m)).ToString().Trim('\n'));
        }

        // L'atelier ou la boutique où un foyer travaille, par son rang dans la liste du monde, les boutiques après les ateliers : ce qu'il a fait
        // hier, ou pourquoi il n'a pas ouvert.
        static string DireLOuvrage(int rang, MetiersLus m, CiteLue c)
        {
            if (rang >= m.Ateliers.Count) return m.Boutiques[rang - m.Ateliers.Count].Ouverte ? "La boutique était ouverte hier.\n" : "La boutique n'a pas ouvert hier : trop peu de chalands.\n";
            var a = m.Ateliers[rang]; var du = m.Metiers.Find(q => q.Metier == a.Metier); string ou = a.Commun ?? c.Usages[a.Usage], bien = m.Biens.Find(b => b.Bien == du.Produit)?.Nom.ToLowerInvariant();
            if (a.Ouvert) return ou + " : " + TexteDuMonde.Nombre(a.Bras) + " bras au travail hier, " + TexteDuMonde.Masse(Math.Round(a.FaitKg, a.FaitKg < 10 ? 1 : 0)) + " " + De(bien) + ".\n"; // un tisserand fait moins d'un kilo de drap par jour
            return ou + " : pas d'ouvrage hier, " + Faute(a.Arret, du.ArretMatiere, bien, m) + ".\n";
        }
        static string Faute(string arret, string matiere, string bien, MetiersLus m)
        {
            switch (arret)
            {
                case "halle_pleine": return "la halle a déjà assez " + De(bien);
                case "sans_matiere": { string nom = m.Biens.Find(b => b.Bien == matiere)?.Nom ?? m.Matieres.Find(q => q.Matiere == matiere)?.Nom; return nom == null ? "faute de matière" : "faute " + De(nom.ToLowerInvariant()); }
                case "sans_bras": return "faute de bras";
                case "hors_les_murs": return "la place est assiégée";
                default: return "l'atelier est resté fermé";
            }
        }

        // Ce que mange chaque habitant du bourg, et ce qui lui en manque : la même part pour tous, le monde ne sert pas une maison avant une autre.
        public static string DireLaTable(MetiersLus m)
        {
            var v = m.Vivres; if (!v.Habite) return ""; long dus = (long)Math.Ceiling(v.DetteJours - 0.05);
            if (v.FaimJours > 0 || dus > 0) return "Tout le bourg a faim" + (v.FaimJours > 0 ? " depuis " + TexteDuMonde.Jours(v.FaimJours) : "") + (dus > 0 ? " : il manque à chacun " + TexteDuMonde.Jours(dus) + " de grain." : ".");
            var pain = m.Biens.Find(b => b.Bien == PeupleDeLaCite.PAIN); string part = pain == null || pain.Couverture < 0.005 ? "Point de pain au four : on mange de la bouillie." : pain.Couverture > 0.995 ? "Tous ont du pain." : "Du pain pour " + Math.Round(pain.Couverture * 100).ToString("0") + "\u00A0% des habitants, de la bouillie pour les autres.";
            return "On mange à sa faim : " + TexteDuMonde.Masse(v.RationKg) + " de grain par tête et par jour. " + part;
        }

        // Un passant, par son métier et sa place au foyer.
        static string Nommer(Personne p, MetiersLus m)
        {
            string un = DesMetiers(p.metier, m).ToLowerInvariant(), metier = un.TrimEnd('s'); if (p.poste == "aumône") return p.role == "ancienne" ? "Mendiante" : "Mendiant";
            switch (p.role)
            {
                case "homme": return char.ToUpperInvariant(metier[0]) + metier.Substring(1);
                case "femme": return "Femme " + De(metier); case "grand fils": return "Fils " + De(metier); case "grande fille": return "Fille " + De(metier); case "enfant": return "Enfant " + De(metier);
                default: return (p.role == "ancienne" ? "Vieille femme" : "Vieil homme") + " d'un foyer " + De(un);
            }
        }
        static string DesMetiers(string metier, MetiersLus m) => m.Metiers.Find(q => q.Metier == metier)?.Nom ?? "Paysans";
        static string De(string mot) => string.IsNullOrEmpty(mot) ? "" : ("aeiouyéèêh".IndexOf(mot[0]) >= 0 ? "d'" : "de ") + mot;
        static string EnMinuscules(string dit) => string.IsNullOrEmpty(dit) ? "" : char.ToLowerInvariant(dit[0]) + dit.Substring(1);
        static string Compter(long n, string un, string plusieurs) => TexteDuMonde.Nombre(n) + " " + (n > 1 ? plusieurs : un);
    }
}
