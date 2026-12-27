using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/evenement`, tel que le service le rend (`jeu/sim/tests/test_partie_servie.py` prouve que cette réponse est la sienne) : ce qu'il y a à trancher, ses
    // choix et leurs effets, et chaque clé qui manque est nommée.
    public sealed class ClientEvenementTests
    {
        const string SAVOIE = "grande-12";
        static Dictionary<string, object> Brute => O(LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/partie-savoie.json"))["evenement"]);
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object v) => (List<object>)v;
        public static EvenementLu Lire() { var lu = ClientEvenement.Relire(ClientProvinceTests.Ecrire(Brute), SAVOIE); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }

        [Test] public void Un_evenement_se_lit_avec_ses_choix_et_leurs_effets()
        {
            var lu = Lire(); var e = lu.Ouvert; Assert.AreEqual(("famine", "La famine dure", "laisser_faire", 90L), (e.Id, e.Nom, e.ParDefaut, e.FermeAuTick)); Assert.AreEqual((10433L, 0L), (e.Lieux[0].CellId, e.Lieux[0].Rang));
            CollectionAssert.AreEqual(new[] { "ouvrir_les_greniers", "lever_une_taxe_de_disette", "laisser_faire" }, e.Choix.Select(c => c.Id));
            Assert.AreEqual((250000d, 1d), (e.Choix[0].GrenierKg.Value, e.Choix[0].Jauges["concorde"])); Assert.IsNull(e.Choix[1].GrenierKg); Assert.IsTrue(e.Choix.All(c => c.Refus == null));
            var taxe = e.Choix[1].Effets.Single(); Assert.AreEqual(("Prélèvement", .25, 90L), (taxe.Grandeur, taxe.Valeur, taxe.Jours.Value));
            var brute = Brute; brute["evenement"] = null; var rien = ClientEvenement.Relire(ClientProvinceTests.Ecrire(brute), SAVOIE); Assert.IsTrue(rien.Presente, rien.Absence); Assert.IsNull(rien.Donnees.Ouvert);
        }

        [Test] public void Une_cle_absente_refuse_la_reponse_en_la_nommant()
        {
            var brute = Brute; int essais = 0; var evenement = O(brute["evenement"]); var choix = O(L(evenement["choix"])[1]); var effet = O(L(choix["modificateurs"])[0]);
            void Refuse(Dictionary<string, object> r, string cle) { var lu = ClientEvenement.Relire(ClientProvinceTests.Ecrire(r), SAVOIE); Assert.IsFalse(lu.Presente, cle + " passe sans refus"); StringAssert.Contains(cle, lu.Absence); essais++; }
            Dictionary<string, object> Avec(Dictionary<string, object> o, string cle, object valeur) => new Dictionary<string, object>(o) { [cle] = valeur };
            Dictionary<string, object> Sans(Dictionary<string, object> o, string cle) { var copie = new Dictionary<string, object>(o); copie.Remove(cle); return copie; }
            Dictionary<string, object> Choix(Dictionary<string, object> c) => Avec(brute, "evenement", Avec(evenement, "choix", new List<object> { c }));
            foreach (string cle in brute.Keys.ToArray()) Refuse(Sans(brute, cle), cle);
            foreach (string cle in evenement.Keys) Refuse(Avec(brute, "evenement", Sans(evenement, cle)), cle);
            foreach (string cle in choix.Keys) Refuse(Choix(Sans(choix, cle)), cle);
            foreach (string cle in effet.Keys.Where(k => k != "grandeur")) Refuse(Choix(Avec(choix, "modificateurs", new List<object> { Sans(effet, cle) })), cle);
            Refuse(Avec(brute, "evenement", Avec(evenement, "choix", new List<object>())), "choix"); Refuse(Avec(brute, "evenement", Avec(evenement, "lieux", new List<object> { 3d })), "lieux");
            Assert.IsTrue(essais >= 25); Assert.IsFalse(ClientEvenement.Relire(ClientProvinceTests.Ecrire(brute), "grande-3").Presente, "l'événement d'une autre maison est lu");
        }
    }
}
