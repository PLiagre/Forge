using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // La ville de montagne : le kit que Blender écrit et celui que le jeu lit disent la même chose, une maison est toujours la
    // même et tient au sol, les shaders compilent, et passer d'une saison à l'autre ne saute aucun réglage.
    public sealed class VilleDeMontagneTests
    {
        const string RACINE = "Assets/ForgeLocal3D/Montagne/";
        static T Lire<T>(string chemin) where T : UnityEngine.Object
        {
            var a = AssetDatabase.LoadAssetAtPath<T>(RACINE + chemin);
            Assert.IsNotNull(a, RACINE + chemin + " : absent ; rejouer FabriqueDeMontagne.Tout");
            return a;
        }

        static FicheDeMaison Fiche(uint graine, int niveau, UsageDeMaison usage, int etages, float largeur, bool pignon, string classe = null, bool dos = false) => new FicheDeMaison
        {
            graine = graine, niveau = niveau, usage = usage, etages = etages, largeur = largeur, profondeur = 9, pignonSurRue = pignon, sol = new float4(-0.2f, -0.9f, 0.4f, -1.6f), classe = classe, dosVisible = dos,
        };
        static string[] Pieces(KitCharge kit, MaisonComposee m) => m.poses.Select(p => kit.Piece(p.piece).nom).ToArray();

        [Test]
        public void Le_kit_du_jeu_est_celui_de_blender()
        {
            var kit = Lire<KitDeMontagne>("Reglages/Kit.asset");
            var fiche = LecteurJson.LireObjet(File.ReadAllText(RACINE + "Modeles/kit.json"));
            float Cote(string nom) => (float)(double)fiche[nom];
            Assert.AreEqual(Cote("travee"), KitDeMontagne.TRAVEE, 1e-4f); Assert.AreEqual(Cote("rdc"), KitDeMontagne.RDC, 1e-4f); Assert.AreEqual(Cote("etage"), KitDeMontagne.ETAGE, 1e-4f);
            Assert.AreEqual(Cote("plancher"), KitDeMontagne.PLANCHER, 1e-4f); Assert.AreEqual(Cote("saillie"), KitDeMontagne.SAILLIE, 1e-4f);
            var ecrites = ((Dictionary<string, object>)fiche["pieces"]).Keys.OrderBy(n => n, StringComparer.Ordinal).ToArray();
            Assert.Greater(ecrites.Length, 100, "un kit vide ne prouve rien");
            CollectionAssert.AreEqual(ecrites, kit.pieces.Select(p => p.nom).ToArray());
            foreach (var p in kit.pieces)
            {
                Assert.IsNotNull(p.maillages[0], p.nom + " : pas de maillage de près");
                for (int k = 1; k < KitDeMontagne.NIVEAUX; k++)
                    if (p.maillages[k] != null) Assert.LessOrEqual(p.maillages[k].GetIndexCount(0), p.maillages[k - 1].GetIndexCount(0), p.nom + " : le niveau " + k + " est plus lourd que le précédent");
            }
        }

        // Toutes les façons de bâtir, dans chaque quartier : une pièce qui manque au kit fait échouer la composition en la nommant.
        [Test]
        public void Chaque_maison_se_compose_avec_les_pieces_du_kit()
        {
            Assert.Greater(CompositionDeMaison.Classes.Count(), 5);
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                int maisons = 0;
                foreach (string classe in CompositionDeMaison.Classes) for (int niveau = 1; niveau <= 3; niveau++)
                    foreach (UsageDeMaison usage in Enum.GetValues(typeof(UsageDeMaison)))
                        for (int etages = 0; etages <= 2; etages++)
                            foreach (bool pignon in new[] { true, false })
                                for (uint g = 1; g <= 12; g++)
                                {
                                    var m = CompositionDeMaison.Composer(kit, Fiche(g * 97, niveau, usage, etages, 4.5f + g * 0.4f, pignon, classe, true));
                                    Assert.Greater(m.poses.Count, 20); Assert.Greater(m.hauteurDuFaite, m.hauteurDuMur); Assert.Greater(m.conduits.Count, 0, "une maison sans cheminée");
                                    maisons++;
                                }
                Assert.AreEqual(CompositionDeMaison.Classes.Count() * 3 * 3 * 3 * 2 * 12, maisons);
            }
        }

        // Une classe se voit de loin : le toit de tuiles et la tourelle chez qui a de quoi, le chaume et la planche chez les autres. Une
        // maison garde sa parcelle et sa porte, quel que soit son quartier.
        [Test]
        public void La_classe_d_un_quartier_se_lit_sur_ses_maisons()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                int Compter(string classe, string debut) { int n = 0; for (uint g = 1; g <= 60; g++) { var m = CompositionDeMaison.Composer(kit, Fiche(g * 31, 3 - (int)(g % 2), UsageDeMaison.Logis, 1, 8, g % 3 == 0, classe, true)); if (Pieces(kit, m).Any(p => p.StartsWith(debut, StringComparison.Ordinal))) n++; } return n; }
                Assert.Greater(Compter("nobles", "tourelle_toit"), 15); Assert.AreEqual(0, Compter("petites gens", "tourelle_")); Assert.AreEqual(0, Compter("paysans", "guette_"));
                Assert.Greater(Compter("marchands", "toit_tuiles"), 2 * Compter("petites gens", "toit_tuiles") + 5);
                for (uint g = 1; g <= 20; g++)
                {
                    MaisonComposee De(string classe) => CompositionDeMaison.Composer(kit, Fiche(g * 7, 2, UsageDeMaison.Echoppe, 1, 7.5f, g % 2 == 0, classe, true)); var riche = De("nobles"); var pauvre = De("petites gens"); Assert.AreEqual(pauvre.emprise, riche.emprise); Assert.AreEqual(pauvre.porte, riche.porte);
                }
            }
        }

        // Une façade se peint ; une clôture, un étal ou le garde-corps d'un rempart gardent le brun de leur bois.
        [Test]
        public void Seule_une_facade_se_peint()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                int bois = kit.Matieres.Indice("poutre"); bool Brun(Color32 c) => c.r >= c.g && c.g >= c.b && c.r - c.b <= 45; var r = new Unity.Mathematics.Random(7); int peintes = 0;
                for (uint g = 1; g <= 400; g++)
                {
                    var objet = CompositionDeMaison.TeinterUnObjet(kit.Matieres, g)[bois]; Assert.IsTrue(Brun(objet), "un objet peint " + objet); for (int niveau = 2; niveau <= 3; niveau++) { var ouvrage = CompositionDeMaison.TeindreUnOuvrage(kit.Matieres, niveau, ref r)[bois]; Assert.IsTrue(Brun(ouvrage), "un rempart peint " + ouvrage); }
                    if (!Brun(CompositionDeMaison.Composer(kit, Fiche(g, 2, UsageDeMaison.Logis, 1, 7, true, "marchands")).teintes[bois])) peintes++;
                }
                Assert.Greater(peintes, 60, "plus aucune façade peinte");
            }
        }

        // Un toit rabattu garde un faîte debout, et le bout qui touche une voisine reste droit : rien n'y laisse un jour.
        [Test]
        public void Un_toit_ne_se_rabat_que_sur_un_bout_libre()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                var vus = new HashSet<string>();
                foreach (bool pignon in new[] { true, false }) for (int niveau = 1; niveau <= 3; niveau++) for (uint g = 1; g <= 60; g++)
                {
                    var f = Fiche(g * 17, niveau, UsageDeMaison.Logis, 1, 4.6f + g % 9, pignon); var m = CompositionDeMaison.Composer(kit, f); var toits = Pieces(kit, m).Where(p => p.StartsWith("toit_", StringComparison.Ordinal)).ToList();
                    foreach (string bout in new[] { "croupe", "demi", "avant" }) if (toits.Any(p => p.EndsWith(bout, StringComparison.Ordinal))) vus.Add(pignon + bout);
                    Assert.IsTrue(toits.Any(p => p.EndsWith("_courant", StringComparison.Ordinal)), "plus de faîte : graine " + g); int pignons = m.poses.Count(p => p.recul < 2 /* pas la cloison du grenier */ && kit.Piece(p.piece).nom.StartsWith("pignon_", StringComparison.Ordinal)); Assert.AreEqual(2 - toits.Count(p => p.EndsWith("croupe", StringComparison.Ordinal)), pignons, "un bout sans mur ni croupe : graine " + g);
                    if (pignon) continue; f.voisinGauche = f.voisinDroit = 6; var serree = CompositionDeMaison.Composer(kit, f); Assert.AreEqual(new int2(0, 0), serree.rabats, "un toit se rabat contre sa voisine : graine " + g);
                }
                Assert.AreEqual(6, vus.Count, "il manque une forme de toit : " + string.Join(", ", vus));
            }
        }

        // Un muret qui suit une pente monte d'autant à chaque mètre ; ses pierres restent debout et ses faces regardent toujours dehors.
        [Test]
        public void Une_piece_suit_une_pente_sans_se_coucher()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                Mesh Fondre(float pente) => Assemblage.Fondre(kit, new List<Pose> { new Pose { piece = kit.Rang("muret_0"), echelle = new float3(1.1f, 1, 1), angle = 0.7f, pente = pente } }, 0, CompositionDeMaison.TeinterUnObjet(kit.Matieres, 3), new Gauchissement { faite = new float2(0, 1), mur = 1, sommet = 1 }, float4.zero, new float4(-1, -1, 1, 1), 1, "essai");
                Mesh plat = Fondre(0), penche = Fondre(0.3f);
                try
                {
                    Vector3[] a = plat.vertices, b = penche.vertices, n = penche.normals; var t = penche.triangles; Assert.Greater(a.Length, 100); Assert.AreEqual(a.Length, b.Length); math.sincos(0.7f, out float s, out float c); float haut = 0;
                    for (int i = 0; i < a.Length; i++) { float x = a[i].x * c - a[i].z * s; haut = math.max(haut, x); Assert.AreEqual(0, Vector3.Distance(a[i] + Vector3.up * x * 0.3f, b[i]), 1e-4); } Assert.AreEqual(1.65f, haut, 0.05f);
                    int dehors = 0; for (int i = 0; i < t.Length; i += 3) { var face = Vector3.Cross(b[t[i + 1]] - b[t[i]], b[t[i + 2]] - b[t[i]]).normalized; if (Vector3.Dot(face, (n[t[i]] + n[t[i + 1]] + n[t[i + 2]]).normalized) > 0.5f) dehors++; } Assert.Greater(dehors, t.Length / 3 * 0.97f);
                }
                finally { UnityEngine.Object.DestroyImmediate(plat); UnityEngine.Object.DestroyImmediate(penche); }
            }
        }

        // Une tourelle monte derrière sa maison, dans la largeur de sa façade, et rien d'autre ne s'adosse là où elle passe.
        [Test]
        public void Une_tourelle_monte_seule_contre_le_mur_du_fond()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                int vues = 0;
                for (uint g = 1; g <= 80; g++)
                {
                    var f = Fiche(g * 19, 3, UsageDeMaison.Logis, 1 + (int)(g % 2), 6 + g % 6, g % 3 == 0, "nobles", true); var m = CompositionDeMaison.Composer(kit, f); var tours = m.poses.Where(p => kit.Piece(p.piece).nom.StartsWith("tourelle_", StringComparison.Ordinal)).ToList(); if (tours.Count == 0) continue; vues++;
                    Assert.IsTrue(tours.All(p => p.ou.z > f.profondeur && p.ou.x > 1 && p.ou.x < f.largeur - 1), "une tourelle mord la voisine : graine " + g); Assert.AreEqual(1, tours.Count(p => kit.Piece(p.piece).nom.StartsWith("tourelle_toit_", StringComparison.Ordinal))); Assert.IsTrue(CompositionDeMaison.Adossee(kit, m, f.profondeur));
                    Assert.IsFalse(m.poses.Any(p => p.ou.z > f.profondeur - 0.01f && new[] { "appentis", "galerie", "escalier_bois" }.Any(n => kit.Piece(p.piece).nom.StartsWith(n, StringComparison.Ordinal))), "un appentis dans la tourelle : graine " + g);
                    var maille = Assemblage.Fondre(kit, m.poses, 0, m.teintes, m.gauchissement, f.sol, m.emprise, m.hasard, "essai"); try { Assert.Less(maille.bounds.max.y, m.hauteurDuFaite + 4.5f); Assert.Greater(maille.bounds.max.y, m.hauteurDuMur + 3); } finally { UnityEngine.Object.DestroyImmediate(maille); }
                }
                Assert.Greater(vues, 30);
            }
        }

        [Test]
        public void Une_maison_est_toujours_la_meme_et_sa_voisine_une_autre()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                string Dire(MaisonComposee m) => string.Join(";", m.poses.Select(p => p.piece + "@" + p.ou + "/" + p.angle + "/" + p.echelle)) + "|" + string.Join(";", m.teintes.Select(t => t.ToString())) + "|" + m.gauchissement.penche + m.gauchissement.creux;
                var vues = new HashSet<string>();
                for (uint g = 1; g <= 60; g++)
                {
                    string une = Dire(CompositionDeMaison.Composer(kit, Fiche(g, 2, UsageDeMaison.Logis, 1, 7.5f, true)));
                    Assert.AreEqual(une, Dire(CompositionDeMaison.Composer(kit, Fiche(g, 2, UsageDeMaison.Logis, 1, 7.5f, true))), "la graine " + g + " donne deux maisons");
                    Assert.IsTrue(vues.Add(une), "la graine " + g + " répète une maison déjà vue");
                }
            }
        }

        // Rien ne flotte : le socle descend sous le terrain aux quatre coins, même quand la pente se creuse de deux mètres.
        [Test]
        public void Une_maison_descend_jusqu_au_terrain_a_chaque_niveau_de_detail()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
                for (int niveau = 1; niveau <= 3; niveau++)
                {
                    var f = Fiche(31, niveau, UsageDeMaison.Logis, 1, 7.5f, true); var m = CompositionDeMaison.Composer(kit, f); int precedent = int.MaxValue;
                    for (int k = 0; k < KitDeMontagne.NIVEAUX; k++)
                    {
                        var maille = Assemblage.Fondre(kit, m.poses, k, m.teintes, m.gauchissement, f.sol, m.emprise, m.hasard, "essai");
                        try
                        {
                            var v = maille.vertices; Assert.Greater(v.Length, 100);
                            float2[] coins = { m.emprise.xy, m.emprise.zy, m.emprise.xw, m.emprise.zw };
                            for (int c = 0; c < 4; c++)
                            {
                                float bas = v.Where(p => math.distance(new float2(p.x, p.z), coins[c]) < 0.9f).Select(p => p.y).DefaultIfEmpty(float.MaxValue).Min();
                                Assert.Less(bas, f.sol[c] - 0.1f, "niveau " + niveau + ", détail " + k + ", coin " + c + " : le socle s'arrête au-dessus du terrain");
                            }
                            int triangles = (int)maille.GetIndexCount(0) / 3; Assert.Less(triangles, precedent, "le détail " + k + " n'allège rien"); precedent = triangles;
                            Assert.Less(maille.bounds.max.y, m.hauteurDuFaite + 2.5f); Assert.IsFalse(v.Any(p => float.IsNaN(p.x + p.y + p.z)));
                        }
                        finally { UnityEngine.Object.DestroyImmediate(maille); }
                    }
                }
        }

        // Une maison qui s'améliore garde sa parcelle, et change de matières : le chaume, puis les bardeaux, puis l'ardoise ; la tuile, chez
        // qui peut se l'offrir, dès le deuxième niveau.
        [Test]
        public void Une_maison_garde_sa_parcelle_en_s_ameliorant()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                var permis = new[] { new[] { "chaume" }, new[] { "bardeaux", "tuiles" }, new[] { "ardoise", "tuiles" } }; var vus = new HashSet<string>();
                for (uint g = 1; g <= 40; g++)
                {
                    var m = Enumerable.Range(1, 3).Select(n => CompositionDeMaison.Composer(kit, Fiche(g * 13, n, UsageDeMaison.Logis, 1, 7.5f, g % 2 == 0))).ToArray();
                    for (int n = 0; n < 3; n++)
                    {
                        Assert.AreEqual(m[0].emprise.x, m[n].emprise.x); Assert.AreEqual(m[0].emprise.zw, m[n].emprise.zw, "graine " + g + " : le niveau " + (n + 1) + " change de parcelle");
                        string toit = Pieces(kit, m[n]).Where(p => p.StartsWith("toit_", StringComparison.Ordinal)).Select(p => p.Split('_')[1]).Distinct().Single(); CollectionAssert.Contains(permis[n], toit, "graine " + g + ", niveau " + (n + 1)); vus.Add(n + toit);
                    }
                }
                Assert.AreEqual(5, vus.Count, "un toit ne sort jamais : " + string.Join(", ", vus));
            }
        }

        static IEnumerable<TestCaseData> LesOuvrages()
        {
            TestCaseData Cas(string nom, Func<KitCharge, MaisonComposee> faire, float pied) => new TestCaseData(faire, pied).SetName("Un_ouvrage_se_fond_et_descend_sous_son_sol(" + nom + ")");
            yield return Cas("courtine", k => Ouvrages.Courtine(k, 9, 3, i => -0.5f * i), -5); yield return Cas("courtine hourdée", k => Ouvrages.Courtine(k, 4, 3, i => 0, true), -5);
            foreach (bool grosse in new[] { false, true }) foreach (bool toit in new[] { false, true }) yield return Cas("tour ronde " + grosse + toit, k => Ouvrages.TourRonde(k, 5, 4, grosse, toit), -5);
            foreach (int t in new[] { 4, 5, 6, 7 }) yield return Cas("tour carrée " + t, k => Ouvrages.TourCarree(k, 7, t, 5, true, t > 5), -5);
            yield return Cas("porte", k => Ouvrages.Porte(k, 9, 3, false, true), -5); yield return Cas("porte flanquée", k => Ouvrages.Porte(k, 9, 4, true, true), -5);
            yield return Cas("logis", k => Ouvrages.Logis(k, 11, 7, 2, false), -5); yield return Cas("grand logis", k => Ouvrages.Logis(k, 11, 10, 3, true), -5);
            yield return Cas("chapelle", k => Ouvrages.Chapelle(k, 13, 3, true), -5); yield return Cas("chapelle sans chevet", k => Ouvrages.Chapelle(k, 13, 2, false), -5);
            yield return Cas("pont", k => Ouvrages.Pont(k, 15, 3), -7); yield return Cas("soutènement", k => Ouvrages.Soutenement(k, 8, 17, i => -0.1f * i), -5);
            foreach (string sorte in new[] { "pieux", "osier", "perches" }) yield return Cas("clôture " + sorte, k => Ouvrages.Cloture(k, sorte, 6, 19, 2, i => 0), -0.4f);
            yield return Cas("grenier", k => Ouvrages.Grenier(k, 21), -1); yield return Cas("four", k => Ouvrages.Four(k, 23), -0.9f); yield return Cas("halle", k => Ouvrages.Halle(k, 25, 4), -1);
        }

        [TestCaseSource(nameof(LesOuvrages))]
        public void Un_ouvrage_se_fond_et_descend_sous_son_sol(Func<KitCharge, MaisonComposee> faire, float pied)
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
            {
                var m = faire(kit); int precedent = int.MaxValue;
                for (int k = 0; k < KitDeMontagne.NIVEAUX; k++)
                {
                    var maille = Assemblage.Fondre(kit, m.poses, k, m.teintes, m.gauchissement, float4.zero, m.emprise, m.hasard, "essai");
                    try
                    {
                        Assert.Less(maille.bounds.min.y, pied, "détail " + k + " : l'ouvrage s'arrête au ras du sol"); Assert.Less(maille.bounds.max.y, m.hauteurDuFaite + 3); Assert.Greater(maille.bounds.max.y, m.hauteurDuFaite - 3.5f);
                        int triangles = (int)maille.GetIndexCount(0) / 3; Assert.Greater(triangles, 0); Assert.Less(triangles, precedent, "le détail " + k + " n'allège rien"); precedent = triangles;
                        Assert.IsFalse(maille.vertices.Any(p => float.IsNaN(p.x + p.y + p.z)));
                    }
                    finally { UnityEngine.Object.DestroyImmediate(maille); }
                }
            }
        }

        // Un corps droit a un pied sous chacune de ses travées, pas seulement à ses angles : sur une pente, aucun mur ne bâille.
        [Test]
        public void Un_corps_de_forteresse_a_un_pied_sous_chaque_travee()
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
                foreach (var (nom, m) in new[] { ("tour", Ouvrages.TourCarree(kit, 7, 5, 4, true, false)), ("porte", Ouvrages.Porte(kit, 9, 3, false, true)), ("logis", Ouvrages.Logis(kit, 11, 7, 2, false)) })
                    for (int k = 0; k < KitDeMontagne.NIVEAUX; k++)
                    {
                        var maille = Assemblage.Fondre(kit, m.poses, k, m.teintes, m.gauchissement, float4.zero, m.emprise, m.hasard, "essai");
                        try
                        {
                            var bas = maille.vertices.Where(v => v.y < -5).Select(v => new float2(v.x, v.z)).ToArray(); float4 e = m.emprise; float2[] coins = { e.xy, e.zy, e.zw, e.xw };
                            for (int c = 0; c < 4; c++)
                            {
                                float2 a = coins[c], b = coins[(c + 1) % 4]; int n = (int)math.round(math.distance(a, b) / KitDeMontagne.TRAVEE); Assert.Greater(n, 2);
                                for (int i = 0; i <= n; i++) { float2 p = math.lerp(a, b, i / (float)n); Assert.IsTrue(bas.Any(q => math.distance(p, q) < 0.8f), nom + ", détail " + k + " : pas de pied en " + p); }
                            }
                        }
                        finally { UnityEngine.Object.DestroyImmediate(maille); }
                    }
        }

        // Une charrette dételée n'a que trois appuis : ses deux roues, et le bout de ses brancards.
        [TestCase("charrette")]
        [TestCase("charrette_de_foin")]
        public void Une_charrette_detelee_repose_sur_ses_brancards(string nom)
        {
            using (var kit = new KitCharge(Lire<KitDeMontagne>("Reglages/Kit.asset")))
                for (int k = 0; k < KitDeMontagne.NIVEAUX; k++)
                {
                    var t = kit.tranches[kit.Rang(nom) * KitDeMontagne.NIVEAUX + k]; var points = kit.positions.Skip(t.sommet).Take(t.sommets).ToArray(); float loin = points.Max(p => math.abs(p.z)); Assert.Greater(loin, 2, nom + " " + k + " : pas de brancards");
                    Assert.AreEqual(0, points.Where(p => math.abs(p.z) > loin - 0.15f).Min(p => p.y), 0.06f, nom + " " + k + " : le bout des brancards flotte"); Assert.AreEqual(0, points.Min(p => p.y), 0.06f, nom + " " + k + " : les roues ne touchent pas le sol");
                }
        }

        static IEnumerable<string> Shaders() => Directory.GetFiles(RACINE + "Shaders", "*.shader").Select(Path.GetFileName).OrderBy(n => n, StringComparer.Ordinal);

        [Test]
        public void Les_shaders_sont_tous_la() => Assert.GreaterOrEqual(Shaders().Count(), 9);

        [TestCaseSource(nameof(Shaders))]
        public void Un_shader_compile_dans_toutes_ses_passes(string nom)
        {
            var shader = Lire<Shader>("Shaders/" + nom); var materiau = new Material(shader); string[] siens = shader.keywordSpace.keywords.Where(k => !k.isOverridable).Select(k => k.name).ToArray(); if (nom == "Bati.shader") CollectionAssert.Contains(siens, "_CHANTIER");
            try
            {
                Assert.Greater(materiau.passCount, 0);
                // Tel quel, puis avec chacun de ses propres mots : une variante cassée ne se verrait qu'au premier dessin.
                foreach (string mot in siens.Prepend(null)) { materiau.shaderKeywords = mot == null ? new string[0] : new[] { mot }; for (int passe = 0; passe < materiau.passCount; passe++) ShaderUtil.CompilePass(materiau, passe, true); }
                var erreurs = ShaderUtil.GetShaderMessages(shader).Where(m => m.severity == UnityEditor.Rendering.ShaderCompilerMessageSeverity.Error).Select(m => m.message + " (ligne " + m.line + ")").ToArray();
                Assert.IsTrue(erreurs.Length == 0 && !ShaderUtil.ShaderHasError(shader), nom + " : " + string.Join(" ; ", erreurs));
            }
            finally { UnityEngine.Object.DestroyImmediate(materiau); }
        }

        // Un réglage de saison oublié dans le mélange sauterait d'un jour à l'autre : chacun, à mi-chemin, est à mi-chemin.
        [Test]
        public void Le_melange_de_deux_saisons_n_oublie_aucun_reglage()
        {
            object a = new Saison(), b = new Saison(); var champs = typeof(Saison).GetFields(BindingFlags.Instance | BindingFlags.Public);
            Assert.Greater(champs.Length, 20);
            foreach (var c in champs)
            {
                if (c.FieldType == typeof(float)) { c.SetValue(a, 1f); c.SetValue(b, 3f); }
                else if (c.FieldType == typeof(Color)) { c.SetValue(a, new Color(0, 0, 0, 1)); c.SetValue(b, new Color(1, 1, 1, 1)); }
                else Assert.Fail(c.Name + " : un type que le mélange ne connaît pas, " + c.FieldType.Name);
            }
            object milieu = Saison.Meler((Saison)a, (Saison)b, 0.5f);
            foreach (var c in champs)
                if (c.FieldType == typeof(float)) Assert.AreEqual(2f, (float)c.GetValue(milieu), 1e-5f, c.Name); else Assert.AreEqual(0.5f, ((Color)c.GetValue(milieu)).g, 1e-5f, c.Name);
        }

        // La licence de chaque source est notée : ajouter une matière ou un modèle sans le dire fait échouer.
        [Test]
        public void La_notice_nomme_chaque_source()
        {
            string depot = Path.GetFullPath("../.."), notice = File.ReadAllText(Path.Combine(depot, "docs/NOTICE.md")), atelier = Path.Combine(depot, "3d/local3d/montagne");
            var sources = new List<string>();
            foreach (var tableau in (Dictionary<string, object>)LecteurJson.LireObjet(File.ReadAllText(Path.Combine(atelier, "matieres.json")))["tableaux"])
                foreach (var couche in ((List<object>)tableau.Value).Cast<Dictionary<string, object>>()) if (couche.TryGetValue("source", out object s)) sources.Add(((string)s).Replace("ambientcg:", ""));
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(File.ReadAllText(Path.Combine(atelier, "arbres.py")), "importer\\(\"(\\w+)\"")) sources.Add(m.Groups[1].Value);
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(File.ReadAllText(Path.Combine(atelier, "roches.py")), "\"\\w+_\\d\": \\(\"(\\w+)\"")) sources.Add(m.Groups[1].Value);
            Assert.Greater(sources.Count, 28, "des sources ne se lisent plus");
            var absentes = sources.Distinct().Where(s => !notice.Contains("`" + s + "`")).ToArray();
            Assert.IsEmpty(absentes, "sources sans licence notée dans docs/NOTICE.md");
        }
    }
}
