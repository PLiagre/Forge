using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Ce qu'une valeur veut dire. La couleur ne le dit jamais seule : son signe, son mot ou son icône le dit aussi.
    public enum Ton { Normal, Sourd, Titre, Section, Bon, Mauvais, Attention }

    // Ce qu'une infobulle écrit : un titre, une phrase courte, des lignes (un libellé et sa valeur), ce qui empêche le geste, et sa touche.
    public sealed class Bulle
    {
        public readonly string Titre, Texte, Touche; public string Refus { get; private set; }
        public readonly List<(string libelle, string valeur, Ton ton)> Lignes = new List<(string, string, Ton)>();
        public Bulle(string titre, string texte = null, string touche = null) { Titre = titre; Texte = texte; Touche = touche; }
        // Une ligne ; sans valeur, elle est un intertitre.
        public Bulle Ligne(string libelle, string valeur = null, Ton ton = Ton.Normal) { Lignes.Add((libelle, valeur, ton)); return this; }
        public Bulle Non(string refus) { Refus = refus; return this; }
        // Le tout en texte, ligne à ligne : ce que lisent un test, une capture et une aide à la lecture.
        public string EnTexte => string.Join("\n", new[] { Titre, Texte }.Concat(Lignes.Select(l => l.valeur == null ? l.libelle : l.libelle + " : " + l.valeur)).Append(Refus).Append(Touche == null ? null : "Touche " + Touche).Where(s => !string.IsNullOrWhiteSpace(s)));
    }

    // Un geste offert au joueur : son nom, son icône, ce que dit son infobulle, et ce qui l'empêche (nul : il est possible). Le libellé ne s'écrit
    // sur le bouton que s'il est donné ; sans lui, l'icône est seule et l'infobulle porte le nom.
    public sealed class Geste
    {
        public string Nom, Icone, Libelle, Refus; public Bulle Bulle; public bool Choisi, Engage; public Action Agir;
        public Geste(string nom, string icone, Action agir, Bulle bulle) { Nom = nom; Icone = icone; Agir = agir; Bulle = bulle; }
        public Geste(string nom, string icone, Action agir, string dit, string touche = null) : this(nom, icone, agir, new Bulle(nom, dit, touche)) { }
        public Geste Avec(string libelle) { Libelle = libelle; return this; }
        public Geste Si(string refus) { Refus = refus; return this; }
        public Geste Tenu(bool choisi) { Choisi = choisi; return this; }
        // Un geste qui engage (une guerre, un chantier payé) porte le rouge du sceau.
        public Geste Grave(bool engage = true) { Engage = engage; return this; }
    }

    // Les pièces du cabinet : ce dont chaque écran est fait, à une seule taille et dans une seule matière. Un écran les pose et les remplit ; il
    // n'a ni couleur, ni police, ni sprite à lui (`SocleInterface`, `MatieresCabinet`). Les mesures sont celles de la toile, en points de 1920 × 1080.
    public static class Pieces
    {
        public const int PETIT = 12, CORPS = 14, VALEUR = 16, TITRE = 18, GRAND = 21, ANNONCE = 28;
        public const float LIGNE = 24, ICONE = 20, MARGE = 10, ENTETE = 38, BOUTON = 34;

        public static Color Couleur(Ton ton) => SocleInterface.Couleur(ton == Ton.Sourd ? "sourd" : ton == Ton.Titre ? "titre" : ton == Ton.Section ? "section" : ton == Ton.Bon ? "mousse" : ton == Ton.Mauvais ? "braise" : ton == Ton.Attention ? "ambre" : "papier");

        // Un texte d'une ligne ou plus dans sa boîte ; il ne reçoit pas le survol et n'interprète aucune balise.
        public static Text Ecrire(Transform parent, string nom, string contenu, float x, float y, float largeur, float hauteur, int taille = CORPS, Ton ton = Ton.Normal, TextAnchor place = TextAnchor.MiddleLeft, bool serif = false)
        {
            var t = SocleInterface.Cadre(parent, nom, x, y, largeur, hauteur).gameObject.AddComponent<Text>();
            t.font = SocleInterface.Police(serif); t.fontSize = taille; t.color = Couleur(ton); t.alignment = place; t.raycastTarget = false; t.supportRichText = false;
            t.horizontalOverflow = HorizontalWrapMode.Overflow; t.verticalOverflow = VerticalWrapMode.Overflow; t.text = contenu ?? "";
            return t;
        }

        // La largeur d'un texte à cette taille, prise sur un texte qui ne se montre pas ; sa police et sa taille d'avant n'y comptent pas.
        public static float Mesurer(Text regle, string contenu, int taille = CORPS) { regle.font = SocleInterface.Police(false); regle.fontSize = taille; regle.text = contenu; return Mathf.Ceil(regle.preferredWidth); }
        // Sa hauteur quand il se plie dans cette largeur, prise sur le même texte.
        public static float Hauteur(Text regle, string contenu, float large, int taille = CORPS)
        {
            regle.font = SocleInterface.Police(false); regle.fontSize = taille; regle.text = contenu; var plis = regle.horizontalOverflow; Vector2 avant = regle.rectTransform.sizeDelta;
            regle.horizontalOverflow = HorizontalWrapMode.Wrap; regle.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Horizontal, large); float haut = Mathf.Ceil(regle.preferredHeight); regle.horizontalOverflow = plis; regle.rectTransform.sizeDelta = avant; return haut;
        }
        // Oublie la largeur gardée de chaque texte sous cette racine, avant de les récrire à une autre échelle. Unity tient deux échelles pour égales quand un cheveu les sépare ; mais un
        // cheveu sous 1 suffit à dessiner un corps plus petit, et la largeur gardée n'est alors plus celle du dessin.
        public static void Remesurer(Component racine) { foreach (var t in racine.GetComponentsInChildren<Text>(true)) t.cachedTextGeneratorForLayout.Invalidate(); }
        // Le texte, coupé d'un « … » quand sa boîte ne le contient pas : jamais une ligne sur sa voisine.
        public static void Couper(Text texte, string contenu, float largeur)
        {
            texte.text = contenu; if (largeur <= 0 || texte.preferredWidth <= largeur) return;
            int bas = 0, haut = contenu.Length;
            while (bas < haut) { int milieu = (bas + haut + 1) / 2; texte.text = contenu.Substring(0, milieu).TrimEnd() + "…"; if (texte.preferredWidth <= largeur) bas = milieu; else haut = milieu - 1; }
            texte.text = contenu.Substring(0, bas).TrimEnd() + "…";
        }

        // Le cadre tient à un coin de son parent : (0, 1) en haut à gauche, (1, 0) en bas à droite. `x` et `y` vont vers l'intérieur de l'écran.
        public static RectTransform Ancrer(RectTransform cadre, Vector2 coin, float x, float y)
        {
            cadre.anchorMin = cadre.anchorMax = cadre.pivot = coin;
            cadre.anchoredPosition = new Vector2(coin.x > .75f ? -x : x, coin.y > .75f ? -y : y); return cadre;
        }
        public static readonly Vector2 HAUT_GAUCHE = new Vector2(0, 1), HAUT_MILIEU = new Vector2(.5f, 1), HAUT_DROITE = Vector2.one, BAS_GAUCHE = Vector2.zero, BAS_MILIEU = new Vector2(.5f, 0), BAS_DROITE = new Vector2(1, 0), CENTRE = new Vector2(.5f, .5f);

        // Un cadre sans matière qui couvre son parent, à ces retraits près.
        public static RectTransform Couvrir(Transform parent, string nom, float gauche = 0, float haut = 0, float droite = 0, float bas = 0)
        {
            var cadre = SocleInterface.Cadre(parent, nom, 0, 0, 0, 0); cadre.anchorMin = Vector2.zero; cadre.anchorMax = Vector2.one; cadre.pivot = new Vector2(.5f, .5f);
            cadre.offsetMin = new Vector2(gauche, bas); cadre.offsetMax = new Vector2(-droite, -haut); return cadre;
        }

        // Une matière posée sur un cadre. `surface` : elle arrête le clic et le survol, pour que la carte ne les reçoive pas au travers.
        public static Image Habiller(RectTransform cadre, Plaque plaque, bool surface = false)
        {
            var image = cadre.GetComponent<Image>(); if (image == null) image = cadre.gameObject.AddComponent<Image>();
            image.sprite = MatieresCabinet.De(plaque); image.type = Image.Type.Sliced; image.color = Color.white; image.raycastTarget = surface; return image;
        }

        // Un panneau : son ombre, sa matière, puis ce qu'on y pose. Il tient au coin donné.
        public static RectTransform Panneau(Transform parent, string nom, Vector2 coin, float x, float y, float largeur, float hauteur, Plaque plaque = Plaque.Panneau)
        {
            var cadre = Ancrer(SocleInterface.Cadre(parent, nom, 0, 0, largeur, hauteur), coin, x, y);
            const float debord = MatieresCabinet.DEBORD_DE_L_OMBRE; Habiller(Couvrir(cadre, "Ombre", -debord, -debord + 5, -debord, -debord - 5), Plaque.Ombre);
            Habiller(Couvrir(cadre, "Fond"), plaque, true); return cadre;
        }

        // L'en-tête d'un panneau : son icône, son titre, et la croix qui le ferme quand il se ferme.
        public static (RawImage icone, Text titre, BoutonIcone fermer) Entete(RectTransform panneau, string icone, string titre, Action fermer, string dit, float hauteur = ENTETE)
        {
            var tete = SocleInterface.Cadre(panneau, "En-tête", 1, 1, 0, hauteur); tete.anchorMax = Vector2.one; tete.sizeDelta = new Vector2(-2, hauteur); Habiller(tete, Plaque.Entete);
            float cote = hauteur - 12; var signe = SocleInterface.Icone(tete, icone, 8, 6, cote);
            var ecrit = Ecrire(tete, "Titre", titre, 16 + cote, 0, 0, hauteur, hauteur < ENTETE ? VALEUR : TITRE, Ton.Titre, serif: true); ecrit.rectTransform.anchorMax = Vector2.one; ecrit.rectTransform.sizeDelta = new Vector2(-(16 + cote) - (fermer == null ? 8 : 42), hauteur);
            BoutonIcone croix = null; if (fermer != null) { croix = new BoutonIcone(tete, 26, 26, 14); Ancrer(croix.Cadre, HAUT_DROITE, 6, (hauteur - 26) / 2); croix.Regler(new Geste("Fermer", "Cabinet/croix", fermer, dit)); }
            return (signe, ecrit, croix);
        }

        // Un trait fin, de la gauche vers la droite, qui s'efface à son bout.
        public static Image Filet(Transform parent, float x, float y, float largeur)
        {
            var image = SocleInterface.Cadre(parent, "Filet", x, y, largeur, 1).gameObject.AddComponent<Image>(); image.sprite = MatieresCabinet.De(Plaque.Filet); image.raycastTarget = false; return image;
        }

        internal static void Detruire(UnityEngine.Object o) { if (Application.isPlaying) UnityEngine.Object.Destroy(o); else UnityEngine.Object.DestroyImmediate(o); }
    }

    // Le contour d'une commande choisie au clavier. Un clic ne le montre pas : la souris dit déjà où elle est.
    sealed class FoyerDuClavier : MonoBehaviour, ISelectHandler, IDeselectHandler
    {
        internal GameObject contour;
        public void OnSelect(BaseEventData _) => contour.SetActive(true);
        public void OnDeselect(BaseEventData _) => contour.SetActive(false);
        void OnDisable() { if (contour != null) contour.SetActive(false); }
    }

    // Un bouton du cabinet : une icône, un libellé s'il en a un, une infobulle toujours. Son état se lit à sa matière : ordinaire, survolé, pressé,
    // choisi, éteint, ou d'engagement. `Regler` lui donne son geste ; il peut le recevoir de nouveau à chaque lecture du monde sans perdre un clic en cours.
    public sealed class BoutonIcone
    {
        internal const float ETEINTE = .38f;
        public readonly RectTransform Cadre; public readonly Button Clic; public readonly Infobulle Bulle; public readonly RawImage Icone; public readonly Text Libelle;
        readonly Image fond; float cote; string chemin; Geste geste; int etat = -1;
        public Geste Geste => geste;
        public float Cote { get => cote; set { if (cote == value) return; cote = value; Icone.rectTransform.sizeDelta = new Vector2(value, value); } }
        // Calé à gauche, l'icône et le libellé laissent à droite la place `Prise`.
        public bool AGauche; public float Prise;

        public BoutonIcone(Transform parent, float largeur, float hauteur, float cote)
        {
            this.cote = cote; Cadre = SocleInterface.Cadre(parent, "Bouton", 0, 0, largeur, hauteur); fond = Pieces.Habiller(Cadre, Plaque.Bouton, true);
            Clic = Cadre.gameObject.AddComponent<Button>(); Clic.targetGraphic = fond; Clic.transition = Selectable.Transition.SpriteSwap; Clic.navigation = new Navigation { mode = Navigation.Mode.None };
            Clic.onClick.AddListener(() => geste?.Agir?.Invoke());
            Icone = new GameObject("Icône", typeof(RectTransform)).AddComponent<RawImage>(); Icone.transform.SetParent(Cadre, false); Icone.raycastTarget = false; Icone.rectTransform.sizeDelta = new Vector2(cote, cote);
            Libelle = Pieces.Ecrire(Cadre, "Libellé", "", 0, 0, 0, hauteur); Libelle.gameObject.SetActive(false);
            var contour = Pieces.Couvrir(Cadre, "Foyer", -2, -2, -2, -2); Pieces.Habiller(contour, Plaque.Foyer); contour.gameObject.SetActive(false); Cadre.gameObject.AddComponent<FoyerDuClavier>().contour = contour.gameObject;
            Bulle = Cadre.gameObject.AddComponent<Infobulle>();
        }

        public BoutonIcone Placer(float x, float y) { Cadre.anchoredPosition = new Vector2(x, -y); return this; }
        public void Montrer(bool visible) { if (Cadre.gameObject.activeSelf != visible) Cadre.gameObject.SetActive(visible); }

        public BoutonIcone Regler(Geste nouveau)
        {
            geste = nouveau ?? throw new ArgumentNullException(nameof(nouveau)); if (string.IsNullOrWhiteSpace(geste.Icone)) throw new ArgumentException("bouton sans icône : " + geste.Nom); if (geste.Bulle == null) throw new ArgumentException("bouton sans infobulle : " + geste.Nom);
            if (Cadre.name != geste.Nom) Cadre.name = geste.Nom;
            if (chemin != geste.Icone) { chemin = geste.Icone; Icone.texture = SocleInterface.Planche(chemin); }
            geste.Bulle.Non(geste.Refus); Bulle.contenu = geste.Bulle; Bulle.lire = null;
            bool possible = geste.Refus == null; if (Clic.interactable != possible) Clic.interactable = possible;
            Libeller(geste.Libelle);
            int voulu = (geste.Choisi ? 1 : 0) + (geste.Engage ? 2 : 0) + (possible ? 0 : 4); if (voulu == etat) return this; etat = voulu;
            fond.sprite = MatieresCabinet.De(geste.Choisi ? Plaque.Choisi : geste.Engage ? Plaque.Engagement : Plaque.Bouton);
            Clic.spriteState = new SpriteState { highlightedSprite = MatieresCabinet.De(geste.Choisi ? Plaque.Choisi : geste.Engage ? Plaque.EngagementSurvol : Plaque.Survol), pressedSprite = MatieresCabinet.De(geste.Engage ? Plaque.Engagement : Plaque.Presse), disabledSprite = MatieresCabinet.De(geste.Choisi ? Plaque.Choisi : Plaque.Eteint) };
            Icone.color = new Color(1, 1, 1, possible ? 1 : ETEINTE); Libelle.color = Pieces.Couleur(possible ? Ton.Titre : Ton.Sourd); return this;
        }

        // Sans libellé, l'icône est au centre ; avec lui, elle passe à sa gauche, et les deux ensemble se centrent.
        void Libeller(string texte)
        {
            bool avec = !string.IsNullOrEmpty(texte); if (Libelle.gameObject.activeSelf != avec) Libelle.gameObject.SetActive(avec); var i = Icone.rectTransform; i.anchorMin = i.anchorMax = i.pivot = new Vector2(.5f, .5f);
            if (!avec) { i.anchoredPosition = Vector2.zero; return; }
            float largeur = Cadre.sizeDelta.x, place = largeur - cote - 22 - (AGauche ? Prise : 0); Pieces.Couper(Libelle, texte, place); float ecrit = Mathf.Min(place, Mathf.Ceil(Libelle.preferredWidth)), debut = AGauche ? 9 : (largeur - cote - 7 - ecrit) / 2;
            i.anchoredPosition = new Vector2(debut + cote / 2 - largeur / 2, 0); Libelle.rectTransform.anchoredPosition = new Vector2(debut + cote + 7, 0); Libelle.rectTransform.sizeDelta = new Vector2(ecrit, Cadre.sizeDelta.y);
        }
        // La largeur que demande un bouton à libellé.
        public static float Largeur(Geste geste, float cote, Text mesure) => string.IsNullOrEmpty(geste.Libelle) ? Pieces.BOUTON + 6 : Pieces.Mesurer(mesure, geste.Libelle) + cote + 26;
    }
}
