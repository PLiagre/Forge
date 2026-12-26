using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne.Tests
{
    // Le plan à l'écran : ce que le monde juge d'une place se dit au joueur avec ses nombres, une maison brûlée laisse une ruine à sa taille,
    // un puits tient dans son lot, les malades restent au lit.
    public sealed class PlanDeLaCiteTests
    {
        const string PONT = "Assets/ForgeLocal3D/Pont/Tests/", KIT = "Assets/ForgeLocal3D/Montagne/Reglages/Kit.asset";
        static void Propre(string dit) { Assert.IsNull(TexteDuMonde.Interdit(dit), dit); Assert.IsNull(TexteDuMonde.SansUnite(dit), dit); foreach (string faute in new[] { "  ", "..", " .", " ,", ": \n" }) StringAssert.DoesNotContain(faute, dit); }
        static QuartiersLus Plan { get { var l = ClientQuartiers.Relire(File.ReadAllText(PONT + "quartiers-chambery.json")); Assert.IsTrue(l.Presente, l.Absence); return l.Donnees; } }

        static EndroitLu Endroit(string nom) { var e = ChantiersTests.Devis(nom).Endroit; Assert.IsNotNull(e, nom); return e; }

        [Test]
        public void Ce_que_le_plan_mesure_se_dit_au_joueur()
        {
            var p = Plan; Assert.AreEqual(ClientQuartiers.VUES, p.Vues.Count); int dites = 0; Propre(MotsDuPlan.Promettre(p.Attendu, p.Ans));
            foreach (var m in p.Maisons.Values) for (int v = 0; v < p.Vues.Count; v++) { string dit = MotsDuPlan.Mesurer(p.Vues[v].Vue, m.Mesures[v], p.Ans); if (p.Vues[v].Vue == ClientQuartiers.EAU) { Assert.IsNull(dit); continue; } dites++; Propre(dit); }
            Assert.Greater(dites, 2000); StringAssert.StartsWith("9,3\u00A0% de risque en 10 ans", MotsDuPlan.Mesurer(ClientQuartiers.FEU, 0.093, 10)); StringAssert.EndsWith("tous les 8 ans", MotsDuPlan.Mesurer(ClientQuartiers.FIEVRE, 1.25, 10)); StringAssert.EndsWith("presque jamais", MotsDuPlan.Mesurer(ClientQuartiers.FIEVRE, 0.01, 10));
        }

        [Test]
        public void Un_devis_dit_ce_que_vaut_la_place_et_ce_que_la_ville_y_gagne()
        {
            string Dire(string nom) { var e = Endroit(nom); string dit = MotsDuPlan.DireLEndroit(e); Propre(dit); Assert.AreEqual(nom == "puits" ? 1 : ClientQuartiers.VUES, MotsDuPlan.DeLEndroit(e).Count, nom); foreach (var (classe, quoi, mot) in MotsDuPlan.DeLEndroit(e)) { Assert.That(classe, Is.InRange(0, ClientQuartiers.MOTS - 1)); Propre(quoi); Propre(mot); } return dit; }
            var puits = Endroit("puits"); var neuf = puits.Points.Single(p => p.SouillureAvant < 0); long sauves = (long)Math.Round(puits.Avant.Morts - puits.Apres.Morts); Assert.Greater(sauves, 1);
            string dit = Dire("puits"); StringAssert.Contains(TexteDuMonde.Nombre(neuf.Habitants) + " habitants y boiraient.", dit); StringAssert.EndsWith(" : " + TexteDuMonde.Nombre(sauves) + " morts de moins.", dit); Assert.AreEqual(("Son eau", neuf.Mot), (MotsDuPlan.DeLEndroit(puits)[0].quoi, MotsDuPlan.DeLEndroit(puits)[0].mot));
            // Un four dans une maison qui n'en avait pas : le feu y devient pire, et rien d'autre.
            var four = Endroit("amenagement"); dit = Dire("amenagement"); StringAssert.Contains("Pire qu'aujourd'hui : le feu.", dit); StringAssert.DoesNotContain("Mieux", dit); foreach (var v in four.Vues) if (v.Vue == ClientQuartiers.FEU) (v.Classe, v.ClasseAvant) = (v.ClasseAvant, v.Classe); StringAssert.Contains("Mieux qu'aujourd'hui : le feu.", MotsDuPlan.DireLEndroit(four));
            // Une parcelle nue n'a rien à comparer : elle dit où l'on boirait.
            var nue = Endroit("accepte"); dit = Dire("accepte"); StringAssert.Contains("On boit au plus près : " + nue.Eau.Nom + ", à " + Math.Round(nue.Eau.M) + " m.", dit); StringAssert.DoesNotContain("qu'aujourd'hui", dit); Dire("atelier"); Dire("ruine");
            nue.Apres = nue.Avant; StringAssert.EndsWith("toute la ville : rien de changé.", MotsDuPlan.DireLEndroit(nue));
        }

        // Le volet garde la taille de ce qu'il dit, et l'étiquette d'une eau montre ses deux lignes.
        [Test]
        public void Le_volet_et_les_etiquettes_montrent_tous_leurs_mots()
        {
            var toile = new GameObject("Toile", typeof(Canvas));
            try
            {
                var volet = new FeuilletDeLaPlace(toile.transform, 580); Assert.IsFalse(volet.Montre); foreach (string nom in new[] { "accepte", "puits", "amenagement" }) { var e = Endroit(nom); volet.Montrer(e); Assert.IsTrue(volet.Montre); StringAssert.Contains(MotsDuPlan.DireLEndroit(e), volet.Texte); foreach (var (_, quoi, mot) in MotsDuPlan.DeLEndroit(e)) { StringAssert.Contains(quoi, volet.Texte); StringAssert.Contains(mot, volet.Texte); } }
                volet.Montrer(null); Assert.IsFalse(volet.Montre); Assert.AreEqual("", volet.Texte);
                var papier = new EtiquetteDeLieu(toile.transform, "Puits de la rue Basse\nInfecte, 3 295 habitants", Color.red); var texte = toile.GetComponentsInChildren<Text>().Single(t => t.text == papier.Mots); var place = texte.rectTransform.rect;
                Assert.GreaterOrEqual(place.height, texte.preferredHeight); Assert.GreaterOrEqual(place.width, texte.preferredWidth); Assert.Greater(papier.Taille.x, place.width); Assert.Greater(papier.Taille.y, place.height); Assert.Greater(texte.preferredHeight, 2 * texte.fontSize, "deux lignes");
            }
            finally { UnityEngine.Object.DestroyImmediate(toile); }
        }

        // Ce qui reste d'une maison brûlée tient sur son emprise, sous son mur, quelle qu'ait été la maison.
        [Test]
        public void Chaque_maison_laisse_une_ruine_a_sa_taille()
        {
            var lots = CiteDeMontagneTests.Batis(); var voisins = new CiteDeMontagne.Voisinage(lots); int vues = 0; var fautes = new List<string>();
            using (var kit = new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>(KIT)))
                foreach (var l in lots.Where((_, i) => i % 5 == 0))
                {
                    var f = CiteDeMontagne.Fiche(l, l.Niveau, voisins, CiteDeMontagneTests.Sol); var m = CompositionDeMaison.Composer(kit, f); var r = Ouvrages.Ruine(kit, 7, f, m); vues++; if (r.poses.Count == 0) fautes.Add(l.Rang + " : rien n'en reste");
                    foreach (var p in r.poses) if (p.ou.x < -1.5f || p.ou.z < -1.5f || p.ou.x > f.largeur + 1.5f || p.ou.z > f.profondeur + 1.5f || p.ou.y > m.hauteurDuMur) { fautes.Add(l.Rang + " : " + kit.Piece(p.piece).nom + " en " + p.ou); break; }
                }
            Assert.Greater(vues, 80); Assert.IsEmpty(fautes, string.Join("\n", fautes.Take(6)));
        }

        // Les bois tombés sont à la même place à chaque niveau de détail : ils ne sautent pas quand on s'approche.
        [Test]
        public void Les_bois_d_une_ruine_restent_en_place_a_chaque_niveau()
        {
            var pieces = AssetDatabase.LoadAssetAtPath<KitDeMontagne>(KIT).pieces.Where(p => p.nom.StartsWith("decombres_", StringComparison.Ordinal)).ToList(); Assert.AreEqual(3, pieces.Count); var fautes = new List<string>();
            foreach (var p in pieces)
            {
                var fin = p.maillages[0].vertices;
                for (int n = 1; n < KitDeMontagne.NIVEAUX; n++) { var hauts = p.maillages[n].vertices.Where(v => v.y > 0.4f).ToList(); Assert.Greater(hauts.Count, 8, p.nom); float loin = hauts.Max(v => fin.Min(w => Vector3.Distance(v, w))); if (loin > 0.15f) fautes.Add(p.nom + ", niveau " + n + " : un bois à " + loin.ToString("0.00") + " m de sa place"); }
            }
            Assert.IsEmpty(fautes, string.Join("\n", fautes));
        }

        // Un puits se creuse au bord de la rue, dans la largeur de son lot, sur chaque parcelle libre.
        [Test]
        public void Un_puits_creuse_tient_dans_son_lot()
        {
            var batis = new HashSet<int>(CiteDeMontagneTests.Batis().Select(l => l.Rang)); int libres = 0;
            foreach (var l in CiteDeMontagneTests.Site().Lots.Where(l => !batis.Contains(l.Rang)))
            {
                var puits = CiteDeMontagne.PuitsDuLot(l); Vector2 q = puits.Milieu - l.A; float x = Vector2.Dot(q, l.Vers), z = Vector2.Dot(q, l.VersLeFond); libres++; Assert.AreEqual(l.Largeur / 2, x, 0.01f, "lot " + l.Rang); Assert.That(z, Is.InRange(0.5f, l.Profondeur), "lot " + l.Rang); Assert.AreEqual(ClientCite.PUITS, puits.Sorte);
            }
            Assert.Greater(libres, 200);
        }
    }
}
