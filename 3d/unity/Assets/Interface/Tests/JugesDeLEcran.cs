using System.Collections.Generic;
using System.Linq;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    // Ce que tout écran du pays doit tenir, quel que soit ce qu'il montre : chaque commande a son icône et dit ce qu'elle fait au survol, aucun texte ne sort de sa
    // boîte ni ne montre un identifiant du monde.
    static class JugesDeLEcran
    {
        public static void Juger(Transform racine, params string[] identifiants) => Assert.That(DefautsDeLEcran.Tous(racine, identifiants), Is.Empty);

        // La commande montrée de ce nom.
        public static Button Commande(Transform racine, string nom) { var b = racine.GetComponentsInChildren<Button>(false).Where(x => x.name == nom).ToArray(); Assert.That(b.Length, Is.EqualTo(1), "« " + nom + " » : " + b.Length + " commandes parmi " + string.Join(", ", racine.GetComponentsInChildren<Button>(false).Select(x => x.name))); return b[0]; }
        public static bool Montre(Transform racine, string texte) => DefautsDeLEcran.Textes(racine).Any(t => t.text == texte);
        // La valeur écrite au bout de la ligne qui porte ce nom.
        public static string Valeur(Transform racine, string ligne) => DefautsDeLEcran.Textes(racine).Where(t => t.transform.parent.name == ligne).Select(t => t.text).LastOrDefault();
    }

    public sealed class JugesDeLEcranTests
    {
        // Les juges voient la faute qu'ils cherchent : une commande muette, un texte trop long, une rangée trop pleine, un identifiant, deux cadres l'un sur l'autre, un cadre hors de l'écran.
        [Test] public void Chaque_juge_voit_sa_faute()
        {
            var toile = new GameObject("Toile témoin", typeof(RectTransform), typeof(Canvas));
            try
            {
                var page = SocleInterface.Cadre(toile.transform, "Page", 0, 0, 300, 200); new BoutonIcone(page, 40, 40, 24).Regler(new Geste("Bâtir", "Cabinet/construire", () => { }, "Bâtit.")); Pieces.Ecrire(page, "Titre", "Chambéry", 0, 50, 200, 24); JugesDeLEcran.Juger(toile.transform, "grande-12");
                var muette = SocleInterface.Cadre(page, "Muette", 100, 0, 40, 40).gameObject.AddComponent<Button>(); Assert.That(EcranDuPays.CommandesMuettes(toile.transform), Is.EqualTo(new[] { "Muette" })); Object.DestroyImmediate(muette.gameObject);
                var long_ = Pieces.Ecrire(page, "Titre", "Un titre beaucoup trop long pour sa boîte", 0, 80, 60, 24); Assert.That(DefautsDeLEcran.Debordent(toile.transform), Has.Length.EqualTo(1)); Object.DestroyImmediate(long_.gameObject);
                var pleine = SocleInterface.Cadre(page, "Pleine", 0, 80, 100, 24); pleine.gameObject.AddComponent<Button>(); var case_ = Pieces.Ecrire(pleine, "Case", "+12", 90, 0, 40, 24); Assert.That(DefautsDeLEcran.SortentDeLeurRangee(toile.transform), Is.EqualTo(new[] { "Pleine/Case" })); case_.enabled = false; Assert.That(DefautsDeLEcran.SortentDeLeurRangee(toile.transform), Is.Empty, "un texte éteint ne sort de rien"); Pieces.Couvrir(pleine, "Cerne", -4, -4, -4, -4).gameObject.AddComponent<Image>(); Assert.That(DefautsDeLEcran.SortentDeLeurRangee(toile.transform), Is.Empty, "un cerne entoure sa rangée"); Object.DestroyImmediate(pleine.gameObject);
                var trait = Pieces.Ecrire(page, "Titre", "Aix-les-Bains : \u22124 t, -11,7 t", 0, 80, 300, 24); Assert.That(DefautsDeLEcran.SansSigneMoins(toile.transform), Has.Length.EqualTo(1)); trait.text = "Aix-les-Bains : \u22124 t, 2-3 fois"; Assert.That(DefautsDeLEcran.SansSigneMoins(toile.transform), Is.Empty); UnityEngine.Object.DestroyImmediate(trait.gameObject);
                var fuite = Pieces.Ecrire(page, "Titre", "Maison grande-12", 0, 80, 200, 24); Assert.That(DefautsDeLEcran.Fuites(toile.transform, "grande-12"), Has.Length.EqualTo(1)); Object.DestroyImmediate(fuite.gameObject);
                RectTransform a = SocleInterface.Cadre(page, "A", 0, 0, 50, 50), b = SocleInterface.Cadre(page, "B", 40, 0, 50, 50), c = SocleInterface.Cadre(page, "C", 90, 0, 50, 50); Assert.That(DefautsDeLEcran.Recouvrements(a, b, c), Is.EqualTo(new[] { "A sur B" }));
                var camera = new GameObject("Œil qui penche").AddComponent<Camera>(); camera.transform.SetParent(toile.transform.parent); camera.transform.rotation = Quaternion.Euler(50, 30, 0); var ecran = new RenderTexture(1920, 1080, 0); camera.targetTexture = ecran; try { var t = toile.GetComponent<Canvas>(); t.renderMode = RenderMode.ScreenSpaceCamera; t.worldCamera = camera; Canvas.ForceUpdateCanvases(); Assert.That(DefautsDeLEcran.Recouvrements(a, b, c), Is.EqualTo(new[] { "A sur B" }), "une toile penchée se juge à plat"); Assert.That(DefautsDeLEcran.HorsDeLEcran(a, b, c), Is.Empty); c.anchoredPosition = new Vector2(1890, 0); Assert.That(DefautsDeLEcran.HorsDeLEcran(a, b, c), Is.EqualTo(new[] { "C" })); } finally { camera.targetTexture = null; Object.DestroyImmediate(ecran); Object.DestroyImmediate(camera.gameObject); }
            }
            finally { Object.DestroyImmediate(toile); }
        }
    }
}
