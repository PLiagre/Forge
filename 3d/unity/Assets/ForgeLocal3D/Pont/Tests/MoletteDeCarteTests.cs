using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests {
    // La molette de la carte : ses crans glissent, et la vue ne s'arrête jamais entre la terre et le papier.
    public sealed class MoletteDeCarteTests {
        const float IMAGE_S = 1f / 60f, TERRE = SolDeCarte.DEMI_DE_LA_TERRE_KM, FEUILLE = SolDeCarte.DEMI_DE_LA_FEUILLE_KM;

        // La hauteur où une vue s'arrête après ce geste, et ce qu'elle a parcouru à chaque image.
        static float Arret(MoletteDeCarte molette, float demi, float crans, List<float> parts = null) {
            for (int image = 0; image < 120; image++) { float part = molette.Pas(image == 0 ? crans : 0f, demi, IMAGE_S); parts?.Add(part); demi *= Mathf.Pow(VueDeCarte.PAS_DE_ZOOM, part); }
            return demi;
        }

        [Test] public void Un_cran_se_donne_en_entier_et_sans_saut([Values(1f, -1f, 3f)] float crans) {
            var parts = new List<float>(); float demi = Arret(new MoletteDeCarte(), 30f, crans, parts); float somme = 0f; foreach (float p in parts) somme += p;
            Assert.AreEqual(crans, somme, 1e-3f, "la molette perd ou invente des crans"); Assert.AreEqual(30f * Mathf.Pow(VueDeCarte.PAS_DE_ZOOM, crans), demi, .02f);
            Assert.Less(Mathf.Abs(parts[0]), .25f * Mathf.Abs(crans), "la vue saute à la première image"); Assert.AreEqual(0f, parts[45], "la vue glisse encore après trois quarts de seconde");
            for (int k = 1; k < parts.Count; k++) Assert.GreaterOrEqual(parts[k] * Mathf.Sign(crans), 0f, "la vue revient sur ses pas à l'image " + k);
        }
        [Test] public void La_vue_ne_s_arrete_jamais_entre_la_terre_et_le_papier() {
            int entre = 0;
            for (float depart = VueDeCarte.DEMI_MIN_KM; depart < 1200f; depart *= 1.03f) foreach (float crans in new[] { -3f, -1f, -.2f, .2f, 1f, 3f }) {
                if (depart > TERRE && depart < FEUILLE) continue; float simple = depart * Mathf.Pow(VueDeCarte.PAS_DE_ZOOM, crans), arret = Arret(new MoletteDeCarte(), depart, crans);
                if (simple > TERRE && simple < FEUILLE) { entre++; Assert.AreEqual(crans > 0f ? TERRE : FEUILLE, arret, .1f, "de " + depart + " km, " + crans + " cran laisse la vue entre la terre et le papier"); }
                else Assert.AreEqual(simple, arret, simple * 1e-3f, "de " + depart + " km, " + crans + " cran ne mène pas où il doit");
            }
            Assert.Greater(entre, 10, "échantillon vide : aucun geste ne tombait dans le passage");
        }
        [Test] public void Un_geste_contraire_repart_d_ou_l_on_est() {
            var molette = new MoletteDeCarte(); float demi = 300f; for (int image = 0; image < 3; image++) demi *= Mathf.Pow(VueDeCarte.PAS_DE_ZOOM, molette.Pas(image == 0 ? 4f : 0f, demi, IMAGE_S));
            float ici = demi; Assert.Less(ici, 299f, "échantillon vide : la vue n'a pas bougé"); Assert.AreEqual(ici / VueDeCarte.PAS_DE_ZOOM, Arret(molette, ici, -1f), .3f, "le geste d'avant continue contre celui-ci");
        }
        // Aux deux bouts du passage, plus rien ne change : d'un côté la terre entière, de l'autre la feuille entière.
        [Test] public void Le_passage_tient_entre_ses_deux_bouts() {
            Assert.AreEqual((0f, 0f, 1f, 1f), (SolDeCarte.Feuille(TERRE), SolDeCarte.PartDesPays(TERRE), BourgsDeCarte.Reste(TERRE), ArbresDeCarte.Reste(TERRE)), "sous le passage, la terre n'est pas entière");
            Assert.AreEqual((1f, 1f, 0f, 0f), (SolDeCarte.Feuille(FEUILLE), SolDeCarte.PartDesPays(FEUILLE), BourgsDeCarte.Reste(FEUILLE), ArbresDeCarte.Reste(FEUILLE)), "au-dessus du passage, la feuille n'est pas entière");
        }
    }
}
