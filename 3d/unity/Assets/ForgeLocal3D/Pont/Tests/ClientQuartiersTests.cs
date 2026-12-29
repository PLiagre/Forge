using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/cite/quartiers`, tel que le service le rend (`jeu/sim/tests/test_quartiers.py` prouve que cette réponse est la sienne) : chaque champ
    // se lit, chaque clé qui manque est nommée, et un mot hors de son échelle est refusé.
    public sealed class ClientQuartiersTests
    {
        static string Reponse => File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/quartiers-chambery.json");
        static Dictionary<string, object> Brute => LecteurJson.LireObjet(Reponse);
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static Dictionary<string, object>[] Objets(object v) => ((List<object>)v).Cast<Dictionary<string, object>>().ToArray();
        static double N(Dictionary<string, object> o, string cle) => (double)o[cle];
        static string Suite(object v) => string.Join(" ", ((List<object>)v).Select(x => x is double d ? d.ToString("R") : (string)x));
        static string Suite(IEnumerable<int> v) => string.Join(" ", v.Select(x => ((double)x).ToString("R")));
        static string Suite(IEnumerable<double> v) => string.Join(" ", v.Select(x => x.ToString("R")));

        [Test]
        public void Le_plan_servi_se_lit_en_entier()
        {
            var lu = ClientQuartiers.Relire(Reponse); Assert.IsTrue(lu.Presente, lu.Absence); var q = lu.Donnees; var b = Brute; var a = O(b["attendu"]);
            Assert.AreEqual((N(b, "cell_id"), N(b, "tick"), N(b, "ans"), b["nom"], 1400L), ((double)q.CellId, (double)q.Tick, (double)q.Ans, (object)q.Nom, q.Date.Annee)); Assert.AreEqual((N(a, "fievres"), N(a, "incendies"), N(a, "maisons"), N(a, "morts")), (q.Attendu.Fievres, q.Attendu.Incendies, q.Attendu.Maisons, q.Attendu.Morts));
            CollectionAssert.AreEqual(Objets(b["vues"]).Select(v => (v["vue"], v["nom"], v["dit"], Suite(v["mots"]), Suite(v["seuils"]))), q.Vues.Select(v => ((object)v.Vue, (object)v.Nom, (object)v.Dit, string.Join(" ", v.Mots), Suite(v.Seuils))));
            CollectionAssert.AreEqual(new[] { ClientQuartiers.EAU, ClientQuartiers.FOULE, ClientQuartiers.FIEVRE, ClientQuartiers.FEU, ClientQuartiers.CHEMINS }, q.Vues.Select(v => v.Vue));
            CollectionAssert.AreEqual(Objets(b["maisons"]).Select(m => (N(m, "lot"), Suite(m["classes"]), Suite(m["mesures"]))), q.Maisons.Values.Select(m => ((double)m.Lot, Suite(m.Classes), Suite(m.Mesures)))); Assert.IsTrue(q.Maisons.All(m => m.Key == m.Value.Lot));
            CollectionAssert.AreEqual(Objets(b["points"]).Select(p => (p["nom"], p["sorte"], p["mot"], p["lot"] ?? -1.0, N(p, "classe"), N(p, "habitants"), N(p, "fievres"), N(p, "souillure"), string.Join(" ; ", Objets(p["souillent"]).Select(s => s["usage"] + " " + s["nom"] + " " + N(s, "part").ToString("R") + " " + Suite(s["lots"]))))),
                q.Points.Select(p => ((object)p.Nom, (object)p.Sorte, (object)p.Mot, (object)(double)p.Lot, (double)p.Classe, (double)p.Habitants, p.Fievres, p.Souillure, string.Join(" ; ", p.Souillent.Select(s => s.Usage + " " + s.Nom + " " + s.Part.ToString("R") + " " + Suite(s.Lots))))));
            CollectionAssert.AreEqual(Objets(b["fievres"]).Select(f => (f["nom"], f["lot"] ?? -1.0, f["en_cours"], N(f, "tick"), N(f, "il_y_a_jours"), N(f, "malades"), N(f, "morts"))), q.Fievres.Select(f => ((object)f.Nom, (object)(double)f.Lot, (object)f.EnCours, (double)f.Tick, (double)f.IlYAJours, (double)f.Malades, (double)f.Morts)));
            CollectionAssert.AreEqual(Objets(b["incendies"]).Select(i => (i["rue"], N(i, "lot"), Suite(i["lots"]), N(i, "tick"), N(i, "il_y_a_jours"), N(i, "en_ruine"), N(i, "morts"), N(i, "grain_kg"))), q.Incendies.Select(i => ((object)i.Rue, (double)i.Lot, Suite(i.Lots), (double)i.Tick, (double)i.IlYAJours, (double)i.EnRuine, (double)i.Morts, i.GrainKg)));
            // Un échantillon vide ne prouverait rien : toutes les sortes d'eau, un puits qu'on a creusé, une fièvre en cours, un feu de plusieurs maisons, et les quatre mots.
            Assert.IsTrue(q.Points.Any(p => p.Lot >= 0) && q.Points.Any(p => p.Sorte == ClientQuartiers.FONTAINE) && q.Points.Any(p => p.Sorte == ClientQuartiers.RIVIERE) && q.Points.All(p => p.SouillureAvant < 0 && p.HabitantsAvant < 0 && p.Souillent.All(s => s.Maisons == s.Lots.Count)) && q.Fievres.Any(f => f.EnCours) && q.Incendies.Any(i => i.Lots.Count > 1));
            CollectionAssert.AreEquivalent(new[] { 0, 1, 2, 3 }, q.Maisons.Values.SelectMany(m => m.Classes).Distinct());
        }

        [Test]
        public void Une_cle_qui_manque_est_nommee()
        {
            foreach (string cle in Brute.Keys) { var l = ClientQuartiers.Relire(Reponse.Replace("\"" + cle + "\":", "\"" + cle + "_\":")); Assert.IsFalse(l.Presente, cle); StringAssert.Contains(cle, l.Absence); }
            foreach (string cle in new[] { "vue", "dit", "mots", "seuils", "lot", "classes", "mesures", "classe", "mot", "sorte", "habitants", "souillure", "souillent", "usage", "part", "lots", "malades", "morts", "en_cours", "il_y_a_jours", "rue", "en_ruine", "grain_kg" })
            {
                Assert.IsTrue(Reponse.Contains("\"" + cle + "\":"), cle + " n'est pas dans la réponse : rien n'est prouvé"); var l = ClientQuartiers.Relire(Reponse.Replace("\"" + cle + "\":", "\"" + cle + "_\":")); Assert.IsFalse(l.Presente, cle); StringAssert.Contains(cle, l.Absence);
            }
            StringAssert.Contains("plan", ClientQuartiers.Relire("[1").Absence);
        }

        // L'écran donne quatre teintes à une vue : un cinquième mot, un seuil de trop, une maison sans toutes ses mesures ou un feu parti
        // d'ailleurs que de ses maisons se refusent, plutôt que de se peindre au hasard.
        [Test]
        public void Une_valeur_hors_de_son_echelle_est_refusee()
        {
            void Refuse(string vrai, string faux, string dit) { Assert.IsTrue(Reponse.Contains(vrai), vrai); int ou = Reponse.IndexOf(vrai, StringComparison.Ordinal); var l = ClientQuartiers.Relire(Reponse.Substring(0, ou) + faux + Reponse.Substring(ou + vrai.Length)); Assert.IsFalse(l.Presente, faux); StringAssert.Contains(dit, l.Absence); }
            Refuse("\"mots\":[\"Claire\",", "\"mots\":[", "vues[0]"); Refuse("\"seuils\":[0.2,", "\"seuils\":[", "vues[0]"); Refuse("\"classes\":[2,", "\"classes\":[4,", "maisons[0].classes"); Refuse("\"classes\":[2,", "\"classes\":[", "maisons[0]"); Refuse("\"classe\":2", "\"classe\":2.5", "points[0].classe");
            Refuse("\"sorte\":\"riviere\"", "\"sorte\":\"mare\"", "sorte"); var feu = Regex.Match(Reponse, "(\"lot\":(\\d+),\"lots\":\\[(?:\\d+,)*)\\2,"); Assert.IsTrue(feu.Success, "aucun feu parti d'une de ses maisons"); Refuse(feu.Value, feu.Groups[1].Value, "incendies[0].lots"); Refuse("\"part\":0.", "\"part\":1.", "part"); string lots = Regex.Match(Reponse, "\"lots\":\\[\\d+,").Value; Refuse(lots, lots.Replace("[", "[-"), "lots");
        }
    }
}
