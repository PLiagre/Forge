using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using NUnit.Framework;

namespace Forge.Montagne.Tests
{
    // Ce qu'une page de la ville dit au joueur, relu d'un trait : chaque ligne et ses mesures, puis, une par ligne, tout ce que son infobulle y ajoute.
    static class LignesLues
    {
        public static string Lire(params LigneDite[] page) => Lire((IEnumerable<LigneDite>)page);
        public static string Lire(IEnumerable<LigneDite> page) => Propre("\n" + string.Concat(page.SelectMany(l => new[] { l.Libelle + (l.Mesures.Any(m => m != null) ? " : " + string.Join(", ", l.Mesures.Where(m => m != null)) : ""), l.Note?.Trim('\n'), l.Faute, l.Phrase }.Where(t => !string.IsNullOrEmpty(t)).Select(t => t + "\n"))));
        // Rien n'y trahit le monde, chaque nombre a son unité, et la phrase est bien faite.
        public static string Propre(string dit)
        {
            Assert.IsNull(TexteDuMonde.Interdit(dit), dit); Assert.IsNull(TexteDuMonde.SansUnite(dit.Replace("Les murs de 1400", "")), dit);
            foreach (string faute in new[] { "  ", "..", " .", " ,", "_", "\n\n", " de a", " de o", " de é", " de h", ": \n" }) StringAssert.DoesNotContain(faute, dit); return dit;
        }
        public static LigneDite Trouver(this IEnumerable<LigneDite> page, string cle) => page.Single(l => l.Cle == cle);
    }
}
