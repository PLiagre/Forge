using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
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

        // Un texte tel qu'il se dessine, mesuré à neuf : la mesure qu'il garde peut dater d'une autre échelle de sa toile, et se tromper avec sa boîte.
        static readonly TextGenerator mesure = new TextGenerator();
        static float Large(Text t) { mesure.Invalidate(); return mesure.GetPreferredWidth(t.text, t.GetGenerationSettings(Vector2.zero)) / t.pixelsPerUnit; }
        static float Haut(Text t) { mesure.Invalidate(); return mesure.GetPreferredHeight(t.text, t.GetGenerationSettings(new Vector2(t.GetPixelAdjustedRect().width, 0))) / t.pixelsPerUnit; }

        // Les textes montrés qui dépassent leur boîte : d'une ligne, plus larges qu'elle ; à la ligne, plus hauts. Une boîte sans largeur n'en a pas encore reçu.
        public static string[] Debordent(Transform racine) => Textes(racine).Where(t =>
        {
            var boite = t.rectTransform.rect; if (boite.width <= 0) return false;
            return t.horizontalOverflow == HorizontalWrapMode.Wrap ? boite.height > 0 && Haut(t) > boite.height + 2 : Large(t) > boite.width + 1.5f;
        }).Select(t => t.transform.parent.name + "/" + t.name + " : " + t.text).ToArray();

        // Les textes montrés que leur boîte coupe d'un « … », et parmi eux les libellés de commandes, qui doivent se lire entiers.
        public static string[] Coupes(Transform racine) => Textes(racine).Where(t => t.text.EndsWith("…")).Select(t => t.transform.parent.name + " : " + t.text).ToArray();
        public static string[] LibellesCoupes(Transform racine) => Textes(racine).Where(t => t.name == "Libellé" && t.text.EndsWith("…") && t.transform.parent.TryGetComponent<Button>(out _)).Select(t => t.transform.parent.name + " : " + t.text).ToArray();

        // Les boutons à icône, montrés, dont l'icône manque.
        public static string[] SansIcone(Transform racine) => racine.GetComponentsInChildren<Button>(false).Where(b => b.transform.Find("Icône") != null && (!b.transform.Find("Icône").TryGetComponent<RawImage>(out var i) || i.texture == null)).Select(b => b.name).ToArray();

        // Ce qui sort, à droite, de la rangée ou de la commande qui le porte : trop pleine, une rangée pousse ses dernières cases hors du panneau. Ce qui ne se dessine pas n'en sort pas, ni un cerne, qui l'entoure de tous côtés.
        static bool SeDessine(Transform t) => t.gameObject.activeSelf && (!t.TryGetComponent<Graphic>(out var g) || g.enabled && !(g is Text x && x.text.Length == 0));
        public static string[] SortentDeLeurRangee(Transform racine) => racine.GetComponentsInChildren<Button>(false).SelectMany(b => { Rect rangee = ((RectTransform)b.transform).rect; return b.transform.Cast<Transform>().Where(t => { if (!SeDessine(t) || !(t is RectTransform r)) return false; Rect place = Dans(b.transform, r); return place.xMax > rangee.xMax + 1 && place.xMin >= rangee.xMin; }).Select(t => b.name + "/" + t.name); }).ToArray();

        // Tout ce qui se lit sous cette racine : ses textes, et ce que disent ses infobulles.
        static IEnumerable<string> Lus(Transform racine) => Textes(racine).Select(t => t.text).Concat(racine.GetComponentsInChildren<Infobulle>(false).Select(i => i.Phrase).Where(p => !string.IsNullOrEmpty(p)));
        // Un nombre négatif porte le signe « − », pas un trait d'union.
        static readonly Regex TraitDUnion = new Regex(@"(?<![\p{L}\p{Nd}])-[0-9]");
        public static string[] SansSigneMoins(Transform racine) => Lus(racine).Where(t => TraitDUnion.IsMatch(t)).ToArray();

        // Ce que les textes et les infobulles montrés trahissent du monde : un identifiant, un numéro de tick.
        public static string[] Fuites(Transform racine, params string[] identifiants) => Lus(racine)
            .Select(t => (t, faute: TexteDuMonde.Interdit(t, identifiants))).Where(x => x.faute != null).Select(x => x.faute + " dans « " + x.t + " »").ToArray();

        // Le rectangle d'un cadre dans le monde.
        public static Rect Place(RectTransform t) => Dans(null, t);
        static Rect Dans(Transform repere, RectTransform t) { var c = new Vector3[4]; t.GetWorldCorners(c); if (repere != null) for (int i = 0; i < 4; i++) c[i] = repere.InverseTransformPoint(c[i]); return Rect.MinMaxRect(c.Min(v => v.x), c.Min(v => v.y), c.Max(v => v.x), c.Max(v => v.y)); }

        // Les cadres d'une même liste qui se recouvrent, et ceux qui sortent de leur toile, à un demi-point près. Ils se jugent dans le repère de cette toile : posée devant une caméra qui penche, elle n'est pas à plat dans le monde.
        public static string[] Recouvrements(params RectTransform[] cadres)
        {
            var repere = ToileDe(cadres[0]); var fautes = new List<string>(); Vector2 marge = Vector2.one * (repere == null ? .5f * cadres[0].lossyScale.x : .5f); for (int i = 0; i < cadres.Length; i++) for (int j = i + 1; j < cadres.Length; j++) { Rect a = Dans(repere, cadres[i]), b = Dans(repere, cadres[j]); a.min += marge; a.max -= marge; if (a.Overlaps(b)) fautes.Add(cadres[i].name + " sur " + cadres[j].name); } return fautes.ToArray();
        }
        public static string[] HorsDeLEcran(params RectTransform[] cadres)
        {
            var toile = ToileDe(cadres[0]); Rect ecran = toile.rect; ecran.min -= Vector2.one * .5f; ecran.max += Vector2.one * .5f; return cadres.Where(c => { Rect r = Dans(toile, c); return r.xMin < ecran.xMin || r.xMax > ecran.xMax || r.yMin < ecran.yMin || r.yMax > ecran.yMax; }).Select(c => c.name).ToArray();
        }
        static RectTransform ToileDe(RectTransform cadre) { var toile = cadre.GetComponentInParent<Canvas>(true); return toile == null ? null : (RectTransform)toile.rootCanvas.transform; }

        // Tout ce qui ne va pas sous cette racine, une phrase par défaut. Une racine sans aucun texte est elle-même un défaut : elle ne prouverait rien.
        public static string[] Tous(Transform racine, params string[] identifiants)
        {
            Canvas.ForceUpdateCanvases(); if (!Textes(racine).Any()) return new[] { "aucun texte à l'écran" };
            return EcranDuPays.CommandesMuettes(racine).Select(n => "commande muette : " + n).Concat(SansIcone(racine).Select(n => "commande sans icône : " + n)).Concat(Debordent(racine).Select(d => "texte hors de sa boîte : " + d)).Concat(LibellesCoupes(racine).Select(d => "libellé coupé : " + d)).Concat(SortentDeLeurRangee(racine).Select(d => "hors de sa rangée : " + d)).Concat(Fuites(racine, identifiants).Select(d => "identifiant : " + d)).Concat(SansSigneMoins(racine).Select(d => "un trait d'union pour un signe moins : " + d)).ToArray();
        }
    }
}
