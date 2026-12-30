using NUnit.Framework;
using UnityEngine;

namespace Forge.Bataille.Tests
{
    // La caméra du champ, menée comme la souris la mène : où elle vise et de quelle distance.
    public sealed class CameraDeBatailleTests
    {
        CameraDeBataille oeil;
        [SetUp] public void Ouvrir() => oeil = new GameObject("Œil", typeof(Camera)).AddComponent<CameraDeBataille>();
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

        [Test] public void On_s_eloigne_tout_droit_et_sans_rien_montrer_on_approche_sur_place()
        {
            oeil.Aller(new Vector2(10, 20), 0, 100, true); oeil.Approcher(-1, new Vector2(0, 300), true); Assert.Greater(oeil.Distance, 120); Assert.AreEqual(new Vector2(10, 20), oeil.Vise); oeil.Approcher(3, null, true); Assert.Less(oeil.Distance, 70); Assert.AreEqual(new Vector2(10, 20), oeil.Vise);
            for (int k = 0; k < 40; k++) oeil.Approcher(-1, null, true); Assert.AreEqual(CameraDeBataille.LOIN, oeil.Distance);
        }
    }
}
