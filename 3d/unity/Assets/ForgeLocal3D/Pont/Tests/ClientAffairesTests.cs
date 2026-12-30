using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/guerres` et `/guerres/paix`, tels que le service les rend (`jeu/sim/tests/test_partie_servie.py` prouve que ces réponses sont les siennes) : les
    // guerres et leur cause, les sièges, les trêves, les paix proposées, et chaque clé qui manque est nommée.
    public sealed class ClientAffairesTests
    {
        const string SAVOIE = "grande-12", FRANCE = "grande-3";
        static Dictionary<string, object> Figees => LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/partie-savoie.json"));
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object v) => (List<object>)v;
        public static AffairesDeGuerre Lire() { var lu = ClientAffaires.Relire(ClientProvinceTests.Ecrire(Figees["guerres"])); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }
        public static DevisDePaix LireLaPaix() { var lu = ClientAffaires.RelireLaPaix(ClientProvinceTests.Ecrire(Figees["paix"])); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }

        [Test] public void Les_guerres_les_sieges_les_treves_et_les_offres_se_lisent()
        {
            var a = Lire(); var b = O(Figees["guerres"]);
            Assert.AreEqual((L(b["guerres"]).Count, L(b["treves"]).Count, L(b["sieges"]).Count, L(b["propositions"]).Count, L(b["batailles"]).Count), (a.Guerres.Count, a.Treves.Count, a.Sieges.Count, a.Propositions.Count, a.Batailles.Count));
            var mienne = a.Guerres.Single(g => g.Adversaire(SAVOIE) != null); Assert.AreEqual((FRANCE, SAVOIE), (mienne.Adversaire(SAVOIE), mienne.Adversaire(FRANCE))); Assert.IsNull(mienne.Cause, "une guerre déclarée en jeu n'a pas de nom"); Assert.IsNotEmpty(mienne.Texte); Assert.AreEqual(1402L, mienne.Epuisement.Annee);
            Assert.IsTrue(a.Guerres.Where(g => g != mienne).All(g => g.Cause != null && g.Texte != null));
            Assert.AreEqual((10434L, FRANCE, "plausible-10434-0"), (a.Sieges[0].CellId, a.Sieges[0].Assiegeant, a.Sieges[0].Defenseur));
            var offre = a.Propositions[0]; Assert.IsTrue(offre.EnAttente); Assert.AreEqual((FRANCE, SAVOIE, 30000d, 5L), (offre.De, offre.A, offre.Donne.GrainKg, offre.TreveAnnees)); Assert.IsTrue(offre.Recoit.Vide); Assert.IsFalse(offre.Donne.Vide);
            Assert.AreEqual((FRANCE, 1426L), (a.Treves[0].Avec("grande-1"), a.Treves[0].Fin.Annee)); Assert.IsNull(a.Treves[0].Avec(SAVOIE));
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
            foreach (string cle in new[] { "tick", "date", "guerres", "treves", "sieges", "propositions", "batailles" }) Refuse(Sans(brute, cle), cle);
            foreach (var (liste, cles) in new[] { ("guerres", new[] { "identifiant", "agresseur", "defenseur", "debut", "raison", "s_epuise_le" }), ("treves", new[] { "identifiant", "maisons", "raison", "date_de_fin" }), ("sieges", new[] { "cell_id", "assiegeant", "defenseur", "debut", "habitants", "restent" }), ("propositions", new[] { "identifiant", "guerre", "tick", "de", "a", "etat", "termes" }) })
                foreach (string cle in cles) Refuse(Avec(brute, liste, new List<object> { Sans(O(L(brute[liste])[0]), cle) }), cle);
            Refuse(Avec(brute, "propositions", new List<object> { Avec(O(L(brute["propositions"])[0]), "etat", "perdue") }), "etat");
            foreach (string cle in new[] { "maison", "cible", "refus", "termes", "avis", "treve_permise", "grain_libre_kg", "terres_cedables" }) { var lu = ClientAffaires.RelireLaPaix(ClientProvinceTests.Ecrire(Sans(paix, cle))); Assert.IsFalse(lu.Presente, cle + " passe sans refus"); StringAssert.Contains(cle, lu.Absence); }
            Assert.IsTrue(essais >= 29);
        }
    }
}
