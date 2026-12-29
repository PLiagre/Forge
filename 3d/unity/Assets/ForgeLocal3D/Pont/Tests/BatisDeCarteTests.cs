using System;
using System.IO;
using System.Linq;
using NUnit.Framework;
using Rang = Forge.Pont.BatisDeCarte.Rang;

namespace Forge.Pont.Tests {
    // Le fichier des bâtiments (`FabriqueDesBatis`) porte tout ce qu'un bourg demande (`PlanDeBourg`), à chaque façon de bâtir, et rien d'autre ; chacun y
    // est deux fois, de près et de loin.
    public sealed class BatisDeCarteTests {
        // De loin, une maison ne garde au plus que cette part de ses triangles : c'est elle que la carte dessine par milliers.
        private const double PART_DE_LOIN = .25;
        // Une maison, une église, un château : entre ces deux tailles, en mètres.
        private const float AU_MOINS_M = 1f, AU_PLUS_M = 60f;
        private static BatisDeCarte batis;
        private static BatisDeCarte Batis => batis ??= BatisDeCarte.Lire(BatisDeCarte.Octets());
        private static readonly int[] FACONS = { PlanDeBourg.TEMPERE, PlanDeBourg.MIDI, PlanDeBourg.NORD, PlanDeBourg.ARIDE };
        private static PieceDeBourg[] Sortes => (PieceDeBourg[])Enum.GetValues(typeof(PieceDeBourg));
        private static Rang[] Rangs => (Rang[])Enum.GetValues(typeof(Rang));

        [Test] public void Chaque_facon_de_batir_a_ses_maisons_et_trouve_tout_le_reste() {
            foreach (int facon in FACONS) foreach (Rang rang in Rangs) {
                string ou = "façon " + facon + ", " + rang; var maisons = Batis.De(PieceDeBourg.Maison, facon, rang);
                Assert.GreaterOrEqual(maisons.Count, 3, "des maisons toutes pareilles, " + ou); Assert.IsTrue(maisons.All(k => Batis.Modeles[k].Facon == facon), "les maisons d'un autre ciel, " + ou);
                foreach (PieceDeBourg sorte in Sortes) { var la = Batis.De(sorte, facon, rang); Assert.IsNotEmpty(la, "aucun modèle pour " + sorte + ", " + ou); Assert.IsTrue(la.All(k => Batis.Modeles[k].Sorte == sorte), sorte + " rend autre chose, " + ou); }
            }
            // Les murs d'un pays aux toits plats ne sont pas ceux de Chambéry.
            foreach (PieceDeBourg sorte in new[] { PieceDeBourg.Mur, PieceDeBourg.Tour, PieceDeBourg.Porte }) Assert.IsEmpty(Batis.De(sorte, PlanDeBourg.ARIDE, Rang.Ville).Intersect(Batis.De(sorte, PlanDeBourg.TEMPERE, Rang.Ville)), sorte + " : le même partout");
        }

        [Test] public void Chaque_batiment_a_ses_deux_maillages_et_une_maison_s_allege_de_loin() {
            Assert.Greater(Batis.Modeles.Count, 60, "échantillon vide");
            for (int k = 0; k < Batis.Modeles.Count; k++) {
                BatisDeCarte.Modele m = Batis.Modeles[k]; int pres = Batis.Triangles(k, 0), loin = Batis.Triangles(k, 1);
                foreach (float cote in new[] { m.Largeur, m.Profondeur, m.Hauteur }) Assert.IsTrue(cote >= AU_MOINS_M && cote <= AU_PLUS_M, m.Nom + " : " + m.Largeur + " × " + m.Profondeur + " × " + m.Hauteur + " m");
                Assert.IsTrue(pres > 0 && loin > 0 && loin <= pres, m.Nom + " : " + pres + " triangles de près, " + loin + " de loin"); if (m.Sorte == PieceDeBourg.Maison) Assert.LessOrEqual(loin, PART_DE_LOIN * pres, m.Nom + " : " + pres + " triangles de près, " + loin + " de loin");
            }
        }

        [Test] public void Tout_ce_que_le_fichier_porte_se_dessine_quelque_part() {
            var servis = Sortes.SelectMany(s => FACONS.SelectMany(f => Rangs.SelectMany(r => Batis.De(s, f, r)))).ToHashSet();
            CollectionAssert.IsEmpty(Enumerable.Range(0, Batis.Modeles.Count).Where(k => !servis.Contains(k)).Select(k => Batis.Modeles[k].Nom), "des bâtiments qu'aucun bourg ne demande");
            Assert.AreEqual(Batis.Modeles.Count, Batis.Modeles.Select(m => m.Nom).Distinct().Count(), "deux bâtiments portent le même nom");
        }

        [Test] public void Un_fichier_abime_est_refuse() {
            byte[] octets = BatisDeCarte.Octets(), autre = (byte[])octets.Clone(); autre[0]++; Assert.Throws<InvalidDataException>(() => BatisDeCarte.Lire(autre), "un fichier d'une autre sorte");
            Assert.Throws<InvalidDataException>(() => BatisDeCarte.Lire(octets.Take(octets.Length / 2).ToArray()), "un fichier coupé en deux");
        }
    }
}
