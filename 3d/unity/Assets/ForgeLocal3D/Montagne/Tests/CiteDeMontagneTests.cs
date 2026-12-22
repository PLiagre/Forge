using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // Chambéry, telle que le monde la livre : le site se lit, le terrain fin reste celui du monde, chaque maison tient au sol, et
    // chaque étape de la forteresse se compose avec les pièces du kit. Le site est celui du dépôt, pas une copie.
    public sealed class CiteDeMontagneTests
    {
        const string RACINE = "Assets/ForgeLocal3D/Montagne/";
        static string Fichier => Path.Combine(Path.GetFullPath("../.."), "jeu/data/sites/chambery.json");
        static string Donnee => File.ReadAllText(Fichier);

        // Ce que le service ajoute à la donnée : le terrain jugé et le premier jour.
        static string Servi(string jour = "{\"foyers\":2185,\"parties\":[\"village\",\"enceinte\",\"forteresse\"],\"forteresse\":1,\"enceinte\":1,\"a_batir_m2\":1000,\"libre_m2\":600,\"libre_dans_les_murs_m2\":100}")
        {
            string rangees = string.Join(",", Enumerable.Repeat("\"" + new string('1', 400) + "\"", 400)), texte = Donnee.TrimEnd();
            Assert.AreEqual('}', texte[texte.Length - 1]);
            return texte.Substring(0, texte.Length - 1) + ",\"terrain\":{\"coin\":[-1000,-1000],\"pas\":5,\"lignes\":[" + rangees + "]},\"premier_jour\":" + jour + "}";
        }
        static SiteLu site; static ReliefDuSite.Sol relief; static DateTime ecritLe; // relus dès que le fichier du dépôt change
        static SiteLu Site() { var date = File.GetLastWriteTimeUtc(Fichier); if (site != null && date == ecritLe) return site; ecritLe = date; relief = default; var l = ClientSite.Relire(Servi()); Assert.IsTrue(l.Presente, l.Absence); return site = l.Donnees; }
        // Les maisons du premier jour : les premiers lots, jusqu'au dernier foyer, comme le moteur les range.
        static List<LotDuSite> Batis() { int reste = 2185; return Site().Lots.TakeWhile(l => { bool oui = reste > 0; reste -= l.Foyers; return oui; }).ToList(); }
        static float Sol(float x, float z)
        {
            var s = Site(); if (relief.hauteurs == null) relief = ReliefDuSite.Faire(s, Batis());
            const int n = ReliefDuSite.COTE; float u = Mathf.Clamp((x - relief.coin.x) / relief.largeur * n - 0.5f, 0, n - 1.001f), v = Mathf.Clamp((z - relief.coin.y) / relief.largeur * n - 0.5f, 0, n - 1.001f); int i = (int)u, j = (int)v;
            return Mathf.Lerp(Mathf.Lerp(relief.hauteurs[j * n + i], relief.hauteurs[j * n + i + 1], u - i), Mathf.Lerp(relief.hauteurs[(j + 1) * n + i], relief.hauteurs[(j + 1) * n + i + 1], u - i), v - j);
        }
        static float Servie(float x, float z) { var s = Site(); int i = Mathf.RoundToInt((x - s.Coin.x) / s.Pas), j = Mathf.RoundToInt((z - s.Coin.y) / s.Pas); return s.Hauteurs[j * s.Cote + i]; }

        [Test]
        public void Le_site_servi_se_lit_en_entier()
        {
            var s = Site();
            Assert.AreEqual(10433, s.CellId); Assert.AreEqual("Chambéry", s.Nom); Assert.Greater(s.Lots.Count, 600); Assert.Greater(s.Rues.Count, 30); Assert.AreEqual(2, s.Enceintes.Count);
            Assert.AreEqual(401 * 401, s.Hauteurs.Length); Assert.AreEqual(1, s.EtapeDeLaForteresse); Assert.IsTrue(s.Parties.Contains("village"));
            CollectionAssert.IsSubsetOf(s.Lots.Select(l => l.Quartier).Distinct(), new[] { "bourg", "faubourg", "village", "terrasse" });
            Assert.IsTrue(s.Enceintes.All(e => e.Portes.Count == 3 && e.Portes.All(p => e.Contour.Any(c => Vector2.Distance(c, p.ou) < 0.01f))), "une porte hors de son mur");
            Assert.IsTrue(s.Lots.All(l => l.Fond >= l.Profondeur && l.Largeur > 5 && l.Niveau >= 1 && l.Niveau <= 3 && l.Foyers >= 1));
        }

        [TestCase("\"pente_max\"", null)]
        [TestCase("\"lots\"", "lots")]
        [TestCase("\"eau\"", "eau")]
        [TestCase("\"premier_jour\"", "premier_jour")]
        [TestCase("\"fond_m\"", "fond_m")]
        public void Une_cle_qui_manque_est_nommee(string cle, string dite)
        {
            var l = ClientSite.Relire(Servi().Replace(cle, "\"autre\""));
            if (dite == null) { Assert.IsTrue(l.Presente, "une clé que la vue ne lit pas ne l'arrête pas : " + l.Absence); return; }
            Assert.IsFalse(l.Presente); StringAssert.Contains(dite, l.Absence);
        }

        // Unity resserre le relief du monde ; il ne le refait pas. Sous une maison, sur une rue ou dans un pré, l'écart est d'une marche.
        [Test]
        public void Le_terrain_fin_reste_celui_du_monde()
        {
            var ecarts = new List<float>();
            foreach (var l in Batis()) foreach (var p in new[] { l.A, l.B, l.A + l.VersLeFond * l.Profondeur, l.B + l.VersLeFond * l.Profondeur }) { float x = Mathf.Round(p.x / 5) * 5, z = Mathf.Round(p.y / 5) * 5; ecarts.Add(Mathf.Abs(Sol(x, z) - Servie(x, z))); }
            Assert.Greater(ecarts.Count, 2000); Assert.Less(ecarts.Average(), 0.15f); Assert.Less(ecarts.Max(), 1.2f);
            Assert.IsFalse(relief.hauteurs.Any(float.IsNaN));
            var s = Site(); float2 eau = new float2(s.Eau[s.Eau.Length / 2].x, s.Eau[s.Eau.Length / 2].y); Assert.Less(Sol(eau.x, eau.y), s.Eau[s.Eau.Length / 2].z - 0.8f, "la rivière a un lit");
            Assert.AreEqual(s.NiveauDeLaForteresse, Sol(-250, -150), 0.3f); foreach (var t in s.Terrasses) Assert.AreEqual(t.Niveau, Sol(t.Contour.Average(c => c.x), t.Contour.Average(c => c.y)), 0.2f);
        }

        // Rien ne flotte, rien ne s'enfonce : le socle descend sous le terrain à ses quatre coins, et la porte reste dehors.
        [Test]
        public void Chaque_maison_de_la_cite_tient_au_sol()
        {
            var batis = Batis(); var voisins = new CiteDeMontagne.Voisinage(batis); int mitoyennes = 0;
            using (var kit = new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>(RACINE + "Reglages/Kit.asset")))
                foreach (var l in batis)
                {
                    var f = CiteDeMontagne.Fiche(l, l.Niveau, voisins, Sol); if (voisins.Gauche(l) != null) mitoyennes++;
                    Assert.Less(math.max(f.sol.x, f.sol.y), -0.1f, "lot " + l.Rang + " : le seuil est sous la rue"); Assert.Greater(math.min(f.sol.x, f.sol.y), -1.6f, "lot " + l.Rang + " : une porte à plus d'un mètre et demi du sol"); Assert.Less(math.cmax(f.sol), 2.2f, "lot " + l.Rang + " : la maison s'enterre");
                    var m = CompositionDeMaison.Composer(kit, f); var maille = Assemblage.Fondre(kit, m.poses, 2, m.teintes, m.gauchissement, f.sol, m.emprise, m.hasard, "essai");
                    try { Assert.Less(maille.bounds.min.y, math.cmin(f.sol) + 0.05f, "lot " + l.Rang + " : un coin flotte"); } finally { UnityEngine.Object.DestroyImmediate(maille); }
                }
            Assert.Greater(batis.Count, 400); Assert.Greater(mitoyennes, 200, "un bourg où les maisons se touchent");
        }

        [Test]
        public void Chaque_etape_de_la_forteresse_se_compose()
        {
            var s = Site(); var vues = new HashSet<string>();
            using (var kit = new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>(RACINE + "Reglages/Kit.asset")))
            {
                foreach (var o in s.Ouvrages.Concat(s.Communs))
                {
                    if (o.Points != null || o.Sorte == "moulin") continue;
                    if (CiteDeMontagne.OBJETS.Contains(o.Sorte)) { Assert.IsTrue(kit.Connait(o.Sorte), o.Sorte); continue; }
                    var m = CiteDeMontagne.Ouvrage(kit, o, 7, out _); Assert.Greater(m.poses.Count, 0, o.Sorte); Assert.Greater(m.hauteurDuFaite, 1, o.Sorte); vues.Add(o.Sorte);
                }
                Assert.IsTrue(kit.Connait("roue_de_moulin"));
                var faux = Assert.Throws<InvalidOperationException>(() => CiteDeMontagne.Ouvrage(kit, new OuvrageDuSite { Sorte = "pagode" }, 1, out _)); StringAssert.Contains("pagode", faux.Message);
            }
            CollectionAssert.IsSubsetOf(new[] { "tour_carree", "donjon", "logis", "chapelle", "tour_ronde", "grosse_tour", "porte", "pont", "eglise", "clocher", "halle", "grenier", "four" }, vues);
            for (int e = 2; e <= s.EtapesDeLaForteresse.Length; e++) Assert.IsTrue(s.Ouvrages.Any(o => o.Tient(e) && !o.Tient(e - 1)), "l'étape " + e + " ne bâtit rien");
        }

        [Test]
        public void La_scene_de_la_savoie_est_au_build_avec_sa_camera_et_son_poste()
        {
            string scene = TerresAvecKit.Scenes["grande-12"]; Assert.AreEqual(CiteDeMontagne.SCENE, scene);
            var entree = EditorBuildSettings.scenes.SingleOrDefault(x => Path.GetFileNameWithoutExtension(x.path) == scene); Assert.IsNotNull(entree, scene + " absente du build"); Assert.IsTrue(entree.enabled);
            string texte = File.ReadAllText(entree.path);
            foreach (var type in new[] { typeof(CiteDeMontagne), typeof(PosteDeLaCite), typeof(CameraDeLaCite), typeof(VilleDeMontagne) })
            {
                string script = AssetDatabase.FindAssets(type.Name + " t:MonoScript").Select(AssetDatabase.GUIDToAssetPath).Single(p => Path.GetFileNameWithoutExtension(p) == type.Name);
                StringAssert.Contains(AssetDatabase.AssetPathToGUID(script), texte, type.Name + " manque à la scène");
            }
        }
    }
}
