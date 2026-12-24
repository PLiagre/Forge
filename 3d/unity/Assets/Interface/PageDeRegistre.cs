using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Ce qu'une page de registre écrit d'une ligne. `Mesures` : une par colonne, alignées à droite. `Faute` : ce qui ne va pas, en toutes
    // lettres. `Phrase` : ce que fait un clic, dite au survol ; sans elle, la ligne ne mène nulle part. Une rubrique n'a que son libellé ;
    // un en-tête nomme les colonnes.
    public sealed class LigneDeRegistre
    {
        public string Cle, Libelle, Note, Faute, Phrase; public string[] Mesures = new string[0]; public bool Rubrique, EnTete;
    }

    // Une page de registre posée sur le papier d'un feuillet : des rubriques et des lignes de compte, qui défilent quand la place leur
    // manque. Un filet de cuivre entoure la ligne survolée, un trait marque celle qu'on a suivie. La page se récrit sans perdre sa place.
    public sealed class PageDeRegistre : MonoBehaviour
    {
        const float RETRAIT = 12, GLISSIERE = 8, ECART = 6; const int NOTE = 16;

        public string Suivie { get; private set; } // la clé de la ligne marquée ; nulle, aucune
        public IReadOnlyList<LigneDeRegistre> Lignes => ecrites;
        IReadOnlyList<LigneDeRegistre> ecrites = new LigneDeRegistre[0]; readonly List<Rang> rangs = new List<Rang>(); RectTransform fenetre, contenu, rail; float[] colonnes; Action<string> suivre;

        // `colonnes` : la largeur de chaque mesure, de gauche à droite ; le libellé prend ce qui reste.
        public static PageDeRegistre Poser(Transform parent, string nom, float x, float y, float largeur, float hauteur, float[] colonnes, Action<string> suivre)
        {
            if (colonnes.Sum() >= largeur - GLISSIERE - ECART - 2 * RETRAIT) throw new ArgumentException("les colonnes ne laissent aucune place au libellé", nameof(colonnes));
            var fenetre = SocleInterface.Cadre(parent, nom, x, y, largeur, hauteur); fenetre.gameObject.AddComponent<Image>().color = Color.clear; fenetre.gameObject.AddComponent<RectMask2D>();
            var page = fenetre.gameObject.AddComponent<PageDeRegistre>(); page.fenetre = fenetre; page.colonnes = colonnes; page.suivre = suivre; page.contenu = SocleInterface.Cadre(fenetre, "Contenu", 0, 0, largeur - GLISSIERE - ECART, 0);
            page.rail = SocleInterface.Cadre(fenetre, "Glissière", largeur - GLISSIERE, 0, GLISSIERE, hauteur); var fond = page.rail.gameObject.AddComponent<Image>(); fond.color = Transparent("metal", .22f);
            var prise = SocleInterface.Cadre(page.rail, "Prise", 0, 0, GLISSIERE, hauteur); prise.anchorMin = Vector2.zero; prise.anchorMax = Vector2.one; prise.offsetMin = prise.offsetMax = Vector2.zero; var tenue = prise.gameObject.AddComponent<Image>(); tenue.color = SocleInterface.Couleur("secondaire");
            var barre = page.rail.gameObject.AddComponent<Scrollbar>(); barre.direction = Scrollbar.Direction.BottomToTop; barre.handleRect = prise; barre.targetGraphic = tenue; barre.navigation = SansClavier;
            var defilement = fenetre.gameObject.AddComponent<ScrollRect>(); defilement.viewport = fenetre; defilement.content = page.contenu; defilement.horizontal = false; defilement.movementType = ScrollRect.MovementType.Clamped; defilement.inertia = false; defilement.scrollSensitivity = 40;
            defilement.verticalScrollbar = barre; defilement.verticalScrollbarVisibility = ScrollRect.ScrollbarVisibility.AutoHide; return page;
        }

        public float Hauteur { get => fenetre.rect.height; set { fenetre.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, value); rail.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, value); } }

        public void Ecrire(IReadOnlyList<LigneDeRegistre> lignes)
        {
            foreach (var l in lignes) if (string.IsNullOrWhiteSpace(l.Libelle) && !l.EnTete || l.Mesures.Length > colonnes.Length || l.Phrase != null && l.Cle == null) throw new ArgumentException("ligne de registre sans libellé, trop pleine, ou qui mène quelque part sans clé : " + l.Cle);
            ecrites = lignes; float y = 0; while (rangs.Count < lignes.Count) rangs.Add(new Rang(this));
            for (int i = 0; i < rangs.Count; i++) { bool la = i < lignes.Count; if (rangs[i].Cadre.gameObject.activeSelf != la) rangs[i].Cadre.gameObject.SetActive(la); if (la) y += rangs[i].Ecrire(lignes[i], y, i == 0); }
            contenu.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, y); if (Suivie != null && !lignes.Any(l => l.Cle == Suivie)) Suivie = null; Marquer();
        }

        // Suit une ligne, comme le ferait un clic ; sans effet si elle n'est pas écrite ou ne mène nulle part.
        public void Suivre(string cle) { if (!ecrites.Any(l => l.Cle == cle && l.Phrase != null)) return; Suivie = cle; Marquer(); suivre(cle); }
        public void Oublier() { Suivie = null; Marquer(); }
        void Marquer() { foreach (var r in rangs) r.Marquer(Suivie != null && r.Cle == Suivie); }

        // Où la ligne s'affiche, dans le repère du monde de la toile : le milieu de son cadre ; nul si elle n'est pas écrite ou se cache hors de
        // la fenêtre.
        public Vector3? Milieu(string cle)
        {
            var r = rangs.Find(q => q.Cadre.gameObject.activeSelf && q.Cle == cle); if (r == null) return null; var coins = new Vector3[4]; r.Cadre.GetWorldCorners(coins); var m = (coins[0] + coins[2]) / 2; var p = fenetre.InverseTransformPoint(m); return fenetre.rect.Contains(p) ? m : (Vector3?)null;
        }

        static Color Transparent(string jeton, float part) { var c = SocleInterface.Couleur(jeton); c.a = part; return c; }
        static Navigation SansClavier => new Navigation { mode = Navigation.Mode.None }; // les flèches mènent la vue, pas la page

        // Une ligne et ses pièces, gardées d'une écriture à l'autre.
        sealed class Rang
        {
            public readonly RectTransform Cadre; public string Cle { get; private set; }
            readonly PageDeRegistre page; readonly Image fond, marque, filet; readonly Button bouton; readonly Infobulle bulle; readonly Text libelle, note, faute; readonly Text[] mesures; readonly float largeur, place;

            public Rang(PageDeRegistre page)
            {
                this.page = page; largeur = page.contenu.rect.width; place = largeur - 2 * RETRAIT - page.colonnes.Sum(); Cadre = SocleInterface.Cadre(page.contenu, "Ligne", 0, 0, largeur, 0);
                fond = Cadre.gameObject.AddComponent<Image>(); MatieresCabinet.Habiller(fond, infobulle: true); bouton = Cadre.gameObject.AddComponent<Button>(); bouton.targetGraphic = fond; bouton.navigation = SansClavier; bouton.onClick.AddListener(() => page.Suivre(Cle));
                var couleurs = bouton.colors; couleurs.normalColor = couleurs.selectedColor = couleurs.disabledColor = new Color(1, 1, 1, 0); couleurs.highlightedColor = Color.white; couleurs.pressedColor = new Color(.9f, .9f, .9f); couleurs.fadeDuration = 0; bouton.colors = couleurs;
                bulle = Cadre.gameObject.AddComponent<Infobulle>(); marque = SocleInterface.Aplat(SocleInterface.Cadre(Cadre, "Marque", 0, 0, 4, 0), SocleInterface.Couleur("accent")); filet = SocleInterface.Aplat(SocleInterface.Cadre(Cadre, "Filet", 0, 0, largeur, 1), Transparent("metal", .3f));
                Text Ecrit(string nom, float x, float large, int taille, string jeton) { var t = SocleInterface.Texte(Cadre, "", x, 0, large, taille); t.name = nom; t.color = SocleInterface.Couleur(jeton); t.supportRichText = false; return t; }
                libelle = Ecrit("Libellé", RETRAIT, place, SocleInterface.Corps, "encre"); mesures = new Text[page.colonnes.Length]; float x0 = RETRAIT + place;
                for (int k = 0; k < mesures.Length; k++) { mesures[k] = Ecrit("Mesure", x0, page.colonnes[k], SocleInterface.Corps, "encre"); mesures[k].alignment = TextAnchor.UpperRight; mesures[k].horizontalOverflow = HorizontalWrapMode.Overflow; x0 += page.colonnes[k]; }
                note = Ecrit("Note", RETRAIT, largeur - 2 * RETRAIT, NOTE, "secondaire"); faute = Ecrit("Faute", RETRAIT, largeur - 2 * RETRAIT, NOTE, "sang");
            }

            // Écrit la ligne à cette hauteur, et rend la sienne.
            public float Ecrire(LigneDeRegistre l, float y, bool premiere)
            {
                Cle = l.Cle; Cadre.anchoredPosition = new Vector2(0, -y); bool mene = l.Phrase != null; bouton.interactable = fond.raycastTarget = mene; bulle.phrase = l.Phrase; bulle.enabled = mene;
                float bas = l.Rubrique && !premiere ? 16 : ECART, dessous = l.EnTete || l.Rubrique ? 2 : ECART; int taille = l.EnTete ? NOTE : SocleInterface.Corps; string jeton = l.Rubrique ? "sang" : l.EnTete ? "secondaire" : "encre";
                libelle.font = SocleInterface.Police(l.Rubrique); libelle.rectTransform.anchoredPosition = new Vector2(l.Rubrique ? 0 : RETRAIT, 0); libelle.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Horizontal, l.Rubrique ? largeur : place); float haut = Placer(libelle, l.Libelle, bas, taille, jeton);
                for (int k = 0; k < mesures.Length; k++) haut = Mathf.Max(haut, Placer(mesures[k], k < l.Mesures.Length ? l.Mesures[k] : null, bas, taille, jeton));
                bas += haut; bas += Placer(note, l.Note, bas, NOTE, "secondaire"); bas += Placer(faute, l.Faute, bas, NOTE, "sang"); bas += dessous;
                filet.rectTransform.anchoredPosition = new Vector2(0, 1 - bas); filet.color = l.Rubrique ? SocleInterface.Couleur("metal") : Transparent("metal", .3f); marque.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, bas); Cadre.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, bas); return bas;
            }
            // Écrit un texte à cette hauteur de la ligne, et rend la place qu'il prend ; rien s'il est vide.
            static float Placer(Text t, string dit, float bas, int taille, string jeton)
            {
                bool la = !string.IsNullOrEmpty(dit); if (t.gameObject.activeSelf != la) t.gameObject.SetActive(la); if (!la) return 0; t.fontSize = taille; t.color = SocleInterface.Couleur(jeton); t.text = dit; SocleInterface.Ajuster(t); t.rectTransform.anchoredPosition = new Vector2(t.rectTransform.anchoredPosition.x, -bas); return t.rectTransform.rect.height;
            }
            public void Marquer(bool suivie) { if (marque.gameObject.activeSelf != suivie) marque.gameObject.SetActive(suivie); }
        }
    }
}
