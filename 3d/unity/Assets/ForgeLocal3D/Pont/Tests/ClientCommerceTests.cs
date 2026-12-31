using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/commerce`, tel que le service le rend à la Savoie au premier jour (`jeu/sim/tests/test_carte_du_commerce.py` prouve que cette réponse est la sienne) : ce qui se lit est
    // ce qui est écrit, et une clé qui manque ou qui dit autre chose refuse la réponse en la nommant.
    public sealed class ClientCommerceTests
    {
        const string SAVOIE = "grande-12";
        static Dictionary<string, object> Brute() => LecteurJson.LireObjet(EuropeDeTest.Corps(EuropeDeTest.COMMERCE));
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object o, string cle) => (List<object>)O(o)[cle];
        static Lecture<CommerceLu> Relire(object brute, string maison = SAVOIE) => ClientCommerce.Relire(ClientProvinceTests.Ecrire(brute), maison);

        [Test] public void Le_commerce_se_lit_tel_qu_il_est_ecrit()
        {
            var b = Brute(); var lue = Relire(b); Assert.IsTrue(lue.Presente, lue.Absence); var lu = lue.Donnees; Assert.AreEqual((SAVOIE, (long)(double)b["tick"]), (lu.Maison, lu.Tick)); var terres = L(b, "terres"); var troncons = L(b, "troncons");
            Assert.AreEqual(terres.Count, lu.Terres.Count); Assert.AreEqual(596, terres.Count); int foires = 0, prix = 0; for (int i = 0; i < terres.Count; i++)
            {
                var o = O(terres[i]); var t = lu.Terres[i]; Assert.AreEqual(((long)(double)o["cell_id"], (double)o["florins"], (long)(double)o["routes"], (string)O(o["peage"])["nom"], (double)O(o["peage"])["part"], (double?)o["prix_du_grain"]), (t.CellId, t.Florins, t.Routes, t.Peage, t.PartDuPeage, t.PrixDuGrain)); Assert.AreSame(t, lu.Terre(t.CellId));
                if (o["foire"] == null) Assert.IsNull(t.Foire); else { foires++; Assert.AreEqual(((double)O(o["foire"])["x_m"], (double)O(o["foire"])["y_m"]), (t.Foire.Value.X, t.Foire.Value.Y)); } if (t.PrixDuGrain != null) prix++;
            }
            Assert.Greater(foires, 5); Assert.Greater(prix, 100); Assert.IsNull(lu.Terre(-7), "une terre que le monde ne sert pas"); Assert.AreEqual(troncons.Count, lu.Troncons.Count);
            for (int i = 0; i < troncons.Count; i++)
            {
                var o = O(troncons[i]); var t = lu.Troncons[i]; Assert.AreEqual(((long)(double)o["de"], (long)(double)o["a"], (bool)o["mer"], (double)o["florins"], (long)(double)o["routes"], (bool)o["chez_vous"]), (t.De, t.A, t.Mer, t.Florins, t.Routes, t.ChezVous));
                CollectionAssert.AreEqual(L(o, "points").Select(p => ((double)O(p)["x_m"], (double)O(p)["y_m"])), t.Points.Select(p => (p.X, p.Y)));
            }
            Assert.Greater(lu.Troncons.Count(t => t.Mer && t.Points.Count > 2), 3, "aucune ligne de mer ne tourne"); Assert.IsTrue(lu.Troncons.Any(t => t.ChezVous) && lu.Troncons.Any(t => !t.ChezVous), "échantillon vide : toutes les routes paient, ou aucune");
        }

        [Test] public void Une_cle_absente_refuse_la_reponse_en_la_nommant()
        {
            var b = Brute(); foreach (string liste in new[] { "terres", "troncons" }) { var l = L(b, liste); b[liste] = liste == "terres" ? l.Where(x => O(x)["foire"] != null).Take(2).ToList() : l.Take(2).ToList(); }
            Assert.IsTrue(Relire(b).Presente, Relire(b).Absence); int essais = 0;
            foreach (var objet in Objets(b).ToList()) foreach (var paire in objet.ToList()) { objet.Remove(paire.Key); string dite = Relire(b).Absence; Assert.IsNotNull(dite, paire.Key + " passe sans refus"); StringAssert.StartsWith("commerce : ", dite); StringAssert.Contains(paire.Key, dite); objet[paire.Key] = paire.Value; essais++; }
            Assert.Greater(essais, 40); Assert.IsTrue(Relire(b).Presente);
        }
        static IEnumerable<Dictionary<string, object>> Objets(object v) => v is Dictionary<string, object> o ? new[] { o }.Concat(o.Values.SelectMany(Objets)) : v is List<object> l ? l.SelectMany(Objets) : Enumerable.Empty<Dictionary<string, object>>();

        [Test] public void Une_valeur_impossible_se_refuse()
        {
            void Refuse(string dit, Action<Dictionary<string, object>> changer) { var b = Brute(); changer(b); var lue = Relire(b); Assert.IsFalse(lue.Presente, dit + " passe sans refus"); StringAssert.Contains(dit, lue.Absence); }
            Dictionary<string, object> Terre(Dictionary<string, object> b, int i = 0) => O(L(b, "terres")[i]); Dictionary<string, object> Troncon(Dictionary<string, object> b) => O(L(b, "troncons")[0]);
            Refuse("maison", b => b["maison"] = "grande-3"); Refuse("maison", b => b["maison"] = null); Refuse("terres", b => L(b, "terres").Clear()); Refuse("cell_id", b => Terre(b, 1)["cell_id"] = Terre(b)["cell_id"]); Refuse("florins", b => Terre(b)["florins"] = -1d); Refuse("prix_du_grain", b => Terre(b)["prix_du_grain"] = -2d);
            Refuse("part", b => O(Terre(b)["peage"])["part"] = 1.5); Refuse("nom", b => O(Terre(b)["peage"])["nom"] = ""); Refuse("mer", b => Troncon(b)["mer"] = "oui"); Refuse("routes", b => Troncon(b)["routes"] = 0d); Refuse("points", b => L(Troncon(b), "points").RemoveRange(1, L(Troncon(b), "points").Count - 1));
            // Contre-épreuve : sans maison, le monde sert la même carte, et aucune route n'y paie.
            var sans = Brute(); sans["maison"] = null; Assert.IsTrue(Relire(sans, null).Presente, Relire(sans, null).Absence); var vide = Brute(); L(vide, "troncons").Clear(); Assert.IsEmpty(Relire(vide).Donnees.Troncons, "un jour où aucun marchand ne part se lit");
        }
    }
}
