using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/cite/metiers`, tel que le service le rend (`jeu/sim/tests/test_metiers.py` prouve que cette réponse est la sienne) : chaque champ se
    // lit, et chaque clé qui manque est nommée.
    public sealed class ClientMetiersTests
    {
        static string Reponse => File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/metiers-chambery.json");
        static Dictionary<string, object> Brute => LecteurJson.LireObjet(Reponse);
        static Dictionary<string, object>[] Objets(object v) => ((List<object>)v).Cast<Dictionary<string, object>>().ToArray();
        static double N(Dictionary<string, object> o, string cle) => (double)o[cle];

        [Test]
        public void La_ville_au_travail_se_lit_en_entier()
        {
            var l = ClientMetiers.Relire(Reponse); Assert.IsTrue(l.Presente, l.Absence); var m = l.Donnees; var b = Brute;
            Assert.AreEqual((N(b, "cell_id"), N(b, "habitants"), N(b, "foyers"), N(b, "tick")), ((double)m.CellId, (double)m.Habitants, (double)m.Foyers, (double)m.Tick)); Assert.AreEqual(("Chambéry", 1400L), (m.Nom, m.Date.Annee));
            CollectionAssert.AreEqual(Objets(b["metiers"]).Select(o => (o["metier"], o["nom"], o["usage"], o["atelier"], o["arret"], o["arret_matiere"], o["produit"], N(o, "ateliers"), N(o, "foyers"), N(o, "personnes"), N(o, "bras"), N(o, "ouverts"))),
                m.Metiers.Select(o => ((object)o.Metier, (object)o.Nom, (object)o.Usage, (object)o.Atelier, (object)o.Arret, (object)o.ArretMatiere, (object)o.Produit, (double)o.Ateliers, (double)o.Foyers, (double)o.Personnes, (double)o.Bras, (double)o.Ouverts)));
            CollectionAssert.AreEqual(Objets(b["ateliers"]).Select(o => (o["usage"], o["metier"], o["commun"], o["arret"], o["lot"] ?? -1.0, N(o, "foyers"), N(o, "renfort"), N(o, "bras"), o["ouvert"], N(o, "fait_kg"), N(o, "plein_kg"))),
                m.Ateliers.Select(o => ((object)o.Usage, (object)o.Metier, (object)o.Commun, (object)o.Arret, (object)(double)o.Lot, (double)o.Foyers, (double)o.Renfort, (double)o.Bras, (object)o.Ouvert, o.FaitKg, o.PleinKg)));
            CollectionAssert.AreEqual(Objets(b["boutiques"]).Select(o => (N(o, "lot"), N(o, "foyers"), o["ouverte"])), m.Boutiques.Select(o => ((double)o.Lot, (double)o.Foyers, (object)o.Ouverte)));
            CollectionAssert.AreEqual(Objets(b["logis"]).Select(o => (N(o, "lot"), N(o, "foyers"), N(o, "malades"), o["usage"], N(o, "niveau"))), m.Logis.Select(o => ((double)o.Lot, (double)o.Foyers, (double)o.Malades, (object)o.Usage, (double)o.Niveau))); Assert.IsTrue(m.Logis.Any(o => o.Malades > 0) && m.Logis.Any(o => o.Malades == 0));
            CollectionAssert.AreEqual(Objets(b["biens"]).Select(o => (o["bien"], o["nom"], o["dit"], N(o, "stock_kg"), N(o, "garde_kg"), N(o, "besoin_kg_par_jour"), o["couverture"] ?? -1.0, ((List<object>)o["effets"]).Count)), m.Biens.Select(o => ((object)o.Bien, (object)o.Nom, (object)o.Dit, o.StockKg, o.GardeKg, o.BesoinKgParJour, (object)o.Couverture, o.Effets.Count)));
            CollectionAssert.AreEqual(Objets(b["matieres"]).Select(o => (o["matiere"], o["nom"], o["dit"], N(o, "stock_kg"), N(o, "tire_kg"))), m.Matieres.Select(o => ((object)o.Matiere, (object)o.Nom, (object)o.Dit, o.StockKg, o.TireKg)));
            // Un échantillon vide ne prouverait rien : la ville a des ateliers ouverts et fermés, des biens servis, un four et un moulin communs.
            Assert.IsTrue(m.Ateliers.Any(a => a.Ouvert && a.FaitKg > 0) && m.Ateliers.Any(a => !a.Ouvert && a.Arret != null) && m.Ateliers.Any(a => a.Commun != null) && m.Biens.Any(x => x.Couverture >= 0 && x.Effets.Count > 0) && m.Biens.Any(x => x.Couverture < 0));
        }

        [Test]
        public void Le_mois_et_la_table_se_lisent_au_kilo_pres()
        {
            var m = ClientMetiers.Relire(Reponse).Donnees; var flux = (Dictionary<string, object>)Brute["flux_30j"]; CollectionAssert.AreEquivalent(flux.Keys, m.Flux.Keys);
            foreach (var poste in flux) CollectionAssert.AreEquivalent(((Dictionary<string, object>)poste.Value).Select(b => (b.Key, (double)b.Value)), m.Flux[poste.Key].Select(b => (b.Key, b.Value)), poste.Key);
            Assert.Greater(m.Flux["fait"]["pain"], 0); var v = (Dictionary<string, object>)Brute["vivres"];
            Assert.IsTrue(m.Vivres.Habite); Assert.AreEqual((N(v, "ration_kg"), N(v, "reserve_jours"), N(v, "dette_jours"), N(v, "faim_jours")), (m.Vivres.RationKg, m.Vivres.ReserveJours, m.Vivres.DetteJours, (double)m.Vivres.FaimJours)); Assert.Greater(m.Vivres.ReserveJours, 1);
        }

        [Test]
        public void Une_cle_qui_manque_est_nommee()
        {
            foreach (string cle in Brute.Keys) { var l = ClientMetiers.Relire(Reponse.Replace("\"" + cle + "\":", "\"" + cle + "_\":")); Assert.IsFalse(l.Presente, cle); StringAssert.Contains(cle, l.Absence); }
            foreach (string cle in new[] { "ouvert", "fait_kg", "ouverte", "niveau", "couverture", "tire_kg", "ration_kg", "reserve_jours", "faim_jours", "renfort", "malades" }) StringAssert.Contains(cle, ClientMetiers.Relire(Reponse.Replace("\"" + cle + "\":", "\"" + cle + "_\":")).Absence ?? "", cle);
            // Les foyers prêtés sont de ceux qui y travaillent ; un atelier est à un lot ou dans un commun : jamais nulle part, jamais aux deux.
            StringAssert.Contains("renfort", ClientMetiers.Relire(Reponse.Replace("\"renfort\":0", "\"renfort\":99")).Absence);
            StringAssert.Contains("un lot ou un commun", ClientMetiers.Relire(Reponse.Replace("\"commun\":\"Moulin de la Leysse\"", "\"commun\":null")).Absence); StringAssert.Contains("métiers", ClientMetiers.Relire("[1").Absence);
        }

        // Un bourg vide n'a ni réserve ni dette : le service le dit par un rien, jamais par zéro jour.
        [Test]
        public void Un_bourg_vide_n_a_pas_de_table()
        {
            var v = (Dictionary<string, object>)Brute["vivres"]; string plein = "\"dette_jours\":" + ((double)v["dette_jours"]).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture), reserve = "\"reserve_jours\":" + ((double)v["reserve_jours"]).ToString("R", System.Globalization.CultureInfo.InvariantCulture);
            StringAssert.Contains(plein, Reponse); StringAssert.Contains(reserve, Reponse); var l = ClientMetiers.Relire(Reponse.Replace(plein, "\"dette_jours\":null").Replace(reserve, "\"reserve_jours\":null")); Assert.IsTrue(l.Presente, l.Absence); Assert.IsFalse(l.Donnees.Vivres.Habite);
        }
    }
}
