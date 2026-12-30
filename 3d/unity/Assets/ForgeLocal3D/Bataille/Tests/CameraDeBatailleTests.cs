using NUnit.Framework;
using UnityEngine;

namespace Forge.Bataille.Tests
{
    // La caméra du champ, menée comme la souris la mène : où elle vise et de quelle distance.
    public sealed class CameraDeBatailleTests
    {
        CameraDeBataille oeil;
        [SetUp] public void Ouvrir() { oeil = new GameObject("Œil", typeof(Camera)).AddComponent<CameraDeBataille>(); Appeler("Awake"); }
        // Hors du jeu, Unity n'éveille pas la caméra et ne la pose pas : l'épreuve le fait.
        void Appeler(string nom, params object[] avec) => typeof(CameraDeBataille).GetMethod(nom, System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance).Invoke(oeil, avec);
        [TearDown] public void Fermer() => Object.DestroyImmediate(oeil.gameObject);

        [Test] public void Un_cran_approche_de_ce_qu_on_montre()
        {
            oeil.Aller(Vector2.zero, 30, 100, true); oeil.Approcher(1, new Vector2(0, 300), true); Assert.AreEqual(82, oeil.Distance, 0.01f); Assert.AreEqual(54, oeil.Vise.y, 0.01f); Assert.AreEqual(0, oeil.Vise.x, 0.01f); Assert.AreEqual(30, oeil.Cap, "le cap ne change pas");
        }

        // Au ras du sol, une troupe montrée à trois cents mètres reste à trois cents mètres si la caméra n'avance plus.
        [Test] public void Au_plus_pres_la_molette_avance_encore()
        {
            oeil.Aller(Vector2.zero, 0, CameraDeBataille.PRES, true); for (int k = 0; k < 12; k++) oeil.Approcher(1, new Vector2(0, 300), true); Assert.AreEqual(CameraDeBataille.PRES, oeil.Distance); Assert.AreEqual(300, oeil.Vise.y, 30);
        }

        // La main ne bouge pas, l'image oui : au dernier cran, la souris montre un sol bien plus loin que celui du premier.
        [Test] public void Une_main_immobile_mene_a_ce_qu_elle_montrait()
        {
            var vue = oeil.GetComponent<Camera>(); oeil.sol = (x, z) => 0; oeil.portee = new Vector2(5000, 5000); oeil.Aller(Vector2.zero, 0, 160, true); Montrer(); var ici = new Vector2(vue.pixelWidth * 0.6f, vue.pixelHeight * 0.65f); Assert.IsTrue(oeil.SousLaSouris(ici, out var montre));
            for (int k = 0; k < 14; k++) { oeil.Rouler(1, ici, k * 0.05f, true); Montrer(); }
            Assert.Less(Vector2.Distance(oeil.Vise, new Vector2(montre.x, montre.z)), 0.1f * new Vector2(montre.x, montre.z).magnitude); Assert.IsTrue(oeil.SousLaSouris(ici, out var apres)); Assert.Greater(Vector3.Distance(montre, apres), 20, "l'image n'a pas glissé : l'épreuve ne prouve rien");
            // On a cessé de rouler, ou l'on montre autre chose : la cible est ce que la souris montre maintenant.
            var avant = oeil.Vise; oeil.Rouler(6, ici, 5, true); Assert.Less(Vector2.Distance(oeil.Vise, new Vector2(apres.x, apres.z)), 0.5f * Vector2.Distance(avant, new Vector2(apres.x, apres.z)));
            void Montrer() => Appeler("Poser", 0.1f);
        }

        // Au ras du sol, la moitié de l'écran est du ciel : la molette y avance aussi.
        [Test] public void Vers_le_ciel_on_va_droit_devant()
        {
            var vue = oeil.GetComponent<Camera>(); oeil.sol = (x, z) => 0; oeil.Aller(Vector2.zero, 90, CameraDeBataille.PRES, true); Appeler("Poser", 0.1f); var ciel = new Vector2(vue.pixelWidth * 0.5f, vue.pixelHeight * 0.95f); Assert.IsFalse(oeil.SousLaSouris(ciel, out _));
            for (int k = 0; k < 7; k++) oeil.Rouler(1, ciel, k * 0.05f, true); Assert.AreEqual(60, oeil.Vise.x, 5, "on regarde vers l'est"); Assert.AreEqual(0, oeil.Vise.y, 1);
        }

        [Test] public void On_s_eloigne_tout_droit_et_sans_rien_montrer_on_approche_sur_place()
        {
            oeil.Aller(new Vector2(10, 20), 0, 100, true); oeil.Approcher(-1, new Vector2(0, 300), true); Assert.Greater(oeil.Distance, 120); Assert.AreEqual(new Vector2(10, 20), oeil.Vise); oeil.Approcher(3, null, true); Assert.Less(oeil.Distance, 70); Assert.AreEqual(new Vector2(10, 20), oeil.Vise);
            for (int k = 0; k < 40; k++) oeil.Approcher(-1, null, true); Assert.AreEqual(CameraDeBataille.LOIN, oeil.Distance);
        }
    }
}
