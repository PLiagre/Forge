using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests {
    // `/armes` relevé du vrai service (`armes.json`) : le client relit chaque écu tel que servi, ou nomme la faute. Chaque faute est mise à la main dans ce corps.
    public sealed class ClientArmesTests {
        private static string Corps => EuropeDeTest.Corps("armes.json");
        private static string Muter(string ancien, string nouveau) { string corps = Corps; int i = corps.IndexOf(ancien, StringComparison.Ordinal); Assert.IsTrue(i >= 0, "motif absent : " + ancien); return corps.Substring(0, i) + nouveau + corps.Substring(i + ancien.Length); }
        private static Dictionary<string, object> Objet(object o) => (Dictionary<string, object>)o;
        private static List<object> Liste(object o) => (List<object>)o;

        // Rend le nombre de pièces comparées, quartiers et petit écu compris.
        private static int Comparer(Dictionary<string, object> brut, EcuLu lu, string ou) {
            Assert.AreEqual((brut["partition"], brut["nombre"]), ((object)lu.Partition, (object)(double)lu.Nombre), ou); CollectionAssert.AreEqual(Liste(brut["emaux"]), lu.Emaux, ou);
            var pieces = Liste(brut["pieces"]).Select(Objet).ToArray(); Assert.AreEqual(pieces.Length, lu.Pieces.Count, ou); int vues = pieces.Length;
            for (int k = 0; k < pieces.Length; k++) {
                var (s, p) = (pieces[k], lu.Pieces[k]); Assert.AreEqual((s["piece"], s["nombre"], s["place"], s["contourne"]), ((object)p.Nature, (object)(double)p.Nombre, (object)p.Place, (object)p.Contournee), ou + ", pièce " + k); CollectionAssert.AreEqual(Liste(s["emaux"]), p.Emaux, ou + ", pièce " + k);
            }
            var quartiers = Liste(brut["quartiers"]).Select(Objet).ToArray(); Assert.AreEqual(quartiers.Length, lu.Quartiers.Count, ou); for (int k = 0; k < quartiers.Length; k++) vues += Comparer(quartiers[k], lu.Quartiers[k], ou + ", quartier " + k);
            Assert.AreEqual(brut["sur_le_tout"] == null, lu.SurLeTout == null, ou + ", sur le tout"); return lu.SurLeTout == null ? vues : vues + Comparer(Objet(brut["sur_le_tout"]), lu.SurLeTout, ou + ", sur le tout");
        }

        private static IEnumerable<PieceDArmes> Toutes(ArmesLues lues) => lues.Toutes.SelectMany(a => a.Ecu.Pieces.Concat(a.Ecu.Quartiers.SelectMany(q => q.Pieces)));

        [Test] public void Les_armes_se_lisent_telles_que_servies() {
            var brutes = Liste(LecteurJson.LireObjet(Corps)["armes"]).Select(Objet).ToArray(); var l = ClientArmes.Relire(Corps); Assert.IsTrue(l.Presente && l.Absence == null, l.Absence); ArmesLues lues = l.Donnees; int pieces = 0; Assert.AreEqual(brutes.Length, lues.Toutes.Count);
            for (int k = 0; k < brutes.Length; k++) { ArmesDUnPays a = lues.Toutes[k]; Assert.AreEqual((brutes[k]["pays"], brutes[k]["blason"]), ((object)a.Pays, (object)a.Blason)); Assert.AreSame(a, lues.De(a.Pays)); pieces += Comparer(Objet(brutes[k]["ecu"]), a.Ecu, a.Pays); }
            Assert.Greater(pieces, 80, "échantillon vide"); Assert.IsTrue(lues.Toutes.Any(a => a.Ecu.SurLeTout != null) && lues.Toutes.Any(a => a.Ecu.Quartiers.Count > 0) && Toutes(lues).Any(p => p.Contournee), "échantillon vide : ni petit écu, ni quartiers, ni meuble contourné");
        }

        // Un pays dont on ignore les armes n'en a pas : la vue lui laisse un écu uni.
        [Test] public void Un_pays_sans_armes_connues_n_en_a_pas() { ArmesLues lues = ClientArmes.Relire(Corps).Donnees; foreach (string pays in new[] { "un pays inconnu", "", null }) Assert.IsNull(lues.De(pays)); }

        [TestCase("armes", "armes")] [TestCase("pays", "armes[0].pays")] [TestCase("blason", "armes[0].blason")] [TestCase("ecu", "armes[0].ecu")] [TestCase("partition", "armes[0].ecu.partition")] [TestCase("emaux", "armes[0].ecu.emaux")] [TestCase("nombre", "armes[0].ecu.nombre")]
        [TestCase("pieces", "armes[0].ecu.pieces")] [TestCase("quartiers", "armes[0].ecu.quartiers")] [TestCase("piece", "armes[0].ecu.quartiers[0].pieces[0].piece")] [TestCase("place", "armes[0].ecu.quartiers[0].pieces[0].place")] [TestCase("contourne", "armes[0].ecu.quartiers[0].pieces[0].contourne")]
        public void Une_cle_absente_refuse_la_reponse_et_nomme_son_chemin(string cle, string chemin) => Refuse(Muter("\"" + cle + "\":", "\"" + cle + "_\":"), "clé absente : " + chemin);

        // Un mot que la vue ne sait pas dessiner, un écu qui n'a pas les émaux ou les quartiers de sa partition, un pays qui a deux fiches.
        [Test] public void Des_armes_mal_servies_sont_refusees_et_la_cle_est_nommee() {
            string premier = ClientArmes.Relire(Corps).Donnees.Toutes[0].Pays, second = ClientArmes.Relire(Corps).Donnees.Toutes[1].Pays; const string QUARTIER = "armes[0].ecu.quartiers[0]";
            foreach (var (ancien, nouveau, dit) in new[] {
                ("\"partition\":\"ecartele\"", "\"partition\":\"tranche\"", "armes[0].ecu.partition"), ("\"emaux\":[\"azur\"]", "\"emaux\":[\"bleu\"]", QUARTIER + ".emaux"), ("\"emaux\":[\"azur\"]", "\"emaux\":[\"azur\",\"or\"]", "1 émaux pour cette partition"), ("\"emaux\":[\"azur\"]", "\"emaux\":[]", "1 émaux pour cette partition"),
                ("\"emaux\":[\"or\"],\"nombre\":1,\"piece\"", "\"emaux\":[],\"nombre\":1,\"piece\"", QUARTIER + ".pieces[0].emaux"), ("\"piece\":\"fleur_de_lis\"", "\"piece\":\"licorne\"", QUARTIER + ".pieces[0].piece"), ("\"place\":\"seme\"", "\"place\":\"ailleurs\"", QUARTIER + ".pieces[0].place"),
                ("\"contourne\":false", "\"contourne\":0", QUARTIER + ".pieces[0].contourne"), ("\"partition\":\"ecartele\"", "\"partition\":\"plein\"", "armes[0].ecu"), ("\"armes\":[{", "\"armes\":[3,{", "armes[0]"), ("\"pays\":\"" + second + "\"", "\"pays\":\"" + premier + "\"", "un pays qui n'a qu'une fiche"),
            }) Refuse(Muter(ancien, nouveau), dit);
        }
        private static void Refuse(string corps, string dit) {
            var l = ClientArmes.Relire(corps); Assert.IsTrue(!l.Presente && l.Donnees == null && !string.IsNullOrEmpty(l.Absence), dit + " : lu malgré la faute"); StringAssert.StartsWith("armes : ", l.Absence); StringAssert.Contains(dit, l.Absence);
        }
    }
}
