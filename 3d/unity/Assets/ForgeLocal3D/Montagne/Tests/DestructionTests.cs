using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Montagne.Destruction;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // Preuves unitaires de la destruction physique complète : découpe 3D de tout bâtiment du kit
    // (maisons, murailles, tours, donjon, porte, chapelle, halle, grenier, clôture), solidification
    // volumétrique, calcul des masses physiques, graphe d'intégrité et effondrement gravitaire,
    // balistique parabolique et atténuation de souffle, compilation du shader d'explosion.
    public sealed class DestructionTests
    {
        const string RACINE = "Assets/ForgeLocal3D/Montagne/";

        static KitDeMontagne ChargerKit()
        {
            var k = AssetDatabase.LoadAssetAtPath<KitDeMontagne>(RACINE + "Reglages/Kit.asset");
            Assert.IsNotNull(k, "Kit.asset absent");
            return k;
        }

        [Test]
        public void Le_shader_d_explosion_compile_sans_erreur()
        {
            var shader = AssetDatabase.LoadAssetAtPath<Shader>(RACINE + "Destruction/EffetDestruction.shader");
            Assert.IsNotNull(shader, "EffetDestruction.shader absent");
            var mat = new Material(shader);
            try
            {
                Assert.Greater(mat.passCount, 0);
                for (int p = 0; p < mat.passCount; p++) ShaderUtil.CompilePass(mat, p, true);
                var erreurs = ShaderUtil.GetShaderMessages(shader)
                    .Where(m => m.severity == UnityEditor.Rendering.ShaderCompilerMessageSeverity.Error)
                    .Select(m => m.message + " (ligne " + m.line + ")").ToArray();
                Assert.IsEmpty(erreurs, "Erreurs de compilation shader : " + string.Join(" ; ", erreurs));
                Assert.IsFalse(ShaderUtil.ShaderHasError(shader));
            }
            finally { UnityEngine.Object.DestroyImmediate(mat); }
        }

        static IEnumerable<TestCaseData> TousLesBatimentsDestructibles()
        {
            TestCaseData Cas(string nom, Func<KitCharge, MaisonComposee> f) => new TestCaseData(f).SetName("Tout_batiment_se_partitionne_en_cellules_valides(" + nom + ")");
            yield return Cas("maison_bois_chaume", k => CompositionDeMaison.Composer(k, new FicheDeMaison { graine = 11, niveau = 1, largeur = 6.2f, profondeur = 8.4f, etages = 0, usage = UsageDeMaison.Logis, pignonSurRue = true }));
            yield return Cas("maison_colombages", k => CompositionDeMaison.Composer(k, new FicheDeMaison { graine = 22, niveau = 2, largeur = 7.5f, profondeur = 9.2f, etages = 1, usage = UsageDeMaison.Echoppe, pignonSurRue = true }));
            yield return Cas("maison_pierre_ardoise", k => CompositionDeMaison.Composer(k, new FicheDeMaison { graine = 33, niveau = 3, largeur = 8.4f, profondeur = 9.0f, etages = 2, usage = UsageDeMaison.Logis, pignonSurRue = false }));
            yield return Cas("courtine_pierre", k => Ouvrages.Courtine(k, 6, 44, _ => 0f, false));
            yield return Cas("courtine_hourdee", k => Ouvrages.Courtine(k, 6, 45, _ => 0f, true));
            yield return Cas("tour_ronde", k => Ouvrages.TourRonde(k, 55, 3, false, true));
            yield return Cas("donjon_carre", k => Ouvrages.TourCarree(k, 66, 5, 4, true, true));
            yield return Cas("porte_fortifiee", k => Ouvrages.Porte(k, 77, 3, false, true));
            yield return Cas("chapelle", k => Ouvrages.Chapelle(k, 88, 3, true));
            yield return Cas("halle_marche", k => Ouvrages.Halle(k, 99, 4));
            yield return Cas("grenier", k => Ouvrages.Grenier(k, 111));
            yield return Cas("four", k => Ouvrages.Four(k, 112));
            yield return Cas("cloture", k => Ouvrages.Cloture(k, "pieux", 6, 113, 2, _ => 0f));
        }

        [TestCaseSource(nameof(TousLesBatimentsDestructibles))]
        public void Tout_batiment_se_partitionne_en_cellules_valides(Func<KitCharge, MaisonComposee> creer)
        {
            using (var kit = new KitCharge(ChargerKit()))
            {
                var maison = creer(kit);
                var complet = DecoupeMaillage.ExtraireDuKit(kit, maison, 1, new float4(-0.5f));
                Assert.IsFalse(complet.EstVide, "maillage complet vide");

                var cellules = DecoupeMaillage.PartitionnerEnCellules(complet, kit.Matieres, 2.8f, 42, 42);
                Assert.GreaterOrEqual(cellules.Count, 2, "le bâtiment doit se découper en plusieurs cellules destructibles");

                int totalTriangles = 0;
                for (int i = 0; i < cellules.Count; i++)
                {
                    var c = cellules[i];
                    Assert.IsFalse(c.EstVide);
                    totalTriangles += c.NombreTriangles;
                    var prop = MatierePhysique.PourCouche(kit.Matieres, c.CoucheDominante());
                    float masse = DecoupeMaillage.EstimerMasse(c, prop);
                    Assert.GreaterOrEqual(masse, 6f, "masse physique trop faible");
                    Assert.LessOrEqual(masse, 2400f, "masse physique aberrante");
                    foreach (var s in c.sommets)
                    {
                        Assert.IsFalse(float.IsNaN(s.position.x + s.position.y + s.position.z), "sommet NaN après découpe");
                        Assert.Less(s.etat.r, kit.Matieres.couches.Length, "indice de couche invalide");
                    }
                }
                Assert.Greater(totalTriangles, complet.NombreTriangles / 2, "la découpe a perdu trop de géométrie");

                // Sous-fracture dynamique d'une cellule en éclats et solidification en Mesh Unity.
                var cible = cellules[cellules.Count / 2];
                var b = cible.CalculerBornes();
                byte coucheIn = MatierePhysique.CoucheInterieure(kit.Matieres, MatierePhysique.PierreMoellons);
                var eclats = DecoupeMaillage.SubFracturer(cible, b.center, 4, coucheIn, new Color32(180, 175, 165, 255), 0.24f, 77);
                Assert.GreaterOrEqual(eclats.Count, 2, "la sous-fracture doit diviser la cellule");
                foreach (var e in eclats)
                {
                    DecoupeMaillage.SolidifierMorceau(e, 0.18f, coucheIn, new Color32(180, 175, 165, 255));
                    var mesh = e.VersMesh("TestEclat");
                    try
                    {
                        Assert.Greater(mesh.vertexCount, 3);
                        Assert.Greater(mesh.GetIndexCount(0), 3);
                        Assert.Greater(mesh.bounds.size.magnitude, 0.05f);
                    }
                    finally { UnityEngine.Object.DestroyImmediate(mesh); }
                }
            }
        }

        [Test]
        public void Couper_les_appuis_au_sol_provoque_l_effondrement_des_etages_superieurs()
        {
            // Tour de 4 étages empilés verticalement : seul l'étage 0 touche le sol.
            var g = new GrapheStructurel();
            for (int y = 0; y < 4; y++)
            {
                var c = new Vector3(0f, y * 2.5f + 1.25f, 0f);
                g.AjouterNoeud(c, new Bounds(c, new Vector3(2.4f, 2.5f, 2.4f)), 900f, 28000f, 140f, y == 0);
            }
            g.ConstruireLiens(0.3f);

            // Intact : aucun effondrement.
            Assert.IsEmpty(g.EvaluerEffondrement(Vector3.zero), "une tour intacte ne doit pas s'effondrer");

            // On fait sauter la base (nœud 0) : les étages 1, 2 et 3 doivent tous s'effondrer en cascade.
            g.noeuds[0].intact = false;
            var tombes = g.EvaluerEffondrement(g.noeuds[0].centre);
            Assert.AreEqual(3, tombes.Count, "tous les étages non supportés doivent s'effondrer");
            CollectionAssert.AreEquivalent(new[] { 1, 2, 3 }, tombes.Select(t => t.index).ToArray());
            // L'étage 3 (plus haut) a un délai supérieur ou égal à l'étage 1 (cascade de bas en haut).
            float delai1 = tombes.First(t => t.index == 1).delai;
            float delai3 = tombes.First(t => t.index == 3).delai;
            Assert.GreaterOrEqual(delai3, delai1);
        }

        [Test]
        public void Un_porte_a_faux_trop_long_cede_sous_son_propre_poids()
        {
            // Mur en 2 étages × 4 travées. On détruit 3 bases sur 4 (travées 1, 2, 3) : les travées hautes 2 et 3 en porte-à-faux cèdent.
            var g = new GrapheStructurel();
            for (int y = 0; y < 2; y++)
                for (int x = 0; x < 4; x++)
                {
                    var c = new Vector3(x * 2.5f, y * 2.5f + 1.25f, 0f);
                    g.AjouterNoeud(c, new Bounds(c, new Vector3(2.5f, 2.5f, 1.8f)), 1100f, 18000f, 120f, y == 0);
                }
            g.ConstruireLiens(0.3f);

            g.noeuds[1].intact = false;
            g.noeuds[2].intact = false;
            g.noeuds[3].intact = false;
            var tombes = g.EvaluerEffondrement(g.noeuds[2].centre);
            // Travées hautes 2 (idx 6) et 3 (idx 7) dépassent le porte-à-faux maximal -> effondrement garanti.
            var indices = tombes.Select(t => t.index).ToArray();
            CollectionAssert.Contains(indices, 6);
            CollectionAssert.Contains(indices, 7);
            // La colonne ancrée au sol (idx 0 et idx 4) reste debout!
            CollectionAssert.DoesNotContain(indices, 0);
            CollectionAssert.DoesNotContain(indices, 4);
        }

        [Test]
        public void Un_pilier_tres_affaibli_ne_tient_plus_les_etages_au_dessus()
        {
            var g = new GrapheStructurel();
            for (int y = 0; y < 3; y++)
            {
                var c = new Vector3(0f, y * 2.5f + 1.25f, 0f);
                g.AjouterNoeud(c, new Bounds(c, new Vector3(2.4f, 2.5f, 2.4f)), 850f, 22000f, 120f, y == 0);
            }
            g.ConstruireLiens(0.3f);

            // Base fissurée à < 25 % de santé : les étages 1 et 2 doivent céder au lieu de flotter sur une écharde.
            g.noeuds[0].sante = 0.18f;
            var tombes = g.EvaluerEffondrement(g.noeuds[0].centre);
            CollectionAssert.AreEquivalent(new[] { 1, 2 }, tombes.Select(t => t.index).ToArray());
        }

        [Test]
        public void La_balistique_atteint_exactement_la_cible_en_tir_tendu_et_en_cloche()
        {
            Vector3 depart = new Vector3(-11f, 3.5f, -22f);
            Vector3 cible = new Vector3(4f, 6.2f, 25f);

            // Tir tendu (canon)
            Vector3 vCanon = Balistique.VitessePourAtteindre(depart, cible, ArsenalSiege.Canon.vitesseTir, ArsenalSiege.Canon.flecheArc, out float tCanon);
            Vector3 arriveeCanon = Balistique.PositionALInstant(depart, vCanon, tCanon);
            Assert.Less(Vector3.Distance(arriveeCanon, cible), 0.05f, "le boulet de canon manque sa cible");

            // Tir en cloche (catapulte)
            Vector3 vCat = Balistique.VitessePourAtteindre(depart, cible, ArsenalSiege.Catapulte.vitesseTir, ArsenalSiege.Catapulte.flecheArc, out float tCat);
            Vector3 arriveeCat = Balistique.PositionALInstant(depart, vCat, tCat);
            Assert.Less(Vector3.Distance(arriveeCat, cible), 0.05f, "le rocher de catapulte manque sa cible");
            Assert.Greater(tCat, tCanon * 2f, "la trajectoire en cloche doit être nettement plus haute que le tir tendu");

            // Atténuation de l'onde de choc
            Assert.AreEqual(1f, Balistique.AttenuationSouffle(0f, 8f), 1e-4f);
            Assert.AreEqual(0.25f, Balistique.AttenuationSouffle(4f, 8f), 1e-4f);
            Assert.AreEqual(0f, Balistique.AttenuationSouffle(8f, 8f), 1e-4f);
            Assert.AreEqual(0f, Balistique.AttenuationSouffle(12f, 8f), 1e-4f);
        }
    }
}
