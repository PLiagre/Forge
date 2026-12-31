using System;
using System.Linq;
using System.Globalization;
using System.Threading;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace Forge.Pont.Tests {
    // Les mots du monde : la date servie, les jours, les masses et les grands nombres s'écrivent partout pareil,
    // et deux juges refusent un texte qui montre un identifiant ou un nombre sans unité.
    public sealed class TexteDuMondeTests {
        private const string NBSP = " ";
        private CultureInfo avant;
        // Les sorties ne dépendent jamais de la culture du système : les cas tournent sous une culture à point décimal.
        [SetUp] public void CultureEtrangere() { avant = Thread.CurrentThread.CurrentCulture; Thread.CurrentThread.CurrentCulture = CultureInfo.GetCultureInfo("en-US"); }
        [TearDown] public void CultureRendue() { Thread.CurrentThread.CurrentCulture = avant; }

        private static void Juge(string attendu, string trouve, string texte) => Assert.AreEqual(attendu, trouve, "« " + texte + " »");

        [Test] public void LaDateServieSEcritEnJourEtMois() {
            // Le calendrier du monde compte 365 jours, sans année bissextile : le jour 60 est toujours le 1er mars.
            foreach (var (jour, attendue) in new[] { (1, "1er janvier 1400"), (8, "8 janvier 1400"), (31, "31 janvier 1400"), (32, "1er février 1400"), (59, "28 février 1400"), (60, "1er mars 1400"), (365, "31 décembre 1400") })
                Assert.AreEqual(attendue, TexteDuMonde.Date(new DateDuMonde(1400, jour)));
            Assert.AreEqual(365, System.Linq.Enumerable.Range(1, 365).Select(j => TexteDuMonde.Date(new DateDuMonde(1401, j))).Distinct().Count());
            Assert.Throws<ArgumentOutOfRangeException>(() => TexteDuMonde.Date(new DateDuMonde(1400, 366)));
            Assert.Throws<ArgumentOutOfRangeException>(() => TexteDuMonde.Date(new DateDuMonde(1400, 0)));
            Assert.Throws<ArgumentOutOfRangeException>(() => TexteDuMonde.Date(new DateDuMonde(1400, 367)));
            Assert.Throws<ArgumentOutOfRangeException>(() => TexteDuMonde.Date(new DateDuMonde(0, 8)));
            Assert.AreEqual("5" + NBSP + "631", TexteDuMonde.Nombre(5631));
            Assert.AreEqual("−5" + NBSP + "631", TexteDuMonde.Nombre(-5631));
            Assert.AreEqual("1" + NBSP + "234" + NBSP + "567", TexteDuMonde.Nombre(1234567));
            Assert.AreEqual("12", TexteDuMonde.Nombre(12));
        }

        [Test] public void LesJoursSAccordent() {
            Assert.AreEqual("0 jour", TexteDuMonde.Jours(0));
            Assert.AreEqual("1 jour", TexteDuMonde.Jours(1));
            Assert.AreEqual("12 jours", TexteDuMonde.Jours(12));
            Assert.AreEqual("1" + NBSP + "234 jours", TexteDuMonde.Jours(1234));
            Assert.Throws<ArgumentOutOfRangeException>(() => TexteDuMonde.Jours(-1));
        }

        private static readonly (double Kg, string Texte)[] Masses = {
            (0, "0 kg"), (12.5, "12,5 kg"), (999.5, "999,5 kg"), (999.996, "1,00 t"), (1000, "1,00 t"), (1234.5, "1,23 t"), (9996, "10,0 t"),
            (41712, "41,7 t"), (99960, "100 t"), (123456, "123 t"), (5631000, "5" + NBSP + "631 t"), (-1234.5, "−1,23 t") };

        [Test] public void LesKilosPassentEnTonnesATroisChiffres() {
            foreach (var (kg, texte) in Masses) {
                string ecrit = TexteDuMonde.Masse(kg);
                Assert.AreEqual(texte, ecrit, kg.ToString("R", CultureInfo.InvariantCulture) + " kg");
                Assert.AreEqual(-1, ecrit.IndexOf(' '), ecrit); // à l'octet : `StringAssert` compare selon la culture, qui confond U+202F et l'espace
            }
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Masse(double.NaN));
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Masse(double.PositiveInfinity));
        }

        // Une fraction du monde s'écrit en pourcentage signé, au centième au plus.
        [Test] public void UneFractionSEcritEnPourcentage() {
            foreach (var (fraction, texte) in new[] { (0.1, "+10 %"), (-0.02, "−2 %"), (0.0196, "+1,96 %"), (0.0, "0 %"), (-0.0, "0 %"), (0.00001, "0 %"), (-0.0525, "−5,25 %"), (1.5, "+150 %") })
                Assert.AreEqual(texte, TexteDuMonde.Pourcentage(fraction), fraction.ToString("R", CultureInfo.InvariantCulture));
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Pourcentage(double.NaN));
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Pourcentage(double.PositiveInfinity));
        }

        [Test] public void InterditTrouveLePremierIdentifiant() {
            foreach (string texte in new[] { "orange", "arrangé", "ticket", "jour 8 de 1400", "1,23 t", "Maison en attente" }) Juge(null, TexteDuMonde.Interdit(texte), texte);
            Juge(null, TexteDuMonde.Interdit("103405", "10340"), "103405");
            Juge(null, TexteDuMonde.Interdit("Maison_Bar", "maison_bar"), "Maison_Bar");
            foreach (var (texte, mot) in new[] { ("Cellule 7", "Cellule"), ("CELLULE", "CELLULE"), ("tick 7", "tick"), ("3 ticks", "ticks"), ("10340-1", "10340-1"),
                    ("lieu 10340-1 absent", "10340-1"), ("rang 2 de la Cellule 7", "rang") })
                Juge(mot, TexteDuMonde.Interdit(texte), texte);
            Juge("10340", TexteDuMonde.Interdit("Paris, 10340", "10340"), "Paris, 10340");
            Juge("maison_bar", TexteDuMonde.Interdit("maison_bar", "maison_bar"), "maison_bar");
            Juge("10340", TexteDuMonde.Interdit("Paris, 10340 au tick 7, Cellule 9", "10340"), "premier au plus petit indice");
            Juge("tick", TexteDuMonde.Interdit("Paris au tick 7, 10340-1", "10340"), "premier au plus petit indice");
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Interdit("Paris", " "));
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Interdit("Paris", ""));
            Assert.Throws<ArgumentNullException>(() => TexteDuMonde.Interdit(null));
        }

        [Test] public void SansUniteTrouveLeNombreNu() {
            foreach (string texte in new[] { "41,7 t", "5" + NBSP + "631 habitants", "50 %", "50%", "12 jours", "jour 8 de 1400", "Jour 8 de 1400", "8 janvier 1400", "relevé au 1er mars 1400.", "Mistra, J4",
                    "8 incendies", "1 incendie", "3 fièvres", "1" + NBSP + "081 malades", "54 morts", "1 mort", "2 puits",
                    "1" + NBSP + "680 florins à payer, 0 florin dans vos coffres" })
                Juge(null, TexteDuMonde.SansUnite(texte), texte);
            foreach (var (texte, nombre) in new[] { ("5 631", "5 631"), ("5 631 Paris", "5 631"), ("Ville 7", "7"), ("3 fièvreux", "3"), ("12 kgx", "12"), ("12,5", "12,5"), ("de 1400", "1400"),
                    ("5 631", "5 631"), ("jour 8 de 1 400", "1 400"), ("8 janvier", "8") })
                Juge(nombre, TexteDuMonde.SansUnite(texte), texte);
            // Ce que le Pont écrit avec son unité passe les deux juges ; `Nombre` seul n'en a pas, l'écran la pose.
            foreach (string ecrit in new[] { TexteDuMonde.Date(new DateDuMonde(1400, 8)), TexteDuMonde.Date(new DateDuMonde(1401, 1)),
                    TexteDuMonde.Jours(0), TexteDuMonde.Jours(1), TexteDuMonde.Jours(12), TexteDuMonde.Jours(1234) }) {
                Juge(null, TexteDuMonde.Interdit(ecrit), ecrit); Juge(null, TexteDuMonde.SansUnite(ecrit), ecrit);
            }
            foreach (var (kg, _) in Masses) { string ecrit = TexteDuMonde.Masse(kg); Juge(null, TexteDuMonde.Interdit(ecrit), ecrit); Juge(null, TexteDuMonde.SansUnite(ecrit), ecrit); }
            Assert.Throws<ArgumentNullException>(() => TexteDuMonde.SansUnite(null));
        }

        [Test] public void UneAbsenceQuiNommeUnIdentifiantSeTait() {
            foreach (var (raison, ids) in new[] { ("lieu 10340-1 absent du service", new string[0]), ("Population absente du territoire 10340", new string[0]),
                    ("maison_bar sans siège", new[] { "maison_bar" }) }) {
                LogAssert.Expect(LogType.Log, "TexteDuMonde : absence déclarée par le monde : " + raison);
                Assert.AreEqual("déclaré absent par le monde", TexteDuMonde.Absence(raison, ids), raison);
            }
            Assert.AreEqual("Maison en attente", TexteDuMonde.Absence("Maison en attente", "maison_bar"));
            LogAssert.NoUnexpectedReceived();
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Absence(" "));
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Absence(""));
        }

        [Test] public void UnRefusNeResteJamaisMuet() {
            const string lisible = "Parcelle refusée par l'outil : posez le second coin en retrait de la rue";
            Assert.AreEqual(lisible, TexteDuMonde.Refus(lisible));
            Assert.AreEqual("Le monde refuse la parcelle.", TexteDuMonde.Refus("Le monde refuse la parcelle : façade dépasse le segment : 2.0 + 14.3 > 15.4"));
            Assert.AreEqual("Le monde refuse la caserne.", TexteDuMonde.Refus("Le monde refuse la caserne : une seule caserne par province : la cellule 10103 en a déjà une"));
            // Une ligne de mise au point n'est pas un refus : elle se tait toujours.
            Assert.IsNull(TexteDuMonde.Refus("Bilan : 12 rues, 3 au tick 30"));
            Assert.IsNull(TexteDuMonde.Refus("Route refusée au tick 12"));
            Assert.IsNull(TexteDuMonde.Refus("Refus du rang 3 : parcelle 7"));
            Assert.Throws<ArgumentNullException>(() => TexteDuMonde.Refus(null));
        }

        // Les points des jauges et des réserves s'écrivent avec leur unité, au dixième.
        [Test] public void Points_s_ecrivent_avec_leur_unite() {
            foreach (var (valeur, attendu) in new[] { (0d, "0 point"), (1d, "1 point"), (1.5, "1,5 point"), (2d, "2 points"), (31.5, "31,5 points"), (-1d, "−1 point"), (-3d, "−3 points"), (999d, "999 points"),
                    (12.34, "12,3 points"), (0.05, "0,1 point"), (-0.04, "0 point"), (1.96, "2 points") }) {
                string ecrit = TexteDuMonde.Points(valeur);
                Juge(attendu, ecrit, valeur.ToString(CultureInfo.InvariantCulture));
                Assert.IsNull(TexteDuMonde.Interdit(ecrit, "maison_bar"), ecrit); Assert.IsNull(TexteDuMonde.SansUnite(ecrit), ecrit);
            }
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Points(double.NaN));
            Assert.Throws<ArgumentException>(() => TexteDuMonde.Points(double.PositiveInfinity));
            Assert.IsNull(TexteDuMonde.Interdit("+4,5 points/mois", "maison_bar")); Assert.IsNull(TexteDuMonde.SansUnite("+4,5 points/mois"));
            Juge("50", TexteDuMonde.SansUnite("Droit 50"), "Droit 50"); Juge("5", TexteDuMonde.SansUnite("5 pointsx"), "5 pointsx");
        }
    }
}
