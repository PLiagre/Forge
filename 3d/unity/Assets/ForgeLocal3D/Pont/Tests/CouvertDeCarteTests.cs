using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using NUnit.Framework;

namespace Forge.Pont.Tests {
    // Le sol peint montre ce que le monde sert : dans chaque lieu, les champs, les prés, les bois, les landes, les marais et la roche couvrent la part que
    // `/paysage` leur donne ; une terre qui perd ses champs en montre moins, et garde les autres où ils sont. Sur l'Ouest relevé du vrai service.
    public sealed class CouvertDeCarteTests {
        // Un lieu se juge à partir de tant de texels ; plus petit, ses seuils sont surtout ceux de ses voisins.
        private const int TEXELS_JUGES = 500;
        // La part d'un lieu peinte d'autre chose que ce qui est servi : en moyenne, et au pire.
        private const double ECART_MOYEN = .08, ECART_AU_PIRE = .3;
        // Un lieu se juge sur ses champs à partir de tant de texels ; privé de la moitié, il en garde au plus cette part, et tous ensemble la moitié, à si peu près.
        private const int CHAMPS_JUGES = 100; private const double GARDES_AU_PLUS = .75, A_PEU_PRES = .05;
        private static TerrainDeCarte T => FormesDeTest.TerrainOuest;
        private static CouvertDeCarte Couvrir(PaysageLu paysage) {
            var eaux = EauxDeCarte.Ranger(T, new CoursDeLAtlas[0], new LacDeLAtlas[0]);
            return CouvertDeCarte.Couvrir(T, FormesDeTest.CarteOuest, eaux, ClimatDeCarte.Etendre(T, FormesDeTest.CarteOuest, paysage), paysage);
        }
        // Le lieu de chaque texel, 0 en mer ; et ce que le sol montre en chacun : l'une des six parts, ou -1 en mer.
        private static int[] lieux; private static int[] Lieux => lieux ??= Enumerable.Range(0, T.Largeur * T.Hauteur).Select(k => (int)T.LieuEn((float)X(k), (float)Z(k))).ToArray();
        private static double X(int k) => T.Coin.x + (k % T.Largeur + .5) * T.Pas;
        private static double Z(int k) => T.Coin.y + (k / T.Largeur + .5) * T.Pas;
        private static int[] Peindre(CouvertDeCarte couvert) => Lieux.Select((lieu, k) => lieu == 0 ? -1 : couvert.En(X(k), Z(k))).ToArray();
        // Combien de texels de chaque part porte chaque lieu.
        private static int[][] Compter(int[] peint) {
            var comptes = Enumerable.Range(0, T.NombreDeLieux).Select(_ => new int[CouvertDeCarte.PARTS]).ToArray();
            for (int k = 0; k < peint.Length; k++) if (peint[k] >= 0) comptes[Lieux[k] - 1][peint[k]]++;
            return comptes;
        }
        private static IReadOnlyList<int> Servi(PaysageLu paysage, int lieu) => paysage.De(FormesDeTest.CarteOuest.Cellules[T.CelluleDuLieu(lieu)].CellId).Lieux[T.RangDuLieu(lieu)].Couvert;
        private static double Ecart(int[] compte, IReadOnlyList<int> servi) => Enumerable.Range(0, CouvertDeCarte.PARTS).Sum(p => Math.Abs(compte[p] / (double)compte.Sum() - servi[p] / (double)PaysageLu.MILLIEMES)) / 2;
        // Le même monde, où chaque lieu a perdu la moitié de ses champs, rendus à la lande.
        private static PaysageLu Vider() {
            string corps = EuropeDeTest.Corps(FormesDeTest.PAYSAGE); int lieux = 0;
            corps = Regex.Replace(corps, "\"couvert\":\\[(\\d+),(\\d+),(\\d+),(\\d+),", m => { lieux++; int champs = int.Parse(m.Groups[1].Value), reste = champs / 2; return "\"couvert\":[" + reste + "," + m.Groups[2] + "," + m.Groups[3] + "," + (int.Parse(m.Groups[4].Value) + champs - reste) + ","; });
            Assert.AreEqual(T.NombreDeLieux, lieux, "tous les lieux n'ont pas perdu des champs"); var lu = ClientPaysage.Relire(corps); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees;
        }

        [Test] public void Chaque_lieu_montre_les_parts_que_le_monde_lui_sert() {
            PaysageLu paysage = FormesDeTest.PaysageOuest; int[][] comptes = Compter(Peindre(Couvrir(paysage)));
            int[] juges = Enumerable.Range(0, comptes.Length).Where(l => comptes[l].Sum() >= TEXELS_JUGES).ToArray(); Assert.Greater(juges.Length, 100, "échantillon vide : presque aucun lieu assez grand");
            double[] ecarts = juges.Select(l => Ecart(comptes[l], Servi(paysage, l))).ToArray(); int pire = juges[Array.IndexOf(ecarts, ecarts.Max())];
            string dit = juges.Length + " lieux, écart moyen " + ecarts.Average().ToString("0.000") + ", au pire " + ecarts.Max().ToString("0.000") + " : [" + string.Join(", ", comptes[pire].Select(n => 1000 * n / comptes[pire].Sum())) + "] peints pour [" + string.Join(", ", Servi(paysage, pire)) + "] servis";
            TestContext.Out.WriteLine(dit); Assert.Less(ecarts.Average(), ECART_MOYEN, dit); Assert.Less(ecarts.Max(), ECART_AU_PIRE, dit);
            // Contre-épreuve : peints des parts d'un lieu d'une autre cellule, ils ne passeraient pas.
            double ailleurs = juges.Average(l => { int autre = juges.First(m => T.CelluleDuLieu(m) != T.CelluleDuLieu(l) && Servi(paysage, m)[CouvertDeCarte.BOIS] != Servi(paysage, l)[CouvertDeCarte.BOIS]); return Ecart(comptes[l], Servi(paysage, autre)); });
            Assert.Greater(ailleurs, 2 * ECART_MOYEN, "l'épreuve ne distingue pas les parts d'un lieu de celles d'un autre");
        }

        [Test] public void Une_terre_videe_de_moitie_perd_des_champs_et_garde_les_autres_ou_ils_sont() {
            PaysageLu plein = FormesDeTest.PaysageOuest, vide = Vider(); CouvertDeCarte couvert = Couvrir(plein); int[] avant = Peindre(couvert);
            Assert.IsFalse(couvert.Partager(plein, FormesDeTest.CarteOuest), "les mêmes parts font repeindre le sol");
            Assert.IsTrue(couvert.Partager(vide, FormesDeTest.CarteOuest), "des champs perdus ne changent rien"); int[] apres = Peindre(couvert); int[][] la = Compter(avant), ici = Compter(apres); int juges = 0;
            for (int l = 0; l < la.Length; l++) {
                if (la[l].Sum() < TEXELS_JUGES || la[l][CouvertDeCarte.CHAMPS] < CHAMPS_JUGES) continue; juges++;
                Assert.Less(ici[l][CouvertDeCarte.CHAMPS], GARDES_AU_PLUS * la[l][CouvertDeCarte.CHAMPS], "le lieu " + l + " garde presque tous ses champs");
            }
            Assert.Greater(juges, 60, "échantillon vide : presque aucun lieu n'a de champs");
            Assert.AreEqual(.5, ici.Sum(c => c[CouvertDeCarte.CHAMPS]) / (double)la.Sum(c => c[CouvertDeCarte.CHAMPS]), A_PEU_PRES, "la moitié des champs servis en moins, et le sol n'en perd pas la moitié");
            int restent = 0, nouveaux = 0; for (int k = 0; k < apres.Length; k++) if (apres[k] == CouvertDeCarte.CHAMPS) { restent++; if (avant[k] != CouvertDeCarte.CHAMPS) nouveaux++; }
            TestContext.Out.WriteLine(juges + " lieux jugés, " + restent + " texels de champs restent, dont " + nouveaux + " n'en étaient pas"); Assert.Less(nouveaux, .01 * restent, "des champs changent de place quand une terre se vide");
        }

        [Test] public void Un_lieu_que_le_monde_ne_sert_pas_est_refuse() =>
            Assert.Throws<ArgumentException>(() => CouvertDeCarte.Couvrir(T, FormesDeTest.CarteOuest, EauxDeCarte.Ranger(T, new CoursDeLAtlas[0], new LacDeLAtlas[0]), ClimatDeCarte.Etendre(T, FormesDeTest.CarteOuest, FormesDeTest.PaysageOuest), PaysageDeTest.De(new PaysageDeTest.Lieu(7, 0, 0))));
    }
}
