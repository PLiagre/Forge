using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/province`, telle que le service la rend (`jeu/sim/tests/test_province_servie.py` prouve que cette réponse est la sienne) : ce qui se lit
    // est ce qui est écrit, chaque clé qui manque est nommée, et les deux gestes ont la forme que le monde attend.
    public sealed class ClientProvinceTests
    {
        const long CHAMBERY = 10433;
        static Dictionary<string, object> Figees => LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/provinces-savoie.json"));
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object v) => (List<object>)v;
        public static string Json(string nom) => Ecrire(Figees[nom]);
        static string Cite(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";
        // Récrit un document lu : de quoi en changer une clé et le relire.
        public static string Ecrire(object v) => v == null ? "null" : v is string s ? Cite(s) : v is bool b ? (b ? "true" : "false") : v is double d ? d.ToString("R", System.Globalization.CultureInfo.InvariantCulture)
            : v is List<object> l ? "[" + string.Join(",", l.Select(Ecrire)) + "]" : "{" + string.Join(",", O(v).Select(p => Cite(p.Key) + ":" + Ecrire(p.Value))) + "}";
        static ProvinceLue Lire(string nom) { var brute = O(Figees[nom]); var lu = ClientProvince.Relire(Ecrire(brute), (long)(double)brute["cell_id"]); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }

        [Test] public void Chambery_se_lit_en_entier()
        {
            var p = Lire("chambery"); var b = O(Figees["chambery"]); var g = O(b["grain"]);
            Assert.AreEqual(("Chambéry", CHAMBERY, TenueDuBourg.Vous, "grande-12", "Savoie", "grande maison"), (p.Nom, p.CellId, p.Tenue, p.Maison, p.Seigneur.Nom, p.Seigneur.Sorte));
            Assert.AreEqual(((double)b["habitants"], (double)b["surface_km2"]), ((double)p.Habitants, p.SurfaceKm2)); Assert.AreEqual(p.Habitants, p.Lieux.Sum(l => l.Habitants)); Assert.AreEqual(L(b["lieux"]).Count, p.Lieux.Count);
            Assert.AreEqual((g["recolte_par_jour_kg"], g["mange_par_jour_kg"], g["preleve_par_jour_kg"], g["reserve_jours"], g["reserve_kg"]), ((object)p.Grain.RecolteKg, (object)p.Grain.MangeKg, (object)p.Grain.PreleveKg, (object)p.Grain.ReserveJours, (object)p.Grain.ReserveKg));
            // Les bâtiments, tous, dans l'ordre du monde, et les places qu'ils prennent.
            var servis = L(b["batiments"]).Select(O).ToList(); Assert.Greater(servis.Count, 10, "échantillon vide"); CollectionAssert.AreEqual(servis.Select(x => ((string)x["nature"], (string)x["etat"])), p.Batiments.Select(x => (x.Nature, x.Etat.ToString().ToLowerInvariant())));
            CollectionAssert.AreEquivalent(new[] { ("grange", EtatDuBatiment.Bati), ("moulin", EtatDuBatiment.Chantier), ("marche", EtatDuBatiment.Commande) }, p.Batiments.Where(x => x.Etat != EtatDuBatiment.Absent).Select(x => (x.Nature, x.Etat))); Assert.AreEqual((3L, 6L), (p.Places.Prises, p.Places.Toutes));
            var moulin = p.Batiments.Single(x => x.Nature == "moulin"); Assert.IsTrue(moulin.TravailFourni > 0 && moulin.TravailFourni < moulin.TravailRequis); Assert.IsNull(moulin.CoutKg);
            var caserne = p.Batiments.Single(x => x.Nature == "caserne"); Assert.IsTrue(caserne.CoutKg > 0 && caserne.Jours > 0); StringAssert.StartsWith("il manque", caserne.Refus); Assert.IsTrue(!caserne.Specialite && caserne.Vente == null && caserne.Bien == null);
            // Une spécialité dit son bien, où il se vend, et ce qu'en prend l'impôt : une part de la vente.
            var alpage = p.Batiments.Single(x => x.Nature == "alpage"); var vente = O(servis.Single(x => (string)x["nature"] == "alpage")["vente"]); Assert.IsTrue(alpage.Specialite && !string.IsNullOrEmpty(alpage.Bien)); Assert.AreEqual((vente["marche"], vente["florins_par_an"], vente["au_tresor"]), ((object)alpage.Vente.Marche, (object)alpage.Vente.FlorinsParAn, (object)alpage.Vente.AuTresor)); Assert.IsTrue(alpage.Vente.AuTresor > 0 && alpage.Vente.AuTresor < alpage.Vente.FlorinsParAn);
            Assert.AreEqual(L(b["modificateurs"]).Count, p.Modificateurs.Count); Assert.IsTrue(p.Modificateurs.Any(m => m.Effets.Any(e => e.Bourg != null && e.AilleursMin != null)));
            Assert.AreEqual((1L, "Plume"), (p.Amelioration.Niveau, p.Amelioration.Reserve)); Assert.AreEqual((double)O(b["amelioration"])["places"], (double)p.Amelioration.Places); Assert.Greater(p.Amelioration.Places, 0); Assert.IsNull(p.Declaration);
        }

        [Test] public void Les_autres_tenues_portent_leurs_refus()
        {
            var vassal = Lire("vassal"); Assert.AreEqual(TenueDuBourg.Vassal, vassal.Tenue); Assert.IsNull(vassal.Declaration); Assert.IsTrue(vassal.Batiments.All(b => b.Etat != EtatDuBatiment.Absent || b.Refus != null));
            var france = Lire("france"); Assert.AreEqual(TenueDuBourg.Autre, france.Tenue); Assert.IsNull(france.Declaration.Refus); Assert.IsNotEmpty(france.Declaration.Raison);
            var nue = Lire("sans_maison"); Assert.IsNull(nue.Maison); Assert.IsNull(nue.Amelioration); Assert.IsNull(nue.Declaration); Assert.IsTrue(nue.Batiments.Count == L(O(Figees["sans_maison"])["batiments"]).Count && nue.Batiments.All(b => b.CoutKg == null && b.Florins == null));
        }

        [Test] public void La_peste_se_lit_a_ses_portes_chez_elle_et_derriere_ses_barrieres()
        {
            Assert.IsNull(Lire("chambery").Peste); var portes = Lire("aux_portes").Peste; Assert.AreEqual((0L, true, false), (portes.Malades, portes.AuxPortes, portes.Fermee)); Assert.IsNull(portes.Refus); Assert.IsNull(portes.JoursAvantOuverture); Assert.IsNull(portes.Commandee); Assert.Less(portes.Recolte, 0);
            var malade = ClientProvince.Relire(Json("malade"), (long)(double)O(Figees["malade"])["cell_id"]).Donnees.Peste; Assert.IsTrue(malade.Malades > malade.Morts && malade.Morts > 0); Assert.IsNotEmpty(malade.Refus);
            var fermee = Lire("fermee").Peste; Assert.IsTrue(fermee.Fermee); Assert.AreEqual(40L, fermee.JoursAvantOuverture);
        }

        [Test] public void Une_cle_absente_ou_fausse_refuse_la_reponse_en_la_nommant()
        {
            var brute = O(Figees["chambery"]); int essais = 0;
            foreach (string cle in brute.Keys.ToArray())
            {
                var sans = new Dictionary<string, object>(brute); sans.Remove(cle); var lu = ClientProvince.Relire(Ecrire(sans), CHAMBERY); Assert.IsFalse(lu.Presente, cle + " manque sans refus"); StringAssert.Contains(cle, lu.Absence); essais++;
            }
            Assert.AreEqual(17, essais, "une clé servie n'est pas éprouvée");
            // Chaque clé des places, de l'amélioration et des bâtiments, avec leurs effets et leurs ventes ; d'une réserve de points, seul le nom se lit.
            IEnumerable<Dictionary<string, object>> Objets(object v) => v is Dictionary<string, object> o ? new[] { o }.Concat(o.Values.SelectMany(Objets)) : v is List<object> l ? l.SelectMany(Objets) : Enumerable.Empty<Dictionary<string, object>>(); int dedans = 0;
            foreach (var objet in new[] { brute["places"], brute["amelioration"], brute["batiments"] }.SelectMany(Objets).ToList()) foreach (var paire in objet.Where(c => c.Key != "reserve").ToList()) { objet.Remove(paire.Key); var lu = ClientProvince.Relire(Ecrire(brute), CHAMBERY); Assert.IsFalse(lu.Presente, paire.Key + " manque sans refus"); StringAssert.Contains(paire.Key, lu.Absence); objet[paire.Key] = paire.Value; dedans++; }
            Assert.IsTrue(ClientProvince.Relire(Ecrire(brute), CHAMBERY).Presente); Assert.Greater(dedans, 200, "échantillon vide");
            foreach (var (cle, faux) in new (string, object)[] { ("tenue", "voisin"), ("habitants", -1.0), ("lieux", new List<object>()), ("nom", null) })
            { var fausse = new Dictionary<string, object>(brute) { [cle] = faux }; var lu = ClientProvince.Relire(Ecrire(fausse), CHAMBERY); Assert.IsFalse(lu.Presente, cle); StringAssert.Contains(cle, lu.Absence); }
            Assert.IsFalse(ClientProvince.Relire(Json("chambery"), 7).Presente, "une autre province que celle demandée est lue");
        }

        [Test] public void Les_gestes_ont_la_forme_que_le_monde_attend()
        {
            Assert.AreEqual("{\"type\":\"batir_dans_une_province\",\"maison\":\"grande-12\",\"cell\":10433,\"nature\":\"moulin\"}", ClientProvince.Batir("grande-12", CHAMBERY, "moulin"));
            Assert.AreEqual("{\"type\":\"ameliorer_une_province\",\"maison\":\"grande-12\",\"cell\":10433}", ClientProvince.Ameliorer("grande-12", CHAMBERY));
            Assert.AreEqual("{\"type\":\"fermer_une_province\",\"maison\":\"grande-12\",\"cell\":10433,\"fermee\":true}", ClientProvince.Fermer("grande-12", CHAMBERY, true));
            Assert.AreEqual("{\"type\":\"fermer_une_province\",\"maison\":\"grande-12\",\"cell\":10433,\"fermee\":false}", ClientProvince.Fermer("grande-12", CHAMBERY, false));
        }
    }
}
