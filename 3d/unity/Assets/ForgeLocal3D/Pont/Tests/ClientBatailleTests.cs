using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests
{
    // `/bataille`, telle que le service la rend pour une bataille en rase campagne, pour un assaut de Chambéry et devant une ville que le jeu ne dessine pas (`jeu/sim/tests/test_rencontres.py` et
    // `test_assaut.py` prouvent que ces réponses sont les siennes) : le champ, les camps, les troupes, chaque pas, les murs, et chaque clé qui manque est nommée.
    public sealed class ClientBatailleTests
    {
        const string DOSSIER = "Assets/ForgeLocal3D/Pont/Tests/";
        static string rase, assaut; static BatailleLue enRaseCampagne, devantChambery, devantUneTracee;
        static Dictionary<string, object> Brute(string nom) => LecteurJson.LireObjet(File.ReadAllText(DOSSIER + nom));
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object v) => (List<object>)v;
        static BatailleLue Lue(string json) { var lu = ClientBataille.Relire(json); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }
        public static BatailleLue RaseCampagne => enRaseCampagne ??= Lue(rase ??= File.ReadAllText(DOSSIER + "bataille-graine0.json"));
        public static BatailleLue Assaut => devantChambery ??= Lue(assaut ??= File.ReadAllText(DOSSIER + "assaut-chambery.json"));
        public static BatailleLue VilleTracee => devantUneTracee ??= Lue(File.ReadAllText(DOSSIER + "assaut-ville-tracee.json"));

        [Test] public void Une_bataille_en_rase_campagne_se_lit_en_entier()
        {
            var b = RaseCampagne; var r = Brute("bataille-graine0.json");
            Assert.AreEqual((BatailleLue.FINIE, 5f, 10433L, 1400L), (b.Etat, b.PasS, b.CellId, b.Date.Annee)); Assert.IsNull(b.Champ.Place, "rase campagne"); Assert.AreEqual((2000f, 1200f, 273), (b.Champ.Largeur, b.Champ.Profondeur, b.Champ.Altitudes.Length));
            Assert.AreEqual((L(r["deroulement"]).Count, L(r["ordres"]).Count, L(r["troupes"]).Count), (b.Deroulement.Count, b.Ordres.Count, b.Troupes.Length)); Assert.Greater(b.Champ.Collines.Length, 0); Assert.Greater(b.Champ.Bois.Length, 0);
            Assert.AreEqual((0, 0, IssueDeBataille.DEROUTE), (b.Deroulement[0].Pas, b.Issue.Vainqueur, b.Issue.Regle)); Assert.AreEqual(b.Pas, b.Deroulement[^1].Pas);
            Assert.IsTrue(b.Camps[0].Assaillant && !b.Camps[1].Assaillant); foreach (var c in b.Camps) Assert.AreEqual(c.Hommes, c.Pietons + c.Tireurs + c.Cavaliers);
            // Les pertes de la dernière image sont celles du bilan : l'écran compte les mêmes morts que le monde.
            for (int k = 0; k < 2; k++) Assert.AreEqual((b.Camps[k].Bilan.Morts, b.Camps[k].Bilan.Blesses), (b.Deroulement[^1].Troupes.Where(t => b.Troupes[t.Troupe].Camp == k).Sum(t => t.Morts), b.Deroulement[^1].Troupes.Where(t => b.Troupes[t.Troupe].Camp == k).Sum(t => t.Blesses)));
            Assert.IsTrue(b.Troupes.Any(t => t.Arme == ArmeDeTroupe.Tireurs) && b.Troupes.Any(t => t.Arme == ArmeDeTroupe.Cavaliers)); Assert.IsTrue(b.Troupes.All(t => t.Origine == t.Arme));
            // Qui tire porte loin et vide sa trousse ; les autres n'ont ni portée, ni traits.
            foreach (var t in b.Troupes) { bool tire = t.Arme == ArmeDeTroupe.Tireurs; Assert.AreEqual(tire, t.Portee > 0); Assert.AreEqual(tire, b.Deroulement[0].Troupes[t.Identifiant].Traits > 0); Assert.AreEqual(b.Deroulement.Any(p => p.Troupes[t.Identifiant].Attitude == Attitude.Tir), b.Deroulement[^1].Troupes[t.Identifiant].Traits < b.Deroulement[0].Troupes[t.Identifiant].Traits); }
            foreach (var genre in new[] { Attitude.Marche, Attitude.Tir, Attitude.Melee }) Assert.IsTrue(b.Deroulement.Any(p => p.Troupes.Any(t => t.Attitude == genre)), genre.ToString());
        }

        [Test] public void Un_assaut_se_lit_avec_ses_murs_ses_rues_et_ce_qu_ils_deviennent()
        {
            var b = Assaut; var p = b.Champ.Place; var r = O(O(Brute("assaut-chambery.json")["champ"])["place"]);
            Assert.AreEqual(("Chambéry", true, true, 10925L), (p.Nom, p.Dessinee, p.Muree, p.Habitants)); Assert.AreEqual((24, 3), (p.Pans.Length, p.Portes.Length)); Assert.AreEqual((L(r["maisons"]).Count, 0), (p.Lots.Length, p.Maisons.Length)); Assert.Greater(p.Lots.Length, 0);
            Assert.AreEqual("Porte du pont", p.Portes[0].Nom); Assert.IsTrue(p.Voies.Any(v => v.Genre == GenreDeVoie.Coeur) && p.Voies.Any(v => v.Genre == GenreDeVoie.Rue)); Assert.IsTrue(p.Voies.All(v => v.Points.Length >= 2 && v.Largeur > 0)); Assert.Greater(b.Champ.LargeurDeLEau, 0); Assert.Greater(b.Champ.Eau.Length, 2);
            Assert.IsTrue(b.Deroulement.All(d => d.Place != null)); foreach (var lieu in new[] { LieuDeTroupe.Dehors, LieuDeTroupe.Dedans, LieuDeTroupe.Mur }) Assert.IsTrue(b.Deroulement.Any(d => d.Troupes.Any(t => t.Lieu == lieu)), lieu.ToString());
            Assert.IsTrue(b.Deroulement.Any(d => d.Troupes.Any(t => t.Echelles > 0 && t.Pan >= 0)), "des échelles contre un pan"); Assert.IsTrue(b.Deroulement.Any(d => d.Troupes.Any(t => t.Voie >= 0)), "une troupe dans une rue");
            // Les pierres des machines n'usent leur mur qu'à leurs pas.
            Assert.AreEqual((double)O(Brute("assaut-chambery.json")["assaut"])["machine_tire_tous_les_pas"], b.Moyens.TirTousLesPas); var moyens = O(Brute("assaut-chambery.json")["assaut"]); Assert.AreEqual((moyens["camp"], moyens["cote"]), ((object)(double)b.Moyens.Camp, (object)(double)b.Moyens.Cote)); Assert.IsNotEmpty(b.Moyens.Machines); int coups = 0;
            for (int k = 1; k < b.Deroulement.Count; k++) foreach (int pan in b.Moyens.Machines.Distinct()) { float Reste(int pas) => b.Deroulement[pas].Place.Degats.Single(x => x.EstUnPan && x.Rang == pan).Reste; if (Reste(k) < Reste(k - 1)) { coups++; Assert.AreEqual(0, k % b.Moyens.TirTousLesPas); } }
            Assert.Greater(coups, 0);
            // Un mur ne se relève pas pendant l'assaut.
            for (int k = 1; k < b.Deroulement.Count; k++) foreach (var d in b.Deroulement[k - 1].Place.Degats) Assert.LessOrEqual(b.Deroulement[k].Place.Degats.Single(x => x.EstUnPan == d.EstUnPan && x.Rang == d.Rang).Reste, d.Reste);
        }

        [Test] public void Le_chef_d_un_camp_est_un_personnage_du_monde_ou_personne()
        {
            Assert.IsTrue(RaseCampagne.Camps.All(c => c.Chef == null)); var r = Brute("bataille-graine0.json"); r["deroulement"] = L(r["deroulement"]).Take(1).ToList(); r["ordres"] = new List<object>(); O(O(L(r["camps"])[1])["chef"])["personnage"] = "personne-grande-12"; var b = Lue(ClientProvinceTests.Ecrire(r));
            Assert.IsNull(b.Camps[0].Chef); Assert.AreEqual("personne-grande-12", b.Camps[1].Chef); O(O(L(r["camps"])[1])["chef"])["personnage"] = 12d; var faux = ClientBataille.Relire(ClientProvinceTests.Ecrire(r)); Assert.IsFalse(faux.Presente); StringAssert.Contains("personnage", faux.Absence);
        }

        [Test] public void Une_altitude_se_lit_entre_les_points_du_champ()
        {
            var c = RaseCampagne.Champ; Assert.AreEqual(c.Altitudes[0], c.Altitude(-1000, -600), 1e-3f); Assert.AreEqual(c.Altitudes[272], c.Altitude(1000, 600), 1e-3f); Assert.AreEqual((c.Altitudes[0] + c.Altitudes[1]) / 2, c.Altitude(-950, -600), 1e-3f); Assert.AreEqual((c.Altitudes[0] + c.Altitudes[21]) / 2, c.Altitude(-1000, -550), 1e-3f); Assert.AreEqual(c.Altitudes[0], c.Altitude(-5000, -5000), 1e-3f, "hors du champ, le bord");
        }

        [Test] public void Un_ordre_s_ecrit_comme_le_monde_l_attend()
        {
            var o = LecteurJson.LireObjet(new OrdreDeTroupe { Troupe = 3, Ordre = OrdreDeTroupe.AVANCER, Vers = new Vector2(12.34f, -250), Face = new Vector2(0, 1), Front = 40.5f }.EnJson); CollectionAssert.AreEquivalent(new[] { "troupe", "ordre", "x_m", "y_m", "face", "front_m" }, o.Keys); Assert.AreEqual((3d, "avancer", -250d, 40.5d), ((double)o["troupe"], (string)o["ordre"], (double)o["y_m"], (double)o["front_m"])); Assert.AreEqual(12.3, (double)o["x_m"], 1e-6); CollectionAssert.AreEqual(new object[] { 0d, 1d }, L(o["face"]));
            o = LecteurJson.LireObjet(new OrdreDeTroupe { Troupe = 0, Ordre = OrdreDeTroupe.CHARGER, Cible = 9 }.EnJson); CollectionAssert.AreEquivalent(new[] { "troupe", "ordre", "cible" }, o.Keys);
            // Les ordres que l'écran sait écrire sont ceux que le monde a inscrits.
            var connus = new HashSet<string> { OrdreDeTroupe.TENIR, OrdreDeTroupe.AVANCER, OrdreDeTroupe.CHARGER, OrdreDeTroupe.TIRER, OrdreDeTroupe.SE_REPLIER, OrdreDeTroupe.GARNIR, OrdreDeTroupe.ESCALADER, OrdreDeTroupe.ENFONCER }; var inscrits = RaseCampagne.Ordres.Concat(Assaut.Ordres).Select(x => x.Ordre).Distinct().ToList(); Assert.Greater(inscrits.Count, 4); CollectionAssert.IsSubsetOf(inscrits, connus);
        }

        [Test] public void Une_cle_absente_ou_fausse_refuse_la_reponse_en_la_nommant()
        {
            var brute = Brute("bataille-graine0.json"); brute["deroulement"] = L(brute["deroulement"]).Take(1).ToList(); brute["ordres"] = L(brute["ordres"]).Take(1).ToList(); var place = Brute("assaut-chambery.json"); place["deroulement"] = L(place["deroulement"]).Take(1).ToList(); place["ordres"] = new List<object>(); int essais = 0; Lue(ClientProvinceTests.Ecrire(brute)); Lue(ClientProvinceTests.Ecrire(place));
            void Refuse(Dictionary<string, object> r, string cle) { var lu = ClientBataille.Relire(ClientProvinceTests.Ecrire(r)); Assert.IsFalse(lu.Presente, cle + " passe sans refus"); StringAssert.Contains(cle, lu.Absence); essais++; }
            Dictionary<string, object> Avec(Dictionary<string, object> o, string cle, object valeur) => new Dictionary<string, object>(o) { [cle] = valeur };
            Dictionary<string, object> Sans(Dictionary<string, object> o, string cle) { var copie = new Dictionary<string, object>(o); copie.Remove(cle); return copie; }
            // Le premier objet de cette liste, sans la clé : la réponse entière est refusée.
            void SansDans(Dictionary<string, object> r, string liste, string cle) => Refuse(Avec(r, liste, new List<object> { Sans(O(L(r[liste])[0]), cle) }.Concat(L(r[liste]).Skip(1)).ToList()), cle);
            foreach (string cle in new[] { "identifiant", "tick", "date", "cell_id", "rang", "guerre", "etat", "pas_s", "pas", "duree_maximale_s", "champ", "camps", "troupes", "deroulement", "ordres", "issue" }) Refuse(Sans(brute, cle), cle);
            foreach (string cle in new[] { "largeur_m", "profondeur_m", "pas_m", "colonnes", "lignes", "altitudes_m", "collines", "bois", "eau", "saison", "sol", "relief" }) Refuse(Avec(brute, "champ", Sans(O(brute["champ"]), cle)), cle);
            foreach (string cle in new[] { "camp", "role", "maison", "commande", "chef", "armees", "hommes", "pietons", "tireurs", "cavaliers", "bilan" }) SansDans(brute, "camps", cle); foreach (string cle in new[] { "identifiant", "camp", "arme", "hommes_au_depart", "files", "espacement_m", "ecart_des_rangs_m" }) SansDans(brute, "troupes", cle);
            void SansDansLePas(Dictionary<string, object> r, string cle) { var pas = O(L(r["deroulement"])[0]); Refuse(Avec(r, "deroulement", new List<object> { Avec(pas, "troupes", new List<object> { Sans(O(L(pas["troupes"])[0]), cle) }.Concat(L(pas["troupes"]).Skip(1)).ToList()) }), cle); }
            foreach (string cle in new[] { "troupe", "x_m", "y_m", "face", "front_m", "profondeur_m", "hommes", "morts", "blesses", "fuyards", "peur", "fatigue", "attitude", "cible" }) SansDansLePas(brute, cle); foreach (string cle in new[] { "lieu", "voie", "pan", "echelles", "franchis" }) SansDansLePas(place, cle);
            foreach (string cle in new[] { "nom", "dessinee", "muree", "habitants", "contour", "pans", "portes", "voies", "coeur", "refuge", "maisons", "degats" }) Refuse(Avec(place, "champ", Avec(O(place["champ"]), "place", Sans(O(O(place["champ"])["place"]), cle))), cle);
            foreach (string cle in new[] { "degats", "ouvertes", "echelles", "brulees", "coeur_tenu_s" }) Refuse(Avec(place, "deroulement", new List<object> { Avec(O(L(place["deroulement"])[0]), "place", Sans(O(O(L(place["deroulement"])[0])["place"]), cle)) }), cle);
            Refuse(Avec(brute, "troupes", new List<object> { Avec(O(L(brute["troupes"])[0]), "arme", "dragons") }.Concat(L(brute["troupes"]).Skip(1)).ToList()), "arme"); Assert.Greater(essais, 70);
        }
    }
}
