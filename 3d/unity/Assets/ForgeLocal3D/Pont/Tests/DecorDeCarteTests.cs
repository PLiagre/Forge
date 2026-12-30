using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests {
    // Ce que la carte reprend de Chambéry est complet et suit sa fiche : une matière pour chaque sol, chaque essence dessinée avec ses feuilles, et sur la planche
    // un arbre dans chacune de ses cases, qui n'en déborde pas.
    public sealed class DecorDeCarteTests {
        private const string FICHE = "/ForgeLocal3D/Montagne/Modeles/arbres-de-carte.json";
        // Les essences qui se dénudent l'hiver : les autres gardent leurs feuilles, ou n'en ont pas.
        private static readonly string[] SE_DENUDENT = { "chene", "hetre", "tilleul", "frene", "bouleau", "peuplier", "saule", "fruitier", "meleze", "buisson" };
        // Des touffes : une seule forme leur suffit.
        private static readonly string[] TOUFFES = { "genet", "bruyere" };
        // Un texel de la planche montre l'arbre à partir de cette opacité.
        private const float VU = .5f;
        private static DecorDeCarte Decor => Resources.Load<DecorDeCarte>(DecorDeCarte.RESSOURCE);

        [Test] public void Chaque_matiere_du_sol_a_sa_couche() {
            DecorDeCarte d = Decor; Assert.IsNotNull(d, "aucun décor"); Assert.IsNotNull(d.matieres); Assert.IsNotNull(d.reliefs); Assert.AreEqual(DecorDeCarte.MATIERES.Length, d.couches.Length);
            for (int m = 0; m < d.couches.Length; m++) { Vector4 c = d.couches[m]; Assert.IsTrue(c.w == Mathf.Floor(c.w) && c.w >= 0 && c.w < Mathf.Min(d.matieres.depth, d.reliefs.depth), DecorDeCarte.MATIERES[m] + " : couche " + c.w); Assert.IsTrue(c.x >= 1 && c.y >= 1 && c.z >= 1, DecorDeCarte.MATIERES[m] + " : l'inverse d'une couleur est " + c); }
            Assert.AreEqual(d.couches.Length, d.couches.Select(c => c.w).Distinct().Count(), "deux sols ont la même matière");
        }

        [Test] public void Chaque_essence_a_ses_silhouettes_et_celles_qui_se_denudent_aussi_sans_feuilles() {
            DecorDeCarte d = Decor; var parEssence = d.silhouettes.ToLookup(s => s.essence); Assert.AreEqual(4, d.elevations.Length, "quatre hauteurs de vue"); CollectionAssert.IsOrdered(d.elevations);
            CollectionAssert.AreEquivalent(ArbresDeCarte.ESSENCES, parEssence.Select(g => g.Key), "les essences que la carte plante et celles de la planche");
            foreach (var g in parEssence) { Assert.GreaterOrEqual(g.Count(s => !s.nue), TOUFFES.Contains(g.Key) ? 1 : 2, g.Key + " : tous ses arbres ont la même forme"); Assert.AreEqual(SE_DENUDENT.Contains(g.Key), g.Any(s => s.nue), g.Key + " : sans feuilles"); }
            using var arbres = ArbresDeCarte.Planter(d); Assert.IsNotNull(arbres, "le décor ne plante aucun arbre");
        }

        // La planche d'Unity suit la fiche que `silhouettes.py` écrit à côté d'elle.
        [Test] public void Le_decor_suit_la_fiche_de_la_planche() {
            DecorDeCarte d = Decor; var f = LecteurJson.LireObjet(File.ReadAllText(Application.dataPath + FICHE)); int cote = (int)(double)f["cote"]; float N(object x) => (float)(double)x;
            Assert.AreEqual((N(f["colonnes"]), N(f["rangees"]), N(f["soleil"]), N(f["ciel"])), ((float)d.colonnes, (float)d.rangees, d.soleil, d.ciel)); CollectionAssert.AreEqual(((List<object>)f["elevations"]).Select(N), d.elevations);
            foreach (Texture2D t in new[] { d.arbres, d.lumieres }) Assert.AreEqual((cote * d.colonnes, cote * d.rangees), (t.width, t.height), t.name + " n'a pas la taille de sa fiche");
            var formes = ((List<object>)f["silhouettes"]).Cast<Dictionary<string, object>>().Select(s => ((string)s["essence"], (bool)s["nue"], (int)(double)s["case"], N(s["milieu"]), N(s["demi"])));
            CollectionAssert.AreEqual(formes, d.silhouettes.Select(s => (s.essence, s.nue, s.premiere, s.milieu, s.demi)), "les silhouettes d'Unity ne sont pas celles de la fiche");
        }

        [Test] public void Chaque_case_de_la_planche_porte_un_arbre_qui_n_en_deborde_pas() {
            DecorDeCarte d = Decor; Color32[] texels = Lire(d.arbres); int large = d.arbres.width, cote = large / d.colonnes, cases = d.colonnes * d.rangees; var prises = new HashSet<int>();
            foreach (DecorDeCarte.Silhouette s in d.silhouettes)
                for (int e = 0; e < d.elevations.Length; e++) {
                    int k = s.premiere + e, x0 = k % d.colonnes * cote, y0 = k / d.colonnes * cote, vus = 0, auBord = 0; string quoi = s.essence + (s.nue ? " nu" : "") + ", case " + k; Assert.IsTrue(k < cases && prises.Add(k), quoi + " : hors de la planche, ou déjà prise");
                    for (int y = 0; y < cote; y++) for (int x = 0; x < cote; x++) if (texels[(y0 + y) * large + x0 + x].a > 255 * VU) { vus++; if (x == 0 || y == 0 || x == cote - 1 || y == cote - 1) auBord++; }
                    Assert.IsTrue(vus > .02f * cote * cote && vus < .9f * cote * cote, quoi + " : " + vus + " texels sur " + cote * cote); Assert.Zero(auBord, quoi + " touche le bord de sa case : un morceau s'en verrait chez sa voisine");
                }
            Assert.Greater(prises.Count, 200, "échantillon vide");
        }
        // Ce que la plume dessine de loin : toutes les sortes que la carte demande, et la jumelle d'hiver de celles qui perdent leurs feuilles ; chacune tient dans ses cases, à elle seule, et suit
        // la fiche que `encres.py` écrit à côté de la planche.
        [Test] public void Chaque_dessin_a_la_plume_tient_dans_ses_cases_et_un_bois_nu_a_perdu_son_ombre() {
            DecorDeCarte d = Decor; string[] nus = { "futaie", "bosquet", "meles", "verger" }; CollectionAssert.AreEquivalent(DessinsDeCarte.SORTES.Concat(nus.Select(n => n + DessinsDeCarte.EN_HIVER)), d.sortes.Select(s => s.nom), "les sortes que la carte dessine et celles de la planche");
            var f = (Dictionary<string, object>)LecteurJson.LireObjet(File.ReadAllText(Application.dataPath + FICHE_DES_ENCRES))["encres"]; int N(object x) => (int)(double)x; int cote = N(f["case"]);
            CollectionAssert.AreEqual(((List<object>)f["dessins"]).Cast<Dictionary<string, object>>().Select(s => ((string)s["nom"], N(s["premiere"]), N(s["nombre"]))), d.sortes.Select(s => (s.nom, s.premiere, s.nombre)), "les dessins d'Unity ne sont pas ceux de la fiche");
            Assert.AreEqual((cote * d.colonnesDesEncres, cote * d.rangeesDesEncres), (d.encres.width, d.encres.height)); Assert.AreEqual(N(f["pied"]) / (float)cote, d.pied, 1e-6f);
            Color32[] texels = Lire(d.encres); var prises = new HashSet<int>(); var ombres = new Dictionary<string, double>();
            foreach (DecorDeCarte.Sorte s in d.sortes) {
                double ombre = 0; Assert.Greater(s.nombre, 1, s.nom + " : toujours le même dessin");
                for (int k = s.premiere; k < s.premiere + s.nombre; k++) {
                    int encre = 0, bord = 0; Assert.IsTrue(k < d.colonnesDesEncres * d.rangeesDesEncres && prises.Add(k), s.nom + ", case " + k + " : hors de la planche, ou déjà prise");
                    Parcourir(texels, d.encres.width, cote, k % d.colonnesDesEncres, d.rangeesDesEncres - 1 - k / d.colonnesDesEncres, (x, y, c) => { ombre += c.g; if (c.r > 255 * VU) encre++; if ((c.r > 255 * VU || c.a > 255 * VU) && (x == 0 || y == 0 || x == cote - 1 || y == cote - 1)) bord++; });
                    Assert.Greater(encre, .005f * cote * cote, s.nom + ", case " + k + " : presque aucune encre"); Assert.Zero(bord, s.nom + ", case " + k + " touche le bord de sa case : un morceau s'en verrait chez sa voisine");
                }
                ombres[s.nom] = ombre / s.nombre;
            }
            Assert.Greater(prises.Count, 150, "échantillon vide"); foreach (string n in nus) Assert.Less(ombres[n + DessinsDeCarte.EN_HIVER], .9 * ombres[n], n + " : sans feuilles, autant d'ombre qu'en été");
        }
        private const string FICHE_DES_ENCRES = "/ForgeLocal3D/Montagne/Modeles/encres-de-carte.json";

        // Les villes en miniature : chaque façon de bâtir a les siennes, une ville plus grande tient plus de place, et la place que la carte lui compte est celle de son dessin.
        [Test] public void Chaque_facon_de_batir_a_ses_villes_et_la_place_qu_on_leur_compte_est_la_leur() {
            DecorDeCarte d = Decor; Assert.AreEqual((VignettesDeCarte.COUPOLES + 1, VignettesDeCarte.CHATEAU * d.variantes), (d.rangeesDesVilles, d.colonnesDesVilles)); CollectionAssert.AllItemsAreUnique(d.facons); Assert.AreEqual(d.rangeesDesVilles, d.facons.Length); Assert.Greater(d.variantes, 1);
            Color32[] texels = Lire(d.villes); int cote = d.villes.width / d.colonnesDesVilles; var empreintes = new HashSet<long>(); int jugees = 0;
            for (int f = 0; f < d.rangeesDesVilles; f++) {
                int avant = 0;
                for (int taille = 1; taille <= VignettesDeCarte.CHATEAU; taille++) for (int v = 0; v < d.variantes; v++) {
                    int plein = 0, bord = 0; float large = 0f, haut = 0f; long empreinte = 17; string quoi = d.facons[f] + ", " + (taille == VignettesDeCarte.CHATEAU ? "château" : "taille " + taille) + ", " + v;
                    Parcourir(texels, d.villes.width, cote, (taille - 1) * d.variantes + v, d.rangeesDesVilles - 1 - f, (x, y, c) => { empreinte = empreinte * 31 + c.r + 7 * c.g + 13 * c.b; if (c.a <= 255 * VU) return; plein++; large = Mathf.Max(large, Mathf.Abs(x + .5f - cote / 2f) / cote); haut = Mathf.Max(haut, (y + .5f) / cote - d.pied); if (x == 0 || y == 0 || x == cote - 1 || y == cote - 1) bord++; });
                    Assert.Zero(bord, quoi + " touche le bord de sa case"); Assert.AreEqual(VignettesDeCarte.DemiLargeur(taille), large, .03f, quoi + " : sa demi-largeur"); Assert.IsTrue(haut >= VignettesDeCarte.Hauteur(taille) - .12f && haut <= VignettesDeCarte.Hauteur(taille) + .12f, quoi + " : sa hauteur, " + haut);
                    if (taille <= VignettesDeCarte.TAILLE_MAX && v == 0) { Assert.Greater(plein, avant, quoi + " n'est pas plus grande que celle d'avant"); avant = plein; }
                    Assert.IsTrue(empreintes.Add(empreinte), quoi + " est le dessin d'une autre"); jugees++;
                }
            }
            Assert.AreEqual(5 * 4 * 2, jugees, "échantillon vide");
        }
        // Une ville est bâtie à la façon de sa terre : des coupoles chez les orthodoxes, un minaret et des terrasses chez les musulmans, sous tous les ciels ; chez les catholiques, celle de leur climat.
        [TestCase(PaysageLu.CATHOLIQUE, 1200, 10.0, PlanDeBourg.TEMPERE)] [TestCase(PaysageLu.CATHOLIQUE, 820, 14.5, PlanDeBourg.MIDI)] [TestCase(PaysageLu.CATHOLIQUE, 760, 3.0, PlanDeBourg.NORD)] [TestCase(PaysageLu.CATHOLIQUE, 90, 21.0, PlanDeBourg.MIDI)]
        [TestCase(PaysageLu.ORTHODOXE, 600, 11.0, VignettesDeCarte.COUPOLES)] [TestCase(PaysageLu.ORTHODOXE, 90, 21.0, VignettesDeCarte.COUPOLES)] [TestCase(PaysageLu.MUSULMANE, 700, 11.0, PlanDeBourg.ARIDE)] [TestCase(PaysageLu.MUSULMANE, 90, 21.0, PlanDeBourg.ARIDE)]
        public void Une_ville_est_batie_a_la_facon_de_sa_terre(string culte, int pluieMm, double moyenneC, int facon) => Assert.AreEqual(facon, VignettesDeCarte.FaconDe(PaysageDeTest.De(culte, pluieMm, moyenneC, new PaysageDeTest.Lieu(7, 5000, 5000)).De(7)));

        // Chaque texel d'une case, compté depuis son coin du bas ; `rangee` se compte depuis le bas de la planche.
        private static void Parcourir(Color32[] texels, int large, int cote, int colonne, int rangee, Action<int, int, Color32> voir) { for (int y = 0; y < cote; y++) for (int x = 0; x < cote; x++) voir(x, y, texels[(rangee * cote + y) * large + colonne * cote + x]); }
        // Les texels d'une planche que le processeur ne garde pas.
        private static Color32[] Lire(Texture2D t) {
            var cible = RenderTexture.GetTemporary(t.width, t.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear); var avant = RenderTexture.active; var copie = new Texture2D(t.width, t.height, TextureFormat.RGBA32, false, true);
            try { Graphics.Blit(t, cible); RenderTexture.active = cible; copie.ReadPixels(new Rect(0, 0, t.width, t.height), 0, 0, false); return copie.GetPixels32(); }
            finally { RenderTexture.active = avant; RenderTexture.ReleaseTemporary(cible); UnityEngine.Object.DestroyImmediate(copie); }
        }
    }
}
