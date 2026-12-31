using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests {
    // `/paysage` relevé du vrai service (`paysage-graine0-ouest.json`) : le client relit ce qui est servi, ou nomme la faute. Chaque faute est mise à la main dans ce
    // corps, à la première cellule ou à son premier lieu.
    public sealed class ClientPaysageTests {
        private static string Corps => EuropeDeTest.Corps(FormesDeTest.PAYSAGE);
        // Remplace la première occurrence d'un motif.
        private static string Muter(string ancien, string nouveau) { string corps = Corps; int i = corps.IndexOf(ancien, StringComparison.Ordinal); Assert.IsTrue(i >= 0, "motif absent : " + ancien); return corps.Substring(0, i) + nouveau + corps.Substring(i + ancien.Length); }
        private static Dictionary<string, object> Objet(object o) => (Dictionary<string, object>)o;
        private static List<object> Liste(object o) => (List<object>)o;
        private static double[] Nombres(object o) => Liste(o).Cast<double>().ToArray();

        [Test] public void Le_paysage_se_lit_tel_que_servi() {
            var brut = LecteurJson.LireObjet(Corps); var l = ClientPaysage.Relire(Corps); Assert.IsTrue(l.Presente && l.Absence == null, l.Absence); PaysageLu lu = l.Donnees; int lieux = 0;
            CollectionAssert.AreEqual(Liste(brut["couverts"]), PaysageLu.COUVERTS); CollectionAssert.AreEqual(Nombres(brut["jours_des_temperatures"]), lu.Jours); Assert.AreEqual((double)brut["tick"], lu.Tick); Assert.AreEqual((double)Objet(brut["date"])["annee"], lu.Date.Annee);
            var cellules = Liste(brut["cells"]).Select(Objet).ToArray(); Assert.AreEqual(cellules.Length, lu.Cellules.Count); Assert.AreEqual((double)brut["cell_count"], lu.Cellules.Count);
            for (int i = 0; i < cellules.Length; i++) {
                CelluleDuPaysage c = lu.Cellules[i]; var b = cellules[i]; string ici = "cells[" + i + "]"; Assert.AreEqual((double)b["cell_id"], c.CellId, ici); Assert.AreSame(c, lu.De(c.CellId));
                Assert.AreEqual((double)b["pluie_mm_par_an"], c.PluieMm, ici); Assert.AreEqual((double)b["temperature_moyenne_c"], c.TemperatureMoyenneC, ici); Assert.AreEqual((string)b["culte"], c.Culte, ici); CollectionAssert.AreEqual(Liste(b["batis"]), c.Batis, ici); CollectionAssert.AreEqual(Nombres(b["temperatures_c"]), c.TemperaturesC, ici);
                var bruts = Liste(b["lieux"]).Select(Objet).ToArray(); Assert.AreEqual(bruts.Length, c.Lieux.Count, ici);
                for (int k = 0; k < bruts.Length; k++) {
                    LieuDuPaysage p = c.Lieux[k]; var s = bruts[k]; string la = ici + ".lieux[" + k + "]"; lieux++; Assert.AreEqual(k, p.Rang, la);
                    Assert.AreEqual((s["nom"], s["sorte"], s["chateau"], s["maisons"], s["x_m"], s["y_m"]), ((object)p.Nom, (object)p.Sorte, (object)p.Chateau, (object)(double)p.Maisons, (object)p.Place.X, (object)p.Place.Y), la);
                    CollectionAssert.AreEqual(Nombres(s["couvert"]), p.Couvert, la); CollectionAssert.AreEqual(Liste(s["etats"]), p.Etats, la);
                }
            }
            Assert.Greater(lieux, 150, "échantillon vide"); Assert.IsNull(lu.De(-1)); var tous = lu.Cellules.SelectMany(c => c.Lieux).ToArray();
            Assert.IsTrue(tous.Any(p => p.Nom == null) && tous.Any(p => p.Nom != null) && tous.Any(p => p.Chateau) && PaysageLu.SORTES.All(s => tous.Any(p => p.Sorte == s)), "échantillon vide : ni lieu sans nom, ni château, ni les trois sortes de lieux");
        }

        // Ce qu'une province a bâti se lit dans l'ordre servi.
        [Test] public void Ce_qu_une_province_a_bati_se_lit_dans_l_ordre_servi() => CollectionAssert.AreEqual(new[] { "forteresse", "alpage" }, ClientPaysage.Relire(Muter("\"batis\":[]", "\"batis\":[\"forteresse\",\"alpage\"]")).Donnees.Cellules[0].Batis);

        // Une clé absente refuse toute la réponse et nomme son chemin.
        [TestCase("tick", "tick")] [TestCase("date", "date")] [TestCase("couverts", "couverts")] [TestCase("jours_des_temperatures", "jours_des_temperatures")] [TestCase("cells", "cells")] [TestCase("cell_count", "cell_count")]
        [TestCase("cell_id", "cells[0].cell_id")] [TestCase("pluie_mm_par_an", "cells[0].pluie_mm_par_an")] [TestCase("temperatures_c", "cells[0].temperatures_c")] [TestCase("temperature_moyenne_c", "cells[0].temperature_moyenne_c")] [TestCase("culte", "cells[0].culte")] [TestCase("batis", "cells[0].batis")] [TestCase("lieux", "cells[0].lieux")]
        [TestCase("rang", "cells[0].lieux[0].rang")] [TestCase("x_m", "cells[0].lieux[0].x_m")] [TestCase("y_m", "cells[0].lieux[0].y_m")] [TestCase("nom", "cells[0].lieux[0].nom")] [TestCase("sorte", "cells[0].lieux[0].sorte")] [TestCase("chateau", "cells[0].lieux[0].chateau")]
        [TestCase("maisons", "cells[0].lieux[0].maisons")] [TestCase("couvert", "cells[0].lieux[0].couvert")] [TestCase("etats", "cells[0].lieux[0].etats")]
        public void Une_cle_absente_refuse_la_reponse_et_nomme_son_chemin(string cle, string chemin) => Refuse(Muter("\"" + cle + "\":", "\"" + cle + "_\":"), "clé absente : " + chemin);

        // Une part absente, négative ou qui ne fait pas mille, un mot inconnu, un rang sauté, une cellule en double, un compte faux.
        [Test] public void Un_paysage_mal_servi_est_refuse_et_la_cle_est_nommee() {
            string couvert = Premier("\"couvert\":["), parts = couvert.Substring("\"couvert\":[".Length).TrimEnd(']'); int[] p = parts.Split(',').Select(int.Parse).ToArray(); string Parts(params int[] n) => "\"couvert\":[" + string.Join(",", n) + "]";
            foreach (var (ancien, nouveau, dit) in new[] {
                (couvert, Parts(p.Take(5).ToArray()), "cells[0].lieux[0].couvert"), (couvert, Parts(p[0] + 1, p[1], p[2], p[3], p[4], p[5]), "des parts qui font 1000 attendues, reçu 1001"), (couvert, Parts(-1, p[1] + p[0] + 1, p[2], p[3], p[4], p[5]), "cells[0].lieux[0].couvert[0]"),
                ("\"couverts\":[\"champs\",\"pres\"", "\"couverts\":[\"pres\",\"champs\"", "clé couverts"), ("\"sorte\":\"", "\"sorte\":\"hameau ", "cells[0].lieux[0].sorte"), ("\"culte\":\"catholique\"", "\"culte\":\"soleil\"", "cells[0].culte"), ("\"etats\":[]", "\"etats\":[\"fete\"]", "cells[0].lieux[0].etats[0]"),
                ("\"batis\":[]", "\"batis\":[7]", "cells[0].batis[0]"), ("\"batis\":[]", "\"batis\":[\"moulin\",\"moulin\"]", "cells[0].batis[1]"),
                ("\"rang\":0", "\"rang\":1", "rang 0 attendu, reçu 1"), ("\"chateau\":false", "\"chateau\":0", "chateau"), ("\"lieux\":[{", "\"lieux\":[3,{", "cells[0].lieux[0]"), ("\"cells\":[{", "\"cells\":[7,{", "cells[0]"), ("\"cell_count\":", "\"cell_count\":1", "annoncées"),
                ("\"temperatures_c\":[", "\"temperatures_c\":[4,", "une température par jour servi attendue"), ("\"jours_des_temperatures\":[", "\"jours_des_temperatures\":[400,", "jours_des_temperatures[1]"), ("\"maisons\":", "\"maisons\":-", "cells[0].lieux[0].maisons"),
            }) Refuse(Muter(ancien, nouveau), dit);
            string deux = "\"cell_id\":" + ClientPaysage.Relire(Corps).Donnees.Cellules[1].CellId + ","; Refuse(Muter(deux, "\"cell_id\":" + ClientPaysage.Relire(Corps).Donnees.Cellules[0].CellId + ","), "cells[1].cell_id");
        }
        private static string Premier(string debut) { string corps = Corps; int i = corps.IndexOf(debut, StringComparison.Ordinal); return corps.Substring(i, corps.IndexOf(']', i) - i + 1); }
        private static void Refuse(string corps, string dit) {
            var l = ClientPaysage.Relire(corps); Assert.IsTrue(!l.Presente && l.Donnees == null && !string.IsNullOrEmpty(l.Absence), dit + " : lu malgré la faute"); StringAssert.StartsWith("paysage : ", l.Absence); StringAssert.Contains(dit, l.Absence);
        }
    }
}
