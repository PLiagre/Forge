using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/alertes`, telles que le service les rend (`jeu/sim/tests/test_alertes.py` prouve que cette réponse est la sienne) : ce qui se lit est ce qui est
    // écrit, de la plus grave à la moins grave, et chaque clé qui manque est nommée.
    public sealed class ClientAlertesTests
    {
        const string SAVOIE = "grande-12";
        static Dictionary<string, object> Figees => LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/alertes-savoie.json"));
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object v) => (List<object>)v;
        public static AlertesLues Lire(string nom) { var lu = ClientAlertes.Relire(ClientProvinceTests.Ecrire(Figees[nom]), SAVOIE); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }

        [Test] public void Les_alertes_se_lisent_de_la_plus_grave_a_la_moins_grave()
        {
            var tout = Lire("tout"); var brute = O(Figees["tout"]);
            Assert.AreEqual(L(brute["alertes"]).Count, tout.Alertes.Count); Assert.IsTrue(tout.Alertes.Count >= 12);
            CollectionAssert.IsOrdered(tout.Alertes.Select(a => (int)a.Gravite)); Assert.AreEqual(4, tout.Alertes.Select(a => a.Gravite).Distinct().Count());
            var siege = tout.Alertes.Single(a => a.Sorte == "siege"); Assert.AreEqual((Gravite.Danger, 1L, "Bourg-en-Bresse", "vassal"), (siege.Gravite, siege.Nombre, siege.Cas[0].Lieu, siege.Cas[0].Tenue));
            var attaque = tout.Alertes.Single(a => a.Sorte == "attaque").Cas[0]; Assert.AreEqual((10433L, 0L, 8L), (attaque.CellId.Value, attaque.Rang.Value, attaque.Armee.Value)); Assert.IsNull(attaque.Depuis);
            var peste = tout.Alertes.Single(a => a.Sorte == "peste").Cas[0]; Assert.AreEqual(("Chambéry", 10433L, "vous"), (peste.Lieu, peste.CellId.Value, peste.Tenue)); StringAssert.EndsWith(" malades", peste.Mesure);
            var arretes = tout.Alertes.Single(a => a.Sorte == "chantier"); Assert.AreEqual(2, arretes.Cas.Count); Assert.IsTrue(arretes.Cas.All(c => c.Lot != null)); Assert.AreEqual(2, arretes.Cas.Select(c => c.Cle).Distinct().Count());
            Assert.IsNotNull(tout.Alertes.Single(a => a.Sorte == "guerre").Cas[0].Guerre);
            // Où l'on y répond : une décision, un volet, la page d'un pays ; une terre se suffit.
            (string, string, string)? Mene(string sorte) { var v = tout.Alertes.Single(a => a.Sorte == sorte).Cas[0].Vers; return v == null ? ((string, string, string)?)null : (v.Ou, v.Quoi, v.Sujet); }
            Assert.AreEqual((Destination.DECISION, "offre:0", (string)null), Mene("offre")); Assert.AreEqual((Destination.VOLET, Destination.DIPLOMATIE, (string)null), Mene("guerre")); Assert.AreEqual((Destination.PAGE, PageServie.PAYS, "grande-10"), Mene("menace")); Assert.IsNull(Mene("famine"));
        }

        // Une seule sorte inconnue refuse la réponse entière : toutes celles du monde se lisent, même celles que la réponse figée ne porte pas.
        [Test] public void Toutes_les_sortes_du_monde_se_lisent()
        {
            var sortes = L(Figees["sortes"]).Cast<string>().ToList(); Assert.That(sortes.Count, Is.GreaterThan(30)); CollectionAssert.AreEquivalent(sortes, ClientAlertes.SORTES);
        }

        [Test] public void Les_nouvelles_vont_de_la_plus_recente_a_la_plus_ancienne_et_un_jour_calme_n_a_rien()
        {
            var tout = Lire("tout"); Assert.IsTrue(tout.Nouvelles.Count >= 4); CollectionAssert.IsOrdered(tout.Nouvelles.Select(n => -n.Tick)); Assert.IsTrue(tout.Nouvelles.All(n => n.CellId != null)); CollectionAssert.AreEqual(new[] { "guerre:91", "empereur:candidat:grande-30:50", "empereur:depose:grande-9:40", "revolte:plausible-10433-1:0" }, tout.Nouvelles.Where(n => !n.ChezVous).Select(n => n.Cle), "une guerre entre d'autres pays, un candidat à l'Empire, une révolte chez un autre se disent sans être les vôtres");
            Assert.AreEqual(("famine", "La famine prend Chambéry"), (tout.Nouvelles[0].Sorte, tout.Nouvelles[0].Dit));
            var calme = Lire("calme"); Assert.IsEmpty(calme.Alertes); Assert.IsEmpty(calme.Nouvelles); Assert.AreEqual(tout.Date.JourDeLAnnee, calme.Date.JourDeLAnnee);
        }

        [Test] public void Une_cle_absente_ou_fausse_refuse_la_reponse_en_la_nommant()
        {
            var brute = O(Figees["tout"]); int essais = 0;
            void Refuse(Dictionary<string, object> r, string cle) { var lu = ClientAlertes.Relire(ClientProvinceTests.Ecrire(r), SAVOIE); Assert.IsFalse(lu.Presente, cle + " passe sans refus"); StringAssert.Contains(cle, lu.Absence); essais++; }
            Dictionary<string, object> Avec(string cle, object valeur) => new Dictionary<string, object>(brute) { [cle] = valeur };
            Dictionary<string, object> Sans(Dictionary<string, object> o, string cle) { var copie = new Dictionary<string, object>(o); copie.Remove(cle); return copie; }
            foreach (string cle in brute.Keys.ToArray()) Refuse(Sans(brute, cle), cle);
            var alerte = O(L(brute["alertes"])[0]); var cas = O(L(alerte["cas"])[0]); var nouvelle = O(L(brute["nouvelles"])[0]);
            foreach (string cle in alerte.Keys) Refuse(Avec("alertes", new List<object> { Sans(alerte, cle) }), cle);
            foreach (string cle in new[] { "cle", "dit", "lieu", "mesure", "cell_id", "rang", "depuis" }) Refuse(Avec("alertes", new List<object> { new Dictionary<string, object>(alerte) { ["cas"] = new List<object> { Sans(cas, cle) } } }), cle);
            foreach (string cle in nouvelle.Keys) Refuse(Avec("nouvelles", new List<object> { Sans(nouvelle, cle) }), cle);
            Refuse(Avec("alertes", new List<object> { new Dictionary<string, object>(alerte) { ["sorte"] = "lepre" } }), "sorte"); Refuse(Avec("alertes", new List<object> { new Dictionary<string, object>(alerte) { ["gravite"] = "grave" } }), "gravite");
            Refuse(Avec("alertes", new List<object> { new Dictionary<string, object>(alerte) { ["cas"] = new List<object>() } }), "cas");
            Refuse(Avec("alertes", new List<object> { new Dictionary<string, object>(alerte) { ["cas"] = new List<object> { new Dictionary<string, object>(cas) { ["vers"] = new Dictionary<string, object> { ["ou"] = "nulle part", ["quoi"] = "x", ["sujet"] = null } } } } }), "vers.ou");
            Assert.IsTrue(essais >= 30); Assert.IsFalse(ClientAlertes.Relire(ClientProvinceTests.Ecrire(brute), "grande-3").Presente, "les alertes d'une autre maison sont lues");
        }
    }
}
