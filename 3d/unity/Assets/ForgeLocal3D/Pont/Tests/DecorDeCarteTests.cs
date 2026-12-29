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
        // Les texels d'une planche que le processeur ne garde pas.
        private static Color32[] Lire(Texture2D t) {
            var cible = RenderTexture.GetTemporary(t.width, t.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear); var avant = RenderTexture.active; var copie = new Texture2D(t.width, t.height, TextureFormat.RGBA32, false, true);
            try { Graphics.Blit(t, cible); RenderTexture.active = cible; copie.ReadPixels(new Rect(0, 0, t.width, t.height), 0, 0, false); return copie.GetPixels32(); }
            finally { RenderTexture.active = avant; RenderTexture.ReleaseTemporary(cible); UnityEngine.Object.DestroyImmediate(copie); }
        }
    }
}
