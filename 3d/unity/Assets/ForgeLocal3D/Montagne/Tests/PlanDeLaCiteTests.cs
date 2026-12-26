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
            foreach (var m in p.Maisons.Values) for (int v = 0; v < p.Vues.Count; v++) { string dit = MotsDuPlan.Mesurer(p.Vues[v].Vue, m.Mesures[v], p.Ans); dites++; Propre(dit); }
            Assert.Greater(dites, 2500); Assert.AreEqual("souillée à 67\u00A0%", MotsDuPlan.Mesurer(ClientQuartiers.EAU, 0.6749, 10)); StringAssert.StartsWith("9,3\u00A0% de risque en 10 ans", MotsDuPlan.Mesurer(ClientQuartiers.FEU, 0.093, 10)); StringAssert.EndsWith("tous les 8 ans", MotsDuPlan.Mesurer(ClientQuartiers.FIEVRE, 1.25, 10)); StringAssert.EndsWith("presque jamais", MotsDuPlan.Mesurer(ClientQuartiers.FIEVRE, 0.01, 10));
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

        // L'étiquette d'un puits se lit tout entière : à l'écran, hors des feuillets, sans couvrir une autre ni son propre puits.
        [Test]
        public void Une_etiquette_ne_passe_sous_aucun_feuillet()
        {
            var ecran = new Rect(-952, -532, 1904, 1064); var feuillets = new[] { new Rect(-936, -20, 560, 536), new Rect(376, -300, 560, 816), new Rect(-856, -516, 1712, 146) }; var taille = new Vector2(240, 64); int deplacees = 0;
            // À gauche, le plan ouvert ; un puits au ras de son bord, un dessous, un dans le coin de l'écran.
            foreach (var pied in new[] { new Vector2(-340, 100), new Vector2(-600, 200), new Vector2(0, 525), new Vector2(945, -400) }) { var seul = PlaceDesEtiquettes.Trouver(pied, taille, ecran, feuillets); Libre(pied, seul, feuillets); }
            var ici = PlaceDesEtiquettes.Trouver(Vector2.zero, taille, ecran, feuillets); Assert.AreEqual(0, ici.center.x, 0.01f); Assert.Greater(ici.yMin, 10); Assert.Less(ici.yMin, 20, "rien ne gêne : juste au-dessus de son puits");
            var tirage = new System.Random(7);
            for (int tour = 0; tour < 60; tour++)
            {
                var pris = new List<Rect>(feuillets);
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

        // ---------- L'avis ----------

        // Le feu dit sa rue, la fièvre son point d'eau, quel que soit le nom que le monde leur donne.
        [Test]
        public void Un_avis_dit_ou_c_est_arrive()
        {
            string Dire(string sorte, string nom, long jours, long nombre) { string dit = MotsDuPlan.Prevenir(new AvisLu { Sorte = sorte, Nom = nom, IlYAJours = jours, Nombre = nombre, Lots = new List<int>() }); Propre(dit); return dit; }
            Assert.AreEqual("Le feu a pris rue de la Reine hier : 1 maison brûlée.", Dire(ClientQuartiers.FEU, "Rue de la Reine", 1, 1)); Assert.AreEqual("Le feu a pris grande rue du couchant il y a 12 jours : 7 maisons brûlées.", Dire(ClientQuartiers.FEU, "Grande rue du couchant", 12, 7));
            Assert.AreEqual("La fièvre est partie du puits de la place aujourd'hui : 603 malades.", Dire(ClientQuartiers.FIEVRE, "Puits de la place", 0, 603)); Assert.AreEqual("La fièvre est partie de la fontaine de la place hier : 1 malade.", Dire(ClientQuartiers.FIEVRE, "Fontaine de la place", 1, 1));
            Assert.AreEqual("La fièvre est partie du puits neuf, ruelle du Pré, hier : 12 malades.", Dire(ClientQuartiers.FIEVRE, "Puits neuf, Ruelle du Pré", 1, 12)); StringAssert.StartsWith("La fièvre est partie de la Leysse hier", Dire(ClientQuartiers.FIEVRE, "La Leysse", 1, 12)); StringAssert.StartsWith("La fièvre est partie du bachal de Lémenc hier", Dire(ClientQuartiers.FIEVRE, "Bachal de Lémenc", 1, 12));
            Assert.AreEqual("Le feu a pris rue de la Reine : 1 maison brûlée.", MotsDuPlan.Prevenir(new AvisLu { Sorte = ClientQuartiers.FEU, Nom = "Rue de la Reine", IlYAJours = 22, Nombre = 1, Lots = new List<int>() }, false), "un avis que le monde ne sert plus ne dit pas un jour passé");
            var lue = ClientCite.Relire(File.ReadAllText(PONT + "cite-chambery.json")).Donnees; Assert.IsNotEmpty(lue.Avis); foreach (var a in lue.Avis) Propre(MotsDuPlan.Prevenir(a));
        }

        // Le plus récent d'abord ; rangé, il laisse la place au précédent ; celui qu'on lit ne s'efface pas sous les yeux.
        [Test]
        public void Une_ruine_vieillit_avec_les_mois()
        {
            Assert.AreEqual(0, CiteDeMontagne.Age(1)); Assert.AreEqual(0, CiteDeMontagne.Age(30), "le premier mois, elle est noire comme au lendemain du feu"); Assert.That(CiteDeMontagne.Age(365), Is.InRange(0.5f, 0.95f), "un an après, l'herbe y est, sans avoir tout pris"); Assert.AreEqual(1, CiteDeMontagne.Age(900));
        }

        [Test]
        public void Un_avis_reste_le_temps_d_etre_lu()
        {
            AvisLu Avis(string sorte, long tick) => new AvisLu { Sorte = sorte, Nom = "Rue Basse", Tick = tick, Lots = new List<int>() }; var feu = Avis(ClientQuartiers.FEU, 18); var fievre = Avis(ClientQuartiers.FIEVRE, 40); var ranges = new HashSet<(string, long, string)>(); var rien = new List<AvisLu>();
            Assert.IsNull(AvisDeLaCite.Choisir(rien, ranges, null, 0)); Assert.AreSame(feu, AvisDeLaCite.Choisir(new List<AvisLu> { feu }, ranges, null, 0)); Assert.AreSame(fievre, AvisDeLaCite.Choisir(new List<AvisLu> { fievre, feu }, ranges, feu, 1), "le plus récent passe devant");
            Assert.AreSame(feu, AvisDeLaCite.Choisir(rien, ranges, feu, 1), "le monde n'en parle plus, mais on le lit encore"); Assert.IsNull(AvisDeLaCite.Choisir(rien, ranges, feu, AvisDeLaCite.TENUE + 1));
            ranges.Add((fievre.Sorte, fievre.Tick, fievre.Nom)); Assert.AreSame(feu, AvisDeLaCite.Choisir(new List<AvisLu> { fievre, feu }, ranges, fievre, 1), "rangé, il découvre le précédent"); ranges.Add((feu.Sorte, feu.Tick, feu.Nom)); Assert.IsNull(AvisDeLaCite.Choisir(new List<AvisLu> { fievre, feu }, ranges, feu, 1)); Assert.IsNull(AvisDeLaCite.Choisir(rien, ranges, feu, 1));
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
