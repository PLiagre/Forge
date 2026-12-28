using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/temps`, tel que le service le rend (`jeu/sim/tests/test_temps.py` prouve que cette réponse est la sienne) : une saison et un ciel connus, douze
    // mois qui se suivent, et chaque clé qui manque est nommée.
    public sealed class ClientTempsTests
    {
        static Dictionary<string, object> Figees => LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/temps-chambery.json"));
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        public static TempsLu Lire(string saison) { var lu = ClientTemps.Relire(ClientProvinceTests.Ecrire(Figees[saison])); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }

        [Test] public void Chaque_saison_se_lit_avec_son_ciel_et_ses_douze_mois()
        {
            CollectionAssert.AreEquivalent(TempsLu.SAISONS, Figees.Keys);
            foreach (string saison in TempsLu.SAISONS)
            {
                var b = O(Figees[saison]); var t = Lire(saison);
                Assert.AreEqual((saison, b["saison_nom"], b["ciel"], b["ciel_nom"], b["temperature_c"], b["recolte"]), (t.Saison, (object)t.NomDeLaSaison, (object)t.Ciel, (object)t.NomDuCiel, (object)t.TemperatureC, (object)t.Recolte));
                Assert.AreEqual(365, t.Mois.Sum(m => m.Dernier - m.Premier + 1)); Assert.AreEqual(12, t.Mois.Count);
                Assert.AreEqual(saison, t.MoisDu(t.Date.JourDeLAnnee).Saison); Assert.IsNull(t.MoisDu(366));
            }
            Assert.IsTrue(Lire("ete").TemperatureC > Lire("hiver").TemperatureC);
        }

        [Test] public void Une_cle_absente_ou_fausse_refuse_la_reponse_en_la_nommant()
        {
            var brute = O(Figees["ete"]); int essais = 0;
            foreach (string cle in brute.Keys.ToArray())
            {
                var sans = new Dictionary<string, object>(brute); sans.Remove(cle); var lu = ClientTemps.Relire(ClientProvinceTests.Ecrire(sans)); Assert.IsFalse(lu.Presente, cle + " manque sans refus"); StringAssert.Contains(cle, lu.Absence); essais++;
            }
            Assert.AreEqual(11, essais, "une clé servie n'est pas éprouvée");
            var mois = (List<object>)brute["mois"];
            foreach (var (cle, faux) in new (string, object)[] { ("saison", "carême"), ("ciel", "grêle"), ("mois", mois.Skip(1).ToList()), ("mois", mois.Take(11).ToList()), ("temperature_c", "froid") })
            { var fausse = new Dictionary<string, object>(brute) { [cle] = faux }; var lu = ClientTemps.Relire(ClientProvinceTests.Ecrire(fausse)); Assert.IsFalse(lu.Presente, cle); StringAssert.Contains(cle, lu.Absence); }
        }
    }
}
