using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // Ce que la ville fait de ses terrains vides : chaque quartier y met ce dont il vit, et rien n'y prend la place d'une rue, d'une
    // parcelle, d'un mur ou de l'eau. Le terrain se rejuge ici sur les tracés du site, sans la grille qui a servi à choisir.
    public sealed class ScenesDeLaCiteTests
    {
        const string RACINE = "Assets/ForgeLocal3D/Montagne/";
        static ScenesDeLaCite scenes;
        internal static ScenesDeLaCite Scenes() { if (scenes != null) return scenes; var batis = new HashSet<int>(CiteDeMontagneTests.Batis().Select(l => l.Rang)); return scenes = new ScenesDeLaCite(CiteDeMontagneTests.Site(), l => batis.Contains(l.Rang)); }
        // Ce qui se range dans la ville du premier jour : ses scènes, et les friches de toutes ses parcelles vides.
        internal static List<Scene> Occupes() => Scenes().Scenes.Concat(Scenes().Friches.OrderBy(f => f.Key).SelectMany(f => f.Value)).ToList();
        internal static IEnumerable<float2> Arbres() => Scenes().Arbres.Concat(Occupes().SelectMany(q => q.arbres)).Select(a => a.ou);
        static KitCharge Kit() => new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>(RACINE + "Reglages/Kit.asset"));

        static float2 P(Vector2 v) => new float2(v.x, v.y);
        static float2 P(Vector3 v) => new float2(v.x, v.y);
        static bool Dedans(IReadOnlyList<Vector2> c, float2 p) { bool d = false; for (int i = 0, j = c.Count - 1; i < c.Count; j = i++) if (c[i].y > p.y != c[j].y > p.y && p.x < (c[j].x - c[i].x) * (p.y - c[i].y) / (c[j].y - c[i].y) + c[i].x) d = !d; return d; }
        static float Loin(float2 p, float2 a, float2 b) { float2 e = b - a; return math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e)))); }

        // Ce qui tient ce point, ou null : une rue, une parcelle libre ou bâtie, la place, un champ, l'eau, un mur d'aucune étape.
        static string Retenu(SiteLu s, float2 p, float marge)
        {
            foreach (var r in s.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++) if (Loin(p, P(r.Axe[i]), P(r.Axe[i + 1])) < r.LargeurM / 2 + marge) return r.Nom;
            foreach (var l in s.Lots) { float2 q = p - P(l.A); float x = math.dot(q, P(l.Vers)), z = math.dot(q, P(l.VersLeFond)); if (x > -marge && x < l.Largeur + marge && z > -marge && z < l.Fond + marge) return "le lot " + l.Rang; }
            if (Dedans(s.Place, p)) return "la place"; foreach (var c in s.Champs) if (Dedans(c.Contour, p)) return "un champ de " + c.Culture;
            for (int i = 0; i + 1 < s.Eau.Length; i++) if (Loin(p, P(s.Eau[i]), P(s.Eau[i + 1])) < s.LargeurDeLEau / 2 + marge) return "la rivière";
            // Un mur prend son épaisseur à la gauche de son tracé.
            foreach (var e in s.Enceintes) for (int i = 0; i + 1 < e.Contour.Length; i++) { float2 a = P(e.Contour[i]), d = math.normalize(P(e.Contour[i + 1]) - a), q = p - a; float x = math.dot(q, d), z = math.dot(q, new float2(-d.y, d.x)); if (x > 0 && x < math.distance(a, P(e.Contour[i + 1])) && z > -marge && z < Ouvrages.EPAISSEUR) return "un mur"; }
            return null;
        }

        [Test]
        public void Chaque_scene_est_sur_un_sol_que_rien_ne_retient()
        {
            var s = CiteDeMontagneTests.Site(); var toutes = Scenes().Scenes; Assert.Greater(toutes.Count, 80); int points = 0;
            foreach (var q in toutes)
                for (float z = 0; z <= q.fond; z += 1) for (float x = 0; x <= q.largeur; x += 1) { float2 p = q.Ici(x, z); points++; string retenu = Retenu(s, p, 0.2f); Assert.IsNull(retenu, q.sorte + " en " + q.coin + " prend " + retenu); }
            Assert.Greater(points, 5000);
            for (int i = 0; i < toutes.Count; i++) for (int j = i + 1; j < toutes.Count; j++)
                {
                    // Deux rectangles se séparent toujours le long d'un de leurs côtés.
                    var a = toutes[i]; var b = toutes[j]; if (math.distance(a.Milieu, b.Milieu) > 45) continue; bool separes = false;
                    foreach (var (u, v) in new[] { (a, b), (b, a) }) foreach (bool long_ in new[] { true, false })
                        {
                            float2 axe = long_ ? u.sens : u.VersLeFond; float fin = long_ ? u.largeur : u.fond; var c = new[] { v.Ici(0, 0), v.Ici(v.largeur, 0), v.Ici(0, v.fond), v.Ici(v.largeur, v.fond) }.Select(p => math.dot(p - u.coin, axe)).ToArray(); if (c.Max() < 0.01f || c.Min() > fin - 0.01f) separes = true;
                        }
                    Assert.IsTrue(separes, a.sorte + " et " + b.sorte + " se chevauchent en " + a.coin);
                }
        }

        // Un quartier se reconnaît à ce qu'il fait de sa terre : les cuves chez les tanneurs, les rames chez les tisserands, les tombes
        // chez les clercs, les cabanes au pied du mur des pauvres.
        [Test]
        public void Chaque_quartier_a_les_scenes_qui_le_disent()
        {
            var s = CiteDeMontagneTests.Site(); var toutes = Scenes().Scenes; Assert.IsNotEmpty(s.Zones);
            foreach (var q in toutes) { Assert.AreEqual(s.Zones[q.zone].Classe, q.classe); var chez = s.Zones.FirstOrDefault(z => Dedans(z.Contour, q.Milieu)); Assert.IsTrue(chez == null || chez == s.Zones[q.zone], q.sorte + " de " + s.Zones[q.zone].Nom + " chez " + chez?.Nom); }
            foreach (var classe in s.Zones.Select(z => z.Classe).Distinct())
            {
                CollectionAssert.Contains(ScenesDeLaCite.Classes, classe); var ici = toutes.Where(q => q.classe == classe).ToList(); Assert.IsNotEmpty(ScenesDeLaCite.PremiersDe(classe));
                foreach (string dite in ScenesDeLaCite.PremiersDe(classe)) Assert.IsTrue(ici.Any(q => q.sorte == dite), classe + " sans " + dite);
            }
            foreach (var (sorte, classe) in new[] { ("tannage", "tanneurs"), ("cimetière", "clercs"), ("cabanes", null), ("jardin noble", null) }) if (classe != null) Assert.IsTrue(toutes.Where(q => q.sorte == sorte).All(q => q.classe == classe), sorte + " hors de chez les " + classe);
            foreach (var q in toutes.Where(q => q.sorte == "cabanes")) Assert.IsTrue(q.mur.HasValue && q.classe != "nobles" && q.classe != "marchands", "des cabanes sans mur, ou chez le riche");
            // D'une classe à l'autre, le lot de scènes change.
            var lots = s.Zones.Select(z => z.Classe).Distinct().Select(c => string.Join(",", toutes.Where(q => q.classe == c).Select(q => q.sorte).Distinct().OrderBy(n => n))).ToList(); CollectionAssert.AllItemsAreUnique(lots);
        }

        // Une parcelle vide n'est pas une pelouse : ses voisins s'en servent, chacun selon son quartier, et sans en sortir.
        [Test]
        public void Une_friche_tient_dans_sa_parcelle()
        {
            var s = CiteDeMontagneTests.Site(); var batis = new HashSet<int>(CiteDeMontagneTests.Batis().Select(l => l.Rang)); var vides = s.Lots.Where(l => !batis.Contains(l.Rang)).ToList(); var friches = Scenes().Friches; Assert.Greater(vides.Count, 200);
            CollectionAssert.IsSubsetOf(friches.Keys, vides.Select(l => l.Rang)); Assert.Greater(friches.Count, vides.Count * 0.85f, "des parcelles vides où rien ne pousse");
            foreach (var l in vides.Where(l => friches.ContainsKey(l.Rang)))
            {
                (float x, float z) Chez(float2 p) { float2 q = p - P(l.A); return (math.dot(q, P(l.Vers)), math.dot(q, P(l.VersLeFond))); } var ici = friches[l.Rang]; float avant = 0;
                foreach (var q in ici)
                {
                    Assert.AreEqual(l.Rang, q.lot); Assert.AreEqual(l.Classe, q.classe); CollectionAssert.Contains(ScenesDeLaCite.UsagesDe(l.Classe), q.sorte); Assert.IsTrue(q.choses.Count + q.arbres.Count > 0, q.sorte + " vide sur le lot " + l.Rang);
                    foreach (var coin in new[] { q.Ici(0, 0), q.Ici(q.largeur, 0), q.Ici(0, q.fond), q.Ici(q.largeur, q.fond) }) { var (x, z) = Chez(coin); Assert.IsTrue(x > 0.1f && x < l.Largeur - 0.1f && z > 0.1f && z < l.Fond - 0.1f, q.sorte + " déborde du lot " + l.Rang); }
                    foreach (var p in q.choses.Select(c => c.ou).Concat(q.arbres.Select(a => a.ou))) { var (x, z) = Chez(p); Assert.IsTrue(x > 0 && x < l.Largeur && z > 0 && z < l.Fond, q.sorte + " : une chose hors du lot " + l.Rang); }
                    float debut = Chez(q.Ici(0, 0)).z; Assert.Greater(debut, avant); avant = Chez(q.Ici(0, q.fond)).z;
                }
                CollectionAssert.AllItemsAreUnique(ici.Select(q => q.sorte));
            }
            foreach (string classe in vides.Select(l => l.Classe).Distinct()) { var ici = friches.Values.SelectMany(f => f).Where(q => q.classe == classe).ToList(); if (ici.Count > 12) Assert.Greater(ici.Select(q => q.sorte).Distinct().Count(), 3, classe + " : toujours la même friche"); }
        }

        // Une maison, un chantier, un puits, une ruine ou une simple promesse chasse la friche de sa parcelle ; ailleurs, elle reste.
        [Test]
        public void Le_monde_prend_une_parcelle_a_sa_friche()
        {
            var c = new CiteLue(); Assert.IsEmpty(CiteDeMontagne.Pris(c));
            c.Maisons.Add(new MaisonDeLot { Lot = 3 }); c.Ruines.Add(new RuineLue { Lot = 5 }); c.Puits.Add(7); c.Chantiers.Add(new ChantierLu { Ouvrage = ClientCite.MAISON, Lot = 11 }); c.Chantiers.Add(new ChantierLu { Ouvrage = ClientCite.ENCEINTE, Lot = -1 }); c.Promis.Add((ClientCite.MAISON, 13)); c.Promis.Add((ClientCite.FORTERESSE, -1));
            CollectionAssert.AreEquivalent(new[] { 3, 5, 7, 11, 13 }, CiteDeMontagne.Pris(c));
        }

        // Un sentier va d'une porte à une rue, sans passer une maison, une cour, un mur ni l'eau, et sans traverser ce qu'on a clos.
        [Test]
        public void Un_sentier_mene_a_la_rue_sans_rien_traverser()
        {
            var s = CiteDeMontagneTests.Site(); var traces = Scenes().Sentiers.Traces; Assert.Greater(traces.Count, 120); var toutes = Scenes().Scenes; var points = traces.SelectMany(t => t).ToList(); Assert.Greater(points.Count, 1200);
            bool ALaRue(float2 p) => Dedans(s.Place, p) || s.Rues.Any(r => { for (int i = 0; i + 1 < r.Axe.Length; i++) if (Loin(p, P(r.Axe[i]), P(r.Axe[i + 1])) < r.LargeurM / 2 + 1.2f) return true; return false; });
            foreach (var t in traces)
            {
                float2 fin = t[t.Length - 1].ou; Assert.IsTrue(ALaRue(fin) || traces.Any(u => u != t && u.Any(q => math.distance(q.ou, fin) < 1.6f)), "un sentier s'arrête nulle part en " + fin); Assert.IsTrue(t.All(p => p.use > 0.4f && p.use <= 0.9f));
                foreach (var p in t)
                {
                    foreach (var l in s.Lots) { float2 q = p.ou - P(l.A); float x = math.dot(q, P(l.Vers)), z = math.dot(q, P(l.VersLeFond)); Assert.IsFalse(x > 0.4f && x < l.Largeur - 0.4f && z > 0.6f && z < l.Fond - 0.4f, "un sentier traverse le lot " + l.Rang + " en " + p.ou); }
                    for (int i = 0; i + 1 < s.Eau.Length; i++) if (Loin(p.ou, P(s.Eau[i]), P(s.Eau[i + 1])) < s.LargeurDeLEau / 2) Assert.IsTrue(s.Ponts.Any(q => math.distance(P(q.Milieu), p.ou) < q.Arches * Ouvrages.ARCHE / 2 + 17), "un sentier marche sur l'eau en " + p.ou);
                    foreach (var c in toutes) { float2 q = p.ou - c.coin; float x = math.dot(q, c.sens), z = math.dot(q, c.VersLeFond); Assert.IsFalse(x > 1 && x < c.largeur - 1 && z > 1 && z < c.fond - 1, "un sentier traverse " + c.sorte + " en " + p.ou); }
                }
            }
        }

        [Test]
        public void Le_meme_site_a_toujours_les_memes_scenes()
        {
            var batis = new HashSet<int>(CiteDeMontagneTests.Batis().Select(l => l.Rang)); var encore = new ScenesDeLaCite(CiteDeMontagneTests.Site(), l => batis.Contains(l.Rang)); var avant = Scenes();
            Assert.AreEqual(avant.Scenes.Count, encore.Scenes.Count); for (int i = 0; i < avant.Scenes.Count; i++) { Assert.AreEqual(avant.Scenes[i].coin, encore.Scenes[i].coin); CollectionAssert.AreEqual(avant.Scenes[i].choses, encore.Scenes[i].choses); CollectionAssert.AreEqual(avant.Scenes[i].arbres, encore.Scenes[i].arbres); }
            CollectionAssert.AreEqual(avant.Arbres, encore.Arbres); CollectionAssert.AreEqual(avant.Sentiers.Traces.SelectMany(t => t), encore.Sentiers.Traces.SelectMany(t => t)); CollectionAssert.AreEqual(avant.Friches.Keys, encore.Friches.Keys); foreach (int l in avant.Friches.Keys) CollectionAssert.AreEqual(avant.Friches[l].SelectMany(q => q.choses), encore.Friches[l].SelectMany(q => q.choses));
        }

        // Un arbre pousse où rien ne passe, et la ville close en a : ses terrains vides ne sont pas des pelouses.
        [Test]
        public void Un_arbre_pousse_ou_rien_ne_passe()
        {
            var s = CiteDeMontagneTests.Site(); var arbres = Scenes().Arbres.Concat(Scenes().Scenes.SelectMany(q => q.arbres)).ToList(); var modeles = AssetDatabase.LoadAssetAtPath<ArbresDeMontagne>(RACINE + "Reglages/Arbres.asset");
            foreach (var a in arbres) { string retenu = Retenu(s, a.ou, 0.1f); Assert.IsNull(retenu, a.espece + " en " + a.ou + " pousse sur " + retenu); Assert.IsNotEmpty(modeles.Variantes(a.espece)); }
            Assert.Greater(arbres.Count(a => Dedans(s.Enceintes[0].Contour, a.ou)), 200, "une ville close presque sans arbres"); Assert.Greater(arbres.Select(a => a.espece).Distinct().Count(), 5);
        }

        // Une haie, une clôture, un rang de choux suit la terre : aucun de ses bouts ne flotte ni ne s'enterre.
        [Test]
        public void Un_rang_suit_la_terre()
        {
            using (var kit = Kit())
            {
                foreach (var c in Occupes().SelectMany(q => q.choses)) Assert.IsTrue(kit.Connait(c.piece), c.piece);
                var modules = CiteDeMontagneTests.Ranger(kit).Details.Where(d => d.pente != 0).ToList(); Assert.Greater(modules.Count(d => d.friche), 800); Assert.Greater(modules.Count(d => d.raison == "potager" && !d.friche), 800);
                foreach (var d in modules) { var p = kit.Piece(kit.Rang(d.piece)); math.sincos(math.radians(d.cap), out float s, out float c); foreach (float x in new[] { p.bas.x, p.haut.x }) Assert.AreEqual(CiteDeMontagneTests.Sol(d.ou.x + c * x, d.ou.z - s * x), d.ou.y + d.pente * x, 0.02f, d.piece + " en " + d.ou); }
            }
        }

        // Un jardin est bêché, une cour de tanneur foulée, un sentier usé : le sol dit ce qu'on y fait.
        [Test]
        public void Le_sol_dit_ce_qu_on_y_fait()
        {
            var toutes = Scenes().Scenes; var sol = ReliefDuSite.Faire(CiteDeMontagneTests.Site(), CiteDeMontagneTests.Batis(), toutes.SelectMany(q => q.Aires).ToList(), Scenes().Sentiers); float t = sol.largeur / ReliefDuSite.COTE;
            half4 Masque(float2 p) { int2 i = (int2)((p - (float2)sol.coin) / t); return sol.masques[i.y * ReliefDuSite.COTE + i.x]; }
            var jardins = toutes.Where(q => q.sorte == "potager").ToList(); var cuves = toutes.Where(q => q.sorte == "tannage").ToList(); Assert.Greater(jardins.Count, 8); Assert.IsNotEmpty(cuves);
            foreach (var q in jardins) Assert.Greater((float)Masque(q.Milieu).w, 0.6f, "un potager en herbe en " + q.coin); foreach (var q in cuves) Assert.Greater((float)Masque(q.Milieu).x, 0.45f, "des cuves dans l'herbe en " + q.coin);
            var pas = Scenes().Sentiers.Traces.SelectMany(q => q).ToList(); Assert.Greater(pas.Average(p => (float)Masque(p.ou).x), 0.42f, "des sentiers qu'on ne voit pas");
        }
    }
}
