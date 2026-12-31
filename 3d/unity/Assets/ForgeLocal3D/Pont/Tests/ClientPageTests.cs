using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/page` et `/decisions`, telles que le service les rend (`jeu/sim/tests/test_partie_servie.py` prouve que ces réponses sont les siennes) : ce qui se lit est ce qui est
    // écrit, et une clé qui manque ou qui dit autre chose refuse la réponse en la nommant.
    public sealed class ClientPageTests
    {
        const string SAVOIE = "grande-12", MILAN = "grande-10", MOUDON = "plausible-10445-5", BONNE = "personne-bonne-savoie";
        static readonly string[] PAGES = { PageServie.AFFAIRES, PageServie.BANDEAU, PageServie.COMMERCE, PageServie.CONSEIL, PageServie.DETTES, PageServie.EGLISE, PageServie.EMPIRE, PageServie.FAMILLE, PageServie.INTRIGUE, PageServie.INTRIGUER, PageServie.LOIS, PageServie.MISSIONS, PageServie.ORDRES, PageServie.PAYS, PageServie.PAYS_DU_MONDE, PageServie.PERSONNE, PageServie.TRESOR, PageServie.VASSAL, PageServie.VASSAUX };
        static string Sujet(string page) => page == PageServie.PAYS || page == PageServie.INTRIGUER ? MILAN : page == PageServie.VASSAL ? MOUDON : page == PageServie.PERSONNE ? BONNE : null;
        static Dictionary<string, object> Brute(string cle) => O(LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/partie-savoie.json"))[cle]);
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object o, string cle) => (List<object>)O(o)[cle];
        static Lecture<PageServie> Relire(object brute, string page) => ClientPage.Relire(ClientProvinceTests.Ecrire(brute), SAVOIE, page, Sujet(page));
        static Lecture<DecisionsLues> Relire(object brute) => ClientPage.RelireDecisions(ClientProvinceTests.Ecrire(brute), SAVOIE);

        [TestCaseSource(nameof(PAGES))] public void Une_page_se_lit_telle_qu_elle_est_ecrite(string nom)
        {
            var b = Brute("page_" + nom); var lue = Relire(b, nom); Assert.IsTrue(lue.Presente, lue.Absence); var p = lue.Donnees; Assert.AreEqual(((string)b["titre"], (string)b["icone"], (string)b["ecu"], Sujet(nom), 60L), (p.Titre, p.Icone, p.Ecu, p.Sujet, p.Tick));
            var sections = L(b, "sections"); Assert.AreEqual(sections.Count, p.Sections.Count); for (int s = 0; s < sections.Count; s++)
            {
                var ecrite = O(sections[s]); var section = p.Sections[s]; Assert.AreEqual((string)ecrite["titre"], section.Titre); Memes(L(ecrite, "gestes"), section.Gestes); var rangees = L(ecrite, "rangees"); Assert.AreEqual(rangees.Count, section.Rangees.Count);
                for (int r = 0; r < rangees.Count; r++)
                {
                    var o = O(rangees[r]); var rangee = section.Rangees[r]; Assert.AreEqual(((string)o["cle"], (string)o["nom"], (string)o["icone"], (string)o["ecu"], (bool)o["choisie"], (double?)o["part"]), (rangee.Cle, rangee.Nom, rangee.Icone, rangee.Ecu, rangee.Choisie, rangee.Part)); CollectionAssert.AreEqual(L(o, "cases").Select(c => (string)O(c)["texte"]), rangee.Cases.Select(c => c.Texte));
                    Assert.AreEqual((string)O(o["bulle"])["titre"], rangee.Bulle.Titre); CollectionAssert.AreEqual(L(o["bulle"], "lignes").Select(l => (string)O(l)["valeur"]), rangee.Bulle.Lignes.Select(l => l.Valeur)); Memes(L(o, "gestes"), rangee.Gestes); if (o["agir"] != null) Memes(new List<object> { o["agir"] }, new List<GesteServi> { rangee.Agir }); else Assert.IsNull(rangee.Agir); Assert.AreEqual(o["vers"] == null ? null : (string)O(o["vers"])["quoi"], rangee.Vers?.Quoi);
                    if (o["place"] == null) { Assert.IsNull(rangee.Place); continue; } var place = O(o["place"]); Assert.AreEqual(((double)place["colonne"], (double)place["ligne"]), ((double)rangee.Place.Colonne, (double)rangee.Place.Ligne)); CollectionAssert.AreEqual(L(place, "apres"), rangee.Place.Apres);
                }
            }
            void Memes(List<object> ecrits, List<GesteServi> lus) { Assert.AreEqual(ecrits.Count, lus.Count); for (int i = 0; i < ecrits.Count; i++) { var g = O(ecrits[i]); Assert.AreEqual(((string)g["nom"], (string)g["libelle"], (string)g["refus"], (string)g["intention"], (bool)g["engage"]), (lus[i].Nom, lus[i].Libelle, lus[i].Refus, lus[i].Intention, lus[i].Engage)); } }
        }

        [Test] public void Une_page_se_lit_avec_ses_tons_ses_formes_et_ses_destinations()
        {
            var tresor = Relire(Brute("page_tresor"), PageServie.TRESOR).Donnees; CollectionAssert.AreEqual(new[] { FormeServie.Mesure, FormeServie.Liste, FormeServie.Reglage, FormeServie.Reglage }, tresor.Sections.Select(s => s.Forme)); Assert.AreEqual("Impôt : lourd", tresor.Rangee("lourd").Agir.Nom); Assert.IsTrue(tresor.Rangee("coutume").Choisie); Assert.IsNull(tresor.Rangee("inconnue"));
            var milan = Relire(Brute("page_pays"), PageServie.PAYS).Donnees; Assert.AreEqual(TonServi.Mauvais, milan.Rangee("opinion").Ton); Assert.AreEqual((Destination.TERRE, "10466"), (milan.Sections[0].Gestes.Last().Vers.Ou, milan.Sections[0].Gestes.Last().Vers.Quoi)); Assert.IsTrue(milan.Sections[0].Gestes.Single(g => g.Engage).Intention.Contains("declarer_guerre"));
            // L'arbre des missions : chaque rangée y a sa place, une mission ouverte mène là où elle se joue, une autre dit ce qui l'attend.
            var missions = Relire(Brute("page_missions"), PageServie.MISSIONS).Donnees; CollectionAssert.AreEqual(new[] { FormeServie.Mesure, FormeServie.Arbre }, missions.Sections.Select(s => s.Forme)); var arbre = missions.Sections[1].Rangees; Assert.IsTrue(arbre.Count > 10 && arbre.All(r => r.Place != null)); Assert.AreEqual((Destination.TERRE, "10434"), (missions.Rangee("geneve").Vers.Ou, missions.Rangee("geneve").Vers.Quoi)); Assert.IsNull(missions.Rangee("geneve").Agir); CollectionAssert.AreEqual(new[] { "empereur" }, missions.Rangee("duche").Place.Apres); StringAssert.StartsWith("il faut d'abord", missions.Rangee("duche").Agir.Refus);
            var affaires = Relire(Brute("page_affaires"), PageServie.AFFAIRES).Donnees; Assert.AreEqual((Destination.DECISION, "offre:0"), (affaires.Rangee("offre:0").Vers.Ou, affaires.Rangee("offre:0").Vers.Quoi)); Assert.AreEqual((Destination.PAIX, "grande-3"), (affaires.Rangee("guerre:90").Gestes[0].Vers.Ou, affaires.Rangee("guerre:90").Gestes[0].Vers.Quoi));
        }

        [Test] public void Les_decisions_se_lisent_la_plus_pressee_devant()
        {
            var b = Brute("decisions"); var lues = Relire(b); Assert.IsTrue(lues.Presente, lues.Absence); var d = lues.Donnees.Decisions; CollectionAssert.AreEqual(L(b, "decisions").Select(x => (string)O(x)["cle"]), d.Select(x => x.Cle)); CollectionAssert.IsOrdered(d.Select(x => x.Jours)); Assert.AreEqual(12, d.Count);
            var famine = lues.Donnees.De("evenement:famine:60"); Assert.AreEqual(("La famine dure", "Laisser faire", 3), (famine.Titre, famine.Sinon, famine.Choix.Count)); Assert.AreEqual(("BarreDuPays/concorde", "+1", TonServi.Bon), (famine.Choix[0].Cases[1].Icone, famine.Choix[0].Cases[1].Texte, famine.Choix[0].Cases[1].Ton)); Assert.IsNull(lues.Donnees.De("offre:0").Sinon); Assert.IsNull(lues.Donnees.De("inconnue"));
            ((List<object>)b["decisions"]).Clear(); Assert.IsEmpty(Relire(b).Donnees.Decisions, "un jour sans rien à trancher se lit");
        }

        // Chaque clé de chaque objet, ôtée à son tour.
        [TestCase("page_pays")] [TestCase("page_affaires")] [TestCase("page_tresor")] [TestCase("page_commerce")] [TestCase("page_dettes")] [TestCase("page_missions")] [TestCase("page_vassaux")] [TestCase("page_vassal")] [TestCase("page_ordres")] [TestCase("page_lois")] [TestCase("page_conseil")] [TestCase("page_famille")] [TestCase("page_personne")] [TestCase("page_intrigue")] [TestCase("page_intriguer")] [TestCase("page_empire")] [TestCase("page_eglise")] [TestCase("decisions")] public void Une_cle_absente_refuse_la_reponse_en_la_nommant(string cle)
        {
            var brute = Brute(cle); int essais = 0; string Absence() => cle == "decisions" ? Relire(brute).Absence : Relire(brute, cle.Substring("page_".Length)).Absence; Assert.IsNull(Absence());
            foreach (var objet in Objets(brute).ToList()) foreach (var paire in objet.ToList()) { objet.Remove(paire.Key); string dite = Absence(); Assert.IsNotNull(dite, paire.Key + " passe sans refus"); StringAssert.Contains(paire.Key, dite); objet[paire.Key] = paire.Value; essais++; } Assert.IsNull(Absence()); Assert.Greater(essais, 100);
        }
        static IEnumerable<Dictionary<string, object>> Objets(object v) => v is Dictionary<string, object> o ? new[] { o }.Concat(o.Values.SelectMany(Objets)) : v is List<object> l ? l.SelectMany(Objets) : Enumerable.Empty<Dictionary<string, object>>();

        [Test] public void Une_valeur_hors_de_son_vocabulaire_se_refuse()
        {
            void Refuse(string page, string dit, Action<Dictionary<string, object>> changer) { var b = Brute("page_" + page); changer(b); var lue = Relire(b, page); Assert.IsFalse(lue.Presente, dit + " passe sans refus"); StringAssert.Contains(dit, lue.Absence); }
            Dictionary<string, object> Rangee(Dictionary<string, object> b, int s = 0, int r = 0) => O(L(L(b, "sections")[s], "rangees")[r]); Dictionary<string, object> Vers(string ou, string quoi) => new Dictionary<string, object> { ["ou"] = ou, ["quoi"] = quoi, ["sujet"] = null };
            Refuse("affaires", "maison", b => b["maison"] = "grande-3"); Refuse("affaires", "page", b => b["page"] = "tresor"); Refuse("pays", "sujet", b => b["sujet"] = "grande-3"); Refuse("affaires", "sujet", b => b["sujet"] = MILAN); Refuse("affaires", "icone", b => b["icone"] = null); Refuse("affaires", "titre", b => b["titre"] = "");
            Refuse("affaires", "ton", b => Rangee(b)["ton"] = "vert"); Refuse("tresor", "forme", b => O(L(b, "sections")[0])["forme"] = "camembert"); Refuse("tresor", "part", b => Rangee(b)["part"] = 1.5); Refuse("affaires", "vers.ou", b => Rangee(b)["vers"] = Vers("lune", "x")); Refuse("affaires", "vers.quoi", b => Rangee(b)["vers"] = Vers("terre", "Chambéry")); Refuse("affaires", "vers.quoi", b => Rangee(b)["vers"] = Vers("volet", "cuisine"));
            Refuse("tresor", "vide", b => ((List<object>)O(L(b, "sections")[1])["rangees"]).Clear()); Refuse("tresor", "texte", b => { var c = O(L(Rangee(b, 1), "cases")[0]); c["texte"] = null; c["icone"] = null; }); Refuse("pays", "intention", b => O(L(L(b, "sections")[0], "gestes")[0])["vers"] = Vers("terre", "7")); Refuse("pays", "intention", b => O(L(L(b, "sections")[0], "gestes")[0])["intention"] = null);
            // Un arbre : une place pour chacune, à elle seule, au-dessous de celles dont elle descend, qui y sont.
            Refuse("missions", "rangees[0].place", b => Rangee(b, 1)["place"] = null); Refuse("missions", "rangees[1].place", b => Rangee(b, 1, 1)["place"] = Rangee(b, 1)["place"]); Refuse("missions", "rangees[1].place.apres", b => O(Rangee(b, 1, 1)["place"])["apres"] = new List<object> { "inconnue" }); Refuse("missions", "rangees[0].place.apres", b => O(Rangee(b, 1)["place"])["apres"] = new List<object> { "batir" });
            var decisions = Brute("decisions"); O(L(decisions, "decisions")[0])["choix"] = new List<object>(); StringAssert.Contains("choix", Relire(decisions).Absence); Assert.IsFalse(ClientPage.RelireDecisions(ClientProvinceTests.Ecrire(Brute("decisions")), "grande-3").Presente, "les décisions d'une autre maison sont lues");
        }
    }
}
