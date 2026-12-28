using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Forge.Interface;
using Forge.Pont;

namespace Forge.Montagne
{
    // Les mots du plan : ce que le monde juge des places de la ville, dit au joueur sur le plan, dans un devis et dans ses pages. Ce qu'un plan
    // promet est une moyenne : elle se dit arrondie.
    public static class MotsDuPlan
    {
        // Ce qu'une vue mesure d'une maison ; nul d'une vue que l'écran ne connaît pas.
        public static string Mesurer(string vue, double mesure, long ans)
        {
            switch (vue)
            {
                case ClientQuartiers.EAU: return "souillée à " + Part(mesure);
                case ClientQuartiers.FOULE: return Compter(mesure, "personne", "personnes") + " pour cent mètres carrés de plancher";
                case ClientQuartiers.FIEVRE: return mesure * 10 < ans / 10.0 ? "la fièvre n'y vient presque jamais" : "chacun y tombe malade une fois tous les " + TexteDuMonde.Nombre((long)Math.Max(1, Math.Round(ans / mesure))) + " ans";
                case ClientQuartiers.FEU: return Part(mesure) + " de risque en " + TexteDuMonde.Nombre(ans) + " ans";
                case ClientQuartiers.CHEMINS: return Part(mesure) + " de la journée en chemin";
                default: return null;
            }
        }

        // ---------- Une place où l'on bâtirait ----------

        // Ses mots une fois le chantier fini : la classe de chacun, ce qu'il juge, le mot. D'un puits qu'on creuse, celui de son eau.
        public static List<(int classe, string quoi, string mot)> DeLEndroit(EndroitLu e) => e.Vues.Count > 0 ? e.Vues.ConvertAll(v => (v.Classe, v.Nom, v.Mot)) : e.Points.Where(Neuf).Select(p => (p.Classe, "Son eau", p.Mot)).ToList();
        static bool Neuf(PointDEau p) => p.SouillureAvant < 0;

        // Où l'on y boirait, ce qui y devient pire ou meilleur, ce qui arrive aux puits d'alentour, et ce que toute la ville y gagne ou y perd. `comparer` : dire ce qui y change ; faux quand la page montre les deux mots côte à côte.
        public static string DireLEndroit(EndroitLu e, bool comparer = true)
        {
            var s = new List<string>(); foreach (var p in e.Points.Where(Neuf)) s.Add(Compter(p.Habitants, "habitant y boirait.", "habitants y boiraient."));
            if (e.Eau != null) s.Add("On boit au plus près : " + e.Eau.Nom + ", à " + TexteDuMonde.Nombre((long)Math.Round(e.Eau.M)) + " m.");
            void Lister(string tete, IEnumerable<string> quoi, string entre = ", ") { string dits = string.Join(entre, quoi); if (dits != "") s.Add(tete + " : " + dits + "."); }
            if (comparer) { Lister("Pire qu'aujourd'hui", e.Vues.Where(v => v.ClasseAvant >= 0 && v.Classe > v.ClasseAvant).Select(v => EnMinuscule(v.Nom))); Lister("Mieux qu'aujourd'hui", e.Vues.Where(v => v.Classe < v.ClasseAvant).Select(v => EnMinuscule(v.Nom))); }
            string Changer(PointDEau p) => p.Nom + ", de " + Part(p.SouillureAvant) + " à " + Part(p.Souillure);
            Lister("Eau plus sale", e.Points.Where(p => !Neuf(p) && p.Souillure > p.SouillureAvant).Select(Changer), " ; "); Lister("Eau plus claire", e.Points.Where(p => p.Souillure < p.SouillureAvant).Select(Changer), " ; ");
            var ecarts = new[] { Ecart(e.Avant.Maisons, e.Apres.Maisons, "maison brûlée", "maisons brûlées"), Ecart(e.Avant.Morts, e.Apres.Morts, "mort", "morts") }.Where(d => d != null).ToList();
            s.Add("En " + TexteDuMonde.Nombre(e.Ans) + " ans, toute la ville : " + (ecarts.Count > 0 ? string.Join(", ", ecarts) : "rien de changé") + "."); return string.Join("\n", s);
        }
        static string Ecart(double avant, double apres, string un, string plusieurs) { long d = (long)Math.Round(apres - avant); return d == 0 ? null : MotsDuLivre.Compter(Math.Abs(d), un, plusieurs) + (d > 0 ? " de plus" : " de moins"); }
        public static string EnMinuscule(string nom) => char.ToLowerInvariant(nom[0]) + nom.Substring(1);

        public static string Compter(double n, string un, string plusieurs) => MotsDuLivre.Compter((long)Math.Round(n), un, plusieurs);
        // Une part de cent : au dixième tant qu'elle est petite.
        public static string Part(double part) => (part * 100).ToString(part < 0.0995 ? "0.#" : "0", System.Globalization.CultureInfo.GetCultureInfo("fr-FR")) + "\u00A0%";
    }
}
