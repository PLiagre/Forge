using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests
{
    // La réponse `/lieu` figée (un test du service la garde identique à celle du
    // service) est relue en entier ; un texte cassé est refusé en nommant la position.
    public sealed class LecteurJsonTests
    {
        private static string TexteFige()
        {
            string chemin = Path.Combine(Application.dataPath, "ForgeLocal3D/Pont/Tests/lieu-graine0-tick3.json");
            Assert.IsTrue(File.Exists(chemin), "réponse figée absente : " + chemin);
            string texte = File.ReadAllText(chemin);
            Assert.IsNotEmpty(texte, "réponse figée vide : " + chemin);
            return texte;
        }

        // Le nombre écrit après `cle`, cherchée depuis la position `depuis` : la référence vient du texte brut, puisque LecteurJson est l'objet du test.
        private static string Ecrit(string texte, string cle, int depuis)
        {
            Assert.GreaterOrEqual(depuis, 0, "repère absent du texte figé, avant " + cle);
            int debut = texte.IndexOf("\"" + cle + "\":", depuis, StringComparison.Ordinal); Assert.GreaterOrEqual(debut, 0, "clé absente du texte figé : " + cle);
            debut += cle.Length + 3;
            return texte.Substring(debut, texte.IndexOfAny(new[] { ',', '}', ']' }, debut) - debut);
        }
        private static double Nombre(string ecrit) => double.Parse(ecrit, NumberStyles.Float, CultureInfo.InvariantCulture);
        // La population et le panier de la cellule suivent ses lieux : ce sont les derniers du texte.
        private static int Dernier(string texte, string repere) => texte.LastIndexOf(repere, StringComparison.Ordinal);

        private static ErreurJson Refus(Func<object> lecture)
        {
            object rendu = null;
            var erreur = Assert.Throws<ErreurJson>(() => rendu = lecture());
            Assert.IsNull(rendu, "un texte refusé ne rend jamais de résultat");
            StringAssert.Contains("position", erreur.Message);
            return erreur;
        }

        [Test]
        public void LaReponseFigeeEstRelueEnEntierSansListeFermee()
        {
            string texte = TexteFige();
            var lieu = LecteurJson.LireObjet(texte);

            CollectionAssert.AreEqual(
                new[] { "cell_id", "date", "food_deficit_kg", "foyers", "hunger_ticks", "lieux", "noms", "population", "stocks", "tick" },
                lieu.Keys.ToArray());
            var date = (Dictionary<string, object>)lieu["date"];
            Assert.AreEqual(2, date.Count);
            Assert.IsTrue((double)date["annee"] == 1400.0);
            Assert.IsTrue((double)date["jour_de_l_annee"] == 4.0);

            Assert.IsTrue((double)lieu["cell_id"] == 9922.0);
            Assert.IsTrue((double)lieu["population"] == Nombre(Ecrit(texte, "population", Dernier(texte, "\"population\":"))) && (double)lieu["population"] > 0);
            Assert.IsTrue((double)lieu["tick"] == 3.0);
            Assert.IsTrue((double)lieu["hunger_ticks"] == 0.0);
            Assert.IsTrue((double)lieu["food_deficit_kg"] == 0.0, "0.0 est une mesure, lue comme un nombre");

            var stocks = (Dictionary<string, object>)lieu["stocks"];
            Assert.GreaterOrEqual(stocks.Count, 2);
            Assert.IsTrue(stocks.ContainsKey("nourriture"));
            Assert.IsTrue(stocks.Keys.Any(cle => cle != "nourriture"));
            CollectionAssert.AreEqual(new[] { "fer", "nourriture", "objet" }, stocks.Keys.ToArray());
            foreach (string marchandise in stocks.Keys)
                Assert.IsTrue((double)stocks[marchandise] == Nombre(Ecrit(texte, marchandise, Dernier(texte, "\"stocks\":{"))) && (double)stocks[marchandise] > 0, marchandise);

            // Les foyers par métier, lus dans la même photographie.
            var foyers = (Dictionary<string, object>)lieu["foyers"];
            CollectionAssert.AreEqual(new[] { "mineurs", "paysans" }, foyers.Keys.ToArray());
            var mineurs = (Dictionary<string, object>)foyers["mineurs"];
            var paysans = (Dictionary<string, object>)foyers["paysans"];
            CollectionAssert.AreEqual(new[] { "foyers", "personnes" }, mineurs.Keys.ToArray());
            CollectionAssert.AreEqual(new[] { "foyers", "personnes" }, paysans.Keys.ToArray());
            foreach (string metier in foyers.Keys)
            {
                var lus = (Dictionary<string, object>)foyers[metier]; int ici = texte.IndexOf("\"" + metier + "\":{", StringComparison.Ordinal);
                Assert.IsTrue((double)lus["personnes"] == Nombre(Ecrit(texte, "personnes", ici)) && (double)lus["foyers"] == Nombre(Ecrit(texte, "foyers", ici)) && (double)lus["foyers"] > 0, metier);
            }
            Assert.IsTrue(
                (double)mineurs["personnes"] + (double)paysans["personnes"] == (double)lieu["population"],
                "les personnes des métiers font la population");

            // Les lieux de la cellule, par rang, lus dans la même photographie.
            Assert.IsInstanceOf<List<object>>(lieu["lieux"]);
            var lieux = (List<object>)lieu["lieux"];
            Assert.AreEqual(15, lieux.Count);
            var maitresAttendus = new[] { "plausible-9922-0", "plausible-9922-3", "plausible-9922-6", "plausible-9922-9", "plausible-9922-12" };
            var noms = (Dictionary<string, object>)lieu["noms"];
            CollectionAssert.AreEqual(new[] { "lieux", "maisons" }, noms.Keys.ToArray()); var nomsLieux = (List<object>)noms["lieux"];
            var maisons = (Dictionary<string, object>)noms["maisons"];
            CollectionAssert.AreEqual(maitresAttendus.OrderBy(m => m, StringComparer.Ordinal).ToArray(), maisons.Keys.ToArray()); Assert.AreEqual(lieux.Count, nomsLieux.Count);
            double sommePopulation = 0.0;
            for (int rang = 0; rang < lieux.Count; rang++)
            {
                Assert.IsInstanceOf<Dictionary<string, object>>(lieux[rang]);
                var unLieu = (Dictionary<string, object>)lieux[rang];
                CollectionAssert.AreEqual(
                    new[] { "flux_30j", "maitre", "nom", "point", "population", "rang", "stocks", "surface_km2" },
                    unLieu.Keys.ToArray());
                Assert.IsTrue((double)unLieu["rang"] == rang, "le rang du lieu vaut son indice");
                // La place du lieu dans sa cellule : mètres de la carte et degrés.
                var point = (Dictionary<string, object>)unLieu["point"];
                CollectionAssert.AreEqual(new[] { "latitude", "longitude", "x_m", "y_m" }, point.Keys.ToArray());
                Assert.IsInstanceOf<double>(point["x_m"]);
                Assert.IsInstanceOf<double>(point["y_m"]);
                Assert.IsInstanceOf<string>(unLieu["maitre"]);
                Assert.AreEqual(maitresAttendus[rang / 3], unLieu["maitre"]);
                var nomLieu = (Dictionary<string, object>)nomsLieux[rang];
                CollectionAssert.AreEqual(new[] { "nom", "rang" }, nomLieu.Keys.ToArray()); Assert.AreEqual((double)rang, nomLieu["rang"]);
                Assert.IsNotEmpty((string)nomLieu["nom"]);
                var maison = (Dictionary<string, object>)maisons[(string)unLieu["maitre"]];
                CollectionAssert.AreEqual(new[] { "nom", "prenom_chef", "sorte" }, maison.Keys.ToArray());
                Assert.IsNotEmpty((string)maison["nom"]); Assert.IsNotEmpty((string)maison["prenom_chef"]); Assert.AreEqual("plausible", maison["sorte"]);
                var panier = (Dictionary<string, object>)unLieu["stocks"];
                CollectionAssert.AreEqual(
                    stocks.Keys.ToArray(), panier.Keys.ToArray(),
                    "un lieu porte toutes les marchandises de sa cellule");
                sommePopulation += (double)unLieu["population"];
            }
            var bourg = (Dictionary<string, object>)lieux[0];
            Assert.IsTrue((double)bourg["population"] == Nombre(Ecrit(texte, "population", texte.IndexOf("\"lieux\":[", StringComparison.Ordinal))));
            foreach (Dictionary<string, object> autre in lieux)
                Assert.GreaterOrEqual((double)bourg["surface_km2"], (double)autre["surface_km2"]);
            Assert.IsTrue(sommePopulation == (double)lieu["population"], "les habitants des lieux font la population");
        }

        [Test]
        public void UnSeulChiffreChangeSeVoitALaRelecture()
        {
            string texte = TexteFige();
            int panier = Dernier(texte, "\"stocks\":{");
            string servi = Ecrit(texte, "nourriture", panier), change = servi.Substring(0, servi.Length - 1) + (servi[servi.Length - 1] == '9' ? '8' : (char)(servi[servi.Length - 1] + 1));
            StringAssert.Contains(".", servi, "le dernier chiffre changé est une décimale");
            string altere = texte.Substring(0, panier) + texte.Substring(panier).Replace("\"nourriture\":" + servi, "\"nourriture\":" + change);

            var stocks = (Dictionary<string, object>)LecteurJson.LireObjet(altere)["stocks"];
            Assert.AreNotEqual(Nombre(servi), (double)stocks["nourriture"]);
            Assert.IsTrue((double)stocks["nourriture"] == Nombre(change));
        }

        [Test]
        public void UneMarchandiseInventeePasseSansToucherAuLecteur()
        {
            string texte = TexteFige();
            StringAssert.Contains("\"stocks\":{", texte);
            string enrichi = texte.Replace("\"stocks\":{", "\"stocks\":{\"zinc_du_test\":1.5,");

            var stocks = (Dictionary<string, object>)LecteurJson.LireObjet(enrichi)["stocks"];
            Assert.IsTrue((double)stocks["zinc_du_test"] == 1.5);
            Assert.IsTrue((double)stocks["nourriture"] == Nombre(Ecrit(texte, "nourriture", Dernier(texte, "\"stocks\":{"))));
        }

        [Test]
        public void LeTexteFigeSansSonAccoladeFinaleEstRefuse()
        {
            string texte = TexteFige();
            string tronque = texte.Substring(0, texte.Length - 1);
            Assert.AreEqual(tronque.Length, Refus(() => LecteurJson.LireObjet(tronque)).Position);
        }

        [Test]
        public void LeTexteFigeCoupeApresStocksEstRefuse()
        {
            string texte = TexteFige();
            int fin = texte.IndexOf("\"stocks\":", StringComparison.Ordinal);
            Assert.GreaterOrEqual(fin, 0, "clé stocks absente du texte figé");
            string tronque = texte.Substring(0, fin + "\"stocks\":".Length);
            Assert.AreEqual(tronque.Length, Refus(() => LecteurJson.LireObjet(tronque)).Position);
        }

        [Test]
        public void UnTableauNEstPasUnObjet()
        {
            Assert.AreEqual(0, Refus(() => LecteurJson.LireObjet("[1]")).Position);
            var liste = (List<object>)LecteurJson.Lire("[1]");
            Assert.AreEqual(1, liste.Count);
            Assert.IsTrue((double)liste[0] == 1.0);
        }

        [Test]
        public void LeTexteVideEstRefuseEtNullAussi()
        {
            Assert.AreEqual(0, Refus(() => LecteurJson.LireObjet("")).Position);
            Assert.Throws<ArgumentNullException>(() => LecteurJson.LireObjet(null));
            Assert.Throws<ArgumentNullException>(() => LecteurJson.Lire(null));
        }

        [Test]
        public void UnDechetApresLaRacineEstRefuse()
        {
            Assert.AreEqual(7, Refus(() => LecteurJson.LireObjet("{\"a\":1}x")).Position);
        }

        [Test]
        public void UneCleEnDoubleEstRefusee()
        {
            Refus(() => LecteurJson.LireObjet("{\"a\":1,\"a\":2}"));
        }

        [Test]
        public void LesNombresSuiventLaGrammaireStricte()
        {
            foreach (string faux in new[] { "+1", "01", ".5", "NaN", "1.", "-", "1e" })
                Refus(() => LecteurJson.Lire(faux));
            Assert.IsTrue((double)LecteurJson.Lire(" 0 ") == 0.0);
            Assert.IsTrue((double)LecteurJson.Lire("-2.5e3") == -2500.0);
        }

        // Deux chiffres ou vingt, une décimale ou huit, un exposant ou non : le nombre lu est le plus proche de celui qui est écrit.
        [Test]
        public void UnNombreSeLitAuPlusPres()
        {
            var hasard = new System.Random(7); var courts = 0; var longs = 0;
            for (int k = 0; k < 20000; k++)
            {
                double v = (hasard.NextDouble() - 0.5) * Math.Pow(10, hasard.Next(-6, 12));
                string ecrit = v.ToString(k % 3 == 0 ? "R" : k % 3 == 1 ? "F" + hasard.Next(0, 9) : "0.######e+0", CultureInfo.InvariantCulture); if (ecrit.Length > 15) longs++; else courts++;
                double lu = (double)LecteurJson.Lire(ecrit); Assert.IsTrue(lu == Nombre(ecrit), ecrit + " : lu " + lu.ToString("R", CultureInfo.InvariantCulture));
            }
            Assert.Greater(courts, 1000, "échantillon vide"); Assert.Greater(longs, 1000, "échantillon vide");
        }

        [Test]
        public void DeuxNombresFontUnPointQuandOnLeDemande()
        {
            const string TEXTE = "{\"anneau\":[[1,2],[ -3.5 , 4e1 ]],\"trois\":[1,2,3],\"seul\":[1],\"mots\":[\"1\",2],\"vide\":[]}";
            var avec = LecteurJson.LireObjet(TEXTE, points: true); var anneau = (List<object>)avec["anneau"];
            CollectionAssert.AreEqual(new object[] { new PointCarte(1, 2), new PointCarte(-3.5, 40) }, anneau);
            CollectionAssert.AreEqual(new object[] { 1.0, 2.0, 3.0 }, (List<object>)avec["trois"]); CollectionAssert.AreEqual(new object[] { 1.0 }, (List<object>)avec["seul"]);
            CollectionAssert.AreEqual(new object[] { "1", 2.0 }, (List<object>)avec["mots"]); Assert.IsEmpty((List<object>)avec["vide"]);
            CollectionAssert.AreEqual(new object[] { 1.0, 2.0 }, (List<object>)((List<object>)LecteurJson.LireObjet(TEXTE)["anneau"])[0], "sans l'avoir demandé, deux nombres sont une liste");
            foreach (string faux in new[] { "{\"a\":[1,2", "{\"a\":[1,", "{\"a\":[1,2}", "{\"a\":[1 2]}" }) Refus(() => LecteurJson.LireObjet(faux, points: true));
        }

        [Test]
        public void LesChainesEtLitterauxSontRelus()
        {
            Assert.AreEqual("a\"\\/\b\f\n\r\té", LecteurJson.Lire("\"a\\\"\\\\\\/\\b\\f\\n\\r\\t\\u00e9\""));
            Assert.AreEqual(true, LecteurJson.Lire("true"));
            Assert.AreEqual(false, LecteurJson.Lire("false"));
            Assert.IsNull(LecteurJson.Lire("null"));
            Assert.IsEmpty(LecteurJson.LireObjet("{ }"));
        }
    }
}
