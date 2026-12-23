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

        // Un champ est fait de lanières, chacune avec son tirage : c'est lui qui dit où poussent les blés et dans quel ordre on les fauche. Le
        // potager d'une cour, travaillé lui aussi, n'en a pas.
        [Test]
        public void Les_bles_poussent_dans_les_champs_et_jamais_dans_un_potager()
        {
            Sol(0, 0); var s = Site(); const int n = ReliefDuSite.COTE; float t = relief.largeur / n; int bles = 0, potagers = 0; var lanieres = new HashSet<int>();
            bool Dedans(Vector2[] c, Vector2 p) { bool d = false; for (int i = 0, j = c.Length - 1; i < c.Length; j = i++) if (c[i].y > p.y != c[j].y > p.y && p.x < (c[j].x - c[i].x) * (p.y - c[i].y) / (c[j].y - c[i].y) + c[i].x) d = !d; return d; }
            for (int o = 0; o < relief.masques.Length; o++)
            {
                float4 m = relief.masques[o]; var c = relief.cultures[o]; if (Mathf.Max(c.r / 255f, c.g / 255f, m.w) < 0.3f || m.x > 0.05f) continue;
                var p = new Vector2(relief.coin.x + (o % n + 0.5f) * t, relief.coin.y + (o / n + 0.5f) * t); bool champ = s.Champs.Any(q => Dedans(q.Contour, p));
                Assert.AreEqual(champ, m.z > 1, champ ? "une lanière sans blé, en " + p : "du blé dans un potager, en " + p);
                if (champ) { bles++; lanieres.Add(Mathf.RoundToInt(m.z * 500)); } else potagers++;
            }
            Assert.Greater(bles, 100000, "presque pas de champs"); Assert.Greater(potagers, 200, "aucun potager jugé"); Assert.Greater(lanieres.Count, 60, "des lanières toutes pareilles");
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

        // ---------- Les objets de la vie courante ----------

        static RangementDeLaCite Ranger(KitCharge kit, int etape = 1)
        {
            var s = Site(); var batis = Batis(); var voisins = new CiteDeMontagne.Voisinage(batis); var maisons = batis.ToDictionary(l => l.Rang, l => CompositionDeMaison.Composer(kit, CiteDeMontagne.Fiche(l, l.Niveau, voisins, Sol)));
            return new RangementDeLaCite(s, kit, batis, voisins, l => maisons[l.Rang], Sol, new float2[0]).Ranger(etape, 1);
        }
        static KitCharge Kit() => new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>(RACINE + "Reglages/Kit.asset"));
        static float2 P(Vector2 v) => new float2(v.x, v.y);
        // De combien un point est dans le rectangle d'un lot, de sa façade à cette profondeur ; négatif dehors.
        static float Dedans(LotDuSite l, float2 p, float profondeur) { float2 q = p - P(l.A); float x = math.dot(q, P(l.Vers)), z = math.dot(q, P(l.VersLeFond)); return math.min(math.min(x, l.Largeur - x), math.min(z, profondeur - z)); }

        // Ni sur une parcelle libre, ni dans une maison, ni au milieu d'une rue, ni l'un dans l'autre, ni en l'air.
        [Test]
        public void Aucun_objet_n_encombre_une_parcelle_libre_ni_une_rue_ni_un_autre()
        {
            using (var kit = Kit())
            {
                var s = Site(); var batis = new HashSet<int>(Batis().Select(l => l.Rang)); var rangement = Ranger(kit); var objets = rangement.Details; var poses = objets.Where(d => !d.mural).ToArray(); Assert.Greater(poses.Length, 1500);
                foreach (var d in objets) Assert.IsTrue(kit.Connait(d.piece), d.piece);
                var libres = s.Lots.Where(l => !batis.Contains(l.Rang)).ToArray(); Assert.Greater(libres.Length, 200);
                foreach (var d in poses)
                {
                    float2 p = d.ou.xz; string qui = d.piece + " (" + d.raison + ") en " + p; Assert.AreEqual(Sol(p.x, p.y), d.ou.y, 0.75f, qui + " flotte ou s'enterre");
                    foreach (var l in libres) Assert.Less(Dedans(l, p, l.Fond), 0, qui + " encombre la parcelle libre " + l.Rang);
                    foreach (var l in s.Lots) if (batis.Contains(l.Rang)) Assert.Less(Dedans(l, p, l.Profondeur), 0.06f, qui + " est dans la maison " + l.Rang);
                    if (d.raison == "marché" || d.raison == "halle" || d.raison == "château") continue;
                    foreach (var r in s.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++)
                    {
                        float2 a = new float2(r.Axe[i].x, r.Axe[i].y), e = new float2(r.Axe[i + 1].x, r.Axe[i + 1].y) - a; float loin = math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.lengthsq(e)));
                        Assert.Greater(loin, math.min(1.1f, r.LargeurM / 2 - 0.9f), qui + " barre " + r.Nom);
                    }
                }
                foreach (var r in s.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) { var m = (r.Axe[i] + r.Axe[i + 1]) / 2; Assert.IsFalse(rangement.Tient(new float2(m.x, m.y), 0.4f), "le milieu de " + r.Nom + " accepte un objet"); }
                for (int i = 0; i < poses.Length; i++) for (int j = i + 1; j < poses.Length; j++) if (math.distancesq(poses[i].ou.xz, poses[j].ou.xz) < 0.09f) Assert.Fail(poses[i].piece + " et " + poses[j].piece + " se chevauchent en " + poses[i].ou);
            }
        }

        // Le bois est près d'une porte, le grain au grenier, la marchandise au marché, la torche aux portes de la ville.
        [Test]
        public void Chaque_objet_est_la_ou_son_usage_le_met()
        {
            using (var kit = Kit())
            {
                var s = Site(); var batis = Batis(); var voisins = new CiteDeMontagne.Voisinage(batis); var rangement = Ranger(kit); var objets = rangement.Details;
                var portes = batis.Select(l => { var m = CompositionDeMaison.Composer(kit, CiteDeMontagne.Fiche(l, l.Niveau, voisins, Sol)); return P(l.A) + P(l.Vers) * m.porte.x; }).ToArray();
                var bois = objets.Where(d => d.piece.StartsWith("buches") && d.raison == "porte").ToArray(); Assert.Greater(bois.Length, 120); foreach (var d in bois) Assert.Less(portes.Min(p => math.distance(p, d.ou.xz)), 4.6f, "du bois loin de toute porte, en " + d.ou);
                foreach (var c in s.Communs.Where(c => c.Sorte == "grenier" || c.Sorte == "moulin")) Assert.GreaterOrEqual(objets.Count(d => d.piece.StartsWith("sac") && math.distance(d.ou.xz, P(c.Milieu)) < 7), 5, c.Nom + " sans sacs");
                var place = s.Place; bool Dans(float2 p) { bool d = false; for (int i = 0, j = place.Length - 1; i < place.Length; j = i++) if (place[i].y > p.y != place[j].y > p.y && p.x < (place[j].x - place[i].x) * (p.y - place[i].y) / (place[j].y - place[i].y) + place[i].x) d = !d; return d; }
                var etals = objets.Where(d => d.piece.StartsWith("etal")).ToArray(); Assert.Greater(etals.Length, 20); foreach (var d in etals) Assert.IsTrue(Dans(d.ou.xz), "un étal hors de la place, en " + d.ou);
                Assert.Greater(objets.Count(d => (d.piece.StartsWith("casier") || d.piece.StartsWith("caisse") || d.piece == "tonneau") && Dans(d.ou.xz)), 15, "un marché sans réserves");
                foreach (var (nom, ou) in s.Enceintes[0].Portes) Assert.AreEqual(4, rangement.Flammes.Count(f => math.distance(f.xz, P(ou)) < 8), nom + " : une torche de chaque côté, dehors et dedans");
                Assert.AreEqual(rangement.Flammes.Count, objets.Count(d => d.piece == "torche")); Assert.AreEqual(1, objets.Count(d => d.piece == "drapeau")); Assert.GreaterOrEqual(objets.Count(d => d.piece == "etendard"), 6);
                foreach (string piece in new[] { "echelle", "outils", "linge", "meule", "foin", "charrette", "charrette_de_foin", "billot", "ruches", "brouette", "banc", "seau", "pots" }) Assert.Greater(objets.Count(d => d.piece == piece), 2, piece + " : presque absent de la cité");
                // Une forteresse agrandie se pare aussi, et le même site rend toujours les mêmes objets.
                Assert.Greater(Ranger(kit, 5).Flammes.Count, rangement.Flammes.Count); var encore = Ranger(kit).Details; CollectionAssert.AreEqual(objets, encore);
            }
        }

        // Le vent n'emporte pas une étoffe : elle tient à son attache et ne bouge qu'à son bout libre. Une denrée, elle, ne bouge pas.
        [Test]
        public void Une_etoffe_tient_a_son_attache_et_flotte_a_son_bout()
        {
            using (var kit = Kit())
            {
                int couleurs = kit.Matieres.Indice("couleurs");
                foreach (var (piece, tient, flotte) in new[] { ("etendard", new Func<float3, bool>(p => p.y > -0.1f), new Func<float3, bool>(p => p.y < -2.2f)), ("drapeau", p => p.x < 0.05f, p => p.x > 1.7f), ("linge", p => p.y > 1.8f, p => p.y < 0.9f) })
                    for (int k = 0; k < KitDeMontagne.NIVEAUX; k++)
                    {
                        var t = kit.Lire(kit.Rang(piece), k); int tenus = 0, libres = 0;
                        for (int v = t.sommet; v < t.sommet + t.sommets; v++)
                        {
                            if (kit.couches[v] != couleurs || kit.etats[v].a == 0 && !tient(kit.positions[v])) continue;
                            if (tient(kit.positions[v])) { tenus++; Assert.Less(kit.etats[v].a, 26, piece + " " + k + " se détache en " + kit.positions[v]); } else if (flotte(kit.positions[v])) { libres++; Assert.Greater(kit.etats[v].a, 100, piece + " " + k + " est raide en " + kit.positions[v]); }
                        }
                        Assert.Greater(tenus, 1, piece + " " + k); Assert.Greater(libres, 1, piece + " " + k);
                    }
                foreach (string piece in new[] { "casier_0", "panier_0", "pots", "enseigne_0" }) { var t = kit.Lire(kit.Rang(piece), 0); for (int v = t.sommet; v < t.sommet + t.sommets; v++) if (kit.couches[v] == couleurs) Assert.AreEqual(0, kit.etats[v].a, piece + " bouge au vent"); }
            }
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
