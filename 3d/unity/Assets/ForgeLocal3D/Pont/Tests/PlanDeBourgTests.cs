using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests {
    // Un bourg de la carte : autant de maisons que le monde en sert, au sec, ramassées autour de sa place ; un lieu qui en perd garde les autres où
    // elles sont, et vu de haut il en montre moins sans jamais disparaître.
    public sealed class PlanDeBourgTests {
        private static BatisDeCarte batis;
        private static BatisDeCarte Batis => batis ??= BatisDeCarte.Lire(BatisDeCarte.Octets());
        private static readonly int[] FACONS = { PlanDeBourg.TEMPERE, PlanDeBourg.MIDI, PlanDeBourg.NORD, PlanDeBourg.ARIDE };

        private static double Plat(double x, double z, out double pente) { pente = 0; return 200; }
        private static double AuSec(double x, double z) => 100;
        // Une rivière de 400 m de large, à trois kilomètres à l'est.
        private static double UneRiviere(double x, double z) => Math.Abs(x - 3) - .2;
        private static PlanDeBourg Dresser(int maisons, string sorte, int facon, long cle, PlanDeBourg.Eau eau = null) {
            LieuDuPaysage lieu = PaysageDeTest.De(new PaysageDeTest.Lieu(1, 0, 0, sorte: sorte, maisons: maisons)).De(1).Lieux[0];
            return PlanDeBourg.Dresser(lieu, PaysageLu.CATHOLIQUE, facon, 1, cle, 0, 0, eau ?? AuSec, Plat, Batis);
        }
        private static List<(int modele, PlanDeBourg.Piece piece)> Maisons(PlanDeBourg b) => b.Pieces.Where(p => Batis.Modeles[p.modele].Sorte == PieceDeBourg.Maison).ToList();

        [Test] public void Un_lieu_a_les_maisons_que_le_monde_sert_et_dix_mille_habitants_en_couvrent_plus_que_cinq_cents() {
            foreach (int facon in FACONS) for (long cle = 1; cle < 9; cle++) {
                PlanDeBourg petit = Dresser(11, PaysageLu.VILLAGE, facon, cle), grand = Dresser(60, PaysageLu.VILLAGE, facon, cle); string ou = "façon " + facon + ", lieu " + cle;
                Assert.AreEqual(11, petit.Maisons, ou); Assert.AreEqual(60, grand.Maisons, ou); Assert.AreEqual(60, Maisons(grand).Count, ou);
                Assert.Greater(grand.Coeur, 1.4f * petit.Coeur, "un gros lieu ne couvre pas plus de terre, " + ou);
            }
        }

        [Test] public void Un_lieu_qui_perd_des_maisons_garde_les_autres_ou_elles_sont() {
            foreach (string sorte in new[] { PaysageLu.VILLAGE, PaysageLu.BOURG }) foreach (int facon in FACONS) for (long cle = 1; cle < 9; cle++) {
                var avant = new HashSet<(int, int, int)>(Maisons(Dresser(60, sorte, facon, cle)).Select(m => (m.modele, (int)Math.Round(1000 * m.piece.X), (int)Math.Round(1000 * m.piece.Z))));
                var apres = Maisons(Dresser(35, sorte, facon, cle)); Assert.AreEqual(35, apres.Count);
                int bougees = apres.Count(m => !avant.Contains((m.modele, (int)Math.Round(1000 * m.piece.X), (int)Math.Round(1000 * m.piece.Z)))); Assert.AreEqual(0, bougees, sorte + ", façon " + facon + ", lieu " + cle + " : des maisons ont changé de place");
            }
        }

        [Test] public void Un_bourg_au_bord_de_l_eau_n_y_met_pas_ses_maisons() {
            int vues = 0; foreach (int facon in FACONS) for (long cle = 1; cle < 9; cle++) {
                PlanDeBourg b = Dresser(60, PaysageLu.BOURG, facon, cle, UneRiviere);
                foreach (var (_, m) in Maisons(b)) { Assert.Greater(UneRiviere(b.X + m.X, b.Z + m.Z), .1, "une maison dans la rivière, façon " + facon + ", lieu " + cle); vues++; }
            }
            Assert.Greater(vues, 32 * 40, "échantillon vide : presque aucune maison");
        }

        [Test] public void Vu_de_haut_un_bourg_montre_moins_de_maisons_et_jamais_aucune() {
            foreach (int facon in FACONS) for (long cle = 1; cle < 9; cle++) {
                PlanDeBourg b = Dresser(60, PaysageLu.BOURG, facon, cle); int Montrees(float gros) => Maisons(b).Count(m => m.piece.Garde >= gros); string ou = "façon " + facon + ", lieu " + cle;
                Assert.AreEqual(60, Montrees(1f), ou); Assert.Less(Montrees(1.75f), 50, "les maisons grossies se couvrent, " + ou); Assert.GreaterOrEqual(Montrees(1.75f), Montrees(2.5f), ou); Assert.Greater(Montrees(3f), 4, "le bourg a disparu, " + ou);
                Assert.IsTrue(b.Pieces.Any(p => Batis.Modeles[p.modele].Sorte == PieceDeBourg.Eglise && p.piece.Garde == PlanDeBourg.TOUJOURS), "son église ne se voit pas de partout, " + ou);
            }
        }
    }
}
