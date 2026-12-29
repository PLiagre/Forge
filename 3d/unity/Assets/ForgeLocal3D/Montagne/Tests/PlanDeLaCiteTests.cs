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
        const string KIT = "Assets/ForgeLocal3D/Montagne/Reglages/Kit.asset";
        static void Propre(string dit) => LignesLues.Propre(dit);
        static EndroitLu Endroit(string nom) { var e = VilleFigee.Devis(nom).Endroit; Assert.IsNotNull(e, nom); return e; }

        [Test]
        public void Ce_que_le_plan_mesure_se_dit_au_joueur()
        {
            var p = VilleFigee.Plan(); Assert.AreEqual(ClientQuartiers.VUES, p.Vues.Count); int dites = 0;
            foreach (var m in p.Maisons.Values) for (int v = 0; v < p.Vues.Count; v++) { string dit = MotsDuPlan.Mesurer(p.Vues[v].Vue, m.Mesures[v], p.Ans); dites++; Propre(dit); }
            Assert.Greater(dites, 2500); Assert.AreEqual("souillée à 67\u00A0%", MotsDuPlan.Mesurer(ClientQuartiers.EAU, 0.6749, 10)); StringAssert.StartsWith("9,3\u00A0% de risque en 10 ans", MotsDuPlan.Mesurer(ClientQuartiers.FEU, 0.093, 10)); StringAssert.EndsWith("tous les 8 ans", MotsDuPlan.Mesurer(ClientQuartiers.FIEVRE, 1.25, 10)); StringAssert.EndsWith("presque jamais", MotsDuPlan.Mesurer(ClientQuartiers.FIEVRE, 0.01, 10));
            // Ce qu'il promet s'il ne change pas : chaque nombre est celui du monde, au plus près, et s'accorde.
            var a = p.Attendu; Assert.Greater(a.Incendies, 1); Assert.AreEqual("\nLe feu y prendra : " + Math.Round(a.Incendies) + " incendies\nIl brûlera : " + Math.Round(a.Maisons) + " maisons\nLa fièvre y viendra : " + Math.Round(a.Fievres) + " fièvres\nFeux et fièvres tueront : " + TexteDuMonde.Nombre((long)Math.Round(a.Morts)) + " habitants\n", LignesLues.Lire(MotsDuLivre.DesPromesses(a)));
            a.Incendies = 0.6; a.Morts = 0.2; string peu = LignesLues.Lire(MotsDuLivre.DesPromesses(a)); StringAssert.Contains(" : 1 incendie\n", peu); StringAssert.Contains(" : 0 habitant\n", peu);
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
            // Une eau qui change se cite avec ses deux nombres, et jamais deux fois le même.
            int citees = 0; foreach (string nom in new[] { "salissant", "puits", "atelier", "amenagement", "ruine", "accepte" }) foreach (var p in Endroit(nom).Points.Where(p => p.SouillureAvant >= 0)) { string de = MotsDuPlan.Part(p.SouillureAvant), a = MotsDuPlan.Part(p.Souillure); Assert.AreNotEqual(de, a, p.Nom); StringAssert.Contains((p.Souillure < p.SouillureAvant ? "Eau plus claire" : "Eau plus sale") + " : ", MotsDuPlan.DireLEndroit(Endroit(nom))); StringAssert.Contains(p.Nom + ", de " + de + " à " + a, MotsDuPlan.DireLEndroit(Endroit(nom))); citees++; }
            Assert.Greater(citees, 0);
            nue.Apres = nue.Avant; StringAssert.EndsWith("toute la ville : rien de changé.", MotsDuPlan.DireLEndroit(nue));
        }

        // L'étiquette d'une eau prend la taille de ses deux lignes, le nom et ce qu'on en dit, et porte la teinte de son mot.
        [Test]
        public void Une_etiquette_prend_la_taille_de_ses_mots()
        {
            var toile = new GameObject("Toile", typeof(Canvas));
            try
            {
                var teinte = SocleInterface.TeintesDuPlan[3]; var courte = new EtiquetteDeLieu(toile.transform, SignesDeLaVille.EAU, "Puits", "Pure", teinte); float moindre = courte.Taille.x; courte.Oter(); var papier = new EtiquetteDeLieu(toile.transform, SignesDeLaVille.EAU, "Puits de la rue Basse", "Infecte, 3 295 habitants", teinte); var mots = toile.GetComponentsInChildren<Text>(); Assert.AreEqual("Puits de la rue Basse\nInfecte, 3 295 habitants", papier.Mots); Assert.AreEqual(papier.Mots, string.Join("\n", mots.Select(t => t.text)));
                foreach (var t in mots) { var place = t.rectTransform; Assert.LessOrEqual(t.preferredWidth, place.rect.width, t.text); Assert.LessOrEqual(t.fontSize, place.rect.height, t.text); Assert.LessOrEqual(place.anchoredPosition.x + place.rect.width, papier.Taille.x, t.text); Assert.LessOrEqual(-place.anchoredPosition.y + place.rect.height, papier.Taille.y, t.text); } Assert.Greater(papier.Taille.x, moindre + 60); // et la reprend quand l'échelle de la toile change : ses lettres se calent au pixel
                foreach (float echelle in new[] { .5f, .67f, 1.4f }) { toile.GetComponent<Canvas>().scaleFactor = echelle; float large = papier.Taille.x; foreach (var t in mots) { Assert.AreEqual(echelle, t.pixelsPerUnit, .001f); Assert.LessOrEqual(t.preferredWidth, t.rectTransform.rect.width, t.text + " à " + echelle); Assert.LessOrEqual(t.rectTransform.anchoredPosition.x + t.rectTransform.rect.width, large, t.text); } }
                Assert.AreEqual(teinte, toile.GetComponentsInChildren<Image>().Single(i => i.name == "Teinte").color);
            }
            finally { UnityEngine.Object.DestroyImmediate(toile); }
        }

        // L'étiquette d'un puits se lit tout entière : à l'écran, hors des panneaux, sans couvrir une autre ni son propre puits.
        [Test]
        public void Une_etiquette_ne_passe_sous_aucun_panneau()
        {
            var ecran = new Rect(-952, -532, 1904, 1064); var panneaux = new[] { new Rect(-936, -20, 560, 536), new Rect(376, -300, 560, 816), new Rect(-856, -516, 1712, 146) }; var taille = new Vector2(240, 64); int deplacees = 0;
            // À gauche, le plan ouvert ; un puits au ras de son bord, un dessous, un dans le coin de l'écran.
            foreach (var pied in new[] { new Vector2(-340, 100), new Vector2(-600, 200), new Vector2(0, 525), new Vector2(945, -400) }) { var seul = PlaceDesEtiquettes.Trouver(pied, taille, ecran, panneaux); Libre(pied, seul, panneaux); }
            var ici = PlaceDesEtiquettes.Trouver(Vector2.zero, taille, ecran, panneaux); Assert.AreEqual(0, ici.center.x, 0.01f); Assert.Greater(ici.yMin, 10); Assert.Less(ici.yMin, 20, "rien ne gêne : juste au-dessus de son puits");
            var tirage = new System.Random(7);
            for (int tour = 0; tour < 60; tour++)
            {
                var pris = new List<Rect>(panneaux);
                for (int k = 0; k < 7; k++) { var pied = new Vector2((float)tirage.NextDouble() * 1900 - 950, (float)tirage.NextDouble() * 1060 - 530); var r = PlaceDesEtiquettes.Trouver(pied, taille, ecran, pris); Libre(pied, r, pris); if (Mathf.Abs(r.center.x - pied.x) > 1) deplacees++; pris.Add(r); }
            }
            Assert.Greater(deplacees, 50);
            void Libre(Vector2 pied, Rect r, IEnumerable<Rect> pris) { Assert.IsFalse(r.Contains(pied), pied + " sous " + r); Assert.IsFalse(pris.Any(p => p.Overlaps(r)), pied + " : " + r + " se couvre"); Assert.IsTrue(r.xMin >= ecran.xMin && r.xMax <= ecran.xMax + 0.01f && r.yMin >= ecran.yMin && r.yMax <= ecran.yMax + 0.01f, pied + " : " + r + " sort de l'écran"); }
        }

        // Quatre teintes, de plus en plus sombres, qu'on ne prend pas l'une pour l'autre ; peinte sur toute une rue, aucune ne crie.
        [Test]
        public void Les_teintes_du_plan_restent_sourdes_et_s_assombrissent()
        {
            float Clarte(Color c) => 0.2126f * c.linear.r + 0.7152f * c.linear.g + 0.0722f * c.linear.b; var t = SocleInterface.TeintesDuPlan; Assert.AreEqual(ClientQuartiers.MOTS, t.Count);
            for (int k = 0; k < t.Count; k++) { if (k > 0) Assert.Greater(Clarte(t[k - 1]) / Clarte(t[k]), 1.6f, "la teinte " + k); Assert.Less(Mathf.Max(t[k].r, t[k].g, t[k].b) - Mathf.Min(t[k].r, t[k].g, t[k].b), 0.5f, "la teinte " + k + " est trop vive"); }
        }

        // ---------- Les ruines et les puits ----------

        [Test]
        public void Une_ruine_vieillit_avec_les_mois()
        {
            Assert.AreEqual(0, CiteDeMontagne.Age(1)); Assert.AreEqual(0, CiteDeMontagne.Age(30), "le premier mois, elle est noire comme au lendemain du feu"); Assert.That(CiteDeMontagne.Age(365), Is.InRange(0.5f, 0.95f), "un an après, l'herbe y est, sans avoir tout pris"); Assert.AreEqual(1, CiteDeMontagne.Age(900));
        }

        // Derrière le vantail entrouvert d'une étable, le regard bute toujours sur un fond : on ne voit pas dehors au travers de la maison.
        [Test]
        public void La_grande_porte_d_une_etable_ne_montre_pas_dehors()
        {
            var pieces = AssetDatabase.LoadAssetAtPath<KitDeMontagne>(KIT).pieces.Where(p => p.nom.StartsWith("rdc_", StringComparison.Ordinal) && p.nom.EndsWith("_etable", StringComparison.Ordinal)).ToList(); Assert.AreEqual(3, pieces.Count); var fautes = new List<string>(); int regards = 0;
            foreach (var p in pieces) for (int n = 0; n < 2; n++) // dans le modèle, la rue est vers les z positifs, le dedans vers les négatifs
                {
                    var porte = new GameObject(p.nom, typeof(MeshCollider)); porte.transform.position = new Vector3(0, 500, 0);
                    try
                    {
                        var mur = porte.GetComponent<MeshCollider>(); mur.sharedMesh = p.maillages[n]; Physics.SyncTransforms(); var b = p.maillages[n].bounds; int fuites = 0;
                        for (float x = b.min.x + 0.7f; x < b.max.x - 0.7f; x += 0.2f) for (float y = 0.3f; y < 2.2f; y += 0.4f) foreach (float cote in new[] { -2f, -0.8f, 0, 0.8f, 2 }) foreach (float haut in new[] { -1.5f, 0, 1.5f })
                                    { regards++; if (!mur.Raycast(new Ray(new Vector3(x, 500 + y, -0.3f), new Vector3(cote, haut, -1).normalized), out _, 20)) fuites++; }
                        if (fuites > 0) fautes.Add(p.nom + ", niveau " + n + " : " + fuites + " regards sortent");
                    }
                    finally { UnityEngine.Object.DestroyImmediate(porte); }
                }
            Assert.Greater(regards, 1000); Assert.IsEmpty(fautes, string.Join("\n", fautes));
        }

        // Entre les pierres d'une porte, et entre elles et le mur, il y a du mortier : de face ou de biais, aucun regard n'y passe pour buter
        // sur les cloisons de la maison. Le vantail a les fentes de ses planches : on ne juge que ce qui l'entoure.
        [Test]
        public void Une_porte_de_pierre_n_a_pas_de_jour_entre_ses_pierres()
        {
            // Le plein cintre que le kit perce au milieu de sa travée : son axe, son rayon, sa naissance, jusqu'où vont ses pierres, et où est son vantail.
            const float AXE = -0.75f, RAYON = 0.5f, NAISSANCE = 1.62f, PIERRES = 0.738f, VANTAIL = 0.18f; bool DansLaBaie(float x, float y) => y < NAISSANCE ? Mathf.Abs(x - AXE) < RAYON : new Vector2(x - AXE, y - NAISSANCE).magnitude < RAYON;
            var pieces = AssetDatabase.LoadAssetAtPath<KitDeMontagne>(KIT).pieces.Where(p => new[] { "rdc_moellons_porte", "rdc_enduit_porte", "rdc_pierre_enduite_porte" }.Any(m => p.nom.StartsWith(m, StringComparison.Ordinal))).ToList(); Assert.AreEqual(5, pieces.Count); var fautes = new List<string>(); int regards = 0;
            foreach (var p in pieces) for (int n = 0; n < 2; n++)
                {
                    var porte = new GameObject(p.nom, typeof(MeshCollider)); porte.transform.position = new Vector3(0, 500, 0);
                    try
                    {
                        var mur = porte.GetComponent<MeshCollider>(); mur.sharedMesh = p.maillages[n]; Physics.SyncTransforms(); var b = p.maillages[n].bounds; var fuites = new List<string>();
                        foreach (float biais in new[] { 0, 1.2f, -1.2f, 2.5f, -2.5f }) for (float x = b.min.x + 0.04f; x < b.max.x - 0.04f; x += 0.007f) for (float y = 0.03f; y < 2.9f; y += 0.031f)
                                {
                                    if (DansLaBaie(x + biais * VANTAIL, y) || biais != 0 && (y > NAISSANCE || Mathf.Abs(x - AXE) > PIERRES)) continue;
                                    regards++; if (!mur.Raycast(new Ray(new Vector3(x - biais, 500 + y, 1), new Vector3(biais, 0, -1)), out _, 9)) fuites.Add(biais.ToString("0.0") + " " + x.ToString("0.00") + " " + y.ToString("0.00"));
                                }
                        if (fuites.Count > 0) fautes.Add(p.nom + ", niveau " + n + " : " + fuites.Count + " regards passent, en " + string.Join(" ; ", fuites.Where((_, k) => k % (1 + fuites.Count / 8) == 0)));
                    }
                    finally { UnityEngine.Object.DestroyImmediate(porte); }
                }
            Assert.Greater(regards, 100000); Assert.IsEmpty(fautes, string.Join("\n", fautes));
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
