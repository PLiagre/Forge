using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests {
    // Un bourg de la carte : autant de maisons que le monde en sert, au sec, ramassées autour de sa place ; un lieu qui en perd garde les autres où
    // elles sont, et vu de haut il en montre moins sans jamais disparaître. Son ciel fait ses maisons, son culte son église ou sa mosquée ; son
    // château, un siège, un chantier et un incendie se voient sur place.
    public sealed class PlanDeBourgTests {
        private static BatisDeCarte batis;
        private static BatisDeCarte Batis => batis ??= BatisDeCarte.Lire(BatisDeCarte.Octets());
        private static readonly int[] FACONS = { PlanDeBourg.TEMPERE, PlanDeBourg.MIDI, PlanDeBourg.NORD, PlanDeBourg.ARIDE };

        private static double Plat(double x, double z, out double pente) { pente = 0; return 200; }
        private static double AuSec(double x, double z) => 100;
        // Une rivière de 400 m de large, à trois kilomètres à l'est.
        private static double UneRiviere(double x, double z) => Math.Abs(x - 3) - .2;
        private static PlanDeBourg Dresser(int maisons, string sorte, int facon, long cle, PlanDeBourg.Eau eau = null, bool chateau = false, string culte = PaysageLu.CATHOLIQUE, params string[] etats) {
            LieuDuPaysage lieu = PaysageDeTest.De(new PaysageDeTest.Lieu(1, 0, 0, null, sorte, chateau, maisons, etats)).De(1).Lieux[0];
            return PlanDeBourg.Dresser(lieu, culte, facon, 1, cle, 0, 0, eau ?? AuSec, Plat, Batis);
        }
        private static PieceDeBourg Sorte(int modele) => Batis.Modeles[modele].Sorte;
        private static List<(int modele, PlanDeBourg.Piece piece)> Pieces(PlanDeBourg b, params PieceDeBourg[] sortes) => b.Pieces.Where(p => sortes.Contains(Sorte(p.modele))).ToList();
        private static List<(int modele, PlanDeBourg.Piece piece)> Maisons(PlanDeBourg b) => Pieces(b, PieceDeBourg.Maison);
        private static double Loin(PlanDeBourg.Piece p, (float est, float nord, float rayon) cercle) => Math.Sqrt((p.X - cercle.est) * (p.X - cercle.est) + (p.Z - cercle.nord) * (p.Z - cercle.nord));
        // Les maisons que le monde donne à tant d'habitants : la table de `jeu/data/paysage.toml`, droite d'un point au suivant, la maison entamée comptée.
        private static int MaisonsDe(int habitants) {
            Match table = Regex.Match(File.ReadAllText(Application.dataPath + "/../../../jeu/data/paysage.toml"), @"^points = \[(.+)\]", RegexOptions.Multiline); Assert.IsTrue(table.Success, "la table des maisons n'est plus où ce test la lit");
            var points = Regex.Matches(table.Groups[1].Value, @"\[(\d+), (\d+)\]").Cast<Match>().Select(m => (gens: int.Parse(m.Groups[1].Value), maisons: int.Parse(m.Groups[2].Value))).ToArray();
            for (int k = 1; k < points.Length; k++) if (habitants <= points[k].gens) return points[k - 1].maisons + (int)Math.Ceiling((points[k].maisons - points[k - 1].maisons) * (double)(habitants - points[k - 1].gens) / (points[k].gens - points[k - 1].gens));
            return points.Last().maisons;
        }

        // Le même lieu, de cinq cents habitants puis de dix mille : plus de maisons, et plus de terre couverte.
        [Test] public void Cinq_cents_habitants_et_dix_mille_ne_se_dessinent_pas_pareil() {
            int peu = MaisonsDe(500), beaucoup = MaisonsDe(10000);
            foreach (string sorte in PaysageLu.SORTES) foreach (int facon in FACONS) for (long cle = 1; cle < 9; cle++) {
                PlanDeBourg petit = Dresser(peu, sorte, facon, cle), grand = Dresser(beaucoup, sorte, facon, cle); string ou = sorte + ", façon " + facon + ", lieu " + cle;
                Assert.AreEqual((peu, beaucoup), (petit.Maisons, grand.Maisons), "un lieu n'a pas les maisons que le monde lui sert, " + ou); Assert.AreEqual((peu, beaucoup), (Maisons(petit).Count, Maisons(grand).Count), ou);
                Assert.Greater(beaucoup, 2 * peu, "dix mille habitants n'ont guère plus de maisons que cinq cents"); Assert.Greater(grand.Coeur, 1.1f * petit.Coeur, "dix mille habitants ne couvrent pas plus de terre que cinq cents, " + ou);
            }
        }

        // Tous les bourgs d'un fil se passent le même établi : un village bâti après une ville assiégée est celui qu'il serait bâti seul.
        [Test] public void Un_bourg_ne_doit_rien_a_celui_d_avant() {
            string Dit(PlanDeBourg b) => string.Join(" ", b.Pieces.Select(p => (p.modele, p.piece.X, p.piece.Z, p.piece.Angle, p.piece.Graine, p.piece.Garde))) + " ; " + string.Join(" ", b.Chemins.Select(c => (c.Ax, c.Az, c.Bx, c.Bz, c.Sorte))) + " ; " + string.Join(" ", b.Jardins.Select(j => (j.X, j.Z, j.Sorte))) + " ; " + string.Join(" ", b.Plants.Select(p => (p.X, p.Z, p.Sorte))) + " ; " + string.Join(" ", b.Fumees);
            foreach (string sorte in PaysageLu.SORTES) foreach (int facon in FACONS) for (long cle = 1; cle < 4; cle++) {
                string seul = null; var fil = new System.Threading.Thread(() => seul = Dit(Dresser(20, sorte, facon, cle))); fil.Start(); fil.Join(); // un fil neuf a un établi neuf
                Dresser(90, PaysageLu.VILLE, facon, cle + 50, UneRiviere, true, PaysageLu.CATHOLIQUE, PaysageLu.SIEGE, PaysageLu.INCENDIE); Assert.AreEqual(seul, Dit(Dresser(20, sorte, facon, cle)), sorte + ", façon " + facon + ", lieu " + cle);
            }
        }

        // À l'ouverture, des milliers de bourgs se bâtissent sur tous les fils : réserver de la mémoire les ferait s'attendre l'un l'autre. Un bourg n'en réserve que pour ce qu'il garde.
        [TestCase(PaysageLu.VILLAGE, 20, 30)] [TestCase(PaysageLu.BOURG, 40, 30)] public void Batir_ne_reserve_que_ce_que_le_bourg_garde(string sorte, int maisons, int auPlus) {
            LieuDuPaysage lieu = PaysageDeTest.De(new PaysageDeTest.Lieu(1, 0, 0, null, sorte, false, maisons)).De(1).Lieux[0]; PlanDeBourg.Eau eau = AuSec; PlanDeBourg.Sol sol = Plat; BatisDeCarte b = Batis; int compte = 0;
            for (int tour = 0; tour < 2; tour++) {
                var releve = UnityEngine.Profiling.Recorder.Get("GC.Alloc"); releve.enabled = false; releve.FilterToCurrentThread(); releve.enabled = true; PlanDeBourg.Dresser(lieu, PaysageLu.CATHOLIQUE, PlanDeBourg.TEMPERE, 1, 5, 0, 0, eau, sol, b); releve.enabled = false; releve.CollectFromAllThreads(); compte = releve.sampleBlockCount;
            }
            TestContext.Out.WriteLine(sorte + " : " + compte + " réservations"); Assert.Greater(compte, 0, "rien ne se compte"); Assert.LessOrEqual(compte, auPlus, sorte);
        }

        // La pluie et la moyenne d'une année servies par `/paysage`, graine 0 : la Savoie, la Flandre, la Toscane, l'Andalousie, la Norvège, le Zab et le delta du Nil.
        [TestCase("Chambéry", 515, 10.8, PlanDeBourg.TEMPERE)] [TestCase("Bruges", 850, 10.4, PlanDeBourg.TEMPERE)] [TestCase("Florence", 798, 13.0, PlanDeBourg.MIDI)] [TestCase("Séville", 539, 17.3, PlanDeBourg.MIDI)]
        [TestCase("Oslo", 836, 4.3, PlanDeBourg.NORD)] [TestCase("Biskra", 133, 17.5, PlanDeBourg.ARIDE)] [TestCase("Le Caire", 25, 21.5, PlanDeBourg.ARIDE)]
        public void On_batit_selon_son_ciel(string ou, double pluieMm, double moyenneC, int facon) {
            Assert.AreEqual(facon, PlanDeBourg.FaconDe(pluieMm / 1000, moyenneC), ou); var ici = new HashSet<int>(); var ailleurs = new HashSet<int>();
            for (long cle = 1; cle < 9; cle++) foreach (int f in FACONS) foreach (var (modele, _) in Maisons(Dresser(40, PaysageLu.BOURG, f, cle))) (f == facon ? ici : ailleurs).Add(modele);
            Assert.Greater(ici.Count, 2, ou + " : toutes ses maisons sont pareilles"); CollectionAssert.IsEmpty(ici.Intersect(ailleurs), ou + " : ses maisons sont celles d'un autre ciel");
        }

        [Test] public void Un_bourg_a_l_eglise_ou_la_mosquee_de_son_culte() {
            var toutes = new[] { PieceDeBourg.Eglise, PieceDeBourg.Coupole, PieceDeBourg.Mosquee };
            foreach (var (culte, attendue) in new[] { (PaysageLu.CATHOLIQUE, PieceDeBourg.Eglise), (PaysageLu.ORTHODOXE, PieceDeBourg.Coupole), (PaysageLu.MUSULMANE, PieceDeBourg.Mosquee) }) foreach (string sorte in PaysageLu.SORTES) foreach (int facon in FACONS)
                CollectionAssert.AreEqual(new[] { attendue }, Pieces(Dresser(20, sorte, facon, 3, culte: culte), toutes).Select(p => Sorte(p.modele)), culte + ", " + sorte + ", façon " + facon);
            Assert.IsEmpty(Pieces(Dresser(20, PaysageLu.BOURG, PlanDeBourg.TEMPERE, 3, culte: null), toutes), "un culte que le monde ne connaît pas a son église");
        }

        // Le château se dresse à côté du bourg, sur sa butte : aucune maison dessus. Sans lui, pas de butte.
        [Test] public void Un_chateau_se_dresse_sur_sa_butte_hors_des_maisons() {
            foreach (string sorte in PaysageLu.SORTES) foreach (int facon in FACONS) for (long cle = 1; cle < 9; cle++) {
                PlanDeBourg avec = Dresser(30, sorte, facon, cle, chateau: true), sans = Dresser(30, sorte, facon, cle); string ou = sorte + ", façon " + facon + ", lieu " + cle;
                Assert.IsEmpty(Pieces(sans, PieceDeBourg.Chateau, PieceDeBourg.Casbah), ou); Assert.Zero(sans.Butte.rayon, ou);
                PlanDeBourg.Piece chateau = Pieces(avec, PieceDeBourg.Chateau, PieceDeBourg.Casbah).Single().piece; Assert.AreEqual(PlanDeBourg.TOUJOURS, chateau.Garde, "vu de haut, il disparaît, " + ou);
                Assert.Greater(avec.Butte.rayon, 0, ou); Assert.Less(Loin(chateau, avec.Butte), .01, "il n'est pas sur sa butte, " + ou); foreach (var (_, m) in Maisons(avec)) Assert.Greater(Loin(m, avec.Butte), avec.Butte.rayon, "une maison sur sa butte, " + ou);
                Assert.AreEqual(Maisons(sans).Select(m => (m.piece.X, m.piece.Z)), Maisons(avec).Select(m => (m.piece.X, m.piece.Z)), "il déplace les maisons du bourg, " + ou);
            }
        }

        // Ce qu'une image du bourg doit montrer tient dans son cercle, ses maisons à portée de son cœur, et son nom s'écrit sous tout ce qui est bâti.
        [Test] public void Son_cercle_tient_tout_le_bourg_et_son_nom_passe_dessous() {
            foreach (string sorte in PaysageLu.SORTES) foreach (int facon in FACONS) for (long cle = 1; cle < 9; cle++) foreach (string[] etats in new[] { new string[0], new[] { PaysageLu.SIEGE } }) {
                PlanDeBourg b = Dresser(40, sorte, facon, cle, chateau: cle % 2 == 0, etats: etats); string ou = sorte + ", façon " + facon + ", lieu " + cle + (etats.Length > 0 ? ", assiégé" : "");
                foreach (var (modele, p) in Pieces(b, PieceDeBourg.Tour, PieceDeBourg.Mur, PieceDeBourg.Porte, PieceDeBourg.Chateau, PieceDeBourg.Casbah, PieceDeBourg.Tente)) Assert.LessOrEqual(Loin(p, b.Motif), b.Motif.rayon, Sorte(modele) + " hors de son cercle, " + ou);
                // Les faubourgs d'une ville sont hors de ses murs, le long de ses routes.
                var maisons = Maisons(b); int dedans = maisons.Count(m => Loin(m.piece, b.Motif) <= b.Motif.rayon), auCoeur = maisons.Count(m => Loin(m.piece, (0, 0, 0)) <= b.Coeur), faubourgs = sorte == PaysageLu.VILLE ? maisons.Count / 5 : 0;
                Assert.GreaterOrEqual(dedans, maisons.Count - faubourgs, "des maisons hors de son cercle, " + ou); Assert.GreaterOrEqual(auCoeur, maisons.Count - faubourgs, "des maisons hors de son cœur, " + ou);
                foreach (var (modele, p) in b.Pieces) Assert.GreaterOrEqual(b.Sud, -p.Z, Sorte(modele) + " descend sous son nom, " + ou);
            }
        }

        // Deux bâtiments ne se dressent jamais l'un dans l'autre, assiégé ou non : aucun n'a son milieu dans l'emprise d'un autre. Les murs, leurs tours et leurs portes se tiennent.
        [Test] public void Rien_ne_se_dresse_dans_autre_chose() {
            const double DEMI_EMPRISE = .4 * BatisDeCarte.KM_PAR_METRE; int paires = 0; var enceinte = new[] { PieceDeBourg.Mur, PieceDeBourg.Tour, PieceDeBourg.Porte };
            bool Dans((int modele, PlanDeBourg.Piece piece) q, PlanDeBourg.Piece p) {
                double dx = p.X - q.piece.X, dz = p.Z - q.piece.Z, c = Math.Cos(q.piece.Angle), s = Math.Sin(q.piece.Angle); BatisDeCarte.Modele m = Batis.Modeles[q.modele];
                return Math.Abs(c * dx + s * dz) < DEMI_EMPRISE * m.Largeur * q.piece.Long * q.piece.Taille && Math.Abs(c * dz - s * dx) < DEMI_EMPRISE * m.Profondeur * q.piece.Taille;
            }
            foreach (string sorte in PaysageLu.SORTES) foreach (int facon in FACONS) for (long cle = 1; cle < 13; cle++) foreach (string etat in new[] { PaysageLu.SIEGE, PaysageLu.CHANTIER }) {
                var pieces = Dresser(90, sorte, facon, cle, chateau: true, etats: etat).Pieces;
                for (int i = 0; i < pieces.Count; i++) for (int j = i + 1; j < pieces.Count; j++) {
                    if (enceinte.Contains(Sorte(pieces[i].modele)) && enceinte.Contains(Sorte(pieces[j].modele))) continue; paires++;
                    if (Dans(pieces[i], pieces[j].piece) || Dans(pieces[j], pieces[i].piece)) Assert.Fail(Sorte(pieces[i].modele) + " dans " + Sorte(pieces[j].modele) + ", " + sorte + ", façon " + facon + ", lieu " + cle + ", " + etat);
                }
            }
            Assert.Greater(paires, 100000, "échantillon vide");
        }

        [Test] public void Un_siege_un_chantier_et_un_incendie_se_voient_sur_place() {
            foreach (string sorte in new[] { PaysageLu.BOURG, PaysageLu.VILLE }) foreach (int facon in FACONS) for (long cle = 1; cle < 5; cle++) {
                PlanDeBourg Avec(params string[] etats) => Dresser(40, sorte, facon, cle, etats: etats); string ou = sorte + ", façon " + facon + ", lieu " + cle; PlanDeBourg calme = Avec();
                Assert.IsEmpty(Pieces(calme, PieceDeBourg.Tente, PieceDeBourg.Engin, PieceDeBourg.Grue), ou); Assert.IsFalse(calme.Fumees.Any(f => f.feu) || calme.Pieces.Any(p => p.piece.Graine < 0), "un bourg calme brûle, " + ou);
                PlanDeBourg assiege = Avec(PaysageLu.SIEGE); Assert.Greater(Pieces(assiege, PieceDeBourg.Tente).Count, 7, ou); Assert.IsNotEmpty(Pieces(assiege, PieceDeBourg.Engin), ou);
                foreach (var (_, t) in Pieces(assiege, PieceDeBourg.Tente)) Assert.Greater(Loin(t, (0, 0, 0)), assiege.Coeur, "l'assiégeant campe dans le bourg, " + ou);
                Assert.AreEqual(1, Pieces(Avec(PaysageLu.CHANTIER), PieceDeBourg.Grue).Count, ou);
                PlanDeBourg brule = Avec(PaysageLu.INCENDIE); Assert.IsTrue(brule.Fumees.Any(f => f.feu), ou); Assert.That(Maisons(brule).Count(m => m.piece.Graine < 0), Is.InRange(1, 39), "aucune maison brûlée, ou toutes, " + ou);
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
