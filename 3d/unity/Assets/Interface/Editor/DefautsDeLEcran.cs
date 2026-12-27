using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface.Editor
{
    // Les défauts qu'un écran peut avoir, quel que soit ce qu'il montre : une commande muette ou sans icône, un texte qui sort de sa boîte, un identifiant du
    // monde, deux cadres l'un sur l'autre. Les tests les cherchent sur des réponses figées, les captures sur l'écran branché au service.
    public static class DefautsDeLEcran
    {
        public static IEnumerable<Text> Textes(Transform racine) => racine.GetComponentsInChildren<Text>(false).Where(t => t.enabled && t.text.Length > 0);

        // Les textes montrés qui dépassent leur boîte : d'une ligne, plus larges qu'elle ; à la ligne, plus hauts. Une boîte sans largeur n'en a pas encore reçu.
        public static string[] Debordent(Transform racine) => Textes(racine).Where(t =>
        {
            var boite = t.rectTransform.rect; if (boite.width <= 0) return false;
            return t.horizontalOverflow == HorizontalWrapMode.Wrap ? boite.height > 0 && t.preferredHeight > boite.height + 2 : t.preferredWidth > boite.width + 1.5f;
        }).Select(t => t.transform.parent.name + "/" + t.name + " : " + t.text).ToArray();

        // Les textes montrés que leur boîte coupe d'un « … », et parmi eux les libellés de commandes, qui doivent se lire entiers.
        public static string[] Coupes(Transform racine) => Textes(racine).Where(t => t.text.EndsWith("…")).Select(t => t.transform.parent.name + " : " + t.text).ToArray();
        public static string[] LibellesCoupes(Transform racine) => Textes(racine).Where(t => t.name == "Libellé" && t.text.EndsWith("…") && t.transform.parent.TryGetComponent<Button>(out _)).Select(t => t.transform.parent.name + " : " + t.text).ToArray();

        // Les boutons à icône, montrés, dont l'icône manque.
        public static string[] SansIcone(Transform racine) => racine.GetComponentsInChildren<Button>(false).Where(b => b.transform.Find("Icône") != null && (!b.transform.Find("Icône").TryGetComponent<RawImage>(out var i) || i.texture == null)).Select(b => b.name).ToArray();

        // Ce que les textes et les infobulles montrés trahissent du monde : un identifiant, un numéro de tick.
        public static string[] Fuites(Transform racine, params string[] identifiants) => Textes(racine).Select(t => t.text).Concat(racine.GetComponentsInChildren<Infobulle>(false).Select(i => i.Phrase).Where(p => !string.IsNullOrEmpty(p)))
            .Select(t => (t, faute: TexteDuMonde.Interdit(t, identifiants))).Where(x => x.faute != null).Select(x => x.faute + " dans « " + x.t + " »").ToArray();

        // Le rectangle d'un cadre dans le monde, et ceux qui se recouvrent d'une même liste, à un demi-point de toile près.
        public static Rect Place(RectTransform t) { var c = new Vector3[4]; t.GetWorldCorners(c); return Rect.MinMaxRect(c.Min(v => v.x), c.Min(v => v.y), c.Max(v => v.x), c.Max(v => v.y)); }
        public static string[] Recouvrements(params RectTransform[] cadres)
        {
            var fautes = new List<string>(); Vector2 marge = Vector2.one * (.5f * cadres[0].lossyScale.x); for (int i = 0; i < cadres.Length; i++) for (int j = i + 1; j < cadres.Length; j++) { Rect a = Place(cadres[i]), b = Place(cadres[j]); a.min += marge; a.max -= marge; if (a.Overlaps(b)) fautes.Add(cadres[i].name + " sur " + cadres[j].name); } return fautes.ToArray();
        }

        // Tout ce qui ne va pas sous cette racine, une phrase par défaut. Une racine sans aucun texte est elle-même un défaut : elle ne prouverait rien.
        public static string[] Tous(Transform racine, params string[] identifiants)
        {
            Canvas.ForceUpdateCanvases(); if (!Textes(racine).Any()) return new[] { "aucun texte à l'écran" };
            return EcranDuPays.CommandesMuettes(racine).Select(n => "commande muette : " + n).Concat(SansIcone(racine).Select(n => "commande sans icône : " + n)).Concat(Debordent(racine).Select(d => "texte hors de sa boîte : " + d)).Concat(LibellesCoupes(racine).Select(d => "libellé coupé : " + d)).Concat(Fuites(racine, identifiants).Select(d => "identifiant : " + d)).ToArray();
        }
    }
}
