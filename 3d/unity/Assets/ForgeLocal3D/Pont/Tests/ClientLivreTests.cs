using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/cite/livre`, tel que le service le rend (`jeu/sim/tests/test_livre.py` prouve que cette réponse est la sienne) : chaque champ se lit,
    // chaque clé qui manque est nommée, et les consignes ont la forme que le monde attend.
    public sealed class ClientLivreTests
    {
        static string Reponse => File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/livre-chambery.json");
        static Dictionary<string, object> Brute => LecteurJson.LireObjet(Reponse);
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static Dictionary<string, object>[] Objets(object v) => ((List<object>)v).Cast<Dictionary<string, object>>().ToArray();
        static double N(Dictionary<string, object> o, string cle) => (double)o[cle];
        // Une liste de lieux ou de mouvements, écrite de la même façon des deux côtés.
        static string Lieux(object brut) => string.Join(" ; ", Objets(brut).Select(l => (l["lot"] ?? -1.0) + "/" + l["nom"] + "/" + ((float)N(l, "x")).ToString("R") + "/" + ((float)N(l, "y")).ToString("R")));
        static string Lieux(LigneDuLivre l) => string.Join(" ; ", l.Lieux.Select(q => (double)q.Lot + "/" + q.Nom + "/" + q.Ou.x.ToString("R") + "/" + q.Ou.y.ToString("R")));
        static string Postes(object brut) => string.Join(" ; ", Objets(brut).Select(p => p["poste"] + " " + N(p, "kg").ToString("R") + (p.ContainsKey("lieux") ? " " + Lieux(p["lieux"]) : "")));
        static string Postes(List<MouvementDuLivre> postes, bool situes) => string.Join(" ; ", postes.Select(p => p.Poste + " " + p.Kg.ToString("R") + (situes ? " " + Lieux(p) : "")));

        [Test]
        public void Le_livre_servi_se_lit_en_entier()
        {
            var lu = ClientLivre.Relire(Reponse); Assert.IsTrue(lu.Presente, lu.Absence); var l = lu.Donnees; var b = Brute;
            Assert.AreEqual((N(b, "cell_id"), N(b, "habitants"), N(b, "foyers"), N(b, "tick"), N(b, "jours")), ((double)l.CellId, (double)l.Habitants, (double)l.Foyers, (double)l.Tick, (double)l.Jours)); Assert.AreEqual(("Chambéry", 1400L), (l.Nom, l.Date.Annee));
            CollectionAssert.AreEqual(Objets(b["bras"]).Select(o => (o["metier"], o["nom"], o["usage"], o["atelier"], o["arret"], o["arret_matiere"], N(o, "personnes"), N(o, "foyers"), N(o, "bras"), N(o, "ateliers"), N(o, "ouverts"), N(o, "renfort"), Lieux(o["lieux"]))),
                l.Bras.Select(o => ((object)o.Metier, (object)o.Nom, (object)o.Usage, (object)o.Atelier, (object)o.Arret, (object)o.ArretMatiere, (double)o.Personnes, (double)o.Foyers, (double)o.Bras, (double)o.Ateliers, (double)o.Ouverts, (double)o.Renfort, Lieux(o))));
            CollectionAssert.AreEqual(Objets(b["biens"]).Select(o => (o["bien"], o["nom"], o["dit"], o["couverture"] ?? -1.0, N(o, "stock_kg"), N(o, "entre_kg"), N(o, "sort_kg"), N(o, "besoin_kg_par_jour"), Postes(o["postes"]), Lieux(o["lieux"]))),
                l.Biens.Select(o => ((object)o.Bien, (object)o.Nom, (object)o.Dit, (object)o.Couverture, o.StockKg, o.EntreKg, o.SortKg, o.BesoinKgParJour, Postes(o.Postes, false), Lieux(o))));
            CollectionAssert.AreEqual(Objets(b["biens"]).Select(o => o["cause"] == null ? null : O(o["cause"])).Select(c => c == null ? null : c["usage"] + " " + c["arret"] + " " + c["matiere"] + " " + c["foyers_de_plus"] + " " + Lieux(c["lieux"])),
                l.Biens.Select(o => o.Cause == null ? null : o.Cause.Usage + " " + o.Cause.Arret + " " + o.Cause.Matiere + " " + o.Cause.FoyersDePlus + " " + Lieux(o.Cause)));
            CollectionAssert.AreEqual(Objets(b["matieres"]).Select(o => (o["matiere"], o["nom"], o["dit"], N(o, "stock_kg"), N(o, "entre_kg"), N(o, "sort_kg"), o["donne_kg_par_jour"] ?? -1.0, o["epuisee"], o["manque"], string.Join(" ", (List<object>)o["pour"]), Postes(o["postes"]), Lieux(o["lieux"]))),
                l.Matieres.Select(o => ((object)o.Matiere, (object)o.Nom, (object)o.Dit, o.StockKg, o.EntreKg, o.SortKg, (object)o.DonneKgParJour, (object)o.Epuisee, (object)o.Manque, string.Join(" ", o.Pour), Postes(o.Postes, false), Lieux(o))));
            // Un échantillon vide ne prouverait rien : des métiers à l'arrêt et prêtés, des biens qui manquent, des kilos qui passent.
            Assert.IsTrue(l.Bras.Any(m => m.Arret != null) && l.Bras.Any(m => m.Renfort > 0) && l.Biens.Any(x => x.Cause != null) && l.Biens.Any(x => x.Couverture < 0) && l.Matieres.Any(m => m.EntreKg > 0 && m.DonneKgParJour < 0) && l.Bras.Any(m => m.Lieux.Any(q => q.Lot >= 0)) && l.Bras.Any(m => m.Lieux.Any(q => q.Nom != null)));
        }

        // Un bien qui ne manque pas n'a pas de cause. Le feu a pris des planches à cette ville-là : tous ses biens y manquent.
        [Test]
        public void Un_bien_qui_ne_manque_pas_se_lit()
        {
            string r = Reponse; int n = 0; for (int i; (i = r.IndexOf("\"cause\":{", System.StringComparison.Ordinal)) >= 0; n++) { int j = r.IndexOf('{', i) + 1; for (int dedans = 1; dedans > 0; j++) dedans += r[j] == '{' ? 1 : r[j] == '}' ? -1 : 0; r = r.Substring(0, i) + "\"cause\":null" + r.Substring(j); }
            Assert.Greater(n, 0); var l = ClientLivre.Relire(r); Assert.IsTrue(l.Presente, l.Absence); Assert.IsTrue(l.Donnees.Biens.All(b => b.Cause == null)); Assert.AreEqual(ClientLivre.Relire(Reponse).Donnees.Biens.Count, l.Donnees.Biens.Count);
        }

        // Ce que le plan lui vaut : ses eaux, ses fièvres, ses feux, et combien de maisons sous chaque mot, chaque ligne menant à ses lieux.
        [Test]
        public void Le_plan_du_livre_se_lit()
        {
            var p = ClientLivre.Relire(Reponse).Donnees.Plan; var b = O(Brute["plan"]); var a = O(b["attendu"]); Assert.AreEqual((N(b, "ans"), N(a, "fievres"), N(a, "incendies"), N(a, "maisons"), N(a, "morts")), ((double)p.Ans, p.Attendu.Fievres, p.Attendu.Incendies, p.Attendu.Maisons, p.Attendu.Morts));
            CollectionAssert.AreEqual(Objets(b["eaux"]).Select(e => (e["nom"], e["sorte"], e["mot"], N(e, "classe"), N(e, "habitants"), N(e, "fievres"), N(e, "souillure"), Lieux(e["lieux"]), string.Join(" | ", Objets(e["souillent"]).Select(s => s["usage"] + " " + s["nom"] + " " + N(s, "part").ToString("R") + " " + N(s, "maisons").ToString("R") + " " + Lieux(s["lieux"]))))),
                p.Eaux.Select(e => ((object)e.Nom, (object)e.Sorte, (object)e.Mot, (double)e.Classe, (double)e.Habitants, e.Fievres, e.Souillure, Lieux(e), string.Join(" | ", e.Souillent.Select(s => s.Usage + " " + s.Nom + " " + s.Part.ToString("R") + " " + ((double)s.Maisons).ToString("R") + " " + Lieux(s))))));
            CollectionAssert.AreEqual(Objets(b["fievres"]).Select(f => (f["nom"], f["lot"] ?? -1.0, f["en_cours"], N(f, "il_y_a_jours"), N(f, "malades"), N(f, "morts"), Lieux(f["lieux"]))), p.Fievres.Select(f => ((object)f.Nom, (object)(double)f.Lot, (object)f.EnCours, (double)f.IlYAJours, (double)f.Malades, (double)f.Morts, Lieux(f))));
            CollectionAssert.AreEqual(Objets(b["incendies"]).Select(i => (i["rue"], N(i, "lot"), ((List<object>)i["lots"]).Count, N(i, "il_y_a_jours"), N(i, "en_ruine"), N(i, "morts"), N(i, "grain_kg"), Lieux(i["lieux"]))), p.Incendies.Select(i => ((object)i.Rue, (double)i.Lot, i.Lots.Count, (double)i.IlYAJours, (double)i.EnRuine, (double)i.Morts, i.GrainKg, Lieux(i))));
            CollectionAssert.AreEqual(Objets(b["vues"]).Select(v => (v["vue"], v["nom"], v["dit"], N(v, "pire"), string.Join(" ", Objets(v["mots"]).Select(m => m["mot"] + " " + N(m, "maisons") + " " + N(m, "foyers"))), Lieux(v["lieux"]))), p.Vues.Select(v => ((object)v.Vue, (object)v.Nom, (object)v.Dit, (double)v.Pire, string.Join(" ", v.Mots.Select(m => m.mot + " " + (double)m.maisons + " " + (double)m.foyers)), Lieux(v))));
            Assert.IsTrue(p.Eaux.Any(e => e.Souillent.Count > 1) && p.Fievres.Count > 0 && p.Incendies.Any(i => i.Lots.Count > 1) && p.Vues.Count == 5 && p.Vues.All(v => v.Lieux.Count > 0)); Assert.IsTrue(ClientLivre.Relire(Reponse).Donnees.Bras.Any(m => m.Metier == "malades" && m.Personnes > 0));
        }

        [Test]
        public void Le_grain_les_consignes_et_les_gestes_se_lisent()
        {
            var l = ClientLivre.Relire(Reponse).Donnees; var grain = O(Brute["grain"]); var p = O(grain["panier"]); var g = O(grain["grenier"]); var c = O(Brute["consignes"]); Assert.IsTrue(l.Panier.Habite); Assert.AreEqual(N(grain, "pain_par_kg"), l.PainParKg);
            Assert.AreEqual((N(p, "stock_kg"), N(p, "ration_kg"), N(p, "reserve_jours"), N(p, "dette_jours"), N(p, "faim_jours"), Postes(p["postes"]), Lieux(p["lieux"])), (l.Panier.StockKg, l.Panier.RationKg, l.Panier.ReserveJours, l.Panier.DetteJours, (double)l.Panier.FaimJours, Postes(l.Panier.Postes, true), Lieux(l.Panier)));
            Assert.AreEqual((N(g, "stock_kg"), N(g, "reserve_kg"), g["maison"], Postes(g["postes"]), Lieux(g["lieux"])), (l.Grenier.StockKg, l.Grenier.ReserveKg, (object)l.Grenier.Maison, Postes(l.Grenier.Postes, true), Lieux(l.Grenier))); Assert.IsTrue(l.Panier.Postes.Any(m => m.Kg > 0) && l.Panier.Postes.Any(m => m.Kg < 0));
            var (a, r, s) = (O(c["d_abord"]), O(c["reserve"]), O(c["syndics"])); string Mots(object v) => v == null ? null : string.Join(" ", (List<object>)v);
            Assert.AreEqual((a["nom"], a["dit"], a["valeur"], a["demain"]), ((object)l.DAbord.Nom, (object)l.DAbord.Dit, (object)l.DAbord.Valeur, (object)l.DAbord.Demain)); CollectionAssert.AreEqual(Objets(a["choix"]).Select(o => (o["valeur"], o["nom"])), l.DAbord.Choix.Select(o => ((object)o.valeur, (object)o.nom))); Assert.AreEqual("", l.DAbord.Choix[0].valeur);
            Assert.AreEqual((r["nom"], r["dit"], N(r, "valeur"), r["demain"] ?? -1.0, N(r, "kg")), ((object)l.Reserve.Nom, (object)l.Reserve.Dit, (double)l.Reserve.Valeur, (object)(double)l.Reserve.Demain, l.Reserve.Kg)); CollectionAssert.AreEqual(Objets(r["choix"]).Select(o => N(o, "valeur")), l.Reserve.Choix.Select(v => (double)v));
            Assert.AreEqual((Mots(s["valeur"]), Mots(s["demain"])), (string.Join(" ", l.Syndics.Valeur), l.Syndics.Demain == null ? null : string.Join(" ", l.Syndics.Demain))); CollectionAssert.AreEqual(Objets(s["choix"]).Select(o => (o["valeur"], o["nom"], o["dit"])), l.Syndics.Choix.Select(o => ((object)o.valeur, (object)o.nom, (object)o.dit)));
            // La consigne déposée est celle qu'on a voulue ; sans elle, celle du jour.
            Assert.GreaterOrEqual(l.Reserve.Demain, 0); Assert.AreEqual((l.Reserve.Demain, l.DAbord.Valeur), (l.Reserve.Voulu, l.DAbord.Voulu)); Assert.AreNotEqual(l.Reserve.Valeur, l.Reserve.Voulu);
            var gestes = Objets(Brute["gestes"]); Assert.IsNotEmpty(gestes);
            CollectionAssert.AreEqual(gestes.Select(o => (N(o, "tick"), N(o, "il_y_a_jours"), o["geste"], o["syndics"], o["regle"], o["lot"] ?? -1.0, o["ouvrage"], o["usage"], o["refus"], o["kg"] ?? -1.0, Lieux(o["lieux"]))), l.Gestes.Select(o => ((double)o.Tick, (double)o.IlYAJours, (object)o.Geste, (object)o.Syndics, (object)o.Regle, (object)(double)o.Lot, (object)o.Ouvrage, (object)o.Usage, (object)o.Refus, (object)o.Kg, Lieux(o))));
        }

        [Test]
        public void Une_consigne_donnee_se_lit_dans_ses_gestes()
        {
            string Avec(string consigne, string valeur) { const string A = "\"consigne\":null"; Assert.IsTrue(Reponse.Contains(A)); return Reponse.Replace(A, "\"consigne\":\"" + consigne + "\"").Replace("\"valeur\":null", "\"valeur\":" + valeur); }
            GesteDuLivre Lire(string json) { var l = ClientLivre.Relire(json); Assert.IsTrue(l.Presente, l.Absence); return l.Donnees.Gestes[0]; }
            Assert.AreEqual("forge", Lire(Avec("d_abord", "\"forge\"")).DAbord); Assert.AreEqual("", Lire(Avec("d_abord", "\"\"")).DAbord); Assert.AreEqual(60, Lire(Avec("reserve", "60")).Reserve); CollectionAssert.AreEqual(new[] { "ateliers", "secours" }, Lire(Avec("syndics", "[\"ateliers\",\"secours\"]")).Confies);
            var sans = Lire(Reponse); Assert.IsNull(sans.DAbord); Assert.IsNull(sans.Confies); Assert.AreEqual(-1, sans.Reserve); StringAssert.Contains("valeur", ClientLivre.Relire(Avec("reserve", "\"beaucoup\"")).Absence);
        }

        [Test]
        public void Une_cle_qui_manque_est_nommee()
        {
            foreach (string cle in Brute.Keys) { var l = ClientLivre.Relire(Reponse.Replace("\"" + cle + "\":", "\"" + cle + "_\":")); Assert.IsFalse(l.Presente, cle); StringAssert.Contains(cle, l.Absence); }
            foreach (string cle in new[] { "metier", "renfort", "ouverts", "arret_matiere", "lieux", "x", "couverture", "entre_kg", "sort_kg", "postes", "poste", "cause", "foyers_de_plus", "donne_kg_par_jour", "epuisee", "manque", "pour", "pain_par_kg", "panier", "grenier", "reserve_jours", "reserve_kg", "d_abord", "reserve", "syndics", "choix", "demain", "valeur", "il_y_a_jours", "regle", "consigne", "refus", "ans", "attendu", "eaux", "souillent", "maisons", "fievres", "incendies", "en_ruine", "vues", "pire", "mots" })
            {
                Assert.IsTrue(Reponse.Contains("\"" + cle + "\":"), cle + " n'est pas dans la réponse : rien n'est prouvé"); var l = ClientLivre.Relire(Reponse.Replace("\"" + cle + "\":", "\"" + cle + "_\":")); Assert.IsFalse(l.Presente, cle); StringAssert.Contains(cle, l.Absence);
            }
            StringAssert.Contains("livre", ClientLivre.Relire("[1").Absence);
        }

        [Test]
        public void Les_consignes_ont_la_forme_que_le_monde_attend()
        {
            void Egal(string ecrit, string consigne, object valeur) { var o = LecteurJson.LireObjet(ecrit); CollectionAssert.AreEquivalent(new[] { "type", "maison", "cell", "consigne", "valeur" }, o.Keys); CollectionAssert.AreEqual(new object[] { "donner_une_consigne", "grande-12", 10433.0, consigne }, new[] { o["type"], o["maison"], o["cell"], o["consigne"] }); Assert.AreEqual(valeur, o["valeur"]); }
            Egal(ClientLivre.ServirDAbord("grande-12", 10433, "forge"), "d_abord", "forge"); Egal(ClientLivre.ServirDAbord("grande-12", 10433, ""), "d_abord", ""); Egal(ClientLivre.Garder("grande-12", 10433, 60), "reserve", 60.0);
            Egal(ClientLivre.Confier("grande-12", 10433, new[] { "ateliers", "secours" }), "syndics", new List<object> { "ateliers", "secours" }); Egal(ClientLivre.Confier("grande-12", 10433, new string[0]), "syndics", new List<object>());
        }
    }
}
