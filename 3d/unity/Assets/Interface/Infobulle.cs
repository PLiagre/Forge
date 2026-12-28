using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Ce qu'une pièce dit quand la souris la survole : une phrase, ou une `Bulle` (un titre, une phrase, des lignes, ce qui empêche le geste, sa touche).
    // Le feuillet vit sous la toile racine, un seul par toile ; il se récrit tant qu'il est montré, pour que ses valeurs suivent le monde.
    public sealed class Infobulle : MonoBehaviour, IPointerEnterHandler, IPointerMoveHandler, IPointerExitHandler
    {
        public const float ECART_PX = 18f, LARGEUR_MAX = 360f, MARGE = 11f;
        const string NOM = "Infobulle";
        internal string phrase;
        public Bulle contenu;
        // Un contenu composé au moment où il se montre ; il prend le pas sur `contenu`. Nul : rien à dire.
        public Func<Bulle> lire;
        public RectTransform eviter; // une zone que le feuillet ne recouvre pas, quand elle est affichée
        public Bulle Contenu => lire != null ? lire() : contenu ?? (string.IsNullOrWhiteSpace(phrase) ? null : new Bulle(null, phrase));
        // Tout ce que l'infobulle écrit, en texte.
        public string Phrase => Contenu?.EnTexte;
        Canvas Toile { get { var toile = GetComponentInParent<Canvas>(); return toile != null ? toile.rootCanvas : null; } }

        public void OnPointerEnter(PointerEventData evenement) => Suivre(evenement.position);
        public void OnPointerMove(PointerEventData evenement) => Suivre(evenement.position);
        void Suivre(Vector2 point) { var dit = Contenu; var toile = Toile; if (dit == null) { if (toile != null) Cacher(toile, this); return; } var feuillet = Montrer(toile, dit, point, ZoneAEviter()); feuillet.GetComponent<FeuilletDInfobulle>().Tenir(this, point); }
        // La zone à éviter en pixels d'écran, origine en bas à gauche ; nulle sans zone ou zone masquée.
        internal Rect? ZoneAEviter()
        {
            if (eviter == null || !eviter.gameObject.activeInHierarchy) return null;
            var toile = Toile; Camera camera = toile != null && toile.renderMode != RenderMode.ScreenSpaceOverlay ? toile.worldCamera : null; var coins = new Vector3[4]; eviter.GetWorldCorners(coins);
            Vector2 a = RectTransformUtility.WorldToScreenPoint(camera, coins[0]), b = RectTransformUtility.WorldToScreenPoint(camera, coins[2]);
            return Rect.MinMaxRect(Mathf.Min(a.x, b.x), Mathf.Min(a.y, b.y), Mathf.Max(a.x, b.x), Mathf.Max(a.y, b.y));
        }
        public void OnPointerExit(PointerEventData evenement) => Cacher(Toile);
        void OnDisable() { var toile = Toile; if (toile != null && toile.gameObject.activeInHierarchy) Cacher(toile, this); }

        // En pixels d'écran, origine en bas à gauche : à droite du point s'il y tient, sinon à gauche ; dessous, sinon dessus. Un feuillet qui ne tient
        // d'aucun côté se cale au bord de l'écran : il reste entier tant que l'écran le contient.
        // Si le feuillet ainsi placé recouvre la zone à éviter, il passe au-dessus d'elle à `ECART_PX` s'il y tient, sinon au-dessous, sinon à sa droite, sinon à sa gauche ;
        // si aucun côté de la zone ne tient dans l'écran, il reste où il était.
        public static Rect Placer(Vector2 point, Vector2 taille, Vector2 ecran, Rect? eviter = null)
        {
            Rect pose = PlacerSansZone(point, taille, ecran); if (eviter == null || !pose.Overlaps(eviter.Value)) return pose;
            Rect zone = eviter.Value;
            if (zone.yMax + ECART_PX + taille.y <= ecran.y) return new Rect(pose.x, zone.yMax + ECART_PX, taille.x, taille.y);
            if (zone.yMin - ECART_PX - taille.y >= 0) return new Rect(pose.x, zone.yMin - ECART_PX - taille.y, taille.x, taille.y);
            if (zone.xMax + ECART_PX + taille.x <= ecran.x) return new Rect(zone.xMax + ECART_PX, pose.y, taille.x, taille.y);
            if (zone.xMin - ECART_PX - taille.x >= 0) return new Rect(zone.xMin - ECART_PX - taille.x, pose.y, taille.x, taille.y);
            return pose;
        }

        static Rect PlacerSansZone(Vector2 point, Vector2 taille, Vector2 ecran)
        {
            float x = point.x + ECART_PX + taille.x <= ecran.x ? point.x + ECART_PX : point.x - ECART_PX - taille.x >= 0 ? point.x - ECART_PX - taille.x : Mathf.Max(0, ecran.x - taille.x);
            float y = point.y - ECART_PX - taille.y >= 0 ? point.y - ECART_PX - taille.y : point.y + ECART_PX + taille.y <= ecran.y ? point.y + ECART_PX : Mathf.Max(0, ecran.y - taille.y);
            return new Rect(x, y, taille.x, taille.y);
        }

        public static RectTransform Montrer(Canvas toile, string texte, Vector2 point, Rect? eviter = null)
        {
            if (string.IsNullOrWhiteSpace(texte)) throw new ArgumentException("infobulle sans texte refusée");
            return Montrer(toile, new Bulle(null, texte), point, eviter);
        }

        // `eviter` : la zone à ne pas recouvrir, en pixels d'écran.
        public static RectTransform Montrer(Canvas toile, Bulle dit, Vector2 point, Rect? eviter = null)
        {
            if (dit == null || string.IsNullOrWhiteSpace(dit.EnTexte)) throw new ArgumentException("infobulle sans texte refusée");
            var feuillet = toile.transform.Find(NOM) as RectTransform;
            if (feuillet == null)
            {
                feuillet = new GameObject(NOM, typeof(RectTransform)).GetComponent<RectTransform>(); feuillet.SetParent(toile.transform, false);
                feuillet.anchorMin = feuillet.anchorMax = feuillet.pivot = Vector2.zero; feuillet.gameObject.AddComponent<FeuilletDInfobulle>().Batir();
            }
            var page = feuillet.GetComponent<FeuilletDInfobulle>(); page.Tenir(null, point); Vector2 taille = page.Ecrire(dit); feuillet.SetAsLastSibling(); feuillet.gameObject.SetActive(true);
            float echelle = toile.scaleFactor; Rect ecran = toile.pixelRect;
            Rect zone = eviter ?? default; feuillet.anchoredPosition = Placer(point - ecran.position, taille * echelle, ecran.size, eviter == null ? (Rect?)null : new Rect(zone.position - ecran.position, zone.size)).position / echelle;
            return feuillet;
        }

        public static void Cacher(Canvas toile) { var feuillet = toile.transform.Find(NOM); if (feuillet != null) feuillet.gameObject.SetActive(false); }
        // Cache le feuillet s'il écrit ce contenu-là, montré sans pièce : la carte ferme le sien sans fermer celui d'un bouton.
        public static void Cacher(Canvas toile, Bulle dit) { var feuillet = toile.transform.Find(NOM); if (feuillet == null) return; var page = feuillet.GetComponent<FeuilletDInfobulle>(); if (page.Tenue == null && ReferenceEquals(page.Ecrite, dit)) feuillet.gameObject.SetActive(false); }
        // Cache le feuillet s'il dit cette pièce, et seulement alors : une pièce qui se cache ne ferme pas l'infobulle d'une autre.
        static void Cacher(Canvas toile, Infobulle source) { var feuillet = toile.transform.Find(NOM); if (feuillet != null && feuillet.GetComponent<FeuilletDInfobulle>().Tenue == source) feuillet.gameObject.SetActive(false); }
    }

    // Le feuillet lui-même. Ses textes et ses lignes se reprennent d'une infobulle à l'autre ; aucun ne reçoit le survol, sinon il le volerait à la pièce.
    sealed class FeuilletDInfobulle : MonoBehaviour
    {
        const float RELIRE_S = .25f, LIGNE = 18, ENTRE = 18;
        Text phrase, titre, refus, touche; Image filet; Vector2 point; float prochaine;
        readonly List<(Text libelle, Text valeur)> lignes = new List<(Text, Text)>();
        internal Infobulle Tenue { get; private set; } internal Bulle Ecrite { get; private set; } int lignesEcrites; string refusEcrit;
        internal void Tenir(Infobulle source, Vector2 ou) { Tenue = source; point = ou; prochaine = Time.realtimeSinceStartup + RELIRE_S; }

        internal void Batir()
        {
            var cadre = (RectTransform)transform; Pieces.Habiller(cadre, Plaque.Infobulle);
            phrase = Ecrit("Phrase", 13, Ton.Sourd, false); titre = Ecrit("Titre", 15, Ton.Titre, true); refus = Ecrit("Refus", 13, Ton.Mauvais, false); touche = Ecrit("Touche", 12, Ton.Section, false); touche.alignment = TextAnchor.UpperRight; filet = Pieces.Filet(cadre, 0, 0, 0);
        }
        Text Ecrit(string nom, int taille, Ton ton, bool serif) { var t = Pieces.Ecrire(transform, nom, "", 0, 0, 0, 0, taille, ton, TextAnchor.UpperLeft, serif); t.horizontalOverflow = HorizontalWrapMode.Wrap; return t; }

        // Compose le feuillet et rend sa taille. La plus longue ligne en donne la largeur, jusqu'à la largeur permise ; au-delà, la phrase revient à la ligne.
        // Le même contenu montré de nouveau, à chaque pas de la souris, ne se recompose pas.
        internal Vector2 Ecrire(Bulle dit)
        {
            if (ReferenceEquals(dit, Ecrite) && dit.Lignes.Count == lignesEcrites && dit.Refus == refusEcrit) return ((RectTransform)transform).sizeDelta; Ecrite = dit; lignesEcrites = dit.Lignes.Count; refusEcrit = dit.Refus;
            const float MARGE = Infobulle.MARGE, PLEINE = Infobulle.LARGEUR_MAX - 2 * MARGE; phrase.text = dit.Texte ?? ""; titre.text = dit.Titre ?? ""; refus.text = dit.Refus ?? ""; touche.text = dit.Touche == null ? "" : "[" + dit.Touche + "]";
            float large = 0; foreach (var t in new[] { phrase, refus }) if (t.text.Length > 0) large = Mathf.Max(large, t.preferredWidth); if (titre.text.Length > 0) large = Mathf.Max(large, titre.preferredWidth + (dit.Touche == null ? 0 : touche.preferredWidth + 14));
            while (lignes.Count < dit.Lignes.Count) lignes.Add((Ecrit("Libellé", 13, Ton.Normal, false), Ecrit("Valeur", 13, Ton.Normal, false)));
            for (int i = 0; i < lignes.Count; i++)
            {
                var (libelle, valeur) = lignes[i]; bool sert = i < dit.Lignes.Count; libelle.gameObject.SetActive(sert); valeur.gameObject.SetActive(sert); if (!sert) continue; var l = dit.Lignes[i];
                libelle.text = l.libelle; libelle.color = Pieces.Couleur(l.valeur == null && l.ton == Ton.Normal ? Ton.Section : l.valeur == null ? l.ton : Ton.Normal); valeur.text = l.valeur ?? ""; valeur.color = Pieces.Couleur(l.ton); valeur.alignment = TextAnchor.UpperRight; large = Mathf.Max(large, libelle.preferredWidth + (l.valeur == null ? 0 : ENTRE + valeur.preferredWidth));
            }
            large = Mathf.Min(Mathf.Ceil(large) + 1, PLEINE); float y = MARGE - 3;
            y += Poser(titre, y, large, 2); if (titre.text.Length > 0) { touche.rectTransform.anchoredPosition = new Vector2(MARGE, -(MARGE - 1)); touche.rectTransform.sizeDelta = new Vector2(large, 16); }
            y += Poser(phrase, y, large, 3); bool suite = dit.Lignes.Count > 0; filet.gameObject.SetActive(suite && y > MARGE); if (suite && y > MARGE) { filet.rectTransform.anchoredPosition = new Vector2(MARGE, -y - 2); filet.rectTransform.sizeDelta = new Vector2(large, 1); y += 6; }
            for (int i = 0; i < dit.Lignes.Count; i++)
            {
                var (libelle, valeur) = lignes[i]; bool deux = valeur.text.Length > 0; float droite = deux ? Mathf.Min(Mathf.Ceil(valeur.preferredWidth) + 1, large) : 0, gauche = deux ? Mathf.Max(0, large - droite - ENTRE) : large; libelle.rectTransform.sizeDelta = new Vector2(gauche, 0); valeur.rectTransform.sizeDelta = new Vector2(droite, 0);
                float h = Mathf.Max(LIGNE, Mathf.Ceil(Mathf.Max(libelle.preferredHeight, valeur.preferredHeight))); libelle.rectTransform.anchoredPosition = new Vector2(MARGE, -y); libelle.rectTransform.sizeDelta = new Vector2(gauche, h); valeur.rectTransform.anchoredPosition = new Vector2(MARGE + large - droite, -y); valeur.rectTransform.sizeDelta = new Vector2(droite, h); y += h;
            }
            if (refus.text.Length > 0) y += 4; y += Poser(refus, y, large, 0); var taille = new Vector2(large + 2 * MARGE, Mathf.Ceil(y + MARGE - 2)); ((RectTransform)transform).sizeDelta = taille; return taille;
        }
        static float Poser(Text texte, float y, float large, float apres)
        {
            bool sert = texte.text.Length > 0; texte.gameObject.SetActive(sert); if (!sert) return 0; var r = texte.rectTransform; r.sizeDelta = new Vector2(large, 0); float h = Mathf.Ceil(texte.preferredHeight); r.anchoredPosition = new Vector2(Infobulle.MARGE, -y); r.sizeDelta = new Vector2(large, h); return h + apres;
        }

        void LateUpdate()
        {
            if (Tenue == null || Time.realtimeSinceStartup < prochaine) return; var source = Tenue; if (source == null || !source.isActiveAndEnabled) { gameObject.SetActive(false); return; }
            var dit = source.Contenu; if (dit == null) { gameObject.SetActive(false); return; } var ici = point; Infobulle.Montrer(GetComponentInParent<Canvas>().rootCanvas, dit, ici, source.ZoneAEviter()); Tenir(source, ici);
        }
    }
}
