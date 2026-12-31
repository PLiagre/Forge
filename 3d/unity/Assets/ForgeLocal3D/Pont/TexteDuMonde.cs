using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEngine;

namespace Forge.Pont
{
    // Les mots du monde : la date servie, les jours, les masses et les grands nombres s'écrivent partout pareil,
    // comme un clerc tient son registre. Les deux juges refusent un texte qui montre un identifiant ou un nombre sans unité.
    public static class TexteDuMonde
    {
        // Posé à la main : la culture `fr-FR` du système sépare les milliers par U+202F ou U+00A0 selon le runtime.
        private static readonly NumberFormatInfo Fr = NumberFormatInfo.ReadOnly(new NumberFormatInfo {
            NumberDecimalSeparator = ",", NumberGroupSeparator = " ", NumberGroupSizes = new[] { 3 }, NegativeSign = MOINS });
        private const string MOINS = "−"; // le signe, de la largeur d'un « + » : un trait d'union se perd dans une colonne de nombres
        private const string Absent = "déclaré absent par le monde";
        private static readonly Regex MotInterdit = new Regex(@"(?<!\w)(?:cellule|rang|ticks?)(?!\w)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        private static readonly Regex IdentifiantDeLieu = new Regex(@"(?<![\p{L}\p{Nd}])[0-9]+-[0-9]+(?![\p{L}\p{Nd}])");
        // Un nombre : ses groupes de trois chiffres d'abord, pour qu'un « 5 631 » ne se coupe jamais en « 5 ».
        private static readonly Regex NombreEcrit = new Regex(@"(?<![\p{L}\p{Nd}])(?:[0-9]{1,3}(?:[   ][0-9]{3})+(?![0-9])|[0-9]+)(?:,[0-9]+)?");
        private static readonly Regex Unite = new Regex(@"\G[  ]?(?:kg|t|%|jours?|mois|ans?|hab\./km²|habitants?|foyers?|personnes?|bras|lieux?|terres?|maisons?|chantiers?|km|m|points?|hommes?|paysans?|florins?|coins?|incendies?|ruines?|fièvres?|malades?|morts?|puits|fois)(?!\p{L})",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        // Les mois du calendrier du monde : 365 jours, sans année bissextile (`CALENDAR_DAYS_PER_YEAR`, `jeu/sim/constants.py`).
        private static readonly (string Nom, int Jours)[] Mois = { ("janvier", 31), ("février", 28), ("mars", 31), ("avril", 30), ("mai", 31), ("juin", 30),
            ("juillet", 31), ("août", 31), ("septembre", 30), ("octobre", 31), ("novembre", 30), ("décembre", 31) };
        private const int JOURS_PAR_AN = 365;
        // Une date telle que `Date` l'écrit (« 1er mars 1400 »), ou telle que le service la dit dans une phrase (« jour 60 de 1400 »).
        private static readonly Regex DateEcrite = new Regex(@"(?<![\p{L}\p{Nd}])(?:jour[ \u00A0]([0-9]+)[ \u00A0]de[ \u00A0]([0-9]+)|([0-9]+)(?:er)?[ \u00A0](?:" + string.Join("|", Mois.Select(m => m.Nom)) + @")[ \u00A0]([0-9]+))", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

        public static string Nombre(long n) => n.ToString("#,0", Fr);

        // La date que le service sert (`ServiceLocal.Date`), jamais calculée ici depuis un tick. L'année s'écrit sans séparateur.
        public static string Date(DateDuMonde d)
        {
            if (d.JourDeLAnnee < 1 || d.JourDeLAnnee > JOURS_PAR_AN) throw new ArgumentOutOfRangeException(nameof(d), "jour de l'année hors de 1…" + JOURS_PAR_AN + " : " + d.JourDeLAnnee);
            if (d.Annee < 1) throw new ArgumentOutOfRangeException(nameof(d), "année avant 1 : " + d.Annee);
            long jour = d.JourDeLAnnee; int mois = 0;
            while (jour > Mois[mois].Jours) jour -= Mois[mois++].Jours;
            return jour.ToString(CultureInfo.InvariantCulture) + (jour == 1 ? "er " : " ") + Mois[mois].Nom + " " + d.Annee.ToString(CultureInfo.InvariantCulture);
        }

        public static string Jours(long n) => n < 0 ? throw new ArgumentOutOfRangeException(nameof(n), "durée négative : " + n) : Nombre(n) + (n > 1 ? " jours" : " jour");

        // Une fraction en pourcentage, au centième au plus : 0,1 → « +10 % », −0,02 → « −2 % », 0,0196 → « +1,96 % ». Zéro n'a pas de signe.
        public static string Pourcentage(double fraction)
        {
            if (double.IsNaN(fraction) || double.IsInfinity(fraction)) throw new ArgumentException("fraction non finie : " + fraction, nameof(fraction));
            double p = Math.Round(fraction * 100, 2, MidpointRounding.AwayFromZero);
            return p == 0 ? "0 %" : (p > 0 ? "+" : MOINS) + Math.Abs(p).ToString("0.##", Fr) + " %";
        }

        // Sous 1 000 kg (au centième), les kilos ; au-delà, des tonnes à trois chiffres utiles comptés après arrondi.
        public static string Masse(double kg)
        {
            if (double.IsNaN(kg) || double.IsInfinity(kg)) throw new ArgumentException("masse non finie : " + kg, nameof(kg));
            double v = Math.Abs(kg), kilos = Math.Round(v, 2, MidpointRounding.AwayFromZero), t = v / 1000;
            string ecrit;
            if (kilos < 1000) ecrit = kilos.ToString("0.##", Fr) + " kg";
            else if (Math.Round(t, 2, MidpointRounding.AwayFromZero) < 10) ecrit = Math.Round(t, 2, MidpointRounding.AwayFromZero).ToString("0.00", Fr) + " t";
            else if (Math.Round(t, 1, MidpointRounding.AwayFromZero) < 100) ecrit = Math.Round(t, 1, MidpointRounding.AwayFromZero).ToString("0.0", Fr) + " t";
            else ecrit = Math.Round(t, 0, MidpointRounding.AwayFromZero).ToString("#,0", Fr) + " t";
            return kg < 0 && ecrit != "0 kg" ? MOINS + ecrit : ecrit; // un reste négatif arrondi à zéro ne s'écrit pas « −0 kg »
        }

        // Les points des jauges et des réserves (`data/jauges.toml`) : au dixième, « 1,5 point », « 31,5 points ». Un point sous deux, des points au-delà.
        public static string Points(double v)
        {
            if (double.IsNaN(v) || double.IsInfinity(v)) throw new ArgumentException("points non finis : " + v, nameof(v));
            double arrondi = Math.Round(v, 1, MidpointRounding.AwayFromZero);
            if (arrondi == 0) arrondi = 0; // un reste négatif arrondi à zéro ne s'écrit pas « −0 point »
            return arrondi.ToString("0.#", Fr) + (Math.Abs(arrondi) < 2 ? " point" : " points");
        }

        // Le premier mot interdit, au plus petit indice, tel qu'écrit ; `null` si le texte est propre.
        public static string Interdit(string texte, params string[] identifiants)
        {
            if (texte == null) throw new ArgumentNullException(nameof(texte));
            if (identifiants == null) throw new ArgumentNullException(nameof(identifiants));
            if (identifiants.Any(string.IsNullOrWhiteSpace)) throw new ArgumentException("identifiant nul ou blanc", nameof(identifiants));
            IEnumerable<Match> trouves = new[] { MotInterdit.Match(texte), IdentifiantDeLieu.Match(texte) }
                .Concat(identifiants.Select(id => Regex.Match(texte, @"(?<!\w)" + Regex.Escape(id) + @"(?!\w)", RegexOptions.CultureInvariant)));
            return trouves.Where(m => m.Success).OrderBy(m => m.Index).FirstOrDefault()?.Value;
        }

        // Le premier nombre, tel qu'écrit, qui n'a ni unité ni place dans une date ; `null` s'il n'y en a pas.
        public static string SansUnite(string texte)
        {
            if (texte == null) throw new ArgumentNullException(nameof(texte));
            var places = new HashSet<(int, int)>(DateEcrite.Matches(texte).Cast<Match>()
                .SelectMany(m => Enumerable.Range(1, 4).Where(g => m.Groups[g].Success).Select(g => (m.Groups[g].Index, m.Groups[g].Length))));
            return NombreEcrit.Matches(texte).Cast<Match>()
                .FirstOrDefault(n => !places.Contains((n.Index, n.Length)) && !Unite.Match(texte, n.Index + n.Length).Success)?.Value;
        }

        // Une ligne dite au joueur : telle quelle si elle ne montre ni identifiant ni nombre nu. Sinon, un refus garde son
        // début (« Le monde refuse la parcelle. ») pour ne jamais rester muet, et toute autre ligne se tait (`null`).
        private static readonly Regex MotDeRefus = new Regex(@"refus", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        public static string Refus(string ligne)
        {
            if (ligne == null) throw new ArgumentNullException(nameof(ligne));
            if (Interdit(ligne) == null && SansUnite(ligne) == null) return ligne;
            int fin = ligne.IndexOf(" : ", StringComparison.Ordinal);
            if (fin <= 0) return null;
            string tete = ligne.Substring(0, fin);
            return MotDeRefus.IsMatch(tete) && Interdit(tete) == null && SansUnite(tete) == null ? tete + "." : null;
        }

        // Une raison d'absence qui montre un identifiant ou un nombre nu se tait devant le joueur ; le journal la garde.
        public static string Absence(string raison, params string[] identifiants)
        {
            if (raison == null) throw new ArgumentNullException(nameof(raison));
            if (string.IsNullOrWhiteSpace(raison)) throw new ArgumentException("raison d'absence blanche", nameof(raison));
            if (Interdit(raison, identifiants) == null && SansUnite(raison) == null) return raison;
            Debug.Log("TexteDuMonde : absence déclarée par le monde : " + raison);
            return Absent;
        }
    }
}
