using System.Collections.Generic;
using System.Linq;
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
        public static IEnumerable<Text> Textes(Transform racine) => racine.GetComponentsInChildren<Text>(false).Where(t => t.enabled && t.text.Length > 0);

        // Les textes montrés qui dépassent leur boîte : d'une ligne, plus larges qu'elle ; à la ligne, plus hauts. Une boîte sans largeur n'en a pas encore reçu.
        public static string[] Debordent(Transform racine) => Textes(racine).Where(t =>
        {
            var boite = t.rectTransform.rect; if (boite.width <= 0) return false;
            return t.horizontalOverflow == HorizontalWrapMode.Wrap ? boite.height > 0 && t.preferredHeight > boite.height + 2 : t.preferredWidth > boite.width + 1.5f;
        }).Select(t => t.transform.parent.name + "/" + t.name + " : " + t.text).ToArray();

        // Les boutons à icône, montrés, dont l'icône manque.
        public static string[] SansIcone(Transform racine) => racine.GetComponentsInChildren<Button>(false).Where(b => b.transform.Find("Icône") != null && (!b.transform.Find("Icône").TryGetComponent<RawImage>(out var i) || i.texture == null)).Select(b => b.name).ToArray();

        // Ce que les textes et les infobulles montrés trahissent du monde : un identifiant, un numéro de tick.
        public static string[] Fuites(Transform racine, params string[] identifiants) => Textes(racine).Select(t => t.text).Concat(racine.GetComponentsInChildren<Infobulle>(false).Select(i => i.Phrase).Where(p => !string.IsNullOrEmpty(p)))
            .Select(t => (t, faute: TexteDuMonde.Interdit(t, identifiants))).Where(x => x.faute != null).Select(x => x.faute + " dans « " + x.t + " »").ToArray();

        public static void Juger(Transform racine, params string[] identifiants)
        {
            Canvas.ForceUpdateCanvases(); Assert.That(Textes(racine), Is.Not.Empty, "échantillon vide : aucun texte à l'écran"); Assert.That(EcranDuPays.CommandesMuettes(racine), Is.Empty, "des commandes ne disent pas ce qu'elles font");
            Assert.That(SansIcone(racine), Is.Empty, "des commandes sans icône"); Assert.That(Debordent(racine), Is.Empty, "des textes sortent de leur boîte"); Assert.That(Fuites(racine, identifiants), Is.Empty);
        }

        // Le rectangle d'un cadre dans le monde, et ceux qui se recouvrent d'une même liste, à un demi-point de toile près.
        public static Rect Place(RectTransform t) { var c = new Vector3[4]; t.GetWorldCorners(c); return Rect.MinMaxRect(c.Min(v => v.x), c.Min(v => v.y), c.Max(v => v.x), c.Max(v => v.y)); }
        public static string[] Recouvrements(params RectTransform[] cadres)
        {
            var fautes = new List<string>(); Vector2 marge = Vector2.one * (.5f * cadres[0].lossyScale.x); for (int i = 0; i < cadres.Length; i++) for (int j = i + 1; j < cadres.Length; j++) { Rect a = Place(cadres[i]), b = Place(cadres[j]); a.min += marge; a.max -= marge; if (a.Overlaps(b)) fautes.Add(cadres[i].name + " sur " + cadres[j].name); } return fautes.ToArray();
        }
        // La commande montrée de ce nom.
        public static Button Commande(Transform racine, string nom) { var b = racine.GetComponentsInChildren<Button>(false).Where(x => x.name == nom).ToArray(); Assert.That(b.Length, Is.EqualTo(1), "« " + nom + " » : " + b.Length + " commandes parmi " + string.Join(", ", racine.GetComponentsInChildren<Button>(false).Select(x => x.name))); return b[0]; }
        public static bool Montre(Transform racine, string texte) => Textes(racine).Any(t => t.text == texte);
        // La valeur écrite au bout de la ligne qui porte ce nom.
        public static string Valeur(Transform racine, string ligne) => Textes(racine).Where(t => t.transform.parent.name == ligne).Select(t => t.text).LastOrDefault();
    }

    public sealed class JugesDeLEcranTests
    {
        // Les juges voient la faute qu'ils cherchent : une commande muette, un texte trop long, un identifiant, deux cadres l'un sur l'autre.
        [Test] public void Chaque_juge_voit_sa_faute()
        {
            var toile = new GameObject("Toile témoin", typeof(RectTransform), typeof(Canvas));
            try
            {
                var page = SocleInterface.Cadre(toile.transform, "Page", 0, 0, 300, 200); new BoutonIcone(page, 40, 40, 24).Regler(new Geste("Bâtir", "Cabinet/construire", () => { }, "Bâtit.")); Pieces.Ecrire(page, "Titre", "Chambéry", 0, 50, 200, 24); JugesDeLEcran.Juger(toile.transform, "grande-12");
                var muette = SocleInterface.Cadre(page, "Muette", 100, 0, 40, 40).gameObject.AddComponent<Button>(); Assert.That(EcranDuPays.CommandesMuettes(toile.transform), Is.EqualTo(new[] { "Muette" })); Object.DestroyImmediate(muette.gameObject);
                var long_ = Pieces.Ecrire(page, "Titre", "Un titre beaucoup trop long pour sa boîte", 0, 80, 60, 24); Assert.That(JugesDeLEcran.Debordent(toile.transform), Has.Length.EqualTo(1)); Object.DestroyImmediate(long_.gameObject);
                var fuite = Pieces.Ecrire(page, "Titre", "Maison grande-12", 0, 80, 200, 24); Assert.That(JugesDeLEcran.Fuites(toile.transform, "grande-12"), Has.Length.EqualTo(1)); Object.DestroyImmediate(fuite.gameObject);
                RectTransform a = SocleInterface.Cadre(page, "A", 0, 0, 50, 50), b = SocleInterface.Cadre(page, "B", 40, 0, 50, 50), c = SocleInterface.Cadre(page, "C", 90, 0, 50, 50); Assert.That(JugesDeLEcran.Recouvrements(a, b, c), Is.EqualTo(new[] { "A sur B" }));
            }
            finally { Object.DestroyImmediate(toile); }
        }
    }
}
