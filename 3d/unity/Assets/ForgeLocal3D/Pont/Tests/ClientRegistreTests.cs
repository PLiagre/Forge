using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/registre`, tel que le service le rend (`jeu/sim/tests/test_registre.py` prouve que cette réponse est la sienne) : une ligne par terre, par vassal et
    // par chantier, et chaque clé qui manque est nommée.
    public sealed class ClientRegistreTests
    {
        const string SAVOIE = "grande-12", FICHIER = "Assets/ForgeLocal3D/Pont/Tests/registre-savoie.json";
        static Dictionary<string, object> Brute => LecteurJson.LireObjet(File.ReadAllText(FICHIER));
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object v) => (List<object>)v;
        public static RegistreLu Lire() { var lu = ClientRegistre.Relire(File.ReadAllText(FICHIER), SAVOIE); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }

        [Test] public void Les_terres_les_vassaux_et_les_chantiers_se_lisent_un_par_ligne()
        {
            var r = Lire(); var b = Brute;
            Assert.AreEqual((L(b["terres"]).Count, L(b["vassaux"]).Count, L(b["chantiers"]).Count), (r.Terres.Count, r.Vassaux.Count, r.Chantiers.Count)); Assert.AreEqual("Savoie", r.Nom);
            var chambery = r.Terre(10433); Assert.AreEqual(("Chambéry", "vous", 2L, 0L), (chambery.Nom, chambery.Tenue, chambery.Lieux, chambery.FaimJours)); Assert.AreEqual(O(L(b["terres"])[0])["reserve_kg"], chambery.ReserveKg);
            var bourg = r.Terre(10434); Assert.AreEqual(("vassal", "Seigneur de Bourg-en-Bresse", 23L), (bourg.Tenue, bourg.Seigneur, bourg.FaimJours)); Assert.IsNull(r.Terre(1));
            Assert.AreEqual(r.Terres.Sum(t => t.Habitants), L(b["terres"]).Sum(t => (double)O(t)["habitants"])); Assert.IsTrue(r.Vassaux.All(v => v.Nom.Length > 0 && v.Lieux > 0)); Assert.IsNull(r.Vassaux[0].GrenierKg);
            Assert.IsNull(r.Chantiers[0].Arret); Assert.IsTrue(r.Chantiers[0].Part > 0 && r.Chantiers[0].Part < 1 && r.Chantiers[0].Jours > 0); Assert.AreEqual("sans grain", r.Chantiers[1].Arret); Assert.IsNull(r.Chantiers[1].Lot); CollectionAssert.AreEqual(new[] { ClientCite.FORTERESSE, "grange" }, r.Chantiers.Select(c => c.Ouvrage));
        }

        [Test] public void Une_cle_absente_ou_fausse_refuse_la_reponse_en_la_nommant()
        {
            var brute = Brute; int essais = 0;
            void Refuse(Dictionary<string, object> r, string cle) { var lu = ClientRegistre.Relire(ClientProvinceTests.Ecrire(r), SAVOIE); Assert.IsFalse(lu.Presente, cle + " passe sans refus"); StringAssert.Contains(cle, lu.Absence); essais++; }
            Dictionary<string, object> Avec(string cle, object valeur) => new Dictionary<string, object>(brute) { [cle] = valeur };
            Dictionary<string, object> Sans(Dictionary<string, object> o, string cle) { var copie = new Dictionary<string, object>(o); copie.Remove(cle); return copie; }
            foreach (string cle in brute.Keys.ToArray()) Refuse(Sans(brute, cle), cle);
            foreach (string liste in new[] { "terres", "vassaux", "chantiers" })
                foreach (string cle in O(L(brute[liste])[0]).Keys) Refuse(Avec(liste, new List<object> { Sans(O(L(brute[liste])[0]), cle) }), cle);
            Refuse(Avec("terres", new List<object> { new Dictionary<string, object>(O(L(brute["terres"])[0])) { ["tenue"] = "ami" } }), "tenue"); Refuse(Avec("chantiers", new List<object> { new Dictionary<string, object>(O(L(brute["chantiers"])[0])) { ["part"] = 1.5 } }), "part");
            Assert.IsTrue(essais >= 30); Assert.IsFalse(ClientRegistre.Relire(ClientProvinceTests.Ecrire(brute), "grande-3").Presente, "le registre d'une autre maison est lu");
        }
    }
}
