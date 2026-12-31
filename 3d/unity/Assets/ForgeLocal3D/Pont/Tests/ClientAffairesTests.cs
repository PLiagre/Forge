using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/guerres` et `/guerres/paix`, tels que le service les rend (`jeu/sim/tests/test_partie_servie.py` prouve que ces réponses sont les siennes) : les
    // guerres, leur cause et leurs camps, les sièges, les trêves, la paix qu'on compose, et chaque clé qui manque est nommée.
    public sealed class ClientAffairesTests
    {
        const string SAVOIE = "grande-12", FRANCE = "grande-3";
        static Dictionary<string, object> Figees => LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/partie-savoie.json"));
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object v) => (List<object>)v;
        public static AffairesDeGuerre Lire() { var lu = ClientAffaires.Relire(ClientProvinceTests.Ecrire(Figees["guerres"])); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }
        public static DevisDePaix LireLaPaix() { var lu = ClientAffaires.RelireLaPaix(ClientProvinceTests.Ecrire(Figees["paix"])); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }

        [Test] public void Les_guerres_les_sieges_et_les_treves_se_lisent()
        {
            var a = Lire(); var b = O(Figees["guerres"]);
            Assert.AreEqual((L(b["guerres"]).Count, L(b["treves"]).Count, L(b["sieges"]).Count, L(b["batailles"]).Count), (a.Guerres.Count, a.Treves.Count, a.Sieges.Count, a.Batailles.Count));
            var mienne = a.Guerres.Single(g => g.Adversaire(SAVOIE) != null); Assert.AreEqual((FRANCE, SAVOIE), (mienne.Adversaire(SAVOIE), mienne.Adversaire(FRANCE))); Assert.IsNull(mienne.Cause, "une guerre déclarée en jeu n'a pas de nom"); Assert.IsNotEmpty(mienne.Texte); Assert.AreEqual(1402L, mienne.Epuisement.Annee);
            var posees = a.Guerres.Where(g => g.Identifiant < mienne.Identifiant).ToList(); Assert.AreEqual(5, posees.Count); Assert.IsTrue(posees.All(g => g.Cause != null && g.Texte != null)); var sansRaison = a.Guerres.Single(g => g.Identifiant > mienne.Identifiant); Assert.AreEqual(((string)null, (string)null), (sansRaison.Cause, sansRaison.Texte), "une guerre sans raison n'en invente pas");
            Assert.AreEqual((10434L, FRANCE, "plausible-10434-0"), (a.Sieges[0].CellId, a.Sieges[0].Assiegeant, a.Sieges[0].Defenseur));
            Assert.AreEqual((FRANCE, 1426L), (a.Treves[0].Avec("grande-1"), a.Treves[0].Fin.Annee)); Assert.IsNull(a.Treves[0].Avec(SAVOIE));
        }

        // Un allié se bat dans le camp qu'il a rejoint : il a l'ennemi de sa tête, et ne mène pas la guerre.
        [Test] public void Une_guerre_oppose_deux_camps()
        {
            const string GENES = "institution-16", BOURGOGNE = "grande-27", MILAN = "grande-10"; Dictionary<string, object> Allie(string maison, string tete) => new Dictionary<string, object> { ["maison"] = maison, ["tete"] = tete, ["depuis"] = 58d };
            Lecture<AffairesDeGuerre> Avec(params object[] allies) { var b = O(Figees["guerres"]); O(L(b["guerres"]).Single(g => (string)O(g)["defenseur"] == SAVOIE))["allies"] = allies.ToList(); return ClientAffaires.Relire(ClientProvinceTests.Ecrire(b)); }
            var lue = Avec(Allie(GENES, FRANCE), Allie(BOURGOGNE, SAVOIE)); Assert.IsTrue(lue.Presente, lue.Absence); var g = lue.Donnees.Guerres.Single(x => x.Defenseur == SAVOIE); Assert.AreEqual((FRANCE, SAVOIE, SAVOIE, (string)null), (g.Tete(GENES), g.Tete(BOURGOGNE), g.Tete(SAVOIE), g.Tete(MILAN)));
            Assert.AreEqual((SAVOIE, FRANCE, (string)null, (string)null), (g.Adversaire(GENES), g.Adversaire(BOURGOGNE), g.Adversaire(MILAN), g.Adversaire(null))); CollectionAssert.AreEqual(new[] { true, true, false, false }, new[] { FRANCE, SAVOIE, GENES, MILAN }.Select(g.Mene));
            Assert.IsTrue(g.Oppose(GENES, BOURGOGNE) && g.Oppose(SAVOIE, GENES)); Assert.IsFalse(g.Oppose(FRANCE, GENES) || g.Oppose(SAVOIE, MILAN) || g.Oppose(MILAN, null)); Assert.AreEqual(58L, g.Allies[0].Depuis);
            StringAssert.Contains("tete", Avec(Allie(GENES, MILAN)).Absence, "un allié d'un pays qui n'est pas de cette guerre"); foreach (string cle in new[] { "maison", "tete", "depuis" }) { var sans = Allie(GENES, FRANCE); sans.Remove(cle); StringAssert.Contains(cle, Avec(sans).Absence); }
        }

        [Test] public void Une_paix_blanche_se_lit_avec_l_avis_de_l_autre()
        {
            var p = LireLaPaix(); var avis = O(O(Figees["paix"])["avis"]);
            Assert.AreEqual((SAVOIE, FRANCE, 1L), (p.Maison, p.Cible, p.TreveAnnees)); Assert.IsNull(p.Refus); Assert.AreEqual((avis["accepte"], avis["total"], L(avis["raisons"]).Count), ((object)p.Accepte.Value, (object)p.Total, p.Raisons.Count)); Assert.IsTrue(p.Raisons.All(r => r.Texte.Length > 0)); CollectionAssert.AreEqual(L(avis["raisons"]).Select(r => O(r)["nom"]), p.Raisons.Select(r => r.Nom));
            var brute = O(Figees["paix"]); Assert.AreEqual((O(brute["treve_permise"])["minimum"], O(brute["treve_permise"])["maximum"]), ((object)(double)p.TreveMinimum, (object)(double)p.TreveMaximum)); Assert.AreEqual((O(brute["grain_libre_kg"])["maison"], O(brute["grain_libre_kg"])["cible"]), ((object)p.MonGrainKg, (object)p.SonGrainKg));
            Assert.Greater(p.MesTerres.Count, 0); Assert.AreEqual((L(O(brute["terres_cedables"])["maison"]).Count, L(O(brute["terres_cedables"])["cible"]).Count), (p.MesTerres.Count, p.SesTerres.Count)); Assert.IsTrue(p.SesTerres.All(t => t.Habitants > 0)); Assert.IsFalse(p.MesTerres.Any(t => t.CellId == 10433), "la capitale ne se cède pas");
        }

        [Test] public void Des_termes_s_ecrivent_comme_le_monde_les_attend()
        {
            var t = new TermesDePaix { TreveAnnees = 7 }; t.Donne.GrainKg = 12500.5; t.Recoit.Terres.Add(10322); t.Recoit.Terres.Add(10434); t.Recoit.Hommage = true; var lu = LecteurJson.LireObjet(t.EnJson); CollectionAssert.AreEquivalent(new[] { "donne", "recoit", "treve_annees" }, lu.Keys); Assert.AreEqual(7d, lu["treve_annees"]);
            foreach (string cote in new[] { "donne", "recoit" }) CollectionAssert.AreEquivalent(O(O(Figees["paix"])["termes"])[cote] is Dictionary<string, object> servie ? servie.Keys : null, O(lu[cote]).Keys);
            Assert.AreEqual((12500.5, false, 0), ((double)O(lu["donne"])["grain_kg"], (bool)O(lu["donne"])["hommage"], L(O(lu["donne"])["terres"]).Count)); CollectionAssert.AreEqual(new object[] { 10322d, 10434d }, L(O(lu["recoit"])["terres"])); Assert.AreEqual(true, O(lu["recoit"])["hommage"]);
        }

        [Test] public void Une_cle_absente_ou_fausse_refuse_la_reponse_en_la_nommant()
        {
            var brute = O(Figees["guerres"]); var paix = O(Figees["paix"]); int essais = 0;
            void Refuse(Dictionary<string, object> r, string cle) { var lu = ClientAffaires.Relire(ClientProvinceTests.Ecrire(r)); Assert.IsFalse(lu.Presente, cle + " passe sans refus"); StringAssert.Contains(cle, lu.Absence); essais++; }
            Dictionary<string, object> Avec(Dictionary<string, object> o, string cle, object valeur) => new Dictionary<string, object>(o) { [cle] = valeur };
            Dictionary<string, object> Sans(Dictionary<string, object> o, string cle) { var copie = new Dictionary<string, object>(o); copie.Remove(cle); return copie; }
            foreach (string cle in new[] { "tick", "date", "guerres", "treves", "sieges", "batailles" }) Refuse(Sans(brute, cle), cle);
            foreach (var (liste, cles) in new[] { ("guerres", new[] { "identifiant", "agresseur", "defenseur", "debut", "raison", "s_epuise_le", "allies" }), ("treves", new[] { "identifiant", "maisons", "raison", "date_de_fin" }), ("sieges", new[] { "cell_id", "assiegeant", "defenseur", "debut", "habitants", "restent" }) })
                foreach (string cle in cles) Refuse(Avec(brute, liste, new List<object> { Sans(O(L(brute[liste])[0]), cle) }), cle);
            foreach (string cle in new[] { "maison", "cible", "refus", "termes", "avis", "treve_permise", "grain_libre_kg", "terres_cedables" }) { var lu = ClientAffaires.RelireLaPaix(ClientProvinceTests.Ecrire(Sans(paix, cle))); Assert.IsFalse(lu.Presente, cle + " passe sans refus"); StringAssert.Contains(cle, lu.Absence); }
            Assert.IsTrue(essais >= 23);
        }
    }
}
